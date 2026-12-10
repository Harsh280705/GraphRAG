import importlib.util
from pathlib import Path

import pytest

from src.evaluation import evaluation


SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "run_evaluation.py"
SPEC = importlib.util.spec_from_file_location("run_evaluation_script", SCRIPT_PATH)
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _valid_results():
    return {
        "questions_evaluated": 1,
        "retrieval": {
            "semantic": {
                "recall_at_5": 0.1,
                "recall_at_10": 0.2,
                "mrr": 0.3,
                "questions_evaluated": 1,
            },
            "sentence": {
                "recall_at_5": 0.1,
                "recall_at_10": 0.2,
                "mrr": 0.3,
                "questions_evaluated": 1,
            },
            "fixed": {
                "recall_at_5": 0.1,
                "recall_at_10": 0.2,
                "mrr": 0.3,
                "questions_evaluated": 1,
            },
            "semantic_with_graph_expansion": {
                "recall_at_5": 0.1,
                "recall_at_10": 0.2,
                "mrr": 0.3,
                "questions_evaluated": 1,
            },
        },
        "generation": {
            "questions_evaluated": 1,
            "rouge_l_mean": 0.1,
            "bert_score": {"precision": 0.5, "recall": 0.5, "f1": 0.5},
        },
    }


def test_question_loader_rejects_empty_list(tmp_path):
    path = tmp_path / "questions.json"
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        runner.load_questions_file(path)


def test_question_loader_requires_long_answer(tmp_path):
    path = tmp_path / "questions.json"
    path.write_text(
        '[{"question": "q", "long_answer": ""}]', encoding="utf-8"
    )
    with pytest.raises(ValueError, match="long_answer"):
        runner.load_questions_file(path)


def test_question_loader_accepts_usable_record(tmp_path):
    path = tmp_path / "questions.json"
    path.write_text(
        '[{"question": "q", "long_answer": "a"}]', encoding="utf-8"
    )
    assert len(runner.load_questions_file(path)) == 1


def test_output_path_is_protected_without_force(tmp_path):
    path = tmp_path / "results.json"
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        runner.check_output_path(path)
    runner.check_output_path(path, force=True)


def test_validate_results_accepts_complete_metrics():
    runner.validate_results(_valid_results())


def test_validate_results_rejects_null_generation_metrics():
    results = _valid_results()
    results["generation"]["bert_score"]["f1"] = None
    with pytest.raises(RuntimeError, match="BERTScore f1"):
        runner.validate_results(results)


def test_generation_checkpoint_roundtrip(tmp_path):
    questions = [{"question": "q", "long_answer": "a"}]
    digest = evaluation._questions_hash(questions)
    checkpoint = tmp_path / "checkpoint.json"
    records = {
        "0": {
            "index": 0,
            "question": "q",
            "reference": "a",
            "answer": "a",
            "rouge_l": 1.0,
            "status": "ok",
            "error": None,
        }
    }
    evaluation._save_generation_checkpoint(checkpoint, digest, records)
    loaded = evaluation._load_generation_checkpoint(checkpoint, digest)
    assert loaded == records


def test_generation_checkpoint_rejects_mismatched_questions(tmp_path):
    checkpoint = tmp_path / "checkpoint.json"
    evaluation._save_generation_checkpoint(
        checkpoint, evaluation._questions_hash([{"question": "q"}]), {}
    )
    with pytest.raises(RuntimeError, match="does not match"):
        evaluation._load_generation_checkpoint(
            checkpoint, evaluation._questions_hash([{"question": "other"}])
        )
