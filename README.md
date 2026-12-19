# PM_mophongLayoutAMS — Kiểm toán dữ liệu, Bộ Asset 3D & Mô phỏng DES 4 Line AMS

Dự án phân tích dữ liệu cấp linh kiện, dựng bộ tài sản 3D tỷ lệ 1:1 theo hiện trường KDTVN, chạy mô phỏng sự kiện rời rạc (Discrete-Event Simulation — **DES v4.0** trên mạng lưới `ControlPoint 2,0 m` 1 làn không vượt theo kiểu FlexSim) và xuất báo cáo / slide thuyết trình song ngữ Việt–Nhật cho **4 dây chuyền lắp ráp chữ U độc lập xếp lưới 2×2**:

- **Nhánh trên:** `FUSER` (127 mã · 196,77 thùng/ngày) → `CONVEYING ASSY` (139 mã · 353,23 thùng/ngày)
- **Nhánh dưới:** `DLP` (125 mã · 418,36 thùng/ngày) → `IMAGE` (97 mã · 126,71 thùng/ngày)
- **Quy mô chuẩn:** 20 nhân công/line (tổng **80 người**), 20 giá `STD`/line (tổng **80 cụm giá**), `Takt = 115 s`, sản lượng **238 cụm/ngày 7,6 giờ** (`27.370 s`), 19,5 m × 5,2 m mỗi line.
- **Tổng tải BOM (khớp 100% `Total纏め`):** **488 mã** · **1.095,07 thùng/ngày** (`144,09 thùng/giờ`):
  - `CTU` (`Oricon/Hancon`): **189 mã** · `516,27 thùng/ngày` (`67,93 thùng/giờ`)
  - `AMM` (`Cellcon`): **75 mã** · `35,01 thùng/ngày` (`4,61 thùng/giờ`)
  - `AGV` (`非Oricon`): **224 mã** · `543,79 thùng/ngày` (`71,55 thùng/giờ`)

> **Nguồn chuẩn duy nhất (Single Source of Truth):** Toàn bộ dự án (bảng BOM `cleaned_bom_4lines.xlsx`, báo cáo kiểm toán `bao-cao/ban-do-lien-ket-v2.html`, bộ mô phỏng `des_engine.py`, trình xem 2D/3D song ngữ `bao-cao/replay_des_4lines.html`, bộ slide 10 trang VI + JP, bộ slide báo cáo ngưỡng & gom nhóm 5 trang VI + JP, và 2 file Excel xuất cột `L/M/AB/AC` / chi tiết `ALL 80 K`) **chỉ dựa trên duy nhất file khách hàng `tai-lieu-mo-phong/00-du-lieu-khach-hang/Dữ liệu mô phỏng 4 line 1 (2).xlsx`** (`2.461.985 B`, SHA-256 `e1fc988b38132522`, đồng bộ nguyên bản NAS ngày 19/12 kèm sheet `Tổng hợp` chốt `Max 3/10`, tách rõ Bảng 1 4 dây chuyền `G26:U113` & Bảng 2 riêng 1 dây chuyền FUSER `G116:U139` không viết tắt / không gạch ngang `—`, cột `M = 500`, `AB = 537`, `AC = 843` và điều kiện cập nhật; đường dẫn toàn dự án quản lý tập trung tại `project_paths.py`).
>
> **✅ Đã hoàn tất nâng cấp toàn diện đợt 19/12 (Đồng nhất `30 m/phút` cho cả CTU/AGV/AMM, ngưỡng 1 mã `AGV 100 s` / `AMM 1×127 s`, gom runtime cùng nhánh `AGV 2×Takt (230 s)` / `AMM ≤ 6`, phương án `238 máy/ca` cho ALL 80 K & bộ slide quy trình 5 trang VI/JP chuẩn hóa):**
> 1. **Đồng nhất tốc độ `30 m/phút` (`0,50 m/s = 2,0 s/m`) cho cả `CTU`, `AGV` và `AMM` + Tách bạch công thức ngưỡng 1 mã & gom nhóm thực tế:**
>    - **Công thức ngưỡng 1 mã (`+2×Takt = +230 s`):** `CTU` = `340 + 194 + 26 + L/30 + 230`, `AGV` = **`100 s` (không cứng `300 s`) + `L/30` + `100 s` + `230 s`**, `AMM` = **`L/30` + `127 s` (`1` mã, không nhân số mã) + `230 s`**. Tổng cột `M` giảm xuống **`500` thùng** (`482` mã 1 thùng + `6` mã 2–5 thùng; `FUSER 127`, `CONVEYING ASSY 149`, `DLP 127`, `IMAGE 97`).
>    - **Gom nhóm thực tế cùng nhánh (`0` vi phạm gom chéo nhánh):** `AGV` gom tối đa **`3` mã khác công đoạn cùng nhánh** có thời điểm cần xuất phát nằm trong cửa sổ **`2×Takt (230 s)`** tính từ thời điểm xuất phát sớm nhất (`k × 100 s`, `batch_wait = 0,00%`, `avgB = 1,41` ở PA B); `AMM` gom chủ động tối đa **`6` mã cùng nhánh** (`k × 127 s`, `avgB = 6,00` ở PA B).
> 2. **Giải bài toán `238 máy/ca` & Cập nhật bảng ALL 80 K trong Excel khách hàng (`CorruptLoad=0`, `0` lỗi công thức):**
>    - **`1 line FUSER` (15 xe, cột `Data!AB`):** `+37` thùng (`37` mã) → tổng **`537`** thùng (`164` trên `FUSER`), sản lượng TB **`237,96/238`** (thấp nhất `237`, `0,0 ph/ngày` dừng), `2/20` K vượt trần `10` thùng (`K3=11`, `K13=11`).
>    - **`4 line PA B` (59 xe, cột `Data!AC`):** `+343` thùng (`338` mã) → tổng **`843`** thùng, **4/4 line đạt `238,00/238`** (thấp nhất `238`, `0` dừng), `28/80` K vượt trần `10/3`. Đã ghi trực tiếp vào bảng `Tổng hợp!G26:U113` (và bảng riêng 1 line FUSER `G116:U139`) và xuất `bao-cao/Bang_so_luong_thung_tren_line_theo_K.xlsx`.
> 3. **Bộ slide báo cáo ngưỡng tồn kho & gom nhóm cấp phát 5 trang VI/JP chuẩn hóa (`bao-cao/Bao_cao_nguong_ton_kho_va_gom_nhom_cap_phat*.pptx`):** đối chiếu khớp 100% nhận thức người yêu cầu (`67s + 60s = 127s`), sửa lỗi chính tả tiếng Việt, dịch sang tiếng Nhật (`Yu Gothic UI`), chèn biểu đồ 300 DPI và thay thế toàn bộ bản cũ trên repo & NAS.
> 4. **Công thức động theo chuyến thực tế + Bảng quản lý từng xe `B4` + Đồng bộ Nhật ký dừng theo chế độ `4 Line AMS ⇄ Chỉ 1 Line FUSER`:**
>    - Khi bấm vào mã linh kiện tại bất kỳ ca thao tác `K` nào (`#station-pop`), hiển thị **thời gian cấp thực tế của chuyến gần nhất/sắp tới kèm mã xe cụ thể** (`CTU_x`, `AGV_y`, `AMM_z`), cỡ mẻ thực tế `k`, thứ tự điểm dừng `#j/k`, chuẩn bị, đi đường, thao tác, kẹt đường và công thức ngưỡng động (không hiển thị tĩnh `5×127s` hay `Chờ gom 300s`).
>    - Bảng **`B4`** trong `Bảng số liệu` quản lý chi tiết từng xe (`ACR_1..N`, `CTU_1..N`, `AGV_1..N`, `AMM_1..N`) kèm lọc theo đội xe và nút `Theo xe 3D`.
>    - Khi chuyển sang **`Chỉ 1 Line FUSER`**, **Nhật ký từng đợt dừng dây chuyền**, bảng phút giao hàng `B2/B3`, bảng xe `B4` (15 xe riêng FUSER) và `Mục C` tự động đồng bộ chỉ hiển thị riêng `FUSER`.
> 5. **Chuẩn hóa cơ khí 3D/2D 80 ca thao tác khớp 100% ảnh hiện trường & sheet `Tổng hợp` (`TB 2 Cellcon & 9 ngoài Cellcon · Tối đa 3 Cellcon & 10 ngoài Cellcon`):**
>    - **Lòng line rộng đúng `0,86 m`** (`z = cz ± 0,43 m`, 2 vạch trắng sắc nét), **`STD` và bàn thao tác xanh bằng mặt tuyệt đối tại `±0,43 m`** (không nhô ra lòng đường).
>    - **Phân tách quy tắc xếp thùng theo loại công đoạn K:** tầng trên `STD` luôn để trống khi nghỉ (chỉ hiện thùng lúc CTU/AGV giao nhận). **Ca thao tác có `Oricon`** (`55/80` ca thao tác): **vị trí `1, 2, 3` luôn trống** để người thao tác đút trả vỏ `Oricon` rỗng cho `CTU` thu hồi. **Ca thao tác chỉ có thùng ngoài `Oricon`** (`25/80` ca thao tác): được phép để thùng ngoài `Oricon` tại bên cao T1 giá cải tiến và khoang trong tầng dưới `STD`.
>    - **Cầu gỗ WIP (`y = 1,18 m`)** nối đúng qua khoảng trống `STD`, không nằm đè lên bất kỳ thùng `Oricon` nào để công nhân mở nắp tự do.
>    - **Lối thoát hiểm `600 mm` mở 100% sau lưng mọi công nhân**, kết hợp **giá cải tiến bậc thang 1 bên cao 2 tầng (`0,76 m`) – 1 bên thấp 1 tầng (`0,32 m`)** + **giá `AGV` 3 tầng khung ống mở (`6` ô)** xếp thành cột giữa các công nhân (tối đa `10` thùng ngoài Cellcon và `3` Cellcon trên bàn).
> 6. **Bãi chờ `AMM` tuần tự 1 chiều FIFO & Tab riêng `Đối sách dừng line` (`ĐS1` & `ĐS2`):** giữ nguyên mạng **`594` ô** 4 line / **`543` ô** 1 line `FUSER` (khoảng hở tối thiểu **`1,760 m`**, 0 va chạm), dọn sạch rác FlexSim cũ & viết tắt, đóng gói `replay_des_4lines.html` nén không mất dữ liệu còn **`6,72 MB` (`7.047.853 B` < `16 MB`)**.

---

## Điều kiện khách hàng & Bố cục 3 điểm sạc trên `Total layout.2`

Toàn bộ quãng đường trong sheet `Data` (`P/S`, `T/U`, `V/W`) được đo trực tiếp từ mặt bằng `Total layout.2` với **trục hành lang vàng `EV`** chia khu kho làm 2 nửa và **3 vị trí sạc pin 20 giây (kiêm điểm gốc/đỗ chờ)** của 3 đội xe:

1. **Điểm sạc `CTU` — Vòng tròn xanh dương `C` (`AR120`, bên trái `EV`):** nằm ngay dưới cụm `2` băng tải dọc xuất kho AMS (Block 3 và Block 2 xếp `8` dãy kệ dọc Bắc–Nam) và điểm nhận hàng `1`. Khi `CTU` về qua cửa cuốn (`30 → 31 → 32`), riêng **`CTU` dừng `13 s` trả vỏ Oricon rỗng tại điểm `32` (`空オリコン 引き取り口`, ô xanh lá)** rồi đi qua `33 → 34 → 35` vượt `EV` về sạc `20 s` tại vòng xanh dương `C`. Vòng chạy `P + S`: **`280,5–334,0 m`** (trung bình theo thùng `314,20 m`).
2. **Điểm sạc `AMM` — Vòng tròn xanh lá `A` (`AZ131`, bên trái `EV`, phía dưới nhánh `CTU`) & 3 cụm thiết bị Cellcon / `HAN_C棚` tách biệt:**
   - **Cụm A (Phía Bắc) — 4 giá `CELL-CON RACK` song song** (`2,90 × 0,52 × 2,60 m`, 12 tầng × 2 hàng = `24 mã / 288 hộp` mỗi giá → tổng `96 mã / 1.152 hộp` cho 75 mã `Cellcon`) + **1 robot 6 trục màu xám `CELL-入庫` chạy trên ray trượt dọc Bắc–Nam** nhận thùng `HAN-C` đầy trực tiếp từ băng tải dọc kho AMS (không dùng `CTU`).
   - **Cụm B (Phía Nam) — 1 giá `HAN_C棚` dài `7,0 m` theo chuẩn `PA 2`** (`Thông số giá Hancon rỗng.xlsx`): **1 hàng × 8 tầng trượt trọng lực 1 chiều Tây → Đông** (`3,76°`, bước `235 mm`, cao `2,56 m < 2,60 m`) lưu **`96` vỏ `空HAN-C` rỗng xếp ngang** (`639 × 434 × 183 mm`), nối bộ chuyển hướng chữ thập tím đầu Tây, 2 thang nâng PLC đầu vào/ra (đầu Đông giao ngang ở cao độ `600–1.000 mm`) và 16 cảm biến.
   - **Cụm C (Đối diện thang máy `EV3`, phía Đông hành lang vàng `EV`) — Vị trí phân loại vỏ `空CELL-C分類位置` + `Baffa`:** robot 6 trục màu cam + máng 2 làn `P` (nhựa) / `S` (kim loại, phân biệt bằng mã QR cùng kích thước phủ bì `190 × 189 × 140 mm`) + băng tải đệm `Baffa` (đủ `6P`/`6S` đẩy vào `Elevator`, chưa đủ 6 hồi vỏ `空HAN-C` qua `Baffa`).
   - Khi `AMM` về qua `30 → 31 → 32` (không dừng ở `32`) → `33 → 34 → 35` vượt `EV`, xe rẽ xuống nhánh dưới (qua `Bãi chờ AMM` ở phía Bắc điểm sạc `A`) sạc `20 s` tại vòng xanh lá `A`, vòng phía Nam sang đầu Đông `HAN_C棚` (`HANC_LOAD`) kéo ngang vỏ `空HAN-C` rỗng rồi tiến sang mặt Đông 4 giá `CELL-CON` (`CELLCON_PICK`) gắp hộp và nhập tuyến ra. Vòng chạy `T + U`: **`309,3–371,9 m`** (trung bình `332,93 m`), tổng thao tác trọn gói **`127 s/cellcon`** (`điều kiện!A33`, `Data!X`).
3. **Điểm sạc `AGV` — Vòng tròn vàng `A` (`CH107`, bên phải `EV`, sát cửa cuốn `シャッタードア`, phía trên làn chính):** kẹp giữa mốc tổng vòng `250` (nhánh trên) và `237` (nhánh dưới). Khi `AGV` về qua cửa cuốn (`30 → 31 → 32` **chạy thẳng không dừng** → `33`), **AGV rẽ lên ngay tại điểm `33`** về thẳng vòng vàng `A` để sạc `20 s` mà không vượt `EV`, nên vòng chạy `V + W` chỉ dài **`235,0–263,3 m`** (trung bình `245,04 m`, ngắn hơn AMM `85,9 m/vòng`). Thời gian nhận hàng tại kho `100 s/thùng` (`điều kiện!A31`) + cấp và thu vỏ tại line `100 s/thùng` (`điều kiện!A32`).
4. **Quy tắc hành lang 1 làn không vượt (`ControlPoint 2,0 m` — bãi đỗ tuần tự FIFO cho đủ 3 đội CTU / AGV / AMM):** tốc độ chuẩn đồng nhất **`CTU = AGV = AMM = 30 m/phút`** (`0,50 m/s = 2,0 s/m`), trong bãi đỗ chạy **`20 m/phút`** (`3,0 s/m`), sạc pin **`20 s/vòng`** (`Data!S`), `ACR` và `CTU` chạy **1 đổi 1**, **`AGV` gom tối đa 3 thùng khác công đoạn trong CÙNG 1 NHÁNH khi thời điểm cần xuất phát nằm trong cửa sổ `2×Takt (230 s)` (`k × 100 s`, `batch_wait = 0,00%`)**, **`AMM` gom chủ động tối đa 6 hộp `Cellcon` trong CÙNG 1 NHÁNH** (chỉ dùng khay trên `HAN-CON` `639 × 434 × 183 mm`). Công nhân (`K1–K10` mặt Nam, `K11–K20` mặt Bắc) đứng 2 mặt ngoài; toàn bộ hệ thống chạy **1 chiều trên mạng `594` ô `ControlPoint` (~2,0 m, sức chứa 1 xe/ô, khoảng cách tối thiểu `1,760 m`)** bao gồm cả mạng `ACR` Block 2 & 3 (kèm bãi đỗ ACR 2 hàng phía Đông `L4..E`), **bãi đỗ tuần tự 1 chiều FIFO cho đủ 3 đội xe: `CTU` (9 làn × 4 ô = 36 ô), `AGV` (6 làn × 5 ô = 30 ô) & `AMM` (1 làn × 4 ô Bắc → Nam dọc `X = -47,55 m` + hốc trả vỏ riêng cạnh máy phân loại P/S)**, và tuyến `CTU + AGV + AMM` Tây → Đông xuyên giữa lòng 4 line (rộng lòng đường `0,86 m`). Không hai xe nào được xuyên qua nhau hay vượt nhau; mọi xe đang dừng cấp/thu hàng (`CTU 13 s` đổi đồng thời 2 tay trên/dưới, `AGV 100 s/thùng`, `AMM 127 s/cellcon`), trả vỏ tại điểm `32` (`CTU 13 s`), sạc (`20 s`) hoặc dừng lỗi nhỏ trên line đều giữ chặt ô đường, buộc đoàn xe phía sau nối đuôi chờ theo đúng vật lý FlexSim. Chi tiết: mục 7 của `phan-tich/tham-so-nghiep-vu-chot.md`.
5. **Quy tắc kho AMS, băng tải 1 chiều, 2 máy Matecon, ACR càng trái & 80 ca thao tác chuẩn ảnh xưởng + sheet `Tổng hợp` (cập nhật 2026-12-19):**
   - **Vòng băng tải kho AMS là 1 vòng tròn 1 chiều thuận chiều kim đồng hồ (`↻`)** (nhánh Tây `x = -64,0 m` chạy lên Bắc `↑` → cua Bắc `z = -20,85 m` sang Đông `→` → nhánh Đông `x = -62,4 m` chạy xuống Nam `↓` → cua Nam `z = +20,85 m` sang Tây `←`), bổ sung đủ tủ PLC đầu Bắc, đầu đọc QR Opcenter, nhánh `Cổng xuất NG` (2 th) & Pallet NG, khung băng tải viền kem + vách chắn mica trong suốt + tủ phụ hông vạch vàng bán nguyệt + hàng rào vàng quanh `OriconGate1`, và **2 bộ máy tính Matecon áp sát mặt Nam băng tải** (`Matecon ACR` bên trái `YY2_Z151.002.006` · `Matecon CTU` bên phải `YY2_Z152.002.007`, bấm trực tiếp xem trạng thái đội xe).
     - **Hướng thùng Oricon đồng nhất 100% Đông–Tây (`yaw = 0`, không xoay 90°):** xuyên suốt từ **Kệ AMS 4 khoang dọc** (`495 mm` pitch, mặt ngắn `366 mm` có tem EDI quay ra lối đi ACR, chiều sâu `530 mm`) → càng gắp ACR → băng tải chính → bộ chuyển hướng vuông góc không bàn xoay ra `Cửa xuất CTU` / `Cổng xuất NG` / `OriconGate1` → càng CTU.
     - **Xuất kho `Oricon` (nắp xanh dương → CTU):** `ACR` đặt thùng lên cổng xả Block 3 (`z = -17,35 m`) hoặc Block 2 (`z = +3,0 m`) → nhập nhánh Tây chạy **lên Bắc `↑`** → cua Bắc `→` → xuống nhánh Đông **`↓`** → rẽ trái dứt điểm ra **`Cửa xuất CTU`** (`z = +4,0 m`, không bao giờ đi quá xuống phía Nam).
     - **Cấp `HAN-CON` cho khu Cellcon (không dùng CTU):** thùng `HAN-CON` đầy từ `ACR` Block 2 đi tiếp xuống phía Nam trên nhánh Đông băng tải tới trực tiếp robot xám `CELL-入庫` (`z = +14,0 m`) và bộ chuyển hướng tím vào `HAN_C棚` (`z = +17,6 m`).
     - **Nhập kho (nắp xanh lá → WMS):** thùng từ **`Cổng nhập kho`** (`z = -5,5 m`) vào nhánh Đông chạy **xuống Nam `↓`** (qua ngang `Cửa xuất CTU` không rẽ ra) → cua Nam `←` → lên nhánh Tây **`↑`** → rẽ trái vào 2 băng tải đệm xanh song song (`VirtualEnter` Block 2 & Block 3, chạy lên Bắc `↑`) để `ACR` nhận cất lên kệ.
     - Toàn vòng dùng chung 1 tốc độ con lăn `0,68 m/s`, chống đè `>= 0,74 m` (kể cả góc cua `90°`), sức chứa tích lũy xuất kho `20 thùng` (đầy sẽ chặn ngược `ACR` tại cổng xả).
   - **Quy tắc ACR 1 càng gắp bên trái chuẩn thực tế xưởng & 2 điểm sạc ACR trên line:** làn sát băng tải (`x = -65,80 m`) chạy 1 chiều xuống **Nam `↓`** qua **2 điểm sạc ACR** (Block 3 `z = -19,40 m` và Block 2 `z = +1,05 m`) — càng gắp bên trái tự hướng thẳng sang Đông (`+X`) đặt/nhận thùng trực tiếp trên băng tải với **`0` lần xoay `180°`** → biên Nam chạy **Tây `←`** → 10 làn kệ chạy chiều chính lên **Bắc `↑`** (khóa độc quyền từng lối hẹp kiểu `interSect`, 2 làn quá cảnh 1 chiều Bắc tại `L4`/`L9` nối bãi đỗ 2 hàng phía Đông `L4..E`). Kệ nằm **bên trái lối đi** từ góc nhìn màn hình (`face = 0`, mặt Đông dãy kệ) được ACR chạy thẳng **1 lượt** lên Bắc cấp/lấy trực tiếp; kệ nằm **bên phải lối đi** (`face = 1`, mặt Tây dãy kệ) chạy đúng **3 lượt xuyên lối** và chỉ quay `180°` (`6,0 s`) tại **2 đầu lối thoáng ngoài dãy kệ (`N_l` và `S_l`)** (`0` lần quay trong lòng kệ hẹp).
   - **Đủ 80/80 ca thao tác chuẩn ảnh thực tế xưởng & sheet `Tổng hợp`, 8 cổng ròng rọc chuyển khay KIT, chế độ `Ẩn giao diện`, thước đo cộng dồn & soi thùng 3D từng mã:**
     - **Lòng đường xe chạy rộng đúng `0,86 m`** (`z = cz ± 0,43 m`, 2 vạch trắng sắc nét). Cả **`Giá STD`** (`0,46 × 0,82 m`, tầng trên luôn trống khi nghỉ) và **`Bàn thao tác xanh 3 tầng`** (`1,00 × 0,85 m`, gầm bàn dưới chân công nhân **chỉ dùng trả vỏ thùng ngoài `Oricon`**, không để thùng đầy) đặt **bằng mặt tuyệt đối tại `±0,43 m`**. Ở **55 ca thao tác có `Oricon`**, 2 khoang tầng dưới `STD` và tầng dưới bên cao giá cải tiến (**vị trí `1, 2, 3`**) luôn trống để trả vỏ `Oricon` cho `CTU`; ở **25 ca thao tác chỉ có thùng ngoài `Oricon`**, bên cao T1 giá cải tiến và khoang trong tầng dưới `STD` được phép đặt thùng ngoài `Oricon`.
     - **Lối thoát hiểm `600 mm` mở 100% sau lưng mọi công nhân** (khoảng thoáng đối xứng `1,11 m` giữa 2 cột giá hông), hai bên công nhân đặt cột giá gồm **giá cải tiến bậc thang 1 bên cao 2 tầng (`0,76 m`) – 1 bên thấp 1 tầng (`0,32 m`, mở hoàn toàn phía trên)** + **giá `AGV` 3 tầng khung ống mở (`6` ô)** (`2 + 6 = 8` ô phẳng trên ca thao tác có `Oricon`, `4 + 6 = 10` ô trên ca thao tác chỉ có thùng ngoài `Oricon`; mượn thêm giá cải tiến 2 bên đạt **tối đa `10` thùng ngoài Cellcon** + **TB `2` / tối đa `3` Cellcon trên bàn**).
     - **`72` cầu gỗ WIP (`y = 1,18 m`)** bắc qua khoảng trống `STD` (tuyệt đối không che nắp bất kỳ thùng `Oricon` nào), kết hợp `72` cầu nối khay KIT và **8 cổng ròng rọc nâng hạ chuyển khay KIT trên cao** (`16` ray nối `Placon`, `16` nôi nâng, `16` đối trọng trong khung PVC; vượt hành lang ở cao độ `2,38 m` > `2,12 m` AGV).
     - Bấm trực tiếp vào bất kỳ ca thao tác `K1–K20` (3D hoặc 2D) để xem danh sách mã linh kiện, **chuyến giao thực tế gần nhất/sắp tới kèm mã xe cụ thể (`CTU_x`, `AGV_y`, `AMM_z`) & công thức ngưỡng gọi hàng động** (không hiển thị tĩnh `5×127s` hay `Chờ gom 300s`), bấm `Đến lúc gọi →` nhảy tới đúng giây gọi xe hoặc bấm `Soi thùng 3D`. Hỗ trợ công tắc **`Ẩn giao diện`** (`H` / `Esc`), **3 góc máy trình chiếu** (`1`/`2`/`3`), **Tour video 8 cảnh** (`4`), **Theo xe 1st/3rd** (`5`), tốc độ mặc định **`5x`**, công cụ **`Đo kích thước`** cộng dồn đa đoạn (`Ctrl+Z` / `Esc`) và thanh điều khiển toàn màn hình (`Space`, `←`/`→`, `Shift + ←/→`).
   - **Cơ chế gọi hàng PULL đếm ngược Takt `115 s` theo công thức chuẩn `Đường thông + 2×Takt (230 s)` (cập nhật 2026-12-19 — đồng nhất `30 m/phút` & ngưỡng 1 mã):** Đặt thùng mới lên bàn thao tác là mốc bắt đầu đếm ngược tồn kho lý thuyết theo nhịp `Takt 115 s`; hệ thống tự phát lệnh gọi `+1` thùng tại mốc `⌈(Đường thông + 2×115) / 115⌉ × định mức` (`CTU`: `340 + 194 + 26 + Đi @ 30 m/ph`; `AGV`: `100 + Đi @ 30 m/ph + 100`, thực tế DES gom cùng nhánh trong `2×Takt = 230 s`, `k × 100 s`; `AMM`: `Đi @ 30 m/ph + 127` cho 1 mã, thực tế DES gom cùng nhánh tối đa `6` mã). Nhờ đồng nhất `30 m/phút` và tính ngưỡng theo 1 mã, **`482/488` mã (`98,8%`, gồm `127/127` mã `FUSER` và `75/75` mã `AMM`) giữ đúng `1` thùng**, chỉ còn **`6` mã siêu nhanh** giữ `2–5` thùng (`3V2L700140 = 5`, `3V2ND29010 = 3`, `3V2XC29011 = 3`, `3V2L712010 = 3`, `3V2ND00080 = 2`, `3V2ND29040 = 2`), tổng cột `M = 500` thùng. *(Dưới hành lang 1 làn không vượt có kẹt sau AGV `100 s/thùng`, thời gian cấp thực tế 95% ở PA B là `CTU 20,68 ph`, `AGV 12,84 ph`, `AMM 20,21 ph`, nên mô phỏng phản ánh trung thực phát sinh `411,8 / 537,8 / 809,0` lượt thiếu trong 5 ngày ở PA A/B/C và giải quyết triệt để qua Tab `Đối sách dừng line` hoặc bộ đệm `238 máy/ca` tại `Data!AC`.)*

---

## Cấu trúc thư mục (đã quy hoạch sạch theo chức năng)

```text
PM_mophongLayoutAMS/
├── .gitignore                                          # Chặn *.mp4, *.zip, 4 thư mục tài liệu nội bộ NAS, ~$*, cache
├── README.md                                           # Tài liệu hướng dẫn này
├── project_paths.py                                    # Điểm định nghĩa đường dẫn duy nhất cho toàn bộ script & test
├── domain_rules.py                                     # Nguồn chân lý nghiệp vụ duy nhất (hằng số Takt/thiết bị, định vị cột Excel theo tiêu đề, công thức ngưỡng gọi hàng +2×Takt)
├── 20261217 Họp mô phỏng 4 line Iris.xlsx              # Biên bản yêu cầu họp cập nhật ngày 17/12 (kế thừa bản 15/12)
├── goc_kho.png                                         # Ảnh chụp góc kho AMS trong mô phỏng 3D (15/12)
├── goc_line.jfif                                       # Ảnh thực tế trình chiếu mô phỏng 3D tại xưởng (15/12)
├── tai-lieu-mo-phong/                                  # Toàn bộ tài liệu đầu vào & tài liệu gốc PTHTCT + PULL
│   ├── README-DOC-HIEU.md                              # Lộ trình đọc hiểu 4 bước + bảng ánh xạ tham số code <-> tài liệu gốc
│   ├── 00-du-lieu-khach-hang/                          # 2 file Excel nguồn bất biến (track trên GitHub)
│   │   ├── Dữ liệu mô phỏng 4 line 1 (2).xlsx          # Nguồn DUY NHẤT (2.461.985 B, SHA-256: e1fc988b38132522, chốt Max 3/10, 2 bảng sạch G26:U113 & G116:U139, cột M=500, AB=537, AC=843)
│   │   └── Ảnh FlexSim.xlsx                            # 6 ảnh chụp FlexSim 2025 (23 mã FUSER, SHA-256: fecd29d4998373c2)
│   ├── 01-co-che-PULL-va-APS/                          # [Cục bộ + Google Drive] PULL WG-5, tín hiệu AGV/AMM, APS
│   ├── 02-thiet-bi-AGV-CTU-AMM/                        # [Cục bộ + Google Drive] Slide AGV 11.11, thiết bị 11.11/11.18, CELL-CON, Q&A AMM
│   ├── 03-bam-gio-va-map-CTU/                          # [Cục bộ + Google Drive] Bấm giờ xuất kho, map CTU 207s, lệnh RFID, 2 file .7z
│   └── 04-ban-ve-ban-ke-va-kho-AMS/                    # [Cục bộ + Google Drive] AMS Flow, Hancon rack, Location Master, CAD bàn BTT1/BTT2
├── bao-cao/                                            # Thành phẩm cuối để mở xem & trình bày (không lẫn mã nguồn)
│   ├── replay_des_4lines.html                          # Trình xem 2D/3D offline (6,72 MB · 7.047.853 B < 16 MB, 7 tab sạch không rác FlexSim cũ, 4 phương án chính, VI | 日本語)
│   ├── Dữ liệu mô phỏng 4 line 1 (2) - Đã điền cột L.xlsx # Bản sao bảo toàn 100% hình vẽ layout gốc, giữ cột M (500 thùng), AB (537 thùng), AC (843 thùng), chốt Max 10 & 2 bảng sạch G26:U113 / G116:U139
│   ├── Bang_so_luong_thung_tren_line_theo_K.xlsx       # Bảng tổng hợp 4 sheet không viết tắt, không gạch ngang (83.133 B)
│   ├── TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx      # Slide 10 trang 16:9 tiếng Việt (30 m/phút toàn bộ, AGV 2×Takt / AMM ≤ 6 cùng nhánh, trần 10 th/K & ĐS1/ĐS2 · 2.986.736 B)
│   ├── TinhtoanthietbiCTU_AMM_AGV-4 line AMS - JP.pptx # Slide 10 trang 16:9 tiếng Nhật (30 m/phút toàn bộ, AGV 2×Takt / AMM ≤ 6 cùng nhánh, trần 10 th/K & ĐS1/ĐS2 · 3.183.991 B)
│   ├── Bao_cao_nguong_ton_kho_va_gom_nhom_cap_phat.pptx      # Slide báo cáo ngưỡng & gom nhóm 5 trang 16:9 tiếng Việt (chuẩn hóa, khớp 100% NAS · 592.931 B)
│   ├── Bao_cao_nguong_ton_kho_va_gom_nhom_cap_phat - JP.pptx # Slide báo cáo ngưỡng & gom nhóm 5 trang 16:9 tiếng Nhật (Yu Gothic UI, khớp 100% NAS · 614.441 B)
│   ├── ban-do-lien-ket-v2.html                         # Báo cáo kiểm toán BOM & nghiệp vụ đầy đủ (2.143.685 B)
│   └── luu-tru-cu/                                     # Bản v1 cũ & bản lưu dự phòng Excel trước đợt cập nhật 18/12
├── mo-phong-des/                                       # Phase 2: Engine DES v4.1 (594 ô ControlPoint 2,0 m, 30 m/phút toàn bộ, AGV 2×Takt / AMM ≤ 6 cùng nhánh, FIFO CTU/AGV/AMM, ĐS1/ĐS2)
│   ├── des_engine.py                                   # Lớp Facade & CLI tương thích ngược 100% (re-export 138 biểu tượng từ gói mo-phong-des/des/)
│   ├── des/                                            # Gói mô phỏng DES v4.1 tách 9 mô-đun phân tầng DAG (config, geometry, data_loader, network, tracking, payloads, simulator, calibration, runner)
│   ├── build_replay.py                                 # Trình lắp ráp đóng gói mo-phong-des/replay_src/ thành bao-cao/replay_des_4lines.html (nén không mất dữ liệu delta_cs_cm_v2, < 16 MB, VI/JP)
│   ├── replay_src/                                     # Mã nguồn giao diện tách mô-đun (template.html + 3 tệp styles/*.css + 12 tệp js/*.js kiểm cú pháp độc lập bằng node --check)
│   ├── record_demo_video.py                            # Trình xuất video demo ngoại tuyến 1280×720 30fps (Playwright + ffmpeg)
│   ├── test_des_engine.py                              # Bộ test tự động 33 hạng mục (22 test bất biến/0 gom chéo nhánh/30 m/ph/trần 10 th/K/đối xứng 3.416 tổ hợp Python↔JS + 11 test Playwright E2E)
│   ├── des_summary.txt                                 # Bảng tóm tắt kết quả DES dạng chữ
│   ├── des_report.json                                 # Toàn bộ số liệu đầu ra có cấu trúc (gồm vehicle_stats từng xe & deliveries_detail)
│   ├── layout_boxes_238_plan.json                      # Lời giải hội tụ bài toán 238 máy/ca (1 line FUSER +37 th, 4 line PA B +343 th)
│   └── des_traces.json.gz                              # Dữ liệu nén gzip (lịch sử băng tải, bãi đỗ FIFO CTU/AGV/AMM, ACR càng trái, đổi thùng 80 ca thao tác & chi tiết từng chuyến giao)
├── phan-tich/                                          # Phase 1: BOM chuẩn hóa, tham số chốt & script sinh báo cáo/slide/bảng ALL 80 K
│   ├── cleaned_bom_4lines.xlsx                         # BOM 6 sheet chuẩn hóa từ Excel (2) (30 m/phút toàn bộ)
│   ├── tham-so-nghiep-vu-chot.md                       # Bộ tham số chốt (Excel (2) + đối chiếu PTHTCT)
│   ├── tham-so-nghiep-vu-chot.json                     # Phiên bản JSON cho des_engine.py đọc trực tiếp
│   ├── sync_nas_and_patch_excel.py                     # Script đồng bộ NAS & vá XML Excel giữ nguyên Table1 sharedString & hình vẽ (cột M=500, AB=537, AC=843, G26:U113 & G116:U139)
│   ├── audit_and_build.py                              # Script kiểm toán (đọc cột theo tiêu đề) & xuất cleaned_bom_4lines.xlsx
│   ├── export_line_boxes.py                            # Script giải 238 máy/ca & xuất Bang_so_luong_thung_tren_line_theo_K.xlsx vào bao-cao/
│   ├── build_html_v2.py                                # Script sinh bao-cao/ban-do-lien-ket-v2.html
│   ├── build_slides.py                                 # Script sinh đồng thời 2 bộ slide 10 trang VI & JP vào bao-cao/
│   ├── build_workflow_slides.py                        # Script sinh đồng thời 2 bộ slide báo cáo ngưỡng & gom nhóm 5 trang VI & JP (dựa trên template chuẩn)
│   ├── templates/                                      # Mẫu slide PPTX chuẩn của nhóm (Bao_cao_nguong_ton_kho_va_gom_nhom_cap_phat_template.pptx)
│   ├── test_verification.py                            # Bộ test kiểm chứng Phase 1 (17 hạng mục, gồm Max 10, OOXML row/cell order, không viết tắt/gạch ngang & quét thuật ngữ workflow PPTX)
│   ├── verification_report.json                        # Kết quả số liệu Phase 1 đã kiểm chứng
│   └── verification_output.txt                         # Log chạy kiểm chứng Phase 1
└── assets-3d/                                          # Bộ tài sản 3D/2D tỷ lệ 1:1 (20 .glb + 4 .svg + Three.js offline)
```

---

## Bắt đầu nhanh trên máy mới (tại nhà)

### 1. Lấy mã nguồn & tải kèm gói tài liệu gốc nội bộ từ Google Drive

```powershell
# Clone lần đầu (hoặc git pull origin main nếu đã clone sẵn)
git clone https://github.com/Nakazasen/PM_mophongLayoutAMS.git
cd PM_mophongLayoutAMS
```

**Để tải nhanh bộ báo cáo thành phẩm hoặc đủ 26 tài liệu gốc PTHTCT + PULL từ Google Drive riêng tư:**
1. Thư mục dự án trên Drive: https://drive.google.com/drive/folders/1_vLT_N-QY_rYSoR1lzLm-dhhGhZuIXhn
   - **Thư mục `bao-cao/` (8 file thành phẩm mới nhất: HTML 3D/2D, báo cáo v2, 2 file Excel cột L/K, 2 bộ slide VI & JP):** https://drive.google.com/drive/folders/1XVbC0kmEEA7rk8_Fw_ZY17iSblFGLIpZ
   - **Gói tài liệu gốc `tai-lieu-mo-phong-full_2026-12-12.zip` (`44,30 MB`, 29 file):** https://drive.google.com/file/d/1vhdP81D2Fh3MEUMqwkF3M3Zdw3uNNGAo/view
2. Giải nén thẳng vào thư mục gốc `PM_mophongLayoutAMS\`:
   ```powershell
   Expand-Archive -Path .\tai-lieu-mo-phong-full_2026-12-12.zip -DestinationPath . -Force
   ```
3. Mở **`tai-lieu-mo-phong\README-DOC-HIEU.md`** để đọc lần lượt theo 4 bước và đối chiếu từng tham số trong code với slide/file Excel gốc.

### 2. Mở nghiệm thu ngay (chạy offline, không cần cài Python hay web server)

```powershell
# 1. Trình mô phỏng 2D/3D offline (7 tab: Xem 3D, Sơ đồ 2D, Thử chỉnh số xe, Đối sách dừng line, Bảng số liệu, Điểm vấn đề, Hướng dẫn dùng; đổi VI | 日本語)
start bao-cao\replay_des_4lines.html

# 2. Slide 10 trang báo cáo phương án (bản tiếng Việt & bản tiếng Nhật)
start "bao-cao\TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx"
start "bao-cao\TinhtoanthietbiCTU_AMM_AGV-4 line AMS - JP.pptx"

# 3. Báo cáo kiểm toán BOM & nghiệp vụ HTML v2
start bao-cao\ban-do-lien-ket-v2.html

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
# 1. Chuẩn hóa BOM & sinh báo cáo kiểm toán -> phan-tich\cleaned_bom_4lines.xlsx + bao-cao\ban-do-lien-ket-v2.html
python -X utf8 phan-tich\audit_and_build.py
python -X utf8 phan-tich\build_html_v2.py

# 2. Chạy toàn bộ mô phỏng DES (dùng --refresh-init-and-traces ~2 phút nếu chỉ làm mới Q5 tồn đầu N1 & 7 trace 5 ngày)
python -X utf8 mo-phong-des\des_engine.py

# 3. Đóng gói lại trình xem song ngữ bao-cao\replay_des_4lines.html (tích hợp sẵn bộ chạy DES trong trình duyệt cho tab "Thử chỉnh số xe")
python -X utf8 mo-phong-des\build_replay.py

# 4. Sinh đồng thời cả 2 bộ slide 10 trang tiếng Việt & tiếng Nhật vào bao-cao\
python -X utf8 phan-tich\build_slides.py

# 5. Chạy toàn bộ 50 bài test tự động (33 test DES/Playwright E2E + 17 test BOM/HTML v2/OOXML/ngôn từ) & kiểm tra lint
python -X utf8 -m unittest discover -s mo-phong-des -p "test_*.py" -v
python -X utf8 -m unittest discover -s phan-tich -p "test_*.py" -v
python -X utf8 -m ruff check --select F,E9 project_paths.py domain_rules.py assets-3d\generate_assets.py phan-tich\*.py mo-phong-des\*.py mo-phong-des\des\*.py
```

---

## Tóm tắt kết quả DES v4.0 (`mo-phong-des/des_summary.txt`)

Cấu hình chạy: **5 ngày làm việc liên tiếp (`Ngày 1 (T2)` → `Ngày 5 (T6)`) = `136.850 s` thời gian chạy máy** (`5 × 238 × 115 s`, đồng hồ thực tế `07:45–17:15` với 3 khung nghỉ `10:00–10:10`, trưa `11:30–12:30`, `15:00–15:10` mà **line và xe cùng tạm dừng đồng bộ** theo xác nhận khách hàng) × **5 random seeds (`11, 22, 33, 44, 55`)**, mô phỏng trực tiếp trên **mạng `594` ô `ControlPoint` (~2,0 m, sức chứa 1 xe/ô, khoảng cách tối thiểu `1,760 m` tại `CTU_EN_0 ↔ CTU_B_0_3`; mạng 1 line `FUSER` là `543` ô)** khớp 1:1 `Total layout.2` và mặt bằng kho AMS dọc PTHTCT, bảo toàn chính xác 6 trạng thái FlexSim (`maxStateErr = 0,0 s`, `sameProcViol = 0`, `UT_stops = 2.570`), bảo toàn tồn vỏ **`HAN_C棚` chuẩn `PA 2` (`96` vỏ)** và đạt **`0` va chạm / `0` vượt xe / `0` bước nhảy bãi đỗ FIFO CTU, AGV & AMM** khi quét toàn bộ trace 5 ngày trên tất cả kịch bản.

### 1. Kiểm tra file nguồn duy nhất `Dữ liệu mô phỏng 4 line 1 (2).xlsx`

- **Bản chính thức đang chạy DES v4.0 (`2026-12-19`):** SHA-256 `e1fc988b38132522` (`2.461.985 B`, 8 sheet, `CorruptLoad=0`), `0` lỗi công thức `#`, `0` link ngoài / `VLOOKUP`, `0` mã trùng cờ `CTU+AGV`, `0` lỗi chính tả `SDT19`, đọc cột hoàn toàn theo tên tiêu đề (`CTU/AGV/AMM` đồng nhất `30 m/phút`, `Z = 127 s`, `M = 500` thùng ngưỡng nền, `AB = 537` phương án `1 line FUSER 238/ca`, `AC = 843` phương án `4 line PA B 238/ca`; sheet `Tổng hợp` chốt `Max 3/10`, tách rõ 2 bảng sạch `G26:U113` & `G116:U139`, `0` dấu gạch ngang `—`).
- Quãng đường & thời gian vòng trung bình theo tải thùng (tất cả ở **`30 m/phút`**): `CTU = 314,20 m` (`628,4 s`), `AGV = 245,04 m` (`490,1 s`), `AMM = 332,93 m` (`665,9 s`).
- Mức sàn tính tay (100% bận, chưa tính chờ/tắc): `ACR = 6,41`, `CTU = 12,72` (gồm sạc `20 s`), `AGV = 14,11` (nếu chạy lẻ 1 thùng), `AMM = 1,04` (nếu chạy lẻ 1 hộp).

### 2. Đối chuẩn với FlexSim 2025 (`23 mã FUSER`, `Takt = 115 s`, `Trigger = 8`)

| Kịch bản | Kết quả DES v4.0 | Tham chiếu FlexSim 2025 (`Ảnh FlexSim.xlsx`) |
| --- | --- | --- |
| `1 ACR + 1 CTU` | Dừng line tại `11.155,0 s` (`3V2ND25730 / STD15`), `9` chuyến/5 ngày, active `CTU = 65,0%`, `ACR = 19,7%` | Dừng line tại `7.047,93 s`, `CTU = 73,79%`, `ACR = 17,77%` |
| `3 ACR + 5 CTU` | `0` dừng line, `181` chuyến/5 ngày, `equiv + homeBlk`: `CTU = 84,3%`, `ACR = 69,7%` | `0` dừng line, `CTU = 77,22–83,16%`, `ACR = 64,5–67,96%` |

### 3. Các phương án cấu hình 4 Line AMS & 1 Line FUSER — Đồng nhất `30 m/phút`, AGV gom `2×Takt` cùng nhánh (`0%` chờ gom), AMM gom `≤ 6` cùng nhánh (`0` vi phạm chéo nhánh)

| Cấu hình | `(ACR, CTU, AGV, AMM)` | Tổng xe | Tỷ lệ bận `U` (`ACR/CTU/AGV/AMM`) | Kẹt `CTU` | Sản lượng thực tích TB / ngày (`/238` · phút dừng) | Lưu lượng cửa cuốn |
| --- | :---: | :---: | :---: | :---: | :--- | :---: |
| **Chỉ 1 line `FUSER` — Chỉ xuất hàng** (`X=59,2m`) | `(3, 5, 3, 1)` | **12** | `43,1 / 49,0 / 58,8 / 6,2%` | `2,8%` | `FUSER 234,0` (`7,4 ph`) | `45,7/h` (đỉnh `61/h`) |
| **Chỉ 1 line `FUSER` — Thực tế** (`Inbound 75`, `CTU 95%`, `X=59,2m`) | `(4, 6, 4, 1)` | **15** | `56,2 / 44,1 / 45,3 / 6,2%` | `5,3%` | `FUSER 235,8` (`3,9 ph`) | `46,5/h` (đỉnh `62/h`) |
| **Chỉ 1 line `FUSER` — Dự phòng rộng** (`Inbound 75`, `CTU 95%`) | `(5, 7, 5, 2)` | **19** | `45,2 / 38,1 / 36,4 / 3,1%` | `4,7%` | `FUSER 236,9` (`1,9 ph`) | `46,6/h` (đỉnh `63/h`) |
| Đối chiếu FlexSim cũ (4 line) | `(3, 5, 10, 1)` | 19 | `80,5 / 99,6 / 40,9 / 12,7%` | `7,9%` | Thiếu nặng (`4.005,0` lượt/5 ngày) | `84,0/h` (đỉnh `105/h`) |
| Thử giữ kệ cũ (3 th CTU / 2 th AGV) | `(9, 25, 16, 2)` | 52 | `71,1 / 62,2 / 77,8 / 16,2%` | `13,3%` | `471,8` lượt dừng/5 ngày | `229,5/h` (đỉnh `257/h`) |
| **Phương án A — Chỉ xuất hàng** (`Inbound 0`, `CTU 100%`) | `(9, 25, 15, 2)` | **51** | `71,7 / 62,7 / 81,7 / 16,2%` | `13,4%` | `F 236,6 (2,4p)` · `C 229,7 (15,6p)` · `D 223,6 (27,3p)` · `I 226,6 (21,8p)` | `228,4/h` (đỉnh `256/h`) |
| **Phương án B — Đề xuất thực tế** (`Inbound 300`, `CTU 95%`) | `(14, 27, 16, 2)` | **59** | `74,2 / 61,5 / 77,7 / 16,4%` | `16,7%` | `F 236,2 (3,4p)` · `C 223,8 (27,1p)` · `D 219,5 (35,2p)` · `I 222,0 (30,4p)` | `224,8/h` (đỉnh `257/h`) |
| **Phương án C — Dự phòng cao** (`Inbound 516`, 2 đợt, `CTU 90%`) | `(18, 30, 17, 2)` | **67** | `73,5 / 57,1 / 72,4 / 15,6%` | `18,3%` | `F 232,8 (9,8p)` · `C 209,4 (54,7p)` · `D 212,2 (49,4p)` · `I 213,0 (47,8p)` | `215,7/h` (đỉnh `247/h`) |

*(Lưu ý từ mô phỏng 19/12: khi đồng nhất `30 m/phút` cho cả 3 đội xe và gom runtime cùng nhánh, `AGV` (`2×Takt = 230 s`, `batch_wait = 0,00%`) đạt cỡ mẻ `1,41` thùng/chuyến nên `16 AGV` giảm tải xuống còn **`77,7%`**, `CTU` giảm còn **`61,5%`** (`27 xe`), và `AMM` (`≤ 6` mã cùng nhánh) đạt **`6,00`** hộp/chuyến với tải **`16,4%`** ở `2 xe` (`33,3%` nếu `1 AMM`). Cả `AGV` và `AMM` đạt `0` vi phạm gom chéo nhánh; tồn tối thiểu `HAN_C棚` PA 2 đạt `93–94/96`.)*

#### Đối chiếu thời gian cấp hàng (PHÚT), Quản lý từng xe (B4), Cây cải thiện (trần 10 th/K) & Đối sách 1 / 2 cho PA B 59 xe

- **Thời gian chờ cấp thực tế (`TB / 95% chuyến`, đơn vị PHÚT):**
  - **1 line `FUSER` (15 xe):** `CTU = 12,46 / 16,76 ph` · `AGV = 6,08 / 9,02 ph` · `AMM = 14,05 / 17,59 ph` (kẹt CTU `5,3%`).
  - **4 line PA B (59 xe):** `CTU = 15,09 / 20,68 ph` · `AGV = 8,25 / 12,84 ph` · `AMM = 15,05 / 20,21 ph` (kẹt CTU `16,7%`, `AGV_BATCH_WAIT = 0,00%`).
  - **Theo từng line (PA B 59 xe, `TB / 95%` phút):** `FUSER` (`CTU 13,39/17,65`, `AGV 6,43/9,86`, `AMM 12,22/14,75`) · `DLP` (`14,43/20,06`, `8,61/12,91`, `14,36/19,11`) · `CONVEYING` (`15,78/20,82`, `8,07/12,22`, `17,19/20,39`) · `IMAGE` (`17,46/23,37`, `9,66/14,39`, `18,99/23,65`).
  - **Chu kỳ 1 vòng & Quản lý từng xe cụ thể (PA B 59 xe — Bảng B4):**
    - `ACR (14 xe)`: `56,1–57,6` chuyến/ngày · vòng `5,96 / 7,41 / 10,16 ph` (TB/95%/Max) · bận `73,3–75,0%`.
    - `CTU (27 xe)`: `17,9–18,2` chuyến/ngày · vòng `14,98 / 20,06 / 30,03 ph` (kẹt đường `3,60 ph` + lỗi nhỏ `0,60 ph`) · bận `60,8–62,1%`.
    - `AGV (16 xe)`: `22,5–22,8` chuyến/ngày · vòng `14,87 / 19,61 / 31,11 ph` (`1,41` th/ch, `0,00 ph` chờ gom) · bận `77,1–78,2%`.
    - `AMM (2 xe)`: `2,9` chuyến/ngày · vòng `25,55 / 29,37 / 38,29 ph` (`6,00` hộp/ch cùng nhánh) · bận `16,3–16,5%`.
- **So sánh Cây cải thiện (trần tối đa `10 thùng/K` theo sheet `Tổng hợp` chốt 19/12) & 2 Đối sách chuyên biệt trên PA B 59 xe (giữ nguyên `+2×Takt` trên toàn cục):**
  - **Tầng 0 (Chuẩn hiện tại `+2×Takt`):** `CTU blk 16,7%` · `F 236,2 (3,4p)` · `C 223,8 (27,1p)` · `D 219,5 (35,2p)` · `I 222,0 (30,4p)` / `238`.
  - **Tầng 1 (Thêm `+1` thùng cục bộ `14` mã nóng trong trần `≤10 th/K`):** `CTU blk 17,0%` · `F 236,3 (3,0p)` · `C 231,3 (12,7p)` · `D 223,7 (27,2p)` · `I 224,7 (25,4p)` (`371,4` lượt dừng/5 ngày).
  - **Tầng 2a (0 thùng thêm · Thêm hốc tránh AGV tại hành lang `DLP` & `CONVEYING`):** `CTU blk` giảm còn **`9,8%`** · `F 235,8 (4,0p)` · `C 229,1 (17,0p)` · `D 227,4 (20,2p)` · `I 233,0 (9,4p)` (`329,2` lượt dừng).
  - **Tầng 2b (Kết hợp Tầng 1 trần `10 th/K` + Tầng 2a hốc tránh AGV):** `CTU blk 10,2%` · `F 236,3 (3,1p)` · `C 233,2 (9,0p)` · `D 230,8 (13,6p)` · `I 234,2 (7,2p)` (`200,8` lượt dừng).
  - **Đối sách 1a (Buffer đầu ngày nửa ca `3,8h` · `+169` thùng AGV tại 6 cặp K tắc nặng):** `CTU blk 13,4%`, `AGV U` giảm mạnh còn `54,7%` · `F 236,6 (2,5p)` · `C 229,0 (16,9p)` · `D 225,3 (24,2p)` · `I 224,4 (25,8p)`.
  - **Đối sách 1b (Buffer đầu ngày đủ cả ngày `7,6h` · `+308` thùng AGV tại 6 cặp K tắc nặng):** `CTU blk 11,1%`, `AGV U` còn **`42,5%`** · `F 236,3 (3,1p)` · `C 230,3 (14,6p)` · `D 233,9 (7,6p)` · `I 231,6 (11,9p)`.
  - **Đối sách 2a (Nâng riêng `217` mã gây lỗi lên `×4 Takt`, chỉ thêm `+6` thùng toàn xưởng):** `F 237,0 (1,6p)` · `C 234,5 (6,6p)` · `D 232,9 (9,7p)` · `I 233,2 (9,2p)` (`135,8` lượt dừng).
  - **Đối sách 2b (Nâng riêng `217` mã gây lỗi lên `×6 Takt`, chỉ thêm `+10` thùng toàn xưởng):** **`F 237,5 (0,6p)` · `C 236,7 (2,3p)` · `D 235,4 (4,7p)` · `I 235,8 (4,0p)`** (`55,4` lượt dừng).
  - **Kết hợp Đối sách 1a (`3,8h`) + Đối sách 2b (`×6 Takt` riêng `217` mã lỗi):** **`F 237,7 (0,4p)` · `C 236,9 (1,9p)` · `D 235,6 (4,4p)` · `I 235,7 (4,1p)`** (`46,8` lượt dừng).
  - **Kết hợp Đối sách 2b (`×6 Takt`, `+10 th`) + Hốc tránh AGV (`DLP` & `CONVEYING`):** `CTU blk 10,6%` · **`F 237,6 (0,6p)` · `C 237,2 (1,3p)` · `D 237,6 (0,7p)` · `I 237,6 (0,7p)` / 238** (`16,4` lượt dừng/5 ngày!).

- **Số lượng thùng trên line ở tốc độ đồng nhất `30 m/phút` & ngưỡng 1 mã (`Cột M` — nền; `Data!AB = 537` / `Data!AC = 843` cho mục tiêu `238 máy/ca`):**
  - Tổng 4 line nền (`488` mã) = **`500` thùng** (`75` Cellcon · `197` Oricon · `228` Ngoài Oricon; `482` mã 1 thùng + `6` mã 2–5 thùng):
    - **`FUSER` (`127` mã):** `17` Cellcon + `43` Oricon + `67` Ngoài Oricon = **`127` thùng** (`127/127` mã giữ 1 thùng).
    - **`CONVEYING ASSY` (`139` mã):** `23` Cellcon + `65` Oricon + `61` Ngoài Oricon = **`149` thùng** (`5` mã >1 thùng: `K6 3V2L700140 = 5`, `K11 3V2ND29010 = 3`, `K18 3V2XC29011 = 3`, `K7 3V2ND00080 = 2`, `K12 3V2ND29040 = 2`).
    - **`DLP` (`125` mã):** `19` Cellcon + `49` Oricon + `59` Ngoài Oricon = **`127` thùng** (`1` mã >1 thùng: `K15 3V2L712010 = 3`).
    - **`IMAGE` (`97` mã):** `16` Cellcon + `40` Oricon + `41` Ngoài Oricon = **`97` thùng** (`97/97` mã giữ 1 thùng).
  - **Phương án hội tụ `238 máy/ca` (`layout_boxes_238_plan.json` & bảng `Tổng hợp!G26:U113` / `G116:U139`):**
    - **`1 line FUSER` (15 xe · `Data!AB`):** vòng 4, `+37` thùng (`37` mã) → `537` tổng (`164` trên `FUSER`), `FUSER = 237,96/238` (thấp nhất `237`, `0,0 ph/ngày` dừng, `2/20` K vượt trần `10`: `K3=11`, `K13=11`).
    - **`4 line PA B` (59 xe · `Data!AC`):** vòng 7, `+343` thùng (`338` mã) → **`843` tổng**, **4/4 line = `238,00/238`** (thấp nhất `238`, `0` dừng, `28/80` K vượt trần `10/3`).
  - **Q6 (Thu gọn giá sau trên PA B 59 xe · chế độ dừng line thực tế):** `Linh hoạt` và `Chỉ 1 giá 3 tầng` cho kết quả **như nhau (`537,8` lượt thiếu, sớm nhất `690 s`)**; còn ép cứng `3/2` cũ tăng lên **`637,8` lượt thiếu** (`+100,0`).
- **Q7 (Quy tắc gọi hàng đặt thùng lên bàn Takt 115 s trên PA B 59 xe):**
  - `Đặt thùng lên bàn (+2×Takt, 482 mã 1 thùng + 6 mã đệm 2–5 thùng)`: **`537,8` lượt thiếu/5 ngày** (`CTU LT = 905,4 / 1.240,5 s`, `AGV 95% = 770,2 s`, `AMM 95% = 1.212,7 s`).
  - `Đối chiếu cách cũ (legacy_piece)`: **`0,0` dừng (`0/5`)** (`CTU LT = 933,8 / 1.286,9 s`, `AMM avgB = 5,97`, `AMM U = 15,9%`).
  - `Ép cứng chỉ 1 thùng/mã (box_place_1box)`: **`1.373,0` lượt thiếu/5 ngày** (`5/5`, sớm nhất `345 s`).
- **Độ nhạy chính (chi tiết xem `mo-phong-des/des_summary.txt` hoặc tab `Bảng số liệu` trong `replay_des_4lines.html`):**
  - **Nhập kho dùng chung `ACR`:** `0 th/ngày → 9 ACR` (`74,4%`), `150 th/ngày → 11 ACR` (`79,0%`), `300 th/ngày → 14 ACR` (`76,9%`, chia Block 50:50 = `7+7` đạt `77,1%`), `516 th/ngày → 18 ACR` (`77,2%`).
  - **Băng tải xuất kho (`97 s` vs `194 s`), sức chứa vật lý `20 thùng` & luồng `HAN-CON`:** đổi `97 → 194 s` làm `CTU avg_LT` tăng `756,0 → 852,7 s`, không đổi số xe; tải cấp `HAN-CON` là `5,96` chuyến/ngày (tồn tối thiểu `93–94/96`, `0` lần chặn ngược ACR ở PA A/B/C).
  - **Quy tắc gom `AGV` (`2×Takt` cùng nhánh, `30 m/phút`) & vị trí sạc `A`:** xuất phát tại vòng vàng `A` sát cửa cuốn (`X/Y` `235–263 m`), gom tối đa `3` thùng **khác công đoạn cùng nhánh** trong cửa sổ `2×Takt (230 s)` (`k × 100 s`, `batch_wait = 0,00%`) cho cỡ mẻ TB `1,61` th/chuyến (ở grid 28 CTU) và `1,41` th/chuyến (PA B) → `15 AGV` bận `78,3%`, `16 AGV` bận `73,8%` (PA B `77,7%`), `17 AGV` bận `69,4%` (đối chiếu chờ gom 300 s cũ đạt `2,08` th/chuyến và `66,4%` ở 16 xe; tức thời 0 s cũ `1,55` và `75,5%`; chạy lẻ 1 thùng cần `27 AGV` và đẩy cửa cuốn lên `279,7/h`, đỉnh `315/h`).
  - **Tỷ lệ lỗi & thời gian sạc `CTU` (`30 m/phút`):** sạc `10 s` (`65,2%`) < `20 s` (`66,7%`) < `30 s` (`68,7%`) ở `25 CTU`; độ sẵn sàng `100% → 25 CTU` (`66,7%`), `95% → 27 CTU` (`66,0%`), `90% → 29–30 CTU` (`66,8% / 64,7%`).
  - **Thao tác `AMM` (`127 s/cellcon`, tối đa `6` mã cùng nhánh, `30 m/phút`):** `1 AMM max 6` (`33,3%`) < `max 5` (`36,9%`) < `KDC cũ 60/60/60 1×` (`42,7%`) < `mở nắp mỗi điểm dừng` (`48,8%`); khuyến nghị **`2 AMM`** dự phòng `N+1` (`16,6%`).
  - **Tồn kho đầu Ngày 1 (Q5 — thử trên PA B `59 xe` · chế độ dừng line thực tế):**
    - `Đầu Ngày 1 = 0` (trống trơn 488 mã): băng tải xuất kho bão hòa `20/20` thùng, mất **`244,7 phút`** cấp đủ thùng đầu tiên cho 4 line (`FUSER 239,7 / CONVEYING 244,7 / DLP 240,9 / IMAGE 221,7 phút`), `34.631,4` lượt thiếu (`day1 = 33.638,8`, `day2to5 = 992,6`).
    - `Đầu Ngày 1 = Sẵn 1 thùng/mã`: chạy ngay `07:45` (`0 phút` chờ), `1.267,6` lượt thiếu (`day1 = 114,0`, `day2to5 = 1.153,6`).
    - `Đầu Ngày 1 = Đủ ngưỡng PULL ổn định (+2×Takt)`: chạy ngay `07:45`, `537,8` lượt thiếu (`day1 = 107,2`, `day2to5 = 430,6`).

---

## Tài liệu gốc nội bộ, bản báo cáo trên Google Drive & Kho tài liệu NAS PTHTCT

Thư mục dự án trên Google Drive: https://drive.google.com/drive/folders/1_vLT_N-QY_rYSoR1lzLm-dhhGhZuIXhn

Vì repo GitHub để chế độ Public cho tiện đồng bộ mã nguồn, các tài liệu nội bộ công ty, video nặng và bản sao thành phẩm phát hành được lưu đồng bộ trên Google Drive riêng tư (đã đối chiếu khớp 100% dung lượng byte ngày `2026-12-19`):
- **Thư mục `bao-cao/` (8 file thành phẩm đã đồng bộ khớp 100% dung lượng byte ngày `2026-12-19`):** https://drive.google.com/drive/folders/1XVbC0kmEEA7rk8_Fw_ZY17iSblFGLIpZ
  - [`replay_des_4lines.html`](https://drive.google.com/file/d/1a3luNXR1GxC9Ts9HTkX5UooalRcyDLiO/view) *(`6,72 MB` · `7.047.853 B`)*
  - [`Dữ liệu mô phỏng 4 line 1 (2) - Đã điền cột L.xlsx`](https://drive.google.com/file/d/1AZLFcGz-Su6IPrV-jxLofIMKq6drJhfm/view) *(cục bộ, NAS & Drive khớp byte: `2.461.985 B`, SHA-256 `e1fc988b38132522`, `M = 500`, `AB = 537`, `AC = 843`, `G26:U113` & `G116:U139`)*
  - [`Bang_so_luong_thung_tren_line_theo_K.xlsx`](https://drive.google.com/file/d/10krZBLdD1pCm2G62kHx3QHLyFNvxPqYg/view) *(`83.133 B`, 4 sheet)*
  - [`ban-do-lien-ket-v2.html`](https://drive.google.com/file/d/12ow-ucN4LRJyQBEQtal1NAcI3G2hVd3_/view) *(`2.143.685 B`)*
  - [`TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx`](https://drive.google.com/file/d/1nZM8en5MFE6ZssQQJWiCzMwCNCbv5Ngw/view) *(`2.986.736 B`, 10 trang)*
  - [`TinhtoanthietbiCTU_AMM_AGV-4 line AMS - JP.pptx`](https://drive.google.com/file/d/1o6s1qbLZ8ek5OxAV2ib1145nyy-QTK9D/view) *(`3.183.991 B`, 10 trang)*
  - [`Bao_cao_nguong_ton_kho_va_gom_nhom_cap_phat.pptx`](https://drive.google.com/file/d/1brBePSycE0lnzZcIgXJQ5ad_t08bcYnD/view) *(`592.931 B`, 5 trang VI)*
  - [`Bao_cao_nguong_ton_kho_va_gom_nhom_cap_phat - JP.pptx`](https://drive.google.com/file/d/1UTHTItnJtlhcZ5Jp67WbGJZ75dFUPc8E/view) *(`614.441 B`, 5 trang JP)*
- **Gói 29 tài liệu gốc PTHTCT + PULL (`44,30 MB`, chặn trong `.gitignore`):** [`tai-lieu-mo-phong-full_2026-12-12.zip`](https://drive.google.com/file/d/1vhdP81D2Fh3MEUMqwkF3M3Zdw3uNNGAo/view) — tải về giải nén thẳng vào thư mục gốc dự án để có đủ `tai-lieu-mo-phong/01-*`..`04-*` (xem mục lục trong `tai-lieu-mo-phong/README-DOC-HIEU.md`).
- **Video nặng (chặn trong `.gitignore` `*.mp4` / `*.zip`, đã lưu đủ trên Google Drive):**
  - [`AMS_FUSERライン動画.zip`](https://drive.google.com/file/d/1SaCUQP6bQ-729T9qYw12KqIWp8oU9cRc/view) (`626,52 MB` · `656.953.459 B`, chứa video quay line thực tế `AMS_FUSERライン動画.mp4` — thêm ngày `2026-12-15`)
  - [`Mô phỏng 4 công đoạn line AMS-20261203_093537-Meeting Recording.mp4`](https://drive.google.com/file/d/1G6_9Accszy1u2cuYC447JY-M8CUNbzUA/view) (`103,70 MB` · `108.737.405 B`, video họp đối chuẩn FlexSim)

### Kho tài liệu gốc phòng PTHTCT trên NAS nội bộ công ty

> **Đường dẫn NAS (chỉ truy cập được trong mạng nội bộ công ty):**
> `\\fstvn01\Data\10_Production Engineering Department(製造技術部)\02.製造技術課\PE Dept\13. TRAINNING-教育\5. Tài liệu đào tạo phòng PTHTCT`

Đây là kho tài liệu tham chiếu gốc rất đầy đủ (`21` thư mục con, gần `800` file kỹ thuật, bản vẽ, video hiện trường và báo cáo thực nghiệm) dùng để tra cứu sâu khi cập nhật mô phỏng hoặc đối chiếu hiện trường:
- **Layout & Mô phỏng:** `Layout\` (`71` file — chứa bản gốc cập nhật `Dữ liệu mô phỏng 4 line 1 (2).xlsx`, `Layout tổng`, `hình thái layout cơ bản`, `Mô phỏng`), `FlexSim\` (`32` file — thư viện, dự án mô phỏng, hướng dẫn FlexSim bản quyền), `Báo cáo thực nghiệm\` (`3` báo cáo so sánh hình thái layout line Fuser AMS & Spica), `Tài liệu Layout Spica\` (`16` file), `xem xét đề án cải tiến line Iris\` (`4` file).
- **Thiết bị tự động, Thùng & Kho AMS:** `Thiết lập AGV (CTU)\` (`17` file — Matecon, map CTU), `Tài liệu AMM\` (`15` file — bản vẽ bàn tích hợp AMM, phương án Cell Ori), `Quản lý nhập xuất kho AMS\` (`16` file — luồng nhập xuất & hướng dẫn quản lý LK), `Tài liệu hệ thống AMS\` (`10` file — tổng quan nhà máy thông minh & thay đổi thiết kế AMS), `Tài liệu về Oricon, Hancon, Cellcon\` (`15` file), `Nghiệp vụ đối với ORICON\` (`1` slide lưu trình tại KDTVN), `File tổng hợp báo giá bộ nâng hạ chuyển Kit\` (`6` file báo giá vật tư khung/ray).
- **Hệ thống CNTT, Vận hành & Tư liệu hiện trường:** `Tài liệu về Opcenter\` (`16` file — APS, check thực tích, đóng ô kệ InterStock), `Hệ thống BOP\` (`41` file — PLM-TC24, tài liệu BOP), `OSS\` (`17` file — tổng quan & Q&A hệ thống OSS), `Đào tạo Smartphone\` (`17` file — PLC, đổi Takt/ID công đoạn, lý lịch SX), `Cải tiến phần mềm Program\` (`6` file — tem/phiếu EDI), `Hoạt động WG\`, `Lịch sử công đoạn điều chỉnh\`, `Ollo Factory\` (`14` video công đoạn), `Anh_PTHTCT\` (`474` ảnh/video thực tế hiện trường, gồm cả `Video gửi Hanazaki-san`).

---

## 5 điểm cần xác nhận trước khi khóa đơn đặt hàng *(chi tiết 6 vấn đề trọng tâm và 5 mục chốt họp xem tại tab `Điểm vấn đề` trong `bao-cao/replay_des_4lines.html`)*

1. **Xử lý nhóm mã chạy siêu nhanh dưới công thức `Đường thông + 2×Takt` (`30 m/phút` toàn bộ) & chọn đối sách dừng line:** 4 mã dẫn đầu ở nền `M = 500` thùng là `3V2L700140 = 5`, `3V2ND29010 = 3`, `3V2XC29011 = 3`, `3V2L712010 = 3` (tổng `482` mã 1 thùng + `6` mã đệm); vì kẹt 1 làn làm độ trễ thực tế 95% của CTU đạt `20,68 ph` vượt biên `+2×Takt (230 s)`, cần chốt áp dụng **Đối sách 2b (`×6 Takt` riêng `217` mã lỗi, `+10` th) + hốc tránh AGV** (giảm xuống `16,4` lượt dừng/5 ngày) hoặc bố trí lại layout theo **`Data!AC = 843` thùng** (`28/80` K > `10/3` để đạt `238,00/238`).
2. **Chốt số xe AGV dưới quy tắc gom `2×Takt` cùng nhánh (`30 m/phút`) & sản lượng nhập kho `ACR`:** ở `PA B (16 AGV)` cỡ mẻ thực tế đạt `1,41` th/chuyến và tải **`77,7%`** (ổn định < `80%`), `17 AGV` hạ xuống `69,4%` (grid 28 CTU); cần rà soát nhân công xếp/dỡ cho `544 thùng AGV/ca` và chốt mức nhập kho `ACR` (`0 → 9`, `300 → 14`, `516 → 18` xe).
3. **Cân bằng điện năng sạc `20 s/chuyến` & kế hoạch khắc phục lỗi `CTU`:** xác nhận cân bằng pin `20 s` với NCC thiết bị, số cọc sạc thực tế và lộ trình nâng độ ổn định `CTU` từ mức chạy thử `27,3%` (`3/11 OK`) lên `90%–95%`.
4. **Chốt tham số đầu vào còn mở:** băng tải xuất kho (`97 s` hay `194 s`), thao tác `AMM` (`127 s` Excel vs `180 s` kỹ thuật), và chính sách chạy nạp đệm/sạc pin trong giờ nghỉ trưa `11:30–12:30`.
5. **Kiểm tra mặt bằng thực tế & cơ hội Kaizen:** xác nhận cửa cuốn **`224,8 lượt/giờ` (đỉnh `257/giờ`)** + giao cắt hành lang `EV` với xe thành phẩm, diện tích bãi đậu `27 CTU + 16–17 AGV`, tầm với tầng 3 bàn `BVL-BTT-001-A` (`~1.404 mm` so với `1.300 mm` của `AMM`), lòng line `0,86 m` / lối thoát `600 mm` và cơ hội bố trí hốc tránh `AGV` tại `DLP` & `CONVEYING`.
