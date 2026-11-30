import calendar
import re
from datetime import date, timedelta

MONTHS = dict(zip(
    "january february march april may june july august september october november december".split(),
    range(1, 13),
))
HINDI = dict(zip(
    "जनवरी फरवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split(),
    MONTHS,
))
WORDS = {
    **HINDI, "पहले": "first", "पहला": "first", "दूसरे": "second",
    "शनिवार": "saturday", "रविवार": "sunday", "शुक्रवार": "friday",
    "सोमवार": "monday", "सप्ताहांत": "weekend", "वीकेंड": "weekend",
    "हज़ार": "thousand", "हजार": "thousand", "बजट": "budget",
    "रुपये": "rupees", "आठ": "8", "पाँच": "5", "पांच": "5",
    "दस": "10", "नौ": "9", "ग्यारह": "11", "छह": "6", "सात": "7", "बारह": "12", "पंद्रह": "15",
    "दो दिन": "2 days", "तीन दिन": "3 days", "एक दिन बाद": "one day later",
    "एक दिन पहले": "one day early", "पहाड़": "mountains", "समुद्र": "beaches",
    "राफ्टिंग": "rafting", "शांत": "peaceful", "शाकाहारी": "vegetarian",
    "दिल्ली": "delhi", "पटना": "patna", "मुंबई": "mumbai",
    "जयपुर": "jaipur", "लखनऊ": "lucknow", "चंडीगढ़": "chandigarh",
    "ज़्यादा पैदल": "limited walking", "ज्यादा पैदल": "limited walking",
    "कम चलना": "limited walking", "व्हीलचेयर": "wheelchair",
    "आरामदायक": "comfortable", "होटल": "hotel", "ट्रेन": "train",
    "उपलब्ध नहीं": "unavailable", "नहीं जा": "cannot travel",
    "सही है": "correct", "हाँ": "yes", "हां": "yes", "मंजूर": "approve", "मंज़ूर": "approve",
    "पसंद है": "pasand hai", "बदल": "change", "यात्रा": "trip",
    "दोस्त": "friends", "मिलना": "reunion",
}
CITIES = ("Delhi", "Patna", "Mumbai", "Jaipur", "Lucknow", "Chandigarh",
          "Bengaluru", "Pune", "Kolkata", "Chennai", "Ahmedabad", "Hyderabad",
          "Dehradun", "Kochi", "Agra", "Varanasi", "Indore", "Surat")
DAYS = list(calendar.day_name)
DATE_WORDS = r"20\d{2}-\d{2}-\d{2}|\d{1,2}(?:st|nd|rd|th)?\s+(?:" + "|".join(MONTHS) + r")(?:\s+20\d{2})?"

def normalize(raw):
    value = raw.lower().translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    for word, replacement in WORDS.items():
        value = value.replace(word, replacement)
    amounts = {"five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
               "ten": "10", "twelve": "12", "fifteen": "15", "twenty": "20",
               "paanch": "5", "saat": "7", "aath": "8", "das": "10"}
    value = re.sub(r"\b(" + "|".join(amounts) + r")(?=\s+(?:thousand|hazar|hazaar)\b)",
                   lambda match: amounts[match[0]], value)
    return re.sub(r"(?<=\d),(?=\d{3}\b)", "", value)

def month_year(value, today):
    match = re.search(r"\b(" + "|".join(MONTHS) + r")\b(?:\s+(20\d{2}))?", value)
    if not match:
        return None
    month = MONTHS[match[1]]
    return (int(match[2]) if match[2] else today.year + (month < today.month), month)

def exact(value, today):
    if re.fullmatch(r"20\d{2}-\d{2}-\d{2}", value):
        return date.fromisoformat(value)
    year, month = month_year(value, today)
    return date(year, month, int(re.match(r"\d+", value)[0]))

def calendar_patch(value, today, existing):
    patch = {}
    negative = re.compile(r"cannot|can't|unavailable|not free|nahi|nahin|cancel")
    matches = list(re.finditer(DATE_WORDS, value))
    if matches:
        start = exact(matches[0][0], today)
        end = exact(matches[-1][0], today)
        if end < start or (end - start).days > 90:
            raise ValueError("Please say a date range of up to 90 days in chronological order.")
        if negative.search(value) and len(matches) == 1:
            patch["unavailable"] = sorted(set(existing.get("unavailable", []) + [start.isoformat()]))
        else:
            patch.update(start=start.isoformat(), end=end.isoformat())
    weekend = re.search(r"\b(first|second|third|fourth|next|this)\s+weekend\b", value)
    if weekend and not matches:
        ordinal = weekend[1]
        month = month_year(value, today)
        if ordinal in ("next", "this"):
            offset = (5 - today.weekday()) % 7
            start = today + timedelta(days=offset + (7 if ordinal == "next" else 0))
        elif month:
            first = date(*month, 1)
            offset = ("first", "second", "third", "fourth").index(ordinal) * 7
            start = first + timedelta(days=(5 - first.weekday()) % 7 + offset)
        else:
            start = None
        if start:
            patch.update(start=start.isoformat(), end=(start + timedelta(days=1)).isoformat())
    excluded = set(existing.get("excluded_weekdays", []))
    for index, day in enumerate(DAYS):
        word = day.lower()
        if re.search(rf"(?:cannot travel|can't travel|unavailable|not free)\s+(?:on\s+)?{word}|{word}[^,.]{{0,22}}(?:nahi|nahin|cancel)", value):
            excluded.add(index)
    if excluded:
        patch["excluded_weekdays"] = sorted(excluded)
    for key, term in (("arrival", r"arriv\w*|join|aaung\w*"), ("departure", r"return|leave|wapas")):
        for index, day in enumerate(DAYS):
            if re.search(rf"(?:{term})[^,.]{{0,24}}{day.lower()}|{day.lower()}[^,.]{{0,22}}(?:{term})", value):
                patch[key + "_weekday"] = index
    return patch

def extract(raw, today, existing):
    value = normalize(raw)
    patch = calendar_patch(value, today, existing)
    questions = []
    budgets = set()
    pattern = r"(?:₹\s*|\bbudget(?:\s+(?:of|is|hai|under|kam|maximum|limit|mera|around))?\s*|\brs\.?\s*)(\d+(?:\.\d+)?)\s*(thousand|hazar|hazaar|k)?"
    for match in re.finditer(pattern, value):
        budgets.add(int(float(match[1]) * (1000 if match[2] else 1)))
    for match in re.finditer(r"\b(\d+(?:\.\d+)?)\s*(thousand|hazar|hazaar|k|rupees)\b", value):
        budgets.add(int(float(match[1]) * (1 if match[2] == "rupees" else 1000)))
    if not budgets and "budget" in value:
        budgets = {int(num) for num in re.findall(r"\b\d{3,6}\b", value) if int(num) >= 500}
    if len(budgets) > 1 or any(x < 500 or x > 1000000 for x in budgets):
        options = " or ".join(f"₹{amount:,}" for amount in sorted(budgets))
        questions.append(f"Did you mean {options}? Please say one maximum budget in rupees.")
    elif budgets:
        patch["budget"] = budgets.pop()
    for city in CITIES:
        if re.search(rf"\b{city.lower()}\b", value):
            patch["city"] = city
            break
    name = re.search(r"(?:my name is|mera naam|मेरा नाम)\s+([\w-]+)", raw, re.I)
    if name:
        patch["name"] = name[1].title()
    duration = re.search(r"\b([1-7])\s*(?:days?|din)\b", value)
    if duration and not re.search(r"\b(?:later|baad|early)\b", value):
        patch["duration"] = int(duration[1])
    for key, pattern in (
        ("late", r"(?:one|1|ek) day later|(?:ek|1) din baad"),
        ("early", r"(?:one|1|ek) day early|(?:ek|1) din pehle"),
    ):
        if re.search(pattern, value):
            patch[key] = 1
    if re.search(r"arriv\w*[^,.]{0,16}(?:one|1) day earlier|पहले पहुँच", value):
        patch["late"] = 0
        patch["arrival_weekday"] = None
    if re.search(r"return[^,.]{0,16}(?:one|1) day later", value):
        patch["early"] = 0
        patch["departure_weekday"] = None
    dictionaries = {
        "categories": {"mountains": r"mountain|pahad|hill", "beaches": r"beach|samundar",
                       "countryside": r"countryside|village", "cities": r"\bcit(?:y|ies)\b",
                       "religious": r"temple|religious|mandir"},
        "activities": {"rafting": r"rafting", "adventure": r"adventure", "trekking": r"trek",
                       "sightseeing": r"sightseeing|ghoom", "cafés": r"caf[eé]|restaurant",
                       "shopping": r"shopping", "relaxation": r"peaceful|shaant|shant|relax",
                       "culture": r"cultur|heritage|museum"},
        "transport": {"train": r"\btrain\b", "air": r"flight|airplane", "road": r"taxi|car|bus"},
        "stay": {"comfortable": r"comfortable|comfort|aaramdayak", "hotel": r"\bhotel\b",
                 "homestay": r"homestay", "resort": r"resort"},
        "access": {"limited walking": r"limited walking|short walk|paidal|mobility|walking.{0,16}difficult",
                   "step-free": r"wheelchair|step.free|accessible accommodation",
                   "comfortable transport": r"comfortable (?:transport|travel|train)"},
        "diet": {"vegetarian": r"vegetarian|shakahari", "vegan": r"vegan",
                 "jain": r"\bjain\b", "halal": r"halal", "gluten-free": r"gluten.free"},
    }
    for field, entries in dictionaries.items():
        found = [label for label, pattern in entries.items() if re.search(pattern, value)]
        if found:
            patch[field] = sorted(set(existing.get(field, []) + found))
    if re.search(r"international|abroad|videsh", value):
        patch["scope"] = "international"
    elif re.search(r"domestic|within india|bharat", value):
        patch["scope"] = "domestic"
    return patch, questions

def missing(prefs):
    for key, prompt in (
        ("city", "Which city will you travel from?"),
        ("start", "What dates are you available? Say an exact range, or first weekend of December."),
        ("budget", "What is your maximum budget per person, in rupees?"),
    ):
        if not prefs.get(key):
            return prompt
    return None

def room_details(raw, today):
    value = normalize(raw)
    reunion = bool(re.search(r"reunion|retired|purane|school friends|alumni", value))
    month = month_year(value, today)
    label = f"{calendar.month_name[month[1]]} {month[0]}" if month else ""
    size = re.search(r"\b(\d{1,2}|five|six|paanch|panch)\s+(?:people|members|friends|log|purane)", value)
    sizes = {"five": 5, "six": 6, "paanch": 5, "panch": 5}
    party = (int(size[1]) if size[1].isdigit() else sizes[size[1]]) if size else None
    explicit = re.search(r"(?:called|named|naam)\s+(.+?)(?:\s+in\s+\w+|[.!?]|$)", raw, re.I)
    name = explicit[1].strip() if explicit else (
        ("College " if "college" in value else "") + ("Reunion" if reunion else "Group Trip")
        if re.search(r"create|trip|reunion|banana", value) else raw.strip()
    )
    return {"title": name[:80] or "Group Trip", "mode": "reunion" if reunion else "trip",
            "month": label, "target_size": party}
