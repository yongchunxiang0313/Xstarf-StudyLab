"""SMTP delivery, used with the Amazon SES SMTP interface in production.

TLS is verified against the system trust store (``ssl.create_default_context``). Credentials
come from settings, which read them from Compose secret files.
"""

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from infrastructure.config import Settings
from infrastructure.email.base import EmailError, OutgoingEmail


def build_message(settings: Settings, message: OutgoingEmail) -> EmailMessage:
    mail = EmailMessage()
    mail["From"] = settings.email_from
    mail["To"] = message.to
    mail["Subject"] = message.subject
    mail["Date"] = formatdate(localtime=False)
    mail["Message-ID"] = make_msgid(domain=settings.email_from.rsplit("@", 1)[-1].strip(" >"))
    mail["Auto-Submitted"] = "auto-generated"
    if settings.email_reply_to:
        mail["Reply-To"] = settings.email_reply_to
    mail.set_content(message.text)
    if message.html:
        mail.add_alternative(message.html, subtype="html")
    return mail


class SmtpProvider:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def send(self, message: OutgoingEmail) -> str:
        s = self.settings
        mail = build_message(s, message)
        context = ssl.create_default_context()
        try:
            if s.smtp_security == "tls":
                client: smtplib.SMTP = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds, context=context)
            else:
                client = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds)
            with client:
                client.ehlo()
                if s.smtp_security == "starttls":
                    client.starttls(context=context)
                    client.ehlo()
                username = s.smtp_username.get_secret_value()
                if username:
                    client.login(username, s.smtp_password.get_secret_value())
                client.send_message(mail)
        except smtplib.SMTPRecipientsRefused as exc:
            codes = [code for code, _ in exc.recipients.values()]
            raise EmailError("Recipient refused", permanent=all(c >= 500 for c in codes)) from exc
        except smtplib.SMTPAuthenticationError as exc:
            raise EmailError(f"SMTP authentication failed ({exc.smtp_code})", permanent=False) from exc
        except smtplib.SMTPResponseException as exc:
            raise EmailError(f"SMTP error {exc.smtp_code}", permanent=exc.smtp_code >= 500) from exc
        except (smtplib.SMTPException, OSError) as exc:
            raise EmailError(f"SMTP connection failed: {type(exc).__name__}", permanent=False) from exc
        return str(mail["Message-ID"])
