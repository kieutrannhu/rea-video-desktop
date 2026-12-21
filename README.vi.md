[English](README.md) · **Tiếng Việt**

# rea-desktop

App desktop cho macOS (chip Apple) và Windows, dùng để phân tích ngược cách một video được làm ra. Thả video vào,
rea-desktop cho biết từng cảnh là quay thật, AI tạo, 3D, dựng bằng code hay quay màn hình. App viết prompt để
tạo lại từng cảnh, tách giọng nói / nhạc nền / hiệu ứng, lấy phụ đề và gợi ý kế hoạch làm lại.

App cũng là một **MCP server**, nên Claude (Desktop hoặc Code) và Codex có thể tự phân tích video, xem từng
cảnh và viết prompt giúp bạn.

Lõi phân tích là dự án mã nguồn mở [rea-video](https://github.com/JuneYaooo/rea-video) (Apache-2.0), cố định
phiên bản trong `vendor/rea-video`.

![Màn hình Phân tích](docs/images/analyze-vi.png)

## Quyền riêng tư

Mọi thứ chạy trên máy bạn. Video, khung hình, âm thanh không bị gửi đi đâu, trừ khi bạn tự bật VLM (tuỳ chọn)
trong Cài đặt và nhập API key của mình: khi đó khung hình và đoạn video ngắn của video phân tích bằng VLM được
gửi tới dịch vụ đó. Kết nối mạng duy nhất còn lại là tải model phân tích một lần (khoảng 450 MB, từ github.com
và modelscope.cn, có kiểm tra SHA-256) và kiểm tra cập nhật (chỉ hỏi GitHub bản mới nhất là bản nào; tắt được
trong Cài đặt). Không có telemetry: tính năng gửi số liệu sử dụng có sẵn trong onnxruntime, một thư viện mà
phần phân tích dùng, đã được tắt (xem [docs/07-security.md](docs/07-security.md)).

## Cài đặt

> Tải bộ cài ở [bản phát hành mới nhất](https://github.com/kieutrannhu/rea-video-desktop/releases/latest).

| | |
|---|---|
| macOS 12 trở lên, chip Apple (M1 trở lên) | `rea-desktop-<phiên bản>-mac-arm64.dmg`: kéo app vào thư mục Applications |
| Windows 10 / 11 (64-bit) | `rea-desktop-setup-<phiên bản>-windows-x64.exe`: không cần quyền quản trị |

Bộ cài **chưa ký số**, nên lần mở đầu có cảnh báo:

- **macOS:** mở app một lần, bấm *Xong*, rồi vào *Cài đặt hệ thống → Quyền riêng tư & Bảo mật* và bấm
  *Vẫn mở* (Open Anyway).
- **Windows:** ở thông báo màu xanh "Windows protected your PC", bấm *More info* (Thông tin thêm) rồi
  *Run anyway* (Vẫn chạy).
  Hướng dẫn có hình cho người mới: [docs/huong-dan-cai-dat-windows.md](docs/huong-dan-cai-dat-windows.md).

Lần mở đầu tiên app tải model phân tích (khoảng 450 MB, một lần). Sau đó chạy không cần mạng.
App mặc định tiếng Anh; đổi sang tiếng Việt ở *Settings → Language / Ngôn ngữ*.

## Cập nhật

Từ bản 0.2.0, mỗi khi mở và mỗi ngày một lần, app hỏi GitHub xem có bản mới không (chỉ hỏi bản mới nhất là
bản nào). Có bản mới thì thanh bên hiện thông báo; mở ra và bấm **Cập nhật**. App tự tải bộ cài, kiểm tra
chữ ký, đóng lại, cài rồi mở lại. Các bài phân tích, cài đặt và kết nối AI vẫn giữ nguyên. Ở *Cài đặt → Cập
nhật* có thể tắt việc kiểm tra, cho tự cập nhật khi đóng app, hoặc nhận cả bản thử.

## Dùng cùng Claude hoặc Codex (MCP)

Mở mục **Kết nối AI** trong app và bấm **Kết nối** cho Claude Desktop, Claude Code hoặc Codex. App chỉ thêm mục
`rea-desktop` của mình, giữ một bản sao file cấu hình cũ và không đụng tới các MCP server khác. Khởi động lại
ứng dụng AI, rồi hỏi, ví dụ:

> Dùng rea-desktop phân tích video ~/Downloads/ten-video.mp4, rồi xem từng cảnh và viết prompt cho từng cảnh.

Claude sẽ tự phân tích, xem ảnh từng cảnh và gửi lại đánh giá + prompt; màn hình Kết quả trong app hiện ngay.
Phân tích chạy được cả khi cửa sổ app đang đóng.

![Màn hình Kết nối AI](docs/images/connect-vi.png)

## Build từ mã nguồn

Cần có: [uv](https://docs.astral.sh/uv/) (tự cài Python 3.12 nếu máy chưa có) và, khi phát triển, ffmpeg trong
PATH (`brew install ffmpeg` / `winget install Gyan.FFmpeg`). Bộ cài có sẵn ffmpeg riêng.

```bash
uv sync                     # cài môi trường
uv run rea-desktop          # mở cửa sổ app
uv run rea-desktop info     # phiên bản và thư mục dữ liệu
uv run rea-desktop analyze ~/Downloads/video.mp4   # phân tích trong Terminal (Ctrl+C để huỷ)
uv run rea-desktop mcp      # cổng MCP qua stdio (cho Claude / Codex)
```

Tuỳ chọn của `analyze`: `--force` (phân tích lại video đã có kết quả), `--vlm` (dùng VLM theo các biến
`REA_VLM_*`: gửi khung hình ra ngoài và tính phí), `--json`. Mã thoát: 0 xong, 1 lỗi, 2 sai tham số, 130 đã
huỷ. Muốn thử mà không đụng lịch sử thật: đặt `REA_DESKTOP_DATA_DIR` sang thư mục khác.

### Kiểm tra code

```bash
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest -q                           # test nhanh
uv run pytest -m slow -q                   # chạy lõi thật trên video mẫu, gồm cả MCP qua stdio (~6 phút)
uv run pytest -m e2e -q -p no:playwright   # Playwright điều khiển Chrome qua mọi màn hình, sáng + tối
```

### Đóng gói

- macOS: `bash scripts/build_mac.sh` → `packaging/dist/rea-desktop-<phiên bản>-mac-arm64.dmg`. ffmpeg được
  build từ mã nguồn chính thức (bản GPL có libx264), chi tiết ở `packaging/FFMPEG.md`.
- Windows: chạy `scripts/build_windows.ps1` trên máy Windows; xem [docs/build-windows.md](docs/build-windows.md).
- GitHub Actions: `build-mac` và `build-windows` tự build và kiểm tra từng bộ cài (tab Actions → *Run
  workflow*). Đẩy một tag phiên bản (`git tag v0.2.0 && git push origin v0.2.0`) sẽ chạy `release`: build cả
  hai và tạo bản phát hành **nháp** kèm bộ cài, `SHA256SUMS` và chữ ký của nó (`SHA256SUMS.sig`, app kiểm
  tra khi tự cập nhật); người dùng chỉ thấy sau khi bấm *Publish release*. Tag có hậu tố (`v0.3.0-rc.1`) là
  bản thử, chỉ báo cho người bật nhận bản thử. Quy trình đầy đủ: [docs/09-release.md](docs/09-release.md).

## Cấu trúc

```
backend/rea_desktop/   code của app (adapters, core, web, mcp, desktop.py, cli.py)
  web/i18n/            toàn bộ chữ giao diện: en.json và vi.json
vendor/rea-video/      lõi phân tích (không sửa; xem vendor/UPSTREAM.md, vendor/PATCHES.md)
packaging/             spec PyInstaller, bộ cài, ghi chú ffmpeg
tests/                 pytest
docs/                  yêu cầu, kiến trúc, dữ liệu, giao diện, bảo mật, kiểm thử, phát hành,
                       bảo trì, trạng thái dự án
```

## Giấy phép

rea-desktop dùng giấy phép [Apache 2.0](LICENSE) (xem thêm [NOTICE](NOTICE)). Thành phần bên thứ ba:

- rea-video: Apache-2.0 (`vendor/rea-video/LICENSE`, `vendor/rea-video/NOTICE`).
- ffmpeg (đóng kèm trong bộ cài): GPL; model AI và thư viện Python: xem
  [THIRD_PARTY_NOTICES.md](backend/rea_desktop/licenses/THIRD_PARTY_NOTICES.md), cũng xem được trong app ở
  *Cài đặt → Giới thiệu*.
