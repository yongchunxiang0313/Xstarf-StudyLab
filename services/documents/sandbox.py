"""Run text extraction in a resource-limited child process.

The parent passes the file path and limits on argv; the child writes one JSON object to stdout.
Address-space, CPU-time, and file-size limits bound hostile or malformed documents, and the
parent enforces a wall-clock timeout.
"""

import json
import resource
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

from services.documents.extract import Chunk, Extraction, ExtractionError, extract
from services.documents.formats import DocumentKind

MAX_OUTPUT_BYTES = 64 * 1024 * 1024


def _limits(memory_bytes: int, cpu_seconds: int) -> None:
    resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 5))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def run_extraction(
    path: Path,
    kind: DocumentKind,
    *,
    max_chars: int,
    max_pages: int,
    timeout_seconds: int,
    memory_bytes: int,
) -> Extraction:
    args = [sys.executable, "-s", "-m", "services.documents.sandbox", str(path), kind]
    args += [str(max_chars), str(max_pages)]
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            timeout=timeout_seconds,
            preexec_fn=lambda: _limits(memory_bytes, timeout_seconds),
            cwd=str(Path(__file__).resolve().parents[2]),
            env={"PYTHONPATH": str(Path(__file__).resolve().parents[2]), "LANG": "C.UTF-8"},
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ExtractionError("Text extraction took too long and was stopped.") from exc
    if len(proc.stdout) > MAX_OUTPUT_BYTES:
        raise ExtractionError("Extracted text exceeded the output limit.")
    try:
        payload = json.loads(proc.stdout or b"{}")
    except json.JSONDecodeError:
        payload = {}
    if proc.returncode != 0 or "error" in payload or "chunks" not in payload:
        message = payload.get("error") if isinstance(payload, dict) else None
        if not message:
            message = "Text extraction failed (the document may be malformed or too complex)."
        raise ExtractionError(str(message)[:500])
    return Extraction(
        chunks=[Chunk(c["locator"], c["text"]) for c in payload["chunks"]],
        page_count=payload.get("page_count"),
        truncated=bool(payload.get("truncated")),
        warning=payload.get("warning"),
    )


def _main(argv: list[str]) -> int:
    path, kind, max_chars, max_pages = argv
    try:
        result = extract(Path(path), kind, max_chars=int(max_chars), max_pages=int(max_pages))  # type: ignore[arg-type]
    except ExtractionError as exc:
        sys.stdout.write(json.dumps({"error": str(exc)}))
        return 0
    except MemoryError:
        sys.stdout.write(json.dumps({"error": "The document needs more memory than allowed."}))
        return 0
    except Exception:
        sys.stdout.write(json.dumps({"error": "The document could not be parsed."}))
        return 0
    sys.stdout.write(json.dumps(asdict(result)))
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
