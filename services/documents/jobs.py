"""Background text extraction jobs, queued in PostgreSQL.

Workers claim jobs with ``SELECT … FOR UPDATE SKIP LOCKED``; each job runs the extraction sandbox
on one stored file. Deterministic parse failures fail immediately; unexpected errors retry with
backoff up to ``job_max_attempts``. A PostgreSQL queue is sufficient at StudyLab's volume, so the
server edition needs no Redis or Celery.
"""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, sessionmaker

from infrastructure.config import Settings
from infrastructure.database.models import DocumentChunk, Material, ProcessingJob
from infrastructure.storage.filesystem import FilesystemStorage
from services.documents.extract import ExtractionError
from services.documents.formats import FORMATS
from services.documents.sandbox import run_extraction

log = logging.getLogger("studylab.jobs")
STALE_AFTER = timedelta(minutes=10)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def enqueue(db: Session, material: Material) -> ProcessingJob:
    job = ProcessingJob(owner_id=material.owner_id, material_id=material.id, kind="extract_text")
    material.extraction_status = "pending"
    material.extraction_error = None
    db.add(job)
    return job


def claim_next(db: Session, worker_id: str) -> uuid.UUID | None:
    job = db.scalar(
        select(ProcessingJob)
        .where(ProcessingJob.status == "queued", ProcessingJob.available_at <= _now())
        .order_by(ProcessingJob.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job is None:
        return None
    job.status = "running"
    job.attempts += 1
    job.locked_at = _now()
    job.locked_by = worker_id[:100]
    db.execute(
        update(Material)
        .where(Material.id == job.material_id)
        .values(extraction_status="processing")
    )
    return job.id


def requeue_stale(db: Session, settings: Settings) -> int:
    stale = list(
        db.scalars(
            select(ProcessingJob)
            .where(ProcessingJob.status == "running", ProcessingJob.locked_at < _now() - STALE_AFTER)
            .with_for_update(skip_locked=True)
        )
    )
    for job in stale:
        if job.attempts >= settings.job_max_attempts:
            _fail(db, job, "Processing was interrupted repeatedly.")
        else:
            job.status = "queued"
            job.locked_at = None
            job.locked_by = None
    return len(stale)


def _fail(db: Session, job: ProcessingJob, message: str) -> None:
    job.status = "failed"
    job.last_error = message[:1000]
    job.finished_at = _now()
    db.execute(
        update(Material)
        .where(Material.id == job.material_id)
        .values(extraction_status="failed", extraction_error=message[:1000])
    )


def process(job_id: uuid.UUID, factory: sessionmaker[Session], storage: FilesystemStorage, settings: Settings) -> None:
    with factory() as db:
        job = db.get(ProcessingJob, job_id)
        material = db.get(Material, job.material_id) if job else None
        if job is None or material is None or not material.storage_key:
            return
        ext = "." + (material.original_filename or "").rsplit(".", 1)[-1].lower()
        fmt = FORMATS.get(ext)
        path = storage.local_path(material.storage_key)
        material_id, owner_id = material.id, material.owner_id

    try:
        if fmt is None:
            raise ExtractionError("Unsupported file type.")
        result = run_extraction(
            path,
            fmt.kind,
            max_chars=settings.extraction_max_chars,
            max_pages=settings.extraction_max_pages,
            timeout_seconds=settings.extraction_timeout_seconds,
            memory_bytes=settings.extraction_memory_bytes,
        )
    except ExtractionError as exc:
        with factory.begin() as db:
            job = db.get(ProcessingJob, job_id)
            if job is not None:
                _fail(db, job, str(exc))
        return
    except Exception:
        log.exception("extraction crashed for job %s", job_id)
        with factory.begin() as db:
            job = db.get(ProcessingJob, job_id)
            if job is None:
                return
            if job.attempts >= settings.job_max_attempts:
                _fail(db, job, "Processing failed after several attempts.")
            else:
                job.status = "queued"
                job.locked_at = None
                job.locked_by = None
                job.available_at = _now() + timedelta(seconds=30 * job.attempts)
                db.execute(
                    update(Material).where(Material.id == job.material_id).values(extraction_status="pending")
                )
        return

    with factory.begin() as db:
        job = db.get(ProcessingJob, job_id)
        material = db.get(Material, material_id)
        if job is None or material is None:
            return
        db.execute(delete(DocumentChunk).where(DocumentChunk.material_id == material_id))
        for ordinal, chunk in enumerate(result.chunks):
            db.add(
                DocumentChunk(
                    owner_id=owner_id,
                    material_id=material_id,
                    ordinal=ordinal,
                    locator=chunk.locator[:100],
                    text=chunk.text,
                )
            )
        notes = [n for n in (result.warning, "Text was truncated at the size limit." if result.truncated else None) if n]
        material.extraction_status = "succeeded"
        material.extraction_error = " ".join(notes)[:1000] or None
        material.extracted_chars = sum(len(c.text) for c in result.chunks)
        material.page_count = result.page_count
        job.status = "succeeded"
        job.finished_at = _now()
        job.last_error = None


def process_next(factory: sessionmaker[Session], storage: FilesystemStorage, settings: Settings, worker_id: str) -> bool:
    with factory.begin() as db:
        job_id = claim_next(db, worker_id)
    if job_id is None:
        return False
    process(job_id, factory, storage, settings)
    return True
