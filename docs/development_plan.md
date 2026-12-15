# Kế hoạch phát triển FinRAG (từ hiện trạng đến luận văn 2027)

Lập ngày 2026-11-07. Tài liệu này chi tiết hóa Mục 5 của `AGENTS.md`. Nếu hai tài liệu khác nhau, `AGENTS.md` được ưu tiên, và agent phải báo xung đột thay vì tự chọn.

## 0. Cách đọc

### Ký hiệu

| Nhãn | Nghĩa |
|---|---|
| **[AUTO]** | Agent tự làm trọn: đọc code, viết test, code, chạy test, viết báo cáo, commit khi bạn bảo. Bạn không cần biết kế toán. |
| **[DUYỆT]** | Agent dừng lại hỏi bạn một câu có/không, kèm phương án đề xuất. Bạn chỉ cần trả lời. Đây là quyết định chính sách, không phải việc kiểm tra số liệu. |
| **[BẠN]** | Việc agent không làm thay được: tạo tài khoản, giữ bí mật, sao lưu, tìm người duyệt, viết và bảo vệ luận văn. |

Bạn đã nói không có ai duyệt nhãn số liệu. Vì vậy mọi nhãn trong kế hoạch này vẫn là **silver**, không phải gold, và mọi kết quả phải ghi rõ "chưa có người kiểm định nhãn". Bước P6.4 là cách duy nhất để có gold, và đó là tùy chọn.

### Cách giao việc

Mỗi bước có một mã (ví dụ `P2.1`). Để giao, bạn chỉ cần nhắn:

> Làm P2 theo docs/development_plan.md. Tự quyết những gì hợp lý, chỉ hỏi ở các điểm [DUYỆT].

Với mỗi bước, agent đi theo vòng của `AGENTS.md` Mục 10: hiểu → kế hoạch → viết test trước → code → chạy toàn bộ test → báo cáo (tóm tắt, file đổi, lệnh đã chạy, rủi ro, tài liệu bị cũ) → commit khi bạn đồng ý. Agent không bắt đầu giai đoạn kế tiếp khi chưa qua cổng của giai đoạn hiện tại.

### Hiện trạng ngày 2026-12-15

**M4 chưa đạt cổng P5.** Chủ dự án đã chốt P5.6. Lớp 3 tắt cho bản phát hành. P6/M5 chờ duyệt riêng. Xem [quyết định và số liệu tổng hợp](holdout_v1_seal.md#evaluation-log).

### Mốc ban đầu (đo ngày 2026-11-07)

| Hạng mục | Trạng thái |
|---|---|
| Test | 523 passed, 0 skipped (có dữ liệu cục bộ) |
| M0 đến M3 | Xong |
| M4 lớp 1 (catalog 41 dòng) và lớp 2 (template planner) | Xong, không dùng LLM |
| M4 lớp 3 (LLM planner) | Chưa bắt đầu; `src/nlp/llm.py` còn rỗng |
| Khóa API cho LLM | Chưa có file `.env` |
| Độ phủ trên 766 câu phát triển | 111 câu được trả lời (14,5%); đây là độ phủ, không phải độ chính xác |
| Tập niêm phong | 246 câu, chưa có nhãn, chưa chạy lần nào |

Cập nhật 2026-11-09, sau P2: 742 test pass, 0 skip (có dữ liệu cục bộ); `src/nlp/llm.py` đã có lớp gọi LLM nhưng ứng dụng chưa gọi nó; `.env` có khóa Groq dùng được. Các dòng còn lại của bảng là số đo ngày 2026-11-07.

Cập nhật 2026-11-10, sau P3.1–P3.6 và các sửa đổi sau rà soát: 884 test pass, 0 skip (có dữ liệu cục bộ). Lớp 3 (LLM planner) đã xây xong và đã đo, nhưng đang **tắt** trong ứng dụng cho tới khi bạn trả lời P3.7. Khi bật, 129 trong 766 câu phát triển được trả lời (16,8%; trước là 111); đây là độ phủ, không phải độ chính xác. Chi tiết trong `docs/m4_layer_3_report.md`.

Cập nhật 2026-11-11, sau bước sửa trước P4 và hai lần sửa sau rà soát: 985 test pass, 0 skip. Theo quyết định của bạn ngày 2026-11-11: câu hỏi "lợi nhuận trên mỗi cổ phiếu", "EPS" được hiểu là lãi cơ bản trên cổ phiếu và hiện ghi chú giả định; K48 đã sửa; đường cơ sở vẫn trả lời SSI, MBS, FTS, BVH; K49 để bước sau. Câu "LNST trên VCSH" bị từ chối (không tự hiểu là ROE). Không cộng EPS của nhiều công ty hoặc nhiều năm. Câu 657 hỏi "công ty mẹ", được hiểu là báo cáo riêng; báo cáo này không có dòng EPS nên hệ thống trả lời "không tìm thấy số liệu". Độ phủ: 128/766 khi bật lớp 3, 111/766 khi tắt; silver v2 148/148 cả hai chế độ.

Cập nhật 2026-11-10, sau bước sửa trước P4: 921 test pass, 0 skip. Bạn đã trả lời P3.7: **bật lớp 3 trên tập phát triển**, có nhãn "thử nghiệm" trên giao diện; công tắc chỉ nằm trong `.env` của bạn (`FINRAG_LLM_PLANNER=on`), mặc định trong code và `.env.example` vẫn là tắt. Từ nay số đo tham chiếu là số khi bật lớp 3 (báo cáo kèm số khi tắt): 128 trong 766 câu được trả lời khi bật (16,7%), 110 khi tắt; silver v2 148/148 cả hai chế độ, `verified_wrong` 0. Đây là độ phủ, không phải độ chính xác; nhãn silver chưa có người kiểm định.

Cập nhật 2026-11-18, sau khi gộp k-scope, k-verify-ui, k-ingest và k-scope-fix: 1341 test pass, 0 lỗi, 1 skip (test symlink Windows). Fact được dựng lại (K27, K28, K33): 17.418 fact có cờ và không bao giờ dùng để trả lời (trước là 16.415); checkout chính cần chạy lại `python scripts/prepare_data.py`. Từ chối thêm câu dự báo, khuyên đầu tư, chỉ tiêu kế hoạch và câu có ngưỡng (K53, K51d); siết kiểm tra dòng 440 và thêm đẳng thức tổng phụ (K52); kiểm tra hệ số đơn vị chỉ PASS khi báo cáo khác xác nhận (K34); giao diện hiện số kiểu Việt Nam và sửa thứ tự năm trong công thức tăng trưởng (K31 một phần, K29). Độ phủ khi tắt lớp 3: 141/766 (18,4%); khi bật lớp 3: **chưa đo lại** (157/766 là số trước các thay đổi này). Silver v2 147/148, `verified_wrong` 0, khi tắt lớp 3. Còn chờ bạn: đo lớp 3, quyết định về dòng có giá trị 0 bị bỏ (K52), nguồn ngoài bảng cân đối FTS/MBS (K28), dung sai K35.

Cập nhật 2026-11-22, sau P4.5 (đã gộp vào `main` 2026-11-21, bf0e184) và P4.2 (nhánh `p4-2-series`): 1554 test pass, 0 lỗi, 1 skip (test symlink Windows) trên nhánh P4.2; `main` sau P4.5: 1499 pass, 1 skip (số do worker chạy, Python 3.11.9). Độ phủ khi tắt lớp 3: **166/766 (21,7%, Wilson 95% 18,9–24,7%)**, từ 141; đây là độ phủ, không phải độ chính xác. Khi bật lớp 3: **chưa đo lại từ 2026-11-15** (157/766 lúc đó). Silver v2 147/148, `verified_wrong` 0, khi tắt lớp 3; câu trượt vẫn là 617. Checkout chính đã có bản dựng lại của k-ingest (365.954 dòng, 17.418 có cờ). Tập niêm phong: hai câu 3 và 5 đã bị lộ cho một agent chỉ-đọc ngày 2026-11-19 và bị loại, nên P5 đo 244 câu (`docs/holdout_v1_seal.md`).

655 câu phát triển còn bị từ chối. Lý do lớn nhất theo `data/manifests/question_coverage.csv`:

| Lý do từ chối | Số câu (xấp xỉ) |
|---|---:|
| Câu hỏi về nhiều công ty | 245 |
| Chỉ tiêu chưa hỗ trợ hoặc không nhận ra | 174 |
| Nhiều kỳ hoặc chuỗi thời gian | 138 |
| Mã thuộc ngân hàng, công ty tài chính (dữ kiện đã nạp ở pha 1; mười chỉ tiêu trả lời được từ pha 2 trên nhánh `banks-answer`, chưa gộp, K17) | khoảng 90 |
| Khác (không thấy số liệu, thiếu mã, mâu thuẫn số liệu) | còn lại |

Các nhóm này chồng lấn nhau, nên tổng không bằng 655.

---

## 1. Lộ trình tổng quát

| Giai đoạn | Mục tiêu | Mốc trong AGENTS.md | Phần tự động | Phần của bạn |
|---|---|---|---|---|
| **P0** | Chuẩn bị | — | Kiểm tra khóa API | Tạo khóa API, sao lưu dữ liệu |
| **P1** | Dọn nợ nhỏ | — | Toàn bộ | Duyệt giao K24 |
| **P2** | Lớp gọi LLM | M4 | Toàn bộ | — |
| **P3** | LLM planner (lớp 3) | M4 | Toàn bộ | Duyệt bật lớp 3 trên tập phát triển |
| **P4** | Mở rộng độ phủ | M4 | Toàn bộ | Duyệt từng hướng mở rộng |
| **P5** | Đóng băng và đo tập niêm phong | Cổng M4 | Gán nhãn, chấm điểm | Duyệt chính sách cổng, quyết định bật lớp |
| **P6** | Bộ đánh giá và ablation | M5 | Gần như toàn bộ | Tùy chọn: tìm người duyệt gold |
| **P7** | Thí nghiệm và phân tích lỗi | M6 | Toàn bộ | Duyệt chi phí API nếu vượt gói miễn phí |
| **P8** | Hoàn thiện sản phẩm và tái lập | — | Toàn bộ | Quyết định công khai repo |
| **P9** | Mở rộng phạm vi (tùy chọn) | Deferred | Toàn bộ | Duyệt từng hạng mục |
| **P10** | Luận văn | — | Bản nháp kỹ thuật | Viết, làm việc với giảng viên, bảo vệ |
| **P11** | Nền tảng mở rộng (tầng A) | Deferred | Gần như toàn bộ | Duyệt bắt đầu phần mở rộng, chọn hạng mục |
| **P12** | Phân tích tài chính xác định (tầng B) | Deferred | Toàn bộ | Duyệt danh sách chỉ số, tên gọi, nguồn phân ngành |
| **P13** | Multi-agent phân tích có cổng kiểm chứng (tầng C) | Deferred | Toàn bộ | Duyệt thiết kế, chi phí API, bật trên UI |
| **P14** | Tín hiệu và khuyến nghị đầu tư (tầng D, nghiên cứu) | Deferred | Code, backtest | Kiểm tra pháp lý, duyệt nguồn dữ liệu giá |
| **P15** | Nghiên cứu mở rộng (tầng E) | Deferred | Toàn bộ | Duyệt chi phí GPU/API |
| **P16** | Sản phẩm hóa (tầng F) | Deferred | Toàn bộ | Duyệt API, triển khai, dữ liệu trực tuyến |

Thứ tự đề xuất: P0 → P1 → P2 → P3 → P4 → P5 → P6 → P7 → P8 → P10. P9 chỉ làm khi còn thời gian và bạn đồng ý.

**Roadmap cơ bản là P0 đến P8.** Phần mở rộng P11 đến P16 chỉ bắt đầu sau khi P0 đến P8 xong và bạn duyệt ở P11.0. Thứ tự trong phần mở rộng: P11 → P12 → P13 → P14; P15 có thể chạy song song với P12 và P13; P16 làm sau P13. P10 (luận văn) có thể viết song song với phần mở rộng; phần nào vào luận văn do bạn quyết ở P11.0.

Nếu thiếu thời gian, điểm dừng an toàn là sau P7: hệ thống chạy được, có số đo và có phân tích lỗi đủ cho một luận văn.

---

## P0. Chuẩn bị

| Bước | Nhãn | Việc |
|---|---|---|
| P0.1 | **[BẠN]** | Tạo khóa API Groq (`https://console.groq.com/keys`, có gói Free) và dán vào dòng `GROQ_API_KEY` trong `.env`. Không gửi khóa qua chat, không commit. Ngày 2026-11-08 agent đã tạo sẵn `.env` theo `.env.example` (nhà cung cấp, địa chỉ API và model đã điền), và bạn đồng ý dùng Groq trước thay cho Cerebras: Cerebras nay đòi thêm thẻ để nhận 5 USD dùng một lần, hết hạn sau 30 ngày; OpenRouter cần nạp credit. Groq bị chặn trên một số mạng, nhưng mạng của máy bạn gọi được (kiểm tra cùng ngày). Có trả phí cho P3 hay không sẽ quyết sau khi đo lượng token thật. |
| P0.2 | **[AUTO]** | Chạy `python scripts/check_llm_key.py` để xác nhận khóa dùng được. Khóa không bao giờ được in ra. Xong 2026-11-09: khóa Groq dùng được; chạy lại cùng ngày sau khi chuyển bộ đọc `.env` vào `src/nlp/`, lệnh in `GROQ_API_KEY: hợp lệ. Có 11 model.` |
| P0.3 | **[BẠN]** | Sao lưu ra ổ đám mây hoặc USB: `data/processed/holdout/holdout_v1_ids.json` (mất file này là mất tập niêm phong), `data/processed/gold_drafts/`, và `data/external/`. Các thư mục này bị gitignore nên không có trên GitHub. |
| P0.4 | **[AUTO]** | Ghi mã SHA-256 của file holdout vào báo cáo để kiểm tra lại bản sao lưu về sau. Xong 2026-11-09: SHA-256 của `data/processed/holdout/holdout_v1_ids.json` là `798d30d01c10a76f43d594141a912f02b9f3ab47bcbaaa9d7ae367f3af2d4c69`. Mã niêm phong (SHA-256 của danh sách ID đã sắp xếp) vẫn khớp `ad52a238…` trong `docs/holdout_v1_seal.md`. Bản sao lưu đúng khi file của nó cho ra cùng mã SHA-256 này. |

**Xong khi:** khóa dùng được và bạn đã sao lưu.

---

## P1. Dọn nợ nhỏ

| Bước | Nhãn | Việc |
|---|---|---|
| P1.1 | **[DUYỆT]** | Giao K24 (mã viết thường như `fpt` không nhận ra) vào giai đoạn này? Đề xuất: **có**, chỉ nhận mã viết thường khi mã đó có trong danh sách 100 mã đã biết, để tránh nhận nhầm từ tiếng Việt. Bạn đã đồng ý ngày 2026-11-08. |
| P1.2 | **[AUTO]** | Sửa K24 trong `src/pipeline/query.py`, viết test trước, chạy lại báo cáo độ phủ và báo cáo các câu đổi trạng thái. Xong 2026-11-08. |
| P1.3 | **[AUTO]** | Đồng bộ tài liệu đã cũ: `AGENTS.md` Mục 2 còn ghi "không có program/DSL layer"; danh sách placeholder rỗng cần cập nhật. Kiểm tra README, PRODUCT.md, DESIGN.md theo Mục 9. Xong 2026-11-08: AGENTS.md Mục 2, PRODUCT.md (phạm vi lớp program, số dữ kiện, trạng thái mốc), README, DESIGN.md; ghi thêm K42. |
| P1.4 | **[AUTO]** | Thêm CI (GitHub Actions) chạy test trên mini fixture, để repo sạch vẫn có test chạy được thay vì bị skip (K12). CI đã có từ 2026-11-02 (`.github/workflows/ci.yml`). Kiểm tra lại 2026-11-08 trên bản clone sạch với môi trường mới: 506 test chạy, 65 skip có lý do, 0 fail. |
| P1.5 | **[AUTO]** | Sửa K26: số liệu trên mỗi cổ phiếu (EPS) bị nhân theo đơn vị của bảng, ví dụ HAG 2024 ra 997.000 đồng thay vì 997 đồng mà vẫn VERIFIED. Bạn duyệt làm trước các bước khác ngày 2026-11-08. Xong cùng ngày: test viết trước, sửa phần trích xuất, dựng lại dữ liệu, so sánh trước và sau. |
| P1.6 | **[AUTO]** | Sửa K40: ba câu giao diện nói quá mức kiểm chứng; chi tiết ở K40 trong `AGENTS.md`. Bạn duyệt ngày 2026-11-08. Xong cùng ngày. |

**Xong khi:** toàn bộ test pass, số skip được báo, tài liệu không còn mâu thuẫn với code.

---

## P2. Lớp gọi LLM (`src/nlp/llm.py`)

Mục tiêu: một lớp gọi LLM nhỏ, kiểm thử được, không có đường lui thầm lặng.

| Bước | Nhãn | Việc |
|---|---|---|
| P2.1 | **[AUTO]** | Định nghĩa giao diện `LLMProvider` (đầu vào: messages, nhiệt độ, giới hạn token; đầu ra: văn bản và metadata gồm model, số token, độ trễ). Xong 2026-11-09: `complete(messages, temperature=0.0, max_tokens=1024)` trả `LLMResponse` gồm phần trả lời cuối cùng (không bao giờ lấy phần suy luận riêng của model), model, nhà cung cấp, độ trễ, số token và cờ `cached`. |
| P2.2 | **[AUTO]** | `OpenAICompatibleProvider` dùng chung cho Cerebras, OpenRouter, Groq (cùng chuẩn API). Dùng thư viện chuẩn `urllib` như `scripts/check_llm_key.py`, nên không thêm phụ thuộc. Model và base URL đọc từ `.env`. Tên biến đặt ngày 2026-11-08 trong `.env.example`: `FINRAG_LLM_PROVIDER` chọn nhà cung cấp; mỗi nhà cung cấp có `<TÊN>_API_KEY`, `<TÊN>_BASE_URL`, `<TÊN>_MODEL`. Model mặc định là `gpt-oss-120b` ở cả ba nhà cung cấp, khác họ với model Claude đã điền nhãn silver. Xong 2026-11-09: `OpenAICompatibleProvider.from_env()` đọc `.env` bằng `src/nlp/env_file.py`; thiếu hoặc để trống biến nào của nhà cung cấp đã chọn thì báo lỗi cấu hình nêu tên biến, không tự điền giá trị mặc định. Không đi theo chuyển hướng (redirect), để khóa không bị gửi sang địa chỉ khác. |
| P2.3 | **[AUTO]** | `MockProvider` chỉ dùng trong test. Ứng dụng từ chối khởi động với mock ngoài test (nguyên tắc 18). Xong 2026-11-09: mock tự từ chối được tạo hoặc trả lời khi không chạy trong pytest, nên ứng dụng không thể chạy với mock. Ứng dụng chưa gọi LLM; việc nối vào ứng dụng thuộc P3. |
| P2.4 | **[AUTO]** | Bộ đệm đĩa theo hash (model, prompt, tham số) trong `data/processed/llm_cache/` để chạy lại cho kết quả giống hệt và tiết kiệm lượt gọi miễn phí. Xong 2026-11-09: khóa là SHA-256 của {model, messages, temperature, max_tokens}; mỗi yêu cầu một file JSON (yêu cầu, phản hồi, model, thời điểm); lỗi không bao giờ được lưu. Lưu ý cho P5: bộ đệm lưu nguyên văn câu hỏi, nên lần chạy tập niêm phong phải dùng thư mục đệm riêng hoặc tắt bộ đệm. |
| P2.5 | **[AUTO]** | Lỗi có kiểu: hết hạn mức, mất mạng, phản hồi sai định dạng. Thử lại có giới hạn. Khi LLM lỗi, câu trả lời nói rõ "LLM không khả dụng", không âm thầm quay về câu trả lời khác. Xong 2026-11-09: `LLMUnavailableError` (mất mạng, hết giờ, lỗi 5xx, lỗi 4xx khác), `LLMRateLimitError` (429, 402), `LLMResponseFormatError` (không phải JSON, thiếu `choices` hoặc thiếu nội dung), `LLMConfigurationError` (cài đặt sai). Chỉ thử lại 429 và 5xx, tối đa 2 lần, chờ theo Retry-After nếu không quá 60 giây. Lỗi nào cũng hiện cho người dùng là "LLM không khả dụng". |
| P2.6 | **[AUTO]** | Test: không gọi mạng trong test (nguyên tắc 6 của Mục 10); một test kiểm tra rằng khóa không xuất hiện trong log hay thông báo lỗi. Xong 2026-11-09: một fixture trong `tests/conftest.py` chặn mọi lệnh mở URL qua urllib (thư viện HTTP duy nhất trong repo) ở mọi test; các cách gọi mạng khác không bị chặn. Test kiểm tra khóa không xuất hiện trong thông báo lỗi, traceback, log, repr, file đệm và đầu ra của script. Đã thử cài 57 lỗi cố ý vào code (bỏ hoặc đổi từng dòng xử lý lỗi, che khóa, bộ đệm, mock); với mỗi lỗi, ít nhất một test thất bại. |

**Xong khi:** test pass, một lệnh smoke thật (`python scripts/check_llm_key.py` hoặc tương đương) trả lời được, không thêm phụ thuộc mới.

Đạt ngày 2026-11-09: 742 test pass, 0 skip (có dữ liệu cục bộ); không thêm phụ thuộc. `python scripts/check_llm_key.py --smoke` gọi Groq (`openai/gpt-oss-120b`) một lần: trả lời "OK" sau 914 ms, 79 token vào, 54 token ra; lần gọi lặp lại được trả từ bộ đệm (`cached=True`, không có yêu cầu HTTP nào).

---

## P3. LLM planner (M4 lớp 3)

Mục tiêu: LLM chỉ chọn **chương trình và ràng buộc** (dòng nào, công ty nào, kỳ nào, phép toán nào), không bao giờ tạo ra con số. Phép tính vẫn do executor đã có test thực hiện.

Thứ tự chạy giữ nguyên: `resolve_query` → template planner (lớp 2) → LLM planner (lớp 3, chỉ khi hai lớp trước từ chối).

| Bước | Nhãn | Việc |
|---|---|---|
| P3.1 | **[AUTO]** | Prompt gồm: câu hỏi (đặt trong JSON như dữ liệu, không phải lệnh), danh sách dòng catalog, danh sách phép toán cho phép, công ty và kỳ đã trích bởi parser chuẩn. Đầu ra là JSON có cấu trúc: `program` hoặc `refuse` kèm lý do. Xong 2026-11-09 (`src/financial/program/llm_planner.py`): LLM chỉ chọn phép toán, mã dòng catalog, công ty và kỳ; tên, đơn vị và nhãn của chương trình do code của template planner tạo, nên LLM không viết con số nào ngoài năm và không viết chữ nào hiện cho người dùng. |
| P3.2 | **[AUTO]** | Kiểm tra đầu ra bằng model chương trình hiện có trong `src/financial/program/models.py`: phép toán ngoài danh sách, dòng không có trong catalog, hằng số tự đặt ra, hoặc JSON hỏng đều bị từ chối. Không `eval`, không `exec`. Xong 2026-11-09: còn từ chối khóa lạ (ví dụ `"value": 42`), khóa lặp, `NaN`, năm không phải số nguyên, và mọi dạng chương trình mà template planner không tạo. |
| P3.3 | **[AUTO]** | Kiểm tra độc lập: mỗi dòng catalog được dùng phải có căn cứ từ ngữ trong câu hỏi; công ty và kỳ trong chương trình phải khớp với lần parse độc lập (nguyên tắc 23). Không khớp thì `REJECTED` hoặc `WARNING`. Xong 2026-11-09 (`src/financial/program/grounding.py`): 6 kiểm tra bắt buộc (chỉ tiêu được nêu, và với tỷ lệ thì chỉ tiêu nêu trước là tử số; mọi chỉ tiêu được nêu đều dùng; công ty và thứ tự hiệu số; năm và số đầu năm; từ chỉ phép toán; đơn vị); sai thì `REJECTED`, không chạy được thì `NOT_RUN`. Thứ tự tử số và mẫu số được thêm ngày 2026-11-10 sau khi rà soát phát hiện một tỷ lệ bị đảo vẫn qua mọi kiểm tra. Thêm một cổng: không gọi LLM khi không chương trình nào có thể qua các kiểm tra này (câu có từ lạ như "nguyên giá", "dự phòng", "ngân hàng"; có số không phải năm; công ty chứng khoán, bảo hiểm hoặc không có dữ kiện). |
| P3.4 | **[AUTO]** | Ghi vết đầy đủ: prompt, phản hồi thô, model, chương trình, ràng buộc, kết quả kiểm tra. Trên UI, câu trả lời từ lớp 3 có nhãn riêng để người dùng biết nó đến từ LLM planner. Xong 2026-11-09: `FinRAGResponse.planner`; nhãn "Lớp 3 · Chương trình do LLM planner chọn (thử nghiệm)". Bật bằng `FINRAG_LLM_PLANNER=on` trong `.env`; mặc định tắt. |
| P3.5 | **[AUTO]** | Test bằng mock: chương trình đúng, chương trình có phép toán lạ, chương trình chứa số, câu hỏi chứa lệnh chèn (prompt injection), LLM lỗi. Xong 2026-11-09, bổ sung 2026-11-10: 142 test mới, không gọi mạng; thử cài 35 lỗi cố ý, 34 lỗi bị test bắt (lỗi còn lại bị một kiểm tra khác chặn). |
| P3.6 | **[AUTO]** | Chạy trên 766 câu phát triển (không chạm 246 câu niêm phong). Báo cáo: độ phủ mới theo lớp, câu đổi trạng thái, điểm trên silver v2 và 42 nhãn đóng băng trước M4. Agent đọc lại mọi câu trả lời mới để tìm lỗi, và ghi rõ việc đọc này không độc lập. Xong 2026-11-09 với Groq `openai/gpt-oss-120b` (`docs/m4_layer_3_report.md`): 31 câu đến LLM, thêm 18 câu được trả lời (111 → 129), 1 chương trình bị kiểm tra bác; silver v2 144/148 khi bật (4 câu là câu trả lời cho nhãn "từ chối" không có số); 42 nhãn đóng băng không đổi (37 đúng, 0 sai, 5 từ chối); 32 lần gọi, khoảng 69.000 token, 0 USD trên gói miễn phí. |
| P3.7 | **[DUYỆT]** | Bật lớp 3 trên tập phát triển? Agent trình bày: độ phủ tăng bao nhiêu, có câu nào trước đúng nay sai không, chi phí và độ trễ. Đề xuất mặc định: bật nếu không có câu nào trước đúng nay sai. Bạn trả lời ngày 2026-11-10: **chưa bật**; hỏi lại sau khi 4 nhãn silver SV1_0605, SV1_0608, SV1_0822, SV1_0988 có con số và một lần chạy lại từ cache khớp với chúng. Cùng ngày bạn đồng ý thêm con số cho đúng 4 nhãn đó. Đã làm 2026-11-10: agent đọc số từ trang OCR gốc (nhãn "post-hoc", chỉ dùng kiểm tra hồi quy, không phải kiểm định độc lập; ghi trong `docs/benchmark_corrections.md`); chạy lại từ cache (0 yêu cầu mạng): cả 4 câu trả lời của lớp 3 khớp nhãn, silver v2 148/148 khi bật, `verified_wrong` 0. Bạn trả lời lại ngày 2026-11-10: **bật lớp 3 trên tập phát triển**, ghi nhãn "thử nghiệm" trên giao diện. Công tắc chỉ nằm trong `.env` của bạn (`FINRAG_LLM_PLANNER=on`); mặc định trong code và `.env.example` vẫn tắt để bản clone mới an toàn. Từ nay số đo độ phủ và silver tham chiếu là số khi bật lớp 3, luôn báo kèm số khi tắt. Cùng ngày bạn duyệt bước sửa trước P4: sửa K44–K47; chương trình của lớp 3 không qua kiểm tra thì bị từ chối mà không chạy, không hiện con số; nhãn `SV1_0988` chấp nhận cả 3.349 và 3.375. Sau bước sửa: 128/766 câu được trả lời khi bật (110 khi tắt), silver v2 148/148 cả hai chế độ, 42 nhãn đóng băng 37 đúng, 0 sai, 5 từ chối. Cổng M4 vẫn đo một lần trên tập niêm phong ở P5. |

**Xong khi:** các test trên pass, báo cáo `docs/m4_layer_3_report.md` có số đo, và bạn đã trả lời P3.7.

---

## P4. Mở rộng độ phủ (vẫn trong M4)

Mỗi hướng là một thay đổi riêng, có báo cáo đổi trạng thái riêng. Agent làm theo thứ tự lợi ích lớn trước, và hỏi trước khi bắt đầu mỗi hướng.

| Bước | Nhãn | Hướng | Lý do |
|---|---|---|---|
| P4.1 | **[DUYỆT]** + **[AUTO]** | Câu hỏi nhiều công ty (so sánh, xếp hạng) qua program layer | Nhóm bị từ chối lớn nhất (khoảng 245 câu) | **Xong 2026-11-14 (phần hai công ty):** câu "công ty nào cao hơn/thấp hơn" và "so sánh" cho một chỉ tiêu, một kỳ, hai công ty được trả lời qua argmax/argmin (sửa K42). Chưa làm xếp hạng từ ba công ty. Độ phủ phát triển không đổi (109/766 tắt lớp 3, 126/766 bật), vì tập phát triển không có câu dạng này; còn lại ghi ở K51.
| P4.2 | **[DUYỆT]** + **[AUTO]** | Chuỗi nhiều kỳ (ví dụ 3 năm liên tiếp, CAGR nếu bạn duyệt thêm phép toán) | Khoảng 138 câu | **Xong 2026-11-22 (nhánh `p4-2-series`, chưa gộp vào `main`; phần không có CAGR):** một công ty, một dòng catalog, qua các năm liệt kê hoặc một khoảng: lớn nhất, nhỏ nhất (nêu năm hoặc kỳ, gắn nhãn "đầu năm"/"cuối năm" khi có số dư đầu kỳ), năm nào, trung bình cộng (trung bình của một tỷ số là trung bình các tỷ số từng năm, ghi giả định), tổng (chính sách K48 không đổi). Khoảng có từ tổng hợp được hiểu là mọi năm, gồm cả hai đầu (ghi giả định). Từ chối trước: thiếu năm, năm mâu thuẫn, có cờ hoặc không rõ đơn vị thì từ chối kèm lý do tiếng Việt nêu năm đó; chuỗi đọc cùng một ngày số dư hai lần bị từ chối; hòa thì không nêu một kỳ. Bốn kiểm tra mới: `program_series_years`, `program_series_kind`, `program_series_units`, `program_series_periods`; ba cái đầu đọc lại câu hỏi, `program_series_periods` dùng chung logic với executor nên không độc lập (nguyên tắc 23). Không thêm phép toán cho lớp 3. **Số câu phát triển mới được trả lời: 0**, vì P4.5 đã trả lời các dạng nhiều năm đơn giản; tác dụng là an toàn (không trả lời khi chuỗi thiếu) và nhãn kỳ. Chưa làm CAGR. Rà soát: Codex vòng 1 (3 phát hiện, đã sửa ở 24ec977), Codex vòng 2 không có phát hiện chặn (đọc tĩnh và thử mẫu; Codex không chạy được pytest). Đo: 1554 test pass, 1 skip; độ phủ tắt lớp 3 vẫn 166/766; silver v2 147/148. |
| P4.3 | **[DUYỆT]** + **[AUTO]** | Thêm dòng vào catalog cho các chỉ tiêu thường gặp chưa hỗ trợ | Phần lớn trong 174 câu "chưa hỗ trợ"; mỗi dòng mới cần bạn đồng ý về tên gọi, theo cách đã làm với dòng 50 |
 **Xong 2026-11-15:** 14 dòng bảng cân đối và 6 cách gọi mới, tên do bạn duyệt. Độ phủ phát triển 109 → 140 (tắt lớp 3) và 126 → 157 (bật lớp 3); đây là độ phủ, không phải độ chính xác. Dòng 440 có kiểm tra đẳng thức riêng; các dòng mới khác chưa có. Lớp 3 chưa được dùng 14 dòng mới (bước riêng, cần chạy lại có mạng). Còn lại ghi ở K52.
| P4.4 | **[DUYỆT]** + **[AUTO]** | Lớp 4: bảng thuyết minh (note tables) | 5 nhãn đóng băng bị từ chối vì số nằm trong thuyết minh. Cần sửa phần ingestion nên lớn hơn các hướng khác | **Quyết định 2026-11-19: làm sau P5.** |
| P4.5 | **[DUYỆT]** + **[AUTO]** | Cách diễn đạt và chỉ tiêu dẫn xuất cho template planner | Câu bị từ chối chỉ vì từ đệm, đơn vị tiền viết khác hoặc cách nói "từ năm A đến năm B" | **Xong 2026-11-21, đã gộp vào `main` (bf0e184), bạn đồng ý:** planner bỏ qua từ đệm (khoản, khoản mục, số tiền, số liệu, dữ liệu, ở, xin, đối với, ra, cộng lại, tndn, "qua các năm tài chính"); đọc "ngàn đồng", "VNĐ" và các từ thang đo như đơn vị tiền, "tỉ" như "tỷ"; "hiệu" và "A trừ đi B" tính A − B theo thứ tự trong câu; tăng trưởng hoặc chênh lệch "từ năm A đến năm B" dùng hai đầu mút và ghi chú. Ba chỉ tiêu dẫn xuất có ghi chú công thức, không đưa cho lớp 3: nợ vay = 320 + 338; lợi nhuận thuần hoạt động tài chính = 21 − 22 (dòng 22 đọc theo độ lớn hoặc dấu in, theo đẳng thức dòng 30 của cùng bảng; từ chối không có số khi cả hai cách đều không khớp, khi thiếu dòng cần, hoặc khi dòng cần chỉ in kèm cờ chất lượng); tỷ suất lợi nhuận trước thuế = 50 / doanh thu thuần. Từ chối: hiệu có thứ tự kèm từ chỉ hướng (cũng bị chặn ở cổng lớp 3, không gọi LLM), tăng trưởng bình quân (trước cả hai planner), khoảng năm đảo ngược. Bạn duyệt đổi nhãn SV1_0663 (`docs/benchmark_corrections.md`). Rà soát: Codex vòng 1 (3 phát hiện, đã sửa), Antigravity vòng 2 kết luận gộp. Độ phủ tắt lớp 3 141 → 166/766 (21,7%); đây là độ phủ, không phải độ chính xác; bật lớp 3 chưa đo lại. |

**Bước ngân hàng (quyết định 2026-11-19, chưa đặt số bước, chưa làm):** biểu mẫu ngân hàng (21 ngân hàng thương mại và EVF; bảng cân đối và báo cáo kết quả kinh doanh, khoảng 10 chỉ tiêu) được làm **trước P5**, để tập niêm phong đo cả nhóm này; bảo hiểm và chứng khoán vẫn ngoài phạm vi. Báo cáo trình bày lại vẫn giữ K22 cho ngân hàng. Việc này đổi `AGENTS.md` Mục 1 và danh sách hoãn.

**Cập nhật 2026-11-22, pha 1 (nạp dữ liệu) đã xong trên nhánh `banks-ingest` (đầu nhánh dba4609 = `main` 3ac91e2 cộng phần ngân hàng; chờ duyệt và chờ bạn gộp):** `src/ingestion/credit_institution.py` đọc bảng cân đối và báo cáo kết quả kinh doanh của 21 ngân hàng và EVF (biểu mẫu B0x/TCTD, Thông tư 49/2014) thành 65.333 fact `schema_family="credit_institution"` (22 mã, 411 báo cáo; tổng bảng fact 431.287 = 365.954 `circular_200`, không đổi, + 65.333; số do worker báo cáo, Python 3.11.9). 19 khóa chỉ tiêu (`bank_item`): 10 khóa để trả lời ở pha 2 và 9 khóa chỉ dùng cho kiểm tra đẳng thức; trong 401 báo cáo năm, 363 có đủ 10 khóa và 340 có đủ 19. **Pha 1 không thêm đường trả lời nào:** bộ truy xuất vẫn chỉ lấy fact `circular_200`, nên chưa có câu hỏi ngân hàng nào được trả lời; độ phủ vẫn 166/766 (từng câu giống `main`, trừ độ trễ), silver v2 147/148, `verified_wrong` 0. 1625 test pass, 0 lỗi, 1 skip (test symlink Windows). Hai vòng rà soát của Codex (mỗi vòng ba phát hiện mức P2 trên ca dựng tay, đã sửa, không ca nào xuất hiện trong dữ liệu thật); theo giới hạn hai vòng không có vòng ba, coordinator kiểm tra diff cuối. Các đẳng thức trên fact đã gắn khóa và không có cờ (dung sai 1 đơn vị in): tổng tài sản = tổng nợ và vốn 765/0; tổng tài sản = nợ + vốn 767/4; cho vay ròng = cho vay gộp - dự phòng 788/0 (dùng để gán khóa nên không độc lập); thu nhập lãi thuần 751/0; lợi nhuận sau thuế = lợi nhuận trước thuế - thuế 793/2 (EIB 2021 riêng lẻ: OCR dịch các dòng thuế nên khóa "lợi nhuận sau thuế" đang giữ số thuế, chỉ đẳng thức này bắt được); lợi nhuận trước thuế phụ = lợi nhuận trước dự phòng - dự phòng 740/41 (dòng in thêm ở NVB, MSB 2015, SHB 2015). **Pha 2 phải chạy các đẳng thức này trước khi trả lời.**

**Chính sách pha 2 (coordinator chọn ngày 2026-11-22 theo ủy quyền của bạn "bạn hãy chọn hướng hợp lý nhất"):** (1) dòng "Tiền, vàng gửi tại các TCTD khác" (KLB, SGB, MSB 2015; cùng dòng III.1 của biểu mẫu) được tính là "Tiền gửi tại các TCTD khác" và câu trả lời hiện đúng tên gọi in trong báo cáo; (2) EVF không in phạm vi: câu hỏi không nêu phạm vi được trả lời từ báo cáo duy nhất của EVF kèm giả định "báo cáo không ghi riêng/hợp nhất" được hiện ra; (3) "Chi phí dự phòng rủi ro tín dụng" lấy từ dòng in đúng tên đó, các dòng in thêm chỉ dùng trong kiểm tra đẳng thức. Giữ các quyết định ngày 2026-11-19: không nêu phạm vi = hợp nhất, "ngân hàng mẹ" = riêng lẻ; báo cáo trình bày lại giữ K22 (báo cáo mới nhất thắng, kèm WARNING).

**Cập nhật 2026-11-27, pha 2 (trả lời) đã làm xong trên nhánh `banks-answer` (chờ bạn gộp vào `main`; số liệu do worker báo cáo, Python 3.11.9, 2026-11-26/27, riêng số câu theo trạng thái và khoảng Wilson được đếm lại từ `data/manifests/question_coverage.csv`):** mười chỉ tiêu ngân hàng (số dư dự phòng rủi ro cho vay, tổng tài sản, dư nợ cho vay khách hàng gộp, lợi nhuận sau thuế, tổng lợi nhuận trước thuế, chi phí dự phòng rủi ro tín dụng, tổng nợ phải trả, tiền gửi tại các TCTD khác, tài sản cố định vô hình, tài sản cố định) được trả lời qua bộ lập kế hoạch mẫu và lớp chương trình (`src/financial/program/bank.py`) từ fact `credit_institution`; không đưa vào lớp 3 (băm của prompt không đổi); câu hỏi nêu tên ngân hàng không bao giờ vào đường cơ sở hay lớp 3, và câu ngân hàng chưa hỗ trợ nhận lời từ chối tiếng Việt liệt kê các chỉ tiêu được hỗ trợ. Các đẳng thức của chính ngân hàng chạy trước khi hiện số, theo từng báo cáo và cột năm: tổng tài sản = tổng nợ phải trả và vốn chủ sở hữu (chỉ dùng nợ + vốn khi dòng đó không có); cho vay ròng = cho vay gộp - dự phòng; lợi nhuận sau thuế = trước thuế + thuế có dấu; với chi phí dự phòng, lợi nhuận trước thuế = lợi nhuận trước dự phòng + các dòng in ở giữa. FAIL cho REJECTED và không hiện số; không chạy được thì NOT_RUN kèm cảnh báo tiếng Việt, không bao giờ tính là đạt; dòng tham chiếu có giá trị mâu thuẫn thì FAIL, dòng tham chiếu không rõ đơn vị thì NOT_RUN (kiểm tra trước). K22 giữ nguyên: báo cáo mới nhất thắng, hai giá trị khác nhau trong báo cáo mới nhất thì từ chối, fact có cờ chất lượng không bao giờ trả lời. Dự phòng đọc theo độ lớn kèm ghi chú; dòng chi phí dự phòng dương (hoàn nhập) bị từ chối. Câu về tổng nợ phải trả còn kiểm tra nợ + vốn = tổng tài sản (loại SHB 2014 và 2016 hợp nhất, lợi ích cổ đông thiểu số nằm ngoài vốn). Từ chối đã biết trong dữ liệu: EIB 2020 riêng lẻ (lợi nhuận trước thuế, sau thuế, chi phí dự phòng; OCR lệch dòng thuế) và SHB 2020 riêng lẻ (chi phí dự phòng); lợi nhuận sau thuế EIB 2021 riêng lẻ được trả lời từ báo cáo 2022 kèm cảnh báo trình bày lại. Phạm vi: không nêu = hợp nhất; "ngân hàng mẹ", "khối ngân hàng mẹ", "công ty mẹ" = riêng lẻ; EVF không nêu phạm vi dùng báo cáo duy nhất kèm giả định được hiện ra. Cách nói mới ("tổng dư nợ cho vay", "dư nợ cho vay khách hàng", "tài sản vô hình", "trích lập dự phòng rủi ro tín dụng", "dự phòng rủi ro", "lợi nhuận thuần" của ngân hàng = lợi nhuận sau thuế, tên ngắn Bắc Á, Saigonbank, MBBank, Eximbank, Ngân hàng Quốc Dân); ba cách nói chung cho mọi công ty ("tăng … so với", "độ chênh lệch", "tỷ trọng … trong"); "tăng trung bình … so với" bị từ chối như tăng trưởng bình quân. **Độ phủ lớp 3 tắt: 166 lên 195 trên 766 (25,5%, Wilson 95% 22,5–28,7%; 123 SUCCESS, 72 WARNING, 570 ERROR, 1 REJECTED); đây là độ phủ, không phải độ chính xác; lớp 3 bật chưa đo lại.** 29 câu mới được trả lời: 23 câu một ngân hàng, 3 cặp hai ngân hàng (780, 783, 753) và 3 câu qua cách nói chung (583, 592, 693); không câu phát triển nào khác đổi trạng thái. Vẫn từ chối: thuyết minh, ngoại bảng, chỉ tiêu ngoài mười, ba ngân hàng trở lên, câu điều kiện hoặc ngưỡng, dòng tiền; các câu giống nhưng khác nghĩa (2, 317, 609, 738, 751, 754, 756, 757, 771, 819, 928) và câu 104. Bộ kiểm thử 1743 qua, 0 lỗi, 1 bỏ qua (bài kiểm thử symlink của Windows). Silver v2 147/148, `verified_wrong` 0, sau khi bạn duyệt ngày 2026-11-26 giá trị post-hoc cho 11 nhãn ngân hàng (`docs/benchmark_corrections.md`; do agent đọc, không độc lập; bản silver trong checkout chính phải được thay sau khi gộp). Rà soát: Codex vòng 1 (3 phát hiện P2 đã sửa), vòng 2 (cả ba đã sửa, thêm một P2 về dòng trùng không rõ đơn vị đã sửa và điều phối kiểm tra, không có vòng 3); Codex không chạy được pytest nên rà soát là đọc tĩnh cộng thử mẫu.

**Bước tiếp theo, pha 2 (trả lời; đoạn này viết trước khi làm, nay đã xong, xem cập nhật 2026-11-27 ở trên):** trước khi viết mã, đếm chính xác số câu phát triển có thể trả lời bằng 10 chỉ tiêu trên (chỉ dùng mã câu hỏi phát triển công khai, không đụng tập niêm phong), để biết pha 2 đáng làm đến đâu; sau đó làm đường trả lời có chạy đẳng thức trước. Pha 2 thuộc về một vòng rà soát khác hãng với tác giả vì chạm `src/financial/`, `src/retrieval/` và xác minh (quy tắc 13).

Câu hỏi cho bạn ở mỗi hướng có dạng: "Thêm phép toán X / dòng Y, có không?" kèm đề xuất. Bạn không cần đọc báo cáo tài chính để trả lời.

**Xong khi:** mỗi hướng được duyệt có test, có báo cáo đổi trạng thái, không có câu nào trước đúng nay sai trên silver.

---

## P5. Đóng băng code và đo tập niêm phong (cổng M4)

Đây là lần đo duy nhất trên tập niêm phong. Sau khi xem kết quả từng câu và sửa code, tập này trở thành dữ liệu phát triển (quy tắc 4 trong `docs/holdout_v1_seal.md`).

### Vấn đề cỡ mẫu cần biết trước

Cổng yêu cầu cận trên Wilson 95% của tỷ lệ sai-mà-vẫn-được-xác-minh không vượt 5%. Cận này phụ thuộc số câu được trả lời:

| Số câu sai | Cần ít nhất bao nhiêu câu được trả lời |
|---:|---:|
| 0 | 73 |
| 1 | 110 |
| 2 | 142 |

Với độ phủ hiện tại (14,5%), tập niêm phong chỉ cho khoảng 36 câu được trả lời. Dù không sai câu nào, cận trên vẫn khoảng 9,6%, tức là trượt cổng chỉ vì mẫu nhỏ. Vì vậy cổng chỉ có khả năng đạt khi P3 và P4 nâng độ phủ lên khoảng 30% trở lên.

| Bước | Nhãn | Việc |
|---|---|---|
| P5.1 | **[DUYỆT]** | Chính sách cổng khi mẫu quá nhỏ. Đề xuất: (a) đo gộp mọi câu được trả lời, không tách theo lớp; (b) nếu trượt chỉ vì cỡ mẫu và không có câu sai, lớp vẫn được bật nhưng gắn nhãn "thử nghiệm" trên UI, và luận văn ghi rõ cổng chưa được chứng minh. **Bạn đồng ý ngày 2026-11-19:** nếu cổng trượt chỉ vì cỡ mẫu và không có câu nào sai, lớp vẫn bật, gắn nhãn "thử nghiệm", luận văn ghi cổng chưa được chứng minh; nếu có bất kỳ câu nào sai thì lớp không được bật. |
| P5.2 | **[DUYỆT]** | Có chia tập niêm phong theo công ty thành hai nửa không: nửa A cho cổng M4, nửa B giữ cho số liệu cuối cùng của luận văn ở P7? Đề xuất: **không chia**, vì mỗi nửa quá nhỏ để có cận tin cậy; thay vào đó dùng P6.5 cho số liệu cuối. **Bạn đồng ý ngày 2026-11-19: không chia** tập niêm phong. Tập đo gồm 244 câu (hai câu 3 và 5 đã bị lộ và bị loại). |
| P5.3 | **[AUTO]** | Đóng băng code: tạo git tag `p5-freeze` trước khi gán nhãn, ghi commit vào `docs/holdout_v1_seal.md` (mục P5 records). Sau tag chỉ được commit file Markdown; `scripts/evaluate_holdout.py` từ chối chạy nếu file khác đã đổi (chủ dự án quyết định 2026-11-27). |
| P5.4 | **[AUTO]** | Gán nhãn 244 câu niêm phong (246 trừ câu 3 và 5, đã bị loại) **trước khi** chạy hệ thống: agent đọc trang OCR gốc, ghi toán hạng kèm vị trí trang/bảng/dòng, và một script độc lập (không import code suy luận của FinRAG) tính đáp án (`scripts/compute_holdout_answers.py`). Agent là một họ model khác với LLM planner, đúng quy tắc ở Mục 7. Nhãn lưu trong `data/processed/holdout/` và ghi hash. Định dạng và quy trình: `docs/holdout_v1_labels.md`. |
| P5.5 | **[AUTO]** | Chạy hệ thống một lần bằng `scripts/evaluate_holdout.py` (lớp 3 tắt và bật, mỗi cấu hình một lần), chỉ in điểm tổng hợp: độ phủ, tỷ lệ sai-mà-vẫn-được-xác-minh với khoảng Wilson, từ chối thừa, theo từng loại câu hỏi. Ghi vào nhật ký đánh giá. |
| P5.6 | **[ĐÃ DUYỆT 2026-12-15]** | M4 chưa đạt cổng P5. Cả hai cấu hình đều trượt theo P5.1. |

**Kết quả tổng hợp ngày 2026-12-14** trên 244 câu holdout v1, nhãn do agent tạo, chưa có người kiểm định. Mỗi cấu hình trả lời 55/244 câu, có 3/55 câu sai mà vẫn được xác minh (cận trên Wilson 95% là 14,9%) và từ chối thừa 187/242 câu. Bật lớp 3 cho cùng số câu trả lời an toàn (52/244). [Nhật ký đánh giá](holdout_v1_seal.md#evaluation-log).

**Quyết định P5.6 ngày 2026-12-15.** Theo P5.1, các lớp 0–2 chưa đạt điều kiện phát hành. Lớp 3 giữ tắt cho bản phát hành. Chủ dự án chỉ dùng `FINRAG_LLM_PLANNER=on` trong `.env` cục bộ để thử nghiệm trên tập phát triển. Việc đo v1 đã kết thúc. M4 chưa đạt và P6/M5 cần chủ dự án duyệt riêng.

---

## P6. Bộ đánh giá và ablation (M5)

| Bước | Nhãn | Việc |
|---|---|---|
| P6.1 | **[AUTO]** | Viết `src/evaluation/evaluator.py`: EA, PA, độ đúng phân giải khái niệm, độ đúng chọn fact, độ chính xác và độ phủ của từ chối, tỷ lệ từ chối thừa, tỷ lệ sai-mà-vẫn-được-xác-minh, độ đúng trích dẫn, khoảng Wilson, báo cáo theo loại câu hỏi (Mục 7). Có test riêng. |
| P6.2 | **[AUTO]** | Ba cấu hình: oracle-bindings (cho sẵn chương trình đúng), oracle-facts (cho sẵn fact đúng), full pipeline. Để tách lỗi do hiểu câu hỏi, do chọn số liệu, hay do tính toán. |
| P6.3 | **[AUTO]** | Mở rộng tập silver lên 150 đến 200 câu có đáp án số, chia theo công ty, nhãn đóng băng trước khi chạy hệ thống. Vẫn là silver. |
| P6.4 | **[BẠN]**, tùy chọn | Tìm một người có nền tảng kế toán (ví dụ sinh viên kế toán, kiểm toán) duyệt khoảng 50 đến 100 câu. Agent chuẩn bị gói duyệt (`data/benchmark/review_packets/`) và một trang duyệt đơn giản: người duyệt chỉ xem câu hỏi, ảnh/văn bản trang gốc, số đề xuất, và bấm đúng/sai. Đây là cách duy nhất để có nhãn **gold**, và làm luận văn mạnh hơn rõ rệt. |
| P6.5 | **[AUTO]** | Nếu bạn đồng ý (ADR-0001 cho phép dùng làm đánh giá), thêm một bộ dữ liệu ngoài như ViNumQA chỉ để đánh giá phần lập chương trình, tách hẳn khỏi corpus chính. Agent kiểm tra giấy phép trước khi tải. |

**Xong khi:** một lệnh chạy ra toàn bộ bảng số liệu M5, có cỡ mẫu và khoảng tin cậy.

---

## P7. Thí nghiệm và phân tích lỗi (M6)

| Bước | Nhãn | Việc |
|---|---|---|
| P7.1 | **[AUTO]** | So sánh: chỉ đường xác định (lớp 0 đến 2), chỉ program (lớp 3), kết hợp. |
| P7.2 | **[AUTO]** | Thang baseline ở Mục 7: parser regex → LLM zero-shot → few-shot → tự đánh giá → nhiều đường (multi-path, bỏ phiếu) → thêm bộ xác minh. Baseline "LLM tự tính đáp án" chỉ tồn tại trong thí nghiệm để so sánh, không bao giờ vào sản phẩm (nguyên tắc 16). |
| P7.3 | **[AUTO]** | Phân tích lỗi: phân loại mọi câu sai và câu từ chối thừa theo nguyên nhân (hiểu câu hỏi, chọn số liệu, đơn vị, OCR, xác minh bỏ sót). |
| P7.4 | **[AUTO]** | Báo cáo độ trễ, tỷ lệ lỗi, số lượt gọi và chi phí API riêng cho từng cấu hình. |
| P7.5 | **[DUYỆT]** | Nếu gói miễn phí không đủ cho mọi cấu hình: trả phí (agent ước tính trước), hoặc chạy trên một mẫu nhỏ hơn và ghi rõ. Đề xuất: chạy mẫu nhỏ hơn trước. |
| P7.6 | **[DUYỆT]** | Kết luận: LLM planner có đáng với độ phức tạp của nó không (giữ, giữ ở chế độ thử nghiệm, hay bỏ). Agent đưa đề xuất dựa trên số đo. |

**Xong khi:** `docs/m6_experiments.md` có bảng so sánh, phân tích lỗi và kết luận.

---

## P8. Hoàn thiện sản phẩm và tái lập

| Bước | Nhãn | Việc |
|---|---|---|
| P8.1 | **[AUTO]** | UI: hiển thị vết chương trình cho câu trả lời từ lớp 2 và 3, nhãn "thử nghiệm" theo P5.1, thông báo từ chối rõ ràng hơn. |
| P8.2 | **[AUTO]** | `scripts/reproduce_all.py`: một lệnh chạy từ dữ liệu thô ra mọi bảng số liệu trong luận văn, kèm phiên bản dữ liệu và commit. |
| P8.3 | **[AUTO]** | Viết `scripts/run_demo.py` (đang rỗng) với vài câu hỏi minh họa, gồm cả câu bị từ chối. |
| P8.4 | **[AUTO]** | Đồng bộ README, PRODUCT.md, DESIGN.md, `docs/CV_PROJECT.md` với số đo cuối, không dùng các cụm từ bị cấm ở Mục 9. |
| P8.5 | **[DUYỆT]** | Thư mục `api/` (REST API) có cần không? Đề xuất: **không**, vì Streamlit đủ cho demo và luận văn; nếu cần thì thêm FastAPI kèm lý do phụ thuộc. |
| P8.6 | **[BẠN]** | Quyết định công khai repo GitHub hay không. Agent kiểm tra trước rằng không có khóa, dữ liệu thô hay văn bản câu hỏi ViFinQA trong lịch sử git. |

---

## P9. Mở rộng phạm vi (tùy chọn, mỗi mục cần duyệt riêng)

Các mục này đang bị hoãn trong `AGENTS.md`. Agent chỉ bắt đầu khi bạn nói rõ.

| Mục | Lợi ích | Chi phí |
|---|---|---|
| Biểu mẫu ngân hàng (K17) | Khoảng 90 câu phát triển và 22 mã | Lớn: biểu mẫu báo cáo khác hẳn, cần catalog riêng. **Đã chuyển lên trước P5 ngày 2026-11-19 (xem dưới bảng P4); bảo hiểm và chứng khoán vẫn hoãn.** |
| Adapter cho repo OCR | Thêm báo cáo mới, tạo được tập kiểm tra mới thật sự sạch | Trung bình; cần rà tương thích trước |
| Truy hồi dense hoặc hybrid | Có thể giúp câu hỏi diễn đạt lạ | Trung bình; phải chứng minh hơn BM25 bằng thí nghiệm |

---

## P10. Luận văn

| Bước | Nhãn | Việc |
|---|---|---|
| P10.1 | **[BẠN]** | Chốt đề tài, giảng viên hướng dẫn, mẫu trình bày của trường, hạn nộp. |
| P10.2 | **[AUTO]** | Soạn bản nháp kỹ thuật từ repo: kiến trúc, hợp đồng dữ liệu, phương pháp đánh giá, bảng số liệu, phân tích lỗi, hạn chế. Mọi con số dẫn về lệnh đã chạy. |
| P10.3 | **[BẠN]** | Viết lại theo giọng của bạn, phần tổng quan tài liệu, làm việc với giảng viên. Agent hỗ trợ sửa và kiểm tra số liệu khớp với repo. |
| P10.4 | **[AUTO]** | Hình và bảng cho luận văn, slide bảo vệ dựa trên số đo thật. |
| P10.5 | **[BẠN]** | Bảo vệ. Agent có thể soạn danh sách câu hỏi hội đồng hay hỏi và câu trả lời dựa trên số liệu. |

---

# Phần mở rộng (P11 đến P16)

Thêm ngày 2026-11-17 theo yêu cầu của bạn. Mục tiêu dài hạn là vượt ra ngoài hỏi đáp: phân tích tình hình doanh nghiệp, giải thích, và hỗ trợ quyết định đầu tư, mà vẫn giữ điều làm nên giá trị của FinRAG: mọi con số do code tính, có vết về ô nguồn và được kiểm tra. Vì vậy mỗi tầng chỉ dùng kết quả đã kiểm chứng của tầng dưới. Các tầng này khớp với mục "Future work" trong README (tầng A đến F).

Quy tắc chung cho cả phần mở rộng:

- Không bước nào bắt đầu trước P11.0. Các hạng mục này vẫn nằm ngoài phạm vi sản phẩm hiện tại theo `AGENTS.md` Mục 1 và Mục 5 (Deferred) cho tới khi bạn duyệt.
- Tiêu chí bật tùy loại thay đổi. Thay đổi làm đổi câu trả lời, bản phân tích hoặc tín hiệu: phải có thí nghiệm cho thấy hơn baseline, và không có câu nào trước đúng nay sai trên silver. Thay đổi công cụ (UI, ghi log, API, đóng gói): có test, chạy được, và không làm đổi câu trả lời nào (so báo cáo độ phủ trước và sau).
- Các nguyên tắc 16 đến 23 vẫn áp dụng: LLM không làm phép tính, không chạy code tùy ý, không lặng lẽ quay về câu trả lời khác, ghi lại giả định, kiểm tra độc lập với phần suy luận.
- Mọi phụ thuộc mới (thư viện, model embedding, framework agent, cơ sở dữ liệu) cần lý do viết ra (nguyên tắc 10) và được thêm vào `pyproject.toml` và `requirements.txt`.

---

## P11. Nền tảng mở rộng (tầng A)

| Bước | Nhãn | Việc |
|---|---|---|
| P11.0 | **[DUYỆT]** | Bắt đầu phần mở rộng? Điều kiện: P0 đến P8 xong (cổng M4 đã đo, có evaluator M5, có thí nghiệm M6, có lệnh tái lập). Bạn chọn hạng mục nào làm, và phần nào đưa vào luận văn. |
| P11.1 | **[DUYỆT]** + **[AUTO]** | Hoàn tất các hướng mở rộng độ phủ còn lại nếu chưa làm: P4.2 (chuỗi nhiều kỳ, CAGR), P4.4 (bảng thuyết minh), xếp hạng từ ba công ty trở lên (phần còn lại của P4.1), và các mục P9 (biểu mẫu ngân hàng, bảo hiểm, chứng khoán; adapter OCR). Không làm lại; chỉ tham chiếu các bước đó. |
| P11.2 | **[AUTO]** | Ontology kế toán: mô tả phân cấp mã số theo Thông tư 200/133 (dòng cha bằng tổng dòng con, dấu, từ đồng nghĩa) thành một file dữ liệu có test, không cần cơ sở dữ liệu đồ thị trừ khi có lý do. Từ đó sinh kiểm tra đẳng thức cha–con cho các dòng catalog chưa có kiểm tra độc lập (K52 (d)). Báo cáo: số dòng có kiểm tra độc lập trước và sau, số câu đổi sang WARNING hoặc REJECTED. |
| P11.3 | **[DUYỆT]** + **[AUTO]** | Truy hồi dense hoặc hybrid để ánh xạ cách diễn đạt câu hỏi sang dòng catalog (không dùng để chọn con số). Thí nghiệm: BM25, dense, và kết hợp theo thứ hạng (RRF) trên tập câu chia theo công ty. Chỉ giữ khi độ phủ an toàn tăng mà tỷ lệ sai-mà-vẫn-được-xác-minh không tăng. Bạn duyệt chọn model embedding chạy cục bộ hay qua API. |
| P11.4 | **[AUTO]** | Ngày của báo cáo, tách theo loại: ngày ký, ngày phát hành, ngày công bố ra thị trường. Mỗi ngày lưu kèm loại và nguồn (metadata, văn bản báo cáo, hay nguồn ngoài). Ba ngày này có thể khác nhau, nên không suy ngày công bố từ ngày ký. Không tìm được thì ghi `unknown`, không đoán. Chỉ ngày công bố có nguồn mới được dùng cho P14. |
| P11.5 | **[DUYỆT]** + **[AUTO]** | Tập kiểm tra mới: nếu adapter OCR ở P9 đã có, tạo một tập câu hỏi mới trên báo cáo hệ thống chưa từng thấy, niêm phong theo cách của `docs/holdout_v1_seal.md`, vì tập niêm phong hiện tại chỉ dùng được một lần. |
| P11.6 | **[DUYỆT]** + **[AUTO]** | Đồ thị tri thức doanh nghiệp, một hướng nghiên cứu riêng, khác ontology ở P11.2: quan hệ công ty mẹ–con, công ty liên kết, tỷ lệ sở hữu, và lãnh đạo nếu có nguồn; dùng cho câu hỏi cấp tập đoàn và có thể thử truy hồi kiểu GraphRAG. Bước đầu: kiểm tra xem thuyết minh trong corpus OCR có liệt kê công ty con, công ty liên kết đủ rõ để trích xuất không; quan hệ lãnh đạo và tin tức cần nguồn khác, bạn duyệt nguồn. Mỗi cạnh của đồ thị giữ vết về đoạn văn nguồn. Đo độ đúng trích xuất trên một mẫu có nhãn trước khi đồ thị được dùng để trả lời. Chỉ dùng cơ sở dữ liệu đồ thị (ví dụ Neo4j) khi có lý do. |

**Xong khi:** mỗi hạng mục được duyệt có test, có báo cáo đổi trạng thái, và không có câu nào trước đúng nay sai trên silver.

---

## P12. Phân tích tài chính xác định (tầng B)

Mọi chỉ số do code tính từ dữ kiện đã kiểm chứng; LLM không tham gia.

| Bước | Nhãn | Việc |
|---|---|---|
| P12.1 | **[DUYỆT]** | Danh sách chỉ số và mô hình. Agent đề xuất, mỗi mục kèm định nghĩa đã công bố và nguồn trích dẫn: phân tích DuPont của ROE; thanh khoản, đòn bẩy, hiệu quả hoạt động, chất lượng dòng tiền; Piotroski F-score; Altman Z-score; Beneish M-score; chất lượng dồn tích. Lưu ý cho bạn: các mô hình này được xây trên doanh nghiệp nước ngoài, nên phải chọn biến thể (ví dụ biến thể Altman cho thị trường mới nổi) và ghi lựa chọn đó thành giả định hiện cho người dùng. Bạn duyệt tên tiếng Việt như đã làm với dòng catalog. |
| P12.2 | **[AUTO]** | Viết các chỉ số trong một gói mới (đề xuất `src/financial/analysis/`). Mỗi chỉ số là một hàm thuần nhận dữ kiện đã kiểm chứng và trả kết quả có vết. Thiếu đầu vào thì trả `NOT_RUN` hoặc từ chối, không tự điền. |
| P12.3 | **[AUTO]** | Test: giá trị tính tay trên mini fixture, test công thức theo tài liệu gốc, test thiếu dữ liệu, test đơn vị (tỷ lệ, lần, điểm phần trăm). |
| P12.4 | **[DUYỆT]** | Nguồn phân ngành để so sánh cùng ngành. ViFinQA có thể không có phân ngành; agent kiểm tra và đề xuất nguồn, kèm giấy phép. |
| P12.5 | **[AUTO]** | Trang "tình hình doanh nghiệp" trên UI theo mã và năm: bảng chỉ số, xu hướng nhiều năm, so sánh cùng ngành, cờ cảnh báo kèm luật đã đặt ra cờ đó. Mỗi con số mở được vết về ô nguồn. |
| P12.6 | **[AUTO]** | Đánh giá: so một mẫu chỉ số với giá trị tính tay từ trang gốc (nhãn silver, ghi rõ chưa có người kiểm định); báo cáo tỷ lệ chỉ số bị `NOT_RUN` vì thiếu dữ liệu, theo từng chỉ số. |

**Xong khi:** mọi chỉ số được duyệt có test và có vết, trang phân tích chạy được trên dữ liệu thật, và có bảng đánh giá kèm cỡ mẫu.

---

## P13. Multi-agent phân tích có cổng kiểm chứng (tầng C)

| Bước | Nhãn | Việc |
|---|---|---|
| P13.1 | **[DUYỆT]** | Thiết kế luồng: một máy trạng thái tường minh viết bằng Python, có giới hạn số bước và số câu hỏi con; hay một framework (ví dụ LangGraph). Đề xuất: **tự viết trước** (nguyên tắc 10 và 11); chỉ dùng framework khi có lý do đo được. |
| P13.2 | **[AUTO]** | Planner agent: chia một yêu cầu phân tích thành các câu hỏi con mà pipeline hỗ trợ. Đầu ra là JSON được kiểm tra chặt như lớp 3; câu hỏi con không hỗ trợ được ghi lại là "không phân tích được", không bị bỏ qua lặng lẽ. |
| P13.3 | **[AUTO]** | Data agent: chỉ được gọi `FinRAGApplication.ask` và các hàm của P12. Không gọi mạng khác, không chạy code. |
| P13.4 | **[AUTO]** | Analyst agent: chỉ dùng kết quả VERIFIED hoặc WARNING (WARNING thì phải nêu cảnh báo). Đầu ra là danh sách nhận định có cấu trúc (loại nhận định: giá trị, so sánh, xu hướng, nguyên nhân theo báo cáo; toán hạng; mã bước trong vết), sau đó mới được diễn đạt thành câu tiếng Việt. Câu văn không gắn được với nhận định nào thì không được hiện. |
| P13.5 | **[AUTO]** | Critic xác định (không phải LLM), là **giả thuyết thiết kế cần đo**, không phải bảo đảm: so mọi con số, đơn vị và hướng so sánh hoặc xu hướng trong từng nhận định với kết quả đã tính, và kiểm tra câu tiếng Việt khớp với nhận định của nó. Nhận định không có căn cứ bị bỏ; nếu bỏ quá ngưỡng thì cả bản phân tích bị REJECTED. Kiểm tra theo từ khóa có thể bỏ sót phủ định, quan hệ nhân quả, và so sánh không dùng từ khóa; vì vậy P13.7 đo tỷ lệ bỏ sót. Có thể thêm một critic LLM khác họ model làm thí nghiệm, không thay critic xác định. |
| P13.6 | **[DUYỆT]** + **[AUTO]** | Bằng chứng văn bản cho câu "vì sao" (báo cáo ban lãnh đạo, thuyết minh): đưa các đoạn văn vào chỉ mục, trích dẫn tới đoạn. Phần lý giải ghi rõ "theo báo cáo của công ty", tách khỏi con số đã tính, không phải kết luận của hệ thống. |
| P13.7 | **[AUTO]** | Đánh giá: tập bản phân tích có nhãn theo từng câu (câu đúng, sai, không có căn cứ); so có và không có critic; đo tỷ lệ critic bỏ sót (câu sai hoặc không có căn cứ mà vẫn được hiện) và tỷ lệ bỏ nhầm câu đúng, kèm khoảng Wilson; báo cáo độ trễ, số lượt gọi và chi phí. Ragas hoặc LLM-as-judge chỉ là số phụ, dùng model khác họ với model viết phân tích. |
| P13.8 | **[DUYỆT]** | Bật trên UI với nhãn "thử nghiệm"? Đề xuất: bật nếu tỷ lệ câu sai mà không bị critic bắt nằm dưới ngưỡng bạn chọn trước khi đo. |

**Xong khi:** có báo cáo `docs/p13_multi_agent_report.md` với số đo theo từng câu, có so sánh có/không critic, và bạn đã trả lời P13.8.

---

## P14. Tín hiệu và khuyến nghị đầu tư (tầng D, nghiên cứu)

Rủi ro cao nhất trong phần mở rộng. Kết quả được trình bày như kết quả nghiên cứu, kèm cảnh báo. LLM không bao giờ tự đưa khuyến nghị dạng tự do.

| Bước | Nhãn | Việc |
|---|---|---|
| P14.1 | **[BẠN]** | Kiểm tra pháp lý: tư vấn đầu tư chứng khoán là hoạt động có quản lý ở Việt Nam. Hỏi giảng viên hoặc người có chuyên môn luật, rồi quyết định chỉ để nghiên cứu hay công khai. Agent chưa kiểm tra văn bản luật hiện hành. |
| P14.2 | **[DUYỆT]** | Nguồn dữ liệu giá đã điều chỉnh, sự kiện doanh nghiệp (chia tách, cổ tức) và danh sách mã hủy niêm yết. Agent kiểm tra giấy phép và điều khoản sử dụng trước khi tải (ADR-0001, ADR-0003); dữ liệu nằm ngoài Git. |
| P14.3 | **[AUTO]** | Tín hiệu theo luật từ điểm số của P12 (ví dụ lọc theo F-score hoặc Z-score). Mỗi tín hiệu ghi luật, đầu vào, kỳ hạn nắm giữ, và có vết về dữ kiện. |
| P14.4 | **[DUYỆT]** + **[AUTO]** | Backtest theo thời điểm: chỉ dùng báo cáo có ngày công bố ra thị trường có nguồn (P11.4) trước ngày giao dịch. Báo cáo không có ngày đó thì loại khỏi backtest, hoặc dùng một độ trễ bảo thủ ghi rõ (ví dụ hạn nộp báo cáo năm theo quy định); bạn duyệt chọn cách nào trước khi chạy, và báo cáo ghi số trường hợp bị loại. Tính cả mã đã hủy niêm yết, tính cả mã đã hủy niêm yết, có phí giao dịch, có giai đoạn ngoài mẫu được chốt trước khi chạy, so với chỉ số thị trường, báo cáo kèm khoảng tin cậy. |
| P14.5 | **[DUYỆT]** | Cách trình bày: chỉ trong luận văn, hay cả trên UI với cảnh báo. Nếu backtest không hơn baseline thì báo đúng như vậy; kết quả âm vẫn là kết quả. |

**Xong khi:** có báo cáo `docs/p14_signals_report.md` với luật, dữ liệu, giai đoạn, kết quả ngoài mẫu và khoảng tin cậy, và bạn đã trả lời P14.5.

---

## P15. Nghiên cứu mở rộng (tầng E)

| Bước | Nhãn | Việc |
|---|---|---|
| P15.1 | **[AUTO]** | Dự đoán có chọn lọc: đường cong rủi ro–độ phủ và từ chối có hiệu chỉnh, cho thấy mỗi điểm độ phủ tăng thêm phải trả bằng bao nhiêu tỷ lệ sai-mà-vẫn-được-xác-minh. |
| P15.2 | **[DUYỆT]** + **[AUTO]** | Mở rộng thang baseline của P7.2: thêm một model nhỏ fine-tune trên các chương trình đã kiểm chứng. Bạn duyệt chi phí GPU hoặc API. |
| P15.3 | **[AUTO]** | Bộ đánh giá tiêm lỗi ở mức OCR, chọn dữ kiện và đơn vị, để đo bộ xác minh bắt được gì (bộ mutation hiện tại chỉ tiêm lỗi sau bước suy luận). |
| P15.4 | **[AUTO]** | Bộ dữ liệu ngoài (P6.5) và bộ gold có người duyệt (P6.4), nếu chưa có. Chỉ tham chiếu, không làm lại. |

**Xong khi:** mỗi thí nghiệm được duyệt có báo cáo với cỡ mẫu và khoảng tin cậy.

---

## P16. Sản phẩm hóa (tầng F)

| Bước | Nhãn | Việc |
|---|---|---|
| P16.1 | **[DUYỆT]** | REST API (ví dụ FastAPI). Nếu chọn, bước này thay câu trả lời của P8.5. |
| P16.2 | **[AUTO]** | Đóng gói container, ghi log và vết yêu cầu, cổng đánh giá hồi quy trong CI dùng mini fixture. |
| P16.3 | **[AUTO]** | Ngân sách chi phí và độ trễ cho các đường có LLM; dashboard đánh giá. |
| P16.4 | **[DUYỆT]** | Dữ liệu thị trường trực tuyến và cảnh báo (giá, tin tức). Chỉ làm khi P14 cho kết quả dương và P14.1 đã có câu trả lời pháp lý. |

**Xong khi:** mỗi hạng mục được duyệt có test, có hướng dẫn chạy trong README, và CI xanh.

---

## Tổng hợp việc bạn phải làm thủ công

| Khi nào | Việc | Thời gian ước tính |
|---|---|---|
| P0 | Tạo khóa API, tạo `.env` | 10 phút |
| P0 | Sao lưu `data/processed/holdout/`, `gold_drafts/`, `data/external/` | 10 phút, nhắc lại sau mỗi giai đoạn |
| Mỗi điểm [DUYỆT] | Trả lời có/không | Vài phút mỗi lần |
| P6.4 (tùy chọn) | Tìm người có nền tảng kế toán duyệt 50 đến 100 câu | Phụ thuộc người duyệt |
| P7.5 | Quyết định chi phí API nếu cần | Vài phút |
| P8.6 | Quyết định công khai repo | Vài phút |
| P11.0 | Quyết định bắt đầu phần mở rộng, chọn hạng mục và phần đưa vào luận văn | Vài phút |
| P12.1, P12.4 | Duyệt danh sách chỉ số, tên gọi, nguồn phân ngành | Vài phút mỗi lần |
| P14.1 | Kiểm tra pháp lý về khuyến nghị đầu tư | Phụ thuộc người tư vấn |
| P10 | Viết, làm việc với giảng viên, bảo vệ luận văn | Phần lớn công sức của bạn |

Phần lớn việc còn lại, gồm code, test, đo đạc, gán nhãn silver, báo cáo và tài liệu, là **[AUTO]**. Khi cần dữ liệu mới, chi phí, quyền truy cập, người duyệt nhãn hoặc một quyết định nghiên cứu, agent dừng lại hỏi bạn.

## Rủi ro chính

| Rủi ro | Hệ quả | Cách xử lý |
|---|---|---|
| Không có người duyệt nhãn | Không có số liệu gold; hội đồng có thể hỏi về độ tin cậy của nhãn | P6.4; nếu không được thì ghi rõ giới hạn và nhấn mạnh kiểm tra trích dẫn trên trang gốc |
| Độ phủ thấp làm cổng 5% không chứng minh được | Lớp mới không được bật chính thức | P3 và P4 trước P5; chính sách P5.1 |
| Gói API miễn phí bị giới hạn hoặc đổi điều khoản | Thí nghiệm P7 chậm hoặc không chạy lại được | Bộ đệm đĩa ở P2.4; hỗ trợ nhiều nhà cung cấp |
| Mất file holdout hoặc dữ liệu cục bộ | Mất tập niêm phong, không tái lập được | P0.3 |
| Tập niêm phong dùng một lần | Sau P5 không còn tập kiểm tra sạch trên corpus này | P5.2, P6.5, hoặc adapter OCR ở P9 để có báo cáo mới |
| Phần mở rộng làm chậm roadmap cơ bản | Luận văn thiếu số đo của cổng M4 và M5 | P11 đến P16 chỉ bắt đầu sau P0 đến P8 (P11.0) |
| Bản phân tích của agent có câu sai nghe hợp lý | Người đọc tin vào câu không có căn cứ | Nhận định có cấu trúc (P13.4) và critic xác định (P13.5); đo tỷ lệ bỏ sót theo từng câu ở P13.7; critic không được coi là bảo đảm |
| Khuyến nghị đầu tư vướng pháp lý hoặc backtest bị thiên lệch | Không công khai được, hoặc kết quả sai | P14.1; backtest theo thời điểm, có mã hủy niêm yết và giai đoạn ngoài mẫu chốt trước (P14.4) |
