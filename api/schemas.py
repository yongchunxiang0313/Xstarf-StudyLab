"""Request bodies. Responses use the version 1 record shapes from ``services.workspace``."""

import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class Body(BaseModel):
    """Fields are accepted in camelCase (as the web app sends them) or snake_case."""

    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, populate_by_name=True)


class RegisterIn(Body):
    """Fields are validated by the service, after the registration policy is checked."""

    email: str = Field(max_length=320)
    username: str = Field(default="", max_length=30)
    password: str = Field(max_length=256)
    display_name: str = Field(default="", max_length=100)
    phone: str | None = Field(default=None, max_length=30)
    accept_terms: bool = False


class LoginIn(Body):
    """``identifier`` is an email address or username. ``email`` is the v0.2 field name."""

    identifier: str | None = Field(default=None, max_length=320)
    email: str | None = Field(default=None, max_length=320)
    password: str = Field(max_length=256)


class PasswordChangeIn(Body):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


class TokenIn(Body):
    token: str = Field(max_length=128)


class EmailIn(Body):
    email: str = Field(max_length=320)


class PasswordResetRequestIn(Body):
    identifier: str = Field(max_length=320)


class PasswordResetConfirmIn(Body):
    token: str = Field(max_length=128)
    new_password: str = Field(max_length=256)


class ProfileIn(Body):
    display_name: str = Field(max_length=100)
    username: str = Field(max_length=30)
    phone: str | None = Field(default=None, max_length=30)


class EmailChangeIn(Body):
    new_email: str = Field(max_length=320)
    password: str = Field(max_length=256)


class AccountDeleteIn(Body):
    password: str = Field(max_length=256)
    confirmation: str = Field(max_length=20)


class CourseIn(Body):
    name: str = Field(max_length=150)
    code: str = Field(default="", max_length=40)
    semester: str = Field(default="", max_length=60)
    description: str = Field(default="", max_length=2000)


class NoteIn(Body):
    course_id: uuid.UUID
    title: str = Field(max_length=300)
    content: str


class MaterialUpdateIn(Body):
    title: str = Field(max_length=300)
    content: str = ""


class CandidatesIn(Body):
    topic: str = Field(default="General", max_length=100)


class CardIn(Body):
    course_id: uuid.UUID
    question: str
    answer: str
    topic: str = "General"
    source: str = ""
    difficulty: Literal["Easy", "Medium", "Hard"] = "Medium"
    source_material_id: uuid.UUID | None = None
    source_chunk_id: uuid.UUID | None = None
    source_locator: str = Field(default="", max_length=100)


class CandidateIn(Body):
    question: str
    answer: str
    topic: str = "General"
    source: str = ""
    source_material_id: uuid.UUID | None = None
    source_chunk_id: uuid.UUID | None = None
    source_locator: str = Field(default="", max_length=100)


class CardBatchIn(Body):
    course_id: uuid.UUID
    cards: list[CandidateIn] = Field(max_length=5000)


class CardImportIn(Body):
    course_id: uuid.UUID
    format: Literal["json", "csv"]
    text: str


class StudySessionIn(Body):
    course_id: uuid.UUID
    scope: Literal["due", "all", "missed"]
    card_ids: list[uuid.UUID] = Field(max_length=2000)


class ReviewIn(Body):
    card_id: uuid.UUID
    correct: bool
    study_session_id: uuid.UUID | None = None


class QuizAnswerIn(Body):
    card_id: uuid.UUID
    response: str = Field(max_length=15000)
    format: Literal["multiple_choice", "short_answer"]


class QuizIn(Body):
    course_id: uuid.UUID
    answers: list[QuizAnswerIn] = Field(max_length=200)


class BackupImportIn(Body):
    source: Literal["browser_storage", "backup_file"]
    data: Any


class BackupRestoreIn(Body):
    confirm: Literal[True]
    data: Any


class ConfirmIn(Body):
    confirm: Literal[True]
