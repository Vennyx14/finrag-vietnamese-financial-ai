"""K55: without the sealed-ID file the evaluation runners refuse to run (fail closed).

Every test points the seal at a temporary path; the real sealed-ID file is never read.
A runner may still proceed without the file when every question it would ask is one of
the frozen development IDs (.codex/development_question_ids.json), as in a Codex worker
checkout whose question file is filtered to those IDs.
"""

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

import scripts.run_layer3_coverage as layer3_runner
import scripts.run_question_coverage as coverage_runner
import scripts.sample_holdout as holdout

REPO_ROOT = Path(__file__).resolve().parent.parent
TRACE_SCRIPT = REPO_ROOT / ".claude" / "skills" / "finrag-diagnose" / "scripts" / "trace_question.py"

DEV_IDS = [1, 2, 4]
SEALED_IDS = [3, 5]


def _write_dev_ids(path: Path, ids) -> Path:
    digest = hashlib.sha256(",".join(str(i) for i in sorted(ids)).encode("utf-8")).hexdigest()
    path.write_text(json.dumps({"ids": sorted(ids), "count": len(ids), "sha256": digest}), encoding="utf-8")
    return path


def _write_questions(path: Path, ids) -> Path:
    path.write_text(
        "\n".join(json.dumps({"id": i, "question": f"Câu hỏi {i}"}, ensure_ascii=False) for i in ids) + "\n",
        encoding="utf-8",
    )
    return path


@pytest.fixture
def no_seal(tmp_path, monkeypatch):
    """The sealed-ID file is missing; the frozen development IDs are DEV_IDS."""
    monkeypatch.setattr(holdout, "HOLDOUT_PATH", tmp_path / "holdout" / "holdout_v1_ids.json")
    monkeypatch.setattr(holdout, "DEVELOPMENT_IDS_PATH", _write_dev_ids(tmp_path / "dev_ids.json", DEV_IDS))
    return tmp_path


@pytest.fixture
def with_seal(no_seal):
    holdout.HOLDOUT_PATH.parent.mkdir(parents=True)
    holdout.HOLDOUT_PATH.write_text(json.dumps({"ids": SEALED_IDS, "report": {}}), encoding="utf-8")
    return no_seal


def test_load_ids_fails_closed_without_the_file(no_seal):
    assert not holdout.holdout_exists()
    with pytest.raises(holdout.SealedIdsMissing):
        holdout.load_ids()


def test_load_ids_reads_the_file(with_seal):
    assert holdout.holdout_exists()
    assert holdout.load_ids() == set(SEALED_IDS)


def test_sealed_ids_for_excludes_sealed_questions(with_seal):
    assert holdout.sealed_ids_for([1, 2, 3, 4, 5]) == {3, 5}


def test_sealed_ids_for_refuses_unknown_questions_without_the_file(no_seal):
    with pytest.raises(holdout.SealedIdsMissing):
        holdout.sealed_ids_for([1, 2, 3])


def test_sealed_ids_for_allows_development_only_questions_without_the_file(no_seal):
    assert holdout.sealed_ids_for([1, 4]) == set()


def test_development_ids_with_a_wrong_hash_do_not_count(no_seal):
    holdout.DEVELOPMENT_IDS_PATH.write_text(
        json.dumps({"ids": [1, 2, 3, 4, 5], "count": 5, "sha256": "bad"}), encoding="utf-8"
    )
    with pytest.raises(holdout.SealedIdsMissing):
        holdout.sealed_ids_for([1, 3])


def test_sample_holdout_main_still_sees_an_existing_seal(with_seal, capsys):
    assert holdout.main() == 1
    assert "Already sealed" in capsys.readouterr().out


def test_question_coverage_refuses_and_writes_nothing(no_seal, monkeypatch, capsys):
    questions = _write_questions(no_seal / "questions.jsonl", [1, 2, 3])
    output = no_seal / "manifests" / "question_coverage.csv"
    monkeypatch.setattr(coverage_runner, "QUESTIONS_PATH", questions)
    monkeypatch.setattr(coverage_runner, "OUTPUT_CSV_PATH", output)
    monkeypatch.setattr(coverage_runner, "FinRAGApplication", _no_app)
    assert coverage_runner.main() != 0
    assert "sealed" in capsys.readouterr().err.lower()
    assert not output.exists()


def test_question_coverage_runs_development_only_questions_without_the_file(no_seal, monkeypatch):
    questions = _write_questions(no_seal / "questions.jsonl", [1, 4])
    output = no_seal / "question_coverage.csv"
    asked = []
    monkeypatch.setattr(coverage_runner, "FinRAGApplication", lambda: _RecordingApp(asked))
    coverage_runner.run_coverage(questions_path=questions, output_csv_path=output)
    assert asked == ["Câu hỏi 1", "Câu hỏi 4"]
    assert output.exists()


def test_question_coverage_excludes_sealed_questions(with_seal, monkeypatch):
    questions = _write_questions(no_seal_path := with_seal / "questions.jsonl", [1, 2, 3, 4, 5])
    asked = []
    monkeypatch.setattr(coverage_runner, "FinRAGApplication", lambda: _RecordingApp(asked))
    coverage_runner.run_coverage(questions_path=questions, output_csv_path=no_seal_path.with_suffix(".csv"))
    assert asked == ["Câu hỏi 1", "Câu hỏi 2", "Câu hỏi 4"]


def test_layer3_runner_refuses_and_writes_nothing(no_seal, monkeypatch, capsys):
    questions = _write_questions(no_seal / "questions.jsonl", [1, 2, 3])
    manifests = no_seal / "manifests"
    details = no_seal / "layer3_run" / "details.jsonl"
    monkeypatch.setattr(layer3_runner, "QUESTIONS_PATH", questions)
    monkeypatch.setattr(layer3_runner, "MANIFESTS", manifests)
    monkeypatch.setattr(layer3_runner, "DETAILS_PATH", details)
    monkeypatch.setattr(layer3_runner, "FinRAGApplication", _no_app)
    assert layer3_runner.main(["--dry-run"]) != 0
    assert "sealed" in capsys.readouterr().err.lower()
    assert not manifests.exists() and not details.exists()


def _load_trace_module():
    spec = importlib.util.spec_from_file_location("trace_question_under_test", TRACE_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_trace_question_refuses_an_unknown_id_without_the_file(no_seal):
    trace = _load_trace_module()
    with pytest.raises(SystemExit) as stopped:
        trace.question_by_id(REPO_ROOT, 3)
    assert "sealed" in str(stopped.value).lower()


def test_trace_question_refuses_a_sealed_id(with_seal):
    trace = _load_trace_module()
    with pytest.raises(SystemExit) as stopped:
        trace.question_by_id(REPO_ROOT, 3)
    assert "sealed" in str(stopped.value).lower()


def _no_app(*args, **kwargs):
    raise AssertionError("the application must not start when the seal is missing")


class _RecordingApp:
    def __init__(self, asked):
        self.asked = asked

    def ask(self, question):
        self.asked.append(question)
        raise RuntimeError("not answered in this test")
