"""Can two photos of the same wound be compared? Answered before any change is shown."""

from __future__ import annotations

LIMITS = {  # (comparable up to, caution up to)
    "scale_ratio": (1.35, 1.9),
    "tilt_diff_deg": (12.0, 24.0),
    "white_diff": (45.0, 85.0),
}
LABELS = ["comparable", "caution", "not_comparable"]


def compare(a: dict, b: dict) -> dict:
    """a and b are quality reports as produced by quality.assess."""
    reasons, level = [], 0

    def add(lv: int, text: str) -> None:
        nonlocal level
        level = max(level, lv)
        if lv:
            reasons.append({"level": LABELS[lv], "text": text})

    if not a.get("marker") or not b.get("marker"):
        add(2, "One photo has no scale marker, so sizes cannot be matched.")
        return {"label": LABELS[level], "reasons": reasons, "values": {}}
    for name, q in (("Earlier", a), ("Later", b)):
        if q["grade"] == "C":
            failed = ", ".join(c["name"] for c in q["checks"] if c["level"] == "fail")
            add(2, f"{name} photo is grade C ({failed}).")
        elif q["grade"] == "B":
            add(1, f"{name} photo is grade B.")
    ma, mb = a["marker"], b["marker"]
    v = {
        "scale_ratio": max(ma["px_per_mm"], mb["px_per_mm"]) / min(ma["px_per_mm"], mb["px_per_mm"]),
        "tilt_diff_deg": abs(ma["tilt_deg"] - mb["tilt_deg"]),
        "white_diff": abs(ma["white"] - mb["white"]),
    }
    text = {
        "scale_ratio": "Taken from very different distances ({:.1f}x).",
        "tilt_diff_deg": "Camera angle differs by {:.0f} degrees.",
        "white_diff": "Lighting differs a lot between the photos.",
    }
    for k, x in v.items():
        ok, warn = LIMITS[k]
        add(0 if x <= ok else 1 if x <= warn else 2, text[k].format(x))
    return {"label": LABELS[level], "reasons": reasons, "values": {k: round(x, 2) for k, x in v.items()}}
