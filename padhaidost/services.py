"""What PadhaiDost does: accounts and verification (teachers, NGOs and schools), the
doubt board (also behind the old portal's JSON endpoints), volunteer tutor slots and
bookings with chat, book and device donation, class quizzes with join codes, study
circles, teacher-written questions, certificates, scholarship reminders, feedback,
reports, notifications, synced study records and impact numbers.
Pages and the API call these functions; nothing here knows about HTTP.

Child safety: many learners are under 18. Their phone numbers are never shown to
anyone; tutors talk to them only inside the booking chat (kept, reportable); a
learner under 18 confirms a parent or guardian knows before booking a session; and
only teachers checked by the admin can tutor or answer doubts."""

from __future__ import annotations

import json
import re
import secrets
import threading
from datetime import datetime, timedelta

from werkzeug.security import check_password_hash, generate_password_hash

from . import content, quiz
from .quiz import CRISIS, IST, iso, now, parse_date, parse_dt, today_ist
from .store import Store

USERNAME = re.compile(r"^[a-z0-9_.]{3,30}$")
PHONE = re.compile(r"^\+?\d{10,13}$")
UDISE = re.compile(r"^\d{11}$")
ID_CODE = re.compile(r"^[A-Za-z0-9/\-. ]{3,30}$")
REPORT_HIDE_AT = 3
ROLES = ("member", "teacher", "ngo")
DONATION_KINDS = ("books", "stationery", "phone", "tablet", "laptop", "other")
DEVICE_KINDS = ("phone", "tablet", "laptop")
SLOT_MODES = ("video", "phone", "centre")
DOUBT_SUBJECTS = ("maths", "science", "english", "hindi", "urdu", "social", "computers", "exams", "careers", "other")
GUEST = "guest"


# Ten or more digits, allowing single spaces, dots or dashes between them (98765 43210, +91-98765-43210).
PHONE_IN_TEXT = re.compile(r"\d(?:[\s.-]?\d){9,}")


class Problem(Exception):
    """A user-facing error; .key is an i18n key."""

    def __init__(self, key: str, **params):
        super().__init__(key)
        self.key = key
        self.params = params


def clean(text, limit: int = 200) -> str:
    return re.sub(r"[ \t]+", " ", str(text or "")).strip()[:limit]


def clean_block(text, limit: int = 2000) -> str:
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in str(text or "").replace("\r", "").split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()[:limit]


def to_int(value, default: int = 0, lo: int = 0, hi: int = 100000) -> int:
    try:
        n = int(float(str(value).strip()))
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def to_float(value) -> float | None:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def phone_of(value: str, required: bool = False) -> str:
    phone = re.sub(r"[\s-]", "", str(value or ""))
    if not phone and not required:
        return ""
    if not PHONE.match(phone):
        raise Problem("err_phone")
    return phone


def code4() -> str:
    return f"{secrets.randbelow(9000) + 1000}"


def same_city(a: str, b: str) -> bool:
    return bool(a and b) and a.strip().lower() == b.strip().lower()


# ================================================================== users
def find_user(store: Store, username: str) -> dict | None:
    username = (username or "").strip().lower()
    for u in store.all("users"):
        if u.get("username") == username:
            return u
    return None


def user_by_google(store: Store, uid: str, email: str) -> dict | None:
    for u in store.all("users"):
        if u.get("google_uid") == uid or (email and u.get("google_email") == email):
            return u
    return None


def _new_user(username: str, display_name: str, city: str, minor: bool) -> dict:
    return {"username": username, "password_hash": "", "role": "member", "display_name": clean(display_name, 60) or username,
            "city": clean(city, 60), "created": iso(now()), "blocked": False, "phone": "", "email": "",
            "email_alerts": False, "about": "", "lang": "en", "minor": bool(minor), "verify_status": "", "verified": False}


def signup(store: Store, username: str, password: str, display_name: str = "", city: str = "", minor: bool = False,
           wants: str = "", **extra) -> dict:
    """Everyone starts as a member. A teacher, NGO or school then asks for verification
    (wants=teacher/ngo only takes them to that form)."""
    username = (username or "").strip().lower()
    if not USERNAME.match(username):
        raise Problem("err_username")
    if len(password or "") < 6:
        raise Problem("err_password")
    if find_user(store, username):
        raise Problem("err_username_taken")
    doc = _new_user(username, display_name, city, minor)
    doc["password_hash"] = generate_password_hash(password)
    doc.update(profile_fields(extra, minor=minor))
    uid = store.insert("users", doc)
    return store.get("users", uid)


def profile_fields(form: dict, minor: bool | None = None) -> dict:
    out = {}
    if "phone" in form and not minor:
        out["phone"] = phone_of(form.get("phone"))
    if "email" in form:
        email = clean(form.get("email"), 120).lower()
        if email and not re.match(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", email):
            raise Problem("err_email")
        out["email"] = email
    if "email_alerts" in form:
        out["email_alerts"] = bool(form.get("email_alerts"))
    for key, limit in (("display_name", 60), ("city", 60), ("about", 400), ("school", 100), ("klass", 20)):
        if key in form:
            out[key] = clean(form.get(key), limit)
    if form.get("lang") in ("en", "hi", "ur"):
        out["lang"] = form["lang"]
    return out


def update_profile(store: Store, user: dict, form: dict) -> dict:
    fields = profile_fields(form, minor=user.get("minor"))
    if "minor" in form and not user.get("verified"):
        fields["minor"] = form.get("minor") in ("1", "on", True)
        if fields["minor"]:
            fields["phone"] = ""
    return store.update("users", user["id"], **fields)


def login(store: Store, username: str, password: str) -> dict:
    u = find_user(store, username)
    if not u or not u.get("password_hash") or not check_password_hash(u["password_hash"], password or ""):
        raise Problem("err_login")
    if u.get("blocked"):
        raise Problem("err_blocked")
    return u


def google_login(store: Store, uid: str, email: str, name: str, verified: bool, admins: set[str]) -> dict:
    email = (email or "").lower()
    u = user_by_google(store, uid, email)
    admin = bool(verified and email in admins)
    if u:
        if u.get("blocked") and not admin:
            raise Problem("err_blocked")
        return store.update("users", u["id"], google_uid=uid, google_email=email, is_admin=admin,
                            blocked=False if admin else u.get("blocked", False))
    base = re.sub(r"[^a-z0-9_.]", "", email.split("@")[0])[:24] or "user"
    username = base if len(base) >= 3 else base + "123"
    while find_user(store, username):
        username = f"{base[:20]}{secrets.randbelow(9000) + 1000}"
    doc = _new_user(username, name, "", False)
    doc.update(google_uid=uid, google_email=email, email=email if verified else "", is_admin=admin)
    return store.get("users", store.insert("users", doc))


def is_admin(user: dict | None) -> bool:
    return bool(user and user.get("is_admin") and user.get("google_email"))


def is_teacher(user: dict | None) -> bool:
    return bool(user and user.get("role") == "teacher" and user.get("verified") and not user.get("minor"))


def is_ngo(user: dict | None) -> bool:
    return bool(user and user.get("role") == "ngo" and user.get("verified"))


def trusted(user: dict | None) -> bool:
    return is_admin(user) or is_teacher(user) or is_ngo(user)


def admins(store: Store) -> list[dict]:
    return [u for u in store.all("users") if is_admin(u)]


def public_name(store: Store, username: str) -> str:
    u = find_user(store, username)
    return u["display_name"] if u else username


def apply_verification(store: Store, user: dict, kind: str, form: dict, mailer=None) -> dict:
    """A teacher gives the school's UDISE code (or a college/coaching ID) and subjects;
    an NGO or school gives its registration or UDISE details. The admin checks them."""
    if kind not in ("teacher", "ngo"):
        raise Problem("err_bad")
    if user.get("minor"):
        raise Problem("err_adult_only")
    udise = re.sub(r"\s", "", str(form.get("udise") or ""))
    id_code = clean(form.get("id_code"), 30)
    if udise and not UDISE.match(udise):
        raise Problem("err_udise")
    if kind == "teacher":
        school = clean(form.get("school"), 100)
        subjects = clean(form.get("subjects"), 120)
        if not school or not subjects or not (udise or ID_CODE.match(id_code or "")):
            raise Problem("err_teacher_fields")
        details = {"school": school, "udise": udise, "id_code": id_code, "subjects": subjects,
                   "classes": clean(form.get("classes"), 60), "languages": clean(form.get("languages"), 80),
                   "experience": to_int(form.get("experience"), 0, 0, 60)}
    else:
        org = clean(form.get("org_name"), 100)
        if not org or not (udise or ID_CODE.match(id_code or "")):
            raise Problem("err_ngo_fields")
        details = {"org_name": org, "udise": udise, "id_code": id_code, "address": clean(form.get("address"), 200),
                   "website": clean(form.get("website"), 120)}
    phone = phone_of(form.get("phone") or user.get("phone"), required=True)
    new = store.update("users", user["id"], role=kind, verified=False, verify_status="pending", verify=details,
                       phone=phone, verify_requested=iso(now()))
    for a in admins(store):
        notify(store, a["username"], "n_verify_request", "/admin#verify", mailer, name=user["display_name"])
    return new


def decide_verification(store: Store, admin: dict, username: str, approve: bool, mailer=None) -> dict:
    if not is_admin(admin):
        raise Problem("err_not_allowed")
    u = find_user(store, username)
    if not u or u.get("verify_status") != "pending":
        raise Problem("err_not_found")
    new = store.update("users", u["id"], verified=approve, verify_status="approved" if approve else "rejected",
                       verified_on=iso(now()))
    notify(store, u["username"], "n_verify_ok" if approve else "n_verify_no", "/profile", mailer)
    return new


# ================================================================== notifications
def notify(store: Store, username: str, key: str, link: str = "", mailer=None, **params) -> None:
    if not username or username == GUEST:
        return
    store.insert("notifications", {"user": username, "key": key, "params": params, "link": link, "created": iso(now()),
                                   "read": False})
    if mailer:
        u = find_user(store, username)
        if u and u.get("email_alerts") and u.get("email"):
            try:
                mailer(u, key, params, link)
            except Exception:  # noqa: BLE001 - email is best effort
                pass


def notifications(store: Store, username: str, limit: int = 60) -> list[dict]:
    rows = store.where("notifications", user=username)
    rows.sort(key=lambda n: n["created"], reverse=True)
    return rows[:limit]


def unread(store: Store, username: str) -> int:
    return sum(1 for n in store.where("notifications", user=username) if not n.get("read"))


def mark_read(store: Store, username: str) -> None:
    for n in store.where("notifications", user=username):
        if not n.get("read"):
            store.update("notifications", n["id"], read=True)


# ================================================================== doubt board (old "Teacher-Student Portal")
def ask_doubt(store: Store, user: dict | None, title: str, body: str = "", subject: str = "other", level: str = "",
              anonymous: bool = False) -> dict:
    title, body = clean(title, 160), clean_block(body, 1500)
    if len(title) < 8:
        raise Problem("err_question_short")
    if PHONE_IN_TEXT.search(f"{title} {body}"):
        raise Problem("err_no_numbers")  # doubts are public
    did = store.insert("doubts", {"title": title, "body": body, "subject": subject if subject in DOUBT_SUBJECTS else "other",
                                  "level": content.level_ok(level), "user": user["username"] if user else GUEST,
                                  "anonymous": bool(anonymous) or not user, "crisis": bool(CRISIS.search(f"{title} {body}")),
                                  "created": iso(now()), "hidden": False, "reports": [], "solved": False, "sample": False})
    return store.get("doubts", did)


def answer_doubt(store: Store, teacher: dict, did: str, body: str, mailer=None) -> dict:
    if not (is_teacher(teacher) or is_admin(teacher)):
        raise Problem("err_teacher_only")
    d = store.get("doubts", did)
    body = clean_block(body, 2500)
    if not d or d.get("hidden"):
        raise Problem("err_not_found")
    if len(body) < 10:
        raise Problem("err_answer_short")
    aid = store.insert("answers", {"doubt_id": did, "teacher": teacher["username"], "body": body, "created": iso(now()),
                                   "hidden": False, "reports": [], "helpful": False})
    notify(store, d["user"], "n_answer", f"/doubts/{did}", mailer, name=teacher["display_name"])
    return store.get("answers", aid)


def mark_helpful(store: Store, user: dict, aid: str) -> None:
    a = store.get("answers", aid)
    d = store.get("doubts", a["doubt_id"]) if a else None
    if not a or not d or d["user"] != user["username"]:
        raise Problem("err_not_allowed")
    store.update("answers", aid, helpful=True)
    store.update("doubts", d["id"], solved=True)


def doubts(store: Store, subject: str = "", level: str = "", answered: bool | None = None, mine: str = "") -> list[dict]:
    out = []
    for d in store.all("doubts"):
        if d.get("hidden") or (subject and d["subject"] != subject) or (level and d.get("level") != level):
            continue
        if mine and d["user"] != mine:
            continue
        d["answers"] = len([a for a in store.where("answers", doubt_id=d["id"]) if not a.get("hidden")])
        if answered is not None and bool(d["answers"]) != answered:
            continue
        out.append(d)
    out.sort(key=lambda d: d["created"], reverse=True)
    return out


def answers_for(store: Store, did: str) -> list[dict]:
    rows = [a for a in store.where("answers", doubt_id=did) if not a.get("hidden")]
    rows.sort(key=lambda a: (not a.get("helpful"), a["created"]))
    return rows


def legacy_questions(store: Store, limit: int = 100) -> list[dict]:
    """The old /get-questions shape: id, question, reply (first answer, or null)."""
    out = []
    for d in doubts(store)[:limit]:
        first = answers_for(store, d["id"])
        out.append({"id": d["id"], "question": d["title"] + (f"\n{d['body']}" if d.get("body") else ""),
                    "reply": first[0]["body"] if first else None})
    return out


# ================================================================== volunteer tutors: slots and bookings
def create_slot(store: Store, teacher: dict, form: dict) -> dict:
    if not is_teacher(teacher):
        raise Problem("err_teacher_only")
    day = parse_date(form.get("date"))
    try:
        t = datetime.strptime(form.get("time") or "", "%H:%M").time()
    except ValueError as exc:
        raise Problem("err_time") from exc
    if not day:
        raise Problem("err_date")
    start = datetime.combine(day, t, IST)
    if start < now() or day > today_ist() + timedelta(days=90):
        raise Problem("err_past")
    mode = form.get("mode") if form.get("mode") in SLOT_MODES else "video"
    place = clean(form.get("place"), 160)
    if mode == "centre" and len(place) < 5:
        raise Problem("err_place")
    link = clean(form.get("link"), 200)
    if link and not re.match(r"^https://", link):
        raise Problem("err_link")
    sid = store.insert("slots", {"teacher": teacher["username"], "start": iso(start), "minutes": to_int(form.get("minutes"), 30, 15, 90),
                                 "mode": mode, "subject": form.get("subject") if form.get("subject") in DOUBT_SUBJECTS else "other",
                                 "level": content.level_ok(form.get("level")), "language": clean(form.get("language"), 40),
                                 "place": place, "link": link, "status": "open", "created": iso(now()), "sample": False})
    return store.get("slots", sid)


def open_slots(store: Store, teacher: str = "", subject: str = "", level: str = "") -> list[dict]:
    rows = [s for s in store.all("slots") if s["status"] == "open" and parse_dt(s["start"]) > now()
            and (not teacher or s["teacher"] == teacher) and (not subject or s["subject"] == subject)
            and (not level or s.get("level") in ("", level))]
    rows.sort(key=lambda s: s["start"])
    return rows


def book_slot(store: Store, user: dict, slot_id: str, reason: str = "", guardian_ok: bool = False, mailer=None) -> dict:
    s = store.get("slots", slot_id)
    if not s or s["status"] != "open" or parse_dt(s["start"]) < now():
        raise Problem("err_slot_taken")
    if s.get("sample"):
        raise Problem("err_sample")
    if s["teacher"] == user["username"]:
        raise Problem("err_own")
    if user.get("minor") and not guardian_ok:
        raise Problem("err_guardian")
    store.update("slots", slot_id, status="booked")
    bid = store.insert("bookings", {"slot_id": slot_id, "teacher": s["teacher"], "user": user["username"], "start": s["start"],
                                    "minutes": s["minutes"], "mode": s["mode"], "subject": s["subject"], "reason": clean(reason, 300),
                                    "minor": bool(user.get("minor")), "guardian_ok": bool(guardian_ok), "status": "booked",
                                    "created": iso(now()), "reminded": False, "reports": []})
    notify(store, s["teacher"], "n_booking_new", f"/bookings/{bid}", mailer, name=user["display_name"])
    return store.get("bookings", bid)


def booking_party(user: dict | None, b: dict) -> bool:
    return bool(user) and (user["username"] in (b["user"], b["teacher"]) or is_admin(user))


def cancel_booking(store: Store, user: dict, bid: str, mailer=None) -> None:
    b = store.get("bookings", bid)
    if not b or not booking_party(user, b) or b["status"] != "booked":
        raise Problem("err_not_allowed")
    store.update("bookings", bid, status="cancelled", cancelled_by=user["username"])
    s = store.get("slots", b["slot_id"])
    if s and parse_dt(s["start"]) > now():
        store.update("slots", s["id"], status="open" if user["username"] == b["user"] else "cancelled")
    other = b["teacher"] if user["username"] == b["user"] else b["user"]
    notify(store, other, "n_booking_cancelled", f"/bookings/{bid}", mailer)


def finish_booking(store: Store, teacher: dict, bid: str, outcome: str) -> dict:
    b = store.get("bookings", bid)
    if not b or b["teacher"] != teacher["username"] or b["status"] != "booked":
        raise Problem("err_not_allowed")
    return store.update("bookings", bid, status="done" if outcome == "done" else "no_show")


def delete_slot(store: Store, user: dict, sid: str) -> None:
    s = store.get("slots", sid)
    if not s or (s["teacher"] != user["username"] and not is_admin(user)) or s["status"] != "open":
        raise Problem("err_not_allowed")
    store.update("slots", sid, status="cancelled")


def add_message(store: Store, user: dict, bid: str, text: str, mailer=None) -> dict:
    b = store.get("bookings", bid)
    text = clean_block(text, 800)
    if not b or not booking_party(user, b):
        raise Problem("err_not_allowed")
    if not text:
        raise Problem("err_empty")
    if b.get("minor") and PHONE_IN_TEXT.search(text):
        raise Problem("err_no_numbers")  # no phone numbers in chats with learners under 18
    mid = store.insert("messages", {"booking_id": bid, "user": user["username"], "text": text, "created": iso(now())})
    other = b["teacher"] if user["username"] == b["user"] else b["user"]
    notify(store, other, "n_message", f"/bookings/{bid}", mailer, name=user["display_name"])
    return store.get("messages", mid)


def booking_messages(store: Store, bid: str) -> list[dict]:
    rows = store.where("messages", booking_id=bid)
    rows.sort(key=lambda m: m["created"])
    return rows


def tutor_hours(store: Store, username: str) -> float:
    return round(sum(b.get("minutes", 30) for b in store.where("bookings", teacher=username) if b["status"] == "done") / 60, 1)


# ================================================================== books and devices for students
def verified_ngos(store: Store, city: str = "") -> list[dict]:
    rows = [u for u in store.all("users") if is_ngo(u) and (not city or same_city(city, u.get("city", "")))]
    rows.sort(key=lambda u: u["display_name"].lower())
    return rows


def create_donation(store: Store, user: dict, form: dict, mailer=None) -> dict:
    kind = form.get("kind")
    if kind not in DONATION_KINDS:
        raise Problem("err_bad")
    title = clean(form.get("title"), 100)
    if len(title) < 3:
        raise Problem("err_title")
    if kind in DEVICE_KINDS and not form.get("wiped"):
        raise Problem("err_wiped")
    ngo = clean(form.get("ngo"), 40).lower()
    if ngo and not is_ngo(find_user(store, ngo)):
        raise Problem("err_ngo_unknown")
    did = store.insert("donations", {"owner": user["username"], "kind": kind, "title": title,
                                     "details": clean_block(form.get("details"), 600), "quantity": to_int(form.get("quantity"), 1, 1, 500),
                                     "klass": clean(form.get("klass"), 20), "condition": clean(form.get("condition"), 40),
                                     "charger": bool(form.get("charger")), "wiped": bool(form.get("wiped")),
                                     "city": clean(form.get("city") or user.get("city"), 60), "ngo": ngo, "status": "open",
                                     "accepted_by": "", "code": code4(), "created": iso(now()), "sample": False})
    targets = [find_user(store, ngo)] if ngo else verified_ngos(store, form.get("city") or user.get("city", ""))
    for n in [t for t in targets if t][:20]:
        notify(store, n["username"], "n_donation_offer", f"/donate/{did}", mailer, name=user["display_name"], item=title)
    return store.get("donations", did)


def open_donations(store: Store, city: str = "", kind: str = "") -> list[dict]:
    rows = [d for d in store.all("donations") if d["status"] == "open" and (not city or same_city(city, d["city"]))
            and (not kind or d["kind"] == kind)]
    rows.sort(key=lambda d: d["created"], reverse=True)
    return rows


def accept_donation(store: Store, ngo: dict, did: str, mailer=None) -> dict:
    d = store.get("donations", did)
    if not is_ngo(ngo):
        raise Problem("err_not_allowed")
    if not d or d["status"] != "open" or (d["ngo"] and d["ngo"] != ngo["username"]):
        raise Problem("err_not_found")
    if d.get("sample"):
        raise Problem("err_sample")
    new = store.update("donations", did, status="accepted", accepted_by=ngo["username"], accepted=iso(now()))
    notify(store, d["owner"], "n_donation_accepted", f"/donate/{did}", mailer, ngo=ngo["display_name"], item=d["title"])
    return new


def complete_donation(store: Store, ngo: dict, did: str, code: str, mailer=None) -> dict:
    d = store.get("donations", did)
    if not d or d["status"] != "accepted" or d["accepted_by"] != ngo["username"]:
        raise Problem("err_not_allowed")
    if str(code).strip() != d["code"]:
        raise Problem("err_code")
    new = store.update("donations", did, status="received", received=iso(now()))
    notify(store, d["owner"], "n_donation_done", f"/donate/{did}", mailer, ngo=ngo["display_name"], item=d["title"])
    return new


def cancel_donation(store: Store, user: dict, did: str) -> None:
    d = store.get("donations", did)
    if not d or (d["owner"] != user["username"] and not is_admin(user)) or d["status"] == "received":
        raise Problem("err_not_allowed")
    store.update("donations", did, status="cancelled")


# ================================================================== teacher-written questions (reviewed)
def submit_question(store: Store, teacher: dict, form: dict) -> dict:
    if not (is_teacher(teacher) or is_admin(teacher)):
        raise Problem("err_teacher_only")
    level = content.level_ok(form.get("level"))
    subject = form.get("subject") if form.get("subject") in quiz.ALL_SUBJECTS else ""
    row = quiz.custom_question(form, 0)
    if not level or not subject or not row:
        raise Problem("err_question_form")
    for lang in ("hi", "ur"):
        text = clean(form.get(f"q_{lang}_0"), 300)
        if text:
            row["q"][lang] = text
    sid = store.insert("submissions", {**row, "level": level, "subject": subject, "user": teacher["username"],
                                       "status": "approved" if is_admin(teacher) else "pending", "created": iso(now())})
    return store.get("submissions", sid)


def extra_questions(store: Store) -> list[dict]:
    """Approved teacher questions in the same shape as the built-in bank."""
    out = []
    for s in store.all("submissions"):
        if s.get("status") != "approved":
            continue
        out.append({"id": f"t-{s['id']}", "level": s["level"], "subject": s["subject"], "q": s["q"], "opts": s["opts"],
                    "ans": s["ans"], "exp": s.get("exp") or {"en": ""}, "source": "teacher", "by": s["user"]})
    return out


def full_bank(store: Store) -> tuple[list[dict], dict]:
    bank = content.bank(extra_questions(store))
    return bank, {q["id"]: q for q in bank}


# ================================================================== class quizzes with a join code
def create_class_quiz(store: Store, teacher: dict, form: dict) -> dict:
    if not (is_teacher(teacher) or is_admin(teacher)):
        raise Problem("err_teacher_only")
    title = clean(form.get("title"), 100)
    if len(title) < 3:
        raise Problem("err_title")
    level = content.level_ok(form.get("level"))
    subject = form.get("subject") if form.get("subject") in quiz.ALL_SUBJECTS else ""
    n = to_int(form.get("count"), 10, 0, 30)
    bank, _ = full_bank(store)
    qids = [q["id"] for q in quiz.pick(bank, n, level=level, subject=subject)] if n else []
    custom = [c for c in (quiz.custom_question(form, i) for i in range(1, 21)) if c]
    if not qids and not custom:
        raise Problem("err_quiz_empty")
    codes = {q.get("code") for q in store.all("quizzes")}
    code = quiz.join_code()
    while code in codes:
        code = quiz.join_code()
    qid = store.insert("quizzes", {"teacher": teacher["username"], "title": title, "level": level, "subject": subject,
                                   "qids": qids, "custom": custom, "minutes": to_int(form.get("minutes"), 0, 0, 180),
                                   "code": code, "open": True, "show_answers": bool(form.get("show_answers")),
                                   "created": iso(now()), "sample": False})
    return store.get("quizzes", qid)


def quiz_by_code(store: Store, code: str) -> dict | None:
    code = quiz.clean_code(code)
    return next((q for q in store.all("quizzes") if q.get("code") == code), None) if code else None


def quiz_questions(store: Store, cq: dict) -> list[dict]:
    """Bank questions plus the teacher's own, all in bank shape (custom ids c0, c1...)."""
    _, by_id = full_bank(store)
    rows = [by_id[i] for i in cq["qids"] if i in by_id]
    for i, c in enumerate(cq.get("custom") or []):
        rows.append({"id": f"c{i}", "level": cq.get("level") or "g", "subject": cq.get("subject") or "gk", **c})
    return rows


def submit_attempt(store: Store, cq: dict, name: str, user: dict | None, answers: dict, lang: str = "en") -> dict:
    if not cq.get("open"):
        raise Problem("err_quiz_closed")
    name = clean(name or (user or {}).get("display_name"), 60)
    if len(name) < 2:
        raise Problem("err_name")
    for a in store.where("attempts", quiz_id=cq["id"]):
        if (user and a.get("user") == user["username"]) or (not user and a["name"].lower() == name.lower() and not a.get("user")):
            raise Problem("err_already")
    rows = quiz_questions(store, cq)
    result = quiz.grade(answers, {q["id"]: q for q in rows}, lang, ids=[q["id"] for q in rows])
    aid = store.insert("attempts", {"quiz_id": cq["id"], "name": name, "user": user["username"] if user else "",
                                    "score": result["score"], "total": result["total"], "percent": result["percent"],
                                    "answers": {k: v for k, v in answers.items() if k in {q["id"] for q in rows}},
                                    "created": iso(now())})
    count_practice(result["total"])
    notify(store, cq["teacher"], "n_attempt", f"/class/{cq['id']}", None, name=name, title=cq["title"])
    return {**store.get("attempts", aid), "result": result}


def quiz_attempts(store: Store, cq_id: str) -> list[dict]:
    rows = store.where("attempts", quiz_id=cq_id)
    rows.sort(key=lambda a: (-a["percent"], a["created"]))
    return rows


def set_quiz_open(store: Store, user: dict, cq_id: str, is_open: bool) -> dict:
    cq = store.get("quizzes", cq_id)
    if not cq or (cq["teacher"] != user["username"] and not is_admin(user)):
        raise Problem("err_not_allowed")
    return store.update("quizzes", cq_id, open=bool(is_open))


def delete_class_quiz(store: Store, user: dict, cq_id: str) -> None:
    cq = store.get("quizzes", cq_id)
    if not cq or (cq["teacher"] != user["username"] and not is_admin(user)):
        raise Problem("err_not_allowed")
    for a in store.where("attempts", quiz_id=cq_id):
        store.delete("attempts", a["id"])
    store.delete("quizzes", cq_id)


# ================================================================== study circles (moderated groups)
def create_circle(store: Store, user: dict, form: dict) -> dict:
    name = clean(form.get("name"), 80)
    if len(name) < 3:
        raise Problem("err_title")
    cid = store.insert("circles", {"name": name, "about": clean_block(form.get("about"), 500), "level": content.level_ok(form.get("level")),
                                   "exam": clean(form.get("exam"), 40), "owner": user["username"], "members": [user["username"]],
                                   "status": "approved" if trusted(user) else "pending", "created": iso(now()),
                                   "hidden": False, "reports": [], "sample": False})
    if not trusted(user):
        for a in admins(store):
            notify(store, a["username"], "n_circle_review", "/admin#circles", None, name=name)
    return store.get("circles", cid)


def circles(store: Store, level: str = "", mine: str = "") -> list[dict]:
    out = []
    for c in store.all("circles"):
        if c["status"] != "approved" or c.get("hidden") or (level and c.get("level") not in ("", level)):
            continue
        if mine and mine not in c["members"]:
            continue
        c["posts"] = len([p for p in store.where("posts", circle_id=c["id"]) if not p.get("hidden")])
        out.append(c)
    out.sort(key=lambda c: (-len(c["members"]), c["name"].lower()))
    return out


def join_circle(store: Store, user: dict, cid: str, join: bool = True) -> dict:
    c = store.get("circles", cid)
    if not c or c["status"] != "approved" or c.get("hidden"):
        raise Problem("err_not_found")
    members = [m for m in c["members"] if m != user["username"]]
    if join:
        members.append(user["username"])
    elif user["username"] == c["owner"]:
        raise Problem("err_owner_leave")
    return store.update("circles", cid, members=members)


def add_post(store: Store, user: dict, cid: str, text: str) -> dict:
    c = store.get("circles", cid)
    text = clean_block(text, 1200)
    if not c or user["username"] not in c["members"]:
        raise Problem("err_join_first")
    if len(text) < 2:
        raise Problem("err_empty")
    if PHONE_IN_TEXT.search(text):
        raise Problem("err_no_numbers")  # circles are public: no phone numbers
    pid = store.insert("posts", {"circle_id": cid, "user": user["username"], "text": text, "crisis": bool(CRISIS.search(text)),
                                 "created": iso(now()), "hidden": False, "reports": []})
    return store.get("posts", pid)


def circle_posts(store: Store, cid: str) -> list[dict]:
    rows = [p for p in store.where("posts", circle_id=cid) if not p.get("hidden")]
    rows.sort(key=lambda p: p["created"], reverse=True)
    return rows


def remove_post(store: Store, user: dict, pid: str) -> None:
    p = store.get("posts", pid)
    c = store.get("circles", p["circle_id"]) if p else None
    if not p or not (user["username"] in (p["user"], (c or {}).get("owner")) or is_admin(user)):
        raise Problem("err_not_allowed")
    store.update("posts", pid, hidden=True)


# ================================================================== certificates (mock tests)
def issue_certificate(store: Store, user: dict, result: dict, level: str, subject: str) -> dict | None:
    if result["percent"] < quiz.PASS_PERCENT or not result["total"]:
        return None
    code = secrets.token_hex(4).upper()
    cid = store.insert("certs", {"code": code, "user": user["username"], "name": user["display_name"], "kind": "mock",
                                 "level": level, "subject": subject, "score": result["score"], "total": result["total"],
                                 "percent": result["percent"], "created": iso(now())})
    return store.get("certs", cid)


def cert_by_code(store: Store, code: str) -> dict | None:
    code = re.sub(r"[^A-F0-9]", "", str(code or "").upper())[:8]
    return next((c for c in store.all("certs") if c["code"] == code), None) if code else None


def my_certs(store: Store, username: str) -> list[dict]:
    rows = store.where("certs", user=username)
    rows.sort(key=lambda c: c["created"], reverse=True)
    return rows


# ================================================================== saved scholarships with deadline reminders
def save_scholarship(store: Store, user: dict, slug: str, deadline: str = "", note: str = "") -> dict:
    if not content.scholarship(slug):
        raise Problem("err_not_found")
    day = parse_date(deadline) if deadline else None
    if deadline and (not day or day < today_ist()):
        raise Problem("err_date")
    for s in store.where("saved", user=user["username"]):
        if s["slug"] == slug:
            return store.update("saved", s["id"], deadline=day.isoformat() if day else "", note=clean(note, 120), reminded=[])
    sid = store.insert("saved", {"user": user["username"], "slug": slug, "deadline": day.isoformat() if day else "",
                                 "note": clean(note, 120), "reminded": [], "created": iso(now())})
    return store.get("saved", sid)


def unsave_scholarship(store: Store, user: dict, slug: str) -> None:
    for s in store.where("saved", user=user["username"]):
        if s["slug"] == slug:
            store.delete("saved", s["id"])


def saved_scholarships(store: Store, username: str) -> list[dict]:
    rows = store.where("saved", user=username)
    rows.sort(key=lambda s: (s["deadline"] or "9999", s["slug"]))
    return rows


# ================================================================== feedback, reports and moderation
def add_feedback(store: Store, user: dict | None, form: dict) -> dict:
    text = clean_block(form.get("message"), 1500)
    if len(text) < 5:
        raise Problem("err_empty")
    email = clean(form.get("email"), 120).lower()
    if email and not re.match(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", email):
        raise Problem("err_email")
    fid = store.insert("feedback", {"name": clean(form.get("name") or (user or {}).get("display_name"), 60), "email": email,
                                    "user": (user or {}).get("username", ""), "message": text, "status": "new", "created": iso(now())})
    return store.get("feedback", fid)


REPORTABLE = ("doubts", "answers", "posts", "circles", "bookings")


def report(store: Store, user: dict, coll: str, item_id: str, reason: str) -> None:
    if coll not in REPORTABLE:
        raise Problem("err_bad")
    item = store.get(coll, item_id)
    if not item:
        raise Problem("err_not_found")
    if coll == "bookings" and not booking_party(user, item):
        raise Problem("err_not_allowed")
    reporters = list(item.get("reports") or [])
    if user["username"] not in reporters:
        reporters.append(user["username"])
    fields = {"reports": reporters}
    if coll != "bookings":
        fields["hidden"] = item.get("hidden") or len(reporters) >= REPORT_HIDE_AT
    store.update(coll, item_id, **fields)
    store.insert("reports", {"coll": coll, "item_id": item_id, "user": user["username"], "reason": clean(reason, 300),
                             "created": iso(now()), "status": "open"})
    for a in admins(store):
        notify(store, a["username"], "n_report", "/admin#reports", None, what=coll)


def moderate(store: Store, admin: dict, coll: str, item_id: str, action: str) -> None:
    if not is_admin(admin):
        raise Problem("err_not_allowed")
    allowed = {"doubts", "answers", "posts", "circles", "submissions", "feedback", "bookings"}
    if coll not in allowed or not store.get(coll, item_id):
        raise Problem("err_not_found")
    if action in ("approve", "reject"):
        store.update(coll, item_id, status="approved" if action == "approve" else "rejected")
    elif action in ("hide", "unhide"):
        store.update(coll, item_id, hidden=action == "hide")
    elif action == "done":
        store.update(coll, item_id, status="done")
    elif action == "delete":
        store.delete(coll, item_id)
    for r in store.where("reports", item_id=item_id):
        store.update("reports", r["id"], status="resolved")


def block_user(store: Store, admin: dict, username: str, blocked: bool = True) -> None:
    u = find_user(store, username)
    if not is_admin(admin) or not u or is_admin(u):
        raise Problem("err_not_allowed")
    store.update("users", u["id"], blocked=blocked)


# ================================================================== synced study records (opt-in)
def get_records(store: Store, user: dict) -> dict | None:
    doc = store.get("records", user["id"])
    if not doc:
        return None
    try:
        return {"data": json.loads(doc.get("data") or "{}"), "updated": doc.get("updated", "")}
    except ValueError:
        return None


def save_records(store: Store, user: dict, data: dict, max_kb: int = 96) -> str:
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if len(raw.encode("utf-8")) > max_kb * 1024:
        raise Problem("err_records_big")
    stamp = iso(now())
    store.insert("records", {"data": raw, "updated": stamp}, doc_id=user["id"])
    return stamp


def delete_records(store: Store, user: dict) -> None:
    store.delete("records", user["id"])


# ================================================================== practice counter (kept in memory, saved by the reminder loop)
_PRACTICE = {"pending": 0}
_PRACTICE_LOCK = threading.Lock()


def count_practice(n: int) -> None:
    with _PRACTICE_LOCK:
        _PRACTICE["pending"] += max(0, int(n))


def flush_practice(store: Store) -> int:
    with _PRACTICE_LOCK:
        pending, _PRACTICE["pending"] = _PRACTICE["pending"], 0
    if pending:
        meta = store.get("meta", "practice") or {}
        store.insert("meta", {"answered": int(meta.get("answered", 0)) + pending, "updated": iso(now())}, doc_id="practice")
    return pending


def practice_total(store: Store) -> int:
    return int((store.get("meta", "practice") or {}).get("answered", 0)) + _PRACTICE["pending"]


# ================================================================== reminders (runs every few minutes)
def run_reminders(store: Store, mailer=None, at: datetime | None = None) -> int:
    t = at or now()
    sent = 0
    for b in store.all("bookings"):
        start = parse_dt(b["start"])
        if b["status"] == "booked" and not b.get("reminded") and start and t < start <= t + timedelta(hours=24):
            for who in (b["user"], b["teacher"]):
                notify(store, who, "n_booking_soon", f"/bookings/{b['id']}", mailer,
                       when=start.astimezone(IST).strftime("%d %b, %I:%M %p"))
                sent += 1
            store.update("bookings", b["id"], reminded=True)
    today = t.astimezone(IST).date()
    for s in store.all("saved"):
        day = parse_date(s.get("deadline"))
        if not day:
            continue
        left = (day - today).days
        for mark in (7, 1):
            if left == mark and mark not in (s.get("reminded") or []):
                sch = content.scholarship(s["slug"])
                notify(store, s["user"], "n_deadline", "/scholarships/" + s["slug"], mailer, days=mark,
                       name=(sch or {}).get("name", {}).get("en", s["slug"]))
                store.update("saved", s["id"], reminded=list(s.get("reminded") or []) + [mark])
                sent += 1
    flush_practice(store)
    return sent


# ================================================================== numbers
def user_stats(store: Store, user: dict) -> dict:
    u = user["username"]
    return {"doubts": len(store.where("doubts", user=u)), "answers": len(store.where("answers", teacher=u)),
            "sessions": len([b for b in store.where("bookings", teacher=u) if b["status"] == "done"]),
            "booked": len(store.where("bookings", user=u)), "hours": tutor_hours(store, u),
            "given": len([d for d in store.where("donations", owner=u) if d["status"] == "received"]),
            "certs": len(store.where("certs", user=u)), "quizzes": len(store.where("quizzes", teacher=u))}


def global_impact(store: Store) -> dict:
    real = [u for u in store.all("users") if not u.get("sample")]
    done = [b for b in store.all("bookings") if b["status"] == "done"]
    return {"learners": len(real), "practice": practice_total(store),
            "doubts": len([d for d in store.all("doubts") if not d.get("sample")]),
            "answered": len({a["doubt_id"] for a in store.all("answers")}),
            "class_quizzes": len([q for q in store.all("quizzes") if not q.get("sample")]),
            "attempts": len(store.all("attempts")), "sessions": len(done),
            "hours": round(sum(b.get("minutes", 30) for b in done) / 60, 1),
            "items": sum(d.get("quantity", 1) for d in store.all("donations") if d["status"] == "received" and not d.get("sample")),
            "certs": len(store.all("certs")), "teachers": len([u for u in real if is_teacher(u)]),
            "ngos": len([u for u in real if is_ngo(u)]), "circles": len([c for c in store.all("circles") if c["status"] == "approved" and not c.get("sample")])}


def admin_queues(store: Store) -> dict:
    return {"verify": [u for u in store.all("users") if u.get("verify_status") == "pending"],
            "submissions": [s for s in store.all("submissions") if s.get("status") == "pending"],
            "circles": [c for c in store.all("circles") if c["status"] == "pending"],
            "reports": sorted([r for r in store.all("reports") if r["status"] == "open"], key=lambda r: r["created"], reverse=True),
            "feedback": sorted([f for f in store.all("feedback") if f["status"] == "new"], key=lambda f: f["created"], reverse=True)}
