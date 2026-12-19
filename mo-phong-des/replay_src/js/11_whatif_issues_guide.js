// ---------------------------------------------------------------------------
// Interactive What-If Fleet Simulator (100% In-Browser, Zero CLI for End Users)
// ---------------------------------------------------------------------------
const WHATIF_BOUNDS = {
  n_acr: { min: 2, max: 22, baseB: 14 },
  n_ctu: { min: 3, max: 35, baseB: 27 },
  n_agv: { min: 2, max: 25, baseB: 16 },
  n_amm: { min: 1, max: 4, baseB: 2 },
};

const WHATIF_PRESETS = {
  A: { key: '4line_lean', line_scope: '4line', line_wait_on_stockout: true, n_acr: 9, n_ctu: 25, n_agv: 15, n_amm: 2, inbound: 0, ctu_avail: 1.0, init_stock_mode: 'steady', rack_policy: 'flexible', pull_trigger_mode: 'box_place', amm_max_batch: 5, conv_s: 194 },
  B: { key: '4line_recommended', line_scope: '4line', line_wait_on_stockout: true, n_acr: 14, n_ctu: 27, n_agv: 16, n_amm: 2, inbound: 300, ctu_avail: 0.95, init_stock_mode: 'steady', rack_policy: 'flexible', pull_trigger_mode: 'box_place', amm_max_batch: 5, conv_s: 194 },
  C: { key: '4line_robust', line_scope: '4line', line_wait_on_stockout: true, n_acr: 18, n_ctu: 30, n_agv: 17, n_amm: 2, inbound: 516, ctu_avail: 0.90, init_stock_mode: 'steady', rack_policy: 'flexible', pull_trigger_mode: 'box_place', amm_max_batch: 5, conv_s: 194 },
  FUSER1: { key: 'fuser_only_lean', line_scope: 'fuser', line_wait_on_stockout: true, n_acr: 4, n_ctu: 6, n_agv: 4, n_amm: 1, inbound: 75, ctu_avail: 0.95, init_stock_mode: 'steady', rack_policy: 'flexible', pull_trigger_mode: 'box_place', amm_max_batch: 5, conv_s: 194 },
};

const whatIfState = {
  line_scope: '4line', line_wait_on_stockout: true,
  n_acr: 14, n_ctu: 27, n_agv: 16, n_amm: 2,
  inbound: 300, ctu_avail: 0.95, init_stock_mode: 'steady', rack_policy: 'flexible', pull_trigger_mode: 'box_place', amm_max_batch: 5, conv_s: 194,
  n_shifts: 1,
};

let whatIfDirty = false;
let browserSimBusy = false;
let browserSimSnapshot = null; // { sig, elapsed_s, summary, n_shifts }
let whatIfDebounceTimer = null;
let whatIfShellLang = '';

function whatIfSignature(st) {
  return [
    st.line_scope || '4line', st.line_wait_on_stockout !== false ? 1 : 0,
    st.n_acr, st.n_ctu, st.n_agv, st.n_amm,
    st.inbound, st.ctu_avail, st.init_stock_mode, st.rack_policy || 'flexible', st.pull_trigger_mode || 'box_place',
    st.amm_max_batch, st.conv_s, st.n_shifts,
  ].join('|');
}

function activeWhatIfPreset(st) {
  for (const [k, p] of Object.entries(WHATIF_PRESETS)) {
    if (
      (st.line_scope || '4line') === p.line_scope &&
      (st.line_wait_on_stockout !== false) === p.line_wait_on_stockout &&
      st.n_acr === p.n_acr && st.n_ctu === p.n_ctu && st.n_agv === p.n_agv && st.n_amm === p.n_amm &&
      st.inbound === p.inbound && Math.abs(st.ctu_avail - p.ctu_avail) < 0.001 &&
      st.init_stock_mode === p.init_stock_mode && (st.rack_policy || 'flexible') === p.rack_policy &&
      (st.pull_trigger_mode || 'box_place') === p.pull_trigger_mode &&
      st.amm_max_batch === p.amm_max_batch && Math.abs(st.conv_s - p.conv_s) < 0.5
    ) return k;
  }
  return '';
}

function collectReportRecords() {
  if (!DES_REPORT) return [];
  const out = [];
  const pushArr = arr => {
    if (!Array.isArray(arr)) return;
    for (const r of arr) {
      if (r && r.fleet && r.params && r.util_pct) out.push(r);
    }
  };
  pushArr(DES_REPORT.packages);
  if (DES_REPORT.grids) { for (const arr of Object.values(DES_REPORT.grids)) pushArr(arr); }
  if (DES_REPORT.sensitivity) { for (const arr of Object.values(DES_REPORT.sensitivity)) pushArr(arr); }
  return out;
}

function findExactDesRecord(st) {
  const recs = collectReportRecords();
  for (const r of recs) {
    const f = r.fleet, p = r.params;
    if (f.ACR !== st.n_acr || f.CTU !== st.n_ctu || f.AGV !== st.n_agv || f.AMM !== st.n_amm) continue;
    const inb = Number(p.inbound_boxes_shift || 0);
    const ctuA = Number(p.ctu_availability ?? 1.0);
    const initM = p.init_stock_mode || 'steady';
    const rackP = p.rack_policy || (p.rigid_buffers ? 'rigid_3_2' : 'flexible');
    const stRackP = st.rack_policy || 'flexible';
    const pullM = p.pull_trigger_mode || 'box_place';
    const stPullM = st.pull_trigger_mode || 'box_place';
    const ammB = Number(p.amm_max_batch ?? 5);
    const convS = Number(p.conv_total_s ?? 194);
    const convCap = Number(p.conv_out_capacity ?? 20);
    const pFuser = Boolean(p.fuser_only_short_return || (Array.isArray(p.active_units) && p.active_units.length === 1 && p.active_units[0] === 'FUSER'));
    const stFuser = (st.line_scope || '4line') === 'fuser';
    const pWait = Boolean(p.line_wait_on_stockout);
    const stWait = st.line_wait_on_stockout !== false;
    if (
      pFuser === stFuser && pWait === stWait &&
      !(Array.isArray(p.hot_sku_extra_boxes) && p.hot_sku_extra_boxes.length) && !p.agv_bypass_line_lock &&
      !(Array.isArray(p.morning_prestage_extra_boxes) && p.morning_prestage_extra_boxes.length) &&
      !(Array.isArray(p.fault_sku_delay_takts) && p.fault_sku_delay_takts.length) &&
      Math.abs(inb - st.inbound) <= 1.0 && Math.abs(ctuA - st.ctu_avail) <= 0.005 &&
      initM === st.init_stock_mode && rackP === stRackP && pullM === stPullM && ammB === st.amm_max_batch && Math.abs(convS - st.conv_s) <= 1.0 &&
      convCap === 20 && !p.acr_block_split &&
      Math.abs(Number(p.agv_xyz_dwell_s ?? 43) - 43) < 0.5 && Math.abs(Number(p.agv_rt_delta_m ?? 0)) < 0.5 &&
      Math.abs(Number(p.ctu_charge_s ?? 20) - 20) < 0.5 && p.ctu_use_excel_speed !== false &&
      Math.abs(Number(p.amm_wh_load_per_box_s ?? 35) - 35) < 0.5 && !p.amm_lid_per_stop && p.include_hancon_supply !== false
    ) return r;
  }
  return null;
}

function executeInBrowserSimNow() {
  if (!DES_TRACES || !DES_TRACES.sim_net || !DES_TRACES.sku_sim) return null;
  const sig = whatIfSignature(whatIfState);
  if (browserSimSnapshot && browserSimSnapshot.sig === sig && DES_TRACES.scenarios.custom_live) {
    return browserSimSnapshot;
  }
  const res = runBrowserDES(whatIfState);
  browserSimSnapshot = { sig, elapsed_s: res.elapsed_s, summary: res.summary, n_shifts: whatIfState.n_shifts };
  const tot = whatIfState.n_acr + whatIfState.n_ctu + whatIfState.n_agv + whatIfState.n_amm;
  const scopeVi = whatIfState.line_scope === 'fuser' ? '1 line FUSER · ' : '';
  const scopeJa = whatIfState.line_scope === 'fuser' ? 'FUSER単独・' : '';
  SCENARIO_LABELS.vi.custom_live = `Tùy chỉnh (${scopeVi}${tot} xe: ${whatIfState.n_acr} ACR · ${whatIfState.n_ctu} CTU · ${whatIfState.n_agv} AGV · ${whatIfState.n_amm} AMM)`;
  SCENARIO_LABELS.ja.custom_live = `カスタム構成（${scopeJa}${tot}台：ACR ${whatIfState.n_acr}・CTU ${whatIfState.n_ctu}・AGV ${whatIfState.n_agv}・AMM ${whatIfState.n_amm}）`;
  DES_TRACES.scenarios.custom_live = res.trace;
  if (!SCENARIO_KEYS.includes('custom_live')) SCENARIO_KEYS.unshift('custom_live');
  populateScenarioSelect();
  return browserSimSnapshot;
}

function scheduleAutoBrowserSim() {
  if (whatIfDebounceTimer) { clearTimeout(whatIfDebounceTimer); whatIfDebounceTimer = null; }
  if (findExactDesRecord(whatIfState)) return;
  if (browserSimSnapshot && browserSimSnapshot.sig === whatIfSignature(whatIfState)) return;
  whatIfDebounceTimer = setTimeout(() => {
    whatIfDebounceTimer = null;
    if (findExactDesRecord(whatIfState)) return;
    browserSimBusy = true;
    updateWhatIfView();
    requestAnimationFrame(() => {
      try {
        executeInBrowserSimNow();
      } finally {
        browserSimBusy = false;
        updateWhatIfView();
      }
    });
  }, 260);
}

async function applyWhatIfToCurrentSim() {
  if (whatIfDebounceTimer) { clearTimeout(whatIfDebounceTimer); whatIfDebounceTimer = null; }
  whatIfDirty = false;
  const presetKey = activeWhatIfPreset(whatIfState);
  if (presetKey && WHATIF_PRESETS[presetKey] && (WHATIF_PRESETS[presetKey].key in DES_SCENARIO_GZ_B64)) {
    await loadScenario(WHATIF_PRESETS[presetKey].key);
    return;
  }
  // Exact match for Day-1 init0/init1, Fast-11 rack policies, or Hanazaki pull trigger variants on Phương án B (59 xe)
  const rp = whatIfState.rack_policy || 'flexible';
  const pm = whatIfState.pull_trigger_mode || 'box_place';
  if (whatIfState.n_acr === 14 && whatIfState.n_ctu === 27 && whatIfState.n_agv === 16 && whatIfState.n_amm === 2 && whatIfState.inbound === 300 && Math.abs(whatIfState.ctu_avail - 0.95) < 0.001 && whatIfState.amm_max_batch === 5 && whatIfState.conv_s === 194) {
    if (pm === 'box_place' && rp === 'flexible' && whatIfState.init_stock_mode === 'zero' && ('4line_rec_init0' in DES_SCENARIO_GZ_B64)) { await loadScenario('4line_rec_init0'); return; }
    if (pm === 'box_place' && rp === 'flexible' && whatIfState.init_stock_mode === 'one_box' && ('4line_rec_init1' in DES_SCENARIO_GZ_B64)) { await loadScenario('4line_rec_init1'); return; }
    if (pm === 'box_place' && whatIfState.init_stock_mode === 'steady' && rp === 'three_tier_only' && whatIfState.n_shifts === 1) { await loadScenario('fast11_three_tier'); return; }
    if (pm === 'box_place' && whatIfState.init_stock_mode === 'steady' && rp === 'rigid_3_2' && whatIfState.n_shifts === 1) { await loadScenario('fast11_rigid'); return; }
    if (pm === 'box_place_1box' && whatIfState.init_stock_mode === 'steady' && rp === 'flexible' && whatIfState.n_shifts === 1) { await loadScenario('pull_box_place_1box'); return; }
    if (pm === 'legacy_piece' && whatIfState.init_stock_mode === 'steady' && rp === 'flexible' && whatIfState.n_shifts === 1) { await loadScenario('pull_legacy_piece'); return; }
  }
  executeInBrowserSimNow();
  if (DES_TRACES.scenarios.custom_live) {
    await loadScenario('custom_live');
  }
}

async function openWhatIfInView(targetView) {
  browserSimBusy = true;
  updateWhatIfView();
  await new Promise(r => requestAnimationFrame(r));
  try {
    await applyWhatIfToCurrentSim();
  } finally {
    browserSimBusy = false;
  }
  activateMainTab(document.getElementById(targetView === '2d' ? 'tab-2d' : 'tab-3d'), false);
}

function evaluateWhatIf(st) {
  const sig = whatIfSignature(st);
  if (browserSimSnapshot && browserSimSnapshot.sig === sig && browserSimSnapshot.summary) {
    const s = browserSimSnapshot.summary;
    const stMean = Number(s.stops ? s.stops.mean_total : 0);
    const maxU = Math.max(s.util_pct.ACR, s.util_pct.CTU, s.util_pct.AGV, s.util_pct.AMM);
    const severity = stMean > 0.01 ? 'crit' : ((maxU > 80.5 || st.n_amm < 2) ? 'warn' : 'ok');
    return {
      source: 'live',
      elapsed_s: browserSimSnapshot.elapsed_s,
      n_shifts: browserSimSnapshot.n_shifts,
      util: { ...s.util_pct },
      blocked: {
        ACR: Number((s.states_pct && s.states_pct.ACR && s.states_pct.ACR.Blocked) || 0),
        CTU: Number((s.states_pct && s.states_pct.CTU && s.states_pct.CTU.Blocked) || 0),
        AGV: Number((s.states_pct && s.states_pct.AGV && s.states_pct.AGV.Blocked) || 0),
        AMM: Number((s.states_pct && s.states_pct.AMM && s.states_pct.AMM.Blocked) || 0),
      },
      stops_mean: stMean,
      stops_seeds: s.stops ? `${s.stops.seeds_with_stop}/${s.stops.n_seeds}` : '0/1',
      delivery_time_min: s.delivery_time_min || null,
      line_production: s.line_production || null,
      door_h: Number(s.doorway ? s.doorway.passages_per_h : 203.6),
      door_peak: Number(s.doorway ? s.doorway.peak_passages_per_h : 230),
      agv_usd: st.n_agv * 8857,
      severity,
    };
  }

  const exact = findExactDesRecord(st);
  if (exact) {
    const stMean = Number(exact.stops ? exact.stops.mean_total : 0);
    const maxU = Math.max(exact.util_pct.ACR, exact.util_pct.CTU, exact.util_pct.AGV, exact.util_pct.AMM);
    const severity = stMean > 0.01 ? 'crit' : ((maxU > 80.5 || st.n_amm < 2) ? 'warn' : 'ok');
    return {
      source: 'exact',
      util: { ...exact.util_pct },
      blocked: {
        ACR: Number((exact.states_pct && exact.states_pct.ACR && exact.states_pct.ACR.Blocked) || 0),
        CTU: Number((exact.states_pct && exact.states_pct.CTU && exact.states_pct.CTU.Blocked) || 0),
        AGV: Number((exact.states_pct && exact.states_pct.AGV && exact.states_pct.AGV.Blocked) || 0),
        AMM: Number((exact.states_pct && exact.states_pct.AMM && exact.states_pct.AMM.Blocked) || 0),
      },
      stops_mean: stMean,
      stops_seeds: exact.stops ? `${exact.stops.seeds_with_stop}/${exact.stops.n_seeds}` : '0/5',
      delivery_time_min: exact.delivery_time_min || null,
      line_production: exact.line_production || null,
      door_h: Number(exact.doorway ? exact.doorway.passages_per_h : 203.6),
      door_peak: Number(exact.doorway ? exact.doorway.peak_passages_per_h : 230),
      agv_usd: st.n_agv * 8857,
      severity,
    };
  }

  // Instant 0 ms preview while dragging sliders (replaced automatically by real in-browser DES after 260 ms)
  const initAcrBump = st.init_stock_mode === 'zero' ? 11.7 : (st.init_stock_mode === 'one_box' ? 1.2 : 0);
  const initCtuBump = st.init_stock_mode === 'zero' ? 5.6 : (st.init_stock_mode === 'one_box' ? 3.1 : 0);
  const initAgvBump = st.init_stock_mode === 'zero' ? 7.6 : (st.init_stock_mode === 'one_box' ? 4.7 : 0);
  const initAmmBump = st.init_stock_mode === 'zero' ? 19.7 : (st.init_stock_mode === 'one_box' ? 7.0 : 0);
  const avail = Math.max(0.25, st.ctu_avail);
  const ctuFail = Math.max(0, 1.0 - avail);
  const uAcr = Math.min(99.8, ((652.5 + 1.243 * st.inbound) / st.n_acr) + initAcrBump);
  const uCtu = Math.min(99.5, (((1982.0 / avail) + ctuFail * 780.0 + (st.conv_s < 150 ? -10 : 0)) / st.n_ctu) + initCtuBump);
  const uAgv = Math.min(99.5, (((1132.0 * (st.n_agv < 14 ? 0.96 : 1.0)) + ctuFail * 780.0) / st.n_agv) + initAgvBump);
  const uAmm = Math.min(99.5, (((st.amm_max_batch <= 5 ? 48.3 : 42.6) + ctuFail * 42.0) / st.n_amm) + initAmmBump);
  const ctuEff = st.n_ctu * avail;
  let estStop = 0, severity = 'ok';
  if (st.init_stock_mode === 'zero') { estStop = 50000; severity = 'crit'; }
  else if (st.init_stock_mode === 'one_box') { estStop = 3200; severity = 'crit'; }
  else if ((st.rack_policy || 'flexible') === 'rigid_3_2') { estStop = 396; severity = 'crit'; }
  else if (avail < 0.5 || uAcr >= 92 || uCtu >= 91 || ctuEff < 22.0 || uAgv >= 92) {
    estStop = Math.max(1, Math.round((Math.max(uAcr, uCtu, uAgv) - 88) * 3)); severity = 'crit';
  } else if (uAcr > 80.5 || uCtu > 80.5 || uAgv > 80.5 || st.n_amm < 2) { severity = 'warn'; }
  return {
    source: 'estimate',
    util: { ACR: Number(uAcr.toFixed(1)), CTU: Number(uCtu.toFixed(1)), AGV: Number(uAgv.toFixed(1)), AMM: Number(uAmm.toFixed(1)) },
    blocked: {
      ACR: Number((st.inbound >= 450 ? 1.2 : 0.6).toFixed(1)),
      CTU: Number(Math.min(45, Math.max(14, 17.5 + ctuFail * 70 + Math.max(0, st.n_ctu - 25) * 0.25)).toFixed(1)),
      AGV: Number(Math.min(35, Math.max(10, 12.5 + ctuFail * 40)).toFixed(1)),
      AMM: Number((1.5 + ctuFail * 15).toFixed(1)),
    },
    stops_mean: estStop,
    stops_seeds: null,
    door_h: Number((203.6 + (st.n_ctu - 27) * 0.08).toFixed(1)),
    door_peak: Math.round(230 + (st.n_ctu - 27) * 0.5),
    agv_usd: st.n_agv * 8857,
    severity,
  };
}

function buildWhatIfNotes(st, ev, isJa) {
  const notes = [];
  const u = ev.util;
  const tot = st.n_acr + st.n_ctu + st.n_agv + st.n_amm;
  const dTot = tot - 59;

  if (st.init_stock_mode === 'zero') {
    notes.push(isJa
      ? '1日目初期在庫 = 0：07:45に488品番すべてが空のため、全4ラインの準備完了まで数時間かかり1日目に大量の欠品が発生します（2～5日目は回復）。'
      : 'Đầu Ngày 1 = 0 (trống 488 mã): đội xe phải chạy đợt đầu từ 07:45, dây chuyền bị chờ khởi động và thiếu hàng nặng trong Ngày 1 (từ Ngày 2–5 sẽ ổn định lại).');
  } else if (st.init_stock_mode === 'one_box') {
    notes.push(isJa
      ? '1日目初期在庫 = 各1箱：07:45に即稼働できますが、消費の速い品番は2箱目到着前に1日目に欠品します。稼働前に発注点以上を配置してください。'
      : 'Đầu Ngày 1 = sẵn 1 thùng/mã: dây chuyền chạy ngay 07:45 nhưng các mã tiêu thụ nhanh vẫn cạn trước khi thùng thứ 2 kịp về. Nên bố trí đủ tồn ban đầu trước 07:45.');
  }

  if (u.ACR > 80.5) {
    notes.push(isJa
      ? `ACR（${st.n_acr}台・稼働率 ${u.ACR}%）：安全目安80%を超えています（入庫 ${st.inbound}箱/日）。出庫優先の裏で入庫滞留やオリコン出庫遅延が起きやすくなります。`
      : `ACR (${st.n_acr} xe, tải ${u.ACR}%): đã vượt ngưỡng an toàn 80% khi nhập kho ${st.inbound} th/ngày → dễ ùn hàng nhập hoặc chậm đẩy thùng Oricon ra băng tải.`);
  } else if (u.ACR < 60 && st.n_acr > 9) {
    notes.push(isJa
      ? `ACR（${st.n_acr}台・稼働率約${u.ACR}%）：余裕が大きい構成です。入庫量が少ない場合は台数を減らして投資を抑えられます。`
      : `ACR (${st.n_acr} xe, tải ~${u.ACR}%): còn rất dư công suất so với mức nhập ${st.inbound} th/ngày — có thể giảm bớt ACR nếu chưa nhập hàng chung ca.`);
  }

  if (st.ctu_avail < 0.5) {
    notes.push(isJa
      ? `CTU稼働率 ${Math.round(st.ctu_avail * 1000) / 10}%（試運転水準）：小停止が多発し、台数を増やしても1車線通路の渋滞でライン停止を避けられません。まずCTU本体の安定化が最優先です。`
      : `Độ ổn định CTU ${Math.round(st.ctu_avail * 1000) / 10}% (mức chạy thử 3/11 OK): lỗi liên tục gây tắc hành lang 1 làn — tăng thêm xe cũng không hết dừng line, phải ưu tiên xử lý lỗi CTU trước.`);
  } else if (u.CTU > 80.5) {
    notes.push(isJa
      ? `CTU（${st.n_ctu}台・稼働率 ${u.CTU}%）：安全目安80%を超えています。最もライン停止に直結する車種のため、渋滞や小停止が重なると FUSER・DLP で欠品リスクが高まります。`
      : `CTU (${st.n_ctu} xe, tải ${u.CTU}%): đã vượt ngưỡng an toàn 80%. Đây là đội xe dễ gây dừng line nhất — khi kẹt hành lang hoặc lỗi nhỏ trùng nhau, FUSER/DLP có nguy cơ thiếu thùng Oricon.`);
  } else if (st.n_ctu >= 31) {
    notes.push(isJa
      ? `CTU ${st.n_ctu}台：供給余裕は十分ですが、1車線追越不可通路のため台数を増やし過ぎると待機・渋滞比率がわずかに上がります。`
      : `CTU ${st.n_ctu} xe: rất dư tải nhưng trên đường 1 làn không vượt, thêm quá nhiều xe sẽ làm tăng nhẹ tỷ lệ chờ nối đuôi ở cửa cuốn và hành lang giữa.`);
  }

  if (u.AGV > 80.5) {
    notes.push(isJa
      ? `AGV（${st.n_agv}台・稼働率 ${u.AGV}%）：安全目安80%を超えています。同一系統・別工程のみ即時混載（100/200/300秒、300秒待ちなし）と100秒/箱の荷役が重なり、非オリコン品番の補充が遅れやすくなります。`
      : `AGV (${st.n_agv} xe, tải ${u.AGV}%): đã vượt ngưỡng an toàn 80% khi gom tức thời cùng 1 nhánh (≤3 thùng khác công đoạn, 100/200/300 s không chờ 300 s) và cấp+thu vỏ 100 s/thùng.`);
  }

  if (st.n_amm === 1) {
    notes.push(isJa
      ? `AMM 1台（稼働率約${u.AMM}%）：通常稼働は可能ですが予備機がなく、メンテナンスや異常時に4ラインのセルコン供給が止まるリスクがあります（推奨は2台）。`
      : `AMM 1 xe (tải ~${u.AMM}%): đủ chạy bình thường nhưng không có xe dự phòng khi sạc lâu, bảo trì hoặc lỗi tay gắp (đề xuất dùng 2 xe).`);
  }

  if (!notes.length) {
    notes.push(isJa
      ? `全4車種の稼働率が安全目安（80%以下）に収まり、共用シャッター通過も約 ${ev.door_h}回/h と安定しています（推奨案B 59台との差：${dTot >= 0 ? '+' : ''}${dTot}台）。`
      : `Cả 4 đội xe đều nằm trong vùng tải an toàn (≤80%), cửa cuốn ổn định ~${ev.door_h} lượt/giờ và không có nguy cơ dừng line (chênh ${dTot >= 0 ? '+' : ''}${dTot} xe so với Phương án B).`);
  }
  return notes;
}

function buildWhatIfShell() {
  const el = document.getElementById('whatif-inner');
  if (!el) return;
  const isJa = currentLang === 'ja';
  whatIfShellLang = currentLang;

  const presets = isJa
    ? [
        { key: 'A', title: '案A（出庫のみ・最小構成）', tot: '51台', fleet: 'ACR 9 · CTU 25 · AGV 15 · AMM 2', desc: '入庫は別直で実施、CTU稼働率100%（不具合ゼロ）の最小構成。' },
        { key: 'B', title: '案B（推奨・標準構成）', tot: '59台', fleet: 'ACR 14 · CTU 27 · AGV 16 · AMM 2', desc: '実運用標準：入庫 300箱/日 をACR共用、CTU稼働率95%。' },
        { key: 'C', title: '案C（高余裕・1:1入出庫）', tot: '67台', fleet: 'ACR 18 · CTU 30 · AGV 17 · AMM 2', desc: '入庫 516箱/日（2ピーク）、CTU稼働率90%、AMM 5個/回。' },
        { key: 'FUSER1', title: 'FUSER 1ライン検証', tot: '15台', fleet: 'ACR 4 · CTU 6 · AGV 4 · AMM 1', desc: 'FUSER単独（帰還レーンX=59.2m短縮・入庫75箱/日・CTU 95%）。' },
      ]
    : [
        { key: 'A', title: 'Phương án A (Chỉ xuất hàng)', tot: '51 xe', fleet: '9 ACR · 25 CTU · 15 AGV · 2 AMM', desc: 'Nhập kho thực hiện riêng ngoài giờ SX, giả định CTU 100% không lỗi.' },
        { key: 'B', title: 'Phương án B (Đề xuất thực tế)', tot: '59 xe', fleet: '14 ACR · 27 CTU · 16 AGV · 2 AMM', desc: 'Khuyên dùng: ACR vừa xuất vừa nhập 300 th/ngày, CTU ổn định 95%.' },
        { key: 'C', title: 'Phương án C (Dự phòng cao)', tot: '67 xe', fleet: '18 ACR · 30 CTU · 17 AGV · 2 AMM', desc: 'Nhập cân bằng 516 th/ngày (2 khung cao điểm), CTU 90%, AMM 5 hộp.' },
        { key: 'FUSER1', title: 'Chỉ 1 Line FUSER', tot: '15 xe', fleet: '4 ACR · 6 CTU · 4 AGV · 1 AMM', desc: 'Kiểm chứng riêng FUSER (dịch vòng về sát FUSER X=59,2 m · nhập 75 th).' },
      ];

  const fleetMeta = isJa
    ? [
        { key: 'n_acr', name: 'ACR', role: 'AMS倉庫内の入出庫・Hancon補充（Block 2 & 3）' },
        { key: 'n_ctu', name: 'CTU', role: 'オリコン箱を1対1で4ラインへ供給・32番へ空箱返却（30 m/分）' },
        { key: 'n_agv', name: 'AGV', role: '非オリコン箱（25 m/分・同一系統/別工程のみ即時混載 100/200/300秒・供給回収100秒/箱）' },
        { key: 'n_amm', name: 'AMM', role: 'セルコン小物箱（25 m/分・同一系統のみ最大5個・127秒/個）' },
      ]
    : [
        { key: 'n_acr', name: 'ACR', role: 'Lấy & cất thùng trong kho AMS (Block 2 & 3) + cấp vỏ Cellcon' },
        { key: 'n_ctu', name: 'CTU', role: 'Chở thùng Oricon 1 đổi 1 ra 4 line, trả vỏ điểm 32 (30 m/phút)' },
        { key: 'n_agv', name: 'AGV', role: 'Chở thùng ngoài Oricon (25 m/phút, gom tức thời cùng 1 nhánh ≤3 thùng trong 100/200/300 s, cấp thu 100 s/th)' },
        { key: 'n_amm', name: 'AMM', role: 'Chở hộp Cellcon từ 4 giá Cellcon (25 m/phút, chỉ gom cùng 1 nhánh ≤5 hộp, 127 s/hộp)' },
      ];

  const titleTxt = isJa
    ? '台数調整シミュレーター（1台ずつ変えてそのまま3D・2Dで確認）'
    : 'Thử chỉnh số xe (nhích từng xe rồi xem thẳng trên 3D & 2D)';
  const leadTxt = isJa
    ? '下の 案A・案B・案C を選ぶか − / ＋ で台数を変えると、ブラウザ内で自動的にシミュレーションを実行します。調整後、そのまま「3Dで見る」「2D平面図で見る」（または上部タブ）を押すと変更後の台数が即座に動きます。'
    : 'Chọn nhanh Phương án A / B / C hoặc bấm − / + để tăng giảm từng xe. Trình duyệt tự chạy mô phỏng thật ngay lập tức; chỉnh xong chỉ cần bấm “Xem trực tiếp trên 3D” / “Xem Sơ đồ 2D” (hoặc chuyển thẳng tab Xem 3D / Sơ đồ 2D phía trên) để xem đúng số xe vừa chọn chạy trên xưởng.';

  el.innerHTML = `
    <div class="card">
      <h2>${titleTxt}</h2>
      <p class="lead">${leadTxt}</p>
      <div class="whatif-presets" id="whatif-presets">
        ${presets.map(p => `
          <button type="button" class="whatif-preset-btn" data-preset="${p.key}">
            <div class="whatif-preset-head"><span>${p.title}</span><span class="pill pill-info">${p.tot}</span></div>
            <div class="whatif-preset-fleet">${p.fleet}</div>
            <div class="whatif-preset-desc">${p.desc}</div>
          </button>
        `).join('')}
      </div>
      <div class="whatif-grid">
        <div class="card" style="padding:12px;">
          <h2 style="font-size:14px;margin-block-end:8px;">${isJa ? '1. 車種別台数と条件を調整' : '1. Chỉnh số xe và điều kiện vận hành'}</h2>
          <div class="whatif-fleet-list">
            ${fleetMeta.map(fm => {
              const b = WHATIF_BOUNDS[fm.key];
              return `
                <div class="whatif-stepper-row">
                  <div class="whatif-stepper-top">
                    <div class="whatif-fleet-info">
                      <span class="whatif-fleet-name">${fm.name} <span class="whatif-delta" id="wi-delta-${fm.key}">= B</span></span>
                      <span class="whatif-fleet-role">${fm.role}</span>
                    </div>
                    <div class="whatif-stepper-ctrl">
                      <button type="button" class="whatif-step-btn" data-step-key="${fm.key}" data-step-dir="-1" aria-label="${fm.name} -1">−</button>
                      <span class="whatif-step-val" id="wi-val-${fm.key}">${whatIfState[fm.key]}</span>
                      <button type="button" class="whatif-step-btn" data-step-key="${fm.key}" data-step-dir="1" aria-label="${fm.name} +1">+</button>
                    </div>
                  </div>
                  <input type="range" class="whatif-slider" id="wi-rng-${fm.key}" data-rng-key="${fm.key}" min="${b.min}" max="${b.max}" step="1" value="${whatIfState[fm.key]}">
                </div>
              `;
            }).join('')}
          </div>

          <div class="whatif-cond-grid">
            <div class="whatif-field">
              <label for="wi-line-scope">${isJa ? '対象ライン範囲（帰還レーン連動）' : 'Phạm vi dây chuyền (tự dịch tuyến quay đầu)'}</label>
              <select id="wi-line-scope">
                <option value="4line">${isJa ? '4ライン全体（488品番 · 帰還 X=82.0m）' : 'Cả 4 line AMS (488 mã · vòng về X=82,0 m)'}</option>
                <option value="fuser">${isJa ? 'FUSER 1ライン検証（127品番 · 帰還 X=59.2m短縮）' : 'Chỉ 1 line FUSER (127 mã · vòng về sát FUSER X=59,2 m)'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="wi-line-wait">${isJa ? '欠品時のライン動作' : 'Chế độ dừng dây chuyền khi thiếu hàng'}</label>
              <select id="wi-line-wait">
                <option value="1">${isJa ? '実稼働連動（欠品したライン全体を停止・推奨）' : 'Dừng dây chuyền thật chờ hàng về (chuẩn)'}</option>
                <option value="0">${isJa ? '欠品回数カウントのみ（ライン非停止・旧対照）' : 'Chỉ đếm lượt thiếu (không dừng line · đối chiếu cũ)'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="wi-inbound">${isJa ? 'ACR共用 入庫量' : 'Nhập kho dùng chung ACR'}</label>
              <select id="wi-inbound">
                <option value="0">${isJa ? '0箱/日（別直入庫・案A）' : '0 th/ngày (nhập ngoài giờ SX · PA A)'}</option>
                <option value="75">${isJa ? '75箱/日（FUSER単独標準）' : '75 th/ngày (chuẩn riêng 1 line FUSER)'}</option>
                <option value="150">${isJa ? '150箱/日' : '150 th/ngày'}</option>
                <option value="300">${isJa ? '300箱/日（推奨・案B）' : '300 th/ngày (đề xuất · PA B)'}</option>
                <option value="516">${isJa ? '516箱/日（2ピーク・案C）' : '516 th/ngày (2 khung cao điểm · PA C)'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="wi-ctu-avail">${isJa ? 'CTU稼働率（安定性）' : 'Độ ổn định CTU'}</label>
              <select id="wi-ctu-avail">
                <option value="1">${isJa ? '100%（不具合なし・案A）' : '100% (không lỗi · PA A)'}</option>
                <option value="0.98">98%</option>
                <option value="0.95">${isJa ? '95%（推奨・案B）' : '95% (đề xuất · PA B)'}</option>
                <option value="0.9">${isJa ? '90%（高余裕・案C）' : '90% (dự phòng cao · PA C)'}</option>
                <option value="0.85">85%</option>
                <option value="0.273">${isJa ? '27.3%（試運転 3/11 OK）' : '27,3% (chạy thử 3/11 OK)'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="wi-init-stock">${isJa ? '1日目 初期在庫' : 'Tồn đầu Ngày 1 (T2)'}</label>
              <select id="wi-init-stock">
                <option value="steady">${isJa ? '安定在庫（発注点以上・標準）' : 'Đủ tồn ban đầu (chuẩn)'}</option>
                <option value="one_box">${isJa ? '各品番 1箱ずつ配置' : 'Sẵn 1 thùng / mã'}</option>
                <option value="zero">${isJa ? '0（488品番すべて空）' : 'Trống = 0 (488 mã)'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="wi-rack-policy">${isJa ? 'ライン棚配置（高消費品番）' : 'Bố trí giá tại line (nhóm mã nhanh)'}</label>
              <select id="wi-rack-policy">
                <option value="flexible">${isJa ? '直別実態に柔軟配置（1〜3段＋補助棚）' : 'Linh hoạt theo ngày (1–3 tầng + giá phụ)'}</option>
                <option value="three_tier_only">${isJa ? '後方3段棚のみ（CTU最大6箱・AGV最大5箱）' : 'Chỉ 1 giá 3 tầng (≤6 CTU / ≤5 AGV)'}</option>
                <option value="rigid_3_2">${isJa ? '旧固定仮定（CTU 3箱・AGV 2箱）' : 'Giả định cứng cũ (≤3 CTU / ≤2 AGV)'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="wi-pull-mode">${isJa ? '工程払出トリガー方式（全3種）' : 'Cơ chế gọi hàng tại công đoạn (cả 3 loại)'}</label>
              <select id="wi-pull-mode">
                <option value="box_place">${isJa ? '作業台配置トリガー＋高消費バッファ（確定仕様）' : 'Đặt thùng lên bàn = gọi hàng (+ đệm mã nhanh · chuẩn)'}</option>
                <option value="box_place_1box">${isJa ? '作業台配置トリガー・全品番1箱固定（バッファなし）' : 'Đặt thùng lên bàn — Ép chỉ 1 thùng/mã (không đệm)'}</option>
                <option value="legacy_piece">${isJa ? '旧方式（CTU端数個数トリガー）' : 'Cách cũ (CTU gọi theo pcs lẻ)'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="wi-amm-batch">${isJa ? 'AMM 1回最大積載数' : 'Số hộp Cellcon / chuyến AMM'}</label>
              <select id="wi-amm-batch">
                <option value="5">${isJa ? '最大5個（標準・案A/B/C）' : 'Tối đa 5 hộp (chuẩn · PA A/B/C)'}</option>
                <option value="6">${isJa ? '最大6個（対照・満杯積載）' : 'Tối đa 6 hộp (đối chiếu · đầy khay)'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="wi-conv-s">${isJa ? '出庫コンベア搬送時間' : 'Băng tải xuất kho AMS'}</label>
              <select id="wi-conv-s">
                <option value="194">${isJa ? '194秒（往復想定・標準）' : '194 s (đủ 2 lượt · chuẩn)'}</option>
                <option value="97">${isJa ? '97秒（片道のみ）' : '97 s (chỉ tính 1 chiều)'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="wi-nshifts">${isJa ? 'シミュレーション期間' : 'Thời gian chạy mô phỏng'}</label>
              <select id="wi-nshifts">
                <option value="1">${isJa ? '1日分（高速・約0.2秒）' : '1 ngày (siêu nhanh · ~0,2 giây)'}</option>
                <option value="5">${isJa ? '5日分（月～金フル・約1秒）' : '5 ngày (đủ T2–T6 · ~1 giây)'}</option>
              </select>
            </div>
          </div>

          <div class="whatif-live-box" id="wi-action-box"></div>
        </div>

        <div class="card" style="padding:12px;">
          <h2 style="font-size:14px;margin-block-end:8px;">${isJa ? '2. 変更結果のリアルタイム判定' : '2. Kết quả khi chọn cấu hình này'}</h2>
          <div id="wi-result-area"></div>
        </div>
      </div>
    </div>
  `;

  const onParamChanged = (fromSliderInput = false) => {
    whatIfDirty = true;
    updateWhatIfView();
    if (!fromSliderInput) scheduleAutoBrowserSim();
  };

  el.querySelectorAll('[data-preset]').forEach(btn => {
    btn.addEventListener('click', () => {
      const p = WHATIF_PRESETS[btn.dataset.preset];
      if (!p) return;
      whatIfState.line_scope = p.line_scope || '4line';
      whatIfState.line_wait_on_stockout = p.line_wait_on_stockout !== false;
      whatIfState.n_acr = p.n_acr;
      whatIfState.n_ctu = p.n_ctu;
      whatIfState.n_agv = p.n_agv;
      whatIfState.n_amm = p.n_amm;
      whatIfState.inbound = p.inbound;
      whatIfState.ctu_avail = p.ctu_avail;
      whatIfState.init_stock_mode = p.init_stock_mode;
      whatIfState.rack_policy = p.rack_policy || 'flexible';
      whatIfState.pull_trigger_mode = p.pull_trigger_mode || 'box_place';
      whatIfState.amm_max_batch = p.amm_max_batch;
      whatIfState.conv_s = p.conv_s;
      onParamChanged(false);
    });
  });

  el.querySelectorAll('[data-step-key]').forEach(btn => {
    btn.addEventListener('click', () => {
      const k = btn.dataset.stepKey;
      const dir = Number(btn.dataset.stepDir);
      const b = WHATIF_BOUNDS[k];
      whatIfState[k] = Math.max(b.min, Math.min(b.max, whatIfState[k] + dir));
      onParamChanged(false);
    });
  });

  el.querySelectorAll('[data-rng-key]').forEach(rng => {
    rng.addEventListener('input', () => {
      whatIfState[rng.dataset.rngKey] = Number(rng.value);
      onParamChanged(true);
    });
    rng.addEventListener('change', () => {
      whatIfState[rng.dataset.rngKey] = Number(rng.value);
      onParamChanged(false);
    });
  });

  const bindSel = (id, key, parseFn) => {
    const s = document.getElementById(id);
    if (!s) return;
    s.addEventListener('change', () => {
      whatIfState[key] = parseFn(s.value);
      onParamChanged(false);
    });
  };
  bindSel('wi-line-scope', 'line_scope', String);
  bindSel('wi-line-wait', 'line_wait_on_stockout', v => v === '1');
  bindSel('wi-inbound', 'inbound', Number);
  bindSel('wi-ctu-avail', 'ctu_avail', Number);
  bindSel('wi-init-stock', 'init_stock_mode', String);
  bindSel('wi-rack-policy', 'rack_policy', String);
  bindSel('wi-pull-mode', 'pull_trigger_mode', String);
  bindSel('wi-amm-batch', 'amm_max_batch', Number);
  bindSel('wi-conv-s', 'conv_s', Number);
  bindSel('wi-nshifts', 'n_shifts', Number);
}

function updateWhatIfView() {
  if (!DES_REPORT) return;
  if (whatIfShellLang !== currentLang) buildWhatIfShell();
  const isJa = currentLang === 'ja';
  const curPreset = activeWhatIfPreset(whatIfState);

  document.querySelectorAll('#whatif-presets [data-preset]').forEach(btn => {
    btn.classList.toggle('is-active', btn.dataset.preset === curPreset);
  });

  for (const [k, b] of Object.entries(WHATIF_BOUNDS)) {
    const v = whatIfState[k];
    const valEl = document.getElementById(`wi-val-${k}`);
    const rngEl = document.getElementById(`wi-rng-${k}`);
    const dEl = document.getElementById(`wi-delta-${k}`);
    if (valEl) valEl.textContent = String(v);
    if (rngEl && Number(rngEl.value) !== v) rngEl.value = String(v);
    if (dEl) {
      const d = v - b.baseB;
      dEl.textContent = d === 0 ? (isJa ? '= 案B' : '= PA B') : `${d > 0 ? '+' : ''}${d}`;
      dEl.className = 'whatif-delta' + (d > 0 ? ' is-up' : (d < 0 ? ' is-down' : ''));
    }
    const minusBtn = document.querySelector(`[data-step-key="${k}"][data-step-dir="-1"]`);
    const plusBtn = document.querySelector(`[data-step-key="${k}"][data-step-dir="1"]`);
    if (minusBtn) minusBtn.disabled = v <= b.min;
    if (plusBtn) plusBtn.disabled = v >= b.max;
  }

  const syncSel = (id, val) => { const s = document.getElementById(id); if (s) s.value = String(val); };
  syncSel('wi-line-scope', whatIfState.line_scope || '4line');
  syncSel('wi-line-wait', whatIfState.line_wait_on_stockout !== false ? '1' : '0');
  syncSel('wi-inbound', whatIfState.inbound);
  syncSel('wi-ctu-avail', whatIfState.ctu_avail);
  syncSel('wi-init-stock', whatIfState.init_stock_mode);
  syncSel('wi-rack-policy', whatIfState.rack_policy || 'flexible');
  syncSel('wi-pull-mode', whatIfState.pull_trigger_mode || 'box_place');
  syncSel('wi-amm-batch', whatIfState.amm_max_batch);
  syncSel('wi-conv-s', whatIfState.conv_s);
  syncSel('wi-nshifts', whatIfState.n_shifts);

  // Direct 1-click action bar (zero server/CLI!)
  const actBox = document.getElementById('wi-action-box');
  if (actBox) {
    const tot = whatIfState.n_acr + whatIfState.n_ctu + whatIfState.n_agv + whatIfState.n_amm;
    actBox.innerHTML = `
      <div class="whatif-live-actions">
        <button type="button" class="whatif-run-btn" id="btn-apply-3d" ${browserSimBusy ? 'disabled' : ''}>
          ${browserSimBusy
            ? (isJa ? '計算中...' : 'Đang mô phỏng...')
            : (isJa ? `この構成（${tot}台）を3Dで見る` : `Xem trực tiếp trên 3D (${tot} xe)`)}
        </button>
        <button type="button" class="chip-btn" id="btn-apply-2d" ${browserSimBusy ? 'disabled' : ''}>
          ${isJa ? '2D平面図で見る' : 'Xem trên Sơ đồ 2D'}
        </button>
      </div>
      <div class="table-note" style="margin:0;">
        ${isJa
          ? '※ 調整後に上部の「3D表示」「2D平面図」タブを直接押しても、そのまま変更後の台数が反映されます。'
          : '※ Sau khi chỉnh, bạn cũng có thể bấm thẳng tab “Xem 3D” hoặc “Sơ đồ 2D” phía trên — hệ thống sẽ tự áp dụng đúng số xe này.'}
      </div>
    `;
    const b3 = document.getElementById('btn-apply-3d');
    if (b3) b3.addEventListener('click', () => openWhatIfInView('3d'));
    const b2 = document.getElementById('btn-apply-2d');
    if (b2) b2.addEventListener('click', () => openWhatIfInView('2d'));
  }

  // Result panel
  const resArea = document.getElementById('wi-result-area');
  if (!resArea) return;
  const ev = evaluateWhatIf(whatIfState);
  const tot = whatIfState.n_acr + whatIfState.n_ctu + whatIfState.n_agv + whatIfState.n_amm;
  const dTot = tot - 59;
  const dUsd = ev.agv_usd - (16 * 8857);

  const srcBadge = browserSimBusy
    ? (isJa ? 'シミュレーション計算中...' : 'Đang chạy mô phỏng...')
    : ev.source === 'live'
      ? (isJa ? `実シミュレーション結果（${ev.elapsed_s}秒・${ev.n_shifts}日分）` : `Mô phỏng thật ngay trên trình duyệt (${ev.elapsed_s} giây · ${ev.n_shifts} ngày)`)
      : ev.source === 'exact'
        ? (isJa ? '事前計算済み 実シミュレーション値（5日×5試行）' : 'Kết quả mô phỏng chuẩn (5 ngày × 5 lượt)')
        : (isJa ? '即時プレビュー（まもなく実計算）' : 'Xem nhanh (đang tính mô phỏng thật...)');

  const verdictTitle = ev.severity === 'ok'
    ? (isJa ? `安全域：ライン停止なし（合計 ${tot}台）` : `An toàn — Không dừng line (Tổng ${tot} xe)`)
    : ev.severity === 'warn'
      ? (isJa ? `注意域：負荷80%超または予備なし（合計 ${tot}台）` : `Sát ngưỡng — Tải vượt 80% hoặc thiếu dự phòng (Tổng ${tot} xe)`)
      : (isJa ? `警告：ライン停止・過負荷のリスク高（合計 ${tot}台）` : `Nguy cơ cao — Dễ dừng line / quá tải (Tổng ${tot} xe)`);

  const stopDisplay = ev.source === 'estimate'
    ? (ev.stops_mean > 0 ? (isJa ? '停止リスク高' : 'Có nguy cơ dừng') : (isJa ? '停止なし見込み' : 'Dự kiến 0 lần dừng'))
    : (ev.stops_mean <= 0.01 ? (isJa ? '0回（停止なし）' : 'Không dừng (0 lần)') : (isJa ? `${ev.stops_mean.toFixed(1)}回 (${ev.stops_seeds})` : `${ev.stops_mean.toFixed(1)} lần (${ev.stops_seeds} lượt)`));

  const barRows = [
    { f: 'ACR', n: whatIfState.n_acr, u: ev.util.ACR, blk: ev.blocked.ACR },
    { f: 'CTU', n: whatIfState.n_ctu, u: ev.util.CTU, blk: ev.blocked.CTU },
    { f: 'AGV', n: whatIfState.n_agv, u: ev.util.AGV, blk: ev.blocked.AGV },
    { f: 'AMM', n: whatIfState.n_amm, u: ev.util.AMM, blk: ev.blocked.AMM },
  ].map(row => {
    const cls = row.u > 90 ? 'is-crit' : (row.u > 80 ? 'is-warn' : 'is-ok');
    const blkTxt = isJa ? `待機・渋滞 約${row.blk.toFixed(1)}%` : `Chờ đường / lỗi ~${row.blk.toFixed(1)}%`;
    return `
      <div class="whatif-bar-row">
        <div class="whatif-bar-head">
          <span><strong>${row.f}</strong> (${row.n} ${isJa ? '台' : 'xe'}) <span style="color:var(--muted);font-size:11px;">· ${blkTxt}</span></span>
          <strong style="font-family:var(--font-mono);">${row.u.toFixed(1)}%</strong>
        </div>
        <div class="whatif-bar-track" title="${row.f}: ${row.u.toFixed(1)}%">
          <div class="whatif-bar-fill ${cls}" style="inline-size:${Math.min(100, Math.max(2, row.u)).toFixed(1)}%;"></div>
          <div class="whatif-bar-mark" title="${isJa ? '安全目安 80%' : 'Ngưỡng an toàn 80%'}"></div>
        </div>
      </div>
    `;
  }).join('');

  const notes = buildWhatIfNotes(whatIfState, ev, isJa);
  const deltaFleetTxt = [
    ['ACR', whatIfState.n_acr - 14],
    ['CTU', whatIfState.n_ctu - 27],
    ['AGV', whatIfState.n_agv - 16],
    ['AMM', whatIfState.n_amm - 2],
  ].filter(([, d]) => d !== 0).map(([f, d]) => `${d > 0 ? '+' : ''}${d} ${f}`).join(', ') || (isJa ? '案Bと同一' : 'Giống Phương án B');

  resArea.innerHTML = `
    <div class="whatif-verdict is-${ev.severity}">
      <div class="whatif-verdict-top">
        <span class="whatif-verdict-title">${verdictTitle}</span>
        <span class="whatif-source-pill">${srcBadge}</span>
      </div>
    </div>
    <div class="whatif-bars">${barRows}</div>
    <div class="table-note" style="margin-block-start:-6px;margin-block-end:10px;">
      ${isJa ? '※ 縦線は安全稼働率の目安 80% です（緑 ≤80%・橙 80～90%・赤 >90%）。' : '※ Vạch dọc là ngưỡng tải an toàn 80% (xanh ≤80%, cam 80–90%, đỏ >90%).'}
    </div>
    <div class="whatif-kpi-row">
      <div class="whatif-kpi-box">
        <div class="whatif-kpi-lbl">${isJa ? 'ライン停止判定' : 'Tình trạng dừng line'}</div>
        <div class="whatif-kpi-val">${stopDisplay}</div>
      </div>
      <div class="whatif-kpi-box">
        <div class="whatif-kpi-lbl">${isJa ? '共用シャッター（往復）' : 'Cửa cuốn chung (2 chiều)'}</div>
        <div class="whatif-kpi-val">${ev.door_h.toFixed(1)} ${isJa ? '回/h' : 'lượt/h'}</div>
      </div>
      <div class="whatif-kpi-box">
        <div class="whatif-kpi-lbl">${isJa ? '推奨 案B（59台）との差' : 'Chênh so với Phương án B (59 xe)'}</div>
        <div class="whatif-kpi-val">${dTot >= 0 ? '+' : ''}${dTot} ${isJa ? '台' : 'xe'} <span style="font-size:11px;font-weight:400;color:var(--muted);">(${deltaFleetTxt})</span></div>
      </div>
      <div class="whatif-kpi-box">
        <div class="whatif-kpi-lbl">${isJa ? 'AGV参考導入費（8,857 USD/台）' : 'Chi phí AGV mới tham khảo'}</div>
        <div class="whatif-kpi-val">${ev.agv_usd.toLocaleString('en-US')} USD <span style="font-size:11px;font-weight:400;color:var(--muted);">(${dUsd >= 0 ? '+' : ''}${dUsd.toLocaleString('en-US')})</span></div>
      </div>
    </div>
    ${ev.delivery_time_min ? `<div class="whatif-kpi-row" style="grid-template-columns:repeat(3,minmax(0,1fr));">${['CTU', 'AGV', 'AMM'].map(m => {
      const dm = ev.delivery_time_min[m];
      if (!dm) return '';
      const aStr = isJa ? Number(dm.lead_avg_min).toFixed(1) : Number(dm.lead_avg_min).toFixed(1).replace('.', ',');
      const pStr = isJa ? Number(dm.lead_p95_min).toFixed(1) : Number(dm.lead_p95_min).toFixed(1).replace('.', ',');
      return `<div class="whatif-kpi-box"><div class="whatif-kpi-lbl">${m} ${isJa ? '供給時間 (平均 / 95%)' : 'cấp phát (TB / 95%)'}</div><div class="whatif-kpi-val">${aStr} / ${pStr} ${isJa ? '分' : 'ph'}</div></div>`;
    }).join('')}</div>` : ''}
    ${ev.line_production ? `<div class="whatif-kpi-row">${['FUSER', 'CONVEYING ASSY', 'DLP', 'IMAGE'].filter(u => ev.line_production[u] && ev.line_production[u].active).map(u => {
      const lp = ev.line_production[u];
      const actStr = isJa ? Number(lp.actual_day_mean).toFixed(1) : Number(lp.actual_day_mean).toFixed(1).replace('.', ',');
      const stStr = isJa ? Number(lp.stoptime_min_day_mean).toFixed(1) : Number(lp.stoptime_min_day_mean).toFixed(1).replace('.', ',');
      return `<div class="whatif-kpi-box"><div class="whatif-kpi-lbl">Kanban ${escapeHtml(u)}</div><div class="whatif-kpi-val">${actStr} / 238 <span style="font-size:11px;font-weight:500;color:var(--muted);">(${isJa ? '停止 ' : 'dừng '}${stStr}${isJa ? '分/日' : ' ph/ngày'})</span></div></div>`;
    }).join('')}</div>` : ''}
    <div style="font-weight:700;font-size:12.5px;margin-block-end:6px;">${isJa ? 'この構成で起きること：' : 'Điều gì xảy ra với cấu hình này:'}</div>
    <ul class="whatif-notes">${notes.map(n => `<li>${escapeHtml(n)}</li>`).join('')}</ul>
  `;
}

function renderWhatIf() {
  if (!DES_REPORT) return;
  if (whatIfShellLang !== currentLang) buildWhatIfShell();
  updateWhatIfView();
}

let issuesGroupFilter = 'all';
let issuesFastModeFilter = 'all';
let issuesFastPlanMode = 'B'; // 'A' (PA A: CTU 100%, 9 ACR), 'B' (PA B: CTU 95%, 14 ACR), 'C' (PA C: CTU 90%, 18 ACR)
let issuesGlossaryOpen = false;
let issuesCheckedSet = new Set();
try {
  const rawChk = localStorage.getItem('ams_issues_checked_v1');
  if (rawChk) {
    const arr = JSON.parse(rawChk);
    if (Array.isArray(arr)) arr.forEach(x => issuesCheckedSet.add(String(x)));
  }
} catch (_err) { /* ignore storage errors */ }

function saveIssuesChecks() {
  try { localStorage.setItem('ams_issues_checked_v1', JSON.stringify(Array.from(issuesCheckedSet))); } catch (_err) { /* ignore */ }
}

function computeFastOverflowParts(planMode) {
  if (!DES_TRACES || !DES_TRACES.skus || !DES_TRACES.sku_sim) return [];
  const rawSkus = DES_TRACES.skus;
  const skuSim = DES_TRACES.sku_sim;
  const taktS = 115.0;
  const ctuSpeedMs = 30.0 / 60.0;
  const agvSpeedMs = 25.0 / 60.0;
  const pkgs = (DES_REPORT && DES_REPORT.packages) || [];
  const pkgKey = planMode === 'A' ? '4line_lean' : (planMode === 'C' ? '4line_robust' : '4line_recommended');
  const pkgObj = pkgs.find(p => p.key === pkgKey) || null;
  const mp = (pkgObj && pkgObj.params) || {};
  const fl = (pkgObj && pkgObj.fleet) || {};
  const ctuAvail = mp.ctu_availability !== undefined
    ? Number(mp.ctu_availability)
    : (planMode === 'A' ? 1.0 : (planMode === 'C' ? 0.90 : 0.95));
  const nAcrPlan = fl.ACR !== undefined
    ? Number(fl.ACR)
    : (planMode === 'A' ? 9 : (planMode === 'C' ? 18 : 14));
  const convS = mp.conv_total_s !== undefined ? Number(mp.conv_total_s) : 194.0;
  const agvWinS = mp.agv_batch_window_s !== undefined ? Number(mp.agv_batch_window_s) : 300.0;
  const stCounts = {};
  for (let i = 0; i < rawSkus.length; i++) {
    const k = `${rawSkus[i][2]}|${rawSkus[i][3]}`;
    stCounts[k] = (stCounts[k] || 0) + 1;
  }
  const out = [];
  for (let i = 0; i < rawSkus.length; i++) {
    const r = rawSkus[i];
    const sm = skuSim[i];
    const modeIdx = r[5];
    if (modeIdx !== 0 && modeIdx !== 1) continue;
    const partNo = r[0], partName = r[1], unit = r[2], std = r[3], usage = r[6], qtyBox = r[7];
    const goM = sm[0], backM = sm[1], procK = sm[2];
    const boxesShift = sm[4] !== undefined ? sm[4] : (238.0 * usage / Math.max(1e-6, qtyBox));
    const secPerBox = (qtyBox / Math.max(1e-6, usage)) * taktS;
    const stKey = `${unit}|${std}`;
    if (modeIdx === 0) {
      const goS = goM / ctuSpeedMs;
      const baseLt = 340.0 + convS + 13.0 + goS + 13.0;
      const threshLt = baseLt + 2.0 * taktS;
      const threshPcs = Math.max(usage, Math.ceil(threshLt / taktS) * usage);
      const maxB = threshPcs < qtyBox ? 1 : (Math.ceil(threshPcs / qtyBox) + 1);
      if (maxB > 1) {
        out.push({
          idx: i, mode: 'CTU', stdCap: 3, partNo, partName, unit, procK, std, stKey,
          sharedCodes: stCounts[stKey] || 1, usage, qtyBox, boxesShift, secPerBox,
          goM, backM, baseLt, threshLt, threshPcs, threshBoxes: Math.ceil(threshPcs / qtyBox - 1e-9),
          maxB, overBy: Math.max(0, maxB - 3),
        });
      }
    } else {
      const goS = Math.max(40.0, goM) / agvSpeedMs;
      const baseLt = agvWinS + goS + 100.0;
      const threshLt = baseLt + 2.0 * taktS;
      const threshPcs = Math.max(usage, Math.ceil(threshLt / taktS) * usage);
      const maxB = threshPcs < qtyBox ? 1 : (Math.ceil(threshPcs / qtyBox) + 1);
      if (maxB > 1) {
        out.push({
          idx: i, mode: 'AGV', stdCap: 2, partNo, partName, unit, procK, std, stKey,
          sharedCodes: stCounts[stKey] || 1, usage, qtyBox, boxesShift, secPerBox,
          goM, backM, baseLt, threshLt, threshPcs, threshBoxes: Math.ceil(threshPcs / qtyBox - 1e-9),
          maxB, overBy: Math.max(0, maxB - 2),
        });
      }
    }
  }
  out.sort((a, b) => (a.mode === b.mode ? (b.maxB - a.maxB || a.secPerBox - b.secPerBox || a.partNo.localeCompare(b.partNo)) : (a.mode === 'CTU' ? -1 : 1)));
  return out;
}

function renderIssues() {
  const el = document.getElementById('issues-inner');
  if (!el) return;
  const isJa = currentLang === 'ja';
  const fastA = computeFastOverflowParts('A');
  const fastB = computeFastOverflowParts('B');
  const fastC = computeFastOverflowParts('C');
  const allFast = issuesFastPlanMode === 'A' ? fastA : (issuesFastPlanMode === 'C' ? fastC : fastB);
  const ctuFastCnt = allFast.filter(x => x.mode === 'CTU').length;
  const agvFastCnt = allFast.filter(x => x.mode === 'AGV').length;
  const hotAuxCnt = allFast.filter(x => x.maxB > 3).length;
  const fit3tCnt = allFast.length - hotAuxCnt;
  const lean1BoxCnt = Math.max(0, ((DES_TRACES && DES_TRACES.skus) ? DES_TRACES.skus.length : 488) - allFast.length);
  const visibleFast = issuesFastModeFilter === 'all' ? allFast : allFast.filter(x => x.mode === issuesFastModeFilter);

  const fmt1 = v => isJa ? Number(v).toFixed(1) : Number(v).toFixed(1).replace('.', ',');
  const fmt2 = v => isJa ? Number(v).toFixed(2) : Number(v).toFixed(2).replace('.', ',');
  const fmtInt = v => Math.round(Number(v)).toLocaleString(isJa ? 'ja-JP' : 'vi-VN');

  // Pull live metrics directly from DES_REPORT so every issue card stays 100% synced after any DES rebuild
  const pkgs = (DES_REPORT && DES_REPORT.packages) || [];
  const pkgB = pkgs.find(p => p.key === '4line_recommended') || pkgs[3] || {};
  const sn = (DES_REPORT && DES_REPORT.sensitivity) || {};
  const q6List = sn.q6_fast11_racks || [];
  const q6Flex = q6List.find(r => r.key === 'fast11_flexible');
  const q6Three = q6List.find(r => r.key === 'fast11_three_tier');
  const q6Rigid = q6List.find(r => r.key === 'fast11_rigid');
  const sFlex = Number(q6Flex && q6Flex.stops ? q6Flex.stops.mean_total : 0);
  const sThree = Number(q6Three && q6Three.stops ? q6Three.stops.mean_total : 0);
  const sThreeSeeds = Number(q6Three && q6Three.stops ? q6Three.stops.seeds_with_stop : 0);
  const sThreeN = Number(q6Three && q6Three.stops ? q6Three.stops.n_seeds : 5);
  const sRigid = Number(q6Rigid && q6Rigid.stops ? q6Rigid.stops.mean_total : 239.6);
  const earlyRigidMin = q6Rigid && q6Rigid.stops && q6Rigid.stops.earliest_stop_s > 0
    ? (q6Rigid.stops.earliest_stop_s / 60).toFixed(1)
    : '11.5';

  const flB = pkgB.fleet || { ACR: 14, CTU: 27, AGV: 16, AMM: 2 };
  const totalVehB = Number(pkgB.total_vehicles || (flB.ACR + flB.CTU + flB.AGV + flB.AMM));
  const kbB = (pkgB.aux && pkgB.aux.key_buffers) || { '3V2L700140': 8, '3V2XC29011': 6, '3V2ND29010': 5, '3V2L712010': 4 };
  const bufTop1 = Number(kbB['3V2L700140'] || 8);
  const bufTop2 = Number(kbB['3V2XC29011'] || 6);
  const bufTop3 = Number(kbB['3V2ND29010'] || 5);
  const bufTop4 = Number(kbB['3V2L712010'] || 4);
  const ctuTripsH = Number((pkgB.trips_h && pkgB.trips_h.CTU) || 68.04);
  const ctuChg20Pct = (ctuTripsH * 20.0) / 36.0;
  const ctuChg30Pct = (ctuTripsH * 30.0) / 36.0;
  const ctuBlkPct = Number((pkgB.blocked_by_fleet && pkgB.blocked_by_fleet.CTU && pkgB.blocked_by_fleet.CTU.total_pct) || 22.19);
  const ctuBkDay = Number((pkgB.aux && pkgB.aux.ctu_breakdowns_per_shift) || 123.5);
  const ctuBkHour = ctuBkDay / 7.6028;
  const ctuBkEveryMin = ctuBkHour > 0 ? (60.0 / ctuBkHour) : 3.7;
  const q4List = sn.q4_ctu_availability || [];
  const q4_85 = q4List.find(r => r.params && Math.abs(Number(r.params.ctu_availability) - 0.85) < 0.01);
  const stops85 = Number(q4_85 && q4_85.stops ? q4_85.stops.mean_total : 376.0);
  const nCtu85 = Number((q4_85 && q4_85.fleet && q4_85.fleet.CTU) || 31);
  const doorAvg = Number((pkgB.doorway && pkgB.doorway.passages_per_h) || 207.8);
  const doorPeak = Number((pkgB.doorway && pkgB.doorway.peak_passages_per_h) || 238.2);
  const doorHeadway = Number((pkgB.doorway && pkgB.doorway.avg_headway_s) || 17.3);
  const doorDay = Math.round(doorAvg * 7.6028);
  const segB = pkgB.blocked_by_segment || {};
  const dlpBlkMin = Number((segB.LOWER_DLP && segB.LOWER_DLP.total_min_per_shift) || 849.5);
  const dlpBlkPct = Number((segB.LOWER_DLP && segB.LOWER_DLP.share_of_blocked_pct) || 21.2);
  const convBlkMin = Number((segB.UPPER_CONVEYING && segB.UPPER_CONVEYING.total_min_per_shift) || 571.9);
  const convBlkPct = Number((segB.UPPER_CONVEYING && segB.UPPER_CONVEYING.share_of_blocked_pct) || 14.3);
  const hanconDay = Number((pkgB.aux && pkgB.aux.hancon_supplied_per_shift) || 5.76);
  const agvBatchB = Number((pkgB.avg_batch && pkgB.avg_batch.AGV) || 2.07);
  const fastBCnt = fastB.length;
  const fastBCtuCnt = fastB.filter(x => x.mode === 'CTU').length;
  const fastBAgvCnt = fastB.filter(x => x.mode === 'AGV').length;
  const fastBHotCnt = fastB.filter(x => x.maxB > 3).length;
  const fastB3tCnt = fastBCnt - fastBHotCnt;
  const leanB1BoxCnt = Math.max(0, ((DES_TRACES && DES_TRACES.skus) ? DES_TRACES.skus.length : 488) - fastBCnt);

  const planNoteJa = issuesFastPlanMode === 'A' ? '稼働率100%' : (issuesFastPlanMode === 'C' ? 'CTU小停止(90%)' : 'CTU小停止(95%)');
  const planNoteVi = issuesFastPlanMode === 'A' ? 'CTU 100%' : (issuesFastPlanMode === 'C' ? 'dự phòng lỗi nhỏ CTU (90%)' : 'dự phòng lỗi nhỏ CTU (95%)');
  const fastRowsHtml = visibleFast.map((p, idx) => {
    const modeCls = p.mode === 'CTU' ? 'is-ctu' : 'is-agv';
    const overCls = p.overBy >= 4 ? '' : 'is-mid';
    const condHtml = p.mode === 'CTU'
      ? (p.baseLt > p.secPerBox
        ? (isJa
          ? `1箱届けて空箱1箱回収（30m/分・渋滞なし供給 ${fmt1(p.baseLt / 60)}分 > 1箱消費 ${fmt1(p.secPerBox / 60)}分）、コンベア194s・片道1車線・${planNoteJa}`
          : `Chở 1 thùng đầy đổi 1 vỏ rỗng (30 m/phút, đường thông ${fmt1(p.baseLt / 60)} ph > hết 1 thùng sau ${fmt1(p.secPerBox / 60)} ph), băng tải 194 s, đường 1 làn, ${planNoteVi}`)
        : (isJa
          ? `1箱届けて空箱1箱回収（30m/分・渋滞・余裕込 ${fmt1(p.threshLt / 60)}分 > 1箱消費 ${fmt1(p.secPerBox / 60)}分）、コンベア194s・片道1車線・${planNoteJa}`
          : `Chở 1 thùng đầy đổi 1 vỏ rỗng (30 m/phút, kèm kẹt & dự phòng ${fmt1(p.threshLt / 60)} ph > hết 1 thùng sau ${fmt1(p.secPerBox / 60)} ph), băng tải 194 s, đường 1 làn, ${planNoteVi}`))
      : (isJa
        ? `同一系統・別工程(${escapeHtml(p.procK)})のみ即時混載（100/200/300s・待ちゼロ・安全上限300s）・25m/分・供給回収100s/箱・1車線（余裕込 ${fmt1(p.threshLt / 60)}分）`
        : `Chỉ gom cùng 1 nhánh & khác công đoạn (${escapeHtml(p.procK)}), gom tức thời 100/200/300 s (không chờ 300 s, biên an toàn 300 s), 25 m/phút, cấp & thu vỏ 100 s/thùng, 1 làn (dự phòng ${fmt1(p.threshLt / 60)} ph)`);
    return `<tr>
      <td class="num-col">${idx + 1}</td>
      <td><span class="badge-mode ${modeCls}">${p.mode}</span></td>
      <th scope="row">
        <span class="fast-code">${escapeHtml(p.partNo)}</span>
        <span class="fast-name">${escapeHtml(p.partName)}</span>
      </th>
      <td>
        <b>${escapeHtml(p.unit)}</b> · ${escapeHtml(p.procK)} · <b>${escapeHtml(p.std)}</b>
        <span class="fast-sub">${isJa ? `同一STDに計 ${p.sharedCodes} 品番配置` : `Giá ${escapeHtml(p.std)} đang chứa chung ${p.sharedCodes} mã`}</span>
      </td>
      <td>
        <b>${fmtInt(p.qtyBox)}</b>${isJa ? ' 個/箱' : 'pcs/thùng'} · ${fmtInt(p.usage)}${isJa ? ' 個/台' : 'pcs/máy'}
        <span class="fast-sub"><b>${fmt1(p.boxesShift)}</b> ${isJa ? '箱/日' : 'th/ngày'} · <b>${fmt1(p.secPerBox / 60)} ${isJa ? '分/箱' : 'ph/thùng'}</b></span>
      </td>
      <td>
        ${isJa ? `往 ${fmt1(p.goM)}m / 復 ${fmt1(p.backM)}m` : `Đi ${fmt1(p.goM)} m / Về ${fmt1(p.backM)} m`}
        <span class="fast-sub">${isJa ? `渋滞なし ${fmt1(p.baseLt / 60)}分 · 余裕込 ${fmt1(p.threshLt / 60)}分` : `Đường thông ${fmt1(p.baseLt / 60)} ph · Dự phòng ${fmt1(p.threshLt / 60)} ph`}</span>
      </td>
      <td>
        <b>${isJa ? `推奨 ${p.maxB}箱` : `Cần ${p.maxB} thùng`}</b>
        <span class="badge-over ${p.maxB <= 3 ? 'is-ok' : (overCls || '')}">${p.maxB <= 3 ? (isJa ? '3段棚で可' : 'Vừa giá 3 tầng') : (isJa ? '3段＋補助棚' : 'Giá 3 tầng + phụ')}</span>
        <span class="fast-sub">${isJa ? `1箱基準比 +${p.maxB - 1} · 発注点 ≤ ${fmtInt(p.threshPcs)}個 (${p.threshBoxes}箱)` : `Nhiều hơn 1 th (+${p.maxB - 1}) · Gọi khi ≤ ${fmtInt(p.threshPcs)} pcs (${p.threshBoxes} th)`}</span>
      </td>
      <td>${condHtml}</td>
      <td><button type="button" class="btn-jump-3d" data-jump-st="${escapeHtml(p.stKey)}" data-jump-sku="${p.idx}">${isJa ? '3Dで確認' : 'Soi 3D'}</button></td>
    </tr>`;
  }).join('');

  const issueCards = isJa ? [
    {
      id: 'A1', group: 'A', sev: 'crit', sevTxt: '最優先',
      title: `A1. 超高速${fastBCnt}品番のライン棚配置（後方1〜3段棚での実運用検証）`,
      fact: `省スペース補充方式（基本供給時間＋渋滞・異常余裕 2×タクト＝230秒）により ${leanB1BoxCnt}/488品番 は1箱のみ保持となり、複数箱が必要なのは ${fastBCnt}品番（CTU ${fastBCtuCnt}・AGV ${fastBAgvCnt}）に絞られます。5日間×5試行の検証では、案B（${totalVehB}台）で柔軟配置 ${fmt1(sFlex)}回・後方3段棚のみ ${fmt1(sThree)}回・旧固定3/2仮定 ${fmt1(sRigid)}回/5日（初回${earlyRigidMin}分）の結果となりました。`,
      issue: `${fastB3tCnt}品番（2〜3箱）は後方3段棚に収まりますが、最上位${fastBHotCnt}品番（3V2L700140：${bufTop1}箱、3V2XC29011：${bufTop2}箱、3V2ND29010：${bufTop3}箱、3V2L712010：${bufTop4}箱）は同一STD内の他品番と枠を分け合うため、3段棚＋補助棚の配置余地と、1車線渋滞下での2×タクト余裕（230秒）の妥当性を現物確認する必要があります。`,
      ask: '決定事項：上記4工程（CONV STD6・STD18・STD11、DLP STD15）について後方3段棚と補助棚の実配置を確認し、必要なら入数見直しも併用する。',
    },
    {
      id: 'A2', group: 'A', sev: 'crit', sevTxt: '最優先',
      title: `A2. 非オリコン倉庫（原点A）のAGV ${flB.AGV}台向け作業者数・積込間口`,
      fact: 'AGVの供給量は 543.8箱/日（約71.5箱/時）です。要求条件の受入100秒/箱を掛けると、1日7.6時間の中で延べ 15.1人・時間分の積込作業になります。現状の計算では倉庫側の待ちゼロ・空箱降ろし0秒（ライン側100秒に含む）としています。',
      issue: '作業者や並列積込スペースに上限があると、原点AでAGVの待ち行列が一気に増えます。',
      ask: '決定事項：原点Aに常時何名（最低2～3名相当）と何バースを確保できるか、空箱降ろし工数を別に計上するか確認する。',
    },
    {
      id: 'A3', group: 'A', sev: 'crit', sevTxt: '最優先',
      title: 'A3. バッテリー残量と「毎周20秒充電」の電力収支',
      fact: `要求条件通り毎周20秒の充電停車を入れていますが、消費電力(Wh)と充電量(Wh)の残量計算までは入っていません。案BのCTU ${flB.CTU}台は ${fmt1(ctuTripsH)}回/時 のため充電点Cが ${fmt1(ctuChg20Pct)}% 占有されます（実測30秒設定なら ${fmt1(ctuChg30Pct)}%）。`,
      issue: `渋滞・待機${fmt1(ctuBlkPct)}%を含む12～15分走行と2段アーム昇降の消費電力を20秒充電で補えないと、稼働途中で本充電や電池交換が必要になり稼働台数が3～5台減ります。`,
      ask: '決定事項：設備メーカーと20秒充電の電力収支を確認し、充電ポールの本数（1基か複数か）を決める。',
    },
    {
      id: 'A4', group: 'A', sev: 'crit', sevTxt: '最優先',
      title: 'A4. CTU稼働率（仮定95%・試運転27.3%）と1車線内の故障対応',
      fact: `現場試運転は3/11 OK（27.3%）でした。案Bの95%前提（平均復旧3分）でも ${fmt1(ctuBkDay)}回/日（約${fmt1(ctuBkHour)}回/時、${fmt1(ctuBkEveryMin)}分に1回）の小停止が起きます。稼働率が85%まで落ちると${nCtu85}台でも5日間で ${fmt1(stops85)}回 停止します。`,
      issue: '各車が3分で独立復旧する設定になっており、保全要員の人数制限や、中央通路で10～15分止まった際に後続ライン全体が詰まる状況までは再現していません。',
      ask: '決定事項：量産前にCTU稼働率を95%以上へ上げる改善計画、保全対応人数、通路内故障時の退避手順を確認する。',
    },
    {
      id: 'B5', group: 'B', sev: 'warn', sevTxt: 'レイアウト・動線',
      title: `B5. 共用シャッター通過 ピーク${fmt1(doorPeak)}回/時 とEV黄色通路での交差`,
      fact: `案Bの共用シャッター通過は平均 ${fmt1(doorAvg)}回/時、ピーク ${fmt1(doorPeak)}回/時（平均間隔 ${fmt1(doorHeadway)}秒、1日約 ${fmtInt(doorDay)}回）です。`,
      issue: '防塵シャッターの開閉待ちに加え、Total layout.2上の完成品AGV（濃青動線）、フォークリフト、EV1～EV4の作業者との交差待ちは加算していません。',
      ask: '決定事項：シャッター常時開放が防塵・空調面で問題ないか、EV通路の優先ルールをどうするか確認する。',
    },
    {
      id: 'B6', group: 'B', sev: 'warn', sevTxt: 'レイアウト・動線',
      title: `B6. CTU ${flB.CTU}台・AGV ${flB.AGV}台の待機スペース不足の有無`,
      fact: `始業前後や休憩時、負荷が低い時間帯は原点C周辺に最大${flB.CTU}台のCTU、原点A周辺に最大${flB.AGV}台のAGVが集まります。`,
      issue: '10～15台が並んだ際にEV通路や1番/32番口へはみ出さないか、Total layout.2の実寸法上での照合がまだ必要です。',
      ask: '決定事項：原点Cと原点Aの待機枠を図面上に1:1で並べ、収まり切るか確認する。',
    },
    {
      id: 'B7', group: 'B', sev: 'warn', sevTxt: 'レイアウト・動線',
      title: 'B7. ライン中央1車線でのAGV 100秒停車（CTU +4～6台増の要因）',
      fact: `追い越し不可の1車線でAGVが100秒/箱止まるため、DLP中央通路（${fmt1(dlpBlkMin)}分/日・${fmt1(dlpBlkPct)}%）とCONVEYING中央通路（${fmt1(convBlkMin)}分/日・${fmt1(convBlkPct)}%）が詰まり、CTUが4～6台増えています。`,
      issue: '要求条件には追い越しルールや退避スペースの記載がないため、安全側で完全1車線固定として計算しています。',
      ask: '決定事項：DLP・CONVEYINGにAGV退避スペースを設けるか、AGV荷役を100秒から50～60秒へ短縮してCTU台数を減らせるか検討する。',
    },
    {
      id: 'B8', group: 'B', sev: 'warn', sevTxt: 'レイアウト・動線',
      title: 'B8. Cellcon 4架・HAN_C棚・EV3仕分け機の細部サイクル確認',
      fact: `3設備の配置と空HAN-C 96箱・Baffaの増減は組み込んでいます（1日あたり35.0箱、HAN-CON約${fmt2(hanconDay)}箱/日）。`,
      issue: '灰ロボット（CELL-入庫）の1箱ごとの移載時間、橙ロボットのP/S仕分け時間、AMM単色カメラのQR読取エラー、75品番ごとの4架在庫管理までは簡略化しています。',
      ask: '決定事項：各ロボットとPLC昇降機の処理能力余裕、QR読取エラー時の復帰手順を確認する。',
    },
    {
      id: 'C9', group: 'C', sev: 'info', sevTxt: '条件・運用', wide: true,
      title: 'C9. 要求条件表と現場条件で未確定または差がある5項目',
      fact: '下の5項目は要求条件表に記載がないか現場仕様と差があり、必要台数（特にACRとAMM）に大きく響きます。',
      issue: '未確定のままだと、ACRが最大9台ぶれ、AMMを1台に絞った場合にライン停止する恐れがあります。',
      ask: '決定事項：上の5項目について基準値を決め、採用案（A / B / C）を確定する。',
      tableHtml: `<table class="issue-mini-table">
        <thead><tr><th>項目</th><th>要求条件表</th><th>現場条件・検討差</th><th>台数・稼働への影響</th></tr></thead>
        <tbody>
          <tr><td><b>1. ACR共用入庫量</b></td><td>記載なし</td><td>0 / 300 / 516箱/日が未確定</td><td>ACRが <b>9台 → 14台 → 18台</b>（最大9台差）</td></tr>
          <tr><td><b>2. AMMロボット作業</b></td><td>127秒/セルコン (A33)</td><td>技術試算は 180秒/個（蓋60+供給60+回収60）</td><td>2台なら余裕、1台に減らすとライン停止発生</td></tr>
          <tr><td><b>3. AMS出庫コンベア</b></td><td>97秒 (A27・片道/往復不明)</td><td>安全側で往復194秒を採用</td><td>CTU発注点・待ち時間に影響</td></tr>
          <tr><td><b>4. 走行速度（CTU / AGV・AMM）</b></td><td>CTU 30 m/分・AGV/AMM 25 m/分</td><td>CTU実測の直線・カーブ平均 30 m/分を反映済</td><td>CTUサイクル短縮とリードタイム改善に反映</td></tr>
          <tr><td><b>5. AGV即時混載・同一系統ルール</b></td><td>即時混載 100/200/300秒</td><td>呼出時点の同一系統キューを即時混載（300秒待ちゼロ）・AMMも同一系統のみ</td><td>平均混載率 ${fmt2(agvBatchB)}箱/回（不要な待機ゼロ）</td></tr>
        </tbody>
      </table>`,
    },
    {
      id: 'C10', group: 'C', sev: 'info', sevTxt: '条件・運用',
      title: 'C10. 機種切替（段取り替え）時の部品回収・投入負荷',
      fact: '現在は1機種（488品番・タクト115秒）を5日間連続で流す条件で計算しています。',
      issue: '実際の機種切替では旧機種の残材回収と新機種部品の一斉投入が重なり、1日目初期在庫=0に近い負荷集中が起きます。',
      ask: '決定事項：機種切替の頻度と、切替時の残材回収・先行投入を自動で行うか手作業にするか確認する。',
    },
    {
      id: 'C11', group: 'C', sev: 'info', sevTxt: '条件・運用',
      title: 'C11. 昼休憩（11:30–12:30）と小休憩中の車両稼働ルール',
      fact: '5日間集計表（案A/B/C）は休憩なしの連続稼働で計算し、再生画面ではライン・車両とも休憩停止としています。',
      issue: '昼休み1時間に車両だけ動かしてSTD棚補充や充電をできれば、午後の負荷は大きく下がります。',
      ask: '決定事項：昼休憩中に自動搬送車だけ補充・充電を続けられるか、安全面で全停止とするか決める。',
    },
    {
      id: 'C12', group: 'C', sev: 'info', sevTxt: '条件・運用', wide: true,
      title: 'C12. 欠品時のライン連動停止とIT・倉庫トラブルの扱い',
      fact: '1品番が欠品した際、欠品回数は数えますが同じラインの他品番消費は止めずに継続しています（案A/B/Cは欠品0回のため影響なし）。',
      issue: 'AMS倉庫本体の在庫切れ、棚在庫のズレ、上位システムからの指示欠落、北端NG箱排出によるコンベア停止は組み込んでいません。',
      ask: '決定事項：在庫切れや通信エラー、NG箱発生時の現場復旧ルールを別途決めておく。',
    },
  ] : [
    {
      id: 'A1', group: 'A', sev: 'crit', sevTxt: 'Cần chốt gấp',
      title: `A1. Bố trí giá linh hoạt 1–3 tầng cho ${fastBCnt} mã tiêu thụ nhanh (đặc biệt ${fastBHotCnt} mã cực nóng)`,
      fact: `Với công thức gọi hàng chuẩn theo bảng yêu cầu (cấp khi đường thông + dự phòng kẹt đường & lỗi 2×Takt = 230 giây), ${leanB1BoxCnt}/488 mã chỉ giữ 1 thùng trên công đoạn, thu hẹp còn ${fastBCnt} mã (${fastBCtuCnt} CTU · ${fastBAgvCnt} AGV) cần >1 thùng. Chạy kiểm chứng 5 ngày × 5 lượt trên Phương án B (${totalVehB} xe): bố trí linh hoạt (${fmt1(sFlex)} lần thiếu), chỉ dùng 1 giá sau 3 tầng (${fmt1(sThree)} lần thiếu), và bó cứng 3/2 theo giả định cũ (${fmt1(sRigid)} lần thiếu/5 ngày, dừng sớm nhất ở phút ${earlyRigidMin.replace('.', ',')}).`,
      issue: `${fastB3tCnt}/${fastBCnt} mã (cần 2–3 thùng) xếp gọn trên giá sau 3 tầng; riêng ${fastBHotCnt} trạm nóng nhất (CONV STD6: 3V2L700140 cần ${bufTop1} th, CONV STD18: 3V2XC29011 cần ${bufTop2} th, CONV STD11: 3V2ND29010 cần ${bufTop3} th, DLP STD15: 3V2L712010 cần ${bufTop4} th) còn chứa chung nhiều mã khác nên cần kiểm tra thực địa chỗ kê giá phụ mở rộng và xem xét ảnh hưởng của kẹt 1 làn vượt quá mốc 2×Takt (230 s).`,
      ask: 'Cần chốt: Xác nhận cách bố trí giá 3 tầng + giá phụ sau lưng công nhân tại 4 trạm CONV STD6, STD18, STD11 và DLP STD15 (kèm cân nhắc tăng số pcs/thùng nếu có thể).',
    },
    {
      id: 'A2', group: 'A', sev: 'crit', sevTxt: 'Cần chốt gấp',
      title: `A2. Số người và số vị trí chất hàng cho ${flB.AGV} xe AGV tại kho ngoài Oricon (gốc A)`,
      fact: 'Sản lượng AGV là 543,8 thùng/ngày (khoảng 71,5 thùng/giờ). Nhân với thời gian nhận 100 s/thùng (yêu cầu A32), tổng thời gian xếp hàng lên tới 15,1 giờ-người trong 1 ngày 7,6 giờ. Hiện mô phỏng đang tính là không phải chờ người và thời gian dỡ 544 vỏ rỗng/ngày bằng 0 s riêng (gộp trong 100 s ở line).',
      issue: `Nếu kho gốc A chỉ có 1 đến 2 vị trí xếp hàng hoặc thiếu người soạn, ${flB.AGV} xe AGV sẽ phải xếp hàng chờ ngay tại kho.`,
      ask: 'Cần chốt: Tại gốc A bố trí được mấy người cấp/dỡ liên tục (cần ít nhất 2 đến 3 người làm đều) và mấy chỗ đậu AGV song song?',
    },
    {
      id: 'A3', group: 'A', sev: 'crit', sevTxt: 'Cần chốt gấp',
      title: 'A3. Pin thực tế so với mức sạc 20 s mỗi chuyến',
      fact: `Mô phỏng đang cho xe dừng sạc 20 s mỗi chuyến đúng theo bảng yêu cầu, chưa tính điện năng tiêu thụ (Wh) hay % pin tụt theo thời gian. Ở Phương án B, ${flB.CTU} CTU chạy ${fmt1(ctuTripsH)} chuyến/giờ chiếm ${fmt1(ctuChg20Pct)}% thời gian của 1 cọc sạc C (nếu sạc 30 s như thực tế sẽ lên ${fmt1(ctuChg30Pct)}%).`,
      issue: `Chưa rõ sạc 20 s có bù đủ điện cho 1 vòng chạy 12 đến 15 phút (kể cả ${fmt1(ctuBlkPct)}% thời gian chờ/kẹt và nâng hạ 2 tay) hay không. Nếu pin tụt giữa ngày phải đi sạc lâu 30 đến 60 phút thì số xe chạy thực tế sẽ hụt ngay 3 đến 5 xe.`,
      ask: 'Cần chốt: Xác nhận với nhà cung cấp xe mức bù pin khi sạc 20 s/chuyến và số cọc sạc cần lắp (1 cọc hay nhiều cọc).',
    },
    {
      id: 'A4', group: 'A', sev: 'crit', sevTxt: 'Cần chốt gấp',
      title: 'A4. Tỷ lệ chạy ổn định của CTU (giả định 95% so với chạy thử 27,3%) và xử lý xe hỏng giữa đường',
      fact: `Kết quả chạy thử CTU ngoài xưởng mới đạt 3/11 lần OK (27,3%). Phương án B giả định đạt 95% (sửa lỗi 3 phút/lần), vẫn có ${fmt1(ctuBkDay)} lần dừng lỗi nhỏ/ngày (khoảng ${fmt1(ctuBkHour)} lần/giờ, trung bình ${fmt1(ctuBkEveryMin)} phút có 1 xe lỗi). Nếu tỷ lệ ổn định chỉ đạt 85%, chạy ${nCtu85} CTU vẫn dừng line ${fmt1(stops85)} lần trong 5 ngày.`,
      issue: 'Mô phỏng đang cho mỗi xe tự chạy lại sau 3 phút, chưa tính trường hợp thiếu người xử lý khi 3 đến 4 xe cùng lỗi một lúc, hoặc 1 xe hỏng nặng nằm giữa hành lang 1 làn 10 đến 15 phút làm kẹt cả 2 line phía sau.',
      ask: 'Cần chốt: Kế hoạch nâng độ ổn định CTU từ 27,3% lên tối thiểu 95%, số người trực xử lý lỗi và cách kéo xe hỏng ra khỏi hành lang 1 làn.',
    },
    {
      id: 'B5', group: 'B', sev: 'warn', sevTxt: 'Mặt bằng & đường chạy',
      title: `B5. Cửa cuốn chung (đỉnh ${fmt1(doorPeak)} lượt/giờ) và giao cắt tại hành lang vàng thang máy EV`,
      fact: `Ở Phương án B, trung bình có ${fmt1(doorAvg)} lượt xe qua cửa cuốn mỗi giờ, giờ cao nhất là ${fmt1(doorPeak)} lượt/giờ (giãn cách trung bình ${fmt1(doorHeadway)} giây/xe, khoảng ${fmtInt(doorDay)} lượt/ngày).`,
      issue: 'Mô phỏng chưa cộng thời gian đóng mở cảm biến cửa cuốn phòng sạch và chưa tính các xe khác cắt ngang hành lang vàng EV như xe AGV thành phẩm (đường xanh đậm trên Total layout.2), xe nâng và người đi vào thang máy EV1 đến EV4.',
      ask: 'Cần chốt: Cửa cuốn có để mở gần như liên tục được không (xét yếu tố bụi và điều hòa), và quy tắc nhường đường tại hành lang EV.',
    },
    {
      id: 'B6', group: 'B', sev: 'warn', sevTxt: 'Mặt bằng & đường chạy',
      title: `B6. Chỗ đậu thực tế cho ${flB.CTU} CTU và ${flB.AGV} AGV quanh gốc C và gốc A`,
      fact: `Đầu ngày, giờ nghỉ hoặc lúc vơi hàng, khu quanh gốc C cần chỗ đậu cho tối đa ${flB.CTU} xe CTU và khu gốc A cần chỗ cho tối đa ${flB.AGV} xe AGV.`,
      issue: 'Chưa xếp thử kích thước thật 1:1 lên mặt bằng Total layout.2 xem khi 10 đến 15 xe đậu chờ cùng lúc có bị tràn ra chắn hành lang EV hoặc cửa xuất Điểm 1, Điểm 32 hay không.',
      ask: `Cần chốt: Vẽ kiểm tra đủ ${flB.CTU} vị trí đậu CTU và ${flB.AGV} vị trí đậu AGV trên bản vẽ mặt bằng trước khi chốt số lượng xe.`,
    },
    {
      id: 'B7', group: 'B', sev: 'warn', sevTxt: 'Mặt bằng & đường chạy',
      title: 'B7. AGV dừng 100 s/thùng trên đường 1 làn giữa line (làm tăng thêm 4 đến 6 xe CTU)',
      fact: `Do hành lang giữa line chỉ có 1 làn không vượt được, mỗi lần AGV dừng 100 s/thùng gây kẹt nặng ở DLP (${fmt1(dlpBlkMin)} ph/ngày, chiếm ${fmt1(dlpBlkPct)}%) và CONVEYING (${fmt1(convBlkMin)} ph/ngày, chiếm ${fmt1(convBlkPct)}%), làm đội thêm 4 đến 6 xe CTU.`,
      issue: 'Bảng yêu cầu không ghi quy định vượt hay hốc tránh nên mô phỏng đang khóa cứng 1 làn theo hướng an toàn.',
      ask: 'Cần chốt: Có mở thêm hốc tránh cho AGV ở DLP, CONVEYING hoặc rút thời gian giao nhận AGV từ 100 s xuống 50 đến 60 s để cắt giảm 4 đến 6 xe CTU không?',
    },
    {
      id: 'B8', group: 'B', sev: 'warn', sevTxt: 'Mặt bằng & đường chạy',
      title: 'B8. Chi tiết chu kỳ gắp của 3 cụm Cellcon, HAN_C棚 và trạm phân loại cạnh EV3',
      fact: `Ba cụm thiết bị đã bố trí tách riêng đúng bản vẽ và tính đúng lượng tồn 96 vỏ HAN-CON cùng băng tải đệm Baffa (35,0 hộp Cellcon/ngày, khoảng ${fmt2(hanconDay)} thùng HAN-CON/ngày).`,
      issue: 'Chưa tính thời gian gắp từng hộp của robot xám CELL-入庫, robot cam phân loại vỏ nhựa (P) / kim loại (S), lỗi đọc mã QR của camera đơn sắc trên AMM và tồn riêng từng mã trong 75 mã trên 4 giá CELL-CON.',
      ask: 'Cần chốt: Xác nhận tốc độ gắp của 2 robot, 2 thang nâng PLC trên giá HAN_C棚 và cách xử lý khi AMM đọc lỗi mã QR.',
    },
    {
      id: 'C9', group: 'C', sev: 'info', sevTxt: 'Điều kiện & vận hành', wide: true,
      title: 'C9. Năm thông số đầu vào chưa chốt hoặc đang khác giữa bảng yêu cầu và thực tế',
      fact: '5 mục dưới đây chưa ghi rõ trong bảng yêu cầu hoặc đang chênh với thông số kỹ thuật hiện trường, ảnh hưởng trực tiếp tới số xe ACR và AMM.',
      issue: 'Chưa chốt 5 mục này thì riêng số xe ACR lệch tới 9 xe (từ 9 lên 18 xe), còn AMM nếu giảm xuống 1 xe sẽ có nguy cơ dừng line.',
      ask: 'Cần chốt: Thống nhất giá trị áp dụng cho từng dòng ở bảng trên để khóa Phương án A, B hoặc C.',
      tableHtml: `<table class="issue-mini-table">
        <thead><tr><th>Thông số</th><th>Trong bảng yêu cầu</th><th>Thực tế hiện trường / đang cân nhắc</th><th>Ảnh hưởng tới số xe</th></tr></thead>
        <tbody>
          <tr><td><b>1. Nhập kho dùng chung ACR</b></td><td>Không ghi</td><td>Chưa chốt (0 / 300 / 516 th/ngày)</td><td>Số ACR lệch tới <b>9 xe</b> (9 → 14 → 18 xe)</td></tr>
          <tr><td><b>2. Thao tác tay gắp AMM</b></td><td>127 s/cellcon (A33)</td><td>Dự kiến kỹ thuật 180 s (60+60+60 s)</td><td>2 AMM vẫn dư; giảm còn 1 AMM sẽ <b>dừng line</b></td></tr>
          <tr><td><b>3. Băng tải xuất kho AMS</b></td><td>97 s (A27, chưa rõ 1 hay 2 chiều)</td><td>Mô phỏng tính thận trọng 194 s</td><td>Đổi thời gian chờ và ngưỡng gọi hàng CTU</td></tr>
          <tr><td><b>4. Tốc độ chạy (CTU / AGV·AMM)</b></td><td>CTU 30 m/phút · AGV/AMM 25 m/phút</td><td>Đã áp dụng tốc độ TB thẳng & cua của CTU là 30 m/phút</td><td>Rút ngắn thời gian cấp và chu kỳ vòng xe CTU</td></tr>
          <tr><td><b>5. AGV gom tức thời & cùng 1 nhánh</b></td><td>Gom tức thời 100/200/300 s</td><td>Gom ngay lệnh chờ tại cùng thời điểm (không chờ 300 s), AGV & AMM chỉ gom cùng 1 nhánh</td><td>Cỡ mẻ thực tế ${fmt2(agvBatchB)} th/chuyến (0 s chờ thừa)</td></tr>
        </tbody>
      </table>`,
    },
    {
      id: 'C10', group: 'C', sev: 'info', sevTxt: 'Điều kiện & vận hành',
      title: 'C10. Chuyển đổi mã hàng (đổi model) giữa ngày',
      fact: 'Mô phỏng đang chạy cố định 1 mã máy (488 mã linh kiện, nhịp 115 giây/máy) liên tục 5 ngày.',
      issue: 'Khi đổi model ngoài thực tế phải thu hồi linh kiện dư của model cũ và cấp đồng loạt mã mới. Tải gọi hàng lúc đó sẽ dồn lên giống lúc khởi động đầu Ngày 1.',
      ask: 'Cần chốt: Tần suất đổi model mỗi ngày/tuần và cách thu hồi, cấp mới khi đổi mã (chạy xe tự hành hay cấp tay trước).',
    },
    {
      id: 'C11', group: 'C', sev: 'info', sevTxt: 'Điều kiện & vận hành',
      title: 'C11. Cách chạy xe trong giờ nghỉ trưa (11:30 đến 12:30) và giải lao',
      fact: 'Bảng tổng hợp 5 ngày (Phương án A, B, C) chạy liên tục không ngắt giờ nghỉ; còn trên màn hình xem 3D/2D thì dây chuyền và xe cùng dừng theo giờ nghỉ.',
      issue: 'Nếu giờ nghỉ trưa 1 tiếng cho xe chạy tiếp để nạp đầy giá STD, xả hàng chờ và sạc pin thì tải đầu giờ chiều sẽ nhẹ hơn nhiều.',
      ask: 'Cần chốt: Trong giờ nghỉ trưa 11:30 đến 12:30, xe có được phép chạy nạp hàng và sạc pin hay phải dừng hoàn toàn cùng line?',
    },
    {
      id: 'C12', group: 'C', sev: 'info', sevTxt: 'Điều kiện & vận hành', wide: true,
      title: 'C12. Cách xử lý khi dừng line và các lỗi từ kho trung tâm / hệ thống IT',
      fact: 'Khi 1 mã hết hàng, mô phỏng ghi nhận lượt thiếu nhưng không dừng nhịp chạy (115 giây/máy) của các mã còn lại (các phương án A, B, C đạt 0 dừng nên không bị ảnh hưởng).',
      issue: 'Mô phỏng chưa xét trường hợp kho trung tâm AMS hết hàng, lệch tồn trên kệ, rớt lệnh cấp phát từ hệ thống IT hoặc thùng lỗi NG ra nhánh đầu Bắc làm gián đoạn băng tải.',
      ask: 'Cần chốt: Chuẩn bị quy trình xử lý sự cố IT, hết tồn kho trung tâm và thùng NG đi kèm hệ thống xe tự hành.',
    },
  ];

  const checklistItems = isJa ? [
    { id: 'c1', txt: `<b>超高速${fastBCnt}品番の実配置確認（特に CONV STD6・STD18・STD11、DLP STD15 の4工程）</b>：後方3段棚（${fastB3tCnt}品番は単独で対応可）＋最上位${fastBHotCnt}工程の補助棚配置を現物確認する。` },
    { id: 'c2', txt: '<b>非オリコン倉庫（原点A）</b>：AGV 544箱/日に対する作業者数（最低2～3名相当）と並列積込バース数を決める。' },
    { id: 'c3', txt: '<b>ACR共用入庫量</b>：0 / 300 / 516箱/日のどれを前提とするか決め、ACR台数（9～18台）を確定する。' },
    { id: 'c4', txt: '<b>20秒充電の電力収支とCTU稼働率</b>：設備メーカーと電力収支を確認し、量産前CTU稼働率95%以上の改善計画を確定する。' },
    { id: 'c5', txt: `<b>シャッターピーク${fmt1(doorPeak)}回/時・EV交差・昼休憩運用</b>：シャッター開放の可否、完成品AGVとの交差ルール、昼休み中の補充・充電可否を決める。` },
  ] : [
    { id: 'c1', txt: `<b>${fastBCnt} mã tiêu thụ nhanh ở Phương án B (đặc biệt ${fastBHotCnt} trạm nóng CONV STD6, STD18, STD11, DLP STD15)</b>: rà soát bố trí giá sau 3 tầng (${fastB3tCnt} mã xếp gọn) cùng giá phụ mở rộng tại 4 trạm tiêu thụ cao nhất.` },
    { id: 'c2', txt: '<b>Kho ngoài Oricon (gốc A)</b>: chốt số công nhân cấp/dỡ liên tục (cần ít nhất 2 đến 3 người) và số chỗ đậu AGV song song cho 544 thùng/ngày.' },
    { id: 'c3', txt: '<b>Lượng nhập kho dùng chung ACR</b>: chốt mốc 0, 300 hay 516 thùng/ngày để khóa số lượng ACR (9 đến 18 xe).' },
    { id: 'c4', txt: '<b>Sạc 20 s và độ ổn định CTU</b>: xác nhận cân bằng pin 20 s/chuyến với nhà cung cấp xe và kế hoạch nâng độ ổn định CTU từ 27,3% lên tối thiểu 95%.' },
    { id: 'c5', txt: `<b>Cửa cuốn đỉnh ${fmt1(doorPeak)} lượt/giờ, hành lang EV và giờ nghỉ trưa</b>: chốt việc mở cửa cuốn, quy tắc giao cắt xe thành phẩm tại EV và việc xe có chạy nạp hàng, sạc pin lúc 11:30 đến 12:30 không.` },
  ];

  const groupDefs = isJa
    ? [
        { k: 'A', label: 'グループA: 最優先で決める課題（4件・台数と稼働成立に直結）' },
        { k: 'B', label: 'グループB: レイアウト・動線・付帯設備の課題（4件）' },
        { k: 'C', label: 'グループC: 未確定条件・実運用の課題（4件）' },
      ]
    : [
        { k: 'A', label: 'Nhóm A: 4 vấn đề cần chốt gấp (ảnh hưởng trực tiếp tới số xe và khả năng chạy thực tế)' },
        { k: 'B', label: 'Nhóm B: 4 vấn đề về mặt bằng, đường chạy và thiết bị phụ trợ' },
        { k: 'C', label: 'Nhóm C: 4 vấn đề về thông số đầu vào chưa chốt và vận hành thực tế' },
      ];

  const visibleGroups = issuesGroupFilter === 'all' ? groupDefs : groupDefs.filter(g => g.k === issuesGroupFilter);
  const cardsSectionHtml = visibleGroups.map(g => {
    const cards = issueCards.filter(c => c.group === g.k);
    return `<div class="issues-group-hdr">${g.label}</div>
      <div class="issues-grid">
        ${cards.map(c => `<article class="issue-card is-${c.sev}${c.wide ? ' is-wide' : ''}">
          <div class="issue-head">
            <h3 class="issue-title">${c.title}</h3>
            <span class="badge-sev is-${c.sev}">${c.sevTxt}</span>
          </div>
          <dl class="issue-dl">
            <dt>${isJa ? '現状・数値' : 'Số liệu hiện tại'}</dt><dd>${c.fact}</dd>
            <dt>${isJa ? '課題・懸念' : 'Vấn đề cần giải quyết'}</dt><dd>${c.issue}</dd>
          </dl>
          ${c.tableHtml || ''}
          <div class="issue-ask">${c.ask}</div>
        </article>`).join('')}
      </div>`;
  }).join('');

  const checkedCount = checklistItems.filter(it => issuesCheckedSet.has(it.id)).length;

  const q7List = sn.q7_hanazaki_pull || [];
  const q7RowsHtml = q7List.map(r => {
    const fl = r.fleet || {};
    const u = r.util_pct || {};
    const lt = r.lead_time_s || {};
    const st = r.stops || {};
    const stopCnt = Number(st.mean_total || 0);
    const earlyMin = st.earliest_stop_s > 0 ? `${(st.earliest_stop_s / 60).toFixed(1)} ${isJa ? '分' : 'ph'}` : '—';
    const maxU = Math.max(u.ACR || 0, u.CTU || 0, u.AGV || 0, u.AMM || 0);
    const badgeHtml = stopCnt > 0.05
      ? `<span class="fast-badge is-crit">${isJa ? `停止 ${fmt1(stopCnt)}回（最短 ${earlyMin}）` : `Dừng ${fmt1(stopCnt)} lần (sớm nhất ${earlyMin})`}</span>`
      : (maxU > 80.5
        ? `<span class="fast-badge is-warn">${isJa ? `0停止（負荷高 ${maxU.toFixed(1)}%）` : `0 dừng (tải cao ${maxU.toFixed(1)}%)`}</span>`
        : `<span class="fast-badge" style="background:#dcfce7;color:#166534">${isJa ? '0停止・安全運用' : '0 dừng · An toàn'}</span>`);
    const rowLbl = isJa
      ? (r.key === 'pull_box_place' ? '確定方式：作業台配置トリガー＋高消費バッファ（案B 59台）'
        : r.key === 'pull_legacy_piece' ? '旧方式対照：CTU端数個数トリガー（案B 59台）'
        : r.key === 'pull_box_place_1box' ? '検証：全品番1箱固定（高消費バッファなし・59台）'
        : r.key === 'pull_bp_56' ? '台数検証：56台（ACR 14・CTU 25・AGV 15・AMM 2）'
        : r.key === 'pull_bp_54' ? '台数検証：54台（ACR 13・CTU 24・AGV 15・AMM 2）'
        : r.label)
      : r.label;
    return `<tr>
      <td><b>${escapeHtml(rowLbl)}</b></td>
      <td class="num-col">${r.total_vehicles} (${fl.ACR}/${fl.CTU}/${fl.AGV}/${fl.AMM})</td>
      <td class="num-col">${fmt1(u.ACR)} / ${fmt1(u.CTU)} / ${fmt1(u.AGV)} / ${fmt1(u.AMM)}%</td>
      <td class="num-col">${Math.round(lt.CTU_avg || 0)}s / ${Math.round(lt.CTU_p95 || 0)}s</td>
      <td class="num-col">${Math.round(lt.AGV_p95 || 0)}s</td>
      <td>${badgeHtml}</td>
    </tr>`;
  }).join('');
  const q7OneBox = q7List.find(r => r.key === 'pull_box_place_1box');
  const early1BoxMin = q7OneBox && q7OneBox.stops && q7OneBox.stops.earliest_stop_s > 0
    ? (q7OneBox.stops.earliest_stop_s / 60).toFixed(1)
    : '7.7';
  const q7CardHtml = q7List.length ? `
    <div class="card">
      <h2>${isJa
        ? '0. 確定した払い出し方式の検証（作業台に箱を置いた時点で残数減算開始・全3種統一）'
        : '0. Đối chiếu quy tắc gọi hàng mới (Đặt thùng lên bàn thao tác → đếm ngược gọi thùng tiếp · áp dụng cả 3 loại thùng)'}</h2>
      <p class="lead">${isJa
        ? `オリコン（CTU・30m/分）・非オリコン（AGV・25m/分）・セルコン（AMM・25m/分）の全488品番を「作業台に新しい箱を置いた時点から、生産ペース115秒/台ごとに残数を自動減算し、基本供給時間＋渋滞・異常余裕 2×タクト（230秒）分の残数に到達したタイミングで＋1箱を自動呼出する」方式へ統一しました（AGVは同一系統のみ即時混載100/200/300s・300s待ちなし・基準安全上限300s、AMMは同一系統のみ最大5個/回）。工程容量はTổng hợpシート準拠（平均2 Cellcon＆9箱・最大3 Cellcon＆11箱/K・避難通路600mm）。案Bでは ${leanB1BoxCnt}/488品番（${(leanB1BoxCnt / 4.88).toFixed(1)}%）が工程1箱保持となり、複数箱が必要なのは超高速${fastBCnt}品番（先頭：K6 3V2L700140 ${bufTop1}箱、K18 3V2XC29011 ${bufTop2}箱、K11 3V2ND29010 ${bufTop3}箱、DLP K15 3V2L712010 ${bufTop4}箱）のみです。`
        : `Toàn bộ 488 mã (thùng Oricon CTU 30 m/phút, ngoài Oricon AGV 25 m/phút, hộp Cellcon AMM 25 m/phút) đã thống nhất theo quy tắc: khi công nhân đặt thùng mới lên bàn thao tác, hệ thống tự bắt đầu đếm ngược theo nhịp 115 giây/máy và gọi thêm 1 thùng tại ngưỡng = Thời gian cấp đường thông + 2×Takt (230 giây) (AGV gom tức thời cùng 1 nhánh 100/200/300 s không chờ 300 s, biên an toàn ngưỡng 300 s + đi + cấp thu 100 s; CTU: ACR 340 s + băng tải 194 s + đổi thùng 26 s + đi ở 30 m/phút; AMM: chỉ gom cùng 1 nhánh ≤5 hộp, đi + thao tác k×127 s). Sức chứa trạm K theo sheet Tổng hợp: TB 2 Cellcon & 9 ngoài Cellcon · Tối đa 3 Cellcon & 11 ngoài Cellcon (lối thoát 600 mm). Ở Phương án B, ${leanB1BoxCnt}/488 mã (${(leanB1BoxCnt / 4.88).toFixed(1).replace('.', ',')}%) chỉ giữ 1 thùng trên công đoạn; chỉ còn ${fastBCnt} mã tiêu thụ nhanh (dẫn đầu: K6 3V2L700140 ${bufTop1} thùng, K18 3V2XC29011 ${bufTop2} thùng, K11 3V2ND29010 ${bufTop3} thùng, DLP K15 3V2L712010 ${bufTop4} thùng) cần giữ nhiều hơn 1 thùng.`}</p>
      <div tabindex="0" role="region" aria-labelledby="q7-pull-cap" class="table-wrapper">
        <table class="q7-table" id="q7-pull-table">
          <caption id="q7-pull-cap">${isJa
            ? '払い出し方式・予備箱有無・台数差の5日間×5試行比較（入庫300箱/日・CTU稼働率95%）'
            : 'So sánh 5 ngày × 5 lượt giữa quy tắc mới, cách cũ, ép chỉ 1 thùng/mã và chênh lệch số xe (nhập 300 th/ngày, CTU 95%)'}</caption>
          <thead>
            <tr>
              <th>${isJa ? '条件・方式' : 'Kịch bản đối chiếu'}</th>
              <th class="num-col">${isJa ? '台数 (ACR/CTU/AGV/AMM)' : 'Số xe (ACR/CTU/AGV/AMM)'}</th>
              <th class="num-col">${isJa ? '稼働率 (%)' : 'Hiệu suất (%)'}</th>
              <th class="num-col" title="${isJa ? '全供給の平均時間 ／ 95%の便がこの時間以内に到着' : 'Thời gian trung bình / mức thời gian mà 95% số chuyến CTU giao xong kịp (chỉ 5% chuyến kẹt nặng mới lâu hơn)'}">${isJa ? 'CTU 供給時間 (平均 / 95%完了)' : 'TG cấp CTU (TB / 95% chuyến)'}</th>
              <th class="num-col" title="${isJa ? '95%のAGV便がこの時間以内に到着' : 'Mức thời gian mà 95% số chuyến AGV giao xong kịp'}">${isJa ? 'AGV 供給時間 (95%完了)' : 'TG cấp AGV (95% chuyến)'}</th>
              <th>${isJa ? 'ライン停止判定' : 'Kết quả dừng line'}</th>
            </tr>
          </thead>
          <tbody>${q7RowsHtml}</tbody>
        </table>
      </div>
      <div class="fast11-sim-bar" style="margin-block-start:8px;">
        <button type="button" class="fast11-sim-btn is-ok" data-run-fast11="4line_recommended">${isJa ? '3D再生：確定方式＋高消費バッファ（59台・2×タクト余裕）' : 'Chạy 3D: Quy tắc mới + đệm mã nhanh (59 xe · +2×Takt)'}</button>
        <button type="button" class="fast11-sim-btn is-crit" data-run-fast11="pull_box_place_1box">${isJa ? `3D再生：全品番1箱固定（バッファなし・${early1BoxMin}分で停止）` : `Chạy 3D: Ép chỉ 1 thùng/mã (không đệm · dừng ở ${early1BoxMin.replace('.', ',')} ph)`}</button>
        <button type="button" class="fast11-sim-btn" data-run-fast11="pull_legacy_piece">${isJa ? '3D再生：旧方式対照（CTU端数個数）' : 'Chạy 3D: Đối chiếu cách cũ (CTU gọi theo pcs)'}</button>
      </div>
    </div>` : '';

  const activePlanLblJa = issuesFastPlanMode === 'A'
    ? '案A（CTU 100%・9 ACR）'
    : (issuesFastPlanMode === 'C' ? '案C（CTU 90%・18 ACR）' : '案B 推奨（CTU 95%・14 ACR）');
  const activePlanLblVi = issuesFastPlanMode === 'A'
    ? 'Phương án A (CTU 100% · 9 ACR)'
    : (issuesFastPlanMode === 'C' ? 'Phương án C (CTU 90% · 18 ACR)' : 'Phương án B đề xuất (CTU 95% · 14 ACR)');

  const glossaryItems = isJa ? [
    { t: '基本供給時間 ＋ 渋滞・異常余裕 2×タクト（230秒）', d: '基準時間（<b>CTU 30m/分</b>：ACR 340s＋コンベア194s＋交換26s＋往路、<b>AGV 25m/分</b>：準備k×100s［安全上限300s］＋往路＋供給回収100s、<b>AMM 25m/分</b>：往路＋同一系統k×127s）に、渋滞・異常余裕として <b>2×タクト（230秒）</b> を加算して発注点を算出します。' },
    { t: '発注点（自動呼出のしきい値）', d: '次の1箱を自動呼出する残数の目安です。<b>切上げ((基本供給時間 + 230秒) ÷ 115秒/台) × 1台あたり使用数</b> で算出し、残数がこの値以下になると車両を自動配車します。' },
    { t: '作業台配置からの省スペース補充（PULL）', d: '作業台に新しい箱を置いた時点から <b>115秒/台</b> ごとに残数を自動カウントダウンし、発注点に達した時点で＋1箱を呼出します。案Bでは <b>${leanB1BoxCnt}/488品番</b> が工程1箱保持で成立します。' },
    { t: '生産ペース（タクト 115秒/台）', d: '各ラインが <b>115秒ごとに1台</b> 生産する速度です（実稼働7.6時間で <b>238台/日</b>、休憩10:00・昼11:30–12:30・15:00はラインと車両が同時停止）。' },
    { t: '4車種と3種類の箱（同一系統ルール・即時混載）', d: '<b>ACR</b>（AMS倉庫内）、<b>CTU（30m/分）</b>（<b>ORI-CON</b> を1対1搬送）、<b>AGV（25m/分）</b>（<b>非ORI-CON</b> を同一系統・別工程のみ即時混載 100/200/300s・300s待ちゼロ）、<b>AMM（25m/分）</b>（小物箱 <b>CELL-CON</b> を同一系統のみ最大5個載せて搬送）。' },
    { t: 'CTU稼働安定率（100% / 95% / 90%）と稼働率（≤80%）', d: '<b>CTU稼働安定率</b> は小停止（平均3分復旧）を除いた正常稼働割合（95%＝5%分の小停止を想定）。各車種の <b>稼働率（%）</b> はピーク余裕のため <b>80%以下</b> を安全目安としています。' },
    { t: '工程容量基準（Tổng hợpシート・避難通路600mm）', d: '両側ラック（左右・避難通路 <b>600 mm</b>）：<b>平均9・最大11箱/K（Cellcon除く）</b>、作業台：<b>平均2・最大3 Cellcon</b>。<b>ORI対応工程</b>はSTD下段と改良段差棚の高段1階（位置1・2・3）を空オリコン返却用に常時空け、<b>非ORI専用工程</b>は改良段差棚の高段1階・STD下段奥（位置2・3）に収納可（空箱は作業台下へ返却）。' },
    { t: 'HAN_C棚・Baffa・Matecon PC', d: '<b>HAN_C棚</b> は空HAN-CON 96箱の重力スライド棚、<b>Baffa</b> はEV3横の空CELL-CON仕分け用バッファコンベア、<b>Matecon（ACR/CTU）</b> はAMSコンベア南端の制御PC 2台です。' },
  ] : [
    { t: 'Công thức ngưỡng gọi hàng chuẩn: Đường thông + 2×Takt (230 s)', d: 'Tính đúng theo thông số chuẩn: <b>CTU (30 m/phút)</b> = ACR 340s + Băng tải 194s + Đổi thùng 26s + Đi; <b>AGV (25 m/phút)</b> = Soạn k×100s (gom tức thời không chờ 300s, biên an toàn 300s) + Đi + Cấp & thu vỏ 100s; <b>AMM (25 m/phút)</b> = Đi + Thao tác k×127s (chỉ gom cùng 1 nhánh ≤5 hộp). Phần kẹt đường & lỗi mặc định <b>+ 2×Takt (230 s)</b>.' },
    { t: 'Ngưỡng gọi hàng (điểm phát lệnh gọi xe)', d: 'Số pcs linh kiện còn lại trên công đoạn làm mốc gọi thùng mới. Tính bằng: <b>Làm tròn lên((Đường thông + 230 s) ÷ 115 giây/máy) × số pcs/máy</b>. Tồn kho giảm tới mức này là xe tự động xuất phát.' },
    { t: 'Cách gọi bù khi đặt thùng lên bàn (kéo bù gọn nhẹ / PULL)', d: 'Khi công nhân đặt thùng mới lên bàn thao tác, hệ thống bắt đầu đếm ngược lượng hàng còn lại theo nhịp <b>115 giây/máy</b> (chưa gọi xe ngay), tới ngưỡng mới gọi thêm 1 thùng. Với công thức +2×Takt, có <b>${leanB1BoxCnt}/488 mã</b> chỉ cần giữ đúng <b>1 thùng</b> trên công đoạn.' },
    { t: 'Nhịp sản xuất (Takt 115 giây/máy)', d: 'Cứ mỗi <b>115 giây</b>, mỗi dây chuyền hoàn thành 1 máy (tương đương <b>238 máy/ngày</b> trong 7,6 giờ chạy thực tế; các khung nghỉ 10:00, trưa 11:30–12:30 và 15:00 dây chuyền và xe cùng tạm dừng).' },
    { t: '4 loại xe & 3 loại thùng (gom tức thời · cùng 1 nhánh)', d: '<b>ACR</b> (lấy/cất thùng trong kho AMS), <b>CTU (30 m/phút)</b> (chở thùng <b>Oricon</b> 1 đổi 1), <b>AGV (25 m/phút)</b> (chở thùng <b>ngoài Oricon</b>, gom tức thời theo thời điểm 100/200/300 s không chờ 300 s, chỉ gom cùng 1 nhánh & khác công đoạn ≤3 thùng), <b>AMM (25 m/phút)</b> (chở hộp nhỏ <b>Cellcon</b> chỉ gom cùng 1 nhánh ≤5 hộp).' },
    { t: 'Độ ổn định CTU (100% / 95% / 90%) & Tỷ lệ hoạt động (≤80%)', d: '<b>Độ ổn định CTU</b> là phần trăm thời gian xe chạy bình thường không dừng lỗi nhỏ (95% nghĩa là dự phòng 5% thời gian sửa lỗi, trung bình 3 phút/lần). <b>Tỷ lệ hoạt động (%)</b> mỗi đội xe nên giữ <b>từ 80% trở xuống</b> để còn dư sức tải giờ cao điểm.' },
    { t: 'Sức chứa trạm K theo sheet Tổng hợp (lối thoát 600 mm)', d: '<b>Giá hông trái/phải (chừa lối thoát 600 mm)</b>: <b>TB 9 · Tối đa 11 thùng ngoài Cellcon/K</b>; <b>Bàn thao tác</b>: <b>TB 2 · Tối đa 3 Cellcon</b>; <b>trạm có Oricon</b> luôn để trống vị trí 1, 2, 3 (tầng dưới STD &amp; bên cao T1 giá cải tiến) để trả vỏ cho CTU; <b>trạm chỉ ngoài Oricon</b> được để thùng ở bên cao T1 giá cải tiến &amp; tầng dưới STD khoang trong (vỏ rỗng trả dưới gầm bàn).' },
    { t: 'Giá HAN_C棚, Baffa & máy tính Matecon', d: '<b>Giá HAN_C棚</b> là kệ trượt chứa 96 vỏ thùng HAN-CON rỗng; <b>Baffa</b> là băng tải đệm tại trạm phân loại vỏ nhựa (P) / kim loại (S) cạnh thang máy EV3; <b>Matecon ACR / CTU</b> là 2 máy tính điều phối lệnh ở đầu Nam băng tải kho AMS.' },
  ];

  el.innerHTML = `
    <div class="issues-hero">
      <div class="issues-hero-top">
        <div>
          <h2>${isJa ? '検討課題・未確定事項一覧（会議用）' : 'Danh sách điểm vấn đề cần giải quyết'}</h2>
          <p>${isJa
            ? `要求条件表（Dữ liệu mô phỏng 4 line 1 (2).xlsx）、レイアウト図（Total layout.2・Detail layout）、5日間シミュレーション（案B ${totalVehB}台）から抽出した12課題と、統一発注点基準（基本供給時間＋2×タクト 230秒）に基づく超高速${fastBCnt}品番の実運用検証です。`
            : `12 điểm vấn đề cần giải quyết và kiểm chứng thực tế nhóm mã tiêu thụ nhanh theo công thức ngưỡng gọi hàng chuẩn (Đường thông + 2×Takt = 230 s; ${fastBCnt} mã cần >1 thùng, ${leanB1BoxCnt} mã chỉ giữ 1 thùng; đối chiếu bảng yêu cầu Dữ liệu mô phỏng 4 line 1 (2).xlsx, Detail layout, Total layout.2 và mô phỏng 5 ngày ${totalVehB} xe).`}</p>
        </div>
        <div class="issues-kpis">
          <span class="issues-kpi-pill is-crit">${isJa ? `複数箱必要（案${issuesFastPlanMode}）：${allFast.length}品番（CTU ${ctuFastCnt}・AGV ${agvFastCnt}）` : `Cần >1 thùng (PA ${issuesFastPlanMode}): ${allFast.length} mã (${ctuFastCnt} CTU · ${agvFastCnt} AGV)`}</span>
          <span class="issues-kpi-pill is-warn">${isJa ? '要検討課題：12件（A4 / B4 / C4）' : 'Vấn đề cần bàn: 12 mục (A4 · B4 · C4)'}</span>
          <span class="issues-kpi-pill is-info">${isJa ? `確認済：${checkedCount}/${checklistItems.length}` : `Đã chốt họp: ${checkedCount}/${checklistItems.length}`}</span>
        </div>
      </div>
      <details class="issues-glossary" id="issues-glossary-box"${issuesGlossaryOpen ? ' open' : ''}>
        <summary>${isJa
          ? '用語と計算基準のかんたん解説（CTU 30m/分・AGV/AMM 25m/分・AGV即時混載100/200/300s・同一系統ルール・工程容量 最大3/11箱…）— クリックで開閉'
          : 'Giải thích nhanh các thuật ngữ & cách tính (CTU 30 m/phút, AGV/AMM 25 m/phút, AGV gom tức thời 100/200/300 s, cùng 1 nhánh, sức chứa K TB 2/9 · Max 3/11…) — Bấm để xem'}</summary>
        <dl class="glossary-grid">
          ${glossaryItems.map(g => `<div class="glossary-item"><dt>${g.t}</dt><dd>${g.d}</dd></div>`).join('')}
        </dl>
      </details>
    </div>

    ${q7CardHtml}

    <div class="card">
      <h2>${isJa
        ? `1. 複数箱の予備が必要な超高速品番一覧（${activePlanLblJa}：計 ${allFast.length}品番 ＝ CTU ${ctuFastCnt}・AGV ${agvFastCnt} / 残り ${lean1BoxCnt}品番は1箱保持）`
        : `1. Danh sách đủ ${allFast.length} mã tiêu thụ nhanh cần >1 thùng (${activePlanLblVi} · ${ctuFastCnt} CTU · ${agvFastCnt} AGV · còn lại ${lean1BoxCnt} mã chỉ giữ 1 thùng)`}</h2>
      <p class="lead">${isJa
        ? `統一発注点基準（要求条件の基本供給時間＋渋滞・異常余裕 2×タクト＝230秒）で計算すると、${activePlanLblJa} では全488品番中 ${lean1BoxCnt}品番（AMM 75品番を含む）が工程1箱保持となり、複数箱の予備が必要なのは ${allFast.length}品番のみです（うち ${fit3tCnt}品番は後方3段棚単体で収容可、${hotAuxCnt}品番は3段棚＋補助棚）。下のボタンで案A/B/Cの切替や3D再生比較ができます。`
        : `Tính theo công thức ngưỡng gọi hàng chuẩn (thời gian cấp đường thông đúng theo file dữ liệu mô phỏng + dự phòng kẹt đường & lỗi 2×Takt = 230 s), ở ${activePlanLblVi} có ${lean1BoxCnt}/488 mã (gồm toàn bộ 75 mã AMM và 127/127 mã FUSER) chỉ cần giữ 1 thùng trên công đoạn; chỉ ${allFast.length} mã tiêu thụ nhanh cần >1 thùng (trong đó ${fit3tCnt} mã xếp vừa gọn giá sau 3 tầng, ${hotAuxCnt} mã cần thêm giá phụ). Bấm chọn từng Phương án A / B / C hoặc chạy thử trực tiếp trên 3D/2D bên dưới.`}</p>
      <div class="issues-toolbar">
        <div class="issues-filter-group" role="group" aria-label="${isJa ? '車種で絞り込み' : 'Lọc theo loại xe'}">
          <button type="button" class="chip-btn" data-fast-mode="all" aria-pressed="${issuesFastModeFilter === 'all'}">${isJa ? `すべて (${allFast.length})` : `Tất cả (${allFast.length} mã)`}</button>
          <button type="button" class="chip-btn" data-fast-mode="CTU" aria-pressed="${issuesFastModeFilter === 'CTU'}">${isJa ? `CTU のみ (${ctuFastCnt})` : `Chỉ CTU (${ctuFastCnt} mã)`}</button>
          <button type="button" class="chip-btn" data-fast-mode="AGV" aria-pressed="${issuesFastModeFilter === 'AGV'}">${isJa ? `AGV のみ (${agvFastCnt})` : `Chỉ AGV (${agvFastCnt} mã)`}</button>
        </div>
        <div class="issues-filter-group" role="group" aria-label="${isJa ? '基準案を切替' : 'Chọn phương án đối chiếu'}">
          <button type="button" class="chip-btn" data-fast-plan="A" aria-pressed="${issuesFastPlanMode === 'A'}">${isJa ? `案A（CTU 100%・${fastA.length}品番）` : `Phương án A (CTU 100% · ${fastA.length} mã)`}</button>
          <button type="button" class="chip-btn" data-fast-plan="B" aria-pressed="${issuesFastPlanMode === 'B'}">${isJa ? `案B 推奨（CTU 95%・${fastB.length}品番）` : `Phương án B (CTU 95% · ${fastB.length} mã)`}</button>
          <button type="button" class="chip-btn" data-fast-plan="C" aria-pressed="${issuesFastPlanMode === 'C'}">${isJa ? `案C（CTU 90%・${fastC.length}品番）` : `Phương án C (CTU 90% · ${fastC.length} mã)`}</button>
        </div>
      </div>
      <div tabindex="0" role="region" aria-labelledby="fast-parts-cap" class="table-wrapper fast-table-wrap">
        <table class="fast-table">
          <caption id="fast-parts-cap">${isJa
            ? `対象 ${visibleFast.length}/${allFast.length} 品番（生産ペース 115秒/台・238台/日・CTU 30 m/分・AGV/AMM 25 m/分・${activePlanLblJa}）`
            : `Hiển thị ${visibleFast.length}/${allFast.length} mã tiêu thụ nhanh (nhịp 115 giây/máy · 238 máy/ngày · CTU 30 m/phút · AGV/AMM 25 m/phút · ${activePlanLblVi})`}</caption>
          <thead>
            <tr>
              <th class="num-col">#</th>
              <th>${isJa ? '車種' : 'Loại xe'}</th>
              <th>${isJa ? '品番・品名' : 'Mã & Tên linh kiện'}</th>
              <th>${isJa ? 'ライン・工程・STD' : 'Line · Công đoạn · Giá STD'}</th>
              <th>${isJa ? '入数・消費速度' : 'Đóng gói & Tiêu thụ'}</th>
              <th>${isJa ? '距離・供給所要時間' : 'Quãng đường & Thời gian cấp'}</th>
              <th>${isJa ? '推奨箱数・配置案' : 'Sức chứa & Bố trí giá'}</th>
              <th>${isJa ? '超過要因・条件' : 'Điều kiện vận hành'}</th>
              <th>${isJa ? '確認' : 'Xem'}</th>
            </tr>
          </thead>
          <tbody>${fastRowsHtml}</tbody>
        </table>
      </div>
      <div class="issues-proof-callout">
        ${isJa
          ? `<b>案B（${totalVehB}台）5日間×5試行の3条件比較：</b><br>
            ① <b>柔軟配置（1〜3段棚＋上位4工程補助棚）</b>：停止 <b>${fmt1(sFlex)}回</b>（0/5試行） · ② <b>後方3段棚のみ（CTU最大6箱・AGV最大5箱・補助棚なし）</b>：停止 <b>${fmt1(sThree)}回</b>（${sThreeSeeds}/${sThreeN}試行・${sThree === 0 ? `実レイアウトの3段棚で全${fastBCnt}品番を吸収可能` : 'ほぼ0停止だが上位工程の補助棚で0/5達成'}） · ③ <b>旧固定仮定（CTU 3箱・AGV 2箱）</b>：停止 <b>${fmt1(sRigid)}回</b>（5/5試行・開始 ${earlyRigidMin}分で初回停止）。`
          : `<b>Kết quả mô phỏng thực tế 5 ngày × 5 lượt cho ${fastBCnt} mã nhanh trên Phương án B (${totalVehB} xe):</b><br>
            ① <b>Linh hoạt theo ngày (1–3 tầng + giá phụ 4 trạm nóng)</b>: dừng <b>${fmt1(sFlex)} lần</b> (0/5 lượt) ·
            ② <b>Chỉ 1 giá sau 3 tầng (≤6 CTU / ≤5 AGV · chưa kê giá phụ)</b>: dừng <b>${fmt1(sThree)} lần</b> (${sThreeSeeds}/${sThreeN} lượt${sThree === 0 ? ' — chứng minh giá 3 tầng thực tế tại xưởng đã đủ gánh trọn nhóm mã nhanh' : ' — sát ngưỡng an toàn, cần thêm giá phụ ở 4 trạm nóng để đạt 0/5 tuyệt đối'}) ·
            ③ <b>Giả định cứng cũ (≤3 CTU / ≤2 AGV)</b>: dừng <b>${fmt1(sRigid)} lần</b> (5/5 lượt, dừng sớm nhất ở phút <b>${earlyRigidMin.replace('.', ',')}</b>).`}
        <div class="fast11-sim-bar">
          <button type="button" class="fast11-sim-btn is-ok" data-run-fast11="4line_recommended">${isJa ? '3D再生：柔軟配置（1〜3段＋補助棚・0停止）' : 'Chạy 3D: Linh hoạt theo ngày (1–3 tầng + giá phụ · 0 dừng)'}</button>
          <button type="button" class="fast11-sim-btn" data-run-fast11="fast11_three_tier">${isJa ? `3D再生：後方3段棚のみ（補助棚なし・${sThree === 0 ? '0停止' : `${fmt1(sThree)}回`}）` : `Chạy 3D: Chỉ 1 giá 3 tầng (chưa kê giá phụ · ${sThree === 0 ? '0 dừng' : `${fmt1(sThree)} lần`})`}</button>
          <button type="button" class="fast11-sim-btn is-crit" data-run-fast11="fast11_rigid">${isJa ? '3D再生：旧固定上限 3/2箱（停止を再現）' : 'Chạy 3D: Ép cứng 3/2 cũ (xem dừng line)'}</button>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="issues-toolbar" style="margin-block-end:4px;">
        <h2 style="margin:0;">${isJa ? '2. 解決が必要な12の課題' : '2. Chi tiết 12 điểm vấn đề cần giải quyết'}</h2>
        <div class="issues-filter-group" role="group" aria-label="${isJa ? '課題グループで絞り込み' : 'Lọc nhóm vấn đề'}">
          <button type="button" class="chip-btn" data-issue-grp="all" aria-pressed="${issuesGroupFilter === 'all'}">${isJa ? 'すべて (12)' : 'Tất cả (12)'}</button>
          <button type="button" class="chip-btn" data-issue-grp="A" aria-pressed="${issuesGroupFilter === 'A'}">${isJa ? 'A: 最優先 (4)' : 'Nhóm A: Chốt gấp (4)'}</button>
          <button type="button" class="chip-btn" data-issue-grp="B" aria-pressed="${issuesGroupFilter === 'B'}">${isJa ? 'B: 動線・設備 (4)' : 'Nhóm B: Mặt bằng (4)'}</button>
          <button type="button" class="chip-btn" data-issue-grp="C" aria-pressed="${issuesGroupFilter === 'C'}">${isJa ? 'C: 条件・運用 (4)' : 'Nhóm C: Điều kiện (4)'}</button>
        </div>
      </div>
      ${cardsSectionHtml}
    </div>

    <div class="card">
      <div class="issues-toolbar">
        <h2 style="margin:0;">${isJa ? '3. 会議で確認・決定する5項目（自動保存）' : '3. 5 mục cần chốt trong buổi họp (tự lưu trên máy)'}</h2>
        <button type="button" class="chip-btn" id="btn-issues-reset-chk">${isJa ? 'チェック解除' : 'Xóa dấu tích'}</button>
      </div>
      <ul class="checklist-list">
        ${checklistItems.map(it => {
          const done = issuesCheckedSet.has(it.id);
          return `<li><label class="checklist-item${done ? ' is-done' : ''}">
            <input type="checkbox" data-issue-chk="${it.id}"${done ? ' checked' : ''}>
            <span class="checklist-txt">${it.txt}</span>
          </label></li>`;
        }).join('')}
      </ul>
    </div>
  `;

  const glossEl = el.querySelector('#issues-glossary-box');
  if (glossEl) {
    glossEl.addEventListener('toggle', () => {
      issuesGlossaryOpen = glossEl.open;
    });
  }
  el.querySelectorAll('[data-fast-mode]').forEach(btn => {
    btn.addEventListener('click', () => {
      issuesFastModeFilter = btn.dataset.fastMode;
      renderIssues();
    });
  });
  el.querySelectorAll('[data-fast-plan]').forEach(btn => {
    btn.addEventListener('click', () => {
      issuesFastPlanMode = btn.dataset.fastPlan;
      renderIssues();
    });
  });
  el.querySelectorAll('[data-issue-grp]').forEach(btn => {
    btn.addEventListener('click', () => {
      issuesGroupFilter = btn.dataset.issueGrp;
      renderIssues();
    });
  });
  el.querySelectorAll('[data-issue-chk]').forEach(cb => {
    cb.addEventListener('change', () => {
      const cid = cb.dataset.issueChk;
      if (cb.checked) issuesCheckedSet.add(cid);
      else issuesCheckedSet.delete(cid);
      saveIssuesChecks();
      renderIssues();
    });
  });
  const rstBtn = el.querySelector('#btn-issues-reset-chk');
  if (rstBtn) {
    rstBtn.addEventListener('click', () => {
      issuesCheckedSet.clear();
      saveIssuesChecks();
      renderIssues();
    });
  }
  el.querySelectorAll('[data-jump-st]').forEach(btn => {
    btn.addEventListener('click', () => {
      const stKey = btn.dataset.jumpSt;
      const skuIdx = Number(btn.dataset.jumpSku);
      activateMainTab(document.getElementById('tab-3d'), false);
      selectStation(stKey, true, Number.isFinite(skuIdx) ? skuIdx : null, null, true);
    });
  });
  el.querySelectorAll('[data-run-fast11]').forEach(btn => {
    btn.addEventListener('click', async () => {
      const scKey = btn.dataset.runFast11;
      whatIfDirty = false;
      activateMainTab(document.getElementById('tab-3d'), false);
      await loadScenario(scKey);
      if (scKey === 'fast11_rigid' || scKey === 'pull_box_place_1box') {
        const sc = DES_TRACES && DES_TRACES.scenarios[scKey];
        if (sc && sc.first_stop_s !== null) {
          simTime = Math.min(sc.horizon_s, sc.first_stop_s + 10);
        }
      }
      selectStation('CONVEYING ASSY|STD6', true, null, null, scKey === 'pull_box_place_1box');
    });
  });
}

function renderGuide() {
  const el = document.getElementById('guide-inner');
  if (currentLang === 'ja') {
    el.innerHTML = `<div class="guide-grid">
      <div class="guide-card">
        <h2>1. 基本操作（30秒で再生）</h2>
        <ol class="guide-steps">
          <li>上部の <b>案の選択</b> から確認したい構成を選びます（初期表示は <b>案B（推奨）：59台</b>）。</li>
          <li><b>3D表示</b>（1:1実寸の工場立体表示・AMS縦8列ラック＋縦主コンベア2本＋各ライン中央通路直進）または <b>2D平面図</b>（動作が軽く、車両クリックが容易）を選びます。</li>
          <li>下部の青い <b>再生</b> ボタン（または <b>Space</b> キー）を押します。初期倍率はプレゼン見やすい <b>5x</b>（<b>1x～600x</b> 切替可）です。通常画面でも全画面でも <b>← / →</b> キーで <b>±5秒</b>（<b>Shift + ← / →</b> で <b>±60秒</b>）のコマ戻し・早送りができます。</li>
          <li>右欄の <b>状態カラー（チェックで抽出）</b> で <b>待機・渋滞</b> にチェックを入れると、1車線追越不可・2 m間隔保持の上で連なり待機する車両とタイムチャート上の待機区間だけを強調し、下の <b>待機・渋滞の内訳</b> で車種別％と主な渋滞箇所を確認できます。</li>
        </ol>
      </div>
      <div class="guide-card">
        <h2>2. マウス操作と主なボタン</h2>
        <ul class="guide-list">
          <li><span class="guide-key">3D表示</span><span>左ドラッグで回転、右ドラッグで平行移動、マウスホイールで拡大縮小できます。</span></li>
          <li><span class="guide-key">視点ボタン（6種）と全画面操作</span><span>3D画面の左上：工場全体、倉庫・コンベア、FUSER・CONV、DLP・IMAGE、HAN_C棚、工程クローズアップへ即座に移動します。右上の <b>全画面</b> ボタンを押すと下部に専用バー（再生/停止・-5s/+5s・倍率・シークバー・時刻）が表示され、<b>Space</b> で再生/一時停止、<b>← / →</b> で ±5秒（<b>Shift</b> で ±60秒）操作できます。</span></li>
          <li><span class="guide-key">1日目(月)～5日目(金)・STD棚在庫</span><span>再生バーで <b>1日目(月)～5日目(金)</b> の全5日間（136,850秒・実稼働7.6h/日）を切替可能。工場時刻 <b>07:45～17:15</b> の休憩（10:00–10:10、昼 11:30–12:30、15:00–15:10）はライン・車両とも同時停止します。<b>リアルタイム在庫</b> では80箇所のSTD棚が在庫状態（緑＝安全、黄＝発注点以下で搬送待ち＋車両への信号線、緑点滅＝供給直後、赤＝欠品）で変化し、棚クリックで品番別在庫と棚在庫の推移グラフを表示します。</span></li>
          <li><span class="guide-key">1日目初期在庫 3パターン</span><span>上部 <b>案の選択</b> および集計表の <b>1日目初期在庫</b> タブで <b>初期在庫=0（488品番空）</b>・<b>各1箱</b>・<b>安定在庫</b> の3パターンを比較できます。</span></li>
          <li><span class="guide-key">ACR / CTU / AGV / AMM</span><span>画面の右上：車種ごとの表示 / 非表示を切り替え、特定車種だけを追跡できます。</span></li>
          <li><span class="guide-key">UI非表示 / UIを再表示</span><span>画面の右上スイッチ（または <b>H</b> キー）：文字ラベル・ボタン・ダッシュボード・配車ラインを全て隠し、車両や箱の動きだけを全画面で観賞できます。右上のコンパクトバーから <b>AMS倉庫（1キー）</b>・<b>組立ライン（2キー）</b>・<b>AMSライン全体配置（3キー）</b> の3視点へ滑らかに移動でき、<b>UIを再表示</b>（または <b>H / Esc</b>）で元に戻せます。</span></li>
          <li><span class="guide-key">2D平面図</span><span>車両アイコンをクリックすると、右欄の <b>選択中の車両</b> に座標・積載箱数・現在の作業を表示します。</span></li>
          <li><span class="guide-key">1直平均 / 累計</span><span>円グラフ横のボタン：1直全体の平均稼働率と、07:45から現在時刻までの累計稼働率を切り替えます。</span></li>
          <li><span class="guide-key">停止時点へ</span><span>赤いボタンは欠品停止がある案（例：ACR 1 + CTU 1）のみ有効です。押すと初回停止時刻へ移動します。</span></li>
        </ul>
      </div>
      <div class="guide-card">
        <h2>3. 車両状態・STD棚の色分け</h2>
        <table class="guide-table"><tbody>
          <tr><th><span class="swatch" style="display:inline-block;background:var(--st-loaded)"></span> 黄（実車走行）</th><td>実箱を載せてライン側へ搬送中（またはACRが棚から出庫搬送中）。</td></tr>
          <tr><th><span class="swatch" style="display:inline-block;background:var(--st-empty)"></span> 橙（空車走行）</th><td>倉庫へ帰還中（空箱回収を含む）または次の積込場所へ移動中。</td></tr>
          <tr><th><span class="swatch" style="display:inline-block;background:var(--st-blocked)"></span> 青（待機・渋滞）</th><td>片道1車線での先行車待ち、シャッター通過待ち、またはCTU小停止の復旧中。</td></tr>
          <tr><th><span class="swatch" style="display:inline-block;background:var(--st-load)"></span> 紫（積込・供給）</th><td>STD棚での交換、テーブル下の空箱回収、昇降作業、またはピッキング待機中。</td></tr>
          <tr><th><span class="swatch" style="display:inline-block;background:var(--st-charge)"></span> 緑（充電中）</th><td>Total layout.2 記載の充電ポイントで各20秒充電：<b>青丸C（CTU・EV左側）</b>、<b>緑丸A（AMM・EV左側下方）</b>、<b>黄丸A（AGV・EV右側シャッター横）</b>、および<b>紫丸R（ACR Block 3・Block 2の2箇所、西側コンベア横）</b>。</td></tr>
          <tr><th><span class="swatch" style="display:inline-block;background:var(--st-idle)"></span> 灰（待機・空き）</th><td>次の供給指示を待っている空き状態。</td></tr>
          <tr><th>STD棚の色（負荷）</th><td>1直あたりの供給箱数：緑（10未満）、黄（10～25）、橙（25～50）、赤（50箱/直以上）。</td></tr>
        </tbody></table>
      </div>
      <div class="guide-card">
        <h2>4. 集計表の各列の見方</h2>
        <table class="guide-table"><tbody>
          <tr><th>ACR/CTU/AGV/AMM</th><td>各案に配置した車種ごとの車両台数。</td></tr>
          <tr><th>ACR / CTU / AGV / AMM %</th><td>1直のうち稼働している割合（走行・荷役・充電・待機を含む）。安全目安は80%以下です。</td></tr>
          <tr><th>車種（待機）</th><td>対象車種の状態内訳バー。右の数値はそのうち待機・渋滞・小停止が占める割合です。</td></tr>
          <tr><th>AGV(箱/回)</th><td>AGV 1周あたりの平均混載箱数（別工程のみ最大3箱）。</td></tr>
          <tr><th>AMM(個/回)</th><td>AMM 1周あたりのセルコン平均搬送個数（HAN-CON 1箱内に最大5または6個）。</td></tr>
          <tr><th>CTU待ち(95%)</th><td>オリコン供給要求のうち95%がこの時間以内にラインへ供給完了します。</td></tr>
          <tr><th>シャッター(往復)</th><td>共用シャッターの1時間あたり通過回数（出庫・帰還の往復合計）。</td></tr>
          <tr><th>ライン停止(5直)</th><td>5直連続稼働あたりの平均欠品回数と、5回試行中で停止が発生した回数。</td></tr>
        </tbody></table>
      </div>
      <div class="guide-card full">
        <h2>5. よく出る用語・計算基準のかんたん辞典</h2>
        <table class="guide-table"><tbody>
          <tr><th>基本供給時間 ＋ 2×タクト（230秒）</th><td><b>CTU（30 m/分）</b>：ACR 340s＋コンベア194s＋交換26s＋往路、<b>AGV（25 m/分）</b>：即時混載 k×100s（100/200/300s・300s待ちなし、安全上限300s）＋往路＋供給回収100s、<b>AMM（25 m/分）</b>：往路＋同一系統 k×127s（最大5個）。渋滞・異常余裕 <b>2×タクト（230秒）</b> を加算して発注点を決めています。</td></tr>
          <tr><th>発注点（呼出のしきい値）</th><td>次の1箱を自動呼出する残数の目安です。<b>切上げ((基本供給時間 + 230秒) ÷ 115秒/台) × 1台あたり使用数</b> で算出し、残数がこの値以下になると自動で車両を配車します。</td></tr>
          <tr><th>省スペース補充方式（PULL）</th><td>作業台に新しい箱を置いた時点から <b>115秒/台</b> ごとに残数を自動カウントダウンし、発注点に達したら＋1箱を呼出します。各品番をクリックすると直近実績便の動的所要時間と車両IDを確認できます。</td></tr>
          <tr><th>生産ペース（タクト 115秒/台）</th><td>各ラインが <b>115秒ごとに1台</b> 生産する速度です（実稼働7.6時間で <b>238台/日</b>、休憩10:00・昼11:30–12:30・15:00はラインと車両が同時停止）。</td></tr>
          <tr><th>4車種と3種類の箱（同一系統・即時混載）</th><td><b>ACR</b>（AMS倉庫内入出庫）、<b>CTU（30 m/分）</b>（<b>ORI-CON</b> を1対1搬送）、<b>AGV（25 m/分）</b>（<b>非ORI-CON</b> を同一系統・別工程のみ即時混載 100/200/300秒・待ちゼロ）、<b>AMM（25 m/分）</b>（小物箱 <b>CELL-CON</b> を同一系統のみ最大5個載せて搬送）。</td></tr>
          <tr><th>CTU稼働安定率（95%）と稼働率（≤80%）</th><td><b>CTU稼働安定率</b> は小停止（平均3分復旧）を除いた正常稼働割合（95%＝5%の小停止を想定）。各車種の <b>稼働率（%）</b> はピーク余裕を残すため <b>80%以下</b> を安全目安としています。</td></tr>
          <tr><th>工程容量基準（Tổng hợpシート）</th><td>両側ラック（左右・避難通路 <b>600 mm</b>）：<b>平均9・最大11箱/K（Cellcon除く）</b>、作業台：<b>平均2・最大3 Cellcon</b>。<b>ORI対応工程</b>はSTD下段と改良段差棚の高段1階（位置1・2・3）を空オリコン返却用に常時空け、<b>非ORI専用工程</b>は改良段差棚の高段1階・STD下段奥（位置2・3）に収納可（空箱は作業台下へ返却）。</td></tr>
          <tr><th>HAN_C棚・Baffa・Matecon PC</th><td><b>HAN_C棚</b> は空HAN-CON 96箱の重力スライド棚、<b>Baffa</b> はEV3横の空CELL-CON仕分け用バッファコンベア、<b>Matecon（ACR/CTU）</b> はAMSコンベア南端の制御PC 2台です。</td></tr>
        </tbody></table>
      </div>
      <div class="guide-card full">
        <h2>6. 12/17会議項目のクイック参照（どこを押せば見られるか）</h2>
        <table class="guide-table"><tbody>
          <tr><th>CTU・AMM・AGV の供給時間（分）と個別車両管理（B4）</th><td>右サイドバーの <b>⏱ 供給時間(分)</b> ボタン、または <b>集計表 → FUSER 1ライン対照・実績生産数 (12/17) → セクションB</b>（全体・ライン別・1周内訳・<b>表B4 個別車両ごとの稼働管理＋3D追従ボタン</b>）。<b>台数調整</b>タブの結果欄にも即時表示されます。</td></tr>
          <tr><th>停止原因の品番・工程・容量上限(11箱/K)</th><td>右サイドバーの <b>🔍 渋滞品番・上限</b> ボタン、または <b>集計表 → 12/17タブ → セクションC</b>。案別（案A・案B・案C・FUSER 1ライン）・ライン別の絞り込みや全品番展開に対応し、各行の <b>3D確認</b> ボタンで該当棚へ直行できます。Tổng hợp基準（平均9・最大11箱/K、Cellcon最大3箱）到達時の代替策一覧も併記しています。</td></tr>
          <tr><th>ライン停止対策（対策1・対策2）</th><td>上部タブの <b>ライン停止対策</b>（または右サイドバーの <b>🛠 ライン停止対策</b>）から、<b>対策1（朝一バッファ）</b>・<b>対策2（停止原因品番のみ倍率拡大）</b>を個別に試算し、そのまま3D/2Dで確認できます。</td></tr>
        </tbody></table>
      </div>
      <div class="guide-card full">
        <h2>7. 推奨の確認手順（約2分）</h2>
        <ol class="guide-steps">
          <li><b>推奨案の動きを確認（45秒）：</b>初期表示の <b>案B（推奨）：59台</b> のまま <b>3D表示</b> で倍率 <b>60x</b>・<b>再生</b> を押します。<b>待機・渋滞</b> にチェックを入れると、AGVの100秒/箱停車による DLP・CONVEYING・FUSER 中央通路の連なり待ちを確認できます。</li>
          <li><b>台数を自由に変えてそのまま3D/2Dで確認（30秒）：</b><b>台数調整</b> タブで <b>案A・案B・案C</b> を切り替えたり、各車種の <b>− / +</b> を1台ずつ動かすとブラウザ内で自動的に実シミュレーションが走り、<b>3D表示</b> や <b>2D平面図</b> で変更後の台数の動きをそのまま確認できます。</li>
          <li><b>集計表で条件を比較（45秒）：</b><b>集計表</b> タブの表1で <b>51台・59台・67台</b> および旧構成（19台）を比較します。入庫量やCTU不具合率の影響は、表2の <b>ACR入庫量</b>・<b>CTU稼働率・充電</b> タブで確認できます。</li>
        </ol>
        <p class="table-note">注記：このHTMLファイルを開くだけで、事前計算済みの5日分データ表示も、台数調整からのカスタム3D/2Dシミュレーションもすべてブラウザ内で完結します（インターネット接続や追加ソフト不要）。</p>
      </div>
    </div>`;
    return;
  }
  el.innerHTML = `<div class="guide-grid">
    <div class="guide-card">
      <h2>1. Cách mở và chạy nhanh (30 giây)</h2>
      <ol class="guide-steps">
        <li>Ở ô <b>Phương án</b> trên thanh đầu trang, chọn phương án muốn xem (mặc định đang mở sẵn <b>Phương án B đề xuất: 59 xe</b>).</li>
        <li>Chọn chế độ <b>Xem 3D</b> (đúng tỷ lệ 1:1 <code>Total layout.2</code>: kho AMS 8 dãy dọc + vòng băng tải thuận chiều kim đồng hồ ↻, thùng xuất nắp xanh dương / thùng nhập nắp xanh lá, 2 trạm sạc ACR + 3 điểm sạc CTU/AMM/AGV và 4 line chạy xuyên giữa) hoặc <b>Sơ đồ 2D</b> (nhẹ máy, dễ soi vị trí xe).</li>
        <li>Bấm nút xanh <b>Chạy</b> ở thanh điều khiển bên dưới (hoặc phím <b>Space</b>). Mặc định đang đặt tốc độ <b>5x</b> (phù hợp trình chiếu thực tế; có thể đổi <b>1x–600x</b>) để thấy xe nối đuôi trên đường 1 làn không vượt (giữ khoảng cách 2 m, tuyệt đối không xuyên nhau). Dùng phím <b>← / →</b> để tua lùi/tiến <b>5 giây</b> mô phỏng (giữ <b>Shift + ← / →</b> để tua <b>±60 giây</b>) ở cả màn hình thường lẫn toàn màn hình.</li>
        <li>Tích vào ô <b>Chờ đường / kẹt</b> ở khung <b>Ý nghĩa màu sắc</b> bên phải để làm nổi bật riêng các xe đang bị chờ trên bản đồ 2D/3D và lịch trình xe, đồng thời xem chi tiết <b>% kẹt đường, lỗi nhỏ CTU</b> và Top đoạn đường tắc nặng nhất ở khung ngay bên dưới.</li>
      </ol>
    </div>
    <div class="guide-card">
      <h2>2. Thao tác chuột và các nút chính</h2>
      <ul class="guide-list">
        <li><span class="guide-key">Xem 3D</span><span>Kéo chuột trái để xoay góc nhìn. Kéo chuột phải để trượt bản đồ. Cuộn con lăn chuột để phóng to hoặc thu nhỏ.</span></li>
        <li><span class="guide-key">6 nút góc nhìn &amp; Toàn màn hình</span><span>Góc trên khung 3D: bấm chuyển nhanh 6 góc nhìn hoặc bấm <b>Toàn màn hình</b> để phóng rộng kèm thanh điều khiển nổi ở đáy (Chạy/Dừng, -5s/+5s, tốc độ, thanh kéo, đồng hồ) và phím tắt <b>Space</b> (chạy/dừng), <b>← / →</b> (tua ±5 s), <b>Shift + ← / →</b> (tua ±60 s).</span></li>
        <li><span class="guide-key">Chọn Ngày 1 (T2)–Ngày 5 (T6) &amp; Tồn kho STD</span><span>Chọn <b>Ngày 1 (T2)</b> đến <b>Ngày 5 (T6)</b> ngay trên thanh phát (đủ 5 ngày = 136.850 s, đồng hồ khớp lịch xưởng <b>07:45–17:15</b>; các khung nghỉ 10:00–10:10, trưa 11:30–12:30, 15:00–15:10 dây chuyền và xe cùng tạm dừng). Chế độ <b>Tồn kho trực tiếp</b> tô màu 80 giá STD theo tồn thực tế (xanh an toàn, vàng chờ cấp kèm tia nối tới đúng xe đang chạy tới, chớp xanh vừa giao +1 thùng, đỏ cạn tồn); bấm vào bất kỳ giá STD nào để xem từng mã linh kiện và biểu đồ tồn kho trên giá.</span></li>
        <li><span class="guide-key">3 kịch bản tồn đầu Ngày 1</span><span>Chọn ngay ở ô <b>Phương án</b> hoặc tab <b>Tồn đầu Ngày 1</b> trong Bảng số liệu để so sánh <b>Đầu Ngày 1 = 0</b> (trống 488 mã, đo thời gian chờ khởi động), <b>Sẵn 1 thùng/mã</b> và <b>Đủ tồn kho ban đầu</b>.</span></li>
        <li><span class="guide-key">ACR / CTU / AGV / AMM</span><span>Nằm góc trên bên phải: bấm để ẩn hoặc hiện từng loại xe khi muốn soi riêng một đội.</span></li>
        <li><span class="guide-key">Ẩn giao diện / Hiện giao diện</span><span>Công tắc góc trên bên phải (hoặc phím <b>H</b>): tắt toàn bộ chữ, nút, bảng thông số, thẻ và dây gọi xe để chỉ nhìn vật thể di chuyển toàn màn hình; giữ lại thanh gọn ở góc trên bên phải để chuyển mượt giữa 3 góc trình chiếu <b>Góc kho AMS (phím 1)</b> · <b>Góc line (phím 2)</b> · <b>Tổng thể mặt bằng line AMS (phím 3)</b> và nút <b>Hiện giao diện</b> (hoặc bấm <b>H / Esc</b>) để bật lại giao diện.</span></li>
        <li><span class="guide-key">Sơ đồ 2D</span><span>Bấm trực tiếp vào một hình tròn xe bất kỳ để xem tọa độ, số thùng đầy/rỗng và việc xe đang làm ở khung <b>Xe đang chọn</b>.</span></li>
        <li><span class="guide-key">Cả ngày / Từ đầu ngày</span><span>Nút cạnh 4 biểu đồ tròn: chuyển đổi giữa tỷ lệ chạy tính cho cả ngày 7,6 giờ và tỷ lệ tính dồn từ 07:45 đến đúng giờ hiện tại.</span></li>
        <li><span class="guide-key">Đến lúc dừng line</span><span>Nút màu đỏ chỉ sáng ở phương án có xảy ra thiếu hàng (ví dụ: thử giảm số CTU trong <b>Thử chỉnh số xe</b> hoặc chọn <b>Đầu Ngày 1 = sẵn 1 thùng/mã</b>). Bấm vào sẽ nhảy thẳng tới đúng giây dây chuyền dừng đầu tiên.</span></li>
      </ul>
    </div>
    <div class="guide-card">
      <h2>3. Ý nghĩa màu trên xe và trên giá STD</h2>
      <table class="guide-table"><tbody>
        <tr><th><span class="swatch" style="display:inline-block;background:var(--st-loaded)"></span> Vàng (Đang chở hàng)</th><td>Xe đang mang thùng linh kiện đầy ra line (hoặc ACR đang lấy hàng từ kệ).</td></tr>
        <tr><th><span class="swatch" style="display:inline-block;background:var(--st-empty)"></span> Cam (Chạy không tải)</th><td>Xe đang quay về kho (có thể kèm vỏ rỗng) hoặc đi đón thùng mới.</td></tr>
        <tr><th><span class="swatch" style="display:inline-block;background:var(--st-blocked)"></span> Xanh dương (Chờ đường)</th><td>Xe đang dừng chờ xe phía trước trên đường 1 chiều, chờ qua cửa cuốn hoặc xử lý lỗi nhỏ.</td></tr>
        <tr><th><span class="swatch" style="display:inline-block;background:var(--st-load)"></span> Tím (Lấy / giao thùng)</th><td>Xe đang đổi thùng tại giá STD, lấy vỏ gầm bàn, nâng hạ hoặc chờ soạn hàng.</td></tr>
        <tr><th><span class="swatch" style="display:inline-block;background:var(--st-charge)"></span> Xanh lá (Đang sạc)</th><td>Xe sạc 20 giây đúng tại các điểm sạc trên <b>Total layout.2</b>: <b>vòng xanh dương C (CTU, trái EV)</b>, <b>vòng xanh lá A (AMM, dưới trái EV cạnh 4 Cellcon Rack)</b>, <b>vòng vàng A (AGV, trên phải EV sát cửa cuốn)</b> và <b>2 trạm sạc tím R của ACR (Block 3 &amp; Block 2, ngay phía trên cổng xuất sát băng tải Tây)</b>.</td></tr>
        <tr><th><span class="swatch" style="display:inline-block;background:var(--st-idle)"></span> Xám (Nghỉ tại bãi)</th><td>Xe rảnh, đang chờ lệnh gọi hàng mới.</td></tr>
        <tr><th>Màu ô giá STD</th><td>Lượng thùng giá STD đó nhận trong 1 ngày: xanh lá (dưới 10), vàng (10 đến 25), cam (25 đến 50), đỏ (từ 50 thùng/ngày trở lên).</td></tr>
      </tbody></table>
    </div>
    <div class="guide-card">
      <h2>4. Cách đọc các cột trong tab Bảng số liệu</h2>
      <table class="guide-table"><tbody>
        <tr><th>ACR/CTU/AGV/AMM</th><td>Số lượng từng loại xe trong phương án đang xét.</td></tr>
        <tr><th>ACR / CTU / AGV / AMM %</th><td>Phần trăm thời gian xe phải làm việc trong ngày (gồm cả chạy, giao nhận, sạc và chờ đường). Nên giữ từ 80% trở xuống để có độ dư an toàn.</td></tr>
        <tr><th>Loại xe (chờ)</th><td>Thanh màu chia tỷ lệ thời gian của loại xe đang theo dõi; con số bên cạnh là riêng phần % bị chờ đường hoặc dừng lỗi nhỏ.</td></tr>
        <tr><th>AGV (th/ch)</th><td>Số thùng ngoài Oricon trung bình 1 xe AGV chở được trong mỗi chuyến đi (tối đa 3 thùng khác công đoạn).</td></tr>
        <tr><th>AMM (hộp/ch)</th><td>Số hộp nhỏ Cellcon trung bình 1 xe AMM chở mỗi chuyến (tối đa 5 hoặc 6 hộp trong 1 thùng HAN-CON).</td></tr>
        <tr><th>Chờ CTU (95%)</th><td>95% số lần gọi thùng Oricon sẽ nhận được hàng trong khoảng thời gian này (tính từ lúc phát lệnh đến khi CTU giao xong).</td></tr>
        <tr><th>Cửa cuốn (2 chiều)</th><td>Tổng số lượt xe đi qua cửa cuốn chung mỗi giờ, đã cộng cả lượt ra xưởng lẫn lượt về kho.</td></tr>
        <tr><th>Dừng line (5 ngày)</th><td>Số lần thiếu hàng trung bình trong 5 ngày liên tiếp, kèm số lượt bị dừng trên tổng 5 lượt chạy thử (mục tiêu là Không dừng).</td></tr>
      </tbody></table>
    </div>
    <div class="guide-card full">
      <h2>5. Giải thích dễ hiểu các thuật ngữ &amp; cách tính trong mô phỏng</h2>
      <table class="guide-table"><tbody>
        <tr><th>Đường thông + 2×Takt (230 s)</th><td><b>CTU (30 m/phút)</b>: ACR 340s + Băng tải 194s + Đổi thùng 26s + Đi; <b>AGV (25 m/phút)</b>: Gom tức thời k×100s (100/200/300 s, không chờ 300 s, biên an toàn 300 s) + Đi + Cấp & thu vỏ 100s; <b>AMM (25 m/phút)</b>: Đi + Thao tác k×127s (chỉ gom cùng 1 nhánh ≤5 hộp). Cộng cố định <b>2×Takt (230 s)</b> dự phòng kẹt đường & lỗi.</td></tr>
        <tr><th>Ngưỡng gọi hàng</th><td>Số pcs linh kiện còn lại trên công đoạn để hệ thống tự động gọi thùng mới. Tính bằng: <b>Làm tròn lên((Đường thông + 230 s) ÷ 115 giây/máy) × số pcs/máy</b>. Khi tồn kho giảm tới mức này, xe sẽ tự xuất phát mang thêm 1 thùng.</td></tr>
        <tr><th>Gọi bù khi đặt thùng lên bàn (kéo bù / PULL)</th><td>Khi công nhân đặt thùng mới lên bàn thao tác, hệ thống bắt đầu đếm ngược số pcs còn lại theo nhịp <b>115 giây/máy</b> (chưa gọi xe ngay), tới ngưỡng mới gọi thêm 1 thùng. Bấm từng mã tại trạm K sẽ hiện chi tiết thời gian thực tế của chuyến giao gần nhất và đúng mã xe phụ trách.</td></tr>
        <tr><th>Nhịp sản xuất (Takt 115 giây/máy)</th><td>Cứ mỗi <b>115 giây</b>, mỗi dây chuyền lắp xong 1 máy thành phẩm (tương đương <b>238 máy/ngày</b> trong 7,6 giờ chạy thực tế; các khung nghỉ 10:00, trưa 11:30–12:30 và 15:00 dây chuyền và xe cùng tạm dừng).</td></tr>
        <tr><th>4 loại xe &amp; 3 loại thùng hàng (cùng 1 nhánh · gom tức thời)</th><td><b>ACR</b> (lấy/cất thùng trong kho AMS), <b>CTU (30 m/phút)</b> (chở thùng <b>Oricon</b> chạy 1 đổi 1), <b>AGV (25 m/phút)</b> (chở thùng <b>ngoài Oricon</b>, gom tức thời theo thời điểm 100/200/300 s không chờ 300 s, chỉ gom cùng 1 nhánh & khác công đoạn ≤3 thùng), <b>AMM (25 m/phút)</b> (chở hộp nhỏ <b>Cellcon</b> chỉ gom cùng 1 nhánh ≤5 hộp/chuyến).</td></tr>
        <tr><th>Độ ổn định CTU (95%) &amp; Tỷ lệ hoạt động (≤80%)</th><td><b>Độ ổn định CTU</b> là tỷ lệ thời gian xe chạy bình thường không gặp lỗi nhỏ (95% nghĩa là dự phòng 5% thời gian dừng sửa lỗi, trung bình 3 phút/lần). <b>Tỷ lệ hoạt động (%)</b> mỗi đội xe nên giữ từ <b>80% trở xuống</b> để còn dư công suất cho giờ cao điểm.</td></tr>
        <tr><th>Sức chứa trạm K theo sheet Tổng hợp</th><td><b>Giá hông trái/phải (lối thoát 600 mm)</b>: <b>TB 9 · Tối đa 11 thùng ngoài Cellcon/K</b>; <b>Bàn thao tác</b>: <b>TB 2 · Tối đa 3 Cellcon</b>; <b>trạm có Oricon</b> luôn để trống vị trí 1, 2, 3 (tầng dưới STD &amp; bên cao T1 giá cải tiến) để trả vỏ cho CTU; <b>trạm chỉ ngoài Oricon</b> được để thùng ở bên cao T1 giá cải tiến &amp; tầng dưới STD khoang trong (vỏ rỗng trả dưới gầm bàn).</td></tr>
        <tr><th>Giá HAN_C棚, Baffa &amp; Matecon</th><td><b>Giá HAN_C棚</b> là kệ trượt chứa 96 vỏ thùng HAN-CON rỗng; <b>Baffa</b> là băng tải đệm tại trạm phân loại vỏ nhựa (P) / kim loại (S) cạnh thang máy EV3; <b>Matecon ACR / CTU</b> là 2 máy tính điều phối lệnh ở đầu Nam băng tải kho AMS.</td></tr>
      </tbody></table>
    </div>
    <div class="guide-card full">
      <h2>6. Bấm vào đâu để xem nhanh các thông số quan trọng (Biên bản 17/12)?</h2>
      <table class="guide-table"><tbody>
        <tr><th>CTU / AMM / AGV cấp phát bao nhiêu phút &amp; bảng quản lý từng xe (B4)?</th><td>Bấm nút <b>⏱ Phút cấp hàng</b> ngay góc trên cột phải (hoặc mở <b>Bảng số liệu → Đối chiếu 1 line FUSER &amp; Sản lượng (17/12) → Mục B</b>): có đủ bảng tổng thể, theo từng line <code>FUSER / DLP / CONVEYING / IMAGE</code>, phân rã từng công đoạn (phút) và <b>Bảng B4 quản lý thời gian chạy từng xe cụ thể (ACR/CTU/AGV/AMM theo STT + nút Theo xe 3D)</b>. Tab <b>Thử chỉnh số xe</b> cũng hiển thị ngay 3 ô phút cấp phát.</td></tr>
        <tr><th>Tắc do linh kiện nào, ca thao tác nào &amp; tăng tối đa bao nhiêu thùng?</th><td>Bấm nút <b>🔍 Mã/K tắc &amp; trần</b> ngay cột phải (hoặc <b>Bảng số liệu → tab 17/12 → Mục C</b>): chọn theo từng phương án (PA A / PA B / PA C / 1 line FUSER), lọc theo dây chuyền, mặc định hiện Top 12 và bấm <b>Xem đủ tất cả 100%</b> để xem toàn bộ mã gây dừng kèm sức chứa theo sheet Tổng hợp (<b>TB 2 Cellcon &amp; 9 ngoài Cellcon · Tối đa 3 Cellcon &amp; 11 ngoài Cellcon/K, lối thoát 600 mm</b>), Top cặp K kẹt 1 làn, bấm <b>Soi 3D</b> để nhảy thẳng tới đúng vị trí, cùng hộp liệt kê giải pháp khi không đổi được mặt bằng. Ngoài ra bấm <b>Mục A2</b> (nhật ký từng đợt dừng) hoặc chạm thẳng vào dòng đỏ trên <b>biểu đồ Gantt</b> để xem đúng khoảnh khắc dừng line.</td></tr>
        <tr><th>Chạy riêng Đối sách 1 &amp; Đối sách 2 cho dừng line</th><td>Bấm tab <b>Đối sách dừng line</b> trên thanh đầu trang (hoặc nút <b>🛠 Đối sách dừng line</b> ở cột phải): bật/tắt độc lập hoặc kết hợp <b>Đối sách 1</b> (mô phỏng lượng thùng buffer đầu ngày tại các ca thao tác gây tắc) và <b>Đối sách 2</b> (tăng hệ số kẹt đường &amp; lỗi ×3…×8 Takt cho riêng nhóm mã gây lỗi, giữ nguyên ×2 Takt cho các mã còn lại), rồi bấm <b>Xem trực tiếp trên 3D</b>.</td></tr>
      </tbody></table>
    </div>
    <div class="guide-card full">
      <h2>7. Gợi ý trình tự xem nhanh (khoảng 2 phút)</h2>
      <ol class="guide-steps">
        <li><b>Xem phương án đề xuất (45 giây):</b> Giữ nguyên <b>Phương án B (Đề xuất): 59 xe</b> ở tab <b>Xem 3D</b> hoặc <b>Sơ đồ 2D</b>, bấm tốc độ <b>60x</b> rồi bấm <b>Chạy</b>. Tích vào ô <b>Chờ đường / kẹt</b> để nhìn rõ dòng xe nối đuôi sau AGV dừng 100 s/thùng dọc hành lang giữa DLP, CONVEYING và FUSER (tuyệt đối 0 xe xuyên nhau).</li>
        <li><b>Tự chỉnh số xe rồi xem thẳng trên 3D/2D (30 giây):</b> Chuyển sang tab <b>Thử chỉnh số xe</b>, bấm chọn nhanh <b>Phương án A / B / C</b> hoặc nhích từng nút <b>− / +</b> cho ACR, CTU, AGV, AMM. Trình duyệt sẽ tự chạy mô phỏng thật ngay lập tức; bấm <b>Xem trực tiếp trên 3D</b> hoặc <b>Sơ đồ 2D</b> là thấy ngay đúng số xe vừa chỉnh đang chạy trên xưởng.</li>
        <li><b>Mở bảng so sánh điều kiện (45 giây):</b> Chuyển sang tab <b>Bảng số liệu</b>. Bảng 1 so sánh ngay 3 phương án <b>51, 59 và 67 xe</b> cùng cấu hình thử cũ (19 xe). Khi cần xem rõ lý do số ACR đổi từ 9 lên 18 xe hoặc ảnh hưởng lỗi CTU, bấm vào hai thẻ <b>Nhập kho ACR</b> và <b>Tỷ lệ lỗi và sạc CTU</b> ở bảng 2.</li>
      </ol>
      <p class="table-note">Lưu ý: Chỉ cần mở trực tiếp file HTML này bằng trình duyệt (không cần mạng internet, không cần cài thêm phần mềm hay gõ lệnh) là xem đầy đủ 3D/2D và tự chỉnh số xe mô phỏng trực tiếp.</p>
    </div>
  </div>`;
}

function applyLanguage(lang, rerender = true) {
  currentLang = lang === 'ja' ? 'ja' : 'vi';
  try { localStorage.setItem('ams_replay_lang', currentLang); } catch (_err) { /* ignore private storage error */ }
  document.documentElement.lang = currentLang;
  const ui = tUI();
  document.title = ui.docTitle;
  document.getElementById('btn-lang-vi').setAttribute('aria-pressed', currentLang === 'vi' ? 'true' : 'false');
  document.getElementById('btn-lang-ja').setAttribute('aria-pressed', currentLang === 'ja' ? 'true' : 'false');
  document.getElementById('brand-title').textContent = ui.brandTitle;
  document.getElementById('brand-sub').textContent = ui.brandSub;
  document.getElementById('lbl-scenario').textContent = ui.lblScenario;
  const lmSw = document.getElementById('line-mode-switch');
  if (lmSw) lmSw.setAttribute('aria-label', ui.lineModeAria);
  const bM4 = document.getElementById('btn-mode-4line');
  if (bM4) { bM4.textContent = ui.btnMode4Line; bM4.title = ui.btnMode4LineTitle; }
  const bMF = document.getElementById('btn-mode-fuser');
  if (bMF) { bMF.textContent = ui.btnModeFuser; bMF.title = ui.btnModeFuserTitle; }
  const bKb = document.getElementById('btn-toggle-kanban');
  if (bKb) { bKb.textContent = ui.btnToggleKanban; bKb.title = ui.btnToggleKanbanTitle; }
  const hKb = document.getElementById('hdr-kanban');
  if (hKb) hKb.textContent = ui.hdrKanban;
  document.getElementById('tab-3d').textContent = ui.tab3d;
  document.getElementById('tab-2d').textContent = ui.tab2d;
  document.getElementById('tab-whatif').textContent = ui.tabWhatif;
  const tabCmEl = document.getElementById('tab-countermeasures');
  if (tabCmEl) tabCmEl.textContent = ui.tabCountermeasures;
  document.getElementById('tab-analytics').textContent = ui.tabAnalytics;
  document.getElementById('tab-issues').textContent = ui.tabIssues;
  document.getElementById('tab-guide').textContent = ui.tabGuide;
  const qnWrap = document.getElementById('quick-nav-17');
  if (qnWrap) qnWrap.setAttribute('aria-label', ui.qnavAria);
  const bQDel = document.getElementById('btn-jump-delivery');
  if (bQDel) { bQDel.textContent = ui.qnavDelivery; bQDel.title = ui.qnavDeliveryTitle; }
  const bQRc = document.getElementById('btn-jump-rootcause');
  if (bQRc) { bQRc.textContent = ui.qnavRootcause; bQRc.title = ui.qnavRootcauseTitle; }
  const bQCm = document.getElementById('btn-jump-cm');
  if (bQCm) { bQCm.textContent = ui.qnavCm; bQCm.title = ui.qnavCmTitle; }
  document.getElementById('fb-title').textContent = ui.fbTitle;
  document.getElementById('fb-desc').innerHTML = ui.fbDesc;
  document.getElementById('btn-switch-2d').textContent = ui.btnSwitch2d;
  document.querySelectorAll('#cam-presets [data-cam]').forEach(btn => {
    const k = btn.dataset.cam;
    if (ui.cams[k]) btn.textContent = ui.cams[k];
  });
  document.querySelectorAll('#fleet-filters [data-fleet]').forEach(btn => {
    btn.title = ui.fleetTitle(btn.dataset.fleet);
  });
  document.getElementById('btn-std-inv').textContent = ui.btnStdInv;
  document.getElementById('btn-std-heat').textContent = ui.btnStdHeat;
  const alertBtn = document.getElementById('btn-toggle-alerts');
  if (alertBtn) {
    alertBtn.textContent = ui.btnToggleAlerts;
    alertBtn.title = ui.btnToggleAlertsTitle;
  }
  const measBtn = document.getElementById('btn-measure');
  if (measBtn) {
    measBtn.textContent = ui.btnMeasure;
    measBtn.title = ui.btnMeasureTitle;
  }
  const bMLen = document.getElementById('btn-meas-len');
  if (bMLen) bMLen.textContent = ui.btnMeasLen;
  const bMArea = document.getElementById('btn-meas-area');
  if (bMArea) bMArea.textContent = ui.btnMeasArea;
  const bMUndo = document.getElementById('btn-meas-undo');
  if (bMUndo) { bMUndo.textContent = ui.btnMeasUndo; bMUndo.title = ui.btnMeasUndoTitle; }
  const bMClr = document.getElementById('btn-meas-clear');
  if (bMClr) bMClr.textContent = ui.btnMeasClear;
  populateMeasurePresets();
  updateMeasureHint();
  rebuildMeasure3D();
  const cleanBtn = document.getElementById('btn-clean-view');
  if (cleanBtn) {
    const lbl = cleanBtn.querySelector('.btn-lbl');
    if (lbl) lbl.textContent = ui.btnCleanView;
    cleanBtn.title = ui.btnCleanViewTitle;
  }
  const restoreBtn = document.getElementById('btn-clean-restore');
  if (restoreBtn) {
    const lbl = restoreBtn.querySelector('.btn-lbl');
    if (lbl) lbl.textContent = ui.btnCleanRestore;
    restoreBtn.title = ui.btnCleanRestoreTitle;
  }
  const cleanBar = document.getElementById('clean-view-bar');
  if (cleanBar) cleanBar.setAttribute('aria-label', ui.cleanBarLabel);
  const cleanCamGrp = document.getElementById('clean-cam-group');
  if (cleanCamGrp) cleanCamGrp.setAttribute('aria-label', ui.cleanCamGroupLabel);
  const btnKho = document.getElementById('btn-clean-cam-kho');
  if (btnKho) {
    const lbl = btnKho.querySelector('.btn-lbl');
    if (lbl) lbl.textContent = ui.btnCleanCamKho;
    btnKho.title = ui.btnCleanCamKhoTitle;
  }
  const btnLine = document.getElementById('btn-clean-cam-line');
  if (btnLine) {
    const lbl = btnLine.querySelector('.btn-lbl');
    if (lbl) lbl.textContent = ui.btnCleanCamLine;
    btnLine.title = ui.btnCleanCamLineTitle;
  }
  const btnOverview = document.getElementById('btn-clean-cam-overview');
  if (btnOverview) {
    const lbl = btnOverview.querySelector('.btn-lbl');
    if (lbl) lbl.textContent = ui.btnCleanCamOverview;
    btnOverview.title = ui.btnCleanCamOverviewTitle;
  }
  const btnCleanTourEl = document.getElementById('btn-clean-cam-tour');
  if (btnCleanTourEl) btnCleanTourEl.title = ui.btnCleanCamTourTitle;
  const btnCleanFollowEl = document.getElementById('btn-clean-cam-follow');
  if (btnCleanFollowEl) {
    const lbl = btnCleanFollowEl.querySelector('.btn-lbl');
    if (lbl) lbl.textContent = ui.btnCleanCamFollow;
    btnCleanFollowEl.title = ui.btnCleanCamFollowTitle;
  }
  const btnHudTourEl = document.getElementById('btn-hud-tour');
  if (btnHudTourEl) btnHudTourEl.title = ui.btnCleanCamTourTitle;
  const btnHudFollowEl = document.getElementById('btn-hud-follow');
  if (btnHudFollowEl) {
    btnHudFollowEl.textContent = ui.btnHudFollow;
    btnHudFollowEl.title = ui.btnCleanCamFollowTitle;
  }
  const vcamDock = document.getElementById('veh-cam-dock');
  if (vcamDock) vcamDock.setAttribute('aria-label', ui.vcamDockLabel);
  const vcam3 = document.getElementById('btn-vcam-3rd');
  if (vcam3) { vcam3.textContent = ui.vcam3rd; vcam3.title = ui.vcam3rdTitle; }
  const vcam1 = document.getElementById('btn-vcam-1st');
  if (vcam1) { vcam1.textContent = ui.vcam1st; vcam1.title = ui.vcam1stTitle; }
  const vcamP = document.getElementById('btn-vcam-prev');
  if (vcamP) vcamP.title = ui.vcamPrevTitle;
  const vcamN = document.getElementById('btn-vcam-next');
  if (vcamN) vcamN.title = ui.vcamNextTitle;
  const vcamC = document.getElementById('btn-vcam-close');
  if (vcamC) vcamC.title = ui.vcamCloseTitle;
  syncCleanCamButtons();
  const fsBtn = document.getElementById('btn-fullscreen');
  const isFs = Boolean(document.fullscreenElement === stageCardEl || stageCardEl.classList.contains('is-fullscreen'));
  if (fsBtn) fsBtn.textContent = isFs ? ui.btnExitFullscreen : ui.btnFullscreen;
  document.getElementById('hdr-watchlist').textContent = ui.hdrWatchlist;
  document.getElementById('hdr-std-insp').textContent = ui.hdrStdInsp;
  if (activeMateconId) renderMateconPop(lastEvalMap);
  if (stationPopOpen && DES_TRACES) renderStationPop(DES_TRACES.scenarios[currentKey]);
  document.getElementById('btn-saw-scope').textContent = sawtoothAllShifts ? ui.btnSawAll : ui.btnSawShift;
  document.getElementById('lbl-kpi-total').textContent = ui.lblKpiTotal;
  document.getElementById('lbl-kpi-stop').textContent = ui.lblKpiStop;
  document.getElementById('lbl-kpi-door').textContent = ui.lblKpiDoor;
  document.getElementById('lbl-kpi-moving').textContent = ui.lblKpiMoving;
  document.getElementById('hdr-util').textContent = ui.hdrUtil;
  const donutBtn = document.getElementById('btn-donut-mode');
  donutBtn.textContent = donutCumMode ? ui.donutCum : ui.donutAll;
  donutBtn.title = ui.donutTitle;
  const donutHint = document.getElementById('donut-hint');
  if (donutHint) donutHint.textContent = ui.donutHint;
  document.getElementById('hdr-legend').textContent = ui.hdrLegend;
  document.getElementById('btn-state-all').textContent = ui.btnStateAll;
  document.getElementById('hdr-blocking').textContent = ui.hdrBlocking;
  document.querySelectorAll('#legend-grid .legend-item').forEach((item, idx) => {
    const labelSpan = item.querySelector('span:last-child');
    if (labelSpan && ui.legendItems[idx]) labelSpan.textContent = ui.legendItems[idx];
  });
  syncLegendFilterUI();
  document.getElementById('hdr-inspector').textContent = ui.hdrInspector;
  syncPlayButtons();
  for (const id of ['btn-rew', 'fs-btn-rew']) {
    const b = document.getElementById(id);
    if (b) b.title = ui.btnRewTitle;
  }
  for (const id of ['btn-fwd', 'fs-btn-fwd']) {
    const b = document.getElementById(id);
    if (b) b.title = ui.btnFwdTitle;
  }
  const fsBarEl = document.getElementById('fs-playback-bar');
  if (fsBarEl) fsBarEl.setAttribute('aria-label', ui.fsBarAria);
  const fsHintEl = document.getElementById('fs-kbd-hint');
  if (fsHintEl) fsHintEl.textContent = ui.fsKbdHint;
  const fsClkEl = document.getElementById('fs-clock-readout');
  if (fsClkEl) fsClkEl.title = ui.clockTitle;
  document.getElementById('btn-reset').textContent = ui.btnReset;
  const jumpBtn = document.getElementById('btn-jump-stop');
  jumpBtn.textContent = ui.btnJumpStop;
  jumpBtn.title = ui.btnJumpTitle;
  document.getElementById('hdr-gantt').textContent = ui.hdrGantt;
  document.getElementById('clock-readout').title = ui.clockTitle;
  stageTipEl.textContent = activeView === '2d' ? ui.tip2d : ui.tip3d;
  document.getElementById('hdr-sens').textContent = ui.hdrSens;
  document.getElementById('lead-sens').textContent = ui.leadSens;
  for (const [id, txt] of Object.entries(ui.stabs)) {
    const b = document.getElementById(id);
    if (b) b.textContent = txt;
  }
  populateScenarioSelect();
  populateAnalytics();
  renderWhatIf();
  if (typeof renderCountermeasures === 'function') renderCountermeasures();
  renderIssues();
  renderGuide();
  syncShiftButtons();
  map2dBgDirty = true;
  ganttDirty = true;
  if (threeOk) update3DLabelsText();
  if (!threeOk) document.getElementById('hud-activity').textContent = ui.webglErrHud;
  if (rerender && DES_TRACES) {
    renderTelemetryStatic();
    renderFrame(true);
  }
}

document.querySelectorAll('[data-lang]').forEach(btn => {
  btn.addEventListener('click', () => applyLanguage(btn.dataset.lang, true));
});

document.querySelectorAll('#legend-grid input[type="checkbox"]').forEach(cb => {
  cb.addEventListener('change', () => {
    const idx = Number(cb.dataset.stateIdx);
    if (cb.checked) selectedStates.add(idx);
    else selectedStates.delete(idx);
    syncLegendFilterUI();
    ganttDirty = true;
    renderFrame(true);
  });
});

document.getElementById('btn-state-all').addEventListener('click', () => {
  selectedStates.clear();
  syncLegendFilterUI();
  ganttDirty = true;
  renderFrame(true);
});

async function bootApp() {
  const glbNames = Object.keys(GLB_B64);
  const [rep, meta, glbArr] = await Promise.all([
    decodeGzJson(DES_REPORT_GZ_B64),
    decodeGzJson(DES_TRACES_META_GZ_B64),
    Promise.all(glbNames.map(k => decodeGzBytes(GLB_B64[k]))),
  ]);
  for (let i = 0; i < glbNames.length; i++) glbBytesMap[glbNames[i]] = glbArr[i];
  DES_REPORT = rep;
  DES_TRACES = { ...meta, scenarios: {} };
  NOTE_POOL = DES_TRACES.note_pool || [];
  STATES = DES_TRACES.states;
  STATE_COLORS = STATES.map(s => DES_TRACES.colors[s]);
  const allKeys = Object.keys(DES_SCENARIO_GZ_B64).concat(Object.keys(VIRTUAL_SCENARIO_CFGS));
  SCENARIO_KEYS = SCENARIO_ORDER.filter(k => (k in DES_SCENARIO_GZ_B64) || (k in VIRTUAL_SCENARIO_CFGS))
    .concat(allKeys.filter(k => !SCENARIO_ORDER.includes(k)));
  currentKey = SCENARIO_KEYS.includes('4line_recommended') ? '4line_recommended' : SCENARIO_KEYS[0];

  // Populate stationByKey independently of WebGL availability
  for (const st of (DES_TRACES.geometry.stations || [])) {
    const isSouth = st.std_num <= 10;
    const zRack = st.rack_z !== undefined ? st.rack_z : (isSouth ? st.z + 1.35 : st.z - 1.35);
    const stKey = `${st.unit}|${st.std}`;
    stationByKey[stKey] = { ...st, rackZ: zRack, stKey };
  }

  init3D();
  applyLanguage(currentLang, false);
  await loadScenario(currentKey);
  requestAnimationFrame(tick);
}

bootApp().catch(err => {
  console.error('Boot error:', err);
  document.getElementById('hud-activity').textContent = 'Lỗi giải nén dữ liệu: ' + String(err);
});
