"""Every page renders in English, Hindi and Urdu; the old LearningVersity pages and JSON
endpoints still work; the main flows work end to end through HTTP."""

import re
from datetime import timedelta

import pytest

from padhaidost import quiz
from padhaidost import services as sv
from tests.conftest import csrf_of

PUBLIC = ["/", "/quizzes", "/practice", "/practice?level=h&subject=physics", "/daily", "/daily?level=p", "/mock",
          "/practice/ai", "/verify", "/worksheet", "/tutor", "/planner", "/flashcards", "/learn", "/languages", "/courses",
          "/courses?level=s&in=hi", "/resources", "/careers", "/scholarships", "/scholarships?level=ug&group=girls&income=4",
          "/scholarships/nmmss", "/literacy-tracker", "/portal", "/portal?show=open", "/doubts/ask", "/tutors", "/donate",
          "/join", "/join/DEMO42", "/circles", "/contact", "/about", "/impact", "/developers", "/offline", "/login", "/signup",
          "/signup?wants=teacher"]
SIGNED_IN = ["/dashboard", "/notifications", "/profile", "/circles/new", "/teach", "/class"]
OLD_PAGES = ["/courses", "/quizzes", "/scholarships", "/portal", "/resources", "/languages", "/literacy-tracker", "/contact", "/about"]


def make_admin(app, username):
    st = app.extensions["padhaidost_store"]
    u = sv.find_user(st, username)
    st.update("users", u["id"], is_admin=True, google_email="khurramrashid0786@gmail.com")


def make_teacher(app, username):
    st = app.extensions["padhaidost_store"]
    u = sv.find_user(st, username)
    st.update("users", u["id"], role="teacher", verified=True, verify_status="approved",
              verify={"school": "ZP School", "udise": "27251234567", "subjects": "Maths"})


@pytest.mark.parametrize("lang", ["en", "hi", "ur"])
def test_public_pages_render(client, lang):
    for path in PUBLIC:
        r = client.get(path + ("&" if "?" in path else "?") + "lang=" + lang)
        assert r.status_code == 200, (path, r.status_code)
        html = r.get_data(as_text=True)
        assert f'lang="{lang}"' in html, path
        assert "Ibtidaa Tech" in html, path
        if lang == "ur":
            assert 'dir="rtl"' in html, path
        assert not re.search(r"\b(nav|err|sch|tmode|dsub|subj|level)_[a-z_]+\b(?![\w-]*=)", re.sub(r"<[^>]+>", " ", html)), path


def test_old_learningversity_pages_still_open(client):
    assert client.get("/home").status_code == 301
    assert client.get("/exams").headers["Location"].endswith("/careers#exams")
    assert client.get("/data").status_code in (200, 301, 302)
    for path in OLD_PAGES:
        assert client.get(path).status_code == 200, path


def test_signed_in_pages_and_dashboard(client, login):
    login("asha")
    for lang in ("en", "hi", "ur"):
        for path in SIGNED_IN:
            r = client.get(f"{path}?lang={lang}")
            assert r.status_code == 200, (path, lang)
    assert "Asha" in client.get("/dashboard").get_data(as_text=True)


def test_login_required_pages_redirect(client):
    for path in SIGNED_IN + ["/admin"]:
        r = client.get(path)
        assert r.status_code == 302 and "/login" in r.headers["Location"], path


def test_admin_pages(app, client, login):
    login("boss")
    assert client.get("/admin").status_code == 403
    make_admin(app, "boss")
    for lang in ("en", "hi", "ur"):
        assert client.get(f"/admin?lang={lang}").status_code == 200


def test_signup_as_minor_hides_phone(app, client):
    token = csrf_of(client, "/signup")
    r = client.post("/signup", data={"csrf": token, "username": "kid7", "password": "secret1", "display_name": "Kid",
                                     "minor": "1", "wants": "learner"})
    assert r.status_code == 302
    u = sv.find_user(app.extensions["padhaidost_store"], "kid7")
    assert u["minor"]
    html = client.get("/profile").get_data(as_text=True)
    assert 'name="phone"' not in html and 'id="verify"' not in html


def test_csrf_is_required(client, login):
    login("asha")
    r = client.post("/doubts/ask", data={"title": "What is photosynthesis exactly?"})
    assert r.status_code == 400


def test_security_headers_and_static_bits(client):
    r = client.get("/")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "SAMEORIGIN"
    sw = client.get("/sw.js").get_data(as_text=True)
    assert "__ASSET__" not in sw and "__PAGES__" not in sw and '"/planner"' in sw
    m = client.get("/manifest.webmanifest").get_json()
    assert m["name"].startswith("PadhaiDost") and any(i["sizes"] == "512x512" for i in m["icons"])
    assert client.get("/favicon.ico").status_code == 200
    assert "Sitemap" in client.get("/robots.txt").get_data(as_text=True)
    assert "/scholarships/nmmss" in client.get("/sitemap.xml").get_data(as_text=True)
    assert client.get("/healthz").get_json()["ok"]


def test_language_cookie_sticks(client):
    client.get("/?lang=hi")
    assert 'lang="hi"' in client.get("/quizzes").get_data(as_text=True)


# ------------------------------------------------------------------ practice, daily, mock, certificate
def _answer_form(html, bank_by_id, right=True):
    ids = re.findall(r'name="ids" value="([^"]+)"', html)
    data = {"ids": ids}
    for i in ids:
        data[f"a_{i}"] = str(bank_by_id[i]["ans"] if right else (bank_by_id[i]["ans"] + 1) % 4)
    return ids, data


def test_practice_post_grades_with_explanations(app, client):
    from padhaidost import content
    by_id = {q["id"]: q for q in content.bank()}
    html = client.get("/practice?level=m&subject=maths&n=5").get_data(as_text=True)
    ids, data = _answer_form(html, by_id)
    data.update({"csrf": re.search(r'name="csrf" value="([^"]+)"', html).group(1), "seed": "ab12", "level": "m", "subject": "maths"})
    out = client.post("/practice", data=data).get_data(as_text=True)
    assert "5 / 5" in out and "100%" in out
    assert by_id[ids[0]]["exp"]["en"].split(".")[0][:30].replace("&", "&amp;") in out.replace("&#39;", "'")


def test_daily_challenge_post(client):
    from padhaidost import content
    by_id = {q["id"]: q for q in content.bank()}
    html = client.get("/daily?level=s").get_data(as_text=True)
    ids, data = _answer_form(html, by_id, right=False)
    assert len(ids) == quiz.DAILY_SIZE
    data.update({"csrf": re.search(r'name="csrf" value="([^"]+)"', html).group(1), "level": "s"})
    out = client.post("/daily", data=data).get_data(as_text=True)
    assert f"0 / {quiz.DAILY_SIZE}" in out and "data-result" in out


def test_mock_test_gives_verifiable_certificate(app, client, login):
    from padhaidost import content
    token = login("asha")
    by_id = {q["id"]: q for q in content.bank()}
    html = client.post("/mock/start", data={"csrf": token, "level": "m", "subject": ""}).get_data(as_text=True)
    assert "data-timer" in html
    tok = re.search(r'name="token" value="([^"]+)"', html).group(1)
    ids = re.findall(r'name="ids" value="([^"]+)"', html)
    assert len(ids) == quiz.MOCK_SIZE
    data = {"csrf": token, "token": tok, "seed": "c0ffee"}
    for i in ids:
        data[f"a_{i}"] = str(by_id[i]["ans"])
    out = client.post("/mock/submit", data=data).get_data(as_text=True)
    code = re.search(r"/cert/([A-Z0-9]+)\.pdf", out).group(1)
    pdf = client.get(f"/cert/{code}.pdf")
    assert pdf.status_code == 200 and pdf.data[:4] == b"%PDF"
    assert "Asha" in client.get(f"/verify/{code}").get_data(as_text=True)
    assert client.get(f"/api/verify/{code}").get_json()["valid"]
    assert "No certificate with this code" in client.get("/verify/NOPE1234").get_data(as_text=True)


def test_mock_token_tamper_is_rejected(client, login):
    token = login("asha")
    r = client.post("/mock/submit", data={"csrf": token, "token": "abc.def"})
    assert r.status_code == 400


def test_worksheet_pdf_in_three_languages(client):
    for lang in ("en", "hi", "ur"):
        r = client.get(f"/worksheet.pdf?level=s&subject=science&n=10&key=1&title=Test&lang={lang}")
        assert r.status_code == 200 and r.data[:4] == b"%PDF", lang


# ------------------------------------------------------------------ old JSON endpoints
def test_legacy_ask_and_get_questions(client):
    r = client.post("/ask-question", json={"question": "What is the speed of light in vacuum?"})
    assert r.status_code == 200 and r.get_json()["message"] == "Question submitted successfully!"
    rows = client.get("/get-questions").get_json()
    assert any(x["question"].startswith("What is the speed of light") for x in rows)
    assert {"id", "question", "reply"} <= set(rows[0])
    assert client.post("/ask-question", json={}).status_code == 400


def test_legacy_reply_needs_verified_teacher(app, client, login):
    r = client.post("/ask-question", json={"question": "Why is the sky blue during the day?"})
    qid = r.get_json()["id"]
    body = {"questionId": qid, "reply": "Blue light scatters more in air (Rayleigh scattering)."}
    assert client.post("/submit-reply", json=body).status_code == 400  # no session token: refused before anything else
    anon = csrf_of(client, "/contact")
    assert client.post("/submit-reply", json=body, headers={"X-CSRF": anon}).status_code == 401
    token = login("meera")
    assert client.post("/submit-reply", json=body, headers={"X-CSRF": token}).status_code == 403
    make_teacher(app, "meera")
    assert client.post("/submit-reply", json=body, headers={"X-CSRF": token}).status_code == 200
    row = next(x for x in client.get("/get-questions").get_json() if x["id"] == qid)
    assert "Rayleigh" in row["reply"]


# ------------------------------------------------------------------ doubts, tutors, donations through HTTP
def test_doubt_ask_and_teacher_answer(app, client, login):
    token = login("asha")
    r = client.post("/doubts/ask", data={"csrf": token, "title": "How do magnets attract iron?", "subject": "science", "level": "m"})
    assert r.status_code == 302
    did = r.headers["Location"].rsplit("/", 1)[-1]
    client.get("/logout")
    token = login("meera")
    make_teacher(app, "meera")
    r = client.post(f"/doubts/{did}/answer", data={"csrf": token, "body": "Iron's tiny magnetic regions line up with the magnet."})
    assert r.status_code == 302
    assert "magnetic regions" in client.get(f"/doubts/{did}").get_data(as_text=True)


def test_teacher_offers_slot_and_minor_books_with_guardian(app, client, login):
    token = login("meera")
    make_teacher(app, "meera")
    day = (quiz.today_ist() + timedelta(days=3)).isoformat()
    r = client.post("/tutors/slots", data={"csrf": token, "date": day, "time": "16:00", "minutes": "45", "mode": "video",
                                           "link": "https://meet.jit.si/padhai-1", "subject": "maths", "language": "Hindi"})
    assert r.status_code == 302
    st = app.extensions["padhaidost_store"]
    sid = next(s["id"] for s in st.all("slots") if s["teacher"] == "meera")
    client.get("/logout")
    token = login("kid", minor=True)
    r = client.post(f"/slots/{sid}/book", data={"csrf": token, "reason": "Fractions"})
    assert st.get("slots", sid)["status"] == "open"
    r = client.post(f"/slots/{sid}/book", data={"csrf": token, "reason": "Fractions", "guardian_ok": "1"})
    assert r.status_code == 302
    bid = r.headers["Location"].rsplit("/", 1)[-1]
    html = client.get(f"/bookings/{bid}").get_data(as_text=True)
    assert "meet.jit.si/padhai-1" in html
    client.post(f"/bookings/{bid}/action", data={"csrf": token, "do": "message", "text": "Call 9876543210"})
    assert not sv.booking_messages(st, bid)
    client.post(f"/bookings/{bid}/action", data={"csrf": token, "do": "message", "text": "Thank you, see you then."})
    assert len(sv.booking_messages(st, bid)) == 1


def test_donation_flow_over_http(app, client, login):
    st = app.extensions["padhaidost_store"]
    token = login("ravi", city="Panvel")
    r = client.post("/donate", data={"csrf": token, "kind": "laptop", "title": "Dell laptop with charger", "city": "Panvel"})
    assert r.status_code == 400
    r = client.post("/donate", data={"csrf": token, "kind": "laptop", "title": "Dell laptop with charger", "city": "Panvel",
                                     "wiped": "1", "charger": "1"})
    assert r.status_code == 302
    did = r.headers["Location"].rsplit("/", 1)[-1]
    code = st.get("donations", did)["code"]
    client.get("/logout")
    token = login("seva", city="Panvel")
    u = sv.find_user(st, "seva")
    st.update("users", u["id"], role="ngo", verified=True, verify_status="approved", verify={"org_name": "Seva Trust"})
    assert client.post(f"/donate/{did}/action", data={"csrf": token, "do": "accept"}).status_code == 302
    assert st.get("donations", did)["status"] == "accepted"
    client.get("/logout")
    login("ravi")
    assert code in client.get(f"/donate/{did}").get_data(as_text=True)
    client.get("/logout")
    token = login("seva")
    client.post(f"/donate/{did}/action", data={"csrf": token, "do": "received", "code": code})
    assert st.get("donations", did)["status"] == "received"


def test_class_quiz_join_and_results(app, client, login):
    token = login("meera")
    make_teacher(app, "meera")
    r = client.post("/class", data={"csrf": token, "title": "Class 6 science", "level": "m", "subject": "science", "count": "4",
                                    "minutes": "0", "show_answers": "1"})
    assert r.status_code == 302
    st = app.extensions["padhaidost_store"]
    cq = next(q for q in st.all("quizzes") if q["teacher"] == "meera")
    client.get("/logout")
    html = client.get(f"/join/{cq['code']}").get_data(as_text=True)
    csrf = re.search(r'name="csrf" value="([^"]+)"', html).group(1)
    rows = sv.quiz_questions(st, cq)
    data = {"csrf": csrf, "name": "Rani"}
    data.update({f"a_{q['id']}": str(q["ans"]) for q in rows})
    out = client.post(f"/join/{cq['code']}", data=data).get_data(as_text=True)
    assert "4 / 4" in out
    assert client.post(f"/join/{cq['code']}", data=data).status_code == 400
    login("meera")
    page = client.get(f"/class/{cq['id']}").get_data(as_text=True)
    assert "Rani" in page
    csv = client.get(f"/class/{cq['id']}.csv")
    assert csv.status_code == 200 and b"Rani" in csv.data


def test_sample_join_code_works(client):
    html = client.get("/join?code=demo42", follow_redirects=True).get_data(as_text=True)
    assert "data-quiz-form" in html


def test_teacher_certificate_pdf(app, client, login):
    login("meera")
    make_teacher(app, "meera")
    r = client.get("/teach/certificate.pdf")
    assert r.status_code == 200 and r.data[:4] == b"%PDF"


def test_profile_verification_request_reaches_admin(app, client, login):
    login("boss")
    make_admin(app, "boss")
    client.get("/logout")
    token = login("meera")
    r = client.post("/profile", data={"csrf": token, "do": "teacher", "school": "ZP School Panvel", "udise": "27251234567",
                                      "subjects": "Maths, Science", "phone": "9876543210"})
    assert r.status_code == 302
    client.get("/logout")
    token = login("boss")
    assert "ZP School Panvel" in client.get("/admin").get_data(as_text=True)
    client.post("/admin/action", data={"csrf": token, "do": "verify_yes", "username": "meera"})
    assert sv.is_teacher(sv.find_user(app.extensions["padhaidost_store"], "meera"))


def test_records_sync_round_trip(client, login):
    token = login("asha")
    r = client.post("/me/records", json={"records": {"tasks": [{"title": "Revise"}]}}, headers={"X-CSRF": token})
    assert r.status_code == 200
    assert client.get("/me/records").get_json()["records"]["tasks"][0]["title"] == "Revise"
    client.post("/me/records/delete", headers={"X-CSRF": token})
    assert client.get("/me/records").get_json()["records"] is None


def test_contact_saves_feedback(app, client):
    token = csrf_of(client, "/contact")
    r = client.post("/contact", data={"csrf": token, "name": "Parent", "message": "Please add more Class 3 questions."})
    assert r.status_code == 302
    assert app.extensions["padhaidost_store"].all("feedback")
