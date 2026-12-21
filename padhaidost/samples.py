"""Clearly marked sample content for an empty database, so a first visit is not
blank. Samples cannot be booked, joined or donated to, and never count in impact."""

from __future__ import annotations

from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

from .quiz import IST, iso, now, today_ist
from .store import Store


def _user(store: Store, username: str, name: str, role: str, city: str, **extra) -> str:
    doc = {"username": username, "password_hash": generate_password_hash("sample-only-" + username), "role": role,
           "display_name": name, "city": city, "created": iso(now()), "blocked": False, "phone": "", "email": "",
           "email_alerts": False, "about": "", "lang": "en", "minor": False, "verify_status": "approved" if role != "member" else "",
           "verified": role != "member", "sample": True}
    doc.update(extra)
    return store.insert("users", doc)


def seed(store: Store) -> bool:
    if store.all("users") or store.all("doubts"):
        return False
    _user(store, "sample_teacher", "Ms Farah (sample)", "teacher", "Mumbai",
          verify={"school": "Sample Public School", "udise": "27000000000", "subjects": "Maths, Science", "classes": "6-10"})
    _user(store, "sample_school", "Sample Reading Room Trust (demo)", "ngo", "Mumbai",
          verify={"org_name": "Sample Reading Room Trust", "id_code": "DEMO-001"})
    _user(store, "sample_student", "Aman (sample)", "member", "Pune")
    stamp = iso(now())
    doubts = [
        ("How do I find the LCM of 12 and 18 quickly?", "maths", "m",
         "List the prime factors: 12 = 2 × 2 × 3 and 18 = 2 × 3 × 3. Take each prime the most times it appears: 2 × 2 × 3 × 3 = 36. "
         "So the LCM is 36. Check: 36 ÷ 12 = 3 and 36 ÷ 18 = 2."),
        ("Why does a spoon look bent in a glass of water?", "science", "s",
         "Light bends (refracts) when it passes from water into air, because it travels at different speeds in them. "
         "Your eye traces the light back in a straight line, so the part of the spoon under water seems to be in a different place."),
        ("What can I study after Class 10 if I like computers?", "careers", "s", ""),
    ]
    for title, subject, level, ans in doubts:
        did = store.insert("doubts", {"title": title, "body": "", "subject": subject, "level": level, "user": "sample_student",
                                      "anonymous": False, "crisis": False, "created": stamp, "hidden": False, "reports": [],
                                      "solved": bool(ans), "sample": True})
        if ans:
            store.insert("answers", {"doubt_id": did, "teacher": "sample_teacher", "body": ans, "created": stamp,
                                     "hidden": False, "reports": [], "helpful": True})
    for days, hour, subject, mode in ((2, 17, "maths", "video"), (4, 11, "science", "centre")):
        start = datetime.combine(today_ist() + timedelta(days=days), datetime.min.time().replace(hour=hour), IST)
        store.insert("slots", {"teacher": "sample_teacher", "start": iso(start), "minutes": 45, "mode": mode, "subject": subject,
                               "level": "m", "language": "Hindi, English", "place": "Sample Reading Room, Kurla" if mode == "centre" else "",
                               "link": "", "status": "open", "created": stamp, "sample": True})
    cid = store.insert("circles", {"name": "Class 10 Board Prep (sample)", "about": "Share tips, timetables and doubts for the Class 10 boards.",
                                   "level": "s", "exam": "Class 10 boards", "owner": "sample_teacher",
                                   "members": ["sample_teacher", "sample_student"], "status": "approved", "created": stamp,
                                   "hidden": False, "reports": [], "sample": True})
    for who, text in (("sample_teacher", "Tip: revise one chapter a day and solve the NCERT exercise at the end. Ask here if you get stuck."),
                      ("sample_student", "Thank you! I made a timetable with the planner in PadhaiDost.")):
        store.insert("posts", {"circle_id": cid, "user": who, "text": text, "crisis": False, "created": stamp, "hidden": False, "reports": []})
    store.insert("quizzes", {"teacher": "sample_teacher", "title": "Sample class quiz: fractions and decimals", "level": "m",
                             "subject": "maths", "qids": ["m-ma-04", "m-ma-09", "m-ma-11", "m-ma-17", "p-ma-26"], "custom": [],
                             "minutes": 0, "code": "DEMO42", "open": True, "show_answers": True, "created": stamp, "sample": True})
    store.insert("donations", {"owner": "sample_student", "kind": "books", "title": "Class 9 NCERT books (full set)",
                               "details": "Good condition, a few pencil marks.", "quantity": 1, "klass": "9", "condition": "good",
                               "charger": False, "wiped": False, "city": "Mumbai", "ngo": "", "status": "open", "accepted_by": "",
                               "code": "0000", "created": stamp, "sample": True})
    return True
