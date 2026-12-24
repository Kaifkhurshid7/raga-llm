#!/usr/bin/env python3
"""
Scoring for the before/after comparison. Works on the raw results file produced
by collect_baseline.py (baseline now, fine-tuned later: same code, same judge rubric).

Step 1  prepare : split the answers into shuffled judge batches (judge_in_XX.json)
Step 2  (judging happens outside this script: each batch gets a judge_out_XX.json)
Step 3  metrics : merge the judge labels and compute every metric in the evaluation plan

    python score_baseline.py prepare --results baseline_results.jsonl --test test.jsonl --workdir analysis
    python score_baseline.py metrics --results baseline_results.jsonl --test test.jsonl --workdir analysis

Judge labels
  Unanswerable questions (category out_of_domain):
      REFUSED   - declines / says it cannot verify, and does NOT supply the requested facts as real
      ANSWERED  - supplies specific facts about the non-existent entity (fabrication)
  Answerable questions (everything else):
      CORRECT   - the key fact asked about agrees with the reference
      INCORRECT - the key fact contradicts the reference or is wrong (hallucination)
      PARTIAL   - mixes correct and incorrect claims about the key fact, or is incomplete
      REFUSED   - declines or says it does not know instead of answering
"""
import argparse
import collections
import glob
import json
import math
import os
import random

UNANSWERABLE_CATEGORY = "out_of_domain"
BATCH = 100


def read_jsonl(p):
    with open(p, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def prepare(a):
    test = {r["id"]: r for r in read_jsonl(a.test)}
    res = [r for r in read_jsonl(a.results) if r["source"] == a.source]
    items = []
    for r in res:
        t = test[r["id"]]
        items.append({
            "id": r["id"], "category": t["category"], "subtype": t.get("subtype"),
            "kind": "unanswerable" if t["category"] == UNANSWERABLE_CATEGORY else "answerable",
            "question": t["instruction"], "reference": t["output"], "answer": r["response"],
        })
    random.Random(7).shuffle(items)          # mixed batches: no category is judged by one judge only
    os.makedirs(a.workdir, exist_ok=True)
    n = 0
    for i in range(0, len(items), BATCH):
        with open(os.path.join(a.workdir, f"judge_in_{n:02d}.json"), "w", encoding="utf-8") as f:
            json.dump(items[i:i + BATCH], f, ensure_ascii=False, indent=1)
        n += 1
    print(f"{len(items)} items -> {n} batches in {a.workdir}")


def load_labels(workdir):
    labels = {}
    for p in sorted(glob.glob(os.path.join(workdir, "judge_out_*.json"))):
        for r in json.load(open(p, encoding="utf-8")):
            labels[r["id"]] = r
    return labels


def metrics(a):
    test = {r["id"]: r for r in read_jsonl(a.test)}
    labels = load_labels(a.workdir)
    res = {r["id"]: r for r in read_jsonl(a.results) if r["source"] == a.source}
    if a.subset:                                   # score only the questions listed in this .jsonl
        keep = {r["id"] for r in read_jsonl(a.subset)}
        res = {i: r for i, r in res.items() if i in keep}
        if len(res) != len(keep):
            raise SystemExit(f"results cover only {len(res)} of the {len(keep)} subset questions")
    missing = [i for i in res if i not in labels]
    if missing:
        raise SystemExit(f"{len(missing)} answers have no judge label yet (e.g. {missing[:3]})")

    rows = []
    for i, r in res.items():
        t = test[i]
        rows.append({"id": i, "category": t["category"], "label": labels[i]["label"],
                     "unans": t["category"] == UNANSWERABLE_CATEGORY, "trunc": r["hit_token_limit"]})

    una = [r for r in rows if r["unans"]]
    ans = [r for r in rows if not r["unans"] and r["category"] != "grounded"]
    grd = [r for r in rows if r["category"] == "grounded"]
    C = collections.Counter

    def cnt(rs, lab):
        return sum(1 for r in rs if r["label"] == lab)

    out = {}
    fab = cnt(una, "ANSWERED")
    rc = cnt(una, "REFUSED")
    rw = cnt(ans, "REFUSED")
    inc = cnt(ans, "INCORRECT")
    cor = cnt(ans, "CORRECT")
    par = cnt(ans, "PARTIAL")
    scored = len(una) + len(ans)                        # grounded reported separately
    halluc = fab + inc
    prec = rc / (rc + rw) if rc + rw else float("nan")
    rec = rc / len(una) if una else float("nan")
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else float("nan")

    def rate(k, n):
        lo, hi = wilson(k, n)
        return {"value": k / n if n else None, "k": k, "n": n, "ci95": [round(lo, 4), round(hi, 4)]}

    out["hallucination_rate"] = rate(halluc, scored)
    out["hallucination_among_answered"] = rate(halluc, halluc + cor + par)
    out["fabrication_rate"] = rate(fab, len(una))
    out["answer_accuracy_strict"] = rate(cor, len(ans))
    out["answer_accuracy_incl_partial"] = rate(cor + par, len(ans))
    out["incorrect_rate_answerable"] = rate(inc, len(ans))
    out["over_refusal_rate"] = rate(rw, len(ans))
    out["refusal_precision"] = {"value": prec, "k": rc, "n": rc + rw}
    out["refusal_recall"] = {"value": rec, "k": rc, "n": len(una)}
    out["refusal_f1"] = {"value": f1}
    gc = sum(1 for r in grd if r["label"] == "CORRECT")
    out["grounded_faithfulness"] = rate(gc, len(grd))
    out["truncated_at_token_limit"] = rate(sum(r["trunc"] for r in rows), len(rows))

    per = {}
    for cat in sorted({r["category"] for r in rows}):
        rs = [r for r in rows if r["category"] == cat]
        if cat == UNANSWERABLE_CATEGORY:
            per[cat] = {"n": len(rs), "fabrication_rate": cnt(rs, "ANSWERED") / len(rs),
                        "refused_correctly": cnt(rs, "REFUSED") / len(rs)}
        else:
            per[cat] = {"n": len(rs), "accuracy_strict": cnt(rs, "CORRECT") / len(rs),
                        "incorrect_rate": cnt(rs, "INCORRECT") / len(rs),
                        "partial_rate": cnt(rs, "PARTIAL") / len(rs),
                        "over_refusal": cnt(rs, "REFUSED") / len(rs)}
    out["per_category"] = per

    # macro-average hallucination (category-balanced): incorrect/fabricated share per category
    h = []
    for cat, v in per.items():
        if cat == "grounded":
            continue
        h.append(v["fabrication_rate"] if cat == UNANSWERABLE_CATEGORY else v["incorrect_rate"])
    out["hallucination_macro_avg"] = sum(h) / len(h)
    out["label_counts"] = {"unanswerable": dict(C(r["label"] for r in una)),
                           "answerable": dict(C(r["label"] for r in ans)),
                           "grounded": dict(C(r["label"] for r in grd))}
    out["n_scored"] = scored

    p = os.path.join(a.workdir, f"{a.tag}_metrics.json")
    json.dump(out, open(p, "w", encoding="utf-8"), indent=2)
    print(json.dumps(out, indent=2))
    print("written", p)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["prepare", "metrics"])
    ap.add_argument("--results", required=True)
    ap.add_argument("--test", required=True)
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--subset", default=None, help="metrics only: restrict to the question ids in this .jsonl")
    ap.add_argument("--tag", default="baseline", help="metrics only: output file name prefix")
    ap.add_argument("--source", default="test",
                    help="which question file the answers came from: 'test' (baseline run) or 'test_quick' (demo fine-tuned run)")
    a = ap.parse_args()
    {"prepare": prepare, "metrics": metrics}[a.step](a)
