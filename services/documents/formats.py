"""Upload format rules: an allow-list keyed by extension, confirmed by file content."""

import re
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Literal

from services.errors import InvalidInput, UnsupportedMediaType

DocumentKind = Literal["text", "markdown", "pdf", "docx", "pptx"]


@dataclass(frozen=True)
class Format:
    kind: DocumentKind
    media_type: str
    label: str


FORMATS: dict[str, Format] = {
    ".txt": Format("text", "text/plain", "Plain text"),
    ".md": Format("markdown", "text/markdown", "Markdown"),
    ".markdown": Format("markdown", "text/markdown", "Markdown"),
    ".pdf": Format("pdf", "application/pdf", "PDF (text layer only, no OCR)"),
    ".docx": Format(
        "docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "Word document",
    ),
    ".pptx": Format(
        "pptx",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "PowerPoint slides",
    ),
}

_UNSAFE = re.compile(r"[^\w .()\-]+", re.UNICODE)


def safe_filename(name: str) -> str:
    """Display-only name: no path components, control characters, or shell-significant symbols."""
    name = unicodedata.normalize("NFKC", name or "")
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C")
    name = _UNSAFE.sub("_", name)
    name = re.sub(r"_+", "_", name).strip(" ._")
    stem, dot, ext = name.rpartition(".")
    if dot and len(ext) <= 10:
        name = f"{stem[:110].rstrip(' ._')}.{ext}"
    else:
        name = name[:120]
    return name or "upload"


def detect(filename: str, handle: BinaryIO) -> Format:
    """Return the format for an upload or raise. ``handle`` must be seekable."""
    ext = Path(filename.lower()).suffix
    fmt = FORMATS.get(ext)
    if fmt is None:
        allowed = ", ".join(sorted(FORMATS))
        raise UnsupportedMediaType(f"Unsupported file type. Allowed: {allowed}.")
    handle.seek(0)
    head = handle.read(4096)
    handle.seek(0)
    if fmt.kind in ("text", "markdown"):
        if b"\x00" in head:
            raise InvalidInput("This text file contains binary data.")
        return fmt
    if fmt.kind == "pdf":
        if b"%PDF-" not in head[:1024]:
            raise InvalidInput("This file is not a valid PDF.")
        return fmt
    if not head.startswith(b"PK\x03\x04"):
        raise InvalidInput(f"This file is not a valid {ext} document.")
    required = "word/document.xml" if fmt.kind == "docx" else "ppt/presentation.xml"
    try:
        with zipfile.ZipFile(handle) as archive:
            names = set(archive.namelist())
    except zipfile.BadZipFile as exc:
        raise InvalidInput(f"This file is not a valid {ext} document.") from exc
    finally:
        handle.seek(0)
    if required not in names or "[Content_Types].xml" not in names:
        raise InvalidInput(f"This file is not a valid {ext} document.")
    return fmt
