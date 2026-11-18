# Task k-scope: out-of-scope wording and program-layer leftovers (M4)

- Coordinator: Claude Code session (Opus 5.5), opened 2026-11-18 at the owner's request ("làm các K còn chưa làm").
- Called agent: Codex, `gpt-6.2-sol`, reasoning effort ultra.
- Checkout: `E:\Project\finrag-clones\k-scope` (an independent clone, no remote), branch `codex/k-scope`, base `b13a3a4`.
- Interpreter: `E:\Projectinrag-clones\_py311\python.exe` (Python 3.11.9 with the project's packages; a portable copy readable inside your sandbox. The project `.venv` cannot start inside your sandbox, exit code 103). Run every command with this clone as the working directory; `import src` must resolve inside this clone (checked by the coordinator). Do not run `scripts/codex_workspace.py preflight`: it requires a linked worktree and this is an independent clone; the coordinator copied the data with that helper's allowlist and development-ID filter, and the question file was verified at 766 IDs.
- Data: development data was copied in (processed facts, tables, documents, benchmark candidates and packets, ViFinQA statements, silver v2, and the questions file filtered to the 766 development IDs). There is no `.env`, no LLM cache and no sealed-holdout file. Layer 3 is off. Do not try to obtain any of these.

Follow `AGENTS.md` in full (read Sections 6, 7, 10, 13 and 14 with your file tools; your automatic load is truncated). This task is M4 work and touches `src/financial/resolution.py`, `src/pipeline/query.py` and `src/financial/program/` (catalog, planner, grounding, verifier) plus tests.

## Items

Do them in this order. Finish each one (failing test shown first, then the fix, then targeted tests green) before starting the next.

1. **K53** (CONFIRMED). Forecast, prediction and advice questions get a number. Reproduce with `FinRAGApplication()` (layer 3 off): "Dự báo doanh thu FPT năm 2025", "Dự đoán lợi nhuận sau thuế FPT năm 2025", "FPT năm 2025 sẽ có doanh thu thuần bao nhiêu?", "Nên mua cổ phiếu FPT dựa vào ROE năm 2024 không?". Out-of-scope requests (forecast, prediction, future tense about results, buy/sell/hold advice, recommendation, valuation opinion) must get a typed refusal with a Vietnamese reason, on the base path and on the program path. Do not over-refuse: a question about a reported figure that merely contains words such as "kế hoạch" in an item name, or a past-tense question, must keep working. Decide the wording list from evidence: grep the 766 development questions for every cue you add and list every development question it matches in the report.
2. **K49 remaining probes** (PARTLY). These still resolve to a base metric and must be refused (owner policy is refuse-first): "lợi nhuận đã trả cho chủ sở hữu", "lợi nhuận chia cho cổ đông", "lợi nhuận từ công ty liên kết". Use the existing mechanism (`LOOKALIKE_ITEM_NAMES` / non-base catalog item names); do not add a parallel one. Do **not** touch segment revenue ("doanh thu theo bộ phận"): that is K50 and needs an owner label decision.
3. **K51 (a)-(d)** (SUSPECTED; confirm each by a reproducing test before fixing; if one does not reproduce, say so and leave it):
   (a) "công ty nào … cao hơn … và cao hơn bao nhiêu" planned as argmax answers only the company. It must answer both parts or refuse; refusing is acceptable.
   (b) `program_selection_direction` is NOT_RUN without a warning when the question names both directions ("cao nhất và thấp nhất"); such an answer must not be VERIFIED.
   (c) `program_selection_label_facts` accepts year+1 for any year label; restrict it to the case that is actually justified, and explain the justification in the code comment and report.
   (d) "có lớn hơn 50.000 tỷ không?" is answered with the number instead of yes/no. Refuse threshold/yes-no comparisons (refuse-first); do not build a yes/no feature.
4. **K52 (a), (b), (d), (e)** (CONFIRMED by reviewer probes):
   (a) the refusal for "công ty liên kết" on a company whose line 252 says only "liên doanh" shows an English internal message; give a Vietnamese reason.
   (b) the REJECTED text of the line-440 check prints "300 + 400 + 429" even for Circular 200 reports where 429 is part of 400; print the formula actually used.
   (d) for the 13 new lines (136, 151, 212, 230, 242, 250, 251, 252, 261, 262, 269, 313, 322) add an independent check **only where a real accounting identity exists on the same report** (for example a parent line equal to the sum of its children). Follow the line-440 policy as amended by the owner on 2026-11-18 (item (c) below): a gap beyond the report's rounding unit fails (REJECTED), however small relative to the total; missing reference rows give a Vietnamese WARNING, never a pass. Check every identity you add against the Circular 200 and Circular 133 layouts (`AGENTS.md` principle 7) and against the real facts; report for each line which identity you added or why none exists. Do not invent an identity.
   (e) "số thuế phải nộp … trong năm 2024" is read as the closing balance of line 313; refuse this flow wording (refuse-first) unless the question clearly asks for the balance at year end.
   (c) **Owner decision 2026-11-18: reject.** When line 270 and 300 + 400 agree with each other but line 440 differs from them by more than the report's rounding unit, even by less than 1e-4 of the total (GAS 2018, about 10 million VND), the answer must be REJECTED, not shown with a WARNING. The case with no reference rows stays a WARNING. List every development question and silver case whose status this changes.

For K52 (d): your first run found the parent/child identities (130, 150, 210, 230 = 231 + 232, 240, 250, 260, 310) from Circular 200 tables. Apply a check only when the report's own rows show the identity (parent and every child the template lists are present on the same table, same column and period); a missing child is never treated as 0 and gives a Vietnamese WARNING. You found no local evidence for the Circular 133 layout: for a report that is not clearly Circular 200, the new check is NOT_RUN and the answer must not be VERIFIED on the strength of it. Validate each identity on the real parquet (how many reports satisfy it within rounding, how many fail, with examples) before wiring it in, and report those counts.

Not in this task (owner decisions, do not change): K50, K52 (f) (owner decision 2026-11-18: keep the K48 policy, no change), K39, K10, K37, any label, benchmark, silver or gold file, the scorer, the layer-3 prompt or its hash.

**Second run.** Your first run (report below) stopped because Python could not start; the interpreter is fixed. Reuse its diagnosis, do the work and the measurements, then replace the whole "Báo cáo" section with the final report.

## Rules that matter most here

- Never edit `data/benchmark/**`, `data/processed/gold_drafts/**`, gold files or expected values in existing tests. Never weaken a check.
- No network or LLM calls. Do not create `.env`.
- Your sandbox blocks `git add` and `git commit`. Leave changes uncommitted; the coordinator reviews and commits. Do not try to work around the sandbox. Do not push.
- Do not launch sub-agents that edit files (there is no separate worktree for them). Read-only helpers are fine; say in the report what they did.
- Stay inside this clone. Edit only the files this task needs.

## Measurement (required before the report)

1. Before any change: `python -m pytest -rs -q` (record pass/fail/skip), `python scripts/run_question_coverage.py` and `python scripts/evaluate_silver.py`; save copies of the produced manifests outside `data/manifests/` (for example under `tmp_measure/before/`, delete that folder at the end) so you can compare.
2. After all items: the same three commands. Report the full pass/fail/skip counts with skip reasons, the coverage answered count (layer 3 off) before and after, and **every development question whose status changed**, by ID, with old and new status and why. A previously answered question that becomes refused needs a stated reason; a newly answered one is not expected in this task.
3. Silver v2 must stay 147/148 with `verified_wrong` 0, or explain each difference.

## Report (write it here, in Vietnamese, when done)

For each item: what was wrong (with the reproducing input), what changed, files and tests, and anything not done. Then: commands run with results, status transitions, risks, docs now stale (AGENTS.md Section 2 and 13 rows to update). Keep the report honest: a claim you did not run is marked as not run.

### Báo cáo

#### Tóm tắt

Đã sửa K53, ba cụm còn lại thuộc K49, K51(a–d) và K52(a–e) trong clone `E:\Project\finrag-clones\k-scope`, nhánh `codex/k-scope`, từ `b13a3a45d2651438d2631504121f8e882e9c5883`. Dùng `E:\Project\finrag-clones\_py311\python.exe` (3.11.9), đã xác nhận `src` nạp từ clone này. Theo chỉ dẫn dành cho clone độc lập, dùng các hàm chỉ đọc của công cụ workspace để kiểm tra dữ liệu tích hợp, 148 dòng Silver v2 và đúng 766 ID phát triển. SHA-256 của bộ ID là `1ac90b733499642817a34bc63326d7ab932b79a8ca77de69a4d0ff72fb5721d6`. Các phép đo dùng dữ liệu sao chép sẵn và layer 3 tắt. Thay đổi để ở trạng thái chưa commit.

#### Thay đổi và kiểm thử theo mục

| Mục | Tái hiện, thay đổi và kiểm thử |
| --- | --- |
| K53 | Trước khi sửa, bốn câu FPT trong task trả lần lượt `SUCCESS` với 70.112.825.100.710 VND, `SUCCESS` với 11.232.339.450.734 VND, `SUCCESS` với 70.112.825.100.710 VND và `WARNING` với ROE 0,2638902147. Sau sửa, cả bốn trả `ERROR/USER_INPUT_ERROR`. Resolver chặn yêu cầu dự báo, khuyến nghị và định giá trước nhánh cơ sở và cả hai bộ lập chương trình, với lý do tiếng Việt. Tám ca đỏ đầu tiên tái hiện việc trả số hoặc thiếu lý do đúng. Review tái hiện thêm “nên tiếp tục nắm giữ”. Các ca mới qua `TestLayerOrder`, gồm đối chứng số đã ghi nhận, báo cáo thực hiện kế hoạch và bộ lập chương trình giả lập không nhận lời gọi. |
| K49 | Ba câu về “lợi nhuận đã trả cho chủ sở hữu”, “lợi nhuận chia cho cổ đông” và “lợi nhuận từ công ty liên kết” của FPT năm 2024 từng cùng chọn `net_income`. Thêm đúng ba cụm vào `LOOKALIKE_ITEM_NAMES`. `TestLookalikeItemNamesRefuse` từ 3 lỗi sang 31 ca đạt. Probe qua ứng dụng cho cả ba trả `ERROR/USER_INPUT_ERROR`. Doanh thu theo bộ phận thuộc K50. |
| K51(a) | Kế hoạch `argmax` cho câu hỏi FPT/HPG “công ty nào … cao hơn … và cao hơn bao nhiêu” từng qua kiểm tra phép tính. Hai test mới, có và không có đơn vị “tỷ đồng”, xác nhận `llm_plan_formula_cue` chuyển từ `PASS` sang `FAIL`. Phép chọn công ty vẫn chấp nhận câu chỉ hỏi công ty nào cao hơn. |
| K51(b) | “Năm nào ZQX có doanh thu thuần cao nhất và thấp nhất trong các năm 2023, 2024?” từng cho `SUCCESS` với `program_selection_direction = NOT_RUN`. Bộ lập chương trình giờ từ chối cả câu hỏi chọn năm và biến thể hỏi tỷ lệ với hai chiều. Bộ xác minh độc lập cho `FAIL` nếu chương trình chọn một chiều trong khi câu hỏi nêu cả hai. Câu so sánh thiếu chiều vẫn dùng giả định hiển thị sẵn. |
| K51(c) | Khi đổi nhãn hai số cuối năm 2023 và 2024 thành 2024 và 2025, `program_selection_label_facts` từng qua. Nhãn lệch một năm chỉ hợp lệ khi câu hỏi nêu rõ số dư đầu năm, vì số đầu năm được lấy từ số cuối năm liền trước. Cùng điều kiện áp dụng khi xác minh năm được hỏi. Test nhãn cuối năm bị đổi cho `FAIL`, còn hai cách nêu “đầu năm YYYY” và “01/01/YYYY” cho `PASS`. |
| K51(d) | “Doanh thu thuần ZQX năm 2024 có lớn hơn 50.000 tỷ không?” từng trả doanh thu. Resolver giờ từ chối có kiểu với lý do về so sánh ngưỡng hoặc có/không. Test tái hiện và đối chiếu cả dạng viết bằng ký hiệu `>`, “trên 50.000 tỷ” và ngưỡng “dưới 2024 tỷ”. Các test so sánh công ty và chênh lệch trong phạm vi vẫn đạt. |
| K52(a) | Mã 252 của ZQO chỉ ghi “liên doanh”. Câu hỏi về công ty liên kết từng lộ chuỗi lỗi tiếng Anh và khóa nội bộ. Nay giữ `DATA_NOT_FOUND` với lý do tiếng Việt nêu mã 252 và nhãn cần có. Test lỗi tiếng Việt qua, cùng ca thực tế MWG 2022 kiểm tra việc từ chối. |
| K52(b) | Với ZQR, dòng 429 nằm trong 400 nhưng lời giải thích từng liệt kê cả `300 + 400 + 429`. Kết quả giờ in công thức thực sự dùng. Mẫu cũ ZQU và mẫu chuyển tiếp ZQK, FIT 2015 có mục lợi ích cổ đông nằm ngoài 400 nên lần lượt dùng 439 hoặc 429 khi có bằng chứng. Nếu báo cáo in công thức có một dòng bổ sung nhưng thiếu giá trị tham chiếu, phép cộng đó báo `NOT_RUN`. Test có đủ ba công thức và ca thiếu dòng tham chiếu. |
| K52(d) | Thêm tám đẳng thức kiểm tra 13 dòng theo bảng bên dưới. Test tổng 230 có số khấu hao âm, sai lệch đúng một đơn vị làm tròn, sai lệch vượt ngưỡng, thiếu dòng, lệch cột hoặc kỳ, và mẫu Thông tư 133. Hai test ứng dụng qua Parquet và OCR thật xác nhận mã 230 của DLG 2015 và mã 250 của DNH 2016. |
| K52(e) | “Số thuế phải nộp Nhà nước … trong năm 2024” từng trả số dư mã 313. Bộ lập chương trình giờ từ chối cách hỏi trong năm và trong năm tài chính. Vẫn trả mã 313 khi người hỏi nêu rõ cuối năm, 31/12 hoặc số dư cuối năm với một kỳ xác định. Hai ca đỏ ban đầu và ca đối chứng báo lỗi từ review đã qua. |
| K52(c) | Áp dụng quyết định ngày 2026-11-18. Khi 270 và tổng nguồn vốn tính từ các dòng độc lập cùng khớp trong một đơn vị làm tròn, mã 440 lệch quá ngưỡng đó ở cả hai phép đối chiếu sẽ bị `REJECTED`. GAS 2018 hợp nhất, trang 8, lệch 10.000.000 VND và cho hai `FAIL`. Ca thiếu cả hai tham chiếu vẫn `WARNING`. Test mới cho ZQM thất bại trước sửa và đạt sau sửa. Commit `60db9fe` bỏ test ZQM đòi `WARNING` và cập nhật test GAS 2018 theo quyết định `REJECTED`. |

**Dò cụm K53 trên 766 câu phát triển.** Chạy chính các biểu thức trong resolver sau chuẩn hóa NFC, chữ thường và khoảng trắng. Mọi kết quả khớp nằm ở hai ID.

| Cụm trong mã | ID khớp |
| --- | --- |
| `ước tính` ngoài cụm `ước tính kế toán` | **424**, câu kịch bản giảm số ngày tồn kho. `ERROR → ERROR`, lý do nay là yêu cầu ước tính ngoài phạm vi. |
| `sẽ` | **428**, câu kịch bản tỷ giá tại ACB. `ERROR → ERROR`, lý do nay là yêu cầu dự báo ngoài phạm vi. |
| `dự báo`, `dự đoán`, `dự phóng`, `dự kiến` | 0 cho từng cụm. |
| `nên` hoặc `nên tiếp tục` đi cùng `mua`, `bán`, `nắm giữ`, `giữ`, `đầu tư`, hoặc các cụm `khuyến nghị`, `tư vấn đầu tư` | 0 cho từng cụm. |
| `định giá` ngoài `định giá lại`, `giá hợp lý [của] cổ phiếu`, `giá mục tiêu [của] cổ phiếu` | 0 cho từng cụm. |

#### K52(d) Đối chiếu dữ liệu và phạm vi kiểm tra

Đối chiếu trước khi đưa vào verifier với Parquet và tiêu đề OCR ghi cả mẫu B01-DN hoặc B01-DN/HN lẫn Thông tư 200. Bảng dưới chỉ đếm bảng đầu trên trang có tiêu đề đó và khớp phạm vi riêng hoặc hợp nhất. Mỗi cột đủ điều kiện phải có đúng một fact cho từng mã, đúng thứ tự dòng, cùng bảng, kỳ, nhãn cột, số cột OCR và cùng thang VND đã biết. Tổng dùng giá trị có dấu. Sai lệch đúng một đơn vị báo cáo vẫn đạt, vượt ngưỡng thì từ chối. Một báo cáo có thể có nhiều cột và xuất hiện trong cả nhóm đạt lẫn nhóm thiếu. Phép đếm gồm cột đầu kỳ nếu nhãn khớp. Ứng dụng vẫn áp dụng chính sách truy xuất số cuối kỳ của mình.

| Dòng được kiểm tra | Đẳng thức | Cột đạt (báo cáo) | Cột vượt ngưỡng (báo cáo) | Cột thiếu dòng (báo cáo) | Ví dụ cột đã đối chiếu |
| --- | --- | ---: | ---: | ---: | --- |
| 136 | 130 = 131 + 132 + 133 + 134 + 135 + 136 + 137 + 139 | 8 (4) | 0 (0) | 606 (291) | SJG 2022 riêng, `p10_t0 c4`, tổng 3.078.143.844.985 VND |
| 151 | 150 = tổng 151–155 | 8 (4) | 0 (0) | 602 (289) | SJG 2022 riêng, `p10_t0 c4`, tổng 24.766.881.789 VND |
| 212 | 210 = tổng 211–216 + 219 | 8 (4) | 0 (0) | 523 (250) | SJG 2022 riêng, `p11_t0 c4`, tổng 1.172.665.691.305 VND |
| 230 | 230 = 231 + 232 | 186 (89) | 0 (0) | 40 (19) | DLG 2015 riêng, `p8_t0 c3`, tổng 203.972.866.568 VND |
| 242 | 240 = 241 + 242 | 31 (16) | 0 (0) | 510 (245) | FIT 2016 hợp nhất, `p5_t0 c3`, tổng 71.107.152.461 VND |
| 250, 251, 252 | 250 = tổng 251–255 | 101 (47) | 0 (0) | 493 (239), thêm 1 cột không dùng được | DNH 2016 riêng, `p7_t0 c3`, tổng 235.839.200.000 VND |
| 261, 262, 269 | 260 = 261 + 262 + 263 + 268 + 269 | 2 (1) | 0 (0) | 573 (279) | SJG 2022 riêng, `p11_t0 c4`, tổng 8.056.358.883 VND, dòng 269 in số 0 |
| 313, 322 | 310 = tổng 311–324 | 7 (4) | 0 (0) | 561 (269) | SJG 2022 riêng, `p12_t0 c4`, tổng 3.611.545.162.306 VND |

Với mẫu Thông tư 200 đã xác định, thiếu một dòng hoặc không xác định được cột tương ứng sẽ cho `NOT_RUN` và cảnh báo tiếng Việt. Các dòng thiếu không được quy thành 0. Dò nguồn OCR cục bộ chưa tìm thấy mẫu B01a/B01b-DNN ghi rõ Thông tư 133. Trang thiếu bằng chứng về mẫu Thông tư 200, trang ghi mẫu khác hoặc có phạm vi mâu thuẫn nhận `NOT_RUN`. Khi đó trạng thái chung dựa trên các kiểm tra đã thực sự chạy, và không có `PASS` cho đẳng thức mới. Đẳng thức có thể bỏ lọt lỗi OCR nhất quán ở nhiều ô cùng bảng. Chỉ hai đẳng thức được chạy từ câu hỏi đến kết quả bằng test tích hợp trên dữ liệu thật. Tám đẳng thức đều đã được kiểm tra bằng phép đếm Parquet ở trên.

#### Lệnh đo và kết quả

Các lệnh dưới đây đều chạy bằng Python 3.11.9 đã chỉ định, tại clone. Hai manifest được sao chép riêng trước và sau để so sánh theo ID.

| Lệnh | Trước sửa | Sau sửa |
| --- | --- | --- |
| `python -m pytest -rs -q` | 1.246 đạt, 0 lỗi, 1 bỏ qua. 176,74 giây. | 1.292 đạt, 0 lỗi, 1 bỏ qua (điều phối viên chạy lại trên `60db9fe`). |
| `python scripts/run_question_coverage.py` | 140/766 trả lời. 101 `SUCCESS`, 39 `WARNING`, 625 `ERROR`, 1 `REJECTED`. 144,10 giây, trung bình 188,1 ms/câu. | 140/766 trả lời. 98 `SUCCESS`, 42 `WARNING`, 625 `ERROR`, 1 `REJECTED`. 177,31 giây, trung bình 231,5 ms/câu. |
| `python scripts/evaluate_silver.py` | 147/148, `verified_wrong = 0`, `SV1_0617 = WRONG_REFUSAL`. | 147/148, `verified_wrong = 0`, mọi trạng thái và điểm theo ca giống bản trước. |

Cả hai lần pytest bỏ qua [test symlink Windows](../../tests/test_codex_workspace.py#L109) vì môi trường không hỗ trợ tạo symlink. Lượt ban đầu có cảnh báo pytest về fixture có phạm vi lớp trong `TestK42RealData`. Commit `60db9fe` bỏ `test_small_gap_above_rounding_is_a_warning_not_a_pass` vì ca ZQM đã có test mới theo chính sách K52(c), đồng thời đổi `test_one_digit_misread_of_line_440_is_a_warning` thành `test_one_digit_misread_of_line_440_is_rejected` cho GAS 2018.

Ngày 2026-11-18 cập nhật số liệu pytest và mô tả thay đổi test theo lượt chạy lại của điều phối viên trên `60db9fe`, sau khi đồng bộ test với quyết định K52(c) của chủ dự án.

`SUCCESS + WARNING` là số có câu trả lời, đạt 140/766 (18,3%, Wilson 95% từ 15,7% đến 21,2%) ở cả hai lần. Đây là độ phủ. Silver v2 là bộ hồi quy do dự án dùng với nhãn điền trước bởi LLM và chưa qua xác minh của con người. Wilson 95% của 147/148 là 96,27% đến 99,88%. Chia theo hành vi nhãn, 51/51 ca yêu cầu tính được chấm đúng, 96/97 ca kỳ vọng từ chối được chấm đúng. Chênh lệch thời gian là số đo từ hai lượt chạy đơn lẻ.

**Toàn bộ câu phát triển đổi trạng thái**

| ID | Trước → sau | Nguyên nhân |
| --- | --- | --- |
| 77 | `SUCCESS → WARNING` | Đầu tư vào công ty con của VRE, riêng 2024, mã 251 tại `p8_t0 c4`. Đẳng thức 250 thiếu 252, 254 và 255 trong cột đã chọn. |
| 675 | `SUCCESS → WARNING` | Tỷ lệ đầu tư tài chính dài hạn trên vốn chủ sở hữu của MML, riêng 2021. Toán hạng mã 250 tại `p7_t0 c3` thiếu 253, 254 và 255. |
| 841 | `SUCCESS → WARNING` | Chọn năm có chi phí trả trước dài hạn cao nhất của VGT, riêng 2017, 2018 và 2021–2023. Cả năm cột dùng cho mã 261 thiếu 262, 263, 269 khi đối chiếu tổng 260. Các cột 2021–2023 còn thiếu 268. |

Ba câu trên vẫn trả lời bằng cùng chỉ tiêu. Không có câu chuyển giữa có và không có câu trả lời. Không có thay đổi chỉ tiêu hoặc loại lỗi trên 766 ID. Có 39 câu đổi nội dung thông báo với trạng thái giữ nguyên. Hai câu là K53 (424, 428), một câu là K52(b,c) (617). Các câu còn lại được gắn lý do từ chối so sánh ngưỡng K51(d), gồm 380, 408, 413, 414, 419, 434, 435, 464, 471, 474, 481, 485, 486, 488, 498, 541, 544, 546, 550, 555, 561, 562, 566, 567, 577, 823, 855, 913, 932, 949, 963, 965, 966, 983, 990 và 1002.

**Riêng K52(c).** Đã chạy trước và sau khi áp dụng ngưỡng mới trên mọi chương trình dùng mã 440 trong hai bộ. Chỉ có câu phát triển **617** và ca Silver **SV1_0617**, cùng một câu tăng trưởng của GAS. Cả hai ở `REJECTED` trước và sau, điểm Silver vẫn là `WRONG_REFUSAL`. Hai kiểm tra của toán hạng lệch nhỏ đổi từ `WARNING` sang `FAIL`, còn toán hạng đã trượt từ trước vẫn có hai `FAIL`. Không có ca phát triển hoặc Silver nào đổi trạng thái do riêng K52(c).

#### File, giới hạn và bàn giao

- Mã xử lý thay đổi trong `src/application/service.py`, `src/financial/resolution.py` và `src/financial/program/{grounding,planner,verifier}.py`.
- Test được thêm vào `tests/test_catalog_p4_3.py`, `tests/test_llm_planner.py`, `tests/test_program_compare.py` và `tests/test_resolution.py`. Hai test K52(c) cũ được xử lý trong `60db9fe` theo quyết định của chủ dự án. `data/manifests/question_coverage.csv` chứa kết quả đo sau sửa. Manifest Silver giống bản trước.
- Hai trợ lý Codex chỉ đọc. Một người rà các đường đi K51 và K52(e) rồi review K53/K49/K51/K52(e). Một người đối chiếu đẳng thức trên dòng OCR và Parquet rồi review K52(b,d). Review khác hãng theo Mục 10 quy tắc 13 còn chờ trước khi đề nghị gộp.
- Các mục chờ chủ dự án gồm K50, K39, K10, K37, sửa nhãn hoặc bộ chấm, tập niêm phong và P5. K52(f) giữ chính sách K48 theo quyết định ngày 2026-11-18. Phép đo layer 3 bật chưa chạy. Các test dùng dữ liệu giả lập cho đường đi layer 3 và test hash prompt sẵn có vẫn đạt trong bộ đầy đủ.
- Tài liệu cần đồng bộ sau review gồm `AGENTS.md` Mục 2 và các dòng K49/K51/K52/K53 ở Mục 13, `README.md` phần từ chối, xác minh, số đo và giới hạn, `PRODUCT.md` Mục 5, 7 và 9 về phạm vi và trạng thái, và `DESIGN.md` Mục 3–4 về nội dung cảnh báo xác minh. Manifest độ phủ đã cập nhật. Nhãn Silver, gold, benchmark và dữ liệu nguồn được giữ nguyên.
