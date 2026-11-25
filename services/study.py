"""Study sessions and review events.

Rules match the browser edition: a card is mastered when its latest review is correct, and due
when it has never been reviewed, its latest review was incorrect, or its latest correct review is
at least 24 hours old. The session queue (re-queuing missed and Hard cards) stays in the client;
the server records each decision authoritatively.
"""

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from infrastructure.database.models import CardProgress, Course, Flashcard, ReviewEvent, StudySession
from services.context import ServiceContext
from services.errors import InvalidInput

DUE_AFTER = timedelta(hours=24)
MAX_SESSION_CARDS = 2000


def is_due(progress: CardProgress | None, now: datetime) -> bool:
    if progress is None or progress.last_reviewed_at is None or not progress.last_correct:
        return True
    return now - progress.last_reviewed_at >= DUE_AFTER


def start_session(
    ctx: ServiceContext, course_id: uuid.UUID, scope: str, card_ids: list[uuid.UUID]
) -> StudySession:
    course = ctx.owned(Course, course_id, "Course")
    if scope not in ("due", "all", "missed"):
        raise InvalidInput("Unknown study scope.")
    unique = set(card_ids)
    if not unique or len(unique) > MAX_SESSION_CARDS:
        raise InvalidInput("Choose between 1 and 2000 cards to study.")
    owned = ctx.db.scalar(
        select(func.count())
        .select_from(Flashcard)
        .where(Flashcard.id.in_(unique), Flashcard.owner_id == ctx.user_id, Flashcard.course_id == course.id)
    )
    if owned != len(unique):
        raise InvalidInput("Every card in a session must belong to the selected course.")
    session = StudySession(owner_id=ctx.user_id, course_id=course.id, scope=scope, card_count=len(unique))
    ctx.db.add(session)
    ctx.db.flush()
    return session


def finish_session(ctx: ServiceContext, session_id: uuid.UUID) -> StudySession:
    session = ctx.owned(StudySession, session_id, "Study session")
    if session.ended_at is None:
        session.ended_at = datetime.now(timezone.utc)
    ctx.db.flush()
    return session


def record_review(
    ctx: ServiceContext,
    card_id: uuid.UUID,
    correct: bool,
    *,
    study_session_id: uuid.UUID | None = None,
    quiz_attempt_id: uuid.UUID | None = None,
    reviewed_at: datetime | None = None,
    legacy_id: str | None = None,
) -> ReviewEvent:
    card = ctx.owned(Flashcard, card_id, "Flashcard")
    if study_session_id is not None:
        session = ctx.owned(StudySession, study_session_id, "Study session")
        if session.course_id != card.course_id:
            raise InvalidInput("This card is not part of the study session's course.")
    event = ReviewEvent(
        owner_id=ctx.user_id,
        card_id=card.id,
        study_session_id=study_session_id,
        quiz_attempt_id=quiz_attempt_id,
        correct=correct,
        reviewed_at=reviewed_at or datetime.now(timezone.utc),
        legacy_id=legacy_id,
    )
    ctx.db.add(event)
    ctx.db.flush()
    refresh_progress(ctx, [card.id])
    return event


def reviews_for_attempt(ctx: ServiceContext, attempt_id: uuid.UUID) -> list[ReviewEvent]:
    return list(
        ctx.db.scalars(
            select(ReviewEvent)
            .where(ReviewEvent.quiz_attempt_id == attempt_id, ReviewEvent.owner_id == ctx.user_id)
            .order_by(ReviewEvent.reviewed_at, ReviewEvent.id)
        )
    )


def refresh_progress(ctx: ServiceContext, card_ids: list[uuid.UUID]) -> None:
    """Recompute card_progress from review events. The latest review wins; reviews with identical
    timestamps are ordered by id, which is arbitrary but stable."""
    if not card_ids:
        return
    latest = (
        select(
            ReviewEvent.card_id,
            ReviewEvent.correct,
            ReviewEvent.reviewed_at,
            func.row_number()
            .over(
                partition_by=ReviewEvent.card_id,
                order_by=(ReviewEvent.reviewed_at.desc(), ReviewEvent.id.desc()),
            )
            .label("rn"),
        )
        .where(ReviewEvent.card_id.in_(card_ids), ReviewEvent.owner_id == ctx.user_id)
        .subquery()
    )
    totals = dict(
        (row.card_id, (row.n, row.c))
        for row in ctx.db.execute(
            select(
                ReviewEvent.card_id,
                func.count().label("n"),
                func.count().filter(ReviewEvent.correct.is_(True)).label("c"),
            )
            .where(ReviewEvent.card_id.in_(card_ids), ReviewEvent.owner_id == ctx.user_id)
            .group_by(ReviewEvent.card_id)
        )
    )
    last = {
        row.card_id: (row.correct, row.reviewed_at)
        for row in ctx.db.execute(select(latest).where(latest.c.rn == 1))
    }
    for card_id in set(card_ids):
        n, c = totals.get(card_id, (0, 0))
        last_correct, last_at = last.get(card_id, (None, None))
        stmt = insert(CardProgress).values(
            card_id=card_id,
            owner_id=ctx.user_id,
            review_count=n,
            correct_count=c,
            last_correct=last_correct,
            last_reviewed_at=last_at,
        )
        ctx.db.execute(
            stmt.on_conflict_do_update(
                index_elements=[CardProgress.card_id],
                set_={
                    "review_count": stmt.excluded.review_count,
                    "correct_count": stmt.excluded.correct_count,
                    "last_correct": stmt.excluded.last_correct,
                    "last_reviewed_at": stmt.excluded.last_reviewed_at,
                },
            )
        )
