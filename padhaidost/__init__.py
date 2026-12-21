"""PadhaiDost - free learning for every student: practice, a study planner, doubts
answered by verified teachers, volunteer tutors, scholarships, free courses and
books and devices for students, in English, Hindi and Urdu. By Ibtidaa Tech."""

import os
from pathlib import Path

APP_NAME = "PadhaiDost"
APP_VERSION = "1.0.0"
REPO_URL = "https://github.com/khurramrashidd/4_LearningVersity"
DEFAULT_URL = "https://four-learningversity.onrender.com"


def _app_url() -> str:
    """The public address. Render sets RENDER_EXTERNAL_URL for every service, so the app
    follows its own address even if the service is renamed or moved."""
    url = os.environ.get("PADHAIDOST_APP_URL", "").strip() or os.environ.get("RENDER_EXTERNAL_URL", "").strip()
    return (url or DEFAULT_URL).rstrip("/")


APP_URL = _app_url()
SUBSIDYSAATHI_URL = "https://one-subsidy-awareness-app.onrender.com"
ROTIBANK_URL = "https://rotibank.onrender.com"
SEHATDOST_URL = "https://three-goodhealthhub.onrender.com"
CONTACT_FORM = "https://forms.gle/YSXthjcz3Vhsg62U9"  # the original LearningVersity contact form

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
FONTS = ROOT / "assets" / "fonts"
STATIC = ROOT / "static"

COMPANY = {
    "name": "Ibtidaa Tech",
    "tagline": "From Beginning to Impact",
    "mission": "Ibtidaa Tech builds sustainable, AI-powered products as a service, "
    "turning meaningful ideas into real-world impact.",
    "website": "https://ibtidaatech.com",
    "email": "ibtidaatech@gmail.com",
    "linkedin": "https://www.linkedin.com/company/ibtidaatech/",
    "youtube": "https://www.youtube.com/@IbtidaaTech",
    "instagram": "https://www.instagram.com/ibtidaatech/",
    "whatsapp": "https://whatsapp.com/channel/0029Vb6R2Pq0wajovObeUw1d",
}
AUTHOR = {
    "name": "Khurram Rashid",
    "github": "https://github.com/khurramrashidd",
    "linkedin": "https://www.linkedin.com/in/khurramrashidd",
}


def create_app(test_config: dict | None = None):
    from .web import create_app as _create

    return _create(test_config)
