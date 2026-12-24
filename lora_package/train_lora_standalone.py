#!/usr/bin/env python3
"""
Standalone LoRA fine-tuning. Needs only: torch, transformers, peft, accelerate.
Does NOT depend on the rest of the repository.

Design choices (all deliberate):
  * Prompt format = exactly what collect_answers.py sends at evaluation time:
    the Llama 3.1 chat template with ONE user turn and NO system prompt. This keeps
    training, the baseline run and the fine-tuned run on the same prompt.
  * Loss is computed ONLY on the answer tokens (+ end-of-turn token). Question tokens are masked.
  * Dynamic padding (pad to the longest example in the batch), not 1024 for everything.
  * bf16 autocast, fp32 LoRA weights, gradient checkpointing: fits a 24 GB GPU.
  * A plain PyTorch loop (no Trainer), so it does not depend on transformers' changing argument names.

Smoke test first (about 20 optimizer steps), then the full run:
    python train_lora_standalone.py --train train.jsonl --val val.jsonl --out smoke_adapter --max-steps 20 --eval-rows 50
    python train_lora_standalone.py --train train.jsonl --val val.jsonl --out adapter_v1

Output: <out>/epoch1, epoch2, epoch3, final (LoRA adapters), train_log.jsonl, manifest.json.
Choose the checkpoint by VALIDATION loss only. Never look at the test split for that.
"""
import argparse
import hashlib
import json
import math
import os
import platform
import random
import time
from datetime import datetime, timezone

import torch
import torch.nn.functional as F
import transformers
import peft
from transformers import AutoModelForCausalLM, AutoTokenizer, get_cosine_schedule_with_warmup
from peft import LoraConfig, get_peft_model

EOT = "<|eot_id|>"


def read_jsonl(p):
    with open(p, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def encode(tok, rec, max_len):
    """Prompt exactly as at generation time; labels = -100 on the prompt, real ids on the answer."""
    prompt = tok.apply_chat_template(
        [{"role": "user", "content": rec["instruction"]}], add_generation_prompt=True, tokenize=False
    )
    p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
    a_ids = tok(rec["output"] + EOT, add_special_tokens=False)["input_ids"]
    ids = p_ids + a_ids
    labels = [-100] * len(p_ids) + a_ids
    return ids[:max_len], labels[:max_len], len(ids) > max_len


def collate(batch, pad_id, device):
    n = max(len(b[0]) for b in batch)
    ids = torch.full((len(batch), n), pad_id, dtype=torch.long)
    lab = torch.full((len(batch), n), -100, dtype=torch.long)
    att = torch.zeros((len(batch), n), dtype=torch.long)
    for i, (x, y) in enumerate(batch):
        ids[i, : len(x)] = torch.tensor(x)
        lab[i, : len(y)] = torch.tensor(y)
        att[i, : len(x)] = 1
    return ids.to(device), lab.to(device), att.to(device)


def loss_sum(model, ids, lab, att):
    with torch.autocast("cuda", dtype=torch.bfloat16):
        logits = model(input_ids=ids, attention_mask=att).logits
    logits = logits[:, :-1, :].float()
    target = lab[:, 1:]
    s = F.cross_entropy(logits.reshape(-1, logits.size(-1)), target.reshape(-1), ignore_index=-100, reduction="sum")
    return s, int((target != -100).sum())


@torch.no_grad()
def evaluate(model, data, pad_id, bs, device):
    model.eval()
    tot, cnt = 0.0, 0
    for i in range(0, len(data), bs):
        ids, lab, att = collate(data[i: i + bs], pad_id, device)
        s, n = loss_sum(model, ids, lab, att)
        tot += float(s); cnt += n
    model.train()
    return tot / max(cnt, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="NousResearch/Meta-Llama-3.1-8B-Instruct")
    ap.add_argument("--train", required=True)
    ap.add_argument("--val", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--batch-size", type=int, default=2, help="micro-batch per step")
    ap.add_argument("--grad-accum", type=int, default=8, help="effective batch = batch-size x grad-accum")
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--alpha", type=int, default=32)
    ap.add_argument("--dropout", type=float, default=0.05)
    ap.add_argument("--max-len", type=int, default=1024)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-steps", type=int, default=None, help="stop after N optimizer steps (smoke test)")
    ap.add_argument("--eval-every", type=int, default=100, help="validation every N optimizer steps")
    ap.add_argument("--eval-rows", type=int, default=300, help="validation rows used mid-training (full set at epoch ends)")
    ap.add_argument("--no-grad-ckpt", action="store_true")
    args = ap.parse_args()

    if not torch.cuda.is_available():
        raise SystemExit("No CUDA GPU found. Training an 8B model needs a GPU.")
    if not torch.cuda.is_bf16_supported():
        raise SystemExit("This GPU does not support bf16; tell the project owner before continuing.")
    device = "cuda"
    random.seed(args.seed); torch.manual_seed(args.seed)
    os.makedirs(args.out, exist_ok=True)

    tok = AutoTokenizer.from_pretrained(args.model)
    pad_id = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
    eot_id = tok.convert_tokens_to_ids(EOT)

    def build(path):
        rows, trunc = [], 0
        for r in read_jsonl(path):
            ids, lab, t = encode(tok, r, args.max_len)
            rows.append((ids, lab)); trunc += t
        return rows, trunc

    train, tr_trunc = build(args.train)
    val, va_trunc = build(args.val)
    # sanity: the answer must end with the end-of-turn token, and the prompt must be masked
    ids0, lab0 = train[0]
    assert lab0[-1] == eot_id or len(ids0) == args.max_len, "answer does not end with <|eot_id|>"
    assert lab0[0] == -100, "prompt tokens are not masked"
    lens = [len(x[0]) for x in train]
    print(f"train rows {len(train)} (truncated {tr_trunc}), val rows {len(val)} (truncated {va_trunc}); "
          f"tokens/example mean {sum(lens)/len(lens):.0f}, max {max(lens)}")

    model = AutoModelForCausalLM.from_pretrained(args.model, torch_dtype=torch.bfloat16, device_map="auto")
    model.config.use_cache = False
    if not args.no_grad_ckpt:
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(
        r=args.rank, lora_alpha=args.alpha, lora_dropout=args.dropout, bias="none", task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"]))
    model.print_trainable_parameters()
    model.train()

    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=args.lr, weight_decay=0.0)
    group = args.batch_size * args.grad_accum
    steps_per_epoch = math.ceil(len(train) / group)
    total = steps_per_epoch * args.epochs
    if args.max_steps:
        total = min(total, args.max_steps)
    sched = get_cosine_schedule_with_warmup(opt, max(1, int(0.03 * total)), total)
    print(f"optimizer steps: {total} ({steps_per_epoch}/epoch), effective batch {group}")

    val_small = val[: args.eval_rows]
    log = open(os.path.join(args.out, "train_log.jsonl"), "a", encoding="utf-8")
    t0 = time.time(); step = 0; best = None; history = []
    done = False
    for ep in range(1, args.epochs + 1):
        order = list(range(len(train)))
        random.Random(args.seed + ep).shuffle(order)
        for g in range(0, len(order), group):
            idx = order[g: g + group]
            ntok = sum(sum(1 for t in train[i][1][1:] if t != -100) for i in idx)
            run = 0.0
            for m in range(0, len(idx), args.batch_size):
                ids, lab, att = collate([train[i] for i in idx[m: m + args.batch_size]], pad_id, device)
                s, _ = loss_sum(model, ids, lab, att)
                (s / ntok).backward()
                run += float(s) / ntok
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step(); sched.step(); opt.zero_grad(set_to_none=True)
            step += 1
            if step % 10 == 0 or step == 1:
                el = time.time() - t0
                eta = el / step * (total - step)
                rec = {"step": step, "epoch": ep, "train_loss": round(run, 4), "lr": sched.get_last_lr()[0],
                       "elapsed_min": round(el / 60, 1), "peak_gpu_gb": round(torch.cuda.max_memory_allocated() / 2**30, 1)}
                print(f"[{step}/{total}] loss {run:.4f}  lr {rec['lr']:.2e}  {rec['peak_gpu_gb']} GB peak  ETA {eta/60:.0f} min")
                log.write(json.dumps(rec) + "\n"); log.flush()
            if step % args.eval_every == 0 or step == total:
                vl = evaluate(model, val_small, pad_id, args.batch_size, device)
                history.append({"step": step, "val_loss_subset": round(vl, 4)})
                print(f"    validation loss ({len(val_small)} rows): {vl:.4f}")
                log.write(json.dumps({"step": step, "val_loss_subset": round(vl, 4)}) + "\n"); log.flush()
            if step >= total:
                done = True
                break
        # end of epoch (or of smoke run): full validation + checkpoint
        vl = evaluate(model, val, pad_id, args.batch_size, device)
        history.append({"epoch": ep, "val_loss_full": round(vl, 4)})
        print(f"=== epoch {ep}: full validation loss {vl:.4f}")
        log.write(json.dumps({"epoch": ep, "val_loss_full": round(vl, 4)}) + "\n"); log.flush()
        model.save_pretrained(os.path.join(args.out, f"epoch{ep}"))
        if best is None or vl < best[1]:
            best = (ep, vl)
        if done:
            break
    model.save_pretrained(os.path.join(args.out, "final"))

    manifest = {
        "finished_utc": datetime.now(timezone.utc).isoformat(),
        "base_model": args.model, "args": vars(args),
        "lora": {"r": args.rank, "alpha": args.alpha, "dropout": args.dropout,
                 "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"]},
        "prompt_format": "Llama 3.1 chat template, one user turn, no system prompt; loss on answer tokens only",
        "data": {"train": {"sha256": sha256(args.train), "rows": len(train), "truncated": tr_trunc},
                 "val": {"sha256": sha256(args.val), "rows": len(val), "truncated": va_trunc}},
        "optimizer_steps": step, "val_history": history,
        "best_epoch_by_val_loss": {"epoch": best[0], "val_loss": round(best[1], 4)} if best else None,
        "minutes": round((time.time() - t0) / 60, 1),
        "peak_gpu_gb": round(torch.cuda.max_memory_allocated() / 2**30, 1),
        "torch": torch.__version__, "transformers": transformers.__version__, "peft": peft.__version__,
        "python": platform.python_version(), "gpu": torch.cuda.get_device_name(0),
    }
    with open(os.path.join(args.out, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print(f"Done. Adapters in {args.out}/ (epoch1..epochN, final). Best epoch by validation loss: {best}")


if __name__ == "__main__":
    main()
