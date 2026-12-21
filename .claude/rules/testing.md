# Test và kiểm tra

## Trước khi báo "xong"

Chạy hết, và báo kết quả thật (dán lỗi nếu có):

```bash
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest -q
```

Có sửa giao diện (`web/`) thì chạy thêm test Playwright (điều khiển Chrome qua mọi màn hình, sáng + tối, bắt lỗi console, chữ lạ, phần tử tràn khung):

```bash
uv run pytest -m e2e -q -p no:playwright
```

và chụp màn hình bằng Playwright để tự xem bằng mắt: test tự động không bắt được mọi lỗi hiển thị (ví dụ nút hiện chữ `<built-in method …>` chỉ lộ ra khi nhìn ảnh). Nói rõ đã xem những màn hình nào.

Có sửa phần chạy lõi, worker, MCP thì chạy thêm `uv run pytest -m slow -q` (lõi thật, ~6 phút).

Bước nào không chạy được (thiếu ffmpeg, chưa có máy Windows…) thì nói rõ đã bỏ qua bước nào và vì sao.

## Tổ chức test

```
tests/
  unit/          logic thuần, không gọi ffmpeg, không gọi lõi; chạy dưới vài giây
  adapters/      "hợp đồng" với rea-video: chạy lõi thật trên video mẫu, kiểm tra adapter đọc đúng
  web/           FastAPI qua TestClient (trang HTML và API)
  mcp/           gọi tool qua client MCP trong bộ nhớ
  e2e/           Playwright điều khiển Chrome qua mọi màn hình (`-m e2e`)
  fixtures/      video mẫu NGẮN (< 10 giây, < 2 MB), có ghi nguồn và giấy phép
```

- Test cần ffmpeg hoặc model đánh dấu `@pytest.mark.slow`; `pytest -q` mặc định bỏ qua, CI chạy cả.
- Không đưa video có bản quyền vào `tests/fixtures/`. Tự quay hoặc tự tạo bằng ffmpeg (`testsrc`, `sine`).
- Không gọi VLM hay mạng trong test; giả lập bằng server giả (ví dụ `tests/fake_vlm.py`, `FakeGitHub` trong `tests/unit/test_update.py`).
- Mỗi lỗi được sửa phải có một test tái hiện lỗi đó.
- Có ca test cho đường dẫn chứa dấu tiếng Việt và khoảng trắng.

## Độ chính xác của phân tích

- App không tự chấm lại độ chính xác của lõi. Khi cập nhật lõi, so sánh kết quả trên bộ video mẫu nội bộ (`scripts/compare_runs.py`) và ghi thay đổi vào `vendor/UPSTREAM.md`.
