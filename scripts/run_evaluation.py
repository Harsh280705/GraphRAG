"""Run the full GraphRAG evaluation suite with explicit output protection.

Both ``--questions`` and ``--output`` are required. The runner refuses to
overwrite an existing output unless ``--force`` is supplied, refuses empty or
unusable question files, and validates every core metric before writing.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.evaluation.evaluation import run_evaluation
from config.logging_config import logger


def resolve_project_path(raw_path: str) -> Path:
    path = Path(raw_path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    resolved = path.resolve()
    root = PROJECT_ROOT.resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError("Evaluation paths must be inside the project root")
    return resolved


def load_questions_file(path: Path) -> list:
    if not path.exists():
        raise FileNotFoundError(f"Question file does not exist: {path}")
    if not path.is_file():
        raise ValueError(f"Question path is not a file: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Question file is not valid JSON: {path}") from exc
    if isinstance(data, dict):
        data = data.get("questions") or data.get("data") or []
    if not isinstance(data, list) or not data:
        raise ValueError(f"Question file is empty or has no question list: {path}")
    usable = [
        record
        for record in data
        if isinstance(record, dict)
        and str(record.get("question") or "").strip()
        and str(record.get("long_answer") or "").strip()
    ]
    if not usable:
        raise ValueError(
            "Question file has no records with both 'question' and "
            f"non-empty 'long_answer': {path}"
        )
    return data


def check_output_path(path: Path, force: bool = False) -> None:
    if path.exists() and not force:
        raise FileExistsError(
            f"Refusing to overwrite existing output: {path}. "
            "Choose a new --output or pass --force."
        )
    if path.exists() and path.is_dir():
        raise ValueError(f"Output path is a directory: {path}")


def validate_results(results: dict) -> None:
    if not isinstance(results, dict):
        raise RuntimeError("Evaluation results are not a JSON object.")
    if int(results.get("questions_evaluated") or 0) < 1:
        raise RuntimeError("Evaluation produced zero questions; refusing to write.")

    retrieval = results.get("retrieval") or {}
    for strategy in (
        "semantic",
        "sentence",
        "fixed",
        "semantic_with_graph_expansion",
    ):
        metrics = retrieval.get(strategy) or {}
        for key in ("recall_at_5", "recall_at_10", "mrr"):
            if metrics.get(key) is None:
                raise RuntimeError(
                    f"Missing retrieval metric {strategy}.{key}; refusing to write nulls."
                )
        if int(metrics.get("questions_evaluated") or 0) < 1:
            raise RuntimeError(
                f"Retrieval strategy {strategy} evaluated zero questions."
            )

    generation = results.get("generation") or {}
    if int(generation.get("questions_evaluated") or 0) < 1:
        raise RuntimeError("Generation evaluated zero questions; refusing to write.")
    if generation.get("rouge_l_mean") is None:
        raise RuntimeError("ROUGE-L is missing; refusing to write null metrics.")
    bert_score = generation.get("bert_score") or {}
    for key in ("precision", "recall", "f1"):
        if bert_score.get(key) is None:
            raise RuntimeError(
                f"BERTScore {key} is missing; refusing to write null metrics."
            )


def write_results_atomic(path: Path, results: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    with open(temp_path, "w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=2, ensure_ascii=False)
    os.replace(temp_path, path)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the GraphRAG evaluation suite.",
        epilog=(
            "Both --questions and --output are required. Existing outputs are "
            "protected unless --force is used."
        ),
    )
    parser.add_argument(
        "--questions",
        required=True,
        help="Verified question JSON file (for example pubmedqa_matched_by_pubid_200.json).",
    )
    parser.add_argument(
        "--chunk-prefix",
        default="",
        help="Optional prefix for the fixed, sentence and semantic chunk JSONL files.",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Where to write JSON evaluation results.",
    )
    parser.add_argument(
        "--checkpoint",
        default=None,
        help="Checkpoint path (default: <output>.checkpoint.json).",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume generation from an existing checkpoint.",
    )
    parser.add_argument(
        "--checkpoint-every",
        type=int,
        default=5,
        help="Save a checkpoint every N generation questions (default: 5).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Allow overwriting an existing --output file.",
    )
    args = parser.parse_args()

    if args.checkpoint_every < 1:
        parser.error("--checkpoint-every must be at least 1")

    questions_path = resolve_project_path(args.questions)
    output_path = resolve_project_path(args.output)
    checkpoint_path = (
        resolve_project_path(args.checkpoint)
        if args.checkpoint
        else output_path.with_suffix(output_path.suffix + ".checkpoint.json")
    )
    if checkpoint_path == output_path:
        raise SystemExit("--checkpoint must differ from --output")

    try:
        check_output_path(output_path, force=args.force)
        if checkpoint_path.exists() and not args.resume:
            raise SystemExit(
                f"Checkpoint already exists: {checkpoint_path}. "
                "Pass --resume to continue it, or delete the stale checkpoint."
            )
        questions = load_questions_file(questions_path)
    except (FileExistsError, FileNotFoundError, ValueError) as exc:
        raise SystemExit(f"ERROR: {exc}") from exc

    logger.info(
        "Running GraphRAG evaluation on %d questions (prefix=%r)",
        len(questions),
        args.chunk_prefix,
    )
    try:
        results = run_evaluation(
            matched_path=questions_path,
            chunk_prefix=args.chunk_prefix,
            checkpoint_path=checkpoint_path,
            resume=args.resume,
            checkpoint_every=args.checkpoint_every,
        )
    except RuntimeError as exc:
        raise SystemExit(f"ERROR: {exc}") from exc
    validate_results(results)
    write_results_atomic(output_path, results)
    if checkpoint_path.exists():
        if int((results.get("generation") or {}).get("failed_questions") or 0) == 0:
            checkpoint_path.unlink()
        else:
            logger.warning(
                "Retaining checkpoint for %d failed question(s): %s",
                int((results.get("generation") or {}).get("failed_questions") or 0),
                checkpoint_path,
            )
    logger.info("Evaluation results written to %s", output_path)
    print(
        f"Wrote {results['questions_evaluated']} questions, "
        f"{results['generation']['questions_evaluated']} generated answers, "
        f"{results['generation'].get('failed_questions', 0)} failures to {output_path}"
    )


if __name__ == "__main__":
    main()
