# Lõi rea-video trong vendor/

| | |
|---|---|
| Nguồn | https://github.com/JuneYaooo/rea-video |
| Giấy phép | Apache-2.0 (giữ nguyên `rea-video/LICENSE`, `rea-video/NOTICE`) |
| Commit đang dùng | `ac470773188574833b839be17abee6162201ddf9` (18/11/2026, "Update ChatCut entry") |
| Cách đưa vào | `git subtree add --prefix vendor/rea-video <commit> --squash` |
| Không sửa | Xem `.claude/rules/upstream-rea-video.md`; bản vá lúc chạy ghi ở `PATCHES.md` |

## Lịch sử cập nhật

| Ngày | Commit | Lý do | Ảnh hưởng tới app |
|---|---|---|---|
| 19/11/2026 | `ac47077` | Đưa vào lần đầu (Bước 5) | Cần Python 3.12; 3 lỗi đã biết, xem `PATCHES.md` |
| 09/12/2026 | `ac47077` (không đổi) | Xoá `docs/cases/` (video mẫu chưa rõ quyền), chủ dự án đồng ý | Không: app và test không dùng |

## Ghi chú

- Thư mục `rea-video/docs/` của repo gốc nằm trong subtree vì `git subtree` lấy nguyên repo. App không dùng các file này; chúng không được đóng vào bộ cài.
- **Đã xoá `rea-video/docs/cases/`** (09/12/2026, chủ dự án đồng ý): khoảng 76 MB video mẫu và ảnh cắt từ các video đó, chưa rõ quyền chia sẻ lại; app và test không dùng. Đây là ngoại lệ duy nhất của quy tắc "không xoá file của lõi" và không đụng tới code. Vì vậy vài link trong `rea-video/README.md` và `rea-video/docs/cases.md` không còn mở được. Khi `git subtree pull`, nếu repo gốc đổi các file này thì sẽ báo xung đột kiểu "deleted by us": giải quyết bằng `git rm -r vendor/rea-video/docs/cases` lần nữa.
