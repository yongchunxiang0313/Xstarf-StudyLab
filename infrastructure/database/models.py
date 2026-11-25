"""PostgreSQL schema for the StudyLab server edition.

Every user-owned table carries ``owner_id``. Child rows reference their parent through composite
foreign keys that include ``owner_id``, so the database itself rejects a row that points at
another user's course, deck, material, card, or quiz attempt.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.database.base import Base, Timestamps, UUIDPrimaryKey, utcnow


def _enum(name: str, *values: str) -> Enum:
    return Enum(*values, name=name, native_enum=False, create_constraint=True, length=32)


DIFFICULTY = _enum("difficulty", "Easy", "Medium", "Hard")
VERIFICATION = _enum("verification_status", "unverified", "verified")
MATERIAL_KIND = _enum("material_kind", "note", "file")
EXTRACTION_STATUS = _enum(
    "extraction_status", "not_applicable", "pending", "processing", "succeeded", "failed"
)
STUDY_SCOPE = _enum("study_scope", "due", "all", "missed")
# "unrecorded": imported from a browser backup, whose quiz results do not store the format.
QUESTION_FORMAT = _enum("question_format", "multiple_choice", "short_answer", "unrecorded")
JOB_KIND = _enum("job_kind", "extract_text")
JOB_STATUS = _enum("job_status", "queued", "running", "succeeded", "failed")
IMPORT_SOURCE = _enum("import_source", "browser_storage", "backup_file")


def _owner() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )


class User(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        CheckConstraint("length(email) BETWEEN 3 AND 320", name="email_length"),
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class UserSession(UUIDPrimaryKey, Base):
    __tablename__ = "user_sessions"
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False, unique=True)
    csrf_token: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    user_agent: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False, default="")


class LoginAttempt(UUIDPrimaryKey, Base):
    __tablename__ = "login_attempts"
    __table_args__ = (
        Index("ix_login_attempts_email_created", "email", "created_at"),
        Index("ix_login_attempts_ip_created", "ip_address", "created_at"),
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    succeeded: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )


class Course(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "courses"
    __table_args__ = (
        UniqueConstraint("id", "owner_id", name="uq_courses_id_owner"),
        UniqueConstraint("owner_id", "legacy_id", name="uq_courses_owner_legacy"),
        CheckConstraint("length(trim(name)) BETWEEN 1 AND 150", name="name_length"),
    )
    owner_id: Mapped[uuid.UUID] = _owner()
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    semester: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    description: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    legacy_id: Mapped[str | None] = mapped_column(String(200))


class Material(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "materials"
    __table_args__ = (
        ForeignKeyConstraint(
            ["course_id", "owner_id"],
            ["courses.id", "courses.owner_id"],
            ondelete="CASCADE",
            name="fk_materials_course_owner",
        ),
        UniqueConstraint("id", "owner_id", name="uq_materials_id_owner"),
        UniqueConstraint("owner_id", "legacy_id", name="uq_materials_owner_legacy"),
        CheckConstraint(
            "(kind = 'note' AND content IS NOT NULL AND storage_key IS NULL)"
            " OR (kind = 'file' AND storage_key IS NOT NULL AND sha256 IS NOT NULL)",
            name="kind_payload",
        ),
        CheckConstraint("size_bytes >= 0", name="size_nonnegative"),
        Index("ix_materials_course", "course_id"),
    )
    owner_id: Mapped[uuid.UUID] = _owner()
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    kind: Mapped[str] = mapped_column(MATERIAL_KIND, nullable=False)
    content: Mapped[str | None] = mapped_column(Text)
    original_filename: Mapped[str | None] = mapped_column(String(255))
    media_type: Mapped[str | None] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    sha256: Mapped[str | None] = mapped_column(String(64))
    storage_key: Mapped[str | None] = mapped_column(String(200), unique=True)
    extraction_status: Mapped[str] = mapped_column(EXTRACTION_STATUS, nullable=False)
    extraction_error: Mapped[str | None] = mapped_column(String(1000))
    extracted_chars: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    page_count: Mapped[int | None] = mapped_column(Integer)
    legacy_id: Mapped[str | None] = mapped_column(String(200))


class DocumentChunk(UUIDPrimaryKey, Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["material_id", "owner_id"],
            ["materials.id", "materials.owner_id"],
            ondelete="CASCADE",
            name="fk_document_chunks_material_owner",
        ),
        UniqueConstraint("material_id", "ordinal", name="uq_document_chunks_material_ordinal"),
        CheckConstraint("ordinal >= 0", name="ordinal_nonnegative"),
    )
    owner_id: Mapped[uuid.UUID] = _owner()
    material_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    locator: Mapped[str] = mapped_column(String(100), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)


class Deck(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "decks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["course_id", "owner_id"],
            ["courses.id", "courses.owner_id"],
            ondelete="CASCADE",
            name="fk_decks_course_owner",
        ),
        UniqueConstraint("course_id", "name", name="uq_decks_course_name"),
        UniqueConstraint("id", "course_id", "owner_id", name="uq_decks_id_course_owner"),
        CheckConstraint("length(trim(name)) BETWEEN 1 AND 100", name="name_length"),
    )
    owner_id: Mapped[uuid.UUID] = _owner()
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)


class Flashcard(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "flashcards"
    __table_args__ = (
        ForeignKeyConstraint(
            ["course_id", "owner_id"],
            ["courses.id", "courses.owner_id"],
            ondelete="CASCADE",
            name="fk_flashcards_course_owner",
        ),
        ForeignKeyConstraint(
            ["deck_id", "course_id", "owner_id"],
            ["decks.id", "decks.course_id", "decks.owner_id"],
            ondelete="CASCADE",
            name="fk_flashcards_deck_course_owner",
        ),
        UniqueConstraint("id", "owner_id", name="uq_flashcards_id_owner"),
        UniqueConstraint("owner_id", "legacy_id", name="uq_flashcards_owner_legacy"),
        CheckConstraint("length(trim(question)) > 0", name="question_present"),
        CheckConstraint("length(trim(answer)) > 0", name="answer_present"),
        CheckConstraint(
            "verification_status = 'unverified' OR length(trim(source_text)) > 0",
            name="verified_requires_source",
        ),
        Index("ix_flashcards_course", "course_id"),
    )
    owner_id: Mapped[uuid.UUID] = _owner()
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    deck_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    question: Mapped[str] = mapped_column(String(5000), nullable=False)
    answer: Mapped[str] = mapped_column(String(15000), nullable=False)
    difficulty: Mapped[str] = mapped_column(DIFFICULTY, nullable=False, default="Medium")
    verification_status: Mapped[str] = mapped_column(
        VERIFICATION, nullable=False, default="unverified"
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_text: Mapped[str] = mapped_column(String(20000), nullable=False, default="")
    source_material_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("materials.id", ondelete="SET NULL")
    )
    source_chunk_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("document_chunks.id", ondelete="SET NULL")
    )
    source_locator: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    legacy_id: Mapped[str | None] = mapped_column(String(200))


class CardProgress(Base):
    __tablename__ = "card_progress"
    __table_args__ = (
        ForeignKeyConstraint(
            ["card_id", "owner_id"],
            ["flashcards.id", "flashcards.owner_id"],
            ondelete="CASCADE",
            name="fk_card_progress_card_owner",
        ),
        CheckConstraint("correct_count BETWEEN 0 AND review_count", name="counts_valid"),
    )
    card_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    owner_id: Mapped[uuid.UUID] = _owner()
    review_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    correct_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_correct: Mapped[bool | None] = mapped_column(Boolean)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StudySession(UUIDPrimaryKey, Base):
    __tablename__ = "study_sessions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["course_id", "owner_id"],
            ["courses.id", "courses.owner_id"],
            ondelete="CASCADE",
            name="fk_study_sessions_course_owner",
        ),
        UniqueConstraint("id", "owner_id", name="uq_study_sessions_id_owner"),
        CheckConstraint("card_count >= 0", name="card_count_nonnegative"),
    )
    owner_id: Mapped[uuid.UUID] = _owner()
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    scope: Mapped[str] = mapped_column(STUDY_SCOPE, nullable=False)
    card_count: Mapped[int] = mapped_column(Integer, nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class QuizAttempt(UUIDPrimaryKey, Base):
    __tablename__ = "quiz_attempts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["course_id", "owner_id"],
            ["courses.id", "courses.owner_id"],
            ondelete="CASCADE",
            name="fk_quiz_attempts_course_owner",
        ),
        UniqueConstraint("id", "owner_id", name="uq_quiz_attempts_id_owner"),
        UniqueConstraint("owner_id", "legacy_id", name="uq_quiz_attempts_owner_legacy"),
        CheckConstraint("correct_count BETWEEN 0 AND question_count", name="counts_valid"),
    )
    owner_id: Mapped[uuid.UUID] = _owner()
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
    question_count: Mapped[int] = mapped_column(Integer, nullable=False)
    correct_count: Mapped[int] = mapped_column(Integer, nullable=False)
    legacy_id: Mapped[str | None] = mapped_column(String(200))


class QuizAnswer(UUIDPrimaryKey, Base):
    __tablename__ = "quiz_answers"
    __table_args__ = (
        ForeignKeyConstraint(
            ["attempt_id", "owner_id"],
            ["quiz_attempts.id", "quiz_attempts.owner_id"],
            ondelete="CASCADE",
            name="fk_quiz_answers_attempt_owner",
        ),
        UniqueConstraint("attempt_id", "ordinal", name="uq_quiz_answers_attempt_ordinal"),
    )
    owner_id: Mapped[uuid.UUID] = _owner()
    attempt_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    card_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("flashcards.id", ondelete="SET NULL"), index=True
    )
    format: Mapped[str] = mapped_column(QUESTION_FORMAT, nullable=False)
    question: Mapped[str] = mapped_column(String(5000), nullable=False)
    expected_answer: Mapped[str] = mapped_column(String(15000), nullable=False)
    source_text: Mapped[str] = mapped_column(String(20000), nullable=False, default="")
    response: Mapped[str] = mapped_column(String(15000), nullable=False, default="")
    correct: Mapped[bool] = mapped_column(Boolean, nullable=False)


class ReviewEvent(UUIDPrimaryKey, Base):
    __tablename__ = "review_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["card_id", "owner_id"],
            ["flashcards.id", "flashcards.owner_id"],
            ondelete="CASCADE",
            name="fk_review_events_card_owner",
        ),
        UniqueConstraint("owner_id", "legacy_id", name="uq_review_events_owner_legacy"),
        Index("ix_review_events_card_reviewed", "card_id", "reviewed_at"),
        Index("ix_review_events_owner_reviewed", "owner_id", "reviewed_at"),
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    card_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    study_session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("study_sessions.id", ondelete="SET NULL")
    )
    quiz_attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("quiz_attempts.id", ondelete="SET NULL")
    )
    correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
    legacy_id: Mapped[str | None] = mapped_column(String(200))


class ProcessingJob(UUIDPrimaryKey, Base):
    __tablename__ = "processing_jobs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["material_id", "owner_id"],
            ["materials.id", "materials.owner_id"],
            ondelete="CASCADE",
            name="fk_processing_jobs_material_owner",
        ),
        Index("ix_processing_jobs_status_available", "status", "available_at"),
        Index(
            "uq_processing_jobs_active_material",
            "material_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
        CheckConstraint("attempts >= 0", name="attempts_nonnegative"),
    )
    owner_id: Mapped[uuid.UUID] = _owner()
    material_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    kind: Mapped[str] = mapped_column(JOB_KIND, nullable=False)
    status: Mapped[str] = mapped_column(JOB_STATUS, nullable=False, default="queued")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_by: Mapped[str | None] = mapped_column(String(100))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ImportBatch(UUIDPrimaryKey, Base):
    __tablename__ = "import_batches"
    __table_args__ = (
        UniqueConstraint("owner_id", "fingerprint", name="uq_import_batches_owner_fingerprint"),
    )
    owner_id: Mapped[uuid.UUID] = _owner()
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    source: Mapped[str] = mapped_column(IMPORT_SOURCE, nullable=False)
    counts: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
