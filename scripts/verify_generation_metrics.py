"""Independently recompute ROUGE-L and BERTScore from saved per-question results."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.evaluation.metrics import compute_rouge_l


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _library_version(name: str) -> str | None:
    try:
        from importlib.metadata import version

        return version(name)
    except Exception:
        return None


def _resolve(raw_path: str) -> Path:
    path = Path(raw_path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path.resolve()


def _write_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    with open(temp_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
    os.replace(temp_path, path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", required=True, help="Saved evaluation JSON.")
    parser.add_argument("--output", required=True, help="Verification report path.")
    parser.add_argument(
        "--force", action="store_true", help="Overwrite an existing verification report."
    )
    parser.add_argument(
        "--allow-partial",
        action="store_true",
        help="Verify a partial subset instead of requiring every record to be valid.",
    )
    args = parser.parse_args()

    results_path = _resolve(args.results)
    output_path = _resolve(args.output)
    if not results_path.is_file():
        raise SystemExit(f"ERROR: results file not found: {results_path}")
    if output_path.exists() and not args.force:
        raise SystemExit(f"ERROR: refusing to overwrite existing output: {output_path}")
    require_complete = not args.allow_partial

    data = json.loads(results_path.read_text(encoding="utf-8"))
    generation = data.get("generation") or {}
    records = generation.get("per_question") or []
    successful = [
        record
        for record in records
        if record.get("status") == "ok"
        and str(record.get("reference") or record.get("reference_answer") or "").strip()
        and str(record.get("answer") or record.get("generated_answer") or "").strip()
    ]
    invalid_records = [record for record in records if record not in successful]
    if invalid_records and require_complete:
        invalid_indices = [record.get("index") for record in invalid_records]
        raise SystemExit(
            "ERROR: incomplete per-question records; invalid indices="
            + repr(invalid_indices)
            + "; use --allow-partial only for diagnostic partial verification"
        )
    if not successful:
        raise SystemExit("ERROR: no successful per-question records to verify")

    references = [
        str(record.get("reference") or record.get("reference_answer") or "")
        for record in successful
    ]
    hypotheses = [
        str(record.get("answer") or record.get("generated_answer") or "")
        for record in successful
    ]

    per_question = []
    recomputed_rouge = []
    for record in successful:
        reference_text = str(record.get("reference") or record.get("reference_answer") or "")
        answer_text = str(record.get("answer") or record.get("generated_answer") or "")
        score = compute_rouge_l(reference_text, answer_text)
        stored = float(record.get("rouge_l") or 0.0)
        recomputed_rouge.append(score)
        per_question.append(
            {
                "index": record.get("index"),
                "question_id": record.get("question_id"),
                "reference": reference_text,
                "answer": answer_text,
                "stored_rouge_l": stored,
                "recomputed_rouge_l": score,
                "rouge_l_abs_diff": abs(stored - score),
                "stored_bert_score": record.get("bert_score") or {},
            }
        )

    from bert_score import score as bert_score

    precision, recall, f1 = bert_score(
        references, hypotheses, model_type="bert-base-uncased", lang="en"
    )
    precision_values = [float(value) for value in precision.tolist()]
    recall_values = [float(value) for value in recall.tolist()]
    f1_values = [float(value) for value in f1.tolist()]
    for row, p_value, r_value, f_value in zip(
        per_question, precision_values, recall_values, f1_values
    ):
        recomputed_bert = {"precision": p_value, "recall": r_value, "f1": f_value}
        stored_bert = row.get("stored_bert_score") or {}
        row["recomputed_bert_score"] = recomputed_bert
        row["bert_score_abs_diff"] = {
            key: (
                None
                if stored_bert.get(key) is None
                else abs(float(stored_bert[key]) - value)
            )
            for key, value in recomputed_bert.items()
        }
    recomputed = {
        "rouge_l_mean": float(sum(recomputed_rouge) / len(recomputed_rouge)),
        "bert_score": {
            "precision": float(sum(precision_values) / len(precision_values)),
            "recall": float(sum(recall_values) / len(recall_values)),
            "f1": float(sum(f1_values) / len(f1_values)),
        },
        "questions_recomputed": len(successful),
    }
    stored = {
        "rouge_l_mean": generation.get("rouge_l_mean"),
        "bert_score": generation.get("bert_score") or {},
        "questions_evaluated": generation.get("questions_evaluated"),
        "failed_questions": generation.get("failed_questions"),
    }
    deltas = {
        "rouge_l_mean": (
            None
            if stored["rouge_l_mean"] is None
            else recomputed["rouge_l_mean"] - float(stored["rouge_l_mean"])
        ),
        "bert_score_precision": (
            None
            if stored["bert_score"].get("precision") is None
            else recomputed["bert_score"]["precision"]
            - float(stored["bert_score"]["precision"])
        ),
        "bert_score_recall": (
            None
            if stored["bert_score"].get("recall") is None
            else recomputed["bert_score"]["recall"]
            - float(stored["bert_score"]["recall"])
        ),
        "bert_score_f1": (
            None
            if stored["bert_score"].get("f1") is None
            else recomputed["bert_score"]["f1"]
            - float(stored["bert_score"]["f1"])
        ),
    }
    max_rouge_diff = max(
        (row["rouge_l_abs_diff"] for row in per_question), default=0.0
    )
    max_bert_diffs = {
        key: max(
            (
                row["bert_score_abs_diff"].get(key) or 0.0
                for row in per_question
            ),
            default=0.0,
        )
        for key in ("precision", "recall", "f1")
    }
    report = {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "results_path": str(results_path),
        "results_sha256": _sha256(results_path),
        "questions_sha256": data.get("questions_sha256"),
        "generation_run_metadata": generation.get("run_metadata"),
        "questions_recomputed": len(successful),
        "failed_questions": len(records) - len(successful),
        "invalid_records": len(invalid_records),
        "invalid_indices": [record.get("index") for record in invalid_records],
        "require_complete": require_complete,
        "stored": stored,
        "recomputed": recomputed,
        "deltas": deltas,
        "max_per_question_rouge_l_abs_diff": max_rouge_diff,
        "max_per_question_bert_score_abs_diff": max_bert_diffs,
        "per_question": per_question,
        "environment": {
            "python_version": sys.version,
            "python_implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "library_versions": {
                name: _library_version(name)
                for name in (
                    "bert-score",
                    "rouge-score",
                    "torch",
                    "transformers",
                )
            },
        },
    }
    _write_atomic(output_path, report)

    print(f"Verified {len(successful)} questions")
    print(f"Stored ROUGE-L: {stored['rouge_l_mean']}")
    print(f"Recomputed ROUGE-L: {recomputed['rouge_l_mean']}")
    print(f"Stored BERTScore: {stored['bert_score']}")
    print(f"Recomputed BERTScore: {recomputed['bert_score']}")
    print(f"Max per-question ROUGE-L abs diff: {max_rouge_diff}")
    print(f"Max per-question BERTScore abs diff: {max_bert_diffs}")
    print(f"Invalid records: {len(invalid_records)}")
    print(f"Verification report: {output_path}")


if __name__ == "__main__":
    main()
