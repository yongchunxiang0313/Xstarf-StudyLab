import copy

from tests.documents import pdf


def browser_data() -> dict:
    """A workspace in the browser edition's localStorage shape."""
    return {
        "version": 1,
        "courses": [
            {"id": "c-1", "name": "Algorithms", "code": "CS 1", "semester": "Fall", "description": "", "demo": False},
            {"id": "demo-algorithms", "name": "Demo", "code": "", "semester": "", "description": "", "demo": True},
        ],
        "materials": [
            {"id": "m-1", "courseId": "c-1", "title": "Notes", "content": "Q: What?\nA: That", "createdAt": "2026-11-01T10:00:00.000Z"}
        ],
        "cards": [
            {
                "id": "k-1", "courseId": "c-1", "question": "What?", "answer": "That", "topic": "Basics",
                "source": "Notes", "verified": True, "difficulty": "Easy", "createdAt": "2026-11-01T10:00:00.000Z",
            },
            {
                "id": "k-2", "courseId": "c-1", "question": "Why?", "answer": "Because", "topic": "Basics",
                "source": "", "verified": True, "difficulty": "Hard", "createdAt": "2026-11-01T10:00:00.000Z",
            },
            {
                "id": "demo-card-1", "courseId": "demo-algorithms", "question": "Demo?", "answer": "Yes",
                "topic": "Demo", "source": "Demo", "verified": False, "difficulty": "Medium", "createdAt": "",
            },
        ],
        "reviews": [
            {"id": "r-1", "cardId": "k-1", "correct": False, "date": "2026-11-02T10:00:00.000Z"},
            {"id": "r-2", "cardId": "k-1", "correct": True, "date": "2026-11-03T10:00:00.000Z"},
        ],
        "quizzes": [
            {
                "id": "q-1", "courseId": "c-1", "date": "2026-11-03T11:00:00.000Z",
                "results": [{"cardId": "k-1", "question": "What?", "answer": "That", "source": "Notes", "response": "that", "correct": True}],
            }
        ],
    }


def test_browser_migration_imports_everything_once(alice) -> None:
    response = alice.post("/api/v1/backup/import", json={"source": "browser_storage", "data": browser_data()})
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert result["created"] == {"courses": 2, "materials": 1, "cards": 3, "reviews": 2, "quizzes": 1}
    assert result["verification_reset"] == 1
    workspace = response.json()["workspace"]
    cards = {c["question"]: c for c in workspace["cards"]}
    assert cards["What?"]["verified"] is True and cards["Why?"]["verified"] is False
    assert cards["What?"]["difficulty"] == "Easy"
    assert [c["demo"] for c in workspace["courses"]] == [False, True] or [c["demo"] for c in workspace["courses"]] == [True, False]
    assert workspace["reviews"][-1]["date"] == "2026-11-03T10:00:00.000Z"
    stats = alice.get("/api/v1/analytics").json()
    assert stats["mastered"] == 1 and stats["quizzes_completed"] == 1

    again = alice.post("/api/v1/backup/import", json={"source": "browser_storage", "data": browser_data()})
    assert again.status_code == 409

    changed = browser_data()
    changed["cards"].append(
        {
            "id": "k-3", "courseId": "c-1", "question": "New?", "answer": "Card", "topic": "Basics",
            "source": "", "verified": False, "difficulty": "Medium", "createdAt": "2026-11-04T10:00:00.000Z",
        }
    )
    overlap = alice.post("/api/v1/backup/import", json={"source": "browser_storage", "data": changed}).json()["result"]
    assert overlap["created"] == {"courses": 0, "materials": 0, "cards": 1, "reviews": 0, "quizzes": 0}
    assert len(alice.get("/api/v1/workspace").json()["cards"]) == 4


def test_imports_are_per_user(alice, bob) -> None:
    assert alice.post("/api/v1/backup/import", json={"source": "browser_storage", "data": browser_data()}).status_code == 200
    bob_import = bob.post("/api/v1/backup/import", json={"source": "browser_storage", "data": browser_data()})
    assert bob_import.status_code == 200
    assert bob_import.json()["result"]["created"]["cards"] == 3
    assert len(alice.get("/api/v1/workspace").json()["cards"]) == 3


def test_invalid_backups_are_rejected_without_changes(alice) -> None:
    alice.course("Existing")
    cases = []
    wrong_version = browser_data()
    wrong_version["version"] = 2
    cases.append(wrong_version)
    missing_course = browser_data()
    missing_course["cards"][0]["courseId"] = "nope"
    cases.append(missing_course)
    missing_card = browser_data()
    missing_card["reviews"][0]["cardId"] = "nope"
    cases.append(missing_card)
    duplicate = browser_data()
    duplicate["cards"].append(copy.deepcopy(duplicate["cards"][0]))
    cases.append(duplicate)
    bad_date = browser_data()
    bad_date["reviews"][0]["date"] = "yesterday"
    cases.append(bad_date)
    bad_difficulty = browser_data()
    bad_difficulty["cards"][0]["difficulty"] = "Impossible"
    cases.append(bad_difficulty)
    cases.extend([[], "text", {"version": 1}])
    for data in cases:
        response = alice.post("/api/v1/backup/restore", json={"confirm": True, "data": data})
        assert response.status_code == 422, (data if not isinstance(data, dict) else "case", response.text)
        response = alice.post("/api/v1/backup/import", json={"source": "backup_file", "data": data})
        assert response.status_code == 422
    workspace = alice.get("/api/v1/workspace").json()
    assert [c["name"] for c in workspace["courses"]] == ["Existing"] and workspace["cards"] == []


def test_export_round_trips_between_accounts_and_into_browser_format(alice, bob, run_jobs) -> None:
    alice.post("/api/v1/backup/import", json={"source": "browser_storage", "data": browser_data()})
    course = alice.get("/api/v1/courses").json()[0]["id"]
    alice.post(f"/api/v1/courses/{course}/materials/upload", params={"filename": "l.pdf"}, content=pdf([["Term: Def"]]))
    run_jobs()
    export = alice.get("/api/v1/backup/export")
    assert export.status_code == 200
    assert export.headers["content-disposition"].startswith("attachment;")
    data = export.json()
    assert data["version"] == 1 and "exportedAt" in data
    file_material = next(m for m in data["materials"] if m["kind"] == "file")
    assert "Term: Def" in file_material["content"]

    result = bob.post("/api/v1/backup/import", json={"source": "backup_file", "data": data}).json()["result"]
    assert result["created"] == {"courses": 2, "materials": 2, "cards": 3, "reviews": 2, "quizzes": 1}
    bob_ws = bob.get("/api/v1/workspace").json()
    assert sorted(c["question"] for c in bob_ws["cards"]) == sorted(c["question"] for c in data["cards"])
    assert all(m["kind"] == "note" for m in bob_ws["materials"])

    reimport = alice.post("/api/v1/backup/import", json={"source": "backup_file", "data": data}).json()["result"]
    assert sum(reimport["created"].values()) == 0


def test_restore_replaces_workspace(alice) -> None:
    alice.course("To be replaced")
    no_confirm = alice.post("/api/v1/backup/restore", json={"data": browser_data()})
    assert no_confirm.status_code == 422
    restored = alice.post("/api/v1/backup/restore", json={"confirm": True, "data": browser_data()})
    assert restored.status_code == 200
    names = sorted(c["name"] for c in alice.get("/api/v1/workspace").json()["courses"])
    assert names == ["Algorithms", "Demo"]
    again = alice.post("/api/v1/backup/restore", json={"confirm": True, "data": browser_data()})
    assert again.status_code == 200


def test_demo_course_and_reset(alice) -> None:
    added = alice.post("/api/v1/workspace/demo")
    assert added.status_code == 201
    workspace = added.json()
    assert len(workspace["courses"]) == 1 and workspace["courses"][0]["demo"] is True
    assert len(workspace["cards"]) == 15 and not any(c["verified"] for c in workspace["cards"])
    assert alice.post("/api/v1/workspace/demo").status_code == 409

    browser = {"version": 1, "courses": [workspace_course_as_browser()], "materials": [], "cards": [], "reviews": [], "quizzes": []}
    result = alice.post("/api/v1/backup/import", json={"source": "browser_storage", "data": browser}).json()["result"]
    assert result["created"]["courses"] == 0

    assert alice.delete("/api/v1/workspace/demo").status_code == 204
    assert alice.get("/api/v1/workspace").json()["courses"] == []
    assert alice.delete("/api/v1/workspace/demo").status_code == 404

    alice.course("Something")
    assert alice.post("/api/v1/workspace/reset", json={}).status_code == 422
    assert alice.post("/api/v1/workspace/reset", json={"confirm": True}).status_code == 204
    assert alice.get("/api/v1/workspace").json()["courses"] == []


def workspace_course_as_browser() -> dict:
    return {"id": "demo-algorithms", "name": "Demo", "code": "", "semester": "", "description": "", "demo": True}


def test_oversized_request_bodies_rejected(alice) -> None:
    from infrastructure.config import get_settings

    limit = max(get_settings().max_upload_bytes, get_settings().max_backup_bytes)
    response = alice.post(
        "/api/v1/backup/import",
        content=b"x" * (limit + 512 * 1024),
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 413
