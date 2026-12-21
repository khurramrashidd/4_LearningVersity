"""Email alerts through SMTP (for example a Gmail app password). Off until
PADHAIDOST_SMTP_USER and PADHAIDOST_SMTP_PASSWORD are set; each user also has to
add an email and tick "email me" in their profile. Mail is sent in a
background thread so pages never wait for it."""

from __future__ import annotations

import smtplib
import ssl
import threading
from email.message import EmailMessage

from . import APP_NAME, APP_URL, config
from .i18n import t


def mailer():
    settings = config.smtp()
    if not settings:
        return None

    def send(user: dict, key: str, params: dict, link: str) -> None:
        lang = user.get("lang") or "en"
        msg = EmailMessage()
        msg["Subject"] = f"{APP_NAME}: {t(key, lang, **params)}"[:140]
        msg["From"] = settings["sender"]
        msg["To"] = user["email"]
        msg.set_content(f"{t(key, lang, **params)}\n\n{APP_URL}{link}\n\n{t('email_footer', lang)}")

        def run():
            try:
                ctx = ssl.create_default_context()
                with smtplib.SMTP_SSL(settings["host"], settings["port"], context=ctx, timeout=20) as s:
                    s.login(settings["user"], settings["password"])
                    s.send_message(msg)
            except (OSError, smtplib.SMTPException):
                pass  # an alert is a nice-to-have; the in-app bell already has it

        threading.Thread(target=run, daemon=True).start()

    return send
