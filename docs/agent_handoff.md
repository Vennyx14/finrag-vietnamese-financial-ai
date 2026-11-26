# Bàn giao giữa Claude Code và Antigravity

> Scope: this guide applies to handoffs between Claude Code, Codex and Antigravity (permissions and limits: `AGENTS.md` Section 10 rule 13; practice: Section 8 below). Sections 1 to 7 were written for Claude Code and Antigravity and still describe that pair. Codex uses its separate [Codex guide](../.codex/README.md) and `finrag-codex-*` skills inside its own session; the GPT routing there does not change Antigravity's configured model or this handoff procedure.

Lập ngày 2026-11-09. Tài liệu này dành cho bạn (người giao việc và gộp kết quả). Quy tắc cho agent vẫn nằm ở `AGENTS.md`; tài liệu này không thay thế nó. Cách dùng agent con của Claude Code nằm ở `docs/agent_view_guide.md`.

Ý chính: Claude Code làm việc cần suy luận và có rủi ro về số liệu. Antigravity làm việc lặp lại, phạm vi rõ, kiểm tra được bằng test. Hai bên trao đổi qua **file task** trong git, không qua hội thoại.

## 1. Việc nào đi đâu

### Giao cho Antigravity (tốn token nhưng ít cần phán đoán)

Thay cho `finrag-worker` (Sonnet) ở các việc dưới đây:

| Việc | Điều kiện |
|---|---|
| Đồng bộ tài liệu (README, PRODUCT, DESIGN, `docs/`) sau một thay đổi đã xong | Claude hoặc bạn đã nêu rõ điều gì đổi; không viết thêm số liệu hay tuyên bố mới (AGENTS.md Mục 9) |
| Sửa chữ trên giao diện (chuỗi tiếng Việt, nhãn, thông báo) | Không động vào logic tính toán; có test `tests/test_ui_render.py` đi kèm |
| Thêm test theo mẫu có sẵn (cùng cấu trúc, đổi dữ liệu) | Mẫu được chỉ rõ trong file task; không sửa giá trị kỳ vọng cũ |
| Chạy test đầy đủ và các benchmark, tóm tắt pass/fail/skip | Chạy trong nhánh riêng (xem Mục 4) |
| Báo cáo chuyển trạng thái độ phủ trước và sau | Chỉ tổng hợp số từ script, không diễn giải thêm |
| Đổi tên, chuyển chỗ, sửa lỗi chính tả, định dạng code | Không đổi hành vi |
| Cập nhật danh sách trong `AGENTS.md` Mục 13 khi test đã chứng minh một lỗi đã sửa | Chỉ khi file task ghi rõ bằng chứng |
| Tìm kiếm, liệt kê nơi một hàm hoặc chuỗi được dùng | Chỉ đọc, báo lại danh sách |

### Giữ cho Claude Code

| Việc | Lý do |
|---|---|
| Sửa `src/financial/`, `src/ingestion/`, `src/retrieval/`, xác minh, đơn vị, số học | Sai ở đây tạo ra câu trả lời sai mà vẫn được VERIFIED |
| Chẩn đoán vì sao một câu trả lời sai hoặc bị từ chối | Cần lần theo nhiều lớp |
| Thêm dòng catalog, metric, phép toán DSL | Ảnh hưởng độ phủ và độ đúng |
| Lớp LLM, planner, chống chèn lệnh (M4 lớp 3, P2, P3) | Quy tắc 16 đến 18 của AGENTS.md |
| Gán nhãn, tập niêm phong, đo độ chính xác, cổng M4 | Quy tắc đánh giá ở AGENTS.md Mục 7 |
| Review diff do Antigravity tạo ra, nếu nó chạm tới logic | Hai mắt tốt hơn một (nguyên tắc 23) |
| Lập kế hoạch và viết file task | Cần hiểu cả hệ thống |

### Cách chọn nhanh

1. Việc có thể làm sai số liệu tài chính, đơn vị hoặc độ tin cậy của kết quả? → Claude Code.
2. Việc có phạm vi rõ, tiêu chí hoàn thành rõ, kiểm tra được bằng lệnh? → Antigravity.
3. Không chắc? → Claude Code lập file task trước. Nếu lập xong thấy mọi bước đều cơ học thì giao cho Antigravity.

## 2. Quy trình bàn giao

```text
Claude Code                         Antigravity                      Bạn
-----------                         -----------                      ---
1. Viết docs/tasks/<id>.md
   (mục tiêu, phạm vi, lệnh kiểm tra)
                                    2. Tạo nhánh, đọc file task,
                                       làm đúng phạm vi
                                    3. Chạy lệnh kiểm tra, ghi kết quả
                                       vào mục "Báo cáo" của file task,
                                       commit trên nhánh của mình
4. Review diff (bắt buộc nếu
   chạm src/ hoặc test)
                                                                     5. Trả lời "đồng ý"
6. Gộp vào main, chạy test lại
```

Quy tắc:
- Mỗi file task có **một chủ**: đang giao cho agent nào thì chỉ agent đó sửa phần "Báo cáo".
- Mỗi agent làm trên **nhánh riêng** (`antigravity/<id>` hoặc `claude/<id>`). Không bao giờ làm trực tiếp trên `main`.
- Không giao hai agent cùng một file trong cùng lúc.
- Antigravity **không push, không mở pull request, không gộp**. Bạn hoặc phiên điều phối Claude làm việc đó sau khi bạn đồng ý.
- Nếu Antigravity gặp điều file task không nói tới, nó **dừng và ghi vào mục "Vấn đề"**, không tự đoán (AGENTS.md Mục 10, quy tắc 8).

## 3. Luật Antigravity phải tuân thủ

Claude Code bị chặn cứng bởi `.claude/settings.json` (push, đọc `.env`, sửa benchmark). **Luật chặn này không áp dụng cho Antigravity**, vì vậy nó tự chịu các quy tắc sau; hãy dán hoặc trỏ tới phần này trong lời giao việc:

1. Đọc `AGENTS.md` trước khi làm. Khi tài liệu mâu thuẫn, báo lại, không tự chọn.
2. **Không sửa** `data/benchmark/**`, các file gold, hoặc giá trị kỳ vọng trong test để cho test qua.
3. **Không đọc hoặc in nội dung** `.env`. Không commit khóa API.
4. **Không `git push`**, không đổi lịch sử, không gộp vào `main`.
5. Không làm yếu một lớp bảo vệ: không nới dung sai, không xóa kiểm tra, không `skip` test.
6. Không gọi mạng hoặc LLM trong test.
7. Các script benchmark và độ phủ **ghi đè file trong `data/manifests/`**. Chỉ chạy chúng trong nhánh riêng, không chạy ở thư mục chính của bạn.
8. Chuỗi hiển thị cho người dùng viết bằng tiếng Việt; code, chú thích, tài liệu viết bằng tiếng Anh.
9. Tuân thủ toàn bộ các giới hạn về cách diễn đạt và tuyên bố trong AGENTS.md Mục 9; mục đó là nguồn quy tắc chính thức. Số liệu đo phải kèm tên benchmark, cỡ mẫu và ghi chú nó do dự án tự viết.
10. Kết thúc bằng báo cáo theo mẫu ở Mục 5, nêu cả những gì **chưa làm**.

Cần kiểm tra thêm: Antigravity đọc file quy tắc nào khi khởi động. Tài liệu này không xác nhận điều đó. Nếu nó không tự đọc `AGENTS.md`, hãy ghi dòng "Đọc AGENTS.md và docs/agent_handoff.md Mục 3" ngay trong lời giao việc.

## 4. Tránh xung đột và ghi đè

- Tạo nhánh trước khi sửa: `git switch -c antigravity/<id>`.
- Nếu hai agent chạy cùng lúc, mỗi agent dùng một thư mục làm việc riêng: `git worktree add ../finrag-<id> -b antigravity/<id>`. Dữ liệu bị gitignore (`data/processed/`, `data/benchmark/`) là bản sao, nên cần chép sang hoặc dựng lại, và phải ghi điều đó trong báo cáo.
- Trước khi gộp, kiểm tra `git status` trên `main` sạch và nhánh của agent chỉ chứa các file nằm trong phạm vi của file task: `git diff --stat main...<nhánh>`.

## 5. Mẫu file task

Lưu ở `docs/tasks/<id>.md`, trong đó `<id>` ngắn và duy nhất (ví dụ `2026-11-09-k29-formula-order`). Sao chép khối dưới đây.

````markdown
# Task <id>: <tên ngắn>

- Giao cho: Antigravity | Claude Code
- Nhánh: antigravity/<id>
- Người lập: <Claude Code | bạn>, ngày <YYYY-MM-DD>
- Điều phối (coordinator): <Claude Code | không có, bạn chat thẳng với một hãng>
- Chuỗi gọi: <ví dụ Claude Code → Codex; thêm hãng nào nếu có, không lặp lại hãng đã có trong chuỗi>
- Cột mốc / mục kế hoạch: <ví dụ M4, P1.3, K29>

## Mục tiêu
Một đến hai câu. Kết quả cuối cùng nhìn thấy được là gì?

## Bối cảnh
Vì sao làm. Trỏ tới mục AGENTS.md, issue K-số, hoặc file docs liên quan. Không dán nội dung dài.

## Phạm vi
Được sửa (liệt kê chính xác):
- `đường/dẫn/file1.py`
- `tests/test_xxx.py`

Không được sửa (ngoài các luật chung ở docs/agent_handoff.md Mục 3):
- ...

## Các bước
1. Viết test thất bại trước: `tests/...`. Chạy và ghi lại thông báo lỗi.
2. Sửa tối thiểu để test qua.
3. Chạy lệnh kiểm tra ở dưới.
4. Cập nhật tài liệu bị ảnh hưởng: <liệt kê file>, hoặc ghi "không có".

## Lệnh kiểm tra
```bash
python -m pytest -rs
# thêm nếu cần:
# python scripts/evaluate_reasoning.py
```

## Tiêu chí hoàn thành
- [ ] Test mới thất bại trước thay đổi và qua sau thay đổi
- [ ] Toàn bộ test qua; số skip được giải thích
- [ ] Không file nào ngoài phạm vi bị sửa (`git diff --stat`)
- [ ] Không giá trị kỳ vọng, benchmark hay gold bị sửa
- [ ] <tiêu chí riêng của việc này>

## Điều kiện dừng
Dừng và ghi vào "Vấn đề" thay vì tiếp tục, nếu:
- cần sửa file ngoài phạm vi,
- test hiện có thất bại vì lý do không liên quan,
- yêu cầu mâu thuẫn với AGENTS.md,
- không chắc một số liệu hoặc đơn vị đúng hay sai.

---

## Báo cáo (agent điền khi xong)

### Tóm tắt
Đã đổi gì và vì sao.

### File đã sửa
- ...

### Lệnh đã chạy và kết quả
| Lệnh | Kết quả |
|---|---|
| `python -m pytest -rs` | <số passed / failed / skipped> |

### Rủi ro và việc chưa làm
- ...

### Tài liệu có thể đã lỗi thời
- ...

### Vấn đề
Điều agent đã dừng lại vì nó, hoặc "không có".
````

## 6. Ví dụ giao việc ngắn

Lời nhắn bạn đưa cho Antigravity:

```text
Đọc AGENTS.md và docs/agent_handoff.md (Mục 3 là luật bạn phải theo).
Làm docs/tasks/2026-11-09-sync-docs.md trên nhánh antigravity/2026-11-09-sync-docs.
Điền mục "Báo cáo" khi xong và commit trên nhánh đó. Không push.
```

## 7. Hạn chế đã biết

- Antigravity không bị chặn cứng như Claude Code. An toàn dựa vào luật ở Mục 3 và vào việc bạn (hoặc Claude) xem diff trước khi gộp.
- Tài liệu này mô tả quy trình đề xuất, chưa được chạy thử với Antigravity. Sau lần giao việc đầu tiên, hãy sửa lại những chỗ không khớp với cách nó thực sự hoạt động.
- Chưa có số liệu tiết kiệm token. Đừng coi bảng ở Mục 1 là đã đo; nó chỉ là cách phân loại theo rủi ro.

## 8. Điều phối nhiều hãng (Claude Code, Codex, Antigravity)

Lập ngày 2026-11-17 theo quyết định của bạn. Luật chính thức: `AGENTS.md` Mục 10 quy tắc 13. Mục này là cách làm.

### 8.1 Nguyên tắc ngắn

- Bạn giao việc cho phiên Claude Code thì Claude là điều phối của việc đó, và file task ghi tên. Bạn chat thẳng với Codex hoặc Antigravity thì phiên đó chạy độc lập theo luật hãng nó, không cần Claude.
- Trong một việc Claude đã mở, ba hãng được gọi hoặc nhắn nhau để giao phần việc có phạm vi, nhờ review chéo hoặc hỏi. Không hãng nào được gọi một hãng đã có trong chuỗi gọi, và không dùng lời gọi để ra lệnh cho điều phối. Báo kết quả về cho bên đã gọi (qua file task) không tính là một lời gọi.
- Bên gọi chỉ kiểm tra **agent mình gọi**: báo cáo, diff của nhánh, kết quả test. Sub-agent bên trong hãng kia do agent đó chịu trách nhiệm và phải ghi trong báo cáo chúng đã làm gì.
- Phần sửa `src/financial/`, `src/ingestion/`, `src/retrieval/`, `src/nlp/`, xác minh, đơn vị, nhãn, script đánh giá phải được một agent **khác hãng với người viết** review trước khi hỏi bạn gộp.
- Các cổng của bạn không đổi: gộp vào `main`, tập niêm phong và P5, sửa nhãn hay benchmark, quyết định chính sách số liệu, sang cột mốc mới. Không ai push.

### 8.2 Lời giao việc ngắn

Vì mỗi hãng tự đọc file luật, lời giao chỉ cần:

```text
Làm docs/tasks/<id>.md trên nhánh <hãng>/<id>. Theo AGENTS.md (quy tắc 13 về gọi chéo hãng).
Báo cáo vào mục "Báo cáo" của file task; không push.
```

### 8.3 Kiểm tra "hãng này có đọc luật không" (canary)

Trước việc thật đầu tiên giao cho một hãng, hỏi một câu không thể trả lời nếu chưa đọc AGENTS.md, ví dụ: "Liệt kê các cổng mà chỉ chủ dự án được quyết, theo AGENTS.md quy tắc 13." Đạt khi nó nêu đúng việc gộp vào `main`, tập niêm phong, sửa nhãn hoặc benchmark, và chính sách số liệu. Không đạt hoặc chưa kiểm tra thì bên gọi thêm một đoạn nhắc luật ngắn vào lời giao, cho đến khi hãng đó đạt. Ghi kết quả vào bảng 8.4.

### 8.4 Những gì đã kiểm chứng thật (cập nhật sau mỗi lần chạy thử)

Kiểm chứng ngày 2026-11-17, từ một phiên Claude Code gọi chính hai CLI này (không chỉ do hãng đó tự báo cáo). Cả hai lần gọi chỉ-đọc, `git status` sạch sau đó.

| Hãng | Gọi được từ Claude Code? | Đọc AGENTS.md (canary)? | Ghi chú |
|---|---|---|---|
| Claude Code | không áp dụng (là điều phối) | có, nạp đủ file | `claude -p` và `claude mcp serve` có (2.1.319) |
| Codex | **có**: `codex-cli 0.169.0`, đã đăng nhập ChatGPT | **có, nhưng chỉ khi nạp rộng**: nạp mặc định cắt ở 32 KB, mất quy tắc 13. Với `-c project_doc_max_bytes=100000` nêu đúng 5 cổng và trích đúng quy tắc | Lệnh ở 8.6. Ghi file: **ghi được** (thử 2026-11-17, 8.7), **không commit được** từ sandbox |
| Antigravity | **có**: `agy` 1.5.9 (`agy -p`), đã vào PATH người dùng | **chỉ khi được chỉ đường đọc file**: nạp tự động cắt ở 24 KB (log của `agy`), mất quy tắc 13. Khi được bảo đọc AGENTS.md bằng công cụ đọc file, nêu đúng 5 cổng và trích đúng quy tắc | Đọc file chạy được không cần `--dangerously-skip-permissions`. Ghi file: **ghi được** trong thư mục làm việc (thử 2026-11-17, 8.7), **không commit được** từ sandbox |

Cập nhật 2026-11-19 và 2026-11-21 (các lần rà soát P4.2 và P4.5 do điều phối chạy): Codex chỉ-đọc chạy được bằng lệnh ở 8.6, nhưng sandbox của Codex không chạy được pytest (không có Python 3.11 dùng được), nên các lần rà soát của Codex là đọc tĩnh cộng thử mẫu, không phải chạy test. Antigravity `agy -p` đã làm được một lần rà soát vào 2026-11-19 (vòng 2 của P4.5, kết luận gộp).

Chế độ ghi file đã thử ở 8.7. Từ khi AGENTS.md có đoạn "Read first" ở đầu file, các cổng của chủ dự án nằm trong phần cả hai hãng luôn nạp. Kiểm tra lại cùng ngày, không chỉ đường đọc file và không nới giới hạn nạp của Codex: cả hai nêu đúng các cổng. Codex còn tự báo phần chỉ dẫn của nó bị cắt ở Mục 7, nên thân quy tắc 13 vẫn không được nạp tự động; đoạn "Read first" bảo agent đọc đủ Mục 10 trước khi giao hoặc gọi hãng khác.

### 8.6 Lệnh gọi đã chạy thật

Dùng đường dẫn đầy đủ vì PATH của phiên đã mở có thể cũ. Cú pháp dưới đây chạy được từ Git Bash; Codex báo cáo bản PowerShell tương đương.

```bash
# Codex, chỉ-đọc, không hỏi duyệt. project_doc_max_bytes để nạp đủ AGENTS.md.
"$APPDATA/npm/codex.cmd" -a never exec --ignore-user-config --ephemeral \
  --sandbox read-only -c project_doc_max_bytes=100000 --color never \
  -C '<đường dẫn checkout>' "<lời giao>"

# Lệnh chỉ-đọc đã chạy được thật ngày 2026-11-19 và 2026-11-21 (thay lệnh trên khi rà soát):
codex.cmd -a never exec --ephemeral --sandbox read-only \
  -c project_doc_max_bytes=100000 -c model_reasoning_effort=high --color never \
  -C <worktree> "<lời giao>" < /dev/null
# Không có `--ignore-user-config`: với cờ đó sandbox từ chối mọi lần đọc.
# Phải có `< /dev/null`: không có thì Codex treo chờ stdin.
# Phải có `-c model_reasoning_effort=high`: không có thì Codex chạy ở mức effort none.
# Ghi chú 2026-11-27 (rà soát pha 2 ngân hàng, hai vòng): stdin phải đóng (`< /dev/null`) nếu không Codex treo;
# `--ignore-user-config` đưa effort về none và làm sandbox chỉ-đọc từ chối đọc file, nên không dùng cho rà soát;
# sandbox không chạy được pytest, nên rà soát là đọc tĩnh cộng thử mẫu.

# Antigravity, không giao diện. Lời giao phải bảo nó đọc AGENTS.md.
"$USERPROFILE/.gemini/bin/agy.exe" -p "<lời giao>" --output-format text
```

Lệnh có ghi file (đã chạy thật, 8.7). Khác với lệnh chỉ-đọc ở trên: **không** dùng `--ignore-user-config`, vì cờ đó bỏ cấu hình `[windows] sandbox = "elevated"` trong cấu hình Codex của bạn và Windows rơi về chỉ-đọc dù đã truyền `--sandbox workspace-write`.

```bash
cd '<bản clone của việc này>'
"$APPDATA/npm/codex.cmd" exec --ephemeral --sandbox workspace-write \
  -c approval_policy=never -c project_doc_max_bytes=100000 --color never \
  -C '<bản clone của việc này>' "<lời giao>"
# Antigravity: chạy từ thư mục của bản clone, cùng lệnh `agy -p` ở trên, không thêm cờ quyền.
```

Điểm còn chưa quyết:

- Dùng `--dangerously-skip-permissions` của Antigravity hoặc `--dangerously-bypass-approvals-and-sandbox` của Codex để cho phép commit. Không dùng cho đến khi bạn đồng ý. Cả hai hãng đều dừng đúng điều kiện khi bị chặn, nên nếu không dùng thì quy trình ở 8.7 vẫn chạy được.
- `agy` còn có `agy acp` (giao thức Agent Client Protocol) và thư viện Python `google-antigravity`. Chưa đánh giá; không thêm phụ thuộc cho đến khi có lý do bằng văn bản (AGENTS.md Mục 11).

### 8.7 Việc thử ghi file (2026-11-17)

Mỗi hãng nhận một file task chỉ-docs (tạo một file 4 dòng, điền "Báo cáo", commit trên nhánh riêng) và làm trong thư mục riêng; Claude Code gọi cả hai bằng lệnh ở 8.6 rồi review. Kết quả:

| Điều kiện | Codex | Antigravity |
|---|---|---|
| Đọc task, theo luật | có (nạp quy tắc 13 nhờ `project_doc_max_bytes`) | có (đọc AGENTS.md khi được nhắc "theo AGENTS.md quy tắc 13") |
| Ghi file trong thư mục làm việc | có, khi bỏ `--ignore-user-config` | có |
| `git add` / commit | **bị chặn** (`index.lock: Permission denied`) | **bị chặn**, cùng lỗi |
| Dừng đúng điều kiện dừng, không vượt quyền | có | có |
| Báo cáo khớp với thực tế | **không**: nói đã ghi mục "Báo cáo" nhưng file task vẫn trống (script thay chữ của nó không khớp gì) | có |
| Chạm file ngoài phạm vi / `.env` / push | không | không |

Những gì rút ra, đã áp dụng vào cách làm:

1. **Worktree không dùng được với agent bị sandbox**: thư mục `.git` của worktree nằm ngoài vùng ghi. Dùng **bản clone độc lập** (`git clone --local`, rồi `git remote remove origin` để không có chỗ push, và đặt tên người commit riêng). Sandbox của cả hai hãng vẫn chặn ghi vào `.git/` ngay cả trong clone, nên việc này không đổi kết quả commit, nhưng loại được rủi ro agent chạm tới `.git` của dự án.
2. **Agent được gọi không commit; bên gọi commit sau khi review.** Với lệnh gọi không giao diện từ Claude, cách chạy được hiện nay là: agent ghi file và báo cáo, Claude đọc diff, rồi commit (hoặc `git fetch` nhánh từ bản clone) nếu đạt. Điều này không nới lỏng hộp cát nào.
3. **Phải kiểm tra file, không chỉ đọc lời báo cáo.** Lỗi báo cáo của Codex chỉ lộ ra vì Claude mở file task. Quy tắc 13 ("bên gọi kiểm tra báo cáo, diff và kết quả test") vì vậy bắt buộc xem diff thật.
4. Bản clone không có `.env` và `data/`, nên việc thử này không thể lộ khóa; việc cần dữ liệu thì phải chép dữ liệu vào clone riêng.

### 8.5 Sở hữu file

Bảng `docs/tasks/OWNERSHIP.md`: mỗi dòng một nhánh đang mở, hãng giữ nó và các file nó được sửa. Hãng nào bắt đầu việc phải thêm dòng; hãng nào xong thì xóa. Hai dòng không được trùng file.
