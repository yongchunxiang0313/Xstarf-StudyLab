"""Flashcard candidate generation.

The only generator in use is deterministic structured extraction, ported unchanged from the
browser edition (``extractCandidates`` in ``apps/web/src/features/studylab/model.ts``):
``Q:``/``A:`` line pairs and ``Term: Definition`` lines. Nothing is invented; every candidate
carries the exact source line(s) it came from.

``ModelProvider`` is the boundary for optional future model-assisted generation (for example a
self-hosted Qwen model behind an OpenAI-compatible endpoint). No provider is implemented: the
configured provider is ``disabled`` and calling it raises ``GenerationUnavailable``.
"""

import re
import uuid
from dataclasses import dataclass
from typing import Protocol

from services.errors import DomainError

_QUESTION = re.compile(r"^Q(?:uestion)?\s*:\s*(.+)", re.IGNORECASE)
_ANSWER = re.compile(r"^A(?:nswer)?\s*:\s*(.+)", re.IGNORECASE)
_DEFINITION = re.compile(r"^(?:[-*•]\s*)?([^:]{2,100})\s*:\s*(.{5,})$")
_RESERVED_TERMS = re.compile(r"^(question|answer|q|a)$", re.IGNORECASE)


@dataclass(frozen=True)
class Candidate:
    question: str
    answer: str
    topic: str
    source: str
    source_material_id: uuid.UUID | None = None
    source_chunk_id: uuid.UUID | None = None
    source_locator: str = ""


def extract_candidates(content: str, topic: str) -> list[Candidate]:
    lines = [line.strip() for line in re.split(r"\r?\n", content)]
    lines = [line for line in lines if line]
    result: list[Candidate] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        q = _QUESTION.match(line)
        nxt = lines[i + 1] if i + 1 < len(lines) else None
        if q and q.group(1) and nxt:
            a = _ANSWER.match(nxt)
            if a and a.group(1):
                result.append(Candidate(q.group(1), a.group(1), topic, f"{line}\n{nxt}"))
                i += 2
                continue
        d = _DEFINITION.match(line)
        if d and d.group(1) and d.group(2) and not _RESERVED_TERMS.match(d.group(1)):
            term = d.group(1).strip()
            result.append(
                Candidate(
                    question=term if term.endswith("?") else f"What is {term}?",
                    answer=d.group(2).strip(),
                    topic=topic,
                    source=line,
                )
            )
        i += 1
    return result


class GenerationUnavailable(DomainError):
    code = "generation_unavailable"


class ModelProvider(Protocol):
    name: str

    def generate_candidates(self, source_text: str, topic: str, limit: int) -> list[Candidate]:
        """Propose flashcards grounded in ``source_text``. Results must be reviewed and start
        unverified; implementations must return the supporting excerpt in ``source``."""
        ...


class DisabledProvider:
    name = "disabled"

    def generate_candidates(self, source_text: str, topic: str, limit: int) -> list[Candidate]:
        raise GenerationUnavailable("Model-assisted generation is not enabled on this server.")


def get_provider(name: str) -> ModelProvider:
    if name == "disabled":
        return DisabledProvider()
    raise GenerationUnavailable(f"Unknown model provider {name!r}.")
