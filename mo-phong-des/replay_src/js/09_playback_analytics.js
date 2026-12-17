// ---------------------------------------------------------------------------
// Render Frame & Playback Loop (Zero Main-Thread Freeze)
// ---------------------------------------------------------------------------
function renderFrame(forceDom = false) {
  if (!DES_TRACES) return;
  const sc = DES_TRACES.scenarios[currentKey];
  if (!sc) return;
  simTime = Math.max(0, Math.min(sc.horizon_s, simTime));
  const shiftS = sc.shift_s || 27370;
  const autoSh = Math.min(Math.max(1, sc.n_shifts || 1) - 1, Math.floor(simTime / shiftS));
  if (autoSh !== currentShift) {
    currentShift = autoSh;
    syncShiftButtons();
    ganttDirty = true;
    renderTelemetryStatic();
  }
  const { shStart } = activeShiftBounds(sc);
  const scrubVal = String(Math.round(simTime - shStart));
  const clkText = fmtClock(simTime);
  const scrubEl = document.getElementById('time-scrubber');
  const fsScrubEl = document.getElementById('fs-time-scrubber');
  if (scrubEl) scrubEl.value = scrubVal;
  if (fsScrubEl) fsScrubEl.value = scrubVal;
  const clkEl = document.getElementById('clock-readout');
  const fsClkEl = document.getElementById('fs-clock-readout');
  if (clkEl) clkEl.textContent = clkText;
  if (fsClkEl) fsClkEl.textContent = clkText;

  const evalMap = {};
  for (const v of sc.vehicles) evalMap[v.id] = evalVehicleAt(v, simTime);
  lastEvalMap = evalMap;
  const invSnap = getInvSnapshot(sc, simTime);
  if (activeView === '3d') update3D(evalMap, invSnap);
  else if (activeView === '2d') render2D(evalMap, invSnap);
  if (!cleanViewMode) {
    updateTelemetryLive(evalMap, invSnap, forceDom);
    renderGantt();
  }
}

function tick(nowMs) {
  const dt = Math.min(0.1, (nowMs - lastFrameMs) / 1000);
  lastFrameMs = nowMs;
  window._lastTickDt = dt;
  const camAnimating = activeView === '3d' ? stepCamAnim(nowMs) : false;
  if (videoTour.active && activeView === '3d') {
    videoTour.elapsedS += dt;
    if (videoTour.elapsedS >= VIDEO_TOUR_DURATION_S) {
      videoTour.elapsedS = 0;
      videoTour.lastSceneIdx = -1;
    }
  }
  if (DES_TRACES && playing && (activeView === '3d' || activeView === '2d')) {
    const sc = DES_TRACES.scenarios[currentKey];
    if (!sc) { requestAnimationFrame(tick); return; }
    simTime += dt * speed;
    if (simTime >= sc.horizon_s) {
      simTime = sc.horizon_s;
      playing = false;
      syncPlayButtons();
    }
    renderFrame(false);
  } else if (threeOk && activeView === '3d') {
    if (followCam.active && lastEvalMap) {
      stepFollowCam(lastEvalMap, dt);
      need3dRender = true;
    } else if (videoTour.active && lastEvalMap) {
      applyVideoTourPose(videoTour.elapsedS, lastEvalMap, false);
      need3dRender = true;
    }
    const moved = (camAnimating || followCam.active || videoTour.active) ? true : controls.update();
    if (moved || need3dRender) {
      renderer.render(scene, camera);
      update3DLabelsOverlay();
      need3dRender = false;
    }
  }
  requestAnimationFrame(tick);
}

function resizeAll() {
  if (threeOk && view3d.clientWidth > 0 && view3d.clientHeight > 0) {
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    camera.aspect = view3d.clientWidth / view3d.clientHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(view3d.clientWidth, view3d.clientHeight);
    need3dRender = true;
    update3DLabelsOverlay();
  }
  map2dBgDirty = true;
  ganttDirty = true;
  if (!cleanViewMode && DES_TRACES && (activeView === '2d' || activeView === '3d')) renderGantt();
}
window.addEventListener('resize', () => { resizeAll(); renderFrame(true); });

// Scenario loading
const selEl = document.getElementById('scenario-select');
function populateScenarioSelect() {
  if (!DES_TRACES) return;
  const scMap = SCENARIO_LABELS[currentLang] || SCENARIO_LABELS.vi;
  const fallbackLabels = DES_TRACES.scenario_labels || {};
  selEl.innerHTML = '';
  for (const k of SCENARIO_KEYS) {
    if (k.startsWith('fuser23_')) continue;
    const opt = document.createElement('option');
    opt.value = k;
    if (k === 'custom_live' && DES_TRACES.scenarios.custom_live) {
      opt.textContent = scMap.custom_live || DES_TRACES.scenarios.custom_live.label || k;
    } else {
      opt.textContent = scMap[k] || fallbackLabels[k] || k;
    }
    selEl.appendChild(opt);
  }
  selEl.value = currentKey;
}

function syncAuxRackVisibility(policy) {
  if (!instAuxRack) return;
  const show = (policy || 'flexible') === 'flexible';
  instAuxRack.commit(show ? auxRackBaseCount : 0);
}

async function loadScenario(key) {
  const mySeq = ++scenarioLoadSeq;
  const sc = await ensureScenarioLoaded(key);
  if (!sc || mySeq !== scenarioLoadSeq) return;
  currentKey = key;
  if (selEl.value !== key) selEl.value = key;
  syncAuxRackVisibility(sc.rack_policy || 'flexible');
  currentInvIdx = buildInvIndex(sc);
  currentVisIdx = buildVisualIndex(sc);
  lastInvSnapKey = '';
  lastInvSnap = null;
  currentShift = 0;
  const initMode = sc.init_stock_mode || 'steady';
  simTime = (initMode === 'zero' || initMode === 'one_box')
    ? 0
    : (sc.first_stop_s !== null ? Math.min(sc.horizon_s, Math.max(0, sc.first_stop_s - 400)) : 900);
  selectedVehicleId = sc.vehicles[0] ? sc.vehicles[0].id : null;
  if (currentInvIdx.byStation['CONVEYING ASSY|STD6']) {
    selectedStationKey = 'CONVEYING ASSY|STD6';
    selectedSkuIdx = currentInvIdx.byStation['CONVEYING ASSY|STD6'][0];
  } else {
    const firstKey = Object.keys(currentInvIdx.byStation)[0] || null;
    selectedStationKey = firstKey;
    selectedSkuIdx = firstKey ? currentInvIdx.byStation[firstKey][0] : null;
  }
  const jumpBtn = document.getElementById('btn-jump-stop');
  jumpBtn.disabled = sc.first_stop_s === null;
  syncShiftButtons();
  ganttDirty = true;
  rebuild3DVehicles();
  renderTelemetryStatic();
  renderFrame(true);
}

selEl.addEventListener('change', e => {
  whatIfDirty = false;
  loadScenario(e.target.value);
});
const stageCardEl = document.getElementById('stage-card');
const stageSeekToastEl = document.getElementById('stage-seek-toast');
let seekToastTimer = null;

function isStageFullscreen() {
  return Boolean(stageCardEl && (document.fullscreenElement === stageCardEl || stageCardEl.classList.contains('is-fullscreen')));
}
function releaseBtnFocusOnPointer(ev) {
  if (ev && ev.detail > 0 && ev.currentTarget && ev.currentTarget.blur) {
    ev.currentTarget.blur();
    if (isStageFullscreen() && stageCardEl) stageCardEl.focus({ preventScroll: true });
  }
}
function showSeekToast(msg) {
  if (!stageSeekToastEl) return;
  stageSeekToastEl.textContent = msg;
  stageSeekToastEl.setAttribute('data-show', 'true');
  if (seekToastTimer) clearTimeout(seekToastTimer);
  seekToastTimer = setTimeout(() => {
    stageSeekToastEl.removeAttribute('data-show');
    seekToastTimer = null;
  }, 1100);
}
function syncPlayButtons() {
  const ui = tUI();
  const txt = playing ? ui.btnPause : ui.btnPlay;
  for (const id of ['btn-play', 'fs-btn-play']) {
    const b = document.getElementById(id);
    if (!b) continue;
    b.textContent = txt;
    b.title = ui.btnPlayTitle;
  }
}
function togglePlayback(announceToast = false) {
  if (!DES_TRACES) return;
  playing = !playing;
  const sc = DES_TRACES.scenarios[currentKey];
  if (playing && sc && simTime >= sc.horizon_s - 1) {
    currentShift = 0;
    simTime = 0;
    syncShiftButtons();
    ganttDirty = true;
  }
  syncPlayButtons();
  if (announceToast) {
    const ui = tUI();
    showSeekToast(playing ? ui.toastPlay : ui.toastPause);
  }
}
function seekBy(deltaSec) {
  if (!DES_TRACES) return;
  const sc = DES_TRACES.scenarios[currentKey];
  if (!sc) return;
  simTime = Math.max(0, Math.min(sc.horizon_s, simTime + deltaSec));
  renderFrame(true);
  const shiftS = sc.shift_s || 27370;
  const sh = Math.min((sc.n_shifts || 1) - 1, Math.max(0, Math.floor(simTime / shiftS)));
  const inSh = Math.max(0, simTime - sh * shiftS);
  const prefix = deltaSec < 0 ? `⏪ ${deltaSec} s` : `⏩ +${deltaSec} s`;
  showSeekToast(`${prefix} · ${activeToWallClock(inSh)} [${simTime.toFixed(1)} s]`);
}
function setSpeed(val) {
  speed = Number(val);
  document.querySelectorAll('[data-speed]').forEach(b => {
    b.setAttribute('aria-pressed', Number(b.dataset.speed) === speed ? 'true' : 'false');
  });
}

document.getElementById('btn-play').addEventListener('click', e => {
  togglePlayback(false);
  releaseBtnFocusOnPointer(e);
});
document.getElementById('fs-btn-play').addEventListener('click', e => {
  togglePlayback(true);
  releaseBtnFocusOnPointer(e);
});
for (const [id, sign] of [['btn-rew', -1], ['btn-fwd', 1], ['fs-btn-rew', -1], ['fs-btn-fwd', 1]]) {
  const b = document.getElementById(id);
  if (!b) continue;
  b.addEventListener('click', e => {
    const step = e.shiftKey ? 60 : 5;
    seekBy(sign * step);
    releaseBtnFocusOnPointer(e);
  });
}
document.getElementById('btn-reset').addEventListener('click', () => {
  if (!DES_TRACES) return;
  const sc = DES_TRACES.scenarios[currentKey];
  const { shStart } = activeShiftBounds(sc);
  simTime = shStart;
  renderFrame(true);
});
document.getElementById('btn-jump-stop').addEventListener('click', () => {
  if (!DES_TRACES) return;
  const sc = DES_TRACES.scenarios[currentKey];
  if (sc.first_stop_s !== null) {
    simTime = sc.first_stop_s;
    playing = false;
    syncPlayButtons();
    renderFrame(true);
  }
});
for (const sid of ['time-scrubber', 'fs-time-scrubber']) {
  const sEl = document.getElementById(sid);
  if (!sEl) continue;
  sEl.addEventListener('input', e => {
    if (!DES_TRACES) return;
    const sc = DES_TRACES.scenarios[currentKey];
    const { shStart } = activeShiftBounds(sc);
    simTime = shStart + Number(e.target.value);
    renderFrame(true);
  });
}
document.querySelectorAll('#shift-group [data-shift]').forEach(btn => {
  btn.addEventListener('click', () => switchShift(Number(btn.dataset.shift), true));
});
document.querySelectorAll('[data-speed]').forEach(btn => {
  btn.addEventListener('click', e => {
    setSpeed(btn.dataset.speed);
    releaseBtnFocusOnPointer(e);
  });
});
document.querySelectorAll('[data-cam]').forEach(btn => {
  btn.addEventListener('click', e => {
    setCameraPreset(btn.dataset.cam);
    document.querySelectorAll('[data-cam]').forEach(b => b.setAttribute('aria-pressed', b === btn ? 'true' : 'false'));
    releaseBtnFocusOnPointer(e);
  });
});
document.querySelectorAll('#std-mode-group [data-std-mode]').forEach(btn => {
  btn.addEventListener('click', e => {
    stdColorMode = btn.dataset.stdMode;
    document.querySelectorAll('#std-mode-group [data-std-mode]').forEach(b => b.setAttribute('aria-pressed', b === btn ? 'true' : 'false'));
    renderFrame(true);
    releaseBtnFocusOnPointer(e);
  });
});
const btnToggleAlerts = document.getElementById('btn-toggle-alerts');
if (btnToggleAlerts) {
  btnToggleAlerts.addEventListener('click', e => {
    showAlertLabels3d = !showAlertLabels3d;
    btnToggleAlerts.setAttribute('aria-pressed', showAlertLabels3d ? 'true' : 'false');
    update3DLabelsOverlay();
    releaseBtnFocusOnPointer(e);
  });
}
const btnMeasure = document.getElementById('btn-measure');
if (btnMeasure) {
  btnMeasure.addEventListener('click', e => {
    setMeasureMode(measureMode === 'off' ? 'len' : 'off');
    releaseBtnFocusOnPointer(e);
  });
}
const btnMeasLen = document.getElementById('btn-meas-len');
if (btnMeasLen) btnMeasLen.addEventListener('click', e => { setMeasureMode('len'); releaseBtnFocusOnPointer(e); });
const btnMeasArea = document.getElementById('btn-meas-area');
if (btnMeasArea) btnMeasArea.addEventListener('click', e => { setMeasureMode('area'); releaseBtnFocusOnPointer(e); });
const btnMeasUndo = document.getElementById('btn-meas-undo');
if (btnMeasUndo) btnMeasUndo.addEventListener('click', e => { undoLastMeasurement(); releaseBtnFocusOnPointer(e); });
const btnMeasClear = document.getElementById('btn-meas-clear');
if (btnMeasClear) btnMeasClear.addEventListener('click', e => { clearMeasurements(); releaseBtnFocusOnPointer(e); });
const measPresetSel = document.getElementById('measure-preset');
if (measPresetSel) {
  measPresetSel.addEventListener('change', e => {
    applyMeasurePreset(e.target.value);
    e.target.value = '';
  });
}
document.addEventListener('keydown', ev => {
  if (ev.key === 'Escape') {
    if (videoTour.active) { stopVideoTour(); ev._popupHandled = true; }
    else if (followCam.active) { stopFollowCam(); ev._popupHandled = true; }
    else if (cleanViewMode) { setCleanViewMode(false); ev._popupHandled = true; }
    else if (measureMode !== 'off') { setMeasureMode('off'); ev._popupHandled = true; }
    else if (stationPopOpen) { closeStationPop(); ev._popupHandled = true; }
    else if (activeMateconId) { closeMateconInspector(); ev._popupHandled = true; }
  } else if (measureMode !== 'off' && ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'z')) {
    ev.preventDefault();
    undoLastMeasurement();
  }
});
document.querySelectorAll('[data-fleet]').forEach(btn => {
  btn.addEventListener('click', e => {
    const f = btn.dataset.fleet;
    if (visibleFleets.has(f) && visibleFleets.size > 1) visibleFleets.delete(f);
    else visibleFleets.add(f);
    btn.setAttribute('aria-pressed', visibleFleets.has(f) ? 'true' : 'false');
    ganttDirty = true;
    renderFrame(true);
    releaseBtnFocusOnPointer(e);
  });
});
document.getElementById('btn-donut-mode').addEventListener('click', e => {
  donutCumMode = !donutCumMode;
  e.target.setAttribute('aria-pressed', donutCumMode ? 'true' : 'false');
  e.target.textContent = donutCumMode ? tUI().donutCum : tUI().donutAll;
  renderTelemetryStatic();
  renderFrame(true);
});
document.getElementById('btn-saw-scope').addEventListener('click', e => {
  sawtoothAllShifts = !sawtoothAllShifts;
  e.target.setAttribute('aria-pressed', sawtoothAllShifts ? 'true' : 'false');
  e.target.textContent = sawtoothAllShifts ? tUI().btnSawAll : tUI().btnSawShift;
  if (DES_TRACES) {
    renderStdInspector(DES_TRACES.scenarios[currentKey]);
    if (stationPopOpen) renderStationPop(DES_TRACES.scenarios[currentKey]);
  }
});
document.getElementById('watchlist-box').addEventListener('click', e => {
  const row = e.target.closest('[data-wl-st]');
  if (!row) return;
  selectStation(row.dataset.wlSt, true, Number(row.dataset.wlSku), row.dataset.wlVeh || null, true);
});
document.getElementById('std-insp-box').addEventListener('click', e => {
  const row = e.target.closest('[data-pick-sku]');
  if (!row) return;
  selectedSkuIdx = Number(row.dataset.pickSku);
  if (row.dataset.pickVeh) { selectedVehicleId = row.dataset.pickVeh; ganttDirty = true; }
  renderFrame(true);
});

// Clean View mode (hide all textboxes, buttons, dashboards, cards, status overlays & dispatch beams; keep compact top-right camera switcher + restore toggle)
function syncCleanViewBar() {
  const bar = document.getElementById('clean-view-bar');
  const camGrp = document.getElementById('clean-cam-group');
  const sep = document.getElementById('clean-bar-sep');
  const btnOff = document.getElementById('btn-clean-restore');
  const showCam = Boolean(cleanViewMode && activeView === '3d' && threeOk);
  if (bar) bar.hidden = !cleanViewMode;
  if (camGrp) camGrp.hidden = !showCam;
  if (sep) sep.hidden = !showCam;
  if (btnOff) {
    btnOff.hidden = !cleanViewMode;
    btnOff.setAttribute('aria-checked', cleanViewMode ? 'true' : 'false');
  }
  if (!showCam) {
    cancelCamAnim();
    if (activeView !== '3d') {
      if (videoTour.active) stopVideoTour();
      if (followCam.active) stopFollowCam();
    }
  }
  syncCleanCamButtons();
}

function setCleanViewMode(on) {
  const next = Boolean(on);
  if (next && activeView !== '3d' && activeView !== '2d') return;
  cleanViewMode = next;
  document.body.classList.toggle('is-clean-view', cleanViewMode);
  const btnOn = document.getElementById('btn-clean-view');
  if (btnOn) {
    btnOn.setAttribute('aria-pressed', cleanViewMode ? 'true' : 'false');
    btnOn.setAttribute('aria-checked', cleanViewMode ? 'true' : 'false');
  }
  syncCleanViewBar();
  if (cleanViewMode) {
    if (measureMode !== 'off') setMeasureMode('off');
    if (stationPopOpen) closeStationPop();
    if (activeMateconId) closeMateconInspector();
    if (typeof hideDonutInspect === 'function') hideDonutInspect();
    if (tipEl) tipEl.hidden = true;
    if (measureGroup3d) measureGroup3d.visible = false;
    if (threeOk && renderer && renderer.domElement) renderer.domElement.style.cursor = '';
    if (labels3dLeadersSvg) labels3dLeadersSvg.innerHTML = '';
    if (!playing && DES_TRACES) togglePlayback(false);
    if (stageCardEl) stageCardEl.focus({ preventScroll: true });
  } else {
    cancelCamAnim();
    if (measureGroup3d) measureGroup3d.visible = true;
    ganttDirty = true;
  }
  map2dBgDirty = true;
  resizeAll();
  renderFrame(true);
  setTimeout(() => { resizeAll(); renderFrame(true); }, 40);
}
const btnCleanView = document.getElementById('btn-clean-view');
if (btnCleanView) {
  btnCleanView.addEventListener('click', e => {
    setCleanViewMode(!cleanViewMode);
    releaseBtnFocusOnPointer(e);
  });
}
const btnCleanRestore = document.getElementById('btn-clean-restore');
if (btnCleanRestore) {
  btnCleanRestore.addEventListener('click', e => {
    setCleanViewMode(false);
    releaseBtnFocusOnPointer(e);
  });
}
document.querySelectorAll('#clean-cam-group [data-clean-cam]').forEach(btn => {
  btn.addEventListener('click', e => {
    flyToCleanCam(btn.dataset.cleanCam, false);
    releaseBtnFocusOnPointer(e);
  });
});
const btnCleanTour = document.getElementById('btn-clean-cam-tour');
if (btnCleanTour) {
  btnCleanTour.addEventListener('click', e => {
    if (videoTour.active) stopVideoTour();
    else startVideoTour(false);
    releaseBtnFocusOnPointer(e);
  });
}
const btnCleanFollow = document.getElementById('btn-clean-cam-follow');
if (btnCleanFollow) {
  btnCleanFollow.addEventListener('click', e => {
    if (followCam.active) stopFollowCam();
    else startFollowVehicle(null, followCam.pov);
    releaseBtnFocusOnPointer(e);
  });
}
const btnHudTour = document.getElementById('btn-hud-tour');
if (btnHudTour) {
  btnHudTour.addEventListener('click', e => {
    if (videoTour.active) stopVideoTour();
    else startVideoTour(true);
    releaseBtnFocusOnPointer(e);
  });
}
const btnHudFollow = document.getElementById('btn-hud-follow');
if (btnHudFollow) {
  btnHudFollow.addEventListener('click', e => {
    if (followCam.active) stopFollowCam();
    else startFollowVehicle(null, followCam.pov);
    releaseBtnFocusOnPointer(e);
  });
}
document.querySelectorAll('#veh-cam-dock [data-vcam-fleet]').forEach(btn => {
  btn.addEventListener('click', e => {
    startFollowVehicle(btn.dataset.vcamFleet, followCam.pov);
    releaseBtnFocusOnPointer(e);
  });
});
document.querySelectorAll('#veh-cam-dock [data-vcam-pov]').forEach(btn => {
  btn.addEventListener('click', e => {
    startFollowVehicle(followCam.vehId || followCam.fleet, btn.dataset.vcamPov);
    releaseBtnFocusOnPointer(e);
  });
});
const btnVcamPrev = document.getElementById('btn-vcam-prev');
if (btnVcamPrev) btnVcamPrev.addEventListener('click', e => { cycleFollowVehicle(-1); releaseBtnFocusOnPointer(e); });
const btnVcamNext = document.getElementById('btn-vcam-next');
if (btnVcamNext) btnVcamNext.addEventListener('click', e => { cycleFollowVehicle(1); releaseBtnFocusOnPointer(e); });
const btnVcamClose = document.getElementById('btn-vcam-close');
if (btnVcamClose) btnVcamClose.addEventListener('click', e => { stopFollowCam(); releaseBtnFocusOnPointer(e); });
// Toolbar roving-tabindex fallback when native focusgroup is unsupported
const cleanViewBarEl = document.getElementById('clean-view-bar');
if (cleanViewBarEl && !('focusGroup' in HTMLElement.prototype)) {
  const getCleanBarItems = () => Array.from(cleanViewBarEl.querySelectorAll('button')).filter(b => !b.hidden && !b.closest('[hidden]'));
  const syncCleanBarTabIndex = activeEl => {
    const items = getCleanBarItems();
    const target = items.includes(activeEl) ? activeEl : items[0];
    items.forEach(b => { b.tabIndex = (b === target) ? 0 : -1; });
  };
  syncCleanBarTabIndex(null);
  cleanViewBarEl.addEventListener('focusin', ev => {
    const btn = ev.target && ev.target.closest ? ev.target.closest('button') : null;
    if (btn) syncCleanBarTabIndex(btn);
  });
  cleanViewBarEl.addEventListener('keydown', ev => {
    const items = getCleanBarItems();
    if (items.length < 2) return;
    const idx = items.indexOf(document.activeElement);
    if (idx < 0) return;
    const rtl = getComputedStyle(cleanViewBarEl).direction === 'rtl';
    let nextIdx = -1;
    if (ev.key === 'ArrowRight') nextIdx = (idx + (rtl ? -1 : 1) + items.length) % items.length;
    else if (ev.key === 'ArrowLeft') nextIdx = (idx + (rtl ? 1 : -1) + items.length) % items.length;
    else if (ev.key === 'Home') nextIdx = 0;
    else if (ev.key === 'End') nextIdx = items.length - 1;
    if (nextIdx >= 0) {
      ev.preventDefault();
      syncCleanBarTabIndex(items[nextIdx]);
      items[nextIdx].focus();
    }
  });
}

// Fullscreen toggle with pseudo-fullscreen fallback
function syncFullscreenBtn() {
  const isFs = isStageFullscreen();
  const btn = document.getElementById('btn-fullscreen');
  if (btn) {
    btn.setAttribute('aria-pressed', isFs ? 'true' : 'false');
    btn.textContent = isFs ? tUI().btnExitFullscreen : tUI().btnFullscreen;
  }
  if (isFs && stageCardEl) {
    stageCardEl.focus({ preventScroll: true });
  }
  setTimeout(() => { resizeAll(); renderFrame(true); }, 40);
}
document.getElementById('btn-fullscreen').addEventListener('click', e => {
  if (document.fullscreenElement === stageCardEl) {
    document.exitFullscreen().catch(() => { stageCardEl.classList.remove('is-fullscreen'); syncFullscreenBtn(); });
  } else if (stageCardEl.classList.contains('is-fullscreen')) {
    stageCardEl.classList.remove('is-fullscreen');
    syncFullscreenBtn();
  } else if (stageCardEl.requestFullscreen) {
    stageCardEl.requestFullscreen().catch(() => { stageCardEl.classList.add('is-fullscreen'); syncFullscreenBtn(); });
  } else {
    stageCardEl.classList.add('is-fullscreen');
    syncFullscreenBtn();
  }
  releaseBtnFocusOnPointer(e);
});
document.addEventListener('fullscreenchange', syncFullscreenBtn);
window.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    if (donutHover) hideDonutInspect();
    if (!e._popupHandled && stageCardEl.classList.contains('is-fullscreen')) {
      stageCardEl.classList.remove('is-fullscreen');
      syncFullscreenBtn();
    }
  }
  if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
  if (activeView !== '3d' && activeView !== '2d') return;
  const el = document.activeElement;
  const tag = el ? el.tagName : '';
  const inTextField = (
    tag === 'TEXTAREA' ||
    tag === 'SELECT' ||
    (el && el.isContentEditable) ||
    (tag === 'INPUT' && el.type !== 'range' && el.type !== 'checkbox' && el.type !== 'button')
  );
  const inTablist = Boolean(el && el.closest && el.closest('[role="tablist"]'));
  const inToolbar = Boolean(el && el.closest && el.closest('[role="toolbar"]'));
  if ((e.key === 'h' || e.key === 'H') && !inTextField) {
    e.preventDefault();
    setCleanViewMode(!cleanViewMode);
    return;
  }
  if (cleanViewMode && activeView === '3d' && !inTextField && (e.key === '1' || e.key === '2' || e.key === '3' || e.key === '4' || e.key === '5')) {
    e.preventDefault();
    if (e.key === '1') flyToCleanCam('clean_kho', false);
    else if (e.key === '2') flyToCleanCam('clean_line', false);
    else if (e.key === '3') flyToCleanCam('clean_overview', false);
    else if (e.key === '4') { if (videoTour.active) stopVideoTour(); else startVideoTour(false); }
    else if (e.key === '5') { if (followCam.active) stopFollowCam(); else startFollowVehicle(null, followCam.pov); }
    return;
  }
  if (followCam.active && activeView === '3d' && !inTextField) {
    if (e.key === 'v' || e.key === 'V') {
      e.preventDefault();
      startFollowVehicle(followCam.vehId || followCam.fleet, followCam.pov === '1st' ? '3rd' : '1st');
      return;
    }
    if (e.key === '[') { e.preventDefault(); cycleFollowVehicle(-1); return; }
    if (e.key === ']') { e.preventDefault(); cycleFollowVehicle(1); return; }
  }
  if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight') && !inTextField && !inTablist && !inToolbar) {
    e.preventDefault();
    const step = e.shiftKey ? 60 : 5;
    seekBy(e.key === 'ArrowLeft' ? -step : step);
    return;
  }
  if (e.code === 'Space') {
    if (el && (el.id === 'btn-play' || el.id === 'fs-btn-play')) {
      e.preventDefault();
      togglePlayback(true);
      return;
    }
    const isOtherInteractive = (
      tag === 'BUTTON' ||
      tag === 'A' ||
      (tag === 'INPUT' && el.type === 'checkbox') ||
      (el && (el.getAttribute('role') === 'button' || el.getAttribute('role') === 'tab'))
    );
    if (!inTextField && !inTablist && !isOtherInteractive) {
      e.preventDefault();
      togglePlayback(true);
    }
  }
});

// ---------------------------------------------------------------------------
// Populate Analytics & Sensitivity Tables
// ---------------------------------------------------------------------------
function miniStackBar(stObj) {
  let inner = '';
  for (let i = 0; i < STATES.length; i++) {
    const p = stObj[STATES[i]] || 0;
    if (p > 0.2) inner += `<span style="width:${p}%;background:${STATE_COLORS[i]}"></span>`;
  }
  return `<span class="bar-mini" title="${escapeHtml(tUI().barTitle(stObj))}">${inner}</span>`;
}

function stopBadge(st) {
  const ui = tUI();
  if (st.seeds_with_stop === 0) return `<span class="pill pill-ok">${ui.tblNoStop}</span>`;
  const cls = st.mean_total <= 5 ? 'pill-warn' : 'pill-crit';
  return `<span class="pill ${cls}">${ui.tblStop(st.mean_total, st.seeds_with_stop, st.n_seeds)}</span>`;
}

function buildScenarioTable(id, caption, rows, focusFleet, highlightKey = null) {
  const ui = tUI();
  const cols = ui.tblCols(focusFleet);
  const trs = rows.map(r => {
    const fl = r.fleet;
    const u = r.util_pct;
    const recCls = (highlightKey && (r.key === highlightKey || (highlightKey === 'q5_init_steady' && !r.key && r.stops && r.stops.seeds_with_stop === 0))) ? ' class="row-rec"' : '';
    return `<tr${recCls}>
      <th>${escapeHtml(friendlyRowLabel(r.label, r.key))}</th>
      <td>${fl.ACR} / ${fl.CTU} / ${fl.AGV} / ${fl.AMM}</td>
      <td>${u.ACR}%</td>
      <td>${u.CTU}%</td>
      <td>${u.AGV}%</td>
      <td>${u.AMM}%</td>
      <td>${miniStackBar(r.states_pct[focusFleet])} ${r.states_pct[focusFleet].Blocked.toFixed(1)}%</td>
      <td>${r.avg_batch.AGV.toFixed(2)}</td>
      <td>${r.avg_batch.AMM.toFixed(2)}</td>
      <td>${r.lead_time_s.CTU_p95.toFixed(0)} s</td>
      <td>${ui.tblDoor(r.doorway.passages_per_h, r.doorway.peak_passages_per_h.toFixed(0))}</td>
      <td>${stopBadge(r.stops)}</td>
    </tr>`;
  }).join('');
  return `<div tabindex="0" role="region" aria-labelledby="${id}-cap" class="table-wrapper">
    <table>
      <caption id="${id}-cap">${escapeHtml(caption)}</caption>
      <thead><tr>
        <th>${cols[0]}</th><th>${cols[1]}</th><th>${cols[2]}</th><th>${cols[3]}</th><th>${cols[4]}</th><th>${cols[5]}</th>
        <th>${cols[6]}</th><th>${cols[7]}</th><th>${cols[8]}</th><th title="${escapeHtml(ui.p95Title)}">${cols[9]}</th><th>${cols[10]}</th><th>${cols[11]}</th>
      </tr></thead>
      <tbody>${trs}</tbody>
    </table>
  </div>`;
}

function showSubPanel(tid) {
  activeSubTabId = tid;
  for (const el of document.querySelectorAll('#sens-panels .sub-panel')) {
    if (el.getAttribute('aria-labelledby') === tid) el.removeAttribute('hidden');
    else el.setAttribute('hidden', 'until-found');
  }
}

function buildStartupTable(rows) {
  const ui = tUI();
  const cols = ui.caps.q5StartupCols;
  const unitMin = ui.blkUnitMin;
  const trs = (rows || []).map(r => {
    const st = (r.aux && r.aux.startup) || {};
    const lr = st.line_ready_s || {};
    const mm = st.day1_missed_machines || {};
    const recCls = (!r.key && r.stops && r.stops.seeds_with_stop === 0) ? ' class="row-rec"' : '';
    const allM = ((st.all_lines_ready_s || 0) / 60).toFixed(1);
    const lrTxt = ['FUSER', 'CONVEYING ASSY', 'DLP', 'IMAGE']
      .map(u => `${((lr[u] || 0) / 60).toFixed(0)}`)
      .join(' / ') + ' ' + unitMin;
    const mmTxt = ['FUSER', 'CONVEYING ASSY', 'DLP', 'IMAGE']
      .map(u => `${(mm[u] || 0).toFixed(0)}`)
      .join(' / ');
    return `<tr${recCls}>
      <th>${escapeHtml(friendlyRowLabel(r.label, r.key))}</th>
      <td><b>${allM} ${unitMin}</b></td>
      <td>${lrTxt}</td>
      <td>${mmTxt}</td>
      <td>${(st.day1_stops || 0).toFixed(1)}</td>
      <td>${(st.day2to5_stops || 0).toFixed(1)}</td>
      <td>${(st.short_skus_cnt || 0).toFixed(0)} / 488</td>
    </tr>`;
  }).join('');
  return `<div tabindex="0" role="region" aria-labelledby="s-init-st-cap" class="table-wrapper">
    <table class="cal-table">
      <caption id="s-init-st-cap">${escapeHtml(ui.caps.q5StartupCap)}</caption>
      <thead><tr>${cols.map(c => `<th>${escapeHtml(c)}</th>`).join('')}</tr></thead>
      <tbody>${trs}</tbody>
    </table>
  </div>`;
}

function populateAnalytics() {
  const ui = tUI();
  const prevDetails = document.querySelector('#card-diff details');
  const diffOpen = prevDetails ? prevDetails.open : false;

  document.getElementById('card-packages').innerHTML = `
    <h2>${ui.pkgTitle}</h2>
    <p class="lead">${ui.pkgLead}</p>
    ${buildScenarioTable('pkg-tbl', ui.pkgCap, DES_REPORT.packages, 'CTU', '4line_recommended')}
    <p class="table-note">${ui.pkgNote}</p>`;

  const g = DES_REPORT.grids;
  const sn = DES_REPORT.sensitivity;
  const subDefs = [
    ['stab-grids', 'spanel-grids',
      buildScenarioTable('g-acr', ui.caps.acr, g.acr, 'ACR')
      + '<br>' + buildScenarioTable('g-ctu', ui.caps.ctu, g.ctu, 'CTU')
      + '<br>' + buildScenarioTable('g-agv', ui.caps.agv, g.agv, 'AGV')
      + '<br>' + buildScenarioTable('g-amm', ui.caps.amm, g.amm, 'AMM')],
    ['stab-q1', 'spanel-q1', buildScenarioTable('s-q1', ui.caps.q1, sn.q1_inbound, 'ACR')],
    ['stab-q2', 'spanel-q2', buildScenarioTable('s-q2', ui.caps.q2, sn.q2_conveyor, 'CTU')
      + `<p class="table-note">${ui.caps.q2Note}</p>`],
    ['stab-q3', 'spanel-q3', buildScenarioTable('s-q3', ui.caps.q3, sn.q3_agv, 'AGV')],
    ['stab-q4', 'spanel-q4', buildScenarioTable('s-q4', ui.caps.q4, sn.q4_ctu_availability, 'CTU')
      + `<p class="table-note">${ui.caps.q4Note}</p>`],
    ['stab-amm', 'spanel-amm', buildScenarioTable('s-amm', ui.caps.ammDet, sn.amm_details, 'AMM')],
    ['stab-init', 'spanel-init',
      buildScenarioTable('s-init', ui.caps.q5Init, sn.q5_init_stock || [], 'CTU', 'q5_init_steady')
      + '<br>' + buildStartupTable(sn.q5_init_stock || [])
      + (Array.isArray(sn.q7_hanazaki_pull) && sn.q7_hanazaki_pull.length
        ? '<br>' + buildScenarioTable(
            's-q7-pull',
            currentLang === 'ja'
              ? '作業台への箱配置トリガー検証（ORI-CON・非ORI-CON・CELL-CON 全3種統一）'
              : 'Đối chiếu cơ chế gọi hàng khi đặt thùng lên bàn thao tác (áp dụng cả 3 loại ORI-CON / 非ORI-CON / CELL-CON)',
            sn.q7_hanazaki_pull,
            'CTU'
          )
        : '')
      + `<p class="table-note">${ui.caps.q5Note}</p>`],
  ];
  const spWrap = document.getElementById('sens-panels');
  spWrap.innerHTML = subDefs.map(([tid, pid, content]) =>
    `<div class="sub-panel" role="tabpanel" id="${pid}" aria-labelledby="${tid}"${tid === activeSubTabId ? '' : ' hidden="until-found"'}><div class="sub-panel-inner">${content}</div></div>`
  ).join('');
  if (!sensTabWired) {
    const actSub = wireTablist(document.getElementById('sens-tablist'), showSubPanel);
    spWrap.addEventListener('beforematch', e => {
      const sp = e.target.closest('.sub-panel');
      if (sp) {
        const btn = document.getElementById(sp.getAttribute('aria-labelledby'));
        if (btn) actSub(btn, false);
      }
    });
    sensTabWired = true;
  }

  const cRows = DES_REPORT.calibration_fuser23.map(c => {
    const ref = c.flexsim_reference;
    const refTxt = ref.first_stop_s
      ? ui.calRefStop(ref.first_stop_s, ref.ctu_util_pct, ref.acr_util_pct)
      : ui.calRefOk(ref.trips_5d_log, ref.ctu_util_range_pct, ref.acr_util_range_pct);
    const equivTxt = c.ctu.flexsim_equiv_total_pct !== undefined
      ? ui.calEquiv(c.ctu.flexsim_equiv_total_pct, c.ctu.serial_home_cp_blocked_est_pct, c.acr.flexsim_equiv_total_pct)
      : ui.calNa;
    return `<tr>
      <th>${escapeHtml(friendlyRowLabel(c.label))}</th>
      <td>${c.n_acr} ACR, ${c.n_ctu} CTU</td>
      <td>${c.first_stop_s !== null ? ui.calStop(c.first_stop_s, escapeHtml(c.first_stop_part)) : ui.calNoStop}</td>
      <td>${ui.calTrips(c.trips_completed_5d, c.trips_per_shift)}</td>
      <td>CTU ${c.ctu.active_util_pct}%, ACR ${c.acr.active_util_pct}%</td>
      <td>${equivTxt}</td>
      <td>${escapeHtml(refTxt)}</td>
    </tr>`;
  }).join('');
  const cc = ui.calCols;
  document.getElementById('card-calibration').innerHTML = `
    <h2>${ui.calTitle}</h2>
    <p class="lead">${ui.calLead}</p>
    <div tabindex="0" role="region" aria-labelledby="cal-cap" class="table-wrapper">
      <table class="cal-table">
        <caption id="cal-cap">${ui.calCap}</caption>
        <thead><tr><th>${cc[0]}</th><th>${cc[1]}</th><th>${cc[2]}</th><th>${cc[3]}</th><th>${cc[4]}</th><th>${cc[5]}</th><th>${cc[6]}</th></tr></thead>
        <tbody>${cRows}</tbody>
      </table>
    </div>`;

  const d = DES_REPORT.excel_diff;
  const diffText = d.clean_verified ? ui.diffFixed : (d.conclusion || d.reason || '');
  document.getElementById('card-diff').innerHTML = `
    <details class="tech-details"${diffOpen ? ' open' : ''}>
      <summary>
        <span>${ui.diffTitle}</span>
        <span class="toggle-hint">${ui.diffToggle}</span>
      </summary>
      <div class="diff-banner">${escapeHtml(diffText)}</div>
      <div class="meta-row">
        <span>${ui.diffFile}: ${escapeHtml(d.new_file || '-')} (${(d.new_bytes || 0).toLocaleString('en-US')} byte)</span>
        <span>${ui.diffHash}: ${escapeHtml(d.new_sha256_16 || '-')}</span>
        <span>${ui.diffClean}: ${d.clean_verified ? 'OK (488 / 0 err / 0 ext)' : 'CHECK'}</span>
      </div>
    </details>`;
}

