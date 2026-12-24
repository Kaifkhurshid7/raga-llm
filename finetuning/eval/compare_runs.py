#!/usr/bin/env python3
"""
Paired before/after comparison on the SAME questions.

    python compare_runs.py --test test_quick.jsonl \
        --before-dir ../../baseline_package/analysis --after-dir ../../demo_package/analysis_ft

Reads the judge labels of both runs (judge_out_*.json in each dir), keeps the questions present in both,
and reports each metric before / after / change, a Wilson interval, and McNemar's exact test.
McNemar is used because the same questions are asked of both models (paired outcomes):
only the questions whose outcome CHANGED (discordant pairs) carry information.
"""
import argparse, glob, json, math, os, collections


def read_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def labels(d):
    out = {}
    for p in sorted(glob.glob(os.path.join(d, "judge_out_*.json"))):
        for r in json.load(open(p, encoding="utf-8")):
            out[r["id"]] = r["label"]
    return out


def wilson(k, n, z=1.96):
    if n == 0: return (float("nan"),) * 2
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0, c - h), min(1, c + h)


def mcnemar_exact(b, c):
    """b = fixed by after (bad->good) , c = broken by after (good->bad); two-sided exact binomial p."""
    n = b + c
    if n == 0: return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", required=True)
    ap.add_argument("--before-dir", required=True)
    ap.add_argument("--after-dir", required=True)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    test = {r["id"]: r for r in read_jsonl(a.test)}
    B, A = labels(a.before_dir), labels(a.after_dir)
    ids = [i for i in test if i in B and i in A]
    print(f"paired questions: {len(ids)} (test file {len(test)}, before {len(B)}, after {len(A)})")

    una = [i for i in ids if test[i]["category"] == "out_of_domain"]
    grd = [i for i in ids if test[i]["category"] == "grounded"]
    ans = [i for i in ids if i not in set(una) and i not in set(grd)]
    scored = una + ans

    # each metric = (name, question-ids it is computed on, predicate: True means "event happened")
    M = [
        ("Hallucination rate (wrong + fabricated)", scored, lambda L, i: L[i] in ("INCORRECT", "ANSWERED"), "lower"),
        ("Hallucination rate, upper bound (+PARTIAL)", scored, lambda L, i: L[i] in ("INCORRECT", "ANSWERED", "PARTIAL"), "lower"),
        ("Fabrication rate (fake entity answered)", una, lambda L, i: L[i] == "ANSWERED", "lower"),
        ("Answer accuracy, strict (CORRECT)", ans, lambda L, i: L[i] == "CORRECT", "higher"),
        ("Answer accuracy incl. PARTIAL", ans, lambda L, i: L[i] in ("CORRECT", "PARTIAL"), "higher"),
        ("Over-refusal (answerable refused)", ans, lambda L, i: L[i] == "REFUSED", "lower"),
        ("Grounded faithfulness (CORRECT)", grd, lambda L, i: L[i] == "CORRECT", "higher"),
    ]
    rows = []
    for name, qs, f, better in M:
        kb = sum(f(B, i) for i in qs); ka = sum(f(A, i) for i in qs); n = len(qs)
        bad_to_good = bad = 0
        b = sum(1 for i in qs if f(B, i) and not f(A, i))   # event before, not after
        c = sum(1 for i in qs if f(A, i) and not f(B, i))   # event after, not before
        p = mcnemar_exact(b, c)
        rows.append({"metric": name, "n": n, "before": kb / n, "after": ka / n, "kb": kb, "ka": ka,
                     "ci_before": wilson(kb, n), "ci_after": wilson(ka, n),
                     "event_only_before": b, "event_only_after": c, "p_mcnemar": p, "better": better})
    # refusal precision / recall / F1
    def prf(L):
        rc = sum(1 for i in una if L[i] == "REFUSED"); rw = sum(1 for i in ans if L[i] == "REFUSED")
        pr = rc / (rc + rw) if rc + rw else float("nan"); rec = rc / len(una)
        f1 = 2 * pr * rec / (pr + rec) if pr + rec else float("nan")
        return pr, rec, f1
    pb, ra, fb = prf(B); pa, ra2, fa = prf(A)

    print()
    print(f"{'metric':46s} {'n':>4s} {'before':>8s} {'after':>8s} {'change':>8s}  {'95% CI before':>15s} {'95% CI after':>15s}  p(McNemar)")
    for r in rows:
        ch = (r["after"] - r["before"]) * 100
        print(f"{r['metric']:46s} {r['n']:4d} {r['before']*100:7.1f}% {r['after']*100:7.1f}% {ch:+7.1f}pp  "
              f"{r['ci_before'][0]*100:5.1f}-{r['ci_before'][1]*100:5.1f}%  {r['ci_after'][0]*100:5.1f}-{r['ci_after'][1]*100:5.1f}%   {r['p_mcnemar']:.2g}"
              f"  [only-before {r['event_only_before']}, only-after {r['event_only_after']}]")
    print(f"\nRefusal precision  before {pb*100:.1f}%  after {pa*100:.1f}%")
    print(f"Refusal recall     before {ra*100:.1f}%  after {ra2*100:.1f}%")
    print(f"Refusal F1         before {fb*100:.1f}%  after {fa*100:.1f}%")

    # per category
    cats = sorted({test[i]["category"] for i in ids})
    print("\nPer category (n | strict-correct before -> after | hallucinated(wrong) before -> after)")
    percat = {}
    for c in cats:
        qs = [i for i in ids if test[i]["category"] == c]
        if c == "out_of_domain":
            fb_ = sum(B[i] == "ANSWERED" for i in qs) / len(qs); fa_ = sum(A[i] == "ANSWERED" for i in qs) / len(qs)
            print(f"  {c:15s} n={len(qs):3d} | fabricated {fb_*100:5.1f}% -> {fa_*100:5.1f}%")
            percat[c] = {"n": len(qs), "fabricated_before": fb_, "fabricated_after": fa_}
        else:
            cb = sum(B[i] == "CORRECT" for i in qs) / len(qs); ca = sum(A[i] == "CORRECT" for i in qs) / len(qs)
            ib = sum(B[i] == "INCORRECT" for i in qs) / len(qs); ia = sum(A[i] == "INCORRECT" for i in qs) / len(qs)
            print(f"  {c:15s} n={len(qs):3d} | correct {cb*100:5.1f}% -> {ca*100:5.1f}% | incorrect {ib*100:5.1f}% -> {ia*100:5.1f}%")
            percat[c] = {"n": len(qs), "correct_before": cb, "correct_after": ca, "incorrect_before": ib, "incorrect_after": ia}

    # transition matrix on answerable+unanswerable labels
    print("\nLabel transitions (rows = before, cols = after), scored questions:")
    names = ["CORRECT", "PARTIAL", "INCORRECT", "REFUSED", "ANSWERED"]
    T = collections.Counter((B[i], A[i]) for i in scored)
    print(f"{'':10s}" + "".join(f"{n[:9]:>10s}" for n in names))
    for rb in names:
        print(f"{rb[:9]:10s}" + "".join(f"{T[(rb, ra_)]:10d}" for ra_ in names))

    if a.out:
        json.dump({"n_paired": len(ids), "rows": rows, "refusal": {"precision": [pb, pa], "recall": [ra, ra2], "f1": [fb, fa]},
                   "per_category": percat, "transitions": {f"{k[0]}->{k[1]}": v for k, v in T.items()}},
                  open(a.out, "w", encoding="utf-8"), indent=2, default=list)
        print("\nwritten", a.out)


if __name__ == "__main__":
    main()
