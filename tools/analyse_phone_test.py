"""Turns phone test exports into report tables.  python tools/analyse_phone_test.py one.csv two.csv ...

Name each file after the phone, such as "iphone-15.csv". Error is measured area against the card's true area.
Intervals resample whole cards, because repeat photos of one card are not independent.
"""

import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SKIN = {c["id"]: c["skin"] for c in json.loads((ROOT / "frontend/src/samples.json").read_text())}


def read(paths):
    rows = []
    for p in map(Path, paths):
        with p.open(newline="") as f:
            for r in csv.DictReader(f):
                m = r["measured_cm2"]
                rows.append(
                    {
                        "phone": p.stem,
                        "card": int(r["card"]),
                        "true": float(r["true_cm2"]),
                        "measured": float(m) if m else None,
                        "grade": r["grade"],
                        "outline": r["outline"],
                        "sure": r["sure"] == "true",
                        "shown_on": r["shown_on"],
                        "skin": SKIN[int(r["card"])],
                    }
                )
    return rows


def error(rows, draws=2000):
    """Mean absolute and signed % error, with a 95% interval on the first."""
    by = {}
    for r in rows:
        if r["true"] and r["measured"] is not None:
            by.setdefault(r["card"], []).append(100 * (r["measured"] / r["true"] - 1))
    if not by:
        return None
    every = np.concatenate([np.array(v) for v in by.values()])
    out = {"n": len(every), "cards": len(by), "mape": float(np.abs(every).mean()), "bias": float(every.mean())}
    if len(by) >= 3:
        rng, sets = np.random.default_rng(0), [np.abs(v) for v in by.values()]
        means = [np.concatenate([sets[i] for i in rng.integers(0, len(sets), len(sets))]).mean() for _ in range(draws)]
        out["ci95"] = [float(x) for x in np.quantile(means, [0.025, 0.975])]
    return out


def summary(rows):
    model = [r for r in rows if r["outline"] == "model"]
    wounds, tricks = [r for r in rows if r["true"]], [r for r in rows if not r["true"]]
    return {
        "photos": len(rows),
        "wounds": len(wounds),
        "missed": sum(r["outline"] == "none" for r in wounds),
        "edited_by_hand": sum(r["outline"] == "edited" for r in wounds),
        "no_marker": sum(r["outline"] != "none" and r["measured"] is None for r in wounds),
        "tricks": len(tricks),
        "fooled": sum(r["outline"] == "model" and r["sure"] for r in tricks),
        "unsure_outline": sum(r["outline"] == "model" and not r["sure"] for r in tricks),
        "all": error(model),
        **{
            k: {v: error([r for r in model if r[k] == v]) for v in sorted({r[k] for r in model})}
            for k in ("phone", "skin", "shown_on", "grade")
        },
    }


def show(s):
    print(
        f"{s['photos']} photos. {s['wounds']} of wounds: {s['missed']} missed, {s['no_marker']} with no marker, {s['edited_by_hand']} edited by hand and left out of the errors."
    )
    print(f"{s['tricks']} of trick cards: fooled {s['fooled']}, unsure {s['unsure_outline']}.\n")
    print("| Group | Photos | Mean error % (95% interval) | Direction % |\n|---|---|---|---|")
    groups = [("All", s["all"])] + [
        (f"{k.replace('_', ' ')}: {v}", e) for k in ("phone", "skin", "shown_on", "grade") for v, e in s[k].items()
    ]
    for name, e in groups:
        if e:
            ci = f" ({e['ci95'][0]:.1f} to {e['ci95'][1]:.1f})" if "ci95" in e else " (too few cards)"
            print(f"| {name} | {e['n']} | {e['mape']:.1f}{ci} | {e['bias']:+.1f} |")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    show(summary(read(sys.argv[1:])))
