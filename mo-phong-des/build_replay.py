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
<title>Mô phỏng cấp linh kiện 4 line AMS (3D, 2D và Bảng số liệu)</title>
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
  --font-sans: "Segoe UI", "Yu Gothic UI", "Meiryo", system-ui, -apple-system, sans-serif;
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
  gap: 3px 5px;
  font-size: 10.5px;
}
.legend-item {
  display: flex;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
  padding: 3px 5px;
  border-radius: 5px;
  border: 1px solid var(--border-soft);
  background: var(--surface-alt);
  cursor: pointer;
  user-select: none;
  transition: background 0.12s, border-color 0.12s, opacity 0.12s;
}
.legend-item:hover { border-color: var(--accent); }
.legend-item input[type="checkbox"] {
  margin: 0;
  inline-size: 12px;
  block-size: 12px;
  accent-color: var(--accent);
  cursor: pointer;
  flex: none;
}
.legend-item.is-selected {
  background: var(--accent-soft);
  border-color: var(--accent);
  font-weight: 700;
}
.legend-item.is-dimmed { opacity: 0.45; }
.swatch {
  inline-size: 10px;
  block-size: 10px;
  border-radius: 2px;
  flex: none;
  border: 1px solid rgba(15, 23, 42, 0.2);
}

.blk-box {
  background: var(--surface-alt);
  border: 1px solid var(--border-soft);
  border-radius: 6px;
  padding: 6px 7px;
  font-size: 10.2px;
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.blk-box.is-focus {
  border-color: #2563eb;
  background: #eff6ff;
}
.blk-fleet-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 4px;
}
.blk-fleet-chip {
  background: #ffffff;
  border: 1px solid var(--border-soft);
  border-radius: 4px;
  padding: 3px 5px;
  line-height: 1.28;
  font-variant-numeric: tabular-nums;
}
.blk-fleet-chip strong { font-size: 10.6px; color: var(--ink); }
.blk-fleet-sub { font-size: 9.2px; color: var(--muted); }
.blk-seg-hdr {
  font-size: 10px;
  font-weight: 700;
  color: var(--muted);
  margin-block-start: 2px;
}
.blk-seg-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.blk-seg-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 40px 52px;
  align-items: center;
  gap: 5px;
  font-variant-numeric: tabular-nums;
}
.blk-seg-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--ink);
}
.blk-bar-wrap {
  display: block;
  block-size: 6px;
  background: #e2e8f0;
  border-radius: 3px;
  overflow: hidden;
}
.blk-bar-fill {
  display: block;
  block-size: 100%;
  background: #2563eb;
  border-radius: 3px;
}
.blk-seg-val {
  text-align: end;
  font-family: var(--font-mono);
  font-size: 9.5px;
  color: var(--muted);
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
  padding: 6px 6px;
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
  padding: 5px 6px;
  border-block-end: 1px solid var(--border-soft);
  white-space: normal;
  max-inline-size: 270px;
}
tbody td {
  text-align: end;
  padding: 5px 6px;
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
  inline-size: 58px;
  block-size: 10px;
  border-radius: 2px;
  overflow: hidden;
  border: 1px solid rgba(15, 23, 42, 0.15);
  vertical-align: middle;
}
.table-note {
  margin: 6px 0 0;
  font-size: 11.5px;
  color: var(--muted);
}
.cal-table th, .cal-table td {
  white-space: normal;
  font-family: var(--font-sans);
  font-size: 12px;
  vertical-align: top;
}
.cal-table td { text-align: start; }
details.tech-details summary {
  cursor: pointer;
  font-size: 13px;
  font-weight: 700;
  color: var(--ink);
  list-style: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
details.tech-details summary::-webkit-details-marker { display: none; }
details.tech-details summary .toggle-hint {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--accent);
}
details.tech-details[open] summary { margin-block-end: 10px; }
.stage-tip {
  font-size: 11px;
  color: var(--muted);
  margin-inline-start: auto;
}
.guide-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.guide-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 14px 16px;
}
.guide-card.full { grid-column: 1 / -1; }
.guide-card h2 {
  margin: 0 0 8px;
  font-size: 14px;
  color: var(--ink);
  border-block-end: 1px solid var(--border-soft);
  padding-block-end: 6px;
}
.guide-steps {
  margin: 0;
  padding-inline-start: 20px;
  display: flex;
  flex-direction: column;
  gap: 7px;
  font-size: 12.5px;
  line-height: 1.5;
}
.guide-list {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 7px;
  font-size: 12.5px;
  line-height: 1.48;
}
.guide-list li {
  display: flex;
  align-items: baseline;
  gap: 8px;
}
.guide-key {
  flex: none;
  display: inline-block;
  background: var(--surface-alt);
  border: 1px solid var(--border);
  border-radius: 4px;
  padding: 1px 6px;
  font-size: 11px;
  font-weight: 600;
  color: var(--ink);
  white-space: nowrap;
}
.guide-table {
  inline-size: 100%;
  border-collapse: collapse;
  font-size: 12px;
}
.guide-table th, .guide-table td {
  position: static;
  text-align: start;
  white-space: normal;
  font-family: var(--font-sans);
  padding: 6px 8px;
  border-block-end: 1px solid var(--border-soft);
  vertical-align: top;
}
.guide-table th {
  background: var(--surface-alt);
  font-weight: 700;
  inline-size: 28%;
}
@media (max-width: 860px) {
  .guide-grid { grid-template-columns: minmax(0, 1fr); }
}

.lang-switch {
  display: inline-flex;
  gap: 2px;
  background: var(--surface-alt);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 2px;
  flex: none;
}
.lang-switch .chip-btn {
  border: 0;
  background: transparent;
  padding: 4px 8px;
  font-size: 11px;
}
.lang-switch .chip-btn[aria-pressed="true"] {
  background: var(--ink);
  color: #ffffff;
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
    <h1 id="brand-title">Mô phỏng 4 line AMS</h1>
    <span id="brand-sub">Chạy ngoại tuyến: 4 loại xe và 80 giá STD</span>
  </div>
  <div class="scenario-picker">
    <label for="scenario-select" id="lbl-scenario">Phương án:</label>
    <select id="scenario-select"></select>
  </div>
  <div class="tablist" role="tablist" aria-label="Chế độ xem" id="main-tablist">
    <button type="button" role="tab" id="tab-3d" aria-selected="true" tabindex="0">Xem 3D</button>
    <button type="button" role="tab" id="tab-2d" aria-selected="false" tabindex="-1">Sơ đồ 2D</button>
    <button type="button" role="tab" id="tab-analytics" aria-selected="false" tabindex="-1">Bảng số liệu</button>
    <button type="button" role="tab" id="tab-guide" aria-selected="false" tabindex="-1">Hướng dẫn dùng</button>
  </div>
  <div class="lang-switch" role="group" aria-label="Ngôn ngữ / 言語">
    <button type="button" class="chip-btn" id="btn-lang-vi" data-lang="vi" aria-pressed="true">VI</button>
    <button type="button" class="chip-btn" id="btn-lang-ja" data-lang="ja" aria-pressed="false">日本語</button>
  </div>
</header>

<main class="main-grid">
  <section class="main-panel" role="tabpanel" id="panel-sim" aria-labelledby="tab-3d">
    <div class="panel-inner-sim">
      <div class="sim-workspace">
        <div class="stage-card" id="stage-card">
          <div id="view-3d" aria-label="Khung nhìn mô phỏng 3D"></div>
          <div id="view-2d" class="stage-hidden" aria-label="Sơ đồ 2D nhìn từ trên xuống">
            <canvas id="canvas-2d"></canvas>
          </div>
          <div class="webgl-fallback" id="webgl-fallback" hidden>
            <strong id="fb-title">Trình duyệt này chưa bật đồ họa 3D.</strong>
            <span id="fb-desc">Bấm nút bên dưới để chuyển sang <b>Sơ đồ 2D</b>. Mọi xe, màu tải 80 giá STD và lịch trình vẫn hiển thị đầy đủ.</span>
            <button type="button" class="play-btn" id="btn-switch-2d">Mở Sơ đồ 2D</button>
          </div>
          <div class="hud-top">
            <div class="hud-group" id="cam-presets" aria-label="Chọn góc nhìn 3D">
              <button type="button" class="chip-btn" data-cam="overview" aria-pressed="true">Toàn xưởng</button>
              <button type="button" class="chip-btn" data-cam="warehouse" aria-pressed="false">Kho và cửa cuốn</button>
              <button type="button" class="chip-btn" data-cam="upper" aria-pressed="false">FUSER và CONV</button>
              <button type="button" class="chip-btn" data-cam="lower" aria-pressed="false">DLP và IMAGE</button>
              <button type="button" class="chip-btn" data-cam="hanc" aria-pressed="false">Kệ HAN-C</button>
            </div>
            <div class="hud-group hud-group-right" id="fleet-filters" aria-label="Ẩn hoặc hiện từng loại xe">
              <button type="button" class="chip-btn" data-fleet="ACR" aria-pressed="true" title="Bấm để ẩn hoặc hiện xe ACR">ACR</button>
              <button type="button" class="chip-btn" data-fleet="CTU" aria-pressed="true" title="Bấm để ẩn hoặc hiện xe CTU">CTU</button>
              <button type="button" class="chip-btn" data-fleet="AGV" aria-pressed="true" title="Bấm để ẩn hoặc hiện xe AGV">AGV</button>
              <button type="button" class="chip-btn" data-fleet="AMM" aria-pressed="true" title="Bấm để ẩn hoặc hiện xe AMM">AMM</button>
            </div>
          </div>
          <div class="hud-bottom">
            <span class="hud-badge" id="hud-activity">Đang mở mô hình 3D...</span>
            <span class="hud-badge" id="hud-door">Cửa cuốn: đang tính...</span>
          </div>
        </div>

        <aside class="side-panel" aria-label="Thông số xe và tình trạng line">
          <div class="kpi-strip">
            <div class="kpi-box">
              <div class="kpi-label" id="lbl-kpi-total">Tổng số xe</div>
              <div class="kpi-val" id="kpi-total">-</div>
              <div class="kpi-sub" id="kpi-split">-</div>
            </div>
            <div class="kpi-box">
              <div class="kpi-label" id="lbl-kpi-stop">Tình trạng line (ca 1)</div>
              <div class="kpi-val" id="kpi-stop">-</div>
              <div class="kpi-sub" id="kpi-stop-sub">-</div>
            </div>
            <div class="kpi-box">
              <div class="kpi-label" id="lbl-kpi-door">Qua cửa cuốn (2 chiều)</div>
              <div class="kpi-val" id="kpi-door">-</div>
              <div class="kpi-sub" id="kpi-door-sub">-</div>
            </div>
            <div class="kpi-box">
              <div class="kpi-label" id="lbl-kpi-moving">Xe đang chạy lúc này</div>
              <div class="kpi-val" id="kpi-moving">-</div>
              <div class="kpi-sub" id="kpi-blocked-now">-</div>
            </div>
          </div>

          <div class="section-hdr">
            <h2 id="hdr-util">Tỷ lệ xe hoạt động</h2>
            <button type="button" class="chip-btn" id="btn-donut-mode" aria-pressed="false" title="Đổi giữa trung bình cả ca và tính từ đầu ca đến giờ hiện tại">Cả ca</button>
          </div>
          <div class="donut-grid" id="donut-grid"></div>

          <div class="section-hdr">
            <h2 id="hdr-legend">Ý nghĩa màu sắc (tích để lọc)</h2>
            <button type="button" class="chip-btn" id="btn-state-all" hidden>Hiện tất cả</button>
          </div>
          <div class="legend-grid" id="legend-grid">
            <label class="legend-item" data-state-idx="0"><input type="checkbox" data-state-idx="0"><span class="swatch" style="background:var(--st-loaded)"></span><span>Đang chở hàng</span></label>
            <label class="legend-item" data-state-idx="1"><input type="checkbox" data-state-idx="1"><span class="swatch" style="background:var(--st-empty)"></span><span>Chạy không tải</span></label>
            <label class="legend-item" data-state-idx="2"><input type="checkbox" data-state-idx="2"><span class="swatch" style="background:var(--st-blocked)"></span><span>Chờ đường / kẹt</span></label>
            <label class="legend-item" data-state-idx="3"><input type="checkbox" data-state-idx="3"><span class="swatch" style="background:var(--st-load)"></span><span>Lấy / giao thùng</span></label>
            <label class="legend-item" data-state-idx="4"><input type="checkbox" data-state-idx="4"><span class="swatch" style="background:var(--st-charge)"></span><span>Đang sạc (20 s)</span></label>
            <label class="legend-item" data-state-idx="5"><input type="checkbox" data-state-idx="5"><span class="swatch" style="background:var(--st-idle)"></span><span>Nghỉ tại bãi</span></label>
          </div>

          <div class="section-hdr"><h2 id="hdr-blocking">Chi tiết chờ đường / kẹt (ca 1)</h2></div>
          <div class="blk-box" id="blocking-box"></div>

          <div class="section-hdr"><h2 id="hdr-inspector">Xe đang chọn</h2></div>
          <div class="inspector-box" id="inspector-box">
            Bấm vào 1 xe trên Sơ đồ 2D hoặc 1 dòng trên lịch trình bên dưới để xem xe đang làm gì.
          </div>
        </aside>
      </div>

      <div class="playback-bar" role="region" aria-label="Điều khiển chạy mô phỏng">
        <button type="button" class="play-btn" id="btn-play" title="Bấm phím Space để chạy hoặc tạm dừng">Chạy</button>
        <button type="button" class="play-btn secondary" id="btn-reset">Về đầu ca</button>
        <button type="button" class="play-btn danger" id="btn-jump-stop" disabled title="Chỉ bật ở phương án có xảy ra dừng line">Đến lúc dừng line</button>
        <div class="speed-group" aria-label="Tốc độ tua">
          <button type="button" class="chip-btn" data-speed="1" aria-pressed="false">1x</button>
          <button type="button" class="chip-btn" data-speed="10" aria-pressed="false">10x</button>
          <button type="button" class="chip-btn" data-speed="30" aria-pressed="true">30x</button>
          <button type="button" class="chip-btn" data-speed="60" aria-pressed="false">60x</button>
          <button type="button" class="chip-btn" data-speed="180" aria-pressed="false">180x</button>
          <button type="button" class="chip-btn" data-speed="600" aria-pressed="false">600x</button>
        </div>
        <div class="scrubber-wrap">
          <input type="range" id="time-scrubber" min="0" max="27370" step="1" value="0" aria-label="Thanh kéo chọn giờ trong ca">
          <div class="stop-marker" id="stop-marker" hidden></div>
        </div>
        <div class="clock-readout" id="clock-readout">07:45:00 [0.0 s]</div>
      </div>

      <section class="gantt-card" aria-label="Lịch trình hoạt động từng xe trong ca 1">
        <div class="section-hdr">
          <h2 id="hdr-gantt">Lịch trình từng xe trong ca 1 (bấm hoặc kéo để tua giờ, rê chuột xem chi tiết)</h2>
          <span class="stage-tip" id="stage-tip">3D: kéo trái xoay, kéo phải dịch, cuộn chuột phóng to.</span>
          <span class="mono-note" id="gantt-meta">-</span>
        </div>
        <div class="gantt-scroll" id="gantt-scroll">
          <canvas id="canvas-gantt"></canvas>
        </div>
      </section>
    </div>
  </section>

  <section class="main-panel" role="tabpanel" id="panel-analytics" aria-labelledby="tab-analytics" hidden="until-found">
    <div class="analytics-inner">
      <div class="card" id="card-packages"></div>
      <div class="card">
        <h2 id="hdr-sens">2. Thử thay đổi từng điều kiện để xem số xe đổi ra sao</h2>
        <p class="lead" id="lead-sens">Chọn từng thẻ bên dưới. Mỗi dòng là kết quả máy chạy thử 5 lượt độc lập (mỗi lượt 5 ca liên tiếp = 136.850 giây) cho cả 4 line đi chung 1 cửa cuốn.</p>
        <div class="tablist" role="tablist" aria-label="Chọn nhóm điều kiện so sánh" id="sens-tablist">
          <button type="button" role="tab" id="stab-grids" aria-selected="true" tabindex="0">Tăng giảm từng loại xe</button>
          <button type="button" role="tab" id="stab-q1" aria-selected="false" tabindex="-1">Nhập kho ACR</button>
          <button type="button" role="tab" id="stab-q2" aria-selected="false" tabindex="-1">Băng tải 97 s hay 194 s</button>
          <button type="button" role="tab" id="stab-q3" aria-selected="false" tabindex="-1">Cách gom AGV và bãi đỗ</button>
          <button type="button" role="tab" id="stab-q4" aria-selected="false" tabindex="-1">Tỷ lệ lỗi và sạc CTU</button>
          <button type="button" role="tab" id="stab-amm" aria-selected="false" tabindex="-1">Thao tác tay gắp AMM</button>
        </div>
        <div class="sub-panels" id="sens-panels"></div>
      </div>
      <div class="card" id="card-calibration"></div>
      <div class="card" id="card-diff"></div>
    </div>
  </section>

  <section class="main-panel" role="tabpanel" id="panel-guide" aria-labelledby="tab-guide" hidden="until-found">
    <div class="analytics-inner" id="guide-inner"></div>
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

let currentLang = 'vi';
try {
  const savedLang = localStorage.getItem('ams_replay_lang');
  if (savedLang === 'vi' || savedLang === 'ja') currentLang = savedLang;
} catch (_err) {
  currentLang = 'vi';
}
let activeSubTabId = 'stab-grids';
let sensTabWired = false;

const UI_TEXT = {
  vi: {
    docTitle: 'Mô phỏng cấp linh kiện 4 line AMS (3D, 2D và Bảng số liệu)',
    brandTitle: 'Mô phỏng 4 line AMS',
    brandSub: 'Chạy ngoại tuyến: 4 loại xe và 80 giá STD',
    lblScenario: 'Phương án:',
    tab3d: 'Xem 3D',
    tab2d: 'Sơ đồ 2D',
    tabAnalytics: 'Bảng số liệu',
    tabGuide: 'Hướng dẫn dùng',
    fbTitle: 'Trình duyệt này chưa bật đồ họa 3D.',
    fbDesc: 'Bấm nút bên dưới để chuyển sang <b>Sơ đồ 2D</b>. Mọi xe, màu tải 80 giá STD và lịch trình vẫn hiển thị đầy đủ.',
    btnSwitch2d: 'Mở Sơ đồ 2D',
    cams: { overview: 'Toàn xưởng', warehouse: 'Kho và cửa cuốn', upper: 'FUSER và CONV', lower: 'DLP và IMAGE', hanc: 'Kệ HAN-C' },
    fleetTitle: f => `Bấm để ẩn hoặc hiện xe ${f}`,
    door3d: 'CỬA CUỐN CHUNG (4.8m)',
    webglErrHud: 'Không mở được 3D, hãy chuyển sang Sơ đồ 2D',
    lblKpiTotal: 'Tổng số xe',
    lblKpiStop: 'Tình trạng line (ca 1)',
    lblKpiDoor: 'Qua cửa cuốn (2 chiều)',
    lblKpiMoving: 'Xe đang chạy lúc này',
    hdrUtil: 'Tỷ lệ xe hoạt động',
    donutAll: 'Cả ca',
    donutCum: 'Từ đầu ca',
    donutTitle: 'Đổi giữa trung bình cả ca và tính từ đầu ca đến giờ hiện tại',
    hdrLegend: 'Ý nghĩa màu sắc (tích để lọc)',
    btnStateAll: 'Hiện tất cả',
    hdrBlocking: 'Chi tiết chờ đường / kẹt (ca 1)',
    blkTrack: 'Kẹt đường',
    blkBatch: 'Chờ gom 300s',
    blkMinor: 'Lỗi nhỏ',
    blkUnitMin: 'ph',
    blkTopHdr: 'Top điểm kẹt nặng nhất (phút/ca · % tổng chờ):',
    blkNone: 'Không có dữ liệu chờ đường.',
    legendItems: ['Đang chở hàng', 'Chạy không tải', 'Chờ đường / kẹt', 'Lấy / giao thùng', 'Đang sạc (20 s)', 'Nghỉ tại bãi'],
    hdrInspector: 'Xe đang chọn',
    inspectorEmpty: 'Bấm vào 1 xe trên Sơ đồ 2D hoặc 1 dòng trên lịch trình bên dưới để xem xe đang làm gì.',
    btnPlay: 'Chạy',
    btnPause: 'Tạm dừng',
    btnPlayTitle: 'Bấm phím Space để chạy hoặc tạm dừng',
    btnReset: 'Về đầu ca',
    btnJumpStop: 'Đến lúc dừng line',
    btnJumpTitle: 'Chỉ bật ở phương án có xảy ra dừng line',
    hdrGantt: 'Lịch trình từng xe trong ca 1 (bấm hoặc kéo để tua giờ, rê chuột xem chi tiết)',
    tip3d: '3D: kéo trái xoay, kéo phải dịch, cuộn chuột phóng to.',
    tip2d: '2D: bấm trực tiếp vào 1 xe để xem chi tiết bên phải.',
    heat2d: 'Tải STD (th/ca):',
    hdrSens: '2. Thử thay đổi từng điều kiện để xem số xe đổi ra sao',
    leadSens: 'Chọn từng thẻ bên dưới. Mỗi dòng là kết quả máy chạy thử 5 lượt độc lập (mỗi lượt 5 ca liên tiếp = 136.850 giây) cho cả 4 line đi chung 1 cửa cuốn.',
    stabs: {
      'stab-grids': 'Tăng giảm từng loại xe',
      'stab-q1': 'Nhập kho ACR',
      'stab-q2': 'Băng tải 97 s hay 194 s',
      'stab-q3': 'Cách gom AGV và bãi đỗ',
      'stab-q4': 'Tỷ lệ lỗi và sạc CTU',
      'stab-amm': 'Thao tác tay gắp AMM',
    },
    unitVeh: n => `${n} xe`,
    noStopPill: 'Không dừng line',
    noStopSub: 'Không thiếu hàng trong ca 1',
    stopAtPill: s => `Dừng lúc ${s} s`,
    doorRate: n => `${n}/giờ`,
    doorPeakSub: p => `Giờ đông nhất: ${p} lượt`,
    hudDoor: (n, p) => `Cửa cuốn: ${n}/giờ (đông nhất ${p}, cả 2 chiều)`,
    blockedNow: b => `Đang chờ đường: ${b} xe`,
    hudActivity: (a, t, b) => `${a}/${t} xe đang chạy | ${b} chờ đường`,
    noneText: 'Không có',
    donutMeta: (blk, ld) => `Chờ ${blk}% | Giao ${ld}%`,
    ganttMeta: (n, h) => `${n} xe | 1 ca = ${h} s`,
    tipSeg: (id, st, t0, t1, dur, full, empty, note) =>
      `<strong>${id}</strong>: ${st}<br>Từ ${t0} s đến ${t1} s (${dur} s)<br>Thùng đầy: ${full} | Vỏ rỗng: ${empty}<br>${note}`,
    tipIdle: (id, t) => `<strong>${id}</strong>: Nghỉ tại bãi (${t} s)`,
    inspHtml: (id, fleet, col, st, x, z, full, empty, note, util, blk, chg) =>
      `<strong>${id}</strong> (${fleet}): <span class="swatch" style="display:inline-block;background:${col}"></span> <b>${st}</b><br>Vị trí: (${x} m, ${z} m) | Đầy: ${full} | Rỗng: ${empty}<br>Việc hiện tại: ${note}<br>Cả ca chạy: <b>${util}%</b> (chờ đường ${blk}%, sạc ${chg}%)`,
    barTitle: o => `Chở hàng ${o.LoadedTravel}% | Không tải ${o.EmptyTravel}% | Chờ đường ${o.Blocked}% | Giao nhận ${o.LoadUnload}% | Sạc ${o.Charging}%`,
    tblNoStop: 'Không dừng',
    tblStop: (m, k, n) => `${m} lần (${k}/${n} lượt)`,
    tblDoor: (a, p) => `${a}/h (đông ${p})`,
    tblCols: f => ['Phương án', 'ACR/CTU/AGV/AMM', 'ACR %', 'CTU %', 'AGV %', 'AMM %', `${f} (chờ)`, 'AGV (th/ch)', 'AMM (hộp/ch)', 'Chờ CTU (95%)', 'Cửa cuốn (2 chiều)', 'Dừng line (5 ca)'],
    p95Title: '95% số lần gọi CTU nhận được hàng trong thời gian này',
    pkgTitle: '1. So sánh các gói xe cho cả 4 line (488 mã, 1.095,07 thùng/ca)',
    pkgLead: 'Áp đúng điều kiện khách hàng trong Dữ liệu mô phỏng 4 line 1 (2).xlsx trên mạng ControlPoint 2 m không xuyên nhau (1 làn không vượt): tốc độ 25 m/phút, sạc 20 s, ACR và CTU chạy 1 đổi 1 (từ gốc C, trả vỏ điểm 32 mất 13 s), AGV xuất phát từ gốc A sát cửa cuốn (V/W 235–263 m, nhận 100 s + cấp và thu vỏ 100 s/thùng khóa làn giữa, qua 32 không dừng), AMM trọn gói 127 s/cellcon. Dòng tô xanh là phương án đề xuất.',
    pkgCap: 'Kết quả trung bình qua 5 lượt chạy thử (mỗi lượt 5 ca liên tiếp, 0 va chạm)',
    pkgNote: 'Ghi chú: 95% số lần gọi CTU nhận được hàng trong cột <b>Chờ CTU (95%)</b>. Riêng tiền AGV mới tham khảo (theo tài liệu PTHTCT 11/2026, 8.857 USD/xe = 5.218 thân + 3.639 khung): 15 xe là <b>132.855 USD</b>, 16 xe là <b>141.712 USD</b>, 17 xe là <b>150.569 USD</b> (chưa gồm ACR, CTU, AMM).',
    caps: {
      acr: 'Thử tăng số ACR (chỉ xuất hàng + cấp HAN-CON, chưa tính nhập kho)',
      ctu: 'Thử tăng số CTU (1 đổi 1, tốc độ 25 m/phút, sạc 20 s theo Excel 2, không lỗi 100%)',
      agv: 'Thử tăng số AGV (quãng đường V/W từ gốc A, 25 m/phút, gom ≤3 khác công đoạn, nhận 100 s + cấp và thu vỏ 100 s/thùng, sạc 20 s)',
      amm: 'Thử tăng số AMM (khay trên tối đa 6 hộp Cellcon, trọn gói 127 s/cellcon, sạc 20 s)',
      q1: 'Ảnh hưởng của lượng thùng nhập kho dùng chung ACR (và khi chia 2 khu Block 2, Block 3)',
      q2: 'So sánh băng tải xuất kho 97 s (1 chiều) và 194 s (2 đoạn), kèm tải cấp HAN-CON',
      q3: 'Ảnh hưởng của từng quy tắc AGV (khác công đoạn, tách điểm thu vỏ gầm bàn, cấp+thu 74 / 100 / 120 s, gốc A so với bãi xa)',
      q4: 'Ảnh hưởng của tỷ lệ CTU chạy không lỗi (100% xuống 85% và chạy thử 27,3%), thời gian sạc (10 / 20 / 30 s) và tốc độ đo thực tế',
      q4Note: 'Lưu ý dòng chạy thử 27,3%: mô phỏng theo đúng tỷ lệ 8/11 chuyến gặp sự cố (mỗi lỗi xử lý trong 6 phút). Nếu ngoài xưởng sự cố nặng mất 15 đến 30 phút thì 25 CTU vẫn thiếu nặng.',
      ammDet: 'So sánh điều kiện khách hàng 127 s/cellcon với ước tính KDC cũ (60 s mỗi bước), chở tối đa 6 hay 5 hộp',
    },
    calTitle: '3. Đối chiếu với bản chạy thử FlexSim cũ (23 mã riêng line FUSER, 5 ca)',
    calLead: 'Tách riêng phần xe thực sự chạy việc và phần bị chờ xếp hàng nối đuôi ở bãi đỗ (do không có nhánh rẽ tránh nhau như trong ảnh chụp FlexSim).',
    calCap: 'So sánh mô phỏng này với ảnh chụp FlexSim trước đây',
    calCols: ['Bài thử', 'Số xe', 'Dừng line đầu tiên', 'Số chuyến (5 ca)', 'Xe chạy thực tế', 'Nếu cộng chờ xếp hàng ở bãi', 'Kết quả FlexSim cũ'],
    calStop: (s, part) => `Dừng lúc ${s} s (${part})`,
    calNoStop: 'Không dừng line',
    calTrips: (t, ps) => `${t} (${ps}/ca)`,
    calNa: 'Không áp dụng (chỉ có 1 xe)',
    calEquiv: (ctu, blk, acr) => `CTU ${ctu}% (riêng chờ xếp hàng ${blk}%), ACR ${acr}%`,
    calRefStop: (s, ctu, acr) => `Dừng lúc ${s} s (CTU ${ctu}%, ACR ${acr}%)`,
    calRefOk: (tr, cr, ar) => `Không dừng, ${tr} chuyến (CTU ${cr.join(' đến ')}%, ACR ${ar.join(' đến ')}%)`,
    diffTitle: '4. Kiểm tra file Excel nguồn duy nhất (Dữ liệu mô phỏng 4 line 1 (2).xlsx)',
    diffToggle: 'Bấm để mở chi tiết',
    diffFixed: 'Toàn bộ dự án dùng duy nhất file Dữ liệu mô phỏng 4 line 1 (2).xlsx: 0 lỗi #, 0 link ngoài, 0 mã trùng cờ, 0 lỗi STD19; đủ 488/488 quãng đường riêng (P/S CTU, T/U AMM, V/W AGV) và điều kiện A31–A33 (25 m/phút, sạc 20 s, AGV 100+100 s/thùng, AMM 127 s/cellcon).',
    diffFile: 'File nguồn',
    diffHash: 'Mã SHA-256',
    diffClean: 'Trạng thái kiểm tra',
  },
  ja: {
    docTitle: 'AMS 4ライン 部品供給シミュレーション（3D・2D・集計表）',
    brandTitle: 'AMS 4ライン シミュレーション',
    brandSub: 'オフライン再生：4車種・STD棚 80箇所',
    lblScenario: '案の選択：',
    tab3d: '3D表示',
    tab2d: '2D平面図',
    tabAnalytics: '集計表',
    tabGuide: '使い方',
    fbTitle: 'このブラウザでは3D表示（WebGL）を起動できません。',
    fbDesc: '下のボタンから <b>2D平面図</b> に切り替えてください。全車両・STD棚負荷・タイムチャートをそのまま確認できます。',
    btnSwitch2d: '2D平面図を開く',
    cams: { overview: '工場全体', warehouse: '倉庫・シャッター', upper: 'FUSER・CONV', lower: 'DLP・IMAGE', hanc: 'HAN_C棚' },
    fleetTitle: f => `${f} の表示 / 非表示を切替`,
    door3d: '共用シャッター (4.8m)',
    webglErrHud: '3D起動不可：2D平面図に切り替えてください',
    lblKpiTotal: '総台数',
    lblKpiStop: 'ライン状態（1直）',
    lblKpiDoor: 'シャッター通過（往復）',
    lblKpiMoving: '現在稼働中の車両',
    hdrUtil: '車種別 稼働率',
    donutAll: '1直平均',
    donutCum: '累計',
    donutTitle: '1直平均と開始時刻からの累計表示を切替',
    hdrLegend: '状態カラー（チェックで抽出）',
    btnStateAll: '全て表示',
    hdrBlocking: '待機・渋滞の内訳（1直）',
    blkTrack: '通路渋滞',
    blkBatch: '300s混載待',
    blkMinor: '小停止',
    blkUnitMin: '分',
    blkTopHdr: '主な渋滞箇所（分/直・待機比率）：',
    blkNone: '待機・渋滞データなし',
    legendItems: ['実車走行', '空車走行', '待機・渋滞', '積込・供給', '充電中 (20秒)', '待機（空き）'],
    hdrInspector: '選択中の車両',
    inspectorEmpty: '2D平面図の車両、または下のタイムチャートの行をクリックすると詳細を表示します。',
    btnPlay: '再生',
    btnPause: '一時停止',
    btnPlayTitle: 'Spaceキーで再生 / 一時停止',
    btnReset: '開始位置',
    btnJumpStop: '停止時点へ',
    btnJumpTitle: 'ライン停止が発生する案のみ有効',
    hdrGantt: '車両別 タイムチャート（1直・クリック/ドラッグで時刻移動、カーソルで詳細表示）',
    tip3d: '3D：左ドラッグで回転、右ドラッグで移動、ホイールで拡大縮小',
    tip2d: '2D：車両をクリックすると右欄に詳細を表示',
    heat2d: 'STD負荷(箱/直):',
    hdrSens: '2. 条件変更による必要台数の比較（感度分析）',
    leadSens: '下のタブを切り替えて確認できます。各行は4ライン同時・共用シャッター1箇所で、5回独立試行（各5直連続 = 136,850秒）の平均値です。',
    stabs: {
      'stab-grids': '車種別台数',
      'stab-q1': 'ACR入庫量',
      'stab-q2': 'コンベア時間',
      'stab-q3': 'AGV混載・待機所',
      'stab-q4': 'CTU稼働率・充電',
      'stab-amm': 'AMM作業時間',
    },
    unitVeh: n => `${n} 台`,
    noStopPill: 'ライン停止なし',
    noStopSub: '1直内の欠品なし',
    stopAtPill: s => `${s} s で停止`,
    doorRate: n => `${n} 回/h`,
    doorPeakSub: p => `ピーク1時間：${p} 回`,
    hudDoor: (n, p) => `シャッター通過：${n} 回/h（ピーク ${p} 回・往復合計）`,
    blockedNow: b => `待機・渋滞：${b} 台`,
    hudActivity: (a, t, b) => `${a}/${t} 台 稼働中 | 待機 ${b} 台`,
    noneText: 'なし',
    donutMeta: (blk, ld) => `待 ${blk}% | 荷役 ${ld}%`,
    ganttMeta: (n, h) => `${n} 台表示 | 1直 = ${h} s`,
    tipSeg: (id, st, t0, t1, dur, full, empty, note) =>
      `<strong>${id}</strong>：${st}<br>${t0} s ～ ${t1} s（${dur} s）<br>実箱：${full} | 空箱：${empty}<br>${note}`,
    tipIdle: (id, t) => `<strong>${id}</strong>：待機（空き）（${t} s）`,
    inspHtml: (id, fleet, col, st, x, z, full, empty, note, util, blk, chg) =>
      `<strong>${id}</strong> (${fleet})：<span class="swatch" style="display:inline-block;background:${col}"></span> <b>${st}</b><br>位置：(${x} m, ${z} m) | 実箱：${full} | 空箱：${empty}<br>現在の作業：${note}<br>1直稼働率：<b>${util}%</b>（待機 ${blk}%、充電 ${chg}%）`,
    barTitle: o => `実車 ${o.LoadedTravel}% | 空車 ${o.EmptyTravel}% | 待機 ${o.Blocked}% | 荷役 ${o.LoadUnload}% | 充電 ${o.Charging}%`,
    tblNoStop: '停止なし',
    tblStop: (m, k, n) => `${m}回 (${k}/${n})`,
    tblDoor: (a, p) => `${a}/h (最大 ${p})`,
    tblCols: f => ['案・条件', 'ACR/CTU/AGV/AMM', 'ACR %', 'CTU %', 'AGV %', 'AMM %', `${f}（待機）`, 'AGV(箱/回)', 'AMM(個/回)', 'CTU待ち(95%)', 'シャッター(往復)', 'ライン停止(5直)'],
    p95Title: 'CTU供給要求の95%がこの時間以内に完了',
    pkgTitle: '1. 4ライン全体 構成案の比較（488品番・1,095.07箱/直）',
    pkgLead: '顧客条件ファイル（Dữ liệu mô phỏng 4 line 1 (2).xlsx）および 2 m ControlPoint 1車線追越不可ネットワーク準拠：速度 25 m/分・充電 20秒、ACR・CTUは1対1（原点C、32番で空オリコン返却13秒）、AGVは原点A発着（V/W 235～263 m、受入100秒＋ライン中央通路を専有する供給・空箱回収100秒/箱、32番は無停車通過）、AMMは127秒/セルコン。青行が推奨案です。',
    pkgCap: '5回独立試行の平均結果（各5直連続稼働・接触ゼロ検証済）',
    pkgNote: '注記：<b>CTU待ち(95%)</b>は供給要求の95%が完了するまでの時間です。AGV新規導入費の参考値（PTHTCT資料 2026/11、1台 8,857 USD = 本体 5,218 + 自動枠 3,639）：15台 <b>132,855 USD</b>、16台 <b>141,712 USD</b>、17台 <b>150,569 USD</b>（ACR・CTU・AMMは未計上）。',
    caps: {
      acr: 'ACR台数の比較（出庫 + HAN-CON補充、入庫なし）',
      ctu: 'CTU台数の比較（1対1、速度 25 m/分、充電20秒、稼働率100%）',
      agv: 'AGV台数の比較（原点AのV/W距離、25 m/分、別工程のみ最大3箱、受入100秒＋供給回収100秒、充電20秒）',
      amm: 'AMM台数の比較（上段のみセルコン最大6個、127秒/個、充電20秒）',
      q1: 'ACR共用入庫量（およびBlock 2/3分割）の影響',
      q2: '出庫コンベア 97秒（片道）と 194秒（2区間）の比較、HAN-CON補充の有無',
      q3: 'AGV条件別の影響（別工程制限、テーブル下回収、供給回収 74 / 100 / 120秒、原点A vs 遠方待機所）',
      q4: 'CTU稼働率（100%～85%・試運転27.3%）、充電時間（10 / 20 / 30秒）、実測速度の影響',
      q4Note: '試運転27.3%行の注記：実測の不具合率 8/11回発生（1回あたり復旧6分）として計算しています。重故障で15～30分停止する場合は25台でも不足します。',
      ammDet: '顧客条件 127秒/個 と旧KDC想定（各60秒）の比較、最大6個 vs 5個',
    },
    calTitle: '3. 旧FlexSim試算結果との対比（FUSER単独 23品番・5直）',
    calLead: '実作業分の稼働率と、待機ポイントで追い越し不可の1列待ちが発生した際の待ち時間（Blocked Before Home Point）を分離して表示しています。',
    calCap: '本シミュレーションとFlexSim 2025画面キャプチャの比較',
    calCols: ['検証ケース', '台数', '初回ライン停止', '搬送回数(5直)', '実稼働率', '待機列待ち加算後', 'FlexSim旧結果'],
    calStop: (s, part) => `${s} s で停止 (${part})`,
    calNoStop: 'ライン停止なし',
    calTrips: (t, ps) => `${t}回 (${ps}/直)`,
    calNa: '対象外（1台のみ）',
    calEquiv: (ctu, blk, acr) => `CTU ${ctu}%（うち列待ち ${blk}%）、ACR ${acr}%`,
    calRefStop: (s, ctu, acr) => `${s} s で停止（CTU ${ctu}%、ACR ${acr}%）`,
    calRefOk: (tr, cr, ar) => `停止なし、${tr}回（CTU ${cr.join('～')}%、ACR ${ar.join('～')}%）`,
    diffTitle: '4. 基準Excelファイル検証（Dữ liệu mô phỏng 4 line 1 (2).xlsx）',
    diffToggle: 'クリックして詳細を表示',
    diffFixed: 'プロジェクト全体で単一ファイル Dữ liệu mô phỏng 4 line 1 (2).xlsx を基準化：数式エラー0件・外部リンク0件・重複フラグ0件・STD19誤記0件。全488品番の車種別距離（CTU P/S・AMM T/U・AGV V/W）と条件A31～A33（25 m/分、充電20秒、AGV 100+100秒/箱、AMM 127秒/個）を反映済み。',
    diffFile: '基準ファイル',
    diffHash: 'SHA-256',
    diffClean: '検証結果',
  },
};

function tUI() { return UI_TEXT[currentLang] || UI_TEXT.vi; }

const STATES = DES_TRACES.states;
const STATE_COLORS = STATES.map(s => DES_TRACES.colors[s]);
const STATE_LABELS = {
  vi: {
    LoadedTravel: 'Đang chở hàng',
    EmptyTravel: 'Chạy không tải',
    Blocked: 'Chờ đường / kẹt',
    LoadUnload: 'Lấy / giao thùng',
    Charging: 'Đang sạc pin',
    Idle: 'Nghỉ tại bãi',
  },
  ja: {
    LoadedTravel: '実車走行',
    EmptyTravel: '空車走行',
    Blocked: '待機・渋滞',
    LoadUnload: '積込・供給',
    Charging: '充電中',
    Idle: '待機（空き）',
  },
};
const SCENARIO_LABELS = {
  vi: {
    '4line_recommended': 'Gói B (Đề xuất): 59 xe - nhập kho 300 th/ca, CTU không lỗi 95%',
    '4line_lean': 'Gói A (Chỉ xuất hàng): 51 xe - nhập kho ca khác, CTU không lỗi 100%',
    '4line_robust': 'Gói C (Dự phòng cao): 66 xe - nhập 516 th/ca, CTU không lỗi 90%',
    '4line_flexsim_old': 'Cấu hình thử cũ: 19 xe (3 ACR, 5 CTU, 10 AGV, 1 AMM)',
    '4line_rigid_fail': 'Thử giữ kệ cũ (3 th CTU / 2 th AGV): 52 xe',
    'fuser23_1x1': 'Thử đối chiếu 23 mã FUSER: 1 ACR + 1 CTU (bị dừng line)',
    'fuser23_3x5': 'Thử đối chiếu 23 mã FUSER: 3 ACR + 5 CTU (không dừng line)',
  },
  ja: {
    '4line_recommended': '案B（推奨）：59台（入庫300箱/直、CTU稼働率95%）',
    '4line_lean': '案A（出庫のみ）：51台（別直入庫、CTU稼働率100%）',
    '4line_robust': '案C（余裕構成）：66台（入庫516箱/直、CTU稼働率90%）',
    '4line_flexsim_old': '旧試算構成：19台（ACR 3、CTU 5、AGV 10、AMM 1）',
    '4line_rigid_fail': '固定棚検証（CTU 3箱 / AGV 2箱）：52台',
    'fuser23_1x1': '比較用 FUSER 23品番：ACR 1 + CTU 1（ライン停止あり）',
    'fuser23_3x5': '比較用 FUSER 23品番：ACR 3 + CTU 5（ライン停止なし）',
  },
};
const ZONE_LABELS = {
  vi: {
    ams_block3: 'Kho AMS Block 3 (8 dãy · 5 tầng)',
    ams_block2: 'Kho AMS Block 2 (8 dãy · 5 tầng)',
    conveyor_out: 'Băng tải dọc AMS',
    conveyor_in: 'Cổng nhập Oricon',
    empty_bay: 'Trả vỏ Oricon (32)',
    ctu_home: 'Bãi chờ CTU',
    han_c_rack: '4 Cellcon / HAN-C',
    amm_home: 'Bãi chờ AMM',
    agv_staging: 'Bãi soạn & chờ AGV',
  },
  ja: {
    ams_block3: 'AMS Block 3（8列・5段棚）',
    ams_block2: 'AMS Block 2（8列・5段棚）',
    conveyor_out: 'AMS縦主コンベア',
    conveyor_in: 'オリコン入庫',
    empty_bay: '空オリコン返却(32)',
    ctu_home: 'CTU待機エリア',
    han_c_rack: '4 Cellcon / HAN_C棚',
    amm_home: 'AMM待機エリア',
    agv_staging: 'AGV仕分け・待機所',
  },
};
const SEG_LABELS = {
  vi: {
    WH_OUT: 'Đường ra trong kho (qua EV)',
    WH_RET: 'Đường về trong kho (33→EV)',
    ACR_B2_EXIT: 'Lối ra kho Block 2',
    ACR_B3_EXIT: 'Lối ra kho Block 3',
    SHUTTER_OUT: 'Cửa cuốn (chiều ra)',
    SHUTTER_RET: 'Cửa cuốn (chiều về)',
    TRUNK_OUT: 'Đường chính ra xưởng',
    TRUNK_RET: 'Đường về chung phía Nam',
    UPPER_FUSER: 'Hành lang giữa FUSER',
    UPPER_CONVEYING: 'Hành lang giữa CONVEYING',
    LOWER_DLP: 'Hành lang giữa DLP',
    LOWER_IMAGE: 'Hành lang giữa IMAGE',
    EMPTY_BAY: 'Điểm trả vỏ Oricon (32)',
    CTU_CHARGE_Q: 'Cổng lấy hàng / Sạc pin',
    AGV_BATCH_WAIT: 'Chờ gom hàng 300 s (AGV)',
    CTU_MINOR_STOP: 'Xử lý lỗi nhỏ CTU',
  },
  ja: {
    WH_OUT: '倉庫内出庫通路（EV横断）',
    WH_RET: '倉庫内帰還通路（33→EV）',
    ACR_B2_EXIT: 'Block 2 出口',
    ACR_B3_EXIT: 'Block 3 出口',
    SHUTTER_OUT: '共用シャッター（出庫）',
    SHUTTER_RET: '共用シャッター（帰還）',
    TRUNK_OUT: '工場メイン通路（出庫）',
    TRUNK_RET: '南側共用帰還通路',
    UPPER_FUSER: 'FUSER 中央通路',
    UPPER_CONVEYING: 'CONVEYING 中央通路',
    LOWER_DLP: 'DLP 中央通路',
    LOWER_IMAGE: 'IMAGE 中央通路',
    EMPTY_BAY: '空オリコン返却口（32番）',
    CTU_CHARGE_Q: '受取口・充電待ち',
    AGV_BATCH_WAIT: 'AGV 300秒混載待ち',
    CTU_MINOR_STOP: 'CTU 小停止復旧',
  },
};
const FLEETS = ['ACR', 'CTU', 'AGV', 'AMM'];
const FLEET_GLB = { ACR: 'acr.glb', CTU: 'ctu.glb', AGV: 'agv.glb', AMM: 'amm.glb' };
const FLEET_SVG = { ACR: 'acr_top.svg', CTU: 'ctu_top.svg', AGV: 'agv_top.svg', AMM: 'amm_top.svg' };

const SCENARIO_ORDER = ['4line_recommended', '4line_lean', '4line_robust', 'fuser23_1x1', 'fuser23_3x5'];
const SCENARIO_KEYS = SCENARIO_ORDER.filter(k => k in DES_TRACES.scenarios)
  .concat(Object.keys(DES_TRACES.scenarios).filter(k => !SCENARIO_ORDER.includes(k)));
let currentKey = SCENARIO_KEYS.includes('4line_recommended') ? '4line_recommended' : SCENARIO_KEYS[0];
let activeView = '3d';
let simTime = 900.0;
let playing = false;
let speed = 30;
let donutCumMode = false;
let visibleFleets = new Set(FLEETS);
let selectedStates = new Set(); // empty = show all states; non-empty = highlight checked state indices
let selectedVehicleId = null;
let lastFrameMs = performance.now();

function isStateHighlighted(stateIdx) {
  return selectedStates.size === 0 || selectedStates.has(stateIdx);
}

function syncLegendFilterUI() {
  const filtering = selectedStates.size > 0;
  document.getElementById('btn-state-all').hidden = !filtering;
  document.querySelectorAll('#legend-grid .legend-item').forEach(lbl => {
    const idx = Number(lbl.dataset.stateIdx);
    const cb = lbl.querySelector('input[type="checkbox"]');
    const checked = selectedStates.has(idx);
    if (cb) cb.checked = checked;
    lbl.classList.toggle('is-selected', checked);
    lbl.classList.toggle('is-dimmed', filtering && !checked);
  });
  const blkBox = document.getElementById('blocking-box');
  if (blkBox) blkBox.classList.toggle('is-focus', selectedStates.has(2));
}

// Loaded 2D SVG images
const svgImages = {};
for (const f of FLEETS) {
  const img = new Image();
  img.src = SVG_URIS[FLEET_SVG[f]];
  svgImages[f] = img;
}

// Helpers
function stateLabel(idx) {
  const key = STATES[idx];
  return (STATE_LABELS[currentLang] && STATE_LABELS[currentLang][key]) || key || '';
}

function zoneLabel(zk, fallback) {
  return (ZONE_LABELS[currentLang] && ZONE_LABELS[currentLang][zk]) || fallback;
}

function friendlyNote(raw) {
  const isJa = currentLang === 'ja';
  const segMap = SEG_LABELS[currentLang] || SEG_LABELS.vi;
  if (!raw) return isJa ? '待機（空き）' : 'Đang nghỉ tại bãi';
  const s = String(raw).trim();
  const exact = isJa ? {
    'Idle at home': '待機エリアで空き待ち',
    'Shutter out': '共用シャッターを通過（出庫）',
    'Shutter in': '共用シャッターを通過（帰還）',
    'Trunk out': 'メイン通路を走行（出庫）',
    'Drop empty Oricon': 'オリコン空箱を返却',
    'Drop empty Oricon @ 32': '32番でオリコン空箱を返却（13秒）',
    'Collect empty (Under Table)': 'テーブル下の空箱を回収',
    'Collect empty Cellcon (P)': 'セルコン空箱を回収（P・樹脂）',
    'Collect empty Cellcon (S)': 'セルコン空箱を回収（S・金属）',
    'Drop/sort empty HAN-CON': '空HAN-CONを返却・仕分け',
    '→AGV staging A': 'AGV充電A（シャッター横）へ帰還',
    '→AGV Charge A': '33番右折→AGV充電A（シャッター横）へ帰還',
    '→CTU Charge C': '32番返却済→EV横断→CTU充電Cへ帰還',
    '→AMM Charge A & HAN_C棚': 'EV通過→AMM充電A・HAN_C棚へ帰還',
  } : {
    'Idle at home': 'Đang nghỉ tại bãi',
    'Shutter out': 'Đi qua cửa cuốn ra xưởng',
    'Shutter in': 'Đi qua cửa cuốn về kho',
    'Trunk out': 'Chạy trên đường chính ra xưởng',
    'Drop empty Oricon': 'Trả vỏ Oricon rỗng tại kho',
    'Drop empty Oricon @ 32': 'Trả vỏ Oricon rỗng tại điểm 32 (13 s)',
    'Collect empty (Under Table)': 'Lấy vỏ rỗng ở gầm bàn (Under Table)',
    'Collect empty Cellcon (P)': 'Lấy vỏ hộp Cellcon nhựa',
    'Collect empty Cellcon (S)': 'Lấy vỏ hộp Cellcon sắt',
    'Drop/sort empty HAN-CON': 'Trả và phân loại vỏ HAN-CON tại kệ',
    '→AGV staging A': 'Về điểm sạc AGV (A vàng sát cửa cuốn)',
    '→AGV Charge A': 'Qua 33 rẽ Bắc về điểm sạc AGV (A vàng)',
    '→CTU Charge C': 'Sau trả vỏ 32 qua EV về điểm sạc CTU (C xanh)',
    '→AMM Charge A & HAN_C棚': 'Qua EV về điểm sạc AMM (A xanh lá) và kệ HAN-C',
  };
  if (exact[s]) return exact[s];
  let m;
  if ((m = s.match(/^([A-Z0-9_]+) (queue|wait)$/))) {
    const place = segMap[m[1]] || m[1];
    return isJa ? `${place} で通過待ち` : `Đang chờ đường tại ${place}`;
  }
  if ((m = s.match(/^Thru ([A-Z0-9_]+)$/))) {
    const place = segMap[m[1]] || m[1];
    return isJa ? `${place} を直進通過` : `Đi xuyên qua ${place}`;
  }
  if (s === 'Wait batch window' || s === 'Wait batch cutoff') {
    return isJa ? 'AGV 300秒混載ウィンドウ内で待機' : 'Chờ gom hàng AGV trong cửa sổ 300 s';
  }
  if ((m = s.match(/^Cross→(.+)$/))) {
    return isJa ? `${m[1]} 通路へ切替移動` : `Chuyển sang hành lang ${m[1]}`;
  }
  if ((m = s.match(/^CTU minor stop (\d+)s$/))) {
    return isJa ? `CTU小停止の復旧（${m[1]}秒）` : `Xử lý lỗi nhỏ CTU trên hành lang (${m[1]} s)`;
  }
  if ((m = s.match(/^CTU staging reset (\d+)s$/))) {
    return isJa ? `CTU待機所でのリセット・復旧（${m[1]}秒）` : `Xử lý lỗi nhỏ CTU tại bãi chờ (${m[1]} s)`;
  }
  if ((m = s.match(/^Ret (.+)→32$/))) {
    return isJa ? `${m[1]} から32番（空オリコン返却口）へ帰還` : `Từ ${m[1]} về điểm 32 (trả vỏ Oricon)`;
  }
  if ((m = s.match(/^Supply @ (.+)$/))) {
    return isJa ? `${m[1]} へ実箱供給` : `Cấp thùng đầy tại ${m[1]}`;
  }
  if ((m = s.match(/^AGV\((\d+)b\)→(.+)$/))) {
    return isJa ? `AGV ${m[1]}箱積載で ${m[2]} へ移動` : `AGV chở ${m[1]} thùng tới ${m[2]}`;
  }
  if ((m = s.match(/^AMM\((\d+)c\)→(.+)$/))) {
    return isJa ? `AMM セルコン${m[1]}個積載で ${m[2]} へ移動` : `AMM chở ${m[1]} hộp Cellcon tới ${m[2]}`;
  }
  if ((m = s.match(/^(AGV|AMM)→next \((\d+)f\/(\d+)e\)$/))) {
    return isJa ? `${m[1]} 次工程へ移動（実${m[2]}・空${m[3]}）` : `${m[1]} sang điểm dừng kế (${m[2]} đầy / ${m[3]} rỗng)`;
  }
  if ((m = s.match(/^Charge (\d+)s(?: @(.+))?$/))) {
    const loc = m[2] ? ` (${m[2]})` : '';
    return isJa ? `充電ポイント${loc}で急速充電（${m[1]}秒）` : `Sạc pin tại điểm sạc${loc} (${m[1]} s)`;
  }
  if ((m = s.match(/^IN#(\d+) (pick|put|→Gate|→Shelf)$/))) {
    const n = Number(m[1]) + 1;
    const act = isJa
      ? { pick: '入庫箱を受取', put: '入庫箱を棚へ格納', '→Gate': '入庫ゲートへ移動', '→Shelf': '格納棚へ移動' }[m[2]]
      : { pick: 'Nhận thùng nhập kho', put: 'Cất thùng nhập kho lên kệ', '→Gate': 'Ra cổng nhận hàng nhập', '→Shelf': 'Chở thùng nhập vào kệ' }[m[2]];
    return `${act} (#${n})`;
  }
  if ((m = s.match(/^([A-Z0-9]+) (lift|drop|pick|→Conv|→Shelf)$/))) {
    if (isJa) {
      const act = { lift: 'を棚から取出', drop: 'をコンベアへ投入', pick: 'を取得', '→Conv': 'をコンベアへ搬送', '→Shelf': 'の棚へ移動' }[m[2]];
      return `${m[1]} ${act}`;
    }
    const act = { lift: 'Nâng mã', drop: 'Đặt mã lên băng tải', pick: 'Lấy mã', '→Conv': 'Đưa mã ra băng tải', '→Shelf': 'Về kệ lấy mã' }[m[2]];
    return `${act} ${m[1]}`;
  }
  if ((m = s.match(/^AGV\((\d+)b\)→Door$/))) return isJa ? `AGV ${m[1]}箱積載でシャッターへ` : `AGV chở ${m[1]} thùng ra cửa cuốn`;
  if ((m = s.match(/^AMM\((\d+)c\)→Door$/))) return isJa ? `AMM セルコン${m[1]}個積載でシャッターへ` : `AMM chở ${m[1]} hộp Cellcon ra cửa cuốn`;
  if ((m = s.match(/^Pick\+Scan (.+)$/))) return isJa ? `${m[1]} をピッキング・スキャン` : `Soạn và quét mã ${m[1]}`;
  if ((m = s.match(/^Ret \((\d+) empty\)$/))) return isJa ? `空箱${m[1]}箱を載せて倉庫へ帰還` : `Quay về kho cùng ${m[1]} vỏ rỗng`;
  if ((m = s.match(/^Unload (\d+) empty$/))) return isJa ? `空箱${m[1]}箱を倉庫で荷下ろし` : `Hạ ${m[1]} vỏ rỗng tại kho`;
  if ((m = s.match(/^Ret (.+)→Door$/))) return isJa ? `${m[1]} からシャッターへ帰還` : `Từ ${m[1]} quay về cửa cuốn`;
  if ((m = s.match(/^→(.+)$/))) return isJa ? `${m[1]} へ移動` : `Chạy tới ${m[1]}`;
  if ((m = s.match(/^Load (\d+) Cellcon/))) return isJa ? `HAN_C棚でセルコン${m[1]}個を積込` : `Lấy ${m[1]} hộp Cellcon tại kệ HAN-C`;
  if ((m = s.match(/^Open HAN-CON lid \((\d+)s\)$/))) return isJa ? `HAN-CONの蓋を開ける（${m[1]}秒）` : `Mở nắp thùng HAN-CON (${m[1]} s)`;
  if ((m = s.match(/^Supply (.+) \(On Table\)$/))) return isJa ? `${m[1]} を作業台上へ供給` : `Đặt mã ${m[1]} lên bàn thao tác`;
  if ((m = s.match(/^Swap (.+)$/))) return isJa ? `${m[1]} の実箱・空箱を同時交換` : `Đổi thùng đầy/rỗng mã ${m[1]}`;
  return s.replaceAll('→', isJa ? ' ～ ' : ' sang ');
}

function friendlyRowLabel(label, key) {
  const scMap = SCENARIO_LABELS[currentLang] || SCENARIO_LABELS.vi;
  if (key && scMap[key]) return scMap[key];
  const raw = String(label);
  if (currentLang === 'ja') {
    return raw
      .replaceAll(' — ', '：')
      .replaceAll(' · ', '、')
      .replaceAll('–', '～')
      .replace('FUSER-23: 1 ACR + 1 CTU (Stop benchmark)', 'FUSER 23品番：ACR 1 + CTU 1（停止あり）')
      .replace('FUSER-23: 3 ACR + 5 CTU (Home-queue blocked)', 'FUSER 23品番：ACR 3 + CTU 5（停止なし）')
      .replace('Chỉ xuất hàng + HAN-CON', '出庫 + HAN-CONのみ')
      .replace('chỉ Outbound + HAN-CON', '出庫 + HAN-CONのみ')
      .replace('Outbound only', '出庫のみ')
      .replace('cân bằng 1:1', '入出庫1:1')
      .replace('2 sóng cao điểm', '2ピーク集中')
      .replace('2 sóng', '2ピーク')
      .replace('chia Block ', 'Block分割 ')
      .replace('(đều)', '（均等）')
      .replaceAll('Inbound ', '入庫 ')
      .replaceAll('th/ca', '箱/直')
      .replace('Băng tải 97 s (1 chiều)', 'コンベア 97秒（片道）')
      .replace('Băng tải 194 s (97+97 s)', 'コンベア 194秒（97+97秒）')
      .replace('Băng tải 194 s (tắt tải phụ HAN-CON)', 'コンベア 194秒（HAN-CON補充なし）')
      .replace('Gom tự do (cùng CĐ, gộp trả vỏ, nới 300s, cấp+thu 74s)', '自由混載（同工程可・同時回収・300秒延長・供給回収74秒）')
      .replace('Thêm luật ≠ công đoạn (gộp trả vỏ, nới 300s, cấp+thu 74s)', '別工程のみ追加（同時回収・300秒延長・供給回収74秒）')
      .replace('Cắt cứng 300s, ≠ CĐ, tách Under Table, cấp+thu 74s', '300秒締切・別工程のみ・テーブル下分離・供給回収74秒')
      .replace('Chuẩn Excel (2): gốc A, ≠ CĐ, cấp+thu 100s (43+14+43)', 'Excel(2)標準：原点A・別工程のみ・供給回収100秒')
      .replace('Dự phòng thao tác AGV chậm (cấp+thu 120s)', 'AGV荷役余裕案（供給回収120秒）')
      .replace('Đối chiếu bãi xa cũ (+86 m/vòng như AMM), cấp+thu 100s', '比較：旧遠方待機所（+86m/周）・供給回収100秒')
      .replace('Chạy lẻ 1 thùng/chuyến, gốc A, cấp+thu 100s', '単品搬送（1箱/回）・原点A・供給回収100秒')
      .replace('V/W gốc A, ≤3 khác CĐ, 100+100s', '原点A(V/W)・別工程最大3箱・100+100秒')
      .replace('25 m/ph, sạc 20s', '25 m/分・充電20秒')
      .replace('127s/hộp, sạc 20s', '127秒/個・充電20秒')
      .replace('Chuẩn Excel (2) 127 s/cellcon', 'Excel(2)標準 127秒/個')
      .replace('KDC cũ 60/60/60 s', '旧KDC想定 60秒/動作')
      .replace('tốc độ đo 0,50/0,164 m/s (sạc 30 s)', '実測速度 0.50/0.164 m/s（充電30秒）')
      .replace('sạc 10 s (C1J cũ)', '充電10秒（旧C1J）')
      .replace('sạc 20 s (Excel 2)', '充電20秒（Excel 2）')
      .replace('sạc 30 s (RFID thực tế)', '充電30秒（RFID実測）')
      .replaceAll('sạc 20 s', '充電20秒')
      .replaceAll('sạc 30 s', '充電30秒')
      .replaceAll('1-1', '1対1')
      .replace('A=27,3% (chạy thử 3/11 OK)', '試運転 27.3%（3/11 OK）')
      .replaceAll('A=100%', '稼働率100%')
      .replaceAll('A=98%', '稼働率98%')
      .replaceAll('A=95%', '稼働率95%')
      .replaceAll('A=90%', '稼働率90%')
      .replaceAll('A=85%', '稼働率85%')
      .replace('chừa 1 ô đổi', '交換用1枠空き')
      .replace('mở nắp 1×/chuyến', '蓋開け1回/周')
      .replace('mở nắp MỖI điểm dừng', '蓋開け毎停止')
      .replace('(N+1)', '（予備1台含む）')
      .replaceAll('max 6', '最大6個')
      .replaceAll('max 5', '最大5個')
      .replaceAll('≤3 ', '最大3箱・')
      .replaceAll('≤6 ', '最大6個・');
  }
  return raw
    .replaceAll(' — ', ': ')
    .replaceAll(' · ', ', ')
    .replaceAll('–', ' đến ')
    .replaceAll('→', ' sang ')
    .replace('FUSER-23: 1 ACR + 1 CTU (Stop benchmark)', '23 mã FUSER: 1 ACR + 1 CTU (bị dừng line)')
    .replace('FUSER-23: 3 ACR + 5 CTU (Home-queue blocked)', '23 mã FUSER: 3 ACR + 5 CTU (không dừng line)')
    .replace('chỉ Outbound + HAN-CON', 'chỉ xuất hàng + HAN-CON')
    .replace('cân bằng 1:1', 'bằng lượng xuất')
    .replace('2 sóng cao điểm', '2 khung giờ đông')
    .replace('2 sóng', '2 khung giờ đông')
    .replaceAll('Inbound ', 'Nhập kho ')
    .replaceAll('1-1', '1 đổi 1')
    .replaceAll('25 m/ph', '25 m/phút')
    .replaceAll('sạc 20s', 'sạc 20 s')
    .replaceAll('A=100%', 'không lỗi 100%')
    .replaceAll('A=98%', 'không lỗi 98%')
    .replaceAll('A=95%', 'không lỗi 95%')
    .replaceAll('A=90%', 'không lỗi 90%')
    .replaceAll('A=85%', 'không lỗi 85%')
    .replaceAll('A=27,3%', 'chạy thử 27,3%')
    .replaceAll('≠ CĐ', 'khác công đoạn')
    .replaceAll('≠ công đoạn', 'khác công đoạn')
    .replaceAll('khác CĐ', 'khác công đoạn')
    .replaceAll('cùng CĐ', 'cùng công đoạn')
    .replaceAll('Cắt cứng 300s', 'Gom tối đa 300 s')
    .replaceAll('cắt cứng 300s', 'gom tối đa 300 s')
    .replaceAll('nới 300s', 'gia hạn 300 s')
    .replaceAll('Under Table', 'gầm bàn')
    .replace('sạc 10 s (C1J cũ)', 'sạc 10 s (map cũ)')
    .replace('max 6', 'tối đa 6 hộp')
    .replace('max 5', 'tối đa 5 hộp')
    .replace('(N+1)', '(1 chính + 1 dự phòng)')
    .replace('1×/chuyến', '1 lần/chuyến')
    .replace('KDC cũ 60/60/60 s', 'ước tính KDC cũ 60 s/bước');
}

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
const panelGuide = document.getElementById('panel-guide');
const view3d = document.getElementById('view-3d');
const view2d = document.getElementById('view-2d');
const camPresetsEl = document.getElementById('cam-presets');
const stageTipEl = document.getElementById('stage-tip');

const activateMainTab = wireTablist(document.getElementById('main-tablist'), id => {
  if (id === 'tab-analytics' || id === 'tab-guide') {
    activeView = id === 'tab-analytics' ? 'analytics' : 'guide';
    panelSim.setAttribute('hidden', 'until-found');
    if (activeView === 'analytics') {
      panelAnalytics.removeAttribute('hidden');
      panelGuide.setAttribute('hidden', 'until-found');
    } else {
      panelGuide.removeAttribute('hidden');
      panelAnalytics.setAttribute('hidden', 'until-found');
    }
  } else {
    activeView = id === 'tab-3d' ? '3d' : '2d';
    panelAnalytics.setAttribute('hidden', 'until-found');
    panelGuide.setAttribute('hidden', 'until-found');
    panelSim.removeAttribute('hidden');
    panelSim.setAttribute('aria-labelledby', id);
    view3d.classList.toggle('stage-hidden', activeView !== '3d');
    view2d.classList.toggle('stage-hidden', activeView !== '2d');
    document.getElementById('webgl-fallback').hidden = (activeView !== '3d' || threeOk);
    camPresetsEl.style.display = activeView === '3d' ? 'flex' : 'none';
    stageTipEl.textContent = activeView === '3d' ? tUI().tip3d : tUI().tip2d;
    resizeAll();
    renderFrame();
  }
});

panelAnalytics.addEventListener('beforematch', () => activateMainTab(document.getElementById('tab-analytics'), false));
panelGuide.addEventListener('beforematch', () => activateMainTab(document.getElementById('tab-guide'), false));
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
const labelSprites3d = [];
const haloGeo = typeof THREE !== 'undefined' ? new THREE.RingGeometry(0.72, 0.96, 20) : null;
if (haloGeo) haloGeo.rotateX(-Math.PI / 2);

function drawLabelCanvas(c, text, bg, fg) {
  const ctx = c.getContext('2d');
  ctx.clearRect(0, 0, c.width, c.height);
  ctx.fillStyle = bg;
  ctx.globalAlpha = 0.88;
  ctx.fillRect(4, 10, 504, 76);
  ctx.globalAlpha = 1;
  ctx.strokeStyle = '#94a3b8';
  ctx.lineWidth = 4;
  ctx.strokeRect(4, 10, 504, 76);
  ctx.fillStyle = fg;
  ctx.font = 'bold 31px "Segoe UI", "Yu Gothic UI", "Meiryo", sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(text, 256, 49);
}

function makeLabelSprite(text, bg = '#0f172a', fg = '#f8fafc', scaleX = 7.5, getText = null) {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 96;
  drawLabelCanvas(c, text, bg, fg);
  const tex = new THREE.CanvasTexture(c);
  const mat = new THREE.SpriteMaterial({ map: tex, transparent: true });
  const sp = new THREE.Sprite(mat);
  sp.scale.set(scaleX, scaleX * (96 / 512), 1);
  if (getText) labelSprites3d.push({ canvas: c, tex, bg, fg, getText });
  return sp;
}

function update3DLabels() {
  for (const item of labelSprites3d) {
    drawLabelCanvas(item.canvas, item.getText(), item.bg, item.fg);
    item.tex.needsUpdate = true;
  }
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

    // Floor: Warehouse (left, X = -92..0) + Workshop (right, X = 0..+92) — true 1:1 Total layout.2 scale
    const whFloor = new THREE.Mesh(
      new THREE.PlaneGeometry(92, 52),
      new THREE.MeshStandardMaterial({ color: 0xdbe3ec, roughness: 0.95 })
    );
    whFloor.rotation.x = -Math.PI / 2;
    whFloor.position.set(-46, 0, 0);
    scene.add(whFloor);

    const wsFloor = new THREE.Mesh(
      new THREE.PlaneGeometry(92, 52),
      new THREE.MeshStandardMaterial({ color: 0xd2e3dc, roughness: 0.95 })
    );
    wsFloor.rotation.x = -Math.PI / 2;
    wsFloor.position.set(46, 0, 0);
    scene.add(wsFloor);

    const grid = new THREE.GridHelper(188, 38, 0x94a3b8, 0xbecad6);
    grid.position.set(0, 0.01, 0);
    scene.add(grid);

    // Dividing wall at X=0 with SINGLE shared shutter doorway opening (Z = -2.4 .. +2.4)
    const wallMat = new THREE.MeshStandardMaterial({ color: 0x64748b, roughness: 0.75, transparent: true, opacity: 0.72 });
    const wallN = new THREE.Mesh(new THREE.BoxGeometry(0.55, 4.4, 23.6), wallMat);
    wallN.position.set(0, 2.2, -14.2);
    scene.add(wallN);
    const wallS = new THREE.Mesh(new THREE.BoxGeometry(0.55, 4.4, 23.6), wallMat);
    wallS.position.set(0, 2.2, 14.2);
    scene.add(wallS);
    const header = new THREE.Mesh(
      new THREE.BoxGeometry(0.65, 1.2, 5.2),
      new THREE.MeshStandardMaterial({ color: 0xea580c, roughness: 0.5 })
    );
    header.position.set(0, 3.8, 0.0);
    scene.add(header);
    const doorLbl = makeLabelSprite(tUI().door3d, '#9a3412', '#fff7ed', 9.2, () => tUI().door3d);
    doorLbl.position.set(0, 5.8, 0.0);
    scene.add(doorLbl);

    // Zone pads & EV corridor (true 1:1 Total layout.2 warehouse geometry)
    const geo = DES_TRACES.geometry;
    const wh = geo.warehouse || {};
    if (geo.ev_corridor) {
      const ev = geo.ev_corridor;
      const evMesh = new THREE.Mesh(
        new THREE.PlaneGeometry(ev.w, ev.d),
        new THREE.MeshStandardMaterial({ color: 0xfacc15, roughness: 0.82 })
      );
      evMesh.rotation.x = -Math.PI / 2;
      evMesh.position.set(ev.x, 0.018, ev.z);
      scene.add(evMesh);
      const evLbl = makeLabelSprite('EV', '#ffffff', '#0f172a', 5.2);
      evLbl.position.set(ev.x, 3.4, 0.5);
      scene.add(evLbl);
    }
    for (const [zk, z] of Object.entries(geo.zones)) {
      const col = zk.includes('ams') ? 0xdbeafe
        : zk.includes('agv') ? 0xfef08a
        : zk.includes('amm') || zk.includes('han_c') ? 0xdcfce7
        : zk === 'ctu_home' ? 0xe0f2fe
        : zk === 'empty_bay' ? 0x86efac
        : 0xe2e8f0;
      const pad = new THREE.Mesh(
        new THREE.PlaneGeometry(z.w, z.d),
        new THREE.MeshStandardMaterial({ color: col, roughness: 0.92 })
      );
      pad.rotation.x = -Math.PI / 2;
      pad.position.set(z.x, 0.02, z.z);
      scene.add(pad);
      if (zk !== 'amm_home' && zk !== 'conveyor_out') {
        const sp = makeLabelSprite(zoneLabel(zk, z.label), '#1e293b', '#f8fafc', Math.min(12.2, Math.max(6.4, z.w * 0.62)), () => zoneLabel(zk, z.label));
        const lz = zk === 'ctu_home' ? z.z + 3.6 : zk === 'agv_staging' ? z.z - 4.0 : zk === 'ams_block3' ? z.z - 9.2 : zk === 'ams_block2' ? z.z + 9.2 : z.z;
        sp.position.set(z.x, zk.includes('ams') ? 5.6 : 4.2, lz);
        scene.add(sp);
      }
    }

    // 3 Official Charging Points from Total layout.2 (Blue C = CTU, Green A = AMM, Yellow A = AGV)
    if (Array.isArray(geo.charging_points)) {
      for (const cp of geo.charging_points) {
        const disc = new THREE.Mesh(
          new THREE.CircleGeometry(1.45, 28),
          new THREE.MeshStandardMaterial({ color: new THREE.Color(cp.color), roughness: 0.45 })
        );
        disc.rotation.x = -Math.PI / 2;
        disc.position.set(cp.x, 0.045, cp.z);
        scene.add(disc);
        const ring = new THREE.Mesh(
          new THREE.RingGeometry(1.46, 1.92, 28),
          new THREE.MeshBasicMaterial({ color: new THREE.Color(cp.ring || '#dc2626'), side: THREE.DoubleSide })
        );
        ring.rotation.x = -Math.PI / 2;
        ring.position.set(cp.x, 0.05, cp.z);
        scene.add(ring);
        const post = new THREE.Mesh(
          new THREE.CylinderGeometry(0.20, 0.25, 1.9, 16),
          new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.5 })
        );
        post.position.set(cp.x + 1.65, 0.95, cp.z);
        scene.add(post);
        const beacon = new THREE.Mesh(
          new THREE.SphereGeometry(0.35, 16, 12),
          new THREE.MeshStandardMaterial({ color: new THREE.Color(cp.color), emissive: new THREE.Color(cp.color), emissiveIntensity: 0.5 })
        );
        beacon.position.set(cp.x + 1.65, 2.05, cp.z);
        scene.add(beacon);
        const fg = cp.fleet === 'AGV' ? '#0f172a' : '#ffffff';
        const cpLbl = makeLabelSprite(
          currentLang === 'ja' ? cp.label_ja : cp.label_vi,
          cp.color,
          fg,
          9.4,
          () => (currentLang === 'ja' ? cp.label_ja : cp.label_vi)
        );
        cpLbl.position.set(cp.x, 3.2, cp.z);
        scene.add(cpLbl);
      }
    }

    // 1. Vertical North-South AMS Block 3 & Block 2 racks (8 vertical rows / 4 ACR aisles per block)
    const amsRacks = wh.ams_racks || [];
    for (const rk of amsRacks) {
      for (const dz of [-6.0, 0.0, 6.0]) {
        const rack = templates3d['ams_rack_5tier.glb'].clone();
        rack.rotation.y = Math.PI / 2;
        rack.position.set(rk.x, 0, rk.z + dz);
        scene.add(rack);
      }
    }

    // 2. Two parallel vertical main AMS roller conveyors (X = -64.0 & -62.4, Z = -21..+21) + horizontal feeders
    const convFrameMat = new THREE.MeshStandardMaterial({ color: 0x475569, metalness: 0.55, roughness: 0.45 });
    const convTopMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.7, roughness: 0.35 });
    for (const mc of (wh.main_conveyors || [])) {
      const base = new THREE.Mesh(new THREE.BoxGeometry(mc.w, 0.78, mc.d), convFrameMat);
      base.position.set(mc.x, 0.39, mc.z);
      scene.add(base);
      const top = new THREE.Mesh(new THREE.BoxGeometry(mc.w * 0.84, 0.08, mc.d), convTopMat);
      top.position.set(mc.x, 0.82, mc.z);
      scene.add(top);
    }
    for (const fc of (wh.feeder_conveyors || [])) {
      const seg = templates3d['conveyor_seg.glb'].clone();
      seg.position.set(fc.x, 0, fc.z);
      scene.add(seg);
    }

    // 3. Three EV Elevator Shafts (EV1 next to AMS conveyor, EV2 North & EV3 South on yellow EV strip)
    const evShaftMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.5, transparent: true, opacity: 0.58 });
    const evRimMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.45 });
    for (const sh of (wh.ev_shafts || [])) {
      const box = new THREE.Mesh(new THREE.BoxGeometry(sh.w, 4.2, sh.d), evShaftMat);
      box.position.set(sh.x, 2.1, sh.z);
      scene.add(box);
      const cap = new THREE.Mesh(new THREE.BoxGeometry(sh.w + 0.2, 0.25, sh.d + 0.2), evRimMat);
      cap.position.set(sh.x, 4.25, sh.z);
      scene.add(cap);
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

    // 5. Point 32 CTU Empty Oricon Return Conveyor (striped stub into green bay)
    const pt32Conv = templates3d['conveyor_seg.glb'].clone();
    pt32Conv.position.set(-14.6, 0, 4.0);
    scene.add(pt32Conv);

    // 6. HAN_C棚 8-tier x 12 gravity rack (96 boxes) + CELL-入庫 robot beside AMM green A
    const hanc = templates3d['han_c_rack.glb'].clone();
    hanc.position.set(-61.5, 0, 18.0);
    scene.add(hanc);

    // Sample cargo boxes so all 12 GLBs appear visibly in-scene
    const sampleOri = templates3d['oricon_box.glb'].clone();
    sampleOri.position.set(-16.5, 0, 4.0);
    scene.add(sampleOri);
    const sampleCell = templates3d['cellcon_box.glb'].clone();
    sampleCell.position.set(-58.0, 0, 18.0);
    scene.add(sampleCell);
    const sampleCarton = templates3d['non_oricon_carton.glb'].clone();
    sampleCarton.position.set(-18.2, 0, -12.5);
    scene.add(sampleCarton);

    // 4 Independent U-lines (19.5 m x 5.2 m) with CENTRAL through-line vehicle corridor (Detail layout)
    const lineMat = new THREE.MeshStandardMaterial({ color: 0xf1f5f9, roughness: 0.88 });
    const aisleMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.92 });
    for (const ln of geo.lines) {
      // North & South operator strips flanking central vehicle corridor
      for (const side of [-1, 1]) {
        const strip = new THREE.Mesh(new THREE.BoxGeometry(ln.length, 0.08, 1.85), lineMat);
        strip.position.set(ln.x + ln.length / 2, 0.04, ln.z + side * 1.68);
        scene.add(strip);
      }
      const aisle = new THREE.Mesh(new THREE.PlaneGeometry(ln.length, 1.50), aisleMat);
      aisle.rotation.x = -Math.PI / 2;
      aisle.position.set(ln.x + ln.length / 2, 0.03, ln.z);
      scene.add(aisle);
      const sp = makeLabelSprite(`${ln.unit} (20 STD, 19,5x5,2 m)`, '#0f172a', '#f8fafc', 11.2);
      sp.position.set(ln.x + ln.length / 2, 3.3, ln.z);
      scene.add(sp);
    }
    for (const st of geo.stations) {
      const isSouth = st.std_num <= 10;
      const zRack = st.rack_z !== undefined ? st.rack_z : (isSouth ? st.z + 1.35 : st.z - 1.35);
      const zWb = isSouth ? st.z + 2.25 : st.z - 2.25;
      const pad = new THREE.Mesh(
        new THREE.PlaneGeometry(1.45, 0.62),
        new THREE.MeshBasicMaterial({ color: heatColorHex(st.tot_b) })
      );
      pad.rotation.x = -Math.PI / 2;
      pad.position.set(st.x, 0.09, zRack);
      scene.add(pad);
      if (st.std_num % 2 === 1) {
        const sr = templates3d['std_rack.glb'].clone();
        sr.position.set(st.x, 0.08, zRack);
        scene.add(sr);
        const wb = templates3d['workbench_3tier.glb'].clone();
        wb.position.set(st.x, 0.08, zWb);
        wb.rotation.y = isSouth ? Math.PI : 0;
        scene.add(wb);
      }
    }

    // Track polylines
    for (const [tk, pts] of Object.entries(geo.tracks)) {
      const isRet = tk.endsWith('_ret');
      const verts = pts.map(p => new THREE.Vector3(p[0], 0.06, p[1]));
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
    document.getElementById('hud-activity').textContent = tUI().webglErrHud;
  }
}

function setCameraPreset(name) {
  if (!controls || !camera) return;
  const presets = {
    overview:  { pos: [4, 78, 76], target: [4, 0, -1] },
    warehouse: { pos: [-38, 46, 48], target: [-38, 0.5, 3] },
    upper:     { pos: [58, 25, 8], target: [58, 0.5, -12.5] },
    lower:     { pos: [58, 25, 16], target: [58, 0.5, -5.5] },
    hanc:      { pos: [-56, 15, 32], target: [-56, 0.9, 18.0] },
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
    const haloMat = new THREE.MeshBasicMaterial({ color: 0x94a3b8, side: THREE.DoubleSide, transparent: true, opacity: 0.95 });
    const halo = new THREE.Mesh(haloGeo, haloMat);
    halo.position.y = 0.08;
    holder.add(halo);
    vehicleLayer.add(holder);
    vehicleMeshes[v.id] = { holder, model, halo, haloMat };
  }
}

function update3D(evalMap) {
  if (!threeOk) return;
  const sc = DES_TRACES.scenarios[currentKey];
  const filtering = selectedStates.size > 0;
  for (const v of sc.vehicles) {
    const entry = vehicleMeshes[v.id];
    if (!entry) continue;
    const vis = visibleFleets.has(v.fleet);
    entry.holder.visible = vis;
    if (!vis) continue;
    const ev = evalMap[v.id];
    const match = isStateHighlighted(ev.stateIdx);
    entry.holder.position.set(ev.x, 0.02, ev.z);
    entry.holder.rotation.y = ev.yaw;
    const sVeh = filtering ? (match ? 1.15 : 0.72) : 1.0;
    entry.model.scale.set(sVeh, sVeh, sVeh);
    const sHalo = filtering ? (match ? 2.1 : 0.45) : 1.15;
    entry.halo.scale.set(sHalo, 1, sHalo);
    entry.haloMat.color.set(STATE_COLORS[ev.stateIdx]);
    entry.haloMat.opacity = filtering ? (match ? 1.0 : 0.16) : 0.92;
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
// 2D Top-Down Canvas (True 1:1 Total layout.2 + 4 real .svg sprites + 80 STD heatmap)
// ---------------------------------------------------------------------------
const canvas2d = document.getElementById('canvas-2d');
const ctx2d = canvas2d.getContext('2d');
let view2dBox = { minX: -91, maxX: 86, minZ: -25, maxZ: 25 };
let hitVehicles2d = [];

function worldTo2d(wx, wz, cw, ch) {
  const pad = 16;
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

  const [x0, y0, s] = worldTo2d(-90, -23.5, cw, ch);
  const [xw] = worldTo2d(0, 0, cw, ch);
  const [x1, y1] = worldTo2d(85, 23.5, cw, ch);
  ctx2d.fillStyle = '#e5ebf2';
  ctx2d.fillRect(x0, y0, xw - x0, y1 - y0);
  ctx2d.fillStyle = '#dbeae3';
  ctx2d.fillRect(xw, y0, x1 - xw, y1 - y0);

  // Subtle 10m grid (1 col = 1 m true scale)
  ctx2d.strokeStyle = 'rgba(100,116,139,0.18)';
  ctx2d.lineWidth = 1;
  for (let gx = -90; gx <= 80; gx += 10) {
    const [px] = worldTo2d(gx, 0, cw, ch);
    ctx2d.beginPath(); ctx2d.moveTo(px, y0); ctx2d.lineTo(px, y1); ctx2d.stroke();
  }
  for (let gz = -20; gz <= 20; gz += 5) {
    const [, py] = worldTo2d(0, gz, cw, ch);
    ctx2d.beginPath(); ctx2d.moveTo(x0, py); ctx2d.lineTo(x1, py); ctx2d.stroke();
  }

  const geo = DES_TRACES.geometry;
  const wh = geo.warehouse || {};

  // Yellow vertical EV corridor dividing deep warehouse (left) & AGV/shutter (right)
  if (geo.ev_corridor) {
    const ev = geo.ev_corridor;
    const [ex, ey] = worldTo2d(ev.x - ev.w / 2, ev.z - ev.d / 2, cw, ch);
    ctx2d.fillStyle = 'rgba(250, 204, 21, 0.72)';
    ctx2d.fillRect(ex, ey, ev.w * s, ev.d * s);
    const [evCx, evCy] = worldTo2d(ev.x, 0.5, cw, ch);
    ctx2d.fillStyle = '#ffffff';
    ctx2d.strokeStyle = '#0f172a';
    ctx2d.lineWidth = 1.2;
    ctx2d.fillRect(evCx - 11, evCy - 7, 22, 14);
    ctx2d.strokeRect(evCx - 11, evCy - 7, 22, 14);
    ctx2d.fillStyle = '#0f172a';
    ctx2d.font = '700 8.8px "Segoe UI", sans-serif';
    ctx2d.textAlign = 'center';
    ctx2d.fillText('EV', evCx, evCy + 3);
  }

  // Soft background pads for zones
  for (const [zk, z] of Object.entries(geo.zones)) {
    if (zk === 'conveyor_out') continue;
    const [zx, zy] = worldTo2d(z.x - z.w / 2, z.z - z.d / 2, cw, ch);
    ctx2d.fillStyle = zk.includes('ams') ? 'rgba(199,210,254,0.45)'
      : zk.includes('agv') ? 'rgba(254,249,195,0.75)'
      : zk.includes('amm') || zk.includes('han_c') ? 'rgba(220,252,231,0.78)'
      : zk === 'ctu_home' ? 'rgba(224,242,254,0.72)'
      : zk === 'empty_bay' ? '#86efac'
      : '#cbd5e1';
    ctx2d.strokeStyle = zk === 'empty_bay' ? '#15803d' : '#94a3b8';
    ctx2d.lineWidth = zk === 'empty_bay' ? 1.4 : 0.9;
    ctx2d.fillRect(zx, zy, z.w * s, z.d * s);
    ctx2d.strokeRect(zx, zy, z.w * s, z.d * s);
  }

  // 1. Vertical North-South AMS Block 3 & Block 2 racks (8 vertical rows + 4 ACR aisles per block)
  for (const rk of (wh.ams_racks || [])) {
    const [rx, ry] = worldTo2d(rk.x - rk.w / 2, rk.z - rk.d / 2, cw, ch);
    ctx2d.fillStyle = '#64748b';
    ctx2d.strokeStyle = '#334155';
    ctx2d.lineWidth = 0.8;
    ctx2d.fillRect(rx, ry, rk.w * s, rk.d * s);
    ctx2d.strokeRect(rx, ry, rk.w * s, rk.d * s);
  }
  // Dashed vertical ACR aisles inside Block 3 & Block 2
  ctx2d.save();
  ctx2d.strokeStyle = 'rgba(30, 58, 138, 0.42)';
  ctx2d.lineWidth = 1.0;
  ctx2d.setLineDash([3, 3]);
  for (const ax of (wh.ams_aisle_xs || [])) {
    const [px, y3a] = worldTo2d(ax, -21.2, cw, ch);
    const [, y3b] = worldTo2d(ax, -2.5, cw, ch);
    const [, y2a] = worldTo2d(ax, 2.5, cw, ch);
    const [, y2b] = worldTo2d(ax, 21.2, cw, ch);
    ctx2d.beginPath(); ctx2d.moveTo(px, y3a); ctx2d.lineTo(px, y3b); ctx2d.stroke();
    ctx2d.beginPath(); ctx2d.moveTo(px, y2a); ctx2d.lineTo(px, y2b); ctx2d.stroke();
  }
  ctx2d.restore();

  // 2. Two parallel vertical main AMS conveyors + horizontal feeder stubs
  for (const mc of (wh.main_conveyors || [])) {
    const [mx, my] = worldTo2d(mc.x - mc.w / 2, mc.z - mc.d / 2, cw, ch);
    const mw = Math.max(2.6, mc.w * s), mh = mc.d * s;
    ctx2d.fillStyle = '#e2e8f0';
    ctx2d.strokeStyle = '#334155';
    ctx2d.lineWidth = 0.9;
    ctx2d.fillRect(mx, my, mw, mh);
    ctx2d.strokeRect(mx, my, mw, mh);
    ctx2d.strokeStyle = '#64748b';
    ctx2d.lineWidth = 0.6;
    for (let ty = my + 3; ty < my + mh - 2; ty += 4.5) {
      ctx2d.beginPath(); ctx2d.moveTo(mx, ty); ctx2d.lineTo(mx + mw, ty); ctx2d.stroke();
    }
  }
  for (const fc of (wh.feeder_conveyors || [])) {
    const [fx, fy] = worldTo2d(fc.x - fc.w / 2, fc.z - fc.d / 2, cw, ch);
    ctx2d.fillStyle = fc.label === 'Pt1 Pickup' ? '#86efac' : '#cbd5e1';
    ctx2d.strokeStyle = '#334155';
    ctx2d.lineWidth = 0.85;
    ctx2d.fillRect(fx, fy, fc.w * s, fc.d * s);
    ctx2d.strokeRect(fx, fy, fc.w * s, fc.d * s);
  }

  // 3. Conventional East-West non-Oricon racks (middle warehouse)
  for (const cr of (wh.conv_racks || [])) {
    const [cx, cy] = worldTo2d(cr.x - cr.w / 2, cr.z - cr.d / 2, cw, ch);
    const cwR = cr.w * s, chR = cr.d * s;
    ctx2d.fillStyle = '#cbd5e1';
    ctx2d.strokeStyle = '#475569';
    ctx2d.lineWidth = 0.8;
    ctx2d.fillRect(cx, cy, cwR, chR);
    ctx2d.strokeRect(cx, cy, cwR, chR);
    ctx2d.strokeStyle = '#64748b';
    ctx2d.lineWidth = 0.5;
    for (let gx = cx + 5; gx < cx + cwR - 3; gx += 5.5) {
      ctx2d.beginPath(); ctx2d.moveTo(gx, cy); ctx2d.lineTo(gx, cy + chR); ctx2d.stroke();
    }
  }

  // 4. Three EV Elevator Shafts (X-box symbol per Total layout.2)
  for (const sh of (wh.ev_shafts || [])) {
    const [sx, sy] = worldTo2d(sh.x - sh.w / 2, sh.z - sh.d / 2, cw, ch);
    const sw = sh.w * s, sd = sh.d * s;
    ctx2d.fillStyle = '#f8fafc';
    ctx2d.strokeStyle = '#64748b';
    ctx2d.lineWidth = 1.0;
    ctx2d.fillRect(sx, sy, sw, sd);
    ctx2d.strokeRect(sx, sy, sw, sd);
    ctx2d.beginPath();
    ctx2d.moveTo(sx, sy); ctx2d.lineTo(sx + sw, sy + sd);
    ctx2d.moveTo(sx + sw, sy); ctx2d.lineTo(sx, sy + sd);
    ctx2d.stroke();
  }

  // 5. Point 32 CTU Empty Oricon Return striped roller + red arrow into green bay + waypoint badges 1, 30..35
  if (wh.pt32_return) {
    const p32 = wh.pt32_return;
    const [tx, ty] = worldTo2d(p32.track_x, p32.track_z, cw, ch);
    const [bx] = worldTo2d(p32.x + p32.w / 2, p32.z, cw, ch);
    ctx2d.save();
    ctx2d.strokeStyle = '#dc2626';
    ctx2d.fillStyle = '#dc2626';
    ctx2d.lineWidth = 1.8;
    ctx2d.beginPath(); ctx2d.moveTo(tx - 1, ty); ctx2d.lineTo(bx + 2, ty); ctx2d.stroke();
    ctx2d.beginPath();
    ctx2d.moveTo(bx + 1, ty); ctx2d.lineTo(bx + 6, ty - 3.5); ctx2d.lineTo(bx + 6, ty + 3.5);
    ctx2d.closePath(); ctx2d.fill();
    // Crisp waypoint numbers matching Total layout.2 (1, 30, 31, 32, 33, 34, 35)
    const wpPts = [
      ['1', -60.5, 4.0, '#16a34a'],
      ['30', -6.0, 7.6, '#334155'],
      ['31', -13.0, 7.6, '#334155'],
      ['32', -11.0, 4.0, '#dc2626'],
      ['33', -11.0, 1.8, '#dc2626'],
      ['34', -20.5, 3.6, '#334155'],
      ['35', -25.0, 6.2, '#334155'],
    ];
    ctx2d.font = '700 7.5px ui-monospace, Consolas, monospace';
    ctx2d.textAlign = 'center';
    ctx2d.textBaseline = 'middle';
    for (const [lbl, wx, wz, col] of wpPts) {
      const [px, py] = worldTo2d(wx, wz, cw, ch);
      ctx2d.fillStyle = 'rgba(255,255,255,0.92)';
      ctx2d.fillRect(px - 6.5, py - 5, 13, 10);
      ctx2d.strokeStyle = col;
      ctx2d.lineWidth = 0.8;
      ctx2d.strokeRect(px - 6.5, py - 5, 13, 10);
      ctx2d.fillStyle = col;
      ctx2d.fillText(lbl, px, py + 0.5);
    }
    ctx2d.restore();
  }

  // Zone labels drawn cleanly on top of racks
  for (const [zk, z] of Object.entries(geo.zones)) {
    if (zk === 'amm_home' || zk === 'conveyor_out') continue;
    const [zx, zy] = worldTo2d(z.x - z.w / 2, z.z - z.d / 2, cw, ch);
    ctx2d.fillStyle = '#0f172a';
    ctx2d.font = `700 ${Math.max(7.6, Math.min(9.0, s * 1.55))}px "Segoe UI", "Yu Gothic UI", "Meiryo", sans-serif`;
    ctx2d.textAlign = 'center';
    const ly = zk === 'ams_block3' ? zy - 3
      : zk === 'ams_block2' ? zy + z.d * s + 9
      : zk === 'agv_staging' ? zy - 4
      : zk === 'ctu_home' ? zy + z.d * s + 9
      : zk === 'han_c_rack' ? zy - 4
      : zk === 'empty_bay' ? zy + z.d * s + 9
      : zy + 10;
    ctx2d.fillText(zoneLabel(zk, z.label), zx + (z.w * s) / 2, ly);
  }

  // Dividing wall & single shutter doorway
  const [, dMin] = worldTo2d(0, geo.shutter.z_min, cw, ch);
  const [, dMax] = worldTo2d(0, geo.shutter.z_max, cw, ch);
  ctx2d.strokeStyle = '#334155';
  ctx2d.lineWidth = Math.max(2.6, s * 0.45);
  ctx2d.beginPath();
  ctx2d.moveTo(xw, y0); ctx2d.lineTo(xw, dMin);
  ctx2d.moveTo(xw, dMax); ctx2d.lineTo(xw, y1);
  ctx2d.stroke();
  ctx2d.strokeStyle = '#ea580c';
  ctx2d.lineWidth = 2;
  ctx2d.setLineDash([4, 3]);
  ctx2d.strokeRect(xw - 3.5, dMin, 7, dMax - dMin);
  ctx2d.setLineDash([]);

  // 4 U-lines with CENTRAL through-line vehicle corridor (Detail layout)
  for (const ln of geo.lines) {
    const [lx, ly] = worldTo2d(ln.x, ln.z - ln.width / 2, cw, ch);
    const lw = ln.length * s;
    const lh = ln.width * s;
    ctx2d.fillStyle = '#f8fafc';
    ctx2d.strokeStyle = '#334155';
    ctx2d.lineWidth = 1.2;
    ctx2d.fillRect(lx, ly, lw, lh);
    ctx2d.strokeRect(lx, ly, lw, lh);
    // Shaded central 1-way vehicle corridor running straight through the middle
    const [, ay] = worldTo2d(ln.x, ln.z - 0.85, cw, ch);
    ctx2d.fillStyle = 'rgba(148,163,184,0.28)';
    ctx2d.fillRect(lx + 0.5, ay, lw - 1.0, 1.70 * s);
    // Line title placed cleanly outside outer edge (North of FUSER/CONV, South of DLP/IMAGE)
    const isUpper = ln.corridor === 'UPPER';
    ctx2d.fillStyle = '#0f172a';
    ctx2d.font = `700 ${Math.max(8.5, Math.min(10.5, s * 1.75))}px "Segoe UI", sans-serif`;
    ctx2d.textAlign = 'center';
    ctx2d.fillText(ln.unit, lx + lw / 2, isUpper ? (ly - 4) : (ly + lh + 10));
  }

  // Directed single-lane tracks drawn cleanly THROUGH the center of each line
  for (const [tk, pts] of Object.entries(geo.tracks)) {
    const isRet = tk.endsWith('_ret');
    ctx2d.strokeStyle = isRet ? 'rgba(194,65,12,0.68)' : 'rgba(15,23,42,0.72)';
    ctx2d.lineWidth = isRet ? 1.4 : 1.5;
    ctx2d.beginPath();
    pts.forEach((p, idx) => {
      const [px, py] = worldTo2d(p[0], p[1], cw, ch);
      if (idx === 0) ctx2d.moveTo(px, py);
      else ctx2d.lineTo(px, py);
    });
    ctx2d.stroke();
  }

  // 80 STD heatmap boxes along inner North/South edges facing the central aisle
  for (const st of geo.stations) {
    const rz = st.rack_z !== undefined ? st.rack_z : st.z;
    const [px, py] = worldTo2d(st.x, rz, cw, ch);
    ctx2d.fillStyle = st.tot_b >= 50 ? '#dc2626' : st.tot_b >= 25 ? '#f97316' : st.tot_b >= 10 ? '#eab308' : '#22c55e';
    const bw = Math.max(4.0, s * 1.35);
    const bh = Math.max(3.0, s * 0.65);
    ctx2d.fillRect(px - bw / 2, py - bh / 2, bw, bh);
  }

  // Vehicles with embedded SVG top-down sprites + interactive state highlight/dim
  hitVehicles2d = [];
  const sc = DES_TRACES.scenarios[currentKey];
  const filtering = selectedStates.size > 0;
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
    ctx2d.strokeStyle = v.id === selectedVehicleId ? '#0f172a' : 'rgba(15,23,42,0.58)';
    ctx2d.lineWidth = v.id === selectedVehicleId ? 2.6 : 1.1;
    ctx2d.beginPath();
    ctx2d.arc(0, 0, rad, 0, Math.PI * 2);
    ctx2d.fill();
    ctx2d.stroke();
    const img = svgImages[v.fleet];
    if (img && img.complete && img.naturalWidth > 0) {
      ctx2d.rotate(-ev.yaw + Math.PI);
      const sz = rad * 1.42;
      ctx2d.drawImage(img, -sz / 2, -sz / 2, sz, sz);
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

  // 3 Official Charging Points from Total layout.2 drawn crisp on top (Blue C = CTU, Green A = AMM, Yellow A = AGV)
  if (Array.isArray(geo.charging_points)) {
    for (const cp of geo.charging_points) {
      const [cpx, cpy] = worldTo2d(cp.x, cp.z, cw, ch);
      const r = Math.max(7.5, Math.min(10.5, s * 1.65));
      ctx2d.save();
      ctx2d.beginPath();
      ctx2d.arc(cpx, cpy, r + 2.5, 0, Math.PI * 2);
      ctx2d.strokeStyle = cp.ring || '#dc2626';
      ctx2d.lineWidth = 2.0;
      ctx2d.stroke();
      ctx2d.beginPath();
      ctx2d.arc(cpx, cpy, r, 0, Math.PI * 2);
      ctx2d.fillStyle = cp.color;
      ctx2d.fill();
      ctx2d.strokeStyle = '#0f172a';
      ctx2d.lineWidth = 1.3;
      ctx2d.stroke();
      ctx2d.fillStyle = cp.fleet === 'AGV' ? '#0f172a' : '#ffffff';
      ctx2d.font = `800 ${Math.max(8.8, r * 1.02)}px "Segoe UI", sans-serif`;
      ctx2d.textAlign = 'center';
      ctx2d.textBaseline = 'middle';
      ctx2d.fillText(cp.code, cpx, cpy + 0.5);
      const tag = currentLang === 'ja' ? `${cp.fleet}充電(${cp.code})` : `Sạc ${cp.fleet}(${cp.code})`;
      ctx2d.font = '700 8.2px "Segoe UI", "Yu Gothic UI", "Meiryo", sans-serif';
      const tw = ctx2d.measureText(tag).width + 7;
      const ty = cp.fleet === 'CTU' ? cpy - r - 15
        : cp.fleet === 'AGV' ? cpy + r + 4
        : cpy + r + 4;
      ctx2d.fillStyle = 'rgba(255,255,255,0.95)';
      ctx2d.fillRect(cpx - tw / 2, ty, tw, 12);
      ctx2d.strokeStyle = cp.color;
      ctx2d.lineWidth = 1.0;
      ctx2d.strokeRect(cpx - tw / 2, ty, tw, 12);
      ctx2d.fillStyle = '#0f172a';
      ctx2d.textBaseline = 'top';
      ctx2d.fillText(tag, cpx, ty + 1.5);
      ctx2d.restore();
    }
  }

  // Compact heatmap key bottom-left inside 2D canvas
  ctx2d.fillStyle = 'rgba(255,255,255,0.92)';
  ctx2d.fillRect(8, ch - 46, 268, 18);
  ctx2d.font = '600 10px "Segoe UI", "Yu Gothic UI", "Meiryo", sans-serif';
  ctx2d.textAlign = 'left';
  ctx2d.fillStyle = '#0f172a';
  ctx2d.fillText(tUI().heat2d, 13, ch - 34);
  const bins = [['<10', '#22c55e'], ['10-25', '#eab308'], ['25-50', '#f97316'], ['>=50', '#dc2626']];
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

  // Vehicle rows (dim unselected states when legend checkbox filter is active)
  const filtering = selectedStates.size > 0;
  ganttVehicles.forEach((v, i) => {
    const y = GANTT_TOP_H + i * GANTT_ROW_H;
    ctxGantt.fillStyle = v.id === selectedVehicleId ? '#dbeafe' : (i % 2 === 0 ? '#f8fafc' : '#ffffff');
    ctxGantt.fillRect(0, y, wrapW, GANTT_ROW_H);
    ctxGantt.save();
    ctxGantt.globalAlpha = filtering && !selectedStates.has(5) ? 0.28 : 1.0;
    ctxGantt.fillStyle = '#e2e8f0';
    ctxGantt.fillRect(GANTT_LABEL_W, y + 2, plotW, GANTT_ROW_H - 4);
    ctxGantt.restore();
    for (const seg of v.segs) {
      const sx = GANTT_LABEL_W + (seg[0] / hSec) * plotW;
      const match = isStateHighlighted(seg[2]);
      const sw = Math.max(filtering && match ? 1.8 : 1.0, ((seg[1] - seg[0]) / hSec) * plotW);
      ctxGantt.save();
      ctxGantt.globalAlpha = filtering ? (match ? 1.0 : 0.12) : 1.0;
      ctxGantt.fillStyle = STATE_COLORS[seg[2]];
      ctxGantt.fillRect(sx, y + 2, sw, GANTT_ROW_H - 4);
      ctxGantt.restore();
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
  document.getElementById('gantt-meta').textContent = tUI().ganttMeta(ganttVehicles.length, sc.horizon_s.toFixed(0));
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
    tipEl.innerHTML = tUI().tipSeg(
      escapeHtml(v.id), escapeHtml(stateLabel(seg[2])), seg[0], seg[1],
      (seg[1] - seg[0]).toFixed(1), seg[4], seg[5], escapeHtml(friendlyNote(seg[6]))
    );
  } else {
    tipEl.innerHTML = tUI().tipIdle(escapeHtml(v.id), tHover.toFixed(0));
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

  document.getElementById('kpi-door').textContent = ui.doorRate(sc.door_passages_h);
  document.getElementById('kpi-door-sub').textContent = ui.doorPeakSub(sc.door_peak_h);
  document.getElementById('hud-door').textContent = ui.hudDoor(sc.door_passages_h, sc.door_peak_h);

  let activeNow = 0, blockedNow = 0;
  for (const v of sc.vehicles) {
    const st = evalMap[v.id].stateIdx;
    if (st !== 5) activeNow++;
    if (st === 2) blockedNow++;
  }
  document.getElementById('kpi-moving').textContent = `${activeNow} / ${totalV}`;
  document.getElementById('kpi-blocked-now').textContent = ui.blockedNow(blockedNow);
  document.getElementById('hud-activity').textContent = ui.hudActivity(activeNow, totalV, blockedNow);

  const grid = document.getElementById('donut-grid');
  let html = '';
  for (const f of FLEETS) {
    const list = sc.vehicles.filter(v => v.fleet === f);
    if (!list.length) {
      html += `<div class="donut-card"><div class="donut-title">${f} (0)</div>${makeDonutSvg({ Idle: 100 }, '-')}<div class="donut-meta">${ui.noneText}</div></div>`;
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
    html += `<div class="donut-card"><div class="donut-title">${f} (${list.length})</div>${makeDonutSvg(avgPct, util.toFixed(1) + '%')}<div class="donut-meta">${ui.donutMeta(avgPct.Blocked.toFixed(1), avgPct.LoadUnload.toFixed(1))}</div></div>`;
  }
  grid.innerHTML = html;

  const insp = document.getElementById('inspector-box');
  const sv = sc.vehicles.find(v => v.id === selectedVehicleId);
  if (sv) {
    const ev = evalMap[sv.id];
    insp.innerHTML = ui.inspHtml(
      escapeHtml(sv.id), sv.fleet, STATE_COLORS[ev.stateIdx], escapeHtml(stateLabel(ev.stateIdx)),
      ev.x.toFixed(1), ev.z.toFixed(1), ev.full, ev.empty, escapeHtml(friendlyNote(ev.note)),
      sv.util, sv.pct.Blocked, sv.pct.Charging
    );
  } else {
    insp.textContent = ui.inspectorEmpty;
  }

  renderBlockingBreakdown(sc);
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
  if (playing && (activeView === '3d' || activeView === '2d')) {
    const sc = DES_TRACES.scenarios[currentKey];
    simTime += dt * speed;
    if (simTime >= sc.horizon_s) {
      simTime = sc.horizon_s;
      playing = false;
      document.getElementById('btn-play').textContent = tUI().btnPlay;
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
function populateScenarioSelect() {
  const scMap = SCENARIO_LABELS[currentLang] || SCENARIO_LABELS.vi;
  selEl.innerHTML = '';
  for (const k of SCENARIO_KEYS) {
    const opt = document.createElement('option');
    opt.value = k;
    opt.textContent = scMap[k] || DES_TRACES.scenarios[k].label;
    selEl.appendChild(opt);
  }
  selEl.value = currentKey;
}
populateScenarioSelect();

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
  document.getElementById('btn-play').textContent = playing ? tUI().btnPause : tUI().btnPlay;
});
document.getElementById('btn-reset').addEventListener('click', () => { simTime = 0; renderFrame(); });
document.getElementById('btn-jump-stop').addEventListener('click', () => {
  const sc = DES_TRACES.scenarios[currentKey];
  if (sc.first_stop_s !== null) { simTime = sc.first_stop_s; playing = false; document.getElementById('btn-play').textContent = tUI().btnPlay; renderFrame(); }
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
  e.target.textContent = donutCumMode ? tUI().donutCum : tUI().donutAll;
  renderFrame();
});
window.addEventListener('keydown', e => {
  if (e.code === 'Space' && !['INPUT', 'SELECT', 'BUTTON'].includes(document.activeElement.tagName) && (activeView === '3d' || activeView === '2d')) {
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
    const recCls = (highlightKey && r.key === highlightKey) ? ' class="row-rec"' : '';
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
    ['stab-q2', 'spanel-q2', buildScenarioTable('s-q2', ui.caps.q2, sn.q2_conveyor, 'CTU')],
    ['stab-q3', 'spanel-q3', buildScenarioTable('s-q3', ui.caps.q3, sn.q3_agv, 'AGV')],
    ['stab-q4', 'spanel-q4', buildScenarioTable('s-q4', ui.caps.q4, sn.q4_ctu_availability, 'CTU')
      + `<p class="table-note">${ui.caps.q4Note}</p>`],
    ['stab-amm', 'spanel-amm', buildScenarioTable('s-amm', ui.caps.ammDet, sn.amm_details, 'AMM')],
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

function renderGuide() {
  const el = document.getElementById('guide-inner');
  if (currentLang === 'ja') {
    el.innerHTML = `<div class="guide-grid">
      <div class="guide-card">
        <h2>1. 基本操作（30秒で再生）</h2>
        <ol class="guide-steps">
          <li>上部の <b>案の選択</b> から確認したい構成を選びます（初期表示は <b>案B（推奨）：59台</b>）。</li>
          <li><b>3D表示</b>（1:1実寸の工場立体表示・AMS縦8列ラック＋縦主コンベア2本＋各ライン中央通路直進）または <b>2D平面図</b>（動作が軽く、車両クリックが容易）を選びます。</li>
          <li>下部の青い <b>再生</b> ボタン（または <b>Space</b> キー）を押します。再生倍率は <b>30x ～ 180x</b> が見やすい目安です。</li>
          <li>右欄の <b>状態カラー（チェックで抽出）</b> で <b>待機・渋滞</b> にチェックを入れると、2 m ControlPoint 上で追い越し不可・接触ゼロのまま連なり待機する車両とタイムチャート上の待機区間だけを強調し、下の <b>待機・渋滞の内訳</b> で車種別％と主な渋滞箇所を確認できます。</li>
        </ol>
      </div>
      <div class="guide-card">
        <h2>2. マウス操作と主なボタン</h2>
        <ul class="guide-list">
          <li><span class="guide-key">3D表示</span><span>左ドラッグで回転、右ドラッグで平行移動、マウスホイールで拡大縮小できます。</span></li>
          <li><span class="guide-key">視点ボタン（5種）</span><span>3D画面の左上：工場全体、倉庫・シャッター、FUSER・CONV、DLP・IMAGE、HAN_C棚へ即座に移動します。</span></li>
          <li><span class="guide-key">ACR / CTU / AGV / AMM</span><span>画面の右上：車種ごとの表示 / 非表示を切り替え、特定車種だけを追跡できます。</span></li>
          <li><span class="guide-key">2D平面図</span><span>車両アイコンをクリックすると、右欄の <b>選択中の車両</b> に座標・積載箱数・現在の作業を表示します。</span></li>
          <li><span class="guide-key">1直平均 / 累計</span><span>円グラフ横のボタン：1直全体の平均稼働率と、07:45から現在時刻までの累計稼働率を切り替えます。</span></li>
          <li><span class="guide-key">停止時点へ</span><span>赤いボタンは欠品停止がある案（例：ACR 1 + CTU 1）のみ有効です。押すと初回停止時刻へ移動します。</span></li>
        </ul>
      </div>
      <div class="guide-card">
        <h2>3. 車両状態・STD棚の色分け</h2>
        <table class="guide-table"><tbody>
          <tr><th><span class="swatch" style="display:inline-block;background:var(--st-loaded)"></span> 黄（実車走行）</th><td>実箱を載せてライン側へ搬送中（またはACRが棚から出庫搬送中）。</td></tr>
          <tr><th><span class="swatch" style="display:inline-block;background:var(--st-empty)"></span> 橙（空車走行）</th><td>倉庫へ帰還中（空箱回収を含む）または次の積込場所へ移動中。</td></tr>
          <tr><th><span class="swatch" style="display:inline-block;background:var(--st-blocked)"></span> 青（待機・渋滞）</th><td>片道1車線での先行車待ち、シャッター通過待ち、またはCTU小停止の復旧中。</td></tr>
          <tr><th><span class="swatch" style="display:inline-block;background:var(--st-load)"></span> 紫（積込・供給）</th><td>STD棚での交換、テーブル下の空箱回収、昇降作業、またはピッキング待機中。</td></tr>
          <tr><th><span class="swatch" style="display:inline-block;background:var(--st-charge)"></span> 緑（充電中）</th><td>Total layout.2 記載の3箇所の充電ポイントで各20秒充電：<b>青丸C（CTU・EV左側）</b>、<b>緑丸A（AMM・EV左側下方）</b>、<b>黄丸A（AGV・EV右側シャッター横）</b>。</td></tr>
          <tr><th><span class="swatch" style="display:inline-block;background:var(--st-idle)"></span> 灰（待機・空き）</th><td>次の供給指示を待っている空き状態。</td></tr>
          <tr><th>STD棚の色（負荷）</th><td>1直あたりの供給箱数：緑（10未満）、黄（10～25）、橙（25～50）、赤（50箱/直以上）。</td></tr>
        </tbody></table>
      </div>
      <div class="guide-card">
        <h2>4. 集計表の各列の見方</h2>
        <table class="guide-table"><tbody>
          <tr><th>ACR/CTU/AGV/AMM</th><td>各案に配置した車種ごとの車両台数。</td></tr>
          <tr><th>ACR / CTU / AGV / AMM %</th><td>1直のうち稼働している割合（走行・荷役・充電・待機を含む）。安全目安は80%以下です。</td></tr>
          <tr><th>車種（待機）</th><td>対象車種の状態内訳バー。右の数値はそのうち待機・渋滞・小停止が占める割合です。</td></tr>
          <tr><th>AGV(箱/回)</th><td>AGV 1周あたりの平均混載箱数（別工程のみ最大3箱）。</td></tr>
          <tr><th>AMM(個/回)</th><td>AMM 1周あたりのセルコン平均搬送個数（HAN-CON 1箱内に最大5または6個）。</td></tr>
          <tr><th>CTU待ち(95%)</th><td>オリコン供給要求のうち95%がこの時間以内にラインへ供給完了します。</td></tr>
          <tr><th>シャッター(往復)</th><td>共用シャッターの1時間あたり通過回数（出庫・帰還の往復合計）。</td></tr>
          <tr><th>ライン停止(5直)</th><td>5直連続稼働あたりの平均欠品回数と、5回試行中で停止が発生した回数。</td></tr>
        </tbody></table>
      </div>
      <div class="guide-card full">
        <h2>5. 推奨の確認手順（約2分）</h2>
        <ol class="guide-steps">
          <li><b>推奨案の動きを確認（45秒）：</b>初期表示の <b>案B（推奨）：59台</b> のまま <b>3D表示</b> で倍率 <b>60x</b>・<b>再生</b> を押します。<b>待機・渋滞</b> にチェックを入れると、AGVの100秒/箱停車による DLP・CONVEYING・FUSER 中央通路の連なり待ちと、AGV 300秒混載待ちを即座に区別できます。</li>
          <li><b>台数不足ケースを確認（30秒）：</b><b>案の選択</b> を <b>比較用 FUSER 23品番：ACR 1 + CTU 1（ライン停止あり）</b> に切り替え、赤い <b>停止時点へ</b> を押すと、初回停止時刻 <b>11,155秒</b>（STD15・品番 3V2ND25730）へ移動します。</li>
          <li><b>集計表で条件を比較（45秒）：</b><b>集計表</b> タブの表1で <b>51台・59台・66台</b> および旧構成（19台）を比較します。入庫量やCTU不具合率の影響は、表2の <b>ACR入庫量</b>・<b>CTU稼働率・充電</b> タブで確認できます。</li>
        </ol>
        <p class="table-note">注記：本ファイルは事前計算済みデータを内蔵したオフライン表示用です。条件変更時は <code>mo-phong-des/des_engine.py</code> を更新し、<code>des_engine.py</code> と <code>build_replay.py</code> を再実行してください。</p>
      </div>
    </div>`;
    return;
  }
  el.innerHTML = `<div class="guide-grid">
    <div class="guide-card">
      <h2>1. Cách mở và chạy nhanh (30 giây)</h2>
      <ol class="guide-steps">
        <li>Ở ô <b>Phương án</b> trên thanh đầu trang, chọn gói xe muốn xem (mặc định đang mở sẵn <b>Gói B đề xuất: 59 xe</b>).</li>
        <li>Chọn chế độ <b>Xem 3D</b> (đúng tỷ lệ 1:1 <code>Total layout.2</code>: kho AMS 8 dãy dọc + 2 băng tải dọc, kệ kho thường, 3 điểm sạc và 4 line chạy xuyên giữa) hoặc <b>Sơ đồ 2D</b> (nhẹ máy, dễ soi vị trí xe).</li>
        <li>Bấm nút xanh <b>Chạy</b> ở thanh điều khiển bên dưới (hoặc phím <b>Space</b>). Chọn tốc độ <b>30x</b> đến <b>180x</b> để thấy xe nối đuôi trên mạng ControlPoint 2 m (tuyệt đối không xuyên nhau).</li>
        <li>Tích vào ô <b>Chờ đường / kẹt</b> ở khung <b>Ý nghĩa màu sắc</b> bên phải để làm nổi bật riêng các xe đang bị chờ trên bản đồ 2D/3D và lịch trình Gantt, đồng thời xem chi tiết <b>% kẹt đường, chờ gom 300 s, lỗi nhỏ CTU</b> và Top đoạn đường tắc nặng nhất ở khung ngay bên dưới.</li>
      </ol>
    </div>
    <div class="guide-card">
      <h2>2. Thao tác chuột và các nút chính</h2>
      <ul class="guide-list">
        <li><span class="guide-key">Xem 3D</span><span>Kéo chuột trái để xoay góc nhìn. Kéo chuột phải để trượt bản đồ. Cuộn con lăn chuột để phóng to hoặc thu nhỏ.</span></li>
        <li><span class="guide-key">5 nút góc nhìn</span><span>Nằm góc trên bên trái khung 3D: bấm để đưa camera về Toàn xưởng, Kho và cửa cuốn, nhánh FUSER và CONV, nhánh DLP và IMAGE, hoặc Kệ HAN-C.</span></li>
        <li><span class="guide-key">ACR / CTU / AGV / AMM</span><span>Nằm góc trên bên phải: bấm để ẩn hoặc hiện từng loại xe khi muốn soi riêng một đội.</span></li>
        <li><span class="guide-key">Sơ đồ 2D</span><span>Bấm trực tiếp vào một hình tròn xe bất kỳ để xem tọa độ, số thùng đầy/rỗng và việc xe đang làm ở khung <b>Xe đang chọn</b>.</span></li>
        <li><span class="guide-key">Cả ca / Từ đầu ca</span><span>Nút cạnh 4 biểu đồ tròn: chuyển đổi giữa tỷ lệ chạy tính cho cả ca 7,6 giờ và tỷ lệ tính dồn từ 07:45 đến đúng giờ hiện tại.</span></li>
        <li><span class="guide-key">Đến lúc dừng line</span><span>Nút màu đỏ chỉ sáng ở phương án bị thiếu hàng (ví dụ: 1 ACR + 1 CTU). Bấm vào sẽ nhảy thẳng tới đúng giây dây chuyền dừng đầu tiên.</span></li>
      </ul>
    </div>
    <div class="guide-card">
      <h2>3. Ý nghĩa màu trên xe và trên giá STD</h2>
      <table class="guide-table"><tbody>
        <tr><th><span class="swatch" style="display:inline-block;background:var(--st-loaded)"></span> Vàng (Đang chở hàng)</th><td>Xe đang mang thùng linh kiện đầy ra line (hoặc ACR đang lấy hàng từ kệ).</td></tr>
        <tr><th><span class="swatch" style="display:inline-block;background:var(--st-empty)"></span> Cam (Chạy không tải)</th><td>Xe đang quay về kho (có thể kèm vỏ rỗng) hoặc đi đón thùng mới.</td></tr>
        <tr><th><span class="swatch" style="display:inline-block;background:var(--st-blocked)"></span> Xanh dương (Chờ đường)</th><td>Xe đang dừng chờ xe phía trước trên đường 1 chiều, chờ qua cửa cuốn hoặc xử lý lỗi nhỏ.</td></tr>
        <tr><th><span class="swatch" style="display:inline-block;background:var(--st-load)"></span> Tím (Lấy / giao thùng)</th><td>Xe đang đổi thùng tại giá STD, lấy vỏ gầm bàn, nâng hạ hoặc chờ soạn hàng.</td></tr>
        <tr><th><span class="swatch" style="display:inline-block;background:var(--st-charge)"></span> Xanh lá (Đang sạc)</th><td>Xe sạc 20 giây mỗi vòng đúng tại 3 điểm sạc khoanh đỏ trên <b>Total layout.2</b>: <b>vòng xanh dương C (CTU, trái EV)</b>, <b>vòng xanh lá A (AMM, dưới trái EV cạnh 4 Cellcon Rack)</b> và <b>vòng vàng A (AGV, trên phải EV sát cửa cuốn)</b>.</td></tr>
        <tr><th><span class="swatch" style="display:inline-block;background:var(--st-idle)"></span> Xám (Nghỉ tại bãi)</th><td>Xe rảnh, đang chờ lệnh gọi hàng mới.</td></tr>
        <tr><th>Màu ô giá STD</th><td>Lượng thùng giá STD đó nhận trong 1 ca: xanh lá (dưới 10), vàng (10 đến 25), cam (25 đến 50), đỏ (từ 50 thùng/ca trở lên).</td></tr>
      </tbody></table>
    </div>
    <div class="guide-card">
      <h2>4. Cách đọc các cột trong tab Bảng số liệu</h2>
      <table class="guide-table"><tbody>
        <tr><th>ACR/CTU/AGV/AMM</th><td>Số lượng từng loại xe trong phương án đang xét.</td></tr>
        <tr><th>ACR / CTU / AGV / AMM %</th><td>Phần trăm thời gian xe phải làm việc trong ca (gồm cả chạy, giao nhận, sạc và chờ đường). Nên giữ từ 80% trở xuống để có độ dư an toàn.</td></tr>
        <tr><th>Loại xe (chờ)</th><td>Thanh màu chia tỷ lệ thời gian của loại xe đang theo dõi; con số bên cạnh là riêng phần % bị chờ đường hoặc dừng lỗi nhỏ.</td></tr>
        <tr><th>AGV (th/ch)</th><td>Số thùng ngoài Oricon trung bình 1 xe AGV chở được trong mỗi chuyến đi (tối đa 3 thùng khác công đoạn).</td></tr>
        <tr><th>AMM (hộp/ch)</th><td>Số hộp nhỏ Cellcon trung bình 1 xe AMM chở mỗi chuyến (tối đa 5 hoặc 6 hộp trong 1 thùng HAN-CON).</td></tr>
        <tr><th>Chờ CTU (95%)</th><td>95% số lần gọi thùng Oricon sẽ nhận được hàng trong khoảng thời gian này (tính từ lúc phát lệnh đến khi CTU giao xong).</td></tr>
        <tr><th>Cửa cuốn (2 chiều)</th><td>Tổng số lượt xe đi qua cửa cuốn chung mỗi giờ, đã cộng cả lượt ra xưởng lẫn lượt về kho.</td></tr>
        <tr><th>Dừng line (5 ca)</th><td>Số lần thiếu hàng trung bình trong 5 ca liên tiếp, kèm số lượt bị dừng trên tổng 5 lượt chạy thử (mục tiêu là Không dừng).</td></tr>
      </tbody></table>
    </div>
    <div class="guide-card full">
      <h2>5. Gợi ý trình tự xem nhanh (khoảng 2 phút)</h2>
      <ol class="guide-steps">
        <li><b>Xem phương án đề xuất (45 giây):</b> Giữ nguyên <b>Gói B (Đề xuất): 59 xe</b> ở tab <b>Xem 3D</b> hoặc <b>Sơ đồ 2D</b>, bấm tốc độ <b>60x</b> rồi bấm <b>Chạy</b>. Tích vào ô <b>Chờ đường / kẹt</b> để nhìn rõ dòng xe nối đuôi sau AGV dừng 100 s/thùng dọc hành lang giữa DLP, CONVEYING và FUSER (tuyệt đối 0 xe xuyên nhau).</li>
        <li><b>Xem ví dụ bị thiếu xe (30 giây):</b> Đổi ô <b>Phương án</b> sang <b>Thử đối chiếu 23 mã FUSER: 1 ACR + 1 CTU (bị dừng line)</b>, rồi bấm nút đỏ <b>Đến lúc dừng line</b>. Thanh thời gian nhảy thẳng tới giây <b>11.155</b> (mã 3V2ND25730 ở STD15 hết hàng).</li>
        <li><b>Mở bảng so sánh điều kiện (45 giây):</b> Chuyển sang tab <b>Bảng số liệu</b>. Bảng 1 so sánh ngay 3 gói <b>51, 59 và 66 xe</b> cùng cấu hình nháp cũ (19 xe). Khi cần xem rõ lý do số ACR đổi từ 9 lên 18 xe hoặc ảnh hưởng lỗi CTU, bấm vào hai thẻ <b>Nhập kho ACR</b> và <b>Tỷ lệ lỗi và sạc CTU</b> ở bảng 2.</li>
      </ol>
      <p class="table-note">Lưu ý: File này hiển thị lại kết quả đã chạy sẵn từ máy (không cần mạng internet). Khi phòng PTHTCT chốt số nhập kho, tỷ lệ lỗi CTU hoặc vị trí bãi AGV mới, cập nhật tham số trong file <code>mo-phong-des/des_engine.py</code> rồi chạy lại <code>des_engine.py</code> và <code>build_replay.py</code> để xuất bản HTML mới.</p>
    </div>
  </div>`;
}

function applyLanguage(lang, rerender = true) {
  currentLang = lang === 'ja' ? 'ja' : 'vi';
  try { localStorage.setItem('ams_replay_lang', currentLang); } catch (_err) { /* ignore private storage error */ }
  document.documentElement.lang = currentLang;
  const ui = tUI();
  document.title = ui.docTitle;
  document.getElementById('btn-lang-vi').setAttribute('aria-pressed', currentLang === 'vi' ? 'true' : 'false');
  document.getElementById('btn-lang-ja').setAttribute('aria-pressed', currentLang === 'ja' ? 'true' : 'false');
  document.getElementById('brand-title').textContent = ui.brandTitle;
  document.getElementById('brand-sub').textContent = ui.brandSub;
  document.getElementById('lbl-scenario').textContent = ui.lblScenario;
  document.getElementById('tab-3d').textContent = ui.tab3d;
  document.getElementById('tab-2d').textContent = ui.tab2d;
  document.getElementById('tab-analytics').textContent = ui.tabAnalytics;
  document.getElementById('tab-guide').textContent = ui.tabGuide;
  document.getElementById('fb-title').textContent = ui.fbTitle;
  document.getElementById('fb-desc').innerHTML = ui.fbDesc;
  document.getElementById('btn-switch-2d').textContent = ui.btnSwitch2d;
  document.querySelectorAll('#cam-presets [data-cam]').forEach(btn => {
    const k = btn.dataset.cam;
    if (ui.cams[k]) btn.textContent = ui.cams[k];
  });
  document.querySelectorAll('#fleet-filters [data-fleet]').forEach(btn => {
    btn.title = ui.fleetTitle(btn.dataset.fleet);
  });
  document.getElementById('lbl-kpi-total').textContent = ui.lblKpiTotal;
  document.getElementById('lbl-kpi-stop').textContent = ui.lblKpiStop;
  document.getElementById('lbl-kpi-door').textContent = ui.lblKpiDoor;
  document.getElementById('lbl-kpi-moving').textContent = ui.lblKpiMoving;
  document.getElementById('hdr-util').textContent = ui.hdrUtil;
  const donutBtn = document.getElementById('btn-donut-mode');
  donutBtn.textContent = donutCumMode ? ui.donutCum : ui.donutAll;
  donutBtn.title = ui.donutTitle;
  document.getElementById('hdr-legend').textContent = ui.hdrLegend;
  document.getElementById('btn-state-all').textContent = ui.btnStateAll;
  document.getElementById('hdr-blocking').textContent = ui.hdrBlocking;
  document.querySelectorAll('#legend-grid .legend-item').forEach((item, idx) => {
    const labelSpan = item.querySelector('span:last-child');
    if (labelSpan && ui.legendItems[idx]) labelSpan.textContent = ui.legendItems[idx];
  });
  syncLegendFilterUI();
  document.getElementById('hdr-inspector').textContent = ui.hdrInspector;
  const playBtn = document.getElementById('btn-play');
  playBtn.textContent = playing ? ui.btnPause : ui.btnPlay;
  playBtn.title = ui.btnPlayTitle;
  document.getElementById('btn-reset').textContent = ui.btnReset;
  const jumpBtn = document.getElementById('btn-jump-stop');
  jumpBtn.textContent = ui.btnJumpStop;
  jumpBtn.title = ui.btnJumpTitle;
  document.getElementById('hdr-gantt').textContent = ui.hdrGantt;
  stageTipEl.textContent = activeView === '2d' ? ui.tip2d : ui.tip3d;
  document.getElementById('hdr-sens').textContent = ui.hdrSens;
  document.getElementById('lead-sens').textContent = ui.leadSens;
  for (const [id, txt] of Object.entries(ui.stabs)) {
    const b = document.getElementById(id);
    if (b) b.textContent = txt;
  }
  populateScenarioSelect();
  populateAnalytics();
  renderGuide();
  if (threeOk) update3DLabels();
  if (!threeOk) document.getElementById('hud-activity').textContent = ui.webglErrHud;
  if (rerender) renderFrame();
}

document.querySelectorAll('[data-lang]').forEach(btn => {
  btn.addEventListener('click', () => applyLanguage(btn.dataset.lang, true));
});

document.querySelectorAll('#legend-grid input[type="checkbox"]').forEach(cb => {
  cb.addEventListener('change', () => {
    const idx = Number(cb.dataset.stateIdx);
    if (cb.checked) selectedStates.add(idx);
    else selectedStates.delete(idx);
    syncLegendFilterUI();
    renderFrame();
  });
});

document.getElementById('btn-state-all').addEventListener('click', () => {
  selectedStates.clear();
  syncLegendFilterUI();
  renderFrame();
});

init3D();
applyLanguage(currentLang, false);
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
