"""How much do five clinicians disagree about the edge of the same wound?

Uses the 46 LUTSeg photos that five clinicians outlined on their own (CC BY 4.0).
Splits the disagreement into a personal habit, tracing generally larger or
smaller, and everything else. The app's certainty engine uses these numbers.
Writes artifacts/expert_metrics.json.
"""

import itertools
import json

import cv2
import numpy as np
from woundml import data as D
from woundml.metrics import bootstrap_ci

ROOT = D.DATA / "lutseg/gold_standard/masks_by_clinician"


def calls(tr: list, te: list, shrink: float = 1.0, seed: int = 0) -> list[int]:
    """Two clinicians, two visits. Says -1 smaller, 1 larger, 0 cannot tell, using errors learned from other patients.

    `shrink` makes the second wound truly smaller by scaling its outline.
    """
    rng = np.random.default_rng(seed)
    pool = np.concatenate([w["offset"] for w in tr])
    pool = np.concatenate([pool, -pool])  # no reason for tracing to run large or small on average
    out = []
    for w in te:
        for i, j in itertools.permutations(range(len(w["area"])), 2):
            d = []
            for a, p in ((w["area"][i], w["per"][i]), (w["area"][j] * shrink, w["per"][j] * np.sqrt(shrink))):
                d.append(np.maximum(a * 0.05, a + rng.choice(pool, 1500) * np.sqrt(a) * p))
            smaller = (d[1] < d[0]).mean()
            out.append(-1 if smaller >= 0.95 else 1 if smaller <= 0.05 else 0)
    return out


def main() -> None:
    users = sorted(p.name for p in ROOT.iterdir())
    files = sorted(p.relative_to(ROOT / users[0] / "wound") for p in (ROOT / users[0] / "wound").rglob("*.png"))
    log_area, dices, offset, pair_change, wounds = [], [], [], [], []
    for f in files:
        m = [cv2.imread(str(ROOT / u / "wound" / f), 0) > 0 for u in users]
        a = np.array([x.sum() for x in m], float)
        log_area.append(np.log(a))
        dices.append(np.mean([2 * (x & y).sum() / (x.sum() + y.sum()) for x, y in itertools.combinations(m, 2)]))
        pair_change += [abs(y / x - 1) for x, y in itertools.permutations(a, 2)]
        pers, own = [], []
        for x, area in zip(m, a):
            c, _ = cv2.findContours(x.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
            per = sum(cv2.arcLength(k, True) for k in c)
            # how far the edge moved, on average, as a share of the wound's own size
            own.append((area - np.median(a)) / per / np.sqrt(np.median(a)))
            pers.append(per)
        offset += own
        wounds.append({"patient": f.parts[0], "area": a, "per": np.array(pers), "offset": np.array(own)})
    L = np.stack(log_area)
    r = L - L.mean(1, keepdims=True)
    n, k = r.shape
    habit = r.mean(0)
    resid = r - habit
    s2 = (resid**2).sum() / ((n - 1) * (k - 1))
    t2 = max(0.0, habit.var(ddof=1) - s2 / n)
    robust = lambda x: float(1.4826 * np.median(np.abs(x - np.median(x))))  # noqa: E731
    # leave one patient out, so nobody is judged by errors learned from their own wound
    result = {k: [] for k in ("same", "0.8", "0.7", "0.5")}
    for person in sorted({w["patient"] for w in wounds}):
        tr, te = [w for w in wounds if w["patient"] != person], [w for w in wounds if w["patient"] == person]
        result["same"] += calls(tr, te)
        for size in ("0.8", "0.7", "0.5"):
            result[size] += calls(tr, te, float(size))
    smaller = lambda k: round(float(np.mean(np.array(result[k]) == -1)), 3)  # noqa: E731
    both = np.sort(np.concatenate([offset, -np.array(offset)]))
    out = {
        "source": "LUTSeg gold standard, CC BY 4.0, Sanchez et al. (2026)",
        "photos": n,
        "patients": len({f.parts[0] for f in files}),
        "clinicians": k,
        "pair_dice_mean": round(float(np.mean(dices)), 3),
        "pair_dice_ci95": bootstrap_ci(np.array(dices)),
        "same_wound_same_day": {
            "median_area_difference": round(float(np.median(pair_change)), 3),
            "share_over_10_percent": round(float(np.mean(np.array(pair_change) > 0.10)), 3),
            "share_over_20_percent": round(float(np.mean(np.array(pair_change) > 0.20)), 3),
        },
        "log_area_sd": {
            "personal_habit": round(float(np.sqrt(t2)), 3),
            "everything_else": round(float(np.sqrt(s2)), 3),
            "everything_else_robust": round(robust(resid.ravel()), 3),
        },
        "edge_offset_share_of_root_area_robust_sd": round(robust(np.array(offset)), 4),
        "two_clinicians_no_real_change": {
            "ten_percent_rule_says_changed": round(float(np.mean(np.array(pair_change) > 0.10)), 3),
            "certainty_says_changed": round(float(np.mean(np.array(result["same"]) != 0)), 3),
        },
        "two_clinicians_true_shrinkage_found": {"20%": smaller("0.8"), "30%": smaller("0.7"), "50%": smaller("0.5")},
        "edge_offset_quantiles": [round(float(v), 4) for v in np.quantile(both, np.linspace(0.02, 0.98, 25))],
        "habits": {f"clinician {i + 1}": round(float(np.exp(h) - 1), 3) for i, h in enumerate(habit)},
    }
    (D.OUT / "expert_metrics.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
