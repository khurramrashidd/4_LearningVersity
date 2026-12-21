"""Accounts, verification, doubts, tutoring, donations, class quizzes, circles and moderation."""

from datetime import timedelta

import pytest

from padhaidost import quiz
from padhaidost import services as sv


def make_admin(store, username="boss"):
    """Admins are verified Google accounts listed in PADHAIDOST_ADMIN_EMAILS; this mirrors that sign-in."""
    u = sv.signup(store, username, "secret1")
    return store.update("users", u["id"], is_admin=True, google_email="khurramrashid0786@gmail.com")


def future(days=2, hour="17:30"):
    return {"date": (quiz.today_ist() + timedelta(days=days)).isoformat(), "time": hour}


# ------------------------------------------------------------------ accounts
def test_signup_rules_and_minor_has_no_phone(store):
    with pytest.raises(sv.Problem) as e:
        sv.signup(store, "ab", "secret1")
    assert e.value.key == "err_username"
    with pytest.raises(sv.Problem):
        sv.signup(store, "asha", "123")
    kid = sv.signup(store, "Rani_9", "secret1", minor=True, phone="9876543210", school="ZP School", klass="7")
    assert kid["username"] == "rani_9" and kid["minor"] and not kid.get("phone")
    assert kid["role"] == "member" and not kid["verified"]
    with pytest.raises(sv.Problem) as e:
        sv.signup(store, "rani_9", "secret1")
    assert e.value.key == "err_username_taken"
    assert sv.login(store, "RANI_9", "secret1")["id"] == kid["id"]
    with pytest.raises(sv.Problem):
        sv.login(store, "rani_9", "wrong-pass")


def test_teacher_verification_flow(store, make_user):
    make_admin(store)
    t = make_user("meera")
    with pytest.raises(sv.Problem) as e:
        sv.apply_verification(store, t, "teacher", {"school": "ZP", "subjects": "Maths", "phone": "9876543210", "udise": "123"})
    assert e.value.key == "err_udise"
    t = sv.apply_verification(store, t, "teacher", {"school": "ZP School Panvel", "subjects": "Maths", "udise": "27251234567",
                                                    "phone": "9876543210", "classes": "6-10"})
    assert t["role"] == "teacher" and t["verify_status"] == "pending" and not sv.is_teacher(t)
    assert any(n["key"] == "n_verify_request" for n in sv.notifications(store, "boss"))
    admin = sv.find_user(store, "boss")
    t = sv.decide_verification(store, admin, "meera", True)
    assert sv.is_teacher(t) and sv.trusted(t)
    assert sv.notifications(store, "meera")[0]["key"] == "n_verify_ok"


def test_minors_cannot_become_teachers_or_ngos(store, make_user):
    kid = make_user("kid", minor=True)
    with pytest.raises(sv.Problem) as e:
        sv.apply_verification(store, kid, "teacher", {"school": "X School", "subjects": "Maths", "udise": "27251234567"})
    assert e.value.key == "err_adult_only"


# ------------------------------------------------------------------ doubts
def test_doubts_guest_ask_and_only_teachers_answer(store, make_user):
    d = sv.ask_doubt(store, None, "How do I add fractions with different denominators?", subject="maths", level="m")
    assert d["user"] == sv.GUEST
    learner = make_user("asha")
    with pytest.raises(sv.Problem) as e:
        sv.answer_doubt(store, learner, d["id"], "Make the denominators the same first, then add.")
    assert e.value.key == "err_teacher_only"
    teacher = make_user("meera", role="teacher", verified=True)
    a = sv.answer_doubt(store, teacher, d["id"], "Find a common denominator (the LCM), convert both, then add numerators.")
    assert a["teacher"] == "meera"
    assert sv.doubts(store, answered=True)[0]["id"] == d["id"]
    assert sv.legacy_questions(store)[0]["reply"].startswith("Find a common")


def test_doubts_reject_phone_numbers_and_short_titles(store, make_user):
    u = make_user("asha")
    with pytest.raises(sv.Problem) as e:
        sv.ask_doubt(store, u, "Call me on 98765 43210 for maths help please")
    assert e.value.key == "err_no_numbers"
    with pytest.raises(sv.Problem):
        sv.ask_doubt(store, u, "hi")


def test_helpful_marks_doubt_solved(store, make_user):
    u = make_user("asha")
    t = make_user("meera", role="teacher", verified=True)
    d = sv.ask_doubt(store, u, "What is the formula for the area of a circle?")
    a = sv.answer_doubt(store, t, d["id"], "Area = pi x r x r, where r is the radius.")
    sv.mark_helpful(store, u, a["id"])
    assert store.get("doubts", d["id"])["solved"]
    with pytest.raises(sv.Problem):
        sv.mark_helpful(store, t, a["id"])


# ------------------------------------------------------------------ tutoring and child safety
def test_slot_booking_needs_guardian_for_minors_and_hides_numbers(store, make_user):
    t = make_user("meera", role="teacher", verified=True)
    with pytest.raises(sv.Problem) as e:
        sv.create_slot(store, make_user("asha"), {**future(), "mode": "video"})
    assert e.value.key == "err_teacher_only"
    with pytest.raises(sv.Problem) as e:
        sv.create_slot(store, t, {**future(), "mode": "video", "link": "http://meet.example"})
    assert e.value.key == "err_link"
    with pytest.raises(sv.Problem):
        sv.create_slot(store, t, {**future(-1), "mode": "video"})
    s = sv.create_slot(store, t, {**future(), "mode": "video", "link": "https://meet.jit.si/pd-room", "subject": "maths"})
    kid = make_user("kid", minor=True)
    with pytest.raises(sv.Problem) as e:
        sv.book_slot(store, kid, s["id"], "Fractions")
    assert e.value.key == "err_guardian"
    b = sv.book_slot(store, kid, s["id"], "Fractions", guardian_ok=True)
    assert store.get("slots", s["id"])["status"] == "booked"
    with pytest.raises(sv.Problem) as e:
        sv.book_slot(store, make_user("other"), s["id"], "x")
    assert e.value.key == "err_slot_taken"
    with pytest.raises(sv.Problem) as e:
        sv.add_message(store, t, b["id"], "WhatsApp me at 9876543210")
    assert e.value.key == "err_no_numbers"
    sv.add_message(store, t, b["id"], "See you at 5:30. Keep your notebook ready.")
    assert len(sv.booking_messages(store, b["id"])) == 1
    sv.finish_booking(store, t, b["id"], "done")
    assert sv.tutor_hours(store, "meera") == 0.5


def test_cancel_by_learner_reopens_slot(store, make_user):
    t = make_user("meera", role="teacher", verified=True)
    s = sv.create_slot(store, t, {**future(), "mode": "phone"})
    u = make_user("asha")
    b = sv.book_slot(store, u, s["id"], "Algebra")
    sv.cancel_booking(store, u, b["id"])
    assert store.get("slots", s["id"])["status"] == "open"
    assert store.get("bookings", b["id"])["status"] == "cancelled"


def test_centre_mode_needs_a_place(store, make_user):
    t = make_user("meera", role="teacher", verified=True)
    with pytest.raises(sv.Problem) as e:
        sv.create_slot(store, t, {**future(), "mode": "centre"})
    assert e.value.key == "err_place"


# ------------------------------------------------------------------ donations
def test_device_donation_needs_wipe_and_handover_code(store, make_user):
    giver = make_user("ravi", city="Panvel")
    ngo = make_user("seva", role="ngo", verified=True, city="Panvel")
    with pytest.raises(sv.Problem) as e:
        sv.create_donation(store, giver, {"kind": "phone", "title": "Old Android phone"})
    assert e.value.key == "err_wiped"
    d = sv.create_donation(store, giver, {"kind": "phone", "title": "Old Android phone", "wiped": "1", "charger": "1"})
    assert len(d["code"]) == 4
    assert any(n["key"] == "n_donation_offer" for n in sv.notifications(store, "seva"))
    with pytest.raises(sv.Problem):
        sv.accept_donation(store, make_user("someone"), d["id"])
    sv.accept_donation(store, ngo, d["id"])
    with pytest.raises(sv.Problem) as e:
        sv.complete_donation(store, ngo, d["id"], "0000" if d["code"] != "0000" else "1111")
    assert e.value.key == "err_code"
    sv.complete_donation(store, ngo, d["id"], d["code"])
    assert store.get("donations", d["id"])["status"] == "received"
    assert sv.global_impact(store)["items"] == 1


def test_books_do_not_need_wipe(store, make_user):
    d = sv.create_donation(store, make_user("ravi"), {"kind": "books", "title": "Class 9 NCERT set", "quantity": "6"})
    assert d["quantity"] == 6


# ------------------------------------------------------------------ question submissions and class quizzes
def test_teacher_question_goes_to_review_then_bank(store, make_user):
    t = make_user("meera", role="teacher", verified=True)
    form = {"level": "m", "subject": "maths", "q_0": "What is 15% of 200?", "a_0": "15", "b_0": "30", "c_0": "20", "d_0": "300",
            "ans_0": "b", "exp_0": "15/100 x 200 = 30.", "q_hi_0": "200 का 15% कितना है?"}
    s = sv.submit_question(store, t, form)
    assert s["status"] == "pending" and s["q"]["hi"].startswith("200")
    assert not sv.extra_questions(store)
    make_admin(store)
    sv.moderate(store, sv.find_user(store, "boss"), "submissions", s["id"], "approve")
    extra = sv.extra_questions(store)
    assert len(extra) == 1 and extra[0]["opts"][1]["en"] == "30"
    bank, by_id = sv.full_bank(store)
    assert extra[0]["id"] in by_id


def test_class_quiz_attempt_once_and_custom_questions(store, make_user):
    t = make_user("meera", role="teacher", verified=True)
    form = {"title": "Class 7 Maths", "level": "m", "subject": "maths", "count": "3", "show_answers": "1",
            "q_1": "7 x 8 = ?", "a_1": "54", "b_1": "56", "c_1": "64", "d_1": "48", "ans_1": "b"}
    cq = sv.create_class_quiz(store, t, form)
    assert len(cq["qids"]) == 3 and len(cq["custom"]) == 1 and len(cq["code"]) == 6
    rows = sv.quiz_questions(store, cq)
    assert len(rows) == 4 and rows[-1]["id"] == "c0"
    answers = {q["id"]: q["ans"] for q in rows}
    att = sv.submit_attempt(store, cq, "Rani", None, answers)
    assert att["result"]["score"] == 4
    with pytest.raises(sv.Problem) as e:
        sv.submit_attempt(store, cq, "rani", None, answers)
    assert e.value.key == "err_already"
    sv.set_quiz_open(store, t, cq["id"], False)
    with pytest.raises(sv.Problem) as e:
        sv.submit_attempt(store, store.get("quizzes", cq["id"]), "Amit", None, answers)
    assert e.value.key == "err_quiz_closed"
    assert sv.notifications(store, "meera")[0]["key"] == "n_attempt"


def test_class_quiz_needs_teacher(store, make_user):
    with pytest.raises(sv.Problem):
        sv.create_class_quiz(store, make_user("asha"), {"title": "Mine", "count": "5"})


# ------------------------------------------------------------------ circles
def test_learner_circle_waits_for_review_teacher_circle_opens(store, make_user):
    u = make_user("asha")
    c = sv.create_circle(store, u, {"name": "Class 10 maths revision", "about": "Daily practice", "level": "s"})
    assert c["status"] == "pending" and not sv.circles(store)
    t = make_user("meera", role="teacher", verified=True)
    c2 = sv.create_circle(store, t, {"name": "NEET biology group", "level": "h"})
    assert c2["status"] == "approved"
    other = make_user("amit")
    with pytest.raises(sv.Problem) as e:
        sv.add_post(store, other, c2["id"], "Hello all")
    assert e.value.key == "err_join_first"
    sv.join_circle(store, other, c2["id"])
    with pytest.raises(sv.Problem):
        sv.add_post(store, other, c2["id"], "Join my group: 98765 43210")
    p = sv.add_post(store, other, c2["id"], "Chapter 5 notes are up in the library.")
    assert sv.circle_posts(store, c2["id"])[0]["id"] == p["id"]
    with pytest.raises(sv.Problem) as e:
        sv.join_circle(store, t, c2["id"], join=False)
    assert e.value.key == "err_owner_leave"


# ------------------------------------------------------------------ certificates, reports, records, reminders
def test_certificate_only_at_pass_mark(store, make_user):
    u = make_user("asha")
    assert sv.issue_certificate(store, u, {"score": 11, "total": 20, "percent": 55}, "m", "maths") is None
    c = sv.issue_certificate(store, u, {"score": 16, "total": 20, "percent": 80}, "m", "maths")
    assert len(c["code"]) == 8 and sv.cert_by_code(store, c["code"].lower())["id"] == c["id"]
    assert sv.my_certs(store, "asha")[0]["percent"] == 80


def test_reports_hide_after_threshold_and_admin_can_restore(store, make_user):
    t = make_user("meera", role="teacher", verified=True)
    c = sv.create_circle(store, t, {"name": "Open circle", "level": "m"})
    for name in ("rep1", "rep2", "rep3"):
        r = make_user(name)
        sv.join_circle(store, r, c["id"])
    p = sv.add_post(store, sv.find_user(store, "rep1"), c["id"], "Some unkind words here.")
    for name in ("rep2", "rep3", "meera"):
        sv.report(store, sv.find_user(store, name), "posts", p["id"], "unkind")
    assert store.get("posts", p["id"])["hidden"]
    make_admin(store)
    sv.moderate(store, sv.find_user(store, "boss"), "posts", p["id"], "unhide")
    assert not store.get("posts", p["id"])["hidden"]


def test_records_size_limit_and_delete(store, make_user):
    u = make_user("asha")
    sv.save_records(store, u, {"tasks": [{"title": "x"}]})
    assert sv.get_records(store, u)["data"]["tasks"]
    with pytest.raises(sv.Problem) as e:
        sv.save_records(store, u, {"blob": "x" * 200_000}, max_kb=96)
    assert e.value.key == "err_records_big"
    sv.delete_records(store, u)
    assert sv.get_records(store, u) is None


def test_reminders_for_sessions_and_scholarship_deadlines(store, make_user):
    t = make_user("meera", role="teacher", verified=True)
    u = make_user("asha")
    s = sv.create_slot(store, t, {**future(days=1, hour="10:00"), "mode": "video"})
    sv.book_slot(store, u, s["id"], "Help")
    sv.save_scholarship(store, u, "nmmss", (quiz.today_ist() + timedelta(days=7)).isoformat())
    sent = sv.run_reminders(store, at=quiz.now())
    keys = [n["key"] for n in sv.notifications(store, "asha")]
    assert "n_deadline" in keys and sent >= 2
    assert sv.run_reminders(store, at=quiz.now()) == 0  # sent once only


def test_blocked_user_cannot_log_in(store, make_user):
    make_user("asha")
    make_admin(store)
    sv.block_user(store, sv.find_user(store, "boss"), "asha")
    with pytest.raises(sv.Problem) as e:
        sv.login(store, "asha", "secret1")
    assert e.value.key == "err_blocked"
