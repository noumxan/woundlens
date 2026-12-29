"""The stall game's photos and the phone test analysis. The rows below are made up to check the arithmetic."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def tool():
    spec = importlib.util.spec_from_file_location("phone", ROOT / "tools/analyse_phone_test.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_phone_results_are_added_up_correctly(tool, tmp_path):
    head = "at,card,true_cm2,measured_cm2,grade,outline,sure,shown_on,device\n"
    made_up = [
        "x,1,4,4.4,A,model,true,screen,made up",  # 10% over
        "x,2,10,9,A,model,true,paper,made up",  # 10% under
        "x,3,2,2,B,model,true,paper,made up",  # exact
        "x,4,12,20,A,edited,true,paper,made up",  # a person moved the edge, so it does not count
        "x,5,6,,A,none,false,paper,made up",  # missed
        "x,11,0,,A,none,false,paper,made up",
        "x,13,0,1.5,A,model,true,paper,made up",  # fooled
    ]
    f = tmp_path / "made-up-phone.csv"
    f.write_text(head + "\n".join(made_up))
    s = tool.summary(tool.read([f]))
    assert s["all"]["n"] == 3 and s["all"]["mape"] == pytest.approx(20 / 3) and s["all"]["bias"] == pytest.approx(0)
    assert (s["missed"], s["edited_by_hand"], s["tricks"], s["fooled"]) == (1, 1, 2, 1)
    assert s["phone"]["made-up-phone"]["n"] == 3 and s["shown_on"]["screen"]["bias"] == pytest.approx(10)


def test_the_stall_game_tells_the_truth():
    rounds = json.loads((ROOT / "frontend/src/fest.json").read_text())
    for r in rounds:
        change = r["true"][1] / r["true"][0] - 1
        assert r["truth"] == ("same" if abs(change) < 0.05 else "smaller" if change < 0 else "larger")
        assert all((ROOT / f"frontend/public/fest/{r['id']}{k}.jpg").exists() for k in "ab")
