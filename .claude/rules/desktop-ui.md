---
paths:
  - "backend/rea_desktop/web/**"
  - "backend/rea_desktop/desktop.py"
---

# Giao diện desktop (pywebview + FastAPI + Jinja2 + htmx)

## Chung

- Giao diện là HTML do FastAPI trả về qua template Jinja2, tương tác bằng **htmx**, kiểu dáng bằng **CSS thuần** (một file, dùng biến CSS). Không thêm Node, React, Tailwind hay bước build.
- htmx và mọi file tĩnh đóng kèm trong `web/static/`, **không tải từ CDN** (app phải chạy offline).
- Mỗi trang một template trong `web/templates/`; phần dùng chung (khung trang, thanh tiến độ, thông báo lỗi) để trong `web/templates/partials/`.
- Route trả về HTML cho giao diện đặt trong `web/pages.py`; route trả JSON (nếu cần) trong `web/api.py`. Cả hai gọi `core/`, không chứa logic nghiệp vụ.
- Jinja2 bật tự động escape. **Không** dùng `|safe` với dữ liệu lấy từ video (OCR, lời thoại, tên file).

## Bố cục

- Thanh bên trái 4 mục (biểu tượng SVG inline + chữ), có nút thu nhỏ còn biểu tượng; trạng thái thu / mở lưu trong `settings.json` (`ui.sidebar_collapsed`). Khi thu nhỏ, mỗi biểu tượng có `title` / `aria-label` là tên mục.
- Bản phác thảo đã duyệt: `docs/mockup/index.html`. Giao diện thật bám theo bố cục, màu và trạng thái trong đó.

## Màn hình (chi tiết trong `docs/04-ux.md`)

1. Phân tích: kéo-thả hoặc chọn video, bật/tắt VLM.
2. Tiến độ: giai đoạn, phần trăm, nút huỷ.
3. Kết quả: báo cáo, danh sách cảnh, prompt từng cảnh có nút sao chép, file âm thanh và phụ đề, kế hoạch làm lại.
4. Lịch sử: các job cũ, dung lượng, xoá.
5. Cài đặt: VLM và API key, số job chạy cùng lúc, ngôn ngữ, cập nhật (kiểm tra / tự động / nhận bản thử), dữ liệu, giới thiệu và giấy phép.
6. Kết nối AI: đoạn cấu hình MCP cho Claude Desktop, Claude Code, Codex; nút sao chép.
7. Khởi tạo lần đầu: kiểm tra ffmpeg, tải model, thử lại khi lỗi.
8. Cập nhật: bản đang chạy, bản mới và ghi chú phát hành, tải / cài (F10, `docs/plan-auto-update.md`).

## Chữ hiển thị

- Mọi chuỗi để trong `web/i18n/en.json` và `web/i18n/vi.json` (mặc định tiếng Anh, chọn trong Cài đặt). Thêm câu mới thì thêm vào cả hai file; test `tests/web/test_english.py` bắt chỗ thiếu. Không viết chữ thẳng trong template hay trong thông báo lỗi ở `core/`: dùng `t("khoá")`.
- Thông báo lỗi nói cho người dùng biết **làm gì tiếp**, không chỉ báo "lỗi".
- Không hiển thị nguyên văn log tiếng Trung của lõi.

## Báo cáo của lõi

- `report.html` của lõi hiển thị trong một `<iframe sandbox>` không cho chạy script của app, hoặc mở bằng trình duyệt ngoài. Không chèn trực tiếp vào trang của app.

## pywebview

- Không bật `js_api` trừ khi thật sự cần (chọn file, mở thư mục); nếu bật, chỉ lộ đúng vài hàm đó.
- Cửa sổ nhỏ nhất 1024×700. Hỗ trợ giao diện sáng / tối theo hệ điều hành (`prefers-color-scheme`).
- Link ra ngoài mở bằng trình duyệt mặc định, không mở trong cửa sổ app.
