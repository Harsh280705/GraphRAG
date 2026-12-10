"""LLM prompt templates for the GraphRAG pipeline."""

from __future__ import annotations

from typing import Any

PROMPT_VERSION = "graphrag-answer-v2-source-locked"

DEFAULT_INSTRUCTIONS = (
    "You are a scientific research assistant. Answer using only the supplied "
    "research abstracts as evidence. Do not invent facts. Clearly separate "
    "retrieved evidence from your own reasoning. State when evidence is "
    "insufficient. Include article identifiers for any claims supported by the "
    "evidence. Do not provide medical advice; provide educational information "
    "only."
)


def build_context_block(question: str, chunks: list) -> str:
    lines = ["Question: " + str(question)]
    for index, chunk in enumerate(chunks or [], start=1):
        lines.append(
            "Evidence "
            + str(index)
            + " (chunk_id: "
            + str(chunk.get("chunk_id"))
            + ", article_id: "
            + str(chunk.get("article_id"))
            + "): "
            + str(chunk.get("text"))
        )
    return "\n".join(lines)


def build_answer_prompt(question: str, context: str, allowed_pmids: list[str] | None = None) -> str:
    allowed = sorted({str(value) for value in (allowed_pmids or []) if str(value).isdigit()})
    citation_rule = (
        "Use PMID citations only from this exact retrieved-source allowlist: "
        + (", ".join("PMID:" + value for value in allowed) if allowed else "none")
        + ". Never guess, infer, or alter a PMID. If the allowlist is empty, "
        "do not create a PMID citation. Use inline form [PMID:12345678] only."
    )
    return (
        "You are a scientific research assistant.\n"
        + DEFAULT_INSTRUCTIONS
        + "\n\n"
        + "Use the following retrieved research abstracts as your only evidence.\n"
        + "Answer the question accurately and completely using the supplied context.\n"
        + "If the context does not contain enough information, say so explicitly.\n"
        + "Do not fabricate studies or findings.\n\n"
        + citation_rule
        + "\nCite only a source that actually supports the adjacent claim.\n\n"
        + "Retrieved evidence:\n"
        + context
        + "\n\n"
        + "Question: "
        + str(question)
        + "\n\n"
        + "Answer:"
    )


def build_subquestion_prompt(question: str) -> str:
    return (
        "Break the following scientific research question into smaller independent "
        "subquestions that can each be answered with focused literature evidence.\n"
        "Return the subquestions as a numbered list, preserving the original topic.\n\n"
        + "Question: "
        + str(question)
        + "\n\n"
        + "Subquestions:"
    )


def build_final_answer_prompt(question: str, subanswers: list) -> str:
    context_lines = []
    for index, subanswer in enumerate(subanswers or [], start=1):
        context_lines.append(
            "Subanswer "
            + str(index)
            + ": "
            + str(subanswer.get("subquestion") if isinstance(subanswer, dict) else subanswer)
            + "\n"
            + "Evidence: "
            + str(subanswer.get("answer") if isinstance(subanswer, dict) else "")
        )
    return (
        "Synthesize a final answer for the original research question using the "
        "subanswers and evidence below. Do not introduce new claims.\n\n"
        + "Original question: "
        + str(question)
        + "\n\n"
        + "\n".join(context_lines)
        + "\n\n"
        + "Final answer:"
    )
