"""O5 task study: eight fictional timelines, half shown with evidence and half without.

Counterbalancing: each participant sees each timeline once. Odd and even
participants get opposite conditions for the same timeline, and which
condition comes first alternates every two participants.

Each point is (day, measured area, photo grade, comparable with previous).
The truth is known because the data is made up. In "trap" timelines the last
photo is unreliable, so the measured area moves although the wound did not.
"""

from __future__ import annotations

import re

OPTIONS = ["improving", "worsening", "cannot_tell"]
T = [
    {
        "id": "T1",
        "trap": False,
        "answer": "improving",
        "points": [(0, 9.8, "A", True), (8, 8.1, "A", True), (15, 6.6, "B", True), (22, 5.0, "A", True)],
    },
    {
        "id": "T2",
        "trap": True,
        "answer": "cannot_tell",
        "why": "Steep angle or curled marker",
        "points": [(0, 8.4, "A", True), (7, 7.6, "A", True), (14, 6.9, "A", True), (21, 10.7, "C", False)],
    },
    {
        "id": "T3",
        "trap": False,
        "answer": "worsening",
        "points": [(0, 5.2, "A", True), (7, 5.6, "A", True), (15, 6.7, "A", True), (22, 8.1, "B", True)],
    },
    {
        "id": "T4",
        "trap": True,
        "answer": "cannot_tell",
        "why": "Photo too blurred to trace",
        "points": [(0, 6.1, "A", True), (7, 6.0, "B", True), (14, 5.8, "A", True), (22, 3.4, "C", False)],
    },
    {
        "id": "T5",
        "trap": False,
        "answer": "improving",
        "points": [(0, 12.4, "B", True), (7, 10.9, "A", True), (14, 8.8, "A", True), (21, 7.1, "A", True)],
    },
    {
        "id": "T6",
        "trap": True,
        "answer": "cannot_tell",
        "why": "Taken from very different distances",
        "points": [(0, 7.2, "A", True), (8, 6.6, "A", True), (15, 6.3, "B", True), (22, 9.0, "C", False)],
    },
    {
        "id": "T7",
        "trap": False,
        "answer": "worsening",
        "points": [(0, 3.9, "A", True), (7, 4.4, "B", True), (14, 5.1, "A", True), (21, 6.4, "A", True)],
    },
    {
        "id": "T8",
        "trap": True,
        "answer": "cannot_tell",
        "why": "Too dark to judge the wound edge",
        "points": [(0, 9.1, "A", True), (7, 9.3, "A", True), (14, 9.0, "A", True), (21, 5.9, "C", False)],
    },
]


def valid(code: str) -> bool:
    return bool(re.fullmatch(r"P\d{2}", code))


def plan(code: str) -> list[dict]:
    n = int(code[1:])
    # pairs share a type (trap or not), so each condition gets two traps and two honest timelines
    first = [T[0], T[1], T[6], T[7]]
    second = [T[4], T[5], T[2], T[3]]
    a, b = ("evidence", "measurement") if n % 2 else ("measurement", "evidence")
    blocks = [(first, a), (second, b)]
    if (n // 2) % 2:
        blocks.reverse()
    out = []
    for tasks, cond in blocks:
        k = n % 4
        for t in tasks[k:] + tasks[:k]:
            pts = [
                {"day": d, "area": ar, **({"grade": g, "comparable": c} if cond == "evidence" else {})}
                for d, ar, g, c in t["points"]
            ]
            out.append(
                {"id": t["id"], "condition": cond, "points": pts, "why": t.get("why") if cond == "evidence" else None}
            )
    return out


def mark(code: str, task: str, condition: str, answer: str) -> bool | None:
    if task == "sus":
        if not re.fullmatch(r"([1-5],){9}[1-5]", answer):
            raise ValueError("SUS needs ten scores from 1 to 5.")
        return None
    if {"id": task, "c": condition} not in [{"id": t["id"], "c": t["condition"]} for t in plan(code)]:
        raise ValueError("That task is not in this participant's plan.")
    if answer not in OPTIONS:
        raise ValueError("Unknown answer.")
    return answer == next(t["answer"] for t in T if t["id"] == task)
