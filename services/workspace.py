"""The signed-in user's workspace in the version 1 document shape used by the web app.

Mutation endpoints return single records through the same serializers, so the browser keeps one
data shape for both editions.
"""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select

from infrastructure.database.models import (
    Course,
    DocumentChunk,
    Flashcard,
    Material,
    QuizAnswer,
    QuizAttempt,
    ReviewEvent,
)
from services import courses, flashcards, materials, quizzes
from services.context import ServiceContext


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def course_out(c: Course) -> dict[str, Any]:
    return {
        "id": str(c.id),
        "name": c.name,
        "code": c.code,
        "semester": c.semester,
        "description": c.description,
        "demo": c.is_demo,
    }


def material_text(ctx: ServiceContext, material: Material) -> str:
    rows = ctx.db.scalars(
        select(DocumentChunk.text)
        .where(DocumentChunk.material_id == material.id, DocumentChunk.owner_id == ctx.user_id)
        .order_by(DocumentChunk.ordinal)
    )
    return "\n\n".join(rows)


def material_out(m: Material, content: str | None = None) -> dict[str, Any]:
    return {
        "id": str(m.id),
        "courseId": str(m.course_id),
        "title": m.title,
        "content": m.content if m.kind == "note" else (content or ""),
        "createdAt": iso(m.created_at),
        "kind": m.kind,
        "fileName": m.original_filename,
        "mediaType": m.media_type,
        "sizeBytes": m.size_bytes,
        "status": m.extraction_status,
        "statusMessage": m.extraction_error,
        "extractedChars": m.extracted_chars,
        "pageCount": m.page_count,
    }


def card_out(card: Flashcard, topic: str) -> dict[str, Any]:
    return {
        "id": str(card.id),
        "courseId": str(card.course_id),
        "question": card.question,
        "answer": card.answer,
        "topic": topic,
        "source": card.source_text,
        "verified": card.verification_status == "verified",
        "difficulty": card.difficulty,
        "createdAt": iso(card.created_at),
        "sourceMaterialId": str(card.source_material_id) if card.source_material_id else None,
        "sourceLocator": card.source_locator,
    }


def review_out(r: ReviewEvent) -> dict[str, Any]:
    return {"id": str(r.id), "cardId": str(r.card_id), "correct": r.correct, "date": iso(r.reviewed_at)}


def quiz_out(a: QuizAttempt, answers: list[QuizAnswer]) -> dict[str, Any]:
    return {
        "id": str(a.id),
        "courseId": str(a.course_id),
        "date": iso(a.completed_at),
        "results": [
            {
                "cardId": str(x.card_id) if x.card_id else f"deleted-{x.id}",
                "question": x.question,
                "answer": x.expected_answer,
                "source": x.source_text,
                "response": x.response,
                "correct": x.correct,
            }
            for x in answers
        ],
    }


def workspace(ctx: ServiceContext, *, include_file_text: bool = False) -> dict[str, Any]:
    reviews = ctx.db.scalars(
        select(ReviewEvent)
        .where(ReviewEvent.owner_id == ctx.user_id)
        .order_by(ReviewEvent.reviewed_at, ReviewEvent.id)
    )
    attempts = quizzes.list_attempts(ctx)
    answers = quizzes.attempt_answers(ctx, [a.id for a in attempts])
    return {
        "version": 1,
        "courses": [course_out(c) for c in courses.list_courses(ctx)],
        "materials": [
            material_out(m, material_text(ctx, m) if include_file_text and m.kind == "file" else None)
            for m in materials.list_materials(ctx)
        ],
        "cards": [card_out(card, topic) for card, topic in flashcards.list_cards(ctx)],
        "reviews": [review_out(r) for r in reviews],
        "quizzes": [quiz_out(a, answers[a.id]) for a in attempts],
    }
