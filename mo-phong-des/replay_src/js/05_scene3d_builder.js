// Procedural 3D template & scene-section builders (modularized from init3D)

function _cloneEmptyConveyorSeg3D() {
  const seg = templates3d['conveyor_seg.glb'].clone();
  seg.traverse(obj => {
    if (obj.name && obj.name.startsWith('cargo_slot')) obj.visible = false;
  });
  return seg;
}

function _mergeBoxesByMat3D(items) {
  // Merge multiple oriented BoxGeometry items sharing identical material into 1 BufferGeometry per material (5-10x faster WebGL)
  const byMat = new Map();
  const tmpM = new THREE.Matrix4();
  const tmpE = new THREE.Euler(0, 0, 0, 'YXZ');
  const tmpQ = new THREE.Quaternion();
  const tmpP = new THREE.Vector3();
  const tmpS = new THREE.Vector3(1, 1, 1);
  for (const it of items) {
    const g = new THREE.BoxGeometry(it.sx, it.sy, it.sz);
    tmpP.set(it.x, it.y, it.z);
    tmpE.set(it.rx || 0, it.ry || 0, it.rz || 0);
    tmpQ.setFromEuler(tmpE);
    tmpM.compose(tmpP, tmpQ, tmpS);
    g.applyMatrix4(tmpM);
    let arr = byMat.get(it.mat);
    if (!arr) { arr = []; byMat.set(it.mat, arr); }
    arr.push(g);
  }
  const grp = new THREE.Group();
  for (const [mat, geoms] of byMat.entries()) {
    let vTot = 0, iTot = 0;
    for (const g of geoms) {
      vTot += g.attributes.position.count;
      iTot += g.index ? g.index.count : g.attributes.position.count;
    }
    const pos = new Float32Array(vTot * 3);
    const nrm = new Float32Array(vTot * 3);
    const idx = new Uint32Array(iTot);
    let vOff = 0, iOff = 0;
    for (const g of geoms) {
      const pArr = g.attributes.position.array;
      const nArr = g.attributes.normal.array;
      pos.set(pArr, vOff * 3);
      nrm.set(nArr, vOff * 3);
      if (g.index) {
        const gIdx = g.index.array;
        for (let k = 0; k < gIdx.length; k++) idx[iOff + k] = gIdx[k] + vOff;
        iOff += gIdx.length;
      } else {
        const cnt = g.attributes.position.count;
        for (let k = 0; k < cnt; k++) idx[iOff + k] = vOff + k;
        iOff += cnt;
      }
      vOff += g.attributes.position.count;
      g.dispose();
    }
    const mg = new THREE.BufferGeometry();
    mg.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    mg.setAttribute('normal', new THREE.BufferAttribute(nrm, 3));
    mg.setIndex(new THREE.BufferAttribute(idx, 1));
    grp.add(new THREE.Mesh(mg, mat));
  }
  return grp;
}

function _srgbStdMat(opts) {
  const m = new THREE.MeshStandardMaterial(opts);
  if (m.color && typeof m.color.convertSRGBToLinear === 'function') m.color.convertSRGBToLinear();
  return m;
}

function _buildKitTrayTemplate3d() {
  // Authentic black compartmented KIT tray gliding K_i -> K_{i+1} on Tier 3 rollers (Photos 1, 2, 3, 6, 7)
  const bodyMat = _srgbStdMat({ color: 0x181c22, roughness: 0.52, metalness: 0.06 });
  const divMat = _srgbStdMat({ color: 0x334155, roughness: 0.50, metalness: 0.10 });
  const lblMat = _srgbStdMat({ color: 0xf8fafc, roughness: 0.72, metalness: 0.0 });
  return _mergeBoxesByMat3D([
    { mat: bodyMat, sx: 0.52, sy: 0.016, sz: 0.30, x: 0, y: 0.008, z: 0 },
    { mat: bodyMat, sx: 0.52, sy: 0.072, sz: 0.018, x: 0, y: 0.044, z: -0.141 },
    { mat: bodyMat, sx: 0.52, sy: 0.072, sz: 0.018, x: 0, y: 0.044, z: 0.141 },
    { mat: bodyMat, sx: 0.018, sy: 0.072, sz: 0.264, x: -0.251, y: 0.044, z: 0 },
    { mat: bodyMat, sx: 0.018, sy: 0.072, sz: 0.264, x: 0.251, y: 0.044, z: 0 },
    { mat: divMat, sx: 0.012, sy: 0.056, sz: 0.260, x: -0.085, y: 0.036, z: 0 },
    { mat: divMat, sx: 0.012, sy: 0.056, sz: 0.260, x: 0.085, y: 0.036, z: 0 },
    { mat: lblMat, sx: 0.16, sy: 0.034, sz: 0.006, x: 0, y: 0.044, z: 0.152 },
  ]);
}

function _buildKitCradleTemplate3d() {
  // Animated moving Placon roller elevator cradle inside each lifter tower
  const aluMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.34, metalness: 0.72 });
  const placonMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.36, metalness: 0.06 });
  const trimMat = new THREE.MeshStandardMaterial({ color: 0x10b981, roughness: 0.42, metalness: 0.15 });
  return _mergeBoxesByMat3D([
    { mat: aluMat, sx: 0.46, sy: 0.026, sz: 0.028, x: 0, y: 0, z: -0.18 },
    { mat: aluMat, sx: 0.46, sy: 0.026, sz: 0.028, x: 0, y: 0, z: 0.18 },
    { mat: trimMat, sx: 0.028, sy: 0.032, sz: 0.40, x: -0.22, y: 0.003, z: 0 },
    { mat: trimMat, sx: 0.028, sy: 0.032, sz: 0.40, x: 0.22, y: 0.003, z: 0 },
    { mat: placonMat, sx: 0.42, sy: 0.024, sz: 0.042, x: 0, y: 0.018, z: -0.11 },
    { mat: placonMat, sx: 0.42, sy: 0.024, sz: 0.042, x: 0, y: 0.018, z: 0.11 },
  ]);
}

function _buildKitCwTemplate3d() {
  // Synchronized pulley counterweight block riding opposite the roller cradle on outer guide rail
  const steelMat = new THREE.MeshStandardMaterial({ color: 0x64748b, roughness: 0.38, metalness: 0.75 });
  const clampMat = new THREE.MeshStandardMaterial({ color: 0x16a34a, roughness: 0.40, metalness: 0.18 });
  return _mergeBoxesByMat3D([
    { mat: steelMat, sx: 0.24, sy: 0.28, sz: 0.042, x: 0, y: 0, z: 0 },
    { mat: clampMat, sx: 0.26, sy: 0.036, sz: 0.052, x: 0, y: 0.14, z: 0 },
  ]);
}

function _buildGreenToteTemplate3d() {
  // Dark-green industrial plastic crate visible under green workbench & lower tier of 2T black rack (Photos 3, 4, 5, 6)
  const bodyMat = _srgbStdMat({ color: 0x14532d, roughness: 0.50, metalness: 0.04 });
  const rimMat = _srgbStdMat({ color: 0x166534, roughness: 0.44, metalness: 0.05 });
  const lblMat = _srgbStdMat({ color: 0xf8fafc, roughness: 0.72, metalness: 0.0 });
  return _mergeBoxesByMat3D([
    { mat: bodyMat, sx: 0.46, sy: 0.27, sz: 0.34, x: 0, y: 0.135, z: 0 },
    { mat: rimMat, sx: 0.48, sy: 0.024, sz: 0.36, x: 0, y: 0.282, z: 0 },
    { mat: lblMat, sx: 0.13, sy: 0.078, sz: 0.346, x: 0.06, y: 0.15, z: 0 },
  ]);
}

function _buildLiteOriconTemplate3d() {
  // 60-tri visual-parity Oricon tote for static rear/aux rack storage (sRGB->Linear matched to oricon_box.glb)
  const bodyMat = _srgbStdMat({ color: 0x1a1e24, roughness: 0.54, metalness: 0.04 });
  const lidMat = _srgbStdMat({ color: 0x7cc5e3, roughness: 0.44, metalness: 0.05 });
  const latchMat = _srgbStdMat({ color: 0xea580c, roughness: 0.46, metalness: 0.02 });
  const lblMat = _srgbStdMat({ color: 0xf8fafc, roughness: 0.72, metalness: 0.0 });
  return _mergeBoxesByMat3D([
    { mat: bodyMat, sx: 0.53, sy: 0.275, sz: 0.366, x: 0, y: 0.1375, z: 0 },
    { mat: lidMat, sx: 0.548, sy: 0.044, sz: 0.382, x: 0, y: 0.296, z: 0 },
    { mat: latchMat, sx: 0.09, sy: 0.026, sz: 0.388, x: -0.14, y: 0.282, z: 0 },
    { mat: lblMat, sx: 0.12, sy: 0.072, sz: 0.372, x: 0.04, y: 0.16, z: 0 },
  ]);
}

function _init3DRendererLightsAndTemplates() {
  labels3dLayer.innerHTML = '';
  labels3dLeadersSvg = null;
  ensureLabels3dLeadersSvg();
  projLabels3d.length = 0;
  alertLabels3d.length = 0;
  stationPickList3d.length = 0;

  scene = new THREE.Scene();
  scene.background = new THREE.Color('#bfd0e2');
  const w = view3d.clientWidth || 1040;
  const h = view3d.clientHeight || 600;
  camera = new THREE.PerspectiveCamera(42, w / h, 0.2, 320);
  renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(w, h);
  renderer.outputEncoding = THREE.sRGBEncoding;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.96;
  view3d.insertBefore(renderer.domElement, labels3dLayer);

  controls = new THREE.OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.maxPolarAngle = Math.PI * 0.485;
  controls.addEventListener('change', () => { need3dRender = true; update3DLabelsOverlay(); });
  controls.addEventListener('start', () => {
    if (camAnim) cancelCamAnim();
    if (videoTour.active) stopVideoTour();
    if (followCam.active && followCam.pov === '3rd') {
      followCam.chaseAutoAlign = false;
    }
    if (activeCleanCam !== null) {
      activeCleanCam = null;
      syncCleanCamButtons();
    }
  });
  renderer.domElement.addEventListener('pointerdown', ev => {
    if (followCam.active && followCam.pov === '1st' && ev.button === 0) {
      followCam.fpvDragging = true;
      followCam.fpvLastClientX = ev.clientX;
    }
  });
  window.addEventListener('pointermove', ev => {
    if (!followCam.fpvDragging) return;
    if (!followCam.active || followCam.pov !== '1st') { followCam.fpvDragging = false; return; }
    const dx = ev.clientX - followCam.fpvLastClientX;
    followCam.fpvLastClientX = ev.clientX;
    followCam.fpvLookOffset = Math.max(-1.15, Math.min(1.15, followCam.fpvLookOffset - dx * 0.0055));
    need3dRender = true;
  });
  window.addEventListener('pointerup', () => { followCam.fpvDragging = false; });
  renderer.domElement.addEventListener('dblclick', () => {
    if (followCam.active) {
      followCam.fpvLookOffset = 0;
      followCam.chaseAutoAlign = true;
      need3dRender = true;
    }
  });

  scene.add(new THREE.HemisphereLight(0xf8fafc, 0x475569, 0.72));
  const sun = new THREE.DirectionalLight(0xffffff, 0.90);
  sun.position.set(28, 52, 32);
  scene.add(sun);
  const fill = new THREE.DirectionalLight(0x93c5fd, 0.36);
  fill.position.set(-34, 24, -26);
  scene.add(fill);

  // Parse all 20 decompressed GLB models once into templates
  for (const name of Object.keys(GLB_B64)) {
    templates3d[name] = parseGLB(glbBytesMap[name] || GLB_B64[name]);
  }
}

function _build3DFloorWallAndZones(geo, wh) {
  // Floor: Warehouse (left, X = -102..0, Z = -28..+28) + Workshop (right, X = 0..+92) — covers full 8-rack AMS + Express Ring
  const whFloor = new THREE.Mesh(
    new THREE.PlaneGeometry(102, 56),
    new THREE.MeshStandardMaterial({ color: 0xd0dce8, roughness: 0.96 })
  );
  whFloor.rotation.x = -Math.PI / 2;
  whFloor.position.set(-51, 0, 0);
  scene.add(whFloor);

  const wsFloor = new THREE.Mesh(
    new THREE.PlaneGeometry(92, 56),
    new THREE.MeshStandardMaterial({ color: 0xc2dbd0, roughness: 0.96 })
  );
  wsFloor.rotation.x = -Math.PI / 2;
  wsFloor.position.set(46, 0, 0);
  scene.add(wsFloor);

  const grid = new THREE.GridHelper(204, 42, 0x64748b, 0x9fb0c2);
  grid.position.set(-4, 0.01, 0);
  scene.add(grid);

  // Dividing wall at X=0 with SINGLE shared shutter doorway opening (Z = -2.4 .. +2.4)
  const wallMat = new THREE.MeshStandardMaterial({ color: 0x475569, roughness: 0.72, transparent: true, opacity: 0.78 });
  const wallN = new THREE.Mesh(new THREE.BoxGeometry(0.55, 4.4, 23.6), wallMat);
  wallN.position.set(0, 2.2, -14.2);
  scene.add(wallN);
  const wallS = new THREE.Mesh(new THREE.BoxGeometry(0.55, 4.4, 23.6), wallMat);
  wallS.position.set(0, 2.2, 14.2);
  scene.add(wallS);
  const header = new THREE.Mesh(
    new THREE.BoxGeometry(0.65, 1.2, 5.2),
    new THREE.MeshStandardMaterial({ color: 0xea580c, roughness: 0.45 })
  );
  header.position.set(0, 3.8, 0.0);
  scene.add(header);
  addProjectedLabel(new THREE.Vector3(0, 5.3, 0.0), () => tUI().door3d, 'is-door');

  // Zone pads & EV corridor (true 1:1 Total layout.2 warehouse geometry)
  if (geo.ev_corridor) {
    const ev = geo.ev_corridor;
    const evMesh = new THREE.Mesh(
      new THREE.PlaneGeometry(ev.w, ev.d),
      new THREE.MeshStandardMaterial({ color: 0xfacc15, roughness: 0.80 })
    );
    evMesh.rotation.x = -Math.PI / 2;
    evMesh.position.set(ev.x, 0.018, ev.z);
    scene.add(evMesh);
    addProjectedLabel(new THREE.Vector3(ev.x, 2.6, -7.0), 'EV', 'is-ev');
  }
  for (const [zk, z] of Object.entries(geo.zones)) {
    const col = zk.includes('ams') ? 0xcbd9f6
      : zk.includes('agv') ? 0xfef08a
      : zk === 'cellcon_racks' ? 0xd1fae5
      : zk === 'cellcon_sorter' ? 0xffedd5
      : zk.includes('amm') || zk.includes('han_c') ? 0xcbf7db
      : zk === 'ctu_home' ? 0xd0ecfe
      : zk === 'empty_bay' ? 0x4ade80
      : 0xd9e2ec;
    const pad = new THREE.Mesh(
      new THREE.PlaneGeometry(z.w, z.d),
      new THREE.MeshStandardMaterial({ color: col, roughness: 0.90 })
    );
    pad.rotation.x = -Math.PI / 2;
    pad.position.set(z.x, 0.02, z.z);
    scene.add(pad);
    if (zk !== 'conveyor_out') {
      const lz = zk === 'ctu_home' ? z.z + 6.5
        : zk === 'agv_staging' ? z.z - 5.2
        : zk === 'ams_block3' ? z.z - 10.6
        : zk === 'ams_block2' ? z.z + 10.6
        : zk === 'han_c_rack' ? z.z + 0.55
        : zk === 'cellcon_racks' ? z.z - 0.35
        : zk === 'cellcon_sorter' ? z.z - 0.10
        : zk === 'amm_home' ? z.z - 1.2
        : z.z;
      const ly = zk.includes('ams') ? 4.4 : zk === 'cellcon_racks' ? 3.7 : zk === 'han_c_rack' ? 3.1 : zk === 'cellcon_sorter' ? 2.45 : 2.9;
      addProjectedLabel(new THREE.Vector3(z.x, ly, lz), () => zoneLabel(zk, z.label), 'is-zone');
    }
  }

  // 3 Official Charging Points from Total layout.2 (Blue C = CTU, Green A = AMM, Yellow A = AGV) + 2 On-line ACR Chargers (Block 3 & Block 2)
  // Modeled 1:1 from real KDTVN DAIHEN D-Broad wireless inductive chargers (low 4-legged white stand, silver inverter w/ fan & red LED,
  // vertical side-mounted D-Broad coil pad at vehicle chassis height, thick gray cables, white floor tape square + yellow edge caution tag).
  chargerGroups3d.length = 0;
  if (Array.isArray(geo.charging_points)) {
    const chgWhiteMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.48, metalness: 0.06 });
    const chgAluMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.34, metalness: 0.68 });
    const chgJointMat = new THREE.MeshStandardMaterial({ color: 0x475569, roughness: 0.55, metalness: 0.30 });
    const chgBodyMat = new THREE.MeshStandardMaterial({ color: 0xd1d5db, roughness: 0.38, metalness: 0.42 });
    const chgDarkMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.55, metalness: 0.25 });
    const chgCableMat = new THREE.MeshStandardMaterial({ color: 0x9ca3af, roughness: 0.68, metalness: 0.08 });
    const chgTapeMat = new THREE.MeshBasicMaterial({ color: 0xcbd5e1, side: THREE.DoubleSide });
    const chgWarnMat = new THREE.MeshBasicMaterial({ color: 0xfacc15, side: THREE.DoubleSide });
    const chgLedRedMat = new THREE.MeshStandardMaterial({ color: 0xef4444, emissive: 0xef4444, emissiveIntensity: 0.95 });

    const buildDBroadPadTex = () => {
      const c = document.createElement('canvas');
      c.width = 192;
      c.height = 128;
      const g = c.getContext('2d');
      g.fillStyle = '#cbd5e1';
      g.fillRect(0, 0, 192, 128);
      g.strokeStyle = '#64748b';
      g.lineWidth = 6;
      g.strokeRect(5, 5, 182, 118);
      g.fillStyle = '#e2e8f0';
      g.fillRect(14, 14, 164, 100);
      // Subtle inner oval emblem + D-Broad lettering matching real DAIHEN pad
      g.strokeStyle = '#94a3b8';
      g.lineWidth = 4;
      g.beginPath();
      g.ellipse(96, 64, 64, 38, 0, 0, Math.PI * 2);
      g.stroke();
      g.fillStyle = '#1e293b';
      g.font = '800 26px "Segoe UI", Arial, sans-serif';
      g.textAlign = 'center';
      g.textBaseline = 'middle';
      g.fillText('D-Broad', 96, 59);
      g.fillStyle = '#475569';
      g.font = '700 11px "Segoe UI", Arial, sans-serif';
      g.fillText('DAIHEN WIRELESS', 96, 84);
      const tex = new THREE.CanvasTexture(c);
      tex.needsUpdate = true;
      return tex;
    };
    const buildInverterFrontTex = () => {
      const c = document.createElement('canvas');
      c.width = 256;
      c.height = 128;
      const g = c.getContext('2d');
      g.fillStyle = '#d4d8de';
      g.fillRect(0, 0, 256, 128);
      g.strokeStyle = '#94a3b8';
      g.lineWidth = 4;
      g.strokeRect(2, 2, 252, 124);
      // Red status LED bar top-left + black rocker switch bottom-left
      g.fillStyle = '#1e293b';
      g.fillRect(16, 18, 48, 14);
      g.fillStyle = '#ef4444';
      g.fillRect(21, 21, 10, 8);
      g.fillStyle = '#7f1d1d';
      g.fillRect(36, 21, 22, 8);
      g.fillStyle = '#0f172a';
      g.fillRect(16, 64, 18, 28);
      g.fillStyle = '#475569';
      g.fillRect(19, 68, 12, 10);
      // Center ventilation slots
      g.fillStyle = '#64748b';
      for (let r = 0; r < 4; r++) {
        for (let col = 0; col < 5; col++) {
          g.fillRect(82 + col * 11, 22 + r * 22, 7, 13);
        }
      }
      // Right black square cooling fan grille
      g.fillStyle = '#111827';
      g.fillRect(154, 18, 86, 86);
      g.strokeStyle = '#334155';
      g.lineWidth = 3;
      g.beginPath(); g.arc(197, 61, 35, 0, Math.PI * 2); g.stroke();
      g.beginPath(); g.arc(197, 61, 22, 0, Math.PI * 2); g.stroke();
      g.beginPath(); g.arc(197, 61, 10, 0, Math.PI * 2); g.stroke();
      g.beginPath();
      g.moveTo(160, 61); g.lineTo(234, 61);
      g.moveTo(197, 24); g.lineTo(197, 98);
      g.stroke();
      const tex = new THREE.CanvasTexture(c);
      tex.needsUpdate = true;
      return tex;
    };
    const dbPadFaceMat = new THREE.MeshStandardMaterial({ map: buildDBroadPadTex(), roughness: 0.40, metalness: 0.20 });
    const invFrontMat = new THREE.MeshStandardMaterial({ map: buildInverterFrontTex(), roughness: 0.42, metalness: 0.25 });
    const legPipeGeo = new THREE.CylinderGeometry(0.015, 0.015, 0.28, 8);
    const jointGeo = new THREE.CylinderGeometry(0.021, 0.021, 0.044, 8);
    const bracketArmGeo = new THREE.CylinderGeometry(0.013, 0.013, 0.14, 8);
    bracketArmGeo.rotateZ(Math.PI * 0.5);
    const cableCurve1 = new THREE.CatmullRomCurve3([
      new THREE.Vector3(-0.18, 0.39, 0.08),
      new THREE.Vector3(-0.22, 0.35, 0.21),
      new THREE.Vector3(0.06, 0.27, 0.25),
      new THREE.Vector3(0.26, 0.23, 0.22),
      new THREE.Vector3(0.335, 0.23, 0.16),
    ]);
    const cableCurve2 = new THREE.CatmullRomCurve3([
      new THREE.Vector3(-0.18, 0.34, 0.10),
      new THREE.Vector3(-0.21, 0.29, 0.23),
      new THREE.Vector3(0.08, 0.20, 0.26),
      new THREE.Vector3(0.26, 0.15, 0.22),
      new THREE.Vector3(0.335, 0.15, 0.16),
    ]);
    const cableGeo1 = new THREE.TubeGeometry(cableCurve1, 14, 0.011, 6, false);
    const cableGeo2 = new THREE.TubeGeometry(cableCurve2, 14, 0.011, 6, false);

    for (const cp of geo.charging_points) {
      const isAcrChg = cp.fleet === 'ACR';
      const dockX = cp.dock_x !== undefined ? cp.dock_x : cp.x;
      const dockZ = cp.dock_z !== undefined ? cp.dock_z : cp.z;

      // Subtle flat Total layout.2 floor docking marker strictly under the vehicle stop (zero overlap with charger stand)
      const innerR = isAcrChg ? 0.44 : 0.52;
      const outerR = isAcrChg ? 0.55 : 0.64;
      const dockDisc = new THREE.Mesh(
        new THREE.CircleGeometry(innerR, 24),
        new THREE.MeshBasicMaterial({ color: new THREE.Color(cp.color), transparent: true, opacity: 0.20, depthWrite: false })
      );
      dockDisc.rotation.x = -Math.PI / 2;
      dockDisc.position.set(dockX, 0.028, dockZ);
      scene.add(dockDisc);
      const dockRing = new THREE.Mesh(
        new THREE.RingGeometry(innerR, outerR, 28),
        new THREE.MeshBasicMaterial({ color: new THREE.Color(cp.color), side: THREE.DoubleSide })
      );
      dockRing.rotation.x = -Math.PI / 2;
      dockRing.position.set(dockX, 0.034, dockZ);
      scene.add(dockRing);

      // Compute low D-Broad charger stand position & facing (+X local points directly toward vehicle bumper)
      const unitX = cp.unit_x !== undefined ? cp.unit_x : (isAcrChg ? -64.86 : (cp.fleet === 'CTU' ? cp.x : cp.x + 1.06));
      const unitZ = cp.unit_z !== undefined ? cp.unit_z : (isAcrChg ? dockZ : (cp.fleet === 'CTU' ? cp.z + 1.06 : cp.z));
      const padDir = cp.pad_dir || (cp.fleet === 'CTU' ? '-Z' : '-X');
      const rotY = padDir === '-Z' ? Math.PI * 0.5 : (padDir === '+Z' ? -Math.PI * 0.5 : (padDir === '+X' ? 0 : Math.PI));

      const chgGrp = new THREE.Group();
      chgGrp.userData = { chargerId: cp.id, chargerModel: 'D-Broad', fleet: cp.fleet };

      // 1. White floor tape square (0.78 x 0.76 m) + yellow warning sticker facing vehicle track
      const tX0 = -0.34, tX1 = 0.44, tZ0 = -0.38, tZ1 = 0.38, tW = 0.044;
      const tCx = (tX0 + tX1) * 0.5, tLx = tX1 - tX0, tLz = tZ1 - tZ0;
      for (const [tx, tz, tw, td] of [
        [tCx, tZ0, tLx + tW, tW],
        [tCx, tZ1, tLx + tW, tW],
        [tX0, 0, tW, tLz],
        [tX1, 0, tW, tLz],
      ]) {
        const tape = new THREE.Mesh(new THREE.PlaneGeometry(tw, td), chgTapeMat);
        tape.rotation.x = -Math.PI * 0.5;
        tape.position.set(tx, 0.022, tz);
        chgGrp.add(tape);
      }
      const warnTag = new THREE.Mesh(new THREE.PlaneGeometry(0.046, 0.20), chgWarnMat);
      warnTag.rotation.x = -Math.PI * 0.5;
      warnTag.position.set(tX1, 0.025, 0.0);
      chgGrp.add(warnTag);

      // 2. Low 4-legged white-top aluminum tube stand (0.46 x 0.50 m, top y = 0.30 m)
      for (const lx of [-0.20, 0.20]) {
        for (const lz of [-0.22, 0.22]) {
          const leg = new THREE.Mesh(legPipeGeo, chgAluMat);
          leg.position.set(lx, 0.14, lz);
          chgGrp.add(leg);
          const jnt = new THREE.Mesh(jointGeo, chgJointMat);
          jnt.position.set(lx, 0.265, lz);
          chgGrp.add(jnt);
        }
      }
      const standTop = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.028, 0.50), chgWhiteMat);
      standTop.position.set(0, 0.295, 0);
      chgGrp.add(standTop);

      // 3. Silver/light-gray industrial inverter power box sitting on top of the low stand (y = 0.31..0.49 m)
      const invBox = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.18, 0.36), [
        chgBodyMat, chgBodyMat, chgBodyMat, chgBodyMat, invFrontMat, invFrontMat,
      ]);
      invBox.position.set(-0.02, 0.40, 0);
      chgGrp.add(invBox);
      // Glowing red status indicator dot matching real inverter front panel
      const ledDot = new THREE.Mesh(new THREE.BoxGeometry(0.014, 0.014, 0.008), chgLedRedMat);
      ledDot.position.set(-0.12, 0.455, 0.182);
      chgGrp.add(ledDot);
      // Rating/caution sticker plate on rear (-X) face
      const specPlate = new THREE.Mesh(new THREE.PlaneGeometry(0.18, 0.10), chgWhiteMat);
      specPlate.rotation.y = -Math.PI * 0.5;
      specPlate.position.set(-0.182, 0.40, -0.02);
      chgGrp.add(specPlate);

      // 3b. Optional top white control/fan box + conveyor-frame black power strip (ACR chargers, Photo 6)
      if (cp.has_top_box) {
        const topCtrl = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.095, 0.22), chgWhiteMat);
        topCtrl.position.set(-0.02, 0.538, 0.0);
        chgGrp.add(topCtrl);
        const topFan = new THREE.Mesh(new THREE.BoxGeometry(0.072, 0.018, 0.072), chgDarkMat);
        topFan.position.set(-0.02, 0.592, 0.01);
        chgGrp.add(topFan);
        const topSw = new THREE.Mesh(new THREE.BoxGeometry(0.024, 0.014, 0.018), chgLedRedMat);
        topSw.position.set(-0.02, 0.590, -0.06);
        chgGrp.add(topSw);
      }
      if (cp.conveyor_power) {
        // Aluminum lower mounting rail bolted to West conveyor frame + black power strip & plug (Photo 6)
        const mountRail = new THREE.Mesh(new THREE.BoxGeometry(0.038, 0.045, 0.80), chgAluMat);
        mountRail.position.set(-0.43, 0.34, 0.0);
        chgGrp.add(mountRail);
        for (const mz of [-0.36, 0.36]) {
          const mLeg = new THREE.Mesh(new THREE.BoxGeometry(0.036, 0.70, 0.036), chgAluMat);
          mLeg.position.set(-0.43, 0.35, mz);
          chgGrp.add(mLeg);
        }
        const pwrStrip = new THREE.Mesh(new THREE.BoxGeometry(0.048, 0.056, 0.32), chgDarkMat);
        pwrStrip.position.set(-0.39, 0.34, 0.0);
        chgGrp.add(pwrStrip);
        const plugWhite = new THREE.Mesh(new THREE.BoxGeometry(0.036, 0.038, 0.044), chgWhiteMat);
        plugWhite.position.set(-0.355, 0.34, 0.06);
        chgGrp.add(plugWhite);
        const acLead = new THREE.Mesh(new THREE.CylinderGeometry(0.009, 0.009, 0.19, 6), chgCableMat);
        acLead.rotation.z = Math.PI * 0.5;
        acLead.position.set(-0.265, 0.35, 0.06);
        chgGrp.add(acLead);
      }

      // 4. Vertical side-mounted D-Broad inductive transmitter pad (+X local, at vehicle bumper height y = 0.10..0.30 m)
      for (const by of [0.14, 0.24]) {
        for (const bz of [-0.09, 0.09]) {
          const arm = new THREE.Mesh(bracketArmGeo, chgAluMat);
          arm.position.set(0.25, by, bz);
          chgGrp.add(arm);
        }
      }
      const padLeg = new THREE.Mesh(new THREE.CylinderGeometry(0.013, 0.013, 0.14, 8), chgAluMat);
      padLeg.position.set(0.27, 0.07, 0.0);
      chgGrp.add(padLeg);
      const padBody = new THREE.Mesh(new THREE.BoxGeometry(0.056, 0.21, 0.30), [
        dbPadFaceMat, chgAluMat, chgAluMat, chgAluMat, chgAluMat, chgAluMat,
      ]);
      padBody.position.set(0.34, 0.195, 0.0);
      chgGrp.add(padBody);
      for (const gy of [0.15, 0.23]) {
        const gland = new THREE.Mesh(new THREE.CylinderGeometry(0.014, 0.014, 0.032, 8), chgDarkMat);
        gland.rotation.x = Math.PI * 0.5;
        gland.position.set(0.335, gy, 0.16);
        chgGrp.add(gland);
      }
      // Thick gray curved cables from inverter to D-Broad pad
      chgGrp.add(new THREE.Mesh(cableGeo1, chgCableMat));
      chgGrp.add(new THREE.Mesh(cableGeo2, chgCableMat));

      chgGrp.position.set(unitX, 0.0, unitZ);
      chgGrp.rotation.y = rotY;
      scene.add(chgGrp);
      chargerGroups3d.push(chgGrp);

      const fg = cp.fleet === 'AGV' ? '#0f172a' : '#ffffff';
      addProjectedLabel(
        new THREE.Vector3(unitX, isAcrChg ? 1.18 : 1.30, unitZ + (cp.fleet === 'AMM' ? 0.55 : 0)),
        () => (currentLang === 'ja' ? cp.label_ja : cp.label_vi),
        'is-chg',
        { background: cp.color, color: fg }
      );
    }
  }
}

function _build3DAmsRacksAndPillars(wh) {
  // 1. Exact 1:1 Vertical North-South AMS Block 3 & Block 2 Continuous Double-Sided 5-Tier Racks (InstancedMesh)
  //    8 continuous columns per block (4 + 4 around center column aisle), flush-tiled with zero fake gaps,
  //    plus Block 2 concrete pillar cutouts on Rack 4 & Rack 8 at Z = +10.30 m matching Total layout.2!
  const amsRacks = wh.ams_racks || [];
  const instAmsRack = createInstancedAsset(templates3d['ams_rack_5tier.glb'], 480, false);
  const RACK_SEG_LEN = 1.98;
  for (const rk of amsRacks) {
    const nSeg = Math.max(1, Math.round(rk.d / RACK_SEG_LEN));
    const stepZ = rk.d / nSeg;
    const sxLocal = stepZ / RACK_SEG_LEN;
    const zStart = rk.z - rk.d * 0.5 + stepZ * 0.5;
    for (let si = 0; si < nSeg; si++) {
      const cz = zStart + si * stepZ;
      // Double-sided back-to-back 5-tier rack strips (West face + East face)
      instAmsRack.push(rk.x - 0.34, 0, cz, Math.PI * 0.5, sxLocal, 1, 1);
      instAmsRack.push(rk.x + 0.34, 0, cz, -Math.PI * 0.5, sxLocal, 1, 1);
    }
  }
  instAmsRack.commit();

  // Structural concrete pillars (Block 2 Rack 4 & Rack 8 cutouts + East conveyor column at Z = +10.30 m)
  const pillarMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.78 });
  const pillarWarnMat = new THREE.MeshStandardMaterial({ color: 0xfacc15, roughness: 0.55 });
  const pillarBandMat = new THREE.MeshStandardMaterial({ color: 0xdc2626, roughness: 0.50 });
  for (const pl of (wh.ams_pillars || [])) {
    const pw = pl.w || 0.95, pd = pl.d || 0.95;
    const colMesh = new THREE.Mesh(new THREE.BoxGeometry(pw, 4.2, pd), pillarMat);
    colMesh.position.set(pl.x, 2.1, pl.z);
    scene.add(colMesh);
    const baseWarn = new THREE.Mesh(new THREE.BoxGeometry(pw + 0.04, 0.85, pd + 0.04), pillarWarnMat);
    baseWarn.position.set(pl.x, 0.43, pl.z);
    scene.add(baseWarn);
    const redBand = new THREE.Mesh(new THREE.BoxGeometry(pw + 0.05, 0.14, pd + 0.05), pillarBandMat);
    redBand.position.set(pl.x, 0.92, pl.z);
    scene.add(redBand);
  }
}

function _build3DAmsConveyorLoop(wh) {
  // 2. Two parallel vertical main AMS roller conveyors + North/South loop connectors + exact blueprint West/East spurs + OriconGate1
  //    Enhanced from real KDTVN AMS warehouse photos (cream belt rails, brushed rollers, clear acrylic side guards, side control box + yellow floor arc)
  const convFrameMat = new THREE.MeshStandardMaterial({ color: 0x64748b, metalness: 0.48, roughness: 0.45 });
  const convCreamMat = new THREE.MeshStandardMaterial({ color: 0xe7e5e4, metalness: 0.08, roughness: 0.48 });
  const convTopMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.72, roughness: 0.30 });
  const enterTopMat = new THREE.MeshStandardMaterial({ color: 0x86efac, metalness: 0.35, roughness: 0.45 });
  const convGuardMat = new THREE.MeshStandardMaterial({ color: 0xe0f2fe, roughness: 0.20, metalness: 0.05, transparent: true, opacity: 0.22, depthWrite: false });
  const convAluMat = new THREE.MeshStandardMaterial({ color: 0xdbe2ea, metalness: 0.65, roughness: 0.34 });
  const convWarnYelMat = new THREE.MeshStandardMaterial({ color: 0xfacc15, roughness: 0.50 });
  for (const mc of (wh.main_conveyors || [])) {
    const isLongNS = mc.d > mc.w * 2.5;
    if (isLongNS) {
      // Open-leg aluminum frame + cream side rails + silver roller bed (matching real KDTVN AMS Photos 1, 2, 4)
      const deck = new THREE.Mesh(new THREE.BoxGeometry(mc.w * 0.94, 0.14, mc.d), convFrameMat);
      deck.position.set(mc.x, 0.72, mc.z);
      scene.add(deck);
      const top = new THREE.Mesh(new THREE.BoxGeometry(mc.w * 0.78, 0.06, mc.d * 0.99), convTopMat);
      top.position.set(mc.x, 0.82, mc.z);
      scene.add(top);
      for (const sx of [-1, 1]) {
        // Stop longitudinal cream rails cleanly before the North (-20.40) & South (+20.40) pop-up transfer bays (zero rail cutting across transfers!)
        const rZ0 = -20.40;
        const rZ1 = (mc.x > -63.0 && sx === 1) ? (mc.z + mc.d * 0.5) : 20.40;
        const rail = new THREE.Mesh(new THREE.BoxGeometry(0.065, 0.10, rZ1 - rZ0), convCreamMat);
        rail.position.set(mc.x + sx * (mc.w * 0.46), 0.81, (rZ0 + rZ1) * 0.5);
        scene.add(rail);
        // Separate short West rail on East belt's protruding South bay (z = 21.30..zMaxEast) beside Matecon table
        if (mc.x > -63.0 && sx === -1 && (mc.z + mc.d * 0.5) > 21.5) {
          const sLen = (mc.z + mc.d * 0.5) - 21.30;
          const sRail = new THREE.Mesh(new THREE.BoxGeometry(0.065, 0.10, sLen), convCreamMat);
          sRail.position.set(mc.x - mc.w * 0.46, 0.81, 21.30 + sLen * 0.5);
          scene.add(sRail);
        }
      }
      // Aluminum support legs + clear acrylic side guard posts along belt length (every ~4.2 m)
      const z0 = mc.z - mc.d * 0.5 + 0.6, z1 = mc.z + mc.d * 0.5 - 0.6;
      const nLegs = Math.max(3, Math.round((z1 - z0) / 4.2));
      const legStep = (z1 - z0) / nLegs;
      for (let li = 0; li <= nLegs; li++) {
        const lz = z0 + li * legStep;
        for (const sx of [-1, 1]) {
          const leg = new THREE.Mesh(new THREE.BoxGeometry(0.045, 0.70, 0.045), convAluMat);
          leg.position.set(mc.x + sx * (mc.w * 0.44), 0.35, lz);
          scene.add(leg);
        }
        // Outer acrylic guard upright on East side of East belt (skipping NG / OriconGate1 / Pt1 / CELL-入庫 / HAN_C棚 spur openings)
        if (mc.x > -63.0 && Math.abs(lz - (-15.2)) > 1.3 && Math.abs(lz - (-5.5)) > 1.3 && Math.abs(lz - 4.0) > 1.3 && Math.abs(lz - 14.0) > 2.2 && Math.abs(lz - 17.6) > 0.9) {
          const gPost = new THREE.Mesh(new THREE.BoxGeometry(0.036, 0.58, 0.036), convAluMat);
          gPost.position.set(mc.x + mc.w * 0.48, 1.11, lz);
          scene.add(gPost);
        }
      }
      // Translucent acrylic guard panels along clear straight spans of East belt (including South bay beside Matecon!)
      if (mc.x > -63.0) {
        const zMaxEast = mc.z + mc.d * 0.5;
        for (const [za, zb] of [[-19.8, -16.4], [-13.8, -6.7], [-4.3, 2.7], [5.3, 11.4], [18.6, zMaxEast - 0.03]]) {
          if (zb <= za + 0.1) continue;
          const gp = new THREE.Mesh(new THREE.BoxGeometry(0.014, 0.50, zb - za), convGuardMat);
          gp.position.set(mc.x + mc.w * 0.48, 1.10, (za + zb) * 0.5);
          scene.add(gp);
        }
        // Protruding South-end open aluminum frame bay of East belt right alongside the East edge of Matecon table (Photos 1 & 2)
        if (zMaxEast > 21.5) {
          const zBayStart = 21.30;
          const zBayEnd = zMaxEast;
          const zBayMid = (zBayStart + zBayEnd) * 0.5;
          const bayLen = zBayEnd - zBayStart;
          const xL = mc.x - mc.w * 0.46;
          const xR = mc.x + mc.w * 0.46;
          for (const [px, pz] of [[xL, zBayEnd - 0.04], [xR, zBayEnd - 0.04], [xL, zBayStart + 0.02], [xR, zBayStart + 0.02]]) {
            const bLeg = new THREE.Mesh(new THREE.BoxGeometry(0.046, 0.74, 0.046), convAluMat);
            bLeg.position.set(px, 0.37, pz);
            scene.add(bLeg);
            // Tall double-extrusion acrylic guard corner posts framing South bay (matching Photo 2)
            const bPost = new THREE.Mesh(new THREE.BoxGeometry(0.044, 0.62, 0.044), convAluMat);
            bPost.position.set(px, 1.11, pz);
            scene.add(bPost);
          }
          // Lower horizontal frame tie-bars around open bay base
          for (const bx of [xL, xR]) {
            const bar = new THREE.Mesh(new THREE.BoxGeometry(0.040, 0.040, bayLen), convAluMat);
            bar.position.set(bx, 0.18, zBayMid);
            scene.add(bar);
          }
          const southTie = new THREE.Mesh(new THREE.BoxGeometry(mc.w * 0.94, 0.040, 0.040), convAluMat);
          southTie.position.set(mc.x, 0.18, zBayEnd - 0.04);
          scene.add(southTie);
          // Individual silver steel rollers inside the protruding South-end bay
          const bayRollerGeo = new THREE.CylinderGeometry(0.028, 0.028, mc.w * 0.78, 8);
          bayRollerGeo.rotateZ(Math.PI * 0.5);
          for (let rz = zBayStart + 0.08; rz < zBayEnd - 0.06; rz += 0.11) {
            const rMesh = new THREE.Mesh(bayRollerGeo, convTopMat);
            rMesh.position.set(mc.x, 0.84, rz);
            scene.add(rMesh);
          }
          // Clear acrylic South panel + top rail closing the protruding East bay right beside Matecon
          const sPanel = new THREE.Mesh(new THREE.BoxGeometry(mc.w * 0.92, 0.56, 0.014), convGuardMat);
          sPanel.position.set(mc.x, 1.10, zBayEnd - 0.04);
          scene.add(sPanel);
          const sTopRail = new THREE.Mesh(new THREE.BoxGeometry(mc.w * 0.96, 0.038, 0.038), convAluMat);
          sTopRail.position.set(mc.x, 1.40, zBayEnd - 0.04);
          scene.add(sTopRail);
          const eTopRail = new THREE.Mesh(new THREE.BoxGeometry(0.038, 0.038, bayLen), convAluMat);
          eTopRail.position.set(xR, 1.40, zBayMid);
          scene.add(eTopRail);
          const wTopRail = new THREE.Mesh(new THREE.BoxGeometry(0.038, 0.038, bayLen), convAluMat);
          wTopRail.position.set(xL, 1.40, zBayMid);
          scene.add(wTopRail);
          const wPanel = new THREE.Mesh(new THREE.BoxGeometry(0.014, 0.56, bayLen), convGuardMat);
          wPanel.position.set(xL, 1.10, zBayMid);
          scene.add(wPanel);
        }
        // Cream side electrical junction box + yellow door-swing floor semi-circle arc (real Photo 4)
        const sideBox = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.44, 0.68), convCreamMat);
        sideBox.position.set(mc.x + mc.w * 0.56, 0.50, -9.2);
        scene.add(sideBox);
        const arcGeo = new THREE.RingGeometry(0.52, 0.58, 16, 1, -Math.PI * 0.5, Math.PI);
        arcGeo.rotateX(-Math.PI * 0.5);
        const arcMesh = new THREE.Mesh(arcGeo, convWarnYelMat);
        arcMesh.position.set(mc.x + mc.w * 0.52, 0.035, -9.2);
        scene.add(arcMesh);
      }
    } else {
      // Open extruded aluminum frame U-turn / 3-lane pop-up right-angle transfer (matching real Photos 1 & 2)
      const uDeck = new THREE.Mesh(new THREE.BoxGeometry(mc.w, 0.14, mc.d), convFrameMat);
      uDeck.position.set(mc.x, 0.72, mc.z);
      scene.add(uDeck);
      const uTop = new THREE.Mesh(new THREE.BoxGeometry(mc.w * 0.94, 0.05, mc.d * 0.86), convTopMat);
      uTop.position.set(mc.x, 0.81, mc.z);
      scene.add(uTop);
      // Open aluminum legs & lower tie-bars across U-turn width
      const x0 = mc.x - mc.w * 0.5 + 0.06, x1 = mc.x + mc.w * 0.5 - 0.06;
      const nCols = Math.max(3, Math.round(mc.w / 0.92) + 1);
      for (let ci = 0; ci < nCols; ci++) {
        const lx = x0 + (x1 - x0) * (ci / (nCols - 1));
        for (const sz of [-1, 1]) {
          const uLeg = new THREE.Mesh(new THREE.BoxGeometry(0.044, 0.70, 0.044), convAluMat);
          uLeg.position.set(lx, 0.35, mc.z + sz * (mc.d * 0.44));
          scene.add(uLeg);
        }
        const crossLow = new THREE.Mesh(new THREE.BoxGeometry(0.036, 0.036, mc.d * 0.88), convAluMat);
        crossLow.position.set(lx, 0.18, mc.z);
        scene.add(crossLow);
      }
      for (const sz of [-1, 1]) {
        const longLow = new THREE.Mesh(new THREE.BoxGeometry(mc.w * 0.96, 0.036, 0.036), convAluMat);
        longLow.position.set(mc.x, 0.18, mc.z + sz * (mc.d * 0.44));
        scene.add(longLow);
      }
      // Outer UHMW white guide rail ONLY on the outer closed side (never blocking belt entry/exit!)
      if (mc.z > 0) {
        const sRailW = (-62.85) - (mc.x - mc.w * 0.5);
        const sRailCx = (mc.x - mc.w * 0.5) + sRailW * 0.5;
        const uRail = new THREE.Mesh(new THREE.BoxGeometry(sRailW, 0.075, 0.055), convCreamMat);
        uRail.position.set(sRailCx, 0.84, mc.z + mc.d * 0.46);
        scene.add(uRail);
      } else {
        const uRail = new THREE.Mesh(new THREE.BoxGeometry(mc.w, 0.075, 0.055), convCreamMat);
        uRail.position.set(mc.x, 0.84, mc.z - mc.d * 0.46);
        scene.add(uRail);
      }
      // South end near Matecon ACR/CTU: 3 inline pop-up right-angle roller transfers (rollers along Z rolling boxes East->West, matching Photo 1 & 2!)
      if (mc.z > 0) {
        const popRollGeo = new THREE.CylinderGeometry(0.025, 0.025, 0.62, 8);
        popRollGeo.rotateX(Math.PI * 0.5);
        const popSubMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.50, metalness: 0.35 });
        for (const tx of [-64.88, -64.00, -62.40]) {
          const popSub = new THREE.Mesh(new THREE.BoxGeometry(0.58, 0.046, 0.66), popSubMat);
          popSub.position.set(tx, 0.825, mc.z);
          scene.add(popSub);
          for (let ri = -2; ri <= 2; ri++) {
            const pr = new THREE.Mesh(popRollGeo, convTopMat);
            pr.position.set(tx + ri * 0.105, 0.855, mc.z);
            scene.add(pr);
          }
        }
        // Bridging rollers between the 3 pop-up transfer bays (axis along Z rolling smoothly East->West)
        for (const gx of [-64.44, -63.50, -63.28, -63.06, -62.84]) {
          const gr = new THREE.Mesh(popRollGeo, convTopMat);
          gr.position.set(gx, 0.848, mc.z);
          scene.add(gr);
        }
        // Gray steel vertical end-stop plate on far-West edge (x = -65.31, foreground of Photo 1)
        const stopPlate = new THREE.Mesh(new THREE.BoxGeometry(0.024, 0.16, 0.44), convFrameMat);
        stopPlate.position.set(mc.x - mc.w * 0.5 + 0.015, 0.89, mc.z);
        scene.add(stopPlate);
        // Continuous clear acrylic safety wall in silver aluminum framing behind Matecon chair & desk (z = 21.32, x = -65.34..-62.85)
        const wallZ = mc.z + mc.d * 0.5 + 0.02;
        const wallX0 = -65.34, wallX1 = -62.86;
        const wallMid = (wallX0 + wallX1) * 0.5, wallW = wallX1 - wallX0;
        const wallGlass = new THREE.Mesh(new THREE.BoxGeometry(wallW, 0.62, 0.014), convGuardMat);
        wallGlass.position.set(wallMid, 1.08, wallZ);
        scene.add(wallGlass);
        const wallTop = new THREE.Mesh(new THREE.BoxGeometry(wallW + 0.04, 0.038, 0.038), convAluMat);
        wallTop.position.set(wallMid, 1.40, wallZ);
        scene.add(wallTop);
        const wallBot = new THREE.Mesh(new THREE.BoxGeometry(wallW + 0.04, 0.038, 0.038), convAluMat);
        wallBot.position.set(wallMid, 0.76, wallZ);
        scene.add(wallBot);
        for (const px of [wallX0, -64.48, -63.66, wallX1]) {
          const wPost = new THREE.Mesh(new THREE.BoxGeometry(0.040, 1.38, 0.040), convAluMat);
          wPost.position.set(px, 0.70, wallZ);
          scene.add(wPost);
        }
      }
    }
  }
  for (const fc of (wh.feeder_conveyors || [])) {
    if (fc.kind === 'enter_b3' || fc.kind === 'enter_b2') {
      // Open aluminum-framed parallel North-South accumulating Enter roller buffer flush West of West Conveyor (matching Photo 1 & 2)
      const eDeck = new THREE.Mesh(new THREE.BoxGeometry(fc.w * 0.94, 0.14, fc.d), convFrameMat);
      eDeck.position.set(fc.x, 0.72, fc.z);
      scene.add(eDeck);
      const eTop = new THREE.Mesh(new THREE.BoxGeometry(fc.w * 0.78, 0.055, fc.d * 0.99), convTopMat);
      eTop.position.set(fc.x, 0.82, fc.z);
      scene.add(eTop);
      // Subtle green side rail strips stopping cleanly before South transfer zone (z <= 20.40) so zero rail slices across pop-up transfer
      const erZ0 = fc.z - fc.d * 0.5;
      const erZ1 = fc.kind === 'enter_b2' ? Math.min(20.40, fc.z + fc.d * 0.5) : (fc.z + fc.d * 0.5);
      for (const sx of [-1, 1]) {
        const eRail = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.09, erZ1 - erZ0), enterTopMat);
        eRail.position.set(fc.x + sx * (fc.w * 0.45), 0.81, (erZ0 + erZ1) * 0.5);
        scene.add(eRail);
      }
      const ez0 = fc.z - fc.d * 0.5 + 0.35, ez1 = fc.z + fc.d * 0.5 - 0.35;
      const nELegs = Math.max(3, Math.round((ez1 - ez0) / 2.6));
      for (let li = 0; li <= nELegs; li++) {
        const lz = ez0 + (ez1 - ez0) * (li / nELegs);
        for (const sx of [-1, 1]) {
          const eLeg = new THREE.Mesh(new THREE.BoxGeometry(0.042, 0.70, 0.042), convAluMat);
          eLeg.position.set(fc.x + sx * (fc.w * 0.43), 0.35, lz);
          scene.add(eLeg);
        }
      }
    } else if (fc.kind === 'exit_b3' || fc.kind === 'exit_b2') {
      // Exact blueprint short horizontal East-West Exit handover spur
      const seg = _cloneEmptyConveyorSeg3D();
      seg.position.set(fc.x, 0, fc.z);
      seg.scale.set(Math.max(0.65, (fc.w || 1.4) / 2.0), 1, 0.85);
      scene.add(seg);
    } else if (fc.kind === 'ng_exit') {
      // Cổng xuất NG (băng tải nhánh Đông sức chứa 2 thùng Oricon NG + thanh chặn cuối + thùng NG mẫu)
      const sx = Math.max(0.75, (fc.w || 1.70) / 2.0);
      const seg = _cloneEmptyConveyorSeg3D();
      seg.position.set(fc.x, 0, fc.z);
      seg.scale.set(sx, 1, 0.92);
      scene.add(seg);
      const ngRedMat = new THREE.MeshStandardMaterial({ color: 0xdc2626, roughness: 0.42 });
      const ngYellowMat = new THREE.MeshStandardMaterial({ color: 0xfacc15, roughness: 0.45 });
      const ngStop = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.24, 0.86), ngRedMat);
      ngStop.position.set(fc.x + (fc.w || 1.70) * 0.5 - 0.04, 0.88, fc.z);
      scene.add(ngStop);
      const ngStripe = new THREE.Mesh(new THREE.BoxGeometry(0.10, 0.06, 0.88), ngYellowMat);
      ngStripe.position.set(fc.x + (fc.w || 1.70) * 0.5 - 0.04, 0.99, fc.z);
      scene.add(ngStripe);
      // Sample NG Oricon waiting on NG spur (long 530 mm side along East-West spur, matching real Photo 1)
      if (templates3d['oricon_box.glb']) {
        const ngBox = templates3d['oricon_box.glb'].clone();
        ngBox.position.set(fc.x + 0.22, 0.82, fc.z);
        ngBox.rotation.y = 0;
        scene.add(ngBox);
        const ngTag = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.025, 0.16), ngRedMat);
        ngTag.position.set(fc.x + 0.22, 1.16, fc.z);
        scene.add(ngTag);
      }
      addProjectedLabel(
        new THREE.Vector3(fc.x + 0.45, 2.05, fc.z + 0.35),
        () => (currentLang === 'ja' ? 'NG排出口 (2箱) & NGパレット' : 'Cổng xuất NG (2 thùng) & Pallet NG'),
        'is-zone'
      );
    } else {
      const sx = Math.max(0.7, (fc.w || 2.0) / 2.0);
      const seg = _cloneEmptyConveyorSeg3D();
      seg.position.set(fc.x, 0, fc.z);
      seg.scale.set(sx, 1, 1);
      scene.add(seg);
    }
  }
}

function _build3DAmsPlcQrAndNgPallets(wh) {
  // 1. Tủ điều khiển PLC băng tải (Automat, nút bật/tắt conveying, cổng mạng LAN PLC) ngay phía Bắc cua Bắc
  if (wh.plc_cabinet) {
    const pc = wh.plc_cabinet;
    const plcGrp = new THREE.Group();
    const cabBodyMat = new THREE.MeshStandardMaterial({ color: 0xdbe2ea, roughness: 0.46, metalness: 0.22 });
    const cabBaseMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.60, metalness: 0.25 });
    const hmiMat = new THREE.MeshStandardMaterial({ color: 0x0284c7, emissive: 0x0369a1, emissiveIntensity: 0.45, roughness: 0.25 });
    const btnGreenMat = new THREE.MeshStandardMaterial({ color: 0x16a34a, emissive: 0x15803d, emissiveIntensity: 0.5 });
    const btnRedMat = new THREE.MeshStandardMaterial({ color: 0xdc2626, emissive: 0xb91c1c, emissiveIntensity: 0.5 });
    const btnAmberMat = new THREE.MeshStandardMaterial({ color: 0xf59e0b, emissive: 0xd97706, emissiveIntensity: 0.45 });
    const netBlueMat = new THREE.MeshStandardMaterial({ color: 0x2563eb, roughness: 0.45 });
    const base = new THREE.Mesh(new THREE.BoxGeometry(pc.w, 0.14, pc.d), cabBaseMat);
    base.position.set(0, 0.07, 0);
    plcGrp.add(base);
    const body = new THREE.Mesh(new THREE.BoxGeometry(pc.w, pc.h - 0.14, pc.d), cabBodyMat);
    body.position.set(0, 0.14 + (pc.h - 0.14) * 0.5, 0);
    plcGrp.add(body);
    // Front face (+Z facing conveyor / operator): HMI screen, Automat rotary breaker, Start/Stop buttons, LAN switch port
    const fz = pc.d * 0.5 + 0.015;
    const hmiBezel = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.30, 0.03), cabBaseMat);
    hmiBezel.position.set(-0.16, 1.32, fz);
    plcGrp.add(hmiBezel);
    const hmiScr = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.24, 0.034), hmiMat);
    hmiScr.position.set(-0.16, 1.32, fz + 0.004);
    plcGrp.add(hmiScr);
    // Main Automat breaker block + yellow/red rotary handle
    const brkBox = new THREE.Mesh(new THREE.BoxGeometry(0.20, 0.24, 0.04), cabBaseMat);
    brkBox.position.set(0.26, 1.34, fz);
    plcGrp.add(brkBox);
    const brkPlate = new THREE.Mesh(new THREE.BoxGeometry(0.12, 0.12, 0.045), btnAmberMat);
    brkPlate.position.set(0.26, 1.34, fz + 0.005);
    plcGrp.add(brkPlate);
    const brkKnob = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.03, 0.06), btnRedMat);
    brkKnob.position.set(0.26, 1.34, fz + 0.015);
    plcGrp.add(brkKnob);
    // Conveyor Start / Stop / E-Stop pushbuttons
    const btnStart = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.03, 12), btnGreenMat);
    btnStart.rotation.x = Math.PI * 0.5; btnStart.position.set(-0.26, 1.04, fz + 0.01);
    plcGrp.add(btnStart);
    const btnStop = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.03, 12), btnRedMat);
    btnStop.rotation.x = Math.PI * 0.5; btnStop.position.set(-0.14, 1.04, fz + 0.01);
    plcGrp.add(btnStop);
    const eStop = new THREE.Mesh(new THREE.CylinderGeometry(0.042, 0.032, 0.045, 12), btnRedMat);
    eStop.rotation.x = Math.PI * 0.5; eStop.position.set(0.02, 1.04, fz + 0.018);
    plcGrp.add(eStop);
    // Ethernet / PLC Network switch port + blue LAN conduit dropping toward conveyor
    const lanPort = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.10, 0.03), cabBaseMat);
    lanPort.position.set(0.26, 1.04, fz);
    plcGrp.add(lanPort);
    const lanCable = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.018, 0.92, 8), netBlueMat);
    lanCable.rotation.x = Math.PI * 0.5;
    lanCable.position.set(0.26, 0.55, pc.d * 0.5 + 0.44);
    plcGrp.add(lanCable);
    // Signal tower light on roof
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.022, 0.022, 0.24, 10), cabBaseMat);
    pole.position.set(-0.34, pc.h + 0.12, 0);
    plcGrp.add(pole);
    const tGreen = new THREE.Mesh(new THREE.CylinderGeometry(0.048, 0.048, 0.09, 12), btnGreenMat);
    tGreen.position.set(-0.34, pc.h + 0.28, 0);
    plcGrp.add(tGreen);
    const tAmber = new THREE.Mesh(new THREE.CylinderGeometry(0.048, 0.048, 0.09, 12), btnAmberMat);
    tAmber.position.set(-0.34, pc.h + 0.37, 0);
    plcGrp.add(tAmber);
    const tRed = new THREE.Mesh(new THREE.CylinderGeometry(0.048, 0.048, 0.09, 12), btnRedMat);
    tRed.position.set(-0.34, pc.h + 0.46, 0);
    plcGrp.add(tRed);
    plcGrp.position.set(pc.x, 0.02, pc.z);
    scene.add(plcGrp);
    addProjectedLabel(
      new THREE.Vector3(pc.x, pc.h + 0.85, pc.z - 0.35),
      () => (currentLang === 'ja' ? 'コンベアPLC制御盤' : 'Tủ PLC băng tải'),
      'is-zone'
    );
  }

  // 2. Đầu đọc QR code Oricon đẩy dữ liệu Container lên Opcenter (góc Đông Bắc băng tải Đông)
  if (wh.qr_opcenter_gate) {
    const qr = wh.qr_opcenter_gate;
    const qrGrp = new THREE.Group();
    const postMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.42, metalness: 0.35 });
    const headMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.32, metalness: 0.45 });
    const laserMat = new THREE.MeshBasicMaterial({ color: 0x06b6d4, transparent: true, opacity: 0.32, side: THREE.DoubleSide });
    const ledCyanMat = new THREE.MeshStandardMaterial({ color: 0x22d3ee, emissive: 0x06b6d4, emissiveIntensity: 0.85 });
    for (const sx of [-qr.w * 0.5, qr.w * 0.5]) {
      const post = new THREE.Mesh(new THREE.BoxGeometry(0.075, qr.h, 0.075), postMat);
      post.position.set(sx, qr.h * 0.5, 0);
      qrGrp.add(post);
    }
    const cross = new THREE.Mesh(new THREE.BoxGeometry(qr.w + 0.12, 0.09, 0.12), postMat);
    cross.position.set(0, qr.h, 0);
    qrGrp.add(cross);
    // Fixed industrial overhead QR scanner head looking down onto Oricon lid
    const scanner = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.16, 0.18), headMat);
    scanner.position.set(0, qr.h - 0.10, 0);
    qrGrp.add(scanner);
    const lens = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.03, 0.10), ledCyanMat);
    lens.position.set(0, qr.h - 0.19, 0);
    qrGrp.add(lens);
    // Translucent cyan scan curtain sweeping down onto belt height (clear above boxes!)
    const beam = new THREE.Mesh(new THREE.PlaneGeometry(0.62, 0.52), laserMat);
    beam.position.set(0, qr.h - 0.46, 0);
    qrGrp.add(beam);
    // Side Opcenter I/F box on East post
    const ifBox = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.26, 0.16), postMat);
    ifBox.position.set(qr.w * 0.5 + 0.12, 1.15, 0);
    qrGrp.add(ifBox);
    const ifLed = new THREE.Mesh(new THREE.SphereGeometry(0.036, 10, 8), ledCyanMat);
    ifLed.position.set(qr.w * 0.5 + 0.12, 1.32, 0);
    qrGrp.add(ifLed);
    qrGrp.position.set(qr.x, 0.02, qr.z);
    scene.add(qrGrp);
    addProjectedLabel(
      new THREE.Vector3(qr.x + 0.95, qr.h + 0.65, qr.z + 0.15),
      () => (currentLang === 'ja' ? 'QR読取 (Opcenter)' : 'Đầu đọc QR (Opcenter)'),
      'is-zone'
    );
  }

  // 3. 1-2 Pallet đặt thùng Oricon NG bên trái băng tải đi (Đông băng tải chính & Bắc nhánh xuất NG)
  if (Array.isArray(wh.ng_pallets) && wh.ng_pallets.length) {
    const ngZoneMat = new THREE.MeshStandardMaterial({ color: 0xfef3c7, roughness: 0.90 });
    const ngBorderMat = new THREE.MeshStandardMaterial({ color: 0xdc2626, roughness: 0.55 });
    const palBlueMat = new THREE.MeshStandardMaterial({ color: 0x1d4ed8, roughness: 0.52 });
    const palDarkMat = new THREE.MeshStandardMaterial({ color: 0x1e3a8a, roughness: 0.58 });
    const ngRedTagMat = new THREE.MeshStandardMaterial({ color: 0xdc2626, roughness: 0.42 });
    const minPx = Math.min(...wh.ng_pallets.map(p => p.x - p.w * 0.5)) - 0.18;
    const maxPx = Math.max(...wh.ng_pallets.map(p => p.x + p.w * 0.5)) + 0.18;
    const minPz = Math.min(...wh.ng_pallets.map(p => p.z - p.d * 0.5)) - 0.18;
    const maxPz = Math.max(...wh.ng_pallets.map(p => p.z + p.d * 0.5)) + 0.18;
    const zw = maxPx - minPx, zd = maxPz - minPz;
    const zcx = (minPx + maxPx) * 0.5, zcz = (minPz + maxPz) * 0.5;
    const ngPad = new THREE.Mesh(new THREE.PlaneGeometry(zw, zd), ngZoneMat);
    ngPad.rotation.x = -Math.PI * 0.5;
    ngPad.position.set(zcx, 0.032, zcz);
    scene.add(ngPad);
    for (const [bx, bz, bw, bd] of [
      [zcx, minPz, zw + 0.08, 0.06], [zcx, maxPz, zw + 0.08, 0.06],
      [minPx, zcz, 0.06, zd + 0.08], [maxPx, zcz, 0.06, zd + 0.08],
    ]) {
      const b = new THREE.Mesh(new THREE.BoxGeometry(bw, 0.025, bd), ngBorderMat);
      b.position.set(bx, 0.036, bz);
      scene.add(b);
    }
    for (const pal of wh.ng_pallets) {
      const pg = new THREE.Group();
      // Industrial plastic EUR pallet deck + 3 forklift runners
      const deck = new THREE.Mesh(new THREE.BoxGeometry(pal.w, 0.055, pal.d), palBlueMat);
      deck.position.set(0, 0.115, 0);
      pg.add(deck);
      for (const rz of [-pal.d * 0.38, 0, pal.d * 0.38]) {
        const runner = new THREE.Mesh(new THREE.BoxGeometry(pal.w, 0.088, 0.12), palDarkMat);
        runner.position.set(0, 0.044, rz);
        pg.add(runner);
      }
      // Sample NG Oricon boxes neatly stacked on Pallet 1
      if (pal.boxes && templates3d['oricon_box.glb']) {
        const offsets = [[-0.24, -0.22], [0.24, -0.22], [-0.24, 0.22], [0.24, 0.22]];
        for (let bi = 0; bi < Math.min(pal.boxes, offsets.length); bi++) {
          const [ox, oz] = offsets[bi];
          const b = templates3d['oricon_box.glb'].clone();
          b.position.set(ox, 0.145, oz);
          pg.add(b);
          const tag = new THREE.Mesh(new THREE.BoxGeometry(0.22, 0.024, 0.15), ngRedTagMat);
          tag.position.set(ox, 0.485, oz);
          pg.add(tag);
        }
      }
      pg.position.set(pal.x, 0.02, pal.z);
      scene.add(pg);
    }
  }
}

function _build3DMateconDualDesk(wh) {
  // 3b. Bàn máy tính đôi Matecon (ACR trái · CTU phải) áp sát góc L phía Tây-Nam băng tải kho AMS (khớp Ảnh 1 & 2 hiện trường):
  //     1 bàn khung kem mặt hồng đặt 2 màn hình sát nhau (ACR x=-63.98, CTU x=-63.36, z=21.70), 1 ghế chân trượt bên trái,
  //     áp sát vách mica trong suốt phía sau (z=21.32) và nhánh nhô đầu Nam băng tải Đông ngay bên phải bàn (x=-62.85..-61.95).
  mateconPickList3d.length = 0;
  const mateconList = (Array.isArray(wh.matecon_pcs) && wh.matecon_pcs.length)
    ? wh.matecon_pcs
    : [
        { id: 'matecon_acr', role: 'ACR', side: 'left', software: 'YY2_Z151.002.006', x: -63.98, z: 21.70, w: 0.56, d: 0.72, h: 1.48, facing: '+Z', label: 'Matecon ACR' },
        { id: 'matecon_ctu', role: 'CTU', side: 'right', software: 'YY2_Z152.002.007', x: -63.36, z: 21.70, w: 0.56, d: 0.72, h: 1.48, facing: '+Z', label: 'Matecon CTU' },
      ];
  if (mateconList.length) {
    const mcFrameMat = new THREE.MeshStandardMaterial({ color: 0xdeded2, roughness: 0.52, metalness: 0.18 });
    const mcPinkTopMat = new THREE.MeshStandardMaterial({ color: 0xdfa095, roughness: 0.56, metalness: 0.04 });
    const mcBlueTrayMat = new THREE.MeshStandardMaterial({ color: 0x2563eb, roughness: 0.45 });
    const mcCaseMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.38, metalness: 0.35 });
    const mcKeyMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.52 });
    const mcChairMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.65 });
    const mcChromeMat = new THREE.MeshStandardMaterial({ color: 0xd1d5db, roughness: 0.25, metalness: 0.78 });
    const mcLanMat = new THREE.MeshStandardMaterial({ color: 0x2563eb, roughness: 0.42 });
    const mcLedGreen = new THREE.MeshStandardMaterial({ color: 0x22c55e, emissive: 0x16a34a, emissiveIntensity: 0.90 });

    const minMx = Math.min(...mateconList.map(m => m.x - m.w * 0.5));
    const maxMx = Math.max(...mateconList.map(m => m.x + m.w * 0.5));
    const deskW = Math.max(1.16, (maxMx - minMx) + 0.04);
    const deskD = mateconList[0].d || 0.72;
    const deskCx = (minMx + maxMx) * 0.5;
    const deskCz = mateconList[0].z || 21.70;
    const deskY = 0.76;

    // Unified single Matecon desk (cream 4-legged frame + lower shelf + pink ESD mat top + blue parts bin + 2 PC towers + 1 left sled chair)
    const deskGrp = new THREE.Group();
    const legGeo = new THREE.BoxGeometry(0.044, deskY - 0.02, 0.044);
    for (const lx of [-deskW * 0.46, deskW * 0.46]) {
      for (const lz of [-deskD * 0.44, deskD * 0.44]) {
        const leg = new THREE.Mesh(legGeo, mcFrameMat);
        leg.position.set(lx, (deskY - 0.02) * 0.5, lz);
        deskGrp.add(leg);
      }
    }
    // Lower equipment shelf + side rails holding the 2 black industrial PCs & green-LED UPS units (Photo 2)
    const lowShelf = new THREE.Mesh(new THREE.BoxGeometry(deskW - 0.06, 0.026, deskD - 0.08), mcFrameMat);
    lowShelf.position.set(0, 0.16, 0);
    deskGrp.add(lowShelf);
    // Pink/salmon ESD tabletop (exact match to Photo 2)
    const topSlab = new THREE.Mesh(new THREE.BoxGeometry(deskW, 0.036, deskD), mcPinkTopMat);
    topSlab.position.set(0, deskY, 0);
    deskGrp.add(topSlab);
    // Blue under-desk hanging parts tray
    const blueTray = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.11, 0.34), mcBlueTrayMat);
    blueTray.position.set(0.02, deskY - 0.08, 0.04);
    deskGrp.add(blueTray);
    // 2 black PC towers + 2 UPS/mini units with glowing bright green LED bars on lower shelf
    for (const tx of [-0.14, 0.22]) {
      const tower = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.42, 0.40), mcCaseMat);
      tower.position.set(tx, 0.38, -0.04);
      deskGrp.add(tower);
      const ups = new THREE.Mesh(new THREE.BoxGeometry(0.09, 0.18, 0.26), mcCaseMat);
      ups.position.set(tx - 0.15, 0.26, 0.06);
      deskGrp.add(ups);
      const ledBar = new THREE.Mesh(new THREE.BoxGeometry(0.016, 0.085, 0.014), mcLedGreen);
      ledBar.position.set(tx - 0.15, 0.26, 0.195);
      deskGrp.add(ledBar);
    }
    // 1 compact gray/black office chair with chrome U-sled base on the LEFT (West) side of the desk (Photo 1 & 2)
    const chGrp = new THREE.Group();
    for (const cx of [-0.19, 0.19]) {
      const sledBot = new THREE.Mesh(new THREE.CylinderGeometry(0.011, 0.011, 0.44, 6), mcChromeMat);
      sledBot.rotation.x = Math.PI * 0.5;
      sledBot.position.set(cx, 0.02, 0);
      chGrp.add(sledBot);
      const sledFront = new THREE.Mesh(new THREE.CylinderGeometry(0.011, 0.011, 0.44, 6), mcChromeMat);
      sledFront.position.set(cx, 0.24, -0.20);
      chGrp.add(sledFront);
      const sledBack = new THREE.Mesh(new THREE.CylinderGeometry(0.011, 0.011, 0.72, 6), mcChromeMat);
      sledBack.position.set(cx, 0.38, 0.20);
      chGrp.add(sledBack);
    }
    const cSeat = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.05, 0.40), mcChairMat);
    cSeat.position.set(0, 0.46, 0);
    chGrp.add(cSeat);
    const cBack = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.28, 0.045), mcChairMat);
    cBack.position.set(0, 0.70, 0.19);
    chGrp.add(cBack);
    chGrp.position.set(-deskW * 0.5 - 0.30, 0, 0.06);
    chGrp.rotation.y = 0.32;
    deskGrp.add(chGrp);

    deskGrp.position.set(deskCx, 0.02, deskCz);
    scene.add(deskGrp);

    const buildMateconScreenTex = (mc) => {
      const c = document.createElement('canvas');
      c.width = 256;
      c.height = 160;
      const g = c.getContext('2d');
      const isAcr = mc.role === 'ACR';
      const acc = isAcr ? '#7c3aed' : '#0284c7';
      g.fillStyle = '#0f172a';
      g.fillRect(0, 0, 256, 160);
      // WinForms top header bar matching YY2-Z151 / YY2-Z152
      g.fillStyle = acc;
      g.fillRect(0, 0, 256, 26);
      g.fillStyle = '#ffffff';
      g.font = '800 13px "Segoe UI", Arial, sans-serif';
      g.fillText(isAcr ? 'MATECON ACR' : 'MATECON CTU', 8, 18);
      g.font = '700 10px ui-monospace, Consolas, monospace';
      g.fillText(isAcr ? 'YY2-Z151' : 'YY2-Z152', 132, 17);
      // AUTO status pill
      g.fillStyle = '#16a34a';
      g.fillRect(206, 5, 42, 16);
      g.fillStyle = '#ffffff';
      g.font = '800 10px "Segoe UI", Arial, sans-serif';
      g.fillText('AUTO', 213, 17);
      // 3 WinForms tabs: Status | ErrorInfo | Parts Rec/Out
      const tabs = isAcr ? ['Status', 'ErrorInfo', 'Parts Rec/Out'] : ['Status', 'ErrorInfo', 'Parts Out'];
      let tx = 8;
      for (let ti = 0; ti < tabs.length; ti++) {
        const tw = ti === 2 ? 84 : 56;
        g.fillStyle = ti === 0 ? '#1e293b' : '#334155';
        g.fillRect(tx, 32, tw, 16);
        if (ti === 0) {
          g.fillStyle = acc;
          g.fillRect(tx, 32, tw, 2);
        }
        g.fillStyle = ti === 0 ? '#f8fafc' : '#cbd5e1';
        g.font = '700 9.5px "Segoe UI", Arial, sans-serif';
        g.fillText(tabs[ti], tx + 5, 43);
        tx += tw + 4;
      }
      // DataGridView status rows
      g.fillStyle = '#1e293b';
      g.fillRect(8, 52, 240, 82);
      const rows = isAcr
        ? ['ACR-01  A02  RUN   MQTT:OK', 'ACR-02  A03  OUT   SLMP:OK', 'ACR-03  A02  REC   SQL:OK', 'INTERSECT: 0..4  MON:1000ms']
        : ['CTU-01  C01  OUT   MQTT:OK', 'CTU-02  C07  LINE  SLMP:OK', 'CTU-03  C11  PT32  SQL:OK', 'PAY_REQ/PER:OK  MON:1000ms'];
      for (let ri = 0; ri < rows.length; ri++) {
        g.fillStyle = ri % 2 === 0 ? '#0f172a' : '#172554';
        g.fillRect(12, 56 + ri * 18, 232, 15);
        g.fillStyle = ri === 3 ? '#38bdf8' : '#86efac';
        g.font = '700 10px ui-monospace, Consolas, monospace';
        g.fillText(rows[ri], 16, 67 + ri * 18);
      }
      // Bottom protocol bar
      g.fillStyle = '#020617';
      g.fillRect(0, 138, 256, 22);
      g.fillStyle = '#94a3b8';
      g.font = '700 9.5px ui-monospace, Consolas, monospace';
      g.fillText(isAcr ? 'WMS SQL · PLC SLMP · MQTT 8883' : 'PULL OUT · PLC SLMP · MQTT 8883', 8, 153);
      const tex = new THREE.CanvasTexture(c);
      tex.needsUpdate = true;
      return tex;
    };

    for (const mc of mateconList) {
      const grp = new THREE.Group();
      const isAcr = mc.role === 'ACR';
      const accColor = isAcr ? 0x7c3aed : 0x0284c7;
      const accMat = new THREE.MeshStandardMaterial({ color: accColor, emissive: accColor, emissiveIntensity: 0.28, roughness: 0.35 });
      // Blue SLMP/LAN conduit from rear (-Z) into the South side of the conveyor
      const lanCord = new THREE.Mesh(new THREE.CylinderGeometry(0.014, 0.014, 0.24, 8), mcLanMat);
      lanCord.rotation.x = Math.PI * 0.5;
      lanCord.position.set(0, 0.36, -deskD * 0.46 - 0.08);
      grp.add(lanCord);
      // Side-by-side 24" widescreen monitor near rear (-Z) facing South (+Z), back flush to acrylic wall
      const standBase = new THREE.Mesh(new THREE.BoxGeometry(0.20, 0.016, 0.14), mcCaseMat);
      standBase.position.set(0, deskY + 0.026, -0.18);
      grp.add(standBase);
      const standNeck = new THREE.Mesh(new THREE.BoxGeometry(0.048, 0.22, 0.032), mcCaseMat);
      standNeck.position.set(0, deskY + 0.14, -0.21);
      grp.add(standNeck);
      const bezel = new THREE.Mesh(new THREE.BoxGeometry(0.56, 0.35, 0.038), mcCaseMat);
      bezel.position.set(0, deskY + 0.35, -0.17);
      grp.add(bezel);
      const scrMat = new THREE.MeshBasicMaterial({ map: buildMateconScreenTex(mc) });
      const scr = new THREE.Mesh(new THREE.PlaneGeometry(0.52, 0.31), scrMat);
      scr.position.set(0, deskY + 0.35, -0.149);
      grp.add(scr);
      const topBar = new THREE.Mesh(new THREE.BoxGeometry(0.56, 0.024, 0.042), accMat);
      topBar.position.set(0, deskY + 0.54, -0.17);
      grp.add(topBar);
      // Compact keyboard & mouse in front (+Z) of each monitor
      const kb = new THREE.Mesh(new THREE.BoxGeometry(0.40, 0.020, 0.13), mcKeyMat);
      kb.position.set(-0.04, deskY + 0.028, 0.08);
      grp.add(kb);
      const mouse = new THREE.Mesh(new THREE.BoxGeometry(0.055, 0.022, 0.095), mcKeyMat);
      mouse.position.set(0.20, deskY + 0.030, 0.16);
      grp.add(mouse);
      // Invisible click target covering each monitor/half-desk for raycast inspection
      const hitBox = new THREE.Mesh(
        new THREE.BoxGeometry(mc.w + 0.04, mc.h + 0.06, deskD + 0.12),
        new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.0, depthWrite: false })
      );
      hitBox.position.set(0, mc.h * 0.5, 0);
      hitBox.userData = { mateconId: mc.id };
      grp.add(hitBox);
      mateconPickList3d.push(hitBox);

      grp.position.set(mc.x, 0.02, mc.z);
      scene.add(grp);
      addProjectedLabel(
        new THREE.Vector3(mc.x + (isAcr ? -0.18 : 0.18), mc.h + 0.30, mc.z - 0.10),
        () => (currentLang === 'ja'
          ? (isAcr ? 'マテコン ACR' : 'マテコン CTU')
          : (isAcr ? 'Matecon ACR' : 'Matecon CTU')),
        isAcr ? 'is-matecon is-mc-acr' : 'is-matecon is-mc-ctu',
        null,
        () => openMateconInspector(mc.id)
      );
    }
  }
}

function _build3DOriconGateAndFlowArrows(wh) {
  gateBeaconMats.length = 0;
  if (wh.oricon_gate && templates3d['oricon_gate.glb']) {
    const gate = templates3d['oricon_gate.glb'].clone();
    gate.position.set(wh.oricon_gate.x, 0, wh.oricon_gate.z);
    gate.traverse(obj => {
      if (obj.name === 'beacon_led') {
        obj.traverse(m => {
          if (m.isMesh && m.material && m.material.name === 'beacon_green') {
            m.material = m.material.clone();
            gateBeaconMats.push(m.material);
          }
        });
      }
    });
    scene.add(gate);
    // Yellow tubular safety fences flanking inbound pass-through roller conveyor East of OriconGate1 (real Photo 3)
    const fenceYelMat = new THREE.MeshStandardMaterial({ color: 0xfacc15, roughness: 0.42, metalness: 0.25 });
    for (const fz of [wh.oricon_gate.z - 0.62, wh.oricon_gate.z + 0.62]) {
      for (const fx of [wh.oricon_gate.x + 1.05, wh.oricon_gate.x + 1.65, wh.oricon_gate.x + 2.25]) {
        const fp = new THREE.Mesh(new THREE.BoxGeometry(0.042, 1.08, 0.042), fenceYelMat);
        fp.position.set(fx, 0.54, fz);
        scene.add(fp);
      }
      for (const fy of [0.56, 1.04]) {
        const fr = new THREE.Mesh(new THREE.BoxGeometry(1.26, 0.036, 0.036), fenceYelMat);
        fr.position.set(wh.oricon_gate.x + 1.65, fy, fz);
        scene.add(fr);
      }
    }
    addProjectedLabel(
      new THREE.Vector3(wh.oricon_gate.x, 2.75, wh.oricon_gate.z - 0.8),
      () => (currentLang === 'ja' ? '入庫口' : 'Cổng nhập kho'),
      'is-zone'
    );
  }
  addProjectedLabel(
    new THREE.Vector3(-61.15, 1.85, 4.0),
    () => (currentLang === 'ja' ? 'CTU出庫口' : 'Cửa xuất CTU'),
    'is-zone'
  );
  const arrowGeo = new THREE.ConeGeometry(0.21, 0.48, 3);
  arrowGeo.rotateX(Math.PI / 2);
  const arrowLoopMat = new THREE.MeshBasicMaterial({ color: 0x0284c7 });
  const arrowInMat = new THREE.MeshBasicMaterial({ color: 0x16a34a });
  const arrowEmpMat = new THREE.MeshBasicMaterial({ color: 0xd97706 });
  const arrowAcrMat = new THREE.MeshBasicMaterial({ color: 0x1e293b });
  // Strict 1-way CLOCKWISE loop arrows (100% matching on-line factory conveyor):
  //   West belt NORTH (PI), North U-turn EAST (+PI/2), East belt SOUTH (0), South U-turn WEST (-PI/2)
  //   -> Outbound (sky-blue lid) stops strictly at Cửa xuất CTU (Z=+4.0); South half of East belt & South U-turn are 100% green Inbound!
  const convArrows = [
    // West belt -> NORTH (Outbound from exits + Inbound up to green Enter buffers)
    [-64.0, -14.0, Math.PI, arrowLoopMat], [-64.0, -6.5, Math.PI, arrowLoopMat],
    [-64.0, 1.0, Math.PI, arrowLoopMat], [-64.0, 9.5, Math.PI, arrowInMat], [-64.0, 16.5, Math.PI, arrowInMat],
    // North U-turn -> EAST (Outbound)
    [-63.2, -20.85, Math.PI * 0.5, arrowLoopMat],
    // East belt North half -> SOUTH (Outbound -> Cửa xuất CTU Z=+4.0; Inbound merges at Z=-5.5)
    [-62.4, -15.5, 0, arrowLoopMat], [-62.4, -9.5, 0, arrowLoopMat], [-62.4, -1.0, 0, arrowLoopMat],
    // East belt South half -> SOUTH (100% Inbound heading to South U-turn -> green VirtualEnter buffers)
    [-62.4, 10.0, 0, arrowInMat], [-62.4, 16.5, 0, arrowInMat],
    // South U-turn -> WEST (100% Inbound)
    [-63.2, 20.85, -Math.PI * 0.5, arrowInMat],
    // Oricon Gate / PLC entry -> WEST; NG exit spur -> EAST; Pt1 CTU exit -> EAST
    [-58.0, -5.5, -Math.PI * 0.5, arrowInMat],
    [-61.35, -15.20, Math.PI * 0.5, arrowEmpMat],
    [-61.3, 4.0, Math.PI * 0.5, arrowLoopMat],
    // Exact blueprint West-side ACR ports: short Exit spurs -> EAST; long parallel Enter buffers -> NORTH
    [-65.00, -17.35, Math.PI * 0.5, arrowLoopMat],
    [-64.88, -5.0, Math.PI, arrowInMat], [-64.88, -9.2, Math.PI, arrowInMat],
    [-65.00, 3.0, Math.PI * 0.5, arrowLoopMat],
    [-64.88, 17.8, Math.PI, arrowInMat], [-64.88, 13.6, Math.PI, arrowInMat],
    // Point 32 empty return -> WEST
    [-14.8, 4.0, -Math.PI * 0.5, arrowEmpMat],
  ];
  for (const [ax, az, ayaw, amat] of convArrows) {
    const cm = new THREE.Mesh(arrowGeo, amat);
    cm.position.set(ax, 0.89, az);
    cm.rotation.y = ayaw;
    scene.add(cm);
  }
  // 3D floor directional chevrons on the exact 1:1 Total layout.2 11-line ACR Circular Flow (Block 3 & Block 2):
  //   Conveyor-side E (-65.80): SOUTH (0) | South Perim: WEST (-PI/2) | ALL 10 Rack Lanes L0..L9: NORTH (PI) | North Perim: EAST (+PI/2)
  const amsLaneXs3d = (wh.ams_lane_xs && wh.ams_lane_xs.length === 10)
    ? wh.ams_lane_xs
    : [-91.60, -88.93, -86.08, -83.23, -80.55, -78.75, -76.08, -73.23, -70.38, -67.70];
  const acrFloorArrows = [
    // Block 3: Conveyor-side E ↓ SOUTH, South Perim ← WEST, North Perim → EAST
    [-65.80, -13.0, 0], [-65.80, -4.5, 0],
    [-74.5, -0.95, -Math.PI * 0.5], [-84.5, -0.95, -Math.PI * 0.5],
    [-84.5, -21.45, Math.PI * 0.5], [-74.5, -21.45, Math.PI * 0.5],
    // Block 2: Conveyor-side E ↓ SOUTH, South Perim ← WEST, North Perim → EAST
    [-65.80, 6.5, 0], [-65.80, 15.0, 0],
    [-74.5, 21.45, -Math.PI * 0.5], [-84.5, 21.45, -Math.PI * 0.5],
    [-84.5, 0.95, Math.PI * 0.5], [-74.5, 0.95, Math.PI * 0.5],
  ];
  for (let li = 0; li < amsLaneXs3d.length; li++) {
    const lx = amsLaneXs3d[li];
    const isMainCol = (li === 0 || li === 4 || li === 5 || li === 9);
    // Block 3 rack lanes strictly NORTH (PI)
    if (isMainCol) {
      acrFloorArrows.push([lx, -15.5, Math.PI], [lx, -7.0, Math.PI]);
      acrFloorArrows.push([lx, 7.0, Math.PI], [lx, 15.5, Math.PI]);
    } else {
      acrFloorArrows.push([lx, -11.2, Math.PI], [lx, 11.2, Math.PI]);
    }
  }
  for (const [ax, az, ayaw] of acrFloorArrows) {
    const cm = new THREE.Mesh(arrowGeo, arrowAcrMat);
    cm.position.set(ax, 0.08, az);
    cm.rotation.y = ayaw;
    cm.scale.set(1.25, 1.25, 1.25);
    scene.add(cm);
  }
  return arrowGeo;
}

function _build3DEvShaftsAndConvRacks(wh, arrowGeo) {
  // 3. Three EV Elevator Shafts (EV1 beside Oricon Gate; EV2 North & EV3 Middle West of yellow EV strip per Total layout.2)
  const evShaftMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.5, transparent: true, opacity: 0.58 });
  const evRimMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.45 });
  const evOutArrowMat = new THREE.MeshBasicMaterial({ color: 0x1d4ed8 });
  const evInArrowMat = new THREE.MeshBasicMaterial({ color: 0xdc2626 });
  for (const sh of (wh.ev_shafts || [])) {
    const box = new THREE.Mesh(new THREE.BoxGeometry(sh.w, 4.2, sh.d), evShaftMat);
    box.position.set(sh.x, 2.1, sh.z);
    scene.add(box);
    const cap = new THREE.Mesh(new THREE.BoxGeometry(sh.w + 0.2, 0.25, sh.d + 0.2), evRimMat);
    cap.position.set(sh.x, 4.25, sh.z);
    scene.add(cap);
    if (sh.label === 'EV2' || sh.label === 'EV3') {
      const doorX = sh.x + sh.w * 0.5 + 1.15;
      const outA = new THREE.Mesh(arrowGeo, evOutArrowMat);
      outA.position.set(doorX, 0.06, sh.z - 0.55);
      outA.rotation.y = Math.PI / 2;
      outA.scale.set(1.5, 1.5, 1.5);
      scene.add(outA);
      const inA = new THREE.Mesh(arrowGeo, evInArrowMat);
      inA.position.set(doorX, 0.06, sh.z + 0.55);
      inA.rotation.y = -Math.PI / 2;
      inA.scale.set(1.5, 1.5, 1.5);
      scene.add(inA);
    }
  }

  // 4. Conventional non-Oricon East-West pallet/carton warehouse racks (middle warehouse)
  const rackPostMat = new THREE.MeshStandardMaterial({ color: 0x1e3a8a, roughness: 0.55 });
  const rackShelfMat = new THREE.MeshStandardMaterial({ color: 0xd97706, roughness: 0.6 });
  const palletBoxMat = new THREE.MeshStandardMaterial({ color: 0xc29b6c, roughness: 0.85 });
  for (const cr of (wh.conv_racks || [])) {
    const g = new THREE.Group();
    const postGeo = new THREE.BoxGeometry(0.14, 2.6, 0.14);
    for (const sx of [-cr.w / 2 + 0.15, 0, cr.w / 2 - 0.15]) {
      for (const sz of [-cr.d / 2 + 0.12, cr.d / 2 - 0.12]) {
        const p = new THREE.Mesh(postGeo, rackPostMat);
        p.position.set(sx, 1.3, sz);
        g.add(p);
      }
    }
    for (const ly of [0.85, 1.75, 2.55]) {
      const shelf = new THREE.Mesh(new THREE.BoxGeometry(cr.w, 0.08, cr.d), rackShelfMat);
      shelf.position.set(0, ly, 0);
      g.add(shelf);
      const cargo = new THREE.Mesh(new THREE.BoxGeometry(cr.w * 0.86, 0.56, cr.d * 0.78), palletBoxMat);
      cargo.position.set(0, ly + 0.32, 0);
      g.add(cargo);
    }
    g.position.set(cr.x, 0, cr.z);
    scene.add(g);
  }
  return evInArrowMat;
}

function _build3DAmsWarehouse(wh) {
  _build3DAmsRacksAndPillars(wh);
  _build3DAmsConveyorLoop(wh);
  _build3DAmsPlcQrAndNgPallets(wh);
  _build3DMateconDualDesk(wh);
  const arrowGeo = _build3DOriconGateAndFlowArrows(wh);
  const evInArrowMat = _build3DEvShaftsAndConvRacks(wh, arrowGeo);
  return { arrowGeo, evInArrowMat };
}

function _build3DCellconHanCSystems(wh, arrowGeo, evInArrowMat) {
  // 5. Point 32 CTU Empty Oricon Return Conveyor (striped stub into green bay)
  const pt32Conv = _cloneEmptyConveyorSeg3D();
  pt32Conv.position.set(-14.8, 0, 4.0);
  pt32Conv.scale.set(1.65, 1, 1);
  scene.add(pt32Conv);

  // 6a. System B (South) — 1 x HAN_C棚 7.0 m empty-HAN-CON gravity rack (PA 2: 8 tiers x 1 lane = 96 boxes, 2 PLC lift portals)
  const hanc = templates3d['han_c_rack.glb'].clone();
  const hSpec = wh.han_c_spec || { x: -58.35, z: 17.60 };
  hanc.position.set(hSpec.x, 0, hSpec.z);
  scene.add(hanc);
  animHanCEastLift = hanc.getObjectByName('east_lift_deck') || null;
  animHanCWestLift = hanc.getObjectByName('west_lift_deck') || null;
  animHanCSlideBox = hanc.getObjectByName('han_c_slide_box') || null;

  // 6b. System A (North) — 4 parallel CELL-CON RACKs (12 tiers x 2 lanes = 24 SKUs/rack) + grey 6-axis CELL-入庫 robot on 3.6 m linear rail
  animCellconLifts.length = 0;
  const cellconRacksList = Array.isArray(wh.cellcon_racks) && wh.cellcon_racks.length
    ? wh.cellcon_racks
    : [12.35, 13.45, 14.55, 15.65].map((rz, idx) => ({ idx: idx + 1, x: -58.95, z: rz }));
  for (let ri = 0; ri < cellconRacksList.length; ri++) {
    const crSpec = cellconRacksList[ri];
    const crMesh = templates3d['cellcon_rack_12tier.glb'].clone();
    crMesh.position.set(crSpec.x, 0, crSpec.z);
    scene.add(crMesh);
    for (const ln of ['west_lift_a', 'west_lift_b', 'east_lift_a', 'east_lift_b']) {
      const nd = crMesh.getObjectByName(ln);
      if (nd) animCellconLifts.push({ node: nd, baseY: nd.position.y, phase: ri * 1.3 + (ln.endsWith('a') ? 0.0 : 1.7) + (ln.startsWith('east') ? 0.8 : 0.0) });
    }
  }
  const cellInSpec = wh.cell_in_robot || { x: -61.10, z: 14.00 };
  const cellInMesh = templates3d['cell_in_robot.glb'].clone();
  cellInMesh.position.set(cellInSpec.x, 0, cellInSpec.z);
  scene.add(cellInMesh);
  animCellInCarriage = cellInMesh.getObjectByName('rail_carriage') || null;
  animCellInRobot = cellInMesh.getObjectByName('cell_in_robot') || null;

  // 6c. System C (East of middle EV3 across yellow EV aisle, facing AMM return Z=+4.5) — 空CELL-C分類位置 + Baffa
  const sorterSpec = wh.cellcon_sorter || { x: -31.30, z: 2.35 };
  const sorterMesh = templates3d['cellcon_sorter.glb'].clone();
  sorterMesh.position.set(sorterSpec.x, 0, sorterSpec.z);
  scene.add(sorterMesh);
  animSorterRobot = sorterMesh.getObjectByName('sorter_robot') || null;
  // Handoff arrows linking AMM Return lane (Z=+4.5) <-> South Baffa roller of 空CELL-C分類位置
  const baffaHandoffIn = new THREE.Mesh(arrowGeo, evInArrowMat);
  baffaHandoffIn.position.set(sorterSpec.x + 0.22, 0.06, sorterSpec.z + 1.38);
  baffaHandoffIn.rotation.y = Math.PI;
  baffaHandoffIn.scale.set(1.25, 1.25, 1.25);
  scene.add(baffaHandoffIn);
  const baffaHandoffOut = new THREE.Mesh(arrowGeo, new THREE.MeshBasicMaterial({ color: 0x16a34a }));
  baffaHandoffOut.position.set(sorterSpec.x - 0.30, 0.06, sorterSpec.z + 1.38);
  baffaHandoffOut.rotation.y = 0;
  baffaHandoffOut.scale.set(1.25, 1.25, 1.25);
  scene.add(baffaHandoffOut);
}

function _buildLineFloorOverlayTexture3d(ln, lineStations) {
  const c = document.createElement('canvas');
  c.width = 1024;
  c.height = 288;
  const g = c.getContext('2d');
  g.clearRect(0, 0, c.width, c.height);
  const px = xm => ((xm - ln.x) / ln.length) * c.width;
  const py = zm => ((zm - (ln.z - ln.width / 2)) / ln.width) * c.height;

  // Real factory floor lines (matching Field Photos 1-5 & Sheet Tổng hợp):
  // 1) Crisp white 0.86 m aisle boundary rails (|z - cz| = 0.43 m) + outer workstation perimeter lines
  const yAisleN = py(ln.z - 0.43);
  const yAisleS = py(ln.z + 0.43);
  g.strokeStyle = 'rgba(255, 255, 255, 0.96)';
  g.lineWidth = 3.0;
  g.beginPath();
  g.moveTo(0, yAisleN); g.lineTo(c.width, yAisleN);
  g.moveTo(0, yAisleS); g.lineTo(c.width, yAisleS);
  g.stroke();
  // Outer white perimeter line inside red boundary
  g.lineWidth = 2.0;
  g.beginPath();
  g.moveTo(2, 5); g.lineTo(c.width - 2, 5);
  g.moveTo(2, c.height - 5); g.lineTo(c.width - 2, c.height - 5);
  g.stroke();

  // 2) Center dark magnetic/optical guide tape along 0.86 m robot corridor (Photo 4)
  const cy = c.height * 0.5;
  g.strokeStyle = 'rgba(15, 23, 42, 0.55)';
  g.lineWidth = 2.2;
  g.beginPath();
  g.moveTo(0, cy); g.lineTo(c.width, cy);
  g.stroke();

  // Central 1-way West->East corridor stencil ("CTU+AGV+AMM ->") & 5 chevrons scaled cleanly inside 0.86 m aisle
  g.fillStyle = 'rgba(250, 204, 21, 0.92)';
  g.fillRect(px(ln.x + 0.55), cy - 9.5, px(ln.x + 4.35) - px(ln.x + 0.55), 19);
  g.strokeStyle = '#0f172a';
  g.lineWidth = 1.6;
  g.strokeRect(px(ln.x + 0.55), cy - 9.5, px(ln.x + 4.35) - px(ln.x + 0.55), 19);
  g.fillStyle = '#0f172a';
  g.font = '800 13.5px "Segoe UI", Arial, sans-serif';
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText('CTU + AGV + AMM', px(ln.x + 2.45), cy + 0.5);

  g.fillStyle = '#1d4ed8';
  for (const ax of [5.4, 8.6, 11.8, 15.0, 18.0]) {
    const x0 = px(ln.x + ax);
    g.beginPath();
    g.moveTo(x0 + 16, cy);
    g.lineTo(x0 - 6, cy - 8.5);
    g.lineTo(x0 - 1, cy - 3.5);
    g.lineTo(x0 - 18, cy - 3.5);
    g.lineTo(x0 - 18, cy + 3.5);
    g.lineTo(x0 - 1, cy + 3.5);
    g.lineTo(x0 - 6, cy + 8.5);
    g.closePath();
    g.fill();
  }

  // Per-station open 600 mm operator escape walkways, Giá Ori / Giá AGV floor pads, K1..K20 badges & STD1..20 tags
  for (const st of lineStations) {
    const isSouth = st.std_num <= 10;
    const dir = isSouth ? 1 : -1;
    const stdSide = st.std_side || (st.std_num === 10 ? 'E' : 'W');
    const isEastStd = stdSide === 'E';
    const specEq = st.special_equip || '';
    const isCompGia = (specEq === 'k17_press_chk' || specEq === 'k19_unit_clean');
    const isSkipBr = (specEq === 'k7_clean_glue' || specEq === 'k20_final_chk');
    const sx = isCompGia ? (st.x - 0.38) : (isEastStd ? (st.x + 0.70) : (st.x - 0.70));
    const wx = isEastStd ? (st.x - 0.48) : (st.x + 0.48);
    const rawSideX = isCompGia ? (st.x - 0.22) : (isEastStd ? (st.x + 0.50) : (st.x - 0.50));
    const oriX = Math.max(ln.x + 0.46, Math.min(ln.x + ln.length - 0.46, rawSideX));
    const rackW = isCompGia ? 0.74 : 0.84;

    // 100% OPEN 600 mm (0.60 m) pale-green operator standing & escape corridor directly behind workbench (|z - cz| = 1.28 -> 2.58 m)
    const escX0 = px(wx - 0.30), escX1 = px(wx + 0.30);
    const escY0 = py(st.z + dir * 1.28), escY1 = py(st.z + dir * 2.58);
    const escTop = Math.min(escY0, escY1), escH = Math.abs(escY1 - escY0);
    g.fillStyle = 'rgba(134, 239, 172, 0.42)';
    g.fillRect(escX0, escTop, escX1 - escX0, escH);
    g.strokeStyle = 'rgba(22, 163, 74, 0.55)';
    g.lineWidth = 1.4;
    g.beginPath();
    g.moveTo(escX0, escTop); g.lineTo(escX0, escTop + escH);
    g.moveTo(escX1, escTop); g.lineTo(escX1, escTop + escH);
    g.stroke();

    // Subtle side-column floor pads under Giá Ori (cyan, 1.34..1.90 m) & Giá AGV (orange, 1.98..2.54 m)
    if (!isSkipBr) {
      const rx0 = px(oriX - rackW * 0.5), rx1 = px(oriX + rackW * 0.5);
      const oy0 = py(st.z + dir * 1.34), oy1 = py(st.z + dir * 1.90);
      g.fillStyle = 'rgba(56, 189, 248, 0.22)';
      g.fillRect(rx0, Math.min(oy0, oy1), rx1 - rx0, Math.abs(oy1 - oy0));
      const ay0 = py(st.z + dir * 1.98), ay1 = py(st.z + dir * 2.54);
      g.fillStyle = 'rgba(251, 146, 60, 0.22)';
      g.fillRect(rx0, Math.min(ay0, ay1), rx1 - rx0, Math.abs(ay1 - ay0));
    }

    // Subtle white station bay divider line perpendicular to corridor
    const divX = px(st.x - 0.985);
    if (divX > 4 && divX < c.width - 4) {
      g.strokeStyle = 'rgba(255, 255, 255, 0.55)';
      g.lineWidth = 1.4;
      g.beginPath();
      g.moveTo(divX, isSouth ? yAisleS : 5);
      g.lineTo(divX, isSouth ? c.height - 5 : yAisleN);
      g.stroke();
    }

    // Black optical/RFID stop marker aligned dead-center with STD rack inside 0.86 m aisle (Photo 4)
    const stx = px(sx);
    const markY = py(st.z + dir * 0.34);
    g.fillStyle = '#0f172a';
    g.fillRect(stx - 3.5, markY - 4, 7, 8);

    // K badge along outer edge of open 600 mm operator escape walkway (cleanly readable top-down)
    const kx = px(wx);
    const ky = py(st.z + dir * 2.42);
    g.fillStyle = '#fef08a';
    g.fillRect(kx - 17, ky - 9, 34, 18);
    g.strokeStyle = '#ca8a04';
    g.lineWidth = 1.4;
    g.strokeRect(kx - 17, ky - 9, 34, 18);
    g.fillStyle = '#0f172a';
    g.font = '800 12px "Segoe UI", Arial, sans-serif';
    g.fillText(`K${st.std_num}`, kx, ky + 0.5);

    // STD pill right along flush inner corridor edge (|z - cz| = 0.56 m)
    const sty = py(st.z + dir * 0.56);
    g.fillStyle = 'rgba(71, 85, 105, 0.90)';
    g.fillRect(stx - 19, sty - 7.5, 38, 15);
    g.fillStyle = '#ffffff';
    g.font = '700 10px "Segoe UI", Arial, sans-serif';
    g.fillText(`STD${st.std_num}`, stx, sty + 0.5);
  }

  const tex = new THREE.CanvasTexture(c);
  tex.anisotropy = 4;
  tex.needsUpdate = true;
  return tex;
}

function _addFinishedGoodsCart3d(cx, cz, mats, parentGrp) {
  const grp = new THREE.Group();
  const deck = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.08, 0.94), mats.deck);
  deck.position.set(0, 0.22, 0);
  grp.add(deck);
  const rim = new THREE.Mesh(new THREE.BoxGeometry(0.48, 0.04, 0.96), mats.rim);
  rim.position.set(0, 0.27, 0);
  grp.add(rim);
  const handle = new THREE.Mesh(new THREE.BoxGeometry(0.44, 0.72, 0.04), mats.rim);
  handle.position.set(0, 0.58, -0.45);
  grp.add(handle);
  // 4 casters
  const wheelGeo = new THREE.CylinderGeometry(0.055, 0.055, 0.04, 8);
  wheelGeo.rotateZ(Math.PI / 2);
  for (const wx of [-0.17, 0.17]) {
    for (const wz of [-0.34, 0.34]) {
      const w = new THREE.Mesh(wheelGeo, mats.unit);
      w.position.set(wx, 0.06, wz);
      grp.add(w);
    }
  }
  // Finished assembly unit resting on deck
  const unitBox = new THREE.Mesh(new THREE.BoxGeometry(0.34, 0.32, 0.54), mats.unit);
  unitBox.position.set(0, 0.44, 0.06);
  grp.add(unitBox);
  grp.position.set(cx, 0.05, cz);
  (parentGrp || scene).add(grp);
}

function _addFuserSpecialProp3d(kind, stRec, mats, parentGrp) {
  const grp = new THREE.Group();
  if (kind === 'k7_clean_glue') {
    // Làm sạch (70x40x90) + Hộp làm sạch (60x50x120) at stdX zone (FUSER K7 has no CTU/Giá Ori!)
    const clean1 = new THREE.Mesh(new THREE.BoxGeometry(0.56, 0.88, 0.38), mats.body);
    clean1.position.set(stRec.stdX, 0.52, stRec.z + 1.62);
    grp.add(clean1);
    const trim1 = new THREE.Mesh(new THREE.BoxGeometry(0.60, 0.06, 0.42), mats.yellow);
    trim1.position.set(stRec.stdX, 0.96, stRec.z + 1.62);
    grp.add(trim1);
    const boxCab = new THREE.Mesh(new THREE.BoxGeometry(0.42, 1.16, 0.34), mats.body);
    boxCab.position.set(stRec.stdX - 0.14, 0.66, stRec.z + 1.98);
    grp.add(boxCab);
    const boxRim = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.06, 0.38), mats.yellow);
    boxRim.position.set(stRec.stdX - 0.14, 1.25, stRec.z + 1.98);
    grp.add(boxRim);
    // Bàn chờ khô keo (dark-teal bench on East edge of K7, clear of K7 operator & K8)
    const dryTbl = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.84, 0.86), mats.teal);
    dryTbl.position.set(stRec.x + 0.91, 0.50, stRec.z + 1.95);
    grp.add(dryTbl);
  } else if (kind === 'k9_glue') {
    // Bôi keo (70x40x45) yellow-trimmed glue bench cleanly East of K9's 600 mm escape walkway (clear of inverted K10)
    const glue = new THREE.Mesh(new THREE.BoxGeometry(0.26, 0.70, 0.52), mats.body);
    glue.position.set(stRec.x + 0.93, 0.43, stRec.z + 1.88);
    grp.add(glue);
    const gRim = new THREE.Mesh(new THREE.BoxGeometry(0.30, 0.06, 0.56), mats.yellow);
    gRim.position.set(stRec.x + 0.93, 0.79, stRec.z + 1.88);
    grp.add(gRim);
  } else if (kind === 'k17_press_chk') {
    // Kiểm tra ép (80x60x60) yellow-framed press tester flanking compact bridge at K17
    const press = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.96, 0.52), mats.body);
    press.position.set(stRec.x - 0.80, 0.56, stRec.z - 1.78);
    grp.add(press);
    const pTop = new THREE.Mesh(new THREE.BoxGeometry(0.40, 0.08, 0.56), mats.yellow);
    pTop.position.set(stRec.x - 0.80, 1.06, stRec.z - 1.78);
    grp.add(pTop);
  } else if (kind === 'k19_unit_clean') {
    // Làm sạch UNIT (90x60x130) tall cleaning booth flanking compact bridge at K19
    const booth = new THREE.Mesh(new THREE.BoxGeometry(0.36, 1.26, 0.54), mats.body);
    booth.position.set(stRec.x - 0.80, 0.71, stRec.z - 1.78);
    grp.add(booth);
    const bTop = new THREE.Mesh(new THREE.BoxGeometry(0.40, 0.07, 0.58), mats.yellow);
    bTop.position.set(stRec.x - 0.80, 1.35, stRec.z - 1.78);
    grp.add(bTop);
  } else if (kind === 'k20_final_chk') {
    // Kiểm tra cuối (80x60x120) final inspection cabinet at K20 (FUSER K20 has no CTU/Giá Ori!)
    const cab = new THREE.Mesh(new THREE.BoxGeometry(0.66, 1.18, 0.52), mats.body);
    cab.position.set(stRec.stdX, 0.67, stRec.z - 1.80);
    grp.add(cab);
    const top = new THREE.Mesh(new THREE.BoxGeometry(0.70, 0.06, 0.56), mats.yellow);
    top.position.set(stRec.stdX, 1.27, stRec.z - 1.80);
    grp.add(top);
    const scr = new THREE.Mesh(new THREE.BoxGeometry(0.44, 0.28, 0.04), mats.screen);
    scr.position.set(stRec.stdX, 1.02, stRec.z - 2.07);
    grp.add(scr);
  }
  (parentGrp || scene).add(grp);
}

function _fmtHmsKanban(sec) {
  const s = Math.max(0, Math.round(sec || 0));
  const hh = String(Math.floor(s / 3600)).padStart(2, '0');
  const mm = String(Math.floor((s % 3600) / 60)).padStart(2, '0');
  const ss = String(s % 60).padStart(2, '0');
  return `${hh}:${mm}:${ss}`;
}

function drawKanbanCanvas3d(rec, st) {
  const g = rec.ctx;
  const W = rec.canvas.width, H = rec.canvas.height;
  const stopped = Boolean(st && st.isStopped);
  const plan = (st && st.plan) || 238;
  const target = (st && st.target) || 0;
  const actual = (st && st.actual) || 0;
  const stopS = (st && st.stoptimeS) || 0;
  const shortLine = rec.unit === 'CONVEYING ASSY' ? 'CONVEYING' : rec.unit;

  // Authentic factory dark Andon/Kanban TV monitor (Photo 1)
  g.fillStyle = '#111827';
  g.fillRect(0, 0, W, H);
  g.strokeStyle = stopped ? '#ef4444' : '#334155';
  g.lineWidth = stopped ? 6 : 3;
  g.strokeRect(3, 3, W - 6, H - 6);

  // Grid dividers matching Photo 1 (left info column + 4 right rows + bottom clock bar)
  const leftW = 166;
  const footY = 278;
  const rowH = footY / 4;
  g.strokeStyle = '#334155';
  g.lineWidth = 2;
  g.beginPath();
  g.moveTo(leftW, 4); g.lineTo(leftW, footY);
  g.moveTo(318, 4); g.lineTo(318, footY);
  for (let r = 1; r <= 4; r++) {
    const ry = Math.round(r * rowH);
    g.moveTo(r === 4 ? 4 : leftW, ry); g.lineTo(W - 4, ry);
  }
  g.moveTo(4, 148); g.lineTo(leftW, 148);
  g.stroke();

  // Left column: Line name, Model, Tactime (Photo 1 italic styling)
  g.textAlign = 'left';
  g.textBaseline = 'middle';
  g.fillStyle = '#fef08a';
  g.font = 'italic 800 22px "Segoe UI", Arial, sans-serif';
  g.fillText(`Line ${shortLine}`, 14, 34);
  g.fillStyle = '#94a3b8';
  g.font = 'italic 600 16px "Segoe UI", Arial, sans-serif';
  g.fillText('Model', 14, 78);
  g.fillStyle = '#e2e8f0';
  g.font = '700 18px ui-monospace, Consolas, monospace';
  g.fillText('IRIS-4L-AMS', 14, 108);
  g.fillStyle = '#94a3b8';
  g.font = 'italic 600 17px "Segoe UI", Arial, sans-serif';
  g.fillText('Tactime', 14, 182);
  g.fillStyle = '#f8fafc';
  g.font = '800 28px ui-monospace, Consolas, monospace';
  g.fillText('115,0s', 18, 224);

  // Right 4 rows: Plan / Target / Actual / Stoptime
  const rows = [
    ['Plan', String(plan), '#fde047', 42],
    ['Target', String(target), '#fde047', 42],
    ['Actual', String(actual), actual < target ? (stopped ? '#f87171' : '#fb923c') : '#fde047', 42],
    ['Stoptime', _fmtHmsKanban(stopS), (stopped || stopS > 0.5) ? '#f87171' : '#fde047', 34],
  ];
  for (let i = 0; i < rows.length; i++) {
    const cy = i * rowH + rowH * 0.5 + 1;
    g.textAlign = 'left';
    g.fillStyle = '#f1f5f9';
    g.font = 'italic 700 26px "Segoe UI", Arial, sans-serif';
    g.fillText(rows[i][0], leftW + 12, cy);
    g.fillStyle = '#94a3b8';
    g.font = '700 28px ui-monospace, Consolas, monospace';
    g.fillText(':', 302, cy);
    g.textAlign = 'right';
    g.fillStyle = rows[i][2];
    g.font = `800 ${rows[i][3]}px ui-monospace, Consolas, monospace`;
    g.fillText(rows[i][1], W - 14, cy);
  }

  // Bottom bar: Run/Stop indicator + Shift clock + Cause badge
  g.fillStyle = '#0b1120';
  g.fillRect(5, footY + 2, W - 10, H - footY - 6);
  const badgeCol = stopped ? '#dc2626' : '#16a34a';
  g.fillStyle = badgeCol;
  g.fillRect(14, footY + 7, 74, 28);
  g.fillStyle = '#ffffff';
  g.textAlign = 'center';
  g.font = '800 15px "Segoe UI", Arial, sans-serif';
  g.fillText(stopped ? 'STOP' : 'RUN', 51, footY + 22);

  g.textAlign = 'center';
  g.fillStyle = stopped ? '#fca5a5' : '#cbd5e1';
  g.font = '700 15px ui-monospace, Consolas, monospace';
  const midTxt = stopped && st && st.stopInfo ? st.stopInfo : '07:45 - 17:15';
  g.fillText(midTxt, 274, footY + 22);

  g.fillStyle = '#eab308';
  g.fillRect(W - 92, footY + 7, 78, 28);
  g.fillStyle = '#0f172a';
  g.font = '800 13px "Segoe UI", Arial, sans-serif';
  g.fillText('KANBAN', W - 53, footY + 22);

  rec.tex.needsUpdate = true;
}

function _build3DLineKanbanBoards(geo) {
  for (const k of Object.keys(kanbanBoards3d)) delete kanbanBoards3d[k];
  const poleMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.35, metalness: 0.68 });
  const baseMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.50, metalness: 0.45 });
  const bezelMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.42, metalness: 0.35 });
  const boxMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.55, metalness: 0.25 });

  for (const ln of geo.lines) {
    const parentGrp = lineGroups3d[ln.unit] || scene;
    const grp = new THREE.Group();
    const isUpper = ln.corridor === 'UPPER';
    // Mounted neatly on twin lean-pipe poles at West output end outside the red line border (facing +Z toward viewer)
    const kx = ln.x + 2.15;
    const kz = isUpper ? (ln.z - ln.width * 0.5 - 0.58) : (ln.z + ln.width * 0.5 + 0.48);
    grp.position.set(kx, 0.04, kz);
    grp.rotation.y = 0.0;

    // Twin vertical pipe poles + base plates + crossbars (Photo 1 stand)
    for (const px of [-0.52, 0.52]) {
      const foot = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.03, 0.14), baseMat);
      foot.position.set(px, 0.015, 0);
      grp.add(foot);
      const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.020, 0.020, 2.58, 10), poleMat);
      pole.position.set(px, 1.30, 0);
      grp.add(pole);
    }
    for (const hy of [1.85, 2.15]) {
      const bar = new THREE.Mesh(new THREE.BoxGeometry(1.14, 0.028, 0.028), poleMat);
      bar.position.set(0, hy, 0);
      grp.add(bar);
    }
    // Small control box & power strip under monitor
    const ctlBox = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.16, 0.12), boxMat);
    ctlBox.position.set(0.0, 1.94, 0.04);
    grp.add(ctlBox);

    // Patlite beacon tower under left monitor corner (Photo 1 red/green alarm lamp)
    const beaconBase = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.060, 0.06, 12), baseMat);
    beaconBase.position.set(-0.68, 1.92, 0.06);
    grp.add(beaconBase);
    const beaconMat = new THREE.MeshStandardMaterial({
      color: 0x22c55e,
      emissive: 0x16a34a,
      emissiveIntensity: 0.55,
      roughness: 0.25,
    });
    const beaconLens = new THREE.Mesh(new THREE.CylinderGeometry(0.054, 0.054, 0.19, 12), beaconMat);
    beaconLens.position.set(-0.68, 2.04, 0.06);
    grp.add(beaconLens);

    // TV monitor bezel + dynamic CanvasTexture screen (2.28 x 1.42 m, angled slightly downward toward viewer)
    const tvHolder = new THREE.Group();
    tvHolder.position.set(0, 2.86, 0.06);
    tvHolder.rotation.x = 0.14;
    const bezel = new THREE.Mesh(new THREE.BoxGeometry(2.36, 1.48, 0.09), bezelMat);
    tvHolder.add(bezel);
    const canvas = document.createElement('canvas');
    canvas.width = 512;
    canvas.height = 320;
    const ctx = canvas.getContext('2d');
    const tex = new THREE.CanvasTexture(canvas);
    const scrMat = new THREE.MeshBasicMaterial({ map: tex });
    const screen = new THREE.Mesh(new THREE.PlaneGeometry(2.26, 1.40), scrMat);
    screen.position.z = 0.048;
    tvHolder.add(screen);
    // Back side subtle label plate so monitor looks solid from behind
    const backScr = new THREE.Mesh(new THREE.PlaneGeometry(2.26, 1.40), scrMat);
    backScr.position.z = -0.048;
    backScr.rotation.y = Math.PI;
    tvHolder.add(backScr);
    grp.add(tvHolder);

    parentGrp.add(grp);
    const rec = { unit: ln.unit, group: grp, canvas, ctx, tex, beaconMat, lastKey: '' };
    drawKanbanCanvas3d(rec, { plan: 238, target: 0, actual: 0, stoptimeS: 0, isStopped: false, stopInfo: '' });
    kanbanBoards3d[ln.unit] = rec;
  }
}

function _build3DLineFloorAndCarts(geo) {
  // 4 Independent U-lines (19.5 m x 5.2 m) — true 1:1 Detail layout + Total layout.2
  for (const k of Object.keys(lineGroups3d)) delete lineGroups3d[k];
  const lineMat = new THREE.MeshStandardMaterial({ color: 0xf1f5f9, roughness: 0.88 });
  const lineBorderRedMat = new THREE.MeshStandardMaterial({ color: 0xdc2626, roughness: 0.55 });
  const aisleMat = new THREE.MeshStandardMaterial({ color: 0xdbe4ef, roughness: 0.90 });
  const uBridgeGreenMat = new THREE.MeshStandardMaterial({ color: 0x4ade80, roughness: 0.52 });
  const cartMats = {
    deck: new THREE.MeshStandardMaterial({ color: 0x84cc16, roughness: 0.55 }),
    rim: new THREE.MeshStandardMaterial({ color: 0x4d7c0f, roughness: 0.50 }),
    unit: new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.48, metalness: 0.18 }),
  };

  const aisleStripeWhiteMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
  for (const ln of geo.lines) {
    const lGrp = new THREE.Group();
    scene.add(lGrp);
    lineGroups3d[ln.unit] = lGrp;
    const cx = ln.x + ln.length / 2;
    // Outer crisp red perimeter frame (19.5 m x 5.2 m exact Detail layout red boundary)
    const redN = new THREE.Mesh(new THREE.BoxGeometry(ln.length + 0.16, 0.06, 0.08), lineBorderRedMat);
    redN.position.set(cx, 0.04, ln.z - ln.width / 2 - 0.04);
    lGrp.add(redN);
    const redS = new THREE.Mesh(new THREE.BoxGeometry(ln.length + 0.16, 0.06, 0.08), lineBorderRedMat);
    redS.position.set(cx, 0.04, ln.z + ln.width / 2 + 0.04);
    lGrp.add(redS);
    for (const ex of [ln.x - 0.04, ln.x + ln.length + 0.04]) {
      const redSide = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.06, ln.width + 0.16), lineBorderRedMat);
      redSide.position.set(ex, 0.04, ln.z);
      lGrp.add(redSide);
    }

    // Exact 0.86 m central vehicle aisle (|z - cz| = 0.00 -> 0.43 m) + outer workstation strips (0.43 -> 2.60 m = 2.17 m)
    for (const side of [-1, 1]) {
      const strip = new THREE.Mesh(new THREE.BoxGeometry(ln.length, 0.06, 2.17), lineMat);
      strip.position.set(cx, 0.03, ln.z + side * 1.515);
      lGrp.add(strip);
      // Crisp white aisle boundary floor stripe along cz - 0.43 m and cz + 0.43 m (Photo 4)
      const stripe = new THREE.Mesh(new THREE.PlaneGeometry(ln.length, 0.04), aisleStripeWhiteMat);
      stripe.rotation.x = -Math.PI / 2;
      stripe.position.set(cx, 0.064, ln.z + side * 0.43);
      lGrp.add(stripe);
    }
    const aisle = new THREE.Mesh(new THREE.PlaneGeometry(ln.length, 0.86), aisleMat);
    aisle.rotation.x = -Math.PI / 2;
    aisle.position.set(cx, 0.055, ln.z);
    lGrp.add(aisle);

    // Floor overlay with 0.86 m aisle stripes, 600 mm pale-green escape pads, K1..K20 badges & STD1..20 tags
    const lineStations = geo.stations.filter(s => s.unit === ln.unit);
    const overlayMesh = new THREE.Mesh(
      new THREE.PlaneGeometry(ln.length, ln.width),
      new THREE.MeshBasicMaterial({ map: _buildLineFloorOverlayTexture3d(ln, lineStations), transparent: true, depthWrite: false })
    );
    overlayMesh.rotation.x = -Math.PI / 2;
    overlayMesh.position.set(cx, 0.068, ln.z);
    lGrp.add(overlayMesh);

    // Floor threshold bands across 0.86 m central lane at West (K20->K1) and East (K10->K11) overhead pulley gantries
    for (const bx of [ln.x - 0.32, ln.x + ln.length + 0.32]) {
      const band = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.014, 0.86), uBridgeGreenMat);
      band.position.set(bx, 0.062, ln.z);
      lGrp.add(band);
    }

    // 2 Finished-goods carts (xe để thành phẩm 1200x700) at Northwest exit (K20) on all 4 lines
    _addFinishedGoodsCart3d(ln.x - 0.90, ln.z - 2.02, cartMats, lGrp);
    _addFinishedGoodsCart3d(ln.x - 0.36, ln.z - 2.02, cartMats, lGrp);

    const isUpper = ln.corridor === 'UPPER';
    const lblZ = isUpper ? (ln.z - 3.65) : (ln.z + 3.65);
    addProjectedLabel(
      new THREE.Vector3(cx, 2.4, lblZ),
      `${ln.unit} (20 K · 20 STD)`,
      'is-line',
      null,
      () => focusCameraOn(cx, ln.z, 17, 17)
    );
    projLabels3d[projLabels3d.length - 1].unit = ln.unit;
  }
  _build3DLineKanbanBoards(geo);
}

function _buildRearRackTemplate3d(tiers, width, depth, isAux, mats) {
  // Exact match to real factory photos 1, 2, 5, 6, 7:
  // - 1T & 2T: clean silver lean-pipe frame with flat matte-black tabletop plates on both tiers (Photo 5 left, 6 right, 7 left)
  // - 3T: clean silver open 4-pipe lean-pipe frame on tiers 1 & 2 + sloped 10-deg open pipes on tier 3 (Photo 1, 2, 5 right, 7 foreground)
  const fx = width * 0.5;
  const fz = depth * 0.5;
  const hFront = tiers === 3 ? 1.15 : (tiers === 2 ? 0.75 : 0.75);
  const hBack = tiers === 3 ? 1.25 : hFront;
  const parts = [];
  const addBox = (mat, sx, sy, sz, x, y, z, rx = 0) => parts.push({ mat, sx, sy, sz, x, y, z, rx });
  // 4 vertical corner posts + leveling feet (local -Z faces operator/bridge, +Z faces outer line border)
  for (const sxS of [-1, 1]) {
    const px = sxS * fx;
    addBox(mats.foot, 0.052, 0.012, 0.052, px, 0.006, -fz);
    addBox(mats.foot, 0.052, 0.012, 0.052, px, 0.006, fz);
    addBox(mats.pipe, 0.024, hFront, 0.024, px, hFront * 0.5, -fz);
    addBox(mats.pipe, 0.024, hBack, 0.024, px, hBack * 0.5, fz);
  }
  const addFlatShelf = (y, withDarkPlate = false) => {
    for (const szS of [-1, 1]) addBox(mats.pipe, width, 0.022, 0.022, 0, y - 0.016, szS * fz);
    for (const sxS of [-1, 1]) addBox(mats.pipe, 0.022, 0.022, depth, sxS * fx, y - 0.016, 0);
    if (withDarkPlate) {
      addBox(mats.deck, width - 0.02, 0.014, depth - 0.02, 0, y - 0.005, 0);
    } else {
      const nRails = width > 0.8 ? 4 : 2;
      for (let ri = 0; ri < nRails; ri++) {
        const rx = -fx + 0.11 + (ri * (width - 0.22) / Math.max(1, nRails - 1));
        addBox(mats.rail, 0.022, 0.022, depth - 0.01, rx, y - 0.006, 0);
      }
    }
  };
  if (tiers === 1) {
    addBox(mats.pipe, width, 0.020, 0.020, 0, 0.18, fz);
    addFlatShelf(0.74, true);
  } else if (tiers === 2) {
    // Exact match to real factory Photo 1 (media_1797581408427): L-stepped improved side rack ("giá cải tiến 1 bên thấp, 1 bên cao"):
    //   - Tall half (x in [-fx, 0], aligned behind STD): 2 open aluminum pipe tiers (y = 0.30 m & y = 0.75 m, posts h = 0.76 m)
    //   - Low stepped half (x in [0, +fx], facing operator/workbench): ONLY 1 low open pipe tier (y = 0.30 m, posts h = 0.32 m; 100% OPEN above!)
    const hTall = 0.76;
    const hLow = 0.32;
    const yT1 = 0.30;
    const yT2 = 0.75;
    // Rebuild parts cleanly so the low side has ONLY short 0.32 m corner posts (no tall posts on +fx!)
    parts.length = 0;
    // Tall half posts at x = -fx and center divider x = 0 (height 0.76 m)
    for (const px of [-fx, 0]) {
      for (const szS of [-1, 1]) {
        addBox(mats.foot, 0.052, 0.012, 0.052, px, 0.006, szS * fz);
        addBox(mats.pipe, 0.024, hTall, 0.024, px, hTall * 0.5, szS * fz);
      }
      addBox(mats.pipe, 0.022, 0.022, depth, px, yT1 - 0.014, 0);
      addBox(mats.pipe, 0.022, 0.022, depth, px, yT2 - 0.014, 0);
    }
    // Low stepped half outer posts at x = +fx (height 0.32 m ONLY — completely open above!)
    for (const szS of [-1, 1]) {
      addBox(mats.foot, 0.052, 0.012, 0.052, fx, 0.006, szS * fz);
      addBox(mats.pipe, 0.024, hLow, 0.024, fx, hLow * 0.5, szS * fz);
    }
    addBox(mats.pipe, 0.022, 0.022, depth, fx, yT1 - 0.014, 0);
    // Full-width lower tier crossbars (x = -fx .. +fx at y = 0.30 m)
    for (const szS of [-1, 1]) {
      addBox(mats.pipe, width, 0.022, 0.022, 0, yT1 - 0.014, szS * fz);
    }
    // Upper tier crossbars ONLY on tall half (x = -fx .. 0 at y = 0.75 m)
    const halfW = fx;
    for (const szS of [-1, 1]) {
      addBox(mats.pipe, halfW, 0.022, 0.022, -halfW * 0.5, yT2 - 0.014, szS * fz);
    }
    // Open silver aluminum slide pipes on BOTH halves of T1 (3 pipes per half) + tall half of T2 (3 pipes)
    for (const rx of [-fx + 0.09, -fx * 0.5, -0.09]) {
      addBox(mats.rail, 0.020, 0.020, depth - 0.01, rx, yT1 - 0.004, 0);
      addBox(mats.rail, 0.020, 0.020, depth - 0.01, rx, yT2 - 0.004, 0);
    }
    for (const rx of [0.09, fx * 0.5, fx - 0.09]) {
      addBox(mats.rail, 0.020, 0.020, depth - 0.01, rx, yT1 - 0.004, 0);
    }
    if (isAux) addBox(mats.auxTrim, 0.14, 0.014, 0.006, -halfW * 0.5, yT2 - 0.02, -fz - 0.014);
  } else {
    // Photo 1, 2, 5 right, 7 foreground: 3-tier open 4-pipe aluminum rack (sloped ~10 deg on top tier)
    addFlatShelf(0.28, false);
    addFlatShelf(0.74, false);
    const tiltRad = -0.18;
    const yMid = 1.195;
    addBox(mats.pipe, width, 0.022, 0.022, 0, 1.142, -fz);
    addBox(mats.pipe, width, 0.022, 0.022, 0, 1.242, fz);
    for (const sxS of [-1, 1]) addBox(mats.pipe, 0.022, 0.022, depth + 0.02, sxS * fx, yMid - 0.012, 0, tiltRad);
    const nRails = width > 0.8 ? 4 : 2;
    for (let ri = 0; ri < nRails; ri++) {
      const rx = -fx + 0.11 + (ri * (width - 0.22) / Math.max(1, nRails - 1));
      addBox(mats.rail, 0.022, 0.022, depth, rx, yMid - 0.006, 0, tiltRad);
    }
    // Subtle front aluminum anti-slip stopper on operator edge (-fz)
    addBox(mats.rail, width - 0.02, 0.032, 0.012, 0, 1.164, -fz - 0.010);
  }
  return _mergeBoxesByMat3D(parts);
}

function _buildRearTier3UpgradeTemplate3d(width, depth, mats) {
  // Photo 5 upgrade module: raises the left 2-tier flat rack (h=0.75 m) to a 3-tier rack (h=1.15..1.25 m)
  // without expanding the floor footprint! Includes subtle amber Kaizen marker on front rail.
  const fx = width * 0.5;
  const fz = depth * 0.5;
  const tiltRad = -0.18;
  const yMid = 1.195;
  const parts = [];
  const addBox = (mat, sx, sy, sz, x, y, z, rx = 0) => parts.push({ mat, sx, sy, sz, x, y, z, rx });
  for (const sxS of [-1, 1]) {
    const px = sxS * fx;
    addBox(mats.pipe, 0.024, 0.42, 0.024, px, 0.95, -fz);
    addBox(mats.pipe, 0.024, 0.52, 0.024, px, 1.00, fz);
    addBox(mats.pipe, 0.022, 0.022, depth + 0.02, px, yMid - 0.012, 0, tiltRad);
  }
  addBox(mats.pipe, width, 0.022, 0.022, 0, 1.142, -fz);
  addBox(mats.pipe, width, 0.022, 0.022, 0, 1.242, fz);
  for (let ri = 0; ri < 3; ri++) {
    const rx = -fx + 0.11 + (ri * (width - 0.22) / 2);
    addBox(mats.rail, 0.022, 0.022, depth, rx, yMid - 0.006, 0, tiltRad);
  }
  addBox(mats.auxTrim, width - 0.02, 0.026, 0.012, 0, 1.164, -fz - 0.010);
  return _mergeBoxesByMat3D(parts);
}

function _buildWoodTransferBridgeTemplate3d(mats) {
  // Real factory Photos 3 & 4: unobstructed wooden WIP transfer bridge (white laminate top + brown wood edge,
  // depth = 0.34 m, legH = 0.24 m, top at y = 1.18 m) spanning adjacent green workbenches strictly over the EMPTY STD gap.
  // Unit width = 1.0 m along X (scaled to exact inter-workbench span). Local y=0 is top laminate plane.
  const woodTopMat = new THREE.MeshStandardMaterial({ color: 0xf1f5f9, roughness: 0.52, metalness: 0.04 });
  const woodEdgeMat = new THREE.MeshStandardMaterial({ color: 0x92400e, roughness: 0.72, metalness: 0.02 });
  const jointMat = new THREE.MeshStandardMaterial({ color: 0x475569, roughness: 0.48, metalness: 0.45 });
  const depth = 0.34;
  const hz = depth * 0.5;
  const legH = 0.240;
  const parts = [
    // White laminate top surface + slightly wider brown wood-core trim matching Photos 3 & 4
    { mat: woodEdgeMat, sx: 1.00, sy: 0.022, sz: depth, x: 0, y: -0.011, z: 0 },
    { mat: woodTopMat, sx: 0.992, sy: 0.006, sz: depth - 0.012, x: 0, y: 0.002, z: 0 },
    // 2 longitudinal aluminum under-rails + 2 transverse end bars
    { mat: mats.pipe, sx: 0.98, sy: 0.022, sz: 0.022, x: 0, y: -0.032, z: -hz + 0.035 },
    { mat: mats.pipe, sx: 0.98, sy: 0.022, sz: 0.022, x: 0, y: -0.032, z: hz - 0.035 },
    { mat: mats.pipe, sx: 0.022, sy: 0.022, sz: depth - 0.06, x: -0.46, y: -0.032, z: 0 },
    { mat: mats.pipe, sx: 0.022, sy: 0.022, sz: depth - 0.06, x: 0.46, y: -0.032, z: 0 },
  ];
  // 4 vertical aluminum support legs + corner pipe clamps dropping down onto adjacent green workbench edges
  for (const lx of [-0.46, 0.46]) {
    for (const lz of [-hz + 0.035, hz - 0.035]) {
      parts.push({ mat: mats.pipe, sx: 0.024, sy: legH, sz: 0.024, x: lx, y: -0.024 - legH * 0.5, z: lz });
      parts.push({ mat: jointMat, sx: 0.036, sy: 0.036, sz: 0.036, x: lx, y: -0.032, z: lz });
    }
  }
  return _mergeBoxesByMat3D(parts);
}

function _buildWipUnitTemplate3d() {
  // Compact assembled sub-unit placed on the wooden transfer bridge between K_i and K_{i+1} (Photos 3 & 4)
  const bodyMat = _srgbStdMat({ color: 0x334155, roughness: 0.45, metalness: 0.25 });
  const accentMat = _srgbStdMat({ color: 0x0ea5e9, roughness: 0.42, metalness: 0.15 });
  const trayMat = _srgbStdMat({ color: 0x1e293b, roughness: 0.60, metalness: 0.12 });
  return _mergeBoxesByMat3D([
    { mat: trayMat, sx: 0.28, sy: 0.018, sz: 0.22, x: 0, y: 0.009, z: 0 },
    { mat: bodyMat, sx: 0.24, sy: 0.088, sz: 0.17, x: 0, y: 0.062, z: 0 },
    { mat: accentMat, sx: 0.14, sy: 0.026, sz: 0.08, x: 0.02, y: 0.116, z: -0.01 },
  ]);
}

function _buildKitBridgeTemplate3d(mats) {
  // 1.0 m unit overhead/tier-3 KIT flow-roller bridge spanning workbench K_i -> K_{i+1} (Photos 1, 2, 6, 7)
  // Scaled along X per station gap; tilted +14 deg toward operator (+Z local) matching workbench Tier 3
  const whiteRollerMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.48, metalness: 0.04 });
  const t3Rad = 0.244; // +14 deg
  const parts = [
    // 2 structural aluminum support pipes underneath
    { mat: mats.pipe, sx: 1.0, sy: 0.022, sz: 0.022, x: 0, y: 0.005, z: -0.075 },
    { mat: mats.pipe, sx: 1.0, sy: 0.022, sz: 0.022, x: 0, y: -0.032, z: 0.075 },
    // 2 inclined Placon roller channels
    { mat: mats.rail, sx: 1.0, sy: 0.022, sz: 0.048, x: 0, y: 0.019, z: -0.075, rx: t3Rad },
    { mat: mats.rail, sx: 1.0, sy: 0.022, sz: 0.048, x: 0, y: -0.019, z: 0.075, rx: t3Rad },
  ];
  // White plastic Placon wheels along both rails
  for (let wi = 0; wi < 7; wi++) {
    const wx = -0.42 + wi * 0.14;
    parts.push({ mat: whiteRollerMat, sx: 0.024, sy: 0.024, sz: 0.034, x: wx, y: 0.033, z: -0.075, rx: t3Rad });
    parts.push({ mat: whiteRollerMat, sx: 0.024, sy: 0.024, sz: 0.034, x: wx, y: -0.005, z: 0.075, rx: t3Rad });
  }
  return _mergeBoxesByMat3D(parts);
}

function _buildKitPulleyGantryTemplate3d() {
  // Authentic Kyocera overhead KIT pulley gantry (GFF-000N alu pipe cage, GFK-910 pulleys,
  // GFW-424 green cable, GFW-441 linear slider, AIRTAC SC40-700 cylinder, Placon GFC-027 overhead bridge,
  // translucent PVC safety wrap + red/yellow NGUY HIEM sign; 2.26 m clear headroom > 2.12 m AGV!)
  const aluMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.36, metalness: 0.68 });
  const darkMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.48, metalness: 0.42 });
  const cylMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.28, metalness: 0.78 });
  const cableMat = new THREE.MeshStandardMaterial({ color: 0x16a34a, roughness: 0.42, metalness: 0.12 });
  const mintMat = new THREE.MeshStandardMaterial({ color: 0x6ee7b7, roughness: 0.45, metalness: 0.10 });
  const placonMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.38, metalness: 0.06 });
  const signRedMat = new THREE.MeshStandardMaterial({ color: 0xdc2626, roughness: 0.45, metalness: 0.02 });
  const signYelMat = new THREE.MeshStandardMaterial({ color: 0xfacc15, roughness: 0.48, metalness: 0.02 });
  const pvcMat = new THREE.MeshStandardMaterial({ color: 0xe0f2fe, roughness: 0.25, metalness: 0.05, transparent: true, opacity: 0.16, depthWrite: false });
  const boxes = [];
  const hTower = 2.66;
  const hx = 0.25;
  const zIn = 0.45, zOut = 0.89, zMid = (zIn + zOut) * 0.5;
  const zSpan = zOut - zIn;
  // 1) Twin vertical aluminum pipe lifter towers (South +Z and North -Z, 0.90 m clear > 0.86 m vehicle aisle, aligned flush with KIT rail ±0.646 m!)
  for (const s of [-1, 1]) {
    const zi = s * zIn, zo = s * zOut, zm = s * zMid;
    for (const sx of [-hx, hx]) {
      for (const zz of [zi, zo]) {
        boxes.push({ mat: darkMat, sx: 0.068, sy: 0.016, sz: 0.068, x: sx, y: 0.008, z: zz });
        boxes.push({ mat: aluMat, sx: 0.028, sy: hTower, sz: 0.028, x: sx, y: hTower * 0.5, z: zz });
      }
      for (const hy of [0.14, 1.28, 2.26, hTower - 0.02]) {
        boxes.push({ mat: aluMat, sx: 0.024, sy: 0.024, sz: zSpan, x: sx, y: hy, z: zm });
      }
    }
    for (const hy of [0.14, 1.28, 2.26, hTower - 0.02]) {
      boxes.push({ mat: aluMat, sx: hx * 2 + 0.02, sy: 0.024, sz: 0.024, x: 0, y: hy, z: zo });
      if (hy !== 1.28) boxes.push({ mat: aluMat, sx: hx * 2 + 0.02, sy: 0.024, sz: 0.024, x: 0, y: hy, z: zi });
    }
    // Vertical linear guide rails (GFW-441) + pneumatic cylinder (AIRTAC SC40-700) on outer tower face
    for (const lx of [-0.15, 0.15]) {
      boxes.push({ mat: cylMat, sx: 0.018, sy: 2.24, sz: 0.018, x: lx, y: 1.38, z: zo - s * 0.02 });
    }
    boxes.push({ mat: cylMat, sx: 0.044, sy: 0.90, sz: 0.044, x: 0, y: 0.78, z: zo - s * 0.03 });
    boxes.push({ mat: darkMat, sx: 0.056, sy: 0.04, sz: 0.056, x: 0, y: 0.34, z: zo - s * 0.03 });
    boxes.push({ mat: darkMat, sx: 0.056, sy: 0.04, sz: 0.056, x: 0, y: 1.24, z: zo - s * 0.03 });
    // Top pulley sheaves (GFK-910) + green pulley cables (GFW-424)
    for (const px of [-0.12, 0.12]) {
      boxes.push({ mat: darkMat, sx: 0.032, sy: 0.088, sz: 0.088, x: px, y: hTower - 0.08, z: zm });
      boxes.push({ mat: darkMat, sx: 0.032, sy: 0.088, sz: 0.088, x: px, y: hTower - 0.08, z: zo - s * 0.03 });
      boxes.push({ mat: cableMat, sx: 0.011, sy: 1.32, sz: 0.011, x: px, y: 1.94, z: zm });
      boxes.push({ mat: cableMat, sx: 0.011, sy: 1.85, sz: 0.011, x: px, y: 1.66, z: zo - s * 0.01 });
      boxes.push({ mat: cableMat, sx: 0.011, sy: 0.011, sz: zSpan * 0.48, x: px, y: hTower - 0.035, z: (zm + zo) * 0.5 });
    }
    // Clear translucent PVC safety wrap + red/yellow NGUY HIEM warning plaque (matching factory video)
    boxes.push({ mat: pvcMat, sx: hx * 1.92, sy: 2.38, sz: 0.008, x: 0, y: 1.34, z: zo + s * 0.016 });
    boxes.push({ mat: signRedMat, sx: 0.22, sy: 0.055, sz: 0.012, x: 0, y: 1.72, z: zo + s * 0.024 });
    boxes.push({ mat: signYelMat, sx: 0.22, sy: 0.135, sz: 0.012, x: 0, y: 1.62, z: zo + s * 0.024 });
  }
  // 2) Overhead Placon roller bridge spanning across vehicle corridor at y = 2.28 m (clear above 2.12 m AGV!)
  for (const sx of [-hx, hx]) {
    boxes.push({ mat: aluMat, sx: 0.032, sy: 0.048, sz: zOut * 2, x: sx, y: 2.285, z: 0 });
    boxes.push({ mat: mintMat, sx: 0.016, sy: 0.095, sz: zIn * 2 + 0.06, x: sx + (sx > 0 ? 0.022 : -0.022), y: 2.31, z: 0 });
  }
  for (const tx of [-0.14, 0.14]) {
    boxes.push({ mat: placonMat, sx: 0.046, sy: 0.028, sz: zMid * 2 + 0.36, x: tx, y: 2.305, z: 0 });
  }
  for (let rz = -0.39; rz <= 0.40; rz += 0.26) {
    boxes.push({ mat: aluMat, sx: hx * 2, sy: 0.020, sz: 0.020, x: 0, y: 2.268, z: rz });
  }
  // Overhead guide cable linking top pulleys across corridor
  for (const px of [-0.12, 0.12]) {
    boxes.push({ mat: cableMat, sx: 0.010, sy: 0.010, sz: zMid * 2, x: px, y: hTower - 0.04, z: 0 });
  }
  return _mergeBoxesByMat3D(boxes);
}

function _build3DStationsAndHighlights(geo) {
  // Procedural lean-pipe rear multi-tier rack templates (1T / 2T / 3T sloped 12 deg toward operator -Z, matching Detail layout 矢視図A)
  const rearMats = {
    pipe: new THREE.MeshStandardMaterial({ color: 0xcfd6df, roughness: 0.38, metalness: 0.65 }),
    rail: new THREE.MeshStandardMaterial({ color: 0xbcc5d0, roughness: 0.34, metalness: 0.72 }),
    foot: new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.45, metalness: 0.60 }),
    deck: new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.62, metalness: 0.15 }),
    auxTrim: new THREE.MeshStandardMaterial({ color: 0xf59e0b, roughness: 0.42, metalness: 0.18 }),
  };
  const specMats = {
    yellow: new THREE.MeshStandardMaterial({ color: 0xfacc15, roughness: 0.45 }),
    body: new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.48 }),
    teal: new THREE.MeshStandardMaterial({ color: 0x0f4c5c, roughness: 0.55 }),
    screen: new THREE.MeshStandardMaterial({ color: 0x0284c7, emissive: 0x0369a1, emissiveIntensity: 0.35, roughness: 0.3 }),
  };

  // ALL 80/80 K-stations (1:1 real factory: 0.86 m aisle -> flush STD + Workbench -> open 600 mm operator escape corridor -> side-column Giá Ori + Giá AGV)
  stationList3d.length = 0;
  for (const k of Object.keys(stationByCode)) delete stationByCode[k];
  instStdRack = createInstancedAsset(templates3d['std_rack.glb'], 80, true);
  instWorkbench = createInstancedAsset(templates3d['workbench_3tier.glb'], 80, true);
  instGiaOri = createInstancedAsset(templates3d['gia_ori_rack.glb'], 80, false);
  instRear1T = createInstancedAsset(_buildRearRackTemplate3d(1, 0.84, 0.56, false, rearMats), 80, false);
  instRear2T = createInstancedAsset(_buildRearRackTemplate3d(2, 0.84, 0.56, false, rearMats), 80, false);
  instRear3T = createInstancedAsset(_buildRearRackTemplate3d(3, 0.84, 0.56, false, rearMats), 80, false);
  instAuxRack = createInstancedAsset(_buildRearTier3UpgradeTemplate3d(0.84, 0.56, rearMats), 40, false);
  instWoodBridge = createInstancedAsset(_buildWoodTransferBridgeTemplate3d(rearMats), 80, false);
  instKitBridge = createInstancedAsset(_buildKitBridgeTemplate3d(rearMats), 80, false);
  instKitStub = createInstancedAsset(_buildKitBridgeTemplate3d(rearMats), 20, false);
  instKitGantry = createInstancedAsset(_buildKitPulleyGantryTemplate3d(), 10, false);
  instOperator = createInstancedAsset(templates3d['operator.glb'], 80, false);

  const stdPadGeo = new THREE.BoxGeometry(1.68, 0.02, 0.84);
  const stationHitGeo = new THREE.BoxGeometry(1.94, 0.72, 2.14);
  const stationHitMat = new THREE.MeshBasicMaterial({ transparent: true, opacity: 0, depthWrite: false, colorWrite: false });
  const agvBayGeo = new THREE.PlaneGeometry(0.84, 0.56);
  agvBayGeo.rotateX(-Math.PI / 2);
  const agvBayMat = new THREE.MeshStandardMaterial({ color: 0xf59e0b, roughness: 0.80, transparent: true, opacity: 0.45 });

  // Glowing 3D selection outline wrapping the entire clicked K bay (0.43 -> 2.57 m: flush STD/Workbench -> 600 mm operator walkway -> side Giá Ori/AGV)
  selectedStationHighlight3d = new THREE.Group();
  const selBorderGeo = new THREE.EdgesGeometry(new THREE.BoxGeometry(1.92, 0.06, 2.14));
  const selBorderMat = new THREE.LineBasicMaterial({ color: 0x0284c7 });
  const selBorderLine = new THREE.LineSegments(selBorderGeo, selBorderMat);
  selBorderLine.position.y = 0.03;
  const selTintGeo = new THREE.PlaneGeometry(1.92, 2.14);
  selTintGeo.rotateX(-Math.PI / 2);
  const selTintMat = new THREE.MeshBasicMaterial({ color: 0x0ea5e9, transparent: true, opacity: 0.14, depthWrite: false });
  const selTintMesh = new THREE.Mesh(selTintGeo, selTintMat);
  selTintMesh.position.y = 0.008;
  selectedStationHighlight3d.add(selTintMesh, selBorderLine);
  selectedStationHighlight3d.visible = false;
  scene.add(selectedStationHighlight3d);

  // Glowing 3D box frame + floating beacon cone pinpointing the exact physical box slot of the selected SKU
  selectedSkuHighlight3d = new THREE.Group();
  const skuFrameGeo = new THREE.EdgesGeometry(new THREE.BoxGeometry(1, 1, 1));
  const skuFrameMat = new THREE.LineBasicMaterial({ color: 0x06b6d4 });
  const skuFrameLine = new THREE.LineSegments(skuFrameGeo, skuFrameMat);
  const skuGlowGeo = new THREE.BoxGeometry(1, 1, 1);
  const skuGlowMat = new THREE.MeshBasicMaterial({ color: 0x22d3ee, transparent: true, opacity: 0.24, depthWrite: false });
  const skuGlowMesh = new THREE.Mesh(skuGlowGeo, skuGlowMat);
  const skuBeaconGeo = new THREE.ConeGeometry(0.11, 0.26, 4);
  skuBeaconGeo.rotateX(Math.PI);
  const skuBeaconMat = new THREE.MeshBasicMaterial({ color: 0x06b6d4 });
  const skuBeaconMesh = new THREE.Mesh(skuBeaconGeo, skuBeaconMat);
  skuBeaconMesh.position.y = 0.62;
  selectedSkuHighlight3d.add(skuGlowMesh, skuFrameLine, skuBeaconMesh);
  selectedSkuHighlight3d.userData = { glow: skuGlowMesh, frame: skuFrameLine, beacon: skuBeaconMesh };
  selectedSkuHighlight3d.visible = false;
  scene.add(selectedSkuHighlight3d);

  const skuPinEl = document.createElement('div');
  skuPinEl.className = 'lbl-3d is-sku-pin';
  skuPinEl.style.display = 'none';
  labels3dLayer.appendChild(skuPinEl);
  selectedSkuPin3d = { el: skuPinEl, pos: new THREE.Vector3(), active: false, lastText: '', w: 0, h: 0, dimsDirty: true, lastSlotIdx: 0 };

  const lineByUnit = {};
  for (const ln of (geo.lines || [])) lineByUnit[ln.unit] = ln;

  geo.stations.forEach((st, idx) => {
    const isSouth = st.std_num <= 10;
    const dir = isSouth ? 1 : -1;
    const stdSide = st.std_side || (st.std_num === 10 ? 'E' : 'W');
    const isEastStd = stdSide === 'E';
    const specEquip = st.special_equip || '';
    const compactGia = (specEquip === 'k17_press_chk' || specEquip === 'k19_unit_clean');
    const skipBridge = (specEquip === 'k7_clean_glue' || specEquip === 'k20_final_chk');
    const lnInfo = lineByUnit[st.unit];
    // BOTH Workbench (0.85 m deep -> 0.430..1.280 m) AND STD rack (0.46 x 0.82 m -> 0.430..1.250 m) sit DEAD FLUSH at |z - cz| = 0.43 m!
    const stdX = compactGia ? (st.x - 0.38) : (isEastStd ? (st.x + 0.70) : (st.x - 0.70));
    const stdZ = st.z + dir * 0.840;
    const zRack = stdZ;
    const stdYaw = isSouth ? Math.PI : 0;
    const oriLongYaw = isSouth ? (Math.PI * 0.5) : (-Math.PI * 0.5);
    const wbX = isEastStd ? (st.x - 0.48) : (st.x + 0.48);
    const wbZ = st.z + dir * 0.855;
    const wbYaw = isSouth ? 0 : Math.PI;
    // Perpendicular side-storage column aligned with STD between adjacent operators (leaving >= 0.60 m open escape corridor behind every operator!):
    //   - Inner side rack (Giá Ori, matte-black 2T flat, 0.84 x 0.56 m): z = st.z + dir * 1.62 (|z - cz| = 1.34 -> 1.90 m)
    //   - Outer side rack (Giá AGV, open-pipe 3T, 0.84 x 0.56 m):        z = st.z + dir * 2.26 (|z - cz| = 1.98 -> 2.54 m)
    // Center side-storage column symmetrically between adjacent operators (pitch 1.95 m, wbX = st.x ± 0.48 -> midpoint st.x ∓ 0.50):
    // leaves 0.56 m left + 0.55 m right = 1.11 m symmetric open clearance (>= 600 mm escape aisle) with 0 shoulder clipping!
    const rawSideX = compactGia ? (st.x - 0.22) : (isEastStd ? (st.x + 0.50) : (st.x - 0.50));
    const oriX = !lnInfo
      ? rawSideX
      : Math.max(lnInfo.x + 0.46, Math.min(lnInfo.x + lnInfo.length - 0.46, rawSideX));
    const oriZ = st.z + dir * 1.62;
    const agvRackX = oriX;
    const agvRackZ = st.z + dir * 2.26;
    const giaX = oriX;
    const giaZ = oriZ;
    const giaYaw = wbYaw;
    const giaStepX = oriX;
    const rearLeftX = oriX;
    const rearRightX = agvRackX;
    const rearX = oriX;
    const rearZ = agvRackZ;
    const rearTiers = st.rear_tiers || 2;
    const hasAuxRack = false;
    const auxX = oriX;
    const auxZ = agvRackZ;
    const agvX = agvRackX;
    const agvZ = agvRackZ;
    // Operator stands at wbX, |z - cz| = 1.60 facing -dir toward workbench; strip [wbX - 0.32, wbX + 0.32], |z - cz| = 1.28 -> 2.60 m is 100% OPEN!
    const opX = wbX;
    const opZ = st.z + dir * 1.60;
    const opYaw = isSouth ? Math.PI : 0;

    const stKey = `${st.unit}|${st.std}`;
    const stRec = {
      ...st, rackZ: zRack, stKey, idx, isSouth, dir, stdSide, specEquip, compactGia, skipBridge,
      stdX, stdZ, stdYaw, oriLongYaw, wbX, wbZ, wbYaw,
      oriX, oriZ, agvRackX, agvRackZ,
      giaX, giaZ, giaYaw, giaStepX,
      rearX, rearLeftX, rearRightX, rearZ, rearTiers,
      hasAuxRack, auxX, auxZ, agvX, agvZ, opX, opZ, opYaw,
      hasCtu: (st.ctu_cnt || 0) > 0 || (st.ctu_b || 0) > 0,
      hasAgv: (st.agv_cnt || 0) > 0 || (st.agv_b || 0) > 0,
      hasAmm: (st.amm_cnt || 0) > 0 || (st.amm_b || 0) > 0,
    };
    stationByKey[stKey] = stRec;
    stationList3d.push(stRec);
    if (st.st_code !== undefined) stationByCode[st.st_code] = stRec;

    const lGrp = lineGroups3d[st.unit] || scene;
    const padMat = new THREE.MeshStandardMaterial({ color: heatColorHex(st.tot_b), roughness: 0.55 });
    const pad = new THREE.Mesh(stdPadGeo, padMat);
    pad.position.set(st.x, 0.066, st.z + dir * 0.855);
    pad.userData.stKey = stKey;
    lGrp.add(pad);
    // Full-bay invisible 3D hitbox covering flush STD/Workbench (0.43) -> 600 mm operator walkway -> side Giá Ori/AGV (2.57)
    const hitBox = new THREE.Mesh(stationHitGeo, stationHitMat);
    hitBox.position.set(st.x, 0.40, st.z + dir * 1.505);
    hitBox.userData.stKey = stKey;
    lGrp.add(hitBox);
    stationMeshes3d[stKey] = { mesh: pad, mat: padMat, hitBox, st: stRec, rackZ: zRack };
    stationPickList3d.push(hitBox);

    if (stRec.hasAgv && !skipBridge) {
      const bay = new THREE.Mesh(agvBayGeo, agvBayMat);
      bay.position.set(agvRackX, 0.072, agvRackZ);
      if (compactGia) bay.scale.set(0.88, 1, 1);
      lGrp.add(bay);
    }
    if (specEquip) {
      _addFuserSpecialProp3d(specEquip, stRec, specMats, lGrp);
    }
  });
  _commitStationsForActiveUnits();
}

function _commitStationsForActiveUnits() {
  if (!instStdRack || !instWorkbench) return;
  let sIdx = 0, r1Idx = 0, r2Idx = 0, r3Idx = 0;
  for (let i = 0; i < stationList3d.length; i++) {
    const st = stationList3d[i];
    if (!activeUnitsSet3d.has(st.unit)) continue;
    instStdRack.setAt(sIdx, st.stdX, 0.08, st.stdZ, st.stdYaw);
    instWorkbench.setAt(sIdx, st.wbX, 0.08, st.wbZ, st.wbYaw);
    instOperator.setAt(sIdx, st.opX, 0.08, st.opZ, st.opYaw);
    sIdx++;
    if (!st.skipBridge) {
      const sxPair = st.compactGia ? 0.88 : 1.0;
      // Side-storage column aligned between adjacent operators (Photo 1 L-stepped improved rack + Photo 5 3T AGV rack):
      //   - Inner side rack Giá cải tiến / Giá Ori (L-stepped: tall 2T on STD side [-fx..0], low 1T step on operator side [0..+fx]): |z - cz| = 1.62 m
      //   - Outer side rack Giá AGV (open-pipe 3T, 0.84 x 0.56 m):                                                               |z - cz| = 2.26 m
      const giaStepYaw = st.stdSide === 'E' ? Math.PI : 0;
      instRear2T.setAt(r2Idx++, st.oriX, 0.08, st.oriZ, giaStepYaw, sxPair, 1.0, 1.0);
      instRear3T.setAt(r3Idx++, st.agvRackX, 0.08, st.agvRackZ, st.wbYaw, sxPair, 1.0, 1.0);
    }
  }
  instStdRack.commit(sIdx);
  instWorkbench.commit(sIdx);
  instOperator.commit(sIdx);
  instGiaOri.commit(0);
  instRear1T.commit(r1Idx);
  instRear2T.commit(r2Idx);
  instRear3T.commit(r3Idx);
  auxRackBaseCount = 0;
  instAuxRack.commit(0);
}

function _build3DKitBridgesAndGantries(geo) {
  // Build 72 continuous inter-station KIT roller bridges + 72 unobstructed wooden WIP transfer bridges + 8 overhead KIT pulley gantries
  for (const k of Object.keys(kitFlowByUnit)) delete kitFlowByUnit[k];
  for (const k of Object.keys(kitGantryByUnit)) delete kitGantryByUnit[k];
  woodBridgeSpecs.length = 0;
  for (const ln of geo.lines) {
    const unitSts = stationList3d.filter(s => s.unit === ln.unit).sort((a, b) => a.std_num - b.std_num);
    kitFlowByUnit[ln.unit] = unitSts;
    for (const sideSts of [unitSts.slice(0, 10), unitSts.slice(10, 20)]) {
      const sortedX = sideSts.slice().sort((a, b) => a.wbX - b.wbX);
      for (let bi = 0; bi < sortedX.length - 1; bi++) {
        const a = sortedX[bi], b = sortedX[bi + 1];
        const x0 = a.wbX + 0.45, x1 = b.wbX - 0.45;
        const span = Math.max(0.18, x1 - x0);
        const midX = (x0 + x1) * 0.5;
        // Flush with workbench_3tier.glb Tier 3 Placon rail (t3_z = -0.209 -> |z - cz| = 0.855 - 0.209 = 0.646 m)
        const kitZ = a.wbZ - a.dir * 0.209;
        // Unobstructed wooden WIP transfer bridge across EMPTY STD gap (|z - cz| = 1.055 m, y = 1.18 m, depth = 0.34 m)
        const woodZ = a.wbZ + a.dir * 0.20;
        woodBridgeSpecs.push({ unit: ln.unit, midX, span, kitZ, woodZ, yaw: a.wbYaw, fromX: a.wbX, toX: b.wbX, dir: a.dir });
      }
    }
    const bxW = ln.x - 0.32;
    const bxE = ln.x + ln.length + 0.32;
    const zS = ln.z + 0.646;
    const zN = ln.z - 0.646;
    kitGantryByUnit[ln.unit] = { bxW, bxE, lnZ: ln.z, zS, zN, unitSts };
  }
  _commitBridgesForActiveUnits();
}

function _commitBridgesForActiveUnits() {
  if (!instKitBridge || !instKitStub || !instKitGantry || !instWoodBridge) return;
  let kitBrIdx = 0, woodBrIdx = 0, kitStubIdx = 0, kitGanIdx = 0;
  for (let i = 0; i < woodBridgeSpecs.length; i++) {
    const sp = woodBridgeSpecs[i];
    if (!activeUnitsSet3d.has(sp.unit)) continue;
    instKitBridge.setAt(kitBrIdx++, sp.midX, 1.328, sp.kitZ, sp.yaw, sp.span, 1.0, 1.0);
    instWoodBridge.setAt(woodBrIdx++, sp.midX, 1.18, sp.woodZ, sp.yaw, sp.span, 1.0, 1.0);
  }
  for (const [uName, gInfo] of Object.entries(kitGantryByUnit)) {
    if (!activeUnitsSet3d.has(uName)) continue;
    instKitGantry.setAt(kitGanIdx++, gInfo.bxW, 0.06, gInfo.lnZ, 0);
    instKitGantry.setAt(kitGanIdx++, gInfo.bxE, 0.06, gInfo.lnZ, 0);
    const unitSts = gInfo.unitSts || [];
    const k1 = unitSts[0], k10 = unitSts[9], k11 = unitSts[10], k20 = unitSts[19];
    const addStub = (xA, xB, zR, yawR) => {
      const x0 = Math.min(xA, xB), x1 = Math.max(xA, xB);
      if (x1 - x0 > 0.02) instKitStub.setAt(kitStubIdx++, (x0 + x1) * 0.5, 1.328, zR, yawR, x1 - x0, 1.0, 1.0);
    };
    if (k10) addStub(k10.wbX + 0.45, gInfo.bxE - 0.24, gInfo.zS, k10.wbYaw);
    if (k11) addStub(k11.wbX + 0.45, gInfo.bxE - 0.24, gInfo.zN, k11.wbYaw);
    if (k20) addStub(gInfo.bxW + 0.24, k20.wbX - 0.45, gInfo.zN, k20.wbYaw);
    if (k1) addStub(gInfo.bxW + 0.24, k1.wbX - 0.45, gInfo.zS, k1.wbYaw);
  }
  instKitBridge.commit(kitBrIdx);
  instWoodBridge.commit(woodBrIdx);
  instKitStub.commit(kitStubIdx);
  instKitGantry.commit(kitGanIdx);
}

function applyLineScope3D(activeUnits, fuserOnly, rackPolicy = null) {
  const list = Array.isArray(activeUnits) && activeUnits.length ? activeUnits : ['FUSER', 'CONVEYING ASSY', 'DLP', 'IMAGE'];
  activeUnitsSet3d = new Set(list);
  isFuserOnlyMode = Boolean(fuserOnly || (list.length === 1 && list[0] === 'FUSER'));
  if (rackPolicy) currentRackPolicy3d = rackPolicy;
  for (const [u, grp] of Object.entries(lineGroups3d)) {
    grp.visible = activeUnitsSet3d.has(u);
  }
  for (const rec of Object.values(stationMeshes3d)) {
    const vis = activeUnitsSet3d.has(rec.st.unit);
    if (rec.hitBox) rec.hitBox.visible = vis;
    if (!vis) rec.mesh.visible = false;
  }
  if (tracks4LineGroup3d) tracks4LineGroup3d.visible = !isFuserOnlyMode;
  if (tracksFuserGroup3d) tracksFuserGroup3d.visible = isFuserOnlyMode;
  _commitStationsForActiveUnits();
  _commitBridgesForActiveUnits();
  map2dBgDirty = true;
  need3dRender = true;
}

function _build3DFourLinesAndStations(geo) {
  _build3DLineFloorAndCarts(geo);
  _build3DStationsAndHighlights(geo);
  _build3DKitBridgesAndGantries(geo);
}

function _init3DInstancedPoolsAndTracks(geo) {
  poolOriFull = createInstancedAsset(templates3d['oricon_box.glb'], 320, false);
  poolOriRack = createInstancedAsset(_buildLiteOriconTemplate3d(), 640, false);
  // Distinct two-tone emerald-green lid Oricon template for INBOUND boxes (Cổng nhập kho -> VirtualEnter) vs sky-blue OUTBOUND boxes!
  const oriInTpl = templates3d['oricon_box.glb'].clone();
  const inLidMat = new THREE.MeshStandardMaterial({ color: 0x22c55e, roughness: 0.40, metalness: 0.08 });
  const inLidDarkMat = new THREE.MeshStandardMaterial({ color: 0x15803d, roughness: 0.45, metalness: 0.08 });
  oriInTpl.traverse(obj => {
    if (obj.isMesh && obj.material) {
      const mn = obj.material.name || '';
      if (mn === 'oricon_sky_dark') obj.material = inLidDarkMat;
      else if (/oricon_sky|lid|blue/i.test(mn)) obj.material = inLidMat;
    }
  });
  poolOriIn = createInstancedAsset(oriInTpl, 120, false);
  poolOriEmpty = createInstancedAsset(templates3d['oricon_empty_box.glb'], 200, false);
  poolAgvBlue = createInstancedAsset(templates3d['agv_blue_box.glb'], 440, false);
  poolGreenTote = createInstancedAsset(_buildGreenToteTemplate3d(), 180, false);
  poolCarton = createInstancedAsset(templates3d['non_oricon_carton.glb'], 240, false);
  poolCellcon = createInstancedAsset(templates3d['cellcon_box.glb'], 240, false);
  poolKitTray = createInstancedAsset(_buildKitTrayTemplate3d(), 100, false);
  poolKitCradle = createInstancedAsset(_buildKitCradleTemplate3d(), 20, false);
  poolKitCw = createInstancedAsset(_buildKitCwTemplate3d(), 20, false);
  poolWipUnit = createInstancedAsset(_buildWipUnitTemplate3d(), 84, false);

  // Pool of 3 crisp projected STD alert pills for 3D view (collision-free with leader lines)
  for (let i = 0; i < 3; i++) {
    const el = document.createElement('div');
    el.className = 'lbl-3d is-alert';
    el.style.display = 'none';
    const rec = { el, pos: new THREE.Vector3(), active: false, stKey: '', lastText: '', lastCls: 'lbl-3d is-alert', isCrit: false, isSelected: false, w: 0, h: 0, dimsDirty: true, lastSlotIdx: 0 };
    el.addEventListener('click', ev => {
      ev.stopPropagation();
      if (rec.stKey) openStationPop(rec.stKey, null, null, false);
    });
    labels3dLayer.appendChild(el);
    alertLabels3d.push(rec);
  }

  // Track polylines: shared warehouse tracks stay always visible; workshop loops split into 4-Line (X=82m) vs 1-Line FUSER (X=59.2m)
  tracks4LineGroup3d = new THREE.Group();
  scene.add(tracks4LineGroup3d);
  tracksFuserGroup3d = new THREE.Group();
  tracksFuserGroup3d.visible = false;
  scene.add(tracksFuserGroup3d);
  const wsTrackKeys = new Set(['upper_through_out', 'lower_through_out', 'shared_trunk_ret']);
  // Projector-visible painted floor guideway ribbons & directional chevrons (stays crisp in Clean View for live demos!)
  const gwTriShape = new THREE.Shape();
  gwTriShape.moveTo(0, 0.36); gwTriShape.lineTo(0.28, -0.24); gwTriShape.lineTo(-0.28, -0.24); gwTriShape.closePath();
  const gwTriGeo = new THREE.ShapeGeometry(gwTriShape);
  const gwMatCache = {};
  const getGwMat = (col, op) => {
    const k = `${col}_${op}`;
    if (!gwMatCache[k]) gwMatCache[k] = new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: op, depthWrite: false });
    return gwMatCache[k];
  };
  const addTrackLineTo = (parentGrp, tk, pts) => {
    const isRet = tk.endsWith('_ret');
    const isAcr = tk.startsWith('acr_');
    const isAcrLane = isAcr && tk.includes('_lane_');
    const isCtuDep = tk.startsWith('ctu_depot_');
    const isAgvDep = tk.startsWith('agv_depot_');
    const isAmmDep = tk.startsWith('amm_depot_');
    const isAmmSort = tk === 'amm_sorter_bypass';
    const isDepEn = (isCtuDep || isAgvDep || isAmmDep) && tk.endsWith('_en');
    const isDepEx = (isCtuDep || isAgvDep || isAmmDep) && tk.endsWith('_ex');
    const verts = pts.map(p => new THREE.Vector3(p[0], (isAcr || isCtuDep || isAgvDep || isAmmDep || isAmmSort) ? 0.05 : 0.06, p[1]));
    const lg = new THREE.BufferGeometry().setFromPoints(verts);
    const col = isAcr
      ? (isAcrLane ? 0x475569 : 0x0f172a)
      : (isDepEx ? 0x0d9488
        : (isCtuDep ? (isDepEn ? 0x0284c7 : 0x38bdf8)
          : (isAgvDep ? (isDepEn ? 0xd97706 : 0xf59e0b)
            : (isAmmDep ? (isDepEn ? 0x16a34a : 0x4ade80)
              : (isAmmSort ? 0x16a34a
                : (isRet ? 0xc2410c : 0x1e293b))))));
    const lm = new THREE.LineBasicMaterial({ color: col });
    parentGrp.add(new THREE.Line(lg, lm));

    // Add high-contrast painted floor guideway ribbon + flow chevrons on main workshop & warehouse routes
    if (!isAcr && !isCtuDep && !isAgvDep && !isAmmDep && !isAmmSort && pts.length >= 2) {
      const isAgvBranch = tk.startsWith('agv_');
      const isAmmBranch = tk.startsWith('amm_');
      const ribCol = isRet ? 0xea580c : (isAgvBranch ? 0xd97706 : (isAmmBranch ? 0x16a34a : 0x0284c7));
      const ribW = (tk === 'upper_through_out' || tk === 'lower_through_out' || tk === 'shared_trunk_ret') ? 0.30 : 0.24;
      const ribOp = isRet ? 0.42 : 0.38;
      const ribMat = getGwMat(ribCol, ribOp);
      const arrMat = getGwMat(isRet ? 0xc2410c : (isAgvBranch ? 0xb45309 : (isAmmBranch ? 0x15803d : 0x0369a1)), 0.85);
      let accDist = 4.0;
      const arrStep = 14.0;
      for (let i = 0; i < pts.length - 1; i++) {
        const x0 = pts[i][0], z0 = pts[i][1], x1 = pts[i + 1][0], z1 = pts[i + 1][1];
        const dx = x1 - x0, dz = z1 - z0;
        const len = Math.hypot(dx, dz);
        if (len < 0.15) continue;
        const m = new THREE.Mesh(new THREE.PlaneGeometry(len + ribW * 0.4, ribW), ribMat);
        m.rotation.x = -Math.PI * 0.5;
        m.rotation.z = -Math.atan2(dz, dx);
        m.position.set((x0 + x1) * 0.5, 0.044, (z0 + z1) * 0.5);
        parentGrp.add(m);
        const hRad = Math.atan2(dx, -dz);
        let dCur = accDist;
        while (dCur < len - 1.2) {
          const f = dCur / len;
          const ax = x0 + dx * f, az = z0 + dz * f;
          const am = new THREE.Mesh(gwTriGeo, arrMat);
          am.rotation.x = -Math.PI * 0.5;
          am.rotation.z = -hRad;
          am.position.set(ax, 0.050, az);
          parentGrp.add(am);
          dCur += arrStep;
        }
        accDist = Math.max(2.0, dCur - len);
      }
    }
  };
  for (const [tk, pts] of Object.entries(geo.tracks)) {
    addTrackLineTo(wsTrackKeys.has(tk) ? tracks4LineGroup3d : scene, tk, pts);
  }
  // 1-Line FUSER shifted East return track (Photo 2: turns South at X=59.2 m right behind FUSER + floor ribbon & arrows)
  const fuserTracks = geo.tracks_fuser_only || {};
  for (const tk of ['upper_through_out', 'shared_trunk_ret']) {
    if (fuserTracks[tk]) addTrackLineTo(tracksFuserGroup3d, tk, fuserTracks[tk]);
  }
  (() => {
    // Crisp painted floor ribbon & directional arrows on the shifted X=59.2 m turnaround (Photo 2)
    const addFStrip = (x0, z0, x1, z1, width, color, op = 0.55) => {
      const len = Math.hypot(x1 - x0, z1 - z0);
      if (len < 0.05) return;
      const m = new THREE.Mesh(
        new THREE.PlaneGeometry(len, width),
        new THREE.MeshBasicMaterial({ color, transparent: true, opacity: op, depthWrite: false })
      );
      m.rotation.x = -Math.PI * 0.5;
      m.rotation.z = -Math.atan2(z1 - z0, x1 - x0);
      m.position.set((x0 + x1) * 0.5, 0.048, (z0 + z1) * 0.5);
      tracksFuserGroup3d.add(m);
    };
    const fTri = new THREE.Shape();
    fTri.moveTo(0, 0.42); fTri.lineTo(0.32, -0.28); fTri.lineTo(-0.32, -0.28); fTri.closePath();
    const fTriGeo = new THREE.ShapeGeometry(fTri);
    const addFArrow = (x, z, headingRad, color) => {
      const m = new THREE.Mesh(fTriGeo, new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.92, depthWrite: false }));
      m.rotation.x = -Math.PI * 0.5;
      m.rotation.z = -headingRad;
      m.position.set(x, 0.054, z);
      tracksFuserGroup3d.add(m);
    };
    addFStrip(57.5, -12.5, 59.2, -12.5, 0.36, 0x0284c7, 0.52);
    addFStrip(59.2, -12.5, 59.2, 1.5, 0.42, 0xea580c, 0.60);
    addFStrip(59.2, 1.5, 28.0, 1.5, 0.36, 0xea580c, 0.50);
    for (const az of [-9.5, -5.5, -1.5]) addFArrow(59.2, az, Math.PI, 0xc2410c);
    for (const ax of [52.0, 42.0, 32.0]) addFArrow(ax, 1.5, -Math.PI * 0.5, 0xc2410c);
  })();

  // Crisp 3D painted floor guideway ribbons, parking bay pads, and 1-way directional chevrons for CTU & AGV FIFO depots
  (() => {
    const depGrp = new THREE.Group();
    const addStrip = (x0, z0, x1, z1, width, color, opacity, y = 0.043) => {
      const dx = x1 - x0, dz = z1 - z0;
      const len = Math.hypot(dx, dz);
      if (len < 0.05) return;
      const m = new THREE.Mesh(
        new THREE.PlaneGeometry(len, width),
        new THREE.MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false }),
      );
      m.rotation.x = -Math.PI * 0.5;
      m.rotation.z = -Math.atan2(dz, dx);
      m.position.set((x0 + x1) * 0.5, y, (z0 + z1) * 0.5);
      depGrp.add(m);
    };
    const triShape = new THREE.Shape();
    triShape.moveTo(0, 0.34);
    triShape.lineTo(0.26, -0.24);
    triShape.lineTo(-0.26, -0.24);
    triShape.closePath();
    const triGeo = new THREE.ShapeGeometry(triShape);
    const addArrow = (x, z, headingRad, color, y = 0.048) => {
      // headingRad: 0 = North (-Z), PI = South (+Z), +PI/2 = East (+X), -PI/2 = West (-X)
      const m = new THREE.Mesh(triGeo, new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.90, depthWrite: false }));
      m.rotation.x = -Math.PI * 0.5;
      m.rotation.z = -headingRad;
      m.position.set(x, y, z);
      depGrp.add(m);
    };
    const bayGeo = new THREE.PlaneGeometry(1.26, 1.08);
    const ctuBayMat = new THREE.MeshBasicMaterial({ color: 0xe0f2fe, transparent: true, opacity: 0.72, depthWrite: false });
    const ctuFrontMat = new THREE.MeshBasicMaterial({ color: 0xbae6fd, transparent: true, opacity: 0.82, depthWrite: false });
    const agvBayMat = new THREE.MeshBasicMaterial({ color: 0xfef3c7, transparent: true, opacity: 0.72, depthWrite: false });
    const agvFrontMat = new THREE.MeshBasicMaterial({ color: 0xfde68a, transparent: true, opacity: 0.85, depthWrite: false });

    // CTU FIFO Depot (9 East->West lanes x 4 bays): Entry Spine X=-36.75 (South), Exit Spine X=-45.55 (North)
    addStrip(-36.75, 4.50, -36.75, 20.80, 0.30, 0x0284c7, 0.62);
    addStrip(-45.55, 20.80, -45.55, 4.50, 0.30, 0x0d9488, 0.62);
    for (const az of [5.45, 9.10, 14.50, 19.00]) addArrow(-36.75, az, Math.PI, 0x0369a1);
    for (const az of [5.45, 9.10, 14.50, 19.00]) addArrow(-45.55, az, 0, 0x0f766e);
    for (let r = 0; r < CTU_DEPOT_ROWS_JS; r++) {
      const lz = CTU_DEPOT_ZS_JS[r];
      addStrip(-36.75, lz, -45.55, lz, 0.12, 0x38bdf8, 0.50, 0.042);
      for (let p = 0; p < CTU_DEPOT_COLS_JS; p++) {
        const pad = new THREE.Mesh(bayGeo, p === 0 ? ctuFrontMat : ctuBayMat);
        pad.rotation.x = -Math.PI * 0.5;
        pad.position.set(CTU_DEPOT_BAY_XS_JS[p], 0.039, lz);
        depGrp.add(pad);
      }
      if (r % 2 === 0) addArrow(-41.15, lz, -Math.PI * 0.5, 0x0284c7);
    }

    // AGV FIFO Depot (6 West->East lanes x 5 bays): Entry Spine X=-19.00 (North), Exit Spine X=-8.00 (South)
    addStrip(-19.00, -6.00, -19.00, -17.50, 0.30, 0xd97706, 0.62);
    addStrip(-8.00, -17.50, -8.00, -5.80, 0.30, 0x0d9488, 0.62);
    for (const az of [-7.05, -10.85, -14.65]) addArrow(-19.00, az, 0, 0xb45309);
    for (const az of [-7.05, -10.85, -14.65]) addArrow(-8.00, az, Math.PI, 0x0f766e);
    for (let r = 0; r < AGV_DEPOT_ROWS_JS; r++) {
      const lz = AGV_DEPOT_ZS_JS[r];
      addStrip(-19.00, lz, -8.00, lz, 0.12, 0xf59e0b, 0.50, 0.042);
      for (let p = 0; p < AGV_DEPOT_COLS_JS; p++) {
        const pad = new THREE.Mesh(bayGeo, p === 0 ? agvFrontMat : agvBayMat);
        pad.rotation.x = -Math.PI * 0.5;
        pad.position.set(AGV_DEPOT_BAY_XS_JS[p], 0.039, lz);
        depGrp.add(pad);
      }
      if (r % 2 === 0) addArrow(-13.50, lz, Math.PI * 0.5, 0xd97706);
    }

    // AMM FIFO Depot (1 North->South lane x 4 bays): Entry X=-47.55 (South from WH_RET_EV_15), Exit South->West to Charge A
    const ammBayGeo = new THREE.PlaneGeometry(1.16, 1.32);
    const ammBayMat = new THREE.MeshBasicMaterial({ color: 0xdcfce7, transparent: true, opacity: 0.78, depthWrite: false });
    const ammFrontMat = new THREE.MeshBasicMaterial({ color: 0x86efac, transparent: true, opacity: 0.88, depthWrite: false });
    addStrip(AMM_DEPOT_X_JS, 4.50, AMM_DEPOT_X_JS, 8.20, 0.28, 0x16a34a, 0.62);
    addStrip(AMM_DEPOT_X_JS, 8.20, AMM_DEPOT_X_JS, 15.50, 0.14, 0x4ade80, 0.56, 0.042);
    addStrip(AMM_DEPOT_X_JS, 15.50, -49.50, 15.50, 0.28, 0x0d9488, 0.62);
    addStrip(-49.50, 15.50, -49.50, 17.60, 0.28, 0x0d9488, 0.58);
    addArrow(AMM_DEPOT_X_JS, 5.45, Math.PI, 0x15803d);
    addArrow(AMM_DEPOT_X_JS, 7.30, Math.PI, 0x15803d);
    addArrow(AMM_DEPOT_X_JS, 10.90, Math.PI, 0x16a34a);
    addArrow(AMM_DEPOT_X_JS, 14.55, Math.PI, 0x0f766e);
    addArrow(-48.52, 15.50, -Math.PI * 0.5, 0x0f766e);
    for (let p = 0; p < AMM_DEPOT_COLS_JS; p++) {
      const pad = new THREE.Mesh(ammBayGeo, p === 0 ? ammFrontMat : ammBayMat);
      pad.rotation.x = -Math.PI * 0.5;
      pad.position.set(AMM_DEPOT_X_JS, 0.039, AMM_DEPOT_BAY_ZS_JS[p]);
      depGrp.add(pad);
    }
    // Off-track AMM empty-Cellcon sorting pocket beside orange P/S sorter (空CELL-C分類位置 + Baffa)
    addStrip(-27.0, 4.50, -27.0, 2.35, 0.22, 0x16a34a, 0.52);
    addStrip(-27.0, 2.35, -29.0, 2.35, 0.22, 0x16a34a, 0.52);
    addStrip(-29.0, 2.35, -29.0, 4.50, 0.22, 0x0d9488, 0.52);
    addArrow(-28.0, 2.35, -Math.PI * 0.5, 0x15803d);

    scene.add(depGrp);
  })();

  vehicleLayer = new THREE.Group();
  scene.add(vehicleLayer);
  beamLayer3d = new THREE.Group();
  scene.add(beamLayer3d);
  beamPool3d.length = 0;
  for (let i = 0; i < BEAM_POOL_SIZE; i++) {
    const arr = new Float32Array(BEAM_SEG_PTS * 3);
    const geoB = new THREE.BufferGeometry();
    const posAttr = new THREE.BufferAttribute(arr, 3);
    posAttr.setUsage(THREE.DynamicDrawUsage);
    geoB.setAttribute('position', posAttr);
    const matB = new THREE.LineBasicMaterial({ color: 0xf59e0b, transparent: true, opacity: 0.65 });
    const lineB = new THREE.Line(geoB, matB);
    lineB.visible = false;
    lineB.frustumCulled = false;
    beamLayer3d.add(lineB);
    beamPool3d.push({ line: lineB, posAttr, arr, mat: matB });
  }
}

function _bind3DPointerAndResizeHandlers() {
  // 1:1 Floor Measurement group & plane (y = 0.09 m) + click/drag handler
  measureGroup3d = new THREE.Group();
  scene.add(measureGroup3d);
  measureFloorPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -0.09);
  _measHitVec = new THREE.Vector3();

  let downX = 0, downY = 0, lastHoverMs = 0;
  renderer.domElement.addEventListener('pointerdown', ev => {
    downX = ev.clientX; downY = ev.clientY;
    if (measureMode !== 'off' && ev.button === 0) {
      const pt = raycastFloor3D(ev.clientX, ev.clientY);
      if (pt) {
        const startPt = measureMode === 'len' ? snapToLastLenEndpoint(pt[0], pt[1]) : pt;
        measureDragging3d = true;
        measureDraft = { id: Date.now(), kind: measureMode, x1: startPt[0], z1: startPt[1], x2: pt[0], z2: pt[1] };
        updateMeasureHint();
        rebuildMeasure3D();
        renderer.render(scene, camera);
      }
    }
  });
  renderer.domElement.addEventListener('pointermove', ev => {
    if (measureDragging3d && measureDraft) {
      const pt = raycastFloor3D(ev.clientX, ev.clientY);
      if (pt) {
        measureDraft.x2 = pt[0];
        measureDraft.z2 = pt[1];
        updateMeasureHint();
        rebuildMeasure3D();
        renderer.render(scene, camera);
      }
      return;
    }
    if (cleanViewMode || measureMode !== 'off' || ev.buttons !== 0 || !_raycaster || !_ptrNdc) return;
    const nowH = performance.now();
    if (nowH - lastHoverMs < 70) return;
    lastHoverMs = nowH;
    const rect = renderer.domElement.getBoundingClientRect();
    _ptrNdc.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
    _ptrNdc.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
    _raycaster.setFromCamera(_ptrNdc, camera);
    const isHit = _raycaster.intersectObjects(mateconPickList3d, false).length > 0
      || _raycaster.intersectObjects(stationPickList3d, false).length > 0;
    renderer.domElement.style.cursor = isHit ? 'pointer' : '';
  });
  renderer.domElement.addEventListener('pointerup', ev => {
    if (measureDragging3d && measureDraft) {
      measureDragging3d = false;
      const pt = raycastFloor3D(ev.clientX, ev.clientY);
      if (pt) { measureDraft.x2 = pt[0]; measureDraft.z2 = pt[1]; }
      const dx = Math.abs(measureDraft.x2 - measureDraft.x1);
      const dz = Math.abs(measureDraft.z2 - measureDraft.z1);
      if ((measureDraft.kind === 'len' && Math.hypot(dx, dz) >= 0.25) || (measureDraft.kind === 'area' && dx >= 0.25 && dz >= 0.25)) {
        measureItems.push(measureDraft);
      }
      measureDraft = null;
      updateMeasureHint();
      rebuildMeasure3D();
      renderer.render(scene, camera);
      return;
    }
    if (cleanViewMode || measureMode !== 'off') return;
    if (Math.hypot(ev.clientX - downX, ev.clientY - downY) > 5) return;
    if (!_raycaster || !_ptrNdc) return;
    const rect = renderer.domElement.getBoundingClientRect();
    _ptrNdc.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
    _ptrNdc.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
    _raycaster.setFromCamera(_ptrNdc, camera);
    const mcHits = _raycaster.intersectObjects(mateconPickList3d, false);
    if (mcHits.length > 0 && mcHits[0].object.userData.mateconId) {
      openMateconInspector(mcHits[0].object.userData.mateconId);
      return;
    }
    const hits = _raycaster.intersectObjects(stationPickList3d, false);
    if (hits.length > 0 && hits[0].object.userData.stKey) {
      openStationPop(hits[0].object.userData.stKey, null, null, false);
    }
  });

  if (typeof ResizeObserver !== 'undefined') {
    new ResizeObserver(() => { resizeAll(); renderFrame(true); }).observe(view3d);
  }
}

function init3D() {
  try {
    _init3DRendererLightsAndTemplates();
    const geo = DES_TRACES.geometry;
    const wh = geo.warehouse || {};
    _build3DFloorWallAndZones(geo, wh);
    const { arrowGeo, evInArrowMat } = _build3DAmsWarehouse(wh);
    _build3DCellconHanCSystems(wh, arrowGeo, evInArrowMat);
    _build3DFourLinesAndStations(geo);
    _init3DInstancedPoolsAndTracks(geo);
    _bind3DPointerAndResizeHandlers();
    setCameraPreset('overview');
    threeOk = true;
  } catch (err) {
    threeOk = false;
    document.getElementById('webgl-fallback').hidden = false;
    document.getElementById('hud-activity').textContent = tUI().webglErrHud;
  }
}
