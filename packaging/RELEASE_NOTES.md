## What's new in 0.2.0

- **English interface** (default) and Vietnamese, switch in *Settings → Language*.
- **One-click connection** to Claude Desktop, Claude Code and Codex on the *Connect AI* screen.
- **In-app updates:** the app tells you when a new version is out; click *Update* and it downloads, checks the
  signature, installs and reopens. Optional automatic updates in *Settings → Updates*.
- **Privacy:** the usage reporting built into a library used for analysis (onnxruntime) is now switched off,
  so nothing leaves your computer unless you turn on a VLM.
- Stopping an analysis no longer leaves a video tool running in the background; many smaller fixes.
- Open source under the Apache License 2.0.

**Có gì mới (tiếng Việt):** giao diện tiếng Anh và tiếng Việt; kết nối Claude / Codex một cú bấm; app tự báo
và cài bản mới (có kiểm tra chữ ký); tắt tính năng gửi số liệu sử dụng của thư viện onnxruntime; huỷ phân
tích không còn sót tiến trình chạy ngầm; mã nguồn mở Apache-2.0.

## Download

| | |
|---|---|
| macOS 12+ on Apple silicon (M1 or newer) | `rea-desktop-<version>-mac-arm64.dmg` |
| Windows 10 / 11 (64-bit) | `rea-desktop-setup-<version>-windows-x64.exe` |

The installers are not code-signed, so the first launch shows a warning (only once; updates installed from inside the app are not blocked again):

- **macOS:** open the app once, click *Done*, then *System Settings → Privacy & Security → Open Anyway*.
- **Windows:** on "Windows protected your PC", click *More info → Run anyway*.

`SHA256SUMS` lists the checksum of each file. Your data and settings are kept when you install a newer version.

**Tiếng Việt:** tải file `.dmg` (Mac chip Apple) hoặc `.exe` (Windows). Bản cài chưa ký số: Mac vào
*Cài đặt hệ thống → Quyền riêng tư & Bảo mật → Vẫn mở*; Windows bấm *More info → Run anyway*. Cài bản mới
không mất lịch sử và cài đặt. Đổi giao diện sang tiếng Việt ở *Settings → Language / Ngôn ngữ*.
