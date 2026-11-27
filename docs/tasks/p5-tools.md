# Task p5-tools: tools for the one-time sealed-holdout measurement (P5 stage A)

- Coordinator: the owner's Claude Code session in the main checkout (the owner approved starting P5 on 2026-11-27).
- Call chain: coordinator → Claude Code worker (`finrag-worker-deep` behaviour, Opus, max effort). Afterwards: Codex read-only review (different vendor, AGENTS.md Section 10 rule 13); round 1 done 2026-11-27, its seven findings fixed by the same worker (below).
- Checkout: `E:/Project/finrag-vietnamese-financial-ai/.claude/worktrees/p5-tools`, branch `p5-tools`, base `main` c79ffdb.
- Interpreter: Python 3.11.9 (`C:/Users/admin/AppData/Local/Programs/Python/Python311/python`).
- Data copied from the main checkout (not rebuilt): `data/processed/` without `llm_cache/` and without `holdout/`; `data/benchmark/`; `data/external/ViFinQA/`. The sealed-ID file is not in this checkout, and no sealed question, sealed ID list or sealed text was read. No coverage runner was run.

## Items

1. **Label format and stage-B procedure**: `docs/holdout_v1_labels.md` (silver v2 field names where silver has the field; operands with exact provenance; programs; gold units; batches, ledger, mandatory source-reading steps, refusals, uncertain labels, freezing; how stage C runs).
2. **Independent calculator**: `scripts/compute_holdout_answers.py`. Imports nothing from `src/`. Validates each label, re-reads every cited OCR cell, parses printed numbers and units with its own rules, runs the label's program with Decimal arithmetic (identity, abs, sum, difference, ratio, pct_change, mean, median, max, min, argmax, argmin, cagr), converts to the gold unit, fills the computed fields (`--write`) and reports hand-written values that disagree. Prints counts only. Its per-label report, and the labels under `--write`, are written only inside `data/processed/holdout/` on a path git ignores and does not track, never on top of an input. `--write` needs the code freeze commit recorded and exactly one "Labels file SHA-256" row reading "not recorded yet".
3. **Holdout scorer**: `scripts/evaluate_holdout.py`. Refuses to run (exit 2, nothing left behind) unless the freeze, the seal, the facts, the labels, the output paths (nothing under the holdout folder tracked) and the run state all check out; takes an O_EXCL run lock before reading the run state; asks `FinRAGApplication` once per question with layer 3 off or on (the layer-3 planner built as `scripts/run_layer3_coverage.py` builds it, paced for Groq, with its own LLM cache under `data/processed/holdout/`); scores with `scripts/evaluate_silver.py::score_case`; prints aggregate scores only, the P5.1 gate verdict with the layers it decides, and a row for the evaluation log. `--dev-silver` runs the same scoring on silver v2, accepts only frozen development questions or authored cases without an ID, and never opens the sealed-ID file.
4. **Seal doc**: a "P5 records" section in `docs/holdout_v1_seal.md` with the three rows the tools read (freeze commit, facts parquet SHA-256, labels file SHA-256), all "not recorded yet".

Not in this task: any label, the freeze tag, any run on the sealed set, `AGENTS.md` and `docs/development_plan.md` (the coordinator's docs commit after the review), application code, silver or benchmark files.

## Owner decisions (2026-11-27, relayed by the coordinator)

1. **Freeze before labelling.** The tag `p5-freeze` is created before labelling; after the tag only Markdown files may be committed. The scorer requires HEAD to be the tag or a descendant in which only `.md` files changed, the seal doc to record the tag's commit, and a clean tree, untracked files included; renames are listed under both names, so a code file cannot be renamed into a `.md`. `--write` refuses until the freeze commit is recorded.
2. **Which company / which year.** Such an answer counts as correct only when both the number and the named company or year match. Implemented as accepted (value, name) pairs, one per reading (review finding 7).
3. **Uncertain labels** count in the gate and are also reported separately.
4. **Which verdict decides which layer.** The layer-3-off verdict decides layers 0-2; the layer-3-on verdict, with the coverage gain and the count of questions correct with layer 3 off but not with it on, decides layer 3. The summary's gate states this as `applies_to`.

## Other technical decisions (for review)

1. **Facts parquet hash.** The facts parquet is gitignored, so the git check does not cover it; the scorer requires its SHA-256 to equal the value recorded at the freeze.
2. **Refusal of another kind** (the SV1_0617 case) is scored by `score_case` unchanged: `WRONG_REFUSAL`, reported as its own count; it shows no number, so it is neither verified-wrong nor over-refusal and does not affect the gate.
3. **Gate verdict per configuration** (P5.1): `PASS` (0 wrong, upper Wilson bound at most 5%), `FAIL_SAMPLE_SIZE_ONLY` (0 wrong, too few answered), `FAIL` (any verified-wrong answer, even where the Wilson bound alone would pass).
4. **Units.** Holdout labels may use `đồng/cổ phiếu`, `cổ phiếu` and `percentage_points`; the scorer maps them to the silver scorer's `VND` (scale 1) and `percentage` before `score_case`, which is unchanged (K39, K30).
5. **Default tolerance** `rel_tol` 1e-9, `abs_tol` 1e-9, ceiling 1e-6: a misread digit such as GAS 2018 line 440 (10 million đồng) must count as wrong; silver's 1e-4 would accept it. On silver v2 (layer 3 off) all 77 answers scored correct were within 1e-12 of their labels, so the tight default turns no correct silver answer into a wrong one. The same figure printed at two precisions is an alternative, not a looser tolerance.
6. **Once only.** A configuration that completed, whose run never logged an end, or whose result or summary file exists without a completed log entry needs `--owner-approved-rerun NOTE`; a run stopped before scoring (LLM transport failure, Ctrl-C) is logged as aborted and may start again. A lock left by a run that died is never removed by the script. Application logging is silenced during the sealed run, because the error log of an unclassified reasoning error names the company, year and item; unexpected errors are printed by their type only.

## Review round 1 (Codex, 2026-11-27): findings and fixes

Each fix was written test-first: the new tests were run against the code before the fix and failed, then passed with it.

| # | Finding | Fix | Commit | Tests that failed before the fix |
|---|---|---|---|---|
| 1 (P1) | `--report` accepted any destination, so per-case sealed content could reach a tracked file or overwrite the labels | Report and `--write` target must resolve inside `data/processed/holdout/`, be git-ignored and untracked, and not be an input (labels, seal doc, sealed-ID file); report name ends with `.check.json` | f34e61f | 6 in `tests/test_compute_holdout_answers.py` (outside folder, input overwrite, `..` detour, tracked, not ignored, `--write` labels outside) |
| 2 (P2) | `--write` was allowed without the seal doc, and repeated hash rows parsed as "not recorded" | `--write` needs the seal doc, exactly one "Labels file SHA-256" row reading "not recorded yet", and a recorded freeze commit | f34e61f | 6 (no seal doc, repeated row, repeated hash, malformed value, missing row, no freeze record) |
| 3 (P2) | `git check-ignore --no-index` passed a force-added tracked output | Refuse when `git ls-files` lists anything under the holdout folder; index-aware `check-ignore` for every output | 62d66eb | 2 in `tests/test_evaluate_holdout.py` (tracked summary, tracked sealed-ID file) |
| 4 (P2) | `--dev-silver` dropped cases without a question ID before the sealed check | Every case needs an ID from the hash-checked frozen development list, or `question_origin` "authored" with no ID; the sealed-ID file is never opened | 973252b | 3 (sealed and unknown IDs, unmarked case without ID, sealed-ID file touched) |
| 5 (P2) | A lost run log with result files present counted as a first run; two invocations could both pass | Result, summary or superseded files of a configuration count as a run; an O_EXCL lock is taken before the run state is read and released when the invocation ends; a held lock refuses untouched | 669b86f | 5 (orphaned results, orphaned summary, orphaned superseded file, held lock, lock before state) |
| 6 (P2) | An `OSError` while re-reading a page escaped, and its traceback printed the report path with ticker and year | Source read errors become `source_unreadable` (detail only in the protected report); other failures inside a label become `internal_error`; both scripts print unexpected errors by type only | de5bfda | 8 (undecodable page, permission error, failure inside a label, command line shows no path, unreadable labels file, preflight error, unreadable source in the scorer, failure while scoring) |
| 7 (P2) | Accepted values and accepted names of an ambiguous selection were kept apart, so (A, 90) passed for readings (A, 100) and (B, 90) | `answer_label_spellings` input; computed `accepted_answers` pairs; the scorer requires number and name to match the same pair; silver labels have no pairs and score as before | 1af2b30 | 5 in the calculator tests; in the scorer, (A, 90) and (B, 100) were scored CORRECT |

Also corrected: the docs and docstrings that overstated the old behaviour (the report "stays next to the labels", "`--write` refuses once the labels hash is recorded", outputs "gitignored", once-only without orphans or a lock). Owner decision 4 is recorded in the gate as `applies_to` (6545ac5; its test failed before).

## Report

Measurements (worker's runs, Python 3.11.9, 2026-11-27, base c79ffdb):

- `python -m pytest -rs -q` after the review fixes (code at 6545ac5): 1980 passed, 0 failed, 1 skipped (the Windows symlink test in `tests/test_codex_workspace.py`). Before the review: 1937 passed, 1 skipped; the k49-k55 task file reports 1805 passed and 1 skipped on this base. The review round added 43 tests (100 in `tests/test_compute_holdout_answers.py`, 75 in `tests/test_evaluate_holdout.py`).
- Each original guard was shown to matter: with the guard broken its test fails, and with the code restored the test passes (33 deliberate breaks by a scratch script, not committed). The review fixes were written test-first (table above).
- Silver v2 through the holdout scorer (`python scripts/evaluate_holdout.py --dev-silver`, layer 3 off), before and after the review fixes: 147 of 148 correct, verified-wrong 0 of 77 answered (Wilson 95% 0-4.75%), over-refusal 0 of 51, one wrong refusal (SV1_0617, REJECTED). `python scripts/evaluate_silver.py` in the same checkout: 147/148, `verified_wrong` 0, the same miss; the per-question outcomes of the two scorers are identical (`test_silver_v2_through_the_holdout_scorer_matches_evaluate_silver`). All 77 answers scored correct are within 1e-12 of their labels. Silver labels were made by an LLM and accepted by the owner; no person verified them.
- No data was rebuilt, no coverage runner and no LLM call ran, `.env` was not read, and the sealed-ID file is not in this checkout.
