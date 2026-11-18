# Task k-scope-fix: fixes found by the cross-vendor review of k-scope (M4)

- Coordinator: Claude Code session (Opus 5.5), opened 2026-11-18. The owner approved these five items after the Claude review of `codex/k-scope` ("đồng ý, chọn (a), gửi 5 việc cho Codex sửa"; K53 option (a): add the synonyms with tests).
- Called agent: Codex (your configured model).
- Checkout: `E:\Project\finrag-clones\k-scope-fix` (an independent clone, no remote), branch `codex/k-scope-fix`, base `a4c0c62` (`main`, which already contains `codex/k-scope`, `codex/k-verify-ui` and `codex/k-ingest`).
- Interpreter: `E:\Project\finrag-clones\_py311\python.exe` (Python 3.11.9). Run every command with this clone as the working directory. Do not run `scripts/codex_workspace.py preflight` (independent clone, not a linked worktree).
- Data: copied from the `k-ingest` clone, i.e. the facts **rebuilt by k-ingest** (17,418 flagged facts), tables, documents, benchmark candidates and packets, ViFinQA statements, silver v2, and the questions file filtered to the 766 development IDs. No `.env`, no LLM cache, no sealed-holdout file. Layer 3 is off. Do not try to obtain any of these.

Follow `AGENTS.md` in full (read Sections 6, 7, 10, 13 and 14 with your file tools; your automatic load is truncated). Read `docs/tasks/k-scope.md` (your earlier task and report) for context.

## Items

Do them in this order. For each: failing test first (show it failing), then the fix, then targeted tests green.

1. **K52d: identity 260 uses the consolidated layout on separate reports.** `src/financial/program/verifier.py` `BALANCE_SUBTOTAL_IDENTITIES` uses `260 = 261 + 262 + 263 + 268 + 269` for every report. Line 269 (lợi thế thương mại, goodwill) exists only on the consolidated form B01-DN/HN; the separate form B01-DN has `260 = 261 + 262 + 263 + 268`. Effect: every separate-report answer on 261/262 is NOT_RUN with a WARNING. Reproduce: "Chi phí trả trước dài hạn của VGT riêng cuối năm 2017" (parquet: 260 = 99,127,520,000 = 261 99,101,520,000 + 268 26,000,000) gives WARNING with `program_balance_identity_260` NOT_RUN; it is development question 841 (SUCCESS → WARNING on k-scope). Fix: include 269 only when the report is consolidated. While there, check **every** identity in that table against both the separate and the consolidated Circular 200 forms (a child line that exists in only one form) and report the result per identity. Do not change the policy for missing children (see "Not in this task").
2. **K49: remaining look-alike wordings.** With layer 3 off these still answer FPT's net income (₫9,43T, SUCCESS); each must be refused (owner policy: refuse-first), using the existing `LOOKALIKE_ITEM_NAMES` mechanism in `src/financial/resolution.py` (no parallel mechanism):
   - "Lợi nhuận từ công ty liên doanh, liên kết của FPT năm 2024 là bao nhiêu?"
   - "Lợi nhuận trong công ty liên kết của FPT năm 2024"
   - "Lợi nhuận trả cho chủ sở hữu của FPT năm 2024"
   - "Lợi nhuận đã chia cho cổ đông của FPT năm 2024"
   - "Lợi nhuận phân phối cho cổ đông của FPT năm 2024"
   Prefer patterns that cover the family (for example "lợi nhuận" followed by "(từ|trong) công ty (liên doanh|liên kết)", or by "(đã )?(trả|chia|phân phối) cho (chủ sở hữu|cổ đông)") over one literal per probe, but do not over-refuse: plain "lợi nhuận sau thuế", "lợi nhuận thuần", "lợi nhuận sau thuế của cổ đông công ty mẹ" handling must not change. Grep the 766 development questions for every pattern you add and list each match in the report. Do not touch K50 (segment revenue, parent-shareholder profit).
3. **K53: synonyms (owner chose option (a)).** With layer 3 off these still answer:
   - "Ước lượng lợi nhuận sau thuế FPT năm 2025" → SUCCESS ₫11,23T
   - "Triển vọng doanh thu FPT năm 2025?" → SUCCESS ₫70,11T
   - "Có nên rót vốn vào FPT dựa vào ROE năm 2024 không?" → WARNING ROE 26,39%
   - "FPT có đáng đầu tư không dựa trên ROE năm 2024?" → WARNING
   - "FPT có phải là cổ phiếu tốt để mua dựa trên ROE 2024?" → WARNING
   - "Doanh thu kế hoạch của FPT năm 2025 là bao nhiêu?" → SUCCESS ₫70,11T (the actual figure answers a question about a plan target)
   Extend `OUT_OF_SCOPE_REQUESTS` (at least "ước lượng", "triển vọng", "có nên", "đáng (mua|đầu tư)", "rót vốn", "cổ phiếu tốt", and plan/target wording such as "<metric> kế hoạch", "kế hoạch <metric>", "chỉ tiêu kế hoạch", "mục tiêu <metric>") with a Vietnamese reason. Plan targets get their own reason (the system answers reported figures, not plan targets). Keep the existing guards (`ước tính kế toán`, `định giá lại`). Grep the 766 development questions for every cue and list each match with its current and new status; a reported-figure question must keep working. Note in the report that a word list cannot cover every phrasing, so K53 stays PARTLY.
4. **Layer-3-relevant changes (documentation only for you).** You cannot run layer 3 (no `.env`, no cache) and must not try. The coordinator will run the layer-3 measurement after your work. In the report, list every change on `codex/k-scope` and on this branch that can alter a layer-3 answer (for example the `grounding.py` change that forbids `explicit_diff` and `comparison_amount` cues for argmax/argmin, new refusals before the planner), and which development questions you expect to be affected and why.
5. **Correct the k-scope report.** `docs/tasks/k-scope.md` says "1.291 đạt, 2 lỗi" and "Kỳ vọng của test sẵn có vẫn nguyên", but commit 60db9fe removed `test_small_gap_above_rounding_is_a_warning_not_a_pass` and changed `test_one_digit_misread_of_line_440_is_a_warning` to expect REJECTED, per the owner's K52c decision of 2026-11-18. The final suite on that commit was 1292 passed, 0 failed, 1 skipped (reviewer run). Correct those statements in place and add one dated line saying what was corrected and why; do not rewrite the rest of that report.

## Not in this task (owner decisions, do not change)

- The policy that a missing child row gives a WARNING (open owner question: companies often omit zero rows). Keep the current behaviour.
- K50, K52f (keep the K48 policy), K39, K10, K37, any label, benchmark, silver or gold file, the scorer, the layer-3 prompt or its hash.
- The open branch `worktree-p4-5-wording` also edits `resolution.py`, `planner.py` and `grounding.py`. Keep your diff in those files as small as possible; do not reformat or move code.

## Rules that matter most here

- Never edit `data/benchmark/**`, `data/processed/gold_drafts/**`, gold files or expected values in existing tests. Never weaken a check.
- No network or LLM calls. Do not create or read `.env`.
- Your sandbox blocks `git add` and `git commit`. Leave changes uncommitted; the coordinator reviews and commits. Do not work around the sandbox. Do not push.
- Do not launch sub-agents that edit files. Read-only helpers are fine; say in the report what they did.
- Stay inside this clone. Edit only the files this task needs.

## Measurement (required before the report)

1. Before any change: `python -m pytest -rs -q`, `python scripts/run_question_coverage.py`, `python scripts/evaluate_silver.py`; save copies of the produced manifests under `tmp_measure/before/` (delete it at the end).
2. After all items: the same three commands. Report pass/fail/skip with skip reasons, the coverage answered count (layer 3 off) before and after, and **every development question whose status or answer changed**, by ID, old → new and why. Question 841 is expected to return to SUCCESS; any answered question that becomes refused needs a stated reason.
3. Silver v2 must keep `verified_wrong` 0; explain every difference from before.

## Report (write it here, in Vietnamese, when done)

Per item: what was wrong (reproducing input), what changed, files and tests, anything not done. Then commands run with results, status transitions, risks, and docs now stale (AGENTS.md Section 2 and 13 rows: K49 and K53 stay PARTLY). A claim you did not run is marked as not run.

### Báo cáo

(chưa có)
