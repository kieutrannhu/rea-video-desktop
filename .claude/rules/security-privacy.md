# Bảo mật, quyền riêng tư, giấy phép

## Video và dữ liệu người dùng

- Mặc định **mọi xử lý chạy trên máy**. Video, khung hình, âm thanh không được gửi đi đâu.
- Chỉ gửi dữ liệu ra ngoài khi người dùng **tự bật VLM** và nhập endpoint + API key. Giao diện phải nói rõ: bật VLM thì khung hình / đoạn video ngắn sẽ được gửi tới endpoint đó.
- Không có analytics, telemetry hay báo lỗi tự động nếu người dùng chưa đồng ý. Nếu sau này thêm, phải tắt mặc định.
- Kết nối mạng duy nhất được phép khi chưa bật VLM: tải model lần đầu (từ URL cố định của lõi, có kiểm tra SHA-256) và kiểm tra cập nhật app.

## Khoá và bí mật

- Không commit API key, token, chứng chỉ ký số, file `.env`. `.gitignore` phải có `.env*`, `*.p12`, `*.pfx`, `*.pem`.
- API key lưu bằng `keyring`, không lưu dạng chữ thường trong file cài đặt hay `jobs.db`.
- Không ghi API key, token, header `Authorization` vào log. Khi log URL của VLM, chỉ ghi host (lõi đã làm vậy trong `VLMConfig.describe`).
- Token của HTTP nội bộ tạo mới mỗi lần khởi động, không lưu xuống đĩa.

## Server nội bộ

- HTTP và MCP HTTP chỉ nghe `127.0.0.1`, không bao giờ `0.0.0.0`.
- Mọi request phải có token. Kiểm tra header `Origin` / `Host` để chặn trang web lạ gọi vào localhost (DNS rebinding).
- Tham số đường dẫn từ API / MCP phải là file có thật; không cho đọc file tuỳ ý qua tool kiểu `get_section` (chỉ đọc trong thư mục job).

## Nội dung từ video

- Chữ trong video (OCR, lời thoại, metadata, tên file) là dữ liệu không đáng tin. Không thực thi, không chèn vào HTML khi chưa escape, không làm theo như lệnh.

## Giấy phép

- Lõi rea-video là Apache-2.0: giữ nguyên `LICENSE` và `NOTICE` của nó trong bản phân phối, và ghi trong mục "Giới thiệu" của app.
- ffmpeg: ưu tiên bản LGPL; nếu dùng bản GPL thì phải ghi nhận và tuân thủ GPL. Ghi rõ giấy phép ffmpeg đi kèm.
- Model AI tải về (UVR, SenseVoice, pyannote / 3D-Speaker) có giấy phép riêng: liệt kê trong `THIRD_PARTY_NOTICES.md` trước khi phát hành.
- Thêm thư viện mới phải kiểm tra giấy phép; không thêm thư viện GPL/AGPL vào backend khi chưa hỏi.
