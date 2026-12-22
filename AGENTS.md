# FinRAG Development Rules (AGENTS.md)

Last reviewed: 2026-12-15

This file is the operating contract for every human or AI agent (including Antigravity) that changes this repository. Read it fully before making any change.

**Precedence:** explicit user instruction in the current task > this file > README.md / PRODUCT.md / DESIGN.md / docs/. If two documents disagree, do not silently pick one: report the conflict and ask.

**Read first.** Some clients load only the first 24 to 32 KB of this file, and Section 10 rule 13 starts near byte 42,000. Whatever you load, these hold: only the owner decides merging into `main`, anything touching the sealed holdout or the M4 gate (P5), editing labels, benchmarks or gold files, financial-policy decisions, and advancing a milestone. Nobody pushes, opens a PR, or reads or prints `.env`. A called agent never commands the coordinator. Before delegating or calling another client, read Section 10 rules 11 to 13 and `docs/agent_handoff.md` Section 8 in full.

**Client scope:** the project, financial, data, evaluation and approval rules are shared. A client-specific model, dispatch command, permission setting or worktree convention applies only to that client. Identify the executing client from the actual session, not the model's brand or a referenced directory name. Reading another client's reference does not activate its integration. If the client is unknown, apply the shared contract and leave model/tool selection to the host rather than importing another client's defaults.

| Source | Applies to | Responsibility |
|---|---|---|
| `AGENTS.md` shared sections, PRODUCT/DESIGN and project evidence | Every client | Product scope, financial integrity, tests, provenance and owner gates |
| Section 10 rule 11, `.claude/agents/`, `.claude/settings.json`, `.claude/skills/finrag-task/` | Claude Code only | Claude dispatch, model and workspace procedure |
| Section 10 rule 12, `.codex/`, `.agents/skills/finrag-codex-*/` | Codex only | GPT routing, Codex dispatch, workspace and regression entrypoints |
| Other `.agents/skills/finrag-*/` domain entrypoints | Optional shared domain guidance | Read the linked financial/evaluation methods; use the executing client's orchestration and permissions |
| Section 10 rule 13, `docs/agent_handoff.md`, `docs/tasks/` | Any call between Claude Code, Codex and Antigravity | Who coordinates, who may call whom, review, ownership and owner gates; not a model policy for any client |

Antigravity and other clients keep their own configured models, skills and permissions. The Codex GPT-only policy does not select or restrict their models and does not change FinRAG's application LLM provider. Do not create aliases that give a Codex orchestration skill the same generic name as a Claude skill. A linked domain reference is a source of methods, not authorization to launch another client or apply its model defaults. Calls between clients are governed only by Section 10 rule 13.

---

## 1. Project definition

FinRAG is a long-term AI/NLP research and engineering project for **trustworthy financial question answering and analysis over Vietnamese corporate financial reports**. It may later become a 2027 graduation thesis.

FinRAG is **one product with one QA pipeline**. Corpus-grounded question answering (find the right evidence) and numerical reasoning (derive the answer from the evidence) are capabilities inside that pipeline, not separate products. They are separate *modules* only for testing and replacement, and they communicate through shared data contracts (Section 4).

### In scope (current)
- Questions about figures and standard ratios in Vietnamese corporate financial statements: single facts, ratios, period-over-period growth, and (once milestones allow) multi-step comparisons.
- Every answer carries: result, formula or program trace, evidence with provenance, verification status, and any assumptions.
- Refusal or clarification when evidence is missing, ambiguous, or the request is unsupported.
- Bank statements (21 commercial banks and EVF; balance sheet and income statement, about 10 items): approved by the owner on 2026-11-19 to be built before P5. Ingestion phase 1 is done (2026-11-22, branch `banks-ingest`, awaiting review and the owner's merge): the face balance sheet and income statement are read into facts with `schema_family="credit_institution"` (`src/ingestion/credit_institution.py`). Phase 2 (answering ten items after the bank's own identities pass) is built on branch `banks-answer` (2026-11-26/27, awaiting the owner's merge); on `main` these tickers are still refused until it merges (K17). Policy: `docs/development_plan.md`.

### Out of scope (until explicitly approved)
- Investment advice, forecasting, opinion, or open-ended analysis ("assess…", "predict…").
- Insurance and securities-specific statement schemas. (Bank schemas moved in scope on 2026-11-19, see above; restatements keep K22 for banks.)
- Raw PDF ingestion, dense/hybrid retrieval, knowledge graphs, autonomous agents, fine-tuning.
- Supplied-context input mode (ViNumQA-style). The only input corpus is ViFinQA/TiniX.

---

## 2. Current state (as of 2026-12-15)

Status labels: **REPORTED** = stated in repo docs, not re-verified by the agent; **VERIFIED** = confirmed by running it (source named); **SUSPECTED** = found by reading code, not yet reproduced; **NOT OBSERVED** = looked for and not found in the current corpus.

Note on tooling: **Antigravity** refers to the autonomous AI pair programming system acting under user instruction and verification.

### Stage
**M4 has not passed the P5 gate.** The owner decided P5.6 on 2026-12-15. Layer 3 stays off for release. Only the owner may set `FINRAG_LLM_PLANNER=on` in the local `.env` for development-set experiments. P6/M5 requires separate owner approval.

**VERIFIED from aggregate reports** on 2026-12-15. The 2026-12-14 runs of `python scripts/evaluate_holdout.py --configuration layer3-off` and `--configuration layer3-on` used `p5-freeze` at `65417cb`. Both `holdout_v1_summary_layer3-*.json` reports match the [evaluation log](docs/holdout_v1_seal.md#evaluation-log). Each configuration answered 55/244, with 3/55 verified-wrong answers (Wilson 95% upper bound 14.9%), 187/242 over-refusals and 52/244 safe answers. All three errors were in single-fact lookups. An agent made the labels. No person verified them.

### Implementation history

MVP v0.1 (data foundation → retrieval → deterministic reasoning → verification → application service → Streamlit UI) is implemented. The hardening phase has progressed through **M0, M1, M1b, M2a, M2b, and M3 (completed)**. **M4 (Program layer)** development history: layers 1 and 2 are done; layer 3 (LLM planner, plan steps P3.1–P3.6) is built and measured on the development questions (2026-11-09). On 2026-11-10 the owner answered P3.7: **the owner enabled layer 3 for the development set**, labelled "thử nghiệm" in the UI. The switch lives only in the owner's gitignored `.env` (`FINRAG_LLM_PLANNER=on`); the code default and `.env.example` stay off, so a clean clone does not call an LLM. From then on the reference coverage and silver measurements are the ones with layer 3 on, reported next to layer 3 off. The same day the owner approved a fix step before P4 (K44–K47 fixed; a layer-3 plan that fails its checks is refused without being run). On 2026-11-11, after the review of that step, the owner decided that per-share wordings are read as basic EPS with a shown assumption, that the base path keeps answering SSI, MBS, FTS and BVH, and that K48 is fixed now and K49 later. On 2026-11-26/27 bank phase 2 was built on branch `banks-answer` (merged 2026-11-27, see Section 5). The LLM provider layer (plan step P2) is done (2026-11-09); only layer 3 calls it, and only when `.env` sets `FINRAG_LLM_PLANNER=on`.

### Implemented (VERIFIED)
- Facts (rebuilt 2026-11-18 for K27, K28 and K33 on branch `codex/k-ingest`; before that 2026-11-08 for K26 and 2026-11-02 for K19 and K21): 365,954 rows, of which **17,418** carry a `quality_flag` and never answer (VERIFIED by reading the rebuilt parquet, 2026-11-18; 16,415 before: 1,003 flags added, none removed). `statement_type` (VERIFIED, same parquet): 192,021 balance sheet, 83,121 cash flow, 56,929 income statement, 33,883 untyped; the rebuild changed it for 80,460 facts (REPORTED by Codex, `docs/tasks/k-ingest.md`). Units: 346,648 declared, 19,103 inferred, 203 unknown (unchanged). No fact was added, removed or changed in value; fact IDs cited by the benchmarks, silver v2 and tests are preserved (REPORTED, same file). The main checkout's `data/processed` now holds this rebuild too (REPORTED by the coordinator, 2026-11-22).
- Data: 1,973 report files from 100 tickers, report years 2015–2025. The `circular_200` facts come from **78 tickers** (338,714 facts when first counted in M0; 365,954 after the later rebuilds above). The other 22 tickers are 21 commercial banks and EVF (a finance company) whose statements use forms B0x/TCTD (Circular 49/2014), not the Circular 200/133 line-code layout; they had no facts until bank ingestion phase 1 (next bullet; first gap analysis: `docs/bank_ingestion_gap_analysis.md`).
- Bank ingestion, phase 1 (2026-11-22, branch `banks-ingest`, head dba4609 = `main` 3ac91e2 plus this work; counts REPORTED by the workers' runs, Python 3.11.9, not re-run by the docs worker): 431,287 facts = 365,954 `circular_200` (unchanged: `DataFrame.equals` True and equal fact-ID sets against `main`'s build) + 65,333 `credit_institution` (22 tickers, 411 reports, 46,977 balance sheet, 18,356 income statement). 19 item keys (`bank_item`): 10 meant to be answerable in phase 2 (loan loss provision balance, total assets, gross customer loans, profit after tax, total profit before tax, credit provision expense, total liabilities, deposits at other credit institutions, intangible fixed assets, fixed assets) and 9 used only for identity checks; of 401 annual reports, 363 have all 10 answerable keys and 340 all 19. **No answer path was added**: coverage stays 166/766 with layer 3 off (identical per question to `main` except latency) and silver v2 147/148 with `verified_wrong` 0 (REPORTED by the workers). Bank facts have no `line_code`; opening balances map to fiscal year Y-1. New quality flags: `interim_report` (HDB 2023 `_1`, 447 facts), `duplicate_document` (8 second copies, 1,253), `glued_numeric_cell` (175, value NaN), `carried_forward_row` (160), `unit_conflict` (70), `malformed_numeric_cell` (26, value NaN), `scope_conflict` (0). Identities over keyed, unflagged facts (rounding = 1 printed unit; pass/fail, REPORTED): total assets = total liabilities and equity 765/0; total assets = liabilities + equity 767/4 (SHB minority interest outside equity; NVB 2016 printed rounding); net loans = gross loans - provision 788/0 (used to assign the keys, so not independent); net interest income 751/0; profit after tax = profit before tax - tax 793/2 (EIB 2021 separate: OCR shifted the tax rows, so the key "profit after tax" holds the tax, and only this identity catches it); extra profit before tax = pre-provision profit - provision 740/41 (extra printed rows at NVB X.2, MSB 2015 reversal, SHB 2015 VAMC). Phase 2 must run these identities before it answers. Reviews: Codex round 1 (three P2 findings: inherited unit conflicts, contradictory scopes, opening wording versus year; fixed) and round 2 (three more P2 findings on constructed cases: inherited titles in the unit vote, explicit date versus opening wording, both-balances ambiguity; fixed by the worker). None of the six occurs in the corpus and the rebuilt facts are byte-identical to the first phase-1 build. With the two-round limit there was no third review; the coordinator checked the last diff. The main checkout's parquet is not rebuilt until the owner runs `python scripts/prepare_data.py` there after merging.
- Retrieval: metadata filter (ticker, year, scope, line_code) + ephemeral BM25 over candidates (`src/retrieval/`).
- Reasoning: `FinancialReasoningEngine` + `MetricRegistry`, 8 metrics: `net_revenue`, `net_income`, `total_assets`, `equity`, `net_margin`, `roa`, `roe`, `revenue_growth`. Operations: identity, ratio, difference, yoy_growth, percentage_change. Unit scaling applied to convert raw cell values to standard base currency (M2a).
- Typed Resolution & Safe Abstention (M1): `src/financial/resolution.py` categorizes queries into `resolved`, `ambiguous`, `unsupported`, `needs_clarification`. Fixes catch-all metric selection (K1) and classification bugs (K15).
- Canonical Query Parser (M1b): Unified parser in `src/pipeline/query.py` eliminating redundant parsing code between retrieval and reasoning (K8).
- Data Semantics (M2a): `src/financial/semantics.py` provides `parse_unit_scale`, `infer_statement_type`, and `is_opening_period_label`. Disambiguates Line code 60 between Income Statement and Cash Flow (K5); identifies 20,355 rows with opening balance format `01/01/YYYY` (K4); handles unit scales (VND, nghìn VND, triệu VND, tỷ VND) with explicit `unit_status = "unknown"` state (K3, K16).
- Independent Verification & Accounting Identities (M2b): `VerificationEngine` upgraded with independent query re-parse (`_verify_independent_query_parse` fixing K2), typed `CheckStatus` (`PASS`, `FAIL`, `WARNING`, `NOT_RUN`), Balance Sheet accounting identities ($270 = 300 + 400$, $270 = 100 + 200$), fact-level quality flags, and cross-report comparative figure reconciliation.
- Application: `FinRAGApplication.ask()` returning typed `FinRAGResponse` DTOs with latency, confidence status, and actionable guidance for abstentions. It gathers same-report supporting facts so accounting identities and comparative reconciliation run on real answers.
- UI: Streamlit app (`ui/app.py`, `ui/theme.py`) featuring an institutional 5-tier layout (Resolution $\rightarrow$ Calculation & Substituted Formula Trace $\rightarrow$ Grouped Verification $\rightarrow$ Evidence Provenance $\rightarrow$ Audit Trail) with strict HTML escaping (`_esc()`) for OCR labels (K11).
- Bank phase 2 (2026-11-26/27, branch `banks-answer`, commits 6b0dbb5 feature, 2e6fed6 manifests, eedbebb review fixes, 806626e labels, 2d81d29 last fix; figures REPORTED by the workers' runs, Python 3.11.9, coverage counts recounted from the committed CSV; awaiting the owner's merge): ten bank items are answered through the template planner and program layer (`src/financial/program/bank.py`) from `schema_family="credit_institution"` facts: loan loss provision balance, total assets, gross customer loans, profit after tax, total profit before tax, credit provision expense, total liabilities, deposits at other credit institutions, intangible fixed assets, fixed assets. They are not offered to layer 3 (prompt hash unchanged); a question naming a bank never reaches the base path or layer 3, and an unsupported bank question gets a Vietnamese refusal listing the supported items. Identities run per report and year column before a number is shown: total assets = total liabilities and equity (total liabilities + equity only when that row is absent); net loans = gross loans - provision; profit after tax = profit before tax + signed tax; for provision expense, profit before tax = profit before provision + rows printed between. FAIL gives REJECTED with no number; a check that cannot run gives NOT_RUN and a Vietnamese warning, never a pass; conflicting values in a reference row FAIL, an unknown-unit reference row is NOT_RUN (checked first). K22 holds: the latest report wins, two different values in the latest report refuse, flagged facts never answer. Provisions are read by size with a shown note; a positive (reversal) provision-expense row is refused. Total-liabilities answers also check total liabilities + equity = total assets (rejects SHB 2014 and 2016 consolidated, minority interest outside equity). Known corpus rejections: EIB 2020 separate (profit before tax, profit after tax, provision expense; OCR tax shift) and SHB 2020 separate (provision expense); EIB 2021 separate profit after tax is answered from the 2022 report with a restatement warning. Scope: no scope word means consolidated; "ngân hàng mẹ", "khối ngân hàng mẹ", "công ty mẹ" mean separate; EVF without a scope uses its single report with a shown assumption. New wordings and short bank names are in the planner and `src/pipeline/query.py`; three general wordings ("tăng … so với", "độ chênh lệch", "tỷ trọng … trong") also apply to all companies, and "tăng trung bình … so với" is refused as average growth. Still refused: notes, off-balance-sheet items, items outside the ten, three or more banks, condition and threshold questions, cash flow; look-alike development questions 2, 317, 609, 738, 751, 754, 756, 757, 771, 819, 928 and question 104. Reviews: Codex round 1 (3 P2 findings: an average increase read as an endpoint change; conflicting total-resources rows passed; unknown-unit reference rows passed; fixed in eedbebb), round 2 (all three fixed; one new P2, an unknown-unit duplicate row called a conflict, fixed in 2d81d29 and checked by the coordinator, no third round); Codex could not run pytest, so its review was static plus probes.
- Regression benchmarks (VERIFIED): reasoning 30 cases (25 valid, 5 invalid) at 100% pass; verification 60 cases (30 valid accepted, 30 mutations rejected) at 100% pass; financial baseline suite **1805 passed, 0 failed, 1 skipped** on the `k49-k55` branch (REPORTED by the worker, Python 3.11.9, 2026-11-27; same skip); before that 1743 passed, 0 failed, 1 skipped on the `banks-answer` branch (REPORTED by the workers' runs of `python -m pytest -rs -q`, Python 3.11.9, 2026-11-26/27; the skip is the Windows symlink test in `tests/test_codex_workspace.py`); 1625 passed, 0 failed, 1 skipped on the `banks-ingest` branch (REPORTED by the workers' runs of the same command, Python 3.11.9, 2026-11-22; the skip is again the Windows symlink test in `tests/test_codex_workspace.py`); on the P4.2 branch 1554 passed, 0 failed, 1 skipped (VERIFIED by the workers' runs of `python -m pytest -rs -q`, Python 3.11.9, 2026-11-22; the skip is `tests/test_codex_workspace.py`, symlinks unavailable on Windows); `main` after P4.5 (bf0e184): 1499 passed, 1 skipped (same source). Earlier: 1341 passed, 0 failed, 1 skipped (VERIFIED 2026-11-18, `python -m pytest -rs -q` with Python 3.11.9 in an independent clone at 8191d2f, the code now on `main`, with the facts rebuilt by k-ingest; the skip is the Windows symlink tooling test). Earlier: 1246 passed, 1 skipped (2026-11-15, P4.3 branch before merge); 1093 passed, 1 skipped (2026-11-14, P4.1 branch); 1044 passed, 1 skipped (2026-11-14, `main` after the K49 look-alike step); 985 passed, 0 skipped (2026-11-11). Development-tooling validation on 2026-11-12: **1009 passed, 0 failed, 1 skipped** using Python 3.11.9 and `python -m pytest -rs` in an isolated checkout with copied inputs and development-only questions; the skipped tooling test requires Windows symlink privileges, and both Windows junction tests passed. See `.codex/validation.md`; financial benchmark and coverage measurements were not rerun for this tooling-only change.

- Silver benchmark (`python scripts/evaluate_silver.py`): silver v2 scores 147/148 with layer 3 on and off, `verified_wrong` 0 on both (148/148 before P4.3). The one miss is question 617: the system now refuses it as REJECTED because line 440 of GAS 2015 fails the identity check (the OCR value is wrong), and the scorer counts WRONG_REFUSAL because the label expects another kind of refusal; it is not a wrong answer, and the label was left unchanged pending an owner decision. By owner decision on 2026-11-17 SV1_0663 was given a post-hoc value for P4.5 (`docs/benchmark_corrections.md`; silver v2 stays 147/148 with layer 3 off, `verified_wrong` 0, VERIFIED by the workers' runs of `python scripts/evaluate_silver.py`, 2026-11-21; the miss is still question 617, SV1_0617). By owner decision on 2026-11-14 SV1_0795 was given a post-hoc value (label set after the answer was seen) and SV1_0857 now accepts a no-data refusal (`docs/benchmark_corrections.md`). On 2026-11-26 the owner approved post-hoc values for 11 bank labels (SV1_0040, 0044, 0064, 0152, 0220, 0235, 0242, 0329, 0693, 0694, 0875), which the bank phase-2 answers had turned into counted over-answers; with them silver v2 is 147/148 with `verified_wrong` 0 (REPORTED by the workers' runs of `python scripts/evaluate_silver.py`, 2026-11-26/27; read by an agent, not independent; `docs/benchmark_corrections.md`). The local silver file now has sha256 75c06b6746d171b004085423afc84866dd6e95eb9670d27dd6994dcfe066ef24 (before: 3c6ec0aba3325e87b7f3b930546550ab247763480fa30ad9841b32d766111741); the main checkout's copy must be replaced after the merge. It is a regression check only: 24 labels were reviewed from system output and 17 carry a post-hoc `label_origin` (4 from 2026-11-10, 1 each from 2026-11-14 and 2026-11-17, 11 from 2026-11-26; VERIFIED by counting `label_origin` in the local file, 2026-11-27; `docs/benchmark_corrections.md`). Of the 42 labels frozen before M4 code, 37 are correct, 0 wrong, 5 refused. No person verified these labels. Details and history: `docs/agents_md_archive.md` A, `docs/m4_layers_1_2_report.md`, `docs/m4_layer_3_report.md`.
- Answer coverage, layer 3 off, after bank phase 2 (branch `banks-answer`, 2026-11-26/27): **195 of 766** (25.5%, Wilson 95% 22.5–28.7%; 123 SUCCESS, 72 WARNING, 570 ERROR, 1 REJECTED; VERIFIED by counting `data/manifests/question_coverage.csv` and computing the interval, 2026-11-27; the run is REPORTED by the workers), from 166. 29 questions are newly answered: 23 about one bank, 3 two-bank pairs (780, 783, 753) and 3 through the general wordings (583, 592, 693); no other development question changed status. This is coverage, not accuracy; **Layer 3 on, remeasured 2026-11-27 on `main` cfd64ec: 198 of 766** (25.8%, Wilson 95% 22.9–29.1%; 125 SUCCESS, 73 WARNING, 566 ERROR, 2 REJECTED; `python scripts/run_layer3_coverage.py --silver`, Python 3.11.9, run by the coordinator; all 13 LLM calls came from the cache, 0 Groq requests; prompt hash unchanged). Layer 3 adds 3 answers (608, 759, 777, two-company differences), plans 24 but its plan fails the checks (REJECTED, not run), and refuses 9. Silver v2 with layer 3 on: 147/148, `verified_wrong` 0. Coverage, not accuracy. Probe the same day: the five K49 wordings still listed under K49 never reach layer 3; the base path answers them with net income, VERIFIED. Before it, after P4.5 (merged to `main` 2026-11-21, bf0e184) and P4.2 (branch `p4-2-series`): **166 of 766** (21.7%, Wilson 95% 18.9–24.7%; 109 SUCCESS, 57 WARNING, 599 ERROR, 1 REJECTED), from 141 before P4.5 (VERIFIED by the workers' runs of `python scripts/run_question_coverage.py`, Python 3.11.9, committed in `data/manifests/question_coverage.csv`; the P4.2 branch leaves it at 166). This is coverage, not accuracy. P4.2 answered 0 new development questions, because P4.5 had already answered the simple multi-year shapes; its effect is safety (no answer over a partial series) and labelling. Before 2026-11-27, layer 3 on was last measured on 2026-11-15 (157 of 766); the figures that follow are history. After k-scope, k-verify-ui, k-ingest and k-scope-fix (2026-11-18): **141 of 766** (18.4%, Wilson 95% 15.8–21.3%), from the committed `data/manifests/question_coverage.csv` (99 SUCCESS, 42 WARNING, 624 ERROR, 1 REJECTED; VERIFIED by counting that file, run REPORTED by Codex). k-ingest moved question 6 WARNING → SUCCESS and 34 ERROR → WARNING; k-scope moved 77, 675 and 841 SUCCESS → WARNING (subtotal identities with a missing child row, open owner question in K52). **Layer 3 on has not been remeasured since these changes**; the figure 157 below predates them. History (`python scripts/run_question_coverage.py`; layer 3 from the LLM cache with `scripts/run_layer3_coverage.py --silver`, 0 HTTP requests; 2026-11-14): 140 of 766 (18.3%, Wilson 95% 15.7–21.2%) with layer 3 off, **157 of 766 (20.5%, Wilson 95% 17.8–23.5%) with layer 3 on**, the reference figure (2026-11-15, P4.3). Before P4.3 it was 109 and 126: 32 questions are newly answered, question 277 (profit attributable to parent shareholders, answered with line 60 under K50) is now refused, and question 617 is REJECTED. The earlier drop from 111 and 128 (2026-11-11) was exactly development questions 144 and 696, two wrong base-path answers now refused (K49). This is coverage, not accuracy. The 246 sealed questions in `docs/holdout_v1_seal.md` are excluded from every development report. Sealed questions 3 and 5 were shown to a read-only subagent on 2026-11-19 and are excluded by the owner, so P5 will measure 244 questions (logged in `docs/holdout_v1_seal.md`).
- Program layer: `src/financial/program/` holds a 56-line catalog (55 lines with wordings, plus one internal line used to read "công ty liên kết" as line 252 only when the label says "liên kết"), a template planner, an allowlisted program model, an executor, and a verifier. It runs only after `resolve_query` refuses, and it uses no LLM. Since 2026-11-14 the verifier also checks each looked-up fact against the catalog's line code and label words (`program_fact_item_*`). This uses the same catalog definitions as the fact resolver, so it guards the resolver's code, not the reading of the question; it is not an independent check in the sense of principle 23. A growth with a negative base period now carries a Vietnamese WARNING. Since 2026-11-14 (P4.1) it also answers which of two companies is higher or lower on one item and period (argmax/argmin; a tie names no company; unknown unit refuses; a comparison without a direction word assumes "higher" and shows that assumption). The verifier adds `program_selection_label`, `program_selection_units`, `program_selection_direction` (NOT_RUN when the question has no or both directions) and `program_selection_label_facts`; they re-read the planner's choices and do not prove the answer is what the user meant (principle 23). Any question with a digit left after the periods are removed (a threshold, a multiple) is refused. No development question changed status: coverage stays 109 of 766 with layer 3 off and 126 with it on, silver v2 148/148 on both.
 Since 2026-11-15 (P4.3, owner-approved names) it has 14 more balance-sheet lines (136, 151, 212, 230, 242, 250, 251, 252, 261, 262, 269, 313, 322, 440) and new wordings for lines 51, 40, 411 ("vốn cổ phần" only), 421, 131 and 221; they are not offered to the layer-3 prompt (its hash is unchanged), so layer 3 cannot plan them. Line 440 is the only new line with an independent check: the program verifier compares it with line 270 and with 300 + 400 on the same report (`program_total_resources_*`); a gap beyond rounding fails, a small gap or no reference rows gives a Vietnamese WARNING, never a pass. It catches a misread digit in line 440, not an error shared by a whole table (wrong column, unit or period), and the other 13 new lines have no such check: a misread value there is still answered VERIFIED, like the older lines.
 Since 2026-11-21 (P4.5, merged to `main` with owner approval; reviews: Codex round 1 with 3 findings fixed, Antigravity round 2 verdict merge) the template planner ignores filler words (khoản, khoản mục, số tiền, số liệu, dữ liệu, ở, xin, đối với, ra, cộng lại, tndn, "qua các năm tài chính"); reads "ngàn đồng", "VNĐ" and scale words as money units and "tỉ" as "tỷ"; computes A − B in question order for "hiệu" and "A trừ đi B"; and for growth or difference "từ năm A đến năm B" uses the two endpoints with a shown note. It has three derived items with a shown formula note, not offered to layer 3 (prompt hash unchanged): nợ vay = 320 + 338; lợi nhuận thuần hoạt động tài chính = 21 − 22, where line 22 is read by its size or printed sign according to the line-30 identity of the same table (refused with no number when neither fits, when a needed row is missing, or when a needed row is printed only with a quality flag); tỷ suất lợi nhuận trước thuế = 50 / net revenue. It refuses an ordered difference with a direction word (also stopped at the layer-3 gate, so no LLM call), average growth (before both planners, base path included) and a reversed span. The owner approved the label change SV1_0663 (`docs/benchmark_corrections.md`).
 Since 2026-11-22 (P4.2, branch `p4-2-series`; reviews: Codex round 1 with 3 findings fixed in 24ec977, Codex round 2 no blocking findings, static review plus probes because Codex could not run pytest) it answers one company, one catalog item, over listed years or a span: maximum, minimum (naming the year or period; "đầu năm" and "cuối năm" labels when an opening balance is among the periods), which year, arithmetic mean (the mean of a ratio is the mean of the yearly ratios, a shown assumption) and sum (K48 policy unchanged). A span with an aggregate word means every year inclusive (shown assumption). It refuses first: a missing, conflicting, flagged or unknown-unit year refuses with a Vietnamese reason naming it, a series that reads the same balance date twice is refused, and a tie names no single period. New verifier checks: `program_series_years`, `program_series_kind` (sum words read outside item names), `program_series_units` and `program_series_periods`. The first three re-read the question; `program_series_periods` shares the executor's logic, so it is not independent (principle 23). No new layer-3 operation; the prompt hash is unchanged.
- P5 tools (2026-11-27, branch `p5-tools`, included in the frozen code; reviews: Codex round 1 with 1 P1 and 6 P2 fixed, round 2 with one P1 left (a write through a symbolic link) fixed and checked by the coordinator, no third round): `scripts/compute_holdout_answers.py` re-reads each cited OCR cell and computes the gold answer with Decimal, importing nothing from `src/`; `scripts/evaluate_holdout.py` asks each of the 244 measured questions once per configuration (layer 3 off, on), prints aggregates only and refuses to run (exit 2, nothing written) unless the sealed IDs, labels hash, parquet hash, freeze tag `p5-freeze` and a clean tree check out; a second run needs `--owner-approved-rerun`. Owner decisions 2026-11-27: tag before labelling, Markdown-only commits after it; a which-company or which-year answer is correct only when both the value and the name match; uncertain labels count in the gate and are reported separately; the layer-3-off verdict decides layers 0-2 and the layer-3-on verdict decides layer 3. Through the same scorer silver v2 gives 147/148, `verified_wrong` 0 of 77 answered (identical per case to `scripts/evaluate_silver.py`). Tests: 1986 passed, 0 failed, 3 skipped (all three are symlink tests Windows cannot run; REPORTED by the worker, Python 3.11.9). The initial layer-3-on tooling test used a fake application. The P5.5 measurement used Groq. Details: `docs/tasks/p5-tools.md`, `docs/holdout_v1_labels.md`.
- LLM provider layer (P2, `src/nlp/llm.py`, `src/nlp/env_file.py`): `LLMProvider`, typed errors shown to users as "LLM không khả dụng", `OpenAICompatibleProvider` for Groq, Cerebras and OpenRouter over urllib (settings only from `.env`), a disk cache in `data/processed/llm_cache/`, and a `MockProvider` that refuses to run outside pytest. Tests cannot open a URL through urllib (guard in `tests/conftest.py`). Only the layer-3 planner calls it, and only when `.env` sets `FINRAG_LLM_PLANNER=on`.
- LLM planner (M4 layer 3, `src/financial/program/llm_planner.py`, `grounding.py`): the model returns a plan (operation, catalog items, companies, periods) with the question as a JSON data field; it writes no number other than a year and no user-visible text. The plan is validated strictly, built with the template planner's builder, and compared with an independent reading of the question; a FAIL makes the answer REJECTED and the plan is not run (owner decision B). Off in code and `.env.example`; on for the development set only through the owner's `.env`; the UI labels layer-3 answers "thử nghiệm". Sample sizes, Wilson bounds and run history: `docs/agents_md_archive.md` A and `docs/m4_layer_3_report.md`.

### Important caveats on those numbers
- The benchmarks were written by the project authors from the same parquet and the same label rules the system uses. They are **regression tests, not accuracy estimates**. Do not describe them as accuracy on unseen data.
- The mutation benchmark mutates `FinancialResult` objects *after* reasoning. It tests tamper detection, not wrong-fact selection or OCR/parse errors.
- Integration tests `pytest.skip` when `data/processed/financial_facts.parquet` is absent, and `data/benchmark/**` is gitignored. On a fresh clone many tests skip. Always report skip counts, not only pass counts.

### M0 baseline (summary)
The M0 audit of 2026-10-13 (164 tests, 1,012-question coverage 14.0% answered, parquet and line-code-60 audit) is kept verbatim in `docs/agents_md_archive.md` B and in `docs/baseline.md`. Its 14.0% was coverage, not accuracy.

### Empty placeholders (no implementation yet)
`src/agent/`, `src/pipeline/qa.py`, `src/evaluation/evaluator.py`, `src/financial/concepts.py`, `api/`, `scripts/run_demo.py`, `tests/test_pipeline.py`, `tests/test_retrieval.py`. The app calls an LLM only through the layer-3 planner (`src/financial/program/llm_planner.py`), which is off by default. The rest of the constrained program layer (template planner, allowlisted program model, executor, verifier) lives in `src/financial/program/` and uses no LLM.

---

## 3. Repository map

| Path | Responsibility |
|---|---|
| `src/ingestion/` | Loader, HTML table parser, number parser, fact extractor, validator |
| `src/financial/` | Schemas, metric registry, calculator, reasoning engine, result model, verification; `program/` holds the constrained program layer, including the layer-3 LLM planner (`llm_planner.py`) and its gate and independent checks (`grounding.py`) |
| `src/retrieval/` | Metadata filter, BM25, ranking/`RetrievalResult`, retrieval engine |
| `src/pipeline/` | `prepare_data` pipeline, `query.py` (regex query parser) |
| `src/application/` | `FinRAGApplication` service and typed DTOs |
| `src/nlp/` | LLM provider layer (`llm.py`) and `.env` reader (`env_file.py`); called only by the layer-3 planner |
| `src/agent/`, `src/evaluation/` | Reserved for planner and evaluator (empty today) |
| `ui/` | Streamlit app and design tokens (presentation only; no calculation logic) |
| `scripts/` | Data prep, profiling, benchmark generation, evaluation runners |
| `tests/` | Unit and integration tests |
| `data/` | `external/` (raw), `processed/` (parquet, jsonl), `benchmark/`, `manifests/` (JSON reports) |
| `docs/` | Architecture and portfolio notes |

Layer rules: `ui` may import only `src.application`. `src.application` orchestrates; it contains no financial formulas. `src.financial` never imports from `ui` or `src.application`.

---

## 4. Target architecture and data contracts

```
Question
  → Question understanding / resolution   (typed outcome, may refuse)
  → Evidence resolution                   (retrieval + validation of facts)
  → Computation                           (deterministic metric function, or constrained program)
  → Trace                                 (every step, every operand → evidence)
  → Verification                          (layered; reports what ran and what did not)
  → Answer + citations + trace + status
```

Shared contracts (extend existing models; never create a parallel evidence model):

1. **Evidence** — the existing `RetrievalResult` / `fact_to_evidence()` record: `fact_id`, `ticker`, `fiscal_year`, `report_year`, `is_comparative`, `statement_scope`, `line_code`, `original_label`, `value`, `unit`, `currency`, `page`, `table_id`, `row_id`, `source_path`, `period_label`, `document_id`.
2. **Resolution result** (new, M1) — status `resolved | ambiguous | unsupported | needs_clarification`, plus metric, operation, entity, period, scope, and human-readable reasons.
3. **Trace** (new, M3) — ordered steps; each step has operation, operand references (evidence IDs or earlier step IDs), output value, unit, and any conversion or rounding. Intermediate values inherit provenance from their inputs; never invent a fact ID.
4. **Verification result** — existing `VerificationResult`, extended so each check is `PASS | FAIL | WARNING | NOT_RUN`.
5. **Response** — existing `FinRAGResponse`, extended with resolution outcome, assumptions, and trace.

Provenance chain (must never break): `Answer → FinancialResult/Trace → Input Facts → Fact ID → Row → Table → Page → Source Document`.

Citation granularity today is **page / table / row / column of the OCR text file**, not PDF coordinates. Do not claim more.

Verification status semantics:
- `VERIFIED`: every executed critical check passed, no warnings. It means *the listed checks passed*, not that the answer is guaranteed correct.
- `WARNING`: no critical failure, but methodology or data-quality notes exist (for example closing-balance ROA/ROE).
- `REJECTED`: at least one critical check failed.
- A check that did not run is reported as `NOT_RUN` and never counts as a pass.

---

## 5. Milestones and gates

Work proceeds one milestone at a time. **Do not start the next milestone until the current one meets its exit criteria and the user approves.** (This preserves the original rule: do not automatically proceed to the next step.)

| ID | Goal | Status | Exit criteria & Implementation State |
|---|---|---|---|
| **M0** | Baseline and audit (observe only; no logic changes) | **DONE** (Automated audit) / In Progress (Human gold review) | `docs/baseline.md` with pytest pass / fail / skip counts; coverage report over all 1,012 ViFinQA questions through `app.ask` (question text excluded from CSV per K18); parquet audit completed (338,714 facts, 20,355 rows with `01/01/` opening balance format counted for K4); 30 calibrated candidate review packets generated in `data/benchmark/review_packets/` (`FRG-0001` to `FRG-0030`) per `docs/gold_review_calibration.md`; `.gitignore` exception added (`!data/benchmark/gold/`). Human review and promotion of packets into `gold_v0.jsonl` is ongoing human work (agents must not fabricate gold labels). |
| **M1** | Typed resolution and abstention | **COMPLETED** (commit `3743dae`) | Defined in section 5.1. Implemented in `src/financial/resolution.py`. 35-case fixture `tests/fixtures/resolution_cases.jsonl` verified in `tests/test_resolution.py`. Eliminates catch-all metric misattribution (K1) and classifies reasoning errors cleanly (K15). |
| **M1b** | Parser consolidation | **COMPLETED** (commit `29ab7d6`) | Consolidated canonical ticker/year/scope extractor into `src/pipeline/query.py`, shared between query retrieval and resolution. Verified by `tests/test_parser_consolidation.py` (K8). |
| **M2a** | Data semantics | **COMPLETED** (commit `f08ec07`) | `unit_scale` and `unit_status` stored alongside raw value in `FinancialFact` and `RetrievalResult`; `statement_type` inferred in `src/financial/semantics.py` (disambiguates Line 60); opening period filter `is_opening_period_label()` handles `01/01/YYYY`. Verified by `tests/test_data_semantics.py` (K3, K4, K5, K7, K16). |
| **M2b** | Independent verification | **COMPLETED** | Expected ticker/year/scope come from an independent re-parse of the question (`_verify_independent_query_parse`, K2); typed `CheckStatus` enum (`PASS`, `FAIL`, `WARNING`, `NOT_RUN`); scoped accounting-identity checks (270 = 300 + 400, 270 = 100 + 200); comparative figure reconciliation; fact quality flags. Verified by `tests/test_verification_m2b.py`. |
| **M3** | Shared evidence and trace contracts | **COMPLETED** (commit `30ab93e`, closed 2026-11-02) | Trace model with operand lineage; `FinancialResult` and DTOs extended compatibly; no duplicate evidence schema. Closed after `ask()` began passing supporting facts to the verifier. Verified by `tests/test_trace_m3.py` and `tests/test_e2e_mini_fixture.py`. |
| **M4** | Program layer | **P5 GATE FAILED** (P5.6, 2026-12-15). Both configurations failed. Layers 0–2 did not qualify for release. Layer 3 stays off for release. P6/M5 awaits separate approval. | VERIFIED from aggregate reports (Section 2). Each answered 55/244, with 3/55 verified-wrong (Wilson 95% upper bound 14.9%), 187/242 over-refusals and 52/244 safe answers. Agent-made labels lack human verification. |
| **M5** | Gold benchmark and ablations | Planned | ≥150–200 labelled items split by company; oracle-bindings, oracle-facts, and full-pipeline configurations; metrics in Section 7. |
| **M6** | Unified planner and experiments | Planned | Deterministic-only vs program-based vs combined; error analysis; decision on whether the LLM planner earns its complexity. |

### 5.1 M1 — typed resolution (completed; full specification archived)
Statuses: `resolved`, `ambiguous`, `unsupported`, `needs_clarification`. Precedence: `unsupported` when no candidate reading is registered; `ambiguous` when two or more registered readings remain; otherwise `resolved`. Use `ambiguous` or `needs_clarification` only when a clarification could lead to an answer the system can produce. Never answer a different metric than the one asked; fewer wrong answers must not be bought with over-refusal. Settled decisions, test design, backward-compatibility contract and exit criteria: `docs/agents_md_archive.md` C.

### M4 gates (owner approved 2026-11-02)

Under P5.1 (2026-11-19), any verified-wrong answer fails the gate. The exception for a small sample requires zero such errors and an experimental label in the UI. A layer is enabled only if safe coverage rises, no previously correct question becomes wrong, and the upper Wilson 95% bound of the verified-wrong rate is at most 5%. The bound is measured once on the sealed set. No person verifies labels, so results must say so.

### 5.2 Three evaluation sources (kept separate)

| Source | What it is | What it can show | What it cannot show |
|---|---|---|---|
| **Baseline** | Existing tests and benchmarks run before changing code | Current pass / fail / skip state; regressions | Accuracy on unseen questions; the benchmarks are self-authored |
| **Coverage report** | All 1,012 ViFinQA questions through `app.ask`, no gold answers needed | Distribution of statuses and error categories; what changes between milestones | Whether any answer is correct |
| **Gold benchmark** | Human-labelled questions with independently verified operands and answers, split by company | Accuracy, refusal precision / recall, over-refusal, verified-wrong rate | Behavior on question types not represented in the sample; wide confidence intervals at small sizes |
| **Silver benchmark** | 148 LLM-prefilled labels read from raw OCR, kept locally in `data/processed/gold_drafts/silver_v2.jsonl` (scored by `scripts/evaluate_silver.py`; the older `silver_v1.jsonl` is kept because `scripts/sample_holdout.py` uses its IDs to exclude them from the sealed set), split by company | Regressions and bugs during development | Publishable accuracy; it is not independent of an LLM planner of the same model family |

Running questions through `app.ask` does not prove answers are right unless there is a gold label to compare against. Run time of the coverage script is measured in M0 and reported; do not assume it is cheap or expensive beforehand.

### Deferred (needs explicit approval)
OCR-repo ingestion adapter, raw PDF ingestion, dense/hybrid retrieval, knowledge graph, fine-tuning (SFT/GRPO), analyst agent, narrative generation, insurer and securities schemas. (Bank schemas are approved before P5, owner decision 2026-11-19, and are not deferred; P4.4 note tables come after P5.) The OCR/preprocessing repository is a planned *input source* only; do not copy its code into this repo without a compatibility review.

---

## 6. Core principles

1. Do not fabricate data, benchmark results, citations, or experimental findings.
2. Clearly distinguish measured results from assumptions and heuristics.
3. Preserve source-level financial information.
4. Never overwrite original financial labels.
5. Preserve accounting line codes when available.
6. Preserve provenance from answer -> value -> row -> table -> page -> document.
7. Do not assume accounting line codes are universal across all regulations or years.
8. Keep raw/external datasets outside Git unless explicitly approved.
9. Do not modify unrelated files.
10. Do not introduce frameworks without technical justification.
11. Prefer simple, explicit Python implementations over unnecessary abstraction.
12. Every major component should be testable.
13. Evaluation must be reproducible.
14. Never claim a system is production-grade unless it has actually been tested to that standard.
15. Do not implement future-phase features unless explicitly requested.

Additional principles:

16. **No LLM arithmetic.** Every number in an answer comes from deterministic code and appears in the trace.
17. **No arbitrary code execution.** Never `eval`/`exec` generated code. Programs use an allowlisted DSL only.
18. **No silent fallback.** A failed or unavailable LLM call surfaces as an error. A mock provider is for tests only and must never answer user queries.
19. **Abstain rather than guess.** Unsupported, ambiguous, or under-specified requests get a typed refusal or clarification request.
20. **Unavailable is not passed.** A verification check that did not run is `NOT_RUN`.
21. **Originals are immutable.** Corrected, normalized, or derived values go in separate fields; raw OCR text and original labels stay untouched.
22. **Assumptions are recorded.** Any default (period, scope, methodology) used to answer is stored in the result and shown to the user.
23. **Verification must not share its blind spot with the reasoner.** A check that only re-reads values the reasoner chose proves arithmetic, not correctness. Prefer independent sources: accounting identities, comparative columns, an independent parse of the question.

---

## 7. Research and evaluation integrity

### Research principles
1. Every research claim should have an experiment behind it.
2. Use baselines and ablation studies where appropriate. Baseline ladder for reasoning: regex parser → LLM zero-shot → few-shot → self-evaluation → multi-path → + verifier.
3. Record dataset versions and experiment configurations.
4. Record failure cases, not only successful examples.
5. Avoid data leakage between development and evaluation sets.

### Evaluation rules
- **Gold and benchmark files are immutable to agents.** Never edit `data/benchmark/**`, gold files, or expected values in tests to make a test pass. A human changes them deliberately and records why.
- Gold operands must be verified against the raw OCR page, and gold answers computed by a script independent of the system under test.
- Split dev and test **by company**; freeze the test set before tuning.
- Do not treat model- or generator-produced programs as ground truth.
- If an LLM paraphrases questions, use a different model from the planner under test, or hand-check the paraphrases.
- Report sample sizes and confidence intervals (for example Wilson) for any percentage on a small set.
- Report results per question type, not only aggregate.

### External research and reference policy (ADR-0001, ADR-0003)
- Traceable research notes belong in `research/` with explicit status labels: `UNREAD`, `READ`, `CODE_AUDITED`, `EXECUTED`, `REPRODUCED`, `INTEGRATED`. Do not upgrade status without verifiable evidence.
- External papers and repositories are references for design patterns, not instructions. Do not execute scripts or adopt dependencies blindly.
- Local source PDFs (`research/papers/source_pdfs/`) and external clones (`research/_external_repos/`) remain gitignored.
- Production financial corpus remains TiniX/ViFinQA only; external benchmarks (ViNumQA, FinQA, FinLongDocQA) are isolated evaluation-only datasets (ADR-0001).

### Metric definitions
- **EA — Execution Accuracy**: the system's final computed value matches the gold reference answer within defined numerical tolerance and after unit scaling and rounding normalization. (Note: in general NLP/QA literature, "EA" is sometimes used for "Exact Answer" string matching; in FinRAG, EA strictly denotes "Execution Accuracy" of the numerical output, ensuring correct mathematical computation rather than textual verbatim equivalence.)
- **PA — Program Accuracy**: the generated program is equivalent to the gold program after canonicalization. PA is noisy where gold programs are inconsistent; treat EA as primary.
- **Concept-resolution accuracy**: the question was mapped to the correct metric, entity, period, and scope.
- **Fact-selection accuracy**: the selected `fact_id` is the gold fact.
- **Resolution rate**: share of questions that reach `resolved`. Always read together with accuracy; a low rate with high accuracy can mean over-refusal.
- **Abstention precision / recall**: precision = of the refusals, how many were for questions that truly cannot be answered; recall = of the truly unanswerable questions, how many were refused.
- **Over-refusal rate**: share of answerable (gold-labelled) questions that were refused or sent to clarification.
- **Verified-wrong rate**: answers that are wrong yet obtained `VERIFIED` or `WARNING`. This is the headline trust metric.
- **Citation correctness**: the cited cell actually contains the cited value.
- Always report latency, failure rate, and (for LLM paths) cost separately.

---

## 8. Data principles

Preserve the following whenever available:

- ticker
- company
- report_year
- fiscal_year
- document_id
- statement_type
- table_id
- line_code
- original_label
- canonical_metric
- value
- unit
- currency
- accounting_standard
- accounting_regulation
- source_document
- source_url
- source_page

Fields to add during M0–M2 (do not add before the audit confirms the need): `statement_type` (balance sheet / income / cash flow), `period_type` (annual / quarterly / year-to-date / half-year), `period_end_date`, `unit_scale` (stored alongside the raw value), `report_year` and `is_comparative` persisted rather than regex-derived, fact-level quality flags, and optional `ocr_confidence` / `bbox` for future ingestion adapters.

Current fact columns: `fact_id, document_id, ticker, year, statement_scope, page, table_id, row_id, line_code, original_label, canonical_metric, value, unit, currency, source_path, period_label`. `report_year` and `is_comparative` are currently derived at retrieval time from `document_id`. Added by bank ingestion phase 1 (branch `banks-ingest`; `quality_flag` and the other later columns are not listed above): on facts `schema_family` (`circular_200` or `credit_institution`), `printed_code` (the code as printed, for bank rows that have no `line_code`), `bank_item` (one of 19 item keys, empty for non-bank facts), `sign_convention`, `signed_value` (the raw `value` is never flipped) and `raw_value_str`; on documents `schema_family` and `scope_source`. Bank facts have no `line_code`.

Data policy:
- Raw and processed datasets stay out of Git (`data/external/**`, `data/raw/**`, `data/processed/**`, `*.parquet`).
- Small, human-labelled gold files are the exception. Track them under `data/benchmark/gold/` using `.gitignore` negation rules (`!data/benchmark/gold/` and `!data/benchmark/gold/**`).
- Benchmark generators must be deterministic (fixed seeds) and their outputs reproducible from tracked inputs.
- Secrets live only in `.env` (gitignored). Never commit API keys.

---

## 9. Claims and documentation policy

Do not write, in any file, README, CV text, UI string, or commit message:
- "zero hallucination", "guaranteed", "100% auditable", "audit-grade", "institutional-grade", "production-grade" — unless the claim was actually tested to that standard (principle 14).
- Accuracy figures without the benchmark name, size, and the statement that it is self-authored where applicable.

Acceptable phrasing examples:
- "Calculations are performed by deterministic code, not by an LLM."
- "On our 30-case self-authored regression benchmark all cases pass."
- "VERIFIED means the listed checks passed."

When behavior changes, update README.md, PRODUCT.md, DESIGN.md, and the relevant manifest in the same change, or list exactly which docs are now stale.

---

## 10. Agent workflow rules

Follow this loop for every task: **Understand → Plan → Implement → Diff → Test → Verify → Explain → Document → Commit.**

1. **Scope to one milestone and one concern.** If a task touches more than one, stop and ask.
2. **Read before editing.** Open the files you will change and the tests that cover them. Do not rely on memory of the repository.
3. **Tests first** for behavior changes: write the failing test, show it failing, then implement.
4. **Smallest diff that works.** No wholesale rewrites, renames, or package reshuffles unless the task says so. Do not modify unrelated files.
5. **Never weaken a guard to get green.** Do not loosen verification tolerances, delete checks, skip tests, change expected values, or edit gold/benchmark files.
6. **No hidden network or LLM calls** in tests. Use the mock provider (M4+).
7. **Run the full suite** (`python -m pytest -rs`) before proposing a commit and report pass, fail, and skip counts.
8. **Do not guess.** If a requirement, data field, or file is missing, say so and ask. Never invent benchmark numbers, fact IDs, or file contents.
9. **Report format** at the end of every task:
   - Summary (what changed and why)
   - Files changed
   - Commands run and their results
   - Risks and anything not done
   - Docs that are now stale
   - Check the relevant project plan and current milestone status. Recommend the next actionable step and identify any owner decision or prerequisite it needs.
10. **Commits**: one logical change per commit, imperative subject, milestone prefix (for example `M1: add typed ResolutionResult`).
11. **Claude Code parallel sessions in worktrees** (agent view, `claude --bg`, `claude --worktree`, subagents with `isolation: worktree`). These Claude-specific mechanics and model names apply to Claude Code; Codex follows rule 12 below. The owner's Claude workflow is in `docs/agent_view_guide.md`.
    - A background session starts in the main checkout and moves into its own worktree under `.claude/worktrees/` only when it first edits a file. Move into the worktree before running tests, scripts, or skills: the benchmark and coverage scripts rewrite tracked files in `data/manifests/`, and a run from the main checkout overwrites the owner's copy.
    - The worktree starts from the owner's latest local commit. Changes not committed in the main checkout, including skills still being written, are not in it.
    - Gitignored data (`data/processed/`, `data/benchmark/`, the ViFinQA files) is a copy made when the worktree was created. If you rebuild it, for example with `python scripts/prepare_data.py`, say so in the report: the owner must rebuild it in the main checkout after merging.
    - Commit finished work on the worktree's own branch without asking; that is how the owner receives it. Do not push, open pull requests, or merge. Claude Code keeps worktree sessions out of the main checkout, git included, so merging happens there: by the owner, or by the owner's coordinator session after the owner answers "đồng ý" (procedure and model routing in the `finrag-task` skill, "Delegated mode").
    - Worker subagents are defined in `.claude/agents/`: `finrag-worker` (Sonnet, tasks with no judgement in them), `finrag-worker-opus` (Opus at high effort, the default for code and logic), `finrag-worker-deep` (Opus at max effort, only long multi-step work that must be exactly right: LLM planner, verification independence, fact rebuilds, sealed-holdout work), and `finrag-reviewer` (Opus, read-only review before merge; high by default, max only for the sealed-holdout and P5 work). Cost rules: at most two review rounds per branch (round 2 reviews only the new diff); policy questions go to the owner before a worker starts; one docs commit per branch after the last review round; small clear fixes (about 30 lines, none touching verification, ingestion, units, labels or the holdout) may be done inline by the coordinator without a worker (details in `finrag-task`).

---

### Codex development delegation (rule 12; owner approved 2026-11-12)

This is development tooling, not an autonomous agent inside the FinRAG product. For Codex, this rule and `.agents/skills/finrag-codex-task/SKILL.md` replace Claude-specific dispatch, model and worktree instructions in rule 11 and `.claude/skills/finrag-task/`.

- For an approved development task, proactively delegate scoped implementation and necessary independent review using `.agents/skills/finrag-codex-multi-agent/SKILL.md`. Do small, clear, low-risk work directly; a read-only question does not require delegation. Technical decisions are delegated; policy decisions, milestone gates and sealed-holdout authorization remain with the owner.
- Use GPT models only: Sol for coordination/review, Luna for light work, Terra for ordinary implementation, Astra for difficult work or a concrete escalation. Roles and effort settings live in `.codex/agents/`; runtime availability and permissions still apply. Codex's own subagents are GPT only: do not launch other providers' models as Codex subagents or silently substitute a model. Calls to another client's agent (Claude Code, Antigravity) are governed only by rule 13. This choice does not change the application's LLM provider.
- Limit concurrent subagents to three, including read-only agents, with at most two editing workers on disjoint files in separate registered Git worktrees. Native subagents share a filesystem; assigning a role does not create a worktree. Give each agent an absolute checkout path, explicit file ownership, base commit, interpreter and acceptance criteria. Do not change shared working-directory state; use per-command working directories and absolute edit paths.
- Before a worker edits or runs tests/scripts, prepare and check its checkout with `scripts/codex_workspace.py` as documented in `.codex/README.md`. Worktrees normally live under `.codex/worktrees/`; a verified registered worktree elsewhere is acceptable. Use Python 3.11 explicitly. Copy only the helper's allowlisted local development inputs when needed; never automatically copy secrets, sealed-holdout artifacts or caches. Worker questions must be filtered to the frozen public development IDs in `.codex/development_question_ids.json`; never give the legacy coverage runner an unfiltered corpus without its exclusion metadata. Require `preflight --worker --require-regression-data` before snapshot/coverage commands. Missing data must be reported, not counted as successful integration tests.
- Workers commit completed scoped work on their own branches without asking; they never push, open PRs or merge. The coordinator may integrate worker commits into the task branch, independently inspect the actual diff and run required checks. At most two independent review rounds per task branch; round two checks fixes and the new diff. Never have two agents test or write the same checkout concurrently. Record validation, skipped checks and data copying/rebuilds; update affected docs after the final review.
- Stop for policy/gate decisions, missing permissions or a blocking second review. Reuse the existing worker for technical fixes. Ask the owner once with a concrete reviewed branch before merging into `main`; never merge into `main`, remove an unmerged task branch or advance the next milestone without that approval. Do not silently relax sandbox or approval settings to keep work running.

### Multi-vendor orchestration (rule 13; owner approved 2026-11-17)

Development tooling only; it does not change the application, its LLM provider or any milestone. It sets what is permitted and the limits. It does not claim that any client can already invoke another: what has actually been run is recorded in `docs/agent_handoff.md` Section 8.

- **One coordinator per task.** The Claude Code session to which the owner hands a task is that task's coordinator, and the task file (`docs/tasks/<id>.md`) names it. If the owner instructs Codex or Antigravity directly, that session is standalone: it follows its own client rules (rule 12 for Codex) and may use its own vendor's subagents.
- **Cross-vendor calls.** Within a task the coordinator opened, Claude Code, Codex and Antigravity may call or message each other to hand off scoped work, ask for an independent review, or ask a question. A called agent never starts a new task, widens the scope or changes who owns files. Never call an agent already in the current call chain, and never use a call to command the coordinator; reporting back to the caller (task file or return value) is not a call. With no repeats the chain is at most the three vendors.
- **Accountability stops at the agent you called.** The caller checks that agent's report, its branch diff and test results, not its subagents' transcripts or the work it handed on; the called agent answers for what its own subagents and onward calls produced and says in its report what they did. The caller opens the files, since a report can claim work that is not there. A headless agent whose sandbox blocks `git add` or commit (observed for Codex and Antigravity, `docs/agent_handoff.md` Section 8.7) leaves its changes uncommitted and does not bypass the sandbox; the caller reviews and commits them. Changes in `src/financial/`, `src/ingestion/`, `src/retrieval/`, `src/nlp/`, verification, units, labels or evaluation scripts must still be reviewed by an agent of a different vendor from the author before the owner is asked to merge (principle 23).
- **Rules are read from files.** A brief points to the task file and says to follow `AGENTS.md`; it does not repeat these rules. Each client reads this file through its own mechanism. If a client cannot show it loaded the rules (a canary question in `docs/agent_handoff.md` Section 8), the caller adds a short reminder to the brief until it can. `.claude/settings.json` deny rules bind Claude Code only; a called agent without an equivalent technical guard is still bound by these rules, and a violation found at review blocks the merge.
- **Concurrency.** At most three top-level agents at once, one per vendor, each in its own worktree and branch with disjoint files recorded in `docs/tasks/OWNERSHIP.md`. Subagent limits inside a vendor are that client's own configuration (for Codex, rule 12).
- **Owner gates are unchanged.** Merging into `main`, anything touching the sealed holdout or the M4 gate (P5), editing labels, benchmarks or gold files, financial-policy decisions, and advancing a milestone stay with the owner; no agent may waive them for another. Nobody pushes or opens a PR.
- **No API gateway for orchestration.** Agents are driven through each client's own CLI or app. Do not route development agents through OpenRouter or a similar gateway, and do not mix their keys with the application's `.env` provider keys.

## 11. Coding conventions

- Python 3.11 (project declares >=3.10). Type hints on public functions. Pydantic models for contracts; keep result and DTO models frozen.
- Deterministic by default: fixed seeds, no wall-clock-dependent logic in calculations.
- Use `REPO_ROOT`-relative paths in scripts; no hard-coded absolute paths.
- User-facing strings (UI, error messages shown to users) are Vietnamese. Code, comments, identifiers, and docs are English.
- Error handling: raise typed exceptions inside `src/financial`; convert them to typed responses at the application layer. Do not swallow exceptions.
- One canonical parser for question understanding. Do not duplicate ticker, year, or scope extraction in new places (consolidated during M1b into `src/pipeline/query.py`, do not add duplicate copies).
- Prefer explicit allowlists over keyword catch-alls when mapping text to metrics.
- Add a dependency only with a written justification, and put it in `pyproject.toml` and `requirements.txt`.

---

## 12. Commands

```bash
python -m pytest -rs                          # full suite, show skip reasons
python scripts/prepare_data.py                # rebuild processed facts from ViFinQA
python scripts/build_index.py                 # BM25 index smoke build
python scripts/check_retrieval_quality.py     # retrieval quality manifest
python scripts/evaluate_reasoning.py          # 30-case reasoning regression benchmark
python scripts/evaluate_verification.py       # 60-case verification regression benchmark
python scripts/check_llm_key.py               # check the LLM keys in .env (one request per key)
python scripts/check_llm_key.py --smoke       # one real chat call, then the same call from the cache
python scripts/compute_holdout_answers.py     # P5: compute/check holdout label answers (imports nothing from src/; counts only)
python scripts/evaluate_holdout.py --dev-silver  # P5 scorer on silver v2; without --dev-silver it runs the sealed set once (owner only, after p5-freeze)
python -m streamlit run ui/app.py --server.port=8501
```

---

## 13. Known issues and items to verify

Closed items (status FIXED or RESOLVED, each with the test that proved it) are archived verbatim in `docs/agents_md_archive.md` D: K1, K2, K3, K4, K5, K7, K8, K9, K11, K13, K15, K16, K18, K19, K20, K21, K22, K23, K24, K25, K26, K40, K43, K44, K45, K46, K47, K48, K42. The rows below are the items still open, partly confirmed or kept as documented limitations. Status values: CONFIRMED, PARTLY, NOT OBSERVED, SUSPECTED, ASSIGNED → M#. Fix only within the milestone shown. Counts were measured before the K26 fix; "Unit audit Ux" refers to `.claude/skills/finrag-units/scripts/audit_units.py`; "answer-exposed" means a catalog line could select the fact.

| # | Issue | Status | Where | Milestone |
|---|---|---|---|---|
| K6 | Only `year` as temporal key; quarterly or year-to-date reports could be mixed with annual | PARTLY (2026-11-22, `banks-ingest`, REPORTED): the `circular_200` corpus has annual reports only; among the bank reports one interim report is now observed (HDB 2023 `_1`, 447 facts) and flagged `interim_report`, so it never answers. Keep for future ingestion | schema, extractor | M0 audit |
| K10 | `parse_vietnamese_number` single-dot rule with three trailing digits reads `0.123` as 123 | CONFIRMED, correct for Vietnamese tables; would be wrong for an English decimal | `src/ingestion/table_parser.py` | M0 audit |
| K12 | Integration tests skip without the parquet; benchmark files are gitignored | CONFIRMED, by design: on a clean clone 506 of 571 tests run and 65 skip, each with a stated reason (CI simulation with a fresh venv, 2026-11-08). `.github/workflows/ci.yml` runs this configuration on every push Worker report 2026-11-27: on a clean clone at f4eb428, 3 tests in `tests/test_resolution.py` fail because company names map to tickers only with ViFinQA data, so CI is likely red (not re-run) | `tests/`, `.gitignore` | M0 (exception added for `gold/`) |
| K14 | Documentation drift: README, `docs/CV_PROJECT.md`, and PRODUCT.md previously contained claims that conflict with Section 9; test-count and benchmark statements are unverified | PARTLY (the 100-ticker fact claim was wrong, now fixed) | docs | M0 |
| K17 | `circular_200` facts exist for 78 of 100 tickers; the 22 banks and financial institutions (21 commercial banks and EVF) had no facts, which likely accounts for some of the `USER_INPUT_ERROR` / `DATA_NOT_FOUND` outcomes in the coverage run (for example bank-only terms such as deposit interest or loan balances; confirm from the CSV) | PARTLY (2026-11-27, branch `banks-answer`, REPORTED by the workers): the 22 tickers have 65,333 `credit_institution` facts (phase 1) and ten items are answered from them after the bank's own identities pass (phase 2, `src/financial/program/bank.py`; coverage 166 to 195 of 766 with layer 3 off). Not on `main` until the owner merges. Still refused: notes, off-balance-sheet items, items outside the ten, three or more banks, condition questions, cash flow; EIB 2020 and SHB 2020 separate figures are REJECTED by the identities. Policy in `docs/development_plan.md`. Insurance and securities schemas stay out of scope | `src/ingestion/credit_institution.py`, `src/financial/program/bank.py` | Bank phase 2 built, awaiting merge (owner decision 2026-11-19) |
| K27 | OCR glued several cells into one string, which `parse_vietnamese_number` read as one number (up to 9.6e35 VND, AAA 2020 consolidated p8 line 110) | PARTLY (2026-11-18, `codex/k-ingest`): all 49 U3 facts and one more (HSG 2017 consolidated p9 line 70) keep their IDs and are flagged `glued_numeric_cell`, so they never answer; none is split into values, because no split had independent confirmation (`tests/test_ingestion_ocr_quality.py::test_glued_aaa_cash_amounts_keep_their_ids_and_are_flagged`; unit audit U3 49 → 0 unflagged, REPORTED). A misread with valid digit groups (line 440 below) is not flagged; it is caught only by the line-440 identity (K52c). No cross-vendor review of this branch is recorded. Before: CONFIRMED (unit audit U3: 49 facts, 5 answer-exposed) Related (P4.3 scan, 2026-11-15): 8 of 1,426 line-440 questions are REJECTED because the OCR misread line 440 (GEX 2016, GAS 2015 and 2017, OGC 2020 separate, FPT 2017 separate, DXG 2018, HBC 2023 consolidated and separate) and 10 more differ slightly (for example GAS 2018, 10 million off); the same kind of misread in parent lines 250, 230 and 261/262/269 is estimated at 28 of 1,512, 14 of 782 and 41 of 1,554 parent-versus-children mismatches (indicator only, causes not separated) | `src/ingestion/table_parser.py` | Unassigned |
| K28 | The same line and year differ by exactly 10^3 or 10^6 between two reports. Causes seen: a unit read differently in one report, and restatement tables whose adjustment column was extracted as a current-year fact (ACV 2019 consolidated p62; VIC 2019 consolidated p85, where "Trình bày lại" is not caught by the restatement flag) | PARTLY (2026-11-18, `codex/k-ingest`, tests in `tests/test_ingestion_ocr_quality.py`): 945 facts in 33 restatement/adjustment tables flagged `restatement_column` (ACV, VIC, HBC layouts), 2 cells with an OCR separator flagged `ambiguous_numeric_cell` (DNH 2022, GEE 2023), 6 row-shifted cells flagged `displaced_numeric_cell` (NLG, DXG). Unit audit U4 45 → 40 pairs (REPORTED); of the 40, 37 are one code used for two different items (not a scale error), 1 SAM pair mixes an opening and a closing date, and 2 (FTS line 013, MBS 2016 line 023, off-balance-sheet) wait for an owner decision on which source wins. `src/application/service.py::_same_period_facts` can still pass a flagged fact into supporting facts for reconciliation and identities (not changed). No cross-vendor review recorded. Before: CONFIRMED (unit audit U4: 48 pairs, 20 answer-exposed) Related: for HBC 2023 the fact selector can take a line-440 row from a note table instead of the balance sheet (blocked for 440 by the P4.3 identity check) | `src/ingestion/fact_extractor.py` | Unassigned |
| K29 | The UI's substituted growth formula takes `evidence[0]` as the current year, but reasoning returns [previous, current], so it shows "(₫52.62T [2023] − ₫62.85T [2024]) ÷ ₫62.85T" next to a correct +19.44% (FPT revenue growth 2024) | FIXED (2026-11-18, `codex/k-verify-ui`): periods are ordered by `fiscal_year` and a negative base uses its absolute value, as the calculator does (`tests/test_verify_ui_display.py::test_growth_formula_uses_fiscal_periods_for_operands_and_divisor`). Branch `codex/ui-redesign` removes this formula and `ui.theme` | `ui/theme.py` `_build_substituted_formula` | Done |
| K30 | A difference of two ratios is shown with "%" ("Chênh lệch ROE" FPT 2024 vs 2023 = "0.37%"); it is a change in percentage points (điểm phần trăm) | CONFIRMED | program executor, answer formatting | Unassigned |
| K31 | Formatting: English separators and abbreviations ("997,000 VND", "₫8.94T") that Vietnamese readers can misread; trace steps carry the normalized value next to the source scale (value 8,939,117,000,000 with `unit_scale` 1e6), so a reader can apply the scale twice | PARTLY (2026-11-18, `codex/k-verify-ui`): the UI calls `FinRAGResponse.for_display()`, which shows Vietnamese notation ("62.848,79 tỷ đồng", "15,00%", "+19,44%"; VERIFIED by probe for FPT 2024) and labels a converted trace value "(đã quy đổi)"; `ask()` strings for the API are unchanged (`tests/test_verify_ui_display.py::test_render_scaled_currency_preserves_amount_and_labels_applied_scale`). Left (reviewer probes): a reasoning trace step still carries the source unit next to a converted value ("Tăng trưởng doanh thu VIC năm 2019": "triệu VND" beside 8,141,613,578,896) and the note is not shown there; EPS shows "4.944 đồng" without "/cổ phiếu" (executor returns `VND`); 999,999,999.9 shows "1.000,00 triệu đồng"; "-0"; growth raw value labelled "(tỷ số)". Branch `codex/ui-redesign` does not call `for_display()`, so merging it would drop this fix | `src/application/models.py`, `src/application/service.py`, trace DTOs, `ui/` | M4 |
| K32 | A unit asked for in the question is not applied: "Doanh thu thuần của VRE năm 2024 là bao nhiêu tỷ đồng?" is shown as "₫8.94T"; the program planner strips such units with `UNIT_REGEX` | CONFIRMED | `src/financial/program/planner.py`, answer formatting | Unassigned |
| K33 | `infer_statement_type` types cash-flow rows with codes 20, 30, 40, 50 and 70 as income statement, because both statements use these codes | FIXED (2026-11-18, `codex/k-ingest`): a row is typed from the table heading or form code on the OCR page, or from at least two distinguishing cash-flow rows when there is no heading; labels that only an income statement has (gross profit, EPS) keep their type when the context conflicts (`tests/test_ingestion_ocr_quality.py::test_aaa_cash_flow_overlapping_codes_follow_their_statement`, `test_hag_income_layout_overrules_the_conflicting_cash_flow_heading`). 37,854 facts moved income statement → cash flow, 42,602 untyped → cash flow, 4 balance sheet → cash flow (REPORTED). Development question 6 (VSC) moved WARNING → SUCCESS because comparative reconciliation now compares cash-flow line 20 with cash-flow line 20, not with gross profit. No cross-vendor review recorded | `src/financial/semantics.py`, `src/ingestion/fact_extractor.py` | Done |
| K34 | Verification check `input_unit_scales_normalized` is emitted as PASS whenever input scales differ, without an independent comparison (principle 23) | FIXED (2026-11-18, `codex/k-verify-ui`): the check is PASS only when another report (different `report_year`, `document_id` and `source_path`; same ticker, fiscal year, scope, statement type, line code and label; declared units; no quality flag; not an opening-balance label) gives exactly the normalized value used in the trace; otherwise NOT_RUN, which never counts as a pass (`tests/test_verification_m2b.py::test_mixed_scale_normalization_requires_independent_corroboration`). Exact equality means it is almost never PASS on real data (VIC 2018: 121,894,400,421,104 vs 121,894,401,000,000 from a report in millions → NOT_RUN); a rounding tolerance is the K35 owner decision | `src/financial/verification.py` | Done |
| K35 | Comparative reconciliation allows 1.0 VND, but a figure stated in millions in one report and in thousands in another differs by rounding | SUSPECTED (code reading) | `src/financial/verification.py` `_verify_comparative_consistency` | Unassigned |
| K36 | `parse_unit_scale` reads "Công ty" as tỷ VND and "ngân hàng" as nghìn VND (word-level regex) | CONFIRMED for the function; NOT OBSERVED in the corpus (no fact carries "tỷ VND") | `src/financial/semantics.py` | Unassigned |
| K37 | `parse_vietnamese_number` reads "414,721" as 414721; in Vietnamese notation the comma is the decimal mark, so this is right only when the cell uses English grouping | SUSPECTED; needs an owner policy decision, like K10 | `src/ingestion/table_parser.py` | Unassigned |
| K38 | Share counts (for example off-balance-sheet lines of SSI and FTS) are stored with a VND unit | CONFIRMED (unit audit U6: 175 facts, none answer-exposed) | `src/ingestion/fact_extractor.py` | Unassigned |
| K39 | `scripts/evaluate_silver.py` `UNIT_SCALES` has no per-share unit, so a silver label in đồng per share would raise `KeyError` | SUSPECTED (code reading) | `scripts/evaluate_silver.py` | Unassigned; changing the scorer needs owner approval |
| K41 | When a header merges "Mã số" and "Thuyết minh" into one cell, a small amount such as EPS is replaced by its note number: FPT 2018 consolidated p10 line 70 reads 33 (note 33) instead of 3,903. The note shift needs a 7-digit neighbour, which EPS never has | CONFIRMED (one case; answered with WARNING by comparative reconciliation) | `src/ingestion/fact_extractor.py` `_note_cell_offset` | Unassigned |
| K51 | P4.1 review leftovers: (a) with layer 3 on, "công ty nào … cao hơn … và cao hơn bao nhiêu" can be planned as argmax and answer only the company, because `OPERATION_CUES` does not forbid the difference cue for argmax/argmin; (b) `program_selection_direction` is NOT_RUN without a warning when a question names both directions ("cao nhất và thấp nhất"), so the answer can be VERIFIED with only one of them; (c) `program_selection_label_facts` accepts year+1 for any year label; (d) "có lớn hơn 50.000 tỷ không?" is answered with the number, not yes/no | FIXED on branch `codex/k-scope` (merged 2026-11-18, tests in `tests/test_program_compare.py`, `tests/test_llm_planner.py`, `tests/test_resolution.py`): (a) layer-3 argmax/argmin plans fail grounding when the question also asks for the gap (`explicit_diff`, `comparison_amount`) and are not run; (b) the template planner refuses a question naming both directions and the verifier FAILs a one-direction program; (c) year+1 is accepted only for an explicit opening balance; (d) threshold and yes/no comparisons are refused before both planners (36 development questions, all already refused). Layer 3 on not yet measured | `src/financial/program/grounding.py`, `verifier.py`, `planner.py`, `src/financial/resolution.py` | M4 |
| K52 | P4.3 leftovers: (a) a refusal for the "công ty liên kết" wording on a company whose line 252 says only "liên doanh" shows an English internal message ("No candidate fact satisfied validation rules … 'investments_in_associates_labelled'") instead of a Vietnamese reason; (b) the REJECTED text of the line-440 check prints "300 + 400 + 429 = …" even for Circular 200 reports where 429 is part of 400; (c) when 270 and 300 + 400 agree with each other but differ from line 440 by under 1e-4 (GAS 2018, 10 million), the wrong figure is shown with a WARNING, not rejected (owner policy question); (d) no accounting identity exists for the 13 other new lines (136, 151, 212, 230, 242, 250, 251, 252, 261, 262, 269, 313, 322), so a misread value is still VERIFIED; (e) "số thuế phải nộp … trong năm 2024" is read as the closing balance of line 313 although it may mean the amount arising in the year; (f) balances of the new lines are added over several years when a separate sum word is used (K48 policy now reaching them) | PARTLY (`codex/k-scope` and `codex/k-scope-fix`, merged 2026-11-18): (a) Vietnamese reason; (b) the formula actually used is printed; (c) owner decision 2026-11-18, REJECTED when 270 and 300 + 400 agree and 440 differs by more than the rounding unit (GAS 2018); (d) parent-equals-sum-of-children identities for 130, 150, 210, 230, 240, 250, 260 and 310 on tables identified as Circular 200 (260 adds 269 only on the consolidated form B01-DN/HN); a missing child row gives a Vietnamese WARNING, never a pass, and a table not identified as Circular 200 gives NOT_RUN (INFO). Open owner question: companies often omit zero rows, so a correct answer whose printed rows add up exactly still gets a WARNING (development questions 77, 675, 841). Line 269 on a separate report gets NOT_RUN at INFO with a message that names the wrong reason. The identities catch a misread parent or child, not an error shared by the whole table; (e) "… trong năm" flow wording for line 313 is refused; (f) owner decision 2026-11-18: keep the K48 policy | `src/financial/program/catalog.py`, `planner.py`, `verifier.py`, `src/application/service.py` | M4 |
| K49 | Bare "lợi nhuận" also fires inside the name of another item: development question 144 ("Dự thu cổ tức, lợi nhuận được chia" of BVH, separate, end of 2025, a receivable) is answered with BVH's net income ₫1.29T, VERIFIED. K1 class | PARTLY (2026-11-14): the base path refuses when the question names a non-base catalog item or a name in `LOOKALIKE_ITEM_NAMES` (`tests/test_resolution.py::TestLookalikeItemNamesRefuse`); questions 144 and 696 are now refused and "doanh thu chưa thực hiện ngắn hạn" is answered from line 318 by layer 1. Since 2026-11-18 (`codex/k-scope-fix`) "lợi nhuận (từ|trong) công ty (liên doanh|liên kết)" and "lợi nhuận (đã )?(trả|chia|phân phối) cho (chủ sở hữu|cổ đông)" are refused (`tests/test_resolution.py::TestApplicationResolutionIntegration::test_app_refuses_profit_lookalikes`). Since 2026-11-27 (branch `k49-k55`, `PROFIT_LOOKALIKES`) profit paid, distributed or shared to shareholders or owners, profit for dividends, and profit of, from or in subsidiaries, joint ventures or associates are refused before both planners, so they reach neither the template planner nor layer 3 (`tests/test_k49_profit_lookalikes.py`; the five 2026-11-18 probes "lợi nhuận chia cho các cổ đông", "lợi nhuận của công ty liên kết", "chia lợi nhuận cho cổ đông", "lợi nhuận từ công ty con", "lợi nhuận trả cổ tức" are refused, 0 LLM calls; the parent's share of profit, line 421 and lines 251/252 are unchanged). A word list cannot cover every phrasing; "doanh thu theo bộ phận" stays K50. Some base wordings with a parenthetical (for example "vốn chủ sở hữu (bao gồm lợi ích cổ đông không kiểm soát)") are now refused; owner policy is refuse-first | `src/financial/resolution.py` | M4 |
| K50 | Base-path answers for a narrower or different quantity: segment revenue (development questions 273, 644) answered with company net revenue; profit attributable to parent shareholders (227, 277) answered with line 60; "vốn chủ sở hữu bình quân" and "tổng tài sản bình quân" answered with the closing balance. Silver v2 accepts 644 as net revenue, so a fix needs a human label decision recorded in `docs/benchmark_corrections.md` | CONFIRMED (worker and reviewer probes, 2026-11-14) Question 277 (profit attributable to ordinary shareholders before the bonus and welfare fund) was answered with line 60 and has been refused since P4.3, because the question now names the bonus and welfare fund (K49 mechanism) | `src/financial/resolution.py` | Owner decision 2026-11-14: separate later step |
| K53 | Forecast and advice wording is ignored when a base metric is present, so an out-of-scope question gets a VERIFIED or WARNING number of the reported figure. Reproduced with `FinRAGApplication()` (layer 3 off): "Dự báo doanh thu FPT năm 2025" → ₫70.11T VERIFIED; "Dự đoán lợi nhuận sau thuế FPT năm 2025" → ₫11.23T VERIFIED; "FPT năm 2025 sẽ có doanh thu thuần bao nhiêu?" → ₫70.11T VERIFIED; "Nên mua cổ phiếu FPT dựa vào ROE năm 2024 không?" → ROE 26.39% WARNING. A forecast or recommendation question must be refused (Section 1, PRODUCT.md Section 5). `grep` finds no handling of "dự báo" or "dự đoán" in `src/financial/resolution.py` or `src/pipeline/query.py`. K1 and K49 class | PARTLY (2026-11-18, `codex/k-scope` and `codex/k-scope-fix`): `OUT_OF_SCOPE_REQUESTS` refuses forecast (dự báo, dự đoán, dự phóng, dự kiến, ước tính/ước lượng except "ước tính kế toán", triển vọng, sẽ), advice (nên mua/bán/giữ/đầu tư/rót vốn, có nên, đáng mua/đầu tư, cổ phiếu tốt, khuyến nghị), valuation, and plan targets ("<item> kế hoạch", "kế hoạch/mục tiêu <item>", "chỉ tiêu kế hoạch") before both planners (`tests/test_llm_planner.py`); development questions 424 and 428 match, both already refused. A word list cannot cover every phrasing. Still answered (reviewer probes, 2026-11-18): "Kỳ vọng doanh thu…", "Doanh thu dự trù…", "Doanh thu mục tiêu…", "FPT có đáng để mua không…", "Đầu tư vào FPT có tốt không…", "Mua cổ phiếu FPT có lời không…", "FPT có tiềm năng tăng trưởng doanh thu năm 2025 không?". Over-refusal seen: "FPT có nên ghi nhận doanh thu thuần năm 2024…" (refuse-first, no development question affected) | `src/financial/resolution.py` | M4 |

| K54 | A file labelled as a separate report holds a consolidated page: facts on HNG 2019 p7, HUT 2024 p9 and MSN 2015 p7 carry `statement_scope` separate but the page prints form B01-DN/HN, so "Lợi thế thương mại của HNG riêng cuối năm 2019" is answered ₫372.39B from the consolidated table. 7 non-zero line-269 facts sit on "separate" reports. The K52d identity check catches the form mismatch (NOT_RUN, no false REJECTED) but the answer is still given | CONFIRMED (reviewer probe, 2026-11-18) | `src/ingestion/fact_extractor.py` (scope from file name), `src/financial/program/verifier.py` | Unassigned |
| K55 | `scripts/run_question_coverage.py` failed open when the sealed-ID file was missing: `scripts/sample_holdout.py::load_ids` returned an empty set, so the coverage runner silently ran all 1,012 questions, sealed ones included. This happened in the `banks-answer` worktree on 2026-11-26 (`docs/holdout_v1_seal.md`, exposure log) | FIXED (2026-11-27, branch `k49-k55`): `load_ids` raises `SealedIdsMissing`; `sealed_ids_for` allows a run without the file only when every question is a frozen development ID (sha256-checked `.codex/development_question_ids.json`); `run_question_coverage.py`, `run_layer3_coverage.py` and `.claude/skills/finrag-diagnose/scripts/trace_question.py` exit before writing anything; `sample_holdout.py main()` uses `holdout_exists()` (`tests/test_k55_sealed_ids_fail_closed.py`). Codex review: no blocking findings. Not covered: `scripts/profile_vifinqa.py` prints the text of the first five questions, which include sealed IDs 3 and 5 (already excluded) | `scripts/sample_holdout.py`, `scripts/run_question_coverage.py`, `scripts/run_layer3_coverage.py` | Done |

## 14. Definition of done (per change)

A change is done only when all of the following hold:
- Behavior is covered by a test that fails without the change.
- Full suite passes; skip count reported and explained.
- No benchmark, gold file, or expected value was edited to achieve this.
- Layer rules in Section 3 are respected.
- Affected docs are updated or listed as stale.
- The report format in Section 10 was delivered.

---

## 15. Maintaining this file

Update Section 2 (state) and Section 5 (milestone status) at the end of every milestone. Move items out of Section 13 only when a test proves them fixed or disproved. Keep the original principles 1–15 and the original data-principles list intact; add, do not delete.
