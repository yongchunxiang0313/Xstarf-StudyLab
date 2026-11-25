from sqlalchemy import select

from api.deps import get_storage
from infrastructure.database.models import Material
from infrastructure.database.session import session_scope
from tests import documents

NOTES = "Q: What is a stack?\nA: A LIFO collection\n\nHash table: Key-value store with average O(1) lookup\n"


def _upload(user, course: str, filename: str, body: bytes, **params):
    return user.post(
        f"/api/v1/courses/{course}/materials/upload", params={"filename": filename, **params}, content=body
    )


def _material(user, material_id: str) -> dict:
    return user.get(f"/api/v1/materials/{material_id}").json()


def test_note_extraction_matches_browser_rules(alice) -> None:
    course = alice.course()
    note = alice.post("/api/v1/materials", json={"course_id": course, "title": "Week 1", "content": NOTES})
    assert note.status_code == 201
    material_id = note.json()["id"]
    candidates = alice.post(f"/api/v1/materials/{material_id}/candidates", json={"topic": "Data structures"}).json()
    assert [(c["question"], c["answer"]) for c in candidates] == [
        ("What is a stack?", "A LIFO collection"),
        ("What is Hash table?", "Key-value store with average O(1) lookup"),
    ]
    assert all(c["sourceMaterialId"] == material_id and c["sourceChunkId"] for c in candidates)
    assert candidates[0]["source"] == "Q: What is a stack?\nA: A LIFO collection"
    created = alice.post("/api/v1/flashcards/batch", json={"course_id": course, "cards": candidates})
    assert created.status_code == 201
    cards = created.json()
    assert all(not c["verified"] and c["topic"] == "Data structures" for c in cards)
    assert cards[0]["sourceLocator"].startswith("Week 1")


def test_text_pdf_docx_pptx_uploads_are_extracted(alice, run_jobs) -> None:
    course = alice.course()
    uploads = {
        "notes.txt": NOTES.encode(),
        "notes.md": b"# Heading\n\nTerm: Definition\n",
        "lecture.pdf": documents.pdf([["Q: What is TCP?", "A: A reliable transport protocol"], ["Latency: Delay"]]),
        "handout.docx": documents.docx(["Q: What is DNS?", "A: Name resolution", "Router: Forwards packets"]),
        "slides.pptx": documents.pptx([["Q: What is HTTP?", "A: Hypertext transfer"], ["Cache: Fast storage"]]),
    }
    ids = {}
    for name, body in uploads.items():
        response = _upload(alice, course, name, body)
        assert response.status_code == 201, (name, response.text)
        material = response.json()
        assert material["status"] == "pending" and material["kind"] == "file" and material["fileName"] == name
        ids[name] = material["id"]
    assert run_jobs() == len(uploads)

    for name, material_id in ids.items():
        detail = _material(alice, material_id)
        assert detail["material"]["status"] == "succeeded", (name, detail["material"])
        assert detail["chunks"], name
    pdf = _material(alice, ids["lecture.pdf"])
    assert pdf["material"]["pageCount"] == 2
    assert [c["locator"] for c in pdf["chunks"]] == ["page 1", "page 2"]
    pdf_cards = alice.post(f"/api/v1/materials/{ids['lecture.pdf']}/candidates", json={"topic": "Net"}).json()
    assert ("What is TCP?", "A reliable transport protocol") in [(c["question"], c["answer"]) for c in pdf_cards]
    assert ("What is Latency?", "Delay") in [(c["question"], c["answer"]) for c in pdf_cards]
    docx_cards = alice.post(f"/api/v1/materials/{ids['handout.docx']}/candidates", json={}).json()
    assert ("What is DNS?", "Name resolution") in [(c["question"], c["answer"]) for c in docx_cards]
    pptx = _material(alice, ids["slides.pptx"])
    assert [c["locator"] for c in pptx["chunks"]] == ["slide 1", "slide 2"]
    assert pptx["material"]["pageCount"] == 2


def test_scanned_pdf_reports_missing_ocr(alice, run_jobs) -> None:
    course = alice.course()
    material = _upload(alice, course, "scan.pdf", documents.blank_pdf()).json()
    run_jobs()
    detail = _material(alice, material["id"])["material"]
    assert detail["status"] == "succeeded"
    assert "OCR" in detail["statusMessage"]
    assert detail["extractedChars"] == 0
    assert alice.get("/api/v1/upload-policy").json()["ocr"] is False


def test_upload_validation(alice) -> None:
    course = alice.course()
    assert _upload(alice, course, "malware.exe", b"MZ...").status_code == 415
    assert _upload(alice, course, "page.html", b"<script>alert(1)</script>").status_code == 415
    assert _upload(alice, course, "fake.pdf", b"not a pdf at all").status_code == 422
    assert _upload(alice, course, "fake.docx", b"PK\x03\x04garbage").status_code == 422
    assert _upload(alice, course, "binary.txt", b"abc\x00def").status_code == 422
    assert _upload(alice, course, "empty.txt", b"").status_code == 422
    assert alice.get("/api/v1/workspace").json()["materials"] == []
    assert _storage_files() == []


def test_upload_size_limit_and_quota(alice, monkeypatch) -> None:
    from infrastructure.config import get_settings

    settings = get_settings()
    course = alice.course()
    monkeypatch.setattr(settings, "max_upload_bytes", 2048)
    too_big = _upload(alice, course, "big.txt", b"a" * 4096)
    assert too_big.status_code == 413
    monkeypatch.setattr(settings, "user_storage_quota_bytes", 3000)
    assert _upload(alice, course, "one.txt", b"a" * 2000).status_code == 201
    over = _upload(alice, course, "two.txt", b"a" * 2000)
    assert over.status_code == 413 and over.json()["error"]["code"] == "quota_exceeded"
    assert len(_storage_files()) == 1


def test_filenames_are_sanitized_and_storage_keys_random(alice, run_jobs) -> None:
    course = alice.course()
    response = _upload(alice, course, "../../etc/pass\x00wd<script>.txt", b"Term: Definition")
    assert response.status_code == 201, response.text
    material = response.json()
    assert "/" not in material["fileName"] and "\x00" not in material["fileName"] and "<" not in material["fileName"]
    with session_scope() as db:
        key = db.scalar(select(Material.storage_key).where(Material.original_filename == material["fileName"]))
    assert material["fileName"] not in key and ".." not in key


def test_original_download_is_an_inert_attachment(alice) -> None:
    course = alice.course()
    body = b"Term: <b>definition</b>"
    material = _upload(alice, course, "notes é.txt", body).json()
    download = alice.get(f"/api/v1/materials/{material['id']}/file")
    assert download.status_code == 200
    assert download.content == body
    assert download.headers["content-type"] == "application/octet-stream"
    assert download.headers["content-disposition"].startswith("attachment;")
    assert "filename*=UTF-8''notes%20%C3%A9.txt" in download.headers["content-disposition"]
    assert download.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in download.headers["content-security-policy"]


def test_rejected_documents_fail_without_crashing(alice, run_jobs) -> None:
    course = alice.course()
    doctype = documents.docx(
        [],
        document_xml='<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e "boom">]><x>&e;</x>',
    )
    bad = [
        _upload(alice, course, "entity.docx", doctype).json()["id"],
        _upload(alice, course, "bomb.docx", documents.zip_bomb_docx()).json()["id"],
        _upload(alice, course, "latin1.txt", "café".encode("latin-1")).json()["id"],
    ]
    run_jobs()
    for material_id in bad:
        detail = _material(alice, material_id)
        assert detail["material"]["status"] == "failed", detail
        assert detail["material"]["statusMessage"]
        assert detail["chunks"] == []
    reprocessed = alice.post(f"/api/v1/materials/{bad[0]}/reprocess").json()
    assert reprocessed["status"] == "pending"


def test_deleting_materials_and_courses_removes_stored_files(alice, run_jobs) -> None:
    course = alice.course()
    first = _upload(alice, course, "a.txt", b"Term: A").json()
    _upload(alice, course, "b.txt", b"Term: B")
    assert len(_storage_files()) == 2
    assert alice.delete(f"/api/v1/materials/{first['id']}").status_code == 204
    assert len(_storage_files()) == 1
    assert alice.delete(f"/api/v1/courses/{course}").status_code == 204
    assert _storage_files() == []
    run_jobs()


def test_note_limits_and_editing(alice) -> None:
    course = alice.course()
    note = alice.post("/api/v1/materials", json={"course_id": course, "title": "N", "content": "Term: One"}).json()
    updated = alice.put(f"/api/v1/materials/{note['id']}", json={"title": "N2", "content": "Term: Two"}).json()
    assert updated["title"] == "N2" and updated["content"] == "Term: Two"
    chunks = _material(alice, note["id"])["chunks"]
    assert [c["text"] for c in chunks] == ["Term: Two"]
    empty = alice.post("/api/v1/materials", json={"course_id": course, "title": "E", "content": "   "})
    assert empty.status_code == 422


def _storage_files() -> list[str]:
    root = get_storage().root
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and ".tmp" not in p.parts)


def test_verify_storage_reports_missing_changed_and_unreferenced_files(alice) -> None:
    from api.cli import verify_storage

    course = alice.course()
    first = _upload(alice, course, "a.txt", b"first file").json()["id"]
    second = _upload(alice, course, "b.txt", b"second file").json()["id"]
    report = verify_storage()
    assert report["consistent"] and report["files_verified"] == 2 == report["files_referenced"]
    assert report["rows"]["materials"] == 2 and not report["files_unreferenced"]

    storage = get_storage()
    with session_scope() as db:
        keys = {str(m.id): m.storage_key for m in db.scalars(select(Material))}
    first_key, second_key = keys[first], keys[second]
    storage.local_path(first_key).write_bytes(b"tampered!!")
    storage.local_path(second_key).unlink()
    stray = storage.root / first_key.split("/")[0] / "00" / ("x" * 43)
    stray.parent.mkdir(parents=True, exist_ok=True)
    stray.write_bytes(b"orphan")
    report = verify_storage()
    assert not report["consistent"]
    assert report["files_mismatched"] == [first_key] and report["files_missing"] == [second_key]
    assert report["files_unreferenced"] == [str(stray.relative_to(storage.root))]
