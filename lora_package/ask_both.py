#!/usr/bin/env python3
"""
Ask ANY question and see the ORIGINAL model and the FINE-TUNED model answer it side by side.
Loads Llama once; the adapter is switched off for the "original" answer and on for the "fine-tuned" answer,
so both come from the same weights in memory. Same settings as the evaluation runs
(greedy decoding, repetition penalty 1.1, no system prompt).

    python ask_both.py --adapter adapter_quick/final                      # interactive: type questions, Ctrl+C to quit
    python ask_both.py --adapter adapter_full/final --questions my_questions.txt --out compare.jsonl
    python ask_both.py --adapter adapter_quick/final --max-new-tokens 400
my_questions.txt = one question per line.
"""
import argparse
import json

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="NousResearch/Meta-Llama-3.1-8B-Instruct")
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--questions", default=None, help="text file, one question per line (otherwise interactive)")
    ap.add_argument("--out", default=None, help="optional .jsonl to save every comparison")
    ap.add_argument("--max-new-tokens", type=int, default=220)
    ap.add_argument("--repetition-penalty", type=float, default=1.1)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    tok = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForCausalLM.from_pretrained(args.model, torch_dtype=torch.float16, device_map="auto")
    model = PeftModel.from_pretrained(model, args.adapter)
    model.eval()
    print(f"Ready. Adapter: {args.adapter}\n")

    def answer(q):
        prompt = tok.apply_chat_template([{"role": "user", "content": q}], add_generation_prompt=True, tokenize=False)
        enc = tok(prompt, return_tensors="pt", add_special_tokens=False).to(model.device)
        torch.manual_seed(args.seed)
        with torch.no_grad():
            out = model.generate(**enc, max_new_tokens=args.max_new_tokens, do_sample=False,
                                 repetition_penalty=args.repetition_penalty,
                                 pad_token_id=tok.pad_token_id or tok.eos_token_id)
        return tok.decode(out[0][enc["input_ids"].shape[1]:], skip_special_tokens=True).strip()

    def compare(q):
        with model.disable_adapter():
            before = answer(q)
        after = answer(q)
        print(f"\nQUESTION: {q}\n\n--- ORIGINAL MODEL ---\n{before}\n\n--- FINE-TUNED MODEL ---\n{after}\n{'=' * 70}")
        return {"question": q, "original": before, "finetuned": after}

    out = open(args.out, "a", encoding="utf-8") if args.out else None
    try:
        if args.questions:
            qs = [l.strip() for l in open(args.questions, encoding="utf-8") if l.strip()]
            for q in qs:
                r = compare(q)
                if out: out.write(json.dumps(r, ensure_ascii=False) + "\n"); out.flush()
        else:
            while True:
                q = input("\nYour question (Ctrl+C to quit): ").strip()
                if not q:
                    continue
                r = compare(q)
                if out: out.write(json.dumps(r, ensure_ascii=False) + "\n"); out.flush()
    except (KeyboardInterrupt, EOFError):
        print("\nBye.")


if __name__ == "__main__":
    main()
