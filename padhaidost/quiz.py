"""PadhaiDost learning rules. Pure functions (no HTTP, no storage), so every rule is
easy to test: picking and shuffling questions, grading, the daily challenge, mock
tests, streaks and badges, class-quiz join codes and checks on AI-made questions."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import random
import re
import secrets
from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

LEVELS = ("p", "m", "s", "h", "g")  # Class 1-5, 6-8, 9-10, 11-12/entrance, general
SUBJECTS = {
    "p": ("maths", "evs", "english"),
    "m": ("maths", "science", "social", "english"),
    "s": ("maths", "science", "social"),
    "h": ("physics", "chemistry", "biology", "maths"),
    "g": ("gk", "digital", "money"),
}
ALL_SUBJECTS = ("maths", "evs", "english", "science", "social", "physics", "chemistry", "biology", "gk", "digital", "money")
DAILY_SIZE = 5
MOCK_SIZE = 20
MOCK_MINUTES = 20
PASS_PERCENT = 60
BADGES = (3, 7, 30, 100)  # streak days
JOIN_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L
CRISIS = re.compile(r"suicid|kill (my|him|her)self|end (my|it all)|self.?harm|want to die|don'?t want to live|"
                    r"आत्महत्या|ख़ुदकुशी|खुदकुशी|मरना चाहत|जान दे|जीना नहीं|خودکشی|مرنا چاہت|جان دے|جینا نہیں", re.I)


# ------------------------------------------------------------------ time
def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime | None) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds") if dt else ""


def parse_dt(value) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=IST)
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=IST)


def parse_date(value) -> date | None:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    try:
        return date.fromisoformat(str(value or "")[:10])
    except ValueError:
        return None


def today_ist() -> date:
    return now().astimezone(IST).date()


# ------------------------------------------------------------------ picking and showing questions
def filter_bank(bank: list[dict], level: str = "", subject: str = "") -> list[dict]:
    return [q for q in bank if (not level or q["level"] == level) and (not subject or q["subject"] == subject)]


def pick(bank: list[dict], n: int, seed: str = "", level: str = "", subject: str = "", exclude=()) -> list[dict]:
    """n questions, the same ones for the same seed (so a link can be shared)."""
    pool = [q for q in filter_bank(bank, level, subject) if q["id"] not in set(exclude)]
    rng = random.Random(seed) if seed else random.Random(secrets.randbits(64))
    rng.shuffle(pool)
    return pool[:max(0, n)]


def order_for(qid: str, seed: str, n: int = 4) -> list[int]:
    """Option order for one question. The bank stores answers in fixed places, so
    options are always shown shuffled and the position never gives the answer away."""
    order = list(range(n))
    random.Random(f"{seed}:{qid}").shuffle(order)
    return order


def tr(obj, lang: str) -> str:
    if isinstance(obj, dict):
        return obj.get(lang) or obj.get("en") or ""
    return str(obj or "")


def present(q: dict, lang: str = "en", seed: str = "x") -> dict:
    """A question for the screen: options shuffled, each with its original index (i)."""
    order = order_for(q["id"], seed, len(q["opts"]))
    return {"id": q["id"], "level": q["level"], "subject": q["subject"], "q": tr(q["q"], lang),
            "opts": [{"i": i, "text": tr(q["opts"][i], lang)} for i in order], "source": q.get("source", "bank")}


def grade(answers: dict, by_id: dict, lang: str = "en", ids: list[str] | None = None) -> dict:
    """answers maps question id -> chosen original option index (or None). Questions in
    ids that were left blank count as wrong."""
    ids = list(ids) if ids is not None else list(answers)
    results, score = [], 0
    for qid in ids:
        q = by_id.get(qid)
        if not q:
            continue
        try:
            chosen = int(answers.get(qid)) if answers.get(qid) not in (None, "") else None
        except (TypeError, ValueError):
            chosen = None
        ok = chosen == q["ans"]
        score += ok
        results.append({"id": qid, "chosen": chosen, "answer": q["ans"], "ok": ok,
                        "answer_text": tr(q["opts"][q["ans"]], lang), "explanation": tr(q["exp"], lang)})
    total = len(results)
    return {"score": score, "total": total, "percent": round(100 * score / total) if total else 0, "results": results}


def daily_ids(bank: list[dict], day: date, level: str = "") -> list[str]:
    """Five questions for the day, the same for everyone who picks the same level."""
    pool = filter_bank(bank, level if level in LEVELS else "")
    rng = random.Random(f"daily:{day.isoformat()}:{level}")
    return [q["id"] for q in rng.sample(pool, min(DAILY_SIZE, len(pool)))]


# ------------------------------------------------------------------ streaks and badges
def streak(days) -> int:
    """Days in a row up to today (or up to yesterday, so a streak survives until midnight)."""
    have = {d if isinstance(d, date) else parse_date(d) for d in days}
    have.discard(None)
    today = today_ist()
    cur = today if today in have else today - timedelta(days=1)
    n = 0
    while cur in have:
        n += 1
        cur -= timedelta(days=1)
    return n


def badges(n: int) -> list[int]:
    return [b for b in BADGES if n >= b]


# ------------------------------------------------------------------ mock tests (signed, so answers cannot be swapped)
def _sign(payload: str, secret: str) -> str:
    return hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()[:32]


def mock_token(ids: list[str], secret: str, started: datetime | None = None, level: str = "", subject: str = "") -> str:
    """A signed, URL-safe token carrying the question ids and start time, so answers cannot be
    swapped and a late submission is detected without storing anything on the server."""
    raw = json.dumps({"ids": ids, "t": iso(started or now()), "l": level, "s": subject}, separators=(",", ":"))
    body = base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")
    return f"{body}.{_sign(body, secret)}"


def read_mock_token(token: str, secret: str) -> dict | None:
    body, _, sig = (token or "").rpartition(".")
    if not body or not secrets.compare_digest(sig, _sign(body, secret)):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    started = parse_dt(data.get("t"))
    if not started or not isinstance(data.get("ids"), list):
        return None
    data["started"] = started
    data["late"] = now() > started + timedelta(minutes=MOCK_MINUTES, seconds=90)
    return data


# ------------------------------------------------------------------ class quizzes
def join_code() -> str:
    return "".join(secrets.choice(JOIN_ALPHABET) for _ in range(6))


def clean_code(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())[:6]


def custom_question(form: dict, n: int) -> dict | None:
    """One teacher-written question from a form row (q_<n>, a_<n>..d_<n>, ans_<n>)."""
    q = str(form.get(f"q_{n}") or "").strip()[:300]
    opts = [str(form.get(f"{k}_{n}") or "").strip()[:120] for k in "abcd"]
    if not q or not all(opts) or len(set(o.lower() for o in opts)) < 4:
        return None
    try:
        ans = "abcd".index(str(form.get(f"ans_{n}") or "a").lower())
    except ValueError:
        ans = 0
    return {"q": {"en": q}, "opts": [{"en": o} for o in opts], "ans": ans,
            "exp": {"en": str(form.get(f"exp_{n}") or "").strip()[:300]}}


# ------------------------------------------------------------------ AI-made practice questions
def parse_ai_questions(text: str, limit: int = 10) -> list[dict]:
    """Keep only well-formed multiple-choice questions from an AI reply (JSON list)."""
    m = re.search(r"\[.*\]", text or "", re.S)
    if not m:
        return []
    try:
        raw = json.loads(m.group(0))
    except ValueError:
        return []
    out = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        q = str(item.get("q") or item.get("question") or "").strip()
        opts = item.get("options") or item.get("opts")
        ans = item.get("answer", item.get("ans"))
        if not q or not isinstance(opts, list) or len(opts) != 4:
            continue
        opts = [str(o).strip()[:160] for o in opts]
        if not all(opts) or len({o.lower() for o in opts}) < 4:
            continue
        if isinstance(ans, str) and ans.strip().upper() in "ABCD" and len(ans.strip()) == 1:
            ans = "ABCD".index(ans.strip().upper())
        elif isinstance(ans, str) and ans.strip().isdigit():
            ans = int(ans.strip())
        elif isinstance(ans, str) and ans in opts:
            ans = opts.index(ans)
        if not isinstance(ans, int) or not 0 <= ans < 4:
            continue
        if CRISIS.search(q):
            continue
        out.append({"q": q[:300], "options": opts, "answer": ans, "explanation": str(item.get("explanation") or "").strip()[:400]})
        if len(out) >= limit:
            break
    return out
