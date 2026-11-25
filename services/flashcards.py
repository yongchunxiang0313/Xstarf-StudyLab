import csv
import io
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select

from infrastructure.database.models import Course, Deck, DocumentChunk, Flashcard, Material, ReviewEvent
from services.context import ServiceContext
from services.errors import InvalidInput, NotFound
from services.generation import Candidate

DIFFICULTIES = ("Easy", "Medium", "Hard")
DEFAULT_IMPORT_SOURCE = "Imported flashcard — source not supplied"
MAX_IMPORT_ROWS = 5000


@dataclass
class CardInput:
    question: str
    answer: str
    topic: str = "General"
    source: str = ""
    difficulty: str = "Medium"
    source_material_id: uuid.UUID | None = None
    source_chunk_id: uuid.UUID | None = None
    source_locator: str = ""


def _validate(card: CardInput) -> CardInput:
    question, answer = card.question.strip(), card.answer.strip()
    topic = card.topic.strip() or "General"
    if not question or not answer:
        raise InvalidInput("Flashcards need a question and an answer.")
    if len(question) > 5000 or len(answer) > 15000 or len(card.source) > 20000:
        raise InvalidInput("Flashcard text exceeds the allowed length.")
    if len(topic) > 100:
        raise InvalidInput("Topic names must be at most 100 characters.")
    if card.difficulty not in DIFFICULTIES:
        raise InvalidInput("Difficulty must be Easy, Medium, or Hard.")
    return CardInput(
        question=question,
        answer=answer,
        topic=topic,
        source=card.source.strip(),
        difficulty=card.difficulty,
        source_material_id=card.source_material_id,
        source_chunk_id=card.source_chunk_id,
        source_locator=card.source_locator.strip()[:100],
    )


def deck_for(ctx: ServiceContext, course_id: uuid.UUID, name: str) -> Deck:
    name = name.strip() or "General"
    deck = ctx.db.scalar(
        select(Deck).where(Deck.course_id == course_id, Deck.owner_id == ctx.user_id, Deck.name == name)
    )
    if deck is None:
        deck = Deck(owner_id=ctx.user_id, course_id=course_id, name=name)
        ctx.db.add(deck)
        ctx.db.flush()
    return deck


def _check_source_refs(ctx: ServiceContext, card: CardInput, course_id: uuid.UUID) -> None:
    if card.source_material_id is not None:
        material = ctx.owned(Material, card.source_material_id, "Source material")
        if material.course_id != course_id:
            raise InvalidInput("The source material belongs to a different course.")
    if card.source_chunk_id is not None:
        chunk = ctx.db.scalar(
            select(DocumentChunk).where(
                DocumentChunk.id == card.source_chunk_id, DocumentChunk.owner_id == ctx.user_id
            )
        )
        if chunk is None:
            raise NotFound("Source excerpt not found.")
        if card.source_material_id is not None and chunk.material_id != card.source_material_id:
            raise InvalidInput("The source excerpt does not belong to the source material.")


def list_cards(ctx: ServiceContext, course_id: uuid.UUID | None = None) -> list[tuple[Flashcard, str]]:
    query = (
        select(Flashcard, Deck.name)
        .join(Deck, Deck.id == Flashcard.deck_id)
        .where(Flashcard.owner_id == ctx.user_id)
    )
    if course_id is not None:
        query = query.where(Flashcard.course_id == course_id)
    rows = ctx.db.execute(query.order_by(Flashcard.created_at, Flashcard.id))
    return [(card, deck) for card, deck in rows]


def deck_name(ctx: ServiceContext, card: Flashcard) -> str:
    return ctx.db.scalar(select(Deck.name).where(Deck.id == card.deck_id, Deck.owner_id == ctx.user_id)) or ""


def create_card(
    ctx: ServiceContext,
    course_id: uuid.UUID,
    data: CardInput,
    *,
    legacy_id: str | None = None,
    created_at: datetime | None = None,
    verified: bool = False,
) -> Flashcard:
    course = ctx.owned(Course, course_id, "Course")
    data = _validate(data)
    _check_source_refs(ctx, data, course.id)
    deck = deck_for(ctx, course.id, data.topic)
    verified = verified and bool(data.source)
    card = Flashcard(
        owner_id=ctx.user_id,
        course_id=course.id,
        deck_id=deck.id,
        question=data.question,
        answer=data.answer,
        difficulty=data.difficulty,
        source_text=data.source,
        source_material_id=data.source_material_id,
        source_chunk_id=data.source_chunk_id,
        source_locator=data.source_locator,
        verification_status="verified" if verified else "unverified",
        verified_at=datetime.now(timezone.utc) if verified else None,
        legacy_id=legacy_id,
    )
    if created_at is not None:
        card.created_at = created_at
    ctx.db.add(card)
    ctx.db.flush()
    return card


def create_from_candidates(
    ctx: ServiceContext, course_id: uuid.UUID, items: list[Candidate]
) -> list[Flashcard]:
    if not items:
        raise InvalidInput("Select at least one card to add.")
    if len(items) > MAX_IMPORT_ROWS:
        raise InvalidInput(f"At most {MAX_IMPORT_ROWS} cards can be added at once.")
    return [
        create_card(
            ctx,
            course_id,
            CardInput(
                question=c.question,
                answer=c.answer,
                topic=c.topic,
                source=c.source,
                source_material_id=c.source_material_id,
                source_chunk_id=c.source_chunk_id,
                source_locator=c.source_locator,
            ),
        )
        for c in items
    ]


def update_card(ctx: ServiceContext, card_id: uuid.UUID, course_id: uuid.UUID, data: CardInput) -> Flashcard:
    """Any saved edit returns the card to unverified, as in the browser edition."""
    card = ctx.owned(Flashcard, card_id, "Flashcard")
    course = ctx.owned(Course, course_id, "Course")
    data = _validate(data)
    if course.id != card.course_id:
        data.source_material_id = None
        data.source_chunk_id = None
    else:
        data.source_material_id = data.source_material_id or card.source_material_id
        data.source_chunk_id = data.source_chunk_id or card.source_chunk_id
        if not data.source_locator:
            data.source_locator = card.source_locator
    _check_source_refs(ctx, data, course.id)
    card.course_id = course.id
    card.deck_id = deck_for(ctx, course.id, data.topic).id
    card.question = data.question
    card.answer = data.answer
    card.difficulty = data.difficulty
    card.source_text = data.source
    card.source_material_id = data.source_material_id
    card.source_chunk_id = data.source_chunk_id
    card.source_locator = data.source_locator
    card.verification_status = "unverified"
    card.verified_at = None
    ctx.db.flush()
    return card


def verify_card(ctx: ServiceContext, card_id: uuid.UUID) -> Flashcard:
    card = ctx.owned(Flashcard, card_id, "Flashcard")
    if not card.source_text.strip():
        raise InvalidInput("Add a source before verifying this card.")
    card.verification_status = "verified"
    card.verified_at = datetime.now(timezone.utc)
    ctx.db.flush()
    return card


def delete_card(ctx: ServiceContext, card_id: uuid.UUID) -> None:
    ctx.db.delete(ctx.owned(Flashcard, card_id, "Flashcard"))
    ctx.db.flush()


def card_reviews(ctx: ServiceContext, card_id: uuid.UUID) -> list[ReviewEvent]:
    card = ctx.owned(Flashcard, card_id, "Flashcard")
    return list(
        ctx.db.scalars(
            select(ReviewEvent)
            .where(ReviewEvent.card_id == card.id, ReviewEvent.owner_id == ctx.user_id)
            .order_by(ReviewEvent.reviewed_at, ReviewEvent.id)
        )
    )


def parse_import(text: str, fmt: str) -> list[CardInput]:
    """Port of the browser's ``importCards``: JSON array or CSV with a header row; question and
    answer are required, topic and source optional."""
    if fmt == "json":
        try:
            rows = json.loads(text)
        except json.JSONDecodeError as exc:
            raise InvalidInput("Invalid JSON flashcard data.") from exc
    elif fmt == "csv":
        reader = csv.DictReader(io.StringIO(text))
        if reader.fieldnames is None:
            raise InvalidInput("Invalid CSV flashcard data.")
        reader.fieldnames = [h.strip().lower() for h in reader.fieldnames]
        try:
            rows = [row for row in reader if any((v or "").strip() for v in row.values() if isinstance(v, str))]
        except csv.Error as exc:
            raise InvalidInput("Invalid CSV flashcard data.") from exc
    else:
        raise InvalidInput("Format must be json or csv.")
    if not isinstance(rows, list) or not rows:
        raise InvalidInput("Flashcard data must contain at least one card.")
    if len(rows) > MAX_IMPORT_ROWS:
        raise InvalidInput(f"At most {MAX_IMPORT_ROWS} cards can be imported at once.")
    cards: list[CardInput] = []
    for row in rows:
        if not isinstance(row, dict):
            raise InvalidInput("Each flashcard must be an object with question and answer.")
        question, answer = row.get("question"), row.get("answer")
        topic, source = row.get("topic"), row.get("source")
        if not isinstance(question, str) or not isinstance(answer, str) or not question.strip() or not answer.strip():
            raise InvalidInput("Each flashcard needs a non-empty question and answer.")
        cards.append(
            CardInput(
                question=question.strip(),
                answer=answer.strip(),
                topic=topic if isinstance(topic, str) else "General",
                source=source if isinstance(source, str) else DEFAULT_IMPORT_SOURCE,
            )
        )
    return [_validate(c) for c in cards]


def import_cards(ctx: ServiceContext, course_id: uuid.UUID, text: str, fmt: str) -> list[Flashcard]:
    ctx.owned(Course, course_id, "Course")
    return [create_card(ctx, course_id, c) for c in parse_import(text, fmt)]
