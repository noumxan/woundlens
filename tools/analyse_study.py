"""Analyses the O5 study export.  python tools/analyse_study.py study-export.csv

Per participant: share correct, mean confidence and median time in each condition,
compared with Wilcoxon signed-rank tests, plus SUS. Needs scipy.
"""

import csv
import statistics as st
import sys
from collections import defaultdict

from scipy.stats import wilcoxon

rows = list(csv.DictReader(open(sys.argv[1])))
by = defaultdict(lambda: defaultdict(list))
for r in rows:
    if r["condition"] != "sus":
        by[r["participant"]][r["condition"]].append(r)
done = {p: c for p, c in by.items() if len(c["evidence"]) == 4 and len(c["measurement"]) == 4}
print(f"{len(done)} complete participants, {len(by) - len(done)} incomplete and left out")
measures = {
    "share correct": lambda x: st.mean(r["correct"] == "True" for r in x),
    "confidence": lambda x: st.mean(int(r["confidence"]) for r in x),
    "median seconds": lambda x: st.median(int(r["millis"]) / 1000 for r in x),
}
for name, f in measures.items():
    a, b = ([f(c[k]) for c in done.values()] for k in ("evidence", "measurement"))
    diff = [x - y for x, y in zip(a, b)]
    if len(diff) < 5 or not any(diff):
        print(
            f"{name}: evidence {st.mean(a) if a else 0:.2f}, measurement {st.mean(b) if b else 0:.2f}. Too few people, or no differences, to test."
        )
        continue
    w = wilcoxon(a, b)
    wins, losses = sum(d > 0 for d in diff), sum(d < 0 for d in diff)
    print(
        f"{name}: evidence {st.mean(a):.2f}, measurement {st.mean(b):.2f}, W={w.statistic:.1f}, p={w.pvalue:.3f}, higher with evidence for {wins}, lower for {losses}"
    )
scores = []
for r in rows:
    if r["condition"] == "sus":
        v = [int(x) for x in r["answer"].split(",")]
        scores.append(2.5 * sum((x - 1) if i % 2 == 0 else (5 - x) for i, x in enumerate(v)))
if scores:
    print(f"SUS: mean {st.mean(scores):.1f} from {len(scores)} people (target 68)")
