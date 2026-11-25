"""Non-delivering providers for development and tests."""

import os
import secrets
import threading
from datetime import datetime, timezone

from infrastructure.config import Settings
from infrastructure.email.base import EmailError, OutgoingEmail
from infrastructure.email.smtp import build_message


class FileProvider:
    """Writes each message as an .eml file (development only; see Settings validation)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.directory = settings.email_capture_dir

    def send(self, message: OutgoingEmail) -> str:
        mail = build_message(self.settings, message)
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        path = self.directory / f"{stamp}-{secrets.token_hex(4)}.eml"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(bytes(mail))
        return str(mail["Message-ID"])


class MemoryProvider:
    """Keeps messages in memory (tests). ``fail_next`` simulates delivery failures."""

    _lock = threading.Lock()
    sent: list[OutgoingEmail] = []
    fail_next: list[EmailError] = []

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def send(self, message: OutgoingEmail) -> str:
        with self._lock:
            if self.fail_next:
                raise self.fail_next.pop(0)
            self.sent.append(message)
            return f"<memory-{len(self.sent)}@studylab.test>"

    @classmethod
    def reset(cls) -> None:
        with cls._lock:
            cls.sent.clear()
            cls.fail_next.clear()
