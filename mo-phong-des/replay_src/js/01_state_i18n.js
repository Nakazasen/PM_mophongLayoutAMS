const DES_REPORT_GZ_B64 = "__REPORT_GZ_B64__";
const DES_TRACES_META_GZ_B64 = "__TRACES_META_GZ_B64__";
const DES_SCENARIO_GZ_B64 = __SCENARIO_CHUNKS_JSON__;
const GLB_B64 = __GLB_JSON__;
const SVG_URIS = __SVG_JSON__;
let DES_REPORT = null;
let DES_TRACES = null;
let NOTE_POOL = [];
let STATES = ['LoadedTravel', 'EmptyTravel', 'Blocked', 'LoadUnload', 'Charging', 'Idle'];
let STATE_COLORS = ['#facc15', '#f97316', '#1d4ed8', '#a855f7', '#10b981', '#94a3b8'];
let SCENARIO_KEYS = [];
const SCENARIO_CACHE_MAX = 2;
const scenarioCacheOrder = [];
let scenarioLoadSeq = 0;

async function decodeGzBytes(b64) {
  const binStr = atob(b64);
  const bytes = new Uint8Array(binStr.length);
  for (let i = 0; i < binStr.length; i++) bytes[i] = binStr.charCodeAt(i);
  const ds = new DecompressionStream('gzip');
  const stream = new Blob([bytes]).stream().pipeThrough(ds);
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

async function decodeGzJson(b64) {
  const binStr = atob(b64);
  const bytes = new Uint8Array(binStr.length);
  for (let i = 0; i < binStr.length; i++) bytes[i] = binStr.charCodeAt(i);
  const ds = new DecompressionStream('gzip');
  const stream = new Blob([bytes]).stream().pipeThrough(ds);
  const txt = await new Response(stream).text();
  return JSON.parse(txt);
}
const glbBytesMap = {};

function unpackScenarioSegs(sc, encoding) {
  if ((encoding !== 'delta_cs_cm_v1' && encoding !== 'delta_cs_cm_v2') || !sc || sc._unpacked) return sc;
  const isV2 = encoding === 'delta_cs_cm_v2';
  const vehs = sc.vehicles || [];
  for (let vi = 0; vi < vehs.length; vi++) {
    const segs = vehs[vi].segs || [];
    let curCs = 0;
    let px = 0, pz = 0, pf = 0, pe = 0, pn = 0;
    for (let i = 0; i < segs.length; i++) {
      const s = segs[i];
      const t0Cs = curCs + s[0];
      const t1Cs = t0Cs + s[1];
      curCs = t1Cs;
      if (!isV2) {
        s[0] = t0Cs * 0.01;
        s[1] = t1Cs * 0.01;
        const pts = s[3];
        for (let j = 0; j < pts.length; j++) pts[j] *= 0.01;
      } else {
        const pEnc = s[3];
        let ptsCm;
        if (pEnc === 0) {
          ptsCm = [px, pz];
        } else if (pEnc[0] === null) {
          ptsCm = pEnc.slice(1);
          px = ptsCm[ptsCm.length - 2];
          pz = ptsCm[ptsCm.length - 1];
        } else {
          ptsCm = [px, pz];
          let cx = px, cz = pz;
          for (let j = 0; j < pEnc.length; j += 2) {
            cx += pEnc[j];
            cz += pEnc[j + 1];
            ptsCm.push(cx, cz);
          }
          px = cx;
          pz = cz;
        }
        const ptsM = new Array(ptsCm.length);
        for (let j = 0; j < ptsCm.length; j++) ptsM[j] = ptsCm[j] * 0.01;
        if (s.length === 7) {
          pf = s[4]; pe = s[5]; pn = s[6];
        } else if (s.length === 5) {
          pn = s[4];
        }
        segs[i] = [t0Cs * 0.01, t1Cs * 0.01, s[2], ptsM, pf, pe, pn];
      }
    }
  }
  sc._unpacked = true;
  return sc;
}

const VIRTUAL_SCENARIO_CFGS = {
  fast11_three_tier: {
    n_acr: 14, n_ctu: 27, n_agv: 16, n_amm: 2,
    inbound: 300, ctu_avail: 0.95, init_stock_mode: 'steady',
    amm_max_batch: 5, conv_s: 194, rack_policy: 'three_tier_only', pull_trigger_mode: 'box_place', n_shifts: 1,
  },
  fast11_rigid: {
    n_acr: 14, n_ctu: 27, n_agv: 16, n_amm: 2,
    inbound: 300, ctu_avail: 0.95, init_stock_mode: 'steady',
    amm_max_batch: 5, conv_s: 194, rack_policy: 'rigid_3_2', pull_trigger_mode: 'box_place', n_shifts: 1,
  },
  pull_box_place_1box: {
    n_acr: 14, n_ctu: 27, n_agv: 16, n_amm: 2,
    inbound: 300, ctu_avail: 0.95, init_stock_mode: 'steady',
    amm_max_batch: 5, conv_s: 194, rack_policy: 'flexible', pull_trigger_mode: 'box_place_1box', n_shifts: 1,
  },
  pull_legacy_piece: {
    n_acr: 14, n_ctu: 27, n_agv: 16, n_amm: 2,
    inbound: 300, ctu_avail: 0.95, init_stock_mode: 'steady',
    amm_max_batch: 5, conv_s: 194, rack_policy: 'flexible', pull_trigger_mode: 'legacy_piece', n_shifts: 1,
  },
};

async function ensureScenarioLoaded(key) {
  if (!DES_TRACES) return null;
  if (DES_TRACES.scenarios[key]) {
    const idx = scenarioCacheOrder.indexOf(key);
    if (idx >= 0) scenarioCacheOrder.splice(idx, 1);
    scenarioCacheOrder.push(key);
    return DES_TRACES.scenarios[key];
  }
  if (key in VIRTUAL_SCENARIO_CFGS) {
    const res = runBrowserDES(VIRTUAL_SCENARIO_CFGS[key]);
    const sc = res.trace;
    sc.label = (SCENARIO_LABELS[currentLang] && SCENARIO_LABELS[currentLang][key]) || key;
    DES_TRACES.scenarios[key] = sc;
    return sc;
  }
  const chunkB64 = DES_SCENARIO_GZ_B64[key];
  if (!chunkB64) return null;
  const sc = unpackScenarioSegs(await decodeGzJson(chunkB64), DES_TRACES.trace_encoding);
  DES_TRACES.scenarios[key] = sc;
  scenarioCacheOrder.push(key);
  while (scenarioCacheOrder.length > SCENARIO_CACHE_MAX) {
    const evictKey = scenarioCacheOrder.shift();
    if (evictKey && evictKey !== key && evictKey !== currentKey && evictKey !== 'custom_live' && !(evictKey in VIRTUAL_SCENARIO_CFGS)) {
      delete DES_TRACES.scenarios[evictKey];
    }
  }
  return sc;
}

function noteText(v) {
  if (typeof v === 'number') return NOTE_POOL[v] || '';
  return v ? String(v) : '';
}

let currentLang = 'vi';
try {
  const savedLang = localStorage.getItem('ams_replay_lang');
  if (savedLang === 'vi' || savedLang === 'ja') currentLang = savedLang;
} catch (_err) {
  currentLang = 'vi';
}
let activeSubTabId = 'stab-grids';
let sensTabWired = false;

const UI_TEXT = {
  vi: {
    docTitle: 'Mô phỏng cấp linh kiện 4 line AMS (3D, 2D và Bảng số liệu)',
    brandTitle: 'Mô phỏng 4 line AMS',
    brandSub: 'Chạy ngoại tuyến: 4 loại xe và 80 giá STD',
    lblScenario: 'Phương án:',
    lineModeAria: 'Phạm vi dây chuyền',
    btnMode4Line: '4 Line AMS',
    btnModeFuser: 'Chỉ 1 Line FUSER',
    btnMode4LineTitle: 'Chạy đầy đủ cả 4 dây chuyền AMS (488 mã linh kiện)',
    btnModeFuserTitle: 'Kiểm chứng riêng 1 line FUSER — tự động ẩn 3 line kia và dịch tuyến quay đầu về ngay cuối FUSER (X = 59,2 m)',
    btnToggleKanban: 'Kanban',
    btnToggleKanbanTitle: 'Bật hoặc tắt bảng Kanban thực tích nổi trên góc khung hình',
    hdrKanban: 'Bảng Kanban thực tích từng line',
    kanbanRun: 'RUN',
    kanbanStop: 'STOP',
    kanbanStopMode: 'Dừng line thật · Takt 115s',
    kanbanNoWaitMode: 'Chế độ đếm thiếu · Takt 115s',
    tab3d: 'Xem 3D',
    tab2d: 'Sơ đồ 2D',
    tabWhatif: 'Thử chỉnh số xe',
    tabCountermeasures: 'Đối sách dừng line',
    tabAnalytics: 'Bảng số liệu',
    tabIssues: 'Điểm vấn đề',
    tabGuide: 'Hướng dẫn dùng',
    qnavAria: 'Tra nhanh thông số 17/12',
    qnavDelivery: '⏱ Phút cấp hàng',
    qnavDeliveryTitle: 'Xem thời gian cấp phát CTU / AMM / AGV theo phút, từng line và từng công đoạn',
    qnavRootcause: '🔍 Mã/K tắc & trần',
    qnavRootcauseTitle: 'Xem mã linh kiện & ca thao tác gây tắc, sức chứa trạm K (TB 9 · Tối đa 11 th ngoài Cellcon & tối đa 3 Cellcon · lối thoát 600 mm) và giải pháp thay thế',
    qnavCm: '🛠 Đối sách dừng line',
    qnavCmTitle: 'Mở riêng chức năng mô phỏng Đối sách 1 (buffer đầu ngày) & Đối sách 2 (tăng buffer riêng mã lỗi)',
    optGroupMain: 'Phương án đủ 4 line (488 mã linh kiện)',
    optGroupBench: 'Kiểm chứng khớp mẫu FlexSim cũ (chỉ 23 mã FUSER)',
    fbTitle: 'Trình duyệt này chưa bật đồ họa 3D.',
    fbDesc: 'Bấm nút bên dưới để chuyển sang <b>Sơ đồ 2D</b>. Mọi xe, màu tải 80 giá STD và lịch trình vẫn hiển thị đầy đủ.',
    btnSwitch2d: 'Mở Sơ đồ 2D',
    cams: { overview: 'Toàn xưởng', warehouse: 'Kho & băng tải', upper: 'FUSER và CONV', lower: 'DLP và IMAGE', hanc: 'Kệ Cellcon', station: 'Cận cảnh trạm K' },
    btnStdInv: 'Tồn kho trực tiếp',
    btnStdHeat: 'Tải thùng/ngày',
    btnToggleAlerts: 'Nhãn gọi xe',
    btnToggleAlertsTitle: 'Bật hoặc tắt các hộp báo gọi xe trên mô hình 3D',
    btnMeasure: 'Đo kích thước',
    btnMeasureTitle: 'Kéo đo chiều dài (m) và diện tích (m²) tỷ lệ thật 1:1 trên cả 3D và 2D',
    btnMeasLen: 'Đo dài (m)',
    btnMeasArea: 'Đo diện tích (m²)',
    btnMeasUndo: '↩ Xóa cuối',
    btnMeasUndoTitle: 'Xóa đoạn đo gần nhất (Ctrl+Z)',
    btnMeasClear: 'Xóa hết',
    measPresetPlaceholder: 'Xem nhanh kích thước khu vực...',
    measHintLen: 'Kéo nối tiếp từng đoạn để tự cộng tổng (bắt dính đầu mút ≤1m) · Esc thoát',
    measHintArea: 'Giữ chuột trái kéo khung chữ nhật để đo diện tích (m²) · Esc thoát',
    measLiveLen: (d, dx, dz, cum) => cum ? `Đang đo: ${d} m (ΔX ${dx} · ΔZ ${dz}) → Tổng: ${cum} m` : `Đang đo dài: ${d} m (ΔX ${dx} · ΔZ ${dz})`,
    measLiveArea: (w, h, a) => `Đang đo diện tích: ${w} × ${h} m = ${a} m²`,
    measTotalLen: (n, mStr, sStr, minStr) => `Tổng ${n} đoạn: ${mStr} m (~${sStr} s · ${minStr} ph @ 25 m/ph)`,
    measTotalArea: (n, aStr) => `Tổng DT (${n}): ${aStr} m²`,
    measFloorTotal: (n, mStr, sStr) => `Tổng ${n} đoạn: ${mStr} m (~${sStr} s)`,
    measPresets: [
      { id: 'ams_b2', kind: 'area', name: 'Kho AMS Block 2', x1: -92.5, z1: 0.95, x2: -65.0, z2: 21.45 },
      { id: 'ams_b3', kind: 'area', name: 'Kho AMS Block 3', x1: -92.5, z1: -21.45, x2: -65.0, z2: -0.95 },
      { id: 'ams_conv', kind: 'area', name: 'Cụm băng tải kho AMS', x1: -65.4, z1: -21.3, x2: -60.3, z2: 21.3 },
      { id: 'line_fuser', kind: 'area', name: '1 line lắp ráp (FUSER)', x1: 38.0, z1: -15.1, x2: 57.5, z2: -9.9 },
      { id: 'all_4lines', kind: 'area', name: 'Cả 4 line lắp ráp (2×2)', x1: 38.0, z1: -15.1, x2: 78.5, z2: -2.9 },
      { id: 'cellcon_amm', kind: 'area', name: 'Khu 4 giá Cellcon & AMM', x1: -61.8, z1: 12.2, x2: -50.8, z2: 21.2 },
      { id: 'ctu_area', kind: 'area', name: 'Khu chờ & sạc CTU', x1: -59.6, z1: 5.2, x2: -42.0, z2: 15.6 },
      { id: 'agv_area', kind: 'area', name: 'Bãi soạn & sạc AGV', x1: -31.5, z1: -10.5, x2: -15.5, z2: -2.5 },
      { id: 'pt1_shutter', kind: 'len', name: 'Cửa xuất CTU → Cửa cuốn', x1: -59.9, z1: -0.8, x2: 0.0, z2: -0.8 },
      { id: 'shutter_img', kind: 'len', name: 'Cửa cuốn → cuối IMAGE', x1: 0.0, z1: -5.5, x2: 78.5, z2: -5.5 },
    ],
    btnFullscreen: 'Toàn màn hình',
    btnExitFullscreen: 'Thoát toàn màn hình',
    btnCleanView: 'Ẩn giao diện',
    btnCleanViewTitle: 'Tắt toàn bộ nút, bảng thông số, thẻ, nhãn chữ và dây gọi xe để chỉ xem vật thể di chuyển (phím H)',
    btnCleanRestore: 'Hiện giao diện',
    btnCleanRestoreTitle: 'Bật lại toàn bộ giao diện, bảng thông số, nhãn chữ và trạng thái gọi xe (phím H hoặc Esc)',
    cleanBarLabel: 'Chuyển góc máy và hiện giao diện',
    cleanCamGroupLabel: 'Chuyển nhanh 3 góc máy trình chiếu',
    btnCleanCamKho: 'Góc kho AMS',
    btnCleanCamKhoTitle: 'Di chuyển mượt sang góc Kho AMS & băng tải (phím 1)',
    btnCleanCamLine: 'Góc line',
    btnCleanCamLineTitle: 'Di chuyển mượt sang góc Line lắp ráp (phím 2)',
    btnCleanCamTour: 'Tour video',
    btnCleanCamTourStop: 'Dừng Tour',
    btnCleanCamTourTitle: 'Chạy tự động Tour video 8 phân cảnh bám hành trình thùng hàng (phím 4)',
    btnCleanCamFollow: 'Theo xe',
    btnCleanCamFollowTitle: 'Soi camera góc nhìn thứ 1 / thứ 3 của xe ACR, CTU, AGV, AMM (phím 5 · V · [ ])',
    btnHudTour: '▶ Tour video',
    btnHudTourStop: '⏹ Dừng Tour',
    btnHudFollow: '🎥 Theo xe (1/3)',
    vcam3rd: 'Thứ 3',
    vcam1st: 'Thứ 1',
    vcam3rdTitle: 'Góc nhìn thứ 3 bám sau xe — kéo chuột để xoay quanh xe (phím V)',
    vcam1stTitle: 'Góc nhìn thứ 1 từ mũi xe — kéo chuột để liếc trái/phải (phím V)',
    vcamPrevTitle: 'Xe trước cùng loại (phím [)',
    vcamNextTitle: 'Xe kế tiếp cùng loại (phím ])',
    vcamCloseTitle: 'Thoát chế độ theo xe (Esc)',
    vcamDockLabel: 'Điều khiển camera góc nhìn thứ 1 và thứ 3 theo xe',
    btnCleanCamOverview: 'Tổng thể mặt bằng line AMS',
    btnCleanCamOverviewTitle: 'Di chuyển mượt sang góc Tổng thể mặt bằng line AMS (phím 3)',
    shiftLbl: i => ['Ngày 1 (T2)', 'Ngày 2 (T3)', 'Ngày 3 (T4)', 'Ngày 4 (T5)', 'Ngày 5 (T6)'][i] || `Ngày ${i + 1}`,
    shiftShort: i => `Ngày ${i + 1}`,
    clockFmt: (sh, m, maxM, rem, hms, sec) => `${['N1(T2)', 'N2(T3)', 'N3(T4)', 'N4(T5)', 'N5(T6)'][sh] || ('N' + (sh + 1))} · Máy ${m}/${maxM} · Takt 115s (còn ${rem}s) · ${hms} [${sec.toFixed(1)} s]`,
    clockTitle: 'Nhịp sản xuất (Takt) = 115 giây/máy (238 máy/ngày) · Đồng hồ xưởng 07:45–17:15 (nghỉ 10:00–10:10, trưa 11:30–12:30, 15:00–15:10: dây chuyền và xe cùng tạm dừng)',
    hdrWatchlist: 'Sắp chạm ngưỡng / Đang chờ xe',
    hdrStdInsp: 'Tồn kho giá STD đang chọn',
    btnSawShift: 'Ngày này',
    btnSawAll: 'Cả 5 ngày',
    stdEmpty: 'Bấm vào 1 giá STD trên 3D/2D hoặc 1 mã ở danh sách trên để xem tồn kho theo pcs & biểu đồ tồn kho trên giá.',
    stdInitNoteByMode: mode => mode === 'zero'
      ? 'Đầu Ngày 1 = 0: toàn bộ 488 mã bắt đầu trống tại 07:45, hệ thống gọi cấp đợt 1 đồng loạt để đo thời gian chờ khởi động.'
      : mode === 'one_box'
        ? 'Đầu Ngày 1 = sẵn 1 thùng/mã: dây chuyền chạy ngay 07:45, theo dõi các mã tiêu thụ nhanh bị hụt thùng đầu trước khi thùng thứ 2 kịp về.'
        : 'Đầu Ngày 1 = đủ tồn kho ban đầu: đã bố trí sẵn tồn kho trên ngưỡng gọi hàng trước 07:45. Giờ nghỉ: dây chuyền và xe cùng tạm dừng.',
    startupTitle: (mode, rackPolicy, pullMode) => mode === 'zero'
      ? 'Khởi động Ngày 1 (tồn đầu = 0 · 488 mã trống)'
      : mode === 'one_box'
        ? 'Khởi động Ngày 1 (tồn đầu = sẵn 1 thùng/mã)'
        : pullMode === 'box_place_1box'
          ? 'Cảnh báo dừng line — Ép chỉ 1 thùng/mã (chưa có thùng đệm nhóm mã nhanh)'
          : rackPolicy === 'rigid_3_2'
            ? 'Cảnh báo dừng line — Ép cứng cũ (≤3 CTU / ≤2 AGV)'
            : 'Tình trạng tồn kho Ngày 1',
    startupReady: (allM, linesStr) => allM > 0
      ? `Chờ đủ 488 mã (4 line): ${allM.toFixed(1)} ph (${linesStr})`
      : 'Cả 4 line sẵn sàng chạy ngay tại 07:45 (0 ph chờ)',
    startupMissed: (missStr, d1, d25, nSku) => `Hụt Ngày 1: ${missStr} máy · Thiếu N1: ${d1} lượt (${nSku} mã) · N2–N5: ${d25} lượt`,
    wlCount: (nWarn, nCrit) => nCrit > 0 ? `${nCrit} cạn · ${nWarn} chờ` : `${nWarn} đang chờ`,
    wlNoAlert: 'Toàn bộ 488 mã đều an toàn trên ngưỡng gọi hàng.',
    wlMinLeft: m => `${m.toFixed(1)} ph`,
    wlAssigned: (vid, eta) => `${vid} (${eta}s)`,
    wlQueued: 'Chờ điều xe',
    wlSafe: 'An toàn',
    wlCrit: 'Cạn tồn (0)',
    stdLineTitle: (u, s) => `${u} · ${s}`,
    stdSawTitle: (code, scope) => `Biểu đồ tồn kho trên giá: ${code} (${scope})`,
    stdRateFmt: (u, q) => `${u}pcs/máy · ${q}pcs/thùng`,
    invLegend2d: 'Tồn kho STD:',
    invBins: [['An toàn', '#16a34a'], ['Chờ cấp (≤ ngưỡng)', '#f59e0b'], ['Vừa cấp +1', '#10b981'], ['Cạn tồn', '#dc2626']],
    lblThreshold: 'Ngưỡng',
    lblCodeUnit: 'mã',
    lblBoxShort: 'th',
    fleetTitle: f => `Bấm để ẩn hoặc hiện xe ${f}`,
    door3d: 'CỬA CUỐN CHUNG (4.8m)',
    webglErrHud: 'Không mở được 3D, hãy chuyển sang Sơ đồ 2D',
    lblKpiTotal: 'Tổng số xe',
    lblKpiStop: 'Tình trạng line (5 ngày)',
    lblKpiDoor: 'Qua cửa cuốn (2 chiều)',
    lblKpiMoving: 'Xe đang chạy lúc này',
    hdrUtil: 'Tỷ lệ xe hoạt động',
    donutAll: 'Cả ngày',
    donutCum: 'Từ đầu ngày',
    donutTitle: 'Đổi giữa trung bình ngày đang chọn và tính từ 07:45 đến giờ hiện tại',
    donutHint: 'Chạm từng màu trên vòng tròn để xem % · Tích trạng thái bên dưới để hiện cố định',
    hdrLegend: 'Ý nghĩa màu sắc (tích để lọc & hiện %)',
    btnStateAll: 'Hiện tất cả',
    hdrBlocking: 'Chi tiết chờ đường / kẹt (TB 5 ngày)',
    blkTrack: 'Kẹt đường',
    blkBatch: 'Chờ gom AGV',
    blkMinor: 'Lỗi nhỏ',
    blkUnitMin: 'ph',
    blkTopHdr: 'Top điểm kẹt nặng nhất (phút/ngày · % tổng chờ):',
    blkNone: 'Không có dữ liệu chờ đường.',
    legendItems: ['Đang chở hàng', 'Chạy không tải', 'Chờ đường / kẹt', 'Lấy / giao thùng', 'Đang sạc (20 s)', 'Nghỉ tại bãi'],
    legendShort: ['Chở hàng', 'Không tải', 'Chờ đường', 'Giao thùng', 'Sạc', 'Nghỉ'],
    hdrInspector: 'Xe đang chọn',
    inspectorEmpty: 'Bấm vào 1 xe trên Sơ đồ 2D hoặc 1 dòng trên lịch trình bên dưới để xem xe đang làm gì.',
    btnPlay: 'Chạy',
    btnPause: 'Tạm dừng',
    btnPlayTitle: 'Chạy hoặc tạm dừng (phím Space)',
    btnRewTitle: 'Tua lùi 5 giây mô phỏng (phím ← · giữ Shift: -60 s)',
    btnFwdTitle: 'Tua tiến 5 giây mô phỏng (phím → · giữ Shift: +60 s)',
    fsBarAria: 'Điều khiển chạy mô phỏng toàn màn hình',
    fsKbdHint: 'Space Chạy/Dừng · ←/→ ±5s · Shift ±60s',
    toastPlay: '▶ Đang chạy',
    toastPause: '⏸ Đã tạm dừng',
    btnReset: 'Về đầu ngày',
    btnJumpStop: 'Đến lúc dừng line',
    btnJumpTitle: 'Chỉ bật ở phương án có xảy ra dừng line',
    hdrGantt: 'Lịch trình từng xe trong ngày đang chọn (giờ nghỉ 10:00, 11:30, 15:00 dừng đồng bộ · bấm/kéo để tua)',
    tip3d: '3D: kéo trái xoay, phải dịch, cuộn phóng to; bấm vào giá STD để xem tồn kho.',
    tip2d: '2D: bấm vào xe hoặc giá STD để xem chi tiết tồn kho bên phải.',
    heat2d: 'Tải STD (th/ngày):',
    hdrSens: '2. Thử thay đổi từng điều kiện để xem số xe đổi ra sao',
    leadSens: 'Chọn từng thẻ bên dưới. Mỗi dòng là kết quả máy chạy thử 5 lượt độc lập (mỗi lượt 5 ngày liên tiếp = 136.850 giây) cho cả 4 line đi chung 1 cửa cuốn.',
    stabs: {
      'stab-grids': 'Tăng giảm từng loại xe',
      'stab-q1': 'Nhập kho ACR',
      'stab-q2': 'Băng tải 97 s hay 194 s',
      'stab-q3': 'Cách gom AGV và bãi đỗ',
      'stab-q4': 'Tỷ lệ lỗi và sạc CTU',
      'stab-amm': 'Thao tác tay gắp AMM',
      'stab-init': 'Tồn đầu Ngày 1',
      'stab-meeting17': 'Đối chiếu 1 line FUSER & Sản lượng (17/12)',
    },
    meeting17: {
      sec1Title: 'A. Đối chiếu chạy riêng 1 line FUSER và đồng bộ 4 line (dừng dây chuyền thật khi thiếu hàng)',
      sec1Lead: 'Giữ nguyên tuyệt đối công thức gọi hàng đường thông + 2×Takt (+3,8 phút) theo yêu cầu thiết kế. Khi bất kỳ mã nào trên 1 dây chuyền cạn tồn, toàn bộ dây chuyền đó dừng lại chờ hàng về (các dây chuyền khác và xe vẫn chạy bình thường). Chế độ 1 line FUSER tự động dịch tuyến quay đầu về sát cuối FUSER (X = 59,2 m, rút ngắn 45,6 m lượt về).',
      sec1Cols: ['Kịch bản đối chiếu', 'Đội xe (ACR/CTU/AGV/AMM)', 'Kẹt đường (CTU / AGV)', 'Dừng TB / ngày (ph · lần)', 'FUSER (/238)', 'CONVEYING (/238)', 'DLP (/238)', 'IMAGE (/238)', 'Tổng 5 ngày (/line)'],
      sec1LogSummary: 'Nhật ký từng đợt dừng dây chuyền cụ thể (PA B · 5 ngày · bấm vào dòng để nhảy tới đúng giây & trạm trên 3D)',
      sec1LogCols: ['Ngày · Giờ xưởng', 'Line', 'Ca thao tác', 'Mã linh kiện', 'Loại xe', 'Thời lượng dừng (ph)', 'Xem 3D'],
      sec2Title: 'B. Thời gian cấp hàng CTU / AMM / AGV tính bằng PHÚT (Tổng thể · Theo từng line · Phân rã từng công đoạn)',
      sec2Lead: 'Tách rõ 2 đại lượng: Thời gian chờ cấp (từ lúc phát lệnh gọi đến khi xe giao xong thùng vào giá) và Chu kỳ 1 vòng xe (từ lúc xe rời bãi đến lúc quay về bãi hoàn tất 1 chuyến). Số liệu ở cột 95% thể hiện 95% số chuyến giao hoàn tất trong ngưỡng thời gian này.',
      sec2Cols: ['Loại xe', 'Lý thuyết chờ cấp (TB / +2×Takt)', '1 line FUSER chờ cấp (TB / 95% / Max)', '4 line PA B chờ cấp (TB / 95% / Max)', 'Lý thuyết vòng xe (TB)', '1 line FUSER vòng xe (TB / 95%)', '4 line PA B vòng xe (TB / 95%)'],
      sec2LineCap: 'B2. Thời gian chờ cấp theo TỪNG LINE (4 line PA B · 59 xe · phút — giải thích vì sao line xa dễ chạm ngưỡng +2×Takt)',
      sec2LineCols: ['Dây chuyền (thứ tự gần → xa)', 'CTU chờ cấp (TB / 95% / Max ph)', 'AGV chờ cấp (TB / 95% / Max ph)', 'AMM chờ cấp (TB / 95% / Max ph)'],
      sec2StageCap: 'B3. Phân rã từng công đoạn trong 1 vòng xe (4 line PA B · phút / chuyến)',
      sec2StageCols: ['Loại xe', 'Chở đầy (ph)', 'Chạy rỗng (ph)', 'Kẹt đường (ph)', 'Chờ gom (ph)', 'Lỗi nhỏ (ph)', 'Giao/nhận (ph)', 'Sạc 20s (ph)', 'Tổng 1 vòng (ph)', 'Thùng/ch · Chuyến/ngày'],
      sec2VehCap: 'B4. Quản lý thời gian chạy từng xe cụ thể (ACR / CTU / AGV / AMM theo STT)',
      sec2VehLead: 'Theo dõi chi tiết số chuyến/ngày, cỡ mẻ trung bình, thời gian 1 vòng (TB / 95% / Max) và phân rã thời gian từng công đoạn cho từng xe cụ thể. Bấm “Theo xe 3D” để mở 3D và bám theo đúng xe đó.',
      sec2VehCols: ['Xe (STT)', 'Đội', 'Chuyến/ngày', 'Thùng/ch', 'Vòng xe TB / 95% / Max (ph)', 'Chở đầy / Rỗng / Kẹt / Giao / Sạc (ph)', 'Hoạt động (%)', 'Theo xe 3D'],
      sec3Title: 'C. Phân tích nguyên nhân gốc gây dừng line, sức chứa trạm K (TB 9 · Tối đa 11 th) và giải pháp khi không đổi được mặt bằng',
      sec3Lead: 'Hai bảng dưới chỉ rõ 100% mã linh kiện & ca thao tác gây dừng theo từng phương án (đối chiếu tiêu chuẩn sheet Tổng hợp: TB 2 Cellcon & 9 ngoài Cellcon · Tối đa 3 Cellcon trên bàn & 11 thùng ngoài Cellcon/K tại giá hông trái/phải với lối thoát 600 mm; trạm có Oricon luôn trống vị trí 1, 2, 3 để trả vỏ cho CTU, trạm chỉ ngoài Oricon được để ở bên cao T1 & tầng dưới STD khoang trong) và các cặp công đoạn K bị AGV dừng 100 s/thùng chắn đường lâu nhất. Chọn Phương án / lọc từng dây chuyền và bấm Soi 3D để nhảy tới đúng trạm.',
      sec3SkuCap: 'C1. Danh sách mã linh kiện & ca thao tác gây dừng dây chuyền',
      sec3SkuCols: ['Mã linh kiện', 'Line · Ca thao tác', 'Loại xe', 'Dừng/ngày (ph)', 'Dừng 5 ngày (ph)', 'Hiện tại (cột L)', 'Tổng tại K / 11', 'Tối đa mã này (trần 11 th)', 'Khả năng tăng buffer', 'Xem'],
      sec3BlkCap: 'C2. Top cặp công đoạn K gây kẹt hành lang 1 làn nặng nhất (phút chờ/ngày)',
      sec3BlkCols: ['Line', 'Cặp công đoạn K', 'Tổng xe chờ/ngày (ph)', 'Tải AGV (th/ngày)', 'Tải CTU (th/ngày)', 'Mã AGV nóng nhất tại cặp K', 'Xem'],
      sec3AltTitle: 'Nếu vị trí K đã chạm trần tối đa 11 thùng ngoài Cellcon (hoặc 3 Cellcon/bàn) hay không đổi được mặt bằng thì làm gì?',
      sec3AltItems: [
        '1. Đối sách 1 (Buffer đầu ngày): Cấp sẵn thùng AGV đầu ngày trước 07:45 cho các cặp K gây tắc nặng (CONVEYING K2/K19, K3/K18; DLP K6/K15, K3/K18, K4/K17; FUSER K10/K11) để giảm số lần AGV dừng 100 s/thùng chắn hành lang 1 làn.',
        '2. Đối sách 2 (Tăng buffer kẹt & lỗi riêng mã lỗi): Giữ nguyên mặc định ×2 Takt cho các mã không lỗi, chỉ nâng hệ số lên ×4–×6 Takt cho riêng nhóm mã gây lỗi — phần lớn mã 1 thùng chỉ gọi xe sớm hơn bên trong cùng 1 thùng mà hầu như không tốn thêm ô giá.',
        '3. Thêm hốc tránh AGV (Tầng 2a): Mở điểm tránh dọc hành lang giữa DLP & CONVEYING để CTU không phải xếp hàng sau AGV dừng 100 s/thùng (không tăng thêm bất kỳ thùng nào trên giá).',
        '4. Rút ngắn thao tác / tăng đóng gói: Rút thời gian cấp + thu vỏ AGV từ 100 s xuống 50–60 s, tăng số pcs/thùng ở mã cực nóng, hoặc tận dụng khung nghỉ trưa 11:30–12:30 để nạp đầy giá và xả hàng chờ.',
      ],
      sec3AltBtn: 'Mở chức năng Đối sách dừng line (ĐS1 & ĐS2)',
      sec4DistTitle: 'D. Quan hệ Quãng đường → Ngưỡng gọi hàng (+2×Takt) theo từng line & Công cụ tính thử nhanh',
      sec4DistLead: 'Định lượng trực tiếp ảnh hưởng của khoảng cách từ kho AMS / bãi AGV đến từng line (FUSER → DLP → CONVEYING → IMAGE) lên thời gian cấp đường thông (CTU 30 m/phút, AGV/AMM 25 m/phút), ngưỡng gọi hàng và số thùng phải đặt trên line.',
      sec4DistCols: ['Dây chuyền', 'Loại xe', 'Số mã', 'Quãng đường đi (TB / Max m)', 'Đường thông (ph)', 'Ngưỡng +2×Takt (ph)', 'Tổng thùng trên line', 'Mã > 1 thùng'],
      sec4Title: 'E. Tổng hợp so sánh Cây cải thiện 3 tầng & Đối sách 1 / Đối sách 2 (trung bình 5 lượt × 5 ngày)',
      sec4Lead: 'Không thay đổi công thức chuẩn +2×Takt trên toàn cục; so sánh đồng bộ Tầng 0 (chuẩn hiện tại), Tầng 1 (thêm cục bộ +1 thùng trong trần tối đa 11 th/K ngoài Cellcon), Tầng 2a (hốc tránh AGV), Tầng 2b (kết hợp), cùng Đối sách 1 (buffer đầu ngày) và Đối sách 2 (tăng ×4 / ×6 Takt riêng mã gây lỗi).',
      sec4Cols: ['Phương án cải thiện / Đối sách', 'Kẹt CTU (%)', 'Chờ cấp CTU (TB / 95% ph)', 'FUSER (/238 · ph dừng)', 'CONVEYING (/238 · ph dừng)', 'DLP (/238 · ph dừng)', 'IMAGE (/238 · ph dừng)'],
      sec4Note: 'Sức chứa trạm K theo sheet Tổng hợp: TB 2 Cellcon & 9 ngoài Cellcon · Tối đa 3 Cellcon (trên bàn) & 11 thùng ngoài Cellcon/K (giá hông trái/phải, chừa lối thoát 600 mm; trạm có Oricon luôn trống vị trí 1, 2, 3 để trả vỏ cho CTU, trạm chỉ ngoài Oricon được để ở bên cao T1 & tầng dưới STD khoang trong). Khi trạm K chạm trần 11 thùng/K, ưu tiên áp dụng Đối sách 1 (buffer đầu ngày), Đối sách 2 (nới hệ số riêng mã lỗi), hốc tránh AGV tại DLP & CONVEYING hoặc tăng số pcs/thùng.',
    },
    unitVeh: n => `${n} xe`,
    noStopPill: 'Không dừng line',
    noStopSub: 'Không thiếu hàng trong cả 5 ngày (T2–T6)',
    stopAtPill: s => `Dừng lúc ${s} s`,
    doorRate: n => `${n}/giờ`,
    doorPeakSub: p => `Giờ đông nhất: ${p} lượt`,
    hudDoor: (n, p) => `Cửa cuốn: ${n}/giờ (đông nhất ${p}, cả 2 chiều)`,
    blockedNow: b => `Đang chờ đường: ${b} xe`,
    hudActivity: (a, t, b) => `${a}/${t} xe đang chạy | ${b} chờ đường`,
    noneText: 'Không có',
    donutMeta: (blk, ld) => `Chờ ${blk}% | Giao ${ld}%`,
    donutTipActive: u => `Hoạt động: ${u}%`,
    donutTipPin: 'Bấm màu để ghim % bên dưới',
    donutTipUnpin: 'Đang ghim · bấm để bỏ',
    donutTipMin: m => `${m >= 10 ? m.toFixed(0) : m.toFixed(1)} ph`,
    donutTipScopeAll: 'cả ngày',
    donutTipScopeCum: 'từ 07:45',
    donutTipAllTitle: 'Tổng hoạt động',
    ganttMeta: (n, h) => `${n} xe | 1 ngày = ${h} s (7,6h chạy · nghỉ dừng đồng bộ)`,
    tipSeg: (id, st, t0, t1, dur, full, empty, note) =>
      `<strong>${id}</strong>: ${st}<br>Từ ${t0} s đến ${t1} s (${dur} s)<br>Thùng đầy: ${full} | Vỏ rỗng: ${empty}<br>${note}`,
    tipIdle: (id, t) => `<strong>${id}</strong>: Nghỉ tại bãi (${t} s)`,
    inspHtml: (id, fleet, col, st, x, z, full, empty, note, util, blk, chg) =>
      `<strong>${id}</strong> (${fleet}): <span class="swatch" style="display:inline-block;background:${col}"></span> <b>${st}</b><br>Vị trí: (${x} m, ${z} m) | Đầy: ${full} | Rỗng: ${empty}<br>Việc hiện tại: ${note}<br>Cả ngày chạy: <b>${util}%</b> (chờ đường ${blk}%, sạc ${chg}%)`,
    barTitle: o => `Chở hàng ${o.LoadedTravel}% | Không tải ${o.EmptyTravel}% | Chờ đường ${o.Blocked}% | Giao nhận ${o.LoadUnload}% | Sạc ${o.Charging}%`,
    tblNoStop: 'Không dừng',
    tblStop: (m, k, n) => `${m} lần (${k}/${n} lượt)`,
    tblDoor: (a, p) => `${a}/h (đông ${p})`,
    tblCols: f => ['Phương án', 'ACR/CTU/AGV/AMM', 'ACR %', 'CTU %', 'AGV %', 'AMM %', `${f} (chờ)`, 'AGV (th/ch)', 'AMM (hộp/ch)', 'Chờ CTU (95%)', 'Cửa cuốn (2 chiều)', 'Dừng line (5 ngày)'],
    p95Title: '95% số lần gọi thùng Oricon được CTU giao xong trong khoảng thời gian này (chỉ 5% chuyến kẹt nặng hoặc lỗi mới lâu hơn)',
    pkgTitle: '1. So sánh các phương án xe cho cả 4 line (488 mã, 1.095,07 thùng/ngày)',
    pkgLead: 'Áp đúng điều kiện khách hàng trong Dữ liệu mô phỏng 4 line 1 (2).xlsx trên đường 1 làn không vượt (giữ khoảng cách an toàn 2 m, không xuyên nhau): tốc độ CTU 30 m/phút, AGV/AMM 25 m/phút, sạc 20 s, ACR và CTU chạy 1 đổi 1 (1 thùng đầy đổi 1 vỏ rỗng, từ gốc C, trả vỏ điểm 32 mất 13 s), AGV xuất phát từ gốc A sát cửa cuốn (quãng đường đi/về 235–263 m, gom tức thời theo thời điểm 1/2/3 thùng cùng 1 nhánh trong 100/200/300 s không chờ 300 s, cấp và thu vỏ 100 s/thùng khóa làn giữa, qua điểm 32 không dừng), AMM chỉ gom cùng 1 nhánh trọn gói 127 s/hộp Cellcon. Dòng tô xanh là phương án đề xuất.',
    pkgCap: 'Kết quả trung bình qua 5 lượt chạy thử (mỗi lượt 5 ngày liên tiếp, 0 va chạm)',
    pkgNote: 'Ghi chú: Cột <b>Chờ CTU (95%)</b> là mức thời gian mà 95% số lần gọi thùng Oricon nhận được hàng (chỉ 5% chuyến kẹt đường hoặc lỗi mới lâu hơn). Riêng chi phí AGV mới tham khảo (8.857 USD/xe = 5.218 thân + 3.639 khung tự động): 15 xe là <b>132.855 USD</b>, 16 xe là <b>141.712 USD</b>, 17 xe là <b>150.569 USD</b> (chưa gồm ACR, CTU, AMM).',
    caps: {
      acr: 'Thử tăng số ACR (chỉ xuất hàng + cấp Hancon, chưa tính nhập kho)',
      ctu: 'Thử tăng số CTU (1 thùng đầy đổi 1 vỏ rỗng, tốc độ CTU 30 m/phút, sạc 20 s, không lỗi 100%)',
      agv: 'Thử tăng số AGV (quãng đường đi/về từ gốc A, 25 m/phút, gom tức thời cùng 1 nhánh ≤3 thùng khác công đoạn trong 100/200/300 s không chờ 300 s, cấp và thu vỏ 100 s/thùng, sạc 20 s)',
      amm: 'Thử tăng số AMM (khay trên tối đa 5 hộp Cellcon chỉ gom cùng 1 nhánh, 25 m/phút, trọn gói 127 s/hộp, sạc 20 s)',
      q1: 'Ảnh hưởng của lượng thùng nhập kho dùng chung ACR (và khi chia 2 khu Block 2, Block 3)',
      q2: 'So sánh thời gian băng tải xuất kho (97 s hay 194 s), sức chứa băng tải (20 hay 8 thùng, chặn ngược ACR) và tải cấp Hancon',
      q2Note: 'Sức chứa vật lý băng tải xuất kho AMS: <b>20 thùng Oricon</b> (4 vị trí chờ tại cửa xuất CTU + 16 vị trí tích lũy trên băng tải chính phía Đông, bước 0,75 m). Ở trạng thái vận hành ổn định (Phương án B), lượng thùng đỉnh khoảng 14/20 thùng nên không chặn ngược ACR; nếu thu hẹp vùng đệm còn 8 thùng (hoặc dồn tải khởi động đầu Ngày 1 = 0), băng tải sẽ đầy và chặn trực tiếp ACR tại cổng xả Block 2/3 (mục <b>Đầy băng tải ra</b>).',
      q3: 'Ảnh hưởng của từng quy tắc AGV (khác công đoạn, tách điểm thu vỏ gầm bàn, cấp+thu 74 / 100 / 120 s, gốc A so với bãi xa)',
      q4: 'Ảnh hưởng của tỷ lệ CTU chạy không lỗi (100% xuống 85% và chạy thử 27,3%), thời gian sạc (10 / 20 / 30 s) và tốc độ đo thực tế',
      q4Note: 'Lưu ý dòng chạy thử 27,3%: mô phỏng theo đúng tỷ lệ 8/11 chuyến gặp sự cố (mỗi lỗi xử lý trong 6 phút). Nếu ngoài xưởng sự cố nặng mất 15 đến 30 phút thì 25 CTU vẫn thiếu nặng.',
      ammDet: 'So sánh điều kiện khách hàng 127 s/cellcon với mức thử nghiệm cũ (60 s mỗi bước), chở tối đa 6 hay 5 hộp',
      q5Init: 'So sánh 3 kịch bản tồn đầu Ngày 1 (T2) trên Phương án B 59 xe (14 ACR, 27 CTU, 16 AGV, 2 AMM)',
      q5StartupCap: 'Chi tiết thời gian chờ khởi động Ngày 1, máy hụt Ngày 1 và phục hồi Ngày 2–5 (trung bình 5 lượt)',
      q5StartupCols: ['Kịch bản tồn đầu Ngày 1', 'Đủ cả 4 line', 'Chờ từng line (FUSER / CONV / DLP / IMAGE)', 'Máy hụt Ngày 1 (4 line)', 'Thiếu Ngày 1', 'Thiếu Ngày 2–5', 'Số mã bị thiếu'],
      q5Note: 'Quy tắc bố trí tồn kho ban đầu (gọi bù theo tiêu thụ / PULL): cần đặt sẵn đủ tồn kho trên ngưỡng gọi hàng tại dây chuyền trước giờ chạy 07:45. Giờ nghỉ 10:00–10:10, trưa 11:30–12:30, 15:00–15:10: dây chuyền và xe cùng tạm dừng. Khi tồn đầu = 0, dù phát lệnh gọi đợt 1 đồng loạt cho cả 488 mã, đội xe vẫn mất nhiều giờ mới cấp đủ thùng đầu tiên; khi sẵn 1 thùng/mã, dây chuyền chạy ngay 07:45 nhưng các mã tiêu thụ nhanh vẫn cạn trước khi thùng thứ 2 kịp về; chỉ khi bố trí đủ tồn kho ban đầu trước 07:45 mới đạt 0 lần dừng cả tuần.',
    },
    calTitle: '3. Đối chiếu với bản chạy thử FlexSim cũ (23 mã riêng line FUSER, 5 ngày)',
    calLead: 'Tách riêng phần xe thực sự chạy việc và phần bị chờ xếp hàng nối đuôi ở bãi đỗ (do không có nhánh rẽ tránh nhau như trong ảnh chụp FlexSim).',
    calCap: 'So sánh mô phỏng này với ảnh chụp FlexSim trước đây',
    calCols: ['Bài thử', 'Số xe', 'Dừng line đầu tiên', 'Số chuyến (5 ngày)', 'Xe chạy thực tế', 'Nếu cộng chờ xếp hàng ở bãi', 'Kết quả FlexSim cũ'],
    calStop: (s, part) => `Dừng lúc ${s} s (${part})`,
    calNoStop: 'Không dừng line',
    calTrips: (t, ps) => `${t} (${ps}/ngày)`,
    calNa: 'Không áp dụng (chỉ có 1 xe)',
    calEquiv: (ctu, blk, acr) => `CTU ${ctu}% (riêng chờ xếp hàng ${blk}%), ACR ${acr}%`,
    calRefStop: (s, ctu, acr) => `Dừng lúc ${s} s (CTU ${ctu}%, ACR ${acr}%)`,
    calRefOk: (tr, cr, ar) => `Không dừng, ${tr} chuyến (CTU ${cr.join(' đến ')}%, ACR ${ar.join(' đến ')}%)`,
    diffTitle: '4. Kiểm tra file Excel nguồn duy nhất (Dữ liệu mô phỏng 4 line 1 (2).xlsx)',
    diffToggle: 'Bấm để mở chi tiết',
    diffFixed: 'Toàn bộ dự án dùng duy nhất file Dữ liệu mô phỏng 4 line 1 (2).xlsx: 0 lỗi #, 0 link ngoài, 0 mã trùng cờ, 0 lỗi STD19; đủ 488/488 quãng đường đi/về riêng cho CTU, AMM, AGV và đầy đủ điều kiện vận hành (CTU 30 m/phút, AGV/AMM 25 m/phút, sạc 20 s, AGV gom tức thời cùng 1 nhánh 100/200/300 s + cấp thu vỏ 100 s/thùng, AMM chỉ gom cùng 1 nhánh 127 s/hộp Cellcon, sức chứa trạm K theo sheet Tổng hợp: TB 2/9 · Tối đa 3 Cellcon & 11 ngoài Cellcon).',
    diffFile: 'File nguồn',
    diffHash: 'Mã kiểm tra tệp',
    diffClean: 'Trạng thái kiểm tra',
  },
  ja: {
    docTitle: 'AMS 4ライン 部品供給シミュレーション（3D・2D・集計表）',
    brandTitle: 'AMS 4ライン シミュレーション',
    brandSub: 'オフライン再生：4車種・STD棚 80箇所',
    lblScenario: '案の選択：',
    lineModeAria: '対象ライン範囲',
    btnMode4Line: '4ライン全体',
    btnModeFuser: 'FUSER 1ライン検証',
    btnMode4LineTitle: 'AMS 4ライン全体（488品番）を同時検証',
    btnModeFuserTitle: 'FUSER単独1ライン検証 — 他3ラインを非表示にし、帰還レーンをFUSER東端（X=59.2m）へ自動移動',
    btnToggleKanban: '生産管理板',
    btnToggleKanbanTitle: 'ライン別のリアルタイム生産管理板（Plan/Target/Actual/Stoptime）の表示切替',
    hdrKanban: 'ライン別 生産管理板（リアルタイム実績）',
    kanbanRun: '稼働',
    kanbanStop: '停止',
    kanbanStopMode: '欠品時ライン停止連動・タクト115s',
    kanbanNoWaitMode: '欠品回数カウント・タクト115s',
    tab3d: '3D表示',
    tab2d: '2D平面図',
    tabWhatif: '台数調整',
    tabCountermeasures: 'ライン停止対策',
    tabAnalytics: '集計表',
    tabIssues: '検討課題',
    tabGuide: '使い方',
    qnavAria: '12/17 項目クイック移動',
    qnavDelivery: '⏱ 供給時間(分)',
    qnavDeliveryTitle: 'CTU・AMM・AGVの供給時間（分）・ライン別・工程内訳を表示',
    qnavRootcause: '🔍 渋滞品番・上限',
    qnavRootcauseTitle: '停止原因品番・工程、工程容量基準（平均2/9・最大3 Cellcon & 11箱/K・避難通路600mm）および代替対策を表示',
    qnavCm: '🛠 ライン停止対策',
    qnavCmTitle: '対策1（朝一バッファ）と対策2（異常品番のみ倍率拡大）の専用シミュレーターを開く',
    optGroupMain: '4ライン全体案（488品番）',
    optGroupBench: '旧FlexSim試算との照合（FUSER単独 23品番）',
    fbTitle: 'このブラウザでは3D表示（WebGL）を起動できません。',
    fbDesc: '下のボタンから <b>2D平面図</b> に切り替えてください。全車両・STD棚負荷・タイムチャートをそのまま確認できます。',
    btnSwitch2d: '2D平面図を開く',
    cams: { overview: '工場全体', warehouse: '倉庫・コンベア', upper: 'FUSER・CONV', lower: 'DLP・IMAGE', hanc: 'HAN_C棚', station: '工程クローズアップ' },
    btnStdInv: 'リアルタイム在庫',
    btnStdHeat: '供給負荷(箱/直)',
    btnToggleAlerts: '配車ラベル',
    btnToggleAlertsTitle: '3D画面の配車アラート表示を切替',
    btnMeasure: '寸法計測',
    btnMeasureTitle: '3D・2D上で実寸1:1の長さ(m)と面積(m²)をドラッグ計測',
    btnMeasLen: '長さ (m)',
    btnMeasArea: '面積 (m²)',
    btnMeasUndo: '↩ 1つ戻す',
    btnMeasUndoTitle: '直前の計測区間を取り消す (Ctrl+Z)',
    btnMeasClear: '全消去',
    measPresetPlaceholder: '主要エリア寸法を即表示...',
    measHintLen: '左ドラッグで連続計測・自動合算 (端点1m内スナップ) · Escで終了',
    measHintArea: '左ドラッグで矩形面積計測 (m²) · Escで終了',
    measLiveLen: (d, dx, dz, cum) => cum ? `計測中: ${d} m (ΔX ${dx} · ΔZ ${dz}) → 合計: ${cum} m` : `計測中: ${d} m (ΔX ${dx} · ΔZ ${dz})`,
    measLiveArea: (w, h, a) => `面積計測中: ${w} × ${h} m = ${a} m²`,
    measTotalLen: (n, mStr, sStr, minStr) => `合計 ${n}区間: ${mStr} m (約${sStr}秒 · ${minStr}分 @ 25m/分)`,
    measTotalArea: (n, aStr) => `合計面積 (${n}): ${aStr} m²`,
    measFloorTotal: (n, mStr, sStr) => `合計 ${n}区間: ${mStr} m (約${sStr}秒)`,
    measPresets: [
      { id: 'ams_b2', kind: 'area', name: 'AMS倉庫 Block 2', x1: -92.5, z1: 0.95, x2: -65.0, z2: 21.45 },
      { id: 'ams_b3', kind: 'area', name: 'AMS倉庫 Block 3', x1: -92.5, z1: -21.45, x2: -65.0, z2: -0.95 },
      { id: 'ams_conv', kind: 'area', name: 'AMSコンベア帯', x1: -65.4, z1: -21.3, x2: -60.3, z2: 21.3 },
      { id: 'line_fuser', kind: 'area', name: '1ライン (FUSER)', x1: 38.0, z1: -15.1, x2: 57.5, z2: -9.9 },
      { id: 'all_4lines', kind: 'area', name: '4ライン全体 (2×2)', x1: 38.0, z1: -15.1, x2: 78.5, z2: -2.9 },
      { id: 'cellcon_amm', kind: 'area', name: 'Cellcon棚・AMMエリア', x1: -61.8, z1: 12.2, x2: -50.8, z2: 21.2 },
      { id: 'ctu_area', kind: 'area', name: 'CTU待機・充電エリア', x1: -59.6, z1: 5.2, x2: -42.0, z2: 15.6 },
      { id: 'agv_area', kind: 'area', name: 'AGV仕分け・充電エリア', x1: -31.5, z1: -10.5, x2: -15.5, z2: -2.5 },
      { id: 'pt1_shutter', kind: 'len', name: 'CTU出庫口→シャッター', x1: -59.9, z1: -0.8, x2: 0.0, z2: -0.8 },
      { id: 'shutter_img', kind: 'len', name: 'シャッター→IMAGE末端', x1: 0.0, z1: -5.5, x2: 78.5, z2: -5.5 },
    ],
    btnFullscreen: '全画面',
    btnExitFullscreen: '全画面終了',
    btnCleanView: 'UI非表示',
    btnCleanViewTitle: 'ボタン・ダッシュボード・ラベル・配車ラインを全て隠し、車両の動きだけを表示（Hキー）',
    btnCleanRestore: 'UIを再表示',
    btnCleanRestoreTitle: '操作パネル・ダッシュボード・ラベル・配車表示を元に戻す（Hキー / Esc）',
    cleanBarLabel: '視点切替とUI再表示',
    cleanCamGroupLabel: 'プレゼン用3視点クイック移動',
    btnCleanCamKho: 'AMS倉庫',
    btnCleanCamKhoTitle: 'AMS倉庫・コンベア視点へ滑らかに移動（1キー）',
    btnCleanCamLine: '組立ライン',
    btnCleanCamLineTitle: '組立ライン視点へ滑らかに移動（2キー）',
    btnCleanCamTour: '自動ツアー',
    btnCleanCamTourStop: 'ツアー停止',
    btnCleanCamTourTitle: 'AMS〜4ラインの8シーン自動カメラツアーを再生（4キー）',
    btnCleanCamFollow: '車両追従',
    btnCleanCamFollowTitle: 'ACR・CTU・AGV・AMMの1人称／3人称カメラ切替（5キー · V · [ ]）',
    btnHudTour: '▶ 自動ツアー',
    btnHudTourStop: '⏹ ツアー停止',
    btnHudFollow: '🎥 車両追従 (1/3)',
    vcam3rd: '3人称',
    vcam1st: '1人称',
    vcam3rdTitle: '車両後方からの3人称カメラ（ドラッグで周囲回転・Vキー）',
    vcam1stTitle: '車両先端からの1人称視点（ドラッグで左右見渡し・Vキー）',
    vcamPrevTitle: '同じ車種の前の車両（[ キー）',
    vcamNextTitle: '同じ車種の次の車両（] キー）',
    vcamCloseTitle: '車両追従カメラを終了（Esc）',
    vcamDockLabel: '車両1人称・3人称カメラ操作',
    btnCleanCamOverview: 'AMSライン全体配置',
    btnCleanCamOverviewTitle: 'AMSライン全体配置視点へ滑らかに移動（3キー）',
    shiftLbl: i => ['1日目(月)', '2日目(火)', '3日目(水)', '4日目(木)', '5日目(金)'][i] || `${i + 1}日目`,
    shiftShort: i => `${i + 1}日目`,
    clockFmt: (sh, m, maxM, rem, hms, sec) => `${['1日目(月)', '2日目(火)', '3日目(水)', '4日目(木)', '5日目(金)'][sh] || ((sh + 1) + '日目')} · ${m}/${maxM}台 · タクト115s (残${rem}s) · ${hms} [${sec.toFixed(1)} s]`,
    clockTitle: '生産ペース（タクト）= 115秒/台（238台/日）· 工場稼働時刻 07:45–17:15（休憩 10:00–10:10・昼 11:30–12:30・15:00–15:10 はライン・車両とも同時停止）',
    hdrWatchlist: '欠品注意・搬送待ち品番',
    hdrStdInsp: '選択中 STD棚の在庫詳細',
    btnSawShift: '当日',
    btnSawAll: '全5日',
    stdEmpty: '3D/2DのSTD棚、または上のリストをクリックすると品番別の現在在庫と棚在庫の推移グラフを表示します。',
    stdInitNoteByMode: mode => mode === 'zero'
      ? '1日目初期在庫 = 0：07:45時点で全488品番が空の状態から第1波一斉配車を行い、立上り待ち時間を計測。'
      : mode === 'one_box'
        ? '1日目初期在庫 = 各1箱：07:45に即起動し、2箱目到着前に欠品する高消費品番と2～5日目の回復を検証。'
        : '1日目初期在庫 = 安定在庫：07:45前に発注点以上の初期配置済み前提。休憩中はライン・車両とも停止。',
    startupTitle: (mode, rackPolicy, pullMode) => mode === 'zero'
      ? '1日目立上り（初期在庫 = 0・488品番空）'
      : mode === 'one_box'
        ? '1日目立上り（初期在庫 = 各1箱）'
        : pullMode === 'box_place_1box'
          ? '欠品停止 — 各品番1箱固定（高消費品番のバッファなし）'
          : rackPolicy === 'rigid_3_2'
            ? '欠品停止 — 旧固定上限（CTU 3箱・AGV 2箱）'
            : '1日目在庫状況',
    startupReady: (allM, linesStr) => allM > 0
      ? `4ライン全品番完了：${allM.toFixed(1)}分（${linesStr}）`
      : '4ラインとも07:45即稼働（待ち0分）',
    startupMissed: (missStr, d1, d25, nSku) => `1日目未達：${missStr}台 · 1日目欠品：${d1}回（${nSku}品番）· 2～5日目：${d25}回`,
    wlCount: (nWarn, nCrit) => nCrit > 0 ? `欠品 ${nCrit} · 待ち ${nWarn}` : `搬送待ち ${nWarn}`,
    wlNoAlert: '全488品番が発注点以上の安全在庫です。',
    wlMinLeft: m => `残 ${m.toFixed(1)}分`,
    wlAssigned: (vid, eta) => `${vid} (あと${eta}s)`,
    wlQueued: '配車待ち',
    wlSafe: '安全',
    wlCrit: '欠品 (0)',
    stdLineTitle: (u, s) => `${u} · ${s}`,
    stdSawTitle: (code, scope) => `棚在庫の推移：${code}（${scope}）`,
    stdRateFmt: (u, q) => `${u}個/台 · ${q}個/箱`,
    invLegend2d: 'STD在庫状態:',
    invBins: [['安全', '#16a34a'], ['搬送待ち(発注点以下)', '#f59e0b'], ['供給直後+1', '#10b981'], ['欠品', '#dc2626']],
    lblThreshold: '発注点',
    lblCodeUnit: '品番',
    lblBoxShort: '箱',
    fleetTitle: f => `${f} の表示 / 非表示を切替`,
    door3d: '共用シャッター (4.8m)',
    webglErrHud: '3D起動不可：2D平面図に切り替えてください',
    lblKpiTotal: '総台数',
    lblKpiStop: 'ライン状態（5日間）',
    lblKpiDoor: 'シャッター通過（往復）',
    lblKpiMoving: '現在稼働中の車両',
    hdrUtil: '車種別 稼働率',
    donutAll: '当日平均',
    donutCum: '当日累計',
    donutTitle: '選択日の平均と07:45からの累計表示を切替',
    donutHint: '各色に触れて%を確認・下のチェックで下に固定表示',
    hdrLegend: '状態カラー（チェックで抽出・%表示）',
    btnStateAll: '全て表示',
    hdrBlocking: '待機・渋滞の内訳（5日平均）',
    blkTrack: '通路渋滞',
    blkBatch: '混載待',
    blkMinor: '小停止',
    blkUnitMin: '分',
    blkTopHdr: '主な渋滞箇所（分/直・待機比率）：',
    blkNone: '待機・渋滞データなし',
    legendItems: ['実車走行', '空車走行', '待機・渋滞', '積込・供給', '充電中 (20秒)', '待機（空き）'],
    legendShort: ['実車', '空車', '待機', '荷役', '充電', '空き'],
    hdrInspector: '選択中の車両',
    inspectorEmpty: '2D平面図の車両、または下のタイムチャートの行をクリックすると詳細を表示します。',
    btnPlay: '再生',
    btnPause: '一時停止',
    btnPlayTitle: '再生 / 一時停止（Spaceキー）',
    btnRewTitle: '5秒戻す（←キー・Shift押下で -60秒）',
    btnFwdTitle: '5秒進める（→キー・Shift押下で +60秒）',
    fsBarAria: '全画面 再生コントロール',
    fsKbdHint: 'Space 再生/停止 · ←/→ ±5秒 · Shift ±60秒',
    toastPlay: '▶ 再生中',
    toastPause: '⏸ 一時停止',
    btnReset: '当日開始',
    btnJumpStop: '停止時点へ',
    btnJumpTitle: 'ライン停止が発生する案のみ有効',
    hdrGantt: '車両別 タイムチャート（選択日・休憩中は同時停止・クリック/ドラッグで時刻移動）',
    tip3d: '3D：左ドラッグ回転・右ドラッグ移動・ホイール拡大、STD棚クリックで在庫表示',
    tip2d: '2D：車両またはSTD棚をクリックすると右欄に詳細を表示',
    heat2d: 'STD負荷(箱/直):',
    hdrSens: '2. 条件変更による必要台数の比較（感度分析）',
    leadSens: '下のタブを切り替えて確認できます。各行は4ライン同時・共用シャッター1箇所で、5回独立試行（各5直連続 = 136,850秒）の平均値です。',
    stabs: {
      'stab-grids': '車種別台数',
      'stab-q1': 'ACR入庫量',
      'stab-q2': 'コンベア時間',
      'stab-q3': 'AGV混載・待機所',
      'stab-q4': 'CTU稼働率・充電',
      'stab-amm': 'AMM作業時間',
      'stab-init': '1日目初期在庫',
      'stab-meeting17': 'FUSER 1ライン対照・実績生産数 (12/17)',
    },
    meeting17: {
      sec1Title: 'A. FUSER単独1ライン vs 4ライン同期（欠品時ライン停止連動による実績生産数）',
      sec1Lead: '顧客指定の発注基準「基本供給時間 + 2×タクト（+3.8分）」を厳守した上で、いずれかの品番が欠品したライン全体を部品到着まで完全停止させて実績生産数（/238台/日）と停止時間（分/日）を計測。FUSER単独モードでは帰還レーンをFUSER東端（X=59.2m）へ移動し、復路を45.6m短縮しています。',
      sec1Cols: ['検証ケース', '車両構成 (ACR/CTU/AGV/AMM)', '渋滞率 (CTU / AGV)', '平均停止/日 (分・回)', 'FUSER (/238)', 'CONVEYING (/238)', 'DLP (/238)', 'IMAGE (/238)', '5日間合計 (/ライン)'],
      sec1LogSummary: 'ライン停止イベント時系列ログ（案B・5日間・行クリックで3Dの該当時刻・工程へ移動）',
      sec1LogCols: ['日・時刻', 'ライン', '工程', '品番', '車種', '停止時間 (分)', '3D確認'],
      sec2Title: 'B. CTU・AMM・AGV 部品供給所要時間【分】（全体・ライン別・1周内訳）',
      sec2Lead: '発注から棚到着までの「供給リードタイム」と、車両が待機所を出て帰還するまでの「1周サイクルタイム」を分単位で分離表示（95%列は全搬送の95%がこの時間以内に完了）。',
      sec2Cols: ['車種', '理論リードタイム (平均 / +2×タクト)', 'FUSER 1ライン リードタイム (平均 / 95% / 最大)', '4ライン案B リードタイム (平均 / 95% / 最大)', '理論サイクル (平均)', 'FUSER 1ライン サイクル (平均 / 95%)', '4ライン案B サイクル (平均 / 95%)'],
      sec2LineCap: 'B2. ライン別 供給リードタイム（4ライン案B・59台・分 — 遠方ラインほど+2×タクト超過しやすい要因）',
      sec2LineCols: ['ライン（近い→遠い）', 'CTU 供給時間 (平均 / 95% / 最大 分)', 'AGV 供給時間 (平均 / 95% / 最大 分)', 'AMM 供給時間 (平均 / 95% / 最大 分)'],
      sec2StageCap: 'B3. 1周サイクルタイムの作業内訳（4ライン案B・分 / 回）',
      sec2StageCols: ['車種', '実車 (分)', '空車 (分)', '通路渋滞 (分)', '混載待 (分)', '小停止 (分)', '荷役 (分)', '充電20s (分)', '1周合計 (分)', '箱/回・回/日'],
      sec2VehCap: 'B4. 個別車両ごとの稼働・サイクル時間管理（ACR / CTU / AGV / AMM 番号別）',
      sec2VehLead: '全車両（ACR・CTU・AGV・AMM）の1日便数・平均積載数・1周時間（平均 / 95% / 最大）・工程別内訳を一覧表示します。「3D追従」を押すと3D画面で対象車両を追跡します。',
      sec2VehCols: ['車両 (番号)', '車種', '便/日', '箱/便', '1周 平均 / 95% / 最大 (分)', '実車 / 空車 / 渋滞 / 荷役 / 充電 (分)', '稼働率 (%)', '3D追従'],
      sec3Title: 'C. ライン停止の根本原因・工程容量基準（平均9・最大11箱/K）・レイアウト変更不可時の代替策',
      sec3Lead: '各案（案A・案B・案C・FUSER 1ライン）ごとに停止を起こした全品番・工程（Tổng hợpシート基準：平均2 Cellcon＆9箱・最大3 Cellcon＆11箱/K、両側ラック・避難通路600mm；ORI対応工程は位置1・2・3を空オリコン返却用に常時空け、非ORI専用工程は改良段差棚の高段1階・STD下段奥に収納可）および1車線中央通路の渋滞上位工程ペアを特定します。ライン別絞り込みや全件展開、3D確認が可能です。',
      sec3SkuCap: 'C1. ライン停止原因の全品番・工程リスト',
      sec3SkuCols: ['品番', 'ライン・工程', '車種', '停止/日 (分)', '5日停止 (分)', '現行箱数(L列)', '工程計 / 上限11', '当該品番 最大(上限11箱)', 'バッファ追加可否', '確認'],
      sec3BlkCap: 'C2. 1車線通路の渋滞時間 上位工程ペア（分/日）',
      sec3BlkCols: ['ライン', '工程ペア', '待機計/日 (分)', 'AGV負荷 (箱/日)', 'CTU負荷 (箱/日)', '最頻AGV品番', '確認'],
      sec3AltTitle: '工程が容量上限11箱/K（Cellcon除く・台上最大3 Cellcon）到達時／レイアウト変更不可の場合の代替対策',
      sec3AltItems: [
        '1. 対策1（朝一バッファ配置）：渋滞上位の工程ペア（CONVEYING K2/K19・K3/K18、DLP K6/K15・K3/K18・K4/K17、FUSER K10/K11）に07:45前にAGV箱を先行配置し、1車線100秒停車を減らす。',
        '2. 対策2（異常品番のみ渋滞・異常余裕拡大）：正常品番は×2タクトのまま維持し、停止原因品番のみ×4〜×6タクトへ拡大（1箱品番の大半は箱数ゼロ増で早期呼出のみ）。',
        '3. AGV退避ポケット設置（段階2a）：DLP・CONVEYING中央通路に退避スペースを設け、棚箱数ゼロ増でCTUの後続詰まりを解消。',
        '4. 荷役短縮・入数見直し・昼休憩補充：AGV荷役を100秒→50〜60秒へ短縮、高消費品番の入数増、または11:30–12:30の昼休憩中補充を活用。',
      ],
      sec3AltBtn: 'ライン停止対策（対策1・対策2）シミュレーターを開く',
      sec4DistTitle: 'D. 距離 → 発注基準（+2×タクト）の関係（ライン別集計・簡易計算機）',
      sec4DistLead: '倉庫から各ライン（FUSER → DLP → CONVEYING → IMAGE）までの搬送距離が、基本供給時間（CTU 30 m/分・AGV/AMM 25 m/分）・発注基準・ライン上箱数に与える影響を一覧化します。',
      sec4DistCols: ['ライン', '車種', '品番数', '往路距離 (平均 / 最大 m)', '基本供給 (分)', '+2×タクト基準 (分)', 'ライン上総箱数', '複数箱品番'],
      sec4Title: 'E. 3段階改善案および対策1・対策2の総合比較（5回試行×5日間平均）',
      sec4Lead: '全体の発注基準（+2×タクト）は変えず、段階0（現行基準）・段階1（上限11箱/K内での個別+1箱）・段階2a（AGV退避ポケット）・段階2b（併用）・対策1（朝一バッファ）・対策2（異常品番のみ×4/×6タクト）を横並び比較します。',
      sec4Cols: ['改善案 / ライン停止対策', 'CTU渋滞 (%)', 'CTU供給時間 (平均 / 95% 分)', 'FUSER (/238・停止分)', 'CONVEYING (/238・停止分)', 'DLP (/238・停止分)', 'IMAGE (/238・停止分)'],
      sec4Note: 'Tổng hợpシート基準の工程容量：平均2 Cellcon＆9箱・最大3 Cellcon（作業台上）＆11箱/K（両側ラック・避難通路600mm；ORI対応工程は位置1・2・3を空オリコン返却用に常時空け、非ORI専用工程は改良段差棚の高段1階・STD下段奥に収納可）。上限11箱/K到達時は対策1・対策2、AGV退避ポケット設置または入数見直しを推奨します。',
    },
    unitVeh: n => `${n} 台`,
    noStopPill: 'ライン停止なし',
    noStopSub: '月～金の5日間で欠品なし',
    stopAtPill: s => `${s} s で停止`,
    doorRate: n => `${n} 回/h`,
    doorPeakSub: p => `ピーク1時間：${p} 回`,
    hudDoor: (n, p) => `シャッター通過：${n} 回/h（ピーク ${p} 回・往復合計）`,
    blockedNow: b => `待機・渋滞：${b} 台`,
    hudActivity: (a, t, b) => `${a}/${t} 台 稼働中 | 待機 ${b} 台`,
    noneText: 'なし',
    donutMeta: (blk, ld) => `待 ${blk}% | 荷役 ${ld}%`,
    donutTipActive: u => `稼働率：${u}%`,
    donutTipPin: 'クリックで下に%を固定表示',
    donutTipUnpin: '固定中・クリックで解除',
    donutTipMin: m => `${m >= 10 ? m.toFixed(0) : m.toFixed(1)}分`,
    donutTipScopeAll: '当日平均',
    donutTipScopeCum: '07:45〜',
    donutTipAllTitle: '合計稼働率',
    ganttMeta: (n, h) => `${n} 台表示 | 1日 = ${h} s（実稼働7.6h・休憩停止）`,
    tipSeg: (id, st, t0, t1, dur, full, empty, note) =>
      `<strong>${id}</strong>：${st}<br>${t0} s ～ ${t1} s（${dur} s）<br>実箱：${full} | 空箱：${empty}<br>${note}`,
    tipIdle: (id, t) => `<strong>${id}</strong>：待機（空き）（${t} s）`,
    inspHtml: (id, fleet, col, st, x, z, full, empty, note, util, blk, chg) =>
      `<strong>${id}</strong> (${fleet})：<span class="swatch" style="display:inline-block;background:${col}"></span> <b>${st}</b><br>位置：(${x} m, ${z} m) | 実箱：${full} | 空箱：${empty}<br>現在の作業：${note}<br>1直稼働率：<b>${util}%</b>（待機 ${blk}%、充電 ${chg}%）`,
    barTitle: o => `実車 ${o.LoadedTravel}% | 空車 ${o.EmptyTravel}% | 待機 ${o.Blocked}% | 荷役 ${o.LoadUnload}% | 充電 ${o.Charging}%`,
    tblNoStop: '停止なし',
    tblStop: (m, k, n) => `${m}回 (${k}/${n})`,
    tblDoor: (a, p) => `${a}/h (最大 ${p})`,
    tblCols: f => ['案・条件', 'ACR/CTU/AGV/AMM', 'ACR %', 'CTU %', 'AGV %', 'AMM %', `${f}（待機）`, 'AGV(箱/回)', 'AMM(個/回)', 'CTU待ち(95%)', 'シャッター(往復)', 'ライン停止(5直)'],
    p95Title: 'CTU供給要求の95%がこの時間以内に完了',
    pkgTitle: '1. 4ライン全体 構成案の比較（488品番・1,095.07箱/直）',
    pkgLead: '顧客条件ファイル（Dữ liệu mô phỏng 4 line 1 (2).xlsx）および 1車線追越不可・2m間隔保持ネットワーク準拠：速度 CTU 30 m/分・AGV/AMM 25 m/分・充電 20秒、ACR・CTUは1対1（原点C、32番で空オリコン返却13秒）、AGVは原点A発着（往復 235～263 m、同一系統のみ即時混載1/2/3箱＝100/200/300秒・300秒待ちなし、ライン中央通路を専有する供給・空箱回収100秒/箱、32番は無停車通過）、AMMは同一系統のみ混載・127秒/セルコン。青行が推奨案です。',
    pkgCap: '5回独立試行の平均結果（各5直連続稼働・接触ゼロ検証済）',
    pkgNote: '注記：<b>CTU待ち(95%)</b>は供給要求の95%が完了するまでの時間です。AGV新規導入費の参考値（1台 8,857 USD = 本体 5,218 + 自動枠 3,639）：15台 <b>132,855 USD</b>、16台 <b>141,712 USD</b>、17台 <b>150,569 USD</b>（ACR・CTU・AMMは未計上）。',
    caps: {
      acr: 'ACR台数の比較（出庫 + Hancon補充、入庫なし）',
      ctu: 'CTU台数の比較（1対1、速度 30 m/分、充電20秒、稼働率100%）',
      agv: 'AGV台数の比較（原点AのV/W距離、25 m/分、同一系統・別工程のみ即時混載最大3箱＝100/200/300秒・待ちゼロ、供給回収100秒、充電20秒）',
      amm: 'AMM台数の比較（上段のみ同一系統セルコン最大5個、25 m/分、127秒/個、充電20秒）',
      q1: 'ACR共用入庫量（およびBlock 2/3分割）の影響',
      q2: '出庫コンベア時間（97秒 vs 194秒）・物理積載上限（20箱 vs 8箱、ACR逆流ブロック）・Hancon補充の有無',
      q2Note: 'AMS出庫コンベアの物理上限：<b>オリコン20箱</b>（CTU出庫口4箇所＋東側主コンベア16箇所、ピッチ 0.75 m）。通常稼働（案B）では最大約14/20箱でACRブロックは0回ですが、バッファを8箱へ狭めた場合や1日目初期在庫=0の一斉出庫時は満杯となり、Block 2/3出口でACRが直接待機（<b>出庫コンベア満杯</b>）します。',
      q3: 'AGV条件別の影響（別工程制限、テーブル下回収、供給回収 74 / 100 / 120秒、原点A vs 遠方待機所）',
      q4: 'CTU稼働率（100%～85%・試運転27.3%）、充電時間（10 / 20 / 30秒）、実測速度の影響',
      q4Note: '試運転27.3%行の注記：実測の不具合率 8/11回発生（1回あたり復旧6分）として計算しています。重故障で15～30分停止する場合は25台でも不足します。',
      ammDet: '顧客条件 127秒/個 と旧試算（各60秒）の比較、最大6個 vs 5個',
      q5Init: '1日目（月曜）初期在庫3パターンの比較（案B 59台：ACR 14・CTU 27・AGV 16・AMM 2）',
      q5StartupCap: '1日目立上り待ち時間・未達台数および2～5日目の回復状況（5回試行平均）',
      q5StartupCols: ['1日目初期在庫パターン', '全4ライン準備完了', 'ライン別待ち時間 (FUSER / CONV / DLP / IMAGE)', '1日目未達台数(4ライン)', '1日目欠品', '2～5日目欠品', '欠品品番数'],
      q5Note: '初期在庫配置（PULL）の前提：07:45の稼働前に各工程へ発注点以上の在庫を配置します。休憩（10:00–10:10・昼 11:30–12:30・15:00–15:10）はライン・車両とも同時停止。初期在庫=0では第1波一斉配車しても全488品番の初回供給に数時間を要し、各1箱でも高消費品番が2箱目到着前に欠品します。07:45前の安定在庫配置により5日間停止ゼロを達成します。',
    },
    calTitle: '3. 旧FlexSim試算結果との対比（FUSER単独 23品番・5直）',
    calLead: '実作業分の稼働率と、待機ポイントで追い越し不可の1列待ちが発生した際の待ち時間を分離して表示しています。',
    calCap: '本シミュレーションとFlexSim 2025画面キャプチャの比較',
    calCols: ['検証ケース', '台数', '初回ライン停止', '搬送回数(5直)', '実稼働率', '待機列待ち加算後', 'FlexSim旧結果'],
    calStop: (s, part) => `${s} s で停止 (${part})`,
    calNoStop: 'ライン停止なし',
    calTrips: (t, ps) => `${t}回 (${ps}/直)`,
    calNa: '対象外（1台のみ）',
    calEquiv: (ctu, blk, acr) => `CTU ${ctu}%（うち列待ち ${blk}%）、ACR ${acr}%`,
    calRefStop: (s, ctu, acr) => `${s} s で停止（CTU ${ctu}%、ACR ${acr}%）`,
    calRefOk: (tr, cr, ar) => `停止なし、${tr}回（CTU ${cr.join('～')}%、ACR ${ar.join('～')}%）`,
    diffTitle: '4. 基準Excelファイル検証（Dữ liệu mô phỏng 4 line 1 (2).xlsx）',
    diffToggle: 'クリックして詳細を表示',
    diffFixed: 'プロジェクト全体で単一ファイル Dữ liệu mô phỏng 4 line 1 (2).xlsx を基準化：数式エラー0件・外部リンク0件・重複フラグ0件・STD19誤記0件。全488品番の車種別往復距離（CTU・AMM・AGV）と稼働条件（CTU 30 m/分・AGV/AMM 25 m/分、充電20秒、AGV同一系統即時混載100/200/300秒＋供給回収100秒/箱、AMM同一系統127秒/個、工程容量平均2/9・最大3/11箱）を反映済み。',
    diffFile: '基準ファイル',
    diffHash: '確認コード',
    diffClean: '検証結果',
  },
};

function tUI() { return UI_TEXT[currentLang] || UI_TEXT.vi; }

const STATE_LABELS = {
  vi: {
    LoadedTravel: 'Đang chở hàng',
    EmptyTravel: 'Chạy không tải',
    Blocked: 'Chờ đường / kẹt',
    LoadUnload: 'Lấy / giao thùng',
    Charging: 'Đang sạc pin',
    Idle: 'Nghỉ tại bãi',
  },
  ja: {
    LoadedTravel: '実車走行',
    EmptyTravel: '空車走行',
    Blocked: '待機・渋滞',
    LoadUnload: '積込・供給',
    Charging: '充電中',
    Idle: '待機（空き）',
  },
};
const SCENARIO_LABELS = {
  vi: {
    '4line_recommended': 'Phương án B (Đề xuất · Đủ tồn ban đầu): 59 xe — nhập 300 th/ngày, CTU 95%',
    'fuser_only_lean': 'Chỉ 1 Line FUSER (Kiểm chứng · 15 xe): 4 ACR, 6 CTU, 4 AGV, 1 AMM — vòng về sát FUSER',
    'fuser_only_outbound': 'Chỉ 1 Line FUSER (Chỉ xuất hàng · 12 xe): 3 ACR, 5 CTU, 3 AGV, 1 AMM',
    'fuser_only_buffer': 'Chỉ 1 Line FUSER (Dự phòng cao · 19 xe): 5 ACR, 7 CTU, 5 AGV, 2 AMM',
    '4line_rec_no_wait': 'Phương án B (Đối chiếu chế độ không dừng line): 59 xe',
    'kaizen_tier1_local_buf': 'Cải thiện Tầng 1 — Thêm +1 thùng cục bộ trong trần 11 th/K · PA B',
    'kaizen_tier2_agv_bay': 'Cải thiện Tầng 2a — Giữ nguyên +2×Takt · Thêm hốc tránh AGV tại DLP & CONVEYING · PA B',
    'kaizen_tier2_combo': 'Cải thiện Tầng 2b — Kết hợp Thêm cục bộ trần 11 th/K + Hốc tránh AGV · PA B',
    'ds1_morning_agv_half': 'Đối sách 1a — Buffer đầu ngày nửa ca (3,8h · 6 cặp K tắc) · PA B',
    'ds1_morning_agv_full': 'Đối sách 1b — Buffer đầu ngày cả ngày (7,6h · 6 cặp K tắc) · PA B',
    'ds2_fault_x4_takt': 'Đối sách 2a — Tăng buffer kẹt & lỗi lên ×4 Takt riêng mã gây lỗi · PA B',
    'ds2_fault_x6_takt': 'Đối sách 2b — Tăng buffer kẹt & lỗi lên ×6 Takt riêng mã gây lỗi · PA B',
    'ds_combo_ds1_ds2': 'Kết hợp Đối sách 1a (buffer đầu ngày 3,8h) + Đối sách 2b (×6 Takt mã lỗi) · PA B',
    'ds_combo_ds2_bay': 'Kết hợp Đối sách 2b (×6 Takt mã lỗi) + Hốc tránh AGV (DLP & CONV) · PA B',
    '4line_rec_init0': 'Phương án B · Đầu Ngày 1 = 0 (trống 488 mã): đo thời gian chờ khởi động',
    '4line_rec_init1': 'Phương án B · Đầu Ngày 1 = sẵn 1 thùng/mã: kiểm tra mã nhanh bị hụt',
    '4line_lean': 'Phương án A (Chỉ xuất hàng): 51 xe — nhập kho ngoài giờ SX, CTU 100%',
    '4line_robust': 'Phương án C (Dự phòng cao): 67 xe — nhập 516 th/ngày, CTU 90%',
    '4line_flexsim_old': 'Cấu hình thử cũ: 19 xe (3 ACR, 5 CTU, 10 AGV, 1 AMM)',
    '4line_rigid_fail': 'Thử giữ kệ cũ (3 th CTU / 2 th AGV): 52 xe',
    'fast11_three_tier': 'Nhóm mã nhanh — Chỉ 1 giá 3 tầng (≤6 CTU / ≤5 AGV · chưa kê giá phụ): 59 xe',
    'fast11_rigid': 'Nhóm mã nhanh — Giả định cứng cũ (≤3 CTU / ≤2 AGV · xem dừng line): 59 xe',
    'pull_box_place_1box': 'Đối chiếu đặt thùng lên bàn — Ép chỉ 1 thùng/mã (không đệm mã nhanh · xem dừng line): 59 xe',
    'pull_legacy_piece': 'Đối chiếu cách cũ — CTU gọi theo pcs lẻ (~23 pcs): 59 xe',
    'fuser23_1x1': 'Mẫu FlexSim cũ (23 mã FUSER): 1 ACR + 1 CTU — thiếu xe, dừng line',
    'fuser23_3x5': 'Mẫu FlexSim cũ (23 mã FUSER): 3 ACR + 5 CTU — đủ xe, không dừng',
  },
  ja: {
    '4line_recommended': '案B（推奨・初期安定在庫）：59台（入庫300箱/日、CTU稼働率95%）',
    'fuser_only_lean': 'FUSER 1ライン検証（標準 15台）：ACR 4・CTU 6・AGV 4・AMM 1（帰還レーン短縮）',
    'fuser_only_outbound': 'FUSER 1ライン検証（出庫のみ 12台）：ACR 3・CTU 5・AGV 3・AMM 1',
    'fuser_only_buffer': 'FUSER 1ライン検証（余裕構成 19台）：ACR 5・CTU 7・AGV 5・AMM 2',
    '4line_rec_no_wait': '案B（対照：欠品時非停止モード）：59台',
    'kaizen_tier1_local_buf': '改善段階1 — 上限11箱/K内で高消費品番へ+1箱追加・案B',
    'kaizen_tier2_agv_bay': '改善段階2a — +2×タクト維持・DLP/CONVEYINGへAGV退避ポケット設置・案B',
    'kaizen_tier2_combo': '改善段階2b — 上限11箱/K内追加＋AGV退避ポケット併用・案B',
    'ds1_morning_agv_half': '対策1a — 朝一バッファ半日分（3.8h・渋滞6工程ペア）・案B',
    'ds1_morning_agv_full': '対策1b — 朝一バッファ終日分（7.6h・渋滞6工程ペア）・案B',
    'ds2_fault_x4_takt': '対策2a — 異常品番のみ渋滞・異常余裕を×4タクトへ拡大・案B',
    'ds2_fault_x6_takt': '対策2b — 異常品番のみ渋滞・異常余裕を×6タクトへ拡大・案B',
    'ds_combo_ds1_ds2': '対策1a（朝一3.8h）＋対策2b（異常品番×6タクト）併用・案B',
    'ds_combo_ds2_bay': '対策2b（異常品番×6タクト）＋AGV退避ポケット併用・案B',
    '4line_rec_init0': '案B・1日目初期在庫 = 0（488品番空）：立上り待ち時間測定',
    '4line_rec_init1': '案B・1日目初期在庫 = 各1箱：高消費品番の欠品検証',
    '4line_lean': '案A（出庫のみ）：51台（別直入庫、CTU稼働率100%）',
    '4line_robust': '案C（余裕構成）：67台（入庫516箱/日、CTU稼働率90%）',
    '4line_flexsim_old': '旧試算構成：19台（ACR 3、CTU 5、AGV 10、AMM 1）',
    '4line_rigid_fail': '固定棚検証（CTU 3箱 / AGV 2箱）：52台',
    'fast11_three_tier': '高消費品番の実態検証 — 3段棚のみ（CTU最大6箱・AGV最大5箱・補助棚なし）：59台',
    'fast11_rigid': '高消費品番の対照 — 旧固定上限（CTU 3箱・AGV 2箱・停止再現）：59台',
    'pull_box_place_1box': '作業台トリガー対照 — 全品番1箱固定（高消費バッファなし・停止再現）：59台',
    'pull_legacy_piece': '旧方式対照 — CTU端数個数トリガー（残約23個）：59台',
    'fuser23_1x1': '旧FlexSim照合（FUSER 23品番）：ACR 1 + CTU 1（停止あり）',
    'fuser23_3x5': '旧FlexSim照合（FUSER 23品番）：ACR 3 + CTU 5（停止なし）',
  },
};
const ZONE_LABELS = {
  vi: {
    ams_block3: 'Kho AMS Block 3 (8 dãy · 5 tầng)',
    ams_block2: 'Kho AMS Block 2 (8 dãy · 5 tầng)',
    conveyor_out: 'Băng tải dọc AMS',
    conveyor_in: 'Cổng nhập Oricon',
    empty_bay: 'Trả vỏ Oricon (32)',
    ctu_home: 'Bãi chờ CTU',
    han_c_rack: 'Giá HAN_C棚 (7 m · 96 vỏ)',
    cellcon_racks: '4 giá CELL-CON (12 tầng)',
    cellcon_sorter: 'Phân loại vỏ P/S + Baffa',
    amm_home: 'Bãi chờ AMM',
    agv_staging: 'Bãi soạn & chờ AGV',
  },
  ja: {
    ams_block3: 'AMS Block 3（8列・5段棚）',
    ams_block2: 'AMS Block 2（8列・5段棚）',
    conveyor_out: 'AMS縦主コンベア',
    conveyor_in: 'オリコン入庫',
    empty_bay: '空オリコン返却(32)',
    ctu_home: 'CTU待機エリア',
    han_c_rack: 'HAN_C棚（7m・96箱）',
    cellcon_racks: '4 CELL-CON棚（12段）',
    cellcon_sorter: '空CELL-C分類＋Baffa',
    amm_home: 'AMM待機エリア',
    agv_staging: 'AGV仕分け・待機所',
  },
};
const SEG_LABELS = {
  vi: {
    WH_OUT: 'Đường ra trong kho (qua EV)',
    WH_RET: 'Đường về trong kho (33→EV)',
    ACR_B2_EXIT: 'Đường ray & cửa xuất ACR Block 2',
    ACR_B3_EXIT: 'Đường ray & cửa xuất ACR Block 3',
    CONV_OUT_FULL: 'Đầy băng tải ra (chặn ACR)',
    SHUTTER_OUT: 'Cửa cuốn (chiều ra)',
    SHUTTER_RET: 'Cửa cuốn (chiều về)',
    TRUNK_OUT: 'Đường chính ra xưởng',
    TRUNK_RET: 'Đường về chung phía Nam',
    UPPER_FUSER: 'Hành lang giữa FUSER',
    UPPER_CONVEYING: 'Hành lang giữa CONVEYING',
    LOWER_DLP: 'Hành lang giữa DLP',
    LOWER_IMAGE: 'Hành lang giữa IMAGE',
    EMPTY_BAY: 'Điểm trả vỏ Oricon (32)',
    CTU_CHARGE_Q: 'Cổng lấy hàng / Sạc pin',
    AGV_BATCH_WAIT: 'Chờ gom hàng (AGV · đối chiếu cũ)',
    CTU_MINOR_STOP: 'Xử lý lỗi nhỏ CTU',
  },
  ja: {
    WH_OUT: '倉庫内出庫通路（EV横断）',
    WH_RET: '倉庫内帰還通路（33→EV）',
    ACR_B2_EXIT: 'Block 2 ACR軌道・出口',
    ACR_B3_EXIT: 'Block 3 ACR軌道・出口',
    CONV_OUT_FULL: '出庫コンベア満杯（ACR待機）',
    SHUTTER_OUT: '共用シャッター（出庫）',
    SHUTTER_RET: '共用シャッター（帰還）',
    TRUNK_OUT: '工場メイン通路（出庫）',
    TRUNK_RET: '南側共用帰還通路',
    UPPER_FUSER: 'FUSER 中央通路',
    UPPER_CONVEYING: 'CONVEYING 中央通路',
    LOWER_DLP: 'DLP 中央通路',
    LOWER_IMAGE: 'IMAGE 中央通路',
    EMPTY_BAY: '空オリコン返却口（32番）',
    CTU_CHARGE_Q: '受取口・充電待ち',
    AGV_BATCH_WAIT: 'AGV混載待機（旧条件比較）',
    CTU_MINOR_STOP: 'CTU 小停止復旧',
  },
};
const FLEETS = ['ACR', 'CTU', 'AGV', 'AMM'];
const FLEET_GLB = { ACR: 'acr.glb', CTU: 'ctu.glb', AGV: 'agv.glb', AMM: 'amm.glb' };
const FLEET_SVG = { ACR: 'acr_top.svg', CTU: 'ctu_top.svg', AGV: 'agv_top.svg', AMM: 'amm_top.svg' };

const SCENARIO_ORDER = ['4line_recommended', 'fuser_only_lean', 'pull_box_place_1box', 'pull_legacy_piece', 'fast11_three_tier', 'fast11_rigid', '4line_rec_init0', '4line_rec_init1', '4line_lean', '4line_robust'];
let currentKey = '4line_recommended';
let last4LineKey = '4line_recommended';
let currentShift = 0;
let activeView = '3d';
let stdColorMode = 'inv'; // 'inv' (real-time inventory) | 'heat' (boxes/shift)
let sawtoothAllShifts = false;
let simTime = 900.0;
let playing = false;
let speed = 5;
let donutCumMode = false;
let visibleFleets = new Set(FLEETS);
let selectedStates = new Set(); // empty = show all states; non-empty = highlight checked state indices
let selectedVehicleId = null;
let selectedStationKey = null; // e.g. "CONVEYING ASSY|STD6"
let selectedSkuIdx = null;
let lastFrameMs = performance.now();
let lastLiveDomMs = 0;
let currentInvIdx = null;
let lastInvSnapKey = '';
let lastInvSnap = null;
const MODE_NAMES = ['CTU', 'AGV', 'AMM'];

function isStateHighlighted(stateIdx) {
  return selectedStates.size === 0 || selectedStates.has(stateIdx);
}

function syncLegendFilterUI() {
  const filtering = selectedStates.size > 0;
  document.getElementById('btn-state-all').hidden = !filtering;
  document.querySelectorAll('#legend-grid .legend-item').forEach(lbl => {
    const idx = Number(lbl.dataset.stateIdx);
    const cb = lbl.querySelector('input[type="checkbox"]');
    const checked = selectedStates.has(idx);
    if (cb) cb.checked = checked;
    lbl.classList.toggle('is-selected', checked);
    lbl.classList.toggle('is-dimmed', filtering && !checked);
  });
  const blkBox = document.getElementById('blocking-box');
  if (blkBox) blkBox.classList.toggle('is-focus', selectedStates.has(2));
  if (typeof syncDonutsSelectionUI === 'function') syncDonutsSelectionUI();
}

// Pre-rasterize 2D SVG sprites to crisp 64x64 offscreen bitmaps (eliminates per-frame SVG rasterization stalls)
const svgImages = {};
const svgBitmaps = {};
for (const f of FLEETS) {
  const img = new Image();
  img.onload = () => {
    const oc = document.createElement('canvas');
    oc.width = 64;
    oc.height = 64;
    oc.getContext('2d').drawImage(img, 0, 0, 64, 64);
    svgBitmaps[f] = oc;
    if (DES_TRACES && activeView === '2d') renderFrame(false);
  };
  img.src = SVG_URIS[FLEET_SVG[f]];
  svgImages[f] = img;
}

// Helpers
function stateLabel(idx) {
  const key = STATES[idx];
  return (STATE_LABELS[currentLang] && STATE_LABELS[currentLang][key]) || key || '';
}

function zoneLabel(zk, fallback) {
  return (ZONE_LABELS[currentLang] && ZONE_LABELS[currentLang][zk]) || fallback;
}

function friendlyNote(raw) {
  const isJa = currentLang === 'ja';
  const segMap = SEG_LABELS[currentLang] || SEG_LABELS.vi;
  if (!raw) return isJa ? '待機（空き）' : 'Đang nghỉ tại bãi';
  const s = String(raw).trim();
  const exact = isJa ? {
    'Idle at home': '待機エリアで空き待ち',
    'WCS turnaround': 'WMS指令同期・次作業準備',
    'Shutter out': '共用シャッターを通過（出庫）',
    'Shutter in': '共用シャッターを通過（帰還）',
    'Trunk out': 'メイン通路を走行（出庫）',
    'Drop empty Oricon': 'オリコン空箱を返却',
    'Drop empty Oricon @ 32': '32番でオリコン空箱を返却（13秒）',
    'Collect empty (Under Table)': 'テーブル下の空箱を回収',
    'Collect empty Cellcon (P)': 'セルコン空箱を回収（P・樹脂）',
    'Collect empty Cellcon (S)': 'セルコン空箱を回収（S・金属）',
    'Pull empty HAN-CON @ HAN_C棚': 'HAN_C棚東端リフトから空HAN-Cを受取（600–1000mm）',
    '空HAN-C→4 giá CELL-CON': '空HAN-Cを載せて4連CELL-CON棚へ移動',
    'Drop/sort empty HAN-CON': '空CELL-C分類位置でP/S仕分け・Baffa返却',
    '→AGV staging A': 'AGV充電A（シャッター横）へ帰還',
    '→AGV Charge A': '33番右折→AGV充電A（シャッター横）へ帰還',
    '→CTU Charge C': '32番返却済→EV横断→CTU充電Cへ帰還',
    '→AMM Charge A & HAN_C棚': 'EV通過→AMM充電A・HAN_C棚へ帰還',
    'Bãi→C→1': 'CTU待機所→充電C→1番受取口へ移動',
    'Bãi→A→HAN_C棚': 'AMM待機所→充電A→HAN_C棚へ移動',
    '→Bãi chờ CTU': 'CTU待機所へ帰還',
    '→Bãi chờ AMM': '空箱仕分け済→AMM待機所へ帰還',
    'Ret→Phân loại vỏ P/S': '空セルコン回収済→EV横の分類位置へ帰還',
    'CTU→Bãi chờ': 'CTU待機レーンへ進入',
    'AGV→Bãi chờ': 'AGV待機レーンへ進入',
    'AMM→Bãi chờ': 'AMM待機レーンへ進入',
    'CTU dồn hàng bãi': 'CTU待機レーンでFIFO前進',
    'AGV dồn hàng bãi': 'AGV待機レーンでFIFO前進',
    'AMM dồn hàng bãi': 'AMM待機レーンでFIFO前進',
  } : {
    'Idle at home': 'Đang nghỉ tại bãi',
    'WCS turnaround': 'Đồng bộ lệnh WMS / chuẩn bị lượt mới',
    'Shutter out': 'Đi qua cửa cuốn ra xưởng',
    'Shutter in': 'Đi qua cửa cuốn về kho',
    'Trunk out': 'Chạy trên đường chính ra xưởng',
    'Drop empty Oricon': 'Trả vỏ Oricon rỗng tại kho',
    'Drop empty Oricon @ 32': 'Trả vỏ Oricon rỗng tại điểm 32 (13 s)',
    'Collect empty (Under Table)': 'Lấy vỏ rỗng ở gầm bàn',
    'Collect empty Cellcon (P)': 'Lấy vỏ hộp Cellcon nhựa',
    'Collect empty Cellcon (S)': 'Lấy vỏ hộp Cellcon sắt',
    'Pull empty HAN-CON @ HAN_C棚': 'Kéo ngang vỏ 空HAN-C rỗng tại đầu Đông HAN_C棚',
    '空HAN-C→4 giá CELL-CON': 'Chở vỏ 空HAN-C sang mặt Đông 4 giá CELL-CON',
    'Drop/sort empty HAN-CON': 'Phân loại vỏ Cellcon P/S & hồi Baffa cạnh EV',
    '→AGV staging A': 'Về điểm sạc AGV (A vàng sát cửa cuốn)',
    '→AGV Charge A': 'Qua 33 rẽ Bắc về điểm sạc AGV (A vàng)',
    '→CTU Charge C': 'Sau trả vỏ 32 qua EV về điểm sạc CTU (C xanh)',
    '→AMM Charge A & HAN_C棚': 'Qua EV về điểm sạc AMM (A xanh lá) và giá HAN_C棚',
    'Bãi→C→1': 'Từ bãi chờ CTU → sạc C → cửa nhận hàng 1',
    'Bãi→A→HAN_C棚': 'Từ bãi chờ AMM → sạc A → đầu Đông HAN_C棚',
    '→Bãi chờ CTU': 'Quay về bãi chờ CTU (FIFO)',
    '→Bãi chờ AMM': 'Sau phân loại vỏ P/S → qua EV về bãi chờ AMM (FIFO)',
    'Ret→Phân loại vỏ P/S': 'Chở vỏ Cellcon rỗng về trạm phân loại P/S cạnh EV',
    'CTU→Bãi chờ': 'CTU vào làn bãi chờ tuần tự FIFO',
    'AGV→Bãi chờ': 'AGV vào làn bãi chờ tuần tự FIFO',
    'AMM→Bãi chờ': 'AMM vào làn bãi chờ tuần tự FIFO',
    'CTU dồn hàng bãi': 'CTU tiến dồn hàng FIFO trong bãi chờ',
    'AGV dồn hàng bãi': 'AGV tiến dồn hàng FIFO trong bãi chờ',
    'AMM dồn hàng bãi': 'AMM tiến dồn hàng FIFO trong bãi chờ',
  };
  if (exact[s]) return exact[s];
  let m;
  if ((m = s.match(/^([A-Z0-9_]+) (queue|wait)$/))) {
    const place = segMap[m[1]] || m[1];
    return isJa ? `${place} で通過待ち` : `Đang chờ đường tại ${place}`;
  }
  if ((m = s.match(/^Thru ([A-Z0-9_]+)$/))) {
    const place = segMap[m[1]] || m[1];
    return isJa ? `${place} を直進通過` : `Đi xuyên qua ${place}`;
  }
  if (s === 'Outbound conveyor full') {
    return isJa ? '出庫コンベア満杯のため投入待機' : 'Chờ băng tải xuất kho trống chỗ (đầy 20 thùng)';
  }
  if (s === 'Wait batch window' || s === 'Wait batch cutoff') {
    return isJa ? 'AGV 300秒混載ウィンドウ内で待機' : 'Chờ gom hàng AGV trong cửa sổ 300 s';
  }
  if ((m = s.match(/^Cross→(.+)$/))) {
    return isJa ? `${m[1]} 通路へ切替移動` : `Chuyển sang hành lang ${m[1]}`;
  }
  if ((m = s.match(/^CTU minor stop (\d+)s$/))) {
    return isJa ? `CTU小停止の復旧（${m[1]}秒）` : `Xử lý lỗi nhỏ CTU trên hành lang (${m[1]} s)`;
  }
  if ((m = s.match(/^CTU staging reset (\d+)s$/))) {
    return isJa ? `CTU待機所でのリセット・復旧（${m[1]}秒）` : `Xử lý lỗi nhỏ CTU tại bãi chờ (${m[1]} s)`;
  }
  if ((m = s.match(/^Ret (.+)→32$/))) {
    return isJa ? `${m[1]} から32番（空オリコン返却口）へ帰還` : `Từ ${m[1]} về điểm 32 (trả vỏ Oricon)`;
  }
  if ((m = s.match(/^Supply @ (.+)$/))) {
    return isJa ? `${m[1]} へ実箱供給` : `Cấp thùng đầy tại ${m[1]}`;
  }
  if ((m = s.match(/^AGV\((\d+)b\)→(.+)$/))) {
    return isJa ? `AGV ${m[1]}箱積載で ${m[2]} へ移動` : `AGV chở ${m[1]} thùng tới ${m[2]}`;
  }
  if ((m = s.match(/^AMM\((\d+)c\)→(.+)$/))) {
    return isJa ? `AMM セルコン${m[1]}個積載で ${m[2]} へ移動` : `AMM chở ${m[1]} hộp Cellcon tới ${m[2]}`;
  }
  if ((m = s.match(/^(AGV|AMM)→next \((\d+)f\/(\d+)e\)$/))) {
    return isJa ? `${m[1]} 次工程へ移動（実${m[2]}・空${m[3]}）` : `${m[1]} sang điểm dừng kế (${m[2]} đầy / ${m[3]} rỗng)`;
  }
  if ((m = s.match(/^Charge (\d+)s(?: @(.+))?$/))) {
    const loc = m[2] ? ` (${m[2]})` : '';
    return isJa ? `充電ポイント${loc}で急速充電（${m[1]}秒）` : `Sạc pin tại điểm sạc${loc} (${m[1]} s)`;
  }
  if ((m = s.match(/^IN#(\d+) (pick|put|→Gate|→Shelf)$/))) {
    const n = Number(m[1]) + 1;
    const act = isJa
      ? { pick: '入庫箱を受取', put: '入庫箱を棚へ格納', '→Gate': '入庫ゲートへ移動', '→Shelf': '格納棚へ移動' }[m[2]]
      : { pick: 'Nhận thùng nhập kho', put: 'Cất thùng nhập kho lên kệ', '→Gate': 'Ra cổng nhận hàng nhập', '→Shelf': 'Chở thùng nhập vào kệ' }[m[2]];
    return `${act} (#${n})`;
  }
  if ((m = s.match(/^([A-Z0-9]+) (lift|drop|pick|→Conv|→Shelf)$/))) {
    if (isJa) {
      const act = { lift: 'を棚から取出', drop: 'をコンベアへ投入', pick: 'を取得', '→Conv': 'をコンベアへ搬送', '→Shelf': 'の棚へ移動' }[m[2]];
      return `${m[1]} ${act}`;
    }
    const act = { lift: 'Nâng mã', drop: 'Đặt mã lên băng tải', pick: 'Lấy mã', '→Conv': 'Đưa mã ra băng tải', '→Shelf': 'Về kệ lấy mã' }[m[2]];
    return `${act} ${m[1]}`;
  }
  if ((m = s.match(/^AGV\((\d+)b\)→Door$/))) return isJa ? `AGV ${m[1]}箱積載でシャッターへ` : `AGV chở ${m[1]} thùng ra cửa cuốn`;
  if ((m = s.match(/^AMM\((\d+)c\)→Door$/))) return isJa ? `AMM セルコン${m[1]}個積載でシャッターへ` : `AMM chở ${m[1]} hộp Cellcon ra cửa cuốn`;
  if ((m = s.match(/^Pick\+Scan (.+)$/))) return isJa ? `${m[1]} をピッキング・スキャン` : `Soạn và quét mã ${m[1]}`;
  if ((m = s.match(/^Ret \((\d+) empty\)$/))) return isJa ? `空箱${m[1]}箱を載せて倉庫へ帰還` : `Quay về kho cùng ${m[1]} vỏ rỗng`;
  if ((m = s.match(/^Unload (\d+) empty$/))) return isJa ? `空箱${m[1]}箱を倉庫で荷下ろし` : `Hạ ${m[1]} vỏ rỗng tại kho`;
  if ((m = s.match(/^Ret (.+)→Door$/))) return isJa ? `${m[1]} からシャッターへ帰還` : `Từ ${m[1]} quay về cửa cuốn`;
  if ((m = s.match(/^→(.+)$/))) return isJa ? `${m[1]} へ移動` : `Chạy tới ${m[1]}`;
  if ((m = s.match(/^Load (\d+) Cellcon/))) return isJa ? `HAN_C棚でセルコン${m[1]}個を積込` : `Lấy ${m[1]} hộp Cellcon tại kệ HAN-C`;
  if ((m = s.match(/^Pick (\d+) Cellcon @ 4 CELL-CON/))) return isJa ? `4連CELL-CON棚でセルコン${m[1]}個をピッキング` : `Gắp ${m[1]} hộp Cellcon tại mặt Đông 4 giá CELL-CON`;
  if ((m = s.match(/^Open HAN-CON lid \((\d+)s\)$/))) return isJa ? `HAN-CONの蓋を開ける（${m[1]}秒）` : `Mở nắp thùng HAN-CON (${m[1]} s)`;
  if ((m = s.match(/^Supply (.+) \(On Table\)$/))) return isJa ? `${m[1]} を作業台上へ供給` : `Đặt mã ${m[1]} lên bàn thao tác`;
  if ((m = s.match(/^Swap (.+)$/))) return isJa ? `${m[1]} の実箱・空箱を同時交換` : `Đổi thùng đầy/rỗng mã ${m[1]}`;
  return s.replaceAll('→', isJa ? ' ～ ' : ' sang ');
}

function friendlyRowLabel(label, key) {
  const scMap = SCENARIO_LABELS[currentLang] || SCENARIO_LABELS.vi;
  if (key && scMap[key]) return scMap[key];
  const raw = String(label);
  if (currentLang === 'ja') {
    return raw
      .replaceAll(' — ', '：')
      .replaceAll(' · ', '、')
      .replaceAll('–', '～')
      .replace('FUSER-23: 1 ACR + 1 CTU (Stop benchmark)', 'FUSER 23品番：ACR 1 + CTU 1（停止あり）')
      .replace('FUSER-23: 3 ACR + 5 CTU (Home-queue blocked)', 'FUSER 23品番：ACR 3 + CTU 5（停止なし）')
      .replace('Chỉ xuất hàng + HAN-CON', '出庫 + HAN-CONのみ')
      .replace('chỉ Outbound + HAN-CON', '出庫 + HAN-CONのみ')
      .replace('Outbound only', '出庫のみ')
      .replace('cân bằng 1:1', '入出庫1:1')
      .replace('2 sóng cao điểm', '2ピーク集中')
      .replace('2 sóng', '2ピーク')
      .replace('chia Block ', 'Block分割 ')
      .replace('(đều)', '（均等）')
      .replaceAll('Inbound ', '入庫 ')
      .replaceAll('th/ngày', '箱/日')
      .replaceAll('th/ca', '箱/日')
      .replace('Băng tải 97 s (1 chiều · đệm 20 thùng)', 'コンベア 97秒（片道・上限20箱）')
      .replace('Băng tải 194 s (97+97 s · đệm 20 thùng)', 'コンベア 194秒（97+97秒・上限20箱）')
      .replace('Băng tải 194 s · đệm ra hẹp 8 thùng (chặn ngược ACR)', 'コンベア 194秒・上限8箱（ACR逆流ブロック検証）')
      .replace('Băng tải 194 s · đệm không giới hạn (lý thuyết)', 'コンベア 194秒・上限なし（理論値）')
      .replace('Băng tải 97 s (1 chiều)', 'コンベア 97秒（片道）')
      .replace('Băng tải 194 s (97+97 s)', 'コンベア 194秒（97+97秒）')
      .replace('Băng tải 194 s (tắt tải phụ HAN-CON)', 'コンベア 194秒（HAN-CON補充なし）')
      .replace('Gom tự do (cùng CĐ, gộp trả vỏ, nới 300s, cấp+thu 74s)', '自由混載（同工程可・同時回収・300秒延長・供給回収74秒）')
      .replace('Thêm luật ≠ công đoạn (gộp trả vỏ, nới 300s, cấp+thu 74s)', '別工程のみ追加（同時回収・300秒延長・供給回収74秒）')
      .replace('Cắt cứng 300s, ≠ CĐ, tách Under Table, cấp+thu 74s', '300秒締切・別工程のみ・テーブル下分離・供給回収74秒')
      .replace('Chuẩn Excel (2): gốc A, ≠ CĐ, cấp+thu 100s (43+14+43)', 'Excel(2)標準：原点A・別工程のみ・供給回収100秒')
      .replace('Dự phòng thao tác AGV chậm (cấp+thu 120s)', 'AGV荷役余裕案（供給回収120秒）')
      .replace('Đối chiếu bãi xa cũ (+86 m/vòng như AMM), cấp+thu 100s', '比較：旧遠方待機所（+86m/周）・供給回収100秒')
      .replace('Chạy lẻ 1 thùng/chuyến, gốc A, cấp+thu 100s', '単品搬送（1箱/回）・原点A・供給回収100秒')
      .replace('V/W gốc A, ≤3 khác CĐ, 100+100s', '原点A往復・別工程最大3箱・100+100秒')
      .replace('25 m/ph, sạc 20s', '25 m/分・充電20秒')
      .replace('127s/hộp, sạc 20s', '127秒/個・充電20秒')
      .replace('Chuẩn Excel (2) 127 s/cellcon', 'Excel(2)標準 127秒/個')
      .replace('KDC cũ 60/60/60 s', '旧試算 60秒/動作')
      .replace('tốc độ đo 0,50/0,164 m/s (sạc 30 s)', '実測速度 0.50/0.164 m/s（充電30秒）')
      .replace('sạc 10 s (C1J cũ)', '充電10秒（旧C1J）')
      .replace('sạc 20 s (Excel 2)', '充電20秒（Excel 2）')
      .replace('sạc 30 s (RFID thực tế)', '充電30秒（RFID実測）')
      .replaceAll('sạc 20 s', '充電20秒')
      .replaceAll('sạc 30 s', '充電30秒')
      .replaceAll('1-1', '1対1')
      .replace('A=27,3% (chạy thử 3/11 OK)', '試運転 27.3%（3/11 OK）')
      .replaceAll('A=100%', '稼働率100%')
      .replaceAll('A=98%', '稼働率98%')
      .replaceAll('A=95%', '稼働率95%')
      .replaceAll('A=90%', '稼働率90%')
      .replaceAll('A=85%', '稼働率85%')
      .replace('chừa 1 ô đổi', '交換用1枠空き')
      .replace('mở nắp 1×/chuyến', '蓋開け1回/周')
      .replace('mở nắp MỖI điểm dừng', '蓋開け毎停止')
      .replace('(N+1)', '（予備1台含む）')
      .replace('Đầu Ngày 1 = 0 (trống trơn 488 mã) · Gói B (59 xe)', '1日目初期在庫 = 0（488品番空）・案B（59台）')
      .replace('Đầu Ngày 1 = Sẵn 1 thùng/mã · Gói B (59 xe)', '1日目初期在庫 = 各1箱・案B（59台）')
      .replace('Đầu Ngày 1 = Đủ ngưỡng PULL ổn định · Gói B (59 xe)', '1日目初期在庫 = PULL安定在庫・案B（59台）')
      .replace('Đầu Ngày 1 = 0 (trống trơn 488 mã)', '1日目初期在庫 = 0（488品番空）')
      .replace('Đầu Ngày 1 = Sẵn 1 thùng/mã', '1日目初期在庫 = 各1箱')
      .replace('Đầu Ngày 1 = Đủ ngưỡng PULL ổn định', '1日目初期在庫 = PULL安定在庫')
      .replace('Gói B (59 xe)', '案B（59台）')
      .replaceAll('max 6', '最大6個')
      .replaceAll('max 5', '最大5個')
      .replaceAll('≤3 ', '最大3箱・')
      .replaceAll('≤6 ', '最大6個・');
  }
  return raw
    .replaceAll(' — ', ': ')
    .replaceAll(' · ', ', ')
    .replaceAll('–', ' đến ')
    .replaceAll('→', ' sang ')
    .replace('FUSER-23: 1 ACR + 1 CTU (Stop benchmark)', '23 mã FUSER: 1 ACR + 1 CTU (bị dừng line)')
    .replace('FUSER-23: 3 ACR + 5 CTU (Home-queue blocked)', '23 mã FUSER: 3 ACR + 5 CTU (không dừng line)')
    .replace('chỉ Outbound + HAN-CON', 'chỉ xuất hàng + HAN-CON')
    .replace('cân bằng 1:1', 'bằng lượng xuất')
    .replace('2 sóng cao điểm', '2 khung giờ đông')
    .replace('2 sóng', '2 khung giờ đông')
    .replaceAll('Inbound ', 'Nhập kho ')
    .replaceAll('1-1', '1 đổi 1')
    .replaceAll('25 m/ph', '25 m/phút')
    .replaceAll('sạc 20s', 'sạc 20 s')
    .replaceAll('A=100%', 'không lỗi 100%')
    .replaceAll('A=98%', 'không lỗi 98%')
    .replaceAll('A=95%', 'không lỗi 95%')
    .replaceAll('A=90%', 'không lỗi 90%')
    .replaceAll('A=85%', 'không lỗi 85%')
    .replaceAll('A=27,3%', 'chạy thử 27,3%')
    .replaceAll('≠ CĐ', 'khác công đoạn')
    .replaceAll('≠ công đoạn', 'khác công đoạn')
    .replaceAll('khác CĐ', 'khác công đoạn')
    .replaceAll('cùng CĐ', 'cùng công đoạn')
    .replaceAll('Cắt cứng 300s', 'Gom tối đa 300 s')
    .replaceAll('cắt cứng 300s', 'gom tối đa 300 s')
    .replaceAll('nới 300s', 'gia hạn 300 s')
    .replaceAll('Under Table', 'gầm bàn')
    .replace('sạc 10 s (C1J cũ)', 'sạc 10 s')
    .replace('sạc 30 s (RFID thực tế)', 'sạc 30 s')
    .replace('max 6', 'tối đa 6 hộp')
    .replace('max 5', 'tối đa 5 hộp')
    .replace('(N+1)', '(1 chính + 1 dự phòng)')
    .replace('1×/chuyến', '1 lần/chuyến')
    .replace('KDC cũ 60/60/60 s', 'mức thử nghiệm cũ 60 s/bước')
    .replace('V/W gốc A', 'quãng đường từ gốc A')
    .replace('Chuẩn Excel (2):', 'Theo dữ liệu khách hàng:')
    .replace('Chuẩn Excel (2) ', 'Theo dữ liệu khách hàng ')
    .replaceAll('(Excel 2)', '(dữ liệu khách hàng)')
    .replace('Đủ ngưỡng PULL ổn định', 'Đủ tồn kho ban đầu')
    .replaceAll('Gói ', 'Phương án ');
}

function escapeHtml(str) {
  return String(str).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function activeToWallClock(inDay) {
  let off = 0;
  if (inDay >= 21900) off = 4800;      // 15:00-15:10 afternoon break (10 min)
  else if (inDay >= 12900) off = 4200; // 11:30-12:30 lunch break (60 min)
  else if (inDay >= 8100) off = 600;   // 10:00-10:10 morning break (10 min)
  const base = 7 * 3600 + 45 * 60 + Math.floor(inDay) + off;
  const hh = String(Math.floor(base / 3600) % 24).padStart(2, '0');
  const mm = String(Math.floor((base % 3600) / 60)).padStart(2, '0');
  const ss = String(base % 60).padStart(2, '0');
  return `${hh}:${mm}:${ss}`;
}

function fmtClock(sec) {
  const sc = DES_TRACES && DES_TRACES.scenarios ? DES_TRACES.scenarios[currentKey] : null;
  const shiftS = (sc && sc.shift_s) ? sc.shift_s : 27370;
  const taktS = (sc && sc.takt_s) ? sc.takt_s : 115;
  const maxM = (sc && sc.machines_per_shift) ? sc.machines_per_shift : 238;
  const sh = sc ? Math.min((sc.n_shifts || 1) - 1, Math.max(0, Math.floor(sec / shiftS))) : 0;
  const inSh = Math.max(0, sec - sh * shiftS);
  const mNo = Math.min(maxM, Math.floor(inSh / taktS) + 1);
  const rem = Math.max(0, Math.ceil(taktS - (inSh % taktS)));
  return tUI().clockFmt(sh, mNo, maxM, rem === taktS && inSh > 0 ? 0 : rem, activeToWallClock(inSh), sec);
}

function findSegmentAt(segs, t, vObj = null) {
  const n = segs.length;
  if (n === 0) return null;
  if (vObj && vObj._ci !== undefined) {
    let ci = vObj._ci;
    if (ci >= 0 && ci < n) {
      const s = segs[ci];
      if (t >= s[0] && t < s[1]) return s;
      if (t >= s[1] && ci + 1 < n) {
        const s2 = segs[ci + 1];
        if (t < s2[0]) return null;
        if (t < s2[1]) { vObj._ci = ci + 1; return s2; }
      }
    }
  }
  let lo = 0, hi = n - 1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    const s = segs[mid];
    if (t < s[0]) hi = mid - 1;
    else if (t >= s[1]) lo = mid + 1;
    else { if (vObj) vObj._ci = mid; return s; }
  }
  if (vObj) vObj._ci = Math.max(0, Math.min(n - 1, lo - 1));
  return null;
}

function upperBoundNum(arr, t) {
  let lo = 0, hi = arr.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (arr[mid] <= t + 1e-6) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

function upperBoundEv(arr, t) {
  let lo = 0, hi = arr.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (arr[mid][0] <= t + 1e-6) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

function cumLineStopInRange(evList, tStart, tEnd) {
  if (!evList || !evList.length || tEnd <= tStart) return 0;
  let tot = 0;
  for (let i = 0; i < evList.length; i++) {
    const a = evList[i][0] * 0.1;
    const b = evList[i][1] * 0.1;
    if (b <= tStart) continue;
    if (a >= tEnd) break;
    tot += Math.min(b, tEnd) - Math.max(a, tStart);
  }
  return tot;
}

function cumLineStopBefore(invIdx, unit, t) {
  if (!invIdx || !invIdx.lineWait || !invIdx.lineStops) return 0;
  return cumLineStopInRange(invIdx.lineStops[unit], 0, t);
}

function computeAllLineKanban(sc, t) {
  const out = {};
  if (!sc) return out;
  const shiftS = sc.shift_s || 27370;
  const taktS = sc.takt_s || 115;
  const plan = sc.machines_per_shift || 238;
  const nSh = Math.max(1, sc.n_shifts || 1);
  const sh = Math.min(nSh - 1, Math.max(0, Math.floor(t / shiftS)));
  const shStart = sh * shiftS;
  const shEnd = shStart + shiftS;
  const tCur = Math.max(shStart, Math.min(shEnd, t));
  const inSh = tCur - shStart;
  const target = Math.min(plan, Math.floor((inSh + 1e-6) / taktS));
  const activeArr = Array.isArray(sc.active_units) && sc.active_units.length
    ? sc.active_units
    : ['FUSER', 'CONVEYING ASSY', 'DLP', 'IMAGE'];
  const activeSet = new Set(activeArr);
  const lineStops = sc.line_stops || {};
  const lineWait = Boolean(sc.line_wait_on_stockout);
  const skusList = (currentInvIdx && currentInvIdx.skus) || [];

  for (const u of ['FUSER', 'CONVEYING ASSY', 'DLP', 'IMAGE']) {
    const isAct = activeSet.has(u);
    const evList = lineStops[u] || [];
    let stoptimeS = 0;
    let isStopped = false;
    let stopSidx = -1;
    let stopStKey = '';
    let stopInfo = '';
    if (isAct && evList.length) {
      for (let i = 0; i < evList.length; i++) {
        const a = evList[i][0] * 0.1;
        const b = evList[i][1] * 0.1;
        if (b <= shStart) continue;
        if (a >= tCur) break;
        stoptimeS += Math.min(b, tCur) - Math.max(a, shStart);
        if (tCur >= a - 1e-6 && tCur < b - 1e-6) {
          isStopped = true;
          stopSidx = evList[i][2];
          const sk = (stopSidx >= 0 && stopSidx < skusList.length) ? skusList[stopSidx] : null;
          if (sk) {
            stopStKey = sk.stKey;
            stopInfo = `${sk.std} · ${sk.part_no} (${sk.mode})`;
          }
        }
      }
    }
    let actual = 0;
    if (isAct) {
      if (lineWait) {
        const activeInSh = Math.max(0, inSh - stoptimeS);
        actual = Math.min(plan, Math.floor((activeInSh + 1e-6) / taktS));
      } else {
        actual = target;
      }
    }
    out[u] = {
      unit: u,
      active: isAct,
      plan: isAct ? plan : 0,
      target: isAct ? target : 0,
      actual,
      stoptimeS,
      isStopped,
      stopSidx,
      stopStKey,
      stopInfo,
      shiftIdx: sh,
    };
  }
  return out;
}

function buildInvIndex(sc) {
  const skusRaw = sc.skus_local || DES_TRACES.skus || [];
  const inv = sc.inv || { sku_cfg: [], orders: [], dispatches: [], deliveries: [], stockouts: [] };
  const n = skusRaw.length;
  const skus = new Array(n);
  const byStation = {};
  const ordersBySku = Array.from({ length: n }, () => []);
  const dispatchesBySku = Array.from({ length: n }, () => []);
  const deliveriesBySku = Array.from({ length: n }, () => []);
  const deliveriesDetailBySku = Array.from({ length: n }, () => []);
  const prestagesBySku = Array.from({ length: n }, () => []);
  const stockoutsBySku = Array.from({ length: n }, () => []);
  const activeUnits = new Set(
    Array.isArray(sc.active_units) && sc.active_units.length
      ? sc.active_units
      : ['FUSER', 'CONVEYING ASSY', 'DLP', 'IMAGE']
  );

  for (let i = 0; i < n; i++) {
    const r = skusRaw[i];
    const c = inv.sku_cfg[i] || [r[7], 3, r[7]];
    const stKey = `${r[2]}|${r[3]}`;
    const obj = {
      idx: i,
      part_no: r[0],
      part_name: r[1],
      unit: r[2],
      std: r[3],
      std_num: r[4],
      mode: MODE_NAMES[r[5]] || 'CTU',
      usage: r[6],
      qty_box: r[7],
      rop: c[0],
      max_boxes: c[1],
      init_hand: c[2],
      stKey,
    };
    skus[i] = obj;
    if (!byStation[stKey]) byStation[stKey] = [];
    byStation[stKey].push(i);
  }
  for (const o of (inv.orders || [])) {
    if (o[1] < n) ordersBySku[o[1]].push(o[0]);
  }
  for (const dp of (inv.dispatches || [])) {
    if (dp[1] < n) dispatchesBySku[dp[1]].push([dp[0], dp[2], dp[3]]);
  }
  for (const dv of (inv.deliveries || [])) {
    if (dv[1] < n) deliveriesBySku[dv[1]].push([dv[0], dv[2], dv[3]]);
  }
  for (const dd of (inv.deliveries_detail || [])) {
    if (dd && dd[2] < n) deliveriesDetailBySku[dd[2]].push(dd);
  }
  for (let i = 0; i < n; i++) {
    if (deliveriesDetailBySku[i].length > 1) {
      deliveriesDetailBySku[i].sort((a, b) => a[1] - b[1]);
    }
  }
  for (const pr of (inv.prestages || [])) {
    if (pr[1] < n) prestagesBySku[pr[1]].push([pr[0], pr[2]]);
  }
  for (const so of (inv.stockouts || [])) {
    if (so[1] < n) stockoutsBySku[so[1]].push(so[0]);
  }
  return {
    taktS: sc.takt_s || 115,
    shiftS: sc.shift_s || 27370,
    nShifts: sc.n_shifts || 1,
    activeUnits,
    lineWait: Boolean(sc.line_wait_on_stockout),
    lineStops: sc.line_stops || null,
    skus,
    byStation,
    ordersBySku,
    dispatchesBySku,
    deliveriesBySku,
    deliveriesDetailBySku,
    prestagesBySku,
    stockoutsBySku,
    vehicles: sc.vehicles || [],
  };
}

function fmtSimWallShort(sec, sc, isJa) {
  const shiftS = (sc && sc.shift_s) ? sc.shift_s : 27370;
  const maxSh = (sc && sc.n_shifts) ? sc.n_shifts : 5;
  const sh = Math.min(maxSh - 1, Math.max(0, Math.floor(sec / shiftS)));
  const inSh = Math.max(0, sec - sh * shiftS);
  const hms = activeToWallClock(inSh).slice(0, 5);
  return isJa ? `${sh + 1}日 ${hms}` : `N${sh + 1} ${hms}`;
}

function evalSkuAt(invIdx, sidx, t) {
  const sk = invIdx.skus[sidx];
  const taktS = invIdx.taktS;
  const effNow = invIdx.lineWait ? Math.max(0, t - cumLineStopBefore(invIdx, sk.unit, t)) : t;
  const kNow = Math.floor((effNow + 1e-6) / taktS);
  const dels = invIdx.deliveriesBySku[sidx];
  const pres = invIdx.prestagesBySku ? invIdx.prestagesBySku[sidx] : [];
  const sos = invIdx.stockoutsBySku[sidx];
  const ords = invIdx.ordersBySku[sidx];
  const disps = invIdx.dispatchesBySku[sidx];

  const dCnt = upperBoundEv(dels, t);
  const pCnt = pres.length ? upperBoundEv(pres, t) : 0;
  const soCnt = upperBoundNum(sos, t);
  let cpT = 0;
  let cpHand = sk.init_hand;
  if (dCnt > 0 && dels[dCnt - 1][0] >= cpT) {
    cpT = dels[dCnt - 1][0];
    cpHand = dels[dCnt - 1][2];
  }
  if (pCnt > 0 && pres[pCnt - 1][0] >= cpT) {
    cpT = pres[pCnt - 1][0];
    cpHand = pres[pCnt - 1][1];
  }
  if (soCnt > 0 && sos[soCnt - 1] >= cpT) {
    cpT = sos[soCnt - 1];
    cpHand = 0;
  }
  const effCp = invIdx.lineWait ? Math.max(0, cpT - cumLineStopBefore(invIdx, sk.unit, cpT)) : cpT;
  const kCp = Math.floor((effCp + 1e-6) / taktS);
  const hand = Math.max(0, cpHand - Math.max(0, kNow - kCp) * sk.usage);
  const justDelivered = dCnt > 0 && (t - dels[dCnt - 1][0]) >= 0 && (t - dels[dCnt - 1][0]) <= 2.8;
  const recentStockout = soCnt > 0 && (t - sos[soCnt - 1]) >= 0 && (t - sos[soCnt - 1]) <= taktS;

  const ordCnt = upperBoundNum(ords, t);
  const onOrder = Math.max(0, ordCnt - dCnt);
  let assignedVehIdx = -1;
  let assignedVehId = null;
  let etaS = null;
  let lastOrderT = ordCnt > 0 ? ords[ordCnt - 1] : null;
  let dispT = null;
  let nextDelivT = null;
  let actualLtS = null;
  if (onOrder > 0) {
    const dpCnt = upperBoundEv(disps, t);
    if (dpCnt > 0) {
      const lastDp = disps[dpCnt - 1];
      // Ensure this dispatch is after the previous delivery (so it belongs to the active order)
      const prevDelT = dCnt > 0 ? dels[dCnt - 1][0] : -1;
      if (lastDp[0] >= prevDelT - 1e-3) {
        assignedVehIdx = lastDp[1];
        dispT = lastDp[0];
        const vObj = invIdx.vehicles[assignedVehIdx];
        if (vObj) assignedVehId = vObj.id;
      }
    }
    if (dCnt < dels.length) {
      nextDelivT = dels[dCnt][0];
      etaS = Math.max(0, Math.round(nextDelivT - t));
      if (lastOrderT !== null && nextDelivT >= lastOrderT) {
        actualLtS = Math.round(nextDelivT - lastOrderT);
      }
    }
  }
  const nextOrderT = ordCnt < ords.length ? ords[ordCnt] : null;
  const nextOrderDelivT = (nextOrderT !== null && ordCnt < dels.length) ? dels[ordCnt][0] : null;
  let status = 0; // 0=ok, 1=warn(<=ROP/ordering), 2=crit(stockout), 3=justDelivered
  if (hand <= 1e-6 || recentStockout) status = 2;
  else if (justDelivered) status = 3;
  else if (hand <= sk.rop + 1e-6 || onOrder > 0) status = 1;

  const minLeft = (hand / Math.max(1e-6, sk.usage)) * taktS / 60;
  const machinesToCall = hand > sk.rop + 1e-6 ? Math.ceil((hand - sk.rop) / Math.max(1e-6, sk.usage)) : 0;
  const minToCall = (machinesToCall * taktS) / 60;
  const isLeanSlow = sk.rop < sk.qty_box - 1e-3;
  return {
    sidx, sk, hand, boxes: hand / Math.max(1e-6, sk.qty_box),
    minLeft, machinesToCall, minToCall, isLeanSlow,
    onOrder, assignedVehIdx, assignedVehId, etaS,
    lastOrderT, dispT, nextDelivT, actualLtS,
    nextOrderT, nextOrderDelivT, status, justDelivered,
  };
}

function fmtBoxQty(boxes, isJaLang) {
  const unit = isJaLang ? '箱' : ' th';
  const sep = isJaLang ? '.' : ',';
  if (!Number.isFinite(boxes) || boxes <= 1e-6) return `0${unit}`;
  if (boxes >= 0.95 && Math.abs(boxes - Math.round(boxes)) < 0.025) {
    return `${Math.round(boxes)}${unit}`;
  }
  if (boxes < 0.1) {
    return `${boxes < 0.01 ? `<0${sep}01` : boxes.toFixed(2).replace('.', sep)}${unit}`;
  }
  return `${boxes.toFixed(1).replace('.', sep)}${unit}`;
}

function getInvSnapshot(sc, t) {
  if (!currentInvIdx) return null;
  const bucket = playing ? Math.floor(t / 2) : Math.floor(t * 2);
  const cacheKey = `${currentKey}|${playing ? 'p' : 's'}|${bucket}|${selectedStationKey || ''}`;
  if (cacheKey === lastInvSnapKey && lastInvSnap) return lastInvSnap;

  const stationStatus = {}; // stKey -> { status, worstSku, beams: [...] }
  const watchlist = [];
  let nWarn = 0, nCrit = 0;
  const n = currentInvIdx.skus.length;

  for (let i = 0; i < n; i++) {
    if (currentInvIdx.activeUnits && !currentInvIdx.activeUnits.has(currentInvIdx.skus[i].unit)) continue;
    const ev = evalSkuAt(currentInvIdx, i, t);
    const stKey = ev.sk.stKey;
    let cur = stationStatus[stKey];
    if (!cur) {
      cur = {
        status: 0, worst: ev, beams: [], alertCount: 0,
        ctuBoxes: 0, agvBoxes: 0, ammBoxes: 0,
        ctuOrd: 0, agvOrd: 0, ammOrd: 0,
        ctuSkusWithStock: 0, agvSkusWithStock: 0, ammSkusWithStock: 0,
      };
      stationStatus[stKey] = cur;
    }
    const bCnt = ev.hand > 1e-6 ? Math.ceil(ev.boxes - 1e-6) : 0;
    if (ev.sk.mode === 'CTU') {
      cur.ctuBoxes += bCnt;
      cur.ctuOrd += ev.onOrder;
      if (bCnt > 0) cur.ctuSkusWithStock++;
    } else if (ev.sk.mode === 'AGV') {
      cur.agvBoxes += bCnt;
      cur.agvOrd += ev.onOrder;
      if (bCnt > 0) cur.agvSkusWithStock++;
    } else {
      cur.ammBoxes += bCnt;
      cur.ammOrd += ev.onOrder;
      if (bCnt > 0) cur.ammSkusWithStock++;
    }
    if (ev.status === 2) nCrit++;
    else if (ev.status === 1) nWarn++;

    // Priority: crit (2) > justDelivered (3) if not crit > warn (1) > ok (0)
    const prio = s => (s === 2 ? 3 : s === 1 ? 2 : s === 3 ? 1 : 0);
    if (prio(ev.status) > prio(cur.status) || (prio(ev.status) === prio(cur.status) && ev.minLeft < cur.worst.minLeft)) {
      cur.status = ev.status;
      cur.worst = ev;
    }
    if (ev.status === 1 || ev.status === 2) {
      cur.alertCount++;
      if (ev.assignedVehId) {
        cur.beams.push({ sidx: i, part_no: ev.sk.part_no, mode: ev.sk.mode, vehId: ev.assignedVehId, etaS: ev.etaS, status: ev.status, minLeft: ev.minLeft });
      }
    }
    if (ev.status === 2 || ev.status === 1 || ev.minLeft < 28) {
      watchlist.push(ev);
    }
  }
  watchlist.sort((a, b) => {
    const pa = a.status === 2 ? 0 : a.status === 1 ? 1 : 2;
    const pb = b.status === 2 ? 0 : b.status === 1 ? 1 : 2;
    if (pa !== pb) return pa - pb;
    return a.minLeft - b.minLeft;
  });

  // Collect top active dispatch beams across the workshop (selected station always included)
  const allBeams = [];
  for (const [stKey, info] of Object.entries(stationStatus)) {
    for (const bm of info.beams) {
      allBeams.push({ stKey, ...bm, isSelected: stKey === selectedStationKey });
    }
  }
  allBeams.sort((a, b) => {
    if (a.isSelected !== b.isSelected) return a.isSelected ? -1 : 1;
    if (a.status !== b.status) return b.status - a.status;
    return a.minLeft - b.minLeft;
  });

  lastInvSnapKey = cacheKey;
  lastInvSnap = {
    stationStatus,
    watchlist: watchlist.slice(0, 8),
    topBeams: allBeams.slice(0, 14),
    nWarn,
    nCrit,
  };
  return lastInvSnap;
}

function samplePolyline(flatPts, frac) {
  const n = flatPts.length >> 1;
  if (n === 0) return [0, 0, 0];
  if (n === 1) return [flatPts[0], flatPts[1], 0];
  const f = Math.max(0, Math.min(1, frac));
  let total = 0;
  const lens = [];
  for (let i = 0; i < n - 1; i++) {
    const dx = flatPts[(i + 1) * 2] - flatPts[i * 2];
    const dz = flatPts[(i + 1) * 2 + 1] - flatPts[i * 2 + 1];
    const d = Math.hypot(dx, dz);
    lens.push(d);
    total += d;
  }
  if (total < 1e-4) return [flatPts[0], flatPts[1], 0];
  let target = f * total;
  for (let i = 0; i < lens.length; i++) {
    const d = lens[i];
    if (target <= d || i === lens.length - 1) {
      const r = d > 1e-4 ? target / d : 0;
      const x0 = flatPts[i * 2], z0 = flatPts[i * 2 + 1];
      const x1 = flatPts[(i + 1) * 2], z1 = flatPts[(i + 1) * 2 + 1];
      return [x0 + (x1 - x0) * r, z0 + (z1 - z0) * r, Math.atan2(x1 - x0, z1 - z0)];
    }
    target -= d;
  }
  return [flatPts[(n - 1) * 2], flatPts[(n - 1) * 2 + 1], 0];
}

function evalVehicleAt(v, t) {
  const seg = findSegmentAt(v.segs, t, v);
  if (!seg) {
    // Hold idle CTU/AGV/AMM at the exact depot bay where they last parked (zero teleport back to t=0 home)
    let hx = v.home[0], hz = v.home[1];
    if ((v.fleet === 'CTU' || v.fleet === 'AGV' || v.fleet === 'AMM') && v.segs.length > 0 && t >= v.segs[0][0]) {
      const ci = v._ci !== undefined ? v._ci : (v.segs.length - 1);
      const prevSeg = (ci >= 0 && ci < v.segs.length && v.segs[ci][1] <= t) ? v.segs[ci] : null;
      if (prevSeg && prevSeg[3].length >= 2) {
        hx = prevSeg[3][prevSeg[3].length - 2];
        hz = prevSeg[3][prevSeg[3].length - 1];
      }
    }
    // At home/depot bay: ACR B3 faces South (0) & B2 faces North (PI); CTU faces West (-PI/2); AGV faces East (+PI/2); AMM faces South (0)
    const homeYaw = v.fleet === 'ACR'
      ? (hz < 0 ? 0 : Math.PI)
      : (v.fleet === 'CTU' ? -Math.PI * 0.5 : (v.fleet === 'AGV' ? Math.PI * 0.5 : 0));
    return { x: hx, z: hz, yaw: homeYaw, stateIdx: 5, full: 0, empty: 0, note: 'Idle at home', segFrac: 0 };
  }
  const dur = Math.max(0.05, seg[1] - seg[0]);
  const segFrac = Math.max(0, Math.min(1, (t - seg[0]) / dur));
  let [x, z, yaw] = samplePolyline(seg[3], segFrac);
  // Preserve exact orthogonal heading during stationary LoadUnload / Blocked / Charging segments:
  //   - CTU at Point 1 (Cửa xuất CTU): strictly NORTH (yaw = PI) parallel to East conveyor so LEFT slider (+X local) faces Pt1 (-X West)!
  //   - Otherwise only inherit the previous moving segment if it ended at THIS same spot (< 0.85 m);
  //     if this stationary step starts a fresh trip at a new spot, look forward to the next moving segment!
  if (seg[3].length <= 2 && v._ci !== undefined) {
    if (v.fleet === 'CTU' && Math.abs(x - (-59.90)) < 0.85 && Math.abs(z - 4.0) < 0.85) {
      yaw = Math.PI;
    } else if (v.fleet === 'AMM' && Math.abs(x - (-53.70)) < 0.85 && Math.abs(z - 17.60) < 0.85) {
      // AMM docked at East lift portal of 7 m HAN_C棚: strictly NORTH so horizontal roller deck aligns West
      yaw = Math.PI;
    } else if (v.fleet === 'AMM' && Math.abs(x - (-56.00)) < 0.85 && Math.abs(z - 14.50) < 0.85) {
      // AMM picking along East face of the 4 parallel CELL-CON RACKs: strictly NORTH so 6-axis arm reaches West
      yaw = Math.PI;
    } else if (v.fleet === 'AMM' && Math.abs(x - (-49.50)) < 0.85 && Math.abs(z - 17.60) < 0.85) {
      // AMM charging at Green Circle A: strictly SOUTH along BA122..BA134 lane
      yaw = 0;
    } else if (v.fleet === 'AMM' && Math.abs(x - (-29.0)) < 0.85 && Math.abs(z - 2.35) < 0.85) {
      // AMM unloading empty Cellcon beside orange P/S sorter (空CELL-C分類位置 + Baffa): face WEST (-PI/2) toward sorter
      yaw = -Math.PI * 0.5;
    } else {
      let foundYaw = false;
      for (let pj = v._ci - 1; pj >= Math.max(0, v._ci - 4); pj--) {
        const pp = v.segs[pj][3];
        if (pp.length >= 4) {
          const ex = pp[pp.length - 2], ez = pp[pp.length - 1];
          if (Math.hypot(ex - x, ez - z) > 0.85) break;
          const dx = ex - pp[pp.length - 4];
          const dz = ez - pp[pp.length - 3];
          if (Math.abs(dx) + Math.abs(dz) > 0.05) {
            yaw = Math.atan2(dx, dz);
            foundYaw = true;
            break;
          }
        }
      }
      if (!foundYaw) {
        for (let nj = v._ci + 1; nj < Math.min(v.segs.length, v._ci + 5); nj++) {
          const np = v.segs[nj][3];
          if (np.length >= 4) {
            const sx = np[0], sz = np[1];
            if (Math.hypot(sx - x, sz - z) > 0.85) break;
            const dx = np[2] - sx;
            const dz = np[3] - sz;
            if (Math.abs(dx) + Math.abs(dz) > 0.05) {
              yaw = Math.atan2(dx, dz);
              break;
            }
          }
        }
      }
    }
  }
  return { x, z, yaw, stateIdx: seg[2], full: seg[4], empty: seg[5], note: noteText(seg[6]), seg, segFrac };
}

// Accessible tablist controller with arrow keys & beforematch support
function wireTablist(tablistEl, onSelect) {
  const tabs = Array.from(tablistEl.querySelectorAll('[role="tab"]'));
  function activate(tab, shouldFocus) {
    for (const t of tabs) {
      const sel = t === tab;
      t.setAttribute('aria-selected', sel ? 'true' : 'false');
      t.tabIndex = sel ? 0 : -1;
    }
    tab.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    if (shouldFocus) tab.focus();
    onSelect(tab.id);
  }
  tablistEl.addEventListener('click', e => {
    const btn = e.target.closest('[role="tab"]');
    if (btn && tablistEl.contains(btn)) activate(btn, false);
  });
  tablistEl.addEventListener('keydown', e => {
    const idx = tabs.indexOf(document.activeElement);
    if (idx < 0) return;
    let next = -1;
    if (e.key === 'ArrowRight') next = (idx + 1) % tabs.length;
    else if (e.key === 'ArrowLeft') next = (idx - 1 + tabs.length) % tabs.length;
    else if (e.key === 'Home') next = 0;
    else if (e.key === 'End') next = tabs.length - 1;
    if (next >= 0) {
      e.preventDefault();
      activate(tabs[next], true);
    }
  });
  return activate;
}

const panelSim = document.getElementById('panel-sim');
const panelWhatif = document.getElementById('panel-whatif');
const panelCountermeasures = document.getElementById('panel-countermeasures');
const panelAnalytics = document.getElementById('panel-analytics');
const panelIssues = document.getElementById('panel-issues');
const panelGuide = document.getElementById('panel-guide');
const view3d = document.getElementById('view-3d');
const view2d = document.getElementById('view-2d');
const camPresetsEl = document.getElementById('cam-presets');
const stageTipEl = document.getElementById('stage-tip');

const activateMainTab = wireTablist(document.getElementById('main-tablist'), id => {
  if (id === 'tab-whatif' || id === 'tab-countermeasures' || id === 'tab-analytics' || id === 'tab-issues' || id === 'tab-guide') {
    if (cleanViewMode) setCleanViewMode(false);
    if (typeof stopVideoTour === 'function' && videoTour.active) stopVideoTour();
    if (typeof stopFollowCam === 'function' && followCam.active) stopFollowCam();
    if (typeof hideDonutInspect === 'function') hideDonutInspect();
    activeView = id === 'tab-whatif' ? 'whatif'
      : (id === 'tab-countermeasures' ? 'countermeasures'
        : (id === 'tab-analytics' ? 'analytics'
          : (id === 'tab-issues' ? 'issues' : 'guide')));
    panelSim.setAttribute('hidden', 'until-found');
    panelWhatif.toggleAttribute('hidden', activeView !== 'whatif');
    if (activeView !== 'whatif') panelWhatif.setAttribute('hidden', 'until-found');
    if (panelCountermeasures) {
      panelCountermeasures.toggleAttribute('hidden', activeView !== 'countermeasures');
      if (activeView !== 'countermeasures') panelCountermeasures.setAttribute('hidden', 'until-found');
    }
    panelAnalytics.toggleAttribute('hidden', activeView !== 'analytics');
    if (activeView !== 'analytics') panelAnalytics.setAttribute('hidden', 'until-found');
    panelIssues.toggleAttribute('hidden', activeView !== 'issues');
    if (activeView !== 'issues') panelIssues.setAttribute('hidden', 'until-found');
    panelGuide.toggleAttribute('hidden', activeView !== 'guide');
    if (activeView !== 'guide') panelGuide.setAttribute('hidden', 'until-found');
    if (activeView === 'whatif') renderWhatIf();
    if (activeView === 'countermeasures' && typeof renderCountermeasures === 'function') renderCountermeasures();
    if (activeView === 'issues') renderIssues();
  } else {
    activeView = id === 'tab-3d' ? '3d' : '2d';
    panelWhatif.setAttribute('hidden', 'until-found');
    if (panelCountermeasures) panelCountermeasures.setAttribute('hidden', 'until-found');
    panelAnalytics.setAttribute('hidden', 'until-found');
    panelIssues.setAttribute('hidden', 'until-found');
    panelGuide.setAttribute('hidden', 'until-found');
    panelSim.removeAttribute('hidden');
    panelSim.setAttribute('aria-labelledby', id);
    view3d.classList.toggle('stage-hidden', activeView !== '3d');
    view2d.classList.toggle('stage-hidden', activeView !== '2d');
    document.getElementById('webgl-fallback').hidden = (activeView !== '3d' || threeOk);
    camPresetsEl.style.display = activeView === '3d' ? 'flex' : 'none';
    const alertToggleBtn = document.getElementById('btn-toggle-alerts');
    if (alertToggleBtn) alertToggleBtn.style.display = activeView === '3d' ? '' : 'none';
    if (typeof syncCleanViewBar === 'function') syncCleanViewBar();
    stageTipEl.textContent = activeView === '3d' ? tUI().tip3d : tUI().tip2d;
    if (whatIfDirty) {
      applyWhatIfToCurrentSim().then(() => {
        resizeAll();
        renderFrame(true);
      });
    } else {
      resizeAll();
      renderFrame(true);
    }
  }
});

panelWhatif.addEventListener('beforematch', () => activateMainTab(document.getElementById('tab-whatif'), false));
if (panelCountermeasures) panelCountermeasures.addEventListener('beforematch', () => activateMainTab(document.getElementById('tab-countermeasures'), false));
panelAnalytics.addEventListener('beforematch', () => activateMainTab(document.getElementById('tab-analytics'), false));
panelIssues.addEventListener('beforematch', () => activateMainTab(document.getElementById('tab-issues'), false));
panelGuide.addEventListener('beforematch', () => activateMainTab(document.getElementById('tab-guide'), false));
panelSim.addEventListener('beforematch', () => activateMainTab(document.getElementById('tab-2d'), false));
document.getElementById('btn-switch-2d').addEventListener('click', () => activateMainTab(document.getElementById('tab-2d'), false));

