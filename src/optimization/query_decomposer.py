"""Query decomposition for complex scientific questions."""

from __future__ import annotations

import re
from typing import Any

from src.rag.prompts import build_subquestion_prompt


class QueryDecomposer:
    """Decomposes complex questions into smaller subquestions."""

    def __init__(self, generator) -> None:
        self.generator = generator

    def decompose(self, question: str, max_subquestions: int = 4) -> list:
        if max_subquestions < 1:
            raise ValueError("max_subquestions must be at least 1")
        answer = self.generator.generate_text(
            build_subquestion_prompt(question),
            system_instruction=(
                "You decompose scientific questions into focused subquestions. "
                "Return only a numbered list of questions; do not answer them."
            ),
        )
        return self._parse_subquestions(answer, max_subquestions, question)

    def _parse_subquestions(
        self, answer: str, max_subquestions: int, original_question: str
    ) -> list:
        text = str(answer or "")
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        subquestions = []
        for line in lines:
            match = re.match(r"^\s*(?:\d+[.)]|[-*])\s+(.+)$", line)
            if not match:
                continue
            cleaned = match.group(1).strip()
            if cleaned and cleaned.casefold() not in {q.casefold() for q in subquestions}:
                subquestions.append(cleaned)
            if len(subquestions) >= int(max_subquestions):
                break
        if not subquestions:
            return [str(original_question).strip()]
        return subquestions
