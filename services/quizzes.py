"""Quiz scoring.

Scoring is deterministic and identical to the browser edition: a response is correct when, after
lowercasing, Unicode NFKC normalization, and removing every character that is not a letter or
digit, it is non-empty and equal to the saved answer. There is no semantic matching or partial
credit; alternative wordings of a correct short answer are marked incorrect.
"""

import unicodedata
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select

from infrastructure.database.models import Course, Flashcard, QuizAnswer, QuizAttempt
from services.context import ServiceContext
from services.errors import InvalidInput
from services.study import record_review

MAX_QUESTIONS = 200


def normalize_answer(value: str) -> str:
    value = unicodedata.normalize("NFKC", value.lower())
    return "".join(ch for ch in value if unicodedata.category(ch)[0] in ("L", "N"))


def answer_matches(response: str, answer: str) -> bool:
    normalized = normalize_answer(response)
    return len(normalized) > 0 and normalized == normalize_answer(answer)


@dataclass
class AnswerInput:
    card_id: uuid.UUID
    response: str
    format: str


def submit_attempt(ctx: ServiceContext, course_id: uuid.UUID, answers: list[AnswerInput]) -> QuizAttempt:
    course = ctx.owned(Course, course_id, "Course")
    if not 1 <= len(answers) <= MAX_QUESTIONS:
        raise InvalidInput(f"A quiz must have between 1 and {MAX_QUESTIONS} questions.")
    ids = [a.card_id for a in answers]
    if len(set(ids)) != len(ids):
        raise InvalidInput("Each card can appear only once in a quiz.")
    cards = {
        c.id: c
        for c in ctx.db.scalars(
            select(Flashcard).where(
                Flashcard.id.in_(ids), Flashcard.owner_id == ctx.user_id, Flashcard.course_id == course.id
            )
        )
    }
    if len(cards) != len(ids):
        raise InvalidInput("Every quiz question must come from the selected course.")
    for a in answers:
        if a.format not in ("multiple_choice", "short_answer"):
            raise InvalidInput("Unknown question format.")
        if len(a.response) > 15000:
            raise InvalidInput("Answers must be at most 15,000 characters.")
    results = [(a, cards[a.card_id], answer_matches(a.response, cards[a.card_id].answer)) for a in answers]
    attempt = QuizAttempt(
        owner_id=ctx.user_id,
        course_id=course.id,
        completed_at=datetime.now(timezone.utc),
        question_count=len(results),
        correct_count=sum(1 for _, _, ok in results if ok),
    )
    ctx.db.add(attempt)
    ctx.db.flush()
    for ordinal, (a, card, ok) in enumerate(results):
        ctx.db.add(
            QuizAnswer(
                owner_id=ctx.user_id,
                attempt_id=attempt.id,
                ordinal=ordinal,
                card_id=card.id,
                format=a.format,
                question=card.question,
                expected_answer=card.answer,
                source_text=card.source_text,
                response=a.response,
                correct=ok,
            )
        )
        record_review(ctx, card.id, ok, quiz_attempt_id=attempt.id)
    ctx.db.flush()
    return attempt


def attempt_answers(ctx: ServiceContext, attempt_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[QuizAnswer]]:
    grouped: dict[uuid.UUID, list[QuizAnswer]] = {i: [] for i in attempt_ids}
    if not attempt_ids:
        return grouped
    for row in ctx.db.scalars(
        select(QuizAnswer)
        .where(QuizAnswer.attempt_id.in_(attempt_ids), QuizAnswer.owner_id == ctx.user_id)
        .order_by(QuizAnswer.attempt_id, QuizAnswer.ordinal)
    ):
        grouped[row.attempt_id].append(row)
    return grouped


def list_attempts(ctx: ServiceContext) -> list[QuizAttempt]:
    return list(
        ctx.db.scalars(
            select(QuizAttempt)
            .where(QuizAttempt.owner_id == ctx.user_id)
            .order_by(QuizAttempt.completed_at, QuizAttempt.id)
        )
    )
