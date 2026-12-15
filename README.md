# PM_mophongLayoutAMS — Kiểm toán dữ liệu, Bộ Asset 3D & Mô phỏng DES 4 Line AMS

Dự án phân tích dữ liệu cấp linh kiện, dựng bộ tài sản 3D tỷ lệ 1:1 theo hiện trường KDTVN, chạy mô phỏng sự kiện rời rạc (Discrete-Event Simulation — **DES v4.0** trên mạng lưới `ControlPoint 2,0 m` 1 làn không vượt theo kiểu FlexSim) và xuất báo cáo / slide thuyết trình song ngữ Việt–Nhật cho **4 dây chuyền lắp ráp chữ U độc lập xếp lưới 2×2**:

- **Nhánh trên:** `FUSER` (127 mã · 196,77 thùng/ngày) → `CONVEYING ASSY` (139 mã · 353,23 thùng/ngày)
- **Nhánh dưới:** `DLP` (125 mã · 418,36 thùng/ngày) → `IMAGE` (97 mã · 126,71 thùng/ngày)
- **Quy mô chuẩn:** 20 nhân công/line (tổng **80 người**), 20 giá `STD`/line (tổng **80 cụm giá**), `Takt = 115 s`, sản lượng **238 cụm/ngày 7,6 giờ** (`27.370 s`), 19,5 m × 5,2 m mỗi line.
- **Tổng tải BOM (khớp 100% `Total纏め`):** **488 mã** · **1.095,07 thùng/ngày** (`144,09 thùng/giờ`):
  - `CTU` (`Oricon/Hancon`): **189 mã** · `516,27 thùng/ngày` (`67,93 thùng/giờ`)
  - `AMM` (`Cellcon`): **75 mã** · `35,01 thùng/ngày` (`4,61 thùng/giờ`)
  - `AGV` (`非Oricon`): **224 mã** · `543,79 thùng/ngày` (`71,55 thùng/giờ`)

> **Nguồn chuẩn duy nhất (Single Source of Truth):** Toàn bộ dự án (bảng BOM `cleaned_bom_4lines.xlsx`, báo cáo kiểm toán `bao-cao/ban-do-lien-ket-v2.html`, bộ mô phỏng `des_engine.py`, trình xem 2D/3D song ngữ `bao-cao/replay_des_4lines.html`, và bộ slide 10 trang VI + JP) **chỉ dựa trên duy nhất file khách hàng `tai-lieu-mo-phong/00-du-lieu-khach-hang/Dữ liệu mô phỏng 4 line 1 (2).xlsx`** (bản mới đồng bộ từ NAS ngày `2026-12-15 17:17`, `2.466.664 B`, SHA-256 `fcd4fbb638b6ad31`; thay cho bản `2026-12-11 17:19`, `2.465.203 B`, SHA-256 `954482a84ecc1325`). Đường dẫn toàn dự án được quản lý tập trung tại `project_paths.py`.
>
> **⚠️ Việc chưa làm / Cần làm tiếp tại nhà (cập nhật 2026-12-15):**
> 1. **Sửa bộ đọc cột Excel theo tiêu đề & cập nhật SHA-256 mới (`fcd4fbb638b6ad31`):** File nguồn `tai-lieu-mo-phong/00-du-lieu-khach-hang/Dữ liệu mô phỏng 4 line 1 (2).xlsx` đã được đồng bộ từ bản NAS ngày `2026-12-15` với duy nhất 1 thay đổi nội dung: chèn thêm cột `L` (`Số lượng thùng trên line`, hiện trống cả 488 dòng) trên sheet `Data`, làm các cột thời gian/quãng đường dịch phải `+1` cột (`L..X` → `M..Y`). **Chưa kịp sửa:** cần cập nhật bộ đọc cột trong `mo-phong-des/des_engine.py` và `phan-tich/audit_and_build.py` (hiện đang đọc theo chỉ số cột cố định như `r[17]`, `r[23]`) sang đọc theo tên tiêu đề cột để không bị lệch dữ liệu, đồng thời cập nhật SHA-256 (`954482a84ecc1325` → `fcd4fbb638b6ad31`) trong `mo-phong-des/test_des_engine.py` và `phan-tich/test_verification.py` rồi chạy lại đủ `30/30` test. *(Lưu ý: `des_report.json`, `cleaned_bom_4lines.xlsx`, `replay_des_4lines.html` hiện có trong repo là bản đã vượt `30/30` test trước khi chèn cột `L`.)*
> 2. **Triển khai các yêu cầu mới trong biên bản họp `20261215 Họp mô phỏng 4 line Iris.xlsx`:**
>    - Chạy mô phỏng đối chiếu mức độ tắc đường khi **chỉ chạy riêng 1 line `FUSER`** so với khi **chạy đủ 4 line**.
>    - Kiểm chứng **sản lượng 5 ngày** khi có tắc đường và bổ sung chế độ mô phỏng **line đứng chờ việc khi thiếu linh kiện** (theo trao đổi giữa bác Hanazaki và anh Yagi).
>    - Xây dựng/hiển thị công thức tính **lượng tồn kho kích hoạt & tồn kho công đoạn tăng dần theo khoảng cách** từ kho đến từng line/công đoạn.
>    - **Xuất bảng số lượng thùng cần đặt trên line theo từng công đoạn `K1–K20`** tách riêng 3 loại (`Cellcon`, `Oricon`, `ngoài Oricon` — **ưu tiên gửi trước line `FUSER`**) để điền vào cột `L` (`Số lượng thùng trên line`) trong file Excel.
>    - **Chuẩn bị trình chiếu ngày mai:** giữ hiển thị rõ các đường di chuyển khi thuyết trình (nút `Ẩn giao diện` / phím `H` hiện ẩn toàn bộ dashboard/thẻ/nhãn và vẫn giữ các đường chạy).
> 3. *(Tùy chọn)* Hiện bãi đỗ tuần tự 1 chiều FIFO + vạch đường/mũi tên đã áp dụng đầy đủ cho `CTU` và `AGV`; riêng `AMM` vẫn giữ đường ra từ `Bãi chờ AMM` cũ — chỉ cần nâng cấp thêm nếu muốn đồng bộ tuyệt đối cả 3 đội xe.
>
> *(Đã hoàn tất đồng bộ Google Drive ngày `2026-12-15`: `replay_des_4lines.html`, 2 file slide PPTX VI/JP và `AMS_FUSERライン動画.zip` `626,52 MB` đều đã lên Drive — xem mục Google Drive & kho NAS PTHTCT bên dưới.)*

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
   - **Đủ 80/80 trạm K gọn nhẹ, 8 cổng ròng rọc chuyển khay KIT, chế độ `Ẩn giao diện`, thước đo cộng dồn & soi thùng 3D từng mã:** Mỗi trạm K gồm **`Giá STD` xếp dọc** (`0,46 m` rộng lối, 2 tầng trượt ống mở phẳng gầm để đẩy trả vỏ không bị bậc), **giá giữa hình chữ L bậc thang (`gia_ori_rack.glb`)**, **giá sau thu gọn 1–3 tầng theo nhu cầu thực tế (`43` trạm 1 tầng · `31` trạm 2 tầng · `6` trạm 3 tầng, cắt bỏ 8 giá phụ thừa chỉ giữ `4` giá phụ tại 4 trạm nóng >50 thùng/ngày)**, `Bàn thao tác 3 tầng` + `80` công nhân + `72` cầu nối khay KIT giữa các trạm. Tại cả 2 đầu **Đông (`K10→K11`)** và **Tây (`K20→K1`)** của 4 line đặt **8 cổng ròng rọc nâng hạ chuyển khay KIT trên cao** (`16` ray nối `Placon`, `16` nôi nâng, `16` đối trọng trong khung PVC + biển cảnh báo; chu kỳ 5 pha nâng thẳng đứng → lăn vượt hành lang ở cao độ `2,38 m` > `2,12 m` AGV → hạ xuống bàn đích). Bấm trực tiếp vào bất kỳ ca thao tác `K1–K20` (3D hoặc 2D) để xem danh sách mã linh kiện, **thời điểm gọi xe & công thức tính ngưỡng thay số thật từng mã** (popup phóng to dễ đọc), bấm `Đến lúc gọi →` nhảy tới đúng giây gọi xe, hoặc bấm `Soi thùng 3D` để chiếu sáng đúng ô đặt thùng 3D kèm nhãn tự tránh popup. Có công tắc **`Ẩn giao diện / Hiện giao diện`** (phím tắt `H` / `Esc`) tắt toàn bộ nút, bảng thống kê, thẻ, nhãn và tia gọi xe để chỉ quan sát vật thể & tuyến di chuyển, kèm thanh góc trên-phải chuyển mượt sang **2 góc máy trình chiếu** (`Góc kho AMS` phím `1` · `Góc line` phím `2`, song ngữ VI/JP). Tốc độ phát hỗ trợ `1x / 5x / 10x / 30x / 60x / 120x` (**mặc định `5x`**). Công cụ **`Đo kích thước`** (3D/2D) tự cộng dồn tổng chiều dài đa đoạn + ước tính thời gian chạy ở `25 m/phút` (hiện ngay trên thanh đo và nhãn nổi tại đầu mút), tự bắt dính đầu mút `≤ 1 m` và hỗ trợ `↩ Xóa cuối` (`Ctrl+Z`). Ở chế độ toàn màn hình có thanh điều khiển nổi riêng kèm phím tắt `Space` (Chạy/Dừng), `←`/`→` (tua `±5 s`), `Shift + ←/→` (`±60 s`).
   - **Cơ chế gọi hàng PULL đếm ngược Takt `115 s` theo `1,15 × P95` (thống nhất cả 3 loại `ORI-CON`, `非ORI-CON`, `CELL-CON`):** Đặt thùng mới lên bàn thao tác là trigger bắt đầu đếm ngược tồn kho lý thuyết theo nhịp `Takt 115 s` (không gọi bù ngay khi vừa đặt thùng); hệ thống tự phát lệnh gọi `+1` thùng tại mốc `⌈1,15 × P95 Lead Time / 115⌉ × định mức`. Nhờ đó **`476/488` mã (`97,5%`) chỉ giữ đúng `1` thùng trên công đoạn**, còn đúng **`12` mã siêu nhanh** (như `K6 3V2L700140`, `K18 3V2XC29011`, `K11 3V2ND29010`, `DLP K15 3V2L712010`) giữ đệm tối thiểu vừa đủ để cả 3 phương án A/B/C đạt `0,0` dừng line (`0/5` lượt).

---

## Cấu trúc thư mục (đã quy hoạch sạch theo chức năng)

```text
PM_mophongLayoutAMS/
├── .gitignore                                          # Chặn *.mp4, *.zip, 4 thư mục tài liệu nội bộ NAS, ~$*, cache
├── README.md                                           # Tài liệu hướng dẫn này
├── project_paths.py                                    # Điểm định nghĩa đường dẫn duy nhất cho toàn bộ script & test
├── 20261215 Họp mô phỏng 4 line Iris.xlsx              # Biên bản yêu cầu họp ngày 15/12 (bác Hanazaki & yêu cầu điền cột mới)
├── goc_kho.png                                         # Ảnh chụp góc kho AMS trong mô phỏng 3D (15/12)
├── goc_line.jfif                                       # Ảnh thực tế trình chiếu mô phỏng 3D tại xưởng (15/12)
├── tai-lieu-mo-phong/                                  # Toàn bộ tài liệu đầu vào & tài liệu gốc PTHTCT + PULL
│   ├── README-DOC-HIEU.md                              # Lộ trình đọc hiểu 4 bước + bảng ánh xạ tham số code <-> tài liệu gốc
│   ├── 00-du-lieu-khach-hang/                          # 2 file Excel nguồn bất biến (track trên GitHub)
│   │   ├── Dữ liệu mô phỏng 4 line 1 (2).xlsx          # Nguồn DUY NHẤT (bản 2026-12-15 thêm cột L: 2.466.664 B, SHA-256: fcd4fbb638b6ad31 — chờ sửa parser theo tiêu đề cột)
│   │   └── Ảnh FlexSim.xlsx                            # 6 ảnh chụp FlexSim 2025 (23 mã FUSER, SHA-256: fecd29d4998373c2)
│   ├── 01-co-che-PULL-va-APS/                          # [Cục bộ + Google Drive] PULL WG-5, tín hiệu AGV/AMM, APS
│   ├── 02-thiet-bi-AGV-CTU-AMM/                        # [Cục bộ + Google Drive] Slide AGV 11.11, thiết bị 11.11/11.18, CELL-CON, Q&A AMM
│   ├── 03-bam-gio-va-map-CTU/                          # [Cục bộ + Google Drive] Bấm giờ xuất kho, map CTU 207s, lệnh RFID, 2 file .7z
│   └── 04-ban-ve-ban-ke-va-kho-AMS/                    # [Cục bộ + Google Drive] AMS Flow, Hancon rack, Location Master, CAD bàn BTT1/BTT2
├── bao-cao/                                            # Thành phẩm cuối để mở xem & trình bày (không lẫn mã nguồn)
│   ├── replay_des_4lines.html                          # Trình xem 2D/3D offline (~13,30 MB nhờ nén gzip 20 GLB, 6 tab, tốc độ mặc định 5x, công tắc Ẩn giao diện H/Esc + chuyển nhanh 2 góc máy Góc kho AMS [1] / Góc line [2], bãi đỗ tuần tự FIFO CTU/AGV 90°, thanh phát toàn màn hình Space/←/→ ±5s, 80 trạm K soi thùng 3D & công thức ngưỡng, 8 cổng ròng rọc KIT, 2 máy Matecon, ACR càng trái, VI | 日本語)
│   ├── TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx      # Slide 10 trang 16:9 tiếng Việt
│   ├── TinhtoanthietbiCTU_AMM_AGV-4 line AMS - JP.pptx # Slide 10 trang 16:9 tiếng Nhật
│   ├── ban-do-lien-ket-v2.html                         # Báo cáo kiểm toán BOM & nghiệp vụ đầy đủ
│   └── luu-tru-cu/ban-do-lien-ket.html                 # Bản v1 cũ (giữ nguyên để đối chiếu)
├── mo-phong-des/                                       # Phase 2: Engine DES v4.1 (586 ô ControlPoint 2,0 m không xuyên nhau, bãi đỗ FIFO CTU/AGV), PULL gọn 1,15×P95 & ACR càng trái
│   ├── des_engine.py                                   # Bộ mô phỏng DES v4.1 (586 ô ControlPoint 2,0 m, bãi đỗ tuần tự FIFO CTU/AGV, ACR càng trái 1 lượt mặt trái / 3 lượt mặt phải, PULL đếm ngược Takt 115s 1,15×P95, Q5/Q6/Q7, 5 ngày × 5 seeds)
│   ├── build_replay.py                                 # Script đóng gói bao-cao/replay_des_4lines.html (nén gzip 20 GLB, công tắc Ẩn giao diện, vạch/mũi tên bãi đỗ CTU/AGV, tab Điểm vấn đề động theo DES_REPORT, popup phóng to kèm công thức ngưỡng, VI/JP)
│   ├── test_des_engine.py                              # Bộ test tự động 16 hạng mục (SHA-256, 0 đè xe, 0 teleport bãi đỗ FIFO CTU/AGV, Ẩn giao diện E2E, ACR càng trái, PULL 1 thùng 476 mã, toàn màn hình Space/←/→, Playwright E2E)
│   ├── des_summary.txt                                 # Bảng tóm tắt kết quả DES dạng chữ
│   ├── des_report.json                                 # Toàn bộ số liệu đầu ra có cấu trúc
│   └── des_traces.json.gz                              # Dữ liệu nén gzip delta_cs_cm_v1 (~8,58 MB, gồm lịch sử băng tải, bãi đỗ FIFO CTU/AGV, ACR càng trái & đổi thùng tại 80 trạm)
├── phan-tich/                                          # Phase 1: BOM chuẩn hóa, tham số chốt & script sinh báo cáo/slide
│   ├── cleaned_bom_4lines.xlsx                         # BOM 6 sheet chuẩn hóa từ Excel (2)
│   ├── tham-so-nghiep-vu-chot.md                       # Bộ tham số chốt (Excel (2) + đối chiếu PTHTCT)
│   ├── tham-so-nghiep-vu-chot.json                     # Phiên bản JSON cho des_engine.py đọc trực tiếp
│   ├── audit_and_build.py                              # Script kiểm toán & xuất cleaned_bom_4lines.xlsx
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
   - **Thư mục `bao-cao/` (4 file thành phẩm mới nhất: HTML 3D/2D, báo cáo v2, slide VI & JP):** https://drive.google.com/drive/folders/1XVbC0kmEEA7rk8_Fw_ZY17iSblFGLIpZ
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

# 5. Chạy toàn bộ 30 bài test tự động (16 test DES + 14 test BOM/HTML v2) & kiểm tra lint
python -X utf8 -m unittest discover -s mo-phong-des -p "test_*.py" -v
python -X utf8 -m unittest discover -s phan-tich -p "test_*.py" -v
python -X utf8 -m ruff check --select F,E9 project_paths.py assets-3d\generate_assets.py phan-tich\*.py mo-phong-des\*.py
```

---

## Tóm tắt kết quả DES v4.0 (`mo-phong-des/des_summary.txt`)

Cấu hình chạy: **5 ngày làm việc liên tiếp (`Ngày 1 (T2)` → `Ngày 5 (T6)`) = `136.850 s` thời gian chạy máy** (`5 × 238 × 115 s`, đồng hồ thực tế `07:45–17:15` với 3 khung nghỉ `10:00–10:10`, trưa `11:30–12:30`, `15:00–15:10` mà **line và xe cùng tạm dừng đồng bộ** theo xác nhận khách hàng) × **5 random seeds (`11, 22, 33, 44, 55`)**, mô phỏng trực tiếp trên **mạng `586` ô `ControlPoint` (~2,0 m, sức chứa 1 xe/ô, khoảng cách tối thiểu `1,760 m` tại `CTU_EN_0 ↔ CTU_B_0_3`)** khớp 1:1 `Total layout.2` và mặt bằng kho AMS dọc PTHTCT, bảo toàn chính xác 6 trạng thái FlexSim (`maxStateErr = 0,0 s`, `sameProcViol = 0`, `UT_stops = 2.732`), bảo toàn tồn vỏ **`HAN_C棚` chuẩn `PA 2` (`96` vỏ)** và đạt **`0` va chạm / `0` vượt xe / `0` bước nhảy bãi đỗ CTU & AGV** khi quét toàn bộ trace 5 ngày trên cả 7 kịch bản (kèm theo dõi tồn kho trực tiếp 488 mã, tia gọi xe 2D/3D, giờ gọi xe + công thức ngưỡng + soi thùng 3D từng mã).

### 1. Kiểm tra file nguồn duy nhất `Dữ liệu mô phỏng 4 line 1 (2).xlsx`

- **Bản đã chạy DES v4.0 bên dưới:** SHA-256 `954482a84ecc1325` (`2.465.203 B`, `2026-12-11`), `0` lỗi công thức `#`, `0` link ngoài / `VLOOKUP`, `0` mã trùng cờ `CTU+AGV`, `0` lỗi chính tả `SDT19`, mở khóa `Print_Area` trên `Total layout.1` / `Total layout.2`. *(Bản mới đồng bộ từ NAS ngày `2026-12-15` có SHA-256 `fcd4fbb638b6ad31`, `2.466.664 B`, chỉ chèn thêm cột trống `L: Số lượng thùng trên line` — chờ sửa parser đọc theo tên cột.)*
- Quãng đường trung bình theo tải thùng: `CTU = 314,20 m` (`754,1 s`), `AGV = 245,04 m` (`588,1 s`), `AMM = 332,93 m` (`799,0 s`).
- Mức sàn tính tay (100% bận, chưa tính chờ/tắc): `ACR = 6,41`, `CTU = 15,34`, `AGV = 9,20` (gom `2,5 th/chuyến`) đến `10,62` (thực tế `2,10 th/chuyến`), `AMM = 0,34`.

### 2. Đối chuẩn với FlexSim 2025 (`23 mã FUSER`, `Takt = 115 s`, `Trigger = 8`)

| Kịch bản | Kết quả DES v4.0 | Tham chiếu FlexSim 2025 (`Ảnh FlexSim.xlsx`) |
| --- | --- | --- |
| `1 ACR + 1 CTU` | Dừng line tại `11.155,0 s` (`3V2ND25730 / STD15`), `9` chuyến/5 ngày, active `CTU = 65,0%`, `ACR = 19,7%` | Dừng line tại `7.047,93 s`, `CTU = 73,79%`, `ACR = 17,77%` |
| `3 ACR + 5 CTU` | `0` dừng line, `181` chuyến/5 ngày, `equiv + homeBlk`: `CTU = 84,3%`, `ACR = 69,7%` | `0` dừng line, `CTU = 77,22–83,16%`, `ACR = 64,5–67,96%` |

### 3. Các phương án cấu hình 4 Line AMS tích hợp `(ACR, CTU, AGV, AMM)`

| Cấu hình | `(ACR, CTU, AGV, AMM)` | Tổng xe | Chi phí AGV mới (tham khảo) | Tỷ lệ bận `U` (`ACR/CTU/AGV/AMM`) | `Line Stop` TB (số lượt dừng) | Lưu lượng cửa cuốn |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| Đối chiếu FlexSim cũ | `(3, 5, 10, 1)` | 19 | 88.570 USD | `99,9 / 99,5 / 97,1 / 67,0%` | `82.861,6` (`5/5`) | `98,2/h` (đỉnh `107/h`) |
| Thử giữ kệ cũ (3 th CTU / 2 th AGV) | `(9, 25, 16, 2)` | 52 | 141.712 USD | `74,0 / 76,6 / 72,1 / 34,7%` | `146,8` (`5/5`) | `206,5/h` (đỉnh `235/h`) |
| **Phương án A — Chỉ xuất hàng** (`Inbound 0`, `CTU 100%`) | `(9, 25, 15, 2)` | **51** | 132.855 USD | `74,7 / 77,4 / 77,0 / 34,8%` | **`0,0` (`0/5`)** | `207,4/h` (đỉnh `235/h`) |
| **Phương án B — Đề xuất thực tế** (`Inbound 300`, `CTU 95%`) | `(14, 27, 16, 2)` | **59** | **141.712 USD** | `77,0 / 78,4 / 75,6 / 36,4%` | **`0,0` (`0/5`)** | `208,1/h` (đỉnh `235/h`) |
| **Phương án C — Dự phòng cao** (`Inbound 516`, 2 đợt, `CTU 90%`, `AMM max 5`) | `(18, 30, 17, 2)` | **67** | 150.569 USD | `77,4 / 77,8 / 75,1 / 39,8%` | **`0,0` (`0/5`)** | `208,3/h` (đỉnh `234/h`) |

*(Đơn giá AGV tham khảo theo tài liệu PTHTCT 11/2026: `8.857 USD/xe = 5.218 USD` thân + `3.639 USD` khung 3 tầng tự động; chưa gồm `ACR`, `CTU`, `AMM`. Tồn tối thiểu giá `HAN_C棚` PA 2 đạt `92–93/96` ở cả 3 phương án A/B/C.)*

- **Phân rã `Chờ đường / kẹt` ở Phương án B (59 xe — xem trực quan bằng ô tích `Chờ đường / kẹt` & tooltip từng mảnh donut trong `replay_des_4lines.html`):**
  - `ACR (14 xe)`: `3,95%` (`252,6 ph/ngày`: `ACR_B2_EXIT` `139,3 ph`, `ACR_B3_EXIT` `113,3 ph`, càng gắp bên trái — 1 lượt mặt trái lối đi / 3 lượt mặt phải quay 180° ở đầu lối thoáng ngoài dãy kệ, 0 xoay ở cổng băng tải).
  - `CTU (27 xe)`: **`22,36%` (`2.753,7 ph/ngày`)** = **`19,35%` kẹt 1 làn trên hành lang & đường nối (`2.383,9 ph`)** + **`3,00%` dừng lỗi nhỏ (`369,9 ph`)**.
  - `AGV (16 xe)`: **`13,60%` (`992,9 ph/ngày`)** = **`7,95%` kẹt 1 làn trên hành lang & đường nối (`580,0 ph`)** + **`5,66%` chờ gom hàng trong cửa sổ 300 s (`412,9 ph`)**.
  - `AMM (2 xe)`: `5,79%` (`52,8 ph/ngày`) — 100% chờ 1 làn trên hành lang giữa & đường về.
  - **Top điểm kẹt đường thực tế trên mạng `ControlPoint 2,0 m`:** hành lang giữa `DLP` (`893,8 ph/ngày`, `22,0%` — nơi `AGV` dừng `100 s/thùng` chắn đoàn `CTU` đi tiếp sang `IMAGE`), hành lang giữa `CONVEYING` (`586,2 ph/ngày`, `14,5%`), hành lang giữa `FUSER` (`577,9 ph/ngày`, `14,3%`), chờ gom hàng `AGV` (`412,9 ph/ngày`, `10,2%`), dừng lỗi nhỏ `CTU` (`369,9 ph/ngày`, `9,1%`), trả vỏ `Oricon` tại điểm `32` (`207,7 ph/ngày`, `5,1%`), đường chính ra xưởng (`176,0 ph/ngày`), hành lang `IMAGE` (`167,6 ph/ngày`), đường về trong kho (`145,2 ph/ngày`), nhánh xuất `ACR Block 2` (`139,3 ph/ngày`), đường về chung phía Nam (`130,3 ph/ngày`), nhánh xuất `ACR Block 3` (`113,3 ph/ngày`), hàng chờ cổng lấy/sạc `CTU` (`57,6 ph/ngày`) và đường ra trong kho (`47,2 ph/ngày`).
  - **Cơ hội Kaizen giảm xe:** Chính cơ chế chặn cứng 1 làn sau `AGV` dừng `100 s/thùng` làm đội thêm `+4` đến `+6 CTU` và `+1 AGV` so với kịch bản có chỗ né (`v3.2`). Nếu bố trí điểm tránh cho `AGV` hoặc rút thời gian dừng thao tác `100 s` tại `DLP` và `CONVEYING`, có thể tiết kiệm ngay **`4–5 CTU` và `1 AGV`**.
- **Thu gọn giá sau & giữ đệm tối thiểu cho nhóm mã siêu nhanh (Q6 — xem chi tiết & nút chạy thử 3D tại tab `Điểm vấn đề` trong `replay_des_4lines.html`):**
  - **Linh hoạt gọn nhẹ theo ngày** (`43` trạm 1 tầng · `31` trạm 2 tầng · `6` trạm 3 tầng + chỉ giữ `4` giá phụ tại 4 trạm nóng >50 th/ngày, bỏ 8 giá phụ thừa, PA B 59 xe): **`0,0` dừng (`0/5`)**.
  - **Chỉ 1 giá 3 tầng** (tối đa `6 th CTU / 5 th AGV`, chưa kê giá phụ, PA B 59 xe): vẫn giữ **`0,0` dừng (`0/5`)**.
  - **Ép cứng giả định cũ** (`3 th CTU / 2 th AGV`): dừng **`233,8` lượt/5 ngày** (`5/5`, sớm nhất `690 s`, tập trung ở `3V2L700140` và `3V2XC29011`).
- **Quy tắc PULL đếm ngược Takt 115 s theo `1,15 × P95` cho cả 3 loại `ORI-CON`, `非ORI-CON`, `CELL-CON` (Q7 — trên PA B 59 xe):**
  - **Đặt thùng lên bàn → đếm ngược Takt 115 s (`box_place`, `476` mã giữ 1 thùng + `12` mã nhanh giữ đệm):** **`0,0` dừng (`0/5`)**, thời gian chờ về trung bình/P95 `CTU = 1.023,6 / 1.384,7 s`, `AGV P95 = 900,8 s`, `AMM P95 = 2.529,3 s`; tương đương cách gọi theo chiếc lẻ cũ (`legacy_piece`: `0,0` dừng, `CTU = 1.001,7 / 1.346,8 s`).
  - **Ép cứng chỉ 1 thùng/mã (`box_place_1box`, ép `≤ 1` thùng cho đủ 488/488 mã, bỏ đệm nhóm mã nhanh):** dừng **`2.216,4` lượt/5 ngày** (`5/5`, sớm nhất ngay `460 s`, riêng `AMM` vẫn `0,0` dừng) do nhóm mã chạy siêu nhanh có thời gian tiêu thụ 1 thùng ngắn hơn thời gian xe đi về.
  - **Thử giảm đội xe dưới quy tắc mới (vẫn giữ đệm mã nhanh):** `56 xe` (`14 ACR, 25 CTU, 15 AGV, 2 AMM`, `CTU = 84,6%`, dừng `0,2` — `1/5` ở `3V2ND21510`) hoặc `54 xe` (`13 ACR, 24 CTU, 15 AGV, 2 AMM`, `CTU = 87,7%`, `0/5`), nhưng biên dự phòng `CTU` mỏng dần khi vận hành thực tế.
- **Độ nhạy chính (chi tiết xem `mo-phong-des/des_summary.txt` hoặc tab `Bảng số liệu` trong `replay_des_4lines.html`):**
  - **Nhập kho dùng chung `ACR`:** `0 th/ngày → 9 ACR` (`74,7%`), `150 th/ngày → 11 ACR` (`79,3%`), `300 th/ngày → 14 ACR` (`77,1%`, chia Block 50:50 = `7+7` đạt `77,1%`), `516 th/ngày → 18 ACR` (`77,3%`).
  - **Băng tải xuất kho (`97 s` vs `194 s`), sức chứa vật lý `20 thùng` (chặn ngược ACR) & luồng `HAN-CON`:** đổi `97 → 194 s` làm `CTU avg_LT` tăng `839,5 → 934,2 s`, không đổi số xe; tải cấp `HAN-CON` là `5,76` chuyến/ngày (đi thẳng mép Đông băng tải AMS vào `CELL-入庫` & `HAN_C棚`, không chiếm chuyến `CTU`, tồn tối thiểu `92–93/96`, hồi qua `Baffa` `7,24 th/ngày`). Sức chứa vật lý băng tải xuất kho là `20 thùng`: ở Phương án A/B/C đạt `0` lần chặn ngược ACR.
  - **Quy tắc gom `AGV` & vị trí sạc `A`:** xuất phát tại vòng vàng `A` sát cửa cuốn (V/W `235–263 m`), gom tối đa 3 thùng **khác công đoạn** trong `300 s`, nhận `100 s` + cấp và thu vỏ gầm bàn `100 s/thùng` cho cỡ mẻ trung bình `2,08 th/chuyến` → cần **`15–17 AGV`** (`77,1% / 72,4% / 68,2%`; bãi xa cũ cần `19 AGV`; chạy lẻ 1 thùng cần `27 AGV` và đẩy cửa cuốn lên `281,8/h`).
  - **Tỷ lệ lỗi & thời gian sạc `CTU`:** dưới tắc 1 làn sau `AGV`, độ sẵn sàng `100% → 25 CTU` (`77,9%`), `95% → 27 CTU` (`78,1%`), `90% → 29–30 CTU` (`80,3% / 77,5%`).
  - **Thao tác `AMM`:** theo điều kiện khách hàng `127 s/cellcon` kèm hành lang 1 làn dưới PULL 1 thùng gọn nhẹ, 1 `AMM` bận `68,6%` (`max 6`) / `70,0%` (`max 5`, có `0,2` lượt thiếu); khuyến nghị **`2 AMM`** (1 chạy + 1 dự phòng bảo trì, bận `34,9%–39,8%`, `0,0` dừng).
  - **Tồn kho đầu Ngày 1 (Q5 — đối chiếu tài liệu PTHTCT `PULL供給・払い出し方式検討結果(VN)_20261109.pptx` Slide 6 *"Bố trí ban đầu"*, thử trên Phương án B `59 xe`, chọn xem trực tiếp ở ô `Phương án` & tab `Tồn đầu Ngày 1 (PULL)`):**
    - `Đầu Ngày 1 = 0` (trống trơn 488 mã, ưu tiên phát đợt 1 đồng loạt lúc `07:45`): băng tải xuất kho bão hòa `20/20` thùng, mất **`270,0 phút`** mới cấp đủ thùng đầu tiên cho cả 4 line (`FUSER 238,7 / CONVEYING 246,1 / DLP 270,0 / IMAGE 205,6 phút`), hụt `139,6–145,4` máy/line ở Ngày 1 (`30.769,8` lượt thiếu N1, `488/488` mã).
    - `Đầu Ngày 1 = Sẵn 1 thùng/mã`: chạy ngay `07:45` (`0 phút` chờ), hụt `14,2` lượt ở Ngày 1 (chủ yếu `CONVEYING` `7,8` máy) và `148,6` lượt ở Ngày 2–5 (`45,2` mã) do sóng đặt hàng đồng pha khi mọi mã cùng bắt đầu tròn 1 thùng.
    - `Đầu Ngày 1 = Đủ ngưỡng PULL ổn định`: `0 phút` chờ khởi động, **`0,0` lần dừng line (`0/5` seeds)** suốt cả 5 ngày (T2–T6).

---

## Tài liệu gốc nội bộ, bản báo cáo trên Google Drive & Kho tài liệu NAS PTHTCT

Thư mục dự án trên Google Drive: https://drive.google.com/drive/folders/1_vLT_N-QY_rYSoR1lzLm-dhhGhZuIXhn

Vì repo GitHub để chế độ Public cho tiện đồng bộ mã nguồn, các tài liệu nội bộ công ty, video nặng và bản sao thành phẩm phát hành được lưu đồng bộ trên Google Drive riêng tư (đã đối chiếu khớp 100% dung lượng byte ngày `2026-12-16`):
- **Thư mục `bao-cao/` (4 file thành phẩm mới nhất):** https://drive.google.com/drive/folders/1XVbC0kmEEA7rk8_Fw_ZY17iSblFGLIpZ
  - [`replay_des_4lines.html`](https://drive.google.com/file/d/1a3luNXR1GxC9Ts9HTkX5UooalRcyDLiO/view) (`13,30 MB` · `13.296.124 B`)
  - [`ban-do-lien-ket-v2.html`](https://drive.google.com/file/d/12ow-ucN4LRJyQBEQtal1NAcI3G2hVd3_/view) (`2,14 MB` · `2.141.904 B`)
  - [`TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx`](https://drive.google.com/file/d/1nZM8en5MFE6ZssQQJWiCzMwCNCbv5Ngw/view) (`2,97 MB` · `2.971.312 B`)
  - [`TinhtoanthietbiCTU_AMM_AGV-4 line AMS - JP.pptx`](https://drive.google.com/file/d/1o6s1qbLZ8ek5OxAV2ib1145nyy-QTK9D/view) (`3,17 MB` · `3.168.696 B`)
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

1. **Xử lý nhóm mã chạy siêu nhanh dưới cơ chế PULL `1,15 × P95`** (4 mã dẫn đầu đã giảm đệm từ `10/7/7/5` xuống `3V2L700140`: `8 th`, `3V2XC29011`: `6 th`, `3V2ND29010`: `5 th`, `3V2L712010`: `4 th` — chốt 4 giá phụ mở rộng tại 4 trạm nóng hoặc dùng 1 giá 3 tầng `≤6 CTU / ≤5 AGV`) & rà soát **nhân công + số cổng xếp/dỡ tại kho ngoài Oricon (`gốc A`)** cho `544 thùng AGV/ca` (`15,1 giờ-người/ngày`).
2. **Sản lượng & khung giờ nhập kho dùng chung `ACR Block 2 & 3`:** chốt nhập ngoài giờ SX (`0 th/ngày → 9 ACR`) hay nhập song song (`300 → 14 ACR`, `516 → 18 ACR`).
3. **Cân bằng điện năng sạc `20 s/chuyến` & kế hoạch khắc phục lỗi `CTU`:** xác nhận cân bằng pin `20 s` với NCC thiết bị, số cọc sạc thực tế và lộ trình nâng độ ổn định `CTU` từ mức chạy thử `27,3%` (`3/11 OK`) lên `90%–95%`.
4. **Chốt tham số đầu vào còn mở:** băng tải xuất kho (`97 s` hay `194 s`), quy tắc cắt cứng `300 s` của `AGV`, thao tác `AMM` (`127 s` Excel vs `180 s` kỹ thuật), và chính sách chạy nạp đệm/sạc pin trong giờ nghỉ trưa `11:30–12:30`.
5. **Kiểm tra mặt bằng thực tế & cơ hội Kaizen:** xác nhận cửa cuốn `~208 lượt/giờ` (đỉnh `235/giờ`) + giao cắt hành lang `EV` với xe thành phẩm, diện tích bãi đậu `27 CTU + 16 AGV`, tầm với tầng 3 bàn `BVL-BTT-001-A` (`~1.404 mm` so với `1.300 mm` của `AMM`), và cơ hội bố trí hốc tránh `AGV` tại `DLP` & `CONVEYING` để giảm `4–5 CTU`.
