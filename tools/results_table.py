"""Writes the results table in README.md from ml/artifacts, so no number is typed by hand."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
m = {
    n: json.loads((ROOT / f"ml/artifacts/{n}_metrics.json").read_text())
    for n in ("seg", "tap", "phantom", "certainty", "quality")
}
ci = lambda d: f"{d['dice_mean']:.3f} ({d['dice_ci95'][0]:.2f} to {d['dice_ci95'][1]:.2f})"  # noqa: E731
s, t, p, c = m["seg"], m["tap"], m["phantom"], m["certainty"]
tone = s["by_skin_tone"]
light, dark = (
    next(v for k, v in tone.items() if k.startswith("Lighter")),
    next(v for k, v in tone.items() if k.startswith("Darker")),
)
rows = [
    ("Wound outline, automatic", f"{s['n']['test']} held-out photos", f"Dice {ci(s['test'])}"),
    ("Wound outline, colour rule only", "same photos", f"Dice {ci(s['baseline'])}"),
    (
        "Main wound, automatic, then one tap",
        f"{t['test']['n']} held-out photos",
        f"Dice {t['test']['automatic']['dice_mean']:.3f}, then **{t['test']['one_tap']['dice_mean']:.3f}**",
    ),
    (
        "Main wound, automatic, then one tap",
        f"{t['external']['n']} photos from another source",
        f"Dice {t['external']['automatic']['dice_mean']:.3f}, then **{t['external']['one_tap']['dice_mean']:.3f}**",
    ),
    (
        "Lighter, then darker skin",
        f"{light['n']} and {dark['n']} photos",
        f"Dice {light['dice_mean']:.3f}, then {dark['dice_mean']:.3f}. A gap to fix",
    ),
    (
        "Area error, marker in 3D",
        f"{p['area']['n']} rendered photos",
        f"{p['area']['pose']['mape']:.1f}%, against {p['area']['scale']['mape']:.1f}% for a plain ruler scale",
    ),
    (
        "Says it changed when it did not",
        f"{c['n_photos']} simulated visits",
        f'{c["false_change_rate"]["certainty"]:.1%}, against {c["false_change_rate"]["ten_percent_rule"]:.1%} for an "over 10%" rule',
    ),
    ("Catches a true 20% shrinkage", "same visits", f"{c['detects_true_shrinkage']['20%']:.0%}"),
]
table = "\n".join(["| Test | On | Result |", "|---|---|---|", *(f"| {a} | {b} | {r} |" for a, b, r in rows)])
f = ROOT / "README.md"
f.write_text(
    re.sub(r"(<!-- results -->\n).*?(<!-- /results -->)", lambda k: f"{k[1]}\n{table}\n\n{k[2]}", f.read_text(), flags=re.S)
)
print(table)
