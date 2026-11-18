# Task k-verify-ui: verification checks and answer display (K34, K35, K29, K30, K31)

- Requested by the owner on 2026-11-18 as a standalone Codex session running in parallel with a Claude Code coordinator that has two other Codex batches open (see "Files owned" below). Codex may use its own GPT sub-agents under `AGENTS.md` Section 10 rule 12.
- Checkout: `E:\Project\finrag-clones\k-verify-ui` (independent clone, no remote), branch `codex/k-verify-ui`, base `b13a3a4`.
- Interpreter: `E:\Project\finrag-clones\_py311\python.exe` (portable Python 3.11.9 with the project's packages). The project `.venv` does not start inside the Codex sandbox (exit 103). `import src` resolves inside this clone. `scripts/codex_workspace.py preflight --worker` does not apply (not a linked worktree); the data was copied with that helper's allowlist and development-ID filter (766 IDs). No `.env`, LLM cache or sealed holdout; layer 3 is off.
- Sub-agents that edit files need their own checkout; do not let two agents write or test this clone at the same time.

Follow `AGENTS.md` in full (read it with your file tools; the automatic load is truncated).

## Files owned (do not edit anything else)

This task: `src/financial/verification.py`, `src/financial/result.py`, `src/application/models.py`, `src/application/service.py`, `ui/theme.py`, `ui/app.py`, new or existing tests for these, this task file.

Owned by the other open branches (do not edit): `src/financial/resolution.py`, `src/pipeline/query.py`, everything under `src/financial/program/`, `src/financial/semantics.py`, `src/ingestion/**`, `data/processed/**` (no rebuild here), `AGENTS.md`, `README.md`, `PRODUCT.md`, `DESIGN.md`, `docs/**` other than this file. If a fix needs one of these, stop that item and write what is needed in the report.

## Items, in priority order

1. **K34** (SUSPECTED) `input_unit_scales_normalized` (`src/financial/verification.py` around line 770) is emitted as PASS whenever input scales differ, without an independent comparison (principle 23). Confirm with a test. Make it compare independently (for example re-derive each operand's normalized value from its raw value and the scale stated on its own row/table) or report NOT_RUN/WARNING; a check that proves nothing must not be PASS. Never loosen another check.
2. **K35** (SUSPECTED) `_verify_comparative_consistency` allows 1.0 VND, but a figure stated in millions in one report and thousands in another differs by rounding. Confirm with a real pair from the parquet. The tolerance must follow the coarser of the two reports' rounding units, and nothing looser; show that real misreads (for example K27/K28 cases) are still caught.
3. **K29** (CONFIRMED) `ui/theme.py` `_build_substituted_formula` takes `evidence[0]` as the current year, but reasoning returns [previous, current] (FPT revenue growth 2024 shows the years swapped). Fix by reading periods from the evidence, not by position.
4. **K30** (CONFIRMED) a difference of two ratios is shown with "%" ("Chênh lệch ROE" FPT 2024 vs 2023 = "0.37%"); it is percentage points ("điểm phần trăm"). Fix in the result/display layer. If the unit is set in `src/financial/program/executor.py`, stop and report (not owned here).
5. **K31** (CONFIRMED) English separators and abbreviations ("997,000 VND", "₫8.94T") and trace steps that show the normalized value next to the source scale (a reader can apply the scale twice). Use Vietnamese number formatting in user-facing text, consistent with `DESIGN.md`; if DESIGN.md does not settle a format choice, pick the plainest unambiguous one and list it in the report for the owner. Do not change stored values, only display.

Not in this task: K32 (planner, owned elsewhere), K36 (semantics, owned elsewhere), K10, K37, K39, K50 (owner decisions), labels, benchmarks, silver, gold, the scorer.

## Rules

Tests first (failing test shown, then fix). Never edit `data/benchmark/**`, `data/processed/gold_drafts/**`, gold files or expected values in existing tests; never weaken a check. No network or LLM calls. Do not push, open a PR or merge. If your sandbox blocks commits, leave changes uncommitted for review; do not work around the sandbox. Changes to `src/financial/verification.py` must be reviewed by an agent of a different vendor before the owner is asked to merge (rule 13); the Claude Code coordinator will do that review.

## Measurement

Before and after: `python -m pytest -rs -q` (pass/fail/skip with reasons), `python scripts/evaluate_verification.py`, `python scripts/evaluate_reasoning.py`, `python scripts/run_question_coverage.py` (layer 3 off), `python scripts/evaluate_silver.py`. Save "before" manifests outside `data/manifests/`. Report every development question whose status changed, by ID, with the reason.

## Report (write it here, in Vietnamese)

Per item: reproduction, cause, fix, files, tests, anything not done. Then commands and results, status transitions, risks, docs now stale.

### Báo cáo

**Nhánh và môi trường**  
Clone `E:\Project\finrag-clones\k-verify-ui`, nhánh `codex/k-verify-ui`, base và HEAD `b13a3a45d2651438d2631504121f8e882e9c5883`. Dùng `E:\Project\finrag-clones\_py311\python.exe` (Python 3.11.9), `src` được import từ clone này. Mọi phép đo chạy offline với lớp 3 tắt. Dùng bản sao dữ liệu phát triển có sẵn. Đã kiểm tra đủ đầu vào và đúng tập 766 ID theo metadata tại HEAD, SHA-256 `1ac90b733499642817a34bc63326d7ab932b79a8ca77de69a4d0ff72fb5721d6`. Tham số `--require-regression-data` của công cụ preflight yêu cầu linked worktree. Với clone độc lập, dùng `preflight --require-data --python $taskPython` và gọi trực tiếp `development_metadata`, `filtered_questions(..., exact=True)`, kiểm tra silver v2 riêng trước cả hai lượt đo.

#### K34 · Đã sửa

- Test tái hiện `input_unit_scales_normalized` ghi `PASS` chỉ vì hai toán hạng có `unit_scale` khác nhau, kể cả khi thiếu nguồn đối chiếu, nguồn đối chiếu có sai lệch hệ số hoặc nguồn thuộc cùng năm báo cáo.
- `src/financial/verification.py` chỉ cấp `PASS` khi từng giá trị đã quy đổi xuất hiện trong dấu vết tính toán và khớp chính xác với số liệu từ báo cáo khác, cùng doanh nghiệp, kỳ tài chính, phạm vi, loại báo cáo, mã dòng và nhãn. Mỗi toán hạng cần ít nhất một nguồn đối chiếu dùng đơn vị khác có khai báo. Trường hợp thiếu điều kiện đối chiếu trả `NOT_RUN` mức `INFO`. Đây là kiểm tra chéo giữa các báo cáo, vẫn có thể bỏ sót lỗi OCR hoặc sai kỳ xuất hiện ở cả hai nguồn. Dung sai và các kiểm tra đối chiếu sẵn có không bị thay đổi.
- `tests/test_verification_m2b.py` thêm bốn biến thể. Trên mã gốc, ba ca yêu cầu `NOT_RUN` thất bại vì nhận `PASS`. Trên mã sửa, bốn ca đạt. Fixture F06 cũ được bổ sung dấu vết và báo cáo đối chiếu để tiếp tục kiểm thử một `PASS` mức `INFO` hợp lệ. Các assert cũ được giữ nguyên.

#### K35 · Dừng ở quyết định chính sách

- Tái hiện trên parquet bằng `VerificationEngine._verify_comparative_consistency`. VIC hợp nhất, dòng 11 năm tài chính 2018, fact `VIC_financial_statements_2018_consolidated_p12_t0_r4_c3` là `−92.971.050.559.634 đồng`. Fact `VIC_financial_statements_2019_consolidated_p85_t0_r3_c2` là `−92.971.051 triệu đồng`, chênh `440.366 đồng` sau quy đổi. Kiểm tra `comparative_reconciliation_11_2018` phát `WARNING` do ngưỡng 1 đồng. Cặp thực này dùng đồng và triệu đồng. Lượt tìm cặp nghìn–triệu khớp chính xác nhãn chưa tìm thấy ví dụ.
- Cần chủ dự án chốt biên chấp nhận theo nửa bước làm tròn của đơn vị thô hơn hay theo cả bước. Với đơn vị triệu, hai cách tương ứng 500.000 và 1.000.000 đồng. Cặp trên lọt cả hai ngưỡng nên dữ liệu này chưa phân định lựa chọn. Chưa sửa K35 và chưa đo một ngưỡng mới trên các ca đọc sai.
- Đối chứng với ngưỡng hiện hành sau thay đổi K34. FPT 2018 EPS (K41) vẫn phát `comparative_reconciliation_70_2018` ở mức `WARNING` với 33 và 3.546 đồng, chênh 3.513 đồng. Tổng nguồn vốn GAS 2015 (K27) vẫn `REJECTED` qua kiểm tra đẳng thức đã có. Hai đối chứng trên xác nhận hành vi hiện hành.

#### K29 · Đã sửa

- `Tăng trưởng doanh thu FPT năm 2024` trả dẫn chứng theo thứ tự 2023, 2024. UI trước đó lấy phần tử đầu làm kỳ hiện tại và dùng số của năm 2024 làm mẫu.
- `ui/theme.py` xác định kỳ bằng `fiscal_year`. Phép thế số hiện lấy `(62.848.794.351.367 − 52.617.900.827.385) ÷ 52.617.900.827.385`, hiển thị `+19,44%`. Kỳ gốc âm được hiển thị bằng trị tuyệt đối ở mẫu theo công thức đang dùng. Với hai niên độ trùng nhau, UI hiển thị công thức ký hiệu.
- AppTest trong `tests/test_verify_ui_display.py` thất bại trên mã gốc ở thứ tự kỳ. Test đạt sau sửa và kiểm tra luôn số kỳ gốc xuất hiện ở mẫu.

#### K30 · Dừng ngoài phạm vi sở hữu

- `Chênh lệch ROE FPT năm 2024 so với năm 2023` tái hiện giá trị `0,0037075794244749716` tỷ số, hiển thị `0.37%` trước khi Việt hóa và `0,37%` trên UI sau khi Việt hóa. Đơn vị mong muốn là điểm phần trăm.
- `src/financial/program/planner.py:328,365` tạo chương trình `diff` với đơn vị của chỉ tiêu là `ratio`. `src/financial/program/executor.py:119–134` gán `program.unit` cho bước tính và kết quả. Dừng theo điều kiện trong task vì đơn vị bước và đơn vị kết quả do executor ngoài phạm vi sở hữu ghi. Cần nhánh sở hữu phần program xử lý hợp đồng đơn vị cho phép trừ hai tỷ số.

#### K31 · Đã sửa ở Streamlit

- VRE 2024 tái hiện chuỗi `₫8.94T`, giá trị nguồn `8.939.117` theo đơn vị triệu đồng và đầu ra `8.939.117.000.000` sau khi áp dụng hệ số `1.000.000`.
- `src/application/models.py`, `ui/app.py` và `ui/theme.py` dùng dấu chấm nhóm nghìn, dấu phẩy thập phân và tên đơn vị tiếng Việt. Giá trị tiền rút gọn từ một triệu hoặc một tỷ có hai chữ số thập phân. Ví dụ VRE hiển thị `8.939,12 tỷ đồng`, giá trị đầy đủ `8.939.117.000.000 đồng` và ô nguồn `8.939.117 triệu đồng`. Dấu vết ghi rõ giá trị đã quy đổi và `unit_scale` là hệ số đã áp dụng. Vị trí nội địa hóa là bản DTO dùng để hiển thị trong Streamlit. DTO mặc định từ `FinRAGApplication.ask()` và chuỗi thông báo kỹ thuật của verifier vẫn theo hợp đồng hiện có. Các giá trị số, đơn vị lưu trữ và trích dẫn nguồn được bảo toàn.
- AppTest thất bại trên mã gốc ở chuỗi tiền và đạt sau sửa. Test kiểm tra đồng thời số nguồn, số đã quy đổi, hệ số và nhãn bước tính. AppTest khởi tạo `FinRAGApplication` trực tiếp để chạy offline và độc lập với cấu hình cá nhân.

#### Lệnh đo và kết quả

Đầu ra nằm trong `before/` và `after/` dưới `C:\Users\admin\AppData\Local\Temp\finrag-k-verify-ui-512e28f4769641b29f90998425ebfdef`. Dùng cùng interpreter cho cả hai lượt. Chuyển đường dẫn manifest sang thư mục tạm và gọi hàm `run_coverage` từ script với `output_csv_path` tường minh.

| Lệnh, tất cả dùng Python đã chỉ định | Trước | Sau |
|---|---:|---:|
| `-m pytest -rs -q -p no:cacheprovider` | 1.246 đạt, 0 lỗi, 1 skip | 1.252 đạt, 0 lỗi, 1 skip |
| `scripts/evaluate_verification.py --manifest-path <phase>/verification.json` | 30/30 hợp lệ được chấp nhận, 30/30 biến thể bị từ chối | 30/30 và 30/30 |
| `scripts/evaluate_reasoning.py --manifest-path <phase>/reasoning.json` | 25/25 ca hợp lệ đúng, 5/5 ca không hợp lệ bị từ chối | 25/25 và 5/5 |
| `scripts.run_question_coverage.run_coverage(output_csv_path=...)`, lớp 3 tắt | 140/766 có câu trả lời | 140/766 có câu trả lời |
| `scripts/evaluate_silver.py --manifest-path <phase>/silver.json` | 147/148, `verified_wrong=0` | 147/148, `verified_wrong=0` |

- Skip duy nhất ở cả hai lượt là `tests/test_codex_workspace.py:109` do môi trường Windows không tạo được symlink. Cả hai lượt có một cảnh báo ngừng hỗ trợ của pytest ở fixture của `tests/test_program_compare.py`. Lượt pytest cuối chạy 189,80 giây. Lượt test tập trung cho verification, UI, trace và application có 81 ca đạt.
- Đối chiếu theo từng ID phát triển cho kết quả **0 chuyển trạng thái**. Cả hai lượt đều có 101 `SUCCESS`, 39 `WARNING`, 625 `ERROR`, 1 `REJECTED` và 0 `CRASH`. Loại lỗi, chỉ tiêu đã phân giải, trạng thái và số lượng dẫn chứng cũng khớp theo ID. Coverage lần lượt chạy trong 142,98 và 162,50 giây. Đây là số đo của hai lượt chạy trên máy này. Tỷ lệ có câu trả lời đo độ phủ. Hai benchmark reasoning và verification là bộ hồi quy tự soạn.
- Silver v2 khớp theo từng case, với `SV1_0617` là sai lệch duy nhất của scorer ở cả hai lượt. Ứng dụng vẫn `REJECTED` do đẳng thức GAS 2015, scorer ghi `WRONG_REFUSAL`. Silver dùng nhãn do LLM điền, chưa có người xác minh. Theo tập của silver, số ca khớp là 68/68 `dev`, 30/30 `dev_v0` và 49/50 `test`. Đây là kết quả hồi quy phát triển.

#### Bàn giao và tài liệu cần đồng bộ

- Các file sửa gồm `src/financial/verification.py`, `src/application/models.py`, `ui/theme.py`, `ui/app.py`, `tests/test_verification_m2b.py`, `tests/test_verify_ui_display.py` và file task này. `git diff --check` đạt. Phép đo chỉ ghi vào thư mục tạm. Parquet, gold, nhãn, benchmark và manifest trong kho không được sửa.
- Hai sub-agent GPT chỉ đọc để khảo sát K35 và đường hiển thị. Một GPT reviewer xem diff và không ghi nhận lỗi chặn. Review khác hãng theo Mục 10 quy tắc 13 vẫn chờ Claude Code coordinator. Chưa stage hoặc commit vì launcher Windows của sandbox không khởi động được ở chế độ mặc định (`helper_unknown_error`). File được giữ trên nhánh để review. Không push, mở PR hoặc merge.
- Ngoài Files owned, cần cập nhật `AGENTS.md` Mục 13 cho K29, K31, K34 và bằng chứng K35. `DESIGN.md` Mục 5 còn ghi lỗi K29, Mục 4 và Mục 6 cần ghi rõ quy ước hiển thị địa phương và nguồn/hệ số ở dấu vết. `README.md` Mục 7 còn các ví dụ dùng T/B và dấu chấm thập phân, Mục 12 còn liệt kê K29 và K31 trong nhóm lỗi hiển thị. `PRODUCT.md` Mục 6 có thể bổ sung cách đọc giá trị đã quy đổi và nguồn. Số hồi quy lịch sử vẫn có giá trị cho ngày đo được ghi trong tài liệu.
