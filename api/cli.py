"""Administrative commands, run inside the API container.

    python -m api.cli create-user EMAIL [--name NAME] [--username NAME]
                                       (verified account; password read from STDIN or prompt)
    python -m api.cli set-password EMAIL    (existing account; password read from STDIN or prompt;
                                       never printed; signs every session out)
    python -m api.cli disable-user EMAIL    (blocks sign-in and ends all sessions)
    python -m api.cli enable-user EMAIL
    python -m api.cli send-test-email TO    (delivers one message synchronously; prints the result)
    python -m api.cli verify-storage        (database/file consistency report, JSON)
"""

import argparse
import getpass
import hashlib
import json
import sys
from pathlib import Path

from sqlalchemy import delete, func, select

from infrastructure.config import get_settings
from infrastructure.database.base import Base
from infrastructure.database.models import Material, User, UserSession
from infrastructure.database.session import session_scope
from infrastructure.email import EmailError, OutgoingEmail, get_provider
from services import audit, identity, notifications
from services.errors import DomainError


def _password() -> str:
    if sys.stdin.isatty():
        first = getpass.getpass("Password: ")
        if first != getpass.getpass("Repeat password: "):
            raise SystemExit("Passwords do not match.")
        return first
    return sys.stdin.readline().rstrip("\n")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def verify_storage() -> dict[str, object]:
    """Checks that every stored file referenced by the database exists with the recorded size
    and SHA-256, and lists stored files that no record references."""
    root = get_settings().storage_root
    report: dict[str, object] = {}
    with session_scope() as db:
        report["rows"] = {
            table.name: db.scalar(select(func.count()).select_from(table)) or 0
            for table in Base.metadata.sorted_tables
        }
        files = db.execute(
            select(Material.storage_key, Material.size_bytes, Material.sha256).where(Material.kind == "file")
        ).all()
    missing: list[str] = []
    mismatched: list[str] = []
    referenced: set[str] = set()
    for key, size, sha in files:
        referenced.add(key)
        path = root / key
        if not path.is_file():
            missing.append(key)
        elif path.stat().st_size != size or _sha256(path) != sha:
            mismatched.append(key)
    stored = {
        str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and p.relative_to(root).parts[0] != ".tmp"
    }
    report.update(
        files_referenced=len(files),
        files_verified=len(files) - len(missing) - len(mismatched),
        files_missing=sorted(missing),
        files_mismatched=sorted(mismatched),
        files_unreferenced=sorted(stored - referenced),
        consistent=not missing and not mismatched,
    )
    return report


def _send_test_email(to: str) -> int:
    settings = get_settings()
    provider = get_provider(settings)
    if provider is None:
        print("Email delivery is disabled (STUDYLAB_EMAIL_PROVIDER).", file=sys.stderr)
        return 1
    try:
        address = identity.normalize_email(to)
    except DomainError as exc:
        print(exc.message, file=sys.stderr)
        return 1
    rendered = notifications.test_message(settings)
    try:
        message_id = provider.send(OutgoingEmail(address, rendered.subject, rendered.text, rendered.html))
    except EmailError as exc:
        kind = "permanent" if exc.permanent else "temporary"
        print(f"Delivery failed ({kind}): {exc}", file=sys.stderr)
        return 1
    print(f"Sent via {settings.email_provider}: {message_id}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="studylab")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create-user")
    create.add_argument("email")
    create.add_argument("--name", default="")
    create.add_argument("--username", default=None)
    sub.add_parser("set-password").add_argument("email")
    for name in ("disable-user", "enable-user"):
        sub.add_parser(name).add_argument("email")
    sub.add_parser("send-test-email").add_argument("to")
    sub.add_parser("verify-storage")
    args = parser.parse_args(argv)

    if args.command == "verify-storage":
        report = verify_storage()
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report["consistent"] else 1
    if args.command == "send-test-email":
        return _send_test_email(args.to)
    try:
        with session_scope() as db:
            if args.command == "create-user":
                user = identity.create_user(db, args.email, _password(), args.name, args.username)
                print(f"Created {user.email}")
            elif args.command == "set-password":
                user = identity.set_password_by_operator(db, get_settings(), args.email, _password())
                print(f"Updated password for {user.email}. Every session was signed out.")
            else:
                email = identity.normalize_email(args.email)
                user = db.scalar(select(User).where(User.email == email))
                if user is None:
                    raise SystemExit("No such user.")
                user.is_active = args.command == "enable-user"
                if not user.is_active:
                    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
                kind = "account_enabled" if user.is_active else "account_disabled"
                audit.record(db, kind, audit.Client(user_agent="api.cli"), user_id=user.id)
                print(f"{'Enabled' if user.is_active else 'Disabled'} {user.email}")
    except DomainError as exc:
        print(exc.message, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
