#!/usr/bin/env python3
"""Score FinRAG once on the sealed holdout (plan step P5.5, the M4 gate).

The sealed set can be used once (docs/holdout_v1_seal.md). This script refuses to run,
with exit code 2 and nothing left behind, unless every condition below holds:

- the git working tree is clean (untracked files included) and HEAD runs the frozen
  code: the tag p5-freeze exists, the seal doc records its commit, and HEAD is that
  commit or a descendant in which only Markdown files changed (the seal doc records
  the label hash and the evaluation log after the freeze);
- the sealed-ID file exists and matches the seal hash, and once questions 3 and 5
  (shown to an agent on 2026-11-19, excluded by the owner) are left out exactly 244
  questions remain;
- the facts parquet matches the hash the seal doc records;
- the labels file matches the hash the seal doc records, holds exactly one pre-run
  label per measured question and no label for an excluded one, each with the
  question's exact text, and every label recomputes unchanged with
  scripts/compute_holdout_answers.py (which imports nothing from src/);
- every output and lock path is canonical (no symbolic link or junction in it or in a
  parent below the repository root, no '..' detour), git tracks no file under
  data/processed/holdout/, and git ignores every output path;
- no other invocation holds the run lock (data/processed/holdout/holdout_v1_run.lock,
  created with O_EXCL before the run state is read and removed when the invocation ends;
  a lock left by a run that died stays until the owner removes it);
- this configuration has not been run before: the run log has no completed entry and no
  start without an end, and no result or summary file of it exists, unless
  --owner-approved-rerun NOTE is given; the note is logged.

It then asks FinRAGApplication once per question and prints aggregate scores only: no
question text, no question ID, no per-question outcome. Per-question results go to a
gitignored file under data/processed/holdout/ for an error analysis the owner may
authorise later; this script reads them back only to count transitions between the two
configurations. A run stopped before scoring (LLM transport failure, Ctrl-C) is logged as
aborted, prints no score and can be started again; replies already received are cached
in data/processed/holdout/llm_cache/, kept apart from the development cache because the
cache stores question text (plan step P2.4). An unexpected error is printed by its type
only, because its message could name a sealed question's report.

--dev-silver runs the same scoring on silver v2 (development data) to prove the scorer
before it sees the sealed set. Every case must be a frozen development question
(.codex/development_question_ids.json) or an authored case without a question ID; it never
opens the sealed-ID file and writes nothing.

Usage:
    python scripts/evaluate_holdout.py --configuration layer3-off --preflight-only
    python scripts/evaluate_holdout.py --configuration layer3-off
    python scripts/evaluate_holdout.py --configuration layer3-on   # LLM settings from .env, paced for Groq
    python scripts/evaluate_holdout.py --dev-silver                # silver v2, layer 3 off
"""

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import compute_holdout_answers as label_tool  # label side: imports nothing from src/
from scripts.evaluate_silver import score_case, summarize as silver_summary, value_matches
from scripts.run_layer3_coverage import DEFAULT_TPM_BUDGET, PacedProvider, answer_layer, ask_with_retry, describe
from scripts.sample_holdout import load_development_ids, question_shape, seal_hash
from src.application.models import ErrorCategory, FinRAGResponse, ResponseStatus
from src.application.service import FinRAGApplication
from src.financial.program.llm_planner import DEFAULT_PLANNER_MAX_TOKENS, LLMPlanner
from src.nlp.llm import DEFAULT_CACHE_DIR, OpenAICompatibleProvider

FREEZE_TAG = "p5-freeze"
EXCLUDED_SEALED_IDS = frozenset({3, 5})  # docs/holdout_v1_seal.md exposure log, owner decision 2026-11-19
EXPECTED_QUESTIONS = 244
SEALED_IDS_SHA256 = "ad52a2389141bf4451e33caafcf147f6e23021037b76846ad8365ae94eb9d99c"  # seal doc, 2026-11-02
GATE_MAX_UPPER = 0.05
WILSON_Z = 1.959963984540054
CONFIGURATIONS = ("layer3-off", "layer3-on")
LOCK_NAME = "holdout_v1_run.lock"

GIT_CWD = REPO_ROOT
HOLDOUT_DIR = REPO_ROOT / "data" / "processed" / "holdout"
SEALED_IDS_PATH = HOLDOUT_DIR / "holdout_v1_ids.json"
LABELS_PATH = HOLDOUT_DIR / "holdout_v1_labels.jsonl"
RUN_LOG_PATH = HOLDOUT_DIR / "holdout_v1_run_log.jsonl"
LLM_CACHE_DIR = HOLDOUT_DIR / "llm_cache"
SEAL_DOC_PATH = REPO_ROOT / "docs" / "holdout_v1_seal.md"
QUESTIONS_PATH = REPO_ROOT / "data" / "external" / "ViFinQA" / "questions" / "questions.jsonl"
FACTS_PATH = REPO_ROOT / "data" / "processed" / "financial_facts.parquet"
SOURCE_ROOT = REPO_ROOT
SILVER_PATH = REPO_ROOT / "data" / "processed" / "gold_drafts" / "silver_v2.jsonl"

LABEL_NOTE = (
    "Labels made by an agent before the run, from the raw OCR pages, with answers computed by "
    "scripts/compute_holdout_answers.py (no FinRAG code); no person verified them."
)
GATE_RULE = (
    "M4 gate with the P5.1 owner decision (2026-11-19): pooled over every answered question; the upper "
    "Wilson 95% bound of the verified-wrong rate must be at most 5%; with zero wrong answers and too few "
    "answered questions the layer may stay on, labelled 'thử nghiệm', and the thesis says the gate is not "
    "proven; any wrong answer means the layer is not enabled. Owner decision 2026-11-27: the layer-3-off "
    "verdict decides layers 0-2; the layer-3-on verdict, with the coverage rise and the count of questions "
    "correct with layer 3 off but not with it on ('comparison'), decides layer 3. Uncertain labels count."
)
APPLIES_TO = {
    "layer3-off": "layers 0-2 (base path and template planner)",
    "layer3-on": "layer 3 (LLM planner), read together with 'comparison' (coverage rise, correct off but not on)",
}
ANSWERED = (ResponseStatus.SUCCESS, ResponseStatus.WARNING)
VERIFIED_WRONG = ("WRONG_ANSWER", "OVER_ANSWER")
RESOLVE = label_tool.RESOLVE
# Holdout gold units -> the unit evaluate_silver.score_case converts to. Per-share and count
# answers come back as plain numbers (scale 1); percentage points are values x 100 (K30, K39).
SCORER_UNITS = {
    **{unit: unit for unit in label_tool.AMOUNT_UNITS},
    "USD": "VND",
    "nghìn USD": "nghìn đồng",
    "triệu USD": "triệu đồng",
    "tỷ USD": "tỷ đồng",
    "ratio": "ratio",
    "percentage": "percentage",
    "percentage_points": "percentage",
    "đồng/cổ phiếu": "VND",
    "cổ phiếu": "VND",
    "count": "VND",
    "unitless": "VND",
}


class Refusal(Exception):
    """A condition for the one-time run does not hold. Nothing has been written."""


class RunLock:
    """An exclusive reservation of the holdout folder: a lock file created with O_EXCL.

    Two invocations cannot both hold it, so they cannot both pass the once-only check. A
    lock left by a run that died is never removed here; the owner removes it after checking
    that no run is active (review finding 5).
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.held = False

    def acquire(self) -> None:
        if not self.path.parent.is_dir():
            raise Refusal("data/processed/holdout/ does not exist")
        guard_output(self.path)
        try:
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise Refusal(f"{self.path.name} exists: another run holds the holdout folder, or one stopped without "
                          "releasing it; delete the lock only after checking that no run is active") from None
        except OSError as error:
            raise Refusal(f"the run lock cannot be created ({type(error).__name__})") from None
        self.held = True
        with os.fdopen(descriptor, "w", encoding="utf-8") as f:
            f.write(json.dumps({"pid": os.getpid(), "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}))

    def release(self) -> None:
        if self.held:
            self.held = False
            try:
                os.remove(self.path)
            except FileNotFoundError:
                pass


@dataclass
class Preflight:
    configuration: str
    head: str
    freeze_commit: str
    labels_sha256: str
    facts_sha256: str
    labels: List[Dict[str, Any]]
    questions: Dict[int, str]
    rerun_note: Optional[str]
    lock: Optional[RunLock] = None


# --- Scoring ------------------------------------------------------------------------------


def _norm(text: Any) -> str:
    return " ".join(str(text or "").casefold().split())


def as_silver_case(label: Dict[str, Any]) -> Dict[str, Any]:
    """The label in the shape evaluate_silver.score_case reads (only gold_unit can differ)."""
    case = dict(label)
    if label.get("gold_unit") in SCORER_UNITS:
        case["gold_unit"] = SCORER_UNITS[label["gold_unit"]]
    return case


def score_holdout_case(label: Dict[str, Any], response: FinRAGResponse) -> str:
    """evaluate_silver.score_case, plus: an answer naming the wrong company or year is wrong.

    When the label holds accepted_answers (an argmax/argmin question, one pair per reading),
    an answer is correct only if its number and its named winner match the same pair: with
    readings (A, 100) and (B, 90), (A, 90) is wrong (review finding 7). Each number is compared
    by evaluate_silver.value_matches under the label's tolerance. Silver labels have no pairs,
    so their score is unchanged. An answer with no number is wrong (silver's scorer would
    raise on it).
    """
    answered = response.status in ANSWERED
    if answered and (response.calculation is None or response.calculation.value is None):
        return "OVER_ANSWER" if label.get("gold_value") is None else "WRONG_ANSWER"
    if answered and label.get("gold_unit") in label_tool.USD_AMOUNT_UNITS:
        resp_unit = str(response.calculation.unit or "").casefold()
        if "usd" not in resp_unit:
            return "WRONG_ANSWER"
    outcome = score_case(as_silver_case(label), response)
    pairs = label.get("accepted_answers")
    if answered and pairs:
        named = _norm(response.calculation.answer_label)
        unit = SCORER_UNITS[label["gold_unit"]]
        for pair in pairs:
            reading = {"gold_value": float(pair["value_exact"]), "gold_unit": unit, "ground_truth_status": "ANSWERABLE",
                       "numeric_tolerance": label["numeric_tolerance"]}
            if named in {_norm(name) for name in pair["labels"]} and value_matches(reading, response.calculation.value):
                return "CORRECT"
        return "WRONG_ANSWER"
    return outcome


def wilson(successes: int, total: int, z: float = WILSON_Z) -> Tuple[float, float]:
    """Wilson score interval, unrounded. With no observation the interval is [0, 1]."""
    if total <= 0:
        return (0.0, 1.0)
    p = successes / total
    denominator = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denominator
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return (max(0.0, centre - half), min(1.0, centre + half))


def min_answered(wrong: int, max_upper: float = GATE_MAX_UPPER) -> int:
    """Fewest answered questions for which `wrong` errors keep the upper bound at or below max_upper."""
    n = max(wrong, 1)
    while wilson(wrong, n)[1] > max_upper:
        n += 1
    return n


def proportion(count: int, total: int) -> Dict[str, Any]:
    low, high = wilson(count, total)
    return {
        "count": count,
        "of": total,
        "rate": round(count / total, 4) if total else None,
        "wilson_95": [round(low, 4), round(high, 4)],
    }


def gate_verdict(answered: int, wrong: int) -> Dict[str, Any]:
    """P5.1: PASS, FAIL_SAMPLE_SIZE_ONLY (zero wrong, too few answers) or FAIL (any wrong answer)."""
    low, high = wilson(wrong, answered)
    within = answered > 0 and high <= GATE_MAX_UPPER
    if wrong > 0:
        verdict = "FAIL"
        text = (f"{wrong} verified-wrong answer(s) among {answered} answered: under P5.1 the configuration is "
                "not enabled" + (" (the Wilson bound alone would be within 5%)" if within else ""))
    elif within:
        verdict = "PASS"
        text = f"no verified-wrong answer among {answered} answered; upper Wilson 95% bound {high:.2%} <= 5%"
    else:
        verdict = "FAIL_SAMPLE_SIZE_ONLY"
        text = (f"no verified-wrong answer, but {answered} answered questions are too few: the upper Wilson 95% "
                f"bound is {high:.2%}; {min_answered(0)} are needed with zero wrong. This is a sample-size "
                "failure, not a wrong answer")
    return {
        "rule": GATE_RULE,
        "answered": answered,
        "verified_wrong": wrong,
        "wilson_95": [round(low, 4), round(high, 4)],
        "upper_bound": round(high, 6),
        "max_upper": GATE_MAX_UPPER,
        "upper_bound_within_limit": within,
        "min_answered_for_zero_wrong": min_answered(0),
        "verdict": verdict,
        "verdict_text": text,
    }


def tally(results: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate counts for a group of per-question results."""
    answered = [r for r in results if r["answered"]]
    answerable = [r for r in results if r["expected"] == RESOLVE]
    refusal_labelled = [r for r in results if r["expected"] != RESOLVE]
    outcomes = Counter(r["outcome"] for r in results)
    return {
        "questions": len(results),
        "answered": proportion(len(answered), len(results)),
        "safe_answers": proportion(sum(r["outcome"] == "CORRECT" for r in answered), len(results)),
        "correct": proportion(outcomes["CORRECT"], len(results)),
        "verified_wrong": proportion(sum(r["outcome"] in VERIFIED_WRONG for r in answered), len(answered)),
        "wrong_answers": outcomes["WRONG_ANSWER"],
        "over_answers": outcomes["OVER_ANSWER"],
        "answerable": len(answerable),
        "over_refusals": proportion(outcomes["OVER_REFUSAL"], len(answerable)),
        "refusal_labelled": len(refusal_labelled),
        "correct_refusals": sum(r["outcome"] == "CORRECT" and not r["answered"] for r in results),
        "wrong_refusals": outcomes["WRONG_REFUSAL"],
        "refused_any_kind_on_refusal_labels": sum(not r["answered"] for r in refusal_labelled),
        "status_counts": dict(sorted(Counter(r["status"] for r in results).items())),
        "crashes": sum(bool(r["crashed"]) for r in results),
    }


def group_of(label: Dict[str, Any]) -> str:
    if label.get("company_group") in label_tool.COMPANY_GROUPS:
        return label["company_group"]
    tickers = label.get("tickers")
    if tickers is None:  # silver records: the operands' companies, else the ticker hint
        tickers = {op["ticker"] for op in label.get("operands") or [] if op.get("ticker")}
        tickers = tickers or ({label["ticker_hint"]} if label.get("ticker_hint") else set())
    return label_tool.company_group(tickers)


def case_result(label: Dict[str, Any], response: FinRAGResponse, crashed: bool) -> Dict[str, Any]:
    """One question's result. Written only to the gitignored results file, never printed."""
    planner = response.planner
    llm_called = planner is not None and planner.layer == "llm" and planner.outcome != "not_attempted"
    calculation = response.calculation
    return {
        "case_id": label.get("case_id"),
        "question_type": label.get("question_type") or question_shape(label.get("question", "")),
        "company_group": group_of(label),
        "label_confidence": label.get("label_confidence", "certain"),
        "expected": label["expected_system_behavior"],
        "status": response.status.value,
        "error_category": response.error_category.value if response.error_category else None,
        "answered": response.status in ANSWERED,
        "outcome": score_holdout_case(label, response),
        "answer_layer": answer_layer(response) or None,
        "value": calculation.value if calculation else None,
        "unit": calculation.unit if calculation else None,
        "answer_label": calculation.answer_label if calculation else None,
        "latency_ms": response.latency_ms,
        "crashed": crashed,
        "llm_called": llm_called,
        "llm_cached": planner.cached if llm_called else None,
        "prompt_tokens": planner.prompt_tokens if llm_called else None,
        "completion_tokens": planner.completion_tokens if llm_called else None,
        "llm_latency_ms": planner.latency_ms if llm_called else None,
    }


def summarize(results: List[Dict[str, Any]], meta: Dict[str, Any], llm: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate scores only: overall, the gate, and the same counts per group."""
    overall = tally(results)

    def per(key: str, values: Iterable[str]) -> Dict[str, Any]:
        return {value: tally([r for r in results if r[key] == value]) for value in values}

    answered = [r for r in results if r["answered"]]
    return {
        "benchmark": "holdout_v1",
        "label_note": LABEL_NOTE,
        **meta,
        "overall": overall,
        "gate": gate_verdict(overall["answered"]["count"], overall["verified_wrong"]["count"]),
        "per_question_type": per("question_type", label_tool.QUESTION_TYPES),
        "per_company_group": per("company_group", label_tool.COMPANY_GROUPS),
        "per_label_confidence": per("label_confidence", label_tool.LABEL_CONFIDENCE),
        "per_expected_behavior": per("expected", label_tool.BEHAVIOURS),
        "answered_by_layer": dict(sorted(Counter(r["answer_layer"] for r in answered).items())),
        "latency_ms": describe([float(r["latency_ms"]) for r in results]),
        "llm": llm,
    }


def compare(first: Sequence[Dict[str, Any]], second: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate transitions from the layer-3-off run (first) to the layer-3-on run (second)."""
    off = {r["case_id"]: r for r in first}
    on = {r["case_id"]: r for r in second}
    common = sorted(set(off) & set(on))
    pairs = [(off[c], on[c]) for c in common]
    return {
        "questions_compared": len(common),
        "answered_off": sum(a["answered"] for a, _ in pairs),
        "answered_on": sum(b["answered"] for _, b in pairs),
        "safe_answers_off": sum(a["answered"] and a["outcome"] == "CORRECT" for a, _ in pairs),
        "safe_answers_on": sum(b["answered"] and b["outcome"] == "CORRECT" for _, b in pairs),
        "newly_answered_on": sum(b["answered"] and not a["answered"] for a, b in pairs),
        "no_longer_answered_on": sum(a["answered"] and not b["answered"] for a, b in pairs),
        "correct_off_not_correct_on": sum(a["outcome"] == "CORRECT" and b["outcome"] != "CORRECT" for a, b in pairs),
        "verified_wrong_on_not_off": sum(
            b["outcome"] in VERIFIED_WRONG and a["outcome"] not in VERIFIED_WRONG for a, b in pairs
        ),
    }


# --- Preflight ----------------------------------------------------------------------------


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=GIT_CWD, capture_output=True, text=True, encoding="utf-8")


def check_git(records: Dict[str, Optional[str]]) -> Tuple[str, str]:
    """Clean tree; HEAD is the frozen commit, or descends from it with only Markdown changed."""
    tag = git("rev-parse", "--verify", "--quiet", f"{FREEZE_TAG}^{{commit}}")
    if tag.returncode != 0 or not tag.stdout.strip():
        raise Refusal(f"the freeze tag {FREEZE_TAG} does not exist")
    freeze = tag.stdout.strip()
    if records.get("Code freeze commit") != freeze:
        raise Refusal(f"docs/holdout_v1_seal.md does not record the commit of {FREEZE_TAG} as 'Code freeze commit'")
    status = git("status", "--porcelain", "-z", "--untracked-files=all")
    dirty = [p for p in status.stdout.split("\0") if p.strip()]
    if status.returncode != 0 or dirty:
        raise Refusal(f"the git working tree is not clean ({len(dirty)} changed or untracked paths)")
    head = git("rev-parse", "HEAD").stdout.strip()
    if head != freeze:
        if git("merge-base", "--is-ancestor", freeze, head).returncode != 0:
            raise Refusal(f"HEAD is not {FREEZE_TAG} or a commit after it")
        # --no-renames lists a renamed file under its old name too, so "code.py" -> "code.md" is caught.
        changed = [p for p in git("diff", "--name-only", "--no-renames", "-z", freeze, head).stdout.split("\0") if p]
        code = [p for p in changed if not p.endswith(".md")]
        if code:
            raise Refusal(f"{len(code)} non-Markdown file(s) changed since {FREEZE_TAG}; only docs may change after the freeze")
    return head, freeze


def output_paths(configuration: str) -> List[Path]:
    return [RUN_LOG_PATH, results_path(configuration), summary_path(configuration), lock_path(),
            LLM_CACHE_DIR / "entry.json"]


def lock_path() -> Path:
    return HOLDOUT_DIR / LOCK_NAME


def results_path(configuration: str) -> Path:
    return HOLDOUT_DIR / f"holdout_v1_results_{configuration}.jsonl"


def summary_path(configuration: str) -> Path:
    return HOLDOUT_DIR / f"holdout_v1_summary_{configuration}.json"


def guard_output(path: Path) -> None:
    """The output path is canonical: no symbolic link or junction in it or below the repository root,
    no detour (Codex review round 2). Checked in the preflight and again right before each write."""
    problem = label_tool.canonical_problem(path, GIT_CWD)
    if problem:
        raise Refusal(f"{path.name} may not be written: {problem}")


def check_outputs_protected(configuration: str) -> None:
    """Every output path is canonical, no file under the holdout folder is tracked, and git
    ignores every output path (index-aware)."""
    for path in output_paths(configuration):
        guard_output(path)
    listed = git("ls-files", "-z", "--", str(HOLDOUT_DIR))
    tracked = [p for p in listed.stdout.split("\0") if p]
    if listed.returncode != 0 or tracked:
        raise Refusal(f"{len(tracked)} file(s) under data/processed/holdout/ are tracked by git, or git cannot list them")
    for path in output_paths(configuration):
        if git("check-ignore", "-q", "--", str(path)).returncode != 0:
            raise Refusal(f"{path.name} would not be gitignored; per-question output must never be trackable")


def load_sealed_ids() -> List[int]:
    if not SEALED_IDS_PATH.is_file():
        raise Refusal("the sealed-ID file is missing")
    try:
        ids = [int(i) for i in json.loads(SEALED_IDS_PATH.read_text(encoding="utf-8"))["ids"]]
    except (OSError, ValueError, KeyError, TypeError):
        raise Refusal("the sealed-ID file cannot be read") from None
    if len(set(ids)) != len(ids) or seal_hash(ids) != SEALED_IDS_SHA256:
        raise Refusal("the sealed-ID file does not match the seal hash in docs/holdout_v1_seal.md")
    return ids


def measured_ids(sealed: Sequence[int]) -> List[int]:
    if not EXCLUDED_SEALED_IDS <= set(sealed):
        raise Refusal("the excluded questions are not in the sealed set, so the exclusion cannot be applied")
    measured = sorted(set(sealed) - EXCLUDED_SEALED_IDS)
    if len(measured) != EXPECTED_QUESTIONS:
        raise Refusal(f"{len(measured)} questions remain after the exclusion, not {EXPECTED_QUESTIONS}")
    return measured


def check_facts(records: Dict[str, Optional[str]]) -> str:
    recorded = records.get("Facts parquet SHA-256")
    if recorded is None:
        raise Refusal("docs/holdout_v1_seal.md does not record 'Facts parquet SHA-256'")
    if not FACTS_PATH.is_file():
        raise Refusal("the facts parquet is missing")
    digest = label_tool.sha256_file(FACTS_PATH)
    if digest != recorded:
        raise Refusal("the facts parquet differs from the one recorded at the freeze")
    return digest


def load_questions(ids: Sequence[int]) -> Dict[int, str]:
    wanted = set(ids)
    questions: Dict[int, str] = {}
    with open(QUESTIONS_PATH, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                item = json.loads(line)
                if int(item["id"]) in wanted:
                    questions[int(item["id"])] = item["question"]
    if set(questions) != wanted:
        raise Refusal(f"{len(wanted - set(questions))} measured questions are missing from questions.jsonl")
    return questions


def check_labels(records: Dict[str, Optional[str]], measured: Sequence[int], questions: Dict[int, str]) -> Tuple[List[Dict[str, Any]], str]:
    if not LABELS_PATH.is_file():
        raise Refusal("the labels file is missing")
    recorded = records.get("Labels file SHA-256")
    if recorded is None:
        raise Refusal("docs/holdout_v1_seal.md does not record 'Labels file SHA-256'")
    digest = label_tool.sha256_file(LABELS_PATH)
    if digest != recorded:
        raise Refusal("the labels file differs from the hash recorded in docs/holdout_v1_seal.md")
    try:
        labels = label_tool.load_labels(LABELS_PATH)
    except label_tool.LabelError as error:
        raise Refusal(f"the labels file cannot be read ({error.code})") from None
    ids = [label.get("source_question_id") for label in labels]
    if not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
        raise Refusal("some labels have no integer source_question_id")
    if any(i in EXCLUDED_SEALED_IDS for i in ids):
        raise Refusal("the labels include an excluded question")
    counts = Counter(ids)
    missing = len(set(measured) - set(counts))
    extra = len(set(counts) - set(measured))
    duplicated = sum(1 for c in counts.values() if c > 1)
    if missing or extra or duplicated:
        raise Refusal(f"the labels do not match the measured questions ({missing} missing, {extra} extra, {duplicated} repeated)")
    differing = sum(label.get("question") != questions[label["source_question_id"]] for label in labels)
    if differing:
        raise Refusal(f"{differing} label(s) do not hold the exact question text")
    problems: Counter = Counter()
    for label in labels:
        check = label_tool.check_frozen(label, SOURCE_ROOT)
        problems.update(code for code, _ in check.errors)
    if problems:
        codes = ", ".join(f"{code} x{n}" for code, n in sorted(problems.items()))
        raise Refusal(f"labels fail the recomputation with compute_holdout_answers.py ({codes})")
    return labels, digest


def read_run_log() -> List[Dict[str, Any]]:
    if not RUN_LOG_PATH.is_file():
        return []
    return [json.loads(line) for line in RUN_LOG_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]


def earlier_outputs(configuration: str) -> List[Path]:
    """Result or summary files of this configuration, kept or superseded."""
    names = (results_path(configuration).name, summary_path(configuration).name)
    if not HOLDOUT_DIR.is_dir():
        return []
    return sorted(p for p in HOLDOUT_DIR.iterdir() if any(p.name == n or p.name.startswith(n + ".") for n in names))


def already_run(configuration: str, log: Sequence[Dict[str, Any]]) -> Optional[str]:
    """Why this configuration counts as run: 'completed', 'started' (no logged end), or files left
    without a completed log entry (a lost or edited run log, review finding 5); None if never run."""
    events = [entry["event"] for entry in log if entry.get("configuration") == configuration]
    if "completed" in events:
        return "completed"
    if events and events[-1] == "started":
        return "started"
    if earlier_outputs(configuration):
        return "result or summary files exist without a completed run in the log"
    return None


def preflight(configuration: str, rerun_note: Optional[str]) -> Preflight:
    """Every check before the run. Raises Refusal; writes nothing."""
    if configuration not in CONFIGURATIONS:
        raise Refusal(f"unknown configuration {configuration!r}")
    if not SEAL_DOC_PATH.is_file():
        raise Refusal("docs/holdout_v1_seal.md is missing")
    records = label_tool.seal_records(SEAL_DOC_PATH.read_text(encoding="utf-8"))
    head, freeze = check_git(records)
    check_outputs_protected(configuration)
    lock = RunLock(lock_path())
    lock.acquire()  # before the run state is read, so two invocations cannot both pass
    try:
        previous = already_run(configuration, read_run_log())
        if previous and not rerun_note:
            raise Refusal(f"{configuration} has already been run ({previous}); a second run needs --owner-approved-rerun NOTE")
        measured = measured_ids(load_sealed_ids())
        facts = check_facts(records)
        questions = load_questions(measured)
        labels, labels_digest = check_labels(records, measured, questions)
    except BaseException:
        lock.release()
        raise
    return Preflight(configuration, head, freeze, labels_digest, facts, labels, questions, rerun_note, lock)


# --- Run ----------------------------------------------------------------------------------


def build_application(configuration: str, *, cache_dir: Path, tpm: int) -> Tuple[Any, Optional[Dict[str, Any]]]:
    """Layer 3 off: the plain application. On: the LLM planner as scripts/run_layer3_coverage.py builds it."""
    if configuration == "layer3-off":
        return FinRAGApplication(parquet_path=FACTS_PATH), None
    inner = OpenAICompatibleProvider.from_env(cache_dir=cache_dir)  # the owner's .env, read by the code at run time
    provider = PacedProvider(inner, tpm, first_estimate=4000)
    planner = LLMPlanner(provider, max_tokens=DEFAULT_PLANNER_MAX_TOKENS)
    return FinRAGApplication(parquet_path=FACTS_PATH, llm_planner=planner), {
        "inner": inner, "provider": provider, "planner": planner,
    }


def crash_response(question: str, error: Exception) -> FinRAGResponse:
    return FinRAGResponse(
        query=question,
        status=ResponseStatus.ERROR,
        error_category=ErrorCategory.SYSTEM_ERROR,
        error_message=type(error).__name__,
        is_trusted=False,
    )


def ask_all(app: Any, items: Sequence[Tuple[Dict[str, Any], str]], configuration: str) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """Ask each question once. Returns the results and, if the run had to stop, the error type only."""
    results: List[Dict[str, Any]] = []
    for index, (label, question) in enumerate(items, 1):
        crashed = False
        try:
            if configuration == "layer3-on":
                response, stop = ask_with_retry(app, question)
            else:
                response, stop = app.ask(question), None
        except Exception as error:  # an answer that crashed is a failed answer, never a reason to print the case
            response, stop, crashed = crash_response(question, error), None, True
        if stop:
            return results, stop.split(":", 1)[0]  # the error type; the message could carry provider text
        results.append(case_result(label, response, crashed))
        if index % 25 == 0 or index == len(items):
            print(f"asked {index}/{len(items)}", flush=True)
    return results, None


def llm_summary(results: Sequence[Dict[str, Any]], state: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if state is None:
        return None
    called = [r for r in results if r["llm_called"]]
    fresh = [r for r in called if r["llm_cached"] is False]
    inner, provider, planner = state["inner"], state["provider"], state["planner"]
    return {
        "provider": getattr(inner, "provider", None),
        "model": getattr(inner, "model", None),
        "system_prompt_sha256": planner.system_prompt_sha256,
        "temperature": planner.temperature,
        "max_tokens": planner.max_tokens,
        "calls": len(called),
        "fresh_calls": len(fresh),
        "cached_calls": sum(r["llm_cached"] is True for r in called),
        "tokens_fresh": {"prompt": sum(r["prompt_tokens"] or 0 for r in fresh),
                         "completion": sum(r["completion_tokens"] or 0 for r in fresh)},
        "tokens_all_calls": {"prompt": sum(r["prompt_tokens"] or 0 for r in called),
                             "completion": sum(r["completion_tokens"] or 0 for r in called)},
        "llm_latency_ms_fresh": describe([float(r["llm_latency_ms"]) for r in fresh if r["llm_latency_ms"] is not None]),
        "http_requests": getattr(inner, "http_requests", None),
        "cache_hits": getattr(inner, "cache_hits", None),
        "tokens_per_minute_budget": getattr(provider, "budget", None),
        "paced_wait_s": round(getattr(provider, "waited_s", 0.0), 1),
    }


def append_log(entry: Dict[str, Any]) -> None:
    guard_output(RUN_LOG_PATH)
    RUN_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(RUN_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def log_entry(event: str, context: Preflight, **extra: Any) -> Dict[str, Any]:
    return {
        "event": event,
        "configuration": context.configuration,
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "head": context.head,
        "freeze_commit": context.freeze_commit,
        "labels_sha256": context.labels_sha256,
        "facts_sha256": context.facts_sha256,
        "owner_approved_rerun": context.rerun_note,
        **extra,
    }


def other_results(configuration: str, context: Preflight) -> Optional[List[Dict[str, Any]]]:
    """Results of the other configuration, if it completed on the same labels and code."""
    other = "layer3-on" if configuration == "layer3-off" else "layer3-off"
    completed = [e for e in read_run_log() if e.get("configuration") == other and e.get("event") == "completed"]
    if not completed or not results_path(other).is_file():
        return None
    last = completed[-1]
    if last.get("labels_sha256") != context.labels_sha256 or last.get("freeze_commit") != context.freeze_commit:
        return None
    return [json.loads(line) for line in results_path(other).read_text(encoding="utf-8").splitlines() if line.strip()]


def evaluation_log_row(summary: Dict[str, Any]) -> str:
    overall, gate = summary["overall"], summary["gate"]
    answered, wrong = overall["answered"], overall["verified_wrong"]
    return (
        f"| {summary['finished_at'][:10]} | `{summary['head'][:7]}` | {summary['configuration']}: answered "
        f"{answered['count']}/{answered['of']} (Wilson 95% {answered['wilson_95'][0]:.1%}–{answered['wilson_95'][1]:.1%}); "
        f"verified-wrong {wrong['count']}/{wrong['of']} (upper Wilson 95% {gate['upper_bound']:.1%}); "
        f"over-refusal {overall['over_refusals']['count']}/{overall['over_refusals']['of']}; gate {gate['verdict']}. "
        "Labels made by an agent, not verified by a person. |"
    )


def keep_previous(path: Path) -> None:
    """An owner-approved rerun never overwrites the earlier run's file; it is renamed and kept."""
    if path.exists():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path.rename(path.with_name(f"{path.name}.superseded-{stamp}"))


def run(context: Preflight, tpm: int) -> int:
    configuration = context.configuration
    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    append_log(log_entry("started", context))
    items = [(label, context.questions[label["source_question_id"]])
             for label in sorted(context.labels, key=lambda label: label["source_question_id"])]
    # The application logs some failures with their details (for example the ticker and year of an
    # unclassified reasoning error); during the sealed run nothing about a single question may be shown.
    logging.disable(logging.CRITICAL)
    try:
        app, state = build_application(configuration, cache_dir=LLM_CACHE_DIR, tpm=tpm)
        results, stop = ask_all(app, items, configuration)
    except BaseException as error:  # Ctrl-C or a start-up failure: no score was computed, so the run may be repeated
        append_log(log_entry("aborted", context, stop=type(error).__name__))
        print(f"ABORTED before scoring ({type(error).__name__}); no score was computed.", file=sys.stderr)
        return 1
    finally:
        logging.disable(logging.NOTSET)
    if stop:
        append_log(log_entry("aborted", context, stop=stop))
        print(f"ABORTED before scoring ({stop}); no score was computed. Run the same command again; "
              "replies already received are cached.", file=sys.stderr)
        return 1
    try:
        meta = {
            "configuration": configuration,
            "started_at": started_at,
            "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "head": context.head,
            "freeze_tag": FREEZE_TAG,
            "freeze_commit": context.freeze_commit,
            "labels_sha256": context.labels_sha256,
            "facts_sha256": context.facts_sha256,
            "sealed_ids_sha256": SEALED_IDS_SHA256,
            "excluded_questions": len(EXCLUDED_SEALED_IDS),
            "owner_approved_rerun": context.rerun_note,
            "python": platform.python_version(),
        }
        summary = summarize(results, meta, llm_summary(results, state))
        summary["gate"]["applies_to"] = APPLIES_TO[configuration]
        previous = other_results(configuration, context)
        if previous is None:
            summary["comparison"] = None
        else:
            off, on = (results, previous) if configuration == "layer3-off" else (previous, results)
            summary["comparison"] = compare(off, on)
        keep_previous(results_path(configuration))
        keep_previous(summary_path(configuration))
        guard_output(results_path(configuration))
        guard_output(summary_path(configuration))
        results_path(configuration).write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results), encoding="utf-8"
        )
        summary_path(configuration).write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as error:  # noqa: BLE001 - nothing was printed, and its message could name a report
        append_log(log_entry("aborted", context, stop=type(error).__name__))
        print(f"ABORTED while scoring ({type(error).__name__}); no score was shown. If result files were already "
              "written, a new run needs --owner-approved-rerun.", file=sys.stderr)
        return 1
    append_log(log_entry("completed", context))
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print("Row for the evaluation log in docs/holdout_v1_seal.md:")
    print(evaluation_log_row(summary))
    return 0


# --- Development check on silver ----------------------------------------------------------


def check_development_provenance(cases: Sequence[Dict[str, Any]]) -> None:
    """Every case is a frozen development question, or an authored case with no ViFinQA ID.

    Membership is read from the hash-checked .codex/development_question_ids.json only, so
    this check never opens the sealed-ID file (review finding 4).
    """
    development = load_development_ids()
    if not development:
        raise Refusal("the frozen development IDs (.codex/development_question_ids.json) are missing or fail their hash")
    unmarked = sum(c.get("source_question_id") is None and c.get("question_origin") != "authored" for c in cases)
    if unmarked:
        raise Refusal(f"{unmarked} case(s) have no question ID and are not marked question_origin 'authored'")
    outside = sum(
        c.get("source_question_id") is not None
        and not (isinstance(c["source_question_id"], int) and c["source_question_id"] in development)
        for c in cases
    )
    if outside:
        raise Refusal(f"{outside} case(s) are not frozen development questions")


def run_dev_silver(path: Path, configuration: str, tpm: int) -> int:
    """Score silver v2 through the same code path. Refuses any non-development question; writes nothing."""
    try:
        if HOLDOUT_DIR.resolve() in path.resolve().parents:
            raise Refusal("--dev-silver never reads files under data/processed/holdout/")
        if not path.is_file():
            raise Refusal(f"silver file not found: {path}")
        cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if any(case.get("split") == label_tool.SPLIT for case in cases):
            raise Refusal("--dev-silver refuses holdout labels")
        check_development_provenance(cases)
    except Refusal as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        return 2
    app, state = build_application(configuration, cache_dir=DEFAULT_CACHE_DIR, tpm=tpm)
    results, stop = ask_all(app, [(case, case["question"]) for case in cases], configuration)
    if stop:
        print(f"ABORTED ({stop})", file=sys.stderr)
        return 1
    meta = {"configuration": configuration, "dev_check": f"silver v2 through the holdout scorer ({len(cases)} cases)"}
    summary = summarize(results, meta, llm_summary(results, state))
    summary["benchmark"] = "silver_v2 (development data)"
    summary["label_note"] = "LLM-prefilled silver labels accepted by the owner; not human-verified gold."
    summary["gate"] = "not applicable: silver v2 is development data; the gate is measured once on the sealed set"
    summary["silver_overall"] = silver_summary(results)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--configuration", choices=CONFIGURATIONS, default=None)
    parser.add_argument("--preflight-only", action="store_true", help="run every check, ask nothing, write nothing")
    parser.add_argument("--owner-approved-rerun", metavar="NOTE", default=None,
                        help="run a configuration again; NOTE (who approved, when) is logged")
    parser.add_argument("--tpm", type=int, default=DEFAULT_TPM_BUDGET, help="tokens-per-minute budget for fresh LLM calls")
    parser.add_argument("--dev-silver", nargs="?", const=SILVER_PATH, type=Path, default=None,
                        help="score silver v2 (or PATH) through the same code path; never the sealed set")
    args = parser.parse_args(argv)

    if args.dev_silver is not None:
        return run_dev_silver(args.dev_silver, args.configuration or "layer3-off", args.tpm)
    if args.configuration is None:
        parser.error("--configuration is required (layer3-off or layer3-on)")
    if args.owner_approved_rerun is not None and not args.owner_approved_rerun.strip():
        parser.error("--owner-approved-rerun needs a note: who approved the rerun, and when")
    try:
        context = preflight(args.configuration, args.owner_approved_rerun)
    except Refusal as error:
        print(f"REFUSED: {error}. Nothing was run or written.", file=sys.stderr)
        return 2
    except Exception as error:  # noqa: BLE001 - its message could name a sealed question's report
        print(f"REFUSED: the preflight stopped on an unexpected {type(error).__name__}; its message is not shown. "
              "Nothing was run or written.", file=sys.stderr)
        return 2
    try:
        print(f"Preflight passed: {len(context.labels)} labelled questions, code at {FREEZE_TAG} "
              f"({context.freeze_commit[:7]}), labels {context.labels_sha256[:12]}, facts {context.facts_sha256[:12]}.")
        if args.preflight_only:
            return 0
        return run(context, args.tpm)
    finally:
        context.lock.release()


if __name__ == "__main__":
    sys.exit(main())
