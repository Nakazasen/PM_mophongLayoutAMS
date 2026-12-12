# PM_mophongLayoutAMS — Kiểm toán dữ liệu, Bộ Asset 3D & Mô phỏng DES 4 Line AMS

Dự án phân tích dữ liệu cấp linh kiện, dựng bộ tài sản 3D tỷ lệ 1:1 theo hiện trường KDTVN, chạy mô phỏng sự kiện rời rạc (Discrete-Event Simulation — **DES v3.2** bằng Python theo kiểu FlexSim) và xuất báo cáo / slide thuyết trình song ngữ Việt–Nhật cho **4 dây chuyền lắp ráp chữ U độc lập xếp lưới 2×2**:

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

1. **Điểm sạc `CTU` — Vòng tròn xanh dương `C` (`AR120`, bên trái `EV`):** nằm ngay dưới cụm băng tải xuất kho AMS (`36 → 1 [lấy Oricon] → 2 → 3`). Khi `CTU` về qua cửa cuốn (`30 → 31 → 32 → 33 → 34 → 35` vượt `EV`), xe trả vỏ Oricon tại `36` rồi sạc `20 s` tại vòng xanh dương `C`. Vòng chạy `P + S`: **`280,5–334,0 m`** (trung bình theo thùng `314,20 m`).
2. **Điểm sạc `AMM` — Vòng tròn xanh lá `A` (`AZ131`, bên trái `EV`, phía dưới nhánh `CTU`):** nằm cạnh cụm `4 Cellcon Rack / HAN_C棚` (`AN131`, ngay bên trái vòng xanh lá `A`). Khi `AMM` về vượt `EV`, xe rẽ xuống nhánh dưới sạc `20 s` tại vòng xanh lá `A`, rồi rẽ trái qua `4 Cellcon Rack` để nạp hộp Cellcon và đi lên nhập tuyến ra. Vòng chạy `T + U`: **`309,3–371,9 m`** (trung bình `332,93 m`), tổng thao tác trọn gói **`127 s/cellcon`** (`điều kiện!A33`, `Data!X`).
3. **Điểm sạc `AGV` — Vòng tròn vàng `A` (`CH107`, bên phải `EV`, sát cửa cuốn `シャッタードア`, phía trên làn chính):** kẹp giữa mốc tổng vòng `250` (nhánh trên) và `237` (nhánh dưới). Khi `AGV` về qua cửa cuốn (`30 → 31 → 32` trả vỏ vào ô xanh lá → `33`), **AGV rẽ lên ngay tại điểm `33`** về thẳng vòng vàng `A` để sạc `20 s` mà không vượt `EV`, nên vòng chạy `V + W` chỉ dài **`235,0–263,3 m`** (trung bình `245,04 m`, ngắn hơn AMM `85,9 m/vòng`). Thời gian nhận hàng tại kho `100 s/thùng` (`điều kiện!A31`) + cấp và thu vỏ tại line `100 s/thùng` (`điều kiện!A32`).
4. **Thông số chung từ file `(2).xlsx` & cơ chế chạy xuyên giữa lòng line (`Detail layout`):** tốc độ chạy chuẩn **`25 m/phút`** (`0,4167 m/s`, `Total纏め!K4`), sạc pin **`20 s/vòng`** (`Data!R`), `ACR` và `CTU` chạy **1 đổi 1**, `AGV` gom tối đa **3 thùng khác công đoạn** trong cửa sổ `300 s`, `AMM` chỉ dùng khay trên (tối đa 6 `Cellcon`). Công nhân (`K1–K10` mặt Nam, `K11–K20` mặt Bắc) đứng ở 2 mặt ngoài, còn toàn bộ `CTU + AGV + AMM` chạy **1 chiều từ Tây sang Đông xuyên thẳng chính giữa lòng dây chuyền** (`FUSER → CONVEYING` và `DLP → IMAGE`, không vượt nhau), ra đầu Đông rồi dồn về 1 tuyến về duy nhất ở phía Nam.

---

## Cấu trúc thư mục (được track trên GitHub)

```text
PM_mophongLayoutAMS/
├── .gitignore                                          # Bỏ qua *.mp4, *.zip, thư mục NAS giải nén, ~$*, cache
├── README.md                                           # Tài liệu hướng dẫn này
├── Dữ liệu mô phỏng 4 line 1 (2).xlsx                  # File Excel nguồn DUY NHẤT (2026-12-11 17:19, 2.465.203 B, SHA-256: 954482a84ecc1325)
├── Ảnh FlexSim.xlsx                                    # 6 ảnh chụp mô hình 3D FlexSim 2025 (23 mã FUSER, SHA-256: fecd29d4998373c2)
├── mo-phong-des/                                       # Phase 2: Engine DES v3.2 (1:1 Total layout.2 & chặn nối tiếp xuyên line), độ nhạy & replay 2D/3D
│   ├── replay_des_4lines.html                          # Trình xem 2D/3D offline (~8,0 MB: 4 tab, đổi VI | 日本語, lọc checkbox 6 trạng thái & bảng % kẹt)
│   ├── des_engine.py                                   # Bộ mô phỏng DES v3.2 (1:1 xuyên giữa line, chặn nối tiếp, blocked_by_segment, 5 seeds × 5 ca)
│   ├── build_replay.py                                 # Script đóng gói replay_des_4lines.html từ des_report.json, des_traces.json & assets-3d/
│   ├── test_des_engine.py                              # Bộ test tự động 12 hạng mục (SHA-256, bảo toàn 6 trạng thái & blocked_by_segment, Tây→Đông, Playwright E2E)
│   ├── des_summary.txt                                 # Bảng tóm tắt kết quả DES v3.2 dạng chữ (kèm mục 10 phân rã kẹt theo đội xe & đoạn đường)
│   ├── des_report.json                                 # Toàn bộ số liệu đầu ra có cấu trúc (5 ca × 5 seeds + blocked_by_fleet / blocked_by_segment)
│   └── des_traces.json                                 # Hình học 1:1 Total layout.2 (trục EV, 3 điểm sạc C/A/A, hành lang giữa line) & trace ca 1 cho 5 kịch bản
├── phan-tich/                                          # Phase 1: Kiểm toán BOM, tham số chốt & slide thuyết trình VI/JP
│   ├── TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx      # Slide 10 trang 16:9 tiếng Việt (DES v3.2, sơ đồ xuyên giữa line + trục EV & 3 điểm sạc)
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

# 2. Chạy toàn bộ mô phỏng DES v3.2 (~4,5 phút; dùng --traces-only nếu chỉ làm mới trace & hình học ~3 giây)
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

## Tóm tắt kết quả DES v3.2 (`mo-phong-des/des_summary.txt`)

Cấu hình chạy: **5 ca làm việc liên tiếp = `136.850 s` thời gian chạy máy** (`5 × 238 × 115 s`) × **5 random seeds (`11, 22, 33, 44, 55`)**, chạy theo hình học 1:1 `Total layout.2` với chặn đường nối tiếp xuyên giữa hành lang `FUSER → CONVEYING` và `DLP → IMAGE`, bảo toàn chính xác 6 trạng thái FlexSim & `blocked_by_segment` (`maxStateErr = 0.0 s`, `sameProcViol = 0`, `UT_stops = 2.708`).

### 1. Kiểm tra file nguồn duy nhất `Dữ liệu mô phỏng 4 line 1 (2).xlsx`

- SHA-256: `954482a84ecc1325` (`2.465.203 B`), `0` lỗi công thức `#`, `0` link ngoài / `VLOOKUP`, `0` mã trùng cờ `CTU+AGV`, `0` lỗi chính tả `SDT19`, mở khóa `Print_Area` trên `Total layout.1` / `Total layout.2`.
- Quãng đường trung bình theo tải thùng: `CTU = 314,20 m` (`754,1 s`), `AGV = 245,04 m` (`588,1 s`), `AMM = 332,93 m` (`799,0 s`).
- Mức sàn tính tay (100% bận, chưa tính chờ/tắc): `ACR = 6,41`, `CTU = 15,34`, `AGV = 9,20` (gom `2,5 th/chuyến`) đến `10,62` (thực tế `2,10 th/chuyến`), `AMM = 0,34`.

### 2. Đối chuẩn với FlexSim 2025 (`23 mã FUSER`, `Takt = 115 s`, `Trigger = 8`)

| Kịch bản | Kết quả DES v3.2 | Tham chiếu FlexSim 2025 (`Ảnh FlexSim.xlsx`) |
| --- | --- | --- |
| `1 ACR + 1 CTU` | Dừng line tại `11.155,0 s` (`3V2ND25730 / STD15`), `9` chuyến/5 ngày, active `CTU = 64,8%`, `ACR = 18,2%` | Dừng line tại `7.047,93 s`, `CTU = 73,79%`, `ACR = 17,77%` |
| `3 ACR + 5 CTU` | `0` dừng line, `181` chuyến/5 ngày, `equiv + homeBlk`: `CTU = 84,3%`, `ACR = 69,4%` | `0` dừng line, `CTU = 77,22–83,16%`, `ACR = 64,5–67,96%` |

### 3. Các gói cấu hình 4 Line AMS tích hợp `(ACR, CTU, AGV, AMM)`

| Cấu hình | `(ACR, CTU, AGV, AMM)` | Tổng xe | Chi phí AGV mới (tham khảo) | Tỷ lệ bận `U` (`ACR/CTU/AGV/AMM`) | `Line Stop` TB (số lượt dừng) | Lưu lượng cửa cuốn |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| Đối chiếu FlexSim cũ | `(3, 5, 10, 1)` | 19 | 88.570 USD | `79,3 / 99,3 / 96,5 / 40,6%` | `101.048,4` (`5/5`) | `102,4/h` (đỉnh `110/h`) |
| Thử giữ kệ cũ (3 th CTU / 2 th AGV) | `(9, 21, 15, 2)` | 47 | 132.855 USD | `71,9 / 77,2 / 73,2 / 21,0%` | `257,0` (`5/5`) | `202,0/h` (đỉnh `227/h`) |
| **Gói A — Chỉ xuất hàng** (`Inbound 0`, `CTU 100%`) | `(9, 21, 14, 2)` | **46** | 123.998 USD | `72,5 / 78,0 / 79,0 / 21,0%` | **`0,0` (`0/5`)** | `203,5/h` (đỉnh `228/h`) |
| **Gói B — Đề xuất thực tế** (`Inbound 300`, `CTU 95%`) | `(14, 22, 15, 2)` | **53** | **132.855 USD** | `76,9 / 77,9 / 74,1 / 21,1%` | **`0,0` (`0/5`)** | `203,8/h` (đỉnh `229/h`) |
| **Gói C — Dự phòng cao** (`Inbound 516`, 2 đợt, `CTU 90%`, `AMM max 5`) | `(18, 23, 16, 2)` | **59** | 141.712 USD | `75,4 / 78,0 / 69,7 / 23,2%` | **`0,0` (`0/5`)** | `204,1/h` (đỉnh `229/h`) |

*(Đơn giá AGV tham khảo theo tài liệu PTHTCT 11/2026: `8.857 USD/xe = 5.218 USD` thân + `3.639 USD` khung 3 tầng tự động; chưa gồm `ACR`, `CTU`, `AMM`.)*

- **Phân rã `Chờ đường / kẹt` ở Gói B (53 xe — xem trực quan bằng ô tích `Chờ đường / kẹt` trong `replay_des_4lines.html`):**
  - `ACR (14 xe)`: `4,14%` (`264,3 ph/ca`) — 100% chờ lối ra kho Block 2 (`133,7 ph`) & Block 3 (`130,7 ph`).
  - `CTU (22 xe)`: `8,64%` (`867,3 ph/ca`) = **`5,18%` kẹt hành lang/đường (`519,9 ph`)** + **`3,46%` xử lý lỗi nhỏ (`347,4 ph`)**.
  - `AGV (15 xe)`: `8,46%` (`579,0 ph/ca`) = **`2,80%` kẹt hành lang/đường (`191,5 ph`)** + **`5,66%` chờ gom hàng trong cửa sổ 300 s (`387,5 ph`)**.
  - `AMM (2 xe)`: `1,90%` (`17,4 ph/ca`) — 100% chờ nối tiếp trên hành lang giữa & đường về.
  - **Top điểm kẹt đường thực tế trên mặt bằng:** hành lang giữa `CONVEYING` (`198,1 ph/ca`, `11,5%`), hành lang giữa `FUSER` (`184,1 ph/ca`, `10,6%`), lối ra kho `Block 2/3` (`264,4 ph/ca`, `15,3%`), đường về chung phía Nam (`117,4 ph/ca`, `6,8%`), hành lang giữa `IMAGE` (`77,6 ph`) & `DLP` (`66,5 ph`), cửa cuốn ra/về (`34,6 ph/ca`, `2,0%`).
- **Tăng sức chứa tại line cho 4 mã vỏ lớn là bắt buộc:** Thử giữ kệ 3 thùng CTU / 2 thùng AGV vẫn dừng **`257,0` lần trong 5 ca** (~51 lần/ca). Cần bố trí `3V2L700140`: `7–8` thùng (`CONVEYING STD6`), `3V2XC29011`: `6` thùng (`CONVEYING STD18`), `3V2ND29010`: `5` thùng (`CONVEYING STD11`), `3V2L712010`: `4` thùng (`DLP STD15`), cộng thêm 5 mã AGV dự phòng nâng từ 2 lên 3 thùng; 479 mã còn lại giữ nguyên.
- **Độ nhạy chính (chi tiết xem `mo-phong-des/des_summary.txt` hoặc tab `Bảng số liệu` trong `replay_des_4lines.html`):**
  - **Nhập kho dùng chung `ACR`:** `0 th/ca → 9 ACR`, `150 th/ca → 11 ACR`, `300 th/ca → 13–14 ACR` (chia Block 50:50 = `7+7` đạt `76,8%`, `0` dừng), `516 th/ca → 17–18 ACR`.
  - **Băng tải `97 s` vs `194 s` & tải phụ `HAN-CON`:** đổi `97 → 194 s` làm `CTU avg_LT` tăng `857 → 954 s`, không đổi số xe; tải phụ `HAN-CON` là `5,56` chuyến/ca (`+0,8%` tải `ACR`).
  - **Quy tắc gom `AGV` & vị trí sạc `A`:** xuất phát tại vòng vàng `A` sát cửa cuốn (V/W `235–263 m`), gom tối đa 3 thùng **khác công đoạn** trong `300 s`, nhận `100 s` + cấp và thu vỏ gầm bàn `100 s/thùng` cho cỡ mẻ trung bình `2,10 th/chuyến` → cần **`14–16 AGV`** (`78,9% / 73,9% / 69,7%`; bãi xa cũ cần `18 AGV`; chạy lẻ 1 thùng cần `25 AGV` và đẩy cửa cuốn lên `278,5/h`).
  - **Tỷ lệ lỗi & thời gian sạc `CTU`:** do kẹt nối tiếp hành lang giữa (`~5,2%`), độ sẵn sàng `100% → 21 CTU` (`78,1%`, 20 CTU lên `81,9%`), `95% → 22 CTU` (`77,9%`), `90% → 23–24 CTU`, `85% → 25 CTU`.
  - **Thao tác `AMM`:** theo điều kiện khách hàng `127 s/cellcon` kèm hành lang chung, 1 `AMM` bận `41,8%` (`max 6`); khuyến nghị **`2 AMM`** (1 chạy + 1 dự phòng bảo trì, bận `21,0%–23,2%`).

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
5. **Duyệt tăng sức chứa cho 4 mã vỏ lớn & bổ sung báo giá `ACR`, `CTU`, `AMM`**, kèm kiểm tra hiện trường tầm với tầng 3 bàn `BVL-BTT-001-A` (`~1.404 mm` so với `1.300 mm` của `AMM`), độ rộng cửa cuốn cho 2 làn xe đi/về song song, và nhánh rẽ tại khu chờ `CTU` (tránh xếp hàng nối đuôi).
