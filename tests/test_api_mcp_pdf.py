"""JSON API, World Bank parsing, the AI tutor guard rails, the MCP server and the PDFs."""

import asyncio
import json

import httpx
import pytest

from padhaidost import ai, content, edudata, pdf, quiz


def call_tools(store, calls):
    from mcp import Client

    from padhaidost.mcp_server import build_server

    async def go():
        async with Client(build_server(store, log_level="ERROR")) as c:
            names = [t.name for t in (await c.list_tools()).tools]
            out = {}
            for key, name, args in calls:
                r = await c.call_tool(name, args)
                text = "".join(getattr(x, "text", "") for x in r.content)
                out[key] = (r.is_error, r.structured_content or (json.loads(text) if not r.is_error else text))
            return names, out

    return asyncio.run(go())


WB_PAYLOAD = [{"page": 1}, [
    {"countryiso3code": "IND", "date": "2022", "value": 76.32},
    {"countryiso3code": "IND", "date": "2018", "value": 74.37},
    {"countryiso3code": "WLD", "date": "2022", "value": 87.0},
    {"countryiso3code": "WLD", "date": "2021", "value": None},
]]


@pytest.fixture()
def fake_wb(monkeypatch):
    edudata._cache.clear()
    real = edudata.series

    def fake(indicator, codes, transport=None):
        return real(indicator, codes, transport=httpx.MockTransport(lambda req: httpx.Response(200, json=WB_PAYLOAD)))

    monkeypatch.setattr(edudata, "series", fake)
    yield
    edudata._cache.clear()


# ------------------------------------------------------------------ API
def test_api_health_and_questions(client):
    h = client.get("/api/health").get_json()
    assert h["ok"] and h["app"] == "PadhaiDost" and h["questions"] >= 300
    r = client.get("/api/questions?level=h&subject=chemistry&n=5&lang=ur")
    rows = r.get_json()["questions"]
    assert len(rows) == 5 and all(q["subject"] == "chemistry" for q in rows)
    assert "ans" not in rows[0] and "exp" not in rows[0]
    assert r.headers["Access-Control-Allow-Origin"] == "*"


def test_api_check_uses_original_index(client):
    q = content.bank()[10]
    shown = client.get(f"/api/questions?level={q['level']}&n=30").get_json()["questions"]
    assert shown
    res = client.post("/api/check", json={"answers": {q["id"]: q["ans"]}, "lang": "hi"}).get_json()
    assert res["score"] == 1 and res["results"][0]["explanation"] == q["exp"]["hi"]
    one = client.post("/api/check", json={"id": q["id"], "i": (q["ans"] + 1) % 4}).get_json()
    assert one["score"] == 0 and one["results"][0]["answer"] == q["ans"]
    assert client.post("/api/check", json={"answers": {"nope": 1}}).status_code == 400


def test_api_daily_scholarships_courses_exams(client):
    d = client.get("/api/daily?level=g").get_json()
    assert len(d["questions"]) == quiz.DAILY_SIZE and d["date"]
    s = client.get("/api/scholarships?level=abroad").get_json()
    assert s["checked"] and any(x["slug"] == "chevening" for x in s["items"])
    assert client.get("/api/scholarships/nmmss").get_json()["slug"] == "nmmss"
    assert client.get("/api/scholarships/nope").status_code == 404
    assert any(c["slug"] == "swayam" for c in client.get("/api/courses?level=ug").get_json()["items"])
    assert any(e["slug"] == "jee-main" for e in client.get("/api/exams").get_json()["items"])
    assert client.get("/api/careers").get_json()["items"]
    assert client.get("/api/states").get_json()["india"]["2011"] == 73.0
    decks = client.get("/api/decks?lang=hi").get_json()
    assert any(d["id"] == "capitals" for d in decks)


def test_world_bank_parsing_and_api(client, fake_wb):
    rows = edudata.series("adult", ["IND", "WLD", "XXX"])
    ind = next(r for r in rows if r["code"] == "IND")
    assert ind["points"] == [(2018, 74.4), (2022, 76.3)] and ind["latest"] == (2022, 76.3)
    assert next(r for r in rows if r["code"] == "WLD")["points"] == [(2022, 87.0)]
    assert all(r["code"] != "XXX" for r in rows)
    j = client.get("/api/data/adult?countries=IND,WLD").get_json()
    assert j["source"].startswith("World Bank") and len(j["series"]) == 2
    assert client.get("/api/data/nope").status_code == 502


def test_world_bank_down_is_reported(monkeypatch):
    edudata._cache.clear()
    with pytest.raises(edudata.DataError):
        edudata.series("adult", ["IND"], transport=httpx.MockTransport(lambda req: httpx.Response(503)))


def test_api_tutor_offline_and_crisis(client):
    r = client.post("/api/tutor", json={"question": "Why do we see lightning before thunder?", "mode": "explain"}).get_json()
    assert r["provider"] == "rules" and r["crisis"] is False
    c = client.post("/api/tutor", json={"question": "Exams are too much, I want to die"}).get_json()
    assert c["crisis"] is True


def test_api_practice_ai_falls_back_to_bank(client):
    r = client.post("/api/practice/ai", json={"topic": "fractions", "level": "m"}).get_json()
    assert r["questions"] == [] and len(r["fallback"]) == 5


def test_ai_rate_limit(client):
    for _ in range(5):
        client.post("/api/tutor", json={"question": "What is gravity and why do things fall?"})
    assert client.post("/api/tutor", json={"question": "What is gravity?"}).status_code == 429


# ------------------------------------------------------------------ AI with a scripted provider
def test_tutor_uses_ai_and_keeps_hint_mode(scripted_ai):
    scripted_ai["reply"] = "Think about how fast light travels compared with sound. Which reaches you first?"
    r = ai.tutor("Why lightning before thunder?", "hint", "m", "en", allow_cloud=lambda: True)
    assert r["provider"] == "pollinations" and "light" in r["text"]
    assert "hint" in scripted_ai["calls"][0]["system"].lower()


def test_ai_practice_parses_questions(scripted_ai):
    scripted_ai["reply"] = json.dumps([{"q": "1/2 + 1/4 = ?", "options": ["3/4", "2/6", "1/6", "2/4"], "answer": 0, "explanation": "LCM 4."},
                                       {"q": "3/5 of 10 = ?", "options": ["5", "6", "3", "10"], "answer": "B"}])
    r = ai.practice("fractions", "m", "en", 5, allow_cloud=lambda: True)
    assert [q["answer"] for q in r["questions"]] == [0, 1]


# ------------------------------------------------------------------ MCP
def test_mcp_tools(store, fake_wb):
    from padhaidost import samples
    from padhaidost import services as sv

    samples.seed(store)
    u = sv.signup(store, "asha", "secret1", display_name="Asha")
    cert = sv.issue_certificate(store, u, {"score": 18, "total": 20, "percent": 90}, "s", "science")
    q = content.bank()[0]
    names, out = call_tools(store, [
        ("practice", "practice_questions", {"level": "p", "subject": "maths", "n": 3, "lang": "hi"}),
        ("check", "check_answers", {"answers": {q["id"]: q["ans"]}}),
        ("daily", "daily_challenge", {"level": "s"}),
        ("sch", "find_scholarships", {"level": "ug", "group": "girls"}),
        ("courses", "free_courses", {"level": "p"}),
        ("exams", "exam_calendar", {}),
        ("careers", "career_paths", {}),
        ("wb", "literacy_data", {"indicator": "adult", "countries": ["IND"]}),
        ("states", "state_literacy", {}),
        ("cert", "verify_certificate", {"code": cert["code"]}),
        ("nocert", "verify_certificate", {"code": "ZZZZZZZZ"}),
        ("impact", "impact_stats", {}),
    ])
    assert len(names) == 11
    assert not out["practice"][0] and len(out["practice"][1]["questions"]) == 3
    assert out["check"][1]["score"] == 1
    assert any("pragati" in s["slug"] for s in out["sch"][1]["items"])
    assert out["wb"][1]["series"][0]["latest"]
    assert out["cert"][1]["valid"] and out["cert"][1]["name"] == "Asha"
    assert out["nocert"][1]["valid"] is False
    assert out["impact"][1]["learners"] >= 1


# ------------------------------------------------------------------ PDFs
@pytest.mark.parametrize("lang", ["en", "hi", "ur"])
def test_certificates_and_worksheet_pdfs(lang):
    cert = {"code": "AB12CD34", "name": "आशा خان Asha", "score": 18, "total": 20, "percent": 90, "level": "s", "subject": "science",
            "created": "2026-12-21T10:00:00+05:30"}
    data = pdf.certificate(cert, lang)
    assert data[:4] == b"%PDF" and len(data) > 4000
    t = pdf.tutor_certificate({"display_name": "Meera", "username": "meera"}, 6.5, 9, lang)
    assert t[:4] == b"%PDF"
    qs = quiz.pick(content.bank(), 8, "ws", "m")
    w = pdf.worksheet(qs, "Class 7 test", lang, "seed", key=True)
    assert w[:4] == b"%PDF" and len(w) > len(pdf.worksheet(qs[:2], "x", lang, "seed", key=False))
