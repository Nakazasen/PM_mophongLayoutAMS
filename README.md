# PM_mophongLayoutAMS — Kiểm toán dữ liệu, Bộ Asset 3D & Mô phỏng DES 4 Line AMS

Dự án phân tích dữ liệu cấp linh kiện, dựng bộ tài sản 3D tỷ lệ 1:1 theo hiện trường KDTVN và chuẩn bị mô phỏng sự kiện rời rạc (Discrete-Event Simulation — kiểu FlexSim bằng Python) cho **4 dây chuyền lắp ráp chữ U độc lập xếp lưới 2×2**:

- **Nhánh trên:** `FUSER` (127 mã · 196,77 thùng/ngày) → `CONVEYING ASSY` (139 mã · 353,23 thùng/ngày)
- **Nhánh dưới:** `DLP` (125 mã · 418,36 thùng/ngày) → `IMAGE` (97 mã · 126,71 thùng/ngày)
- **Quy mô chuẩn:** 20 nhân công/line (tổng **80 người**), 20 giá `STD`/line (tổng **80 cụm giá**), `Takt = 115 s`, sản lượng **238 cụm/ca 7,6 giờ** (`27.370 s`), 19,5 m × 5,2 m mỗi line.
- **Tổng tải BOM sau làm sạch (khớp 100% `Total纏め`):** **488 mã** · **1.095,07 thùng/ngày**:
  - `CTU` (`Oricon/Hancon`): **189 mã** · `516,27 thùng/ngày` (`67,93 thùng/giờ`)
  - `AMM` (`Cellcon`): **75 mã** · `35,01 thùng/ngày` (`4,61 thùng/giờ`)
  - `AGV` (`非Oricon`): **224 mã** · `543,79 thùng/ngày` (`71,55 thùng/giờ`)

---

## Cấu trúc thư mục

```text
PM_mophongLayoutAMS/
├── Dữ liệu mô phỏng 4 line 1 (1).xlsx   # File Excel nguồn (bản lưu 2026-12-09 10:55)
├── Ảnh FlexSim.xlsx                     # 6 ảnh chụp mô hình 3D FlexSim 2025 (23 mã FUSER)
├── phan-tich/
│   ├── ban-do-lien-ket-v2.html          # Báo cáo kiểm toán đầy đủ (tự chứa ảnh/SVG, 19 trang A4)
│   ├── ban-do-lien-ket.html             # Bản v1 cũ (giữ lại để đối chiếu)
│   ├── cleaned_bom_4lines.xlsx          # BOM 6 sheet đã làm sạch (7.336/7.336 cache, 0 link ngoài)
│   ├── tham-so-nghiep-vu-chot.md        # Bộ tham số thực tế chốt từ 6+ tài liệu đào tạo PTHTCT
│   ├── tham-so-nghiep-vu-chot.json      # Phiên bản JSON cho script DES đọc trực tiếp
│   ├── audit_and_build.py               # Script kiểm toán & xuất cleaned_bom_4lines.xlsx
│   ├── build_html_v2.py                 # Script sinh báo cáo HTML v2
│   ├── test_verification.py             # Bộ test kiểm chứng 14 hạng mục
│   ├── verification_report.json         # Kết quả số liệu đã kiểm chứng
│   └── verification_output.txt          # Log chạy kiểm chứng
└── assets-3d/
    ├── preview.html                     # Trình xem 3D/2D Three.js offline (nhúng sẵn 12 .glb + cụm trạm 1:1)
    ├── preview_sheet.png                # Ảnh tổng hợp 4 xe (ACR #42, CTU #128, AMM, AGV 3 tầng)
    ├── preview_env_sheet.png            # Ảnh tổng hợp 5 thiết bị xưởng + cụm trạm tỷ lệ 1:1
    ├── generate_assets.py               # Bộ sinh glTF 2.0 thuần Python (chỉ cần numpy + stdlib)
    ├── manifest.json                    # Danh mục kích thước, node chuyển động, SHA-256, nguồn CAD
    ├── acr.glb / ctu.glb / amm.glb / agv.glb
    ├── oricon_box.glb / cellcon_box.glb / non_oricon_carton.glb
    ├── workbench_3tier.glb / std_rack.glb / ams_rack_5tier.glb / conveyor_seg.glb / han_c_rack.glb
    ├── svg/                             # 4 icon top-down 2D (acr, ctu, amm, agv)
    └── lib/                             # three.min.js & OrbitControls.js dùng offline
```

---

## Cài đặt & chạy nhanh ở máy mới

Yêu cầu Python 3.11+ và các thư viện cơ bản:

```powershell
pip install numpy openpyxl pillow
# Tùy chọn nếu muốn tự kiểm tra lint hoặc chụp ảnh WebGL tự động:
pip install ruff playwright
playwright install chromium
```

Các lệnh thường dùng:

```powershell
# Mở trình xem 3D offline (nhấp đúp trực tiếp hoặc mở bằng trình duyệt)
start assets-3d\preview.html

# Mở báo cáo kiểm toán HTML v2
start phan-tich\ban-do-lien-ket-v2.html

# Xuất lại toàn bộ 12 .glb + 4 .svg + manifest.json + preview.html
python -X utf8 assets-3d\generate_assets.py

# Chạy bộ test kiểm chứng BOM & báo cáo (14/14 checks)
python -X utf8 phan-tich\test_verification.py
```

---

## Tài liệu nặng / gốc lưu ngoài GitHub (Google Drive)

Thư mục dự án trên Google Drive: https://drive.google.com/drive/folders/1_vLT_N-QY_rYSoR1lzLm-dhhGhZuIXhn

- **Video họp FlexSim (`108,7 MB`, vượt trần 100 MB của GitHub):** `Mô phỏng 4 công đoạn line AMS-20261203_093537-Meeting Recording.mp4`
- **File Excel bản gốc `2026-12-03` (`2.533.746 B`):** giữ nguyên bản đầu trong thư mục cha trên Drive.
- **Thư mục `assets-3d/`:** bản đầy đủ 23 file rời + file nén 1-click `assets-3d_PM_mophongLayoutAMS_2026-12-10.zip` (`2,57 MB`).
- **Gói tài liệu trích xuất từ NAS PTHTCT (dùng đối chiếu khi không có mạng nội bộ):** `tai-lieu-trich-xuat-NAS-PTHTCT_2026-12-10.zip` (gồm 12 course RFID `Atlas_Course_01..12.csv`, 11 course `C1J_Course_01..12.csv`, ảnh chụp hiện trường đã cắt `ACR #42` / `CTU #128` / `Oricon`, ảnh CAD bàn thao tác `BTT1/BTT2`, contact sheet slide `AGV 11.11` & `11.18`, kích thước thùng và bản trích text 6 tài liệu nghiệp vụ cốt lõi).

---

## Tóm tắt nhanh các ràng buộc đã chốt (chi tiết xem `phan-tich/tham-so-nghiep-vu-chot.md`)

- **Không sửa đè** file nguồn gốc (`Dữ liệu mô phỏng 4 line 1 (1).xlsx`, `Ảnh FlexSim.xlsx`, `phan-tich/ban-do-lien-ket.html`).
- **`ACR`:** tỉ lệ **1–1** (1 thùng `Oricon`/chuyến), **kiêm luôn nhập kho (`Inbound`)** từ `Oricon Gate` → `T_PARTS_RECEIVE`.
- **`CTU`:** tỉ lệ **1–1** (bỏ kịch bản gom 4–6 thùng), cấp đầy + thu vỏ **đồng thời tại cùng 1 `STD`**. Tốc độ bấm giờ thực tế: thẳng `0,500 m/s` (`30 m/phút`), cua `0,164 m/s` (`9,87 m/phút`), TB tuyến `0,428–0,442 m/s`. Lệnh sạc trên map RFID: `E1,30,RD,3` (`30 s` tại địa chỉ `73`, Excel ghi `20 s`). Chạy thử thực tế: `3/11 OK (27,3%) · 8/11 NG (72,7%)`.
- **`AGV` 3 tầng tự động:** kích thước `≤ 1.600 × 800 × 2.200 mm`, tải `~80 kg`, 3 tầng (`400 / 600 / 600 mm`) + thang nâng 3 trục X–Y–Z (`8.857 USD/xe`). **Gom tối đa 3 thùng cho các công đoạn khác nhau; cùng 1 công đoạn chỉ đi 1 thùng/chuyến.** Trình tự: cấp đầy trước (`STD`) → chạy sang điểm dừng khác thu vỏ (**chỉ trả vỏ ở gầm bàn `Under Table`**).
- **`AMM` (`Atlas Slim`):** không đi lùi mặc định, khe docking `30 mm`, tải tối đa **`3,5 kg`** (sau khi trừ tay gắp `1 kg` và camera `0,5 kg`), camera đơn sắc không AI (đọc QR phân loại nhựa `P` / kim loại `S`). Khay trên chứa 1 `HAN-CON` (**tối đa 6 `Cellcon`**, gom động theo deadline); **khay dưới hiện chưa vận hành**. Thời gian thao tác KDC dự kiến: mở nắp `60 s` + cấp 1 `Cellcon` `60 s` + thu 1 vỏ `60 s` (thu vỏ trước → cấp đầy sau tại `On Table`).
- **Quy ước 3D:** 1 unit = 1 m, `+Y` hướng lên, `+Z` hướng tiến, mặt sàn `y = 0`. Các file `.fsl` FlexSim 25.0 không chứa mesh 3D nhúng nên dùng trực tiếp bộ 12 `.glb` trong `assets-3d/`.

---

## Lộ trình bước tiếp theo (chạy mô phỏng DES kiểu FlexSim)

1. **Đối chiếu bản Excel `2026-12-09` vs `2026-12-03`:** kiểm tra nhanh xem có dòng BOM / khoảng cách nào vừa thay đổi không.
2. **Xây engine DES bằng Python** đọc `phan-tich/cleaned_bom_4lines.xlsx` + `phan-tich/tham-so-nghiep-vu-chot.json`:
   - Mô phỏng tiêu thụ theo `Takt = 115 s` trên từng khóa `(UNIT/SUB, STD)` trong 5 ngày liên tiếp (`381.600 s`, đối chuẩn trước với kịch bản `23 mã FUSER` trong FlexSim 2025: `1 ACR + 1 CTU` dừng line tại `~7.048 s`, `3 ACR + 5 CTU` bị `Blocked Before Home Point` ~45%–55%).
   - Mô hình hóa mạng đường đơn 1 chiều chung 1 cửa nối kho–xưởng (`FUSER → CONVEYING` và `DLP → IMAGE` → 1 tuyến về duy nhất) + giới hạn chặn nhau theo đoạn cạnh (blocking/headway).
   - Áp đúng luật từng đội xe: `ACR 1–1 (+ Inbound)`, `CTU 1–1` đổi đồng thời, `AGV` gom tối đa 3 thùng khác công đoạn & thu vỏ `Under Table`, `AMM` thu trước cấp sau (`60 s / 60 s / 60 s`).
3. **Quét lưới số lượng thiết bị & độ nhạy** cho 5 điểm còn mở (dưới đây) để tìm tổ hợp `(ACR, CTU, AMM, AGV)` tối thiểu đạt **`0 Line Stop`** và tỷ lệ bận an toàn `≤ 80%–85%`.
4. **Xuất replay trực quan 2D/3D** (nhúng trực tiếp 12 `.glb` + 4 `.svg` trong `assets-3d/` và bảng màu trạng thái FlexSim trong `manifest.json`) kèm biểu đồ Gantt trạng thái xe (`LoadedTravel`, `EmptyTravel`, `Blocked`, `LoadUnload`, `Charging`, `Idle`).

## 5 điểm nghiệp vụ còn mở (chạy độ nhạy nếu chưa chốt kịp)

1. **Sản lượng nhập kho `Inbound` dùng chung `ACR Block 2 & 3`:** số thùng `Oricon`/ca và quy luật về kho (rải đều hay dồn khung giờ).
2. **Thời gian băng tải `97 s` trong Excel:** là 1 chiều (`97 s`) hay cả đi lẫn về (`194 s`).
3. **Cửa sổ gom `AGV` (`300 s`):** cắt cứng từ yêu cầu đầu tiên hay gia hạn thêm khi có thùng mới khác công đoạn, cùng dwell time thực tế của thang nâng X–Y–Z (giây/thùng).
4. **Độ sẵn sàng mục tiêu của `CTU`** khi chạy hàng loạt (ví dụ: `90% / 95% / 98%` so với mức chạy thử `27,3%`).
5. **Khác biệt giữa bản Excel lưu `2026-12-09 10:55`** (`2.539.390 B`) và bản gốc `2026-12-03` (`2.533.746 B`).
