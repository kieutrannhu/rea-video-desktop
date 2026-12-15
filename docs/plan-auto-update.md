# Kế hoạch F10: cập nhật app

Trạng thái: **đã duyệt hướng đi (09/12/2026)**. U1 xong (PR #1). U2–U4 viết ngày 10/12/2026 (PR #3). Thử thật rc.1 → rc.2 trên **Mac: đạt** (15/12/2026); **Windows: chưa thử**. Quy trình phát hành: `docs/09-release.md`.

Khác với bản đầu của kế hoạch: bản thử (`-rc`) **không** bị bỏ qua hẳn, mà chỉ hiện cho người bật "Nhận cả bản thử" trong Cài đặt. Khoá ký: khoá bí mật trong GitHub Secret `UPDATE_SIGNING_KEY` và một bản sao trên máy chủ dự án (`~/.rea-desktop-release/`, ngoài repo); khoá công khai nằm trong `core/update.py`.

## Quyết định của chủ dự án (09/12/2026)

1. Bộ cài đặt ở **GitHub Releases của repo `rea-desktop`**; repo sẽ chuyển sang public.
2. Mặc định: app **báo có bản mới**, người dùng bấm **"Cập nhật"** một lần là xong.
3. Có tuỳ chọn **"Tự động cập nhật"** trong Cài đặt (tắt sẵn): bật lên thì app tự tải ngầm, và cài khi người dùng đóng app (hoặc lần mở sau), không cần bấm.

## Luồng

1. **Phát hành.** Chủ dự án gắn tag `vX.Y.Z`. CI build bộ cài Mac (`.dmg`, máy `macos-15`) và Windows (`.exe`), tạo bản phát hành **nháp** kèm `SHA256SUMS` và chữ ký số `SHA256SUMS.sig`. Chủ dự án bấm **Publish** thì bản đó mới tới người dùng. Tag có `-rc` là bản thử, app bỏ qua.
2. **Kiểm tra.** Khi mở app và mỗi 24 giờ, app hỏi `api.github.com/repos/<owner>/rea-video-desktop/releases/latest`. Không gửi dữ liệu người dùng. Có công tắc tắt kiểm tra trong Cài đặt. Lỗi mạng thì im lặng thử lại lần sau.
3. **Báo.** Thanh bên hiện "Có bản mới X.Y.Z". Màn hình Cập nhật hiện ghi chú phát hành (markdown, tắt HTML) và nút "Cập nhật".
4. **Tải và kiểm tra.** Tải bộ cài đúng hệ điều hành vào thư mục cache của app, có thanh tiến độ. Kiểm tra chữ ký Ed25519 của `SHA256SUMS` bằng khoá công khai nhúng trong app, rồi kiểm tra SHA-256 của bộ cài. Sai thì xoá file, báo lỗi, không cài.
5. **Cài.** Không cài khi đang có video phân tích (chờ xong).
   - Windows: app đóng, chạy bộ cài Inno Setup im lặng trên bản cũ (cùng `AppId`, không cần Admin), rồi mở lại app. Nếu tiến trình MCP (`rea-desktop-cli.exe` do Claude mở) đang giữ file, app nhắc thoát Claude trước.
   - Mac: app đóng, một script nhỏ thay `rea-desktop.app` bằng bản trong `.dmg` rồi mở lại. Không ghi được vào thư mục chứa app (tài khoản thường, chạy từ `.dmg`) thì mở `.dmg` để người dùng kéo thả.
6. **Sau cập nhật.** Dữ liệu và cài đặt giữ nguyên (đã có migration). Đường dẫn app không đổi nên kết nối MCP không phải làm lại. Bộ cài bản cũ giữ lại trong cache để quay lại khi cần.

## Chia phần (mỗi phần: code, test, báo cáo, chờ nghiệm thu)

| Phần | Việc | Ghi chú |
|---|---|---|
| U1 | CI build Mac + tạo bản phát hành nháp có `SHA256SUMS` và chữ ký | Repo public thì máy Mac của GitHub miễn phí. Khoá bí mật để ký lưu trong GitHub Secrets, khoá công khai nhúng vào app |
| U2 | Kiểm tra bản mới + báo trên thanh bên + màn Cập nhật + công tắc trong Cài đặt | Test bằng server giả, không gọi GitHub thật |
| U3 | Tải, kiểm tra chữ ký và SHA-256 | Dùng `cryptography` (đã có trong môi trường, ghi thành phụ thuộc trực tiếp) |
| U4 | Tự cài trên Windows và Mac + tuỳ chọn tự động cập nhật | Thử thật một vòng 0.1.x → 0.2.0 trên cả hai máy |

## Cần xong trước khi chuyển repo sang public

- Chọn giấy phép (đề xuất Apache-2.0) và đổi `license` trong `pyproject.toml`.
- Email tác giả của các commit (đang là email công ty): giữ hay viết lại lịch sử.
- Ghi chú nội bộ trong `docs/01-prd.md`, `docs/PROJECT_STATUS.md`: đã viết lại theo cách nói chung (09/12/2026); lịch sử git giữ nguyên.
- Video mẫu trong `vendor/rea-video/docs/cases/`: test đã chuyển sang video riêng và thư mục này đã được xoá (09/12/2026).
- README tiếng Anh, CONTRIBUTING, SECURITY.

## Rủi ro

- Lần cài đầu vẫn có cảnh báo vì bộ cài chưa ký số. Các bản cập nhật app tự tải về không bị cảnh báo lại.
- Ai chiếm được tài khoản GitHub cũng không phát tán được bản độc, nhờ chữ ký Ed25519 (khoá ký không nằm trên GitHub ở dạng đọc được). Mất khoá ký thì phải phát hành bản mới có khoá mới bằng tay.
- Cài đè trên Windows khi Claude đang dùng MCP: phải thử trên máy thật.
