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
const AMM_DEPOT_ROWS_JS = 1;
const AMM_DEPOT_COLS_JS = 4;
const AMM_DEPOT_X_JS = -47.55;
const AMM_DEPOT_BAY_ZS_JS = [13.6, 11.8, 10.0, 8.2];

function ctuInitSlotJS(idx) {
  return [Math.floor(idx / CTU_DEPOT_COLS_JS) % CTU_DEPOT_ROWS_JS, idx % CTU_DEPOT_COLS_JS];
}
function agvInitSlotJS(idx) {
  return [idx % AGV_DEPOT_ROWS_JS, Math.floor(idx / AGV_DEPOT_ROWS_JS) % AGV_DEPOT_COLS_JS];
}
function ammInitSlotJS(idx) {
  return [Math.floor(idx / AMM_DEPOT_COLS_JS) % AMM_DEPOT_ROWS_JS, idx % AMM_DEPOT_COLS_JS];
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
    const [, p] = ammInitSlotJS(i);
    amm.push([AMM_DEPOT_X_JS, AMM_DEPOT_BAY_ZS_JS[p]]);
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
    this.cycleTimesS = [];
    this._tripStartT = null;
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

const BDES_EV = {
  MOVER_ARRIVE: 1, MOVER_DWELL: 2, START_DELAYED: 3, ACR_AISLE_EXIT: 4,
  TICK: 5, INBOUND_ARR: 6, INBOUND_DONE: 7, ACR_CONV_DROP: 8,
  CONV_READY: 9, CONV_PICKED: 10, PT32_DROP: 11, CTU_FREE: 12,
  HANCON_DELIV: 13, AGV_DEPART: 14, AGV_FREE: 15, AMM_DEADLINE: 16,
  AMM_FREE: 17, SKU_DELIVER: 18, ACR_RETURNED: 19, INBOUND_PICKED: 20,
  CTU_DEPOT_ENTER: 21, CTU_DEPOT_ARRIVED: 22, AGV_DEPOT_ENTER: 23, AGV_DEPOT_ARRIVED: 24,
  LINE_END_CYCLE: 25, AMM_DEPOT_ENTER: 26, AMM_DEPOT_ARRIVED: 27, AMM_SORTER_SORTED: 28,
  DAY_MORNING_PRESTAGE: 29,
};
const FUSER_ONLY_RETURN_SAVING_M_JS = 45.6;

function _createBrowserDesNetwork(simNet, baseSPerM) {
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
  const ammEnCids = Array.from({ length: AMM_DEPOT_ROWS_JS }, (_, r) => byName[`AMM_EN_${r}`]);
  const ammExCids = Array.from({ length: AMM_DEPOT_ROWS_JS }, (_, r) => byName[`AMM_EX_${r}`]);
  const ammBayCids = Array.from({ length: AMM_DEPOT_ROWS_JS }, (_, r) =>
    Array.from({ length: AMM_DEPOT_COLS_JS }, (_, p) => byName[`AMM_B_${r}_${p}`]));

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
    } else if (fleet === 'AMM' && depotLane >= 0) {
      seq = [ammBayCids[depotLane][0]];
      for (let r = depotLane; r >= 0; r--) seq.push(ammExCids[r]);
      seq = seq.concat(chains.amm_depot_to_hanc, chains.amm_main_out, chains.shutter_ws_out);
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
      : (fleet === 'AGV' ? chains.agv_ret_suffix : (depotLane >= 0 ? chains.amm_ret_to_depot : chains.amm_ret_suffix));
    for (const c of suf) seq.push(c);
    return { seq, stopPos };
  };

  const buildAcrRouteCells = (blk, rackIdx, face, bayZIdx, isInbound, homeSlot, chargeTrip = false) => {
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

  const buildScaledSteps = (seq, firstStIdx, lastStIdx, targetGoS, targetBackS, dwellsMap, cargoList, retPrioSet, goStartIdx = 0, stepSPerM = baseSPerM) => {
    const nSeq = seq.length;
    const baseTs = new Float64Array(nSeq);
    let lineGo = 0, extGo = 0, lineBk = 0, extBk = 0;
    for (let k = 1; k < nSeq; k++) {
      const bt = cellDist(seq[k - 1], seq[k]) * stepSPerM;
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

  return {
    cells, cellIsLine, byName, chains, stationCid, watchers,
    ctuEnCids, ctuExCids, ctuBayCids, agvEnCids, agvExCids, agvBayCids, ammEnCids, ammExCids, ammBayCids,
    allCauses: simNet.all_causes,
    cellDist, canEnter, buildRouteCells, buildAcrRouteCells, buildScaledSteps,
  };
}

function _createBrowserDesDepotManager(net, fleet, vehicles, enCids, bayCids, exCids, entryGateCid, initSlotFn, minActiveLanes, stepSPerM, startMoverFn) {
  const { cells, cellDist } = net;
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
      startMoverFn(vehicles[vid], buildSteps(cids, `${fleet}→Bãi chờ`), now, [doneEvKind, [vid, r, tailP]], true, true);
    },
    onStepArrived(vid, r, p, now, doneEvKind, onHeadReady) {
      laneSlots[r][p] = vid;
      vehLane[vid] = r;
      vehPos[vid] = p;
      if (p > 0 && laneSlots[r][p - 1] < 0 && cells[bayCids[r][p - 1]].occupant === null) {
        vehMode[vid] = 'SHIFTING';
        startMoverFn(vehicles[vid], buildSteps([bayCids[r][p], bayCids[r][p - 1]], `${fleet} dồn hàng bãi`), now, [doneEvKind, [vid, r, p - 1]], true, true);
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
          startMoverFn(vehicles[behind], buildSteps([bayCids[r][p + 1], cid], `${fleet} dồn hàng bãi`), now, [doneEvKind, [behind, r, p]], true, true);
        }
      }
    },
  };
}

class BrowserDesSim {
  constructor(cfg) {
    this.tStartMs = performance.now();
    this.lineScope = cfg.line_scope === 'fuser' ? 'fuser' : '4line';
    this.fuserOnly = this.lineScope === 'fuser';
    this.activeUnits = this.fuserOnly ? ['FUSER'] : UNITS_ORDER_JS.slice();
    this.activeUnitSet = new Set(this.activeUnits);
    this.lineWaitOnStockout = cfg.line_wait_on_stockout !== false;
    const simNet = (this.fuserOnly && DES_TRACES.sim_net_fuser) ? DES_TRACES.sim_net_fuser : DES_TRACES.sim_net;
    const rawSkus = DES_TRACES.skus;
    const skuSim = DES_TRACES.sku_sim;
    const polP = (DES_TRACES && DES_TRACES.policy_params) || {};

    this.nAcr = Math.max(1, Math.min(30, Math.round(cfg.n_acr)));
    this.nCtu = Math.max(1, Math.min(36, Math.round(cfg.n_ctu)));
    this.nAgv = Math.max(1, Math.min(30, Math.round(cfg.n_agv)));
    this.nAmm = Math.max(1, Math.min(AMM_DEPOT_ROWS_JS * AMM_DEPOT_COLS_JS, Math.round(cfg.n_amm)));
    this.nShifts = cfg.n_shifts >= 5 ? 5 : 1;
    this.taktS = Number(polP.takt_s ?? 115.0);
    this.delayMarginTakts = Number(polP.delay_margin_takts ?? 2.0);
    this.machinesPerShift = Number(polP.machines_per_day ?? 238);
    this.shiftS = this.machinesPerShift * this.taktS;
    this.horizonS = this.nShifts * this.shiftS;
    this.totalTicks = this.nShifts * this.machinesPerShift;

    this.inboundPerShift = Math.max(0, Number(cfg.inbound || 0));
    this.inboundPattern = this.inboundPerShift >= 450 ? 'two_wave_peak' : 'uniform';
    this.ctuAvail = Math.max(0.25, Math.min(1.0, Number(cfg.ctu_avail ?? 0.95)));
    this.ammMaxBatch = Math.max(1, Math.min(6, Math.round(cfg.amm_max_batch ?? (polP.amm_max_batch ?? 6))));
    this.ammProactiveBatch = cfg.amm_proactive_batch !== undefined
      ? Boolean(cfg.amm_proactive_batch)
      : (polP.amm_proactive_batch !== undefined ? Boolean(polP.amm_proactive_batch) : true);
    this.convTotalS = Math.max(50, Math.min(400, Number(cfg.conv_s ?? (polP.conv_total_s ?? 194))));
    this.convOutCap = 20;
    this.initStockMode = cfg.init_stock_mode || 'steady';
    this.rackPolicy = cfg.rack_policy || 'flexible';
    this.pullTriggerMode = cfg.pull_trigger_mode || 'box_place';
    this.hotSkuExtraMap = new Map(Array.isArray(cfg.hot_sku_extra_boxes) ? cfg.hot_sku_extra_boxes : []);
    this.morningPrestageByPart = new Map(Array.isArray(cfg.morning_prestage_extra_boxes) ? cfg.morning_prestage_extra_boxes : []);
    this.faultDelayMap = new Map(Array.isArray(cfg.fault_sku_delay_takts) ? cfg.fault_sku_delay_takts : []);
    this.agvBypassLineLock = Boolean(cfg.agv_bypass_line_lock);
    this.morningPrestageMap = new Map();

    this.speedMPerMin = Number(polP.speed_m_per_min ?? 30.0);
    this.ctuSpeedMPerMin = Number(polP.ctu_speed_m_per_min ?? 30.0);
    this.baseSPerM = 60.0 / this.speedMPerMin;
    this.ctuSPerM = 60.0 / this.ctuSpeedMPerMin;
    this.agvInstantBatch = cfg.agv_instant_batch !== undefined
      ? Boolean(cfg.agv_instant_batch)
      : (polP.agv_instant_batch !== undefined ? Boolean(polP.agv_instant_batch) : true);
    this.agvDiffProcOnly = cfg.agv_different_process_only !== undefined
      ? Boolean(cfg.agv_different_process_only)
      : (polP.agv_different_process_only !== undefined ? Boolean(polP.agv_different_process_only) : false);
    this.agvLookaheadTakts = cfg.agv_lookahead_takts !== undefined
      ? Number(cfg.agv_lookahead_takts)
      : Number(polP.agv_lookahead_takts ?? 2.0);
    this.acrSPerM = 1.0 / ACR_SPEED_M_S_JS;
    this.acrCycleS = Number(polP.acr_cycle_s ?? 340.0);
    this.ctuPickS = Number(polP.ctu_pick_s ?? 13.0);
    this.ctuSwapS = Number(polP.ctu_swap_s ?? 13.0);
    this.ctuEmptyDropS = Number(polP.ctu_empty_drop_s ?? 13.0);
    this.ctuChargeS = Number(polP.charge_allow_s ?? 20.0);
    this.ctuMttrS = 180.0;
    this.agvMaxBatch = Number(polP.agv_max_batch ?? 3);
    this.agvBatchWinS = Number(polP.agv_batch_window_s ?? 300.0);
    this.agvLoadBoxS = Number(polP.agv_load_per_box_s ?? 100.0);
    this.agvSinglePrepS = Number(polP.agv_single_prep_s ?? this.agvLoadBoxS);
    this.agvXyzDwellS = Number(polP.agv_xyz_dwell_s ?? 43.0);
    this.agvUtTravelS = Number(polP.agv_under_table_travel_s ?? 14.0);
    this.agvChargeS = Number(polP.charge_allow_s ?? 20.0);
    this.ammOpenLidS = Number(polP.amm_open_lid_s ?? 12.0);
    this.ammCollectS = Number(polP.amm_collect_empty_s ?? 35.0);
    this.ammSupplyS = Number(polP.amm_supply_full_s ?? 35.0);
    this.ammWhLoadS = Number(polP.amm_wh_load_per_box_s ?? 35.0);
    this.ammWhDropS = Number(polP.amm_wh_drop_per_box_s ?? 10.0);
    this.ammChargeS = Number(polP.charge_allow_s ?? 20.0);
    this.ammSafetyS = 0.0;

    this.rng = mulberry32(11);
    this.net = _createBrowserDesNetwork(simNet, this.baseSPerM);

    this.pq = new DesMinHeap();
    this.evSeq = 0;
    this.activeMovers = new Set();
    this.acrQueues = [[], []];
    this.acrAisleLock = [new Int32Array(10), new Int32Array(10)];
    this.ctuReady = [];
    this.agvPending = { UPPER: [], LOWER: [] };
    this.agvStaging = [];
    this.ammPending = [];

    this._initFleetAndSkus(rawSkus, skuSim);

    const depotSPerM = Math.max(this.baseSPerM, DEPOT_STEP_S_PER_M_JS);
    const startMoverBound = (v, steps, now, doneEvent, alreadyAtFirstCell, keepLastCell) =>
      this._startMover(v, steps, now, doneEvent, alreadyAtFirstCell, keepLastCell);
    this.ctuDepot = _createBrowserDesDepotManager(
      this.net, 'CTU', this.ctus, this.net.ctuEnCids, this.net.ctuBayCids, this.net.ctuExCids,
      this.net.byName.WH_RET_EV_10, ctuInitSlotJS, 3, depotSPerM, startMoverBound
    );
    this.agvDepot = _createBrowserDesDepotManager(
      this.net, 'AGV', this.agvs, this.net.agvEnCids, this.net.agvBayCids, this.net.agvExCids,
      this.net.byName.AGV_CHARGE_A, agvInitSlotJS, AGV_DEPOT_ROWS_JS, depotSPerM, startMoverBound
    );
    this.ammDepot = _createBrowserDesDepotManager(
      this.net, 'AMM', this.amms, this.net.ammEnCids, this.net.ammBayCids, this.net.ammExCids,
      this.net.byName.WH_RET_EV_15, ammInitSlotJS, AMM_DEPOT_ROWS_JS, depotSPerM, startMoverBound
    );

    this.convOutCount = 0;
    this.convOutWaiters = [];
    this.convItems = [];
    this.vSwaps = [];
    this.opSwaps = [];
    this.invOrders = [];
    this.invDispatches = [];
    this.invDeliveries = [];
    this.invDeliveriesDetail = [];
    this.invPrestages = [];
    this.invStockouts = [];
    this.leadTimes = [[], [], []];
    this.leadTimesByLine = {};
    for (const u of UNITS_ORDER_JS) this.leadTimesByLine[u] = [[], [], []];
    this.cycleTimes = [[], [], []];
    this.vehTripStart = new Map();
    this.stockoutLog = [];
    this.firstDelivT = new Array(this.nSkus).fill(null);
    this.day1Missed = { 'FUSER': 0, 'CONVEYING ASSY': 0, 'DLP': 0, 'IMAGE': 0 };
    this.day1Stops = 0;
    this.day2to5Stops = 0;
    this.firstStopS = null;
    this.firstStopInfo = '';
    this.lineStopped = {};
    this.lineStopStart = {};
    this.lineStopCause = {};
    this.lineBlockingSkus = {};
    this.lineStopIntervals = {};
    this.lineMachinesShift = {};
    this.lineStopSShift = {};
    this.lineStopCntShift = {};
    this.lineMachinesTotal = {};
    for (const u of UNITS_ORDER_JS) {
      this.lineStopped[u] = false;
      this.lineStopStart[u] = null;
      this.lineStopCause[u] = null;
      this.lineBlockingSkus[u] = new Map();
      this.lineStopIntervals[u] = [];
      this.lineMachinesShift[u] = new Array(this.nShifts).fill(0);
      this.lineStopSShift[u] = new Array(this.nShifts).fill(0.0);
      this.lineStopCntShift[u] = new Array(this.nShifts).fill(0);
      this.lineMachinesTotal[u] = 0;
    }
    this.cellconSinceHancon = 0;
    this.hanconSupplied = 0;
    this.hanconRackCap = 96;
    this.hanconRackLevel = this.hanconRackCap;
    this.hanconRackMin = this.hanconRackCap;
    this.cellconEmptyBuf = { P: 0, S: 0 };
    this.hanconSortedFull = { P: 0, S: 0 };
    this.hanconBaffaRecycled = 0;

    const estCtuCycle = 59.0 + 754.0 * (25.0 / this.ctuSpeedMPerMin);
    this.ctuFailProb = 0.0;
    this.ctuEffMttr = 0.0;
    if (this.ctuAvail <= 0.30) {
      this.ctuFailProb = 8.0 / 11.0;
      this.ctuEffMttr = 360.0;
    } else if (this.ctuAvail < 0.9999) {
      const rawR = (1.0 - this.ctuAvail) / this.ctuAvail;
      this.ctuFailProb = Math.min(0.55, rawR * estCtuCycle / this.ctuMttrS);
      this.ctuEffMttr = (rawR * estCtuCycle) / this.ctuFailProb;
    }

    this._scheduleInboundArrivals();
  }

  rngUniform(lo, hi) {
    return lo + this.rng() * (hi - lo);
  }

  push(t, kind, payload) {
    this.pq.push([t, ++this.evSeq, kind, payload]);
  }

  _initFleetAndSkus(rawSkus, skuSim) {
    // Fixed Block 2 (South) vs Block 3 (North) ACR separation + balanced ABC slotting
    this.nB2 = Math.floor((this.nAcr + 1) / 2);
    this.nB3 = this.nAcr - this.nB2;
    this.b2Share = this.nAcr > 0 ? (this.nB2 / this.nAcr) : 1.0;
    this.acrBlkOfIdx = new Array(this.nAcr);
    for (let i = 0; i < this.nAcr; i++) this.acrBlkOfIdx[i] = i < this.nB2 ? 0 : 1;

    const homes = makeHomePositionsJS(this.nAcr, this.nCtu, this.nAgv, this.nAmm, this.acrBlkOfIdx);
    this.acrHomeSlots = homes.acrSlots;
    this.acrs = Array.from({ length: this.nAcr }, (_, i) => new VehicleTrackerJS(`ACR_${i + 1}`, 'ACR', homes.ACR[i]));
    this.ctus = Array.from({ length: this.nCtu }, (_, i) => new VehicleTrackerJS(`CTU_${i + 1}`, 'CTU', homes.CTU[i]));
    this.agvs = Array.from({ length: this.nAgv }, (_, i) => new VehicleTrackerJS(`AGV_${i + 1}`, 'AGV', homes.AGV[i]));
    this.amms = Array.from({ length: this.nAmm }, (_, i) => new VehicleTrackerJS(`AMM_${i + 1}`, 'AMM', homes.AMM[i]));
    this.vehOff = { ACR: 0, CTU: this.nAcr, AGV: this.nAcr + this.nCtu, AMM: this.nAcr + this.nCtu + this.nAgv };

    // Assign CTU SKUs across Block 2 & Block 3 proportionally to (nB2, nB3) + ABC lane-spread slotting
    const nSkus = rawSkus.length;
    this.nSkus = nSkus;
    const ctuIdxBoxes = [];
    let totCtuBoxes = 0;
    for (let i = 0; i < nSkus; i++) {
      if (rawSkus[i][5] === 0 && this.activeUnitSet.has(rawSkus[i][2])) {
        const bd = skuSim[i][4] !== undefined ? skuSim[i][4] : (this.machinesPerShift * rawSkus[i][6] / Math.max(1e-6, rawSkus[i][7]));
        ctuIdxBoxes.push([i, bd]);
        totCtuBoxes += bd;
      }
    }
    ctuIdxBoxes.sort((a, b) => (b[1] - a[1]) || (a[0] - b[0]));
    const hanconEst = this.nB3 > 0 ? 6.0 : 0.0;
    const targetB2 = this.nB3 > 0 ? Math.max(0, (totCtuBoxes + hanconEst) * this.b2Share - hanconEst) : totCtuBoxes;
    const targetB3 = Math.max(0, totCtuBoxes - targetB2);
    let curB2 = 0, curB3 = 0;
    this.skuAcrSlot = new Array(nSkus).fill(null);
    const blkPos = [0, 0];
    for (const [sidx, bd] of ctuIdxBoxes) {
      const blk = (this.nB3 === 0 || (targetB2 - curB2) >= (targetB3 - curB3) - 1e-6) ? 0 : 1;
      if (blk === 0) curB2 += bd; else curB3 += bd;
      const pos = blkPos[blk]++;
      const pair = ACR_ABC_FACE_SLOTS_JS[pos % 16];
      const vzs = acrValidBayZsJS(blk, pair[0]);
      this.skuAcrSlot[sidx] = [blk, pair[0], pair[1], vzs[Math.floor(pos / 16) % vzs.length]];
    }

    // Initialize 488 Live SKUs (preserve exact rngUniform call order for bit-exact determinism)
    this.liveSkus = new Array(nSkus);
    this.skusByUnit = { 'FUSER': [], 'CONVEYING ASSY': [], 'DLP': [], 'IMAGE': [] };
    this.stCodeOfSku = new Int32Array(nSkus);
    this.invSkuCfg = new Array(nSkus);
    const policyOpts = {
      taktS: this.taktS, pullTriggerMode: this.pullTriggerMode, rackPolicy: this.rackPolicy,
      delayMarginTakts: this.delayMarginTakts, acrCycleS: this.acrCycleS,
      agvBatchWinS: this.agvInstantBatch ? this.agvSinglePrepS : this.agvBatchWinS, ctuAvail: this.ctuAvail,
    };
    for (let i = 0; i < nSkus; i++) {
      const r = rawSkus[i];
      const sm = skuSim[i];
      const partNo = r[0], unit = r[2], std = r[3], stdNum = r[4], modeIdx = r[5], usage = r[6], qtyBox = r[7];
      const mode = MODE_NAMES_JS[modeIdx];
      const corr = (unit === 'FUSER' || unit === 'CONVEYING ASSY') ? 'UPPER' : 'LOWER';
      const sPerM = modeIdx === 0 ? this.ctuSPerM : this.baseSPerM;
      const goS = sm[0] * sPerM;
      const backM = (this.fuserOnly && unit === 'FUSER') ? Math.max(40.0, sm[1] - FUSER_ONLY_RETURN_SAVING_M_JS) : sm[1];
      const backS = backM * sPerM;
      const secPerBox = (qtyBox / usage) * this.taktS;
      let baseLt = 0.0;
      let ammPrecallLtEst = 0.0;
      if (modeIdx === 0) {
        baseLt = this.acrCycleS + this.convTotalS + this.ctuPickS + goS + this.ctuSwapS;
      } else if (modeIdx === 1) {
        const agvLineOpS = 2.0 * this.agvXyzDwellS + this.agvUtTravelS;
        const prepEst = this.agvInstantBatch ? this.agvSinglePrepS : this.agvBatchWinS;
        baseLt = prepEst + goS + agvLineOpS;
      } else {
        const oneBoxHandle = this.ammWhLoadS + this.ammWhDropS + this.ammOpenLidS + this.ammCollectS + this.ammSupplyS;
        baseLt = goS + oneBoxHandle + this.ammSafetyS;
        const tripHandleBatch = this.ammMaxBatch * oneBoxHandle;
        ammPrecallLtEst = goS + tripHandleBatch + this.ammSafetyS;
      }
      const skuDelayTakts = this.faultDelayMap.has(partNo) ? Number(this.faultDelayMap.get(partNo)) : this.delayMarginTakts;
      const pol = computeSkuPullPolicyJS(modeIdx, usage, qtyBox, secPerBox, baseLt, {
        ...policyOpts,
        delayMarginTakts: skuDelayTakts,
      });
      let maxB = pol.maxB;
      let rop = pol.rop;
      let initLo = pol.initLo;
      let initHi = pol.initHi;
      const extraB = Number(this.hotSkuExtraMap.get(partNo) || 0);
      if (extraB > 0) {
        maxB += extraB;
        rop = Math.min(maxB * qtyBox - usage, rop + extraB * qtyBox);
        initLo = Math.min(maxB * qtyBox, initLo + extraB * qtyBox);
        initHi = Math.min(maxB * qtyBox, initHi + extraB * qtyBox);
      }
      let initH = this.rngUniform(initLo, initHi);
      if (!this.activeUnitSet.has(unit)) initH = qtyBox;
      else if (this.initStockMode === 'zero') initH = 0.0;
      else if (this.initStockMode === 'one_box') initH = qtyBox;
      const preB = Math.round(Number(this.morningPrestageByPart.get(partNo) || 0));
      if (preB > 0 && this.activeUnitSet.has(unit)) {
        this.morningPrestageMap.set(i, preB);
        maxB += preB;
        initH += preB * qtyBox;
      }
      let ammPrecallParts = 0.0;
      if (modeIdx === 2) {
        const preLtTot = ammPrecallLtEst + skuDelayTakts * this.taktS;
        ammPrecallParts = Math.min(maxB * qtyBox - usage, Math.max(rop, Math.ceil(preLtTot / this.taktS) * usage));
      }
      const sk = {
        idx: i, partNo, unit, std, stdNum, modeIdx, mode, corr, usage, qtyBox,
        processK: sm[2], cellconMat: sm[3], goS, backS, rop, maxB, ammPrecallParts, onHand: initH,
        delayTakts: skuDelayTakts,
        onOrder: 0, inTransitDeliv: 0, stockoutEvents: 0,
      };
      this.liveSkus[i] = sk;
      this.skusByUnit[unit].push(sk);
      this.stCodeOfSku[i] = UNIT_IDX_JS[unit] * 20 + (stdNum - 1);
      this.invSkuCfg[i] = [Math.round(rop * 100) * 0.01, maxB, Math.round(initH * 100) * 0.01];
    }
  }

  _scheduleInboundArrivals() {
    if (!(this.inboundPerShift > 0 && this.nAcr > 0)) return;
    const totalIn = Math.round(this.inboundPerShift * this.nShifts);
    const perSh = Math.round(this.inboundPerShift);
    let idxIn = 0;
    for (let sh = 0; sh < this.nShifts; sh++) {
      const baseT = sh * this.shiftS;
      const cnt = sh < this.nShifts - 1 ? perSh : Math.max(0, totalIn - idxIn);
      for (let k = 0; k < cnt; k++) {
        let off;
        if (this.inboundPattern === 'two_wave_peak') {
          const u = this.rng();
          off = u < 0.35 ? this.rngUniform(1800, 7200) : (u < 0.70 ? this.rngUniform(14400, 19800) : this.rngUniform(0, this.shiftS - 60));
        } else {
          off = (k + 0.5) * (this.shiftS / Math.max(1, cnt));
        }
        const blkIn = this.nB3 === 0 ? 0 : ((Math.floor((idxIn + 1) * this.b2Share + 1e-9) > Math.floor(idxIn * this.b2Share + 1e-9)) ? 0 : 1);
        this.push(baseT + off, BDES_EV.INBOUND_ARR, [blkIn, idxIn++]);
      }
    }
  }

  _tryWakeCell(cid, now) {
    const c = this.net.cells[cid];
    while (c.waiters.length) {
      if (c.occupant !== null) return;
      let chosenI = -1;
      if (c.isCrossing) {
        for (let wi = 0; wi < c.waiters.length; wi++) {
          const w = c.waiters[wi];
          if (w.isReturnPriority && this.net.canEnter(w, cid, w.stepIdx + 1)) { chosenI = wi; break; }
        }
      }
      if (chosenI < 0) {
        for (let wi = 0; wi < c.waiters.length; wi++) {
          const w = c.waiters[wi];
          if (this.net.canEnter(w, cid, w.stepIdx + 1)) { chosenI = wi; break; }
        }
      }
      if (chosenI < 0) return;
      const w = chosenI === 0 ? c.waiters.shift() : c.waiters.splice(chosenI, 1)[0];
      w.waitingOnCid = -1;
      this._attemptEnter(w, w.stepIdx + 1, now);
      return;
    }
  }

  _releaseCell(cid, mover, now) {
    const c = this.net.cells[cid];
    if (c.occupant === mover) c.occupant = null;
    this._tryWakeCell(cid, now);
    const wList = this.net.watchers[String(cid)];
    if (wList) {
      for (let i = 0; i < wList.length; i++) this._tryWakeCell(wList[i], now);
    }
  }

  _runDwellOrAdvance(mover, now) {
    const step = mover.steps[mover.stepIdx];
    const dwells = step.dwells;
    if (dwells && mover.dwellIdx < dwells.length) {
      const d = dwells[mover.dwellIdx];
      let dur = d[0], dState = d[1], dfull = d[2], dempty = d[3], dnote = d[4], demit = d[5], dcause = d[6], doffX = d[7];
      if (dcause === 'CONV_OUT_GATE') {
        if (this.convOutCap > 0 && this.convOutCount >= this.convOutCap) {
          this.convOutWaiters.push([mover, now]);
          return;
        }
        this.convOutCount += 1;
        dcause = '';
      } else if (dcause === 'AGV_BAY_RELEASE') {
        if (mover.currCell >= 0) this._releaseCell(mover.currCell, mover, now);
        dcause = '';
      } else if (typeof dcause === 'string' && dcause.startsWith('CONV_AT:')) {
        const arrT = Number(dcause.slice(8));
        if (now < arrT - 1e-6) {
          const cw = this.net.cells[mover.currCell];
          mover.tracker.addInterval(now, arrT, 3, this.horizonS, [[cw.x, cw.z]], 0, 0, 'Wait Oricon @1', '');
          this.push(arrT, BDES_EV.MOVER_DWELL, mover);
          return;
        }
        dcause = '';
      }
      mover.dwellIdx += 1;
      const c = this.net.cells[mover.currCell];
      const pt = [Math.round((c.x + doffX) * 100) * 0.01, c.z];
      const ptsD = (doffX !== 0 && dState <= 1) ? [[c.x, c.z], pt] : [pt];
      mover.tracker.addInterval(now, now + dur, dState, this.horizonS, ptsD, dfull, dempty, dnote, dcause);
      if (demit) this.push(now + dur, demit[0], demit[1]);
      this.push(now + dur, BDES_EV.MOVER_DWELL, mover);
      return;
    }
    const nextIdx = mover.stepIdx + 1;
    if (nextIdx >= mover.steps.length) {
      const lastCid = mover.currCell;
      mover.currCell = -1;
      this.activeMovers.delete(mover);
      if (!mover.keepLastCell) {
        mover.tracker.availableAt = now;
        if (lastCid >= 0) this._releaseCell(lastCid, mover, now);
      }
      this.push(now, mover.doneEvent[0], mover.doneEvent[1]);
      return;
    }
    this._attemptEnter(mover, nextIdx, now);
  }

  _attemptEnter(mover, nextIdx, now) {
    const step = mover.steps[nextIdx];
    const targetCid = step.cid;
    const targetCell = this.net.cells[targetCid];
    if (this.net.canEnter(mover, targetCid, nextIdx)) {
      if (mover.blockedSince !== null) {
        const blkDur = now - mover.blockedSince;
        mover.tracker.addInterval(mover.blockedSince, now, 2, this.horizonS, [mover.blockedPos], mover.blockedFull, mover.blockedEmpty, `${mover.blockedCause} wait`, mover.blockedCause);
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
        this._runDwellOrAdvance(mover, now);
      } else {
        const prevCid = mover.currCell;
        const prevCell = this.net.cells[prevCid];
        const ts = step.travelS;
        mover.tracker.addInterval(now, now + ts, step.state, this.horizonS, [[prevCell.x, prevCell.z], [targetCell.x, targetCell.z]], step.full, step.empty, step.note, '');
        this.push(now + ts, BDES_EV.MOVER_ARRIVE, [mover, prevCid, targetCid, nextIdx]);
      }
    } else {
      if (mover.blockedSince === null) {
        mover.blockedSince = now;
        mover.blockedPos = mover.currCell >= 0 ? [this.net.cells[mover.currCell].x, this.net.cells[mover.currCell].z] : mover.tracker.home;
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
  }

  _startMover(v, steps, now, doneEvent, alreadyAtFirstCell = false, keepLastCell = false) {
    v.availableAt = Infinity;
    const m = { tracker: v, steps, doneEvent, currCell: -1, stepIdx: -1, dwellIdx: 0, blockedSince: null, blockedPos: v.home, blockedCause: '', blockedFull: 0, blockedEmpty: 0, waitingOnCid: -1, isReturnPriority: false, keepLastCell };
    this.activeMovers.add(m);
    if (alreadyAtFirstCell) {
      const firstCid = steps[0].cid;
      this.net.cells[firstCid].occupant = m;
      m.currCell = firstCid;
      m.stepIdx = 0;
      m.dwellIdx = 0;
      this._runDwellOrAdvance(m, now);
    } else {
      this._attemptEnter(m, 0, now);
    }
  }

  _findFreeVeh(list, now, allowedBlk = -1) {
    let bestI = -1, bestA = Infinity;
    for (let i = 0; i < list.length; i++) {
      if (allowedBlk >= 0 && this.acrBlkOfIdx[i] !== allowedBlk) continue;
      const av = list[i].availableAt;
      if (av <= now + 1e-9 && av < bestA) { bestA = av; bestI = i; }
    }
    return bestI;
  }

  _wakeConvOutWaiter(now) {
    while (this.convOutWaiters.length && (this.convOutCap <= 0 || this.convOutCount < this.convOutCap)) {
      const [wm, waitSince] = this.convOutWaiters.shift();
      const blkDur = Math.max(0, now - waitSince);
      if (blkDur > 1e-9 && wm.currCell >= 0) {
        const wc = this.net.cells[wm.currCell];
        const wd = wm.steps[wm.stepIdx].dwells[wm.dwellIdx];
        wm.tracker.addInterval(waitSince, now, 2, this.horizonS, [[wc.x, wc.z]], wd[2], wd[3], 'Outbound conveyor full', 'CONV_OUT_FULL');
      }
      this._runDwellOrAdvance(wm, now);
    }
  }

  _acrTargetForJob(blk, jobType, sidx) {
    let rackIdx, face, bayZ;
    if (jobType === 0) {
      const sl = this.skuAcrSlot[sidx];
      rackIdx = sl[1]; face = sl[2]; bayZ = sl[3];
    } else {
      [rackIdx, face, bayZ] = acrAuxSlotJS(blk, sidx);
    }
    return [rackIdx, face, bayZ, acrLaneForFaceJS(rackIdx, face)];
  }

  _pickAcrJobIdx(blk, q) {
    const qCnt = new Map();
    for (let i = 0; i < q.length; i++) {
      if (q[i][1] === 0) qCnt.set(q[i][2], (qCnt.get(q[i][2]) || 0) + 1);
    }
    const seenSku = new Set();
    let bestPrio = 99, bestUrg = Infinity, bestI = -1;
    for (let i = 0; i < q.length; i++) {
      const [rq, jt, sidx] = q[i];
      const [, , , lane] = this._acrTargetForJob(blk, jt, sidx);
      if (this.acrAisleLock[blk][lane] > 0) continue;
      let prio, urg;
      if (jt === 0) {
        if (seenSku.has(sidx)) continue;
        seenSku.add(sidx);
        const sk = this.liveSkus[sidx];
        const pastAcr = Math.max(0, sk.onOrder - (qCnt.get(sidx) || 1));
        urg = ((sk.onHand + pastAcr * sk.qtyBox) / sk.usage) * this.taktS - sk.goS;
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
  }

  // ACR Dispatch (Strict 1-Way Right-Hand-Only Zero-Stop Express Ring + WCS Narrow-Aisle Lock)
  _tryDispatchAcr(now) {
    for (let blk = 0; blk < 2; blk++) {
      const q = this.acrQueues[blk];
      while (q.length) {
        const vid = this._findFreeVeh(this.acrs, now, blk);
        if (vid < 0) break;
        const pickI = this._pickAcrJobIdx(blk, q);
        if (pickI < 0) break;
        const item = q.splice(pickI, 1)[0];
        const reqT = item[0], jobType = item[1], sidx = item[2], inCidx = item[3]; // 0=OUT, 1=HANC, 2=INB
        const v = this.acrs[vid];
        v.trips += 1; v.boxes += 1;
        v._tripStartT = now;
        const [rackIdx, face, bayZ, lane] = this._acrTargetForJob(blk, jobType, sidx);
        this.acrAisleLock[blk][lane] += 1;
        const isInb = jobType === 2;
        const doCharge = (v.trips % 3) === 0;
        const rt = this.net.buildAcrRouteCells(blk, rackIdx, face, bayZ, isInb, this.acrHomeSlots[vid], doCharge);
        const seq = rt.seq, nSeq = seq.length;
        const travelTs = new Float64Array(nSeq);
        let totTr = 0;
        for (let k = 1; k < nSeq; k++) {
          const dt = this.net.cellDist(seq[k - 1], seq[k]) * this.acrSPerM;
          travelTs[k] = dt;
          totTr += dt;
        }
        const portDwell = Math.min(ACR_PORT_DWELL_S_JS, this.acrCycleS * 0.25);
        const chargeDwell = rt.chargeIdx >= 0 ? ACR_OPP_CHARGE_S_JS : 0.0;
        const turnTotalS = rt.needsTurn ? (2.0 * ACR_TURN_180_S_JS) : 0.0;
        const remCycle = Math.max(45.0, this.acrCycleS - totTr - portDwell - chargeDwell - turnTotalS);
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
            if (k === rt.portIdx && inCidx !== null) onArr = [BDES_EV.INBOUND_PICKED, inCidx];
            else if (k === rt.aisleExitIdx) onArr = [BDES_EV.ACR_AISLE_EXIT, [blk, lane]];
            steps[k] = { cid: seq[k], travelS: travelTs[k], state: stS, full: fc, empty: ec, note: nt, dwells, retPrio: false, onArrive: onArr };
          }
          this._startMover(v, steps, now, [BDES_EV.INBOUND_DONE, vid]);
        } else {
          if (jobType === 0) this.invDispatches.push([Math.round(now * 10) * 0.1, sidx, this.vehOff.ACR + vid, 0]);
          const tag = jobType === 1 ? `HANC#${sidx}` : this.liveSkus[sidx].partNo;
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
                    ? [[portDwell, 3, 1, 0, `${tag} drop @Exit`, [BDES_EV.ACR_CONV_DROP, [blk, reqT, jobType, sidx]], 'CONV_OUT_GATE', 0]]
                    : (k === rt.chargeIdx
                      ? [[chargeDwell, 4, 0, 0, `Charge ${Math.round(chargeDwell)}s @ACR ${bLbl}`, null, '', 0]]
                      : (k === nSeq - 1 && homeSyncDwell > 0.5 ? [[homeSyncDwell, 3, 0, 0, 'WCS turnaround', null, '', 0]] : null)))));
            const onArr = k === rt.aisleExitIdx ? [BDES_EV.ACR_AISLE_EXIT, [blk, lane]] : null;
            steps[k] = { cid: seq[k], travelS: travelTs[k], state: stS, full: fc, empty: ec, note: nt, dwells, retPrio: false, onArrive: onArr };
          }
          this._startMover(v, steps, now, [BDES_EV.ACR_RETURNED, vid]);
        }
      }
    }
  }

  // CTU Dispatch (1-to-1 + Sequential FIFO Depot)
  _tryDispatchCtu(now) {
    const byName = this.net.byName;
    while (this.ctuReady.length) {
      const picked = this.ctuDepot.pickHead(now);
      if (!picked) break;
      const [vid, depotLane] = picked;
      let bestPos = 0, bestUrg = Infinity;
      for (let i = 0; i < this.ctuReady.length; i++) {
        const it = this.ctuReady[i];
        const skU = this.liveSkus[it[3]];
        const urg = ((skU.onHand + skU.inTransitDeliv * skU.qtyBox) / skU.usage) * this.taktS - skU.goS;
        if (urg < bestUrg) { bestUrg = urg; bestPos = i; }
      }
      const it = this.ctuReady.splice(bestPos, 1)[0];
      const reqT = it[1], sidx = it[3], outCidx = it[4], convReadyT = it[5] ?? now;
      this.ctuDepot.markDeparting(vid);
      const v = this.ctus[vid];
      v.trips += 1; v.boxes += 1;
      v._tripStartT = now;
      const ctuTripCtx = { batchNb: 1, tDisp: now, loaded0: v.busyS[0], empty0: v.busyS[1], blk0: v.busyS[2], op0: v.busyS[3], tracker: v };
      const sk = this.liveSkus[sidx];
      sk.inTransitDeliv += 1;
      const ctuGv = this.vehOff.CTU + vid;
      this.invDispatches.push([Math.round(now * 10) * 0.1, sidx, ctuGv, 1]);
      const { seq, stopPos } = this.net.buildRouteCells('CTU', [[sk.corr, [[sk.unit, sk.stdNum]]]], depotLane);
      const chgIdx = seq.indexOf(byName.CTU_CHARGE_C);
      const pt1Idx = seq.indexOf(byName.PT1_PICKUP);
      const stIdx = stopPos.get(`0|${sk.unit}|${sk.stdNum}`);
      const pt32Idx = seq.indexOf(byName.PT32_EMPTY);
      const xingAmmIdx = seq.indexOf(byName.XING_AMM);
      let downS = 0, downOnLine = false;
      if (this.ctuFailProb > 0 && this.rng() < this.ctuFailProb) {
        v.breakdowns += 1;
        downS = this.rngUniform(0.65, 1.35) * this.ctuEffMttr;
        downOnLine = this.rng() < 0.45;
      }
      const dm = new Map();
      if (this.ctuChargeS > 0) dm.set(chgIdx, [[this.ctuChargeS, 4, 0, 0, 'Charge 20s @C', null, '', 0]]);
      dm.set(pt1Idx, [[this.ctuPickS, 3, 1, 0, `${sk.partNo} pick`, [BDES_EV.CONV_PICKED, outCidx], `CONV_AT:${convReadyT.toFixed(3)}`, 0]]);
      if (downS > 0 && !downOnLine) dm.set(0, [[downS, 2, 0, 0, `CTU staging reset ${Math.round(downS)}s`, null, 'CTU_MINOR_STOP', 0]]);
      const stDwells = [];
      if (downS > 0 && downOnLine) stDwells.push([downS, 2, 1, 0, `CTU minor stop ${Math.round(downS)}s`, null, 'CTU_MINOR_STOP', 0]);
      stDwells.push([this.ctuSwapS, 3, 1, 1, `Swap 1-1 @ ${sk.unit} ${sk.std}`, [BDES_EV.SKU_DELIVER, [reqT, sidx, 0, ctuGv, 1, 1, ctuTripCtx]], '', 0]);
      dm.set(stIdx, stDwells);
      dm.set(pt32Idx, [[this.ctuEmptyDropS, 3, 0, 1, 'Drop empty Oricon @ 32', [BDES_EV.PT32_DROP, sidx], '', 0]]);
      const cg = new Array(seq.length);
      for (let k = 0; k < seq.length; k++) {
        if (k < pt1Idx) cg[k] = [1, 0, 0, 'Bãi→C→1'];
        else if (k <= stIdx) cg[k] = [0, 1, 0, `→${sk.unit} ${sk.std}`];
        else if (k <= pt32Idx) cg[k] = [1, 0, 1, `Ret ${sk.unit}→32`];
        else cg[k] = [1, 0, 0, '→Bãi chờ CTU'];
      }
      const targetBkS = Math.max(60.0, sk.backS - 42.0);
      const steps = this.net.buildScaledSteps(seq, stIdx, stIdx, sk.goS, targetBkS, dm, cg, new Set([xingAmmIdx]), 0, this.ctuSPerM);
      this._startMover(v, steps, now, [BDES_EV.CTU_DEPOT_ENTER, vid], true, true);
    }
  }

  // AGV Staging & Dispatch (Max 3 distinct processes, 300s cutoff, 100s/box line dwell + Sequential FIFO Depot)
  _agvUrgency(sidx) {
    const sk = this.liveSkus[sidx];
    return ((sk.onHand + sk.inTransitDeliv * sk.qtyBox) / sk.usage) * this.taktS - sk.goS;
  }

  _pullAgvLookahead(corr, now) {
    const q = this.agvPending[corr];
    const usedProcs = new Set();
    let eligibleCnt = 0;
    if (this.agvDiffProcOnly) {
      for (let k = 0; k < q.length; k++) {
        const skQ = this.liveSkus[q[k][1]];
        usedProcs.add(`${skQ.unit}|${skQ.processK}`);
      }
      eligibleCnt = usedProcs.size;
    } else {
      eligibleCnt = q.length;
    }
    if (eligibleCnt >= this.agvMaxBatch) return;
    const cands = [];
    for (let i = 0; i < this.nSkus; i++) {
      const sk2 = this.liveSkus[i];
      if (sk2.modeIdx !== 1 || sk2.corr !== corr) continue;
      if (!this.activeUnitSet.has(sk2.unit) || this.lineStopped[sk2.unit]) continue;
      if (sk2.onOrder > 0) continue;
      const gapTakts = (sk2.onHand - sk2.rop) / Math.max(1e-9, sk2.usage);
      if (gapTakts <= this.agvLookaheadTakts + 1e-9 && (sk2.onHand + sk2.qtyBox <= sk2.maxB * sk2.qtyBox + 2.0 * sk2.usage + 1e-9)) {
        cands.push([gapTakts, sk2.idx, sk2]);
      }
    }
    if (!cands.length) return;
    cands.sort((a, b) => (a[0] - b[0]) || (a[1] - b[1]));
    let added = false;
    for (let i = 0; i < cands.length && eligibleCnt < this.agvMaxBatch; i++) {
      const sk2 = cands[i][2];
      const pk2 = `${sk2.unit}|${sk2.processK}`;
      if (this.agvDiffProcOnly && usedProcs.has(pk2)) continue;
      this._fireSkuOrder(sk2, now);
      usedProcs.add(pk2);
      eligibleCnt += 1;
      added = true;
    }
    if (added && q.length > 1) {
      q.sort((a, b) => (this._agvUrgency(a[1]) - this._agvUrgency(b[1])) || (a[0] - b[0]));
    }
  }

  _assignAgvPending(now) {
    for (const cn of ['UPPER', 'LOWER']) {
      if (this.agvPending[cn].length > 1) {
        this.agvPending[cn].sort((a, b) => (this._agvUrgency(a[1]) - this._agvUrgency(b[1])) || (a[0] - b[0]));
      }
    }
    if (!this.agvInstantBatch) {
      for (let si = 0; si < this.agvStaging.length; si++) {
        const st = this.agvStaging[si];
        const q = this.agvPending[st.corr];
        let i = 0;
        while (i < q.length && st.items.length < this.agvMaxBatch) {
          const [reqT, sidx] = q[i];
          const sk = this.liveSkus[sidx];
          const pKey = `${sk.unit}|${sk.processK}`;
          if (this.agvDiffProcOnly && st.usedProcs.has(pKey)) { i++; continue; }
          const candStart = Math.max(now, st.loaderFree);
          const candDone = candStart + this.agvLoadBoxS;
          if (candDone > st.startT + this.agvBatchWinS + 1e-9) break;
          q.splice(i, 1);
          sk.inTransitDeliv += 1;
          const v = this.agvs[st.vid];
          if (candStart > st.loaderFree + 1e-9) v.addInterval(st.loaderFree, candStart, 2, this.horizonS, [st.bayXy], st.items.length, 0, 'Wait batch window', 'AGV_BATCH_WAIT');
          v.addInterval(candStart, candDone, 3, this.horizonS, [st.bayXy], st.items.length + 1, 0, `Pick+Scan ${sk.partNo}`, '');
          this.invDispatches.push([Math.round(candStart * 10) * 0.1, sidx, this.vehOff.AGV + st.vid, 1]);
          st.items.push([reqT, sidx]);
          st.usedProcs.add(pKey);
          st.loaderFree = candDone;
          if (st.items.length === this.agvMaxBatch || candDone > st.departT) {
            st.departT = candDone;
            this.push(candDone, BDES_EV.AGV_DEPART, st.id);
          }
        }
      }
    }
    while (true) {
      const picked = this.agvDepot.pickHead(now);
      if (!picked) break;
      const uLen = this.agvPending.UPPER.length, lLen = this.agvPending.LOWER.length;
      if (!uLen && !lLen) break;
      const corr = (uLen && (!lLen || this._agvUrgency(this.agvPending.UPPER[0][1]) <= this._agvUrgency(this.agvPending.LOWER[0][1]))) ? 'UPPER' : 'LOWER';
      if (this.agvInstantBatch && this.agvLookaheadTakts > 0.0 && this.agvMaxBatch > 1) {
        this._pullAgvLookahead(corr, now);
      }
      const [vid, depotLane] = picked;
      const [, bayXy] = this.agvDepot.markStaging(vid);
      const v = this.agvs[vid];
      v._tripStartT = now;
      const [reqT, sidx] = this.agvPending[corr].shift();
      const sk = this.liveSkus[sidx];
      sk.inTransitDeliv += 1;
      const loadEnd = now + this.agvLoadBoxS;
      v.addInterval(now, loadEnd, 3, this.horizonS, [bayXy], 1, 0, `Pick+Scan ${sk.partNo}`, '');
      this.invDispatches.push([Math.round(now * 10) * 0.1, sidx, this.vehOff.AGV + vid, 1]);
      const stId = this.evSeq + 1;
      const stRec = {
        id: stId, vid, depotLane, bayXy, corr, startT: now, loaderFree: loadEnd,
        departT: this.agvInstantBatch ? loadEnd : Math.max(now + this.agvBatchWinS, loadEnd),
        items: [[reqT, sidx]], usedProcs: new Set([`${sk.unit}|${sk.processK}`]),
      };
      this.agvStaging.push(stRec);
      const q = this.agvPending[corr];
      let i = 0;
      while (i < q.length && stRec.items.length < this.agvMaxBatch) {
        const [rq2, s2] = q[i];
        const sk2 = this.liveSkus[s2];
        const pk2 = `${sk2.unit}|${sk2.processK}`;
        if (this.agvDiffProcOnly && stRec.usedProcs.has(pk2)) { i++; continue; }
        const cStart = stRec.loaderFree, cDone = cStart + this.agvLoadBoxS;
        if (!this.agvInstantBatch && cDone > stRec.startT + this.agvBatchWinS + 1e-9) break;
        q.splice(i, 1);
        sk2.inTransitDeliv += 1;
        v.addInterval(cStart, cDone, 3, this.horizonS, [bayXy], stRec.items.length + 1, 0, `Pick+Scan ${sk2.partNo}`, '');
        this.invDispatches.push([Math.round(cStart * 10) * 0.1, s2, this.vehOff.AGV + vid, 1]);
        stRec.items.push([rq2, s2]);
        stRec.usedProcs.add(pk2);
        stRec.loaderFree = cDone;
      }
      if (this.agvInstantBatch || stRec.items.length === this.agvMaxBatch || stRec.loaderFree > stRec.departT) {
        stRec.departT = stRec.loaderFree;
      }
      this.push(stRec.departT, BDES_EV.AGV_DEPART, stId);
    }
  }

  _executeAgvTrip(now, stId) {
    const mIdx = this.agvStaging.findIndex(s => s.id === stId);
    if (mIdx < 0) return;
    const st = this.agvStaging[mIdx];
    if (now + 1e-9 < st.departT) return;
    this.agvStaging.splice(mIdx, 1);
    const vid = st.vid, v = this.agvs[vid];
    this.agvDepot.markDeparting(vid);
    if (!this.agvInstantBatch && now > st.loaderFree + 1e-9) {
      v.addInterval(st.loaderFree, now, 2, this.horizonS, [st.bayXy], st.items.length, 0, 'Wait batch cutoff', 'AGV_BATCH_WAIT');
    }
    const agvLegacyWait = this.agvInstantBatch ? 0.0 : Math.max(0.0, now - st.loaderFree);
    const items = st.items.slice().sort((a, b) => stationRouteOrderJS(this.liveSkus[a[1]].unit, this.liveSkus[a[1]].stdNum) - stationRouteOrderJS(this.liveSkus[b[1]].unit, this.liveSkus[b[1]].stdNum));
    const nb = items.length;
    v.trips += 1; v.boxes += nb;
    const agvTripCtx = { batchNb: nb, tStart: st.startT, tDepart: now, legacyBatchWait: agvLegacyWait, loaded0: v.busyS[0], empty0: v.busyS[1], blk0: v.busyS[2], op0: v.busyS[3], tracker: v };
    const firstSk = this.liveSkus[items[0][1]], lastSk = this.liveSkus[items[nb - 1][1]];
    const stopPairs = items.map(x => [this.liveSkus[x[1]].unit, this.liveSkus[x[1]].stdNum]);
    const { seq, stopPos } = this.net.buildRouteCells('AGV', [[firstSk.corr, stopPairs]], st.depotLane);
    const stopIndices = items.map(x => stopPos.get(`0|${this.liveSkus[x[1]].unit}|${this.liveSkus[x[1]].stdNum}`));
    const firstStIdx = stopIndices[0], lastStIdx = stopIndices[nb - 1];
    const xing33 = this.net.byName.XING_33;
    let xingRetIdx = seq.length - 1;
    for (let k = lastStIdx; k < seq.length; k++) { if (seq[k] === xing33) { xingRetIdx = k; break; } }
    const dm = new Map();
    const cargoAfter = new Map();
    let fullCnt = nb, emptyCnt = 0;
    const agvGv = this.vehOff.AGV + vid;
    for (let j = 0; j < nb; j++) {
      const [reqT, sidx] = items[j];
      const sPos = stopIndices[j], sk = this.liveSkus[sidx];
      let dl = dm.get(sPos);
      if (!dl) { dl = []; dm.set(sPos, dl); }
      const bayCause = (this.agvBypassLineLock && (sk.unit === 'DLP' || sk.unit === 'CONVEYING ASSY')) ? 'AGV_BAY_RELEASE' : '';
      dl.push([this.agvXyzDwellS, 3, fullCnt, emptyCnt, `Supply @ ${sk.unit} ${sk.std}`, [BDES_EV.SKU_DELIVER, [reqT, sidx, 1, agvGv, nb, j + 1, agvTripCtx]], bayCause, 0]);
      fullCnt -= 1;
      dl.push([this.agvUtTravelS, fullCnt > 0 ? 0 : 1, fullCnt, emptyCnt, '→Under Table', null, '', 0.18]);
      dl.push([this.agvXyzDwellS, 3, fullCnt, emptyCnt + 1, 'Collect empty (Under Table)', null, '', 0.18]);
      emptyCnt += 1;
      cargoAfter.set(sPos, [fullCnt, emptyCnt]);
    }
    const lastDl = dm.get(seq.length - 1) || [];
    lastDl.push([this.agvChargeS, 4, 0, 0, 'Charge 20s @A (AGV)', null, '', 0]);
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
    const steps = this.net.buildScaledSteps(seq, firstStIdx, lastStIdx, firstSk.goS, agvTargetBkS, dm, cg, new Set([xingRetIdx]));
    this._startMover(v, steps, now, [BDES_EV.AGV_DEPOT_ENTER, vid], true, true);
  }

  // AMM Dispatch (Upper HAN-CON <= ammMaxBatch Cellcon, 127s/cellcon, sequential 1-way FIFO depot)
  _tryDispatchAmm(now) {
    const byName = this.net.byName;
    while (this.ammPending.length) {
      const picked = this.ammDepot.pickHead(now);
      if (!picked) break;
      this.ammPending.sort((a, b) => a[0] - b[0]);
      const earliestDl = this.ammPending[0][0];
      const leadCorr = this.liveSkus[this.ammPending[0][2]].corr;
      const upperC = this.ammPending.filter(x => this.liveSkus[x[2]].corr === 'UPPER');
      const lowerC = this.ammPending.filter(x => this.liveSkus[x[2]].corr === 'LOWER');
      let sameC = leadCorr === 'UPPER' ? upperC : lowerC;
      if (now >= earliestDl - 1e-6) {
        // Deadline reached for leadCorr -> strictly dispatch sameC only
      } else if (sameC.length >= this.ammMaxBatch) {
        // Lead corridor reached full batch
      } else if (upperC.length >= this.ammMaxBatch) {
        sameC = upperC;
      } else if (lowerC.length >= this.ammMaxBatch) {
        sameC = lowerC;
      } else {
        break;
      }
      const [vid, depotLane] = picked;
      this.ammDepot.markDeparting(vid);
      const chosen = sameC.slice(0, this.ammMaxBatch);
      const chosenSet = new Set(chosen);
      this.ammPending = this.ammPending.filter(x => !chosenSet.has(x));
      if (this.ammProactiveBatch && chosen.length < this.ammMaxBatch) {
        const otherUrgent = this.nAmm === 1 && this.ammPending.some(x => this.liveSkus[x[2]].corr !== leadCorr && x[0] <= now + 600.0);
        if (!otherUrgent) {
          const needFill = this.ammMaxBatch - chosen.length;
          const proCands = [];
          for (let i = 0; i < this.nSkus; i++) {
            const skP = this.liveSkus[i];
            if (skP.modeIdx !== 2 || skP.corr !== leadCorr) continue;
            if (!this.activeUnitSet.has(skP.unit) || this.lineStopped[skP.unit]) continue;
            if (skP.onOrder > 0 || skP.inTransitDeliv > 0) continue;
            if (skP.onHand <= skP.qtyBox + 1e-9) {
              const tDepP = (skP.onHand / Math.max(1e-9, skP.usage)) * this.taktS - skP.goS;
              proCands.push([tDepP, skP.idx, skP]);
            }
          }
          proCands.sort((a, b) => (a[0] - b[0]) || (a[1] - b[1]));
          for (let i = 0; i < Math.min(needFill, proCands.length); i++) {
            const [tDepP, , skP] = proCands[i];
            this._fireSkuOrderProactiveAmm(skP, now);
            chosen.push([now + Math.max(0.0, tDepP), now, skP.idx]);
          }
        }
      }
      const items = chosen.slice().sort((a, b) =>
        stationRouteOrderJS(this.liveSkus[a[2]].unit, this.liveSkus[a[2]].stdNum) - stationRouteOrderJS(this.liveSkus[b[2]].unit, this.liveSkus[b[2]].stdNum)
      );
      const nb = items.length, v = this.amms[vid];
      v.trips += 1; v.boxes += nb;
      v._tripStartT = now;
      const ammTripCtx = { batchNb: nb, tDisp: now, loaded0: v.busyS[0], empty0: v.busyS[1], blk0: v.busyS[2], op0: v.busyS[3], tracker: v };
      this.hanconRackLevel = Math.max(0, this.hanconRackLevel - 1);
      this.hanconRackMin = Math.min(this.hanconRackMin, this.hanconRackLevel);
      const corrGroups = [];
      for (const it of items) {
        const cIt = this.liveSkus[it[2]].corr;
        if (!corrGroups.length || corrGroups[corrGroups.length - 1][0] !== cIt) corrGroups.push([cIt, [it]]);
        else corrGroups[corrGroups.length - 1][1].push(it);
      }
      const corrStops = corrGroups.map(([cn, gis]) => [cn, gis.map(it => [this.liveSkus[it[2]].unit, this.liveSkus[it[2]].stdNum])]);
      const { seq, stopPos } = this.net.buildRouteCells('AMM', corrStops, depotLane);
      const stopIndices = [];
      for (let g = 0; g < corrGroups.length; g++) {
        for (const it of corrGroups[g][1]) stopIndices.push(stopPos.get(`${g}|${this.liveSkus[it[2]].unit}|${this.liveSkus[it[2]].stdNum}`));
      }
      const firstSk = this.liveSkus[items[0][2]], lastSk = this.liveSkus[items[nb - 1][2]];
      const firstStIdx = stopIndices[0], lastStIdx = stopIndices[nb - 1];
      const ammChgIdx = seq.indexOf(byName.AMM_CHARGE_A);
      const hancIdx = seq.indexOf(byName.HANC_LOAD);
      const cellPickIdx = byName.CELLCON_PICK !== undefined ? seq.indexOf(byName.CELLCON_PICK) : hancIdx;
      const sorterDropIdx = seq.indexOf(byName.AMM_SORTER_DROP);
      const whTotalLoad = nb * this.ammWhLoadS;
      const whHancSwap = cellPickIdx > hancIdx ? Math.min(15.0, whTotalLoad * 0.35) : 0.0;
      const whCellPick = Math.max(0.0, whTotalLoad - whHancSwap);
      const whDrop = nb * this.ammWhDropS;
      const dm = new Map();
      if (this.ammChargeS > 0) dm.set(ammChgIdx, [[this.ammChargeS, 4, 0, 0, 'Charge 20s @A (AMM)', null, '', 0]]);
      if (whHancSwap > 0) dm.set(hancIdx, [[whHancSwap, 3, 0, 1, 'Pull empty HAN-CON @ HAN_C棚', null, '', 0]]);
      if (whCellPick > 0) dm.set(cellPickIdx, [[whCellPick, 3, nb, 0, `Pick ${nb} Cellcon @ 4 CELL-CON`, null, '', 0]]);
      let fullCnt = nb, emptyCnt = 0;
      const matsReturned = [];
      const cargoAfter = new Map();
      const ammGv = this.vehOff.AMM + vid;
      for (let j = 0; j < nb; j++) {
        const [, reqT, sidx] = items[j];
        const sk = this.liveSkus[sidx], sPos = stopIndices[j];
        this.invDispatches.push([Math.round(now * 10) * 0.1, sidx, ammGv, 1]);
        let dl = dm.get(sPos);
        if (!dl) { dl = []; dm.set(sPos, dl); }
        dl.push([this.ammOpenLidS, 3, fullCnt, emptyCnt, 'Open HAN-CON lid (12s)', null, '', 0]);
        dl.push([this.ammCollectS, 3, fullCnt, emptyCnt + 1, `Collect empty Cellcon (${sk.cellconMat})`, null, '', 0]);
        emptyCnt += 1;
        dl.push([this.ammSupplyS, 3, fullCnt, emptyCnt, `Supply ${sk.partNo} (On Table)`, [BDES_EV.SKU_DELIVER, [reqT, sidx, 2, ammGv, nb, j + 1, ammTripCtx]], '', 0]);
        fullCnt -= 1;
        matsReturned.push(sk.cellconMat || 'P');
        cargoAfter.set(sPos, [fullCnt, emptyCnt]);
      }
      if (whDrop > 0) {
        const dropDl = dm.get(sorterDropIdx) || [];
        dropDl.push([whDrop, 3, 0, emptyCnt, 'Drop/sort empty HAN-CON', [BDES_EV.AMM_SORTER_SORTED, matsReturned], '', 0]);
        dm.set(sorterDropIdx, dropDl);
      }
      const cg = new Array(seq.length);
      let curF = nb, curE = 0;
      for (let k = 0; k < seq.length; k++) {
        if (k <= hancIdx) cg[k] = [1, 0, 0, 'Bãi→A→HAN_C棚'];
        else if (k <= cellPickIdx) cg[k] = [1, 0, 1, '空HAN-C→4 giá CELL-CON'];
        else if (k <= firstStIdx) cg[k] = [0, curF, curE, `AMM(${nb}c)→${firstSk.unit} ${firstSk.std}`];
        else if (k <= lastStIdx) cg[k] = [curF > 0 ? 0 : 1, curF, curE, `AMM→next (${curF}f/${curE}e)`];
        else if (k <= sorterDropIdx) cg[k] = [1, 0, curE, 'Ret→Phân loại vỏ P/S'];
        else cg[k] = [1, 0, 0, '→Bãi chờ AMM'];
        if (cargoAfter.has(k)) { [curF, curE] = cargoAfter.get(k); }
      }
      const ammTargetBkS = Math.max(60.0, lastSk.backS - 27.0);
      const steps = this.net.buildScaledSteps(seq, firstStIdx, lastStIdx, firstSk.goS, ammTargetBkS, dm, cg, null);
      this._startMover(v, steps, now, [BDES_EV.AMM_DEPOT_ENTER, [vid, whDrop > 0 ? [] : matsReturned]], true, true);
    }
  }

  _fireSkuOrderProactiveAmm(sk, now) {
    sk.onOrder += 1;
    this.invOrders.push([Math.round(now * 10) * 0.1, sk.idx]);
    this.cellconSinceHancon += 1;
    if (this.cellconSinceHancon >= 6) {
      this.cellconSinceHancon -= 6;
      this.acrQueues[0].push([now, 1, this.hanconSupplied, null]);
    }
  }

  _fireSkuOrder(sk, now) {
    sk.onOrder += 1;
    this.invOrders.push([Math.round(now * 10) * 0.1, sk.idx]);
    if (sk.modeIdx === 0) {
      this.acrQueues[this.skuAcrSlot[sk.idx][0]].push([now, 0, sk.idx, null]);
    } else if (sk.modeIdx === 1) {
      this.agvPending[sk.corr].push([now, sk.idx]);
    } else {
      const tte = (sk.onHand / sk.usage) * this.taktS;
      const estSvc = this.ammMaxBatch * (this.ammWhLoadS + this.ammOpenLidS + this.ammCollectS + this.ammSupplyS) + sk.goS + this.ammSafetyS + (sk.delayTakts ?? 2.0) * this.taktS;
      const dl = Math.max(now, now + tte - estSvc);
      this.ammPending.push([dl, now, sk.idx]);
      this.push(dl, BDES_EV.AMM_DEADLINE, null);
      this.cellconSinceHancon += 1;
      if (this.cellconSinceHancon >= 6) {
        this.cellconSinceHancon -= 6;
        this.acrQueues[0].push([now, 1, this.hanconSupplied, null]);
      }
    }
  }

  _fireColdStartOrders() {
    if (this.initStockMode === 'steady') return;
    const buckets = this.activeUnits.map(u => this.skusByUnit[u]);
    const maxLen = Math.max(0, ...buckets.map(b => b.length));
    const interleaved = [];
    for (let i = 0; i < maxLen; i++) {
      for (const b of buckets) { if (i < b.length) interleaved.push(b[i]); }
    }
    while (true) {
      let fired = false;
      for (let i = 0; i < interleaved.length; i++) {
        const sk = interleaved[i];
        if (sk.onHand + sk.onOrder * sk.qtyBox <= sk.rop + 1e-9) { this._fireSkuOrder(sk, 0.0); fired = true; }
      }
      if (!fired) break;
    }
    this._tryDispatchAcr(0.0);
    this._tryDispatchCtu(0.0);
    this._assignAgvPending(0.0);
    this._tryDispatchAmm(0.0);
  }

  _recordLineStopInterval(unit, t0, t1, causeSidx) {
    if (t1 <= t0 + 1e-9) return;
    const c0 = Math.max(0.0, t0);
    const c1 = Math.min(this.horizonS, t1);
    if (c1 <= c0 + 1e-9) return;
    this.lineStopIntervals[unit].push([Math.round(c0 * 10), Math.round(c1 * 10), causeSidx]);
    const s0 = Math.min(this.nShifts - 1, Math.floor(c0 / this.shiftS));
    const s1 = Math.min(this.nShifts - 1, Math.floor((c1 - 1e-9) / this.shiftS));
    for (let sh = s0; sh <= s1; sh++) {
      const ov = Math.min(c1, (sh + 1) * this.shiftS) - Math.max(c0, sh * this.shiftS);
      if (ov > 1e-9) {
        this.lineStopSShift[unit][sh] += ov;
        if (sh === s0) this.lineStopCntShift[unit][sh] += 1;
      }
    }
  }

  _tryStartLineCycle(unit, now) {
    if (now >= this.horizonS - 1e-6) return;
    const missing = [];
    const list = this.skusByUnit[unit] || [];
    for (let i = 0; i < list.length; i++) {
      const sk = list[i];
      if (sk.onHand + 1e-9 < sk.usage) missing.push(sk);
    }
    if (missing.length) {
      const wasStopped = this.lineStopped[unit];
      this.lineStopped[unit] = true;
      if (!wasStopped) {
        this.lineStopStart[unit] = now;
        this.lineStopCause[unit] = missing[0].idx;
      }
      for (let i = 0; i < missing.length; i++) {
        const sk = missing[i];
        if (!this.lineBlockingSkus[unit].has(sk.idx)) {
          this.lineBlockingSkus[unit].set(sk.idx, now);
          if (this.firstStopS === null) {
            this.firstStopS = now;
            this.firstStopInfo = `${sk.mode}: ${sk.partNo} @ ${sk.unit} ${sk.std}`;
          }
          if (this.invStockouts.length < 5000) this.invStockouts.push([Math.round(now * 10) * 0.1, sk.idx]);
          if (this.stockoutLog.length < 50) this.stockoutLog.push({ t: Math.round(now * 10) * 0.1, mode: sk.mode, part_no: sk.partNo, unit: sk.unit, std: sk.std });
        }
        while (sk.onHand + sk.onOrder * sk.qtyBox <= ((sk.modeIdx === 2 && this.ammProactiveBatch && sk.ammPrecallParts > sk.rop) ? sk.ammPrecallParts : sk.rop) + 1e-9) this._fireSkuOrder(sk, now);
      }
      this._tryDispatchAcr(now);
      this._tryDispatchCtu(now);
      this._assignAgvPending(now);
      this._tryDispatchAmm(now);
      return;
    }
    if (this.lineStopped[unit] && this.lineStopStart[unit] !== null) {
      this._recordLineStopInterval(unit, this.lineStopStart[unit], now, this.lineStopCause[unit] ?? list[0].idx);
    }
    this.lineStopped[unit] = false;
    this.lineStopStart[unit] = null;
    this.lineStopCause[unit] = null;
    // Match Python simulator.py 1:1: consume 1 machine & trigger PULL orders at start of Takt cycle
    for (let i = 0; i < list.length; i++) {
      const sk = list[i];
      const prev = sk.onHand;
      sk.onHand = Math.max(0.0, sk.onHand - sk.usage);
      if (prev > 1e-9) {
        const bBef = Math.ceil(prev / sk.qtyBox - 1e-9);
        const bAft = Math.ceil(Math.max(0, sk.onHand) / sk.qtyBox - 1e-9);
        if (bAft < bBef) this.opSwaps.push([sk.modeIdx, Math.round(now * 10), this.stCodeOfSku[sk.idx]]);
      }
      while (sk.onHand + sk.onOrder * sk.qtyBox <= ((sk.modeIdx === 2 && this.ammProactiveBatch && sk.ammPrecallParts > sk.rop) ? sk.ammPrecallParts : sk.rop) + 1e-9) this._fireSkuOrder(sk, now);
    }
    this._tryDispatchAcr(now);
    this._tryDispatchCtu(now);
    this._assignAgvPending(now);
    this._tryDispatchAmm(now);
    const endT = now + this.taktS;
    if (endT <= this.horizonS + 1e-6) {
      this.push(endT, BDES_EV.LINE_END_CYCLE, unit);
    }
  }

  _handleLineEndCycle(unit, now) {
    const shIdx = Math.min(this.nShifts - 1, Math.max(0, Math.floor((now - 1e-6) / this.shiftS)));
    this.lineMachinesShift[unit][shIdx] += 1;
    this.lineMachinesTotal[unit] += 1;
    this._tryStartLineCycle(unit, now);
  }

  _handleTick(now, tickNo) {
    const shortUnits = new Set();
    for (let i = 0; i < this.nSkus; i++) {
      const sk = this.liveSkus[i];
      if (!this.activeUnitSet.has(sk.unit)) continue;
      const prev = sk.onHand;
      sk.onHand -= sk.usage;
      if (prev > 1e-9) {
        const bBef = Math.ceil(prev / sk.qtyBox - 1e-9);
        const bAft = Math.ceil(Math.max(0, sk.onHand) / sk.qtyBox - 1e-9);
        if (bAft < bBef) this.opSwaps.push([sk.modeIdx, Math.round(now * 10), this.stCodeOfSku[i]]);
      }
      if (sk.onHand < -1e-9) {
        shortUnits.add(sk.unit);
        sk.stockoutEvents += 1;
        if (now <= this.shiftS + 1e-6) this.day1Stops += 1; else this.day2to5Stops += 1;
        if (this.firstStopS === null) {
          this.firstStopS = now;
          this.firstStopInfo = `${sk.mode}: ${sk.partNo} @ ${sk.unit} ${sk.std}`;
        }
        if (this.invStockouts.length < 5000) this.invStockouts.push([Math.round(now * 10) * 0.1, i]);
        if (this.stockoutLog.length < 50) this.stockoutLog.push({ t: Math.round(now * 10) * 0.1, mode: sk.mode, part_no: sk.partNo, unit: sk.unit, std: sk.std });
        sk.onHand = 0.0;
      }
      while (sk.onHand + sk.onOrder * sk.qtyBox <= ((sk.modeIdx === 2 && this.ammProactiveBatch && sk.ammPrecallParts > sk.rop) ? sk.ammPrecallParts : sk.rop) + 1e-9) this._fireSkuOrder(sk, now);
    }
    const shIdx = Math.min(this.nShifts - 1, Math.max(0, Math.floor((now - 1e-6) / this.shiftS)));
    for (const u of this.activeUnits) {
      if (!shortUnits.has(u)) {
        this.lineMachinesShift[u][shIdx] += 1;
        this.lineMachinesTotal[u] += 1;
      }
    }
    if (tickNo <= this.machinesPerShift) { for (const su of shortUnits) this.day1Missed[su] += 1; }
    this._tryDispatchAcr(now);
    this._tryDispatchCtu(now);
    this._assignAgvPending(now);
    this._tryDispatchAmm(now);
    if (tickNo < this.totalTicks) this.push((tickNo + 1) * this.taktS, BDES_EV.TICK, tickNo + 1);
  }

  _processAmmSortedMats(matsRet) {
    if (!matsRet || !matsRet.length) return;
    let packedCnt = 0;
    for (let mi = 0; mi < matsRet.length; mi++) {
      const m = matsRet[mi] === 'S' ? 'S' : 'P';
      this.cellconEmptyBuf[m] += 1;
      if (this.cellconEmptyBuf[m] >= 6) {
        this.cellconEmptyBuf[m] -= 6;
        this.hanconSortedFull[m] += 1;
        packedCnt += 1;
      }
    }
    if (packedCnt === 0) {
      this.hanconBaffaRecycled += 1;
      this.hanconRackLevel = Math.min(this.hanconRackCap, this.hanconRackLevel + 1);
    } else if (packedCnt > 1) {
      this.hanconRackLevel = Math.max(0, this.hanconRackLevel - (packedCnt - 1));
      this.hanconRackMin = Math.min(this.hanconRackMin, this.hanconRackLevel);
    }
  }

  _handleAmmFree(now, pl) {
    const matsRet = Array.isArray(pl) ? (pl[1] || []) : [];
    this._processAmmSortedMats(matsRet);
    this._tryDispatchAmm(now);
  }

  _handleSkuDeliver(now, pl) {
    const [reqT, sidx, modeIdx, gVidx, batchNb = 1, stopRank = 1, tripCtx = null] = pl;
    const sk = this.liveSkus[sidx];
    if (this.firstDelivT[sidx] === null) this.firstDelivT[sidx] = now;
    sk.onHand += sk.qtyBox;
    sk.onOrder -= 1;
    if ((modeIdx === 0 || modeIdx === 1) && sk.inTransitDeliv > 0) sk.inTransitDeliv -= 1;
    const ltS = Math.max(0, now - reqT);
    this.leadTimes[modeIdx].push(ltS);
    if (this.leadTimesByLine[sk.unit]) this.leadTimesByLine[sk.unit][modeIdx].push(ltS);
    this.invDeliveries.push([Math.round(now * 10) * 0.1, sidx, gVidx, Math.round(sk.onHand * 100) * 0.01]);
    let prepS = 0, travelS = 0, blockS = 0, opS = 0;
    if (tripCtx && tripCtx.tracker) {
      const tr = tripCtx.tracker;
      if (modeIdx === 0) {
        travelS = Math.max(0, tr.busyS[0] - tripCtx.loaded0);
        blockS = Math.max(0, tr.busyS[2] - tripCtx.blk0);
        opS = this.ctuSwapS;
        prepS = Math.max(0, ltS - travelS - blockS - opS);
      } else if (modeIdx === 1) {
        const prevStops = Math.max(0, stopRank - 1);
        const utS = prevStops * this.agvUtTravelS;
        travelS = Math.max(0, (tr.busyS[0] - tripCtx.loaded0) + (tr.busyS[1] - tripCtx.empty0) - utS);
        blockS = Math.max(0, (tr.busyS[2] - tripCtx.blk0) + (tripCtx.legacyBatchWait || 0));
        opS = Math.max(0, (tr.busyS[3] - tripCtx.op0) + utS);
        prepS = Math.max(0, ltS - travelS - blockS - opS);
      } else {
        travelS = Math.max(0, tr.busyS[0] - tripCtx.loaded0);
        blockS = Math.max(0, tr.busyS[2] - tripCtx.blk0);
        opS = stopRank * (this.ammOpenLidS + this.ammCollectS + this.ammSupplyS);
        prepS = Math.max(0, ltS - travelS - blockS - opS);
      }
    }
    this.invDeliveriesDetail.push([
      Math.round(reqT * 10),
      Math.round(now * 10),
      sidx,
      gVidx,
      batchNb,
      stopRank,
      Number(prepS.toFixed(1)),
      Number(travelS.toFixed(1)),
      Number(blockS.toFixed(1)),
      Number(opS.toFixed(1)),
    ]);
    const scI = this.stCodeOfSku[sidx];
    if (modeIdx === 0) {
      this.vSwaps.push([0, Math.round(Math.max(0, now - this.ctuSwapS) * 10), Math.round(now * 10), scI, gVidx]);
    } else if (modeIdx === 1) {
      this.vSwaps.push([1, Math.round(Math.max(0, now - this.agvXyzDwellS) * 10), Math.round(now * 10), scI, gVidx]);
      this.vSwaps.push([2, Math.round((now + this.agvUtTravelS) * 10), Math.round((now + this.agvUtTravelS + this.agvXyzDwellS) * 10), scI, gVidx]);
    } else {
      const tMid = Math.max(0, now - this.ammSupplyS), tBeg = Math.max(0, tMid - this.ammCollectS);
      this.vSwaps.push([3, Math.round(tBeg * 10), Math.round(tMid * 10), scI, gVidx]);
      this.vSwaps.push([4, Math.round(tMid * 10), Math.round(now * 10), scI, gVidx]);
    }
    if (this.lineWaitOnStockout && this.lineStopped[sk.unit]) {
      const blkMap = this.lineBlockingSkus[sk.unit];
      if (blkMap.has(sidx) && sk.onHand + 1e-9 >= sk.usage) {
        const t0 = blkMap.get(sidx);
        blkMap.delete(sidx);
        const dur = Math.max(0.0, now - t0);
        const missed = Math.max(1, Math.ceil(dur / this.taktS - 1e-9));
        sk.stockoutEvents += missed;
        if (t0 <= this.shiftS + 1e-6) this.day1Stops += missed; else this.day2to5Stops += missed;
      }
      if (blkMap.size === 0) {
        if (this.lineStopStart[sk.unit] !== null) {
          this._recordLineStopInterval(sk.unit, this.lineStopStart[sk.unit], now, this.lineStopCause[sk.unit] ?? sidx);
        }
        this.lineStopped[sk.unit] = false;
        this.lineStopStart[sk.unit] = null;
        this.lineStopCause[sk.unit] = null;
        this._tryStartLineCycle(sk.unit, now);
      }
    }
  }

  _runEventLoop() {
    const onCtuHeadReady = t => this._tryDispatchCtu(t);
    const onAgvHeadReady = t => this._assignAgvPending(t);
    const onAmmHeadReady = t => this._tryDispatchAmm(t);
    while (this.pq.length) {
      const ev = this.pq.pop();
      const now = ev[0], kind = ev[2], pl = ev[3];
      if (now > this.horizonS + 1e-6) break;

      if (kind === BDES_EV.MOVER_ARRIVE) {
        const [m, pCid, cCid, sIdx] = pl;
        m.currCell = cCid; m.stepIdx = sIdx; m.dwellIdx = 0;
        this._releaseCell(pCid, m, now);
        if (this.ctuDepot.bayToRc.has(pCid)) this.ctuDepot.onBayReleased(pCid, m.tracker.vid, now, BDES_EV.CTU_DEPOT_ARRIVED);
        else if (this.agvDepot.bayToRc.has(pCid)) this.agvDepot.onBayReleased(pCid, m.tracker.vid, now, BDES_EV.AGV_DEPOT_ARRIVED);
        else if (this.ammDepot.bayToRc.has(pCid)) this.ammDepot.onBayReleased(pCid, m.tracker.vid, now, BDES_EV.AMM_DEPOT_ARRIVED);
        const onArr = m.steps[sIdx].onArrive;
        if (onArr) this.push(now, onArr[0], onArr[1]);
        this._runDwellOrAdvance(m, now);
      } else if (kind === BDES_EV.MOVER_DWELL) {
        this._runDwellOrAdvance(pl, now);
      } else if (kind === BDES_EV.START_DELAYED) {
        this._startMover(pl[0], pl[1], now, pl[2]);
      } else if (kind === BDES_EV.ACR_AISLE_EXIT) {
        const [blkEx, laneEx] = pl;
        if (this.acrAisleLock[blkEx][laneEx] > 0) this.acrAisleLock[blkEx][laneEx] -= 1;
        this._tryDispatchAcr(now);
      } else if (kind === BDES_EV.INBOUND_PICKED) {
        if (pl !== null && pl < this.convItems.length) this.convItems[pl][3] = Math.round(now * 10);
      } else if (kind === BDES_EV.TICK) {
        this._handleTick(now, pl);
      } else if (kind === BDES_EV.LINE_END_CYCLE) {
        this._handleLineEndCycle(pl, now);
      } else if (kind === BDES_EV.INBOUND_ARR) {
        const [blkIn, idxIn] = pl;
        const inKind = blkIn === 1 ? 2 : 3;
        const inCidx = this.convItems.length;
        this.convItems.push([inKind, Math.round(Math.max(0, now - 97) * 10), Math.round(now * 10), Math.round((this.horizonS + 60) * 10), idxIn]);
        this.acrQueues[blkIn].push([now, 2, idxIn, inCidx]);
        this._tryDispatchAcr(now);
      } else if (kind === BDES_EV.INBOUND_DONE || kind === BDES_EV.ACR_RETURNED) {
        const vAcr = this.acrs[pl];
        if (vAcr && vAcr._tripStartT !== null) {
          vAcr.cycleTimesS.push(Math.max(0, now - vAcr._tripStartT));
          vAcr._tripStartT = null;
        }
        this._tryDispatchAcr(now);
      } else if (kind === BDES_EV.ACR_CONV_DROP) {
        const [visBlk, reqT, jobType, sidx] = pl;
        const outKind = jobType === 1 ? 5 : (visBlk === 1 ? 0 : 1);
        const outCidx = this.convItems.length;
        const readyT = now + this.convTotalS;
        this.convItems.push([outKind, Math.round(now * 10), Math.round(readyT * 10), Math.round((this.horizonS + 60) * 10), sidx]);
        if (jobType === 1) {
          this.push(readyT, BDES_EV.CONV_READY, [reqT, jobType, sidx, outCidx, readyT]);
        } else {
          const preLead = Math.min(this.convTotalS, CTU_CONVEYOR_PRECALL_S_JS);
          this.push(readyT - preLead, BDES_EV.CONV_READY, [reqT, jobType, sidx, outCidx, readyT]);
        }
      } else if (kind === BDES_EV.CONV_READY) {
        if (pl[1] === 1) {
          // HAN-CON flows directly down AMS East conveyor into CELL-入庫 & HAN_C棚 (no CTU)
          const outCidx = pl[3];
          if (outCidx !== null && outCidx < this.convItems.length) this.convItems[outCidx][3] = Math.round(now * 10);
          if (this.convOutCount > 0) this.convOutCount -= 1;
          this._wakeConvOutWaiter(now);
          this.push(now, BDES_EV.HANCON_DELIV, null);
        } else {
          this.ctuReady.push([now, pl[0], pl[1], pl[2], pl[3], pl[4]]);
          this._tryDispatchCtu(now);
        }
      } else if (kind === BDES_EV.CONV_PICKED) {
        if (pl !== null && pl < this.convItems.length) this.convItems[pl][3] = Math.round(now * 10);
        if (this.convOutCount > 0) this.convOutCount -= 1;
        this._wakeConvOutWaiter(now);
      } else if (kind === BDES_EV.PT32_DROP) {
        this.convItems.push([4, Math.round(Math.max(0, now - this.ctuEmptyDropS) * 10), Math.round(now * 10), Math.round((now + 45) * 10), pl]);
      } else if (kind === BDES_EV.CTU_DEPOT_ENTER) {
        const vCtu = this.ctus[pl];
        if (vCtu && vCtu._tripStartT !== null) {
          const cycS = Math.max(0, now - vCtu._tripStartT);
          vCtu.cycleTimesS.push(cycS);
          this.cycleTimes[0].push(cycS);
          vCtu._tripStartT = null;
        }
        this.ctuDepot.beginReturnEntry(pl, now, BDES_EV.CTU_DEPOT_ARRIVED);
      } else if (kind === BDES_EV.CTU_DEPOT_ARRIVED) {
        this.ctuDepot.onStepArrived(pl[0], pl[1], pl[2], now, BDES_EV.CTU_DEPOT_ARRIVED, onCtuHeadReady);
      } else if (kind === BDES_EV.CTU_FREE) {
        this._tryDispatchCtu(now);
      } else if (kind === BDES_EV.HANCON_DELIV) {
        this.hanconSupplied += 1;
        this.hanconRackLevel = Math.min(this.hanconRackCap, this.hanconRackLevel + 1);
      } else if (kind === BDES_EV.AGV_DEPART) {
        this._executeAgvTrip(now, pl);
      } else if (kind === BDES_EV.AGV_DEPOT_ENTER) {
        const vAgv = this.agvs[pl];
        if (vAgv && vAgv._tripStartT !== null) {
          const cycS = Math.max(0, now - vAgv._tripStartT);
          vAgv.cycleTimesS.push(cycS);
          this.cycleTimes[1].push(cycS);
          vAgv._tripStartT = null;
        }
        this.agvDepot.beginReturnEntry(pl, now, BDES_EV.AGV_DEPOT_ARRIVED);
      } else if (kind === BDES_EV.AGV_DEPOT_ARRIVED) {
        this.agvDepot.onStepArrived(pl[0], pl[1], pl[2], now, BDES_EV.AGV_DEPOT_ARRIVED, onAgvHeadReady);
      } else if (kind === BDES_EV.AGV_FREE) {
        this._assignAgvPending(now);
      } else if (kind === BDES_EV.AMM_DEADLINE) {
        this._tryDispatchAmm(now);
      } else if (kind === BDES_EV.AMM_SORTER_SORTED) {
        this._processAmmSortedMats(pl);
      } else if (kind === BDES_EV.AMM_DEPOT_ENTER) {
        const ammVid = Array.isArray(pl) ? pl[0] : pl;
        const matsRet = Array.isArray(pl) ? (pl[1] || []) : [];
        const vAmm = this.amms[ammVid];
        if (vAmm && vAmm._tripStartT !== null) {
          const cycS = Math.max(0, now - vAmm._tripStartT);
          vAmm.cycleTimesS.push(cycS);
          this.cycleTimes[2].push(cycS);
          vAmm._tripStartT = null;
        }
        this._processAmmSortedMats(matsRet);
        this.ammDepot.beginReturnEntry(ammVid, now, BDES_EV.AMM_DEPOT_ARRIVED);
      } else if (kind === BDES_EV.AMM_DEPOT_ARRIVED) {
        this.ammDepot.onStepArrived(pl[0], pl[1], pl[2], now, BDES_EV.AMM_DEPOT_ARRIVED, onAmmHeadReady);
      } else if (kind === BDES_EV.AMM_FREE) {
        this._handleAmmFree(now, pl);
      } else if (kind === BDES_EV.DAY_MORNING_PRESTAGE) {
        for (const [sidxP, preB] of this.morningPrestageMap.entries()) {
          const skP = this.liveSkus[sidxP];
          if (!this.activeUnitSet.has(skP.unit)) continue;
          const targetEff = skP.rop + (preB + 1) * skP.qtyBox;
          const curEff = skP.onHand + skP.onOrder * skP.qtyBox;
          if (curEff < targetEff) {
            skP.onHand += (targetEff - curEff);
            this.invPrestages.push([Math.round(now * 10) * 0.1, sidxP, Math.round(skP.onHand * 100) * 0.01]);
          }
        }
      } else if (kind === BDES_EV.SKU_DELIVER) {
        this._handleSkuDeliver(now, pl);
      }
    }
  }

  _finalizeOutput() {
    if (this.lineWaitOnStockout) {
      for (const u of this.activeUnits) {
        if (this.lineStopped[u]) {
          for (const [sidxR, t0] of this.lineBlockingSkus[u].entries()) {
            const skR = this.liveSkus[sidxR];
            const dur = Math.max(0.0, this.horizonS - t0);
            const missed = Math.max(1, Math.ceil(dur / this.taktS - 1e-9));
            skR.stockoutEvents += missed;
            if (t0 <= this.shiftS + 1e-6) this.day1Stops += missed; else this.day2to5Stops += missed;
          }
          this.lineBlockingSkus[u].clear();
          if (this.lineStopStart[u] !== null) {
            this._recordLineStopInterval(u, this.lineStopStart[u], this.horizonS, this.lineStopCause[u] ?? this.skusByUnit[u][0].idx);
          }
          this.lineStopped[u] = false;
        }
        this.day1Missed[u] = Math.max(0, this.machinesPerShift - this.lineMachinesShift[u][0]);
      }
    }
    // Flush trailing blocked states up to horizonS
    for (const [wm, waitSince] of this.convOutWaiters) {
      if (waitSince < this.horizonS && wm.currCell >= 0) {
        const wc = this.net.cells[wm.currCell];
        const wd = wm.steps[wm.stepIdx].dwells[wm.dwellIdx];
        wm.tracker.addInterval(waitSince, this.horizonS, 2, this.horizonS, [[wc.x, wc.z]], wd[2], wd[3], 'Outbound conveyor full', 'CONV_OUT_FULL');
      }
    }
    for (const m of this.activeMovers) {
      if (m.blockedSince !== null && m.blockedSince < this.horizonS) {
        m.tracker.addInterval(m.blockedSince, this.horizonS, 2, this.horizonS, [m.blockedPos], m.blockedFull, m.blockedEmpty, `${m.blockedCause} wait`, m.blockedCause);
      }
    }
    for (const st of this.agvStaging) {
      if (!this.agvInstantBatch && st.loaderFree < this.horizonS) {
        this.agvs[st.vid].addInterval(st.loaderFree, this.horizonS, 2, this.horizonS, [st.bayXy], st.items.length, 0, 'Wait batch cutoff', 'AGV_BATCH_WAIT');
      }
    }

    // Finalize vehicles, utilization, per-vehicle stats, doorway & blocking summary
    const fleetGroups = { ACR: this.acrs, CTU: this.ctus, AGV: this.agvs, AMM: this.amms };
    const utilPct = {};
    const statesPct = {};
    const vehTraces = [];
    const vehicleStats = [];
    for (const fn of FLEETS) {
      const flist = fleetGroups[fn];
      const totals = [0, 0, 0, 0, 0, 0];
      for (const v of flist) {
        const act = v.finalizeIdle(this.horizonS);
        for (let s = 0; s < 6; s++) totals[s] += v.busyS[s];
        const vPct = {};
        for (let s = 0; s < 6; s++) vPct[STATES[s]] = Number(((v.busyS[s] / this.horizonS) * 100).toFixed(1));
        const actUtil = Number(((act / this.horizonS) * 100).toFixed(1));
        vehTraces.push({ id: v.vid, fleet: v.fleet, home: v.home, pct: vPct, util: actUtil, segs: v.exportedSegs() });
        const trips = v.trips;
        const cArr = v.cycleTimesS.slice().sort((a, b) => a - b);
        let cAvg = 0, cP95 = 0, cMax = 0;
        if (cArr.length) {
          let cSum = 0;
          for (let ci = 0; ci < cArr.length; ci++) cSum += cArr[ci];
          cAvg = (cSum / cArr.length) / 60.0;
          cP95 = cArr[Math.min(cArr.length - 1, Math.floor((cArr.length - 1) * 0.95))] / 60.0;
          cMax = cArr[cArr.length - 1] / 60.0;
        } else if (trips > 0) {
          cAvg = (act / trips) / 60.0;
          cP95 = cAvg;
          cMax = cAvg;
        }
        const tripDenomMin = trips > 0 ? (trips * 60.0) : 1.0;
        vehicleStats.push({
          id: v.vid,
          fleet: v.fleet,
          trips_day: Number((trips / this.nShifts).toFixed(2)),
          boxes_day: Number((v.boxes / this.nShifts).toFixed(2)),
          avg_batch: trips > 0 ? Number((v.boxes / trips).toFixed(2)) : 0,
          cycle_avg_min: Number(cAvg.toFixed(2)),
          cycle_p95_min: Number(cP95.toFixed(2)),
          cycle_max_min: Number(cMax.toFixed(2)),
          loaded_min: trips > 0 ? Number((v.busyS[0] / tripDenomMin).toFixed(2)) : 0,
          empty_min: trips > 0 ? Number((v.busyS[1] / tripDenomMin).toFixed(2)) : 0,
          block_min: trips > 0 ? Number((v.busyS[2] / tripDenomMin).toFixed(2)) : 0,
          op_min: trips > 0 ? Number((v.busyS[3] / tripDenomMin).toFixed(2)) : 0,
          charge_min: trips > 0 ? Number((v.busyS[4] / tripDenomMin).toFixed(2)) : 0,
          active_util_pct: actUtil,
        });
      }
      const denom = flist.length * this.horizonS;
      const fObj = {};
      for (let s = 0; s < 6; s++) fObj[STATES[s]] = Number(((totals[s] / denom) * 100).toFixed(2));
      statesPct[fn] = fObj;
      utilPct[fn] = Number((100.0 - fObj.Idle).toFixed(1));
    }

    const cOut = this.net.cells[this.net.byName.SHUTTER_OUT_DOOR];
    const cRet = this.net.cells[this.net.byName.SHUTTER_RET_DOOR];
    const doorH = Number((((cOut.passages + cRet.passages) / (this.horizonS / 3600.0))).toFixed(1));
    const dTimes = cOut.passageTimes.concat(cRet.passageTimes).sort((a, b) => a - b);
    let doorPeak = 0, dLeft = 0;
    for (let r = 0; r < dTimes.length; r++) {
      while (dTimes[r] - dTimes[dLeft] > 3600.0) dLeft++;
      if (r - dLeft + 1 > doorPeak) doorPeak = r - dLeft + 1;
    }

    const blkSummary = summarizeBlockingJS(fleetGroups, this.net.allCauses, this.horizonS, this.nShifts);
    const lineReadyS = {};
    let allReadyS = 0;
    for (const u of UNITS_ORDER_JS) {
      if (this.initStockMode === 'zero') {
        let mx = 0;
        for (const sk of this.skusByUnit[u]) {
          const dt = this.firstDelivT[sk.idx] !== null ? this.firstDelivT[sk.idx] : this.shiftS;
          if (dt > mx) mx = dt;
        }
        lineReadyS[u] = Number(mx.toFixed(1));
        if (mx > allReadyS) allReadyS = mx;
      } else {
        lineReadyS[u] = 0.0;
      }
    }
    let stopsTotal = 0, shortSkusCnt = 0;
    for (let i = 0; i < this.nSkus; i++) {
      stopsTotal += this.liveSkus[i].stockoutEvents;
      if (this.liveSkus[i].stockoutEvents > 0) shortSkusCnt += 1;
    }
    const lineStopsOut = {};
    const lineProdTrace = {};
    const lineProdSummary = {};
    for (const u of UNITS_ORDER_JS) {
      const isAct = this.activeUnitSet.has(u);
      if (isAct) {
        lineStopsOut[u] = this.lineStopIntervals[u];
        lineProdTrace[u] = {
          plan_day: this.machinesPerShift,
          actual_per_shift: this.lineMachinesShift[u].slice(),
          stoptime_s_per_shift: this.lineStopSShift[u].map(x => Number(x.toFixed(1))),
          stop_events_per_shift: this.lineStopCntShift[u].slice(),
        };
      }
      const totM = isAct ? this.lineMachinesTotal[u] : 0;
      const totS = isAct ? this.lineStopSShift[u].reduce((a, b) => a + b, 0) : 0;
      lineProdSummary[u] = {
        active: isAct,
        plan_day: isAct ? this.machinesPerShift : 0,
        actual_day_mean: isAct ? Number((totM / this.nShifts).toFixed(2)) : 0,
        actual_5d_mean: isAct ? totM : 0,
        stoptime_min_day_mean: isAct ? Number(((totS / this.nShifts) / 60).toFixed(2)) : 0,
      };
    }
    const elapsedS = Number(((performance.now() - this.tStartMs) / 1000).toFixed(2));
    const totalVeh = this.nAcr + this.nCtu + this.nAgv + this.nAmm;
    const scopeTag = this.fuserOnly ? '1 line FUSER · ' : '';
    const trace = {
      _unpacked: true,
      label: `Tùy chỉnh (${scopeTag}${totalVeh} xe: ${this.nAcr} ACR · ${this.nCtu} CTU · ${this.nAgv} AGV · ${this.nAmm} AMM)`,
      horizon_s: this.horizonS,
      n_shifts: this.nShifts,
      shift_s: this.shiftS,
      machines_per_shift: this.machinesPerShift,
      takt_s: this.taktS,
      init_stock_mode: this.initStockMode,
      rack_policy: this.rackPolicy,
      pull_trigger_mode: this.pullTriggerMode,
      active_units: this.activeUnits.slice(),
      fuser_only: this.fuserOnly,
      line_wait_on_stockout: this.lineWaitOnStockout,
      line_stops: lineStopsOut,
      line_production: lineProdTrace,
      formula_params: {
        ctu_avail: this.ctuAvail,
        conv_s: this.convTotalS,
        amm_max_batch: this.ammMaxBatch,
        agv_batch_win_s: this.agvSinglePrepS,
        agv_lookahead_takts: this.agvLookaheadTakts,
        agv_different_process_only: this.agvDiffProcOnly,
        amm_proactive_batch: this.ammProactiveBatch,
        ctu_speed_m_per_min: this.ctuSpeedMPerMin,
        speed_m_per_min: this.speedMPerMin,
        agv_instant_batch: this.agvInstantBatch,
        fault_sku_delay_takts: Array.from(this.faultDelayMap.entries()),
      },
      startup: {
        line_ready_s: lineReadyS,
        all_lines_ready_s: Number(allReadyS.toFixed(1)),
        day1_missed_machines: this.day1Missed,
        day1_stops: this.day1Stops,
        day2to5_stops: this.day2to5Stops,
        short_skus_cnt: shortSkusCnt,
      },
      pre_dispatches_per_day: 0,
      fleet_counts: { ACR: this.nAcr, CTU: this.nCtu, AGV: this.nAgv, AMM: this.nAmm },
      first_stop_s: this.firstStopS !== null ? Number(this.firstStopS.toFixed(1)) : null,
      first_stop_info: this.firstStopInfo,
      stockouts: this.stockoutLog,
      door_passages_h: doorH,
      door_peak_h: doorPeak,
      blocked_summary: blkSummary,
      vehicles: vehTraces,
      vehicle_stats: vehicleStats,
      inv: {
        sku_cfg: this.invSkuCfg,
        orders: this.invOrders,
        dispatches: this.invDispatches,
        deliveries: this.invDeliveries,
        deliveries_detail: this.invDeliveriesDetail,
        prestages: this.invPrestages,
        stockouts: this.invStockouts,
      },
      conv_items: this.convItems,
      v_swaps: this.vSwaps,
      op_swaps: this.opSwaps,
    };
    const calcDistMin = (arr, cycArr = null) => {
      const out = { lead_avg_min: 0, lead_p50_min: 0, lead_p95_min: 0, lead_max_min: 0, n: 0 };
      if (arr && arr.length) {
        const s = arr.slice().sort((a, b) => a - b);
        let sum = 0;
        for (let i = 0; i < s.length; i++) sum += s[i];
        const q = p => s[Math.min(s.length - 1, Math.floor((s.length - 1) * p))];
        out.lead_avg_min = Number(((sum / s.length) / 60).toFixed(2));
        out.lead_p50_min = Number((q(0.50) / 60).toFixed(2));
        out.lead_p95_min = Number((q(0.95) / 60).toFixed(2));
        out.lead_max_min = Number((s[s.length - 1] / 60).toFixed(2));
        out.n = s.length;
      }
      if (cycArr) {
        if (cycArr.length) {
          const cs = cycArr.slice().sort((a, b) => a - b);
          let csum = 0;
          for (let i = 0; i < cs.length; i++) csum += cs[i];
          const cq = p => cs[Math.min(cs.length - 1, Math.floor((cs.length - 1) * p))];
          out.cycle_avg_min = Number(((csum / cs.length) / 60).toFixed(2));
          out.cycle_p95_min = Number((cq(0.95) / 60).toFixed(2));
          out.cycle_max_min = Number((cs[cs.length - 1] / 60).toFixed(2));
        } else {
          out.cycle_avg_min = 0;
          out.cycle_p95_min = 0;
          out.cycle_max_min = 0;
        }
      }
      return out;
    };
    const deliveryTimeMin = {
      CTU: calcDistMin(this.leadTimes[0], this.cycleTimes[0]),
      AGV: calcDistMin(this.leadTimes[1], this.cycleTimes[1]),
      AMM: calcDistMin(this.leadTimes[2], this.cycleTimes[2]),
    };
    const deliveryTimeByLineMin = {};
    for (const u of UNITS_ORDER_JS) {
      deliveryTimeByLineMin[u] = {
        CTU: calcDistMin(this.leadTimesByLine[u][0]),
        AGV: calcDistMin(this.leadTimesByLine[u][1]),
        AMM: calcDistMin(this.leadTimesByLine[u][2]),
      };
    }
    const summary = {
      fleet: { ACR: this.nAcr, CTU: this.nCtu, AGV: this.nAgv, AMM: this.nAmm },
      total_vehicles: totalVeh,
      agv_capex_usd: this.nAgv * 8857,
      util_pct: utilPct,
      states_pct: statesPct,
      stops: { mean_total: stopsTotal, seeds_with_stop: stopsTotal > 0 ? 1 : 0, n_seeds: 1 },
      delivery_time_min: deliveryTimeMin,
      delivery_time_by_line_min: deliveryTimeByLineMin,
      vehicle_stats: vehicleStats,
      line_production: lineProdSummary,
      doorway: { passages_per_h: doorH, peak_passages_per_h: doorPeak },
      aux: {
        hancon_supplied_per_shift: Number((this.hanconSupplied / this.nShifts).toFixed(2)),
        hancon_rack_min_boxes: this.hanconRackMin,
        hancon_baffa_recycled_per_shift: Number((this.hanconBaffaRecycled / this.nShifts).toFixed(2)),
        hancon_sorted_p_per_shift: Number((this.hanconSortedFull.P / this.nShifts).toFixed(2)),
        hancon_sorted_s_per_shift: Number((this.hanconSortedFull.S / this.nShifts).toFixed(2)),
      },
    };
    return { elapsed_s: elapsedS, summary, trace };
  }

  run() {
    this._fireColdStartOrders();
    if (this.lineWaitOnStockout) {
      for (const u of this.activeUnits) this._tryStartLineCycle(u, 0.0);
    } else {
      this.push(this.taktS, BDES_EV.TICK, 1);
    }
    if (this.morningPrestageMap.size > 0) {
      for (let sh = 1; sh < this.nShifts; sh++) {
        const tPre = sh * this.shiftS - 0.001;
        if (tPre > 0 && tPre < this.horizonS) this.push(tPre, BDES_EV.DAY_MORNING_PRESTAGE, sh);
      }
    }
    this._runEventLoop();
    return this._finalizeOutput();
  }
}

function runBrowserDES(cfg) {
  return new BrowserDesSim(cfg).run();
}

