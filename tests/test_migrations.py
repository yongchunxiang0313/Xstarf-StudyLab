from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text

from infrastructure.config import get_settings
from infrastructure.database.base import Base
from infrastructure.database.session import get_engine, session_scope
from services import identity
from tests.conftest import PASSWORD, ROOT


def test_models_match_migrations() -> None:
    with get_engine().connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    assert diff == []


def test_identity_migration_preserves_v020_data_both_ways() -> None:
    """0001 (v0.2.0) -> 0002 -> 0001: existing accounts stay usable and learning data is kept."""
    config = Config(str(ROOT / "alembic.ini"))
    command.downgrade(config, "0001")
    with get_engine().begin() as conn:
        user = conn.execute(
            text(
                "INSERT INTO users (id, email, password_hash, display_name, is_active, created_at, updated_at) "
                "VALUES (gen_random_uuid(), 'legacy@example.com', :h, 'Legacy', true, now() - interval '30 days', now()) "
                "RETURNING id"
            ),
            {"h": identity.hash_password(PASSWORD)},
        ).scalar_one()
        course = conn.execute(
            text(
                "INSERT INTO courses (id, owner_id, name, code, semester, description, is_demo, created_at, updated_at) "
                "VALUES (gen_random_uuid(), :u, 'Legacy course', '', '', '', false, now(), now()) RETURNING id"
            ),
            {"u": user},
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO materials (id, owner_id, course_id, title, kind, content, size_bytes, extraction_status, "
                "extracted_chars, created_at, updated_at) VALUES (gen_random_uuid(), :u, :c, 'Notes', 'note', 'Q: a\nA: b', "
                "10, 'not_applicable', 0, now(), now())"
            ),
            {"u": user, "c": course},
        )

    command.upgrade(config, "head")
    with get_engine().connect() as conn:
        row = conn.execute(
            text("SELECT email_verified_at = created_at, username, phone FROM users WHERE id = :u"), {"u": user}
        ).one()
        assert tuple(row) == (True, None, None)
        assert conn.execute(text("SELECT count(*) FROM materials WHERE owner_id = :u"), {"u": user}).scalar() == 1
    with session_scope() as db:
        signed_in = identity.authenticate(db, get_settings(), "legacy@example.com", PASSWORD, identity.Client())
        assert signed_in.id == user

    command.downgrade(config, "0001")
    with get_engine().connect() as conn:
        assert "username" not in {c["name"] for c in inspect(conn).get_columns("users")}
        assert conn.execute(text("SELECT count(*) FROM courses WHERE owner_id = :u"), {"u": user}).scalar() == 1
    command.upgrade(config, "head")


def test_downgrade_and_upgrade_round_trip() -> None:
    config = Config(str(ROOT / "alembic.ini"))
    command.downgrade(config, "base")
    assert set(inspect(get_engine()).get_table_names()) <= {"alembic_version"}
    command.upgrade(config, "head")
    tables = set(inspect(get_engine()).get_table_names())
    assert {t.name for t in Base.metadata.sorted_tables} <= tables
