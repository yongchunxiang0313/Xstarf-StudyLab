"""Mailer: delivers the transactional email outbox through the configured provider.

Runs as its own service because it is the only StudyLab process that needs outbound network
access (to the SMTP relay); the document worker stays on internal networks.
"""

import logging
import os
import signal
import time
from pathlib import Path
from types import FrameType

from infrastructure.config import get_settings
from infrastructure.database.session import get_sessionmaker
from infrastructure.email import get_provider
from services import mail
from services.audit import install_log_redaction

log = logging.getLogger("studylab.mailer")
HOUSEKEEPING_SECONDS = 300


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    install_log_redaction()
    settings = get_settings()
    factory = get_sessionmaker()
    provider = get_provider(settings)
    stopping = False

    def stop(signum: int, _: FrameType | None) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    heartbeat = Path(os.environ.get("STUDYLAB_MAILER_HEARTBEAT", "/tmp/studylab-mailer-heartbeat"))
    log.info("mailer started (provider: %s)", settings.email_provider)
    last_housekeeping = 0.0
    while not stopping:
        heartbeat.touch()
        try:
            if time.monotonic() - last_housekeeping > HOUSEKEEPING_SECONDS:
                with factory.begin() as db:
                    requeued = mail.housekeeping(db)
                if requeued:
                    log.warning("requeued %d interrupted messages", requeued)
                last_housekeeping = time.monotonic()
            if provider is not None and mail.deliver_next(factory, provider, settings):
                continue
        except Exception:
            log.exception("mailer iteration failed")
        time.sleep(settings.mailer_poll_seconds)
    log.info("mailer stopped")


if __name__ == "__main__":
    main()
