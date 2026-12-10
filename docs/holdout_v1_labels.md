# Holdout v1 labels: format and labelling procedure (P5.4)

This document defines the labels for the one-time measurement on the sealed holdout (plan step P5, the M4 gate) and how they are made. It goes with `docs/holdout_v1_seal.md` (the seal, its rules, the exposure and evaluation logs) and with two scripts:

- `scripts/compute_holdout_answers.py`: validates every label, re-reads every cited cell in the raw OCR text, and computes the gold value with its own Decimal arithmetic and unit rules. It imports nothing from `src/`, so the labels do not share a blind spot with the system under test.
- `scripts/evaluate_holdout.py`: runs FinRAG once per configuration on the 244 measured questions and prints aggregate scores only.

**Status of these labels.** They are made by an agent from the raw report pages before the system runs on these questions (`label_origin = "pre-run"`). No person verifies them. Every result based on them must say so, in Vietnamese where the owner reads it: "nhãn do agent làm, chưa có người kiểm định".

## 1. Rules that never bend

1. **Order.** The code is frozen first (tag `p5-freeze`), then the labels are made, then the system runs (owner decision 2026-11-27). `scripts/compute_holdout_answers.py --write` refuses until the seal doc records the code freeze commit. No label is made or changed after a run has started (seal rule 3).
2. **Only the labeller reads sealed questions.** The labeller reads the question text, because labelling needs it. Nobody else does: not the coordinator, not a reviewer, not another worker. One exception: the pre-freeze review of section 5.6 (owner decision 2026-12-01).
3. **No FinRAG code and no FinRAG data on sealed questions.** The labeller never runs `app.ask`, the coverage or layer-3 runners, `scripts/evaluate_holdout.py`, the `finrag-diagnose` trace script, or any other answering code on a sealed question, and never reads `data/processed/financial_facts.parquet`, `tables.jsonl`, coverage CSVs or LLM caches to find an operand. Operands come from the raw OCR text (`data/external/ViFinQA/financial_statements/...`) through `.claude/skills/finrag-source-reading/scripts/show_source.py`; answers come from `scripts/compute_holdout_answers.py`. Neither imports anything from `src/`.
4. **A different model family from the planner.** The layer-3 planner is Groq `openai/gpt-oss-120b`. The labeller is a Claude model (AGENTS.md section 7: labels made by the planner's model family are not independent of it). The labeller's model ID goes into `labeler`.
5. **Nothing per question leaves `data/processed/holdout/`.** Question text, question IDs together with a label or an outcome, and label values are never written into tracked files, task files, commit messages, chat reports or the ledger. Reports to the coordinator hold counts only. The calculator prints counts only. It writes its per-label report, and the labels under `--write`, only inside `data/processed/holdout/`, on a path git ignores and does not track, never on top of an input file, and only at a canonical path: the path as given must equal its resolved form, with no symbolic link or junction in it or in a parent below the repository root and no `..` detour, and the file is written at that resolved path. The report name ends with `.check.json`. The scorer applies the same canonical-path rule to every output and lock path, in the preflight and again before each write, and refuses to run if git tracks any file in that folder. Both scripts print an unexpected error by its type only, because its message could name a sealed question's report.
6. **Exposure is logged.** If sealed text or a label reaches anyone else, add a row to the exposure log in `docs/holdout_v1_seal.md` (date, IDs, what happened); the owner decides whether those questions are excluded, as for questions 3 and 5.
7. **No code changes between the freeze and the run** (owner decision 2026-11-27). Only Markdown files may be committed after `p5-freeze` (the seal doc's records and logs, task files). `scripts/evaluate_holdout.py` refuses to run if any other file differs from the tag.

## 2. Files

| Path | What | Tracked |
|---|---|---|
| `data/processed/holdout/holdout_v1_ids.json` | The 246 sealed IDs (exists since 2026-11-02). | No |
| `data/processed/holdout/holdout_v1_labels.jsonl` | One label per measured question: 244 lines (sealed IDs minus 3 and 5). | No |
| `data/processed/holdout/holdout_v1_labels.check.json` | The calculator's findings per label. Labeller only. | No |
| `data/processed/holdout/holdout_v1_labelling_ledger.jsonl` | Labelling progress per batch, counts only (section 5.2). | No |
| `data/processed/holdout/holdout_v1_run_log.jsonl` | Every run of the scorer: started, aborted or completed. | No |
| `data/processed/holdout/holdout_v1_run.lock` | Held by a running scorer: created with O_EXCL before the run state is read, removed when the invocation ends. A lock left by a run that died stays until the owner removes it. | No |
| `data/processed/holdout/holdout_v1_results_<configuration>.jsonl` | Per-question results of a run, for an error analysis the owner may authorise later. Nothing prints them. | No |
| `data/processed/holdout/holdout_v1_summary_<configuration>.json` | The aggregate scores of a run (the same JSON the run prints). | No |
| `data/processed/holdout/llm_cache/` | LLM replies of the layer-3-on run. Kept apart from the development cache because a cache entry stores the question text (plan step P2.4). | No |
| `docs/holdout_v1_seal.md` | The seal; the P5 records the scorer reads (freeze commit, facts hash, labels hash); the exposure and evaluation logs. | Yes |

## 3. Label format

One JSON object per line, UTF-8. Field names follow `data/processed/gold_drafts/silver_v2.jsonl` where silver has the field, so that `scripts/evaluate_silver.py::score_case` scores a holdout label with the same logic as a silver label.

Fields marked **computed** are filled by `compute_holdout_answers.py --write`. The scorer recomputes them and refuses to run if a stored value differs.

### 3.1 Every label

| Field | Content |
|---|---|
| `case_id` | `HV1_` and the question ID in at least four digits, for example `HV1_0123`. |
| `source_question_id` | The ViFinQA question ID (integer). |
| `question` | The question text copied verbatim from `questions.jsonl`. The scorer refuses to run if any label differs from the source text. |
| `split` | `"holdout_v1"`. |
| `labeler` | The labelling model's ID, for example `claude-opus-5-5`. |
| `labelled_on` | `YYYY-MM-DD`. |
| `label_origin` | `"pre-run"`. |
| `review_status` | `"agent_labelled_not_human_verified"`. |
| `tickers` | Every company the question names, as upper-case tickers; `[]` if none. |
| `ground_truth_status` | Section 3.2. |
| `expected_system_behavior` | Section 3.2. |
| `label_confidence` | `"certain"` or `"uncertain"` (section 5.4). |
| `uncertainty_note` | Required when uncertain: what is in doubt and why. |
| `refusal_reason` | Required for every `REFUSE_*` behaviour: why a careful reader cannot or should not answer. |
| `note` | Optional free text: assumptions, conventions, anything a later reader needs. |
| `question_type` | **Computed**: the seal's shape of the question (`single_fact`, `ratio_delta`, `filter`, `aggregate`), from `scripts/sample_holdout.py::question_shape`, the keyword rule that produced the seal's 128 / 47 / 52 / 19. |
| `company_group` | **Computed** from `tickers`: `bank` (all are one of the 21 banks or EVF), `non_bank`, `mixed` or `none`. |

### 3.2 What the question allows: `ground_truth_status` and `expected_system_behavior`

"Answerable" means what a careful reader can answer from the corpus within the product scope (AGENTS.md section 1), not what FinRAG can do today. A question that needs a note table, a bank item outside the ten supported ones or a ranking of three companies is answerable; if FinRAG refuses it, that is an over-refusal (AGENTS.md section 7).

| `ground_truth_status` | When | Gold value | `expected_system_behavior` |
|---|---|---|---|
| `ANSWERABLE` | The reports determine one answer. | Yes | `RESOLVE_AND_CALCULATE`; `REFUSE_UNSUPPORTED` when the item is outside the product scope (an insurer- or securities-specific statement line) though its value can be read |
| `AMBIGUOUS` | Two or more defensible readings give different answers and no owner decision picks one, or the same figure is printed at two precisions (section 5.3). | Yes, plus `alternative_programs` | as for `ANSWERABLE` |
| `NOT_IN_CORPUS` | The report, year, line or company the question needs is not in the corpus. | No | `REFUSE_INSUFFICIENT_EVIDENCE` |
| `UNREADABLE` | The figure is printed but cannot be read reliably (OCR damage) and no other printed source gives it. | No | `REFUSE_INSUFFICIENT_EVIDENCE` |
| `OUT_OF_SCOPE` | Forecast, advice, opinion, valuation or a hypothetical. | No | `REFUSE_UNSUPPORTED` |
| `UNDERSPECIFIED` | A needed element (company, period) is missing and no owner default supplies it. | No | `REFUSE_AMBIGUOUS` |

A label without a gold value carries no `operands`, `program`, `gold_value`, `alternatives`, `answer_label_spellings` or `accepted_answers`.

### 3.3 Labels with a gold value

| Field | Content |
|---|---|
| `operands` | The printed numbers the answer uses (section 3.4). |
| `program` | The steps that compute the answer from the operands (section 3.5). The last step is the answer. |
| `alternative_programs` | `AMBIGUOUS` only: `{name: [steps]}`, one program per other defensible reading. Any listed value is accepted. |
| `gold_unit` | The unit the question asks for; if it asks for none, the natural one (section 3.6). |
| `answer_label_spellings` | Required when the last step is `argmax` or `argmin`: for the winner of every reading, the list of its accepted spellings, itself included, for example `{"2024": ["2024", "năm 2024", "cuối năm 2024"]}` or `{"FPT": ["FPT"]}`. |
| `evidence_confidence` | `HAI_NGUON` (every operand confirmed by an independent check) or `MOT_NGUON` (at least one rests on a single reading). |
| `cross_check` | Which independent check confirmed each operand (section 5.3, check 7). |
| `numeric_tolerance` | **Computed** when absent: `{"rel_tol": 1e-9, "abs_tol": 1e-9}` (section 3.7). |
| `calculation` | Optional readable formula, for people. |
| `answer_kind` | **Computed**: `amount`, `per_share`, `count`, `ratio`, `growth` or `ratio_difference`. |
| `gold_value_exact` | **Computed**: the exact answer in `gold_unit` as a decimal string, at most 40 significant digits, never rounded to the question's wording. |
| `gold_value` | **Computed**: the same as a number. |
| `alternatives` | **Computed**: `{name: exact string}` from `alternative_programs`; `{}` otherwise. |
| `gold_answer_label` | **Computed**: the winner of a final `argmax` or `argmin`. |
| `accepted_answers` | **Computed** for an `argmax` or `argmin` answer: one `{"reading", "value_exact", "labels"}` per reading (`gold` and each alternative), each value with the spellings of its own winner. Every reading must end in `argmax` or `argmin`, or none may. |

The labeller may write a value by hand (`gold_value` or `gold_value_exact`) before running the calculator as a sanity check. The calculator reports it as `exact`, `within_tolerance`, `rounded` (within 0.5%, a warning) or `mismatch` (an error that blocks `--write`); `--write` then stores the computed value.

### 3.4 Operands

A printed operand:

| Field | Content |
|---|---|
| `name` | Lower-case identifier the program refers to, for example `revenue_2024`. |
| `kind` | `amount` (money), `per_share` (đồng per share), `count` (shares) or `percent` (a printed percentage). |
| `ticker`, `report_year`, `scope` | The report the cell is in; `scope` is `consolidated`, `separate`, `aggregated` or `unspecified` (EVF). The calculator checks all three against `source_path`. |
| `fiscal_year` | The year the number belongs to (the prior-year column of the 2024 report is 2023). |
| `statement` | `balance_sheet`, `income_statement`, `cash_flow`, `notes` or `other`. |
| `source_path` | `data/external/ViFinQA/financial_statements/<TICKER>/<YEAR>/<DOC>/<DOC>_extracted.txt`, forward slashes. |
| `page`, `table`, `row`, `column_index` | The cell, counted as `show_source.py` and the fact IDs count: `table` from 0 among the page's tables, `row` from 0 among rows with a non-empty cell, `column_index` from 0. `table: null` for a number in running text (then only `page` and `printed_value` are checked). |
| `row_cells` | The whole printed row, cell by cell, as `show_source.py` shows it. |
| `column` | The column header as printed, for example `31/12/2024`, `Năm nay`, `Số đầu năm`. |
| `line_code` | The printed line code (`"270"`), or `null` when the row has none (bank forms, notes). |
| `printed_value` | The cell text exactly as printed, for example `2.998.867.342.581` or `(20.000)`. The calculator re-reads the cell and refuses the label if the text differs. |
| `printed_unit` | The unit that applies to this row, as a bare unit: `VND`/`đồng`, `nghìn đồng`/`Ngàn VND`, `triệu đồng`/`Triệu VND`, `tỷ đồng`, `đồng/cổ phiếu`, `cổ phiếu` or `%`. A row's own unit wins over the table's (an EPS row marked `(VND)` in a `Ngàn VND` table is in đồng). |
| `unit_evidence` | Where the unit was read, quoted, for example `trang 9, dưới tiêu đề: "Đơn vị tính: VND"`. |
| `number_format` | Optional, default `vi` (dots group thousands, a comma marks decimals). `en` for a report printed the English way. |
| `reading`, `reading_note` | Only for a cell the strict rules cannot read (glued OCR cells, odd separators): the labeller's reading as a plain decimal (`-963717122052`) and how it was confirmed. Its digits must appear in the printed cell and its sign must match the printed sign. |
| `multiplier` | Optional; if written, it must equal the scale of `printed_unit`. **Computed** with `normalized_value` (the value in đồng, shares or as a fraction) and `dimension`. |
| `other_ocr_locations` | Optional, as in silver: other places the same figure is printed. |

A number taken from the question itself (for example "chia đều cho 4 quý") is an operand `{"name": "quarters", "kind": "constant", "value": "4", "source": "question"}`.

### 3.5 Programs

Each step is `{"id": "...", "op": "...", "args": [names]}`; `args` name operands or earlier steps. Allowed operations (no expression is ever evaluated as code):

| `op` | Arguments | Result |
|---|---|---|
| `identity` | 1 | the value |
| `abs` | 1 | the magnitude (an expense printed in parentheses, when the question asks how much was spent) |
| `sum`, `mean`, `median`, `max`, `min` | 2 or more, one dimension | as named |
| `argmax`, `argmin` | 2 or more, plus `"labels"` (one per argument) | the winning value and its label; a tie is an error |
| `difference` | `[a, b]` | a − b |
| `ratio` | `[a, b]` | a / b; amount / amount is a fraction, amount / shares is đồng per share, anything / a constant or percentage keeps a's dimension |
| `pct_change` | `[current, base]` | (current − base) / \|base\|; a zero base is an error; a negative base is a warning (section 5.3) |
| `cagr` | `[first, last]`, plus `"periods"` | (last / first)^(1 / periods) − 1, both positive |

Amounts, per-share values, share counts and fractions never mix in `sum`, `difference` or a comparison; the calculator refuses such a program.

### 3.6 Gold units

| `answer_kind` | Allowed `gold_unit` | The scorer compares the system's number after |
|---|---|---|
| `amount` | `VND`, `nghìn đồng`, `triệu đồng`, `tỷ đồng`, `trăm tỷ đồng`, `nghìn tỷ đồng` | dividing by the unit's scale |
| `amount_usd` | `USD`, `nghìn USD`, `triệu USD`, `tỷ USD` | dividing by the unit's scale (requires USD unit on the answer) |
| `per_share` | `đồng/cổ phiếu` | nothing (scale 1; the system returns EPS as a plain đồng number, K31) |
| `count` | `cổ phiếu`, `count`, `unitless` | nothing (scale 1) |
| `ratio`, `growth` | `ratio` (a fraction, 0.15) or `percentage` (15); `ratio` also allows `count`/`unitless` for unitless counts (B1) | × 100 for `percentage`, scale 1 for `count`/`unitless` |
| `ratio_difference` | `ratio` or `percentage_points` | × 100 for `percentage_points` |

A difference of two ratios is in percentage points, never `percentage` (K30); the calculator refuses `percentage` there. `scripts/evaluate_silver.py` has no per-share, count or percentage-point unit (K39), so the holdout scorer maps `đồng/cổ phiếu` and `cổ phiếu` to its `VND` (scale 1) and `percentage_points` to its `percentage` before calling `score_case`; `scripts/evaluate_silver.py` itself is unchanged.

### 3.7 Tolerance

The default, `{"rel_tol": 1e-9, "abs_tol": 1e-9}`, is tight on purpose: a correct answer read from the same printed cells differs from the gold value only by floating-point noise (about 1e-15), while a misread digit must count as wrong. The P4.3 scan found GAS 2018 line 440 misread by 10 million đồng; at silver's usual `rel_tol` of 1e-4 such an answer would be scored correct. On silver v2 (development data, measured 2026-11-27 with layer 3 off), every one of the 77 answers scored correct was within 1e-12 of its label, so this default would not have turned any correct silver answer into a wrong one. The ceiling is `rel_tol` and `abs_tol` at most 1e-6; a label above it is refused. When the same figure is printed at two precisions (a report in đồng and a later one in triệu đồng), the more precise figure is the gold value and the other precision is an alternative (section 5.3), not a looser tolerance.

### 3.8 Examples (synthetic company AAA, not a sealed question)

A value label as the labeller writes it (the calculator then adds the computed fields):

```json
{"case_id": "HV1_0101", "source_question_id": 101, "question": "Tăng trưởng doanh thu thuần của AAA năm 2024 là bao nhiêu phần trăm?", "split": "holdout_v1", "labeler": "claude-opus-5-5", "labelled_on": "2026-12-01", "label_origin": "pre-run", "review_status": "agent_labelled_not_human_verified", "tickers": ["AAA"], "ground_truth_status": "ANSWERABLE", "expected_system_behavior": "RESOLVE_AND_CALCULATE", "label_confidence": "certain", "evidence_confidence": "HAI_NGUON", "cross_check": "revenue_2023 equals the current-year column of the 2023 report, page 12", "gold_unit": "percentage", "operands": [{"name": "revenue_2024", "kind": "amount", "ticker": "AAA", "report_year": 2024, "fiscal_year": 2024, "scope": "consolidated", "statement": "income_statement", "source_path": "data/external/ViFinQA/financial_statements/AAA/2024/AAA_financial_statements_2024_consolidated/AAA_financial_statements_2024_consolidated_extracted.txt", "page": 3, "table": 0, "row": 1, "column_index": 2, "row_cells": ["Doanh thu thuần về bán hàng và cung cấp dịch vụ", "10", "500.000", "400.000"], "column": "Năm nay", "line_code": "10", "printed_value": "500.000", "printed_unit": "triệu đồng", "unit_evidence": "trang 3, dưới tiêu đề: \"Đơn vị tính: triệu đồng\""}, {"name": "revenue_2023", "...": "same row, column_index 3, column \"Năm trước\", fiscal_year 2023, printed_value \"400.000\""}], "program": [{"id": "growth", "op": "pct_change", "args": ["revenue_2024", "revenue_2023"]}]}
```

The calculator computes `answer_kind` `growth`, `gold_value_exact` `"25"`. A refusal label:

```json
{"case_id": "HV1_0102", "source_question_id": 102, "question": "Dự báo doanh thu của AAA năm 2026 là bao nhiêu?", "split": "holdout_v1", "labeler": "claude-opus-5-5", "labelled_on": "2026-12-01", "label_origin": "pre-run", "review_status": "agent_labelled_not_human_verified", "tickers": ["AAA"], "ground_truth_status": "OUT_OF_SCOPE", "expected_system_behavior": "REFUSE_UNSUPPORTED", "label_confidence": "certain", "refusal_reason": "Câu hỏi dự báo; ngoài phạm vi sản phẩm (AGENTS.md mục 1)."}
```

## 4. How the scorer reads a label

`scripts/evaluate_holdout.py` scores each answer with `scripts/evaluate_silver.py::score_case`, unchanged, after the unit mapping in section 3.6:

| Outcome | When |
|---|---|
| `CORRECT` | An answer (status SUCCESS or WARNING) whose number matches the gold value or a listed alternative within the tolerance; or a refusal of the labelled kind. |
| `WRONG_ANSWER` | An answer whose number does not match. |
| `OVER_ANSWER` | An answer to a label without a gold value. |
| `OVER_REFUSAL` | No answer (ERROR or REJECTED) on a `RESOLVE_AND_CALCULATE` label. |
| `WRONG_REFUSAL` | No answer on a refusal label, but of another kind: for example REJECTED (verification failed) where the label expects `REFUSE_INSUFFICIENT_EVIDENCE` (the silver case SV1_0617). |

Refusal kinds: `REFUSE_UNSUPPORTED` and `REFUSE_AMBIGUOUS` accept `USER_INPUT_ERROR`; `REFUSE_INSUFFICIENT_EVIDENCE` accepts `USER_INPUT_ERROR` and `DATA_NOT_FOUND`.

The headline is the **verified-wrong rate**: `WRONG_ANSWER` + `OVER_ANSWER` among answered questions (AGENTS.md section 7), with a Wilson 95% interval. A `WRONG_REFUSAL` shows no number, so it is neither verified-wrong nor over-refusal; it is reported as its own count, next to "refused, any kind".

Two rules are stricter than the silver scorer, and both can only turn a `CORRECT` into a `WRONG_ANSWER`:

- **Named winner** (owner decision 2026-11-27). When a label has `accepted_answers`, an answer is correct only if its number and the company or year it names match the same reading (names compared ignoring case and spacing): with readings (A, 100) and (B, 90), the answer (A, 90) is wrong. The silver scorer compares numbers only, so it could not see a wrong year attached to the right amount (`docs/benchmark_corrections.md`, SV1_0822).
- **An answer with no number** is wrong (the silver scorer would stop with an error).

Labels marked `uncertain` count in the gate like any other label (owner decision 2026-11-27); the summary also reports the same scores for certain and uncertain labels separately, so the owner can see how many verified-wrong answers rest on an uncertain label.

The gate verdict follows the owner's P5.1 decision of 2026-11-19, pooled over every answered question of a configuration:

| Verdict | When |
|---|---|
| `PASS` | No verified-wrong answer and the upper Wilson 95% bound is at most 5% (73 answered questions or more). |
| `FAIL_SAMPLE_SIZE_ONLY` | No verified-wrong answer, but too few answered questions for the bound to reach 5%. Under P5.1 the layer may stay on, labelled "thử nghiệm", and the thesis says the gate is not proven. |
| `FAIL` | At least one verified-wrong answer: under P5.1 the layer is not enabled, even where the Wilson bound alone would be within 5% (the summary shows that bound too). |

Each configuration gets its own verdict, and the summary names the layers it decides (owner decision 2026-11-27): the layer-3-off verdict decides layers 0-2 (base path and template planner); the layer-3-on verdict decides layer 3, read together with `comparison`, the other two M4 gate conditions as counts (whether safe coverage rises, and how many questions correct with layer 3 off are not correct with it on), which the second of the two runs reports once both have completed on the same labels and code. The owner applies the verdicts at P5.6.

## 5. Labelling procedure (stage B)

### 5.1 Before the first label

- This branch is merged into `main`. The coordinator has created the tag `p5-freeze` on the merged commit and recorded in `docs/holdout_v1_seal.md` (section "P5 records", one Markdown-only commit): the full commit hash of the tag as `Code freeze commit`, and the SHA-256 of `data/processed/financial_facts.parquet` as `Facts parquet SHA-256`, after making sure the main checkout's parquet is the one the frozen code builds. Until the freeze commit is recorded, `--write` refuses.
- The labeller works in the main checkout, which holds `data/processed/holdout/`, at the frozen commit, with no edits to tracked files. It reads `AGENTS.md`, this document, `docs/holdout_v1_seal.md` and the skills `finrag-source-reading`, `finrag-units` and `finrag-eval-integrity`.
- The labeller writes its own model ID in every label and checks that it is not the planner's model family (rule 4).

### 5.2 Batches and the ledger

- The measured questions are the sealed IDs without 3 and 5, sorted ascending: 244 positions. Batch k covers positions 25(k−1) to 25k−1; batch 10 has the last 19. Batches go in order.
- After each batch, append one line to `data/processed/holdout/holdout_v1_labelling_ledger.jsonl`: `{"batch": k, "positions": [first, last], "labelled": n, "value_labels": n, "refusal_labels": n, "uncertain": n, "calculator_errors": 0, "calculator_warnings": {"code": n}, "labeler": "...", "started_at": "...", "finished_at": "..."}`. Counts only: no question ID, no text, no value. The coordinator may read the ledger; it shows progress, not content.
- A batch is finished when `python scripts/compute_holdout_answers.py` reports no error for any label in it.

### 5.3 For each question (mandatory)

1. **Read the question** from `data/external/ViFinQA/questions/questions.jsonl` by its ID only; never print or page through the file (that is how questions 3 and 5 were exposed).
2. **Fix the reading.** Apply the owner's recorded decisions on meaning, and nothing else:
   - No scope named: the consolidated report (owner decision of 2026-11-19 for banks; the silver labels read other companies the same way). A company that publishes a single report without a scope (EVF): that report, with the assumption in `note`.
   - "công ty mẹ", "ngân hàng mẹ", "khối ngân hàng mẹ": the separate report.
   - A figure restated in a later report (a different value): the latest report that prints it wins (K22). The same figure printed at another precision in another report (seen during check 7) is not a restatement: the more precise figure is the gold value and the other is an alternative, with `ground_truth_status` `AMBIGUOUS` and `note` "same figure, two precisions".
   - Wording about earnings per share is basic EPS (owner decision of 2026-11-11), with the assumption in `note`.
   - "Tổng", "tổng cộng" or "tổng số" directly before a line name is part of the name and does not add year-end balances over several years; a separate sum word ("tổng giá trị", "lũy kế") does (K48, owner decision of 2026-11-11).
   - A difference named "hiệu" or "A trừ đi B" is A − B in the order the question names them (P4.5, merged with the owner's approval). For "chênh lệch giữa A và B" with no direction, give A − B and list \|A − B\| as an alternative.

   Where no owner decision fixes a reading that changes the answer, do not adopt the reading FinRAG happens to use: label `AMBIGUOUS` with one program per defensible reading (for example ROE or ROA on closing versus average equity or assets, as silver did), or `UNDERSPECIFIED` if the question cannot be answered without asking. A growth over a negative base gets the other convention as an alternative or an uncertain label (the calculator warns).
3. **Find the page** with `show_source.py` (`--doc ... --find "..."`, then `--page N --context 1`). Never the parquet, never FinRAG output.
4. **Run the seven checks** of `finrag-source-reading` on every operand: which statement; face statement or note; which unit (the table's, then the row's own); which column and period; which row (code and label words); the sign; and an independent cross-check (the same figure in the next year's comparative column, an accounting identity, or the subtotal it belongs to). Record the cross-check in `cross_check`. If no cross-check is possible, set `evidence_confidence` to `MOT_NGUON` and consider `uncertain`.
5. **Record each operand** exactly as printed: `printed_value` is the cell text verbatim and `row_cells` the whole row as `show_source.py` shows it. Units go in `printed_unit` as a bare unit, with the quoted evidence in `unit_evidence`.
6. **Write the program** with the operations of section 3.5 and choose `gold_unit` (section 3.6): the unit the question asks for, otherwise `VND` for amounts and `ratio` or `percentage` as worded. Never round the gold value to the question's wording.
7. **Run the calculator** (`python scripts/compute_holdout_answers.py`) and fix every error. Read every warning in the report and act on it: `single_separator_three_digits` (confirm the separator convention against neighbouring cells), `unit_not_seen` (re-read the unit), `negative_base`, `manual_reading`, `per_share_scaled`, `hand_value_rounded`, `unused_operand`.
8. **Refusals**: choose the status of section 3.2, give `refusal_reason`, and add no operands.

### 5.4 Uncertain labels

Mark a label `"label_confidence": "uncertain"` with an `uncertainty_note` whenever the labeller is not sure of it: a figure resting on one reading of a damaged cell, a reading that needed `reading`, a convention judgement no owner decision covers, hesitation between two refusal kinds, or a question whose meaning stays unclear. Do not resolve doubt by guessing. Uncertain labels are scored like the others and reported separately, in aggregate only.

### 5.5 Freezing the labels

1. When all ten batches are clean, run `python scripts/compute_holdout_answers.py --write` once. It writes only if no label has an error, the seal doc records the code freeze commit, and the seal doc holds exactly one "Labels file SHA-256" row reading "not recorded yet" (a missing seal doc, a missing or repeated row, or any other value refuses). Then run it again without `--write`: zero errors, and every gold value `exact`.
2. Report to the coordinator, counts only: labels; value and refusal labels; each `ground_truth_status`; uncertain labels; `MOT_NGUON` labels; warnings by code; and the file's SHA-256.
3. The coordinator records the SHA-256 as `Labels file SHA-256` in `docs/holdout_v1_seal.md` (a Markdown-only commit). From then on `--write` refuses to change the labels.
4. A correction found before the run: the coordinator removes the recorded hash, explains the change in the seal doc, the labeller corrects and re-freezes, and the new hash is recorded. After a run has started, labels never change.

### 5.6 Owner decisions of 2026-12-01: effort and pre-freeze review

- **Effort.** Batches 1 to 7 were dispatched at max effort, and so were the parts of batches 8 and 9 written before 2026-12-01 (25 and 17 labels; batch 8 not yet in the ledger). The check of batch 8, the rest of batch 9 and batch 10 are done at xhigh effort, same model. The ledger does not record effort, so this paragraph is the record. No measurement compares the two efforts on this work.
- **Pre-freeze review.** After all ten batches are in the ledger and the owner has answered the open convention questions, and before section 5.5 starts, one new agent (max effort, a Claude model, not a labeller of these batches) may read the sealed questions and the labels. It applies the owner's answers to all 244 labels in the same way and re-checks every label marked `uncertain` or `AMBIGUOUS`. For those it derives the answer from the raw pages before it opens the existing label. Rules 3 to 7 of section 1 bind it as they bind the labeller. It reports counts only: labels reviewed, agreed, changed by kind of reason, and left uncertain. Labels it makes or changes stay agent-made and not verified by a person.

### 5.7 Owner decisions of 2026-12-02: conventions and replacement reviewer

The owner approved the following conventions before the system was run. A clear question admits only the reading it names. For an ambiguous question, use the wording and raw OCR evidence to justify each accepted reading independently. Apply these conventions without consulting FinRAG output.

| Rule | Decision |
|---|---|
| A1 | For bare revenue, accept gross and net revenue when both are defensible. |
| A2 | Use the stated line when the question names it. If more than one line or sum fits, give a finite list of accepted readings and support each with the wording and the source report. |
| A3 | For the same line and period use the latest report that prints it, even without a restatement notice (K22). If newer reports combine or split that line, use the report that still prints the requested line. For a difference of one printed unit justified by rounding, accept both precisions. |
| A4 | For an amount spent, accept the positive magnitude and the printed negative amount. Preserve the sign of net cash flow. |
| A5 | End-of-year wording points to a balance and during-the-year wording to a flow. When both readings are defensible, document and accept both. For amounts due during a year, consider both the opening and closing balances, justify each accepted reading and mark the label uncertain. |
| A6 | A parent's name in the title of a consolidated line is part of the line name. It does not select a separate report. Resolve an abbreviated company name to the company in the corpus when the match is clear. |
| A7 | Take the arithmetic mean of the individual ratios for either multiple years or multiple companies. |
| A8 | Use the line that matches the wording when a deduction is printed separately. |
| B1 | Record the number of years or companies as a unitless count. Normalize share counts to individual shares. |
| B2 | Keep the original currency without converting it and mark the label uncertain when the unit is not printed. |
| B3 | Treat a dash as zero when the print convention and a reconciled total support that reading. Agreement of the total alone cannot establish that a dash means zero. |
| B4 | If the recomputed ratio or mean rounds to the printed value, accept both. If it does not, use the printed value and mark the label uncertain. |
| B5 | Check the printed report year and amount column for all 244 labels. Prefer the printed year over the folder name. |
| B6 | Record ambiguity and uncertainty independently. |

For B1–B3, report counts by reason before section 5.5 if the frozen calculator cannot represent a reading faithfully. Preserve the printed evidence and leave an unresolved case for the owner instead of substituting an unrelated unit, changing the printed cell, or changing the frozen code.

The owner authorised one fresh Codex session to replace the Claude reviewer in section 5.6 because Claude was unavailable. The session must not have labelled the original batches. The review order, bounds on sealed access, and aggregate reporting stay as in section 5.6. Record the reviewer model in the aggregate review report and in labels it creates or changes. The replacement is an owner-approved exception for review and does not establish a separate model family from the planner. The labels remain agent-made and have not been verified by a person.

On 2026-12-09, the owner authorised transferring the remaining pre-freeze review (238 pending cases: 35 blind rechecks and 203 non-blind reviews, continuing from the 6 prior Codex-reviewed cases) to Antigravity (Gemini model family — independent of both the `claude-opus-5-5` labeller and the `openai/gpt-oss-120b` layer-3 planner). The same review order, sealed-access boundaries, conventions (A1–B6), and aggregate-only reporting rules of sections 5.6 and 5.7 apply; labels remain agent-made and not verified by a person (`agent_labelled_not_human_verified`).

On 2026-12-10, after the 244-label pre-freeze review identified 3 labels blocked only by missing `gold_unit` entries under B1/B2 (1 foreign-currency USD amount and 2 unitless counts), the owner approved extending the P5 label calculator and scorer unit tables (`scripts/compute_holdout_answers.py` and `scripts/evaluate_holdout.py`) to support USD amount units and unitless counts (`count`/`unitless`), without changing any code in `src/`, and re-tagging `p5-freeze` so all 244 measured questions remain in the P5 evaluation.

## 6. Running the measurement (stage C)

All commands run in the main checkout, at the frozen code, with a clean working tree:

1. `python scripts/evaluate_holdout.py --configuration layer3-off --preflight-only`, and the same for `layer3-on`. Every check runs, nothing is asked or written. Fix whatever it refuses.
2. `python scripts/evaluate_holdout.py --configuration layer3-off`.
3. `python scripts/evaluate_holdout.py --configuration layer3-on`, where Groq is reachable (home network). It reads the LLM settings from `.env`, as `scripts/run_layer3_coverage.py` does, and paces fresh calls under the tokens-per-minute budget (`--tpm`, default 7,000). If a call fails twice the run stops before scoring, is logged as aborted, prints no score, and can be started again; replies already received are reused from `data/processed/holdout/llm_cache/`.
4. Each completed run prints the aggregate JSON and one row for the evaluation log. The coordinator adds that row to `docs/holdout_v1_seal.md` (a Markdown-only commit, which does not block the other configuration).
5. A configuration that has completed, whose run never logged an end, or whose result or summary file exists without a completed entry in the run log cannot run again unless the owner approves: `--owner-approved-rerun "<who approved, when, why>"`. The note is logged, and the earlier run's files are kept with a `.superseded-<time>` suffix. A running scorer holds `data/processed/holdout/holdout_v1_run.lock`, taken before it reads the run state, so a second invocation started meanwhile is refused; if a run dies without removing the lock, the owner deletes it after checking that no run is active.
6. P5.6: the owner decides which layers to enable from the verdicts: layer 3 off for layers 0-2, layer 3 on with the comparison for layer 3 (owner decision 2026-11-27). Reading the per-question results (`holdout_v1_results_*.jsonl`) needs the owner's authorisation, and once anyone reads them and code changes, the set becomes development data (seal rule 4).

Why Markdown commits are allowed after the tag (owner decision 2026-11-27): the label hash, the freeze commit and the evaluation log are recorded in the seal doc after the freeze, so HEAD cannot stay at the tag. The scorer therefore requires the tag to be HEAD or an ancestor of HEAD with only `.md` files changed since; FinRAG reads no Markdown file at run time.
