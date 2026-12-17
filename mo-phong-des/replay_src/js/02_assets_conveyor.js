// Minimal binary glTF 2.0 loader reusing the exact convention from assets-3d/preview.html
function parseGLB(src) {
  let bytes;
  if (src instanceof Uint8Array) {
    bytes = src;
  } else {
    const binStr = atob(src);
    bytes = new Uint8Array(binStr.length);
    for (let i = 0; i < binStr.length; i++) bytes[i] = binStr.charCodeAt(i);
  }
  const dv = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  if (dv.getUint32(0, true) !== 0x46546C67) throw new Error('Invalid GLB header');
  const jLen = dv.getUint32(12, true);
  const gltf = JSON.parse(new TextDecoder().decode(bytes.subarray(20, 20 + jLen)));
  const bOff = 20 + jLen + 8;
  const bin = bytes.buffer.slice(bytes.byteOffset + bOff, bytes.byteOffset + bytes.byteLength);

  const materials = (gltf.materials || []).map(m => {
    const pbr = m.pbrMetallicRoughness || {};
    const c = pbr.baseColorFactor || [0.8, 0.8, 0.8, 1];
    const mat = new THREE.MeshStandardMaterial({
      name: m.name || '',
      color: new THREE.Color().setRGB(c[0], c[1], c[2]),
      metalness: pbr.metallicFactor ?? 0.2,
      roughness: pbr.roughnessFactor ?? 0.5,
    });
    if (m.emissiveFactor) {
      mat.emissive = new THREE.Color().setRGB(m.emissiveFactor[0], m.emissiveFactor[1], m.emissiveFactor[2]);
    }
    return mat;
  });

  function readAccessor(idx) {
    const acc = gltf.accessors[idx];
    const bv = gltf.bufferViews[acc.bufferView];
    const off = (bv.byteOffset || 0) + (acc.byteOffset || 0);
    const comps = acc.type === 'VEC3' ? 3 : acc.type === 'VEC2' ? 2 : 1;
    if (acc.componentType === 5126) return new Float32Array(bin, off, acc.count * comps);
    if (acc.componentType === 5125) return new Uint32Array(bin, off, acc.count * comps);
    if (acc.componentType === 5123) return new Uint16Array(bin, off, acc.count * comps);
    throw new Error('Unsupported componentType ' + acc.componentType);
  }

  const objects = (gltf.nodes || []).map(n => {
    const grp = new THREE.Group();
    grp.name = n.name || '';
    if (n.translation) grp.position.set(n.translation[0], n.translation[1], n.translation[2]);
    if (n.rotation) grp.quaternion.set(n.rotation[0], n.rotation[1], n.rotation[2], n.rotation[3]);
    if (n.mesh !== undefined) {
      for (const pr of gltf.meshes[n.mesh].primitives) {
        const geom = new THREE.BufferGeometry();
        geom.setAttribute('position', new THREE.BufferAttribute(readAccessor(pr.attributes.POSITION), 3));
        if (pr.attributes.NORMAL !== undefined) {
          geom.setAttribute('normal', new THREE.BufferAttribute(readAccessor(pr.attributes.NORMAL), 3));
        } else {
          geom.computeVertexNormals();
        }
        geom.setIndex(new THREE.BufferAttribute(readAccessor(pr.indices), 1));
        const mesh = new THREE.Mesh(geom, materials[pr.material]);
        grp.add(mesh);
      }
    }
    return grp;
  });
  (gltf.nodes || []).forEach((n, i) => {
    for (const ci of (n.children || [])) objects[i].add(objects[ci]);
  });
  const root = new THREE.Group();
  for (const ni of gltf.scenes[0].nodes) root.add(objects[ni]);
  return root;
}

let currentVisIdx = null;
const convRouteCache = {}; // kindStr -> { pts, cum, total }

function ensureConvRoutes() {
  if (Object.keys(convRouteCache).length > 0) return convRouteCache;
  const routes = (DES_TRACES && DES_TRACES.geometry && DES_TRACES.geometry.warehouse && DES_TRACES.geometry.warehouse.conv_routes) || {};
  for (const [k, pts] of Object.entries(routes)) {
    const cum = [0];
    let tot = 0;
    for (let i = 1; i < pts.length; i++) {
      tot += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
      cum.push(tot);
    }
    convRouteCache[k] = { pts, cum, total: Math.max(0.01, tot) };
  }
  return convRouteCache;
}

function sampleConvPolyline(routeObj, distM) {
  const pts = routeObj.pts;
  const cum = routeObj.cum;
  const n = pts.length;
  if (n === 1) return { x: pts[0][0], z: pts[0][1], yaw: 0 };
  const s = Math.max(0, Math.min(routeObj.total, distM));
  for (let i = 1; i < n; i++) {
    if (s <= cum[i] + 1e-6 || i === n - 1) {
      const segL = Math.max(1e-5, cum[i] - cum[i - 1]);
      const r = Math.max(0, Math.min(1, (s - cum[i - 1]) / segL));
      const dx = pts[i][0] - pts[i - 1][0];
      const dz = pts[i][1] - pts[i - 1][1];
      return {
        x: pts[i - 1][0] + dx * r,
        z: pts[i - 1][1] + dz * r,
        // Right-angle pop-up roller transfers on AMS conveyor never rotate Oricon boxes:
        // long 530 mm side stays strictly East-West (yaw = 0) across main belt, U-turns, OriconGate1, Pt1 CTU exit, NG exit & Pt32!
        yaw: 0,
      };
    }
  }
  return { x: pts[n - 1][0], z: pts[n - 1][1], yaw: 0 };
}

function buildVisualIndex(sc) {
  const convRaw = (sc.conv_items || []).slice().sort((a, b) => a[1] - b[1]);
  const vRaw = (sc.v_swaps || []).slice().sort((a, b) => a[1] - b[1]);
  const opRaw = (sc.op_swaps || []).slice().sort((a, b) => a[1] - b[1]);
  const vBySt = Array.from({ length: 80 }, () => []);
  const opBySt = Array.from({ length: 80 }, () => []);
  for (const r of vRaw) { if (r[3] >= 0 && r[3] < 80) vBySt[r[3]].push(r); }
  for (const r of opRaw) { if (r[2] >= 0 && r[2] < 80) opBySt[r[2]].push(r); }
  return { convRaw, vRaw, opRaw, vBySt, opBySt };
}

function lowerBoundIdx(arr, col, val) {
  let lo = 0, hi = arr.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (arr[mid][col] < val) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

const CONV_OUT_KINDS = new Set([0, 1, 5, 6, 7]);
const CONV_IN_KINDS = new Set([2, 3, 8, 9]);
const CONV_LOOP_LEN = 86.6; // North(1.6) + East(41.7) + South(1.6) + West(41.7)

function convLoopArcU(x, z) {
  // Strict 1-way CLOCKWISE arc coordinate u in [0..86.6]:
  //   West belt (x<=-63.2):    South->North [0..41.7]
  //   North U-turn (z<=-20.5): West->East   [41.7..43.3]
  //   East belt (x>=-63.2):    North->South [43.3..85.0]
  //   South U-turn (z>=+20.5): East->West   [85.0..86.6]
  if (x < -64.45 || x > -61.95) return -1;
  if (z <= -20.5) return 41.7 + Math.max(0, Math.min(1.6, x - (-64.0)));
  if (z >= 20.5) return 85.0 + Math.max(0, Math.min(1.6, (-62.4) - x));
  if (x <= -63.2) return Math.max(0, Math.min(41.7, 20.85 - z));
  return 43.3 + Math.max(0, Math.min(41.7, z - (-20.85)));
}

function precomputeConveyorTrajs(convRaw, routes) {
  // Deterministic forward-time 1-way CLOCKWISE roller conveyor simulator (dt = 1.0 s + event-driven idle jumps):
  //   - Single constant physical roller speed vBelt = 0.68 m/s (~41 m/min; step 0.68 m < 0.74 m pitch -> zero tunneling)
  //   - Strict 1-way FIFO non-overtaking & >= 0.74 m separation (Euclidean + clockwise arc u, including 90 deg corners)
  //   - Event-driven fast-forward whenever all active boxes are stationary -> < 40 ms even on 5-day init0 surge!
  //   - Strictly monotonic ds/dt >= 0 by construction -> ZERO backward jumps for both Outbound & Inbound!
  const n = convRaw.length;
  const trajs = new Array(n).fill(null);
  if (!n) return trajs;

  const dt = 1.0;
  const vBelt = 0.68;
  const pitchM = 0.74;
  const pt32PitchM = 0.68;

  const order = Array.from({ length: n }, (_, i) => i);
  order.sort((a, b) => (convRaw[a][1] - convRaw[b][1]) || (a - b));

  let nextPtr = 0;
  // Group pending spawns by route kind (only 6 discrete spawn points) so each tick checks at most 1 head box per kind
  // instead of O(pending * active) redundant checks during heavy Day-1 init=0 surges!
  const pendingByKind = new Map();
  let pendingTotal = 0;
  const active = [];
  let t = convRaw[order[0]][1] * 0.1;

  function blockedBy(px, pz, pu, isEmpty, minSep, ignoreObj, hint) {
    const minSep2 = minSep * minSep;
    if (hint && hint.alive && hint !== ignoreObj && hint.isEmpty === isEmpty) {
      const dx = hint.x - px, dz = hint.z - pz;
      if (dx > -minSep && dx < minSep && dz > -minSep && dz < minSep && (dx * dx + dz * dz) < minSep2) return hint;
      if (pu >= 0 && hint.u >= 0) {
        let gap = hint.u - pu;
        if (gap < -CONV_LOOP_LEN * 0.5) gap += CONV_LOOP_LEN;
        else if (gap > CONV_LOOP_LEN * 0.5) gap -= CONV_LOOP_LEN;
        if (gap >= -0.05 && gap < minSep) return hint;
      }
    }
    for (let j = 0; j < active.length; j++) {
      const o = active[j];
      if (o === ignoreObj || o === hint || o.isEmpty !== isEmpty) continue;
      const dx = o.x - px;
      const dz = o.z - pz;
      if (dx > -minSep && dx < minSep && dz > -minSep && dz < minSep && (dx * dx + dz * dz) < minSep2) return o;
      if (pu >= 0 && o.u >= 0) {
        let gap = o.u - pu;
        if (gap < -CONV_LOOP_LEN * 0.5) gap += CONV_LOOP_LEN;
        else if (gap > CONV_LOOP_LEN * 0.5) gap -= CONV_LOOP_LEN;
        if (gap >= -0.05 && gap < minSep) return o;
      }
    }
    return null;
  }

  function nextEventTime(curT) {
    let nxt = Infinity;
    if (nextPtr < n) {
      const nt = convRaw[order[nextPtr]][1] * 0.1;
      if (nt > curT + 1e-5 && nt < nxt) nxt = nt;
    }
    for (let i = 0; i < active.length; i++) {
      if (active[i].tEnd > curT + 1e-5 && active[i].tEnd < nxt) nxt = active[i].tEnd;
    }
    for (const pq of pendingByKind.values()) {
      for (let i = pq.head; i < pq.arr.length; i++) {
        const te = pq.arr[i].tEnd;
        if (te > curT + 1e-5 && te < nxt) nxt = te;
      }
    }
    return nxt < Infinity ? nxt : (curT + dt);
  }

  let tickId = 0;
  while (nextPtr < n || pendingTotal > 0 || active.length > 0) {
    tickId++;
    if (active.length === 0 && pendingTotal === 0) {
      t = convRaw[order[nextPtr]][1] * 0.1;
    }
    while (nextPtr < n && convRaw[order[nextPtr]][1] * 0.1 <= t + 1e-6) {
      const idx = order[nextPtr++];
      const it = convRaw[idx];
      const rt = routes[String(it[0])];
      if (!rt) continue;
      const t0 = it[1] * 0.1;
      const tEnd = it[3] * 0.1;
      if (tEnd <= t0 + 0.05) continue;
      const p0 = sampleConvPolyline(rt, 0);
      const isEmpty = it[0] === 4;
      const kKey = it[0];
      let pq = pendingByKind.get(kKey);
      if (!pq) { pq = { arr: [], head: 0, blocker: null }; pendingByKind.set(kKey, pq); }
      pq.arr.push({
        idx, kind: kKey, rt, t0, tEnd,
        sM: 0, x: p0.x, z: p0.z,
        u: isEmpty ? -1 : convLoopArcU(p0.x, p0.z),
        isEmpty,
        minSep: isEmpty ? pt32PitchM : pitchM,
        speed: isEmpty ? (rt.total / Math.max(0.5, (it[2] - it[1]) * 0.1)) : vBelt,
        lastV: -1,
        kf: null,
        alive: true,
        movedTick: -1,
        blocker: null,
      });
      pendingTotal++;
    }

    // Remove completed boxes before spawning/advancing so freed slots open immediately
    for (let i = active.length - 1; i >= 0; i--) {
      const b = active[i];
      if (t >= b.tEnd - 1e-6) {
        if (b.kf[b.kf.length - 2] < b.tEnd - 1e-4) b.kf.push(b.tEnd, b.sM);
        trajs[b.idx] = b.kf;
        b.alive = false;
        active.splice(i, 1);
      }
    }

    // Release pending spur spawns: at most 1 box per discrete spawn point per tick (with O(1) blocker fast-path)
    let anySpawned = false;
    if (pendingTotal > 0) {
      for (const pq of pendingByKind.values()) {
        while (pq.head < pq.arr.length && t >= pq.arr[pq.head].tEnd - 1e-6) {
          pq.head++;
          pendingTotal--;
        }
        if (pq.head < pq.arr.length) {
          const b = pq.arr[pq.head];
          const blk = blockedBy(b.x, b.z, b.u, b.isEmpty, b.minSep, null, pq.blocker);
          pq.blocker = blk;
          if (!blk) {
            b.kf = [t, 0];
            active.push(b);
            pq.blocker = b;
            pq.head++;
            pendingTotal--;
            anySpawned = true;
          }
        }
        if (pq.head > 64 && pq.head * 2 >= pq.arr.length) {
          pq.arr = pq.arr.slice(pq.head);
          pq.head = 0;
        }
      }
    }

    if (active.length === 0) {
      if (pendingTotal > 0) { t = nextEventTime(t); continue; }
      continue;
    }

    // Advance lead boxes first (smallest remaining distance to destination) so queues drain smoothly forward
    if (active.length > 1) active.sort((a, b) => (a.rt.total - a.sM) - (b.rt.total - b.sM));
    let anyMoved = false;
    for (let i = 0; i < active.length; i++) {
      const b = active[i];
      const rem = b.rt.total - b.sM;
      if (rem <= 1e-5) {
        if (b.lastV !== 0) {
          if (b.kf[b.kf.length - 2] < t - 1e-4) b.kf.push(t, b.sM);
          b.lastV = 0;
        }
        continue;
      }
      // O(1) fast-skip when previous blocker is still alive and didn't move this tick!
      if (b.blocker && b.blocker.alive && b.blocker.movedTick !== tickId && b.lastV === 0) {
        continue;
      }
      const maxStep = Math.min(rem, b.speed * dt);
      let step = 0;
      let nx = 0, nz = 0, nu = -1;
      let lastBlk = null;
      for (let mi = 0; mi < 3; mi++) {
        const tryStep = mi === 0 ? maxStep : (mi === 1 ? maxStep * 0.5 : maxStep * 0.25);
        const cp = sampleConvPolyline(b.rt, b.sM + tryStep);
        const cu = b.isEmpty ? -1 : convLoopArcU(cp.x, cp.z);
        const blk = blockedBy(cp.x, cp.z, cu, b.isEmpty, b.minSep, b, b.blocker);
        if (!blk) {
          step = tryStep;
          nx = cp.x; nz = cp.z; nu = cu;
          lastBlk = null;
          break;
        }
        lastBlk = blk;
      }
      b.blocker = lastBlk;
      const actualV = step / dt;
      if (Math.abs(actualV - b.lastV) > 0.02) {
        if (b.kf[b.kf.length - 2] < t - 1e-4) b.kf.push(t, b.sM);
        b.lastV = actualV;
      }
      if (step > 1e-5) {
        b.sM += step;
        b.x = nx;
        b.z = nz;
        b.u = nu;
        b.movedTick = tickId;
        anyMoved = true;
      }
    }
    t = (anyMoved || anySpawned) ? (t + dt) : nextEventTime(t);
  }
  return trajs;
}

function sampleTrajS(kf, t) {
  const m = kf.length >> 1;
  if (m === 0) return -1;
  if (t < kf[0] - 1e-6 || t >= kf[(m - 1) * 2]) return -1;
  let lo = 0, hi = m - 1;
  while (lo + 1 < hi) {
    const mid = (lo + hi) >> 1;
    if (kf[mid * 2] <= t) lo = mid;
    else hi = mid;
  }
  const t0 = kf[lo * 2], s0 = kf[lo * 2 + 1];
  const t1 = kf[hi * 2], s1 = kf[hi * 2 + 1];
  const f = t1 > t0 + 1e-6 ? Math.max(0, Math.min(1, (t - t0) / (t1 - t0))) : 0;
  return s0 + (s1 - s0) * f;
}

function evalConveyorState(visIdx, t) {
  const res = { boxes: [], gateScanning: false, outCount: 0, inCount: 0, pt32Count: 0 };
  if (!visIdx || !visIdx.convRaw.length) return res;
  const routes = ensureConvRoutes();
  if (!visIdx.convTrajs) {
    visIdx.convTrajs = precomputeConveyorTrajs(visIdx.convRaw, routes);
  }
  const tDs = t * 10;
  const items = visIdx.convRaw;
  const trajs = visIdx.convTrajs;
  const startI = lowerBoundIdx(items, 1, tDs - 18000);
  for (let i = startI; i < items.length; i++) {
    const it = items[i];
    if (it[1] > tDs) break;
    if (it[3] <= tDs) continue;
    const k = it[0];
    const isEmpty = k === 4;
    const isIn = CONV_IN_KINDS.has(k);
    if (CONV_OUT_KINDS.has(k)) res.outCount++;
    else if (isIn) res.inCount++;
    else if (isEmpty) res.pt32Count++;

    const kf = trajs[i];
    if (!kf) continue;
    const sM = sampleTrajS(kf, t);
    if (sM < 0) continue;
    const rt = routes[String(k)];
    if (!rt) continue;
    const p = sampleConvPolyline(rt, sM);
    if (isIn && Math.abs(p.x - (-59.6)) < 1.15 && Math.abs(p.z - (-5.5)) < 0.8) {
      res.gateScanning = true;
    }
    res.boxes.push({
      x: p.x,
      y: isEmpty ? 0.80 : 0.86,
      z: p.z,
      yaw: p.yaw,
      kind: k,
      isEmpty,
      rt,
      sM,
      id: `${k}_${it[1]}_${it[4]}`,
    });
  }
  return res;
}

function evalStationEmptyFlags(visIdx, stCode, tDs) {
  let ctuEmp = false, agvEmp = false, ammEmp = false;
  if (!visIdx) return { ctuEmp, agvEmp, ammEmp };
  const ops = visIdx.opBySt[stCode];
  const vsw = visIdx.vBySt[stCode];
  if (!ops || !ops.length) return { ctuEmp, agvEmp, ammEmp };
  const lastOp = [-1, -1, -1];
  const endOp = lowerBoundIdx(ops, 1, tDs + 0.1);
  for (let i = endOp - 1; i >= 0 && (lastOp[0] < 0 || lastOp[1] < 0 || lastOp[2] < 0); i--) {
    const m = ops[i][0];
    if (lastOp[m] < 0) lastOp[m] = ops[i][1];
  }
  const lastPick = [-1, -1, -1];
  if (vsw && vsw.length) {
    const endV = lowerBoundIdx(vsw, 1, tDs + 0.1);
    for (let i = endV - 1; i >= 0 && (lastPick[0] < 0 || lastPick[1] < 0 || lastPick[2] < 0); i--) {
      const k = vsw[i][0];
      const tMid = (vsw[i][1] + vsw[i][2]) * 0.5;
      if (k === 0 && lastPick[0] < 0 && tDs >= tMid) lastPick[0] = vsw[i][1];
      else if (k === 2 && lastPick[1] < 0 && tDs >= tMid) lastPick[1] = vsw[i][1];
      else if (k === 3 && lastPick[2] < 0 && tDs >= tMid) lastPick[2] = vsw[i][1];
    }
  }
  ctuEmp = lastOp[0] >= 0 && lastOp[0] > lastPick[0];
  agvEmp = lastOp[1] >= 0 && lastOp[1] > lastPick[1];
  ammEmp = lastOp[2] >= 0 && lastOp[2] > lastPick[2];
  return { ctuEmp, agvEmp, ammEmp };
}

