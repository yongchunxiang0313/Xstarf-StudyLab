import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Response

from api.deps import Auth, get_auth, unit_of_work
from api.schemas import BackupImportIn, BackupRestoreIn
from services import backup
from services.workspace import workspace

router = APIRouter(prefix="/api/v1/backup", tags=["backup"])


@router.get("/export")
def export(auth: Auth = Depends(get_auth)) -> Response:
    with unit_of_work(auth) as ctx:
        data = backup.export_backup(ctx)
    day = datetime.now(timezone.utc).date().isoformat()
    return Response(
        json.dumps(data, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="xstarf-studylab-backup-{day}.json"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/import")
def import_backup(body: BackupImportIn, auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        result = backup.import_backup(ctx, body.data, body.source)
        return {"result": result, "workspace": workspace(ctx)}


@router.post("/restore")
def restore_backup(body: BackupRestoreIn, auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        result = backup.restore_backup(ctx, body.data)
        return {"result": result, "workspace": workspace(ctx)}
