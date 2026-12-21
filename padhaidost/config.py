"""Settings, all from environment variables (Render: Environment tab). Every
variable is optional: with none set, PadhaiDost runs on SQLite with sample content
and the AI starts with a free no-key service.

Firestore (permanent data) turns on when FIREBASE_SERVICE_ACCOUNT is set. All
six Ibtidaa Tech SDG apps share one Firebase project ("sdg"); PadhaiDost keeps
its data under apps/padhaidost/... so the apps never mix."""

from __future__ import annotations

import base64
import json
import os

from . import ROOT


def get_secret(name: str, default: str = "") -> str:
    return os.environ.get(name, "").strip() or default


def _int(name: str, default: int) -> int:
    try:
        return int(get_secret(name, str(default)))
    except ValueError:
        return default


def _flag(name: str) -> bool:
    return get_secret(name, "").lower() in ("1", "true", "yes", "on")


def ai_offline() -> bool:
    """PADHAIDOST_AI_OFFLINE=1 skips every AI service (built-in rules answer). The tests set it."""
    return _flag("PADHAIDOST_AI_OFFLINE")


# ------------------------------------------------------------------ AI keys (all optional)
def pollinations_key() -> str:
    return get_secret("POLLINATIONS_API_KEY")


def cloudflare() -> tuple[str, str]:
    return get_secret("CLOUDFLARE_ACCOUNT_ID"), get_secret("CLOUDFLARE_API_TOKEN")


def groq_key() -> str:
    return get_secret("GROQ_API_KEY")


def gemini_key() -> str:
    return get_secret("GEMINI_API_KEY")


GEMINI_MODEL = lambda: get_secret("GEMINI_MODEL", "gemini-3.6-flash")  # noqa: E731
GROQ_MODEL = lambda: get_secret("GROQ_MODEL", "openai/gpt-oss-20b")  # noqa: E731
CF_TEXT_MODEL = lambda: get_secret("CLOUDFLARE_TEXT_MODEL", "@cf/meta/llama-3.1-8b-instruct-fp8")  # noqa: E731
POLLINATIONS_MODEL = lambda: get_secret("POLLINATIONS_TEXT_MODEL", "openai")  # noqa: E731
POLLINATIONS_GAP_KEYLESS = 15.5
POLLINATIONS_GAP_KEY = 1.0
POLLINATIONS_MAX_WAIT = _int("PADHAIDOST_POLLINATIONS_MAX_WAIT", 40)

# ------------------------------------------------------------------ limits
AI_PER_HOUR = _int("PADHAIDOST_AI_PER_HOUR", 30)
PDF_PER_HOUR = _int("PADHAIDOST_PDF_PER_HOUR", 20)
FEEDBACK_PER_HOUR = _int("PADHAIDOST_REPORTS_PER_HOUR", 20)
LOGIN_PER_HOUR = _int("PADHAIDOST_LOGIN_ATTEMPTS_PER_HOUR", 20)
POSTS_PER_HOUR = _int("PADHAIDOST_POSTS_PER_HOUR", 40)  # posts, questions, messages and bookings per visitor
CHECK_PER_HOUR = _int("PADHAIDOST_CHECKS_PER_HOUR", 240)  # quiz answers checked per visitor
DATA_PER_HOUR = _int("PADHAIDOST_DATA_PER_HOUR", 60)  # education data lookups per visitor
SYNC_PER_HOUR = _int("PADHAIDOST_SYNC_PER_HOUR", 120)  # study-record syncs per visitor
CLOUD_TEXT_PER_DAY = _int("PADHAIDOST_CLOUD_TEXT_PER_DAY", 500)
RECORDS_MAX_KB = 96  # synced study records (planner, flashcards, scores) per account

# ------------------------------------------------------------------ storage
DB_PATH = get_secret("PADHAIDOST_DB", str(ROOT / "instance" / "padhaidost.db"))
FIRESTORE_APP = get_secret("PADHAIDOST_FIRESTORE_APP", "padhaidost")  # folder name inside apps/


def firebase_service_account() -> dict | None:
    """FIREBASE_SERVICE_ACCOUNT holds the service-account JSON, either as plain JSON or base64."""
    raw = get_secret("FIREBASE_SERVICE_ACCOUNT")
    if not raw:
        return None
    try:
        if not raw.lstrip().startswith("{"):
            raw = base64.b64decode(raw).decode("utf-8")
        data = json.loads(raw)
        return data if data.get("type") == "service_account" else None
    except (ValueError, UnicodeDecodeError):
        return None


def firebase_web_config() -> dict | None:
    """FIREBASE_WEB_CONFIG is the web app config (apiKey, authDomain, projectId...). Public by design."""
    raw = get_secret("FIREBASE_WEB_CONFIG")
    if not raw:
        return None
    try:
        if not raw.lstrip().startswith("{"):
            raw = base64.b64decode(raw).decode("utf-8")
        data = json.loads(raw)
        return data if data.get("apiKey") and data.get("projectId") else None
    except (ValueError, UnicodeDecodeError):
        return None


def admin_emails() -> set[str]:
    """Google accounts (verified by Firebase) that become admins. Default: the Firebase project owner."""
    raw = get_secret("PADHAIDOST_ADMIN_EMAILS", "khurramrashid0786@gmail.com")
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


# ------------------------------------------------------------------ email alerts (off until set)
def smtp() -> dict | None:
    user, password = get_secret("PADHAIDOST_SMTP_USER"), get_secret("PADHAIDOST_SMTP_PASSWORD")
    if not (user and password):
        return None
    return {"host": get_secret("PADHAIDOST_SMTP_HOST", "smtp.gmail.com"), "port": _int("PADHAIDOST_SMTP_PORT", 465),
            "user": user, "password": password, "sender": get_secret("PADHAIDOST_SMTP_FROM", user)}


def secret_key_env() -> str:
    return get_secret("SECRET_KEY")


SAMPLE_DATA = not _flag("PADHAIDOST_NO_SAMPLES")
