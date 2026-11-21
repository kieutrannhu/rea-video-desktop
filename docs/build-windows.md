# Build và kiểm tra bản Windows (dành cho chủ dự án)

Làm trên máy Windows 10/11 64-bit, còn trống khoảng 10 GB, có mạng. Mất khoảng 30–40 phút, phần lớn là máy tự chạy.

## 1. Chép mã nguồn sang máy Windows

Trên Mac, Claude đã tạo file `packaging/dist/rea-desktop-src-<phiên bản>.zip`. Chép file này sang máy Windows (USB, Google Drive…), rồi:

1. Chuột phải file zip → **Extract All…** → chọn thư mục ngắn, ví dụ `C:\dev`. Bạn sẽ có `C:\dev\rea-desktop`.
2. Nên dùng đường dẫn ngắn như trên: Windows giới hạn độ dài đường dẫn, để sâu trong Downloads dễ gặp lỗi khi build.

## 2. Chạy script build

1. Bấm phím Windows, gõ `PowerShell`, mở **Windows PowerShell** (không cần quyền Administrator).
2. Dán từng lệnh rồi Enter:

```powershell
cd C:\dev\rea-desktop
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
```

Lệnh `-ExecutionPolicy Bypass` chỉ cho phép chạy **script này, một lần**, không đổi cài đặt bảo mật của máy.

Script sẽ tự:

- cài `uv` (công cụ quản lý Python, từ trang chính thức astral.sh) nếu máy chưa có, rồi tải Python 3.12 riêng cho dự án (không đụng Python khác trên máy);
- chạy toàn bộ test, gồm cả phân tích video thật (khoảng 10 phút);
- tải ffmpeg và kiểm tra mã SHA-256;
- đóng gói app;
- tự kiểm tra bản đóng gói: phân tích video có tên tiếng Việt, đếm cửa sổ đen hiện lên khi phân tích, thử kết nối MCP, mở cửa sổ app khoảng 10 giây rồi tự đóng.

Trong lúc chạy, **cửa sổ app sẽ tự bật lên rồi tắt**: đó là bước tự kiểm tra, đừng bấm vào. Nếu Windows hỏi "Allow access" (tường lửa), chọn **Cancel**: app chỉ dùng mạng nội bộ trong máy, không cần mở ra ngoài.

## 3. Gửi lại kết quả

Khi script chạy xong (dù thành công hay lỗi), gửi lại cho Claude file:

```
C:\dev\rea-desktop\packaging\dist\build-report.txt
```

Cuối file có phần `SUMMARY`, liệt kê từng bước `PASS` (đạt) hoặc `FAIL` (lỗi).

## 4. Thử bằng tay (sau khi báo cáo đạt)

Bản cài nằm ở `packaging\dist\rea-desktop-<phiên bản>-windows-x64.zip`. Giải nén ra chỗ khác (ví dụ `C:\Apps`), làm theo file `MO_LAN_DAU.txt` bên trong, rồi thử:

1. Mở app bằng cách bấm đúp `rea-desktop.exe`.
2. Phân tích một video khoảng 1 phút. Trong lúc chạy, **để ý xem có cửa sổ đen nào nháy lên không**.
3. Bắt đầu phân tích một video khác rồi bấm **Huỷ**. Mở Task Manager (Ctrl+Shift+Esc), kiểm tra không còn `ffmpeg.exe` chạy sau vài giây.
4. Vào **Kết nối AI** → thêm vào Claude Desktop → khởi động lại Claude Desktop → hỏi Claude "phân tích video <đường dẫn>".
5. Vào **Cài đặt** → nhập API key VLM → **Kiểm tra kết nối** (chỉ nếu bạn muốn thử VLM trên Windows).
