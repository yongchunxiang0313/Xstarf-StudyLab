"""Provider-independent transactional email. Services enqueue messages in the email_outbox
table (services.mail); the mailer process delivers them through the configured provider."""

from infrastructure.config import Settings
from infrastructure.email.base import EmailError, EmailProvider, OutgoingEmail


def get_provider(settings: Settings) -> EmailProvider | None:
    """The configured provider, or None when email delivery is disabled."""
    if settings.email_provider == "smtp":
        from infrastructure.email.smtp import SmtpProvider

        return SmtpProvider(settings)
    if settings.email_provider == "file":
        from infrastructure.email.capture import FileProvider

        return FileProvider(settings)
    if settings.email_provider == "memory":
        from infrastructure.email.capture import MemoryProvider

        return MemoryProvider(settings)
    return None


__all__ = ["EmailError", "EmailProvider", "OutgoingEmail", "get_provider"]
