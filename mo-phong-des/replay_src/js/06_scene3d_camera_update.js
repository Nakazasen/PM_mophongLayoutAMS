function cancelCamAnim() {
  camAnim = null;
}

function syncCleanCamButtons() {
  const ui = tUI();
  document.querySelectorAll('#clean-cam-group [data-clean-cam]').forEach(btn => {
    btn.setAttribute('aria-pressed', (!videoTour.active && !followCam.active && btn.dataset.cleanCam === activeCleanCam) ? 'true' : 'false');
  });
  const btnTour = document.getElementById('btn-clean-cam-tour');
  if (btnTour) {
    btnTour.setAttribute('aria-pressed', videoTour.active ? 'true' : 'false');
    const lbl = btnTour.querySelector('.btn-lbl');
    if (lbl) lbl.textContent = videoTour.active ? ui.btnCleanCamTourStop : ui.btnCleanCamTour;
  }
  const btnHudTour = document.getElementById('btn-hud-tour');
  if (btnHudTour) {
    btnHudTour.setAttribute('aria-pressed', videoTour.active ? 'true' : 'false');
    btnHudTour.textContent = videoTour.active ? ui.btnHudTourStop : ui.btnHudTour;
  }
  const btnFollow = document.getElementById('btn-clean-cam-follow');
  if (btnFollow) btnFollow.setAttribute('aria-pressed', followCam.active ? 'true' : 'false');
  const btnHudFollow = document.getElementById('btn-hud-follow');
  if (btnHudFollow) btnHudFollow.setAttribute('aria-pressed', followCam.active ? 'true' : 'false');
  syncVehCamDock();
}

function setCamFov(fov) {
  if (!camera || Math.abs(camera.fov - fov) < 0.05) return;
  camera.fov = fov;
  camera.updateProjectionMatrix();
}

function pickBestVehicleOfFleet(fleet, preferTransit = false) {
  if (!DES_TRACES) return null;
  const sc = DES_TRACES.scenarios[currentKey];
  if (!sc || !sc.vehicles || !sc.vehicles.length) return null;
  const list = sc.vehicles.filter(v => v.fleet === fleet);
  if (!list.length) return null;
  // Priority: LoadedTravel(0) > LoadUnload(3) > EmptyTravel(1) > Charging(4) > Blocked(2) > Idle(5)
  const prio = [0, 2, 4, 1, 3, 5];
  let best = list[0];
  let bestScore = -1e9;
  for (const v of list) {
    const ev = (lastEvalMap && lastEvalMap[v.id]) ? lastEvalMap[v.id] : evalVehicleAt(v, simTime);
    let score = (10 - (prio[ev.stateIdx] ?? 5)) * 100;
    if (ev.segFrac > 0.05 && ev.segFrac < 0.95) score += 20;
    if (fleet === 'ACR' && ev.z >= -16 && ev.z <= 16) score += 35;
    if (fleet === 'CTU' && ev.x >= -60 && ev.x <= 75 && ev.z >= -14 && ev.z <= 14) score += 30;
    if (fleet === 'AGV' && ev.x >= 18 && ev.x <= 76 && ev.z >= -18 && ev.z <= 18) score += 30;
    if (fleet === 'AMM') score += ev.z * 0.5;
    if (preferTransit && ev.stateIdx === 0) {
      if (ev.x >= -55 && ev.x <= 42) score += 60;
      if (ev.z <= 10 && ev.z >= -12) score += 35;
    }
    if (score > bestScore) { bestScore = score; best = v; }
  }
  return best.id;
}

function syncVehCamDock() {
  const dock = document.getElementById('veh-cam-dock');
  if (!dock) return;
  const show = Boolean(followCam.active && activeView === '3d' && threeOk);
  dock.hidden = !show;
  if (!show) return;
  dock.querySelectorAll('[data-vcam-fleet]').forEach(b => {
    b.setAttribute('aria-pressed', b.dataset.vcamFleet === followCam.fleet ? 'true' : 'false');
  });
  dock.querySelectorAll('[data-vcam-pov]').forEach(b => {
    b.setAttribute('aria-pressed', b.dataset.vcamPov === followCam.pov ? 'true' : 'false');
  });
  const txtEl = document.getElementById('vcam-veh-text');
  const dotEl = document.getElementById('vcam-state-dot');
  if (txtEl && followCam.vehId) {
    const ev = lastEvalMap && lastEvalMap[followCam.vehId];
    const stName = ev ? (tUI().legendShort[ev.stateIdx] || '') : '';
    txtEl.textContent = stName ? `${followCam.vehId} · ${stName}` : followCam.vehId;
    if (dotEl && ev) dotEl.style.background = STATE_COLORS[ev.stateIdx] || '#10b981';
  }
}

function startFollowVehicle(fleetOrVehId = null, povMode = null) {
  if (!DES_TRACES || !threeOk || activeView !== '3d') return;
  const sc = DES_TRACES.scenarios[currentKey];
  if (!sc || !sc.vehicles || !sc.vehicles.length) return;
  if (videoTour.active) stopVideoTour();
  cancelCamAnim();
  activeCleanCam = null;

  let targetVeh = null;
  if (fleetOrVehId && ['ACR', 'CTU', 'AGV', 'AMM'].includes(fleetOrVehId)) {
    const vid = pickBestVehicleOfFleet(fleetOrVehId, false);
    targetVeh = sc.vehicles.find(v => v.id === vid) || null;
  } else if (fleetOrVehId) {
    targetVeh = sc.vehicles.find(v => v.id === fleetOrVehId) || null;
  } else if (followCam.vehId) {
    targetVeh = sc.vehicles.find(v => v.id === followCam.vehId) || null;
  }
  if (!targetVeh && selectedVehicleId) {
    targetVeh = sc.vehicles.find(v => v.id === selectedVehicleId) || null;
  }
  if (!targetVeh) {
    const vid = pickBestVehicleOfFleet(followCam.fleet || 'CTU', false);
    targetVeh = sc.vehicles.find(v => v.id === vid) || sc.vehicles[0];
  }
  if (!targetVeh) return;

  const changedVeh = followCam.vehId !== targetVeh.id || !followCam.active;
  followCam.active = true;
  followCam.fleet = targetVeh.fleet;
  followCam.vehId = targetVeh.id;
  if (povMode === '1st' || povMode === '3rd') followCam.pov = povMode;
  followCam.chaseAutoAlign = true;
  followCam.fpvLookOffset = 0;
  if (changedVeh) {
    followCam.initialized = false;
    followCam.prevX = null;
    followCam.prevZ = null;
  }
  selectedVehicleId = targetVeh.id;
  if (!visibleFleets.has(targetVeh.fleet)) {
    visibleFleets.add(targetVeh.fleet);
    document.querySelectorAll('[data-fleet]').forEach(b => {
      b.setAttribute('aria-pressed', visibleFleets.has(b.dataset.fleet) ? 'true' : 'false');
    });
  }
  if (controls) controls.enabled = (followCam.pov !== '1st');
  setCamFov(followCam.pov === '1st' ? FPV_CAM_FOV : DEFAULT_CAM_FOV);
  document.querySelectorAll('#cam-presets [data-cam]').forEach(b => b.setAttribute('aria-pressed', 'false'));
  syncCleanCamButtons();
  ganttDirty = true;
  renderFrame(true);
}

function stopFollowCam() {
  if (!followCam.active) return;
  followCam.active = false;
  followCam.initialized = false;
  followCam.fpvDragging = false;
  followCam.fpvLookOffset = 0;
  if (controls) controls.enabled = true;
  setCamFov(DEFAULT_CAM_FOV);
  syncCleanCamButtons();
  need3dRender = true;
}

function cycleFollowVehicle(delta) {
  if (!DES_TRACES || !followCam.active) return;
  const sc = DES_TRACES.scenarios[currentKey];
  if (!sc) return;
  const list = sc.vehicles.filter(v => v.fleet === followCam.fleet);
  if (!list.length) return;
  const curIdx = list.findIndex(v => v.id === followCam.vehId);
  const nextIdx = ((curIdx < 0 ? 0 : curIdx) + delta + list.length) % list.length;
  startFollowVehicle(list[nextIdx].id, followCam.pov);
}

function stepFollowCam(evalMap, dtSec) {
  if (!followCam.active || !threeOk || !camera || !controls || !evalMap) return;
  let entry = followCam.vehId ? vehicleMeshes[followCam.vehId] : null;
  let ev = followCam.vehId ? evalMap[followCam.vehId] : null;
  if (!entry || !ev) {
    const rebound = pickBestVehicleOfFleet(followCam.fleet || 'CTU', false);
    if (!rebound || !vehicleMeshes[rebound] || !evalMap[rebound]) return;
    followCam.vehId = rebound;
    followCam.initialized = false;
    entry = vehicleMeshes[rebound];
    ev = evalMap[rebound];
  }

  const vx = entry.holder.position.x;
  const vz = entry.holder.position.z;
  const rawYaw = entry.holder.rotation.y;
  const rigSet = VEH_CAM_RIGS[followCam.fleet] || VEH_CAM_RIGS.CTU;
  const dt = Math.max(0.001, Math.min(0.12, dtSec || 0.016));

  if (!followCam.initialized) {
    followCam.smoothYaw = rawYaw;
    followCam.smoothX = vx;
    followCam.smoothZ = vz;
    followCam.prevX = vx;
    followCam.prevZ = vz;
  } else {
    const dYaw = Math.atan2(Math.sin(rawYaw - followCam.smoothYaw), Math.cos(rawYaw - followCam.smoothYaw));
    const aYaw = 1 - Math.exp(-dt * (followCam.pov === '1st' ? 7.5 : 4.5));
    const aPos = 1 - Math.exp(-dt * (followCam.pov === '1st' ? 22.0 : 12.0));
    followCam.smoothYaw += dYaw * aYaw;
    followCam.smoothX += (vx - followCam.smoothX) * aPos;
    followCam.smoothZ += (vz - followCam.smoothZ) * aPos;
  }

  const yaw = followCam.smoothYaw;
  const fx = Math.sin(yaw);
  const fz = Math.cos(yaw);
  const rx = Math.cos(yaw);
  const rz = -Math.sin(yaw);

  if (followCam.pov === '1st') {
    const fpv = rigSet.fpv;
    controls.enabled = false;
    setCamFov(FPV_CAM_FOV);
    const camX = followCam.smoothX + fx * fpv.fwd;
    const camY = fpv.y;
    const camZ = followCam.smoothZ + fz * fpv.fwd;
    const lookYaw = yaw + followCam.fpvLookOffset;
    const tx = camX + Math.sin(lookYaw) * fpv.look;
    const ty = fpv.lookY;
    const tz = camZ + Math.cos(lookYaw) * fpv.look;
    camera.position.set(camX, camY, camZ);
    controls.target.set(tx, ty, tz);
    camera.lookAt(tx, ty, tz);
  } else {
    const ch = rigSet.chase;
    controls.enabled = true;
    setCamFov(DEFAULT_CAM_FOV);
    if (followCam.chaseAutoAlign || !followCam.initialized) {
      const nearShutter = Math.abs(vx) < 3.8 && Math.abs(vz) < 4.5;
      const back = nearShutter ? ch.back * 0.78 : ch.back;
      const cy = nearShutter ? Math.min(ch.y, 2.35) : ch.y;
      const side = nearShutter ? ch.side * 0.35 : ch.side;
      const wantX = followCam.smoothX - fx * back + rx * side;
      const wantY = cy;
      const wantZ = followCam.smoothZ - fz * back + rz * side;
      const tgtX = followCam.smoothX + fx * ch.lookFwd;
      const tgtY = ch.lookY;
      const tgtZ = followCam.smoothZ + fz * ch.lookFwd;
      if (!followCam.initialized) {
        camera.position.set(wantX, wantY, wantZ);
        controls.target.set(tgtX, tgtY, tgtZ);
      } else {
        const aCam = 1 - Math.exp(-dt * 6.0);
        camera.position.x += (wantX - camera.position.x) * aCam;
        camera.position.y += (wantY - camera.position.y) * aCam;
        camera.position.z += (wantZ - camera.position.z) * aCam;
        controls.target.x += (tgtX - controls.target.x) * aCam;
        controls.target.y += (tgtY - controls.target.y) * aCam;
        controls.target.z += (tgtZ - controls.target.z) * aCam;
      }
      const prevDamp = controls.enableDamping;
      controls.enableDamping = false;
      controls.update();
      controls.enableDamping = prevDamp;
    } else if (followCam.prevX !== null && followCam.prevZ !== null) {
      const dxMove = vx - followCam.prevX;
      const dzMove = vz - followCam.prevZ;
      camera.position.x += dxMove;
      camera.position.z += dzMove;
      controls.target.x += dxMove;
      controls.target.z += dzMove;
      controls.update();
    }
  }
  followCam.prevX = vx;
  followCam.prevZ = vz;
  followCam.initialized = true;
  camera.updateMatrixWorld(true);
  syncVehCamDock();
}

function easeInOutCubic(u) {
  const c = Math.max(0, Math.min(1, u));
  return c < 0.5 ? 4 * c * c * c : 1 - Math.pow(-2 * c + 2, 3) / 2;
}

function applyVideoTourPose(tourSec, evalMap, isDeterministic = false) {
  if (!threeOk || !camera || !controls) return;
  const clamped = Math.max(0, Math.min(VIDEO_TOUR_DURATION_S, tourSec));
  let sIdx = VIDEO_TOUR_SCENES.length - 1;
  for (let i = 0; i < VIDEO_TOUR_SCENES.length; i++) {
    if (clamped < VIDEO_TOUR_SCENES[i].t1 || i === VIDEO_TOUR_SCENES.length - 1) { sIdx = i; break; }
  }
  const scDef = VIDEO_TOUR_SCENES[sIdx];
  const localT = Math.max(0, clamped - scDef.t0);
  const frac = Math.min(1, localT / Math.max(0.01, scDef.t1 - scDef.t0));

  if (sIdx !== videoTour.lastSceneIdx) {
    if (!isDeterministic && videoTour.lastSceneIdx >= 0) {
      videoTour.blendFromPos = camera.position.clone();
      videoTour.blendFromTgt = controls.target.clone();
      videoTour.blendSec = 0;
    } else {
      videoTour.blendFromPos = null;
      videoTour.blendFromTgt = null;
    }
    videoTour.lastSceneIdx = sIdx;
    if (scDef.kind === 'follow_ctu') {
      videoTour.followVehId = pickBestVehicleOfFleet('CTU', true);
    }
    // Keep user-selected playback speed in interactive mode; scDef.speed is only read by record_demo_video.py
  }

  let px, py, pz, tx, ty, tz;
  if (scDef.kind === 'follow_ctu') {
    const vid = videoTour.followVehId || pickBestVehicleOfFleet('CTU', true);
    videoTour.followVehId = vid;
    const entry = vid ? vehicleMeshes[vid] : null;
    const ev = (vid && evalMap) ? evalMap[vid] : null;
    const vx = entry ? entry.holder.position.x : (ev ? ev.x : -20);
    const vz = entry ? entry.holder.position.z : (ev ? ev.z : 0);
    const off = scDef.offset || [-4.8, 7.6, 11.4];
    px = vx + off[0];
    py = off[1];
    pz = vz + off[2];
    tx = vx + 1.5;
    ty = 1.0;
    tz = vz;
  } else {
    const e = sIdx === VIDEO_TOUR_SCENES.length - 1
      ? easeInOutCubic(Math.min(1, frac / 0.72))
      : easeInOutCubic(frac);
    px = scDef.p0[0] + (scDef.p1[0] - scDef.p0[0]) * e;
    py = scDef.p0[1] + (scDef.p1[1] - scDef.p0[1]) * e;
    pz = scDef.p0[2] + (scDef.p1[2] - scDef.p0[2]) * e;
    tx = scDef.g0[0] + (scDef.g1[0] - scDef.g0[0]) * e;
    ty = scDef.g0[1] + (scDef.g1[1] - scDef.g0[1]) * e;
    tz = scDef.g0[2] + (scDef.g1[2] - scDef.g0[2]) * e;
  }

  // Smooth transition blend when moving from previous scene so there are ZERO jump cuts
  if (videoTour.blendFromPos && videoTour.blendFromTgt && localT < videoTour.blendDur) {
    const b = easeInOutCubic(localT / videoTour.blendDur);
    px = videoTour.blendFromPos.x + (px - videoTour.blendFromPos.x) * b;
    py = videoTour.blendFromPos.y + (py - videoTour.blendFromPos.y) * b;
    pz = videoTour.blendFromPos.z + (pz - videoTour.blendFromPos.z) * b;
    tx = videoTour.blendFromTgt.x + (tx - videoTour.blendFromTgt.x) * b;
    ty = videoTour.blendFromTgt.y + (ty - videoTour.blendFromTgt.y) * b;
    tz = videoTour.blendFromTgt.z + (tz - videoTour.blendFromTgt.z) * b;
  } else if (isDeterministic && sIdx > 0 && localT < 1.6) {
    const prev = VIDEO_TOUR_SCENES[sIdx - 1];
    if (prev.kind === 'pan') {
      const b = easeInOutCubic(localT / 1.6);
      px = prev.p1[0] + (px - prev.p1[0]) * b;
      py = prev.p1[1] + (py - prev.p1[1]) * b;
      pz = prev.p1[2] + (pz - prev.p1[2]) * b;
      tx = prev.g1[0] + (tx - prev.g1[0]) * b;
      ty = prev.g1[1] + (ty - prev.g1[1]) * b;
      tz = prev.g1[2] + (tz - prev.g1[2]) * b;
    }
  }

  setCamFov(DEFAULT_CAM_FOV);
  camera.position.set(px, py, pz);
  controls.target.set(tx, ty, tz);
  const prevDamp = controls.enableDamping;
  controls.enableDamping = false;
  controls.update();
  controls.enableDamping = prevDamp;
  camera.updateMatrixWorld(true);
  need3dRender = true;
}

function startVideoTour(enterClean = false) {
  if (!DES_TRACES || !threeOk) return;
  if (activeView !== '3d') {
    const t3 = document.getElementById('tab-3d');
    if (t3) t3.click();
  }
  if (followCam.active) stopFollowCam();
  cancelCamAnim();
  activeCleanCam = null;
  if (enterClean && !cleanViewMode) setCleanViewMode(true);
  videoTour.active = true;
  videoTour.elapsedS = 0;
  videoTour.lastSceneIdx = -1;
  videoTour.followVehId = null;
  videoTour.blendFromPos = camera ? camera.position.clone() : null;
  videoTour.blendFromTgt = controls ? controls.target.clone() : null;
  if (simTime < 1800) {
    simTime = 3600;
  }
  if (!playing) {
    playing = true;
    syncPlayButtons();
  }
  syncCleanCamButtons();
  applyVideoTourPose(0, lastEvalMap, false);
  renderFrame(true);
}

function stopVideoTour() {
  if (!videoTour.active) return;
  videoTour.active = false;
  videoTour.lastSceneIdx = -1;
  videoTour.blendFromPos = null;
  videoTour.blendFromTgt = null;
  syncCleanCamButtons();
}

// Public production-renderer hooks (used by mo-phong-des/record_demo_video.py)
window.VIDEO_TOUR_DURATION_S = VIDEO_TOUR_DURATION_S;
window.VIDEO_TOUR_SCENES = VIDEO_TOUR_SCENES;
window.startVideoTour = startVideoTour;
window.stopVideoTour = stopVideoTour;
window.stepVideoTourAt = (tourSec) => {
  videoTour.active = true;
  videoTour.elapsedS = tourSec;
  renderFrame(false);
  applyVideoTourPose(tourSec, lastEvalMap, true);
  if (threeOk && renderer && scene && camera) renderer.render(scene, camera);
};
window.setFollowVehicle = (fleetOrId, povMode = '3rd') => startFollowVehicle(fleetOrId, povMode);
window.stopFollowCam = stopFollowCam;
window.getCameraState = () => ({
  pos: camera ? [camera.position.x, camera.position.y, camera.position.z] : null,
  target: controls ? [controls.target.x, controls.target.y, controls.target.z] : null,
  fov: camera ? camera.fov : null,
  tourActive: videoTour.active,
  tourSec: videoTour.elapsedS,
  followActive: followCam.active,
  followFleet: followCam.fleet,
  followVehId: followCam.vehId,
  followPov: followCam.pov,
});

function stepCamAnim(nowMs) {
  if (!camAnim || !threeOk || !controls || !camera) return false;
  if (camAnim.startMs === null) camAnim.startMs = nowMs;
  const elapsed = Math.max(0, nowMs - camAnim.startMs);
  const u = Math.min(1, elapsed / Math.max(1, camAnim.durationMs));
  const ease = u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2;
  camera.position.lerpVectors(camAnim.fromPos, camAnim.toPos, ease);
  controls.target.lerpVectors(camAnim.fromTgt, camAnim.toTgt, ease);
  const prevDamp = controls.enableDamping;
  controls.enableDamping = false;
  controls.update();
  controls.enableDamping = prevDamp;
  camera.updateMatrixWorld(true);
  need3dRender = true;
  if (u >= 1) {
    camera.position.copy(camAnim.toPos);
    controls.target.copy(camAnim.toTgt);
    controls.enableDamping = false;
    controls.update();
    controls.enableDamping = prevDamp;
    camAnim = null;
  }
  return true;
}

function flyToCleanCam(camKey, instant = false) {
  const p = CLEAN_CAM_PRESETS[camKey];
  if (!p || !threeOk || !controls || !camera) return;
  if (videoTour.active) stopVideoTour();
  if (followCam.active) stopFollowCam();
  activeCleanCam = camKey;
  syncCleanCamButtons();
  document.querySelectorAll('#cam-presets [data-cam]').forEach(b => b.setAttribute('aria-pressed', 'false'));
  const reduceMotion = Boolean(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  if (instant || reduceMotion) {
    cancelCamAnim();
    camera.position.set(...p.pos);
    controls.target.set(...p.target);
    const prevDamp = controls.enableDamping;
    controls.enableDamping = false;
    controls.update();
    controls.enableDamping = prevDamp;
    camera.updateMatrixWorld(true);
    need3dRender = true;
    if (renderer && scene) renderer.render(scene, camera);
    update3DLabelsOverlay();
    return;
  }
  camAnim = {
    fromPos: camera.position.clone(),
    toPos: new THREE.Vector3(...p.pos),
    fromTgt: controls.target.clone(),
    toTgt: new THREE.Vector3(...p.target),
    startMs: null,
    durationMs: 750,
  };
  need3dRender = true;
}

function focusCameraOn(tx, tz, dy = 16, dz = 18) {
  if (!threeOk || !controls || !camera) return;
  cancelCamAnim();
  if (activeCleanCam !== null) { activeCleanCam = null; syncCleanCamButtons(); }
  camera.position.set(tx, dy, tz + dz);
  controls.target.set(tx, 0.5, tz);
  controls.update();
  camera.updateMatrixWorld(true);
  renderer.render(scene, camera);
  update3DLabelsOverlay();
}

function setCameraPreset(name) {
  if (!controls || !camera) return;
  if (videoTour.active) stopVideoTour();
  if (followCam.active) stopFollowCam();
  cancelCamAnim();
  if (activeCleanCam !== null) { activeCleanCam = null; syncCleanCamButtons(); }
  if (name === 'station') {
    const st = stationByKey[selectedStationKey] || stationByKey['CONVEYING ASSY|STD6'] || stationList3d[0];
    if (st) {
      camera.position.set(st.x + 2.4, 3.1, st.z + st.dir * 4.2);
      controls.target.set(st.x - 0.05, 0.85, st.z + st.dir * 1.15);
      controls.update();
      need3dRender = true;
      if (threeOk && renderer && scene) renderer.render(scene, camera);
      update3DLabelsOverlay();
      return;
    }
  }
  const presets = {
    overview:  isFuserOnlyMode ? { pos: [-12, 86, 98], target: [-12, 0.5, -2] } : { pos: [-8, 96, 114], target: [-8, 0.5, -1] },
    warehouse: { pos: [-66, 45, 34], target: [-78, 0.8, -0.5] },
    upper:     isFuserOnlyMode ? { pos: [48, 17, 5], target: [48.5, 0.6, -10.5] } : { pos: [58, 20, 4], target: [58, 0.5, -12.5] },
    lower:     { pos: [58, 20, 11], target: [58, 0.5, -5.5] },
    hanc:      { pos: [-47.5, 16.5, 29.5], target: [-56.8, 1.1, 15.2] },
  };
  const p = presets[name] || presets.overview;
  camera.position.set(...p.pos);
  controls.target.set(...p.target);
  controls.update();
  need3dRender = true;
  if (threeOk && renderer && scene) renderer.render(scene, camera);
  update3DLabelsOverlay();
}

function rebuild3DVehicles() {
  if (!threeOk) return;
  while (vehicleLayer.children.length) vehicleLayer.remove(vehicleLayer.children[0]);
  for (const k of Object.keys(vehicleMeshes)) delete vehicleMeshes[k];
  const sc = DES_TRACES.scenarios[currentKey];
  if (!sc) return;
  for (const v of sc.vehicles) {
    const holder = new THREE.Group();
    const model = templates3d[FLEET_GLB[v.fleet]].clone();
    holder.add(model);
    const haloMat = new THREE.MeshBasicMaterial({ color: 0x94a3b8, side: THREE.DoubleSide, transparent: true, opacity: 0.95 });
    const halo = new THREE.Mesh(haloGeo, haloMat);
    halo.position.y = 0.08;
    holder.add(halo);
    // Pre-cache cargo & telescopic fork sub-meshes once (ACR mast/fork + CTU dual upper/lower forks) so update3D never calls model.traverse() at 60 FPS
    const cargoNodes = { empty: [], active: [], full: [], slot1: [], slot2: [], slot3: [] };
    let acrLift = null, acrFork = null, ctuUpperFork = null, ctuLowerFork = null;
    model.traverse(obj => {
      if (obj.name === 'cargo_slot_empty') cargoNodes.empty.push(obj);
      else if (obj.name === 'cargo_active' || obj.name === 'cargo_held') cargoNodes.active.push(obj);
      else if (obj.name === 'cargo_slot_full') cargoNodes.full.push(obj);
      else if (obj.name === 'cargo_slot_1') cargoNodes.slot1.push(obj);
      else if (obj.name === 'cargo_slot_2') cargoNodes.slot2.push(obj);
      else if (obj.name === 'cargo_slot_3') cargoNodes.slot3.push(obj);
      if (v.fleet === 'ACR') {
        if (obj.name === 'telescopic_lift') acrLift = obj;
        else if (obj.name === 'fork_extend') acrFork = obj;
      } else if (v.fleet === 'CTU') {
        if (obj.name === 'transfer_unit') ctuUpperFork = obj;
        else if (obj.name === 'lower_fork') ctuLowerFork = obj;
      }
    });
    vehicleLayer.add(holder);
    vehicleMeshes[v.id] = { holder, model, halo, haloMat, cargoNodes, acrLift, acrFork, ctuUpperFork, ctuLowerFork, lastFull: -1, lastEmpty: -1, wasCtuSwap: false };
  }
}

function getStationSkuSlotMap(stKey) {
  const st = stationByKey[stKey];
  if (!st || !currentInvIdx || !currentInvIdx.byStation[stKey]) return {};
  const ids = currentInvIdx.byStation[stKey];
  const isJa = currentLang === 'ja';
  const ammIds = [];
  const boxIds = [];
  for (const id of ids) {
    const sk = currentInvIdx.skus[id];
    if (!sk) continue;
    if (sk.mode === 'AMM') ammIds.push(sk);
    else boxIds.push(sk);
  }
  const rateScore = sk => (sk.usage / Math.max(1e-6, sk.qty_box));
  boxIds.sort((a, b) => (rateScore(b) - rateScore(a)) || (a.idx - b.idx));
  ammIds.sort((a, b) => (rateScore(b) - rateScore(a)) || (a.idx - b.idx));

  const map = {};
  const zT2 = st.wbZ - st.dir * 0.15;
  const zDesk = st.wbZ + st.dir * 0.18;
  // Cellcon (AMM): 2 boxes on workbench T2 + 1 active box on green ESD tabletop (Max 3 Cellcon)
  const ammSlots = [
    { x: st.wbX - 0.14, y: 1.11, z: zT2, locVi: 'Bàn thao tác T2 · Ô 1', locJa: '作業台2段目・位置1' },
    { x: st.wbX + 0.14, y: 1.11, z: zT2, locVi: 'Bàn thao tác T2 · Ô 2', locJa: '作業台2段目・位置2' },
    { x: st.wbX, y: 0.975, z: zDesk, locVi: 'Mặt bàn xanh ESD (đang dùng)', locJa: '作業台緑天板（使用中）' },
  ];
  ammIds.forEach((sk, idx) => {
    const base = ammSlots[idx % ammSlots.length];
    const extraRow = Math.floor(idx / ammSlots.length);
    const sy = base.y + extraRow * 0.15;
    const locVi = extraRow > 0 ? `${base.locVi} (#${idx + 1})` : base.locVi;
    const locJa = extraRow > 0 ? `${base.locJa} (#${idx + 1})` : base.locJa;
    map[sk.idx] = {
      x: base.x, y: sy, z: base.z, yaw: st.wbYaw, tilt: 0,
      dims: [0.22, 0.17, 0.22],
      pool: 'cellcon',
      locVi, locJa, loc: isJa ? locJa : locVi,
    };
  });

  // Non-Cellcon (Oricon CTU + AGV): NEVER on STD top tier or under workbench!
  // Rule by K-station supply type:
  //   - Stations WITH Oricon (ORI or ORI+NON_ORI): slots 1, 2 (both STD lower bays) and 3 (L-stepped Giá cải tiến tall T1)
  //     ALWAYS stay EMPTY so the operator can slide empty Oricon totes straight back to CTU (3 -> 2 -> 1).
  //   - Stations with NON-Oricon ONLY (!hasOricon): AGV only supplies STD top tier & empties return under workbench,
  //     so Giá cải tiến tall T1 (Image 2 slot 2) and STD lower rear bay (Image 2 slot 3) MAY hold non-Oricon boxes.
  const hasOricon = Boolean(st.hasCtu || boxIds.some(sk => sk.mode === 'CTU'));
  const halfOff = st.compactGia ? 0.185 : 0.21;
  const colOffs = [-halfOff, halfOff];
  const tallOff = st.stdSide === 'E' ? halfOff : -halfOff;
  const lowOff = -tallOff;
  const oriX = st.oriX !== undefined ? st.oriX : st.stdX;
  const oriZ = st.oriZ !== undefined ? st.oriZ : (st.z + st.dir * 1.62);
  const agvRackX = st.agvRackX !== undefined ? st.agvRackX : oriX;
  const agvRackZ = st.agvRackZ !== undefined ? st.agvRackZ : (st.z + st.dir * 2.26);
  const stdLowZ = st.stdZ + st.dir * 0.17;
  const oriSlots = [];
  const agvSlots = [];
  const overflowSlots = [];
  if (!st.skipBridge) {
    if (hasOricon) {
      // 1) L-stepped Giá cải tiến / Giá Ori (2 slots: Tall T2, Low Step T1 — Tall T1 kept EMPTY for empty Oricon return!)
      oriSlots.push({ x: oriX + tallOff, y: 0.78, z: oriZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.38, 0.34, 0.54], locVi: 'Giá cải tiến · Bên cao T2', locJa: '改良段差棚・高段2階' });
      oriSlots.push({ x: oriX + lowOff, y: 0.34, z: oriZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.38, 0.34, 0.54], locVi: 'Giá cải tiến · Bên thấp T1', locJa: '改良段差棚・低段1階' });
      // 2) Outer 3-tier Giá AGV (6 slots: 3T x 2 cols -> 2 + 6 = 8 flat slots; overflow strictly on upper tiers!)
      colOffs.forEach((ox, ci) => {
        const sVi = ci === 0 ? ' (trái)' : ' (phải)';
        const sJa = ci === 0 ? '(左)' : '(右)';
        agvSlots.push({ x: agvRackX + ox, y: 0.82, z: agvRackZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.38, 0.34, 0.54], locVi: `Giá AGV · T2${sVi}`, locJa: `外側AGV棚・2段目${sJa}` });
      });
      colOffs.forEach((ox, ci) => {
        const sVi = ci === 0 ? ' (trái)' : ' (phải)';
        const sJa = ci === 0 ? '(左)' : '(右)';
        agvSlots.push({ x: agvRackX + ox, y: 0.36, z: agvRackZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.38, 0.34, 0.54], locVi: `Giá AGV · T1${sVi}`, locJa: `外側AGV棚・1段目${sJa}` });
      });
      colOffs.forEach((ox, ci) => {
        const sVi = ci === 0 ? ' (trái)' : ' (phải)';
        const sJa = ci === 0 ? '(左)' : '(右)';
        agvSlots.push({ x: agvRackX + ox, y: 1.28, z: agvRackZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.38, 0.34, 0.54], locVi: `Giá AGV · T3${sVi}`, locJa: `外側AGV棚・3段目${sJa}` });
      });
      // 3) Box #9 on free green ESD workbench (when AMM < 3), #10 on upper tall wing (NEVER floating over low stepped wing or blocking return slots 1/2/3!)
      if ((st.amm_cnt || 0) < 3) {
        overflowSlots.push({ x: st.wbX, y: 0.975, z: st.wbZ + st.dir * 0.18, yaw: st.wbYaw, tilt: 0, dims: [0.38, 0.34, 0.54], locVi: 'Mặt bàn thao tác xanh (thùng đang dùng #9)', locJa: '作業台上（使用中 #9）' });
        overflowSlots.push({ x: oriX + tallOff, y: 1.13, z: oriZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.38, 0.34, 0.54], locVi: 'Giá cải tiến · Bên cao (xếp chồng #10)', locJa: '改良段差棚・高段上積' });
      } else {
        overflowSlots.push({ x: oriX + tallOff, y: 1.13, z: oriZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.38, 0.34, 0.54], locVi: 'Giá cải tiến · Bên cao (xếp chồng #9)', locJa: '改良段差棚・高段上積' });
        overflowSlots.push({ x: agvRackX + tallOff, y: 1.62, z: agvRackZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.38, 0.34, 0.54], locVi: 'Giá AGV · T3 (mượn giá bên cạnh #10)', locJa: '外側AGV棚・隣棚併用' });
      }
    } else {
      // Non-Oricon ONLY (!hasOricon): Tall T2, Tall T1 (Image 2 slot 2), STD lower rear bay (Image 2 slot 3), Low Step T1, then Giá AGV 6 slots
      agvSlots.push({ x: oriX + tallOff, y: 0.78, z: oriZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.38, 0.34, 0.54], locVi: 'Giá cải tiến · Bên cao T2', locJa: '改良段差棚・高段2階' });
      agvSlots.push({ x: oriX + tallOff, y: 0.34, z: oriZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.38, 0.34, 0.54], locVi: 'Giá cải tiến · Bên cao T1', locJa: '改良段差棚・高段1階' });
      agvSlots.push({ x: st.stdX, y: 0.400, z: stdLowZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.36, 0.32, 0.48], locVi: 'Giá STD · Tầng dưới (khoang trong)', locJa: 'STD棚・下段（作業者側）' });
      agvSlots.push({ x: oriX + lowOff, y: 0.34, z: oriZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.38, 0.34, 0.54], locVi: 'Giá cải tiến · Bên thấp T1', locJa: '改良段差棚・低段1階' });
      colOffs.forEach((ox, ci) => {
        const sVi = ci === 0 ? ' (trái)' : ' (phải)';
        const sJa = ci === 0 ? '(左)' : '(右)';
        agvSlots.push({ x: agvRackX + ox, y: 0.82, z: agvRackZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.38, 0.34, 0.54], locVi: `Giá AGV · T2${sVi}`, locJa: `外側AGV棚・2段目${sJa}` });
      });
      colOffs.forEach((ox, ci) => {
        const sVi = ci === 0 ? ' (trái)' : ' (phải)';
        const sJa = ci === 0 ? '(左)' : '(右)';
        agvSlots.push({ x: agvRackX + ox, y: 0.36, z: agvRackZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.38, 0.34, 0.54], locVi: `Giá AGV · T1${sVi}`, locJa: `外側AGV棚・1段目${sJa}` });
      });
      colOffs.forEach((ox, ci) => {
        const sVi = ci === 0 ? ' (trái)' : ' (phải)';
        const sJa = ci === 0 ? '(左)' : '(右)';
        agvSlots.push({ x: agvRackX + ox, y: 1.28, z: agvRackZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.38, 0.34, 0.54], locVi: `Giá AGV · T3${sVi}`, locJa: `外側AGV棚・3段目${sJa}` });
      });
    }
  } else if (!hasOricon) {
    // FUSER K7 / K20 (non-Oricon only, special equipment occupies rear rack area)
    agvSlots.push({ x: st.stdX, y: 0.400, z: stdLowZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.36, 0.32, 0.48], locVi: 'Giá STD · Tầng dưới (khoang trong)', locJa: 'STD棚・下段（作業者側）' });
    agvSlots.push({ x: st.wbX - 0.24, y: 0.34, z: st.z + st.dir * 2.15, yaw: st.oriLongYaw, tilt: 0, dims: [0.38, 0.34, 0.54], locVi: 'Khu phụ cạnh bàn thao tác', locJa: '作業台横補助エリア' });
  } else {
    oriSlots.push({ x: oriX, y: 0.34, z: oriZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.38, 0.34, 0.54], locVi: 'Khu phụ cạnh bàn thao tác', locJa: '作業台横補助エリア' });
  }

  const allSlots = [...oriSlots, ...agvSlots, ...overflowSlots];
  const used = new Set();
  const pickSlot = (preferredList, fallbackIdx) => {
    for (const sl of preferredList) {
      if (!used.has(sl)) { used.add(sl); return { sl, extraStack: 0 }; }
    }
    for (const sl of allSlots) {
      if (!used.has(sl)) { used.add(sl); return { sl, extraStack: 0 }; }
    }
    const sl = allSlots[fallbackIdx % allSlots.length];
    return { sl, extraStack: Math.floor(fallbackIdx / allSlots.length) };
  };

  boxIds.forEach((sk, idx) => {
    const pref = sk.mode === 'CTU' ? oriSlots : agvSlots;
    const { sl, extraStack } = pickSlot(pref, idx);
    const yAdj = sl.y + extraStack * 0.04;
    const locVi = extraStack > 0 ? `${sl.locVi} (#${idx + 1})` : sl.locVi;
    const locJa = extraStack > 0 ? `${sl.locJa} (#${idx + 1})` : sl.locJa;
    map[sk.idx] = {
      x: sl.x, y: yAdj, z: sl.z, yaw: sl.yaw, tilt: sl.tilt || 0,
      dims: sl.dims,
      pool: sk.mode === 'CTU' ? 'ori' : 'agv',
      locVi, locJa, loc: isJa ? locJa : locVi,
    };
  });
  return map;
}

function _smooth013D(u) {
  const c = Math.max(0, Math.min(1, u));
  return c * c * (3 - 2 * c);
}

function _update3DStationStatusMats(invSnap, pulse) {
  // Dynamic 80 STD floor status mats (clean slim highlight beneath STD + Workbench)
  for (const [stKey, rec] of Object.entries(stationMeshes3d)) {
    const unitActive = activeUnitsSet3d.has(rec.st.unit);
    rec.mesh.visible = unitActive && !cleanViewMode;
    if (!unitActive || cleanViewMode) continue;
    const isSel = stKey === selectedStationKey;
    if (stdColorMode === 'inv' && invSnap) {
      const info = invSnap.stationStatus[stKey];
      const stCode = info ? info.status : 0;
      rec.mat.color.setHex(invStatusColorHex(stCode));
      rec.mat.emissive.setHex(stCode === 2 ? 0x991b1b : stCode === 1 ? 0x92400e : stCode === 3 ? 0x059669 : isSel ? 0x1d4ed8 : 0x000000);
      rec.mat.emissiveIntensity = stCode === 2 ? (0.4 + 0.45 * pulse) : stCode === 1 ? (0.25 + 0.35 * pulse) : stCode === 3 ? 0.65 : isSel ? 0.5 : 0.0;
      rec.mesh.scale.set(isSel ? 1.06 : 1.0, isSel ? 1.8 : 1.0, isSel ? 1.08 : 1.0);
    } else {
      rec.mat.color.setHex(heatColorHex(rec.st.tot_b));
      rec.mat.emissive.setHex(isSel ? 0x1d4ed8 : 0x000000);
      rec.mat.emissiveIntensity = isSel ? 0.5 : 0.0;
      rec.mesh.scale.set(isSel ? 1.06 : 1.0, isSel ? 1.8 : 1.0, isSel ? 1.08 : 1.0);
    }
  }
  if (selectedStationHighlight3d) {
    const selSt = (!cleanViewMode && stationPopOpen && selectedStationKey) ? stationByKey[selectedStationKey] : null;
    if (selSt) {
      selectedStationHighlight3d.visible = true;
      selectedStationHighlight3d.position.set(selSt.x, 0.088, selSt.z + selSt.dir * 1.505);
      if (selectedStationHighlight3d.children[0] && selectedStationHighlight3d.children[0].material) {
        selectedStationHighlight3d.children[0].material.opacity = 0.11 + 0.08 * pulse;
      }
    } else {
      selectedStationHighlight3d.visible = false;
    }
  }
}

function _update3DConveyorAndTransfers(sc, evalMap, pulse, activeCtuSwapByVehId, activeCtuPt1ByVehId, activeAcrXferByVehId) {
  const tDs = simTime * 10;

  // 0) Detect active CTU perpendicular Point-1 (Cửa xuất CTU) pickup before drawing conveyor boxes
  let suppressPt1ConvBox = false;
  for (const v of sc.vehicles) {
    if (v.fleet !== 'CTU' || !visibleFleets.has('CTU')) continue;
    const ev = evalMap[v.id];
    if (!ev || ev.stateIdx !== 3) continue;
    if (Math.abs(ev.x - (-59.90)) < 0.9 && Math.abs(ev.z - 4.0) < 0.9) {
      const f = ev.segFrac || 0;
      const reach = f < 0.08 ? 0
        : (f < 0.26 ? Math.sin(((f - 0.08) / 0.18) * Math.PI * 0.5)
          : (f <= 0.78 ? 1.0 : (f < 0.94 ? Math.cos(((f - 0.78) / 0.16) * Math.PI * 0.5) : 0)));
      const hideOnboard = f < 0.80;
      if (f >= 0.22) suppressPt1ConvBox = true;
      if (f >= 0.22 && f < 0.80) {
        const uS = _smooth013D((f - 0.22) / 0.58);
        const bxX = -60.78 + (ev.x - (-60.78)) * uS;
        poolOriFull.push(bxX, 0.82 + (0.80 - 0.82) * uS, 4.0, Math.PI);
      }
      activeCtuPt1ByVehId[v.id] = { reach, hideOnboard };
    }
  }

  // 1) Warehouse conveyor live Oricon boxes (blue-lid Outbound vs emerald-green-lid Inbound vs yellow Empty)
  const convState = evalConveyorState(currentVisIdx, simTime);
  let pt1Suppressed = false;
  for (const bx of convState.boxes) {
    if (suppressPt1ConvBox && !pt1Suppressed && !bx.isEmpty && !CONV_IN_KINDS.has(bx.kind) && bx.x > -61.08 && Math.abs(bx.z - 4.0) < 0.35) {
      pt1Suppressed = true;
      continue;
    }
    if (bx.isEmpty) poolOriEmpty.push(bx.x, bx.y, bx.z, bx.yaw);
    else if (CONV_IN_KINDS.has(bx.kind)) poolOriIn.push(bx.x, bx.y, bx.z, bx.yaw);
    else poolOriFull.push(bx.x, bx.y, bx.z, bx.yaw);
  }
  for (let i = 0; i < gateBeaconMats.length; i++) {
    gateBeaconMats[i].emissiveIntensity = convState.gateScanning ? (1.8 + 1.2 * pulse) : 0.35;
  }

  // 1b) Active ACR Left-Hand-Only shelf pick/put, 180-deg open-end turnarounds, & zero-spin conveyor-port handovers
  const eastHwyX = (DES_TRACES.geometry.warehouse && DES_TRACES.geometry.warehouse.ams_east_hwy_x) || -65.80;
  const amsRackXs3d = (DES_TRACES.geometry.warehouse && DES_TRACES.geometry.warehouse.ams_rack_xs)
    || [-90.35, -87.50, -84.65, -81.80, -77.50, -74.65, -71.80, -68.95];
  const acrTiersY = [0.22, 0.67, 1.12, 1.57, 2.02];
  for (const v of sc.vehicles) {
    if (v.fleet !== 'ACR' || !visibleFleets.has('ACR')) continue;
    const ev = evalMap[v.id];
    if (!ev) continue;
    const f = ev.segFrac || 0;
    const noteS = ev.note || '';
    if (noteS === 'Turn 180° N→S') {
      activeAcrXferByVehId[v.id] = { effYaw: Math.PI * (1 - _smooth013D(f)), liftY: 1.18, forkX: 0, hideOnboard: false };
      continue;
    }
    if (noteS === 'Turn 180° S→N') {
      activeAcrXferByVehId[v.id] = { effYaw: Math.PI * _smooth013D(f), liftY: 1.18, forkX: 0, hideOnboard: false };
      continue;
    }
    if (ev.stateIdx !== 3) continue;
    const isConvPort = Math.abs(ev.x - eastHwyX) < 0.45 && Math.abs(ev.z) < 20.5 && /@(Exit|Enter)/.test(noteS);
    const mRack = !isConvPort && Math.abs(ev.z) < 22.0 && ev.x > -95.5 ? noteS.match(/\bR(\d+)\b/) : null;
    if (!isConvPort && !mRack) continue;
    const isInbOp = /^IN#/.test(noteS);
    const isDropOrPut = isConvPort ? !isInbOp : isInbOp;
    const boxPool = isInbOp ? poolOriIn : poolOriFull;
    if (isConvPort) {
      // Heading SOUTH (yaw = 0) along West conveyor: LEFT-hand fork (+X local) already faces +X East straight onto VirtualExit / VirtualEnter (ZERO 180° spin!)
      const effYaw = 0;
      const reach = (f > 0.14 && f < 0.86) ? Math.sin(((f - 0.14) / 0.72) * Math.PI) : 0;
      let hideOnboard = false;
      if (f > 0.18 && f < 0.82) {
        const uS = _smooth013D((f - 0.18) / 0.64);
        const dist = isDropOrPut ? (0.82 * uS) : (0.82 * (1 - uS));
        boxPool.push(ev.x + dist, 0.88, ev.z, 0);
        hideOnboard = true;
      } else if ((isDropOrPut && f >= 0.82) || (!isDropOrPut && f <= 0.18)) {
        hideOnboard = true;
      }
      activeAcrXferByVehId[v.id] = { effYaw, liftY: 0.88, forkX: 0.46 * reach, hideOnboard };
    } else {
      // Rack face pick/put (strictly LEFT side = local +X -> world (cos yaw, -sin yaw)):
      //   Target rack WEST of lane (East face, LEFT side from viewer): yaw = PI (NORTH, 1 pass) -> LEFT points -X WEST straight into rack!
      //   Target rack EAST of lane (West face, RIGHT side from viewer, after 180° open-end turnaround): yaw = 0 (SOUTH, Pass 2) -> LEFT points +X EAST straight into rack!
      const rIdx = parseInt(mRack[1], 10) - 1;
      const targetRackX = amsRackXs3d[rIdx];
      const bayYaw = (targetRackX !== undefined) ? (targetRackX < ev.x ? Math.PI : 0) : ev.yaw;
      const tierIdx = Math.abs(Math.round(ev.z * 7) + (v.id.charCodeAt(4) || 0)) % 5;
      const yTier = acrTiersY[tierIdx];
      const liftY = f < 0.22
        ? (1.18 + (yTier - 1.18) * _smooth013D(f / 0.22))
        : (f <= 0.78 ? yTier : (yTier + (1.18 - yTier) * _smooth013D((f - 0.78) / 0.22)));
      const reach = (f > 0.22 && f < 0.78) ? Math.sin(((f - 0.22) / 0.56) * Math.PI) : 0;
      const lx = Math.cos(bayYaw), lz = -Math.sin(bayYaw);
      let hideOnboard = false;
      if (f > 0.26 && f < 0.74) {
        const uS = _smooth013D((f - 0.26) / 0.48);
        const dist = isDropOrPut ? (0.66 * uS) : (0.66 * (1 - uS));
        boxPool.push(ev.x + lx * dist, liftY + 0.03, ev.z + lz * dist, bayYaw);
        hideOnboard = true;
      } else if ((isDropOrPut && f >= 0.74) || (!isDropOrPut && f <= 0.26)) {
        hideOnboard = true;
      }
      activeAcrXferByVehId[v.id] = { effYaw: bayYaw, liftY, forkX: 0.50 * reach, hideOnboard };
    }
  }

  // 2) Active vehicle<->station transfers (CTU 13s simultaneous dual-arm swap, AGV 43s supply/collect, AMM 35s collect/supply)
  const activeVehSwapSt = {};
  if (currentVisIdx && currentVisIdx.vRaw.length) {
    const vRaw = currentVisIdx.vRaw;
    const vi0 = lowerBoundIdx(vRaw, 1, tDs - 600);
    for (let i = vi0; i < vRaw.length; i++) {
      const sw = vRaw[i];
      if (sw[1] > tDs) break;
      if (sw[2] <= tDs) continue;
      const kind = sw[0], stRec = stationByCode[sw[3]];
      const vObj = sc.vehicles[sw[4]];
      const vEv = vObj ? evalMap[vObj.id] : null;
      if (!stRec || !vEv) continue;
      if (!activeVehSwapSt[sw[3]]) activeVehSwapSt[sw[3]] = new Set();
      activeVehSwapSt[sw[3]].add(kind);
      const frac = Math.max(0, Math.min(1, (tDs - sw[1]) / Math.max(1, sw[2] - sw[1])));
      if (kind === 0) {
        // Real KDTVN CTU #128: align fork bay dead-center with STD rack, then extend upper & lower twin
        // paddle arms simultaneously — pushing FULL Oricon onto upper tier while pulling EMPTY Oricon off lower tier
        const alignBlend = frac < 0.08
          ? (frac / 0.08)
          : (frac <= 0.92 ? 1.0 : Math.max(0, (1.0 - frac) / 0.08));
        const reach = frac < 0.08
          ? 0
          : (frac < 0.24
            ? Math.sin(((frac - 0.08) / 0.16) * Math.PI * 0.5)
            : (frac <= 0.76
              ? 1.0
              : (frac < 0.92 ? Math.cos(((frac - 0.76) / 0.16) * Math.PI * 0.5) : 0)));
        const bayOffsetX = Math.sin(vEv.yaw) * (-0.045);
        const bayOffsetZ = Math.cos(vEv.yaw) * (-0.045);
        const alignedVehX = vEv.x + ((stRec.stdX - bayOffsetX) - vEv.x) * alignBlend;
        const bayX = alignedVehX + bayOffsetX;
        const bayZ = vEv.z + bayOffsetZ;
        activeCtuSwapByVehId[vObj.id] = { stRec, frac, reach, alignedVehX };
        const uFull = Math.max(0, Math.min(1, (frac - 0.14) / 0.62));
        const pFull = 0.5 - 0.5 * Math.cos(uFull * Math.PI);
        const uEmpty = Math.max(0, Math.min(1, (frac - 0.24) / 0.62));
        const pEmpty = 0.5 - 0.5 * Math.cos(uEmpty * Math.PI);
        // Upper tier: transient FULL Oricon slides straight CTU -> STD top tier (0.848 m) during active handover ONLY
        poolOriFull.push(
          bayX + (stRec.stdX - bayX) * pFull,
          0.80 + (0.848 - 0.80) * pFull,
          bayZ + (stRec.stdZ - bayZ) * pFull,
          vEv.yaw
        );
        // Lower tier: EMPTY Oricon slides straight from STD lower front return bay -> CTU simultaneously
        const empStartZ = stRec.stdZ - stRec.dir * 0.13;
        poolOriEmpty.push(
          stRec.stdX + (bayX - stRec.stdX) * pEmpty,
          0.398 + (0.31 - 0.398) * pEmpty,
          empStartZ + (bayZ - empStartZ) * pEmpty,
          vEv.yaw
        );
      } else if (kind === 1) {
        // Transient AGV non-Oricon handover strictly onto STD top tier (0.848 m) — NEVER full boxes under workbench!
        poolAgvBlue.push(
          vEv.x + (stRec.stdX - vEv.x) * frac,
          0.78 + (0.848 - 0.78) * frac,
          vEv.z + (stRec.stdZ - vEv.z) * frac,
          stRec.oriLongYaw
        );
      } else if (kind === 2) {
        // AGV collects EMPTY non-Oricon return box from under workbench
        const fx = stRec.wbX;
        const fz = stRec.wbZ - stRec.dir * 0.06;
        poolCarton.push(fx + (vEv.x - fx) * frac, 0.28 + (0.48 - 0.28) * frac, fz + (vEv.z - fz) * frac, stRec.wbYaw);
      } else if (kind === 3) {
        const fx = stRec.wbX - 0.18, fz = stRec.wbZ - stRec.dir * 0.18;
        const arcY = 0.85 + (1.05 - 0.85) * frac + Math.sin(frac * Math.PI) * 0.24;
        poolCellcon.push(fx + (vEv.x - fx) * frac, arcY, fz + (vEv.z - fz) * frac, stRec.wbYaw);
      } else if (kind === 4) {
        const tx = stRec.wbX + 0.10, tz = stRec.wbZ - stRec.dir * 0.14;
        const arcY = 1.05 + (1.11 - 1.05) * frac + Math.sin(frac * Math.PI) * 0.24;
        poolCellcon.push(vEv.x + (tx - vEv.x) * frac, arcY, vEv.z + (tz - vEv.z) * frac, stRec.wbYaw);
      }
    }
  }

  // 3) Active operator box turnovers (10 s window when an Oricon box finishes)
  const activeOpTurn = {};
  if (currentVisIdx && currentVisIdx.opRaw.length) {
    const opRaw = currentVisIdx.opRaw;
    const oi0 = lowerBoundIdx(opRaw, 1, tDs - 105);
    for (let i = oi0; i < opRaw.length; i++) {
      const op = opRaw[i];
      if (op[1] > tDs) break;
      if (op[1] + 100 <= tDs) continue;
      activeOpTurn[op[2]] = { mode: op[0], frac: Math.max(0, Math.min(1, (tDs - op[1]) / 100)) };
    }
  }
  return { tDs, activeVehSwapSt, activeOpTurn };
}

function _update3DStationBoxesAndSkuBeacon(sc, invSnap, pulse, tDs, activeVehSwapSt, activeOpTurn) {
  // 4) Render active stations' TRUE physical boxes:
  //    - STD top tier ALWAYS EMPTY at rest (transient box ONLY during active CTU/AGV handover vAct / brief opAct pull-off)
  //    - STD lower return bay shows empty Oricon ONLY when emp.ctuEmp is active
  //    - Under green workbench NEVER holds full AGV boxes (ONLY empty non-Oricon carton when emp.agvEmp is active)
  //    - All stored Oricon + AGV boxes sit on side-column Giá Ori (2 slots) + Giá AGV (6 slots) + green workbench (#9) + tall tier (#10) = Max 10
  //    - Cellcon sits on workbench T2 (2 boxes) + green ESD tabletop (1 active box = Max 3)
  const phaseAnim = simTime * 0.45;
  let opIdx = 0;
  const kbMap = typeof computeAllLineKanban === 'function' ? computeAllLineKanban(sc, simTime) : null;
  for (let i = 0; i < stationList3d.length; i++) {
    const st = stationList3d[i];
    if (!activeUnitsSet3d.has(st.unit)) continue;
    const info = invSnap ? invSnap.stationStatus[st.stKey] : null;
    const stStatus = info ? info.status : 0;
    const lineHalted = Boolean(kbMap && kbMap[st.unit] && kbMap[st.unit].isStopped);
    const ctuB = info ? info.ctuBoxes : 0;
    const agvB = info ? info.agvBoxes : 0;
    const ammB = info ? info.ammBoxes : 0;
    const scCode = st.st_code !== undefined ? st.st_code : i;
    const vAct = activeVehSwapSt[scCode];
    const opAct = activeOpTurn[scCode];
    const emp = evalStationEmptyFlags(currentVisIdx, scCode, tDs);
    const oriX = st.oriX !== undefined ? st.oriX : st.stdX;
    const oriZ = st.oriZ !== undefined ? st.oriZ : (st.z + st.dir * 1.62);
    const agvRackX = st.agvRackX !== undefined ? st.agvRackX : oriX;
    const agvRackZ = st.agvRackZ !== undefined ? st.agvRackZ : (st.z + st.dir * 2.26);

    const halfOff = st.compactGia ? 0.185 : 0.21;
    const colOff = [-halfOff, halfOff];
    const tallOff = st.stdSide === 'E' ? halfOff : -halfOff;
    const lowOff = -tallOff;
    const tallX = oriX + tallOff;
    const boxSx = st.compactGia ? 0.88 : 0.94;
    const stdLowZ = st.stdZ + st.dir * 0.17;
    const hasOricon = Boolean(st.hasCtu || (info ? info.ctuBoxes : 0) > 0);

    let opYaw = st.opYaw;
    let opX = st.opX, opZ = st.opZ;
    if (opAct && opAct.mode === 0) {
      const sideSign = st.stdSide === 'E' ? -1 : 1;
      const turnSign = (st.isSouth ? 1 : -1) * sideSign;
      const turnAmt = Math.sin(opAct.frac * Math.PI);
      opYaw += turnSign * 0.72 * turnAmt;
      opX -= sideSign * 0.16 * turnAmt;
      opZ -= st.dir * 0.10 * turnAmt;
      if (opAct.frac < 0.5) {
        const p = opAct.frac * 2;
        const empDstZ = st.stdZ - st.dir * 0.13;
        poolOriEmpty.push(
          tallX + (st.stdX - tallX) * p,
          0.398,
          oriZ + (empDstZ - oriZ) * p,
          st.oriLongYaw
        );
      } else if (ctuB >= 1 && !(vAct && vAct.has(0))) {
        const p = (opAct.frac - 0.5) * 2;
        poolOriFull.push(
          st.stdX + (tallX - st.stdX) * p,
          0.848 + (0.78 - 0.848) * p,
          st.stdZ + (oriZ - st.stdZ) * p,
          st.oriLongYaw
        );
      }
    } else if (stStatus !== 2 && !lineHalted) {
      opYaw += Math.sin(phaseAnim + i * 0.7) * 0.07;
    }
    instOperator.setAt(opIdx++, opX, 0.08, opZ, opYaw);

    let ctuRem = Math.max(0, Math.round(ctuB));
    let agvRem = Math.max(0, Math.round(agvB));
    const hideStdBot = Boolean((vAct && vAct.has(0)) || (opAct && opAct.mode === 0 && opAct.frac < 0.5));

    // A) STD Upper Deck (y = 0.848 m): ALWAYS EMPTY at rest! Transient box ONLY rendered during active vAct CTU/AGV handover.
    // B) STD Lower Deck (local 318 mm -> world 0.398 m):
    //    - With Oricon (hasOricon): slots 1, 2, 3 stay EMPTY at rest; show empty Oricon ONLY in front bay 1 when emp.ctuEmp is active.
    if (st.hasCtu && emp.ctuEmp && !hideStdBot) {
      poolOriEmpty.push(st.stdX, 0.398, st.stdZ - st.dir * 0.13, st.oriLongYaw, 0.94, 0.92, 0.94);
    }

    // C) Side-column storage racks between adjacent operators (L-stepped Giá cải tiến + 3T Giá AGV):
    //    - With Oricon (hasOricon): Tall T1 (slot 3) is reserved EMPTY for empty Oricon return!
    //      Only Tall T2 & Low Step T1 on Giá cải tiến + 6 slots on Giá AGV + upper-tier overflow hold stored boxes.
    //    - Non-Oricon ONLY (!hasOricon): Tall T2, Tall T1 (Image 2 slot 2), STD lower rear bay (Image 2 slot 3),
    //      Low Step T1, 6 slots on Giá AGV, then upper-tier overflow.
    if (!st.skipBridge) {
      if (hasOricon) {
        const stepBays = [[tallX, 0.78], [oriX + lowOff, 0.34]];
        for (const [bx, ty] of stepBays) {
          if (ctuRem >= 1) {
            poolOriRack.push(bx, ty, oriZ, st.oriLongYaw, boxSx, 0.92, 0.94);
            ctuRem -= 1;
          } else if (agvRem >= 1) {
            poolAgvBlue.push(bx, ty, oriZ, st.oriLongYaw, boxSx, 0.92, 0.94);
            agvRem -= 1;
          }
        }
        // Outer side rack Giá AGV (y = 0.82 mid, y = 0.36 bottom, y = 1.28 top — 6 slots)
        for (const ty of [0.82, 0.36, 1.28]) {
          for (let ci = 0; ci < colOff.length; ci++) {
            const bx = agvRackX + colOff[ci];
            if (agvRem >= 1) {
              if (ty < 0.5 && ci === 0) poolGreenTote.push(bx, ty, agvRackZ, st.oriLongYaw, boxSx * 0.98, 0.90, 0.92);
              else poolAgvBlue.push(bx, ty, agvRackZ, st.oriLongYaw, boxSx, 0.92, 0.94);
              agvRem -= 1;
            } else if (ctuRem >= 1) {
              poolOriRack.push(bx, ty, agvRackZ, st.oriLongYaw, boxSx, 0.92, 0.94);
              ctuRem -= 1;
            }
          }
        }
        // Overflow boxes (#9 on free green workbench when AMM < 3, #10 on tall wing — NEVER over low stepped wing or blocking return slots 1/2/3!)
        const wbFree = (!st.hasAmm) || (Math.min(3, Math.max(0, Math.round(ammB))) < 3);
        const ovSlots = wbFree
          ? [[st.wbX, 0.975, st.wbZ + st.dir * 0.18, st.wbYaw], [tallX, 1.13, oriZ, st.oriLongYaw]]
          : [[tallX, 1.13, oriZ, st.oriLongYaw], [agvRackX + tallOff, 1.62, agvRackZ, st.oriLongYaw]];
        for (const [ox, oy, oz, oyaw] of ovSlots) {
          if (ctuRem >= 1) {
            poolOriRack.push(ox, oy, oz, oyaw, boxSx, 0.92, 0.94);
            ctuRem -= 1;
          } else if (agvRem >= 1) {
            poolAgvBlue.push(ox, oy, oz, oyaw, boxSx, 0.92, 0.94);
            agvRem -= 1;
          }
        }
      } else {
        // Non-Oricon ONLY: fill Tall T2 -> Tall T1 (Image 2 slot 2) -> STD lower rear (Image 2 slot 3) -> Low Step T1 -> Giá AGV
        if (agvRem >= 1) {
          poolAgvBlue.push(tallX, 0.78, oriZ, st.oriLongYaw, boxSx, 0.92, 0.94);
          agvRem -= 1;
        }
        if (agvRem >= 1) {
          poolGreenTote.push(tallX, 0.34, oriZ, st.oriLongYaw, boxSx * 0.98, 0.90, 0.92);
          agvRem -= 1;
        }
        if (agvRem >= 1) {
          poolAgvBlue.push(st.stdX, 0.400, stdLowZ, st.oriLongYaw, 0.92, 0.90, 0.92);
          agvRem -= 1;
        }
        if (agvRem >= 1) {
          poolAgvBlue.push(oriX + lowOff, 0.34, oriZ, st.oriLongYaw, boxSx, 0.92, 0.94);
          agvRem -= 1;
        }
        for (const ty of [0.82, 0.36, 1.28]) {
          for (let ci = 0; ci < colOff.length; ci++) {
            const bx = agvRackX + colOff[ci];
            if (agvRem >= 1) {
              if (ty < 0.5 && ci === 0) poolGreenTote.push(bx, ty, agvRackZ, st.oriLongYaw, boxSx * 0.98, 0.90, 0.92);
              else poolAgvBlue.push(bx, ty, agvRackZ, st.oriLongYaw, boxSx, 0.92, 0.94);
              agvRem -= 1;
            }
          }
        }
      }
    } else if (!hasOricon && agvRem >= 1) {
      // FUSER K7 / K20 (non-Oricon only, special equipment occupies rear rack area): place first box in STD lower rear bay
      poolAgvBlue.push(st.stdX, 0.400, stdLowZ, st.oriLongYaw, 0.92, 0.90, 0.92);
    }

    // E) Under Green Workbench (gầm bàn dưới chân người thao tác): NEVER full AGV boxes!
    //    ONLY render an empty non-Oricon return carton when emp.agvEmp is active.
    if (st.hasAgv && emp.agvEmp && !(vAct && vAct.has(2))) {
      poolCarton.push(st.wbX, 0.28, st.wbZ - st.dir * 0.06, st.wbYaw, 0.82, 0.74, 0.82);
    }

    // F) Cellcon (AMM): 2 boxes on workbench T2 + 1 active box on green ESD tabletop (Max 3 Cellcon)
    if (st.hasAmm) {
      const nCell = Math.min(3, Math.max(0, Math.round(ammB)));
      const zT2 = st.wbZ - st.dir * 0.15;
      const nT2 = Math.min(2, nCell);
      for (let ci = 0; ci < nT2; ci++) {
        poolCellcon.push(st.wbX - 0.14 + ci * 0.28, 1.11, zT2, st.wbYaw);
      }
      if (nCell >= 3) {
        poolCellcon.push(st.wbX, 0.975, st.wbZ + st.dir * 0.18, st.wbYaw);
      }
      if (emp.ammEmp && !(vAct && vAct.has(3))) {
        poolCellcon.push(st.wbX - 0.16, 0.85, st.wbZ - st.dir * 0.18, st.wbYaw, 0.92, 0.72, 0.92);
      }
    }
  }
  instOperator.commit(opIdx);

  // 4b) Highlight exact physical 3D box slot of the currently selected SKU inside #station-pop
  if (selectedSkuHighlight3d && selectedSkuPin3d) {
    const showSkuBox = Boolean(!cleanViewMode && stationPopOpen && selectedStationKey && selectedSkuIdx !== null && currentInvIdx);
    const slotMap = showSkuBox ? getStationSkuSlotMap(selectedStationKey) : null;
    const sl = slotMap ? slotMap[selectedSkuIdx] : null;
    if (sl) {
      const evSel = evalSkuAt(currentInvIdx, selectedSkuIdx, simTime);
      // Ensure a visible box exists right inside the highlighted slot when stock > 0
      if (evSel && evSel.hand > 1e-6) {
        if (sl.pool === 'cellcon') poolCellcon.push(sl.x, sl.y, sl.z, sl.yaw);
        else if (sl.pool === 'ori') {
          if (sl.tilt) poolOriRack.pushTilt(sl.x, sl.y, sl.z, sl.yaw, sl.tilt, 0.68, 0.88, 0.92);
          else poolOriFull.push(sl.x, sl.y, sl.z, sl.yaw, 0.94, 0.92, 0.94);
        } else {
          if (sl.tilt) poolAgvBlue.pushTilt(sl.x, sl.y, sl.z, sl.yaw, sl.tilt, 0.74, 0.88, 0.92);
          else poolAgvBlue.push(sl.x, sl.y, sl.z, sl.yaw, 0.94, 0.92, 0.94);
        }
      }
      const [dw, dh, dd] = sl.dims;
      selectedSkuHighlight3d.visible = true;
      selectedSkuHighlight3d.position.set(sl.x, sl.y + dh * 0.48, sl.z);
      selectedSkuHighlight3d.rotation.set(0, sl.yaw, 0);
      const ud = selectedSkuHighlight3d.userData;
      const scPulse = 1.03 + 0.04 * pulse;
      ud.glow.scale.set(dw * scPulse, dh * scPulse, dd * scPulse);
      ud.frame.scale.set(dw * scPulse, dh * scPulse, dd * scPulse);
      ud.beacon.position.y = dh * 0.55 + 0.24 + 0.07 * pulse;
      const colHex = evSel.status === 2 ? 0xdc2626 : evSel.status === 1 ? 0xf59e0b : 0x06b6d4;
      ud.glow.material.color.setHex(colHex);
      ud.frame.material.color.setHex(colHex);
      ud.beacon.material.color.setHex(colHex);

      const isJa = currentLang === 'ja';
      const pinTxt = isJa
        ? `${evSel.sk.part_no} · ${Math.round(evSel.hand)}個 (${fmtBoxQty(evSel.boxes, true)}) · ${sl.locJa}`
        : `${evSel.sk.part_no} · ${Math.round(evSel.hand)} pcs (${fmtBoxQty(evSel.boxes, false)}) · ${sl.locVi}`;
      selectedSkuPin3d.active = true;
      selectedSkuPin3d.pos.set(sl.x, sl.y + dh + 0.28, sl.z);
      if (selectedSkuPin3d.lastText !== pinTxt) {
        selectedSkuPin3d.el.textContent = pinTxt;
        selectedSkuPin3d.lastText = pinTxt;
        selectedSkuPin3d.dimsDirty = true;
      }
    } else {
      selectedSkuHighlight3d.visible = false;
      selectedSkuPin3d.active = false;
    }
  }
}

function _update3DKitTraysAndGantries(sc, invSnap) {
  // 5) Animate 80 black compartmented KIT trays + 8 overhead pulley gantries (16 cradles + 16 counterweights):
  //    - K1->K9 & K11->K19: smooth glide along Tier-3 Placon roller bridges
  //    - K10->K11 (East) & K20->K1 (West): 5-phase overhead pulley lift UP -> roll OVER corridor (2.32 m) -> lower DOWN!
  const taktKit = (sc && sc.takt_s) || 115.0;
  const shSpanKit = (sc && sc.shift_s) || 27370.0;
  const phaseKit = (simTime % shSpanKit) % taktKit;
  const kitSlideDur = 12.0; // smooth 12-second transfer & overhead pulley cycle at end of each 115 s Takt
  const rawU = phaseKit >= (taktKit - kitSlideDur) ? Math.max(0, Math.min(1, (phaseKit - (taktKit - kitSlideDur)) / kitSlideDur)) : 0;
  const resetU = phaseKit < 4.0 ? _smooth013D(phaseKit / 4.0) : 1.0;
  const easeKit = rawU > 0 ? _smooth013D(rawU) : 0;
  const kitYLow = 1.348;
  const kitYTop = 2.382;
  const cradleYLow = 1.318;
  const cradleYTop = 2.352;
  const kitPitch = 0.244; // +14 deg tilted toward operator on workbench Tier 3
  const subEase = (a, b, u) => _smooth013D((u - a) / (b - a));
  const pushOverheadKit = (xFrom, zFrom, yawFrom, xTo, zTo, yawTo, bxGate, u) => {
    let kx, ky, kz, kyaw, kpitch;
    if (u < 0.16) {
      const p = subEase(0.0, 0.16, u);
      kx = xFrom + (bxGate - xFrom) * p;
      ky = kitYLow;
      kz = zFrom;
      kyaw = yawFrom;
      kpitch = kitPitch * (1 - p);
    } else if (u < 0.38) {
      const p = subEase(0.16, 0.38, u);
      kx = bxGate;
      ky = kitYLow + (kitYTop - kitYLow) * p;
      kz = zFrom;
      kyaw = yawFrom;
      kpitch = 0;
    } else if (u < 0.62) {
      const p = subEase(0.38, 0.62, u);
      kx = bxGate;
      ky = kitYTop;
      kz = zFrom + (zTo - zFrom) * p;
      kyaw = yawFrom;
      kpitch = 0;
    } else if (u < 0.84) {
      const p = subEase(0.62, 0.84, u);
      kx = bxGate;
      ky = kitYTop + (kitYLow - kitYTop) * p;
      kz = zTo;
      kyaw = yawTo;
      kpitch = 0;
    } else {
      const p = subEase(0.84, 1.0, u);
      kx = bxGate + (xTo - bxGate) * p;
      ky = kitYLow;
      kz = zTo;
      kyaw = yawTo;
      kpitch = kitPitch * p;
    }
    poolKitTray.pushTilt(kx, ky, kz, kyaw, kpitch);
  };
  const kbMap = typeof computeAllLineKanban === 'function' ? computeAllLineKanban(sc, simTime) : null;
  for (const [uName, kList] of Object.entries(kitFlowByUnit)) {
    if (!activeUnitsSet3d.has(uName)) continue;
    let unitHalted = Boolean(kbMap && kbMap[uName] && kbMap[uName].isStopped);
    if (!unitHalted && invSnap) {
      for (let k = 0; k < kList.length; k++) {
        const stInfo = invSnap.stationStatus[kList[k].stKey];
        if (stInfo && stInfo.status === 2) { unitHalted = true; break; }
      }
    }
    const uProg = unitHalted ? 0 : easeKit;
    const uLin = unitHalted ? 0 : rawU;
    const gInfo = kitGantryByUnit[uName];
    if (gInfo) {
      let ySend = cradleYLow;
      let yRecv = cradleYTop;
      if (uLin > 0) {
        if (uLin < 0.16) ySend = cradleYLow;
        else if (uLin < 0.38) ySend = cradleYLow + (cradleYTop - cradleYLow) * subEase(0.16, 0.38, uLin);
        else if (uLin < 0.66) ySend = cradleYTop;
        else ySend = cradleYTop + (cradleYLow - cradleYTop) * subEase(0.66, 0.96, uLin);

        if (uLin < 0.62) yRecv = cradleYTop;
        else if (uLin < 0.84) yRecv = cradleYTop + (cradleYLow - cradleYTop) * subEase(0.62, 0.84, uLin);
        else yRecv = cradleYLow;
      } else if (!unitHalted) {
        yRecv = cradleYLow + (cradleYTop - cradleYLow) * resetU;
      }
      const cwY = yc => 2.24 - (yc - cradleYLow) * 0.78;
      poolKitCradle.push(gInfo.bxE, ySend, gInfo.zS, 0);
      poolKitCw.push(gInfo.bxE, cwY(ySend), gInfo.lnZ + 0.85, 0);
      poolKitCradle.push(gInfo.bxE, yRecv, gInfo.zN, 0);
      poolKitCw.push(gInfo.bxE, cwY(yRecv), gInfo.lnZ - 0.85, 0);
      poolKitCradle.push(gInfo.bxW, ySend, gInfo.zN, 0);
      poolKitCw.push(gInfo.bxW, cwY(ySend), gInfo.lnZ - 0.85, 0);
      poolKitCradle.push(gInfo.bxW, yRecv, gInfo.zS, 0);
      poolKitCw.push(gInfo.bxW, cwY(yRecv), gInfo.lnZ + 0.85, 0);
    }
    for (let k = 0; k < kList.length; k++) {
      const cur = kList[k];
      const curZ = cur.wbZ - cur.dir * 0.209;
      if (uProg <= 0) {
        poolKitTray.pushTilt(cur.wbX, kitYLow, curZ, cur.wbYaw, kitPitch);
      } else if (k === 9 && kList[10] && gInfo) {
        const nxt = kList[10];
        pushOverheadKit(cur.wbX, curZ, cur.wbYaw, nxt.wbX, nxt.wbZ - nxt.dir * 0.209, nxt.wbYaw, gInfo.bxE, uLin);
      } else if (k === kList.length - 1 && kList[0] && gInfo) {
        const nxt = kList[0];
        pushOverheadKit(cur.wbX, curZ, cur.wbYaw, nxt.wbX, nxt.wbZ - nxt.dir * 0.209, nxt.wbYaw, gInfo.bxW, uLin);
      } else {
        const nxt = kList[k + 1];
        const kx = cur.wbX + (nxt.wbX - cur.wbX) * uProg;
        poolKitTray.pushTilt(kx, kitYLow, curZ, cur.wbYaw, kitPitch);
      }
    }
  }
  // Animate sub-assembly WIP units resting/passing across the 72 elevated wooden transfer bridges (Photos 3 & 4)
  if (poolWipUnit) {
    for (let wi = 0; wi < woodBridgeSpecs.length; wi++) {
      const sp = woodBridgeSpecs[wi];
      if (!activeUnitsSet3d.has(sp.unit)) continue;
      const halted = Boolean(kbMap && kbMap[sp.unit] && kbMap[sp.unit].isStopped);
      const slide = halted ? 0.5 : (0.18 + 0.64 * (rawU > 0 ? easeKit : 0.5));
      const wx = sp.midX + (slide - 0.5) * Math.min(0.46, sp.span * 0.55) * (sp.dir > 0 ? 1 : -1);
      poolWipUnit.push(wx, 1.185, sp.woodZ, sp.yaw);
    }
  }
}

function _update3DLineKanbanBoards(sc, pulse) {
  if (typeof computeAllLineKanban !== 'function') return;
  const kbMap = computeAllLineKanban(sc, simTime);
  for (const [u, rec] of Object.entries(kanbanBoards3d)) {
    if (!activeUnitsSet3d.has(u)) continue;
    const st = kbMap[u];
    if (!st) continue;
    const stopSecInt = Math.round(st.stoptimeS);
    const key = `${st.plan}|${st.target}|${st.actual}|${stopSecInt}|${st.isStopped ? 1 : 0}|${st.stopInfo || ''}`;
    if (key !== rec.lastKey) {
      rec.lastKey = key;
      drawKanbanCanvas3d(rec, st);
    }
    if (rec.beaconMat) {
      if (st.isStopped) {
        rec.beaconMat.color.setHex(0xef4444);
        rec.beaconMat.emissive.setHex(0xdc2626);
        rec.beaconMat.emissiveIntensity = 0.8 + 1.4 * pulse;
      } else {
        rec.beaconMat.color.setHex(0x22c55e);
        rec.beaconMat.emissive.setHex(0x16a34a);
        rec.beaconMat.emissiveIntensity = 0.45;
      }
    }
  }
}

function _update3DDispatchBeams(evalMap, invSnap) {
  // Live 3D Dispatch Signal Beams using pre-allocated pool (zero BufferGeometry alloc/dispose)
  let usedBeams = 0;
  for (const al of alertLabels3d) al.active = false;
  if (!cleanViewMode && stdColorMode === 'inv' && invSnap && invSnap.topBeams.length) {
    let alIdx = 0;
    const shownAlertSt = new Set();
    const beams = invSnap.topBeams;
    const lim = Math.min(BEAM_POOL_SIZE, beams.length);
    for (let bi = 0; bi < lim; bi++) {
      const bm = beams[bi];
      const stMeta = stationByKey[bm.stKey];
      const vEv = evalMap[bm.vehId];
      if (!stMeta || !vEv) continue;
      const bp = beamPool3d[usedBeams++];
      const x0 = stMeta.x, y0 = 1.2, z0 = stMeta.rackZ;
      const x2 = vEv.x, y2 = 1.3, z2 = vEv.z;
      const mx = (x0 + x2) * 0.5;
      const mz = (z0 + z2) * 0.5;
      const dist = Math.hypot(x2 - x0, z2 - z0);
      const my = Math.min(11, 3.2 + dist * 0.09);
      const arr = bp.arr;
      for (let s = 0; s < BEAM_SEG_PTS; s++) {
        const u = s / (BEAM_SEG_PTS - 1);
        const omt = 1 - u;
        const w0 = omt * omt;
        const w1 = 2 * omt * u;
        const w2 = u * u;
        const o = s * 3;
        arr[o] = w0 * x0 + w1 * mx + w2 * x2;
        arr[o + 1] = w0 * y0 + w1 * my + w2 * y2;
        arr[o + 2] = w0 * z0 + w1 * mz + w2 * z2;
      }
      bp.posAttr.needsUpdate = true;
      bp.mat.color.setHex(bm.status === 2 ? 0xdc2626 : bm.isSelected ? 0x0284c7 : 0xf59e0b);
      bp.mat.opacity = bm.isSelected || bm.status === 2 ? 0.95 : 0.62;
      bp.line.visible = true;

      if (alIdx < alertLabels3d.length && !shownAlertSt.has(bm.stKey)) {
        shownAlertSt.add(bm.stKey);
        const al = alertLabels3d[alIdx++];
        if (al.stKey !== bm.stKey) al.lastSlotIdx = 0;
        al.active = true;
        al.stKey = bm.stKey;
        al.isCrit = bm.status === 2;
        al.isSelected = Boolean(bm.isSelected);
        al.pos.set(x0, 2.0, z0);
        const nextCls = 'lbl-3d is-alert' + (bm.status === 2 ? ' is-crit' : '');
        if (al.lastCls !== nextCls) { al.el.className = nextCls; al.lastCls = nextCls; al.dimsDirty = true; }
        const etaTxt = bm.etaS !== null ? ` · ${bm.etaS}s` : '';
        const nextTxt = `${stMeta.std} → ${bm.vehId}${etaTxt}`;
        if (al.lastText !== nextTxt) { al.el.textContent = nextTxt; al.lastText = nextTxt; al.dimsDirty = true; }
      }
    }
  }
  for (let i = usedBeams; i < beamPool3d.length; i++) {
    beamPool3d[i].line.visible = false;
  }
}

function _update3DVehiclesAndAttachments(sc, evalMap, filtering, activeCtuSwapByVehId, activeCtuPt1ByVehId, activeAcrXferByVehId) {
  for (const v of sc.vehicles) {
    const entry = vehicleMeshes[v.id];
    if (!entry) continue;
    const vis = visibleFleets.has(v.fleet);
    entry.holder.visible = vis;
    if (!vis) continue;
    const ev = evalMap[v.id];
    const match = isStateHighlighted(ev.stateIdx);
    const ctuSwap = v.fleet === 'CTU' ? activeCtuSwapByVehId[v.id] : null;
    const acrXfer = v.fleet === 'ACR' ? activeAcrXferByVehId[v.id] : null;
    entry.holder.position.set(ctuSwap ? ctuSwap.alignedVehX : ev.x, 0.02, ev.z);
    entry.holder.rotation.y = acrXfer ? acrXfer.effYaw : ev.yaw;
    const sVeh = filtering ? (match ? 1.15 : 0.72) : 1.0;
    entry.model.scale.set(sVeh, sVeh, sVeh);
    entry.halo.visible = !cleanViewMode;
    if (!cleanViewMode) {
      const sHalo = filtering ? (match ? 2.1 : 0.45) : 1.15;
      entry.halo.scale.set(sHalo, 1, sHalo);
      entry.haloMat.color.set(STATE_COLORS[ev.stateIdx]);
      entry.haloMat.opacity = filtering ? (match ? 1.0 : 0.16) : 0.92;
    }
    // Animate ACR right-hand-only telescopic paddle fork (-X local = RIGHT side of travel!) & 5-tier mast lift
    if (v.fleet === 'ACR' && entry.acrFork && entry.acrLift) {
      if (acrXfer) {
        entry.acrFork.position.x = acrXfer.forkX;
        entry.acrLift.position.y = acrXfer.liftY;
      } else {
        entry.acrFork.position.x = 0;
        entry.acrLift.position.y = 1.18;
      }
    }
    // Animate CTU simultaneous dual upper/lower telescopic arms (transfer_unit + lower_fork)
    const ctuPt1 = v.fleet === 'CTU' ? activeCtuPt1ByVehId[v.id] : null;
    if (v.fleet === 'CTU' && entry.ctuUpperFork && entry.ctuLowerFork) {
      if (ctuSwap) {
        const dxW = ctuSwap.stRec.stdX - ctuSwap.alignedVehX;
        const dzW = ctuSwap.stRec.stdZ - ev.z;
        const localSide = dxW * Math.cos(ev.yaw) - dzW * Math.sin(ev.yaw);
        const sideSign = localSide >= 0 ? 1 : -1;
        const ext = sideSign * 0.48 * ctuSwap.reach;
        entry.ctuUpperFork.position.x = ext;
        entry.ctuLowerFork.position.x = ext;
      } else if (ctuPt1) {
        // Point 1 AMS exit conveyor pickup: CTU faces strictly NORTH (yaw=PI) so +X local = -X West (LEFT side) straight onto Pt1!
        entry.ctuUpperFork.position.x = 0.48 * ctuPt1.reach;
        entry.ctuLowerFork.position.x = 0;
      } else if (ev.stateIdx === 3) {
        const f = ev.segFrac || 0;
        const pulseFork = Math.sin(f * Math.PI) * 0.46;
        if (Math.abs(ev.x - (-13.0)) < 2.0) {
          // Point 32 empty Oricon return bay (lower arm only, LEFT side facing West)
          const localSide = (-16.5 - ev.x) * Math.cos(ev.yaw) - (4.0 - ev.z) * Math.sin(ev.yaw);
          entry.ctuUpperFork.position.x = 0;
          entry.ctuLowerFork.position.x = (localSide >= 0 ? 1 : -1) * pulseFork;
        } else {
          entry.ctuUpperFork.position.x = 0;
          entry.ctuLowerFork.position.x = 0;
        }
      } else {
        entry.ctuUpperFork.position.x = 0;
        entry.ctuLowerFork.position.x = 0;
      }
    }
    const isCtuSwapNow = Boolean(ctuSwap) || Boolean(ctuPt1 && ctuPt1.hideOnboard) || Boolean(acrXfer && acrXfer.hideOnboard);
    if (isCtuSwapNow !== entry.wasCtuSwap || ev.full !== entry.lastFull || ev.empty !== entry.lastEmpty) {
      entry.wasCtuSwap = isCtuSwapNow;
      entry.lastFull = ev.full;
      entry.lastEmpty = ev.empty;
      const cn = entry.cargoNodes;
      const hasFull = !isCtuSwapNow && ev.full > 0;
      const hasEmpty = !isCtuSwapNow && ev.empty > 0;
      for (let i = 0; i < cn.empty.length; i++) cn.empty[i].visible = hasEmpty;
      for (let i = 0; i < cn.active.length; i++) cn.active[i].visible = hasFull;
      for (let i = 0; i < cn.full.length; i++) cn.full[i].visible = hasFull;
      const s1 = v.fleet === 'AMM' ? false : ev.full >= 1;
      const s2 = v.fleet === 'AMM' ? (ev.full + ev.empty > 0) : ev.full >= 2;
      const s3 = ev.full >= 3;
      for (let i = 0; i < cn.slot1.length; i++) cn.slot1[i].visible = s1;
      for (let i = 0; i < cn.slot2.length; i++) cn.slot2[i].visible = s2;
      for (let i = 0; i < cn.slot3.length; i++) cn.slot3[i].visible = s3;
    }
  }
}

function _update3DAuxiliaryAutomation() {
  // Animate auxiliary Cellcon/HAN-C automation (grey CELL-入庫 robot on linear rail, PA 2 HAN_C lifts, 4 Cellcon lifts, orange EV3 sorter)
  if (animCellInCarriage) animCellInCarriage.position.z = Math.sin(simTime * 0.22) * 1.25;
  if (animCellInRobot) animCellInRobot.rotation.y = Math.sin(simTime * 0.65) * 0.42;
  if (animSorterRobot) animSorterRobot.rotation.y = Math.sin(simTime * 0.55 + 1.2) * 0.52;
  if (animHanCEastLift) animHanCEastLift.position.y = 0.78 + Math.sin(simTime * 0.35) * 0.16;
  if (animHanCWestLift) animHanCWestLift.position.y = 1.46 + Math.sin(simTime * 0.28 + 1.0) * 0.70;
  if (animHanCSlideBox) {
    // True gravity-flow downhill roll along top tier 8 (rests docked at tail of East queue s=1.655 m for 60% of cycle; glides smoothly downhill during 40% feed window)
    const u = (((simTime * 0.08) + 0.62) % 1.0 + 1.0) % 1.0;
    const ease = u < 0.42 ? Math.pow(u / 0.42, 1.45) : 1.0;
    const sPos = 0.26 + ease * (1.655 - 0.26);
    animHanCSlideBox.position.x = -2.74 + Math.cos(-0.065599) * sPos;
    animHanCSlideBox.position.y = 2.205 + Math.sin(-0.065599) * sPos;
  }
  for (let li = 0; li < animCellconLifts.length; li++) {
    const lf = animCellconLifts[li];
    lf.node.position.y = Math.max(0.45, Math.min(2.30, lf.baseY + Math.sin(simTime * 0.30 + lf.phase) * 0.48));
  }
}

function update3D(evalMap, invSnap) {
  if (!threeOk) return;
  const sc = DES_TRACES.scenarios[currentKey];
  if (!sc) return;
  const filtering = !cleanViewMode && selectedStates.size > 0;
  const pulse = 0.5 + 0.5 * Math.sin(performance.now() * 0.008);

  _update3DStationStatusMats(invSnap, pulse);

  const activeCtuSwapByVehId = {};
  const activeCtuPt1ByVehId = {};
  const activeAcrXferByVehId = {};
  if (poolOriFull && poolOriRack && poolOriIn && poolOriEmpty && poolAgvBlue && poolGreenTote && poolCarton && poolCellcon && poolKitTray && poolKitCradle && poolKitCw) {
    poolOriFull.reset();
    poolOriRack.reset();
    poolOriIn.reset();
    poolOriEmpty.reset();
    poolAgvBlue.reset();
    poolGreenTote.reset();
    poolCarton.reset();
    poolCellcon.reset();
    poolKitTray.reset();
    poolKitCradle.reset();
    poolKitCw.reset();
    if (poolWipUnit) poolWipUnit.reset();
    const { tDs, activeVehSwapSt, activeOpTurn } = _update3DConveyorAndTransfers(
      sc, evalMap, pulse, activeCtuSwapByVehId, activeCtuPt1ByVehId, activeAcrXferByVehId
    );
    _update3DStationBoxesAndSkuBeacon(sc, invSnap, pulse, tDs, activeVehSwapSt, activeOpTurn);
    _update3DKitTraysAndGantries(sc, invSnap);
    poolOriFull.commit();
    poolOriRack.commit();
    poolOriIn.commit();
    poolOriEmpty.commit();
    poolAgvBlue.commit();
    poolGreenTote.commit();
    poolCarton.commit();
    poolCellcon.commit();
    poolKitTray.commit();
    poolKitCradle.commit();
    poolKitCw.commit();
    if (poolWipUnit) poolWipUnit.commit();
  }

  _update3DLineKanbanBoards(sc, pulse);

  _update3DDispatchBeams(evalMap, invSnap);
  _update3DVehiclesAndAttachments(sc, evalMap, filtering, activeCtuSwapByVehId, activeCtuPt1ByVehId, activeAcrXferByVehId);
  _update3DAuxiliaryAutomation();
  if (followCam.active) {
    stepFollowCam(evalMap, window._lastTickDt || 0.016);
  } else if (videoTour.active) {
    applyVideoTourPose(videoTour.elapsedS, evalMap, false);
  } else if (!camAnim) {
    controls.update();
  }
  renderer.render(scene, camera);
  update3DLabelsOverlay();
  need3dRender = false;
}
