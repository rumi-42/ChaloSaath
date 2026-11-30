import json
from datetime import date
from pathlib import Path

import pytest

from app.language import extract, missing, room_details
from app.planner import evaluate, rank

TODAY = date(2026, 11, 29)
CATALOGUE = json.loads((Path(__file__).parents[1] / "app/destinations.json").read_text(encoding="utf-8"))
RISHIKESH = CATALOGUE[0]

def member(identifier="a", **patch):
    return {"id": identifier, "confirmed": True, "prefs": {
        "city": "Delhi", "start": "2026-12-05", "end": "2026-12-07", "budget": 9000, **patch
    }}

@pytest.mark.parametrize("utterance, city, budget", [
    ("I am from Delhi, first weekend in December, budget ₹8,000, mountains.", "Delhi", 8000),
    ("मैं पटना से हूँ, दिसंबर के पहले वीकेंड पर और बजट आठ हजार रुपये है, पहाड़।", "Patna", 8000),
    ("Mumbai se aungi, December first weekend free hoon, budget 10 hazaar.", "Mumbai", 10000),
])
def test_extract(utterance, city, budget):
    patch, prompts = extract(utterance, TODAY, {})
    assert not prompts
    assert (patch["city"], patch["budget"], patch["start"], patch["end"]) == (city, budget, "2026-12-05", "2026-12-06")

def test_corrections_and_questions():
    base = member()["prefs"]
    patch, prompts = extract("Nahi budget ₹10,000. 6 December to 8 December.", TODAY, base)
    assert not prompts
    assert base | patch == base | {"budget": 10000, "start": "2026-12-06", "end": "2026-12-08"}
    ambiguous, questions = extract("₹5000 or ₹15000", TODAY, base)
    assert "budget" not in ambiguous and "₹5,000 or ₹15,000" in questions[0]
    assert missing({}) == "Which city will you travel from?"
    assert room_details("Create a reunion for five friends in December", TODAY)["target_size"] == 5

def test_no_shared_date():
    options, conflicts, question = rank([member(end="2026-12-05"), member("b", start="2026-12-07")], CATALOGUE)
    assert not options and conflicts and question

def test_caps_and_access_are_hard():
    assert not rank([member(budget=500)], CATALOGUE)[0]
    options, _, _ = rank([member(access=["step-free"])], CATALOGUE)
    assert options and all(p["destination"]["access"] == 2 for p in options)
    assert not rank([member(scope="international")], CATALOGUE)[0]

def test_personal_timing_and_parallel_activities():
    group = [member("a", activities=["rafting"], early=1), member("b", access=["limited walking"], late=1)]
    plan = evaluate(group, RISHIKESH, date(2026, 12, 5), date(2026, 12, 7), True)
    assert isinstance(plan, dict)
    assert plan["common_day"] == "2026-12-06"
    assert plan["personal"]["b"]["arrival"] == "2026-12-06"
    assert plan["personal"]["a"]["departure"] == "2026-12-06"
    assert set(plan["timeline"][1]["options"]) == {"rafting", "relaxation"}
    assert plan["total"] == sum(p["total"] for p in plan["personal"].values())

def test_fairness_can_change_winner():
    common = RISHIKESH | {"activities": ["sightseeing", "rafting"], "categories": ["mountains"]}
    majority = common | {"id": "majority", "activities": ["sightseeing", "culture"], "categories": ["cities"]}
    compromise = common | {"id": "compromise", "activities": ["sightseeing", "rafting"], "categories": ["cities", "mountains"]}
    group = [member(str(i), activities=["sightseeing", "culture"], categories=["cities"]) for i in range(4)]
    group.append(member("minority", activities=["rafting"], categories=["mountains"]))
    start, end = date(2026, 12, 5), date(2026, 12, 6)
    a, b = [evaluate(group, d, start, end, False) for d in (majority, compromise)]
    assert a["average"] > b["average"]
    assert a["minimum"] < b["minimum"]
    assert a["score"] < b["score"]
    assert rank(group, [majority, compromise])[0][0]["destination"]["id"] == "compromise"
