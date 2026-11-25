"""Deterministic text extraction. No OCR, no layout analysis, no generated content.

Each returned chunk keeps a human-readable locator (lines, page, slide, paragraphs) so flashcards
created from it can cite where their source text came from.
"""

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree

from services.documents.formats import DocumentKind

CHUNK_CHARS = 2000
MAX_ZIP_MEMBERS = 5000
MAX_ZIP_TOTAL_BYTES = 200 * 1024 * 1024
MAX_XML_MEMBER_BYTES = 50 * 1024 * 1024
MAX_COMPRESSION_RATIO = 200

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"


class ExtractionError(Exception):
    pass


@dataclass
class Chunk:
    locator: str
    text: str


@dataclass
class Extraction:
    chunks: list[Chunk] = field(default_factory=list)
    page_count: int | None = None
    truncated: bool = False
    warning: str | None = None


def extract(path: Path, kind: DocumentKind, *, max_chars: int, max_pages: int) -> Extraction:
    if kind in ("text", "markdown"):
        result = _text(path)
    elif kind == "pdf":
        result = _pdf(path, max_pages)
    elif kind == "docx":
        result = _docx(path)
    elif kind == "pptx":
        result = _pptx(path, max_pages)
    else:
        raise ExtractionError(f"unsupported kind {kind}")
    _limit(result, max_chars)
    if not result.chunks and result.warning is None:
        result.warning = "No text was found in this file."
    return result


def decode_text(data: bytes) -> str:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ExtractionError("Text files must be UTF-8 encoded.") from exc
    if "\x00" in text:
        raise ExtractionError("This text file contains binary data.")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _group(units: list[tuple[int, int, str]], noun: str) -> list[Chunk]:
    """Pack consecutive (first, last, text) units into chunks of about CHUNK_CHARS."""
    chunks: list[Chunk] = []
    buf: list[str] = []
    first = last = 0
    size = 0

    def flush() -> None:
        body = "\n\n".join(buf).strip()
        if body:
            label = f"{noun}s {first}–{last}" if last > first else f"{noun} {first}"
            chunks.append(Chunk(label, body))

    for start, end, body in units:
        if buf and size + len(body) > CHUNK_CHARS:
            flush()
            buf, size = [], 0
        if not buf:
            first = start
        buf.append(body)
        last = end
        size += len(body) + 2
    if buf:
        flush()
    return chunks


def chunk_lines(text: str) -> list[Chunk]:
    """Group blank-line-separated paragraphs into chunks, splitting a paragraph only when it
    alone exceeds the chunk size. Locators are 1-based line numbers of the original text."""
    lines = text.split("\n")
    paragraphs: list[tuple[int, list[str]]] = []
    current: list[str] = []
    start = 1
    for number, line in enumerate(lines, start=1):
        if line.strip():
            if not current:
                start = number
            current.append(line)
        elif current:
            paragraphs.append((start, current))
            current = []
    if current:
        paragraphs.append((start, current))
    units: list[tuple[int, int, str]] = []
    for start, para in paragraphs:
        pieces = _split_long(para, start) if len("\n".join(para)) > CHUNK_CHARS else [(start, para)]
        units.extend((s, s + len(p) - 1, "\n".join(p)) for s, p in pieces)
    return _group(units, "line")


def _split_long(lines: list[str], first: int) -> list[tuple[int, list[str]]]:
    pieces: list[tuple[int, list[str]]] = []
    current: list[str] = []
    current_start = first
    size = 0
    for offset, line in enumerate(lines):
        if current and size + len(line) + 1 > CHUNK_CHARS:
            pieces.append((current_start, current))
            current, size, current_start = [], 0, first + offset
        current.append(line[: CHUNK_CHARS * 4])
        size += len(line) + 1
    if current:
        pieces.append((current_start, current))
    return pieces


def _split_block(locator: str, text: str) -> list[Chunk]:
    text = text.strip()
    if not text:
        return []
    if len(text) <= CHUNK_CHARS * 2:
        return [Chunk(locator, text)]
    pieces = [p for _, p in _split_long(text.split("\n"), 1)]
    return [Chunk(f"{locator} (part {i})", "\n".join(p)) for i, p in enumerate(pieces, start=1)]


def _text(path: Path) -> Extraction:
    return Extraction(chunks=chunk_lines(decode_text(path.read_bytes())))


def _pdf(path: Path, max_pages: int) -> Extraction:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(str(path), strict=False)
        if reader.is_encrypted:
            try:
                if not reader.decrypt(""):
                    raise ExtractionError("Password-protected PDFs are not supported.")
            except NotImplementedError as exc:
                raise ExtractionError("This PDF uses unsupported encryption.") from exc
        count = len(reader.pages)
        if count > max_pages:
            raise ExtractionError(f"PDFs are limited to {max_pages} pages.")
        result = Extraction(page_count=count)
        for number, page in enumerate(reader.pages, start=1):
            result.chunks.extend(_split_block(f"page {number}", page.extract_text() or ""))
    except PdfReadError as exc:
        raise ExtractionError("This PDF could not be read.") from exc
    if not result.chunks:
        result.warning = (
            "No text layer was found. Scanned PDFs need OCR, which StudyLab does not provide."
        )
    return result


def _open_zip(path: Path) -> zipfile.ZipFile:
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise ExtractionError("This document is not a valid Office file.") from exc
    infos = archive.infolist()
    if len(infos) > MAX_ZIP_MEMBERS:
        raise ExtractionError("This document contains too many parts.")
    total = 0
    for info in infos:
        total += info.file_size
        if info.file_size > 1024 * 1024 and info.file_size > MAX_COMPRESSION_RATIO * max(
            info.compress_size, 1
        ):
            raise ExtractionError("This document is compressed suspiciously and was rejected.")
    if total > MAX_ZIP_TOTAL_BYTES:
        raise ExtractionError("This document expands to more data than allowed.")
    return archive


def _xml(archive: zipfile.ZipFile, name: str) -> ElementTree.Element:
    info = archive.getinfo(name)
    if info.file_size > MAX_XML_MEMBER_BYTES:
        raise ExtractionError("A part of this document is too large.")
    data = archive.read(info)
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise ExtractionError("Documents with DTDs or entities are not accepted.")
    try:
        return ElementTree.fromstring(data)
    except ElementTree.ParseError as exc:
        raise ExtractionError("This document contains malformed XML.") from exc


def _docx(path: Path) -> Extraction:
    with _open_zip(path) as archive:
        try:
            root = _xml(archive, "word/document.xml")
        except KeyError as exc:
            raise ExtractionError("This Word document has no main body.") from exc
    paragraphs: list[str] = []
    for para in root.iter(f"{W}p"):
        parts: list[str] = []
        for node in para.iter():
            if node.tag == f"{W}t" and node.text:
                parts.append(node.text)
            elif node.tag == f"{W}tab":
                parts.append("\t")
            elif node.tag in (f"{W}br", f"{W}cr"):
                parts.append("\n")
        paragraphs.append("".join(parts))
    units = [(n, n, text) for n, text in enumerate(paragraphs, start=1) if text.strip()]
    result = Extraction()
    for chunk in _group(units, "paragraph"):
        result.chunks.extend(_split_block(chunk.locator, chunk.text))
    return result


def _slide_order(archive: zipfile.ZipFile) -> list[str]:
    names = set(archive.namelist())
    try:
        presentation = _xml(archive, "ppt/presentation.xml")
        rels = _xml(archive, "ppt/_rels/presentation.xml.rels")
        targets = {
            rel.get("Id"): rel.get("Target", "")
            for rel in rels.iter(f"{PKG_REL}Relationship")
        }
        ordered = []
        for sld in presentation.iter(f"{P}sldId"):
            target = targets.get(sld.get(f"{R}id"), "")
            part = str(PurePosixPath("ppt") / target) if not target.startswith("/") else target[1:]
            part = str(PurePosixPath(part))
            if part in names:
                ordered.append(part)
        if ordered:
            return ordered
    except (KeyError, ExtractionError):
        pass
    slides = [n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
    return sorted(slides, key=lambda n: int(re.findall(r"\d+", n)[-1]))


def _pptx(path: Path, max_pages: int) -> Extraction:
    with _open_zip(path) as archive:
        slides = _slide_order(archive)
        if len(slides) > max_pages:
            raise ExtractionError(f"Presentations are limited to {max_pages} slides.")
        result = Extraction(page_count=len(slides))
        for number, name in enumerate(slides, start=1):
            root = _xml(archive, name)
            lines = []
            for para in root.iter(f"{A}p"):
                line = "".join(t.text or "" for t in para.iter(f"{A}t")).strip()
                if line:
                    lines.append(line)
            result.chunks.extend(_split_block(f"slide {number}", "\n".join(lines)))
    return result


def _limit(result: Extraction, max_chars: int) -> None:
    total = 0
    kept: list[Chunk] = []
    for chunk in result.chunks:
        if total + len(chunk.text) > max_chars:
            remaining = max_chars - total
            if remaining > 0:
                kept.append(Chunk(chunk.locator, chunk.text[:remaining]))
            result.truncated = True
            break
        kept.append(chunk)
        total += len(chunk.text)
    result.chunks = kept
