#!/usr/bin/env bash
# Score a finished run and compare it with the baseline. Run on your laptop (Git Bash):
#     bash lora_package/check_results.sh lora_package/runs/adapter_v1
set -euo pipefail
RUN_DIR="$(cd "${1:?usage: check_results.sh <run folder>}" && pwd)"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

RESULTS="$RUN_DIR/finetuned_results.jsonl"
WORK="$RUN_DIR/analysis"
TEST="lora_package/test.jsonl"
SCORE="finetuning/eval/score_baseline.py"

python "$SCORE" prepare --results "$RESULTS" --test "$TEST" --workdir "$WORK"

missing=0
for f in "$WORK"/judge_in_*.json; do
    [ -f "${f/judge_in_/judge_out_}" ] || missing=$((missing + 1))
done
if [ "$missing" -gt 0 ]; then
    echo
    echo "$missing batch(es) still need judging: each $WORK/judge_in_XX.json needs a judge_out_XX.json."
    echo "Use the same judge and rubric as the baseline (top of $SCORE), then run this again."
    exit 0
fi

python "$SCORE" metrics --results "$RESULTS" --test "$TEST" --workdir "$WORK" --tag finetuned
python finetuning/eval/compare_runs.py --test "$TEST" \
    --before-dir baseline_package/analysis --after-dir "$WORK" --out "$RUN_DIR/comparison_full.json"
