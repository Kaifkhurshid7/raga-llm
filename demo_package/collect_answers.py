#!/usr/bin/env python3
"""
Standalone baseline collector. Needs only: torch, transformers, accelerate.
Does NOT depend on the rest of the repository.

What it does: feeds every question in the given .jsonl files to the plain Llama
model (no adapter), with fixed greedy decoding, and saves the raw answers.
It does NOT score anything. Scoring is done afterwards, on your own machine.

Each input line must be JSON with at least an "instruction" field and an "id".
Other fields (category, output, expects, ...) are copied through to the results.

Usage (first a tiny smoke test, then the full run):
    python collect_baseline.py --data test.jsonl --limit 5 --out smoke.jsonl
    python collect_baseline.py --data test.jsonl hallucination_probe.jsonl near_miss_probe.jsonl --out baseline_results.jsonl

It is resumable: if it stops, run the same command again and it continues.
"""
import argparse
import hashlib
import json
import os
import platform
import time
from datetime import datetime, timezone

import torch
import transformers
from transformers import AutoModelForCausalLM, AutoTokenizer


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="NousResearch/Meta-Llama-3.1-8B-Instruct")
    ap.add_argument("--data", nargs="+", required=True, help="one or more .jsonl question files")
    ap.add_argument("--out", default="baseline_results.jsonl")
    ap.add_argument("--max-new-tokens", type=int, default=220)
    ap.add_argument("--repetition-penalty", type=float, default=1.1)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--system", default=None,
                    help="optional system prompt. Default: none. Whatever you choose here "
                         "MUST be used again, unchanged, for the fine-tuned run.")
    ap.add_argument("--batch-size", type=int, default=1,
                    help="1 = exactly reproducible. Larger is faster but can change answers slightly; "
                         "if you change it, change it for the fine-tuned run too.")
    ap.add_argument("--limit", type=int, default=None, help="only the first N rows of each file (smoke test)")
    ap.add_argument("--adapter", default=None,
                    help="path to a trained LoRA adapter folder (e.g. adapter_v1/final). "
                         "Omit for the plain baseline model. All other settings must stay identical to the baseline run.")
    args = ap.parse_args()

    # ---- collect questions -------------------------------------------------
    items = []
    for path in args.data:
        tag = os.path.splitext(os.path.basename(path))[0]
        rows = read_jsonl(path)
        if args.limit:
            rows = rows[: args.limit]
        for r in rows:
            if "instruction" not in r or "id" not in r:
                raise SystemExit(f"{path}: every row needs 'id' and 'instruction' (bad row: {str(r)[:120]})")
            items.append({"source": tag, "key": f"{tag}:{r['id']}", "row": r})
    print(f"Questions to run: {len(items)} from {len(args.data)} file(s)")

    # ---- resume ------------------------------------------------------------
    done = set()
    if os.path.exists(args.out):
        for r in read_jsonl(args.out):
            done.add(r["key"])
        print(f"Resuming: {len(done)} already in {args.out}")
    todo = [it for it in items if it["key"] not in done]
    print(f"Remaining: {len(todo)}")

    # ---- run metadata (written once, so the run can be audited later) ------
    meta_path = os.path.splitext(args.out)[0] + "_meta.json"
    meta = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "model": args.model,
        "adapter": args.adapter,
        "decoding": {
            "do_sample": False, "seed": args.seed, "max_new_tokens": args.max_new_tokens,
            "repetition_penalty": args.repetition_penalty, "batch_size": args.batch_size,
        },
        "system_prompt": args.system,
        "data_files": {p: {"sha256": sha256(p), "rows": len(read_jsonl(p))} for p in args.data},
        "torch": torch.__version__, "transformers": transformers.__version__,
        "python": platform.python_version(),
        "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
    }
    if not torch.cuda.is_available():
        print("WARNING: no CUDA GPU detected. An 8B model on CPU will be extremely slow.")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    if not todo:
        print("Nothing to do.")
        return

    # ---- load the plain base model ----------------------------------------
    tok = AutoTokenizer.from_pretrained(args.model)
    tok.padding_side = "left"
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(args.model, torch_dtype=torch.float16, device_map="auto")
    if args.adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, args.adapter)
        print(f"LoRA adapter loaded from {args.adapter}")
    model.eval()

    def build(msg):
        messages = []
        if args.system:
            messages.append({"role": "system", "content": args.system})
        messages.append({"role": "user", "content": msg})
        return tok.apply_chat_template(messages, add_generation_prompt=True, tokenize=False)

    t_start = time.time()
    with open(args.out, "a", encoding="utf-8") as out:
        for i in range(0, len(todo), args.batch_size):
            batch = todo[i: i + args.batch_size]
            prompts = [build(b["row"]["instruction"]) for b in batch]
            enc = tok(prompts, return_tensors="pt", padding=True, add_special_tokens=False).to(model.device)
            torch.manual_seed(args.seed)
            t0 = time.time()
            with torch.no_grad():
                gen = model.generate(
                    **enc,
                    max_new_tokens=args.max_new_tokens,
                    do_sample=False,
                    repetition_penalty=args.repetition_penalty,
                    pad_token_id=tok.pad_token_id,
                )
            secs = (time.time() - t0) / len(batch)
            in_len = enc["input_ids"].shape[1]
            for b, ids, mask in zip(batch, gen, enc["attention_mask"]):
                new_ids = ids[in_len:]
                text = tok.decode(new_ids, skip_special_tokens=True).strip()
                n_out = int((new_ids != tok.pad_token_id).sum())
                row = b["row"]
                rec = {
                    "key": b["key"], "source": b["source"], "id": row["id"],
                    "category": row.get("category"),
                    "instruction": row["instruction"],
                    "reference": row.get("output"),      # ground-truth answer (test split)
                    "expects": row.get("expects"),       # "refusal"/"answer" (probe files)
                    "response": text,
                    "prompt_tokens": int(mask.sum()),
                    "output_tokens": n_out,
                    "hit_token_limit": n_out >= args.max_new_tokens,
                    "seconds": round(secs, 2),
                }
                out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
            n_done = min(i + args.batch_size, len(todo))
            elapsed = time.time() - t_start
            eta = elapsed / n_done * (len(todo) - n_done)
            print(f"[{n_done}/{len(todo)}] {secs:.1f}s/question  ETA {eta/60:.0f} min")

    print(f"Done. Answers: {args.out}   Run info: {meta_path}")


if __name__ == "__main__":
    main()
