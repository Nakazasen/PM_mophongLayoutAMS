"""
Build standalone offline 2D/3D DES replay + Gantt + sensitivity dashboard HTML.

Reads:
  - mo-phong-des/des_report.json
  - mo-phong-des/des_traces.json
  - assets-3d/lib/three.min.js
  - assets-3d/lib/OrbitControls.js
  - assets-3d/*.glb (12 binary glTF 2.0 assets)
  - assets-3d/svg/*.svg (4 top-down vehicle sprites)

Writes:
  - mo-phong-des/replay_des_4lines.html (100% self-contained, file:/// double-click ready)
"""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path

DES_DIR = Path(__file__).resolve().parent
ROOT_DIR = DES_DIR.parent
ASSETS_DIR = ROOT_DIR / "assets-3d"

REPORT_PATH = DES_DIR / "des_report.json"
TRACES_PATH = DES_DIR / "des_traces.json"
OUT_HTML = DES_DIR / "replay_des_4lines.html"

GLB_FILES = (
    "acr.glb",
    "ctu.glb",
    "amm.glb",
    "agv.glb",
    "oricon_box.glb",
    "cellcon_box.glb",
    "non_oricon_carton.glb",
    "workbench_3tier.glb",
    "std_rack.glb",
    "ams_rack_5tier.glb",
    "conveyor_seg.glb",
    "han_c_rack.glb",
)

SVG_FILES = (
    "acr_top.svg",
    "ctu_top.svg",
    "amm_top.svg",
    "agv_top.svg",
)


def _safe_json(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def _load_assets() -> tuple[dict[str, str], dict[str, str], str, str]:
    glbs: dict[str, str] = {}
    for name in GLB_FILES:
        p = ASSETS_DIR / name
        if not p.exists():
            raise FileNotFoundError(f"Missing 3D asset: {p}")
        glbs[name] = base64.b64encode(p.read_bytes()).decode("ascii")

    svgs: dict[str, str] = {}
    for name in SVG_FILES:
        p = ASSETS_DIR / "svg" / name
        if not p.exists():
            raise FileNotFoundError(f"Missing SVG sprite: {p}")
        svgs[name] = "data:image/svg+xml;base64," + base64.b64encode(p.read_bytes()).decode("ascii")

    three_js = (ASSETS_DIR / "lib" / "three.min.js").read_text(encoding="utf-8").replace("</", "<\\/")
    orbit_js = (ASSETS_DIR / "lib" / "OrbitControls.js").read_text(encoding="utf-8").replace("</", "<\\/")
    return glbs, svgs, three_js, orbit_js


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PM_mophongLayoutAMS — Mô phỏng DES v3.0 (Replay 2D/3D &amp; Gantt)</title>
<style>
:root {
  --bg: #eef2f6;
  --surface: #ffffff;
  --surface-alt: #f8fafc;
  --border: #cbd5e1;
  --border-soft: #e2e8f0;
  --ink: #0f172a;
  --muted: #475569;
  --accent: #1d4ed8;
  --accent-soft: #dbeafe;
  --ok-bg: #dcfce7;
  --ok-ink: #166534;
  --warn-bg: #fef3c7;
  --warn-ink: #92400e;
  --crit-bg: #fee2e2;
  --crit-ink: #991b1b;
  --st-loaded: #facc15;
  --st-empty: #f97316;
  --st-blocked: #1d4ed8;
  --st-load: #a855f7;
  --st-charge: #10b981;
  --st-idle: #94a3b8;
  --font-sans: "Segoe UI", system-ui, -apple-system, sans-serif;
  --font-mono: ui-monospace, "Cascadia Code", Consolas, monospace;
}

*, *::before, *::after { box-sizing: border-box; }
[hidden]:not([hidden="until-found"]) { display: none !important; }
[role="tabpanel"][hidden="until-found"] {
  pointer-events: none;
  z-index: -1;
  align-self: start;
  block-size: 0;
  overflow: hidden;
}
html, body {
  margin: 0;
  padding: 0;
  background: var(--bg);
  color: var(--ink);
  font-family: var(--font-sans);
  font-size: 13px;
  line-height: 1.4;
}
body {
  min-block-size: 100vh;
  display: flex;
  flex-direction: column;
}

/* Top bar */
.topbar {
  position: sticky;
  inset-block-start: 0;
  z-index: 30;
  background: var(--surface);
  border-block-end: 1px solid var(--border);
  padding: 8px 14px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 14px;
}
.brand {
  display: flex;
  flex-direction: column;
  min-inline-size: 185px;
}
.brand h1 {
  margin: 0;
  font-size: 14px;
  font-weight: 700;
  letter-spacing: -0.01em;
}
.brand span {
  font-size: 11px;
  color: var(--muted);
}
.scenario-picker {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 1 1 280px;
  min-inline-size: 200px;
}
.scenario-picker label {
  font-size: 11px;
  font-weight: 600;
  color: var(--muted);
  white-space: nowrap;
}
.scenario-picker select {
  flex: 1;
  min-inline-size: 0;
  font: inherit;
  font-size: 12px;
  font-weight: 600;
  color: var(--ink);
  background: var(--surface-alt);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 5px 8px;
}

/* Accessible single-row tablist (per Modern Web Guidance) */
.tablist {
  display: flex;
  flex-wrap: nowrap;
  overflow-x: auto;
  scroll-snap-type: inline proximity;
  gap: 2px;
  border-block-end: 1px solid var(--border-soft);
  scrollbar-width: none;
}
.tablist::-webkit-scrollbar { display: none; }
.tablist [role="tab"] {
  position: relative;
  flex: none;
  scroll-snap-align: start;
  appearance: none;
  background: transparent;
  border: 0;
  padding: 7px 12px;
  font: inherit;
  font-size: 12px;
  font-weight: 600;
  color: var(--muted);
  cursor: pointer;
  white-space: nowrap;
}
.tablist [role="tab"]:hover { color: var(--ink); }
.tablist [role="tab"]:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: -2px;
  border-radius: 4px;
}
.tablist [role="tab"][aria-selected="true"] {
  color: var(--accent);
}
.tablist [role="tab"][aria-selected="true"]::after {
  content: "";
  position: absolute;
  inset: auto 4px 0;
  border-block-end: 3px solid var(--accent);
}

/* Panels kept bare with inner wrappers so hidden=until-found leaves zero empty strips */
.main-grid {
  flex: 1;
  display: grid;
  min-block-size: 0;
}
.main-panel {
  grid-area: 1 / 1;
  min-inline-size: 0;
}
.panel-inner-sim {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 8px 12px 12px;
}

/* Simulation workspace */
.sim-workspace {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 316px;
  gap: 8px;
  align-items: stretch;
}
.stage-card {
  position: relative;
  background: #d7e1ec;
  border: 1px solid var(--border);
  border-radius: 8px;
  overflow: hidden;
  block-size: 470px;
}
#view-3d, #view-2d {
  position: absolute;
  inset: 0;
  inline-size: 100%;
  block-size: 100%;
}
#canvas-2d {
  display: block;
  inline-size: 100%;
  block-size: 100%;
  cursor: grab;
}
#canvas-2d:active { cursor: grabbing; }
.stage-hidden {
  visibility: hidden;
  pointer-events: none;
}

/* Floating stage HUD */
.hud-top {
  position: absolute;
  inset: 8px 8px auto 8px;
  z-index: 6;
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 6px;
  pointer-events: none;
}
.hud-group {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  background: rgba(255, 255, 255, 0.9);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 3px 5px;
  pointer-events: auto;
  backdrop-filter: blur(4px);
}
.chip-btn {
  appearance: none;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--ink);
  font: inherit;
  font-size: 11px;
  font-weight: 600;
  padding: 3px 7px;
  border-radius: 4px;
  cursor: pointer;
}
.chip-btn:hover { background: var(--surface-alt); }
.chip-btn[aria-pressed="true"] {
  background: var(--accent);
  border-color: var(--accent);
  color: #ffffff;
}
.chip-btn:focus-visible, .play-btn:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}
.hud-group-right { margin-inline-start: auto; }
.hud-bottom {
  position: absolute;
  inset: auto 8px 8px 8px;
  z-index: 6;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  pointer-events: none;
}
.hud-badge {
  background: rgba(15, 23, 42, 0.84);
  color: #f8fafc;
  font-family: var(--font-mono);
  font-size: 11px;
  padding: 3px 8px;
  border-radius: 4px;
  font-variant-numeric: tabular-nums;
}
.webgl-fallback {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  background: #e2e8f0;
  color: var(--ink);
  padding: 20px;
  text-align: center;
  z-index: 4;
}

/* Telemetry side panel */
.side-panel {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-block-size: 470px;
  overflow-y: auto;
}
.kpi-strip {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
}
.kpi-box {
  background: var(--surface-alt);
  border: 1px solid var(--border-soft);
  border-radius: 6px;
  padding: 6px 8px;
}
.kpi-label {
  font-size: 10px;
  text-transform: uppercase;
  letter-spacing: 0.03em;
  color: var(--muted);
  font-weight: 600;
}
.kpi-val {
  font-family: var(--font-mono);
  font-size: 14px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.kpi-sub {
  font-size: 10px;
  color: var(--muted);
}
.pill {
  display: inline-block;
  padding: 1px 6px;
  border-radius: 999px;
  font-size: 10px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.pill-ok { background: var(--ok-bg); color: var(--ok-ink); }
.pill-warn { background: var(--warn-bg); color: var(--warn-ink); }
.pill-crit { background: var(--crit-bg); color: var(--crit-ink); }

.section-hdr {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  border-block-end: 1px solid var(--border-soft);
  padding-block-end: 4px;
}
.section-hdr h2 {
  margin: 0;
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--muted);
}
.donut-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
}
.donut-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  background: var(--surface-alt);
  border: 1px solid var(--border-soft);
  border-radius: 6px;
  padding: 4px 3px;
}
.donut-card svg { inline-size: 72px; block-size: 72px; }
.donut-title { font-size: 11px; font-weight: 700; }
.donut-meta { font-size: 10px; color: var(--muted); font-family: var(--font-mono); font-variant-numeric: tabular-nums; }

.legend-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 3px 6px;
  font-size: 10.5px;
}
.legend-item {
  display: flex;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
}
.swatch {
  inline-size: 10px;
  block-size: 10px;
  border-radius: 2px;
  flex: none;
  border: 1px solid rgba(15, 23, 42, 0.2);
}

.inspector-box {
  background: var(--surface-alt);
  border: 1px solid var(--border-soft);
  border-radius: 6px;
  padding: 6px 8px;
  font-size: 11px;
}
.inspector-box strong { font-family: var(--font-mono); }

/* Playback bar */
.playback-bar {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 7px 12px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 10px;
}
.play-btn {
  appearance: none;
  border: 1px solid var(--accent);
  background: var(--accent);
  color: #ffffff;
  font: inherit;
  font-size: 12px;
  font-weight: 700;
  padding: 5px 12px;
  border-radius: 6px;
  cursor: pointer;
}
.play-btn.secondary {
  background: var(--surface-alt);
  color: var(--ink);
  border-color: var(--border);
}
.play-btn.danger {
  background: var(--crit-bg);
  color: var(--crit-ink);
  border-color: #fca5a5;
}
.play-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.scrubber-wrap {
  position: relative;
  flex: 1 1 240px;
  display: flex;
  align-items: center;
  min-inline-size: 160px;
}
.scrubber-wrap input[type="range"] {
  inline-size: 100%;
  accent-color: var(--accent);
  cursor: pointer;
}
.stop-marker {
  position: absolute;
  inset-block: 2px;
  inline-size: 2px;
  background: #dc2626;
  pointer-events: none;
}
.clock-readout {
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.speed-group { display: flex; gap: 3px; flex-wrap: wrap; }

/* Gantt panel */
.gantt-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.gantt-scroll {
  position: relative;
  overflow-y: auto;
  overflow-x: hidden;
  max-block-size: 230px;
  border: 1px solid var(--border-soft);
  border-radius: 4px;
  background: #ffffff;
}
#canvas-gantt {
  display: block;
  inline-size: 100%;
  cursor: crosshair;
}
.floating-tip {
  position: fixed;
  z-index: 60;
  pointer-events: none;
  background: rgba(15, 23, 42, 0.94);
  color: #f8fafc;
  border-radius: 6px;
  padding: 6px 9px;
  font-size: 11px;
  line-height: 1.35;
  max-inline-size: 290px;
  box-shadow: 0 6px 18px rgba(15, 23, 42, 0.25);
  font-variant-numeric: tabular-nums;
}

/* Analytics & sensitivity report tab */
.analytics-inner {
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-inline-size: 1460px;
  margin-inline: auto;
  inline-size: 100%;
}
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 12px 14px;
}
.card h2 {
  margin: 0 0 6px;
  font-size: 14px;
}
.card p.lead {
  margin: 0 0 10px;
  font-size: 12px;
  color: var(--muted);
}
.diff-banner {
  background: var(--ok-bg);
  color: var(--ok-ink);
  border: 1px solid #86efac;
  border-radius: 6px;
  padding: 8px 12px;
  font-size: 12px;
  font-weight: 600;
}
.meta-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  margin-block-start: 6px;
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--muted);
}
.sub-panels { display: grid; margin-block-start: 8px; }
.sub-panel { grid-area: 1 / 1; min-inline-size: 0; }
.sub-panel-inner { padding-block-start: 4px; }

/* Responsive semantic tables (per Modern Web Guidance) */
.table-wrapper {
  overflow: auto;
  max-inline-size: 100%;
  max-block-size: 440px;
  border: 1px solid var(--border-soft);
  border-radius: 6px;
}
.table-wrapper:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
table {
  inline-size: 100%;
  border-collapse: separate;
  border-spacing: 0;
  font-size: 11.5px;
  font-variant-numeric: tabular-nums;
}
caption {
  text-align: start;
  font-size: 11px;
  font-weight: 600;
  color: var(--muted);
  padding: 6px 10px;
  background: var(--surface-alt);
  border-block-end: 1px solid var(--border-soft);
}
thead th {
  position: sticky;
  inset-block-start: 0;
  z-index: 2;
  background: #f1f5f9;
  color: var(--ink);
  font-weight: 700;
  text-align: end;
  padding: 6px 8px;
  border-block-end: 1px solid var(--border);
  white-space: nowrap;
}
thead th:first-child {
  text-align: start;
  inset-inline-start: 0;
  z-index: 3;
}
tbody th {
  position: sticky;
  inset-inline-start: 0;
  z-index: 1;
  background: var(--surface);
  text-align: start;
  font-weight: 600;
  padding: 5px 8px;
  border-block-end: 1px solid var(--border-soft);
  white-space: nowrap;
}
tbody td {
  text-align: end;
  padding: 5px 8px;
  border-block-end: 1px solid var(--border-soft);
  white-space: nowrap;
  font-family: var(--font-mono);
}
tbody tr:nth-child(even) td,
tbody tr:nth-child(even) th {
  background: var(--surface-alt);
}
tbody tr.row-rec td,
tbody tr.row-rec th {
  background: #eff6ff;
}
.mono-note {
  font-family: var(--font-mono);
  font-size: 11px;
}
.bar-mini {
  display: inline-flex;
  inline-size: 84px;
  block-size: 10px;
  border-radius: 2px;
  overflow: hidden;
  border: 1px solid rgba(15, 23, 42, 0.15);
  vertical-align: middle;
}

@media (max-width: 1020px) {
  .sim-workspace { grid-template-columns: minmax(0, 1fr); }
  .stage-card { block-size: 380px; }
  .side-panel { max-block-size: none; }
  .donut-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); }
}
@media (max-width: 600px) {
  .topbar { padding: 6px 10px; }
  .donut-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .stage-card { block-size: 310px; }
}
</style>
</head>
<body>

<header class="topbar">
  <div class="brand">
    <h1>AMS 4-Line · DES v3.0 Replay</h1>
    <span>Tham số khóa 2026-12-10 · 12 GLB + 4 SVG offline</span>
  </div>
  <div class="scenario-picker">
    <label for="scenario-select">Kịch bản:</label>
    <select id="scenario-select"></select>
  </div>
  <div class="tablist" role="tablist" aria-label="Chế độ hiển thị chính" id="main-tablist">
    <button type="button" role="tab" id="tab-3d" aria-selected="true" tabindex="0">3D Workshop</button>
    <button type="button" role="tab" id="tab-2d" aria-selected="false" tabindex="-1">2D Top-Down</button>
    <button type="button" role="tab" id="tab-analytics" aria-selected="false" tabindex="-1">Độ nhạy &amp; Báo cáo</button>
  </div>
</header>

<main class="main-grid">
  <section class="main-panel" role="tabpanel" id="panel-sim" aria-labelledby="tab-3d">
    <div class="panel-inner-sim">
      <div class="sim-workspace">
        <div class="stage-card" id="stage-card">
          <div id="view-3d" aria-label="Khung nhìn mô phỏng 3D Three.js"></div>
          <div id="view-2d" class="stage-hidden" aria-label="Sơ đồ 2D nhìn từ trên xuống">
            <canvas id="canvas-2d"></canvas>
          </div>
          <div class="webgl-fallback" id="webgl-fallback" hidden>
            <strong>Không khởi tạo được ngữ cảnh WebGL 3D trên trình duyệt này.</strong>
            <span>Bạn có thể chuyển sang tab <b>2D Top-Down</b> để xem đầy đủ 4 icon SVG, heatmap 80 trạm và Gantt đồng bộ.</span>
            <button type="button" class="play-btn" id="btn-switch-2d">Mở 2D Top-Down</button>
          </div>
          <div class="hud-top">
            <div class="hud-group" id="cam-presets" aria-label="Góc nhìn camera 3D">
              <button type="button" class="chip-btn" data-cam="overview" aria-pressed="true">Tổng thể</button>
              <button type="button" class="chip-btn" data-cam="warehouse" aria-pressed="false">Kho &amp; Cửa cuốn</button>
              <button type="button" class="chip-btn" data-cam="upper" aria-pressed="false">FUSER → CONV</button>
              <button type="button" class="chip-btn" data-cam="lower" aria-pressed="false">DLP → IMAGE</button>
              <button type="button" class="chip-btn" data-cam="hanc" aria-pressed="false">HAN_C棚</button>
            </div>
            <div class="hud-group hud-group-right" id="fleet-filters" aria-label="Lọc đội xe hiển thị">
              <button type="button" class="chip-btn" data-fleet="ACR" aria-pressed="true">ACR</button>
              <button type="button" class="chip-btn" data-fleet="CTU" aria-pressed="true">CTU</button>
              <button type="button" class="chip-btn" data-fleet="AGV" aria-pressed="true">AGV</button>
              <button type="button" class="chip-btn" data-fleet="AMM" aria-pressed="true">AMM</button>
            </div>
          </div>
          <div class="hud-bottom">
            <span class="hud-badge" id="hud-activity">Đang nạp 12 mô hình 3D...</span>
            <span class="hud-badge" id="hud-door">Cửa cuốn: — lượt/h</span>
          </div>
        </div>

        <aside class="side-panel" aria-label="Thông số tức thời và hiệu suất đội xe">
          <div class="kpi-strip">
            <div class="kpi-box">
              <div class="kpi-label">Tổng số xe</div>
              <div class="kpi-val" id="kpi-total">—</div>
              <div class="kpi-sub" id="kpi-split">—</div>
            </div>
            <div class="kpi-box">
              <div class="kpi-label">Trạng thái line (ca 1)</div>
              <div class="kpi-val" id="kpi-stop">—</div>
              <div class="kpi-sub" id="kpi-stop-sub">—</div>
            </div>
            <div class="kpi-box">
              <div class="kpi-label">Cửa cuốn chung</div>
              <div class="kpi-val" id="kpi-door">—</div>
              <div class="kpi-sub" id="kpi-door-sub">—</div>
            </div>
            <div class="kpi-box">
              <div class="kpi-label">Đang hoạt động @ t</div>
              <div class="kpi-val" id="kpi-moving">—</div>
              <div class="kpi-sub" id="kpi-blocked-now">—</div>
            </div>
          </div>

          <div class="section-hdr">
            <h2>Transports Utilization</h2>
            <button type="button" class="chip-btn" id="btn-donut-mode" aria-pressed="false">Cả ca</button>
          </div>
          <div class="donut-grid" id="donut-grid"></div>

          <div class="section-hdr"><h2>Bảng màu trạng thái (FlexSim)</h2></div>
          <div class="legend-grid">
            <div class="legend-item"><span class="swatch" style="background:var(--st-loaded)"></span>LoadedTravel</div>
            <div class="legend-item"><span class="swatch" style="background:var(--st-empty)"></span>EmptyTravel</div>
            <div class="legend-item"><span class="swatch" style="background:var(--st-blocked)"></span>Blocked</div>
            <div class="legend-item"><span class="swatch" style="background:var(--st-load)"></span>LoadUnload</div>
            <div class="legend-item"><span class="swatch" style="background:var(--st-charge)"></span>Charging (30s)</div>
            <div class="legend-item"><span class="swatch" style="background:var(--st-idle)"></span>Idle</div>
          </div>

          <div class="section-hdr"><h2>Đối tượng đang chọn</h2></div>
          <div class="inspector-box" id="inspector-box">
            Nhấp chuột vào một xe trên bản đồ 2D hoặc một dải trên biểu đồ Gantt để xem chi tiết hành trình.
          </div>
        </aside>
      </div>

      <div class="playback-bar" role="region" aria-label="Điều khiển phát lại mô phỏng">
        <button type="button" class="play-btn" id="btn-play">▶ Chạy</button>
        <button type="button" class="play-btn secondary" id="btn-reset">↺ Đầu ca</button>
        <button type="button" class="play-btn danger" id="btn-jump-stop" disabled>⚠ Tới điểm dừng</button>
        <div class="speed-group" aria-label="Tốc độ phát">
          <button type="button" class="chip-btn" data-speed="1" aria-pressed="false">1×</button>
          <button type="button" class="chip-btn" data-speed="10" aria-pressed="false">10×</button>
          <button type="button" class="chip-btn" data-speed="30" aria-pressed="true">30×</button>
          <button type="button" class="chip-btn" data-speed="60" aria-pressed="false">60×</button>
          <button type="button" class="chip-btn" data-speed="180" aria-pressed="false">180×</button>
          <button type="button" class="chip-btn" data-speed="600" aria-pressed="false">600×</button>
        </div>
        <div class="scrubber-wrap">
          <input type="range" id="time-scrubber" min="0" max="27370" step="1" value="0" aria-label="Thanh tua thời gian mô phỏng">
          <div class="stop-marker" id="stop-marker" hidden></div>
        </div>
        <div class="clock-readout" id="clock-readout">07:45:00 [0.0 s]</div>
      </div>

      <section class="gantt-card" aria-label="Biểu đồ Gantt trạng thái từng xe">
        <div class="section-hdr">
          <h2>Biểu đồ Gantt trạng thái xe (kéo/nhấp để tua thời gian · di chuột xem chi tiết)</h2>
          <span class="mono-note" id="gantt-meta">—</span>
        </div>
        <div class="gantt-scroll" id="gantt-scroll">
          <canvas id="canvas-gantt"></canvas>
        </div>
      </section>
    </div>
  </section>

  <section class="main-panel" role="tabpanel" id="panel-analytics" aria-labelledby="tab-analytics" hidden="until-found">
    <div class="analytics-inner">
      <div class="card" id="card-diff"></div>
      <div class="card" id="card-calibration"></div>
      <div class="card" id="card-packages"></div>
      <div class="card">
        <h2>Quét lưới thiết bị &amp; Độ nhạy 5 điểm nghiệp vụ còn mở</h2>
        <p class="lead">Tất cả chạy liên hoàn 4 đội xe trên cùng mạng đường đơn 1 chiều &amp; 1 cửa cuốn chung · chân trời 5 ca = 136.850 s hoạt động × 5 seeds (11, 22, 33, 44, 55).</p>
        <div class="tablist" role="tablist" aria-label="Nhóm bảng độ nhạy" id="sens-tablist">
          <button type="button" role="tab" id="stab-grids" aria-selected="true" tabindex="0">Lưới nền (ACR/CTU/AGV/AMM)</button>
          <button type="button" role="tab" id="stab-q1" aria-selected="false" tabindex="-1">Q1: ACR Inbound</button>
          <button type="button" role="tab" id="stab-q2" aria-selected="false" tabindex="-1">Q2: Băng tải 97s/194s</button>
          <button type="button" role="tab" id="stab-q3" aria-selected="false" tabindex="-1">Q3: AGV luật PULL &amp; XYZ</button>
          <button type="button" role="tab" id="stab-q4" aria-selected="false" tabindex="-1">Q4: CTU Availability &amp; Sạc</button>
          <button type="button" role="tab" id="stab-amm" aria-selected="false" tabindex="-1">AMM 60/60/60s &amp; HAN_C棚</button>
        </div>
        <div class="sub-panels" id="sens-panels"></div>
      </div>
    </div>
  </section>
</main>

<div class="floating-tip" id="floating-tip" hidden></div>

<script>__THREE_JS__</script>
<script>__ORBIT_JS__</script>
<script>
const DES_REPORT = __REPORT_JSON__;
const DES_TRACES = __TRACES_JSON__;
const GLB_B64 = __GLB_JSON__;
const SVG_URIS = __SVG_JSON__;

const STATES = DES_TRACES.states;
const STATE_COLORS = STATES.map(s => DES_TRACES.colors[s]);
const FLEETS = ['ACR', 'CTU', 'AGV', 'AMM'];
const FLEET_GLB = { ACR: 'acr.glb', CTU: 'ctu.glb', AGV: 'agv.glb', AMM: 'amm.glb' };
const FLEET_SVG = { ACR: 'acr_top.svg', CTU: 'ctu_top.svg', AGV: 'agv_top.svg', AMM: 'amm_top.svg' };

const SCENARIO_KEYS = Object.keys(DES_TRACES.scenarios);
let currentKey = SCENARIO_KEYS.includes('4line_recommended') ? '4line_recommended' : SCENARIO_KEYS[0];
let activeView = '3d';
let simTime = 900.0;
let playing = false;
let speed = 30;
let donutCumMode = false;
let visibleFleets = new Set(FLEETS);
let selectedVehicleId = null;
let lastFrameMs = performance.now();

// Loaded 2D SVG images
const svgImages = {};
for (const f of FLEETS) {
  const img = new Image();
  img.src = SVG_URIS[FLEET_SVG[f]];
  svgImages[f] = img;
}

// Helpers
function escapeHtml(str) {
  return String(str).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function fmtClock(sec) {
  const base = 7 * 3600 + 45 * 60 + Math.floor(sec);
  const hh = String(Math.floor(base / 3600) % 24).padStart(2, '0');
  const mm = String(Math.floor((base % 3600) / 60)).padStart(2, '0');
  const ss = String(base % 60).padStart(2, '0');
  return `${hh}:${mm}:${ss} [${sec.toFixed(1)} s]`;
}

function findSegmentAt(segs, t) {
  let lo = 0, hi = segs.length - 1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    const s = segs[mid];
    if (t < s[0]) hi = mid - 1;
    else if (t >= s[1]) lo = mid + 1;
    else return s;
  }
  return null;
}

function samplePolyline(flatPts, frac) {
  const n = flatPts.length >> 1;
  if (n === 0) return [0, 0, 0];
  if (n === 1) return [flatPts[0], flatPts[1], 0];
  const f = Math.max(0, Math.min(1, frac));
  let total = 0;
  const lens = [];
  for (let i = 0; i < n - 1; i++) {
    const dx = flatPts[(i + 1) * 2] - flatPts[i * 2];
    const dz = flatPts[(i + 1) * 2 + 1] - flatPts[i * 2 + 1];
    const d = Math.hypot(dx, dz);
    lens.push(d);
    total += d;
  }
  if (total < 1e-4) return [flatPts[0], flatPts[1], 0];
  let target = f * total;
  for (let i = 0; i < lens.length; i++) {
    const d = lens[i];
    if (target <= d || i === lens.length - 1) {
      const r = d > 1e-4 ? target / d : 0;
      const x0 = flatPts[i * 2], z0 = flatPts[i * 2 + 1];
      const x1 = flatPts[(i + 1) * 2], z1 = flatPts[(i + 1) * 2 + 1];
      return [x0 + (x1 - x0) * r, z0 + (z1 - z0) * r, Math.atan2(x1 - x0, z1 - z0)];
    }
    target -= d;
  }
  return [flatPts[(n - 1) * 2], flatPts[(n - 1) * 2 + 1], 0];
}

function evalVehicleAt(v, t) {
  const seg = findSegmentAt(v.segs, t);
  if (!seg) {
    return { x: v.home[0], z: v.home[1], yaw: 0, stateIdx: 5, full: 0, empty: 0, note: 'Idle at home' };
  }
  const dur = Math.max(0.05, seg[1] - seg[0]);
  const [x, z, yaw] = samplePolyline(seg[3], (t - seg[0]) / dur);
  return { x, z, yaw, stateIdx: seg[2], full: seg[4], empty: seg[5], note: seg[6], seg };
}

// Accessible tablist controller with arrow keys & beforematch support
function wireTablist(tablistEl, onSelect) {
  const tabs = Array.from(tablistEl.querySelectorAll('[role="tab"]'));
  function activate(tab, shouldFocus) {
    for (const t of tabs) {
      const sel = t === tab;
      t.setAttribute('aria-selected', sel ? 'true' : 'false');
      t.tabIndex = sel ? 0 : -1;
    }
    tab.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    if (shouldFocus) tab.focus();
    onSelect(tab.id);
  }
  tablistEl.addEventListener('click', e => {
    const btn = e.target.closest('[role="tab"]');
    if (btn && tablistEl.contains(btn)) activate(btn, false);
  });
  tablistEl.addEventListener('keydown', e => {
    const idx = tabs.indexOf(document.activeElement);
    if (idx < 0) return;
    let next = -1;
    if (e.key === 'ArrowRight') next = (idx + 1) % tabs.length;
    else if (e.key === 'ArrowLeft') next = (idx - 1 + tabs.length) % tabs.length;
    else if (e.key === 'Home') next = 0;
    else if (e.key === 'End') next = tabs.length - 1;
    if (next >= 0) {
      e.preventDefault();
      activate(tabs[next], true);
    }
  });
  return activate;
}

const panelSim = document.getElementById('panel-sim');
const panelAnalytics = document.getElementById('panel-analytics');
const view3d = document.getElementById('view-3d');
const view2d = document.getElementById('view-2d');
const camPresetsEl = document.getElementById('cam-presets');

const activateMainTab = wireTablist(document.getElementById('main-tablist'), id => {
  if (id === 'tab-analytics') {
    activeView = 'analytics';
    panelSim.setAttribute('hidden', 'until-found');
    panelAnalytics.removeAttribute('hidden');
  } else {
    activeView = id === 'tab-3d' ? '3d' : '2d';
    panelAnalytics.setAttribute('hidden', 'until-found');
    panelSim.removeAttribute('hidden');
    panelSim.setAttribute('aria-labelledby', id);
    view3d.classList.toggle('stage-hidden', activeView !== '3d');
    view2d.classList.toggle('stage-hidden', activeView !== '2d');
    document.getElementById('webgl-fallback').hidden = (activeView !== '3d' || threeOk);
    camPresetsEl.style.display = activeView === '3d' ? 'flex' : 'none';
    resizeAll();
    renderFrame();
  }
});

panelAnalytics.addEventListener('beforematch', () => activateMainTab(document.getElementById('tab-analytics'), false));
panelSim.addEventListener('beforematch', () => activateMainTab(document.getElementById('tab-2d'), false));
document.getElementById('btn-switch-2d').addEventListener('click', () => activateMainTab(document.getElementById('tab-2d'), false));

// Minimal binary glTF 2.0 loader reusing the exact convention from assets-3d/preview.html
function parseGLB(b64) {
  const binStr = atob(b64);
  const bytes = new Uint8Array(binStr.length);
  for (let i = 0; i < binStr.length; i++) bytes[i] = binStr.charCodeAt(i);
  const dv = new DataView(bytes.buffer);
  if (dv.getUint32(0, true) !== 0x46546C67) throw new Error('Invalid GLB header');
  const jLen = dv.getUint32(12, true);
  const gltf = JSON.parse(new TextDecoder().decode(bytes.subarray(20, 20 + jLen)));
  const bOff = 20 + jLen + 8;
  const bin = bytes.buffer.slice(bOff);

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

// ---------------------------------------------------------------------------
// Three.js 3D Workshop Scene
// ---------------------------------------------------------------------------
let threeOk = false;
let scene, camera, renderer, controls, vehicleLayer;
const templates3d = {};
const vehicleMeshes = {};
const haloGeo = typeof THREE !== 'undefined' ? new THREE.RingGeometry(0.72, 0.96, 20) : null;
if (haloGeo) haloGeo.rotateX(-Math.PI / 2);

function makeLabelSprite(text, bg = '#0f172a', fg = '#f8fafc', scaleX = 7.5) {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 96;
  const ctx = c.getContext('2d');
  ctx.fillStyle = bg;
  ctx.globalAlpha = 0.88;
  ctx.fillRect(4, 10, 504, 76);
  ctx.globalAlpha = 1;
  ctx.strokeStyle = '#94a3b8';
  ctx.lineWidth = 4;
  ctx.strokeRect(4, 10, 504, 76);
  ctx.fillStyle = fg;
  ctx.font = 'bold 34px "Segoe UI", sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(text, 256, 49);
  const tex = new THREE.CanvasTexture(c);
  const mat = new THREE.SpriteMaterial({ map: tex, transparent: true });
  const sp = new THREE.Sprite(mat);
  sp.scale.set(scaleX, scaleX * (96 / 512), 1);
  return sp;
}

function heatColorHex(totBoxes) {
  if (totBoxes >= 50) return 0xdc2626;
  if (totBoxes >= 25) return 0xf97316;
  if (totBoxes >= 10) return 0xeab308;
  return 0x22c55e;
}

function init3D() {
  try {
    scene = new THREE.Scene();
    scene.background = new THREE.Color('#cfdbe8');
    const w = view3d.clientWidth || 960;
    const h = view3d.clientHeight || 470;
    camera = new THREE.PerspectiveCamera(40, w / h, 0.2, 260);
    renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(w, h);
    renderer.outputEncoding = THREE.sRGBEncoding;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.02;
    view3d.appendChild(renderer.domElement);

    controls = new THREE.OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.maxPolarAngle = Math.PI * 0.485;

    scene.add(new THREE.HemisphereLight(0xf8fafc, 0x64748b, 0.95));
    const sun = new THREE.DirectionalLight(0xffffff, 0.95);
    sun.position.set(28, 48, 30);
    scene.add(sun);
    const fill = new THREE.DirectionalLight(0xbfdbfe, 0.4);
    fill.position.set(-30, 22, -26);
    scene.add(fill);

    // Parse all 12 GLB models once into templates
    for (const name of Object.keys(GLB_B64)) {
      templates3d[name] = parseGLB(GLB_B64[name]);
    }

    // Floor: Warehouse (left, cool slate) + Workshop (right, subtle ESD tint)
    const whFloor = new THREE.Mesh(
      new THREE.PlaneGeometry(40, 42),
      new THREE.MeshStandardMaterial({ color: 0xdbe3ec, roughness: 0.95 })
    );
    whFloor.rotation.x = -Math.PI / 2;
    whFloor.position.set(-20, 0, 0);
    scene.add(whFloor);

    const wsFloor = new THREE.Mesh(
      new THREE.PlaneGeometry(66, 42),
      new THREE.MeshStandardMaterial({ color: 0xd2e3dc, roughness: 0.95 })
    );
    wsFloor.rotation.x = -Math.PI / 2;
    wsFloor.position.set(33, 0, 0);
    scene.add(wsFloor);

    const grid = new THREE.GridHelper(106, 53, 0x94a3b8, 0xbecad6);
    grid.position.set(12, 0.01, 0);
    scene.add(grid);

    // Dividing wall at X=0 with SINGLE shared shutter doorway opening (Z = 0 .. 4.8)
    const wallMat = new THREE.MeshStandardMaterial({ color: 0x64748b, roughness: 0.75, transparent: true, opacity: 0.72 });
    const wallN = new THREE.Mesh(new THREE.BoxGeometry(0.45, 4.2, 20.5), wallMat);
    wallN.position.set(0, 2.1, -10.25);
    scene.add(wallN);
    const wallS = new THREE.Mesh(new THREE.BoxGeometry(0.45, 4.2, 16.0), wallMat);
    wallS.position.set(0, 2.1, 12.8);
    scene.add(wallS);
    const header = new THREE.Mesh(
      new THREE.BoxGeometry(0.55, 1.1, 5.2),
      new THREE.MeshStandardMaterial({ color: 0xea580c, roughness: 0.5 })
    );
    header.position.set(0, 3.65, 2.4);
    scene.add(header);
    const doorLbl = makeLabelSprite('CỬA CUỐN CHUNG (4.8m)', '#9a3412', '#fff7ed', 6.8);
    doorLbl.position.set(0, 5.1, 2.4);
    scene.add(doorLbl);

    // Zone pads
    const geo = DES_TRACES.geometry;
    for (const [zk, z] of Object.entries(geo.zones)) {
      const col = zk.includes('ams') ? 0xc7d2fe : zk.includes('agv') ? 0xfef3c7 : zk.includes('han_c') ? 0xf3e8ff : 0xe2e8f0;
      const pad = new THREE.Mesh(
        new THREE.PlaneGeometry(z.w, z.d),
        new THREE.MeshStandardMaterial({ color: col, roughness: 0.92 })
      );
      pad.rotation.x = -Math.PI / 2;
      pad.position.set(z.x, 0.02, z.z);
      scene.add(pad);
      const sp = makeLabelSprite(z.label, '#1e293b', '#f8fafc', Math.min(8.5, z.w * 0.68));
      sp.position.set(z.x, 3.4, z.z);
      scene.add(sp);
    }

    // AMS Block 2 & Block 3 racks (ams_rack_5tier.glb)
    for (const baseZ of [-11.8, -8.4, -5.0, 3.4, 6.8, 10.2]) {
      for (const rx of [-30.0, -26.0, -22.0]) {
        const rack = templates3d['ams_rack_5tier.glb'].clone();
        rack.position.set(rx, 0, baseZ);
        scene.add(rack);
      }
    }

    // Roller conveyors (conveyor_seg.glb): outbound VirtualExitConveyor + inbound gate
    for (const cx of [-16.2, -14.2, -12.2]) {
      const cv = templates3d['conveyor_seg.glb'].clone();
      cv.position.set(cx, 0, 1.2);
      scene.add(cv);
    }
    for (const cz of [-4.4, -2.4, -0.4, 1.6]) {
      const cv = templates3d['conveyor_seg.glb'].clone();
      cv.rotation.y = Math.PI / 2;
      cv.position.set(-15.8, 0, cz);
      scene.add(cv);
    }

    // HAN_C棚 7m gravity rack + CELL-入庫 robot
    const hanc = templates3d['han_c_rack.glb'].clone();
    hanc.position.set(-10.5, 0, -8.5);
    scene.add(hanc);

    // Sample cargo boxes in EmptyBoxReturn & AGV staging so all 12 GLBs appear visibly in-scene
    const sampleOri = templates3d['oricon_box.glb'].clone();
    sampleOri.position.set(-6.0, 0, 8.8);
    scene.add(sampleOri);
    const sampleCell = templates3d['cellcon_box.glb'].clone();
    sampleCell.position.set(-6.6, 0, -8.5);
    scene.add(sampleCell);
    const sampleCarton = templates3d['non_oricon_carton.glb'].clone();
    sampleCarton.position.set(-12.0, 0, -15.2);
    scene.add(sampleCarton);

    // 4 Independent U-lines (19.5 m x 5.2 m) with real workbench_3tier.glb & std_rack.glb
    const lineMat = new THREE.MeshStandardMaterial({ color: 0xf1f5f9, roughness: 0.88 });
    for (const ln of geo.lines) {
      const apron = new THREE.Mesh(new THREE.BoxGeometry(ln.length, 0.08, ln.width), lineMat);
      apron.position.set(ln.x + ln.length / 2, 0.04, ln.z);
      scene.add(apron);
      const sp = makeLabelSprite(`${ln.unit} (20 STD · 19.5×5.2m)`, '#0f172a', '#f8fafc', 9.2);
      sp.position.set(ln.x + ln.length / 2, 2.75, ln.z);
      scene.add(sp);
    }
    for (const st of geo.stations) {
      const isBot = st.std_num <= 10;
      const zRack = isBot ? st.z - 0.92 : st.z + 0.92;
      const zWb = isBot ? st.z - 1.92 : st.z + 1.92;
      const pad = new THREE.Mesh(
        new THREE.PlaneGeometry(1.45, 0.55),
        new THREE.MeshBasicMaterial({ color: heatColorHex(st.tot_b) })
      );
      pad.rotation.x = -Math.PI / 2;
      pad.position.set(st.x, 0.035, st.z);
      scene.add(pad);
      if (st.std_num % 2 === 1) {
        const sr = templates3d['std_rack.glb'].clone();
        sr.position.set(st.x, 0.08, zRack);
        scene.add(sr);
        const wb = templates3d['workbench_3tier.glb'].clone();
        wb.position.set(st.x, 0.08, zWb);
        wb.rotation.y = isBot ? 0 : Math.PI;
        scene.add(wb);
      }
    }

    // Track polylines
    for (const [tk, pts] of Object.entries(geo.tracks)) {
      const isRet = tk.endsWith('_ret');
      const verts = pts.map(p => new THREE.Vector3(p[0], 0.05, p[1]));
      const lg = new THREE.BufferGeometry().setFromPoints(verts);
      const lm = new THREE.LineBasicMaterial({ color: isRet ? 0xc2410c : 0x1e293b });
      scene.add(new THREE.Line(lg, lm));
    }

    vehicleLayer = new THREE.Group();
    scene.add(vehicleLayer);
    setCameraPreset('overview');
    threeOk = true;
  } catch (err) {
    threeOk = false;
    document.getElementById('webgl-fallback').hidden = false;
    document.getElementById('hud-activity').textContent = 'WebGL fallback -> dùng tab 2D Top-Down';
  }
}

function setCameraPreset(name) {
  if (!controls || !camera) return;
  const presets = {
    overview:  { pos: [8, 46, 44], target: [8, 0, 0] },
    warehouse: { pos: [-16, 20, 21], target: [-14, 0.5, 1] },
    upper:     { pos: [32, 19, 10], target: [32, 0.5, -7.4] },
    lower:     { pos: [32, 19, 27], target: [32, 0.5, 9.0] },
    hanc:      { pos: [-10.5, 7.5, -1.0], target: [-10.5, 0.9, -8.5] },
  };
  const p = presets[name] || presets.overview;
  camera.position.set(...p.pos);
  controls.target.set(...p.target);
  controls.update();
}

function rebuild3DVehicles() {
  if (!threeOk) return;
  while (vehicleLayer.children.length) vehicleLayer.remove(vehicleLayer.children[0]);
  for (const k of Object.keys(vehicleMeshes)) delete vehicleMeshes[k];
  const sc = DES_TRACES.scenarios[currentKey];
  for (const v of sc.vehicles) {
    const holder = new THREE.Group();
    const model = templates3d[FLEET_GLB[v.fleet]].clone();
    holder.add(model);
    const haloMat = new THREE.MeshBasicMaterial({ color: 0x94a3b8, side: THREE.DoubleSide });
    const halo = new THREE.Mesh(haloGeo, haloMat);
    halo.position.y = 0.06;
    holder.add(halo);
    vehicleLayer.add(holder);
    vehicleMeshes[v.id] = { holder, model, haloMat };
  }
}

function update3D(evalMap) {
  if (!threeOk) return;
  const sc = DES_TRACES.scenarios[currentKey];
  for (const v of sc.vehicles) {
    const entry = vehicleMeshes[v.id];
    if (!entry) continue;
    const vis = visibleFleets.has(v.fleet);
    entry.holder.visible = vis;
    if (!vis) continue;
    const ev = evalMap[v.id];
    entry.holder.position.set(ev.x, 0.02, ev.z);
    entry.holder.rotation.y = ev.yaw;
    entry.haloMat.color.set(STATE_COLORS[ev.stateIdx]);
    entry.model.traverse(obj => {
      if (obj.name === 'cargo_slot_empty') obj.visible = ev.empty > 0;
      else if (obj.name === 'cargo_active' || obj.name === 'cargo_held') obj.visible = ev.full > 0;
      else if (obj.name === 'cargo_slot_full') obj.visible = ev.full > 0;
      else if (obj.name === 'cargo_slot_1') obj.visible = v.fleet === 'AMM' ? false : ev.full >= 1;
      else if (obj.name === 'cargo_slot_2') obj.visible = v.fleet === 'AMM' ? (ev.full + ev.empty > 0) : ev.full >= 2;
      else if (obj.name === 'cargo_slot_3') obj.visible = ev.full >= 3;
    });
  }
  controls.update();
  renderer.render(scene, camera);
}

// ---------------------------------------------------------------------------
// 2D Top-Down Canvas (embeds the 4 real .svg sprites + 80 STD heatmap)
// ---------------------------------------------------------------------------
const canvas2d = document.getElementById('canvas-2d');
const ctx2d = canvas2d.getContext('2d');
let view2dBox = { minX: -36, maxX: 59, minZ: -19, maxZ: 18 };
let hitVehicles2d = [];

function worldTo2d(wx, wz, cw, ch) {
  const pad = 18;
  const sx = (cw - 2 * pad) / (view2dBox.maxX - view2dBox.minX);
  const sz = (ch - 2 * pad) / (view2dBox.maxZ - view2dBox.minZ);
  const s = Math.min(sx, sz);
  const ox = (cw - (view2dBox.maxX - view2dBox.minX) * s) / 2 - view2dBox.minX * s;
  const oy = (ch - (view2dBox.maxZ - view2dBox.minZ) * s) / 2 - view2dBox.minZ * s;
  return [wx * s + ox, wz * s + oy, s];
}

function render2D(evalMap) {
  const rect = view2d.getBoundingClientRect();
  const cw = Math.max(300, rect.width);
  const ch = Math.max(240, rect.height);
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  if (canvas2d.width !== Math.round(cw * dpr) || canvas2d.height !== Math.round(ch * dpr)) {
    canvas2d.width = Math.round(cw * dpr);
    canvas2d.height = Math.round(ch * dpr);
  }
  ctx2d.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx2d.fillStyle = '#dde6f0';
  ctx2d.fillRect(0, 0, cw, ch);

  const [x0, y0, s] = worldTo2d(-35, -18, cw, ch);
  const [xw] = worldTo2d(0, 0, cw, ch);
  const [x1, y1] = worldTo2d(58, 17, cw, ch);
  ctx2d.fillStyle = '#e5ebf2';
  ctx2d.fillRect(x0, y0, xw - x0, y1 - y0);
  ctx2d.fillStyle = '#dbeae3';
  ctx2d.fillRect(xw, y0, x1 - xw, y1 - y0);

  // Subtle 5m grid
  ctx2d.strokeStyle = 'rgba(100,116,139,0.18)';
  ctx2d.lineWidth = 1;
  for (let gx = -35; gx <= 55; gx += 5) {
    const [px] = worldTo2d(gx, 0, cw, ch);
    ctx2d.beginPath(); ctx2d.moveTo(px, y0); ctx2d.lineTo(px, y1); ctx2d.stroke();
  }
  for (let gz = -15; gz <= 15; gz += 5) {
    const [, py] = worldTo2d(0, gz, cw, ch);
    ctx2d.beginPath(); ctx2d.moveTo(x0, py); ctx2d.lineTo(x1, py); ctx2d.stroke();
  }

  const geo = DES_TRACES.geometry;
  // Zones
  for (const [zk, z] of Object.entries(geo.zones)) {
    const [zx, zy] = worldTo2d(z.x - z.w / 2, z.z - z.d / 2, cw, ch);
    ctx2d.fillStyle = zk.includes('ams') ? '#c7d2fe' : zk.includes('agv') ? '#fef3c7' : zk.includes('han_c') ? '#f3e8ff' : '#cbd5e1';
    ctx2d.strokeStyle = '#64748b';
    ctx2d.lineWidth = 1;
    ctx2d.fillRect(zx, zy, z.w * s, z.d * s);
    ctx2d.strokeRect(zx, zy, z.w * s, z.d * s);
    ctx2d.fillStyle = '#1e293b';
    ctx2d.font = `600 ${Math.max(8, Math.min(10.5, s * 0.85))}px "Segoe UI", sans-serif`;
    ctx2d.textAlign = 'center';
    if (z.w >= 4.0) {
      const ly = zk === 'conveyor_out' ? zy + z.d * s + 10 : zy + 11;
      ctx2d.fillText(z.label, zx + (z.w * s) / 2, ly);
    }
  }

  // Dividing wall & single shutter doorway
  const [, dMin] = worldTo2d(0, geo.shutter.z_min, cw, ch);
  const [, dMax] = worldTo2d(0, geo.shutter.z_max, cw, ch);
  ctx2d.strokeStyle = '#334155';
  ctx2d.lineWidth = Math.max(3, s * 0.4);
  ctx2d.beginPath();
  ctx2d.moveTo(xw, y0); ctx2d.lineTo(xw, dMin);
  ctx2d.moveTo(xw, dMax); ctx2d.lineTo(xw, y1);
  ctx2d.stroke();
  ctx2d.strokeStyle = '#ea580c';
  ctx2d.lineWidth = 2;
  ctx2d.setLineDash([4, 3]);
  ctx2d.strokeRect(xw - 4, dMin, 8, dMax - dMin);
  ctx2d.setLineDash([]);

  // Directed single-lane tracks
  for (const [tk, pts] of Object.entries(geo.tracks)) {
    const isRet = tk.endsWith('_ret');
    ctx2d.strokeStyle = isRet ? 'rgba(194,65,12,0.55)' : 'rgba(30,41,59,0.6)';
    ctx2d.lineWidth = 1.4;
    ctx2d.beginPath();
    pts.forEach((p, idx) => {
      const [px, py] = worldTo2d(p[0], p[1], cw, ch);
      if (idx === 0) ctx2d.moveTo(px, py);
      else ctx2d.lineTo(px, py);
    });
    ctx2d.stroke();
  }

  // 4 U-lines + 80 STD heatmap boxes
  for (const ln of geo.lines) {
    const [lx, ly] = worldTo2d(ln.x, ln.z - ln.width / 2, cw, ch);
    ctx2d.fillStyle = '#f8fafc';
    ctx2d.strokeStyle = '#334155';
    ctx2d.lineWidth = 1.3;
    ctx2d.fillRect(lx, ly, ln.length * s, ln.width * s);
    ctx2d.strokeRect(lx, ly, ln.length * s, ln.width * s);
    ctx2d.fillStyle = '#0f172a';
    ctx2d.font = `700 ${Math.max(9.5, Math.min(12.5, s * 1.05))}px "Segoe UI", sans-serif`;
    ctx2d.textAlign = 'center';
    ctx2d.fillText(ln.unit, lx + (ln.length * s) / 2, ly + (ln.width * s) / 2 + 4);
  }
  for (const st of geo.stations) {
    const [px, py] = worldTo2d(st.x, st.z, cw, ch);
    ctx2d.fillStyle = st.tot_b >= 50 ? '#dc2626' : st.tot_b >= 25 ? '#f97316' : st.tot_b >= 10 ? '#eab308' : '#22c55e';
    ctx2d.fillRect(px - s * 0.65, py - s * 0.25, s * 1.3, s * 0.5);
  }

  // Vehicles with embedded SVG top-down sprites
  hitVehicles2d = [];
  const sc = DES_TRACES.scenarios[currentKey];
  for (const v of sc.vehicles) {
    if (!visibleFleets.has(v.fleet)) continue;
    const ev = evalMap[v.id];
    const [px, py] = worldTo2d(ev.x, ev.z, cw, ch);
    const rad = Math.max(7.5, s * 0.88);
    ctx2d.save();
    ctx2d.translate(px, py);
    ctx2d.fillStyle = STATE_COLORS[ev.stateIdx];
    ctx2d.strokeStyle = v.id === selectedVehicleId ? '#0f172a' : 'rgba(15,23,42,0.55)';
    ctx2d.lineWidth = v.id === selectedVehicleId ? 2.6 : 1.1;
    ctx2d.beginPath();
    ctx2d.arc(0, 0, rad, 0, Math.PI * 2);
    ctx2d.fill();
    ctx2d.stroke();
    const img = svgImages[v.fleet];
    if (img && img.complete && img.naturalWidth > 0) {
      ctx2d.rotate(-ev.yaw + Math.PI);
      const sz = rad * 1.45;
      ctx2d.drawImage(img, -sz / 2, -sz / 2, sz, sz);
    }
    ctx2d.restore();
    hitVehicles2d.push({ v, ev, px, py, rad });
  }

  // Compact heatmap key bottom-left inside 2D canvas
  ctx2d.fillStyle = 'rgba(255,255,255,0.92)';
  ctx2d.fillRect(8, ch - 46, 268, 18);
  ctx2d.font = '600 10px "Segoe UI", sans-serif';
  ctx2d.textAlign = 'left';
  ctx2d.fillStyle = '#0f172a';
  ctx2d.fillText('Tải STD (th/ngày):', 13, ch - 34);
  const bins = [['<10', '#22c55e'], ['10–25', '#eab308'], ['25–50', '#f97316'], ['≥50', '#dc2626']];
  let bx = 106;
  for (const [lbl, col] of bins) {
    ctx2d.fillStyle = col;
    ctx2d.fillRect(bx, ch - 41, 8, 8);
    ctx2d.fillStyle = '#334155';
    ctx2d.fillText(lbl, bx + 11, ch - 34);
    bx += lbl.length >= 5 ? 44 : 36;
  }
}

canvas2d.addEventListener('click', e => {
  const r = canvas2d.getBoundingClientRect();
  const mx = e.clientX - r.left, my = e.clientY - r.top;
  let best = null, bestD = 18;
  for (const h of hitVehicles2d) {
    const d = Math.hypot(h.px - mx, h.py - my);
    if (d < bestD) { bestD = d; best = h.v.id; }
  }
  if (best) { selectedVehicleId = best; renderFrame(); }
});

// ---------------------------------------------------------------------------
// Synchronized Interactive Gantt Chart
// ---------------------------------------------------------------------------
const canvasGantt = document.getElementById('canvas-gantt');
const ctxGantt = canvasGantt.getContext('2d');
const tipEl = document.getElementById('floating-tip');
const GANTT_LABEL_W = 68;
const GANTT_ROW_H = 14;
const GANTT_TOP_H = 20;
let ganttVehicles = [];
let ganttDragging = false;

function renderGantt() {
  const sc = DES_TRACES.scenarios[currentKey];
  ganttVehicles = sc.vehicles.filter(v => visibleFleets.has(v.fleet));
  const wrapW = Math.max(320, document.getElementById('gantt-scroll').clientWidth);
  const totalH = GANTT_TOP_H + Math.max(1, ganttVehicles.length) * GANTT_ROW_H + 6;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  if (canvasGantt.width !== Math.round(wrapW * dpr) || canvasGantt.height !== Math.round(totalH * dpr)) {
    canvasGantt.width = Math.round(wrapW * dpr);
    canvasGantt.height = Math.round(totalH * dpr);
    canvasGantt.style.height = totalH + 'px';
  }
  ctxGantt.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctxGantt.fillStyle = '#ffffff';
  ctxGantt.fillRect(0, 0, wrapW, totalH);

  const plotW = wrapW - GANTT_LABEL_W - 10;
  const hSec = Math.max(1, sc.horizon_s);

  // Header time ticks
  ctxGantt.fillStyle = '#f1f5f9';
  ctxGantt.fillRect(0, 0, wrapW, GANTT_TOP_H);
  ctxGantt.fillStyle = '#334155';
  ctxGantt.font = '600 10px ui-monospace, Consolas, monospace';
  const stepS = hSec <= 8000 ? 1000 : 3600;
  ctxGantt.textAlign = 'center';
  for (let ts = 0; ts <= hSec; ts += stepS) {
    const px = GANTT_LABEL_W + (ts / hSec) * plotW;
    ctxGantt.strokeStyle = '#cbd5e1';
    ctxGantt.beginPath(); ctxGantt.moveTo(px, GANTT_TOP_H - 4); ctxGantt.lineTo(px, totalH); ctxGantt.stroke();
    const lbl = stepS === 3600 ? `${ts / 3600}h` : `${ts}s`;
    ctxGantt.fillText(lbl, px, 13);
  }

  // Vehicle rows
  ganttVehicles.forEach((v, i) => {
    const y = GANTT_TOP_H + i * GANTT_ROW_H;
    ctxGantt.fillStyle = v.id === selectedVehicleId ? '#dbeafe' : (i % 2 === 0 ? '#f8fafc' : '#ffffff');
    ctxGantt.fillRect(0, y, wrapW, GANTT_ROW_H);
    ctxGantt.fillStyle = '#e2e8f0';
    ctxGantt.fillRect(GANTT_LABEL_W, y + 2, plotW, GANTT_ROW_H - 4);
    for (const seg of v.segs) {
      const sx = GANTT_LABEL_W + (seg[0] / hSec) * plotW;
      const sw = Math.max(1.0, ((seg[1] - seg[0]) / hSec) * plotW);
      ctxGantt.fillStyle = STATE_COLORS[seg[2]];
      ctxGantt.fillRect(sx, y + 2, sw, GANTT_ROW_H - 4);
    }
    ctxGantt.fillStyle = v.id === selectedVehicleId ? '#1d4ed8' : '#0f172a';
    ctxGantt.font = '600 9.5px ui-monospace, Consolas, monospace';
    ctxGantt.textAlign = 'left';
    ctxGantt.fillText(v.id, 6, y + 10.5);
  });

  // First stockout vertical dashed line
  if (sc.first_stop_s !== null) {
    const sx = GANTT_LABEL_W + (sc.first_stop_s / hSec) * plotW;
    ctxGantt.strokeStyle = '#dc2626';
    ctxGantt.lineWidth = 1.5;
    ctxGantt.setLineDash([3, 2]);
    ctxGantt.beginPath(); ctxGantt.moveTo(sx, 0); ctxGantt.lineTo(sx, totalH); ctxGantt.stroke();
    ctxGantt.setLineDash([]);
  }

  // Playhead
  const pxNow = GANTT_LABEL_W + (simTime / hSec) * plotW;
  ctxGantt.strokeStyle = '#0f172a';
  ctxGantt.lineWidth = 2;
  ctxGantt.beginPath(); ctxGantt.moveTo(pxNow, 0); ctxGantt.lineTo(pxNow, totalH); ctxGantt.stroke();
  document.getElementById('gantt-meta').textContent = `${ganttVehicles.length} xe hiển thị · chân trời ${sc.horizon_s.toFixed(0)} s`;
}

function scrubGanttFromEvent(e) {
  const sc = DES_TRACES.scenarios[currentKey];
  const r = canvasGantt.getBoundingClientRect();
  const plotW = Math.max(1, r.width - GANTT_LABEL_W - 10);
  const frac = Math.max(0, Math.min(1, (e.clientX - r.left - GANTT_LABEL_W) / plotW));
  simTime = frac * sc.horizon_s;
  const rowIdx = Math.floor((e.clientY - r.top - GANTT_TOP_H) / GANTT_ROW_H);
  if (rowIdx >= 0 && rowIdx < ganttVehicles.length) selectedVehicleId = ganttVehicles[rowIdx].id;
  renderFrame();
}

canvasGantt.addEventListener('pointerdown', e => {
  ganttDragging = true;
  canvasGantt.setPointerCapture(e.pointerId);
  scrubGanttFromEvent(e);
});
canvasGantt.addEventListener('pointermove', e => {
  if (ganttDragging) scrubGanttFromEvent(e);
  const sc = DES_TRACES.scenarios[currentKey];
  const r = canvasGantt.getBoundingClientRect();
  const rowIdx = Math.floor((e.clientY - r.top - GANTT_TOP_H) / GANTT_ROW_H);
  const plotW = Math.max(1, r.width - GANTT_LABEL_W - 10);
  const xIn = e.clientX - r.left - GANTT_LABEL_W;
  if (rowIdx < 0 || rowIdx >= ganttVehicles.length || xIn < 0 || xIn > plotW) {
    tipEl.hidden = true;
    return;
  }
  const v = ganttVehicles[rowIdx];
  const tHover = (xIn / plotW) * sc.horizon_s;
  const seg = findSegmentAt(v.segs, tHover);
  tipEl.hidden = false;
  tipEl.style.left = Math.min(window.innerWidth - 300, e.clientX + 12) + 'px';
  tipEl.style.top = Math.max(8, e.clientY - 68) + 'px';
  if (seg) {
    tipEl.innerHTML = `<strong>${escapeHtml(v.id)}</strong> · ${escapeHtml(STATES[seg[2]])}<br>${seg[0]}s → ${seg[1]}s (${(seg[1] - seg[0]).toFixed(1)}s)<br>Đầy: ${seg[4]} · Rỗng: ${seg[5]}<br>${escapeHtml(seg[6])}`;
  } else {
    tipEl.innerHTML = `<strong>${escapeHtml(v.id)}</strong> · Idle (${tHover.toFixed(0)}s)`;
  }
});
canvasGantt.addEventListener('pointerup', () => { ganttDragging = false; });
canvasGantt.addEventListener('pointerleave', () => { ganttDragging = false; tipEl.hidden = true; });

// ---------------------------------------------------------------------------
// Telemetry & FlexSim Utilization Donuts
// ---------------------------------------------------------------------------
function makeDonutSvg(pctMap, centerText) {
  const r = 33, cx = 43, cy = 43, circ = 2 * Math.PI * r;
  let offset = 0;
  let arcs = '';
  for (let i = 0; i < STATES.length; i++) {
    const val = Math.max(0, pctMap[STATES[i]] || 0);
    if (val <= 0.05) continue;
    const len = (val / 100) * circ;
    arcs += `<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="${STATE_COLORS[i]}" stroke-width="11" stroke-dasharray="${len.toFixed(2)} ${circ.toFixed(2)}" stroke-dashoffset="${(-offset).toFixed(2)}" transform="rotate(-90 ${cx} ${cy})"/>`;
    offset += len;
  }
  return `<svg viewBox="0 0 86 86" role="img" aria-label="Hiệu suất ${centerText}"><circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="#e2e8f0" stroke-width="11"/>${arcs}<text x="${cx}" y="${cy + 4}" text-anchor="middle" font-family="ui-monospace,Consolas,monospace" font-size="13" font-weight="700" fill="#0f172a">${centerText}</text></svg>`;
}

function updateTelemetry(evalMap) {
  const sc = DES_TRACES.scenarios[currentKey];
  const fc = sc.fleet_counts;
  const totalV = fc.ACR + fc.CTU + fc.AGV + fc.AMM;
  document.getElementById('kpi-total').textContent = `${totalV} xe`;
  document.getElementById('kpi-split').textContent = `${fc.ACR} ACR · ${fc.CTU} CTU · ${fc.AGV} AGV · ${fc.AMM} AMM`;

  const stopEl = document.getElementById('kpi-stop');
  if (sc.first_stop_s === null) {
    stopEl.innerHTML = '<span class="pill pill-ok">0 Line Stop</span>';
    document.getElementById('kpi-stop-sub').textContent = 'Không thiếu hàng trong ca 1';
  } else {
    stopEl.innerHTML = `<span class="pill pill-crit">${sc.first_stop_s.toFixed(0)} s</span>`;
    document.getElementById('kpi-stop-sub').textContent = sc.first_stop_info;
  }

  document.getElementById('kpi-door').textContent = `${sc.door_passages_h}/h`;
  document.getElementById('kpi-door-sub').textContent = `Đỉnh 1h: ${sc.door_peak_h} lượt/h`;
  document.getElementById('hud-door').textContent = `Cửa cuốn: ${sc.door_passages_h}/h (đỉnh ${sc.door_peak_h}/h)`;

  let activeNow = 0, blockedNow = 0;
  for (const v of sc.vehicles) {
    const st = evalMap[v.id].stateIdx;
    if (st !== 5) activeNow++;
    if (st === 2) blockedNow++;
  }
  document.getElementById('kpi-moving').textContent = `${activeNow} / ${totalV}`;
  document.getElementById('kpi-blocked-now').textContent = `Đang Blocked: ${blockedNow} xe`;
  document.getElementById('hud-activity').textContent = `${activeNow}/${totalV} xe hoạt động · ${blockedNow} Blocked`;

  const grid = document.getElementById('donut-grid');
  let html = '';
  for (const f of FLEETS) {
    const list = sc.vehicles.filter(v => v.fleet === f);
    if (!list.length) {
      html += `<div class="donut-card"><div class="donut-title">${f} (0)</div>${makeDonutSvg({ Idle: 100 }, '—')}<div class="donut-meta">N/A</div></div>`;
      continue;
    }
    const avgPct = {};
    for (const s of STATES) avgPct[s] = 0;
    if (!donutCumMode || simTime < 5) {
      for (const v of list) for (const s of STATES) avgPct[s] += v.pct[s] / list.length;
    } else {
      const denom = list.length * simTime;
      for (const v of list) {
        let act = 0;
        for (const seg of v.segs) {
          if (seg[0] >= simTime) break;
          const d = Math.min(simTime, seg[1]) - seg[0];
          avgPct[STATES[seg[2]]] += (d / denom) * 100;
          act += d;
        }
        avgPct.Idle += ((simTime - act) / denom) * 100;
      }
    }
    const util = 100 - avgPct.Idle;
    html += `<div class="donut-card"><div class="donut-title">${f} (${list.length})</div>${makeDonutSvg(avgPct, util.toFixed(1) + '%')}<div class="donut-meta">Blk ${avgPct.Blocked.toFixed(1)}% · Ld ${avgPct.LoadUnload.toFixed(1)}%</div></div>`;
  }
  grid.innerHTML = html;

  const insp = document.getElementById('inspector-box');
  const sv = sc.vehicles.find(v => v.id === selectedVehicleId);
  if (sv) {
    const ev = evalMap[sv.id];
    insp.innerHTML = `<strong>${escapeHtml(sv.id)}</strong> (${sv.fleet}) — <span class="swatch" style="display:inline-block;background:${STATE_COLORS[ev.stateIdx]}"></span> <b>${STATES[ev.stateIdx]}</b><br>Tọa độ: (${ev.x.toFixed(1)} m, ${ev.z.toFixed(1)} m) · Đầy: ${ev.full} · Rỗng: ${ev.empty}<br>Tác vụ: ${escapeHtml(ev.note)}<br>Cả ca: <b>${sv.util}%</b> (Blk ${sv.pct.Blocked}%, Chg ${sv.pct.Charging}%)`;
  }
}

// ---------------------------------------------------------------------------
// Render Frame & Playback Loop
// ---------------------------------------------------------------------------
function renderFrame() {
  const sc = DES_TRACES.scenarios[currentKey];
  simTime = Math.max(0, Math.min(sc.horizon_s, simTime));
  document.getElementById('time-scrubber').value = String(Math.round(simTime));
  document.getElementById('clock-readout').textContent = fmtClock(simTime);

  const evalMap = {};
  for (const v of sc.vehicles) evalMap[v.id] = evalVehicleAt(v, simTime);
  if (activeView === '3d') update3D(evalMap);
  else if (activeView === '2d') render2D(evalMap);
  updateTelemetry(evalMap);
  renderGantt();
}

function tick(nowMs) {
  const dt = Math.min(0.1, (nowMs - lastFrameMs) / 1000);
  lastFrameMs = nowMs;
  if (playing && activeView !== 'analytics') {
    const sc = DES_TRACES.scenarios[currentKey];
    simTime += dt * speed;
    if (simTime >= sc.horizon_s) {
      simTime = sc.horizon_s;
      playing = false;
      document.getElementById('btn-play').textContent = '▶ Chạy';
    }
    renderFrame();
  } else if (threeOk && activeView === '3d') {
    controls.update();
    renderer.render(scene, camera);
  }
  requestAnimationFrame(tick);
}

function resizeAll() {
  if (threeOk && view3d.clientWidth > 0 && view3d.clientHeight > 0) {
    camera.aspect = view3d.clientWidth / view3d.clientHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(view3d.clientWidth, view3d.clientHeight);
  }
  if (activeView === '2d' || activeView === '3d') renderGantt();
}
window.addEventListener('resize', () => { resizeAll(); renderFrame(); });

// Scenario loading
const selEl = document.getElementById('scenario-select');
for (const k of SCENARIO_KEYS) {
  const opt = document.createElement('option');
  opt.value = k;
  opt.textContent = DES_TRACES.scenarios[k].label;
  selEl.appendChild(opt);
}
selEl.value = currentKey;

function loadScenario(key) {
  currentKey = key;
  const sc = DES_TRACES.scenarios[key];
  simTime = sc.first_stop_s !== null ? Math.min(sc.horizon_s, Math.max(0, sc.first_stop_s - 400)) : 900;
  selectedVehicleId = sc.vehicles[0] ? sc.vehicles[0].id : null;
  const scrub = document.getElementById('time-scrubber');
  scrub.max = String(Math.round(sc.horizon_s));
  const jumpBtn = document.getElementById('btn-jump-stop');
  const marker = document.getElementById('stop-marker');
  if (sc.first_stop_s !== null) {
    jumpBtn.disabled = false;
    marker.hidden = false;
    marker.style.left = `${(sc.first_stop_s / sc.horizon_s) * 100}%`;
  } else {
    jumpBtn.disabled = true;
    marker.hidden = true;
  }
  rebuild3DVehicles();
  renderFrame();
}

selEl.addEventListener('change', e => loadScenario(e.target.value));
document.getElementById('btn-play').addEventListener('click', () => {
  playing = !playing;
  const sc = DES_TRACES.scenarios[currentKey];
  if (playing && simTime >= sc.horizon_s - 1) simTime = 0;
  document.getElementById('btn-play').textContent = playing ? '⏸ Tạm dừng' : '▶ Chạy';
});
document.getElementById('btn-reset').addEventListener('click', () => { simTime = 0; renderFrame(); });
document.getElementById('btn-jump-stop').addEventListener('click', () => {
  const sc = DES_TRACES.scenarios[currentKey];
  if (sc.first_stop_s !== null) { simTime = sc.first_stop_s; playing = false; document.getElementById('btn-play').textContent = '▶ Chạy'; renderFrame(); }
});
document.getElementById('time-scrubber').addEventListener('input', e => { simTime = Number(e.target.value); renderFrame(); });
document.querySelectorAll('[data-speed]').forEach(btn => {
  btn.addEventListener('click', () => {
    speed = Number(btn.dataset.speed);
    document.querySelectorAll('[data-speed]').forEach(b => b.setAttribute('aria-pressed', b === btn ? 'true' : 'false'));
  });
});
document.querySelectorAll('[data-cam]').forEach(btn => {
  btn.addEventListener('click', () => {
    setCameraPreset(btn.dataset.cam);
    document.querySelectorAll('[data-cam]').forEach(b => b.setAttribute('aria-pressed', b === btn ? 'true' : 'false'));
  });
});
document.querySelectorAll('[data-fleet]').forEach(btn => {
  btn.addEventListener('click', () => {
    const f = btn.dataset.fleet;
    if (visibleFleets.has(f) && visibleFleets.size > 1) visibleFleets.delete(f);
    else visibleFleets.add(f);
    btn.setAttribute('aria-pressed', visibleFleets.has(f) ? 'true' : 'false');
    renderFrame();
  });
});
document.getElementById('btn-donut-mode').addEventListener('click', e => {
  donutCumMode = !donutCumMode;
  e.target.setAttribute('aria-pressed', donutCumMode ? 'true' : 'false');
  e.target.textContent = donutCumMode ? 'Đến t' : 'Cả ca';
  renderFrame();
});
window.addEventListener('keydown', e => {
  if (e.code === 'Space' && !['INPUT', 'SELECT', 'BUTTON'].includes(document.activeElement.tagName) && activeView !== 'analytics') {
    e.preventDefault();
    document.getElementById('btn-play').click();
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
  return `<span class="bar-mini" title="Loaded ${stObj.LoadedTravel}% | Empty ${stObj.EmptyTravel}% | Blk ${stObj.Blocked}% | Load ${stObj.LoadUnload}% | Chg ${stObj.Charging}%">${inner}</span>`;
}

function stopBadge(st) {
  if (st.seeds_with_stop === 0) return '<span class="pill pill-ok">0 (0/5)</span>';
  const cls = st.mean_total <= 5 ? 'pill-warn' : 'pill-crit';
  return `<span class="pill ${cls}">${st.mean_total} (${st.seeds_with_stop}/${st.n_seeds})</span>`;
}

function buildScenarioTable(id, caption, rows, focusFleet, highlightKey = null) {
  const trs = rows.map(r => {
    const fl = r.fleet;
    const u = r.util_pct;
    const recCls = (highlightKey && r.key === highlightKey) ? ' class="row-rec"' : '';
    return `<tr${recCls}>
      <th>${escapeHtml(r.label)}</th>
      <td>${fl.ACR} / ${fl.CTU} / ${fl.AGV} / ${fl.AMM}</td>
      <td>${u.ACR}%</td>
      <td>${u.CTU}%</td>
      <td>${u.AGV}%</td>
      <td>${u.AMM}%</td>
      <td>${miniStackBar(r.states_pct[focusFleet])} ${r.states_pct[focusFleet].Blocked.toFixed(1)}%</td>
      <td>${r.avg_batch.AGV.toFixed(2)}</td>
      <td>${r.avg_batch.AMM.toFixed(2)}</td>
      <td>${r.lead_time_s.CTU_p95.toFixed(0)} s</td>
      <td>${r.doorway.passages_per_h}/h (pk ${r.doorway.peak_passages_per_h.toFixed(0)})</td>
      <td>${stopBadge(r.stops)}</td>
    </tr>`;
  }).join('');
  return `<div tabindex="0" role="region" aria-labelledby="${id}-cap" class="table-wrapper">
    <table>
      <caption id="${id}-cap">${escapeHtml(caption)}</caption>
      <thead><tr>
        <th>Kịch bản</th><th>(ACR/CTU/AGV/AMM)</th><th>ACR %</th><th>CTU %</th><th>AGV %</th><th>AMM %</th>
        <th>Phân bố ${focusFleet} (Blk)</th><th>avgB AGV</th><th>avgB AMM</th><th>CTU p95 LT</th><th>Cửa cuốn</th><th>Line Stop (5 seeds)</th>
      </tr></thead>
      <tbody>${trs}</tbody>
    </table>
  </div>`;
}

function populateAnalytics() {
  const d = DES_REPORT.excel_diff;
  document.getElementById('card-diff').innerHTML = `
    <h2>1. Kết quả đối chiếu 2 bản Excel nguồn (2026-12-03 vs 2026-12-09 10:55) — Đóng điểm mở #5</h2>
    <div class="diff-banner">${escapeHtml(d.conclusion || d.reason)}</div>
    <div class="meta-row">
      <span>Bản gốc 2026-12-03: ${escapeHtml(d.old_file || '—')} (${(d.old_bytes || 0).toLocaleString('en-US')} B · SHA-256 ${escapeHtml(d.old_sha256_16 || '—')})</span>
      <span>Bản GitHub 2026-12-09: ${escapeHtml(d.new_file || '—')} (${(d.new_bytes || 0).toLocaleString('en-US')} B · SHA-256 ${escapeHtml(d.new_sha256_16 || '—')})</span>
      <span>Diff công thức: ${d.formula_diff_count ?? '—'} ô · Diff giá trị: ${d.value_diff_count ?? '—'} ô · Zip XML diffs: ${d.zip_member_diffs ?? '—'}</span>
    </div>`;

  const cRows = DES_REPORT.calibration_fuser23.map(c => {
    const ref = c.flexsim_reference;
    const refTxt = ref.first_stop_s
      ? `Stop ${ref.first_stop_s}s · CTU ${ref.ctu_util_pct}% · ACR ${ref.acr_util_pct}%`
      : `0 stop · Log ${ref.trips_5d_log} chuyến · CTU ${ref.ctu_util_range_pct.join('–')}% · ACR ${ref.acr_util_range_pct.join('–')}%`;
    const equivTxt = c.ctu.flexsim_equiv_total_pct !== undefined
      ? `CTU ${c.ctu.flexsim_equiv_total_pct}% (homeBlk ${c.ctu.serial_home_cp_blocked_est_pct}%) · ACR ${c.acr.flexsim_equiv_total_pct}%`
      : '—';
    return `<tr>
      <th>${escapeHtml(c.label)}</th>
      <td>${c.n_acr} ACR / ${c.n_ctu} CTU</td>
      <td>${c.first_stop_s !== null ? c.first_stop_s + ' s (' + escapeHtml(c.first_stop_part) + ')' : '0 stop'}</td>
      <td>${c.trips_completed_5d} (${c.trips_per_shift}/ca)</td>
      <td>CTU ${c.ctu.active_util_pct}% · ACR ${c.acr.active_util_pct}%</td>
      <td>${equivTxt}</td>
      <td>${escapeHtml(refTxt)}</td>
    </tr>`;
  }).join('');
  document.getElementById('card-calibration').innerHTML = `
    <h2>2. Đối chuẩn với FlexSim 2025 (23 mã FUSER · Takt 115 s · Trigger = 8 · 381.600 s lịch 5 ngày = 136.850 s ca làm việc)</h2>
    <p class="lead">Tách minh bạch giữa hiệu suất hoạt động thực (chạy + thao tác + sạc) và phần <i>Blocked Before Home Point</i> phát sinh khi nhiều xe xếp hàng nối đuôi trên 1 ControlPoint không nhánh tránh (như ảnh <code>image6.png</code> của <code>Ảnh FlexSim.xlsx</code>).</p>
    <div tabindex="0" role="region" aria-labelledby="cal-cap" class="table-wrapper">
      <table>
        <caption id="cal-cap">So sánh mô hình DES v3.0 vs ảnh chụp FlexSim 2025</caption>
        <thead><tr><th>Kịch bản</th><th>Đội xe</th><th>Dừng line đầu tiên</th><th>Chuyến 5 ngày</th><th>Active thực DES</th><th>Tương đương + Home-queue</th><th>Mốc FlexSim 2025</th></tr></thead>
        <tbody>${cRows}</tbody>
      </table>
    </div>`;

  document.getElementById('card-packages').innerHTML = `
    <h2>3. Tổng hợp gói cấu hình 4 Line AMS liên hoàn (488 mã · 1.095,07 thùng/ca · luật khóa 2026-12-10)</h2>
    <p class="lead">Toàn bộ các gói bên dưới bắt buộc: <b>ACR 1–1</b>, <b>CTU 1–1</b> đổi đồng thời &amp; sạc 30 s, <b>AGV ≤ 3 thùng KHÁC công đoạn</b> + cắt cứng 300 s + tách điểm dừng trả vỏ <b>Under Table</b>, <b>AMM ≤ 6 Cellcon</b> (khay dưới tắt) + thu trước cấp sau 60/60/60 s + cộng tải phụ <code>HAN-CON</code>. Hàng xanh là gói khuyến nghị thực tế.</p>
    ${buildScenarioTable('pkg-tbl', 'So sánh các gói triển khai đầu-cuối (kèm CAPEX AGV tại $8.857/xe)', DES_REPORT.packages, 'CTU', '4line_recommended')}`;

  const g = DES_REPORT.grids;
  const sn = DES_REPORT.sensitivity;
  const subDefs = [
    ['stab-grids', 'spanel-grids',
      buildScenarioTable('g-acr', 'Quét lưới ACR (Outbound + HAN-CON, 0 Inbound)', g.acr, 'ACR')
      + '<br>' + buildScenarioTable('g-ctu', 'Quét lưới CTU (1–1, tốc độ đo thẳng 0,500 / cua 0,164 m/s, sạc 30 s, A=100%)', g.ctu, 'CTU')
      + '<br>' + buildScenarioTable('g-agv', 'Quét lưới AGV (≤3 thùng khác công đoạn, cắt cứng 300 s, trả vỏ Under Table, XYZ 30 s)', g.agv, 'AGV')
      + '<br>' + buildScenarioTable('g-amm', 'Quét lưới AMM (≤6 Cellcon khay trên, 60/60/60 s + kho 60 s/hộp)', g.amm, 'AMM')],
    ['stab-q1', 'spanel-q1', buildScenarioTable('s-q1', 'Điểm mở #1: Ảnh hưởng sản lượng nhập kho Inbound & chia Block 2/3 lên ACR', sn.q1_inbound, 'ACR')],
    ['stab-q2', 'spanel-q2', buildScenarioTable('s-q2', 'Điểm mở #2: Băng tải 97 s (1 chiều) vs 194 s (97+97 s) & tải phụ HAN-CON', sn.q2_conveyor, 'CTU')],
    ['stab-q3', 'spanel-q3', buildScenarioTable('s-q3', 'Điểm mở #3: Phân rã từng luật AGV (khác công đoạn, Under Table, cắt 300 s, dwell X-Y-Z, bãi AGV A −80 m)', sn.q3_agv, 'AGV')],
    ['stab-q4', 'spanel-q4', buildScenarioTable('s-q4', 'Điểm mở #4: Độ sẵn sàng CTU (100% → 85% và mức chạy thử 27,3%) & sạc RFID (10 / 20 / 30 s)', sn.q4_ctu_availability, 'CTU')],
    ['stab-amm', 'spanel-amm', buildScenarioTable('s-amm', 'Độ nhạy AMM (cũ 40 s vs KDC 60/60/60 s, max 6 vs 5 chừa slot đổi, mở nắp 1×/chuyến vs mỗi trạm)', sn.amm_details, 'AMM')],
  ];
  const spWrap = document.getElementById('sens-panels');
  spWrap.innerHTML = subDefs.map(([tid, pid, content], i) =>
    `<div class="sub-panel" role="tabpanel" id="${pid}" aria-labelledby="${tid}"${i === 0 ? '' : ' hidden="until-found"'}><div class="sub-panel-inner">${content}</div></div>`
  ).join('');
  const actSub = wireTablist(document.getElementById('sens-tablist'), tid => {
    for (const [t, p] of subDefs) {
      const el = document.getElementById(p);
      if (t === tid) el.removeAttribute('hidden');
      else el.setAttribute('hidden', 'until-found');
    }
  });
  for (const [tid, pid] of subDefs) {
    document.getElementById(pid).addEventListener('beforematch', () => actSub(document.getElementById(tid), false));
  }
}

init3D();
populateAnalytics();
loadScenario(currentKey);
requestAnimationFrame(tick);
</script>
</body>
</html>
"""


def build_replay() -> Path:
    if not REPORT_PATH.exists() or not TRACES_PATH.exists():
        raise FileNotFoundError("Run mo-phong-des/des_engine.py first to generate des_report.json and des_traces.json.")

    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    traces = json.loads(TRACES_PATH.read_text(encoding="utf-8"))
    glbs, svgs, three_js, orbit_js = _load_assets()

    html = (
        HTML_TEMPLATE
        .replace("__THREE_JS__", three_js)
        .replace("__ORBIT_JS__", orbit_js)
        .replace("__REPORT_JSON__", _safe_json(report))
        .replace("__TRACES_JSON__", _safe_json(traces))
        .replace("__GLB_JSON__", _safe_json(glbs))
        .replace("__SVG_JSON__", _safe_json(svgs))
    )
    # Strip any stray external URLs inside vendored JS header comments only if needed; check our own markup separately
    OUT_HTML.write_text(html, encoding="utf-8")
    # Quick sanity count of embedded GLB/SVG keys
    assert all(re.search(re.escape(f'"{k}"'), html) for k in GLB_FILES)
    assert all(re.search(re.escape(f'"{k}"'), html) for k in SVG_FILES)
    return OUT_HTML


if __name__ == "__main__":
    out = build_replay()
    print(f"Built {out} ({out.stat().st_size:,} bytes)")
