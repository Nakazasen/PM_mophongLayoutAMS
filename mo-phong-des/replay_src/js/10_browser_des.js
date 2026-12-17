// ---------------------------------------------------------------------------
// Pure-JS In-Browser DES Engine (1:1 ControlPointNetwork + 488-SKU 4-Fleet)
// Runs directly inside the user's browser with zero server/CLI required!
// ---------------------------------------------------------------------------
const UNITS_ORDER_JS = ['FUSER', 'CONVEYING ASSY', 'DLP', 'IMAGE'];
const UNIT_IDX_JS = { 'FUSER': 0, 'CONVEYING ASSY': 1, 'DLP': 2, 'IMAGE': 3 };
const MODE_NAMES_JS = ['CTU', 'AGV', 'AMM'];
const LINE_CAUSE_SET_JS = new Set(['UPPER_FUSER', 'UPPER_CONVEYING', 'LOWER_DLP', 'LOWER_IMAGE']);
const AMS_LANE_XS_JS = [-91.60, -88.93, -86.08, -83.23, -80.55, -78.75, -76.08, -73.23, -70.38, -67.70];
const AMS_EAST_HWY_X_JS = -65.80;
const AMS_HOME_SLOTS_JS = [
  [-67.70, 0, 9], [-70.38, 0, 8], [-73.23, 0, 7], [-76.08, 0, 6], [-78.75, 0, 5],
  [-67.70, 1, 9], [-70.38, 1, 8], [-73.23, 1, 7], [-76.08, 1, 6], [-78.75, 1, 5], [-80.55, 1, 4], [-65.80, 1, 10],
];
const ACR_TURN_180_S_JS = 6.0;
const acrLaneForFaceJS = (rackIdx, face) => (face === 1 ? (rackIdx <= 3 ? rackIdx : rackIdx + 1) : (rackIdx <= 3 ? rackIdx + 1 : rackIdx + 2));
const AMS_Z_B3_JS = [-21.45, -19.40, -17.35, -15.30, -13.25, -11.20, -9.15, -7.10, -5.05, -3.00, -0.95];
const AMS_Z_B2_JS = [0.95, 3.00, 5.05, 7.10, 9.15, 11.20, 13.25, 15.30, 17.35, 19.40, 21.45];
const AMS_HOME_Z_B3_JS = -23.35;
const AMS_HOME_Z_B2_JS = 23.35;
const AMS_HOME_Z2_B3_JS = -27.15;
const AMS_HOME_Z2_B2_JS = 27.15;
const AMS_PORT_Z_IDX_JS = [{ chg: 0, exit: 1, enter: 7 }, { chg: 1, exit: 2, enter: 7 }];
const ACR_ABC_FACE_SLOTS_JS = [
  [7, 0], [7, 1], [6, 0], [5, 0], [4, 0], [3, 0], [2, 0], [1, 0],
  [0, 0], [6, 1], [5, 1], [4, 1], [3, 1], [2, 1], [1, 1], [0, 1],
];
const ACR_SPEED_M_S_JS = 1.50;
const ACR_PORT_DWELL_S_JS = 20.0;
const ACR_OPP_CHARGE_S_JS = 20.0;
const STATE_IDX_JS = { LoadedTravel: 0, EmptyTravel: 1, Blocked: 2, LoadUnload: 3, Charging: 4, Idle: 5 };

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

class DesMinHeap {
  constructor() { this.a = []; }
  get length() { return this.a.length; }
  push(item) {
    const a = this.a;
    a.push(item);
    let i = a.length - 1;
    while (i > 0) {
      const p = (i - 1) >> 1;
      const ai = a[i], ap = a[p];
      if (ai[0] < ap[0] || (ai[0] === ap[0] && ai[1] < ap[1])) {
        a[i] = ap; a[p] = ai; i = p;
      } else break;
    }
  }
  pop() {
    const a = this.a;
    if (!a.length) return null;
    const top = a[0];
    const last = a.pop();
    if (a.length) {
      a[0] = last;
      let i = 0;
      const n = a.length;
      while (true) {
        const l = (i << 1) + 1, r = l + 1;
        let sm = i;
        if (l < n && (a[l][0] < a[sm][0] || (a[l][0] === a[sm][0] && a[l][1] < a[sm][1]))) sm = l;
        if (r < n && (a[r][0] < a[sm][0] || (a[r][0] === a[sm][0] && a[r][1] < a[sm][1]))) sm = r;
        if (sm !== i) { const tmp = a[i]; a[i] = a[sm]; a[sm] = tmp; i = sm; }
        else break;
      }
    }
    return top;
  }
}

function stationRouteOrderJS(unit, stdNum) {
  const rank = (unit === 'FUSER' || unit === 'DLP') ? 0 : 100;
  const pos = stdNum <= 10 ? stdNum : (21 - stdNum);
  return rank + pos;
}

function acrValidBayZsJS(blk, rackIdx) {
  return (blk === 0 && (rackIdx === 3 || rackIdx === 7)) ? [1, 2, 3, 6, 7, 8, 9] : [1, 2, 3, 4, 5, 6, 7, 8, 9];
}

function acrAuxSlotJS(blk, jobIdx) {
  const pair = ACR_ABC_FACE_SLOTS_JS[jobIdx % 16];
  const vzs = acrValidBayZsJS(blk, pair[0]);
  return [pair[0], pair[1], vzs[Math.floor(jobIdx / 16) % vzs.length]];
}

const CTU_DEPOT_ROWS_JS = 9;
const CTU_DEPOT_COLS_JS = 4;
const CTU_DEPOT_BAY_XS_JS = [-43.79, -42.03, -40.27, -38.51];
const CTU_DEPOT_ZS_JS = [6.4, 8.2, 10.0, 11.8, 13.6, 15.4, 17.2, 19.0, 20.8];
const CTU_CONVEYOR_PRECALL_S_JS = 55.0;
const DEPOT_STEP_S_PER_M_JS = 3.0;
const AGV_DEPOT_ROWS_JS = 6;
const AGV_DEPOT_COLS_JS = 5;
const AGV_DEPOT_BAY_XS_JS = [-9.83, -11.67, -13.50, -15.33, -17.17];
const AGV_DEPOT_ZS_JS = [-8.0, -9.9, -11.8, -13.7, -15.6, -17.5];

function ctuInitSlotJS(idx) {
  return [Math.floor(idx / CTU_DEPOT_COLS_JS) % CTU_DEPOT_ROWS_JS, idx % CTU_DEPOT_COLS_JS];
}
function agvInitSlotJS(idx) {
  return [idx % AGV_DEPOT_ROWS_JS, Math.floor(idx / AGV_DEPOT_ROWS_JS) % AGV_DEPOT_COLS_JS];
}

function makeHomePositionsJS(nAcr, nCtu, nAgv, nAmm, acrBlkOfIdx) {
  const acr = [], acrSlots = [], ctu = [], agv = [], amm = [];
  const blkCnt = [0, 0];
  const nSlots = AMS_HOME_SLOTS_JS.length;
  for (let i = 0; i < nAcr; i++) {
    const blk = acrBlkOfIdx[i];
    const slot = blkCnt[blk]++;
    acrSlots.push(slot);
    const [hx, hRow] = AMS_HOME_SLOTS_JS[slot % nSlots];
    const zh = blk === 1 ? (hRow === 0 ? AMS_HOME_Z_B3_JS : AMS_HOME_Z2_B3_JS) : (hRow === 0 ? AMS_HOME_Z_B2_JS : AMS_HOME_Z2_B2_JS);
    acr.push([hx, zh]);
  }
  for (let i = 0; i < nCtu; i++) {
    const [r, p] = ctuInitSlotJS(i);
    ctu.push([CTU_DEPOT_BAY_XS_JS[p], CTU_DEPOT_ZS_JS[r]]);
  }
  for (let i = 0; i < nAgv; i++) {
    const [r, p] = agvInitSlotJS(i, nAgv);
    agv.push([AGV_DEPOT_BAY_XS_JS[p], AGV_DEPOT_ZS_JS[r]]);
  }
  for (let i = 0; i < nAmm; i++) {
    amm.push(i < 3
      ? [-47.4, Math.round((9.6 + i * 2.4) * 100) * 0.01]
      : [Math.round((-45.0 + (i - 3) * 2.1) * 100) * 0.01, 19.6]);
  }
  return { ACR: acr, acrSlots, CTU: ctu, AGV: agv, AMM: amm };
}

class VehicleTrackerJS {
  constructor(vid, fleet, homeXY) {
    this.vid = vid;
    this.fleet = fleet;
    this.home = homeXY;
    this.availableAt = 0.0;
    this.busyS = [0, 0, 0, 0, 0, 0];
    this.blockedByCause = {};
    this.trips = 0;
    this.boxes = 0;
    this.breakdowns = 0;
    this.trace = [];
    this._meta = [];
  }
  addInterval(t0, t1, stIdx, horizonS, pts, full, empty, note, blkCause) {
    if (t1 <= t0 + 1e-9 || t0 >= horizonS) return;
    const c0 = t0 < 0 ? 0 : t0;
    const c1 = t1 > horizonS ? horizonS : t1;
    const dur = c1 - c0;
    if (dur <= 1e-9) return;
    this.busyS[stIdx] += dur;
    if (stIdx === 2) {
      const ck = blkCause || 'OTHER';
      this.blockedByCause[ck] = (this.blockedByCause[ck] || 0) + dur;
    }
    if (dur < 1e-4) return;
    let wpts = pts && pts.length ? pts : [this.home];
    const nPts = wpts.length;
    if (c1 < t1 - 1e-6 && nPts === 2) {
      const frac = dur / Math.max(1e-9, t1 - t0);
      const p0 = wpts[0], p1 = wpts[1];
      wpts = [p0, [Math.round((p0[0] + (p1[0] - p0[0]) * frac) * 100) * 0.01, Math.round((p0[1] + (p1[1] - p0[1]) * frac) * 100) * 0.01]];
    }
    let segLen = 0.0;
    if (nPts === 2) {
      segLen = Math.hypot(wpts[1][0] - wpts[0][0], wpts[1][1] - wpts[0][1]);
    } else if (nPts > 2) {
      for (let k = 0; k < nPts - 1; k++) segLen += Math.hypot(wpts[k + 1][0] - wpts[k][0], wpts[k + 1][1] - wpts[k][1]);
    }
    const tr = this.trace;
    if (tr.length && stIdx <= 1 && nPts === 2 && segLen > 1e-3) {
      const last = tr[tr.length - 1];
      const lastLen = this._meta[this._meta.length - 1];
      if (last[2] === stIdx && last[4] === full && last[5] === empty && last[6] === note && Math.abs(last[1] - c0) <= 1e-5 && lastLen > 1e-3) {
        const lp = last[3];
        const p0x = wpts[0][0], p0z = wpts[0][1];
        if (Math.abs(lp[lp.length - 2] - p0x) < 0.015 && Math.abs(lp[lp.length - 1] - p0z) < 0.015) {
          const dtPrev = last[1] - last[0];
          const vPrev = lastLen / (dtPrev > 1e-6 ? dtPrev : 1e-6);
          const vCur = segLen / (dur > 1e-6 ? dur : 1e-6);
          const vMax = vPrev >= vCur ? vPrev : vCur;
          if (Math.abs(vPrev - vCur) <= 0.015 * vMax) {
            const x2 = Math.round(wpts[1][0] * 100) * 0.01;
            const z2 = Math.round(wpts[1][1] * 100) * 0.01;
            if (lp.length >= 4) {
              const dx1 = lp[lp.length - 2] - lp[lp.length - 4];
              const dz1 = lp[lp.length - 1] - lp[lp.length - 3];
              const dx2 = x2 - lp[lp.length - 2];
              const dz2 = z2 - lp[lp.length - 1];
              const l1 = dx1 * dx1 + dz1 * dz1;
              const l2 = dx2 * dx2 + dz2 * dz2;
              const dot = dx1 * dx2 + dz1 * dz2;
              if (l1 > 1e-8 && l2 > 1e-8 && dot > 0) {
                const cross = dx1 * dz2 - dz1 * dx2;
                const prod = l1 * l2;
                if (cross * cross < 1e-6 * prod && dot * dot > 0.9801 * prod) {
                  lp[lp.length - 2] = x2; lp[lp.length - 1] = z2;
                } else { lp.push(x2, z2); }
              } else { lp.push(x2, z2); }
            } else { lp.push(x2, z2); }
            last[1] = c1;
            this._meta[this._meta.length - 1] = lastLen + segLen;
            return;
          }
        }
      }
    }
    if (tr.length && stIdx === 2 && nPts === 1) {
      const last = tr[tr.length - 1];
      if (last[2] === 2 && last[4] === full && last[5] === empty && last[6] === note && Math.abs(last[1] - c0) <= 1e-5 && last[3].length === 2 && Math.abs(last[3][0] - wpts[0][0]) < 0.015 && Math.abs(last[3][1] - wpts[0][1]) < 0.015) {
        last[1] = c1;
        return;
      }
    }
    const flat = [];
    for (let k = 0; k < nPts; k++) {
      flat.push(Math.round(wpts[k][0] * 100) * 0.01, Math.round(wpts[k][1] * 100) * 0.01);
    }
    tr.push([c0, c1, stIdx, flat, full, empty, note]);
    this._meta.push(segLen);
  }
  exportedSegs() {
    const out = [];
    for (let i = 0; i < this.trace.length; i++) {
      const s = this.trace[i];
      if (s[1] - s[0] >= 0.02) {
        out.push([Math.round(s[0] * 100) * 0.01, Math.round(s[1] * 100) * 0.01, s[2], s[3], s[4], s[5], s[6]]);
      }
    }
    return out;
  }
  finalizeIdle(horizonS) {
    const act = this.busyS[0] + this.busyS[1] + this.busyS[2] + this.busyS[3] + this.busyS[4];
    this.busyS[5] = Math.max(0.0, horizonS - act);
    return act;
  }
}

function summarizeBlockingJS(fleetGroups, allCauses, horizonS, nShifts) {
  const byFleet = {};
  const segTotals = {};
  const segByFleet = {};
  for (const ck of allCauses) {
    segTotals[ck] = 0.0;
    segByFleet[ck] = { ACR: 0, CTU: 0, AGV: 0, AMM: 0 };
  }
  let grandBlk = 0.0;
  for (const fn of FLEETS) {
    const list = fleetGroups[fn] || [];
    if (!list.length || horizonS <= 0) {
      byFleet[fn] = { n_veh: 0, total_pct: 0, total_min_per_shift: 0, track_pct: 0, track_min_per_shift: 0, batch_wait_pct: 0, batch_wait_min_per_shift: 0, minor_stop_pct: 0, minor_stop_min_per_shift: 0 };
      continue;
    }
    const denom = list.length * horizonS;
    let fTot = 0, fTrack = 0, fBatch = 0, fMinor = 0;
    for (const v of list) {
      for (const [ck, dur] of Object.entries(v.blockedByCause)) {
        fTot += dur;
        if (ck === 'AGV_BATCH_WAIT') fBatch += dur;
        else if (ck === 'CTU_MINOR_STOP') fMinor += dur;
        else fTrack += dur;
        if (ck in segTotals) {
          segTotals[ck] += dur;
          segByFleet[ck][fn] += dur;
        }
      }
    }
    grandBlk += fTot;
    byFleet[fn] = {
      n_veh: list.length,
      total_pct: Number(((fTot / denom) * 100).toFixed(2)),
      total_min_per_shift: Number(((fTot / nShifts) / 60).toFixed(1)),
      track_pct: Number(((fTrack / denom) * 100).toFixed(2)),
      track_min_per_shift: Number(((fTrack / nShifts) / 60).toFixed(1)),
      batch_wait_pct: Number(((fBatch / denom) * 100).toFixed(2)),
      batch_wait_min_per_shift: Number(((fBatch / nShifts) / 60).toFixed(1)),
      minor_stop_pct: Number(((fMinor / denom) * 100).toFixed(2)),
      minor_stop_min_per_shift: Number(((fMinor / nShifts) / 60).toFixed(1)),
    };
  }
  const bySegment = {};
  for (const ck of allCauses) {
    const totS = segTotals[ck];
    bySegment[ck] = {
      total_s_per_shift: Number((totS / nShifts).toFixed(1)),
      total_min_per_shift: Number(((totS / nShifts) / 60).toFixed(1)),
      share_of_blocked_pct: Number((grandBlk > 1e-6 ? (totS / grandBlk) * 100 : 0).toFixed(1)),
      by_fleet_min_per_shift: {
        ACR: Number(((segByFleet[ck].ACR / nShifts) / 60).toFixed(1)),
        CTU: Number(((segByFleet[ck].CTU / nShifts) / 60).toFixed(1)),
        AGV: Number(((segByFleet[ck].AGV / nShifts) / 60).toFixed(1)),
        AMM: Number(((segByFleet[ck].AMM / nShifts) / 60).toFixed(1)),
      },
    };
  }
  return { by_fleet: byFleet, by_segment: bySegment };
}

function computeSkuPullPolicyJS(modeIdx, usage, qtyBox, secPerBox, baseLt, opts) {
  // Exact 1:1 mirror of domain_rules.compute_sku_pull_policy() (verified by automated parity test)
  const taktS = opts.taktS;
  const pullTriggerMode = opts.pullTriggerMode;
  const rackPolicy = opts.rackPolicy;
  const delayMarginTakts = opts.delayMarginTakts;
  const acrCycleS = opts.acrCycleS;
  const agvBatchWinS = opts.agvBatchWinS;
  const ctuAvail = opts.ctuAvail;

  const trigLt = baseLt + delayMarginTakts * taktS;
  const ropRaw = Math.max(usage, Math.ceil(trigLt / taktS) * usage);
  let maxB = 3, rop = qtyBox, initLo = qtyBox, initHi = qtyBox;

  if (modeIdx === 0) {
    if (pullTriggerMode === 'box_place' || pullTriggerMode === 'box_place_1box') {
      if (pullTriggerMode === 'box_place_1box' || ropRaw < qtyBox) {
        maxB = 1;
        rop = Math.min(Math.max(usage, qtyBox - usage), ropRaw);
        initLo = Math.min(qtyBox, rop + usage);
        initHi = qtyBox;
      } else {
        const capB = rackPolicy === 'rigid_3_2' ? 3 : (rackPolicy === 'three_tier_only' ? 6 : 99);
        maxB = Math.min(capB, Math.ceil(ropRaw / qtyBox) + 1);
        rop = Math.min(maxB * qtyBox - usage, ropRaw);
        initHi = Math.min(maxB * qtyBox, rop + qtyBox);
        initLo = Math.max(usage, Math.min(rop, initHi - usage));
      }
    } else if (rackPolicy === 'rigid_3_2') {
      maxB = 3;
      rop = Math.min(maxB * qtyBox - usage, Math.max(qtyBox, Math.ceil(baseLt / taktS) * usage));
      initHi = Math.min(maxB * qtyBox, rop + qtyBox);
      initLo = Math.max(usage, Math.min(rop, initHi - usage));
    } else {
      const availPad = ctuAvail < 0.999 ? 450.0 : 0.0;
      const designLt = baseLt + 3.0 * acrCycleS + 450.0 + availPad;
      const ropLt = baseLt + 2.0 * acrCycleS + 450.0 + availPad;
      rop = Math.ceil(ropLt / taktS) * usage;
      maxB = Math.max(3, Math.ceil(designLt / secPerBox) + 1);
      if (rop + qtyBox > maxB * qtyBox) maxB = Math.ceil((rop + qtyBox) / qtyBox);
      if (rackPolicy === 'three_tier_only' && maxB > 6) {
        maxB = 6;
        rop = Math.min(maxB * qtyBox - usage, rop);
        initHi = Math.min(maxB * qtyBox, rop + qtyBox);
        initLo = Math.max(usage, Math.min(rop, initHi - usage));
      } else {
        initLo = rop + 0.05 * qtyBox;
        initHi = rop + qtyBox;
      }
    }
  } else if (modeIdx === 1) {
    if (pullTriggerMode === 'box_place' || pullTriggerMode === 'box_place_1box') {
      if (pullTriggerMode === 'box_place_1box' || ropRaw < qtyBox) {
        maxB = 1;
        rop = Math.min(Math.max(usage, qtyBox - usage), ropRaw);
        initLo = Math.min(qtyBox, rop + usage);
        initHi = qtyBox;
      } else {
        const capB = rackPolicy === 'rigid_3_2' ? 2 : (rackPolicy === 'three_tier_only' ? 5 : 99);
        maxB = Math.min(capB, Math.ceil(ropRaw / qtyBox) + 1);
        rop = Math.min(maxB * qtyBox - usage, ropRaw);
        initHi = Math.min(maxB * qtyBox, rop + qtyBox);
        initLo = Math.max(usage, Math.min(rop, initHi - usage));
      }
    } else if (rackPolicy === 'rigid_3_2') {
      maxB = 2;
      rop = Math.min(maxB * qtyBox - usage, Math.max(qtyBox, Math.ceil(baseLt / taktS) * usage));
      initHi = Math.min(maxB * qtyBox, rop + qtyBox);
      initLo = Math.max(usage, Math.min(rop, initHi - usage));
    } else {
      const designLt = baseLt + agvBatchWinS + 550.0 + 350.0;
      const ropLt = baseLt + 420.0 + 350.0;
      rop = Math.max(qtyBox, Math.ceil(ropLt / taktS) * usage);
      maxB = Math.max(2, Math.ceil(designLt / secPerBox) + 1);
      if (rop + qtyBox > maxB * qtyBox) maxB = Math.ceil((rop + qtyBox) / qtyBox);
      if (rackPolicy === 'three_tier_only' && maxB > 5) {
        maxB = 5;
        rop = Math.min(maxB * qtyBox - usage, rop);
        initHi = Math.min(maxB * qtyBox, rop + qtyBox);
        initLo = Math.max(usage, Math.min(rop, initHi - usage));
      } else {
        initLo = rop + 0.05 * qtyBox;
        initHi = rop + qtyBox;
      }
    }
  } else {
    if (pullTriggerMode === 'box_place' || pullTriggerMode === 'box_place_1box') {
      if (pullTriggerMode === 'box_place_1box' || ropRaw < qtyBox) {
        maxB = 1;
        rop = Math.min(Math.max(usage, qtyBox - usage), ropRaw);
        initLo = Math.min(qtyBox, rop + usage);
        initHi = qtyBox;
      } else {
        maxB = Math.ceil(ropRaw / qtyBox) + 1;
        rop = ropRaw;
        initLo = rop + 0.05 * qtyBox;
        initHi = rop + qtyBox;
      }
    } else {
      const ropLt = baseLt + 1200.0;
      rop = Math.max(qtyBox, Math.ceil(ropLt / taktS) * usage);
      maxB = Math.max(2, Math.ceil((rop + qtyBox) / qtyBox));
      initLo = rop + 0.05 * qtyBox;
      initHi = rop + qtyBox;
    }
  }
  return { maxB, rop, initLo, initHi, trigLt, ropRaw };
}

function runBrowserDES(cfg) {
  const tStartMs = performance.now();
  const simNet = DES_TRACES.sim_net;
  const rawSkus = DES_TRACES.skus;
  const skuSim = DES_TRACES.sku_sim;
  const polP = (DES_TRACES && DES_TRACES.policy_params) || {};

  const nAcr = Math.max(1, Math.min(30, Math.round(cfg.n_acr)));
  const nCtu = Math.max(1, Math.min(36, Math.round(cfg.n_ctu)));
  const nAgv = Math.max(1, Math.min(30, Math.round(cfg.n_agv)));
  const nAmm = Math.max(1, Math.min(8, Math.round(cfg.n_amm)));
  const nShifts = cfg.n_shifts >= 5 ? 5 : 1;
  const taktS = Number(polP.takt_s ?? 115.0);
  const delayMarginTakts = Number(polP.delay_margin_takts ?? 2.0);
  const machinesPerShift = Number(polP.machines_per_day ?? 238);
  const shiftS = machinesPerShift * taktS;
  const horizonS = nShifts * shiftS;
  const totalTicks = nShifts * machinesPerShift;

  const inboundPerShift = Math.max(0, Number(cfg.inbound || 0));
  const inboundPattern = inboundPerShift >= 450 ? 'two_wave_peak' : 'uniform';
  const ctuAvail = Math.max(0.25, Math.min(1.0, Number(cfg.ctu_avail ?? 0.95)));
  const ammMaxBatch = Math.max(1, Math.min(6, Math.round(cfg.amm_max_batch ?? (polP.amm_max_batch ?? 5))));
  const convTotalS = Math.max(50, Math.min(400, Number(cfg.conv_s ?? (polP.conv_total_s ?? 194))));
  const convOutCap = 20;
  const initStockMode = cfg.init_stock_mode || 'steady';
  const rackPolicy = cfg.rack_policy || 'flexible';
  const pullTriggerMode = cfg.pull_trigger_mode || 'box_place';

  const baseSPerM = 60.0 / 25.0;
  const acrCycleS = Number(polP.acr_cycle_s ?? 340.0);
  const ctuPickS = Number(polP.ctu_pick_s ?? 13.0);
  const ctuSwapS = Number(polP.ctu_swap_s ?? 13.0);
  const ctuEmptyDropS = Number(polP.ctu_empty_drop_s ?? 13.0);
  const ctuChargeS = Number(polP.charge_allow_s ?? 20.0);
  const ctuMttrS = 180.0;
  const agvMaxBatch = Number(polP.agv_max_batch ?? 3);
  const agvBatchWinS = Number(polP.agv_batch_window_s ?? 300.0);
  const agvLoadBoxS = Number(polP.agv_load_per_box_s ?? 100.0);
  const agvXyzDwellS = Number(polP.agv_xyz_dwell_s ?? 43.0);
  const agvUtTravelS = Number(polP.agv_under_table_travel_s ?? 14.0);
  const agvChargeS = Number(polP.charge_allow_s ?? 20.0);
  const ammOpenLidS = Number(polP.amm_open_lid_s ?? 12.0);
  const ammCollectS = Number(polP.amm_collect_empty_s ?? 35.0);
  const ammSupplyS = Number(polP.amm_supply_full_s ?? 35.0);
  const ammWhLoadS = Number(polP.amm_wh_load_per_box_s ?? 35.0);
  const ammWhDropS = Number(polP.amm_wh_drop_per_box_s ?? 10.0);
  const ammChargeS = Number(polP.charge_allow_s ?? 20.0);
  const ammSafetyS = 0.0;
  const rng = mulberry32(11);
  const rngUniform = (lo, hi) => lo + rng() * (hi - lo);

  // Build mutable ControlPoint cells from exported topology
  const nCells = simNet.cells.length;
  const cells = new Array(nCells);
  const cellIsLine = new Uint8Array(nCells);
  for (let i = 0; i < nCells; i++) {
    const raw = simNet.cells[i];
    cells[i] = {
      cid: i, name: raw[0], x: raw[1], z: raw[2], cause: raw[3],
      isCrossing: raw[4] === 1, isDoorOut: raw[5] === 1, isDoorRet: raw[6] === 1,
      occupant: null, waiters: [], passages: 0, passageTimes: [], totalBlockS: 0, maxBlockS: 0,
    };
    cellIsLine[i] = LINE_CAUSE_SET_JS.has(raw[3]) ? 1 : 0;
  }
  const byName = simNet.by_name;
  const chains = simNet.chains;
  const stationCid = simNet.station_cid;
  const watchers = simNet.crossing_watchers;
  const distCache = new Map();
  const cellDist = (c1, c2) => {
    const key = (c1 << 10) | c2;
    let d = distCache.get(key);
    if (d === undefined) {
      d = Math.hypot(cells[c2].x - cells[c1].x, cells[c2].z - cells[c1].z);
      distCache.set(key, d);
    }
    return d;
  };
  const canEnter = (mover, targetCid, nextIdx) => {
    const c = cells[targetCid];
    if (c.occupant !== null) return false;
    if (c.isCrossing && nextIdx + 1 < mover.steps.length) {
      const afterCid = mover.steps[nextIdx + 1].cid;
      if (cells[afterCid].occupant !== null) return false;
    }
    return true;
  };
  const ctuEnCids = Array.from({ length: CTU_DEPOT_ROWS_JS }, (_, r) => byName[`CTU_EN_${r}`]);
  const ctuExCids = Array.from({ length: CTU_DEPOT_ROWS_JS }, (_, r) => byName[`CTU_EX_${r}`]);
  const ctuBayCids = Array.from({ length: CTU_DEPOT_ROWS_JS }, (_, r) =>
    Array.from({ length: CTU_DEPOT_COLS_JS }, (_, p) => byName[`CTU_B_${r}_${p}`]));
  const agvEnCids = Array.from({ length: AGV_DEPOT_ROWS_JS }, (_, r) => byName[`AGV_EN_${r}`]);
  const agvExCids = Array.from({ length: AGV_DEPOT_ROWS_JS }, (_, r) => byName[`AGV_EX_${r}`]);
  const agvBayCids = Array.from({ length: AGV_DEPOT_ROWS_JS }, (_, r) =>
    Array.from({ length: AGV_DEPOT_COLS_JS }, (_, p) => byName[`AGV_B_${r}_${p}`]));

  const buildRouteCells = (fleet, corrStops, depotLane = -1) => {
    let seq;
    if (fleet === 'CTU' && depotLane >= 0) {
      seq = [ctuBayCids[depotLane][0]];
      for (let r = depotLane; r >= 0; r--) seq.push(ctuExCids[r]);
      seq = seq.concat(chains.ctu_depot_to_pt1, chains.ctu_main_out, chains.shutter_ws_out);
    } else if (fleet === 'AGV' && depotLane >= 0) {
      seq = [agvBayCids[depotLane][0]];
      for (let r = depotLane; r >= 0; r--) seq.push(agvExCids[r]);
      seq = seq.concat(chains.agv_out_prefix, chains.shutter_ws_out);
    } else {
      seq = fleet === 'CTU'
        ? chains.ctu_out_prefix.concat(chains.shutter_ws_out)
        : (fleet === 'AGV' ? chains.agv_out_prefix.concat(chains.shutter_ws_out) : chains.amm_out_prefix.concat(chains.shutter_ws_out));
    }
    const stopPos = new Map();
    for (let g = 0; g < corrStops.length; g++) {
      const [corr, stops] = corrStops[g];
      if (g > 0) {
        for (const c of chains.east_to_cross) seq.push(c);
        seq.push(byName.WS_SPLIT);
      }
      const baseIdx = seq.length;
      const seg = corr === 'UPPER'
        ? chains.upper_entry.concat(chains.upper_fuser, chains.upper_conveying, chains.upper_east)
        : chains.lower_entry.concat(chains.lower_dlp, chains.lower_image, chains.lower_east);
      for (const c of seg) seq.push(c);
      for (const [u, sn] of stops) {
        const tcid = stationCid[`${u}|${sn}`];
        const pos = baseIdx + seg.indexOf(tcid);
        stopPos.set(`${g}|${u}|${sn}`, pos);
      }
    }
    for (const c of chains.east_to_cross) seq.push(c);
    for (const c of chains.cross_to_pt33) seq.push(c);
    const suf = fleet === 'CTU'
      ? (depotLane >= 0 ? chains.ctu_ret_to_depot : chains.ctu_ret_suffix)
      : (fleet === 'AGV' ? chains.agv_ret_suffix : chains.amm_ret_suffix);
    for (const c of suf) seq.push(c);
    return { seq, stopPos };
  };

  const buildAcrRouteCellsJS = (blk, rackIdx, face, bayZIdx, isInbound, homeSlot, chargeTrip = false) => {
    const btag = blk === 1 ? 'B3' : 'B2';
    const chgK = AMS_PORT_Z_IDX_JS[blk].chg;
    const exitK = AMS_PORT_Z_IDX_JS[blk].exit;
    const enterK = AMS_PORT_Z_IDX_JS[blk].enter;
    const cidE = k => byName[`ACR_${btag}_E_${k}`];
    const cidN = l => byName[`ACR_${btag}_N_${l}`];
    const cidS = l => byName[`ACR_${btag}_S_${l}`];
    const cidA = (l, k) => byName[`ACR_${btag}_A${l}_${k}`];
    const cidAp = c => byName[`ACR_${btag}_AP_${c}`];
    const apL4V = byName[`ACR_${btag}_AP_L4_V`];
    const apEV = byName[`ACR_${btag}_AP_E_V`];
    const slotIdx = homeSlot % AMS_HOME_SLOTS_JS.length;
    const [, hRow, hCol] = AMS_HOME_SLOTS_JS[slotIdx];
    const homeCid = byName[`ACR_${btag}_H_${slotIdx}`];
    const lane = acrLaneForFaceJS(rackIdx, face);
    const needsTurn = (face === 1);
    const neededDir = needsTurn ? 'S' : 'N';
    const seq = [homeCid];
    const pushC = c => { if (seq[seq.length - 1] !== c) seq.push(c); };
    const goEDown = (fk, tk) => { for (let k = fk; k <= tk; k++) pushC(cidE(k)); };
    const goE10ToS = tl => { for (let l = 9; l >= tl; l--) pushC(cidS(l)); };
    const goNToE0 = sl => { for (let l = sl; l <= 9; l++) pushC(cidN(l)); pushC(cidE(0)); };
    const goSUpToN = sl => {
      const upL = sl === 9 ? 9 : 4;
      for (let l = sl; l >= upL; l--) pushC(cidS(l));
      for (let k = 9; k >= 1; k--) pushC(cidA(upL, k));
      pushC(cidN(upL));
      return upL;
    };
    const goHomeToE0 = () => {
      if (blk === 1) {
        if (hRow === 0) {
          goNToE0(hCol);
        } else {
          for (let c = hCol; c <= 10; c++) pushC(cidAp(c));
          pushC(apEV);
          pushC(cidE(0));
        }
      } else {
        if (hRow === 0) {
          const upL = goSUpToN(hCol);
          goNToE0(upL);
        } else {
          for (let c = hCol; c >= 4; c--) pushC(cidAp(c));
          pushC(apL4V);
          const upL = goSUpToN(4);
          goNToE0(upL);
        }
      }
    };
    const goE10ToHome = () => {
      if (blk === 0) {
        if (hRow === 0) {
          goE10ToS(hCol);
          pushC(homeCid);
        } else {
          pushC(apEV);
          for (let c = 10; c >= hCol; c--) pushC(cidAp(c));
          pushC(homeCid);
        }
      } else {
        if (hRow === 0) {
          const upL = hCol === 9 ? 9 : 4;
          goE10ToS(upL);
          for (let k = 9; k >= 1; k--) pushC(cidA(upL, k));
          for (let l = upL; l <= hCol; l++) pushC(cidN(l));
          pushC(homeCid);
        } else {
          goE10ToS(4);
          for (let k = 9; k >= 1; k--) pushC(cidA(4, k));
          pushC(cidN(4));
          pushC(apL4V);
          for (let c = 4; c <= hCol; c++) pushC(cidAp(c));
          pushC(homeCid);
        }
      }
    };
    const traverseLane = () => {
      if (!needsTurn) {
        for (let k = 9; k >= bayZIdx; k--) pushC(cidA(lane, k));
        const bIdx = seq.length - 1;
        for (let k = bayZIdx - 1; k >= 1; k--) pushC(cidA(lane, k));
        pushC(cidN(lane));
        return [bIdx, seq.length - 1, -1, -1];
      }
      // 3-pass open-end turnaround (180° turns strictly at open N_l and S_l!)
      for (let k = 9; k >= 1; k--) pushC(cidA(lane, k));
      pushC(cidN(lane));
      const t1Idx = seq.length - 1;
      for (let k = 1; k <= bayZIdx; k++) pushC(cidA(lane, k));
      const bIdx = seq.length - 1;
      for (let k = bayZIdx + 1; k <= 9; k++) pushC(cidA(lane, k));
      pushC(cidS(lane));
      const t2Idx = seq.length - 1;
      for (let k = 9; k >= 1; k--) pushC(cidA(lane, k));
      pushC(cidN(lane));
      return [bIdx, seq.length - 1, t1Idx, t2Idx];
    };
    let bayIdx = 0, portIdx = 0, aisleExitIdx = 0, chargeIdx = -1, turn1Idx = -1, turn2Idx = -1;
    if (isInbound) {
      goHomeToE0();
      if (chargeTrip) {
        goEDown(0, chgK);
        chargeIdx = seq.length - 1;
        goEDown(chgK + 1, enterK);
      } else {
        goEDown(0, enterK);
      }
      portIdx = seq.length - 1;
      goEDown(enterK + 1, 10);
      goE10ToS(lane);
      [bayIdx, aisleExitIdx, turn1Idx, turn2Idx] = traverseLane();
      if (blk === 1 && hRow === 0 && hCol >= lane) {
        for (let l = lane + 1; l <= hCol; l++) pushC(cidN(l));
        pushC(homeCid);
      } else if (blk === 1 && hRow === 1 && lane <= 4) {
        for (let l = lane + 1; l <= 4; l++) pushC(cidN(l));
        pushC(apL4V);
        for (let c = 4; c <= hCol; c++) pushC(cidAp(c));
        pushC(homeCid);
      } else {
        goNToE0(lane);
        goEDown(0, 10);
        goE10ToHome();
      }
    } else {
      if (blk === 0 && hRow === 0 && hCol >= lane) {
        for (let l = hCol; l >= lane; l--) pushC(cidS(l));
      } else if (blk === 0 && hRow === 1 && lane <= 4) {
        for (let c = hCol; c >= 4; c--) pushC(cidAp(c));
        pushC(apL4V);
        for (let l = 4; l >= lane; l--) pushC(cidS(l));
      } else {
        goHomeToE0();
        goEDown(0, 10);
        goE10ToS(lane);
      }
      [bayIdx, aisleExitIdx, turn1Idx, turn2Idx] = traverseLane();
      goNToE0(lane);
      goEDown(0, exitK);
      portIdx = seq.length - 1;
      goEDown(exitK + 1, 10);
      if (chargeTrip) {
        goE10ToS(4);
        for (let k = 9; k >= 1; k--) pushC(cidA(4, k));
        goNToE0(4);
        goEDown(0, chgK);
        chargeIdx = seq.length - 1;
        goEDown(chgK + 1, 10);
      }
      goE10ToHome();
    }
    return { seq, bayIdx, portIdx, chargeIdx, lane, neededDir, aisleExitIdx, turn1Idx, turn2Idx, needsTurn };
  };

  // Fixed Block 2 (South) vs Block 3 (North) ACR separation + balanced ABC slotting
  const nB2 = Math.floor((nAcr + 1) / 2);
  const nB3 = nAcr - nB2;
  const b2Share = nAcr > 0 ? (nB2 / nAcr) : 1.0;
  const acrBlkOfIdx = new Array(nAcr);
  for (let i = 0; i < nAcr; i++) acrBlkOfIdx[i] = i < nB2 ? 0 : 1;

  const homes = makeHomePositionsJS(nAcr, nCtu, nAgv, nAmm, acrBlkOfIdx);
  const acrHomeSlots = homes.acrSlots;
  const acrs = Array.from({ length: nAcr }, (_, i) => new VehicleTrackerJS(`ACR_${i + 1}`, 'ACR', homes.ACR[i]));
  const ctus = Array.from({ length: nCtu }, (_, i) => new VehicleTrackerJS(`CTU_${i + 1}`, 'CTU', homes.CTU[i]));
  const agvs = Array.from({ length: nAgv }, (_, i) => new VehicleTrackerJS(`AGV_${i + 1}`, 'AGV', homes.AGV[i]));
  const amms = Array.from({ length: nAmm }, (_, i) => new VehicleTrackerJS(`AMM_${i + 1}`, 'AMM', homes.AMM[i]));
  const vehOff = { ACR: 0, CTU: nAcr, AGV: nAcr + nCtu, AMM: nAcr + nCtu + nAgv };

  // Assign CTU SKUs across Block 2 & Block 3 proportionally to (nB2, nB3) + ABC lane-spread slotting
  const nSkus = rawSkus.length;
  const ctuIdxBoxes = [];
  let totCtuBoxes = 0;
  for (let i = 0; i < nSkus; i++) {
    if (rawSkus[i][5] === 0) {
      const bd = skuSim[i][4] !== undefined ? skuSim[i][4] : (machinesPerShift * rawSkus[i][6] / Math.max(1e-6, rawSkus[i][7]));
      ctuIdxBoxes.push([i, bd]);
      totCtuBoxes += bd;
    }
  }
  ctuIdxBoxes.sort((a, b) => (b[1] - a[1]) || (a[0] - b[0]));
  const hanconEst = nB3 > 0 ? 6.0 : 0.0;
  const targetB2 = nB3 > 0 ? Math.max(0, (totCtuBoxes + hanconEst) * b2Share - hanconEst) : totCtuBoxes;
  const targetB3 = Math.max(0, totCtuBoxes - targetB2);
  let curB2 = 0, curB3 = 0;
  const skuAcrSlot = new Array(nSkus).fill(null);
  const blkPos = [0, 0];
  for (const [sidx, bd] of ctuIdxBoxes) {
    const blk = (nB3 === 0 || (targetB2 - curB2) >= (targetB3 - curB3) - 1e-6) ? 0 : 1;
    if (blk === 0) curB2 += bd; else curB3 += bd;
    const pos = blkPos[blk]++;
    const pair = ACR_ABC_FACE_SLOTS_JS[pos % 16];
    const vzs = acrValidBayZsJS(blk, pair[0]);
    skuAcrSlot[sidx] = [blk, pair[0], pair[1], vzs[Math.floor(pos / 16) % vzs.length]];
  }

  // Initialize 488 Live SKUs
  const liveSkus = new Array(nSkus);
  const skusByUnit = { 'FUSER': [], 'CONVEYING ASSY': [], 'DLP': [], 'IMAGE': [] };
  const stCodeOfSku = new Int32Array(nSkus);
  const invSkuCfg = new Array(nSkus);
  for (let i = 0; i < nSkus; i++) {
    const r = rawSkus[i];
    const sm = skuSim[i];
    const partNo = r[0], unit = r[2], std = r[3], stdNum = r[4], modeIdx = r[5], usage = r[6], qtyBox = r[7];
    const mode = MODE_NAMES_JS[modeIdx];
    const corr = (unit === 'FUSER' || unit === 'CONVEYING ASSY') ? 'UPPER' : 'LOWER';
    const goS = sm[0] * baseSPerM;
    const backS = sm[1] * baseSPerM;
    const secPerBox = (qtyBox / usage) * taktS;
    let baseLt = 0.0;
    if (modeIdx === 0) {
      baseLt = acrCycleS + convTotalS + ctuPickS + goS + ctuSwapS;
    } else if (modeIdx === 1) {
      const agvLineOpS = 2.0 * agvXyzDwellS + agvUtTravelS;
      baseLt = agvBatchWinS + goS + agvLineOpS;
    } else {
      const tripHandle = ammMaxBatch * (ammWhLoadS + ammWhDropS + ammOpenLidS + ammCollectS + ammSupplyS);
      baseLt = goS + tripHandle + ammSafetyS;
    }
    const pol = computeSkuPullPolicyJS(modeIdx, usage, qtyBox, secPerBox, baseLt, {
      taktS, pullTriggerMode, rackPolicy, delayMarginTakts, acrCycleS, agvBatchWinS, ctuAvail,
    });
    const maxB = pol.maxB;
    const rop = pol.rop;
    let initH = rngUniform(pol.initLo, pol.initHi);
    if (initStockMode === 'zero') initH = 0.0;
    else if (initStockMode === 'one_box') initH = qtyBox;
    const sk = {
      idx: i, partNo, unit, std, stdNum, modeIdx, mode, corr, usage, qtyBox,
      processK: sm[2], cellconMat: sm[3], goS, backS, rop, maxB, onHand: initH,
      onOrder: 0, inTransitDeliv: 0, stockoutEvents: 0,
    };
    liveSkus[i] = sk;
    skusByUnit[unit].push(sk);
    stCodeOfSku[i] = UNIT_IDX_JS[unit] * 20 + (stdNum - 1);
    invSkuCfg[i] = [Math.round(rop * 100) * 0.01, maxB, Math.round(initH * 100) * 0.01];
  }

  // Event loop state
  const pq = new DesMinHeap();
  let evSeq = 0;
  const push = (t, kind, payload) => { pq.push([t, ++evSeq, kind, payload]); };

  const EV_MOVER_ARRIVE = 1, EV_MOVER_DWELL = 2, EV_START_DELAYED = 3, EV_ACR_AISLE_EXIT = 4,
        EV_TICK = 5, EV_INBOUND_ARR = 6, EV_INBOUND_DONE = 7, EV_ACR_CONV_DROP = 8,
        EV_CONV_READY = 9, EV_CONV_PICKED = 10, EV_PT32_DROP = 11, EV_CTU_FREE = 12,
        EV_HANCON_DELIV = 13, EV_AGV_DEPART = 14, EV_AGV_FREE = 15, EV_AMM_DEADLINE = 16,
        EV_AMM_FREE = 17, EV_SKU_DELIVER = 18, EV_ACR_RETURNED = 19, EV_INBOUND_PICKED = 20,
        EV_CTU_DEPOT_ENTER = 21, EV_CTU_DEPOT_ARRIVED = 22, EV_AGV_DEPOT_ENTER = 23, EV_AGV_DEPOT_ARRIVED = 24;

  const activeMovers = new Set();
  const acrQueues = [[], []];
  const acrAisleLock = [new Int32Array(10), new Int32Array(10)];
  const ctuReady = [];
  const agvPending = { UPPER: [], LOWER: [] };
  const agvStaging = [];
  let ammPending = [];

  const makeDepotManagerJS = (fleet, vehicles, enCids, bayCids, exCids, entryGateCid, initSlotFn, minActiveLanes, stepSPerM) => {
    const nLanes = bayCids.length;
    const nCols = bayCids[0].length;
    const laneSlots = Array.from({ length: nLanes }, () => new Array(nCols).fill(-1));
    const laneCount = new Int32Array(nLanes);
    let rrLane = 0;
    const nV = vehicles.length;
    const vehMode = new Array(nV).fill('PARKED');
    const vehLane = new Int32Array(nV);
    const vehPos = new Int32Array(nV);
    const vehParkedSince = new Float64Array(nV);
    const parkedTokens = Array.from({ length: nV }, (_, i) => ({ parked: fleet, vid: i }));
    const vidByName = new Map();
    const bayToRc = new Map();
    for (let r = 0; r < nLanes; r++) {
      for (let p = 0; p < nCols; p++) bayToRc.set(bayCids[r][p], [r, p]);
    }
    for (let i = 0; i < nV; i++) {
      vidByName.set(vehicles[i].vid, i);
      const [r, p] = initSlotFn(i, nV);
      laneSlots[r][p] = i;
      laneCount[r] += 1;
      vehMode[i] = 'PARKED';
      vehLane[i] = r;
      vehPos[i] = p;
      vehParkedSince[i] = i * 1e-4;
      cells[bayCids[r][p]].occupant = parkedTokens[i];
      vehicles[i].availableAt = p === 0 ? 0.0 : Infinity;
    }
    const buildSteps = (cids, note) => cids.map((cid, k) => ({
      cid,
      travelS: k === 0 ? 0 : cellDist(cids[k - 1], cid) * stepSPerM,
      state: 1, full: 0, empty: 0, note, dwells: null, retPrio: false,
    }));
    return {
      bayToRc,
      pickHead(now) {
        let bestVid = -1, bestLane = -1, bestT = Infinity;
        for (let r = 0; r < nLanes; r++) {
          const vid = laneSlots[r][0];
          if (vid < 0 || vehMode[vid] !== 'PARKED') continue;
          if (vehicles[vid].availableAt > now + 1e-9) continue;
          const pt = vehParkedSince[vid];
          if (pt < bestT || (pt === bestT && r < bestLane)) { bestT = pt; bestVid = vid; bestLane = r; }
        }
        return bestVid >= 0 ? [bestVid, bestLane] : null;
      },
      markStaging(vid) {
        const r = vehLane[vid];
        vehMode[vid] = 'STAGING';
        vehicles[vid].availableAt = Infinity;
        const c = cells[bayCids[r][0]];
        return [r, [c.x, c.z]];
      },
      markDeparting(vid) {
        const r = vehLane[vid];
        vehMode[vid] = 'ACTIVE';
        vehicles[vid].availableAt = Infinity;
        return r;
      },
      beginReturnEntry(vid, now, doneEvKind) {
        let r = -1;
        const pools = [Math.min(minActiveLanes, nLanes), nLanes];
        for (const poolN of pools) {
          let bestR = -1, bestCnt = Infinity, bestOrd = Infinity;
          for (let i = 0; i < poolN; i++) {
            if (laneCount[i] >= nCols) continue;
            const cnt = laneCount[i];
            const ord = (i - rrLane + poolN * 8) % poolN;
            if (cnt < bestCnt || (cnt === bestCnt && ord < bestOrd)) {
              bestR = i; bestCnt = cnt; bestOrd = ord;
            }
          }
          if (bestR >= 0) { r = bestR; rrLane = (bestR + 1) % poolN; break; }
        }
        if (r < 0) { r = 0; for (let i = 1; i < nLanes; i++) if (laneCount[i] < laneCount[r]) r = i; }
        const tailP = nCols - 1;
        laneCount[r] += 1;
        vehMode[vid] = 'ENTERING';
        vehLane[vid] = r;
        vehPos[vid] = tailP;
        vehParkedSince[vid] = now;
        vehicles[vid].availableAt = Infinity;
        const cids = [entryGateCid];
        for (let i = 0; i <= r; i++) cids.push(enCids[i]);
        cids.push(bayCids[r][tailP]);
        startMover(vehicles[vid], buildSteps(cids, `${fleet}→Bãi chờ`), now, [doneEvKind, [vid, r, tailP]], true, true);
      },
      onStepArrived(vid, r, p, now, doneEvKind, onHeadReady) {
        laneSlots[r][p] = vid;
        vehLane[vid] = r;
        vehPos[vid] = p;
        if (p > 0 && laneSlots[r][p - 1] < 0 && cells[bayCids[r][p - 1]].occupant === null) {
          vehMode[vid] = 'SHIFTING';
          startMover(vehicles[vid], buildSteps([bayCids[r][p], bayCids[r][p - 1]], `${fleet} dồn hàng bãi`), now, [doneEvKind, [vid, r, p - 1]], true, true);
          return;
        }
        vehMode[vid] = 'PARKED';
        cells[bayCids[r][p]].occupant = parkedTokens[vid];
        if (p === 0) {
          vehicles[vid].availableAt = now;
          onHeadReady(now);
        }
      },
      onBayReleased(cid, moverVidName, now, doneEvKind) {
        const rc = bayToRc.get(cid);
        if (!rc) return;
        const [r, p] = rc;
        const midx = vidByName.get(moverVidName);
        if (midx !== undefined && laneSlots[r][p] === midx) laneSlots[r][p] = -1;
        if (p === 0 && laneCount[r] > 0) laneCount[r] -= 1;
        if (p + 1 < nCols) {
          const behind = laneSlots[r][p + 1];
          if (behind >= 0 && vehMode[behind] === 'PARKED' && vehPos[behind] === p + 1 && cells[cid].occupant === null) {
            vehMode[behind] = 'SHIFTING';
            startMover(vehicles[behind], buildSteps([bayCids[r][p + 1], cid], `${fleet} dồn hàng bãi`), now, [doneEvKind, [behind, r, p]], true, true);
          }
        }
      },
    };
  };
  const depotSPerM = Math.max(baseSPerM, DEPOT_STEP_S_PER_M_JS);
  const ctuDepot = makeDepotManagerJS('CTU', ctus, ctuEnCids, ctuBayCids, ctuExCids, byName.WH_RET_EV_10, ctuInitSlotJS, 3, depotSPerM);
  const agvDepot = makeDepotManagerJS('AGV', agvs, agvEnCids, agvBayCids, agvExCids, byName.AGV_CHARGE_A, agvInitSlotJS, AGV_DEPOT_ROWS_JS, depotSPerM);

  let convOutCount = 0;
  const convOutWaiters = [];
  const convItems = [], vSwaps = [], opSwaps = [];
  const invOrders = [], invDispatches = [], invDeliveries = [], invStockouts = [];
  const stockoutLog = [];
  const firstDelivT = new Array(nSkus).fill(null);
  const day1Missed = { 'FUSER': 0, 'CONVEYING ASSY': 0, 'DLP': 0, 'IMAGE': 0 };
  let day1Stops = 0, day2to5Stops = 0;
  let firstStopS = null, firstStopInfo = '';
  let cellconSinceHancon = 0, hanconSupplied = 0;
  const hanconRackCap = 96;
  let hanconRackLevel = hanconRackCap, hanconRackMin = hanconRackCap;
  const cellconEmptyBuf = { P: 0, S: 0 };
  const hanconSortedFull = { P: 0, S: 0 };
  let hanconBaffaRecycled = 0;

  const estCtuCycle = 813.0;
  let ctuFailProb = 0.0, ctuEffMttr = 0.0;
  if (ctuAvail <= 0.30) {
    ctuFailProb = 8.0 / 11.0; ctuEffMttr = 360.0;
  } else if (ctuAvail < 0.9999) {
    const rawR = (1.0 - ctuAvail) / ctuAvail;
    ctuFailProb = Math.min(0.55, rawR * estCtuCycle / ctuMttrS);
    ctuEffMttr = (rawR * estCtuCycle) / ctuFailProb;
  }

  // Schedule ACR inbound putaway arrivals (balanced across Block 2 & Block 3)
  if (inboundPerShift > 0 && nAcr > 0) {
    const totalIn = Math.round(inboundPerShift * nShifts);
    const perSh = Math.round(inboundPerShift);
    let idxIn = 0;
    for (let sh = 0; sh < nShifts; sh++) {
      const baseT = sh * shiftS;
      const cnt = sh < nShifts - 1 ? perSh : Math.max(0, totalIn - idxIn);
      for (let k = 0; k < cnt; k++) {
        let off;
        if (inboundPattern === 'two_wave_peak') {
          const u = rng();
          off = u < 0.35 ? rngUniform(1800, 7200) : (u < 0.70 ? rngUniform(14400, 19800) : rngUniform(0, shiftS - 60));
        } else {
          off = (k + 0.5) * (shiftS / Math.max(1, cnt));
        }
        const blkIn = nB3 === 0 ? 0 : ((Math.floor((idxIn + 1) * b2Share + 1e-9) > Math.floor(idxIn * b2Share + 1e-9)) ? 0 : 1);
        push(baseT + off, EV_INBOUND_ARR, [blkIn, idxIn++]);
      }
    }
  }

  // ControlPoint Mover helpers
  const tryWakeCell = (cid, now) => {
    const c = cells[cid];
    while (c.waiters.length) {
      if (c.occupant !== null) return;
      let chosenI = -1;
      if (c.isCrossing) {
        for (let wi = 0; wi < c.waiters.length; wi++) {
          const w = c.waiters[wi];
          if (w.isReturnPriority && canEnter(w, cid, w.stepIdx + 1)) { chosenI = wi; break; }
        }
      }
      if (chosenI < 0) {
        for (let wi = 0; wi < c.waiters.length; wi++) {
          const w = c.waiters[wi];
          if (canEnter(w, cid, w.stepIdx + 1)) { chosenI = wi; break; }
        }
      }
      if (chosenI < 0) return;
      const w = chosenI === 0 ? c.waiters.shift() : c.waiters.splice(chosenI, 1)[0];
      w.waitingOnCid = -1;
      attemptEnter(w, w.stepIdx + 1, now);
      return;
    }
  };

  const releaseCell = (cid, mover, now) => {
    const c = cells[cid];
    if (c.occupant === mover) c.occupant = null;
    tryWakeCell(cid, now);
    const wList = watchers[String(cid)];
    if (wList) {
      for (let i = 0; i < wList.length; i++) tryWakeCell(wList[i], now);
    }
  };

  const runDwellOrAdvance = (mover, now) => {
    const step = mover.steps[mover.stepIdx];
    const dwells = step.dwells;
    if (dwells && mover.dwellIdx < dwells.length) {
      const d = dwells[mover.dwellIdx];
      let dur = d[0], dState = d[1], dfull = d[2], dempty = d[3], dnote = d[4], demit = d[5], dcause = d[6], doffX = d[7];
      if (dcause === 'CONV_OUT_GATE') {
        if (convOutCap > 0 && convOutCount >= convOutCap) {
          convOutWaiters.push([mover, now]);
          return;
        }
        convOutCount += 1;
        dcause = '';
      } else if (typeof dcause === 'string' && dcause.startsWith('CONV_AT:')) {
        const arrT = Number(dcause.slice(8));
        if (now < arrT - 1e-6) {
          const cw = cells[mover.currCell];
          mover.tracker.addInterval(now, arrT, 3, horizonS, [[cw.x, cw.z]], 0, 0, 'Wait Oricon @1', '');
          push(arrT, EV_MOVER_DWELL, mover);
          return;
        }
        dcause = '';
      }
      mover.dwellIdx += 1;
      const c = cells[mover.currCell];
      const pt = [Math.round((c.x + doffX) * 100) * 0.01, c.z];
      const ptsD = (doffX !== 0 && dState <= 1) ? [[c.x, c.z], pt] : [pt];
      mover.tracker.addInterval(now, now + dur, dState, horizonS, ptsD, dfull, dempty, dnote, dcause);
      if (demit) push(now + dur, demit[0], demit[1]);
      push(now + dur, EV_MOVER_DWELL, mover);
      return;
    }
    const nextIdx = mover.stepIdx + 1;
    if (nextIdx >= mover.steps.length) {
      const lastCid = mover.currCell;
      mover.currCell = -1;
      activeMovers.delete(mover);
      if (!mover.keepLastCell) {
        mover.tracker.availableAt = now;
        if (lastCid >= 0) releaseCell(lastCid, mover, now);
      }
      push(now, mover.doneEvent[0], mover.doneEvent[1]);
      return;
    }
    attemptEnter(mover, nextIdx, now);
  };

  const attemptEnter = (mover, nextIdx, now) => {
    const step = mover.steps[nextIdx];
    const targetCid = step.cid;
    const targetCell = cells[targetCid];
    if (canEnter(mover, targetCid, nextIdx)) {
      if (mover.blockedSince !== null) {
        const blkDur = now - mover.blockedSince;
        mover.tracker.addInterval(mover.blockedSince, now, 2, horizonS, [mover.blockedPos], mover.blockedFull, mover.blockedEmpty, `${mover.blockedCause} wait`, mover.blockedCause);
        targetCell.totalBlockS += blkDur;
        if (blkDur > targetCell.maxBlockS) targetCell.maxBlockS = blkDur;
        mover.blockedSince = null;
        mover.waitingOnCid = -1;
      }
      targetCell.occupant = mover;
      if (targetCell.isDoorOut || targetCell.isDoorRet) {
        targetCell.passages += 1;
        targetCell.passageTimes.push(now);
      }
      if (mover.currCell < 0) {
        mover.currCell = targetCid;
        mover.stepIdx = nextIdx;
        mover.dwellIdx = 0;
        runDwellOrAdvance(mover, now);
      } else {
        const prevCid = mover.currCell;
        const prevCell = cells[prevCid];
        const ts = step.travelS;
        mover.tracker.addInterval(now, now + ts, step.state, horizonS, [[prevCell.x, prevCell.z], [targetCell.x, targetCell.z]], step.full, step.empty, step.note, '');
        push(now + ts, EV_MOVER_ARRIVE, [mover, prevCid, targetCid, nextIdx]);
      }
    } else {
      if (mover.blockedSince === null) {
        mover.blockedSince = now;
        mover.blockedPos = mover.currCell >= 0 ? [cells[mover.currCell].x, cells[mover.currCell].z] : mover.tracker.home;
        mover.blockedCause = targetCell.cause;
        mover.blockedFull = step.full;
        mover.blockedEmpty = step.empty;
        mover.isReturnPriority = step.retPrio;
      }
      if (mover.waitingOnCid !== targetCid) {
        mover.waitingOnCid = targetCid;
        targetCell.waiters.push(mover);
      }
    }
  };

  const startMover = (v, steps, now, doneEvent, alreadyAtFirstCell = false, keepLastCell = false) => {
    v.availableAt = Infinity;
    const m = { tracker: v, steps, doneEvent, currCell: -1, stepIdx: -1, dwellIdx: 0, blockedSince: null, blockedPos: v.home, blockedCause: '', blockedFull: 0, blockedEmpty: 0, waitingOnCid: -1, isReturnPriority: false, keepLastCell };
    activeMovers.add(m);
    if (alreadyAtFirstCell) {
      const firstCid = steps[0].cid;
      cells[firstCid].occupant = m;
      m.currCell = firstCid;
      m.stepIdx = 0;
      m.dwellIdx = 0;
      runDwellOrAdvance(m, now);
    } else {
      attemptEnter(m, 0, now);
    }
  };

  const buildScaledSteps = (seq, firstStIdx, lastStIdx, targetGoS, targetBackS, dwellsMap, cargoList, retPrioSet, goStartIdx = 0) => {
    const nSeq = seq.length;
    const baseTs = new Float64Array(nSeq);
    let lineGo = 0, extGo = 0, lineBk = 0, extBk = 0;
    for (let k = 1; k < nSeq; k++) {
      const bt = cellDist(seq[k - 1], seq[k]) * baseSPerM;
      baseTs[k] = bt;
      if (k > goStartIdx && k <= firstStIdx) {
        if (cellIsLine[seq[k]]) lineGo += bt; else extGo += bt;
      } else if (k > lastStIdx) {
        if (cellIsLine[seq[k]]) lineBk += bt; else extBk += bt;
      }
    }
    const goScale = extGo > 1e-6 ? Math.min(1.85, Math.max(0.55, (targetGoS - lineGo) / extGo)) : 1.0;
    const bkScale = extBk > 1e-6 ? Math.min(1.85, Math.max(0.55, (targetBackS - lineBk) / extBk)) : 1.0;
    const steps = new Array(nSeq);
    for (let k = 0; k < nSeq; k++) {
      const cid = seq[k];
      const cg = cargoList[k];
      let ts = 0;
      if (k > 0) {
        if (k <= goStartIdx) ts = baseTs[k];
        else if (k <= firstStIdx) ts = cellIsLine[cid] ? baseTs[k] : baseTs[k] * goScale;
        else if (k <= lastStIdx) ts = baseTs[k];
        else ts = cellIsLine[cid] ? baseTs[k] : baseTs[k] * bkScale;
      }
      steps[k] = {
        cid, travelS: ts > 0 ? ts : 0, state: cg[0], full: cg[1], empty: cg[2], note: cg[3],
        dwells: dwellsMap.get(k) || null, retPrio: Boolean(retPrioSet && retPrioSet.has(k)),
      };
    }
    return steps;
  };

  const findFreeVeh = (list, now, allowedBlk = -1) => {
    let bestI = -1, bestA = Infinity;
    for (let i = 0; i < list.length; i++) {
      if (allowedBlk >= 0 && acrBlkOfIdx[i] !== allowedBlk) continue;
      const av = list[i].availableAt;
      if (av <= now + 1e-9 && av < bestA) { bestA = av; bestI = i; }
    }
    return bestI;
  };

  // ACR Dispatch (Strict 1-Way Right-Hand-Only Zero-Stop Express Ring + WCS Narrow-Aisle Lock)
  const acrSPerM = 1.0 / ACR_SPEED_M_S_JS;
  const wakeConvOutWaiter = now => {
    while (convOutWaiters.length && (convOutCap <= 0 || convOutCount < convOutCap)) {
      const [wm, waitSince] = convOutWaiters.shift();
      const blkDur = Math.max(0, now - waitSince);
      if (blkDur > 1e-9 && wm.currCell >= 0) {
        const wc = cells[wm.currCell];
        const wd = wm.steps[wm.stepIdx].dwells[wm.dwellIdx];
        wm.tracker.addInterval(waitSince, now, 2, horizonS, [[wc.x, wc.z]], wd[2], wd[3], 'Outbound conveyor full', 'CONV_OUT_FULL');
      }
      runDwellOrAdvance(wm, now);
    }
  };

  const acrTargetForJob = (blk, jobType, sidx) => {
    let rackIdx, face, bayZ;
    if (jobType === 0) {
      const sl = skuAcrSlot[sidx];
      rackIdx = sl[1]; face = sl[2]; bayZ = sl[3];
    } else {
      [rackIdx, face, bayZ] = acrAuxSlotJS(blk, sidx);
    }
    return [rackIdx, face, bayZ, acrLaneForFaceJS(rackIdx, face)];
  };

  const pickAcrJobIdx = (blk, q) => {
    const qCnt = new Map();
    for (let i = 0; i < q.length; i++) {
      if (q[i][1] === 0) qCnt.set(q[i][2], (qCnt.get(q[i][2]) || 0) + 1);
    }
    const seenSku = new Set();
    let bestPrio = 99, bestUrg = Infinity, bestI = -1;
    for (let i = 0; i < q.length; i++) {
      const [rq, jt, sidx] = q[i];
      const [, , , lane] = acrTargetForJob(blk, jt, sidx);
      if (acrAisleLock[blk][lane] > 0) continue;
      let prio, urg;
      if (jt === 0) {
        if (seenSku.has(sidx)) continue;
        seenSku.add(sidx);
        const sk = liveSkus[sidx];
        const pastAcr = Math.max(0, sk.onOrder - (qCnt.get(sidx) || 1));
        urg = ((sk.onHand + pastAcr * sk.qtyBox) / sk.usage) * taktS - sk.goS;
        prio = 0;
      } else if (jt === 1) {
        prio = 1; urg = rq;
      } else {
        prio = 2; urg = rq;
      }
      if (prio < bestPrio || (prio === bestPrio && urg < bestUrg)) {
        bestPrio = prio; bestUrg = urg; bestI = i;
      }
    }
    return bestI;
  };

  const tryDispatchAcr = now => {
    for (let blk = 0; blk < 2; blk++) {
      const q = acrQueues[blk];
      while (q.length) {
        const vid = findFreeVeh(acrs, now, blk);
        if (vid < 0) break;
        const pickI = pickAcrJobIdx(blk, q);
        if (pickI < 0) break;
        const item = q.splice(pickI, 1)[0];
        const reqT = item[0], jobType = item[1], sidx = item[2], inCidx = item[3]; // 0=OUT, 1=HANC, 2=INB
        const v = acrs[vid];
        v.trips += 1; v.boxes += 1;
        const [rackIdx, face, bayZ, lane] = acrTargetForJob(blk, jobType, sidx);
        acrAisleLock[blk][lane] += 1;
        const isInb = jobType === 2;
        const doCharge = (v.trips % 3) === 0;
        const rt = buildAcrRouteCellsJS(blk, rackIdx, face, bayZ, isInb, acrHomeSlots[vid], doCharge);
        const seq = rt.seq, nSeq = seq.length;
        const travelTs = new Float64Array(nSeq);
        let totTr = 0;
        for (let k = 1; k < nSeq; k++) {
          const dt = cellDist(seq[k - 1], seq[k]) * acrSPerM;
          travelTs[k] = dt;
          totTr += dt;
        }
        const portDwell = Math.min(ACR_PORT_DWELL_S_JS, acrCycleS * 0.25);
        const chargeDwell = rt.chargeIdx >= 0 ? ACR_OPP_CHARGE_S_JS : 0.0;
        const turnTotalS = rt.needsTurn ? (2.0 * ACR_TURN_180_S_JS) : 0.0;
        const remCycle = Math.max(45.0, acrCycleS - totTr - portDwell - chargeDwell - turnTotalS);
        const shelfDwell = Math.min(125.0, remCycle);
        const homeSyncDwell = Math.max(0.0, remCycle - shelfDwell);
        const bLbl = blk === 1 ? 'B3' : 'B2';
        const steps = new Array(nSeq);
        if (isInb) {
          const tag = `IN#${sidx}`;
          for (let k = 0; k < nSeq; k++) {
            let stS, fc, ec, nt;
            if (k <= rt.portIdx) { stS = 1; fc = 0; ec = 0; nt = `${tag}→Enter`; }
            else if (k <= rt.bayIdx) { stS = 0; fc = 1; ec = 0; nt = `${tag}→R${rackIdx + 1}`; }
            else { stS = 1; fc = 0; ec = 0; nt = `${tag}→Home`; }
            const dwells = k === rt.portIdx
              ? [[portDwell, 3, 1, 0, `${tag} pick @Enter`, null, '', 0]]
              : (k === rt.bayIdx
                ? [[shelfDwell, 3, 1, 0, `${tag} put R${rackIdx + 1}`, null, '', 0]]
                : (rt.needsTurn && k === rt.turn1Idx
                  ? [[ACR_TURN_180_S_JS, 0, 1, 0, 'Turn 180° N→S', null, '', 0]]
                  : (rt.needsTurn && k === rt.turn2Idx
                    ? [[ACR_TURN_180_S_JS, 1, 0, 0, 'Turn 180° S→N', null, '', 0]]
                    : (k === rt.chargeIdx
                      ? [[chargeDwell, 4, 0, 0, `Charge ${Math.round(chargeDwell)}s @ACR ${bLbl}`, null, '', 0]]
                      : (k === nSeq - 1 && homeSyncDwell > 0.5 ? [[homeSyncDwell, 3, 0, 0, 'WCS turnaround', null, '', 0]] : null)))));
            let onArr = null;
            if (k === rt.portIdx && inCidx !== null) onArr = [EV_INBOUND_PICKED, inCidx];
            else if (k === rt.aisleExitIdx) onArr = [EV_ACR_AISLE_EXIT, [blk, lane]];
            steps[k] = { cid: seq[k], travelS: travelTs[k], state: stS, full: fc, empty: ec, note: nt, dwells, retPrio: false, onArrive: onArr };
          }
          startMover(v, steps, now, [EV_INBOUND_DONE, vid]);
        } else {
          if (jobType === 0) invDispatches.push([Math.round(now * 10) * 0.1, sidx, vehOff.ACR + vid, 0]);
          const tag = jobType === 1 ? `HANC#${sidx}` : liveSkus[sidx].partNo;
          for (let k = 0; k < nSeq; k++) {
            let stS, fc, ec, nt;
            if (k <= rt.bayIdx) { stS = 1; fc = 0; ec = 0; nt = `${tag}→R${rackIdx + 1}`; }
            else if (k <= rt.portIdx) { stS = 0; fc = 1; ec = 0; nt = `${tag}→Exit`; }
            else { stS = 1; fc = 0; ec = 0; nt = `${tag}→Home`; }
            const dwells = k === rt.bayIdx
              ? [[shelfDwell, 3, 1, 0, `${tag} lift R${rackIdx + 1}`, null, '', 0]]
              : (rt.needsTurn && k === rt.turn1Idx
                ? [[ACR_TURN_180_S_JS, 1, 0, 0, 'Turn 180° N→S', null, '', 0]]
                : (rt.needsTurn && k === rt.turn2Idx
                  ? [[ACR_TURN_180_S_JS, 0, 1, 0, 'Turn 180° S→N', null, '', 0]]
                  : (k === rt.portIdx
                    ? [[portDwell, 3, 1, 0, `${tag} drop @Exit`, [EV_ACR_CONV_DROP, [blk, reqT, jobType, sidx]], 'CONV_OUT_GATE', 0]]
                    : (k === rt.chargeIdx
                      ? [[chargeDwell, 4, 0, 0, `Charge ${Math.round(chargeDwell)}s @ACR ${bLbl}`, null, '', 0]]
                      : (k === nSeq - 1 && homeSyncDwell > 0.5 ? [[homeSyncDwell, 3, 0, 0, 'WCS turnaround', null, '', 0]] : null)))));
            const onArr = k === rt.aisleExitIdx ? [EV_ACR_AISLE_EXIT, [blk, lane]] : null;
            steps[k] = { cid: seq[k], travelS: travelTs[k], state: stS, full: fc, empty: ec, note: nt, dwells, retPrio: false, onArrive: onArr };
          }
          startMover(v, steps, now, [EV_ACR_RETURNED, vid]);
        }
      }
    }
  };

  // CTU Dispatch (1-to-1 + Sequential FIFO Depot)
  const tryDispatchCtu = now => {
    while (ctuReady.length) {
      const picked = ctuDepot.pickHead(now);
      if (!picked) break;
      const [vid, depotLane] = picked;
      let bestPos = 0, bestUrg = Infinity;
      for (let i = 0; i < ctuReady.length; i++) {
        const it = ctuReady[i];
        const skU = liveSkus[it[3]];
        const urg = ((skU.onHand + skU.inTransitDeliv * skU.qtyBox) / skU.usage) * taktS - skU.goS;
        if (urg < bestUrg) { bestUrg = urg; bestPos = i; }
      }
      const it = ctuReady.splice(bestPos, 1)[0];
      const reqT = it[1], sidx = it[3], outCidx = it[4], convReadyT = it[5] ?? now;
      ctuDepot.markDeparting(vid);
      const v = ctus[vid];
      v.trips += 1; v.boxes += 1;
      const sk = liveSkus[sidx];
      sk.inTransitDeliv += 1;
      const ctuGv = vehOff.CTU + vid;
      invDispatches.push([Math.round(now * 10) * 0.1, sidx, ctuGv, 1]);
      const { seq, stopPos } = buildRouteCells('CTU', [[sk.corr, [[sk.unit, sk.stdNum]]]], depotLane);
      const chgIdx = seq.indexOf(byName.CTU_CHARGE_C);
      const pt1Idx = seq.indexOf(byName.PT1_PICKUP);
      const stIdx = stopPos.get(`0|${sk.unit}|${sk.stdNum}`);
      const pt32Idx = seq.indexOf(byName.PT32_EMPTY);
      const xingAmmIdx = seq.indexOf(byName.XING_AMM);
      let downS = 0, downOnLine = false;
      if (ctuFailProb > 0 && rng() < ctuFailProb) {
        v.breakdowns += 1;
        downS = rngUniform(0.65, 1.35) * ctuEffMttr;
        downOnLine = rng() < 0.45;
      }
      const dm = new Map();
      if (ctuChargeS > 0) dm.set(chgIdx, [[ctuChargeS, 4, 0, 0, 'Charge 20s @C', null, '', 0]]);
      dm.set(pt1Idx, [[ctuPickS, 3, 1, 0, `${sk.partNo} pick`, [EV_CONV_PICKED, outCidx], `CONV_AT:${convReadyT.toFixed(3)}`, 0]]);
      if (downS > 0 && !downOnLine) dm.set(0, [[downS, 2, 0, 0, `CTU staging reset ${Math.round(downS)}s`, null, 'CTU_MINOR_STOP', 0]]);
      const stDwells = [];
      if (downS > 0 && downOnLine) stDwells.push([downS, 2, 1, 0, `CTU minor stop ${Math.round(downS)}s`, null, 'CTU_MINOR_STOP', 0]);
      stDwells.push([ctuSwapS, 3, 1, 1, `Swap 1-1 @ ${sk.unit} ${sk.std}`, [EV_SKU_DELIVER, [reqT, sidx, 0, ctuGv]], '', 0]);
      dm.set(stIdx, stDwells);
      dm.set(pt32Idx, [[ctuEmptyDropS, 3, 0, 1, 'Drop empty Oricon @ 32', [EV_PT32_DROP, sidx], '', 0]]);
      const cg = new Array(seq.length);
      for (let k = 0; k < seq.length; k++) {
        if (k < pt1Idx) cg[k] = [1, 0, 0, 'Bãi→C→1'];
        else if (k <= stIdx) cg[k] = [0, 1, 0, `→${sk.unit} ${sk.std}`];
        else if (k <= pt32Idx) cg[k] = [1, 0, 1, `Ret ${sk.unit}→32`];
        else cg[k] = [1, 0, 0, '→Bãi chờ CTU'];
      }
      const targetBkS = Math.max(60.0, sk.backS - 42.0);
      const steps = buildScaledSteps(seq, stIdx, stIdx, sk.goS, targetBkS, dm, cg, new Set([xingAmmIdx]), 0);
      startMover(v, steps, now, [EV_CTU_DEPOT_ENTER, vid], true, true);
    }
  };

  // AGV Staging & Dispatch (Max 3 distinct processes, 300s cutoff, 100s/box line dwell + Sequential FIFO Depot)
  const agvUrgencyJS = sidx => {
    const sk = liveSkus[sidx];
    return ((sk.onHand + sk.inTransitDeliv * sk.qtyBox) / sk.usage) * taktS - sk.goS;
  };
  const assignAgvPending = now => {
    for (const cn of ['UPPER', 'LOWER']) {
      if (agvPending[cn].length > 1) {
        agvPending[cn].sort((a, b) => (agvUrgencyJS(a[1]) - agvUrgencyJS(b[1])) || (a[0] - b[0]));
      }
    }
    for (let si = 0; si < agvStaging.length; si++) {
      const st = agvStaging[si];
      const q = agvPending[st.corr];
      let i = 0;
      while (i < q.length && st.items.length < agvMaxBatch) {
        const [reqT, sidx] = q[i];
        const sk = liveSkus[sidx];
        const pKey = `${sk.unit}|${sk.processK}`;
        if (st.usedProcs.has(pKey)) { i++; continue; }
        const candStart = Math.max(now, st.loaderFree);
        const candDone = candStart + agvLoadBoxS;
        if (candDone > st.startT + agvBatchWinS + 1e-9) break;
        q.splice(i, 1);
        sk.inTransitDeliv += 1;
        const v = agvs[st.vid];
        if (candStart > st.loaderFree + 1e-9) v.addInterval(st.loaderFree, candStart, 2, horizonS, [st.bayXy], st.items.length, 0, 'Wait batch window', 'AGV_BATCH_WAIT');
        v.addInterval(candStart, candDone, 3, horizonS, [st.bayXy], st.items.length + 1, 0, `Pick+Scan ${sk.partNo}`, '');
        invDispatches.push([Math.round(candStart * 10) * 0.1, sidx, vehOff.AGV + st.vid, 1]);
        st.items.push([reqT, sidx]);
        st.usedProcs.add(pKey);
        st.loaderFree = candDone;
        if (st.items.length === agvMaxBatch || candDone > st.departT) {
          st.departT = candDone;
          push(candDone, EV_AGV_DEPART, st.id);
        }
      }
    }
    while (true) {
      const picked = agvDepot.pickHead(now);
      if (!picked) break;
      const uLen = agvPending.UPPER.length, lLen = agvPending.LOWER.length;
      if (!uLen && !lLen) break;
      const corr = (uLen && (!lLen || agvUrgencyJS(agvPending.UPPER[0][1]) <= agvUrgencyJS(agvPending.LOWER[0][1]))) ? 'UPPER' : 'LOWER';
      const [vid, depotLane] = picked;
      const [, bayXy] = agvDepot.markStaging(vid);
      const v = agvs[vid];
      const [reqT, sidx] = agvPending[corr].shift();
      const sk = liveSkus[sidx];
      sk.inTransitDeliv += 1;
      const loadEnd = now + agvLoadBoxS;
      v.addInterval(now, loadEnd, 3, horizonS, [bayXy], 1, 0, `Pick+Scan ${sk.partNo}`, '');
      invDispatches.push([Math.round(now * 10) * 0.1, sidx, vehOff.AGV + vid, 1]);
      const stId = evSeq + 1;
      const stRec = { id: stId, vid, depotLane, bayXy, corr, startT: now, loaderFree: loadEnd, departT: Math.max(now + agvBatchWinS, loadEnd), items: [[reqT, sidx]], usedProcs: new Set([`${sk.unit}|${sk.processK}`]) };
      agvStaging.push(stRec);
      const q = agvPending[corr];
      let i = 0;
      while (i < q.length && stRec.items.length < agvMaxBatch) {
        const [rq2, s2] = q[i];
        const sk2 = liveSkus[s2];
        const pk2 = `${sk2.unit}|${sk2.processK}`;
        if (stRec.usedProcs.has(pk2)) { i++; continue; }
        const cStart = stRec.loaderFree, cDone = cStart + agvLoadBoxS;
        if (cDone > stRec.startT + agvBatchWinS + 1e-9) break;
        q.splice(i, 1);
        sk2.inTransitDeliv += 1;
        v.addInterval(cStart, cDone, 3, horizonS, [bayXy], stRec.items.length + 1, 0, `Pick+Scan ${sk2.partNo}`, '');
        invDispatches.push([Math.round(cStart * 10) * 0.1, s2, vehOff.AGV + vid, 1]);
        stRec.items.push([rq2, s2]);
        stRec.usedProcs.add(pk2);
        stRec.loaderFree = cDone;
      }
      if (stRec.items.length === agvMaxBatch || stRec.loaderFree > stRec.departT) stRec.departT = stRec.loaderFree;
      push(stRec.departT, EV_AGV_DEPART, stId);
    }
  };

  const executeAgvTrip = (now, stId) => {
    const mIdx = agvStaging.findIndex(s => s.id === stId);
    if (mIdx < 0) return;
    const st = agvStaging[mIdx];
    if (now + 1e-9 < st.departT) return;
    agvStaging.splice(mIdx, 1);
    const vid = st.vid, v = agvs[vid];
    agvDepot.markDeparting(vid);
    if (now > st.loaderFree + 1e-9) v.addInterval(st.loaderFree, now, 2, horizonS, [st.bayXy], st.items.length, 0, 'Wait batch cutoff', 'AGV_BATCH_WAIT');
    const items = st.items.slice().sort((a, b) => stationRouteOrderJS(liveSkus[a[1]].unit, liveSkus[a[1]].stdNum) - stationRouteOrderJS(liveSkus[b[1]].unit, liveSkus[b[1]].stdNum));
    const nb = items.length;
    v.trips += 1; v.boxes += nb;
    const firstSk = liveSkus[items[0][1]], lastSk = liveSkus[items[nb - 1][1]];
    const stopPairs = items.map(x => [liveSkus[x[1]].unit, liveSkus[x[1]].stdNum]);
    const { seq, stopPos } = buildRouteCells('AGV', [[firstSk.corr, stopPairs]], st.depotLane);
    const stopIndices = items.map(x => stopPos.get(`0|${liveSkus[x[1]].unit}|${liveSkus[x[1]].stdNum}`));
    const firstStIdx = stopIndices[0], lastStIdx = stopIndices[nb - 1];
    const xing33 = byName.XING_33;
    let xingRetIdx = seq.length - 1;
    for (let k = lastStIdx; k < seq.length; k++) { if (seq[k] === xing33) { xingRetIdx = k; break; } }
    const dm = new Map();
    const cargoAfter = new Map();
    let fullCnt = nb, emptyCnt = 0;
    const agvGv = vehOff.AGV + vid;
    for (let j = 0; j < nb; j++) {
      const [reqT, sidx] = items[j];
      const sPos = stopIndices[j], sk = liveSkus[sidx];
      let dl = dm.get(sPos);
      if (!dl) { dl = []; dm.set(sPos, dl); }
      dl.push([agvXyzDwellS, 3, fullCnt, emptyCnt, `Supply @ ${sk.unit} ${sk.std}`, [EV_SKU_DELIVER, [reqT, sidx, 1, agvGv]], '', 0]);
      fullCnt -= 1;
      dl.push([agvUtTravelS, fullCnt > 0 ? 0 : 1, fullCnt, emptyCnt, '→Under Table', null, '', 0.18]);
      dl.push([agvXyzDwellS, 3, fullCnt, emptyCnt + 1, 'Collect empty (Under Table)', null, '', 0.18]);
      emptyCnt += 1;
      cargoAfter.set(sPos, [fullCnt, emptyCnt]);
    }
    const lastDl = dm.get(seq.length - 1) || [];
    lastDl.push([agvChargeS, 4, 0, 0, 'Charge 20s @A (AGV)', null, '', 0]);
    dm.set(seq.length - 1, lastDl);
    const cg = new Array(seq.length);
    let curF = nb, curE = 0;
    for (let k = 0; k < seq.length; k++) {
      if (k <= firstStIdx) cg[k] = [0, curF, curE, `AGV(${nb}b)→${firstSk.unit} ${firstSk.std}`];
      else if (k <= lastStIdx) cg[k] = [curF > 0 ? 0 : 1, curF, curE, `AGV→next (${curF}f/${curE}e)`];
      else cg[k] = [1, 0, curE, '→AGV Charge A'];
      if (cargoAfter.has(k)) { [curF, curE] = cargoAfter.get(k); }
    }
    const agvTargetBkS = Math.max(60.0, lastSk.backS - 40.0);
    const steps = buildScaledSteps(seq, firstStIdx, lastStIdx, firstSk.goS, agvTargetBkS, dm, cg, new Set([xingRetIdx]));
    startMover(v, steps, now, [EV_AGV_DEPOT_ENTER, vid], true, true);
  };

  // AMM Dispatch (Upper HAN-CON <= ammMaxBatch Cellcon, 127s/cellcon)
  const tryDispatchAmm = now => {
    while (ammPending.length) {
      const vid = findFreeVeh(amms, now);
      if (vid < 0) break;
      ammPending.sort((a, b) => a[0] - b[0]);
      const earliestDl = ammPending[0][0];
      if (!(ammPending.length >= ammMaxBatch || now >= earliestDl - 1e-6)) break;
      const leadCorr = liveSkus[ammPending[0][2]].corr;
      const sameC = ammPending.filter(x => liveSkus[x[2]].corr === leadCorr);
      const otherC = ammPending.filter(x => liveSkus[x[2]].corr !== leadCorr);
      const chosen = sameC.length >= ammMaxBatch ? sameC.slice(0, ammMaxBatch) : sameC.concat(otherC.slice(0, ammMaxBatch - sameC.length));
      const chosenSet = new Set(chosen);
      ammPending = ammPending.filter(x => !chosenSet.has(x));
      const items = chosen.slice().sort((a, b) => {
        const ca = liveSkus[a[2]].corr === leadCorr ? 0 : 1;
        const cb = liveSkus[b[2]].corr === leadCorr ? 0 : 1;
        if (ca !== cb) return ca - cb;
        return stationRouteOrderJS(liveSkus[a[2]].unit, liveSkus[a[2]].stdNum) - stationRouteOrderJS(liveSkus[b[2]].unit, liveSkus[b[2]].stdNum);
      });
      const nb = items.length, v = amms[vid];
      v.trips += 1; v.boxes += nb;
      hanconRackLevel = Math.max(0, hanconRackLevel - 1);
      hanconRackMin = Math.min(hanconRackMin, hanconRackLevel);
      const corrGroups = [];
      for (const it of items) {
        const cIt = liveSkus[it[2]].corr;
        if (!corrGroups.length || corrGroups[corrGroups.length - 1][0] !== cIt) corrGroups.push([cIt, [it]]);
        else corrGroups[corrGroups.length - 1][1].push(it);
      }
      const corrStops = corrGroups.map(([cn, gis]) => [cn, gis.map(it => [liveSkus[it[2]].unit, liveSkus[it[2]].stdNum])]);
      const { seq, stopPos } = buildRouteCells('AMM', corrStops);
      const stopIndices = [];
      for (let g = 0; g < corrGroups.length; g++) {
        for (const it of corrGroups[g][1]) stopIndices.push(stopPos.get(`${g}|${liveSkus[it[2]].unit}|${liveSkus[it[2]].stdNum}`));
      }
      const firstSk = liveSkus[items[0][2]], lastSk = liveSkus[items[nb - 1][2]];
      const firstStIdx = stopIndices[0], lastStIdx = stopIndices[nb - 1];
      const ammChgIdx = seq.indexOf(byName.AMM_CHARGE_A);
      const cellPickIdx = byName.CELLCON_PICK !== undefined ? seq.indexOf(byName.CELLCON_PICK) : 0;
      const whTotalLoad = nb * ammWhLoadS;
      const whHancSwap = cellPickIdx > 0 ? Math.min(15.0, whTotalLoad * 0.35) : 0.0;
      const whCellPick = Math.max(0.0, whTotalLoad - whHancSwap);
      const dm = new Map();
      if (whHancSwap > 0) dm.set(0, [[whHancSwap, 3, 0, 1, 'Pull empty HAN-CON @ HAN_C棚', null, '', 0]]);
      if (whCellPick > 0) dm.set(cellPickIdx, [[whCellPick, 3, nb, 0, `Pick ${nb} Cellcon @ 4 CELL-CON`, null, '', 0]]);
      let fullCnt = nb, emptyCnt = 0;
      const matsReturned = [];
      const cargoAfter = new Map();
      const ammGv = vehOff.AMM + vid;
      for (let j = 0; j < nb; j++) {
        const [, reqT, sidx] = items[j];
        const sk = liveSkus[sidx], sPos = stopIndices[j];
        invDispatches.push([Math.round(now * 10) * 0.1, sidx, ammGv, 1]);
        let dl = dm.get(sPos);
        if (!dl) { dl = []; dm.set(sPos, dl); }
        dl.push([ammOpenLidS, 3, fullCnt, emptyCnt, 'Open HAN-CON lid (12s)', null, '', 0]);
        dl.push([ammCollectS, 3, fullCnt, emptyCnt + 1, `Collect empty Cellcon (${sk.cellconMat})`, null, '', 0]);
        emptyCnt += 1;
        dl.push([ammSupplyS, 3, fullCnt, emptyCnt, `Supply ${sk.partNo} (On Table)`, [EV_SKU_DELIVER, [reqT, sidx, 2, ammGv]], '', 0]);
        fullCnt -= 1;
        matsReturned.push(sk.cellconMat || 'P');
        cargoAfter.set(sPos, [fullCnt, emptyCnt]);
      }
      const chgDl = dm.get(ammChgIdx) || [];
      chgDl.push([ammChargeS, 4, 0, emptyCnt, 'Charge 20s @A (AMM)', null, '', 0]);
      dm.set(ammChgIdx, chgDl);
      const dropDl = dm.get(seq.length - 1) || [];
      dropDl.push([nb * ammWhDropS, 3, 0, emptyCnt, 'Drop/sort empty HAN-CON', null, '', 0]);
      dm.set(seq.length - 1, dropDl);
      const cg = new Array(seq.length);
      let curF = nb, curE = 0;
      for (let k = 0; k < seq.length; k++) {
        if (k < cellPickIdx) cg[k] = [1, 0, 1, '空HAN-C→4 giá CELL-CON'];
        else if (k <= firstStIdx) cg[k] = [0, curF, curE, `AMM(${nb}c)→${firstSk.unit} ${firstSk.std}`];
        else if (k <= lastStIdx) cg[k] = [curF > 0 ? 0 : 1, curF, curE, `AMM→next (${curF}f/${curE}e)`];
        else cg[k] = [1, 0, curE, '→AMM Charge A & HAN_C棚'];
        if (cargoAfter.has(k)) { [curF, curE] = cargoAfter.get(k); }
      }
      const steps = buildScaledSteps(seq, firstStIdx, lastStIdx, firstSk.goS, lastSk.backS, dm, cg, null);
      startMover(v, steps, now, [EV_AMM_FREE, [vid, matsReturned]]);
    }
  };

  const fireSkuOrder = (sk, now) => {
    sk.onOrder += 1;
    invOrders.push([Math.round(now * 10) * 0.1, sk.idx]);
    if (sk.modeIdx === 0) {
      acrQueues[skuAcrSlot[sk.idx][0]].push([now, 0, sk.idx, null]);
    } else if (sk.modeIdx === 1) {
      agvPending[sk.corr].push([now, sk.idx]);
    } else {
      const tte = (sk.onHand / sk.usage) * taktS;
      const estSvc = ammMaxBatch * (ammWhLoadS + ammOpenLidS + ammCollectS + ammSupplyS) + sk.goS + ammSafetyS + 2.0 * taktS;
      const dl = Math.max(now, now + tte - estSvc);
      ammPending.push([dl, now, sk.idx]);
      push(dl, EV_AMM_DEADLINE, null);
      cellconSinceHancon += 1;
      if (cellconSinceHancon >= 6) {
        cellconSinceHancon -= 6;
        acrQueues[0].push([now, 1, hanconSupplied, null]);
      }
    }
  };

  // Cold-start interleaved Wave-1 orders if init_stock_mode !== 'steady'
  if (initStockMode !== 'steady') {
    const buckets = UNITS_ORDER_JS.map(u => skusByUnit[u]);
    const maxLen = Math.max(...buckets.map(b => b.length));
    const interleaved = [];
    for (let i = 0; i < maxLen; i++) {
      for (const b of buckets) { if (i < b.length) interleaved.push(b[i]); }
    }
    while (true) {
      let fired = false;
      for (let i = 0; i < interleaved.length; i++) {
        const sk = interleaved[i];
        if (sk.onHand + sk.onOrder * sk.qtyBox <= sk.rop + 1e-9) { fireSkuOrder(sk, 0.0); fired = true; }
      }
      if (!fired) break;
    }
    tryDispatchAcr(0.0); tryDispatchCtu(0.0); assignAgvPending(0.0); tryDispatchAmm(0.0);
  }
  push(taktS, EV_TICK, 1);

  // Main discrete-event loop
  while (pq.length) {
    const ev = pq.pop();
    const now = ev[0], kind = ev[2], pl = ev[3];
    if (now > horizonS + 1e-6) break;

    if (kind === EV_MOVER_ARRIVE) {
      const [m, pCid, cCid, sIdx] = pl;
      m.currCell = cCid; m.stepIdx = sIdx; m.dwellIdx = 0;
      releaseCell(pCid, m, now);
      if (ctuDepot.bayToRc.has(pCid)) ctuDepot.onBayReleased(pCid, m.tracker.vid, now, EV_CTU_DEPOT_ARRIVED);
      else if (agvDepot.bayToRc.has(pCid)) agvDepot.onBayReleased(pCid, m.tracker.vid, now, EV_AGV_DEPOT_ARRIVED);
      const onArr = m.steps[sIdx].onArrive;
      if (onArr) push(now, onArr[0], onArr[1]);
      runDwellOrAdvance(m, now);
    } else if (kind === EV_MOVER_DWELL) {
      runDwellOrAdvance(pl, now);
    } else if (kind === EV_START_DELAYED) {
      startMover(pl[0], pl[1], now, pl[2]);
    } else if (kind === EV_ACR_AISLE_EXIT) {
      const [blkEx, laneEx] = pl;
      if (acrAisleLock[blkEx][laneEx] > 0) acrAisleLock[blkEx][laneEx] -= 1;
      tryDispatchAcr(now);
    } else if (kind === EV_INBOUND_PICKED) {
      if (pl !== null && pl < convItems.length) convItems[pl][3] = Math.round(now * 10);
    } else if (kind === EV_TICK) {
      const tickNo = pl;
      const shortUnits = new Set();
      for (let i = 0; i < nSkus; i++) {
        const sk = liveSkus[i];
        const prev = sk.onHand;
        sk.onHand -= sk.usage;
        if (prev > 1e-9) {
          const bBef = Math.ceil(prev / sk.qtyBox - 1e-9);
          const bAft = Math.ceil(Math.max(0, sk.onHand) / sk.qtyBox - 1e-9);
          if (bAft < bBef) opSwaps.push([sk.modeIdx, Math.round(now * 10), stCodeOfSku[i]]);
        }
        if (sk.onHand < -1e-9) {
          shortUnits.add(sk.unit);
          sk.stockoutEvents += 1;
          if (now <= shiftS + 1e-6) day1Stops += 1; else day2to5Stops += 1;
          if (firstStopS === null) {
            firstStopS = now;
            firstStopInfo = `${sk.mode}: ${sk.partNo} @ ${sk.unit} ${sk.std}`;
          }
          if (invStockouts.length < 5000) invStockouts.push([Math.round(now * 10) * 0.1, i]);
          if (stockoutLog.length < 50) stockoutLog.push({ t: Math.round(now * 10) * 0.1, mode: sk.mode, part_no: sk.partNo, unit: sk.unit, std: sk.std });
          sk.onHand = 0.0;
        }
        while (sk.onHand + sk.onOrder * sk.qtyBox <= sk.rop + 1e-9) fireSkuOrder(sk, now);
      }
      if (tickNo <= machinesPerShift) { for (const su of shortUnits) day1Missed[su] += 1; }
      tryDispatchAcr(now); tryDispatchCtu(now); assignAgvPending(now); tryDispatchAmm(now);
      if (tickNo < totalTicks) push((tickNo + 1) * taktS, EV_TICK, tickNo + 1);
    } else if (kind === EV_INBOUND_ARR) {
      const [blkIn, idxIn] = pl;
      const inKind = blkIn === 1 ? 2 : 3;
      const inCidx = convItems.length;
      convItems.push([inKind, Math.round(Math.max(0, now - 97) * 10), Math.round(now * 10), Math.round((horizonS + 60) * 10), idxIn]);
      acrQueues[blkIn].push([now, 2, idxIn, inCidx]);
      tryDispatchAcr(now);
    } else if (kind === EV_INBOUND_DONE) {
      tryDispatchAcr(now);
    } else if (kind === EV_ACR_CONV_DROP) {
      const [visBlk, reqT, jobType, sidx] = pl;
      const outKind = jobType === 1 ? 5 : (visBlk === 1 ? 0 : 1);
      const outCidx = convItems.length;
      const readyT = now + convTotalS;
      convItems.push([outKind, Math.round(now * 10), Math.round(readyT * 10), Math.round((horizonS + 60) * 10), sidx]);
      if (jobType === 1) {
        push(readyT, EV_CONV_READY, [reqT, jobType, sidx, outCidx, readyT]);
      } else {
        const preLead = Math.min(convTotalS, CTU_CONVEYOR_PRECALL_S_JS);
        push(readyT - preLead, EV_CONV_READY, [reqT, jobType, sidx, outCidx, readyT]);
      }
    } else if (kind === EV_ACR_RETURNED) {
      tryDispatchAcr(now);
    } else if (kind === EV_CONV_READY) {
      if (pl[1] === 1) {
        // HAN-CON flows directly down AMS East conveyor into CELL-入庫 & HAN_C棚 (no CTU)
        const outCidx = pl[3];
        if (outCidx !== null && outCidx < convItems.length) convItems[outCidx][3] = Math.round(now * 10);
        if (convOutCount > 0) convOutCount -= 1;
        wakeConvOutWaiter(now);
        push(now, EV_HANCON_DELIV, null);
      } else {
        ctuReady.push([now, pl[0], pl[1], pl[2], pl[3], pl[4]]);
        tryDispatchCtu(now);
      }
    } else if (kind === EV_CONV_PICKED) {
      if (pl !== null && pl < convItems.length) convItems[pl][3] = Math.round(now * 10);
      if (convOutCount > 0) convOutCount -= 1;
      wakeConvOutWaiter(now);
    } else if (kind === EV_PT32_DROP) {
      convItems.push([4, Math.round(Math.max(0, now - ctuEmptyDropS) * 10), Math.round(now * 10), Math.round((now + 45) * 10), pl]);
    } else if (kind === EV_CTU_DEPOT_ENTER) {
      ctuDepot.beginReturnEntry(pl, now, EV_CTU_DEPOT_ARRIVED);
    } else if (kind === EV_CTU_DEPOT_ARRIVED) {
      ctuDepot.onStepArrived(pl[0], pl[1], pl[2], now, EV_CTU_DEPOT_ARRIVED, tryDispatchCtu);
    } else if (kind === EV_CTU_FREE) {
      tryDispatchCtu(now);
    } else if (kind === EV_HANCON_DELIV) {
      hanconSupplied += 1;
      hanconRackLevel = Math.min(hanconRackCap, hanconRackLevel + 1);
    } else if (kind === EV_AGV_DEPART) {
      executeAgvTrip(now, pl);
    } else if (kind === EV_AGV_DEPOT_ENTER) {
      agvDepot.beginReturnEntry(pl, now, EV_AGV_DEPOT_ARRIVED);
    } else if (kind === EV_AGV_DEPOT_ARRIVED) {
      agvDepot.onStepArrived(pl[0], pl[1], pl[2], now, EV_AGV_DEPOT_ARRIVED, assignAgvPending);
    } else if (kind === EV_AGV_FREE) {
      assignAgvPending(now);
    } else if (kind === EV_AMM_DEADLINE) {
      tryDispatchAmm(now);
    } else if (kind === EV_AMM_FREE) {
      const matsRet = Array.isArray(pl) ? (pl[1] || []) : [];
      let packedCnt = 0;
      for (let mi = 0; mi < matsRet.length; mi++) {
        const m = matsRet[mi] === 'S' ? 'S' : 'P';
        cellconEmptyBuf[m] += 1;
        if (cellconEmptyBuf[m] >= 6) {
          cellconEmptyBuf[m] -= 6;
          hanconSortedFull[m] += 1;
          packedCnt += 1;
        }
      }
      if (packedCnt === 0) {
        hanconBaffaRecycled += 1;
        hanconRackLevel = Math.min(hanconRackCap, hanconRackLevel + 1);
      } else if (packedCnt > 1) {
        hanconRackLevel = Math.max(0, hanconRackLevel - (packedCnt - 1));
        hanconRackMin = Math.min(hanconRackMin, hanconRackLevel);
      }
      tryDispatchAmm(now);
    } else if (kind === EV_SKU_DELIVER) {
      const [, sidx, modeIdx, gVidx] = pl;
      const sk = liveSkus[sidx];
      if (firstDelivT[sidx] === null) firstDelivT[sidx] = now;
      sk.onHand += sk.qtyBox;
      sk.onOrder -= 1;
      if ((modeIdx === 0 || modeIdx === 1) && sk.inTransitDeliv > 0) sk.inTransitDeliv -= 1;
      invDeliveries.push([Math.round(now * 10) * 0.1, sidx, gVidx, Math.round(sk.onHand * 100) * 0.01]);
      const scI = stCodeOfSku[sidx];
      if (modeIdx === 0) {
        vSwaps.push([0, Math.round(Math.max(0, now - ctuSwapS) * 10), Math.round(now * 10), scI, gVidx]);
      } else if (modeIdx === 1) {
        vSwaps.push([1, Math.round(Math.max(0, now - agvXyzDwellS) * 10), Math.round(now * 10), scI, gVidx]);
        vSwaps.push([2, Math.round((now + agvUtTravelS) * 10), Math.round((now + agvUtTravelS + agvXyzDwellS) * 10), scI, gVidx]);
      } else {
        const tMid = Math.max(0, now - ammSupplyS), tBeg = Math.max(0, tMid - ammCollectS);
        vSwaps.push([3, Math.round(tBeg * 10), Math.round(tMid * 10), scI, gVidx]);
        vSwaps.push([4, Math.round(tMid * 10), Math.round(now * 10), scI, gVidx]);
      }
    }
  }

  // Flush trailing blocked states up to horizonS
  for (const [wm, waitSince] of convOutWaiters) {
    if (waitSince < horizonS && wm.currCell >= 0) {
      const wc = cells[wm.currCell];
      const wd = wm.steps[wm.stepIdx].dwells[wm.dwellIdx];
      wm.tracker.addInterval(waitSince, horizonS, 2, horizonS, [[wc.x, wc.z]], wd[2], wd[3], 'Outbound conveyor full', 'CONV_OUT_FULL');
    }
  }
  for (const m of activeMovers) {
    if (m.blockedSince !== null && m.blockedSince < horizonS) {
      m.tracker.addInterval(m.blockedSince, horizonS, 2, horizonS, [m.blockedPos], m.blockedFull, m.blockedEmpty, `${m.blockedCause} wait`, m.blockedCause);
    }
  }
  for (const st of agvStaging) {
    if (st.loaderFree < horizonS) agvs[st.vid].addInterval(st.loaderFree, horizonS, 2, horizonS, [st.bayXy], st.items.length, 0, 'Wait batch cutoff', 'AGV_BATCH_WAIT');
  }

  // Finalize vehicles, utilization, doorway & blocking summary
  const fleetGroups = { ACR: acrs, CTU: ctus, AGV: agvs, AMM: amms };
  const utilPct = {};
  const statesPct = {};
  const vehTraces = [];
  for (const fn of FLEETS) {
    const flist = fleetGroups[fn];
    const totals = [0, 0, 0, 0, 0, 0];
    for (const v of flist) {
      const act = v.finalizeIdle(horizonS);
      for (let s = 0; s < 6; s++) totals[s] += v.busyS[s];
      const vPct = {};
      for (let s = 0; s < 6; s++) vPct[STATES[s]] = Number(((v.busyS[s] / horizonS) * 100).toFixed(1));
      vehTraces.push({ id: v.vid, fleet: v.fleet, home: v.home, pct: vPct, util: Number(((act / horizonS) * 100).toFixed(1)), segs: v.exportedSegs() });
    }
    const denom = flist.length * horizonS;
    const fObj = {};
    for (let s = 0; s < 6; s++) fObj[STATES[s]] = Number(((totals[s] / denom) * 100).toFixed(2));
    statesPct[fn] = fObj;
    utilPct[fn] = Number((100.0 - fObj.Idle).toFixed(1));
  }

  const cOut = cells[byName.SHUTTER_OUT_DOOR];
  const cRet = cells[byName.SHUTTER_RET_DOOR];
  const doorH = Number((((cOut.passages + cRet.passages) / (horizonS / 3600.0))).toFixed(1));
  const dTimes = cOut.passageTimes.concat(cRet.passageTimes).sort((a, b) => a - b);
  let doorPeak = 0, dLeft = 0;
  for (let r = 0; r < dTimes.length; r++) {
    while (dTimes[r] - dTimes[dLeft] > 3600.0) dLeft++;
    if (r - dLeft + 1 > doorPeak) doorPeak = r - dLeft + 1;
  }

  const blkSummary = summarizeBlockingJS(fleetGroups, simNet.all_causes, horizonS, nShifts);
  const lineReadyS = {};
  let allReadyS = 0;
  for (const u of UNITS_ORDER_JS) {
    if (initStockMode === 'zero') {
      let mx = 0;
      for (const sk of skusByUnit[u]) {
        const dt = firstDelivT[sk.idx] !== null ? firstDelivT[sk.idx] : shiftS;
        if (dt > mx) mx = dt;
      }
      lineReadyS[u] = Number(mx.toFixed(1));
      if (mx > allReadyS) allReadyS = mx;
    } else {
      lineReadyS[u] = 0.0;
    }
  }
  let stopsTotal = 0, shortSkusCnt = 0;
  for (let i = 0; i < nSkus; i++) {
    stopsTotal += liveSkus[i].stockoutEvents;
    if (liveSkus[i].stockoutEvents > 0) shortSkusCnt += 1;
  }
  const elapsedS = Number(((performance.now() - tStartMs) / 1000).toFixed(2));
  const totalVeh = nAcr + nCtu + nAgv + nAmm;
  const trace = {
    _unpacked: true,
    label: `Tùy chỉnh (${totalVeh} xe: ${nAcr} ACR · ${nCtu} CTU · ${nAgv} AGV · ${nAmm} AMM)`,
    horizon_s: horizonS,
    n_shifts: nShifts,
    shift_s: shiftS,
    machines_per_shift: machinesPerShift,
    takt_s: taktS,
    init_stock_mode: initStockMode,
    rack_policy: rackPolicy,
    pull_trigger_mode: pullTriggerMode,
    formula_params: {
      ctu_avail: ctuAvail,
      conv_s: convTotalS,
      amm_max_batch: ammMaxBatch,
      agv_batch_win_s: agvBatchWinS,
    },
    startup: { line_ready_s: lineReadyS, all_lines_ready_s: Number(allReadyS.toFixed(1)), day1_missed_machines: day1Missed, day1_stops: day1Stops, day2to5_stops: day2to5Stops, short_skus_cnt: shortSkusCnt },
    pre_dispatches_per_day: 0,
    fleet_counts: { ACR: nAcr, CTU: nCtu, AGV: nAgv, AMM: nAmm },
    first_stop_s: firstStopS !== null ? Number(firstStopS.toFixed(1)) : null,
    first_stop_info: firstStopInfo,
    stockouts: stockoutLog,
    door_passages_h: doorH,
    door_peak_h: doorPeak,
    blocked_summary: blkSummary,
    vehicles: vehTraces,
    inv: { sku_cfg: invSkuCfg, orders: invOrders, dispatches: invDispatches, deliveries: invDeliveries, stockouts: invStockouts },
    conv_items: convItems,
    v_swaps: vSwaps,
    op_swaps: opSwaps,
  };
  const summary = {
    fleet: { ACR: nAcr, CTU: nCtu, AGV: nAgv, AMM: nAmm },
    total_vehicles: totalVeh,
    agv_capex_usd: nAgv * 8857,
    util_pct: utilPct,
    states_pct: statesPct,
    stops: { mean_total: stopsTotal, seeds_with_stop: stopsTotal > 0 ? 1 : 0, n_seeds: 1 },
    doorway: { passages_per_h: doorH, peak_passages_per_h: doorPeak },
    aux: {
      hancon_supplied_per_shift: Number((hanconSupplied / nShifts).toFixed(2)),
      hancon_rack_min_boxes: hanconRackMin,
      hancon_baffa_recycled_per_shift: Number((hanconBaffaRecycled / nShifts).toFixed(2)),
      hancon_sorted_p_per_shift: Number((hanconSortedFull.P / nShifts).toFixed(2)),
      hancon_sorted_s_per_shift: Number((hanconSortedFull.S / nShifts).toFixed(2)),
    },
  };
  return { elapsed_s: elapsedS, summary, trace };
}

