import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from infrastructure.config import Settings
from infrastructure.database.base import Base
from infrastructure.storage.filesystem import FilesystemStorage
from services.errors import NotFound

M = TypeVar("M", bound=Base)


@dataclass
class ServiceContext:
    """Everything a user-scoped service call needs. ``user_id`` is always the authenticated user;
    services never accept an owner from request data."""

    db: Session
    user_id: uuid.UUID
    storage: FilesystemStorage
    settings: Settings
    after_commit: list[Callable[[], None]] = field(default_factory=list)
    on_rollback: list[Callable[[], None]] = field(default_factory=list)

    def owned(self, model: type[M], record_id: uuid.UUID | str, label: str) -> M:
        """Load a row owned by the current user. Other users' rows are indistinguishable from
        missing rows."""
        try:
            key = record_id if isinstance(record_id, uuid.UUID) else uuid.UUID(str(record_id))
        except ValueError as exc:
            raise NotFound(f"{label} not found.") from exc
        row = self.db.scalar(
            select(model).where(model.id == key, model.owner_id == self.user_id)  # type: ignore[attr-defined]
        )
        if row is None:
            raise NotFound(f"{label} not found.")
        return row
