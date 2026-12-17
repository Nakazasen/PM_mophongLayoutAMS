// ---------------------------------------------------------------------------
// 1:1 Executive Measurement Tool (3D + 2D drag Length, Area, & Zone Presets)
// ---------------------------------------------------------------------------
let measureMode = 'off'; // 'off' | 'len' | 'area'
const measureItems = []; // { id, kind: 'len'|'area', x1, z1, x2, z2, presetId?, label? }
let measureDraft = null;
let measureGroup3d = null;
let measureFloorPlane = null;
let _measHitVec = null;
let measureDragging3d = false;
let measureDragging2d = false;
let measureLabelAnchors3d = []; // { pos: THREE.Vector3, cls: string, text: string }
const measureLabels3dLayer = document.getElementById('measure-labels-3d');

function snapMeter(v) {
  return Math.round(v * 10) / 10;
}

function fmtMeasNum(v) {
  return Number(v).toFixed(2).replace('.', currentLang === 'vi' ? ',' : '.');
}

function measureLabelText(m) {
  const ui = tUI();
  const preset = m.presetId ? (ui.measPresets || []).find(p => p.id === m.presetId) : null;
  const prefix = preset ? `${preset.name}: ` : (m.label ? `${m.label}: ` : '');
  const dx = Math.abs(m.x2 - m.x1);
  const dz = Math.abs(m.z2 - m.z1);
  if (m.kind === 'len') {
    const dist = Math.hypot(dx, dz);
    if (dx > 0.25 && dz > 0.25) {
      return `${prefix}${fmtMeasNum(dist)} m (ΔX ${fmtMeasNum(dx)} · ΔZ ${fmtMeasNum(dz)})`;
    }
    return `${prefix}${fmtMeasNum(dist)} m`;
  }
  const area = dx * dz;
  return `${prefix}${fmtMeasNum(dx)} × ${fmtMeasNum(dz)} m = ${fmtMeasNum(area)} m²`;
}

function snapToLastLenEndpoint(wx, wz) {
  for (let i = measureItems.length - 1; i >= 0; i--) {
    const prev = measureItems[i];
    if (prev.kind === 'len') {
      if (Math.hypot(wx - prev.x2, wz - prev.z2) <= 1.0) return [prev.x2, prev.z2];
      if (Math.hypot(wx - prev.x1, wz - prev.z1) <= 1.0) return [prev.x1, prev.z1];
      break;
    }
  }
  return [wx, wz];
}

function computeMeasureTotals() {
  const all = measureDraft ? measureItems.concat([measureDraft]) : measureItems;
  let lenCount = 0, totalLenM = 0, lastLenItem = null;
  let areaCount = 0, totalAreaM2 = 0;
  for (const m of all) {
    const dx = Math.abs(m.x2 - m.x1);
    const dz = Math.abs(m.z2 - m.z1);
    if (m.kind === 'len') {
      const d = Math.hypot(dx, dz);
      if (d >= 0.05) {
        lenCount += 1;
        totalLenM += d;
        lastLenItem = m;
      }
    } else if (dx >= 0.1 && dz >= 0.1) {
      areaCount += 1;
      totalAreaM2 += dx * dz;
    }
  }
  return { lenCount, totalLenM, lastLenItem, areaCount, totalAreaM2 };
}

function updateMeasureHint() {
  const hint = document.getElementById('measure-hint');
  const totEl = document.getElementById('measure-total');
  const undoBtn = document.getElementById('btn-meas-undo');
  const ui = tUI();
  const tots = computeMeasureTotals();
  if (undoBtn) undoBtn.disabled = measureItems.length === 0;
  if (totEl) {
    const parts = [];
    if (tots.lenCount > 0) {
      const sec = tots.totalLenM * (60.0 / 25.0);
      parts.push(ui.measTotalLen(
        tots.lenCount,
        fmtMeasNum(tots.totalLenM),
        Math.round(sec).toLocaleString(currentLang === 'vi' ? 'vi-VN' : 'ja-JP'),
        fmtMeasNum(sec / 60.0),
      ));
    }
    if (tots.areaCount > 0) {
      parts.push(ui.measTotalArea(tots.areaCount, fmtMeasNum(tots.totalAreaM2)));
    }
    if (parts.length) {
      totEl.textContent = parts.join(' | ');
      totEl.hidden = false;
    } else {
      totEl.textContent = '';
      totEl.hidden = true;
    }
  }
  if (!hint) return;
  if (measureDraft) {
    const dx = Math.abs(measureDraft.x2 - measureDraft.x1);
    const dz = Math.abs(measureDraft.z2 - measureDraft.z1);
    if (measureDraft.kind === 'len') {
      const cumStr = tots.lenCount >= 2 ? fmtMeasNum(tots.totalLenM) : '';
      hint.textContent = ui.measLiveLen(fmtMeasNum(Math.hypot(dx, dz)), fmtMeasNum(dx), fmtMeasNum(dz), cumStr);
    } else {
      hint.textContent = ui.measLiveArea(fmtMeasNum(dx), fmtMeasNum(dz), fmtMeasNum(dx * dz));
    }
    return;
  }
  hint.textContent = measureMode === 'area' ? ui.measHintArea : ui.measHintLen;
}

function rebuildMeasure3D() {
  measureLabelAnchors3d = [];
  if (!threeOk || !measureGroup3d) return;
  while (measureGroup3d.children.length > 0) {
    const ch = measureGroup3d.children.pop();
    if (ch.geometry) ch.geometry.dispose();
    if (ch.material) {
      if (Array.isArray(ch.material)) ch.material.forEach(m => m.dispose());
      else ch.material.dispose();
    }
  }
  const all = measureDraft ? measureItems.concat([measureDraft]) : measureItems;
  if (!all.length) {
    updateMeasureLabels3D();
    return;
  }
  const pinGeo = new THREE.SphereGeometry(0.18, 12, 10);
  const stalkGeo = new THREE.CylinderGeometry(0.035, 0.035, 0.36, 8);
  const lenMat = new THREE.MeshBasicMaterial({ color: 0xea580c });
  const lenLineMat = new THREE.LineBasicMaterial({ color: 0xea580c });
  const auxLineMat = new THREE.LineDashedMaterial({ color: 0xf97316, dashSize: 0.45, gapSize: 0.25 });
  const areaFillMat = new THREE.MeshBasicMaterial({ color: 0x0284c7, transparent: true, opacity: 0.22, side: THREE.DoubleSide, depthWrite: false });
  const areaBorderMat = new THREE.MeshBasicMaterial({ color: 0x0284c7 });
  const areaPinMat = new THREE.MeshBasicMaterial({ color: 0x0369a1 });

  for (const m of all) {
    const dx = Math.abs(m.x2 - m.x1);
    const dz = Math.abs(m.z2 - m.z1);
    if (m.kind === 'len') {
      const dist = Math.hypot(dx, dz);
      if (dist < 0.05) continue;
      // Thick elevated ruler bar (y = 0.24) so it reads crisply at any zoom level
      const bar = new THREE.Mesh(new THREE.BoxGeometry(dist, 0.07, 0.09), lenMat);
      bar.position.set((m.x1 + m.x2) * 0.5, 0.24, (m.z1 + m.z2) * 0.5);
      bar.rotation.y = -Math.atan2(m.z2 - m.z1, m.x2 - m.x1);
      measureGroup3d.add(bar);
      for (const [px, pz] of [[m.x1, m.z1], [m.x2, m.z2]]) {
        const pin = new THREE.Mesh(pinGeo, lenMat);
        pin.position.set(px, 0.36, pz);
        measureGroup3d.add(pin);
        const st = new THREE.Mesh(stalkGeo, lenMat);
        st.position.set(px, 0.18, pz);
        measureGroup3d.add(st);
      }
      if (dx > 0.35 && dz > 0.35) {
        const gAux = new THREE.BufferGeometry().setFromPoints([
          new THREE.Vector3(m.x1, 0.16, m.z1),
          new THREE.Vector3(m.x2, 0.16, m.z1),
          new THREE.Vector3(m.x2, 0.16, m.z2),
        ]);
        const auxLine = new THREE.Line(gAux, auxLineMat);
        auxLine.computeLineDistances();
        measureGroup3d.add(auxLine);
      }
      measureLabelAnchors3d.push({
        pos: new THREE.Vector3((m.x1 + m.x2) * 0.5, 0.95, (m.z1 + m.z2) * 0.5),
        cls: 'lbl-3d is-meas-len',
        text: measureLabelText(m),
      });
    } else {
      if (dx < 0.1 || dz < 0.1) continue;
      const cx = (m.x1 + m.x2) * 0.5;
      const cz = (m.z1 + m.z2) * 0.5;
      const minX = Math.min(m.x1, m.x2), maxX = Math.max(m.x1, m.x2);
      const minZ = Math.min(m.z1, m.z2), maxZ = Math.max(m.z1, m.z2);
      const fill = new THREE.Mesh(new THREE.PlaneGeometry(dx, dz), areaFillMat);
      fill.rotation.x = -Math.PI * 0.5;
      fill.position.set(cx, 0.13, cz);
      measureGroup3d.add(fill);
      // 4 crisp elevated border bars + 4 corner pins
      for (const [bx, bz, bw, bd] of [
        [cx, minZ, dx + 0.10, 0.10], [cx, maxZ, dx + 0.10, 0.10],
        [minX, cz, 0.10, dz + 0.10], [maxX, cz, 0.10, dz + 0.10],
      ]) {
        const b = new THREE.Mesh(new THREE.BoxGeometry(bw, 0.08, bd), areaBorderMat);
        b.position.set(bx, 0.17, bz);
        measureGroup3d.add(b);
      }
      for (const [px, pz] of [[minX, minZ], [maxX, minZ], [minX, maxZ], [maxX, maxZ]]) {
        const pin = new THREE.Mesh(pinGeo, areaPinMat);
        pin.position.set(px, 0.28, pz);
        measureGroup3d.add(pin);
      }
      measureLabelAnchors3d.push({
        pos: new THREE.Vector3(cx, 1.35, cz),
        cls: 'lbl-3d is-meas-area',
        text: measureLabelText(m),
      });
      if (dx >= 2.0) {
        measureLabelAnchors3d.push({
          pos: new THREE.Vector3(cx, 0.55, maxZ + 0.35),
          cls: 'lbl-3d is-meas-edge',
          text: `${fmtMeasNum(dx)} m`,
        });
      }
      if (dz >= 2.0) {
        measureLabelAnchors3d.push({
          pos: new THREE.Vector3(maxX + 0.35, 0.55, cz),
          cls: 'lbl-3d is-meas-edge',
          text: `${fmtMeasNum(dz)} m`,
        });
      }
    }
  }
  const tots3d = computeMeasureTotals();
  if (tots3d.lenCount >= 2 && tots3d.lastLenItem) {
    const ui3d = tUI();
    const sec3d = Math.round(tots3d.totalLenM * (60.0 / 25.0));
    measureLabelAnchors3d.push({
      pos: new THREE.Vector3(tots3d.lastLenItem.x2, 1.55, tots3d.lastLenItem.z2),
      cls: 'lbl-3d is-meas-total',
      text: ui3d.measFloorTotal(tots3d.lenCount, fmtMeasNum(tots3d.totalLenM), sec3d),
    });
  }
  pinGeo.dispose();
  stalkGeo.dispose();
  lenLineMat.dispose();
  if (measureGroup3d) measureGroup3d.visible = !cleanViewMode;
  updateMeasureLabels3D();
}

function updateMeasureLabels3D() {
  if (!measureLabels3dLayer) return;
  if (!threeOk || activeView !== '3d' || !_projVec || !measureLabelAnchors3d.length) {
    if (measureLabels3dLayer.childElementCount > 0) measureLabels3dLayer.innerHTML = '';
    return;
  }
  const w = view3d.clientWidth;
  const h = view3d.clientHeight;
  if (w <= 0 || h <= 0) return;
  while (measureLabels3dLayer.childElementCount < measureLabelAnchors3d.length) {
    const el = document.createElement('div');
    measureLabels3dLayer.appendChild(el);
  }
  while (measureLabels3dLayer.childElementCount > measureLabelAnchors3d.length) {
    measureLabels3dLayer.lastElementChild.remove();
  }
  for (let i = 0; i < measureLabelAnchors3d.length; i++) {
    const a = measureLabelAnchors3d[i];
    const el = measureLabels3dLayer.children[i];
    _projVec.copy(a.pos).project(camera);
    if (_projVec.z > 1 || _projVec.z < -1) {
      el.style.display = 'none';
      continue;
    }
    const sx = (_projVec.x * 0.5 + 0.5) * w;
    const sy = (-_projVec.y * 0.5 + 0.5) * h;
    if (sx < -80 || sx > w + 80 || sy < -30 || sy > h + 30) {
      el.style.display = 'none';
      continue;
    }
    if (el.className !== a.cls) el.className = a.cls;
    if (el.textContent !== a.text) el.textContent = a.text;
    el.style.display = '';
    el.style.transform = `translate(-50%, -50%) translate3d(${sx.toFixed(1)}px, ${sy.toFixed(1)}px, 0)`;
  }
}

function raycastFloor3D(clientX, clientY) {
  if (!threeOk || !_raycaster || !_ptrNdc || !measureFloorPlane || !_measHitVec) return null;
  const rect = renderer.domElement.getBoundingClientRect();
  _ptrNdc.x = ((clientX - rect.left) / rect.width) * 2 - 1;
  _ptrNdc.y = -((clientY - rect.top) / rect.height) * 2 + 1;
  _raycaster.setFromCamera(_ptrNdc, camera);
  const hit = _raycaster.ray.intersectPlane(measureFloorPlane, _measHitVec);
  if (!hit) return null;
  return [snapMeter(Math.max(-105, Math.min(95, hit.x))), snapMeter(Math.max(-32, Math.min(32, hit.z)))];
}

function setMeasureMode(mode) {
  measureMode = mode;
  measureDraft = null;
  measureDragging3d = false;
  measureDragging2d = false;
  const active = mode !== 'off';
  const btn = document.getElementById('btn-measure');
  const bar = document.getElementById('measure-bar');
  const bLen = document.getElementById('btn-meas-len');
  const bArea = document.getElementById('btn-meas-area');
  if (btn) btn.setAttribute('aria-pressed', active ? 'true' : 'false');
  if (bar) bar.hidden = !active;
  if (bLen) bLen.setAttribute('aria-pressed', mode === 'len' ? 'true' : 'false');
  if (bArea) bArea.setAttribute('aria-pressed', mode === 'area' ? 'true' : 'false');
  if (stageCardEl) stageCardEl.classList.toggle('is-measuring', active);
  if (controls) controls.enableRotate = !active;
  updateMeasureHint();
  rebuildMeasure3D();
  if (threeOk && activeView === '3d') {
    update3DLabelsOverlay();
    renderer.render(scene, camera);
  } else if (activeView === '2d') {
    renderFrame(true);
  }
}

function undoLastMeasurement() {
  if (!measureItems.length) return;
  measureItems.pop();
  updateMeasureHint();
  rebuildMeasure3D();
  if (threeOk && activeView === '3d') renderer.render(scene, camera);
  else if (activeView === '2d') renderFrame(true);
}

function clearMeasurements() {
  measureItems.length = 0;
  measureDraft = null;
  const sel = document.getElementById('measure-preset');
  if (sel) sel.value = '';
  updateMeasureHint();
  rebuildMeasure3D();
  if (threeOk && activeView === '3d') renderer.render(scene, camera);
  else if (activeView === '2d') renderFrame(true);
}

function populateMeasurePresets() {
  const sel = document.getElementById('measure-preset');
  if (!sel) return;
  const ui = tUI();
  const prev = sel.value;
  sel.innerHTML = '';
  const ph = document.createElement('option');
  ph.value = '';
  ph.textContent = ui.measPresetPlaceholder;
  sel.appendChild(ph);
  for (const p of (ui.measPresets || [])) {
    const opt = document.createElement('option');
    opt.value = p.id;
    const dx = Math.abs(p.x2 - p.x1), dz = Math.abs(p.z2 - p.z1);
    const dim = p.kind === 'len'
      ? `${fmtMeasNum(Math.hypot(dx, dz))} m`
      : `${fmtMeasNum(dx)}×${fmtMeasNum(dz)}m = ${fmtMeasNum(dx * dz)} m²`;
    opt.textContent = `${p.name} (${dim})`;
    sel.appendChild(opt);
  }
  sel.value = prev || '';
}

function applyMeasurePreset(presetId) {
  if (!presetId) return;
  const ui = tUI();
  const p = (ui.measPresets || []).find(item => item.id === presetId);
  if (!p) return;
  const existsIdx = measureItems.findIndex(m => m.presetId === presetId);
  if (existsIdx >= 0) measureItems.splice(existsIdx, 1);
  measureItems.push({ id: Date.now(), kind: p.kind, x1: p.x1, z1: p.z1, x2: p.x2, z2: p.z2, presetId: p.id });
  updateMeasureHint();
  rebuildMeasure3D();
  if (threeOk && activeView === '3d') {
    const cx = (p.x1 + p.x2) * 0.5, cz = (p.z1 + p.z2) * 0.5;
    const span = Math.max(12, Math.hypot(p.x2 - p.x1, p.z2 - p.z1));
    focusCameraOn(cx, cz, Math.min(48, Math.max(16, span * 0.72)), Math.min(34, Math.max(12, span * 0.55)));
  } else if (activeView === '2d') {
    renderFrame(true);
  }
}

function invStatusColorHex(st) {
  if (st === 2) return 0xdc2626; // stockout red
  if (st === 3) return 0x10b981; // just delivered emerald flash
  if (st === 1) return 0xf59e0b; // <= ROP amber waiting
  return 0x16a34a; // safe green
}

function invStatusColorCss(st) {
  if (st === 2) return '#dc2626';
  if (st === 3) return '#10b981';
  if (st === 1) return '#f59e0b';
  return '#16a34a';
}

function heatColorHex(totBoxes) {
  if (totBoxes >= 50) return 0xdc2626;
  if (totBoxes >= 25) return 0xf97316;
  if (totBoxes >= 10) return 0xeab308;
  return 0x22c55e;
}

