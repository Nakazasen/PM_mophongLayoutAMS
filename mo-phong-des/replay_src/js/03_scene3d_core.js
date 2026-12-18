// ---------------------------------------------------------------------------
// Three.js 3D Workshop Scene (17 1:1 GLBs + InstancedMesh 80-station living factory)
// ---------------------------------------------------------------------------
let threeOk = false;
let need3dRender = true;
let scene, camera, renderer, controls, vehicleLayer, beamLayer3d;
const templates3d = {};
const vehicleMeshes = {};
const stationMeshes3d = {}; // stKey -> { mesh, mat, st, rackZ }
const stationList3d = [];
const stationByCode = {};
const stationPickList3d = [];
const stationByKey = {};
let instStdRack = null, instWorkbench = null, instGiaOri = null, instOperator = null;
let instRear1T = null, instRear2T = null, instRear3T = null, instAuxRack = null, instKitBridge = null, instKitStub = null, instKitGantry = null;
let instWoodBridge = null;
let auxRackBaseCount = 0;
let poolOriFull = null, poolOriRack = null, poolOriIn = null, poolOriEmpty = null, poolAgvBlue = null, poolGreenTote = null, poolCarton = null, poolCellcon = null, poolKitTray = null, poolKitCradle = null, poolKitCw = null, poolWipUnit = null;
const kitFlowByUnit = {};
const kitGantryByUnit = {};
const woodBridgeSpecs = [];
const lineGroups3d = {};
const kanbanBoards3d = {};
let activeUnitsSet3d = new Set(['FUSER', 'CONVEYING ASSY', 'DLP', 'IMAGE']);
let isFuserOnlyMode = false;
let currentRackPolicy3d = 'flexible';
let tracks4LineGroup3d = null;
let tracksFuserGroup3d = null;
let showKanbanHud = true;
let animCellInCarriage = null, animCellInRobot = null, animSorterRobot = null, animHanCEastLift = null, animHanCWestLift = null, animHanCSlideBox = null;
const animCellconLifts = [];
const gateBeaconMats = [];
const _tmpMat = typeof THREE !== 'undefined' ? new THREE.Matrix4() : null;
const _tmpMat2 = typeof THREE !== 'undefined' ? new THREE.Matrix4() : null;
const _tmpPos = typeof THREE !== 'undefined' ? new THREE.Vector3() : null;
const _tmpQuat = typeof THREE !== 'undefined' ? new THREE.Quaternion() : null;
const _tmpScale = typeof THREE !== 'undefined' ? new THREE.Vector3(1, 1, 1) : null;
const _tmpEuler = typeof THREE !== 'undefined' ? new THREE.Euler(0, 0, 0, 'YXZ') : null;

function createInstancedAsset(templateGroup, maxCount, skipCargo = false) {
  templateGroup.updateMatrixWorld(true);
  const parts = [];
  function walk(node) {
    if (skipCargo && node.name && (node.name.startsWith('cargo_slot') || node.name === 'cargo_active' || node.name === 'cargo_held')) {
      return;
    }
    if (node.isMesh && node.geometry && node.material) {
      const im = new THREE.InstancedMesh(node.geometry, node.material, maxCount);
      im.count = 0;
      im.frustumCulled = false;
      scene.add(im);
      parts.push({ im, local: node.matrixWorld.clone() });
    }
    for (const ch of node.children) walk(ch);
  }
  walk(templateGroup);
  return {
    parts,
    maxCount,
    count: 0,
    reset() { this.count = 0; },
    push(x, y, z, yaw = 0, sx = 1, sy = 1, sz = 1) {
      if (this.count >= this.maxCount) return;
      _tmpPos.set(x, y, z);
      _tmpEuler.set(0, yaw, 0);
      _tmpQuat.setFromEuler(_tmpEuler);
      _tmpScale.set(sx, sy, sz);
      _tmpMat.compose(_tmpPos, _tmpQuat, _tmpScale);
      const idx = this.count++;
      for (let i = 0; i < parts.length; i++) {
        _tmpMat2.multiplyMatrices(_tmpMat, parts[i].local);
        parts[i].im.setMatrixAt(idx, _tmpMat2);
      }
    },
    pushTilt(x, y, z, yaw = 0, pitch = 0, sx = 1, sy = 1, sz = 1) {
      if (this.count >= this.maxCount) return;
      _tmpPos.set(x, y, z);
      _tmpEuler.set(pitch, yaw, 0, 'YXZ');
      _tmpQuat.setFromEuler(_tmpEuler);
      _tmpScale.set(sx, sy, sz);
      _tmpMat.compose(_tmpPos, _tmpQuat, _tmpScale);
      const idx = this.count++;
      for (let i = 0; i < parts.length; i++) {
        _tmpMat2.multiplyMatrices(_tmpMat, parts[i].local);
        parts[i].im.setMatrixAt(idx, _tmpMat2);
      }
    },
    setAt(idx, x, y, z, yaw = 0, sx = 1, sy = 1, sz = 1) {
      if (idx >= this.maxCount) return;
      _tmpPos.set(x, y, z);
      _tmpEuler.set(0, yaw, 0);
      _tmpQuat.setFromEuler(_tmpEuler);
      _tmpScale.set(sx, sy, sz);
      _tmpMat.compose(_tmpPos, _tmpQuat, _tmpScale);
      for (let i = 0; i < parts.length; i++) {
        _tmpMat2.multiplyMatrices(_tmpMat, parts[i].local);
        parts[i].im.setMatrixAt(idx, _tmpMat2);
      }
    },
    commit(explicitCount = null) {
      const c = explicitCount !== null ? explicitCount : this.count;
      for (let i = 0; i < parts.length; i++) {
        parts[i].im.count = c;
        parts[i].im.instanceMatrix.needsUpdate = true;
      }
    },
  };
}
const projLabels3d = []; // { el, pos: Vector3, getText, clsName, tier, w, h, dimsDirty }
const alertLabels3d = []; // pooled dynamic alert pills
const mateconPickList3d = []; // raycast targets for the 2 Matecon PCs (ACR left, CTU right)
const chargerGroups3d = []; // DAIHEN D-Broad wireless charger 3D groups (ACR/CTU/AMM/AGV)
let activeMateconId = null;
let selectedStationHighlight3d = null;
let selectedSkuHighlight3d = null;
let selectedSkuPin3d = null;
let stationPopOpen = false;
let stationPopFilter = 'all'; // 'all' | 'thresh' | 'CTU' | 'AGV' | 'AMM'
let stationPopChartOpen = true;
let stationPopLastKey = null;
let lastPopDomMs = 0;
let lastEvalMap = null;
const beamPool3d = []; // pre-allocated reusable THREE.Line pool (zero per-frame GPU alloc/dispose)
const BEAM_POOL_SIZE = 10;
const BEAM_SEG_PTS = 19;
const labels3dLayer = document.getElementById('labels-3d');
let labels3dLeadersSvg = null;
let showAlertLabels3d = true;
let cleanViewMode = false;
let activeCleanCam = null;
let camAnim = null;
const CLEAN_CAM_PRESETS = {
  clean_kho:      { pos: [-52.6, 20.2, 40.0], target: [-70.8, 1.0, 6.5] },
  clean_line:     { pos: [58.2, 9.8, 2.2],    target: [45.8, 0.9, -9.2] },
  clean_overview: { pos: [52.5, 66.9, 64.3],  target: [16.6, 0.5, 1.2] },
};
// 1st-person (FPV front-nose) & 3rd-person (Chase gimbal) camera rigs calibrated to exact manifest.json GLB bounds
const VEH_CAM_RIGS = {
  ACR: {
    fpv:   { fwd: 0.68, y: 1.55, look: 9.0, lookY: 1.25 },
    chase: { back: 5.8, y: 3.60, side: 1.05, lookFwd: 1.0, lookY: 1.25 },
  },
  CTU: {
    fpv:   { fwd: 0.68, y: 1.22, look: 9.5, lookY: 0.96 },
    chase: { back: 4.8, y: 2.65, side: 0.85, lookFwd: 1.1, lookY: 0.85 },
  },
  AGV: {
    fpv:   { fwd: 0.88, y: 1.45, look: 9.5, lookY: 1.12 },
    chase: { back: 5.4, y: 3.05, side: 0.90, lookFwd: 1.1, lookY: 1.05 },
  },
  AMM: {
    fpv:   { fwd: 0.78, y: 1.38, look: 9.5, lookY: 1.08 },
    chase: { back: 4.9, y: 2.75, side: 0.85, lookFwd: 1.1, lookY: 0.95 },
  },
};
const DEFAULT_CAM_FOV = 42;
const FPV_CAM_FOV = 58;
const followCam = {
  active: false,
  fleet: 'CTU',
  vehId: null,
  pov: '3rd', // '3rd' | '1st'
  chaseAutoAlign: true,
  smoothYaw: 0,
  smoothX: 0,
  smoothZ: 0,
  prevX: null,
  prevZ: null,
  initialized: false,
  fpvLookOffset: 0,
  fpvDragging: false,
  fpvLastClientX: 0,
};
// 8-scene cinematic Video Tour matching AMS_FUSERライン動画.mp4 continuous flow (126 s total)
const VIDEO_TOUR_SCENES = [
  { t0: 0,   t1: 10,  speed: 2, kind: 'pan',        p0: [-52.0,  8.2, -11.5], g0: [-61.8, 1.0,  -5.5], p1: [-55.0,  7.6,  -8.5], g1: [-61.8, 1.0,  -5.5] },
  { t0: 10,  t1: 24,  speed: 2, kind: 'pan',        p0: [-61.5,  9.8,  11.5], g0: [-72.0, 1.4,   2.5], p1: [-62.0,  8.2,  -4.0], g1: [-73.5, 1.4,  -7.5] },
  { t0: 24,  t1: 38,  speed: 2, kind: 'pan',        p0: [-65.5,  4.4,  25.0], g0: [-62.6, 1.0,  20.6], p1: [-49.5, 10.0,  24.8], g1: [-58.5, 1.2,  15.6] },
  { t0: 38,  t1: 52,  speed: 2, kind: 'pan',        p0: [-46.5, 12.0,  16.5], g0: [-54.0, 1.0,   8.0], p1: [-53.5,  8.2,  11.5], g1: [-59.5, 1.0,   4.5] },
  { t0: 52,  t1: 78,  speed: 5, kind: 'follow_ctu', offset: [-4.8, 7.6, 11.4] },
  { t0: 78,  t1: 98,  speed: 2, kind: 'pan',        p0: [ 42.0,  6.2,  -1.8], g0: [ 46.5, 1.0, -12.0], p1: [ 62.5,  6.5,  -1.5], g1: [ 64.5, 1.0, -12.0] },
  { t0: 98,  t1: 112, speed: 3, kind: 'pan',        p0: [ -6.5,  8.2,  12.5], g0: [-14.5, 1.0,   3.8], p1: [-24.5, 10.5,  11.5], g1: [-26.0, 1.0,  -2.5] },
  { t0: 112, t1: 126, speed: 5, kind: 'pan',        p0: [-52.6, 20.2,  40.0], g0: [-70.8, 1.0,   6.5], p1: [ 52.5, 66.9,  64.3], g1: [ 16.6, 0.5,   1.2] },
];
const VIDEO_TOUR_DURATION_S = VIDEO_TOUR_SCENES[VIDEO_TOUR_SCENES.length - 1].t1;
const videoTour = {
  active: false,
  elapsedS: 0,
  lastSceneIdx: -1,
  followVehId: null,
  blendFromPos: null,
  blendFromTgt: null,
  blendSec: 0,
  blendDur: 1.8,
};
const _projVec = typeof THREE !== 'undefined' ? new THREE.Vector3() : null;
const _raycaster = typeof THREE !== 'undefined' ? new THREE.Raycaster() : null;
const _ptrNdc = typeof THREE !== 'undefined' ? new THREE.Vector2() : null;
const haloGeo = typeof THREE !== 'undefined' ? new THREE.RingGeometry(0.72, 0.96, 20) : null;
if (haloGeo) haloGeo.rotateX(-Math.PI / 2);

function ensureLabels3dLeadersSvg() {
  if (!labels3dLayer) return null;
  if (!labels3dLeadersSvg || !labels3dLayer.contains(labels3dLeadersSvg)) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('class', 'labels-3d-leaders');
    svg.setAttribute('id', 'labels-3d-leaders');
    svg.setAttribute('aria-hidden', 'true');
    labels3dLayer.insertBefore(svg, labels3dLayer.firstChild);
    labels3dLeadersSvg = svg;
  }
  return labels3dLeadersSvg;
}

function labelPriorityTier(clsName) {
  if (clsName.includes('is-line') || clsName.includes('is-door')) return 0;
  if (clsName.includes('is-chg')) return 2;
  if (clsName.includes('is-zone')) return 3;
  if (clsName.includes('is-ev')) return 4;
  return 3;
}

function addProjectedLabel(posVec, getText, clsName, extraStyle = null, onClick = null) {
  const el = document.createElement('div');
  el.className = 'lbl-3d ' + clsName;
  if (extraStyle) Object.assign(el.style, extraStyle);
  el.textContent = typeof getText === 'function' ? getText() : String(getText);
  if (onClick) el.addEventListener('click', ev => { ev.stopPropagation(); onClick(); });
  labels3dLayer.appendChild(el);
  projLabels3d.push({
    el,
    pos: posVec,
    clsName,
    tier: labelPriorityTier(clsName),
    getText: typeof getText === 'function' ? getText : () => String(getText),
    w: 0,
    h: 0,
    dimsDirty: true,
    lastSlotIdx: 0,
  });
  return el;
}

function update3DLabelsText() {
  for (const item of projLabels3d) {
    item.el.textContent = item.getText();
    item.dimsDirty = true;
  }
  for (const al of alertLabels3d) al.dimsDirty = true;
}

function measureLabel3d(item) {
  if (!item.dimsDirty && item.w > 0 && item.h > 0) return;
  const prevDisp = item.el.style.display;
  const prevVis = item.el.style.visibility;
  item.el.style.visibility = 'hidden';
  item.el.style.display = '';
  item.w = item.el.offsetWidth || Math.max(36, (item.el.textContent || '').length * 6.4 + 16);
  item.h = item.el.offsetHeight || 22;
  item.el.style.display = prevDisp;
  item.el.style.visibility = prevVis;
  item.dimsDirty = false;
}

const LBL_OFFSETS_LINE = [[0, 0], [0, -28], [0, 28], [0, -54], [0, 54], [-64, 0], [64, 0]];
const LBL_OFFSETS_ZONE = [[0, 0], [0, -28], [0, 28], [-72, -26], [72, -26], [0, -56], [0, 56]];
const LBL_OFFSETS_EV = [[0, 0], [0, -22], [0, 22]];
const LBL_OFFSETS_ALERT = [[0, -18], [0, -48], [0, 26], [0, -76], [0, 54], [-96, -42], [96, -42], [-96, 28], [96, 28]];

function rectsOverlapWithPad(a, b, padX, padY) {
  return !(a.x2 + padX <= b.x1 || b.x2 + padX <= a.x1 || a.y2 + padY <= b.y1 || b.y2 + padY <= a.y1);
}

function update3DLabelsOverlay() {
  if (!threeOk || activeView !== '3d' || !_projVec) return;
  if (cleanViewMode) {
    if (labels3dLeadersSvg && labels3dLeadersSvg.childNodes.length) labels3dLeadersSvg.innerHTML = '';
    return;
  }
  const w = view3d.clientWidth;
  const h = view3d.clientHeight;
  if (w <= 0 || h <= 0) return;
  const leaderSvg = ensureLabels3dLeadersSvg();
  const topHud = stageCardEl ? stageCardEl.querySelector('.hud-top') : null;
  const botHud = stageCardEl ? stageCardEl.querySelector('.hud-bottom') : null;
  const fsBar = stageCardEl ? stageCardEl.querySelector('.fs-playback-bar') : null;
  const topPad = topHud ? Math.min(h * 0.36, topHud.offsetHeight + 12) : 64;
  const fsH = (fsBar && fsBar.offsetHeight > 0) ? (fsBar.offsetHeight + 16) : 0;
  const botPad = (botHud ? (botHud.offsetHeight + 12) : 38) + fsH;
  const sidePad = 8;
  const PAD_X = 10;
  const PAD_Y = 7;

  const candidates = [];
  for (let i = 0; i < projLabels3d.length; i++) {
    const item = projLabels3d[i];
    if (item.unit && !activeUnitsSet3d.has(item.unit)) {
      item.el.style.display = 'none';
      continue;
    }
    _projVec.copy(item.pos).project(camera);
    if (_projVec.z > 1 || _projVec.z < -1) {
      item.el.style.display = 'none';
      continue;
    }
    const sx = (_projVec.x * 0.5 + 0.5) * w;
    const sy = (-_projVec.y * 0.5 + 0.5) * h;
    if (sx < -60 || sx > w + 60 || sy < -24 || sy > h + 24) {
      item.el.style.display = 'none';
      continue;
    }
    measureLabel3d(item);
    const offsets = item.tier === 0 ? LBL_OFFSETS_LINE : (item.tier === 4 ? LBL_OFFSETS_EV : LBL_OFFSETS_ZONE);
    candidates.push({
      item,
      el: item.el,
      ax: sx,
      ay: sy,
      bw: item.w,
      bh: item.h,
      tier: item.tier,
      ord: i,
      isAlert: false,
      isCrit: false,
      allowClampX: item.tier === 0,
      offsets,
      leaderColor: '#64748b',
    });
  }

  for (let i = 0; i < alertLabels3d.length; i++) {
    const al = alertLabels3d[i];
    if (!al.active || !showAlertLabels3d) {
      al.el.style.display = 'none';
      continue;
    }
    _projVec.copy(al.pos).project(camera);
    if (_projVec.z > 1 || _projVec.z < -1) {
      al.el.style.display = 'none';
      continue;
    }
    const sx = (_projVec.x * 0.5 + 0.5) * w;
    const sy = (-_projVec.y * 0.5 + 0.5) * h;
    if (sx < sidePad || sx > w - sidePad || sy < sidePad || sy > h - sidePad) {
      al.el.style.display = 'none';
      continue;
    }
    measureLabel3d(al);
    const tier = al.isCrit ? 1 : (al.isSelected ? 1.5 : 5);
    candidates.push({
      item: al,
      el: al.el,
      ax: sx,
      ay: sy,
      bw: al.w,
      bh: al.h,
      tier,
      ord: 1000 + i,
      isAlert: true,
      isCrit: Boolean(al.isCrit),
      allowClampX: true,
      offsets: LBL_OFFSETS_ALERT,
      leaderColor: al.isCrit ? '#dc2626' : '#d97706',
    });
  }

  if (selectedSkuPin3d && selectedSkuPin3d.active) {
    _projVec.copy(selectedSkuPin3d.pos).project(camera);
    if (_projVec.z <= 1 && _projVec.z >= -1) {
      const sx = (_projVec.x * 0.5 + 0.5) * w;
      const sy = (-_projVec.y * 0.5 + 0.5) * h;
      if (sx >= sidePad && sx <= w - sidePad && sy >= sidePad && sy <= h - sidePad) {
        measureLabel3d(selectedSkuPin3d);
        candidates.push({
          item: selectedSkuPin3d,
          el: selectedSkuPin3d.el,
          ax: sx,
          ay: sy,
          bw: selectedSkuPin3d.w,
          bh: selectedSkuPin3d.h,
          tier: 0.5,
          ord: 900,
          isAlert: true,
          isCrit: false,
          allowClampX: true,
          offsets: LBL_OFFSETS_ALERT,
          leaderColor: '#0e7490',
        });
      } else {
        selectedSkuPin3d.el.style.display = 'none';
      }
    } else {
      selectedSkuPin3d.el.style.display = 'none';
    }
  } else if (selectedSkuPin3d) {
    selectedSkuPin3d.el.style.display = 'none';
  }

  candidates.sort((a, b) => (a.tier - b.tier) || (a.ord - b.ord));

  const placed = [];
  const stPopEl = document.getElementById('station-pop');
  const popVisible = Boolean(stPopEl && !stPopEl.hidden && stPopEl.offsetWidth > 0);
  const popSafeRight = (popVisible && stPopEl.offsetLeft > 140) ? (stPopEl.offsetLeft - 10) : (w - sidePad);
  if (popVisible) {
    placed.push({
      x1: stPopEl.offsetLeft,
      y1: stPopEl.offsetTop,
      x2: stPopEl.offsetLeft + stPopEl.offsetWidth,
      y2: stPopEl.offsetTop + stPopEl.offsetHeight,
    });
  }
  const leaderParts = [];
  for (const c of candidates) {
    const { item, el, ax, ay, bw, bh, offsets } = c;
    const halfW = bw * 0.5;
    const halfH = bh * 0.5;
    // Build slot trial order with gentle hysteresis (prefer previous valid slot for same station/label)
    const slotOrder = [];
    if (item.lastSlotIdx >= 0 && item.lastSlotIdx < offsets.length) slotOrder.push(item.lastSlotIdx);
    for (let si = 0; si < offsets.length; si++) {
      if (si !== item.lastSlotIdx) slotOrder.push(si);
    }

    let chosen = null;
    for (const si of slotOrder) {
      let cx = ax + offsets[si][0];
      let cy = ay + offsets[si][1];
      if (c.allowClampX) {
        const maxRight = (c.tier === 0.5 && popVisible) ? Math.max(sidePad + halfW, popSafeRight - halfW) : (w - sidePad - halfW);
        cx = Math.max(sidePad + halfW, Math.min(maxRight, cx));
      }
      if (c.tier === 0) {
        cy = Math.max(topPad + halfH, Math.min(h - botPad - halfH, cy));
      }
      const rect = { x1: cx - halfW, y1: cy - halfH, x2: cx + halfW, y2: cy + halfH };
      if (rect.x1 < sidePad || rect.x2 > w - sidePad || rect.y1 < topPad || rect.y2 > h - botPad) continue;
      let hit = false;
      for (let pi = 0; pi < placed.length; pi++) {
        if (rectsOverlapWithPad(rect, placed[pi], PAD_X, PAD_Y)) {
          hit = true;
          break;
        }
      }
      if (!hit) {
        chosen = { cx, cy, rect, si };
        break;
      }
    }

    if (!chosen) {
      el.style.display = 'none';
      continue;
    }

    placed.push(chosen.rect);
    item.lastSlotIdx = chosen.si;
    el.style.display = '';
    el.style.transform = `translate(-50%, -50%) translate3d(${chosen.cx.toFixed(1)}px, ${chosen.cy.toFixed(1)}px, 0)`;

    const distMoved = Math.hypot(chosen.cx - ax, chosen.cy - ay);
    if (c.isAlert || distMoved > 11) {
      const edgeY = chosen.cy > ay ? chosen.rect.y1 : (chosen.cy < ay ? chosen.rect.y2 : chosen.cy);
      const edgeX = Math.max(chosen.rect.x1 + 8, Math.min(chosen.rect.x2 - 8, ax));
      leaderParts.push(
        `<line x1="${edgeX.toFixed(1)}" y1="${edgeY.toFixed(1)}" x2="${ax.toFixed(1)}" y2="${ay.toFixed(1)}" stroke="rgba(15,23,42,0.42)" stroke-width="2.6" stroke-linecap="round"/>` +
        `<line x1="${edgeX.toFixed(1)}" y1="${edgeY.toFixed(1)}" x2="${ax.toFixed(1)}" y2="${ay.toFixed(1)}" stroke="${c.leaderColor}" stroke-width="1.35" stroke-linecap="round"/>` +
        `<circle cx="${ax.toFixed(1)}" cy="${ay.toFixed(1)}" r="3.1" fill="${c.leaderColor}" stroke="#ffffff" stroke-width="1.2"/>`
      );
    }
  }
  if (leaderSvg) leaderSvg.innerHTML = leaderParts.join('');
  updateMeasureLabels3D();
}

