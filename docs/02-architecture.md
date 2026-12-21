# Kiến trúc hệ thống: rea-desktop

Phiên bản: 1.0, 19/11/2026
Trạng thái: **ĐÃ DUYỆT** (19/11/2026), lỗi lấy khung hình xử lý theo phương án A
Dựa trên: `docs/01-prd.md` bản 1.0

## Ghi chú sau khi duyệt (cập nhật 21/12/2026, bản app 0.2.0)

Phần dưới là bản đã duyệt, giữ nguyên. Những điểm thực tế đã khác:

- **Dịch vụ ngoài:** thêm GitHub Releases API để kiểm tra và tải bản cập nhật app (F10, `core/update.py`); bộ cài được kiểm chữ ký Ed25519 trước khi cài.
- **Đóng gói:** macOS ra `.dmg`, Windows ra bộ cài Inno Setup `.exe`; cả hai build trên GitHub Actions (`.github/workflows/`). Không ký số.
- **Bản vá lúc chạy** (phương án A) nằm ở `adapters/patches.py`. Chỗ duy nhất import `rea_video` là cả gói `adapters/` (`rea.py`, `patches.py`, `review.py`, `result.py`, `models.py`, `corelock.py`), không chỉ `rea.py`.
- **Gọi lõi:** app gọi thẳng hàm Python của lõi (`decompose(use_vlm=…)`, `rea_video.review.apply_answers`), không qua CLI `--vlm` / `apply-review`.
- **Telemetry thư viện:** `core/net.py` tắt telemetry của onnxruntime cho mọi tiến trình (`ORT_DISABLE_TELEMETRY=1`, 15/12/2026).

## 1. Tóm tắt một câu

Một chương trình Python duy nhất, mở một **cửa sổ desktop** hiển thị giao diện, đồng thời làm **cổng MCP** cho Claude / Codex. Mọi việc phân tích do lõi rea-video làm, chạy trên máy người dùng.

## 2. Sơ đồ

```
 Người dùng                                   Claude Desktop / Claude Code / Codex / ChatGPT desktop
     │                                                     │ (tự khởi chạy, giao tiếp qua stdio)
     ▼                                                     ▼
┌─────────────────────────────┐              ┌─────────────────────────────┐
│ Cửa sổ app (pywebview)      │              │ rea-desktop mcp             │
│  hiển thị giao diện web     │              │  (tiến trình MCP)           │
│        │ http://127.0.0.1   │              │                             │
│        ▼                    │              │                             │
│ Giao diện (FastAPI + HTML)  │              │                             │
└────────┬────────────────────┘              └──────────────┬──────────────┘
         │                                                  │
         └──────────────────┐            ┌──────────────────┘
                            ▼            ▼
                 ┌─────────────────────────────────┐
                 │ core: job, cài đặt, lịch sử      │
                 │  jobs.db (SQLite) + thư mục job  │◄── dùng chung giữa app và MCP
                 └───────────────┬─────────────────┘
                                 ▼
                 ┌─────────────────────────────────┐
                 │ worker (tiến trình con riêng)    │
                 │  adapters/rea.py → rea-video     │──► ffmpeg (đóng kèm)
                 └───────────────┬─────────────────┘
                                 │ chỉ khi người dùng bật VLM
                                 ▼
                      Dịch vụ VLM (Gemini / tương thích OpenAI)
```

## 3. Sáu thành phần theo quy trình

| Thành phần (quy trình) | Trong dự án này | Ghi chú |
|---|---|---|
| Frontend | Giao diện web đơn giản (HTML do backend tạo + htmx), hiển thị trong cửa sổ **pywebview** | Không cần Node, không bước build |
| Backend | Python: FastAPI (giao diện) + MCPServer của thư viện `mcp` 2.x (cổng AI) + worker | Một ngôn ngữ cho cả app |
| Database | **SQLite** trên máy (`jobs.db`) | Không cần máy chủ database. Chi tiết ở Bước 3 |
| File storage | Thư mục dữ liệu của app trên máy (`<data_dir>/jobs/<job_id>/`) | Video gốc **không** chép vào, chỉ lưu đường dẫn |
| Authentication | **Không có đăng nhập.** Server nội bộ chỉ nghe 127.0.0.1, có token ngẫu nhiên | Mỗi người cài trên máy mình |
| External services | VLM (tuỳ chọn, người dùng tự nhập key); tải model lần đầu từ GitHub | Không có dịch vụ nào khác |

## 4. Công nghệ đề xuất và lý do

| Phần | Chọn | Lý do | Đã cân nhắc nhưng không chọn |
|---|---|---|---|
| Ngôn ngữ | **Python 3.12** | Lõi rea-video là Python. **Đã thử thực tế:** lõi dùng cú pháp chỉ có từ Python 3.12 (dù tài liệu của nó ghi hỗ trợ từ 3.10), chạy bằng 3.11 bị lỗi ở bước tạo báo cáo. Gói OCR của lõi chưa hỗ trợ 3.13 | 3.11 (bản nháp cũ): không chạy được; 3.13: thiếu OCR |
| Cửa sổ app | **pywebview** | Dùng trình duyệt có sẵn của hệ điều hành (WebKit trên Mac, WebView2 trên Windows), viết hoàn toàn bằng Python, đóng gói được bằng PyInstaller | **Tauri + React** (bản nháp cũ): cần thêm Rust + Node + pnpm, ba ngôn ngữ, phải chạy backend dạng sidecar. Quá nặng cho MVP 1 ngày và khó bảo trì cho người không chuyên. **Electron**: bộ cài lớn, cũng cần Node |
| Giao diện | **FastAPI + Jinja2 + htmx**, CSS đơn giản | Không cần bước build frontend, sửa giao diện chỉ là sửa file HTML. htmx đủ cho cập nhật tiến độ và danh sách | React: mạnh hơn nhưng thêm Node, build, kiểu dữ liệu. Có thể chuyển sau nếu giao diện phức tạp lên |
| Cổng AI | **`mcp` 2.x (`MCPServer`, trước đây tên FastMCP)**, chạy qua stdio | Chuẩn chung, Claude Desktop / Code, Codex và ChatGPT desktop đều gọi được | |
| Lịch sử, job | **SQLite** (thư viện chuẩn `sqlite3`) | Có sẵn trong Python, một file, không cài gì thêm | PostgreSQL / Supabase: cần máy chủ, không hợp app chạy trên máy |
| Môi trường dev | **uv** | Nhanh, khoá phiên bản thư viện | |
| Kiểm tra code | ruff, pyright, pytest | | |
| Đóng gói (MVP-B) | **PyInstaller (onedir)** + ffmpeg bản static | Một công cụ cho cả Mac và Windows | Nuitka: build chậm, cấu hình khó hơn |

**Thay đổi so với bản nháp cũ:** bỏ Tauri + React + pnpm, thay bằng pywebview + htmx. Hệ quả: app chỉ còn **một ngôn ngữ (Python)**, MVP-A làm nhanh hơn, và sau này người không chuyên dễ đọc hiểu hơn.

## 5. Các luồng chính

### 5.1 Phân tích qua giao diện

1. Người dùng kéo video vào cửa sổ → giao diện gọi `POST /jobs`.
2. `core` ghi job vào `jobs.db` (trạng thái `queued`), trả `job_id`.
3. Worker (tiến trình con) lấy job, gọi lõi rea-video, ghi tiến độ vào `jobs.db`.
4. Giao diện cập nhật tiến độ mỗi 1–2 giây (htmx), khi xong hiện báo cáo.

### 5.2 Phân tích và tạo prompt qua Claude (MCP)

1. Người dùng nói với Claude: "phân tích video ~/Downloads/abc.mp4".
2. Claude gọi `analyze_video` → `wait_job` → `get_overview`.
3. Claude gọi `get_shot` cho từng cảnh, xem ảnh, viết prompt và nhận xét.
4. Claude gọi `submit_review` → lõi gộp vào kết quả (lệnh `apply-review` của rea-video), báo cáo được làm lại.
5. Job này cũng hiện trong lịch sử của cửa sổ app.

### 5.3 Prompt bằng VLM trong app

Bật VLM trong cài đặt → worker chạy lõi với `--vlm`, lõi tự gọi VLM và ghi prompt từng cảnh.

### 5.4 Hai tiến trình dùng chung dữ liệu

Cửa sổ app và tiến trình MCP có thể chạy cùng lúc (Claude tự mở MCP kể cả khi app đang tắt). Cả hai đọc ghi chung `jobs.db`:

- SQLite bật chế độ WAL để hai bên đọc ghi an toàn.
- Một job chỉ được một worker nhận (cập nhật trạng thái bằng một câu lệnh có điều kiện).
- Giới hạn số job chạy cùng lúc (mặc định 1) tính trên toàn máy, không phải trên từng tiến trình.

## 6. Kết nối AI (cấu hình MCP)

App có màn hình "Kết nối AI" hiện sẵn đoạn cấu hình. Lệnh chạy MCP trỏ tới chính file chạy của app với tham số `mcp`.

| Ứng dụng AI | Nơi cấu hình | Mức hỗ trợ |
|---|---|---|
| Claude Desktop | `claude_desktop_config.json` | Hỗ trợ chính thức MCP chạy trên máy |
| Claude Code | lệnh `claude mcp add` | Hỗ trợ chính thức |
| Codex (CLI / app) | `~/.codex/config.toml` | Hỗ trợ MCP chạy trên máy |
| ChatGPT desktop | dùng chung `~/.codex/config.toml` với Codex | Có hỗ trợ theo các hướng dẫn mới, nhưng **có báo lỗi** công cụ không hiện trong một số cuộc chat (đặc biệt trên Windows). Coi là "thử nghiệm" |
| ChatGPT bản web | Không chạy được MCP trên máy | Không hỗ trợ trong MVP |

## 7. Hiệu năng đo thực tế

Máy đo: MacBook Pro M1 Pro, 16 GB RAM, macOS 15.7. Lõi rea-video commit `ac47077`, có OCR + nhận dạng giọng nói, **không bật VLM**.

| Video | Độ dài | Python | Thời gian | Kết quả |
|---|---|---|---|---|
| `dual_role.mp4` (10 cảnh) | 19 giây | 3.11 | 3 phút 16 giây | **Lỗi** ở bước tạo báo cáo (lõi cần Python 3.12). Có tải model khoảng 460 MB |
| `dual_role.mp4` (10 cảnh) | 19 giây | 3.12 | **1 phút 37 giây** | **Thành công**, model đã có sẵn. Có cảnh báo: bước phân biệt người nói bị bỏ qua (lỗi checksum model) |
| `unboxing.mp4` (khoảng 70 cảnh) | 72 giây | 3.12 | 2 phút 57 giây rồi dừng | **Lỗi** ở bước lấy khung hình (xem 7.1). Phần cắt cảnh và phân loại đã chạy xong trong khoảng 2 phút 50 giây |

Kết luận:

- Video 1 phút ước tính **3–4 phút** trên Mac M1 Pro khi đã có model, đạt mục tiêu 5 phút của PRD. Con số chính xác sẽ đo lại sau khi xử lý lỗi 7.1.
- Máy dùng nhiều nhân CPU (thời gian CPU gấp khoảng 4–6 lần thời gian thực), nên giới hạn **1 job cùng lúc** là đúng.
- Lần đầu cần tải khoảng **460 MB** model, nên màn hình "Khởi tạo lần đầu" (F9) là bắt buộc.
- Một video 19 giây tạo ra khoảng **20 MB** kết quả. Lịch sử cần có nút xoá và hiện dung lượng.

### 7.1 Lỗi của lõi phát hiện khi đo

| Lỗi | Nguyên nhân (đã tái hiện) | Ảnh hưởng | Đề xuất xử lý |
|---|---|---|---|
| Cần Python 3.12 | `report.py` dùng cú pháp f-string chỉ có từ Python 3.12 | Chạy bằng 3.11 không ra báo cáo | Dùng Python 3.12 |
| **Video nhiều cảnh bị lỗi khi lấy khung hình** | Lõi gọi ffmpeg với một biểu thức chọn khung hình rất dài (mỗi khung một điều kiện). Đã thử trực tiếp với ffmpeg 8.1.1: **100 khung chạy được, 138 khung báo lỗi** "Cannot allocate memory" | Video có nhiều cảnh (khoảng trên 30–40 cảnh, tuỳ video) **không phân tích xong**. Đây là loại video phổ biến (quảng cáo cắt nhanh) | **Phương án A (đề xuất):** trong `adapters/rea.py`, thay hàm lấy khung hình của lõi bằng bản chia nhỏ (mỗi lần tối đa 50 khung) lúc chạy, không sửa file nào của lõi. Đồng thời báo lỗi lên repo gốc. **Phương án B:** tìm một bản ffmpeg cũ hơn không bị giới hạn này để đóng kèm (chưa chắc có). **Phương án C:** sửa trực tiếp lõi (trái nguyên tắc số một, cần bạn đồng ý) |
| Model phân biệt người nói sai checksum | File tải về khác mã kiểm tra lõi ghi sẵn, tải lại vẫn sai. Có thể repo gốc đã thay file model | Báo cáo thiếu phần "ai đang nói", phần còn lại vẫn chạy | Tạm chấp nhận ở MVP, báo lỗi lên repo gốc, theo dõi bản cập nhật |
| Lõi gọi `ffmpeg` theo tên, lấy từ PATH | Thiết kế của lõi | App phải chỉ đúng ffmpeg đóng kèm | Worker đặt thư mục ffmpeg đóng kèm lên đầu PATH trước khi gọi lõi |

### 7.2 Prompt từng cảnh khi không bật VLM

Đã kiểm tra kết quả thật: khi không có VLM và không có ai soát ảnh, prompt trong `video/remake.md` chỉ là **khung trống** (mỗi cảnh ghi "no description: write one in the image review"). Điều này khớp với PRD: prompt từng cảnh **cần Claude (qua MCP) hoặc VLM**. Khi không có hai đường đó, giao diện phải nói rõ và hướng dẫn cách bật.

## 8. Cấu trúc thư mục

```
vendor/rea-video/        lõi phân tích, git subtree, cố định phiên bản, không sửa
backend/rea_desktop/
  adapters/rea.py        chỗ duy nhất import rea_video
  core/                  job, worker, SQLite, cài đặt, tải model, gọi tiến trình con
  web/                   FastAPI + template HTML (Jinja2) + htmx + CSS
  mcp/                   MCPServer: khai báo tool
  desktop.py             mở cửa sổ pywebview, chạy web server nội bộ
  cli.py                 điểm vào: `app` (mặc định), `mcp`, `analyze`
packaging/               PyInstaller spec, script lấy ffmpeg
tests/
scripts/
docs/
```

So với bản nháp cũ: bỏ thư mục `app/` (Tauri), `api/` đổi thành `web/` vì nó vừa là API vừa trả giao diện.

## 9. Rủi ro kiến trúc

| Rủi ro | Mức | Cách xử lý |
|---|---|---|
| WebView2 chưa có trên một số máy Windows 10 cũ | Thấp | Windows 11 có sẵn; app kiểm tra và chỉ link cài khi thiếu |
| pywebview + PyInstaller trên Windows cần thêm bước đóng gói (pythonnet) | Trung bình | Thử đóng gói sớm ở MVP-B |
| Hai tiến trình cùng ghi SQLite | Thấp | WAL + nhận job bằng câu lệnh có điều kiện; có test |
| ChatGPT desktop chưa ổn định với MCP chạy trên máy | Trung bình | Ưu tiên Claude / Codex; ChatGPT ghi là thử nghiệm |
| Lõi rea-video ghi sai phiên bản Python tối thiểu; có thể còn lỗi tương tự chưa lộ | Trung bình | Cố định Python 3.12; test "hợp đồng" chạy lõi thật trên video mẫu mỗi lần cập nhật; báo lỗi lên repo gốc |
| Tải model có thể hỏng giữa chừng (đã gặp: model phân biệt người nói sai checksum ở lần đầu) | Trung bình | Màn hình khởi tạo kiểm tra từng model, tự xoá file hỏng và tải lại, có nút thử lại |
| htmx không đủ khi giao diện phức tạp lên | Thấp | Có thể chuyển dần sang React sau, backend giữ nguyên |

## 10. Quy tắc cần cập nhật khi kiến trúc này được duyệt

- `CLAUDE.md`: bảng công nghệ (Python 3.12), cấu trúc thư mục, lệnh thường dùng.
- `.claude/rules/python-backend.md`: đổi Python 3.11 thành 3.12.
- `.claude/rules/upstream-rea-video.md`: ghi chú lõi cần Python 3.12+.
- `.claude/rules/architecture.md`: bỏ Tauri sidecar, thêm phần hai tiến trình dùng chung SQLite; bỏ ghi chú "bản nháp".
- `.claude/rules/desktop-ui.md`: viết lại cho pywebview + Jinja2 + htmx.
- `.claude/rules/cross-platform.md`: bỏ Mac chip Intel, thêm WebView2.
- `.claude/rules/testing.md`: bỏ lệnh pnpm.
- `.claude/rules/mcp-server.md`: thêm Codex / ChatGPT desktop.
