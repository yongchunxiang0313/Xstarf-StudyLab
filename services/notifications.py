"""Transactional email content. Every message has a plain-text body and a minimal HTML body;
user-supplied values are escaped. Links carry tokens in the URL fragment, which browsers never
send to servers or in Referer headers."""

from dataclasses import dataclass
from html import escape

from infrastructure.config import Settings

PRODUCT = "Xstarf StudyLab"


@dataclass(frozen=True)
class Rendered:
    template: str
    subject: str
    text: str
    html: str


def _link(settings: Settings, path: str, token: str) -> str:
    return f"{settings.public_url.rstrip('/')}{path}#token={token}"


def _render(template: str, subject: str, greeting: str, paragraphs: list[str], action: tuple[str, str] | None = None) -> Rendered:
    footer = f"This is an automated message from {PRODUCT}. Replies are not monitored."
    text_parts = [greeting, *paragraphs]
    html_parts = [f"<p>{escape(greeting)}</p>", *(f"<p>{escape(p)}</p>" for p in paragraphs)]
    if action:
        label, url = action
        text_parts.insert(2, f"{label}:\n{url}")
        html_parts.insert(
            2,
            f'<p><a href="{escape(url, quote=True)}" style="display:inline-block;padding:10px 18px;'
            f'background:#1d4ed8;color:#ffffff;border-radius:6px;text-decoration:none">{escape(label)}</a></p>'
            f'<p style="font-size:12px;color:#555">If the button does not work, copy this address into your browser:'
            f"<br>{escape(url)}</p>",
        )
    text = "\n\n".join([*text_parts, "—", footer]) + "\n"
    html = (
        '<!doctype html><html><body style="font-family:Arial,Helvetica,sans-serif;font-size:14px;'
        'line-height:1.6;color:#1f2937;max-width:560px;margin:0 auto;padding:24px">'
        f'<p style="font-weight:bold;font-size:16px">{PRODUCT}</p>'
        + "".join(html_parts)
        + f'<hr style="border:0;border-top:1px solid #e5e7eb"><p style="font-size:12px;color:#6b7280">{escape(footer)}</p>'
        "</body></html>"
    )
    return Rendered(template, f"{subject} · {PRODUCT}", text, html)


def _hello(name: str) -> str:
    return f"Hello {name.strip()}," if name.strip() else "Hello,"


def verify_email(settings: Settings, name: str, token: str) -> Rendered:
    hours = settings.email_verification_hours
    return _render(
        "verify_email",
        "Verify your email address",
        _hello(name),
        [
            f"Confirm this email address to finish creating your {PRODUCT} account.",
            f"The link expires in {hours} hours and can be used once. If you did not create an account, ignore this message.",
        ],
        ("Verify email address", _link(settings, "/verify-email", token)),
    )


def reset_password(settings: Settings, name: str, token: str) -> Rendered:
    minutes = settings.password_reset_minutes
    return _render(
        "reset_password",
        "Reset your password",
        _hello(name),
        [
            "We received a request to reset the password of your account.",
            f"The link expires in {minutes} minutes and can be used once. Resetting signs you out on all devices. "
            "If you did not ask for this, ignore this message; your password stays the same.",
        ],
        ("Choose a new password", _link(settings, "/reset-password", token)),
    )


def confirm_email_change(settings: Settings, name: str, token: str) -> Rendered:
    return _render(
        "change_email",
        "Confirm your new email address",
        _hello(name),
        [
            f"Confirm that this address should be used for your {PRODUCT} account.",
            f"The link expires in {settings.email_change_hours} hours. If you did not request this change, ignore this message.",
        ],
        ("Confirm new address", _link(settings, "/confirm-email", token)),
    )


def account_exists(settings: Settings, name: str) -> Rendered:
    return _render(
        "account_exists",
        "You already have an account",
        _hello(name),
        [
            f"Someone tried to create a {PRODUCT} account or use this email address, but an account already exists for it.",
            f"If that was you, sign in at {settings.public_url} or use “Forgot password?” on the sign-in page. "
            "If it was not you, no action is needed.",
        ],
    )


def password_changed(settings: Settings, name: str) -> Rendered:
    return _render(
        "password_changed",
        "Your password was changed",
        _hello(name),
        [
            f"The password of your {PRODUCT} account was just changed.",
            "If you did this, no action is needed. If you did not, reset your password immediately with "
            f"“Forgot password?” at {settings.public_url}.",
        ],
    )


def email_change_requested(settings: Settings, name: str) -> Rendered:
    return _render(
        "email_change_requested",
        "Email change requested",
        _hello(name),
        [
            f"Someone signed in to your {PRODUCT} account asked to change its email address. "
            "The change only takes effect after it is confirmed from the new address.",
            f"If this was not you, change your password at {settings.public_url} and sign out other sessions.",
        ],
    )


def email_changed(settings: Settings, name: str, new_address: str) -> Rendered:
    masked = _mask(new_address)
    return _render(
        "email_changed",
        "Your email address was changed",
        _hello(name),
        [
            f"The email address of your {PRODUCT} account was changed to {masked}. Messages will be sent there from now on.",
            "If you did not make this change, contact the StudyLab administrator.",
        ],
    )


def account_deleted(settings: Settings, name: str) -> Rendered:
    return _render(
        "account_deleted",
        "Your account was deleted",
        _hello(name),
        [
            f"Your {PRODUCT} account and all its courses, materials, files, and study history were permanently deleted.",
            "If you did not do this, contact the StudyLab administrator immediately.",
        ],
    )


def test_message(settings: Settings) -> Rendered:
    return _render(
        "test",
        "Test message",
        "Hello,",
        [f"This test message confirms that {PRODUCT} can send email from {settings.email_from}."],
    )


def _mask(address: str) -> str:
    local, _, domain = address.partition("@")
    return f"{local[:1]}{'•' * max(len(local) - 1, 1)}@{domain}"
