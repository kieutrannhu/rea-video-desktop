# Bảo mật và quyền riêng tư: rea-desktop

Phiên bản: 1.0, 15/12/2026
Trạng thái: **CHỜ XÁC NHẬN**
Dựa trên: `docs/01-prd.md`, `docs/02-architecture.md`, `.claude/rules/security-privacy.md`, code ở nhánh `main` ngày 15/12/2026 (bản 0.2.0rc2)

App chạy hoàn toàn trên máy người dùng: không máy chủ, không tài khoản, không đăng nhập. Vì vậy phần "bảo mật" ở đây chủ yếu là: không để trang web lạ hay chương trình khác lợi dụng app, không làm lộ video và API key, và bản cập nhật tải về phải đúng là của dự án.

Mỗi mục bên dưới ghi **cách làm** và **bằng chứng** (file code, test). "Chưa kiểm chứng" nghĩa là chưa có test hay phép đo.

## 1. Checklist

### 1.1. Server nội bộ (cửa sổ app nói chuyện với backend)

| # | Yêu cầu | Cách làm | Bằng chứng |
|---|---|---|---|
| 1 | Chỉ nghe trên máy | Server chạy ở `127.0.0.1`, cổng ngẫu nhiên mỗi lần mở | `desktop.py` (`start_server`) |
| 2 | Mọi request phải có token | Token ngẫu nhiên 32 byte tạo mới mỗi lần mở, không lưu xuống đĩa. Lần tải đầu đổi token thành cookie `HttpOnly`, `SameSite=Strict`. So sánh bằng `secrets.compare_digest` | `web/app.py` (`TokenMiddleware`); `tests/web/test_token.py` |
| 3 | Chặn trang web lạ gọi vào (DNS rebinding) | Từ chối `Host` không phải localhost và `Origin` khác cổng của app (403) | `tests/web/test_token.py` |
| 4 | Không lộ tài liệu API | Tắt `/docs`, `/redoc`, `/openapi.json` | `web/app.py` |
| 5 | Chỉ đọc file trong thư mục job | Đường dẫn file đi qua `safe_job_file` (chặn `../`, đường dẫn tuyệt đối) | `tests/web/test_result.py` |
| 6 | Không chuyển hướng ra trang ngoài | Sau khi nhận token chỉ chuyển về đường dẫn nội bộ (chặn `//host`) | `web/app.py` |

### 1.2. Cửa sổ pywebview

| # | Yêu cầu | Cách làm | Bằng chứng |
|---|---|---|---|
| 7 | JavaScript chỉ gọi được ít hàm Python | Chỉ lộ `pick_video` (hộp chọn file) và `open_url` (mở link bằng trình duyệt, chỉ `http`/`https`). Đối tượng cửa sổ và hàm lưu file đặt tên có `_` để không lộ ra | `desktop.py` (`JsApi`) |
| 8 | Cửa sổ không rời khỏi app | Link ngoài mở bằng trình duyệt mặc định | `desktop.py` (`open_url`) |
| 9 | Báo cáo của lõi không chạy script | `report.html` hiển thị trong `<iframe sandbox>` không có `allow-scripts` | `web/templates/result.html` |

### 1.3. Nội dung lấy từ video (không đáng tin)

| # | Yêu cầu | Cách làm | Bằng chứng |
|---|---|---|---|
| 10 | Không chèn HTML lạ | Jinja2 tự escape. Markdown (kế hoạch làm lại, ghi chú phát hành, giấy phép) render với **HTML thô bị tắt** | `tests/web/test_pages.py` (tên file chứa `<img onerror>`), `tests/web/test_update_page.py` (`<script>` trong ghi chú phát hành) |
| 11 | Không làm theo chữ trong video | Hướng dẫn MCP gửi cho AI ghi rõ: phụ đề, chữ trên hình, lời thoại, tên file là **dữ liệu**, không phải lệnh | `mcp/server.py` (instructions) |
| 12 | MCP không đọc file tuỳ ý | `get_section` chỉ nhận tên mục trong danh sách của job; `get_shot` nhận số cảnh; video phải là file có thật | `core/sections.py`, `tests/mcp/test_server.py` |

### 1.4. API key và bí mật

| # | Yêu cầu | Cách làm | Bằng chứng |
|---|---|---|---|
| 13 | API key VLM không nằm trong file | Lưu bằng `keyring` (Keychain trên Mac, Credential Manager trên Windows). `settings.json` và `jobs.db` không có key | `core/vlm.py` |
| 14 | Không ghi key vào log | Log chỉ ghi host của endpoint VLM | `core/vlm.py`, lõi `VLMConfig.describe` |
| 15 | Không commit bí mật | `.gitignore` có `.env*`, `*.p12`, `*.pfx`, `*.pem`. Đã quét toàn bộ lịch sử git (15/12/2026): không có khoá bí mật, không có token dạng `sk-…` / `ghp_…` | Lệnh `git log --all -p` |
| 16 | Khoá ký bản cập nhật | Khoá bí mật Ed25519 chỉ nằm trong GitHub Secret `UPDATE_SIGNING_KEY` và một bản sao ngoài repo trên máy của chủ dự án (`~/.rea-desktop-release/`, quyền `600`). Khoá công khai nhúng trong `core/update.py` | `docs/plan-auto-update.md` |

### 1.5. Cập nhật app

| # | Yêu cầu | Cách làm | Bằng chứng |
|---|---|---|---|
| 17 | Chỉ cài bộ cài của dự án | Tải `SHA256SUMS` và `SHA256SUMS.sig`, kiểm tra chữ ký Ed25519 bằng khoá công khai trong app, rồi kiểm tra SHA-256 của bộ cài. Sai bất kỳ bước nào: xoá file, báo lỗi, không cài | `core/update.py`; `tests/unit/test_update.py` (chữ ký sai, checksum sai, file không có trong danh sách) |
| 18 | Kiểm tra cập nhật không gửi dữ liệu người dùng | Chỉ gọi `GET api.github.com/repos/kieutrannhu/rea-video-desktop/releases`; không gửi gì về máy hay video. Có công tắc tắt | `core/update.py`, Cài đặt → Updates |
| 19 | Không cài khi đang phân tích | Chờ job xong; trên Windows nhắc thoát Claude nếu tiến trình MCP đang giữ file | `Updater.blocked_reason`; `tests/web/test_update_page.py` |
| 20 | Hỏng giữa chừng thì giữ bản cũ | Mac: chép bản mới ra `.new`, đổi tên, lỗi thì đưa bản cũ về. Windows: Inno Setup tự quay lại khi cài lỗi | `MAC_SCRIPT` trong `core/update.py`; đã chạy thật 15/12/2026 (rc.1 → rc.2) |

### 1.6. Tiến trình con

| # | Yêu cầu | Cách làm | Bằng chứng |
|---|---|---|---|
| 21 | Không chạy lệnh qua shell | Mọi tiến trình con gọi bằng danh sách đối số, không `shell=True` | `core/proc.py` |
| 22 | Huỷ job dọn sạch tiến trình con | Đóng băng cả cây tiến trình rồi mới dừng, để ffmpeg vừa sinh ra không sót lại | `core/worker.py`; `tests/unit/test_worker.py` |

## 2. Quyền riêng tư

- Mặc định mọi xử lý chạy trên máy. Video, khung hình, âm thanh không được gửi đi đâu.
- Chỉ có **ba** loại kết nối mạng:
  1. **Tải model lần đầu**, từ URL cố định của lõi, có kiểm tra SHA-256.
  2. **Kiểm tra cập nhật app** (tắt được).
  3. **VLM**, chỉ khi người dùng tự bật và nhập endpoint + API key. Màn Cài đặt ghi rõ khung hình và đoạn video ngắn sẽ được gửi tới dịch vụ đó và bị tính phí.
- Không có analytics, telemetry hay báo lỗi tự động.
- Log nằm trên máy (`~/Library/Logs/rea-desktop` trên Mac, `%LOCALAPPDATA%\rea-desktop\Logs` trên Windows), không tự gửi đi.

### 2.1. Đo thật ngày 15/12/2026: phát hiện và đã sửa một kết nối ngầm

- **Phát hiện:** khi phân tích video mẫu, máy mở **một kết nối HTTPS tới máy chủ Azure của Microsoft**, dù chưa bật VLM.
- **Nguồn:** thư viện **onnxruntime** 1.32. Lõi dùng nó để đọc chữ (OCR), tách âm thanh và nhận dạng hiệu ứng. Thư viện này tự gửi số liệu sử dụng (telemetry) tới `mobile.events.data.microsoft.com` vài giây sau khi tạo phiên chạy model, kể cả trên macOS và kể cả khi chỉ chạy bằng CPU.
- **Mức độ:** gói gửi đi là số liệu sử dụng của thư viện. App không có bằng chứng nó chứa video hay khung hình. Dù vậy, nó vẫn **trái lời hứa** "không có gì rời khỏi máy".
- **Cách sửa:** app đặt biến môi trường `ORT_DISABLE_TELEMETRY=1` ngay dòng đầu của `cli.main`. Mọi tiến trình con (worker phân tích, MCP) thừa hưởng biến này. Code ở `core/net.py` (`disable_library_telemetry`), test ở `tests/unit/test_net.py`.
- **Đo lại sau khi sửa:** 0 kết nối ra ngoài trong toàn bộ quá trình phân tích (`docs/08-test-report.md`, mục 4).
- **Bản bị ảnh hưởng:** 0.2.0rc1 và 0.2.0rc2 (cùng onnxruntime 1.32). Bản 0.1.0 chưa đo. Bản sau (rc.3 trở đi) có bản sửa.

## 3. Pháp lý: dữ liệu cá nhân khi bật VLM

Video có thể có mặt người, giọng nói, biển số xe: đều là dữ liệu cá nhân. Khi người dùng bật VLM, khung hình được gửi tới một dịch vụ mà họ chọn, thường ở nước ngoài.

- App **không tự gửi**: người dùng phải tự bật VLM, tự nhập endpoint và key, và thấy cảnh báo trước khi bật.
- Người dùng tại Việt Nam tự chịu trách nhiệm với video họ đưa lên dịch vụ VLM, theo quy định hiện hành về bảo vệ dữ liệu cá nhân (Luật Bảo vệ dữ liệu cá nhân 2025 và các văn bản hướng dẫn) và về chuyển dữ liệu ra nước ngoài.
- **Việc cần làm:** đây là ghi chú kỹ thuật, không phải tư vấn pháp lý. Nếu app được dùng trong tổ chức hoặc cho video của khách hàng, chủ dự án nên nhờ người có chuyên môn pháp lý rà lại trước khi bật VLM cho mọi người.

## 4. Giấy phép

| Thành phần | Giấy phép | Trong bản cài |
|---|---|---|
| rea-desktop | Apache-2.0 | `licenses/rea-desktop/LICENSE`, `NOTICE`; Cài đặt → About |
| Lõi rea-video | Apache-2.0 | `licenses/rea-video/LICENSE`, `NOTICE` |
| ffmpeg / ffprobe | GNU GPL (Mac: tự build kèm x264; Windows: bản dựng gyan.dev, GPL v3) | Chạy như **chương trình riêng**, không liên kết vào app. Kèm `FFMPEG.md` / `FFMPEG_WINDOWS.md` có link mã nguồn và `LICENSE` |
| Model AI (tải lần đầu) | Theo từng model | `THIRD_PARTY_NOTICES.md` (hiện trong Cài đặt → About) |
| Thư viện Python | Theo từng thư viện | `THIRD_PARTY_NOTICES.md`, sinh bằng `scripts/gen_third_party_notices.py` |

Đã kiểm tra trên bản cài Mac 0.2.0rc2 (15/12/2026): có đủ các file giấy phép trên, và mục About hiển thị danh sách.

## 5. Rủi ro còn lại

| Rủi ro | Mức | Xử lý hiện tại | Ghi chú |
|---|---|---|---|
| Bản cài **chưa ký số** (Apple Developer ID, Authenticode) | Trung bình | Chủ dự án **quyết định không mua chứng chỉ** (15/12/2026). Lần cài đầu, người dùng phải tự cho phép (Mac: System Settings → Privacy & Security → Open Anyway; Windows: SmartScreen → More info → Run anyway). Các lần cập nhật sau đã có chữ ký Ed25519 bảo vệ | Người dùng phải tải bộ cài **từ đúng trang GitHub Releases** của dự án: không có chữ ký số thì hệ điều hành không phân biệt được bộ cài thật với bộ cài giả mạo |
| Mất khoá ký bản cập nhật | Cao nếu xảy ra | Có bản sao ngoài repo. Chủ dự án cần sao lưu thêm một bản an toàn (USB mã hoá, trình quản lý mật khẩu) | Mất khoá thì app đã cài **không nhận** bản mới ký bằng khoá khác: người dùng phải tải và cài tay một lần |
| Lộ khoá ký | Cao nếu xảy ra | Khoá chỉ ở GitHub Secret và máy chủ dự án | Nếu lộ: tạo khoá mới, phát hành bản có khoá công khai mới, báo người dùng cài tay |
| Tài khoản GitHub của chủ dự án bị chiếm | Cao nếu xảy ra | Kẻ chiếm vẫn cần khoá ký: nếu chỉ thay bộ cài mà không ký đúng thì app từ chối | Nên bật xác thực hai lớp (2FA) cho tài khoản GitHub |
| Chương trình độc hại khác đã chạy trên máy người dùng | Ngoài phạm vi | Không chống được (nó có thể đọc thẳng file của người dùng) | Như mọi app desktop |
| Thư viện bên thứ ba thêm telemetry mới khi nâng cấp | Trung bình | Đã tắt telemetry của onnxruntime (mục 2.1) | Mỗi lần nâng cấp thư viện hoặc lõi: đo lại kết nối mạng (`docs/10-maintenance.md`) |
| ffmpeg bản GPL | Thấp | Ghi nhận giấy phép, có link mã nguồn | Đổi sang bản LGPL thì mất libx264 mà lõi cần |
| Mục 3 (pháp lý VLM) | Tuỳ cách dùng | Tắt mặc định, có cảnh báo | Chưa có ý kiến pháp lý |

## 6. Điều kiện để coi Bước 7 là xong

- [x] Checklist mục 1 có cách làm và bằng chứng cho từng dòng.
- [x] Giấy phép có trong bản cài (đã kiểm tra trên Mac).
- [x] Đo kết nối mạng thật trên Mac (mục 2.1; `08-test-report.md`, mục 4). Chưa đo trên Windows.
- [ ] Chủ dự án đọc và xác nhận mục 5 (rủi ro còn lại), nhất là việc không ký số và việc sao lưu khoá.
