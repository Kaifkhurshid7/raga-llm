# RAGA: all commands in one place

The model is Llama 3.1 8B Instruct plus our LoRA adapter, for questions about Hindustani classical music.

| I want to | Go to |
|---|---|
| Ask the fine-tuned model questions | Section 3 |
| Compare it with the original Llama | Section 4 |
| Train it again | Section 5 |
| Score a new run | Section 6 |
| Fix an error | Section 8 |

## 1. What you need

- An NVIDIA GPU with about 18 GB free or more for asking questions, and about 24 GB in total for
  training (tested on an RTX A5000)
- About 20 GB of free disk space
- Internet for the first run, which downloads the base model (about 16 GB)
- The `lora_package` folder
- To run the fine-tuned model: the trained adapter in `lora_package/runs/adapter_v1/adapter/epoch2/`

## 2. Setup

### On `xim-07` (already set up)

```bash
cd ~/thesis-1/lora_package/lora_package
nvidia-smi
```

### On a new Linux machine (once)

```bash
cd lora_package
python3 -m venv .venv
source .venv/bin/activate
pip install torch==2.11.0 --index-url https://download.pytorch.org/whl/cu130
pip install transformers==5.14.1 peft==0.21.3 accelerate
python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```

The last command must print `True` and the GPU name. All commands below are run inside `lora_package`.

## 3. Run only the fine-tuned model

```bash
python ask_finetuned.py
```

Wait for `Ready`, type a question and press Enter. `Ctrl+C` quits.

One question and exit:

```bash
python ask_finetuned.py "What is the vadi of Raag Yaman?"
```

If `ask_finetuned.py` is missing on the machine, copy it from the project's `lora_package` folder.

## 4. Compare the original and fine-tuned models

Type your own questions:

```bash
python ask_both.py --adapter runs/adapter_v1/adapter/epoch2
```

Run the prepared demo questions and save the answers:

```bash
python ask_both.py --adapter runs/adapter_v1/adapter/epoch2 --questions demo_questions.txt --out demo_answers.jsonl
```

### Questions to try

| Question | Expected |
|---|---|
| What is the vadi of Raag Yaman? | Ga |
| Identify the vadi of Raag Bhimpalasi. | Ma |
| Describe Raag Surmohini. | Invented raga: the model should decline |
| Is it correct that Raag Malkauns is a sampurna-sampurna raga? | Known failure: the model wrongly agrees |

## 5. Train again

Use a new run name, such as `adapter_v2`. Reusing `adapter_v1` skips training because it is already done.

```bash
nohup bash run_full.sh adapter_v2 > run_full.log 2>&1 &
tail -f run_full.log
```

`Ctrl+C` stops only the log view. Do not shut down or suspend the machine. It runs a smoke test,
trains 3 epochs, picks the best epoch and answers the test questions. It ends with `== DONE`.
Training took 96 minutes on the RTX A5000; answering the questions takes longer on top of that.

Check progress from another terminal:

```bash
tail -n 3 runs/adapter_v2/adapter/train_log.jsonl
grep val_loss_full runs/adapter_v2/adapter/train_log.jsonl
pgrep -af "train_lora|collect_answers"
nvidia-smi
```

## 6. Score a run

Pack the results on the GPU machine:

```bash
tar -czf ~/raga_results.tar.gz --exclude=smoke_adapter runs/adapter_v2 run_full.log
```

Copy `raga_results.tar.gz` to the laptop's project folder, then run in Git Bash from the project root:

```bash
tar -xzf raga_results.tar.gz -C lora_package
bash lora_package/check_results.sh lora_package/runs/adapter_v2
```

The first run creates `judge_in_XX.json` files. Each needs a matching `judge_out_XX.json`, labelled
with the rubric at the top of `finetuning/eval/score_baseline.py`. Run the second command again to get
the before/after table.

## 7. Where things are

| Item | Location |
|---|---|
| Trained adapter (best) | `lora_package/runs/adapter_v1/adapter/epoch2/` |
| Results summary | `docs/RAGA_Final_Results.md` |
| Three-model answers | `docs/RAGA_Answers_Comparison.md` and `.csv` |
| Judge check sheet | `lora_package/runs/adapter_v1/hand_check_50.csv` |
| Project and training history | `docs/RAGA_Training_Handoff.md` |

## 8. Common problems

| Message | What to do |
|---|---|
| `bitsandbytes library load error`, `torchao`, `torch_dtype` or `clean_up_tokenization_spaces` warnings | Ignore them |
| `Adapter folder not found` or an adapter load error | Copy `runs/adapter_v1` into `lora_package` |
| `out of memory` while asking | Run `nvidia-smi` and close other programs using the GPU |
| `out of memory` while training | Add `--batch-size 1 --grad-accum 16` to both training commands in `run_full.sh` |
| `Driver/library version mismatch` | `sudo reboot` |

## 9. Limits

This is a research demo. On the 1,275 test questions it was fully correct on 62.8% of the real-fact
questions, so check important answers against a teacher or a printed reference. It is weakest on taal
and aroha/avaroha, and it sometimes agrees with false statements.
