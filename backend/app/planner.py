from collections import Counter
from datetime import date, timedelta

WEIGHTS = {"categories": .25, "activities": .25, "travel": .20, "budget": .20, "stay": .10}
FAIRNESS = (.65, .35)
DAY = timedelta(days=1)

def dates(start, end):
    return [start + DAY * n for n in range((end - start).days + 1)]

def span(member, start, end):
    p = member["prefs"]
    arrival = start + DAY * p.get("late", 0)
    departure = end - DAY * p.get("early", 0)
    if p.get("arrival_weekday") is not None:
        arrival = next((d for d in dates(start, end) if d.weekday() == p["arrival_weekday"]), end + DAY)
    if p.get("departure_weekday") is not None:
        departure = next((d for d in reversed(dates(start, end)) if d.weekday() == p["departure_weekday"]), start - DAY)
    return arrival, departure

def schedule(members, start, end):
    spans = {}
    for m in members:
        p = m["prefs"]
        a, b = span(m, start, end)
        if a > b or a.isoformat() < p["start"] or b.isoformat() > p["end"]:
            return None
        if any(d.isoformat() in p.get("unavailable", []) or d.weekday() in p.get("excluded_weekdays", [])
               for d in dates(a, b)):
            return None
        spans[m["id"]] = (a, b)
    return spans if max(a for a, _ in spans.values()) <= min(b for _, b in spans.values()) else None

def overlap(selected, offered):
    return len(set(selected) & set(offered)) / len(selected) if selected else 1

def individual(m, dest, a, b, reunion):
    p = m["prefs"]
    needs = p.get("access", [])
    if p.get("scope") == "international":
        return "The catalogue covers Indian destinations."
    if needs and (not dest["access"] or "step-free" in needs and dest["access"] < 2):
        return "Some destinations cannot meet the mobility requirements."
    if set(p.get("diet", [])) - set(dest["diets"]):
        return "Some meal requirements cannot be accommodated."
    nights = (b - a).days
    activities = set(p.get("activities", [])) & set(dest["activities"])
    if "limited walking" in needs or "step-free" in needs:
        activities -= {"trekking", "adventure", "rafting"}
    activity = next((x for x in ("rafting", "trekking", "adventure", "culture", "sightseeing", "cafés", "relaxation")
                     if x in activities), "relaxation" if reunion or needs else "sightseeing")
    distance_cost = 450 if p["city"] == dest["hub"] else 900 if p["city"] in {"Delhi", "Chandigarh", "Jaipur", "Dehradun", "Agra"} else 1950
    travel = dest["travel"] + distance_cost + (350 if "comfortable transport" in needs else 0)
    lodging = nights * (dest["stay"] + (200 if "step-free" in needs else 0))
    meals = (nights + 1) * 450
    activities_cost = 850 if activity in {"rafting", "trekking", "adventure"} else 300
    total = travel + lodging + meals + activities_cost
    if total > p["budget"]:
        return "Some options exceed at least one private spending limit."
    transport = next((x for x in p.get("transport", []) if x in dest["transport"]), "train")
    breakdown = {
        "categories": overlap(p.get("categories", []), dest["categories"]),
        "activities": overlap(p.get("activities", []), activities),
        "travel": .7 * max(.15, 1 - travel / 8500) + .3 * overlap(p.get("transport", []), dest["transport"]),
        "budget": max(.25, 1 - .65 * total / p["budget"]),
        "stay": overlap(p.get("stay", []), dest["stays"]),
    }
    score = sum(WEIGHTS[key] * value for key, value in breakdown.items())
    if p.get("duration"):
        score *= 1 - min(.15, abs(p["duration"] - nights - 1) * .03)
    return {
        "city": p["city"], "arrival": a.isoformat(), "departure": b.isoformat(),
        "transport": transport, "stay": next((s for s in p.get("stay", []) if s in dest["stays"]), "hotel"),
        "access": needs, "diet": p.get("diet", []), "activity": activity,
        "score": round(score * 100, 1), "total": total,
        "costs": {"return transport": travel, "accommodation": lodging, "meals": meals, "activities": activities_cost},
    }

def evaluate(members, dest, start, end, reunion, fairness=FAIRNESS, prior_meeting=None):
    spans = schedule(members, start, end)
    if spans is None:
        return "The group has no shared day in this date window."
    personal = {}
    for m in members:
        plan = individual(m, dest, *spans[m["id"]], reunion)
        if isinstance(plan, str):
            return plan
        personal[m["id"]] = plan
    scores = [p["score"] for p in personal.values()]
    average = sum(scores) / len(scores)
    lowest = min(scores)
    common = max(a for a, _ in spans.values())
    if prior_meeting:
        previous = date.fromisoformat(prior_meeting)
        if common <= previous <= min(b for _, b in spans.values()):
            common = previous
    timeline = []
    for d in dates(start, end):
        attendees = [m for m in members if spans[m["id"]][0] <= d <= spans[m["id"]][1]]
        options = sorted({personal[m["id"]]["activity"] for m in attendees})
        timeline.append({"date": d.isoformat(), "morning": dest["attraction"], "options": options,
                         "meal": dest["meal"] if d == common else "Meal and rest at your own pace",
                         "meeting": "12:30 · Meet at lodging reception" if d == common else "Flexible local transfers"})
    return {
        "destination": dest, "start": start.isoformat(), "end": end.isoformat(),
        "common_day": common.isoformat(), "personal": personal, "timeline": timeline,
        "total": sum(p["total"] for p in personal.values()), "score": round(fairness[0] * average + fairness[1] * lowest, 1),
        "average": round(average, 1), "minimum": lowest,
        "reason": f"{dest['name']} fits the confirmed constraints and offers {', '.join(sorted({p['activity'] for p in personal.values()}))}. Everyone can meet on {common.isoformat()}.",
        "compromises": sorted({
            label for m in members for field, label in (
                ("categories", "Some preferred destination types differ from this option."),
                ("activities", "Some interests need an alternative activity."),
                ("transport", "Some preferred transport modes need an alternative."),
                ("stay", "Some lodging preferences need an alternative."),
            ) if set(m["prefs"].get(field, [])) - set(dest.get({"stay": "stays"}.get(field, field), []))
        }),
    }

def rank(members, catalogue, reunion=False):
    if not members or not all(m.get("confirmed") for m in members):
        return [], ["Every member needs to confirm their preferences first."], None
    outer_start = min(date.fromisoformat(m["prefs"]["start"]) for m in members)
    outer_end = max(date.fromisoformat(m["prefs"]["end"]) for m in members)
    start = max(date.fromisoformat(m["prefs"]["start"]) for m in members) - 6 * DAY
    end = min(date.fromisoformat(m["prefs"]["end"]) for m in members) + 6 * DAY
    candidates, rejected = [], Counter()
    for dest in catalogue:
        feasible = []
        for day in dates(max(start, outer_start), min(end, outer_end)):
            for length in range(dest["min"], dest["max"] + 1):
                last = day + DAY * (length - 1)
                if last > outer_end:
                    continue
                result = evaluate(members, dest, day, last, reunion)
                if isinstance(result, str):
                    rejected[result] += 1
                else:
                    feasible.append(result)
        if feasible:
            candidates.append(min(feasible, key=order))
    if not candidates and not rejected:
        rejected["The confirmed availability windows do not support any catalogue trip duration."] += 1
    question = None if candidates else (
        "Could a different date window or a shorter trip work? Each member can confirm a change to their own availability or other requirements."
    )
    return sorted(candidates, key=order)[:6], list(rejected), question

def order(plan):
    return (-plan["score"], -plan["minimum"], plan["total"], plan["start"], plan["destination"]["id"])

def approval_signature(plan, member_id):
    p = plan["personal"][member_id]
    events = [(d["date"], d["morning"], d["meal"], d["meeting"]) for d in plan["timeline"]
              if p["arrival"] <= d["date"] <= p["departure"]]
    return (plan["destination"]["id"], {k: v for k, v in p.items() if k != "score"}, events)