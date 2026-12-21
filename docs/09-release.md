# Phát hành: rea-desktop

Phiên bản: 1.0, 15/12/2026
Trạng thái: **CHỜ XÁC NHẬN**
Dựa trên: `docs/plan-auto-update.md`, `.github/workflows/release.yml`, hai lần phát hành thử 0.2.0rc1 / 0.2.0rc2 (10/12/2026)

**Nguyên tắc: không phát hành khi chưa được chủ dự án cho phép.** Claude chuẩn bị mọi thứ tới bước "bản nháp"; chủ dự án là người bấm công khai (Publish).

## 1. Tóm tắt

| | |
|---|---|
| Nơi đặt bộ cài | GitHub Releases của repo public `kieutrannhu/rea-video-desktop` |
| Bộ cài | Mac: `rea-desktop-<version>-mac-arm64.dmg` (Apple silicon, macOS 12+). Windows: `rea-desktop-setup-<version>-windows-x64.exe` (Inno Setup, không cần quyền Admin) |
| Ai build | GitHub Actions: máy `macos-15` và `windows-latest`, chạy song song |
| Ký số hệ điều hành | **Không.** Chủ dự án quyết định không mua chứng chỉ Apple Developer ID / Authenticode (15/12/2026). Lần cài đầu, người dùng phải tự cho phép (mục 5) |
| Bảo vệ bản cập nhật | `SHA256SUMS` ký Ed25519 (`SHA256SUMS.sig`); app kiểm tra trước khi cài |
| Tự cập nhật | Có (F10): app báo bản mới, bấm Update là tải, kiểm tra, cài, mở lại |

## 2. Đánh số phiên bản

- Trong code: PEP 440, ghi ở **hai chỗ phải khớp nhau**: `pyproject.toml` (`version`) và `backend/rea_desktop/__init__.py` (`__version__`). Ví dụ `0.2.0`, `0.2.0rc3`.
- Tag git: `v0.2.0` cho bản chính thức, `v0.2.0-rc.3` cho bản thử. CI tự đổi tag về dạng PEP 440 và **dừng** nếu không khớp với phiên bản trong code.
- Bản thử (tag có `-`) được tạo dạng **pre-release**. App chỉ báo bản thử cho người bật "Also offer test versions".
- App không bao giờ tự hạ phiên bản: chỉ nhận bản **cao hơn** bản đang chạy.

## 3. Quy trình phát hành

1. **Chuẩn bị** (nhánh `chore/release-<version>`, PR riêng):
   - Đổi phiên bản ở hai chỗ (mục 2).
   - Viết lại `packaging/RELEASE_NOTES.md` nếu cần (phần đầu ghi chú phát hành, song ngữ Anh / Việt). GitHub tự nối thêm danh sách PR.
   - Nếu có thêm thư viện: chạy lại `scripts/gen_third_party_notices.py`.
2. **Kiểm tra trước khi gộp:**
   - CI xanh trên cả hai hệ điều hành.
   - Chạy `uv run pytest -m e2e` và `-m slow` trên Mac (xem `.claude/rules/testing.md`).
   - Nếu đổi thư viện hoặc lõi: đo lại kết nối mạng (`docs/08-test-report.md`, mục 4).
3. **Chủ dự án gộp PR** vào `main`.
4. **Gắn tag** trên `main`, ví dụ `git tag -a v0.2.0-rc.3 -m "..."` rồi `git push origin v0.2.0-rc.3`. Claude làm bước này khi chủ dự án yêu cầu.
5. **CI `release`** (khoảng 25 phút):
   - Build và tự kiểm bộ cài trên cả hai máy.
   - Tính `SHA256SUMS`, ký bằng secret `UPDATE_SIGNING_KEY`, rồi kiểm lại chữ ký bằng khoá công khai của app.
   - Tạo bản phát hành **nháp** có 4 file: `.dmg`, `.exe`, `SHA256SUMS`, `SHA256SUMS.sig`.
6. **Kiểm tra bản nháp:**
   - Đủ 4 file.
   - Cài thử trên máy sạch (mục 4).
   - Với bản chính thức: thử cập nhật từ bản trước đó.
7. **Chủ dự án bấm Publish** trên trang GitHub, hoặc cho phép Claude chạy `gh release edit <tag> --draft=false`. Từ lúc này, app của người dùng sẽ thấy bản mới (bản đang chạy kiểm tra khi mở và mỗi 24 giờ).

### 3.1. Khi CI không tạo được bản nháp

Đã xảy ra ở 0.2.0rc1 / rc2: build xong nhưng bước tạo bản nháp không tìm thấy file `.dmg`. Lỗi này đã sửa ở PR #6. Nếu gặp lỗi tương tự mà các bộ cài đã build xong:

1. Tải các bộ cài từ lượt chạy CI về máy (`gh run download <run-id> -n rea-desktop-mac` và `-n rea-desktop-windows`).
2. So mã băm của bộ cài với log CI nếu có.
3. Tạo `SHA256SUMS`, rồi ký bằng khoá trên máy chủ dự án:
   `openssl pkeyutl -sign -rawin -inkey ~/.rea-desktop-release/update-signing-key.pem -in SHA256SUMS -out SHA256SUMS.sig` (cần OpenSSL 3; bản `openssl` có sẵn của macOS không dùng được).
4. Kiểm tra bằng chính code của app (`core/update.py`: `verify_sums`, `sha256_file`).
5. Tạo bản nháp bằng `gh release create <tag> ... --draft [--prerelease] --verify-tag`.

## 4. Cài thử trên máy sạch

"Máy sạch" là máy (hoặc tài khoản người dùng mới) chưa từng cài app, chưa có Python, chưa có model.

| Bước | Mac | Windows |
|---|---|---|
| Tải bộ cài từ trang Releases | Có cảnh báo tải về | SmartScreen / trình duyệt cảnh báo |
| Cài | Kéo app vào Applications | Chạy Setup, không cần Admin |
| Mở lần đầu | Bị chặn → Open Anyway (mục 5) | More info → Run anyway |
| Khởi tạo lần đầu | Kiểm tra ffmpeg, tải model khoảng 400 MB | Như Mac; Windows thiếu WebView2 thì app báo và đưa link |
| Phân tích video có tên tiếng Việt | Ra báo cáo, có âm thanh và SRT | Như Mac |
| Kết nối Claude qua MCP | Nút "Kết nối" ở màn Kết nối AI | Như Mac |
| Gỡ cài đặt | Xoá app; dữ liệu ở `~/Library/Application Support/rea-desktop` giữ lại | Gỡ qua Settings → Apps; dữ liệu giữ lại |

Đã làm: Mac (chủ dự án, 0.2.0rc1, 15/12/2026). Windows: chỉ có bước tự kiểm trong CI; **chưa cài trên máy thật**.

## 5. Bản cài không ký số: người dùng phải làm gì

Hướng dẫn này nằm trong ghi chú phát hành và `packaging/FIRST_RUN.txt`:

- **macOS 15:** mở app một lần, bấm *Done*. Vào *System Settings → Privacy & Security*, kéo xuống, bấm **Open Anyway**, nhập mật khẩu máy.
- **Windows:** ở màn "Windows protected your PC", bấm **More info → Run anyway**.
- **Chỉ cần làm một lần.** Các bản cập nhật cài qua app không bị hỏi lại (đã thử trên Mac).
- Người dùng nên tải bộ cài **chỉ từ trang Releases của dự án**: không có chữ ký số thì hệ điều hành không phân biệt được bộ cài thật với bộ cài giả mạo.

Nếu sau này đổi ý mua chứng chỉ:
- Mac: Apple Developer Program, khoảng 99 USD/năm.
- Windows: Microsoft Trusted Signing (khoảng 10 USD/tháng) hoặc chứng chỉ OV.
- Phải thêm bước ký vào `scripts/build_mac.sh`, `scripts/build_windows.ps1` và lưu chứng chỉ vào GitHub Secrets.

## 6. Quay lại bản cũ (rollback)

- **Mọi bản đã phát hành đều được giữ** trên trang Releases. Người dùng có thể tải và cài tay bản cũ hơn; dữ liệu và cài đặt vẫn giữ.
  - Ngoại lệ: database đã được bản mới nâng cấp thì bản cũ hơn sẽ **từ chối mở** (để không làm hỏng dữ liệu), và báo cho người dùng.
- App giữ bộ cài của **một** bản trước trong thư mục cache (`<cache>/updates/`).
- **Lỡ phát hành bản lỗi:**
  1. Chuyển bản đó về nháp ngay (`gh release edit <tag> --draft=true`), để app của người khác không thấy nó nữa.
  2. Sửa lỗi, rồi phát hành **bản cao hơn** (ví dụ `0.2.1`). App chỉ cập nhật lên, nên người đã cài bản lỗi sẽ nhận bản sửa.
  3. **Không** xoá tag hay dùng lại số phiên bản cũ.

## 7. Khoá ký bản cập nhật

| | |
|---|---|
| Thuật toán | Ed25519 |
| Khoá công khai | Nhúng trong `core/update.py` (`PUBLIC_KEY_HEX`) |
| Khoá bí mật | GitHub Secret `UPDATE_SIGNING_KEY`; bản sao `~/.rea-desktop-release/update-signing-key.pem` trên máy của chủ dự án (quyền 600, ngoài repo) |
| Sao lưu | Chủ dự án tự giữ thêm một bản ở nơi an toàn (USB mã hoá hoặc trình quản lý mật khẩu). **Không** gửi qua chat hay email |

Mất hoặc lộ khoá: tạo cặp khoá mới, phát hành bản có khoá công khai mới, rồi báo người dùng **tải và cài tay** bản đó một lần, vì app cũ không tin chữ ký mới. Chi tiết rủi ro: `docs/07-security.md`, mục 5.

## 8. Lịch sử phát hành

| Phiên bản | Ngày | Loại | Ghi chú |
|---|---|---|---|
| 0.1.x | 21/11/2026 | Bản thử | Bộ cài đầu tiên (MVP-B), chia sẻ tay qua Google Drive, trước khi có GitHub Releases |
| 0.2.0rc1 | 10/12/2026 | Bản thử | Có cập nhật trong app. Bản nháp tạo tay (mục 3.1) |
| 0.2.0rc2 | 10/12/2026 | Bản thử | Sửa huỷ job. Dùng để thử cập nhật rc.1 → rc.2: đạt trên Mac |
| 0.2.0rc3 | 15/12/2026 | Bản thử | Tắt telemetry của onnxruntime, kiểm tra lại cập nhật khi lưu cài đặt, tháo ổ đĩa ảo trên Mac. CI tự tạo bản nháp (sau PR #6). Chủ dự án thử trên Windows và báo đạt |
| 0.2.0 | 21/12/2026 | **Chính thức** | Giống 0.2.0rc3 về chức năng; bản đầu tiên mọi người dùng đều được báo cập nhật (không cần bật bản thử) |

## 9. Checklist trước khi phát hành bản chính thức đầu tiên (0.2.0)

- [x] Thử trên máy Windows thật (chủ dự án báo đạt, 21/12/2026).
- [ ] Đo kết nối mạng trên Windows.
- [ ] Chủ dự án xác nhận `docs/07-security.md` và `docs/08-test-report.md`.
- [ ] Chủ dự án đã sao lưu khoá ký.
- [ ] Ghi chú phát hành viết cho người dùng cuối, không phải cho người phát triển.
- [x] Chủ dự án cho phép phát hành (21/12/2026).
