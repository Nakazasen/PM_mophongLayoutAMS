---
name: ams-build-verify-publish
description: >-
  Runbook xây dựng, kiểm chứng 40 test, chụp ảnh QA trực quan bằng Playwright (Windows)
  và đồng bộ phát hành GitHub + Google Drive cho dự án PM_mophongLayoutAMS. Kích hoạt
  khi cần dựng lại GLB, chạy lại DES, đóng gói replay_des_4lines.html / ban-do-lien-ket-v2.html /
  slide PPTX hoặc commit, push và tải thành phẩm lên Google Drive.
---

# Quy trình Build, Kiểm chứng & Phát hành (`PM_mophongLayoutAMS`)

## 1. Quy ước môi trường Windows PowerShell 5.1
- Luôn chạy Python bằng `py -X utf8` (tránh lỗi mã hóa tiếng Việt/Nhật).
- PowerShell 5.1 không hỗ trợ `&&` / `||`: nối lệnh bằng `; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE };`.
- Không chạy `multiprocessing` từ `<stdin>` (`py -c ...`): luôn ghi script phụ vào file `.py` tạm trong thư mục scratch của hội thoại.

## 2. Trình tự Build chuẩn (theo đúng phụ thuộc)
1. **Dựng & kiểm chuẩn 20 file `.glb` + 4 `.svg`:**
   ```powershell
   py -X utf8 assets-3d/generate_assets.py
   ```
   Kiểm tra mọi GLB có `min_y=0.0` và tổng dung lượng không làm `replay_des_4lines.html` vượt `16.000.000 B`.
2. **Chạy toàn bộ mô phỏng DES (5 ngày × 5 seed):**
   ```powershell
   py -X utf8 mo-phong-des/des_engine.py
   ```
   *(Lưu ý: giữ các kịch bản `record_trace_shift1=True` chạy trong tiến trình chính để tránh `MemoryError` IPC trên Windows 16 GB RAM.)*
3. **Đóng gói đầy đủ 4 thành phẩm trong `bao-cao/`:**
   ```powershell
   py -X utf8 mo-phong-des/build_replay.py
   py -X utf8 phan-tich/build_html_v2.py
   py -X utf8 phan-tich/build_slides.py
   ```

## 3. Kiểm thử tự động (Lint + 40 Unit/E2E Tests)
```powershell
py -X utf8 -m ruff check --select F,E9 project_paths.py domain_rules.py assets-3d\generate_assets.py phan-tich\*.py mo-phong-des\*.py mo-phong-des\des\*.py
py -X utf8 -m unittest discover -s phan-tich -p "test_*.py" -v
py -X utf8 -m unittest discover -s mo-phong-des -p "test_*.py" -v
```
Yêu cầu: `ruff` pass sạch, `phan-tich` **14/14 OK**, `mo-phong-des` **26/26 OK**.

## 4. Chụp ảnh kiểm chứng trực quan bằng Playwright (bắt buộc khi sửa 3D/2D/SVG)
- **Tự tìm Chromium cục bộ** (tránh lỗi thiếu `chrome-headless-shell` trên Windows):
  tìm `sorted((Path(os.environ["LOCALAPPDATA"]) / "ms-playwright").glob("chromium-*/chrome-win*/chrome.exe"), reverse=True)[0]`.
- **Khởi chạy WebGL ổn định không cần GPU:** `args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]`.
- **Điều khiển replay trong Playwright:** đợi `#donut-grid svg`, tạm dừng bằng `playing = false`, đặt thời gian qua `#time-scrubber` bằng **số nguyên** (`step="1"`) kèm `dispatch_event("input")`, bấm `button[data-cam="hanc"]` / `#tab-2d` và mở ảnh chụp để soi trực tiếp (phát hiện đè chữ/đè khối mà test DOM bỏ sót).

## 5. Đồng bộ `README.md`, Push Git & Upload Google Drive
1. Đối chiếu `mo-phong-des/des_summary.txt` để cập nhật `README.md` (số lượng GLB, ControlPoint, test, bảng Phương án A/B/C, top kẹt đường, Q5, link Drive).
2. Commit & push mã nguồn lên `origin/main` (chỉ commit/tag, không tạo GitHub Release).
3. Đồng bộ 4 file trong `bao-cao/` lên Google Drive thư mục `bao-cao` (`ID: 1XVbC0kmEEA7rk8_Fw_ZY17iSblFGLIpZ`, bên trong thư mục dự án `1_vLT_N-QY_rYSoR1lzLm-dhhGhZuIXhn`):
   - Dùng `gdrive mutate update <FILE_ID> <local_path>` nếu file đã tồn tại (giữ nguyên link chia sẻ), hoặc `gdrive mutate upload <local_path> --parent 1XVbC0kmEEA7rk8_Fw_ZY17iSblFGLIpZ` nếu là file mới.
   - Nếu gặp `403 RATE_LIMIT_EXCEEDED` (quota phút của OAuth client), dùng công cụ `schedule` hẹn giờ qua mốc giây `:02` của phút UTC kế tiếp rồi thử lại — không dùng `sleep` trong shell.
   - Cuối cùng chạy `gdrive readonly ls 1XVbC0kmEEA7rk8_Fw_ZY17iSblFGLIpZ --json` xác nhận khớp đúng dung lượng byte.
