import tempfile
import uuid
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from api.deps import Auth, get_auth, unit_of_work
from api.schemas import CandidatesIn, MaterialUpdateIn, NoteIn
from infrastructure.config import Settings, get_settings
from services import materials
from services.documents.formats import FORMATS
from services.errors import TooLarge
from services.workspace import material_out, material_text

router = APIRouter(prefix="/api/v1", tags=["materials"])


@router.get("/upload-policy")
def upload_policy(auth: Auth = Depends(get_auth), settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        used = materials.storage_used(ctx)
    return {
        "extensions": sorted(FORMATS),
        "maxUploadBytes": settings.max_upload_bytes,
        "quotaBytes": settings.user_storage_quota_bytes,
        "usedBytes": used,
        "ocr": False,
    }


@router.post("/materials", status_code=201)
def create_note(body: NoteIn, auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        return material_out(materials.create_note(ctx, body.course_id, body.title, body.content))


@router.post("/courses/{course_id}/materials/upload", status_code=201)
async def upload(
    course_id: uuid.UUID,
    request: Request,
    filename: str = Query(min_length=1, max_length=500),
    title: str = Query(default="", max_length=300),
    auth: Auth = Depends(get_auth),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """The request body is the raw file. It is streamed to a temporary file and rejected as soon
    as it exceeds the upload limit, so oversized bodies are never held in memory."""
    limit = settings.max_upload_bytes
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise TooLarge(f"Files are limited to {limit // (1024 * 1024)} MB.")
    with tempfile.SpooledTemporaryFile(max_size=1024 * 1024) as spool:
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > limit:
                raise TooLarge(f"Files are limited to {limit // (1024 * 1024)} MB.")
            await run_in_threadpool(spool.write, chunk)
        spool.seek(0)

        def store() -> dict[str, Any]:
            with unit_of_work(auth) as ctx:
                material = materials.upload_file(
                    ctx, course_id, title=title, filename=filename, body=spool, size_bytes=size
                )
                return material_out(material)

        return await run_in_threadpool(store)


@router.put("/materials/{material_id}")
def update_material(
    material_id: uuid.UUID, body: MaterialUpdateIn, auth: Auth = Depends(get_auth)
) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        return material_out(materials.update_note(ctx, material_id, body.title, body.content))


@router.delete("/materials/{material_id}", status_code=204)
def delete_material(material_id: uuid.UUID, auth: Auth = Depends(get_auth)) -> Response:
    with unit_of_work(auth) as ctx:
        materials.delete_material(ctx, material_id)
    return Response(status_code=204)


@router.get("/materials/{material_id}")
def get_material(material_id: uuid.UUID, auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        material, rows = materials.chunks(ctx, material_id)
        return {
            "material": material_out(material, material_text(ctx, material)),
            "chunks": [{"id": str(c.id), "ordinal": c.ordinal, "locator": c.locator, "text": c.text} for c in rows],
        }


@router.post("/materials/{material_id}/reprocess")
def reprocess(material_id: uuid.UUID, auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        return material_out(materials.reprocess(ctx, material_id))


@router.post("/materials/{material_id}/candidates")
def candidates(material_id: uuid.UUID, body: CandidatesIn, auth: Auth = Depends(get_auth)) -> list[dict[str, Any]]:
    with unit_of_work(auth) as ctx:
        return [
            {
                "question": c.question,
                "answer": c.answer,
                "topic": c.topic,
                "source": c.source,
                "sourceMaterialId": str(c.source_material_id) if c.source_material_id else None,
                "sourceChunkId": str(c.source_chunk_id) if c.source_chunk_id else None,
                "sourceLocator": c.source_locator,
            }
            for c in materials.candidates(ctx, material_id, body.topic)
        ]


@router.get("/materials/{material_id}/file")
def download(material_id: uuid.UUID, auth: Auth = Depends(get_auth)) -> StreamingResponse:
    """Originals are always served as opaque attachments, never rendered by the browser."""
    with unit_of_work(auth) as ctx:
        material, chunks = materials.open_original(ctx, material_id)
        filename = material.original_filename or "download"
        size = material.size_bytes
    ascii_name = filename.encode("ascii", "ignore").decode().replace('"', "").replace("\\", "") or "download"
    return StreamingResponse(
        chunks,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}",
            "Content-Length": str(size),
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cache-Control": "private, no-store",
        },
    )
