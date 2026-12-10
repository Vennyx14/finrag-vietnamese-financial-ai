"""P5.5: the one-time holdout scorer, on a synthetic fake holdout.

Every test builds its own sealed set, labels, report page and git repository under a
temporary path, and points the scorer's module constants at them; the real sealed-ID
file, labels and .env are never read. The application is a fake that returns scripted
responses, except in the silver check at the end, which runs the real application on
silver v2 (development data).
"""

import hashlib
import json
import logging
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

import scripts.compute_holdout_answers as calc
import scripts.evaluate_holdout as holdout
import scripts.evaluate_silver as silver
import scripts.sample_holdout as sample
from src.application.models import (
    CalculationDTO,
    ErrorCategory,
    FinRAGResponse,
    PlannerTraceDTO,
    ResponseStatus,
)
from tests.holdout_fakes import identity_label, operand, refusal_label, value_label, write_report

REPO_ROOT = Path(__file__).resolve().parent.parent

FACT, GROWTH, EXCLUDED_A, OUT_OF_SCOPE, EXCLUDED_B, REJECTED, OVER_REFUSED, WHICH_YEAR = range(86401, 86409)
SEALED = [FACT, GROWTH, EXCLUDED_A, OUT_OF_SCOPE, EXCLUDED_B, REJECTED, OVER_REFUSED, WHICH_YEAR]
EXCLUDED = frozenset({EXCLUDED_A, EXCLUDED_B})
MEASURED = [i for i in SEALED if i not in EXCLUDED]
QUESTIONS = {
    FACT: "Tổng tài sản của AAA cuối năm 2024 là bao nhiêu tỷ đồng? (giả lập 86401)",
    GROWTH: "Tăng trưởng doanh thu thuần của AAA năm 2024 là bao nhiêu phần trăm? (giả lập 86402)",
    EXCLUDED_A: "Câu đã bị lộ A (giả lập 86403)",
    OUT_OF_SCOPE: "Dự báo doanh thu của AAA năm 2026 là bao nhiêu? (giả lập 86404)",
    EXCLUDED_B: "Câu đã bị lộ B (giả lập 86405)",
    REJECTED: "Doanh thu thuần của AAA năm 2030 là bao nhiêu? (giả lập 86406)",
    OVER_REFUSED: "Doanh thu thuần của AAA năm 2024 là bao nhiêu đồng? (giả lập 86407)",
    WHICH_YEAR: "Năm nào AAA có doanh thu thuần cao nhất trong 2023 và 2024? (giả lập 86408)",
}
SEAL_TEMPLATE = """# Holdout v1 seal (test copy)

## P5 records

| Record | Value |
|---|---|
| Code freeze tag | `p5-freeze` |
| Code freeze commit | {commit} |
| Facts parquet SHA-256 | {facts} |
| Labels file | `data/processed/holdout/holdout_v1_labels.jsonl` |
| Labels file SHA-256 | {labels} |

## Evaluation log
"""
NOT_RECORDED = "not recorded yet"


def raw_labels():
    years = [operand("revenue_2024"), operand("revenue_2023")]
    return [
        identity_label(FACT, question=QUESTIONS[FACT]),
        value_label(GROWTH, years, [{"id": "g", "op": "pct_change", "args": ["revenue_2024", "revenue_2023"]}],
                    "percentage", question=QUESTIONS[GROWTH]),
        refusal_label(OUT_OF_SCOPE, "OUT_OF_SCOPE", "REFUSE_UNSUPPORTED", question=QUESTIONS[OUT_OF_SCOPE]),
        refusal_label(REJECTED, "NOT_IN_CORPUS", "REFUSE_INSUFFICIENT_EVIDENCE", question=QUESTIONS[REJECTED]),
        identity_label(OVER_REFUSED, "revenue_2024", "VND", question=QUESTIONS[OVER_REFUSED]),
        value_label(WHICH_YEAR, years,
                    [{"id": "w", "op": "argmax", "args": ["revenue_2024", "revenue_2023"], "labels": ["2024", "2023"]}],
                    "tỷ đồng", question=QUESTIONS[WHICH_YEAR],
                    answer_label_spellings={"2024": ["2024", "năm 2024"], "2023": ["2023"]}),
    ]


def answer(value, unit="VND", label=None, layer=None):
    planner = None
    if layer == "llm":
        planner = PlannerTraceDTO(layer="llm", outcome="program", cached=False, prompt_tokens=900,
                                  completion_tokens=100, latency_ms=250.0)
    return FinRAGResponse(
        query="q",
        status=ResponseStatus.SUCCESS,
        calculation=CalculationDTO(metric="m", display_name="m", operation="identity", formula="m", value=value,
                                   formatted_value="x", raw_value_display="x", unit=unit, answer_label=label),
        planner=planner,
        is_trusted=True,
        latency_ms=12.0,
    )


def refusal(category, status=ResponseStatus.ERROR):
    return FinRAGResponse(query="q", status=status, error_category=category, error_message="x", is_trusted=False,
                          latency_ms=4.0)


def scripted(which_year_label="2024", answer_over_refused=False):
    return {
        QUESTIONS[FACT]: answer(2_998_867_342_581.0),
        QUESTIONS[GROWTH]: answer(0.25, unit="ratio"),
        QUESTIONS[OUT_OF_SCOPE]: refusal(ErrorCategory.USER_INPUT_ERROR),
        QUESTIONS[REJECTED]: refusal(ErrorCategory.VERIFICATION_REJECTED, ResponseStatus.REJECTED),
        QUESTIONS[OVER_REFUSED]: (answer(500_000_000_000.0, layer="llm") if answer_over_refused
                                  else refusal(ErrorCategory.DATA_NOT_FOUND)),
        QUESTIONS[WHICH_YEAR]: answer(500_000_000_000.0, label=which_year_label),
    }


class FakeApp:
    def __init__(self, responses):
        self.responses = responses
        self.asked = []

    def ask(self, question):
        self.asked.append(question)
        if question not in self.responses:
            raise RuntimeError("no scripted answer")
        return self.responses[question]


FAKE_LLM_STATE = {
    "inner": SimpleNamespace(provider="fake", model="fake-model", http_requests=1, cache_hits=0),
    "provider": SimpleNamespace(budget=7000, waited_s=0.0),
    "planner": SimpleNamespace(system_prompt_sha256="0" * 64, temperature=0.0, max_tokens=2048),
}


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Holdout:
    """A frozen checkout with a sealed set, labels and records, as the coordinator would prepare it."""

    def __init__(self, repo, monkeypatch):
        self.repo = repo
        self.monkeypatch = monkeypatch
        self.holdout_dir = repo / "data" / "processed" / "holdout"
        self.labels_path = self.holdout_dir / "holdout_v1_labels.jsonl"
        self.seal_doc = repo / "docs" / "holdout_v1_seal.md"
        self.facts = repo / "data" / "processed" / "financial_facts.parquet"
        self.app_responses = scripted()
        self.llm_state = None
        self.built = []

    def commit(self, message):
        git(self.repo, "add", "-A")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", message)

    def write_seal(self, commit=NOT_RECORDED, facts=NOT_RECORDED, labels=NOT_RECORDED):
        self.seal_doc.write_text(SEAL_TEMPLATE.format(commit=commit, facts=facts, labels=labels), encoding="utf-8")

    def write_labels(self, labels, fill=True):
        rows = []
        for label in labels:
            rows.append(calc.filled_label(label, calc.check_label(label, self.repo)) if fill else label)
        self.labels_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")

    def record(self, **values):
        """Record the freeze commit and hashes in the seal doc and commit it (Markdown only)."""
        current = {"commit": f"`{git(self.repo, 'rev-parse', 'p5-freeze^{commit}')}`",
                   "facts": f"`{sha256(self.facts)}`", "labels": f"`{sha256(self.labels_path)}`"}
        current.update(values)
        self.write_seal(**current)
        self.commit("docs: record P5 values")

    def labels(self):
        return [json.loads(line) for line in self.labels_path.read_text(encoding="utf-8").splitlines()]

    def run(self, *argv):
        return holdout.main(list(argv))

    def written(self):
        return sorted(p.name for p in self.holdout_dir.iterdir() if p.name not in ("holdout_v1_ids.json", "holdout_v1_labels.jsonl"))

    def fake_build(self, configuration, *, cache_dir, tpm):
        self.built.append((configuration, cache_dir))
        state = self.llm_state if configuration == "layer3-on" else None
        return FakeApp(self.app_responses), state


@pytest.fixture
def fake(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / ".gitignore").write_text("data/processed/**\ndata/external/**\n", encoding="utf-8")
    (repo / "code.py").write_text("ANSWER = 1\n", encoding="utf-8")
    (repo / "docs").mkdir()
    h = Holdout(repo, monkeypatch)
    h.write_seal()
    h.commit("code to freeze")
    git(repo, "tag", "p5-freeze")

    write_report(repo)
    questions = repo / "data" / "external" / "ViFinQA" / "questions" / "questions.jsonl"
    questions.parent.mkdir(parents=True)
    extra = {1: "Câu hỏi phát triển 1", 2: "Câu hỏi phát triển 2"}
    questions.write_text("".join(json.dumps({"id": i, "question": q}, ensure_ascii=False) + "\n"
                                 for i, q in {**extra, **QUESTIONS}.items()), encoding="utf-8")
    h.holdout_dir.mkdir(parents=True)
    (h.holdout_dir / "holdout_v1_ids.json").write_text(json.dumps({"ids": SEALED, "report": {}}), encoding="utf-8")
    h.facts.write_bytes(b"facts frozen with the code")
    h.write_labels(raw_labels())
    h.record()

    for name, value in {
        "GIT_CWD": repo,
        "HOLDOUT_DIR": h.holdout_dir,
        "SEALED_IDS_PATH": h.holdout_dir / "holdout_v1_ids.json",
        "LABELS_PATH": h.labels_path,
        "RUN_LOG_PATH": h.holdout_dir / "holdout_v1_run_log.jsonl",
        "LLM_CACHE_DIR": h.holdout_dir / "llm_cache",
        "SEAL_DOC_PATH": h.seal_doc,
        "QUESTIONS_PATH": questions,
        "FACTS_PATH": h.facts,
        "SOURCE_ROOT": repo,
        "EXCLUDED_SEALED_IDS": EXCLUDED,
        "EXPECTED_QUESTIONS": len(MEASURED),
        "SEALED_IDS_SHA256": sample.seal_hash(SEALED),
    }.items():
        monkeypatch.setattr(holdout, name, value)
    monkeypatch.setattr(holdout, "build_application", h.fake_build)
    return h


def refused(h, capsys, *argv):
    code = h.run(*(argv or ("--configuration", "layer3-off")))
    err = capsys.readouterr().err
    assert code == 2, err
    assert "REFUSED" in err
    assert h.written() == []
    assert not (h.holdout_dir / "llm_cache").exists()
    return err


def walk(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from walk(item)
    else:
        yield value


def printed_summary(out):
    return json.loads(out[out.index("{"):out.rindex("}") + 1])


def assert_aggregate_only(out):
    for qid, text in QUESTIONS.items():
        assert text not in out
        assert f"giả lập {qid}" not in out
    assert "HV1_" not in out
    summary = printed_summary(out)
    for item in walk(summary):
        assert item not in SEALED and str(item) not in {str(i) for i in SEALED}
    return summary


# --- Preflight: what must hold before the one run -------------------------------------------


def test_preflight_passes_after_a_markdown_only_commit_and_writes_nothing(fake, capsys):
    assert git(fake.repo, "rev-parse", "HEAD") != git(fake.repo, "rev-parse", "p5-freeze^{commit}")
    assert fake.run("--configuration", "layer3-off", "--preflight-only") == 0
    assert "Preflight passed: 6 labelled questions" in capsys.readouterr().out
    assert fake.written() == [] and fake.built == []


def test_refuses_without_the_sealed_id_file(fake, capsys):
    (fake.holdout_dir / "holdout_v1_ids.json").unlink()
    assert "sealed-ID file is missing" in refused(fake, capsys)


def test_refuses_a_sealed_id_file_that_fails_the_seal_hash(fake, capsys):
    (fake.holdout_dir / "holdout_v1_ids.json").write_text(json.dumps({"ids": SEALED[:-1]}), encoding="utf-8")
    assert "seal hash" in refused(fake, capsys)


def test_refuses_without_the_labels_file(fake, capsys):
    fake.labels_path.unlink()
    assert "labels file is missing" in refused(fake, capsys)


def test_refuses_labels_changed_after_their_hash_was_recorded(fake, capsys):
    labels = fake.labels()
    labels[0]["note"] = "edited after freezing"
    fake.labels_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in labels), encoding="utf-8")
    assert "differs from the hash recorded" in refused(fake, capsys)


def test_refuses_when_the_labels_hash_is_not_recorded(fake, capsys):
    fake.record(labels=NOT_RECORDED)
    assert "Labels file SHA-256" in refused(fake, capsys)


def test_refuses_a_label_for_an_excluded_question(fake, capsys):
    exposed = identity_label(EXCLUDED_A, question=QUESTIONS[EXCLUDED_A])
    fake.write_labels(raw_labels() + [exposed])
    fake.record()
    assert "excluded question" in refused(fake, capsys)


def test_refuses_when_the_excluded_ids_are_not_sealed(fake, monkeypatch, capsys):
    monkeypatch.setattr(holdout, "EXCLUDED_SEALED_IDS", frozenset({3, 5}))
    assert "exclusion cannot be applied" in refused(fake, capsys)


def test_refuses_when_the_question_count_is_not_the_expected_one(fake, monkeypatch, capsys):
    monkeypatch.setattr(holdout, "EXPECTED_QUESTIONS", 244)
    assert "not 244" in refused(fake, capsys)


def test_refuses_labels_that_miss_a_measured_question(fake, capsys):
    fake.write_labels(raw_labels()[:-1])
    fake.record()
    assert "1 missing" in refused(fake, capsys)


def test_refuses_a_label_whose_question_text_differs(fake, capsys):
    labels = raw_labels()
    labels[0]["question"] = QUESTIONS[FACT].replace("tỷ đồng", "triệu đồng")
    fake.write_labels(labels)
    fake.record()
    err = refused(fake, capsys)
    assert "exact question text" in err and "triệu đồng" not in err


@pytest.mark.parametrize(
    "exact, code",
    [("2.998867342581", "gold_mismatch"), ("2998.86734258", "not_filled")],  # a scale slip; a rounded value
)
def test_refuses_a_label_that_does_not_recompute(fake, capsys, exact, code):
    labels = fake.labels()
    labels[0]["gold_value_exact"], labels[0]["gold_value"] = exact, float(exact)
    fake.labels_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in labels), encoding="utf-8")
    fake.record()
    err = refused(fake, capsys)
    assert "recomputation" in err and code in err


def test_refuses_a_dirty_working_tree(fake, capsys):
    (fake.repo / "scratch.txt").write_text("untracked", encoding="utf-8")
    assert "not clean" in refused(fake, capsys)


def test_refuses_without_the_freeze_tag(fake, capsys):
    git(fake.repo, "tag", "-d", "p5-freeze")
    assert "freeze tag p5-freeze does not exist" in refused(fake, capsys)


def test_refuses_when_the_seal_doc_records_another_freeze_commit(fake, capsys):
    fake.record(commit=f"`{'1' * 40}`")
    assert "does not record the commit" in refused(fake, capsys)


def test_refuses_code_changed_after_the_freeze(fake, capsys):
    (fake.repo / "code.py").write_text("ANSWER = 2\n", encoding="utf-8")
    fake.commit("change code after the freeze")
    assert "non-Markdown" in refused(fake, capsys)


def test_refuses_code_renamed_to_markdown_after_the_freeze(fake, capsys):
    git(fake.repo, "mv", "code.py", "docs/code.md")
    fake.commit("hide a code change as a Markdown rename")
    assert "non-Markdown" in refused(fake, capsys)


def test_refuses_facts_that_differ_from_the_frozen_ones(fake, capsys):
    fake.facts.write_bytes(b"facts rebuilt after the freeze")
    assert "facts parquet differs" in refused(fake, capsys)


def track_at_the_freeze(h, path):
    """Force-add a file under the holdout folder and move the freeze onto that commit (review finding 3)."""
    git(h.repo, "add", "-f", str(path))
    h.commit("track a holdout file by mistake")
    git(h.repo, "tag", "-f", "p5-freeze")
    h.record()


def test_refuses_an_output_file_that_git_tracks(fake, capsys):
    tracked = fake.holdout_dir / "holdout_v1_summary_layer3-off.json"
    tracked.write_text("{}", encoding="utf-8")
    track_at_the_freeze(fake, tracked)
    before = fake.written()
    assert fake.run("--configuration", "layer3-off") == 2
    assert "tracked" in capsys.readouterr().err
    assert fake.written() == before and tracked.read_text(encoding="utf-8") == "{}"


def test_refuses_when_the_sealed_id_file_is_tracked(fake, capsys):
    track_at_the_freeze(fake, fake.holdout_dir / "holdout_v1_ids.json")
    assert "tracked" in refused(fake, capsys)


def test_refuses_an_output_path_given_through_a_detour(fake, monkeypatch, capsys):
    # Codex round 2: every output and lock path is checked as given, not only as resolved.
    detour = fake.holdout_dir / ".." / fake.holdout_dir.name / "holdout_v1_run_log.jsonl"
    monkeypatch.setattr(holdout, "RUN_LOG_PATH", detour)
    assert "canonical" in refused(fake, capsys)


@pytest.mark.skipif(os.name != "nt", reason="Windows junctions require Windows")
def test_refuses_an_output_folder_that_is_a_junction(fake, capsys):
    outside = fake.repo / "docs" / "cache"
    outside.mkdir()
    created = subprocess.run(["cmd", "/c", "mklink", "/J", str(fake.holdout_dir / "llm_cache"), str(outside)],
                             capture_output=True, text=True)
    if created.returncode != 0:
        pytest.skip("Windows junction creation unavailable: " + created.stderr.strip())
    assert fake.run("--configuration", "layer3-off") == 2
    assert "junction" in capsys.readouterr().err
    assert list(outside.iterdir()) == [] and not (fake.holdout_dir / "holdout_v1_run.lock").exists()


def test_refuses_an_output_file_that_is_a_symlink(fake, capsys):
    target = fake.repo / "docs" / "results.md"
    target.write_text("tracked place", encoding="utf-8")
    link = fake.holdout_dir / "holdout_v1_results_layer3-off.jsonl"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlinks unavailable")
    assert fake.run("--configuration", "layer3-off") == 2
    capsys.readouterr()
    assert target.read_text(encoding="utf-8") == "tracked place" and link.is_symlink()


def test_refuses_outputs_that_git_would_track(fake, monkeypatch, capsys):
    outputs = fake.repo / "outputs"
    monkeypatch.setattr(holdout, "HOLDOUT_DIR", outputs)
    monkeypatch.setattr(holdout, "RUN_LOG_PATH", outputs / "holdout_v1_run_log.jsonl")
    assert "gitignored" in refused(fake, capsys)
    assert not outputs.exists()


def test_an_unexpected_preflight_failure_is_reported_by_type_only(fake, monkeypatch, capsys):
    def denied(ids):
        raise PermissionError(13, "Permission denied", "data/external/ViFinQA/financial_statements/AAA/2024/x.txt")

    monkeypatch.setattr(holdout, "load_questions", denied)
    err = refused(fake, capsys)
    assert "PermissionError" in err and "AAA" not in err and "financial_statements" not in err


def test_a_failure_while_scoring_prints_its_type_only(fake, monkeypatch, capsys):
    def broken(results, meta, llm):
        raise RuntimeError("detail about AAA 2024")

    monkeypatch.setattr(holdout, "summarize", broken)
    assert fake.run("--configuration", "layer3-off") == 1
    captured = capsys.readouterr()
    assert "RuntimeError" in captured.err and "AAA" not in captured.out + captured.err
    log = [json.loads(line) for line in (fake.holdout_dir / "holdout_v1_run_log.jsonl").read_text().splitlines()]
    assert [e["event"] for e in log] == ["started", "aborted"]
    assert not (fake.holdout_dir / "holdout_v1_run.lock").exists()


def test_an_unreadable_label_source_refuses_by_error_code(fake, capsys):
    source = fake.repo / "data" / "external" / "ViFinQA" / "financial_statements" / "AAA" / "2024"
    ocr = next(source.rglob("*_extracted.txt"))
    ocr.write_bytes(ocr.read_bytes() + b"\n===== PAGE 9 =====\n\xff\xfe bad bytes")
    err = refused(fake, capsys)
    assert "source_unreadable" in err and "financial_statements" not in err


# --- The run: aggregate output only ---------------------------------------------------------


def test_run_prints_aggregate_scores_only(fake, capsys):
    assert fake.run("--configuration", "layer3-off") == 0
    out = capsys.readouterr().out
    summary = assert_aggregate_only(out)
    overall = summary["overall"]
    assert overall["questions"] == 6
    assert overall["answered"]["count"] == 3
    assert overall["safe_answers"]["count"] == 3
    assert overall["verified_wrong"] == {"count": 0, "of": 3, "rate": 0.0, "wilson_95": [0.0, 0.5615]}
    assert overall["answerable"] == 4 and overall["over_refusals"]["count"] == 1
    assert overall["correct_refusals"] == 1 and overall["wrong_refusals"] == 1
    assert overall["refused_any_kind_on_refusal_labels"] == 2
    assert summary["gate"]["verdict"] == "FAIL_SAMPLE_SIZE_ONLY"
    assert summary["per_question_type"]["filter"]["answered"]["count"] == 1
    assert summary["per_company_group"]["non_bank"]["questions"] == 6
    assert summary["label_note"].endswith("no person verified them.")
    assert "Row for the evaluation log" in out and "gate FAIL_SAMPLE_SIZE_ONLY" in out


def test_each_verdict_names_the_layers_it_decides(fake, capsys):
    # Owner decision 2026-11-27: layer 3 off decides layers 0-2; layer 3 on, with the comparison, decides layer 3.
    assert fake.run("--configuration", "layer3-off") == 0
    assert "layers 0-2" in printed_summary(capsys.readouterr().out)["gate"]["applies_to"]
    fake.llm_state = FAKE_LLM_STATE
    assert fake.run("--configuration", "layer3-on") == 0
    gate = printed_summary(capsys.readouterr().out)["gate"]
    assert "layer 3" in gate["applies_to"] and "comparison" in gate["applies_to"]
    assert "2026-11-27" in gate["rule"]


def test_per_question_results_go_only_to_the_gitignored_folder(fake, capsys):
    assert fake.run("--configuration", "layer3-off") == 0
    capsys.readouterr()
    assert fake.written() == ["holdout_v1_results_layer3-off.jsonl", "holdout_v1_run_log.jsonl",
                              "holdout_v1_summary_layer3-off.json"]
    results = [json.loads(line) for line in
               (fake.holdout_dir / "holdout_v1_results_layer3-off.jsonl").read_text(encoding="utf-8").splitlines()]
    assert sorted(r["case_id"] for r in results) == sorted(f"HV1_{i:04d}" for i in MEASURED)
    assert all("question" not in r for r in results)
    assert git(fake.repo, "status", "--porcelain") == ""
    log = [json.loads(line) for line in (fake.holdout_dir / "holdout_v1_run_log.jsonl").read_text().splitlines()]
    assert [e["event"] for e in log] == ["started", "completed"]


def test_a_wrong_year_with_the_right_amount_is_a_wrong_answer(fake, capsys):
    fake.app_responses = scripted(which_year_label="2023")
    assert fake.run("--configuration", "layer3-off") == 0
    summary = assert_aggregate_only(capsys.readouterr().out)
    assert summary["overall"]["wrong_answers"] == 1
    assert summary["gate"]["verdict"] == "FAIL"


def test_a_crashing_answer_is_counted_and_not_shown(fake, capsys):
    del fake.app_responses[QUESTIONS[GROWTH]]
    assert fake.run("--configuration", "layer3-off") == 0
    summary = assert_aggregate_only(capsys.readouterr().out)
    assert summary["overall"]["crashes"] == 1 and summary["overall"]["over_refusals"]["count"] == 2


def test_application_logs_are_silenced_during_the_sealed_run(fake, monkeypatch, caplog, capsys):
    class LoggingApp(FakeApp):
        def ask(self, question):
            logging.getLogger("src.application.service").error("unclassified error for %s", question)
            return super().ask(question)

    monkeypatch.setattr(holdout, "build_application",
                        lambda configuration, *, cache_dir, tpm: (LoggingApp(scripted()), None))
    with caplog.at_level(logging.DEBUG):
        assert fake.run("--configuration", "layer3-off") == 0
    assert "giả lập" not in caplog.text
    assert_aggregate_only(capsys.readouterr().out)
    assert logging.getLogger().isEnabledFor(logging.ERROR)  # restored after the run


# --- Once only ------------------------------------------------------------------------------


def test_a_configuration_runs_once_unless_the_owner_approves_a_rerun(fake, capsys):
    assert fake.run("--configuration", "layer3-off") == 0
    capsys.readouterr()
    log_path = fake.holdout_dir / "holdout_v1_run_log.jsonl"
    before = log_path.read_text(encoding="utf-8")
    assert fake.run("--configuration", "layer3-off") == 2
    assert "already been run" in capsys.readouterr().err
    assert log_path.read_text(encoding="utf-8") == before
    assert fake.run("--configuration", "layer3-off", "--owner-approved-rerun", "owner said yes on 2026-12-01") == 0
    capsys.readouterr()
    log = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert [e["event"] for e in log] == ["started", "completed", "started", "completed"]
    assert log[-1]["owner_approved_rerun"] == "owner said yes on 2026-12-01"
    kept = [p.name for p in fake.holdout_dir.iterdir() if ".superseded-" in p.name]
    assert len(kept) == 2  # the first run's results and summary are kept


def test_the_other_configuration_is_still_allowed(fake, capsys):
    assert fake.run("--configuration", "layer3-off") == 0
    fake.llm_state = FAKE_LLM_STATE
    assert fake.run("--configuration", "layer3-on", "--preflight-only") == 0
    capsys.readouterr()


def test_an_aborted_run_prints_no_score_and_may_be_started_again(fake, monkeypatch, capsys):
    monkeypatch.setattr(holdout, "ask_all", lambda app, items, configuration: ([], "LLMRateLimitError"))
    assert fake.run("--configuration", "layer3-on") == 1
    captured = capsys.readouterr()
    assert "ABORTED" in captured.err and "overall" not in captured.out
    log = [json.loads(line) for line in (fake.holdout_dir / "holdout_v1_run_log.jsonl").read_text().splitlines()]
    assert [(e["event"], e.get("stop")) for e in log] == [("started", None), ("aborted", "LLMRateLimitError")]
    assert not (fake.holdout_dir / "holdout_v1_results_layer3-on.jsonl").exists()
    assert fake.run("--configuration", "layer3-on", "--preflight-only") == 0


def test_a_run_that_never_logged_its_end_blocks_a_second_run(fake, capsys):
    (fake.holdout_dir / "holdout_v1_run_log.jsonl").write_text(
        json.dumps({"event": "started", "configuration": "layer3-off"}) + "\n", encoding="utf-8")
    assert fake.run("--configuration", "layer3-off") == 2
    assert "already been run (started)" in capsys.readouterr().err


def test_results_left_without_a_run_log_block_a_run(fake, capsys):
    orphan = fake.holdout_dir / "holdout_v1_results_layer3-off.jsonl"
    orphan.write_text('{"case_id": "x"}\n', encoding="utf-8")
    assert fake.run("--configuration", "layer3-off") == 2
    assert "already been run" in capsys.readouterr().err
    assert fake.written() == ["holdout_v1_results_layer3-off.jsonl"]
    assert fake.run("--configuration", "layer3-off", "--owner-approved-rerun", "owner, 2026-12-01: log was lost") == 0
    capsys.readouterr()
    assert any(".superseded-" in name for name in fake.written())  # the orphan is kept, not overwritten


@pytest.mark.parametrize("name", ["holdout_v1_summary_layer3-on.json", "holdout_v1_results_layer3-on.jsonl.superseded-20261201T000000Z"])
def test_any_earlier_output_of_the_configuration_blocks_a_run(fake, capsys, name):
    (fake.holdout_dir / name).write_text("{}", encoding="utf-8")
    fake.llm_state = FAKE_LLM_STATE
    assert fake.run("--configuration", "layer3-on") == 2
    assert "already been run" in capsys.readouterr().err
    assert fake.written() == [name]


def test_a_held_run_lock_blocks_a_second_invocation(fake, capsys):
    lock = fake.holdout_dir / "holdout_v1_run.lock"
    lock.write_text("held by another run", encoding="utf-8")
    assert fake.run("--configuration", "layer3-off") == 2
    assert "lock" in capsys.readouterr().err
    assert lock.read_text(encoding="utf-8") == "held by another run"
    assert fake.written() == ["holdout_v1_run.lock"] and fake.built == []


def test_the_run_lock_is_released_after_a_run_a_preflight_and_a_refusal(fake, capsys):
    lock = fake.holdout_dir / "holdout_v1_run.lock"
    assert fake.run("--configuration", "layer3-off", "--preflight-only") == 0
    assert not lock.exists()
    assert fake.run("--configuration", "layer3-off") == 0
    assert not lock.exists()
    assert fake.run("--configuration", "layer3-off") == 2  # refused after the lock was taken
    assert not lock.exists()
    capsys.readouterr()


def test_the_lock_is_taken_before_the_run_state_is_read(fake, monkeypatch, capsys):
    lock = fake.holdout_dir / "holdout_v1_run.lock"
    real_read = holdout.read_run_log

    def read_under_lock():
        assert lock.exists(), "the run state was read without holding the run lock"
        return real_read()

    monkeypatch.setattr(holdout, "read_run_log", read_under_lock)
    assert fake.run("--configuration", "layer3-off", "--preflight-only") == 0
    capsys.readouterr()


def test_an_interrupted_run_releases_the_lock(fake, monkeypatch, capsys):
    def interrupted(app, items, configuration):
        raise KeyboardInterrupt

    monkeypatch.setattr(holdout, "ask_all", interrupted)
    assert fake.run("--configuration", "layer3-off") == 1
    capsys.readouterr()
    assert not (fake.holdout_dir / "holdout_v1_run.lock").exists()
    log = [json.loads(line) for line in (fake.holdout_dir / "holdout_v1_run_log.jsonl").read_text().splitlines()]
    assert [e["event"] for e in log] == ["started", "aborted"]


def test_an_empty_rerun_note_is_refused(fake, capsys):
    with pytest.raises(SystemExit):
        fake.run("--configuration", "layer3-off", "--owner-approved-rerun", " ")
    capsys.readouterr()


# --- Layer 3 on -----------------------------------------------------------------------------


def test_layer3_on_reports_llm_use_and_the_comparison_with_layer3_off(fake, capsys):
    assert fake.run("--configuration", "layer3-off") == 0
    capsys.readouterr()
    fake.app_responses = scripted(answer_over_refused=True)
    fake.llm_state = FAKE_LLM_STATE
    assert fake.run("--configuration", "layer3-on") == 0
    summary = assert_aggregate_only(capsys.readouterr().out)
    assert summary["comparison"] == {
        "questions_compared": 6, "answered_off": 3, "answered_on": 4, "safe_answers_off": 3, "safe_answers_on": 4,
        "newly_answered_on": 1, "no_longer_answered_on": 0, "correct_off_not_correct_on": 0,
        "verified_wrong_on_not_off": 0,
    }
    assert summary["llm"]["calls"] == 1 and summary["llm"]["fresh_calls"] == 1
    assert summary["llm"]["tokens_fresh"] == {"prompt": 900, "completion": 100}
    assert summary["answered_by_layer"]["llm"] == 1
    assert fake.built[-1] == ("layer3-on", fake.holdout_dir / "llm_cache")


def test_layer3_on_builds_the_planner_with_the_holdout_cache(monkeypatch, tmp_path):
    seen = {}

    class FakeProvider:
        model, provider, cache, http_requests, cache_hits = "fake-model", "fake", None, 0, 0

        @classmethod
        def from_env(cls, *, cache_dir):
            seen["cache_dir"] = cache_dir
            return cls()

    class RecordingApp:
        def __init__(self, parquet_path=None, llm_planner=None):
            seen["planner"] = llm_planner

    monkeypatch.setattr(holdout, "OpenAICompatibleProvider", FakeProvider)
    monkeypatch.setattr(holdout, "FinRAGApplication", RecordingApp)
    app, state = holdout.build_application("layer3-on", cache_dir=tmp_path / "holdout_cache", tpm=7000)
    assert seen["cache_dir"] == tmp_path / "holdout_cache"
    assert isinstance(seen["planner"], holdout.LLMPlanner)
    assert isinstance(state["provider"], holdout.PacedProvider) and state["provider"].budget == 7000
    app, state = holdout.build_application("layer3-off", cache_dir=tmp_path, tpm=7000)
    assert state is None and seen["planner"] is None


# --- Scoring --------------------------------------------------------------------------------


def frozen(label, root):
    return calc.filled_label(label, calc.check_label(label, root))


@pytest.fixture
def root(tmp_path):
    write_report(tmp_path)
    return tmp_path


def test_score_matches_silver_logic(root):
    label = frozen(identity_label(1), root)
    assert holdout.score_holdout_case(label, answer(2_998_867_342_581.0)) == "CORRECT"
    assert holdout.score_holdout_case(label, answer(2_998_867_342.581)) == "WRONG_ANSWER"  # 1000x off
    assert holdout.score_holdout_case(label, refusal(ErrorCategory.DATA_NOT_FOUND)) == "OVER_REFUSAL"
    rejected = refusal(ErrorCategory.VERIFICATION_REJECTED, ResponseStatus.REJECTED)
    assert holdout.score_holdout_case(label, rejected) == "OVER_REFUSAL"


def test_a_misread_digit_is_wrong_under_the_default_tolerance(root):
    label = frozen(identity_label(2), root)
    assert holdout.score_holdout_case(label, answer(2_998_877_342_581.0)) == "WRONG_ANSWER"  # 10 million off


def test_refusal_of_another_kind_is_a_wrong_refusal_not_a_wrong_answer():
    label = refusal_label(3, "NOT_IN_CORPUS", "REFUSE_INSUFFICIENT_EVIDENCE")
    rejected = refusal(ErrorCategory.VERIFICATION_REJECTED, ResponseStatus.REJECTED)
    assert holdout.score_holdout_case(label, rejected) == "WRONG_REFUSAL"
    assert holdout.score_holdout_case(label, refusal(ErrorCategory.DATA_NOT_FOUND)) == "CORRECT"
    assert holdout.score_holdout_case(label, answer(1.0)) == "OVER_ANSWER"


def test_per_share_and_percentage_point_labels_use_the_scorer_units(root):
    eps = frozen(identity_label(4, "eps_2024", "đồng/cổ phiếu"), root)
    assert holdout.score_holdout_case(eps, answer(1234.0)) == "CORRECT"
    assert holdout.score_holdout_case(eps, answer(1_234_000.0)) == "WRONG_ANSWER"
    margins = [operand("margin_2024"), operand("margin_2023")]
    points = frozen(value_label(5, margins, [{"id": "d", "op": "difference", "args": ["margin_2024", "margin_2023"]}],
                                "percentage_points"), root)
    assert holdout.score_holdout_case(points, answer(0.0158, unit="ratio")) == "CORRECT"


def test_entity_answers_must_name_an_accepted_label(root):
    years = [operand("revenue_2024"), operand("revenue_2023")]
    label = frozen(value_label(6, years, [{"id": "w", "op": "argmax", "args": ["revenue_2024", "revenue_2023"],
                                           "labels": ["2024", "2023"]}], "tỷ đồng",
                               answer_label_spellings={"2024": ["2024", "năm 2024"], "2023": ["2023"]}), root)
    assert holdout.score_holdout_case(label, answer(5e11, label="Năm  2024")) == "CORRECT"
    assert holdout.score_holdout_case(label, answer(5e11, label="2023")) == "WRONG_ANSWER"
    assert holdout.score_holdout_case(label, answer(5e11, label=None)) == "WRONG_ANSWER"


def paired_label():
    """Two readings, (A, 100 tỷ) and (B, 90 tỷ), as the calculator stores them (review finding 7)."""
    return {
        "expected_system_behavior": "RESOLVE_AND_CALCULATE", "ground_truth_status": "AMBIGUOUS",
        "gold_value": 100.0, "gold_value_exact": "100", "gold_unit": "tỷ đồng", "alternatives": {"OTHER": "90"},
        "numeric_tolerance": {"rel_tol": 1e-9, "abs_tol": 1e-9},
        "accepted_answers": [{"reading": "gold", "value_exact": "100", "labels": ["A", "công ty A"]},
                             {"reading": "OTHER", "value_exact": "90", "labels": ["B"]}],
    }


@pytest.mark.parametrize(
    "value, name, outcome",
    [(100e9, "A", "CORRECT"), (100e9, "Công ty A", "CORRECT"), (90e9, "B", "CORRECT"),
     (90e9, "A", "WRONG_ANSWER"), (100e9, "B", "WRONG_ANSWER"), (95e9, "A", "WRONG_ANSWER")],
)
def test_an_ambiguous_selection_accepts_only_a_value_with_its_own_name(value, name, outcome):
    assert holdout.score_holdout_case(paired_label(), answer(value, label=name)) == outcome


def test_a_refusal_of_a_paired_label_is_still_scored_as_a_refusal():
    assert holdout.score_holdout_case(paired_label(), refusal(ErrorCategory.DATA_NOT_FOUND)) == "OVER_REFUSAL"


def test_an_answer_without_a_number_is_wrong(root):
    label = frozen(identity_label(7), root)
    assert holdout.score_holdout_case(label, answer(None)) == "WRONG_ANSWER"
    assert holdout.score_holdout_case(refusal_label(8, "OUT_OF_SCOPE", "REFUSE_UNSUPPORTED"), answer(None)) == "OVER_ANSWER"


# --- Wilson and the gate --------------------------------------------------------------------


def test_wilson_matches_the_silver_scorer():
    for k, n in [(0, 73), (1, 110), (5, 10), (37, 42)]:
        low, high = holdout.wilson(k, n)
        assert [round(low, 4), round(high, 4)] == list(silver.wilson_interval(k, n))


def test_answered_questions_needed_for_the_gate():
    assert [holdout.min_answered(w) for w in (0, 1, 2)] == [73, 110, 142]  # docs/development_plan.md P5


@pytest.mark.parametrize(
    "answered, wrong, verdict, within",
    [
        (0, 0, "FAIL_SAMPLE_SIZE_ONLY", False),
        (36, 0, "FAIL_SAMPLE_SIZE_ONLY", False),
        (72, 0, "FAIL_SAMPLE_SIZE_ONLY", False),
        (73, 0, "PASS", True),
        (200, 0, "PASS", True),
        (50, 1, "FAIL", False),
        (300, 1, "FAIL", True),  # P5.1: any wrong answer means the layer is not enabled
    ],
)
def test_gate_verdicts(answered, wrong, verdict, within):
    gate = holdout.gate_verdict(answered, wrong)
    assert gate["verdict"] == verdict
    assert gate["upper_bound_within_limit"] is within


# --- Silver through the same code path ------------------------------------------------------


@pytest.fixture
def no_seal(tmp_path, monkeypatch):
    """The real sealed-ID file is never read: the seal points at a temporary path."""
    monkeypatch.setattr(sample, "HOLDOUT_PATH", tmp_path / "missing" / "holdout_v1_ids.json")
    return tmp_path


def silver_case(case_id, qid, question):
    return {"case_id": case_id, "source_question_id": qid, "question": question, "question_origin": "verbatim",
            "expected_system_behavior": "RESOLVE_AND_CALCULATE", "ground_truth_status": "ANSWERABLE",
            "gold_value": 2.0, "gold_unit": "tỷ đồng", "alternatives": {},
            "numeric_tolerance": {"rel_tol": 1e-4, "abs_tol": 1e-6}, "split": "dev"}


def test_dev_silver_refuses_files_in_the_holdout_folder(no_seal, monkeypatch, capsys):
    monkeypatch.setattr(holdout, "HOLDOUT_DIR", no_seal / "holdout")
    path = no_seal / "holdout" / "labels.jsonl"
    path.parent.mkdir()
    path.write_text(json.dumps(silver_case("X", 1, "q")) + "\n", encoding="utf-8")
    monkeypatch.setattr(holdout, "build_application", lambda *a, **k: pytest.fail("must not start"))
    assert holdout.main(["--dev-silver", str(path)]) == 2
    assert "never reads files under" in capsys.readouterr().err


def test_dev_silver_refuses_holdout_labels(no_seal, monkeypatch, capsys):
    path = no_seal / "cases.jsonl"
    path.write_text(json.dumps(dict(silver_case("X", 1, "q"), split="holdout_v1")) + "\n", encoding="utf-8")
    monkeypatch.setattr(holdout, "build_application", lambda *a, **k: pytest.fail("must not start"))
    assert holdout.main(["--dev-silver", str(path)]) == 2
    capsys.readouterr()


@pytest.fixture
def dev_ids(no_seal, monkeypatch):
    """Frozen development IDs 1, 2 and 4: a synthetic copy of .codex/development_question_ids.json."""
    ids = [1, 2, 4]
    path = no_seal / "development_question_ids.json"
    path.write_text(json.dumps({"ids": ids, "count": len(ids), "sha256": sample.seal_hash(ids)}), encoding="utf-8")
    monkeypatch.setattr(sample, "DEVELOPMENT_IDS_PATH", path)
    return no_seal


def write_cases(path, cases):
    path.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases), encoding="utf-8")
    return path


def must_not_start(*args, **kwargs):
    pytest.fail("the application must not start")


def test_dev_silver_refuses_questions_outside_the_development_ids(dev_ids, monkeypatch, capsys):
    sample.HOLDOUT_PATH.parent.mkdir()
    sample.HOLDOUT_PATH.write_text(json.dumps({"ids": [7], "report": {}}), encoding="utf-8")
    monkeypatch.setattr(holdout, "build_application", must_not_start)
    for qid in (7, 8):  # a sealed question, and one that is neither sealed nor a development question
        path = write_cases(dev_ids / f"cases_{qid}.jsonl", [silver_case("X", qid, "q")])
        assert holdout.main(["--dev-silver", str(path)]) == 2
        assert "not frozen development questions" in capsys.readouterr().err


def test_dev_silver_refuses_a_case_without_an_id_unless_it_is_authored(dev_ids, monkeypatch, capsys):
    monkeypatch.setattr(holdout, "build_application", must_not_start)
    path = write_cases(dev_ids / "cases.jsonl", [silver_case("A", 1, "câu A"), silver_case("B", None, "câu B")])
    assert holdout.main(["--dev-silver", str(path)]) == 2
    assert "no question ID" in capsys.readouterr().err


def test_dev_silver_refuses_without_valid_development_ids(no_seal, monkeypatch, capsys):
    monkeypatch.setattr(sample, "DEVELOPMENT_IDS_PATH", no_seal / "no_dev_ids.json")
    monkeypatch.setattr(holdout, "build_application", must_not_start)
    path = write_cases(no_seal / "cases.jsonl", [silver_case("X", 1, "q")])
    assert holdout.main(["--dev-silver", str(path)]) == 2
    capsys.readouterr()


def test_dev_silver_never_reads_the_sealed_id_file(dev_ids, monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        raise AssertionError("--dev-silver must not touch the sealed-ID file")

    monkeypatch.setattr(sample, "holdout_exists", forbidden)
    monkeypatch.setattr(sample, "load_ids", forbidden)
    monkeypatch.setattr(holdout, "sealed_ids_for", forbidden, raising=False)
    authored = dict(silver_case("B", None, "câu B"), question_origin="authored")
    path = write_cases(dev_ids / "cases.jsonl", [silver_case("A", 1, "câu A"), authored])
    app = FakeApp({"câu A": answer(2e9), "câu B": answer(2e9)})
    monkeypatch.setattr(holdout, "build_application", lambda configuration, *, cache_dir, tpm: (app, None))
    assert holdout.main(["--dev-silver", str(path)]) == 0
    assert printed_summary(capsys.readouterr().out)["silver_overall"]["correct"] == 2


def test_dev_silver_scores_and_writes_nothing(dev_ids, monkeypatch, capsys):
    monkeypatch.setattr(holdout, "HOLDOUT_DIR", dev_ids / "holdout")
    path = write_cases(dev_ids / "cases.jsonl", [silver_case("A", 1, "câu A"), silver_case("B", 2, "câu B")])
    app = FakeApp({"câu A": answer(2e9), "câu B": answer(3e9)})
    monkeypatch.setattr(holdout, "build_application", lambda configuration, *, cache_dir, tpm: (app, None))
    assert holdout.main(["--dev-silver", str(path)]) == 0
    summary = printed_summary(capsys.readouterr().out)
    assert summary["silver_overall"]["correct"] == 1 and summary["silver_overall"]["verified_wrong"] == 1
    assert not (dev_ids / "holdout").exists()


class MemoApp:
    """Ask the real application once per question; both scorers then read the same responses."""

    def __init__(self, app):
        self.app = app
        self.responses = {}

    def ask(self, question):
        if question not in self.responses:
            self.responses[question] = self.app.ask(question)
        return self.responses[question]


@pytest.mark.requires_full_data
def test_silver_v2_through_the_holdout_scorer_matches_evaluate_silver(no_seal, monkeypatch, capsys):
    if not holdout.SILVER_PATH.is_file():
        pytest.skip("silver v2 labels are not present (data/processed/gold_drafts/silver_v2.jsonl)")
    from src.application.service import FinRAGApplication

    memo = MemoApp(FinRAGApplication(parquet_path=holdout.FACTS_PATH))
    monkeypatch.setattr(holdout, "build_application", lambda configuration, *, cache_dir, tpm: (memo, None))
    captured = {}
    real_summarize = holdout.summarize

    def spy(results, meta, llm):
        captured["results"] = results
        return real_summarize(results, meta, llm)

    monkeypatch.setattr(holdout, "summarize", spy)
    assert holdout.main(["--dev-silver"]) == 0
    printed = printed_summary(capsys.readouterr().out)
    cases = [json.loads(line) for line in holdout.SILVER_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    manifest = silver.evaluate(cases, memo)
    ours = {r["case_id"]: r["outcome"] for r in captured["results"]}
    theirs = {r["case_id"]: r["outcome"] for r in manifest["cases"]}
    assert ours == theirs
    assert printed["silver_overall"] == json.loads(json.dumps(manifest["overall"]))


def test_usd_and_unitless_units_in_holdout_scorer():
    def make_resp(value: float, unit: str) -> FinRAGResponse:
        return FinRAGResponse(
            status=ResponseStatus.SUCCESS,
            query="q",
            calculation=CalculationDTO(
                metric="m",
                display_name="m",
                operation="identity",
                formula="x",
                value=value,
                unit=unit,
                formatted_value=str(value),
                raw_value_display=str(value),
            ),
        )

    usd_label = {
        "case_id": "HV1_9001",
        "expected_system_behavior": holdout.RESOLVE,
        "ground_truth_status": "ANSWERABLE",
        "gold_value": 5.0,
        "gold_unit": "triệu USD",
        "numeric_tolerance": {"rel_tol": 1e-9, "abs_tol": 1e-9},
    }
    assert holdout.score_holdout_case(usd_label, make_resp(5_000_000.0, "VND")) == "WRONG_ANSWER"
    assert holdout.score_holdout_case(usd_label, make_resp(5_000_000.0, "USD")) == "CORRECT"

    for unit in ("count", "unitless"):
        cnt_label = {
            "case_id": "HV1_9002",
            "expected_system_behavior": holdout.RESOLVE,
            "ground_truth_status": "ANSWERABLE",
            "gold_value": 3.0,
            "gold_unit": unit,
            "numeric_tolerance": {"rel_tol": 1e-9, "abs_tol": 1e-9},
        }
        assert holdout.score_holdout_case(cnt_label, make_resp(3.0, "count")) == "CORRECT"
