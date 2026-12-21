"""Interface text in English, Hindi and Urdu. Long content (first aid, quiz, tips,
milestones, schemes) lives in data/*.json; this file holds the interface."""

from __future__ import annotations

from .i18n_text import T

LANGS = {"en": "English", "hi": "हिन्दी", "ur": "اردو"}
RTL = {"ur"}
SPEECH = {"en": "en-IN", "hi": "hi-IN", "ur": "ur-IN"}


def t(key: str, lang: str = "en", **params) -> str:
    row = T.get(key)
    if row is None:
        return key
    text = row[("en", "hi", "ur").index(lang)] if lang in ("en", "hi", "ur") else row[0]
    text = text or row[0]
    if params:
        try:
            text = text.format(**params)
        except (KeyError, IndexError, ValueError):
            pass
    return text


def missing() -> list[str]:
    return [k for k, v in T.items() if len(v) != 3 or not all(v)]
