# Hướng Dẫn Đọc Hiểu Toàn Bộ Tài Liệu Mô Phỏng 4 Line AMS

Thư mục `tai-lieu-mo-phong/` tập hợp đầy đủ **2 file dữ liệu đầu vào của khách hàng** cùng **26 tài liệu kỹ thuật gốc từ phòng PTHTCT** mà toàn bộ bài kiểm toán BOM, bộ mô hình 3D tỷ lệ 1:1 và mô phỏng DES (`mo-phong-des/des_engine.py`) đã căn cứ để xây dựng.

> **Lưu ý về bảo mật & tải về đọc tại nhà:**
> - Toàn bộ file trong thư mục này là **tài liệu gốc chỉ đọc** (copy nguyên trạng từ nguồn dự án và NAS PTHTCT, không chỉnh sửa nội dung gốc để bạn mở trực tiếp kiểm chứng).
> - Vì repository GitHub đang để chế độ **Public** để tiện truy cập, 4 thư mục tài liệu nội bộ công ty (`01-co-che-PULL-va-APS/`, `02-thiet-bi-AGV-CTU-AMM/`, `03-bam-gio-va-map-CTU/`, `04-ban-ve-ban-ke-va-kho-AMS/`) được giữ **cục bộ trên máy công ty** (chặn trong `.gitignore`) và đã được sao lưu trọn gói lên **Google Drive riêng tư** của dự án:
>   - **Gói tải về đầy đủ 29 file (`44,30 MB`):** [`tai-lieu-mo-phong-full_2026-12-12.zip`](https://drive.google.com/file/d/1vhdP81D2Fh3MEUMqwkF3M3Zdw3uNNGAo/view)
>   - **Thư mục Drive dự án:** https://drive.google.com/drive/folders/1_vLT_N-QY_rYSoR1lzLm-dhhGhZuIXhn
> - **Cách lấy về máy ở nhà sau khi `git clone` / `git pull`:**
>   1. Tải file `tai-lieu-mo-phong-full_2026-12-12.zip` từ link Google Drive trên.
>   2. Giải nén thẳng vào thư mục gốc `PM_mophongLayoutAMS\` (ví dụ PowerShell: `Expand-Archive -Path .\tai-lieu-mo-phong-full_2026-12-12.zip -DestinationPath . -Force`) — toàn bộ 4 thư mục con `01-`..`04-` sẽ nằm đúng vị trí ngay bên cạnh file này.

---

## Lộ trình đọc hiểu nhanh theo 4 bước (khuyên dùng khi tự nghiên cứu)

### Bước 1 — Nắm đề bài, mặt bằng 4 line & dữ liệu BOM (`00-du-lieu-khach-hang/`)
1. **`Dữ liệu mô phỏng 4 line 1 (2).xlsx`** *(SHA-256: `17818b9016ade741` — nguồn chuẩn duy nhất, 8 sheet)*:
   - Sheet `Total纏め`: quy mô 4 line độc lập (`FUSER`, `CONVEYING ASSY`, `DLP`, `IMAGE`), mỗi line 20 người, `Takt = 115 s`, `238 máy/ngày`, tốc độ đồng nhất **`30 m/phút`** cho cả `CTU`, `AGV` và `AMM`.
   - Sheet `Data`: đủ 488 mã linh kiện (`189 CTU + 75 AMM + 224 AGV`), quãng đường riêng cho từng loại xe, thời gian sạc **`20 s`**, thao tác `AMM` **`127 s/cellcon`**; cột `M = 500` thùng (ngưỡng cơ sở 1 mã), cột `AB = 537` thùng (`1 line FUSER` đạt `238 máy/ca`), cột `AC = 843` thùng (`4 line PA B` đạt `238 máy/ca`).
   - Sheet `Tổng hợp`, `điều kiện` & `điều kiện ngưỡng và gom`: quy tắc ngưỡng 1 mã (`AGV 100 s`, `AMM 127 s`, `+2×Takt`), `AMM ≤ 6` cùng hành lang (cộng dồn phần phát sớm), `AGV ≤ 3` cùng hành lang trong cửa sổ `2×Takt = 230 s`, sức chứa ca thao tác `TB 2/9 · Tối đa 3/10`, bảng mở rộng ALL 80 công đoạn `G26:V113` (và đã sửa mốc giờ `10:45` / `11:20`).
   - Sheet `Detail layout` & `Total layout.2`: sơ đồ 3 tầng cấp/thu vỏ tại bàn thao tác, mặt bằng kho AMS đặt dọc Bắc–Nam, trục `EV`, **3 điểm sạc khoanh đỏ** (`CTU C`, `AMM A`, `AGV A`), điểm trả vỏ Oricon `32`, và hành lang 1 làn chạy xuyên giữa lòng 4 line.
2. **`Ảnh FlexSim.xlsx`** *(SHA-256: `fecd29d4998373c2`)*:
   - 6 ảnh chụp mô hình FlexSim 2025 cũ (chỉ chạy 23 mã Oricon của riêng `FUSER`, `Trigger = 8`) dùng để đối chuẩn cơ chế dừng line (`1 ACR + 1 CTU`) và hiện tượng tắc hàng chờ `Blocked Before Home Point` (`3 ACR + 5 CTU`).

### Bước 2 — Hiểu cơ chế cấp phát PULL và so sánh với APS (`01-co-che-PULL-va-APS/`)
1. **`PULL供給・払い出し方式検討結果(VN)_20261109.pptx`** *(12 slide — tài liệu cốt lõi WG-5)*:
   - **Slide 4–5:** Cơ chế **PULL theo lượng tồn lý thuyết** — mỗi `Container Start` (1 máy vào chuyền theo Takt) trừ trực tiếp số lượng sử dụng theo khóa `(Hạng mục + Line + Công đoạn)`.
   - **Slide 6:** Quy định bắt buộc có bước **"Bố trí ban đầu"** trước khi chạy sản phẩm đầu tiên / khi đổi model (giải thích trực tiếp lý do kịch bản tồn đầu Ngày 1 = `0` khiến công nhân phải ngồi chờ khởi động rất lâu).
   - **Slide 9–10:** Luật điều xe cho 3 loại thùng mà `des_engine.py` đã cài đặt:
     - `CTU`: 1 yêu cầu = 1 thùng, điều xe theo hạn chót & độ ưu tiên.
     - `AGV`: gom tối đa **3 thùng cho các công đoạn khác nhau** *(cùng công đoạn: 1 chuyến 1 thùng)*.
     - `AMM`: **gom động dựa trên hạn chót** (đủ 6 hộp hoặc chạm hạn chót sớm nhất thì xuất phát).
2. **`tín hiệu cấp phát AGV,AMM tự động.pptx`** *(15 slide)*:
   - Quy định rõ thứ tự & vị trí cấp–thu vỏ của từng xe: `CTU` cấp và thu đồng thời tại `STD`; `AGV` cấp `STD` rồi thu vỏ ở `Under Table` (gầm bàn); `AMM` thu vỏ trước rồi cấp đầy trên `On Table` (kèm nguyên lý tính thời gian chờ gom 6 hộp).
3. **`Hướng dẫn tạo kế hoạch công đoạn APS.pptx`**:
   - Tài liệu đối chiếu cách lập kế hoạch cấp phát theo lịch `APS Supply Plan` hiện hành so với `PULL`.

### Bước 3 — Nắm đặc tính 4 thiết bị, bấm giờ thực tế & bản đồ CTU (`02-thiet-bi-AGV-CTU-AMM/` & `03-bam-gio-va-map-CTU/`)
- **`02-thiet-bi-AGV-CTU-AMM/`:**
  - `AGV tự động.11.11.2026.pptx`: cấu tạo AGV khung 3 tầng và đơn giá tham khảo **`8.857 USD/xe`** (`5.218` thân + `3.639` khung 3 tầng).
  - `[VN]運搬設備説明資料2026.11.11.pptx` & `運搬設備説明資料2026.11.18.pptx`: mô tả tổng thể hệ thống vận chuyển `ACR`, `CTU`, `AGV`, `AMM` và thông số chạy thử.
  - `CELL-CON供給方法報告資料(説明)_2026.08.pptx`: quy trình cấp phát hộp `Cellcon`, dùng khay trên `HAN-CON` 6 hộp, phân loại vỏ nhựa/kim loại (`P/S`) ở robot `CELL-入庫`. *(Bản `2026.10 them.pptx` nặng `83,6 MB` chỉ khác ở 1 video `79,4 MB` nên giữ trên NAS/Drive).*
  - `Xác nhận về AMMに関して確認 の回答_20260708.xlsx` & `..._20260714こはま.xlsx`: Q&A xác nhận thao tác cánh tay gắp `DOBOT CR5`, nắp `HAN-CON` và tầm với chiều cao.
- **`03-bam-gio-va-map-CTU/`:**
  - `Copy of Bấm giờ Xuất kho(出庫時間計測).xlsx`: số đo bấm giờ thực tế (`125,63 m` gồm tốc độ thẳng `0,50 m/s` và cua `0,164 m/s`, thao tác `13 s`).
  - `CTUマップ修正207s.xlsx`: bản đồ chính thức xác định điểm **`32` = `空オリコン 引き取り口`** (vị trí trả vỏ Oricon của riêng CTU) và **`C` = `充電位置`** (vị trí sạc không dây CTU).
  - `C1J_Atlasコマンド比較表.xlsx`, `Thông số viết chương trình AGV thế hệ mới.xlsx`, `Atlas_CTU_MapFile.7z`, `Map_CTU_26031703.7z`: lệnh điều khiển RFID (`addr 73`, sạc không dây) và 12 file tuyến chạy `Course 01..12`.

### Bước 4 — Đối chiếu mặt bằng kho AMS, kích thước thùng & bản vẽ bàn (`04-ban-ve-ban-ke-va-kho-AMS/`)
- `Tổng quan về AMS Flow_Inbound-Outbound-Production_20250703VN.pdf` & `Luong xu ly nhap xuat kho AMS.png`: luồng tổng thể nhập kho – lưu kho – xuất kho – cấp chuyền.
- `ロケーションマスタ_20260827_084338.CSV`: dữ liệu vị trí kho AMS (`C2A`: 8 dãy × 56 khoang × 5 tầng = 3.920 ô; `C3A`: 3 dãy × 28 khoang × 5 tầng = 800 ô) chứng minh bố cục 2 Block xếp dọc Bắc–Nam.
- `Thông số giá Hancon rỗng.xlsx`: kích thước giá trượt trọng lực `HAN-CON` (`8 tầng × 12 thùng = 96 thùng`, `~6.000 × 680 × <2.600 mm`).
- `Kích Thước Thùng ORICON, HANCON, CELLCON.xlsx` & `Kích thước bàn thao tác AMS.xlsx`: thông số dựng đúng tỷ lệ 1:1 cho 12 file `.glb` trong `assets-3d/`.
- `BVL-BTT-001-A 3.pdf`, `BVL-BTT2-001-A 2.pdf` và 3 ảnh `BTT1+BOX / BTT2+BOX`: bản vẽ CAD chi tiết bàn thao tác 3 tầng (lưu ý cao độ tầng 3 `~1.404 mm` so với tầm với `1.300 mm` của `AMM`).

---

## Bảng tra cứu nhanh: Tham số trong `mo-phong-des/des_engine.py` lấy từ đâu?

| Tham số trong mô phỏng | Giá trị khóa | Tài liệu gốc tương ứng |
|---|---|---|
| Sản lượng, Takt, tốc độ 3 xe | `238 máy/ngày`, `115 s`, **`30 m/phút` (CTU, AGV, AMM)** | `00-du-lieu-khach-hang/Dữ liệu mô phỏng 4 line 1 (2).xlsx` (`Total纏め!K4`) |
| Quãng đường từng vị trí giá STD | CTU `P/S`, AMM `T/U`, AGV `V/W` | `00-du-lieu-khach-hang/Dữ liệu mô phỏng 4 line 1 (2).xlsx` (`Data` & `Total layout.2`) |
| Thời gian sạc 3 đội xe & vị trí sạc | `20 s` tại `C` (CTU), `A` (AMM), `A` (AGV) | `Data!R` + `Total layout.2` + `CTUマップ修正207s.xlsx` |
| ACR + Băng tải xuất kho | `340 s` + `97 s` (độ nhạy `194 s`) | `điều kiện!A26–A27` + `Tổng quan về AMS Flow...pdf` |
| CTU 1–1 & điểm trả vỏ `32` | `13 s` lấy + `13 s` đổi + `13 s` trả tại `32` | `Copy of Bấm giờ Xuất kho.xlsx` + `CTUマップ修正207s.xlsx` + `PULL...20261109.pptx` |
| AGV gom tối đa 3 thùng khác công đoạn | Kho `100 s/th` (cửa sổ `300 s`), line `100 s/th` | `điều kiện!A12–A22, A32` + `PULL...20261109.pptx` (Slide 10) + xác nhận khách hàng 12/12 |
| AMM gom động theo hạn chót (khay trên ≤6) | Tổng thao tác `127 s/cellcon` | `điều kiện!A1–A8, A33` + `Data!X` + `PULL...20261109.pptx` (Slide 9) |
| Đơn giá AGV tham khảo | `8.857 USD/xe` (`5.218 + 3.639`) | `02-thiet-bi-AGV-CTU-AMM/AGV tự động.11.11.2026.pptx` |
| Lịch làm việc & giờ nghỉ | T2–T6 `07:45–17:15`, giờ nghỉ không cấp | Xác nhận trực tiếp khách hàng & `Ảnh FlexSim.xlsx` (mốc 5 ngày) |
