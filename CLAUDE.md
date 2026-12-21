# rea-desktop

App desktop (macOS chip Apple + Windows) để phân tích ngược video: mỗi cảnh quay là quay thật, AI tạo, 3D, dựng bằng code hay quay màn hình, kèm prompt tái tạo từng cảnh, tách âm thanh và kế hoạch làm lại. Lõi phân tích là repo mã nguồn mở [rea-video](https://github.com/JuneYaooo/rea-video) (Apache-2.0). App là một chương trình Python: mở **cửa sổ desktop** (pywebview) cho người dùng, và làm **cổng MCP** cho Claude / Codex gọi vào.

## Quy trình làm việc

Dự án theo **quy trình 10 giai đoạn** trong `.claude/rules/workflow.md`. Đầu mỗi phiên, đọc `docs/PROJECT_STATUS.md` để biết đang ở giai đoạn nào. Chủ dự án không phải lập trình viên chuyên nghiệp: giải thích dễ hiểu, từng bước, và **không viết code khi chưa có kế hoạch được xác nhận**.

Tài liệu đã duyệt là nguồn chính thức: `docs/01-prd.md` (yêu cầu), `docs/02-architecture.md` (kiến trúc). Quy tắc trong `.claude/rules/` phải khớp với các tài liệu này; thấy chỗ lệch thì báo, không tự chọn một bên.

## Nguyên tắc số một

1. **Không sửa code trong `vendor/rea-video/`.** Mọi thứ cần thay đổi hành vi đều làm ở lớp bọc `backend/rea_desktop/adapters/`. Xem `.claude/rules/upstream-rea-video.md`.
2. **Chạy được trên cả macOS và Windows.** Mọi đoạn code đụng tới đường dẫn, tiến trình con, encoding hay file tạm đều phải đúng trên cả hai. Xem `.claude/rules/cross-platform.md`.
3. **Video của người dùng không rời khỏi máy họ**, trừ khi họ tự bật VLM và nhập API key. Xem `.claude/rules/security-privacy.md`.
4. **Không bịa kết luận.** Kết quả phân tích nào không chắc thì giữ nguyên độ tin cậy và nhãn "cần soát lại" mà lõi trả về. Không làm tròn lên cho đẹp.

## Cấu trúc thư mục

```
vendor/rea-video/        lõi phân tích, git subtree, CỐ ĐỊNH phiên bản, không sửa
backend/rea_desktop/     gói Python của app
  adapters/              chỗ DUY NHẤT được import rea_video (rea.py, patches.py, review.py, result.py…)
  core/                  job, worker, SQLite, cài đặt, tải model, cập nhật app, gọi tiến trình con
  web/                   FastAPI + template HTML (Jinja2) + htmx + CSS
  mcp/                   MCP server (MCPServer): khai báo tool cho AI
  desktop.py             mở cửa sổ pywebview, chạy web server nội bộ
  cli.py                 điểm vào: `app` (mặc định), `mcp`, `analyze`, `info`
packaging/               PyInstaller spec, bộ cài Inno Setup (Windows), script build ffmpeg, ghi chú phát hành
tests/                   pytest; video mẫu ngắn trong tests/fixtures/
scripts/                 script build bộ cài, tiện ích cho dev
.github/workflows/       CI (ci), build bộ cài (build-mac, build-windows), phát hành (release)
docs/                    tài liệu theo từng giai đoạn + PROJECT_STATUS.md
```

Thư mục nào chưa có thì tạo đúng theo cấu trúc trên. Muốn đổi cấu trúc thì hỏi trước.

## Công nghệ (đã duyệt ở Bước 2)

| Phần | Chọn | Ghi chú |
|---|---|---|
| Python | **3.12** | Lõi rea-video cần 3.12 trở lên; OCR của lõi chưa hỗ trợ 3.13 |
| Quản lý môi trường | `uv` | `uv sync`, `uv run ...`; không dùng `pip install` trực tiếp |
| Lint / format | `ruff` | |
| Kiểm tra kiểu | `pyright` | chế độ `standard` |
| Test | `pytest` | |
| Cửa sổ desktop | `pywebview` | WebKit trên Mac, WebView2 trên Windows |
| Giao diện | FastAPI + Jinja2 + htmx + CSS thuần | Không Node, không bước build |
| MCP | thư viện `mcp` 2.x chính thức (`MCPServer`, trước đây tên FastMCP) | stdio |
| Lịch sử, job | SQLite (`sqlite3` có sẵn) | chế độ WAL |
| Đóng gói | PyInstaller (onedir) + ffmpeg static; `.dmg` (Mac), Inno Setup `.exe` (Windows) | build trên GitHub Actions, riêng từng hệ điều hành; không ký số (quyết định 15/12/2026) |

Muốn thêm thư viện mới thì nêu lý do và hỏi trước, nhất là thư viện có phần native hoặc nặng.

## Lệnh thường dùng

```bash
uv sync                                     # cài môi trường
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest -q
uv run rea-desktop                          # mở app desktop
uv run rea-desktop analyze <video>          # phân tích không qua giao diện
uv run rea-desktop mcp                      # MCP server qua stdio
uv run rea-desktop info                     # phiên bản, thư mục dữ liệu
```

## Quy tắc chi tiết

Nằm trong `.claude/rules/`, Claude Code tự nạp: file có `paths:` ở đầu chỉ nạp khi làm việc với các file khớp, file không có `paths:` luôn được nạp.

- `.claude/rules/workflow.md`: quy trình 10 giai đoạn, mẫu báo cáo (luôn áp dụng)
- `.claude/rules/architecture.md`: các lớp, luồng job, hai tiến trình dùng chung dữ liệu
- `.claude/rules/upstream-rea-video.md`: dùng và cập nhật lõi rea-video, các bản vá lúc chạy
- `.claude/rules/python-backend.md`: quy ước code Python
- `.claude/rules/mcp-server.md`: thiết kế tool MCP
- `.claude/rules/desktop-ui.md`: giao diện pywebview + htmx
- `.claude/rules/cross-platform.md`: macOS + Windows, ffmpeg, đóng gói
- `.claude/rules/security-privacy.md`: bảo mật, quyền riêng tư, giấy phép
- `.claude/rules/testing.md`: test và kiểm tra trước khi báo xong
- `.claude/rules/git-workflow.md`: nhánh, commit, PR

## Cách làm việc với chủ dự án

- Trao đổi bằng **tiếng Việt**. Code, tên biến, tên hàm, log và commit message viết bằng **tiếng Anh**. Giao diện tiếng Anh (mặc định) và tiếng Việt: mọi chuỗi để trong `web/i18n/en.json` và `vi.json`, hai file phải đủ câu như nhau. Cổng MCP trả lời AI bằng tiếng Anh. Báo cáo của lõi giữ tiếng Anh.
- Việc lớn (đổi kiến trúc, thêm phụ thuộc, đổi định dạng dữ liệu đã lưu, xoá file) thì hỏi trước.
- Báo cáo đúng sự thật: test fail thì nói fail và dán lỗi; bước nào chưa chạy, chưa thử trên Windows thì nói rõ.
