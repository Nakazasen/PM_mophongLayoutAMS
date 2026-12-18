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
  currentRackPolicy3d = policy || 'flexible';
  if (typeof _commitStationsForActiveUnits === 'function') {
    _commitStationsForActiveUnits();
  } else if (instAuxRack) {
    const show = currentRackPolicy3d === 'flexible';
    instAuxRack.commit(show ? auxRackBaseCount : 0);
  }
}

function syncLineModeSwitch(sc) {
  const isFuser = Boolean(sc && (sc.fuser_only || (Array.isArray(sc.active_units) && sc.active_units.length === 1 && sc.active_units[0] === 'FUSER')));
  const b4 = document.getElementById('btn-mode-4line');
  const b1 = document.getElementById('btn-mode-fuser');
  if (b4) b4.setAttribute('aria-pressed', isFuser ? 'false' : 'true');
  if (b1) b1.setAttribute('aria-pressed', isFuser ? 'true' : 'false');
}

async function loadScenario(key) {
  const mySeq = ++scenarioLoadSeq;
  const sc = await ensureScenarioLoaded(key);
  if (!sc || mySeq !== scenarioLoadSeq) return;
  currentKey = key;
  const isFuser = Boolean(sc.fuser_only || (Array.isArray(sc.active_units) && sc.active_units.length === 1 && sc.active_units[0] === 'FUSER'));
  if (!isFuser && key !== 'custom_live') last4LineKey = key;
  if (selEl.value !== key) selEl.value = key;
  if (typeof applyLineScope3D === 'function') {
    applyLineScope3D(sc.active_units, isFuser, sc.rack_policy || 'flexible');
  } else {
    syncAuxRackVisibility(sc.rack_policy || 'flexible');
  }
  syncLineModeSwitch(sc);
  currentInvIdx = buildInvIndex(sc);
  currentVisIdx = buildVisualIndex(sc);
  lastInvSnapKey = '';
  lastInvSnap = null;
  if (typeof lastKanbanDomKey !== 'undefined') lastKanbanDomKey = '';
  currentShift = 0;
  const initMode = sc.init_stock_mode || 'steady';
  simTime = (initMode === 'zero' || initMode === 'one_box')
    ? 0
    : (sc.first_stop_s !== null ? Math.min(sc.horizon_s, Math.max(0, sc.first_stop_s - 400)) : 900);
  selectedVehicleId = sc.vehicles[0] ? sc.vehicles[0].id : null;
  if (!isFuser && currentInvIdx.byStation['CONVEYING ASSY|STD6']) {
    selectedStationKey = 'CONVEYING ASSY|STD6';
    selectedSkuIdx = currentInvIdx.byStation['CONVEYING ASSY|STD6'][0];
  } else if (isFuser && currentInvIdx.byStation['FUSER|STD1']) {
    selectedStationKey = 'FUSER|STD1';
    selectedSkuIdx = currentInvIdx.byStation['FUSER|STD1'][0];
  } else {
    const activeSet = currentInvIdx.activeUnits || new Set(['FUSER', 'CONVEYING ASSY', 'DLP', 'IMAGE']);
    const firstKey = Object.keys(currentInvIdx.byStation).find(k => activeSet.has(k.split('|')[0])) || Object.keys(currentInvIdx.byStation)[0] || null;
    selectedStationKey = firstKey;
    selectedSkuIdx = firstKey ? currentInvIdx.byStation[firstKey][0] : null;
  }
  const jumpBtn = document.getElementById('btn-jump-stop');
  jumpBtn.disabled = sc.first_stop_s === null;
  syncShiftButtons();
  map2dBgDirty = true;
  ganttDirty = true;
  rebuild3DVehicles();
  renderTelemetryStatic();
  renderFrame(true);
  if (typeof _syncMeeting17WithActiveScenario === 'function') {
    _syncMeeting17WithActiveScenario(key);
  } else if (typeof _refreshMeeting17VehStats === 'function') {
    _refreshMeeting17VehStats();
  }
}

document.querySelectorAll('#line-mode-switch [data-line-mode]').forEach(btn => {
  btn.addEventListener('click', e => {
    const mode = btn.dataset.lineMode;
    whatIfDirty = false;
    if (mode === 'fuser') {
      if (SCENARIO_KEYS.includes('fuser_only_lean')) {
        loadScenario('fuser_only_lean');
      } else {
        whatIfState.line_scope = 'fuser';
        whatIfState.n_acr = 4; whatIfState.n_ctu = 6; whatIfState.n_agv = 4; whatIfState.n_amm = 1;
        whatIfState.inbound = 75; whatIfState.ctu_avail = 0.95; whatIfState.line_wait_on_stockout = true;
        applyWhatIfToCurrentSim();
      }
    } else {
      const target = (last4LineKey && SCENARIO_KEYS.includes(last4LineKey)) ? last4LineKey : '4line_recommended';
      loadScenario(target);
    }
    releaseBtnFocusOnPointer(e);
  });
});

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
const btnToggleKanban = document.getElementById('btn-toggle-kanban');
if (btnToggleKanban) {
  btnToggleKanban.addEventListener('click', e => {
    showKanbanHud = !showKanbanHud;
    btnToggleKanban.setAttribute('aria-pressed', showKanbanHud ? 'true' : 'false');
    if (DES_TRACES && DES_TRACES.scenarios[currentKey]) renderKanbanPanel(DES_TRACES.scenarios[currentKey], true);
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

let sensTabActFn = null;
let meeting17Wired = false;
let m17RcScenarioKey = '4line_recommended';
let m17RcUnitFilter = 'ALL';
let m17RcExpandAll = false;
let m17VehFleetFilter = 'ALL';

function _resolveActiveMeeting17Record() {
  const isJa = currentLang === 'ja';
  const pkgs = (DES_REPORT && DES_REPORT.packages) || [];
  const sn = (DES_REPORT && DES_REPORT.sensitivity) || {};
  const q8 = sn.q8_fuser_vs_4line || [];
  const q9 = sn.q9_meeting1217_kaizen || [];
  const allRecs = [...pkgs, ...q8, ...q9];
  const fuserRec = q8.find(r => r && r.key === 'fuser_only_lean') || null;
  const pkgB = pkgs.find(p => p && p.key === '4line_recommended') || null;
  const isFuserActive = Boolean(currentKey === 'fuser_only_lean' || (typeof isFuserOnlyMode !== 'undefined' && isFuserOnlyMode));

  const labelFor = (rec, key) => {
    if (key === 'fuser_only_lean') return isJa ? 'FUSER単独 · 15台' : 'Chỉ 1 Line FUSER · 15 xe';
    if (key === '4line_lean') return isJa ? '案A · 51台' : 'Phương án A · 51 xe';
    if (key === '4line_recommended') return isJa ? '案B · 59台（推奨）' : 'Phương án B · 59 xe (Đề xuất)';
    if (key === '4line_robust') return isJa ? '案C · 67台' : 'Phương án C · 67 xe';
    if (rec && rec.label) return friendlyRowLabel(rec.label, key);
    return key || '';
  };

  if (currentKey === 'custom_live') {
    const curSc = (DES_TRACES && DES_TRACES.scenarios && DES_TRACES.scenarios.custom_live) || null;
    if (curSc) {
      return {
        rec: curSc,
        scenKey: 'custom_live',
        isFuser: Boolean(curSc.fuser_only || (Array.isArray(curSc.active_units) && curSc.active_units.length === 1 && curSc.active_units[0] === 'FUSER')),
        label: curSc.label || (isJa ? 'カスタム実行' : 'Mô phỏng tùy chỉnh'),
      };
    }
  }
  const exact = allRecs.find(r => r && r.key === currentKey) || null;
  if (exact) {
    return {
      rec: exact,
      scenKey: exact.key,
      isFuser: exact.key.startsWith('fuser_only_') || isFuserActive,
      label: labelFor(exact, exact.key),
    };
  }
  if (isFuserActive && fuserRec) {
    return { rec: fuserRec, scenKey: fuserRec.key, isFuser: true, label: labelFor(fuserRec, fuserRec.key) };
  }
  return { rec: pkgB, scenKey: '4line_recommended', isFuser: false, label: labelFor(pkgB, '4line_recommended') };
}

function _syncMeeting17WithActiveScenario(key) {
  const validRcKeys = new Set(['4line_recommended', '4line_lean', '4line_robust', 'fuser_only_lean']);
  if (validRcKeys.has(key)) {
    m17RcScenarioKey = key;
    m17RcUnitFilter = 'ALL';
    m17RcExpandAll = false;
  } else if (typeof isFuserOnlyMode !== 'undefined' && isFuserOnlyMode) {
    m17RcScenarioKey = 'fuser_only_lean';
    m17RcUnitFilter = 'ALL';
    m17RcExpandAll = false;
  }
  const m17Inner = document.querySelector('#spanel-meeting17 .sub-panel-inner');
  if (m17Inner && DES_REPORT && typeof buildMeeting17Panel === 'function') {
    m17Inner.innerHTML = buildMeeting17Panel();
    if (typeof _renderDistCalcResult === 'function') _renderDistCalcResult();
  } else if (typeof _refreshMeeting17VehStats === 'function') {
    _refreshMeeting17VehStats();
  }
}

function _resolveMeeting17VehStats() {
  const curSc = (DES_TRACES && DES_TRACES.scenarios && DES_TRACES.scenarios[currentKey]) || null;
  const active = _resolveActiveMeeting17Record();
  if (active.rec && Array.isArray(active.rec.vehicle_stats) && active.rec.vehicle_stats.length) {
    return { list: active.rec.vehicle_stats, scenKey: active.scenKey, label: active.label };
  }
  if (curSc && Array.isArray(curSc.vehicle_stats) && curSc.vehicle_stats.length) {
    return { list: curSc.vehicle_stats, scenKey: currentKey, label: active.label || curSc.label || currentKey };
  }
  const pkgs = (DES_REPORT && DES_REPORT.packages) || [];
  const pkgB = pkgs.find(p => p && p.key === '4line_recommended') || null;
  if (pkgB && Array.isArray(pkgB.vehicle_stats) && pkgB.vehicle_stats.length) {
    return {
      list: pkgB.vehicle_stats,
      scenKey: '4line_recommended',
      label: currentLang === 'ja' ? '案B · 59台（推奨）' : 'Phương án B · 59 xe (Đề xuất)',
    };
  }
  return { list: [], scenKey: currentKey || '4line_recommended', label: '' };
}

function _buildMeeting17VehStatsHtml() {
  const ui = tUI();
  const m17 = ui.meeting17;
  const isJa = currentLang === 'ja';
  const f1 = v => isJa ? Number(v || 0).toFixed(1) : Number(v || 0).toFixed(1).replace('.', ',');
  const f2 = v => isJa ? Number(v || 0).toFixed(2) : Number(v || 0).toFixed(2).replace('.', ',');
  const { list, scenKey, label } = _resolveMeeting17VehStats();
  const fleetOrder = { ACR: 0, CTU: 1, AGV: 2, AMM: 3 };
  const sortedAll = list.slice().sort((a, b) => {
    const fa = fleetOrder[a.fleet] ?? 9;
    const fb = fleetOrder[b.fleet] ?? 9;
    if (fa !== fb) return fa - fb;
    const na = parseInt(String(a.id || '').replace(/\D+/g, ''), 10) || 0;
    const nb = parseInt(String(b.id || '').replace(/\D+/g, ''), 10) || 0;
    return na - nb;
  });
  const counts = { ACR: 0, CTU: 0, AGV: 0, AMM: 0 };
  for (const v of sortedAll) {
    if (counts[v.fleet] !== undefined) counts[v.fleet] += 1;
  }
  if (m17VehFleetFilter !== 'ALL' && !counts[m17VehFleetFilter]) m17VehFleetFilter = 'ALL';
  const visible = m17VehFleetFilter === 'ALL'
    ? sortedAll
    : sortedAll.filter(v => v.fleet === m17VehFleetFilter);

  const fleetBtnsHtml = [
    `<button type="button" class="m17-rc-btn${m17VehFleetFilter === 'ALL' ? ' is-active' : ''}" data-m17-veh-fleet="ALL" aria-pressed="${m17VehFleetFilter === 'ALL' ? 'true' : 'false'}">${isJa ? 'すべて' : 'Tất cả'}<span class="rc-cnt">(${sortedAll.length})</span></button>`,
    ...FLEETS.map(fn => {
      const act = m17VehFleetFilter === fn;
      return `<button type="button" class="m17-rc-btn${act ? ' is-active' : ''}" data-m17-veh-fleet="${fn}" aria-pressed="${act ? 'true' : 'false'}">${fn}<span class="rc-cnt">(${counts[fn] || 0})</span></button>`;
    }),
  ].join('');

  const rowsHtml = visible.length
    ? visible.map(v => {
      const stg = typeof normalizeVehStageMin === 'function'
        ? normalizeVehStageMin(v)
        : {
          ld: Number(v.loaded_min || 0), em: Number(v.empty_min || 0),
          bk: Number(v.block_min || 0), op: Number(v.op_min || 0), ch: Number(v.charge_min || 0),
        };
      const utilVal = Number(v.active_util_pct || 0);
      const uCls = utilVal > 85 ? 'pill-crit' : (utilVal > 80 ? 'pill-warn' : 'pill-ok');
      return `<tr>
        <th><b>${escapeHtml(v.id)}</b></th>
        <td>${escapeHtml(v.fleet)}</td>
        <td><b>${f1(v.trips_day)}</b></td>
        <td>${f2(v.avg_batch)}</td>
        <td>${f1(v.cycle_avg_min)} / <b>${f1(v.cycle_p95_min)}</b> / ${f1(v.cycle_max_min)}</td>
        <td>${f2(stg.ld)} / ${f2(stg.em)} / <b>${f2(stg.bk)}</b> / ${f2(stg.op)} / ${f2(stg.ch)}</td>
        <td><span class="pill ${uCls}">${f1(utilVal)}%</span></td>
        <td><button type="button" class="btn-jump-3d" data-m17-follow-veh="${escapeHtml(v.id)}" data-m17-follow-scen="${escapeHtml(scenKey)}">${isJa ? '3D追従' : 'Theo xe 3D'}</button></td>
      </tr>`;
    }).join('')
    : `<tr><td colspan="8" style="text-align:center;color:var(--muted);padding:12px;">${isJa ? '個別車両データがありません（台数調整・対策を実行すると即時生成されます）' : 'Chưa có dữ liệu chi tiết từng xe (chạy mô phỏng trực tiếp để hiển thị ngay)'}</td></tr>`;

  const capTxt = label ? `${m17.sec2VehCap} — ${label}` : m17.sec2VehCap;
  return `
    <div class="m17-b4-toolbar">
      <div class="m17-rc-row">
        <span class="m17-rc-lbl">${isJa ? '車種フィルタ：' : 'Lọc đội xe:'}</span>
        ${fleetBtnsHtml}
      </div>
      <div class="m17-b4-meta">${escapeHtml(m17.sec2VehLead)}</div>
    </div>
    <div tabindex="0" role="region" aria-labelledby="m17-b4-cap" class="table-wrapper" style="max-block-size:420px;">
      <table class="cal-table" id="m17-b4-table">
        <caption id="m17-b4-cap">${escapeHtml(capTxt)}</caption>
        <thead><tr>${m17.sec2VehCols.map(c => `<th>${escapeHtml(c)}</th>`).join('')}</tr></thead>
        <tbody>${rowsHtml}</tbody>
      </table>
    </div>`;
}

function _refreshMeeting17VehStats() {
  const host = document.getElementById('m17-b4-body');
  if (host) host.innerHTML = _buildMeeting17VehStatsHtml();
}

function _getMeeting17RcScenario(key) {
  const pkgs = (DES_REPORT && DES_REPORT.packages) || [];
  const q8 = (DES_REPORT && DES_REPORT.sensitivity && DES_REPORT.sensitivity.q8_fuser_vs_4line) || [];
  const all = [...pkgs, ...q8];
  return all.find(r => r && r.key === key)
    || pkgs.find(r => r && r.key === '4line_recommended')
    || pkgs[0]
    || null;
}

function _buildMeeting17RootCauseHtml() {
  const ui = tUI();
  const m17 = ui.meeting17;
  const isJa = currentLang === 'ja';
  const f1 = v => isJa ? Number(v || 0).toFixed(1) : Number(v || 0).toFixed(1).replace('.', ',');
  const f2 = v => isJa ? Number(v || 0).toFixed(2) : Number(v || 0).toFixed(2).replace('.', ',');
  const unitBox = isJa ? '箱' : ' th';
  const unitM = isJa ? '分' : ' ph';

  const planDefs = [
    { key: '4line_recommended', vi: 'Phương án B · 59 xe (Đề xuất)', ja: '案B · 59台（推奨）' },
    { key: '4line_lean', vi: 'Phương án A · 51 xe', ja: '案A · 51台' },
    { key: '4line_robust', vi: 'Phương án C · 67 xe', ja: '案C · 67台' },
    { key: 'fuser_only_lean', vi: 'Chỉ 1 line FUSER · 15 xe', ja: 'FUSER 1ライン · 15台' },
  ];
  const validPlans = planDefs.map(d => ({ ...d, rec: _getMeeting17RcScenario(d.key) })).filter(d => d.rec && d.rec.key === d.key);
  let activePlan = validPlans.find(d => d.key === m17RcScenarioKey) || validPlans[0] || null;
  if (activePlan) m17RcScenarioKey = activePlan.key;
  const scRec = activePlan ? activePlan.rec : _getMeeting17RcScenario('4line_recommended');
  const rcKey = (scRec && scRec.key) || '4line_recommended';
  const rc = (scRec && scRec.aux && scRec.aux.root_cause) || { top_stop_skus: [], top_blocking_stations: [] };
  const allSkus = rc.top_stop_skus || [];
  const allBlk = rc.top_blocking_stations || [];

  const activeUnits = rcKey === 'fuser_only_lean'
    ? ['FUSER']
    : ['FUSER', 'CONVEYING ASSY', 'DLP', 'IMAGE'];
  if (m17RcUnitFilter !== 'ALL' && !activeUnits.includes(m17RcUnitFilter)) {
    m17RcUnitFilter = 'ALL';
  }

  const unitCounts = {};
  for (const u of activeUnits) unitCounts[u] = 0;
  for (const sk of allSkus) {
    if (Object.prototype.hasOwnProperty.call(unitCounts, sk.unit)) unitCounts[sk.unit] += 1;
  }

  const planBtnsHtml = validPlans.map(d => {
    const cnt = Number((d.rec.aux && d.rec.aux.root_cause && d.rec.aux.root_cause.total_fault_sku_count) || 0);
    const activeCls = d.key === rcKey ? ' is-active' : '';
    const lbl = isJa ? d.ja : d.vi;
    const cntTxt = isJa ? `(${cnt}品番)` : `(${cnt} mã)`;
    return `<button type="button" class="m17-rc-btn${activeCls}" data-m17-rc-scen="${escapeHtml(d.key)}" aria-pressed="${d.key === rcKey ? 'true' : 'false'}">${escapeHtml(lbl)}<span class="rc-cnt">${escapeHtml(cntTxt)}</span></button>`;
  }).join('');

  const lineBtnsHtml = [
    `<button type="button" class="m17-rc-btn${m17RcUnitFilter === 'ALL' ? ' is-active' : ''}" data-m17-rc-unit="ALL" aria-pressed="${m17RcUnitFilter === 'ALL' ? 'true' : 'false'}">${isJa ? '全ライン' : 'Tất cả'}<span class="rc-cnt">(${allSkus.length})</span></button>`,
    ...activeUnits.map(u => {
      const act = m17RcUnitFilter === u;
      return `<button type="button" class="m17-rc-btn${act ? ' is-active' : ''}" data-m17-rc-unit="${escapeHtml(u)}" aria-pressed="${act ? 'true' : 'false'}">${escapeHtml(u)}<span class="rc-cnt">(${unitCounts[u] || 0})</span></button>`;
    }),
  ].join('');

  const filteredSkus = m17RcUnitFilter === 'ALL' ? allSkus : allSkus.filter(s => s.unit === m17RcUnitFilter);
  const totalStopMin = filteredSkus.reduce((acc, s) => acc + Number(s.stop_min_day || 0), 0);
  const DEFAULT_TOP = 12;
  const showAll = m17RcExpandAll || filteredSkus.length <= DEFAULT_TOP;
  const visibleSkus = showAll ? filteredSkus : filteredSkus.slice(0, DEFAULT_TOP);
  const shownStopMin = visibleSkus.reduce((acc, s) => acc + Number(s.stop_min_day || 0), 0);
  const sharePct = totalStopMin > 1e-9 ? (shownStopMin * 100.0 / totalStopMin) : 100.0;

  let summaryTxt;
  if (filteredSkus.length === 0) {
    summaryTxt = isJa
      ? '選択中の案・ラインではライン停止を起こした品番はありません（0品番・0.0分/日）。'
      : 'Không có mã linh kiện nào gây dừng dây chuyền trong phương án / bộ lọc đang chọn (0 mã · 0,0 ph/ngày).';
  } else if (showAll) {
    summaryTxt = isJa
      ? `全 <b>${filteredSkus.length} / ${filteredSkus.length} 品番</b>を表示中（停止時間 <b>100%</b> · 合計 ${f1(totalStopMin)}${unitM}/日）`
      : `Đang hiện đủ <b>${filteredSkus.length} / ${filteredSkus.length} mã gây dừng</b> (<b>100%</b> tổng thời gian dừng · ${f1(totalStopMin)}${unitM}/ngày)`;
  } else {
    summaryTxt = isJa
      ? `上位 <b>${visibleSkus.length} / ${filteredSkus.length} 品番</b>を表示中 — 停止時間の <b>${f1(sharePct)}%</b>（${f1(shownStopMin)} / ${f1(totalStopMin)}${unitM}/日）`
      : `Đang hiện Top <b>${visibleSkus.length} / ${filteredSkus.length} mã gây dừng</b> — chiếm <b>${f1(sharePct)}%</b> tổng thời gian dừng (${f1(shownStopMin)} / ${f1(totalStopMin)}${unitM}/ngày)`;
  }

  const toggleBtnHtml = filteredSkus.length > DEFAULT_TOP
    ? `<button type="button" class="m17-rc-toggle-btn" id="btn-m17-rc-toggle">${showAll
      ? (isJa ? `上位 ${DEFAULT_TOP} 件に折りたたむ` : `Thu gọn Top ${DEFAULT_TOP}`)
      : (isJa ? `全 ${filteredSkus.length} 品番をすべて表示（100%）` : `Xem đủ tất cả ${filteredSkus.length} mã gây dừng (100%)`)}</button>`
    : '';

  const capMax = 11;
  const cellconMax = 3;
  const cSkuTrs = visibleSkus.length
    ? visibleSkus.map(sk => {
      const stB = Number(sk.station_ctu_agv_boxes || 0);
      const curL = Number(sk.cur_boxes_col_L || 1);
      const spare11 = Math.max(0, capMax - stB);
      const maxB11 = sk.mode === 'AMM'
        ? cellconMax
        : (sk.max_boxes_cap11 !== undefined
          ? Number(sk.max_boxes_cap11)
          : curL + spare11);
      const canTxt = sk.mode === 'AMM'
        ? (isJa ? `台上可（Cellcon最大 ${cellconMax}箱）` : `Trên bàn (tối đa ${cellconMax} Cellcon)`)
        : (stB < capMax
          ? (isJa ? `上限11箱内で可（残 +${spare11}箱）` : `Tăng được trong trần 11 th (còn +${spare11} th)`)
          : (isJa ? '11箱/K上限到達（代替策要）' : 'Chạm trần 11 th/K (cần đối sách)'));
      const canCls = (sk.mode === 'AMM' || stB < capMax) ? 'pill-ok' : 'pill-warn';
      const stKey = `${sk.unit}|${sk.std}`;
      return `<tr>
        <th><b>${escapeHtml(sk.part_no)}</b><span class="fast-sub">${escapeHtml(sk.part_name || '')}</span></th>
        <td>${escapeHtml(sk.unit)} · <b>${escapeHtml(sk.process_k || sk.std)}</b><span class="fast-sub">${escapeHtml(sk.std)}</span></td>
        <td>${escapeHtml(sk.mode)}</td>
        <td><b>${f2(sk.stop_min_day)}</b></td>
        <td>${f1(sk.stop_min_5d)}</td>
        <td>${curL}${unitBox}</td>
        <td>${stB} / ${capMax}</td>
        <td><b>${maxB11}${unitBox}</b></td>
        <td><span class="pill ${canCls}">${escapeHtml(canTxt)}</span></td>
        <td><button type="button" class="btn-jump-3d" data-m17-jump-st="${escapeHtml(stKey)}" data-m17-part="${escapeHtml(sk.part_no)}" data-m17-scen="${escapeHtml(rcKey)}">${isJa ? '3D確認' : 'Soi 3D'}</button></td>
      </tr>`;
    }).join('')
    : `<tr><td colspan="10" style="text-align:center;color:var(--muted);padding:12px;">${isJa ? '該当品番なし（停止ゼロ）' : 'Không có mã nào gây dừng dây chuyền (0 mã)'}</td></tr>`;

  const filteredBlk = m17RcUnitFilter === 'ALL' ? allBlk : allBlk.filter(b => b.unit === m17RcUnitFilter);
  const cBlkTrs = filteredBlk.length
    ? filteredBlk.slice(0, 10).map(st => {
      const firstK = String(st.pair_k || 'K1').split('/')[0].replace(/^K/i, '');
      const stKey = `${st.unit}|STD${firstK}`;
      return `<tr>
        <th>${escapeHtml(st.unit)}</th>
        <td><b>${escapeHtml(st.pair_k)}</b></td>
        <td><b>${f1(st.block_min_day)}</b></td>
        <td>${f1(st.agv_boxes_day)}</td>
        <td>${f1(st.ctu_boxes_day)}</td>
        <td>${st.hot_agv_part ? `${escapeHtml(st.hot_agv_part)} (${escapeHtml(st.hot_agv_k || '')} · ${f1(st.hot_agv_boxes_day)} ${isJa ? '箱/日' : 'th/ngày'})` : '—'}</td>
        <td><button type="button" class="btn-jump-3d" data-m17-jump-st="${escapeHtml(stKey)}" data-m17-part="${escapeHtml(st.hot_agv_part || '')}" data-m17-scen="${escapeHtml(rcKey)}">${isJa ? '3D確認' : 'Soi 3D'}</button></td>
      </tr>`;
    }).join('')
    : `<tr><td colspan="7" style="text-align:center;color:var(--muted);padding:10px;">${isJa ? '該当する渋滞工程ペアなし' : 'Không có cặp K nào bị kẹt trong bộ lọc đang chọn'}</td></tr>`;

  const planLbl = activePlan ? (isJa ? activePlan.ja : activePlan.vi) : rcKey;
  const totalDenom = rcKey === 'fuser_only_lean' ? 127 : 488;
  const c1Cap = isJa
    ? `${m17.sec3SkuCap} — ${planLbl}（全停止要因 ${allSkus.length} / ${totalDenom} 品番）`
    : `${m17.sec3SkuCap} — ${planLbl} (tổng ${allSkus.length} / ${totalDenom} mã phát sinh dừng)`;
  const c2Cap = `${m17.sec3BlkCap} — ${planLbl}`;

  return `
    <div class="m17-rc-toolbar">
      <div class="m17-rc-row">
        <span class="m17-rc-lbl">${isJa ? '対象案：' : 'Phương án:'}</span>
        ${planBtnsHtml}
      </div>
      <div class="m17-rc-row">
        <span class="m17-rc-lbl">${isJa ? 'ライン絞込：' : 'Lọc theo line:'}</span>
        ${lineBtnsHtml}
      </div>
    </div>
    <div class="m17-rc-summary-bar">
      <span id="m17-rc-summary">${summaryTxt}</span>
      ${toggleBtnHtml}
    </div>
    <div tabindex="0" role="region" aria-labelledby="m17-c1-cap" class="table-wrapper" style="max-block-size:${showAll ? '540px' : '440px'};">
      <table class="cal-table" id="m17-c1-table">
        <caption id="m17-c1-cap">${escapeHtml(c1Cap)}</caption>
        <thead><tr>${m17.sec3SkuCols.map(c => `<th>${escapeHtml(c)}</th>`).join('')}</tr></thead>
        <tbody>${cSkuTrs}</tbody>
      </table>
    </div>
    <br>
    <div tabindex="0" role="region" aria-labelledby="m17-c2-cap" class="table-wrapper">
      <table class="cal-table" id="m17-c2-table">
        <caption id="m17-c2-cap">${escapeHtml(c2Cap)}</caption>
        <thead><tr>${m17.sec3BlkCols.map(c => `<th>${escapeHtml(c)}</th>`).join('')}</tr></thead>
        <tbody>${cBlkTrs}</tbody>
      </table>
    </div>`;
}

function _refreshMeeting17RootCause() {
  const host = document.getElementById('m17-rc-body');
  if (host) host.innerHTML = _buildMeeting17RootCauseHtml();
}

function _findSkuIdxByPartNo(partNo) {
  if (!partNo || !DES_TRACES || !Array.isArray(DES_TRACES.skus)) return null;
  for (let i = 0; i < DES_TRACES.skus.length; i++) {
    if (DES_TRACES.skus[i][0] === partNo) return i;
  }
  return null;
}

function openMeeting17Section(anchorId) {
  const tabAn = document.getElementById('tab-analytics');
  if (tabAn) activateMainTab(tabAn, false);
  const subBtn = document.getElementById('stab-meeting17');
  if (subBtn && sensTabActFn) sensTabActFn(subBtn, false);
  else showSubPanel('stab-meeting17');
  if (anchorId) {
    requestAnimationFrame(() => {
      const target = document.getElementById(anchorId);
      if (target && target.scrollIntoView) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  }
}

function _renderDistCalcResult() {
  const outEl = document.getElementById('m17-dist-calc-out');
  if (!outEl) return;
  const isJa = currentLang === 'ja';
  const f1 = v => isJa ? Number(v).toFixed(1) : Number(v).toFixed(1).replace('.', ',');
  const f2 = v => isJa ? Number(v).toFixed(2) : Number(v).toFixed(2).replace('.', ',');
  const mode = (document.getElementById('dc-mode') && document.getElementById('dc-mode').value) || 'CTU';
  const distM = Math.max(10, Math.min(400, Number((document.getElementById('dc-dist') && document.getElementById('dc-dist').value) || 120)));
  const usage = Math.max(0.1, Number((document.getElementById('dc-usage') && document.getElementById('dc-usage').value) || 2));
  const qtyBox = Math.max(1, Number((document.getElementById('dc-qty') && document.getElementById('dc-qty').value) || 20));
  const mult = Math.max(0, Math.min(12, Number((document.getElementById('dc-mult') && document.getElementById('dc-mult').value) || 2)));
  const taktS = 115.0;
  const speedMPerMin = mode === 'CTU' ? 30.0 : 25.0;
  const spd = speedMPerMin / 60.0;
  const goS = (mode === 'AGV' ? Math.max(40, distM) : distM) / spd;
  const baseLt = mode === 'CTU'
    ? (340.0 + 194.0 + 13.0 + goS + 13.0)
    : (mode === 'AGV' ? (300.0 + goS + 100.0) : (goS + 5.0 * 127.0));
  const modeIdx = mode === 'CTU' ? 0 : (mode === 'AGV' ? 1 : 2);
  const secPerBox = (qtyBox / usage) * taktS;
  const pol = computeSkuPullPolicyJS(modeIdx, usage, qtyBox, secPerBox, baseLt, {
    taktS, pullTriggerMode: 'box_place', rackPolicy: 'flexible', delayMarginTakts: mult,
    acrCycleS: 340.0, agvBatchWinS: 300.0, ctuAvail: 0.95,
  });
  const trigLt = baseLt + mult * taktS;
  const unitMin = isJa ? '分' : ' ph';
  const unitBox = isJa ? '箱' : ' thùng';
  const unitPcs = isJa ? '個' : ' pcs';
  outEl.innerHTML = isJa
    ? `<span class="dist-calc-pill">速度 (${mode}): <b>${speedMPerMin} m/分</b></span>
       <span class="dist-calc-pill">基本供給: <b>${f2(baseLt / 60)}${unitMin}</b></span>
       <span class="dist-calc-pill">＋${f1(mult)}×タクト基準: <b>${f2(trigLt / 60)}${unitMin}</b></span>
       <span class="dist-calc-pill">呼出発注点: <b>≤ ${f1(pol.rop)} ${unitPcs}</b></span>
       <span class="dist-calc-pill">ライン上保持: <b>${pol.maxB}${unitBox}</b></span>
       <span class="dist-calc-pill">1箱消費: <b>${f1(secPerBox / 60)}${unitMin}</b></span>`
    : `<span class="dist-calc-pill">Tốc độ (${mode}): <b>${speedMPerMin} m/phút</b></span>
       <span class="dist-calc-pill">Đường thông: <b>${f2(baseLt / 60)}${unitMin}</b></span>
       <span class="dist-calc-pill">Ngưỡng +${f1(mult)}×Takt: <b>${f2(trigLt / 60)}${unitMin}</b></span>
       <span class="dist-calc-pill">Ngưỡng gọi hàng: <b>≤ ${f1(pol.rop)}${unitPcs}</b></span>
       <span class="dist-calc-pill">Số thùng trên line: <b>${pol.maxB}${unitBox}</b></span>
       <span class="dist-calc-pill">1 thùng chạy hết: <b>${f1(secPerBox / 60)}${unitMin}</b></span>`;
}

function buildMeeting17Panel() {
  const ui = tUI();
  const m17 = ui.meeting17;
  const isJa = currentLang === 'ja';
  const f1 = v => isJa ? Number(v || 0).toFixed(1) : Number(v || 0).toFixed(1).replace('.', ',');
  const f2 = v => isJa ? Number(v || 0).toFixed(2) : Number(v || 0).toFixed(2).replace('.', ',');
  const sn = (DES_REPORT && DES_REPORT.sensitivity) || {};
  const pkgs = (DES_REPORT && DES_REPORT.packages) || [];
  const q8 = sn.q8_fuser_vs_4line || [];
  const q9 = sn.q9_meeting1217_kaizen || [];
  const theory = (DES_REPORT && DES_REPORT.delivery_time_theory_min) || {};
  const distPol = (DES_REPORT && DES_REPORT.distance_policy_by_line) || {};

  const pkgA = pkgs.find(p => p.key === '4line_lean');
  const pkgB = pkgs.find(p => p.key === '4line_recommended');
  const pkgC = pkgs.find(p => p.key === '4line_robust');
  const fuser15 = q8.find(r => r.key === 'fuser_only_lean') || q8[1] || q8[0];
  const unitM = isJa ? '分' : ' ph';
  const unitBox = isJa ? '箱' : ' th';

  // Table A1: 1-line FUSER vs 4-line real Line-Stop production
  const compRows = [];
  for (const r of q8) compRows.push(r);
  if (pkgA) compRows.push(pkgA);
  if (pkgB) compRows.push(pkgB);
  if (pkgC) compRows.push(pkgC);

  const fmtLineCell = (lp, u) => {
    const info = lp && lp[u];
    if (!info || !info.active) return '<span style="color:var(--muted)">—</span>';
    const act = info.actual_day_mean;
    const stopM = info.stoptime_min_day_mean;
    const cls = act >= 235 ? 'pill-ok' : (act >= 225 ? 'pill-warn' : 'pill-crit');
    return `<span class="pill ${cls}">${f1(act)}</span><span class="fast-sub">${f1(stopM)}${unitM}</span>`;
  };
  const aTrs = compRows.map(r => {
    const fl = r.fleet || {};
    const lp = r.line_production || {};
    const actUnits = ['FUSER', 'CONVEYING ASSY', 'DLP', 'IMAGE'].filter(u => lp[u] && lp[u].active);
    const avgStopMin = actUnits.length
      ? actUnits.reduce((s, u) => s + Number(lp[u].stoptime_min_day_mean || 0), 0) / actUnits.length
      : 0;
    const avgStopCnt = actUnits.length
      ? actUnits.reduce((s, u) => s + Number(lp[u].stop_events_day_mean || 0), 0) / actUnits.length
      : 0;
    const maxSingle = actUnits.length
      ? Math.max(...actUnits.map(u => Number(lp[u].max_single_stop_min || 0)))
      : 0;
    const sum5d = actUnits.length
      ? actUnits.map(u => `${u === 'CONVEYING ASSY' ? 'C' : u[0]}:${Math.round(lp[u].actual_5d_mean || 0)}`).join(' · ')
      : '—';
    const ctuBlk = Number((r.states_pct && r.states_pct.CTU && r.states_pct.CTU.Blocked) || 0);
    const agvBlk = Number((r.states_pct && r.states_pct.AGV && r.states_pct.AGV.Blocked) || 0);
    const recCls = (r.key === 'fuser_only_lean' || r.key === '4line_recommended') ? ' class="row-rec"' : '';
    return `<tr${recCls}>
      <th>${escapeHtml(friendlyRowLabel(r.label, r.key))}</th>
      <td>${fl.ACR} / ${fl.CTU} / ${fl.AGV} / ${fl.AMM}</td>
      <td>${f1(ctuBlk)}% / ${f1(agvBlk)}%</td>
      <td><b>${f1(avgStopMin)}${unitM}</b><span class="fast-sub">${f1(avgStopCnt)} ${isJa ? '回' : 'lần'} · max ${f1(maxSingle)}${unitM}</span></td>
      <td>${fmtLineCell(lp, 'FUSER')}</td>
      <td>${fmtLineCell(lp, 'CONVEYING ASSY')}</td>
      <td>${fmtLineCell(lp, 'DLP')}</td>
      <td>${fmtLineCell(lp, 'IMAGE')}</td>
      <td style="font-size:10.5px">${escapeHtml(sum5d)}</td>
    </tr>`;
  }).join('');

  // Table A2: Concrete Line-Stop Event Log synced to ACTIVE scenario (1-line FUSER / PA A / PA B / PA C / custom)
  const activeM17 = _resolveActiveMeeting17Record();
  const activeRec = activeM17.rec || pkgB;
  const activeKey = activeM17.scenKey || '4line_recommended';
  const activeLbl = activeM17.label || (isJa ? '案B · 59台' : 'PA B · 59 xe');
  const rc = (activeRec && activeRec.aux && activeRec.aux.root_cause) || { top_stop_skus: [], top_blocking_stations: [], line_stop_log: [] };
  const stopLog = (rc.line_stop_log || []).filter(ev => !activeM17.isFuser || ev.unit === 'FUSER');
  const shiftSRef = 27370;
  const a2SummaryTitle = isJa
    ? `具体的なライン停止イベント履歴（${activeLbl} · 5日間 · 行クリックで3Dの該当秒・工程へジャンプ）`
    : `Nhật ký từng đợt dừng dây chuyền cụ thể (${activeLbl} · 5 ngày · bấm vào dòng để nhảy tới đúng giây & trạm trên 3D)`;
  const a2Trs = stopLog.slice(0, 40).map(ev => {
    const sh = Math.max(0, (ev.day || 1) - 1);
    const inSh = Math.max(0, Number(ev.t_start_s || 0) - sh * shiftSRef);
    const clk = activeToWallClock(inSh);
    const stKey = `${ev.unit}|${ev.std}`;
    return `<tr class="row-jump" data-m17-stop-t="${ev.t_start_s}" data-m17-stop-scen="${escapeHtml(activeKey)}" data-m17-st="${escapeHtml(stKey)}" data-m17-part="${escapeHtml(ev.part_no)}">
      <th>${isJa ? `${ev.day}日目` : `N${ev.day}`} · ${clk}</th>
      <td><b>${escapeHtml(ev.unit)}</b></td>
      <td>${escapeHtml(ev.process_k || ev.std)} (${escapeHtml(ev.std)})</td>
      <td><b>${escapeHtml(ev.part_no)}</b></td>
      <td>${escapeHtml(ev.mode)}</td>
      <td><b>${f2(ev.dur_min)}${unitM}</b></td>
      <td><button type="button" class="btn-jump-3d" data-m17-stop-t="${ev.t_start_s}" data-m17-stop-scen="${escapeHtml(activeKey)}" data-m17-st="${escapeHtml(stKey)}" data-m17-part="${escapeHtml(ev.part_no)}">${isJa ? '3D再現' : 'Tua 3D'}</button></td>
    </tr>`;
  }).join('');

  // Table B1: CTU / AMM / AGV delivery times in MINUTES (Theory vs 1-line FUSER vs 4-line PA B)
  const th4 = theory['4line'] || {};
  const d1 = (fuser15 && fuser15.delivery_time_min) || {};
  const d4 = (pkgB && pkgB.delivery_time_min) || {};
  const bTrs = ['CTU', 'AGV', 'AMM'].map(mode => {
    const tM = th4[mode] || {};
    const fM = d1[mode] || {};
    const pM = d4[mode] || {};
    return `<tr>
      <th><b>${mode}</b></th>
      <td>${f2(tM.lead_avg_min)}${unitM} / <b>${f2(tM.lead_plus_2takt_avg_min)}${unitM}</b></td>
      <td>${f2(fM.lead_avg_min)} / <b>${f2(fM.lead_p95_min)}</b> / ${f2(fM.lead_max_min)}${unitM}</td>
      <td>${f2(pM.lead_avg_min)} / <b>${f2(pM.lead_p95_min)}</b> / ${f2(pM.lead_max_min)}${unitM}</td>
      <td>${f2(tM.cycle_avg_min)}${unitM}</td>
      <td>${f2(fM.cycle_avg_min)} / <b>${f2(fM.cycle_p95_min)}</b>${unitM}</td>
      <td>${f2(pM.cycle_avg_min)} / <b>${f2(pM.cycle_p95_min)}</b>${unitM}</td>
    </tr>`;
  }).join('');

  // Table B2: Per-line delivery minutes synced to ACTIVE scenario (1 line for FUSER-only, 4 lines otherwise)
  const dByLine = (activeRec && activeRec.delivery_time_by_line_min) || (pkgB && pkgB.delivery_time_by_line_min) || {};
  const b2Lines = activeM17.isFuser ? ['FUSER'] : ['FUSER', 'DLP', 'CONVEYING ASSY', 'IMAGE'];
  const fmtModeLine = (mObj) => {
    if (!mObj || !mObj.n) return '<span style="color:var(--muted)">—</span>';
    return `${f2(mObj.lead_avg_min)} / <b>${f2(mObj.lead_p95_min)}</b> / ${f2(mObj.lead_max_min)}${unitM}`;
  };
  const b2Trs = b2Lines.map(u => {
    const uObj = dByLine[u] || {};
    return `<tr>
      <th><b>${escapeHtml(u)}</b></th>
      <td>${fmtModeLine(uObj.CTU)}</td>
      <td>${fmtModeLine(uObj.AGV)}</td>
      <td>${fmtModeLine(uObj.AMM)}</td>
    </tr>`;
  }).join('');

  // Table B3: Per-trip stage breakdown in MINUTES synced to ACTIVE scenario
  const stg = (activeRec && activeRec.delivery_stage_min) || (pkgB && pkgB.delivery_stage_min) || {};
  const b3Trs = ['ACR', 'CTU', 'AGV', 'AMM'].filter(fn => stg[fn]).map(fn => {
    const s = stg[fn];
    return `<tr>
      <th><b>${fn}</b></th>
      <td>${f2(s.loaded_min)}</td>
      <td>${f2(s.empty_min)}</td>
      <td><b>${f2(s.track_block_min)}</b></td>
      <td>${f2(s.batch_wait_min)}</td>
      <td>${f2(s.minor_stop_min)}</td>
      <td>${f2(s.load_unload_min)}</td>
      <td>${f2(s.charge_min)}</td>
      <td><b>${f2(s.cycle_total_min)}${unitM}</b></td>
      <td>${f2(s.boxes_per_trip)} · ${f1(s.trips_per_day)}</td>
    </tr>`;
  }).join('');

  // Table C1 & C2 rendered dynamically via _buildMeeting17RootCauseHtml() (Plan selector + Line filter + 100% expand toggle + hard 10-box/K cap)
  const rcBodyHtml = _buildMeeting17RootCauseHtml();

  // Table D1: Distance -> +2xTakt threshold by line
  const dDistRows = [];
  for (const u of ['FUSER', 'DLP', 'CONVEYING ASSY', 'IMAGE']) {
    const uPol = distPol[u] || {};
    for (const mode of ['CTU', 'AGV', 'AMM']) {
      const m = uPol[mode];
      if (!m) continue;
      dDistRows.push(`<tr>
        <th><b>${escapeHtml(u)}</b></th>
        <td>${mode}</td>
        <td>${m.sku_count}</td>
        <td>${f1(m.go_avg_m)} / ${f1(m.go_max_m)} m</td>
        <td>${f2(m.theory_lt_avg_min)}${unitM}</td>
        <td><b>${f2(m.trig_2takt_avg_min)}${unitM}</b></td>
        <td><b>${m.boxes_on_line}${unitBox}</b></td>
        <td>${m.multi_box_skus}</td>
      </tr>`);
    }
  }

  // Table E: Full Kaizen Tree + Countermeasures 1 & 2 Comparison
  const eRows = [];
  if (pkgB) eRows.push({ ...pkgB, _tierLabel: isJa ? '段階0 — 現行基準（+2×タクト維持 · 案B 59台）' : 'Tầng 0 — Chuẩn hiện tại (+2×Takt · PA B 59 xe)' });
  for (const r of q9) eRows.push(r);
  const eTrs = eRows.map(r => {
    const lp = r.line_production || {};
    const dt = (r.delivery_time_min && r.delivery_time_min.CTU) || {};
    const ctuBlk = Number((r.states_pct && r.states_pct.CTU && r.states_pct.CTU.Blocked) || 0);
    const lbl = r._tierLabel || friendlyRowLabel(r.label, r.key);
    const recCls = (r.key === 'kaizen_tier2_combo' || r.key === 'ds_combo_ds1_ds2' || r.key === 'ds_combo_ds2_bay') ? ' class="row-rec"' : '';
    return `<tr${recCls}>
      <th>${escapeHtml(lbl)}</th>
      <td><b>${f1(ctuBlk)}%</b></td>
      <td>${f2(dt.lead_avg_min)} / <b>${f2(dt.lead_p95_min)}</b></td>
      <td>${fmtLineCell(lp, 'FUSER')}</td>
      <td>${fmtLineCell(lp, 'CONVEYING ASSY')}</td>
      <td>${fmtLineCell(lp, 'DLP')}</td>
      <td>${fmtLineCell(lp, 'IMAGE')}</td>
    </tr>`;
  }).join('');

  return `
    <div id="m17-sec-prod">
      <h3 style="margin:6px 0 4px;font-size:13px;">${escapeHtml(m17.sec1Title)}</h3>
      <p class="lead" style="margin-block-end:6px;">${escapeHtml(m17.sec1Lead)}</p>
      <div tabindex="0" role="region" aria-labelledby="m17-a-cap" class="table-wrapper">
        <table class="cal-table">
          <caption id="m17-a-cap">${escapeHtml(m17.sec1Title)}</caption>
          <thead><tr>${m17.sec1Cols.map(c => `<th>${escapeHtml(c)}</th>`).join('')}</tr></thead>
          <tbody>${aTrs}</tbody>
        </table>
      </div>
      <details class="tech-details" id="m17-stop-log-details" style="margin-block-start:8px;padding:8px 10px;border:1px solid var(--border);border-radius:7px;background:var(--surface-alt);">
        <summary><span>${escapeHtml(a2SummaryTitle)} (${stopLog.length})</span><span class="toggle-hint">${isJa ? 'クリックで展開' : 'Bấm để mở'}</span></summary>
        ${a2Trs ? `<div tabindex="0" role="region" class="table-wrapper" style="max-block-size:280px;">
          <table class="cal-table" id="m17-a2-table">
            <thead><tr>${m17.sec1LogCols.map(c => `<th>${escapeHtml(c)}</th>`).join('')}</tr></thead>
            <tbody>${a2Trs}</tbody>
          </table>
        </div>` : `<div style="padding:8px 4px;font-size:11.5px;color:var(--ok);font-weight:600;">${isJa ? 'このシナリオの5日間再生シードではライン停止が発生していません。' : 'Không ghi nhận đợt dừng dây chuyền nào trong chuỗi phát lại 5 ngày của kịch bản này.'}</div>`}
      </details>
    </div>
    <br>
    <div id="m17-sec-delivery">
      <h3 style="margin:6px 0 4px;font-size:13px;">${escapeHtml(m17.sec2Title)}</h3>
      <p class="lead" style="margin-block-end:6px;">${escapeHtml(m17.sec2Lead)}</p>
      <div tabindex="0" role="region" aria-labelledby="m17-b-cap" class="table-wrapper">
        <table class="cal-table">
          <caption id="m17-b-cap">${escapeHtml(m17.sec2Title)}</caption>
          <thead><tr>${m17.sec2Cols.map(c => `<th>${escapeHtml(c)}</th>`).join('')}</tr></thead>
          <tbody>${bTrs}</tbody>
        </table>
      </div>
      ${b2Trs ? `<br><div tabindex="0" role="region" aria-labelledby="m17-b2-cap" class="table-wrapper">
        <table class="cal-table">
          <caption id="m17-b2-cap">${escapeHtml(m17.sec2LineCap)} — ${escapeHtml(activeLbl)}</caption>
          <thead><tr>${m17.sec2LineCols.map(c => `<th>${escapeHtml(c)}</th>`).join('')}</tr></thead>
          <tbody>${b2Trs}</tbody>
        </table>
      </div>` : ''}
      ${b3Trs ? `<br><div tabindex="0" role="region" aria-labelledby="m17-b3-cap" class="table-wrapper">
        <table class="cal-table">
          <caption id="m17-b3-cap">${escapeHtml(m17.sec2StageCap)} — ${escapeHtml(activeLbl)}</caption>
          <thead><tr>${m17.sec2StageCols.map(c => `<th>${escapeHtml(c)}</th>`).join('')}</tr></thead>
          <tbody>${b3Trs}</tbody>
        </table>
      </div>` : ''}
      <br>
      <div id="m17-b4-body">${_buildMeeting17VehStatsHtml()}</div>
    </div>
    <br>
    <div id="m17-sec-rootcause">
      <h3 style="margin:6px 0 4px;font-size:13px;">${escapeHtml(m17.sec3Title)}</h3>
      <p class="lead" style="margin-block-end:6px;">${escapeHtml(m17.sec3Lead)}</p>
      <div id="m17-rc-body">${rcBodyHtml}</div>
      <div class="m17-alt-box">
        <h4>${escapeHtml(m17.sec3AltTitle)}</h4>
        <ul>${(m17.sec3AltItems || []).map(it => `<li>${escapeHtml(it)}</li>`).join('')}</ul>
        <button type="button" class="whatif-run-btn" data-m17-open-cm="1">${escapeHtml(m17.sec3AltBtn)}</button>
      </div>
    </div>
    <br>
    <div id="m17-sec-distance">
      <h3 style="margin:6px 0 4px;font-size:13px;">${escapeHtml(m17.sec4DistTitle)}</h3>
      <p class="lead" style="margin-block-end:6px;">${escapeHtml(m17.sec4DistLead)}</p>
      ${dDistRows.length ? `<div tabindex="0" role="region" aria-labelledby="m17-dist-cap" class="table-wrapper">
        <table class="cal-table">
          <caption id="m17-dist-cap">${escapeHtml(m17.sec4DistTitle)}</caption>
          <thead><tr>${m17.sec4DistCols.map(c => `<th>${escapeHtml(c)}</th>`).join('')}</tr></thead>
          <tbody>${dDistRows.join('')}</tbody>
        </table>
      </div>` : ''}
      <div class="dist-calc-box" id="m17-dist-calc">
        <div style="font-size:12px;font-weight:700;margin-block-end:6px;">${isJa ? '距離・入数 → 発注基準＆箱数 簡易試算（CTU 30 m/分・AGV/AMM 25 m/分・タクト115秒）' : 'Tính thử nhanh: Quãng đường & đóng gói → Ngưỡng gọi hàng & số thùng trên line (CTU 30 m/phút · AGV/AMM 25 m/phút · Takt 115 s)'}</div>
        <div class="dist-calc-grid">
          <div class="whatif-field"><label for="dc-mode">${isJa ? '車種' : 'Loại xe'}</label><select id="dc-mode"><option value="CTU">CTU</option><option value="AGV">AGV</option><option value="AMM">AMM</option></select></div>
          <div class="whatif-field"><label for="dc-dist">${isJa ? '往路距離 (m)' : 'Quãng đường đi (m)'}</label><input type="number" id="dc-dist" value="145" min="10" max="350" step="5"></div>
          <div class="whatif-field"><label for="dc-usage">${isJa ? '使用数 (個/台)' : 'Tiêu thụ (pcs/máy)'}</label><input type="number" id="dc-usage" value="2" min="0.5" max="100" step="0.5"></div>
          <div class="whatif-field"><label for="dc-qty">${isJa ? '入数 (個/箱)' : 'Đóng gói (pcs/thùng)'}</label><input type="number" id="dc-qty" value="20" min="1" max="5000" step="1"></div>
          <div class="whatif-field"><label for="dc-mult">${isJa ? '余裕倍率 (×タクト)' : 'Hệ số kẹt & lỗi (×Takt)'}</label><input type="number" id="dc-mult" value="2" min="0" max="10" step="1"></div>
        </div>
        <div class="dist-calc-out" id="m17-dist-calc-out"></div>
      </div>
    </div>
    <br>
    <div id="m17-sec-kaizen">
      <h3 style="margin:6px 0 4px;font-size:13px;">${escapeHtml(m17.sec4Title)}</h3>
      <p class="lead" style="margin-block-end:6px;">${escapeHtml(m17.sec4Lead)}</p>
      <div tabindex="0" role="region" aria-labelledby="m17-d-cap" class="table-wrapper">
        <table class="cal-table">
          <caption id="m17-d-cap">${escapeHtml(m17.sec4Title)}</caption>
          <thead><tr>${m17.sec4Cols.map(c => `<th>${escapeHtml(c)}</th>`).join('')}</tr></thead>
          <tbody>${eTrs}</tbody>
        </table>
      </div>
      <p class="table-note">${escapeHtml(m17.sec4Note)}</p>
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
    ['stab-meeting17', 'spanel-meeting17', buildMeeting17Panel()],
  ];
  const spWrap = document.getElementById('sens-panels');
  spWrap.innerHTML = subDefs.map(([tid, pid, content]) =>
    `<div class="sub-panel" role="tabpanel" id="${pid}" aria-labelledby="${tid}"${tid === activeSubTabId ? '' : ' hidden="until-found"'}><div class="sub-panel-inner">${content}</div></div>`
  ).join('');
  if (!sensTabWired) {
    sensTabActFn = wireTablist(document.getElementById('sens-tablist'), showSubPanel);
    spWrap.addEventListener('beforematch', e => {
      const sp = e.target.closest('.sub-panel');
      if (sp) {
        const btn = document.getElementById(sp.getAttribute('aria-labelledby'));
        if (btn && sensTabActFn) sensTabActFn(btn, false);
      }
    });
    sensTabWired = true;
  }
  _renderDistCalcResult();
  if (!meeting17Wired) {
    spWrap.addEventListener('click', async e => {
      const vehFleetBtn = e.target.closest('[data-m17-veh-fleet]');
      if (vehFleetBtn) {
        m17VehFleetFilter = vehFleetBtn.dataset.m17VehFleet || 'ALL';
        _refreshMeeting17VehStats();
        return;
      }
      const followVehBtn = e.target.closest('[data-m17-follow-veh]');
      if (followVehBtn) {
        const vehId = followVehBtn.dataset.m17FollowVeh;
        const targetScen = followVehBtn.dataset.m17FollowScen || '';
        whatIfDirty = false;
        activateMainTab(document.getElementById('tab-3d'), false);
        if (targetScen && DES_TRACES && DES_TRACES.scenarios && DES_TRACES.scenarios[targetScen] && currentKey !== targetScen) {
          await loadScenario(targetScen);
        }
        selectedVehicleId = vehId;
        ganttDirty = true;
        renderFrame(true);
        if (typeof startFollowVehicle === 'function') {
          startFollowVehicle(vehId, (typeof followCam !== 'undefined' && followCam && followCam.pov) ? followCam.pov : '3rd');
        } else if (lastEvalMap && lastEvalMap[vehId] && typeof focusCameraOn === 'function') {
          focusCameraOn(lastEvalMap[vehId].x, lastEvalMap[vehId].z, 10, 11);
        }
        return;
      }
      const rcScenBtn = e.target.closest('[data-m17-rc-scen]');
      if (rcScenBtn) {
        m17RcScenarioKey = rcScenBtn.dataset.m17RcScen || '4line_recommended';
        m17RcExpandAll = false;
        _refreshMeeting17RootCause();
        return;
      }
      const rcUnitBtn = e.target.closest('[data-m17-rc-unit]');
      if (rcUnitBtn) {
        m17RcUnitFilter = rcUnitBtn.dataset.m17RcUnit || 'ALL';
        m17RcExpandAll = false;
        _refreshMeeting17RootCause();
        return;
      }
      const rcToggleBtn = e.target.closest('#btn-m17-rc-toggle');
      if (rcToggleBtn) {
        m17RcExpandAll = !m17RcExpandAll;
        _refreshMeeting17RootCause();
        return;
      }
      const cmBtn = e.target.closest('[data-m17-open-cm]');
      if (cmBtn) {
        const tabCm = document.getElementById('tab-countermeasures');
        if (tabCm) activateMainTab(tabCm, false);
        return;
      }
      const stopHit = e.target.closest('[data-m17-stop-t]');
      if (stopHit) {
        const tStop = Number(stopHit.dataset.m17StopT);
        const stKey = stopHit.dataset.m17St;
        const partNo = stopHit.dataset.m17Part || '';
        const targetScen = stopHit.dataset.m17StopScen || currentKey || '4line_recommended';
        whatIfDirty = false;
        activateMainTab(document.getElementById('tab-3d'), false);
        if (DES_TRACES && DES_TRACES.scenarios && DES_TRACES.scenarios[targetScen] && currentKey !== targetScen) {
          await loadScenario(targetScen);
        }
        playing = false;
        syncPlayButtons();
        simTime = Math.max(0, tStop + 4);
        renderFrame(true);
        const sidx = _findSkuIdxByPartNo(partNo);
        if (stKey && stationByKey[stKey]) selectStation(stKey, true, sidx, null, true);
        return;
      }
      const stHit = e.target.closest('[data-m17-jump-st]');
      if (stHit) {
        const stKey = stHit.dataset.m17JumpSt;
        const partNo = stHit.dataset.m17Part || '';
        const targetScen = stHit.dataset.m17Scen || '';
        activateMainTab(document.getElementById('tab-3d'), false);
        if (targetScen && DES_TRACES && DES_TRACES.scenarios && DES_TRACES.scenarios[targetScen] && currentKey !== targetScen) {
          whatIfDirty = false;
          await loadScenario(targetScen);
        }
        const sidx = _findSkuIdxByPartNo(partNo);
        if (stKey && stationByKey[stKey]) selectStation(stKey, true, sidx, null, true);
      }
    });
    spWrap.addEventListener('input', e => {
      if (e.target && e.target.closest && e.target.closest('#m17-dist-calc')) _renderDistCalcResult();
    });
    spWrap.addEventListener('change', e => {
      if (e.target && e.target.closest && e.target.closest('#m17-dist-calc')) _renderDistCalcResult();
    });
    const bJumpDel = document.getElementById('btn-jump-delivery');
    if (bJumpDel) bJumpDel.addEventListener('click', () => openMeeting17Section('m17-sec-delivery'));
    const bJumpRc = document.getElementById('btn-jump-rootcause');
    if (bJumpRc) bJumpRc.addEventListener('click', () => openMeeting17Section('m17-sec-rootcause'));
    const bJumpCm = document.getElementById('btn-jump-cm');
    if (bJumpCm) bJumpCm.addEventListener('click', () => {
      const tabCm = document.getElementById('tab-countermeasures');
      if (tabCm) activateMainTab(tabCm, false);
    });
    meeting17Wired = true;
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

