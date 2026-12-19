// ---------------------------------------------------------------------------
// Telemetry, FlexSim Utilization Donuts, Live Watchlist & STD Sawtooth Chart
// ---------------------------------------------------------------------------
let lastDonutStats = {};
let donutHover = null; // { fleet, stateIdx, source: 'pointer'|'focus'|'touch', x, y }
let donutTipHideTimer = null;
let lastDonutPointerType = 'mouse';
const donutTipEl = document.getElementById('donut-tip');

function describeDonutArcPath(cx, cy, r, a0, sweep) {
  if (sweep >= Math.PI * 1.998) {
    return `M ${cx} ${(cy - r).toFixed(2)} A ${r} ${r} 0 1 1 ${cx} ${(cy + r).toFixed(2)} A ${r} ${r} 0 1 1 ${cx} ${(cy - r).toFixed(2)}`;
  }
  const a1 = a0 + sweep;
  const x0 = cx + r * Math.cos(a0);
  const y0 = cy + r * Math.sin(a0);
  const x1 = cx + r * Math.cos(a1);
  const y1 = cy + r * Math.sin(a1);
  const largeArc = sweep > Math.PI ? 1 : 0;
  return `M ${x0.toFixed(2)} ${y0.toFixed(2)} A ${r} ${r} 0 ${largeArc} 1 ${x1.toFixed(2)} ${y1.toFixed(2)}`;
}

function makeDonutSvg(fleet, count, pctMap, centerText) {
  const ui = tUI();
  const r = 32, cx = 43, cy = 43;
  const filtering = selectedStates.size > 0;
  let curAngle = -Math.PI / 2;
  let arcs = '';
  if (count > 0) {
    for (let i = 0; i < STATES.length; i++) {
      const val = Math.max(0, pctMap[STATES[i]] || 0);
      if (val <= 0.05) continue;
      const sweep = Math.min(Math.PI * 2, (val / 100) * Math.PI * 2);
      const d = describeDonutArcPath(cx, cy, r, curAngle, sweep);
      curAngle += sweep;
      const isSel = selectedStates.has(i);
      const cls = 'donut-arc' + (filtering ? (isSel ? ' is-selected' : ' is-dimmed') : '');
      const label = `${fleet}: ${ui.legendItems[i]} ${val.toFixed(1)}%`;
      arcs += `<path class="${cls}" d="${d}" fill="none" stroke="${STATE_COLORS[i]}" stroke-width="11" stroke-linecap="butt" data-fleet="${fleet}" data-state-idx="${i}" data-pct="${val.toFixed(1)}" tabindex="0" role="button" aria-pressed="${isSel ? 'true' : 'false'}" aria-label="${escapeHtml(label)}"/>`;
    }
  }
  const centerHit = count > 0
    ? `<circle class="donut-center-hit" cx="${cx}" cy="${cy}" r="22" data-fleet="${fleet}" data-state-idx="-1"/>`
    : '';
  return `<svg viewBox="0 0 86 86" role="img" aria-label="${escapeHtml(fleet + ' ' + centerText)}"><circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="#e2e8f0" stroke-width="11"/>${arcs}${centerHit}<text class="donut-center-val" data-default-center="${escapeHtml(centerText)}" x="${cx}" y="${cy + 4}" text-anchor="middle" font-family="ui-monospace,Consolas,monospace" font-size="13" font-weight="700" fill="#0f172a">${centerText}</text></svg>`;
}

function buildDonutMetaHtml(stats) {
  const ui = tUI();
  if (!stats || stats.count === 0) return escapeHtml(ui.noneText);
  if (selectedStates.size === 0) return '';
  const items = [];
  for (let i = 0; i < STATES.length; i++) {
    if (!selectedStates.has(i)) continue;
    const val = (stats.avgPct[STATES[i]] || 0).toFixed(1);
    items.push(
      `<button type="button" class="donut-chip" data-fleet="${stats.fleet}" data-state-idx="${i}" title="${escapeHtml(ui.legendItems[i] + ' — ' + ui.donutTipUnpin)}"><span class="swatch" style="background:${STATE_COLORS[i]}"></span><span>${escapeHtml(ui.legendShort[i])}</span><b>${val}%</b></button>`
    );
  }
  return items.join('');
}

function positionDonutTip(x, y, anchorEl) {
  if (!donutTipEl || donutTipEl.hidden) return;
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const tw = donutTipEl.offsetWidth || 226;
  const th = donutTipEl.offsetHeight || 190;
  const grid = document.getElementById('donut-grid');
  const card = anchorEl && anchorEl.closest ? anchorEl.closest('.donut-card') : null;
  const cardRect = card ? card.getBoundingClientRect() : (anchorEl ? anchorEl.getBoundingClientRect() : null);
  const gridRect = grid ? grid.getBoundingClientRect() : cardRect;
  let left;
  let top;
  if (gridRect && gridRect.left - tw - 12 >= 8) {
    // Desktop right-sidebar layout: sit cleanly to the left of all 4 donuts so none are obscured
    left = gridRect.left - tw - 12;
    top = cardRect ? (cardRect.top + cardRect.height / 2 - th / 2) : gridRect.top;
  } else if (cardRect) {
    // Narrow/mobile layout: place cleanly above or below the inspected card
    left = cardRect.left + cardRect.width / 2 - tw / 2;
    if (cardRect.top - th - 10 >= 8) top = cardRect.top - th - 10;
    else top = cardRect.bottom + 10;
  } else {
    left = (x || 0) - tw - 12;
    top = (y || 0) - th / 2;
  }
  left = Math.max(8, Math.min(vw - tw - 8, left));
  top = Math.max(8, Math.min(vh - th - 8, top));
  donutTipEl.style.left = `${Math.round(left)}px`;
  donutTipEl.style.top = `${Math.round(top)}px`;
}

function renderDonutTipContent(fleet, stateIdx) {
  const stats = lastDonutStats[fleet];
  if (!stats || stats.count === 0 || !donutTipEl) return;
  const ui = tUI();
  const scope = donutCumMode ? ui.donutTipScopeCum : ui.donutTipScopeAll;
  const isSlice = stateIdx >= 0 && stateIdx < STATES.length;
  const heroPct = isSlice ? (stats.avgPct[STATES[stateIdx]] || 0) : stats.util;
  const heroMin = (heroPct / 100) * stats.winLen / 60;
  const heroColor = isSlice ? STATE_COLORS[stateIdx] : '#0f172a';
  const heroLabel = isSlice ? ui.legendItems[stateIdx] : ui.donutTipAllTitle;
  const rowsHtml = STATES.map((s, i) => {
    const v = stats.avgPct[s] || 0;
    const activeCls = (isSlice && i === stateIdx) ? ' is-active' : '';
    return `<div class="donut-tip-row${activeCls}"><span class="swatch" style="background:${STATE_COLORS[i]}"></span><span>${escapeHtml(ui.legendItems[i])}</span><span class="dt-val">${v.toFixed(1)}%</span></div>`;
  }).join('');
  const footRight = isSlice
    ? (selectedStates.has(stateIdx) ? ui.donutTipUnpin : ui.donutTipPin)
    : scope;
  donutTipEl.innerHTML =
    `<div class="donut-tip-head"><span>${escapeHtml(fleet)} (${escapeHtml(ui.unitVeh(stats.count))})</span><span style="color:#94a3b8;font-weight:500">${escapeHtml(scope)}</span></div>` +
    `<div class="donut-tip-hero"><span class="swatch" style="background:${heroColor}"></span><span>${escapeHtml(heroLabel)}</span><span class="donut-tip-hero-val">${heroPct.toFixed(1)}% <span style="font-weight:400;font-size:10px;color:#cbd5e1">(${escapeHtml(ui.donutTipMin(heroMin))})</span></span></div>` +
    `<div class="donut-tip-list">${rowsHtml}</div>` +
    `<div class="donut-tip-foot"><span>${escapeHtml(ui.donutTipActive(stats.util.toFixed(1)))}</span><span>${escapeHtml(footRight)}</span></div>`;
}

function applyDonutHoverVisuals() {
  const grid = document.getElementById('donut-grid');
  if (!grid) return;
  const filtering = selectedStates.size > 0;
  grid.querySelectorAll('.donut-card').forEach(card => {
    const f = card.dataset.fleet;
    const isCardHover = Boolean(donutHover && donutHover.fleet === f);
    card.classList.toggle('is-inspecting', isCardHover);
    const centerTextEl = card.querySelector('.donut-center-val');
    if (centerTextEl) {
      const defTxt = centerTextEl.dataset.defaultCenter || '-';
      if (isCardHover && donutHover.stateIdx >= 0 && lastDonutStats[f]) {
        const val = (lastDonutStats[f].avgPct[STATES[donutHover.stateIdx]] || 0).toFixed(1) + '%';
        centerTextEl.textContent = val;
      } else {
        centerTextEl.textContent = defTxt;
      }
    }
    card.querySelectorAll('.donut-arc').forEach(arc => {
      const idx = Number(arc.dataset.stateIdx);
      const isHovered = isCardHover && donutHover.stateIdx === idx;
      const isSel = selectedStates.has(idx);
      arc.classList.toggle('is-hovered', isHovered);
      arc.classList.toggle('is-selected', filtering && isSel);
      arc.classList.toggle('is-dimmed', (isCardHover && donutHover.stateIdx >= 0 && !isHovered) || (!isCardHover && filtering && !isSel));
      arc.setAttribute('aria-pressed', isSel ? 'true' : 'false');
    });
  });
}

function syncDonutsSelectionUI() {
  const grid = document.getElementById('donut-grid');
  if (!grid) return;
  grid.querySelectorAll('.donut-card').forEach(card => {
    const f = card.dataset.fleet;
    const metaEl = card.querySelector('.donut-meta');
    if (metaEl && lastDonutStats[f]) {
      metaEl.innerHTML = buildDonutMetaHtml(lastDonutStats[f]);
    }
  });
  applyDonutHoverVisuals();
  if (donutHover && donutTipEl && !donutTipEl.hidden) {
    renderDonutTipContent(donutHover.fleet, donutHover.stateIdx);
  }
}

function showDonutInspect(fleet, stateIdx, source, x, y, anchorEl) {
  if (!lastDonutStats[fleet] || lastDonutStats[fleet].count === 0) return;
  if (donutTipHideTimer) { clearTimeout(donutTipHideTimer); donutTipHideTimer = null; }
  donutHover = { fleet, stateIdx, source, x, y, anchorEl };
  applyDonutHoverVisuals();
  renderDonutTipContent(fleet, stateIdx);
  donutTipEl.hidden = false;
  positionDonutTip(x, y, anchorEl);
}

function hideDonutInspect() {
  if (donutTipHideTimer) { clearTimeout(donutTipHideTimer); donutTipHideTimer = null; }
  donutHover = null;
  if (donutTipEl) donutTipEl.hidden = true;
  applyDonutHoverVisuals();
}

function scheduleHideDonutInspect(delayMs = 130) {
  if (donutTipHideTimer) clearTimeout(donutTipHideTimer);
  donutTipHideTimer = setTimeout(() => {
    donutTipHideTimer = null;
    if (donutHover && donutHover.source === 'pointer') hideDonutInspect();
  }, delayMs);
}

function toggleDonutStateFilter(stateIdx) {
  if (stateIdx < 0 || stateIdx >= STATES.length) return;
  if (selectedStates.has(stateIdx)) selectedStates.delete(stateIdx);
  else selectedStates.add(stateIdx);
  syncLegendFilterUI();
  ganttDirty = true;
  renderFrame(true);
}

function renderDonuts(sc, cumulative) {
  const ui = tUI();
  const grid = document.getElementById('donut-grid');
  const { shStart, shEnd } = activeShiftBounds(sc);
  const tWinEnd = cumulative ? Math.max(shStart + 1, Math.min(shEnd, simTime)) : shEnd;
  const winLen = Math.max(1, tWinEnd - shStart);
  const prevFocus = document.activeElement && document.activeElement.closest && document.activeElement.closest('#donut-grid')
    ? { fleet: document.activeElement.dataset.fleet, stateIdx: document.activeElement.dataset.stateIdx }
    : null;
  let html = '';
  for (const f of FLEETS) {
    const list = sc.vehicles.filter(v => v.fleet === f);
    if (!list.length) {
      lastDonutStats[f] = { fleet: f, count: 0, util: 0, avgPct: { Idle: 100 }, winLen };
      html += `<div class="donut-card" data-fleet="${f}"><div class="donut-title">${f} (0)</div>${makeDonutSvg(f, 0, { Idle: 100 }, '-')}<div class="donut-meta">${escapeHtml(ui.noneText)}</div></div>`;
      continue;
    }
    const avgPct = {};
    for (const s of STATES) avgPct[s] = 0;
    if (!cumulative && sc.n_shifts === 1) {
      for (const v of list) for (const s of STATES) avgPct[s] += v.pct[s] / list.length;
    } else {
      const denom = list.length * winLen;
      for (const v of list) {
        let act = 0;
        const startIdx = firstSegAfter(v.segs, shStart);
        for (let k = startIdx; k < v.segs.length; k++) {
          const seg = v.segs[k];
          if (seg[0] >= tWinEnd) break;
          const d = Math.min(tWinEnd, seg[1]) - Math.max(shStart, seg[0]);
          if (d > 0) {
            avgPct[STATES[seg[2]]] += (d / denom) * 100;
            act += d;
          }
        }
        avgPct.Idle += (Math.max(0, winLen - act) / denom) * 100;
      }
    }
    const util = 100 - avgPct.Idle;
    lastDonutStats[f] = { fleet: f, count: list.length, util, avgPct, winLen };
    html += `<div class="donut-card" data-fleet="${f}"><div class="donut-title">${f} (${list.length})</div>${makeDonutSvg(f, list.length, avgPct, util.toFixed(1) + '%')}<div class="donut-meta">${buildDonutMetaHtml(lastDonutStats[f])}</div></div>`;
  }
  grid.innerHTML = html;
  if (prevFocus && prevFocus.fleet && prevFocus.stateIdx !== undefined) {
    const el = grid.querySelector(`.donut-arc[data-fleet="${prevFocus.fleet}"][data-state-idx="${prevFocus.stateIdx}"]`);
    if (el) el.focus({ preventScroll: true });
  }
  if (donutHover) {
    applyDonutHoverVisuals();
    if (donutTipEl && !donutTipEl.hidden) {
      renderDonutTipContent(donutHover.fleet, donutHover.stateIdx);
    }
  }
}

(function wireDonutInteractions() {
  const grid = document.getElementById('donut-grid');
  if (!grid || !donutTipEl) return;
  grid.addEventListener('pointerdown', e => {
    lastDonutPointerType = e.pointerType || 'mouse';
  });
  grid.addEventListener('pointerover', e => {
    if (e.pointerType === 'touch') return;
    const hit = e.target.closest('.donut-arc, .donut-center-hit');
    if (hit) {
      showDonutInspect(hit.dataset.fleet, Number(hit.dataset.stateIdx), 'pointer', e.clientX, e.clientY, hit);
    }
  });
  grid.addEventListener('pointermove', e => {
    if (e.pointerType === 'touch') return;
    const hit = e.target.closest('.donut-arc, .donut-center-hit');
    if (hit) {
      const f = hit.dataset.fleet;
      const idx = Number(hit.dataset.stateIdx);
      if (!donutHover || donutHover.fleet !== f || donutHover.stateIdx !== idx || donutHover.source !== 'pointer') {
        showDonutInspect(f, idx, 'pointer', e.clientX, e.clientY, hit);
      } else {
        donutHover.x = e.clientX;
        donutHover.y = e.clientY;
        positionDonutTip(e.clientX, e.clientY, hit);
      }
    } else if (donutHover && donutHover.source === 'pointer') {
      scheduleHideDonutInspect(120);
    }
  });
  grid.addEventListener('pointerleave', () => {
    if (donutHover && donutHover.source === 'pointer') scheduleHideDonutInspect(150);
  });
  donutTipEl.addEventListener('pointerenter', () => {
    if (donutTipHideTimer) { clearTimeout(donutTipHideTimer); donutTipHideTimer = null; }
  });
  donutTipEl.addEventListener('pointerleave', () => {
    if (donutHover && donutHover.source === 'pointer') scheduleHideDonutInspect(120);
  });
  grid.addEventListener('focusin', e => {
    if (!e.target.matches || !e.target.matches('.donut-arc')) return;
    const card = e.target.closest('.donut-card') || e.target;
    showDonutInspect(e.target.dataset.fleet, Number(e.target.dataset.stateIdx), 'focus', null, null, card);
  });
  grid.addEventListener('focusout', e => {
    if (donutHover && donutHover.source === 'focus' && (!e.relatedTarget || !grid.contains(e.relatedTarget))) {
      hideDonutInspect();
    }
  });
  grid.addEventListener('click', e => {
    const chip = e.target.closest('.donut-chip[data-state-idx]');
    if (chip) {
      toggleDonutStateFilter(Number(chip.dataset.stateIdx));
      return;
    }
    const hit = e.target.closest('.donut-arc, .donut-center-hit');
    if (!hit) return;
    const f = hit.dataset.fleet;
    const idx = Number(hit.dataset.stateIdx);
    const card = hit.closest('.donut-card') || hit;
    if (lastDonutPointerType === 'touch') {
      if (idx < 0) {
        showDonutInspect(f, -1, 'touch', null, null, card);
        return;
      }
      if (!donutHover || donutHover.source !== 'touch' || donutHover.fleet !== f || donutHover.stateIdx !== idx) {
        showDonutInspect(f, idx, 'touch', null, null, card);
        return;
      }
      toggleDonutStateFilter(idx);
      showDonutInspect(f, idx, 'touch', null, null, card);
    } else if (idx >= 0) {
      toggleDonutStateFilter(idx);
      showDonutInspect(f, idx, 'pointer', e.clientX, e.clientY, hit);
    }
  });
  grid.addEventListener('keydown', e => {
    if (!e.target.matches || !e.target.matches('.donut-arc')) return;
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      const idx = Number(e.target.dataset.stateIdx);
      const f = e.target.dataset.fleet;
      const card = e.target.closest('.donut-card') || e.target;
      toggleDonutStateFilter(idx);
      showDonutInspect(f, idx, 'focus', null, null, card);
    }
  });
  document.addEventListener('pointerdown', e => {
    if (donutHover && donutHover.source === 'touch' && !grid.contains(e.target) && !donutTipEl.contains(e.target)) {
      hideDonutInspect();
    }
  });
})();

function renderTelemetryStatic() {
  if (!DES_TRACES) return;
  const ui = tUI();
  const sc = DES_TRACES.scenarios[currentKey];
  const fc = sc.fleet_counts;
  const totalV = fc.ACR + fc.CTU + fc.AGV + fc.AMM;
  document.getElementById('kpi-total').textContent = ui.unitVeh(totalV);
  document.getElementById('kpi-split').textContent = `${fc.ACR} ACR, ${fc.CTU} CTU, ${fc.AGV} AGV, ${fc.AMM} AMM`;

  const stopEl = document.getElementById('kpi-stop');
  if (sc.first_stop_s === null) {
    stopEl.innerHTML = `<span class="pill pill-ok">${ui.noStopPill}</span>`;
    document.getElementById('kpi-stop-sub').textContent = ui.noStopSub;
  } else {
    stopEl.innerHTML = `<span class="pill pill-crit">${ui.stopAtPill(sc.first_stop_s.toFixed(0))}</span>`;
    document.getElementById('kpi-stop-sub').textContent = sc.first_stop_info;
  }
  const kbBadge = document.getElementById('kanban-mode-badge');
  if (kbBadge) {
    kbBadge.textContent = sc.line_wait_on_stockout ? ui.kanbanStopMode : ui.kanbanNoWaitMode;
  }
  renderKanbanPanel(sc);

  document.getElementById('kpi-door').textContent = ui.doorRate(sc.door_passages_h);
  document.getElementById('kpi-door-sub').textContent = ui.doorPeakSub(sc.door_peak_h);
  document.getElementById('hud-door').textContent = ui.hudDoor(sc.door_passages_h, sc.door_peak_h);

  const stBox = document.getElementById('startup-box');
  const stInfo = sc.startup;
  if (stBox && stInfo && (stInfo.all_lines_ready_s > 0 || stInfo.day1_stops > 0)) {
    const mode = sc.init_stock_mode || 'steady';
    const rPol = sc.rack_policy || 'flexible';
    const pMode = sc.pull_trigger_mode || 'box_place';
    const lr = stInfo.line_ready_s || {};
    const mm = stInfo.day1_missed_machines || {};
    const activeUnitsArr = Array.isArray(sc.active_units) && sc.active_units.length ? sc.active_units : ['FUSER', 'CONVEYING ASSY', 'DLP', 'IMAGE'];
    const lineShort = [['FUSER', 'F'], ['CONVEYING ASSY', 'C'], ['DLP', 'D'], ['IMAGE', 'I']].filter(([u]) => activeUnitsArr.includes(u));
    const linesStr = lineShort.map(([u, tag]) => `${tag} ${((lr[u] || 0) / 60).toFixed(0)}m`).join(' / ');
    const missStr = lineShort.map(([u, tag]) => `${tag} ${mm[u] || 0}`).join(' / ');
    const readyLine = (activeUnitsArr.length === 1 && (stInfo.all_lines_ready_s || 0) <= 0)
      ? (currentLang === 'ja' ? 'FUSER ライン 07:45 即稼働（待ち0分）' : 'Line FUSER sẵn sàng chạy ngay tại 07:45 (0 ph chờ)')
      : ui.startupReady((stInfo.all_lines_ready_s || 0) / 60, linesStr);
    stBox.className = 'startup-box' + ((mode === 'zero' || rPol === 'rigid_3_2' || pMode === 'box_place_1box') ? ' is-crit' : '');
    stBox.innerHTML = `<strong>${escapeHtml(ui.startupTitle(mode, rPol, pMode))}</strong><div>${escapeHtml(readyLine)}</div><div class="startup-meta">${escapeHtml(ui.startupMissed(missStr, stInfo.day1_stops || 0, stInfo.day2to5_stops || 0, stInfo.short_skus_cnt || 0))}</div>`;
    stBox.hidden = false;
  } else if (stBox) {
    stBox.hidden = true;
  }

  renderDonuts(sc, donutCumMode);
  renderBlockingBreakdown(sc);
}

function renderWatchlist(invSnap) {
  const box = document.getElementById('watchlist-box');
  const cnt = document.getElementById('wl-count');
  if (!box || !invSnap) return;
  const ui = tUI();
  cnt.textContent = ui.wlCount(invSnap.nWarn, invSnap.nCrit);
  if (!invSnap.watchlist.length) {
    box.innerHTML = `<div class="std-note">${escapeHtml(ui.wlNoAlert)}</div>`;
    return;
  }
  box.innerHTML = invSnap.watchlist.map(ev => {
    const cls = ev.status === 2 ? 'st-crit' : ev.status === 1 ? 'st-warn' : 'st-ok';
    const rightTxt = ev.status === 2
      ? ui.wlCrit
      : ev.assignedVehId
        ? ui.wlAssigned(ev.assignedVehId, ev.etaS !== null ? ev.etaS : '?')
        : ev.onOrder > 0 ? ui.wlQueued : ui.wlMinLeft(ev.minLeft);
    return `<div class="wl-row ${cls}" data-wl-st="${escapeHtml(ev.sk.stKey)}" data-wl-sku="${ev.sidx}" data-wl-veh="${escapeHtml(ev.assignedVehId || '')}">
      <div class="wl-main">${escapeHtml(ev.sk.part_no)} · ${escapeHtml(ev.sk.unit)} ${escapeHtml(ev.sk.std)}</div>
      <div class="wl-eta">${escapeHtml(rightTxt)}</div>
      <div class="wl-sub">${ev.sk.mode} · ${ev.hand.toFixed(0)}/${ev.sk.rop.toFixed(0)}${currentLang === 'ja' ? '個' : ' pcs'} (${fmtBoxQty(ev.boxes, currentLang === 'ja')}) · ${ui.wlMinLeft(ev.minLeft)}</div>
      <div class="wl-sub"></div>
    </div>`;
  }).join('');
}

function buildSawtoothSvg(sidx, sc, compact = false) {
  if (!currentInvIdx || sidx === null || sidx < 0 || sidx >= currentInvIdx.skus.length) return '';
  const sk = currentInvIdx.skus[sidx];
  const { shStart, shEnd } = activeShiftBounds(sc);
  const t0 = sawtoothAllShifts ? 0 : shStart;
  const t1 = sawtoothAllShifts ? sc.horizon_s : shEnd;
  const span = Math.max(1, t1 - t0);
  const taktS = currentInvIdx.taktS;
  const dels = currentInvIdx.deliveriesBySku[sidx];
  const sos = currentInvIdx.stockoutsBySku[sidx];

  // Collect exact sample timestamps: endpoints + every ~8 ticks + exact pre/post deliveries & stockouts
  const stepTicks = sawtoothAllShifts ? 10 : 3;
  const ptsT = [t0, t1];
  const kStart = Math.ceil(t0 / taktS);
  const kEnd = Math.floor(t1 / taktS);
  for (let k = kStart; k <= kEnd; k += stepTicks) ptsT.push(k * taktS);
  const delDots = [];
  for (const d of dels) {
    if (d[0] >= t0 && d[0] <= t1) {
      ptsT.push(Math.max(t0, d[0] - 0.2), d[0]);
      delDots.push(d);
    }
  }
  const soDots = [];
  for (const st of sos) {
    if (st >= t0 && st <= t1) {
      ptsT.push(st);
      soDots.push(st);
    }
  }
  ptsT.sort((a, b) => a - b);

  const samples = [];
  let yMax = Math.max(sk.rop * 1.4, sk.max_boxes * sk.qty_box, sk.init_hand * 1.05, 1);
  let prevT = -1;
  for (const ts of ptsT) {
    if (ts - prevT < 0.05) continue;
    prevT = ts;
    const h = evalSkuAt(currentInvIdx, sidx, ts).hand;
    if (h > yMax) yMax = h * 1.05;
    samples.push([ts, h]);
  }

  const W = compact ? 460 : 310, H = compact ? 94 : 112, padL = compact ? 40 : 34, padR = 8, padT = 10, padB = 18;
  const pw = W - padL - padR, ph = H - padT - padB;
  const mapX = ts => padL + ((ts - t0) / span) * pw;
  const mapY = val => padT + ph - (Math.max(0, val) / yMax) * ph;

  const poly = samples.map(([ts, h]) => `${mapX(ts).toFixed(1)},${mapY(h).toFixed(1)}`).join(' ');
  const yRop = mapY(sk.rop);
  const yZero = mapY(0);
  const xNow = mapX(Math.max(t0, Math.min(t1, simTime)));
  const delCircles = delDots.slice(0, 60).map(d => `<circle cx="${mapX(d[0]).toFixed(1)}" cy="${mapY(d[2]).toFixed(1)}" r="2.5" fill="#10b981"/>`).join('');
  const soCircles = soDots.slice(0, 40).map(st => `<circle cx="${mapX(st).toFixed(1)}" cy="${yZero.toFixed(1)}" r="3.0" fill="#dc2626"/>`).join('');
  const axFs = compact ? 10 : 8.5;

  return `<svg class="sawtooth-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="${escapeHtml(sk.part_no)}">
    <rect x="${padL}" y="${padT}" width="${pw}" height="${ph}" fill="#f8fafc" stroke="#e2e8f0" stroke-width="0.8"/>
    <line x1="${padL}" y1="${yRop.toFixed(1)}" x2="${W - padR}" y2="${yRop.toFixed(1)}" stroke="#f59e0b" stroke-width="1.2" stroke-dasharray="3 2"/>
    <text x="${padL + 3}" y="${Math.max(padT + axFs, yRop - 3).toFixed(1)}" font-size="${axFs}" font-weight="700" fill="#b45309">${escapeHtml(tUI().lblThreshold)} ${sk.rop.toFixed(0)}</text>
    <line x1="${padL}" y1="${yZero.toFixed(1)}" x2="${W - padR}" y2="${yZero.toFixed(1)}" stroke="#dc2626" stroke-width="1"/>
    <polyline fill="none" stroke="#1d4ed8" stroke-width="1.6" points="${poly}"/>
    ${delCircles}${soCircles}
    <line x1="${xNow.toFixed(1)}" y1="${padT}" x2="${xNow.toFixed(1)}" y2="${H - padB}" stroke="#0f172a" stroke-width="1.5"/>
    <text x="${padL - 4}" y="${padT + axFs - 1}" text-anchor="end" font-size="${axFs}" fill="#475569">${Math.round(yMax)}</text>
    <text x="${padL - 4}" y="${yZero.toFixed(1)}" text-anchor="end" font-size="${axFs}" fill="#475569">0</text>
    <text x="${padL}" y="${H - 4}" font-size="${axFs}" fill="#475569">${sawtoothAllShifts ? tUI().shiftShort(0) : '07:45'}</text>
    <text x="${W - padR}" y="${H - 4}" text-anchor="end" font-size="${axFs}" fill="#475569">${sawtoothAllShifts ? tUI().shiftShort(Math.max(0, (sc.n_shifts || 1) - 1)) : '16:41'}</text>
  </svg>`;
}

function renderStdInspector(sc) {
  const box = document.getElementById('std-insp-box');
  if (!box || !currentInvIdx) return;
  const ui = tUI();
  const initNote = ui.stdInitNoteByMode(sc.init_stock_mode || 'steady');
  if (!selectedStationKey || !currentInvIdx.byStation[selectedStationKey]) {
    box.innerHTML = `<div class="std-note">${escapeHtml(ui.stdEmpty)}</div><div class="std-note">${escapeHtml(initNote)}</div>`;
    return;
  }
  const stMeta = stationByKey[selectedStationKey];
  const skuIds = currentInvIdx.byStation[selectedStationKey];
  if (selectedSkuIdx === null || !skuIds.includes(selectedSkuIdx)) {
    selectedSkuIdx = skuIds[0];
  }
  const rows = skuIds.map(id => evalSkuAt(currentInvIdx, id, simTime)).sort((a, b) => a.minLeft - b.minLeft);
  const hdrTitle = stMeta ? ui.stdLineTitle(stMeta.unit, stMeta.std) : selectedStationKey;
  const listHtml = rows.map(ev => {
    const activeCls = ev.sidx === selectedSkuIdx ? ' is-active' : '';
    const pillCol = invStatusColorCss(ev.status);
    const vehTxt = ev.assignedVehId
      ? ui.wlAssigned(ev.assignedVehId, ev.etaS !== null ? ev.etaS : '?')
      : ev.onOrder > 0 ? ui.wlQueued : ui.wlSafe;
    return `<div class="std-sku-row${activeCls}" data-pick-sku="${ev.sidx}" data-pick-veh="${escapeHtml(ev.assignedVehId || '')}">
      <div><span class="swatch" style="display:inline-block;background:${pillCol}"></span> <b>${escapeHtml(ev.sk.part_no)}</b> <span style="color:var(--muted)">(${ev.sk.mode})</span></div>
      <div class="wl-eta">${ev.hand.toFixed(0)} / ${escapeHtml(ui.lblThreshold)} ${ev.sk.rop.toFixed(0)}</div>
      <div class="wl-sub">${escapeHtml(ev.sk.part_name || '')}</div>
      <div class="wl-sub" style="text-align:end">${escapeHtml(vehTxt)} · ${ui.wlMinLeft(ev.minLeft)}</div>
    </div>`;
  }).join('');

  const curSk = currentInvIdx.skus[selectedSkuIdx];
  const scopeLbl = sawtoothAllShifts ? ui.btnSawAll : ui.btnSawShift;
  let rackMetaHtml = '';
  if (stMeta) {
    const isJa = currentLang === 'ja';
    const sm = stMeta.std_supply_mode || (stMeta.hasCtu && stMeta.hasAgv ? 'ORI+NON_ORI' : (stMeta.hasCtu ? 'ORI' : 'NON_ORI'));
    const supLbl = sm === 'ORI+NON_ORI'
      ? (isJa ? 'STD上段：ORI＋非ORI（CTU＋AGV）' : 'Tầng trên STD: ORI + 非ORI (CTU + AGV)')
      : (sm === 'ORI'
        ? (isJa ? 'STD上段：ORI（CTU）' : 'Tầng trên STD: ORI (CTU)')
        : (isJa ? 'STD上段：非ORI（AGV）' : 'Tầng trên STD: 非ORI (AGV)'));
    const rearLbl = stMeta.hasCtu
      ? (isJa
        ? '両側ラック（左右・避難通路600mm）：平均9・最大11箱（Cellcon除く）｜作業台：Cellcon最大3箱｜ORI対応工程はSTD下段・改良段差棚の高段1階（1・2・3）を空オリコン返却用に常時空け'
        : 'Giá hông (trái/phải, lối thoát 600 mm): TB 9 · Tối đa 11 thùng ngoài Cellcon | Bàn: tối đa 3 Cellcon | Trạm có Oricon: luôn để trống vị trí 1, 2, 3 (tầng dưới STD & bên cao T1 giá cải tiến) để trả vỏ cho CTU')
      : (isJa
        ? '両側ラック（左右・避難通路600mm）：平均9・最大11箱（Cellcon除く）｜作業台：Cellcon最大3箱｜非ORI専用工程は改良段差棚の高段1階・STD下段奥（2・3）に収納可（空箱は作業台下へ返却）'
        : 'Giá hông (trái/phải, lối thoát 600 mm): TB 9 · Tối đa 11 thùng ngoài Cellcon | Bàn: tối đa 3 Cellcon | Trạm chỉ có hàng ngoài Oricon: được để thùng ở bên cao T1 giá cải tiến & tầng dưới STD khoang trong (trả vỏ dưới gầm bàn)');
    const f11 = stMeta.fast11_codes || [];
    const f11Pill = f11.length
      ? `<span class="std-rack-pill is-hot">${isJa ? `高消費品番（${f11.length}件）` : `Nhóm mã nhanh (${f11.length})`}</span>`
      : '';
    rackMetaHtml = `<div class="std-rack-meta">
      <span class="std-rack-pill${sm === 'ORI+NON_ORI' ? ' is-mix' : ''}">${escapeHtml(supLbl)}</span>
      <span class="std-rack-pill">${escapeHtml(rearLbl)}</span>
      ${f11Pill}
    </div>`;
  }
  box.innerHTML = `
    <div style="font-weight:700;color:var(--ink)">${escapeHtml(hdrTitle)} (${skuIds.length} ${escapeHtml(ui.lblCodeUnit)})</div>
    ${rackMetaHtml}
    <div class="std-sku-list">${listHtml}</div>
    <div class="sawtooth-wrap">
      <div class="sawtooth-hdr"><span>${escapeHtml(ui.stdSawTitle(curSk.part_no, scopeLbl))}</span><span>${escapeHtml(ui.stdRateFmt(curSk.usage, curSk.qty_box))}</span></div>
      ${buildSawtoothSvg(selectedSkuIdx, sc)}
    </div>
    <div class="std-note">${escapeHtml(initNote)}</div>`;
}

function selectStation(stKey, zoom3d = true, skuIdx = null, vehId = null, openPop = false) {
  selectedStationKey = stKey;
  if (skuIdx !== null && skuIdx !== undefined) selectedSkuIdx = skuIdx;
  else if (currentInvIdx && currentInvIdx.byStation[stKey]) selectedSkuIdx = currentInvIdx.byStation[stKey][0];
  if (vehId) {
    selectedVehicleId = vehId;
    ganttDirty = true;
  }
  if (openPop) {
    stationPopOpen = true;
    if (stKey !== stationPopLastKey) {
      stationPopFilter = 'all';
      stationPopLastKey = stKey;
    }
  }
  if (zoom3d && activeView === '3d' && stationByKey[stKey]) {
    const st = stationByKey[stKey];
    focusCameraOn(st.x, st.rackZ, 12, 13);
  }
  renderFrame(true);
}

function openStationPop(stKey, skuIdx = null, vehId = null, zoom3d = false) {
  if (!stKey) return;
  if (skuIdx === null && currentInvIdx && currentInvIdx.byStation[stKey]) {
    const ids = currentInvIdx.byStation[stKey];
    const rank = s => (s === 2 ? 0 : s === 1 ? 1 : s === 3 ? 2 : 3);
    const top = ids.map(id => evalSkuAt(currentInvIdx, id, simTime)).sort((a, b) => {
      const rd = rank(a.status) - rank(b.status);
      if (rd !== 0) return rd;
      const ra = a.hand / Math.max(1e-6, a.sk.rop);
      const rb = b.hand / Math.max(1e-6, b.sk.rop);
      return Math.abs(ra - rb) > 1e-4 ? (ra - rb) : (a.minLeft - b.minLeft);
    })[0];
    if (top) skuIdx = top.sidx;
  }
  selectStation(stKey, zoom3d, skuIdx, vehId, true);
}

function closeStationPop() {
  stationPopOpen = false;
  const pop = document.getElementById('station-pop');
  if (pop) pop.hidden = true;
  renderFrame(true);
}

function stepStationPop(delta) {
  const stMeta = selectedStationKey ? stationByKey[selectedStationKey] : null;
  if (!stMeta) return;
  const nextNum = ((stMeta.std_num - 1 + delta + 20) % 20) + 1;
  const nextKey = `${stMeta.unit}|STD${nextNum}`;
  if (stationByKey[nextKey]) openStationPop(nextKey, null, null, false);
}

function renderStationPop(sc) {
  const pop = document.getElementById('station-pop');
  if (!pop) return;
  if (!stationPopOpen || !selectedStationKey || !currentInvIdx || !sc) {
    pop.hidden = true;
    return;
  }
  const prevList = pop.querySelector('.st-part-list');
  const savedScroll = prevList ? prevList.scrollTop : 0;
  const sameStation = pop.dataset.stKey === selectedStationKey;

  const isJa = currentLang === 'ja';
  const ui = tUI();
  const stMeta = stationByKey[selectedStationKey];
  const stNum = stMeta ? stMeta.std_num : Number(String(selectedStationKey).replace(/.*STD/i, '')) || 1;
  const unitName = stMeta ? stMeta.unit : String(selectedStationKey).split('|')[0];
  const stdCode = stMeta ? stMeta.std : (String(selectedStationKey).split('|')[1] || `STD${stNum}`);
  const prevNum = ((stNum - 2 + 20) % 20) + 1;
  const nextNum = (stNum % 20) + 1;

  const skuIds = currentInvIdx.byStation[selectedStationKey] || [];
  if (skuIds.length && (selectedSkuIdx === null || !skuIds.includes(selectedSkuIdx))) {
    selectedSkuIdx = skuIds[0];
  }
  const statusRank = s => (s === 2 ? 0 : s === 1 ? 1 : s === 3 ? 2 : 3);
  const rows = skuIds.map(id => evalSkuAt(currentInvIdx, id, simTime)).sort((a, b) => {
    const rd = statusRank(a.status) - statusRank(b.status);
    if (rd !== 0) return rd;
    const ra = a.hand / Math.max(1e-6, a.sk.rop);
    const rb = b.hand / Math.max(1e-6, b.sk.rop);
    if (Math.abs(ra - rb) > 1e-4) return ra - rb;
    return a.minLeft - b.minLeft;
  });

  let nCrit = 0, nWarn = 0, nDeliv = 0, nOk = 0;
  const modeCounts = { CTU: 0, AGV: 0, AMM: 0 };
  for (const ev of rows) {
    if (ev.status === 2) nCrit++;
    else if (ev.status === 1) nWarn++;
    else if (ev.status === 3) nDeliv++;
    else nOk++;
    if (modeCounts[ev.sk.mode] !== undefined) modeCounts[ev.sk.mode]++;
  }
  const nThresh = nCrit + nWarn;
  if (['CTU', 'AGV', 'AMM'].includes(stationPopFilter) && !modeCounts[stationPopFilter]) {
    stationPopFilter = 'all';
  }
  const filtered = rows.filter(ev => {
    if (stationPopFilter === 'thresh') return ev.status === 2 || ev.status === 1;
    if (stationPopFilter === 'CTU' || stationPopFilter === 'AGV' || stationPopFilter === 'AMM') {
      return ev.sk.mode === stationPopFilter;
    }
    return true;
  });
  if (filtered.length && !filtered.some(ev => ev.sidx === selectedSkuIdx)) {
    selectedSkuIdx = filtered[0].sidx;
  }

  const shiftS = sc.shift_s || 27370;
  const shIdx = Math.min((sc.n_shifts || 1) - 1, Math.max(0, Math.floor(simTime / shiftS)));
  const inDay = Math.max(0, simTime - shIdx * shiftS);
  const clockStr = `${isJa ? `${shIdx + 1}日目` : `N${shIdx + 1}`} · ${activeToWallClock(inDay)}`;

  let rackMetaHtml = '';
  if (stMeta) {
    const sm = stMeta.std_supply_mode || (stMeta.hasCtu && stMeta.hasAgv ? 'ORI+NON_ORI' : (stMeta.hasCtu ? 'ORI' : 'NON_ORI'));
    const supLbl = sm === 'ORI+NON_ORI'
      ? (isJa ? 'STD上段: ORI＋非ORI' : 'STD: ORI + 非ORI')
      : (sm === 'ORI' ? (isJa ? 'STD上段: ORI (CTU)' : 'STD: ORI (CTU)') : (isJa ? 'STD上段: 非ORI (AGV)' : 'STD: 非ORI (AGV)'));
    const rearLbl = stMeta.hasCtu
      ? (isJa
        ? '両側ラック（左右・避難通路600mm）：平均9・最大11箱（Cellcon除く）｜作業台：Cellcon最大3箱｜ORI対応工程はSTD下段・改良段差棚の高段1階（1・2・3）を空オリコン返却用に常時空け'
        : 'Giá hông (trái/phải, lối thoát 600 mm): TB 9 · Tối đa 11 thùng ngoài Cellcon | Bàn: tối đa 3 Cellcon | Trạm có Oricon: luôn để trống vị trí 1, 2, 3 (tầng dưới STD & bên cao T1 giá cải tiến) để trả vỏ cho CTU')
      : (isJa
        ? '両側ラック（左右・避難通路600mm）：平均9・最大11箱（Cellcon除く）｜作業台：Cellcon最大3箱｜非ORI専用工程は改良段差棚の高段1階・STD下段奥（2・3）に収納可（空箱は作業台下へ返却）'
        : 'Giá hông (trái/phải, lối thoát 600 mm): TB 9 · Tối đa 11 thùng ngoài Cellcon | Bàn: tối đa 3 Cellcon | Trạm chỉ có hàng ngoài Oricon: được để thùng ở bên cao T1 giá cải tiến & tầng dưới STD khoang trong (trả vỏ dưới gầm bàn)');
    const f11 = stMeta.fast11_codes || [];
    const f11Pill = f11.length
      ? `<span class="std-rack-pill is-hot">${isJa ? `高消費品番 (${f11.length})` : `Nhóm mã nhanh (${f11.length})`}</span>`
      : '';
    rackMetaHtml = `<div class="st-meta-bar">
      <span class="std-rack-pill${sm === 'ORI+NON_ORI' ? ' is-mix' : ''}" title="${isJa ? 'ORI＝オリコン箱（CTU搬送）・非ORI＝非オリコン箱（AGV搬送）' : 'ORI = thùng Oricon (xe CTU cấp) · 非ORI = thùng ngoài Oricon (xe AGV cấp)'}">${escapeHtml(supLbl)}</span>
      <span class="std-rack-pill">${escapeHtml(rearLbl)}</span>
      ${f11Pill}
    </div>`;
  }

  const filterChips = [
    `<button type="button" class="st-fchip${stationPopFilter === 'all' ? ' is-on' : ''}" data-st-filter="all">${isJa ? '全て' : 'Tất cả'} (${rows.length})</button>`,
    `<button type="button" class="st-fchip${stationPopFilter === 'thresh' ? ' is-alert-on' : ''}" data-st-filter="thresh">${isJa ? '発注点以下' : 'Đến ngưỡng (≤)'} (${nThresh})</button>`,
  ];
  for (const m of ['CTU', 'AGV', 'AMM']) {
    if (modeCounts[m] > 0) {
      filterChips.push(`<button type="button" class="st-fchip${stationPopFilter === m ? ' is-on' : ''}" data-st-filter="${m}">${m} (${modeCounts[m]})</button>`);
    }
  }

  const skuSlotMap = getStationSkuSlotMap(selectedStationKey);
  const cardsHtml = filtered.length ? filtered.map(ev => {
    const sk = ev.sk;
    const isSel = ev.sidx === selectedSkuIdx;
    const slInfo = skuSlotMap[ev.sidx];
    const cardCls = ev.status === 2 ? ' st-s2' : ev.status === 1 ? ' st-s1' : ev.status === 3 ? ' st-s3' : '';
    const modeCls = sk.mode === 'AGV' ? 'm-agv' : sk.mode === 'AMM' ? 'm-amm' : 'm-ctu';
    const pModeCard = (sc && sc.pull_trigger_mode) || 'box_place';
    const trigCls = (pModeCard === 'box_place_1box' || sk.max_boxes <= 1) ? 'is-lean' : 'is-box';
    const trigTxt = pModeCard === 'box_place_1box'
      ? (isJa ? '1箱固定' : 'Ép 1 thùng')
      : pModeCard === 'legacy_piece'
        ? (isJa ? `旧方式 (${sk.max_boxes}箱)` : `Cách cũ (${sk.max_boxes} th)`)
        : sk.max_boxes <= 1
          ? (isJa ? '1箱補充' : 'Gọi bù 1 thùng')
          : (isJa ? `予備保持 (${sk.max_boxes}箱)` : `Dự phòng (${sk.max_boxes} th)`);
    const stBadgeCls = ev.status === 2 ? 'b-crit' : ev.status === 1 ? 'b-warn' : ev.status === 3 ? 'b-deliv' : 'b-ok';
    const stBadgeTxt = ev.status === 2
      ? (isJa ? '欠品' : 'Cạn tồn')
      : ev.status === 1
        ? (isJa ? '発注点到達・呼出' : 'Đến ngưỡng · gọi xe')
        : ev.status === 3
          ? (isJa ? '補充直後 +1' : 'Vừa cấp +1')
          : (isJa ? '安全' : 'An toàn');
    const handCls = ev.status === 2 ? 'c-crit' : ev.status === 1 ? 'c-warn' : ev.status === 3 ? 'c-deliv' : 'c-ok';
    const barCol = ev.status === 2 ? '#dc2626' : ev.status === 1 ? '#f59e0b' : ev.status === 3 ? '#059669' : '#22c55e';
    // Threshold-anchored Andon gauge: threshold line aligned cleanly at 35% across all parts so crossing threshold is unmistakable
    const threshPct = 35;
    const ropSafe = Math.max(1e-6, sk.rop);
    const aboveSpan = Math.max(sk.qty_box - sk.rop, sk.rop * 1.5, (sk.max_boxes * sk.qty_box) - sk.rop, ev.hand - sk.rop, 1);
    const fillPct = ev.hand <= sk.rop
      ? Math.max(0, Math.min(threshPct, (ev.hand / ropSafe) * threshPct))
      : Math.max(threshPct, Math.min(100, threshPct + ((ev.hand - sk.rop) / aboveSpan) * (100 - threshPct)));
    const delta = Math.round(ev.hand - sk.rop);
    const deltaCls = delta < 0 ? 'is-neg' : delta === 0 ? 'is-zero' : 'is-pos';
    const deltaTxt = delta > 0 ? `+${delta}` : `${delta}`;
    const pcsUnit = isJa ? '個' : 'pcs';
    const handBoxTag = fmtBoxQty(ev.boxes, isJa);
    const handLbl = isJa
      ? `現在: ${Math.round(ev.hand)}${pcsUnit} (${handBoxTag})`
      : `Tồn: ${Math.round(ev.hand)} ${pcsUnit} (${handBoxTag})`;
    const ropBoxes = sk.rop / Math.max(1e-6, sk.qty_box);
    const ropBoxTag = fmtBoxQty(ropBoxes, isJa);
    const ropLbl = isJa
      ? `発注点: ${Math.round(sk.rop)}${pcsUnit} (${ropBoxTag})`
      : `Ngưỡng: ${Math.round(sk.rop)} ${pcsUnit} (${ropBoxTag})`;

    let timingLeft = '';
    let timingRight = '';
    if (ev.onOrder > 0) {
      const ordStr = ev.lastOrderT !== null ? fmtSimWallShort(ev.lastOrderT, sc, isJa) : '-';
      const delStr = ev.nextDelivT !== null ? fmtSimWallShort(ev.nextDelivT, sc, isJa) : '?';
      const ltStr = ev.actualLtS !== null ? `${(ev.actualLtS / 60).toFixed(1)}${isJa ? '分' : ' ph'}` : '';
      timingLeft = isJa
        ? `呼出 ${ordStr} → 到着 ${delStr}${ltStr ? ` (所要 ${ltStr})` : ''}`
        : `Gọi ${ordStr} → Giao ${delStr}${ltStr ? ` (mất ${ltStr})` : ''}`;
      timingRight = ev.assignedVehId
        ? `<button type="button" class="st-veh-link" data-st-veh="${escapeHtml(ev.assignedVehId)}">${escapeHtml(ev.assignedVehId)} · ${isJa ? '残' : 'còn '}~${ev.etaS !== null ? ev.etaS : '?'}s</button>`
        : `<span style="color:#b45309;font-weight:700">${escapeHtml(ui.wlQueued)}</span>`;
    } else if (ev.nextOrderT !== null) {
      const minWait = Math.max(0, (ev.nextOrderT - simTime) / 60);
      const nextOrdClk = fmtSimWallShort(ev.nextOrderT, sc, isJa);
      const nextDelClk = ev.nextOrderDelivT !== null ? fmtSimWallShort(ev.nextOrderDelivT, sc, isJa) : '';
      timingLeft = isJa
        ? `次回呼出: 約${minWait.toFixed(1)}分後 (${nextOrdClk}${nextDelClk ? ` → 着${nextDelClk}` : ''})`
        : `Gọi sau ~${minWait.toFixed(1)} ph (${nextOrdClk}${nextDelClk ? ` → giao ${nextDelClk}` : ''})`;
      timingRight = `<button type="button" class="st-jump-call" data-st-jump-t="${ev.nextOrderT.toFixed(1)}" title="${isJa ? 'この呼出時刻へ移動' : 'Nhảy đến đúng thời điểm gọi xe này'}">${isJa ? '呼出時点へ →' : 'Đến lúc gọi →'}</button>`;
    } else {
      const nextMinTxt = ev.minToCall > 0 ? `${ev.minToCall.toFixed(0)} ${isJa ? '分後' : 'ph nữa'}` : (isJa ? '5日間呼出なし' : 'Chưa gọi trong 5 ngày');
      timingLeft = isJa
        ? `次回呼出目安: ${nextMinTxt}（空まで ${ev.minLeft.toFixed(0)}分）`
        : `Dự kiến gọi: ${nextMinTxt} (cạn sau ${ev.minLeft.toFixed(0)} ph)`;
      timingRight = `<span>${isJa ? '5日間内は余裕' : 'Đủ dùng cả 5 ngày'}</span>`;
    }
    const locHtml = slInfo
      ? `<div class="st-slot-row"><span class="st-slot-pill">📍 ${escapeHtml(isJa ? slInfo.locJa : slInfo.locVi)}</span><button type="button" class="st-jump-call" data-st-focus-sku="${ev.sidx}" title="${isJa ? '3Dでこの箱にズーム' : 'Soi cận đúng ô thùng 3D này'}">${isJa ? '箱を3D表示' : 'Soi thùng 3D'}</button></div>`
      : '';
    return `<div class="st-part-card${cardCls}${isSel ? ' is-sel' : ''}" data-st-sku="${ev.sidx}">
      <div class="st-pc-top">
        <div class="st-pc-id">
          <span class="st-part-code">${escapeHtml(sk.part_no)}</span>
          <span class="st-mode-tag ${modeCls}">${escapeHtml(sk.mode)}</span>
          <span class="st-trig-tag ${trigCls}">${escapeHtml(trigTxt)}</span>
        </div>
        <span class="st-status-tag ${stBadgeCls}">${escapeHtml(stBadgeTxt)}</span>
      </div>
      <div class="st-pc-name">
        <span title="${escapeHtml(sk.part_name || '')}">${escapeHtml(sk.part_name || '')}</span>
        <span>${escapeHtml(ui.stdRateFmt(sk.usage, sk.qty_box))}</span>
      </div>
      <div class="st-bar-hdr">
        <span class="st-bar-hand ${handCls}">${escapeHtml(handLbl)}</span>
        <span>${escapeHtml(ropLbl)}<span class="st-bar-delta ${deltaCls}">${deltaTxt}</span></span>
      </div>
      <div class="st-bar-track" title="${escapeHtml(handLbl + ' / ' + ropLbl)}">
        <div class="st-bar-fill" style="width:${fillPct.toFixed(1)}%;background:${barCol}"></div>
        <div class="st-bar-thresh" style="inset-inline-start:${threshPct.toFixed(1)}%"></div>
      </div>
      <div class="st-pc-foot">
        <span>${escapeHtml(timingLeft)}</span>
        ${timingRight}
      </div>
      ${locHtml}
    </div>`;
  }).join('') : `<div class="st-pop-empty">${escapeHtml(
    rows.length === 0
      ? (isJa ? 'この工程には自動供給対象の品番がありません。' : 'Công đoạn này không có mã linh kiện cấp tự động trong dữ liệu.')
      : (isJa ? `現在 K${stNum} で発注点以下の品番はありません。` : `Hiện tại công đoạn K${stNum} chưa có mã nào chạm ngưỡng gọi hàng.`)
  )}</div>`;

  function _parseFaultDelayMap(raw) {
    const m = new Map();
    if (!raw) return m;
    if (Array.isArray(raw)) {
      for (const pair of raw) {
        if (Array.isArray(pair) && pair.length >= 2) m.set(String(pair[0]), Number(pair[1]));
      }
    } else if (typeof raw === 'object') {
      for (const [k, v] of Object.entries(raw)) m.set(String(k), Number(v));
    }
    return m;
  }

  function resolveScenarioFormulaParams(scObj, scKey) {
    const fcObj = (scObj && scObj.fleet_counts) || {};
    const polP = (DES_TRACES && DES_TRACES.policy_params) || {};
    const out = {
      nAcr: Number(fcObj.ACR || 14),
      ctuAvail: 0.95,
      convS: Number(polP.conv_total_s ?? 194),
      ammMaxBatch: Number(polP.amm_max_batch ?? 5),
      agvBatchWinS: Number(polP.agv_batch_window_s ?? 300),
      ctuSpeedMPerMin: Number(polP.ctu_speed_m_per_min ?? 30),
      speedMPerMin: Number(polP.speed_m_per_min ?? 25),
      agvInstantBatch: polP.agv_instant_batch !== undefined ? Boolean(polP.agv_instant_batch) : true,
      delayMarginTakts: Number(polP.delay_margin_takts ?? 2),
      faultDelayMap: new Map(),
    };
    if (scObj && scObj.formula_params) {
      const fp = scObj.formula_params;
      if (fp.ctu_avail !== undefined) out.ctuAvail = Number(fp.ctu_avail);
      if (fp.conv_s !== undefined) out.convS = Number(fp.conv_s);
      if (fp.amm_max_batch !== undefined) out.ammMaxBatch = Number(fp.amm_max_batch);
      if (fp.agv_batch_win_s !== undefined) out.agvBatchWinS = Number(fp.agv_batch_win_s);
      if (fp.ctu_speed_m_per_min !== undefined) out.ctuSpeedMPerMin = Number(fp.ctu_speed_m_per_min);
      if (fp.speed_m_per_min !== undefined) out.speedMPerMin = Number(fp.speed_m_per_min);
      if (fp.agv_instant_batch !== undefined) out.agvInstantBatch = Boolean(fp.agv_instant_batch);
      if (fp.delay_margin_takts !== undefined) out.delayMarginTakts = Number(fp.delay_margin_takts);
      if (fp.fault_sku_delay_takts) out.faultDelayMap = _parseFaultDelayMap(fp.fault_sku_delay_takts);
      return out;
    }
    if (scKey && VIRTUAL_SCENARIO_CFGS[scKey]) {
      const vc = VIRTUAL_SCENARIO_CFGS[scKey];
      out.nAcr = Number(vc.n_acr || out.nAcr);
      out.ctuAvail = Number(vc.ctu_avail ?? out.ctuAvail);
      out.convS = Number(vc.conv_s ?? out.convS);
      out.ammMaxBatch = Number(vc.amm_max_batch ?? out.ammMaxBatch);
      if (vc.fault_sku_delay_takts) out.faultDelayMap = _parseFaultDelayMap(vc.fault_sku_delay_takts);
      return out;
    }
    const pkgs = (DES_REPORT && DES_REPORT.packages) || [];
    const snObj = (DES_REPORT && DES_REPORT.sensitivity) || {};
    const allRecs = [...pkgs, ...(snObj.q8_fuser_vs_4line || []), ...(snObj.q9_meeting1217_kaizen || [])];
    const matchedPkg = allRecs.find(p => p && p.key === scKey) ||
      ((scKey === '4line_rec_init0' || scKey === '4line_rec_init1') ? pkgs.find(p => p.key === '4line_recommended') : null);
    if (matchedPkg && matchedPkg.params) {
      const mp = matchedPkg.params;
      if (mp.ctu_availability !== undefined) out.ctuAvail = Number(mp.ctu_availability);
      if (mp.conv_total_s !== undefined) out.convS = Number(mp.conv_total_s);
      if (mp.amm_max_batch !== undefined) out.ammMaxBatch = Number(mp.amm_max_batch);
      if (mp.agv_batch_window_s !== undefined) out.agvBatchWinS = Number(mp.agv_batch_window_s);
      if (mp.ctu_speed_m_per_min !== undefined) out.ctuSpeedMPerMin = Number(mp.ctu_speed_m_per_min);
      if (mp.speed_m_per_min !== undefined) out.speedMPerMin = Number(mp.speed_m_per_min);
      if (mp.agv_instant_batch !== undefined) out.agvInstantBatch = Boolean(mp.agv_instant_batch);
      if (mp.delay_margin_takts !== undefined) out.delayMarginTakts = Number(mp.delay_margin_takts);
      if (mp.fault_sku_delay_takts) out.faultDelayMap = _parseFaultDelayMap(mp.fault_sku_delay_takts);
    }
    return out;
  }

  function findActualDeliveryDetail(scObj, sidx, tSec) {
    let list = (currentInvIdx && currentInvIdx.deliveriesDetailBySku && currentInvIdx.deliveriesDetailBySku[sidx]) || null;
    if ((!list || !list.length) && scObj && scObj.inv && Array.isArray(scObj.inv.deliveries_detail)) {
      list = scObj.inv.deliveries_detail.filter(d => d && d[2] === sidx).sort((a, b) => a[1] - b[1]);
    }
    if (!list || !list.length) return null;
    let lo = 0, hi = list.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (list[mid][1] * 0.1 <= tSec + 1e-6) lo = mid + 1;
      else hi = mid;
    }
    if (lo > 0) return { rec: list[lo - 1], isUpcoming: false };
    return { rec: list[0], isUpcoming: true };
  }

  function buildPartFormulaBoxHtml(scObj, sk, ev, isJaLang) {
    const pModeForm = (scObj && scObj.pull_trigger_mode) || 'box_place';
    const rPol = (scObj && scObj.rack_policy) || 'flexible';
    const taktS = (scObj && scObj.takt_s) || 115;
    const fp = resolveScenarioFormulaParams(scObj, currentKey);
    const sm = (DES_TRACES && DES_TRACES.sku_sim && DES_TRACES.sku_sim[sk.idx]) || null;
    const goMRaw = sm ? Number(sm[0]) : 120;
    const goM = sk.mode === 'AGV' ? Math.max(40, goMRaw) : goMRaw;
    const ctuSpdMin = fp.ctuSpeedMPerMin || 30;
    const agvAmmSpdMin = fp.speedMPerMin || 25;
    const modeSpdMin = sk.mode === 'CTU' ? ctuSpdMin : agvAmmSpdMin;
    const goS = goM * (60.0 / modeSpdMin);
    const skuDelayTakts = fp.faultDelayMap.has(sk.part_no) ? Number(fp.faultDelayMap.get(sk.part_no)) : fp.delayMarginTakts;
    const multLbl = Number.isInteger(skuDelayTakts) ? String(skuDelayTakts) : skuDelayTakts.toFixed(1);
    const isDs2Active = skuDelayTakts > fp.delayMarginTakts + 0.05;
    const fmtS = v => Math.round(v).toLocaleString(isJaLang ? 'ja-JP' : 'vi-VN') + 's';
    const fmtM = v => (v / 60).toFixed(1).replace('.', isJaLang ? '.' : ',') + (isJaLang ? '分' : ' ph');
    const fmtD = v => v.toFixed(1).replace('.', isJaLang ? '.' : ',') + 'm';
    const pcsUnit = isJaLang ? '個' : 'pcs';
    const boxUnit = isJaLang ? '箱' : 'thùng';
    const ropAct = Math.round(sk.rop);
    const qtyBox = sk.qty_box;
    const usage = sk.usage;
    const ropBoxRatio = sk.rop / Math.max(1e-6, qtyBox);
    const ropBoxStr = fmtBoxQty(ropBoxRatio, isJaLang);

    // 1. Dynamic Actual-Trip Lead-Time Breakdown from sc.inv.deliveries_detail
    let actualTripHtml = '';
    const detHit = findActualDeliveryDetail(scObj, sk.idx, simTime);
    if (detHit && detHit.rec) {
      const rec = detHit.rec;
      const tReqS = Number(rec[0]) * 0.1;
      const tDelivS = Number(rec[1]) * 0.1;
      const vehGidx = Number(rec[3]);
      const batchK = Math.max(1, Number(rec[4] || 1));
      const stopRank = Math.max(1, Number(rec[5] || 1));
      const prepS = Number(rec[6] || 0);
      const travelS = Number(rec[7] || 0);
      const blockS = Number(rec[8] || 0);
      const opS = Number(rec[9] || 0);
      const totS = Math.max(0, tDelivS - tReqS);
      const vObj = (scObj && scObj.vehicles && scObj.vehicles[vehGidx]) || null;
      const vehId = vObj ? vObj.id : `${sk.mode}_?`;
      const reqClk = fmtSimWallShort(tReqS, scObj, isJaLang);
      const delClk = fmtSimWallShort(tDelivS, scObj, isJaLang);
      const hdrTag = detHit.isUpcoming
        ? (isJaLang ? '初回予定便（実績値）' : 'Chuyến sắp tới (thực tế)')
        : (isJaLang ? '直近の供給実績（動的）' : 'Chuyến giao thực tế gần nhất (động)');
      let tripMeta = '';
      let tripEq = '';
      if (sk.mode === 'AGV') {
        tripMeta = isJaLang
          ? `即時混載 ${batchK}箱（同一系統）· 訪問順 #${stopRank}/${batchK} · ${reqClk} → ${delClk}`
          : `Gom tức thời ${batchK} thùng (cùng nhánh) · Thứ tự #${stopRank}/${batchK} · ${reqClk} → ${delClk}`;
        tripEq = isJaLang
          ? `準備 ${batchK}×100s (${fmtS(prepS)}) + 往路 ${fmtD(goM)}÷${agvAmmSpdMin}m/分 (${fmtS(travelS)}) + 供給 ${stopRank}箇所 (${fmtS(opS)}) + 渋滞 (${fmtS(blockS)}) = ${fmtS(totS)} (${fmtM(totS)})`
          : `Nhận/chuẩn bị ${batchK}×100s (${fmtS(prepS)}) + Đi ${fmtD(goM)}÷${agvAmmSpdMin}m/ph (${fmtS(travelS)}) + Giao ${stopRank} điểm (${fmtS(opS)}) + Kẹt đường (${fmtS(blockS)}) = ${fmtS(totS)} (${fmtM(totS)})`;
      } else if (sk.mode === 'AMM') {
        tripMeta = isJaLang
          ? `同一系統 ${batchK}個 · 訪問順 #${stopRank}/${batchK} · ${reqClk} → ${delClk}`
          : `Mẻ ${batchK} hộp cùng nhánh · Thứ tự #${stopRank}/${batchK} · ${reqClk} → ${delClk}`;
        tripEq = isJaLang
          ? `準備 ${batchK}個 (${fmtS(prepS)}) + 往路 ${fmtD(goM)}÷${agvAmmSpdMin}m/分 (${fmtS(travelS)}) + 実荷役 ${batchK}個 (${fmtS(opS)}) + 渋滞 (${fmtS(blockS)}) = ${fmtS(totS)} (${fmtM(totS)})`
          : `Chuẩn bị ${batchK} hộp (${fmtS(prepS)}) + Đi ${fmtD(goM)}÷${agvAmmSpdMin}m/ph (${fmtS(travelS)}) + Thao tác thực tế ${batchK} hộp (${fmtS(opS)}) + Kẹt đường (${fmtS(blockS)}) = ${fmtS(totS)} (${fmtM(totS)})`;
      } else {
        tripMeta = isJaLang
          ? `1対1搬送 · ${reqClk} → ${delClk}`
          : `1 đổi 1 · ${reqClk} → ${delClk}`;
        tripEq = isJaLang
          ? `ACR 340s + コンベア ${fp.convS}s + CTU受取 13s [実績 ${fmtS(prepS)}] + 往路 ${fmtD(goM)}÷${ctuSpdMin}m/分 (${fmtS(travelS)}) + 交換 ${fmtS(opS)} + 渋滞/異常 (${fmtS(blockS)}) = ${fmtS(totS)} (${fmtM(totS)})`
          : `ACR 340s + Băng tải ${fp.convS}s + CTU nhận 13s [thực tế ${fmtS(prepS)}] + Đi ${fmtD(goM)}÷${ctuSpdMin}m/ph (${fmtS(travelS)}) + Đổi thùng ${fmtS(opS)} + Kẹt/lỗi (${fmtS(blockS)}) = ${fmtS(totS)} (${fmtM(totS)})`;
      }
      actualTripHtml = `<div class="st-actual-box">
        <div class="st-actual-hdr">
          <span>${escapeHtml(hdrTag)}</span>
          <button type="button" class="st-veh-link" data-st-veh="${escapeHtml(vehId)}">${escapeHtml(vehId)}</button>
        </div>
        <div class="st-actual-meta">${escapeHtml(tripMeta)}</div>
        <div class="st-actual-eq"><code>${escapeHtml(tripEq)}</code></div>
      </div>`;
    }

    // 2. Dynamic Baseline Threshold Formula
    let step1Eq = '';
    let step2Eq = '';
    let targetLtS = 0;
    let ropRaw = ropAct;
    const isLegacy = pModeForm === 'legacy_piece';

    if (sk.mode === 'CTU') {
      const baseLt = 340 + fp.convS + 13 + goS + 13;
      step1Eq = isJaLang
        ? `ACR 340s + コンベア ${fp.convS}s + CTU交換 26s + 往路 ${fmtD(goM)}÷${ctuSpdMin}m/分(${fmtS(goS)}) = ${fmtS(baseLt)}`
        : `ACR 340s + Băng tải ${fp.convS}s + CTU đổi thùng 26s + Đi ${fmtD(goM)}÷${ctuSpdMin}m/ph(${fmtS(goS)}) = ${fmtS(baseLt)}`;
      if (isLegacy) {
        const availPad = fp.ctuAvail < 0.999 ? 450 : 0;
        targetLtS = baseLt + 680 + 450 + availPad;
        step2Eq = isJaLang
          ? `${fmtS(baseLt)} + 2×ACR 680s + 1車線 450s${availPad ? ` + 停止 450s` : ''} = ${fmtS(targetLtS)}`
          : `${fmtS(baseLt)} + 2×ACR 680s + 1 làn 450s${availPad ? ` + Lỗi 450s` : ''} = ${fmtS(targetLtS)}`;
        ropRaw = Math.ceil(targetLtS / taktS) * usage;
      } else {
        const delayBuf = skuDelayTakts * taktS;
        targetLtS = baseLt + delayBuf;
        step2Eq = isJaLang
          ? `${fmtS(baseLt)} + ${multLbl}×タクト(${fmtS(delayBuf)}) = ${fmtS(targetLtS)} (${fmtM(targetLtS)})`
          : `${fmtS(baseLt)} + ${multLbl}×Takt(${fmtS(delayBuf)}) = ${fmtS(targetLtS)} (${fmtM(targetLtS)})`;
        ropRaw = Math.max(usage, Math.ceil(targetLtS / taktS) * usage);
      }
    } else if (sk.mode === 'AGV') {
      const baseLt = fp.agvBatchWinS + goS + 100;
      step1Eq = isJaLang
        ? `準備 k×100s (k=1..3、安全上限 ${fp.agvBatchWinS}s) + 往路 ${fmtD(goM)}÷${agvAmmSpdMin}m/分(${fmtS(goS)}) + 供給回収 100s = ${fmtS(baseLt)}`
        : `Soạn k×100s (k=1..3, biên an toàn ${fp.agvBatchWinS}s) + Đi ${fmtD(goM)}÷${agvAmmSpdMin}m/ph(${fmtS(goS)}) + Cấp & thu vỏ 100s = ${fmtS(baseLt)}`;
      if (isLegacy) {
        targetLtS = baseLt + 420 + 350;
        step2Eq = isJaLang
          ? `${fmtS(baseLt)} + 混載余裕 420s + 1車線 350s = ${fmtS(targetLtS)}`
          : `${fmtS(baseLt)} + Dự phòng gom 420s + 1 làn 350s = ${fmtS(targetLtS)}`;
        ropRaw = Math.max(qtyBox, Math.ceil(targetLtS / taktS) * usage);
      } else {
        const delayBuf = skuDelayTakts * taktS;
        targetLtS = baseLt + delayBuf;
        step2Eq = isJaLang
          ? `${fmtS(baseLt)} + ${multLbl}×タクト(${fmtS(delayBuf)}) = ${fmtS(targetLtS)} (${fmtM(targetLtS)})`
          : `${fmtS(baseLt)} + ${multLbl}×Takt(${fmtS(delayBuf)}) = ${fmtS(targetLtS)} (${fmtM(targetLtS)})`;
        ropRaw = Math.max(usage, Math.ceil(targetLtS / taktS) * usage);
      }
    } else {
      const tripHandle = fp.ammMaxBatch * 127;
      const baseLt = goS + tripHandle;
      step1Eq = isJaLang
        ? `往路 ${fmtD(goM)}÷${agvAmmSpdMin}m/分(${fmtS(goS)}) + 荷役 k×127s (k=1..${fp.ammMaxBatch} 同一系統、上限 ${fmtS(tripHandle)}) = ${fmtS(baseLt)}`
        : `Đi ${fmtD(goM)}÷${agvAmmSpdMin}m/ph(${fmtS(goS)}) + Thao tác k×127s (k=1..${fp.ammMaxBatch} cùng nhánh, biên ${fmtS(tripHandle)}) = ${fmtS(baseLt)}`;
      if (isLegacy) {
        targetLtS = baseLt + 1200;
        step2Eq = isJaLang
          ? `${fmtS(baseLt)} + 期限集約 1,200s = ${fmtS(targetLtS)} (${fmtM(targetLtS)})`
          : `${fmtS(baseLt)} + Chờ gom chuyến 1.200s = ${fmtS(targetLtS)} (${fmtM(targetLtS)})`;
        ropRaw = Math.max(qtyBox, Math.ceil(targetLtS / taktS) * usage);
      } else {
        const delayBuf = skuDelayTakts * taktS;
        targetLtS = baseLt + delayBuf;
        step2Eq = isJaLang
          ? `${fmtS(baseLt)} + ${multLbl}×タクト(${fmtS(delayBuf)}) = ${fmtS(targetLtS)} (${fmtM(targetLtS)})`
          : `${fmtS(baseLt)} + ${multLbl}×Takt(${fmtS(delayBuf)}) = ${fmtS(targetLtS)} (${fmtM(targetLtS)})`;
        ropRaw = Math.max(usage, Math.ceil(targetLtS / taktS) * usage);
      }
    }

    const needMachines = Math.ceil(targetLtS / taktS);
    const calcPcs = Math.max(usage, needMachines * usage);
    const ceilLbl = isJaLang ? '切上げ' : 'Làm tròn lên';
    const ropStep3Eq = (isLegacy && sk.mode !== 'CTU' && qtyBox > calcPcs)
      ? `max(${qtyBox}, ${ceilLbl}(${fmtS(targetLtS)} ÷ ${taktS}s) × ${usage}${isJaLang ? '個/台' : 'pcs/máy'}) = ${Math.round(ropRaw)} ${pcsUnit}`
      : `${ceilLbl}(${fmtS(targetLtS)} ÷ ${taktS}s) × ${usage}${isJaLang ? '個/台' : 'pcs/máy'} = ${needMachines} × ${usage} = ${Math.round(calcPcs)} ${pcsUnit}`;
    let capNote = '';
    if (pModeForm === 'box_place_1box' && ropRaw > ropAct) {
      capNote = isJaLang
        ? ` → <span class="st-f-res is-warn">1箱固定の上限適用: 発注点 ${ropAct}${pcsUnit}（最大1箱）</span>`
        : ` → <span class="st-f-res is-warn">Ép cứng 1 thùng: giới hạn ngưỡng = ${ropAct} ${pcsUnit} (tối đa 1 thùng)</span>`;
    } else if (Math.abs(ropRaw - ropAct) >= 0.5) {
      capNote = isJaLang
        ? ` → <span class="st-f-res is-warn">棚上限(${sk.max_boxes}箱)適用: 発注点 ${ropAct}${pcsUnit}</span>`
        : ` → <span class="st-f-res is-warn">Giới hạn kệ (${sk.max_boxes} thùng): Ngưỡng = ${ropAct} ${pcsUnit}</span>`;
    }
    const rawBufNeed = Math.ceil(Math.max(ropRaw, ropAct) / Math.max(1e-6, qtyBox)) + 1;
    const bufNote = sk.max_boxes <= 1
      ? (isJaLang
        ? (ropAct < qtyBox ? `${ropAct} < ${qtyBox}個/箱 ⇒ 工程保持 <b>1箱のみ</b>` : `工程上限 <b>1箱</b>`)
        : (ropAct < qtyBox ? `${ropAct} < ${qtyBox}pcs/thùng ⇒ chỉ cần giữ <b>1 thùng</b> trên công đoạn` : `Giới hạn <b>1 thùng</b> trên công đoạn`))
      : (rawBufNeed !== sk.max_boxes
        ? (isJaLang
          ? `棚上限 <span class="st-f-res is-warn">${sk.max_boxes}箱</span>（本来必要 ${rawBufNeed}箱 = ${ceilLbl}(${Math.round(ropRaw)}÷${qtyBox}) + 使用中1箱）`
          : `Giới hạn kệ <span class="st-f-res is-warn">${sk.max_boxes} ${boxUnit}</span> (nhu cầu gốc ${rawBufNeed} ${boxUnit} = ${ceilLbl}(${Math.round(ropRaw)}÷${qtyBox}) + 1 thùng đang dùng)`)
        : (isJaLang
          ? `${ceilLbl}(${ropAct} ÷ ${qtyBox}個/箱) + 使用中1箱 = <span class="st-f-res">${sk.max_boxes}箱</span>`
          : `${ceilLbl}(${ropAct} ÷ ${qtyBox}pcs/thùng) + 1 thùng đang dùng = <span class="st-f-res">${sk.max_boxes} ${boxUnit}</span>`));

    const ruleBadge = pModeForm === 'box_place_1box'
      ? (isJaLang ? '1箱固定テスト' : 'Ép cứng ≤1 thùng')
      : isLegacy
        ? (isJaLang ? '旧方式対照' : 'Đối chiếu cách cũ')
        : isDs2Active
          ? (isJaLang ? `対策2 · +${multLbl}×タクト` : `Đối sách 2 · +${multLbl}×Takt`)
          : (isJaLang ? `基準時間 + ${multLbl}×タクト` : `Đường thông + ${multLbl}×Takt`);
    const ruleBadgeTitle = isJaLang
      ? `要求条件の基本供給時間に渋滞・異常余裕として ${multLbl}×タクト（${Math.round(skuDelayTakts * taktS)}秒）を加算した基準`
      : `Lấy thời gian cấp đường thông theo dữ liệu chuẩn, cộng thêm ${multLbl}×Takt (${Math.round(skuDelayTakts * taktS)} giây) dự phòng kẹt đường & lỗi`;
    const ruleBadgeCls = (pModeForm === 'box_place_1box' || rPol === 'rigid_3_2' || isDs2Active) ? ' is-warn' : '';

    const formNoteJa = pModeForm === 'box_place_1box'
      ? '全488品番を1箱上限へ固定'
      : isLegacy
        ? '旧方式対照・CTU端数呼出'
        : '作業台に箱を配置→115s/台ごとに減算';
    const formNoteVi = pModeForm === 'box_place_1box'
      ? 'ép cứng ≤1 thùng · không giữ thêm thùng dự phòng'
      : isLegacy
        ? 'đối chiếu cách cũ · gọi theo pcs lẻ'
        : 'đặt thùng lên bàn → đếm ngược 115s/máy';
    const callNowTag = ev.hand <= sk.rop
      ? (isJaLang ? ' <span class="st-f-res is-warn">→ 発注点到達・呼出中</span>' : ' <span class="st-f-res is-warn">→ Đã chạm ngưỡng, đang gọi xe</span>')
      : '';

    return `<div class="st-formula-box">
      ${actualTripHtml}
      <div class="st-f-sec">
        <div class="st-f-hdr">
          <span>${isJaLang ? `基準発注点の計算式（${escapeHtml(sk.part_no)} · ${escapeHtml(sk.mode)}）` : `Công thức ngưỡng gọi hàng chuẩn (${escapeHtml(sk.part_no)} · ${escapeHtml(sk.mode)})`}</span>
          <span class="st-f-badge${ruleBadgeCls}" title="${escapeHtml(ruleBadgeTitle)}">${escapeHtml(ruleBadge)}</span>
        </div>
        <div class="st-f-step"><span class="st-f-lbl">${isJaLang ? '① 基準供給（渋滞なし）:' : '① Đường thông (nền):'}</span> <code>${escapeHtml(step1Eq)}</code></div>
        <div class="st-f-step"><span class="st-f-lbl">${isJaLang ? (isLegacy ? '② 余裕込み時間:' : `② 渋滞・異常余裕 (${multLbl}×タクト):`) : (isLegacy ? '② Cộng dự phòng:' : `② Kẹt đường & lỗi (${multLbl}×Takt):`)}</span> <code>${escapeHtml(step2Eq)}</code></div>
        <div class="st-f-step"><span class="st-f-lbl">${isJaLang ? '③ 発注点:' : '③ Ngưỡng gọi hàng:'}</span> <code>${escapeHtml(ropStep3Eq)}</code>${capNote || ` <span class="st-f-res">(${ropBoxStr})</span>`}</div>
        <div class="st-f-step"><span class="st-f-lbl">${isJaLang ? '④ 棚保持数:' : '④ Số thùng trên giá:'}</span> ${bufNote}</div>
      </div>
      <div class="st-f-sec">
        <div class="st-f-step"><b>${isJaLang ? `次回呼出時刻（${formNoteJa}）:` : `Thời gian gọi xe kế tiếp (${formNoteVi}):`}</b> <code>${ceilLbl}((${isJaLang ? '現在' : 'Tồn'} ${Math.round(ev.hand)} − ${isJaLang ? '発注点' : 'Ngưỡng'} ${ropAct}) ÷ ${usage}${isJaLang ? '個/台' : 'pcs/máy'}) × ${taktS}s = ${ev.machinesToCall} ${isJaLang ? '台' : 'máy'} (${ev.minToCall.toFixed(1).replace('.', isJaLang ? '.' : ',')} ${isJaLang ? '分' : 'ph'})</code>${callNowTag}</div>
      </div>
    </div>`;
  }

  let chartHtml = '';
  const curSk = (selectedSkuIdx !== null && skuIds.includes(selectedSkuIdx)) ? currentInvIdx.skus[selectedSkuIdx] : null;
  if (curSk) {
    const curEv = evalSkuAt(currentInvIdx, selectedSkuIdx, simTime);
    const scopeLbl = sawtoothAllShifts ? ui.btnSawAll : ui.btnSawShift;
    const toggleLbl = stationPopChartOpen ? (isJa ? '隠す' : 'Thu gọn') : (isJa ? 'グラフ表示' : 'Xem biểu đồ');
    const callFormulaHtml = buildPartFormulaBoxHtml(sc, curSk, curEv, isJa);
    chartHtml = `<div class="st-pop-chart">
      ${callFormulaHtml}
      <div class="st-pop-chart-hdr">
        <span>${escapeHtml(ui.stdSawTitle(curSk.part_no, scopeLbl))}</span>
        <div class="st-pop-chart-btns">
          <button type="button" class="st-nav-btn" data-st-act="saw-scope">${escapeHtml(scopeLbl)}</button>
          <button type="button" class="st-nav-btn" data-st-act="chart-toggle">${escapeHtml(toggleLbl)}</button>
        </div>
      </div>
      ${stationPopChartOpen ? buildSawtoothSvg(selectedSkuIdx, sc, true) : ''}
    </div>`;
  }

  pop.dataset.stKey = selectedStationKey;
  pop.setAttribute('aria-label', isJa ? `工程 K${stNum} の品番一覧` : `Danh sách linh kiện công đoạn K${stNum}`);
  pop.innerHTML = `
    <div class="st-pop-hdr">
      <div class="st-pop-title-wrap">
        <span class="st-k-badge">K${stNum}</span>
        <div class="st-pop-title">
          <b title="${escapeHtml(unitName)}">${escapeHtml(unitName)}</b>
          <span>${escapeHtml(stdCode)} · ${rows.length} ${escapeHtml(ui.lblCodeUnit)}</span>
        </div>
      </div>
      <div class="st-pop-nav">
        <button type="button" class="st-nav-btn" data-st-act="prev" title="${isJa ? '前の工程へ' : 'Công đoạn trước'}">‹ K${prevNum}</button>
        <button type="button" class="st-nav-btn" data-st-act="next" title="${isJa ? '次の工程へ' : 'Công đoạn tiếp'}">K${nextNum} ›</button>
        <button type="button" class="st-nav-btn" data-st-act="zoom" title="${isJa ? '3Dで拡大' : 'Soi cận công đoạn'}">${isJa ? '拡大' : 'Soi cận'}</button>
        <button type="button" class="matecon-close" data-st-act="close" aria-label="Close">×</button>
      </div>
    </div>
    <div class="st-sum-strip">
      <span class="st-clock-pill">${escapeHtml(clockStr)}</span>
      ${nCrit > 0 ? `<span class="st-sum-pill p-crit">${isJa ? '欠品' : 'Cạn tồn'}: ${nCrit}</span>` : ''}
      <span class="st-sum-pill p-warn">${isJa ? '発注点到達' : 'Đến ngưỡng'}: ${nWarn}</span>
      ${nDeliv > 0 ? `<span class="st-sum-pill p-deliv">${isJa ? '補充直後' : 'Vừa cấp'}: ${nDeliv}</span>` : ''}
      <span class="st-sum-pill p-ok">${isJa ? '安全' : 'An toàn'}: ${nOk}</span>
    </div>
    ${rackMetaHtml}
    <div class="st-filter-row">${filterChips.join('')}</div>
    <div class="st-part-list">${cardsHtml}</div>
    ${chartHtml}`;
  pop.hidden = false;
  if (sameStation && savedScroll > 0) {
    const nextList = pop.querySelector('.st-part-list');
    if (nextList) nextList.scrollTop = savedScroll;
  }
  if (activeView === '3d' && threeOk) update3DLabelsOverlay();
}

(function bindStationPopEvents() {
  const pop = document.getElementById('station-pop');
  if (!pop) return;
  pop.addEventListener('click', e => {
    const actEl = e.target.closest('[data-st-act]');
    if (actEl) {
      const act = actEl.dataset.stAct;
      if (act === 'close') closeStationPop();
      else if (act === 'prev') stepStationPop(-1);
      else if (act === 'next') stepStationPop(1);
      else if (act === 'zoom') {
        const st = selectedStationKey ? stationByKey[selectedStationKey] : null;
        if (st) {
          if (activeView !== '3d') activateMainTab(document.getElementById('tab-3d'), false);
          focusCameraOn(st.x, st.z + st.dir * 1.55, 8.2, 9.2);
        }
      } else if (act === 'chart-toggle') {
        stationPopChartOpen = !stationPopChartOpen;
        if (DES_TRACES) renderStationPop(DES_TRACES.scenarios[currentKey]);
      } else if (act === 'saw-scope') {
        const btnSaw = document.getElementById('btn-saw-scope');
        if (btnSaw) btnSaw.click();
      }
      return;
    }
    const fEl = e.target.closest('[data-st-filter]');
    if (fEl) {
      stationPopFilter = fEl.dataset.stFilter || 'all';
      if (DES_TRACES) renderStationPop(DES_TRACES.scenarios[currentKey]);
      return;
    }
    const vehEl = e.target.closest('[data-st-veh]');
    if (vehEl) {
      selectedVehicleId = vehEl.dataset.stVeh;
      ganttDirty = true;
      renderFrame(true);
      return;
    }
    const jumpTEl = e.target.closest('[data-st-jump-t]');
    if (jumpTEl) {
      const targetT = Number(jumpTEl.dataset.stJumpT);
      if (Number.isFinite(targetT)) {
        const card = jumpTEl.closest('[data-st-sku]');
        if (card) selectedSkuIdx = Number(card.dataset.stSku);
        simTime = targetT;
        playing = false;
        syncPlayButtons();
        renderFrame(true);
      }
      return;
    }
    const focusSkuEl = e.target.closest('[data-st-focus-sku]');
    if (focusSkuEl) {
      selectedSkuIdx = Number(focusSkuEl.dataset.stFocusSku);
      const slMap = selectedStationKey ? getStationSkuSlotMap(selectedStationKey) : null;
      const sl = slMap ? slMap[selectedSkuIdx] : null;
      if (sl) {
        if (activeView !== '3d') activateMainTab(document.getElementById('tab-3d'), false);
        focusCameraOn(sl.x, sl.z, 3.8, 3.6);
      }
      renderFrame(true);
      return;
    }
    const skuEl = e.target.closest('[data-st-sku]');
    if (skuEl) {
      selectedSkuIdx = Number(skuEl.dataset.stSku);
      renderFrame(true);
    }
  });
})();

let lastStdDomMs = 0;

function closeMateconInspector() {
  activeMateconId = null;
  const pop = document.getElementById('matecon-pop');
  if (pop) pop.hidden = true;
}

function renderMateconPop(evalMap) {
  const pop = document.getElementById('matecon-pop');
  if (!pop || !activeMateconId || !DES_TRACES) return;
  const sc = DES_TRACES.scenarios[currentKey];
  if (!sc) return;
  const isAcr = activeMateconId === 'matecon_acr';
  const fleet = isAcr ? 'ACR' : 'CTU';
  const isJa = currentLang === 'ja';
  const accent = isAcr ? '#7c3aed' : '#0284c7';
  const swVer = isAcr ? 'YY2_Z151.002.006' : 'YY2_Z152.002.007';
  const counts = [0, 0, 0, 0, 0, 0];
  let totalF = 0;
  for (const v of sc.vehicles) {
    if (v.fleet !== fleet) continue;
    totalF++;
    const ev = evalMap && evalMap[v.id];
    const idx = ev ? ev.stateIdx : 5;
    if (idx >= 0 && idx < 6) counts[idx]++;
  }
  const title = isJa
    ? (isAcr ? 'マテコン ACR（左側PC）' : 'マテコン CTU（右側PC）')
    : (isAcr ? 'Matecon ACR (Máy bên trái)' : 'Matecon CTU (Máy bên phải)');
  const roleDesc = isJa
    ? (isAcr
      ? 'AMS倉庫（Block 2・3）のACR入出庫運行を制御。片側フォーク仕様のため背面棚アクセス時は通路両端の開放部で180°旋回する3パス運行＋通路単位の排他制御（interSect）を適用。WMS指示（T_PARTS_RECEIVE / T_PARTS_OUT）をPLC（SLMP）とMQTT TLS（8883）で1秒周期監視。'
      : 'CTU出庫口から各工程への供給・32番空箱返却のCTU運行を制御。出庫指示（T_PARTS_OUT）と工程在庫（ProcessInventoryControl）からコース01〜12を割当し、払出許可確認・PLC（SLMP）連携・MQTT TLS（8883）制御を1秒周期で監視。')
    : (isAcr
      ? 'Điều phối đội xe ACR nhập/xuất kho AMS (Block 2 & 3). Do ACR dùng 1 càng gắp cố định bên phải, khi thao tác mặt sau giá xe chạy xuyên lối 3 lượt và chỉ quay 180° tại 2 đầu lối thoáng ngoài dãy kệ (khóa độc quyền từng lối interSect). Nhận lệnh T_PARTS_RECEIVE / T_PARTS_OUT, đồng bộ PLC băng tải qua SLMP & điều khiển qua MQTT TLS (8883) chu kỳ 1 giây.'
      : 'Điều phối đội xe CTU nhận thùng tại Cửa xuất CTU, cấp ra các trạm công đoạn và trả vỏ tại điểm 32. Đọc lệnh T_PARTS_OUT & tồn công đoạn (ProcessInventoryControl), chọn tuyến Course 01–12, kiểm tra yêu cầu/cho phép cấp hàng, đồng bộ PLC qua SLMP & điều khiển xe qua MQTT TLS (8883).');
  const zoomLbl = isJa ? 'マテコンを拡大' : 'Soi cận cảnh 2 máy';
  const switchLbl = isJa
    ? (isAcr ? '右のCTU機を見る' : '左のACR機を見る')
    : (isAcr ? 'Xem máy CTU (phải)' : 'Xem máy ACR (trái)');
  const otherId = isAcr ? 'matecon_ctu' : 'matecon_acr';
  pop.innerHTML = `
    <div class="matecon-pop-hdr">
      <div class="matecon-pop-title">
        <span class="matecon-pill" style="background:${accent}">${fleet}</span>
        <span>${escapeHtml(title)}</span>
      </div>
      <button type="button" class="matecon-close" id="btn-mc-close" aria-label="Close">×</button>
    </div>
    <div style="font-size:10.5px;color:var(--muted)">
      ${isJa ? 'ソフト' : 'Phần mềm'}: <b style="color:var(--ink)">${swVer}</b> · ${isJa ? '管理台数' : 'Đang quản lý'}: <b style="color:var(--ink)">${totalF} ${fleet}</b> · <span style="color:#15803d;font-weight:700">AUTO</span>
    </div>
    <div class="matecon-grid">
      ${counts.map((cnt, i) => `<div class="matecon-stat"><b><span class="swatch" style="display:inline-block;background:${STATE_COLORS[i]};margin-inline-end:4px"></span>${cnt}</b>${escapeHtml(stateLabel(i))}</div>`).join('')}
    </div>
    <p class="matecon-meta">${escapeHtml(roleDesc)}</p>
    <div class="matecon-foot">
      <button type="button" class="chip-btn" id="btn-mc-switch">${escapeHtml(switchLbl)}</button>
      <button type="button" class="chip-btn" id="btn-mc-zoom">${escapeHtml(zoomLbl)}</button>
    </div>`;
  pop.hidden = false;
  const bClose = document.getElementById('btn-mc-close');
  if (bClose) bClose.addEventListener('click', closeMateconInspector);
  const bSw = document.getElementById('btn-mc-switch');
  if (bSw) bSw.addEventListener('click', () => openMateconInspector(otherId));
  const bZm = document.getElementById('btn-mc-zoom');
  if (bZm) bZm.addEventListener('click', () => {
    if (activeView === '3d') focusCameraOn(-63.20, 21.55, 4.6, 5.8);
  });
}

function openMateconInspector(id) {
  activeMateconId = id === 'matecon_ctu' ? 'matecon_ctu' : 'matecon_acr';
  renderMateconPop(lastEvalMap);
}

function fmtKanbanHms(sec) {
  const s = Math.max(0, Math.round(sec || 0));
  const hh = String(Math.floor(s / 3600)).padStart(2, '0');
  const mm = String(Math.floor((s % 3600) / 60)).padStart(2, '0');
  const ss = String(s % 60).padStart(2, '0');
  return `${hh}:${mm}:${ss}`;
}

let lastKanbanDomKey = '';
function renderKanbanPanel(sc, force = false) {
  const panelEl = document.getElementById('kanban-panel');
  const hudEl = document.getElementById('kanban-hud');
  if (!sc || typeof computeAllLineKanban !== 'function') return;
  const ui = tUI();
  const kbMap = computeAllLineKanban(sc, simTime);
  const units = ['FUSER', 'CONVEYING ASSY', 'DLP', 'IMAGE'].filter(u => kbMap[u] && kbMap[u].active);
  const showHud = Boolean(typeof showKanbanHud !== 'undefined' ? showKanbanHud : true) && !cleanViewMode;
  if (hudEl) hudEl.hidden = !showHud;

  const keyParts = [currentLang, showHud ? 1 : 0, units.length];
  for (const u of units) {
    const st = kbMap[u];
    keyParts.push(u, st.plan, st.target, st.actual, Math.round(st.stoptimeS), st.isStopped ? 1 : 0, st.stopStKey || '');
  }
  const domKey = keyParts.join('|');
  if (!force && domKey === lastKanbanDomKey) return;
  lastKanbanDomKey = domKey;

  const shortName = u => u === 'CONVEYING ASSY' ? 'CONVEYING' : u;
  if (panelEl) {
    panelEl.classList.toggle('is-single', units.length === 1);
    panelEl.innerHTML = units.map(u => {
      const st = kbMap[u];
      const lagCls = st.actual < st.target ? (st.isStopped ? ' is-stop' : ' is-lag') : '';
      const stopCls = (st.isStopped || st.stoptimeS > 0.5) ? ' is-stop' : '';
      const pill = st.isStopped
        ? `<span class="kb-pill is-stop">${escapeHtml(ui.kanbanStop)}</span>`
        : `<span class="kb-pill is-run">${escapeHtml(ui.kanbanRun)}</span>`;
      const causeHtml = st.isStopped && st.stopInfo
        ? `<div class="kb-card-cause" title="${escapeHtml(st.stopInfo)}">${escapeHtml(st.stopInfo)}</div>`
        : '';
      return `<div class="kb-card${st.isStopped ? ' is-stopped' : ''}" data-kb-unit="${escapeHtml(u)}" data-kb-st="${escapeHtml(st.stopStKey || '')}" data-kb-sku="${st.stopSidx >= 0 ? st.stopSidx : ''}">
        <div class="kb-card-top"><span class="kb-card-title">${escapeHtml(shortName(u))}</span>${pill}</div>
        <div class="kb-card-grid">
          <span class="kb-card-lbl">Plan</span><span class="kb-card-val">${st.plan}</span>
          <span class="kb-card-lbl">Target</span><span class="kb-card-val">${st.target}</span>
          <span class="kb-card-lbl">Actual</span><span class="kb-card-val${lagCls}">${st.actual}</span>
          <span class="kb-card-lbl">Stoptime</span><span class="kb-card-val${stopCls}">${fmtKanbanHms(st.stoptimeS)}</span>
        </div>
        ${causeHtml}
      </div>`;
    }).join('');
  }
  if (hudEl && showHud) {
    const rowsHtml = units.map(u => {
      const st = kbMap[u];
      const lagCls = st.actual < st.target ? (st.isStopped ? ' is-stop' : ' is-lag') : '';
      const stopCls = (st.isStopped || st.stoptimeS > 0.5) ? ' is-stop' : '';
      const pill = st.isStopped
        ? `<span class="kb-pill is-stop">${escapeHtml(ui.kanbanStop)}</span>`
        : `<span class="kb-pill is-run">${escapeHtml(ui.kanbanRun)}</span>`;
      return `<div class="kb-hud-row${st.isStopped ? ' is-stopped' : ''}" data-kb-unit="${escapeHtml(u)}" data-kb-st="${escapeHtml(st.stopStKey || '')}" data-kb-sku="${st.stopSidx >= 0 ? st.stopSidx : ''}">
        <span class="kb-ln">${escapeHtml(shortName(u))}</span>
        <span class="kb-num">${st.plan}</span>
        <span class="kb-num">${st.target}</span>
        <span class="kb-num${lagCls}">${st.actual}</span>
        <span class="kb-num${stopCls}">${fmtKanbanHms(st.stoptimeS)}</span>
        ${pill}
      </div>`;
    }).join('');
    hudEl.innerHTML = `<div class="kb-hud-strip">
      <div class="kb-hud-hdr"><span>Line</span><span>Plan</span><span>Tgt</span><span>Act</span><span>Stop</span><span></span></div>
      ${rowsHtml}
    </div>`;
  }
}

(function wireKanbanClicks() {
  const onKanbanClick = e => {
    const row = e.target.closest('[data-kb-unit]');
    if (!row) return;
    const unit = row.dataset.kbUnit;
    const stKey = row.dataset.kbSt;
    const skuStr = row.dataset.kbSku;
    if (stKey && stationByKey[stKey]) {
      openStationPop(stKey, skuStr !== '' ? Number(skuStr) : null, null, true);
      return;
    }
    if (activeView === '3d' && DES_TRACES && DES_TRACES.geometry && DES_TRACES.geometry.lines) {
      const ln = DES_TRACES.geometry.lines.find(l => l.unit === unit);
      if (ln) focusCameraOn(ln.x + ln.length * 0.5, ln.z, 19, 20);
    }
  };
  for (const id of ['kanban-panel', 'kanban-hud']) {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', onKanbanClick);
  }
})();

function findVehicleStatsFor(sc, vehId) {
  if (!vehId) return null;
  if (sc && Array.isArray(sc.vehicle_stats)) {
    const hit = sc.vehicle_stats.find(x => x && x.id === vehId);
    if (hit) return hit;
  }
  if (DES_REPORT) {
    const pkgs = DES_REPORT.packages || [];
    const sn = DES_REPORT.sensitivity || {};
    const allRecs = [...pkgs, ...(sn.q8_fuser_vs_4line || []), ...(sn.q9_meeting1217_kaizen || [])];
    const match = allRecs.find(r => r && r.key === currentKey && Array.isArray(r.vehicle_stats))
      || (currentKey === '4line_recommended' ? pkgs.find(r => r && r.key === '4line_recommended' && Array.isArray(r.vehicle_stats)) : null);
    if (match) {
      const hit = match.vehicle_stats.find(x => x && x.id === vehId);
      if (hit) return hit;
    }
  }
  return null;
}

function normalizeVehStageMin(vs) {
  const ld = Number(vs.loaded_min || 0);
  const em = Number(vs.empty_min || 0);
  const bk = Number(vs.block_min || 0);
  const op = Number(vs.op_min || 0);
  const ch = Number(vs.charge_min || 0);
  const sum = ld + em + bk + op + ch;
  const cyc = Number(vs.cycle_avg_min || 0);
  const td = Number(vs.trips_day || 0);
  const div = (td > 2.0 && cyc > 0.5 && sum > cyc * 1.85) ? td : 1.0;
  return { ld: ld / div, em: em / div, bk: bk / div, op: op / div, ch: ch / div };
}

function updateTelemetryLive(evalMap, invSnap, forceDom = false) {
  lastEvalMap = evalMap;
  const ui = tUI();
  const sc = DES_TRACES.scenarios[currentKey];
  const fc = sc.fleet_counts;
  const totalV = fc.ACR + fc.CTU + fc.AGV + fc.AMM;

  let activeNow = 0, blockedNow = 0;
  for (const v of sc.vehicles) {
    const st = evalMap[v.id].stateIdx;
    if (st !== 5) activeNow++;
    if (st === 2) blockedNow++;
  }
  document.getElementById('kpi-moving').textContent = `${activeNow} / ${totalV}`;
  document.getElementById('kpi-blocked-now').textContent = ui.blockedNow(blockedNow);
  document.getElementById('hud-activity').textContent = ui.hudActivity(activeNow, totalV, blockedNow);

  const nowMs = performance.now();
  if (!forceDom && nowMs - lastLiveDomMs < 350) return;
  lastLiveDomMs = nowMs;

  renderKanbanPanel(sc, forceDom);
  if (donutCumMode) renderDonuts(sc, true);
  if (invSnap) renderWatchlist(invSnap);
  if (forceDom || nowMs - lastStdDomMs >= 800) {
    lastStdDomMs = nowMs;
    renderStdInspector(sc);
  }
  if (stationPopOpen && (forceDom || nowMs - lastPopDomMs >= 450)) {
    lastPopDomMs = nowMs;
    renderStationPop(sc);
  }

  const insp = document.getElementById('inspector-box');
  const sv = sc.vehicles.find(v => v.id === selectedVehicleId);
  if (sv) {
    const ev = evalMap[sv.id];
    let vStatHtml = '';
    const vs = findVehicleStatsFor(sc, sv.id);
    if (vs) {
      const isJa = currentLang === 'ja';
      const f1 = v => isJa ? Number(v || 0).toFixed(1) : Number(v || 0).toFixed(1).replace('.', ',');
      const f2 = v => isJa ? Number(v || 0).toFixed(2) : Number(v || 0).toFixed(2).replace('.', ',');
      const stg = normalizeVehStageMin(vs);
      vStatHtml = isJa
        ? `<div class="insp-vstats">便数/日: <b>${f1(vs.trips_day)}</b> · 平均積載: <b>${f2(vs.avg_batch)}</b><br>1周 (平均 / 95% / 最大): <b>${f1(vs.cycle_avg_min)} / ${f1(vs.cycle_p95_min)} / ${f1(vs.cycle_max_min)} 分</b><br>渋滞待機: <b>${f2(stg.bk)} 分/便</b></div>`
        : `<div class="insp-vstats">Chuyến/ngày: <b>${f1(vs.trips_day)}</b> · Cỡ mẻ TB: <b>${f2(vs.avg_batch)}</b><br>1 vòng (TB / 95% / Max): <b>${f1(vs.cycle_avg_min)} / ${f1(vs.cycle_p95_min)} / ${f1(vs.cycle_max_min)} ph</b><br>Kẹt đường: <b>${f2(stg.bk)} ph/chuyến</b></div>`;
    }
    insp.innerHTML = ui.inspHtml(
      escapeHtml(sv.id), sv.fleet, STATE_COLORS[ev.stateIdx], escapeHtml(stateLabel(ev.stateIdx)),
      ev.x.toFixed(1), ev.z.toFixed(1), ev.full, ev.empty, escapeHtml(friendlyNote(ev.note)),
      sv.util, sv.pct.Blocked, sv.pct.Charging
    ) + vStatHtml;
  } else {
    insp.textContent = ui.inspectorEmpty;
  }
  if (activeMateconId) renderMateconPop(evalMap);
}

function renderBlockingBreakdown(sc) {
  const box = document.getElementById('blocking-box');
  if (!box) return;
  const ui = tUI();
  const bs = sc.blocked_summary;
  if (!bs || !bs.by_fleet) {
    box.textContent = ui.blkNone;
    return;
  }
  const segMap = SEG_LABELS[currentLang] || SEG_LABELS.vi;
  let fHtml = '<div class="blk-fleet-grid">';
  for (const fn of FLEETS) {
    const bf = bs.by_fleet[fn];
    if (!bf || bf.n_veh === 0) continue;
    const parts = [`${ui.blkTrack} ${bf.track_pct.toFixed(1)}%`];
    if (bf.batch_wait_pct > 0.05) parts.push(`${ui.blkBatch} ${bf.batch_wait_pct.toFixed(1)}%`);
    if (bf.minor_stop_pct > 0.05) parts.push(`${ui.blkMinor} ${bf.minor_stop_pct.toFixed(1)}%`);
    fHtml += `<div class="blk-fleet-chip"><strong>${fn} (${bf.n_veh}): ${bf.total_pct.toFixed(1)}%</strong> (${bf.total_min_per_shift.toFixed(0)} ${ui.blkUnitMin})<div class="blk-fleet-sub">${parts.join(' · ')}</div></div>`;
  }
  fHtml += '</div>';

  const topSegs = Object.entries(bs.by_segment || {})
    .filter(([, v]) => v.total_min_per_shift > 0.05)
    .sort((a, b) => b[1].total_min_per_shift - a[1].total_min_per_shift)
    .slice(0, 6);
  let sHtml = '';
  if (topSegs.length) {
    const maxMin = topSegs[0][1].total_min_per_shift || 1;
    sHtml = `<div class="blk-seg-hdr">${escapeHtml(ui.blkTopHdr)}</div><div class="blk-seg-list">` +
      topSegs.map(([k, v]) => {
        const nm = segMap[k] || k;
        const pctW = Math.max(4, Math.min(100, (v.total_min_per_shift / maxMin) * 100));
        return `<div class="blk-seg-row" title="${escapeHtml(nm)}: ${v.total_min_per_shift} ${ui.blkUnitMin} (${v.share_of_blocked_pct}%)"><span class="blk-seg-name">${escapeHtml(nm)}</span><span class="blk-bar-wrap"><span class="blk-bar-fill" style="width:${pctW.toFixed(0)}%"></span></span><span class="blk-seg-val">${v.total_min_per_shift.toFixed(0)}${ui.blkUnitMin}·${v.share_of_blocked_pct.toFixed(0)}%</span></div>`;
      }).join('') + '</div>';
  }
  box.innerHTML = fHtml + sHtml;
  box.classList.toggle('is-focus', selectedStates.has(2));
}

function syncShiftButtons() {
  if (!DES_TRACES) return;
  const sc = DES_TRACES.scenarios[currentKey];
  if (!sc) return;
  const nSh = Math.max(1, sc.n_shifts || 1);
  const ui = tUI();
  document.querySelectorAll('#shift-group [data-shift]').forEach(btn => {
    const idx = Number(btn.dataset.shift);
    btn.textContent = ui.shiftLbl(idx);
    btn.disabled = idx >= nSh;
    btn.setAttribute('aria-pressed', idx === currentShift ? 'true' : 'false');
  });
  const { shStart, shEnd, shSpan } = activeShiftBounds(sc);
  const maxStr = String(Math.round(shSpan));
  const scrub = document.getElementById('time-scrubber');
  const fsScrub = document.getElementById('fs-time-scrubber');
  if (scrub) scrub.max = maxStr;
  if (fsScrub) fsScrub.max = maxStr;
  const hasStopInShift = sc.first_stop_s !== null && sc.first_stop_s >= shStart && sc.first_stop_s <= shEnd;
  const stopLeft = hasStopInShift ? `${((sc.first_stop_s - shStart) / shSpan) * 100}%` : '';
  for (const mid of ['stop-marker', 'fs-stop-marker']) {
    const marker = document.getElementById(mid);
    if (!marker) continue;
    marker.hidden = !hasStopInShift;
    if (hasStopInShift) marker.style.left = stopLeft;
  }
}

function switchShift(shIdx, preserveOffset = true) {
  if (!DES_TRACES) return;
  const sc = DES_TRACES.scenarios[currentKey];
  const nSh = Math.max(1, sc.n_shifts || 1);
  const nextSh = Math.max(0, Math.min(nSh - 1, shIdx));
  const shiftS = sc.shift_s || 27370;
  const oldOff = Math.max(0, simTime - currentShift * shiftS);
  currentShift = nextSh;
  const { shStart, shEnd } = activeShiftBounds(sc);
  simTime = preserveOffset ? Math.min(shEnd, shStart + oldOff) : Math.min(shEnd, shStart + 900);
  syncShiftButtons();
  ganttDirty = true;
  renderTelemetryStatic();
  renderFrame(true);
}

