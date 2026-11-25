import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Response

from api.deps import Auth, get_auth, unit_of_work
from api.schemas import CardBatchIn, CardImportIn, CardIn, QuizIn, ReviewIn, StudySessionIn
from services import analytics, flashcards, quizzes, study
from services.context import ServiceContext
from services.flashcards import CardInput
from services.generation import Candidate
from services.workspace import card_out, quiz_out, review_out

router = APIRouter(prefix="/api/v1", tags=["flashcards", "study", "quizzes"])


def _card_input(body: CardIn) -> CardInput:
    return CardInput(**body.model_dump(exclude={"course_id"}))


def _out(ctx: ServiceContext, card: Any) -> dict[str, Any]:
    return card_out(card, flashcards.deck_name(ctx, card))


@router.post("/flashcards", status_code=201)
def create_card(body: CardIn, auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        return _out(ctx, flashcards.create_card(ctx, body.course_id, _card_input(body)))


@router.post("/flashcards/batch", status_code=201)
def create_batch(body: CardBatchIn, auth: Auth = Depends(get_auth)) -> list[dict[str, Any]]:
    items = [Candidate(**c.model_dump()) for c in body.cards]
    with unit_of_work(auth) as ctx:
        return [_out(ctx, c) for c in flashcards.create_from_candidates(ctx, body.course_id, items)]


@router.post("/flashcards/import", status_code=201)
def import_cards(body: CardImportIn, auth: Auth = Depends(get_auth)) -> list[dict[str, Any]]:
    with unit_of_work(auth) as ctx:
        return [_out(ctx, c) for c in flashcards.import_cards(ctx, body.course_id, body.text, body.format)]


@router.put("/flashcards/{card_id}")
def update_card(card_id: uuid.UUID, body: CardIn, auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        return _out(ctx, flashcards.update_card(ctx, card_id, body.course_id, _card_input(body)))


@router.post("/flashcards/{card_id}/verify")
def verify_card(card_id: uuid.UUID, auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        return _out(ctx, flashcards.verify_card(ctx, card_id))


@router.delete("/flashcards/{card_id}", status_code=204)
def delete_card(card_id: uuid.UUID, auth: Auth = Depends(get_auth)) -> Response:
    with unit_of_work(auth) as ctx:
        flashcards.delete_card(ctx, card_id)
    return Response(status_code=204)


@router.post("/study/sessions", status_code=201)
def start_session(body: StudySessionIn, auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        session = study.start_session(ctx, body.course_id, body.scope, body.card_ids)
        return {"id": str(session.id)}


@router.post("/study/sessions/{session_id}/finish", status_code=204)
def finish_session(session_id: uuid.UUID, auth: Auth = Depends(get_auth)) -> Response:
    with unit_of_work(auth) as ctx:
        study.finish_session(ctx, session_id)
    return Response(status_code=204)


@router.post("/reviews", status_code=201)
def record_review(body: ReviewIn, auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        return review_out(
            study.record_review(ctx, body.card_id, body.correct, study_session_id=body.study_session_id)
        )


@router.post("/quizzes", status_code=201)
def submit_quiz(body: QuizIn, auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    answers = [quizzes.AnswerInput(card_id=a.card_id, response=a.response, format=a.format) for a in body.answers]
    with unit_of_work(auth) as ctx:
        attempt = quizzes.submit_attempt(ctx, body.course_id, answers)
        reviews = study.reviews_for_attempt(ctx, attempt.id)
        return {
            "quiz": quiz_out(attempt, quizzes.attempt_answers(ctx, [attempt.id])[attempt.id]),
            "reviews": [review_out(r) for r in reviews],
        }


@router.get("/analytics")
def get_analytics(
    course_id: uuid.UUID | None = None,
    tz_offset_minutes: int = Query(default=0, ge=-840, le=840),
    auth: Auth = Depends(get_auth),
) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        return analytics.summary(ctx, course_id, tz_offset_minutes)
