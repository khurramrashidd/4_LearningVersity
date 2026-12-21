"""Free AI for two things, inside strict limits.

1. The tutor explains a topic step by step, or gives a hint without the final
   answer (homework stays the learner's own work). It never answers in a way that
   helps cheat in an exam that is going on, and a message that mentions self-harm
   gets the Tele-MANAS helpline instead of an AI reply.
2. Practice questions on any topic: the AI must return a JSON list of
   multiple-choice questions; anything malformed is dropped (quiz.parse_ai_questions)
   and the page marks them as AI-made, to be checked with a teacher.

When every AI service is busy, both fall back to the built-in question bank."""

from __future__ import annotations

import re

from . import llm
from .quiz import CRISIS, parse_ai_questions

LANG_NAME = {"en": "English", "hi": "Hindi (Devanagari script)", "ur": "Urdu (Urdu script)"}
LEVEL_NAME = {"p": "Class 1-5", "m": "Class 6-8", "s": "Class 9-10", "h": "Class 11-12 or entrance exams", "g": "a general learner"}
MODES = ("explain", "hint", "check")
MAX_TEXT = 900

TUTOR = (
    "You are PadhaiDost, a kind, patient tutor for {level} students in India, following the NCERT style. Write in {lang}. "
    "{task} Use short sentences and simple words, and an everyday Indian example where it helps. At most 180 words. "
    "Plain text only: no markdown, no tables, no LaTeX; write maths like 2x + 3 = 7. "
    "If the question is not about studies, gently bring it back to learning. Never write anything unsafe or unkind."
)
TASKS = {
    "explain": "Explain the topic or question step by step, then end with one quick question the student can try.",
    "hint": "Do NOT give the final answer. Give one or two hints and the first step only, so the student solves it.",
    "check": "The student shares their answer or working. Say kindly whether it is right; if not, point to the step "
             "that went wrong and how to fix it, without writing the full solution.",
}
PRACTICE = (
    "Write {n} multiple-choice practice questions for {level} students in India on the topic given, in {lang}. "
    "Each must have exactly 4 different options and one correct answer. Reply with ONLY a JSON list like "
    '[{{"q": "...", "options": ["...", "...", "...", "..."], "answer": 0, "explanation": "..."}}] '
    "where answer is the index (0-3) of the correct option. No text before or after the JSON."
)


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()[:MAX_TEXT]


def tutor(question: str, mode: str = "explain", level: str = "m", lang: str = "en", allow_cloud=None) -> dict:
    """{"text", "provider", "crisis"}; provider 'rules' means no AI text."""
    question = clean(question)
    if not question:
        return {"text": "", "provider": "rules", "crisis": False}
    if CRISIS.search(question):
        return {"text": "", "provider": "rules", "crisis": True}
    system = TUTOR.format(level=LEVEL_NAME.get(level, "Class 6-8"), lang=LANG_NAME.get(lang, "English"),
                          task=TASKS.get(mode, TASKS["explain"]))
    res = llm.complete(system, question, accept=lambda r: 20 < len(r) < 2500, max_tokens=420, allow_cloud=allow_cloud)
    if not res or res.provider == "rules" or not res.text:
        return {"text": "", "provider": "rules", "crisis": False}
    return {"text": res.text.strip(), "provider": res.provider, "crisis": False}


def practice(topic: str, level: str = "m", lang: str = "en", n: int = 5, allow_cloud=None) -> dict:
    """{"questions": [...], "provider"}; an empty list means use the built-in bank."""
    topic = clean(topic)[:120]
    if len(topic) < 3 or CRISIS.search(topic):
        return {"questions": [], "provider": "rules"}
    n = max(3, min(10, int(n)))
    system = PRACTICE.format(n=n, level=LEVEL_NAME.get(level, "Class 6-8"), lang=LANG_NAME.get(lang, "English"))
    res = llm.complete(system, f"Topic: {topic}", accept=lambda r: len(parse_ai_questions(r)) >= 2, max_tokens=1400,
                       allow_cloud=allow_cloud)
    if not res or res.provider == "rules" or not res.text:
        return {"questions": [], "provider": "rules"}
    return {"questions": parse_ai_questions(res.text, n), "provider": res.provider}
