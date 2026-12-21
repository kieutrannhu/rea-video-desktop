# Báo cáo kiểm thử toàn hệ thống: rea-desktop

Phiên bản: 1.0, 15/12/2026
Trạng thái: **CHỜ XÁC NHẬN** (phần Mac đạt; phần Windows chờ thử trên máy thật)
Bản được kiểm thử: `main` + nhánh `docs/release-and-maintenance` (0.2.0rc2 + bản sửa telemetry), bản cài 0.2.0rc1 / 0.2.0rc2 trên GitHub Releases

Máy Mac dùng để thử: MacBook Pro M1 Pro, 16 GB RAM, macOS 15.7. Máy Windows: chỉ có máy ảo của GitHub (`windows-latest`); **chưa thử trên máy Windows thật**.

## 1. Tóm tắt

| Phần | macOS | Windows |
|---|---|---|
| Test tự động nhanh (logic, web, MCP) | Đạt | Đạt (CI) |
| Test giao diện Playwright (sáng + tối) | Đạt | Chưa chạy |
| Test lõi thật (phân tích, huỷ, MCP qua stdio) | Đạt | Đạt trong bước tự kiểm của bản cài (CI) |
| Bản cài: cài, mở, phân tích video mẫu | Đạt (chủ dự án) | Bước tự kiểm trên CI đạt; **chưa thử trên máy thật** |
| Cập nhật trong app | **Đạt, thử thật** (rc.1 → rc.2) | Chủ dự án báo **đạt** (21/12/2026, bản rc.3) |
| Không kết nối mạng ngoài ý muốn | Đạt **sau khi sửa** (mục 4) | Chưa đo |
| Mở lại / nâng cấp không mất dữ liệu | Đạt | Chưa thử trên máy thật |

## 2. Test tự động

Chạy ngày 15/12/2026 trên Mac:

| Lệnh | Kết quả |
|---|---|
| `uv run ruff check .` và `uv run ruff format --check .` | Sạch |
| `uv run pyright` | 0 lỗi |
| `uv run pytest -q` | **233 đạt** (28 test chậm / giao diện bỏ qua theo mặc định) |
| `uv run pytest -m e2e -q -p no:playwright` | 24 đạt (12 test × sáng / tối) |
| `uv run pytest -m slow -q` (lõi thật) | 4 đạt, 5 phút 53 giây (chạy 10/12/2026, sau bản sửa huỷ job) |

Phân bố test nhanh: `tests/unit` 133, `tests/web` 71, `tests/mcp` 11. Những phần được test gồm: hàng đợi job và giới hạn số job, huỷ job dọn sạch tiến trình con, đọc kết quả của lõi, cài đặt và migrate, token và chặn trang lạ, cập nhật (chữ ký, checksum, chọn bản), và đủ câu ở cả hai ngôn ngữ.

**CI trên GitHub** (`.github/workflows/ci.yml`) chạy ruff, pyright và pytest trên **cả `macos-15` và `windows-latest`** cho mỗi PR. Lần gần nhất trên `main` (commit `e056796`, 10/12/2026): đạt.

## 3. Thử bằng tay trên Mac

| Việc | Kết quả | Người thử |
|---|---|---|
| Kéo-thả video, xem tiến độ, huỷ dưới 10 giây | Đạt | Chủ dự án (MVP-A) |
| Báo cáo, prompt từng cảnh qua Claude, sao chép | Đạt | Chủ dự án |
| MCP từ Claude Desktop chạy trọn luồng | Đạt | Chủ dự án |
| Tên file có dấu tiếng Việt và khoảng trắng | Đạt | Test tự động + video của chủ dự án |
| Cài từ `.dmg` 0.2.0rc1 | Đạt (lần đầu phải bấm **Open Anyway** vì chưa ký số) | Chủ dự án, 15/12/2026 |
| Cập nhật trong app rc.1 → rc.2 | **Đạt.** Log app: tìm thấy bản mới 14:32:27, bắt đầu cài 14:34:00; app tự mở lại 14:34:07, đúng bản 0.2.0rc2 (đã so mã băm file chạy) | Chủ dự án + Claude, 15/12/2026 |
| Sau cập nhật: cài đặt còn nguyên | Đạt (`settings.json` giữ cả 3 lựa chọn cập nhật) | Claude |

Lỗi tìm ra khi thử cập nhật thật (đã sửa ở PR #7, chưa gộp lúc viết báo cáo):

1. Bật "Also offer test versions" xong, app chưa hỏi lại GitHub ngay: phải bấm "Check now". Nay lưu cài đặt là app kiểm tra lại.
2. Ổ đĩa ảo của bộ cài có lúc không được tháo sau khi thay app. Nay app thử tháo nhiều lần, rồi tháo cưỡng bức, và `update.log` ghi từng bước kèm giờ.

## 4. Đo kết nối mạng (tiêu chí nghiệm thu số 8)

**Cách đo:**
- Phân tích video mẫu `tests/fixtures/sample-ai-fashion.mp4` bằng `rea-desktop analyze --force`, dùng thư mục dữ liệu riêng để không đụng lịch sử thật.
- Trong lúc chạy, cứ 0,2–1 giây chụp danh sách kết nối mạng của **cả cây tiến trình** (app và các tiến trình con) bằng `lsof -i`.
- Song song, gắn một "audit hook" của Python để ghi mọi lệnh mở kết nối từ code Python.

**Kết quả:**

| Lần đo | Kết nối ra ngoài | Ghi chú |
|---|---|---|
| Trước khi sửa (4 lần) | **1 kết nối HTTPS** tới địa chỉ Azure (`74.151.238.x`, `4.150.223.x`, `20.184.175.16`) mỗi lần phân tích | Do onnxruntime gửi telemetry (`mobile.events.data.microsoft.com`). Audit hook của Python không thấy gì, vì kết nối mở từ code C++ của thư viện. Tái hiện riêng: chỉ cần tạo một phiên onnxruntime chạy CPU rồi chờ vài giây |
| Sau khi đặt `ORT_DISABLE_TELEMETRY=1` (2 lần, lần sau lấy mẫu 0,2 giây) | **0** | Phân tích vẫn xong bình thường (khoảng 44 giây) |

**Kết luận:**
- Trên Mac, khi chưa bật VLM, việc phân tích **không còn kết nối ra ngoài**.
- Kết nối mạng còn lại của app là: kiểm tra cập nhật (cửa sổ app, tắt được), tải model lần đầu, và VLM khi người dùng bật.

**Giới hạn của phép đo:**
- Một kết nối ngắn hơn 0,2 giây giữa hai lần chụp có thể lọt.
- Kết nối do tiến trình hệ thống thực hiện thay app (ví dụ macOS kiểm tra chứng chỉ) không nằm trong cây tiến trình của app.
- Chưa đo trên Windows.

## 5. Hiệu năng (Mac M1 Pro, đã có model)

| Video | Thời gian phân tích |
|---|---|
| 16,9 giây, 9 cảnh (video mẫu, 540×960) | 43–45 giây (5 lần, 15/12/2026, qua CLI) |
| 19 giây, 10 cảnh | 87 giây (qua hệ thống job, 20/11/2026) |
| 72 giây, 69 cảnh | 3 phút 42 giây (qua hệ thống job, 20/11/2026) |

Mục tiêu PRD (mục 7): video 1 phút xong trong khoảng 5 phút trên Mac M1. **Đạt** (video 72 giây: 3 phút 42 giây). Chưa đo trên Mac M1 cơ bản (8 GB) và trên Windows.

## 6. Mở lại và nâng cấp không mất dữ liệu

| Việc | Bằng chứng |
|---|---|
| Mở lại app vẫn thấy lịch sử | Chủ dự án thử (MVP-A, tiêu chí 7) |
| Database tạo mới, mở lại, từ chối database của bản mới hơn | `tests/unit/test_db_settings.py` |
| Cài đặt thiếu trường, có trường lạ, file hỏng | `tests/unit/test_db_settings.py` (điền mặc định, bỏ qua trường lạ, để riêng file hỏng) |
| Nâng cấp rc.1 → rc.2 giữ dữ liệu và cài đặt | Thử thật trên Mac 15/12/2026 |

## 7. Còn lại trước khi coi Bước 8 là xong

1. **Windows, máy thật** (chủ dự án làm):
   - Cài bản `rc` qua SmartScreen.
   - Phân tích một video có tên tiếng Việt.
   - Kết nối Claude qua MCP.
   - Cập nhật trong app từ bản cũ lên bản mới hơn: app phải tự đóng, cài và mở lại.
2. Đo kết nối mạng trên Windows (Claude chuẩn bị lệnh, chủ dự án chạy).
3. Mở file phụ đề `.srt` trong CapCut hoặc Premiere (tiêu chí 4).
4. Nhánh VLM (tiêu chí 3): cần API key, có tính phí, chủ dự án quyết định có thử hay không.
5. Đo hiệu năng trên Windows và trên Mac M1 8 GB, nếu có máy.
