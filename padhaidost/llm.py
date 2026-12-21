"""Text AI for the PadhaiDost helpers (post writer, safety explainer, leftover recipes).

Order: Pollinations (free, no key) -> Cloudflare Workers AI -> Groq ->
Gemini -> built-in rules. Services without a key are skipped; any failure
moves on to the next one, and the caller's built-in rules always answer.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import quote

import httpx

from . import config
from .net import POLLINATIONS_GATE, ServiceError, Skip, client, error_text, pollinations_gap

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
GROQ_BASE = "https://api.groq.com/openai/v1"
CF_BASE = "https://api.cloudflare.com/client/v4/accounts"
POLLINATIONS_TEXT = "https://text.pollinations.ai/"
POLLINATIONS_OPENAI = "https://text.pollinations.ai/openai"  # keyless, OpenAI-style POST
POLLINATIONS_CHAT = "https://gen.pollinations.ai/v1/chat/completions"  # with a key
GET_PROMPT_LIMIT = 3500  # characters that fit safely in a keyless GET URL

PROVIDER_LABELS = {
    "pollinations": "Pollinations (free)",
    "cloudflare": "Cloudflare Workers AI",
    "groq": "Groq",
    "gemini": "Gemini",
    "rules": "Built-in rules (no AI)",
}
ORDER = ["pollinations", "cloudflare", "groq", "gemini"]


@dataclass
class TextResult:
    text: str
    provider: str
    notes: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ providers
def pollinations_chat(system: str, user: str, max_tokens: int, transport=None) -> str:
    key = config.pollinations_key()
    POLLINATIONS_GATE.wait(pollinations_gap(), config.POLLINATIONS_MAX_WAIT)
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    with client(transport) as c:
        if key:
            r = c.post(POLLINATIONS_CHAT, headers={"Authorization": f"Bearer {key}"},
                       json={"model": config.POLLINATIONS_MODEL(), "messages": messages, "max_tokens": max_tokens})
            _raise(r, "Pollinations")
            return r.json()["choices"][0]["message"]["content"] or ""
        # Keyless: OpenAI-style POST first (room for long article text) ...
        r = c.post(POLLINATIONS_OPENAI, json={"model": config.POLLINATIONS_MODEL(), "messages": messages,
                                              "max_tokens": max_tokens, "private": True})
        if r.status_code == 429:
            POLLINATIONS_GATE.penalise(30)
            _raise(r, "Pollinations")
        if r.status_code < 400:
            try:
                return r.json()["choices"][0]["message"]["content"] or ""
            except (ValueError, KeyError, IndexError, TypeError):
                if r.text and not r.text.lstrip().startswith("{"):
                    return r.text
        # ... then the plain GET endpoint, with the source text shortened to fit a URL.
        POLLINATIONS_GATE.wait(pollinations_gap(), config.POLLINATIONS_MAX_WAIT)
        room = max(400, GET_PROMPT_LIMIT - len(system) - 10)
        prompt = f"{system}\n\n{user[:room]}"
        r = c.get(POLLINATIONS_TEXT + quote(prompt, safe=""), params={"private": "true"})
        if r.status_code == 429:
            POLLINATIONS_GATE.penalise(30)
        _raise(r, "Pollinations")
        return r.text


_AD = re.compile(r"(?:\n\s*-{3,}\s*\n+\s*(?:\*\*)?\s*(?:🌸|Sponsor|Ad\b|Powered by Pollinations)|\n?\s*🌸\s*Ad\s*🌸).*$",
                 re.DOTALL | re.IGNORECASE)


def strip_ads(text: str) -> str:
    """The anonymous Pollinations tier can append a sponsor note; drop it."""
    cut = _AD.sub("", text or "")
    return cut.strip() if len(cut.strip()) > 20 else (text or "").strip()


def cloudflare_chat(system: str, user: str, max_tokens: int, transport=None) -> str:
    account, token = config.cloudflare()
    if not (account and token):
        raise Skip("no Cloudflare key")
    with client(transport) as c:
        r = c.post(
            f"{CF_BASE}/{account}/ai/run/{config.CF_TEXT_MODEL()}",
            headers={"Authorization": f"Bearer {token}"},
            json={"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                  "max_tokens": max_tokens},
        )
        _raise(r, "Cloudflare")
        result = r.json().get("result", {})
        text = result.get("response")
        if isinstance(text, dict):  # some models return parsed JSON
            import json

            text = json.dumps(text)
        return text or ""


def groq_chat(system: str, user: str, max_tokens: int, transport=None) -> str:
    key = config.groq_key()
    if not key:
        raise Skip("no Groq key")
    model = config.GROQ_MODEL()
    body = {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0.4, "max_completion_tokens": max_tokens}
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"
    with client(transport) as c:
        r = c.post(f"{GROQ_BASE}/chat/completions", headers={"Authorization": f"Bearer {key}"}, json=body)
        _raise(r, "Groq")
        return r.json()["choices"][0]["message"].get("content") or ""


_gemini_model: dict[str, str] = {}


def gemini_chat(system: str, user: str, max_tokens: int, transport=None) -> str:
    key = config.gemini_key()
    if not key:
        raise Skip("no Gemini key")
    model = _gemini_model.get("id", config.GEMINI_MODEL())
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": max(2048, max_tokens)},
    }
    with client(transport) as c:
        r = c.post(f"{GEMINI_BASE}/models/{model}:generateContent", headers={"x-goog-api-key": key}, json=body)
        if r.status_code == 404:
            replacement = _pick_gemini(c, key)
            if replacement and replacement != model:
                _gemini_model["id"] = replacement
                r = c.post(f"{GEMINI_BASE}/models/{replacement}:generateContent",
                           headers={"x-goog-api-key": key}, json=body)
        _raise(r, "Gemini")
        parts = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def _pick_gemini(c: httpx.Client, key: str) -> str | None:
    r = c.get(f"{GEMINI_BASE}/models", params={"pageSize": 200}, headers={"x-goog-api-key": key})
    if r.status_code >= 400:
        return None
    bad = ("image", "tts", "audio", "live", "embedding", "preview", "exp", "thinking", "robotics", "computer")
    names = [m.get("name", "").removeprefix("models/") for m in r.json().get("models", [])
             if "generateContent" in m.get("supportedGenerationMethods", [])]
    names = [n for n in names if "flash" in n and not any(b in n for b in bad)]

    def version(n: str) -> float:
        m = re.search(r"\d+(?:\.\d+)?", n)
        return float(m.group()) if m else 0.0

    names.sort(key=lambda n: (version(n), "lite" not in n), reverse=True)
    return names[0] if names else None


def _raise(r: httpx.Response, name: str) -> None:
    if r.status_code >= 400:
        raise ServiceError(f"{name}: {error_text(r)}", r.status_code)


PROVIDERS: dict[str, Callable[..., str]] = {
    "pollinations": pollinations_chat,
    "cloudflare": cloudflare_chat,
    "groq": groq_chat,
    "gemini": gemini_chat,
}


def configured() -> dict[str, bool]:
    account, token = config.cloudflare()
    return {
        "pollinations": True,
        "cloudflare": bool(account and token),
        "groq": bool(config.groq_key()),
        "gemini": bool(config.gemini_key()),
    }


def complete(
    system: str,
    user: str,
    accept: Callable[[str], bool],
    max_tokens: int = 600,
    allow_cloud: Callable[[], bool] | None = None,
) -> TextResult | None:
    """Ask each provider in order until one gives a reply that `accept` likes.
    Returns None when every AI fails (the caller then uses the built-in rules)."""
    if config.ai_offline():
        return None
    notes: list[str] = []
    for name in ORDER:
        fn = PROVIDERS[name]
        if name != "pollinations" and configured()[name] and allow_cloud and not allow_cloud():
            notes.append(f"{PROVIDER_LABELS[name]}: daily limit reached")
            continue
        try:
            text = fn(system, user, max_tokens)
            if name == "pollinations":
                text = strip_ads(text)
        except Skip:
            continue
        except Exception as exc:  # noqa: BLE001 - any failure: next provider
            notes.append(f"{PROVIDER_LABELS[name]}: {_short(exc)}")
            continue
        if text and accept(text):
            return TextResult(text=text, provider=name, notes=notes)
        notes.append(f"{PROVIDER_LABELS[name]}: reply not usable")
    return TextResult(text="", provider="rules", notes=notes) if notes else None


def _short(exc: Exception) -> str:
    text = str(exc) or type(exc).__name__
    return text if len(text) < 140 else text[:137] + "..."
