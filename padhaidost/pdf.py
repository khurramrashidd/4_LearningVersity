"""PDFs: the mock-test certificate (with a verification code), the volunteer tutor
certificate and printable worksheets with an answer key. fpdf2 + HarfBuzz shaping
with Noto fonts so Hindi and right-to-left Urdu print correctly."""

from __future__ import annotations

from fpdf import FPDF

from . import APP_NAME, APP_URL, COMPANY, FONTS, STATIC
from .i18n import t
from .quiz import IST, now, order_for, parse_dt, tr

NAVY = (15, 71, 132)
AMBER = (242, 169, 59)
GREEN = (31, 138, 76)
INK = (20, 35, 31)
MUTED = (91, 107, 122)
FONT_FILES = {
    "Latin": ("NotoSans-Regular.ttf", "NotoSans-Bold.ttf"),
    "Deva": ("NotoSansDevanagari-Regular.ttf", "NotoSansDevanagari-Bold.ttf"),
    "Arab": ("NotoNaskhArabic-Regular.ttf", "NotoNaskhArabic-Bold.ttf"),
}
SDGS = "SDG 4 · SDG 5 · SDG 10 · SDG 17"


def has_arabic(text: str) -> bool:
    return any("؀" <= ch <= "ۿ" or "ﭐ" <= ch <= "﻿" for ch in text or "")


def family(text: str) -> str:
    if has_arabic(text):
        return "Arab"
    if any("ऀ" <= ch <= "ॿ" for ch in text or ""):
        return "Deva"
    return "Latin"


class Doc(FPDF):
    def __init__(self, orientation: str = "P"):
        super().__init__(orientation=orientation, unit="mm", format="A4")
        for fam, (reg, bold) in FONT_FILES.items():
            self.add_font(fam, "", str(FONTS / reg))
            self.add_font(fam, "B", str(FONTS / bold))
        self.set_fallback_fonts(["Latin", "Deva", "Arab"], exact_match=False)
        self.set_auto_page_break(True, margin=18)
        self.set_margins(16, 16, 16)

    def text_line(self, text: str, size: float, bold: bool = False, color=INK, align: str = "L", h: float | None = None,
                  x: float | None = None, w: float | None = None):
        rtl = has_arabic(text)
        self.set_text_shaping(True, direction="rtl" if rtl else "ltr")
        self.set_font(family(text), "B" if bold else "", size)
        self.set_text_color(*color)
        if rtl and align == "L":
            align = "R"
        if x is not None:
            self.set_x(x)
        self.multi_cell(w or self.epw, h or size * 0.5, text, align=align, new_x="LMARGIN", new_y="NEXT")


def _logo(pdf: Doc, x: float, y: float, w: float) -> None:
    logo = STATIC / "img" / "icon-192.png"
    if logo.exists():
        pdf.image(str(logo), x=x, y=y, w=w, h=w)


def _frame(pdf: Doc) -> None:
    pdf.set_fill_color(*NAVY)
    pdf.rect(0, 0, pdf.w, 10, "F")
    pdf.set_fill_color(*AMBER)
    pdf.rect(0, 10, pdf.w, 1.2, "F")
    pdf.set_draw_color(*AMBER)
    pdf.set_line_width(1.2)
    pdf.rect(10, 16, pdf.w - 20, pdf.h - 26)
    _logo(pdf, pdf.w / 2 - 11, 24, 22)


def _date(value) -> str:
    dt = parse_dt(value) or now()
    return dt.astimezone(IST).strftime("%d %b %Y")


def certificate(cert: dict, lang: str = "en") -> bytes:
    """A passed mock test. Anyone can check the code at /verify/<code>."""
    pdf = Doc("L")
    pdf.set_auto_page_break(False)
    pdf.add_page()
    _frame(pdf)
    pdf.set_y(50)
    pdf.text_line(t("cert_title", lang), 26, True, NAVY, "C", 12)
    pdf.ln(2)
    pdf.text_line(t("cert_presented", lang), 12, False, MUTED, "C", 7)
    pdf.ln(3)
    pdf.text_line(cert["name"], 28, True, INK, "C", 14)
    pdf.ln(4)
    what = f"{t('level_' + (cert.get('level') or 'g'), lang)} · {t('subj_' + cert['subject'], lang) if cert.get('subject') else t('all_subjects', lang)}"
    pdf.text_line(t("cert_body", lang, score=cert["score"], total=cert["total"], pct=cert["percent"], what=what), 13, False, INK, "C", 7,
                  x=35, w=pdf.w - 70)
    pdf.ln(6)
    pdf.text_line(t("cert_date", lang, d=_date(cert.get("created"))), 10, False, MUTED, "C", 6)
    pdf.text_line(t("cert_verify", lang, code=cert["code"], url=f"{APP_URL}/verify/{cert['code']}"), 10, True, NAVY, "C", 6)
    pdf.text_line(f"{APP_NAME} · {COMPANY['name']} · {APP_URL}", 9, False, MUTED, "C", 6)
    pdf.set_y(pdf.h - 30)
    pdf.text_line(SDGS, 9, True, GREEN, "C", 6)
    return bytes(pdf.output())


def tutor_certificate(user: dict, hours: float, sessions: int, lang: str = "en") -> bytes:
    pdf = Doc("L")
    pdf.set_auto_page_break(False)
    pdf.add_page()
    _frame(pdf)
    pdf.set_y(50)
    pdf.text_line(t("tcert_title", lang), 26, True, NAVY, "C", 12)
    pdf.ln(2)
    pdf.text_line(t("cert_presented", lang), 12, False, MUTED, "C", 7)
    pdf.ln(3)
    pdf.text_line(user.get("display_name") or user["username"], 28, True, INK, "C", 14)
    pdf.ln(4)
    pdf.text_line(t("tcert_body", lang, hours=hours, n=sessions), 13, False, INK, "C", 7, x=35, w=pdf.w - 70)
    pdf.ln(8)
    pdf.text_line(t("cert_date", lang, d=_date(None)), 10, False, MUTED, "C", 6)
    pdf.text_line(f"{APP_NAME} · {COMPANY['name']} · {APP_URL}", 9, False, MUTED, "C", 6)
    pdf.set_y(pdf.h - 30)
    pdf.text_line(SDGS, 9, True, GREEN, "C", 6)
    return bytes(pdf.output())


def worksheet(questions: list[dict], title: str, lang: str = "en", seed: str = "ws", key: bool = True) -> bytes:
    """Printable practice sheet. Options are shuffled the same way as on screen for this seed."""
    pdf = Doc("P")
    pdf.add_page()
    pdf.set_fill_color(*NAVY)
    pdf.rect(0, 0, pdf.w, 6, "F")
    _logo(pdf, 16, 12, 14)
    pdf.set_y(12)
    pdf.text_line(title, 16, True, NAVY, "C", 8)
    pdf.text_line(f"{APP_NAME} · {COMPANY['name']}", 9, False, MUTED, "C", 5)
    pdf.ln(4)
    pdf.text_line(f"{t('ws_name', lang)}: ______________________     {t('ws_date', lang)}: ____________", 11, False, INK, "L", 7)
    pdf.ln(3)
    letters = "ABCD"
    answers = []
    for n, q in enumerate(questions, 1):
        order = order_for(q["id"], seed, len(q["opts"]))
        pdf.text_line(f"{n}. {tr(q['q'], lang)}", 11.5, True, INK, "L", 6)
        for pos, i in enumerate(order):
            pdf.text_line(f"     ({letters[pos]}) {tr(q['opts'][i], lang)}", 11, False, INK, "L", 6)
        pdf.ln(2)
        answers.append((n, letters[order.index(q["ans"])], tr(q["exp"], lang)))
    if key:
        pdf.add_page()
        pdf.text_line(t("ws_key", lang), 15, True, NAVY, "L", 8)
        pdf.ln(2)
        for n, letter, exp in answers:
            pdf.text_line(f"{n}. ({letter})  {exp}", 10.5, False, INK, "L", 5.5)
            pdf.ln(1)
    pdf.ln(4)
    pdf.text_line(f"{APP_URL} · {SDGS}", 8.5, False, MUTED, "C", 5)
    return bytes(pdf.output())
