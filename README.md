# PM_mophongLayoutAMS — Kiểm toán dữ liệu, Bộ Asset 3D & Mô phỏng DES 4 Line AMS

Dự án phân tích dữ liệu cấp linh kiện, dựng bộ tài sản 3D tỷ lệ 1:1 theo hiện trường KDTVN, chạy mô phỏng sự kiện rời rạc (Discrete-Event Simulation — **DES v4.0** trên mạng lưới `ControlPoint 2,0 m` 1 làn không vượt theo kiểu FlexSim) và xuất báo cáo / slide thuyết trình song ngữ Việt–Nhật cho **4 dây chuyền lắp ráp chữ U độc lập xếp lưới 2×2**:

- **Nhánh trên:** `FUSER` (127 mã · 196,77 thùng/ngày) → `CONVEYING ASSY` (139 mã · 353,23 thùng/ngày)
- **Nhánh dưới:** `DLP` (125 mã · 418,36 thùng/ngày) → `IMAGE` (97 mã · 126,71 thùng/ngày)
- **Quy mô chuẩn:** 20 nhân công/line (tổng **80 người**), 20 giá `STD`/line (tổng **80 cụm giá**), `Takt = 115 s`, sản lượng **238 cụm/ngày 7,6 giờ** (`27.370 s`), 19,5 m × 5,2 m mỗi line.
- **Tổng tải BOM (khớp 100% `Total纏め`):** **488 mã** · **1.095,07 thùng/ngày** (`144,09 thùng/giờ`):
  - `CTU` (`Oricon/Hancon`): **189 mã** · `516,27 thùng/ngày` (`67,93 thùng/giờ`)
  - `AMM` (`Cellcon`): **75 mã** · `35,01 thùng/ngày` (`4,61 thùng/giờ`)
  - `AGV` (`非Oricon`): **224 mã** · `543,79 thùng/ngày` (`71,55 thùng/giờ`)

> **Nguồn chuẩn duy nhất (Single Source of Truth):** Toàn bộ dự án (bảng BOM `cleaned_bom_4lines.xlsx`, báo cáo kiểm toán `bao-cao/ban-do-lien-ket-v2.html`, bộ mô phỏng `des_engine.py`, trình xem 2D/3D song ngữ `bao-cao/replay_des_4lines.html`, bộ slide 10 trang VI + JP, và 2 file Excel xuất cột `L` / chi tiết `K1–K20`) **chỉ dựa trên duy nhất file khách hàng `tai-lieu-mo-phong/00-du-lieu-khach-hang/Dữ liệu mô phỏng 4 line 1 (2).xlsx`** (`2.466.664 B`, SHA-256 `fcd4fbb638b6ad31`, luôn giữ nguyên bất biến; đường dẫn toàn dự án quản lý tập trung tại `project_paths.py`).
>
> **✅ Đã hoàn tất nâng cấp theo biên bản họp `20261217 Họp mô phỏng 4 line Iris.xlsx` & ảnh thực tế hiện trường (`45/45` test PASS, `ruff` sạch):**
> 1. **Giữ bất biến 100% công thức ngưỡng gọi hàng `+2×Takt (+230 s)` & `AMM max 5`** tại `domain_rules.py` (`481` mã 1 thùng + `7` mã đệm 3–5 thùng = `506` thùng 4 line / `127` thùng `FUSER`, không tự ý thay đổi).
> 2. **Bật chế độ dừng dây chuyền thật (`line_wait_on_stockout=True`):** khi bất kỳ mã nào trên 1 line cạn tồn, toàn bộ line đó dừng sản xuất chờ hàng về (các line khác và đội xe vẫn chạy bình thường), đo trực tiếp `Actual / 238 máy/ngày` và `Stoptime (phút/ngày)` cho từng dây chuyền.
> 3. **Công tắc 2 chế độ `4 Line AMS ⇄ Chỉ 1 Line FUSER` (Ảnh 2) & tuyến quay đầu dịch về sát `FUSER` (`X = 59,2 m`):** bật chế độ 1 line `FUSER` tự động ẩn 3 line kia và dịch tuyến quay đầu từ `X = 82,0 m` sang `X = 59,2 m` (mạng `535` ô, rút ngắn `45,6 m` lượt về, hiển thị vạch cam & mũi tên trên cả 3D/2D), kèm kịch bản `15 xe` (`4 ACR, 6 CTU, 4 AGV, 1 AMM`, `Inbound 75`, `CTU 95%`) và hỗ trợ chạy trực tiếp trong tab `Thử chỉnh số xe`.
> 4. **Bảng Kanban thực tích từng line (Ảnh 1) & nâng cấp cơ khí 3D theo hiện trường (Ảnh 3, 4, 5):**
>    - **Kanban thực tích:** `4` TV bảng điểm 3D gắn cột + đèn báo `Patlite` nháy đỏ khi `STOP` trên mô hình 3D, bảng thẻ Kanban trong cột phải, dải Kanban nổi (bật/tắt bằng nút `Kanban`) và nhãn Kanban 2D hiển thị `Plan / Target / Actual / Stoptime HH:MM:SS / RUN-STOP`.
>    - **Cầu gỗ trung chuyển bán thành phẩm (Ảnh 3, 4):** `72` cầu gỗ nâng (`y = 1,16 m`, mặt trắng viền gỗ nâu, 4 chân ống nhôm) nối giữa hai bàn xanh nằm ngay dưới ray khay KIT (`y = 1,328 m`) kèm mô hình bán thành phẩm trượt giữa `K_i → K_{i+1}` (dừng ngay khi line `STOP`).
>    - **Cặp giá sau đôi (Ảnh 5):** mỗi trạm `K` bố trí đúng **1 giá `2 tầng` mặt phẳng đen mờ + 1 giá `3 tầng` khung ống mở** (`10` thùng/trạm, cải tạo giá `2 tầng → tối đa 3 tầng` nâng lên trần `12` thùng/trạm không tốn thêm diện tích sàn).
> 5. **Tab phân tích chuyên sâu `Đối chiếu 1 line FUSER & Sản lượng (17/12)` trong `Bảng số liệu` (VI | 日本語):** gồm đủ 4 bảng: (A) Đối chiếu 1 line `FUSER` vs 4 line PA A/B/C sản lượng thực tích, (B) Thời gian cấp hàng `CTU / AMM / AGV` bằng **PHÚT** (Lý thuyết vs 1 line `FUSER` vs 4 line PA B: chờ cấp & vòng xe), (C) Nguyên nhân gốc (Top mã dừng kèm trần `12` thùng/K & Top cặp K chắn làn AGV), (D) Cây cải thiện 3 tầng (Tầng 0 chuẩn `+2×Takt` · Tầng 1 cải tạo `2T→3T` cục bộ · Tầng 2a thêm hốc tránh AGV tại `DLP`/`CONVEYING` · Tầng 2b kết hợp đưa cả 4 line lên **`235,7–236,5 / 238 máy/ngày`**).
>
> **⚠️ Hạng mục tùy chọn làm tiếp:**
> 1. *(Tùy chọn)* Nâng cấp `Bãi chờ AMM` sang mô hình tuần tự 1 chiều FIFO tương tự `CTU` và `AGV`.
> 2. *(Khi chốt phương án)* Đồng bộ lại `README.md`, slide PPTX VI/JP và tải các file cập nhật trong `bao-cao/` lên Google Drive.

---

## Điều kiện khách hàng & Bố cục 3 điểm sạc trên `Total layout.2`

Toàn bộ quãng đường trong sheet `Data` (`P/S`, `T/U`, `V/W`) được đo trực tiếp từ mặt bằng `Total layout.2` với **trục hành lang vàng `EV`** chia khu kho làm 2 nửa và **3 vị trí sạc pin 20 giây (kiêm điểm gốc/đỗ chờ)** của 3 đội xe:

1. **Điểm sạc `CTU` — Vòng tròn xanh dương `C` (`AR120`, bên trái `EV`):** nằm ngay dưới cụm `2` băng tải dọc xuất kho AMS (Block 3 và Block 2 xếp `8` dãy kệ dọc Bắc–Nam) và điểm nhận hàng `1`. Khi `CTU` về qua cửa cuốn (`30 → 31 → 32`), riêng **`CTU` dừng `13 s` trả vỏ Oricon rỗng tại điểm `32` (`空オリコン 引き取り口`, ô xanh lá)** rồi đi qua `33 → 34 → 35` vượt `EV` về sạc `20 s` tại vòng xanh dương `C`. Vòng chạy `P + S`: **`280,5–334,0 m`** (trung bình theo thùng `314,20 m`).
2. **Điểm sạc `AMM` — Vòng tròn xanh lá `A` (`AZ131`, bên trái `EV`, phía dưới nhánh `CTU`) & 3 cụm thiết bị Cellcon / `HAN_C棚` tách biệt:**
   - **Cụm A (Phía Bắc) — 4 giá `CELL-CON RACK` song song** (`2,90 × 0,52 × 2,60 m`, 12 tầng × 2 hàng = `24 mã / 288 hộp` mỗi giá → tổng `96 mã / 1.152 hộp` cho 75 mã `Cellcon`) + **1 robot 6 trục màu xám `CELL-入庫` chạy trên ray trượt dọc Bắc–Nam** nhận thùng `HAN-C` đầy trực tiếp từ băng tải dọc kho AMS (không dùng `CTU`).
   - **Cụm B (Phía Nam) — 1 giá `HAN_C棚` dài `7,0 m` theo chuẩn `PA 2`** (`Thông số giá Hancon rỗng.xlsx`): **1 hàng × 8 tầng trượt trọng lực 1 chiều Tây → Đông** (`3,76°`, bước `235 mm`, cao `2,56 m < 2,60 m`) lưu **`96` vỏ `空HAN-C` rỗng xếp ngang** (`639 × 434 × 183 mm`), nối bộ chuyển hướng chữ thập tím đầu Tây, 2 thang nâng PLC đầu vào/ra (đầu Đông giao ngang ở cao độ `600–1.000 mm`) và 16 cảm biến.
   - **Cụm C (Đối diện thang máy `EV3`, phía Đông hành lang vàng `EV`) — Trạm phân loại vỏ `空CELL-C分類位置` + `Baffa`:** robot 6 trục màu cam + máng 2 làn `P` (nhựa) / `S` (kim loại, phân biệt bằng mã QR cùng kích thước phủ bì `190 × 189 × 140 mm`) + băng tải đệm `Baffa` (đủ `6P`/`6S` đẩy vào `Elevator`, chưa đủ 6 hồi vỏ `空HAN-C` qua `Baffa`).
   - Khi `AMM` về qua `30 → 31 → 32` (không dừng ở `32`) → `33 → 34 → 35` vượt `EV`, xe rẽ xuống nhánh dưới (qua `Bãi chờ AMM` ở phía Bắc điểm sạc `A`) sạc `20 s` tại vòng xanh lá `A`, vòng phía Nam sang đầu Đông `HAN_C棚` (`HANC_LOAD`) kéo ngang vỏ `空HAN-C` rỗng rồi tiến sang mặt Đông 4 giá `CELL-CON` (`CELLCON_PICK`) gắp hộp và nhập tuyến ra. Vòng chạy `T + U`: **`309,3–371,9 m`** (trung bình `332,93 m`), tổng thao tác trọn gói **`127 s/cellcon`** (`điều kiện!A33`, `Data!X`).
3. **Điểm sạc `AGV` — Vòng tròn vàng `A` (`CH107`, bên phải `EV`, sát cửa cuốn `シャッタードア`, phía trên làn chính):** kẹp giữa mốc tổng vòng `250` (nhánh trên) và `237` (nhánh dưới). Khi `AGV` về qua cửa cuốn (`30 → 31 → 32` **chạy thẳng không dừng** → `33`), **AGV rẽ lên ngay tại điểm `33`** về thẳng vòng vàng `A` để sạc `20 s` mà không vượt `EV`, nên vòng chạy `V + W` chỉ dài **`235,0–263,3 m`** (trung bình `245,04 m`, ngắn hơn AMM `85,9 m/vòng`). Thời gian nhận hàng tại kho `100 s/thùng` (`điều kiện!A31`) + cấp và thu vỏ tại line `100 s/thùng` (`điều kiện!A32`).
4. **Quy tắc hành lang 1 làn không vượt (`ControlPoint 2,0 m` — cập nhật bãi đỗ tuần tự FIFO 2026-12-15):** tốc độ chuẩn **`25 m/phút`** (`0,4167 m/s`, `Total纏め!K4`), trong bãi đỗ chạy **`20 m/phút`** (`3,0 s/m`), sạc pin **`20 s/vòng`** (`Data!R`), `ACR` và `CTU` chạy **1 đổi 1**, `AGV` gom tối đa **3 thùng khác công đoạn** trong `300 s`, `AMM` chỉ dùng khay trên (1 thùng `HAN-CON` `639 × 434 × 183 mm` chứa tối đa 6 `Cellcon`). Công nhân (`K1–K10` mặt Nam, `K11–K20` mặt Bắc) đứng 2 mặt ngoài; toàn bộ hệ thống chạy **1 chiều trên mạng `586` ô `ControlPoint` (~2,0 m, sức chứa 1 xe/ô, khoảng cách tối thiểu `1,760 m`)** bao gồm cả mạng `ACR` Block 2 & 3 (kèm bãi đỗ ACR 2 hàng phía Đông `L4..E`), **bãi đỗ tuần tự 1 chiều FIFO `CTU` (9 làn × 4 ô = 36 ô) & `AGV` (6 làn × 5 ô = 30 ô)** rẽ vuông góc 90° dàn đều làn ngắn nhất tiến dồn kiểu domino (có vạch sơn đường vào/ra, ô đỗ và mũi tên 3D/2D), và tuyến `CTU + AGV + AMM` Tây → Đông xuyên giữa lòng 4 line. Không hai xe nào được xuyên qua nhau hay vượt nhau; mọi xe đang dừng cấp/thu hàng (`CTU 13 s` đổi đồng thời 2 tay trên/dưới, `AGV 100 s/thùng`, `AMM 82 s/hộp`), trả vỏ tại điểm `32` (`CTU 13 s`), sạc (`20 s`) hoặc dừng lỗi nhỏ trên line đều giữ chặt ô đường, buộc đoàn xe phía sau nối đuôi chờ theo đúng vật lý FlexSim. Chi tiết: mục 7 của `phan-tich/tham-so-nghiep-vu-chot.md`.
5. **Quy tắc kho AMS, băng tải 1 chiều, 2 máy Matecon, ACR càng trái & PULL gọn nhẹ `1,15 × P95` (cập nhật 2026-12-15):**
   - **Vòng băng tải kho AMS là 1 vòng tròn 1 chiều thuận chiều kim đồng hồ (`↻`)** (nhánh Tây `x = -64,0 m` chạy lên Bắc `↑` → cua Bắc `z = -20,85 m` sang Đông `→` → nhánh Đông `x = -62,4 m` chạy xuống Nam `↓` → cua Nam `z = +20,85 m` sang Tây `←`), bổ sung đủ tủ PLC đầu Bắc, đầu đọc QR Opcenter, nhánh `Cổng xuất NG` (2 th) & Pallet NG, khung băng tải viền kem + vách chắn mica trong suốt + tủ phụ hông vạch vàng bán nguyệt + hàng rào vàng quanh `OriconGate1`, và **2 bộ máy tính Matecon áp sát mặt Nam băng tải** (`Matecon ACR` bên trái `YY2_Z151.002.006` · `Matecon CTU` bên phải `YY2_Z152.002.007`, bấm trực tiếp xem trạng thái đội xe).
     - **Hướng thùng Oricon đồng nhất 100% Đông–Tây (`yaw = 0`, không xoay 90°):** xuyên suốt từ **Kệ AMS 4 khoang dọc** (`495 mm` pitch, mặt ngắn `366 mm` có tem EDI quay ra lối đi ACR, chiều sâu `530 mm`) → càng gắp ACR → băng tải chính → bộ chuyển hướng vuông góc không bàn xoay ra `Cửa xuất CTU` / `Cổng xuất NG` / `OriconGate1` → càng CTU.
     - **Xuất kho `Oricon` (nắp xanh dương → CTU):** `ACR` đặt thùng lên cổng xả Block 3 (`z = -17,35 m`) hoặc Block 2 (`z = +3,0 m`) → nhập nhánh Tây chạy **lên Bắc `↑`** → cua Bắc `→` → xuống nhánh Đông **`↓`** → rẽ trái dứt điểm ra **`Cửa xuất CTU`** (`z = +4,0 m`, không bao giờ đi quá xuống phía Nam).
     - **Cấp `HAN-CON` cho khu Cellcon (không dùng CTU):** thùng `HAN-CON` đầy từ `ACR` Block 2 đi tiếp xuống phía Nam trên nhánh Đông băng tải tới trực tiếp robot xám `CELL-入庫` (`z = +14,0 m`) và bộ chuyển hướng tím vào `HAN_C棚` (`z = +17,6 m`).
     - **Nhập kho (nắp xanh lá → WMS):** thùng từ **`Cổng nhập kho`** (`z = -5,5 m`) vào nhánh Đông chạy **xuống Nam `↓`** (qua ngang `Cửa xuất CTU` không rẽ ra) → cua Nam `←` → lên nhánh Tây **`↑`** → rẽ trái vào 2 băng tải đệm xanh song song (`VirtualEnter` Block 2 & Block 3, chạy lên Bắc `↑`) để `ACR` nhận cất lên kệ.
     - Toàn vòng dùng chung 1 tốc độ con lăn `0,68 m/s`, chống đè `>= 0,74 m` (kể cả góc cua `90°`), sức chứa tích lũy xuất kho `20 thùng` (đầy sẽ chặn ngược `ACR` tại cổng xả).
   - **Quy tắc ACR 1 càng gắp bên trái chuẩn thực tế xưởng & 2 trạm sạc ACR trên line:** làn sát băng tải (`x = -65,80 m`) chạy 1 chiều xuống **Nam `↓`** qua **2 trạm sạc ACR** (Block 3 `z = -19,40 m` và Block 2 `z = +1,05 m`) — càng gắp bên trái tự hướng thẳng sang Đông (`+X`) đặt/nhận thùng trực tiếp trên băng tải với **`0` lần xoay `180°`** → biên Nam chạy **Tây `←`** → 10 làn kệ chạy chiều chính lên **Bắc `↑`** (khóa độc quyền từng lối hẹp kiểu `interSect`, 2 làn quá cảnh 1 chiều Bắc tại `L4`/`L9` nối bãi đỗ 2 hàng phía Đông `L4..E`). Kệ nằm **bên trái lối đi** từ góc nhìn màn hình (`face = 0`, mặt Đông dãy kệ) được ACR chạy thẳng **1 lượt** lên Bắc cấp/lấy trực tiếp; kệ nằm **bên phải lối đi** (`face = 1`, mặt Tây dãy kệ) chạy đúng **3 lượt xuyên lối** và chỉ quay `180°` (`6,0 s`) tại **2 đầu lối thoáng ngoài dãy kệ (`N_l` và `S_l`)** (`0` lần quay trong lòng kệ hẹp).
   - **Đủ 80/80 trạm K gọn nhẹ, 8 cổng ròng rọc chuyển khay KIT, chế độ `Ẩn giao diện`, thước đo cộng dồn & soi thùng 3D từng mã:** Mỗi trạm K gồm **`Giá STD` xếp dọc** (`0,46 m` rộng lối, 2 tầng trượt ống mở phẳng gầm để đẩy trả vỏ không bị bậc), **giá giữa hình chữ L bậc thang (`gia_ori_rack.glb`)**, **giá sau thu gọn 1–3 tầng theo nhu cầu thực tế (`43` trạm 1 tầng · `31` trạm 2 tầng · `6` trạm 3 tầng, cắt bỏ 8 giá phụ thừa chỉ giữ `4` giá phụ tại 4 trạm nóng >50 thùng/ngày)**, `Bàn thao tác 3 tầng` + `80` công nhân + `72` cầu nối khay KIT giữa các trạm. Tại cả 2 đầu **Đông (`K10→K11`)** và **Tây (`K20→K1`)** của 4 line đặt **8 cổng ròng rọc nâng hạ chuyển khay KIT trên cao** (`16` ray nối `Placon`, `16` nôi nâng, `16` đối trọng trong khung PVC + biển cảnh báo; chu kỳ 5 pha nâng thẳng đứng → lăn vượt hành lang ở cao độ `2,38 m` > `2,12 m` AGV → hạ xuống bàn đích). Bấm trực tiếp vào bất kỳ ca thao tác `K1–K20` (3D hoặc 2D) để xem danh sách mã linh kiện, **thời điểm gọi xe & công thức tính ngưỡng thay số thật từng mã** (popup phóng to dễ đọc), bấm `Đến lúc gọi →` nhảy tới đúng giây gọi xe, hoặc bấm `Soi thùng 3D` để chiếu sáng đúng ô đặt thùng 3D kèm nhãn tự tránh popup. Có công tắc **`Ẩn giao diện / Hiện giao diện`** (phím tắt `H` / `Esc`) tắt toàn bộ nút, bảng thống kê, thẻ, nhãn và tia gọi xe để chỉ quan sát vật thể & tuyến di chuyển, kèm thanh góc trên-phải chuyển mượt sang **3 góc máy trình chiếu** (`Góc kho AMS` phím `1` · `Góc line` phím `2` · `Tổng thể mặt bằng` phím `3`, song ngữ VI/JP). Tốc độ phát hỗ trợ `1x / 5x / 10x / 30x / 60x / 120x` (**mặc định `5x`**). Công cụ **`Đo kích thước`** (3D/2D) tự cộng dồn tổng chiều dài đa đoạn + ước tính thời gian chạy ở `25 m/phút` (hiện ngay trên thanh đo và nhãn nổi tại đầu mút), tự bắt dính đầu mút `≤ 1 m` và hỗ trợ `↩ Xóa cuối` (`Ctrl+Z`). Ở chế độ toàn màn hình có thanh điều khiển nổi riêng kèm phím tắt `Space` (Chạy/Dừng), `←`/`→` (tua `±5 s`), `Shift + ←/→` (`±60 s`).
   - **Cơ chế gọi hàng PULL đếm ngược Takt `115 s` theo công thức chuẩn `Đường thông + 2×Takt (230 s)` (cập nhật 2026-12-16, thống nhất cả 3 loại `ORI-CON`, `非ORI-CON`, `CELL-CON`):** Đặt thùng mới lên bàn thao tác là mốc bắt đầu đếm ngược tồn kho lý thuyết theo nhịp `Takt 115 s`; hệ thống tự phát lệnh gọi `+1` thùng tại mốc `⌈(Đường thông + 2×115) / 115⌉ × định mức` (`CTU`: `340 + 194 + 26 + Đi`; `AGV`: `300 + Đi + 100`; `AMM`: `Đi + 5×127`, tối đa `5` hộp/chuyến, bỏ `900 s` dự phòng). Nhờ đó **`481/488` mã (`98,6%`, gồm 127/127 mã `FUSER` và 75/75 mã `AMM`) giữ đúng `1` thùng trên công đoạn**, còn đúng **`7` mã siêu nhanh** (`3V2L700140 = 5 th`, `3V2XC29011 = 4 th`, `3V2ND29010 = 4 th`, `3V2L712010 = 3 th`, `3V2L711100 = 3 th`, `3V2ND00080 = 3 th`, `3V2ND29040 = 3 th`) giữ `3–5` thùng (`45` trạm giá sau 1 tầng · `31` trạm 2 tầng · `4` trạm 3 tầng · chỉ `3` giá phụ tại `CONV STD6/STD11/STD18`). *(Lưu ý kỹ thuật: dưới hành lang 1 làn không vượt có kẹt sau AGV 100 s/thùng, thời gian cấp thực tế `CTU P95 = 1.355 s`, `AGV P95 = 903 s`, `AMM P95 = 1.528 s` vượt mốc dự phòng `+230 s`, nên mô phỏng phản ánh trung thực phát sinh thiếu hàng `205,6 / 484,6 / 1.344,0` lượt trong 5 ngày ở PA A/B/C.)*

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
│   │   ├── Dữ liệu mô phỏng 4 line 1 (2).xlsx          # Nguồn DUY NHẤT (2.466.664 B, SHA-256: fcd4fbb638b6ad31, đọc cột tự động theo tiêu đề)
│   │   └── Ảnh FlexSim.xlsx                            # 6 ảnh chụp FlexSim 2025 (23 mã FUSER, SHA-256: fecd29d4998373c2)
│   ├── 01-co-che-PULL-va-APS/                          # [Cục bộ + Google Drive] PULL WG-5, tín hiệu AGV/AMM, APS
│   ├── 02-thiet-bi-AGV-CTU-AMM/                        # [Cục bộ + Google Drive] Slide AGV 11.11, thiết bị 11.11/11.18, CELL-CON, Q&A AMM
│   ├── 03-bam-gio-va-map-CTU/                          # [Cục bộ + Google Drive] Bấm giờ xuất kho, map CTU 207s, lệnh RFID, 2 file .7z
│   └── 04-ban-ve-ban-ke-va-kho-AMS/                    # [Cục bộ + Google Drive] AMS Flow, Hancon rack, Location Master, CAD bàn BTT1/BTT2
├── bao-cao/                                            # Thành phẩm cuối để mở xem & trình bày (không lẫn mã nguồn)
│   ├── replay_des_4lines.html                          # Trình xem 2D/3D offline (~12,98 MB, 2 chế độ 4 Line ⇄ 1 Line FUSER, Kanban 3D/HUD, cầu gỗ & giá đôi 2T+3T, bảng 17/12, VI | 日本語)
│   ├── Dữ liệu mô phỏng 4 line 1 (2) - Đã điền cột L.xlsx # Bản sao bảo toàn 100% hình vẽ layout gốc, đã điền đủ 488 dòng cột L (506 thùng)
│   ├── Bang_so_luong_thung_tren_line_theo_K.xlsx       # Bảng tổng hợp theo từng K1–K20 tách Cellcon/Oricon/Ngoài Oricon (FUSER_Theo_K, 4_Line_Theo_K, Chi_tiet_488_Ma)
│   ├── TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx      # Slide 10 trang 16:9 tiếng Việt
│   ├── TinhtoanthietbiCTU_AMM_AGV-4 line AMS - JP.pptx # Slide 10 trang 16:9 tiếng Nhật
│   ├── ban-do-lien-ket-v2.html                         # Báo cáo kiểm toán BOM & nghiệp vụ đầy đủ
│   └── luu-tru-cu/ban-do-lien-ket.html                 # Bản v1 cũ (giữ nguyên để đối chiếu)
├── mo-phong-des/                                       # Phase 2: Engine DES v4.1 (586 ô ControlPoint 2,0 m, bãi đỗ FIFO CTU/AGV, ngưỡng +2×Takt, AMM max 5)
│   ├── des_engine.py                                   # Lớp Facade & CLI tương thích ngược 100% (re-export 138 biểu tượng từ gói mo-phong-des/des/)
│   ├── des/                                            # Gói mô phỏng DES v4.1 tách 9 mô-đun phân tầng DAG (config, geometry, data_loader, network, tracking, payloads, simulator, calibration, runner)
│   ├── build_replay.py                                 # Trình lắp ráp (~198 dòng) đóng gói mo-phong-des/replay_src/ thành bao-cao/replay_des_4lines.html (mặc định 5x, 3 góc Ẩn giao diện, công thức +2×Takt, VI/JP)
│   ├── replay_src/                                     # Mã nguồn giao diện tách mô-đun (template.html + 3 tệp styles/*.css + 11 tệp js/*.js kiểm cú pháp độc lập bằng node --check)
│   ├── record_demo_video.py                            # Trình xuất video demo ngoại tuyến 1280×720 30fps (Playwright + ffmpeg)
│   ├── test_des_engine.py                              # Bộ test tự động 31 hạng mục (21 test bất biến/Line-Stop/FUSER-1-line/Kaizen 17-12/Facade/đối xứng 3.416 tổ hợp Python↔JS + 10 test Playwright E2E)
│   ├── des_summary.txt                                 # Bảng tóm tắt kết quả DES dạng chữ
│   ├── des_report.json                                 # Toàn bộ số liệu đầu ra có cấu trúc
│   └── des_traces.json.gz                              # Dữ liệu nén gzip delta_cs_cm_v1 (lịch sử băng tải, bãi đỗ FIFO CTU/AGV, ACR càng trái & đổi thùng tại 80 trạm)
├── phan-tich/                                          # Phase 1: BOM chuẩn hóa, tham số chốt & script sinh báo cáo/slide/bảng cột L
│   ├── cleaned_bom_4lines.xlsx                         # BOM 6 sheet chuẩn hóa từ Excel (2)
│   ├── tham-so-nghiep-vu-chot.md                       # Bộ tham số chốt (Excel (2) + đối chiếu PTHTCT)
│   ├── tham-so-nghiep-vu-chot.json                     # Phiên bản JSON cho des_engine.py đọc trực tiếp
│   ├── audit_and_build.py                              # Script kiểm toán (đọc cột theo tiêu đề) & xuất cleaned_bom_4lines.xlsx
│   ├── export_line_boxes.py                            # Script xuất 2 file Excel cột L & chi tiết theo K1–K20 vào bao-cao/
│   ├── build_html_v2.py                                # Script sinh bao-cao/ban-do-lien-ket-v2.html
│   ├── build_slides.py                                 # Script sinh đồng thời 2 bộ slide VI & JP vào bao-cao/
│   ├── test_verification.py                            # Bộ test kiểm chứng Phase 1 (14 hạng mục)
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
   - **Thư mục `bao-cao/` (6 file thành phẩm mới nhất: HTML 3D/2D, báo cáo v2, 2 file Excel cột L/K, slide VI & JP):** https://drive.google.com/drive/folders/1XVbC0kmEEA7rk8_Fw_ZY17iSblFGLIpZ
   - **Gói tài liệu gốc `tai-lieu-mo-phong-full_2026-12-12.zip` (`44,30 MB`, 29 file):** https://drive.google.com/file/d/1vhdP81D2Fh3MEUMqwkF3M3Zdw3uNNGAo/view
2. Giải nén thẳng vào thư mục gốc `PM_mophongLayoutAMS\`:
   ```powershell
   Expand-Archive -Path .\tai-lieu-mo-phong-full_2026-12-12.zip -DestinationPath . -Force
   ```
3. Mở **`tai-lieu-mo-phong\README-DOC-HIEU.md`** để đọc lần lượt theo 4 bước và đối chiếu từng tham số trong code với slide/file Excel gốc.

### 2. Mở nghiệm thu ngay (chạy offline, không cần cài Python hay web server)

```powershell
# 1. Trình mô phỏng 2D/3D offline (6 tab: Xem 3D, Sơ đồ 2D, Thử chỉnh số xe, Bảng số liệu, Điểm vấn đề, Hướng dẫn dùng; đổi VI | 日本語)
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

# 5. Chạy toàn bộ 45 bài test tự động (31 test DES/Playwright E2E + 14 test BOM/HTML v2) & kiểm tra lint
python -X utf8 -m unittest discover -s mo-phong-des -p "test_*.py" -v
python -X utf8 -m unittest discover -s phan-tich -p "test_*.py" -v
python -X utf8 -m ruff check --select F,E9 project_paths.py domain_rules.py assets-3d\generate_assets.py phan-tich\*.py mo-phong-des\*.py mo-phong-des\des\*.py
```

---

## Tóm tắt kết quả DES v4.0 (`mo-phong-des/des_summary.txt`)

Cấu hình chạy: **5 ngày làm việc liên tiếp (`Ngày 1 (T2)` → `Ngày 5 (T6)`) = `136.850 s` thời gian chạy máy** (`5 × 238 × 115 s`, đồng hồ thực tế `07:45–17:15` với 3 khung nghỉ `10:00–10:10`, trưa `11:30–12:30`, `15:00–15:10` mà **line và xe cùng tạm dừng đồng bộ** theo xác nhận khách hàng) × **5 random seeds (`11, 22, 33, 44, 55`)**, mô phỏng trực tiếp trên **mạng `586` ô `ControlPoint` (~2,0 m, sức chứa 1 xe/ô, khoảng cách tối thiểu `1,760 m` tại `CTU_EN_0 ↔ CTU_B_0_3`)** khớp 1:1 `Total layout.2` và mặt bằng kho AMS dọc PTHTCT, bảo toàn chính xác 6 trạng thái FlexSim (`maxStateErr = 0,0 s`, `sameProcViol = 0`, `UT_stops = 2.732`), bảo toàn tồn vỏ **`HAN_C棚` chuẩn `PA 2` (`96` vỏ)** và đạt **`0` va chạm / `0` vượt xe / `0` bước nhảy bãi đỗ CTU & AGV** khi quét toàn bộ trace 5 ngày trên cả 7 kịch bản (kèm theo dõi tồn kho trực tiếp 488 mã, tia gọi xe 2D/3D, giờ gọi xe + công thức ngưỡng + soi thùng 3D từng mã).

### 1. Kiểm tra file nguồn duy nhất `Dữ liệu mô phỏng 4 line 1 (2).xlsx`

- **Bản chính thức đang chạy DES v4.0 (`2026-12-16`):** SHA-256 `fcd4fbb638b6ad31` (`2.466.664 B`), `0` lỗi công thức `#`, `0` link ngoài / `VLOOKUP`, `0` mã trùng cờ `CTU+AGV`, `0` lỗi chính tả `SDT19`, mở khóa `Print_Area`, đọc cột hoàn toàn theo tên tiêu đề (`Q/T` CTU, `U/V` AMM, `W/X` AGV, `Y = 127 s`, `L = Số lượng thùng trên line`).
- Quãng đường trung bình theo tải thùng: `CTU = 314,20 m` (`754,1 s`), `AGV = 245,04 m` (`588,1 s`), `AMM = 332,93 m` (`799,0 s`).
- Mức sàn tính tay (100% bận, chưa tính chờ/tắc): `ACR = 6,41`, `CTU = 15,34`, `AGV = 9,20` (gom `2,5 th/chuyến`) đến `10,62` (thực tế `2,10 th/chuyến`), `AMM = 0,34`.

### 2. Đối chuẩn với FlexSim 2025 (`23 mã FUSER`, `Takt = 115 s`, `Trigger = 8`)

| Kịch bản | Kết quả DES v4.0 | Tham chiếu FlexSim 2025 (`Ảnh FlexSim.xlsx`) |
| --- | --- | --- |
| `1 ACR + 1 CTU` | Dừng line tại `11.155,0 s` (`3V2ND25730 / STD15`), `9` chuyến/5 ngày, active `CTU = 65,0%`, `ACR = 19,7%` | Dừng line tại `7.047,93 s`, `CTU = 73,79%`, `ACR = 17,77%` |
| `3 ACR + 5 CTU` | `0` dừng line, `181` chuyến/5 ngày, `equiv + homeBlk`: `CTU = 84,3%`, `ACR = 69,7%` | `0` dừng line, `CTU = 77,22–83,16%`, `ACR = 64,5–67,96%` |

### 3. Các phương án cấu hình 4 Line AMS & 1 Line FUSER — Dừng line thật (`line_wait_on_stockout=True`), Ngưỡng khóa `+2×Takt (230 s)` & `AMM max 5`

| Cấu hình | `(ACR, CTU, AGV, AMM)` | Tổng xe | Tỷ lệ bận `U` (`ACR/CTU/AGV/AMM`) | Kẹt `CTU` | Sản lượng thực tích TB / ngày (`/238` · phút dừng) | Lưu lượng cửa cuốn |
| --- | :---: | :---: | :---: | :---: | :--- | :---: |
| **Chỉ 1 line `FUSER` — Chỉ xuất hàng** (`X=59,2m`) | `(3, 5, 3, 1)` | **12** | `43,2 / 57,5 / 67,7 / 21,5%` | `2,8%` | `FUSER 234,3` (`7,0 ph`) | `43,8/h` (đỉnh `58/h`) |
| **Chỉ 1 line `FUSER` — Thực tế** (`Inbound 75`, `CTU 95%`, `X=59,2m`) | `(4, 6, 4, 1)` | **15** | `56,1 / 51,5 / 52,8 / 21,6%` | `5,5%` | `FUSER 235,9` (`3,7 ph`) | `44,5/h` (đỉnh `60/h`) |
| **Chỉ 1 line `FUSER` — Dự phòng rộng** (`Inbound 75`, `CTU 95%`) | `(5, 7, 5, 2)` | **19** | `45,2 / 44,4 / 42,5 / 11,1%` | `4,8%` | `FUSER 237,3` (`1,2 ph`) | `44,8/h` (đỉnh `61/h`) |
| Đối chiếu FlexSim cũ (4 line) | `(3, 5, 10, 1)` | 19 | `78,1 / 99,6 / 38,9 / 32,9%` | `6,6%` | Thiếu nặng (`4.187,8` lượt/5 ngày) | `69,0/h` (đỉnh `84/h`) |
| Thử giữ kệ cũ (3 th CTU / 2 th AGV) | `(9, 25, 16, 2)` | 52 | `68,8 / 70,3 / 66,3 / 58,5%` | `14,3%` | `466,2` lượt dừng/5 ngày | `195,8/h` (đỉnh `220/h`) |
| **Phương án A — Chỉ xuất hàng** (`Inbound 0`, `CTU 100%`) | `(9, 25, 15, 2)` | **51** | `72,6 / 75,4 / 72,8 / 60,4%` | `16,4%` | `F 236,6 (2,4p)` · `C 231,9 (11,5p)` · `D 230,5 (14,1p)` · `I 230,6 (14,0p)` | `204,5/h` (đỉnh `232/h`) |
| **Phương án B — Đề xuất thực tế** (`Inbound 300`, `CTU 95%`) | `(14, 27, 16, 2)` | **59** | `74,3 / 72,9 / 68,4 / 60,1%` | `19,6%` | `F 234,9 (5,7p)` · `C 223,9 (26,9p)` · `D 225,0 (24,9p)` · `I 221,1 (32,3p)` | `199,6/h` (đỉnh `228/h`) |
| **Phương án C — Dự phòng cao** (`Inbound 516`, 2 đợt, `CTU 90%`) | `(18, 30, 17, 2)` | **67** | `73,6 / 67,3 / 63,2 / 59,4%` | `21,2%` | `F 230,4 (14,3p)` · `C 210,9 (51,8p)` · `D 216,0 (42,0p)` · `I 211,5 (50,7p)` | `191,4/h` (đỉnh `221/h`) |

*(Đơn giá AGV tham khảo theo tài liệu PTHTCT 11/2026: `8.857 USD/xe = 5.218 USD` thân + `3.639 USD` khung 3 tầng tự động; 15/16/17 xe = `132.855 / 141.712 / 150.569 USD`. Tồn tối thiểu giá `HAN_C棚` PA 2 đạt `93/96` ở cả 3 phương án A/B/C.)*

#### Đối chiếu thời gian cấp hàng (PHÚT) & Cây giải pháp cải thiện 3 tầng cho PA B 59 xe (Họp `2026-12-17`)

- **Thời gian chờ cấp thực tế (`TB / 95% chuyến`, đơn vị PHÚT):**
  - **1 line `FUSER` (15 xe):** `CTU = 13,48 / 18,00 ph` · `AGV = 9,23 / 11,26 ph` · `AMM = 10,08 / 17,93 ph` (kẹt CTU chỉ `5,5%`).
  - **4 line PA B (59 xe):** `CTU = 16,51 / 22,22 ph` · `AGV = 10,51 / 14,35 ph` · `AMM = 13,56 / 25,01 ph` (kẹt CTU `19,6%`).
- **So sánh 3 tầng cải thiện trên PA B 59 xe (giữ bất biến công thức `+2×Takt` trên toàn cục):**
  - **Tầng 0 (Chuẩn hiện tại `+2×Takt`):** `CTU blk 19,6%` · `F 234,9` · `C 223,9` · `D 225,0` · `I 221,1 / 238`.
  - **Tầng 1 (Cải tạo giá sau `2T→3T` & thêm `+1` thùng cục bộ 15 mã nóng trong trần `≤12 th/K`):** `CTU blk 20,5%` · `F 234,9 (5,8p)` · `C 231,2 (12,8p)` · `D 227,2 (20,4p)` · `I 227,2 (20,4p)`.
  - **Tầng 2a (0 thùng thêm · Thêm hốc tránh AGV tại hành lang `DLP` & `CONVEYING`):** `CTU blk` giảm gần một nửa còn **`11,0%`** · `F 235,5 (4,7p)` · `C 232,4 (10,5p)` · `D 235,5 (4,5p)` · `I 234,7 (6,2p)`.
  - **Tầng 2b (Kết hợp Tầng 1 + Tầng 2a):** `CTU blk 11,1%` · cả 4 line đạt **`F 236,2 (3,4p)` · `C 235,8 (3,9p)` · `D 235,7 (4,2p)` · `I 236,5 (2,6p)` / 238** (ngang bằng hoặc tốt hơn chạy riêng 1 line `FUSER`).

- **Phân rã `Chờ đường / kẹt` ở Phương án B (59 xe — chế độ dừng line thật):**
  - `ACR (14 xe)`: `3,56%` (`227,7 ph/ngày`: `ACR_B2_EXIT` `125,5 ph`, `ACR_B3_EXIT` `102,2 ph`).
  - `CTU (27 xe)`: **`19,62%` (`2.417,4 ph/ngày`)** = **`16,78%` kẹt 1 làn (`2.067,2 ph`)** + **`2,84%` dừng lỗi nhỏ (`350,1 ph`)**.
  - `AGV (16 xe)`: **`10,65%` (`777,8 ph/ngày`)** = **`5,80%` kẹt 1 làn (`423,2 ph`)** + **`4,86%` chờ gom 300 s (`354,7 ph`)**.
  - `AMM (2 xe)`: `9,73%` (`88,7 ph/ngày`, `avgB = 1,19` hộp/chuyến).
  - **Top điểm kẹt đường thực tế trên mạng `ControlPoint 2,0 m`:** hành lang giữa `DLP` (`774,3 ph/ngày`, `22,1%`), hành lang giữa `CONVEYING` (`527,6 ph/ngày`, `15,0%`), hành lang giữa `FUSER` (`483,8 ph/ngày`, `13,8%`), chờ gom hàng `AGV` (`354,7 ph/ngày`, `10,1%`), dừng lỗi nhỏ `CTU` (`350,1 ph/ngày`, `10,0%`), trả vỏ `Oricon` điểm `32` (`188,8 ph/ngày`, `5,4%`), hành lang `IMAGE` (`144,6 ph/ngày`), nhánh xuất `ACR Block 2` (`125,5 ph/ngày`), đường về chung phía Nam (`120,5 ph/ngày`), đường chính ra xưởng (`118,3 ph/ngày`), đường về trong kho (`116,4 ph/ngày`), nhánh xuất `ACR Block 3` (`102,2 ph/ngày`).
- **Số lượng thùng trên line (`Cột L` — xuất đủ vào `bao-cao/Bang_so_luong_thung_tren_line_theo_K.xlsx` & `Dữ liệu mô phỏng 4 line 1 (2) - Đã điền cột L.xlsx`):**
  - Tổng 4 line (`488` mã) = **`506` thùng** (`75` Cellcon · `200` Oricon · `231` Ngoài Oricon):
    - **`FUSER` (`127` mã):** `17` Cellcon + `43` Oricon + `67` Ngoài Oricon = **`127` thùng** (`127/127` mã giữ 1 thùng).
    - **`CONVEYING ASSY` (`139` mã):** `23` Cellcon + `68` Oricon + `62` Ngoài Oricon = **`153` thùng** (`5` mã >1 thùng: `K6 3V2L700140 = 5`, `K18 3V2XC29011 = 4`, `K11 3V2ND29010 = 4`, `K7 3V2ND00080 = 3`, `K12 3V2ND29040 = 3`).
    - **`DLP` (`125` mã):** `19` Cellcon + `49` Oricon + `61` Ngoài Oricon = **`129` thùng** (`2` mã >1 thùng: `K14 3V2L711100 = 3`, `K15 3V2L712010 = 3`).
    - **`IMAGE` (`97` mã):** `16` Cellcon + `40` Oricon + `41` Ngoài Oricon = **`97` thùng** (`97/97` mã giữ 1 thùng).
  - **Q6 (Thu gọn giá sau trên PA B 59 xe · chế độ dừng line thực tế):** `Linh hoạt` (`45` trạm 1 tầng · `31` trạm 2 tầng · `4` trạm 3 tầng + `3` giá phụ) và `Chỉ 1 giá 3 tầng` (`≤6 CTU / ≤5 AGV`, không cần giá phụ) cho kết quả **như nhau (`401,8` lượt thiếu, sớm nhất `1.265 s`)** vì mã nóng nhất `3V2L700140` đã giảm từ `8` xuống `5` thùng; còn ép cứng `3/2` cũ tăng lên **`652,8` lượt thiếu** (sớm nhất `575 s`).
- **Q7 (Quy tắc gọi hàng đặt thùng lên bàn Takt 115 s trên PA B 59 xe):**
  - `Đặt thùng lên bàn (+2×Takt, 481 mã 1 thùng + 7 mã đệm 3–5 thùng)`: **`401,8` lượt thiếu/5 ngày** (`CTU LT = 990,5 / 1.333,2 s`, `AGV P95 = 861,2 s`, `AMM P95 = 1.500,6 s`).
  - `Đối chiếu cách cũ (legacy_piece)`: **`0,0` dừng (`0/5`)** (`CTU LT = 1.004,9 / 1.351,1 s`, `AMM avgB = 5,00`, `AMM U = 24,7%`).
  - `Ép cứng chỉ 1 thùng/mã (box_place_1box)`: **`1.628,2` lượt thiếu/5 ngày** (`5/5`, sớm nhất `345 s`).
- **Độ nhạy chính (chi tiết xem `mo-phong-des/des_summary.txt` hoặc tab `Bảng số liệu` trong `replay_des_4lines.html`):**
  - **Nhập kho dùng chung `ACR`:** `0 th/ngày → 9 ACR` (`74,3%`), `150 th/ngày → 11 ACR` (`79,1%`), `300 th/ngày → 14 ACR` (`76,9%`, chia Block 50:50 = `7+7` đạt `77,1%`), `516 th/ngày → 18 ACR` (`77,3%`).
  - **Băng tải xuất kho (`97 s` vs `194 s`), sức chứa vật lý `20 thùng` & luồng `HAN-CON`:** đổi `97 → 194 s` làm `CTU avg_LT` tăng `834,1 → 927,0 s`, không đổi số xe; tải cấp `HAN-CON` là `5,68` chuyến/ngày (tồn tối thiểu `93/96`, `0` lần chặn ngược ACR ở PA A/B/C).
  - **Quy tắc gom `AGV` & vị trí sạc `A`:** xuất phát tại vòng vàng `A` sát cửa cuốn (`W/X` `235–263 m`), gom tối đa 3 thùng **khác công đoạn** trong `300 s`, nhận `100 s` + cấp và thu vỏ gầm bàn `100 s/thùng` cho cỡ mẻ trung bình `2,10 th/chuyến` → cần **`15–17 AGV`** (`76,7% / 72,1% / 68,1%`; bãi xa cũ cần `19 AGV`; chạy lẻ 1 thùng cần `27 AGV` và đẩy cửa cuốn lên `285,6/h`).
  - **Tỷ lệ lỗi & thời gian sạc `CTU`:** dưới tắc 1 làn sau `AGV`, độ sẵn sàng `100% → 25 CTU` (`77,8%`), `95% → 27 CTU` (`77,2%`), `90% → 29–30 CTU` (`77,9% / 75,2%`).
  - **Thao tác `AMM` (`127 s/cellcon`, tối đa `5` hộp/chuyến):** `1 AMM` bận `89,3%` (`552,4` lượt thiếu); khuyến nghị **`2 AMM`** (bận `60,1%–60,8%`).
  - **Tồn kho đầu Ngày 1 (Q5 — thử trên PA B `59 xe` · chế độ dừng line thực tế):**
    - `Đầu Ngày 1 = 0` (trống trơn 488 mã): băng tải xuất kho bão hòa `20/20` thùng, mất **`240,3 phút`** cấp đủ thùng đầu tiên cho 4 line (`FUSER 233,2 / CONVEYING 240,3 / DLP 218,4 / IMAGE 203,3 phút`), `30.135,4` lượt thiếu (`day1 = 29.196,0`, `day2to5 = 939,4`).
    - `Đầu Ngày 1 = Sẵn 1 thùng/mã`: chạy ngay `07:45` (`0 phút` chờ), `1.330,8` lượt thiếu (`day1 = 80,4`, `day2to5 = 1.250,4`).
    - `Đầu Ngày 1 = Đủ ngưỡng ổn định (+2×Takt)`: chạy ngay `07:45`, `401,8` lượt thiếu (`day1 = 80,6`, `day2to5 = 321,2`).

---

## Tài liệu gốc nội bộ, bản báo cáo trên Google Drive & Kho tài liệu NAS PTHTCT

Thư mục dự án trên Google Drive: https://drive.google.com/drive/folders/1_vLT_N-QY_rYSoR1lzLm-dhhGhZuIXhn

Vì repo GitHub để chế độ Public cho tiện đồng bộ mã nguồn, các tài liệu nội bộ công ty, video nặng và bản sao thành phẩm phát hành được lưu đồng bộ trên Google Drive riêng tư (đã đối chiếu khớp 100% dung lượng byte ngày `2026-12-18`):
- **Thư mục `bao-cao/` (6 file thành phẩm mới nhất):** https://drive.google.com/drive/folders/1XVbC0kmEEA7rk8_Fw_ZY17iSblFGLIpZ
  - [`replay_des_4lines.html`](https://drive.google.com/file/d/1a3luNXR1GxC9Ts9HTkX5UooalRcyDLiO/view) (`12,98 MB` · `12.980.187 B`)
  - [`Dữ liệu mô phỏng 4 line 1 (2) - Đã điền cột L.xlsx`](https://drive.google.com/file/d/1AZLFcGz-Su6IPrV-jxLofIMKq6drJhfm/view) (`2,35 MB` · `2.348.236 B`)
  - [`Bang_so_luong_thung_tren_line_theo_K.xlsx`](https://drive.google.com/file/d/10krZBLdD1pCm2G62kHx3QHLyFNvxPqYg/view) (`64,3 KB` · `64.333 B`)
  - [`ban-do-lien-ket-v2.html`](https://drive.google.com/file/d/12ow-ucN4LRJyQBEQtal1NAcI3G2hVd3_/view) (`2,14 MB` · `2.142.134 B`)
  - [`TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx`](https://drive.google.com/file/d/1nZM8en5MFE6ZssQQJWiCzMwCNCbv5Ngw/view) (`2,97 MB` · `2.973.690 B`)
  - [`TinhtoanthietbiCTU_AMM_AGV-4 line AMS - JP.pptx`](https://drive.google.com/file/d/1o6s1qbLZ8ek5OxAV2ib1145nyy-QTK9D/view) (`3,17 MB` · `3.170.897 B`)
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

## 5 điểm cần xác nhận trước khi khóa đơn đặt hàng *(chi tiết 12 vấn đề cần giải quyết và 5 mục chốt họp xem tại tab `Điểm vấn đề` trong `bao-cao/replay_des_4lines.html`)*

1. **Xử lý nhóm mã chạy siêu nhanh dưới công thức `Đường thông + 2×Takt` & đánh giá kẹt 1 làn:** 4 mã dẫn đầu đã giảm đệm xuống `3V2L700140`: `5 th`, `3V2XC29011`: `4 th`, `3V2ND29010`: `4 th`, `3V2L712010`: `3 th` (xếp gọn trong 1 giá 3 tầng `≤6 CTU / ≤5 AGV` hoặc kê thêm `3` giá phụ tại `CONV STD6/STD11/STD18`), đồng thời cần thống nhất phương án giảm kẹt 1 làn / tăng đệm vì `+2×Takt (230 s)` mỏng hơn độ trễ thực tế (`CTU P95 = 1.355 s`); rà soát **nhân công + số cổng xếp/dỡ tại kho ngoài Oricon (`gốc A`)** cho `544 thùng AGV/ca` (`15,1 giờ-người/ngày`).
2. **Sản lượng & khung giờ nhập kho dùng chung `ACR Block 2 & 3`:** chốt nhập ngoài giờ SX (`0 th/ngày → 9 ACR`) hay nhập song song (`300 → 14 ACR`, `516 → 18 ACR`).
3. **Cân bằng điện năng sạc `20 s/chuyến` & kế hoạch khắc phục lỗi `CTU`:** xác nhận cân bằng pin `20 s` với NCC thiết bị, số cọc sạc thực tế và lộ trình nâng độ ổn định `CTU` từ mức chạy thử `27,3%` (`3/11 OK`) lên `90%–95%`.
4. **Chốt tham số đầu vào còn mở:** băng tải xuất kho (`97 s` hay `194 s`), quy tắc cắt cứng `300 s` của `AGV`, thao tác `AMM` (`127 s` Excel vs `180 s` kỹ thuật), và chính sách chạy nạp đệm/sạc pin trong giờ nghỉ trưa `11:30–12:30`.
5. **Kiểm tra mặt bằng thực tế & cơ hội Kaizen:** xác nhận cửa cuốn `~208 lượt/giờ` (đỉnh `235/giờ`) + giao cắt hành lang `EV` với xe thành phẩm, diện tích bãi đậu `27 CTU + 16 AGV`, tầm với tầng 3 bàn `BVL-BTT-001-A` (`~1.404 mm` so với `1.300 mm` của `AMM`), và cơ hội bố trí hốc tránh `AGV` tại `DLP` & `CONVEYING` để giảm `4–5 CTU`.
