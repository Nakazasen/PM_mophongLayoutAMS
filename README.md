# PM_mophongLayoutAMS — Kiểm toán dữ liệu, Bộ Asset 3D & Mô phỏng DES 4 Line AMS

Dự án phân tích dữ liệu cấp linh kiện, dựng bộ tài sản 3D tỷ lệ 1:1 theo hiện trường KDTVN, chạy mô phỏng sự kiện rời rạc (Discrete-Event Simulation — **DES v3.0** bằng Python theo kiểu FlexSim) và xuất báo cáo / slide trình bày cho **4 dây chuyền lắp ráp chữ U độc lập xếp lưới 2×2**:

- **Nhánh trên:** `FUSER` (127 mã · 196,77 thùng/ngày) → `CONVEYING ASSY` (139 mã · 353,23 thùng/ngày)
- **Nhánh dưới:** `DLP` (125 mã · 418,36 thùng/ngày) → `IMAGE` (97 mã · 126,71 thùng/ngày)
- **Quy mô chuẩn:** 20 nhân công/line (tổng **80 người**), 20 giá `STD`/line (tổng **80 cụm giá**), `Takt = 115 s`, sản lượng **238 cụm/ca 7,6 giờ** (`27.370 s`), 19,5 m × 5,2 m mỗi line.
- **Tổng tải BOM sau làm sạch (khớp 100% `Total纏め`):** **488 mã** · **1.095,07 thùng/ngày**:
  - `CTU` (`Oricon/Hancon`): **189 mã** · `516,27 thùng/ngày` (`67,93 thùng/giờ`)
  - `AMM` (`Cellcon`): **75 mã** · `35,01 thùng/ngày` (`4,61 thùng/giờ`)
  - `AGV` (`非Oricon`): **224 mã** · `543,79 thùng/ngày` (`71,55 thùng/giờ`)

> **Trạng thái hiện tại (cập nhật 2026-12-11 17:19):** File Excel nguồn trên repo đã được thay bằng bản mới đã làm sạch **`Dữ liệu mô phỏng 4 line 1 (2).xlsx`** (`2.465.203 B`, SHA-256 `954482a84ecc1325`, có thêm cột quãng đường AGV `V, W`, `0` link ngoài).
>
> **CẦN CẬP NHẬT LẠI MÔ PHỎNG THEO FILE MỚI:** Các file đầu ra đang lưu trên repo (`phan-tich/cleaned_bom_4lines.xlsx`, `mo-phong-des/des_report.json`, `des_traces.json`, `des_summary.txt`, `replay_des_4lines.html`, `ban-do-lien-ket-v2.html` và **bộ slide 10 trang VI/JP**) **hiện vẫn đang dùng số liệu chạy từ bản `(1).xlsx` cũ (`2026-12-09`)**, lúc chưa có quãng đường đo riêng cho AGV (đang mượn tạm vòng AMM `309–372 m`). Xem mục **Việc cần làm ngay ở máy sau** cuối file trước khi gửi báo cáo mới.

---

## Cấu trúc thư mục (được track trên GitHub)

```text
PM_mophongLayoutAMS/
├── .gitignore                                       # Bỏ qua *.mp4, *.zip, thư mục NAS giải nén, *.local-backup-*.xlsx, ~$*, cache
├── README.md                                        # Tài liệu hướng dẫn này
├── Dữ liệu mô phỏng 4 line 1 (2).xlsx               # File Excel nguồn MỚI NHẤT (2026-12-11 17:19, 2.465.203 B, SHA-256: 954482a84ecc1325, đã có cột AGV V/W)
├── Ảnh FlexSim.xlsx                                 # 6 ảnh chụp mô hình 3D FlexSim 2025 (23 mã FUSER, SHA-256: fecd29d4998373c2...)
├── mo-phong-des/                                    # Phase 2: Engine DES v3.0, kết quả độ nhạy & replay 2D/3D offline (chưa chạy lại theo bản (2))
│   ├── replay_des_4lines.html                       # Trình xem 2D/3D offline tự chứa (~7,2 MiB: đã Việt hóa + tab Hướng dẫn dùng)
│   ├── des_engine.py                                # Bộ mô phỏng DES v3.0 (Excel diff, đối chuẩn FUSER-23, quét lưới & độ nhạy, xuất trace)
│   ├── build_replay.py                              # Script đóng gói replay_des_4lines.html từ des_report.json, des_traces.json & assets-3d/
│   ├── test_des_engine.py                           # Bộ test tự động 11 hạng mục (bảo toàn 6 trạng thái, luật khóa, đơn điệu, Playwright E2E)
│   ├── des_summary.txt                              # Bảng tóm tắt kết quả DES v3.0 dạng chữ (dễ đọc nhanh / copy)
│   ├── des_report.json                              # Toàn bộ số liệu đầu ra có cấu trúc (5 ca × 5 seeds)
│   └── des_traces.json                              # Hình học layout & trace ca 1 cho 5 kịch bản trong replay
├── phan-tich/                                       # Phase 1: Kiểm toán BOM, tham số chốt & slide trình bày
│   ├── TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx   # Slide 10 trang 16:9 tiếng Việt (chưa cập nhật số theo bản Excel (2))
│   ├── TinhtoanthietbiCTU_AMM_AGV-4 line AMS - JP.pptx # Slide 10 trang 16:9 tiếng Nhật (chưa cập nhật số theo bản Excel (2))
│   ├── build_ppt_sep.py                             # Script sinh file slide .pptx từ des_report.json, cleaned_bom_4lines.xlsx & ảnh 3D
│   ├── ban-do-lien-ket-v2.html                      # Báo cáo kiểm toán đầy đủ (tự chứa ảnh/SVG, 19 trang A4)
│   ├── ban-do-lien-ket.html                         # Bản v1 cũ (giữ nguyên để đối chiếu)
│   ├── cleaned_bom_4lines.xlsx                      # BOM 6 sheet đã làm sạch (7.336/7.336 cache, 0 link ngoài)
│   ├── tham-so-nghiep-vu-chot.md                    # Bộ tham số thực tế chốt từ tài liệu đào tạo PTHTCT (2026-12-10)
│   ├── tham-so-nghiep-vu-chot.json                  # Phiên bản JSON cho des_engine.py đọc trực tiếp
│   ├── audit_and_build.py                           # Script kiểm toán & xuất cleaned_bom_4lines.xlsx
│   ├── build_html_v2.py                             # Script sinh báo cáo HTML v2
│   ├── test_verification.py                         # Bộ test kiểm chứng Phase 1 (14 hạng mục — xem mục Lưu ý bên dưới)
│   ├── verification_report.json                     # Kết quả số liệu Phase 1 đã kiểm chứng
│   └── verification_output.txt                      # Log chạy kiểm chứng Phase 1
└── assets-3d/                                       # Bộ tài sản 3D/2D tỷ lệ 1:1
    ├── preview.html                                 # Trình xem 3D/2D Three.js offline (nhúng sẵn 12 .glb + cụm trạm 1:1)
    ├── preview_sheet.png                            # Ảnh tổng hợp 4 xe (ACR #42, CTU #128, AMM, AGV 3 tầng)
    ├── preview_env_sheet.png                        # Ảnh tổng hợp 5 thiết bị xưởng + cụm trạm tỷ lệ 1:1
    ├── generate_assets.py                           # Bộ sinh glTF 2.0 thuần Python (chỉ cần numpy + stdlib)
    ├── manifest.json                                # Danh mục kích thước, node chuyển động, SHA-256, nguồn CAD
    ├── acr.glb / ctu.glb / amm.glb / agv.glb
    ├── oricon_box.glb / cellcon_box.glb / non_oricon_carton.glb
    ├── workbench_3tier.glb / std_rack.glb / ams_rack_5tier.glb / conveyor_seg.glb / han_c_rack.glb
    ├── svg/                                         # 4 icon top-down 2D (acr, ctu, amm, agv)
    └── lib/                                         # three.min.js & OrbitControls.js dùng offline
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

Có thể nhấp đúp trực tiếp file trong File Explorer **hoặc** chạy lệnh sau trong PowerShell tại thư mục gốc `PM_mophongLayoutAMS` *(lưu ý: `start` là lệnh mở file của PowerShell/CMD, không phải một phần của tên file)*:

```powershell
# 1. Trình phát lại DES 2D/3D offline + biểu đồ Gantt + 6 bảng độ nhạy
start mo-phong-des\replay_des_4lines.html

# 2. Slide 10 trang báo cáo phương án (bản VI; thêm " - JP" trước .pptx cho bản tiếng Nhật)
start "phan-tich\TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx"

# 3. Báo cáo kiểm toán BOM & nghiệp vụ HTML v2
start phan-tich\ban-do-lien-ket-v2.html

# 4. Trình xem riêng bộ asset 3D 1:1
start assets-3d\preview.html
```

*(Trong `replay_des_4lines.html`, có 3 tab chính: `3D Workshop`, `2D Top-Down` và `Độ nhạy & Báo cáo`. Nếu máy không bật WebGL ở tab 3D, bấm nút `Mở 2D Top-Down` để xem sơ đồ phẳng.)*

### 3. Cài môi trường Python (chỉ cần khi muốn chạy lại mô phỏng / build lại file / chạy test)

Yêu cầu **Python 3.11+** (trên Windows dùng `py -X utf8` nếu lệnh `python` bị trỏ về alias của Microsoft Store):

```powershell
# Chạy lại DES v3.0, xuất replay HTML và sinh bộ asset 3D
pip install numpy openpyxl pillow

# Bổ sung nếu muốn sinh lại slide "phan-tich\TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx"
pip install matplotlib python-pptx

# Tùy chọn nếu muốn kiểm tra lint và chạy E2E headless browser
pip install ruff playwright
playwright install chromium
```

*(Tùy chọn: cài sẵn `node` nếu muốn `test_des_engine.py` chạy thêm bước `node --check` kiểm tra cú pháp `<script>` nhúng trong HTML.)*

### 4. Các lệnh build & kiểm thử thường dùng

```powershell
# Chạy lại toàn bộ mô phỏng DES v3.0 (~2 phút; xuất des_report.json, des_traces.json, des_summary.txt)
py -X utf8 mo-phong-des\des_engine.py

# Đóng gói lại trình xem offline mo-phong-des\replay_des_4lines.html
py -X utf8 mo-phong-des\build_replay.py

# Chạy bộ test tự động DES v3.0 (11 hạng mục)
py -X utf8 -m unittest discover -s mo-phong-des -p "test_*.py" -v

# Kiểm tra lint Python bằng ruff
py -X utf8 -m ruff check mo-phong-des\des_engine.py mo-phong-des\build_replay.py mo-phong-des\test_des_engine.py

# Sinh lại slide 10 trang (.pptx) sau khi cập nhật des_report.json
py -X utf8 phan-tich\build_ppt_sep.py

# Xuất lại toàn bộ 12 .glb + 4 .svg + manifest.json + preview.html
py -X utf8 assets-3d\generate_assets.py
```

### 5. Lưu ý kỹ thuật khi chạy test trên máy mới

- **Chuyển sang file Excel nguồn mới `Dữ liệu mô phỏng 4 line 1 (2).xlsx` (`2026-12-11 17:19`, SHA-256 `954482a84ecc1325`):** Bản này thay thế `Dữ liệu mô phỏng 4 line 1 (1).xlsx` (cũ `2026-12-09`, SHA-256 `27bc36e95f299bcf` — vẫn lấy lại được từ lịch sử Git tại commit `a6c8f6a`). Cấu trúc cột sheet `Data` đã đổi sang: `L–S` (CTU và sạc `R = 20 s`), `T–U` (khoảng cách AMM đi/về, m), `V–W` (khoảng cách AGV đi/về, m), `X` (thời gian thao tác AMM `127 s` cho `75/75` mã). Các script/test hiện tại (`phan-tich/audit_and_build.py`, `phan-tich/build_html_v2.py`, `mo-phong-des/des_engine.py`, `mo-phong-des/test_des_engine.py`, `phan-tich/test_verification.py`) **vẫn đang trỏ tên file và hash của bản `(1).xlsx` cũ**, nên cần cập nhật đường dẫn, ánh xạ cột và SHA-256 trước khi chạy lại.
- **Chạy lại `des_engine.py` khi chưa tải bản Excel gốc `2026-12-03`:** `des_engine.py` vẫn chạy bình thường mà không cần file backup, nhưng mục `excel_diff.compared` trong `des_report.json` mới ghi đè sẽ chuyển thành `false` (khiến bài test `test_excel_diff_only_sdt19` thất bại). Bản `des_report.json` đang commit sẵn trên GitHub đã có kết quả so sánh `compared: true` giữa `2026-12-03` và `2026-12-09`.
- **Bộ test cũ `phan-tich\test_verification.py` (Phase 1):** Đang giữ hash cũ `60e2ba1b8f9af17e` và gọi trực tiếp `p.chromium.launch(headless=True)` (cần khớp đúng revision Chromium mà Playwright đang trỏ tới). Dùng `mo-phong-des\test_des_engine.py` sau khi cập nhật hash/schema mới để kiểm chứng nhánh DES.

---

## Tóm tắt kết quả DES v3.0 (`mo-phong-des/des_summary.txt`)

> **Lưu ý:** Toàn bộ số liệu dưới đây được chạy từ bản Excel cũ `2026-12-09` (quãng đường AGV tạm mượn vòng AMM `309–372 m`). Chưa chạy lại với quãng đường AGV đo riêng trong `Dữ liệu mô phỏng 4 line 1 (2).xlsx` (`235,0–263,3 m/vòng`, ngắn hơn đáng kể nên số xe AGV tối thiểu nhiều khả năng sẽ giảm).

Cấu hình chạy: **5 ca làm việc liên tiếp = `136.850 s` thời gian chạy máy** (`5 × 238 × 115 s`, tương ứng span lịch `381.600 s` trong FlexSim 2025) × **5 random seeds (`11, 22, 33, 44, 55`)**, thời gian chạy tham chiếu `112,29 s`, bảo toàn chính xác 6 trạng thái FlexSim (`maxStateErr = 0.0 s`, `sameProcViol = 0`).

### 1. So sánh Excel nguồn `2026-12-03` vs `2026-12-09 10:55` (đã chốt)

- Bản cũ `2026-12-03`: SHA-256 `b4618605d65e0059...` (`2.533.746 B`)
- Bản mới `2026-12-09 10:55`: SHA-256 `27bc36e95f299bcf...` (`2.539.390 B`)
- **Kết luận:** Khác biệt dữ liệu duy nhất trên toàn bộ 6 sheet (cả công thức lẫn giá trị cached) là **8 ô `Data!K253:K260`** sửa lỗi chính tả `SDT19 → STD19`. **0 dòng BOM / khoảng cách thay đổi**; `phan-tich/cleaned_bom_4lines.xlsx` giữ nguyên hiệu lực.

### 2. Đối chuẩn với FlexSim 2025 (`23 mã FUSER`, `Takt = 115 s`, `Trigger = 8`)

| Kịch bản | Kết quả DES v3.0 | Tham chiếu FlexSim 2025 (`Ảnh FlexSim.xlsx`) |
| --- | --- | --- |
| `1 ACR + 1 CTU` | Dừng line tại `11.155,0 s` (`3V2ND25730 / STD15`), `9` chuyến/5 ngày, active `CTU = 64,8%`, `ACR = 18,2%` | Dừng line tại `7.047,93 s`, `CTU = 73,79%`, `ACR = 17,77%` |
| `3 ACR + 5 CTU` | `0` dừng line, `181` chuyến/5 ngày, `equiv + homeBlk`: `CTU = 84,3%`, `ACR = 69,4%` | `0` dừng line, `CTU = 77,22–83,16%`, `ACR = 64,5–67,96%` |

*(Ghi chú: chênh lệch thời điểm dừng ở kịch bản `1×1` do không có file nguồn nhị phân `.fsm` chứa chi tiết Process Flow nội bộ.)*

### 3. Các gói cấu hình 4 Line AMS tích hợp `(ACR, CTU, AGV, AMM)`

| Cấu hình | `(ACR, CTU, AGV, AMM)` | Tổng xe | CAPEX AGV | Hiệu suất `U` (`ACR/CTU/AGV/AMM`) | `Line Stop` TB (số seed dừng) | Lưu lượng cửa cuốn |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| Đối chiếu FlexSim cũ | `(3, 5, 10, 1)` | 19 | 88.570 USD | `81,6 / 99,3 / 98,2 / 45,8%` | `97.687,4` (`5/5`) | `100,1/h` (đỉnh `109/h`) |
| Stress test kệ cứng (3-thùng CTU / 2-thùng AGV) | `(9, 20, 18, 2)` | 49 | 159.426 USD | `72,6 / 77,0 / 64,5 / 22,9%` | `166,2` (`5/5`) | `203,3/h` (đỉnh `229/h`) |
| **Gói A — Tối thiểu Outbound** (`Inbound 0`, `CTU A = 100%`, `XYZ 30 s`) | `(9, 20, 16, 2)` | **47** | 141.712 USD | `72,5 / 76,8 / 73,4 / 22,9%` | **`0,0` (`0/5`)** | `203,8/h` (đỉnh `229/h`) |
| **Gói B — Khuyến nghị thực tế** (`Inbound 300`, `CTU A = 95%`, `XYZ 30 s`) | `(14, 21, 16, 2)` | **53** | 141.712 USD | `76,9 / 76,7 / 73,4 / 22,9%` | **`0,0` (`0/5`)** | `203,8/h` (đỉnh `229/h`) |
| **Gói C — Bền vững 1:1** (`Inbound 516`, 2 sóng, `CTU A = 90%`, `XYZ 45 s`, `AMM max 5`) | `(18, 23, 18, 2)` | **61** | 159.426 USD | `75,4 / 73,6 / 68,6 / 27,7%` | **`0,0` (`0/5`)** | `204,1/h` (đỉnh `229/h`) |

- **Buffer động cạnh line là bắt buộc:** Stress test kệ cứng vẫn dừng `166,2` lần/5 ngày; các mã tiêu thụ cao cần sức chứa đệm `3V2L700140`: `7–8` thùng, `3V2XC29011`: `6` thùng, `3V2ND29010`: `5` thùng, `3V2L712010`: `4` thùng.
- **Độ nhạy chính (chi tiết xem `mo-phong-des/des_summary.txt` hoặc tab `Độ nhạy & Báo cáo`):**
  - `Q1 (ACR Inbound)`: `0 → 9`, `150 → 11`, `300 → 13–14` (chia Block 50:50 = `7+7` vẫn đạt `76,8%`, `0` dừng), `516 → 17–18` ACR.
  - `Q2 (Băng tải 97 s vs 194 s & HAN-CON)`: tăng `97 → 194 s` làm `CTU avg_LT` tăng `807,2 → 909,5 s` (`p95`: `888,4 → 992,4 s`), không làm tăng số xe nhưng cần nâng điểm đặt hàng lại (ROP); tải phụ `HAN-CON` là `5,56` chuyến/ca (`+0,8%` tải `ACR`).
  - `Q3 (AGV)`: khóa luật gom tối đa 3 thùng **khác công đoạn** + cắt cứng `300 s` + tách điểm dừng trả vỏ `Under Table` giảm cỡ mẻ trung bình `2,67 → 2,10` (`203,8/h` lượt cửa cuốn, vẫn giảm `26,8%` so với chạy lẻ 1 thùng cần `28 AGV` / `278,4/h`). Đặt bãi `AGV A` (`−80 m/vòng`) giảm tải `16 AGV` từ `73,4% → 64,7%`.
  - `Q4 (CTU Availability & sạc RFID)`: sạc `10 s / 20 s / 30 s` ứng với tải `78,9% / 79,9% / 80,8%` ở `19 CTU`. Độ sẵn sàng `100% → 19–20`, `98% → 20`, `95% → 21`, `90% → 22–23`, `85% → 25` CTU.
  - `AMM (60/60/60 s & HAN_C棚)`: 1 `AMM` đáp ứng ở `45,8%` (`49,7%` nếu `max = 5` chừa 1 slot đổi; `51,5%` nếu mở nắp mỗi điểm dừng; `38,6%` nếu `HAN-CON` đã gom sẵn); khuyến nghị `2 AMM` dự phòng `N+1`. Tồn tối thiểu `HAN_C棚` giữ ở `34–35/36` thùng.

---

## Tài liệu nặng / gốc lưu ngoài GitHub (Google Drive)

Thư mục dự án trên Google Drive: https://drive.google.com/drive/folders/1_vLT_N-QY_rYSoR1lzLm-dhhGhZuIXhn

Các file dưới đây **không đưa lên GitHub** (đã được `.gitignore` chặn ở máy cục bộ); chỉ cần tải về khi cần đối chiếu tư liệu gốc:

- **Video họp FlexSim (`108,7 MB`, vượt trần 100 MB của GitHub):** `Mô phỏng 4 công đoạn line AMS-20261203_093537-Meeting Recording.mp4`
- **File Excel bản gốc `2026-12-03` (`2.533.746 B`):** giữ nguyên bản đầu trong thư mục cha trên Drive (nếu đặt vào thư mục repo để chạy lại `excel_diff`, đổi tên thành `Dữ liệu mô phỏng 4 line 1 (1).local-backup-20261204.xlsx`).
- **Thư mục `assets-3d/`:** bản đầy đủ 23 file rời + file nén 1-click `assets-3d_PM_mophongLayoutAMS_2026-12-10.zip` (`2,57 MB`).
- **Gói tài liệu trích xuất từ NAS PTHTCT (dùng đối chiếu khi không có mạng nội bộ):** `tai-lieu-trich-xuat-NAS-PTHTCT_2026-12-10.zip` (`21.264.734 B`, giải nén thành thư mục `tai-lieu-trich-xuat-NAS-PTHTCT_2026-12-10/` gồm 155 file: 12 course RFID `Atlas_Course_01..12.csv`, 11 course `C1J_Course_01..12.csv`, ảnh chụp hiện trường `ACR #42` / `CTU #128` / `Oricon`, ảnh CAD bàn thao tác `BTT1/BTT2`, contact sheet slide `AGV 11.11` & `11.18`, kích thước thùng và bản trích text tài liệu nghiệp vụ).

> **Chia sẻ cho người không dùng GitHub:** Nếu cần gửi link trực tiếp cho đồng nghiệp xem không cần `git pull`, upload bản mới nhất của `phan-tich/TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx` và/hoặc `mo-phong-des/replay_des_4lines.html` lên thư mục Google Drive ở trên (không tạo GitHub Release cho file đóng gói/chia sẻ).

---

## Tóm tắt nhanh các ràng buộc đã chốt (chi tiết xem `phan-tich/tham-so-nghiep-vu-chot.md`)

- **Không sửa đè** file nguồn gốc (`Dữ liệu mô phỏng 4 line 1 (2).xlsx`, `Ảnh FlexSim.xlsx`, `phan-tich/ban-do-lien-ket.html`).
- **`ACR`:** tỉ lệ **1–1** (1 thùng `Oricon`/chuyến), **kiêm luôn nhập kho (`Inbound`)** từ `Oricon Gate` → `T_PARTS_RECEIVE`.
- **`CTU`:** tỉ lệ **1–1** (bỏ kịch bản gom 4–6 thùng), cấp đầy + thu vỏ **đồng thời tại cùng 1 `STD`**. Tốc độ bấm giờ thực tế: thẳng `0,500 m/s` (`30 m/phút`), cua `0,164 m/s` (`9,87 m/phút`), TB tuyến `0,428–0,442 m/s`. Lệnh sạc trên map RFID: `E1,30,RD,3` (`30 s` tại địa chỉ `73`, Excel ghi `20 s`). Chạy thử thực tế: `3/11 OK (27,3%) · 8/11 NG (72,7%)`.
- **`AGV` 3 tầng tự động:** kích thước `≤ 1.600 × 800 × 2.200 mm`, tải `~80 kg`, 3 tầng (`400 / 600 / 600 mm`) + thang nâng 3 trục X–Y–Z (`8.857 USD/xe`). **Gom tối đa 3 thùng cho các công đoạn khác nhau; cùng 1 công đoạn chỉ đi 1 thùng/chuyến.** Trình tự: cấp đầy trước (`STD`) → chạy sang điểm dừng khác thu vỏ (**chỉ trả vỏ ở gầm bàn `Under Table`**).
- **`AMM` (`Atlas Slim`):** không đi lùi mặc định, khe docking `30 mm`, tải tối đa **`3,5 kg`** (sau khi trừ tay gắp `1 kg` và camera `0,5 kg`), camera đơn sắc không AI (đọc QR phân loại nhựa `P` / kim loại `S`). Khay trên chứa 1 `HAN-CON` (**tối đa 6 `Cellcon`**, gom động theo deadline); **khay dưới hiện chưa vận hành**. Thời gian thao tác KDC dự kiến: mở nắp `60 s` + cấp 1 `Cellcon` `60 s` + thu 1 vỏ `60 s` (thu vỏ trước → cấp đầy sau tại `On Table`).
- **Quy ước 3D:** 1 unit = 1 m, `+Y` hướng lên, `+Z` hướng tiến, mặt sàn `y = 0`. Các file `.fsl` FlexSim 25.0 không chứa mesh 3D nhúng nên dùng trực tiếp bộ 12 `.glb` trong `assets-3d/`.

---

## 4 điểm nghiệp vụ còn mở cần PTHTCT chốt

1. **Sản lượng nhập kho `Inbound` dùng chung `ACR Block 2 & 3`:** số thùng `Oricon`/ca và quy luật về kho (rải đều hay dồn 2 sóng cao điểm).
2. **Thời gian băng tải `97 s` trong Excel:** là 1 chiều (`97 s`) hay cả đi lẫn về (`194 s`) để chốt mức tồn đặt hàng lại (ROP).
3. **Cửa sổ gom `AGV` (`300 s`):** xác nhận cắt cứng từ yêu cầu đầu tiên hay gia hạn thêm khi có thùng mới khác công đoạn, cùng dwell time thực tế của thang nâng X–Y–Z (giây/thùng).
4. **Độ sẵn sàng mục tiêu của `CTU`** khi chạy hàng loạt (`90% / 95% / 98%` so với mức chạy thử `27,3%`).

**Điểm sai lệch tài liệu lưu ý thêm khi họp PTHTCT:**
- Tầng 3 bản vẽ `BVL-BTT-001-A` cao `1.237,5–1.264,5 mm` + `140 mm` hộp `Cellcon` lên tới `~1.404 mm` (vượt tầm với `1.300 mm` từ mặt sàn của `AMM`).
- Thiếu file `C1J_Course_06.csv` trong bộ map RFID cũ; `BVL-BTT` có 3 biến thể CAD (`001-A`, `2-001-A`, `3-001-A`).

*(Đã đóng mục #5: khác biệt giữa bản Excel `2026-12-09 10:55` và `2026-12-03` chỉ là 8 ô typo `Data!K253:K260`: `SDT19 → STD19`.)*

### Việc cần làm ngay ở máy sau
1. **Cập nhật pipeline theo `Dữ liệu mô phỏng 4 line 1 (2).xlsx` (`2026-12-11 17:19`, SHA-256 `954482a84ecc1325`):**
   - Bản `(2).xlsx` đã được làm sạch xong: `488` mã / `1.095,069 thùng/ngày` (`189` CTU, `75` AMM, `224` AGV), `0` link ngoài / `VLOOKUP`, `0` lỗi `#`, `0` trùng CTU+AGV, `K253:K260` đã là `STD19`, `8` dòng AMM hụt cột `U` đã khôi phục, `12` ô `W` dạng chữ đã đổi sang số, đã dọn sạch ô kéo tràn ở `T–X` và bỏ `Print_Area` ở `Total layout.1` / `Total layout.2`.
   - Tổng vòng AGV mới trên cột `V, W` (đủ `224/224` dòng, đều bước `1,7 m`, chia 2 nhánh `STD1–10` / `STD11–20`): `FUSER` `248,0 / 251,4 m`, `CONVEYING ASSY` `247,0 / 263,3 m`, `DLP` `235,0 / 241,0 m`, `IMAGE` `238,0 / 238,0 m`.
   - Đổi tên file đầu vào và đọc đúng cột `T–U` (AMM), `V–W` (AGV), `X` (`127 s` AMM) trong `phan-tich/audit_and_build.py` (tạo lại `cleaned_bom_4lines.xlsx`) và `mo-phong-des/des_engine.py`.
   - Chạy lại toàn bộ chuỗi: `des_engine.py` → `build_replay.py` → `build_ppt_sep.py` → cập nhật bản slide tiếng Nhật (`TinhtoanthietbiCTU_AMM_AGV-4 line AMS - JP.pptx`) → cập nhật dòng nguồn Slide 1 (`Dữ liệu mô phỏng 4 line 1 (2).xlsx`) và cập nhật số liệu trong `README.md`.
   - Cập nhật SHA-256 Excel mong đợi (`954482a84ecc1325`) trong `mo-phong-des/test_des_engine.py` (và `phan-tich/test_verification.py` nếu chạy Phase 1), rồi chạy lại unittest.
2. **Xác nhận thêm 3 điểm số đo thực tế còn giữ nguyên trong `(2).xlsx`:**
   - Độ chênh giữa 2 nhánh chữ U AGV (`FUSER` `+3,4 m`, `DLP` `+6,0 m`, `CONVEYING ASSY` `+16,3 m`, `IMAGE` `0 m`).
   - AMM `IMAGE STD18`: đang ghi `(159,5; 177,3)`, ngược chiều với `STD17 (151,0; 185,8)` và `STD19 (149,3; 187,5)` (tổng vòng vẫn `336,8 m`).
   - AMM `FUSER STD11–STD18`: cả `T` và `U` cùng tăng nên tổng vòng lên từ `348,5 m` thành `371,9 m` (`+23,4 m`, giữ nguyên từ bản `09/12`).
3. **Khi PTHTCT chốt 4 điểm nghiệp vụ mở ở trên:** cập nhật `phan-tich/tham-so-nghiep-vu-chot.json`, chạy lại chuỗi build và tải slide + `replay_des_4lines.html` lên Google Drive khi cần chia sẻ.
