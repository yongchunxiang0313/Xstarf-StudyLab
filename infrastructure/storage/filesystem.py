import hashlib
import os
import re
import secrets
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

from infrastructure.storage.base import StoredBlob

_KEY = re.compile(r"^[a-f0-9-]{36}/[a-f0-9]{2}/[A-Za-z0-9_-]{43}$")
_PREFIX = re.compile(r"^[a-f0-9-]{36}$")


class FilesystemStorage:
    """Stores blobs under ``<root>/<prefix>/<shard>/<random>`` with owner-only permissions."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        (self.root / ".tmp").mkdir(exist_ok=True, mode=0o700)

    def put(self, source: BinaryIO, *, prefix: str) -> StoredBlob:
        if not _PREFIX.match(prefix):
            raise ValueError("invalid storage prefix")
        name = secrets.token_urlsafe(32)
        key = f"{prefix}/{hashlib.sha256(name.encode()).hexdigest()[:2]}/{name}"
        digest = hashlib.sha256()
        size = 0
        fd, tmp_name = tempfile.mkstemp(dir=self.root / ".tmp")
        try:
            with os.fdopen(fd, "wb") as tmp:
                while chunk := source.read(64 * 1024):
                    digest.update(chunk)
                    size += len(chunk)
                    tmp.write(chunk)
                tmp.flush()
                os.fsync(tmp.fileno())
            target = self._path(key)
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            os.chmod(tmp_name, 0o600)
            os.replace(tmp_name, target)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise
        return StoredBlob(key=key, size_bytes=size, sha256=digest.hexdigest())

    def open(self, key: str) -> BinaryIO:
        return self._path(key).open("rb")

    def iter_chunks(self, key: str, chunk_size: int = 64 * 1024) -> Iterator[bytes]:
        with self.open(key) as handle:
            while chunk := handle.read(chunk_size):
                yield chunk

    def local_path(self, key: str) -> Path:
        return self._path(key)

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def delete_prefix(self, prefix: str) -> None:
        if not _PREFIX.match(prefix):
            raise ValueError("invalid storage prefix")
        shutil.rmtree(self.root / prefix, ignore_errors=True)

    def writable(self) -> bool:
        try:
            with tempfile.TemporaryFile(dir=self.root / ".tmp"):
                return True
        except OSError:
            return False

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def _path(self, key: str) -> Path:
        if not _KEY.match(key):
            raise ValueError("invalid storage key")
        return self.root / key
