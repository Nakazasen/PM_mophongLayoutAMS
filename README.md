# PM_mophongLayoutAMS — Kiểm toán dữ liệu, Bộ Asset 3D & Mô phỏng DES 4 Line AMS

Dự án phân tích dữ liệu cấp linh kiện, dựng bộ tài sản 3D tỷ lệ 1:1 theo hiện trường KDTVN, chạy mô phỏng sự kiện rời rạc (Discrete-Event Simulation — **DES v4.0** trên mạng lưới `ControlPoint 2,0 m` 1 làn không vượt theo kiểu FlexSim) và xuất báo cáo / slide thuyết trình song ngữ Việt–Nhật cho **4 dây chuyền lắp ráp chữ U độc lập xếp lưới 2×2**:

- **Nhánh trên:** `FUSER` (127 mã · 196,77 thùng/ngày) → `CONVEYING ASSY` (139 mã · 353,23 thùng/ngày)
- **Nhánh dưới:** `DLP` (125 mã · 418,36 thùng/ngày) → `IMAGE` (97 mã · 126,71 thùng/ngày)
- **Quy mô chuẩn:** 20 nhân công/line (tổng **80 người**), 20 giá `STD`/line (tổng **80 cụm giá**), `Takt = 115 s`, sản lượng **238 cụm/ca 7,6 giờ** (`27.370 s`), 19,5 m × 5,2 m mỗi line.
- **Tổng tải BOM (khớp 100% `Total纏め`):** **488 mã** · **1.095,07 thùng/ngày** (`144,09 thùng/giờ`):
  - `CTU` (`Oricon/Hancon`): **189 mã** · `516,27 thùng/ngày` (`67,93 thùng/giờ`)
  - `AMM` (`Cellcon`): **75 mã** · `35,01 thùng/ngày` (`4,61 thùng/giờ`)
  - `AGV` (`非Oricon`): **224 mã** · `543,79 thùng/ngày` (`71,55 thùng/giờ`)

> **Nguồn chuẩn duy nhất (Single Source of Truth):** Toàn bộ dự án (bảng BOM `cleaned_bom_4lines.xlsx`, báo cáo kiểm toán `ban-do-lien-ket-v2.html`, bộ mô phỏng `des_engine.py`, trình xem 2D/3D song ngữ `replay_des_4lines.html`, và bộ slide 10 trang VI + JP) **chỉ dựa trên duy nhất file khách hàng `Dữ liệu mô phỏng 4 line 1 (2).xlsx`** (`2.465.203 B`, `2026-12-11 17:19`, SHA-256 `954482a84ecc1325`). Bản cũ `(1).xlsx` đã được loại bỏ khỏi máy cục bộ và mọi script/test.

---

## Điều kiện khách hàng & Bố cục 3 điểm sạc trên `Total layout.2`

Toàn bộ quãng đường trong sheet `Data` (`P/S`, `T/U`, `V/W`) được đo trực tiếp từ mặt bằng `Total layout.2` với **trục hành lang vàng `EV`** chia khu kho làm 2 nửa và **3 vị trí sạc pin 20 giây (kiêm điểm gốc/đỗ chờ)** của 3 đội xe:

1. **Điểm sạc `CTU` — Vòng tròn xanh dương `C` (`AR120`, bên trái `EV`):** nằm ngay dưới cụm `2` băng tải dọc xuất kho AMS (Block 3 và Block 2 xếp `8` dãy kệ dọc Bắc–Nam) và điểm nhận hàng `1`. Khi `CTU` về qua cửa cuốn (`30 → 31 → 32`), riêng **`CTU` dừng `13 s` trả vỏ Oricon rỗng tại điểm `32` (`空オリコン 引き取り口`, ô xanh lá)** rồi đi qua `33 → 34 → 35` vượt `EV` về sạc `20 s` tại vòng xanh dương `C`. Vòng chạy `P + S`: **`280,5–334,0 m`** (trung bình theo thùng `314,20 m`).
2. **Điểm sạc `AMM` — Vòng tròn xanh lá `A` (`AZ131`, bên trái `EV`, phía dưới nhánh `CTU`):** nằm cạnh cụm `4 Cellcon Rack / HAN_C棚` (`AN131`, 8 tầng × 12 = 96 hộp). Khi `AMM` về qua `30 → 31 → 32` (không dừng ở `32`) → `33 → 34 → 35` vượt `EV`, xe rẽ xuống nhánh dưới sạc `20 s` tại vòng xanh lá `A`, rồi rẽ trái qua `4 Cellcon Rack` nạp hộp Cellcon và đi lên nhập tuyến ra. Vòng chạy `T + U`: **`309,3–371,9 m`** (trung bình `332,93 m`), tổng thao tác trọn gói **`127 s/cellcon`** (`điều kiện!A33`, `Data!X`).
3. **Điểm sạc `AGV` — Vòng tròn vàng `A` (`CH107`, bên phải `EV`, sát cửa cuốn `シャッタードア`, phía trên làn chính):** kẹp giữa mốc tổng vòng `250` (nhánh trên) và `237` (nhánh dưới). Khi `AGV` về qua cửa cuốn (`30 → 31 → 32` **chạy thẳng không dừng** → `33`), **AGV rẽ lên ngay tại điểm `33`** về thẳng vòng vàng `A` để sạc `20 s` mà không vượt `EV`, nên vòng chạy `V + W` chỉ dài **`235,0–263,3 m`** (trung bình `245,04 m`, ngắn hơn AMM `85,9 m/vòng`). Thời gian nhận hàng tại kho `100 s/thùng` (`điều kiện!A31`) + cấp và thu vỏ tại line `100 s/thùng` (`điều kiện!A32`).
4. **Quy tắc hành lang 1 làn không vượt (`ControlPoint 2,0 m` — khóa 2026-12-12):** tốc độ chuẩn **`25 m/phút`** (`0,4167 m/s`, `Total纏め!K4`), sạc pin **`20 s/vòng`** (`Data!R`), `ACR` và `CTU` chạy **1 đổi 1**, `AGV` gom tối đa **3 thùng khác công đoạn** trong `300 s`, `AMM` chỉ dùng khay trên (tối đa 6 `Cellcon`). Công nhân (`K1–K10` mặt Nam, `K11–K20` mặt Bắc) đứng 2 mặt ngoài; toàn bộ `CTU + AGV + AMM` chạy **1 chiều Tây → Đông xuyên giữa lòng 4 line trên mạng 214 ô `ControlPoint` (~2,0 m, sức chứa 1 xe/ô, khoảng cách tối thiểu `1,960 m`)**. Không hai xe nào được xuyên qua nhau hay vượt nhau; mọi xe đang dừng cấp/thu hàng (`CTU 13 s`, `AGV 100 s/thùng`, `AMM 82 s/hộp`), trả vỏ tại điểm `32` (`CTU 13 s`), sạc (`20 s`) hoặc dừng lỗi nhỏ trên line đều giữ chặt ô đường, buộc đoàn xe phía sau nối đuôi chờ theo đúng vật lý FlexSim. Chi tiết: mục 7 của `phan-tich/tham-so-nghiep-vu-chot.md`.

---

## Cấu trúc thư mục (được track trên GitHub)

```text
PM_mophongLayoutAMS/
├── .gitignore                                          # Bỏ qua *.mp4, *.zip, thư mục NAS giải nén, ~$*, cache
├── README.md                                           # Tài liệu hướng dẫn này
├── Dữ liệu mô phỏng 4 line 1 (2).xlsx                  # File Excel nguồn DUY NHẤT (2026-12-11 17:19, 2.465.203 B, SHA-256: 954482a84ecc1325)
├── Ảnh FlexSim.xlsx                                    # 6 ảnh chụp mô hình 3D FlexSim 2025 (23 mã FUSER, SHA-256: fecd29d4998373c2)
├── mo-phong-des/                                       # Phase 2: Engine DES v4.0 (mạng ControlPoint 2,0 m không xuyên nhau & kho AMS dọc 1:1), độ nhạy & replay 2D/3D
│   ├── replay_des_4lines.html                          # Trình xem 2D/3D offline (~24,5 MB, giải nén gzip tự động: 5 ngày T2–T6, tồn kho 488 mã, răng cưa, VI | 日本語, Toàn màn hình)
│   ├── des_engine.py                                   # Bộ mô phỏng DES v4.1 (214 ô ControlPoint 2,0 m, 0 đè xe, tồn kho 488 mã × 5 ngày, Q5 tồn đầu N1, 5 seeds)
│   ├── build_replay.py                                 # Script đóng gói replay_des_4lines.html từ des_report.json, des_traces.json.gz & assets-3d/
│   ├── test_des_engine.py                              # Bộ test tự động 12 hạng mục (SHA-256, quét 0 đè xe 5 ngày × 7 kịch bản, Q5 PULL, 6 trạng thái, Playwright E2E)
│   ├── des_summary.txt                                 # Bảng tóm tắt kết quả DES dạng chữ (mục 10 phân rã kẹt + mục 11 so sánh 3 kịch bản tồn đầu Ngày 1)
│   ├── des_report.json                                 # Toàn bộ số liệu đầu ra có cấu trúc (5 ngày × 5 seeds + blocked_by_fleet/segment + q5_init_stock)
│   └── des_traces.json.gz                              # Dữ liệu nén gzip: hình học 1:1, trace 5 ngày × 7 kịch bản (0 đè xe) & luồng tồn kho 488 mã
├── phan-tich/                                          # Phase 1: Kiểm toán BOM, tham số chốt & slide thuyết trình VI/JP
│   ├── TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx      # Slide 10 trang 16:9 tiếng Việt (DES v4.0, sơ đồ kho AMS dọc + EV + 3 điểm sạc & 51/59/66 xe)
│   ├── TinhtoanthietbiCTU_AMM_AGV-4 line AMS - JP.pptx # Slide 10 trang 16:9 tiếng Nhật tự nhiên (sinh tự động từ cùng des_report.json)
│   ├── build_ppt_sep.py                                # Script sinh đồng thời cả 2 file slide VI & JP (.pptx) từ des_report.json & ảnh 3D
│   ├── ban-do-lien-ket-v2.html                         # Báo cáo kiểm toán đầy đủ (tự chứa ảnh/SVG, cập nhật theo Excel (2))
│   ├── ban-do-lien-ket.html                            # Bản v1 cũ (giữ nguyên để đối chiếu)
│   ├── cleaned_bom_4lines.xlsx                         # BOM 6 sheet chuẩn hóa từ Excel (2) (đủ cột AGV V/W và AMM 127 s, 0 link ngoài)
│   ├── tham-so-nghiep-vu-chot.md                       # Bộ tham số chốt (điều kiện khách hàng Excel (2) + đối chiếu thực địa PTHTCT)
│   ├── tham-so-nghiep-vu-chot.json                     # Phiên bản JSON cho des_engine.py đọc trực tiếp
│   ├── audit_and_build.py                              # Script kiểm toán & xuất cleaned_bom_4lines.xlsx
│   ├── build_html_v2.py                                # Script sinh báo cáo HTML v2
│   ├── test_verification.py                            # Bộ test kiểm chứng Phase 1 (14 hạng mục, đã đồng bộ Excel (2))
│   ├── verification_report.json                        # Kết quả số liệu Phase 1 đã kiểm chứng
│   └── verification_output.txt                         # Log chạy kiểm chứng Phase 1
└── assets-3d/                                          # Bộ tài sản 3D/2D tỷ lệ 1:1
    ├── preview.html                                    # Trình xem 3D/2D Three.js offline (nhúng sẵn 12 .glb + cụm trạm 1:1)
    ├── preview_sheet.png                               # Ảnh tổng hợp 4 xe (ACR #42, CTU #128, AMM, AGV 3 tầng)
    ├── preview_env_sheet.png                           # Ảnh tổng hợp 5 thiết bị xưởng + cụm trạm tỷ lệ 1:1
    ├── generate_assets.py                              # Bộ sinh glTF 2.0 thuần Python (numpy + stdlib)
    ├── manifest.json                                   # Danh mục kích thước, node chuyển động, SHA-256, nguồn CAD
    ├── acr.glb / ctu.glb / amm.glb / agv.glb
    ├── oricon_box.glb / cellcon_box.glb / non_oricon_carton.glb
    ├── workbench_3tier.glb / std_rack.glb / ams_rack_5tier.glb / conveyor_seg.glb / han_c_rack.glb
    ├── svg/                                            # 4 icon top-down 2D (acr, ctu, amm, agv)
    └── lib/                                            # three.min.js & OrbitControls.js dùng offline
```

---

## Bắt đầu nhanh trên máy mới

### 1. Lấy mã nguồn & toàn bộ sản phẩm

```powershell
# Clone lần đầu
git clone https://github.com/Nakazasen/PM_mophongLayoutAMS.git
cd PM_mophongLayoutAMS

# Hoặc cập nhật nếu máy đã clone sẵn
git pull origin main
```

### 2. Mở nghiệm thu ngay (chạy offline, không cần cài Python hay web server)

```powershell
# 1. Trình mô phỏng 2D/3D offline (4 tab: Xem 3D, Sơ đồ 2D, Bảng số liệu, Hướng dẫn dùng; đổi VI | 日本語)
start mo-phong-des\replay_des_4lines.html

# 2. Slide 10 trang báo cáo phương án (bản tiếng Việt & bản tiếng Nhật)
start "phan-tich\TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx"
start "phan-tich\TinhtoanthietbiCTU_AMM_AGV-4 line AMS - JP.pptx"

# 3. Báo cáo kiểm toán BOM & nghiệp vụ HTML v2
start phan-tich\ban-do-lien-ket-v2.html

# 4. Trình xem riêng bộ asset 3D tỷ lệ 1:1
start assets-3d\preview.html
```

### 3. Cài môi trường Python & chạy lại toàn bộ chuỗi build / test

Yêu cầu **Python 3.11+**:

```powershell
pip install numpy openpyxl pillow matplotlib python-pptx ruff playwright
playwright install chromium
```

```powershell
# 1. Chuẩn hóa BOM từ "Dữ liệu mô phỏng 4 line 1 (2).xlsx" -> phan-tich\cleaned_bom_4lines.xlsx
python -X utf8 phan-tich\audit_and_build.py
python -X utf8 phan-tich\build_html_v2.py

# 2. Chạy toàn bộ mô phỏng DES (~10 phút trên 6 nhân; dùng --refresh-init-and-traces ~1 phút nếu chỉ làm mới Q5 tồn đầu N1 & 7 trace 5 ngày)
python -X utf8 mo-phong-des\des_engine.py

# 3. Đóng gói lại trình xem song ngữ mo-phong-des\replay_des_4lines.html
python -X utf8 mo-phong-des\build_replay.py

# 4. Sinh đồng thời cả 2 bộ slide 10 trang tiếng Việt & tiếng Nhật
python -X utf8 phan-tich\build_ppt_sep.py

# 5. Chạy toàn bộ 26 bài test tự động (12 test DES + 14 test BOM/HTML v2) & kiểm tra lint
python -X utf8 -m unittest discover -s mo-phong-des -p "test_*.py" -v
python -X utf8 -m unittest discover -s phan-tich -p "test_*.py" -v
python -X utf8 -m ruff check --select F,E9 mo-phong-des\des_engine.py mo-phong-des\build_replay.py mo-phong-des\test_des_engine.py phan-tich\build_ppt_sep.py
```

---

## Tóm tắt kết quả DES v4.0 (`mo-phong-des/des_summary.txt`)

Cấu hình chạy: **5 ngày làm việc liên tiếp (`Ngày 1 (T2)` → `Ngày 5 (T6)`) = `136.850 s` thời gian chạy máy** (`5 × 238 × 115 s`, đồng hồ thực tế `07:45–17:15` với 3 khung nghỉ `10:00–10:10`, trưa `11:30–12:30`, `15:00–15:10` mà **line và xe cùng tạm dừng đồng bộ** theo xác nhận khách hàng) × **5 random seeds (`11, 22, 33, 44, 55`)**, mô phỏng trực tiếp trên **mạng 214 ô `ControlPoint` (~2,0 m, sức chứa 1 xe/ô, khoảng cách tối thiểu `1,960 m`)** khớp 1:1 `Total layout.2` và mặt bằng kho AMS dọc PTHTCT, bảo toàn chính xác 6 trạng thái FlexSim (`maxStateErr = 0,0 s`, `sameProcViol = 0`, `UT_stops = 2.708`) và đạt **`0` va chạm / `0` vượt xe** khi quét toàn bộ trace 5 ngày trên cả 7 kịch bản (kèm theo dõi tồn kho trực tiếp 488 mã, tia gọi xe 2D/3D và biểu đồ răng cưa).

### 1. Kiểm tra file nguồn duy nhất `Dữ liệu mô phỏng 4 line 1 (2).xlsx`

- SHA-256: `954482a84ecc1325` (`2.465.203 B`), `0` lỗi công thức `#`, `0` link ngoài / `VLOOKUP`, `0` mã trùng cờ `CTU+AGV`, `0` lỗi chính tả `SDT19`, mở khóa `Print_Area` trên `Total layout.1` / `Total layout.2`.
- Quãng đường trung bình theo tải thùng: `CTU = 314,20 m` (`754,1 s`), `AGV = 245,04 m` (`588,1 s`), `AMM = 332,93 m` (`799,0 s`).
- Mức sàn tính tay (100% bận, chưa tính chờ/tắc): `ACR = 6,41`, `CTU = 15,34`, `AGV = 9,20` (gom `2,5 th/chuyến`) đến `10,62` (thực tế `2,10 th/chuyến`), `AMM = 0,34`.

### 2. Đối chuẩn với FlexSim 2025 (`23 mã FUSER`, `Takt = 115 s`, `Trigger = 8`)

| Kịch bản | Kết quả DES v4.0 | Tham chiếu FlexSim 2025 (`Ảnh FlexSim.xlsx`) |
| --- | --- | --- |
| `1 ACR + 1 CTU` | Dừng line tại `11.155,0 s` (`3V2ND25730 / STD15`), `9` chuyến/5 ngày, active `CTU = 64,8%`, `ACR = 18,2%` | Dừng line tại `7.047,93 s`, `CTU = 73,79%`, `ACR = 17,77%` |
| `3 ACR + 5 CTU` | `0` dừng line, `181` chuyến/5 ngày, `equiv + homeBlk`: `CTU = 84,3%`, `ACR = 69,5%` | `0` dừng line, `CTU = 77,22–83,16%`, `ACR = 64,5–67,96%` |

### 3. Các gói cấu hình 4 Line AMS tích hợp `(ACR, CTU, AGV, AMM)`

| Cấu hình | `(ACR, CTU, AGV, AMM)` | Tổng xe | Chi phí AGV mới (tham khảo) | Tỷ lệ bận `U` (`ACR/CTU/AGV/AMM`) | `Line Stop` TB (số lượt dừng) | Lưu lượng cửa cuốn |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| Đối chiếu FlexSim cũ | `(3, 5, 10, 1)` | 19 | 88.570 USD | `71,5 / 99,3 / 96,6 / 41,5%` | `113.009,0` (`5/5`) | `96,7/h` (đỉnh `106/h`) |
| Thử giữ kệ cũ (3 th CTU / 2 th AGV) | `(9, 25, 16, 2)` | 52 | 141.712 USD | `70,9 / 76,8 / 70,0 / 21,2%` | `355,2` (`5/5`) | `200,4/h` (đỉnh `226/h`) |
| **Gói A — Chỉ xuất hàng** (`Inbound 0`, `CTU 100%`) | `(9, 25, 15, 2)` | **51** | 132.855 USD | `72,5 / 79,0 / 75,3 / 21,3%` | **`0,0` (`0/5`)** | `203,6/h` (đỉnh `230/h`) |
| **Gói B — Đề xuất thực tế** (`Inbound 300`, `CTU 95%`) | `(14, 27, 16, 2)` | **59** | **141.712 USD** | `73,3 / 78,6 / 72,7 / 22,1%` | **`0,0` (`0/5`)** | `203,6/h` (đỉnh `231/h`) |
| **Gói C — Dự phòng cao** (`Inbound 516`, 2 đợt, `CTU 90%`, `AMM max 5`) | `(18, 29, 17, 2)` | **66** | 150.569 USD | `71,7 / 79,5 / 71,6 / 26,3%` | **`0,0` (`0/5`)** | `203,9/h` (đỉnh `229/h`) |

*(Đơn giá AGV tham khảo theo tài liệu PTHTCT 11/2026: `8.857 USD/xe = 5.218 USD` thân + `3.639 USD` khung 3 tầng tự động; chưa gồm `ACR`, `CTU`, `AMM`.)*

- **Phân rã `Chờ đường / kẹt` ở Gói B (59 xe — xem trực quan bằng ô tích `Chờ đường / kẹt` trong `replay_des_4lines.html`):**
  - `ACR (14 xe)`: `0,57%` (`36,4 ph/ca`: `ACR_B3_EXIT` `18,5 ph`, `ACR_B2_EXIT` `17,9 ph`, đã tách làn băng tải xuất/nhập riêng theo mặt bằng 2 băng tải dọc).
  - `CTU (27 xe)`: **`22,23%` (`2.738,6 ph/ca`)** = **`19,26%` kẹt 1 làn trên hành lang & đường nối (`2.371,5 ph`)** + **`2,98%` dừng lỗi nhỏ (`367,1 ph`)**.
  - `AGV (16 xe)`: **`12,15%` (`886,6 ph/ca`)** = **`6,83%` kẹt 1 làn trên hành lang & đường nối (`498,4 ph`)** + **`5,32%` chờ gom hàng trong cửa sổ 300 s (`388,1 ph`)**.
  - `AMM (2 xe)`: `2,71%` (`24,7 ph/ca`) — 100% chờ 1 làn trên hành lang giữa & đường về.
  - **Top điểm kẹt đường thực tế trên mạng `ControlPoint 2,0 m`:** hành lang giữa `DLP` (`889,7 ph/ca`, `24,1%` — nơi `AGV` dừng `100 s/thùng` chắn đoàn `CTU` đi tiếp sang `IMAGE`), hành lang giữa `CONVEYING` (`574,0 ph/ca`, `15,6%`), hành lang giữa `FUSER` (`472,4 ph/ca`, `12,8%`), chờ gom hàng `AGV` (`388,1 ph/ca`, `10,5%`), dừng lỗi nhỏ `CTU` (`367,1 ph/ca`, `9,9%`), trả vỏ `Oricon` tại điểm `32` (`201,8 ph/ca`, `5,5%`), đường về chung phía Nam (`173,0 ph/ca`), hành lang `IMAGE` (`155,0 ph/ca`), nhánh ra (`135,0 ph/ca`), hàng chờ sạc `CTU` (`130,9 ph/ca`), và tuyến kho ra (`91,9 ph/ca`).
  - **Cơ hội Kaizen giảm xe:** Chính cơ chế chặn cứng 1 làn sau `AGV` dừng `100 s/thùng` làm đội thêm `+4` đến `+6 CTU` và `+1 AGV` so với kịch bản có chỗ né (`v3.2`). Nếu bố trí điểm tránh cho `AGV` hoặc rút thời gian dừng thao tác `100 s` tại `DLP` và `CONVEYING`, có thể tiết kiệm ngay **`4–5 CTU` và `1 AGV`**.
- **Tăng sức chứa tại line cho 4 mã vỏ lớn là bắt buộc:** Thử giữ kệ 3 thùng CTU / 2 thùng AGV vẫn dừng **`355,2` lần trong 5 ca** (~71 lần/ca). Cần bố trí `3V2L700140`: `8–9` thùng (`CONVEYING STD6`), `3V2XC29011`: `7` thùng (`CONVEYING STD18`), `3V2ND29010`: `5–6` thùng (`CONVEYING STD11`), `3V2L712010`: `5` thùng (`DLP STD15`), cộng thêm 5 mã AGV dự phòng nâng từ 2 lên 3 thùng; 479 mã còn lại giữ nguyên.
- **Độ nhạy chính (chi tiết xem `mo-phong-des/des_summary.txt` hoặc tab `Bảng số liệu` trong `replay_des_4lines.html`):**
  - **Nhập kho dùng chung `ACR`:** `0 th/ca → 9 ACR`, `150 th/ca → 11 ACR`, `300 th/ca → 13–14 ACR` (chia Block 50:50 = `7+7` đạt `73,3%`, `0` dừng), `516 th/ca → 17–18 ACR`.
  - **Băng tải `97 s` vs `194 s` & tải phụ `HAN-CON`:** đổi `97 → 194 s` làm `CTU avg_LT` tăng `948,7 → 1.051,0 s`, không đổi số xe; tải phụ `HAN-CON` là `5,56` chuyến/ca (`+0,8%` tải `ACR`).
  - **Quy tắc gom `AGV` & vị trí sạc `A`:** xuất phát tại vòng vàng `A` sát cửa cuốn (V/W `235–263 m`), gom tối đa 3 thùng **khác công đoạn** trong `300 s`, nhận `100 s` + cấp và thu vỏ gầm bàn `100 s/thùng` cho cỡ mẻ trung bình `2,10 th/chuyến` → cần **`15–17 AGV`** (`75,4% / 70,8% / 66,6%`; bãi xa cũ cần `19 AGV`; chạy lẻ 1 thùng cần `27 AGV` và đẩy cửa cuốn lên `278,2/h`).
  - **Tỷ lệ lỗi & thời gian sạc `CTU`:** dưới tắc 1 làn sau `AGV` (`~19,3%`), độ sẵn sàng `100% → 25 CTU` (`79,2%`), `95% → 27 CTU` (`78,6%`), `90% → 29–30 CTU` (`79,1% / 76,5%`).
  - **Thao tác `AMM`:** theo điều kiện khách hàng `127 s/cellcon` kèm hành lang 1 làn, 1 `AMM` bận `42,6%` (`max 6`) / `48,1%` (`max 5`); khuyến nghị **`2 AMM`** (1 chạy + 1 dự phòng bảo trì, bận `21,3%–26,3%`).
  - **Tồn kho đầu Ngày 1 (Q5 — đối chiếu tài liệu PTHTCT `PULL供給・払い出し方式検討結果(VN)_20261109.pptx` Slide 6 *"Bố trí ban đầu"*, thử trên Gói B `59 xe`, chọn xem trực tiếp ở ô `Phương án` & tab `Tồn đầu Ngày 1 (PULL)`):**
    - `Đầu Ngày 1 = 0` (trống trơn 488 mã, ưu tiên phát đợt 1 đồng loạt lúc `07:45`): mất **`541,1 phút`** mới cấp đủ thùng đầu tiên cho cả 4 line (`FUSER 480 / CONVEYING 326 / DLP 541 / IMAGE 250 phút`), hụt `238` máy/line ở Ngày 1 (`52.059,6` lượt thiếu N1 + `1.445,2` lượt thiếu N2–N5, `488/488` mã).
    - `Đầu Ngày 1 = Sẵn 1 thùng/mã`: chạy ngay `07:45` (`0 phút` chờ), nhưng `94` mã tiêu thụ nhanh vẫn cạn thùng #1 trước khi thùng #2 kịp về (`142 / 151 / 153 / 112` máy bị thiếu ở Ngày 1, `3.438,2` lượt thiếu N1), sang Ngày 2–5 gần như ổn định (`2,4` lượt thiếu).
    - `Đầu Ngày 1 = Đủ ngưỡng PULL ổn định`: `0 phút` chờ khởi động, **`0,0` lần dừng line (`0/5` seeds)** suốt cả 5 ngày (T2–T6).

---

## Tài liệu nặng / gốc lưu ngoài GitHub (Google Drive)

Thư mục dự án trên Google Drive: https://drive.google.com/drive/folders/1_vLT_N-QY_rYSoR1lzLm-dhhGhZuIXhn

Các file dưới đây không đưa lên GitHub (đã được `.gitignore` chặn):
- Video họp FlexSim (`108,7 MB`): `Mô phỏng 4 công đoạn line AMS-20261203_093537-Meeting Recording.mp4`
- Gói tài liệu trích xuất từ NAS PTHTCT (`21,3 MB`): `tai-lieu-trich-xuat-NAS-PTHTCT_2026-12-10.zip` (map RFID, ảnh hiện trường, bản vẽ bàn `BTT1/BTT2`, slide `AGV 11.11` & `11.18`).

---

## 5 điểm cần xác nhận trước khi khóa đơn đặt hàng

1. **Sản lượng & khung giờ nhập kho dùng chung `ACR Block 2 & 3`:** chốt nhập lệch ca (`0 th/ca → 9 ACR`) hay nhập song song (`300 → 14 ACR`, `516 → 18 ACR`).
2. **Kế hoạch khắc phục lỗi `CTU`:** xử lý lỗi đọc QR / kẹt tay gắp từ mức chạy thử `27,3%` (`3/11 OK`) lên ổn định `90%–95%`.
3. **Băng tải xuất kho (`97 s` hay `194 s`) & quy tắc cắt cứng `300 s` của `AGV`.**
4. **Rà lại 3 điểm số đo thực tế trong `(2).xlsx`:** chênh lệch 2 nhánh chữ U `AGV` (`+3,4` đến `+16,3 m`), `AMM IMAGE STD18` (`159,5 / 177,3 m`), và `AMM FUSER STD11–STD18` (`348,5 → 371,9 m`).
5. **Duyệt tăng sức chứa cho 4 mã vỏ lớn (`5–9` thùng) & bổ sung báo giá `ACR`, `CTU`, `AMM`**, kèm kiểm tra hiện trường tầm với tầng 3 bàn `BVL-BTT-001-A` (`~1.404 mm` so với `1.300 mm` của `AMM`), độ rộng cửa cuốn cho 2 làn xe đi/về song song, và cơ hội bố trí điểm tránh `AGV` tại `DLP` & `CONVEYING` để giảm `4–5 CTU`.
