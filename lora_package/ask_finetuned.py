#!/usr/bin/env python3
"""Ask the fine-tuned RAGA model only.

    python ask_finetuned.py                          # type questions, Ctrl+C to quit
    python ask_finetuned.py "What is the vadi of Raag Yaman?"
"""
import argparse
import os

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = "NousResearch/Meta-Llama-3.1-8B-Instruct"

ap = argparse.ArgumentParser()
ap.add_argument("question", nargs="*")
ap.add_argument("--adapter", default=os.path.join(HERE, "runs", "adapter_v1", "adapter", "epoch2"))
args = ap.parse_args()

if not os.path.isdir(args.adapter):
    raise SystemExit(f"Adapter folder not found: {args.adapter}")

tok = AutoTokenizer.from_pretrained(BASE)
model = AutoModelForCausalLM.from_pretrained(BASE, torch_dtype=torch.float16, device_map="auto")
model = PeftModel.from_pretrained(model, args.adapter)
model.eval()


def ask(q):
    prompt = tok.apply_chat_template([{"role": "user", "content": q}], add_generation_prompt=True, tokenize=False)
    enc = tok(prompt, return_tensors="pt", add_special_tokens=False).to(model.device)
    with torch.no_grad():
        out = model.generate(**enc, max_new_tokens=220, do_sample=False, repetition_penalty=1.1,
                             pad_token_id=tok.pad_token_id or tok.eos_token_id)
    return tok.decode(out[0][enc["input_ids"].shape[1]:], skip_special_tokens=True).strip()


if args.question:
    print(ask(" ".join(args.question)))
else:
    print("Ready. Type a question (Ctrl+C to quit).")
    try:
        while True:
            q = input("\nQuestion: ").strip()
            if q:
                print("Answer:", ask(q))
    except (KeyboardInterrupt, EOFError):
        print("\nBye.")
