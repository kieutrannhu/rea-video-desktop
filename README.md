# rea-desktop

App desktop (Mac chip Apple + Windows) phân tích ngược video: từng cảnh được quay thật, tạo bằng AI, 3D, dựng bằng code hay quay màn hình; prompt tái tạo từng cảnh; tách giọng / nhạc / hiệu ứng và phụ đề; kế hoạch làm lại. Có cổng **MCP** để Claude / Codex tự phân tích và viết prompt.

Lõi phân tích: [rea-video](https://github.com/JuneYaooo/rea-video) (Apache-2.0), nằm ở `vendor/rea-video`, cố định phiên bản.

> Trạng thái: đang phát triển. Xem tiến độ ở [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

## Cần có

- macOS 12+ chip Apple, hoặc Windows 10/11 x64
- [uv](https://docs.astral.sh/uv/) (tự cài Python 3.12 nếu máy chưa có)
- ffmpeg trong PATH (khi phát triển; bản cài sẵn sẽ đóng kèm)
  - Mac: `brew install ffmpeg`
  - Windows: `winget install Gyan.FFmpeg`

## Chạy khi phát triển

```bash
uv sync                     # cài môi trường (lần đầu tải khá nhiều thư viện)
uv run rea-desktop          # mở cửa sổ app
uv run rea-desktop info     # xem phiên bản và thư mục dữ liệu
uv run rea-desktop analyze ~/Downloads/video.mp4   # phân tích trong Terminal (Ctrl+C để huỷ)
uv run rea-desktop mcp      # chạy cổng MCP qua stdio (cho Claude / Codex)
```

Tuỳ chọn của `analyze`: `--force` (phân tích lại video đã có kết quả), `--vlm` (dùng VLM theo biến `REA_VLM_*`, gửi khung hình ra ngoài và tính phí), `--json` (in kết quả dạng JSON). Mã thoát: 0 xong, 1 lỗi, 2 sai tham số, 130 đã huỷ.

Muốn thử mà không đụng lịch sử thật: đặt `REA_DESKTOP_DATA_DIR` sang một thư mục khác.

## Kết nối Claude / Codex (MCP)

Mở app → mục **Kết nối AI**: bấm "Thêm vào Claude Desktop" (app sao lưu file cấu hình cũ và giữ nguyên các mục khác), hoặc sao chép lệnh cho Claude Code / đoạn cấu hình cho Codex. Sau đó nói với Claude, ví dụ:

> Dùng rea-desktop phân tích video ~/Downloads/ten-video.mp4, rồi xem từng cảnh và viết prompt cho từng cảnh.

Claude sẽ tự phân tích, xem ảnh từng cảnh và gửi lại đánh giá + prompt; màn hình Kết quả trong app hiện prompt ngay. Phân tích chạy được cả khi cửa sổ app đang đóng.

## Kiểm tra code

```bash
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest -q            # test nhanh (mặc định bỏ qua test chậm và test giao diện)
uv run pytest -m slow -q    # chạy lõi thật trên video mẫu, gồm cả luồng MCP qua stdio (~9 phút)
uv run pytest -m e2e -q -p no:playwright   # Playwright điều khiển Chrome qua mọi màn hình, sáng + tối (~30 giây)
```

## Đóng gói bản Mac (chip Apple)

```bash
bash scripts/build_mac.sh   # lần đầu tự build ffmpeg (~10 phút), sau đó ~1 phút
```

Ra `packaging/dist/rea-desktop.app` và `packaging/dist/rea-desktop-<phiên bản>-mac-arm64.dmg`. ffmpeg được build từ mã nguồn chính thức (bản GPL có libx264), chi tiết ở `packaging/FFMPEG.md`. Bản cài **chưa ký Developer ID**: cách mở lần đầu ở `packaging/MO_LAN_DAU.txt` (cũng có trong file .dmg).

## Cấu trúc

```
backend/rea_desktop/   code của app (adapters, core, web, mcp, desktop.py, cli.py)
vendor/rea-video/      lõi phân tích (không sửa; xem vendor/UPSTREAM.md, vendor/PATCHES.md)
tests/                 pytest
docs/                  yêu cầu, kiến trúc, dữ liệu, giao diện, trạng thái dự án
.claude/               quy tắc cho Claude Code
```

## Tài liệu

| Tài liệu | Nội dung |
|---|---|
| [docs/01-prd.md](docs/01-prd.md) | Yêu cầu sản phẩm, MVP, tiêu chí nghiệm thu |
| [docs/02-architecture.md](docs/02-architecture.md) | Kiến trúc, công nghệ, số đo hiệu năng, lỗi đã biết của lõi |
| [docs/03-data.md](docs/03-data.md) | Dữ liệu: SQLite, thư mục job, cài đặt, nâng cấp, xoá |
| [docs/04-ux.md](docs/04-ux.md) | Màn hình, luồng thao tác; bản phác thảo ở `docs/mockup/index.html` |

## Giấy phép bên thứ ba

- rea-video: Apache-2.0 (`vendor/rea-video/LICENSE`, `vendor/rea-video/NOTICE`)
- Danh sách đầy đủ (ffmpeg, model AI, thư viện Python): `backend/rea_desktop/licenses/THIRD_PARTY_NOTICES.md` (tạo lại bằng `uv run python scripts/gen_third_party_notices.py`), cũng xem được trong app ở Cài đặt → Giới thiệu.
