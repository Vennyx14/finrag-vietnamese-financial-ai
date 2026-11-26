# Benchmark corrections

`data/benchmark/` is gitignored, so changes to it are recorded here.

## 2026-11-02: `retrieval_quality.jsonl` (K23)

Approved by the project owner. Each `gold_fact_id` below pointed at a section number or note number instead of an amount. The replacement is the amount cell on the same row, confirmed on the raw OCR page. Questions, tickers, years, and line codes did not change.

| Old fact ID | Old value | New fact ID | New value |
|---|---:|---|---:|
| `PVT_financial_statements_2023_consolidated_p10_t0_r14_c0` | 13 | `PVT_financial_statements_2023_consolidated_p10_t0_r14_c4` | 202,428,322,925 |
| `FPT_financial_statements_2018_consolidated_p10_t0_r7_c0` | 7 | `FPT_financial_statements_2018_consolidated_p10_t0_r7_c4` | 361,046,565,710 |
| `HT1_financial_statements_2022_consolidated_p11_t0_r7_c0` | 7 | `HT1_financial_statements_2022_consolidated_p11_t0_r7_c4` | 143,197,823,234 |
| `FOX_financial_statements_2020_consolidated_p9_t0_r7_c0` | 7 | `FOX_financial_statements_2020_consolidated_p9_t0_r7_c4` | 255,671,428,972 |
| `DLG_financial_statements_2019_consolidated_p12_t0_r16_c0` | 15 | `DLG_financial_statements_2019_consolidated_p12_t0_r16_c4` | 38,419,579,975 |
| `OGC_financial_statements_2016_consolidated_p12_t0_r4_c2` | 29 | `OGC_financial_statements_2016_consolidated_p12_t0_r4_c3` | 1,170,773,930,024 |
| `BSR_financial_statements_2022_consolidated_p9_t0_r3_c0` | 3 | `BSR_financial_statements_2022_consolidated_p9_t0_r3_c4` | 167,123,712,786,024 |

Not changed:

- `POW_financial_statements_2022_consolidated_p10_t0_r2_c0`: the report leaves this line blank, so no amount cell exists. The row is correct.
- `ACV_financial_statements_2015_consolidated_p67_t0_r2_c4`: this is a real figure from the before-adjustment column.

## 2026-11-10: `data/processed/gold_drafts/silver_v2.jsonl`, four post-hoc numeric answers (P3.7 follow-up)

Approved by the project owner on 2026-11-10 for exactly these four labels. The silver file is gitignored, so the change is recorded here. SHA-256 of the file before: `f147b47a821639afee8d5d65290c321fb9f4d67bc6b93e92fa2224137cfb7f79`; after: `709440e38b5c9abba6fb12cd78e6b700a5eb3ebc7cadd18d51ea86857e763d90`. The other 144 lines are byte for byte unchanged.

Why: each label said `REFUSE_UNSUPPORTED` with no value ("Ngoài 8 chỉ tiêu, hoặc nhiều kỳ, hoặc nhiều công ty"), which recorded what the system could do when the label was made. With layer 3 on, the system answers these questions, and the scorer counts any answer to a refusal label without a value as an over-answer inside `verified_wrong` (`docs/m4_layer_3_report.md`). A value lets the scorer judge the answer instead.

How: each operand was read from the raw OCR page and the answer computed with `Decimal` by a script that imports nothing from `src/` (not FinRAG's executor or calculator), with at least one independent cross-check per operand. **The labeller (an agent, `claude-opus-5-5`) had already seen the layer-3 answers in the report, so these are post-hoc labels for regression only, not independent accuracy labels. No person verified them.**

What changed in each of the four records: `gold_value`, `gold_value_exact`, `gold_unit`, `operands` (page, row, full row cells, column, raw cell, unit evidence), `calculation`, `cross_check`, `answer_kind`, `value_labelled` → true, `ground_truth_status` NOT_LABELLED → ANSWERABLE, `review_status` llm_prefilled → `llm_labelled_post_hoc`, and new fields `label_origin` = `post_hoc_after_system_answer_2026-11-10`, `labelled_on`, `changes_2026_11_10`; the note keeps the previous note. `expected_system_behavior` stays `REFUSE_UNSUPPORTED` (it records past capability; the scorer then judges an answer by the value, as for `CAND_005`), so the score with layer 3 off is unchanged. Tolerances unchanged (rel 1e-4, abs 1e-6). Because `review_status` is `llm_labelled_post_hoc`, these labels are not counted among the 42 numeric labels frozen before M4.

| Label (question) | Question (paraphrased) | Source rows read | Value | Convention chosen |
|---|---|---|---|---|
| `SV1_0605` (605) | NLG growth of short-term customer advances, end 2023 to end 2024, in % | NLG 2024 consolidated p10, balance sheet line 312 "Người mua trả tiền trước ngắn hạn": 3.023.679.812.978 (Số cuối năm) and 3.814.598.243.120 (Số đầu năm); unit "VND" under the title. Cross-checks: the 2023 report p11 closing column holds the same 3.814.598.243.120; line 310 equals the sum of its items in both columns | −20.733990311260 % | Consolidated (no scope named); growth = (end 2024 / end 2023 − 1) × 100 |
| `SV1_0608` (608) | MML increase of the net book value of total tangible fixed assets, end 2018 to end 2023, in million đồng | MML 2023 consolidated p8 line 221: 4.586.203.559.381 (31/12/2023 VND); MML 2018 consolidated p7 line 221: 2.536.850.624.080 (31/12/2018 VND). Cross-checks: 221 = 222 + 223 on both pages; the "Tổng" column of the note's "Giá trị còn lại / Số dư cuối năm" row (2018 p30, 2023 p36) equals line 221; the next reports' opening columns match | 2,049,352.935301 million VND | Consolidated; "tăng" = end 2023 minus end 2018; the finance-leased line 224 (2023 only, a separate note) is not added (with it: 2,360,236.926897). The 2018 report names the company Masan Nutri-Science (same ticker and entity) |
| `SV1_0822` (822) | ASM (parent) year with the highest other income among 2016, 2021, 2022, 2024 | ASM separate income statements, line 31 "Thu nhập khác", current-year column: 2016 p11 3.188.673.987; 2021 p12 180.044.077.757; 2022 p13 3.734.568.921; 2024 p14 2.401.123.931 (VND). Cross-checks: each equals the next report's prior-year column; line 40 = 31 − 32 on each page | 2021 (`gold_value` 180,044,077,757 VND; year in `gold_answer_text`) | Separate ("công ty mẹ"). As in `SV1_0842`, `gold_value` is the winning amount because the scorer compares numbers only; the scorer therefore cannot see a wrong year attached to the right amount |
| `SV1_0988` (988) | SJG highest basic EPS among 2019, 2021, 2022, 2023, in đồng per share | SJG consolidated income statements, line 70 "Lãi cơ bản trên cổ phiếu", each year from the latest report that shows it: 2019 = 350 (2020 report p14); 2021 = 796 (2022 report p14); 2022 = 3.349 (2023 report p15); 2023 = 944 (2024 report p14). First reported: 350, 804, 3.375, 960. The 2022–2024 notes say the prior-year EPS was recalculated after deducting the bonus and welfare fund | 3,349 (2022), per share | Consolidated; latest report wins (owner policy K22). The highest year is 2022 under both readings; the first-reported 3,375 is not accepted by this label. `gold_unit` is "VND" because the scorer has no per-share unit (K39); `answer_kind` says per share |

Backup of the file before the change: the agent's scratchpad copy `silver_v2.backup_before_2026-11-10.jsonl` (path in the P3.7 follow-up report). Silver v1 (`silver_v1.jsonl`) was not changed.

## 2026-11-10: `data/processed/gold_drafts/silver_v2.jsonl`, `SV1_0988` accepts both readings (owner decision D)

Approved by the project owner on 2026-11-10 for this one label, before plan step P4. SHA-256 of the file before: `709440e38b5c9abba6fb12cd78e6b700a5eb3ebc7cadd18d51ea86857e763d90`; after: `15b7629ce100f09d04e2a545066ea7c1761effe1d50487c84bc3e1efa5d2460c`. The other 147 lines are byte for byte unchanged.

Why: question 988 asks which value SJG "ghi nhận" (recorded) as its highest basic EPS among 2019, 2021, 2022 and 2023. The highest year is 2022 under both readings, but 2022's EPS was restated in the 2023 report: 3,349 đồng per share as restated (the latest-report rule, K22, and the current label value) and 3,375 as first reported in the 2022 report (p14). "Ghi nhận" can mean either, so the owner accepted both.

What changed: `ground_truth_status` ANSWERABLE → AMBIGUOUS; `alternatives` {} → `{"FIRST_REPORTED_2022": "3375"}`; in the note, the clause "which this label does not accept" now says both are accepted since this decision. `gold_value` (3349), `gold_value_exact`, `gold_unit`, operands, tolerances (rel 1e-4, abs 1e-6), `review_status` (`llm_labelled_post_hoc`) and `expected_system_behavior` are unchanged. This uses the scorer's existing mechanism (`accepted_values` in `scripts/evaluate_silver.py` adds the alternatives of an AMBIGUOUS label); the scorer was not changed. The label is still post-hoc and not among the 42 frozen labels. No person verified it.

Backup of the file before the change: the agent's scratchpad copy `silver_v2.before_2026-11-10.jsonl` (path in the fix-step report before P4).

## 2026-11-14: `data/processed/gold_drafts/silver_v2.jsonl`, `SV1_0795` post-hoc value and `SV1_0857` refusal category (P4.3)

Approved by the project owner on 2026-11-14 for exactly these two labels, after the first review of plan step P4.3. SHA-256 of the file before: `15b7629ce100f09d04e2a545066ea7c1761effe1d50487c84bc3e1efa5d2460c`; after: `27eb3ef62e3bf532eeea6d70f38b00134861fe8d7b59a9a1fc15b15d3ea7f5a5`. The other 146 lines are byte for byte unchanged. The scorer (`scripts/evaluate_silver.py`) was not changed.

Why: both labels said `REFUSE_UNSUPPORTED` with the note "Ngoài 8 chỉ tiêu, hoặc nhiều kỳ, hoặc nhiều công ty", which recorded what the system could do when the labels were made. With the P4.3 catalog lines, question 795 is answered (so the scorer counted it as an over-answer inside `verified_wrong`), and question 857 is refused for missing data (`DATA_NOT_FOUND`) rather than as unsupported. Question 617 (growth of GAS's total resources) was not relabelled: after the line-440 identity check of the same step it is rejected (`VERIFICATION_REJECTED`): GAS's 2015 consolidated line 440 (p9, 56.746.605.287.240) equals neither line 270 nor 300 + 400 (both 56.714.606.287.288). The scorer marks that as `WRONG_REFUSAL`, because this label expects the refusal category of an unsupported item; it is a refusal, not a wrong answer, and `verified_wrong` does not count it. The owner's instruction was not to relabel 617 in that case.

`SV1_0795` (795: by how much GAS's short-term prepaid expenses exceed POW's at the end of 2019, separate statements, in tỷ đồng):

- How: each operand was read from the raw OCR page with `show_source.py`, and the answer computed with `Decimal` by a script that imports nothing from `src/`. **The labeller (an agent, `claude-opus-5-5`) had already seen the system's answer, so this is a post-hoc label for regression only, not an independent accuracy label.** No person verified it.
- GAS: 2019 separate report p8, balance sheet line 151 "Chi phí trả trước ngắn hạn", column "Số cuối năm", 50.699.483.380, unit "Đơn vị: VND". Cross-check: the 2020 separate report p7 repeats it in the opening column.
- POW: 2020 separate report p8, line 151 "Chỉ phí trả trước ngắn hạn", column "Số đầu năm (Trình bày lại)", 26.536.604.444, unit VND. This is the restated end-2019 figure; the 2020 report's restatement note (p15) shows 24.968.201.119 before adjustment + 1.568.403.325 adjustment = 26.536.604.444, and 24.968.201.119 is the figure first reported in the 2019 separate report p8.
- Value: 50.699.483.380 − 26.536.604.444 = 24.162.878.936 VND = 24.162878936 tỷ đồng (latest-report policy, K22). With the first-reported POW figure the answer would be 25.731282261 tỷ đồng; that reading is **not** accepted by this label (no `alternatives`) unless the owner decides so, as was done for `SV1_0988`.
- What changed: `gold_value` None → 24.162878936, `gold_value_exact` "24.162878936", `gold_unit` None → "tỷ đồng", `value_labelled` False → True, `ground_truth_status` NOT_LABELLED → ANSWERABLE, `review_status` llm_prefilled → llm_labelled_post_hoc, `operands` (page, table, row, row cells, column, raw cell, unit evidence), `calculation`, `cross_check`, `answer_kind`, `evidence_confidence` HAI_NGUON, `label_origin` = `post_hoc_after_system_answer_2026-11-14`, `labelled_on`, note. `expected_system_behavior` stays `REFUSE_UNSUPPORTED`, as for the four labels of 2026-11-10: the scorer compares an answer with a labelled value, whatever that field says.

`SV1_0857` (857: EIB's highest year-end bonus and welfare fund, 2016 to 2018): EIB is a bank with no facts in the corpus (K17). `expected_system_behavior` REFUSE_UNSUPPORTED → REFUSE_INSUFFICIENT_EVIDENCE, the scorer's existing category that accepts both `USER_INPUT_ERROR` and `DATA_NOT_FOUND`. No value, operands or tolerance changed.

Backup of the file before the change: the agent's scratchpad copy `silver_v2.before_2026-11-14.jsonl` (path in the P4.3 review-round-1 report).

## 2026-11-17: `data/processed/gold_drafts/silver_v2.jsonl`, `SV1_0663` post-hoc value (P4.5)

Approved by the project owner on 2026-11-17 for exactly this one label, after the first regression run of plan step P4.5. SHA-256 of the file before: `27eb3ef62e3bf532eeea6d70f38b00134861fe8d7b59a9a1fc15b15d3ea7f5a5`; after: `3c6ec0aba3325e87b7f3b930546550ab247763480fa30ad9841b32d766111741`. The other 147 lines are byte for byte unchanged. The scorer (`scripts/evaluate_silver.py`) was not changed.

Why: the label said `REFUSE_UNSUPPORTED` ("Ngoài 8 chỉ tiêu, hoặc nhiều kỳ, hoặc nhiều công ty"), which recorded what the system could do when it was made. P4.5 adds the item "nợ vay" (line 320 + line 338), so question 663 is now answered (36,76%, WARNING) and the scorer counted it as an over-answer inside `verified_wrong` (silver 146/148, `verified_wrong` 1).

`SV1_0663` (663: borrowings to total assets of HAG, separate statements, end of 2022, in percent):

- How: each operand was read from the raw OCR page with `show_source.py`, and the answer computed with `Decimal` by a script that imports nothing from `src/`. **The labeller (an agent) had already seen the system's answer, so this is a post-hoc label for regression only, not an independent accuracy label.** No person verified it.
- HAG 2022 separate report, balance sheet "BẢNG CÂN ĐỐI KẾ TOÁN TỔNG HỢP", unit "Ngàn VND", column "Số cuối năm": p11 line 320 "Vay ngắn hạn" 1.958.725.949; p11 line 338 "Vay dài hạn" 3.581.600.405; p10 line 270 "TỔNG CỘNG TÀI SẢN" 15.071.487.424.
- Value: (1.958.725.949 + 3.581.600.405) ÷ 15.071.487.424 × 100 = 36,76031567513054 percent (unit `percentage`).
- Cross-check: line 270 = line 440 = 15.071.487.424, and line 300 + line 400 = 9.056.081.842 + 6.015.405.582 = 15.071.487.424. This confirms the total assets figure, not the two borrowing lines. Borrowings rest on the face statement only; note 20 was not read, so the label does not say whether other lines hold borrowings.
- What changed: `gold_value` None → 36.76031567513054, `gold_value_exact`, `gold_unit` None → "percentage", `value_labelled` False → True, `ground_truth_status` NOT_LABELLED → ANSWERABLE, `review_status` llm_prefilled → llm_labelled_post_hoc, `operands`, `calculation`, `cross_check`, `answer_kind`, `evidence_confidence` MOT_NGUON, `label_origin` = `post_hoc_after_system_answer_2026-11-17`, `labelled_on`, note. `expected_system_behavior` stays `REFUSE_UNSUPPORTED`, as for `SV1_0795`.
- Result after the change: silver v2 147/148, `verified_wrong` 0 (the one miss is still question 617).

Backup of the file before the change: the agent's scratchpad copy `silver_v2.before_2026-11-17.jsonl` (`C:\Users\admin\AppData\Local\Temp\claude\b6d150d200f5e252\9294cde4-6d29-4d78-a1a2-d6072548ab48\scratchpad\`).

## 2026-11-26: `data/processed/gold_drafts/silver_v2.jsonl`, post-hoc values for 11 bank labels (bank phase 2)

Approved by the project owner on 2026-11-26 for exactly these 11 labels, after the first regression run of bank phase 2 (branch `banks-answer`). SHA-256 of the file before: `3c6ec0aba3325e87b7f3b930546550ab247763480fa30ad9841b32d766111741`; after: `75c06b6746d171b004085423afc84866dd6e95eb9670d27dd6994dcfe066ef24`. The other 137 lines are byte for byte unchanged. The scorer (`scripts/evaluate_silver.py`) was not changed.

Why: these labels were written when the 22 credit institutions had no facts (K17). They expected a refusal and had no value ("Ngân hàng: không có dữ kiện trong parquet."), which recorded what the system could do at the time. The owner put bank statements in scope on 2026-11-19 and approved the ten phase-2 items and wordings on 2026-11-22. With bank phase 2 these questions are answered, so the scorer counted them as over-answers inside `verified_wrong` (silver 136/148, `verified_wrong` 11).

How: each operand was read from the raw OCR page with the `finrag-source-reading` script `show_source.py` (page, table, row, column header, raw cell, unit text). Answers were computed with `Decimal` by a script that imports nothing from `src/`. Values follow the latest-report policy (K22). Every operand below agrees with the first-reported figure, where an earlier report exists. **The labeller (an agent, `claude-opus-5-5`) had already seen the system's answers, so these are post-hoc labels for regression only, not independent accuracy labels.** No person verified them. Every page value agreed with the system's answer; no mismatch was found.

Values (unit as in the label; the reports are in triệu VND):

- `SV1_0040` (40, VIB profit after tax 2020, consolidated): 4.642.334 triệu đồng. VIB 2021 consolidated p11 row "Lợi nhuận sau thuế", column "2020 Triệu VND". Cross-check: same page 5.803.007 − 1.160.673; the VIB 2020 consolidated report prints the same figure.
- `SV1_0329` (329, ACB profit after tax 2024, separate): 16.085.199 triệu đồng. ACB 2025 separate p10 row XIII, column "Năm 2024 Triệu VND". Cross-check: 20.118.964 − 4.033.765; the 2024 separate report prints the same figure.
- `SV1_0044` (44, STB total assets end 2016, consolidated): 332.023.043 triệu đồng. STB 2017 consolidated p10 row "TỔNG TÀI SẢN", column "Số đầu năm". Cross-check: total resources on p11 is the same; the 2016 report p8 prints the same figure.
- `SV1_0064` (64, STB total assets end 2021, consolidated): 521.117.123 triệu đồng. STB 2022 consolidated p8, column "Số đầu năm". Cross-check: total resources on p9; the 2021 report p8.
- `SV1_0152` (152, SGB total assets end 2023, consolidated): 31.500.625 triệu đồng. SGB 2024 consolidated p9 row "TỔNG TÀI SẢN CÓ", column "31/12/2023", unit "Triệu Đồng Việt Nam". Cross-check: the 2023 consolidated report p9.
- `SV1_0220` (220, BID gross customer loans end 2023, separate): 1.740.391.368 triệu đồng. BID 2024 separate p9 row "1. Cho vay khách hàng" under VI, column "31/12/2023". Cross-check: net 1.700.986.316 = 1.740.391.368 − 39.405.052; the 2023 separate report p8.
- `SV1_0242` (242, MBB intangible fixed assets end 2021, separate): 1.017.134 triệu đồng. MBB 2022 separate (`_1` copy) p10 row "Tài sản cố định vô hình", column "31/12/2021". Cross-check: the 2021 separate report.
- `SV1_0235` (235, HDB loan loss provision end 2018, consolidated): 1.339.925 triệu đồng, by size. HDB 2018 consolidated p8 row "Dự phòng rủi ro cho vay khách hàng", printed "(1.339.925)", column "Số cuối năm". Cross-check: 123.131.648 − 1.339.925 = 121.791.723 on the same page. This is one report only.
- `SV1_0694` (694, SGB total liabilities to total assets end 2015, separate): 81,53201278754366 %. SGB 2016 separate: p10 "TỔNG NỢ PHẢI TRẢ" 14.968.812 and p9 "TỔNG TÀI SẢN CÓ" 18.359.429, column "31/12/2015". Cross-check: the 2015 separate report p3 and p4.
- `SV1_0875` (875, STB mean total assets 2016, 2017, 2022 and 2025, separate): 547,26316925 nghìn tỷ đồng. The operands are 329.187.491 (2017 report p10), 364.016.293 (2018 report p8), 587.216.341 (2023 report p9) and 908.632.552 (2025 report p7). Cross-check: the first reports print the same figures.
- `SV1_0693` (693, VCB intangible to fixed assets end 2025, separate): 31,38562210925876 %. VCB 2025 separate p8: "Tài sản cố định vô hình" 2.504.438 and "Tài sản cố định" 7.979.571. Cross-check: 5.475.133 + 2.504.438 = 7.979.571 on the same page. This is one report only.

What changed in each record: `gold_value`, `gold_value_exact`, `gold_unit`, `value_labelled` False → True, `ground_truth_status` → ANSWERABLE, `review_status` llm_prefilled → llm_labelled_post_hoc, `operands`, `calculation`, `cross_check`, `answer_kind`, `evidence_confidence` (HAI_NGUON, or MOT_NGUON for 235 and 693), `label_origin` = `post_hoc_after_system_answer_2026-11-26`, `labelled_on`, and the note (the previous note is kept inside it). `expected_system_behavior` is unchanged, as for `SV1_0663` and `SV1_0795`.

- Result after the change: silver v2 147/148, `verified_wrong` 0 (the one miss is still question 617).

Backup of the file before the change: the agent's scratchpad copy `silver_v2.before_2026-11-26.jsonl` (`C:\Users\admin\AppData\Local\Temp\claude\b6d150d200f5e252\89430123-a074-4702-a792-120113f59ba4\scratchpad\`).
