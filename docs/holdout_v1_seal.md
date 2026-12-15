# Holdout v1 seal

Sealed 2026-11-02 before any M4 code was written, by `python scripts/sample_holdout.py`.

| Field | Value |
|---|---|
| Size | 246 questions |
| From companies absent from silver | 92 |
| From the silver test companies, unused questions | 154 |
| Questions on companies with extracted facts | 161 |
| Single fact / ratio or delta / filter / aggregate | 128 / 47 / 52 / 19 |
| SHA-256 of sorted IDs | `ad52a2389141bf4451e33caafcf147f6e23021037b76846ad8365ae94eb9d99c` |

The target of about 300 was not reachable without using development companies, so 246 is the full eligible pool.

Rules:

1. The ID list stays in `data/processed/holdout/`, which is gitignored. Question text is never printed during development.
2. `scripts/run_question_coverage.py` excludes these IDs, so development reports do not expose them.
3. Labels are made after the code is frozen and before the system is run on these questions.
4. Each evaluation prints aggregate scores only and is logged here. If per-case results are read and code is changed, this set becomes development data.

No person verifies these labels. Results must say so.

## P5 records

Filled in by the coordinator, each in a Markdown-only commit. `scripts/evaluate_holdout.py` reads the rows "Code freeze commit", "Facts parquet SHA-256" and "Labels file SHA-256", and refuses to run until each holds exactly one value in backticks (the full 40-character commit, a 64-character SHA-256) in place of "not recorded yet" (a missing or repeated row refuses too). `scripts/compute_holdout_answers.py --write` refuses unless "Code freeze commit" is recorded and "Labels file SHA-256" appears exactly once reading "not recorded yet", so the labels cannot change once their hash is recorded. Label format and procedure: `docs/holdout_v1_labels.md`.

| Record | Value |
|---|---|
| Code freeze tag | `p5-freeze`, created on `main` after the P5 tools are merged (plan step P5.3) |
| Code freeze commit | `65417cb1aa2054b3e795486d0466f7cc73ab9ace` |
| Code freeze date | 2026-12-10, annotated tag p5-freeze updated on that commit (owner decision 2026-12-10: only P5 label calculator/scorer unit tables extended for B1/B2; `src/` unchanged from original 2026-11-27 freeze `fec25dfec6aad409b2e61ddb3ba98b5c9f1b7ab4`) |
| Facts parquet SHA-256 | `a76b13b3b1161ea452f05670e85c117458d92414243b6574ce39426cf991a803` |
| Facts parquet contents | 431,287 facts: 365,954 circular_200, 65,333 credit_institution (main checkout, after bank phase 2) |
| Labels file | `data/processed/holdout/holdout_v1_labels.jsonl`: 244 labels, the sealed IDs without 3 and 5 |
| Labels file SHA-256 | `50183fb700ad6a3f091714df0b8cc59f9bcfff0212f77e52224ee260a5096114` |

## Exposure log

| Date | IDs | What happened | Decision |
|---|---|---|---|
| 2026-11-19 | 3, 5 | A read-only subagent measuring bank questions ran `head` on `questions.jsonl` before filtering to development IDs, so the text of these two sealed questions was shown to it. It did not use them; the coordinator did not read them. | Owner decision 2026-11-19: exclude both from the P5 measurement (244 questions). Briefs now require filtering to development IDs before the first read. |
| 2026-11-26 | none seen | The brief for the bank phase 2 worker said not to copy `data/processed/holdout/` into the worktree. `scripts/sample_holdout.py::load_ids` returns an empty set when the sealed-ID file is absent, so `scripts/run_question_coverage.py` silently ran all 1,012 questions in the worktree, sealed ones included (known as K55). Per-question outputs (status, metric, message; no question text) went to the worktree manifest and the scratchpad; the worker deleted them unread (self-reported) and saw only development question 1. The coordinator checked that every remaining coverage file holds only the 766 development IDs. | Owner decision 2026-11-26: record the incident, exclude no further questions (P5 still measures 244), and fix the script so it fails when the sealed-ID file is missing, on a separate small branch with cross-vendor review (not built yet; K55). |
| 2026-11-27 | one, at measured position 5 (batch 1); the coordinator did not look up its ID | The owner paused stage B after the code freeze (`p5-freeze`, fec25df). When the coordinator stopped the batch-1 labeller, the harness showed the coordinator the labeller's last line, which named the company, the year and the item of that question (no question text, no value). Nothing else reached the coordinator. Labelling had produced 5 labels in batch 1, 7 in batch 2 and none in batch 3, all in gitignored batch files the coordinator has not opened. | Owner decision 2026-11-27: keep the question (P5 still measures 244), because the exposure came after the code freeze and the coordinator does not label. Stopped labellers are no longer killed mid-work; they are asked to stop at a clean point. |
| 2026-11-29 | one in batch 5; ID not looked up | The labeller's command included a line-item name, year, page number, page title and company code. According to the labelling handoff, the coordinator did not see those details. Agent logs also contain sealed material outside the holdout directory. | Owner decision 2026-12-02: record the incident and keep all 244 measured questions. Leave the agent logs unread and unchanged. Revisit deletion with the owner after measurement. |

## Evaluation log

| Date | Commit | Result |
|---|---|---|
| 2026-12-14 | `7c48537` | layer3-on: answered 55/244 (Wilson 95% 17.8%–28.2%); verified-wrong 3/55 (upper Wilson 95% 14.9%); over-refusal 187/242; gate FAIL. Labels made by an agent, not verified by a person. |
| 2026-12-14 | `41eee00` | layer3-off: answered 55/244 (Wilson 95% 17.8%–28.2%); verified-wrong 3/55 (upper Wilson 95% 14.9%); over-refusal 187/242; gate FAIL. Labels made by an agent, not verified by a person. |

Comparison over 244 questions: safe answers 52/244 with layer 3 off and 52/244 with it on. Enabling layer 3 added 0 answers, lost 0 answers, lost 0 previously correct outcomes and added 0 verified-wrong answers.

## P5.6 owner decision (2026-12-15)

M4 failed the P5 gate on holdout v1. The aggregate results above cover 244 questions with agent-made labels that no person verified. Each configuration answered 55/244, with 3/55 verified-wrong answers (Wilson 95% upper bound 14.9%) and 187/242 over-refusals. Both configurations returned 52 safe answers.

Under P5.1 (2026-11-19), any verified-wrong answer rules out release. Layers 0–2 failed with layer 3 off. Layer 3 stays off for release. The owner may use `FINRAG_LLM_PLANNER=on` in the local `.env` only for development-set experiments. P6/M5 requires separate owner approval. Holdout v1 has had its one measurement per configuration.
