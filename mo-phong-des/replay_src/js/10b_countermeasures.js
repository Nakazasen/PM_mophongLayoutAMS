// ---------------------------------------------------------------------------
// Dedicated Line-Stop Countermeasures Simulator (DS1: Morning Pre-Stage & DS2: Targeted Fault-Part Buffer)
// ---------------------------------------------------------------------------
const cmState = {
  ds1_enabled: false,
  ds1_hours: 3.8,
  ds1_top_pairs: 6,
  ds1_modes: 'AGV', // 'AGV' | 'AGV_CTU'
  ds2_enabled: true,
  ds2_takts: 6,
  ds2_scope: 'all', // 'all' | 'top25' | 'top15'
  agv_bay: false,
  n_shifts: 1,
};

const CM_PRESETS = {
  base: { ds1_enabled: false, ds1_hours: 3.8, ds1_top_pairs: 6, ds1_modes: 'AGV', ds2_enabled: false, ds2_takts: 2, ds2_scope: 'all', agv_bay: false },
  ds1_half: { ds1_enabled: true, ds1_hours: 3.8, ds1_top_pairs: 6, ds1_modes: 'AGV', ds2_enabled: false, ds2_takts: 2, ds2_scope: 'all', agv_bay: false },
  ds1_full: { ds1_enabled: true, ds1_hours: 7.6, ds1_top_pairs: 6, ds1_modes: 'AGV', ds2_enabled: false, ds2_takts: 2, ds2_scope: 'all', agv_bay: false },
  ds2_x6: { ds1_enabled: false, ds1_hours: 3.8, ds1_top_pairs: 6, ds1_modes: 'AGV', ds2_enabled: true, ds2_takts: 6, ds2_scope: 'all', agv_bay: false },
  combo: { ds1_enabled: true, ds1_hours: 3.8, ds1_top_pairs: 6, ds1_modes: 'AGV', ds2_enabled: true, ds2_takts: 6, ds2_scope: 'all', agv_bay: false },
};

let cmShellLang = '';
let cmSimBusy = false;
let cmLiveSnapshot = null; // { sig, elapsed_s, summary, n_shifts, trace }

function _cmSignature(st) {
  return [
    st.ds1_enabled ? 1 : 0, st.ds1_hours, st.ds1_top_pairs, st.ds1_modes,
    st.ds2_enabled ? 1 : 0, st.ds2_takts, st.ds2_scope,
    st.agv_bay ? 1 : 0, st.n_shifts,
  ].join('|');
}

function _cmActivePreset(st) {
  for (const [k, p] of Object.entries(CM_PRESETS)) {
    const ds1Same = st.ds1_enabled === p.ds1_enabled && (!st.ds1_enabled || (Math.abs(st.ds1_hours - p.ds1_hours) < 0.05 && st.ds1_top_pairs === p.ds1_top_pairs && st.ds1_modes === p.ds1_modes));
    const ds2Same = st.ds2_enabled === p.ds2_enabled && (!st.ds2_enabled || (st.ds2_takts === p.ds2_takts && st.ds2_scope === p.ds2_scope));
    if (ds1Same && ds2Same && st.agv_bay === p.agv_bay) return k;
  }
  return '';
}

function _cmGetBasePkgB() {
  const pkgs = (DES_REPORT && DES_REPORT.packages) || [];
  return pkgs.find(p => p.key === '4line_recommended') || null;
}

function _cmBuildPlans(st) {
  const pkgB = _cmGetBasePkgB();
  const rc = (pkgB && pkgB.aux && pkgB.aux.root_cause) || { top_stop_skus: [], all_fault_part_nos: [], top_blocking_stations: [] };
  const rawSkus = (DES_TRACES && DES_TRACES.skus) || [];
  const skuSim = (DES_TRACES && DES_TRACES.sku_sim) || [];
  const taktS = 115.0;
  const ctuSpd = 30.0 / 60.0;
  const agvAmmSpd = 30.0 / 60.0;
  const shiftH = 27370.0 / 3600.0;

  // Compute baseline side-rack CTU+AGV boxes per (unit|std) for capacity check (Ave 9, Max 10 non-Cellcon)
  const baseStationBoxes = {};
  const skuInfoByPart = new Map();
  for (let i = 0; i < rawSkus.length; i++) {
    const r = rawSkus[i];
    const sm = skuSim[i] || [100, 100, `K${r[4]}`, 0, 1];
    const modeIdx = r[5];
    const mode = MODE_NAMES[modeIdx] || 'CTU';
    const usage = r[6];
    const qtyBox = r[7];
    const goM = sm[0];
    const procK = sm[2] || `K${r[4]}`;
    const boxesDay = sm[4] !== undefined ? sm[4] : (238.0 * usage / Math.max(1e-6, qtyBox));
    const secPerBox = (qtyBox / Math.max(1e-6, usage)) * taktS;
    const goS = modeIdx === 0
      ? (goM / ctuSpd)
      : ((modeIdx === 1 ? Math.max(40.0, goM) : goM) / agvAmmSpd);
    const baseLt = modeIdx === 0
      ? (340.0 + 194.0 + 13.0 + goS + 13.0)
      : (modeIdx === 1 ? (100.0 + goS + 100.0) : (goS + 127.0));
    const pol2 = computeSkuPullPolicyJS(modeIdx, usage, qtyBox, secPerBox, baseLt, {
      taktS, pullTriggerMode: 'box_place', rackPolicy: 'flexible', delayMarginTakts: 2.0,
      acrCycleS: 340.0, agvBatchWinS: 100.0, ctuAvail: 0.95,
    });
    const stKey = `${r[2]}|${r[3]}`;
    if (modeIdx === 0 || modeIdx === 1) {
      baseStationBoxes[stKey] = (baseStationBoxes[stKey] || 0) + pol2.maxB;
    }
    skuInfoByPart.set(r[0], {
      idx: i, partNo: r[0], partName: r[1], unit: r[2], std: r[3], stdNum: r[4],
      procK, stKey, modeIdx, mode, usage, qtyBox, goM, boxesDay, secPerBox, baseLt,
      pol2,
    });
  }

  // --- Countermeasure 1 (DS1): Morning pre-stage buffer at bottleneck K-pairs ---
  const ds1Overrides = [];
  const ds1StationsMap = new Map();
  let ds1TotalBoxes = 0;
  if (st.ds1_enabled && st.ds1_hours > 0.01) {
    const topPairs = (rc.top_blocking_stations || []).slice(0, st.ds1_top_pairs);
    const pairDefs = topPairs.map(item => ({
      unit: item.unit,
      pairK: item.pair_k,
      blockMinDay: Number(item.block_min_day || 0),
      ks: new Set(String(item.pair_k || '').split('/').map(tok => Number(tok.replace(/^K/i, ''))).filter(Number.isFinite)),
    }));
    const frac = Math.max(0, Math.min(1, st.ds1_hours / shiftH));
    const allowCtu = st.ds1_modes === 'AGV_CTU';
    for (const info of skuInfoByPart.values()) {
      if (info.mode !== 'AGV' && !(allowCtu && info.mode === 'CTU')) continue;
      let matched = null;
      for (const pd of pairDefs) {
        if (pd.unit === info.unit && pd.ks.has(info.stdNum)) { matched = pd; break; }
      }
      if (!matched) continue;
      const addB = Math.max(1, Math.ceil(info.boxesDay * frac));
      ds1Overrides.push([info.partNo, addB]);
      ds1TotalBoxes += addB;
      let stRec = ds1StationsMap.get(info.stKey);
      if (!stRec) {
        stRec = {
          unit: info.unit, std: info.std, procK: info.procK, stKey: info.stKey,
          pairK: matched.pairK, blockMinDay: matched.blockMinDay,
          skuCount: 0, boxesDay: 0, prestageBoxes: 0,
          baseRackBoxes: baseStationBoxes[info.stKey] || 0,
        };
        ds1StationsMap.set(info.stKey, stRec);
      }
      stRec.skuCount += 1;
      stRec.boxesDay += info.boxesDay;
      stRec.prestageBoxes += addB;
    }
  }
  const ds1Stations = Array.from(ds1StationsMap.values()).sort((a, b) => b.prestageBoxes - a.prestageBoxes);

  // --- Countermeasure 2 (DS2): Targeted fault-part delay multiplier (keep healthy parts at x2 Takt) ---
  const ds2Overrides = [];
  const ds2Rows = [];
  let ds2ExtraBoxes = 0;
  let ds2SameBoxCnt = 0;
  const stopMinByPart = new Map();
  for (const x of (rc.top_stop_skus || [])) stopMinByPart.set(x.part_no, Number(x.stop_min_day || 0));
  const rawFaultList = (Array.isArray(rc.all_fault_part_nos) && rc.all_fault_part_nos.length)
    ? rc.all_fault_part_nos.slice()
    : (rc.top_stop_skus || []).filter(x => Number(x.stop_min_day || 0) > 0).map(x => x.part_no);
  const scopeLimit = st.ds2_scope === 'top15' ? 15 : (st.ds2_scope === 'top25' ? 25 : rawFaultList.length);
  const selectedFaults = (st.ds2_enabled && st.ds2_takts > 2.01) ? rawFaultList.slice(0, scopeLimit) : [];
  for (const partNo of selectedFaults) {
    const info = skuInfoByPart.get(partNo);
    if (!info) continue;
    const polK = computeSkuPullPolicyJS(info.modeIdx, info.usage, info.qtyBox, info.secPerBox, info.baseLt, {
      taktS, pullTriggerMode: 'box_place', rackPolicy: 'flexible', delayMarginTakts: st.ds2_takts,
      acrCycleS: 340.0, agvBatchWinS: 100.0, ctuAvail: 0.95,
    });
    ds2Overrides.push([partNo, Number(st.ds2_takts)]);
    const dBox = polK.maxB - info.pol2.maxB;
    ds2ExtraBoxes += dBox;
    if (dBox === 0) ds2SameBoxCnt += 1;
    ds2Rows.push({
      idx: info.idx, partNo, partName: info.partName, unit: info.unit, std: info.std, procK: info.procK,
      stKey: info.stKey, mode: info.mode,
      stopMinDay: stopMinByPart.get(partNo) || 0,
      oldRop: info.pol2.rop, newRop: polK.rop,
      oldBoxes: info.pol2.maxB, newBoxes: polK.maxB, deltaBoxes: dBox,
    });
  }
  ds2Rows.sort((a, b) => (b.stopMinDay - a.stopMinDay) || (b.deltaBoxes - a.deltaBoxes));

  return {
    totalSkus: rawSkus.length || 488,
    totalFaultPool: rawFaultList.length,
    ds1Overrides,
    ds1TotalBoxes,
    ds1Stations,
    ds2Overrides,
    ds2Rows,
    ds2ExtraBoxes,
    ds2SameBoxCnt,
  };
}

function _cmFindPrecomputedRecord(st) {
  const pkgB = _cmGetBasePkgB();
  const q9 = (DES_REPORT && DES_REPORT.sensitivity && DES_REPORT.sensitivity.q9_meeting1217_kaizen) || [];
  const byKey = k => q9.find(r => r.key === k) || null;
  if (!st.ds1_enabled && !st.ds2_enabled && !st.agv_bay) return pkgB;
  if (!st.ds1_enabled && !st.ds2_enabled && st.agv_bay) return byKey('kaizen_tier2_agv_bay');
  const ds1Std = st.ds1_enabled && st.ds1_top_pairs === 6 && st.ds1_modes === 'AGV';
  const ds2Std = st.ds2_enabled && st.ds2_scope === 'all';
  if (ds1Std && !st.ds2_enabled && !st.agv_bay) {
    if (Math.abs(st.ds1_hours - 3.8) < 0.05) return byKey('ds1_morning_agv_half');
    if (Math.abs(st.ds1_hours - 7.6) < 0.05) return byKey('ds1_morning_agv_full');
  }
  if (!st.ds1_enabled && ds2Std && !st.agv_bay) {
    if (st.ds2_takts === 4) return byKey('ds2_fault_x4_takt');
    if (st.ds2_takts === 6) return byKey('ds2_fault_x6_takt');
  }
  if (ds1Std && Math.abs(st.ds1_hours - 3.8) < 0.05 && ds2Std && st.ds2_takts === 6 && !st.agv_bay) {
    return byKey('ds_combo_ds1_ds2');
  }
  if (!st.ds1_enabled && ds2Std && st.ds2_takts === 6 && st.agv_bay) {
    return byKey('ds_combo_ds2_bay');
  }
  return null;
}

function _cmExecuteLiveSimNow() {
  if (!DES_TRACES || !DES_TRACES.sim_net || !DES_TRACES.sku_sim) return null;
  const sig = _cmSignature(cmState);
  if (cmLiveSnapshot && cmLiveSnapshot.sig === sig && cmLiveSnapshot.trace) return cmLiveSnapshot;
  const plans = _cmBuildPlans(cmState);
  const cfg = {
    line_scope: '4line',
    line_wait_on_stockout: true,
    n_acr: 14, n_ctu: 27, n_agv: 16, n_amm: 2,
    inbound: 300, ctu_avail: 0.95, init_stock_mode: 'steady',
    rack_policy: 'flexible', pull_trigger_mode: 'box_place',
    amm_max_batch: 6, conv_s: 194, agv_instant_batch: true,
    n_shifts: cmState.n_shifts,
    morning_prestage_extra_boxes: plans.ds1Overrides,
    fault_sku_delay_takts: plans.ds2Overrides,
    agv_bypass_line_lock: cmState.agv_bay,
  };
  const res = runBrowserDES(cfg);
  const tagsVi = [];
  const tagsJa = [];
  if (cmState.ds1_enabled) {
    tagsVi.push(`Đối sách 1 ${String(cmState.ds1_hours).replace('.', ',')} giờ (+${plans.ds1TotalBoxes} thùng)`);
    tagsJa.push(`対策1 ${cmState.ds1_hours}h (+${plans.ds1TotalBoxes}箱)`);
  }
  if (cmState.ds2_enabled && cmState.ds2_takts > 2) {
    tagsVi.push(`Đối sách 2 ×${cmState.ds2_takts} (${plans.ds2Overrides.length} mã)`);
    tagsJa.push(`対策2 ×${cmState.ds2_takts} (${plans.ds2Overrides.length}品番)`);
  }
  if (cmState.agv_bay) {
    tagsVi.push('Hốc tránh AGV');
    tagsJa.push('AGV退避');
  }
  const tagViStr = tagsVi.length ? tagsVi.join(' + ') : 'Phương án B nền ×2 Takt';
  const tagJaStr = tagsJa.join('＋') || '案B基準 ×2タクト';
  res.trace.label = `Đối sách (${tagViStr}) · Phương án B 59 xe`;
  SCENARIO_LABELS.vi.custom_live = res.trace.label;
  SCENARIO_LABELS.ja.custom_live = `停止対策（${tagJaStr}）・案B 59台`;
  cmLiveSnapshot = { sig, elapsed_s: res.elapsed_s, summary: res.summary, n_shifts: cmState.n_shifts, trace: res.trace };
  return cmLiveSnapshot;
}

async function _cmOpenInView(targetView) {
  cmSimBusy = true;
  updateCountermeasuresView();
  await new Promise(r => requestAnimationFrame(r));
  try {
    const snap = _cmExecuteLiveSimNow();
    if (snap && snap.trace) {
      whatIfDirty = false;
      DES_TRACES.scenarios.custom_live = snap.trace;
      if (!SCENARIO_KEYS.includes('custom_live')) SCENARIO_KEYS.unshift('custom_live');
      populateScenarioSelect();
      await loadScenario('custom_live');
    }
  } finally {
    cmSimBusy = false;
    updateCountermeasuresView();
  }
  activateMainTab(document.getElementById(targetView === '2d' ? 'tab-2d' : 'tab-3d'), false);
}

function buildCountermeasuresShell() {
  const el = document.getElementById('cm-inner');
  if (!el) return;
  const isJa = currentLang === 'ja';
  cmShellLang = currentLang;

  const presets = isJa
    ? [
        { key: 'base', title: '案B 基準（×2タクト）', badge: '対照基準', desc: '全488品番を標準 ×2タクトのまま実行（対策なし）。' },
        { key: 'ds1_half', title: '対策1a：朝一 半日(3.8h)', badge: '朝一バッファ', desc: '渋滞上位6工程ペアのAGV箱を07:45前に半日分配置。' },
        { key: 'ds1_full', title: '対策1b：朝一 終日(7.6h)', badge: '朝一バッファ', desc: '渋滞上位6工程ペアのAGV箱を07:45前に1日分配置。' },
        { key: 'ds2_x6', title: '対策2：異常品番 ×6タクト', badge: '個別倍率', desc: '正常品番は×2維持、停止原因品番のみ×6タクトへ拡大。' },
        { key: 'combo', title: '併用：対策1a ＋ 対策2', badge: '推奨組合せ', desc: '朝一3.8h配置＋異常品番×6タクトを同時適用。' },
      ]
    : [
        { key: 'base', title: 'Nền Phương án B (×2 Takt)', badge: 'Đối chiếu', desc: 'Giữ nguyên 488 mã theo mặc định ×2 Takt (chưa áp đối sách).' },
        { key: 'ds1_half', title: 'Đối sách 1a (Nửa ngày 3,8 giờ)', badge: 'Buffer đầu ngày', desc: 'Cấp sẵn đầu ngày 3,8 giờ thùng AGV tại 6 cặp công đoạn K gây tắc nặng.' },
        { key: 'ds1_full', title: 'Đối sách 1b (Cả ngày 7,6 giờ)', badge: 'Buffer đầu ngày', desc: 'Cấp sẵn đầu ngày đủ 7,6 giờ thùng AGV tại 6 cặp công đoạn K gây tắc nặng.' },
        { key: 'ds2_x6', title: 'Đối sách 2 (×6 Takt mã lỗi)', badge: 'Riêng mã lỗi', desc: 'Giữ ×2 Takt cho mã bình thường, nâng ×6 Takt riêng mã gây lỗi.' },
        { key: 'combo', title: 'Kết hợp Đối sách 1a + 2 (×6)', badge: 'Hiệu quả cao', desc: 'Vừa giảm kẹt AGV đầu ngày vừa nới buffer riêng nhóm mã lỗi.' },
      ];

  el.innerHTML = `
    <div class="card">
      <h2>${isJa ? 'ライン停止対策シミュレーター（対策1：朝一バッファ ／ 対策2：異常品番のみ余裕拡大）' : 'Chức năng riêng: Đối sách cho dừng line (Phương án B · 59 xe · giữ nguyên ×2 Takt toàn cục)'}</h2>
      <p class="lead">${isJa
        ? '全体基準（+2×タクト）は変更せず、①渋滞する工程ペアへの朝一バッファ配置（対策1）と、②停止を起こした品番のみ渋滞・異常余裕を拡大する施策（対策2）を個別に検証し、結果をそのまま3D/2Dで再生できます。'
        : 'Giữ nguyên chuẩn gốc ×2 Takt (230 s) cho toàn bộ các mã bình thường. Dùng 2 khối điều khiển bên dưới để mô phỏng độc lập hoặc kết hợp: (1) cấp sẵn thùng đầu ngày trước 07:45 tại các ca thao tác gây tắc nghẽn và (2) nâng hệ số buffer kẹt đường & lỗi cho riêng các mã phát sinh dừng line, sau đó mở chạy trực tiếp trên 3D/2D.'}</p>
      <div class="cm-presets" id="cm-presets">
        ${presets.map(p => `
          <button type="button" class="whatif-preset-btn" data-cm-preset="${p.key}">
            <div class="whatif-preset-head"><span>${p.title}</span><span class="pill pill-info">${p.badge}</span></div>
            <div class="whatif-preset-desc">${p.desc}</div>
          </button>
        `).join('')}
      </div>

      <div class="cm-ctrl-grid">
        <div class="cm-panel-card" id="cm-card-ds1">
          <div class="cm-panel-hdr">
            <label class="cm-toggle-lbl"><input type="checkbox" id="cm-ds1-en"><span>${isJa ? '対策1：渋滞工程の朝一バッファ配置' : 'Đối sách 1: Buffer đủ cho đầu ngày tại ca thao tác tắc nghẽn'}</span></label>
          </div>
          <div class="whatif-cond-grid" style="margin-block-start:0;padding-block-start:6px;">
            <div class="whatif-field">
              <label for="cm-ds1-hours">${isJa ? '朝一カバー時間（07:45前配置）' : 'Thời lượng cấp sẵn trước 07:45'}</label>
              <select id="cm-ds1-hours">
                <option value="2">${isJa ? '2.0時間分（約1/4日）' : '2,0 giờ đầu ngày (~1/4 ngày)'}</option>
                <option value="3.8">${isJa ? '3.8時間分（半日・午前カバー）' : '3,8 giờ (đủ nửa ngày sáng)'}</option>
                <option value="5.7">${isJa ? '5.7時間分（3/4日）' : '5,7 giờ (~3/4 ngày)'}</option>
                <option value="7.6">${isJa ? '7.6時間分（1日フルカバー）' : '7,6 giờ (đủ cả ngày SX)'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="cm-ds1-pairs">${isJa ? '対象の渋滞工程ペア数' : 'Số cặp công đoạn K tắc nặng'}</label>
              <select id="cm-ds1-pairs">
                <option value="3">${isJa ? '上位 3 ペア（最重度）' : 'Top 3 cặp K tắc nhất'}</option>
                <option value="6">${isJa ? '上位 6 ペア（標準推奨）' : 'Top 6 cặp K (chuẩn đề xuất)'}</option>
                <option value="8">${isJa ? '上位 8 ペア' : 'Top 8 cặp K'}</option>
                <option value="10">${isJa ? '上位 10 ペア' : 'Top 10 cặp K'}</option>
              </select>
            </div>
            <div class="whatif-field is-full">
              <label for="cm-ds1-mode">${isJa ? '朝一配置の対象種別' : 'Loại thùng cấp sẵn đầu ngày'}</label>
              <select id="cm-ds1-mode">
                <option value="AGV">${isJa ? 'AGV箱のみ（100秒/箱の通路専有を削減・推奨）' : 'Chỉ thùng AGV (cắt dừng 100 s/thùng chắn đường 1 làn · đề xuất)'}</option>
                <option value="AGV_CTU">${isJa ? 'AGV＋CTU両方（最大削減・棚スペース大）' : 'Cả thùng AGV + CTU tại các cặp K tắc (giảm tối đa · cần nhiều diện tích)'}</option>
              </select>
            </div>
          </div>
          <div class="cm-summary-pills" id="cm-ds1-pills"></div>
        </div>

        <div class="cm-panel-card" id="cm-card-ds2">
          <div class="cm-panel-hdr">
            <label class="cm-toggle-lbl"><input type="checkbox" id="cm-ds2-en"><span>${isJa ? '対策2：停止原因品番のみ渋滞・異常余裕を拡大' : 'Đối sách 2: Tăng buffer kẹt đường & lỗi cho riêng mã gây lỗi'}</span></label>
          </div>
          <div class="whatif-cond-grid" style="margin-block-start:0;padding-block-start:6px;">
            <div class="whatif-field">
              <label for="cm-ds2-takts">${isJa ? '異常品番への適用倍率（通常は×2タクト）' : 'Hệ số riêng cho mã lỗi (mặc định đang là ×2 Takt)'}</label>
              <select id="cm-ds2-takts">
                <option value="3">${isJa ? '×3 タクト（+5.75分）' : '×3 Takt (+5,75 phút)'}</option>
                <option value="4">${isJa ? '×4 タクト（+7.67分）' : '×4 Takt (+7,67 phút)'}</option>
                <option value="5">${isJa ? '×5 タクト（+9.58分）' : '×5 Takt (+9,58 phút)'}</option>
                <option value="6">${isJa ? '×6 タクト（+11.50分・推奨）' : '×6 Takt (+11,50 phút · đề xuất)'}</option>
                <option value="8">${isJa ? '×8 タクト（+15.33分）' : '×8 Takt (+15,33 phút)'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="cm-ds2-scope">${isJa ? '対象品番の範囲' : 'Phạm vi mã áp dụng'}</label>
              <select id="cm-ds2-scope">
                <option value="all">${isJa ? '案Bで停止発生した全品番（推奨）' : 'Toàn bộ mã phát sinh lỗi ở Phương án B (đề xuất)'}</option>
                <option value="top25">${isJa ? '停止時間 上位 25 品番のみ' : 'Chỉ Top 25 mã dừng nặng nhất'}</option>
                <option value="top15">${isJa ? '停止時間 上位 15 品番のみ' : 'Chỉ Top 15 mã dừng nặng nhất'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="cm-nshifts">${isJa ? 'ブラウザ検証期間' : 'Số ngày chạy mô phỏng trực tiếp'}</label>
              <select id="cm-nshifts">
                <option value="1">${isJa ? '1日分（高速・約0.2秒）' : '1 ngày (nhanh · ~0,2 giây)'}</option>
                <option value="5">${isJa ? '5日分（月～金フル・約1秒）' : '5 ngày (đủ T2–T6 · ~1 giây)'}</option>
              </select>
            </div>
            <div class="whatif-field" style="justify-content:end;">
              <label class="cm-toggle-lbl" style="font-size:12px;"><input type="checkbox" id="cm-agv-bay"><span>${isJa ? '＋AGV退避ポケット併用 (DLP/CONV)' : '+ Kèm hốc tránh AGV (DLP & CONV)'}</span></label>
            </div>
          </div>
          <div class="cm-summary-pills" id="cm-ds2-pills"></div>
        </div>
      </div>

      <div class="cm-action-bar">
        <div class="whatif-live-actions">
          <button type="button" class="whatif-run-btn" id="btn-cm-run">${isJa ? '▶ この対策でシミュレーション実行' : '▶ Chạy mô phỏng đối sách ngay'}</button>
          <button type="button" class="chip-btn" id="btn-cm-view3d">${isJa ? '対策後を3Dで見る' : 'Xem trực tiếp trên 3D'}</button>
          <button type="button" class="chip-btn" id="btn-cm-view2d">${isJa ? '2D平面図で見る' : 'Xem trên Sơ đồ 2D'}</button>
        </div>
        <span class="whatif-source-pill" id="cm-source-pill"></span>
      </div>

      <div id="cm-results-area"></div>
    </div>

    <div class="card" id="cm-detail-ds1"></div>
    <div class="card" id="cm-detail-ds2"></div>
    <div class="card" id="cm-bench-card"></div>
  `;

  el.querySelectorAll('[data-cm-preset]').forEach(btn => {
    btn.addEventListener('click', () => {
      const p = CM_PRESETS[btn.dataset.cmPreset];
      if (!p) return;
      cmState.ds1_enabled = p.ds1_enabled;
      cmState.ds1_hours = p.ds1_hours;
      cmState.ds1_top_pairs = p.ds1_top_pairs;
      cmState.ds1_modes = p.ds1_modes;
      cmState.ds2_enabled = p.ds2_enabled;
      cmState.ds2_takts = p.ds2_takts > 2 ? p.ds2_takts : 6;
      cmState.ds2_scope = p.ds2_scope;
      cmState.agv_bay = p.agv_bay;
      cmLiveSnapshot = null;
      updateCountermeasuresView();
    });
  });

  const bindChange = (id, fn) => {
    const node = document.getElementById(id);
    if (!node) return;
    node.addEventListener('change', () => {
      fn(node);
      cmLiveSnapshot = null;
      updateCountermeasuresView();
    });
  };
  bindChange('cm-ds1-en', n => { cmState.ds1_enabled = n.checked; });
  bindChange('cm-ds1-hours', n => { cmState.ds1_hours = Number(n.value); });
  bindChange('cm-ds1-pairs', n => { cmState.ds1_top_pairs = Number(n.value); });
  bindChange('cm-ds1-mode', n => { cmState.ds1_modes = n.value; });
  bindChange('cm-ds2-en', n => { cmState.ds2_enabled = n.checked; });
  bindChange('cm-ds2-takts', n => { cmState.ds2_takts = Number(n.value); });
  bindChange('cm-ds2-scope', n => { cmState.ds2_scope = n.value; });
  bindChange('cm-nshifts', n => { cmState.n_shifts = Number(n.value); });
  bindChange('cm-agv-bay', n => { cmState.agv_bay = n.checked; });

  const bRun = document.getElementById('btn-cm-run');
  if (bRun) {
    bRun.addEventListener('click', () => {
      cmSimBusy = true;
      updateCountermeasuresView();
      requestAnimationFrame(() => {
        try { _cmExecuteLiveSimNow(); }
        finally { cmSimBusy = false; updateCountermeasuresView(); }
      });
    });
  }
  const b3d = document.getElementById('btn-cm-view3d');
  if (b3d) b3d.addEventListener('click', () => _cmOpenInView('3d'));
  const b2d = document.getElementById('btn-cm-view2d');
  if (b2d) b2d.addEventListener('click', () => _cmOpenInView('2d'));

  el.addEventListener('click', e => {
    const hit = e.target.closest('[data-cm-jump-st]');
    if (!hit) return;
    const stKey = hit.dataset.cmJumpSt;
    const skuStr = hit.dataset.cmJumpSku;
    const sidx = skuStr !== '' && skuStr !== undefined ? Number(skuStr) : null;
    activateMainTab(document.getElementById('tab-3d'), false);
    if (stKey && stationByKey[stKey]) selectStation(stKey, true, Number.isFinite(sidx) ? sidx : null, null, true);
  });
}

function updateCountermeasuresView() {
  if (!DES_REPORT || !DES_TRACES) return;
  if (cmShellLang !== currentLang) buildCountermeasuresShell();
  const isJa = currentLang === 'ja';
  const f1 = v => isJa ? Number(v || 0).toFixed(1) : Number(v || 0).toFixed(1).replace('.', ',');
  const f2 = v => isJa ? Number(v || 0).toFixed(2) : Number(v || 0).toFixed(2).replace('.', ',');
  const unitM = isJa ? '分' : ' phút';
  const unitBox = isJa ? '箱' : ' thùng';

  // Sync control values
  const curPreset = _cmActivePreset(cmState);
  document.querySelectorAll('#cm-presets [data-cm-preset]').forEach(btn => {
    btn.classList.toggle('is-active', btn.dataset.cmPreset === curPreset);
  });
  const setChk = (id, v) => { const n = document.getElementById(id); if (n) n.checked = Boolean(v); };
  const setVal = (id, v) => { const n = document.getElementById(id); if (n) n.value = String(v); };
  setChk('cm-ds1-en', cmState.ds1_enabled);
  setVal('cm-ds1-hours', cmState.ds1_hours);
  setVal('cm-ds1-pairs', cmState.ds1_top_pairs);
  setVal('cm-ds1-mode', cmState.ds1_modes);
  setChk('cm-ds2-en', cmState.ds2_enabled);
  setVal('cm-ds2-takts', cmState.ds2_takts);
  setVal('cm-ds2-scope', cmState.ds2_scope);
  setVal('cm-nshifts', cmState.n_shifts);
  setChk('cm-agv-bay', cmState.agv_bay);

  const c1 = document.getElementById('cm-card-ds1');
  if (c1) c1.classList.toggle('is-enabled', cmState.ds1_enabled);
  const c2 = document.getElementById('cm-card-ds2');
  if (c2) c2.classList.toggle('is-enabled', cmState.ds2_enabled);
  for (const bid of ['btn-cm-run', 'btn-cm-view3d', 'btn-cm-view2d']) {
    const b = document.getElementById(bid);
    if (b) b.disabled = cmSimBusy;
  }

  const plans = _cmBuildPlans(cmState);
  const p1El = document.getElementById('cm-ds1-pills');
  if (p1El) {
    p1El.innerHTML = cmState.ds1_enabled
      ? `<span class="cm-pill is-info">${plans.ds1Stations.length} ${isJa ? '工程(K)' : 'ca thao tác K'}</span>
         <span class="cm-pill is-info">${plans.ds1Overrides.length} ${isJa ? '品番' : 'mã linh kiện'}</span>
         <span class="cm-pill is-warn">${isJa ? `朝一追加 +${plans.ds1TotalBoxes}箱` : `Cấp sẵn đầu ngày +${plans.ds1TotalBoxes} thùng`}</span>`
      : `<span class="cm-pill">${isJa ? '未適用（チェックで有効化）' : 'Đang tắt (tích ô bên trên để bật)'}</span>`;
  }
  const p2El = document.getElementById('cm-ds2-pills');
  if (p2El) {
    const unchangedCnt = Math.max(0, plans.totalSkus - plans.ds2Overrides.length);
    p2El.innerHTML = cmState.ds2_enabled
      ? `<span class="cm-pill is-info">${plans.ds2Overrides.length} / ${plans.totalSkus} ${isJa ? '異常品番へ適用' : 'mã lỗi áp dụng'}</span>
         <span class="cm-pill is-ok">${unchangedCnt} ${isJa ? '品番は×2維持' : 'mã giữ nguyên ×2 Takt'}</span>
         <span class="cm-pill is-ok">${plans.ds2SameBoxCnt} ${isJa ? '品番は箱数増ゼロ' : 'mã gọi sớm (+0 thùng)'}</span>
         <span class="cm-pill is-warn">${isJa ? `ライン上追加 +${plans.ds2ExtraBoxes}箱` : `Tổng thùng tăng +${plans.ds2ExtraBoxes} thùng`}</span>`
      : `<span class="cm-pill">${isJa ? `未適用（全${plans.totalSkus}品番が×2タクト）` : `Đang tắt (cả ${plans.totalSkus} mã giữ ×2 Takt)`}</span>`;
  }

  // Pick live result if run, else precomputed 5-seed benchmark, else run live on demand
  const pkgB = _cmGetBasePkgB();
  const sig = _cmSignature(cmState);
  const preRec = _cmFindPrecomputedRecord(cmState);
  let activeRec = null;
  let srcLabel = '';
  if (cmLiveSnapshot && cmLiveSnapshot.sig === sig && cmLiveSnapshot.summary) {
    activeRec = cmLiveSnapshot.summary;
    srcLabel = isJa
      ? `ブラウザ実測（${cmLiveSnapshot.elapsed_s}秒・${cmLiveSnapshot.n_shifts}日分）`
      : `Kết quả chạy trực tiếp (${cmLiveSnapshot.elapsed_s} giây · ${cmLiveSnapshot.n_shifts} ngày)`;
  } else if (preRec) {
    activeRec = preRec;
    srcLabel = isJa ? '事前検証済 5試行×5日平均（高精度）' : 'Kết quả kiểm chứng 5 lượt × 5 ngày (chính xác cao)';
  } else {
    srcLabel = isJa ? '未実行 — 「▶ 実行」ボタンを押して計測' : 'Cấu hình tùy chỉnh — bấm “▶ Chạy mô phỏng đối sách ngay” để đo';
  }
  const srcPill = document.getElementById('cm-source-pill');
  if (srcPill) srcPill.textContent = cmSimBusy ? (isJa ? 'シミュレーション計算中...' : 'Đang chạy mô phỏng...') : srcLabel;

  // Render Before/After comparison cards
  const resEl = document.getElementById('cm-results-area');
  if (resEl && pkgB) {
    const baseLp = pkgB.line_production || {};
    const curLp = (activeRec && activeRec.line_production) || baseLp;
    const lineCards = ['FUSER', 'CONVEYING ASSY', 'DLP', 'IMAGE'].map(u => {
      const b = baseLp[u] || { actual_day_mean: 0, stoptime_min_day_mean: 0 };
      const c = curLp[u] || b;
      const dAct = Number(c.actual_day_mean || 0) - Number(b.actual_day_mean || 0);
      const dStop = Number(c.stoptime_min_day_mean || 0) - Number(b.stoptime_min_day_mean || 0);
      const cls = c.actual_day_mean >= 235 ? 'is-ok' : (c.actual_day_mean >= 228 ? 'is-warn' : 'is-crit');
      const dActHtml = Math.abs(dAct) >= 0.05
        ? `<span class="${dAct > 0 ? 'cm-delta-up' : 'cm-delta-down'}">${dAct > 0 ? '+' : ''}${f1(dAct)} ${isJa ? '台' : 'máy'}</span>`
        : `<span style="color:var(--muted)">= Phương án B</span>`;
      return `<div class="cm-line-card ${cls}">
        <div class="cm-line-head"><span>${escapeHtml(u === 'CONVEYING ASSY' ? 'CONVEYING' : u)}</span>${dActHtml}</div>
        <div class="cm-line-val">${f1(c.actual_day_mean)} <span style="font-size:12px;font-weight:500;color:var(--muted)">/ 238</span></div>
        <div class="cm-line-sub">${isJa ? '停止' : 'Dừng'}: <b>${f1(c.stoptime_min_day_mean)}${unitM}</b> (${isJa ? '基準' : 'nền'} ${f1(b.stoptime_min_day_mean)}${unitM}${Math.abs(dStop) >= 0.05 ? ` · ${dStop > 0 ? '+' : ''}${f1(dStop)}` : ''})</div>
      </div>`;
    }).join('');

    const bCtuBlk = Number((pkgB.states_pct && pkgB.states_pct.CTU && pkgB.states_pct.CTU.Blocked) || 0);
    const cCtuBlk = Number((activeRec && activeRec.states_pct && activeRec.states_pct.CTU && activeRec.states_pct.CTU.Blocked) || bCtuBlk);
    const dBlk = cCtuBlk - bCtuBlk;
    const cDel = (activeRec && activeRec.delivery_time_min) || pkgB.delivery_time_min || {};
    const fmtDel = m => {
      const o = cDel[m];
      if (!o) return '—';
      return `${f1(o.lead_avg_min)} / <b>${f1(o.lead_p95_min)}</b>${unitM}`;
    };
    const needRunBanner = (!activeRec)
      ? `<div class="table-note" style="margin-block-end:8px;color:var(--accent);font-weight:600;">${isJa ? '※ 下の数値は基準案Bです。「▶ この対策でシミュレーション実行」を押すと新しい条件で即時再計算します。' : '※ Đang hiển thị nền Phương án B. Bấm “▶ Chạy mô phỏng đối sách ngay” để tính đúng cấu hình tùy chỉnh bạn vừa chọn.'}</div>`
      : '';

    resEl.innerHTML = `${needRunBanner}
      <div class="cm-line-grid">${lineCards}</div>
      <div class="cm-kpi-strip">
        <div class="whatif-kpi-box">
          <div class="whatif-kpi-lbl">${isJa ? 'CTU 通路渋滞率（基準比）' : 'Tỷ lệ kẹt đường CTU (so nền Phương án B)'}</div>
          <div class="whatif-kpi-val">${f1(cCtuBlk)}% <span style="font-size:11px;" class="${dBlk <= -0.1 ? 'cm-delta-up' : ''}">(${dBlk >= 0 ? '+' : ''}${f1(dBlk)}%)</span></div>
        </div>
        <div class="whatif-kpi-box">
          <div class="whatif-kpi-lbl">${isJa ? 'CTU 供給時間 (平均 / 95%)' : 'Thời gian cấp CTU (Trung bình / 95%)'}</div>
          <div class="whatif-kpi-val">${fmtDel('CTU')}</div>
        </div>
        <div class="whatif-kpi-box">
          <div class="whatif-kpi-lbl">${isJa ? 'AGV 供給時間 (平均 / 95%)' : 'Thời gian cấp AGV (Trung bình / 95%)'}</div>
          <div class="whatif-kpi-val">${fmtDel('AGV')}</div>
        </div>
        <div class="whatif-kpi-box">
          <div class="whatif-kpi-lbl">${isJa ? 'AMM 供給時間 (平均 / 95%)' : 'Thời gian cấp AMM (Trung bình / 95%)'}</div>
          <div class="whatif-kpi-val">${fmtDel('AMM')}</div>
        </div>
      </div>`;
  }

  // Detail Card 1: DS1 Morning Pre-stage Station Manifest
  const d1El = document.getElementById('cm-detail-ds1');
  if (d1El) {
    const capMax = (typeof BROWSER_POLICY_PARAMS !== 'undefined' && BROWSER_POLICY_PARAMS.station_non_cellcon_max) ? BROWSER_POLICY_PARAMS.station_non_cellcon_max : 10;
    if (!plans.ds1Stations.length) {
      d1El.innerHTML = `<h2>${isJa ? '1. 対策1 明細：渋滞工程ペア別の朝一バッファ必要箱数' : '1. Chi tiết Đối sách 1: Lượng thùng cần cấp sẵn đầu ngày tại các ca thao tác tắc nghẽn'}</h2>
        <p class="lead" style="margin:0;">${isJa ? `対策1を有効にすると、07:45前に各工程へ先行配置する箱数一覧と工程容量基準（平均9・最大${capMax}箱/K・避難通路600mm）との比較が表示されます。` : `Bật ô Đối sách 1 phía trên để xem bảng lượng thùng cần cấp sẵn trước 07:45 cho từng ca thao tác K gây tắc nghẽn (đối chiếu tiêu chuẩn sheet Tổng hợp: trung bình 9 · tối đa ${capMax} thùng/công đoạn ngoài Cellcon, lối thoát 600 mm).`}</p>`;
    } else {
      const trs = plans.ds1Stations.map(s => {
        const afterB = s.baseRackBoxes + s.prestageBoxes;
        const noteCls = afterB <= capMax ? 'pill-ok' : 'pill-warn';
        const noteTxt = afterB <= capMax
          ? (isJa ? `両側ラック内 (${afterB}/${capMax}箱)` : `Vừa giá hông (${afterB}/${capMax} thùng)`)
          : (isJa ? `上限超過 +${afterB - capMax}箱（朝一カート等）` : `Vượt ${afterB - capMax} thùng so với tối đa ${capMax} (cần xe đẩy/đệm đầu ca)`);
        return `<tr>
          <th><b>${escapeHtml(s.unit)} · ${escapeHtml(s.procK)}</b> <span class="fast-sub">${escapeHtml(s.std)}</span></th>
          <td>${escapeHtml(s.pairK)} (${f1(s.blockMinDay)}${unitM})</td>
          <td>${s.skuCount}</td>
          <td>${f1(s.boxesDay)}</td>
          <td><b>+${s.prestageBoxes}${unitBox}</b></td>
          <td>${s.baseRackBoxes} → <b>${afterB}</b> / ${capMax}</td>
          <td><span class="pill ${noteCls}">${escapeHtml(noteTxt)}</span></td>
          <td><button type="button" class="btn-jump-3d" data-cm-jump-st="${escapeHtml(s.stKey)}" data-cm-jump-sku="">${isJa ? '3D確認' : 'Soi 3D'}</button></td>
        </tr>`;
      }).join('');
      const cols = isJa
        ? ['ライン・工程', '渋滞ペア (分/日)', '対象品番数', '日消費 (箱/日)', '朝一配置箱数', `棚合計 (前→後 / ${capMax})`, '配置方法の目安', '確認']
        : ['Line · Ca thao tác', 'Cặp K tắc (phút/ngày)', 'Số mã', 'Tiêu thụ (thùng/ngày)', 'Cấp sẵn đầu ngày', `Tổng thùng (Cũ→Mới / ${capMax})`, 'Ghi chú bố trí', 'Xem'];
      d1El.innerHTML = `<h2>${isJa ? `1. 対策1 明細：朝一バッファ配置リスト（合計 +${plans.ds1TotalBoxes}箱・${plans.ds1Stations.length}工程）` : `1. Chi tiết Đối sách 1: Danh mục thùng cấp sẵn đầu ngày (Tổng +${plans.ds1TotalBoxes} thùng tại ${plans.ds1Stations.length} ca thao tác)`}</h2>
        <div tabindex="0" role="region" class="table-wrapper" style="max-block-size:320px;">
          <table class="cal-table">
            <thead><tr>${cols.map(c => `<th>${escapeHtml(c)}</th>`).join('')}</tr></thead>
            <tbody>${trs}</tbody>
          </table>
        </div>`;
    }
  }

  // Detail Card 2: DS2 Targeted Fault-Part Multiplier Table
  const d2El = document.getElementById('cm-detail-ds2');
  if (d2El) {
    if (!plans.ds2Rows.length) {
      d2El.innerHTML = `<h2>${isJa ? '2. 対策2 明細：停止原因品番のみ倍率引き上げ一覧' : '2. Chi tiết Đối sách 2: Danh sách riêng các mã gây lỗi được nâng hệ số buffer kẹt & lỗi'}</h2>
        <p class="lead" style="margin:0;">${isJa ? '対策2を有効にすると、通常品番（×2タクト固定）と切り分けて、停止原因品番だけの発注点・箱数変化が表示されます。' : 'Bật ô Đối sách 2 phía trên để xem từng mã gây lỗi được nới ngưỡng gọi hàng, trong khi toàn bộ các mã không lỗi vẫn giữ nguyên ×2 Takt.'}</p>`;
    } else {
      const trs = plans.ds2Rows.slice(0, 35).map(r => {
        const dCls = r.deltaBoxes === 0 ? 'pill-ok' : 'pill-warn';
        const dTxt = r.deltaBoxes === 0
          ? (isJa ? '早期呼出のみ (+0箱)' : 'Chỉ gọi sớm hơn (+0 thùng)')
          : (isJa ? `+${r.deltaBoxes}箱追加` : `Thêm +${r.deltaBoxes} thùng`);
        return `<tr>
          <th><b>${escapeHtml(r.partNo)}</b><span class="fast-sub">${escapeHtml(r.partName || '')}</span></th>
          <td>${escapeHtml(r.unit)} · <b>${escapeHtml(r.procK)}</b></td>
          <td>${escapeHtml(r.mode)}</td>
          <td><b>${f2(r.stopMinDay)}${unitM}</b></td>
          <td>${f1(r.oldRop)} → <b>${f1(r.newRop)}</b></td>
          <td>${r.oldBoxes} → <b>${r.newBoxes}${unitBox}</b></td>
          <td><span class="pill ${dCls}">${escapeHtml(dTxt)}</span></td>
          <td><button type="button" class="btn-jump-3d" data-cm-jump-st="${escapeHtml(r.stKey)}" data-cm-jump-sku="${r.idx}">${isJa ? '3D確認' : 'Soi 3D'}</button></td>
        </tr>`;
      }).join('');
      const cols = isJa
        ? ['品番', 'ライン・工程', '車種', '案B停止/日', '発注点 (×2 → ×' + cmState.ds2_takts + ')', '箱数 (前→後)', '棚への影響', '確認']
        : ['Mã linh kiện', 'Line · Ca thao tác', 'Loại xe', 'Dừng nền Phương án B', `Ngưỡng gọi (×2 → ×${cmState.ds2_takts})`, 'Số thùng (Cũ→Mới)', 'Tác động lên giá', 'Xem'];
      d2El.innerHTML = `<h2>${isJa
        ? `2. 対策2 明細：異常 ${plans.ds2Overrides.length} 品番へ ×${cmState.ds2_takts}タクト適用（他 ${plans.totalSkus - plans.ds2Overrides.length} 品番は ×2 固定 · 純増 +${plans.ds2ExtraBoxes}箱）`
        : `2. Chi tiết Đối sách 2: Áp dụng ×${cmState.ds2_takts} Takt cho riêng ${plans.ds2Overrides.length} mã lỗi (giữ nguyên ×2 Takt cho ${plans.totalSkus - plans.ds2Overrides.length} mã còn lại · tăng thêm +${plans.ds2ExtraBoxes} thùng)`}</h2>
        <div tabindex="0" role="region" class="table-wrapper" style="max-block-size:340px;">
          <table class="cal-table">
            <thead><tr>${cols.map(c => `<th>${escapeHtml(c)}</th>`).join('')}</tr></thead>
            <tbody>${trs}</tbody>
          </table>
        </div>`;
    }
  }

  // Detail Card 3: Precomputed 5-seed × 5-day Python benchmark table
  const bEl = document.getElementById('cm-bench-card');
  if (bEl && pkgB) {
    const q9 = (DES_REPORT && DES_REPORT.sensitivity && DES_REPORT.sensitivity.q9_meeting1217_kaizen) || [];
    const benchKeys = ['ds1_morning_agv_half', 'ds1_morning_agv_full', 'ds2_fault_x4_takt', 'ds2_fault_x6_takt', 'ds_combo_ds1_ds2', 'ds_combo_ds2_bay'];
    const rows = [pkgB, ...benchKeys.map(k => q9.find(r => r.key === k)).filter(Boolean)];
    const fmtCell = (lp, u) => {
      const o = lp && lp[u];
      if (!o || !o.active) return '—';
      const cls = o.actual_day_mean >= 235 ? 'pill-ok' : (o.actual_day_mean >= 228 ? 'pill-warn' : 'pill-crit');
      return `<span class="pill ${cls}">${f1(o.actual_day_mean)}</span><span class="fast-sub">${f1(o.stoptime_min_day_mean)}${unitM}</span>`;
    };
    const trs = rows.map(r => {
      const lp = r.line_production || {};
      const ctuBlk = Number((r.states_pct && r.states_pct.CTU && r.states_pct.CTU.Blocked) || 0);
      const dt = (r.delivery_time_min && r.delivery_time_min.CTU) || {};
      const isTop = r.key === 'ds_combo_ds1_ds2' || r.key === 'ds_combo_ds2_bay';
      return `<tr${isTop ? ' class="row-rec"' : ''}>
        <th>${escapeHtml(friendlyRowLabel(r.label, r.key))}</th>
        <td><b>${f1(ctuBlk)}%</b></td>
        <td>${f2(dt.lead_avg_min)} / <b>${f2(dt.lead_p95_min)}</b></td>
        <td>${fmtCell(lp, 'FUSER')}</td>
        <td>${fmtCell(lp, 'CONVEYING ASSY')}</td>
        <td>${fmtCell(lp, 'DLP')}</td>
        <td>${fmtCell(lp, 'IMAGE')}</td>
      </tr>`;
    }).join('');
    const cols = isJa
      ? ['5試行×5日 検証済ベンチマーク', 'CTU渋滞%', 'CTU供給(平均/95%分)', 'FUSER (/238)', 'CONVEYING (/238)', 'DLP (/238)', 'IMAGE (/238)']
      : ['Kịch bản đối sách đã kiểm chứng (5 lượt × 5 ngày)', 'Kẹt CTU%', 'Cấp CTU (Trung bình / 95% phút)', 'FUSER (/238)', 'CONVEYING (/238)', 'DLP (/238)', 'IMAGE (/238)'];
    bEl.innerHTML = `<h2>${isJa ? '3. 事前検証済ベンチマーク比較（5試行×5日平均・案B 59台）' : '3. Bảng so sánh đối sách đã kiểm chứng (trung bình 5 lượt độc lập × 5 ngày · Phương án B 59 xe)'}</h2>
      <div tabindex="0" role="region" class="table-wrapper">
        <table class="cal-table">
          <thead><tr>${cols.map(c => `<th>${escapeHtml(c)}</th>`).join('')}</tr></thead>
          <tbody>${trs}</tbody>
        </table>
      </div>`;
  }
}

function renderCountermeasures() {
  if (!DES_REPORT || !DES_TRACES) return;
  if (cmShellLang !== currentLang) buildCountermeasuresShell();
  updateCountermeasuresView();
}
