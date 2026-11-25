"""Backups in the StudyLab version 1 format, shared with the browser edition.

The format is the browser workspace document ``{version: 1, courses, materials, cards, reviews,
quizzes}``. Exports from the server open in the local-first edition and vice versa. Server exports
add optional fields (``kind``, ``fileName`` …) that the browser schema ignores. Original uploaded
file bytes are not part of a JSON backup; their extracted text is exported as material content.

Imports are explicit and user-scoped:
- **merge** (``import_backup``) adds records to the signed-in account. Re-importing the same
  document is refused (fingerprint), and records already imported are skipped by identifier, so
  repeated or overlapping imports do not create duplicates.
- **replace** (``restore_backup``) deletes the account's learning data, then imports.
"""

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import delete, select

from infrastructure.database.models import (
    Course,
    Flashcard,
    ImportBatch,
    Material,
    QuizAnswer,
    QuizAttempt,
    ReviewEvent,
)
from services import courses as course_service
from services import flashcards as card_service
from services import materials as material_service
from services import study
from services.context import ServiceContext
from services.demo import DEMO_CARDS, DEMO_COURSE, DEMO_COURSE_LEGACY_ID, demo_card_source
from services.errors import Conflict, InvalidInput, NotFound
from services.workspace import iso, workspace


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=False)


class BCourse(_Model):
    id: str
    name: str = Field(min_length=1)
    code: str
    semester: str
    description: str
    demo: bool


class BMaterial(_Model):
    id: str
    courseId: str
    title: str
    content: str
    createdAt: str


class BReview(_Model):
    id: str
    cardId: str
    correct: bool
    date: str


class BCard(_Model):
    id: str
    courseId: str
    question: str = Field(min_length=1)
    answer: str = Field(min_length=1)
    topic: str
    source: str
    verified: bool
    difficulty: Literal["Easy", "Medium", "Hard"]
    createdAt: str


class BQuizResult(_Model):
    cardId: str
    question: str
    answer: str
    source: str
    response: str
    correct: bool


class BQuiz(_Model):
    id: str
    courseId: str
    date: str
    results: list[BQuizResult]


class LabData(_Model):
    version: Literal[1]
    courses: list[BCourse]
    materials: list[BMaterial]
    cards: list[BCard]
    reviews: list[BReview]
    quizzes: list[BQuiz]


def parse_backup(payload: Any) -> LabData:
    """Same acceptance rules as the browser's ``parseBackup``."""
    try:
        data = LabData.model_validate(payload)
    except ValidationError as exc:
        raise InvalidInput("Invalid or incompatible backup. Expected a StudyLab version 1 export.") from exc
    course_ids = {c.id for c in data.courses}
    card_ids = {c.id for c in data.cards}
    if len(course_ids) != len(data.courses) or len(card_ids) != len(data.cards):
        raise InvalidInput("Backup contains duplicate identifiers.")
    if (
        any(c.courseId not in course_ids for c in data.cards)
        or any(m.courseId not in course_ids for m in data.materials)
        or any(q.courseId not in course_ids for q in data.quizzes)
    ):
        raise InvalidInput("Backup refers to a missing course.")
    if any(r.cardId not in card_ids for r in data.reviews):
        raise InvalidInput("Backup refers to a missing flashcard.")
    for label, items in (("material", data.materials), ("review", data.reviews), ("quiz", data.quizzes)):
        ids = [i.id for i in items]
        if len(set(ids)) != len(ids):
            raise InvalidInput(f"Backup contains duplicate {label} identifiers.")
    for item in [*data.courses, *data.materials, *data.cards, *data.reviews, *data.quizzes]:
        if len(item.id) > 200:
            raise InvalidInput("Backup identifiers must be at most 200 characters.")
    return data


def fingerprint(data: LabData) -> str:
    canonical = json.dumps(data.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _parse_time(value: str, label: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise InvalidInput(f"Backup contains an invalid {label} date: {value[:40]!r}.") from exc
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _resolve(ctx: ServiceContext, model: Any, ref: str) -> Any | None:
    """Find an owned row previously imported under ``ref`` or exported with id ``ref``."""
    row = ctx.db.scalar(select(model).where(model.owner_id == ctx.user_id, model.legacy_id == ref))
    if row is not None:
        return row
    try:
        key = uuid.UUID(ref)
    except ValueError:
        return None
    return ctx.db.scalar(select(model).where(model.owner_id == ctx.user_id, model.id == key))


def import_backup(
    ctx: ServiceContext, payload: Any, source: Literal["browser_storage", "backup_file"]
) -> dict[str, Any]:
    data = parse_backup(payload)
    digest = fingerprint(data)
    if ctx.db.scalar(
        select(ImportBatch.id).where(ImportBatch.owner_id == ctx.user_id, ImportBatch.fingerprint == digest)
    ):
        raise Conflict("This data has already been imported into your account.")

    created = {k: 0 for k in ("courses", "materials", "cards", "reviews", "quizzes")}
    skipped = dict(created)
    reset_verification = 0
    course_map: dict[str, uuid.UUID] = {}
    card_map: dict[str, uuid.UUID] = {}

    for c in data.courses:
        existing = _resolve(ctx, Course, c.id)
        if existing is not None:
            course_map[c.id] = existing.id
            skipped["courses"] += 1
            continue
        course = course_service.create_course(
            ctx,
            name=c.name,
            code=c.code,
            semester=c.semester,
            description=c.description,
            is_demo=c.demo,
            legacy_id=c.id,
        )
        course_map[c.id] = course.id
        created["courses"] += 1

    for m in data.materials:
        if _resolve(ctx, Material, m.id) is not None:
            skipped["materials"] += 1
            continue
        content = m.content if m.content.strip() else "(empty material)"
        material = material_service.create_note(
            ctx, course_map[m.courseId], m.title.strip() or "Untitled material", content, legacy_id=m.id
        )
        created_at = _parse_time(m.createdAt, "material")
        if created_at:
            material.created_at = created_at
        created["materials"] += 1

    for card in data.cards:
        existing = _resolve(ctx, Flashcard, card.id)
        if existing is not None:
            card_map[card.id] = existing.id
            skipped["cards"] += 1
            continue
        verified = card.verified and bool(card.source.strip())
        reset_verification += card.verified and not verified
        row = card_service.create_card(
            ctx,
            course_map[card.courseId],
            card_service.CardInput(
                question=card.question,
                answer=card.answer,
                topic=card.topic,
                source=card.source,
                difficulty=card.difficulty,
            ),
            legacy_id=card.id,
            created_at=_parse_time(card.createdAt, "flashcard"),
            verified=verified,
        )
        card_map[card.id] = row.id
        created["cards"] += 1

    touched: set[uuid.UUID] = set()
    for r in data.reviews:
        if _resolve(ctx, ReviewEvent, r.id) is not None:
            skipped["reviews"] += 1
            continue
        reviewed_at = _parse_time(r.date, "review") or datetime.now(timezone.utc)
        ctx.db.add(
            ReviewEvent(
                owner_id=ctx.user_id,
                card_id=card_map[r.cardId],
                correct=r.correct,
                reviewed_at=reviewed_at,
                legacy_id=r.id,
            )
        )
        touched.add(card_map[r.cardId])
        created["reviews"] += 1
    ctx.db.flush()
    study.refresh_progress(ctx, list(touched))

    for q in data.quizzes:
        if _resolve(ctx, QuizAttempt, q.id) is not None:
            skipped["quizzes"] += 1
            continue
        attempt = QuizAttempt(
            owner_id=ctx.user_id,
            course_id=course_map[q.courseId],
            completed_at=_parse_time(q.date, "quiz") or datetime.now(timezone.utc),
            question_count=len(q.results),
            correct_count=sum(1 for r in q.results if r.correct),
            legacy_id=q.id,
        )
        ctx.db.add(attempt)
        ctx.db.flush()
        for ordinal, r in enumerate(q.results):
            ctx.db.add(
                QuizAnswer(
                    owner_id=ctx.user_id,
                    attempt_id=attempt.id,
                    ordinal=ordinal,
                    card_id=card_map.get(r.cardId),
                    format="unrecorded",
                    question=r.question[:5000],
                    expected_answer=r.answer[:15000],
                    source_text=r.source[:20000],
                    response=r.response[:15000],
                    correct=r.correct,
                )
            )
        created["quizzes"] += 1

    counts = {"created": created, "skipped": skipped, "verification_reset": reset_verification}
    ctx.db.add(ImportBatch(owner_id=ctx.user_id, fingerprint=digest, source=source, counts=counts))
    ctx.db.flush()
    return counts


def clear_workspace(ctx: ServiceContext) -> None:
    keys = [
        k
        for k in ctx.db.scalars(
            select(Material.storage_key).where(Material.owner_id == ctx.user_id, Material.storage_key.is_not(None))
        )
        if k
    ]
    ctx.db.execute(delete(Course).where(Course.owner_id == ctx.user_id))
    ctx.db.execute(delete(ImportBatch).where(ImportBatch.owner_id == ctx.user_id))
    ctx.db.flush()
    course_service.schedule_blob_deletes(ctx, keys)


def restore_backup(ctx: ServiceContext, payload: Any) -> dict[str, Any]:
    parse_backup(payload)
    clear_workspace(ctx)
    return import_backup(ctx, payload, "backup_file")


def add_demo(ctx: ServiceContext) -> Course:
    if ctx.db.scalar(select(Course.id).where(Course.owner_id == ctx.user_id, Course.is_demo.is_(True))):
        raise Conflict("The demonstration course is already in your workspace.")
    stale = ctx.db.scalar(
        select(Course).where(Course.owner_id == ctx.user_id, Course.legacy_id == DEMO_COURSE_LEGACY_ID)
    )
    # Browser-edition identifiers let a later browser import recognize these records.
    use_legacy = stale is None
    course = course_service.create_course(
        ctx, **DEMO_COURSE, is_demo=True, legacy_id=DEMO_COURSE_LEGACY_ID if use_legacy else None
    )
    for index, (question, answer, topic) in enumerate(DEMO_CARDS, start=1):
        legacy = f"demo-card-{index}"
        taken = ctx.db.scalar(
            select(Flashcard.id).where(Flashcard.owner_id == ctx.user_id, Flashcard.legacy_id == legacy)
        )
        card_service.create_card(
            ctx,
            course.id,
            card_service.CardInput(question=question, answer=answer, topic=topic, source=demo_card_source(topic, answer)),
            legacy_id=legacy if use_legacy and not taken else None,
            created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
    return course


def remove_demo(ctx: ServiceContext) -> int:
    demos = list(ctx.db.scalars(select(Course).where(Course.owner_id == ctx.user_id, Course.is_demo.is_(True))))
    if not demos:
        raise NotFound("There is no demonstration course to remove.")
    for course in demos:
        course_service.delete_course(ctx, course.id)
    return len(demos)


def export_backup(ctx: ServiceContext) -> dict[str, Any]:
    data = workspace(ctx, include_file_text=True)
    data["exportedAt"] = iso(datetime.now(timezone.utc))
    return data
