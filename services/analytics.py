"""Learning analytics derived only from recorded cards, reviews, and quiz attempts."""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select

from infrastructure.database.models import CardProgress, Course, Deck, Flashcard, QuizAttempt, ReviewEvent
from services.context import ServiceContext
from services.study import is_due


def percent(correct: int, total: int) -> int:
    return round(correct * 100 / total) if total else 0


def summary(ctx: ServiceContext, course_id: uuid.UUID | None = None, tz_offset_minutes: int = 0) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    if course_id is not None:
        ctx.owned(Course, course_id, "Course")
    card_query = (
        select(Flashcard.id, Flashcard.course_id, Flashcard.difficulty, Deck.name, CardProgress)
        .join(Deck, Deck.id == Flashcard.deck_id)
        .outerjoin(CardProgress, CardProgress.card_id == Flashcard.id)
        .where(Flashcard.owner_id == ctx.user_id)
    )
    if course_id is not None:
        card_query = card_query.where(Flashcard.course_id == course_id)
    cards = ctx.db.execute(card_query).all()

    courses = list(
        ctx.db.scalars(
            select(Course)
            .where(Course.owner_id == ctx.user_id, *( [Course.id == course_id] if course_id else []))
            .order_by(Course.created_at)
        )
    )
    mastered_ids = {row.id for row in cards if row.CardProgress is not None and row.CardProgress.last_correct}
    due = sum(1 for row in cards if is_due(row.CardProgress, now))

    review_filter = [ReviewEvent.owner_id == ctx.user_id]
    if course_id is not None:
        review_filter.append(ReviewEvent.card_id.in_([row.id for row in cards] or [uuid.uuid4()]))
    review_total = ctx.db.scalar(select(func.count()).select_from(ReviewEvent).where(*review_filter)) or 0
    misses = dict(
        ctx.db.execute(
            select(ReviewEvent.card_id, func.count())
            .where(*review_filter, ReviewEvent.correct.is_(False))
            .group_by(ReviewEvent.card_id)
        ).all()
    )

    quiz_filter = [QuizAttempt.owner_id == ctx.user_id]
    if course_id is not None:
        quiz_filter.append(QuizAttempt.course_id == course_id)
    quiz_count, quiz_questions, quiz_correct = ctx.db.execute(
        select(
            func.count(),
            func.coalesce(func.sum(QuizAttempt.question_count), 0),
            func.coalesce(func.sum(QuizAttempt.correct_count), 0),
        ).where(*quiz_filter)
    ).one()

    per_course = []
    for course in courses:
        ids = [row.id for row in cards if row.course_id == course.id]
        learned = sum(1 for i in ids if i in mastered_ids)
        per_course.append(
            {"course_id": str(course.id), "cards": len(ids), "learned": learned, "mastery": percent(learned, len(ids))}
        )

    topics: dict[str, dict[str, int]] = {}
    for row in cards:
        t = topics.setdefault(row.name, {"total": 0, "hard": 0, "misses": 0, "learned": 0})
        t["total"] += 1
        t["hard"] += row.difficulty == "Hard"
        t["misses"] += misses.get(row.id, 0)
        t["learned"] += row.id in mastered_ids
    topic_rows = sorted(
        (
            {"topic": name, **v, "mastery": percent(v["learned"], v["total"])}
            for name, v in topics.items()
        ),
        key=lambda t: (-t["misses"], -t["hard"]),
    )

    offset = timedelta(minutes=tz_offset_minutes)
    today = (now + offset).date()
    first_day = today - timedelta(days=6)
    start_utc = datetime.combine(first_day, datetime.min.time(), tzinfo=timezone.utc) - offset
    weekly = {first_day + timedelta(days=i): 0 for i in range(7)}
    for (reviewed_at,) in ctx.db.execute(
        select(ReviewEvent.reviewed_at).where(*review_filter, ReviewEvent.reviewed_at >= start_utc)
    ):
        day = (reviewed_at + offset).date()
        if day in weekly:
            weekly[day] += 1

    return {
        "courses": len(courses),
        "cards": len(cards),
        "due": due,
        "mastered": len(mastered_ids),
        "mastery": percent(len(mastered_ids), len(cards)),
        "reviews": review_total,
        "quizzes_completed": quiz_count,
        "quiz_questions": quiz_questions,
        "quiz_correct": quiz_correct,
        "quiz_accuracy": percent(quiz_correct, quiz_questions),
        "per_course": per_course,
        "topics": topic_rows,
        "weekly": [{"date": d.isoformat(), "reviews": n} for d, n in weekly.items()],
    }
