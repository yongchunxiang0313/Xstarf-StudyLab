from datetime import datetime, timedelta, timezone

from sqlalchemy import update

from infrastructure.database.models import CardProgress, ReviewEvent
from infrastructure.database.session import session_scope
from services.quizzes import answer_matches, normalize_answer


def _card(user, course, **fields):
    body = {"course_id": course, "question": "What is 2+2?", "answer": "Four", "topic": "Math", **fields}
    response = user.post("/api/v1/flashcards", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def test_card_editing_resets_verification_and_verify_requires_source(alice) -> None:
    course = alice.course()
    sourceless = _card(alice, course, source="")
    assert alice.post(f"/api/v1/flashcards/{sourceless['id']}/verify").status_code == 422
    card = _card(alice, course, source="Lecture 1")
    verified = alice.post(f"/api/v1/flashcards/{card['id']}/verify").json()
    assert verified["verified"] is True
    edited = alice.put(
        f"/api/v1/flashcards/{card['id']}",
        json={"course_id": course, "question": "What is 3+3?", "answer": "Six", "topic": "Arithmetic", "source": "Lecture 1"},
    ).json()
    assert edited["verified"] is False and edited["topic"] == "Arithmetic"
    assert alice.post("/api/v1/flashcards", json={"course_id": course, "question": " ", "answer": "x"}).status_code == 422


def test_flashcard_import_csv_and_json(alice) -> None:
    course = alice.course()
    csv_text = "Question,Answer,Topic\nWhat is RAM?,Memory,Hardware\n\"Comma, inside?\",\"Yes, it is\",\n"
    cards = alice.post("/api/v1/flashcards/import", json={"course_id": course, "format": "csv", "text": csv_text}).json()
    assert [(c["question"], c["answer"], c["topic"]) for c in cards] == [
        ("What is RAM?", "Memory", "Hardware"),
        ("Comma, inside?", "Yes, it is", "General"),
    ]
    assert cards[0]["source"] == "Imported flashcard — source not supplied"
    json_text = '[{"question": "Q1", "answer": "A1", "source": "Book p.4"}]'
    imported = alice.post("/api/v1/flashcards/import", json={"course_id": course, "format": "json", "text": json_text})
    assert imported.json()[0]["source"] == "Book p.4"
    bad = alice.post("/api/v1/flashcards/import", json={"course_id": course, "format": "json", "text": '[{"question": "x"}]'})
    assert bad.status_code == 422
    assert len(alice.get("/api/v1/workspace").json()["cards"]) == 3


def test_answer_normalization() -> None:
    assert normalize_answer("  O(n log n)! ") == "onlogn"
    assert answer_matches("ＦＯＵＲ", "four")
    assert answer_matches("Last-in, first-out", "last in first out")
    assert not answer_matches("", "")
    assert not answer_matches("...", "!!!")


def test_quiz_is_scored_on_the_server(alice) -> None:
    course = alice.course()
    a = _card(alice, course, question="Capital of France?", answer="Paris")
    b = _card(alice, course, question="LIFO structure?", answer="Stack")
    c = _card(alice, course, question="FIFO structure?", answer="Queue")
    response = alice.post(
        "/api/v1/quizzes",
        json={
            "course_id": course,
            "answers": [
                {"card_id": a["id"], "response": " paris ", "format": "short_answer"},
                {"card_id": b["id"], "response": "Queue", "format": "multiple_choice"},
                {"card_id": c["id"], "response": "Queue", "format": "multiple_choice"},
            ],
        },
    )
    assert response.status_code == 201, response.text
    quiz = response.json()["quiz"]
    assert [r["correct"] for r in quiz["results"]] == [True, False, True]
    assert quiz["results"][1]["answer"] == "Stack"
    assert len(response.json()["reviews"]) == 3
    analytics = alice.get("/api/v1/analytics").json()
    assert analytics["quiz_questions"] == 3 and analytics["quiz_correct"] == 2 and analytics["quiz_accuracy"] == 67
    assert analytics["mastered"] == 2 and analytics["reviews"] == 3
    dup = alice.post(
        "/api/v1/quizzes",
        json={"course_id": course, "answers": [{"card_id": a["id"], "response": "x", "format": "short_answer"}] * 2},
    )
    assert dup.status_code == 422


def test_quiz_history_survives_card_deletion(alice) -> None:
    course = alice.course()
    card = _card(alice, course)
    alice.post(
        "/api/v1/quizzes",
        json={"course_id": course, "answers": [{"card_id": card["id"], "response": "four", "format": "short_answer"}]},
    )
    assert alice.delete(f"/api/v1/flashcards/{card['id']}").status_code == 204
    quizzes = alice.get("/api/v1/workspace").json()["quizzes"]
    assert quizzes[0]["results"][0]["question"] == "What is 2+2?"
    assert quizzes[0]["results"][0]["cardId"].startswith("deleted-")


def test_study_reviews_drive_mastery_and_due_state(alice) -> None:
    course = alice.course()
    first = _card(alice, course)
    second = _card(alice, course, question="Q2", answer="A2")
    session = alice.post(
        "/api/v1/study/sessions", json={"course_id": course, "scope": "due", "card_ids": [first["id"], second["id"]]}
    ).json()
    assert alice.post("/api/v1/reviews", json={"card_id": first["id"], "correct": False, "study_session_id": session["id"]}).status_code == 201
    alice.post("/api/v1/reviews", json={"card_id": first["id"], "correct": True, "study_session_id": session["id"]})
    alice.post("/api/v1/reviews", json={"card_id": second["id"], "correct": False, "study_session_id": session["id"]})
    assert alice.post(f"/api/v1/study/sessions/{session['id']}/finish").status_code == 204

    stats = alice.get("/api/v1/analytics", params={"course_id": course}).json()
    assert stats["mastered"] == 1 and stats["due"] == 1 and stats["reviews"] == 3 and stats["mastery"] == 50
    assert stats["topics"][0]["topic"] == "Math" and stats["topics"][0]["misses"] == 2
    assert sum(day["reviews"] for day in stats["weekly"]) == 3

    with session_scope() as db:
        old = datetime.now(timezone.utc) - timedelta(hours=25)
        db.execute(update(ReviewEvent).values(reviewed_at=old))
        db.execute(update(CardProgress).values(last_reviewed_at=old))
    stats = alice.get("/api/v1/analytics", params={"course_id": course}).json()
    assert stats["due"] == 2 and stats["mastered"] == 1

    empty = alice.post("/api/v1/study/sessions", json={"course_id": course, "scope": "all", "card_ids": []})
    assert empty.status_code == 422


def test_course_deletion_cascades(alice) -> None:
    course = alice.course()
    card = _card(alice, course)
    alice.post("/api/v1/reviews", json={"card_id": card["id"], "correct": True})
    assert alice.delete(f"/api/v1/courses/{course}").status_code == 204
    workspace = alice.get("/api/v1/workspace").json()
    assert workspace["cards"] == [] and workspace["reviews"] == []
