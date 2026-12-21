"""Every interface string exists in English, Hindi and Urdu, and every key the pages use is defined."""

import re
from pathlib import Path

from padhaidost import content, edudata, i18n, quiz, services
from padhaidost.i18n_text import T

ROOT = Path(__file__).resolve().parent.parent
DEVANAGARI = re.compile(r"[\u0900-\u097F]")
ARABIC = re.compile(r"[\u0600-\u06FF]")
BRANDS = re.compile(r"^[\sA-Za-z0-9.,:;'()/&%+·₹?!-]*$")


def test_three_languages_everywhere():
    assert not i18n.missing()
    for key, (en, hi, ur) in T.items():
        if key != "hero_eyebrow":  # names the three languages in their own scripts on purpose
            assert not ARABIC.search(en), key
        if not BRANDS.match(hi):
            assert DEVANAGARI.search(hi), key
        if not BRANDS.match(ur):
            assert ARABIC.search(ur), key
        holes = [set(re.findall(r"\{(\w+)\}", x)) for x in (en, hi, ur)]
        assert holes[0] == holes[1] == holes[2], key


def test_template_and_python_keys_are_defined():
    keys = set()
    for f in (ROOT / "templates").glob("*.html"):
        keys |= set(re.findall(r"""\bt\(\s*['"]([a-z0-9_]+)['"]\s*[,)]""", f.read_text()))
    for f in (ROOT / "padhaidost").glob("*.py"):
        s = f.read_text()
        keys |= set(re.findall(r"""\bT\(\s*["']([a-z0-9_]+)["']\s*[,)]""", s))
        keys |= set(re.findall(r"""Problem\(\s*["']([a-z0-9_]+)["']""", s))
        keys |= set(re.findall(r"""notify\([^,]+,[^,]+,\s*["']([a-z0-9_]+)["']""", s))
        keys |= set(re.findall(r"""\bt\(\s*["']([a-z0-9_]+)["'],\s*lang""", s))
    missing = sorted(k for k in keys if k not in T)
    assert not missing, missing


def test_dynamic_key_families_are_complete():
    families = {
        "level_": quiz.LEVELS, "subj_": quiz.ALL_SUBJECTS, "dsub_": services.DOUBT_SUBJECTS, "mode_": services.SLOT_MODES,
        "dkind_": services.DONATION_KINDS, "slevel_": content.SCH_LEVELS, "sgroup_": content.SCH_GROUPS,
        "ind_": tuple(edudata.INDICATORS), "tmode_": ("explain", "hint", "check"), "cond_": ("new", "good", "used"),
        "clevel_": ("p", "m", "s", "h", "ug", "pg"), "learn_": ("letters", "numbers", "count", "sums", "read"),
        "after_": tuple({c["after"] for c in content.CAREERS}), "role_": ("member", "teacher", "ngo"),
        "want_": ("learner", "teacher", "ngo"), "badge_": tuple(str(b) for b in quiz.BADGES),
        "st_": ("open", "pending", "approved", "rejected", "booked", "done", "cancelled", "no_show", "accepted", "received"),
        "olevel_": ("pre_nursery", "primary", "middle", "high", "graduate", "postgraduate", "phd"),
        "sdg_": ("4_t", "4_d", "5_t", "5_d", "10_t", "10_d", "17_t", "17_d"),
        "im_": ("learners", "practice", "answered", "sessions", "hours", "items", "class_quizzes", "attempts", "certs",
                "teachers", "ngos", "circles"),
    }
    for prefix, values in families.items():
        for v in values:
            assert prefix + v in T, prefix + v


def test_formatting_and_fallbacks():
    assert i18n.t("hello", "hi", name="आशा") == "नमस्ते, आशा"
    assert i18n.t("hello", "xx", name="A") == "Hello, A"
    assert i18n.t("no_such_key") == "no_such_key"
    assert i18n.t("members_n", "ur", n=4) == "4 اراکین"
