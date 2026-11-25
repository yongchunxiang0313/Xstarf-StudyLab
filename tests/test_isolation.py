"""Every user-owned resource must be invisible and immutable to other users."""

import uuid

from tests.documents import pdf


def _alice_resources(alice, run_jobs) -> dict[str, str]:
    course = alice.course("Alice private course")
    note = alice.post(
        "/api/v1/materials", json={"course_id": course, "title": "Notes", "content": "Q: Secret?\nA: Alice only"}
    ).json()
    upload = alice.post(
        f"/api/v1/courses/{course}/materials/upload",
        params={"filename": "secret.pdf"},
        content=pdf([["Term: Private definition"]]),
    )
    assert upload.status_code == 201, upload.text
    run_jobs()
    card = alice.post(
        "/api/v1/flashcards",
        json={"course_id": course, "question": "Q", "answer": "A", "source": "S", "source_material_id": note["id"]},
    ).json()
    session = alice.post(
        "/api/v1/study/sessions", json={"course_id": course, "scope": "all", "card_ids": [card["id"]]}
    ).json()
    quiz = alice.post(
        "/api/v1/quizzes",
        json={"course_id": course, "answers": [{"card_id": card["id"], "response": "A", "format": "short_answer"}]},
    ).json()
    return {
        "course": course,
        "note": note["id"],
        "file": upload.json()["id"],
        "card": card["id"],
        "session": session["id"],
        "quiz": quiz["quiz"]["id"],
    }


def test_other_users_see_nothing(alice, bob, run_jobs) -> None:
    _alice_resources(alice, run_jobs)
    workspace = bob.get("/api/v1/workspace").json()
    assert workspace == {"version": 1, "courses": [], "materials": [], "cards": [], "reviews": [], "quizzes": []}
    assert bob.get("/api/v1/courses").json() == []
    analytics = bob.get("/api/v1/analytics").json()
    assert analytics["cards"] == 0 and analytics["reviews"] == 0 and analytics["quizzes_completed"] == 0
    export = bob.get("/api/v1/backup/export").json()
    assert export["courses"] == [] and export["materials"] == []
    assert bob.get("/api/v1/upload-policy").json()["usedBytes"] == 0


def test_other_users_cannot_read_or_modify(alice, bob, run_jobs) -> None:
    r = _alice_resources(alice, run_jobs)
    checks = [
        bob.put(f"/api/v1/courses/{r['course']}", json={"name": "taken"}),
        bob.delete(f"/api/v1/courses/{r['course']}"),
        bob.get(f"/api/v1/materials/{r['note']}"),
        bob.get(f"/api/v1/materials/{r['file']}"),
        bob.get(f"/api/v1/materials/{r['file']}/file"),
        bob.put(f"/api/v1/materials/{r['note']}", json={"title": "x", "content": "y"}),
        bob.delete(f"/api/v1/materials/{r['file']}"),
        bob.post(f"/api/v1/materials/{r['file']}/reprocess"),
        bob.post(f"/api/v1/materials/{r['note']}/candidates", json={"topic": "x"}),
        bob.post(f"/api/v1/courses/{r['course']}/materials/upload", params={"filename": "a.txt"}, content=b"hi"),
        bob.post("/api/v1/materials", json={"course_id": r["course"], "title": "x", "content": "y"}),
        bob.post("/api/v1/flashcards", json={"course_id": r["course"], "question": "q", "answer": "a"}),
        bob.post(f"/api/v1/flashcards/{r['card']}/verify"),
        bob.delete(f"/api/v1/flashcards/{r['card']}"),
        bob.post("/api/v1/reviews", json={"card_id": r["card"], "correct": True}),
        bob.post(f"/api/v1/study/sessions/{r['session']}/finish"),
        bob.get("/api/v1/analytics", params={"course_id": r["course"]}),
        bob.post(
            "/api/v1/quizzes",
            json={"course_id": r["course"], "answers": [{"card_id": r["card"], "response": "A", "format": "short_answer"}]},
        ),
    ]
    for response in checks:
        assert response.status_code == 404, (response.request.method, response.request.url, response.text)
    after = alice.get("/api/v1/workspace").json()
    assert len(after["courses"]) == 1 and len(after["materials"]) == 2 and len(after["cards"]) == 1
    assert after["courses"][0]["name"] == "Alice private course"
    assert alice.get(f"/api/v1/materials/{r['file']}/file").status_code == 200


def test_cannot_reference_another_users_records_from_own_course(alice, bob, run_jobs) -> None:
    r = _alice_resources(alice, run_jobs)
    own_course = bob.course()
    own_card = bob.post("/api/v1/flashcards", json={"course_id": own_course, "question": "q", "answer": "a"}).json()
    attempts = [
        bob.post(
            "/api/v1/flashcards",
            json={"course_id": own_course, "question": "q", "answer": "a", "source_material_id": r["note"]},
        ),
        bob.put(
            f"/api/v1/flashcards/{r['card']}",
            json={"course_id": own_course, "question": "q", "answer": "a"},
        ),
        bob.put(
            f"/api/v1/flashcards/{own_card['id']}",
            json={"course_id": r["course"], "question": "q", "answer": "a"},
        ),
        bob.post("/api/v1/reviews", json={"card_id": own_card["id"], "correct": True, "study_session_id": r["session"]}),
        bob.post("/api/v1/study/sessions", json={"course_id": own_course, "scope": "all", "card_ids": [r["card"]]}),
        bob.post(
            "/api/v1/quizzes",
            json={"course_id": own_course, "answers": [{"card_id": r["card"], "response": "A", "format": "short_answer"}]},
        ),
    ]
    for response in attempts:
        assert response.status_code in (404, 422), (response.request.url, response.text)
    assert alice.get("/api/v1/workspace").json()["cards"][0]["question"] == "Q"


def test_random_identifiers_are_not_found(alice) -> None:
    missing = uuid.uuid4()
    assert alice.get(f"/api/v1/materials/{missing}").status_code == 404
    assert alice.get("/api/v1/materials/not-a-uuid").status_code == 422
