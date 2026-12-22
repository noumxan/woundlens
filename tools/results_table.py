"""Writes the results table in README.md from ml/artifacts, so no number is typed by hand."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
names = ("boundary", "phantom", "certainty", "expert")
m = {n: json.loads((ROOT / f"ml/artifacts/{n}_metrics.json").read_text()) for n in names}
old, new, p, c, x = m["boundary"]["old"], m["boundary"]["new"], m["phantom"], m["certainty"], m["expert"]
tone, was = new["by_skin_tone_all_sources"], old["by_skin_tone_all_sources"]
d = lambda r, k: f"{r[k]['dice_mean']:.2f}"  # noqa: E731


def edge(name: str, k: str) -> tuple[str, str, str]:
    a, b = old["held_out"], new["held_out"]
    return f"Wound edge, {name}", f"{b[k]['n']} held-out photos", f"Dice {d(a, k)} with the first model, **{d(b, k)}** now"


rows = [
    edge("a source it never trained on", "medetec"),
    edge("Colombia, new patients", "lutseg"),
    edge("US home visits, rough masks", "wseg"),
    edge("US foot clinic", "fuseg"),
    (
        "Darker against lighter skin",
        f"{tone['darker']['n']} and {tone['lighter']['n']} photos",
        f"Dice {d(tone, 'darker')} against {d(tone, 'lighter')}. It was {d(was, 'darker')} against {d(was, 'lighter')}. Still a gap",
    ),
    (
        "Two clinicians, same photo, over 10% apart",
        f"{x['photos']} photos, {x['clinicians']} clinicians",
        f"{x['same_wound_same_day']['share_over_10_percent']:.0%} of the time",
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
]
table = "\n".join(["| Test | On | Result |", "|---|---|---|", *(f"| {a} | {b} | {r} |" for a, b, r in rows)])
f = ROOT / "README.md"
f.write_text(
    re.sub(r"(<!-- results -->\n).*?(<!-- /results -->)", lambda k: f"{k[1]}\n{table}\n\n{k[2]}", f.read_text(), flags=re.S)
)
print(table)
