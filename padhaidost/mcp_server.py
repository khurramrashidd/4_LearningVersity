"""PadhaiDost MCP server (official MCP Python SDK). Read-only learning tools on the
same data the website uses: the question bank, the daily challenge, answer checking,
scholarships, free courses, exams, career paths, education data and certificate checks.

    python mcp_server.py               # stdio
    python mcp_server.py --http        # Streamable HTTP on http://127.0.0.1:8000/mcp
"""

from __future__ import annotations

import argparse
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from . import APP_NAME, APP_URL, APP_VERSION, REPO_URL, config, content, edudata, quiz, samples
from . import services as sv
from .quiz import today_ist, tr
from .store import SQLiteBackend, Store, firestore_from_service_account

READ = ToolAnnotations(readOnlyHint=True, openWorldHint=False, idempotentHint=True)
OPEN = ToolAnnotations(readOnlyHint=True, openWorldHint=True, idempotentHint=True)
Lang = Literal["en", "hi", "ur"]
Level = Literal["p", "m", "s", "h", "g"]
Subject = Literal["maths", "evs", "english", "science", "social", "physics", "chemistry", "biology", "gk", "digital", "money"]
SchLevel = Literal["school", "ug", "pg", "phd", "abroad"]
Group = Literal["all", "girls", "sc", "obc", "disability", "orphan", "ner"]
Indicator = Literal["adult", "adult_f", "adult_m", "youth", "primary", "secondary"]
INSTRUCTIONS = (
    "PadhaiDost is a free learning helper for students in India (SDG 4). Levels: p = Class 1-5, m = Class 6-8, "
    "s = Class 9-10, h = Class 11-12 and entrance exams, g = general knowledge. Use practice_questions to get questions "
    "(options are shuffled; each option carries its original index i) and check_answers to grade them with explanations. "
    "Use find_scholarships for government and private scholarships with eligibility and official links, free_courses for "
    "free learning platforms, exam_calendar and career_paths for what to study next, and literacy_data / state_literacy "
    "for education statistics. Do not invent scholarship amounts or exam dates: quote these tools and point to the official site."
)


def _store() -> Store:
    info = config.firebase_service_account()
    st = Store(firestore_from_service_account(info, config.FIRESTORE_APP)) if info else Store(SQLiteBackend(config.DB_PATH))
    if config.SAMPLE_DATA:
        samples.seed(st)
    return st


def build_server(store: Store | None = None, log_level: str = "INFO") -> MCPServer:
    st = store or _store()
    content.load()
    server = MCPServer(APP_NAME, title="PadhaiDost: free learning for every student", instructions=INSTRUCTIONS,
                       website_url=REPO_URL, version=APP_VERSION, log_level=log_level)

    @server.tool(annotations=READ)
    def practice_questions(level: Level | None = None, subject: Subject | None = None,
                           n: Annotated[int, Field(ge=1, le=30)] = 10, seed: Annotated[str, Field(max_length=12)] = "mcp",
                           lang: Lang = "en") -> dict:
        """Multiple-choice practice questions from the checked bank (300+ questions in EN/HI/UR)."""
        bank, _ = sv.full_bank(st)
        picked = quiz.pick(bank, n, seed or "mcp", level or "", subject or "")
        if not picked:
            raise ToolError("No questions for that level and subject. Levels and subjects: " + str(quiz.SUBJECTS))
        return {"seed": seed, "questions": [quiz.present(q, lang, seed or "mcp") for q in picked],
                "how_to_check": "call check_answers with {question id: chosen option i}"}

    @server.tool(annotations=READ)
    def check_answers(answers: Annotated[dict[str, int], Field(description="question id -> chosen option index i")],
                      lang: Lang = "en") -> dict:
        """Grade answers and return the right answer and a short explanation for each."""
        _, by_id = sv.full_bank(st)
        ids = [i for i in answers if i in by_id][:30]
        if not ids:
            raise ToolError("No known question ids. Get questions with practice_questions first.")
        return quiz.grade(answers, by_id, lang, ids)

    @server.tool(annotations=READ)
    def daily_challenge(level: Level | None = None, lang: Lang = "en") -> dict:
        """Today's five-question challenge (the same for everyone who picks the same level)."""
        day = today_ist()
        seed = f"d{day.strftime('%Y%m%d')}"
        return {"date": day.isoformat(), "questions": [quiz.present(content.BY_ID[i], lang, seed)
                                                       for i in quiz.daily_ids(content.QUESTIONS, day, level or "")]}

    @server.tool(annotations=READ)
    def find_scholarships(level: SchLevel | None = None, group: Group | None = None,
                          income_lakh: Annotated[float | None, Field(ge=0, le=100)] = None, lang: Lang = "en") -> dict:
        """Scholarships that may fit: NSP schemes, AICTE, INSPIRE, private and abroad (checked December 2026)."""
        rows = content.find_scholarships(level or "", group or "", income_lakh)
        return {"checked": content.CHECKED, "count": len(rows), "items": [
            {"slug": s["slug"], "name": tr(s["name"], lang), "amount": tr(s["amount"], lang), "who": tr(s["who"], lang),
             "when": tr(s["window"], lang), "status": tr(s["status"], lang), "income_limit_lakh": s.get("income"),
             "apply": s["apply"], "page": f"{APP_URL}/scholarships/{s['slug']}"} for s in rows],
            "state_portals": [{"state": n, "url": u} for n, u in content.STATE_PORTALS]}

    @server.tool(annotations=READ)
    def free_courses(level: Literal["p", "m", "s", "h", "ug", "pg"] | None = None, language: Lang | None = None,
                     lang: Lang = "en") -> dict:
        """Free learning platforms (SWAYAM, NPTEL, DIKSHA, NCERT, NIOS, NDLI, Khan Academy and more)."""
        rows = content.find_courses(level or "", language or "")
        return {"items": [{"slug": c["slug"], "name": c["name"], "url": c["url"], "about": tr(c["about"], lang), "languages": c["langs"]}
                          for c in rows]}

    @server.tool(annotations=READ)
    def exam_calendar(lang: Lang = "en") -> dict:
        """Entrance exams after Class 10 and 12 with usual months, announced dates and official sites."""
        return {"note": tr(content.EXAM_NOTE, lang), "items": [
            {"name": tr(e["name"], lang), "for": tr(e["for"], lang), "when": tr(e["when"], lang), "official": e["url"]}
            for e in content.EXAMS]}

    @server.tool(annotations=READ)
    def career_paths(lang: Lang = "en") -> dict:
        """Streams and routes after Class 10 and 12 (science, commerce, arts, ITI/diploma, NIOS) with linked exams."""
        return {"items": [{"slug": c["slug"], "name": tr(c["name"], lang), "about": tr(c["about"], lang), "next": c["next"],
                           "exams": c["exams"]} for c in content.CAREERS]}

    @server.tool(annotations=OPEN)
    def literacy_data(indicator: Indicator = "adult",
                      countries: Annotated[list[str], Field(max_length=6)] = ["IND", "WLD"]) -> dict:  # noqa: B006
        """World Bank education indicators (literacy, youth literacy, primary completion, secondary enrolment)."""
        try:
            return {"indicator": indicator, "series": edudata.series(indicator, [c.upper() for c in countries]),
                    "source": "World Bank Open Data"}
        except edudata.DataError as exc:
            raise ToolError("World Bank data is not reachable right now.") from exc

    @server.tool(annotations=READ)
    def state_literacy() -> dict:
        """Literacy rate of every Indian state and UT, Census 2001 and 2011."""
        return edudata.states()

    @server.tool(annotations=READ)
    def verify_certificate(code: Annotated[str, Field(min_length=4, max_length=12)]) -> dict:
        """Check a PadhaiDost mock-test certificate code."""
        c = sv.cert_by_code(st, code)
        if not c:
            return {"valid": False}
        return {"valid": True, "name": c["name"], "score": f"{c['score']}/{c['total']}", "percent": c["percent"],
                "level": c["level"], "subject": c["subject"], "issued": c["created"][:10]}

    @server.tool(annotations=READ)
    def impact_stats() -> dict:
        """Learners, questions practised, doubts answered, tutor hours, books and devices given (samples excluded)."""
        return sv.global_impact(st)

    return server


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="PadhaiDost MCP server (learning tools).")
    parser.add_argument("--http", action="store_true", help="serve Streamable HTTP instead of stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    server = build_server()
    if args.http:
        print(f"PadhaiDost MCP server on http://{args.host}:{args.port}/mcp  (Ctrl+C to stop)", flush=True)
        server.run("streamable-http", host=args.host, port=args.port)
    else:
        server.run("stdio")


if __name__ == "__main__":
    main()
