from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class OutgoingEmail:
    to: str
    subject: str
    text: str
    html: str | None = None


class EmailError(Exception):
    """Delivery failed. ``permanent`` failures (rejected recipient, rejected content) are not
    retried; temporary ones (connection, timeout, 4xx replies) are retried with backoff."""

    def __init__(self, message: str, *, permanent: bool) -> None:
        super().__init__(message)
        self.permanent = permanent


class EmailProvider(Protocol):
    def send(self, message: OutgoingEmail) -> str:
        """Delivers one message and returns the provider's message identifier."""
        ...
