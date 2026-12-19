# Bộ Tham Số Nghiệp Vụ & Cơ Khí Đã Chốt — Mô Phỏng DES 4 Line AMS

- **Ngày tổng hợp:** 2026-12-10 *(cập nhật đồng bộ nguồn khách hàng `Dữ liệu mô phỏng 4 line 1 (2).xlsx` ngày 2026-12-19)*
- **Nguồn điều kiện mô phỏng chính thức (khách hàng):** `Dữ liệu mô phỏng 4 line 1 (2).xlsx` (`2.459.377 B`, SHA-256 `17818b9016ade741`) — tốc độ đồng nhất **`30 m/phút` (`0,50 m/s = 2,0 s/m`)** cho cả `CTU`, `AGV` và `AMM`, sạc **`20 s`**, quãng đường đo riêng trên `Total layout.2` cho cả 3 đội xe (`CTU` từ gốc `C`, `AMM` từ gốc xanh lá `A`, `AGV` từ gốc vàng `A` sát cửa cuốn), ngưỡng 1 mã `AGV` (`100 s + L/30 + 100 s + 230 s`, gom thực tế `2×Takt` cùng hành lang `k×100 s`), ngưỡng 1 mã `AMM` (`L/30 + 127 s + 230 s`, chủ động gom `≤6` hộp cùng hành lang `k×127 s`), cơ sở **`500` thùng** (cột `M`) + phương án `238 máy/ca` (`1 line FUSER`: `537` thùng ở cột `AB`; `4 line PA B`: `843` thùng ở cột `AC`).
- **Nguồn đối chiếu hiện trường (chỉ đọc):** `\\fstvn01\Data\10_Production Engineering Department(製造技術部)\02.製造技術課\PE Dept\13. TRAINNING-教育\5. Tài liệu đào tạo phòng PTHTCT` (801 file / 25.095,8 MB)
- **Mục tiêu:** Chốt toàn bộ tham số vận hành thực tế trước khi nâng cấp và chạy mô phỏng rời rạc kiểu FlexSim (Python DES) cho đủ 4 dây chuyền độc lập (`FUSER → CONVEYING ASSY`, `DLP → IMAGE`; **488 mã**, **1.095,07 thùng/ngày**).

---

## 1. Kết quả kiểm tra nhanh 3 file `.fsl` & kho nén `.7z` / `.zip`

| Tệp đã kiểm tra | Dung lượng | Định dạng thực tế | Có model 3D dùng lại được không? |
|---|---:|---|---|
| `KDTVN Proposed Ideals.fsl` | 68.276 B | `flexsimtree\0` **25.0** (nhị phân, không phải ZIP) | **Không** — file quá nhỏ, không chứa mesh 3D nhúng (`zlib` shape ref = 0), máy hiện tại chỉ cài FlexSim 2024. |
| `KDTVN Task Executers.fsl` | 33.444 B | `flexsimtree\0` **25.0** | **Không** — như trên (`Hướng dẫn cài thư viện 3D FlexSim.pptx` chỉ hướng dẫn nạp qua Global Preferences → Libraries). |
| `Tài nguyên của KDTVN.fsl` | 56.148 B | `flexsimtree\0` **25.0** | **Không** — như trên. |
| `Tài liệu AMM\bản vẽ table\BTT1+BOX 1.7z` | 3.302.740 B | 7-Zip | **Không** — chỉ nén trùng đúng 5 file đang nằm ngay bên cạnh (`BTT1+BOX 1.PNG`, `BTT1+BOX 2.png`, `BTT2+BOX.PNG`, `BVL-BTT-001-A 3.pdf`, `BVL-BTT2-001-A 2.pdf`), không có CAD 3D. |
| `Tài liệu AMM\20251211_小箱棚搬送.zip` | 24.658.968 B | ZIP | **Không** — chỉ chứa 1 video `20251211_小箱棚搬送.MP4` (24.852.380 B). |
| Toàn thư mục `5. Tài liệu đào tạo phòng PTHTCT` | 25.095,8 MB | 801 file | **Không có** file `.glb`/`.fbx`/`.obj`/`.stp`/`.dwg` độc lập và không có `IRIS2020 RPS FUSER.fsm`. |

---

## 2. So sánh tham số giả định cũ (bản v2 ngày 2026-12-07) vs. Tham số thực tế đã chốt

| Hạng mục | Giả định cũ (Excel gốc / v2) | Tham số thực tế đã chốt | Nguồn trích dẫn chính xác | Mức độ ảnh hưởng tới số xe DES |
|---|---|---|---|---|
| **Tải chuyến `ACR`** | Có xét kịch bản nhiều thùng | **1 thùng Oricon đầy / chuyến (tỉ lệ 1–1)** | Xác nhận hiện trường KDTVN (xe `#42`, `IMG_20260928_103946 / 111437`) | **Rất cao** — giữ cứng sức chứa = 1 |
| **Tải nhập kho `ACR`** | Chỉ xét xuất kho (`Outbound`) | **`ACR` kiêm luôn nhập kho (`Inbound`)** từ `Oricon Gate` → băng tải → `T_PARTS_RECEIVE` (`HOUSE_START_FLG` → `HOUSE_SHELF`) | `Tổng quan về AMS Flow_Inbound-Outbound-Production_20250703VN.pdf` & `Luong xu ly nhap xuat kho AMS.png` | **Rất cao** — phải cộng thêm tải nhập Oricon/ca vào hàng đợi ACR |
| **Tải chuyến `CTU`** | Có kịch bản gom 4–6 thùng/chuyến | **1 yêu cầu = 1 thùng (đổi 1 đầy – 1 rỗng, tỉ lệ 1–1)** | `PULL供給・払い出し方式検討結果(VN)_20261109.pptx` (Slide 10) + xác nhận hiện trường (xe `#128`, `IMG_20260928_104532`) | **Rất cao** — bỏ kịch bản gom 4–6 thùng cho CTU hiện hữu |
| **Trình tự cấp/thu `CTU`** | Gộp chung thời gian dừng | **Cấp thùng đầy + thu vỏ rỗng ĐỒNG THỜI tại cùng 1 điểm dừng (`STD`)** | `tín hiệu cấp phát AGV,AMM tự động.pptx` (Slide 8–9) | Trung bình — chính xác hóa dwell time |
| **Tốc độ di chuyển `CTU`** | Giả định `25 m/phút` (`0,417 m/s`) | Đi thẳng **`0,500 m/s` (`30 m/phút`)**; vào cua **`0,164 m/s` (`9,87 m/phút`)**; trung bình tổng tuyến **`0,428–0,442 m/s` (~`0,435 m/s` = `26,1–26,2 m/phút`)** | `Hệ thống BOP\Copy of Bấm giờ Xuất kho(出庫時間計測).xlsx` (`Sheet1`, `Sheet3`) | Thấp–TB — thực tế nhanh hơn Excel ~4,4% |
| **Độ tin cậy chạy thử `CTU`** | Mặc định 100% không lỗi | **3/11 lần OK (27,3%) · 8/11 lần NG (72,7%)**: `3×` không đọc được QR, `2×` khóa slider arm chưa vào hết, `1×` arm không mở hết, `1×` lệch đường chạy (trật tuyến), `1×` tắt cảm biến trước gây đâm xe trước | `Copy of Bấm giờ Xuất kho(出庫時間計測).xlsx` (`Sheet1` / `Sheet1 (JP)`) | **Cao** — nên chạy thêm kịch bản nhạy độ sẵn sàng (availability 85%–95%) |
| **Thời gian sạc `CTU`** | Cột `S = 20 s` trong Excel | Map RFID thực tế có lệnh dừng sạc **`E1,30,RD,3` = `30 s`** tại địa chỉ `73` | `Atlas_CTU_MapFile.7z` (`Atlas_Course_01..12.csv`) + `C1J_Atlasコマンド比較表.xlsx` | Thấp–TB (+10 s/vòng so với 20 s) |
| **Sức chứa & quy tắc gom `AGV`** | Gom tối đa 3 thùng / `300 s` (không phân biệt công đoạn) | Xe **3 tầng dọc** có cảm biến từng tầng (`1段目/2段目/3段目`), **gom tối đa 3 thùng cho CÁC CÔNG ĐOẠN KHÁC NHAU; CÙNG 1 công đoạn chỉ đi 1 thùng/chuyến!** | `PULL供給・払い出し方式検討結果(VN)_20261109.pptx` (Slide 10) + `Layout\AGV tự động.11.11.2026.pptx` (Slide 3, 7) | **Cao** — mã tải cao như `3V2XC29011` (`CONVEYING ASSY - K18`) không được gom chung công đoạn |
| **Trình tự cấp/thu `AGV`** | Cấp/thu cùng chỗ | **Cấp thùng đầy TRƯỚC (`STD`) → chạy sang điểm dừng KHÁC để thu vỏ rỗng**; vỏ rỗng AGV **CHỈ được phép trả ở gầm bàn (`Under Table`)** | `tín hiệu cấp phát AGV,AMM tự động.pptx` (Slide 8–9); `AGV tự động.11.11.2026.pptx` (Slide 7) | **Cao** — phát sinh thêm điểm dừng/tắc nghẽn trên đường đơn 1 chiều |
| **Quy tắc giao thông hành lang giữa line** (đóng 2026-12-12) | Giả định còn chỗ né → xe đang cấp/thu hàng chỉ chiếm làn **35%** thời gian dwell (`dock_block_factor = 0,35`) | **1 làn duy nhất, xe nối đuôi nhau, KHÔNG có đường vượt.** Xe đứng cấp/thu hàng chiếm **trọn làn** suốt thời gian thao tác; mọi xe phía sau (kể cả đi tiếp sang `CONVEYING`/`IMAGE`) phải chờ | PM Bùi Vinh xác nhận trực tiếp 2026-12-12; khớp hình `Detail layout` (STD 2 bên, lòng giữa chỉ đủ 1 xe) | **Cao** — chạy lại Gói B 5 seeds: kẹt `CTU` **`8,64% → 10,46%`**, `AGV` **`8,46% → 9,80%`**; `LOWER_DLP` **`66,5 → 222,2 ph/ca` (×3,3)**, `UPPER_FUSER` **`184,1 → 273,1 ph/ca` (×1,5)**; `CTU` bận `77,9% → 79,7%`; lead `CTU` `975,9 → 1.005,4 s`. Vẫn **`0/5` ca dừng line** |
| **Thời gian thao tác tay robot `AMM`** | Giả định cũ `40 s/hộp` | KDC dự kiến: **① mở nắp Hancon `60 s`**, **② cấp 1 hộp Cellcon đầy `60 s`**, **③ thu 1 vỏ Cellcon rỗng `60 s`** | `Tài liệu AMM\Xác nhận về AMMに関して確認 の回答_20260708.xlsx` & `20260714こはま.xlsx` (Mục 9 JP / Mục 8 VN) | **Rất cao** — tăng thời gian thao tác mỗi cặp đổi hộp từ ~40 s lên **120 s** (+60 s mở nắp mỗi chuyến/lần dừng) |
| **Trình tự cấp/thu `AMM`** | Cấp đầy rồi thu rỗng | **Thu vỏ rỗng TRƯỚC → cấp hộp Cellcon đầy SAU**, tại **cùng 1 điểm dừng (`On Table`)** | `tín hiệu cấp phát AGV,AMM tự động.pptx` (Slide 8–9) | Thấp — giữ đúng slot trống trong Hancon trước khi cấp |
| **Khay chứa & gom chuyến `AMM`** | 2 khay đều vận hành (4–6+ hộp) | Khay **trên**: `1 Hancon` chứa **tối đa 6 `Cellcon`**, gom động theo deadline (dự đoán thời gian hết hộp từ `入数` và Takt). Khay **dưới**: **hiện chưa có mục đích sử dụng và không vận hành** | `Xác nhận về AMM..._20260714こはま.xlsx` (Mục 4); `tín hiệu cấp phát...pptx` (Slide 10–11); `PULL...20261109.pptx` (Slide 10) | Trung bình — bỏ qua giả định chở 2 Hancon đồng thời |
| **Giới hạn cơ học `AMM`** | Chưa ràng buộc chi tiết | Đế **`Atlas Slim`** (hẹp hơn `Atlas` của CTU), khe hở docking tới `P-Stand`/bàn **`30 mm`**, **không đi lùi mặc định** (cần tùy chọn CCD sau), tải trọng **tối đa `3,5 kg`** (robot 5 kg − tay gắp 1 kg − camera 0,5 kg), **không nhấc được cả thùng `Oricon/Hancon`** (chỉ kéo/đẩy trên con lăn), camera **đơn sắc không có AI** (đọc QR phân biệt nhựa `P` / kim loại `S`) | `Xác nhận về AMM..._20260714こはま.xlsx` (Mục 1, 2, 5, 7, 11, 12, 13) | Trung bình — ràng buộc layout đường 1 chiều & phân loại vỏ |
| **Cụm 4 giá `CELL-CON`, giá `HAN_C棚` 7 m & vị trí `空CELL-C分類位置`** | Gộp nhầm thành 1 khối 3 tầng / 36 thùng | Tách rõ **3 cụm độc lập**: ① **4 giá `CELL-CON RACK`** (phía Bắc, `2,9×0,5×2,6 m`, 12 tầng × 2 hàng = 24 mã/giá → 96 mã / 1.152 hộp) nạp trực tiếp từ băng tải dọc AMS qua **robot xám `CELL-入庫` chạy trên ray dọc** (không dùng CTU); ② **1 giá `HAN_C棚` 7 m (PA 2)** lưu vỏ `空HAN-C` rỗng (**8 tầng × 1 hàng × 12 thùng xếp ngang = 96 vỏ**, 2 thang nâng PLC đầu Đông cấp ngang `600–1.000 mm`, 16 cảm biến); ③ **Vị trí phân loại `空CELL-C分類位置` + `Baffa` cạnh `Elevator`** (robot cam + máng 2 làn `P/S`, đủ 6 hộp cùng loại đóng thùng đẩy vào `Elevator`, chưa đủ 6 hồi vỏ qua `Baffa`) | `Thông số giá Hancon rỗng.xlsx` (33 mục PA 2); `CELL-CON供給方法報告資料(説明)_2026.08.pptx` (Slide 4–7); `運搬設備説明資料2026.11.18.pptx` (Slide 2–9) | Trung bình — giải phóng hoàn toàn luồng CTU khỏi khu Cellcon và phản ánh đúng tồn `96` vỏ `HAN-CON` |
| **Định dạng map `CTU`** | Giả định có tọa độ `(x, y)` | Là **bảng lệnh băng từ + địa chỉ RFID** (12 course × 55 địa chỉ, **không** chứa tọa độ `(x, y)`): tốc độ `SP 1..60` (`3, 10, 15, 20, 30` m/phút), gia/giảm tốc `AC 1..3`, chế độ cảm biến `Code 83` (0–7; mode `5` = lối hẹp), UART Tinker Board `38400 bps`, polling `1 s` | `Atlas_CTU_MapFile.7z`, `Map_CTU_26031703.7z`, `Thông số viết chương trình AGV thế hệ mới.xlsx`, `C1J_Atlasコマンド比較表.xlsx` | Thấp — mô hình DES dùng đoạn cạnh 1 chiều + độ dài thực từ Excel đã làm sạch |

---

## 3. Chi tiết bấm giờ thực tế CTU (`Copy of Bấm giờ Xuất kho`)

- **Kết quả 4 lượt đến được stand:**
  - `STD8` (lượt 7, CTU `#122`, OK): **283 s** (`4 phút 43 giây`)
  - `STD3` (lượt 10, CTU `#122`, OK, `128,0 m`): **290 s** (`4 phút 50 giây`) → `0,441 m/s`
  - `STD14` (lượt 11, CTU `#128`, NG arm không mở hết): **320 s** (`5 phút 20 giây`)
  - `STD7` (lượt 9, CTU `#110`, OK, `140,9 m`): **328 s** (`5 phút 28 giây`) → `0,430 m/s`
- **Phân tách thẳng / cua (`Sheet3`, đoạn `125,63 m` = `288 s`, TB `0,436 m/s` = `26,17 m/phút`):**
  - Đi thẳng: `116,63 m / 233,26 s` = **`0,500 m/s` (`30,00 m/phút`)**
  - Vào cua: `9,00 m / 54,74 s` = **`0,164 m/s` (`9,87 m/phút`)**
- **Chu kỳ khép kín 1 vòng `Sheet2` (line cũ Takt `207 s`, tổng `349,00 m`):** `đi 391,47 s + về 430,20 s + thao tác lấy–cấp–trả 39,00 s` = **`860,67 s`**.
- **Ghi chú mã `3V2XC25160`:** Mã `BUSH PRESS` (`K8`, `STD9`, `入数 = 1.600`) bị thiếu khi đối chiếu 23 mã FlexSim xuất phát từ bảng line cũ `207 s` (`Sheet4`, dòng 12).

---

## 4. Thông số cơ khí & chi phí thiết bị đã chốt (phục vụ dựng 3D 1:1 & CAPEX)

| Thiết bị / Vật tư | Kích thước chuẩn (mm) | Chi tiết cấu tạo chính | Chi phí tham khảo (nếu có) | Nguồn |
|---|---|---|---|---|
| **AGV 3 tầng tự động** | Tổng `≤ 1.600 × 800 × 2.200` (đế gầm `~220` H; `AGV Wide 1.200×800`, `AGV Slim 1.220×500`) | 3 tầng chứa (`1段目 = 400`, `2–3段目 = 600`), tải `~80 kg`, khe docking `30 mm/bên`, thùng min `350×350×150` / max `600×650×650`. Khung thang 3 trục X–Y–Z (hành trình đứng `1.900`, ngang `730`), BLDC 300 W + 3 stepper size 57, 4 bánh cố định `OD100`, 13 cảm biến càng cua, 7 quang `Autonics BS5-Y1M`, Raspberry Pi 4 + KDC JIG CTL v3, 4 belt S5M (~6.500 răng) + 2 belt S5M (~1.000 răng). | Đế AGV `5.218 USD` + khung tự động `3.639 USD` = **`8.857 USD/xe`** (thử tính 1 line Iris: 20 AGV = `177.140 USD`, cắt 14 → 2 người vận chuyển, hoàn vốn `1,1 năm`). | `AGV tự động.11.11.2026.pptx` (Slide 3, 4, 6) |
| **Bàn thao tác 3 tầng** | Rộng mặt `1.000` (khung `930`, lọt lòng `874`) × Sâu tổng `850` (khung `715,5`) × Cao max `1.366` | Chân tăng chỉnh `44`; 4 thanh gầm ngang `y = 200` (vùng trả vỏ AGV); mặt xanh ESD `1.000×450` nhô `78,5` ở `y = 891`; tầng 1 `DANPLA` tối `y = 771,5` (trả vỏ Cellcon); tầng 2 `MAT BAN 2/TAM SUS 2` `y = 1.019–1.050`; tầng 3 `MAT BAN 1/TAM SUS 1` `y = 1.237,5–1.264,5`. *(Biến thể `BVL-BTT2-001-A 2.pdf` thay tầng 3 bằng ray `COROCON` nghiêng `71°`.)* | — | `BVL-BTT-001-A 3.pdf`, `BTT2+BOX.PNG`, `Kích thước bàn thao tác AMS.xlsx` |
| **Giá `STD` 2 tầng** | Mặt con lăn tầng dưới `318` · tầng trên `768` · đỉnh thùng `Oricon` tầng trên `1.119` | Khung ống nhôm/lean-pipe 2 tầng + bản mã bắt sàn; tầng trên cấp đầy `ORI`, tầng dưới trả vỏ `空ORI`. | — | `AGV tự động.11.11.2026.pptx` (`image13.png`) |
| **Thùng `Oricon` / `Hancon`** | `Oricon`: ~`530 × 366 × 310–333`; **`Hancon`: `639 × 434 × 183`** (`3,3 kg`) | `Oricon`: thân nhựa gập đen, nắp xanh nhạt, tem `HUDSON` cam; `Hancon`: cao `183 mm` chứa vừa khít `2 × 3 = 6` hộp `Cellcon` (`190 × 189 × 140`). | — | `Kích Thước Thùng ORICON, HANCON, CELLCON.xlsx`, `Thông số giá Hancon rỗng.xlsx`, `IMG_20260928_104036.jpg` |
| **Hộp `Cellcon`** | Dùng chung **1 kích thước phủ bì duy nhất `190 × 189 × 140`** cho cả nhựa (`P`) và kim loại (`S`) | 6 hộp `Cellcon` / 1 `HAN-CON`; phân biệt nhựa (`P`) vs kim loại (`S`) bằng **mã QR serial** qua camera đơn sắc AMM (`170×174,5×130` trên bản vẽ là thân trong không vành/nắp). | — | `Kích Thước Thùng ORICON, HANCON, CELLCON.xlsx` (`image28`, `image29`), `Xác nhận về AMM..._20260714こはま.xlsx` (Mục 3) |
| **4 giá `CELL-CON RACK` & giá `HAN_C棚` 7 m (PA 2)** | `4 × CELL-CON RACK`: `2.900` (thân `2.300` + 2 tháp nâng `300`) × `500` × `2.600` (tháp `3.050`); `1 × HAN_C棚`: `7.000` (ray `~6.000`) × `820` (lòng `660–680`) × `< 2.600` | `CELL-CON RACK`: 12 tầng (bước `170`) × 2 hàng = 24 mã / 288 hộp/giá (4 giá = 96 mã / 1.152 hộp) + robot xám `CELL-入庫` chạy ray dọc. `HAN_C棚` (PA 2): 8 tầng 1 chiều (`3–5°`, bước `230–240`) × 1 hàng × 12 vỏ `空HAN-C` xếp ngang = **96 vỏ**, 2 thang nâng PLC (`600–1.000 mm`), 16 cảm biến. Vị trí phân loại `空CELL-C分類位置` (robot cam + máng `P/S` + `Baffa`) đặt cạnh `Elevator`. | — | `Thông số giá Hancon rỗng.xlsx`, `CELL-CON供給方法報告資料(説明)_2026.08.pptx` (Slide 7), `運搬設備説明資料2026.11.18.pptx` (Slide 2–9) |
| **Diện tích kho tham khảo (3 line Iris, 70% Oricon)** | Tổng `1.795` mã (`49.900` thùng): `30C5-AMS` giữ `916` mã (`22.657` thùng, `566 P.Rack`, `3,36 m²/P.Rack`, tỷ lệ đường/đặt `75%`); `30C0` giữ `556` mã (`11.796` thùng) | Tồn kho `1,5 ngày` (`30C0`) và `1 ngày` (`C031`). | — | `[VN]運搬設備説明資料2026.11.11.pptx` (Slide 3–8) |

---

## 5. Rủi ro hệ thống IT / thiết bị cần lưu ý (`AMS Flow`)

- **Trigger cấp phát:** Opcenter `Container Start` (`Model + Line + Process`) trừ tồn lý thuyết, phân bổ ID thùng đầy theo FIFO/LOT (có xử lý đổi mã hàng: chặn/hoãn/cấp trước) và ghi vào bảng xuất kho `出庫処理テーブル` (hoặc `T_PARTS_OUT`).
- **6 lỗi nhập kho (`Inbound`):** trùng PO, mất lệnh, lệch đồng bộ 3 hệ thống, tồn ma trên kệ (`ghost shelf`), lỗi camera/Jetson (`31001 / 19005 / 19006`).
- **5 lỗi xuất kho (`Outbound`):** tắc/rớt bản ghi từ `APS` → `SQA_partsout / PlanSupply` → `T_PARTS_OUT` → `Matecon` → `ACR`/`CTU`.

---

## 6. Bốn điểm nhỏ còn mở cần xác nhận ngắn với bộ phận PTHTCT trước khi chốt báo cáo số xe cuối cùng

1. **Sản lượng nhập kho `Oricon` mỗi ca (`Inbound`):** bao nhiêu thùng/ca dùng chung cụm `ACR Block 2 & 3` với 516,27 thùng/ca xuất ra 4 line (và có nhập dồn khung giờ cao điểm hay rải đều 7,6 giờ)?
2. **Thời gian băng tải `97 s` trong Excel:** là 1 chiều (`97 s`) hay cả đi + về (`97 + 97 = 194 s`) khi cộng vào chu kỳ `ACR = 340 s`?
3. **Ngưỡng chờ gom `AGV` (`300 s`):** cắt cứng `300 s` kể từ thùng đầu tiên hay gia hạn thêm khi có thùng mới khác công đoạn (thời gian cấp & thu vỏ đã được khách hàng chốt `100 s/thùng` tại `điều kiện A32` và quãng đường `V, W` đo từ gốc `A` trong `Dữ liệu mô phỏng 4 line 1 (2).xlsx`)?
4. **Độ sẵn sàng mục tiêu của `CTU` khi sản xuất hàng loạt:** lấy bao nhiêu % (ví dụ 90% / 95% / 98%) thay vì mức thử nghiệm 27,3% (3/11 OK)?

*(Đã chốt nguồn Excel: toàn bộ dự án sử dụng duy nhất file `Dữ liệu mô phỏng 4 line 1 (2).xlsx`, SHA-256 `954482a84ecc1325`.)*

---

## 7. Quy tắc hành lang giữa 4 line — đã đóng (2026-12-12)

Không có trong file khách hàng (file `(2).xlsx` chỉ có: `điều kiện!A31` tính thời gian theo quãng đường/vận tốc, `A32` AGV `100 s` nhận + `100 s` cấp–thu vỏ/thùng, `A33` AMM `127 s`, `A15–A22` cửa sổ gom `300 s`; **không** có chữ nào về số làn, chỗ tránh hay luật vượt). Quy tắc do PM xác nhận trực tiếp:

> **Lòng hành lang giữa 4 line là 1 làn. Các xe dùng chung đường, nối đuôi nhau, không có đường vượt.** Xe đang cấp/thu hàng tại `STD` chiếm trọn làn trong suốt thời gian thao tác.

Tham số hoá trong `SimConfig.dock_block_factor` (tỷ lệ thời gian dwell chiếm làn). Ba mốc, chạy Gói B `(14 ACR / 22 CTU / 15 AGV / 2 AMM, Inbound 300, CTU A=95%)`, 5 seeds:

| `dock_block_factor` | Ý nghĩa | Kẹt `CTU` | Kẹt `AGV` | `UPPER_FUSER` | `LOWER_DLP` | `CTU` bận | Dừng line |
|---|---:|---:|---:|---:|---:|---:|---:|
| `0,35` | baseline đã xuất bản (giả định còn chỗ né) | `8,64%` | `8,46%` | `184,1 ph/ca` | `66,5 ph/ca` | `77,9%` | `0/5` |
| **`1,00`** | **1 làn, không vượt — đúng thực tế đã xác nhận** | **`10,46%`** | **`9,80%`** | **`273,1 ph/ca`** | **`222,2 ph/ca`** | **`79,7%`** | **`0/5`** |
| `1,163` | khớp đúng `100 s/thùng` của `điều kiện!A32` (thay vì `86 s` đang mô hình) | `12,23%` | `10,09%` | `303,8 ph/ca` | `288,8 ph/ca` | `81,4%` | `0/5` |

Đọc kết quả (phiên bản xấp xỉ `SingleLaneSegment` v3.2): việc bỏ giả định "có chỗ né" đẩy mạnh kẹt vào 2 đoạn đầu nhánh (`LOWER_DLP` và `UPPER_FUSER`).

### Cập nhật DES v4.0 — Mạng `ControlPoint 2,0 m` không xuyên nhau / không vượt (2026-12-12)

Để loại bỏ hoàn toàn sai số của mô hình xấp xỉ `SingleLaneSegment` + `dock_block_factor` (vốn vẫn cho phép 2 xe trùng vị trí hình học khi đang di chuyển giữa 2 đoạn), **DES v4.0** thay toàn bộ hạ tầng đường đi bằng **214 ô `ControlPoint` (~2,0 m, sức chứa `cap = 1`, khoảng cách tối thiểu `1,960 m`)** xuyên suốt kho AMS dọc (8 dãy kệ, 2 băng tải chính tách riêng làn xuất/nhập, hành lang `EV`, điểm `32` riêng `CTU 13 s`, 3 điểm sạc `C/A/A`) và 4 hành lang giữa line. Mọi xe đều giữ ô hiện tại khi chạy, dừng cấp/thu (`CTU 13 s`, `AGV 100 s/thùng`, `AMM 82 s/hộp`), trả vỏ, sạc `20 s`, hoặc dừng lỗi nhỏ trên line — đã kiểm chứng **`0` va chạm (`< 1,50 m`) và `0` vượt xe** khi quét mỗi `2 s` toàn ca 1 trên cả 5 kịch bản.

Kết quả đo lại toàn mạng (5 seeds × 5 ca, 0 dừng line):
- **Gói A (`Inbound 0`, `CTU 100%`):** **`51 xe`** `(9 ACR, 25 CTU, 15 AGV, 2 AMM)` (`U = 72,5 / 79,0 / 75,3 / 21,3%`, `CTU` kẹt `18,1%`, AGV `132.855 USD`).
- **Gói B đề xuất (`Inbound 300`, `CTU 95%`):** **`59 xe`** `(14 ACR, 27 CTU, 16 AGV, 2 AMM)` (`U = 73,3 / 78,6 / 72,7 / 22,1%`, `CTU` kẹt `22,23%` = `19,26%` kẹt 1 làn + `2,98%` lỗi nhỏ, `AGV` kẹt `12,15%` = `6,83%` kẹt 1 làn + `5,32%` chờ gom `300 s`, AGV `141.712 USD`). Top điểm tắc: `LOWER_DLP` (`889,7 ph/ca`, `24,1%`), `UPPER_CONVEYING` (`574,0 ph/ca`, `15,6%`), `UPPER_FUSER` (`472,4 ph/ca`, `12,8%`), `EMPTY_BAY` điểm `32` (`201,8 ph/ca`, `5,5%`).
- **Phương án C (`Inbound 516` 2 đợt, `CTU 90%`, `AMM max 6` cùng hành lang):** **`67 xe`** `(18 ACR, 30 CTU, 17 AGV, 2 AMM)` (tốc độ đồng nhất `30 m/phút`, gom `AGV` trong cửa sổ `2×Takt = 230 s` cùng hành lang).
- **Giới hạn vật lý băng tải xuất kho AMS (`20 thùng` = `4` vùng `VirtualExitConveyor` + `16` vùng băng tải chính phía Đông, bước con lăn `0,75 m`):** vận hành ổn định Gói A/B/C đạt đỉnh `13–16/20` thùng (`0` lần chặn ngược ACR); khi thu hẹp vùng đệm còn `8` thùng phát sinh `51,0` lần chặn ngược ACR/ca (`28,5 ph/ca`); khi khởi động đầu Ngày 1 = `0` bão hòa đủ `20/20` thùng (`73,3` lần chặn/ca, `1.004,7 ph/ca`).
- **Gợi ý Kaizen:** Chính việc khóa cứng 1 làn khi `AGV` dừng `100 s/thùng` tại `DLP` và `CONVEYING` làm đội thêm `+4` đến `+6 CTU` và `+1 AGV`. Nếu mở điểm tránh cho `AGV` hoặc rút thời gian dừng `100 s/thùng` tại 2 line này sẽ giảm được `4–5 CTU` và `1 AGV`.
