#!/usr/bin/env bash
# Full LoRA training + "after" answers. Run on the GPU machine, inside lora_package:
#     nohup bash run_full.sh adapter_v1 > run_full.log 2>&1 &
#     tail -f run_full.log
# Re-running with the same name skips finished training and resumes answer collection.
# If training stopped half way, it starts again from the beginning.
set -euo pipefail
cd "$(dirname "$0")"

RUN="${1:-adapter_v1}"
OUT="runs/$RUN"
mkdir -p "$OUT"

echo "== 0. Check GPU and libraries"
python - <<'PY'
import torch, transformers, peft, accelerate
assert torch.cuda.is_available(), "No CUDA GPU"
assert torch.cuda.is_bf16_supported(), "GPU has no bf16 support"
print("GPU:", torch.cuda.get_device_name(0))
print("torch", torch.__version__, "| transformers", transformers.__version__, "| peft", peft.__version__)
print("Baseline used torch 2.11.0+cu130, transformers 5.14.1. Keep these the same for a fair comparison.")
PY

if [ -f "$OUT/adapter/manifest.json" ]; then
    echo "== 1-2. Training already finished for '$RUN', skipping"
else
    echo "== 1. Smoke test (20 steps)"
    python train_lora_standalone.py --train train.jsonl --val val.jsonl \
        --out "$OUT/smoke_adapter" --max-steps 20 --eval-rows 50

    echo "== 2. Full training (10,028 rows, 3 epochs)"
    rm -rf "$OUT/adapter"
    python train_lora_standalone.py --train train.jsonl --val val.jsonl --out "$OUT/adapter" --epochs 3
fi

BEST=$(python -c "import json,sys; print(json.load(open(sys.argv[1]))['best_epoch_by_val_loss']['epoch'])" "$OUT/adapter/manifest.json")
echo "== Best epoch by validation loss: $BEST"

echo "== 3. Answer the held-out questions (same settings as the baseline)"
python collect_answers.py --adapter "$OUT/adapter/epoch$BEST" \
    --data test.jsonl hallucination_probe.jsonl near_miss_probe.jsonl \
    --out "$OUT/finetuned_results.jsonl"

echo "== DONE. Copy the folder lora_package/$OUT back to your laptop."
