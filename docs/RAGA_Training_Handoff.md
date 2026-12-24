# RAGA: project and LoRA training handoff

Last updated: 14 December 2026, during the first full training run.

## 1. Project

RAGA (Raga-Aware Generative Assistant) is a research and demo system that reduces confident made-up
answers from an LLM on Hindustani classical music (vadi, samvadi, thaat, aroha/avaroha, taal,
terminology and so on).

- Base model: `NousResearch/Meta-Llama-3.1-8B-Instruct`
- Method: LoRA fine-tuning, including refusal examples so the model declines questions about things
  that do not exist
- Application: chat app with a web frontend, backend and inference service

## 2. Data (`lora_package/`)

| File | Rows | Use |
|---|---|---|
| `train.jsonl` | 10,028 | Training |
| `val.jsonl` | 1,270 | Choosing the checkpoint |
| `test.jsonl` | 1,275 | Final evaluation only |
| `hallucination_probe.jsonl` | 5 | Extra evaluation |
| `near_miss_probe.jsonl` | 5 | Extra evaluation |

## 3. Training settings (`train_lora_standalone.py`)

- LoRA rank 16, alpha 32, dropout 0.05, on `q_proj`, `k_proj`, `v_proj`, `o_proj`
- 3 epochs, learning rate 2e-4, cosine schedule
- Batch size 2 with gradient accumulation 8 (effective 16), maximum length 1024
- bf16, gradient checkpointing, seed 42, about 1,881 optimizer steps
- Prompt: Llama 3.1 chat template, one user turn, no system prompt; loss on answer tokens only
- Best checkpoint: the epoch with the lowest validation loss

## 4. Results so far

### Baseline, full test set (1,275 questions)

| Metric | Value |
|---|---|
| Strict accuracy | 7.8% |
| Accuracy including partial | 27.5% |
| Hallucination rate | 65.3% |
| Fabrication rate | 48.0% |
| Over-refusal | 4.4% |

### Pilot fine-tune (demo)

2,701 training rows, 200 validation rows, 2 epochs planned, tested on 345 questions.

| Metric (same 345 questions) | Before | After |
|---|---|---|
| Strict accuracy | 12.0% | 33.8% |
| Accuracy including partial | 31.6% | 55.3% |
| Hallucination rate | 58.0% | 35.3% |
| Fabrication rate | 46.7% | 3.3% |
| Over-refusal | 7.9% | 2.3% |

Aroha/avaroha questions barely improved (3% to 7% correct).

## 5. GPU machine

- `xim@xim-07`, NVIDIA RTX A5000 (24 GB), driver 595.112.07
- Working folder: `~/thesis-1/lora_package/lora_package` (the folder was pasted inside itself)
- Python 3.10, torch 2.11.0+cu130, transformers 5.14.1, peft 0.21.3 (conda `base`)
- The machine also runs the Immich photo library in Docker

**Problem already solved:** `nvidia-smi` reported "Driver/library version mismatch". The driver had
been updated without the new version being loaded; it now works.

## 6. Current status

**Full training is finished and scored** (15 December 2026). Results are in
[RAGA_Final_Results.md](RAGA_Final_Results.md). The sections below describe how the run was done.

The `bitsandbytes`, `torchao`, `torch_dtype` and `requires_grad` messages are harmless for this run.

## 7. Commands (GPU machine)

Start:

```bash
cd ~/thesis-1/lora_package/lora_package
nvidia-smi
nohup bash run_full.sh adapter_v1 > run_full.log 2>&1 &
tail -f run_full.log
```

`Ctrl+C` stops only the log view. Do not shut down or suspend the machine.

Check later:

```bash
cd ~/thesis-1/lora_package/lora_package
tail -n 20 run_full.log
pgrep -af "train_lora|collect_answers"
```

`run_full.sh` runs a 20-step smoke test, trains for 3 epochs, picks the best epoch and answers the
test and probe questions. It ends with `== DONE`. Outputs are in `runs/adapter_v1/`.

If training stops part way, running the same command starts training again from the beginning.
If it runs out of memory, add `--batch-size 1 --grad-accum 16` to both training commands in
`run_full.sh`.

## 8. After training

1. Copy `runs/adapter_v1/` and `run_full.log` from the GPU machine into `lora_package/runs/` on the
   laptop.
2. In the project root on the laptop (Git Bash):

   ```bash
   bash lora_package/check_results.sh lora_package/runs/adapter_v1
   ```

3. The first run creates `judge_in_XX.json` files. Each needs a matching `judge_out_XX.json`, labelled
   with the rubric at the top of `finetuning/eval/score_baseline.py`, using the same judge as the
   baseline where possible.
4. Run the command again to print the before/after comparison and save `comparison_full.json`.

## 9. Presentation cautions

- Report measured results only, and label the pilot numbers as pilot results.
- The presentation brief mentions about 94,000 data entries, but the training, validation and test
  files total about 12,600 rows. Confirm the 94,000 figure before using it.
- Compare the full run with the full baseline (7.8% strict), not the pilot's baseline subset (12.0%).
