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

#### Phạm vi

Thực hiện trong clone `E:\Project\finrag-clones\k-scope-fix` trên nhánh `codex/k-scope-fix`, từ `f26bac0` (commit mở task trên `a4c0c62`). Dùng Python 3.11.9 tại đường dẫn chỉ định ở đầu file. Đã xác nhận 766 ID duy nhất khớp chính xác danh sách phát triển đã đóng băng, SHA-256 `1ac90b733499642817a34bc63326d7ab932b79a8ca77de69a4d0ff72fb5721d6`, đủ đầu vào tích hợp và 148 ca Silver v2. Dùng Parquet đã được `k-ingest` dựng lại và sao chép sẵn trong clone. Layer 3 tắt trong mọi phép đo ứng dụng.

#### 1. K52(d) — Đẳng thức mã 260 theo mẫu báo cáo

- Câu “Chi phí trả trước dài hạn của VGT riêng cuối năm 2017” tái hiện `WARNING` với `program_balance_identity_260` là `NOT_RUN`. OCR và Parquet của VGT 2017 riêng, `p8_t0 c3`, cho đúng `99.127.522.677 = 99.101.522.677 + 26.000.000 VND` ở các mã 260, 261 và 268. Đây là giá trị chính xác của các số được ghi làm tròn ở phần giao việc. Cột thiếu mã 262 và 263. Vì vậy, dù hai dòng in trên báo cáo cộng khớp, chính sách đòi đủ dòng vẫn tạo cảnh báo. Câu 841 hỏi năm có giá trị lớn nhất qua năm kỳ, gồm cột 2017 này.
- `src/financial/program/verifier.py` dùng `261 + 262 + 263 + 268` cho bảng riêng đã xác định là B01-DN và thêm 269 cho B01-DN/HN hợp nhất. Nếu bảng riêng vẫn in mã 269 và câu hỏi chọn dòng đó, đẳng thức trả `NOT_RUN` vì tổng B01-DN không chứa toán hạng đang được kiểm tra. Quy tắc thiếu dòng thuộc mẫu vẫn là `NOT_RUN` kèm cảnh báo.
- Trong `tests/test_catalog_p4_3.py`, `test_other_long_term_assets_uses_the_report_form` ban đầu có 3 ca lỗi và 3 ca đạt. Mã 261 và 262 riêng thiếu 269 từng bị `NOT_RUN`; phép kiểm toán hạng 269 trên bảng riêng từng trả `FAIL`. Sau sửa, cả 6 ca đạt, gồm hợp nhất đủ và thiếu 269 cùng ca riêng thiếu 262. Nhóm `-k 'subtotal or other_long_term_assets'` có 15 đạt.

Đối chiếu mã dòng của bảng đầu tiên trên các trang OCR cho cả hai mẫu. Các ví dụ có tên mẫu và dẫn Thông tư 200 trên trang, trừ các ô ghi dấu `*`. Các ô này dùng trang SJG 2022 in `B01-DN/HN` và đủ mã dòng, nhưng tiêu đề OCR thiếu `200/2014`. Dò toàn bộ OCR cục bộ với điều kiện đủ mã, tên mẫu và `200/2014` trên cùng trang chưa tìm thêm ví dụ hợp nhất cho năm nhóm đánh dấu. Kết quả cho biết các dòng có mặt trong bản in, chưa xác minh văn bản mẫu gốc ngoài kho cục bộ.

| Mã tổng | B01-DN riêng | B01-DN/HN hợp nhất | Đối chiếu |
| --- | --- | --- | --- |
| 130 | 131–137 và 139. SJG 2023, tr. 11 | 131–137 và 139. SJG 2022, tr. 10 `*` | Cùng tập mã con quan sát được |
| 150 | 151–155. SJG 2023, tr. 11 | 151–155. SJG 2022, tr. 10 `*` | Cùng tập mã con quan sát được |
| 210 | 211–216 và 219. SJG 2023, tr. 12 | 211–216 và 219. SJG 2022, tr. 10 `*` | Cùng tập mã con quan sát được |
| 230 | 231 và 232. DLG 2015, tr. 8 | 231 và 232. FIT 2016, tr. 5 | Cùng hai mã con |
| 240 | 241 và 242. QNS 2016, tr. 9 | 241 và 242. FIT 2016, tr. 5 | Cùng hai mã con |
| 250 | 251–255. DNH 2016, tr. 7 | 251–255. MSN 2015, tr. 7 | Cùng tập mã con |
| 260 | 261, 262, 263, 268. DPM 2017, tr. 7 | 261, 262, 263, 268, 269. SJG 2022, tr. 11 `*` | Thêm 269 trên mẫu hợp nhất. SJG 2022 riêng tr. 11 cũng in 269 với số 0 |
| 310 | 311–324. SJG 2023, tr. 13 | 311–324. SJG 2022, tr. 12 `*` | Cùng tập mã con quan sát được |

#### 2. K49 — Cụm từ dễ nhầm với lợi nhuận sau thuế

Năm câu FPT 2024 trong task đều từng trả `SUCCESS` với 9.427.422.530.444 VND. Hai họ cụm sinh trong `LOOKALIKE_ITEM_NAMES` của `src/financial/resolution.py` mở rộng từ các cụm cũ. Họ thứ nhất kết hợp `từ` hoặc `trong` với `công ty liên doanh` hoặc `công ty liên kết`. Họ thứ hai kết hợp `trả`, `chia`, `phân phối` (có hoặc không có `đã`) với `cho chủ sở hữu` hoặc `cho cổ đông`. Cả năm câu qua `ask` nay là `ERROR/USER_INPUT_ERROR` và không trả số. Trong `tests/test_resolution.py`, lượt đầu có 5 lỗi và 10 đạt. Sau sửa có 40 đạt với nhóm look-alike, các câu đối chứng và kiểm tra trùng tên catalog. Cách xử lý “lợi nhuận sau thuế”, “lợi nhuận thuần” và “lợi nhuận sau thuế của cổ đông công ty mẹ” được kiểm tra cùng lúc.

Dò từng cụm sinh bằng đúng phép so khớp của resolver, sau khi hạ chữ thường và gộp khoảng trắng trên 766 câu phát triển. Mỗi tổ hợp trong 4 cụm công ty liên doanh/liên kết và 12 cụm phân phối đều có 0 ID khớp. K49 vẫn `PARTLY`.

#### 3. K53 — Dự báo, khuyến nghị và chỉ tiêu kế hoạch

Trước khi sửa, hai câu “Ước lượng lợi nhuận sau thuế FPT năm 2025” và “Triển vọng doanh thu FPT năm 2025” trả `SUCCESS` lần lượt với 11.232.339.450.734 và 70.112.825.100.710 VND. Ba câu đánh giá đầu tư trong task trả `WARNING` với ROE 26,39%. Câu “Doanh thu kế hoạch của FPT năm 2025” trả `SUCCESS` với 70.112.825.100.710 VND đã ghi nhận. Sau sửa, cả sáu là `ERROR/USER_INPUT_ERROR`. `OUT_OF_SCOPE_REQUESTS` trong `src/financial/resolution.py` trả lý do tiếng Việt theo nhóm. Cụm `rót vốn` được xét trong cách hỏi khuyến nghị. Chỉ tiêu kế hoạch có lý do riêng, dùng tên chỉ tiêu từ catalog và các cách gọi thông dụng. Các câu hỏi số đã ghi nhận có “thực hiện kế hoạch doanh thu”, “đã rót vốn”, “ước tính kế toán” hoặc “định giá lại” qua các ca đối chứng.

Trong `tests/test_llm_planner.py`, nhóm `-k 'out_of_scope_requests_end or reported_figures_stay'` có 12 lỗi mới và 15 ca đạt trước khi sửa mã. Các test mới kiểm tra từ chối trước cả hai bộ lập chương trình bằng provider giả, với lý do tương ứng và không trả số. Sau sửa, `tests/test_llm_planner.py` và `tests/test_resolution.py` có 250 đạt.

| Cụm đã dò trên 766 câu | Kết quả |
| --- | --- |
| `ước lượng`, `triển vọng`, `có nên`, `đáng mua`, `đáng đầu tư`, `rót vốn`, `cổ phiếu tốt` | Từng cụm có 0 ID |
| `<chỉ tiêu> kế hoạch`, `kế hoạch <chỉ tiêu>`, `chỉ tiêu kế hoạch`, `mục tiêu <chỉ tiêu>` | Từng dạng có 0 ID. Dò riêng `kế hoạch` và `mục tiêu` cũng có 0 ID |
| `ước tính` ngoài “ước tính kế toán”, và `sẽ` | Hai cách hỏi đã có từ `codex/k-scope`. ID 424 và 428 lần lượt khớp, cả hai `ERROR → ERROR` với cùng lý do trong lượt trước/sau của task này |

K53 vẫn `PARTLY` vì danh sách cụm từ chỉ bao phủ các cách hỏi nhận diện được.

#### 4. Tác động dự kiến khi bật layer 3

Đây là rà tĩnh diff `b13a3a4..60db9fe`, diff task hiện tại và câu hỏi phát triển. Các kết quả layer 3 bật vẫn cần phép đo của điều phối viên.

| Thay đổi trên `codex/k-scope` | Đường đi khi layer 3 bật và ID cần đối chiếu |
| --- | --- |
| K53 và K51(d) trong `resolution.py`, nhánh trả sớm trong `service.py` | Từ chối dự báo, khuyến nghị, định giá, so sánh ngưỡng và có/không trước cả bộ lập chương trình mẫu lẫn layer 3. K53 có 424 và 428. K51(d) có 380, 408, 413, 414, 419, 434, 435, 464, 471, 474, 481, 485, 486, 488, 498, 541, 544, 546, 550, 555, 561, 562, 566, 567, 577, 823, 855, 913, 932, 949, 963, 965, 966, 983, 990 và 1002. |
| K49 trong `resolution.py` | Ba cụm cũ có thể chuyển từ nhánh cơ sở sang bộ lập chương trình mẫu hoặc cổng layer 3, vì từ chối ở resolver chưa kết thúc toàn bộ yêu cầu. Ba cụm cũ đều có 0 ID khớp. |
| K51(a) trong `grounding.py` | `explicit_diff` và `comparison_amount` làm `llm_plan_formula_cue` trượt cho `argmax`/`argmin` khi câu hỏi còn đòi hỏi mức chênh. Chương trình đó không được chạy. Chưa thấy ID phát triển có cả dạng hỏi lựa chọn và yêu cầu chênh lệch tương ứng. |
| K51(b) trong `planner.py` và `verifier.py` | Bộ lập chương trình mẫu bỏ qua câu có cả cực đại và cực tiểu. Verifier dùng chung đánh `FAIL` nếu vẫn nhận chương trình chỉ chọn một chiều. 418 hỏi chênh lệch cao nhất và thấp nhất, 464 có “ít nhất 10%” và “cao nhất” và bị K51(d) chặn. Chưa thấy câu phát triển hỏi chọn một kết quả bằng cả hai chiều. |
| K51(c) trong `verifier.py` | Chỉ chấp nhận chênh một năm giữa nhãn cột hoặc năm tra cứu và năm được hỏi với số dư đầu năm nêu rõ. Có thể ảnh hưởng chương trình có nhãn hoặc kỳ sai. Các ID đầu năm có năm liền kề trong câu gồm 57, 121, 122, 124, 143, 146, 150, 157 và 617. Chưa đo được khác biệt trạng thái do riêng thay đổi này. |
| K52(a) trong `service.py` | Đổi nội dung `DATA_NOT_FOUND` sang tiếng Việt cho riêng lỗi nhãn công ty liên kết của mã 252. Một số câu có cụm liên quan là 73, 229, 253, 697, 740 và 920. Mục này chỉ có thể chạy qua bộ lập chương trình mẫu vì mã 252 mới không có trong danh sách mục của layer 3. |
| K52(b,c) trong `verifier.py` | Chọn đúng công thức 440 theo bố cục lợi ích cổ đông thiểu số và siết ngưỡng khi hai nguồn tham chiếu đồng thuận. Phép kiểm dùng chung. 617 chạy chương trình dùng 440, giữ `REJECTED` trong báo cáo trước, với hai kiểm tra của toán hạng GAS 2018 từ `WARNING` sang `FAIL`. 157 và 853 có cụm chỉ 440 nhưng thêm yêu cầu khác. |
| K52(d) trong `service.py` và `verifier.py` | Lấy dòng đối chiếu cùng bảng, cột, kỳ và áp dụng tám đẳng thức. Các mục mới không có trong danh sách mục của layer 3. Ba câu 77, 675, 841 từng chuyển `SUCCESS → WARNING` qua chương trình mẫu. |
| K52(e) trong `planner.py` | Chặn hỏi dòng 313 trong năm khi chưa chỉ rõ số dư cuối kỳ. Layer 3 cũng không lập được mục 313. Các ID có cụm catalog 827, 866, 927 đều không nêu dạng hỏi phát sinh trong năm. |

Trên `codex/k-scope-fix`, K52(d) thay đổi phép kiểm 260 dùng chung. Các ID có cụm tương ứng gồm 519, 840, 841 (261), 142, 532, 627 (262) và 36 (269). K49 mở rộng các trường hợp rời nhánh cơ sở, còn K53 chặn thêm yêu cầu trước mọi bộ lập chương trình. Các cụm mới đều có 0 ID khớp. Việc sửa báo cáo cũ chỉ tác động tài liệu. Không có thay đổi prompt, hash, danh mục của layer 3 hoặc cơ chế chọn provider.

#### 5. Hiệu chỉnh báo cáo k-scope

Đã đối chiếu `git show 60db9fe -- tests/test_catalog_p4_3.py` và sửa tại chỗ trong `docs/tasks/k-scope.md`. Commit đó bỏ test ZQM đòi `WARNING` vì đã có test theo quyết định K52(c), và cập nhật test GAS 2018 sang `REJECTED`. Báo cáo ghi đúng lượt review `1.292 đạt, 0 lỗi, 1 bỏ qua` kèm dòng hiệu chỉnh ngày 2026-11-18. Số liệu lịch sử này lấy từ lượt của điều phối viên được ghi trong task, khác với phép đo trên clone hiện tại.

#### Lệnh đo và kết quả

| Lệnh | Trước sửa | Sau sửa |
| --- | --- | --- |
| `python -m pytest -rs -q` | 1.311 đạt, 0 lỗi, 1 bỏ qua. 161,69 giây | 1.341 đạt, 0 lỗi, 1 bỏ qua. 150,44 giây |
| `python scripts/run_question_coverage.py` | 141/766 trả lời. 103,67 giây, trung bình 135,3 ms/câu | 141/766 trả lời. 139,83 giây, trung bình 182,5 ms/câu |
| `python scripts/evaluate_silver.py` | 147/148, `verified_wrong = 0` | 147/148, `verified_wrong = 0`, toàn bộ trạng thái và điểm theo ca giống lượt trước |

- Cả hai lượt bỏ qua `tests/test_codex_workspace.py:109` vì môi trường Windows không hỗ trợ tạo symlink. Pytest báo một cảnh báo deprecation có sẵn về fixture phạm vi lớp của `TestK42RealData`. Lượt đo sau cùng chạy các lệnh độc lập song song, nên thời gian từng lượt chỉ mô tả lần chạy.
- Độ phủ khi layer 3 tắt là 141/766 (18,4%, Wilson 95% từ 15,82% đến 21,31%) ở cả hai lượt. Mỗi lượt có 99 `SUCCESS`, 42 `WARNING`, 624 `ERROR` và 1 `REJECTED`, với 0 `CRASH`. So sánh từng ID trong hai CSV và gọi trực tiếp `ask` trên toàn bộ 141 câu có trả lời để đối chiếu kết quả, đơn vị, lựa chọn, công thức và fact ID. Không có ID nào đổi trạng thái, câu trả lời hoặc bằng chứng. Các phép kiểm xác minh được đối chiếu trực tiếp cũng giữ nguyên. Không có câu đang được trả lời chuyển sang từ chối.
- **ID 841 vẫn `WARNING → WARNING`.** Cả hai lượt chọn năm 2017 với 99.101.522.677 VND. Năm toán hạng mã 261 của VGT riêng 2017, 2018, 2021–2023 còn thiếu ít nhất 262 và 263, nên cả năm phép kiểm 260 vẫn `NOT_RUN`. Đưa câu 841 về `SUCCESS` sẽ cần thay đổi cách xử lý dòng thiếu hoặc có thêm giá trị nguồn. Quyết định hiện tại giữ cảnh báo cho dòng thiếu.
- Kết quả Silver v2 theo hành vi nhãn là 51/51 ca tính toán, 16/16 ca từ chối thiếu bằng chứng và 80/81 ca từ chối ngoài phạm vi. `SV1_0617` vẫn `REJECTED` và bộ chấm vẫn ghi `WRONG_REFUSAL`. Khoảng Wilson 95% của 147/148 là 96,27% đến 99,88%. Đây là bộ hồi quy của dự án với nhãn điền trước bằng LLM và chưa qua xác minh của con người.
- Hai manifest được sao chép vào `tmp_measure/before/` trước khi sửa và đối chiếu với lượt sau. `question_coverage.csv` chỉ khác thời gian đo, còn `silver_v2_quality.json` trùng nội dung. Đã giữ bản manifest ở `HEAD` và xóa thư mục đo tạm sau khi đối chiếu.

#### File, giới hạn và bàn giao

- Mã thay đổi trong `src/financial/program/verifier.py` và `src/financial/resolution.py`. Test được bổ sung trong `tests/test_catalog_p4_3.py`, `tests/test_resolution.py` và `tests/test_llm_planner.py`. Báo cáo được cập nhật trong `docs/tasks/k-scope.md` và file này. Nhãn, benchmark, dữ liệu nguồn, kỳ vọng của test hiện có và manifest trong diff của task đều giữ nguyên.
- Hai trợ lý Codex làm việc chỉ đọc. Một rà từng đẳng thức trên OCR và Parquet, rồi rà diff verifier. Một rà lịch sử tác động layer 3, các ID có thể liên quan, rồi rà diff của resolver và test. Review khác hãng theo Mục 10 quy tắc 13 còn chờ điều phối viên.
- Phép đo layer 3 bật, phép đo niêm phong và P5 chưa chạy. Phép thử luồng lập chương trình dùng provider giả. Không có cuộc gọi mạng hoặc LLM của ứng dụng. File `.env` của clone không được đọc hay tạo. Thay đổi ở dạng diff chưa commit trên nhánh task.
- Tài liệu cần đồng bộ gồm `AGENTS.md` Mục 2 về phiên đo phát triển và các dòng K49, K52(d), K53 ở Mục 13. K49 và K53 vẫn `PARTLY`. `README.md` Mục 2, 4 và 6 cần phản ánh các cách từ chối, phép kiểm tổng và phép đo. `PRODUCT.md` Mục 5, 7 và 9 cần cập nhật phạm vi yêu cầu và hành vi từ chối. `DESIGN.md` Mục 3–4 cần bổ sung điều kiện hiển thị cảnh báo đối chiếu theo mẫu.
