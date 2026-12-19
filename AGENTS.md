---
description: Quy tắc bắt buộc cho dự án PM_mophongLayoutAMS (nguồn chuẩn khách hàng, trung thực cơ khí 3D/DES, UI sạch thuật ngữ và đồng bộ phát hành)
---

# Quy tắc dự án `PM_mophongLayoutAMS`

## 1. Nguồn chuẩn duy nhất & Thuật ngữ hướng khách hàng
- Mọi tính toán BOM, khoảng cách, DES, báo cáo và slide **chỉ dùng duy nhất** file nguồn `tai-lieu-mo-phong/00-du-lieu-khach-hang/Dữ liệu mô phỏng 4 line 1 (2).xlsx` (không sửa file gốc).
- Trên mọi thành phẩm hướng người dùng (`replay_des_4lines.html`, `ban-do-lien-ket-v2.html`, slide VI/JP), dùng thuật ngữ thân thiện khớp file khách hàng và hiện trường xưởng (`Phương án A/B/C`, `ngưỡng gọi hàng`, `mã linh kiện`, `đường 1 làn`, `ca thao tác`, `vị trí giá STD`, `điểm sạc`, `vị trí phân loại vỏ`). **Không** dùng từ **`trạm`** (như `trạm K`, `trạm nóng`, `trạm sạc`, `trạm phân loại`, `liên trạm`) và **không** để lọt thuật ngữ kỹ thuật nội bộ không có trong Excel khách hàng (`ROP`, `SKU`, `ControlPoint`, `PTHTCT`, `KDC`, `WG-5 Slide 6`, hoặc gọi `Gói` thay vì `Phương án`).
- Tách bạch rõ phương án đề xuất chính thức với các kịch bản đối chiếu/kiểm chuẩn cũ.

## 2. Trung thực cơ khí 3D/2D & Tách đúng 3 cụm Cellcon / `HAN_C棚`
- Không gộp các cụm thiết bị vật lý tách biệt thành 1 khối 3D đại diện. Giữ tách biệt 3 hệ chuẩn theo bản vẽ gốc (`Total layout.2`, `Thông số giá Hancon rỗng.xlsx`, `CELL-CON 2026.08.pptx`, `11.18.pptx`):
  1. **4 giá `CELL-CON RACK` song song** (`2,90 × 0,52 × 2,60 m`, 12 tầng × 2 hàng = 96 mã / 1.152 hộp) + **robot xám `CELL-入庫`** chạy trên ray tuyến tính dọc nhận `HAN-C` trực tiếp từ băng tải dọc kho AMS (không dùng `CTU` cắt ngang khu này).
  2. **1 giá `HAN_C棚` dài `7,0 m` chuẩn `PA 2`** (1 hàng × 8 tầng trượt trọng lực 1 chiều Tây → Đông = 96 vỏ `空HAN-C` xếp ngang `639 × 434 × 183 mm`, bộ chuyển hướng tím đầu Tây, 2 thang nâng PLC đầu Đông giao ngang `600–1.000 mm`, 16 cảm biến; không vẽ làn vàng ngược hay gắn robot cam).
  3. **Vị trí phân loại vỏ `空CELL-C分類位置` + `Baffa`** (robot cam + máng 2 làn `P/S` + `Baffa`) đặt đối diện thang máy `EV3` bên Đông hành lang vàng `EV`.
- Giữ đúng kích thước & thao tác cơ khí thật: `Cellcon` chung 1 cỡ phủ bì `190 × 189 × 140 mm` cho cả nhựa (`P`) và kim loại (`S`, phân biệt bằng QR); `HAN-CON` cao `183 mm` chứa vừa lưới `2 × 3 = 6` hộp; `CTU` đổi thùng **đồng thời** 2 cánh tay trên/dưới (`13 s`); `AGV` cắt cứng cửa sổ gom `300 s`; `AMM` nhận vỏ rỗng tại `HANC_LOAD` rồi sang `CELLCON_PICK` mặt Đông 4 giá `CELL-CON` (giữ nguyên tổng `127 s/cellcon`).

## 3. Bất biến mạng DES, ngân sách dung lượng & UX trực quan
- **Chống deadlock tự vòng lặp:** Khi thêm cell vào `ControlPointNetwork`, không để `_add()` trùng tên với `_add_seq(prefix)` (tránh trả về lại `cid` cũ tạo vòng lặp 2 ô). Mọi chuỗi tuyến (`chains`) phải giữ `len(chain) == len(set(chain))` và khoảng hở tối thiểu `>= 1,75 m` (chung) / `>= 1,55 m` (ACR).
- **Chống `MemoryError` trên Windows 16 GB:** Chỉ chạy các kịch bản tóm tắt nhẹ qua `ProcessPoolExecutor`; các kịch bản ghi trace 5 ngày (`record_trace_shift1=True`) chạy trực tiếp trong tiến trình chính để tránh pickle dữ liệu lớn qua IPC Windows.
- **Ngân sách & UX file offline:** `bao-cao/replay_des_4lines.html` phải luôn **`< 16.000.000 B`** (gộp mesh tĩnh cùng vật liệu trong GLB để tối ưu byte), đảm bảo **0 đè nhãn 3D** qua tất cả góc camera, và giữ tương tác hover/chạm từng cung tròn donut bằng SVG `<path>` chính xác (không dùng `<circle stroke-dasharray>`).

## 4. Quy tắc kiểm chứng trực quan & Đồng bộ trước khi phát hành
- Mọi thay đổi hình khối 3D, sơ đồ 2D hoặc SVG báo cáo đều phải chụp ảnh thực tế qua Playwright và mở xem trực tiếp để xác nhận không đè chữ/đè khối (không chỉ tin vào test DOM).
- Trước khi `git commit` / `git push`, luôn rà soát và cập nhật đồng bộ `README.md` theo đúng số liệu mới nhất từ `mo-phong-des/des_summary.txt`, số lượng GLB/ControlPoint/test và link thư mục `bao-cao/` trên Google Drive. Không đẩy bản đóng gói lên GitHub Releases.
