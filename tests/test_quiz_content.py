"""Question bank, quiz engine and the checked content files."""

import re
from datetime import date, timedelta

import pytest

from padhaidost import content, quiz

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
ARABIC = re.compile(r"[\u0600-\u06FF]")


def test_bank_size_and_shape():
    bank = content.bank()
    assert len(bank) >= 300
    ids = [q["id"] for q in bank]
    assert len(ids) == len(set(ids))
    for q in bank:
        assert q["level"] in quiz.LEVELS
        assert q["subject"] in quiz.SUBJECTS[q["level"]], q["id"]
        assert len(q["opts"]) == 4 and 0 <= q["ans"] < 4, q["id"]
        for part in [q["q"], q["exp"], *q["opts"]]:
            assert set(part) == {"en", "hi", "ur"} and all(part.values()), q["id"]
        assert DEVANAGARI.search(q["q"]["hi"]) or q["subject"] in ("maths",), q["id"]
        assert ARABIC.search(q["q"]["ur"]) or q["subject"] in ("maths",), q["id"]
        texts = [o["en"].strip().lower() for o in q["opts"]]
        assert len(set(texts)) == 4, q["id"]


def test_every_level_and_subject_has_questions():
    counts = content.counts()
    for level, subjects in quiz.SUBJECTS.items():
        for s in subjects:
            assert counts[level][s] >= 8, (level, s)


def test_present_shuffles_but_keeps_original_index():
    q = content.bank()[0]
    a = quiz.present(q, "hi", "seed1")
    b = quiz.present(q, "hi", "seed1")
    assert a == b
    assert sorted(o["i"] for o in a["opts"]) == [0, 1, 2, 3]
    for o in a["opts"]:
        assert o["text"] == q["opts"][o["i"]]["hi"]
    orders = {tuple(o["i"] for o in quiz.present(q, "en", f"s{n}")["opts"]) for n in range(30)}
    assert len(orders) > 3
    assert "ans" not in a and "exp" not in a


def test_answer_positions_are_spread_after_shuffle():
    bank = content.bank()
    first = [quiz.present(q, "en", "pos")["opts"].index(next(o for o in quiz.present(q, "en", "pos")["opts"] if o["i"] == q["ans"]))
             for q in bank]
    for pos in range(4):
        assert first.count(pos) > len(bank) * 0.12


def test_grade_counts_blank_as_wrong_and_explains():
    bank = content.bank()
    by_id = {q["id"]: q for q in bank}
    q1, q2 = bank[0], bank[1]
    res = quiz.grade({q1["id"]: q1["ans"], q2["id"]: None}, by_id, "ur", [q1["id"], q2["id"]])
    assert res["score"] == 1 and res["total"] == 2 and res["percent"] == 50
    assert res["results"][0]["ok"] and not res["results"][1]["ok"]
    assert res["results"][1]["explanation"] == q2["exp"]["ur"]
    assert quiz.grade({q1["id"]: "junk"}, by_id)["score"] == 0


def test_daily_is_same_for_everyone_and_changes_by_day():
    bank = content.bank()
    d = date(2026, 12, 21)
    assert quiz.daily_ids(bank, d, "m") == quiz.daily_ids(bank, d, "m")
    assert quiz.daily_ids(bank, d, "m") != quiz.daily_ids(bank, d + timedelta(days=1), "m")
    assert len(quiz.daily_ids(bank, d, "s")) == quiz.DAILY_SIZE
    assert all(i.startswith("s-") for i in quiz.daily_ids(bank, d, "s"))


def test_pick_filters_and_excludes():
    bank = content.bank()
    rows = quiz.pick(bank, 10, "x", level="h", subject="physics")
    assert len(rows) == 10 and all(q["subject"] == "physics" for q in rows)
    first = {q["id"] for q in rows}
    again = quiz.pick(bank, 5, "y", level="h", subject="physics", exclude=first)
    assert not first & {q["id"] for q in again}


def test_streak_and_badges():
    today = quiz.today_ist()
    days = [(today - timedelta(days=i)).isoformat() for i in range(8)]
    assert quiz.streak(days) == 8
    assert quiz.streak(days[1:]) == 7  # yesterday still counts until midnight
    assert quiz.streak(days[2:]) == 0
    assert quiz.badges(8) == [3, 7]
    assert quiz.badges(100) == [3, 7, 30, 100]


def test_mock_token_is_signed_and_times_out():
    ids = ["m-ma-01", "m-ma-02"]
    tok = quiz.mock_token(ids, "secret", level="m", subject="maths")
    data = quiz.read_mock_token(tok, "secret")
    assert data["ids"] == ids and not data["late"] and data["l"] == "m"
    assert quiz.read_mock_token(tok, "other") is None
    assert quiz.read_mock_token(tok[:-2] + "xx", "secret") is None
    old = quiz.now() - timedelta(minutes=quiz.MOCK_MINUTES + 5)
    assert quiz.read_mock_token(quiz.mock_token(ids, "secret", started=old), "secret")["late"]


def test_join_codes_and_custom_questions():
    code = quiz.join_code()
    assert re.fullmatch(r"[A-Z2-9]{6}", code) and not set(code) & set("01IO")
    assert quiz.clean_code(" ab-c 12x ") == "ABC12X"
    form = {"q_1": "2 + 2?", "a_1": "3", "b_1": "4", "c_1": "5", "d_1": "22", "ans_1": "b", "exp_1": "Two and two."}
    row = quiz.custom_question(form, 1)
    assert row["ans"] == 1 and row["opts"][1]["en"] == "4" and row["exp"]["en"] == "Two and two."
    assert quiz.custom_question({"q_1": "x?", "a_1": "1"}, 1) is None


def test_parse_ai_questions_tolerates_wrapping():
    text = 'Sure!\n```json\n[{"q": "Capital of India?", "options": ["Mumbai", "New Delhi", "Pune", "Agra"], "answer": 1, "explanation": "Delhi."},' \
           ' {"q": "bad", "options": ["a"], "answer": 0}, {"q": "2+3?", "options": ["4", "5", "6", "7"], "answer": "1"}]\n```'
    rows = quiz.parse_ai_questions(text)
    assert [r["q"] for r in rows] == ["Capital of India?", "2+3?"]
    assert rows[1]["answer"] == 1
    assert quiz.parse_ai_questions("no json here") == []


# ------------------------------------------------------------------ content files
def test_scholarships_link_to_official_https_pages():
    rows = content.SCHOLARSHIPS
    assert len(rows) >= 15
    for s in rows:
        assert s["apply"].startswith("https://"), s["slug"]
        assert not s.get("info") or s["info"].startswith("https://"), s["slug"]
        assert s["levels"] and set(s["levels"]) <= set(content.SCH_LEVELS), s["slug"]
        assert all(s["name"].get(k) for k in ("en", "hi", "ur")), s["slug"]
    assert re.search(r"2026", content.CHECKED)


@pytest.mark.parametrize("level,group,income,expect", [
    ("ug", "girls", 4, "aicte-pragati"),
    ("school", "all", 1.5, "nmmss"),
    ("abroad", "all", None, "chevening"),
])
def test_find_scholarships(level, group, income, expect):
    slugs = [s["slug"] for s in content.find_scholarships(level, group, income)]
    assert any(expect in s for s in slugs), slugs


def test_income_filter_drops_schemes_above_limit():
    rich = content.find_scholarships("ug", "all", 50)
    assert all(not s.get("income") or s["income"] >= 50 for s in rich)


def test_courses_exams_careers_and_states():
    assert len(content.COURSES) >= 12 and all(c["url"].startswith("https://") for c in content.COURSES)
    assert {c["slug"] for c in content.find_courses("p")} >= {"diksha"}
    assert len(content.EXAMS) >= 8 and content.exam("jee-main")
    assert len(content.CAREERS) >= 5
    st = content.STATES
    assert st["india"]["2011"] == 73.0 and st["india"]["2001"] == 64.8
    assert len(st["states"]) >= 30
    kerala = next(s for s in st["states"] if s["name"] == "Kerala")
    assert kerala["2011"] > 90


def test_fln_letters_numbers_and_decks():
    f = content.FLN
    assert len(f["letters"]["en"]) == 26 and len(f["letters"]["hi"]) >= 45 and len(f["letters"]["ur"]) >= 36
    assert [len(f["numbers"][k]) for k in ("en", "hi", "ur")] == [20, 20, 20]
    assert len(f["reading"]) >= 10
    decks = {d["id"]: d for d in content.DECKS}
    assert set(decks) >= {"capitals", "elements", "tables", "words"}
    assert all(c["f"] and c["b"] for d in decks.values() for c in d["cards"])
    assert content.phrase_of_day("hi")["hi"]
