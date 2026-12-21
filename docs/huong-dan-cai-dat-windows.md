# Cài rea-desktop trên Windows

rea-desktop xem một video và cho biết từng cảnh được làm bằng cách nào (quay thật, AI tạo, 3D, quay màn hình…), tách lời thoại và nhạc, gợi ý cách làm lại. Mọi thứ chạy ngay trên máy bạn, video không bị gửi đi đâu.

**Máy cần:** Windows 10 hoặc 11 (64-bit), còn trống khoảng 3 GB, có mạng ở lần mở đầu tiên.

## Bước 1: Tải file cài

Mở trang https://github.com/kieutrannhu/rea-video-desktop/releases/latest. Ở mục **Assets** cuối trang, bấm file `rea-desktop-setup-<phiên bản>-windows-x64.exe` để tải về. Trình duyệt có thể cảnh báo file ít người tải: chọn **Giữ lại** (Keep).

## Bước 2: Chạy file cài

1. Bấm đúp file `rea-desktop-setup-….exe` vừa tải (thường nằm trong thư mục **Downloads**).
2. Nếu hiện khung xanh **"Windows protected your PC"** (Windows đã bảo vệ máy tính của bạn):
   - bấm chữ **More info** (Thông tin thêm),
   - rồi bấm nút **Run anyway** (Vẫn chạy).

   Cảnh báo này xuất hiện vì app chưa mua chứng chỉ ký số, không phải vì app có virus.
3. Trình cài hiện bằng tiếng Việt nếu Windows dùng tiếng Việt, còn lại bằng tiếng Anh. Bấm **Tiếp theo** (Next) → **Cài đặt** (Install).
4. Bấm **Hoàn tất**. App tự mở.

App không cần quyền quản trị (Administrator). Nếu máy thiếu thành phần Microsoft Edge WebView2, trình cài sẽ tự cài thêm.

## Bước 3: Lần mở đầu tiên

App tải khoảng 450 MB dữ liệu phân tích. Mất vài phút tuỳ mạng, chỉ làm một lần. Xong là dùng được, kể cả khi không có mạng.

Nếu Windows hỏi về **tường lửa** ("Allow access"), bấm **Cancel** (Huỷ): app chỉ dùng kết nối bên trong máy.

## Đổi giao diện sang tiếng Việt

App mở bằng tiếng Anh. Vào **Settings** → mục **Language / Ngôn ngữ** → chọn **Tiếng Việt** → bấm lưu.

## Dùng app

1. Kéo một video vào ô **"Kéo video vào đây"** (tiếng Anh: *Drop a video here*), hoặc bấm **Chọn file** (*Choose file*).
2. Bấm **Phân tích** (*Analyze*) rồi chờ. Video 1 phút mất khoảng 3–4 phút.
3. Xem kết quả ở tab **Các cảnh** (*Shots*): mỗi cảnh có nhãn cách làm, độ tin cậy, và chỗ cần soát lại.

## Cập nhật app

Khi có bản mới, thanh bên trái hiện thông báo. Bấm vào đó rồi bấm **Cập nhật** (*Update*): app tự tải, kiểm tra chữ ký, đóng lại, cài và mở lại. Lịch sử và cài đặt vẫn giữ nguyên. Nếu đang mở Claude Desktop có kết nối với rea-desktop, app sẽ nhắc bạn thoát Claude trước khi cài.

Tắt kiểm tra hoặc bật tự động cập nhật ở **Cài đặt → Cập nhật** (*Settings → Updates*).

Lần sau mở app: bấm biểu tượng **rea-desktop** ngoài Desktop hoặc trong menu Start.

## Gỡ app

**Settings** (Cài đặt) → **Apps** (Ứng dụng) → tìm **rea-desktop** → **Uninstall** (Gỡ cài đặt).

Kết quả phân tích cũ vẫn được giữ lại trong thư mục `%LOCALAPPDATA%\rea-desktop`. Muốn xoá hẳn thì xoá thư mục đó.
