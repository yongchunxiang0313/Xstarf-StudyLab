"""Background worker: document extraction jobs from the PostgreSQL queue, plus housekeeping."""

import logging
import os
import signal
import socket
import time
from pathlib import Path
from types import FrameType

from infrastructure.config import get_settings
from infrastructure.database.session import get_sessionmaker
from infrastructure.storage.filesystem import FilesystemStorage
from services import identity
from services.documents import jobs

log = logging.getLogger("studylab.worker")
HOUSEKEEPING_SECONDS = 300


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = get_settings()
    factory = get_sessionmaker()
    storage = FilesystemStorage(settings.storage_root)
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    stopping = False

    def stop(signum: int, _: FrameType | None) -> None:
        nonlocal stopping
        stopping = True
        log.info("received signal %s, finishing current job", signum)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    log.info("worker %s started", worker_id)
    last_housekeeping = 0.0
    heartbeat = Path(os.environ.get("STUDYLAB_WORKER_HEARTBEAT", "/tmp/studylab-worker-heartbeat"))
    while not stopping:
        heartbeat.touch()
        try:
            if time.monotonic() - last_housekeeping > HOUSEKEEPING_SECONDS:
                with factory.begin() as db:
                    requeued = jobs.requeue_stale(db, settings)
                    identity.purge_expired(db, settings)
                if requeued:
                    log.warning("requeued %d stale jobs", requeued)
                last_housekeeping = time.monotonic()
            if jobs.process_next(factory, storage, settings, worker_id):
                continue
        except Exception:
            log.exception("worker iteration failed")
        time.sleep(settings.worker_poll_seconds)
    log.info("worker stopped")


if __name__ == "__main__":
    main()
