"""Course materials: pasted notes and uploaded documents.

Original upload bytes go to private blob storage; PostgreSQL holds metadata, ownership,
extraction state, and the extracted text chunks used as flashcard source references.
"""

import uuid
from collections.abc import Iterator
from typing import BinaryIO

from sqlalchemy import delete, func, select

from infrastructure.database.models import Course, DocumentChunk, Material
from services.context import ServiceContext
from services.courses import schedule_blob_deletes
from services.documents import jobs
from services.documents.extract import chunk_lines
from services.documents.formats import detect, safe_filename
from services.errors import InvalidInput, NotFound, QuotaExceeded, TooLarge
from services.generation import Candidate, extract_candidates


def _title(title: str) -> str:
    title = title.strip()
    if not 1 <= len(title) <= 300:
        raise InvalidInput("Material titles must be 1–300 characters.")
    return title


def list_materials(ctx: ServiceContext, course_id: uuid.UUID | None = None) -> list[Material]:
    query = select(Material).where(Material.owner_id == ctx.user_id)
    if course_id is not None:
        query = query.where(Material.course_id == course_id)
    return list(ctx.db.scalars(query.order_by(Material.created_at, Material.id)))


def _replace_note_chunks(ctx: ServiceContext, material: Material) -> None:
    ctx.db.execute(delete(DocumentChunk).where(DocumentChunk.material_id == material.id))
    chunks = chunk_lines(material.content or "")
    for ordinal, chunk in enumerate(chunks):
        ctx.db.add(
            DocumentChunk(
                owner_id=ctx.user_id,
                material_id=material.id,
                ordinal=ordinal,
                locator=chunk.locator,
                text=chunk.text,
            )
        )
    material.extracted_chars = sum(len(c.text) for c in chunks)


def create_note(
    ctx: ServiceContext,
    course_id: uuid.UUID,
    title: str,
    content: str,
    *,
    legacy_id: str | None = None,
) -> Material:
    course = ctx.owned(Course, course_id, "Course")
    if not content.strip():
        raise InvalidInput("Material content cannot be empty.")
    if len(content) > ctx.settings.max_note_chars:
        raise TooLarge(f"Notes are limited to {ctx.settings.max_note_chars:,} characters.")
    material = Material(
        owner_id=ctx.user_id,
        course_id=course.id,
        title=_title(title),
        kind="note",
        content=content,
        size_bytes=len(content.encode("utf-8")),
        extraction_status="succeeded",
        legacy_id=legacy_id,
    )
    ctx.db.add(material)
    ctx.db.flush()
    _replace_note_chunks(ctx, material)
    ctx.db.flush()
    return material


def update_note(ctx: ServiceContext, material_id: uuid.UUID, title: str, content: str) -> Material:
    material = ctx.owned(Material, material_id, "Material")
    material.title = _title(title)
    if material.kind != "note":
        ctx.db.flush()
        return material
    if not content.strip():
        raise InvalidInput("Material content cannot be empty.")
    if len(content) > ctx.settings.max_note_chars:
        raise TooLarge(f"Notes are limited to {ctx.settings.max_note_chars:,} characters.")
    material.content = content
    material.size_bytes = len(content.encode("utf-8"))
    _replace_note_chunks(ctx, material)
    ctx.db.flush()
    return material


def storage_used(ctx: ServiceContext) -> int:
    return int(
        ctx.db.scalar(
            select(func.coalesce(func.sum(Material.size_bytes), 0)).where(
                Material.owner_id == ctx.user_id, Material.kind == "file"
            )
        )
        or 0
    )


def upload_file(
    ctx: ServiceContext,
    course_id: uuid.UUID,
    *,
    title: str,
    filename: str,
    body: BinaryIO,
    size_bytes: int,
) -> Material:
    """``body`` is a seekable temporary file already bounded by ``max_upload_bytes``."""
    course = ctx.owned(Course, course_id, "Course")
    if size_bytes <= 0:
        raise InvalidInput("The uploaded file is empty.")
    if size_bytes > ctx.settings.max_upload_bytes:
        raise TooLarge(f"Files are limited to {ctx.settings.max_upload_bytes // (1024 * 1024)} MB.")
    if storage_used(ctx) + size_bytes > ctx.settings.user_storage_quota_bytes:
        quota_mb = ctx.settings.user_storage_quota_bytes // (1024 * 1024)
        raise QuotaExceeded(f"This upload would exceed your {quota_mb} MB storage quota.")
    clean_name = safe_filename(filename)
    fmt = detect(clean_name, body)
    blob = ctx.storage.put(body, prefix=str(ctx.user_id))
    storage = ctx.storage
    ctx.on_rollback.append(lambda: storage.delete(blob.key))
    try:
        material = Material(
            owner_id=ctx.user_id,
            course_id=course.id,
            title=_title(title or clean_name.rsplit(".", 1)[0] or clean_name),
            kind="file",
            original_filename=clean_name,
            media_type=fmt.media_type,
            size_bytes=blob.size_bytes,
            sha256=blob.sha256,
            storage_key=blob.key,
            extraction_status="pending",
        )
        ctx.db.add(material)
        ctx.db.flush()
        jobs.enqueue(ctx.db, material)
        ctx.db.flush()
    except BaseException:
        ctx.storage.delete(blob.key)
        raise
    return material


def delete_material(ctx: ServiceContext, material_id: uuid.UUID) -> None:
    material = ctx.owned(Material, material_id, "Material")
    key = material.storage_key
    ctx.db.delete(material)
    ctx.db.flush()
    if key:
        schedule_blob_deletes(ctx, [key])


def chunks(ctx: ServiceContext, material_id: uuid.UUID) -> tuple[Material, list[DocumentChunk]]:
    material = ctx.owned(Material, material_id, "Material")
    rows = ctx.db.scalars(
        select(DocumentChunk)
        .where(DocumentChunk.material_id == material.id, DocumentChunk.owner_id == ctx.user_id)
        .order_by(DocumentChunk.ordinal)
    )
    return material, list(rows)


def open_original(ctx: ServiceContext, material_id: uuid.UUID) -> tuple[Material, Iterator[bytes]]:
    material = ctx.owned(Material, material_id, "Material")
    if material.kind != "file" or not material.storage_key:
        raise NotFound("This material has no uploaded file.")
    if not ctx.storage.exists(material.storage_key):
        raise NotFound("The stored file is missing.")
    return material, ctx.storage.iter_chunks(material.storage_key)


def reprocess(ctx: ServiceContext, material_id: uuid.UUID) -> Material:
    material = ctx.owned(Material, material_id, "Material")
    if material.kind != "file":
        raise InvalidInput("Only uploaded files are processed in the background.")
    if material.extraction_status in ("pending", "processing"):
        return material
    jobs.enqueue(ctx.db, material)
    ctx.db.flush()
    return material


def candidates(ctx: ServiceContext, material_id: uuid.UUID, topic: str) -> list[Candidate]:
    material, rows = chunks(ctx, material_id)
    topic = topic.strip() or "General"
    found: list[Candidate] = []
    for chunk in rows:
        for c in extract_candidates(chunk.text, topic):
            found.append(
                Candidate(
                    question=c.question,
                    answer=c.answer,
                    topic=c.topic,
                    source=c.source,
                    source_material_id=material.id,
                    source_chunk_id=chunk.id,
                    source_locator=f"{material.title} · {chunk.locator}"[:100],
                )
            )
    return found
