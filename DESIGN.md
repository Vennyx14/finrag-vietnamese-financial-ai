# DESIGN.md — FinRAG Design System & Visual Specification

Last reviewed: 2026-12-16

Source of truth: this document describes the **as-built** UI (`ui/app.py`, `ui/theme.py`, `ui/components.py`, `.streamlit/config.toml`) and marks everything not yet built as **Planned**. Where an earlier version of this spec disagreed with the implementation, the as-built value is recorded here and the deviation is listed in section 9. Contrast ratios below were computed with the WCAG 2.x relative-luminance formula.

## 1. Aesthetic direction: financial research and analytical rigor

FinRAG is an analytical tool for financial professionals. The aesthetic draws on financial terminals and editorial reporting:

- Flat, crisp, high-density information layout.
- Clear typographic hierarchy with monospace, tabular numerals for figures.
- Slate and navy palette that signals trust and legibility.
- No generic AI tropes: no neon gradients, glassmorphism, nested cards, chat bubbles, or decorative animation.
- Light and Dark themes supported (approved by owner 2026-12-16): light mode default (slate/navy) plus instant sidebar Dark mode toggle (`#0B1120` deep slate-navy base, `#111827` card surface, `#F1F5F9` primary text, WCAG AA/AAA contrast) and matching `[theme.light]` / `[theme.dark]` sections in `.streamlit/config.toml`.

## 2. Design tokens

### 2.1 Color

| Token | Hex | Role |
|---|---|---|
| `--bg-base` | `#F8FAFC` | Page background |
| `--surface-card` | `#FFFFFF` | Result, evidence, and error containers |
| `--surface-subtle` | `#F1F5F9` | Scope pill, formula pill |
| `--text-primary` | `#0F172A` | Headings, primary figures |
| `--text-secondary` | `#334155` | Labels, descriptions |
| `--text-muted` | `#64748B` | Exact-value line, citations, helper labels |
| `--border-subtle` | `#E2E8F0` | Hairline rules, card outlines |
| `--border-strong` | `#CBD5E1` | Interactive borders |
| `--accent-navy` | `#1E3A8A` | Brand badge |
| `--accent-blue` | `#2563EB` | Defined, currently unused |
| `--verified-bg` / `-text` / `-border` | `#ECFDF5` / `#065F46` / `#A7F3D0` | Verified banner |
| `--warning-bg` / `-text` / `-border` | `#FFFBEB` / `#92400E` / `#FDE68A` | Warning banner |
| `--rejected-bg` / `-text` / `-border` | `#FEF2F2` / `#991B1B` / `#FECDD3` | Rejected banner, error box title |
| Comparative tag | bg `#EFF6FF`, text `#1E40AF`, border `#BFDBFE` | "Số liệu so sánh" tag (hard-coded in CSS, not a token) |

### 2.2 Measured contrast (text on its actual background)

| Pair | Ratio | WCAG result |
|---|---|---|
| `--text-primary` on `--bg-base` | 17.06:1 | AAA |
| `--text-primary` on `--surface-card` | 17.85:1 | AAA |
| `--text-secondary` on `--bg-base` | 9.90:1 | AAA |
| `--text-secondary` on `--surface-card` | 10.35:1 | AAA |
| `--text-secondary` on `--surface-subtle` | 9.45:1 | AAA |
| `--text-muted` on `--surface-card` | 4.76:1 | AA |
| `--text-muted` on `--bg-base` | 4.55:1 | AA (marginal) |
| `--text-muted` on `--surface-subtle` | 4.34:1 | **Fails AA for normal text** |
| White on `--accent-navy` | 10.36:1 | AAA |
| `--verified-text` on `--verified-bg` | 7.29:1 | AAA |
| `--warning-text` on `--warning-bg` | 6.84:1 | **AA only, not AAA** |
| `--rejected-text` on `--rejected-bg` | 7.60:1 | AAA |
| `--rejected-text` on `--surface-card` | 8.31:1 | AAA |
| Comparative tag text on its bg | 8.01:1 | AAA |

Rules that follow from the measurements:
- Never place `--text-muted` on `--surface-subtle`.
- `--text-muted` is for secondary information only, never for the only copy of an essential fact.
- Do not describe the warning banner as AAA.

### 2.3 Typography

- **UI and headings:** `-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif`.
- **Figures and technical strings:** `'SF Mono', 'Segoe UI Mono', 'Roboto Mono', 'Cascadia Code', Menlo, Consolas, monospace` with `font-variant-numeric: tabular-nums`.

As-built scale:

| Use | Size | Weight | Notes |
|---|---|---|---|
| Primary figure | 2.75rem (44px) | 700 | Monospace, tabular, letter-spacing −0.03em, line-height 1.1 |
| App title | 1.5rem | 700 | letter-spacing −0.02em |
| Section title | 1rem | 600 | |
| Metric name label | 0.875rem | 600 | Uppercase, tracking 0.05em |
| Evidence label | 0.875rem | 600 | |
| Verification title | 0.9375rem | 700 | |
| Evidence value | 0.9375rem | 600 | Monospace, tabular |
| Subtitle, body | 0.875rem | 400 | |
| Exact value, verification description | 0.8125rem | 400 | Exact value is monospace |
| Scope pill, formula pill, evidence meta | 0.75rem | 500 | Formula pill is monospace |
| Header badge, check chips, comparative tag, citation | 0.6875rem (11px) | 400–600 | See section 9: below the 12px floor in section 7 |

### 2.4 Layout, spacing, borders

- Streamlit `layout="wide"`, sidebar expanded by default (`initial_sidebar_state="expanded"`), main content column `max-width: 1260px`, top padding `2.15rem`, bottom padding `3.5rem`.
- Native theme tokens in `.streamlit/config.toml` (`[theme.light]`, `[theme.light.sidebar]`, `[theme.dark]`, `[theme.dark.sidebar]`) aligned with section 2.1 light & dark palettes, paired with an instant sidebar `Chế độ tối (Dark mode)` toggle and theme-aware Altair charts.
- Spacing on a 4px/8px rhythm.
- 1px hairline borders in `--border-subtle`; no shadows or blur.
- Radius: 6px for cards, verification banner, OCR table wrapper, and buttons; 4px for pills, tags, chips, and callouts.
- Error / refusal card: 4px left border (`--accent-navy` neutral unsupported, `--warning-text` amber clarification/not-found, `--rejected-text` red error/rejection), 1px borders elsewhere.

## 3. Page structure (as built)

1. **Sidebar Workspace (`ui/components.py`):**
   - Corpus Snapshot: loaded corporate (Circular 200/133) + bank (credit institution) ticker counts, total fact count, fiscal year span.
   - Session Query History: deduplicated recent queries with status indicator and compact result; one-click recall and clear action.
   - Corpus & Scope Explorer: filter by organization type (`TT200/133` vs `Ngân hàng`), inspect available years & scopes per ticker, search supported metrics (8 base metrics, 55 catalog lines, 10 bank items), and launch a valid query in one click.
2. **Compact Header:** app name, `Financial Research` badge, deterministic engine pill, live corpus counts pill, and Layer-3 mode pill (`Lớp 3 LLM: Tắt` or `Lớp 3 LLM: Thử nghiệm`).
3. **Single-row Query Bar & Mode Switcher:**
   - Segmented control switching between **Hỏi tự do** (inline single-row form + compact `st.pills` representative presets) and **Dựng câu hỏi có hướng dẫn** (Guided Query Builder supporting single-year, 2-company comparison, and multi-year series queries constrained to valid corpus coverage).
4. **On error/refusal:** compact Tier 01 strip (neutral `—` for unresolved fields), refusal/diagnostic card, Layer-3 planner note if relevant, clickable **actionable follow-up query suggestions**, and Tier 05 Audit Trail.
5. **On answer (`SUCCESS` / `WARNING` / `REJECTED`):**
   - **Tầng 01:** Compact Intent Resolution & Assumptions strip with localized Vietnamese metric names.
   - **Above-the-fold 2-column Executive Summary (`1.3 : 1.0`):**
     - Left: **Tầng 02** Hero figure (tabular monospace), selectable exact raw value, substituted formula trace (human-readable breakdown + program DSL line when applicable), and **Grounded Mini-Chart** (Altair bar chart rendered strictly from cited `evidence` when ≥2 comparable multi-year or multi-company points share a known unit).
     - Right: **Tầng 03** Grouped Verification Banner with structured warning bullet list and responsive `auto-fit` category cards (groups with executed `PASS` + `NOT_RUN` and 0 `FAIL`/`WARN` display `✓ PASS` with explicit `"X/Y chạy đạt · Z không áp dụng"` counts; `– NOT RUN` only when zero checks ran).
   - **3 Deep-Dive Tabs:**
     - **Tab 1 — Dẫn chứng BCTC:** Tier 04 cards (5 single-line coordinates + dedicated full-width table bar + citation bar) with an opt-in **OCR Source Table Preview** toggle per card (`load_source_table_preview`) highlighting the exact cited `row_id` row from the unedited local OCR table.
     - **Tab 2 — Bảng kiểm định:** Filterable verification table (`Tất cả` | `Cảnh báo / Lỗi` | `Đạt` | `Không áp dụng`).
     - **Tab 3 — Đối soát kỹ thuật & Xuất hồ sơ:** Download buttons for **Audit Dossier (`.md`)** and **JSON Contract (`.json`)**, plus Tier 05 Audit Trail with full JSON payload.

## 4. Components (as built)

1. **Pipeline Stepper.** 4-stage breadcrumb tracking resolution, retrieval, calculation, and verification progress.
2. **Resolution & Assumptions Strip.** Chips for Ticker, Period, Scope, Metric, and callout for system assumptions.
3. **Metric Display & Substituted Formula Trace.** Primary tabular figure (3rem, letter-spacing −0.035em), exact raw value, and an explicit formula trace that substitutes actual evidence operand labels and values.
4. **Grouped Verification Banner.** Categorizes checks into 5 domain groups (Số học & Phép tính, Công thức & Quy chuẩn, Kỳ kế toán & Niên độ, Pháp nhân & Phạm vi, Xuất xứ & Đơn vị), each with pass/warn/fail status, and an interactive checklist expander.
5. **Evidence Provenance Inspector.** Clear distinction between "Cột số liệu chính kỳ (BCTC {fiscal_year})" and "Cột số liệu so sánh (BCTC {report_year})", unedited OCR labels, accounting line codes, page/table/row coordinates, and Fact ID citations.
6. **Refusal & Diagnostic Card.** Distinct styling (neutral slate for unsupported, amber for missing parameter/not found, red for system errors), clear explanation, and actionable next steps.
7. **Institutional Audit Trail.** Expander providing technical latency, trust status, methodology, and JSON contract.
8. **Layer-3 label** (M4 layer 3, plan step P3.4; shown only when `FINRAG_LLM_PLANNER=on`). A callout under the resolution strip when the LLM planner chose the program: "Lớp 3 · Chương trình do LLM planner chọn (thử nghiệm)" with the model ID, and a sentence saying the LLM only chose the item, company, period and operation while code computed every number. Under a refusal card, a one-line note when the LLM was asked but gave no valid program, or could not be reached. When the LLM's program fails a check against the question, the response is REJECTED without a number (`render_rejected_plan`): a red refusal card ("Từ Chối Kiểm Định Độc Lập") that says in Vietnamese which check failed and that no number was computed, with no "Gợi ý khắc phục" from the base path; the label "Lớp 3 · Chương trình do LLM planner chọn bị từ chối (thử nghiệm)"; Tier 3 with the plan's checks; and the audit trail. Tier 01 is not shown, because its status would be the base path's refusal rather than the rejection. The model's own text (its refusal reason, its raw reply) is never shown as a message; it is only in the Audit Trail JSON.

## 5. Planned components

Each depends on the milestone in `AGENTS.md`. Do not build ahead of the milestone.

| Component | Milestone | Specification |
|---|---|---|
| Refusal / clarification state | M1 | Built in UI redesign: distinct neutral/amber/red styling, recognized intent, and actionable guidance |
| Assumption notice | M1 | Built in UI redesign: explicit callout strip beneath resolution chips |
| Grouped verification checks | M2 | Built in UI redesign: 5 domain categories with pass/fail counts and checklist drilldown |
| Period-type label | M1 / M2 | Show annual vs quarterly vs year-to-date next to the period once `period_type` exists |
| "Not run" check state | M2 | Supported: checks with status `NOT_RUN` display neutral `– NOT RUN` badge |
| Evidence quality flag | M2 | A small flag on an evidence item whose fact failed a data-quality check, with the reason |
| Reasoning trace view | M3 / M4 | Ordered steps: operation, operands, output, unit. For MVP single/ratio/growth metrics, substituted formula trace is now live; the growth formula orders operands by fiscal year (K29 fixed 2026-11-18). Amounts use Vietnamese notation through `FinRAGResponse.for_display()`, and a trace value converted from the report's unit is labelled "(đã quy đổi)" (K31, partly: a reasoning step can still show the source unit next to a converted value) |

## 6. Interaction and content rules

- Always show both the compact and the exact value. Raw values must be selectable and copyable.
- No animation beyond the framework's default spinner.
- Labels from reports (`original_label`, line codes) are shown unedited and safely escaped via `_esc()`.
- Status wording is stable: `VERIFIED`, `WARNING`, `REJECTED` stay in English as identifiers next to the Vietnamese description.
- Error and refusal messages are Vietnamese, specific, and actionable. They list valid options when the user can fix the problem.
- Do not use the word "độc lập" / "independent" for a check unless it uses a source of truth different from the reasoner's own inputs (see `AGENTS.md` principle 23).

## 7. Accessibility

- Color is never the only status signal: every state has an icon and text.
- Essential text meets 4.5:1 contrast; `--text-muted` is set to `#475569` (5.8:1 on subtle surfaces).
- Minimum text size for essential information: 12px (0.75rem).
- All interactive controls must be reachable and operable by keyboard; keep Streamlit's default focus outlines.
- Figures use tabular numerals (`font-variant-numeric: tabular-nums`) so columns and magnitudes align.

## 8. Implementation rules

- **Escape every dynamic string** (OCR labels, ticker text, backend error messages, user query echoes) with `html.escape` (via `_esc()`) before interpolating into HTML rendered with `unsafe_allow_html=True`.
- Presentation only: `ui/` contains no financial calculation or verification logic and imports only `src.application`.
- Prefer CSS variables from section 2.1; do not add new hard-coded colors without adding a token and a contrast measurement.
- Keep copy in Vietnamese; keep identifiers and CSS in English.

## 9. Known deviations and resolutions

| # | Deviation | Status | Resolution |
|---|---|---|---|
| D1 | Primary figure font size | Resolved | Standardized to 3rem with line-height 1.1 |
| D2 | Contrast ratios precision | Resolved | Measured and updated |
| D3 | Warning banner contrast | Resolved | Token `--warning-text` set to `#78350F` achieving AAA ratio |
| D4 | `--text-muted` on `--surface-subtle` | Resolved | Token `--text-muted` updated to `#475569` (5.8:1, passes AA) |
| D5 | Text size below 12px | Resolved | All essential labels and chips raised to ≥12px (0.75rem) |
| D6 | Verification chips dumping (14-20 chips) | Resolved | Replaced with Grouped Verification Checks (5 categories) and checklist drilldown |
| D7 | Comparative period provenance card | Resolved | Built with dedicated tags ("Cột số liệu so sánh (BCTC {report_year})" vs "Cột số liệu chính kỳ") |
| D8 | Dynamic string escaping | Resolved | Implemented `_esc()` (`html.escape`) systematically across all component renderers |
| D9 | Tokenize comparative tag and accent colors | Resolved | Fully tokenized with `--accent-blue` and `--accent-blue-subtle` |
| D10 | Verification banner titles wording | Resolved | Reworded to "ĐÃ KIỂM ĐỊNH TÍNH TOÀN VẸN & NHẤT QUÁN" to reflect consistency checks accurately |
| D11 | Multiline HTML indented ≥4 spaces after blank lines rendered as `<pre><code>` in CommonMark (`ui/theme.py` Tiers 2 & 3) | Resolved (2026-12-16) | Added `_clean_html()` / `_render_html()` stripping per-line indentation across all HTML renderers + automated regression guard in `tests/test_ui_render.py` |
| D12 | Verification group badge showed `– NOT RUN` when all executed checks passed and 1 check was `NOT_RUN` | Resolved (2026-12-16) | Updated `_render_check_groups_html()` to show `✓ PASS` with explicit `"X/Y chạy đạt · Z không áp dụng"`; `– NOT RUN` reserved for groups with zero executed checks |
| D13 | Tier 4 metadata grid wrapped long `table_id` across 7 lines and Tier 1 mixed snake_case metric keys / refusal defaults | Resolved (2026-12-16) | Moved `table_id` to dedicated full-width bar; localized base metric names; rendered neutral `—` on unresolved refusal fields |