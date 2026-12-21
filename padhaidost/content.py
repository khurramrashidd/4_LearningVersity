"""Built-in learning content (data/*.json): the question bank, scholarships, free
courses, exams, careers, state literacy, first lessons, language basics and
flashcard decks. Loaded once, read-only."""

from __future__ import annotations

import json

from . import DATA
from .quiz import LEVELS, today_ist, tr

QUESTIONS: list[dict] = []
BY_ID: dict[str, dict] = {}
SCHOLARSHIPS: list[dict] = []
STATE_PORTALS: list[list] = []
MORE_LINKS: list[list] = []
COURSES: list[dict] = []
EXAMS: list[dict] = []
EXAM_NOTE: dict = {}
CAREERS: list[dict] = []
STATES: dict = {}
FLN: dict = {}
LANGUAGES: dict = {}
DECKS: list[dict] = []
CHECKED = ""


def _read(name: str) -> dict:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def load() -> None:
    global CHECKED
    if QUESTIONS:
        return
    QUESTIONS.extend(_read("questions.json")["questions"])
    BY_ID.update({q["id"]: q for q in QUESTIONS})
    sch = _read("scholarships.json")
    CHECKED = sch["checked"]
    SCHOLARSHIPS.extend(sch["items"])
    STATE_PORTALS.extend(sch["states"])
    MORE_LINKS.extend(sch["more"])
    COURSES.extend(_read("courses.json")["items"])
    ex = _read("exams.json")
    EXAMS.extend(ex["items"])
    EXAM_NOTE.update(ex["note"])
    CAREERS.extend(_read("careers.json")["items"])
    STATES.update(_read("state_literacy.json"))
    FLN.update(_read("fln.json"))
    LANGUAGES.update(_read("languages.json"))
    DECKS.extend(_read("decks.json")["decks"])


def counts() -> dict:
    load()
    out: dict = {}
    for q in QUESTIONS:
        out.setdefault(q["level"], {}).setdefault(q["subject"], 0)
        out[q["level"]][q["subject"]] += 1
    return out


def bank(extra: list[dict] | None = None) -> list[dict]:
    """The built-in bank plus approved teacher questions."""
    load()
    return QUESTIONS + list(extra or [])


# ------------------------------------------------------------------ scholarships
SCH_LEVELS = ("school", "ug", "pg", "phd", "abroad")
SCH_GROUPS = ("all", "girls", "sc", "obc", "disability", "orphan", "ner")


def scholarship(slug: str) -> dict | None:
    load()
    return next((s for s in SCHOLARSHIPS if s["slug"] == slug), None)


def find_scholarships(level: str = "", group: str = "", income: float | None = None, q: str = "") -> list[dict]:
    """Schemes that may fit. group 'all' schemes are open to everyone; income is in lakh a year."""
    load()
    q = (q or "").strip().lower()
    out = []
    for s in SCHOLARSHIPS:
        if level and level not in s["levels"]:
            continue
        if group and group != "all" and group not in s["groups"] and "all" not in s["groups"]:
            continue
        if income is not None and s.get("income") is not None and income > s["income"]:
            continue
        if q and q not in json.dumps(s["name"], ensure_ascii=False).lower() and q not in s["slug"]:
            continue
        out.append(s)
    return out


# ------------------------------------------------------------------ courses, exams, careers
def find_courses(level: str = "", lang: str = "") -> list[dict]:
    load()
    return [c for c in COURSES if (not level or level in c["levels"]) and (not lang or lang in c["langs"])]


def exam(slug: str) -> dict | None:
    load()
    return next((e for e in EXAMS if e["slug"] == slug), None)


def career(slug: str) -> dict | None:
    load()
    return next((c for c in CAREERS if c["slug"] == slug), None)


def phrase_of_day(lang: str = "en") -> dict:
    load()
    phrases = LANGUAGES["phrases"]
    p = phrases[today_ist().toordinal() % len(phrases)]
    return {"en": p["en"], "hi": p["hi"], "ur": p["ur"], "main": tr(p, lang)}


def deck(deck_id: str) -> dict | None:
    load()
    return next((d for d in DECKS if d["id"] == deck_id), None)


def level_ok(level: str) -> str:
    return level if level in LEVELS else ""
