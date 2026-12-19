// ---------------------------------------------------------------------------
// 2D Top-Down Canvas (True 1:1 Total layout.2 + 4 real .svg sprites + 80 STD heatmap)
// ---------------------------------------------------------------------------
const canvas2d = document.getElementById('canvas-2d');
const ctx2d = canvas2d.getContext('2d');
const map2dBgCanvas = document.createElement('canvas');
const ctx2dBg = map2dBgCanvas.getContext('2d');
let map2dBgDirty = true;
let map2dState = { cw: 300, ch: 240, dpr: 1, s: 1 };
let view2dBox = { minX: -99.5, maxX: 86, minZ: -27.5, maxZ: 27.5 };
let hitVehicles2d = [];
let hitStations2d = [];

function worldTo2d(wx, wz, cw, ch) {
  const pad = 16;
  const sx = (cw - 2 * pad) / (view2dBox.maxX - view2dBox.minX);
  const sz = (ch - 2 * pad) / (view2dBox.maxZ - view2dBox.minZ);
  const s = Math.min(sx, sz);
  const ox = (cw - (view2dBox.maxX - view2dBox.minX) * s) / 2 - view2dBox.minX * s;
  const oy = (ch - (view2dBox.maxZ - view2dBox.minZ) * s) / 2 - view2dBox.minZ * s;
  return [wx * s + ox, wz * s + oy, s];
}

function canvas2dToWorld(px, py, cw, ch) {
  const pad = 16;
  const sx = (cw - 2 * pad) / (view2dBox.maxX - view2dBox.minX);
  const sz = (ch - 2 * pad) / (view2dBox.maxZ - view2dBox.minZ);
  const s = Math.min(sx, sz);
  const ox = (cw - (view2dBox.maxX - view2dBox.minX) * s) / 2 - view2dBox.minX * s;
  const oy = (ch - (view2dBox.maxZ - view2dBox.minZ) * s) / 2 - view2dBox.minZ * s;
  return [snapMeter((px - ox) / s), snapMeter((py - oy) / s)];
}

function drawMeasurements2D(cw, ch) {
  const all = measureDraft ? measureItems.concat([measureDraft]) : measureItems;
  if (!all.length) return;
  const drawPill = (cx, cy, txt, bg, fg, border) => {
    ctx2d.font = '700 10.5px ui-monospace, Consolas, monospace';
    const tw = ctx2d.measureText(txt).width + 12;
    const th = 18;
    const rx = Math.max(4, Math.min(cw - tw - 4, cx - tw * 0.5));
    const ry = Math.max(4, Math.min(ch - th - 4, cy - th * 0.5));
    ctx2d.fillStyle = bg;
    ctx2d.strokeStyle = border;
    ctx2d.lineWidth = 1.2;
    ctx2d.fillRect(rx, ry, tw, th);
    ctx2d.strokeRect(rx, ry, tw, th);
    ctx2d.fillStyle = fg;
    ctx2d.textAlign = 'center';
    ctx2d.textBaseline = 'middle';
    ctx2d.fillText(txt, rx + tw * 0.5, ry + th * 0.5 + 0.5);
  };
  ctx2d.save();
  for (const m of all) {
    const [p1x, p1y] = worldTo2d(m.x1, m.z1, cw, ch);
    const [p2x, p2y] = worldTo2d(m.x2, m.z2, cw, ch);
    const dx = Math.abs(m.x2 - m.x1), dz = Math.abs(m.z2 - m.z1);
    if (m.kind === 'len') {
      if (Math.hypot(dx, dz) < 0.05) continue;
      if (dx > 0.35 && dz > 0.35) {
        const [cx, cy] = worldTo2d(m.x2, m.z1, cw, ch);
        ctx2d.strokeStyle = 'rgba(249,115,22,0.72)';
        ctx2d.lineWidth = 1.2;
        ctx2d.setLineDash([4, 3]);
        ctx2d.beginPath(); ctx2d.moveTo(p1x, p1y); ctx2d.lineTo(cx, cy); ctx2d.lineTo(p2x, p2y); ctx2d.stroke();
        ctx2d.setLineDash([]);
      }
      ctx2d.strokeStyle = '#ea580c';
      ctx2d.lineWidth = 2.4;
      ctx2d.beginPath(); ctx2d.moveTo(p1x, p1y); ctx2d.lineTo(p2x, p2y); ctx2d.stroke();
      for (const [ex, ey] of [[p1x, p1y], [p2x, p2y]]) {
        ctx2d.fillStyle = '#ea580c';
        ctx2d.strokeStyle = '#ffffff';
        ctx2d.lineWidth = 1.4;
        ctx2d.beginPath(); ctx2d.arc(ex, ey, 4.2, 0, Math.PI * 2); ctx2d.fill(); ctx2d.stroke();
      }
      drawPill((p1x + p2x) * 0.5, (p1y + p2y) * 0.5 - 14, measureLabelText(m), 'rgba(234,88,12,0.95)', '#ffffff', '#ffedd5');
    } else {
      if (dx < 0.1 || dz < 0.1) continue;
      const rx = Math.min(p1x, p2x), ry = Math.min(p1y, p2y);
      const rw = Math.abs(p2x - p1x), rh = Math.abs(p2y - p1y);
      ctx2d.fillStyle = 'rgba(2,132,199,0.22)';
      ctx2d.strokeStyle = '#0284c7';
      ctx2d.lineWidth = 2.0;
      ctx2d.fillRect(rx, ry, rw, rh);
      ctx2d.strokeRect(rx, ry, rw, rh);
      drawPill(rx + rw * 0.5, ry + rh * 0.5, measureLabelText(m), 'rgba(2,132,199,0.95)', '#ffffff', '#e0f2fe');
    }
  }
  const tots2d = computeMeasureTotals();
  if (tots2d.lenCount >= 2 && tots2d.lastLenItem) {
    const ui2d = tUI();
    const [tx, ty] = worldTo2d(tots2d.lastLenItem.x2, tots2d.lastLenItem.z2, cw, ch);
    const sec2d = Math.round(tots2d.totalLenM * (60.0 / 25.0));
    drawPill(tx, ty - 24, ui2d.measFloorTotal(tots2d.lenCount, fmtMeasNum(tots2d.totalLenM), sec2d), 'rgba(6,95,70,0.96)', '#ffffff', '#6ee7b7');
  }
  ctx2d.restore();
}

function rebuild2DBgCache(cw, ch, dpr) {
  const wPx = Math.round(cw * dpr), hPx = Math.round(ch * dpr);
  if (canvas2d.width !== wPx || canvas2d.height !== hPx) {
    canvas2d.width = wPx;
    canvas2d.height = hPx;
  }
  if (map2dBgCanvas.width !== wPx || map2dBgCanvas.height !== hPx) {
    map2dBgCanvas.width = wPx;
    map2dBgCanvas.height = hPx;
  }
  const c = ctx2dBg;
  c.setTransform(dpr, 0, 0, dpr, 0, 0);
  c.fillStyle = '#dde6f0';
  c.fillRect(0, 0, cw, ch);

  const [x0, y0, s] = worldTo2d(-98.5, -25.0, cw, ch);
  map2dState = { cw, ch, dpr, s };
  const [xw] = worldTo2d(0, 0, cw, ch);
  const [x1, y1] = worldTo2d(85, 25.0, cw, ch);
  c.fillStyle = '#e5ebf2';
  c.fillRect(x0, y0, xw - x0, y1 - y0);
  c.fillStyle = '#dbeae3';
  c.fillRect(xw, y0, x1 - xw, y1 - y0);

  c.strokeStyle = 'rgba(100,116,139,0.18)';
  c.lineWidth = 1;
  for (let gx = -95; gx <= 80; gx += 10) {
    const [px] = worldTo2d(gx, 0, cw, ch);
    c.beginPath(); c.moveTo(px, y0); c.lineTo(px, y1); c.stroke();
  }
  for (let gz = -25; gz <= 25; gz += 5) {
    const [, py] = worldTo2d(0, gz, cw, ch);
    c.beginPath(); c.moveTo(x0, py); c.lineTo(x1, py); c.stroke();
  }

  const geo = DES_TRACES.geometry;
  const wh = geo.warehouse || {};

  if (geo.ev_corridor) {
    const ev = geo.ev_corridor;
    const [ex, ey] = worldTo2d(ev.x - ev.w / 2, ev.z - ev.d / 2, cw, ch);
    c.fillStyle = 'rgba(250, 204, 21, 0.72)';
    c.fillRect(ex, ey, ev.w * s, ev.d * s);
    if (!cleanViewMode) {
      const [evCx, evCy] = worldTo2d(ev.x, -7.0, cw, ch);
      c.fillStyle = '#ffffff';
      c.strokeStyle = '#0f172a';
      c.lineWidth = 1.2;
      c.fillRect(evCx - 11, evCy - 7, 22, 14);
      c.strokeRect(evCx - 11, evCy - 7, 22, 14);
      c.fillStyle = '#0f172a';
      c.font = '700 8.8px "Segoe UI", sans-serif';
      c.textAlign = 'center';
      c.fillText('EV', evCx, evCy + 3);
    }
  }

  for (const [zk, z] of Object.entries(geo.zones)) {
    if (zk === 'conveyor_out') continue;
    const [zx, zy] = worldTo2d(z.x - z.w / 2, z.z - z.d / 2, cw, ch);
    c.fillStyle = zk.includes('ams') ? 'rgba(199,210,254,0.45)'
      : zk.includes('agv') ? 'rgba(254,249,195,0.75)'
      : zk.includes('amm') || zk.includes('han_c') ? 'rgba(220,252,231,0.78)'
      : zk === 'ctu_home' ? 'rgba(224,242,254,0.72)'
      : zk === 'cellcon_sorter' ? 'rgba(255,237,213,0.88)'
      : zk === 'empty_bay' ? '#86efac'
      : '#cbd5e1';
    c.strokeStyle = zk === 'empty_bay' ? '#15803d' : '#94a3b8';
    c.lineWidth = zk === 'empty_bay' ? 1.4 : 0.9;
    c.fillRect(zx, zy, z.w * s, z.d * s);
    c.strokeRect(zx, zy, z.w * s, z.d * s);
  }

  // Exact 1:1 Total layout.2 continuous 8-column grey AMS racks with bay dividers & red-X structural pillars
  for (const rk of (wh.ams_racks || [])) {
    const [rx, ry] = worldTo2d(rk.x - rk.w / 2, rk.z - rk.d / 2, cw, ch);
    const rw = rk.w * s, rd = rk.d * s;
    c.fillStyle = '#737b86';
    c.strokeStyle = '#1e293b';
    c.lineWidth = 0.85;
    c.fillRect(rx, ry, rw, rd);
    c.strokeRect(rx, ry, rw, rd);
    // Horizontal bay dividers every ~2.05 m matching blueprint CAD grid
    const nBays = Math.max(1, Math.round(rk.d / 2.05));
    c.strokeStyle = 'rgba(15,23,42,0.42)';
    c.lineWidth = 0.55;
    for (let bi = 1; bi < nBays; bi++) {
      const by = ry + (rd * bi) / nBays;
      c.beginPath(); c.moveTo(rx, by); c.lineTo(rx + rw, by); c.stroke();
    }
  }
  // Structural concrete pillars with crisp red-X cross markers matching Total layout.2
  for (const pl of (wh.ams_pillars || [])) {
    const pw = (pl.w || 0.95) * s, pd = (pl.d || 0.95) * s;
    const [px, py] = worldTo2d(pl.x - (pl.w || 0.95) / 2, pl.z - (pl.d || 0.95) / 2, cw, ch);
    c.fillStyle = '#e2e8f0';
    c.strokeStyle = '#dc2626';
    c.lineWidth = 1.25;
    c.fillRect(px, py, pw, pd);
    c.strokeRect(px, py, pw, pd);
    c.beginPath();
    c.moveTo(px + 1, py + 1); c.lineTo(px + pw - 1, py + pd - 1);
    c.moveTo(px + pw - 1, py + 1); c.lineTo(px + 1, py + pd - 1);
    c.stroke();
  }

  for (const mc of (wh.main_conveyors || [])) {
    const [mx, my] = worldTo2d(mc.x - mc.w / 2, mc.z - mc.d / 2, cw, ch);
    const mw = Math.max(2.6, mc.w * s), mh = mc.d * s;
    c.fillStyle = '#e2e8f0';
    c.strokeStyle = '#334155';
    c.lineWidth = 0.9;
    c.fillRect(mx, my, mw, mh);
    c.strokeRect(mx, my, mw, mh);
    c.strokeStyle = '#64748b';
    c.lineWidth = 0.6;
    for (let ty = my + 3; ty < my + mh - 2; ty += 4.5) {
      c.beginPath(); c.moveTo(mx, ty); c.lineTo(mx + mw, ty); c.stroke();
    }
  }
  // Clockwise 1-way loop arrows on 2D main conveyors (West UP, North RIGHT, East DOWN, South LEFT)
  c.save();
  c.fillStyle = '#0284c7';
  const draw2dTri = (wx, wz, ang, col) => {
    const [tx, ty] = worldTo2d(wx, wz, cw, ch);
    c.save();
    c.translate(tx, ty);
    c.rotate(ang);
    c.fillStyle = col;
    c.beginPath();
    c.moveTo(0, -3.2); c.lineTo(2.4, 2.2); c.lineTo(-2.4, 2.2);
    c.closePath(); c.fill();
    c.restore();
  };
  for (const wz of [-14, -4]) draw2dTri(-64.0, wz, 0, '#0284c7');                 // West belt North half UP
  for (const wz of [8, 16]) draw2dTri(-64.0, wz, 0, '#16a34a');                   // West belt South half UP (Inbound)
  for (const wz of [-15, -1]) draw2dTri(-62.4, wz, Math.PI, '#0284c7');           // East belt North half DOWN (-> Pt1)
  for (const wz of [10, 16]) draw2dTri(-62.4, wz, Math.PI, '#16a34a');            // East belt South half DOWN (Inbound)
  draw2dTri(-63.2, -20.85, Math.PI * 0.5, '#0284c7');                             // North U-turn RIGHT (Outbound)
  draw2dTri(-63.2, 20.85, -Math.PI * 0.5, '#16a34a');                             // South U-turn LEFT (Inbound)
  c.restore();
  for (const fc of (wh.feeder_conveyors || [])) {
    const [fx, fy] = worldTo2d(fc.x - fc.w / 2, fc.z - fc.d / 2, cw, ch);
    const fw = Math.max(2.2, fc.w * s), fh = Math.max(2.2, fc.d * s);
    const isEnterBuf = fc.kind === 'enter_b3' || fc.kind === 'enter_b2';
    c.fillStyle = fc.kind === 'pt1_exit' ? '#86efac' : fc.kind === 'ng_exit' ? '#fca5a5' : (fc.kind === 'inbound_gate' || isEnterBuf) ? '#bae6fd' : '#cbd5e1';
    c.strokeStyle = fc.kind === 'ng_exit' ? '#dc2626' : '#334155';
    c.lineWidth = fc.kind === 'ng_exit' ? 1.1 : 0.85;
    c.fillRect(fx, fy, fw, fh);
    c.strokeRect(fx, fy, fw, fh);
    if (isEnterBuf) {
      c.strokeStyle = '#64748b';
      c.lineWidth = 0.55;
      for (let ty = fy + 3; ty < fy + fh - 2; ty += 4.2) {
        c.beginPath(); c.moveTo(fx, ty); c.lineTo(fx + fw, ty); c.stroke();
      }
    }
  }
  if (wh.plc_cabinet) {
    const pc = wh.plc_cabinet;
    const [px, py] = worldTo2d(pc.x - pc.w / 2, pc.z - pc.d / 2, cw, ch);
    c.fillStyle = '#0284c7';
    c.strokeStyle = '#0f172a';
    c.lineWidth = 0.9;
    c.fillRect(px, py, Math.max(4, pc.w * s), Math.max(3, pc.d * s));
    c.strokeRect(px, py, Math.max(4, pc.w * s), Math.max(3, pc.d * s));
  }
  if (wh.qr_opcenter_gate) {
    const qr = wh.qr_opcenter_gate;
    const [qx, qy] = worldTo2d(qr.x - qr.w / 2, qr.z - qr.d / 2, cw, ch);
    c.fillStyle = '#06b6d4';
    c.strokeStyle = '#0f172a';
    c.lineWidth = 0.9;
    c.fillRect(qx, qy, Math.max(4, qr.w * s), Math.max(2.6, qr.d * s));
    c.strokeRect(qx, qy, Math.max(4, qr.w * s), Math.max(2.6, qr.d * s));
  }
  if (Array.isArray(wh.matecon_pcs) && wh.matecon_pcs.length) {
    const mcX0 = Math.min(...wh.matecon_pcs.map(m => m.x - m.w * 0.5)) - 0.02;
    const mcX1 = Math.max(...wh.matecon_pcs.map(m => m.x + m.w * 0.5)) + 0.02;
    const mcZ0 = wh.matecon_pcs[0].z - wh.matecon_pcs[0].d * 0.5;
    const mcZ1 = wh.matecon_pcs[0].z + wh.matecon_pcs[0].d * 0.5;
    const [dx0, dy0] = worldTo2d(mcX0, mcZ0, cw, ch);
    const [dx1, dy1] = worldTo2d(mcX1, mcZ1, cw, ch);
    c.fillStyle = '#f8d7d2';
    c.strokeStyle = '#64748b';
    c.lineWidth = 1.0;
    c.fillRect(dx0, dy0, Math.max(6, dx1 - dx0), Math.max(3.6, dy1 - dy0));
    c.strokeRect(dx0, dy0, Math.max(6, dx1 - dx0), Math.max(3.6, dy1 - dy0));
    // Left-side chair indicator
    c.fillStyle = '#475569';
    c.fillRect(dx0 - Math.max(2.6, 0.36 * s), dy0 + (dy1 - dy0) * 0.22, Math.max(2.2, 0.30 * s), Math.max(2.2, 0.32 * s));
    for (const mc of wh.matecon_pcs) {
      const isAcr = mc.role === 'ACR';
      const [mx, my] = worldTo2d(mc.x - mc.w / 2, mc.z - mc.d / 2, cw, ch);
      const mw = Math.max(3.0, mc.w * s), md = Math.max(3.4, mc.d * s);
      // Monitor bar along North edge (-Z, facing South +Z)
      c.fillStyle = isAcr ? '#7c3aed' : '#0284c7';
      c.fillRect(mx + mw * 0.10, my + 0.7, mw * 0.80, Math.max(1.4, md * 0.28));
    }
    if (!cleanViewMode) {
      c.fillStyle = '#0f172a';
      c.font = '700 6.8px ui-monospace, Consolas, monospace';
      c.textAlign = 'center';
      c.textBaseline = 'top';
      c.fillText('MC: ACR|CTU', (dx0 + dx1) * 0.5, dy1 + 2.2);
    }
  }
  if (Array.isArray(wh.ng_pallets)) {
    for (const pal of wh.ng_pallets) {
      const [px, py] = worldTo2d(pal.x - pal.w / 2, pal.z - pal.d / 2, cw, ch);
      c.fillStyle = '#fef08a';
      c.strokeStyle = '#dc2626';
      c.lineWidth = 0.95;
      c.fillRect(px, py, Math.max(4, pal.w * s), Math.max(4, pal.d * s));
      c.strokeRect(px, py, Math.max(4, pal.w * s), Math.max(4, pal.d * s));
    }
  }
  if (wh.oricon_gate) {
    const [gx, gy] = worldTo2d(wh.oricon_gate.x, wh.oricon_gate.z, cw, ch);
    const gw = Math.max(7, s * 1.25), gh = Math.max(6, s * 1.1);
    c.fillStyle = '#0f172a';
    c.strokeStyle = '#10b981';
    c.lineWidth = 1.1;
    c.fillRect(gx - gw / 2, gy - gh / 2, gw, gh);
    c.strokeRect(gx - gw / 2, gy - gh / 2, gw, gh);
    if (!cleanViewMode) {
      c.fillStyle = '#0f172a';
      c.font = '700 7.2px ui-monospace, Consolas, monospace';
      c.textAlign = 'center';
      c.fillText(currentLang === 'ja' ? '入庫口' : 'Nhập kho', gx, gy - gh / 2 - 2.5);
    }
  }
  for (const cr of (wh.conv_racks || [])) {
    const [cx, cy] = worldTo2d(cr.x - cr.w / 2, cr.z - cr.d / 2, cw, ch);
    const cwR = cr.w * s, chR = cr.d * s;
    c.fillStyle = '#cbd5e1';
    c.strokeStyle = '#475569';
    c.lineWidth = 0.8;
    c.fillRect(cx, cy, cwR, chR);
    c.strokeRect(cx, cy, cwR, chR);
    c.strokeStyle = '#64748b';
    c.lineWidth = 0.5;
    for (let gx = cx + 5; gx < cx + cwR - 3; gx += 5.5) {
      c.beginPath(); c.moveTo(gx, cy); c.lineTo(gx, cy + chR); c.stroke();
    }
  }
  for (const sh of (wh.ev_shafts || [])) {
    const [sx, sy] = worldTo2d(sh.x - sh.w / 2, sh.z - sh.d / 2, cw, ch);
    const sw = sh.w * s, sd = sh.d * s;
    c.fillStyle = '#f8fafc';
    c.strokeStyle = '#334155';
    c.lineWidth = 1.1;
    c.fillRect(sx, sy, sw, sd);
    c.strokeRect(sx, sy, sw, sd);
    c.beginPath();
    c.moveTo(sx, sy); c.lineTo(sx + sw, sy + sd);
    c.moveTo(sx + sw, sy); c.lineTo(sx, sy + sd);
    c.stroke();
    if (sh.label === 'EV2' || sh.label === 'EV3') {
      if (!cleanViewMode) {
        c.fillStyle = '#0f172a';
        c.font = `700 ${Math.max(7.2, Math.min(8.6, s * 1.45))}px "Segoe UI", sans-serif`;
        c.textAlign = 'center';
        c.textBaseline = 'middle';
        c.fillText('EV', sx + sw / 2, sy + sd / 2);
      }
      // Blue out (→) & red in (←) door arrows on yellow EV strip per Total layout.2
      const [ax0, ayOut] = worldTo2d(sh.x + sh.w / 2 + 0.3, sh.z - 0.55, cw, ch);
      const [ax1, ayIn] = worldTo2d(sh.x + sh.w / 2 + 2.4, sh.z + 0.55, cw, ch);
      c.strokeStyle = '#1d4ed8'; c.lineWidth = 1.6;
      c.beginPath(); c.moveTo(ax0, ayOut); c.lineTo(ax1, ayOut); c.stroke();
      c.strokeStyle = '#dc2626';
      c.beginPath(); c.moveTo(ax1, ayIn); c.lineTo(ax0, ayIn); c.stroke();
    }
  }
  // 2D rendering of the 3 separate Cellcon/HAN-C physical systems (4 parallel CELL-CON RACKs + grey rail + 7m PA 2 HAN_C棚 + orange EV3 sorter)
  if (Array.isArray(wh.cellcon_racks)) {
    for (const cr of wh.cellcon_racks) {
      const [rx, ry] = worldTo2d(cr.x - cr.w / 2, cr.z - cr.d / 2, cw, ch);
      const rw = Math.max(4, cr.w * s), rd = Math.max(2.4, cr.d * s);
      c.fillStyle = '#ccfbf1';
      c.strokeStyle = '#1e3a8a';
      c.lineWidth = 1.0;
      c.fillRect(rx, ry, rw, rd);
      c.strokeRect(rx, ry, rw, rd);
      c.fillStyle = '#1e3a8a';
      c.fillRect(rx, ry, Math.max(1.5, rw * 0.10), rd);
      c.fillRect(rx + rw - Math.max(1.5, rw * 0.10), ry, Math.max(1.5, rw * 0.10), rd);
    }
  }
  if (wh.cell_in_robot) {
    const cir = wh.cell_in_robot;
    const [rx, ry] = worldTo2d(cir.x - 0.24, cir.z - cir.d / 2, cw, ch);
    c.fillStyle = '#64748b';
    c.strokeStyle = '#0f172a';
    c.lineWidth = 0.9;
    c.fillRect(rx, ry, Math.max(2.5, 0.48 * s), Math.max(5, cir.d * s));
    c.strokeRect(rx, ry, Math.max(2.5, 0.48 * s), Math.max(5, cir.d * s));
  }
  if (wh.han_c_spec) {
    const hs = wh.han_c_spec;
    const [hx, hy] = worldTo2d(hs.x - hs.w / 2, hs.z - hs.d / 2, cw, ch);
    const hw = Math.max(8, hs.w * s), hd = Math.max(3.4, hs.d * s);
    c.fillStyle = '#e2e8f0';
    c.strokeStyle = '#1e3a8a';
    c.lineWidth = 1.1;
    c.fillRect(hx, hy, hw, hd);
    c.strokeRect(hx, hy, hw, hd);
    // West purple cross-transfer spur + cobalt-navy PLC end lifts
    c.fillStyle = '#7c3aed';
    c.fillRect(hx, hy, Math.max(2.2, hw * 0.06), hd);
    c.fillStyle = '#1e3a8a';
    c.fillRect(hx + hw * 0.06, hy, Math.max(2.0, hw * 0.07), hd);
    c.fillRect(hx + hw - Math.max(2.2, hw * 0.09), hy, Math.max(2.2, hw * 0.09), hd);
  }
  if (wh.cellcon_sorter) {
    const cs = wh.cellcon_sorter;
    const [sx, sy] = worldTo2d(cs.x - cs.w / 2, cs.z - cs.d / 2, cw, ch);
    const sw = Math.max(5, cs.w * s), sd = Math.max(4, cs.d * s);
    c.fillStyle = '#ffedd5';
    c.strokeStyle = '#ea580c';
    c.lineWidth = 1.1;
    c.fillRect(sx, sy, sw, sd);
    c.strokeRect(sx, sy, sw, sd);
    c.fillStyle = '#ea580c';
    c.beginPath();
    c.arc(sx + sw * 0.22, sy + sd * 0.5, Math.max(2.2, Math.min(sw, sd) * 0.24), 0, Math.PI * 2);
    c.fill();
    // Handoff cue from AMM return lane (Z=+4.5) to South Baffa roller
    const [hx, hy0] = worldTo2d(cs.x, cs.z + cs.d / 2, cw, ch);
    const [, hy1] = worldTo2d(cs.x, 4.5, cw, ch);
    c.save();
    c.strokeStyle = '#ea580c';
    c.lineWidth = 1.2;
    c.setLineDash([2.5, 2]);
    c.beginPath(); c.moveTo(hx, hy1); c.lineTo(hx, hy0 + 1); c.stroke();
    c.setLineDash([]);
    c.restore();
  }
  if (wh.pt32_return) {
    const p32 = wh.pt32_return;
    const [tx, ty] = worldTo2d(p32.track_x, p32.track_z, cw, ch);
    const [bx] = worldTo2d(p32.x + p32.w / 2, p32.z, cw, ch);
    c.save();
    c.strokeStyle = '#dc2626';
    c.fillStyle = '#dc2626';
    c.lineWidth = 1.8;
    c.beginPath(); c.moveTo(tx - 1, ty); c.lineTo(bx + 2, ty); c.stroke();
    c.beginPath();
    c.moveTo(bx + 1, ty); c.lineTo(bx + 6, ty - 3.5); c.lineTo(bx + 6, ty + 3.5);
    c.closePath(); c.fill();
    if (!cleanViewMode) {
      const wpPts = [
        ['1', -59.90, 4.0, '#16a34a'], ['30', -6.0, 7.6, '#334155'], ['31', -13.0, 7.6, '#334155'],
        ['32', -11.0, 4.0, '#dc2626'], ['33', -11.0, 1.8, '#dc2626'], ['34', -20.5, 3.6, '#334155'], ['35', -25.0, 6.2, '#334155'],
      ];
      c.font = '700 7.5px ui-monospace, Consolas, monospace';
      c.textAlign = 'center';
      c.textBaseline = 'middle';
      for (const [lbl, wx, wz, col] of wpPts) {
        const [px, py] = worldTo2d(wx, wz, cw, ch);
        c.fillStyle = 'rgba(255,255,255,0.92)';
        c.fillRect(px - 6.5, py - 5, 13, 10);
        c.strokeStyle = col;
        c.lineWidth = 0.8;
        c.strokeRect(px - 6.5, py - 5, 13, 10);
        c.fillStyle = col;
        c.fillText(lbl, px, py + 0.5);
      }
    }
    c.restore();
  }
  if (!cleanViewMode) {
    for (const [zk, z] of Object.entries(geo.zones)) {
      if (zk === 'conveyor_out') continue;
      const [zx, zy] = worldTo2d(z.x - z.w / 2, z.z - z.d / 2, cw, ch);
      c.fillStyle = '#0f172a';
      c.font = `700 ${Math.max(7.6, Math.min(9.0, s * 1.55))}px "Segoe UI", "Yu Gothic UI", "Meiryo", sans-serif`;
      c.textAlign = zk === 'cellcon_sorter' ? 'left' : 'center';
      const ly = zk === 'ams_block3' ? zy - 15 : zk === 'ams_block2' ? zy + z.d * s + 21 : zk === 'agv_staging' ? zy - 4
        : zk === 'ctu_home' ? zy + z.d * s + 9 : zk === 'cellcon_racks' ? zy - 3 : zk === 'han_c_rack' ? zy + z.d * s + 9 : zk === 'cellcon_sorter' ? zy - 4 : zk === 'amm_home' ? zy - 4 : zk === 'empty_bay' ? zy + z.d * s + 9 : zy + 10;
      const lx = zk === 'cellcon_sorter' ? zx : (zx + (z.w * s) / 2);
      c.fillText(zoneLabel(zk, z.label), lx, ly);
    }
  }
  const [, dMin] = worldTo2d(0, geo.shutter.z_min, cw, ch);
  const [, dMax] = worldTo2d(0, geo.shutter.z_max, cw, ch);
  c.strokeStyle = '#334155';
  c.lineWidth = Math.max(2.6, s * 0.45);
  c.beginPath(); c.moveTo(xw, y0); c.lineTo(xw, dMin); c.moveTo(xw, dMax); c.lineTo(xw, y1); c.stroke();
  c.strokeStyle = '#ea580c';
  c.lineWidth = 2;
  c.setLineDash([4, 3]);
  c.strokeRect(xw - 3.5, dMin, 7, dMax - dMin);
  c.setLineDash([]);

  for (const ln of geo.lines) {
    if (typeof activeUnitsSet3d !== 'undefined' && !activeUnitsSet3d.has(ln.unit)) continue;
    const [lx, ly] = worldTo2d(ln.x, ln.z - ln.width / 2, cw, ch);
    const lw = ln.length * s, lh = ln.width * s;
    c.fillStyle = '#f8fafc';
    c.strokeStyle = '#dc2626';
    c.lineWidth = 1.3;
    c.fillRect(lx, ly, lw, lh);
    c.strokeRect(lx, ly, lw, lh);
    // Exact 0.86 m center vehicle aisle (|z - cz| = 0.00 -> 0.43 m) + crisp white aisle boundary stripes
    const [, ayN] = worldTo2d(ln.x, ln.z - 0.43, cw, ch);
    const [, ayS] = worldTo2d(ln.x, ln.z + 0.43, cw, ch);
    c.fillStyle = 'rgba(148,163,184,0.34)';
    c.fillRect(lx + 0.5, ayN, lw - 1.0, ayS - ayN);
    c.strokeStyle = '#ffffff';
    c.lineWidth = Math.max(1.2, s * 0.05);
    c.beginPath();
    c.moveTo(lx + 0.5, ayN); c.lineTo(lx + lw - 0.5, ayN);
    c.moveTo(lx + 0.5, ayS); c.lineTo(lx + lw - 0.5, ayS);
    c.stroke();

    // Per-station 1:1 2D layout: flush STD + green workbench at ±0.43 m, open 600 mm operator escape corridor,
    // and perpendicular side-column Giá Ori (cyan) + Giá AGV (orange) aligned behind STD!
    const lineSts2d = geo.stations.filter(st => st.unit === ln.unit);
    for (const st of lineSts2d) {
      const isSouth = st.std_num <= 10;
      const dir = isSouth ? 1 : -1;
      const stdSide = st.std_side || (st.std_num === 10 ? 'E' : 'W');
      const isEastStd = stdSide === 'E';
      const specEq = st.special_equip || '';
      const compactGia = (specEq === 'k17_press_chk' || specEq === 'k19_unit_clean');
      const skipBridge = (specEq === 'k7_clean_glue' || specEq === 'k20_final_chk');
      const stdX = compactGia ? (st.x - 0.38) : (isEastStd ? (st.x + 0.70) : (st.x - 0.70));
      const wbX = isEastStd ? (st.x - 0.48) : (st.x + 0.48);
      const rawSideX = compactGia ? (st.x - 0.22) : (isEastStd ? (st.x + 0.50) : (st.x - 0.50));
      const oriX = Math.max(ln.x + 0.46, Math.min(ln.x + ln.length - 0.46, rawSideX));
      const rackW = compactGia ? 0.74 : 0.84;

      const drawRect2d = (cxW, czW, wM, dM, fill, stroke, lwPx = 0.65) => {
        const [rx, ry] = worldTo2d(cxW - wM * 0.5, czW - dM * 0.5, cw, ch);
        const rw = Math.max(1.4, wM * s), rd = Math.max(1.4, dM * s);
        if (fill) { c.fillStyle = fill; c.fillRect(rx, ry, rw, rd); }
        if (stroke) { c.strokeStyle = stroke; c.lineWidth = lwPx; c.strokeRect(rx, ry, rw, rd); }
      };

      // 1) Open 600 mm (0.60 m) pale-green operator escape corridor behind workbench (|z - cz| = 1.28 -> 2.58 m)
      drawRect2d(wbX, ln.z + dir * 1.93, 0.60, 1.30, 'rgba(134,239,172,0.45)', null, 0);
      // 2) Flush green workbench (width 1.00 m, |z - cz| = 0.43 -> 1.28 m): rear KIT/Cellcon + front green ESD top
      drawRect2d(wbX, ln.z + dir * 0.63, 1.00, 0.40, '#cbd5e1', '#475569', 0.55);
      drawRect2d(wbX, ln.z + dir * 1.055, 1.00, 0.45, '#22c55e', '#15803d', 0.60);
      // 3) Flush empty STD rack (0.46 x 0.82 m, |z - cz| = 0.43 -> 1.25 m, zero protrusion!)
      drawRect2d(stdX, ln.z + dir * 0.84, 0.46, 0.82, '#e2e8f0', '#475569', 0.65);
      // 4) Side-column Giá Ori (cyan, 1.34..1.90 m) + Giá AGV (orange, 1.98..2.54 m) aligned behind STD
      if (!skipBridge) {
        drawRect2d(oriX, ln.z + dir * 1.62, rackW, 0.56, 'rgba(56,189,248,0.82)', '#0284c7', 0.60);
        drawRect2d(oriX, ln.z + dir * 2.26, rackW, 0.56, 'rgba(251,146,60,0.84)', '#c2410c', 0.60);
      }
      // 5) Operator marker standing at (wbX, cz + dir * 1.60) inside open 600 mm corridor
      const [ox2, oy2] = worldTo2d(wbX, ln.z + dir * 1.60, cw, ch);
      c.fillStyle = '#1d4ed8';
      c.beginPath();
      c.arc(ox2, oy2, Math.max(1.3, s * 0.16), 0, Math.PI * 2);
      c.fill();
    }

    // 2 Green U-line end bridges (West & East KIT pulley gantries spanning ±0.89 m across 0.86 m aisle) + 2 finished-goods carts at K20
    const brW = Math.max(2.0, s * 0.35);
    const [, brY0] = worldTo2d(ln.x, ln.z - 0.89, cw, ch);
    const [, brY1] = worldTo2d(ln.x, ln.z + 0.89, cw, ch);
    c.fillStyle = '#4ade80';
    c.fillRect(lx + 0.5, brY0, brW, brY1 - brY0);
    c.fillRect(lx + lw - brW - 0.5, brY0, brW, brY1 - brY0);
    const [fgx, fgy] = worldTo2d(ln.x - 1.15, ln.z - 2.48, cw, ch);
    c.fillStyle = '#84cc16';
    c.fillRect(fgx, fgy, Math.max(2.4, s * 0.96), Math.max(2.4, s * 0.94));
    if (!cleanViewMode) {
      const isUpper = ln.corridor === 'UPPER';
      c.fillStyle = '#0f172a';
      c.font = `700 ${Math.max(8.5, Math.min(10.5, s * 1.75))}px "Segoe UI", sans-serif`;
      c.textAlign = 'center';
      c.fillText(`${ln.unit} (20K)`, lx + lw / 2, isUpper ? (ly - 4) : (ly + lh + 10));
    }
  }
  const fuserOnly2d = Boolean(typeof isFuserOnlyMode !== 'undefined' && isFuserOnlyMode && geo.tracks_fuser_only);
  const wsTrackSet2d = new Set(['upper_through_out', 'lower_through_out', 'shared_trunk_ret']);
  const trackEntries2d = Object.entries(geo.tracks).filter(([tk]) => !(fuserOnly2d && wsTrackSet2d.has(tk)));
  if (fuserOnly2d) {
    for (const tk of ['upper_through_out', 'shared_trunk_ret']) {
      if (geo.tracks_fuser_only[tk]) trackEntries2d.push([tk, geo.tracks_fuser_only[tk]]);
    }
  }
  for (const [tk, pts] of trackEntries2d) {
    const isRet = tk.endsWith('_ret');
    const isAcr = tk.startsWith('acr_');
    const isAcrLane = isAcr && tk.includes('_lane_');
    const isCtuDep = tk.startsWith('ctu_depot_');
    const isAgvDep = tk.startsWith('agv_depot_');
    const isAmmDep = tk.startsWith('amm_depot_');
    const isAmmSort = tk === 'amm_sorter_bypass';
    const isDepEn = (isCtuDep || isAgvDep || isAmmDep) && tk.endsWith('_en');
    const isDepEx = (isCtuDep || isAgvDep || isAmmDep) && tk.endsWith('_ex');
    c.strokeStyle = isAcr
      ? (isAcrLane ? 'rgba(30,41,59,0.52)' : 'rgba(15,23,42,0.82)')
      : (isDepEx ? 'rgba(13,148,136,0.90)'
        : (isCtuDep ? (isDepEn ? 'rgba(2,132,199,0.90)' : 'rgba(2,132,199,0.44)')
          : (isAgvDep ? (isDepEn ? 'rgba(217,119,6,0.90)' : 'rgba(217,119,6,0.46)')
            : (isAmmDep ? (isDepEn ? 'rgba(22,163,74,0.90)' : 'rgba(22,163,74,0.54)')
              : (isAmmSort ? 'rgba(22,163,74,0.78)'
                : (isRet ? (fuserOnly2d ? 'rgba(234,88,12,0.92)' : 'rgba(194,65,12,0.68)') : 'rgba(15,23,42,0.72)'))))));
    c.lineWidth = isAcr ? (isAcrLane ? 0.95 : 1.25) : ((isDepEn || isDepEx) ? 1.8 : ((isCtuDep || isAgvDep || isAmmDep || isAmmSort) ? 1.05 : (isRet ? (fuserOnly2d ? 2.4 : 1.4) : 1.5)));
    c.beginPath();
    pts.forEach((p, idx) => {
      const [px, py] = worldTo2d(p[0], p[1], cw, ch);
      if (idx === 0) c.moveTo(px, py); else c.lineTo(px, py);
    });
    c.stroke();
  }
  if (fuserOnly2d && !cleanViewMode) {
    const [fx, fy0] = worldTo2d(59.2, -12.5, cw, ch);
    const [, fy1] = worldTo2d(59.2, 1.5, cw, ch);
    c.save();
    c.strokeStyle = 'rgba(234,88,12,0.35)';
    c.lineWidth = Math.max(5, s * 0.9);
    c.beginPath(); c.moveTo(fx, fy0); c.lineTo(fx, fy1); c.stroke();
    const tag = currentLang === 'ja' ? 'FUSER折返し (X=59.2m · -45.6m)' : 'Quay đầu sát FUSER (X=59,2m · -45,6m)';
    c.font = '700 8.5px "Segoe UI", sans-serif';
    const tw = c.measureText(tag).width + 10;
    const tx = Math.min(cw - tw - 6, fx + 8);
    const ty = (fy0 + fy1) * 0.5 - 8;
    c.fillStyle = 'rgba(234,88,12,0.92)';
    c.fillRect(tx, ty, tw, 15);
    c.fillStyle = '#ffffff';
    c.textAlign = 'left';
    c.textBaseline = 'middle';
    c.fillText(tag, tx + 5, ty + 7.5);
    c.restore();
  }
  // 2D directional arrows on 10-lane Total layout.2 ACR grid, CTU/AGV FIFO depots, active corridors (->), & AMM loop
  const wsArrows2d = fuserOnly2d
    ? [
        [47.75, -12.5, Math.PI * 0.5, '#1d4ed8'],
        [59.2, -8.5, Math.PI, '#ea580c'],
        [59.2, -2.5, Math.PI, '#ea580c'],
        [47.75, 1.5, -Math.PI * 0.5, '#ea580c'],
      ]
    : [
        [47.75, -12.5, Math.PI * 0.5, '#1d4ed8'], [68.75, -12.5, Math.PI * 0.5, '#1d4ed8'],
        [47.75, -5.5, Math.PI * 0.5, '#1d4ed8'], [68.75, -5.5, Math.PI * 0.5, '#1d4ed8'],
        [54.0, 1.5, -Math.PI * 0.5, '#c2410c'],
      ];
  for (const [ax, az, ang, col] of [
    [-65.80, -11.5, Math.PI, '#1e293b'], [-67.70, -11.5, 0, '#1e293b'], [-81.0, -0.95, -Math.PI * 0.5, '#1e293b'], [-91.60, -11.5, 0, '#1e293b'], [-81.0, -21.45, Math.PI * 0.5, '#1e293b'],
    [-65.80, 11.5, Math.PI, '#1e293b'], [-67.70, 11.5, 0, '#1e293b'], [-81.0, 21.45, -Math.PI * 0.5, '#1e293b'], [-91.60, 11.5, 0, '#1e293b'], [-81.0, 0.95, Math.PI * 0.5, '#1e293b'],
    [-36.75, 12.7, Math.PI, '#0284c7'], [-41.15, 6.4, -Math.PI * 0.5, '#0284c7'], [-41.15, 13.6, -Math.PI * 0.5, '#0284c7'], [-45.55, 12.7, 0, '#0d9488'],
    [-19.00, -12.75, 0, '#d97706'], [-13.50, -8.0, Math.PI * 0.5, '#d97706'], [-13.50, -13.7, Math.PI * 0.5, '#d97706'], [-8.00, -12.75, Math.PI, '#0d9488'],
    [-47.55, 10.9, Math.PI, '#16a34a'], [-48.52, 15.5, -Math.PI * 0.5, '#0d9488'], [-28.0, 2.35, -Math.PI * 0.5, '#16a34a'], [-51.60, 20.4, -Math.PI * 0.5, '#16a34a'], [-55.50, 8.8, 0, '#16a34a'],
    ...wsArrows2d,
  ]) {
    draw2dTri(ax, az, ang, col);
  }
  if (Array.isArray(geo.charging_points)) {
    for (const cp of geo.charging_points) {
      const isAcrChg = cp.fleet === 'ACR';
      const dockX = isAcrChg && cp.dock_x !== undefined ? cp.dock_x : cp.x;
      const dockZ = isAcrChg && cp.dock_z !== undefined ? cp.dock_z : cp.z;
      const [cpx, cpy] = worldTo2d(dockX, dockZ, cw, ch);
      const r = isAcrChg ? Math.max(4.5, Math.min(6.2, s * 0.85)) : Math.max(7.2, Math.min(10.0, s * 1.55));
      c.save();
      // Top-down D-Broad wireless charger stand + inductive pad beside the vehicle stop
      if (cp.unit_x !== undefined && cp.unit_z !== undefined) {
        const [ux, uy] = worldTo2d(cp.unit_x, cp.unit_z, cw, ch);
        const uw = Math.max(3.6, 0.52 * s), uh = Math.max(3.6, 0.52 * s);
        c.fillStyle = '#f8fafc';
        c.strokeStyle = '#64748b';
        c.lineWidth = 0.9;
        c.fillRect(ux - uw * 0.5, uy - uh * 0.5, uw, uh);
        c.strokeRect(ux - uw * 0.5, uy - uh * 0.5, uw, uh);
        c.fillStyle = '#94a3b8';
        c.fillRect(ux - uw * 0.30, uy - uh * 0.30, uw * 0.60, uh * 0.60);
      }
      c.beginPath(); c.arc(cpx, cpy, r + 2.0, 0, Math.PI * 2); c.strokeStyle = cp.ring || '#dc2626'; c.lineWidth = isAcrChg ? 1.5 : 1.8; c.stroke();
      c.beginPath(); c.arc(cpx, cpy, r, 0, Math.PI * 2); c.fillStyle = cp.color; c.fill(); c.strokeStyle = '#0f172a'; c.lineWidth = 1.0; c.stroke();
      if (!cleanViewMode) {
        c.fillStyle = cp.fleet === 'AGV' ? '#0f172a' : '#ffffff';
        c.font = `800 ${Math.max(6.8, r * 1.02)}px "Segoe UI", sans-serif`;
        c.textAlign = 'center'; c.textBaseline = 'middle';
        c.fillText(cp.code, cpx, cpy + 0.5);
        if (!isAcrChg) {
          const tag = currentLang === 'ja' ? `${cp.fleet}充電(${cp.code})` : `Sạc ${cp.fleet}(${cp.code})`;
          c.font = '700 8.2px "Segoe UI", "Yu Gothic UI", "Meiryo", sans-serif';
          const tw = c.measureText(tag).width + 7;
          const ty = cp.fleet === 'CTU' ? cpy - r - 15 : cpy + r + 4;
          c.fillStyle = 'rgba(255,255,255,0.95)'; c.fillRect(cpx - tw / 2, ty, tw, 12);
          c.strokeStyle = cp.color; c.lineWidth = 1.0; c.strokeRect(cpx - tw / 2, ty, tw, 12);
          c.fillStyle = '#0f172a'; c.textBaseline = 'top'; c.fillText(tag, cpx, ty + 1.5);
        }
      }
      c.restore();
    }
  }
  map2dBgDirty = false;
}

function render2D(evalMap, invSnap) {
  if (map2dBgDirty) {
    const rect = view2d.getBoundingClientRect();
    const cw = Math.max(300, rect.width);
    const ch = Math.max(240, rect.height);
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    rebuild2DBgCache(cw, ch, dpr);
  }
  const { cw, ch, dpr, s } = map2dState;
  ctx2d.setTransform(1, 0, 0, 1, 0, 0);
  ctx2d.drawImage(map2dBgCanvas, 0, 0);
  ctx2d.setTransform(dpr, 0, 0, dpr, 0, 0);

  const geo = DES_TRACES.geometry;

  // 80 STD dynamic status overlays along flush inner corridor edge (|z - cz| = 0.84 m: Live Inventory OR Load Heatmap)
  hitStations2d = [];
  const pulse2d = 0.5 + 0.5 * Math.sin(performance.now() * 0.008);
  for (const st of geo.stations) {
    if (typeof activeUnitsSet3d !== 'undefined' && !activeUnitsSet3d.has(st.unit)) continue;
    const dir2d = st.std_num <= 10 ? 1 : -1;
    const rz = st.z + dir2d * 0.84;
    const [px, py] = worldTo2d(st.x, rz, cw, ch);
    const stKey = `${st.unit}|${st.std}`;
    const isSel = stKey === selectedStationKey;
    const bw = Math.max(4.5, s * 1.56);
    const bh = Math.max(3.2, s * 0.80);
    if (!cleanViewMode) {
      let col = st.tot_b >= 50 ? '#dc2626' : st.tot_b >= 25 ? '#f97316' : st.tot_b >= 10 ? '#eab308' : '#22c55e';
      let stCode = 0;
      if (stdColorMode === 'inv' && invSnap) {
        const info = invSnap.stationStatus[stKey];
        stCode = info ? info.status : 0;
        col = invStatusColorCss(stCode);
      }
      ctx2d.save();
      ctx2d.globalAlpha = (stdColorMode === 'inv' && stCode > 0) ? 0.68 : 0.42;
      ctx2d.fillStyle = col;
      ctx2d.fillRect(px - bw / 2, py - bh / 2, bw, bh);
      ctx2d.restore();
      if (stdColorMode === 'inv' && (stCode === 1 || stCode === 2 || stCode === 3)) {
        ctx2d.save();
        ctx2d.strokeStyle = stCode === 2 ? '#dc2626' : stCode === 3 ? '#059669' : '#d97706';
        ctx2d.lineWidth = stCode === 2 ? 2.2 : 1.5;
        ctx2d.globalAlpha = 0.45 + 0.55 * pulse2d;
        ctx2d.strokeRect(px - bw / 2 - 1.5, py - bh / 2 - 1.5, bw + 3, bh + 3);
        ctx2d.restore();
      }
      if (isSel) {
        ctx2d.strokeStyle = '#0f172a';
        ctx2d.lineWidth = 2.0;
        ctx2d.strokeRect(px - bw / 2 - 2, py - bh / 2 - 2, bw + 4, bh + 4);
      }
    }
    const [hpx, hpy] = worldTo2d(st.x, st.z + dir2d * 1.505, cw, ch);
    hitStations2d.push({ stKey, px: hpx, py: hpy, bw: Math.max(11, s * 1.94), bh: Math.max(12, s * 2.14) });
  }

  // Animated 2D Dispatch Signal Beams (waiting STD -> assigned ACR/CTU/AGV/AMM)
  if (!cleanViewMode && stdColorMode === 'inv' && invSnap && invSnap.topBeams.length) {
    ctx2d.save();
    for (const bm of invSnap.topBeams.slice(0, 12)) {
      const stMeta = stationByKey[bm.stKey];
      const vEv = evalMap[bm.vehId];
      if (!stMeta || !vEv) continue;
      const [sx, sy] = worldTo2d(stMeta.x, stMeta.rackZ, cw, ch);
      const [vx, vy] = worldTo2d(vEv.x, vEv.z, cw, ch);
      const mx = (sx + vx) / 2;
      const my = (sy + vy) / 2 - Math.min(34, 10 + Math.hypot(vx - sx, vy - sy) * 0.08);
      ctx2d.beginPath();
      ctx2d.moveTo(sx, sy);
      ctx2d.quadraticCurveTo(mx, my, vx, vy);
      ctx2d.strokeStyle = bm.status === 2 ? '#dc2626' : bm.isSelected ? '#0284c7' : '#d97706';
      ctx2d.lineWidth = bm.isSelected || bm.status === 2 ? 2.2 : 1.3;
      ctx2d.globalAlpha = bm.isSelected || bm.status === 2 ? 0.92 : 0.52;
      ctx2d.setLineDash([5, 4]);
      ctx2d.stroke();
    }
    ctx2d.restore();
  }

  // Live Warehouse Conveyor Oricon Boxes in 2D (Outbound + Inbound + Pt32 Empty Return)
  const conv2d = evalConveyorState(currentVisIdx, simTime);
  if (conv2d.boxes.length) {
    const bwC = Math.max(3.4, s * 0.58);
    const bhC = Math.max(2.6, s * 0.44);
    for (const bx of conv2d.boxes) {
      const [px, py] = worldTo2d(bx.x, bx.z, cw, ch);
      const isIn = CONV_IN_KINDS.has(bx.kind);
      ctx2d.fillStyle = bx.isEmpty ? '#fef08a' : (isIn ? '#15803d' : '#0f172a');
      ctx2d.strokeStyle = bx.isEmpty ? '#d97706' : (isIn ? '#86efac' : '#38bdf8');
      ctx2d.lineWidth = 0.9;
      ctx2d.fillRect(px - bwC / 2, py - bhC / 2, bwC, bhC);
      ctx2d.strokeRect(px - bwC / 2, py - bhC / 2, bwC, bhC);
    }
  }
  if (!cleanViewMode && (conv2d.outCount > 0 || conv2d.inCount > 0)) {
    const [cxB, cyB] = worldTo2d(-54.8, -22.2, cw, ch);
    const txtB = currentLang === 'ja'
      ? `出庫:${conv2d.outCount}/20 · 入庫:${conv2d.inCount}`
      : `BT ra:${conv2d.outCount}/20 · vào:${conv2d.inCount}`;
    ctx2d.save();
    ctx2d.font = '700 8px ui-monospace, Consolas, monospace';
    const twB = ctx2d.measureText(txtB).width + 8;
    ctx2d.fillStyle = conv2d.outCount >= 18 ? 'rgba(220,38,38,0.92)' : 'rgba(15,23,42,0.88)';
    ctx2d.fillRect(cxB - twB / 2, cyB - 6, twB, 12);
    ctx2d.fillStyle = '#ffffff';
    ctx2d.textAlign = 'center';
    ctx2d.textBaseline = 'middle';
    ctx2d.fillText(txtB, cxB, cyB);
    ctx2d.restore();
  }

  // Live 2D Kanban status pills per active line (Actual/Target · RUN/STOP)
  if (!cleanViewMode && typeof computeAllLineKanban === 'function') {
    const sc2d = DES_TRACES.scenarios[currentKey];
    const kb2d = computeAllLineKanban(sc2d, simTime);
    ctx2d.save();
    ctx2d.font = '700 8.5px ui-monospace, Consolas, monospace';
    ctx2d.textAlign = 'center';
    ctx2d.textBaseline = 'middle';
    for (const ln of geo.lines) {
      if (typeof activeUnitsSet3d !== 'undefined' && !activeUnitsSet3d.has(ln.unit)) continue;
      const st = kb2d[ln.unit];
      if (!st || !st.active) continue;
      const isUp = ln.corridor === 'UPPER';
      const [kx, ky] = worldTo2d(ln.x + ln.length * 0.5, isUp ? (ln.z - ln.width * 0.5 - 3.7) : (ln.z + ln.width * 0.5 + 4.1), cw, ch);
      const stopTxt = st.stoptimeS > 0.5 ? ` · ${Math.round(st.stoptimeS / 60)}m` : '';
      const badgeTxt = `${st.actual}/${st.target} ${st.isStopped ? 'STOP' : 'RUN'}${stopTxt}`;
      const tw = ctx2d.measureText(badgeTxt).width + 10;
      ctx2d.fillStyle = st.isStopped ? 'rgba(220,38,38,0.94)' : 'rgba(15,23,42,0.88)';
      ctx2d.fillRect(kx - tw * 0.5, ky - 6.5, tw, 13);
      ctx2d.strokeStyle = st.isStopped ? '#fecaca' : '#38bdf8';
      ctx2d.lineWidth = 0.9;
      ctx2d.strokeRect(kx - tw * 0.5, ky - 6.5, tw, 13);
      ctx2d.fillStyle = st.isStopped ? '#ffffff' : '#fde047';
      ctx2d.fillText(badgeTxt, kx, ky + 0.5);
    }
    ctx2d.restore();
  }

  // Vehicles with embedded SVG top-down sprites + interactive state highlight/dim
  hitVehicles2d = [];
  const sc = DES_TRACES.scenarios[currentKey];
  const filtering = !cleanViewMode && selectedStates.size > 0;
  // Draw dimmed vehicles first, then highlighted vehicles crisp on top
  const orderedVehs = sc.vehicles.filter(v => visibleFleets.has(v.fleet));
  orderedVehs.sort((a, b) => Number(isStateHighlighted(evalMap[a.id].stateIdx)) - Number(isStateHighlighted(evalMap[b.id].stateIdx)));
  for (const v of orderedVehs) {
    const ev = evalMap[v.id];
    const match = isStateHighlighted(ev.stateIdx);
    const [px, py] = worldTo2d(ev.x, ev.z, cw, ch);
    const baseRad = Math.max(6.2, Math.min(8.8, s * 1.45));
    const rad = filtering && match ? baseRad * 1.25 : baseRad;
    ctx2d.save();
    ctx2d.globalAlpha = filtering ? (match ? 1.0 : 0.20) : 1.0;
    ctx2d.translate(px, py);
    if (filtering && match) {
      ctx2d.beginPath();
      ctx2d.arc(0, 0, rad + 3.5, 0, Math.PI * 2);
      ctx2d.strokeStyle = ev.stateIdx === 2 ? '#dc2626' : STATE_COLORS[ev.stateIdx];
      ctx2d.lineWidth = 2.2;
      ctx2d.stroke();
    }
    ctx2d.fillStyle = STATE_COLORS[ev.stateIdx];
    ctx2d.strokeStyle = (!cleanViewMode && v.id === selectedVehicleId) ? '#0f172a' : 'rgba(15,23,42,0.58)';
    ctx2d.lineWidth = (!cleanViewMode && v.id === selectedVehicleId) ? 2.6 : 1.1;
    ctx2d.beginPath();
    ctx2d.arc(0, 0, rad, 0, Math.PI * 2);
    ctx2d.fill();
    ctx2d.stroke();
    const bmp = svgBitmaps[v.fleet] || svgImages[v.fleet];
    if (bmp && (bmp.width > 0 || (bmp.complete && bmp.naturalWidth > 0))) {
      ctx2d.rotate(-ev.yaw + Math.PI);
      const sz = rad * 1.42;
      ctx2d.drawImage(bmp, -sz / 2, -sz / 2, sz, sz);
    }
    ctx2d.restore();
    if (filtering && match) {
      ctx2d.save();
      ctx2d.font = '700 8.5px ui-monospace, Consolas, monospace';
      const tw = ctx2d.measureText(v.id).width + 6;
      ctx2d.fillStyle = 'rgba(15,23,42,0.88)';
      ctx2d.fillRect(px - tw / 2, py - rad - 15, tw, 11.5);
      ctx2d.fillStyle = '#ffffff';
      ctx2d.textAlign = 'center';
      ctx2d.textBaseline = 'top';
      ctx2d.fillText(v.id, px, py - rad - 13.5);
      ctx2d.restore();
    }
    hitVehicles2d.push({ v, ev, px, py, rad });
  }

  // Charging points already baked into static 2D background cache (zero per-frame text/arc cost!)

  // Compact STD color key bottom-left inside 2D canvas (switches cleanly between Inventory & Heatmap)
  if (!cleanViewMode) {
    const ui = tUI();
    const legBins = stdColorMode === 'inv'
      ? ui.invBins
      : [['<10', '#22c55e'], ['10-25', '#eab308'], ['25-50', '#f97316'], ['>=50', '#dc2626']];
    const legTitle = stdColorMode === 'inv' ? ui.invLegend2d : ui.heat2d;
    ctx2d.save();
    ctx2d.font = '600 10px "Segoe UI", "Yu Gothic UI", "Meiryo", sans-serif';
    let legW = ctx2d.measureText(legTitle).width + 18;
    for (const [lbl] of legBins) legW += ctx2d.measureText(lbl).width + 20;
    ctx2d.fillStyle = 'rgba(255,255,255,0.94)';
    ctx2d.fillRect(8, ch - 46, Math.min(cw - 16, legW), 18);
    ctx2d.textAlign = 'left';
    ctx2d.fillStyle = '#0f172a';
    ctx2d.fillText(legTitle, 13, ch - 34);
    let bx = 13 + ctx2d.measureText(legTitle).width + 10;
    for (const [lbl, col] of legBins) {
      ctx2d.fillStyle = col;
      ctx2d.fillRect(bx, ch - 41, 8, 8);
      ctx2d.fillStyle = '#334155';
      ctx2d.fillText(lbl, bx + 11, ch - 34);
      bx += ctx2d.measureText(lbl).width + 20;
    }
    ctx2d.restore();
    drawMeasurements2D(cw, ch);
  }
}

canvas2d.addEventListener('pointerdown', e => {
  if (cleanViewMode || measureMode === 'off' || e.button !== 0) return;
  const r = canvas2d.getBoundingClientRect();
  const [wx, wz] = canvas2dToWorld(e.clientX - r.left, e.clientY - r.top, r.width, r.height);
  const startPt = measureMode === 'len' ? snapToLastLenEndpoint(wx, wz) : [wx, wz];
  measureDragging2d = true;
  measureDraft = { id: Date.now(), kind: measureMode, x1: startPt[0], z1: startPt[1], x2: wx, z2: wz };
  updateMeasureHint();
  renderFrame(true);
});
canvas2d.addEventListener('pointermove', e => {
  if (!measureDragging2d || !measureDraft) return;
  const r = canvas2d.getBoundingClientRect();
  const [wx, wz] = canvas2dToWorld(e.clientX - r.left, e.clientY - r.top, r.width, r.height);
  measureDraft.x2 = wx;
  measureDraft.z2 = wz;
  updateMeasureHint();
  renderFrame(true);
});
canvas2d.addEventListener('pointerup', e => {
  if (!measureDragging2d || !measureDraft) return;
  measureDragging2d = false;
  const r = canvas2d.getBoundingClientRect();
  const [wx, wz] = canvas2dToWorld(e.clientX - r.left, e.clientY - r.top, r.width, r.height);
  measureDraft.x2 = wx;
  measureDraft.z2 = wz;
  const dx = Math.abs(measureDraft.x2 - measureDraft.x1);
  const dz = Math.abs(measureDraft.z2 - measureDraft.z1);
  if ((measureDraft.kind === 'len' && Math.hypot(dx, dz) >= 0.25) || (measureDraft.kind === 'area' && dx >= 0.25 && dz >= 0.25)) {
    measureItems.push(measureDraft);
  }
  measureDraft = null;
  updateMeasureHint();
  rebuildMeasure3D();
  renderFrame(true);
});

canvas2d.addEventListener('click', e => {
  if (cleanViewMode || measureMode !== 'off') return;
  const r = canvas2d.getBoundingClientRect();
  const mx = e.clientX - r.left, my = e.clientY - r.top;
  let best = null, bestD = 16;
  for (const h of hitVehicles2d) {
    const d = Math.hypot(h.px - mx, h.py - my);
    if (d < bestD) { bestD = d; best = h.v.id; }
  }
  if (best) {
    selectedVehicleId = best;
    ganttDirty = true;
    renderFrame(true);
    return;
  }
  for (const sh of hitStations2d) {
    if (Math.abs(mx - sh.px) <= sh.bw / 2 && Math.abs(my - sh.py) <= sh.bh / 2) {
      openStationPop(sh.stKey, null, null, false);
      return;
    }
  }
});

// ---------------------------------------------------------------------------
// Synchronized Interactive Gantt Chart
// ---------------------------------------------------------------------------
const canvasGantt = document.getElementById('canvas-gantt');
const ctxGantt = canvasGantt.getContext('2d');
const ganttBgCanvas = document.createElement('canvas');
const ctxGanttBg = ganttBgCanvas.getContext('2d');
const tipEl = document.getElementById('floating-tip');
const GANTT_LABEL_W = 68;
const GANTT_ROW_H = 14;
const GANTT_LINE_ROW_H = 10;
const GANTT_TOP_H = 20;
let ganttVehicles = [];
let ganttActiveLines = [];
let ganttDragging = false;
let ganttDirty = true;
let ganttLayout = { wrapW: 320, totalH: 100, plotW: 240, shStart: 0, shSpan: 27370, dpr: 1, vehTopY: 20 };

function activeShiftBounds(sc) {
  const shiftS = sc.shift_s || 27370;
  const maxSh = Math.max(1, sc.n_shifts || 1);
  const sh = Math.min(maxSh - 1, Math.max(0, currentShift));
  const shStart = sh * shiftS;
  const shEnd = Math.min(sc.horizon_s, (sh + 1) * shiftS);
  return { sh, shStart, shEnd, shSpan: Math.max(1, shEnd - shStart) };
}

function firstSegAfter(segs, tMin) {
  let lo = 0, hi = segs.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (segs[mid][1] <= tMin) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

function rebuildGanttCache() {
  if (!DES_TRACES) return;
  const sc = DES_TRACES.scenarios[currentKey];
  if (!sc) return;
  ganttVehicles = sc.vehicles.filter(v => visibleFleets.has(v.fleet));
  ganttActiveLines = (sc.line_wait_on_stockout && sc.line_stops)
    ? (Array.isArray(sc.active_units) && sc.active_units.length ? sc.active_units : ['FUSER', 'CONVEYING ASSY', 'DLP', 'IMAGE']).filter(u => u in sc.line_stops)
    : [];
  const lineBandH = ganttActiveLines.length ? (ganttActiveLines.length * GANTT_LINE_ROW_H + 3) : 0;
  const vehTopY = GANTT_TOP_H + lineBandH;
  const wrapW = Math.max(320, document.getElementById('gantt-scroll').clientWidth);
  const totalH = vehTopY + Math.max(1, ganttVehicles.length) * GANTT_ROW_H + 6;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const cwPx = Math.round(wrapW * dpr);
  const chPx = Math.round(totalH * dpr);
  if (canvasGantt.width !== cwPx || canvasGantt.height !== chPx) {
    canvasGantt.width = cwPx;
    canvasGantt.height = chPx;
    canvasGantt.style.height = totalH + 'px';
  }
  if (ganttBgCanvas.width !== cwPx || ganttBgCanvas.height !== chPx) {
    ganttBgCanvas.width = cwPx;
    ganttBgCanvas.height = chPx;
  }

  const plotW = wrapW - GANTT_LABEL_W - 10;
  const { shStart, shEnd, shSpan } = activeShiftBounds(sc);
  ganttLayout = { wrapW, totalH, plotW, shStart, shSpan, dpr, vehTopY };

  ctxGanttBg.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctxGanttBg.fillStyle = '#ffffff';
  ctxGanttBg.fillRect(0, 0, wrapW, totalH);

  // Header time ticks mapped to factory wall-clock 07:45-16:41 (breaks 10:00, 11:30, 15:00 paused)
  ctxGanttBg.fillStyle = '#f1f5f9';
  ctxGanttBg.fillRect(0, 0, wrapW, GANTT_TOP_H);
  ctxGanttBg.font = '600 9.5px ui-monospace, Consolas, monospace';
  ctxGanttBg.textAlign = 'center';
  if (shSpan >= 24000) {
    const wallTicks = [
      [0, '07:45', false],
      [4500, '09:00', false],
      [8100, '10:00/10', true],
      [12900, '11:30/12:30', true],
      [16500, '13:30', false],
      [21900, '15:00/10', true],
      [shSpan, '16:41', false],
    ];
    for (const [ts, lbl, isBrk] of wallTicks) {
      const px = GANTT_LABEL_W + (ts / shSpan) * plotW;
      ctxGanttBg.strokeStyle = isBrk ? '#f59e0b' : '#cbd5e1';
      ctxGanttBg.lineWidth = isBrk ? 1.2 : 1;
      if (isBrk) ctxGanttBg.setLineDash([3, 2]);
      ctxGanttBg.beginPath(); ctxGanttBg.moveTo(px, GANTT_TOP_H - 4); ctxGanttBg.lineTo(px, totalH); ctxGanttBg.stroke();
      if (isBrk) ctxGanttBg.setLineDash([]);
      ctxGanttBg.fillStyle = isBrk ? '#b45309' : '#334155';
      const tx = ts === 0 ? Math.max(GANTT_LABEL_W + 14, px) : (ts === shSpan ? Math.min(wrapW - 18, px) : px);
      ctxGanttBg.fillText(lbl, tx, 13);
    }
  } else {
    ctxGanttBg.fillStyle = '#334155';
    const stepS = shSpan <= 8000 ? 1000 : 3600;
    ctxGanttBg.strokeStyle = '#cbd5e1';
    ctxGanttBg.lineWidth = 1;
    for (let ts = 0; ts <= shSpan; ts += stepS) {
      const px = GANTT_LABEL_W + (ts / shSpan) * plotW;
      ctxGanttBg.beginPath(); ctxGanttBg.moveTo(px, GANTT_TOP_H - 4); ctxGanttBg.lineTo(px, totalH); ctxGanttBg.stroke();
      const lbl = stepS === 3600 ? `${ts / 3600}h` : `${ts}s`;
      ctxGanttBg.fillText(lbl, px, 13);
    }
  }

  // Line RUN / STOP status strips right above vehicle rows (correlates line stops with track blocking!)
  const scaleX = plotW / shSpan;
  if (ganttActiveLines.length) {
    ctxGanttBg.font = '700 8.5px ui-monospace, Consolas, monospace';
    ctxGanttBg.textAlign = 'left';
    for (let li = 0; li < ganttActiveLines.length; li++) {
      const u = ganttActiveLines[li];
      const y = GANTT_TOP_H + li * GANTT_LINE_ROW_H;
      ctxGanttBg.fillStyle = '#f0fdf4';
      ctxGanttBg.fillRect(0, y, wrapW, GANTT_LINE_ROW_H);
      ctxGanttBg.fillStyle = '#bbf7d0';
      ctxGanttBg.fillRect(GANTT_LABEL_W, y + 1.5, plotW, GANTT_LINE_ROW_H - 3);
      const ivs = (sc.line_stops && sc.line_stops[u]) || [];
      ctxGanttBg.fillStyle = '#dc2626';
      for (let k = 0; k < ivs.length; k++) {
        const s0 = ivs[k][0] * 0.1, s1 = ivs[k][1] * 0.1;
        if (s1 <= shStart || s0 >= shEnd) continue;
        const c0 = Math.max(shStart, s0), c1 = Math.min(shEnd, s1);
        const sx = GANTT_LABEL_W + (c0 - shStart) * scaleX;
        const sw = Math.max(2.0, (c1 - c0) * scaleX);
        ctxGanttBg.fillRect(sx, y + 1.5, sw, GANTT_LINE_ROW_H - 3);
      }
      ctxGanttBg.fillStyle = '#065f46';
      const shortU = u === 'CONVEYING ASSY' ? 'CONV' : u;
      ctxGanttBg.fillText(`● ${shortU}`, 4, y + 8);
    }
    ctxGanttBg.fillStyle = '#cbd5e1';
    ctxGanttBg.fillRect(0, vehTopY - 2, wrapW, 1.5);
  }

  // Vehicle rows — zero save()/restore() in segment loop, strictly sliced to active shift
  const filtering = selectedStates.size > 0;
  const idleAlpha = filtering && !selectedStates.has(5) ? 0.28 : 1.0;
  ctxGanttBg.font = '600 9.5px ui-monospace, Consolas, monospace';
  ctxGanttBg.textAlign = 'left';

  for (let i = 0; i < ganttVehicles.length; i++) {
    const v = ganttVehicles[i];
    const y = vehTopY + i * GANTT_ROW_H;
    ctxGanttBg.globalAlpha = 1.0;
    ctxGanttBg.fillStyle = v.id === selectedVehicleId ? '#dbeafe' : (i % 2 === 0 ? '#f8fafc' : '#ffffff');
    ctxGanttBg.fillRect(0, y, wrapW, GANTT_ROW_H);

    ctxGanttBg.globalAlpha = idleAlpha;
    ctxGanttBg.fillStyle = '#e2e8f0';
    ctxGanttBg.fillRect(GANTT_LABEL_W, y + 2, plotW, GANTT_ROW_H - 4);

    // Draw dimmed segments first, then highlighted segments cleanly
    const segs = v.segs;
    const startIdx = firstSegAfter(segs, shStart);
    const barH = GANTT_ROW_H - 4;
    const barY = y + 2;
    let lastAlpha = -1;
    let lastCol = '';
    for (let k = startIdx; k < segs.length; k++) {
      const seg = segs[k];
      if (seg[0] >= shEnd) break;
      const t0 = seg[0] < shStart ? shStart : seg[0];
      const t1 = seg[1] > shEnd ? shEnd : seg[1];
      const stIdx = seg[2];
      const match = !filtering || selectedStates.has(stIdx);
      const a = filtering ? (match ? 1.0 : 0.12) : 1.0;
      const col = STATE_COLORS[stIdx];
      if (a !== lastAlpha) { ctxGanttBg.globalAlpha = a; lastAlpha = a; }
      if (col !== lastCol) { ctxGanttBg.fillStyle = col; lastCol = col; }
      const sx = GANTT_LABEL_W + (t0 - shStart) * scaleX;
      const sw = Math.max(filtering && match ? 1.8 : 0.9, (t1 - t0) * scaleX);
      ctxGanttBg.fillRect(sx, barY, sw, barH);
    }

    ctxGanttBg.globalAlpha = 1.0;
    ctxGanttBg.fillStyle = v.id === selectedVehicleId ? '#1d4ed8' : '#0f172a';
    ctxGanttBg.fillText(v.id, 6, y + 10.5);
  }

  // First stockout vertical dashed line (if within active shift)
  if (sc.first_stop_s !== null && sc.first_stop_s >= shStart && sc.first_stop_s <= shEnd) {
    const sx = GANTT_LABEL_W + ((sc.first_stop_s - shStart) / shSpan) * plotW;
    ctxGanttBg.strokeStyle = '#dc2626';
    ctxGanttBg.lineWidth = 1.5;
    ctxGanttBg.setLineDash([3, 2]);
    ctxGanttBg.beginPath(); ctxGanttBg.moveTo(sx, 0); ctxGanttBg.lineTo(sx, totalH); ctxGanttBg.stroke();
    ctxGanttBg.setLineDash([]);
  }

  document.getElementById('gantt-meta').textContent = tUI().ganttMeta(ganttVehicles.length, shSpan.toFixed(0));
  ganttDirty = false;
}

function renderGantt() {
  if (!DES_TRACES) return;
  if (ganttDirty) rebuildGanttCache();
  // O(1) fast blit + single playhead stroke (< 0.2 ms/frame — zero layout reflow, zero freeze!)
  ctxGantt.setTransform(1, 0, 0, 1, 0, 0);
  ctxGantt.drawImage(ganttBgCanvas, 0, 0);
  const { totalH, plotW, shStart, shSpan, dpr } = ganttLayout;
  ctxGantt.setTransform(dpr, 0, 0, dpr, 0, 0);
  const relT = Math.max(0, Math.min(shSpan, simTime - shStart));
  const pxNow = GANTT_LABEL_W + (relT / shSpan) * plotW;
  ctxGantt.strokeStyle = '#0f172a';
  ctxGantt.lineWidth = 2;
  ctxGantt.beginPath(); ctxGantt.moveTo(pxNow, 0); ctxGantt.lineTo(pxNow, totalH); ctxGantt.stroke();
}

function scrubGanttFromEvent(e) {
  const sc = DES_TRACES.scenarios[currentKey];
  const { shStart, shSpan } = activeShiftBounds(sc);
  const r = canvasGantt.getBoundingClientRect();
  const plotW = Math.max(1, r.width - GANTT_LABEL_W - 10);
  const frac = Math.max(0, Math.min(1, (e.clientX - r.left - GANTT_LABEL_W) / plotW));
  simTime = shStart + frac * shSpan;
  const rowIdx = Math.floor((e.clientY - r.top - ganttLayout.vehTopY) / GANTT_ROW_H);
  if (rowIdx >= 0 && rowIdx < ganttVehicles.length && ganttVehicles[rowIdx].id !== selectedVehicleId) {
    selectedVehicleId = ganttVehicles[rowIdx].id;
    if (followCam.active) startFollowVehicle(selectedVehicleId, followCam.pov);
    ganttDirty = true;
  }
  renderFrame(true);
}

canvasGantt.addEventListener('pointerdown', e => {
  ganttDragging = true;
  canvasGantt.setPointerCapture(e.pointerId);
  scrubGanttFromEvent(e);
});
canvasGantt.addEventListener('pointermove', e => {
  if (!DES_TRACES) return;
  if (ganttDragging) scrubGanttFromEvent(e);
  const sc = DES_TRACES.scenarios[currentKey];
  const { shStart, shSpan } = activeShiftBounds(sc);
  const r = canvasGantt.getBoundingClientRect();
  const yRel = e.clientY - r.top;
  const plotW = Math.max(1, r.width - GANTT_LABEL_W - 10);
  const xIn = e.clientX - r.left - GANTT_LABEL_W;
  if (xIn < 0 || xIn > plotW) {
    tipEl.hidden = true;
    return;
  }
  const tHover = shStart + (xIn / plotW) * shSpan;
  // Hover tooltip for Line RUN / STOP status strip
  if (ganttActiveLines.length && yRel >= GANTT_TOP_H && yRel < ganttLayout.vehTopY - 2) {
    const li = Math.floor((yRel - GANTT_TOP_H) / GANTT_LINE_ROW_H);
    const u = ganttActiveLines[li];
    if (u) {
      const ivs = (sc.line_stops && sc.line_stops[u]) || [];
      let hit = null;
      for (let k = 0; k < ivs.length; k++) {
        if (tHover >= ivs[k][0] * 0.1 - 15 && tHover <= ivs[k][1] * 0.1 + 15) { hit = ivs[k]; break; }
      }
      tipEl.hidden = false;
      tipEl.style.left = Math.min(window.innerWidth - 300, e.clientX + 12) + 'px';
      tipEl.style.top = Math.max(8, e.clientY - 68) + 'px';
      if (hit) {
        const skRaw = DES_TRACES && DES_TRACES.skus ? DES_TRACES.skus[hit[2]] : null;
        const partTxt = skRaw ? `${skRaw[0]} (${skRaw[3]} · ${MODE_NAMES[skRaw[5]] || ''})` : `#${hit[2]}`;
        const dMin = ((hit[1] - hit[0]) * 0.1 / 60).toFixed(2);
        tipEl.innerHTML = currentLang === 'ja'
          ? `<strong>${escapeHtml(u)}：ライン停止</strong><br>原因：${escapeHtml(partTxt)}<br>停止時間：<b>${dMin} 分</b>`
          : `<strong>${escapeHtml(u)}: DỪNG LINE</strong><br>Nguyên nhân: ${escapeHtml(partTxt)}<br>Thời lượng: <b>${dMin} phút</b>`;
      } else {
        tipEl.innerHTML = currentLang === 'ja'
          ? `<strong>${escapeHtml(u)}</strong>：通常稼働中（Takt 115s）`
          : `<strong>${escapeHtml(u)}</strong>: Đang sản xuất bình thường (Takt 115s)`;
      }
      return;
    }
  }
  const rowIdx = Math.floor((yRel - ganttLayout.vehTopY) / GANTT_ROW_H);
  if (rowIdx < 0 || rowIdx >= ganttVehicles.length) {
    tipEl.hidden = true;
    return;
  }
  const v = ganttVehicles[rowIdx];
  const seg = findSegmentAt(v.segs, tHover);
  tipEl.hidden = false;
  tipEl.style.left = Math.min(window.innerWidth - 300, e.clientX + 12) + 'px';
  tipEl.style.top = Math.max(8, e.clientY - 68) + 'px';
  if (seg) {
    tipEl.innerHTML = tUI().tipSeg(
      escapeHtml(v.id), escapeHtml(stateLabel(seg[2])), seg[0], seg[1],
      (seg[1] - seg[0]).toFixed(1), seg[4], seg[5], escapeHtml(friendlyNote(noteText(seg[6])))
    );
  } else {
    tipEl.innerHTML = tUI().tipIdle(escapeHtml(v.id), tHover.toFixed(0));
  }
});
canvasGantt.addEventListener('pointerup', () => { ganttDragging = false; });
canvasGantt.addEventListener('pointerleave', () => { ganttDragging = false; tipEl.hidden = true; });

