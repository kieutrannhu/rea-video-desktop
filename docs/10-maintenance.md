# Bảo trì và phát triển: rea-desktop

Phiên bản: 1.0, 15/12/2026
Trạng thái: **CHỜ XÁC NHẬN**

Tài liệu này ghi những việc cần làm định kỳ để app tiếp tục chạy đúng, an toàn và hợp pháp, kể cả khi không có ai sửa code thường xuyên.

## 1. Lịch việc định kỳ

| Khi nào | Việc | Ai | Ghi chú |
|---|---|---|---|
| Mỗi PR | CI xanh trên Mac + Windows; chạy `e2e` nếu sửa giao diện, `slow` nếu sửa worker / lõi / MCP | Claude | `.claude/rules/testing.md` |
| Mỗi lần phát hành | Theo `docs/09-release.md` | Claude chuẩn bị, chủ dự án duyệt | |
| Mỗi tháng | Xem repo rea-video gốc có gì mới (mục 2) | Claude | Chỉ cập nhật khi có lý do |
| Mỗi quý | Cập nhật thư viện Python (mục 3) | Claude | Nhánh `chore/deps-<tháng>` |
| Mỗi quý | Xem GitHub có sắp ngừng máy build nào không | Claude | Đã gặp: `macos-14` bị ngừng, phải chuyển sang `macos-15` |
| Mỗi năm | Kiểm tra bản sao lưu khoá ký còn mở được | Chủ dự án | `docs/09-release.md`, mục 7 |

## 2. Cập nhật lõi rea-video

Quy trình đầy đủ: `.claude/rules/upstream-rea-video.md`. Tóm tắt:

1. Làm trên nhánh và PR **riêng**, không gộp chung với việc khác.
2. `git subtree pull --prefix vendor/rea-video https://github.com/JuneYaooo/rea-video main --squash`.
3. Xoá lại `vendor/rea-video/docs/cases/` nếu bản mới mang nó về (ngoại lệ đã đồng ý 09/12/2026).
4. Kiểm tra các bản vá lúc chạy trong `adapters/patches.py` còn cần và còn đúng.
5. Chạy `uv run pytest -m slow` (lõi thật).
6. **So sánh kết quả cũ và mới** trên cùng bộ video mẫu.
   - Việc còn thiếu: quy tắc nhắc tới `scripts/compare_runs.py` nhưng **script này chưa có**. Cần viết trước lần cập nhật lõi đầu tiên.
7. **Đo lại kết nối mạng** (mục 5).
8. Ghi vào `vendor/UPSTREAM.md`: commit mới, ngày, lý do, ảnh hưởng tới app.
9. Kiểm tra giấy phép và `NOTICE` của lõi không đổi. Nếu lõi dùng model mới thì cập nhật `THIRD_PARTY_NOTICES.md`.

## 3. Cập nhật thư viện Python

1. `uv lock --upgrade` (hoặc `uv lock --upgrade-package <tên>` cho từng gói), rồi `uv sync`.
2. Chạy đủ: ruff, pyright, `pytest -q`, `-m e2e`, `-m slow`.
3. Chạy lại `scripts/gen_third_party_notices.py` và xem có thư viện nào đổi giấy phép không. Không thêm thư viện GPL / AGPL vào backend khi chưa hỏi chủ dự án.
4. **Đo lại kết nối mạng** (mục 5): thư viện có thể thêm telemetry khi lên phiên bản mới (đã gặp ở onnxruntime).
5. Những gói cần để ý:

| Gói | Vì sao |
|---|---|
| `onnxruntime` | Có telemetry. App tắt bằng `ORT_DISABLE_TELEMETRY=1` (`core/net.py`). Bản mới có thể đổi tên biến này |
| `opencv-python` / `opencv-python-headless` | Gói OCR kéo theo bản có giao diện; khi build phải chỉ giữ bản headless (CI có bước kiểm tra) |
| `pywebview`, `pythonnet` | Cửa sổ app; trên Windows cần `Python.Runtime.dll` trong bản đóng gói |
| `mcp` | Giao thức với Claude / Codex; bản 2.x có thể đổi API |
| `cryptography` | Kiểm tra chữ ký cập nhật |
| Python | Lõi cần 3.12; OCR của lõi chưa chạy trên 3.13. Không nâng Python khi lõi chưa hỗ trợ |

## 4. Model AI và giấy phép

- Model không nằm trong bộ cài, mà được tải lần đầu từ URL cố định của lõi, có kiểm tra SHA-256.
- Khi lõi đổi model hoặc URL: kiểm tra giấy phép model mới (UVR, SenseVoice, pyannote / 3D-Speaker…) và cập nhật `THIRD_PARTY_NOTICES.md` **trước** khi phát hành.
- ffmpeg: Mac build từ mã nguồn (`packaging/build_ffmpeg_mac.sh`, có SHA-256); Windows lấy bản dựng gyan.dev (`scripts/build_windows.ps1`, có SHA-256). Khi nâng phiên bản ffmpeg, cập nhật `packaging/FFMPEG.md` / `FFMPEG_WINDOWS.md` và kiểm tra lõi vẫn chạy (`-m slow`).

## 5. Đo kết nối mạng (làm lại sau mỗi lần đổi lõi / thư viện)

Mục tiêu: khi chưa bật VLM, phân tích video **không** mở kết nối ra ngoài.

1. Dùng thư mục dữ liệu riêng để không đụng lịch sử thật: `REA_DESKTOP_DATA_DIR=<thư mục tạm>`.
2. Chạy `uv run rea-desktop analyze --force tests/fixtures/sample-ai-fashion.mp4`.
3. Trong lúc chạy, cứ 0,2 giây ghi kết nối của cả cây tiến trình:
   - Mac: `lsof -nP -a -p <các pid> -i`.
   - Windows: `Get-NetTCPConnection -OwningProcess <pid>`.
4. Mọi kết nối không phải `127.0.0.1` đều là lỗi cần tìm nguyên nhân.
5. Nếu kết nối mở từ code C/C++ (Python không thấy), dùng `sample <pid>` trên Mac để xem thư viện nào đang dùng mạng.

Kết quả lần gần nhất: `docs/08-test-report.md`, mục 4.

## 6. Khi người dùng báo lỗi

Hỏi người dùng các file sau (không chứa API key; có thể chứa tên file video):

| File | Mac | Windows |
|---|---|---|
| Log cửa sổ app | `~/Library/Logs/rea-desktop/rea-desktop-app.log` | `%LOCALAPPDATA%\rea-desktop\Logs\rea-desktop-app.log` |
| Log MCP | `rea-desktop-mcp.log` cùng thư mục | như Mac |
| Log của một lần phân tích | `analysis.log` trong thư mục kết quả của job (nút "Mở thư mục") | như Mac |
| Log cập nhật | `~/Library/Caches/rea-desktop/updates/update.log` | `%LOCALAPPDATA%\rea-desktop\Cache\updates\update.log` |

Mỗi lỗi được sửa phải có một test tái hiện lỗi đó (`.claude/rules/testing.md`).

## 7. Tài khoản, khoá và dịch vụ

| Thứ | Ở đâu | Việc cần nhớ |
|---|---|---|
| Repo GitHub `kieutrannhu/rea-video-desktop` | GitHub | Nên bật xác thực hai lớp (2FA). Máy build Mac miễn phí vì repo public |
| Secret `UPDATE_SIGNING_KEY` | GitHub → Settings → Secrets | Không in ra log. Đổi khoá theo `docs/09-release.md`, mục 7 |
| Khoá ký (bản sao) | `~/.rea-desktop-release/` trên máy chủ dự án | Sao lưu thêm một bản an toàn |
| Chứng chỉ ký số Apple / Windows | Không có | Chủ dự án quyết định không mua (15/12/2026) |

## 8. Phát triển tiếp

- Tính năng để sau: `docs/01-prd.md`, mục 4.
- Mỗi tính năng mới đi theo quy trình Bước 6 (`.claude/rules/workflow.md`): giải thích, liệt kê file, kiểm tra ảnh hưởng, code, test, báo cáo, chờ nghiệm thu.
- Đổi kiến trúc, thêm thư viện, đổi định dạng dữ liệu đã lưu: hỏi chủ dự án trước.
- Đổi cấu trúc `jobs.db` hay `settings.json`: phải có bước migrate và test đọc dữ liệu cũ.
