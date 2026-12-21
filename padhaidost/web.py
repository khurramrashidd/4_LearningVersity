"""Flask app for PadhaiDost: pages, actions, the JSON API and PWA files.
Every page of the first version (LearningVersity) keeps its address: /courses,
/quizzes, /scholarships, /portal, /resources, /languages, /literacy-tracker,
/contact and /about, and the old portal's JSON endpoints /ask-question,
/get-questions and /submit-reply still answer."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import secrets
import time
from datetime import timedelta
from functools import wraps
from urllib.parse import quote

from flask import (
    Blueprint,
    Flask,
    Response,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)

from . import (
    APP_NAME,
    APP_URL,
    APP_VERSION,
    AUTHOR,
    COMPANY,
    CONTACT_FORM,
    REPO_URL,
    ROTIBANK_URL,
    SEHATDOST_URL,
    STATIC,
    SUBSIDYSAATHI_URL,
    ai,
    alerts,
    config,
    content,
    edudata,
    i18n,
    pdf,
    quiz,
    samples,
)
from . import services as sv
from .guard import UsageGuard
from .quiz import IST, now, parse_dt, today_ist, tr
from .store import SQLiteBackend, Store, firestore_from_service_account

web = Blueprint("web", __name__)
api = Blueprint("api", __name__, url_prefix="/api")

SDGS = [
    {"n": 4, "color": "#C5192D", "title": "sdg_4_t", "text": "sdg_4_d"},
    {"n": 5, "color": "#FF3A21", "title": "sdg_5_t", "text": "sdg_5_d"},
    {"n": 10, "color": "#DD1367", "title": "sdg_10_t", "text": "sdg_10_d"},
    {"n": 17, "color": "#19486A", "title": "sdg_17_t", "text": "sdg_17_d"},
]
HELPLINES = [("14416", "num_14416"), ("1098", "num_1098"), ("1930", "num_1930"), ("112", "num_112")]
LEVEL_KEYS = {"p": "level_p", "m": "level_m", "s": "level_s", "h": "level_h", "g": "level_g"}
OLD_LEVELS = ("pre_nursery", "primary", "middle", "high", "graduate", "postgraduate", "phd")
PRACTICE_SIZE = 10
CSRF_FREE = ("/ask-question",)  # the old portal's anonymous JSON endpoint (rate-limited)


# ------------------------------------------------------------------ helpers
def lang() -> str:
    return getattr(g, "lang", "en")


def T(key: str, **params) -> str:  # noqa: N802
    return i18n.t(key, lang(), **params)


def store() -> Store:
    from flask import current_app

    return current_app.extensions["padhaidost_store"]


def guard() -> UsageGuard:
    from flask import current_app

    return current_app.extensions["padhaidost_guard"]


def mailer():
    from flask import current_app

    return current_app.extensions.get("padhaidost_mailer")


def visitor() -> str:
    fwd = request.headers.get("X-Forwarded-For", "")
    return (fwd.split(",")[0].strip() if fwd else request.remote_addr) or "unknown"


def current_user() -> dict | None:
    uid = session.get("uid")
    u = store().get("users", uid) if uid else None
    if u and u.get("blocked"):
        session.clear()
        return None
    return u


def login_required(fn):
    @wraps(fn)
    def inner(*a, **kw):
        if not g.user:
            if request.is_json or request.path.startswith("/me/"):
                return jsonify(ok=False, error=T("need_login")), 401
            flash(T("need_login"), "info")
            return redirect(url_for("web.login", next=request.full_path.rstrip("?")))
        return fn(*a, **kw)
    return inner


def admin_required(fn):
    @wraps(fn)
    def inner(*a, **kw):
        if not sv.is_admin(g.user):
            abort(403)
        return fn(*a, **kw)
    return inner


def csrf_token() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(24)
    return session["csrf"]


def check_csrf() -> None:
    sent = request.form.get("csrf") or request.headers.get("X-CSRF", "")
    if not sent or not secrets.compare_digest(sent, session.get("csrf", "") or "-"):
        abort(400, "csrf")


def limited(action: str) -> bool:
    return not guard().try_use(visitor(), action)


def problem(e: sv.Problem) -> str:
    return T(e.key, **e.params)


def flash_problem(e: sv.Problem) -> None:
    flash(problem(e), "error")


def safe_next(target: str | None, default: str = "/dashboard") -> str:
    if target and target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return default


def back(default: str = "/") -> str:
    return safe_next(request.form.get("back") or request.args.get("back"), default)


def when(value, fmt: str = "%d %b, %I:%M %p") -> str:
    dt = parse_dt(value)
    return dt.astimezone(IST).strftime(fmt) if dt else ""


def day_of(value) -> str:
    d = quiz.parse_date(value)
    return d.strftime("%d %b %Y") if d else ""


def ago(value) -> str:
    dt = parse_dt(value)
    if not dt:
        return ""
    mins = int((now() - dt).total_seconds() // 60)
    if mins < 1:
        return T("just_now")
    if mins < 60:
        return T("mins_ago", n=mins)
    if mins < 60 * 24:
        return T("hours_ago", n=mins // 60)
    return T("days_ago", n=mins // (60 * 24))


def whatsapp(text: str) -> str:
    return f"https://wa.me/?text={quote(text)}"


def lang_url(code: str) -> str:
    args = request.args.to_dict()
    args["lang"] = code
    return request.path + "?" + "&".join(f"{quote(k)}={quote(str(v))}" for k, v in args.items())


def user_label(username: str) -> str:
    if username == sv.GUEST:
        return T("guest")
    u = sv.find_user(store(), username)
    return (u.get("display_name") or username) if u else username


def allow_cloud() -> bool:
    return guard().try_use(visitor(), "ai")


def _level() -> str:
    return content.level_ok(request.values.get("level", ""))


def _subject(level: str = "") -> str:
    s = request.values.get("subject", "")
    if s not in quiz.ALL_SUBJECTS or (level and s not in quiz.SUBJECTS[level]):
        return ""
    return s


def _seed() -> str:
    s = re.sub(r"[^a-z0-9]", "", request.values.get("seed", "").lower())[:12]
    return s or secrets.token_hex(4)


# ------------------------------------------------------------------ app
def _make_store(app: Flask) -> Store:
    if app.config.get("STORE") is not None:
        return app.config["STORE"]
    info = config.firebase_service_account()
    if info:
        try:
            return Store(firestore_from_service_account(info, config.FIRESTORE_APP))
        except Exception as exc:  # noqa: BLE001 - a bad key must not take the site down
            app.logger.error("Firestore unavailable, using SQLite: %s", exc)
    return Store(SQLiteBackend(app.config["DB_PATH"]))


def _secret_key(st: Store) -> str:
    env = config.secret_key_env()
    if env:
        return env
    meta = st.get("meta", "secret")
    if meta and meta.get("key"):
        return meta["key"]
    key = secrets.token_hex(32)
    st.insert("meta", {"key": key}, doc_id="secret")
    return key


def _asset_version() -> str:
    h = hashlib.sha1()
    for path in (STATIC / "css" / "app.css", STATIC / "js" / "app.js", STATIC / "js" / "tools.js", STATIC / "js" / "sw.js"):
        if path.exists():
            h.update(path.read_bytes())
    return h.hexdigest()[:10]


def create_app(test_config: dict | None = None) -> Flask:
    from . import ROOT

    app = Flask(APP_NAME, root_path=str(ROOT), static_folder="static", template_folder="templates")
    app.config.update(DB_PATH=config.DB_PATH, MAX_CONTENT_LENGTH=256 * 1024, SEND_FILE_MAX_AGE_DEFAULT=86400,
                      SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_HTTPONLY=True,
                      PERMANENT_SESSION_LIFETIME=timedelta(days=30), SAMPLES=config.SAMPLE_DATA)
    if test_config:
        app.config.update(test_config)
    app.json.ensure_ascii = False
    app.json.sort_keys = False
    st = _make_store(app)
    app.extensions["padhaidost_store"] = st
    app.extensions["padhaidost_guard"] = app.config.get("GUARD") or UsageGuard()
    app.extensions["padhaidost_mailer"] = app.config.get("MAILER") or alerts.mailer()
    app.extensions["padhaidost_last_run"] = [0.0]
    app.extensions["padhaidost_asset"] = _asset_version()
    app.secret_key = _secret_key(st)
    if not app.config.get("TESTING") and not app.debug:
        app.config["SESSION_COOKIE_SECURE"] = APP_URL.startswith("https") and bool(config.get_secret("RENDER"))
    if app.config["SAMPLES"]:
        samples.seed(st)
    content.load()

    @app.before_request
    def _before():
        chosen = request.args.get("lang", "")
        if chosen not in i18n.LANGS:
            chosen = request.cookies.get("lang", "")
        if chosen not in i18n.LANGS:
            chosen = request.accept_languages.best_match(["en", "hi", "ur"]) or "en"
        g.lang = chosen
        g.user = current_user()
        last = app.extensions["padhaidost_last_run"]
        if time.time() - last[0] > 300:
            last[0] = time.time()
            try:
                sv.run_reminders(st, mailer=app.extensions["padhaidost_mailer"])
            except Exception as exc:  # noqa: BLE001
                app.logger.warning("reminders: %s", exc)
        if request.method == "POST" and not request.path.startswith("/api/") and request.path not in CSRF_FREE:
            check_csrf()

    @app.after_request
    def _after(resp: Response):
        if request.args.get("lang") in i18n.LANGS:
            resp.set_cookie("lang", request.args["lang"], max_age=60 * 60 * 24 * 365, samesite="Lax")
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        resp.headers.setdefault("Permissions-Policy", "microphone=(), camera=(), geolocation=()")
        if request.path.startswith("/api/") or request.path == "/get-questions":
            resp.headers["Access-Control-Allow-Origin"] = "*"
            resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
        if g.get("user") and not request.path.startswith(("/static/", "/api/")):
            resp.headers["Cache-Control"] = "private, no-store"
        return resp

    @app.context_processor
    def _ctx():
        u = g.get("user")
        return {
            "t": T, "lang": lang(), "dir": "rtl" if lang() in i18n.RTL else "ltr", "LANGS": i18n.LANGS,
            "speech_lang": i18n.SPEECH[lang()], "APP_NAME": APP_NAME, "APP_VERSION": APP_VERSION, "APP_URL": APP_URL,
            "REPO_URL": REPO_URL, "COMPANY": COMPANY, "AUTHOR": AUTHOR, "SDGS": SDGS, "HELPLINES": HELPLINES, "user": u,
            "sv": sv, "quiz": quiz, "is_admin": sv.is_admin(u), "unread": sv.unread(store(), u["username"]) if u else 0,
            "csrf": csrf_token(), "when": when, "day_of": day_of, "ago": ago, "whatsapp": whatsapp, "lang_url": lang_url,
            "user_label": user_label, "store_kind": store().kind, "tr": lambda d: tr(d, lang()), "LEVEL_KEYS": LEVEL_KEYS,
            "ASSET_V": app.extensions["padhaidost_asset"], "CONTACT_FORM": CONTACT_FORM,
            "google_config": config.firebase_web_config() if config.firebase_service_account() else None,
            "SUBSIDYSAATHI_URL": SUBSIDYSAATHI_URL, "ROTIBANK_URL": ROTIBANK_URL, "SEHATDOST_URL": SEHATDOST_URL,
            "date_local": lambda d=0: (now().astimezone(IST) + timedelta(days=d)).strftime("%Y-%m-%d"),
        }

    for code, key in ((403, "e403"), (404, "e404"), (500, "e500")):
        app.register_error_handler(code, _error_page(code, key))

    @app.errorhandler(400)
    def _400(e):
        if request.path.startswith(("/api/", "/me/")) or request.is_json:
            return jsonify(error="bad request"), 400
        return render_template("error.html", code=400, title=T("e400_title"), text=T("e400_d")), 400

    @app.errorhandler(413)
    def _413(e):
        if request.path.startswith(("/api/", "/me/")):
            return jsonify(error="too large"), 413
        return render_template("error.html", code=413, title=T("e413_title"), text=T("e400_d")), 413

    app.register_blueprint(web)
    app.register_blueprint(api)
    return app


def _error_page(code: int, key: str):
    def handler(e):
        if request.path.startswith(("/api/", "/me/")):
            return jsonify(error=key), code
        return render_template("error.html", code=code, title=T(f"{key}_title"), text=T(f"{key}_d")), code
    return handler


def bank():
    return sv.full_bank(store())


# ================================================================== home
@web.get("/")
def home():
    st = store()
    by_id = bank()[1]
    daily = [by_id[i] for i in quiz.daily_ids(content.QUESTIONS, today_ist()) if i in by_id]
    return render_template("index.html", doubts=sv.doubts(st, answered=True)[:4], slots=sv.open_slots(st)[:3],
                           circles=sv.circles(st)[:3], counts=content.counts(), phrase=content.phrase_of_day(lang()),
                           daily_first=quiz.present(daily[0], lang(), "home") if daily else None,
                           impact=sv.global_impact(st))


@web.get("/home")
def old_home():
    return redirect(url_for("web.home"), 301)


# ================================================================== practice: quizzes, daily challenge, mock tests
@web.get("/quizzes")
def quizzes():
    """The old quizzes page: now the practice hub (bank by class and subject, daily
    challenge, mock tests, AI practice and the old Open Trivia GK quiz)."""
    return render_template("quizzes.html", counts=content.counts())


@web.route("/practice", methods=["GET", "POST"])
def practice():
    level = _level()
    subject = _subject(level)
    seed = _seed()
    all_q, by_id = bank()
    if request.method == "POST":
        if limited("check"):
            abort(429)
        ids = [i for i in request.form.getlist("ids") if i in by_id][:30]
        answers = {i: request.form.get(f"a_{i}") for i in ids}
        result = quiz.grade(answers, by_id, lang(), ids)
        sv.count_practice(result["total"])
        rows = [quiz.present(by_id[i], lang(), seed) for i in ids]
        return render_template("practice.html", rows=rows, result=result, level=level, subject=subject, seed=seed, mode="practice")
    n = sv.to_int(request.args.get("n"), PRACTICE_SIZE, 5, 30)
    picked = quiz.pick(all_q, n, seed, level, subject)
    rows = [quiz.present(q, lang(), seed) for q in picked]
    return render_template("practice.html", rows=rows, result=None, level=level, subject=subject, seed=seed, mode="practice",
                           available=len(quiz.filter_bank(all_q, level, subject)))


@web.route("/daily", methods=["GET", "POST"])
def daily():
    level = _level()
    day = today_ist()
    _, by_id = bank()
    ids = quiz.daily_ids(content.QUESTIONS, day, level)
    seed = f"d{day.strftime('%Y%m%d')}"
    rows = [quiz.present(by_id[i], lang(), seed) for i in ids]
    result = None
    if request.method == "POST":
        if limited("check"):
            abort(429)
        result = quiz.grade({i: request.form.get(f"a_{i}") for i in ids}, by_id, lang(), ids)
        sv.count_practice(result["total"])
    return render_template("practice.html", rows=rows, result=result, level=level, subject="", seed=seed, mode="daily",
                           day=day.isoformat())


@web.get("/mock")
def mock():
    return render_template("mock.html", counts=content.counts(), certs=sv.my_certs(store(), g.user["username"]) if g.user else [])


@web.post("/mock/start")
def mock_start():
    from flask import current_app

    level = _level()
    subject = _subject(level)
    picked = quiz.pick(bank()[0], quiz.MOCK_SIZE, level=level, subject=subject)
    if len(picked) < 5:
        flash(T("mock_too_few"), "error")
        return redirect(url_for("web.mock"))
    seed = secrets.token_hex(4)
    token = quiz.mock_token([q["id"] for q in picked], current_app.secret_key, level=level, subject=subject)
    rows = [quiz.present(q, lang(), seed) for q in picked]
    return render_template("mock_test.html", rows=rows, token=token, seed=seed, level=level, subject=subject,
                           minutes=quiz.MOCK_MINUTES)


@web.post("/mock/submit")
def mock_submit():
    from flask import current_app

    data = quiz.read_mock_token(request.form.get("token", ""), current_app.secret_key)
    if not data:
        abort(400)
    if limited("check"):
        abort(429)
    _, by_id = bank()
    ids = [i for i in data["ids"] if i in by_id]
    result = quiz.grade({i: request.form.get(f"a_{i}") for i in ids}, by_id, lang(), ids)
    sv.count_practice(result["total"])
    cert = None
    if g.user and not data["late"]:
        cert = sv.issue_certificate(store(), g.user, result, data.get("l", ""), data.get("s", ""))
    seed = re.sub(r"[^a-f0-9]", "", request.form.get("seed", ""))[:8] or "x"
    rows = [quiz.present(by_id[i], lang(), seed) for i in ids]
    return render_template("practice.html", rows=rows, result=result, level=data.get("l", ""), subject=data.get("s", ""),
                           seed=seed, mode="mock", cert=cert, late=data["late"])


@web.get("/practice/ai")
def practice_ai():
    return render_template("practice_ai.html")


@web.get("/cert/<code>.pdf")
def cert_pdf(code: str):
    c = sv.cert_by_code(store(), code)
    if not c:
        abort(404)
    if limited("pdf"):
        abort(429)
    return Response(pdf.certificate(c, lang()), mimetype="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="PadhaiDost-certificate-{c["code"]}.pdf"'})


@web.get("/verify")
@web.get("/verify/<code>")
def verify(code: str = ""):
    code = code or request.args.get("code", "")
    return render_template("verify.html", cert=sv.cert_by_code(store(), code) if code else None, code=code)


@web.get("/worksheet")
def worksheet():
    return render_template("worksheet.html", counts=content.counts())


@web.get("/worksheet.pdf")
def worksheet_pdf():
    if limited("pdf"):
        abort(429)
    level = _level()
    subject = _subject(level)
    seed = _seed()
    n = sv.to_int(request.args.get("n"), 10, 5, 30)
    picked = quiz.pick(bank()[0], n, seed, level, subject)
    if not picked:
        abort(404)
    title = request.args.get("title", "").strip()[:80] or " · ".join(
        x for x in (T(LEVEL_KEYS[level]) if level else "", T("subj_" + subject) if subject else T("all_subjects")) if x)
    body = pdf.worksheet(picked, title, lang(), seed, key=request.args.get("key", "1") == "1")
    return Response(body, mimetype="application/pdf", headers={"Content-Disposition": 'inline; filename="PadhaiDost-worksheet.pdf"'})


# ================================================================== AI tutor
@web.get("/tutor")
def tutor():
    return render_template("tutor.html")


# ================================================================== on-device tools
@web.get("/planner")
def planner():
    return render_template("planner.html")


@web.get("/flashcards")
def flashcards():
    return render_template("flashcards.html", decks=content.DECKS)


@web.get("/learn")
def learn():
    return render_template("learn.html", fln=content.FLN)


@web.get("/languages")
def languages():
    return render_template("languages.html", data=content.LANGUAGES, fln=content.FLN, phrase=content.phrase_of_day(lang()))


# ================================================================== courses, resources, careers, scholarships
@web.get("/courses")
def courses():
    level = request.args.get("level", "")
    lg = request.args.get("in", "")
    return render_template("courses.html", rows=content.find_courses(level if level in ("p", "m", "s", "h", "ug", "pg") else "",
                                                                     lg if lg in i18n.LANGS else ""),
                           level=level, lg=lg, old_levels=OLD_LEVELS)


@web.get("/resources")
def resources():
    return render_template("resources.html", courses=content.COURSES, counts=content.counts())


@web.get("/careers")
def careers():
    return render_template("careers.html", careers=content.CAREERS, exams=content.EXAMS, note=content.EXAM_NOTE)


@web.get("/exams")
def exams():
    return redirect(url_for("web.careers") + "#exams")


@web.get("/scholarships")
def scholarships():
    level = request.args.get("level", "")
    group = request.args.get("group", "")
    income = sv.to_float(request.args.get("income"))
    rows = content.find_scholarships(level if level in content.SCH_LEVELS else "", group if group in content.SCH_GROUPS else "",
                                     income if income is not None and 0 <= income <= 100 else None, request.args.get("q", ""))
    saved = {s["slug"]: s for s in sv.saved_scholarships(store(), g.user["username"])} if g.user else {}
    return render_template("scholarships.html", rows=rows, level=level, group=group, income=request.args.get("income", ""),
                           q=request.args.get("q", ""), saved=saved, states=content.STATE_PORTALS, more=content.MORE_LINKS,
                           checked=content.CHECKED)


@web.get("/scholarships/<slug>")
def scholarship_page(slug: str):
    s = content.scholarship(slug)
    if not s:
        abort(404)
    saved = next((x for x in sv.saved_scholarships(store(), g.user["username"]) if x["slug"] == slug), None) if g.user else None
    return render_template("scholarship.html", s=s, saved=saved, checked=content.CHECKED)


@web.post("/me/saved")
@login_required
def me_saved():
    f = request.form
    try:
        if f.get("do") == "remove":
            sv.unsave_scholarship(store(), g.user, f.get("slug", ""))
            flash(T("removed"), "success")
        else:
            sv.save_scholarship(store(), g.user, f.get("slug", ""), f.get("deadline", ""), f.get("note", ""))
            flash(T("saved_sch"), "success")
    except sv.Problem as e:
        flash_problem(e)
    return redirect(back("/scholarships"))


# ================================================================== education data (old literacy tracker)
@web.get("/literacy-tracker")
def literacy_tracker():
    return render_template("data.html", states=edudata.states(), countries=edudata.COUNTRIES, indicators=edudata.INDICATORS)


@web.get("/data")
def data_page():
    return redirect(url_for("web.literacy_tracker"))


# ================================================================== doubt board (old Teacher-Student Portal)
@web.get("/portal")
def portal():
    subject = request.args.get("subject", "")
    level = content.level_ok(request.args.get("level", ""))
    state = request.args.get("show", "")
    rows = sv.doubts(store(), subject if subject in sv.DOUBT_SUBJECTS else "", level,
                     answered=True if state == "answered" else False if state == "open" else None)
    return render_template("portal.html", rows=rows[:80], subject=subject, level=level, show=state)


@web.route("/doubts/ask", methods=["GET", "POST"])
def doubt_ask():
    if request.method == "POST":
        if not g.user:
            flash(T("need_login"), "info")
            return redirect(url_for("web.login", next="/doubts/ask"))
        if limited("post"):
            abort(429)
        f = request.form
        try:
            d = sv.ask_doubt(store(), g.user, f.get("title", ""), f.get("body", ""), f.get("subject", "other"),
                             f.get("level", ""), bool(f.get("anonymous")))
        except sv.Problem as e:
            flash_problem(e)
            return render_template("doubt_ask.html", form=f), 400
        if d["crisis"]:
            flash(T("crisis_flash"), "info")
        return redirect(url_for("web.doubt_page", did=d["id"]))
    return render_template("doubt_ask.html", form={})


@web.get("/doubts/<did>")
def doubt_page(did: str):
    d = store().get("doubts", did)
    if not d or (d.get("hidden") and not sv.is_admin(g.user)):
        abort(404)
    return render_template("doubt.html", d=d, answers=sv.answers_for(store(), did))


@web.post("/doubts/<did>/answer")
@login_required
def doubt_answer(did: str):
    if limited("post"):
        abort(429)
    try:
        sv.answer_doubt(store(), g.user, did, request.form.get("body", ""), mailer())
        flash(T("answer_posted"), "success")
    except sv.Problem as e:
        flash_problem(e)
    return redirect(url_for("web.doubt_page", did=did))


@web.post("/answers/<aid>/helpful")
@login_required
def answer_helpful(aid: str):
    try:
        sv.mark_helpful(store(), g.user, aid)
    except sv.Problem as e:
        flash_problem(e)
    a = store().get("answers", aid)
    return redirect(url_for("web.doubt_page", did=a["doubt_id"]) if a else url_for("web.portal"))


@web.post("/ask-question")
def legacy_ask():
    """The old portal page posted {"question": "..."} here without signing in."""
    if limited("post"):
        return jsonify(error=T("e429", m=guard().minutes_until_free(visitor(), "post"))), 429
    body = request.get_json(silent=True) or request.form
    question = str(body.get("question") or "").strip()
    if not question:
        return jsonify(error="Question is required!"), 400
    try:
        d = sv.ask_doubt(store(), g.user, question.split("\n")[0][:160], "\n".join(question.split("\n")[1:]))
    except sv.Problem as e:
        return jsonify(error=problem(e)), 400
    return jsonify(message="Question submitted successfully!", id=d["id"], url=f"{APP_URL}/doubts/{d['id']}"), 200


@web.get("/get-questions")
def legacy_get():
    return jsonify(sv.legacy_questions(store()))


@web.post("/submit-reply")
def legacy_reply():
    """Old shape {"questionId", "reply"}; now only verified teachers may answer."""
    body = request.get_json(silent=True) or {}
    if not (body.get("questionId") and body.get("reply")):
        return jsonify(error="Both question ID and reply are required!"), 400
    if not g.user:
        return jsonify(error=T("need_login")), 401
    try:
        sv.answer_doubt(store(), g.user, str(body["questionId"]), str(body["reply"]), mailer())
    except sv.Problem as e:
        return jsonify(error=problem(e)), 403
    return jsonify(message="Reply submitted successfully!"), 200


# ================================================================== volunteer tutors
@web.get("/tutors")
def tutors():
    subject = request.args.get("subject", "")
    level = content.level_ok(request.args.get("level", ""))
    st = store()
    mine = sorted(st.where("slots", teacher=g.user["username"]), key=lambda s: s["start"], reverse=True)[:20] \
        if sv.is_teacher(g.user) else []
    return render_template("tutors.html", slots=sv.open_slots(st, subject=subject if subject in sv.DOUBT_SUBJECTS else "", level=level),
                           mine=mine, subject=subject, level=level)


@web.post("/tutors/slots")
@login_required
def slot_new():
    if limited("post"):
        abort(429)
    try:
        sv.create_slot(store(), g.user, request.form)
        flash(T("slot_added"), "success")
    except sv.Problem as e:
        flash_problem(e)
    return redirect(url_for("web.tutors") + "#my-slots")


@web.post("/slots/<sid>/delete")
@login_required
def slot_delete(sid: str):
    try:
        sv.delete_slot(store(), g.user, sid)
    except sv.Problem as e:
        flash_problem(e)
    return redirect(url_for("web.tutors") + "#my-slots")


@web.post("/slots/<sid>/book")
@login_required
def slot_book(sid: str):
    if limited("post"):
        abort(429)
    try:
        b = sv.book_slot(store(), g.user, sid, request.form.get("reason", ""), bool(request.form.get("guardian_ok")), mailer())
    except sv.Problem as e:
        flash_problem(e)
        return redirect(url_for("web.tutors"))
    flash(T("booked"), "success")
    return redirect(url_for("web.booking", bid=b["id"]))


@web.get("/bookings/<bid>")
@login_required
def booking(bid: str):
    b = store().get("bookings", bid)
    if not b or not sv.booking_party(g.user, b):
        abort(404)
    slot = store().get("slots", b["slot_id"]) or {}
    return render_template("booking.html", b=b, slot=slot, msgs=sv.booking_messages(store(), bid),
                           is_teacher_side=g.user["username"] == b["teacher"])


@web.post("/bookings/<bid>/action")
@login_required
def booking_action(bid: str):
    f = request.form
    do = f.get("do", "")
    try:
        if do == "message":
            if limited("post"):
                abort(429)
            sv.add_message(store(), g.user, bid, f.get("text", ""), mailer())
        elif do == "cancel":
            sv.cancel_booking(store(), g.user, bid, mailer())
            flash(T("cancelled"), "success")
        elif do in ("done", "no_show"):
            sv.finish_booking(store(), g.user, bid, do)
            flash(T("saved"), "success")
        else:
            abort(400)
    except sv.Problem as e:
        flash_problem(e)
    return redirect(url_for("web.booking", bid=bid))


# ================================================================== books and devices
@web.route("/donate", methods=["GET", "POST"])
def donate():
    st = store()
    if request.method == "POST":
        if not g.user:
            return redirect(url_for("web.login", next="/donate"))
        if limited("post"):
            abort(429)
        try:
            d = sv.create_donation(st, g.user, request.form, mailer())
        except sv.Problem as e:
            flash_problem(e)
            return render_template("donate.html", rows=sv.open_donations(st), ngos=sv.verified_ngos(st), form=request.form), 400
        flash(T("donation_posted"), "success")
        return redirect(url_for("web.donation", did=d["id"]))
    city = request.args.get("city", "")
    kind = request.args.get("kind", "")
    return render_template("donate.html", rows=sv.open_donations(st, city, kind if kind in sv.DONATION_KINDS else ""),
                           ngos=sv.verified_ngos(st), form={}, city=city, kind=kind)


@web.get("/donate/<did>")
def donation(did: str):
    d = store().get("donations", did)
    if not d:
        abort(404)
    me = g.user["username"] if g.user else ""
    can_see_code = me == d["owner"] or sv.is_admin(g.user)
    return render_template("donation.html", d=d, can_see_code=can_see_code,
                           ngo=sv.find_user(store(), d["accepted_by"]) if d.get("accepted_by") else None)


@web.post("/donate/<did>/action")
@login_required
def donation_action(did: str):
    f = request.form
    try:
        do = f.get("do", "")
        if do == "accept":
            sv.accept_donation(store(), g.user, did, mailer())
        elif do == "received":
            sv.complete_donation(store(), g.user, did, f.get("code", ""), mailer())
        elif do == "cancel":
            sv.cancel_donation(store(), g.user, did)
        else:
            abort(400)
        flash(T("saved"), "success")
    except sv.Problem as e:
        flash_problem(e)
    return redirect(url_for("web.donation", did=did))


# ================================================================== class quizzes
@web.route("/class", methods=["GET", "POST"])
@login_required
def class_quizzes():
    st = store()
    if request.method == "POST":
        if limited("post"):
            abort(429)
        try:
            cq = sv.create_class_quiz(st, g.user, request.form)
        except sv.Problem as e:
            flash_problem(e)
            return redirect(url_for("web.class_quizzes"))
        flash(T("quiz_made", code=cq["code"]), "success")
        return redirect(url_for("web.class_quiz", cq_id=cq["id"]))
    mine = sorted(st.where("quizzes", teacher=g.user["username"]), key=lambda q: q["created"], reverse=True)
    return render_template("class.html", mine=mine, counts=content.counts(),
                           attempts={q["id"]: len(st.where("attempts", quiz_id=q["id"])) for q in mine})


@web.get("/class/<cq_id>")
@login_required
def class_quiz(cq_id: str):
    cq = store().get("quizzes", cq_id)
    if not cq or (cq["teacher"] != g.user["username"] and not sv.is_admin(g.user)):
        abort(404)
    return render_template("class_quiz.html", cq=cq, attempts=sv.quiz_attempts(store(), cq_id),
                           questions=sv.quiz_questions(store(), cq))


@web.get("/class/<cq_id>.csv")
@login_required
def class_csv(cq_id: str):
    cq = store().get("quizzes", cq_id)
    if not cq or (cq["teacher"] != g.user["username"] and not sv.is_admin(g.user)):
        abort(404)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["name", "score", "total", "percent", "submitted (IST)"])
    for a in sv.quiz_attempts(store(), cq_id):
        w.writerow([a["name"], a["score"], a["total"], a["percent"], when(a["created"], "%Y-%m-%d %H:%M")])
    return Response("\ufeff" + buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{cq["code"]}-results.csv"'})


@web.post("/class/<cq_id>/action")
@login_required
def class_action(cq_id: str):
    do = request.form.get("do", "")
    try:
        if do in ("open", "close"):
            sv.set_quiz_open(store(), g.user, cq_id, do == "open")
        elif do == "delete":
            sv.delete_class_quiz(store(), g.user, cq_id)
            flash(T("removed"), "success")
            return redirect(url_for("web.class_quizzes"))
        else:
            abort(400)
    except sv.Problem as e:
        flash_problem(e)
    return redirect(url_for("web.class_quiz", cq_id=cq_id))


@web.route("/join", methods=["GET", "POST"])
def join():
    code = quiz.clean_code(request.values.get("code", ""))
    if code:
        cq = sv.quiz_by_code(store(), code)
        if cq:
            return redirect(url_for("web.join_quiz", code=code))
        flash(T("err_code_unknown"), "error")
    return render_template("join.html", code=code)


@web.route("/join/<code>", methods=["GET", "POST"])
def join_quiz(code: str):
    cq = sv.quiz_by_code(store(), code)
    if not cq:
        abort(404)
    rows_full = sv.quiz_questions(store(), cq)
    seed = f"j{cq['code'].lower()}"
    rows = [quiz.present(q, lang(), seed) for q in rows_full]
    if request.method == "POST":
        if limited("check"):
            abort(429)
        answers = {q["id"]: request.form.get(f"a_{q['id']}") for q in rows_full}
        try:
            att = sv.submit_attempt(store(), cq, request.form.get("name", ""), g.user, answers, lang())
        except sv.Problem as e:
            flash_problem(e)
            return render_template("join_quiz.html", cq=cq, rows=rows, seed=seed, result=None, name=request.form.get("name", "")), 400
        return render_template("join_quiz.html", cq=cq, rows=rows, seed=seed, result=att["result"], name=att["name"])
    return render_template("join_quiz.html", cq=cq, rows=rows, seed=seed, result=None, name=g.user["display_name"] if g.user else "")


# ================================================================== study circles
@web.get("/circles")
def circles_page():
    level = content.level_ok(request.args.get("level", ""))
    return render_template("circles.html", rows=sv.circles(store(), level), level=level,
                           mine=sv.circles(store(), mine=g.user["username"]) if g.user else [])


@web.route("/circles/new", methods=["GET", "POST"])
@login_required
def circle_new():
    if request.method == "POST":
        if limited("post"):
            abort(429)
        try:
            c = sv.create_circle(store(), g.user, request.form)
        except sv.Problem as e:
            flash_problem(e)
            return render_template("circle_new.html", form=request.form), 400
        if c["status"] == "approved":
            return redirect(url_for("web.circle_page", cid=c["id"]))
        flash(T("circle_pending"), "info")
        return redirect(url_for("web.circles_page"))
    return render_template("circle_new.html", form={})


@web.get("/circles/<cid>")
def circle_page(cid: str):
    c = store().get("circles", cid)
    if not c or (c["status"] != "approved" and not (g.user and (g.user["username"] == c["owner"] or sv.is_admin(g.user)))):
        abort(404)
    return render_template("circle.html", c=c, posts=sv.circle_posts(store(), cid),
                           member=bool(g.user and g.user["username"] in c["members"]))


@web.post("/circles/<cid>/action")
@login_required
def circle_action(cid: str):
    f = request.form
    do = f.get("do", "")
    try:
        if do in ("join", "leave"):
            sv.join_circle(store(), g.user, cid, do == "join")
        elif do == "post":
            if limited("post"):
                abort(429)
            p = sv.add_post(store(), g.user, cid, f.get("text", ""))
            if p["crisis"]:
                flash(T("crisis_flash"), "info")
        elif do == "remove":
            sv.remove_post(store(), g.user, f.get("post_id", ""))
        else:
            abort(400)
    except sv.Problem as e:
        flash_problem(e)
    return redirect(url_for("web.circle_page", cid=cid))


# ================================================================== teacher hub
@web.route("/teach", methods=["GET", "POST"])
@login_required
def teach():
    st = store()
    if request.method == "POST":
        if limited("post"):
            abort(429)
        try:
            sv.submit_question(st, g.user, request.form)
            flash(T("question_sent"), "success")
        except sv.Problem as e:
            flash_problem(e)
        return redirect(url_for("web.teach"))
    me = g.user["username"]
    return render_template("teach.html", stats=sv.user_stats(st, g.user),
                           subs=sorted(st.where("submissions", user=me), key=lambda s: s["created"], reverse=True)[:20],
                           open_doubts=sv.doubts(st, answered=False)[:10])


@web.get("/teach/certificate.pdf")
@login_required
def tutor_cert():
    if not sv.is_teacher(g.user):
        abort(403)
    if limited("pdf"):
        abort(429)
    st = store()
    stats = sv.user_stats(st, g.user)
    return Response(pdf.tutor_certificate(g.user, stats["hours"], stats["sessions"], lang()), mimetype="application/pdf",
                    headers={"Content-Disposition": 'inline; filename="PadhaiDost-tutor-certificate.pdf"'})


# ================================================================== reports and contact
@web.post("/report")
@login_required
def report():
    f = request.form
    try:
        sv.report(store(), g.user, f.get("coll", ""), f.get("id", ""), f.get("reason", ""))
        flash(T("reported"), "success")
    except sv.Problem as e:
        flash_problem(e)
    return redirect(back("/"))


@web.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        if limited("feedback"):
            abort(429)
        try:
            sv.add_feedback(store(), g.user, request.form)
            flash(T("feedback_thanks"), "success")
            return redirect(url_for("web.contact"))
        except sv.Problem as e:
            flash_problem(e)
            return render_template("contact.html", form=request.form), 400
    return render_template("contact.html", form={})


# ================================================================== accounts
@web.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if limited("login"):
            flash(T("e429", m=guard().minutes_until_free(visitor(), "login")), "error")
            return render_template("login.html"), 429
        try:
            u = sv.login(store(), request.form.get("username", ""), request.form.get("password", ""))
        except sv.Problem as e:
            flash_problem(e)
            return render_template("login.html"), 401
        _start_session(u)
        return redirect(safe_next(request.args.get("next") or request.form.get("next")))
    return render_template("login.html")


def _start_session(u: dict) -> None:
    session.clear()
    session.permanent = True
    session.update(uid=u["id"], csrf=secrets.token_urlsafe(24))


@web.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        if limited("login"):
            flash(T("e429", m=guard().minutes_until_free(visitor(), "login")), "error")
            return render_template("signup.html"), 429
        f = request.form
        minor = f.get("minor") == "1"
        try:
            extra = {k: f.get(k) for k in ("email", "school", "klass") if f.get(k)}
            u = sv.signup(store(), f.get("username", ""), f.get("password", ""), f.get("display_name", ""), f.get("city", ""),
                          minor=minor, lang=lang(), **extra)
        except sv.Problem as e:
            flash_problem(e)
            return render_template("signup.html"), 400
        _start_session(u)
        flash(T("signup_ok"), "success")
        wants = f.get("wants")
        return redirect(url_for("web.profile") + "#verify" if wants in ("teacher", "ngo") and not minor else url_for("web.dashboard"))
    return render_template("signup.html")


@web.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("web.home"))


@web.post("/auth/google")
def auth_google():
    if not config.firebase_service_account():
        return jsonify(ok=False, error=T("google_off")), 400
    if limited("login"):
        return jsonify(ok=False, error=T("e429", m=guard().minutes_until_free(visitor(), "login"))), 429
    body = request.get_json(silent=True) or {}
    try:
        from firebase_admin import auth

        info = verify_google_token(str(body.get("token", "")), auth)
    except Exception:  # noqa: BLE001 - any bad token
        return jsonify(ok=False, error=T("err_login")), 401
    try:
        u = sv.google_login(store(), info["uid"], info.get("email", ""), info.get("name", ""),
                            bool(info.get("email_verified")), config.admin_emails())
    except sv.Problem as e:
        return jsonify(ok=False, error=problem(e)), 403
    _start_session(u)
    return jsonify(ok=True, next=safe_next(body.get("next")))


def verify_google_token(token: str, auth=None) -> dict:
    """Checks a Firebase ID token (tests replace this)."""
    import firebase_admin
    from firebase_admin import credentials

    try:
        firebase_admin.get_app()
    except ValueError:
        info = config.firebase_service_account()
        firebase_admin.initialize_app(credentials.Certificate(info), {"projectId": info.get("project_id")})
    if auth is None:
        from firebase_admin import auth
    return auth.verify_id_token(token, clock_skew_seconds=10)


@web.get("/dashboard")
@login_required
def dashboard():
    st = store()
    me = g.user["username"]
    bookings = sorted(st.where("bookings", user=me) + st.where("bookings", teacher=me), key=lambda b: b["start"], reverse=True)
    saved = [dict(s, sch=content.scholarship(s["slug"])) for s in sv.saved_scholarships(st, me)]
    return render_template("dashboard.html", stats=sv.user_stats(st, g.user), bookings=bookings[:10], saved=saved,
                           my_doubts=sv.doubts(st, mine=me)[:6], certs=sv.my_certs(st, me)[:6],
                           my_circles=sv.circles(st, mine=me)[:6],
                           my_donations=sorted(st.where("donations", owner=me), key=lambda d: d["created"], reverse=True)[:5])


@web.get("/notifications")
@login_required
def notifications_page():
    rows = sv.notifications(store(), g.user["username"])
    sv.mark_read(store(), g.user["username"])
    return render_template("notifications.html", rows=rows)


@web.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        f = request.form
        try:
            if f.get("do") in ("teacher", "ngo"):
                sv.apply_verification(store(), g.user, f["do"], f, mailer())
                flash(T("verify_sent"), "success")
            else:
                data = {k: f.get(k, "") for k in ("display_name", "city", "phone", "email", "about", "lang", "school", "klass")}
                data["email_alerts"] = bool(f.get("email_alerts"))
                if "minor" in f or f.get("minor_box") == "1":
                    data["minor"] = f.get("minor")
                sv.update_profile(store(), g.user, data)
                flash(T("saved"), "success")
        except sv.Problem as e:
            flash_problem(e)
        return redirect(url_for("web.profile"))
    return render_template("profile.html", synced=bool(sv.get_records(store(), g.user)))


@web.get("/me/records")
@login_required
def me_records():
    rec = sv.get_records(store(), g.user)
    return jsonify(ok=True, records=rec["data"] if rec else None, updated=rec["updated"] if rec else "")


@web.post("/me/records")
@login_required
def me_records_save():
    if limited("sync"):
        return jsonify(ok=False, error="limit"), 429
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get("records"), dict):
        return jsonify(ok=False, error="bad request"), 400
    try:
        stamp = sv.save_records(store(), g.user, body["records"], config.RECORDS_MAX_KB)
    except sv.Problem as e:
        return jsonify(ok=False, error=problem(e)), 413
    return jsonify(ok=True, updated=stamp)


@web.post("/me/records/delete")
@login_required
def me_records_delete():
    sv.delete_records(store(), g.user)
    return jsonify(ok=True)


# ================================================================== info pages
@web.get("/about")
def about():
    return render_template("about.html")


@web.get("/impact")
def impact():
    return render_template("impact.html", impact=sv.global_impact(store()))


@web.get("/developers")
def developers():
    return render_template("developers.html")


@web.get("/offline")
def offline():
    return render_template("offline.html")


# ================================================================== admin
@web.get("/admin")
@login_required
@admin_required
def admin():
    st = store()
    return render_template("admin.html", q=sv.admin_queues(st), impact=sv.global_impact(st),
                           users=sorted(st.all("users"), key=lambda u: u["created"], reverse=True)[:60])


@web.post("/admin/action")
@login_required
@admin_required
def admin_action():
    f = request.form
    st = store()
    try:
        do = f.get("do", "")
        if do in ("verify_yes", "verify_no"):
            sv.decide_verification(st, g.user, f.get("username", ""), do == "verify_yes", mailer())
        elif do in ("block", "unblock"):
            sv.block_user(st, g.user, f.get("username", ""), do == "block")
        else:
            sv.moderate(st, g.user, f.get("coll", ""), f.get("id", ""), do)
        flash(T("saved"), "success")
    except sv.Problem as e:
        flash_problem(e)
    return redirect(url_for("web.admin") + (f"#{f.get('anchor')}" if f.get("anchor") else ""))


@web.get("/admin/report/<rid>")
@login_required
@admin_required
def admin_report(rid: str):
    """A reported tutor booking: the admin can read its chat."""
    r = store().get("reports", rid)
    if not r:
        abort(404)
    item = store().get(r["coll"], r["item_id"]) or {}
    msgs = sv.booking_messages(store(), r["item_id"]) if r["coll"] == "bookings" else []
    return render_template("admin_report.html", r=r, item=item, msgs=msgs)


# ================================================================== PWA + crawlers
@web.get("/manifest.webmanifest")
def manifest():
    icon = [{"src": "/static/img/icon-192.png", "sizes": "192x192"}]
    body = {
        "name": f"{APP_NAME} by {COMPANY['name']}", "short_name": APP_NAME, "start_url": "/?source=pwa", "scope": "/",
        "display": "standalone", "background_color": "#F6F8FC", "theme_color": "#0F4784", "lang": "en-IN",
        "description": "Free learning for every student: practice, planner, doubts, tutors, scholarships and courses.",
        "categories": ["education", "kids", "productivity"],
        "icons": [{"src": "/static/img/icon-192.png", "sizes": "192x192", "type": "image/png"},
                  {"src": "/static/img/icon-512.png", "sizes": "512x512", "type": "image/png"},
                  {"src": "/static/img/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
        "shortcuts": [{"name": "Daily challenge", "url": "/daily", "icons": icon},
                      {"name": "Study planner", "url": "/planner", "icons": icon},
                      {"name": "Scholarships", "url": "/scholarships", "icons": icon}],
    }
    return Response(json.dumps(body, ensure_ascii=False), mimetype="application/manifest+json")


OFFLINE_PAGES = ["/", "/offline", "/planner", "/flashcards", "/learn", "/languages", "/quizzes"]


@web.get("/sw.js")
def service_worker():
    from flask import current_app

    body = (STATIC / "js" / "sw.js").read_text(encoding="utf-8")
    body = body.replace("__ASSET__", current_app.extensions["padhaidost_asset"]).replace("__PAGES__", json.dumps(OFFLINE_PAGES))
    resp = Response(body, mimetype="application/javascript")
    resp.headers["Service-Worker-Allowed"] = "/"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@web.get("/favicon.ico")
def favicon():
    return send_from_directory(STATIC / "img", "favicon.ico", mimetype="image/x-icon")


@web.get("/robots.txt")
def robots():
    return Response("User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /admin\nDisallow: /me/\nDisallow: /join/\n"
                    f"Sitemap: {APP_URL}/sitemap.xml\n", mimetype="text/plain")


@web.get("/sitemap.xml")
def sitemap():
    urls = ["/", "/quizzes", "/practice", "/daily", "/mock", "/practice/ai", "/tutor", "/planner", "/flashcards", "/learn",
            "/languages", "/courses", "/resources", "/careers", "/scholarships", "/literacy-tracker", "/portal", "/tutors",
            "/donate", "/circles", "/worksheet", "/join", "/contact", "/about", "/impact", "/developers"]
    urls += ["/scholarships/" + s["slug"] for s in content.SCHOLARSHIPS]
    body = "".join(f"<url><loc>{APP_URL}{u}</loc></url>" for u in urls)
    return Response(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    f"{body}</urlset>", mimetype="application/xml")


@web.get("/healthz")
def healthz():
    return jsonify(ok=True, app=APP_NAME, version=APP_VERSION, storage=store().kind, questions=len(content.QUESTIONS))


# ================================================================== JSON API (public, read-only + practice)
def _lang_arg() -> str:
    lg = request.args.get("lang", "") or (request.get_json(silent=True) or {}).get("lang", "")
    return lg if lg in i18n.LANGS else "en"


@api.get("/health")
def api_health():
    return jsonify(ok=True, app=APP_NAME, version=APP_VERSION, by=COMPANY["name"], url=APP_URL, questions=len(content.QUESTIONS),
                   docs=f"{APP_URL}/developers")


@api.get("/questions")
def api_questions():
    level = content.level_ok(request.args.get("level", ""))
    subject = request.args.get("subject", "")
    subject = subject if subject in quiz.ALL_SUBJECTS else ""
    seed = re.sub(r"[^a-z0-9]", "", request.args.get("seed", "").lower())[:12] or "api"
    n = sv.to_int(request.args.get("n"), 10, 1, 30)
    lg = _lang_arg()
    picked = quiz.pick(bank()[0], n, seed, level, subject)
    return jsonify(seed=seed, count=len(picked), questions=[quiz.present(q, lg, seed) for q in picked])


@api.post("/check")
def api_check():
    """{"answers": {"<id>": <option index i>}} → score with explanations. Same i as /api/questions."""
    if limited("check"):
        return jsonify(error="limit"), 429
    body = request.get_json(silent=True) or {}
    answers = body.get("answers") if isinstance(body.get("answers"), dict) else {}
    if body.get("id"):
        answers = {str(body["id"]): body.get("i")}
    _, by_id = bank()
    ids = [i for i in answers if i in by_id][:30]
    if not ids:
        return jsonify(error="no known question ids"), 400
    result = quiz.grade({i: answers[i] for i in ids}, by_id, _lang_arg(), ids)
    sv.count_practice(result["total"])
    return jsonify(result)


@api.get("/daily")
def api_daily():
    level = content.level_ok(request.args.get("level", ""))
    day = today_ist()
    seed = f"d{day.strftime('%Y%m%d')}"
    _, by_id = bank()
    return jsonify(date=day.isoformat(), seed=seed,
                   questions=[quiz.present(by_id[i], _lang_arg(), seed) for i in quiz.daily_ids(content.QUESTIONS, day, level)])


def sch_json(s: dict, lg: str) -> dict:
    return {"slug": s["slug"], "name": tr(s["name"], lg), "by": s["by"], "levels": s["levels"], "groups": s["groups"],
            "income_limit_lakh": s.get("income"), "amount": tr(s["amount"], lg), "who": tr(s["who"], lg),
            "window": tr(s["window"], lg), "status": tr(s["status"], lg), "apply": s["apply"], "official": s["info"],
            "page": f"{APP_URL}/scholarships/{s['slug']}"}


@api.get("/scholarships")
def api_scholarships():
    lg = _lang_arg()
    rows = content.find_scholarships(request.args.get("level", ""), request.args.get("group", ""),
                                     sv.to_float(request.args.get("income")), request.args.get("q", ""))
    return jsonify(checked=content.CHECKED, count=len(rows), items=[sch_json(s, lg) for s in rows])


@api.get("/scholarships/<slug>")
def api_scholarship(slug: str):
    s = content.scholarship(slug)
    if not s:
        return jsonify(error="not found"), 404
    return jsonify(sch_json(s, _lang_arg()))


@api.get("/courses")
def api_courses():
    lg = _lang_arg()
    rows = content.find_courses(request.args.get("level", ""), request.args.get("in", ""))
    return jsonify(count=len(rows), items=[{"slug": c["slug"], "name": c["name"], "url": c["url"], "levels": c["levels"],
                                            "languages": c["langs"], "about": tr(c["about"], lg)} for c in rows])


@api.get("/exams")
def api_exams():
    lg = _lang_arg()
    return jsonify(note=tr(content.EXAM_NOTE, lg), items=[{"slug": e["slug"], "name": tr(e["name"], lg), "for": tr(e["for"], lg),
                                                           "when": tr(e["when"], lg), "official": e["url"]} for e in content.EXAMS])


@api.get("/careers")
def api_careers():
    lg = _lang_arg()
    return jsonify(items=[{"slug": c["slug"], "after": c["after"], "name": tr(c["name"], lg), "about": tr(c["about"], lg),
                           "next": c["next"], "exams": c["exams"]} for c in content.CAREERS])


@api.get("/data/<indicator>")
def api_data(indicator: str):
    if limited("data"):
        return jsonify(error="limit"), 429
    codes = [c.strip().upper() for c in request.args.get("countries", "IND,WLD").split(",") if c.strip()]
    try:
        rows = edudata.series(indicator, codes)
    except edudata.DataError as exc:
        return jsonify(error=str(exc), source="World Bank"), 502
    return jsonify(indicator=indicator, code=edudata.INDICATORS.get(indicator), source="World Bank Open Data", series=rows)


@api.get("/states")
def api_states():
    return jsonify(edudata.states(request.args.get("sort", "2011")))


@api.get("/verify/<code>")
def api_verify(code: str):
    c = sv.cert_by_code(store(), code)
    if not c:
        return jsonify(valid=False), 404
    return jsonify(valid=True, name=c["name"], score=c["score"], total=c["total"], percent=c["percent"], level=c["level"],
                   subject=c["subject"], date=day_of(c["created"]))


@api.post("/tutor")
def api_tutor():
    body = request.get_json(silent=True) or {}
    mode = body.get("mode") if body.get("mode") in ai.MODES else "explain"
    level = content.level_ok(body.get("level", "")) or "m"
    if not guard().try_use(visitor(), "ai"):
        return jsonify(text="", provider="limit", crisis=False, error=T("e429", m=guard().minutes_until_free(visitor(), "ai"))), 429
    res = ai.tutor(str(body.get("question", "")), mode, level, _lang_arg(), allow_cloud=lambda: True)
    return jsonify(res)


@api.post("/practice/ai")
def api_practice_ai():
    body = request.get_json(silent=True) or {}
    level = content.level_ok(body.get("level", "")) or "m"
    if not guard().try_use(visitor(), "ai"):
        return jsonify(questions=[], provider="limit", error=T("e429", m=guard().minutes_until_free(visitor(), "ai"))), 429
    res = ai.practice(str(body.get("topic", "")), level, _lang_arg(), sv.to_int(body.get("n"), 5, 3, 10), allow_cloud=lambda: True)
    if not res["questions"]:
        seed = secrets.token_hex(3)
        picked = quiz.pick(bank()[0], 5, seed, level)
        res["fallback"] = [quiz.present(q, _lang_arg(), seed) for q in picked]
    return jsonify(res)


@api.get("/decks")
def api_decks():
    return jsonify([{"id": d["id"], "name": tr(d["name"], _lang_arg()), "cards": d["cards"]} for d in content.DECKS])
