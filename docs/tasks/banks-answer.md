# Task banks-answer: bank phase 2, answer bank questions

- Coordinator: the owner's Claude Code session in the main checkout. Owner approval 2026-11-22 (bank phase 2), decisions listed in the brief and in `docs/development_plan.md` (bank section).
- Call chain: coordinator → Claude Code worker (`finrag-worker-opus`, this branch). Codex is to do a read-only cross-vendor review afterwards (AGENTS.md Section 10 rule 13: the branch touches `src/financial/`, `src/retrieval/` and verification).
- Checkout: `E:/Project/finrag-vietnamese-financial-ai/.claude/worktrees/banks-answer`, branch `banks-answer`, base `main` 1c41bb9.
- Interpreter: Python 3.11.9 (`C:/Users/admin/AppData/Local/Programs/Python/Python311/python`).
- Data copied in from the main checkout: `data/processed/` without `llm_cache/` and `holdout/`, `data/benchmark/`, `data/external/ViFinQA/`. No `.env`. Facts were not rebuilt.

## Goal

Make the ten owner-approved bank items answerable through the template planner and program layer, for `schema_family="credit_institution"` facts, with the bank's own identities run before an answer is shown. Not offered to the layer-3 LLM planner (prompt hash unchanged).

## Files

`src/financial/program/bank.py` (new), `src/financial/program/{catalog,executor,planner,verifier}.py`, `src/application/service.py`, `src/retrieval/{engine,ranking}.py`, `src/pipeline/query.py`, `tests/test_bank_answers.py` (new). Docs (AGENTS.md, README, plan) are left to the coordinator after review.

## Report

In the worker's hand-back to the coordinator.
