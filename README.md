# FinRAG — Trustworthy Financial QA over Vietnamese Corporate Reports

[![CI](https://github.com/Vennyx14/finrag-vietnamese-financial-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/Vennyx14/finrag-vietnamese-financial-ai/actions/workflows/ci.yml)

> A research prototype that answers questions about figures and standard ratios in Vietnamese listed-company financial statements. Every number in an answer is computed by deterministic code and traced to a table cell in the source report, and each answer lists the verification checks that passed, failed or did not run. The system is designed to refuse, rather than guess, when evidence is missing or the question is outside scope; known gaps in that behavior are listed in [Section 12](#12-known-limitations).

**Status:** research and engineering prototype, built toward a possible 2027 graduation thesis. It is not an audit tool, an investment advisor, or a market-data terminal.
**Language:** questions and user-facing text are Vietnamese; code and documentation are English.
**Corpus:** ViFinQA / TiniX annual financial statements (OCR text), 2015–2025. The data is not in this repository.

---

## Contents

1. [Why this project exists](#1-why-this-project-exists)
2. [What it does and what it refuses](#2-what-it-does-and-what-it-refuses)
3. [How it works](#3-how-it-works)
4. [Verification and trust semantics](#4-verification-and-trust-semantics)
5. [Data](#5-data)
6. [Evaluation: what is measured and what is not](#6-evaluation-what-is-measured-and-what-is-not)
7. [Examples](#7-examples)
8. [Getting started](#8-getting-started)
9. [Repository layout](#9-repository-layout)
10. [Documentation map](#10-documentation-map)
11. [Roadmap and future work](#11-roadmap-and-future-work)
12. [Known limitations](#12-known-limitations)
13. [Development workflow](#13-development-workflow)
14. [License and data terms](#14-license-and-data-terms)

---

## 1. Why this project exists

General-purpose LLMs are unreliable with financial figures. They pick the wrong period, confuse similar line items, make arithmetic mistakes, and give no way to trace a number back to a statement. In finance a single wrong digit or a misread sign changes the picture of a company, so an answer without provenance cannot be used.

Vietnamese reports add specific difficulties:

- **Table complexity.** Statements are nested tables, often split across pages, and the corpus is OCR text, so digits and labels can be corrupted.
- **Accounting semantics.** The same line code can mean different things (for example, code 60 is net profit in the income statement and a different item in the cash-flow statement), consolidated and separate statements both exist, and a report contains comparative columns for earlier periods.
- **Units.** Tables are stated in đồng, nghìn, triệu or tỷ; per-share amounts and ratios must not be scaled like money.
- **Traceability.** A reader must be able to find which row, table and page produced a number.

FinRAG treats these as engineering and evaluation problems: separate understanding the question from computing the answer, keep provenance on every value, verify results with checks that do not share the reasoner's blind spots, and measure honestly.

## 2. What it does and what it refuses

FinRAG is **one product with one question-answering pipeline**. Finding the right evidence and deriving a number from it are capabilities of the same pipeline, not separate products.

### Answers

- Single facts: for example net revenue, total assets, gross profit, inventories, basic EPS (a catalog of 55 statement lines).
- Standard ratios: net margin, ROA, ROE (closing-balance basis, always with a methodology warning).
- Period-over-period growth and percentage change; differences, sums, averages, maximum and minimum over a few named companies or years.
- Which of two companies is higher or lower on one item and period.
- Consolidated statements by default; separate statements when the question says so ("riêng").

### Every answer carries

1. the result, in a readable form and as the exact raw value;
2. the formula or program trace, with each step linked to its inputs;
3. the evidence for each input: ticker, fiscal year, report year, comparative flag, statement scope, line code, original label, page, table, row and source file;
4. a verification status with the list of checks that ran and those that did not;
5. any assumption the system applied (for example "EPS is read as basic EPS").

### Refuses (by design)

Unsupported, ambiguous or under-specified questions are designed to get a typed refusal with guidance, not a plausible number (known gaps: K49, K50 and K53, see [Section 12](#12-known-limitations)):

- items outside the catalog, most note-level items, quarterly or year-to-date figures;
- bank, insurance and securities-specific statement items. The 22 banks and other financial institutions whose statements do not use the Circular 200/133 layout are read by a separate ingestion (phase 1, 65,333 bank facts from the face balance sheet and income statement) and, since bank phase 2 (built on branch `banks-answer`, 2026-11-26/27, awaiting review and the owner's merge), answer ten items from the balance sheet and income statement after the bank's own accounting identities pass (total assets, total liabilities, gross customer loans, loan loss provision balance, deposits at other credit institutions, fixed assets, intangible fixed assets, total profit before tax, profit after tax, credit provision expense). Notes, off-balance-sheet items, other items, three or more banks and cash flow are still refused. Insurance and securities schemas stay out of scope. Securities and insurance companies that do have facts (for example SSI, MBS, FTS, BVH) can still get base-metric answers, but the catalog lines and the LLM planner are never used for them;
- filters, rankings of three or more companies, and other multi-step questions beyond the supported shapes;
- investment recommendations, forecasts, opinions and open-ended analysis (analysis and recommendations are a future research direction, [Section 11](#11-roadmap-and-future-work); the current product refuses them). *Known defect: when such wording is combined with a supported metric, the base path can still return the reported figure instead of refusing (see [K53 in AGENTS.md](AGENTS.md)). This is an open bug, not intended behavior.*

Details of supported and refused forms: [PRODUCT.md](PRODUCT.md).

## 3. How it works

```mermaid
graph TD
    Q[Vietnamese question] --> R[Resolution: ticker, year, scope, metric]
    R -->|resolved to a base metric| E[Evidence resolution: metadata filter + BM25]
    R -->|not a base metric| T[Program layer 1-2: catalog + template planner]
    T -->|program built| P[Allowlisted program]
    T -->|no program| L[Program layer 3: LLM planner - experimental, off by default]
    L -->|plan passes independent checks| P
    L -->|plan fails a check| X[REJECTED - not run, no number shown]
    L -->|off, unavailable or refuses| N[Typed refusal with guidance]
    P --> E
    E --> C[Deterministic computation + step trace]
    C --> V[Independent verification]
    V --> A[Answer + evidence + trace + status]
```

**Layers, in the fixed order they run:**

| Layer | What it does | Uses an LLM? |
|---|---|---|
| Resolution (`src/financial/resolution.py`, `src/pipeline/query.py`) | One canonical parser extracts ticker, years and scope; the metric is chosen from an explicit allowlist. Result is `resolved`, `ambiguous`, `unsupported` or `needs_clarification`. | No |
| Metric engine (`src/financial/reasoning.py`, `metrics.py`) | Eight base metrics: net revenue, net income, total assets, equity, net margin, ROA, ROE, revenue growth. | No |
| Program layers 1–2 (`src/financial/program/`) | Runs only when resolution refuses. A catalog of 55 statement lines and a template planner build a small program in an allowlisted model (lookup, ratio, difference, percentage change, sum, average, max, min, argmax, argmin), also over one company's listed years or a span (maximum, minimum, which year, mean, sum). A span with an aggregate word means every year inclusive, shown as an assumption; any missing, conflicting, flagged or unknown-unit year refuses with a reason naming it. Three derived items carry a shown formula note (borrowings = lines 320 + 338, net financial operating profit = 21 − 22, profit before tax over net revenue). The planner answers only when every word of the question is explained by a company, period, catalog line, operation or allowed filler word. | No |
| Program layer 3 (`llm_planner.py`, `grounding.py`) | Runs only when layers 0–2 refuse **and** `.env` sets `FINRAG_LLM_PLANNER=on`. A model chooses which catalog line, company, period and operation; it writes no number except a year and no user-visible text. The plan is validated strictly and compared with an independent reading of the question; a failed check means the plan is not run. Answers carry the label "thử nghiệm" (experimental). | Yes, optional |
| Executor and verifier | Code reads the facts, computes every number, records each step in the trace, and verifies the result. | No |

**Design rules that shape the code** (full list in [AGENTS.md](AGENTS.md) Section 6):

- No LLM arithmetic: every number in an answer comes from deterministic code and appears in the trace.
- No arbitrary code execution: programs use an allowlisted model; there is no `eval` or `exec`.
- No silent fallback: if the LLM is unavailable the response says "LLM không khả dụng"; the mock provider refuses to run outside tests.
- Originals are immutable: raw OCR text and original labels are never overwritten; corrected or derived values live in separate fields.
- Assumptions are recorded and shown.
- A verification check that did not run is `NOT_RUN`, never a pass.

**Provenance chain** (must never break):
`Answer → FinancialResult/Trace → Input facts → Fact ID → Row → Table → Page → Source document`.
Citation granularity is the page / table / row / column of the OCR text file, not coordinates on the original PDF.

**Application and UI.** `FinRAGApplication.ask()` in `src/application/` returns a typed `FinRAGResponse` (status, resolution, calculation, verification, evidence, trace, planner info, latency). The Streamlit UI in `ui/` only presents it, in five tiers: resolution → calculation and substituted formula → grouped verification → evidence provenance → audit trail. It contains no financial logic and imports only `src.application`.

**LLM provider layer** (`src/nlp/`). A small provider interface for Groq, Cerebras and OpenRouter over `urllib` (no extra dependency), settings read only from `.env`, a disk cache, typed errors, and a mock provider that works only under pytest. Only layer 3 calls it. When layer 3 is on, the text of questions that reach it is sent to the configured provider.

## 4. Verification and trust semantics

`VerificationEngine` re-checks every result. Each check reports `PASS`, `FAIL`, `WARNING` or `NOT_RUN`.

- **Numerical and formula checks:** recomputation of the result, formula integrity, trace lineage.
- **Independent question re-parse:** expected ticker, year and scope come from a second parse of the question, not from what the reasoner chose.
- **Accounting identities:** total assets = liabilities + equity (270 = 300 + 400 and 270 = 100 + 200); for program answers, line 440 is compared with 270 and with 300 + 400.
- **Comparative reconciliation:** the same figure restated in a later report's comparative column must agree.
- **Period, scope and unit coherence;** fact-level quality flags (flagged facts never answer).
- **Provenance completeness:** every input corresponds to a piece of evidence.
- **Program checks:** each looked-up fact is compared with the catalog's line code and label words; selection answers re-read the planner's choices.

| Status | Meaning |
|---|---|
| `VERIFIED` | Every executed critical check passed and there are no warnings. It means *the listed checks passed*, not that the answer is certainly correct. |
| `WARNING` | No critical failure, but a methodology or data-quality note applies (for example closing-balance ROA/ROE, or an identity gap). |
| `REJECTED` | At least one critical check failed; the number is not presented as trusted. |

What verification cannot do: it catches tampering and many OCR misreads, but not an error shared by a whole table (wrong column, unit or period), and several newer catalog lines have no independent identity check. A `VERIFIED` answer can still be wrong; this is a measured risk (the "verified-wrong rate", Section 6), not a claim of correctness.

## 5. Data

| Item | Value | Source |
|---|---|---|
| Corpus | ViFinQA release built on the TiniX OCR annual financial statements: 1,973 report files, 100 tickers, report years 2015–2025 | dataset card in `data/external/ViFinQA/` |
| Questions | 1,012 in the ViFinQA release: 766 development questions and 246 sealed for a one-time evaluation | `docs/holdout_v1_seal.md` |
| Extracted facts | 365,954 `circular_200` rows, of which 17,418 carry a quality flag and never answer (glued OCR cells, restatement and adjustment columns, ambiguous or row-shifted cells among them); a rebuild on the bank branches also holds 65,333 bank facts (431,287 in all); since bank phase 2 the retriever reads them for ten bank items only | AGENTS.md Section 2, rebuilt 2026-11-18 (k-ingest); run `python scripts/prepare_data.py` after pulling |
| Tickers with answerable facts | 78 of 100; the other 22 are commercial banks and financial institutions (forms B0x/TCTD, not the Circular 200/133 line-code layout) whose facts exist only on the bank branches (`banks-ingest`, `banks-answer`) and are answerable for ten items only (branch `banks-answer`, not yet merged) | `docs/bank_ingestion_gap_analysis.md` |
| Units | 346,648 rows declared, 19,103 inferred, 203 unknown | AGENTS.md Section 2 |
| Storage | `data/processed/financial_facts.parquet`, local only | gitignored |

Each fact keeps ticker, fiscal and report year, comparative flag, statement scope and type, page, table, row, line code, original label, value, unit and unit scale, currency, source path and period label. The extraction pipeline lives in `src/ingestion/` and `src/pipeline/prepare_data.py`.

Known data defects (OCR cells glued together, restatement tables read as current-year facts, unit mix-ups between reports) are tracked as K-items in [AGENTS.md](AGENTS.md) Section 13.

## 6. Evaluation: what is measured and what is not

FinRAG keeps four kinds of evidence apart, because mixing them overstates results.

| Source | What it is | What it can show | What it cannot show |
|---|---|---|---|
| **Regression tests and benchmarks** | Unit and integration tests; a 30-case reasoning benchmark; a 60-case verification benchmark | The code still behaves as before; tamper detection | Accuracy on unseen questions. They are self-authored from the same data and label rules the system uses. |
| **Coverage report** | All development questions run through `app.ask`, no gold answers | Share of questions that receive an answer; status changes between versions | Whether any answer is correct |
| **Silver benchmark** | 148 labels prefilled by an LLM from the raw OCR, split by company | Regressions during development | Publishable accuracy. No person verified the labels; some labels were set after seeing system output and are marked `post-hoc`. |
| **Sealed holdout** | 246 questions set aside and sealed (`docs/holdout_v1_seal.md`), not run yet | The M4 gate, measured once | Anything until it is run; after it is seen it becomes development data |

### Current numbers

Counts change often; the authoritative, dated record is [AGENTS.md](AGENTS.md) Section 2. Provenance of each figure is stated.

| Measurement | Result | Provenance |
|---|---|---|
| Test suite | **1805 passed, 0 failed, 1 skipped** (the skip is a Windows symlink test) | Reported by the worker who ran `python -m pytest -rs -q`, Python 3.11.9, 2026-11-27, on branch `k49-k55`; `banks-answer` had 1743 passed, 1 skipped; the P4.2 branch had 1554 passed, 1 skipped, and `main` after P4.5 had 1499 passed, 1 skipped |
| Reasoning regression benchmark | 25/25 valid cases correct, 5/5 invalid rejected | Reported in AGENTS.md Section 2; 30 self-authored cases, regression only |
| Verification regression benchmark | 30/30 valid accepted, 30/30 injected mutations rejected | Reported in AGENTS.md Section 2; 60 self-authored cases; mutations are applied after reasoning, so this tests tamper detection, not wrong-fact selection |
| Answer coverage, layer 3 off | 195 of 766 development questions (25.5%, Wilson 95% 22.5–28.7%; 123 SUCCESS, 72 WARNING, 570 ERROR, 1 REJECTED), from 166 before bank phase 2 and 141 before P4.5; this is coverage, not accuracy | Reported by the workers, 2026-11-26/27, branch `banks-answer`: `python scripts/run_question_coverage.py`, committed in `data/manifests/question_coverage.csv` (status counts and interval recomputed from that file) |
| Answer coverage, layer 3 on | 198 of 766 (25.8%, Wilson 95% 22.9–29.1%), 3 more than with layer 3 off; coverage, not accuracy | Measured 2026-11-27 on `main` cfd64ec: `python scripts/run_layer3_coverage.py --silver`, all 13 LLM replies from the cache |
| Silver v2 | 147 of 148 with layer 3 on and off; 0 verified-wrong. The one miss is a question the system now refuses as REJECTED because the OCR value fails the identity check | Reported: `python scripts/evaluate_silver.py`; LLM-prefilled labels, not verified by a person |
| Labels frozen before M4 code | 37 correct, 0 wrong, 5 refused of 42 | Reported; same caveat |

**Coverage is not accuracy.** An 18–21% answer rate says how many questions the system dares to answer, not how many of those are right. The headline trust metric is the **verified-wrong rate** (answers that are wrong yet shown as VERIFIED or WARNING); it can only be estimated on labels independent of the system, which is the purpose of the sealed set and the planned gold work.

**The M4 gate** (enable a layer only if safe coverage rises, no previously correct question becomes wrong, and the upper 95% Wilson bound of the verified-wrong rate is at most 5%) is measured once on the sealed set. With zero wrong answers that bound needs at least 73 answered questions, so the gate depends on coverage rising enough on the sealed questions. What happens if the gate fails for sample size alone is still an open owner decision (plan step P5.1); the proposal is to keep the layer labelled experimental and to state in the thesis that the gate was not proven.

Metric definitions used in reports (EA execution accuracy, PA program accuracy, concept-resolution accuracy, fact-selection accuracy, abstention precision and recall, over-refusal rate, verified-wrong rate, citation correctness): [AGENTS.md](AGENTS.md) Section 7.

## 7. Examples

Run on 2026-11-17 with `FinRAGApplication()` (layer 3 off). Values are what the system returned; they are not independently audited. The strings below are those of `ask()`; since 2026-11-18 the Streamlit UI shows them in Vietnamese notation through `for_display()` (for example "62.848,79 tỷ đồng", "15,00%", "+19,44%").

| Question | Path | Result | Status |
|---|---|---|---|
| `Doanh thu thuần FPT năm 2024` | base metric (line 10) | ₫62.85T (62,848,794,351,367 VND) | VERIFIED |
| `Biên lợi nhuận ròng FPT năm 2024` | base ratio: net income / net revenue | 15.00% | VERIFIED |
| `Tăng trưởng doanh thu FPT năm 2024` | base year-over-year growth | +19.44% | VERIFIED |
| `ROE VNM năm 2023` | base ratio, comparative figures from the 2024 report | computed with a closing-balance denominator | WARNING: methodology notice, and the identity check flagged a gap between total assets and liabilities plus equity in the retrieved report |
| `Lợi nhuận gộp của FPT năm 2024` | program layer, catalog lookup | ₫23.70T | VERIFIED |
| `Hàng tồn kho của VNM năm 2024` | program layer, catalog lookup | answered | VERIFIED |
| `Công ty nào có doanh thu thuần cao hơn năm 2024, FPT hay VNM?` | program layer, argmax | FPT (₫62.85T) | VERIFIED |
| `Nên mua cổ phiếu FPT không?` | refused: investment advice is out of scope (re-run 2026-11-18) | none | ERROR, `unsupported` |
| `Doanh thu thuần XYZ năm 2024` | refused: unknown ticker | none | ERROR, `DATA_NOT_FOUND` |
| `Doanh thu thuần của SSI năm 2024` | refused: facts exist for SSI, but no candidate passed the validation rules for net revenue | none | ERROR, `DATA_NOT_FOUND` |
| `Doanh thu thuần VCB năm 2024` | refused: net revenue is not one of the ten bank items; the message lists the supported ones | none | ERROR, `USER_INPUT_ERROR` (run on branch `banks-answer`, 2026-11-27) |

The `ROE` row also shows the intended behavior when evidence looks inconsistent: the system shows the warning instead of hiding it.

## 8. Getting started

### Requirements

Python 3.11 (the project declares `>=3.10`; 3.11 is the tested version). Dependencies are in `requirements.txt`: pandas, numpy, pyarrow, beautifulsoup4, rank-bm25, pydantic, streamlit, pytest.

### Install

```bash
git clone https://github.com/Vennyx14/finrag-vietnamese-financial-ai.git
cd finrag-vietnamese-financial-ai

python -m venv .venv
# Windows:  .venv\Scripts\activate
# Unix:     source .venv/bin/activate
pip install -r requirements.txt
```

### Data (needed for real answers)

The data is not distributed here. Obtain the ViFinQA release (companion repository: <https://github.com/DSKT-NOWJ/ViFinQA>; underlying corpus: <https://huggingface.co/datasets/tinixai/ocr_annual_financials>), place it under `data/external/ViFinQA/`, then build the processed facts:

```bash
python scripts/prepare_data.py
```

The underlying TiniX OCR corpus is licensed CC BY-NC 4.0; no separate license is included for the ViFinQA question annotations, so do not assume broader permissions (see Section 14).

### Run the app

```bash
python -m streamlit run ui/app.py --server.port=8501
```

Open <http://localhost:8501>.

### Run the tests and benchmarks

```bash
python -m pytest -rs                       # full suite, shows skip reasons
python scripts/evaluate_reasoning.py       # 30-case reasoning regression benchmark
python scripts/evaluate_verification.py   # 60-case verification regression benchmark
python scripts/evaluate_silver.py          # silver regression check
python scripts/run_question_coverage.py    # coverage over the development questions
```

Benchmark and coverage scripts rewrite tracked files in `data/manifests/`; run them from the checkout you want to update.

**What runs without data.** The datasets are not in the repository, so a fresh clone runs the unit tests and the end-to-end tests in `tests/test_e2e_mini_fixture.py`, which use a small synthetic corpus built by `scripts/make_mini_fixture.py` (fictional tickers and values). Tests that need local data skip with a stated reason. CI (`.github/workflows/ci.yml`) runs this fresh-clone configuration. Always read the skip count, not only the pass count.

### Optional: LLM planner (layer 3)

Off by default, in the code and in `.env.example`, so a clean clone makes no network call.

```bash
cp .env.example .env     # then add the key of the provider you choose; .env is gitignored
python scripts/check_llm_key.py                   # checks the key, never prints it
python scripts/check_llm_key.py --smoke           # one real chat call, then a cache hit
python scripts/run_layer3_coverage.py --dry-run   # which development questions would reach the LLM; no request
```

Set `FINRAG_LLM_PLANNER=on` in `.env` to enable it. Never commit `.env`.

## 9. Repository layout

```text
finrag-vietnamese-financial-ai/
├── src/
│   ├── ingestion/       # loader, HTML table parser, number parser, fact extractor, validator
│   ├── retrieval/       # metadata filter, BM25, ranking, retrieval engine
│   ├── pipeline/        # prepare_data pipeline; query.py = the one canonical question parser
│   ├── financial/       # schemas, metric registry, calculator, resolution, semantics (units),
│   │   │                #   reasoning engine, result/trace models, verification
│   │   └── program/     # catalog, template planner, allowlisted program model, executor,
│   │                    #   verifier, LLM planner (layer 3) and its independent checks
│   ├── nlp/             # LLM provider layer and .env reader (called only by layer 3)
│   └── application/     # FinRAGApplication service and typed response DTOs
├── ui/                  # Streamlit app and design tokens (presentation only)
├── scripts/             # data prep, profiling, benchmark runners, coverage, LLM checks
├── tests/               # unit, integration and mini-fixture end-to-end tests
├── data/                # external/ (raw), processed/, benchmark/, manifests/ (tracked reports)
├── docs/                # plans, milestone reports, evaluation log, ADRs (docs/decisions/)
├── research/            # reading notes on papers and repositories, with status labels
├── .github/workflows/   # CI (fresh-clone test configuration)
├── PRODUCT.md  DESIGN.md  AGENTS.md
```

Reserved but empty today: `src/agent/`, `src/evaluation/evaluator.py`, `src/pipeline/qa.py`, `src/financial/concepts.py`, `api/`, `scripts/run_demo.py`.
Tooling for AI-assisted development lives in `.claude/`, `.codex/` and `.agents/` (Section 13).

## 10. Documentation map

Progress and state are **not** logged in this README. They live in the places below, which are kept dated and are the source of truth.

| Question | Where |
|---|---|
| What are the rules every contributor and agent must follow? | [AGENTS.md](AGENTS.md) |
| What is the current state, with dated, verified numbers? | [AGENTS.md](AGENTS.md) Section 2 |
| Which milestone is open? | [AGENTS.md](AGENTS.md) Section 5 |
| Which defects are known (K1, K2, …)? | [AGENTS.md](AGENTS.md) Section 13; closed items in `docs/agents_md_archive.md` |
| What is planned, step by step, and what needs an owner decision? | `docs/development_plan.md` (Vietnamese) |
| What exactly is the product's scope and answer contract? | [PRODUCT.md](PRODUCT.md) |
| How should the UI look and behave? | [DESIGN.md](DESIGN.md) |
| What did each measurement show? | `docs/baseline.md`, `docs/m1_status_transition_report.md`, `docs/m4_layers_1_2_report.md`, `docs/m4_layer_3_report.md` |
| How is the sealed set protected? | `docs/holdout_v1_seal.md` |
| Which benchmark labels were corrected after seeing output, and why? | `docs/benchmark_corrections.md` |
| Why were key decisions made? | `docs/decisions/` (ADR-0001 to ADR-0004: corpus and evaluation separation, provenance as data, external-code policy, safe numerical reasoning) |
| What was learned from the literature? | `research/`, `docs/research_implementation_plan.md` |
| How do I describe the project in a CV? | `docs/CV_PROJECT.md` |

## 11. Roadmap and future work

The project advances one milestone at a time and does not start the next until the current one meets its exit criteria and the owner approves. Status here is coarse; the current detail is in [AGENTS.md](AGENTS.md) Section 5 and `docs/development_plan.md`.

| Milestone | Goal | State |
|---|---|---|
| M0 | Baseline and audit | Automated audit done; human gold review ongoing |
| M1, M1b | Typed resolution and safe abstention; one canonical parser | Done |
| M2a, M2b | Data semantics (units, statement types, opening balances); independent verification | Done |
| M3 | Shared evidence and trace contracts | Done |
| M4 | Constrained program layer (layers 1–2 without LLM; layer 3 LLM planner); coverage extension | In progress; the gate on the sealed set is still ahead |
| M5 | Gold benchmark, evaluator, ablations (oracle bindings, oracle facts, full pipeline) | Planned |
| M6 | Experiments and error analysis: deterministic only vs program-based vs combined | Planned |

Where coverage is lost today (approximate shares of the development questions that are refused, from the 2026-11-07 coverage report; the categories overlap): multi-company questions, unsupported or unrecognized items, multi-period series, and bank questions. Since then P4.5 (wording and derived items) and P4.2 (series checks) have answered the simple multi-year shapes (coverage 166 of 766, layer 3 off, 2026-11-22), and bank phase 2 answers ten bank items (coverage 195 of 766, layer 3 off, branch `banks-answer`, 2026-11-26/27). These categories suggest that, for refused questions, question understanding and coverage matter more than retrieval. Whether retrieval errors affect the questions that are answered has not been measured separately; the oracle-facts ablation planned in M5 is meant to show it. Work targets these categories first.

### Future work

The long-term goal is to go beyond question answering: analyse a company's financial position, explain it, and support investment decisions, without giving up the property that makes FinRAG useful, namely that every number is computed by code, traced to its source and checked. The directions below are therefore ordered by dependency: each tier uses only verified output of the tiers beneath it, so it inherits their provenance and their verification results, including their limits: VERIFIED means only that the listed checks passed, some checks share definitions with the reasoner, and some lines have no independent check yet (Section 4).

**None of this is implemented.** Concrete steps are in `docs/development_plan.md`, P11 to P16 (Tier A = P11, B = P12, C = P13, D = P14, E = P15, F = P16). They start only after the core roadmap (P0 to P8) is complete. Each item needs owner approval before work starts, and, before it is enabled, evidence suited to its kind: an experiment against the current baseline for anything that changes answers, analysis or signals; tests and a working check for tooling such as the UI, logging or an API. Items marked *out of current scope* in [AGENTS.md](AGENTS.md) Section 1 stay out of the running product until then.

**Tier A: a broader, stronger foundation (prerequisite for everything else)**

- Coverage: CAGR, note tables (thuyết minh, after the sealed-set measurement), ranking of three or more companies, and separate catalogs for insurance and securities statements. Multi-period series without CAGR are built (P4.2, see Section 4); bank statements are answered for ten items (phase 2, branch `banks-answer`, not yet merged); other bank items and note tables are not.
- An accounting ontology: the Circular 200/133 line hierarchy as a graph (parent = sum of children, synonyms, sign conventions), used to map question wording to lines and to generate many more accounting-identity checks.
- A corporate knowledge graph, a separate research direction: parent–subsidiary and associate relationships, ownership shares and, where a source exists, leadership, used for group-level questions and possibly GraphRAG-style retrieval. Notes to financial statements often list subsidiaries and associates, but whether this OCR corpus supports reliable extraction has not been checked; leadership and news relations need other sources. Every edge must keep provenance to its source text, and extraction accuracy must be measured before the graph answers anything.
- Dense or hybrid retrieval for concept mapping (question wording → catalog line), combined with BM25 by rank fusion, kept only if it beats BM25 on held-out questions.
- An OCR ingestion adapter for new reports, which also gives fresh test sets that the system has never seen, since the sealed set is single-use.
- Report dates by type (signing, issuance, public disclosure), each with its source. Only a sourced public-disclosure date may be used to decide what information was available on a given day.

**Tier B: deterministic financial analysis**

- Analysis modules computed by code from verified facts: DuPont decomposition of ROE, liquidity, leverage, efficiency and cash-flow quality, multi-year trends, and comparison with industry peers.
- Established scoring models with published definitions: Piotroski F-score (financial strength), Altman Z-score (distress risk), Beneish M-score (earnings-manipulation risk), accrual quality. Each score shows its components, and each component cites its facts.
- A company health report ("tình hình doanh nghiệp") per ticker and year: every number from the trace, every flag with the rule that raised it.

**Tier C: a multi-agent analyst with verification gates**

- An explicit, bounded workflow (a state machine with a step limit, not a free-running loop) with four roles. A planner splits an analysis request into questions the pipeline supports. A data agent calls the FinRAG pipeline and Tier B modules as its only tools. An analyst writes the narrative from verified results only. A critic checks every claim.
- Claim-level grounding, as a design hypothesis to be measured: the analyst emits structured claims (claim type, operands, trace references) that are rendered into Vietnamese, and a deterministic checker compares every number, unit and comparison ("tăng", "giảm", "cao hơn") with the computed results; an unsupported claim is removed, or the report is rejected. Keyword checks can miss negation, causal claims and comparisons phrased without those words, so the checker's miss rate is measured on labelled reports; it is a filter, not a guarantee. The same principles as layer 3 apply: no LLM arithmetic, no code execution.
- Text evidence for "why" questions (management report, notes), cited to text spans and kept visibly separate from computed figures.
- Research question: does the critic reduce wrong claims, and at what cost in coverage, latency and API calls? Measured by claim-level faithfulness on labelled reports.

**Tier D: investment signals and recommendations (research track, highest risk)**

- Rule-based signals derived from Tier B scores (for example, screens on F-score or Z-score), not free-form model opinions. Every signal states its rule, inputs, horizon and historical behaviour.
- Requires a new data source (adjusted prices, corporate actions, report publication dates); ViFinQA contains no prices.
- Point-in-time backtests on Vietnamese listed companies: no look-ahead bias, survivorship handled, transaction costs included, an out-of-sample period, results reported with confidence intervals.
- Presented as research output with an explicit disclaimer. Securities investment advice is a regulated activity in Vietnam, so any public buy/sell feature needs a legal check before release.

**Tier E: research extensions**

- Selective prediction: risk-coverage curves and calibrated abstention, showing what each extra point of coverage costs in verified-wrong rate.
- Planner comparison: rules vs LLM zero-shot and few-shot vs self-consistency (several plans, vote) vs a small model fine-tuned on verified programs.
- A fault-injection benchmark with errors injected at OCR, fact-selection and unit level, to measure what verification catches (today's mutation benchmark injects faults only after reasoning).
- A human-reviewed gold benchmark, and external evaluation sets such as ViNumQA kept separate from the corpus (ADR-0001).

**Tier F: production hardening**

- A REST API, containerised deployment, request logging and tracing, an evaluation regression gate in CI, cost and latency budgets for LLM paths, and an evaluation dashboard.
- Live market data and alerts (streaming prices or news), only after Tier D shows value on backtests.

## 12. Known limitations

- **Coverage is low and is not accuracy.** About one in five development questions is answered (Section 6). The rest are refused, which is the safe outcome but limits usefulness.
- **No human-verified labels.** All benchmark labels are self-authored or LLM-prefilled; a gold benchmark needs a reviewer with accounting knowledge and is not yet available.
- **The sealed set is single-use.** After it is evaluated it stops being a clean test set for this corpus.
- **Scope.** 78 non-bank tickers, annual reports, Vietnamese questions. The 22 banks and other financial institutions are answered for ten balance-sheet and income-statement items only (phase 2, branch `banks-answer`, awaiting merge); securities and insurance companies can get base-metric answers only, and their sector-specific items are not supported. Behavior on the less-tested tickers is less certain.
- **OCR and extraction errors.** Some cells are misread or glued together, some units are mis-detected, and some restated figures are read as current-year facts. Verification catches many but not all (Section 4).
- **Rule-based understanding.** Question parsing is deterministic matching, not a general language model; unusual phrasing is refused or, in rare cases, misread (K49–K53).
- **ROA and ROE use the closing balance,** not a two-year average, and say so in a warning.
- **Granularity of citation** is the OCR text (page, table, row, column), not PDF coordinates.
- **Open defects** are listed in [AGENTS.md](AGENTS.md) Section 13. Notable ones: display of ratio differences, Vietnamese formatting leftovers and units asked in the question (K30–K32), OCR misreads that still have valid digit groups (K27, K41), restated or off-balance-sheet figures that disagree between reports (K28), base-path answers for narrower quantities (K49, K50), forecast and advice phrasings outside the refusal word list (K53), separate-report files that hold a consolidated page (K54).

## 13. Development workflow

Work is done with AI-assisted tooling under the contract in [AGENTS.md](AGENTS.md): understand, plan, tests first, smallest diff, full test run, report, commit. Benchmarks, gold files and expected values are never edited to make a test pass; every figure in documentation must come from a command or be labelled as reported.

- Claude Code procedures and worker definitions: `.claude/` and `docs/agent_view_guide.md`.
- Codex procedures (GPT-only delegation, isolated worktrees): [`.codex/README.md`](.codex/README.md).
- Shared domain guidance (units, source reading, evaluation integrity, regression): `.agents/skills/`.

This is development tooling; it does not change the application's pipeline or its LLM provider.

## 14. License and data terms

The code is released under the [MIT License](LICENSE).

The ViFinQA / TiniX data is **not** included and keeps its own terms. The TiniX OCR corpus is licensed CC BY-NC 4.0 (attribution, non-commercial use). No separate license is included for the ViFinQA question annotations, so do not assume broader permissions. Cite both ViFinQA and the TiniX corpus when using the data. Verify OCR-derived values manually before using them in any high-stakes setting.
