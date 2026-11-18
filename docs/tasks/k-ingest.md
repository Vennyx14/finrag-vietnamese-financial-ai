# Task k-ingest: facts that are silently wrong (K27, K28, K33)

- Coordinator: Claude Code session (Opus 5.5), opened 2026-11-18; owner approved this order ("tập trung làm thật tốt những việc quan trọng trước").
- Called agent: Codex, `gpt-6.2-sol`, reasoning effort ultra.
- Checkout: `E:\Project\finrag-clones\k-ingest` (independent clone, no remote), branch `codex/k-ingest`, base `b13a3a4`.
- Interpreter: `E:\Projectinrag-clones\_py311\python.exe` (Python 3.11.9 with the project's packages; a portable copy readable inside your sandbox. The project `.venv` cannot start inside your sandbox, exit code 103). Run every command with this clone as the working directory; `import src` must resolve inside this clone (checked by the coordinator). Do not run `scripts/codex_workspace.py preflight`: it requires a linked worktree and this is an independent clone; the coordinator copied the data with that helper's allowlist and development-ID filter, and the question file was verified at 766 IDs.
- Data copied in: processed facts/tables/documents, benchmark candidates and packets, ViFinQA statements (raw input for `scripts/prepare_data.py`), silver v2, questions filtered to the 766 development IDs. No `.env`, no LLM cache, no sealed holdout. Layer 3 is off.

Follow `AGENTS.md` in full (read it with your file tools; your automatic load is truncated). Read `.claude/skills/finrag-units/SKILL.md`, `.claude/skills/finrag-source-reading/SKILL.md` and their references for the unit and source-reading methods; they are method references, not instructions to change your client. This task touches `src/ingestion/`, `src/financial/semantics.py`, tests, and rebuilds `data/processed/` **in this clone only**.

## Goal

Quality first, not quantity. The headline metric is wrong answers that are VERIFIED or WARNING. Each item below is a way a wrong number enters the fact table without any check noticing. Fix the root cause where the correct value can be read unambiguously from the source; where it cannot, mark the fact with a `quality_flag` so it never answers (the existing mechanism; abstain rather than guess). Never overwrite raw OCR text or original labels (principle 21).

## Items, in order

1. **K27** glued OCR cells read as one number (up to 9.6e35 VND, AAA 2020 consolidated p8 line 110; unit audit U3: 49 facts, 5 answer-exposed). Also look at the related line-440 misreads listed in the K27 row. Open the raw OCR rows for every U3 case before deciding. Prefer detecting the glued cell and flagging it; split it into separate values only when the split is provably unique (for example the digit groups match the column count and the comparative report confirms the values). Report each of the 49 facts: flagged, repaired (with the evidence) or left (with why).
2. **K28** same line and year differ by exactly 10^3 or 10^6 between two reports (unit audit U4: 48 pairs, 20 answer-exposed). Known causes: a unit read differently in one report, and restatement tables whose adjustment column was extracted as a current-year fact (ACV 2019 consolidated p62; VIC 2019 consolidated p85, "Trình bày lại" not caught by the restatement flag). For each pair, decide from the page text which report is right. Fix the extraction rule (restatement/adjustment columns, missed unit lines) only with a test built from the real layout; where the right scale cannot be determined, flag rather than guess.
3. **K33** `infer_statement_type` types cash-flow rows with codes 20, 30, 40, 50, 70 as income statement (12,492 facts whose label names a cash flow). **Measure first**: which answers can select such a fact today (base metrics, catalog lines, verification identities, comparative reconciliation), and whether any development question is affected. Then fix the inference so a row is typed from its table/statement context and label, not its code alone. Report the measured effect before and after.
4. Only if 1–3 are done and verified: **K38** (share counts stored with a VND unit, unit audit U6) and **K41** (EPS replaced by its note number when "Mã số" and "Thuyết minh" are merged, FPT 2018 consolidated p10 line 70). Skip them rather than rush them.

Not in this task: K10 and K37 (number-notation policy, owner decision), K36, any label, benchmark, silver or gold file, the scorer.

## Fact identity and rebuild

- Fact IDs are positional (`<table_id>_r<row>_c<col>`). A fix must not shift the IDs of unaffected facts. After rebuilding, compare old and new parquet (keep a copy of the old one outside `data/processed/`, e.g. `tmp_measure/`, delete it at the end) and report: facts added, removed, value changed, unit/scale changed, flag added/removed, `statement_type` changed, each broken down by cause and line code. Any fact ID cited by `data/benchmark/**`, silver v2 or tests that changes or disappears must be listed and explained.
- Rebuild with `python scripts/prepare_data.py` in this clone. State in the report that the owner must rebuild the main checkout after merging.

## Rules that matter most

- Tests first: a failing test from the real layout (minimal fixture) for each fix, shown failing, then the fix.
- Never edit `data/benchmark/**`, `data/processed/gold_drafts/**`, gold files or expected values in existing tests; never weaken a check or tolerance.
- No network or LLM calls; do not create `.env`.
- The sandbox blocks `git add`/`git commit`: leave changes uncommitted, do not work around the sandbox, do not push. The coordinator reviews and commits.
- No sub-agents that edit files. Read-only helpers are fine; report what they did.
- Stop at a policy decision, write it in the report, continue with the next item.

## Measurement (required)

Before any change and after the rebuild: `python -m pytest -rs -q` (pass/fail/skip with reasons), `python .claude/skills/finrag-units/scripts/audit_units.py` (U1–U10 counts), `python scripts/run_question_coverage.py` (answered count, layer 3 off), `python scripts/evaluate_silver.py` (147/148, `verified_wrong` 0 expected). Save "before" copies of the manifests outside `data/manifests/`. Report every development question whose status changed, by ID, with old and new status and the fact change that caused it. A question that was answered and is now refused needs a reason; one whose number changed needs the source evidence that the new number is right.

## Report (write it here, in Vietnamese)

Per item: the cause with real examples (ticker, year, page, line), the fix, tests, counts before/after, what was not done. Then commands and results, the fact diff, status transitions, risks, and stale docs (AGENTS.md Section 2 fact counts and Section 13 rows). Mark anything not run as not run.

### Báo cáo

#### Tóm tắt

Thực hiện trên clone `E:\Project\finrag-clones\k-ingest`, nhánh `codex/k-ingest`, gốc `b13a3a45d2651438d2631504121f8e882e9c5883`. Dùng `E:\Project\finrag-clones\_py311\python.exe` (Python 3.11.9) và kiểm tra `src` được import từ clone này. Đối chiếu câu hỏi với đúng 766 ID đã đóng băng trong `.codex/development_question_ids.json` (SHA-256 `1ac90b733499642817a34bc63326d7ab932b79a8ca77de69a4d0ff72fb5721d6`). Mọi phép đo dùng đường cơ sở và planner mẫu, tắt lớp 3. Thay đổi để ở trạng thái chưa commit theo yêu cầu bàn giao.

#### K27 — ô dính trong OCR

- Đã đọc từng hàng OCR của 49 fact U3. Cả 49 chứa từ hai số được phân nhóm hàng nghìn dính trong một ô. Ví dụ AAA 2020 hợp nhất p8 dòng 110 có `963.717.122.052237.314.356.418726.402.765.634` trong ô cuối năm. Hai hàng ngay dưới (111 và 112) có nhãn và mã nhưng thiếu ô tiền. Giữ ô và ID theo đúng vị trí, gắn `glued_numeric_cell` để loại khỏi danh sách toán hạng. Các ô còn lại của hàng được xử lý riêng. Không tách số vì không có xác nhận độc lập cho mọi phép gán vị trí. Quét toàn bộ ô fact chưa gắn cờ tìm thêm HSG 2017 hợp nhất p9 dòng 70 `4.2264.226`, cũng đã gắn cờ. Quy tắc đọc số báo cáo không đổi.
- Đã đọc các nguồn dòng 440 ghi trong AGENTS.md. Bảng dưới đối chiếu số trên hàng OCR và tham chiếu, đơn vị VND. Các lỗi OCR có nhóm chữ số hợp lệ cần bằng chứng độc lập để phân biệt với chênh lệch kế toán. Tiếp tục dùng kiểm tra hiện có. Riêng DXG, thử gắn cờ do nhóm `46` nằm giữa chuỗi số làm câu từ `REJECTED` sang `ERROR` và làm đỏ kiểm thử hiện hành `test_misread_line_440_is_rejected`. Đã bỏ nhánh thử đó, giữ kiểm thử và hành vi từ chối. Việc chọn ngưỡng từ chối cho GAS 2018 thuộc quyết định K52(c).

| Báo cáo, dòng 440 | Ô gốc | Đối chiếu OCR |
|---|---|---|
| GEX 2016 hợp nhất p8 r37c3 | 2.785.145.866.086 | p7 dòng 270 và p8 dòng 300 + 400 đều 8.785.145.866.086. Bản so sánh 2017 p11 ghi 8.933.123.520.023. |
| GAS 2015 hợp nhất p9 r32c3 | 56.746.605.287.240 | p8 dòng 270, p9 dòng 300 + 400 và cột so sánh 2016 p10 đều 56.714.606.287.288. |
| GAS 2017 hợp nhất p8 r33c3 | 56.753.853.518.438, ô năm trước trống | Giá trị trong ô thuộc năm 2016. p7 dòng 270, p8 dòng 300 + 400 và 2018 p8 đều 61.889.343.342.437 cho 2017. |
| OGC 2020 riêng p11 r26c3 | 2.991.876.628.498 | p10 dòng 270 và p11 dòng 300 + 400 đều 2.091.876.628.498. |
| FPT 2017 riêng p7 r22c3 | 10.224.828.091.660 | p6 dòng 270, p7 dòng 300 + 400 và 2018 p9 đều 10.221.828.041.660. |
| DXG 2018 hợp nhất p8 r29c3 | `13.728.147.46.541` | p8 dòng 300 + 400 và 2019 p9 đều 13.728.714.740.541. Kiểm tra dòng 440 từ chối. |
| HBC 2023 hợp nhất p71 r18c4 và riêng p59 r13c4 | 2.719.669.399.619 và 2.714.346.597.267 | Hai cột `Chênh lệch` của năm 2022 được gắn cờ ở K28. Bảng nguồn vốn mặt chính 2023 p11 hợp nhất và p9 riêng thiếu dòng 440 OCR. |
| GAS 2018 hợp nhất p8 r32c3 | 62.614.410.245.293 | p7 dòng 270, p8 dòng 300 + 400 và 2019 p9 đều 62.614.420.245.293, chênh 10.000.000. |

#### K28 — cột hồi tố, dấu OCR và lệch hàng

- ACV 2019 hợp nhất p62 và riêng p59, dòng 131, có bộ cột `Số đã trình bày VND`, `Số trình bày lại VND`, `Thay đổi VND`. Ô `Thay đổi` là 2.663.578.687 VND trong thuyết minh năm 2018. Báo cáo chính 2019 p7 và cột năm trước của 2020 p8 khớp ở 2.649.756.296.717 VND (hợp nhất) và 2.648.188.958.368 VND (riêng). Nhận diện tổ hợp cột để loại chênh lệch, số cũ và số hồi tố có tiêu đề thiếu kỳ. Mẫu này cũng loại `Chênh lệch` và số trước điều chỉnh ở thuyết minh HBC. Cột mặt chính có kỳ, ví dụ `Số đầu năm (Trình bày lại)` của SAM 2016 p6, vẫn dùng được.
- VIC 2019 hợp nhất p85, dòng 60, có c2 = 6.190.882 triệu VND, c3 = 47.011 triệu VND, c4 = 6.237.893 triệu VND. Hai số dư thuộc 2018 và hiệu của chúng đúng bằng c3. OCR xếp `Đơn vị tính: triệu VND` vào vị trí mà bộ trích xuất dùng làm nhãn của c3; dòng tiêu đề tiếp theo chứa `Trình bày lại`. Đã nhận diện mẫu tiêu đề vỡ và gắn cờ những ô mô hình cột hiện tại trích được. Không dịch tọa độ để đưa c4 vào fact.
- DNH 2022 riêng p6 dòng 100 `2.203.999.726,947` và GEE 2023 riêng p14 dòng 08 `(79.140.495,280)` là hai fact đã trích có mẫu từ hai nhóm dấu chấm trở lên rồi dấu phẩy và đúng ba chữ số trong bảng VND nguyên. Tổng các dòng thành phần và báo cáo so sánh xác nhận 2.203.999.726.947 VND và −79.140.495.280 VND tương ứng. Gắn `ambiguous_numeric_cell` cho hai ô, không tự sửa chữ số hay ấn định cách đọc dấu phân cách đơn K10/K37. Không tìm thấy trường hợp U4 thực sự do bỏ sót dòng đơn vị.
- NLG 2020 hợp nhất p12 và DXG 2018 riêng p11 có dãy dòng 02/03/05/06, một ô dính hai số trên dòng 02 và các ô tiền cuối ở dòng 06 trống. Báo cáo kỳ sau xác nhận các ô của dòng 03 và 05 thực ra thuộc dòng kế tiếp. Ví dụ NLG 2021 p12 cột năm trước cho thấy −868.358.935.875 VND là dòng 05, còn −864.348.250 VND mới là dòng 03 năm 2020. Gắn `displaced_numeric_cell` cho ô của hai dòng giữa ở từng cột kỳ có dấu hiệu dính và ô cuối để trống, không chuyển số sang ID của hàng khác.
- Parquet hiện tại tái hiện 45 cặp U4. Đã xem hai nguồn của cả 45 cặp. 37 cặp dùng cùng mã cho hai chỉ tiêu, SAM ghép mốc đầu năm với mốc cuối năm khác kỳ, hai cặp ACV là cột chênh lệch, hai cặp DNH/GEE có dấu OCR, một cặp NLG lệch dòng. Hai cặp FTS và MBS còn mở. Với FTS dòng 013, cột gốc 2023 và thuyết minh ở 2023 p37 và 2024 p34 đều ghi 10.000 VND, trong khi 2024 p9 cột so sánh ghi 10.000.000 VND. MBS 2016 dòng 023 ngoài bảng cân đối có 20.077.431 VND trong thuyết minh p51, 20.077.431.000 VND ở cột so sánh 2017 p9 và 200.774.310.000 VND ở thuyết minh 2017 p59. Các ô này đều có cấu trúc hợp lệ và cùng khai VND. Chưa áp dụng quy tắc ưu tiên mặt chính/thuyết minh hay chặn theo danh sách ID. Cần quyết định về dữ kiện ngoài bảng cân đối và xung đột nguồn trước khi áp dụng quy tắc đó.
- Ba cặp lịch sử còn lại được tái dựng trong bộ nhớ theo quy tắc đơn vị trước K26, rồi đọc hai nguồn. MSN 2018 hợp nhất dòng 70 ở p13 r12c3 là tiền cuối kỳ 4.585.889 triệu VND; cột so sánh MSN 2019 hợp nhất p11 r9c4 là EPS 4.561 đồng/cổ phiếu với nhãn `(VND)`. VIC 2018 hợp nhất p13 r1/r2 c3 dòng 70/71 là EPS 1.270/1.257 đồng/cổ phiếu, khớp VIC 2019 hợp nhất p85 r13/r14 c2 khi đọc đơn vị `(VND)` của phần EPS thay cho tiêu đề triệu VND của bảng. K26 đã xử lý phần chênh lệch đơn vị ở ba cặp này.

#### K33 — loại báo cáo từ tiêu đề và nhãn

- Đo trước khi sửa trên parquet gốc. Theo bộ lọc nhãn tiền mặt/lưu chuyển tiếng Việt và tiếng Anh của lần rà, 12.652 fact mang `income_statement` ở năm mã 20, 30, 40, 50, 70, lần lượt 2.625, 2.468, 2.475, 2.512, 2.572. Đây là phép đếm mới theo bộ lọc đã mô tả, vì vậy khác số 12.492 trong hồ sơ trước. Sau loại cờ và công ty ngoài phạm vi của catalog còn 12.175 ứng viên. Không có ứng viên cho tám metric cơ sở hay mã dùng trong hai nhóm đồng nhất thức. Bộ lọc nhãn loại chúng khỏi năm mục KQKD cùng mã, nhưng ba mục lưu chuyển chấp nhận 7.021 dòng tiền hợp lệ (20/30/40 lần lượt 2.378/2.314/2.329). Bước đối chiếu so sánh dùng loại báo cáo cùng mã, công ty, kỳ và phạm vi. Nhầm loại làm bước này có thể so hai đại lượng khác nhau.
- Dùng tiêu đề hoặc mã mẫu đứng trước bảng trên trang OCR, hoặc ít nhất hai mã dòng có nhãn lưu chuyển phân biệt được khi thiếu tiêu đề. Nhãn được chuẩn hóa để so khớp, giữ nguyên nhãn lưu trữ. Nhãn đặc trưng như lợi nhuận gộp hay EPS vẫn được bảo vệ khi ngữ cảnh xung đột. Kiểm thử từ AAA 2015 hợp nhất p9 và p10 dùng cùng năm mã cho hai báo cáo khác nhau. GAS 2018 hợp nhất p11 xác nhận mẫu trang lưu chuyển tiếp theo.
- Đối chứng riêng trong RAM trên đủ 766 câu trước sửa. Ba câu 6, 295, 613 dùng fact dòng tiền thuộc nhóm rà. 11 câu có ít nhất một ứng viên đối chiếu khác loại được thu thập (6, 155, 211, 245, 341, 613, 679, 702, 722, 842, 988). Đổi loại riêng làm ID 6 chuyển `WARNING` → `SUCCESS`; ID 613 vẫn `WARNING` vì lý do khác, hai dòng đối chiếu chuyển `WARNING` → `PASS`. Các toán hạng và kết quả số của 766 câu giữ nguyên trong đối chứng riêng này.
- Đã bổ sung thử nghiệm HAG 2017 riêng p10. Tiêu đề OCR trang này ghi B03 và lưu chuyển tiền, nhưng các dòng 10, 11, 21, 22 và 30 xác nhận đây là KQKD. Bộ trích xuất ưu tiên nhiều dòng phân biệt cùng chỉ về một loại. Với bảng có tín hiệu mạnh của cả hai loại, từng dòng dùng nhãn của nó và không kế thừa một loại chung. Sau dựng lại, năm mã 20/30/40/50/70 có lần lượt 2.658/2.629/2.645/2.630/2.630 fact chuyển từ KQKD sang lưu chuyển tiền, tổng 13.192. Phần tăng so với phép đếm nhãn ban đầu đến từ việc dùng ngữ cảnh bảng cho nhãn thiếu hoặc lỗi OCR. Bảng đối chiếu fact dưới đây ghi cả các mã khác cùng được xác định lại bằng ngữ cảnh.

#### Kiểm định trước và sau

Tất cả lệnh Python dùng interpreter ghi ở đầu báo cáo. Bản sao manifest trước và kết quả đo hai phía nằm ở `tmp/k-ingest-validation/` trong clone. Lệnh độ phủ gọi `run_coverage()` từ đúng `scripts/run_question_coverage.py` với bộ câu hỏi đã xác thực ở trên. Wrapper thay hàm nạp ID niêm phong bằng tập rỗng để runner chỉ dùng tập phát triển đã lọc, và ghi thêm ID dẫn chứng, giá trị, trạng thái và kiểm tra để so sánh. Đường dẫn manifest của các runner trỏ vào thư mục đo, ngoài `data/manifests/`.

| Phép đo | Trước | Sau |
|---|---|---|
| `python -m pytest -rs -q` | 1.246 qua, 0 lỗi, 1 bỏ qua trong 171,07 giây | 1.259 qua, 0 lỗi, 1 bỏ qua trong 99,51 giây |
| `python .claude/skills/finrag-units/scripts/audit_units.py --examples 49 --json <đích>` | U1–U10 như bên dưới | U1–U10 như bên dưới |
| `python scripts/run_question_coverage.py` qua wrapper nêu trên | 140/766 có trả lời, 101 `SUCCESS`, 39 `WARNING`, 625 `ERROR`, 1 `REJECTED`, 0 `CRASH`, 137,46 giây | 141/766 có trả lời, 102 `SUCCESS`, 39 `WARNING`, 624 `ERROR`, 1 `REJECTED`, 0 `CRASH`, 98,03 giây |
| `python scripts/evaluate_silver.py --manifest-path <đích>` | Silver v2 147/148, `verified_wrong=0`, `SV1_0617` là `REJECTED`/`WRONG_REFUSAL` | Giống trước, JSON giống từng byte |
| `python scripts/prepare_data.py --manifest-path <đích>` | Parquet đầu vào đã được điều phối viên chép vào clone | 1.973 báo cáo, 146.246 bảng, 365.954 fact, 0 lỗi đọc bảng và 0 lỗi trích xuất fact, 42,79 giây |
| Kiểm thử tập trung cho trích xuất và ngữ nghĩa | Các mẫu AAA (1), K28 (5), K33 (3), HAG (1) và DXG lệch cột (1) đỏ trước từng thay đổi tương ứng | 88 qua trên sáu file test, gồm cả mẫu giữ cột hồi tố có kỳ và mẫu giữ KQKD |

- Cả hai lần chạy đầy đủ bỏ qua cùng `tests/test_codex_workspace.py:109` vì Windows không tạo được symlink. Cả hai ghi một cảnh báo pytest về fixture phương thức có scope class trong `test_program_compare.py`. Thử nghiệm gắn cờ riêng cho dòng 440 DXG là phép chạy trung gian, kết quả cuối đã bỏ nhánh thử đó.
- Silver v2 là phép đo hồi quy của dự án trên 148 nhãn do LLM điền trước, gồm cả nhãn có nguồn gốc hậu nghiệm, chưa được người xác minh. Khoảng Wilson 95% của 147/148 là 96,27–99,88%. Độ phủ đo trên câu phát triển và phản ánh số câu nhận được trả lời. Thời gian hai lượt được ghi để tái hiện phép đo.

| Kiểm tra đơn vị | Trước | Sau | Giải thích thay đổi |
|---|---:|---:|---|
| U1 | 0 | 0 | |
| U2 | 7 | 6 | Ô EPS HSG 2017 dính hai số. |
| U3 | 49 | 0 | Cả 49 fact đã có cờ, tăng thêm một fact dưới ngưỡng U3. |
| U4 | 45 | 40 | Loại hai cặp ACV, hai cặp DNH/GEE và một cặp NLG. Còn 37 cặp trùng mã khác chỉ tiêu, một SAM khác mốc và hai FTS/MBS đang mở. |
| U5 | 0 | 0 | |
| U6 | 175 | 175 | |
| U7 | 0 | 0 | |
| U8 | 5.952 | 5.915 | 37 fact mang đơn vị suy ra hoặc chưa rõ được gắn cờ, nên ra khỏi đầu vào audit. |
| U9 | 2 | 2 | |
| U10 | 71 | 71 | |

#### Dữ kiện trước và sau theo ID

So toàn bộ 21 trường ngoài ID của hai parquet, trên 365.954 ID duy nhất mỗi bên. Thêm 0, mất 0, thay giá trị 0, thay tên đơn vị/mức nhân/trạng thái đơn vị 0, đổi nhãn gốc/kỳ/nguồn/tọa độ 0. Thêm cờ cho 1.003 fact, tổng có cờ 16.415 → 17.418, bỏ hoặc thay cờ cũ 0. Đổi `statement_type` cho 80.460 fact. Tổng số ID thay ít nhất một trường là 81.321, trong đó 142 ID vừa đổi loại vừa thêm cờ. Rà ID được nêu trực tiếp trong `data/benchmark/**`, silver v2 và test có sẵn, không có ID nào đổi trường hay biến mất.

Phân bố theo loại thay đổi và mã dòng (mã = số fact):

- K27 `glued_numeric_cell`, 50. `008=3, 01=2, 02=11, 03=1, 04=1, 06=1, 08=3, 09=2, 11=2, 110=2, 12=1, 120=1, 132=1, 150=2, 22=2, 25=1, 26=10, 31=1, 61=2, 70=1`.
- K28 `restatement_column`, 945 fact trong 33 bảng. `01=32, 02=17, 03=4, 08=11, 09=12, 10=12, 11=40, 12=9, 131=18, 132=10, 136=25, 137=4, 141=15, 152=10, 153=18, 20=18, 21=28, 211=2, 216=8, 219=6, 22=21, 221=19, 222=15, 223=15, 227=6, 228=6, 229=6, 23=3, 24=5, 242=12, 25=13, 251=6, 252=12, 253=9, 254=7, 26=17, 261=17, 262=12, 269=3, 27=3, 270=4, 30=16, 300=2, 31=16, 310=2, 311=17, 312=13, 313=34, 314=8, 315=19, 318=2, 319=30, 32=12, 320=7, 321=5, 322=8, 330=2, 337=3, 338=5, 34=1, 341=4, 342=4, 35=1, 40=9, 400=2, 411=5, 412=8, 415=2, 416=9, 418=8, 419=3, 420=6, 421=34, 421a=14, 421b=17, 422=3, 429=13, 440=6, 50=19, 51=18, 52=13, 60=30, 61=1, 62=1, 70=3`.
- K28 `ambiguous_numeric_cell` do dấu phân cách, 2. `08=1, 100=1`. `displaced_numeric_cell` do lệch theo cột, 6. `03=3, 05=3`. Trong DXG riêng p11 quy tắc chỉ cách ly cột năm trước có dấu dính; cột năm nay còn cần bằng chứng máy đọc được để tự cách ly, dù đối chiếu 2019 cho thấy nó cũng có ô gán sai dòng.
- K33 `income_statement` → `cash_flow`, 37.854. `01=2975, 02=2553, 10=2232, 11=2420, 20=2658, 21=2846, 22=2344, 23=2756, 25=2137, 26=1777, 30=2629, 31=1634, 32=705, 40=2645, 50=2630, 51=52, 52=60, 60=107, 70=2630, 71=64`.
- K33 chưa có loại → `cash_flow`, 42.602. `03=2276, 04=1914, 05=2758, 06=2361, 07=679, 08=2783, 09=2319, 12=2284, 13=658, 14=2309, 15=2193, 16=747, 17=1845, 18=77, 19=73, 24=2607, 27=2761, 28=43, 29=6, 33=2693, 34=2713, 35=732, 36=2188, 37=76, 39=76, 41=130, 42=152, 43=124, 44=63, 45=142, 46=78, 47=76, 48=76, 49=10, 53=10, 61=1992, 61a=4, 62=94, 63=40, 64=40, 65=42, 72=58, 73=76, 74=76, 75=8, 76=62, 80=8, 90=70`.
- K33 `balance_sheet` → `cash_flow`, 4. `07=4`, từ hai kỳ của dòng `Nợ phải trả được điều chỉnh giảm` ở bảng lưu chuyển tiền VGT 2015 hợp nhất p12 và 2016 hợp nhất p13.

#### Mọi thay đổi trạng thái trên 766 câu phát triển

| ID | Trước → sau | Nguyên nhân và bằng chứng |
|---|---|---|
| 6 | `WARNING` → `SUCCESS` | Giữ `VSC_financial_statements_2017_separate_p10_t0_r19_c2` dòng 20, 145.731.366.146 VND. Bản cũ đối chiếu với lợi nhuận gộp 137.216.888.477 VND ở VSC 2018 riêng p9. Loại bảng mới đưa đối chiếu về đúng dòng tiền 20 ở `VSC_financial_statements_2018_separate_p10_t0_r17_c3`, cột năm trước, 145.731.366.146 VND. |
| 34 | `ERROR` (`DATA_NOT_FOUND`) → `WARNING` | Gắn cờ `HBC_financial_statements_2023_separate_p59_t0_r17_c2` (10.702.872.395 VND, số trước điều chỉnh) bỏ xung đột trong cùng báo cáo về thu nhập khác FY2022. Fact đã có `HBC_financial_statements_2023_separate_p10_t0_r11_c4` là 39.447.820.353 VND, cột `Năm 2022 (đã điều chỉnh)`, khớp thuyết minh p59 r17c3 và bằng lợi nhuận khác 37.947.820.353 cộng chi phí khác 1.500.000.000 trên p10. Cảnh báo vẫn nêu chênh với báo cáo 2022 riêng p13 là 10.702.872.395 VND. |

Không có câu nào đã trả lời rồi bị từ chối hoặc đổi giá trị. Bốn câu giữ trạng thái nhưng đổi các kiểm tra đối chiếu: 613 (IJC riêng, dòng lưu chuyển 40 kỳ 2022 và 2018, hai kiểm tra `WARNING` → `PASS`), 862 (DXG dòng 22, một đối chiếu lệch loại bị loại), 915 (HAG dòng 22, một đối chiếu lệch loại bị loại) và 954 (VIF dòng 23, một đối chiếu lệch loại bị loại). IJC so đúng các giá trị −115.274.660.827 và −301.534.111.657 VND, tại p14 t0 r8 c3 của báo cáo riêng 2022 và 2018, khớp cột so sánh 2023 và 2019. Kiểm tra cũ dùng p12, mục `Lợi nhuận khác`. Các cảnh báo khác của bốn câu vẫn còn.

#### File đã sửa, phạm vi và việc còn lại

- `src/ingestion/fact_extractor.py` — cờ ô số, cấu trúc bảng điều chỉnh, lệch theo cột kỳ, và ngữ cảnh bảng.
- `src/financial/semantics.py` — nhận diện dòng tiền theo nhãn và ngữ cảnh, giữ ưu tiên khi nhãn KQKD có thể xác nhận.
- `tests/test_ingestion_ocr_quality.py` — 13 trường hợp kiểm thử từ bố cục OCR. `docs/tasks/k-ingest.md` — báo cáo kết quả. Ba đầu ra `data/processed/{documents.jsonl,tables.jsonl,financial_facts.parquet}` được dựng lại trong clone. Chủ dự án cần dựng lại ở checkout chính sau khi gộp.
- Ba trợ lý Codex chỉ đọc. Một đối chiếu 49 ô U3 và dòng 440, một đối chiếu 48 cặp U4, một đo đường chọn fact K33 và rà soát hai vòng. Vòng hai xác nhận xử lý được tiêu đề HAG mâu thuẫn và gắn cờ theo từng cột. Review khác hãng theo Mục 10 quy tắc 13 thuộc bước bàn giao cho điều phối viên trước khi xin gộp `main`.
- Việc cần quyết định gồm quy tắc xử lý nguồn ngoài bảng cân đối FTS/MBS ở K28 và mức từ chối chênh dòng 440 của GAS 2018 ở K52(c). Quy tắc hiện tại loại fact có cờ khỏi toán hạng. Đường `src/application/service.py::_same_period_facts` vẫn có thể đưa fact có cờ vào dữ kiện phụ của đối chiếu và đồng nhất thức cơ sở. Thay đổi đường này cần phạm vi riêng và phép đo tác động. Các mẫu đã gặp và số đo không loại trừ lỗi OCR có cấu trúc hợp lệ ở nguồn khác.
- Mục 4 (K38, K41) chưa chạy vì K28 còn hai cặp cần quyết định. P5, tập niêm phong, lớp 3, thay nhãn và benchmark ngoài phép đo yêu cầu đều chưa chạy. Giữ thay đổi chưa commit theo yêu cầu. `git diff --check` qua.
- Tài liệu cần đồng bộ khi tiếp nhận gồm `AGENTS.md` Mục 2 (số fact có cờ và độ phủ) và Mục 13 (K27/K28/K33, phần liên quan dòng 440), `README.md` (bảng số fact, độ phủ và mục lỗi mở), `PRODUCT.md` (số fact có cờ), `data/manifests/question_coverage.csv` (ID 6 và 34). `DESIGN.md` mô tả UI nên không có thông số của các phép đo này. Profile dựng dữ liệu giữ nguyên số báo cáo, bảng, fact và lỗi. Manifest silver v2 không đổi.

### Danh sách cặp U4 trên parquet gốc

`p/t/r/c` là trang, bảng, hàng và ô OCR. Năm trong tọa độ là năm lập báo cáo. Cột “Kết luận” chỉ xác nhận con số thuộc chỉ tiêu ghi trên cùng hàng, hoặc nêu phía bị gán sai.

| Mã / phạm vi / năm dữ kiện | Báo cáo thứ nhất | Báo cáo thứ hai | Kết luận |
|---|---|---|---|
| ACV / consolidated / 2019, 131 | 2019 p62/t0/r1/c4 — Phải thu ngắn hạn của khách hàng | 2020 p8/t0/r8/c4 — 1. Phải thu ngắn hạn của khách hàng | Cột `Thay đổi` ở báo cáo thứ nhất là chênh lệch của 2018. Số FY2019 ở báo cáo thứ hai khớp bảng chính FY2019. |
| ACV / separate / 2019, 131 | 2019 p59/t0/r1/c4 — Phải thu ngắn hạn của khách hàng | 2020 p8/t0/r7/c4 — 1. Phải thu ngắn hạn của khách hàng | Cột `Thay đổi` ở báo cáo thứ nhất là chênh lệch của 2018. Số FY2019 ở báo cáo thứ hai khớp bảng chính FY2019. |
| ACV / separate / 2023, 10 | 2023 p10/t0/r3/c3 — 3. Doanh thu thuần về bán hàng và cung cấp dịch vụ (10=01-02) | 2024 p10/t0/r11/c4 — Giảm, (Tăng) hàng tồn kho | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| ACV / separate / 2023, 10 | 2023 p11/t0/r12/c2 — Thay hàng tồn kho | 2024 p9/t0/r3/c4 — Doanh thu thuần bán hàng và cung cấp dịch vụ | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| ASM / consolidated / 2020, 61 | 2020 p14/t0/r11/c3 — Ảnh hưởng của thay đổi tỷ giá hối đoái quy đổi ngoại tệ | 2021 p12/t0/r20/c4 — 18. Lợi nhuận kế toán sau thuế của công ty mẹ | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| BVH / consolidated / 2017, 61 | 2017 p18/t0/r8/c3 — Ảnh hưởng của thay đổi tỷ giá hối đoái quy đổi ngoại tệ | 2018 p16/t0/r5/c4 — LỢI NHUẠN SAU THUẾ CỦA CHỦ SỞ HỦU TẬP ĐOÀN | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| BVH / consolidated / 2019, 47 | 2019 p13/t0/r17/c3 — Lợi nhuận khác \( (47 = 47.1 + 47.2) \) | 2020 p13/t0/r14/c4 — Chi phí quản lý doanh nghiệp | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| DLG / separate / 2016, 25 | 2016 p11/t0/r9/c3 — 8. Chi phí bán hàng | 2017 p12/t0/r15/c4 — 5. Tiền chi đầu tư góp vốn vào đơn vị khác | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| DLG / separate / 2016, 25 | 2016 p12/t0/r15/c3 — 5. Tiền chỉ đầu tư góp vốn vào đơn vị khác | 2017 p11/t0/r9/c4 — 8. Chi phí bán hàng | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| DLG / separate / 2020, 25 | 2020 p13/t0/r9/c3 — 8. Chi phí bán hàng | 2021 p15/t0/r27/c4 — 5. Tiền chỉ đầu tư góp vốn vào đơn vị khác | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| DLG / separate / 2020, 25 | 2020 p14/t0/r15/c4 — Tiền chi đầu tư góp vốn vào đơn vị khác | 2021 p14/t0/r10/c4 — 8. Chi phí bán hàng | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| DNH / separate / 2022, 100 | 2022 p6/t0/r2/c3 — Tài sản ngắn hạn(100 = 110 +120 + 130 + 140 + 150) | 2023 p7/t0/r1/c5 — TÀI SẢN NGĂN HẠN | Ô báo cáo thứ nhất có dấu phẩy OCR. Số đúng được tổng thành phần và báo cáo kỳ sau xác nhận là 2.203.999.726.947 VND. |
| DTK / consolidated / 2023, 40 | 2023 p11/t0/r14/c4 — Lợi nhuận khác | 2024 p15/t0/r8/c4 — Lưu chuyển tiền thuần từ hoạt động tài chính | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| FOX / consolidated / 2019, 61 | 2019 p11/t0/r10/c2 — Ảnh hưởng của thay đổi tỷ giá hồi đoái quy đổi ngoại tệ | 2020 p9/t0/r20/c5 — Lợi nhuận sau thuế của cổ đông Công ty mẹ | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| FOX / consolidated / 2019, 61 | 2019 p9/t0/r20/c4 — Lợi nhuận sau thuế của cổ đông Công ty mẹ | 2020 p11/t0/r9/c4 — Ảnh hưởng của thay đối tỷ giá hối đoái quy đổi ngoại tệ | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| FOX / separate / 2016, 26 | 2016 p30/t0/r10/c2 — 9. Chi phí quản lý doanh nghiệp | 2017 p32/t0/r25/c3 — 6. Tiền thu hồi đầu tư vốn vào đơn vị khác | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| FOX / separate / 2016, 26 | 2016 p31/t0/r24/c2 — 5. Tiền thu hồi đầu tư vốn vào đơn vị khác | 2017 p31/t0/r10/c3 — 9. Chi phí quản lý doanh nghiệp | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| FTS / other / 2022, 40 | 2022 p13/t0/r30/c3 — Cộng chi phí hoạt động (40 = 21-&gt;32) | 2023 p16/t0/r21/c4 — - Tăng giảm các tài sản khác | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| FTS / other / 2022, 40 | 2022 p16/t0/r21/c3 — - Tăng giảm các tài sản khác | 2023 p13/t0/r30/c4 — Cộng chi phí hoạt động (40 = 21-&gt;32) | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| FTS / other / 2023, 013 | 2023 p11/t0/r14/c3 — 13. Tài sản tài chính được hưởng quyền của CTCK | 2024 p9/t0/r14/c4 — 13. Tài sản tài chính được hưởng quyền của CTCK | Báo cáo thứ nhất là 10.000 VND, khớp hai thuyết minh. Ô báo cáo thứ hai ghi 10.000.000 VND. |
| GAS / separate / 2024, 40 | 2024 p13/t0/r31/c2 — Lưu chuyển thuần từ hoạt động tài chính | 2025 p11/t0/r13/c4 — 12. (Lỗ)/lợi nhuận khác (40=31-32) | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| GEE / separate / 2022, 08 | 2022 p13/t0/r9/c3 — Lợi nhuận từ hoạt động kinh doanh trước thay đổi vốn lưu động | 2023 p14/t0/r9/c4 — Lợi nhuận từ hoạt động kinh doanh trước thay đổi vốn lưu động | Ô báo cáo thứ hai có dấu phẩy OCR. Số đúng theo dòng gốc và tổng thành phần là −79.140.495.280 VND. |
| GEX / separate / 2016, 22 | 2016 p10/t0/r24/c3 — Tiền thu từ thanh lý, nhượng bán tài sản cố định và các tài sản dài hạn khác | 2017 p11/t0/r7/c4 — 7. Chi phí tài chính | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| GEX / separate / 2016, 22 | 2016 p9/t0/r8/c3 — 7. Chi phí tài chính | 2017 p12/t0/r20/c4 — Tiền thu từ thanh lý, nhượng bản TSCĐ và các tài sản dài hạn khác | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| KBC / consolidated / 2022, 22 | 2022 p15/t0/r7/c3 — 7. Chi phí tài chính | 2023 p16/t0/r17/c4 — Tiền thu do thanh lý, nhượng bán TSCĐ và các tài sản dài hạn khác | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| KBC / separate / 2022, 31 | 2022 p14/t0/r12/c3 — 11. Thu nhập khác | 2023 p16/t0/r2/c4 — Tiền thu từ phát hành cổ phiếu | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| KBC / separate / 2022, 31 | 2022 p16/t0/r2/c3 — Tiền thu từ phát hành cổ phiếu | 2023 p14/t0/r12/c4 — 11. Thu nhập khác | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| MBS / other / 2016, 023 | 2016 p10/t0/r17/c4 — TSTC chờ về của Nhà đầu tư | 2017 p9/t0/r19/c5 — TSTC chờ về của Nhà đầu tư | Các nguồn ngoài bảng cân đối mâu thuẫn; chưa xác lập được giá trị cùng kỳ. |
| MBS / other / 2022, 01 | 2022 p17/t0/r2/c3 — 1. Tiền thu bán chứng khoán môi giới cho khách hàng | 2023 p11/t0/r2/c5 — Lãi từ các tài sản tài chính ghi nhận thông qua lãi/lỗ (FVTPL) | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| NLG / consolidated / 2020, 03 | 2020 p12/t0/r4/c3 — (Hoàn nhập dự phòng) dự phòng | 2021 p12/t0/r4/c4 — Dự phòng (hoản nhập dự phòng) | Ô báo cáo thứ nhất nằm sai dòng sau khi OCR dính ô; báo cáo thứ hai xác nhận −864.348.250 VND. |
| PDR / separate / 2015, 31 | 2015 p10/t0/r12/c3 — 11. Thu nhập khác | 2016 p7/t0/r32/c4 — 1. Đầu tư vào công ty con | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| PVT / separate / 2016, 10 | 2016 p7/t0/r2/c3 — 2. Doanh thu thuần về bán hàng và cung cấp dịch vụ (10=01) | 2017 p8/t0/r11/c3 — - Giảm/(Tăng) hàng tôn kho | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| PVT / separate / 2016, 10 | 2016 p8/t0/r11/c2 — - Tăng hàng tồn kho | 2017 p7/t0/r2/c4 — 2. Doanh thu thuần về bán hàng và cung cấp dịch vụ (10=01) | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| SAM / separate / 2015, 312 | 2015 p9/t0/r4/c4 — 2. Người mua trả tiền trước ngắn hạn | 2016 p6/t0/r4/c4 — 2. Người mua trả tiền trước ngắn hạn | Số đầu năm trong báo cáo thứ nhất và số so sánh đầu năm trong báo cáo thứ hai là hai thời điểm khác nhau. |
| SJG / separate / 2019, 22 | 2019 p14/t0/r23/c3 — 2. Tiền thu từ thanh lý, nhượng bán tài sản cố định và các tài sản dài hạn khác | 2020 p14/t0/r7/c5 — Chi phí tài chính | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| SJG / separate / 2020, 22 | 2020 p14/t0/r7/c4 — Chi phí tài chính | 2021 p14/t0/r23/c4 — 2. Tiền thu từ thanh lý, nhượng bán tải sản cố định và các tải sản dài hạn khác | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| SJG / separate / 2020, 22 | 2020 p15/t0/r24/c3 — 2. Tiền thu từ thanh lý, nhượng bán tài sản cố định và các tài sản dài hạn khác | 2021 p13/t0/r7/c5 — Chi phí tài chính | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| SSI / consolidated / 2018, 41 | 2018 p16/t0/r2/c3 — 1. Chênh lệch lãi tỷ giả hối đoái đã và chưa thực hiện | 2019 p21/t0/r2/c4 — Tiền gửi ngân hàng cuối năm: | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| SSI / consolidated / 2018, 41 | 2018 p21/t0/r2/c3 — Tiền gửi ngân hàng cuối năm: | 2019 p16/t0/r2/c4 — 1. Chênh lệch lãi tỷ giá hối đoái đã và chưa thực hiện | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| SSI / separate / 2022, 41 | 2022 p20/t0/r26/c3 — (Giảm)/tăng chi phí phải trả (không bao gồm chi phí lãi vay) | 2023 p22/t0/r2/c4 — Tiền gửi ngân hàng cuối năm: | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| SSI / separate / 2022, 41 | 2022 p23/t0/r2/c3 — Tiền gửi ngân hàng cuối năm: | 2023 p19/t0/r28/c4 — Tăng/(giảm) chi phí phải trả (không bao gồm chi phí lãi vay) | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| VIC / consolidated / 2024, 02 | 2024 p13/t0/r2/c3 — 2. Các khoản giảm trừ doanh thu | 2025 p15/t0/r3/c4 — Khấu hao tài sản cố định hữu hình và bất động sản đầu tư, hao môn tài sản cố định vô hình (bao gồm phân bổ lợi thế thương mai) | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| VIC / consolidated / 2024, 02 | 2024 p15/t0/r3/c3 — Khấu hao tài sản cố định hữu hình và bất động sản đầu tư, hao mòn tài sản cố định vô hình (bao gồm phân bổ lợi thể thương mại) | 2025 p13/t0/r2/c4 — 2. Các khoản giảm trừ doanh thu | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| VNM / consolidated / 2018, 25 | 2018 p10/t0/r10/c3 — Chi phí bán hàng | 2019 p13/t0/r7/c4 — Tiền chi đầu tư góp vốn vào đơn vị khác | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |
| VNM / consolidated / 2018, 25 | 2018 p13/t0/r7/c3 — Tiền chi đầu tư góp vốn vào đơn vị khác | 2019 p10/t0/r10/c4 — Chi phí bán hàng | Hai giá trị thuộc hai chỉ tiêu khác nhau có cùng mã dòng. |

### Danh sách ô U3 trên parquet gốc

| Báo cáo | Mã dòng · ô gốc | Kết quả |
|---|---|---|
| AAA 2020 consolidated | 110 · p8/t0/r2/c3, 110 · p8/t0/r2/c4, 120 · p8/t0/r5/c4, 132 · p8/t0/r10/c3, 150 · p8/t0/r17/c3, 150 · p8/t0/r17/c4 | Gắn `glued_numeric_cell` |
| AAA 2023 consolidated | 03 · p13/t0/r4/c2 | Gắn `glued_numeric_cell` |
| ACV 2022 aggregated | 22 · p10/t0/r7/c3, 22 · p10/t0/r7/c4 | Gắn `glued_numeric_cell` |
| ACV 2022 consolidated | 61 · p11/t0/r1/c3, 61 · p11/t0/r1/c4 | Gắn `glued_numeric_cell` |
| BAF 2024 separate | 31 · p13/t0/r2/c3 | Gắn `glued_numeric_cell` |
| DBC 2017 consolidated | 26 · p12/t0/r24/c3, 26 · p12/t0/r24/c4 | Gắn `glued_numeric_cell` |
| DXS 2020 consolidated | 26 · p11/t0/r21/c3, 26 · p11/t0/r21/c4 | Gắn `glued_numeric_cell` |
| DXS 2024 consolidated | 01 · p15/t0/r1/c3 | Gắn `glued_numeric_cell` |
| GEG 2017 consolidated | 01 · p10/t0/r1/c5 | Gắn `glued_numeric_cell` |
| GEX 2018 consolidated | 02 · p14/t0/r3/c5 | Gắn `glued_numeric_cell` |
| HAG 2018 consolidated | 02 · p14/t0/r3/c3, 02 · p14/t0/r3/c4 | Gắn `glued_numeric_cell` |
| HAG 2020 consolidated | 02 · p16/t0/r3/c3 | Gắn `glued_numeric_cell` |
| HAG 2022 consolidated | 06 · p13/t0/r7/c4 | Gắn `glued_numeric_cell` |
| HBC 2015 consolidated | 02 · p12/t0/r3/c4 | Gắn `glued_numeric_cell` |
| HDG 2020 consolidated | 09 · p15/t0/r8/c4 | Gắn `glued_numeric_cell` |
| HDG 2021 consolidated | 11 · p15/t0/r11/c3 | Gắn `glued_numeric_cell` |
| HDG 2025 separate | 08 · p13/t0/r7/c4 | Gắn `glued_numeric_cell` |
| HPX 2020 consolidated | 26 · p16/t0/r22/c3, 26 · p16/t0/r22/c4 | Gắn `glued_numeric_cell` |
| KBC 2015 consolidated | 04 · p14/t0/r5/c4, 12 · p14/t0/r12/c4 | Gắn `glued_numeric_cell` |
| KBC 2020 consolidated | 08 · p14/t0/r7/c4 | Gắn `glued_numeric_cell` |
| MBS 2019 | 008 · p12/t0/r7/c3 | Gắn `glued_numeric_cell` |
| MBS 2020 | 008 · p12/t0/r7/c3, 008 · p12/t0/r7/c4 | Gắn `glued_numeric_cell` |
| MWG 2018 consolidated | 02 · p10/t0/r3/c3, 02 · p10/t0/r3/c4, 09 · p10/t0/r9/c3 | Gắn `glued_numeric_cell` |
| NLG 2015 consolidated | 02 · p12/t0/r3/c4 | Gắn `glued_numeric_cell` |
| NLG 2020 consolidated | 02 · p12/t0/r3/c4 | Gắn `glued_numeric_cell` |
| NLG 2023 separate | 26 · p12/t0/r20/c3, 26 · p12/t0/r20/c4 | Gắn `glued_numeric_cell` |
| PDR 2015 separate | 02 · p11/t0/r3/c4 | Gắn `glued_numeric_cell` |
| PDR 2022 separate | 26 · p11/t0/r18/c3, 26 · p11/t0/r18/c4 | Gắn `glued_numeric_cell` |
| TTF 2025 separate | 25 · p11/t0/r19/c4 | Gắn `glued_numeric_cell` |
| VIF 2020 consolidated | 02 · p15/t0/r3/c4, 11 · p15/t0/r11/c4 | Gắn `glued_numeric_cell` |
| VRE 2017 consolidated | 08 · p13/t0/r8/c4 | Gắn `glued_numeric_cell` |
