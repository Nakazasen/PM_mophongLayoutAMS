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
  - bao-cao/replay_des_4lines.html (100% self-contained, file:/// double-click ready)
"""

from __future__ import annotations

import base64
import gzip
import json
import re
import sys
from pathlib import Path

_ROOT_STR = str(Path(__file__).resolve().parent.parent)
_DES_STR = str(Path(__file__).resolve().parent)
for _p in (_ROOT_STR, _DES_STR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import des_engine as de  # noqa: E402
import project_paths as pp  # noqa: E402

DES_DIR = pp.DES_DIR
ROOT_DIR = pp.ROOT_DIR
ASSETS_DIR = pp.ASSETS_DIR

REPORT_PATH = pp.DES_REPORT_JSON
TRACES_GZ_PATH = pp.DES_TRACES_GZ
TRACES_PATH = pp.DES_TRACES_JSON
OUT_HTML = pp.REPLAY_HTML

GLB_FILES = (
    "acr.glb",
    "ctu.glb",
    "amm.glb",
    "agv.glb",
    "oricon_box.glb",
    "oricon_empty_box.glb",
    "cellcon_box.glb",
    "non_oricon_carton.glb",
    "agv_blue_box.glb",
    "workbench_3tier.glb",
    "std_rack.glb",
    "ams_rack_5tier.glb",
    "conveyor_seg.glb",
    "han_c_rack.glb",
    "cellcon_rack_12tier.glb",
    "cell_in_robot.glb",
    "cellcon_sorter.glb",
    "oricon_gate.glb",
    "gia_ori_rack.glb",
    "operator.glb",
)

SVG_FILES = (
    "acr_top.svg",
    "ctu_top.svg",
    "amm_top.svg",
    "agv_top.svg",
)


def _safe_json(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def _gzip_b64_json(obj: object) -> str:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(gzip.compress(raw, compresslevel=9)).decode("ascii")


def _load_assets() -> tuple[dict[str, str], dict[str, str], str, str]:
    glbs: dict[str, str] = {}
    for name in GLB_FILES:
        p = ASSETS_DIR / name
        if not p.exists():
            raise FileNotFoundError(f"Missing 3D asset: {p}")
        glbs[name] = base64.b64encode(gzip.compress(p.read_bytes(), compresslevel=9)).decode("ascii")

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
  max-inline-size: 100%;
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
  padding: 7px 10px;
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
  grid-template-columns: minmax(0, 1fr) 356px;
  gap: 8px;
  align-items: stretch;
}
.stage-card {
  position: relative;
  background: #bfd0e2;
  border: 1px solid var(--border);
  border-radius: 8px;
  overflow: hidden;
  block-size: clamp(560px, 64vh, 660px);
}
.stage-card:fullscreen,
.stage-card.is-fullscreen {
  position: fixed;
  inset: 0;
  z-index: 90;
  inline-size: 100vw;
  block-size: 100vh;
  border-radius: 0;
  border: 0;
}
.stage-card:focus:not(:focus-visible) { outline: none; }
.stage-card:fullscreen .hud-bottom,
.stage-card.is-fullscreen .hud-bottom {
  inset-block-end: 62px;
}
.stage-card:fullscreen .matecon-pop,
.stage-card.is-fullscreen .matecon-pop {
  inset-block-end: 96px;
}
.stage-card:fullscreen .station-pop,
.stage-card.is-fullscreen .station-pop {
  inline-size: min(650px, calc(100% - 24px));
  max-block-size: calc(100% - 140px);
}
body.is-clean-view {
  overflow: hidden;
}
body.is-clean-view .topbar,
body.is-clean-view .main-panel:not(#panel-sim),
body.is-clean-view .side-panel,
body.is-clean-view .playback-bar,
body.is-clean-view .gantt-card,
body.is-clean-view #floating-tip,
body.is-clean-view #donut-tip {
  display: none !important;
}
body.is-clean-view .stage-card {
  position: fixed;
  inset: 0;
  z-index: 95;
  inline-size: 100vw;
  block-size: 100vh;
  border-radius: 0;
  border: 0;
}
body.is-clean-view .stage-card .hud-top,
body.is-clean-view .stage-card .hud-bottom,
body.is-clean-view .stage-card .fs-playback-bar,
body.is-clean-view .stage-card .stage-seek-toast,
body.is-clean-view .stage-card .station-pop,
body.is-clean-view .stage-card .matecon-pop,
body.is-clean-view .stage-card #labels-3d,
body.is-clean-view .stage-card #measure-labels-3d {
  display: none !important;
}
.clean-toggle-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.clean-toggle-btn .sw-track,
.clean-restore-btn .sw-track {
  position: relative;
  display: inline-flex;
  align-items: center;
  inline-size: 24px;
  block-size: 13px;
  border-radius: 999px;
  background: #cbd5e1;
  flex-shrink: 0;
}
.clean-toggle-btn .sw-thumb,
.clean-restore-btn .sw-thumb {
  position: absolute;
  inset-inline-start: 2px;
  inline-size: 9px;
  block-size: 9px;
  border-radius: 50%;
  background: #ffffff;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.35);
}
.clean-toggle-btn[aria-pressed="true"] .sw-track,
.clean-restore-btn .sw-track {
  background: #0284c7;
}
.clean-toggle-btn[aria-pressed="true"] .sw-thumb,
.clean-restore-btn .sw-thumb {
  transform: translateX(11px);
}
.clean-view-bar {
  display: none;
  position: absolute;
  inset-block-start: 12px;
  inset-inline-end: 12px;
  z-index: 30;
  align-items: center;
  gap: 6px;
  padding: 4px;
  border-radius: 999px;
  border: 1px solid rgba(148, 163, 184, 0.55);
  background: rgba(15, 23, 42, 0.84);
  color: #f8fafc;
  box-shadow: 0 6px 20px rgba(15, 23, 42, 0.30);
  opacity: 0.86;
  user-select: none;
}
body.is-clean-view .stage-card .clean-view-bar:not([hidden]) {
  display: inline-flex;
}
.clean-view-bar:focus-within {
  opacity: 1;
  background: rgba(15, 23, 42, 0.92);
  border-color: rgba(147, 197, 253, 0.8);
}
.clean-cam-group {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.clean-cam-group[hidden],
.clean-bar-sep[hidden],
.clean-restore-btn[hidden] {
  display: none !important;
}
.clean-bar-sep {
  display: inline-block;
  inline-size: 0;
  block-size: 16px;
  border-inline-start: 1px solid rgba(148, 163, 184, 0.45);
  margin-inline: 1px;
  flex-shrink: 0;
}
.clean-cam-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-inline-size: 28px;
  min-block-size: 28px;
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid transparent;
  background: rgba(255, 255, 255, 0.08);
  color: #e2e8f0;
  font: inherit;
  font-size: 12px;
  font-weight: 700;
  line-height: 1;
  white-space: nowrap;
  cursor: pointer;
}
.clean-cam-btn[aria-pressed="true"] {
  background: #0284c7;
  color: #ffffff;
  border-color: #bae6fd;
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.22);
}
.clean-cam-btn.is-tour-active[aria-pressed="true"] {
  background: #059669;
  border-color: #a7f3d0;
}
.veh-cam-dock {
  display: none;
  position: absolute;
  inset-block-end: 46px;
  inset-inline-start: 50%;
  transform: translateX(-50%);
  z-index: 30;
  align-items: center;
  flex-wrap: nowrap;
  inline-size: max-content;
  gap: 4px;
  padding: 5px 7px;
  border-radius: 999px;
  border: 1px solid rgba(148, 163, 184, 0.58);
  background: rgba(15, 23, 42, 0.88);
  color: #f8fafc;
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.34);
  user-select: none;
  max-inline-size: calc(100% - 20px);
  overflow-x: auto;
}
.stage-card .veh-cam-dock:not([hidden]) {
  display: inline-flex;
}
.stage-card:fullscreen .veh-cam-dock:not([hidden]),
.stage-card.is-fullscreen .veh-cam-dock:not([hidden]) {
  inset-block-end: 62px;
}
body.is-clean-view .stage-card .veh-cam-dock:not([hidden]) {
  display: inline-flex;
  inset-block-start: 52px;
  inset-inline-end: 12px;
  inset-block-end: auto;
  inset-inline-start: auto;
  transform: none;
}
.vcam-group {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}
.vcam-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-inline-size: 26px;
  min-block-size: 26px;
  padding: 3px 8px;
  border-radius: 999px;
  border: 1px solid transparent;
  background: rgba(255, 255, 255, 0.09);
  color: #e2e8f0;
  font: inherit;
  font-size: 11.5px;
  font-weight: 700;
  line-height: 1;
  white-space: nowrap;
  cursor: pointer;
}
.vcam-btn[aria-pressed="true"] {
  background: #0284c7;
  color: #ffffff;
  border-color: #bae6fd;
}
.vcam-btn[data-vcam-pov="1st"][aria-pressed="true"] {
  background: #7c3aed;
  border-color: #ddd6fe;
}
.vcam-btn:hover {
  background: rgba(255, 255, 255, 0.20);
  color: #ffffff;
}
.vcam-btn[aria-pressed="true"]:hover {
  filter: brightness(1.08);
}
.vcam-veh-lbl {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 0 6px;
  font-size: 11.5px;
  font-weight: 700;
  color: #f8fafc;
  white-space: nowrap;
}
.vcam-state-dot {
  display: inline-block;
  inline-size: 7px;
  block-size: 7px;
  border-radius: 50%;
  background: #10b981;
  flex-shrink: 0;
}
.vcam-sep {
  display: inline-block;
  inline-size: 0;
  block-size: 15px;
  border-inline-start: 1px solid rgba(148, 163, 184, 0.42);
  margin-inline: 2px;
  flex-shrink: 0;
}
.vcam-close {
  min-inline-size: 26px;
  padding: 3px 7px;
  color: #cbd5e1;
}
.vcam-close:hover {
  background: rgba(239, 68, 68, 0.32);
  color: #ffffff;
}
.clean-cam-ic {
  inline-size: 13px;
  block-size: 13px;
  flex-shrink: 0;
  opacity: 0.92;
}
.clean-kbd {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-inline-size: 15px;
  block-size: 15px;
  padding: 0 3px;
  border-radius: 4px;
  border: 1px solid rgba(226, 232, 240, 0.35);
  background: rgba(15, 23, 42, 0.36);
  color: inherit;
  font-family: inherit;
  font-size: 10px;
  font-weight: 700;
  line-height: 1;
}
.clean-restore-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-inline-size: 28px;
  min-block-size: 28px;
  padding: 4px 10px 4px 7px;
  border-radius: 999px;
  border: 1px solid transparent;
  background: transparent;
  color: #f8fafc;
  font: inherit;
  font-size: 12px;
  font-weight: 700;
  line-height: 1;
  white-space: nowrap;
  cursor: pointer;
  user-select: none;
}
.clean-cam-btn:focus-visible,
.clean-restore-btn:focus-visible {
  outline: 2px solid #93c5fd;
  outline-offset: 2px;
}
@media (hover: hover) {
  .clean-view-bar:hover {
    opacity: 1;
    background: rgba(15, 23, 42, 0.92);
    border-color: rgba(147, 197, 253, 0.8);
  }
  .clean-cam-btn:hover {
    background: rgba(255, 255, 255, 0.18);
    color: #ffffff;
  }
  .clean-cam-btn[aria-pressed="true"]:hover {
    background: #0369a1;
  }
  .clean-restore-btn:hover {
    background: rgba(255, 255, 255, 0.12);
    border-color: rgba(147, 197, 253, 0.5);
  }
}
@media (pointer: coarse) {
  .clean-cam-btn,
  .clean-restore-btn {
    min-inline-size: 36px;
    min-block-size: 36px;
    padding-inline: 12px;
  }
}
@media (forced-colors: active) {
  .clean-view-bar {
    border: 1px solid ButtonText;
    background: Canvas;
    color: ButtonText;
  }
  .clean-cam-btn,
  .clean-restore-btn {
    border: 1px solid ButtonText;
    color: ButtonText;
  }
  .clean-cam-btn[aria-pressed="true"] {
    background: Highlight;
    color: HighlightText;
    border-color: Highlight;
  }
  .clean-bar-sep {
    border-inline-start-color: ButtonText;
  }
}
@media (prefers-reduced-motion: no-preference) {
  .clean-toggle-btn .sw-track,
  .clean-restore-btn .sw-track { transition: background 0.16s ease; }
  .clean-toggle-btn .sw-thumb,
  .clean-restore-btn .sw-thumb { transition: transform 0.16s ease; }
  .clean-view-bar { transition: opacity 0.16s ease; }
}
#view-3d, #view-2d {
  position: absolute;
  inset: 0;
  inline-size: 100%;
  block-size: 100%;
}
#view-3d canvas {
  display: block;
  inline-size: 100%;
  block-size: 100%;
}
.labels-3d-layer {
  position: absolute;
  inset: 0;
  pointer-events: none;
  overflow: hidden;
  z-index: 4;
}
.labels-3d-leaders {
  position: absolute;
  inset: 0;
  inline-size: 100%;
  block-size: 100%;
  pointer-events: none;
  overflow: visible;
  z-index: 0;
}
.lbl-3d {
  position: absolute;
  left: 0;
  top: 0;
  z-index: 1;
  transform: translate(-50%, -50%);
  padding: 2px 7px;
  border-radius: 4px;
  font-family: var(--font-sans);
  font-size: 11px;
  font-weight: 700;
  line-height: 1.25;
  white-space: nowrap;
  letter-spacing: 0.01em;
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.22);
  border: 1px solid rgba(148, 163, 184, 0.72);
  will-change: transform;
  user-select: none;
}
.lbl-3d.is-line {
  z-index: 2;
  background: rgba(15, 23, 42, 0.90);
  color: #f8fafc;
  font-size: 11.5px;
  padding: 3px 9px;
  border-color: rgba(148, 163, 184, 0.85);
  pointer-events: auto;
  cursor: pointer;
}
.lbl-3d.is-line:hover { background: var(--accent); border-color: #ffffff; }
.lbl-3d.is-zone {
  background: rgba(30, 41, 59, 0.84);
  color: #f8fafc;
  font-size: 10.2px;
}
.lbl-3d.is-matecon {
  background: rgba(15, 23, 42, 0.90);
  color: #f8fafc;
  font-size: 10px;
  pointer-events: auto;
  cursor: pointer;
}
.lbl-3d.is-matecon.is-mc-acr { border-color: #a855f7; }
.lbl-3d.is-matecon.is-mc-ctu { border-color: #38bdf8; }
.lbl-3d.is-matecon:hover { background: var(--accent); border-color: #ffffff; }
.matecon-pop {
  position: absolute;
  inset-inline-start: 10px;
  inset-block-end: 42px;
  z-index: 16;
  inline-size: min(355px, calc(100% - 20px));
  background: rgba(255, 255, 255, 0.97);
  border: 1px solid var(--border);
  border-radius: 8px;
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.22);
  padding: 10px 12px;
  font-size: 11.5px;
  color: var(--ink);
  backdrop-filter: blur(4px);
}
.matecon-pop-hdr {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-block-end: 6px;
}
.matecon-pop-title {
  font-weight: 800;
  font-size: 12.2px;
  display: flex;
  align-items: center;
  gap: 6px;
}
.matecon-pill {
  font-size: 10px;
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 999px;
  color: #ffffff;
}
.matecon-close {
  border: 1px solid var(--border);
  background: var(--surface-alt);
  color: var(--ink);
  border-radius: 5px;
  inline-size: 22px;
  block-size: 22px;
  line-height: 1;
  cursor: pointer;
  font-weight: 700;
}
.matecon-close:hover { background: var(--accent-soft); }
.matecon-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 4px;
  margin: 6px 0;
}
.matecon-stat {
  background: var(--surface-alt);
  border: 1px solid var(--border-soft);
  border-radius: 5px;
  padding: 3px 6px;
  font-size: 10.5px;
}
.matecon-stat b { display: block; font-size: 12px; color: var(--ink); }
.matecon-meta {
  font-size: 10.8px;
  color: var(--muted);
  line-height: 1.4;
  margin: 4px 0 0;
}
.matecon-foot {
  margin-block-start: 7px;
  display: flex;
  justify-content: flex-end;
  gap: 6px;
}
.station-pop {
  position: absolute;
  inset-inline-end: 10px;
  inset-block-start: 42px;
  z-index: 17;
  inline-size: min(624px, calc(100% - 20px));
  max-block-size: calc(100% - 86px);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: rgba(255, 255, 255, 0.98);
  border: 1px solid #94a3b8;
  border-radius: 10px;
  box-shadow: 0 12px 30px rgba(15, 23, 42, 0.26);
  color: var(--ink);
  font-size: 13px;
  backdrop-filter: blur(5px);
}
.station-pop[hidden] { display: none !important; }
.st-pop-hdr {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 9px 12px 7px;
  border-bottom: 1px solid var(--border-soft);
  background: linear-gradient(180deg, #f8fafc 0%, #ffffff 100%);
}
.st-pop-title-wrap {
  display: flex;
  align-items: center;
  gap: 8px;
  min-inline-size: 0;
}
.st-k-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-inline-size: 40px;
  padding: 3px 9px;
  border-radius: 6px;
  background: #fef08a;
  border: 1.5px solid #ca8a04;
  color: #0f172a;
  font-weight: 800;
  font-size: 14px;
  letter-spacing: 0.01em;
  flex-shrink: 0;
}
.st-pop-title {
  min-inline-size: 0;
  line-height: 1.28;
}
.st-pop-title b {
  display: block;
  font-size: 14px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.st-pop-title span {
  display: block;
  font-size: 12px;
  color: var(--muted);
}
.st-pop-nav {
  display: flex;
  align-items: center;
  gap: 5px;
  flex-shrink: 0;
}
.st-nav-btn {
  border: 1px solid var(--border);
  background: var(--surface-alt);
  color: var(--ink);
  border-radius: 5px;
  padding: 2px 9px;
  block-size: 26px;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}
.st-nav-btn:hover { background: var(--accent-soft); border-color: var(--accent); }
.st-sum-strip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
  padding: 6px 12px 5px;
  background: #f8fafc;
  border-bottom: 1px solid var(--border-soft);
}
.st-clock-pill {
  font-family: ui-monospace, Consolas, monospace;
  font-size: 12px;
  font-weight: 700;
  color: #334155;
  background: #e2e8f0;
  padding: 2px 8px;
  border-radius: 4px;
}
.st-sum-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 700;
  border: 1px solid transparent;
}
.st-sum-pill.p-crit { background: #fef2f2; color: #b91c1c; border-color: #fca5a5; }
.st-sum-pill.p-warn { background: #fffbeb; color: #b45309; border-color: #fcd34d; }
.st-sum-pill.p-deliv { background: #ecfdf5; color: #047857; border-color: #6ee7b7; }
.st-sum-pill.p-ok { background: #f0fdf4; color: #15803d; border-color: #bbf7d0; }
.st-meta-bar {
  padding: 5px 12px 0;
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}
.st-meta-bar .std-rack-pill {
  font-size: 12px;
  padding: 2px 8px;
}
.st-filter-row {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  padding: 6px 12px 7px;
  border-bottom: 1px solid var(--border-soft);
}
.st-fchip {
  border: 1px solid var(--border);
  background: #ffffff;
  color: var(--ink);
  border-radius: 999px;
  padding: 3px 10px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.st-fchip:hover { border-color: var(--accent); background: #eff6ff; }
.st-fchip.is-on { background: #0f172a; color: #ffffff; border-color: #0f172a; }
.st-fchip.is-alert-on { background: #b45309; color: #ffffff; border-color: #92400e; }
.st-part-list {
  flex: 1 1 112px;
  min-block-size: 106px;
  overflow-y: auto;
  padding: 5px 11px;
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.st-part-card {
  border: 1px solid var(--border-soft);
  border-inline-start: 4px solid #16a34a;
  border-radius: 7px;
  padding: 7px 9px;
  background: #ffffff;
  cursor: pointer;
  transition: border-color 0.12s ease, box-shadow 0.12s ease;
}
.st-part-card:hover { border-color: #64748b; }
.st-part-card.is-sel {
  border-color: #2563eb;
  box-shadow: 0 0 0 1.5px rgba(37, 99, 235, 0.25);
}
.st-part-card.st-s1 { border-inline-start-color: #d97706; background: #fffbeb; }
.st-part-card.st-s2 { border-inline-start-color: #dc2626; background: #fef2f2; }
.st-part-card.st-s3 { border-inline-start-color: #059669; background: #ecfdf5; }
.st-pc-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}
.st-pc-id {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  min-inline-size: 0;
}
.st-part-code {
  font-family: ui-monospace, Consolas, monospace;
  font-weight: 800;
  font-size: 13.5px;
  color: var(--ink);
}
.st-mode-tag {
  font-size: 11.5px;
  font-weight: 800;
  padding: 1px 7px;
  border-radius: 4px;
  color: #ffffff;
}
.st-mode-tag.m-ctu { background: #0284c7; }
.st-mode-tag.m-agv { background: #d97706; }
.st-mode-tag.m-amm { background: #7c3aed; }
.st-trig-tag {
  font-size: 11.5px;
  font-weight: 700;
  padding: 1px 7px;
  border-radius: 4px;
  border: 1px solid #cbd5e1;
  background: #f1f5f9;
  color: #1e293b;
  white-space: nowrap;
}
.st-trig-tag.is-lean { background: #ecfeff; border-color: #67e8f9; color: #0e7490; }
.st-trig-tag.is-box { background: #eff6ff; border-color: #93c5fd; color: #1d4ed8; }
.st-slot-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 6px;
  margin-block-start: 5px;
  font-size: 12px;
  color: #1e293b;
}
.st-slot-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  border-radius: 4px;
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  font-weight: 700;
  color: #0f172a;
}
.st-jump-call {
  border: 1px solid #93c5fd;
  background: #eff6ff;
  color: #1d4ed8;
  border-radius: 4px;
  padding: 2px 9px;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
  white-space: nowrap;
}
.st-jump-call:hover { background: #dbeafe; border-color: #2563eb; }
.st-formula-box {
  margin-block-end: 5px;
  padding: 6px 9px;
  border-radius: 8px;
  background: #ffffff;
  border: 1px solid #cbd5e1;
  font-size: 12px;
  line-height: 1.38;
  color: #1e293b;
}
.st-formula-box b { color: #0f172a; }
.st-formula-box code {
  font-family: var(--font-mono);
  font-size: 12px;
  background: #f1f5f9;
  border: 1px solid #e2e8f0;
  padding: 0 4px;
  border-radius: 4px;
  color: #0f172a;
  word-break: break-word;
}
.st-f-sec + .st-f-sec {
  margin-block-start: 5px;
  padding-block-start: 5px;
  border-top: 1px dashed #cbd5e1;
}
.st-f-hdr {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  margin-block-end: 3px;
  font-size: 12.5px;
  font-weight: 800;
  color: #0f172a;
}
.st-f-badge {
  display: inline-block;
  font-size: 11.5px;
  font-weight: 700;
  padding: 1px 7px;
  border-radius: 999px;
  background: #eff6ff;
  border: 1px solid #93c5fd;
  color: #1d4ed8;
}
.st-f-badge.is-warn { background: #fffbeb; border-color: #fcd34d; color: #b45309; }
.st-f-step {
  margin-block: 2px;
  font-size: 12.2px;
  color: #1e293b;
}
.st-f-step .st-f-lbl {
  font-weight: 700;
  color: #334155;
}
.st-f-res {
  font-weight: 800;
  color: #1d4ed8;
}
.st-f-res.is-warn { color: #b45309; }
.lbl-3d.is-sku-pin {
  z-index: 6;
  background: rgba(14, 116, 144, 0.96);
  color: #ffffff;
  border-color: #67e8f9;
  font-size: 11.5px;
  padding: 2px 8px;
  box-shadow: 0 3px 10px rgba(14, 116, 144, 0.35);
}
.st-status-tag {
  font-size: 11.5px;
  font-weight: 800;
  padding: 2px 8px;
  border-radius: 999px;
  white-space: nowrap;
}
.st-status-tag.b-crit { background: #dc2626; color: #ffffff; }
.st-status-tag.b-warn { background: #f59e0b; color: #451a03; }
.st-status-tag.b-deliv { background: #059669; color: #ffffff; }
.st-status-tag.b-ok { background: #dcfce7; color: #166534; }
.st-pc-name {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  margin-block-start: 3px;
  font-size: 12px;
  color: var(--muted);
}
.st-pc-name span:first-child {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.st-bar-hdr {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 6px;
  margin-block-start: 5px;
  font-size: 12.5px;
  font-variant-numeric: tabular-nums;
}
.st-bar-hand { font-weight: 800; }
.st-bar-hand.c-crit { color: #b91c1c; }
.st-bar-hand.c-warn { color: #b45309; }
.st-bar-hand.c-deliv { color: #047857; }
.st-bar-hand.c-ok { color: #15803d; }
.st-bar-delta {
  font-size: 11.5px;
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 4px;
  margin-inline-start: 5px;
}
.st-bar-delta.is-neg { background: #fee2e2; color: #b91c1c; }
.st-bar-delta.is-zero { background: #fef3c7; color: #92400e; }
.st-bar-delta.is-pos { background: #e2e8f0; color: #334155; }
.st-bar-track {
  position: relative;
  block-size: 9px;
  margin: 4px 0 4px;
  background: linear-gradient(90deg, rgba(254, 243, 199, 0.95) 0%, rgba(254, 243, 199, 0.95) 35%, #e2e8f0 35%, #e2e8f0 100%);
  border-radius: 999px;
  overflow: visible;
}
.st-bar-fill {
  block-size: 100%;
  border-radius: 999px;
  transition: width 0.16s ease;
}
.st-bar-thresh {
  position: absolute;
  inset-block: -3px;
  inline-size: 2px;
  background: #92400e;
  border-radius: 1px;
  pointer-events: none;
}
.st-bar-thresh::before {
  content: '';
  position: absolute;
  inset-block-start: -3px;
  inset-inline-start: -2.5px;
  border-inline: 3.5px solid transparent;
  border-top: 4px solid #92400e;
}
.st-pc-foot {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #334155;
}
.st-veh-link {
  border: 1px solid #cbd5e1;
  background: #ffffff;
  color: #0f172a;
  border-radius: 4px;
  padding: 2px 7px;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}
.st-veh-link:hover { border-color: #2563eb; color: #1d4ed8; }
.st-pop-chart {
  border-top: 1px solid var(--border-soft);
  background: #f8fafc;
  padding: 6px 11px 7px;
  flex: 0 1 auto;
  min-block-size: 0;
  overflow-y: auto;
}
.st-pop-chart svg.sawtooth-svg {
  display: block;
  inline-size: 100%;
  block-size: auto;
}
.st-pop-chart-hdr {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  margin-block-end: 4px;
  font-size: 12.5px;
  font-weight: 700;
  color: var(--ink);
}
.st-pop-chart-btns {
  display: flex;
  gap: 5px;
}
.st-pop-empty {
  padding: 14px 8px;
  text-align: center;
  color: var(--muted);
  font-size: 12.5px;
}
.lbl-3d.is-door {
  background: rgba(154, 52, 18, 0.92);
  color: #fff7ed;
  border-color: #fdba74;
  font-size: 10.5px;
}
.lbl-3d.is-ev {
  background: #ffffff;
  color: var(--ink);
  border-color: var(--ink);
  font-size: 10px;
  padding: 1px 5px;
}
.lbl-3d.is-chg {
  font-size: 10.2px;
  border-color: rgba(255, 255, 255, 0.85);
}
.lbl-3d.is-alert {
  background: rgba(217, 119, 6, 0.95);
  color: #ffffff;
  border-color: #fef3c7;
  font-size: 10px;
  padding: 2px 6px;
  pointer-events: auto;
  cursor: pointer;
}
.lbl-3d.is-alert.is-crit {
  background: rgba(220, 38, 38, 0.96);
  border-color: #fee2e2;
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
.measure-bar {
  flex-basis: 100%;
  align-items: center;
  gap: 5px;
  border-color: #f97316;
  background: rgba(255, 251, 235, 0.96);
}
.measure-bar[hidden] { display: none !important; }
.measure-select {
  font: inherit;
  font-size: 11px;
  font-weight: 600;
  color: var(--ink);
  background: #ffffff;
  border: 1px solid var(--border);
  border-radius: 4px;
  padding: 2px 6px;
  max-width: 225px;
}
.measure-hint {
  font-size: 10.5px;
  font-weight: 600;
  color: #9a3412;
  margin-inline-start: 4px;
  font-family: var(--font-mono);
}
.measure-total {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 8px;
  border-radius: 999px;
  background: #065f46;
  color: #ffffff;
  border: 1px solid #34d399;
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 700;
  white-space: nowrap;
}
.measure-total[hidden] { display: none !important; }
.lbl-3d.is-meas-len {
  background: rgba(234, 88, 12, 0.96);
  color: #ffffff;
  border-color: #ffedd5;
  font-family: var(--font-mono);
  font-size: 11px;
  padding: 2px 7px;
  z-index: 9;
}
.lbl-3d.is-meas-total {
  background: rgba(6, 95, 70, 0.96);
  color: #ffffff;
  border-color: #6ee7b7;
  font-family: var(--font-mono);
  font-size: 11.5px;
  font-weight: 800;
  padding: 3px 9px;
  box-shadow: 0 3px 10px rgba(6, 95, 70, 0.35);
  z-index: 10;
}
.lbl-3d.is-meas-area {
  background: rgba(2, 132, 199, 0.96);
  color: #ffffff;
  border-color: #e0f2fe;
  font-family: var(--font-mono);
  font-size: 11px;
  padding: 3px 8px;
  z-index: 9;
}
.lbl-3d.is-meas-edge {
  background: rgba(15, 23, 42, 0.88);
  color: #bae6fd;
  border-color: #38bdf8;
  font-family: var(--font-mono);
  font-size: 10px;
  padding: 1px 5px;
  z-index: 8;
}
#stage-card.is-measuring #view-3d,
#stage-card.is-measuring #view-3d canvas,
#stage-card.is-measuring #canvas-2d {
  cursor: crosshair !important;
}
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
.stage-seek-toast {
  position: absolute;
  inset-inline-start: 50%;
  inset-block-end: 42px;
  transform: translateX(-50%);
  z-index: 15;
  pointer-events: none;
  background: rgba(15, 23, 42, 0.92);
  color: #f8fafc;
  border: 1px solid rgba(148, 163, 184, 0.55);
  border-radius: 999px;
  padding: 5px 14px;
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
  box-shadow: 0 6px 18px rgba(15, 23, 42, 0.32);
  opacity: 0;
  visibility: hidden;
}
.stage-seek-toast[data-show="true"] {
  opacity: 1;
  visibility: visible;
}
.stage-card:fullscreen .stage-seek-toast,
.stage-card.is-fullscreen .stage-seek-toast {
  inset-block-end: 94px;
}
@media (prefers-reduced-motion: no-preference) {
  .stage-seek-toast {
    transition: opacity 0.16s ease, visibility 0.16s ease;
  }
}
.fs-playback-bar {
  display: none;
  position: absolute;
  inset: auto 10px 10px 10px;
  z-index: 12;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 8px;
  padding: 7px 11px;
  background: rgba(15, 23, 42, 0.88);
  color: #f8fafc;
  border: 1px solid rgba(148, 163, 184, 0.42);
  border-radius: 10px;
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.36);
  backdrop-filter: blur(8px);
  pointer-events: auto;
}
.stage-card:fullscreen .fs-playback-bar,
.stage-card.is-fullscreen .fs-playback-bar {
  display: flex;
}
.fs-playback-bar .play-btn {
  min-block-size: 28px;
  min-inline-size: 28px;
  padding: 4px 10px;
  font-size: 11.5px;
}
.fs-playback-bar .play-btn.secondary {
  background: rgba(30, 41, 59, 0.92);
  color: #f8fafc;
  border-color: rgba(148, 163, 184, 0.45);
}
.fs-playback-bar .chip-btn {
  min-block-size: 26px;
  min-inline-size: 28px;
  background: rgba(30, 41, 59, 0.92);
  color: #e2e8f0;
  border-color: rgba(148, 163, 184, 0.42);
}
.fs-playback-bar .chip-btn[aria-pressed="true"] {
  background: var(--accent);
  border-color: #93c5fd;
  color: #ffffff;
}
@media (hover: hover) {
  .fs-playback-bar .play-btn.secondary:hover,
  .fs-playback-bar .chip-btn:hover {
    background: rgba(51, 65, 85, 0.96);
    border-color: #94a3b8;
  }
}
.fs-playback-bar .play-btn:focus-visible,
.fs-playback-bar .chip-btn:focus-visible,
.fs-playback-bar input[type="range"]:focus-visible {
  outline: 2px solid #93c5fd;
  outline-offset: 2px;
}
.fs-speed-group {
  display: inline-flex;
  gap: 3px;
  flex-wrap: wrap;
}
.fs-scrubber-wrap {
  position: relative;
  flex: 1 1 180px;
  display: flex;
  align-items: center;
  min-inline-size: 120px;
}
.fs-scrubber-wrap input[type="range"] {
  inline-size: 100%;
  accent-color: #38bdf8;
  cursor: pointer;
}
.fs-clock-readout {
  font-family: var(--font-mono);
  font-size: 11.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: #f8fafc;
  white-space: nowrap;
}
.fs-kbd-hint {
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: #cbd5e1;
  background: rgba(30, 41, 59, 0.78);
  border: 1px solid rgba(148, 163, 184, 0.35);
  border-radius: 5px;
  padding: 2px 7px;
  white-space: nowrap;
}
@media (max-width: 1340px) {
  .fs-kbd-hint { display: none; }
}
@media (pointer: coarse) {
  .fs-playback-bar .play-btn,
  .fs-playback-bar .chip-btn,
  .seek-btn {
    min-block-size: 36px;
    min-inline-size: 36px;
  }
}
@media (forced-colors: active) {
  .fs-playback-bar,
  .stage-seek-toast {
    border: 1px solid ButtonText;
  }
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
  max-block-size: clamp(560px, 64vh, 660px);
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
  padding: 5px 4px;
  transition: border-color 0.14s ease-out;
}
.donut-card.is-inspecting {
  border-color: var(--accent);
}
.donut-card svg {
  inline-size: 74px;
  block-size: 74px;
  overflow: visible;
  touch-action: manipulation;
}
.donut-arc {
  cursor: pointer;
  transition: stroke-width 140ms ease-out, opacity 140ms ease-out, filter 140ms ease-out;
  outline: none;
}
.donut-arc.is-dimmed { opacity: 0.28; }
.donut-arc.is-selected { stroke-width: 12.5; }
.donut-arc.is-hovered,
.donut-arc:focus-visible {
  opacity: 1;
  stroke-width: 14;
  filter: drop-shadow(0 1px 3px rgba(15, 23, 42, 0.35));
}
.donut-arc:focus-visible {
  outline: 2px solid #0f172a;
  outline-offset: 2px;
}
.donut-center-hit {
  cursor: pointer;
  fill: transparent;
}
.donut-center-val {
  pointer-events: none;
  transition: fill 120ms ease-out;
}
.donut-title { font-size: 11px; font-weight: 700; }
.donut-meta {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 3px 4px;
  margin-top: 2px;
  font-size: 9.8px;
  color: var(--muted);
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
}
.donut-meta:empty { display: none; }
.donut-chip {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 1px 5px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--ink);
  font-family: var(--font-mono);
  font-size: 9.8px;
  line-height: 1.35;
  cursor: pointer;
  transition: border-color 120ms ease-out, background 120ms ease-out;
}
.donut-chip:hover {
  border-color: var(--accent);
  background: var(--accent-soft);
}
.donut-chip:focus-visible {
  outline: 2px solid var(--ink);
  outline-offset: 2px;
}
.donut-chip .swatch {
  inline-size: 7px;
  block-size: 7px;
  border-radius: 2px;
}
.donut-hint {
  font-size: 10px;
  color: var(--muted);
  line-height: 1.3;
  margin: 3px 0 2px;
}
@media (prefers-reduced-motion: reduce) {
  .donut-arc, .donut-card, .donut-chip, .donut-center-val { transition: none; }
}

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
.seek-btn {
  min-block-size: 28px;
  min-inline-size: 38px;
  padding: 5px 8px;
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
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
  white-space: normal;
  max-width: 100%;
  overflow-wrap: anywhere;
}
.speed-group { display: flex; gap: 3px; flex-wrap: wrap; }
.shift-group {
  display: inline-flex;
  gap: 2px;
  background: var(--surface-alt);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 2px;
  flex-wrap: wrap;
}
.shift-group .chip-btn {
  border: 0;
  background: transparent;
  padding: 3px 7px;
}
.shift-group .chip-btn[aria-pressed="true"] {
  background: var(--ink);
  color: #ffffff;
}
.shift-group .chip-btn:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}
.startup-box {
  background: #fffbeb;
  border: 1px solid #fcd34d;
  border-inline-start: 3px solid #d97706;
  border-radius: 6px;
  padding: 6px 8px;
  font-size: 10.5px;
  line-height: 1.4;
  color: #78350f;
}
.startup-box.is-crit {
  background: #fef2f2;
  border-color: #fca5a5;
  border-inline-start-color: #dc2626;
  color: #7f1d1d;
}
.startup-box strong { display: block; font-size: 11px; margin-block-end: 2px; }
.startup-meta { font-family: var(--font-mono); font-size: 10px; margin-block-start: 2px; }
.watchlist-box, .std-insp-box {
  background: var(--surface-alt);
  border: 1px solid var(--border-soft);
  border-radius: 6px;
  padding: 6px 7px;
  font-size: 11px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.wl-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 2px 6px;
  padding: 4px 6px;
  background: var(--surface);
  border: 1px solid var(--border-soft);
  border-inline-start: 3px solid #16a34a;
  border-radius: 4px;
  cursor: pointer;
  align-items: center;
}
.wl-row:hover { border-color: var(--accent); background: #f0f9ff; }
.wl-row.st-warn { border-inline-start-color: #f59e0b; background: #fffbeb; }
.wl-row.st-crit { border-inline-start-color: #dc2626; background: #fef2f2; }
.wl-row.st-ok { border-inline-start-color: #16a34a; }
.wl-main { font-weight: 700; color: var(--ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.wl-sub { font-size: 10px; color: var(--muted); font-family: var(--font-mono); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.wl-eta { font-family: var(--font-mono); font-size: 10.5px; font-weight: 700; text-align: end; white-space: nowrap; }
.std-sku-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
  max-block-size: 165px;
  overflow-y: auto;
}
.std-sku-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 2px 6px;
  padding: 4px 6px;
  background: var(--surface);
  border: 1px solid var(--border-soft);
  border-radius: 4px;
  cursor: pointer;
  font-size: 10.5px;
}
.std-sku-row:hover { border-color: var(--accent); }
.std-sku-row.is-active { border-color: var(--accent); background: var(--accent-soft); }
.std-note {
  font-size: 10px;
  color: var(--muted);
  line-height: 1.35;
}
.sawtooth-wrap {
  background: var(--surface);
  border: 1px solid var(--border-soft);
  border-radius: 5px;
  padding: 5px 6px;
}
.sawtooth-hdr {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
  margin-block-end: 4px;
  font-size: 10.5px;
  font-weight: 700;
}
.sawtooth-svg {
  display: block;
  inline-size: 100%;
  block-size: 112px;
}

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
.donut-tip {
  position: fixed;
  z-index: 65;
  pointer-events: auto;
  background: #0f172a;
  color: #f8fafc;
  border: 1px solid rgba(148, 163, 184, 0.35);
  border-radius: 8px;
  padding: 8px 10px;
  font-size: 11px;
  line-height: 1.35;
  inline-size: max-content;
  min-inline-size: 210px;
  max-inline-size: min(268px, calc(100vw - 16px));
  box-shadow: 0 12px 28px rgba(15, 23, 42, 0.42);
  font-variant-numeric: tabular-nums;
}
.donut-tip-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-weight: 700;
  font-size: 11.5px;
  margin-bottom: 4px;
}
.donut-tip-hero {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 6px;
  border-radius: 5px;
  background: rgba(255, 255, 255, 0.1);
  margin-bottom: 6px;
}
.donut-tip-hero .swatch {
  inline-size: 10px;
  block-size: 10px;
  border-color: rgba(255, 255, 255, 0.35);
}
.donut-tip-hero-val {
  margin-inline-start: auto;
  font-family: var(--font-mono);
  font-weight: 700;
  font-size: 12.5px;
}
.donut-tip-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
  border-top: 1px solid rgba(148, 163, 184, 0.22);
  padding-top: 5px;
}
.donut-tip-row {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 1.5px 4px;
  border-radius: 4px;
  color: #cbd5e1;
  font-size: 10.5px;
}
.donut-tip-row .swatch {
  inline-size: 8px;
  block-size: 8px;
  border-color: rgba(255, 255, 255, 0.28);
}
.donut-tip-row .dt-val {
  margin-inline-start: auto;
  font-family: var(--font-mono);
}
.donut-tip-row.is-active {
  background: rgba(59, 130, 246, 0.28);
  color: #ffffff;
  font-weight: 700;
}
.donut-tip-foot {
  margin-top: 5px;
  padding-top: 4px;
  border-top: 1px solid rgba(148, 163, 184, 0.22);
  font-size: 10px;
  color: #94a3b8;
  display: flex;
  justify-content: space-between;
  gap: 8px;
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
/* Interactive What-If Fleet Simulator */
.whatif-presets {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin-block-end: 12px;
}
.whatif-preset-btn {
  text-align: left;
  appearance: none;
  background: var(--surface);
  border: 1.5px solid var(--border);
  border-radius: 10px;
  padding: 10px 12px;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 4px;
  color: var(--ink);
  font: inherit;
  transition: border-color 0.15s, background 0.15s, box-shadow 0.15s;
}
.whatif-preset-btn:hover {
  border-color: var(--accent);
  background: var(--surface-alt);
}
.whatif-preset-btn.is-active {
  border-color: var(--accent);
  background: var(--accent-soft);
  box-shadow: 0 0 0 1px var(--accent);
}
.whatif-preset-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  font-weight: 700;
  font-size: 13px;
}
.whatif-preset-fleet {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--accent);
  font-weight: 700;
}
.whatif-preset-desc {
  font-size: 11.5px;
  color: var(--muted);
  line-height: 1.35;
}
.whatif-grid {
  display: grid;
  grid-template-columns: minmax(300px, 1.05fr) minmax(300px, 1.15fr);
  gap: 14px;
  align-items: start;
}
.whatif-fleet-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.whatif-stepper-row {
  background: var(--surface-alt);
  border: 1px solid var(--border-soft);
  border-radius: 8px;
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.whatif-stepper-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}
.whatif-fleet-info {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-inline-size: 0;
}
.whatif-fleet-name {
  font-weight: 700;
  font-size: 13px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.whatif-fleet-role {
  font-size: 11px;
  color: var(--muted);
}
.whatif-stepper-ctrl {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.whatif-step-btn {
  inline-size: 28px;
  block-size: 28px;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--ink);
  font-size: 16px;
  font-weight: 700;
  line-height: 1;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.whatif-step-btn:hover:not(:disabled) {
  border-color: var(--accent);
  color: var(--accent);
  background: var(--accent-soft);
}
.whatif-step-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.whatif-step-val {
  min-inline-size: 32px;
  text-align: center;
  font-family: var(--font-mono);
  font-size: 16px;
  font-weight: 700;
}
.whatif-delta {
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 700;
  padding: 2px 6px;
  border-radius: 999px;
  background: var(--surface);
  border: 1px solid var(--border-soft);
  color: var(--muted);
}
.whatif-delta.is-up { background: var(--accent-soft); color: var(--accent); border-color: var(--accent-soft); }
.whatif-delta.is-down { background: var(--warn-bg); color: var(--warn-ink); border-color: var(--warn-bg); }
.whatif-slider {
  inline-size: 100%;
  accent-color: var(--accent);
  margin: 0;
  cursor: pointer;
}
.whatif-cond-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 10px;
  margin-block-start: 12px;
  padding-block-start: 10px;
  border-block-start: 1px solid var(--border-soft);
}
.whatif-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-inline-size: 0;
}
.whatif-field.is-full {
  grid-column: 1 / -1;
}
.whatif-field label {
  font-size: 11px;
  font-weight: 600;
  color: var(--muted);
}
.whatif-field select {
  font: inherit;
  font-size: 12px;
  font-weight: 600;
  color: var(--ink);
  background: var(--surface-alt);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 5px 8px;
  min-inline-size: 0;
}
.whatif-live-box {
  margin-block-start: 12px;
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--surface-alt);
  border: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.whatif-live-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}
.whatif-live-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.whatif-run-btn {
  appearance: none;
  border: 0;
  border-radius: 7px;
  background: var(--accent);
  color: #ffffff;
  font: inherit;
  font-size: 12.5px;
  font-weight: 700;
  padding: 8px 14px;
  cursor: pointer;
}
.whatif-run-btn:hover:not(:disabled) { filter: brightness(1.08); }
.whatif-run-btn:disabled { opacity: 0.55; cursor: not-allowed; }
.whatif-cmd {
  display: block;
  font-family: var(--font-mono);
  font-size: 11.5px;
  background: var(--surface);
  border: 1px solid var(--border-soft);
  border-radius: 6px;
  padding: 6px 8px;
  color: var(--ink);
  overflow-x: auto;
  word-break: break-all;
}
.whatif-verdict {
  border-radius: 10px;
  padding: 10px 12px;
  border: 1px solid var(--border-soft);
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-block-end: 12px;
}
.whatif-verdict.is-ok { background: var(--ok-bg); color: var(--ok-ink); border-color: var(--ok-ink); }
.whatif-verdict.is-warn { background: var(--warn-bg); color: var(--warn-ink); border-color: var(--warn-ink); }
.whatif-verdict.is-crit { background: var(--crit-bg); color: var(--crit-ink); border-color: var(--crit-ink); }
.whatif-verdict-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}
.whatif-verdict-title {
  font-size: 14px;
  font-weight: 700;
}
.whatif-source-pill {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--surface);
  color: var(--ink);
  border: 1px solid var(--border);
}
.whatif-bars {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-block-end: 12px;
}
.whatif-bar-row {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.whatif-bar-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 8px;
  font-size: 12px;
}
.whatif-bar-track {
  position: relative;
  block-size: 14px;
  border-radius: 999px;
  background: var(--surface-alt);
  border: 1px solid var(--border-soft);
  overflow: hidden;
}
.whatif-bar-fill {
  block-size: 100%;
  border-radius: 999px;
  transition: inline-size 0.15s ease;
}
.whatif-bar-fill.is-ok { background: var(--st-charge); }
.whatif-bar-fill.is-warn { background: var(--st-empty); }
.whatif-bar-fill.is-crit { background: var(--crit-ink); }
.whatif-bar-mark {
  position: absolute;
  inset-block: 0;
  inset-inline-start: 80%;
  inline-size: 2px;
  background: var(--ink);
  opacity: 0.45;
}
.whatif-kpi-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  margin-block-end: 12px;
}
.whatif-kpi-box {
  background: var(--surface-alt);
  border: 1px solid var(--border-soft);
  border-radius: 8px;
  padding: 8px 10px;
}
.whatif-kpi-lbl {
  font-size: 11px;
  color: var(--muted);
}
.whatif-kpi-val {
  font-size: 14px;
  font-weight: 700;
  font-family: var(--font-mono);
  margin-block-start: 2px;
}
.whatif-notes {
  margin: 0;
  padding-inline-start: 18px;
  display: flex;
  flex-direction: column;
  gap: 5px;
  font-size: 12px;
  color: var(--ink);
}
@media (max-width: 980px) {
  .whatif-presets { grid-template-columns: minmax(0, 1fr); }
  .whatif-grid { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 600px) {
  .whatif-cond-grid { grid-template-columns: minmax(0, 1fr); }
  .whatif-kpi-row { grid-template-columns: minmax(0, 1fr); }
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
/* Issues & Discussion Tab */
.issues-hero {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 14px 16px;
  margin-block-end: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.issues-hero-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.issues-hero h2 {
  margin: 0 0 4px;
  font-size: 15px;
  color: var(--ink);
}
.issues-hero p {
  margin: 0;
  font-size: 12px;
  color: var(--muted);
  max-inline-size: 76ch;
}
.issues-kpis {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.issues-kpi-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 700;
  border: 1px solid var(--border);
  background: var(--surface-alt);
  color: var(--ink);
}
.issues-kpi-pill.is-crit { background: var(--crit-bg); color: var(--crit-ink); border-color: #fca5a5; }
.issues-kpi-pill.is-warn { background: var(--warn-bg); color: var(--warn-ink); border-color: #fcd34d; }
.issues-kpi-pill.is-info { background: var(--accent-soft); color: var(--accent); border-color: #93c5fd; }
.issues-glossary {
  background: var(--surface-alt);
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 12px;
  color: var(--ink);
}
.issues-glossary summary {
  cursor: pointer;
  font-weight: 700;
  color: #1d4ed8;
  list-style: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.issues-glossary summary::-webkit-details-marker { display: none; }
.issues-glossary summary::after {
  content: '▾';
  font-size: 12px;
  color: var(--muted);
  transition: transform 0.15s ease;
}
.issues-glossary[open] summary::after { transform: rotate(180deg); }
.glossary-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 12px;
  margin-block-start: 10px;
  padding-block-start: 10px;
  border-block-start: 1px dashed #cbd5e1;
}
.glossary-item {
  background: var(--surface);
  border: 1px solid var(--border-soft);
  border-inline-start: 3px solid var(--accent);
  border-radius: 6px;
  padding: 7px 10px;
  line-height: 1.45;
}
.glossary-item dt {
  font-weight: 700;
  color: var(--ink);
  margin: 0 0 2px;
  font-size: 12px;
}
.glossary-item dd {
  margin: 0;
  color: var(--muted);
  font-size: 11.8px;
}
.glossary-item dd b { color: var(--ink); }
@media (max-width: 820px) {
  .glossary-grid { grid-template-columns: minmax(0, 1fr); }
}
.issues-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  margin-block-end: 10px;
}
.issues-filter-group {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}
.fast-table-wrap {
  max-block-size: none;
  overflow-x: auto;
  container-type: inline-size;
}
.fast-table th, .fast-table td, .q7-table th, .q7-table td {
  white-space: normal;
  font-family: var(--font-sans);
  font-size: 11.5px;
  line-height: 1.38;
  vertical-align: top;
  padding: 7px 8px;
}
.fast-table thead th, .q7-table thead th {
  text-align: start;
  white-space: nowrap;
}
.fast-table tbody th, .q7-table tbody th {
  max-inline-size: 230px;
  min-inline-size: 165px;
}
.fast-table tbody td, .q7-table tbody td {
  text-align: start;
}
.fast-table td.num-col, .fast-table th.num-col, .q7-table td.num-col, .q7-table th.num-col {
  text-align: end;
  font-family: var(--font-mono);
  white-space: nowrap;
}
.fast-code {
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 700;
  color: var(--ink);
  display: block;
}
.fast-name {
  font-size: 11px;
  color: var(--muted);
  font-weight: 500;
  display: block;
  margin-block-start: 2px;
}
.fast-sub {
  font-size: 10.5px;
  color: var(--muted);
  display: block;
  margin-block-start: 2px;
}
.badge-mode {
  display: inline-block;
  padding: 2px 7px;
  border-radius: 4px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.02em;
}
.badge-mode.is-ctu { background: #dbeafe; color: #1d4ed8; border: 1px solid #93c5fd; }
.badge-mode.is-agv { background: #fef3c7; color: #92400e; border: 1px solid #fcd34d; }
.badge-over {
  display: inline-block;
  margin-inline-start: 4px;
  padding: 1px 6px;
  border-radius: 999px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 700;
  background: var(--crit-bg);
  color: var(--crit-ink);
  border: 1px solid #fca5a5;
}
.badge-over.is-mid {
  background: var(--warn-bg);
  color: var(--warn-ink);
  border-color: #fcd34d;
}
.btn-jump-3d {
  appearance: none;
  border: 1px solid #93c5fd;
  background: var(--accent-soft);
  color: var(--accent);
  border-radius: 5px;
  padding: 4px 8px;
  font: inherit;
  font-size: 11px;
  font-weight: 700;
  cursor: pointer;
  white-space: nowrap;
}
.btn-jump-3d:hover {
  background: var(--accent);
  color: #ffffff;
  border-color: var(--accent);
}
.issues-proof-callout {
  margin-block-start: 10px;
  padding: 10px 12px;
  border-radius: 7px;
  border: 1px solid #cbd5e1;
  background: #f8fafc;
  color: var(--ink);
  font-size: 12px;
  line-height: 1.5;
}
.fast11-sim-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-block-start: 9px;
}
.fast11-sim-btn {
  appearance: none;
  border: 1px solid #93c5fd;
  background: #eff6ff;
  color: #1d4ed8;
  border-radius: 6px;
  padding: 6px 10px;
  font: inherit;
  font-size: 11.5px;
  font-weight: 700;
  cursor: pointer;
}
.fast11-sim-btn:hover { background: #1d4ed8; color: #ffffff; border-color: #1d4ed8; }
.fast11-sim-btn.is-ok { border-color: #86efac; background: #f0fdf4; color: #166534; }
.fast11-sim-btn.is-ok:hover { background: #16a34a; color: #ffffff; border-color: #16a34a; }
.fast11-sim-btn.is-crit { border-color: #fca5a5; background: #fef2f2; color: #b91c1c; }
.fast11-sim-btn.is-crit:hover { background: #dc2626; color: #ffffff; border-color: #dc2626; }
.badge-over.is-ok {
  background: #dcfce7;
  color: #166534;
  border-color: #86efac;
}
.std-rack-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin: 4px 0 6px;
  font-size: 10.5px;
  color: var(--muted);
}
.std-rack-pill {
  display: inline-flex;
  align-items: center;
  padding: 1px 6px;
  border-radius: 999px;
  background: #f1f5f9;
  border: 1px solid #cbd5e1;
  color: #334155;
  font-weight: 600;
}
.std-rack-pill.is-mix { background: #e0f2fe; border-color: #7dd3fc; color: #0369a1; }
.std-rack-pill.is-hot { background: #fef3c7; border-color: #fcd34d; color: #92400e; }
.issues-group-hdr {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 14px 0 8px;
  font-size: 13.5px;
  font-weight: 700;
  color: var(--ink);
}
.issues-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.issue-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-inline-start: 4px solid var(--accent);
  border-radius: 8px;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.issue-card.is-crit { border-inline-start-color: var(--crit-ink); }
.issue-card.is-warn { border-inline-start-color: #d97706; }
.issue-card.is-info { border-inline-start-color: var(--accent); }
.issue-card.is-wide { grid-column: 1 / -1; }
.issue-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}
.issue-title {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--ink);
  line-height: 1.35;
}
.badge-sev {
  flex: none;
  padding: 2px 7px;
  border-radius: 999px;
  font-size: 10.5px;
  font-weight: 700;
  white-space: nowrap;
}
.badge-sev.is-crit { background: var(--crit-bg); color: var(--crit-ink); }
.badge-sev.is-warn { background: var(--warn-bg); color: var(--warn-ink); }
.badge-sev.is-info { background: var(--accent-soft); color: var(--accent); }
.issue-dl {
  margin: 0;
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 5px 10px;
  font-size: 12px;
  line-height: 1.46;
}
.issue-dl dt {
  font-weight: 700;
  color: var(--muted);
  white-space: nowrap;
}
.issue-dl dd {
  margin: 0;
  color: var(--ink);
}
.issue-ask {
  margin-block-start: auto;
  padding: 7px 10px;
  border-radius: 6px;
  background: var(--surface-alt);
  border: 1px solid var(--border-soft);
  font-size: 11.5px;
  line-height: 1.45;
  color: var(--ink);
}
.issue-mini-table {
  inline-size: 100%;
  border-collapse: collapse;
  margin-block-start: 4px;
  font-size: 11.5px;
}
.issue-mini-table th, .issue-mini-table td {
  position: static;
  text-align: start;
  white-space: normal;
  font-family: var(--font-sans);
  padding: 5px 7px;
  border-block-end: 1px solid var(--border-soft);
  vertical-align: top;
}
.issue-mini-table thead th {
  background: #f1f5f9;
  font-weight: 700;
}
.checklist-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.checklist-item {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 9px 12px;
  border-radius: 7px;
  border: 1px solid var(--border-soft);
  background: var(--surface-alt);
  font-size: 12.5px;
  line-height: 1.45;
  cursor: pointer;
}
.checklist-item input[type="checkbox"] {
  margin-block-start: 3px;
  inline-size: 15px;
  block-size: 15px;
  accent-color: var(--accent);
  flex: none;
}
.checklist-item.is-done {
  background: var(--ok-bg);
  border-color: #86efac;
}
.checklist-item.is-done .checklist-txt {
  text-decoration: line-through;
  color: var(--ok-ink);
}
@media (max-width: 920px) {
  .issues-grid { grid-template-columns: minmax(0, 1fr); }
}
@container (max-width: 720px) {
  .fast-table tbody th { min-inline-size: 135px; }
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
    <button type="button" role="tab" id="tab-whatif" aria-selected="false" tabindex="-1">Thử chỉnh số xe</button>
    <button type="button" role="tab" id="tab-analytics" aria-selected="false" tabindex="-1">Bảng số liệu</button>
    <button type="button" role="tab" id="tab-issues" aria-selected="false" tabindex="-1">Điểm vấn đề</button>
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
        <div class="stage-card" id="stage-card" tabindex="-1">
          <div id="view-3d" aria-label="Khung nhìn mô phỏng 3D">
            <div id="labels-3d" class="labels-3d-layer" aria-hidden="true"></div>
            <div id="measure-labels-3d" class="labels-3d-layer" aria-hidden="true"></div>
          </div>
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
              <button type="button" class="chip-btn" data-cam="warehouse" aria-pressed="false">Kho &amp; băng tải</button>
              <button type="button" class="chip-btn" data-cam="upper" aria-pressed="false">FUSER và CONV</button>
              <button type="button" class="chip-btn" data-cam="lower" aria-pressed="false">DLP và IMAGE</button>
              <button type="button" class="chip-btn" data-cam="hanc" aria-pressed="false">Kệ Cellcon</button>
              <button type="button" class="chip-btn" data-cam="station" aria-pressed="false">Cận cảnh trạm K</button>
              <button type="button" class="chip-btn" id="btn-hud-tour" aria-pressed="false" title="Mở chế độ quay Tour video 8 phân cảnh tự động bám luồng hàng giống video mẫu (phím 4 khi ẩn giao diện)">▶ Tour video</button>
              <button type="button" class="chip-btn" id="btn-hud-follow" aria-pressed="false" title="Soi camera góc nhìn thứ 1 / thứ 3 của xe ACR, CTU, AGV, AMM (phím 5 · đổi góc V · đổi xe [ ])">🎥 Theo xe (1/3)</button>
            </div>
            <div class="hud-group" id="std-mode-group" aria-label="Chế độ màu 80 giá STD">
              <button type="button" class="chip-btn" id="btn-std-inv" data-std-mode="inv" aria-pressed="true">Tồn kho trực tiếp</button>
              <button type="button" class="chip-btn" id="btn-std-heat" data-std-mode="heat" aria-pressed="false">Tải thùng/ngày</button>
              <button type="button" class="chip-btn" id="btn-toggle-alerts" aria-pressed="true" title="Bật hoặc tắt các hộp báo gọi xe trên mô hình 3D">Nhãn gọi xe</button>
              <button type="button" class="chip-btn" id="btn-measure" aria-pressed="false" title="Kéo đo chiều dài (m) và diện tích (m²) tỷ lệ thật 1:1 trên 3D và 2D">Đo kích thước</button>
            </div>
            <div class="hud-group hud-group-right" id="fleet-filters" aria-label="Ẩn hoặc hiện từng loại xe">
              <button type="button" class="chip-btn" data-fleet="ACR" aria-pressed="true" title="Bấm để ẩn hoặc hiện xe ACR">ACR</button>
              <button type="button" class="chip-btn" data-fleet="CTU" aria-pressed="true" title="Bấm để ẩn hoặc hiện xe CTU">CTU</button>
              <button type="button" class="chip-btn" data-fleet="AGV" aria-pressed="true" title="Bấm để ẩn hoặc hiện xe AGV">AGV</button>
              <button type="button" class="chip-btn" data-fleet="AMM" aria-pressed="true" title="Bấm để ẩn hoặc hiện xe AMM">AMM</button>
              <button type="button" class="chip-btn clean-toggle-btn" id="btn-clean-view" role="switch" aria-checked="false" aria-pressed="false" title="Tắt toàn bộ nút, bảng thông số, thẻ, nhãn chữ và dây gọi xe để chỉ xem vật thể di chuyển (phím H)"><span class="sw-track" aria-hidden="true"><span class="sw-thumb"></span></span><span class="btn-lbl">Ẩn giao diện</span></button>
              <button type="button" class="chip-btn" id="btn-fullscreen" aria-pressed="false" title="Mở rộng toàn màn hình">Toàn màn hình</button>
            </div>
            <div class="hud-group measure-bar" id="measure-bar" hidden aria-label="Công cụ đo kích thước tỷ lệ 1:1">
              <button type="button" class="chip-btn" id="btn-meas-len" data-meas="len" aria-pressed="true">Đo dài (m)</button>
              <button type="button" class="chip-btn" id="btn-meas-area" data-meas="area" aria-pressed="false">Đo diện tích (m²)</button>
              <select id="measure-preset" class="measure-select" aria-label="Xem nhanh diện tích khu vực"></select>
              <button type="button" class="chip-btn" id="btn-meas-undo" title="Xóa đoạn đo gần nhất (Ctrl+Z)" disabled>↩ Xóa cuối</button>
              <button type="button" class="chip-btn" id="btn-meas-clear">Xóa hết</button>
              <span class="measure-total" id="measure-total" hidden role="status" aria-live="polite"></span>
              <span class="measure-hint" id="measure-hint">Giữ chuột trái kéo trên sàn để đo (1:1 m) · Esc thoát</span>
            </div>
          </div>
          <div class="matecon-pop" id="matecon-pop" hidden role="dialog" aria-label="Thông tin máy Matecon"></div>
          <div class="station-pop" id="station-pop" hidden role="dialog" aria-label="Danh sách linh kiện công đoạn"></div>
          <div class="hud-bottom">
            <span class="hud-badge" id="hud-activity">Đang mở mô hình 3D...</span>
            <span class="hud-badge" id="hud-door">Cửa cuốn: đang tính...</span>
          </div>
          <div class="stage-seek-toast" id="stage-seek-toast" role="status" aria-live="polite" aria-atomic="true"></div>
          <div class="fs-playback-bar" id="fs-playback-bar" role="region" aria-label="Điều khiển chạy mô phỏng toàn màn hình">
            <button type="button" class="play-btn" id="fs-btn-play" title="Bấm phím Space để chạy hoặc tạm dừng">Chạy</button>
            <button type="button" class="play-btn secondary seek-btn" id="fs-btn-rew" title="Tua lùi 5 giây mô phỏng (phím ← · giữ Shift: -60 s)">-5s</button>
            <button type="button" class="play-btn secondary seek-btn" id="fs-btn-fwd" title="Tua tiến 5 giây mô phỏng (phím → · giữ Shift: +60 s)">+5s</button>
            <div class="fs-speed-group" aria-label="Tốc độ tua toàn màn hình">
              <button type="button" class="chip-btn" data-speed="1" aria-pressed="false">1x</button>
              <button type="button" class="chip-btn" data-speed="5" aria-pressed="true">5x</button>
              <button type="button" class="chip-btn" data-speed="10" aria-pressed="false">10x</button>
              <button type="button" class="chip-btn" data-speed="30" aria-pressed="false">30x</button>
              <button type="button" class="chip-btn" data-speed="60" aria-pressed="false">60x</button>
              <button type="button" class="chip-btn" data-speed="180" aria-pressed="false">180x</button>
              <button type="button" class="chip-btn" data-speed="600" aria-pressed="false">600x</button>
            </div>
            <div class="fs-scrubber-wrap">
              <input type="range" id="fs-time-scrubber" min="0" max="27370" step="1" value="0" aria-label="Thanh kéo chọn giờ trong ngày toàn màn hình">
              <div class="stop-marker" id="fs-stop-marker" hidden></div>
            </div>
            <div class="fs-clock-readout" id="fs-clock-readout">07:45:00 [0.0 s]</div>
            <span class="fs-kbd-hint" id="fs-kbd-hint">Space Chạy/Dừng · ←/→ ±5s · Shift ±60s</span>
          </div>
          <div class="clean-view-bar" id="clean-view-bar" role="toolbar" focusgroup="toolbar wrap" aria-label="Chuyển góc máy và hiện giao diện" aria-controls="view-3d" hidden>
            <div class="clean-cam-group" id="clean-cam-group" role="group" aria-label="Chuyển nhanh 3 góc máy trình chiếu">
              <button type="button" class="clean-cam-btn" id="btn-clean-cam-kho" data-clean-cam="clean_kho" aria-pressed="false" title="Di chuyển mượt sang góc Kho AMS &amp; băng tải (phím 1)"><svg class="clean-cam-ic" viewBox="0 0 16 16" aria-hidden="true"><path fill="currentColor" d="M8 1.6 1.5 5v9.4h13V5L8 1.6zm0 1.4 4.8 2.5H3.2L8 3zM3 6.8h10v6.2h-2.2V9.2H5.2V13H3V6.8zm3.6 3.7h2.8V13H6.6v-2.5z"/></svg><span class="btn-lbl">Góc kho AMS</span><kbd class="clean-kbd" aria-hidden="true">1</kbd></button>
              <button type="button" class="clean-cam-btn" id="btn-clean-cam-line" data-clean-cam="clean_line" aria-pressed="false" title="Di chuyển mượt sang góc Line lắp ráp (phím 2)"><svg class="clean-cam-ic" viewBox="0 0 16 16" aria-hidden="true"><path fill="currentColor" d="M1.5 3.2h5.2v3.6H1.5V3.2zm7.8 0h5.2v3.6H9.3V3.2zM1.5 9.2h5.2v3.6H1.5V9.2zm7.8 0h5.2v3.6H9.3V9.2zM6.7 4.4h2.6v1.2H6.7V4.4zm0 6h2.6v1.2H6.7v-1.2z"/></svg><span class="btn-lbl">Góc line</span><kbd class="clean-kbd" aria-hidden="true">2</kbd></button>
              <button type="button" class="clean-cam-btn" id="btn-clean-cam-overview" data-clean-cam="clean_overview" aria-pressed="false" title="Di chuyển mượt sang góc Tổng thể mặt bằng line AMS (phím 3)"><svg class="clean-cam-ic" viewBox="0 0 16 16" aria-hidden="true"><path fill="currentColor" d="M1.5 3.2 5.7 1.8l4.6 1.5 4.2-1.4v10.9l-4.2 1.4-4.6-1.5-4.2 1.4V3.2zm4.8-.1v8.7l3.4 1.1V4.2L6.3 3.1zm-3.6 1v8.4l2.4-.8V3.3l-2.4.8zm8.2 8.7 2.4-.8V3.6l-2.4.8v8.4z"/></svg><span class="btn-lbl">Tổng thể mặt bằng line AMS</span><kbd class="clean-kbd" aria-hidden="true">3</kbd></button>
              <button type="button" class="clean-cam-btn is-tour-active" id="btn-clean-cam-tour" aria-pressed="false" title="Chạy tự động Tour video 8 phân cảnh giống video mẫu AMS FUSER (phím 4)"><svg class="clean-cam-ic" viewBox="0 0 16 16" aria-hidden="true"><path fill="currentColor" d="M3.2 2.4 13.6 8 3.2 13.6V2.4z"/></svg><span class="btn-lbl">Tour video</span><kbd class="clean-kbd" aria-hidden="true">4</kbd></button>
              <button type="button" class="clean-cam-btn" id="btn-clean-cam-follow" aria-pressed="false" title="Soi camera góc nhìn thứ 1 / thứ 3 của xe ACR, CTU, AGV, AMM (phím 5 · đổi góc V · đổi xe [ ])"><svg class="clean-cam-ic" viewBox="0 0 16 16" aria-hidden="true"><path fill="currentColor" d="M1.6 4.2h8.4v7.6H1.6V4.2zm9.4 2 3.4-2v7.6l-3.4-2V6.2z"/></svg><span class="btn-lbl">Theo xe</span><kbd class="clean-kbd" aria-hidden="true">5</kbd></button>
            </div>
            <span class="clean-bar-sep" id="clean-bar-sep" role="separator" aria-orientation="vertical"></span>
            <button type="button" class="clean-restore-btn" id="btn-clean-restore" role="switch" aria-checked="true" hidden title="Bật lại toàn bộ giao diện, bảng thông số, nhãn chữ và trạng thái gọi xe (phím H hoặc Esc)"><span class="sw-track" aria-hidden="true"><span class="sw-thumb"></span></span><span class="btn-lbl">Hiện giao diện</span></button>
          </div>
          <div class="veh-cam-dock" id="veh-cam-dock" role="toolbar" aria-label="Điều khiển camera góc nhìn thứ 1 và thứ 3 theo xe" hidden>
            <div class="vcam-group" role="group" aria-label="Chọn loại xe vận chuyển">
              <button type="button" class="vcam-btn" data-vcam-fleet="ACR" aria-pressed="false">ACR</button>
              <button type="button" class="vcam-btn" data-vcam-fleet="CTU" aria-pressed="true">CTU</button>
              <button type="button" class="vcam-btn" data-vcam-fleet="AGV" aria-pressed="false">AGV</button>
              <button type="button" class="vcam-btn" data-vcam-fleet="AMM" aria-pressed="false">AMM</button>
            </div>
            <span class="vcam-sep" aria-hidden="true"></span>
            <div class="vcam-group" role="group" aria-label="Đổi xe trong cùng đội">
              <button type="button" class="vcam-btn" id="btn-vcam-prev" title="Xe trước cùng loại (phím [)">‹</button>
              <span class="vcam-veh-lbl" id="vcam-veh-label"><span class="vcam-state-dot" id="vcam-state-dot"></span><span id="vcam-veh-text">CTU-01</span></span>
              <button type="button" class="vcam-btn" id="btn-vcam-next" title="Xe kế tiếp cùng loại (phím ])">›</button>
            </div>
            <span class="vcam-sep" aria-hidden="true"></span>
            <div class="vcam-group" role="group" aria-label="Chọn góc nhìn thứ 3 hoặc thứ 1">
              <button type="button" class="vcam-btn" id="btn-vcam-3rd" data-vcam-pov="3rd" aria-pressed="true" title="Góc nhìn thứ 3 bám sau xe — kéo chuột để xoay quanh xe (phím V)">Thứ 3</button>
              <button type="button" class="vcam-btn" id="btn-vcam-1st" data-vcam-pov="1st" aria-pressed="false" title="Góc nhìn thứ 1 từ mũi xe — kéo chuột để liếc trái/phải (phím V)">Thứ 1</button>
            </div>
            <button type="button" class="vcam-btn vcam-close" id="btn-vcam-close" aria-label="Thoát chế độ theo xe" title="Thoát bám xe (Esc)">×</button>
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

          <div class="startup-box" id="startup-box" hidden></div>

          <div class="section-hdr">
            <h2 id="hdr-util">Tỷ lệ xe hoạt động</h2>
            <button type="button" class="chip-btn" id="btn-donut-mode" aria-pressed="false" title="Đổi giữa trung bình cả ngày và tính từ đầu ngày đến giờ hiện tại">Cả ngày</button>
          </div>
          <div class="donut-grid" id="donut-grid"></div>
          <div class="donut-hint" id="donut-hint">Chạm từng màu trên vòng tròn để xem % · Tích trạng thái bên dưới để hiện cố định</div>

          <div class="section-hdr">
            <h2 id="hdr-legend">Ý nghĩa màu sắc (tích để lọc &amp; hiện %)</h2>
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

          <div class="section-hdr">
            <h2 id="hdr-watchlist">Sắp chạm ngưỡng / Đang chờ xe</h2>
            <span class="mono-note" id="wl-count">-</span>
          </div>
          <div class="watchlist-box" id="watchlist-box"></div>

          <div class="section-hdr">
            <h2 id="hdr-std-insp">Tồn kho giá STD đang chọn</h2>
            <button type="button" class="chip-btn" id="btn-saw-scope" aria-pressed="false">Ngày này</button>
          </div>
          <div class="std-insp-box" id="std-insp-box">
            Bấm vào 1 giá STD trên 3D/2D hoặc 1 mã ở danh sách trên để xem tồn kho theo pcs &amp; biểu đồ tồn kho trên giá.
          </div>

          <div class="section-hdr"><h2 id="hdr-blocking">Chi tiết chờ đường / kẹt (TB 5 ngày)</h2></div>
          <div class="blk-box" id="blocking-box"></div>

          <div class="section-hdr"><h2 id="hdr-inspector">Xe đang chọn</h2></div>
          <div class="inspector-box" id="inspector-box">
            Bấm vào 1 xe trên Sơ đồ 2D hoặc 1 dòng trên lịch trình bên dưới để xem xe đang làm gì.
          </div>
        </aside>
      </div>

      <div class="playback-bar" role="region" aria-label="Điều khiển chạy mô phỏng">
        <div class="shift-group" id="shift-group" role="group" aria-label="Chọn ngày làm việc">
          <button type="button" class="chip-btn" data-shift="0" aria-pressed="true">Ngày 1 (T2)</button>
          <button type="button" class="chip-btn" data-shift="1" aria-pressed="false">Ngày 2 (T3)</button>
          <button type="button" class="chip-btn" data-shift="2" aria-pressed="false">Ngày 3 (T4)</button>
          <button type="button" class="chip-btn" data-shift="3" aria-pressed="false">Ngày 4 (T5)</button>
          <button type="button" class="chip-btn" data-shift="4" aria-pressed="false">Ngày 5 (T6)</button>
        </div>
        <button type="button" class="play-btn" id="btn-play" title="Bấm phím Space để chạy hoặc tạm dừng">Chạy</button>
        <button type="button" class="play-btn secondary seek-btn" id="btn-rew" title="Tua lùi 5 giây mô phỏng (phím ← · giữ Shift: -60 s)">-5s</button>
        <button type="button" class="play-btn secondary seek-btn" id="btn-fwd" title="Tua tiến 5 giây mô phỏng (phím → · giữ Shift: +60 s)">+5s</button>
        <button type="button" class="play-btn secondary" id="btn-reset">Về đầu ngày</button>
        <button type="button" class="play-btn danger" id="btn-jump-stop" disabled title="Chỉ bật ở phương án có xảy ra dừng line">Đến lúc dừng line</button>
        <div class="speed-group" aria-label="Tốc độ tua">
          <button type="button" class="chip-btn" data-speed="1" aria-pressed="false">1x</button>
          <button type="button" class="chip-btn" data-speed="5" aria-pressed="true">5x</button>
          <button type="button" class="chip-btn" data-speed="10" aria-pressed="false">10x</button>
          <button type="button" class="chip-btn" data-speed="30" aria-pressed="false">30x</button>
          <button type="button" class="chip-btn" data-speed="60" aria-pressed="false">60x</button>
          <button type="button" class="chip-btn" data-speed="180" aria-pressed="false">180x</button>
          <button type="button" class="chip-btn" data-speed="600" aria-pressed="false">600x</button>
        </div>
        <div class="scrubber-wrap">
          <input type="range" id="time-scrubber" min="0" max="27370" step="1" value="0" aria-label="Thanh kéo chọn giờ trong ngày">
          <div class="stop-marker" id="stop-marker" hidden></div>
        </div>
        <div class="clock-readout" id="clock-readout">07:45:00 [0.0 s]</div>
      </div>

      <section class="gantt-card" aria-label="Lịch trình hoạt động từng xe trong ngày 1">
        <div class="section-hdr">
          <h2 id="hdr-gantt">Lịch trình từng xe trong ngày 1 (bấm hoặc kéo để tua giờ, rê chuột xem chi tiết)</h2>
          <span class="stage-tip" id="stage-tip">3D: kéo trái xoay, kéo phải dịch, cuộn chuột phóng to.</span>
          <span class="mono-note" id="gantt-meta">-</span>
        </div>
        <div class="gantt-scroll" id="gantt-scroll">
          <canvas id="canvas-gantt"></canvas>
        </div>
      </section>
    </div>
  </section>

  <section class="main-panel" role="tabpanel" id="panel-whatif" aria-labelledby="tab-whatif" hidden="until-found">
    <div class="analytics-inner" id="whatif-inner"></div>
  </section>

  <section class="main-panel" role="tabpanel" id="panel-analytics" aria-labelledby="tab-analytics" hidden="until-found">
    <div class="analytics-inner">
      <div class="card" id="card-packages"></div>
      <div class="card">
        <h2 id="hdr-sens">2. Thử thay đổi từng điều kiện để xem số xe đổi ra sao</h2>
        <p class="lead" id="lead-sens">Chọn từng thẻ bên dưới. Mỗi dòng là kết quả máy chạy thử 5 lượt độc lập (mỗi lượt 5 ngày liên tiếp = 136.850 giây) cho cả 4 line đi chung 1 cửa cuốn.</p>
        <div class="tablist" role="tablist" aria-label="Chọn nhóm điều kiện so sánh" id="sens-tablist">
          <button type="button" role="tab" id="stab-grids" aria-selected="true" tabindex="0">Tăng giảm từng loại xe</button>
          <button type="button" role="tab" id="stab-q1" aria-selected="false" tabindex="-1">Nhập kho ACR</button>
          <button type="button" role="tab" id="stab-q2" aria-selected="false" tabindex="-1">Băng tải 97 s hay 194 s</button>
          <button type="button" role="tab" id="stab-q3" aria-selected="false" tabindex="-1">Cách gom AGV và bãi đỗ</button>
          <button type="button" role="tab" id="stab-q4" aria-selected="false" tabindex="-1">Tỷ lệ lỗi và sạc CTU</button>
          <button type="button" role="tab" id="stab-amm" aria-selected="false" tabindex="-1">Thao tác tay gắp AMM</button>
          <button type="button" role="tab" id="stab-init" aria-selected="false" tabindex="-1">Tồn đầu Ngày 1</button>
        </div>
        <div class="sub-panels" id="sens-panels"></div>
      </div>
      <div class="card" id="card-calibration"></div>
      <div class="card" id="card-diff"></div>
    </div>
  </section>

  <section class="main-panel" role="tabpanel" id="panel-issues" aria-labelledby="tab-issues" hidden="until-found">
    <div class="analytics-inner" id="issues-inner"></div>
  </section>

  <section class="main-panel" role="tabpanel" id="panel-guide" aria-labelledby="tab-guide" hidden="until-found">
    <div class="analytics-inner" id="guide-inner"></div>
  </section>
</main>

<div class="floating-tip" id="floating-tip" hidden></div>
<div class="donut-tip" id="donut-tip" role="tooltip" hidden></div>

<script>__THREE_JS__</script>
<script>__ORBIT_JS__</script>
<script>
const DES_REPORT_GZ_B64 = "__REPORT_GZ_B64__";
const DES_TRACES_META_GZ_B64 = "__TRACES_META_GZ_B64__";
const DES_SCENARIO_GZ_B64 = __SCENARIO_CHUNKS_JSON__;
const GLB_B64 = __GLB_JSON__;
const SVG_URIS = __SVG_JSON__;
let DES_REPORT = null;
let DES_TRACES = null;
let NOTE_POOL = [];
let STATES = ['LoadedTravel', 'EmptyTravel', 'Blocked', 'LoadUnload', 'Charging', 'Idle'];
let STATE_COLORS = ['#facc15', '#f97316', '#1d4ed8', '#a855f7', '#10b981', '#94a3b8'];
let SCENARIO_KEYS = [];
const SCENARIO_CACHE_MAX = 2;
const scenarioCacheOrder = [];
let scenarioLoadSeq = 0;

async function decodeGzBytes(b64) {
  const binStr = atob(b64);
  const bytes = new Uint8Array(binStr.length);
  for (let i = 0; i < binStr.length; i++) bytes[i] = binStr.charCodeAt(i);
  const ds = new DecompressionStream('gzip');
  const stream = new Blob([bytes]).stream().pipeThrough(ds);
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

async function decodeGzJson(b64) {
  const binStr = atob(b64);
  const bytes = new Uint8Array(binStr.length);
  for (let i = 0; i < binStr.length; i++) bytes[i] = binStr.charCodeAt(i);
  const ds = new DecompressionStream('gzip');
  const stream = new Blob([bytes]).stream().pipeThrough(ds);
  const txt = await new Response(stream).text();
  return JSON.parse(txt);
}
const glbBytesMap = {};

function unpackScenarioSegs(sc, encoding) {
  if (encoding !== 'delta_cs_cm_v1' || !sc || sc._unpacked) return sc;
  const vehs = sc.vehicles || [];
  for (let vi = 0; vi < vehs.length; vi++) {
    const segs = vehs[vi].segs || [];
    let curCs = 0;
    for (let i = 0; i < segs.length; i++) {
      const s = segs[i];
      const t0Cs = curCs + s[0];
      const t1Cs = t0Cs + s[1];
      curCs = t1Cs;
      s[0] = t0Cs * 0.01;
      s[1] = t1Cs * 0.01;
      const pts = s[3];
      for (let j = 0; j < pts.length; j++) pts[j] *= 0.01;
    }
  }
  sc._unpacked = true;
  return sc;
}

const VIRTUAL_SCENARIO_CFGS = {
  fast11_three_tier: {
    n_acr: 14, n_ctu: 27, n_agv: 16, n_amm: 2,
    inbound: 300, ctu_avail: 0.95, init_stock_mode: 'steady',
    amm_max_batch: 5, conv_s: 194, rack_policy: 'three_tier_only', pull_trigger_mode: 'box_place', n_shifts: 1,
  },
  fast11_rigid: {
    n_acr: 14, n_ctu: 27, n_agv: 16, n_amm: 2,
    inbound: 300, ctu_avail: 0.95, init_stock_mode: 'steady',
    amm_max_batch: 5, conv_s: 194, rack_policy: 'rigid_3_2', pull_trigger_mode: 'box_place', n_shifts: 1,
  },
  pull_box_place_1box: {
    n_acr: 14, n_ctu: 27, n_agv: 16, n_amm: 2,
    inbound: 300, ctu_avail: 0.95, init_stock_mode: 'steady',
    amm_max_batch: 5, conv_s: 194, rack_policy: 'flexible', pull_trigger_mode: 'box_place_1box', n_shifts: 1,
  },
  pull_legacy_piece: {
    n_acr: 14, n_ctu: 27, n_agv: 16, n_amm: 2,
    inbound: 300, ctu_avail: 0.95, init_stock_mode: 'steady',
    amm_max_batch: 5, conv_s: 194, rack_policy: 'flexible', pull_trigger_mode: 'legacy_piece', n_shifts: 1,
  },
};

async function ensureScenarioLoaded(key) {
  if (!DES_TRACES) return null;
  if (DES_TRACES.scenarios[key]) {
    const idx = scenarioCacheOrder.indexOf(key);
    if (idx >= 0) scenarioCacheOrder.splice(idx, 1);
    scenarioCacheOrder.push(key);
    return DES_TRACES.scenarios[key];
  }
  if (key in VIRTUAL_SCENARIO_CFGS) {
    const res = runBrowserDES(VIRTUAL_SCENARIO_CFGS[key]);
    const sc = res.trace;
    sc.label = (SCENARIO_LABELS[currentLang] && SCENARIO_LABELS[currentLang][key]) || key;
    DES_TRACES.scenarios[key] = sc;
    return sc;
  }
  const chunkB64 = DES_SCENARIO_GZ_B64[key];
  if (!chunkB64) return null;
  const sc = unpackScenarioSegs(await decodeGzJson(chunkB64), DES_TRACES.trace_encoding);
  DES_TRACES.scenarios[key] = sc;
  scenarioCacheOrder.push(key);
  while (scenarioCacheOrder.length > SCENARIO_CACHE_MAX) {
    const evictKey = scenarioCacheOrder.shift();
    if (evictKey && evictKey !== key && evictKey !== currentKey && evictKey !== 'custom_live' && !(evictKey in VIRTUAL_SCENARIO_CFGS)) {
      delete DES_TRACES.scenarios[evictKey];
    }
  }
  return sc;
}

function noteText(v) {
  if (typeof v === 'number') return NOTE_POOL[v] || '';
  return v ? String(v) : '';
}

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
    tabWhatif: 'Thử chỉnh số xe',
    tabAnalytics: 'Bảng số liệu',
    tabIssues: 'Điểm vấn đề',
    tabGuide: 'Hướng dẫn dùng',
    optGroupMain: 'Phương án đủ 4 line (488 mã linh kiện)',
    optGroupBench: 'Kiểm chứng khớp mẫu FlexSim cũ (chỉ 23 mã FUSER)',
    fbTitle: 'Trình duyệt này chưa bật đồ họa 3D.',
    fbDesc: 'Bấm nút bên dưới để chuyển sang <b>Sơ đồ 2D</b>. Mọi xe, màu tải 80 giá STD và lịch trình vẫn hiển thị đầy đủ.',
    btnSwitch2d: 'Mở Sơ đồ 2D',
    cams: { overview: 'Toàn xưởng', warehouse: 'Kho & băng tải', upper: 'FUSER và CONV', lower: 'DLP và IMAGE', hanc: 'Kệ Cellcon', station: 'Cận cảnh trạm K' },
    btnStdInv: 'Tồn kho trực tiếp',
    btnStdHeat: 'Tải thùng/ngày',
    btnToggleAlerts: 'Nhãn gọi xe',
    btnToggleAlertsTitle: 'Bật hoặc tắt các hộp báo gọi xe trên mô hình 3D',
    btnMeasure: 'Đo kích thước',
    btnMeasureTitle: 'Kéo đo chiều dài (m) và diện tích (m²) tỷ lệ thật 1:1 trên cả 3D và 2D',
    btnMeasLen: 'Đo dài (m)',
    btnMeasArea: 'Đo diện tích (m²)',
    btnMeasUndo: '↩ Xóa cuối',
    btnMeasUndoTitle: 'Xóa đoạn đo gần nhất (Ctrl+Z)',
    btnMeasClear: 'Xóa hết',
    measPresetPlaceholder: 'Xem nhanh kích thước khu vực...',
    measHintLen: 'Kéo nối tiếp từng đoạn để tự cộng tổng (bắt dính đầu mút ≤1m) · Esc thoát',
    measHintArea: 'Giữ chuột trái kéo khung chữ nhật để đo diện tích (m²) · Esc thoát',
    measLiveLen: (d, dx, dz, cum) => cum ? `Đang đo: ${d} m (ΔX ${dx} · ΔZ ${dz}) → Tổng: ${cum} m` : `Đang đo dài: ${d} m (ΔX ${dx} · ΔZ ${dz})`,
    measLiveArea: (w, h, a) => `Đang đo diện tích: ${w} × ${h} m = ${a} m²`,
    measTotalLen: (n, mStr, sStr, minStr) => `Tổng ${n} đoạn: ${mStr} m (~${sStr} s · ${minStr} ph @ 25 m/ph)`,
    measTotalArea: (n, aStr) => `Tổng DT (${n}): ${aStr} m²`,
    measFloorTotal: (n, mStr, sStr) => `Tổng ${n} đoạn: ${mStr} m (~${sStr} s)`,
    measPresets: [
      { id: 'ams_b2', kind: 'area', name: 'Kho AMS Block 2', x1: -92.5, z1: 0.95, x2: -65.0, z2: 21.45 },
      { id: 'ams_b3', kind: 'area', name: 'Kho AMS Block 3', x1: -92.5, z1: -21.45, x2: -65.0, z2: -0.95 },
      { id: 'ams_conv', kind: 'area', name: 'Cụm băng tải kho AMS', x1: -65.4, z1: -21.3, x2: -60.3, z2: 21.3 },
      { id: 'line_fuser', kind: 'area', name: '1 line lắp ráp (FUSER)', x1: 38.0, z1: -15.1, x2: 57.5, z2: -9.9 },
      { id: 'all_4lines', kind: 'area', name: 'Cả 4 line lắp ráp (2×2)', x1: 38.0, z1: -15.1, x2: 78.5, z2: -2.9 },
      { id: 'cellcon_amm', kind: 'area', name: 'Khu 4 giá Cellcon & AMM', x1: -61.8, z1: 12.2, x2: -50.8, z2: 21.2 },
      { id: 'ctu_area', kind: 'area', name: 'Khu chờ & sạc CTU', x1: -59.6, z1: 5.2, x2: -42.0, z2: 15.6 },
      { id: 'agv_area', kind: 'area', name: 'Bãi soạn & sạc AGV', x1: -31.5, z1: -10.5, x2: -15.5, z2: -2.5 },
      { id: 'pt1_shutter', kind: 'len', name: 'Cửa xuất CTU → Cửa cuốn', x1: -59.9, z1: -0.8, x2: 0.0, z2: -0.8 },
      { id: 'shutter_img', kind: 'len', name: 'Cửa cuốn → cuối IMAGE', x1: 0.0, z1: -5.5, x2: 78.5, z2: -5.5 },
    ],
    btnFullscreen: 'Toàn màn hình',
    btnExitFullscreen: 'Thoát toàn màn hình',
    btnCleanView: 'Ẩn giao diện',
    btnCleanViewTitle: 'Tắt toàn bộ nút, bảng thông số, thẻ, nhãn chữ và dây gọi xe để chỉ xem vật thể di chuyển (phím H)',
    btnCleanRestore: 'Hiện giao diện',
    btnCleanRestoreTitle: 'Bật lại toàn bộ giao diện, bảng thông số, nhãn chữ và trạng thái gọi xe (phím H hoặc Esc)',
    cleanBarLabel: 'Chuyển góc máy và hiện giao diện',
    cleanCamGroupLabel: 'Chuyển nhanh 3 góc máy trình chiếu',
    btnCleanCamKho: 'Góc kho AMS',
    btnCleanCamKhoTitle: 'Di chuyển mượt sang góc Kho AMS & băng tải (phím 1)',
    btnCleanCamLine: 'Góc line',
    btnCleanCamLineTitle: 'Di chuyển mượt sang góc Line lắp ráp (phím 2)',
    btnCleanCamTour: 'Tour video',
    btnCleanCamTourStop: 'Dừng Tour',
    btnCleanCamTourTitle: 'Chạy tự động Tour video 8 phân cảnh bám hành trình thùng hàng (phím 4)',
    btnCleanCamFollow: 'Theo xe',
    btnCleanCamFollowTitle: 'Soi camera góc nhìn thứ 1 / thứ 3 của xe ACR, CTU, AGV, AMM (phím 5 · V · [ ])',
    btnHudTour: '▶ Tour video',
    btnHudTourStop: '⏹ Dừng Tour',
    btnHudFollow: '🎥 Theo xe (1/3)',
    vcam3rd: 'Thứ 3',
    vcam1st: 'Thứ 1',
    vcam3rdTitle: 'Góc nhìn thứ 3 bám sau xe — kéo chuột để xoay quanh xe (phím V)',
    vcam1stTitle: 'Góc nhìn thứ 1 từ mũi xe — kéo chuột để liếc trái/phải (phím V)',
    vcamPrevTitle: 'Xe trước cùng loại (phím [)',
    vcamNextTitle: 'Xe kế tiếp cùng loại (phím ])',
    vcamCloseTitle: 'Thoát chế độ theo xe (Esc)',
    vcamDockLabel: 'Điều khiển camera góc nhìn thứ 1 và thứ 3 theo xe',
    btnCleanCamOverview: 'Tổng thể mặt bằng line AMS',
    btnCleanCamOverviewTitle: 'Di chuyển mượt sang góc Tổng thể mặt bằng line AMS (phím 3)',
    shiftLbl: i => ['Ngày 1 (T2)', 'Ngày 2 (T3)', 'Ngày 3 (T4)', 'Ngày 4 (T5)', 'Ngày 5 (T6)'][i] || `Ngày ${i + 1}`,
    shiftShort: i => `Ngày ${i + 1}`,
    clockFmt: (sh, m, maxM, rem, hms, sec) => `${['N1(T2)', 'N2(T3)', 'N3(T4)', 'N4(T5)', 'N5(T6)'][sh] || ('N' + (sh + 1))} · Máy ${m}/${maxM} · Takt 115s (còn ${rem}s) · ${hms} [${sec.toFixed(1)} s]`,
    clockTitle: 'Nhịp sản xuất (Takt) = 115 giây/máy (238 máy/ngày) · Đồng hồ xưởng 07:45–17:15 (nghỉ 10:00–10:10, trưa 11:30–12:30, 15:00–15:10: dây chuyền và xe cùng tạm dừng)',
    hdrWatchlist: 'Sắp chạm ngưỡng / Đang chờ xe',
    hdrStdInsp: 'Tồn kho giá STD đang chọn',
    btnSawShift: 'Ngày này',
    btnSawAll: 'Cả 5 ngày',
    stdEmpty: 'Bấm vào 1 giá STD trên 3D/2D hoặc 1 mã ở danh sách trên để xem tồn kho theo pcs & biểu đồ tồn kho trên giá.',
    stdInitNoteByMode: mode => mode === 'zero'
      ? 'Đầu Ngày 1 = 0: toàn bộ 488 mã bắt đầu trống tại 07:45, hệ thống gọi cấp đợt 1 đồng loạt để đo thời gian chờ khởi động.'
      : mode === 'one_box'
        ? 'Đầu Ngày 1 = sẵn 1 thùng/mã: dây chuyền chạy ngay 07:45, theo dõi các mã tiêu thụ nhanh bị hụt thùng đầu trước khi thùng thứ 2 kịp về.'
        : 'Đầu Ngày 1 = đủ tồn kho ban đầu: đã bố trí sẵn tồn kho trên ngưỡng gọi hàng trước 07:45. Giờ nghỉ: dây chuyền và xe cùng tạm dừng.',
    startupTitle: (mode, rackPolicy, pullMode) => mode === 'zero'
      ? 'Khởi động Ngày 1 (tồn đầu = 0 · 488 mã trống)'
      : mode === 'one_box'
        ? 'Khởi động Ngày 1 (tồn đầu = sẵn 1 thùng/mã)'
        : pullMode === 'box_place_1box'
          ? 'Cảnh báo dừng line — Ép chỉ 1 thùng/mã (chưa có thùng đệm nhóm mã nhanh)'
          : rackPolicy === 'rigid_3_2'
            ? 'Cảnh báo dừng line — Ép cứng cũ (≤3 CTU / ≤2 AGV)'
            : 'Tình trạng tồn kho Ngày 1',
    startupReady: (allM, linesStr) => allM > 0
      ? `Chờ đủ 488 mã (4 line): ${allM.toFixed(1)} ph (${linesStr})`
      : 'Cả 4 line sẵn sàng chạy ngay tại 07:45 (0 ph chờ)',
    startupMissed: (missStr, d1, d25, nSku) => `Hụt Ngày 1: ${missStr} máy · Thiếu N1: ${d1} lượt (${nSku} mã) · N2–N5: ${d25} lượt`,
    wlCount: (nWarn, nCrit) => nCrit > 0 ? `${nCrit} cạn · ${nWarn} chờ` : `${nWarn} đang chờ`,
    wlNoAlert: 'Toàn bộ 488 mã đều an toàn trên ngưỡng gọi hàng.',
    wlMinLeft: m => `${m.toFixed(1)} ph`,
    wlAssigned: (vid, eta) => `${vid} (${eta}s)`,
    wlQueued: 'Chờ điều xe',
    wlSafe: 'An toàn',
    wlCrit: 'Cạn tồn (0)',
    stdLineTitle: (u, s) => `${u} · ${s}`,
    stdSawTitle: (code, scope) => `Biểu đồ tồn kho trên giá: ${code} (${scope})`,
    stdRateFmt: (u, q) => `${u}pcs/máy · ${q}pcs/thùng`,
    invLegend2d: 'Tồn kho STD:',
    invBins: [['An toàn', '#16a34a'], ['Chờ cấp (≤ ngưỡng)', '#f59e0b'], ['Vừa cấp +1', '#10b981'], ['Cạn tồn', '#dc2626']],
    lblThreshold: 'Ngưỡng',
    lblCodeUnit: 'mã',
    lblBoxShort: 'th',
    fleetTitle: f => `Bấm để ẩn hoặc hiện xe ${f}`,
    door3d: 'CỬA CUỐN CHUNG (4.8m)',
    webglErrHud: 'Không mở được 3D, hãy chuyển sang Sơ đồ 2D',
    lblKpiTotal: 'Tổng số xe',
    lblKpiStop: 'Tình trạng line (5 ngày)',
    lblKpiDoor: 'Qua cửa cuốn (2 chiều)',
    lblKpiMoving: 'Xe đang chạy lúc này',
    hdrUtil: 'Tỷ lệ xe hoạt động',
    donutAll: 'Cả ngày',
    donutCum: 'Từ đầu ngày',
    donutTitle: 'Đổi giữa trung bình ngày đang chọn và tính từ 07:45 đến giờ hiện tại',
    donutHint: 'Chạm từng màu trên vòng tròn để xem % · Tích trạng thái bên dưới để hiện cố định',
    hdrLegend: 'Ý nghĩa màu sắc (tích để lọc & hiện %)',
    btnStateAll: 'Hiện tất cả',
    hdrBlocking: 'Chi tiết chờ đường / kẹt (TB 5 ngày)',
    blkTrack: 'Kẹt đường',
    blkBatch: 'Chờ gom 300s',
    blkMinor: 'Lỗi nhỏ',
    blkUnitMin: 'ph',
    blkTopHdr: 'Top điểm kẹt nặng nhất (phút/ngày · % tổng chờ):',
    blkNone: 'Không có dữ liệu chờ đường.',
    legendItems: ['Đang chở hàng', 'Chạy không tải', 'Chờ đường / kẹt', 'Lấy / giao thùng', 'Đang sạc (20 s)', 'Nghỉ tại bãi'],
    legendShort: ['Chở hàng', 'Không tải', 'Chờ đường', 'Giao thùng', 'Sạc', 'Nghỉ'],
    hdrInspector: 'Xe đang chọn',
    inspectorEmpty: 'Bấm vào 1 xe trên Sơ đồ 2D hoặc 1 dòng trên lịch trình bên dưới để xem xe đang làm gì.',
    btnPlay: 'Chạy',
    btnPause: 'Tạm dừng',
    btnPlayTitle: 'Chạy hoặc tạm dừng (phím Space)',
    btnRewTitle: 'Tua lùi 5 giây mô phỏng (phím ← · giữ Shift: -60 s)',
    btnFwdTitle: 'Tua tiến 5 giây mô phỏng (phím → · giữ Shift: +60 s)',
    fsBarAria: 'Điều khiển chạy mô phỏng toàn màn hình',
    fsKbdHint: 'Space Chạy/Dừng · ←/→ ±5s · Shift ±60s',
    toastPlay: '▶ Đang chạy',
    toastPause: '⏸ Đã tạm dừng',
    btnReset: 'Về đầu ngày',
    btnJumpStop: 'Đến lúc dừng line',
    btnJumpTitle: 'Chỉ bật ở phương án có xảy ra dừng line',
    hdrGantt: 'Lịch trình từng xe trong ngày đang chọn (giờ nghỉ 10:00, 11:30, 15:00 dừng đồng bộ · bấm/kéo để tua)',
    tip3d: '3D: kéo trái xoay, phải dịch, cuộn phóng to; bấm vào giá STD để xem tồn kho.',
    tip2d: '2D: bấm vào xe hoặc giá STD để xem chi tiết tồn kho bên phải.',
    heat2d: 'Tải STD (th/ngày):',
    hdrSens: '2. Thử thay đổi từng điều kiện để xem số xe đổi ra sao',
    leadSens: 'Chọn từng thẻ bên dưới. Mỗi dòng là kết quả máy chạy thử 5 lượt độc lập (mỗi lượt 5 ngày liên tiếp = 136.850 giây) cho cả 4 line đi chung 1 cửa cuốn.',
    stabs: {
      'stab-grids': 'Tăng giảm từng loại xe',
      'stab-q1': 'Nhập kho ACR',
      'stab-q2': 'Băng tải 97 s hay 194 s',
      'stab-q3': 'Cách gom AGV và bãi đỗ',
      'stab-q4': 'Tỷ lệ lỗi và sạc CTU',
      'stab-amm': 'Thao tác tay gắp AMM',
      'stab-init': 'Tồn đầu Ngày 1',
    },
    unitVeh: n => `${n} xe`,
    noStopPill: 'Không dừng line',
    noStopSub: 'Không thiếu hàng trong cả 5 ngày (T2–T6)',
    stopAtPill: s => `Dừng lúc ${s} s`,
    doorRate: n => `${n}/giờ`,
    doorPeakSub: p => `Giờ đông nhất: ${p} lượt`,
    hudDoor: (n, p) => `Cửa cuốn: ${n}/giờ (đông nhất ${p}, cả 2 chiều)`,
    blockedNow: b => `Đang chờ đường: ${b} xe`,
    hudActivity: (a, t, b) => `${a}/${t} xe đang chạy | ${b} chờ đường`,
    noneText: 'Không có',
    donutMeta: (blk, ld) => `Chờ ${blk}% | Giao ${ld}%`,
    donutTipActive: u => `Hoạt động: ${u}%`,
    donutTipPin: 'Bấm màu để ghim % bên dưới',
    donutTipUnpin: 'Đang ghim · bấm để bỏ',
    donutTipMin: m => `${m >= 10 ? m.toFixed(0) : m.toFixed(1)} ph`,
    donutTipScopeAll: 'cả ngày',
    donutTipScopeCum: 'từ 07:45',
    donutTipAllTitle: 'Tổng hoạt động',
    ganttMeta: (n, h) => `${n} xe | 1 ngày = ${h} s (7,6h chạy · nghỉ dừng đồng bộ)`,
    tipSeg: (id, st, t0, t1, dur, full, empty, note) =>
      `<strong>${id}</strong>: ${st}<br>Từ ${t0} s đến ${t1} s (${dur} s)<br>Thùng đầy: ${full} | Vỏ rỗng: ${empty}<br>${note}`,
    tipIdle: (id, t) => `<strong>${id}</strong>: Nghỉ tại bãi (${t} s)`,
    inspHtml: (id, fleet, col, st, x, z, full, empty, note, util, blk, chg) =>
      `<strong>${id}</strong> (${fleet}): <span class="swatch" style="display:inline-block;background:${col}"></span> <b>${st}</b><br>Vị trí: (${x} m, ${z} m) | Đầy: ${full} | Rỗng: ${empty}<br>Việc hiện tại: ${note}<br>Cả ngày chạy: <b>${util}%</b> (chờ đường ${blk}%, sạc ${chg}%)`,
    barTitle: o => `Chở hàng ${o.LoadedTravel}% | Không tải ${o.EmptyTravel}% | Chờ đường ${o.Blocked}% | Giao nhận ${o.LoadUnload}% | Sạc ${o.Charging}%`,
    tblNoStop: 'Không dừng',
    tblStop: (m, k, n) => `${m} lần (${k}/${n} lượt)`,
    tblDoor: (a, p) => `${a}/h (đông ${p})`,
    tblCols: f => ['Phương án', 'ACR/CTU/AGV/AMM', 'ACR %', 'CTU %', 'AGV %', 'AMM %', `${f} (chờ)`, 'AGV (th/ch)', 'AMM (hộp/ch)', 'Chờ CTU (95%)', 'Cửa cuốn (2 chiều)', 'Dừng line (5 ngày)'],
    p95Title: '95% số lần gọi thùng Oricon được CTU giao xong trong khoảng thời gian này (chỉ 5% chuyến kẹt nặng hoặc lỗi mới lâu hơn)',
    pkgTitle: '1. So sánh các phương án xe cho cả 4 line (488 mã, 1.095,07 thùng/ngày)',
    pkgLead: 'Áp đúng điều kiện khách hàng trong Dữ liệu mô phỏng 4 line 1 (2).xlsx trên đường 1 làn không vượt (giữ khoảng cách an toàn 2 m, không xuyên nhau): tốc độ 25 m/phút, sạc 20 s, ACR và CTU chạy 1 đổi 1 (1 thùng đầy đổi 1 vỏ rỗng, từ gốc C, trả vỏ điểm 32 mất 13 s), AGV xuất phát từ gốc A sát cửa cuốn (quãng đường đi/về 235–263 m, nhận 100 s + cấp và thu vỏ 100 s/thùng khóa làn giữa, qua điểm 32 không dừng), AMM trọn gói 127 s/hộp Cellcon. Dòng tô xanh là phương án đề xuất.',
    pkgCap: 'Kết quả trung bình qua 5 lượt chạy thử (mỗi lượt 5 ngày liên tiếp, 0 va chạm)',
    pkgNote: 'Ghi chú: Cột <b>Chờ CTU (95%)</b> là mức thời gian mà 95% số lần gọi thùng Oricon nhận được hàng (chỉ 5% chuyến kẹt đường hoặc lỗi mới lâu hơn). Riêng chi phí AGV mới tham khảo (8.857 USD/xe = 5.218 thân + 3.639 khung tự động): 15 xe là <b>132.855 USD</b>, 16 xe là <b>141.712 USD</b>, 17 xe là <b>150.569 USD</b> (chưa gồm ACR, CTU, AMM).',
    caps: {
      acr: 'Thử tăng số ACR (chỉ xuất hàng + cấp Hancon, chưa tính nhập kho)',
      ctu: 'Thử tăng số CTU (1 thùng đầy đổi 1 vỏ rỗng, tốc độ 25 m/phút, sạc 20 s theo dữ liệu khách hàng, không lỗi 100%)',
      agv: 'Thử tăng số AGV (quãng đường đi/về từ gốc A, 25 m/phút, gom tối đa 3 thùng khác công đoạn, nhận 100 s + cấp và thu vỏ 100 s/thùng, sạc 20 s)',
      amm: 'Thử tăng số AMM (khay trên tối đa 5 hộp Cellcon, trọn gói 127 s/hộp, sạc 20 s)',
      q1: 'Ảnh hưởng của lượng thùng nhập kho dùng chung ACR (và khi chia 2 khu Block 2, Block 3)',
      q2: 'So sánh thời gian băng tải xuất kho (97 s hay 194 s), sức chứa băng tải (20 hay 8 thùng, chặn ngược ACR) và tải cấp Hancon',
      q2Note: 'Sức chứa vật lý băng tải xuất kho AMS: <b>20 thùng Oricon</b> (4 vị trí chờ tại cửa xuất CTU + 16 vị trí tích lũy trên băng tải chính phía Đông, bước 0,75 m). Ở trạng thái vận hành ổn định (Phương án B), lượng thùng đỉnh khoảng 14/20 thùng nên không chặn ngược ACR; nếu thu hẹp vùng đệm còn 8 thùng (hoặc dồn tải khởi động đầu Ngày 1 = 0), băng tải sẽ đầy và chặn trực tiếp ACR tại cổng xả Block 2/3 (mục <b>Đầy băng tải ra</b>).',
      q3: 'Ảnh hưởng của từng quy tắc AGV (khác công đoạn, tách điểm thu vỏ gầm bàn, cấp+thu 74 / 100 / 120 s, gốc A so với bãi xa)',
      q4: 'Ảnh hưởng của tỷ lệ CTU chạy không lỗi (100% xuống 85% và chạy thử 27,3%), thời gian sạc (10 / 20 / 30 s) và tốc độ đo thực tế',
      q4Note: 'Lưu ý dòng chạy thử 27,3%: mô phỏng theo đúng tỷ lệ 8/11 chuyến gặp sự cố (mỗi lỗi xử lý trong 6 phút). Nếu ngoài xưởng sự cố nặng mất 15 đến 30 phút thì 25 CTU vẫn thiếu nặng.',
      ammDet: 'So sánh điều kiện khách hàng 127 s/cellcon với mức thử nghiệm cũ (60 s mỗi bước), chở tối đa 6 hay 5 hộp',
      q5Init: 'So sánh 3 kịch bản tồn đầu Ngày 1 (T2) trên Phương án B 59 xe (14 ACR, 27 CTU, 16 AGV, 2 AMM)',
      q5StartupCap: 'Chi tiết thời gian chờ khởi động Ngày 1, máy hụt Ngày 1 và phục hồi Ngày 2–5 (trung bình 5 lượt)',
      q5StartupCols: ['Kịch bản tồn đầu Ngày 1', 'Đủ cả 4 line', 'Chờ từng line (FUSER / CONV / DLP / IMAGE)', 'Máy hụt Ngày 1 (4 line)', 'Thiếu Ngày 1', 'Thiếu Ngày 2–5', 'Số mã bị thiếu'],
      q5Note: 'Quy tắc bố trí tồn kho ban đầu (gọi bù theo tiêu thụ / PULL): cần đặt sẵn đủ tồn kho trên ngưỡng gọi hàng tại dây chuyền trước giờ chạy 07:45. Giờ nghỉ 10:00–10:10, trưa 11:30–12:30, 15:00–15:10: dây chuyền và xe cùng tạm dừng. Khi tồn đầu = 0, dù phát lệnh gọi đợt 1 đồng loạt cho cả 488 mã, đội xe vẫn mất nhiều giờ mới cấp đủ thùng đầu tiên; khi sẵn 1 thùng/mã, dây chuyền chạy ngay 07:45 nhưng các mã tiêu thụ nhanh vẫn cạn trước khi thùng thứ 2 kịp về; chỉ khi bố trí đủ tồn kho ban đầu trước 07:45 mới đạt 0 lần dừng cả tuần.',
    },
    calTitle: '3. Đối chiếu với bản chạy thử FlexSim cũ (23 mã riêng line FUSER, 5 ngày)',
    calLead: 'Tách riêng phần xe thực sự chạy việc và phần bị chờ xếp hàng nối đuôi ở bãi đỗ (do không có nhánh rẽ tránh nhau như trong ảnh chụp FlexSim).',
    calCap: 'So sánh mô phỏng này với ảnh chụp FlexSim trước đây',
    calCols: ['Bài thử', 'Số xe', 'Dừng line đầu tiên', 'Số chuyến (5 ngày)', 'Xe chạy thực tế', 'Nếu cộng chờ xếp hàng ở bãi', 'Kết quả FlexSim cũ'],
    calStop: (s, part) => `Dừng lúc ${s} s (${part})`,
    calNoStop: 'Không dừng line',
    calTrips: (t, ps) => `${t} (${ps}/ngày)`,
    calNa: 'Không áp dụng (chỉ có 1 xe)',
    calEquiv: (ctu, blk, acr) => `CTU ${ctu}% (riêng chờ xếp hàng ${blk}%), ACR ${acr}%`,
    calRefStop: (s, ctu, acr) => `Dừng lúc ${s} s (CTU ${ctu}%, ACR ${acr}%)`,
    calRefOk: (tr, cr, ar) => `Không dừng, ${tr} chuyến (CTU ${cr.join(' đến ')}%, ACR ${ar.join(' đến ')}%)`,
    diffTitle: '4. Kiểm tra file Excel nguồn duy nhất (Dữ liệu mô phỏng 4 line 1 (2).xlsx)',
    diffToggle: 'Bấm để mở chi tiết',
    diffFixed: 'Toàn bộ dự án dùng duy nhất file Dữ liệu mô phỏng 4 line 1 (2).xlsx: 0 lỗi #, 0 link ngoài, 0 mã trùng cờ, 0 lỗi STD19; đủ 488/488 quãng đường đi/về riêng cho CTU, AMM, AGV và đầy đủ điều kiện vận hành (25 m/phút, sạc 20 s, AGV nhận 100 s + cấp và thu vỏ 100 s/thùng, AMM 127 s/hộp Cellcon).',
    diffFile: 'File nguồn',
    diffHash: 'Mã kiểm tra tệp',
    diffClean: 'Trạng thái kiểm tra',
  },
  ja: {
    docTitle: 'AMS 4ライン 部品供給シミュレーション（3D・2D・集計表）',
    brandTitle: 'AMS 4ライン シミュレーション',
    brandSub: 'オフライン再生：4車種・STD棚 80箇所',
    lblScenario: '案の選択：',
    tab3d: '3D表示',
    tab2d: '2D平面図',
    tabWhatif: '台数調整',
    tabAnalytics: '集計表',
    tabIssues: '検討課題',
    tabGuide: '使い方',
    optGroupMain: '4ライン全体案（488品番）',
    optGroupBench: '旧FlexSim試算との照合（FUSER単独 23品番）',
    fbTitle: 'このブラウザでは3D表示（WebGL）を起動できません。',
    fbDesc: '下のボタンから <b>2D平面図</b> に切り替えてください。全車両・STD棚負荷・タイムチャートをそのまま確認できます。',
    btnSwitch2d: '2D平面図を開く',
    cams: { overview: '工場全体', warehouse: '倉庫・コンベア', upper: 'FUSER・CONV', lower: 'DLP・IMAGE', hanc: 'HAN_C棚', station: '工程クローズアップ' },
    btnStdInv: 'リアルタイム在庫',
    btnStdHeat: '供給負荷(箱/直)',
    btnToggleAlerts: '配車ラベル',
    btnToggleAlertsTitle: '3D画面の配車アラート表示を切替',
    btnMeasure: '寸法計測',
    btnMeasureTitle: '3D・2D上で実寸1:1の長さ(m)と面積(m²)をドラッグ計測',
    btnMeasLen: '長さ (m)',
    btnMeasArea: '面積 (m²)',
    btnMeasUndo: '↩ 1つ戻す',
    btnMeasUndoTitle: '直前の計測区間を取り消す (Ctrl+Z)',
    btnMeasClear: '全消去',
    measPresetPlaceholder: '主要エリア寸法を即表示...',
    measHintLen: '左ドラッグで連続計測・自動合算 (端点1m内スナップ) · Escで終了',
    measHintArea: '左ドラッグで矩形面積計測 (m²) · Escで終了',
    measLiveLen: (d, dx, dz, cum) => cum ? `計測中: ${d} m (ΔX ${dx} · ΔZ ${dz}) → 合計: ${cum} m` : `計測中: ${d} m (ΔX ${dx} · ΔZ ${dz})`,
    measLiveArea: (w, h, a) => `面積計測中: ${w} × ${h} m = ${a} m²`,
    measTotalLen: (n, mStr, sStr, minStr) => `合計 ${n}区間: ${mStr} m (約${sStr}秒 · ${minStr}分 @ 25m/分)`,
    measTotalArea: (n, aStr) => `合計面積 (${n}): ${aStr} m²`,
    measFloorTotal: (n, mStr, sStr) => `合計 ${n}区間: ${mStr} m (約${sStr}秒)`,
    measPresets: [
      { id: 'ams_b2', kind: 'area', name: 'AMS倉庫 Block 2', x1: -92.5, z1: 0.95, x2: -65.0, z2: 21.45 },
      { id: 'ams_b3', kind: 'area', name: 'AMS倉庫 Block 3', x1: -92.5, z1: -21.45, x2: -65.0, z2: -0.95 },
      { id: 'ams_conv', kind: 'area', name: 'AMSコンベア帯', x1: -65.4, z1: -21.3, x2: -60.3, z2: 21.3 },
      { id: 'line_fuser', kind: 'area', name: '1ライン (FUSER)', x1: 38.0, z1: -15.1, x2: 57.5, z2: -9.9 },
      { id: 'all_4lines', kind: 'area', name: '4ライン全体 (2×2)', x1: 38.0, z1: -15.1, x2: 78.5, z2: -2.9 },
      { id: 'cellcon_amm', kind: 'area', name: 'Cellcon棚・AMMエリア', x1: -61.8, z1: 12.2, x2: -50.8, z2: 21.2 },
      { id: 'ctu_area', kind: 'area', name: 'CTU待機・充電エリア', x1: -59.6, z1: 5.2, x2: -42.0, z2: 15.6 },
      { id: 'agv_area', kind: 'area', name: 'AGV仕分け・充電エリア', x1: -31.5, z1: -10.5, x2: -15.5, z2: -2.5 },
      { id: 'pt1_shutter', kind: 'len', name: 'CTU出庫口→シャッター', x1: -59.9, z1: -0.8, x2: 0.0, z2: -0.8 },
      { id: 'shutter_img', kind: 'len', name: 'シャッター→IMAGE末端', x1: 0.0, z1: -5.5, x2: 78.5, z2: -5.5 },
    ],
    btnFullscreen: '全画面',
    btnExitFullscreen: '全画面終了',
    btnCleanView: 'UI非表示',
    btnCleanViewTitle: 'ボタン・ダッシュボード・ラベル・配車ラインを全て隠し、車両の動きだけを表示（Hキー）',
    btnCleanRestore: 'UIを再表示',
    btnCleanRestoreTitle: '操作パネル・ダッシュボード・ラベル・配車表示を元に戻す（Hキー / Esc）',
    cleanBarLabel: '視点切替とUI再表示',
    cleanCamGroupLabel: 'プレゼン用3視点クイック移動',
    btnCleanCamKho: 'AMS倉庫',
    btnCleanCamKhoTitle: 'AMS倉庫・コンベア視点へ滑らかに移動（1キー）',
    btnCleanCamLine: '組立ライン',
    btnCleanCamLineTitle: '組立ライン視点へ滑らかに移動（2キー）',
    btnCleanCamTour: '自動ツアー',
    btnCleanCamTourStop: 'ツアー停止',
    btnCleanCamTourTitle: 'AMS〜4ラインの8シーン自動カメラツアーを再生（4キー）',
    btnCleanCamFollow: '車両追従',
    btnCleanCamFollowTitle: 'ACR・CTU・AGV・AMMの1人称／3人称カメラ切替（5キー · V · [ ]）',
    btnHudTour: '▶ 自動ツアー',
    btnHudTourStop: '⏹ ツアー停止',
    btnHudFollow: '🎥 車両追従 (1/3)',
    vcam3rd: '3人称',
    vcam1st: '1人称',
    vcam3rdTitle: '車両後方からの3人称カメラ（ドラッグで周囲回転・Vキー）',
    vcam1stTitle: '車両先端からの1人称視点（ドラッグで左右見渡し・Vキー）',
    vcamPrevTitle: '同じ車種の前の車両（[ キー）',
    vcamNextTitle: '同じ車種の次の車両（] キー）',
    vcamCloseTitle: '車両追従カメラを終了（Esc）',
    vcamDockLabel: '車両1人称・3人称カメラ操作',
    btnCleanCamOverview: 'AMSライン全体配置',
    btnCleanCamOverviewTitle: 'AMSライン全体配置視点へ滑らかに移動（3キー）',
    shiftLbl: i => ['1日目(月)', '2日目(火)', '3日目(水)', '4日目(木)', '5日目(金)'][i] || `${i + 1}日目`,
    shiftShort: i => `${i + 1}日目`,
    clockFmt: (sh, m, maxM, rem, hms, sec) => `${['1日目(月)', '2日目(火)', '3日目(水)', '4日目(木)', '5日目(金)'][sh] || ((sh + 1) + '日目')} · ${m}/${maxM}台 · タクト115s (残${rem}s) · ${hms} [${sec.toFixed(1)} s]`,
    clockTitle: '生産ペース（タクト）= 115秒/台（238台/日）· 工場稼働時刻 07:45–17:15（休憩 10:00–10:10・昼 11:30–12:30・15:00–15:10 はライン・車両とも同時停止）',
    hdrWatchlist: '欠品注意・搬送待ち品番',
    hdrStdInsp: '選択中 STD棚の在庫詳細',
    btnSawShift: '当日',
    btnSawAll: '全5日',
    stdEmpty: '3D/2DのSTD棚、または上のリストをクリックすると品番別の現在在庫と棚在庫の推移グラフを表示します。',
    stdInitNoteByMode: mode => mode === 'zero'
      ? '1日目初期在庫 = 0：07:45時点で全488品番が空の状態から第1波一斉配車を行い、立上り待ち時間を計測。'
      : mode === 'one_box'
        ? '1日目初期在庫 = 各1箱：07:45に即起動し、2箱目到着前に欠品する高消費品番と2～5日目の回復を検証。'
        : '1日目初期在庫 = 安定在庫：07:45前に発注点以上の初期配置済み前提。休憩中はライン・車両とも停止。',
    startupTitle: (mode, rackPolicy, pullMode) => mode === 'zero'
      ? '1日目立上り（初期在庫 = 0・488品番空）'
      : mode === 'one_box'
        ? '1日目立上り（初期在庫 = 各1箱）'
        : pullMode === 'box_place_1box'
          ? '欠品停止 — 各品番1箱固定（高消費品番のバッファなし）'
          : rackPolicy === 'rigid_3_2'
            ? '欠品停止 — 旧固定上限（CTU 3箱・AGV 2箱）'
            : '1日目在庫状況',
    startupReady: (allM, linesStr) => allM > 0
      ? `4ライン全品番完了：${allM.toFixed(1)}分（${linesStr}）`
      : '4ラインとも07:45即稼働（待ち0分）',
    startupMissed: (missStr, d1, d25, nSku) => `1日目未達：${missStr}台 · 1日目欠品：${d1}回（${nSku}品番）· 2～5日目：${d25}回`,
    wlCount: (nWarn, nCrit) => nCrit > 0 ? `欠品 ${nCrit} · 待ち ${nWarn}` : `搬送待ち ${nWarn}`,
    wlNoAlert: '全488品番が発注点以上の安全在庫です。',
    wlMinLeft: m => `残 ${m.toFixed(1)}分`,
    wlAssigned: (vid, eta) => `${vid} (あと${eta}s)`,
    wlQueued: '配車待ち',
    wlSafe: '安全',
    wlCrit: '欠品 (0)',
    stdLineTitle: (u, s) => `${u} · ${s}`,
    stdSawTitle: (code, scope) => `棚在庫の推移：${code}（${scope}）`,
    stdRateFmt: (u, q) => `${u}個/台 · ${q}個/箱`,
    invLegend2d: 'STD在庫状態:',
    invBins: [['安全', '#16a34a'], ['搬送待ち(発注点以下)', '#f59e0b'], ['供給直後+1', '#10b981'], ['欠品', '#dc2626']],
    lblThreshold: '発注点',
    lblCodeUnit: '品番',
    lblBoxShort: '箱',
    fleetTitle: f => `${f} の表示 / 非表示を切替`,
    door3d: '共用シャッター (4.8m)',
    webglErrHud: '3D起動不可：2D平面図に切り替えてください',
    lblKpiTotal: '総台数',
    lblKpiStop: 'ライン状態（5日間）',
    lblKpiDoor: 'シャッター通過（往復）',
    lblKpiMoving: '現在稼働中の車両',
    hdrUtil: '車種別 稼働率',
    donutAll: '当日平均',
    donutCum: '当日累計',
    donutTitle: '選択日の平均と07:45からの累計表示を切替',
    donutHint: '各色に触れて%を確認・下のチェックで下に固定表示',
    hdrLegend: '状態カラー（チェックで抽出・%表示）',
    btnStateAll: '全て表示',
    hdrBlocking: '待機・渋滞の内訳（5日平均）',
    blkTrack: '通路渋滞',
    blkBatch: '300s混載待',
    blkMinor: '小停止',
    blkUnitMin: '分',
    blkTopHdr: '主な渋滞箇所（分/直・待機比率）：',
    blkNone: '待機・渋滞データなし',
    legendItems: ['実車走行', '空車走行', '待機・渋滞', '積込・供給', '充電中 (20秒)', '待機（空き）'],
    legendShort: ['実車', '空車', '待機', '荷役', '充電', '空き'],
    hdrInspector: '選択中の車両',
    inspectorEmpty: '2D平面図の車両、または下のタイムチャートの行をクリックすると詳細を表示します。',
    btnPlay: '再生',
    btnPause: '一時停止',
    btnPlayTitle: '再生 / 一時停止（Spaceキー）',
    btnRewTitle: '5秒戻す（←キー・Shift押下で -60秒）',
    btnFwdTitle: '5秒進める（→キー・Shift押下で +60秒）',
    fsBarAria: '全画面 再生コントロール',
    fsKbdHint: 'Space 再生/停止 · ←/→ ±5秒 · Shift ±60秒',
    toastPlay: '▶ 再生中',
    toastPause: '⏸ 一時停止',
    btnReset: '当日開始',
    btnJumpStop: '停止時点へ',
    btnJumpTitle: 'ライン停止が発生する案のみ有効',
    hdrGantt: '車両別 タイムチャート（選択日・休憩中は同時停止・クリック/ドラッグで時刻移動）',
    tip3d: '3D：左ドラッグ回転・右ドラッグ移動・ホイール拡大、STD棚クリックで在庫表示',
    tip2d: '2D：車両またはSTD棚をクリックすると右欄に詳細を表示',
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
      'stab-init': '1日目初期在庫',
    },
    unitVeh: n => `${n} 台`,
    noStopPill: 'ライン停止なし',
    noStopSub: '月～金の5日間で欠品なし',
    stopAtPill: s => `${s} s で停止`,
    doorRate: n => `${n} 回/h`,
    doorPeakSub: p => `ピーク1時間：${p} 回`,
    hudDoor: (n, p) => `シャッター通過：${n} 回/h（ピーク ${p} 回・往復合計）`,
    blockedNow: b => `待機・渋滞：${b} 台`,
    hudActivity: (a, t, b) => `${a}/${t} 台 稼働中 | 待機 ${b} 台`,
    noneText: 'なし',
    donutMeta: (blk, ld) => `待 ${blk}% | 荷役 ${ld}%`,
    donutTipActive: u => `稼働率：${u}%`,
    donutTipPin: 'クリックで下に%を固定表示',
    donutTipUnpin: '固定中・クリックで解除',
    donutTipMin: m => `${m >= 10 ? m.toFixed(0) : m.toFixed(1)}分`,
    donutTipScopeAll: '当日平均',
    donutTipScopeCum: '07:45〜',
    donutTipAllTitle: '合計稼働率',
    ganttMeta: (n, h) => `${n} 台表示 | 1日 = ${h} s（実稼働7.6h・休憩停止）`,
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
    pkgLead: '顧客条件ファイル（Dữ liệu mô phỏng 4 line 1 (2).xlsx）および 1車線追越不可・2m間隔保持ネットワーク準拠：速度 25 m/分・充電 20秒、ACR・CTUは1対1（原点C、32番で空オリコン返却13秒）、AGVは原点A発着（往復 235～263 m、受入100秒＋ライン中央通路を専有する供給・空箱回収100秒/箱、32番は無停車通過）、AMMは127秒/セルコン。青行が推奨案です。',
    pkgCap: '5回独立試行の平均結果（各5直連続稼働・接触ゼロ検証済）',
    pkgNote: '注記：<b>CTU待ち(95%)</b>は供給要求の95%が完了するまでの時間です。AGV新規導入費の参考値（1台 8,857 USD = 本体 5,218 + 自動枠 3,639）：15台 <b>132,855 USD</b>、16台 <b>141,712 USD</b>、17台 <b>150,569 USD</b>（ACR・CTU・AMMは未計上）。',
    caps: {
      acr: 'ACR台数の比較（出庫 + Hancon補充、入庫なし）',
      ctu: 'CTU台数の比較（1対1、速度 25 m/分、充電20秒、稼働率100%）',
      agv: 'AGV台数の比較（原点AのV/W距離、25 m/分、別工程のみ最大3箱、受入100秒＋供給回収100秒、充電20秒）',
      amm: 'AMM台数の比較（上段のみセルコン最大5個、127秒/個、充電20秒）',
      q1: 'ACR共用入庫量（およびBlock 2/3分割）の影響',
      q2: '出庫コンベア時間（97秒 vs 194秒）・物理積載上限（20箱 vs 8箱、ACR逆流ブロック）・Hancon補充の有無',
      q2Note: 'AMS出庫コンベアの物理上限：<b>オリコン20箱</b>（CTU出庫口4箇所＋東側主コンベア16箇所、ピッチ 0.75 m）。通常稼働（案B）では最大約14/20箱でACRブロックは0回ですが、バッファを8箱へ狭めた場合や1日目初期在庫=0の一斉出庫時は満杯となり、Block 2/3出口でACRが直接待機（<b>出庫コンベア満杯</b>）します。',
      q3: 'AGV条件別の影響（別工程制限、テーブル下回収、供給回収 74 / 100 / 120秒、原点A vs 遠方待機所）',
      q4: 'CTU稼働率（100%～85%・試運転27.3%）、充電時間（10 / 20 / 30秒）、実測速度の影響',
      q4Note: '試運転27.3%行の注記：実測の不具合率 8/11回発生（1回あたり復旧6分）として計算しています。重故障で15～30分停止する場合は25台でも不足します。',
      ammDet: '顧客条件 127秒/個 と旧試算（各60秒）の比較、最大6個 vs 5個',
      q5Init: '1日目（月曜）初期在庫3パターンの比較（案B 59台：ACR 14・CTU 27・AGV 16・AMM 2）',
      q5StartupCap: '1日目立上り待ち時間・未達台数および2～5日目の回復状況（5回試行平均）',
      q5StartupCols: ['1日目初期在庫パターン', '全4ライン準備完了', 'ライン別待ち時間 (FUSER / CONV / DLP / IMAGE)', '1日目未達台数(4ライン)', '1日目欠品', '2～5日目欠品', '欠品品番数'],
      q5Note: '初期在庫配置（PULL）の前提：07:45の稼働前に各工程へ発注点以上の在庫を配置します。休憩（10:00–10:10・昼 11:30–12:30・15:00–15:10）はライン・車両とも同時停止。初期在庫=0では第1波一斉配車しても全488品番の初回供給に数時間を要し、各1箱でも高消費品番が2箱目到着前に欠品します。07:45前の安定在庫配置により5日間停止ゼロを達成します。',
    },
    calTitle: '3. 旧FlexSim試算結果との対比（FUSER単独 23品番・5直）',
    calLead: '実作業分の稼働率と、待機ポイントで追い越し不可の1列待ちが発生した際の待ち時間を分離して表示しています。',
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
    diffFixed: 'プロジェクト全体で単一ファイル Dữ liệu mô phỏng 4 line 1 (2).xlsx を基準化：数式エラー0件・外部リンク0件・重複フラグ0件・STD19誤記0件。全488品番の車種別往復距離（CTU・AMM・AGV）と稼働条件（25 m/分、充電20秒、AGV 100+100秒/箱、AMM 127秒/個）を反映済み。',
    diffFile: '基準ファイル',
    diffHash: '確認コード',
    diffClean: '検証結果',
  },
};

function tUI() { return UI_TEXT[currentLang] || UI_TEXT.vi; }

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
    '4line_recommended': 'Phương án B (Đề xuất · Đủ tồn ban đầu): 59 xe — nhập 300 th/ngày, CTU 95%',
    '4line_rec_init0': 'Phương án B · Đầu Ngày 1 = 0 (trống 488 mã): đo thời gian chờ khởi động',
    '4line_rec_init1': 'Phương án B · Đầu Ngày 1 = sẵn 1 thùng/mã: kiểm tra mã nhanh bị hụt',
    '4line_lean': 'Phương án A (Chỉ xuất hàng): 51 xe — nhập kho ngoài giờ SX, CTU 100%',
    '4line_robust': 'Phương án C (Dự phòng cao): 67 xe — nhập 516 th/ngày, CTU 90%',
    '4line_flexsim_old': 'Cấu hình thử cũ: 19 xe (3 ACR, 5 CTU, 10 AGV, 1 AMM)',
    '4line_rigid_fail': 'Thử giữ kệ cũ (3 th CTU / 2 th AGV): 52 xe',
    'fast11_three_tier': 'Nhóm mã nhanh — Chỉ 1 giá 3 tầng (≤6 CTU / ≤5 AGV · chưa kê giá phụ): 59 xe',
    'fast11_rigid': 'Nhóm mã nhanh — Giả định cứng cũ (≤3 CTU / ≤2 AGV · xem dừng line): 59 xe',
    'pull_box_place_1box': 'Đối chiếu đặt thùng lên bàn — Ép chỉ 1 thùng/mã (không đệm mã nhanh · xem dừng line): 59 xe',
    'pull_legacy_piece': 'Đối chiếu cách cũ — CTU gọi theo pcs lẻ (~23 pcs): 59 xe',
    'fuser23_1x1': 'Mẫu FlexSim cũ (23 mã FUSER): 1 ACR + 1 CTU — thiếu xe, dừng line',
    'fuser23_3x5': 'Mẫu FlexSim cũ (23 mã FUSER): 3 ACR + 5 CTU — đủ xe, không dừng',
  },
  ja: {
    '4line_recommended': '案B（推奨・初期安定在庫）：59台（入庫300箱/日、CTU稼働率95%）',
    '4line_rec_init0': '案B・1日目初期在庫 = 0（488品番空）：立上り待ち時間測定',
    '4line_rec_init1': '案B・1日目初期在庫 = 各1箱：高消費品番の欠品検証',
    '4line_lean': '案A（出庫のみ）：51台（別直入庫、CTU稼働率100%）',
    '4line_robust': '案C（余裕構成）：67台（入庫516箱/日、CTU稼働率90%）',
    '4line_flexsim_old': '旧試算構成：19台（ACR 3、CTU 5、AGV 10、AMM 1）',
    '4line_rigid_fail': '固定棚検証（CTU 3箱 / AGV 2箱）：52台',
    'fast11_three_tier': '高消費品番の実態検証 — 3段棚のみ（CTU最大6箱・AGV最大5箱・補助棚なし）：59台',
    'fast11_rigid': '高消費品番の対照 — 旧固定上限（CTU 3箱・AGV 2箱・停止再現）：59台',
    'pull_box_place_1box': '作業台トリガー対照 — 全品番1箱固定（高消費バッファなし・停止再現）：59台',
    'pull_legacy_piece': '旧方式対照 — CTU端数個数トリガー（残約23個）：59台',
    'fuser23_1x1': '旧FlexSim照合（FUSER 23品番）：ACR 1 + CTU 1（停止あり）',
    'fuser23_3x5': '旧FlexSim照合（FUSER 23品番）：ACR 3 + CTU 5（停止なし）',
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
    han_c_rack: 'Giá HAN_C棚 (7 m · 96 vỏ)',
    cellcon_racks: '4 giá CELL-CON (12 tầng)',
    cellcon_sorter: 'Phân loại vỏ P/S + Baffa',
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
    han_c_rack: 'HAN_C棚（7m・96箱）',
    cellcon_racks: '4 CELL-CON棚（12段）',
    cellcon_sorter: '空CELL-C分類＋Baffa',
    amm_home: 'AMM待機エリア',
    agv_staging: 'AGV仕分け・待機所',
  },
};
const SEG_LABELS = {
  vi: {
    WH_OUT: 'Đường ra trong kho (qua EV)',
    WH_RET: 'Đường về trong kho (33→EV)',
    ACR_B2_EXIT: 'Đường ray & cửa xuất ACR Block 2',
    ACR_B3_EXIT: 'Đường ray & cửa xuất ACR Block 3',
    CONV_OUT_FULL: 'Đầy băng tải ra (chặn ACR)',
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
    ACR_B2_EXIT: 'Block 2 ACR軌道・出口',
    ACR_B3_EXIT: 'Block 3 ACR軌道・出口',
    CONV_OUT_FULL: '出庫コンベア満杯（ACR待機）',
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

const SCENARIO_ORDER = ['4line_recommended', 'pull_box_place_1box', 'pull_legacy_piece', 'fast11_three_tier', 'fast11_rigid', '4line_rec_init0', '4line_rec_init1', '4line_lean', '4line_robust'];
let currentKey = '4line_recommended';
let currentShift = 0;
let activeView = '3d';
let stdColorMode = 'inv'; // 'inv' (real-time inventory) | 'heat' (boxes/shift)
let sawtoothAllShifts = false;
let simTime = 900.0;
let playing = false;
let speed = 5;
let donutCumMode = false;
let visibleFleets = new Set(FLEETS);
let selectedStates = new Set(); // empty = show all states; non-empty = highlight checked state indices
let selectedVehicleId = null;
let selectedStationKey = null; // e.g. "CONVEYING ASSY|STD6"
let selectedSkuIdx = null;
let lastFrameMs = performance.now();
let lastLiveDomMs = 0;
let currentInvIdx = null;
let lastInvSnapKey = '';
let lastInvSnap = null;
const MODE_NAMES = ['CTU', 'AGV', 'AMM'];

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
  if (typeof syncDonutsSelectionUI === 'function') syncDonutsSelectionUI();
}

// Pre-rasterize 2D SVG sprites to crisp 64x64 offscreen bitmaps (eliminates per-frame SVG rasterization stalls)
const svgImages = {};
const svgBitmaps = {};
for (const f of FLEETS) {
  const img = new Image();
  img.onload = () => {
    const oc = document.createElement('canvas');
    oc.width = 64;
    oc.height = 64;
    oc.getContext('2d').drawImage(img, 0, 0, 64, 64);
    svgBitmaps[f] = oc;
    if (DES_TRACES && activeView === '2d') renderFrame(false);
  };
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
    'WCS turnaround': 'WMS指令同期・次作業準備',
    'Shutter out': '共用シャッターを通過（出庫）',
    'Shutter in': '共用シャッターを通過（帰還）',
    'Trunk out': 'メイン通路を走行（出庫）',
    'Drop empty Oricon': 'オリコン空箱を返却',
    'Drop empty Oricon @ 32': '32番でオリコン空箱を返却（13秒）',
    'Collect empty (Under Table)': 'テーブル下の空箱を回収',
    'Collect empty Cellcon (P)': 'セルコン空箱を回収（P・樹脂）',
    'Collect empty Cellcon (S)': 'セルコン空箱を回収（S・金属）',
    'Pull empty HAN-CON @ HAN_C棚': 'HAN_C棚東端リフトから空HAN-Cを受取（600–1000mm）',
    '空HAN-C→4 giá CELL-CON': '空HAN-Cを載せて4連CELL-CON棚へ移動',
    'Drop/sort empty HAN-CON': '空CELL-C分類位置でP/S仕分け・Baffa返却',
    '→AGV staging A': 'AGV充電A（シャッター横）へ帰還',
    '→AGV Charge A': '33番右折→AGV充電A（シャッター横）へ帰還',
    '→CTU Charge C': '32番返却済→EV横断→CTU充電Cへ帰還',
    '→AMM Charge A & HAN_C棚': 'EV通過→AMM充電A・HAN_C棚へ帰還',
  } : {
    'Idle at home': 'Đang nghỉ tại bãi',
    'WCS turnaround': 'Đồng bộ lệnh WMS / chuẩn bị lượt mới',
    'Shutter out': 'Đi qua cửa cuốn ra xưởng',
    'Shutter in': 'Đi qua cửa cuốn về kho',
    'Trunk out': 'Chạy trên đường chính ra xưởng',
    'Drop empty Oricon': 'Trả vỏ Oricon rỗng tại kho',
    'Drop empty Oricon @ 32': 'Trả vỏ Oricon rỗng tại điểm 32 (13 s)',
    'Collect empty (Under Table)': 'Lấy vỏ rỗng ở gầm bàn',
    'Collect empty Cellcon (P)': 'Lấy vỏ hộp Cellcon nhựa',
    'Collect empty Cellcon (S)': 'Lấy vỏ hộp Cellcon sắt',
    'Pull empty HAN-CON @ HAN_C棚': 'Kéo ngang vỏ 空HAN-C rỗng tại đầu Đông HAN_C棚',
    '空HAN-C→4 giá CELL-CON': 'Chở vỏ 空HAN-C sang mặt Đông 4 giá CELL-CON',
    'Drop/sort empty HAN-CON': 'Phân loại vỏ Cellcon P/S & hồi Baffa cạnh EV',
    '→AGV staging A': 'Về điểm sạc AGV (A vàng sát cửa cuốn)',
    '→AGV Charge A': 'Qua 33 rẽ Bắc về điểm sạc AGV (A vàng)',
    '→CTU Charge C': 'Sau trả vỏ 32 qua EV về điểm sạc CTU (C xanh)',
    '→AMM Charge A & HAN_C棚': 'Qua EV về điểm sạc AMM (A xanh lá) và giá HAN_C棚',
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
  if (s === 'Outbound conveyor full') {
    return isJa ? '出庫コンベア満杯のため投入待機' : 'Chờ băng tải xuất kho trống chỗ (đầy 20 thùng)';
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
  if ((m = s.match(/^Pick (\d+) Cellcon @ 4 CELL-CON/))) return isJa ? `4連CELL-CON棚でセルコン${m[1]}個をピッキング` : `Gắp ${m[1]} hộp Cellcon tại mặt Đông 4 giá CELL-CON`;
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
      .replaceAll('th/ngày', '箱/日')
      .replaceAll('th/ca', '箱/日')
      .replace('Băng tải 97 s (1 chiều · đệm 20 thùng)', 'コンベア 97秒（片道・上限20箱）')
      .replace('Băng tải 194 s (97+97 s · đệm 20 thùng)', 'コンベア 194秒（97+97秒・上限20箱）')
      .replace('Băng tải 194 s · đệm ra hẹp 8 thùng (chặn ngược ACR)', 'コンベア 194秒・上限8箱（ACR逆流ブロック検証）')
      .replace('Băng tải 194 s · đệm không giới hạn (lý thuyết)', 'コンベア 194秒・上限なし（理論値）')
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
      .replace('V/W gốc A, ≤3 khác CĐ, 100+100s', '原点A往復・別工程最大3箱・100+100秒')
      .replace('25 m/ph, sạc 20s', '25 m/分・充電20秒')
      .replace('127s/hộp, sạc 20s', '127秒/個・充電20秒')
      .replace('Chuẩn Excel (2) 127 s/cellcon', 'Excel(2)標準 127秒/個')
      .replace('KDC cũ 60/60/60 s', '旧試算 60秒/動作')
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
      .replace('Đầu Ngày 1 = 0 (trống trơn 488 mã) · Gói B (59 xe)', '1日目初期在庫 = 0（488品番空）・案B（59台）')
      .replace('Đầu Ngày 1 = Sẵn 1 thùng/mã · Gói B (59 xe)', '1日目初期在庫 = 各1箱・案B（59台）')
      .replace('Đầu Ngày 1 = Đủ ngưỡng PULL ổn định · Gói B (59 xe)', '1日目初期在庫 = PULL安定在庫・案B（59台）')
      .replace('Đầu Ngày 1 = 0 (trống trơn 488 mã)', '1日目初期在庫 = 0（488品番空）')
      .replace('Đầu Ngày 1 = Sẵn 1 thùng/mã', '1日目初期在庫 = 各1箱')
      .replace('Đầu Ngày 1 = Đủ ngưỡng PULL ổn định', '1日目初期在庫 = PULL安定在庫')
      .replace('Gói B (59 xe)', '案B（59台）')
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
    .replace('sạc 10 s (C1J cũ)', 'sạc 10 s')
    .replace('sạc 30 s (RFID thực tế)', 'sạc 30 s')
    .replace('max 6', 'tối đa 6 hộp')
    .replace('max 5', 'tối đa 5 hộp')
    .replace('(N+1)', '(1 chính + 1 dự phòng)')
    .replace('1×/chuyến', '1 lần/chuyến')
    .replace('KDC cũ 60/60/60 s', 'mức thử nghiệm cũ 60 s/bước')
    .replace('V/W gốc A', 'quãng đường từ gốc A')
    .replace('Chuẩn Excel (2):', 'Theo dữ liệu khách hàng:')
    .replace('Chuẩn Excel (2) ', 'Theo dữ liệu khách hàng ')
    .replaceAll('(Excel 2)', '(dữ liệu khách hàng)')
    .replace('Đủ ngưỡng PULL ổn định', 'Đủ tồn kho ban đầu')
    .replaceAll('Gói ', 'Phương án ');
}

function escapeHtml(str) {
  return String(str).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function activeToWallClock(inDay) {
  let off = 0;
  if (inDay >= 21900) off = 4800;      // 15:00-15:10 afternoon break (10 min)
  else if (inDay >= 12900) off = 4200; // 11:30-12:30 lunch break (60 min)
  else if (inDay >= 8100) off = 600;   // 10:00-10:10 morning break (10 min)
  const base = 7 * 3600 + 45 * 60 + Math.floor(inDay) + off;
  const hh = String(Math.floor(base / 3600) % 24).padStart(2, '0');
  const mm = String(Math.floor((base % 3600) / 60)).padStart(2, '0');
  const ss = String(base % 60).padStart(2, '0');
  return `${hh}:${mm}:${ss}`;
}

function fmtClock(sec) {
  const sc = DES_TRACES && DES_TRACES.scenarios ? DES_TRACES.scenarios[currentKey] : null;
  const shiftS = (sc && sc.shift_s) ? sc.shift_s : 27370;
  const taktS = (sc && sc.takt_s) ? sc.takt_s : 115;
  const maxM = (sc && sc.machines_per_shift) ? sc.machines_per_shift : 238;
  const sh = sc ? Math.min((sc.n_shifts || 1) - 1, Math.max(0, Math.floor(sec / shiftS))) : 0;
  const inSh = Math.max(0, sec - sh * shiftS);
  const mNo = Math.min(maxM, Math.floor(inSh / taktS) + 1);
  const rem = Math.max(0, Math.ceil(taktS - (inSh % taktS)));
  return tUI().clockFmt(sh, mNo, maxM, rem === taktS && inSh > 0 ? 0 : rem, activeToWallClock(inSh), sec);
}

function findSegmentAt(segs, t, vObj = null) {
  const n = segs.length;
  if (n === 0) return null;
  if (vObj && vObj._ci !== undefined) {
    let ci = vObj._ci;
    if (ci >= 0 && ci < n) {
      const s = segs[ci];
      if (t >= s[0] && t < s[1]) return s;
      if (t >= s[1] && ci + 1 < n) {
        const s2 = segs[ci + 1];
        if (t < s2[0]) return null;
        if (t < s2[1]) { vObj._ci = ci + 1; return s2; }
      }
    }
  }
  let lo = 0, hi = n - 1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    const s = segs[mid];
    if (t < s[0]) hi = mid - 1;
    else if (t >= s[1]) lo = mid + 1;
    else { if (vObj) vObj._ci = mid; return s; }
  }
  if (vObj) vObj._ci = Math.max(0, Math.min(n - 1, lo - 1));
  return null;
}

function upperBoundNum(arr, t) {
  let lo = 0, hi = arr.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (arr[mid] <= t + 1e-6) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

function upperBoundEv(arr, t) {
  let lo = 0, hi = arr.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (arr[mid][0] <= t + 1e-6) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

function buildInvIndex(sc) {
  const skusRaw = sc.skus_local || DES_TRACES.skus || [];
  const inv = sc.inv || { sku_cfg: [], orders: [], dispatches: [], deliveries: [], stockouts: [] };
  const n = skusRaw.length;
  const skus = new Array(n);
  const byStation = {};
  const ordersBySku = Array.from({ length: n }, () => []);
  const dispatchesBySku = Array.from({ length: n }, () => []);
  const deliveriesBySku = Array.from({ length: n }, () => []);
  const stockoutsBySku = Array.from({ length: n }, () => []);

  for (let i = 0; i < n; i++) {
    const r = skusRaw[i];
    const c = inv.sku_cfg[i] || [r[7], 3, r[7]];
    const stKey = `${r[2]}|${r[3]}`;
    const obj = {
      idx: i,
      part_no: r[0],
      part_name: r[1],
      unit: r[2],
      std: r[3],
      std_num: r[4],
      mode: MODE_NAMES[r[5]] || 'CTU',
      usage: r[6],
      qty_box: r[7],
      rop: c[0],
      max_boxes: c[1],
      init_hand: c[2],
      stKey,
    };
    skus[i] = obj;
    if (!byStation[stKey]) byStation[stKey] = [];
    byStation[stKey].push(i);
  }
  for (const o of (inv.orders || [])) {
    if (o[1] < n) ordersBySku[o[1]].push(o[0]);
  }
  for (const dp of (inv.dispatches || [])) {
    if (dp[1] < n) dispatchesBySku[dp[1]].push([dp[0], dp[2], dp[3]]);
  }
  for (const dv of (inv.deliveries || [])) {
    if (dv[1] < n) deliveriesBySku[dv[1]].push([dv[0], dv[2], dv[3]]);
  }
  for (const so of (inv.stockouts || [])) {
    if (so[1] < n) stockoutsBySku[so[1]].push(so[0]);
  }
  return {
    taktS: sc.takt_s || 115,
    shiftS: sc.shift_s || 27370,
    nShifts: sc.n_shifts || 1,
    skus,
    byStation,
    ordersBySku,
    dispatchesBySku,
    deliveriesBySku,
    stockoutsBySku,
    vehicles: sc.vehicles || [],
  };
}

function fmtSimWallShort(sec, sc, isJa) {
  const shiftS = (sc && sc.shift_s) ? sc.shift_s : 27370;
  const maxSh = (sc && sc.n_shifts) ? sc.n_shifts : 5;
  const sh = Math.min(maxSh - 1, Math.max(0, Math.floor(sec / shiftS)));
  const inSh = Math.max(0, sec - sh * shiftS);
  const hms = activeToWallClock(inSh).slice(0, 5);
  return isJa ? `${sh + 1}日 ${hms}` : `N${sh + 1} ${hms}`;
}

function evalSkuAt(invIdx, sidx, t) {
  const sk = invIdx.skus[sidx];
  const taktS = invIdx.taktS;
  const kNow = Math.floor((t + 1e-6) / taktS);
  const dels = invIdx.deliveriesBySku[sidx];
  const sos = invIdx.stockoutsBySku[sidx];
  const ords = invIdx.ordersBySku[sidx];
  const disps = invIdx.dispatchesBySku[sidx];

  const dCnt = upperBoundEv(dels, t);
  const soCnt = upperBoundNum(sos, t);
  let cpT = 0;
  let cpHand = sk.init_hand;
  if (dCnt > 0 && dels[dCnt - 1][0] >= cpT) {
    cpT = dels[dCnt - 1][0];
    cpHand = dels[dCnt - 1][2];
  }
  if (soCnt > 0 && sos[soCnt - 1] >= cpT) {
    cpT = sos[soCnt - 1];
    cpHand = 0;
  }
  const kCp = Math.floor((cpT + 1e-6) / taktS);
  const hand = Math.max(0, cpHand - Math.max(0, kNow - kCp) * sk.usage);
  const justDelivered = dCnt > 0 && (t - dels[dCnt - 1][0]) >= 0 && (t - dels[dCnt - 1][0]) <= 2.8;
  const recentStockout = soCnt > 0 && (t - sos[soCnt - 1]) >= 0 && (t - sos[soCnt - 1]) <= taktS;

  const ordCnt = upperBoundNum(ords, t);
  const onOrder = Math.max(0, ordCnt - dCnt);
  let assignedVehIdx = -1;
  let assignedVehId = null;
  let etaS = null;
  let lastOrderT = ordCnt > 0 ? ords[ordCnt - 1] : null;
  let dispT = null;
  let nextDelivT = null;
  let actualLtS = null;
  if (onOrder > 0) {
    const dpCnt = upperBoundEv(disps, t);
    if (dpCnt > 0) {
      const lastDp = disps[dpCnt - 1];
      // Ensure this dispatch is after the previous delivery (so it belongs to the active order)
      const prevDelT = dCnt > 0 ? dels[dCnt - 1][0] : -1;
      if (lastDp[0] >= prevDelT - 1e-3) {
        assignedVehIdx = lastDp[1];
        dispT = lastDp[0];
        const vObj = invIdx.vehicles[assignedVehIdx];
        if (vObj) assignedVehId = vObj.id;
      }
    }
    if (dCnt < dels.length) {
      nextDelivT = dels[dCnt][0];
      etaS = Math.max(0, Math.round(nextDelivT - t));
      if (lastOrderT !== null && nextDelivT >= lastOrderT) {
        actualLtS = Math.round(nextDelivT - lastOrderT);
      }
    }
  }
  const nextOrderT = ordCnt < ords.length ? ords[ordCnt] : null;
  const nextOrderDelivT = (nextOrderT !== null && ordCnt < dels.length) ? dels[ordCnt][0] : null;
  let status = 0; // 0=ok, 1=warn(<=ROP/ordering), 2=crit(stockout), 3=justDelivered
  if (hand <= 1e-6 || recentStockout) status = 2;
  else if (justDelivered) status = 3;
  else if (hand <= sk.rop + 1e-6 || onOrder > 0) status = 1;

  const minLeft = (hand / Math.max(1e-6, sk.usage)) * taktS / 60;
  const machinesToCall = hand > sk.rop + 1e-6 ? Math.ceil((hand - sk.rop) / Math.max(1e-6, sk.usage)) : 0;
  const minToCall = (machinesToCall * taktS) / 60;
  const isLeanSlow = sk.rop < sk.qty_box - 1e-3;
  return {
    sidx, sk, hand, boxes: hand / Math.max(1e-6, sk.qty_box),
    minLeft, machinesToCall, minToCall, isLeanSlow,
    onOrder, assignedVehIdx, assignedVehId, etaS,
    lastOrderT, dispT, nextDelivT, actualLtS,
    nextOrderT, nextOrderDelivT, status, justDelivered,
  };
}

function fmtBoxQty(boxes, isJaLang) {
  const unit = isJaLang ? '箱' : ' th';
  const sep = isJaLang ? '.' : ',';
  if (!Number.isFinite(boxes) || boxes <= 1e-6) return `0${unit}`;
  if (boxes >= 0.95 && Math.abs(boxes - Math.round(boxes)) < 0.025) {
    return `${Math.round(boxes)}${unit}`;
  }
  if (boxes < 0.1) {
    return `${boxes < 0.01 ? `<0${sep}01` : boxes.toFixed(2).replace('.', sep)}${unit}`;
  }
  return `${boxes.toFixed(1).replace('.', sep)}${unit}`;
}

function getInvSnapshot(sc, t) {
  if (!currentInvIdx) return null;
  const bucket = playing ? Math.floor(t / 2) : Math.floor(t * 2);
  const cacheKey = `${currentKey}|${playing ? 'p' : 's'}|${bucket}|${selectedStationKey || ''}`;
  if (cacheKey === lastInvSnapKey && lastInvSnap) return lastInvSnap;

  const stationStatus = {}; // stKey -> { status, worstSku, beams: [...] }
  const watchlist = [];
  let nWarn = 0, nCrit = 0;
  const n = currentInvIdx.skus.length;

  for (let i = 0; i < n; i++) {
    const ev = evalSkuAt(currentInvIdx, i, t);
    const stKey = ev.sk.stKey;
    let cur = stationStatus[stKey];
    if (!cur) {
      cur = {
        status: 0, worst: ev, beams: [], alertCount: 0,
        ctuBoxes: 0, agvBoxes: 0, ammBoxes: 0,
        ctuOrd: 0, agvOrd: 0, ammOrd: 0,
        ctuSkusWithStock: 0, agvSkusWithStock: 0, ammSkusWithStock: 0,
      };
      stationStatus[stKey] = cur;
    }
    const bCnt = ev.hand > 1e-6 ? Math.ceil(ev.boxes - 1e-6) : 0;
    if (ev.sk.mode === 'CTU') {
      cur.ctuBoxes += bCnt;
      cur.ctuOrd += ev.onOrder;
      if (bCnt > 0) cur.ctuSkusWithStock++;
    } else if (ev.sk.mode === 'AGV') {
      cur.agvBoxes += bCnt;
      cur.agvOrd += ev.onOrder;
      if (bCnt > 0) cur.agvSkusWithStock++;
    } else {
      cur.ammBoxes += bCnt;
      cur.ammOrd += ev.onOrder;
      if (bCnt > 0) cur.ammSkusWithStock++;
    }
    if (ev.status === 2) nCrit++;
    else if (ev.status === 1) nWarn++;

    // Priority: crit (2) > justDelivered (3) if not crit > warn (1) > ok (0)
    const prio = s => (s === 2 ? 3 : s === 1 ? 2 : s === 3 ? 1 : 0);
    if (prio(ev.status) > prio(cur.status) || (prio(ev.status) === prio(cur.status) && ev.minLeft < cur.worst.minLeft)) {
      cur.status = ev.status;
      cur.worst = ev;
    }
    if (ev.status === 1 || ev.status === 2) {
      cur.alertCount++;
      if (ev.assignedVehId) {
        cur.beams.push({ sidx: i, part_no: ev.sk.part_no, mode: ev.sk.mode, vehId: ev.assignedVehId, etaS: ev.etaS, status: ev.status, minLeft: ev.minLeft });
      }
    }
    if (ev.status === 2 || ev.status === 1 || ev.minLeft < 28) {
      watchlist.push(ev);
    }
  }
  watchlist.sort((a, b) => {
    const pa = a.status === 2 ? 0 : a.status === 1 ? 1 : 2;
    const pb = b.status === 2 ? 0 : b.status === 1 ? 1 : 2;
    if (pa !== pb) return pa - pb;
    return a.minLeft - b.minLeft;
  });

  // Collect top active dispatch beams across the workshop (selected station always included)
  const allBeams = [];
  for (const [stKey, info] of Object.entries(stationStatus)) {
    for (const bm of info.beams) {
      allBeams.push({ stKey, ...bm, isSelected: stKey === selectedStationKey });
    }
  }
  allBeams.sort((a, b) => {
    if (a.isSelected !== b.isSelected) return a.isSelected ? -1 : 1;
    if (a.status !== b.status) return b.status - a.status;
    return a.minLeft - b.minLeft;
  });

  lastInvSnapKey = cacheKey;
  lastInvSnap = {
    stationStatus,
    watchlist: watchlist.slice(0, 8),
    topBeams: allBeams.slice(0, 14),
    nWarn,
    nCrit,
  };
  return lastInvSnap;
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
  const seg = findSegmentAt(v.segs, t, v);
  if (!seg) {
    // Hold idle CTU/AGV at the exact depot bay where they last parked (zero teleport back to t=0 home)
    let hx = v.home[0], hz = v.home[1];
    if ((v.fleet === 'CTU' || v.fleet === 'AGV') && v.segs.length > 0 && t >= v.segs[0][0]) {
      const ci = v._ci !== undefined ? v._ci : (v.segs.length - 1);
      const prevSeg = (ci >= 0 && ci < v.segs.length && v.segs[ci][1] <= t) ? v.segs[ci] : null;
      if (prevSeg && prevSeg[3].length >= 2) {
        hx = prevSeg[3][prevSeg[3].length - 2];
        hz = prevSeg[3][prevSeg[3].length - 1];
      }
    }
    // At home/depot bay: ACR B3 faces South (0) & B2 faces North (PI); CTU faces West (-PI/2); AGV faces East (+PI/2)
    const homeYaw = v.fleet === 'ACR'
      ? (hz < 0 ? 0 : Math.PI)
      : (v.fleet === 'CTU' ? -Math.PI * 0.5 : (v.fleet === 'AGV' ? Math.PI * 0.5 : 0));
    return { x: hx, z: hz, yaw: homeYaw, stateIdx: 5, full: 0, empty: 0, note: 'Idle at home', segFrac: 0 };
  }
  const dur = Math.max(0.05, seg[1] - seg[0]);
  const segFrac = Math.max(0, Math.min(1, (t - seg[0]) / dur));
  let [x, z, yaw] = samplePolyline(seg[3], segFrac);
  // Preserve exact orthogonal heading during stationary LoadUnload / Blocked / Charging segments:
  //   - CTU at Point 1 (Cửa xuất CTU): strictly NORTH (yaw = PI) parallel to East conveyor so LEFT slider (+X local) faces Pt1 (-X West)!
  //   - Otherwise only inherit the previous moving segment if it ended at THIS same spot (< 0.85 m);
  //     if this stationary step starts a fresh trip at a new spot, look forward to the next moving segment!
  if (seg[3].length <= 2 && v._ci !== undefined) {
    if (v.fleet === 'CTU' && Math.abs(x - (-59.90)) < 0.85 && Math.abs(z - 4.0) < 0.85) {
      yaw = Math.PI;
    } else if (v.fleet === 'AMM' && Math.abs(x - (-53.70)) < 0.85 && Math.abs(z - 17.60) < 0.85) {
      // AMM docked at East lift portal of 7 m HAN_C棚: strictly NORTH so horizontal roller deck aligns West
      yaw = Math.PI;
    } else if (v.fleet === 'AMM' && Math.abs(x - (-56.00)) < 0.85 && Math.abs(z - 14.50) < 0.85) {
      // AMM picking along East face of the 4 parallel CELL-CON RACKs: strictly NORTH so 6-axis arm reaches West
      yaw = Math.PI;
    } else if (v.fleet === 'AMM' && Math.abs(x - (-49.50)) < 0.85 && Math.abs(z - 17.60) < 0.85) {
      // AMM charging at Green Circle A: strictly SOUTH along BA122..BA134 lane
      yaw = 0;
    } else {
      let foundYaw = false;
      for (let pj = v._ci - 1; pj >= Math.max(0, v._ci - 4); pj--) {
        const pp = v.segs[pj][3];
        if (pp.length >= 4) {
          const ex = pp[pp.length - 2], ez = pp[pp.length - 1];
          if (Math.hypot(ex - x, ez - z) > 0.85) break;
          const dx = ex - pp[pp.length - 4];
          const dz = ez - pp[pp.length - 3];
          if (Math.abs(dx) + Math.abs(dz) > 0.05) {
            yaw = Math.atan2(dx, dz);
            foundYaw = true;
            break;
          }
        }
      }
      if (!foundYaw) {
        for (let nj = v._ci + 1; nj < Math.min(v.segs.length, v._ci + 5); nj++) {
          const np = v.segs[nj][3];
          if (np.length >= 4) {
            const sx = np[0], sz = np[1];
            if (Math.hypot(sx - x, sz - z) > 0.85) break;
            const dx = np[2] - sx;
            const dz = np[3] - sz;
            if (Math.abs(dx) + Math.abs(dz) > 0.05) {
              yaw = Math.atan2(dx, dz);
              break;
            }
          }
        }
      }
    }
  }
  return { x, z, yaw, stateIdx: seg[2], full: seg[4], empty: seg[5], note: noteText(seg[6]), seg, segFrac };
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
const panelWhatif = document.getElementById('panel-whatif');
const panelAnalytics = document.getElementById('panel-analytics');
const panelIssues = document.getElementById('panel-issues');
const panelGuide = document.getElementById('panel-guide');
const view3d = document.getElementById('view-3d');
const view2d = document.getElementById('view-2d');
const camPresetsEl = document.getElementById('cam-presets');
const stageTipEl = document.getElementById('stage-tip');

const activateMainTab = wireTablist(document.getElementById('main-tablist'), id => {
  if (id === 'tab-whatif' || id === 'tab-analytics' || id === 'tab-issues' || id === 'tab-guide') {
    if (cleanViewMode) setCleanViewMode(false);
    if (typeof stopVideoTour === 'function' && videoTour.active) stopVideoTour();
    if (typeof stopFollowCam === 'function' && followCam.active) stopFollowCam();
    if (typeof hideDonutInspect === 'function') hideDonutInspect();
    activeView = id === 'tab-whatif' ? 'whatif'
      : (id === 'tab-analytics' ? 'analytics'
        : (id === 'tab-issues' ? 'issues' : 'guide'));
    panelSim.setAttribute('hidden', 'until-found');
    panelWhatif.toggleAttribute('hidden', activeView !== 'whatif');
    if (activeView !== 'whatif') panelWhatif.setAttribute('hidden', 'until-found');
    panelAnalytics.toggleAttribute('hidden', activeView !== 'analytics');
    if (activeView !== 'analytics') panelAnalytics.setAttribute('hidden', 'until-found');
    panelIssues.toggleAttribute('hidden', activeView !== 'issues');
    if (activeView !== 'issues') panelIssues.setAttribute('hidden', 'until-found');
    panelGuide.toggleAttribute('hidden', activeView !== 'guide');
    if (activeView !== 'guide') panelGuide.setAttribute('hidden', 'until-found');
    if (activeView === 'whatif') renderWhatIf();
    if (activeView === 'issues') renderIssues();
  } else {
    activeView = id === 'tab-3d' ? '3d' : '2d';
    panelWhatif.setAttribute('hidden', 'until-found');
    panelAnalytics.setAttribute('hidden', 'until-found');
    panelIssues.setAttribute('hidden', 'until-found');
    panelGuide.setAttribute('hidden', 'until-found');
    panelSim.removeAttribute('hidden');
    panelSim.setAttribute('aria-labelledby', id);
    view3d.classList.toggle('stage-hidden', activeView !== '3d');
    view2d.classList.toggle('stage-hidden', activeView !== '2d');
    document.getElementById('webgl-fallback').hidden = (activeView !== '3d' || threeOk);
    camPresetsEl.style.display = activeView === '3d' ? 'flex' : 'none';
    const alertToggleBtn = document.getElementById('btn-toggle-alerts');
    if (alertToggleBtn) alertToggleBtn.style.display = activeView === '3d' ? '' : 'none';
    if (typeof syncCleanViewBar === 'function') syncCleanViewBar();
    stageTipEl.textContent = activeView === '3d' ? tUI().tip3d : tUI().tip2d;
    if (whatIfDirty) {
      applyWhatIfToCurrentSim().then(() => {
        resizeAll();
        renderFrame(true);
      });
    } else {
      resizeAll();
      renderFrame(true);
    }
  }
});

panelWhatif.addEventListener('beforematch', () => activateMainTab(document.getElementById('tab-whatif'), false));
panelAnalytics.addEventListener('beforematch', () => activateMainTab(document.getElementById('tab-analytics'), false));
panelIssues.addEventListener('beforematch', () => activateMainTab(document.getElementById('tab-issues'), false));
panelGuide.addEventListener('beforematch', () => activateMainTab(document.getElementById('tab-guide'), false));
panelSim.addEventListener('beforematch', () => activateMainTab(document.getElementById('tab-2d'), false));
document.getElementById('btn-switch-2d').addEventListener('click', () => activateMainTab(document.getElementById('tab-2d'), false));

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

// ---------------------------------------------------------------------------
// Three.js 3D Workshop Scene (17 1:1 GLBs + InstancedMesh 80-station living factory)
// ---------------------------------------------------------------------------
let threeOk = false;
let need3dRender = true;
let scene, camera, renderer, controls, vehicleLayer, beamLayer3d;
const templates3d = {};
const vehicleMeshes = {};
const stationMeshes3d = {}; // stKey -> { mesh, mat, st, rackZ }
const stationList3d = [];
const stationByCode = {};
const stationPickList3d = [];
const stationByKey = {};
let instStdRack = null, instWorkbench = null, instGiaOri = null, instOperator = null;
let instRear1T = null, instRear2T = null, instRear3T = null, instAuxRack = null, instKitBridge = null, instKitStub = null, instKitGantry = null;
let auxRackBaseCount = 0;
let poolOriFull = null, poolOriRack = null, poolOriIn = null, poolOriEmpty = null, poolAgvBlue = null, poolGreenTote = null, poolCarton = null, poolCellcon = null, poolKitTray = null, poolKitCradle = null, poolKitCw = null;
const kitFlowByUnit = {};
const kitGantryByUnit = {};
let animCellInCarriage = null, animCellInRobot = null, animSorterRobot = null, animHanCEastLift = null, animHanCWestLift = null, animHanCSlideBox = null;
const animCellconLifts = [];
const gateBeaconMats = [];
const _tmpMat = typeof THREE !== 'undefined' ? new THREE.Matrix4() : null;
const _tmpMat2 = typeof THREE !== 'undefined' ? new THREE.Matrix4() : null;
const _tmpPos = typeof THREE !== 'undefined' ? new THREE.Vector3() : null;
const _tmpQuat = typeof THREE !== 'undefined' ? new THREE.Quaternion() : null;
const _tmpScale = typeof THREE !== 'undefined' ? new THREE.Vector3(1, 1, 1) : null;
const _tmpEuler = typeof THREE !== 'undefined' ? new THREE.Euler(0, 0, 0, 'YXZ') : null;

function createInstancedAsset(templateGroup, maxCount, skipCargo = false) {
  templateGroup.updateMatrixWorld(true);
  const parts = [];
  function walk(node) {
    if (skipCargo && node.name && (node.name.startsWith('cargo_slot') || node.name === 'cargo_active' || node.name === 'cargo_held')) {
      return;
    }
    if (node.isMesh && node.geometry && node.material) {
      const im = new THREE.InstancedMesh(node.geometry, node.material, maxCount);
      im.count = 0;
      im.frustumCulled = false;
      scene.add(im);
      parts.push({ im, local: node.matrixWorld.clone() });
    }
    for (const ch of node.children) walk(ch);
  }
  walk(templateGroup);
  return {
    parts,
    maxCount,
    count: 0,
    reset() { this.count = 0; },
    push(x, y, z, yaw = 0, sx = 1, sy = 1, sz = 1) {
      if (this.count >= this.maxCount) return;
      _tmpPos.set(x, y, z);
      _tmpEuler.set(0, yaw, 0);
      _tmpQuat.setFromEuler(_tmpEuler);
      _tmpScale.set(sx, sy, sz);
      _tmpMat.compose(_tmpPos, _tmpQuat, _tmpScale);
      const idx = this.count++;
      for (let i = 0; i < parts.length; i++) {
        _tmpMat2.multiplyMatrices(_tmpMat, parts[i].local);
        parts[i].im.setMatrixAt(idx, _tmpMat2);
      }
    },
    pushTilt(x, y, z, yaw = 0, pitch = 0, sx = 1, sy = 1, sz = 1) {
      if (this.count >= this.maxCount) return;
      _tmpPos.set(x, y, z);
      _tmpEuler.set(pitch, yaw, 0, 'YXZ');
      _tmpQuat.setFromEuler(_tmpEuler);
      _tmpScale.set(sx, sy, sz);
      _tmpMat.compose(_tmpPos, _tmpQuat, _tmpScale);
      const idx = this.count++;
      for (let i = 0; i < parts.length; i++) {
        _tmpMat2.multiplyMatrices(_tmpMat, parts[i].local);
        parts[i].im.setMatrixAt(idx, _tmpMat2);
      }
    },
    setAt(idx, x, y, z, yaw = 0, sx = 1, sy = 1, sz = 1) {
      if (idx >= this.maxCount) return;
      _tmpPos.set(x, y, z);
      _tmpEuler.set(0, yaw, 0);
      _tmpQuat.setFromEuler(_tmpEuler);
      _tmpScale.set(sx, sy, sz);
      _tmpMat.compose(_tmpPos, _tmpQuat, _tmpScale);
      for (let i = 0; i < parts.length; i++) {
        _tmpMat2.multiplyMatrices(_tmpMat, parts[i].local);
        parts[i].im.setMatrixAt(idx, _tmpMat2);
      }
    },
    commit(explicitCount = null) {
      const c = explicitCount !== null ? explicitCount : this.count;
      for (let i = 0; i < parts.length; i++) {
        parts[i].im.count = c;
        parts[i].im.instanceMatrix.needsUpdate = true;
      }
    },
  };
}
const projLabels3d = []; // { el, pos: Vector3, getText, clsName, tier, w, h, dimsDirty }
const alertLabels3d = []; // pooled dynamic alert pills
const mateconPickList3d = []; // raycast targets for the 2 Matecon PCs (ACR left, CTU right)
const chargerGroups3d = []; // DAIHEN D-Broad wireless charger 3D groups (ACR/CTU/AMM/AGV)
let activeMateconId = null;
let selectedStationHighlight3d = null;
let selectedSkuHighlight3d = null;
let selectedSkuPin3d = null;
let stationPopOpen = false;
let stationPopFilter = 'all'; // 'all' | 'thresh' | 'CTU' | 'AGV' | 'AMM'
let stationPopChartOpen = true;
let stationPopLastKey = null;
let lastPopDomMs = 0;
let lastEvalMap = null;
const beamPool3d = []; // pre-allocated reusable THREE.Line pool (zero per-frame GPU alloc/dispose)
const BEAM_POOL_SIZE = 10;
const BEAM_SEG_PTS = 19;
const labels3dLayer = document.getElementById('labels-3d');
let labels3dLeadersSvg = null;
let showAlertLabels3d = true;
let cleanViewMode = false;
let activeCleanCam = null;
let camAnim = null;
const CLEAN_CAM_PRESETS = {
  clean_kho:      { pos: [-52.6, 20.2, 40.0], target: [-70.8, 1.0, 6.5] },
  clean_line:     { pos: [58.2, 9.8, 2.2],    target: [45.8, 0.9, -9.2] },
  clean_overview: { pos: [52.5, 66.9, 64.3],  target: [16.6, 0.5, 1.2] },
};
// 1st-person (FPV front-nose) & 3rd-person (Chase gimbal) camera rigs calibrated to exact manifest.json GLB bounds
const VEH_CAM_RIGS = {
  ACR: {
    fpv:   { fwd: 0.68, y: 1.55, look: 9.0, lookY: 1.25 },
    chase: { back: 5.8, y: 3.60, side: 1.05, lookFwd: 1.0, lookY: 1.25 },
  },
  CTU: {
    fpv:   { fwd: 0.68, y: 1.22, look: 9.5, lookY: 0.96 },
    chase: { back: 4.8, y: 2.65, side: 0.85, lookFwd: 1.1, lookY: 0.85 },
  },
  AGV: {
    fpv:   { fwd: 0.88, y: 1.45, look: 9.5, lookY: 1.12 },
    chase: { back: 5.4, y: 3.05, side: 0.90, lookFwd: 1.1, lookY: 1.05 },
  },
  AMM: {
    fpv:   { fwd: 0.78, y: 1.38, look: 9.5, lookY: 1.08 },
    chase: { back: 4.9, y: 2.75, side: 0.85, lookFwd: 1.1, lookY: 0.95 },
  },
};
const DEFAULT_CAM_FOV = 42;
const FPV_CAM_FOV = 58;
const followCam = {
  active: false,
  fleet: 'CTU',
  vehId: null,
  pov: '3rd', // '3rd' | '1st'
  chaseAutoAlign: true,
  smoothYaw: 0,
  smoothX: 0,
  smoothZ: 0,
  prevX: null,
  prevZ: null,
  initialized: false,
  fpvLookOffset: 0,
  fpvDragging: false,
  fpvLastClientX: 0,
};
// 8-scene cinematic Video Tour matching AMS_FUSERライン動画.mp4 continuous flow (126 s total)
const VIDEO_TOUR_SCENES = [
  { t0: 0,   t1: 10,  speed: 2, kind: 'pan',        p0: [-52.0,  8.2, -11.5], g0: [-61.8, 1.0,  -5.5], p1: [-55.0,  7.6,  -8.5], g1: [-61.8, 1.0,  -5.5] },
  { t0: 10,  t1: 24,  speed: 2, kind: 'pan',        p0: [-61.5,  9.8,  11.5], g0: [-72.0, 1.4,   2.5], p1: [-62.0,  8.2,  -4.0], g1: [-73.5, 1.4,  -7.5] },
  { t0: 24,  t1: 38,  speed: 2, kind: 'pan',        p0: [-65.5,  4.4,  25.0], g0: [-62.6, 1.0,  20.6], p1: [-49.5, 10.0,  24.8], g1: [-58.5, 1.2,  15.6] },
  { t0: 38,  t1: 52,  speed: 2, kind: 'pan',        p0: [-46.5, 12.0,  16.5], g0: [-54.0, 1.0,   8.0], p1: [-53.5,  8.2,  11.5], g1: [-59.5, 1.0,   4.5] },
  { t0: 52,  t1: 78,  speed: 5, kind: 'follow_ctu', offset: [-4.8, 7.6, 11.4] },
  { t0: 78,  t1: 98,  speed: 2, kind: 'pan',        p0: [ 42.0,  6.2,  -1.8], g0: [ 46.5, 1.0, -12.0], p1: [ 62.5,  6.5,  -1.5], g1: [ 64.5, 1.0, -12.0] },
  { t0: 98,  t1: 112, speed: 3, kind: 'pan',        p0: [ -6.5,  8.2,  12.5], g0: [-14.5, 1.0,   3.8], p1: [-24.5, 10.5,  11.5], g1: [-26.0, 1.0,  -2.5] },
  { t0: 112, t1: 126, speed: 5, kind: 'pan',        p0: [-52.6, 20.2,  40.0], g0: [-70.8, 1.0,   6.5], p1: [ 52.5, 66.9,  64.3], g1: [ 16.6, 0.5,   1.2] },
];
const VIDEO_TOUR_DURATION_S = VIDEO_TOUR_SCENES[VIDEO_TOUR_SCENES.length - 1].t1;
const videoTour = {
  active: false,
  elapsedS: 0,
  lastSceneIdx: -1,
  followVehId: null,
  blendFromPos: null,
  blendFromTgt: null,
  blendSec: 0,
  blendDur: 1.8,
};
const _projVec = typeof THREE !== 'undefined' ? new THREE.Vector3() : null;
const _raycaster = typeof THREE !== 'undefined' ? new THREE.Raycaster() : null;
const _ptrNdc = typeof THREE !== 'undefined' ? new THREE.Vector2() : null;
const haloGeo = typeof THREE !== 'undefined' ? new THREE.RingGeometry(0.72, 0.96, 20) : null;
if (haloGeo) haloGeo.rotateX(-Math.PI / 2);

function ensureLabels3dLeadersSvg() {
  if (!labels3dLayer) return null;
  if (!labels3dLeadersSvg || !labels3dLayer.contains(labels3dLeadersSvg)) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('class', 'labels-3d-leaders');
    svg.setAttribute('id', 'labels-3d-leaders');
    svg.setAttribute('aria-hidden', 'true');
    labels3dLayer.insertBefore(svg, labels3dLayer.firstChild);
    labels3dLeadersSvg = svg;
  }
  return labels3dLeadersSvg;
}

function labelPriorityTier(clsName) {
  if (clsName.includes('is-line') || clsName.includes('is-door')) return 0;
  if (clsName.includes('is-chg')) return 2;
  if (clsName.includes('is-zone')) return 3;
  if (clsName.includes('is-ev')) return 4;
  return 3;
}

function addProjectedLabel(posVec, getText, clsName, extraStyle = null, onClick = null) {
  const el = document.createElement('div');
  el.className = 'lbl-3d ' + clsName;
  if (extraStyle) Object.assign(el.style, extraStyle);
  el.textContent = typeof getText === 'function' ? getText() : String(getText);
  if (onClick) el.addEventListener('click', ev => { ev.stopPropagation(); onClick(); });
  labels3dLayer.appendChild(el);
  projLabels3d.push({
    el,
    pos: posVec,
    clsName,
    tier: labelPriorityTier(clsName),
    getText: typeof getText === 'function' ? getText : () => String(getText),
    w: 0,
    h: 0,
    dimsDirty: true,
    lastSlotIdx: 0,
  });
  return el;
}

function update3DLabelsText() {
  for (const item of projLabels3d) {
    item.el.textContent = item.getText();
    item.dimsDirty = true;
  }
  for (const al of alertLabels3d) al.dimsDirty = true;
}

function measureLabel3d(item) {
  if (!item.dimsDirty && item.w > 0 && item.h > 0) return;
  const prevDisp = item.el.style.display;
  const prevVis = item.el.style.visibility;
  item.el.style.visibility = 'hidden';
  item.el.style.display = '';
  item.w = item.el.offsetWidth || Math.max(36, (item.el.textContent || '').length * 6.4 + 16);
  item.h = item.el.offsetHeight || 22;
  item.el.style.display = prevDisp;
  item.el.style.visibility = prevVis;
  item.dimsDirty = false;
}

const LBL_OFFSETS_LINE = [[0, 0], [0, -28], [0, 28], [0, -54], [0, 54], [-64, 0], [64, 0]];
const LBL_OFFSETS_ZONE = [[0, 0], [0, -28], [0, 28], [-72, -26], [72, -26], [0, -56], [0, 56]];
const LBL_OFFSETS_EV = [[0, 0], [0, -22], [0, 22]];
const LBL_OFFSETS_ALERT = [[0, -18], [0, -48], [0, 26], [0, -76], [0, 54], [-96, -42], [96, -42], [-96, 28], [96, 28]];

function rectsOverlapWithPad(a, b, padX, padY) {
  return !(a.x2 + padX <= b.x1 || b.x2 + padX <= a.x1 || a.y2 + padY <= b.y1 || b.y2 + padY <= a.y1);
}

function update3DLabelsOverlay() {
  if (!threeOk || activeView !== '3d' || !_projVec) return;
  if (cleanViewMode) {
    if (labels3dLeadersSvg && labels3dLeadersSvg.childNodes.length) labels3dLeadersSvg.innerHTML = '';
    return;
  }
  const w = view3d.clientWidth;
  const h = view3d.clientHeight;
  if (w <= 0 || h <= 0) return;
  const leaderSvg = ensureLabels3dLeadersSvg();
  const topHud = stageCardEl ? stageCardEl.querySelector('.hud-top') : null;
  const botHud = stageCardEl ? stageCardEl.querySelector('.hud-bottom') : null;
  const fsBar = stageCardEl ? stageCardEl.querySelector('.fs-playback-bar') : null;
  const topPad = topHud ? Math.min(h * 0.36, topHud.offsetHeight + 12) : 64;
  const fsH = (fsBar && fsBar.offsetHeight > 0) ? (fsBar.offsetHeight + 16) : 0;
  const botPad = (botHud ? (botHud.offsetHeight + 12) : 38) + fsH;
  const sidePad = 8;
  const PAD_X = 10;
  const PAD_Y = 7;

  const candidates = [];
  for (let i = 0; i < projLabels3d.length; i++) {
    const item = projLabels3d[i];
    _projVec.copy(item.pos).project(camera);
    if (_projVec.z > 1 || _projVec.z < -1) {
      item.el.style.display = 'none';
      continue;
    }
    const sx = (_projVec.x * 0.5 + 0.5) * w;
    const sy = (-_projVec.y * 0.5 + 0.5) * h;
    if (sx < -60 || sx > w + 60 || sy < -24 || sy > h + 24) {
      item.el.style.display = 'none';
      continue;
    }
    measureLabel3d(item);
    const offsets = item.tier === 0 ? LBL_OFFSETS_LINE : (item.tier === 4 ? LBL_OFFSETS_EV : LBL_OFFSETS_ZONE);
    candidates.push({
      item,
      el: item.el,
      ax: sx,
      ay: sy,
      bw: item.w,
      bh: item.h,
      tier: item.tier,
      ord: i,
      isAlert: false,
      isCrit: false,
      allowClampX: item.tier === 0,
      offsets,
      leaderColor: '#64748b',
    });
  }

  for (let i = 0; i < alertLabels3d.length; i++) {
    const al = alertLabels3d[i];
    if (!al.active || !showAlertLabels3d) {
      al.el.style.display = 'none';
      continue;
    }
    _projVec.copy(al.pos).project(camera);
    if (_projVec.z > 1 || _projVec.z < -1) {
      al.el.style.display = 'none';
      continue;
    }
    const sx = (_projVec.x * 0.5 + 0.5) * w;
    const sy = (-_projVec.y * 0.5 + 0.5) * h;
    if (sx < sidePad || sx > w - sidePad || sy < sidePad || sy > h - sidePad) {
      al.el.style.display = 'none';
      continue;
    }
    measureLabel3d(al);
    const tier = al.isCrit ? 1 : (al.isSelected ? 1.5 : 5);
    candidates.push({
      item: al,
      el: al.el,
      ax: sx,
      ay: sy,
      bw: al.w,
      bh: al.h,
      tier,
      ord: 1000 + i,
      isAlert: true,
      isCrit: Boolean(al.isCrit),
      allowClampX: true,
      offsets: LBL_OFFSETS_ALERT,
      leaderColor: al.isCrit ? '#dc2626' : '#d97706',
    });
  }

  if (selectedSkuPin3d && selectedSkuPin3d.active) {
    _projVec.copy(selectedSkuPin3d.pos).project(camera);
    if (_projVec.z <= 1 && _projVec.z >= -1) {
      const sx = (_projVec.x * 0.5 + 0.5) * w;
      const sy = (-_projVec.y * 0.5 + 0.5) * h;
      if (sx >= sidePad && sx <= w - sidePad && sy >= sidePad && sy <= h - sidePad) {
        measureLabel3d(selectedSkuPin3d);
        candidates.push({
          item: selectedSkuPin3d,
          el: selectedSkuPin3d.el,
          ax: sx,
          ay: sy,
          bw: selectedSkuPin3d.w,
          bh: selectedSkuPin3d.h,
          tier: 0.5,
          ord: 900,
          isAlert: true,
          isCrit: false,
          allowClampX: true,
          offsets: LBL_OFFSETS_ALERT,
          leaderColor: '#0e7490',
        });
      } else {
        selectedSkuPin3d.el.style.display = 'none';
      }
    } else {
      selectedSkuPin3d.el.style.display = 'none';
    }
  } else if (selectedSkuPin3d) {
    selectedSkuPin3d.el.style.display = 'none';
  }

  candidates.sort((a, b) => (a.tier - b.tier) || (a.ord - b.ord));

  const placed = [];
  const stPopEl = document.getElementById('station-pop');
  const popVisible = Boolean(stPopEl && !stPopEl.hidden && stPopEl.offsetWidth > 0);
  const popSafeRight = (popVisible && stPopEl.offsetLeft > 140) ? (stPopEl.offsetLeft - 10) : (w - sidePad);
  if (popVisible) {
    placed.push({
      x1: stPopEl.offsetLeft,
      y1: stPopEl.offsetTop,
      x2: stPopEl.offsetLeft + stPopEl.offsetWidth,
      y2: stPopEl.offsetTop + stPopEl.offsetHeight,
    });
  }
  const leaderParts = [];
  for (const c of candidates) {
    const { item, el, ax, ay, bw, bh, offsets } = c;
    const halfW = bw * 0.5;
    const halfH = bh * 0.5;
    // Build slot trial order with gentle hysteresis (prefer previous valid slot for same station/label)
    const slotOrder = [];
    if (item.lastSlotIdx >= 0 && item.lastSlotIdx < offsets.length) slotOrder.push(item.lastSlotIdx);
    for (let si = 0; si < offsets.length; si++) {
      if (si !== item.lastSlotIdx) slotOrder.push(si);
    }

    let chosen = null;
    for (const si of slotOrder) {
      let cx = ax + offsets[si][0];
      let cy = ay + offsets[si][1];
      if (c.allowClampX) {
        const maxRight = (c.tier === 0.5 && popVisible) ? Math.max(sidePad + halfW, popSafeRight - halfW) : (w - sidePad - halfW);
        cx = Math.max(sidePad + halfW, Math.min(maxRight, cx));
      }
      if (c.tier === 0) {
        cy = Math.max(topPad + halfH, Math.min(h - botPad - halfH, cy));
      }
      const rect = { x1: cx - halfW, y1: cy - halfH, x2: cx + halfW, y2: cy + halfH };
      if (rect.x1 < sidePad || rect.x2 > w - sidePad || rect.y1 < topPad || rect.y2 > h - botPad) continue;
      let hit = false;
      for (let pi = 0; pi < placed.length; pi++) {
        if (rectsOverlapWithPad(rect, placed[pi], PAD_X, PAD_Y)) {
          hit = true;
          break;
        }
      }
      if (!hit) {
        chosen = { cx, cy, rect, si };
        break;
      }
    }

    if (!chosen) {
      el.style.display = 'none';
      continue;
    }

    placed.push(chosen.rect);
    item.lastSlotIdx = chosen.si;
    el.style.display = '';
    el.style.transform = `translate(-50%, -50%) translate3d(${chosen.cx.toFixed(1)}px, ${chosen.cy.toFixed(1)}px, 0)`;

    const distMoved = Math.hypot(chosen.cx - ax, chosen.cy - ay);
    if (c.isAlert || distMoved > 11) {
      const edgeY = chosen.cy > ay ? chosen.rect.y1 : (chosen.cy < ay ? chosen.rect.y2 : chosen.cy);
      const edgeX = Math.max(chosen.rect.x1 + 8, Math.min(chosen.rect.x2 - 8, ax));
      leaderParts.push(
        `<line x1="${edgeX.toFixed(1)}" y1="${edgeY.toFixed(1)}" x2="${ax.toFixed(1)}" y2="${ay.toFixed(1)}" stroke="rgba(15,23,42,0.42)" stroke-width="2.6" stroke-linecap="round"/>` +
        `<line x1="${edgeX.toFixed(1)}" y1="${edgeY.toFixed(1)}" x2="${ax.toFixed(1)}" y2="${ay.toFixed(1)}" stroke="${c.leaderColor}" stroke-width="1.35" stroke-linecap="round"/>` +
        `<circle cx="${ax.toFixed(1)}" cy="${ay.toFixed(1)}" r="3.1" fill="${c.leaderColor}" stroke="#ffffff" stroke-width="1.2"/>`
      );
    }
  }
  if (leaderSvg) leaderSvg.innerHTML = leaderParts.join('');
  updateMeasureLabels3D();
}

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

function init3D() {
  try {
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
    const geo = DES_TRACES.geometry;
    const wh = geo.warehouse || {};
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
    function cloneEmptyConveyorSeg() {
      const seg = templates3d['conveyor_seg.glb'].clone();
      seg.traverse(obj => {
        if (obj.name && obj.name.startsWith('cargo_slot')) obj.visible = false;
      });
      return seg;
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
        const seg = cloneEmptyConveyorSeg();
        seg.position.set(fc.x, 0, fc.z);
        seg.scale.set(Math.max(0.65, (fc.w || 1.4) / 2.0), 1, 0.85);
        scene.add(seg);
      } else if (fc.kind === 'ng_exit') {
        // Cổng xuất NG (băng tải nhánh Đông sức chứa 2 thùng Oricon NG + thanh chặn cuối + thùng NG mẫu)
        const sx = Math.max(0.75, (fc.w || 1.70) / 2.0);
        const seg = cloneEmptyConveyorSeg();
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
          () => (currentLang === 'ja' ? 'NG排出口 (2箱) & NGパレット' : 'Cổng xuất NG (2 th) & Pallet NG'),
          'is-zone'
        );
      } else {
        const sx = Math.max(0.7, (fc.w || 2.0) / 2.0);
        const seg = cloneEmptyConveyorSeg();
        seg.position.set(fc.x, 0, fc.z);
        seg.scale.set(sx, 1, 1);
        scene.add(seg);
      }
    }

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

    // 5. Point 32 CTU Empty Oricon Return Conveyor (striped stub into green bay)
    const pt32Conv = cloneEmptyConveyorSeg();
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

    // 4 Independent U-lines (19.5 m x 5.2 m) — true 1:1 Detail layout + Total layout.2
    const lineMat = new THREE.MeshStandardMaterial({ color: 0xf1f5f9, roughness: 0.88 });
    const lineBorderRedMat = new THREE.MeshStandardMaterial({ color: 0xdc2626, roughness: 0.55 });
    const aisleMat = new THREE.MeshStandardMaterial({ color: 0xdbe4ef, roughness: 0.90 });
    const uBridgeGreenMat = new THREE.MeshStandardMaterial({ color: 0x4ade80, roughness: 0.52 });
    const uBridgeFrameMat = new THREE.MeshStandardMaterial({ color: 0x15803d, roughness: 0.50 });
    const fgCartDeckMat = new THREE.MeshStandardMaterial({ color: 0x84cc16, roughness: 0.55 });
    const fgCartRimMat = new THREE.MeshStandardMaterial({ color: 0x4d7c0f, roughness: 0.50 });
    const fgUnitMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.48, metalness: 0.18 });
    const specYellowMat = new THREE.MeshStandardMaterial({ color: 0xfacc15, roughness: 0.45 });
    const specBodyMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.48 });
    const specTealMat = new THREE.MeshStandardMaterial({ color: 0x0f4c5c, roughness: 0.55 });
    const specScreenMat = new THREE.MeshStandardMaterial({ color: 0x0284c7, emissive: 0x0369a1, emissiveIntensity: 0.35, roughness: 0.3 });

    function buildLineFloorOverlayTexture(ln, lineStations) {
      const c = document.createElement('canvas');
      c.width = 1024;
      c.height = 288;
      const g = c.getContext('2d');
      g.clearRect(0, 0, c.width, c.height);
      const px = xm => ((xm - ln.x) / ln.length) * c.width;
      const py = zm => ((zm - (ln.z - ln.width / 2)) / ln.width) * c.height;

      // Real factory floor lines (matching Field Photos 1-7):
      // 1) Crisp white aisle boundary rails + outer workstation pocket lines
      const yAisleN = py(ln.z - 0.76);
      const yAisleS = py(ln.z + 0.76);
      g.strokeStyle = 'rgba(255, 255, 255, 0.92)';
      g.lineWidth = 2.6;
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

      // 2) Center dark magnetic/optical guide tape along robot corridor (Photo 4)
      const cy = c.height * 0.5;
      g.strokeStyle = 'rgba(15, 23, 42, 0.55)';
      g.lineWidth = 2.5;
      g.beginPath();
      g.moveTo(0, cy); g.lineTo(c.width, cy);
      g.stroke();

      // Central 1-way West->East corridor stencil ("CTU+AGV+AMM ->") & 5 chevrons
      g.fillStyle = 'rgba(250, 204, 21, 0.92)';
      g.fillRect(px(ln.x + 0.55), cy - 13, px(ln.x + 4.35) - px(ln.x + 0.55), 26);
      g.strokeStyle = '#0f172a';
      g.lineWidth = 2;
      g.strokeRect(px(ln.x + 0.55), cy - 13, px(ln.x + 4.35) - px(ln.x + 0.55), 26);
      g.fillStyle = '#0f172a';
      g.font = '800 17px "Segoe UI", Arial, sans-serif';
      g.textAlign = 'center';
      g.textBaseline = 'middle';
      g.fillText('CTU + AGV + AMM', px(ln.x + 2.45), cy + 0.5);

      g.fillStyle = '#1d4ed8';
      for (const ax of [5.4, 8.6, 11.8, 15.0, 18.0]) {
        const x0 = px(ln.x + ax);
        g.beginPath();
        g.moveTo(x0 + 18, cy);
        g.lineTo(x0 - 8, cy - 12);
        g.lineTo(x0 - 2, cy - 5);
        g.lineTo(x0 - 22, cy - 5);
        g.lineTo(x0 - 22, cy + 5);
        g.lineTo(x0 - 2, cy + 5);
        g.lineTo(x0 - 8, cy + 12);
        g.closePath();
        g.fill();
      }

      // Per-station K1..K20 yellow badges, white bay dividers, black optical STD stop markers (Photo 4) & STD1..20 tags
      for (const st of lineStations) {
        const isSouth = st.std_num <= 10;
        const dir = isSouth ? 1 : -1;
        const stdSide = st.std_side || (st.std_num === 10 ? 'E' : 'W');
        const isEastStd = stdSide === 'E';
        const specEq = st.special_equip || '';
        const isCompGia = (specEq === 'k17_press_chk' || specEq === 'k19_unit_clean');
        const sx = isCompGia ? (st.x - 0.38) : (isEastStd ? (st.x + 0.70) : (st.x - 0.70));
        const wx = isEastStd ? (st.x - 0.48) : (st.x + 0.48);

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

        // Black optical/RFID stop marker aligned dead-center with STD rack inside aisle (Photo 4)
        const stx = px(sx);
        const markY = py(st.z + dir * 0.50);
        g.fillStyle = '#0f172a';
        g.fillRect(stx - 3.5, markY - 5, 7, 10);

        // K badge along outer edge behind operator walkway (cleanly readable top-down)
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

        // STD pill right along inner corridor edge
        const sty = py(st.z + dir * 0.72);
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

    function addFinishedGoodsCart(cx, cz) {
      const grp = new THREE.Group();
      const deck = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.08, 0.94), fgCartDeckMat);
      deck.position.set(0, 0.22, 0);
      grp.add(deck);
      const rim = new THREE.Mesh(new THREE.BoxGeometry(0.48, 0.04, 0.96), fgCartRimMat);
      rim.position.set(0, 0.27, 0);
      grp.add(rim);
      const handle = new THREE.Mesh(new THREE.BoxGeometry(0.44, 0.72, 0.04), fgCartRimMat);
      handle.position.set(0, 0.58, -0.45);
      grp.add(handle);
      // 4 casters
      const wheelGeo = new THREE.CylinderGeometry(0.055, 0.055, 0.04, 8);
      wheelGeo.rotateZ(Math.PI / 2);
      for (const wx of [-0.17, 0.17]) {
        for (const wz of [-0.34, 0.34]) {
          const w = new THREE.Mesh(wheelGeo, fgUnitMat);
          w.position.set(wx, 0.06, wz);
          grp.add(w);
        }
      }
      // Finished assembly unit resting on deck
      const unitBox = new THREE.Mesh(new THREE.BoxGeometry(0.34, 0.32, 0.54), fgUnitMat);
      unitBox.position.set(0, 0.44, 0.06);
      grp.add(unitBox);
      grp.position.set(cx, 0.05, cz);
      scene.add(grp);
    }

    function addFuserSpecialProp(kind, stRec) {
      const grp = new THREE.Group();
      if (kind === 'k7_clean_glue') {
        // Làm sạch (70x40x90) + Hộp làm sạch (60x50x120) at stdX zone (FUSER K7 has no CTU/Giá Ori!)
        const clean1 = new THREE.Mesh(new THREE.BoxGeometry(0.56, 0.88, 0.38), specBodyMat);
        clean1.position.set(stRec.stdX, 0.52, stRec.z + 1.62);
        grp.add(clean1);
        const trim1 = new THREE.Mesh(new THREE.BoxGeometry(0.60, 0.06, 0.42), specYellowMat);
        trim1.position.set(stRec.stdX, 0.96, stRec.z + 1.62);
        grp.add(trim1);
        const boxCab = new THREE.Mesh(new THREE.BoxGeometry(0.42, 1.16, 0.34), specBodyMat);
        boxCab.position.set(stRec.stdX - 0.14, 0.66, stRec.z + 1.98);
        grp.add(boxCab);
        const boxRim = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.06, 0.38), specYellowMat);
        boxRim.position.set(stRec.stdX - 0.14, 1.25, stRec.z + 1.98);
        grp.add(boxRim);
        // Bàn chờ khô keo (dark-teal bench on East edge of K7, clear of K7 operator & K8)
        const dryTbl = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.84, 0.86), specTealMat);
        dryTbl.position.set(stRec.x + 0.91, 0.50, stRec.z + 1.95);
        grp.add(dryTbl);
      } else if (kind === 'k9_glue') {
        // Bôi keo (70x40x45) yellow-trimmed glue bench cleanly East of K9 operator (clear of inverted K10)
        const glue = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.70, 0.52), specBodyMat);
        glue.position.set(stRec.x + 0.88, 0.43, stRec.z + 1.88);
        grp.add(glue);
        const gRim = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.06, 0.56), specYellowMat);
        gRim.position.set(stRec.x + 0.88, 0.79, stRec.z + 1.88);
        grp.add(gRim);
      } else if (kind === 'k17_press_chk') {
        // Kiểm tra ép (80x60x60) yellow-framed press tester flanking compact bridge at K17
        const press = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.96, 0.52), specBodyMat);
        press.position.set(stRec.x - 0.80, 0.56, stRec.z - 1.78);
        grp.add(press);
        const pTop = new THREE.Mesh(new THREE.BoxGeometry(0.40, 0.08, 0.56), specYellowMat);
        pTop.position.set(stRec.x - 0.80, 1.06, stRec.z - 1.78);
        grp.add(pTop);
      } else if (kind === 'k19_unit_clean') {
        // Làm sạch UNIT (90x60x130) tall cleaning booth flanking compact bridge at K19
        const booth = new THREE.Mesh(new THREE.BoxGeometry(0.36, 1.26, 0.54), specBodyMat);
        booth.position.set(stRec.x - 0.80, 0.71, stRec.z - 1.78);
        grp.add(booth);
        const bTop = new THREE.Mesh(new THREE.BoxGeometry(0.40, 0.07, 0.58), specYellowMat);
        bTop.position.set(stRec.x - 0.80, 1.35, stRec.z - 1.78);
        grp.add(bTop);
      } else if (kind === 'k20_final_chk') {
        // Kiểm tra cuối (80x60x120) final inspection cabinet at K20 (FUSER K20 has no CTU/Giá Ori!)
        const cab = new THREE.Mesh(new THREE.BoxGeometry(0.66, 1.18, 0.52), specBodyMat);
        cab.position.set(stRec.stdX, 0.67, stRec.z - 1.80);
        grp.add(cab);
        const top = new THREE.Mesh(new THREE.BoxGeometry(0.70, 0.06, 0.56), specYellowMat);
        top.position.set(stRec.stdX, 1.27, stRec.z - 1.80);
        grp.add(top);
        const scr = new THREE.Mesh(new THREE.BoxGeometry(0.44, 0.28, 0.04), specScreenMat);
        scr.position.set(stRec.stdX, 1.02, stRec.z - 2.07);
        grp.add(scr);
      }
      scene.add(grp);
    }

    for (const ln of geo.lines) {
      const cx = ln.x + ln.length / 2;
      // Outer crisp red perimeter frame (19.5 m x 5.2 m exact Detail layout red boundary)
      const redN = new THREE.Mesh(new THREE.BoxGeometry(ln.length + 0.16, 0.06, 0.08), lineBorderRedMat);
      redN.position.set(cx, 0.04, ln.z - ln.width / 2 - 0.04);
      scene.add(redN);
      const redS = new THREE.Mesh(new THREE.BoxGeometry(ln.length + 0.16, 0.06, 0.08), lineBorderRedMat);
      redS.position.set(cx, 0.04, ln.z + ln.width / 2 + 0.04);
      scene.add(redS);
      for (const ex of [ln.x - 0.04, ln.x + ln.length + 0.04]) {
        const redSide = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.06, ln.width + 0.16), lineBorderRedMat);
        redSide.position.set(ex, 0.04, ln.z);
        scene.add(redSide);
      }

      for (const side of [-1, 1]) {
        const strip = new THREE.Mesh(new THREE.BoxGeometry(ln.length, 0.06, 1.82), lineMat);
        strip.position.set(cx, 0.03, ln.z + side * 1.69);
        scene.add(strip);
      }
      const aisle = new THREE.Mesh(new THREE.PlaneGeometry(ln.length, 1.56), aisleMat);
      aisle.rotation.x = -Math.PI / 2;
      aisle.position.set(cx, 0.055, ln.z);
      scene.add(aisle);

      // Floor overlay with K1..K20 badges, STD1..20 tags & West->East central aisle arrows
      const lineStations = geo.stations.filter(s => s.unit === ln.unit);
      const overlayMesh = new THREE.Mesh(
        new THREE.PlaneGeometry(ln.length, ln.width),
        new THREE.MeshBasicMaterial({ map: buildLineFloorOverlayTexture(ln, lineStations), transparent: true, depthWrite: false })
      );
      overlayMesh.rotation.x = -Math.PI / 2;
      overlayMesh.position.set(cx, 0.068, ln.z);
      scene.add(overlayMesh);

      // Floor threshold bands across central lane at West (K20->K1) and East (K10->K11) overhead pulley gantries
      for (const bx of [ln.x - 0.32, ln.x + ln.length + 0.32]) {
        const band = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.014, 1.56), uBridgeGreenMat);
        band.position.set(bx, 0.062, ln.z);
        scene.add(band);
      }

      // 2 Finished-goods carts (xe để thành phẩm 1200x700) at Northwest exit (K20) on all 4 lines
      addFinishedGoodsCart(ln.x - 0.90, ln.z - 2.02);
      addFinishedGoodsCart(ln.x - 0.36, ln.z - 2.02);

      const isUpper = ln.corridor === 'UPPER';
      const lblZ = isUpper ? (ln.z - 3.35) : (ln.z + 3.35);
      addProjectedLabel(
        new THREE.Vector3(cx, 2.4, lblZ),
        `${ln.unit} (20 K · 20 STD)`,
        'is-line',
        null,
        () => focusCameraOn(cx, ln.z, 17, 17)
      );
    }

    // Procedural lean-pipe rear multi-tier rack templates (1T / 2T / 3T sloped 12 deg toward operator -Z, matching Detail layout 矢視図A)
    const rearPipeMat = new THREE.MeshStandardMaterial({ color: 0xcfd6df, roughness: 0.38, metalness: 0.65 });
    const rearRailMat = new THREE.MeshStandardMaterial({ color: 0xbcc5d0, roughness: 0.34, metalness: 0.72 });
    const rearFootMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.45, metalness: 0.60 });
    const rearDeckMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.62, metalness: 0.15 });
    const rearTrimMat = new THREE.MeshStandardMaterial({ color: 0x0ea5e9, roughness: 0.42, metalness: 0.18 });
    const auxTrimMat = new THREE.MeshStandardMaterial({ color: 0xf59e0b, roughness: 0.42, metalness: 0.18 });

    function mergeBoxesByMat(items) {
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

    function buildRearRackTemplate3d(tiers, width, depth, isAux = false) {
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
        addBox(rearFootMat, 0.052, 0.012, 0.052, px, 0.006, -fz);
        addBox(rearFootMat, 0.052, 0.012, 0.052, px, 0.006, fz);
        addBox(rearPipeMat, 0.024, hFront, 0.024, px, hFront * 0.5, -fz);
        addBox(rearPipeMat, 0.024, hBack, 0.024, px, hBack * 0.5, fz);
      }
      const addFlatShelf = (y, withDarkPlate = false) => {
        for (const szS of [-1, 1]) addBox(rearPipeMat, width, 0.022, 0.022, 0, y - 0.016, szS * fz);
        for (const sxS of [-1, 1]) addBox(rearPipeMat, 0.022, 0.022, depth, sxS * fx, y - 0.016, 0);
        if (withDarkPlate) {
          addBox(rearDeckMat, width - 0.02, 0.014, depth - 0.02, 0, y - 0.005, 0);
        } else {
          const nRails = width > 0.8 ? 4 : 2;
          for (let ri = 0; ri < nRails; ri++) {
            const rx = -fx + 0.11 + (ri * (width - 0.22) / Math.max(1, nRails - 1));
            addBox(rearRailMat, 0.022, 0.022, depth - 0.01, rx, y - 0.006, 0);
          }
        }
      };
      if (tiers === 1) {
        addBox(rearPipeMat, width, 0.020, 0.020, 0, 0.18, fz);
        addFlatShelf(0.74, true);
      } else if (tiers === 2) {
        // Photo 5 left & Photo 6 right: 2-tier flat matte-black tabletop rack
        addFlatShelf(0.28, true);
        addFlatShelf(0.74, true);
        if (isAux) addBox(auxTrimMat, 0.14, 0.014, 0.006, 0, 0.72, -fz - 0.014);
      } else {
        // Photo 1, 2, 5 right, 7 foreground: 3-tier open 4-pipe aluminum rack (sloped ~10 deg on top tier)
        addFlatShelf(0.28, false);
        addFlatShelf(0.74, false);
        const tiltRad = -0.18;
        const yMid = 1.195;
        addBox(rearPipeMat, width, 0.022, 0.022, 0, 1.142, -fz);
        addBox(rearPipeMat, width, 0.022, 0.022, 0, 1.242, fz);
        for (const sxS of [-1, 1]) addBox(rearPipeMat, 0.022, 0.022, depth + 0.02, sxS * fx, yMid - 0.012, 0, tiltRad);
        const nRails = width > 0.8 ? 4 : 2;
        for (let ri = 0; ri < nRails; ri++) {
          const rx = -fx + 0.11 + (ri * (width - 0.22) / Math.max(1, nRails - 1));
          addBox(rearRailMat, 0.022, 0.022, depth, rx, yMid - 0.006, 0, tiltRad);
        }
        // Subtle front aluminum anti-slip stopper on operator edge (-fz)
        addBox(rearRailMat, width - 0.02, 0.032, 0.012, 0, 1.164, -fz - 0.010);
      }
      return mergeBoxesByMat(parts);
    }

    function buildKitBridgeTemplate3d() {
      // 1.0 m unit overhead/tier-3 KIT flow-roller bridge spanning workbench K_i -> K_{i+1} (Photos 1, 2, 6, 7)
      // Scaled along X per station gap; tilted +14 deg toward operator (+Z local) matching workbench Tier 3
      const whiteRollerMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.48, metalness: 0.04 });
      const t3Rad = 0.244; // +14 deg
      const parts = [
        // 2 structural aluminum support pipes underneath
        { mat: rearPipeMat, sx: 1.0, sy: 0.022, sz: 0.022, x: 0, y: 0.005, z: -0.075 },
        { mat: rearPipeMat, sx: 1.0, sy: 0.022, sz: 0.022, x: 0, y: -0.032, z: 0.075 },
        // 2 inclined Placon roller channels
        { mat: rearRailMat, sx: 1.0, sy: 0.022, sz: 0.048, x: 0, y: 0.019, z: -0.075, rx: t3Rad },
        { mat: rearRailMat, sx: 1.0, sy: 0.022, sz: 0.048, x: 0, y: -0.019, z: 0.075, rx: t3Rad },
      ];
      // White plastic Placon wheels along both rails
      for (let wi = 0; wi < 7; wi++) {
        const wx = -0.42 + wi * 0.14;
        parts.push({ mat: whiteRollerMat, sx: 0.024, sy: 0.024, sz: 0.034, x: wx, y: 0.033, z: -0.075, rx: t3Rad });
        parts.push({ mat: whiteRollerMat, sx: 0.024, sy: 0.024, sz: 0.034, x: wx, y: -0.005, z: 0.075, rx: t3Rad });
      }
      return mergeBoxesByMat(parts);
    }

    function buildKitTrayTemplate3d() {
      // Authentic black compartmented KIT tray gliding K_i -> K_{i+1} on Tier 3 rollers (Photos 1, 2, 3, 6, 7)
      const bodyMat = new THREE.MeshStandardMaterial({ color: 0x181c22, roughness: 0.52, metalness: 0.06 });
      const divMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.50, metalness: 0.10 });
      const lblMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.72, metalness: 0.0 });
      return mergeBoxesByMat([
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

    function buildKitPulleyGantryTemplate3d() {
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
      const zIn = 0.85, zOut = 1.34, zMid = (zIn + zOut) * 0.5;
      const zSpan = zOut - zIn;
      // 1) Twin vertical aluminum pipe lifter towers (South +Z and North -Z, leaving 1.70 m clear aisle!)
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
      for (let rz = -0.80; rz <= 0.81; rz += 0.32) {
        boxes.push({ mat: aluMat, sx: hx * 2, sy: 0.020, sz: 0.020, x: 0, y: 2.268, z: rz });
      }
      // Overhead guide cable linking top pulleys across corridor
      for (const px of [-0.12, 0.12]) {
        boxes.push({ mat: cableMat, sx: 0.010, sy: 0.010, sz: zMid * 2, x: px, y: hTower - 0.04, z: 0 });
      }
      return mergeBoxesByMat(boxes);
    }

    function buildKitCradleTemplate3d() {
      // Animated moving Placon roller elevator cradle inside each lifter tower
      const aluMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.34, metalness: 0.72 });
      const placonMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.36, metalness: 0.06 });
      const trimMat = new THREE.MeshStandardMaterial({ color: 0x10b981, roughness: 0.42, metalness: 0.15 });
      return mergeBoxesByMat([
        { mat: aluMat, sx: 0.46, sy: 0.026, sz: 0.028, x: 0, y: 0, z: -0.18 },
        { mat: aluMat, sx: 0.46, sy: 0.026, sz: 0.028, x: 0, y: 0, z: 0.18 },
        { mat: trimMat, sx: 0.028, sy: 0.032, sz: 0.40, x: -0.22, y: 0.003, z: 0 },
        { mat: trimMat, sx: 0.028, sy: 0.032, sz: 0.40, x: 0.22, y: 0.003, z: 0 },
        { mat: placonMat, sx: 0.42, sy: 0.024, sz: 0.042, x: 0, y: 0.018, z: -0.11 },
        { mat: placonMat, sx: 0.42, sy: 0.024, sz: 0.042, x: 0, y: 0.018, z: 0.11 },
      ]);
    }

    function buildKitCwTemplate3d() {
      // Synchronized pulley counterweight block riding opposite the roller cradle on outer guide rail
      const steelMat = new THREE.MeshStandardMaterial({ color: 0x64748b, roughness: 0.38, metalness: 0.75 });
      const clampMat = new THREE.MeshStandardMaterial({ color: 0x16a34a, roughness: 0.40, metalness: 0.18 });
      return mergeBoxesByMat([
        { mat: steelMat, sx: 0.24, sy: 0.28, sz: 0.042, x: 0, y: 0, z: 0 },
        { mat: clampMat, sx: 0.26, sy: 0.036, sz: 0.052, x: 0, y: 0.14, z: 0 },
      ]);
    }

    function buildGreenToteTemplate3d() {
      // Dark-green industrial plastic crate visible under green workbench & lower tier of 2T black rack (Photos 3, 4, 5, 6)
      const bodyMat = new THREE.MeshStandardMaterial({ color: 0x14532d, roughness: 0.50, metalness: 0.04 });
      const rimMat = new THREE.MeshStandardMaterial({ color: 0x166534, roughness: 0.44, metalness: 0.05 });
      const lblMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.72, metalness: 0.0 });
      return mergeBoxesByMat([
        { mat: bodyMat, sx: 0.46, sy: 0.27, sz: 0.34, x: 0, y: 0.135, z: 0 },
        { mat: rimMat, sx: 0.48, sy: 0.024, sz: 0.36, x: 0, y: 0.282, z: 0 },
        { mat: lblMat, sx: 0.13, sy: 0.078, sz: 0.346, x: 0.06, y: 0.15, z: 0 },
      ]);
    }

    function buildLiteOriconTemplate3d() {
      // 60-tri visual-parity Oricon tote for static rear/aux rack storage (10x lighter than 600-tri GLB)
      const bodyMat = new THREE.MeshStandardMaterial({ color: 0x1a1e24, roughness: 0.54, metalness: 0.04 });
      const lidMat = new THREE.MeshStandardMaterial({ color: 0x7cc5e3, roughness: 0.44, metalness: 0.05 });
      const latchMat = new THREE.MeshStandardMaterial({ color: 0xea580c, roughness: 0.46, metalness: 0.02 });
      const lblMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.72, metalness: 0.0 });
      return mergeBoxesByMat([
        { mat: bodyMat, sx: 0.53, sy: 0.275, sz: 0.366, x: 0, y: 0.1375, z: 0 },
        { mat: lidMat, sx: 0.548, sy: 0.044, sz: 0.382, x: 0, y: 0.296, z: 0 },
        { mat: latchMat, sx: 0.09, sy: 0.026, sz: 0.388, x: -0.14, y: 0.282, z: 0 },
        { mat: lblMat, sx: 0.12, sy: 0.072, sz: 0.372, x: 0.04, y: 0.16, z: 0 },
      ]);
    }

    // ALL 80/80 K-stations (1:1 Detail layout: flush STD -> flush Middle Bridge -> dynamic 1..3-tier Rear Rack [+ Aux Rack for hot stations])
    stationList3d.length = 0;
    for (const k of Object.keys(stationByCode)) delete stationByCode[k];
    instStdRack = createInstancedAsset(templates3d['std_rack.glb'], 80, true);
    instWorkbench = createInstancedAsset(templates3d['workbench_3tier.glb'], 80, true);
    instGiaOri = createInstancedAsset(templates3d['gia_ori_rack.glb'], 80, false);
    instRear1T = createInstancedAsset(buildRearRackTemplate3d(1, 1.04, 0.50, false), 80, false);
    instRear2T = createInstancedAsset(buildRearRackTemplate3d(2, 1.04, 0.50, false), 80, false);
    instRear3T = createInstancedAsset(buildRearRackTemplate3d(3, 1.04, 0.50, false), 80, false);
    instAuxRack = createInstancedAsset(buildRearRackTemplate3d(2, 0.64, 0.38, true), 40, false);
    instKitBridge = createInstancedAsset(buildKitBridgeTemplate3d(), 80, false);
    instKitStub = createInstancedAsset(buildKitBridgeTemplate3d(), 20, false);
    instKitGantry = createInstancedAsset(buildKitPulleyGantryTemplate3d(), 10, false);
    instOperator = createInstancedAsset(templates3d['operator.glb'], 80, false);

    const stdPadGeo = new THREE.BoxGeometry(1.62, 0.04, 0.98);
    const stationHitGeo = new THREE.BoxGeometry(1.94, 0.72, 1.98);
    const stationHitMat = new THREE.MeshBasicMaterial({ transparent: true, opacity: 0, depthWrite: false, colorWrite: false });
    const agvBayGeo = new THREE.PlaneGeometry(0.96, 0.44);
    agvBayGeo.rotateX(-Math.PI / 2);
    const agvBayMat = new THREE.MeshStandardMaterial({ color: 0xf59e0b, roughness: 0.80, transparent: true, opacity: 0.55 });

    // Glowing 3D selection outline wrapping the entire clicked K bay (STD -> Workbench -> Operator -> Rear Rack -> K badge)
    selectedStationHighlight3d = new THREE.Group();
    const selBorderGeo = new THREE.EdgesGeometry(new THREE.BoxGeometry(1.92, 0.06, 1.96));
    const selBorderMat = new THREE.LineBasicMaterial({ color: 0x0284c7 });
    const selBorderLine = new THREE.LineSegments(selBorderGeo, selBorderMat);
    selBorderLine.position.y = 0.03;
    const selTintGeo = new THREE.PlaneGeometry(1.92, 1.96);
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

    let giaIdx = 0, r1Idx = 0, r2Idx = 0, r3Idx = 0, auxIdx = 0;
    geo.stations.forEach((st, idx) => {
      const isSouth = st.std_num <= 10;
      const dir = isSouth ? 1 : -1;
      const stdSide = st.std_side || (st.std_num === 10 ? 'E' : 'W');
      const isEastStd = stdSide === 'E';
      const specEquip = st.special_equip || '';
      const zRack = st.rack_z !== undefined ? st.rack_z : (st.z + dir * 1.15);
      const compactGia = (specEquip === 'k17_press_chk' || specEquip === 'k19_unit_clean');
      const skipBridge = (specEquip === 'k7_clean_glue' || specEquip === 'k20_final_chk');
      // Longitudinal STD rack (0.46 m aisle width x 0.60 m depth, short 366 mm face toward aisle — Photo 2!)
      const stdX = compactGia ? (st.x - 0.38) : (isEastStd ? (st.x + 0.70) : (st.x - 0.70));
      const stdZ = st.z + dir * 1.06;
      const stdYaw = isSouth ? Math.PI : 0;
      const oriLongYaw = isSouth ? (Math.PI * 0.5) : (-Math.PI * 0.5);
      const wbX = isEastStd ? (st.x - 0.48) : (st.x + 0.48);
      const wbZ = st.z + dir * 1.25;
      const wbYaw = isSouth ? 0 : Math.PI;
      // L-shaped / stepped (hình bậc thang) middle rack connects FLUSH behind longitudinal STD (1.06 + 0.30 + 0.30 = 1.66 m, 0 mm gap!)
      // Symmetrical in Z so giaYaw = 0 places lower L-step on +X (toward workbench for stdSide='W'), giaYaw = PI on -X ('E')
      const giaX = stdX;
      const giaZ = st.z + dir * 1.66;
      const giaYaw = isEastStd ? Math.PI : 0;
      const giaStepX = giaX + (isEastStd ? -0.435 : 0.435);
      // Rear multi-tier rack (1..3 tiers max) sits directly behind L-stepped rack (1.66 + 0.30 + 0.29 = 2.25 m, inside 2.60 m red border)
      const rearX = compactGia ? (st.x - 0.34) : (isEastStd ? (st.x + 0.46) : (st.x - 0.46));
      const rearZ = st.z + dir * 2.25;
      const rearTiers = st.rear_tiers || 2;
      const hasAuxRack = Boolean(st.aux_rack) && !skipBridge;
      // Auxiliary reserve rack behind operator back along outer red border (2.38 m +/- 0.19 -> max 2.57 m < 2.60 m border)
      const auxX = wbX;
      const auxZ = st.z + dir * 2.38;
      const agvX = isEastStd ? (st.x + 0.46) : (st.x - 0.46);
      const agvZ = st.z + dir * 2.34;
      const opX = wbX;
      const opZ = st.z + dir * 1.92;
      const opYaw = isSouth ? Math.PI : 0;

      const stKey = `${st.unit}|${st.std}`;
      const stRec = {
        ...st, rackZ: zRack, stKey, idx, isSouth, dir, stdSide, specEquip, compactGia, skipBridge,
        stdX, stdZ, stdYaw, oriLongYaw, wbX, wbZ, wbYaw, giaX, giaZ, giaYaw, giaStepX, rearX, rearZ, rearTiers,
        hasAuxRack, auxX, auxZ, agvX, agvZ, opX, opZ, opYaw,
        hasCtu: (st.ctu_cnt || 0) > 0 || (st.ctu_b || 0) > 0,
        hasAgv: (st.agv_cnt || 0) > 0 || (st.agv_b || 0) > 0,
        hasAmm: (st.amm_cnt || 0) > 0 || (st.amm_b || 0) > 0,
      };
      stationByKey[stKey] = stRec;
      stationList3d.push(stRec);
      if (st.st_code !== undefined) stationByCode[st.st_code] = stRec;

      const padMat = new THREE.MeshStandardMaterial({ color: heatColorHex(st.tot_b), roughness: 0.55 });
      const pad = new THREE.Mesh(stdPadGeo, padMat);
      pad.position.set(st.x, 0.075, st.z + dir * 1.24);
      pad.userData.stKey = stKey;
      scene.add(pad);
      stationMeshes3d[stKey] = { mesh: pad, mat: padMat, st: stRec, rackZ: zRack };
      // Full-bay invisible 3D hitbox covering STD pill (0.72) -> STD -> Workbench -> Operator -> Rear/Aux Rack -> K badge (2.42)
      const hitBox = new THREE.Mesh(stationHitGeo, stationHitMat);
      hitBox.position.set(st.x, 0.40, st.z + dir * 1.66);
      hitBox.userData.stKey = stKey;
      scene.add(hitBox);
      stationPickList3d.push(hitBox);

      instStdRack.setAt(idx, stdX, 0.08, stdZ, stdYaw);
      instWorkbench.setAt(idx, wbX, 0.08, wbZ, wbYaw);
      instOperator.setAt(idx, opX, 0.08, opZ, opYaw);
      if (!skipBridge) {
        instGiaOri.setAt(giaIdx++, giaX, 0.08, giaZ, giaYaw, compactGia ? 0.52 : 1.0, 1.0, 1.0);
        const rearSx = compactGia ? 0.54 : 0.96;
        if (rearTiers <= 1) instRear1T.setAt(r1Idx++, rearX, 0.08, rearZ, wbYaw, rearSx, 1.0, 1.0);
        else if (rearTiers === 2) instRear2T.setAt(r2Idx++, rearX, 0.08, rearZ, wbYaw, rearSx, 1.0, 1.0);
        else instRear3T.setAt(r3Idx++, rearX, 0.08, rearZ, wbYaw, rearSx, 1.0, 1.0);
      }
      if (hasAuxRack) {
        instAuxRack.setAt(auxIdx++, auxX, 0.08, auxZ, wbYaw, 1.0, 1.0, 1.0);
      }
      if (stRec.hasAgv) {
        const bay = new THREE.Mesh(agvBayGeo, agvBayMat);
        bay.position.set(agvX, 0.076, agvZ);
        scene.add(bay);
      }
      if (specEquip) {
        addFuserSpecialProp(specEquip, stRec);
      }
    });
    instStdRack.commit(geo.stations.length);
    instWorkbench.commit(geo.stations.length);
    instGiaOri.commit(giaIdx);
    instRear1T.commit(r1Idx);
    instRear2T.commit(r2Idx);
    instRear3T.commit(r3Idx);
    auxRackBaseCount = auxIdx;
    instAuxRack.commit(auxRackBaseCount);
    instOperator.commit(geo.stations.length);

    // Build 72 continuous inter-station KIT roller bridges (18 per line) + 8 overhead KIT pulley gantries (East K10->K11 & West K20->K1)
    for (const k of Object.keys(kitFlowByUnit)) delete kitFlowByUnit[k];
    for (const k of Object.keys(kitGantryByUnit)) delete kitGantryByUnit[k];
    let kitBrIdx = 0, kitStubIdx = 0, kitGanIdx = 0;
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
          const kitZ = a.wbZ - a.dir * 0.209;
          instKitBridge.setAt(kitBrIdx++, midX, 1.328, kitZ, a.wbYaw, span, 1.0, 1.0);
        }
      }
      const bxW = ln.x - 0.32;
      const bxE = ln.x + ln.length + 0.32;
      const zS = ln.z + 1.041;
      const zN = ln.z - 1.041;
      instKitGantry.setAt(kitGanIdx++, bxW, 0.06, ln.z, 0);
      instKitGantry.setAt(kitGanIdx++, bxE, 0.06, ln.z, 0);
      kitGantryByUnit[ln.unit] = { bxW, bxE, lnZ: ln.z, zS, zN };
      // Continuous Placon feeder stub rails linking K1, K10, K11, K20 straight into West/East lifter towers
      const k1 = unitSts[0], k10 = unitSts[9], k11 = unitSts[10], k20 = unitSts[19];
      const addStub = (xA, xB, zR, yawR) => {
        const x0 = Math.min(xA, xB), x1 = Math.max(xA, xB);
        if (x1 - x0 > 0.02) instKitStub.setAt(kitStubIdx++, (x0 + x1) * 0.5, 1.328, zR, yawR, x1 - x0, 1.0, 1.0);
      };
      if (k10) addStub(k10.wbX + 0.45, bxE - 0.24, zS, k10.wbYaw);
      if (k11) addStub(k11.wbX + 0.45, bxE - 0.24, zN, k11.wbYaw);
      if (k20) addStub(bxW + 0.24, k20.wbX - 0.45, zN, k20.wbYaw);
      if (k1) addStub(bxW + 0.24, k1.wbX - 0.45, zS, k1.wbYaw);
    }
    instKitBridge.commit(kitBrIdx);
    instKitStub.commit(kitStubIdx);
    instKitGantry.commit(kitGanIdx);

    poolOriFull = createInstancedAsset(templates3d['oricon_box.glb'], 320, false);
    poolOriRack = createInstancedAsset(buildLiteOriconTemplate3d(), 640, false);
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
    poolGreenTote = createInstancedAsset(buildGreenToteTemplate3d(), 180, false);
    poolCarton = createInstancedAsset(templates3d['non_oricon_carton.glb'], 240, false);
    poolCellcon = createInstancedAsset(templates3d['cellcon_box.glb'], 240, false);
    poolKitTray = createInstancedAsset(buildKitTrayTemplate3d(), 100, false);
    poolKitCradle = createInstancedAsset(buildKitCradleTemplate3d(), 20, false);
    poolKitCw = createInstancedAsset(buildKitCwTemplate3d(), 20, false);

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

    // Track polylines (shared CTU/AGV/AMM + sequential FIFO depot lanes + exact 1-way ACR Express Ring)
    for (const [tk, pts] of Object.entries(geo.tracks)) {
      const isRet = tk.endsWith('_ret');
      const isAcr = tk.startsWith('acr_');
      const isAcrLane = isAcr && tk.includes('_lane_');
      const isCtuDep = tk.startsWith('ctu_depot_');
      const isAgvDep = tk.startsWith('agv_depot_');
      const isDepEn = (isCtuDep || isAgvDep) && tk.endsWith('_en');
      const isDepEx = (isCtuDep || isAgvDep) && tk.endsWith('_ex');
      const verts = pts.map(p => new THREE.Vector3(p[0], (isAcr || isCtuDep || isAgvDep) ? 0.05 : 0.06, p[1]));
      const lg = new THREE.BufferGeometry().setFromPoints(verts);
      const col = isAcr
        ? (isAcrLane ? 0x475569 : 0x0f172a)
        : (isDepEx ? 0x0d9488
          : (isCtuDep ? (isDepEn ? 0x0284c7 : 0x38bdf8)
            : (isAgvDep ? (isDepEn ? 0xd97706 : 0xf59e0b)
              : (isRet ? 0xc2410c : 0x1e293b))));
      const lm = new THREE.LineBasicMaterial({ color: col });
      scene.add(new THREE.Line(lg, lm));
    }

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

    setCameraPreset('overview');
    threeOk = true;
  } catch (err) {
    threeOk = false;
    document.getElementById('webgl-fallback').hidden = false;
    document.getElementById('hud-activity').textContent = tUI().webglErrHud;
  }
}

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
    overview:  { pos: [-8, 96, 114], target: [-8, 0.5, -1] },
    warehouse: { pos: [-66, 45, 34], target: [-78, 0.8, -0.5] },
    upper:     { pos: [58, 20, 4], target: [58, 0.5, -12.5] },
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
  ammIds.forEach((sk, idx) => {
    const col = idx % 3;
    const row = Math.floor(idx / 3);
    const sx = st.wbX - 0.24 + col * 0.24;
    const sy = 1.11 + row * 0.16;
    map[sk.idx] = {
      x: sx, y: sy, z: zT2, yaw: st.wbYaw, tilt: 0,
      dims: [0.22, 0.17, 0.22],
      pool: 'cellcon',
      locVi: `Bàn thao tác T2 · Ô ${idx + 1}`,
      locJa: `作業台2段目・位置${idx + 1}`,
      loc: isJa ? `作業台2段目・位置${idx + 1}` : `Bàn thao tác T2 · Ô ${idx + 1}`,
    };
  });

  const tiers = st.rearTiers || st.rear_tiers || 2;
  const colOffs = st.compactGia ? [0] : [-0.24, 0.24];
  const slots = [];
  slots.push({ x: st.stdX, y: 0.848, z: st.stdZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.42, 0.34, 0.56], locVi: 'Giá STD tầng trên', locJa: 'STD棚 上段' });
  if (!st.skipBridge) {
    slots.push({ x: st.giaX, y: 0.848, z: st.giaZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.42, 0.34, 0.56], locVi: 'Giá chữ L (tầng trên)', locJa: '中間L字棚（上段）' });
    if (!st.compactGia) {
      slots.push({ x: st.giaStepX, y: 0.404, z: st.giaZ, yaw: st.oriLongYaw, tilt: 0, dims: [0.42, 0.34, 0.56], locVi: 'Giá chữ L (bậc dưới)', locJa: '中間L字棚（下段）' });
    }
    colOffs.forEach((ox, ci) => {
      slots.push({ x: st.rearX + ox, y: 0.82, z: st.rearZ, yaw: st.wbYaw, tilt: 0, dims: [0.46, 0.34, 0.40], locVi: `Giá sau T2${colOffs.length > 1 ? (ci === 0 ? ' (trái)' : ' (phải)') : ''}`, locJa: `後方棚 2段目${colOffs.length > 1 ? (ci === 0 ? '(左)' : '(右)') : ''}` });
    });
    if (st.hasAgv) {
      slots.push({ x: st.wbX - 0.18, y: 0.28, z: st.wbZ, yaw: st.wbYaw, tilt: 0, dims: [0.46, 0.32, 0.40], locVi: 'Gầm bàn thao tác', locJa: '作業台下段', preferAgv: true });
    }
    if (tiers >= 2) {
      colOffs.forEach((ox, ci) => {
        slots.push({ x: st.rearX + ox, y: 0.36, z: st.rearZ, yaw: st.wbYaw, tilt: 0, dims: [0.46, 0.34, 0.40], locVi: `Giá sau T1${colOffs.length > 1 ? (ci === 0 ? ' (trái)' : ' (phải)') : ''}`, locJa: `後方棚 1段目${colOffs.length > 1 ? (ci === 0 ? '(左)' : '(右)') : ''}` });
      });
    }
    if (tiers >= 3) {
      colOffs.forEach((ox, ci) => {
        slots.push({ x: st.rearX + ox, y: 1.28, z: st.rearZ, yaw: st.wbYaw, tilt: -0.18, dims: [0.46, 0.34, 0.40], locVi: `Giá sau T3 nghiêng${colOffs.length > 1 ? (ci === 0 ? ' (trái)' : ' (phải)') : ''}`, locJa: `後方棚 3段目傾斜${colOffs.length > 1 ? (ci === 0 ? '(左)' : '(右)') : ''}` });
      });
    }
    if (st.hasAuxRack) {
      [0.82, 0.36, 1.15].forEach((ay, ai) => {
        slots.push({ x: st.auxX, y: ay, z: st.auxZ, yaw: st.wbYaw, tilt: 0, dims: [0.46, 0.34, 0.40], locVi: `Giá phụ sau · T${ai + 1}`, locJa: `補助棚・${ai + 1}段目` });
      });
    }
  } else if (st.hasAgv) {
    slots.push({ x: st.wbX - 0.18, y: 0.28, z: st.wbZ, yaw: st.wbYaw, tilt: 0, dims: [0.46, 0.32, 0.40], locVi: 'Gầm bàn thao tác', locJa: '作業台下段', preferAgv: true });
  }

  boxIds.forEach((sk, idx) => {
    const sl = slots[idx % slots.length];
    const extraStack = Math.floor(idx / slots.length);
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

function update3D(evalMap, invSnap) {
  if (!threeOk) return;
  const sc = DES_TRACES.scenarios[currentKey];
  if (!sc) return;
  const filtering = !cleanViewMode && selectedStates.size > 0;
  const pulse = 0.5 + 0.5 * Math.sin(performance.now() * 0.008);

  // Dynamic 80 STD floor status mats (clean slim highlight beneath STD + Workbench)
  for (const [stKey, rec] of Object.entries(stationMeshes3d)) {
    rec.mesh.visible = !cleanViewMode;
    if (cleanViewMode) continue;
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
      selectedStationHighlight3d.position.set(selSt.x, 0.088, selSt.z + selSt.dir * 1.66);
      if (selectedStationHighlight3d.children[0] && selectedStationHighlight3d.children[0].material) {
        selectedStationHighlight3d.children[0].material.opacity = 0.11 + 0.08 * pulse;
      }
    } else {
      selectedStationHighlight3d.visible = false;
    }
  }

  // Live Warehouse Conveyors + 80 Station Dynamic Boxes + 80 Animated Operators + Live ACR/CTU/AGV/AMM Swaps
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
    const tDs = simTime * 10;

    // 0) Detect active CTU perpendicular Point-1 (Cửa xuất CTU) pickup before drawing conveyor boxes
    const smooth01 = u => { const c = Math.max(0, Math.min(1, u)); return c * c * (3 - 2 * c); };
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
          const uS = smooth01((f - 0.22) / 0.58);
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
        activeAcrXferByVehId[v.id] = { effYaw: Math.PI * (1 - smooth01(f)), liftY: 1.18, forkX: 0, hideOnboard: false };
        continue;
      }
      if (noteS === 'Turn 180° S→N') {
        activeAcrXferByVehId[v.id] = { effYaw: Math.PI * smooth01(f), liftY: 1.18, forkX: 0, hideOnboard: false };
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
          const uS = smooth01((f - 0.18) / 0.64);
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
          ? (1.18 + (yTier - 1.18) * smooth01(f / 0.22))
          : (f <= 0.78 ? yTier : (yTier + (1.18 - yTier) * smooth01((f - 0.78) / 0.22)));
        const reach = (f > 0.22 && f < 0.78) ? Math.sin(((f - 0.22) / 0.56) * Math.PI) : 0;
        const lx = Math.cos(bayYaw), lz = -Math.sin(bayYaw);
        let hideOnboard = false;
        if (f > 0.26 && f < 0.74) {
          const uS = smooth01((f - 0.26) / 0.48);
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
          // Upper tier: FULL Oricon slides straight along fork axis CTU -> STD simultaneously
          poolOriFull.push(
            bayX + (stRec.stdX - bayX) * pFull,
            0.80 + (0.85 - 0.80) * pFull,
            bayZ + (stRec.stdZ - bayZ) * pFull,
            vEv.yaw
          );
          // Lower tier: EMPTY Oricon slides straight STD -> CTU simultaneously in opposite direction
          poolOriEmpty.push(
            stRec.stdX + (bayX - stRec.stdX) * pEmpty,
            0.40 + (0.31 - 0.40) * pEmpty,
            stRec.stdZ + (bayZ - stRec.stdZ) * pEmpty,
            vEv.yaw
          );
        } else if (kind === 1) {
          // Detail layout: AGV supplies non-Oricon onto STD upper deck (ORI+非ORI); falls back to under-workbench right lane if CTU is swapping STD
          const useUnderTbl = Boolean(activeVehSwapSt[sw[3]] && activeVehSwapSt[sw[3]].has(0));
          const tx = useUnderTbl ? (stRec.wbX - 0.18) : stRec.stdX;
          const ty = useUnderTbl ? 0.28 : 0.85;
          const tz = useUnderTbl ? stRec.wbZ : stRec.stdZ;
          poolAgvBlue.push(vEv.x + (tx - vEv.x) * frac, 0.78 + (ty - 0.78) * frac, vEv.z + (tz - vEv.z) * frac, useUnderTbl ? stRec.wbYaw : stRec.oriLongYaw);
        } else if (kind === 2) {
          const fx = stRec.wbX + 0.18;
          poolCarton.push(fx + (vEv.x - fx) * frac, 0.28 + (0.48 - 0.28) * frac, stRec.wbZ + (vEv.z - stRec.wbZ) * frac, stRec.wbYaw);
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

    // 4) Render all 80 stations' TRUE dynamic boxes (ORI + 非ORI on STD upper deck, flush 空ORI under STD, 1..3-tier sloped rear rack & aux rack)
    const activeRackPolicy = (sc && sc.rack_policy) || 'flexible';
    const showAuxBoxes = activeRackPolicy === 'flexible';
    const phaseAnim = simTime * 0.45;
    for (let i = 0; i < stationList3d.length; i++) {
      const st = stationList3d[i];
      const info = invSnap ? invSnap.stationStatus[st.stKey] : null;
      const stStatus = info ? info.status : 0;
      const ctuB = info ? info.ctuBoxes : 0;
      const agvB = info ? info.agvBoxes : 0;
      const ammB = info ? info.ammBoxes : 0;
      const scCode = st.st_code !== undefined ? st.st_code : i;
      const vAct = activeVehSwapSt[scCode];
      const opAct = activeOpTurn[scCode];
      const emp = evalStationEmptyFlags(currentVisIdx, scCode, tDs);

      let opYaw = st.opYaw;
      let opX = st.opX, opZ = st.opZ;
      if (opAct && opAct.mode === 0) {
        const sideSign = st.stdSide === 'E' ? -1 : 1;
        const turnSign = (st.isSouth ? 1 : -1) * sideSign;
        const turnAmt = Math.sin(opAct.frac * Math.PI);
        opYaw += turnSign * 0.72 * turnAmt;
        opX -= sideSign * 0.16 * turnAmt;
        opZ -= st.dir * 0.12 * turnAmt;
        if (opAct.frac < 0.5) {
          // Flat flush longitudinal slide of 空ORI straight from L-rack lower black deck (324 mm) through under STD (312 mm) — zero step!
          const p = opAct.frac * 2;
          poolOriEmpty.push(
            st.giaX + (st.stdX - st.giaX) * p,
            0.404 - 0.012 * p,
            st.giaZ + (st.stdZ - st.giaZ) * p,
            st.oriLongYaw
          );
        } else if (ctuB >= 1) {
          // Flat flush longitudinal slide of full box from STD upper deck (768 mm) onto L-rack upper lane (768 mm)
          const p = (opAct.frac - 0.5) * 2;
          poolOriFull.push(
            st.stdX + (st.giaX - st.stdX) * p,
            0.848,
            st.stdZ + (st.giaZ - st.stdZ) * p,
            st.oriLongYaw
          );
        }
      } else if (stStatus !== 2) {
        opYaw += Math.sin(phaseAnim + i * 0.7) * 0.07;
      }
      instOperator.setAt(i, opX, 0.08, opZ, opYaw);

      let ctuRem = Math.max(0, Math.round(ctuB));
      let agvRem = Math.max(0, Math.round(agvB));
      const hideStdTop = Boolean((vAct && (vAct.has(0) || vAct.has(1))) || (opAct && opAct.mode === 0 && opAct.frac >= 0.5));
      const hideStdBot = Boolean((vAct && vAct.has(0)) || (opAct && opAct.mode === 0 && opAct.frac < 0.5));

      // A) STD Upper Deck (y = 0.848 m): LONGITUDINAL ORI + 非ORI (CTU + AGV, short 366 mm face toward aisle — Photo 2!)
      if (!hideStdTop) {
        const showAgvOnStd = st.hasAgv && agvRem >= 1 && (!st.hasCtu || ctuRem === 0 || (st.agv_b > st.ctu_b && (i % 2 === 1)));
        if (showAgvOnStd) {
          poolAgvBlue.push(st.stdX, 0.848, st.stdZ, st.oriLongYaw, 0.96, 0.94, 0.94);
          agvRem -= 1;
        } else if (st.hasCtu && ctuRem >= 1) {
          poolOriFull.push(st.stdX, 0.848, st.stdZ, st.oriLongYaw, 0.96, 0.94, 0.96);
          ctuRem -= 1;
        } else if (st.hasAgv && agvRem >= 1) {
          poolAgvBlue.push(st.stdX, 0.848, st.stdZ, st.oriLongYaw, 0.96, 0.94, 0.94);
          agvRem -= 1;
        }
      }
      // B) STD Lower Deck (y = 0.398 m): flat unobstructed LONGITUDINAL 空ORI return lane -> CTU
      if (st.hasCtu && (emp.ctuEmp || (info && info.ctuOrd > 0 && ctuB > 0)) && !hideStdBot) {
        poolOriEmpty.push(st.stdX, 0.398, st.stdZ, st.oriLongYaw, 0.96, 0.94, 0.96);
      }

      // C) L-Shaped / Stepped Middle Rack (hình bậc thang — Photo 3):
      //    C1) Tall upper lane (y = 0.848 m, flush behind STD): longitudinal full ORI/非ORI
      //    C2) Lower L-step terrace (y = 0.404 m, beside upper lane): +1 extra longitudinal box!
      if (!st.skipBridge) {
        if (ctuRem >= 1) {
          poolOriFull.push(st.giaX, 0.848, st.giaZ, st.oriLongYaw, st.compactGia ? 0.82 : 0.94, 0.94, st.compactGia ? 0.78 : 0.94);
          ctuRem -= 1;
        } else if (agvRem >= 1) {
          poolAgvBlue.push(st.giaX, 0.848, st.giaZ, st.oriLongYaw, st.compactGia ? 0.82 : 0.94, 0.94, st.compactGia ? 0.78 : 0.94);
          agvRem -= 1;
        }
        if (!st.compactGia) {
          if (ctuRem >= 1) {
            poolOriRack.push(st.giaStepX, 0.404, st.giaZ, st.oriLongYaw, 0.92, 0.92, 0.92);
            ctuRem -= 1;
          } else if (agvRem >= 1) {
            poolAgvBlue.push(st.giaStepX, 0.404, st.giaZ, st.oriLongYaw, 0.90, 0.90, 0.90);
            agvRem -= 1;
          }
        }

        // D) Rear Multi-Tier Rack (1T / 2T / 3T sloped 12 deg toward operator, exact 矢視図A profile!)
        const colOffsets = st.compactGia ? [0] : [-0.24, 0.24];
        const rearSx = st.compactGia ? 0.78 : 0.82;
        const tiers = st.rearTiers || 2;
        // Tier 1 (bottom y = 0.36 m, flat): dark-green crate on 2T matte-black rack (Photo 5/6) or blue 非ORI on 3T open pipes
        if (tiers >= 2) {
          for (let ci = 0; ci < colOffsets.length; ci++) {
            const bx = st.rearX + colOffsets[ci];
            if (agvRem >= 1) {
              if (tiers === 2 && ci === 0) poolGreenTote.push(bx, 0.36, st.rearZ, st.wbYaw, rearSx, 0.90, 0.88);
              else poolAgvBlue.push(bx, 0.36, st.rearZ, st.wbYaw, rearSx, 0.88, 0.86);
              agvRem -= 1;
            } else if (ctuRem >= 3) {
              poolOriRack.push(bx, 0.36, st.rearZ, st.wbYaw, rearSx, 0.86, 0.84);
              ctuRem -= 1;
            }
          }
        }
        // Tier 2 (middle y = 0.82 m, flat): active picking ORI & 非ORI boxes
        for (let ci = 0; ci < colOffsets.length; ci++) {
          const bx = st.rearX + colOffsets[ci];
          if (ctuRem >= 1) {
            poolOriRack.push(bx, 0.82, st.rearZ, st.wbYaw, rearSx, 0.86, 0.84);
            ctuRem -= 1;
          } else if (agvRem >= 1) {
            poolAgvBlue.push(bx, 0.82, st.rearZ, st.wbYaw, rearSx, 0.88, 0.86);
            agvRem -= 1;
          }
        }
        // Tier 3 (top y = 1.28 m, tilted -10 deg toward operator local -Z, matching Photos 1, 2, 5, 7!)
        if (tiers >= 3) {
          for (let ci = 0; ci < colOffsets.length; ci++) {
            const bx = st.rearX + colOffsets[ci];
            if (ctuRem >= 1) {
              poolOriRack.pushTilt(bx, 1.28, st.rearZ, st.wbYaw, -0.18, rearSx, 0.86, 0.84);
              ctuRem -= 1;
            } else if (agvRem >= 1) {
              poolAgvBlue.pushTilt(bx, 1.28, st.rearZ, st.wbYaw, -0.18, rearSx, 0.88, 0.86);
              agvRem -= 1;
            }
          }
        }
      }

      // E) Under-Workbench 3-Tier (Photos 3, 6: dark-green crate & blue 非ORI supply/empty return under green table)
      if (st.hasAgv) {
        if (agvRem >= 1 && !(vAct && vAct.has(1))) {
          if (i % 2 === 0) poolGreenTote.push(st.wbX - 0.18, 0.28, st.wbZ, st.wbYaw, 0.88, 0.90, 0.88);
          else poolAgvBlue.push(st.wbX - 0.18, 0.28, st.wbZ, st.wbYaw, 0.86, 0.86, 0.86);
          agvRem -= 1;
        }
        if ((emp.agvEmp || (info && info.agvOrd > 0 && agvB > 0)) && !(vAct && vAct.has(2))) {
          poolCarton.push(st.wbX + 0.18, 0.28, st.wbZ, st.wbYaw, 0.84, 0.76, 0.84);
        }
      }

      // F) Auxiliary Rear Reserve Rack (visible only in 'flexible' mode for the 12 heavy / 11-item stations needing 5..10 boxes)
      if (st.hasAuxRack && showAuxBoxes && (ctuRem > 0 || agvRem > 0)) {
        const auxSlots = [
          [st.auxX, 0.36],
          [st.auxX, 0.82],
          [st.auxX, 1.15],
        ];
        for (let ai = 0; ai < auxSlots.length; ai++) {
          const [ax, ay] = auxSlots[ai];
          if (ctuRem >= 1) {
            poolOriRack.push(ax, ay, st.auxZ, st.wbYaw, 0.86, 0.84, 0.82);
            ctuRem -= 1;
          } else if (agvRem >= 1) {
            poolAgvBlue.push(ax, ay, st.auxZ, st.wbYaw, 0.86, 0.84, 0.82);
            agvRem -= 1;
          }
        }
      }

      if (st.hasAmm) {
        const nCell = Math.min(3, ammB);
        const zT2 = st.wbZ - st.dir * 0.15;
        for (let ci = 0; ci < nCell; ci++) {
          poolCellcon.push(st.wbX - 0.24 + ci * 0.24, 1.11, zT2, st.wbYaw);
        }
        if ((emp.ammEmp || (info && info.ammOrd > 0 && ammB > 0)) && !(vAct && vAct.has(3))) {
          poolCellcon.push(st.wbX - 0.16, 0.85, st.wbZ - st.dir * 0.18, st.wbYaw, 0.92, 0.72, 0.92);
        }
      }
    }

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
            if (sl.tilt) poolOriRack.pushTilt(sl.x, sl.y, sl.z, sl.yaw, sl.tilt, 0.88, 0.88, 0.88);
            else poolOriFull.push(sl.x, sl.y, sl.z, sl.yaw, 0.92, 0.92, 0.92);
          } else {
            if (sl.tilt) poolAgvBlue.pushTilt(sl.x, sl.y, sl.z, sl.yaw, sl.tilt, 0.88, 0.88, 0.88);
            else poolAgvBlue.push(sl.x, sl.y, sl.z, sl.yaw, 0.92, 0.92, 0.92);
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
    // 5) Animate 80 black compartmented KIT trays + 8 overhead pulley gantries (16 cradles + 16 counterweights):
    //    - K1->K9 & K11->K19: smooth glide along Tier-3 Placon roller bridges
    //    - K10->K11 (East) & K20->K1 (West): 5-phase overhead pulley lift UP -> roll OVER corridor (2.32 m) -> lower DOWN!
    const taktKit = (sc && sc.takt_s) || 115.0;
    const shSpanKit = (sc && sc.shift_s) || 27370.0;
    const phaseKit = (simTime % shSpanKit) % taktKit;
    const kitSlideDur = 12.0; // smooth 12-second transfer & overhead pulley cycle at end of each 115 s Takt
    const rawU = phaseKit >= (taktKit - kitSlideDur) ? Math.max(0, Math.min(1, (phaseKit - (taktKit - kitSlideDur)) / kitSlideDur)) : 0;
    const resetU = phaseKit < 4.0 ? smooth01(phaseKit / 4.0) : 1.0;
    const easeKit = rawU > 0 ? smooth01(rawU) : 0;
    const kitYLow = 1.348;
    const kitYTop = 2.382;
    const cradleYLow = 1.318;
    const cradleYTop = 2.352;
    const kitPitch = 0.244; // +14 deg tilted toward operator on workbench Tier 3
    const subEase = (a, b, u) => smooth01((u - a) / (b - a));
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
    for (const [uName, kList] of Object.entries(kitFlowByUnit)) {
      let unitHalted = false;
      if (invSnap) {
        for (let k = 0; k < kList.length; k++) {
          const stInfo = invSnap.stationStatus[kList[k].stKey];
          if (stInfo && stInfo.status === 2) { unitHalted = true; break; }
        }
      }
      const uProg = unitHalted ? 0 : easeKit;
      const uLin = unitHalted ? 0 : rawU;
      const gInfo = kitGantryByUnit[uName];
      // Animate both East (K10 South -> K11 North) and West (K20 North -> K1 South) pulley cradles + counterweights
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
        // East gantry (bxE): South = sender (K10), North = receiver (K11)
        poolKitCradle.push(gInfo.bxE, ySend, gInfo.zS, 0);
        poolKitCw.push(gInfo.bxE, cwY(ySend), gInfo.lnZ + 1.29, 0);
        poolKitCradle.push(gInfo.bxE, yRecv, gInfo.zN, 0);
        poolKitCw.push(gInfo.bxE, cwY(yRecv), gInfo.lnZ - 1.29, 0);
        // West gantry (bxW): North = sender (K20), South = receiver (K1)
        poolKitCradle.push(gInfo.bxW, ySend, gInfo.zN, 0);
        poolKitCw.push(gInfo.bxW, cwY(ySend), gInfo.lnZ - 1.29, 0);
        poolKitCradle.push(gInfo.bxW, yRecv, gInfo.zS, 0);
        poolKitCw.push(gInfo.bxW, cwY(yRecv), gInfo.lnZ + 1.29, 0);
      }
      for (let k = 0; k < kList.length; k++) {
        const cur = kList[k];
        const curZ = cur.wbZ - cur.dir * 0.209;
        if (uProg <= 0) {
          poolKitTray.pushTilt(cur.wbX, kitYLow, curZ, cur.wbYaw, kitPitch);
        } else if (k === 9 && kList[10] && gInfo) {
          // East pulley gantry turnaround: K10 (South) -> Lift UP -> Overhead Bridge -> Lower DOWN -> K11 (North)
          const nxt = kList[10];
          pushOverheadKit(cur.wbX, curZ, cur.wbYaw, nxt.wbX, nxt.wbZ - nxt.dir * 0.209, nxt.wbYaw, gInfo.bxE, uLin);
        } else if (k === kList.length - 1 && kList[0] && gInfo) {
          // West pulley gantry return: K20 (North) -> Lift UP -> Overhead Bridge -> Lower DOWN -> K1 (South)
          const nxt = kList[0];
          pushOverheadKit(cur.wbX, curZ, cur.wbYaw, nxt.wbX, nxt.wbZ - nxt.dir * 0.209, nxt.wbYaw, gInfo.bxW, uLin);
        } else {
          // Smooth horizontal glide along the continuous Tier-3 roller bridge K_i -> K_{i+1}
          const nxt = kList[k + 1];
          const kx = cur.wbX + (nxt.wbX - cur.wbX) * uProg;
          poolKitTray.pushTilt(kx, kitYLow, curZ, cur.wbYaw, kitPitch);
        }
      }
    }

    instOperator.commit(stationList3d.length);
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
  }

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
        const ext = sideSign * 0.56 * ctuSwap.reach;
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
    const [lx, ly] = worldTo2d(ln.x, ln.z - ln.width / 2, cw, ch);
    const lw = ln.length * s, lh = ln.width * s;
    c.fillStyle = '#f8fafc';
    c.strokeStyle = '#dc2626';
    c.lineWidth = 1.3;
    c.fillRect(lx, ly, lw, lh);
    c.strokeRect(lx, ly, lw, lh);
    const [, ay] = worldTo2d(ln.x, ln.z - 0.85, cw, ch);
    c.fillStyle = 'rgba(148,163,184,0.28)';
    c.fillRect(lx + 0.5, ay, lw - 1.0, 1.70 * s);
    // 2 Green U-line end bridges (West & East) + 2 finished-goods carts at Northwest K20
    const brW = Math.max(2.0, s * 0.35);
    c.fillStyle = '#4ade80';
    c.fillRect(lx + 0.5, ly + lh * 0.18, brW, lh * 0.64);
    c.fillRect(lx + lw - brW - 0.5, ly + lh * 0.18, brW, lh * 0.64);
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
  for (const [tk, pts] of Object.entries(geo.tracks)) {
    const isRet = tk.endsWith('_ret');
    const isAcr = tk.startsWith('acr_');
    const isAcrLane = isAcr && tk.includes('_lane_');
    const isCtuDep = tk.startsWith('ctu_depot_');
    const isAgvDep = tk.startsWith('agv_depot_');
    const isDepEn = (isCtuDep || isAgvDep) && tk.endsWith('_en');
    const isDepEx = (isCtuDep || isAgvDep) && tk.endsWith('_ex');
    c.strokeStyle = isAcr
      ? (isAcrLane ? 'rgba(30,41,59,0.52)' : 'rgba(15,23,42,0.82)')
      : (isDepEx ? 'rgba(13,148,136,0.90)'
        : (isCtuDep ? (isDepEn ? 'rgba(2,132,199,0.90)' : 'rgba(2,132,199,0.44)')
          : (isAgvDep ? (isDepEn ? 'rgba(217,119,6,0.90)' : 'rgba(217,119,6,0.46)')
            : (isRet ? 'rgba(194,65,12,0.68)' : 'rgba(15,23,42,0.72)'))));
    c.lineWidth = isAcr ? (isAcrLane ? 0.95 : 1.25) : ((isDepEn || isDepEx) ? 1.8 : ((isCtuDep || isAgvDep) ? 0.95 : (isRet ? 1.4 : 1.5)));
    c.beginPath();
    pts.forEach((p, idx) => {
      const [px, py] = worldTo2d(p[0], p[1], cw, ch);
      if (idx === 0) c.moveTo(px, py); else c.lineTo(px, py);
    });
    c.stroke();
  }
  // 2D directional arrows on 10-lane Total layout.2 ACR grid, CTU/AGV FIFO depots, 4-line corridors (->), & AMM loop
  for (const [ax, az, ang, col] of [
    [-65.80, -11.5, Math.PI, '#1e293b'], [-67.70, -11.5, 0, '#1e293b'], [-81.0, -0.95, -Math.PI * 0.5, '#1e293b'], [-91.60, -11.5, 0, '#1e293b'], [-81.0, -21.45, Math.PI * 0.5, '#1e293b'],
    [-65.80, 11.5, Math.PI, '#1e293b'], [-67.70, 11.5, 0, '#1e293b'], [-81.0, 21.45, -Math.PI * 0.5, '#1e293b'], [-91.60, 11.5, 0, '#1e293b'], [-81.0, 0.95, Math.PI * 0.5, '#1e293b'],
    [-36.75, 12.7, Math.PI, '#0284c7'], [-41.15, 6.4, -Math.PI * 0.5, '#0284c7'], [-41.15, 13.6, -Math.PI * 0.5, '#0284c7'], [-45.55, 12.7, 0, '#0d9488'],
    [-19.00, -12.75, 0, '#d97706'], [-13.50, -8.0, Math.PI * 0.5, '#d97706'], [-13.50, -13.7, Math.PI * 0.5, '#d97706'], [-8.00, -12.75, Math.PI, '#0d9488'],
    [-49.50, 11.2, Math.PI, '#c2410c'], [-51.60, 20.4, -Math.PI * 0.5, '#16a34a'], [-55.50, 8.8, 0, '#16a34a'],
    [47.75, -12.5, Math.PI * 0.5, '#1d4ed8'], [68.75, -12.5, Math.PI * 0.5, '#1d4ed8'],
    [47.75, -5.5, Math.PI * 0.5, '#1d4ed8'], [68.75, -5.5, Math.PI * 0.5, '#1d4ed8'],
    [54.0, 1.5, -Math.PI * 0.5, '#c2410c'],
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

  // 80 STD rack status boxes along inner North/South edges (Live Inventory OR Load Heatmap)
  hitStations2d = [];
  const pulse2d = 0.5 + 0.5 * Math.sin(performance.now() * 0.008);
  for (const st of geo.stations) {
    const rz = st.rack_z !== undefined ? st.rack_z : st.z;
    const [px, py] = worldTo2d(st.x, rz, cw, ch);
    const stKey = `${st.unit}|${st.std}`;
    const isSel = stKey === selectedStationKey;
    const bw = Math.max(4.5, s * 1.38);
    const bh = Math.max(3.5, s * 0.72);
    let col = cleanViewMode
      ? '#64748b'
      : (st.tot_b >= 50 ? '#dc2626' : st.tot_b >= 25 ? '#f97316' : st.tot_b >= 10 ? '#eab308' : '#22c55e');
    let stCode = 0;
    if (!cleanViewMode && stdColorMode === 'inv' && invSnap) {
      const info = invSnap.stationStatus[stKey];
      stCode = info ? info.status : 0;
      col = invStatusColorCss(stCode);
    }
    ctx2d.fillStyle = col;
    ctx2d.fillRect(px - bw / 2, py - bh / 2, bw, bh);
    if (!cleanViewMode && stdColorMode === 'inv' && (stCode === 1 || stCode === 2 || stCode === 3)) {
      ctx2d.save();
      ctx2d.strokeStyle = stCode === 2 ? '#dc2626' : stCode === 3 ? '#059669' : '#d97706';
      ctx2d.lineWidth = stCode === 2 ? 2.2 : 1.5;
      ctx2d.globalAlpha = 0.45 + 0.55 * pulse2d;
      ctx2d.strokeRect(px - bw / 2 - 1.5, py - bh / 2 - 1.5, bw + 3, bh + 3);
      ctx2d.restore();
    }
    if (!cleanViewMode && isSel) {
      ctx2d.strokeStyle = '#0f172a';
      ctx2d.lineWidth = 2.0;
      ctx2d.strokeRect(px - bw / 2 - 2, py - bh / 2 - 2, bw + 4, bh + 4);
    }
    const dir2d = st.std_num <= 10 ? 1 : -1;
    const [hpx, hpy] = worldTo2d(st.x, st.z + dir2d * 1.56, cw, ch);
    hitStations2d.push({ stKey, px: hpx, py: hpy, bw: Math.max(11, s * 1.94), bh: Math.max(12, s * 2.02) });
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
const GANTT_TOP_H = 20;
let ganttVehicles = [];
let ganttDragging = false;
let ganttDirty = true;
let ganttLayout = { wrapW: 320, totalH: 100, plotW: 240, shStart: 0, shSpan: 27370, dpr: 1 };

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
  const wrapW = Math.max(320, document.getElementById('gantt-scroll').clientWidth);
  const totalH = GANTT_TOP_H + Math.max(1, ganttVehicles.length) * GANTT_ROW_H + 6;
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
  ganttLayout = { wrapW, totalH, plotW, shStart, shSpan, dpr };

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

  // Vehicle rows — zero save()/restore() in segment loop, strictly sliced to active shift
  const filtering = selectedStates.size > 0;
  const idleAlpha = filtering && !selectedStates.has(5) ? 0.28 : 1.0;
  const scaleX = plotW / shSpan;
  ctxGanttBg.font = '600 9.5px ui-monospace, Consolas, monospace';
  ctxGanttBg.textAlign = 'left';

  for (let i = 0; i < ganttVehicles.length; i++) {
    const v = ganttVehicles[i];
    const y = GANTT_TOP_H + i * GANTT_ROW_H;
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
  const rowIdx = Math.floor((e.clientY - r.top - GANTT_TOP_H) / GANTT_ROW_H);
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
  const rowIdx = Math.floor((e.clientY - r.top - GANTT_TOP_H) / GANTT_ROW_H);
  const plotW = Math.max(1, r.width - GANTT_LABEL_W - 10);
  const xIn = e.clientX - r.left - GANTT_LABEL_W;
  if (rowIdx < 0 || rowIdx >= ganttVehicles.length || xIn < 0 || xIn > plotW) {
    tipEl.hidden = true;
    return;
  }
  const v = ganttVehicles[rowIdx];
  const tHover = shStart + (xIn / plotW) * shSpan;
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
    const lineShort = [['FUSER', 'F'], ['CONVEYING ASSY', 'C'], ['DLP', 'D'], ['IMAGE', 'I']];
    const linesStr = lineShort.map(([u, tag]) => `${tag} ${((lr[u] || 0) / 60).toFixed(0)}m`).join(' / ');
    const missStr = lineShort.map(([u, tag]) => `${tag} ${mm[u] || 0}`).join(' / ');
    stBox.className = 'startup-box' + ((mode === 'zero' || rPol === 'rigid_3_2' || pMode === 'box_place_1box') ? ' is-crit' : '');
    stBox.innerHTML = `<strong>${escapeHtml(ui.startupTitle(mode, rPol, pMode))}</strong><div>${escapeHtml(ui.startupReady((stInfo.all_lines_ready_s || 0) / 60, linesStr))}</div><div class="startup-meta">${escapeHtml(ui.startupMissed(missStr, stInfo.day1_stops || 0, stInfo.day2to5_stops || 0, stInfo.short_skus_cnt || 0))}</div>`;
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
    const tiers = stMeta.rearTiers || stMeta.rear_tiers || 2;
    const activePol = (sc && sc.rack_policy) || 'flexible';
    const auxActive = Boolean(stMeta.hasAuxRack || stMeta.aux_rack) && activePol === 'flexible';
    const rearLbl = isJa
      ? `後方棚：${tiers}段${tiers === 3 ? '（上段傾斜）' : ''}${auxActive ? '＋補助棚' : ''}`
      : `Giá sau: ${tiers} tầng${tiers === 3 ? ' (tầng 3 nghiêng)' : ''}${auxActive ? ' + giá phụ' : ''}`;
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
    const tiers = stMeta.rearTiers || stMeta.rear_tiers || 2;
    const activePol = sc.rack_policy || 'flexible';
    const auxActive = Boolean(stMeta.hasAuxRack || stMeta.aux_rack) && activePol === 'flexible';
    const rearLbl = isJa
      ? `後方棚: ${tiers}段${auxActive ? '＋補助棚' : ''}`
      : `Giá sau: ${tiers} tầng${auxActive ? ' + giá phụ' : ''}`;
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

  function resolveScenarioFormulaParams(scObj, scKey) {
    const fcObj = (scObj && scObj.fleet_counts) || {};
    const out = {
      nAcr: Number(fcObj.ACR || 14),
      ctuAvail: 0.95,
      convS: 194,
      ammMaxBatch: 5,
      agvBatchWinS: 300,
    };
    if (scObj && scObj.formula_params) {
      const fp = scObj.formula_params;
      if (fp.ctu_avail !== undefined) out.ctuAvail = Number(fp.ctu_avail);
      if (fp.conv_s !== undefined) out.convS = Number(fp.conv_s);
      if (fp.amm_max_batch !== undefined) out.ammMaxBatch = Number(fp.amm_max_batch);
      if (fp.agv_batch_win_s !== undefined) out.agvBatchWinS = Number(fp.agv_batch_win_s);
      return out;
    }
    if (scKey && VIRTUAL_SCENARIO_CFGS[scKey]) {
      const vc = VIRTUAL_SCENARIO_CFGS[scKey];
      out.nAcr = Number(vc.n_acr || out.nAcr);
      out.ctuAvail = Number(vc.ctu_avail ?? out.ctuAvail);
      out.convS = Number(vc.conv_s ?? out.convS);
      out.ammMaxBatch = Number(vc.amm_max_batch ?? out.ammMaxBatch);
      return out;
    }
    const pkgs = (DES_REPORT && DES_REPORT.packages) || [];
    const matchedPkg = pkgs.find(p => p.key === scKey) ||
      ((scKey === '4line_rec_init0' || scKey === '4line_rec_init1') ? pkgs.find(p => p.key === '4line_recommended') : null);
    if (matchedPkg && matchedPkg.params) {
      const mp = matchedPkg.params;
      if (mp.ctu_availability !== undefined) out.ctuAvail = Number(mp.ctu_availability);
      if (mp.conv_total_s !== undefined) out.convS = Number(mp.conv_total_s);
      if (mp.amm_max_batch !== undefined) out.ammMaxBatch = Number(mp.amm_max_batch);
      if (mp.agv_batch_window_s !== undefined) out.agvBatchWinS = Number(mp.agv_batch_window_s);
    }
    return out;
  }

  function buildPartFormulaBoxHtml(scObj, sk, ev, isJaLang) {
    const pModeForm = (scObj && scObj.pull_trigger_mode) || 'box_place';
    const rPol = (scObj && scObj.rack_policy) || 'flexible';
    const taktS = (scObj && scObj.takt_s) || 115;
    const fp = resolveScenarioFormulaParams(scObj, currentKey);
    const sm = (DES_TRACES && DES_TRACES.sku_sim && DES_TRACES.sku_sim[sk.idx]) || null;
    const goMRaw = sm ? Number(sm[0]) : 120;
    const goM = sk.mode === 'AGV' ? Math.max(40, goMRaw) : goMRaw;
    const goS = goM * 2.4;
    const errPct = Math.round(Math.max(0, 1 - fp.ctuAvail) * 100);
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

    let step1Eq = '';
    let step2Eq = '';
    let targetLtS = 0;
    let ropRaw = ropAct;
    const isLegacy = pModeForm === 'legacy_piece';

    if (sk.mode === 'CTU') {
      const baseLt = 340 + fp.convS + 13 + goS + 13;
      step1Eq = isJaLang
        ? `ACR 340s + コンベア ${fp.convS}s + CTU交換 26s + 往路 ${fmtD(goM)}÷25m/分(${fmtS(goS)}) = ${fmtS(baseLt)}`
        : `ACR 340s + Băng tải ${fp.convS}s + CTU đổi thùng 26s + Đi ${fmtD(goM)}÷25m/ph(${fmtS(goS)}) = ${fmtS(baseLt)}`;
      if (isLegacy) {
        const availPad = fp.ctuAvail < 0.999 ? 450 : 0;
        targetLtS = baseLt + 680 + 450 + availPad;
        step2Eq = isJaLang
          ? `${fmtS(baseLt)} + 2×ACR 680s + 1車線 450s${availPad ? ` + 停止 450s` : ''} = ${fmtS(targetLtS)}`
          : `${fmtS(baseLt)} + 2×ACR 680s + 1 làn 450s${availPad ? ` + Lỗi 450s` : ''} = ${fmtS(targetLtS)}`;
        ropRaw = Math.ceil(targetLtS / taktS) * usage;
      } else {
        const delayBuf = 2 * taktS;
        targetLtS = baseLt + delayBuf;
        step2Eq = isJaLang
          ? `${fmtS(baseLt)} + 2×タクト(${fmtS(delayBuf)}) = ${fmtS(targetLtS)} (${fmtM(targetLtS)})`
          : `${fmtS(baseLt)} + 2×Takt(${fmtS(delayBuf)}) = ${fmtS(targetLtS)} (${fmtM(targetLtS)})`;
        ropRaw = Math.max(usage, Math.ceil(targetLtS / taktS) * usage);
      }
    } else if (sk.mode === 'AGV') {
      const baseLt = fp.agvBatchWinS + goS + 100;
      step1Eq = isJaLang
        ? `混載待 ${fp.agvBatchWinS}s + 往路 ${fmtD(goM)}÷25m/分(${fmtS(goS)}) + 供給回収 100s = ${fmtS(baseLt)}`
        : `Chờ gom ${fp.agvBatchWinS}s + Đi ${fmtD(goM)}÷25m/ph(${fmtS(goS)}) + Cấp & thu vỏ 100s = ${fmtS(baseLt)}`;
      if (isLegacy) {
        targetLtS = baseLt + 420 + 350;
        step2Eq = isJaLang
          ? `${fmtS(baseLt)} + 混載余裕 420s + 1車線 350s = ${fmtS(targetLtS)}`
          : `${fmtS(baseLt)} + Dự phòng gom 420s + 1 làn 350s = ${fmtS(targetLtS)}`;
        ropRaw = Math.max(qtyBox, Math.ceil(targetLtS / taktS) * usage);
      } else {
        const delayBuf = 2 * taktS;
        targetLtS = baseLt + delayBuf;
        step2Eq = isJaLang
          ? `${fmtS(baseLt)} + 2×タクト(${fmtS(delayBuf)}) = ${fmtS(targetLtS)} (${fmtM(targetLtS)})`
          : `${fmtS(baseLt)} + 2×Takt(${fmtS(delayBuf)}) = ${fmtS(targetLtS)} (${fmtM(targetLtS)})`;
        ropRaw = Math.max(usage, Math.ceil(targetLtS / taktS) * usage);
      }
    } else {
      const tripHandle = fp.ammMaxBatch * 127;
      const baseLt = goS + tripHandle;
      step1Eq = isJaLang
        ? `往路 ${fmtD(goM)}÷25m/分(${fmtS(goS)}) + 荷役 ${fp.ammMaxBatch}×127s(${fmtS(tripHandle)}) = ${fmtS(baseLt)}`
        : `Đi ${fmtD(goM)}÷25m/ph(${fmtS(goS)}) + Thao tác ${fp.ammMaxBatch}×127s(${fmtS(tripHandle)}) = ${fmtS(baseLt)}`;
      if (isLegacy) {
        targetLtS = baseLt + 1200;
        step2Eq = isJaLang
          ? `${fmtS(baseLt)} + 期限集約 1,200s = ${fmtS(targetLtS)} (${fmtM(targetLtS)})`
          : `${fmtS(baseLt)} + Chờ gom chuyến 1.200s = ${fmtS(targetLtS)} (${fmtM(targetLtS)})`;
        ropRaw = Math.max(qtyBox, Math.ceil(targetLtS / taktS) * usage);
      } else {
        const delayBuf = 2 * taktS;
        targetLtS = baseLt + delayBuf;
        step2Eq = isJaLang
          ? `${fmtS(baseLt)} + 2×タクト(${fmtS(delayBuf)}) = ${fmtS(targetLtS)} (${fmtM(targetLtS)})`
          : `${fmtS(baseLt)} + 2×Takt(${fmtS(delayBuf)}) = ${fmtS(targetLtS)} (${fmtM(targetLtS)})`;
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
        : (isJaLang ? '基本時間 + 2×タクト' : 'Đường thông + 2×Takt');
    const ruleBadgeTitle = isJaLang
      ? '要求条件の基本供給時間に渋滞・異常余裕として 2×タクト（230秒）を加算した統一基準'
      : 'Lấy đúng thời gian cấp đường thông theo file dữ liệu mô phỏng, cộng thêm 2×Takt (230 giây) dự phòng kẹt đường & lỗi';
    const ruleBadgeCls = (pModeForm === 'box_place_1box' || rPol === 'rigid_3_2') ? ' is-warn' : '';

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
      <div class="st-f-sec">
        <div class="st-f-hdr">
          <span>${isJaLang ? `発注点の計算式（${escapeHtml(sk.part_no)} · ${escapeHtml(sk.mode)}）` : `Công thức tính ngưỡng gọi hàng (${escapeHtml(sk.part_no)} · ${escapeHtml(sk.mode)})`}</span>
          <span class="st-f-badge${ruleBadgeCls}" title="${escapeHtml(ruleBadgeTitle)}">${escapeHtml(ruleBadge)}</span>
        </div>
        <div class="st-f-step"><span class="st-f-lbl">${isJaLang ? '① 渋滞なし基本時間:' : '① Cấp khi đường thông:'}</span> <code>${escapeHtml(step1Eq)}</code></div>
        <div class="st-f-step"><span class="st-f-lbl">${isJaLang ? (isLegacy ? '② 余裕込み時間:' : '② 渋滞・異常余裕 (2×タクト):') : (isLegacy ? '② Cộng dự phòng:' : '② Kẹt đường & lỗi (2×Takt):')}</span> <code>${escapeHtml(step2Eq)}</code></div>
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
    insp.innerHTML = ui.inspHtml(
      escapeHtml(sv.id), sv.fleet, STATE_COLORS[ev.stateIdx], escapeHtml(stateLabel(ev.stateIdx)),
      ev.x.toFixed(1), ev.z.toFixed(1), ev.full, ev.empty, escapeHtml(friendlyNote(ev.note)),
      sv.util, sv.pct.Blocked, sv.pct.Charging
    );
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

// ---------------------------------------------------------------------------
// Pure-JS In-Browser DES Engine (1:1 ControlPointNetwork + 488-SKU 4-Fleet)
// Runs directly inside the user's browser with zero server/CLI required!
// ---------------------------------------------------------------------------
const UNITS_ORDER_JS = ['FUSER', 'CONVEYING ASSY', 'DLP', 'IMAGE'];
const UNIT_IDX_JS = { 'FUSER': 0, 'CONVEYING ASSY': 1, 'DLP': 2, 'IMAGE': 3 };
const MODE_NAMES_JS = ['CTU', 'AGV', 'AMM'];
const LINE_CAUSE_SET_JS = new Set(['UPPER_FUSER', 'UPPER_CONVEYING', 'LOWER_DLP', 'LOWER_IMAGE']);
const AMS_LANE_XS_JS = [-91.60, -88.93, -86.08, -83.23, -80.55, -78.75, -76.08, -73.23, -70.38, -67.70];
const AMS_EAST_HWY_X_JS = -65.80;
const AMS_HOME_SLOTS_JS = [
  [-67.70, 0, 9], [-70.38, 0, 8], [-73.23, 0, 7], [-76.08, 0, 6], [-78.75, 0, 5],
  [-67.70, 1, 9], [-70.38, 1, 8], [-73.23, 1, 7], [-76.08, 1, 6], [-78.75, 1, 5], [-80.55, 1, 4], [-65.80, 1, 10],
];
const ACR_TURN_180_S_JS = 6.0;
const acrLaneForFaceJS = (rackIdx, face) => (face === 1 ? (rackIdx <= 3 ? rackIdx : rackIdx + 1) : (rackIdx <= 3 ? rackIdx + 1 : rackIdx + 2));
const AMS_Z_B3_JS = [-21.45, -19.40, -17.35, -15.30, -13.25, -11.20, -9.15, -7.10, -5.05, -3.00, -0.95];
const AMS_Z_B2_JS = [0.95, 3.00, 5.05, 7.10, 9.15, 11.20, 13.25, 15.30, 17.35, 19.40, 21.45];
const AMS_HOME_Z_B3_JS = -23.35;
const AMS_HOME_Z_B2_JS = 23.35;
const AMS_HOME_Z2_B3_JS = -27.15;
const AMS_HOME_Z2_B2_JS = 27.15;
const AMS_PORT_Z_IDX_JS = [{ chg: 0, exit: 1, enter: 7 }, { chg: 1, exit: 2, enter: 7 }];
const ACR_ABC_FACE_SLOTS_JS = [
  [7, 0], [7, 1], [6, 0], [5, 0], [4, 0], [3, 0], [2, 0], [1, 0],
  [0, 0], [6, 1], [5, 1], [4, 1], [3, 1], [2, 1], [1, 1], [0, 1],
];
const ACR_SPEED_M_S_JS = 1.50;
const ACR_PORT_DWELL_S_JS = 20.0;
const ACR_OPP_CHARGE_S_JS = 20.0;
const STATE_IDX_JS = { LoadedTravel: 0, EmptyTravel: 1, Blocked: 2, LoadUnload: 3, Charging: 4, Idle: 5 };

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

class DesMinHeap {
  constructor() { this.a = []; }
  get length() { return this.a.length; }
  push(item) {
    const a = this.a;
    a.push(item);
    let i = a.length - 1;
    while (i > 0) {
      const p = (i - 1) >> 1;
      const ai = a[i], ap = a[p];
      if (ai[0] < ap[0] || (ai[0] === ap[0] && ai[1] < ap[1])) {
        a[i] = ap; a[p] = ai; i = p;
      } else break;
    }
  }
  pop() {
    const a = this.a;
    if (!a.length) return null;
    const top = a[0];
    const last = a.pop();
    if (a.length) {
      a[0] = last;
      let i = 0;
      const n = a.length;
      while (true) {
        const l = (i << 1) + 1, r = l + 1;
        let sm = i;
        if (l < n && (a[l][0] < a[sm][0] || (a[l][0] === a[sm][0] && a[l][1] < a[sm][1]))) sm = l;
        if (r < n && (a[r][0] < a[sm][0] || (a[r][0] === a[sm][0] && a[r][1] < a[sm][1]))) sm = r;
        if (sm !== i) { const tmp = a[i]; a[i] = a[sm]; a[sm] = tmp; i = sm; }
        else break;
      }
    }
    return top;
  }
}

function stationRouteOrderJS(unit, stdNum) {
  const rank = (unit === 'FUSER' || unit === 'DLP') ? 0 : 100;
  const pos = stdNum <= 10 ? stdNum : (21 - stdNum);
  return rank + pos;
}

function acrValidBayZsJS(blk, rackIdx) {
  return (blk === 0 && (rackIdx === 3 || rackIdx === 7)) ? [1, 2, 3, 6, 7, 8, 9] : [1, 2, 3, 4, 5, 6, 7, 8, 9];
}

function acrAuxSlotJS(blk, jobIdx) {
  const pair = ACR_ABC_FACE_SLOTS_JS[jobIdx % 16];
  const vzs = acrValidBayZsJS(blk, pair[0]);
  return [pair[0], pair[1], vzs[Math.floor(jobIdx / 16) % vzs.length]];
}

const CTU_DEPOT_ROWS_JS = 9;
const CTU_DEPOT_COLS_JS = 4;
const CTU_DEPOT_BAY_XS_JS = [-43.79, -42.03, -40.27, -38.51];
const CTU_DEPOT_ZS_JS = [6.4, 8.2, 10.0, 11.8, 13.6, 15.4, 17.2, 19.0, 20.8];
const CTU_CONVEYOR_PRECALL_S_JS = 55.0;
const DEPOT_STEP_S_PER_M_JS = 3.0;
const AGV_DEPOT_ROWS_JS = 6;
const AGV_DEPOT_COLS_JS = 5;
const AGV_DEPOT_BAY_XS_JS = [-9.83, -11.67, -13.50, -15.33, -17.17];
const AGV_DEPOT_ZS_JS = [-8.0, -9.9, -11.8, -13.7, -15.6, -17.5];

function ctuInitSlotJS(idx) {
  return [Math.floor(idx / CTU_DEPOT_COLS_JS) % CTU_DEPOT_ROWS_JS, idx % CTU_DEPOT_COLS_JS];
}
function agvInitSlotJS(idx) {
  return [idx % AGV_DEPOT_ROWS_JS, Math.floor(idx / AGV_DEPOT_ROWS_JS) % AGV_DEPOT_COLS_JS];
}

function makeHomePositionsJS(nAcr, nCtu, nAgv, nAmm, acrBlkOfIdx) {
  const acr = [], acrSlots = [], ctu = [], agv = [], amm = [];
  const blkCnt = [0, 0];
  const nSlots = AMS_HOME_SLOTS_JS.length;
  for (let i = 0; i < nAcr; i++) {
    const blk = acrBlkOfIdx[i];
    const slot = blkCnt[blk]++;
    acrSlots.push(slot);
    const [hx, hRow] = AMS_HOME_SLOTS_JS[slot % nSlots];
    const zh = blk === 1 ? (hRow === 0 ? AMS_HOME_Z_B3_JS : AMS_HOME_Z2_B3_JS) : (hRow === 0 ? AMS_HOME_Z_B2_JS : AMS_HOME_Z2_B2_JS);
    acr.push([hx, zh]);
  }
  for (let i = 0; i < nCtu; i++) {
    const [r, p] = ctuInitSlotJS(i);
    ctu.push([CTU_DEPOT_BAY_XS_JS[p], CTU_DEPOT_ZS_JS[r]]);
  }
  for (let i = 0; i < nAgv; i++) {
    const [r, p] = agvInitSlotJS(i, nAgv);
    agv.push([AGV_DEPOT_BAY_XS_JS[p], AGV_DEPOT_ZS_JS[r]]);
  }
  for (let i = 0; i < nAmm; i++) {
    amm.push(i < 3
      ? [-47.4, Math.round((9.6 + i * 2.4) * 100) * 0.01]
      : [Math.round((-45.0 + (i - 3) * 2.1) * 100) * 0.01, 19.6]);
  }
  return { ACR: acr, acrSlots, CTU: ctu, AGV: agv, AMM: amm };
}

class VehicleTrackerJS {
  constructor(vid, fleet, homeXY) {
    this.vid = vid;
    this.fleet = fleet;
    this.home = homeXY;
    this.availableAt = 0.0;
    this.busyS = [0, 0, 0, 0, 0, 0];
    this.blockedByCause = {};
    this.trips = 0;
    this.boxes = 0;
    this.breakdowns = 0;
    this.trace = [];
    this._meta = [];
  }
  addInterval(t0, t1, stIdx, horizonS, pts, full, empty, note, blkCause) {
    if (t1 <= t0 + 1e-9 || t0 >= horizonS) return;
    const c0 = t0 < 0 ? 0 : t0;
    const c1 = t1 > horizonS ? horizonS : t1;
    const dur = c1 - c0;
    if (dur <= 1e-9) return;
    this.busyS[stIdx] += dur;
    if (stIdx === 2) {
      const ck = blkCause || 'OTHER';
      this.blockedByCause[ck] = (this.blockedByCause[ck] || 0) + dur;
    }
    if (dur < 1e-4) return;
    let wpts = pts && pts.length ? pts : [this.home];
    const nPts = wpts.length;
    if (c1 < t1 - 1e-6 && nPts === 2) {
      const frac = dur / Math.max(1e-9, t1 - t0);
      const p0 = wpts[0], p1 = wpts[1];
      wpts = [p0, [Math.round((p0[0] + (p1[0] - p0[0]) * frac) * 100) * 0.01, Math.round((p0[1] + (p1[1] - p0[1]) * frac) * 100) * 0.01]];
    }
    let segLen = 0.0;
    if (nPts === 2) {
      segLen = Math.hypot(wpts[1][0] - wpts[0][0], wpts[1][1] - wpts[0][1]);
    } else if (nPts > 2) {
      for (let k = 0; k < nPts - 1; k++) segLen += Math.hypot(wpts[k + 1][0] - wpts[k][0], wpts[k + 1][1] - wpts[k][1]);
    }
    const tr = this.trace;
    if (tr.length && stIdx <= 1 && nPts === 2 && segLen > 1e-3) {
      const last = tr[tr.length - 1];
      const lastLen = this._meta[this._meta.length - 1];
      if (last[2] === stIdx && last[4] === full && last[5] === empty && last[6] === note && Math.abs(last[1] - c0) <= 1e-5 && lastLen > 1e-3) {
        const lp = last[3];
        const p0x = wpts[0][0], p0z = wpts[0][1];
        if (Math.abs(lp[lp.length - 2] - p0x) < 0.015 && Math.abs(lp[lp.length - 1] - p0z) < 0.015) {
          const dtPrev = last[1] - last[0];
          const vPrev = lastLen / (dtPrev > 1e-6 ? dtPrev : 1e-6);
          const vCur = segLen / (dur > 1e-6 ? dur : 1e-6);
          const vMax = vPrev >= vCur ? vPrev : vCur;
          if (Math.abs(vPrev - vCur) <= 0.015 * vMax) {
            const x2 = Math.round(wpts[1][0] * 100) * 0.01;
            const z2 = Math.round(wpts[1][1] * 100) * 0.01;
            if (lp.length >= 4) {
              const dx1 = lp[lp.length - 2] - lp[lp.length - 4];
              const dz1 = lp[lp.length - 1] - lp[lp.length - 3];
              const dx2 = x2 - lp[lp.length - 2];
              const dz2 = z2 - lp[lp.length - 1];
              const l1 = dx1 * dx1 + dz1 * dz1;
              const l2 = dx2 * dx2 + dz2 * dz2;
              const dot = dx1 * dx2 + dz1 * dz2;
              if (l1 > 1e-8 && l2 > 1e-8 && dot > 0) {
                const cross = dx1 * dz2 - dz1 * dx2;
                const prod = l1 * l2;
                if (cross * cross < 1e-6 * prod && dot * dot > 0.9801 * prod) {
                  lp[lp.length - 2] = x2; lp[lp.length - 1] = z2;
                } else { lp.push(x2, z2); }
              } else { lp.push(x2, z2); }
            } else { lp.push(x2, z2); }
            last[1] = c1;
            this._meta[this._meta.length - 1] = lastLen + segLen;
            return;
          }
        }
      }
    }
    if (tr.length && stIdx === 2 && nPts === 1) {
      const last = tr[tr.length - 1];
      if (last[2] === 2 && last[4] === full && last[5] === empty && last[6] === note && Math.abs(last[1] - c0) <= 1e-5 && last[3].length === 2 && Math.abs(last[3][0] - wpts[0][0]) < 0.015 && Math.abs(last[3][1] - wpts[0][1]) < 0.015) {
        last[1] = c1;
        return;
      }
    }
    const flat = [];
    for (let k = 0; k < nPts; k++) {
      flat.push(Math.round(wpts[k][0] * 100) * 0.01, Math.round(wpts[k][1] * 100) * 0.01);
    }
    tr.push([c0, c1, stIdx, flat, full, empty, note]);
    this._meta.push(segLen);
  }
  exportedSegs() {
    const out = [];
    for (let i = 0; i < this.trace.length; i++) {
      const s = this.trace[i];
      if (s[1] - s[0] >= 0.02) {
        out.push([Math.round(s[0] * 100) * 0.01, Math.round(s[1] * 100) * 0.01, s[2], s[3], s[4], s[5], s[6]]);
      }
    }
    return out;
  }
  finalizeIdle(horizonS) {
    const act = this.busyS[0] + this.busyS[1] + this.busyS[2] + this.busyS[3] + this.busyS[4];
    this.busyS[5] = Math.max(0.0, horizonS - act);
    return act;
  }
}

function summarizeBlockingJS(fleetGroups, allCauses, horizonS, nShifts) {
  const byFleet = {};
  const segTotals = {};
  const segByFleet = {};
  for (const ck of allCauses) {
    segTotals[ck] = 0.0;
    segByFleet[ck] = { ACR: 0, CTU: 0, AGV: 0, AMM: 0 };
  }
  let grandBlk = 0.0;
  for (const fn of FLEETS) {
    const list = fleetGroups[fn] || [];
    if (!list.length || horizonS <= 0) {
      byFleet[fn] = { n_veh: 0, total_pct: 0, total_min_per_shift: 0, track_pct: 0, track_min_per_shift: 0, batch_wait_pct: 0, batch_wait_min_per_shift: 0, minor_stop_pct: 0, minor_stop_min_per_shift: 0 };
      continue;
    }
    const denom = list.length * horizonS;
    let fTot = 0, fTrack = 0, fBatch = 0, fMinor = 0;
    for (const v of list) {
      for (const [ck, dur] of Object.entries(v.blockedByCause)) {
        fTot += dur;
        if (ck === 'AGV_BATCH_WAIT') fBatch += dur;
        else if (ck === 'CTU_MINOR_STOP') fMinor += dur;
        else fTrack += dur;
        if (ck in segTotals) {
          segTotals[ck] += dur;
          segByFleet[ck][fn] += dur;
        }
      }
    }
    grandBlk += fTot;
    byFleet[fn] = {
      n_veh: list.length,
      total_pct: Number(((fTot / denom) * 100).toFixed(2)),
      total_min_per_shift: Number(((fTot / nShifts) / 60).toFixed(1)),
      track_pct: Number(((fTrack / denom) * 100).toFixed(2)),
      track_min_per_shift: Number(((fTrack / nShifts) / 60).toFixed(1)),
      batch_wait_pct: Number(((fBatch / denom) * 100).toFixed(2)),
      batch_wait_min_per_shift: Number(((fBatch / nShifts) / 60).toFixed(1)),
      minor_stop_pct: Number(((fMinor / denom) * 100).toFixed(2)),
      minor_stop_min_per_shift: Number(((fMinor / nShifts) / 60).toFixed(1)),
    };
  }
  const bySegment = {};
  for (const ck of allCauses) {
    const totS = segTotals[ck];
    bySegment[ck] = {
      total_s_per_shift: Number((totS / nShifts).toFixed(1)),
      total_min_per_shift: Number(((totS / nShifts) / 60).toFixed(1)),
      share_of_blocked_pct: Number((grandBlk > 1e-6 ? (totS / grandBlk) * 100 : 0).toFixed(1)),
      by_fleet_min_per_shift: {
        ACR: Number(((segByFleet[ck].ACR / nShifts) / 60).toFixed(1)),
        CTU: Number(((segByFleet[ck].CTU / nShifts) / 60).toFixed(1)),
        AGV: Number(((segByFleet[ck].AGV / nShifts) / 60).toFixed(1)),
        AMM: Number(((segByFleet[ck].AMM / nShifts) / 60).toFixed(1)),
      },
    };
  }
  return { by_fleet: byFleet, by_segment: bySegment };
}

function runBrowserDES(cfg) {
  const tStartMs = performance.now();
  const simNet = DES_TRACES.sim_net;
  const rawSkus = DES_TRACES.skus;
  const skuSim = DES_TRACES.sku_sim;

  const nAcr = Math.max(1, Math.min(30, Math.round(cfg.n_acr)));
  const nCtu = Math.max(1, Math.min(36, Math.round(cfg.n_ctu)));
  const nAgv = Math.max(1, Math.min(30, Math.round(cfg.n_agv)));
  const nAmm = Math.max(1, Math.min(8, Math.round(cfg.n_amm)));
  const nShifts = cfg.n_shifts >= 5 ? 5 : 1;
  const taktS = 115.0;
  const machinesPerShift = 238;
  const shiftS = machinesPerShift * taktS;
  const horizonS = nShifts * shiftS;
  const totalTicks = nShifts * machinesPerShift;

  const inboundPerShift = Math.max(0, Number(cfg.inbound || 0));
  const inboundPattern = inboundPerShift >= 450 ? 'two_wave_peak' : 'uniform';
  const ctuAvail = Math.max(0.25, Math.min(1.0, Number(cfg.ctu_avail ?? 0.95)));
  const ammMaxBatch = Math.max(1, Math.min(6, Math.round(cfg.amm_max_batch ?? 5)));
  const convTotalS = Math.max(50, Math.min(400, Number(cfg.conv_s ?? 194)));
  const convOutCap = 20;
  const initStockMode = cfg.init_stock_mode || 'steady';
  const rackPolicy = cfg.rack_policy || 'flexible';
  const pullTriggerMode = cfg.pull_trigger_mode || 'box_place';

  const baseSPerM = 60.0 / 25.0;
  const acrCycleS = 340.0;
  const ctuPickS = 13.0, ctuSwapS = 13.0, ctuEmptyDropS = 13.0, ctuChargeS = 20.0, ctuMttrS = 180.0;
  const agvMaxBatch = 3, agvBatchWinS = 300.0, agvLoadBoxS = 100.0, agvXyzDwellS = 43.0, agvUtTravelS = 14.0, agvChargeS = 20.0;
  const ammOpenLidS = 12.0, ammCollectS = 35.0, ammSupplyS = 35.0, ammWhLoadS = 35.0, ammWhDropS = 10.0, ammChargeS = 20.0, ammSafetyS = 0.0;
  const rng = mulberry32(11);
  const rngUniform = (lo, hi) => lo + rng() * (hi - lo);

  // Build mutable ControlPoint cells from exported topology
  const nCells = simNet.cells.length;
  const cells = new Array(nCells);
  const cellIsLine = new Uint8Array(nCells);
  for (let i = 0; i < nCells; i++) {
    const raw = simNet.cells[i];
    cells[i] = {
      cid: i, name: raw[0], x: raw[1], z: raw[2], cause: raw[3],
      isCrossing: raw[4] === 1, isDoorOut: raw[5] === 1, isDoorRet: raw[6] === 1,
      occupant: null, waiters: [], passages: 0, passageTimes: [], totalBlockS: 0, maxBlockS: 0,
    };
    cellIsLine[i] = LINE_CAUSE_SET_JS.has(raw[3]) ? 1 : 0;
  }
  const byName = simNet.by_name;
  const chains = simNet.chains;
  const stationCid = simNet.station_cid;
  const watchers = simNet.crossing_watchers;
  const distCache = new Map();
  const cellDist = (c1, c2) => {
    const key = (c1 << 10) | c2;
    let d = distCache.get(key);
    if (d === undefined) {
      d = Math.hypot(cells[c2].x - cells[c1].x, cells[c2].z - cells[c1].z);
      distCache.set(key, d);
    }
    return d;
  };
  const canEnter = (mover, targetCid, nextIdx) => {
    const c = cells[targetCid];
    if (c.occupant !== null) return false;
    if (c.isCrossing && nextIdx + 1 < mover.steps.length) {
      const afterCid = mover.steps[nextIdx + 1].cid;
      if (cells[afterCid].occupant !== null) return false;
    }
    return true;
  };
  const ctuEnCids = Array.from({ length: CTU_DEPOT_ROWS_JS }, (_, r) => byName[`CTU_EN_${r}`]);
  const ctuExCids = Array.from({ length: CTU_DEPOT_ROWS_JS }, (_, r) => byName[`CTU_EX_${r}`]);
  const ctuBayCids = Array.from({ length: CTU_DEPOT_ROWS_JS }, (_, r) =>
    Array.from({ length: CTU_DEPOT_COLS_JS }, (_, p) => byName[`CTU_B_${r}_${p}`]));
  const agvEnCids = Array.from({ length: AGV_DEPOT_ROWS_JS }, (_, r) => byName[`AGV_EN_${r}`]);
  const agvExCids = Array.from({ length: AGV_DEPOT_ROWS_JS }, (_, r) => byName[`AGV_EX_${r}`]);
  const agvBayCids = Array.from({ length: AGV_DEPOT_ROWS_JS }, (_, r) =>
    Array.from({ length: AGV_DEPOT_COLS_JS }, (_, p) => byName[`AGV_B_${r}_${p}`]));

  const buildRouteCells = (fleet, corrStops, depotLane = -1) => {
    let seq;
    if (fleet === 'CTU' && depotLane >= 0) {
      seq = [ctuBayCids[depotLane][0]];
      for (let r = depotLane; r >= 0; r--) seq.push(ctuExCids[r]);
      seq = seq.concat(chains.ctu_depot_to_pt1, chains.ctu_main_out, chains.shutter_ws_out);
    } else if (fleet === 'AGV' && depotLane >= 0) {
      seq = [agvBayCids[depotLane][0]];
      for (let r = depotLane; r >= 0; r--) seq.push(agvExCids[r]);
      seq = seq.concat(chains.agv_out_prefix, chains.shutter_ws_out);
    } else {
      seq = fleet === 'CTU'
        ? chains.ctu_out_prefix.concat(chains.shutter_ws_out)
        : (fleet === 'AGV' ? chains.agv_out_prefix.concat(chains.shutter_ws_out) : chains.amm_out_prefix.concat(chains.shutter_ws_out));
    }
    const stopPos = new Map();
    for (let g = 0; g < corrStops.length; g++) {
      const [corr, stops] = corrStops[g];
      if (g > 0) {
        for (const c of chains.east_to_cross) seq.push(c);
        seq.push(byName.WS_SPLIT);
      }
      const baseIdx = seq.length;
      const seg = corr === 'UPPER'
        ? chains.upper_entry.concat(chains.upper_fuser, chains.upper_conveying, chains.upper_east)
        : chains.lower_entry.concat(chains.lower_dlp, chains.lower_image, chains.lower_east);
      for (const c of seg) seq.push(c);
      for (const [u, sn] of stops) {
        const tcid = stationCid[`${u}|${sn}`];
        const pos = baseIdx + seg.indexOf(tcid);
        stopPos.set(`${g}|${u}|${sn}`, pos);
      }
    }
    for (const c of chains.east_to_cross) seq.push(c);
    for (const c of chains.cross_to_pt33) seq.push(c);
    const suf = fleet === 'CTU'
      ? (depotLane >= 0 ? chains.ctu_ret_to_depot : chains.ctu_ret_suffix)
      : (fleet === 'AGV' ? chains.agv_ret_suffix : chains.amm_ret_suffix);
    for (const c of suf) seq.push(c);
    return { seq, stopPos };
  };

  const buildAcrRouteCellsJS = (blk, rackIdx, face, bayZIdx, isInbound, homeSlot, chargeTrip = false) => {
    const btag = blk === 1 ? 'B3' : 'B2';
    const chgK = AMS_PORT_Z_IDX_JS[blk].chg;
    const exitK = AMS_PORT_Z_IDX_JS[blk].exit;
    const enterK = AMS_PORT_Z_IDX_JS[blk].enter;
    const cidE = k => byName[`ACR_${btag}_E_${k}`];
    const cidN = l => byName[`ACR_${btag}_N_${l}`];
    const cidS = l => byName[`ACR_${btag}_S_${l}`];
    const cidA = (l, k) => byName[`ACR_${btag}_A${l}_${k}`];
    const cidAp = c => byName[`ACR_${btag}_AP_${c}`];
    const apL4V = byName[`ACR_${btag}_AP_L4_V`];
    const apEV = byName[`ACR_${btag}_AP_E_V`];
    const slotIdx = homeSlot % AMS_HOME_SLOTS_JS.length;
    const [, hRow, hCol] = AMS_HOME_SLOTS_JS[slotIdx];
    const homeCid = byName[`ACR_${btag}_H_${slotIdx}`];
    const lane = acrLaneForFaceJS(rackIdx, face);
    const needsTurn = (face === 1);
    const neededDir = needsTurn ? 'S' : 'N';
    const seq = [homeCid];
    const pushC = c => { if (seq[seq.length - 1] !== c) seq.push(c); };
    const goEDown = (fk, tk) => { for (let k = fk; k <= tk; k++) pushC(cidE(k)); };
    const goE10ToS = tl => { for (let l = 9; l >= tl; l--) pushC(cidS(l)); };
    const goNToE0 = sl => { for (let l = sl; l <= 9; l++) pushC(cidN(l)); pushC(cidE(0)); };
    const goSUpToN = sl => {
      const upL = sl === 9 ? 9 : 4;
      for (let l = sl; l >= upL; l--) pushC(cidS(l));
      for (let k = 9; k >= 1; k--) pushC(cidA(upL, k));
      pushC(cidN(upL));
      return upL;
    };
    const goHomeToE0 = () => {
      if (blk === 1) {
        if (hRow === 0) {
          goNToE0(hCol);
        } else {
          for (let c = hCol; c <= 10; c++) pushC(cidAp(c));
          pushC(apEV);
          pushC(cidE(0));
        }
      } else {
        if (hRow === 0) {
          const upL = goSUpToN(hCol);
          goNToE0(upL);
        } else {
          for (let c = hCol; c >= 4; c--) pushC(cidAp(c));
          pushC(apL4V);
          const upL = goSUpToN(4);
          goNToE0(upL);
        }
      }
    };
    const goE10ToHome = () => {
      if (blk === 0) {
        if (hRow === 0) {
          goE10ToS(hCol);
          pushC(homeCid);
        } else {
          pushC(apEV);
          for (let c = 10; c >= hCol; c--) pushC(cidAp(c));
          pushC(homeCid);
        }
      } else {
        if (hRow === 0) {
          const upL = hCol === 9 ? 9 : 4;
          goE10ToS(upL);
          for (let k = 9; k >= 1; k--) pushC(cidA(upL, k));
          for (let l = upL; l <= hCol; l++) pushC(cidN(l));
          pushC(homeCid);
        } else {
          goE10ToS(4);
          for (let k = 9; k >= 1; k--) pushC(cidA(4, k));
          pushC(cidN(4));
          pushC(apL4V);
          for (let c = 4; c <= hCol; c++) pushC(cidAp(c));
          pushC(homeCid);
        }
      }
    };
    const traverseLane = () => {
      if (!needsTurn) {
        for (let k = 9; k >= bayZIdx; k--) pushC(cidA(lane, k));
        const bIdx = seq.length - 1;
        for (let k = bayZIdx - 1; k >= 1; k--) pushC(cidA(lane, k));
        pushC(cidN(lane));
        return [bIdx, seq.length - 1, -1, -1];
      }
      // 3-pass open-end turnaround (180° turns strictly at open N_l and S_l!)
      for (let k = 9; k >= 1; k--) pushC(cidA(lane, k));
      pushC(cidN(lane));
      const t1Idx = seq.length - 1;
      for (let k = 1; k <= bayZIdx; k++) pushC(cidA(lane, k));
      const bIdx = seq.length - 1;
      for (let k = bayZIdx + 1; k <= 9; k++) pushC(cidA(lane, k));
      pushC(cidS(lane));
      const t2Idx = seq.length - 1;
      for (let k = 9; k >= 1; k--) pushC(cidA(lane, k));
      pushC(cidN(lane));
      return [bIdx, seq.length - 1, t1Idx, t2Idx];
    };
    let bayIdx = 0, portIdx = 0, aisleExitIdx = 0, chargeIdx = -1, turn1Idx = -1, turn2Idx = -1;
    if (isInbound) {
      goHomeToE0();
      if (chargeTrip) {
        goEDown(0, chgK);
        chargeIdx = seq.length - 1;
        goEDown(chgK + 1, enterK);
      } else {
        goEDown(0, enterK);
      }
      portIdx = seq.length - 1;
      goEDown(enterK + 1, 10);
      goE10ToS(lane);
      [bayIdx, aisleExitIdx, turn1Idx, turn2Idx] = traverseLane();
      if (blk === 1 && hRow === 0 && hCol >= lane) {
        for (let l = lane + 1; l <= hCol; l++) pushC(cidN(l));
        pushC(homeCid);
      } else if (blk === 1 && hRow === 1 && lane <= 4) {
        for (let l = lane + 1; l <= 4; l++) pushC(cidN(l));
        pushC(apL4V);
        for (let c = 4; c <= hCol; c++) pushC(cidAp(c));
        pushC(homeCid);
      } else {
        goNToE0(lane);
        goEDown(0, 10);
        goE10ToHome();
      }
    } else {
      if (blk === 0 && hRow === 0 && hCol >= lane) {
        for (let l = hCol; l >= lane; l--) pushC(cidS(l));
      } else if (blk === 0 && hRow === 1 && lane <= 4) {
        for (let c = hCol; c >= 4; c--) pushC(cidAp(c));
        pushC(apL4V);
        for (let l = 4; l >= lane; l--) pushC(cidS(l));
      } else {
        goHomeToE0();
        goEDown(0, 10);
        goE10ToS(lane);
      }
      [bayIdx, aisleExitIdx, turn1Idx, turn2Idx] = traverseLane();
      goNToE0(lane);
      goEDown(0, exitK);
      portIdx = seq.length - 1;
      goEDown(exitK + 1, 10);
      if (chargeTrip) {
        goE10ToS(4);
        for (let k = 9; k >= 1; k--) pushC(cidA(4, k));
        goNToE0(4);
        goEDown(0, chgK);
        chargeIdx = seq.length - 1;
        goEDown(chgK + 1, 10);
      }
      goE10ToHome();
    }
    return { seq, bayIdx, portIdx, chargeIdx, lane, neededDir, aisleExitIdx, turn1Idx, turn2Idx, needsTurn };
  };

  // Fixed Block 2 (South) vs Block 3 (North) ACR separation + balanced ABC slotting
  const nB2 = Math.floor((nAcr + 1) / 2);
  const nB3 = nAcr - nB2;
  const b2Share = nAcr > 0 ? (nB2 / nAcr) : 1.0;
  const acrBlkOfIdx = new Array(nAcr);
  for (let i = 0; i < nAcr; i++) acrBlkOfIdx[i] = i < nB2 ? 0 : 1;

  const homes = makeHomePositionsJS(nAcr, nCtu, nAgv, nAmm, acrBlkOfIdx);
  const acrHomeSlots = homes.acrSlots;
  const acrs = Array.from({ length: nAcr }, (_, i) => new VehicleTrackerJS(`ACR_${i + 1}`, 'ACR', homes.ACR[i]));
  const ctus = Array.from({ length: nCtu }, (_, i) => new VehicleTrackerJS(`CTU_${i + 1}`, 'CTU', homes.CTU[i]));
  const agvs = Array.from({ length: nAgv }, (_, i) => new VehicleTrackerJS(`AGV_${i + 1}`, 'AGV', homes.AGV[i]));
  const amms = Array.from({ length: nAmm }, (_, i) => new VehicleTrackerJS(`AMM_${i + 1}`, 'AMM', homes.AMM[i]));
  const vehOff = { ACR: 0, CTU: nAcr, AGV: nAcr + nCtu, AMM: nAcr + nCtu + nAgv };

  // Assign CTU SKUs across Block 2 & Block 3 proportionally to (nB2, nB3) + ABC lane-spread slotting
  const nSkus = rawSkus.length;
  const ctuIdxBoxes = [];
  let totCtuBoxes = 0;
  for (let i = 0; i < nSkus; i++) {
    if (rawSkus[i][5] === 0) {
      const bd = skuSim[i][4] !== undefined ? skuSim[i][4] : (machinesPerShift * rawSkus[i][6] / Math.max(1e-6, rawSkus[i][7]));
      ctuIdxBoxes.push([i, bd]);
      totCtuBoxes += bd;
    }
  }
  ctuIdxBoxes.sort((a, b) => (b[1] - a[1]) || (a[0] - b[0]));
  const hanconEst = nB3 > 0 ? 6.0 : 0.0;
  const targetB2 = nB3 > 0 ? Math.max(0, (totCtuBoxes + hanconEst) * b2Share - hanconEst) : totCtuBoxes;
  const targetB3 = Math.max(0, totCtuBoxes - targetB2);
  let curB2 = 0, curB3 = 0;
  const skuAcrSlot = new Array(nSkus).fill(null);
  const blkPos = [0, 0];
  for (const [sidx, bd] of ctuIdxBoxes) {
    const blk = (nB3 === 0 || (targetB2 - curB2) >= (targetB3 - curB3) - 1e-6) ? 0 : 1;
    if (blk === 0) curB2 += bd; else curB3 += bd;
    const pos = blkPos[blk]++;
    const pair = ACR_ABC_FACE_SLOTS_JS[pos % 16];
    const vzs = acrValidBayZsJS(blk, pair[0]);
    skuAcrSlot[sidx] = [blk, pair[0], pair[1], vzs[Math.floor(pos / 16) % vzs.length]];
  }

  // Initialize 488 Live SKUs
  const liveSkus = new Array(nSkus);
  const skusByUnit = { 'FUSER': [], 'CONVEYING ASSY': [], 'DLP': [], 'IMAGE': [] };
  const stCodeOfSku = new Int32Array(nSkus);
  const invSkuCfg = new Array(nSkus);
  for (let i = 0; i < nSkus; i++) {
    const r = rawSkus[i];
    const sm = skuSim[i];
    const partNo = r[0], unit = r[2], std = r[3], stdNum = r[4], modeIdx = r[5], usage = r[6], qtyBox = r[7];
    const mode = MODE_NAMES_JS[modeIdx];
    const corr = (unit === 'FUSER' || unit === 'CONVEYING ASSY') ? 'UPPER' : 'LOWER';
    const goS = sm[0] * baseSPerM;
    const backS = sm[1] * baseSPerM;
    const secPerBox = (qtyBox / usage) * taktS;
    let rop = qtyBox, maxB = 3, initH = qtyBox;
    if (modeIdx === 0) {
      const baseLt = acrCycleS + convTotalS + ctuPickS + goS + ctuSwapS;
      if (pullTriggerMode === 'box_place' || pullTriggerMode === 'box_place_1box') {
        const trigLt = baseLt + 2.0 * taktS;
        const ropRaw = Math.max(usage, Math.ceil(trigLt / taktS) * usage);
        if (pullTriggerMode === 'box_place_1box' || ropRaw < qtyBox) {
          maxB = 1;
          rop = Math.min(Math.max(usage, qtyBox - usage), ropRaw);
          initH = rngUniform(Math.min(qtyBox, rop + usage), qtyBox);
        } else {
          const capB = rackPolicy === 'rigid_3_2' ? 3 : (rackPolicy === 'three_tier_only' ? 6 : 99);
          maxB = Math.min(capB, Math.ceil(ropRaw / qtyBox) + 1);
          rop = Math.min(maxB * qtyBox - usage, ropRaw);
          const hi = Math.min(maxB * qtyBox, rop + qtyBox);
          const lo = Math.max(usage, Math.min(rop, hi - usage));
          initH = rngUniform(lo, hi);
        }
      } else if (rackPolicy === 'rigid_3_2') {
        maxB = 3;
        rop = Math.min(maxB * qtyBox - usage, Math.max(qtyBox, Math.ceil(baseLt / taktS) * usage));
        const hi = Math.min(maxB * qtyBox, rop + qtyBox);
        const lo = Math.max(usage, Math.min(rop, hi - usage));
        initH = rngUniform(lo, hi);
      } else {
        const availPad = ctuAvail < 0.999 ? 450.0 : 0.0;
        const designLt = baseLt + 3.0 * acrCycleS + 450.0 + availPad;
        const ropLt = baseLt + 2.0 * acrCycleS + 450.0 + availPad;
        rop = Math.ceil(ropLt / taktS) * usage;
        maxB = Math.max(3, Math.ceil(designLt / secPerBox) + 1);
        if (rop + qtyBox > maxB * qtyBox) maxB = Math.ceil((rop + qtyBox) / qtyBox);
        if (rackPolicy === 'three_tier_only' && maxB > 6) {
          maxB = 6;
          rop = Math.min(maxB * qtyBox - usage, rop);
          const hi = Math.min(maxB * qtyBox, rop + qtyBox);
          const lo = Math.max(usage, Math.min(rop, hi - usage));
          initH = rngUniform(lo, hi);
        } else {
          initH = rngUniform(rop + 0.05 * qtyBox, rop + qtyBox);
        }
      }
    } else if (modeIdx === 1) {
      const agvLineOpS = 2.0 * agvXyzDwellS + agvUtTravelS;
      const baseLt = agvBatchWinS + goS + agvLineOpS;
      if (pullTriggerMode === 'box_place' || pullTriggerMode === 'box_place_1box') {
        const trigLt = baseLt + 2.0 * taktS;
        const ropRaw = Math.max(usage, Math.ceil(trigLt / taktS) * usage);
        if (pullTriggerMode === 'box_place_1box' || ropRaw < qtyBox) {
          maxB = 1;
          rop = Math.min(Math.max(usage, qtyBox - usage), ropRaw);
          initH = rngUniform(Math.min(qtyBox, rop + usage), qtyBox);
        } else {
          const capB = rackPolicy === 'rigid_3_2' ? 2 : (rackPolicy === 'three_tier_only' ? 5 : 99);
          maxB = Math.min(capB, Math.ceil(ropRaw / qtyBox) + 1);
          rop = Math.min(maxB * qtyBox - usage, ropRaw);
          const hi = Math.min(maxB * qtyBox, rop + qtyBox);
          const lo = Math.max(usage, Math.min(rop, hi - usage));
          initH = rngUniform(lo, hi);
        }
      } else if (rackPolicy === 'rigid_3_2') {
        maxB = 2;
        rop = Math.min(maxB * qtyBox - usage, Math.max(qtyBox, Math.ceil(baseLt / taktS) * usage));
        const hi = Math.min(maxB * qtyBox, rop + qtyBox);
        const lo = Math.max(usage, Math.min(rop, hi - usage));
        initH = rngUniform(lo, hi);
      } else {
        const designLt = baseLt + agvBatchWinS + 550.0 + 350.0;
        const ropLt = baseLt + 420.0 + 350.0;
        rop = Math.max(qtyBox, Math.ceil(ropLt / taktS) * usage);
        maxB = Math.max(2, Math.ceil(designLt / secPerBox) + 1);
        if (rop + qtyBox > maxB * qtyBox) maxB = Math.ceil((rop + qtyBox) / qtyBox);
        if (rackPolicy === 'three_tier_only' && maxB > 5) {
          maxB = 5;
          rop = Math.min(maxB * qtyBox - usage, rop);
          const hi = Math.min(maxB * qtyBox, rop + qtyBox);
          const lo = Math.max(usage, Math.min(rop, hi - usage));
          initH = rngUniform(lo, hi);
        } else {
          initH = rngUniform(rop + 0.05 * qtyBox, rop + qtyBox);
        }
      }
    } else {
      const tripHandle = ammMaxBatch * (ammWhLoadS + ammWhDropS + ammOpenLidS + ammCollectS + ammSupplyS);
      const baseLt = goS + tripHandle + ammSafetyS;
      const ropLt = baseLt + 1200.0;
      const boxesDay = machinesPerShift * usage / Math.max(1e-6, qtyBox);
      if (pullTriggerMode === 'box_place' || pullTriggerMode === 'box_place_1box') {
        const trigLt = baseLt + 2.0 * taktS;
        const ropRaw = Math.max(usage, Math.ceil(trigLt / taktS) * usage);
        if (pullTriggerMode === 'box_place_1box' || ropRaw < qtyBox) {
          maxB = 1;
          rop = Math.min(Math.max(usage, qtyBox - usage), ropRaw);
          initH = rngUniform(Math.min(qtyBox, rop + usage), qtyBox);
        } else {
          maxB = Math.ceil(ropRaw / qtyBox) + 1;
          rop = ropRaw;
          initH = rngUniform(rop + 0.05 * qtyBox, rop + qtyBox);
        }
      } else {
        rop = Math.max(qtyBox, Math.ceil(ropLt / taktS) * usage);
        maxB = Math.max(2, Math.ceil((rop + qtyBox) / qtyBox));
        initH = rngUniform(rop + 0.05 * qtyBox, rop + qtyBox);
      }
    }
    if (initStockMode === 'zero') initH = 0.0;
    else if (initStockMode === 'one_box') initH = qtyBox;
    const sk = {
      idx: i, partNo, unit, std, stdNum, modeIdx, mode, corr, usage, qtyBox,
      processK: sm[2], cellconMat: sm[3], goS, backS, rop, maxB, onHand: initH,
      onOrder: 0, inTransitDeliv: 0, stockoutEvents: 0,
    };
    liveSkus[i] = sk;
    skusByUnit[unit].push(sk);
    stCodeOfSku[i] = UNIT_IDX_JS[unit] * 20 + (stdNum - 1);
    invSkuCfg[i] = [Math.round(rop * 100) * 0.01, maxB, Math.round(initH * 100) * 0.01];
  }

  // Event loop state
  const pq = new DesMinHeap();
  let evSeq = 0;
  const push = (t, kind, payload) => { pq.push([t, ++evSeq, kind, payload]); };

  const EV_MOVER_ARRIVE = 1, EV_MOVER_DWELL = 2, EV_START_DELAYED = 3, EV_ACR_AISLE_EXIT = 4,
        EV_TICK = 5, EV_INBOUND_ARR = 6, EV_INBOUND_DONE = 7, EV_ACR_CONV_DROP = 8,
        EV_CONV_READY = 9, EV_CONV_PICKED = 10, EV_PT32_DROP = 11, EV_CTU_FREE = 12,
        EV_HANCON_DELIV = 13, EV_AGV_DEPART = 14, EV_AGV_FREE = 15, EV_AMM_DEADLINE = 16,
        EV_AMM_FREE = 17, EV_SKU_DELIVER = 18, EV_ACR_RETURNED = 19, EV_INBOUND_PICKED = 20,
        EV_CTU_DEPOT_ENTER = 21, EV_CTU_DEPOT_ARRIVED = 22, EV_AGV_DEPOT_ENTER = 23, EV_AGV_DEPOT_ARRIVED = 24;

  const activeMovers = new Set();
  const acrQueues = [[], []];
  const acrAisleLock = [new Int32Array(10), new Int32Array(10)];
  const ctuReady = [];
  const agvPending = { UPPER: [], LOWER: [] };
  const agvStaging = [];
  let ammPending = [];

  const makeDepotManagerJS = (fleet, vehicles, enCids, bayCids, exCids, entryGateCid, initSlotFn, minActiveLanes, stepSPerM) => {
    const nLanes = bayCids.length;
    const nCols = bayCids[0].length;
    const laneSlots = Array.from({ length: nLanes }, () => new Array(nCols).fill(-1));
    const laneCount = new Int32Array(nLanes);
    let rrLane = 0;
    const nV = vehicles.length;
    const vehMode = new Array(nV).fill('PARKED');
    const vehLane = new Int32Array(nV);
    const vehPos = new Int32Array(nV);
    const vehParkedSince = new Float64Array(nV);
    const parkedTokens = Array.from({ length: nV }, (_, i) => ({ parked: fleet, vid: i }));
    const vidByName = new Map();
    const bayToRc = new Map();
    for (let r = 0; r < nLanes; r++) {
      for (let p = 0; p < nCols; p++) bayToRc.set(bayCids[r][p], [r, p]);
    }
    for (let i = 0; i < nV; i++) {
      vidByName.set(vehicles[i].vid, i);
      const [r, p] = initSlotFn(i, nV);
      laneSlots[r][p] = i;
      laneCount[r] += 1;
      vehMode[i] = 'PARKED';
      vehLane[i] = r;
      vehPos[i] = p;
      vehParkedSince[i] = i * 1e-4;
      cells[bayCids[r][p]].occupant = parkedTokens[i];
      vehicles[i].availableAt = p === 0 ? 0.0 : Infinity;
    }
    const buildSteps = (cids, note) => cids.map((cid, k) => ({
      cid,
      travelS: k === 0 ? 0 : cellDist(cids[k - 1], cid) * stepSPerM,
      state: 1, full: 0, empty: 0, note, dwells: null, retPrio: false,
    }));
    return {
      bayToRc,
      pickHead(now) {
        let bestVid = -1, bestLane = -1, bestT = Infinity;
        for (let r = 0; r < nLanes; r++) {
          const vid = laneSlots[r][0];
          if (vid < 0 || vehMode[vid] !== 'PARKED') continue;
          if (vehicles[vid].availableAt > now + 1e-9) continue;
          const pt = vehParkedSince[vid];
          if (pt < bestT || (pt === bestT && r < bestLane)) { bestT = pt; bestVid = vid; bestLane = r; }
        }
        return bestVid >= 0 ? [bestVid, bestLane] : null;
      },
      markStaging(vid) {
        const r = vehLane[vid];
        vehMode[vid] = 'STAGING';
        vehicles[vid].availableAt = Infinity;
        const c = cells[bayCids[r][0]];
        return [r, [c.x, c.z]];
      },
      markDeparting(vid) {
        const r = vehLane[vid];
        vehMode[vid] = 'ACTIVE';
        vehicles[vid].availableAt = Infinity;
        return r;
      },
      beginReturnEntry(vid, now, doneEvKind) {
        let r = -1;
        const pools = [Math.min(minActiveLanes, nLanes), nLanes];
        for (const poolN of pools) {
          let bestR = -1, bestCnt = Infinity, bestOrd = Infinity;
          for (let i = 0; i < poolN; i++) {
            if (laneCount[i] >= nCols) continue;
            const cnt = laneCount[i];
            const ord = (i - rrLane + poolN * 8) % poolN;
            if (cnt < bestCnt || (cnt === bestCnt && ord < bestOrd)) {
              bestR = i; bestCnt = cnt; bestOrd = ord;
            }
          }
          if (bestR >= 0) { r = bestR; rrLane = (bestR + 1) % poolN; break; }
        }
        if (r < 0) { r = 0; for (let i = 1; i < nLanes; i++) if (laneCount[i] < laneCount[r]) r = i; }
        const tailP = nCols - 1;
        laneCount[r] += 1;
        vehMode[vid] = 'ENTERING';
        vehLane[vid] = r;
        vehPos[vid] = tailP;
        vehParkedSince[vid] = now;
        vehicles[vid].availableAt = Infinity;
        const cids = [entryGateCid];
        for (let i = 0; i <= r; i++) cids.push(enCids[i]);
        cids.push(bayCids[r][tailP]);
        startMover(vehicles[vid], buildSteps(cids, `${fleet}→Bãi chờ`), now, [doneEvKind, [vid, r, tailP]], true, true);
      },
      onStepArrived(vid, r, p, now, doneEvKind, onHeadReady) {
        laneSlots[r][p] = vid;
        vehLane[vid] = r;
        vehPos[vid] = p;
        if (p > 0 && laneSlots[r][p - 1] < 0 && cells[bayCids[r][p - 1]].occupant === null) {
          vehMode[vid] = 'SHIFTING';
          startMover(vehicles[vid], buildSteps([bayCids[r][p], bayCids[r][p - 1]], `${fleet} dồn hàng bãi`), now, [doneEvKind, [vid, r, p - 1]], true, true);
          return;
        }
        vehMode[vid] = 'PARKED';
        cells[bayCids[r][p]].occupant = parkedTokens[vid];
        if (p === 0) {
          vehicles[vid].availableAt = now;
          onHeadReady(now);
        }
      },
      onBayReleased(cid, moverVidName, now, doneEvKind) {
        const rc = bayToRc.get(cid);
        if (!rc) return;
        const [r, p] = rc;
        const midx = vidByName.get(moverVidName);
        if (midx !== undefined && laneSlots[r][p] === midx) laneSlots[r][p] = -1;
        if (p === 0 && laneCount[r] > 0) laneCount[r] -= 1;
        if (p + 1 < nCols) {
          const behind = laneSlots[r][p + 1];
          if (behind >= 0 && vehMode[behind] === 'PARKED' && vehPos[behind] === p + 1 && cells[cid].occupant === null) {
            vehMode[behind] = 'SHIFTING';
            startMover(vehicles[behind], buildSteps([bayCids[r][p + 1], cid], `${fleet} dồn hàng bãi`), now, [doneEvKind, [behind, r, p]], true, true);
          }
        }
      },
    };
  };
  const depotSPerM = Math.max(baseSPerM, DEPOT_STEP_S_PER_M_JS);
  const ctuDepot = makeDepotManagerJS('CTU', ctus, ctuEnCids, ctuBayCids, ctuExCids, byName.WH_RET_EV_10, ctuInitSlotJS, 3, depotSPerM);
  const agvDepot = makeDepotManagerJS('AGV', agvs, agvEnCids, agvBayCids, agvExCids, byName.AGV_CHARGE_A, agvInitSlotJS, AGV_DEPOT_ROWS_JS, depotSPerM);

  let convOutCount = 0;
  const convOutWaiters = [];
  const convItems = [], vSwaps = [], opSwaps = [];
  const invOrders = [], invDispatches = [], invDeliveries = [], invStockouts = [];
  const stockoutLog = [];
  const firstDelivT = new Array(nSkus).fill(null);
  const day1Missed = { 'FUSER': 0, 'CONVEYING ASSY': 0, 'DLP': 0, 'IMAGE': 0 };
  let day1Stops = 0, day2to5Stops = 0;
  let firstStopS = null, firstStopInfo = '';
  let cellconSinceHancon = 0, hanconSupplied = 0;
  const hanconRackCap = 96;
  let hanconRackLevel = hanconRackCap, hanconRackMin = hanconRackCap;
  const cellconEmptyBuf = { P: 0, S: 0 };
  const hanconSortedFull = { P: 0, S: 0 };
  let hanconBaffaRecycled = 0;

  const estCtuCycle = 813.0;
  let ctuFailProb = 0.0, ctuEffMttr = 0.0;
  if (ctuAvail <= 0.30) {
    ctuFailProb = 8.0 / 11.0; ctuEffMttr = 360.0;
  } else if (ctuAvail < 0.9999) {
    const rawR = (1.0 - ctuAvail) / ctuAvail;
    ctuFailProb = Math.min(0.55, rawR * estCtuCycle / ctuMttrS);
    ctuEffMttr = (rawR * estCtuCycle) / ctuFailProb;
  }

  // Schedule ACR inbound putaway arrivals (balanced across Block 2 & Block 3)
  if (inboundPerShift > 0 && nAcr > 0) {
    const totalIn = Math.round(inboundPerShift * nShifts);
    const perSh = Math.round(inboundPerShift);
    let idxIn = 0;
    for (let sh = 0; sh < nShifts; sh++) {
      const baseT = sh * shiftS;
      const cnt = sh < nShifts - 1 ? perSh : Math.max(0, totalIn - idxIn);
      for (let k = 0; k < cnt; k++) {
        let off;
        if (inboundPattern === 'two_wave_peak') {
          const u = rng();
          off = u < 0.35 ? rngUniform(1800, 7200) : (u < 0.70 ? rngUniform(14400, 19800) : rngUniform(0, shiftS - 60));
        } else {
          off = (k + 0.5) * (shiftS / Math.max(1, cnt));
        }
        const blkIn = nB3 === 0 ? 0 : ((Math.floor((idxIn + 1) * b2Share + 1e-9) > Math.floor(idxIn * b2Share + 1e-9)) ? 0 : 1);
        push(baseT + off, EV_INBOUND_ARR, [blkIn, idxIn++]);
      }
    }
  }

  // ControlPoint Mover helpers
  const tryWakeCell = (cid, now) => {
    const c = cells[cid];
    while (c.waiters.length) {
      if (c.occupant !== null) return;
      let chosenI = -1;
      if (c.isCrossing) {
        for (let wi = 0; wi < c.waiters.length; wi++) {
          const w = c.waiters[wi];
          if (w.isReturnPriority && canEnter(w, cid, w.stepIdx + 1)) { chosenI = wi; break; }
        }
      }
      if (chosenI < 0) {
        for (let wi = 0; wi < c.waiters.length; wi++) {
          const w = c.waiters[wi];
          if (canEnter(w, cid, w.stepIdx + 1)) { chosenI = wi; break; }
        }
      }
      if (chosenI < 0) return;
      const w = chosenI === 0 ? c.waiters.shift() : c.waiters.splice(chosenI, 1)[0];
      w.waitingOnCid = -1;
      attemptEnter(w, w.stepIdx + 1, now);
      return;
    }
  };

  const releaseCell = (cid, mover, now) => {
    const c = cells[cid];
    if (c.occupant === mover) c.occupant = null;
    tryWakeCell(cid, now);
    const wList = watchers[String(cid)];
    if (wList) {
      for (let i = 0; i < wList.length; i++) tryWakeCell(wList[i], now);
    }
  };

  const runDwellOrAdvance = (mover, now) => {
    const step = mover.steps[mover.stepIdx];
    const dwells = step.dwells;
    if (dwells && mover.dwellIdx < dwells.length) {
      const d = dwells[mover.dwellIdx];
      let dur = d[0], dState = d[1], dfull = d[2], dempty = d[3], dnote = d[4], demit = d[5], dcause = d[6], doffX = d[7];
      if (dcause === 'CONV_OUT_GATE') {
        if (convOutCap > 0 && convOutCount >= convOutCap) {
          convOutWaiters.push([mover, now]);
          return;
        }
        convOutCount += 1;
        dcause = '';
      } else if (typeof dcause === 'string' && dcause.startsWith('CONV_AT:')) {
        const arrT = Number(dcause.slice(8));
        if (now < arrT - 1e-6) {
          const cw = cells[mover.currCell];
          mover.tracker.addInterval(now, arrT, 3, horizonS, [[cw.x, cw.z]], 0, 0, 'Wait Oricon @1', '');
          push(arrT, EV_MOVER_DWELL, mover);
          return;
        }
        dcause = '';
      }
      mover.dwellIdx += 1;
      const c = cells[mover.currCell];
      const pt = [Math.round((c.x + doffX) * 100) * 0.01, c.z];
      const ptsD = (doffX !== 0 && dState <= 1) ? [[c.x, c.z], pt] : [pt];
      mover.tracker.addInterval(now, now + dur, dState, horizonS, ptsD, dfull, dempty, dnote, dcause);
      if (demit) push(now + dur, demit[0], demit[1]);
      push(now + dur, EV_MOVER_DWELL, mover);
      return;
    }
    const nextIdx = mover.stepIdx + 1;
    if (nextIdx >= mover.steps.length) {
      const lastCid = mover.currCell;
      mover.currCell = -1;
      activeMovers.delete(mover);
      if (!mover.keepLastCell) {
        mover.tracker.availableAt = now;
        if (lastCid >= 0) releaseCell(lastCid, mover, now);
      }
      push(now, mover.doneEvent[0], mover.doneEvent[1]);
      return;
    }
    attemptEnter(mover, nextIdx, now);
  };

  const attemptEnter = (mover, nextIdx, now) => {
    const step = mover.steps[nextIdx];
    const targetCid = step.cid;
    const targetCell = cells[targetCid];
    if (canEnter(mover, targetCid, nextIdx)) {
      if (mover.blockedSince !== null) {
        const blkDur = now - mover.blockedSince;
        mover.tracker.addInterval(mover.blockedSince, now, 2, horizonS, [mover.blockedPos], mover.blockedFull, mover.blockedEmpty, `${mover.blockedCause} wait`, mover.blockedCause);
        targetCell.totalBlockS += blkDur;
        if (blkDur > targetCell.maxBlockS) targetCell.maxBlockS = blkDur;
        mover.blockedSince = null;
        mover.waitingOnCid = -1;
      }
      targetCell.occupant = mover;
      if (targetCell.isDoorOut || targetCell.isDoorRet) {
        targetCell.passages += 1;
        targetCell.passageTimes.push(now);
      }
      if (mover.currCell < 0) {
        mover.currCell = targetCid;
        mover.stepIdx = nextIdx;
        mover.dwellIdx = 0;
        runDwellOrAdvance(mover, now);
      } else {
        const prevCid = mover.currCell;
        const prevCell = cells[prevCid];
        const ts = step.travelS;
        mover.tracker.addInterval(now, now + ts, step.state, horizonS, [[prevCell.x, prevCell.z], [targetCell.x, targetCell.z]], step.full, step.empty, step.note, '');
        push(now + ts, EV_MOVER_ARRIVE, [mover, prevCid, targetCid, nextIdx]);
      }
    } else {
      if (mover.blockedSince === null) {
        mover.blockedSince = now;
        mover.blockedPos = mover.currCell >= 0 ? [cells[mover.currCell].x, cells[mover.currCell].z] : mover.tracker.home;
        mover.blockedCause = targetCell.cause;
        mover.blockedFull = step.full;
        mover.blockedEmpty = step.empty;
        mover.isReturnPriority = step.retPrio;
      }
      if (mover.waitingOnCid !== targetCid) {
        mover.waitingOnCid = targetCid;
        targetCell.waiters.push(mover);
      }
    }
  };

  const startMover = (v, steps, now, doneEvent, alreadyAtFirstCell = false, keepLastCell = false) => {
    v.availableAt = Infinity;
    const m = { tracker: v, steps, doneEvent, currCell: -1, stepIdx: -1, dwellIdx: 0, blockedSince: null, blockedPos: v.home, blockedCause: '', blockedFull: 0, blockedEmpty: 0, waitingOnCid: -1, isReturnPriority: false, keepLastCell };
    activeMovers.add(m);
    if (alreadyAtFirstCell) {
      const firstCid = steps[0].cid;
      cells[firstCid].occupant = m;
      m.currCell = firstCid;
      m.stepIdx = 0;
      m.dwellIdx = 0;
      runDwellOrAdvance(m, now);
    } else {
      attemptEnter(m, 0, now);
    }
  };

  const buildScaledSteps = (seq, firstStIdx, lastStIdx, targetGoS, targetBackS, dwellsMap, cargoList, retPrioSet, goStartIdx = 0) => {
    const nSeq = seq.length;
    const baseTs = new Float64Array(nSeq);
    let lineGo = 0, extGo = 0, lineBk = 0, extBk = 0;
    for (let k = 1; k < nSeq; k++) {
      const bt = cellDist(seq[k - 1], seq[k]) * baseSPerM;
      baseTs[k] = bt;
      if (k > goStartIdx && k <= firstStIdx) {
        if (cellIsLine[seq[k]]) lineGo += bt; else extGo += bt;
      } else if (k > lastStIdx) {
        if (cellIsLine[seq[k]]) lineBk += bt; else extBk += bt;
      }
    }
    const goScale = extGo > 1e-6 ? Math.min(1.85, Math.max(0.55, (targetGoS - lineGo) / extGo)) : 1.0;
    const bkScale = extBk > 1e-6 ? Math.min(1.85, Math.max(0.55, (targetBackS - lineBk) / extBk)) : 1.0;
    const steps = new Array(nSeq);
    for (let k = 0; k < nSeq; k++) {
      const cid = seq[k];
      const cg = cargoList[k];
      let ts = 0;
      if (k > 0) {
        if (k <= goStartIdx) ts = baseTs[k];
        else if (k <= firstStIdx) ts = cellIsLine[cid] ? baseTs[k] : baseTs[k] * goScale;
        else if (k <= lastStIdx) ts = baseTs[k];
        else ts = cellIsLine[cid] ? baseTs[k] : baseTs[k] * bkScale;
      }
      steps[k] = {
        cid, travelS: ts > 0 ? ts : 0, state: cg[0], full: cg[1], empty: cg[2], note: cg[3],
        dwells: dwellsMap.get(k) || null, retPrio: Boolean(retPrioSet && retPrioSet.has(k)),
      };
    }
    return steps;
  };

  const findFreeVeh = (list, now, allowedBlk = -1) => {
    let bestI = -1, bestA = Infinity;
    for (let i = 0; i < list.length; i++) {
      if (allowedBlk >= 0 && acrBlkOfIdx[i] !== allowedBlk) continue;
      const av = list[i].availableAt;
      if (av <= now + 1e-9 && av < bestA) { bestA = av; bestI = i; }
    }
    return bestI;
  };

  // ACR Dispatch (Strict 1-Way Right-Hand-Only Zero-Stop Express Ring + WCS Narrow-Aisle Lock)
  const acrSPerM = 1.0 / ACR_SPEED_M_S_JS;
  const wakeConvOutWaiter = now => {
    while (convOutWaiters.length && (convOutCap <= 0 || convOutCount < convOutCap)) {
      const [wm, waitSince] = convOutWaiters.shift();
      const blkDur = Math.max(0, now - waitSince);
      if (blkDur > 1e-9 && wm.currCell >= 0) {
        const wc = cells[wm.currCell];
        const wd = wm.steps[wm.stepIdx].dwells[wm.dwellIdx];
        wm.tracker.addInterval(waitSince, now, 2, horizonS, [[wc.x, wc.z]], wd[2], wd[3], 'Outbound conveyor full', 'CONV_OUT_FULL');
      }
      runDwellOrAdvance(wm, now);
    }
  };

  const acrTargetForJob = (blk, jobType, sidx) => {
    let rackIdx, face, bayZ;
    if (jobType === 0) {
      const sl = skuAcrSlot[sidx];
      rackIdx = sl[1]; face = sl[2]; bayZ = sl[3];
    } else {
      [rackIdx, face, bayZ] = acrAuxSlotJS(blk, sidx);
    }
    return [rackIdx, face, bayZ, acrLaneForFaceJS(rackIdx, face)];
  };

  const pickAcrJobIdx = (blk, q) => {
    const qCnt = new Map();
    for (let i = 0; i < q.length; i++) {
      if (q[i][1] === 0) qCnt.set(q[i][2], (qCnt.get(q[i][2]) || 0) + 1);
    }
    const seenSku = new Set();
    let bestPrio = 99, bestUrg = Infinity, bestI = -1;
    for (let i = 0; i < q.length; i++) {
      const [rq, jt, sidx] = q[i];
      const [, , , lane] = acrTargetForJob(blk, jt, sidx);
      if (acrAisleLock[blk][lane] > 0) continue;
      let prio, urg;
      if (jt === 0) {
        if (seenSku.has(sidx)) continue;
        seenSku.add(sidx);
        const sk = liveSkus[sidx];
        const pastAcr = Math.max(0, sk.onOrder - (qCnt.get(sidx) || 1));
        urg = ((sk.onHand + pastAcr * sk.qtyBox) / sk.usage) * taktS - sk.goS;
        prio = 0;
      } else if (jt === 1) {
        prio = 1; urg = rq;
      } else {
        prio = 2; urg = rq;
      }
      if (prio < bestPrio || (prio === bestPrio && urg < bestUrg)) {
        bestPrio = prio; bestUrg = urg; bestI = i;
      }
    }
    return bestI;
  };

  const tryDispatchAcr = now => {
    for (let blk = 0; blk < 2; blk++) {
      const q = acrQueues[blk];
      while (q.length) {
        const vid = findFreeVeh(acrs, now, blk);
        if (vid < 0) break;
        const pickI = pickAcrJobIdx(blk, q);
        if (pickI < 0) break;
        const item = q.splice(pickI, 1)[0];
        const reqT = item[0], jobType = item[1], sidx = item[2], inCidx = item[3]; // 0=OUT, 1=HANC, 2=INB
        const v = acrs[vid];
        v.trips += 1; v.boxes += 1;
        const [rackIdx, face, bayZ, lane] = acrTargetForJob(blk, jobType, sidx);
        acrAisleLock[blk][lane] += 1;
        const isInb = jobType === 2;
        const doCharge = (v.trips % 3) === 0;
        const rt = buildAcrRouteCellsJS(blk, rackIdx, face, bayZ, isInb, acrHomeSlots[vid], doCharge);
        const seq = rt.seq, nSeq = seq.length;
        const travelTs = new Float64Array(nSeq);
        let totTr = 0;
        for (let k = 1; k < nSeq; k++) {
          const dt = cellDist(seq[k - 1], seq[k]) * acrSPerM;
          travelTs[k] = dt;
          totTr += dt;
        }
        const portDwell = Math.min(ACR_PORT_DWELL_S_JS, acrCycleS * 0.25);
        const chargeDwell = rt.chargeIdx >= 0 ? ACR_OPP_CHARGE_S_JS : 0.0;
        const turnTotalS = rt.needsTurn ? (2.0 * ACR_TURN_180_S_JS) : 0.0;
        const remCycle = Math.max(45.0, acrCycleS - totTr - portDwell - chargeDwell - turnTotalS);
        const shelfDwell = Math.min(125.0, remCycle);
        const homeSyncDwell = Math.max(0.0, remCycle - shelfDwell);
        const bLbl = blk === 1 ? 'B3' : 'B2';
        const steps = new Array(nSeq);
        if (isInb) {
          const tag = `IN#${sidx}`;
          for (let k = 0; k < nSeq; k++) {
            let stS, fc, ec, nt;
            if (k <= rt.portIdx) { stS = 1; fc = 0; ec = 0; nt = `${tag}→Enter`; }
            else if (k <= rt.bayIdx) { stS = 0; fc = 1; ec = 0; nt = `${tag}→R${rackIdx + 1}`; }
            else { stS = 1; fc = 0; ec = 0; nt = `${tag}→Home`; }
            const dwells = k === rt.portIdx
              ? [[portDwell, 3, 1, 0, `${tag} pick @Enter`, null, '', 0]]
              : (k === rt.bayIdx
                ? [[shelfDwell, 3, 1, 0, `${tag} put R${rackIdx + 1}`, null, '', 0]]
                : (rt.needsTurn && k === rt.turn1Idx
                  ? [[ACR_TURN_180_S_JS, 0, 1, 0, 'Turn 180° N→S', null, '', 0]]
                  : (rt.needsTurn && k === rt.turn2Idx
                    ? [[ACR_TURN_180_S_JS, 1, 0, 0, 'Turn 180° S→N', null, '', 0]]
                    : (k === rt.chargeIdx
                      ? [[chargeDwell, 4, 0, 0, `Charge ${Math.round(chargeDwell)}s @ACR ${bLbl}`, null, '', 0]]
                      : (k === nSeq - 1 && homeSyncDwell > 0.5 ? [[homeSyncDwell, 3, 0, 0, 'WCS turnaround', null, '', 0]] : null)))));
            let onArr = null;
            if (k === rt.portIdx && inCidx !== null) onArr = [EV_INBOUND_PICKED, inCidx];
            else if (k === rt.aisleExitIdx) onArr = [EV_ACR_AISLE_EXIT, [blk, lane]];
            steps[k] = { cid: seq[k], travelS: travelTs[k], state: stS, full: fc, empty: ec, note: nt, dwells, retPrio: false, onArrive: onArr };
          }
          startMover(v, steps, now, [EV_INBOUND_DONE, vid]);
        } else {
          if (jobType === 0) invDispatches.push([Math.round(now * 10) * 0.1, sidx, vehOff.ACR + vid, 0]);
          const tag = jobType === 1 ? `HANC#${sidx}` : liveSkus[sidx].partNo;
          for (let k = 0; k < nSeq; k++) {
            let stS, fc, ec, nt;
            if (k <= rt.bayIdx) { stS = 1; fc = 0; ec = 0; nt = `${tag}→R${rackIdx + 1}`; }
            else if (k <= rt.portIdx) { stS = 0; fc = 1; ec = 0; nt = `${tag}→Exit`; }
            else { stS = 1; fc = 0; ec = 0; nt = `${tag}→Home`; }
            const dwells = k === rt.bayIdx
              ? [[shelfDwell, 3, 1, 0, `${tag} lift R${rackIdx + 1}`, null, '', 0]]
              : (rt.needsTurn && k === rt.turn1Idx
                ? [[ACR_TURN_180_S_JS, 1, 0, 0, 'Turn 180° N→S', null, '', 0]]
                : (rt.needsTurn && k === rt.turn2Idx
                  ? [[ACR_TURN_180_S_JS, 0, 1, 0, 'Turn 180° S→N', null, '', 0]]
                  : (k === rt.portIdx
                    ? [[portDwell, 3, 1, 0, `${tag} drop @Exit`, [EV_ACR_CONV_DROP, [blk, reqT, jobType, sidx]], 'CONV_OUT_GATE', 0]]
                    : (k === rt.chargeIdx
                      ? [[chargeDwell, 4, 0, 0, `Charge ${Math.round(chargeDwell)}s @ACR ${bLbl}`, null, '', 0]]
                      : (k === nSeq - 1 && homeSyncDwell > 0.5 ? [[homeSyncDwell, 3, 0, 0, 'WCS turnaround', null, '', 0]] : null)))));
            const onArr = k === rt.aisleExitIdx ? [EV_ACR_AISLE_EXIT, [blk, lane]] : null;
            steps[k] = { cid: seq[k], travelS: travelTs[k], state: stS, full: fc, empty: ec, note: nt, dwells, retPrio: false, onArrive: onArr };
          }
          startMover(v, steps, now, [EV_ACR_RETURNED, vid]);
        }
      }
    }
  };

  // CTU Dispatch (1-to-1 + Sequential FIFO Depot)
  const tryDispatchCtu = now => {
    while (ctuReady.length) {
      const picked = ctuDepot.pickHead(now);
      if (!picked) break;
      const [vid, depotLane] = picked;
      let bestPos = 0, bestUrg = Infinity;
      for (let i = 0; i < ctuReady.length; i++) {
        const it = ctuReady[i];
        const skU = liveSkus[it[3]];
        const urg = ((skU.onHand + skU.inTransitDeliv * skU.qtyBox) / skU.usage) * taktS - skU.goS;
        if (urg < bestUrg) { bestUrg = urg; bestPos = i; }
      }
      const it = ctuReady.splice(bestPos, 1)[0];
      const reqT = it[1], sidx = it[3], outCidx = it[4], convReadyT = it[5] ?? now;
      ctuDepot.markDeparting(vid);
      const v = ctus[vid];
      v.trips += 1; v.boxes += 1;
      const sk = liveSkus[sidx];
      sk.inTransitDeliv += 1;
      const ctuGv = vehOff.CTU + vid;
      invDispatches.push([Math.round(now * 10) * 0.1, sidx, ctuGv, 1]);
      const { seq, stopPos } = buildRouteCells('CTU', [[sk.corr, [[sk.unit, sk.stdNum]]]], depotLane);
      const chgIdx = seq.indexOf(byName.CTU_CHARGE_C);
      const pt1Idx = seq.indexOf(byName.PT1_PICKUP);
      const stIdx = stopPos.get(`0|${sk.unit}|${sk.stdNum}`);
      const pt32Idx = seq.indexOf(byName.PT32_EMPTY);
      const xingAmmIdx = seq.indexOf(byName.XING_AMM);
      let downS = 0, downOnLine = false;
      if (ctuFailProb > 0 && rng() < ctuFailProb) {
        v.breakdowns += 1;
        downS = rngUniform(0.65, 1.35) * ctuEffMttr;
        downOnLine = rng() < 0.45;
      }
      const dm = new Map();
      if (ctuChargeS > 0) dm.set(chgIdx, [[ctuChargeS, 4, 0, 0, 'Charge 20s @C', null, '', 0]]);
      dm.set(pt1Idx, [[ctuPickS, 3, 1, 0, `${sk.partNo} pick`, [EV_CONV_PICKED, outCidx], `CONV_AT:${convReadyT.toFixed(3)}`, 0]]);
      if (downS > 0 && !downOnLine) dm.set(0, [[downS, 2, 0, 0, `CTU staging reset ${Math.round(downS)}s`, null, 'CTU_MINOR_STOP', 0]]);
      const stDwells = [];
      if (downS > 0 && downOnLine) stDwells.push([downS, 2, 1, 0, `CTU minor stop ${Math.round(downS)}s`, null, 'CTU_MINOR_STOP', 0]);
      stDwells.push([ctuSwapS, 3, 1, 1, `Swap 1-1 @ ${sk.unit} ${sk.std}`, [EV_SKU_DELIVER, [reqT, sidx, 0, ctuGv]], '', 0]);
      dm.set(stIdx, stDwells);
      dm.set(pt32Idx, [[ctuEmptyDropS, 3, 0, 1, 'Drop empty Oricon @ 32', [EV_PT32_DROP, sidx], '', 0]]);
      const cg = new Array(seq.length);
      for (let k = 0; k < seq.length; k++) {
        if (k < pt1Idx) cg[k] = [1, 0, 0, 'Bãi→C→1'];
        else if (k <= stIdx) cg[k] = [0, 1, 0, `→${sk.unit} ${sk.std}`];
        else if (k <= pt32Idx) cg[k] = [1, 0, 1, `Ret ${sk.unit}→32`];
        else cg[k] = [1, 0, 0, '→Bãi chờ CTU'];
      }
      const targetBkS = Math.max(60.0, sk.backS - 42.0);
      const steps = buildScaledSteps(seq, stIdx, stIdx, sk.goS, targetBkS, dm, cg, new Set([xingAmmIdx]), 0);
      startMover(v, steps, now, [EV_CTU_DEPOT_ENTER, vid], true, true);
    }
  };

  // AGV Staging & Dispatch (Max 3 distinct processes, 300s cutoff, 100s/box line dwell + Sequential FIFO Depot)
  const agvUrgencyJS = sidx => {
    const sk = liveSkus[sidx];
    return ((sk.onHand + sk.inTransitDeliv * sk.qtyBox) / sk.usage) * taktS - sk.goS;
  };
  const assignAgvPending = now => {
    for (const cn of ['UPPER', 'LOWER']) {
      if (agvPending[cn].length > 1) {
        agvPending[cn].sort((a, b) => (agvUrgencyJS(a[1]) - agvUrgencyJS(b[1])) || (a[0] - b[0]));
      }
    }
    for (let si = 0; si < agvStaging.length; si++) {
      const st = agvStaging[si];
      const q = agvPending[st.corr];
      let i = 0;
      while (i < q.length && st.items.length < agvMaxBatch) {
        const [reqT, sidx] = q[i];
        const sk = liveSkus[sidx];
        const pKey = `${sk.unit}|${sk.processK}`;
        if (st.usedProcs.has(pKey)) { i++; continue; }
        const candStart = Math.max(now, st.loaderFree);
        const candDone = candStart + agvLoadBoxS;
        if (candDone > st.startT + agvBatchWinS + 1e-9) break;
        q.splice(i, 1);
        sk.inTransitDeliv += 1;
        const v = agvs[st.vid];
        if (candStart > st.loaderFree + 1e-9) v.addInterval(st.loaderFree, candStart, 2, horizonS, [st.bayXy], st.items.length, 0, 'Wait batch window', 'AGV_BATCH_WAIT');
        v.addInterval(candStart, candDone, 3, horizonS, [st.bayXy], st.items.length + 1, 0, `Pick+Scan ${sk.partNo}`, '');
        invDispatches.push([Math.round(candStart * 10) * 0.1, sidx, vehOff.AGV + st.vid, 1]);
        st.items.push([reqT, sidx]);
        st.usedProcs.add(pKey);
        st.loaderFree = candDone;
        if (st.items.length === agvMaxBatch || candDone > st.departT) {
          st.departT = candDone;
          push(candDone, EV_AGV_DEPART, st.id);
        }
      }
    }
    while (true) {
      const picked = agvDepot.pickHead(now);
      if (!picked) break;
      const uLen = agvPending.UPPER.length, lLen = agvPending.LOWER.length;
      if (!uLen && !lLen) break;
      const corr = (uLen && (!lLen || agvUrgencyJS(agvPending.UPPER[0][1]) <= agvUrgencyJS(agvPending.LOWER[0][1]))) ? 'UPPER' : 'LOWER';
      const [vid, depotLane] = picked;
      const [, bayXy] = agvDepot.markStaging(vid);
      const v = agvs[vid];
      const [reqT, sidx] = agvPending[corr].shift();
      const sk = liveSkus[sidx];
      sk.inTransitDeliv += 1;
      const loadEnd = now + agvLoadBoxS;
      v.addInterval(now, loadEnd, 3, horizonS, [bayXy], 1, 0, `Pick+Scan ${sk.partNo}`, '');
      invDispatches.push([Math.round(now * 10) * 0.1, sidx, vehOff.AGV + vid, 1]);
      const stId = evSeq + 1;
      const stRec = { id: stId, vid, depotLane, bayXy, corr, startT: now, loaderFree: loadEnd, departT: Math.max(now + agvBatchWinS, loadEnd), items: [[reqT, sidx]], usedProcs: new Set([`${sk.unit}|${sk.processK}`]) };
      agvStaging.push(stRec);
      const q = agvPending[corr];
      let i = 0;
      while (i < q.length && stRec.items.length < agvMaxBatch) {
        const [rq2, s2] = q[i];
        const sk2 = liveSkus[s2];
        const pk2 = `${sk2.unit}|${sk2.processK}`;
        if (stRec.usedProcs.has(pk2)) { i++; continue; }
        const cStart = stRec.loaderFree, cDone = cStart + agvLoadBoxS;
        if (cDone > stRec.startT + agvBatchWinS + 1e-9) break;
        q.splice(i, 1);
        sk2.inTransitDeliv += 1;
        v.addInterval(cStart, cDone, 3, horizonS, [bayXy], stRec.items.length + 1, 0, `Pick+Scan ${sk2.partNo}`, '');
        invDispatches.push([Math.round(cStart * 10) * 0.1, s2, vehOff.AGV + vid, 1]);
        stRec.items.push([rq2, s2]);
        stRec.usedProcs.add(pk2);
        stRec.loaderFree = cDone;
      }
      if (stRec.items.length === agvMaxBatch || stRec.loaderFree > stRec.departT) stRec.departT = stRec.loaderFree;
      push(stRec.departT, EV_AGV_DEPART, stId);
    }
  };

  const executeAgvTrip = (now, stId) => {
    const mIdx = agvStaging.findIndex(s => s.id === stId);
    if (mIdx < 0) return;
    const st = agvStaging[mIdx];
    if (now + 1e-9 < st.departT) return;
    agvStaging.splice(mIdx, 1);
    const vid = st.vid, v = agvs[vid];
    agvDepot.markDeparting(vid);
    if (now > st.loaderFree + 1e-9) v.addInterval(st.loaderFree, now, 2, horizonS, [st.bayXy], st.items.length, 0, 'Wait batch cutoff', 'AGV_BATCH_WAIT');
    const items = st.items.slice().sort((a, b) => stationRouteOrderJS(liveSkus[a[1]].unit, liveSkus[a[1]].stdNum) - stationRouteOrderJS(liveSkus[b[1]].unit, liveSkus[b[1]].stdNum));
    const nb = items.length;
    v.trips += 1; v.boxes += nb;
    const firstSk = liveSkus[items[0][1]], lastSk = liveSkus[items[nb - 1][1]];
    const stopPairs = items.map(x => [liveSkus[x[1]].unit, liveSkus[x[1]].stdNum]);
    const { seq, stopPos } = buildRouteCells('AGV', [[firstSk.corr, stopPairs]], st.depotLane);
    const stopIndices = items.map(x => stopPos.get(`0|${liveSkus[x[1]].unit}|${liveSkus[x[1]].stdNum}`));
    const firstStIdx = stopIndices[0], lastStIdx = stopIndices[nb - 1];
    const xing33 = byName.XING_33;
    let xingRetIdx = seq.length - 1;
    for (let k = lastStIdx; k < seq.length; k++) { if (seq[k] === xing33) { xingRetIdx = k; break; } }
    const dm = new Map();
    const cargoAfter = new Map();
    let fullCnt = nb, emptyCnt = 0;
    const agvGv = vehOff.AGV + vid;
    for (let j = 0; j < nb; j++) {
      const [reqT, sidx] = items[j];
      const sPos = stopIndices[j], sk = liveSkus[sidx];
      let dl = dm.get(sPos);
      if (!dl) { dl = []; dm.set(sPos, dl); }
      dl.push([agvXyzDwellS, 3, fullCnt, emptyCnt, `Supply @ ${sk.unit} ${sk.std}`, [EV_SKU_DELIVER, [reqT, sidx, 1, agvGv]], '', 0]);
      fullCnt -= 1;
      dl.push([agvUtTravelS, fullCnt > 0 ? 0 : 1, fullCnt, emptyCnt, '→Under Table', null, '', 0.18]);
      dl.push([agvXyzDwellS, 3, fullCnt, emptyCnt + 1, 'Collect empty (Under Table)', null, '', 0.18]);
      emptyCnt += 1;
      cargoAfter.set(sPos, [fullCnt, emptyCnt]);
    }
    const lastDl = dm.get(seq.length - 1) || [];
    lastDl.push([agvChargeS, 4, 0, 0, 'Charge 20s @A (AGV)', null, '', 0]);
    dm.set(seq.length - 1, lastDl);
    const cg = new Array(seq.length);
    let curF = nb, curE = 0;
    for (let k = 0; k < seq.length; k++) {
      if (k <= firstStIdx) cg[k] = [0, curF, curE, `AGV(${nb}b)→${firstSk.unit} ${firstSk.std}`];
      else if (k <= lastStIdx) cg[k] = [curF > 0 ? 0 : 1, curF, curE, `AGV→next (${curF}f/${curE}e)`];
      else cg[k] = [1, 0, curE, '→AGV Charge A'];
      if (cargoAfter.has(k)) { [curF, curE] = cargoAfter.get(k); }
    }
    const agvTargetBkS = Math.max(60.0, lastSk.backS - 40.0);
    const steps = buildScaledSteps(seq, firstStIdx, lastStIdx, firstSk.goS, agvTargetBkS, dm, cg, new Set([xingRetIdx]));
    startMover(v, steps, now, [EV_AGV_DEPOT_ENTER, vid], true, true);
  };

  // AMM Dispatch (Upper HAN-CON <= ammMaxBatch Cellcon, 127s/cellcon)
  const tryDispatchAmm = now => {
    while (ammPending.length) {
      const vid = findFreeVeh(amms, now);
      if (vid < 0) break;
      ammPending.sort((a, b) => a[0] - b[0]);
      const earliestDl = ammPending[0][0];
      if (!(ammPending.length >= ammMaxBatch || now >= earliestDl - 1e-6)) break;
      const leadCorr = liveSkus[ammPending[0][2]].corr;
      const sameC = ammPending.filter(x => liveSkus[x[2]].corr === leadCorr);
      const otherC = ammPending.filter(x => liveSkus[x[2]].corr !== leadCorr);
      const chosen = sameC.length >= ammMaxBatch ? sameC.slice(0, ammMaxBatch) : sameC.concat(otherC.slice(0, ammMaxBatch - sameC.length));
      const chosenSet = new Set(chosen);
      ammPending = ammPending.filter(x => !chosenSet.has(x));
      const items = chosen.slice().sort((a, b) => {
        const ca = liveSkus[a[2]].corr === leadCorr ? 0 : 1;
        const cb = liveSkus[b[2]].corr === leadCorr ? 0 : 1;
        if (ca !== cb) return ca - cb;
        return stationRouteOrderJS(liveSkus[a[2]].unit, liveSkus[a[2]].stdNum) - stationRouteOrderJS(liveSkus[b[2]].unit, liveSkus[b[2]].stdNum);
      });
      const nb = items.length, v = amms[vid];
      v.trips += 1; v.boxes += nb;
      hanconRackLevel = Math.max(0, hanconRackLevel - 1);
      hanconRackMin = Math.min(hanconRackMin, hanconRackLevel);
      const corrGroups = [];
      for (const it of items) {
        const cIt = liveSkus[it[2]].corr;
        if (!corrGroups.length || corrGroups[corrGroups.length - 1][0] !== cIt) corrGroups.push([cIt, [it]]);
        else corrGroups[corrGroups.length - 1][1].push(it);
      }
      const corrStops = corrGroups.map(([cn, gis]) => [cn, gis.map(it => [liveSkus[it[2]].unit, liveSkus[it[2]].stdNum])]);
      const { seq, stopPos } = buildRouteCells('AMM', corrStops);
      const stopIndices = [];
      for (let g = 0; g < corrGroups.length; g++) {
        for (const it of corrGroups[g][1]) stopIndices.push(stopPos.get(`${g}|${liveSkus[it[2]].unit}|${liveSkus[it[2]].stdNum}`));
      }
      const firstSk = liveSkus[items[0][2]], lastSk = liveSkus[items[nb - 1][2]];
      const firstStIdx = stopIndices[0], lastStIdx = stopIndices[nb - 1];
      const ammChgIdx = seq.indexOf(byName.AMM_CHARGE_A);
      const cellPickIdx = byName.CELLCON_PICK !== undefined ? seq.indexOf(byName.CELLCON_PICK) : 0;
      const whTotalLoad = nb * ammWhLoadS;
      const whHancSwap = cellPickIdx > 0 ? Math.min(15.0, whTotalLoad * 0.35) : 0.0;
      const whCellPick = Math.max(0.0, whTotalLoad - whHancSwap);
      const dm = new Map();
      if (whHancSwap > 0) dm.set(0, [[whHancSwap, 3, 0, 1, 'Pull empty HAN-CON @ HAN_C棚', null, '', 0]]);
      if (whCellPick > 0) dm.set(cellPickIdx, [[whCellPick, 3, nb, 0, `Pick ${nb} Cellcon @ 4 CELL-CON`, null, '', 0]]);
      let fullCnt = nb, emptyCnt = 0;
      const matsReturned = [];
      const cargoAfter = new Map();
      const ammGv = vehOff.AMM + vid;
      for (let j = 0; j < nb; j++) {
        const [, reqT, sidx] = items[j];
        const sk = liveSkus[sidx], sPos = stopIndices[j];
        invDispatches.push([Math.round(now * 10) * 0.1, sidx, ammGv, 1]);
        let dl = dm.get(sPos);
        if (!dl) { dl = []; dm.set(sPos, dl); }
        dl.push([ammOpenLidS, 3, fullCnt, emptyCnt, 'Open HAN-CON lid (12s)', null, '', 0]);
        dl.push([ammCollectS, 3, fullCnt, emptyCnt + 1, `Collect empty Cellcon (${sk.cellconMat})`, null, '', 0]);
        emptyCnt += 1;
        dl.push([ammSupplyS, 3, fullCnt, emptyCnt, `Supply ${sk.partNo} (On Table)`, [EV_SKU_DELIVER, [reqT, sidx, 2, ammGv]], '', 0]);
        fullCnt -= 1;
        matsReturned.push(sk.cellconMat || 'P');
        cargoAfter.set(sPos, [fullCnt, emptyCnt]);
      }
      const chgDl = dm.get(ammChgIdx) || [];
      chgDl.push([ammChargeS, 4, 0, emptyCnt, 'Charge 20s @A (AMM)', null, '', 0]);
      dm.set(ammChgIdx, chgDl);
      const dropDl = dm.get(seq.length - 1) || [];
      dropDl.push([nb * ammWhDropS, 3, 0, emptyCnt, 'Drop/sort empty HAN-CON', null, '', 0]);
      dm.set(seq.length - 1, dropDl);
      const cg = new Array(seq.length);
      let curF = nb, curE = 0;
      for (let k = 0; k < seq.length; k++) {
        if (k < cellPickIdx) cg[k] = [1, 0, 1, '空HAN-C→4 giá CELL-CON'];
        else if (k <= firstStIdx) cg[k] = [0, curF, curE, `AMM(${nb}c)→${firstSk.unit} ${firstSk.std}`];
        else if (k <= lastStIdx) cg[k] = [curF > 0 ? 0 : 1, curF, curE, `AMM→next (${curF}f/${curE}e)`];
        else cg[k] = [1, 0, curE, '→AMM Charge A & HAN_C棚'];
        if (cargoAfter.has(k)) { [curF, curE] = cargoAfter.get(k); }
      }
      const steps = buildScaledSteps(seq, firstStIdx, lastStIdx, firstSk.goS, lastSk.backS, dm, cg, null);
      startMover(v, steps, now, [EV_AMM_FREE, [vid, matsReturned]]);
    }
  };

  const fireSkuOrder = (sk, now) => {
    sk.onOrder += 1;
    invOrders.push([Math.round(now * 10) * 0.1, sk.idx]);
    if (sk.modeIdx === 0) {
      acrQueues[skuAcrSlot[sk.idx][0]].push([now, 0, sk.idx, null]);
    } else if (sk.modeIdx === 1) {
      agvPending[sk.corr].push([now, sk.idx]);
    } else {
      const tte = (sk.onHand / sk.usage) * taktS;
      const estSvc = ammMaxBatch * (ammWhLoadS + ammOpenLidS + ammCollectS + ammSupplyS) + sk.goS + ammSafetyS + 2.0 * taktS;
      const dl = Math.max(now, now + tte - estSvc);
      ammPending.push([dl, now, sk.idx]);
      push(dl, EV_AMM_DEADLINE, null);
      cellconSinceHancon += 1;
      if (cellconSinceHancon >= 6) {
        cellconSinceHancon -= 6;
        acrQueues[0].push([now, 1, hanconSupplied, null]);
      }
    }
  };

  // Cold-start interleaved Wave-1 orders if init_stock_mode !== 'steady'
  if (initStockMode !== 'steady') {
    const buckets = UNITS_ORDER_JS.map(u => skusByUnit[u]);
    const maxLen = Math.max(...buckets.map(b => b.length));
    const interleaved = [];
    for (let i = 0; i < maxLen; i++) {
      for (const b of buckets) { if (i < b.length) interleaved.push(b[i]); }
    }
    while (true) {
      let fired = false;
      for (let i = 0; i < interleaved.length; i++) {
        const sk = interleaved[i];
        if (sk.onHand + sk.onOrder * sk.qtyBox <= sk.rop + 1e-9) { fireSkuOrder(sk, 0.0); fired = true; }
      }
      if (!fired) break;
    }
    tryDispatchAcr(0.0); tryDispatchCtu(0.0); assignAgvPending(0.0); tryDispatchAmm(0.0);
  }
  push(taktS, EV_TICK, 1);

  // Main discrete-event loop
  while (pq.length) {
    const ev = pq.pop();
    const now = ev[0], kind = ev[2], pl = ev[3];
    if (now > horizonS + 1e-6) break;

    if (kind === EV_MOVER_ARRIVE) {
      const [m, pCid, cCid, sIdx] = pl;
      m.currCell = cCid; m.stepIdx = sIdx; m.dwellIdx = 0;
      releaseCell(pCid, m, now);
      if (ctuDepot.bayToRc.has(pCid)) ctuDepot.onBayReleased(pCid, m.tracker.vid, now, EV_CTU_DEPOT_ARRIVED);
      else if (agvDepot.bayToRc.has(pCid)) agvDepot.onBayReleased(pCid, m.tracker.vid, now, EV_AGV_DEPOT_ARRIVED);
      const onArr = m.steps[sIdx].onArrive;
      if (onArr) push(now, onArr[0], onArr[1]);
      runDwellOrAdvance(m, now);
    } else if (kind === EV_MOVER_DWELL) {
      runDwellOrAdvance(pl, now);
    } else if (kind === EV_START_DELAYED) {
      startMover(pl[0], pl[1], now, pl[2]);
    } else if (kind === EV_ACR_AISLE_EXIT) {
      const [blkEx, laneEx] = pl;
      if (acrAisleLock[blkEx][laneEx] > 0) acrAisleLock[blkEx][laneEx] -= 1;
      tryDispatchAcr(now);
    } else if (kind === EV_INBOUND_PICKED) {
      if (pl !== null && pl < convItems.length) convItems[pl][3] = Math.round(now * 10);
    } else if (kind === EV_TICK) {
      const tickNo = pl;
      const shortUnits = new Set();
      for (let i = 0; i < nSkus; i++) {
        const sk = liveSkus[i];
        const prev = sk.onHand;
        sk.onHand -= sk.usage;
        if (prev > 1e-9) {
          const bBef = Math.ceil(prev / sk.qtyBox - 1e-9);
          const bAft = Math.ceil(Math.max(0, sk.onHand) / sk.qtyBox - 1e-9);
          if (bAft < bBef) opSwaps.push([sk.modeIdx, Math.round(now * 10), stCodeOfSku[i]]);
        }
        if (sk.onHand < -1e-9) {
          shortUnits.add(sk.unit);
          sk.stockoutEvents += 1;
          if (now <= shiftS + 1e-6) day1Stops += 1; else day2to5Stops += 1;
          if (firstStopS === null) {
            firstStopS = now;
            firstStopInfo = `${sk.mode}: ${sk.partNo} @ ${sk.unit} ${sk.std}`;
          }
          if (invStockouts.length < 5000) invStockouts.push([Math.round(now * 10) * 0.1, i]);
          if (stockoutLog.length < 50) stockoutLog.push({ t: Math.round(now * 10) * 0.1, mode: sk.mode, part_no: sk.partNo, unit: sk.unit, std: sk.std });
          sk.onHand = 0.0;
        }
        while (sk.onHand + sk.onOrder * sk.qtyBox <= sk.rop + 1e-9) fireSkuOrder(sk, now);
      }
      if (tickNo <= machinesPerShift) { for (const su of shortUnits) day1Missed[su] += 1; }
      tryDispatchAcr(now); tryDispatchCtu(now); assignAgvPending(now); tryDispatchAmm(now);
      if (tickNo < totalTicks) push((tickNo + 1) * taktS, EV_TICK, tickNo + 1);
    } else if (kind === EV_INBOUND_ARR) {
      const [blkIn, idxIn] = pl;
      const inKind = blkIn === 1 ? 2 : 3;
      const inCidx = convItems.length;
      convItems.push([inKind, Math.round(Math.max(0, now - 97) * 10), Math.round(now * 10), Math.round((horizonS + 60) * 10), idxIn]);
      acrQueues[blkIn].push([now, 2, idxIn, inCidx]);
      tryDispatchAcr(now);
    } else if (kind === EV_INBOUND_DONE) {
      tryDispatchAcr(now);
    } else if (kind === EV_ACR_CONV_DROP) {
      const [visBlk, reqT, jobType, sidx] = pl;
      const outKind = jobType === 1 ? 5 : (visBlk === 1 ? 0 : 1);
      const outCidx = convItems.length;
      const readyT = now + convTotalS;
      convItems.push([outKind, Math.round(now * 10), Math.round(readyT * 10), Math.round((horizonS + 60) * 10), sidx]);
      if (jobType === 1) {
        push(readyT, EV_CONV_READY, [reqT, jobType, sidx, outCidx, readyT]);
      } else {
        const preLead = Math.min(convTotalS, CTU_CONVEYOR_PRECALL_S_JS);
        push(readyT - preLead, EV_CONV_READY, [reqT, jobType, sidx, outCidx, readyT]);
      }
    } else if (kind === EV_ACR_RETURNED) {
      tryDispatchAcr(now);
    } else if (kind === EV_CONV_READY) {
      if (pl[1] === 1) {
        // HAN-CON flows directly down AMS East conveyor into CELL-入庫 & HAN_C棚 (no CTU)
        const outCidx = pl[3];
        if (outCidx !== null && outCidx < convItems.length) convItems[outCidx][3] = Math.round(now * 10);
        if (convOutCount > 0) convOutCount -= 1;
        wakeConvOutWaiter(now);
        push(now, EV_HANCON_DELIV, null);
      } else {
        ctuReady.push([now, pl[0], pl[1], pl[2], pl[3], pl[4]]);
        tryDispatchCtu(now);
      }
    } else if (kind === EV_CONV_PICKED) {
      if (pl !== null && pl < convItems.length) convItems[pl][3] = Math.round(now * 10);
      if (convOutCount > 0) convOutCount -= 1;
      wakeConvOutWaiter(now);
    } else if (kind === EV_PT32_DROP) {
      convItems.push([4, Math.round(Math.max(0, now - ctuEmptyDropS) * 10), Math.round(now * 10), Math.round((now + 45) * 10), pl]);
    } else if (kind === EV_CTU_DEPOT_ENTER) {
      ctuDepot.beginReturnEntry(pl, now, EV_CTU_DEPOT_ARRIVED);
    } else if (kind === EV_CTU_DEPOT_ARRIVED) {
      ctuDepot.onStepArrived(pl[0], pl[1], pl[2], now, EV_CTU_DEPOT_ARRIVED, tryDispatchCtu);
    } else if (kind === EV_CTU_FREE) {
      tryDispatchCtu(now);
    } else if (kind === EV_HANCON_DELIV) {
      hanconSupplied += 1;
      hanconRackLevel = Math.min(hanconRackCap, hanconRackLevel + 1);
    } else if (kind === EV_AGV_DEPART) {
      executeAgvTrip(now, pl);
    } else if (kind === EV_AGV_DEPOT_ENTER) {
      agvDepot.beginReturnEntry(pl, now, EV_AGV_DEPOT_ARRIVED);
    } else if (kind === EV_AGV_DEPOT_ARRIVED) {
      agvDepot.onStepArrived(pl[0], pl[1], pl[2], now, EV_AGV_DEPOT_ARRIVED, assignAgvPending);
    } else if (kind === EV_AGV_FREE) {
      assignAgvPending(now);
    } else if (kind === EV_AMM_DEADLINE) {
      tryDispatchAmm(now);
    } else if (kind === EV_AMM_FREE) {
      const matsRet = Array.isArray(pl) ? (pl[1] || []) : [];
      let packedCnt = 0;
      for (let mi = 0; mi < matsRet.length; mi++) {
        const m = matsRet[mi] === 'S' ? 'S' : 'P';
        cellconEmptyBuf[m] += 1;
        if (cellconEmptyBuf[m] >= 6) {
          cellconEmptyBuf[m] -= 6;
          hanconSortedFull[m] += 1;
          packedCnt += 1;
        }
      }
      if (packedCnt === 0) {
        hanconBaffaRecycled += 1;
        hanconRackLevel = Math.min(hanconRackCap, hanconRackLevel + 1);
      } else if (packedCnt > 1) {
        hanconRackLevel = Math.max(0, hanconRackLevel - (packedCnt - 1));
        hanconRackMin = Math.min(hanconRackMin, hanconRackLevel);
      }
      tryDispatchAmm(now);
    } else if (kind === EV_SKU_DELIVER) {
      const [, sidx, modeIdx, gVidx] = pl;
      const sk = liveSkus[sidx];
      if (firstDelivT[sidx] === null) firstDelivT[sidx] = now;
      sk.onHand += sk.qtyBox;
      sk.onOrder -= 1;
      if ((modeIdx === 0 || modeIdx === 1) && sk.inTransitDeliv > 0) sk.inTransitDeliv -= 1;
      invDeliveries.push([Math.round(now * 10) * 0.1, sidx, gVidx, Math.round(sk.onHand * 100) * 0.01]);
      const scI = stCodeOfSku[sidx];
      if (modeIdx === 0) {
        vSwaps.push([0, Math.round(Math.max(0, now - ctuSwapS) * 10), Math.round(now * 10), scI, gVidx]);
      } else if (modeIdx === 1) {
        vSwaps.push([1, Math.round(Math.max(0, now - agvXyzDwellS) * 10), Math.round(now * 10), scI, gVidx]);
        vSwaps.push([2, Math.round((now + agvUtTravelS) * 10), Math.round((now + agvUtTravelS + agvXyzDwellS) * 10), scI, gVidx]);
      } else {
        const tMid = Math.max(0, now - ammSupplyS), tBeg = Math.max(0, tMid - ammCollectS);
        vSwaps.push([3, Math.round(tBeg * 10), Math.round(tMid * 10), scI, gVidx]);
        vSwaps.push([4, Math.round(tMid * 10), Math.round(now * 10), scI, gVidx]);
      }
    }
  }

  // Flush trailing blocked states up to horizonS
  for (const [wm, waitSince] of convOutWaiters) {
    if (waitSince < horizonS && wm.currCell >= 0) {
      const wc = cells[wm.currCell];
      const wd = wm.steps[wm.stepIdx].dwells[wm.dwellIdx];
      wm.tracker.addInterval(waitSince, horizonS, 2, horizonS, [[wc.x, wc.z]], wd[2], wd[3], 'Outbound conveyor full', 'CONV_OUT_FULL');
    }
  }
  for (const m of activeMovers) {
    if (m.blockedSince !== null && m.blockedSince < horizonS) {
      m.tracker.addInterval(m.blockedSince, horizonS, 2, horizonS, [m.blockedPos], m.blockedFull, m.blockedEmpty, `${m.blockedCause} wait`, m.blockedCause);
    }
  }
  for (const st of agvStaging) {
    if (st.loaderFree < horizonS) agvs[st.vid].addInterval(st.loaderFree, horizonS, 2, horizonS, [st.bayXy], st.items.length, 0, 'Wait batch cutoff', 'AGV_BATCH_WAIT');
  }

  // Finalize vehicles, utilization, doorway & blocking summary
  const fleetGroups = { ACR: acrs, CTU: ctus, AGV: agvs, AMM: amms };
  const utilPct = {};
  const statesPct = {};
  const vehTraces = [];
  for (const fn of FLEETS) {
    const flist = fleetGroups[fn];
    const totals = [0, 0, 0, 0, 0, 0];
    for (const v of flist) {
      const act = v.finalizeIdle(horizonS);
      for (let s = 0; s < 6; s++) totals[s] += v.busyS[s];
      const vPct = {};
      for (let s = 0; s < 6; s++) vPct[STATES[s]] = Number(((v.busyS[s] / horizonS) * 100).toFixed(1));
      vehTraces.push({ id: v.vid, fleet: v.fleet, home: v.home, pct: vPct, util: Number(((act / horizonS) * 100).toFixed(1)), segs: v.exportedSegs() });
    }
    const denom = flist.length * horizonS;
    const fObj = {};
    for (let s = 0; s < 6; s++) fObj[STATES[s]] = Number(((totals[s] / denom) * 100).toFixed(2));
    statesPct[fn] = fObj;
    utilPct[fn] = Number((100.0 - fObj.Idle).toFixed(1));
  }

  const cOut = cells[byName.SHUTTER_OUT_DOOR];
  const cRet = cells[byName.SHUTTER_RET_DOOR];
  const doorH = Number((((cOut.passages + cRet.passages) / (horizonS / 3600.0))).toFixed(1));
  const dTimes = cOut.passageTimes.concat(cRet.passageTimes).sort((a, b) => a - b);
  let doorPeak = 0, dLeft = 0;
  for (let r = 0; r < dTimes.length; r++) {
    while (dTimes[r] - dTimes[dLeft] > 3600.0) dLeft++;
    if (r - dLeft + 1 > doorPeak) doorPeak = r - dLeft + 1;
  }

  const blkSummary = summarizeBlockingJS(fleetGroups, simNet.all_causes, horizonS, nShifts);
  const lineReadyS = {};
  let allReadyS = 0;
  for (const u of UNITS_ORDER_JS) {
    if (initStockMode === 'zero') {
      let mx = 0;
      for (const sk of skusByUnit[u]) {
        const dt = firstDelivT[sk.idx] !== null ? firstDelivT[sk.idx] : shiftS;
        if (dt > mx) mx = dt;
      }
      lineReadyS[u] = Number(mx.toFixed(1));
      if (mx > allReadyS) allReadyS = mx;
    } else {
      lineReadyS[u] = 0.0;
    }
  }
  let stopsTotal = 0, shortSkusCnt = 0;
  for (let i = 0; i < nSkus; i++) {
    stopsTotal += liveSkus[i].stockoutEvents;
    if (liveSkus[i].stockoutEvents > 0) shortSkusCnt += 1;
  }
  const elapsedS = Number(((performance.now() - tStartMs) / 1000).toFixed(2));
  const totalVeh = nAcr + nCtu + nAgv + nAmm;
  const trace = {
    _unpacked: true,
    label: `Tùy chỉnh (${totalVeh} xe: ${nAcr} ACR · ${nCtu} CTU · ${nAgv} AGV · ${nAmm} AMM)`,
    horizon_s: horizonS,
    n_shifts: nShifts,
    shift_s: shiftS,
    machines_per_shift: machinesPerShift,
    takt_s: taktS,
    init_stock_mode: initStockMode,
    rack_policy: rackPolicy,
    pull_trigger_mode: pullTriggerMode,
    formula_params: {
      ctu_avail: ctuAvail,
      conv_s: convTotalS,
      amm_max_batch: ammMaxBatch,
      agv_batch_win_s: agvBatchWinS,
    },
    startup: { line_ready_s: lineReadyS, all_lines_ready_s: Number(allReadyS.toFixed(1)), day1_missed_machines: day1Missed, day1_stops: day1Stops, day2to5_stops: day2to5Stops, short_skus_cnt: shortSkusCnt },
    pre_dispatches_per_day: 0,
    fleet_counts: { ACR: nAcr, CTU: nCtu, AGV: nAgv, AMM: nAmm },
    first_stop_s: firstStopS !== null ? Number(firstStopS.toFixed(1)) : null,
    first_stop_info: firstStopInfo,
    stockouts: stockoutLog,
    door_passages_h: doorH,
    door_peak_h: doorPeak,
    blocked_summary: blkSummary,
    vehicles: vehTraces,
    inv: { sku_cfg: invSkuCfg, orders: invOrders, dispatches: invDispatches, deliveries: invDeliveries, stockouts: invStockouts },
    conv_items: convItems,
    v_swaps: vSwaps,
    op_swaps: opSwaps,
  };
  const summary = {
    fleet: { ACR: nAcr, CTU: nCtu, AGV: nAgv, AMM: nAmm },
    total_vehicles: totalVeh,
    agv_capex_usd: nAgv * 8857,
    util_pct: utilPct,
    states_pct: statesPct,
    stops: { mean_total: stopsTotal, seeds_with_stop: stopsTotal > 0 ? 1 : 0, n_seeds: 1 },
    doorway: { passages_per_h: doorH, peak_passages_per_h: doorPeak },
    aux: {
      hancon_supplied_per_shift: Number((hanconSupplied / nShifts).toFixed(2)),
      hancon_rack_min_boxes: hanconRackMin,
      hancon_baffa_recycled_per_shift: Number((hanconBaffaRecycled / nShifts).toFixed(2)),
      hancon_sorted_p_per_shift: Number((hanconSortedFull.P / nShifts).toFixed(2)),
      hancon_sorted_s_per_shift: Number((hanconSortedFull.S / nShifts).toFixed(2)),
    },
  };
  return { elapsed_s: elapsedS, summary, trace };
}

// ---------------------------------------------------------------------------
// Interactive What-If Fleet Simulator (100% In-Browser, Zero CLI for End Users)
// ---------------------------------------------------------------------------
const WHATIF_BOUNDS = {
  n_acr: { min: 6, max: 22, baseB: 14 },
  n_ctu: { min: 15, max: 35, baseB: 27 },
  n_agv: { min: 10, max: 25, baseB: 16 },
  n_amm: { min: 1, max: 4, baseB: 2 },
};

const WHATIF_PRESETS = {
  A: { key: '4line_lean', n_acr: 9, n_ctu: 25, n_agv: 15, n_amm: 2, inbound: 0, ctu_avail: 1.0, init_stock_mode: 'steady', rack_policy: 'flexible', pull_trigger_mode: 'box_place', amm_max_batch: 5, conv_s: 194 },
  B: { key: '4line_recommended', n_acr: 14, n_ctu: 27, n_agv: 16, n_amm: 2, inbound: 300, ctu_avail: 0.95, init_stock_mode: 'steady', rack_policy: 'flexible', pull_trigger_mode: 'box_place', amm_max_batch: 5, conv_s: 194 },
  C: { key: '4line_robust', n_acr: 18, n_ctu: 30, n_agv: 17, n_amm: 2, inbound: 516, ctu_avail: 0.90, init_stock_mode: 'steady', rack_policy: 'flexible', pull_trigger_mode: 'box_place', amm_max_batch: 5, conv_s: 194 },
};

const whatIfState = {
  n_acr: 14, n_ctu: 27, n_agv: 16, n_amm: 2,
  inbound: 300, ctu_avail: 0.95, init_stock_mode: 'steady', rack_policy: 'flexible', pull_trigger_mode: 'box_place', amm_max_batch: 5, conv_s: 194,
  n_shifts: 1,
};

let whatIfDirty = false;
let browserSimBusy = false;
let browserSimSnapshot = null; // { sig, elapsed_s, summary, n_shifts }
let whatIfDebounceTimer = null;
let whatIfShellLang = '';

function whatIfSignature(st) {
  return [
    st.n_acr, st.n_ctu, st.n_agv, st.n_amm,
    st.inbound, st.ctu_avail, st.init_stock_mode, st.rack_policy || 'flexible', st.pull_trigger_mode || 'box_place',
    st.amm_max_batch, st.conv_s, st.n_shifts,
  ].join('|');
}

function activeWhatIfPreset(st) {
  for (const [k, p] of Object.entries(WHATIF_PRESETS)) {
    if (
      st.n_acr === p.n_acr && st.n_ctu === p.n_ctu && st.n_agv === p.n_agv && st.n_amm === p.n_amm &&
      st.inbound === p.inbound && Math.abs(st.ctu_avail - p.ctu_avail) < 0.001 &&
      st.init_stock_mode === p.init_stock_mode && (st.rack_policy || 'flexible') === p.rack_policy &&
      (st.pull_trigger_mode || 'box_place') === p.pull_trigger_mode &&
      st.amm_max_batch === p.amm_max_batch && Math.abs(st.conv_s - p.conv_s) < 0.5
    ) return k;
  }
  return '';
}

function collectReportRecords() {
  if (!DES_REPORT) return [];
  const out = [];
  const pushArr = arr => {
    if (!Array.isArray(arr)) return;
    for (const r of arr) {
      if (r && r.fleet && r.params && r.util_pct) out.push(r);
    }
  };
  pushArr(DES_REPORT.packages);
  if (DES_REPORT.grids) { for (const arr of Object.values(DES_REPORT.grids)) pushArr(arr); }
  if (DES_REPORT.sensitivity) { for (const arr of Object.values(DES_REPORT.sensitivity)) pushArr(arr); }
  return out;
}

function findExactDesRecord(st) {
  const recs = collectReportRecords();
  for (const r of recs) {
    const f = r.fleet, p = r.params;
    if (f.ACR !== st.n_acr || f.CTU !== st.n_ctu || f.AGV !== st.n_agv || f.AMM !== st.n_amm) continue;
    const inb = Number(p.inbound_boxes_shift || 0);
    const ctuA = Number(p.ctu_availability ?? 1.0);
    const initM = p.init_stock_mode || 'steady';
    const rackP = p.rack_policy || (p.rigid_buffers ? 'rigid_3_2' : 'flexible');
    const stRackP = st.rack_policy || 'flexible';
    const pullM = p.pull_trigger_mode || 'box_place';
    const stPullM = st.pull_trigger_mode || 'box_place';
    const ammB = Number(p.amm_max_batch ?? 5);
    const convS = Number(p.conv_total_s ?? 194);
    const convCap = Number(p.conv_out_capacity ?? 20);
    if (
      Math.abs(inb - st.inbound) <= 1.0 && Math.abs(ctuA - st.ctu_avail) <= 0.005 &&
      initM === st.init_stock_mode && rackP === stRackP && pullM === stPullM && ammB === st.amm_max_batch && Math.abs(convS - st.conv_s) <= 1.0 &&
      convCap === 20 && !p.acr_block_split &&
      Math.abs(Number(p.agv_xyz_dwell_s ?? 43) - 43) < 0.5 && Math.abs(Number(p.agv_rt_delta_m ?? 0)) < 0.5 &&
      Math.abs(Number(p.ctu_charge_s ?? 20) - 20) < 0.5 && p.ctu_use_excel_speed !== false &&
      Math.abs(Number(p.amm_wh_load_per_box_s ?? 35) - 35) < 0.5 && !p.amm_lid_per_stop && p.include_hancon_supply !== false
    ) return r;
  }
  return null;
}

function executeInBrowserSimNow() {
  if (!DES_TRACES || !DES_TRACES.sim_net || !DES_TRACES.sku_sim) return null;
  const sig = whatIfSignature(whatIfState);
  if (browserSimSnapshot && browserSimSnapshot.sig === sig && DES_TRACES.scenarios.custom_live) {
    return browserSimSnapshot;
  }
  const res = runBrowserDES(whatIfState);
  browserSimSnapshot = { sig, elapsed_s: res.elapsed_s, summary: res.summary, n_shifts: whatIfState.n_shifts };
  const tot = whatIfState.n_acr + whatIfState.n_ctu + whatIfState.n_agv + whatIfState.n_amm;
  SCENARIO_LABELS.vi.custom_live = `Tùy chỉnh (${tot} xe: ${whatIfState.n_acr} ACR · ${whatIfState.n_ctu} CTU · ${whatIfState.n_agv} AGV · ${whatIfState.n_amm} AMM)`;
  SCENARIO_LABELS.ja.custom_live = `カスタム構成（${tot}台：ACR ${whatIfState.n_acr}・CTU ${whatIfState.n_ctu}・AGV ${whatIfState.n_agv}・AMM ${whatIfState.n_amm}）`;
  DES_TRACES.scenarios.custom_live = res.trace;
  if (!SCENARIO_KEYS.includes('custom_live')) SCENARIO_KEYS.unshift('custom_live');
  populateScenarioSelect();
  return browserSimSnapshot;
}

function scheduleAutoBrowserSim() {
  if (whatIfDebounceTimer) { clearTimeout(whatIfDebounceTimer); whatIfDebounceTimer = null; }
  if (findExactDesRecord(whatIfState)) return;
  if (browserSimSnapshot && browserSimSnapshot.sig === whatIfSignature(whatIfState)) return;
  whatIfDebounceTimer = setTimeout(() => {
    whatIfDebounceTimer = null;
    if (findExactDesRecord(whatIfState)) return;
    browserSimBusy = true;
    updateWhatIfView();
    requestAnimationFrame(() => {
      try {
        executeInBrowserSimNow();
      } finally {
        browserSimBusy = false;
        updateWhatIfView();
      }
    });
  }, 260);
}

async function applyWhatIfToCurrentSim() {
  if (whatIfDebounceTimer) { clearTimeout(whatIfDebounceTimer); whatIfDebounceTimer = null; }
  whatIfDirty = false;
  const presetKey = activeWhatIfPreset(whatIfState);
  if (presetKey && WHATIF_PRESETS[presetKey] && (WHATIF_PRESETS[presetKey].key in DES_SCENARIO_GZ_B64)) {
    await loadScenario(WHATIF_PRESETS[presetKey].key);
    return;
  }
  // Exact match for Day-1 init0/init1, Fast-11 rack policies, or Hanazaki pull trigger variants on Phương án B (59 xe)
  const rp = whatIfState.rack_policy || 'flexible';
  const pm = whatIfState.pull_trigger_mode || 'box_place';
  if (whatIfState.n_acr === 14 && whatIfState.n_ctu === 27 && whatIfState.n_agv === 16 && whatIfState.n_amm === 2 && whatIfState.inbound === 300 && Math.abs(whatIfState.ctu_avail - 0.95) < 0.001 && whatIfState.amm_max_batch === 6 && whatIfState.conv_s === 194) {
    if (pm === 'box_place' && rp === 'flexible' && whatIfState.init_stock_mode === 'zero' && ('4line_rec_init0' in DES_SCENARIO_GZ_B64)) { await loadScenario('4line_rec_init0'); return; }
    if (pm === 'box_place' && rp === 'flexible' && whatIfState.init_stock_mode === 'one_box' && ('4line_rec_init1' in DES_SCENARIO_GZ_B64)) { await loadScenario('4line_rec_init1'); return; }
    if (pm === 'box_place' && whatIfState.init_stock_mode === 'steady' && rp === 'three_tier_only' && whatIfState.n_shifts === 1) { await loadScenario('fast11_three_tier'); return; }
    if (pm === 'box_place' && whatIfState.init_stock_mode === 'steady' && rp === 'rigid_3_2' && whatIfState.n_shifts === 1) { await loadScenario('fast11_rigid'); return; }
    if (pm === 'box_place_1box' && whatIfState.init_stock_mode === 'steady' && rp === 'flexible' && whatIfState.n_shifts === 1) { await loadScenario('pull_box_place_1box'); return; }
    if (pm === 'legacy_piece' && whatIfState.init_stock_mode === 'steady' && rp === 'flexible' && whatIfState.n_shifts === 1) { await loadScenario('pull_legacy_piece'); return; }
  }
  executeInBrowserSimNow();
  if (DES_TRACES.scenarios.custom_live) {
    await loadScenario('custom_live');
  }
}

async function openWhatIfInView(targetView) {
  browserSimBusy = true;
  updateWhatIfView();
  await new Promise(r => requestAnimationFrame(r));
  try {
    await applyWhatIfToCurrentSim();
  } finally {
    browserSimBusy = false;
  }
  activateMainTab(document.getElementById(targetView === '2d' ? 'tab-2d' : 'tab-3d'), false);
}

function evaluateWhatIf(st) {
  const sig = whatIfSignature(st);
  if (browserSimSnapshot && browserSimSnapshot.sig === sig && browserSimSnapshot.summary) {
    const s = browserSimSnapshot.summary;
    const stMean = Number(s.stops ? s.stops.mean_total : 0);
    const maxU = Math.max(s.util_pct.ACR, s.util_pct.CTU, s.util_pct.AGV, s.util_pct.AMM);
    const severity = stMean > 0.01 ? 'crit' : ((maxU > 80.5 || st.n_amm < 2) ? 'warn' : 'ok');
    return {
      source: 'live',
      elapsed_s: browserSimSnapshot.elapsed_s,
      n_shifts: browserSimSnapshot.n_shifts,
      util: { ...s.util_pct },
      blocked: {
        ACR: Number((s.states_pct && s.states_pct.ACR && s.states_pct.ACR.Blocked) || 0),
        CTU: Number((s.states_pct && s.states_pct.CTU && s.states_pct.CTU.Blocked) || 0),
        AGV: Number((s.states_pct && s.states_pct.AGV && s.states_pct.AGV.Blocked) || 0),
        AMM: Number((s.states_pct && s.states_pct.AMM && s.states_pct.AMM.Blocked) || 0),
      },
      stops_mean: stMean,
      stops_seeds: s.stops ? `${s.stops.seeds_with_stop}/${s.stops.n_seeds}` : '0/1',
      door_h: Number(s.doorway ? s.doorway.passages_per_h : 203.6),
      door_peak: Number(s.doorway ? s.doorway.peak_passages_per_h : 230),
      agv_usd: st.n_agv * 8857,
      severity,
    };
  }

  const exact = findExactDesRecord(st);
  if (exact) {
    const stMean = Number(exact.stops ? exact.stops.mean_total : 0);
    const maxU = Math.max(exact.util_pct.ACR, exact.util_pct.CTU, exact.util_pct.AGV, exact.util_pct.AMM);
    const severity = stMean > 0.01 ? 'crit' : ((maxU > 80.5 || st.n_amm < 2) ? 'warn' : 'ok');
    return {
      source: 'exact',
      util: { ...exact.util_pct },
      blocked: {
        ACR: Number((exact.states_pct && exact.states_pct.ACR && exact.states_pct.ACR.Blocked) || 0),
        CTU: Number((exact.states_pct && exact.states_pct.CTU && exact.states_pct.CTU.Blocked) || 0),
        AGV: Number((exact.states_pct && exact.states_pct.AGV && exact.states_pct.AGV.Blocked) || 0),
        AMM: Number((exact.states_pct && exact.states_pct.AMM && exact.states_pct.AMM.Blocked) || 0),
      },
      stops_mean: stMean,
      stops_seeds: exact.stops ? `${exact.stops.seeds_with_stop}/${exact.stops.n_seeds}` : '0/5',
      door_h: Number(exact.doorway ? exact.doorway.passages_per_h : 203.6),
      door_peak: Number(exact.doorway ? exact.doorway.peak_passages_per_h : 230),
      agv_usd: st.n_agv * 8857,
      severity,
    };
  }

  // Instant 0 ms preview while dragging sliders (replaced automatically by real in-browser DES after 260 ms)
  const initAcrBump = st.init_stock_mode === 'zero' ? 11.7 : (st.init_stock_mode === 'one_box' ? 1.2 : 0);
  const initCtuBump = st.init_stock_mode === 'zero' ? 5.6 : (st.init_stock_mode === 'one_box' ? 3.1 : 0);
  const initAgvBump = st.init_stock_mode === 'zero' ? 7.6 : (st.init_stock_mode === 'one_box' ? 4.7 : 0);
  const initAmmBump = st.init_stock_mode === 'zero' ? 19.7 : (st.init_stock_mode === 'one_box' ? 7.0 : 0);
  const avail = Math.max(0.25, st.ctu_avail);
  const ctuFail = Math.max(0, 1.0 - avail);
  const uAcr = Math.min(99.8, ((652.5 + 1.243 * st.inbound) / st.n_acr) + initAcrBump);
  const uCtu = Math.min(99.5, (((1982.0 / avail) + ctuFail * 780.0 + (st.conv_s < 150 ? -10 : 0)) / st.n_ctu) + initCtuBump);
  const uAgv = Math.min(99.5, (((1132.0 * (st.n_agv < 14 ? 0.96 : 1.0)) + ctuFail * 780.0) / st.n_agv) + initAgvBump);
  const uAmm = Math.min(99.5, (((st.amm_max_batch <= 5 ? 48.3 : 42.6) + ctuFail * 42.0) / st.n_amm) + initAmmBump);
  const ctuEff = st.n_ctu * avail;
  let estStop = 0, severity = 'ok';
  if (st.init_stock_mode === 'zero') { estStop = 50000; severity = 'crit'; }
  else if (st.init_stock_mode === 'one_box') { estStop = 3200; severity = 'crit'; }
  else if ((st.rack_policy || 'flexible') === 'rigid_3_2') { estStop = 396; severity = 'crit'; }
  else if (avail < 0.5 || uAcr >= 92 || uCtu >= 91 || ctuEff < 22.0 || uAgv >= 92) {
    estStop = Math.max(1, Math.round((Math.max(uAcr, uCtu, uAgv) - 88) * 3)); severity = 'crit';
  } else if (uAcr > 80.5 || uCtu > 80.5 || uAgv > 80.5 || st.n_amm < 2) { severity = 'warn'; }
  return {
    source: 'estimate',
    util: { ACR: Number(uAcr.toFixed(1)), CTU: Number(uCtu.toFixed(1)), AGV: Number(uAgv.toFixed(1)), AMM: Number(uAmm.toFixed(1)) },
    blocked: {
      ACR: Number((st.inbound >= 450 ? 1.2 : 0.6).toFixed(1)),
      CTU: Number(Math.min(45, Math.max(14, 17.5 + ctuFail * 70 + Math.max(0, st.n_ctu - 25) * 0.25)).toFixed(1)),
      AGV: Number(Math.min(35, Math.max(10, 12.5 + ctuFail * 40)).toFixed(1)),
      AMM: Number((1.5 + ctuFail * 15).toFixed(1)),
    },
    stops_mean: estStop,
    stops_seeds: null,
    door_h: Number((203.6 + (st.n_ctu - 27) * 0.08).toFixed(1)),
    door_peak: Math.round(230 + (st.n_ctu - 27) * 0.5),
    agv_usd: st.n_agv * 8857,
    severity,
  };
}

function buildWhatIfNotes(st, ev, isJa) {
  const notes = [];
  const u = ev.util;
  const tot = st.n_acr + st.n_ctu + st.n_agv + st.n_amm;
  const dTot = tot - 59;

  if (st.init_stock_mode === 'zero') {
    notes.push(isJa
      ? '1日目初期在庫 = 0：07:45に488品番すべてが空のため、全4ラインの準備完了まで数時間かかり1日目に大量の欠品が発生します（2～5日目は回復）。'
      : 'Đầu Ngày 1 = 0 (trống 488 mã): đội xe phải chạy đợt đầu từ 07:45, dây chuyền bị chờ khởi động và thiếu hàng nặng trong Ngày 1 (từ Ngày 2–5 sẽ ổn định lại).');
  } else if (st.init_stock_mode === 'one_box') {
    notes.push(isJa
      ? '1日目初期在庫 = 各1箱：07:45に即稼働できますが、消費の速い品番は2箱目到着前に1日目に欠品します。稼働前に発注点以上を配置してください。'
      : 'Đầu Ngày 1 = sẵn 1 thùng/mã: dây chuyền chạy ngay 07:45 nhưng các mã tiêu thụ nhanh vẫn cạn trước khi thùng thứ 2 kịp về. Nên bố trí đủ tồn ban đầu trước 07:45.');
  }

  if (u.ACR > 80.5) {
    notes.push(isJa
      ? `ACR（${st.n_acr}台・稼働率 ${u.ACR}%）：安全目安80%を超えています（入庫 ${st.inbound}箱/日）。出庫優先の裏で入庫滞留やオリコン出庫遅延が起きやすくなります。`
      : `ACR (${st.n_acr} xe, tải ${u.ACR}%): đã vượt ngưỡng an toàn 80% khi nhập kho ${st.inbound} th/ngày → dễ ùn hàng nhập hoặc chậm đẩy thùng Oricon ra băng tải.`);
  } else if (u.ACR < 60 && st.n_acr > 9) {
    notes.push(isJa
      ? `ACR（${st.n_acr}台・稼働率約${u.ACR}%）：余裕が大きい構成です。入庫量が少ない場合は台数を減らして投資を抑えられます。`
      : `ACR (${st.n_acr} xe, tải ~${u.ACR}%): còn rất dư công suất so với mức nhập ${st.inbound} th/ngày — có thể giảm bớt ACR nếu chưa nhập hàng chung ca.`);
  }

  if (st.ctu_avail < 0.5) {
    notes.push(isJa
      ? `CTU稼働率 ${Math.round(st.ctu_avail * 1000) / 10}%（試運転水準）：小停止が多発し、台数を増やしても1車線通路の渋滞でライン停止を避けられません。まずCTU本体の安定化が最優先です。`
      : `Độ ổn định CTU ${Math.round(st.ctu_avail * 1000) / 10}% (mức chạy thử 3/11 OK): lỗi liên tục gây tắc hành lang 1 làn — tăng thêm xe cũng không hết dừng line, phải ưu tiên xử lý lỗi CTU trước.`);
  } else if (u.CTU > 80.5) {
    notes.push(isJa
      ? `CTU（${st.n_ctu}台・稼働率 ${u.CTU}%）：安全目安80%を超えています。最もライン停止に直結する車種のため、渋滞や小停止が重なると FUSER・DLP で欠品リスクが高まります。`
      : `CTU (${st.n_ctu} xe, tải ${u.CTU}%): đã vượt ngưỡng an toàn 80%. Đây là đội xe dễ gây dừng line nhất — khi kẹt hành lang hoặc lỗi nhỏ trùng nhau, FUSER/DLP có nguy cơ thiếu thùng Oricon.`);
  } else if (st.n_ctu >= 31) {
    notes.push(isJa
      ? `CTU ${st.n_ctu}台：供給余裕は十分ですが、1車線追越不可通路のため台数を増やし過ぎると待機・渋滞比率がわずかに上がります。`
      : `CTU ${st.n_ctu} xe: rất dư tải nhưng trên đường 1 làn không vượt, thêm quá nhiều xe sẽ làm tăng nhẹ tỷ lệ chờ nối đuôi ở cửa cuốn và hành lang giữa.`);
  }

  if (u.AGV > 80.5) {
    notes.push(isJa
      ? `AGV（${st.n_agv}台・稼働率 ${u.AGV}%）：安全目安80%を超えています。別工程最大3箱・300秒混載待ちと100秒/箱の荷役が重なり、非オリコン品番の補充が遅れやすくなります。`
      : `AGV (${st.n_agv} xe, tải ${u.AGV}%): đã vượt ngưỡng an toàn 80% do thời gian chờ gom 300 s (≤3 thùng khác công đoạn) và cấp+thu vỏ 100 s/thùng.`);
  }

  if (st.n_amm === 1) {
    notes.push(isJa
      ? `AMM 1台（稼働率約${u.AMM}%）：通常稼働は可能ですが予備機がなく、メンテナンスや異常時に4ラインのセルコン供給が止まるリスクがあります（推奨は2台）。`
      : `AMM 1 xe (tải ~${u.AMM}%): đủ chạy bình thường nhưng không có xe dự phòng khi sạc lâu, bảo trì hoặc lỗi tay gắp (đề xuất dùng 2 xe).`);
  }

  if (!notes.length) {
    notes.push(isJa
      ? `全4車種の稼働率が安全目安（80%以下）に収まり、共用シャッター通過も約 ${ev.door_h}回/h と安定しています（推奨案B 59台との差：${dTot >= 0 ? '+' : ''}${dTot}台）。`
      : `Cả 4 đội xe đều nằm trong vùng tải an toàn (≤80%), cửa cuốn ổn định ~${ev.door_h} lượt/giờ và không có nguy cơ dừng line (chênh ${dTot >= 0 ? '+' : ''}${dTot} xe so với Phương án B).`);
  }
  return notes;
}

function buildWhatIfShell() {
  const el = document.getElementById('whatif-inner');
  if (!el) return;
  const isJa = currentLang === 'ja';
  whatIfShellLang = currentLang;

  const presets = isJa
    ? [
        { key: 'A', title: '案A（出庫のみ・最小構成）', tot: '51台', fleet: 'ACR 9 · CTU 25 · AGV 15 · AMM 2', desc: '入庫は別直で実施、CTU稼働率100%（不具合ゼロ）を前提とした最小構成。' },
        { key: 'B', title: '案B（推奨・標準構成）', tot: '59台', fleet: 'ACR 14 · CTU 27 · AGV 16 · AMM 2', desc: '実運用標準：入庫 300箱/日 をACR共用、CTU稼働率95%（小停止5%許容）。' },
        { key: 'C', title: '案C（高余裕・1:1入出庫）', tot: '67台', fleet: 'ACR 18 · CTU 30 · AGV 17 · AMM 2', desc: '入庫 516箱/日（2ピーク）、CTU稼働率90%、AMM 5個/回でも停止ゼロ。' },
      ]
    : [
        { key: 'A', title: 'Phương án A (Chỉ xuất hàng)', tot: '51 xe', fleet: '9 ACR · 25 CTU · 15 AGV · 2 AMM', desc: 'Nhập kho thực hiện riêng ngoài giờ SX, giả định CTU chạy ổn định 100% không lỗi.' },
        { key: 'B', title: 'Phương án B (Đề xuất thực tế)', tot: '59 xe', fleet: '14 ACR · 27 CTU · 16 AGV · 2 AMM', desc: 'Khuyên dùng: ACR vừa xuất vừa nhập 300 th/ngày, dự phòng CTU ổn định 95%.' },
        { key: 'C', title: 'Phương án C (Dự phòng cao)', tot: '67 xe', fleet: '18 ACR · 30 CTU · 17 AGV · 2 AMM', desc: 'Nhập cân bằng 516 th/ngày (2 khung cao điểm), CTU 90%, AMM 5 hộp/chuyến.' },
      ];

  const fleetMeta = isJa
    ? [
        { key: 'n_acr', name: 'ACR', role: 'AMS倉庫内の入出庫・Hancon補充（Block 2 & 3）' },
        { key: 'n_ctu', name: 'CTU', role: 'オリコン箱を1対1で4ラインへ供給・32番へ空箱返却' },
        { key: 'n_agv', name: 'AGV', role: '非オリコン箱（別工程最大3箱混載・100+100秒/箱）' },
        { key: 'n_amm', name: 'AMM', role: 'セルコン小物箱（HAN-CON棚 ⇄ 4ライン・127秒/個）' },
      ]
    : [
        { key: 'n_acr', name: 'ACR', role: 'Lấy & cất thùng trong kho AMS (Block 2 & 3) + cấp vỏ Cellcon' },
        { key: 'n_ctu', name: 'CTU', role: 'Chở thùng Oricon 1 đổi 1 ra 4 line, trả vỏ tại điểm 32' },
        { key: 'n_agv', name: 'AGV', role: 'Chở thùng ngoài Oricon (gom ≤3 khác công đoạn, 100+100 s/thùng)' },
        { key: 'n_amm', name: 'AMM', role: 'Chở hộp Cellcon từ 4 giá Cellcon ra 4 line (127 s/hộp)' },
      ];

  const titleTxt = isJa
    ? '台数調整シミュレーター（1台ずつ変えてそのまま3D・2Dで確認）'
    : 'Thử chỉnh số xe (nhích từng xe rồi xem thẳng trên 3D & 2D)';
  const leadTxt = isJa
    ? '下の 案A・案B・案C を選ぶか − / ＋ で台数を変えると、ブラウザ内で自動的にシミュレーションを実行します。調整後、そのまま「3Dで見る」「2D平面図で見る」（または上部タブ）を押すと変更後の台数が即座に動きます。'
    : 'Chọn nhanh Phương án A / B / C hoặc bấm − / + để tăng giảm từng xe. Trình duyệt tự chạy mô phỏng thật ngay lập tức; chỉnh xong chỉ cần bấm “Xem trực tiếp trên 3D” / “Xem Sơ đồ 2D” (hoặc chuyển thẳng tab Xem 3D / Sơ đồ 2D phía trên) để xem đúng số xe vừa chọn chạy trên xưởng.';

  el.innerHTML = `
    <div class="card">
      <h2>${titleTxt}</h2>
      <p class="lead">${leadTxt}</p>
      <div class="whatif-presets" id="whatif-presets">
        ${presets.map(p => `
          <button type="button" class="whatif-preset-btn" data-preset="${p.key}">
            <div class="whatif-preset-head"><span>${p.title}</span><span class="pill pill-info">${p.tot}</span></div>
            <div class="whatif-preset-fleet">${p.fleet}</div>
            <div class="whatif-preset-desc">${p.desc}</div>
          </button>
        `).join('')}
      </div>
      <div class="whatif-grid">
        <div class="card" style="padding:12px;">
          <h2 style="font-size:14px;margin-block-end:8px;">${isJa ? '1. 車種別台数と条件を調整' : '1. Chỉnh số xe và điều kiện vận hành'}</h2>
          <div class="whatif-fleet-list">
            ${fleetMeta.map(fm => {
              const b = WHATIF_BOUNDS[fm.key];
              return `
                <div class="whatif-stepper-row">
                  <div class="whatif-stepper-top">
                    <div class="whatif-fleet-info">
                      <span class="whatif-fleet-name">${fm.name} <span class="whatif-delta" id="wi-delta-${fm.key}">= B</span></span>
                      <span class="whatif-fleet-role">${fm.role}</span>
                    </div>
                    <div class="whatif-stepper-ctrl">
                      <button type="button" class="whatif-step-btn" data-step-key="${fm.key}" data-step-dir="-1" aria-label="${fm.name} -1">−</button>
                      <span class="whatif-step-val" id="wi-val-${fm.key}">${whatIfState[fm.key]}</span>
                      <button type="button" class="whatif-step-btn" data-step-key="${fm.key}" data-step-dir="1" aria-label="${fm.name} +1">+</button>
                    </div>
                  </div>
                  <input type="range" class="whatif-slider" id="wi-rng-${fm.key}" data-rng-key="${fm.key}" min="${b.min}" max="${b.max}" step="1" value="${whatIfState[fm.key]}">
                </div>
              `;
            }).join('')}
          </div>

          <div class="whatif-cond-grid">
            <div class="whatif-field">
              <label for="wi-inbound">${isJa ? 'ACR共用 入庫量' : 'Nhập kho dùng chung ACR'}</label>
              <select id="wi-inbound">
                <option value="0">${isJa ? '0箱/日（別直入庫・案A）' : '0 th/ngày (nhập ngoài giờ SX · PA A)'}</option>
                <option value="150">${isJa ? '150箱/日' : '150 th/ngày'}</option>
                <option value="300">${isJa ? '300箱/日（推奨・案B）' : '300 th/ngày (đề xuất · PA B)'}</option>
                <option value="516">${isJa ? '516箱/日（2ピーク・案C）' : '516 th/ngày (2 khung cao điểm · PA C)'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="wi-ctu-avail">${isJa ? 'CTU稼働率（安定性）' : 'Độ ổn định CTU'}</label>
              <select id="wi-ctu-avail">
                <option value="1">${isJa ? '100%（不具合なし・案A）' : '100% (không lỗi · PA A)'}</option>
                <option value="0.98">98%</option>
                <option value="0.95">${isJa ? '95%（推奨・案B）' : '95% (đề xuất · PA B)'}</option>
                <option value="0.9">${isJa ? '90%（高余裕・案C）' : '90% (dự phòng cao · PA C)'}</option>
                <option value="0.85">85%</option>
                <option value="0.273">${isJa ? '27.3%（試運転 3/11 OK）' : '27,3% (chạy thử 3/11 OK)'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="wi-init-stock">${isJa ? '1日目 初期在庫' : 'Tồn đầu Ngày 1 (T2)'}</label>
              <select id="wi-init-stock">
                <option value="steady">${isJa ? '安定在庫（発注点以上・標準）' : 'Đủ tồn ban đầu (chuẩn)'}</option>
                <option value="one_box">${isJa ? '各品番 1箱ずつ配置' : 'Sẵn 1 thùng / mã'}</option>
                <option value="zero">${isJa ? '0（488品番すべて空）' : 'Trống = 0 (488 mã)'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="wi-rack-policy">${isJa ? 'ライン棚配置（高消費品番）' : 'Bố trí giá tại line (nhóm mã nhanh)'}</label>
              <select id="wi-rack-policy">
                <option value="flexible">${isJa ? '直別実態に柔軟配置（1〜3段＋補助棚）' : 'Linh hoạt theo ngày (1–3 tầng + giá phụ)'}</option>
                <option value="three_tier_only">${isJa ? '後方3段棚のみ（CTU最大6箱・AGV最大5箱）' : 'Chỉ 1 giá 3 tầng (≤6 CTU / ≤5 AGV)'}</option>
                <option value="rigid_3_2">${isJa ? '旧固定仮定（CTU 3箱・AGV 2箱）' : 'Giả định cứng cũ (≤3 CTU / ≤2 AGV)'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="wi-pull-mode">${isJa ? '工程払出トリガー方式（全3種）' : 'Cơ chế gọi hàng tại công đoạn (cả 3 loại)'}</label>
              <select id="wi-pull-mode">
                <option value="box_place">${isJa ? '作業台配置トリガー＋高消費バッファ（確定仕様）' : 'Đặt thùng lên bàn = gọi hàng (+ đệm mã nhanh · chuẩn)'}</option>
                <option value="box_place_1box">${isJa ? '作業台配置トリガー・全品番1箱固定（バッファなし）' : 'Đặt thùng lên bàn — Ép chỉ 1 thùng/mã (không đệm)'}</option>
                <option value="legacy_piece">${isJa ? '旧方式（CTU端数個数トリガー）' : 'Cách cũ (CTU gọi theo pcs lẻ)'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="wi-amm-batch">${isJa ? 'AMM 1回最大積載数' : 'Số hộp Cellcon / chuyến AMM'}</label>
              <select id="wi-amm-batch">
                <option value="5">${isJa ? '最大5個（標準・案A/B/C）' : 'Tối đa 5 hộp (chuẩn · PA A/B/C)'}</option>
                <option value="6">${isJa ? '最大6個（対照・満杯積載）' : 'Tối đa 6 hộp (đối chiếu · đầy khay)'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="wi-conv-s">${isJa ? '出庫コンベア搬送時間' : 'Băng tải xuất kho AMS'}</label>
              <select id="wi-conv-s">
                <option value="194">${isJa ? '194秒（往復想定・標準）' : '194 s (đủ 2 lượt · chuẩn)'}</option>
                <option value="97">${isJa ? '97秒（片道のみ）' : '97 s (chỉ tính 1 chiều)'}</option>
              </select>
            </div>
            <div class="whatif-field">
              <label for="wi-nshifts">${isJa ? 'シミュレーション期間' : 'Thời gian chạy mô phỏng'}</label>
              <select id="wi-nshifts">
                <option value="1">${isJa ? '1日分（高速・約0.2秒）' : '1 ngày (siêu nhanh · ~0,2 giây)'}</option>
                <option value="5">${isJa ? '5日分（月～金フル・約1秒）' : '5 ngày (đủ T2–T6 · ~1 giây)'}</option>
              </select>
            </div>
          </div>

          <div class="whatif-live-box" id="wi-action-box"></div>
        </div>

        <div class="card" style="padding:12px;">
          <h2 style="font-size:14px;margin-block-end:8px;">${isJa ? '2. 変更結果のリアルタイム判定' : '2. Kết quả khi chọn cấu hình này'}</h2>
          <div id="wi-result-area"></div>
        </div>
      </div>
    </div>
  `;

  const onParamChanged = (fromSliderInput = false) => {
    whatIfDirty = true;
    updateWhatIfView();
    if (!fromSliderInput) scheduleAutoBrowserSim();
  };

  el.querySelectorAll('[data-preset]').forEach(btn => {
    btn.addEventListener('click', () => {
      const p = WHATIF_PRESETS[btn.dataset.preset];
      if (!p) return;
      whatIfState.n_acr = p.n_acr;
      whatIfState.n_ctu = p.n_ctu;
      whatIfState.n_agv = p.n_agv;
      whatIfState.n_amm = p.n_amm;
      whatIfState.inbound = p.inbound;
      whatIfState.ctu_avail = p.ctu_avail;
      whatIfState.init_stock_mode = p.init_stock_mode;
      whatIfState.rack_policy = p.rack_policy || 'flexible';
      whatIfState.pull_trigger_mode = p.pull_trigger_mode || 'box_place';
      whatIfState.amm_max_batch = p.amm_max_batch;
      whatIfState.conv_s = p.conv_s;
      onParamChanged(false);
    });
  });

  el.querySelectorAll('[data-step-key]').forEach(btn => {
    btn.addEventListener('click', () => {
      const k = btn.dataset.stepKey;
      const dir = Number(btn.dataset.stepDir);
      const b = WHATIF_BOUNDS[k];
      whatIfState[k] = Math.max(b.min, Math.min(b.max, whatIfState[k] + dir));
      onParamChanged(false);
    });
  });

  el.querySelectorAll('[data-rng-key]').forEach(rng => {
    rng.addEventListener('input', () => {
      whatIfState[rng.dataset.rngKey] = Number(rng.value);
      onParamChanged(true);
    });
    rng.addEventListener('change', () => {
      whatIfState[rng.dataset.rngKey] = Number(rng.value);
      onParamChanged(false);
    });
  });

  const bindSel = (id, key, parseFn) => {
    const s = document.getElementById(id);
    if (!s) return;
    s.addEventListener('change', () => {
      whatIfState[key] = parseFn(s.value);
      onParamChanged(false);
    });
  };
  bindSel('wi-inbound', 'inbound', Number);
  bindSel('wi-ctu-avail', 'ctu_avail', Number);
  bindSel('wi-init-stock', 'init_stock_mode', String);
  bindSel('wi-rack-policy', 'rack_policy', String);
  bindSel('wi-pull-mode', 'pull_trigger_mode', String);
  bindSel('wi-amm-batch', 'amm_max_batch', Number);
  bindSel('wi-conv-s', 'conv_s', Number);
  bindSel('wi-nshifts', 'n_shifts', Number);
}

function updateWhatIfView() {
  if (!DES_REPORT) return;
  if (whatIfShellLang !== currentLang) buildWhatIfShell();
  const isJa = currentLang === 'ja';
  const curPreset = activeWhatIfPreset(whatIfState);

  document.querySelectorAll('#whatif-presets [data-preset]').forEach(btn => {
    btn.classList.toggle('is-active', btn.dataset.preset === curPreset);
  });

  for (const [k, b] of Object.entries(WHATIF_BOUNDS)) {
    const v = whatIfState[k];
    const valEl = document.getElementById(`wi-val-${k}`);
    const rngEl = document.getElementById(`wi-rng-${k}`);
    const dEl = document.getElementById(`wi-delta-${k}`);
    if (valEl) valEl.textContent = String(v);
    if (rngEl && Number(rngEl.value) !== v) rngEl.value = String(v);
    if (dEl) {
      const d = v - b.baseB;
      dEl.textContent = d === 0 ? (isJa ? '= 案B' : '= PA B') : `${d > 0 ? '+' : ''}${d}`;
      dEl.className = 'whatif-delta' + (d > 0 ? ' is-up' : (d < 0 ? ' is-down' : ''));
    }
    const minusBtn = document.querySelector(`[data-step-key="${k}"][data-step-dir="-1"]`);
    const plusBtn = document.querySelector(`[data-step-key="${k}"][data-step-dir="1"]`);
    if (minusBtn) minusBtn.disabled = v <= b.min;
    if (plusBtn) plusBtn.disabled = v >= b.max;
  }

  const syncSel = (id, val) => { const s = document.getElementById(id); if (s) s.value = String(val); };
  syncSel('wi-inbound', whatIfState.inbound);
  syncSel('wi-ctu-avail', whatIfState.ctu_avail);
  syncSel('wi-init-stock', whatIfState.init_stock_mode);
  syncSel('wi-rack-policy', whatIfState.rack_policy || 'flexible');
  syncSel('wi-pull-mode', whatIfState.pull_trigger_mode || 'box_place');
  syncSel('wi-amm-batch', whatIfState.amm_max_batch);
  syncSel('wi-conv-s', whatIfState.conv_s);
  syncSel('wi-nshifts', whatIfState.n_shifts);

  // Direct 1-click action bar (zero server/CLI!)
  const actBox = document.getElementById('wi-action-box');
  if (actBox) {
    const tot = whatIfState.n_acr + whatIfState.n_ctu + whatIfState.n_agv + whatIfState.n_amm;
    actBox.innerHTML = `
      <div class="whatif-live-actions">
        <button type="button" class="whatif-run-btn" id="btn-apply-3d" ${browserSimBusy ? 'disabled' : ''}>
          ${browserSimBusy
            ? (isJa ? '計算中...' : 'Đang mô phỏng...')
            : (isJa ? `この構成（${tot}台）を3Dで見る` : `Xem trực tiếp trên 3D (${tot} xe)`)}
        </button>
        <button type="button" class="chip-btn" id="btn-apply-2d" ${browserSimBusy ? 'disabled' : ''}>
          ${isJa ? '2D平面図で見る' : 'Xem trên Sơ đồ 2D'}
        </button>
      </div>
      <div class="table-note" style="margin:0;">
        ${isJa
          ? '※ 調整後に上部の「3D表示」「2D平面図」タブを直接押しても、そのまま変更後の台数が反映されます。'
          : '※ Sau khi chỉnh, bạn cũng có thể bấm thẳng tab “Xem 3D” hoặc “Sơ đồ 2D” phía trên — hệ thống sẽ tự áp dụng đúng số xe này.'}
      </div>
    `;
    const b3 = document.getElementById('btn-apply-3d');
    if (b3) b3.addEventListener('click', () => openWhatIfInView('3d'));
    const b2 = document.getElementById('btn-apply-2d');
    if (b2) b2.addEventListener('click', () => openWhatIfInView('2d'));
  }

  // Result panel
  const resArea = document.getElementById('wi-result-area');
  if (!resArea) return;
  const ev = evaluateWhatIf(whatIfState);
  const tot = whatIfState.n_acr + whatIfState.n_ctu + whatIfState.n_agv + whatIfState.n_amm;
  const dTot = tot - 59;
  const dUsd = ev.agv_usd - (16 * 8857);

  const srcBadge = browserSimBusy
    ? (isJa ? 'シミュレーション計算中...' : 'Đang chạy mô phỏng...')
    : ev.source === 'live'
      ? (isJa ? `実シミュレーション結果（${ev.elapsed_s}秒・${ev.n_shifts}日分）` : `Mô phỏng thật ngay trên trình duyệt (${ev.elapsed_s} giây · ${ev.n_shifts} ngày)`)
      : ev.source === 'exact'
        ? (isJa ? '事前計算済み 実シミュレーション値（5日×5試行）' : 'Kết quả mô phỏng chuẩn (5 ngày × 5 lượt)')
        : (isJa ? '即時プレビュー（まもなく実計算）' : 'Xem nhanh (đang tính mô phỏng thật...)');

  const verdictTitle = ev.severity === 'ok'
    ? (isJa ? `安全域：ライン停止なし（合計 ${tot}台）` : `An toàn — Không dừng line (Tổng ${tot} xe)`)
    : ev.severity === 'warn'
      ? (isJa ? `注意域：負荷80%超または予備なし（合計 ${tot}台）` : `Sát ngưỡng — Tải vượt 80% hoặc thiếu dự phòng (Tổng ${tot} xe)`)
      : (isJa ? `警告：ライン停止・過負荷のリスク高（合計 ${tot}台）` : `Nguy cơ cao — Dễ dừng line / quá tải (Tổng ${tot} xe)`);

  const stopDisplay = ev.source === 'estimate'
    ? (ev.stops_mean > 0 ? (isJa ? '停止リスク高' : 'Có nguy cơ dừng') : (isJa ? '停止なし見込み' : 'Dự kiến 0 lần dừng'))
    : (ev.stops_mean <= 0.01 ? (isJa ? '0回（停止なし）' : 'Không dừng (0 lần)') : (isJa ? `${ev.stops_mean.toFixed(1)}回 (${ev.stops_seeds})` : `${ev.stops_mean.toFixed(1)} lần (${ev.stops_seeds} lượt)`));

  const barRows = [
    { f: 'ACR', n: whatIfState.n_acr, u: ev.util.ACR, blk: ev.blocked.ACR },
    { f: 'CTU', n: whatIfState.n_ctu, u: ev.util.CTU, blk: ev.blocked.CTU },
    { f: 'AGV', n: whatIfState.n_agv, u: ev.util.AGV, blk: ev.blocked.AGV },
    { f: 'AMM', n: whatIfState.n_amm, u: ev.util.AMM, blk: ev.blocked.AMM },
  ].map(row => {
    const cls = row.u > 90 ? 'is-crit' : (row.u > 80 ? 'is-warn' : 'is-ok');
    const blkTxt = isJa ? `待機・渋滞 約${row.blk.toFixed(1)}%` : `Chờ đường / lỗi ~${row.blk.toFixed(1)}%`;
    return `
      <div class="whatif-bar-row">
        <div class="whatif-bar-head">
          <span><strong>${row.f}</strong> (${row.n} ${isJa ? '台' : 'xe'}) <span style="color:var(--muted);font-size:11px;">· ${blkTxt}</span></span>
          <strong style="font-family:var(--font-mono);">${row.u.toFixed(1)}%</strong>
        </div>
        <div class="whatif-bar-track" title="${row.f}: ${row.u.toFixed(1)}%">
          <div class="whatif-bar-fill ${cls}" style="inline-size:${Math.min(100, Math.max(2, row.u)).toFixed(1)}%;"></div>
          <div class="whatif-bar-mark" title="${isJa ? '安全目安 80%' : 'Ngưỡng an toàn 80%'}"></div>
        </div>
      </div>
    `;
  }).join('');

  const notes = buildWhatIfNotes(whatIfState, ev, isJa);
  const deltaFleetTxt = [
    ['ACR', whatIfState.n_acr - 14],
    ['CTU', whatIfState.n_ctu - 27],
    ['AGV', whatIfState.n_agv - 16],
    ['AMM', whatIfState.n_amm - 2],
  ].filter(([, d]) => d !== 0).map(([f, d]) => `${d > 0 ? '+' : ''}${d} ${f}`).join(', ') || (isJa ? '案Bと同一' : 'Giống Phương án B');

  resArea.innerHTML = `
    <div class="whatif-verdict is-${ev.severity}">
      <div class="whatif-verdict-top">
        <span class="whatif-verdict-title">${verdictTitle}</span>
        <span class="whatif-source-pill">${srcBadge}</span>
      </div>
    </div>
    <div class="whatif-bars">${barRows}</div>
    <div class="table-note" style="margin-block-start:-6px;margin-block-end:10px;">
      ${isJa ? '※ 縦線は安全稼働率の目安 80% です（緑 ≤80%・橙 80～90%・赤 >90%）。' : '※ Vạch dọc là ngưỡng tải an toàn 80% (xanh ≤80%, cam 80–90%, đỏ >90%).'}
    </div>
    <div class="whatif-kpi-row">
      <div class="whatif-kpi-box">
        <div class="whatif-kpi-lbl">${isJa ? 'ライン停止判定' : 'Tình trạng dừng line'}</div>
        <div class="whatif-kpi-val">${stopDisplay}</div>
      </div>
      <div class="whatif-kpi-box">
        <div class="whatif-kpi-lbl">${isJa ? '共用シャッター（往復）' : 'Cửa cuốn chung (2 chiều)'}</div>
        <div class="whatif-kpi-val">${ev.door_h.toFixed(1)} ${isJa ? '回/h' : 'lượt/h'}</div>
      </div>
      <div class="whatif-kpi-box">
        <div class="whatif-kpi-lbl">${isJa ? '推奨 案B（59台）との差' : 'Chênh so với Phương án B (59 xe)'}</div>
        <div class="whatif-kpi-val">${dTot >= 0 ? '+' : ''}${dTot} ${isJa ? '台' : 'xe'} <span style="font-size:11px;font-weight:400;color:var(--muted);">(${deltaFleetTxt})</span></div>
      </div>
      <div class="whatif-kpi-box">
        <div class="whatif-kpi-lbl">${isJa ? 'AGV参考導入費（8,857 USD/台）' : 'Chi phí AGV mới tham khảo'}</div>
        <div class="whatif-kpi-val">${ev.agv_usd.toLocaleString('en-US')} USD <span style="font-size:11px;font-weight:400;color:var(--muted);">(${dUsd >= 0 ? '+' : ''}${dUsd.toLocaleString('en-US')})</span></div>
      </div>
    </div>
    <div style="font-weight:700;font-size:12.5px;margin-block-end:6px;">${isJa ? 'この構成で起きること：' : 'Điều gì xảy ra với cấu hình này:'}</div>
    <ul class="whatif-notes">${notes.map(n => `<li>${escapeHtml(n)}</li>`).join('')}</ul>
  `;
}

function renderWhatIf() {
  if (!DES_REPORT) return;
  if (whatIfShellLang !== currentLang) buildWhatIfShell();
  updateWhatIfView();
}

let issuesGroupFilter = 'all';
let issuesFastModeFilter = 'all';
let issuesFastPlanMode = 'B'; // 'A' (PA A: CTU 100%, 9 ACR), 'B' (PA B: CTU 95%, 14 ACR), 'C' (PA C: CTU 90%, 18 ACR)
let issuesGlossaryOpen = false;
let issuesCheckedSet = new Set();
try {
  const rawChk = localStorage.getItem('ams_issues_checked_v1');
  if (rawChk) {
    const arr = JSON.parse(rawChk);
    if (Array.isArray(arr)) arr.forEach(x => issuesCheckedSet.add(String(x)));
  }
} catch (_err) { /* ignore storage errors */ }

function saveIssuesChecks() {
  try { localStorage.setItem('ams_issues_checked_v1', JSON.stringify(Array.from(issuesCheckedSet))); } catch (_err) { /* ignore */ }
}

function computeFastOverflowParts(planMode) {
  if (!DES_TRACES || !DES_TRACES.skus || !DES_TRACES.sku_sim) return [];
  const rawSkus = DES_TRACES.skus;
  const skuSim = DES_TRACES.sku_sim;
  const taktS = 115.0;
  const speedMs = 25.0 / 60.0;
  const pkgs = (DES_REPORT && DES_REPORT.packages) || [];
  const pkgKey = planMode === 'A' ? '4line_lean' : (planMode === 'C' ? '4line_robust' : '4line_recommended');
  const pkgObj = pkgs.find(p => p.key === pkgKey) || null;
  const mp = (pkgObj && pkgObj.params) || {};
  const fl = (pkgObj && pkgObj.fleet) || {};
  const ctuAvail = mp.ctu_availability !== undefined
    ? Number(mp.ctu_availability)
    : (planMode === 'A' ? 1.0 : (planMode === 'C' ? 0.90 : 0.95));
  const nAcrPlan = fl.ACR !== undefined
    ? Number(fl.ACR)
    : (planMode === 'A' ? 9 : (planMode === 'C' ? 18 : 14));
  const convS = mp.conv_total_s !== undefined ? Number(mp.conv_total_s) : 194.0;
  const agvWinS = mp.agv_batch_window_s !== undefined ? Number(mp.agv_batch_window_s) : 300.0;
  const stCounts = {};
  for (let i = 0; i < rawSkus.length; i++) {
    const k = `${rawSkus[i][2]}|${rawSkus[i][3]}`;
    stCounts[k] = (stCounts[k] || 0) + 1;
  }
  const out = [];
  for (let i = 0; i < rawSkus.length; i++) {
    const r = rawSkus[i];
    const sm = skuSim[i];
    const modeIdx = r[5];
    if (modeIdx !== 0 && modeIdx !== 1) continue;
    const partNo = r[0], partName = r[1], unit = r[2], std = r[3], usage = r[6], qtyBox = r[7];
    const goM = sm[0], backM = sm[1], procK = sm[2];
    const boxesShift = sm[4] !== undefined ? sm[4] : (238.0 * usage / Math.max(1e-6, qtyBox));
    const secPerBox = (qtyBox / Math.max(1e-6, usage)) * taktS;
    const stKey = `${unit}|${std}`;
    if (modeIdx === 0) {
      const goS = goM / speedMs;
      const baseLt = 340.0 + convS + 13.0 + goS + 13.0;
      const threshLt = baseLt + 2.0 * taktS;
      const threshPcs = Math.max(usage, Math.ceil(threshLt / taktS) * usage);
      const maxB = threshPcs < qtyBox ? 1 : (Math.ceil(threshPcs / qtyBox) + 1);
      if (maxB > 1) {
        out.push({
          idx: i, mode: 'CTU', stdCap: 3, partNo, partName, unit, procK, std, stKey,
          sharedCodes: stCounts[stKey] || 1, usage, qtyBox, boxesShift, secPerBox,
          goM, backM, baseLt, threshLt, threshPcs, threshBoxes: Math.ceil(threshPcs / qtyBox - 1e-9),
          maxB, overBy: Math.max(0, maxB - 3),
        });
      }
    } else {
      const goS = Math.max(40.0, goM) / speedMs;
      const baseLt = agvWinS + goS + 100.0;
      const threshLt = baseLt + 2.0 * taktS;
      const threshPcs = Math.max(usage, Math.ceil(threshLt / taktS) * usage);
      const maxB = threshPcs < qtyBox ? 1 : (Math.ceil(threshPcs / qtyBox) + 1);
      if (maxB > 1) {
        out.push({
          idx: i, mode: 'AGV', stdCap: 2, partNo, partName, unit, procK, std, stKey,
          sharedCodes: stCounts[stKey] || 1, usage, qtyBox, boxesShift, secPerBox,
          goM, backM, baseLt, threshLt, threshPcs, threshBoxes: Math.ceil(threshPcs / qtyBox - 1e-9),
          maxB, overBy: Math.max(0, maxB - 2),
        });
      }
    }
  }
  out.sort((a, b) => (a.mode === b.mode ? (b.maxB - a.maxB || a.secPerBox - b.secPerBox || a.partNo.localeCompare(b.partNo)) : (a.mode === 'CTU' ? -1 : 1)));
  return out;
}

function renderIssues() {
  const el = document.getElementById('issues-inner');
  if (!el) return;
  const isJa = currentLang === 'ja';
  const fastA = computeFastOverflowParts('A');
  const fastB = computeFastOverflowParts('B');
  const fastC = computeFastOverflowParts('C');
  const allFast = issuesFastPlanMode === 'A' ? fastA : (issuesFastPlanMode === 'C' ? fastC : fastB);
  const ctuFastCnt = allFast.filter(x => x.mode === 'CTU').length;
  const agvFastCnt = allFast.filter(x => x.mode === 'AGV').length;
  const hotAuxCnt = allFast.filter(x => x.maxB > 3).length;
  const fit3tCnt = allFast.length - hotAuxCnt;
  const lean1BoxCnt = Math.max(0, ((DES_TRACES && DES_TRACES.skus) ? DES_TRACES.skus.length : 488) - allFast.length);
  const visibleFast = issuesFastModeFilter === 'all' ? allFast : allFast.filter(x => x.mode === issuesFastModeFilter);

  const fmt1 = v => isJa ? Number(v).toFixed(1) : Number(v).toFixed(1).replace('.', ',');
  const fmt2 = v => isJa ? Number(v).toFixed(2) : Number(v).toFixed(2).replace('.', ',');
  const fmtInt = v => Math.round(Number(v)).toLocaleString(isJa ? 'ja-JP' : 'vi-VN');

  // Pull live metrics directly from DES_REPORT so every issue card stays 100% synced after any DES rebuild
  const pkgs = (DES_REPORT && DES_REPORT.packages) || [];
  const pkgB = pkgs.find(p => p.key === '4line_recommended') || pkgs[3] || {};
  const sn = (DES_REPORT && DES_REPORT.sensitivity) || {};
  const q6List = sn.q6_fast11_racks || [];
  const q6Flex = q6List.find(r => r.key === 'fast11_flexible');
  const q6Three = q6List.find(r => r.key === 'fast11_three_tier');
  const q6Rigid = q6List.find(r => r.key === 'fast11_rigid');
  const sFlex = Number(q6Flex && q6Flex.stops ? q6Flex.stops.mean_total : 0);
  const sThree = Number(q6Three && q6Three.stops ? q6Three.stops.mean_total : 0);
  const sThreeSeeds = Number(q6Three && q6Three.stops ? q6Three.stops.seeds_with_stop : 0);
  const sThreeN = Number(q6Three && q6Three.stops ? q6Three.stops.n_seeds : 5);
  const sRigid = Number(q6Rigid && q6Rigid.stops ? q6Rigid.stops.mean_total : 239.6);
  const earlyRigidMin = q6Rigid && q6Rigid.stops && q6Rigid.stops.earliest_stop_s > 0
    ? (q6Rigid.stops.earliest_stop_s / 60).toFixed(1)
    : '11.5';

  const flB = pkgB.fleet || { ACR: 14, CTU: 27, AGV: 16, AMM: 2 };
  const totalVehB = Number(pkgB.total_vehicles || (flB.ACR + flB.CTU + flB.AGV + flB.AMM));
  const kbB = (pkgB.aux && pkgB.aux.key_buffers) || { '3V2L700140': 8, '3V2XC29011': 6, '3V2ND29010': 5, '3V2L712010': 4 };
  const bufTop1 = Number(kbB['3V2L700140'] || 8);
  const bufTop2 = Number(kbB['3V2XC29011'] || 6);
  const bufTop3 = Number(kbB['3V2ND29010'] || 5);
  const bufTop4 = Number(kbB['3V2L712010'] || 4);
  const ctuTripsH = Number((pkgB.trips_h && pkgB.trips_h.CTU) || 68.04);
  const ctuChg20Pct = (ctuTripsH * 20.0) / 36.0;
  const ctuChg30Pct = (ctuTripsH * 30.0) / 36.0;
  const ctuBlkPct = Number((pkgB.blocked_by_fleet && pkgB.blocked_by_fleet.CTU && pkgB.blocked_by_fleet.CTU.total_pct) || 22.19);
  const ctuBkDay = Number((pkgB.aux && pkgB.aux.ctu_breakdowns_per_shift) || 123.5);
  const ctuBkHour = ctuBkDay / 7.6028;
  const ctuBkEveryMin = ctuBkHour > 0 ? (60.0 / ctuBkHour) : 3.7;
  const q4List = sn.q4_ctu_availability || [];
  const q4_85 = q4List.find(r => r.params && Math.abs(Number(r.params.ctu_availability) - 0.85) < 0.01);
  const stops85 = Number(q4_85 && q4_85.stops ? q4_85.stops.mean_total : 376.0);
  const nCtu85 = Number((q4_85 && q4_85.fleet && q4_85.fleet.CTU) || 31);
  const doorAvg = Number((pkgB.doorway && pkgB.doorway.passages_per_h) || 207.8);
  const doorPeak = Number((pkgB.doorway && pkgB.doorway.peak_passages_per_h) || 238.2);
  const doorHeadway = Number((pkgB.doorway && pkgB.doorway.avg_headway_s) || 17.3);
  const doorDay = Math.round(doorAvg * 7.6028);
  const segB = pkgB.blocked_by_segment || {};
  const dlpBlkMin = Number((segB.LOWER_DLP && segB.LOWER_DLP.total_min_per_shift) || 849.5);
  const dlpBlkPct = Number((segB.LOWER_DLP && segB.LOWER_DLP.share_of_blocked_pct) || 21.2);
  const convBlkMin = Number((segB.UPPER_CONVEYING && segB.UPPER_CONVEYING.total_min_per_shift) || 571.9);
  const convBlkPct = Number((segB.UPPER_CONVEYING && segB.UPPER_CONVEYING.share_of_blocked_pct) || 14.3);
  const hanconDay = Number((pkgB.aux && pkgB.aux.hancon_supplied_per_shift) || 5.76);
  const agvBatchB = Number((pkgB.avg_batch && pkgB.avg_batch.AGV) || 2.07);
  const fastBCnt = fastB.length;
  const fastBCtuCnt = fastB.filter(x => x.mode === 'CTU').length;
  const fastBAgvCnt = fastB.filter(x => x.mode === 'AGV').length;
  const fastBHotCnt = fastB.filter(x => x.maxB > 3).length;
  const fastB3tCnt = fastBCnt - fastBHotCnt;
  const leanB1BoxCnt = Math.max(0, ((DES_TRACES && DES_TRACES.skus) ? DES_TRACES.skus.length : 488) - fastBCnt);

  const planNoteJa = issuesFastPlanMode === 'A' ? '稼働率100%' : (issuesFastPlanMode === 'C' ? 'CTU小停止(90%)' : 'CTU小停止(95%)');
  const planNoteVi = issuesFastPlanMode === 'A' ? 'CTU 100%' : (issuesFastPlanMode === 'C' ? 'dự phòng lỗi nhỏ CTU (90%)' : 'dự phòng lỗi nhỏ CTU (95%)');
  const fastRowsHtml = visibleFast.map((p, idx) => {
    const modeCls = p.mode === 'CTU' ? 'is-ctu' : 'is-agv';
    const overCls = p.overBy >= 4 ? '' : 'is-mid';
    const condHtml = p.mode === 'CTU'
      ? (p.baseLt > p.secPerBox
        ? (isJa
          ? `1箱届けて空箱1箱回収（渋滞なし供給 ${fmt1(p.baseLt / 60)}分 > 1箱消費 ${fmt1(p.secPerBox / 60)}分）、コンベア194s・片道1車線・${planNoteJa}`
          : `Chở 1 thùng đầy đổi 1 vỏ rỗng (đường thông ${fmt1(p.baseLt / 60)} ph > hết 1 thùng sau ${fmt1(p.secPerBox / 60)} ph), băng tải 194 s, đường 1 làn, ${planNoteVi}`)
        : (isJa
          ? `1箱届けて空箱1箱回収（渋滞・余裕込 ${fmt1(p.threshLt / 60)}分 > 1箱消費 ${fmt1(p.secPerBox / 60)}分）、コンベア194s・片道1車線・${planNoteJa}`
          : `Chở 1 thùng đầy đổi 1 vỏ rỗng (kèm kẹt & dự phòng ${fmt1(p.threshLt / 60)} ph > hết 1 thùng sau ${fmt1(p.secPerBox / 60)} ph), băng tải 194 s, đường 1 làn, ${planNoteVi}`))
      : (isJa
        ? `同一工程(${escapeHtml(p.procK)})は混載不可・最大300s混載待ち・供給回収100s/箱・片道1車線（渋滞・余裕込 ${fmt1(p.threshLt / 60)}分）`
        : `Không gom 2 thùng cùng công đoạn (${escapeHtml(p.procK)}), chờ gom tối đa 300 s/chuyến, cấp & thu vỏ 100 s/thùng, đường 1 làn (kèm kẹt & dự phòng ${fmt1(p.threshLt / 60)} ph)`);
    return `<tr>
      <td class="num-col">${idx + 1}</td>
      <td><span class="badge-mode ${modeCls}">${p.mode}</span></td>
      <th scope="row">
        <span class="fast-code">${escapeHtml(p.partNo)}</span>
        <span class="fast-name">${escapeHtml(p.partName)}</span>
      </th>
      <td>
        <b>${escapeHtml(p.unit)}</b> · ${escapeHtml(p.procK)} · <b>${escapeHtml(p.std)}</b>
        <span class="fast-sub">${isJa ? `同一STDに計 ${p.sharedCodes} 品番配置` : `Giá ${escapeHtml(p.std)} đang chứa chung ${p.sharedCodes} mã`}</span>
      </td>
      <td>
        <b>${fmtInt(p.qtyBox)}</b>${isJa ? ' 個/箱' : 'pcs/thùng'} · ${fmtInt(p.usage)}${isJa ? ' 個/台' : 'pcs/máy'}
        <span class="fast-sub"><b>${fmt1(p.boxesShift)}</b> ${isJa ? '箱/日' : 'th/ngày'} · <b>${fmt1(p.secPerBox / 60)} ${isJa ? '分/箱' : 'ph/thùng'}</b></span>
      </td>
      <td>
        ${isJa ? `往 ${fmt1(p.goM)}m / 復 ${fmt1(p.backM)}m` : `Đi ${fmt1(p.goM)} m / Về ${fmt1(p.backM)} m`}
        <span class="fast-sub">${isJa ? `渋滞なし ${fmt1(p.baseLt / 60)}分 · 余裕込 ${fmt1(p.threshLt / 60)}分` : `Đường thông ${fmt1(p.baseLt / 60)} ph · Dự phòng ${fmt1(p.threshLt / 60)} ph`}</span>
      </td>
      <td>
        <b>${isJa ? `推奨 ${p.maxB}箱` : `Cần ${p.maxB} thùng`}</b>
        <span class="badge-over ${p.maxB <= 3 ? 'is-ok' : (overCls || '')}">${p.maxB <= 3 ? (isJa ? '3段棚で可' : 'Vừa giá 3 tầng') : (isJa ? '3段＋補助棚' : 'Giá 3 tầng + phụ')}</span>
        <span class="fast-sub">${isJa ? `1箱基準比 +${p.maxB - 1} · 発注点 ≤ ${fmtInt(p.threshPcs)}個 (${p.threshBoxes}箱)` : `Nhiều hơn 1 th (+${p.maxB - 1}) · Gọi khi ≤ ${fmtInt(p.threshPcs)} pcs (${p.threshBoxes} th)`}</span>
      </td>
      <td>${condHtml}</td>
      <td><button type="button" class="btn-jump-3d" data-jump-st="${escapeHtml(p.stKey)}" data-jump-sku="${p.idx}">${isJa ? '3Dで確認' : 'Soi 3D'}</button></td>
    </tr>`;
  }).join('');

  const issueCards = isJa ? [
    {
      id: 'A1', group: 'A', sev: 'crit', sevTxt: '最優先',
      title: `A1. 超高速${fastBCnt}品番のライン棚配置（後方1〜3段棚での実運用検証）`,
      fact: `省スペース補充方式（基本供給時間＋渋滞・異常余裕 2×タクト＝230秒）により ${leanB1BoxCnt}/488品番 は1箱のみ保持となり、複数箱が必要なのは ${fastBCnt}品番（CTU ${fastBCtuCnt}・AGV ${fastBAgvCnt}）に絞られます。5日間×5試行の検証では、案B（${totalVehB}台）で柔軟配置 ${fmt1(sFlex)}回・後方3段棚のみ ${fmt1(sThree)}回・旧固定3/2仮定 ${fmt1(sRigid)}回/5日（初回${earlyRigidMin}分）の結果となりました。`,
      issue: `${fastB3tCnt}品番（2〜3箱）は後方3段棚に収まりますが、最上位${fastBHotCnt}品番（3V2L700140：${bufTop1}箱、3V2XC29011：${bufTop2}箱、3V2ND29010：${bufTop3}箱、3V2L712010：${bufTop4}箱）は同一STD内の他品番と枠を分け合うため、3段棚＋補助棚の配置余地と、1車線渋滞下での2×タクト余裕（230秒）の妥当性を現物確認する必要があります。`,
      ask: '決定事項：上記4工程（CONV STD6・STD18・STD11、DLP STD15）について後方3段棚と補助棚の実配置を確認し、必要なら入数見直しも併用する。',
    },
    {
      id: 'A2', group: 'A', sev: 'crit', sevTxt: '最優先',
      title: `A2. 非オリコン倉庫（原点A）のAGV ${flB.AGV}台向け作業者数・積込間口`,
      fact: 'AGVの供給量は 543.8箱/日（約71.5箱/時）です。要求条件の受入100秒/箱を掛けると、1日7.6時間の中で延べ 15.1人・時間分の積込作業になります。現状の計算では倉庫側の待ちゼロ・空箱降ろし0秒（ライン側100秒に含む）としています。',
      issue: '作業者や並列積込スペースに上限があると、原点AでAGVの待ち行列が一気に増えます。',
      ask: '決定事項：原点Aに常時何名（最低2～3名相当）と何バースを確保できるか、空箱降ろし工数を別に計上するか確認する。',
    },
    {
      id: 'A3', group: 'A', sev: 'crit', sevTxt: '最優先',
      title: 'A3. バッテリー残量と「毎周20秒充電」の電力収支',
      fact: `要求条件通り毎周20秒の充電停車を入れていますが、消費電力(Wh)と充電量(Wh)の残量計算までは入っていません。案BのCTU ${flB.CTU}台は ${fmt1(ctuTripsH)}回/時 のため充電点Cが ${fmt1(ctuChg20Pct)}% 占有されます（実測30秒設定なら ${fmt1(ctuChg30Pct)}%）。`,
      issue: `渋滞・待機${fmt1(ctuBlkPct)}%を含む12～15分走行と2段アーム昇降の消費電力を20秒充電で補えないと、稼働途中で本充電や電池交換が必要になり稼働台数が3～5台減ります。`,
      ask: '決定事項：設備メーカーと20秒充電の電力収支を確認し、充電ポールの本数（1基か複数か）を決める。',
    },
    {
      id: 'A4', group: 'A', sev: 'crit', sevTxt: '最優先',
      title: 'A4. CTU稼働率（仮定95%・試運転27.3%）と1車線内の故障対応',
      fact: `現場試運転は3/11 OK（27.3%）でした。案Bの95%前提（平均復旧3分）でも ${fmt1(ctuBkDay)}回/日（約${fmt1(ctuBkHour)}回/時、${fmt1(ctuBkEveryMin)}分に1回）の小停止が起きます。稼働率が85%まで落ちると${nCtu85}台でも5日間で ${fmt1(stops85)}回 停止します。`,
      issue: '各車が3分で独立復旧する設定になっており、保全要員の人数制限や、中央通路で10～15分止まった際に後続ライン全体が詰まる状況までは再現していません。',
      ask: '決定事項：量産前にCTU稼働率を95%以上へ上げる改善計画、保全対応人数、通路内故障時の退避手順を確認する。',
    },
    {
      id: 'B5', group: 'B', sev: 'warn', sevTxt: 'レイアウト・動線',
      title: `B5. 共用シャッター通過 ピーク${fmt1(doorPeak)}回/時 とEV黄色通路での交差`,
      fact: `案Bの共用シャッター通過は平均 ${fmt1(doorAvg)}回/時、ピーク ${fmt1(doorPeak)}回/時（平均間隔 ${fmt1(doorHeadway)}秒、1日約 ${fmtInt(doorDay)}回）です。`,
      issue: '防塵シャッターの開閉待ちに加え、Total layout.2上の完成品AGV（濃青動線）、フォークリフト、EV1～EV4の作業者との交差待ちは加算していません。',
      ask: '決定事項：シャッター常時開放が防塵・空調面で問題ないか、EV通路の優先ルールをどうするか確認する。',
    },
    {
      id: 'B6', group: 'B', sev: 'warn', sevTxt: 'レイアウト・動線',
      title: `B6. CTU ${flB.CTU}台・AGV ${flB.AGV}台の待機スペース不足の有無`,
      fact: `始業前後や休憩時、負荷が低い時間帯は原点C周辺に最大${flB.CTU}台のCTU、原点A周辺に最大${flB.AGV}台のAGVが集まります。`,
      issue: '10～15台が並んだ際にEV通路や1番/32番口へはみ出さないか、Total layout.2の実寸法上での照合がまだ必要です。',
      ask: '決定事項：原点Cと原点Aの待機枠を図面上に1:1で並べ、収まり切るか確認する。',
    },
    {
      id: 'B7', group: 'B', sev: 'warn', sevTxt: 'レイアウト・動線',
      title: 'B7. ライン中央1車線でのAGV 100秒停車（CTU +4～6台増の要因）',
      fact: `追い越し不可の1車線でAGVが100秒/箱止まるため、DLP中央通路（${fmt1(dlpBlkMin)}分/日・${fmt1(dlpBlkPct)}%）とCONVEYING中央通路（${fmt1(convBlkMin)}分/日・${fmt1(convBlkPct)}%）が詰まり、CTUが4～6台増えています。`,
      issue: '要求条件には追い越しルールや退避スペースの記載がないため、安全側で完全1車線固定として計算しています。',
      ask: '決定事項：DLP・CONVEYINGにAGV退避スペースを設けるか、AGV荷役を100秒から50～60秒へ短縮してCTU台数を減らせるか検討する。',
    },
    {
      id: 'B8', group: 'B', sev: 'warn', sevTxt: 'レイアウト・動線',
      title: 'B8. Cellcon 4架・HAN_C棚・EV3仕分け機の細部サイクル確認',
      fact: `3設備の配置と空HAN-C 96箱・Baffaの増減は組み込んでいます（1日あたり35.0箱、HAN-CON約${fmt2(hanconDay)}箱/日）。`,
      issue: '灰ロボット（CELL-入庫）の1箱ごとの移載時間、橙ロボットのP/S仕分け時間、AMM単色カメラのQR読取エラー、75品番ごとの4架在庫管理までは簡略化しています。',
      ask: '決定事項：各ロボットとPLC昇降機の処理能力余裕、QR読取エラー時の復帰手順を確認する。',
    },
    {
      id: 'C9', group: 'C', sev: 'info', sevTxt: '条件・運用', wide: true,
      title: 'C9. 要求条件表と現場条件で未確定または差がある5項目',
      fact: '下の5項目は要求条件表に記載がないか現場仕様と差があり、必要台数（特にACRとAMM）に大きく響きます。',
      issue: '未確定のままだと、ACRが最大9台ぶれ、AMMを1台に絞った場合にライン停止する恐れがあります。',
      ask: '決定事項：上の5項目について基準値を決め、採用案（A / B / C）を確定する。',
      tableHtml: `<table class="issue-mini-table">
        <thead><tr><th>項目</th><th>要求条件表</th><th>現場条件・検討差</th><th>台数・稼働への影響</th></tr></thead>
        <tbody>
          <tr><td><b>1. ACR共用入庫量</b></td><td>記載なし</td><td>0 / 300 / 516箱/日が未確定</td><td>ACRが <b>9台 → 14台 → 18台</b>（最大9台差）</td></tr>
          <tr><td><b>2. AMMロボット作業</b></td><td>127秒/セルコン (A33)</td><td>技術試算は 180秒/個（蓋60+供給60+回収60）</td><td>2台なら余裕、1台に減らすとライン停止発生</td></tr>
          <tr><td><b>3. AMS出庫コンベア</b></td><td>97秒 (A27・片道/往復不明)</td><td>安全側で往復194秒を採用</td><td>CTU発注点・待ち時間に影響</td></tr>
          <tr><td><b>4. カーブ実測速度</b></td><td>一律 25 m/分</td><td>CTU実測は直線30・カーブ9.87 m/分（AGV/AMM未測）</td><td>曲がり角が多いルートで所要時間に差が出る可能性</td></tr>
          <tr><td><b>5. AGV 300秒混載窓</b></td><td>300秒例示 (A15–A21)</td><td>300秒で打ち切るか延長するか未明記</td><td>平均混載率 ${fmt2(agvBatchB)}箱 vs 2.67箱/回に影響</td></tr>
        </tbody>
      </table>`,
    },
    {
      id: 'C10', group: 'C', sev: 'info', sevTxt: '条件・運用',
      title: 'C10. 機種切替（段取り替え）時の部品回収・投入負荷',
      fact: '現在は1機種（488品番・タクト115秒）を5日間連続で流す条件で計算しています。',
      issue: '実際の機種切替では旧機種の残材回収と新機種部品の一斉投入が重なり、1日目初期在庫=0に近い負荷集中が起きます。',
      ask: '決定事項：機種切替の頻度と、切替時の残材回収・先行投入を自動で行うか手作業にするか確認する。',
    },
    {
      id: 'C11', group: 'C', sev: 'info', sevTxt: '条件・運用',
      title: 'C11. 昼休憩（11:30–12:30）と小休憩中の車両稼働ルール',
      fact: '5日間集計表（案A/B/C）は休憩なしの連続稼働で計算し、再生画面ではライン・車両とも休憩停止としています。',
      issue: '昼休み1時間に車両だけ動かしてSTD棚補充や充電をできれば、午後の負荷は大きく下がります。',
      ask: '決定事項：昼休憩中に自動搬送車だけ補充・充電を続けられるか、安全面で全停止とするか決める。',
    },
    {
      id: 'C12', group: 'C', sev: 'info', sevTxt: '条件・運用', wide: true,
      title: 'C12. 欠品時のライン連動停止とIT・倉庫トラブルの扱い',
      fact: '1品番が欠品した際、欠品回数は数えますが同じラインの他品番消費は止めずに継続しています（案A/B/Cは欠品0回のため影響なし）。',
      issue: 'AMS倉庫本体の在庫切れ、棚在庫のズレ、上位システムからの指示欠落、北端NG箱排出によるコンベア停止は組み込んでいません。',
      ask: '決定事項：在庫切れや通信エラー、NG箱発生時の現場復旧ルールを別途決めておく。',
    },
  ] : [
    {
      id: 'A1', group: 'A', sev: 'crit', sevTxt: 'Cần chốt gấp',
      title: `A1. Bố trí giá linh hoạt 1–3 tầng cho ${fastBCnt} mã tiêu thụ nhanh (đặc biệt ${fastBHotCnt} mã cực nóng)`,
      fact: `Với công thức gọi hàng chuẩn theo bảng yêu cầu (cấp khi đường thông + dự phòng kẹt đường & lỗi 2×Takt = 230 giây), ${leanB1BoxCnt}/488 mã chỉ giữ 1 thùng trên công đoạn, thu hẹp còn ${fastBCnt} mã (${fastBCtuCnt} CTU · ${fastBAgvCnt} AGV) cần >1 thùng. Chạy kiểm chứng 5 ngày × 5 lượt trên Phương án B (${totalVehB} xe): bố trí linh hoạt (${fmt1(sFlex)} lần thiếu), chỉ dùng 1 giá sau 3 tầng (${fmt1(sThree)} lần thiếu), và bó cứng 3/2 theo giả định cũ (${fmt1(sRigid)} lần thiếu/5 ngày, dừng sớm nhất ở phút ${earlyRigidMin.replace('.', ',')}).`,
      issue: `${fastB3tCnt}/${fastBCnt} mã (cần 2–3 thùng) xếp gọn trên giá sau 3 tầng; riêng ${fastBHotCnt} trạm nóng nhất (CONV STD6: 3V2L700140 cần ${bufTop1} th, CONV STD18: 3V2XC29011 cần ${bufTop2} th, CONV STD11: 3V2ND29010 cần ${bufTop3} th, DLP STD15: 3V2L712010 cần ${bufTop4} th) còn chứa chung nhiều mã khác nên cần kiểm tra thực địa chỗ kê giá phụ mở rộng và xem xét ảnh hưởng của kẹt 1 làn vượt quá mốc 2×Takt (230 s).`,
      ask: 'Cần chốt: Xác nhận cách bố trí giá 3 tầng + giá phụ sau lưng công nhân tại 4 trạm CONV STD6, STD18, STD11 và DLP STD15 (kèm cân nhắc tăng số pcs/thùng nếu có thể).',
    },
    {
      id: 'A2', group: 'A', sev: 'crit', sevTxt: 'Cần chốt gấp',
      title: `A2. Số người và số vị trí chất hàng cho ${flB.AGV} xe AGV tại kho ngoài Oricon (gốc A)`,
      fact: 'Sản lượng AGV là 543,8 thùng/ngày (khoảng 71,5 thùng/giờ). Nhân với thời gian nhận 100 s/thùng (yêu cầu A32), tổng thời gian xếp hàng lên tới 15,1 giờ-người trong 1 ngày 7,6 giờ. Hiện mô phỏng đang tính là không phải chờ người và thời gian dỡ 544 vỏ rỗng/ngày bằng 0 s riêng (gộp trong 100 s ở line).',
      issue: `Nếu kho gốc A chỉ có 1 đến 2 vị trí xếp hàng hoặc thiếu người soạn, ${flB.AGV} xe AGV sẽ phải xếp hàng chờ ngay tại kho.`,
      ask: 'Cần chốt: Tại gốc A bố trí được mấy người cấp/dỡ liên tục (cần ít nhất 2 đến 3 người làm đều) và mấy chỗ đậu AGV song song?',
    },
    {
      id: 'A3', group: 'A', sev: 'crit', sevTxt: 'Cần chốt gấp',
      title: 'A3. Pin thực tế so với mức sạc 20 s mỗi chuyến',
      fact: `Mô phỏng đang cho xe dừng sạc 20 s mỗi chuyến đúng theo bảng yêu cầu, chưa tính điện năng tiêu thụ (Wh) hay % pin tụt theo thời gian. Ở Phương án B, ${flB.CTU} CTU chạy ${fmt1(ctuTripsH)} chuyến/giờ chiếm ${fmt1(ctuChg20Pct)}% thời gian của 1 cọc sạc C (nếu sạc 30 s như thực tế sẽ lên ${fmt1(ctuChg30Pct)}%).`,
      issue: `Chưa rõ sạc 20 s có bù đủ điện cho 1 vòng chạy 12 đến 15 phút (kể cả ${fmt1(ctuBlkPct)}% thời gian chờ/kẹt và nâng hạ 2 tay) hay không. Nếu pin tụt giữa ngày phải đi sạc lâu 30 đến 60 phút thì số xe chạy thực tế sẽ hụt ngay 3 đến 5 xe.`,
      ask: 'Cần chốt: Xác nhận với nhà cung cấp xe mức bù pin khi sạc 20 s/chuyến và số cọc sạc cần lắp (1 cọc hay nhiều cọc).',
    },
    {
      id: 'A4', group: 'A', sev: 'crit', sevTxt: 'Cần chốt gấp',
      title: 'A4. Tỷ lệ chạy ổn định của CTU (giả định 95% so với chạy thử 27,3%) và xử lý xe hỏng giữa đường',
      fact: `Kết quả chạy thử CTU ngoài xưởng mới đạt 3/11 lần OK (27,3%). Phương án B giả định đạt 95% (sửa lỗi 3 phút/lần), vẫn có ${fmt1(ctuBkDay)} lần dừng lỗi nhỏ/ngày (khoảng ${fmt1(ctuBkHour)} lần/giờ, trung bình ${fmt1(ctuBkEveryMin)} phút có 1 xe lỗi). Nếu tỷ lệ ổn định chỉ đạt 85%, chạy ${nCtu85} CTU vẫn dừng line ${fmt1(stops85)} lần trong 5 ngày.`,
      issue: 'Mô phỏng đang cho mỗi xe tự chạy lại sau 3 phút, chưa tính trường hợp thiếu người xử lý khi 3 đến 4 xe cùng lỗi một lúc, hoặc 1 xe hỏng nặng nằm giữa hành lang 1 làn 10 đến 15 phút làm kẹt cả 2 line phía sau.',
      ask: 'Cần chốt: Kế hoạch nâng độ ổn định CTU từ 27,3% lên tối thiểu 95%, số người trực xử lý lỗi và cách kéo xe hỏng ra khỏi hành lang 1 làn.',
    },
    {
      id: 'B5', group: 'B', sev: 'warn', sevTxt: 'Mặt bằng & đường chạy',
      title: `B5. Cửa cuốn chung (đỉnh ${fmt1(doorPeak)} lượt/giờ) và giao cắt tại hành lang vàng thang máy EV`,
      fact: `Ở Phương án B, trung bình có ${fmt1(doorAvg)} lượt xe qua cửa cuốn mỗi giờ, giờ cao nhất là ${fmt1(doorPeak)} lượt/giờ (giãn cách trung bình ${fmt1(doorHeadway)} giây/xe, khoảng ${fmtInt(doorDay)} lượt/ngày).`,
      issue: 'Mô phỏng chưa cộng thời gian đóng mở cảm biến cửa cuốn phòng sạch và chưa tính các xe khác cắt ngang hành lang vàng EV như xe AGV thành phẩm (đường xanh đậm trên Total layout.2), xe nâng và người đi vào thang máy EV1 đến EV4.',
      ask: 'Cần chốt: Cửa cuốn có để mở gần như liên tục được không (xét yếu tố bụi và điều hòa), và quy tắc nhường đường tại hành lang EV.',
    },
    {
      id: 'B6', group: 'B', sev: 'warn', sevTxt: 'Mặt bằng & đường chạy',
      title: `B6. Chỗ đậu thực tế cho ${flB.CTU} CTU và ${flB.AGV} AGV quanh gốc C và gốc A`,
      fact: `Đầu ngày, giờ nghỉ hoặc lúc vơi hàng, khu quanh gốc C cần chỗ đậu cho tối đa ${flB.CTU} xe CTU và khu gốc A cần chỗ cho tối đa ${flB.AGV} xe AGV.`,
      issue: 'Chưa xếp thử kích thước thật 1:1 lên mặt bằng Total layout.2 xem khi 10 đến 15 xe đậu chờ cùng lúc có bị tràn ra chắn hành lang EV hoặc cửa xuất Điểm 1, Điểm 32 hay không.',
      ask: `Cần chốt: Vẽ kiểm tra đủ ${flB.CTU} vị trí đậu CTU và ${flB.AGV} vị trí đậu AGV trên bản vẽ mặt bằng trước khi chốt số lượng xe.`,
    },
    {
      id: 'B7', group: 'B', sev: 'warn', sevTxt: 'Mặt bằng & đường chạy',
      title: 'B7. AGV dừng 100 s/thùng trên đường 1 làn giữa line (làm tăng thêm 4 đến 6 xe CTU)',
      fact: `Do hành lang giữa line chỉ có 1 làn không vượt được, mỗi lần AGV dừng 100 s/thùng gây kẹt nặng ở DLP (${fmt1(dlpBlkMin)} ph/ngày, chiếm ${fmt1(dlpBlkPct)}%) và CONVEYING (${fmt1(convBlkMin)} ph/ngày, chiếm ${fmt1(convBlkPct)}%), làm đội thêm 4 đến 6 xe CTU.`,
      issue: 'Bảng yêu cầu không ghi quy định vượt hay hốc tránh nên mô phỏng đang khóa cứng 1 làn theo hướng an toàn.',
      ask: 'Cần chốt: Có mở thêm hốc tránh cho AGV ở DLP, CONVEYING hoặc rút thời gian giao nhận AGV từ 100 s xuống 50 đến 60 s để cắt giảm 4 đến 6 xe CTU không?',
    },
    {
      id: 'B8', group: 'B', sev: 'warn', sevTxt: 'Mặt bằng & đường chạy',
      title: 'B8. Chi tiết chu kỳ gắp của 3 cụm Cellcon, HAN_C棚 và trạm phân loại cạnh EV3',
      fact: `Ba cụm thiết bị đã bố trí tách riêng đúng bản vẽ và tính đúng lượng tồn 96 vỏ HAN-CON cùng băng tải đệm Baffa (35,0 hộp Cellcon/ngày, khoảng ${fmt2(hanconDay)} thùng HAN-CON/ngày).`,
      issue: 'Chưa tính thời gian gắp từng hộp của robot xám CELL-入庫, robot cam phân loại vỏ nhựa (P) / kim loại (S), lỗi đọc mã QR của camera đơn sắc trên AMM và tồn riêng từng mã trong 75 mã trên 4 giá CELL-CON.',
      ask: 'Cần chốt: Xác nhận tốc độ gắp của 2 robot, 2 thang nâng PLC trên giá HAN_C棚 và cách xử lý khi AMM đọc lỗi mã QR.',
    },
    {
      id: 'C9', group: 'C', sev: 'info', sevTxt: 'Điều kiện & vận hành', wide: true,
      title: 'C9. Năm thông số đầu vào chưa chốt hoặc đang khác giữa bảng yêu cầu và thực tế',
      fact: '5 mục dưới đây chưa ghi rõ trong bảng yêu cầu hoặc đang chênh với thông số kỹ thuật hiện trường, ảnh hưởng trực tiếp tới số xe ACR và AMM.',
      issue: 'Chưa chốt 5 mục này thì riêng số xe ACR lệch tới 9 xe (từ 9 lên 18 xe), còn AMM nếu giảm xuống 1 xe sẽ có nguy cơ dừng line.',
      ask: 'Cần chốt: Thống nhất giá trị áp dụng cho từng dòng ở bảng trên để khóa Phương án A, B hoặc C.',
      tableHtml: `<table class="issue-mini-table">
        <thead><tr><th>Thông số</th><th>Trong bảng yêu cầu</th><th>Thực tế hiện trường / đang cân nhắc</th><th>Ảnh hưởng tới số xe</th></tr></thead>
        <tbody>
          <tr><td><b>1. Nhập kho dùng chung ACR</b></td><td>Không ghi</td><td>Chưa chốt (0 / 300 / 516 th/ngày)</td><td>Số ACR lệch tới <b>9 xe</b> (9 → 14 → 18 xe)</td></tr>
          <tr><td><b>2. Thao tác tay gắp AMM</b></td><td>127 s/cellcon (A33)</td><td>Dự kiến kỹ thuật 180 s (60+60+60 s)</td><td>2 AMM vẫn dư; giảm còn 1 AMM sẽ <b>dừng line</b></td></tr>
          <tr><td><b>3. Băng tải xuất kho AMS</b></td><td>97 s (A27, chưa rõ 1 hay 2 chiều)</td><td>Mô phỏng tính thận trọng 194 s</td><td>Đổi thời gian chờ và ngưỡng gọi hàng CTU</td></tr>
          <tr><td><b>4. Tốc độ vào cua thực tế</b></td><td>Đều 25 m/phút</td><td>CTU đo thật thẳng 30, cua 9,87 m/ph (AGV/AMM chưa đo)</td><td>Tuyến nhiều khúc cua có thể chậm hơn mức tính đều</td></tr>
          <tr><td><b>5. Thời gian chờ gom AGV 300 s</b></td><td>Nêu ví dụ 300 s (mục A15–A21)</td><td>Cắt cứng 300 s hay gia hạn thêm khi có thùng mới?</td><td>Đổi số thùng gom/chuyến (${fmt2(agvBatchB)} so với 2,67 th/chuyến)</td></tr>
        </tbody>
      </table>`,
    },
    {
      id: 'C10', group: 'C', sev: 'info', sevTxt: 'Điều kiện & vận hành',
      title: 'C10. Chuyển đổi mã hàng (đổi model) giữa ngày',
      fact: 'Mô phỏng đang chạy cố định 1 mã máy (488 mã linh kiện, nhịp 115 giây/máy) liên tục 5 ngày.',
      issue: 'Khi đổi model ngoài thực tế phải thu hồi linh kiện dư của model cũ và cấp đồng loạt mã mới. Tải gọi hàng lúc đó sẽ dồn lên giống lúc khởi động đầu Ngày 1.',
      ask: 'Cần chốt: Tần suất đổi model mỗi ngày/tuần và cách thu hồi, cấp mới khi đổi mã (chạy xe tự hành hay cấp tay trước).',
    },
    {
      id: 'C11', group: 'C', sev: 'info', sevTxt: 'Điều kiện & vận hành',
      title: 'C11. Cách chạy xe trong giờ nghỉ trưa (11:30 đến 12:30) và giải lao',
      fact: 'Bảng tổng hợp 5 ngày (Phương án A, B, C) chạy liên tục không ngắt giờ nghỉ; còn trên màn hình xem 3D/2D thì dây chuyền và xe cùng dừng theo giờ nghỉ.',
      issue: 'Nếu giờ nghỉ trưa 1 tiếng cho xe chạy tiếp để nạp đầy giá STD, xả hàng chờ và sạc pin thì tải đầu giờ chiều sẽ nhẹ hơn nhiều.',
      ask: 'Cần chốt: Trong giờ nghỉ trưa 11:30 đến 12:30, xe có được phép chạy nạp hàng và sạc pin hay phải dừng hoàn toàn cùng line?',
    },
    {
      id: 'C12', group: 'C', sev: 'info', sevTxt: 'Điều kiện & vận hành', wide: true,
      title: 'C12. Cách xử lý khi dừng line và các lỗi từ kho trung tâm / hệ thống IT',
      fact: 'Khi 1 mã hết hàng, mô phỏng ghi nhận lượt thiếu nhưng không dừng nhịp chạy (115 giây/máy) của các mã còn lại (các phương án A, B, C đạt 0 dừng nên không bị ảnh hưởng).',
      issue: 'Mô phỏng chưa xét trường hợp kho trung tâm AMS hết hàng, lệch tồn trên kệ, rớt lệnh cấp phát từ hệ thống IT hoặc thùng lỗi NG ra nhánh đầu Bắc làm gián đoạn băng tải.',
      ask: 'Cần chốt: Chuẩn bị quy trình xử lý sự cố IT, hết tồn kho trung tâm và thùng NG đi kèm hệ thống xe tự hành.',
    },
  ];

  const checklistItems = isJa ? [
    { id: 'c1', txt: `<b>超高速${fastBCnt}品番の実配置確認（特に CONV STD6・STD18・STD11、DLP STD15 の4工程）</b>：後方3段棚（${fastB3tCnt}品番は単独で対応可）＋最上位${fastBHotCnt}工程の補助棚配置を現物確認する。` },
    { id: 'c2', txt: '<b>非オリコン倉庫（原点A）</b>：AGV 544箱/日に対する作業者数（最低2～3名相当）と並列積込バース数を決める。' },
    { id: 'c3', txt: '<b>ACR共用入庫量</b>：0 / 300 / 516箱/日のどれを前提とするか決め、ACR台数（9～18台）を確定する。' },
    { id: 'c4', txt: '<b>20秒充電の電力収支とCTU稼働率</b>：設備メーカーと電力収支を確認し、量産前CTU稼働率95%以上の改善計画を確定する。' },
    { id: 'c5', txt: `<b>シャッターピーク${fmt1(doorPeak)}回/時・EV交差・昼休憩運用</b>：シャッター開放の可否、完成品AGVとの交差ルール、昼休み中の補充・充電可否を決める。` },
  ] : [
    { id: 'c1', txt: `<b>${fastBCnt} mã tiêu thụ nhanh ở Phương án B (đặc biệt ${fastBHotCnt} trạm nóng CONV STD6, STD18, STD11, DLP STD15)</b>: rà soát bố trí giá sau 3 tầng (${fastB3tCnt} mã xếp gọn) cùng giá phụ mở rộng tại 4 trạm tiêu thụ cao nhất.` },
    { id: 'c2', txt: '<b>Kho ngoài Oricon (gốc A)</b>: chốt số công nhân cấp/dỡ liên tục (cần ít nhất 2 đến 3 người) và số chỗ đậu AGV song song cho 544 thùng/ngày.' },
    { id: 'c3', txt: '<b>Lượng nhập kho dùng chung ACR</b>: chốt mốc 0, 300 hay 516 thùng/ngày để khóa số lượng ACR (9 đến 18 xe).' },
    { id: 'c4', txt: '<b>Sạc 20 s và độ ổn định CTU</b>: xác nhận cân bằng pin 20 s/chuyến với nhà cung cấp xe và kế hoạch nâng độ ổn định CTU từ 27,3% lên tối thiểu 95%.' },
    { id: 'c5', txt: `<b>Cửa cuốn đỉnh ${fmt1(doorPeak)} lượt/giờ, hành lang EV và giờ nghỉ trưa</b>: chốt việc mở cửa cuốn, quy tắc giao cắt xe thành phẩm tại EV và việc xe có chạy nạp hàng, sạc pin lúc 11:30 đến 12:30 không.` },
  ];

  const groupDefs = isJa
    ? [
        { k: 'A', label: 'グループA: 最優先で決める課題（4件・台数と稼働成立に直結）' },
        { k: 'B', label: 'グループB: レイアウト・動線・付帯設備の課題（4件）' },
        { k: 'C', label: 'グループC: 未確定条件・実運用の課題（4件）' },
      ]
    : [
        { k: 'A', label: 'Nhóm A: 4 vấn đề cần chốt gấp (ảnh hưởng trực tiếp tới số xe và khả năng chạy thực tế)' },
        { k: 'B', label: 'Nhóm B: 4 vấn đề về mặt bằng, đường chạy và thiết bị phụ trợ' },
        { k: 'C', label: 'Nhóm C: 4 vấn đề về thông số đầu vào chưa chốt và vận hành thực tế' },
      ];

  const visibleGroups = issuesGroupFilter === 'all' ? groupDefs : groupDefs.filter(g => g.k === issuesGroupFilter);
  const cardsSectionHtml = visibleGroups.map(g => {
    const cards = issueCards.filter(c => c.group === g.k);
    return `<div class="issues-group-hdr">${g.label}</div>
      <div class="issues-grid">
        ${cards.map(c => `<article class="issue-card is-${c.sev}${c.wide ? ' is-wide' : ''}">
          <div class="issue-head">
            <h3 class="issue-title">${c.title}</h3>
            <span class="badge-sev is-${c.sev}">${c.sevTxt}</span>
          </div>
          <dl class="issue-dl">
            <dt>${isJa ? '現状・数値' : 'Số liệu hiện tại'}</dt><dd>${c.fact}</dd>
            <dt>${isJa ? '課題・懸念' : 'Vấn đề cần giải quyết'}</dt><dd>${c.issue}</dd>
          </dl>
          ${c.tableHtml || ''}
          <div class="issue-ask">${c.ask}</div>
        </article>`).join('')}
      </div>`;
  }).join('');

  const checkedCount = checklistItems.filter(it => issuesCheckedSet.has(it.id)).length;

  const q7List = sn.q7_hanazaki_pull || [];
  const q7RowsHtml = q7List.map(r => {
    const fl = r.fleet || {};
    const u = r.util_pct || {};
    const lt = r.lead_time_s || {};
    const st = r.stops || {};
    const stopCnt = Number(st.mean_total || 0);
    const earlyMin = st.earliest_stop_s > 0 ? `${(st.earliest_stop_s / 60).toFixed(1)} ${isJa ? '分' : 'ph'}` : '—';
    const maxU = Math.max(u.ACR || 0, u.CTU || 0, u.AGV || 0, u.AMM || 0);
    const badgeHtml = stopCnt > 0.05
      ? `<span class="fast-badge is-crit">${isJa ? `停止 ${fmt1(stopCnt)}回（最短 ${earlyMin}）` : `Dừng ${fmt1(stopCnt)} lần (sớm nhất ${earlyMin})`}</span>`
      : (maxU > 80.5
        ? `<span class="fast-badge is-warn">${isJa ? `0停止（負荷高 ${maxU.toFixed(1)}%）` : `0 dừng (tải cao ${maxU.toFixed(1)}%)`}</span>`
        : `<span class="fast-badge" style="background:#dcfce7;color:#166534">${isJa ? '0停止・安全運用' : '0 dừng · An toàn'}</span>`);
    const rowLbl = isJa
      ? (r.key === 'pull_box_place' ? '確定方式：作業台配置トリガー＋高消費バッファ（案B 59台）'
        : r.key === 'pull_legacy_piece' ? '旧方式対照：CTU端数個数トリガー（案B 59台）'
        : r.key === 'pull_box_place_1box' ? '検証：全品番1箱固定（高消費バッファなし・59台）'
        : r.key === 'pull_bp_56' ? '台数検証：56台（ACR 14・CTU 25・AGV 15・AMM 2）'
        : r.key === 'pull_bp_54' ? '台数検証：54台（ACR 13・CTU 24・AGV 15・AMM 2）'
        : r.label)
      : r.label;
    return `<tr>
      <td><b>${escapeHtml(rowLbl)}</b></td>
      <td class="num-col">${r.total_vehicles} (${fl.ACR}/${fl.CTU}/${fl.AGV}/${fl.AMM})</td>
      <td class="num-col">${fmt1(u.ACR)} / ${fmt1(u.CTU)} / ${fmt1(u.AGV)} / ${fmt1(u.AMM)}%</td>
      <td class="num-col">${Math.round(lt.CTU_avg || 0)}s / ${Math.round(lt.CTU_p95 || 0)}s</td>
      <td class="num-col">${Math.round(lt.AGV_p95 || 0)}s</td>
      <td>${badgeHtml}</td>
    </tr>`;
  }).join('');
  const q7OneBox = q7List.find(r => r.key === 'pull_box_place_1box');
  const early1BoxMin = q7OneBox && q7OneBox.stops && q7OneBox.stops.earliest_stop_s > 0
    ? (q7OneBox.stops.earliest_stop_s / 60).toFixed(1)
    : '7.7';
  const q7CardHtml = q7List.length ? `
    <div class="card">
      <h2>${isJa
        ? '0. 確定した払い出し方式の検証（作業台に箱を置いた時点で残数減算開始・全3種統一）'
        : '0. Đối chiếu quy tắc gọi hàng mới (Đặt thùng lên bàn thao tác → đếm ngược gọi thùng tiếp · áp dụng cả 3 loại thùng)'}</h2>
      <p class="lead">${isJa
        ? `オリコン（CTU）・非オリコン（AGV）・セルコン（AMM）の全488品番を「作業台に新しい箱を置いた時点から、生産ペース115秒/台ごとに残数を自動減算し、要求条件の基本供給時間＋渋滞・異常余裕 2×タクト（230秒）分の残数に到達したタイミングで＋1箱を自動呼出する」方式へ統一しました（AMMは最大5個/回・余裕900秒なし、AGVは混載待300s＋往路＋供給回収100s）。案Bでは ${leanB1BoxCnt}/488品番（${(leanB1BoxCnt / 4.88).toFixed(1)}%）が工程1箱保持となり、複数箱が必要なのは超高速${fastBCnt}品番（先頭：K6 3V2L700140 ${bufTop1}箱、K18 3V2XC29011 ${bufTop2}箱、K11 3V2ND29010 ${bufTop3}箱、DLP K15 3V2L712010 ${bufTop4}箱）のみです。`
        : `Toàn bộ 488 mã (thùng Oricon, ngoài Oricon, hộp Cellcon) đã thống nhất theo công thức bảng yêu cầu: khi công nhân đặt thùng mới lên bàn thao tác, hệ thống tự bắt đầu đếm ngược theo nhịp 115 giây/máy và gọi thêm 1 thùng tại ngưỡng = Thời gian cấp đường thông + 2×Takt (230 giây) (AGV: chờ gom 300s + đi + cấp & thu vỏ 100s; CTU: ACR 340s + băng tải 194s + đổi thùng 26s + đi; AMM: đi + thao tác 5×127s, tối đa 5 hộp/chuyến, bỏ dự phòng 900s). Ở Phương án B, ${leanB1BoxCnt}/488 mã (${(leanB1BoxCnt / 4.88).toFixed(1).replace('.', ',')}%) chỉ giữ 1 thùng trên công đoạn; chỉ còn ${fastBCnt} mã tiêu thụ nhanh (dẫn đầu: K6 3V2L700140 ${bufTop1} thùng, K18 3V2XC29011 ${bufTop2} thùng, K11 3V2ND29010 ${bufTop3} thùng, DLP K15 3V2L712010 ${bufTop4} thùng) cần giữ nhiều hơn 1 thùng.`}</p>
      <div tabindex="0" role="region" aria-labelledby="q7-pull-cap" class="table-wrapper">
        <table class="q7-table" id="q7-pull-table">
          <caption id="q7-pull-cap">${isJa
            ? '払い出し方式・予備箱有無・台数差の5日間×5試行比較（入庫300箱/日・CTU稼働率95%）'
            : 'So sánh 5 ngày × 5 lượt giữa quy tắc mới, cách cũ, ép chỉ 1 thùng/mã và chênh lệch số xe (nhập 300 th/ngày, CTU 95%)'}</caption>
          <thead>
            <tr>
              <th>${isJa ? '条件・方式' : 'Kịch bản đối chiếu'}</th>
              <th class="num-col">${isJa ? '台数 (ACR/CTU/AGV/AMM)' : 'Số xe (ACR/CTU/AGV/AMM)'}</th>
              <th class="num-col">${isJa ? '稼働率 (%)' : 'Hiệu suất (%)'}</th>
              <th class="num-col" title="${isJa ? '全供給の平均時間 ／ 95%の便がこの時間以内に到着' : 'Thời gian trung bình / mức thời gian mà 95% số chuyến CTU giao xong kịp (chỉ 5% chuyến kẹt nặng mới lâu hơn)'}">${isJa ? 'CTU 供給時間 (平均 / 95%完了)' : 'TG cấp CTU (TB / 95% chuyến)'}</th>
              <th class="num-col" title="${isJa ? '95%のAGV便がこの時間以内に到着' : 'Mức thời gian mà 95% số chuyến AGV giao xong kịp'}">${isJa ? 'AGV 供給時間 (95%完了)' : 'TG cấp AGV (95% chuyến)'}</th>
              <th>${isJa ? 'ライン停止判定' : 'Kết quả dừng line'}</th>
            </tr>
          </thead>
          <tbody>${q7RowsHtml}</tbody>
        </table>
      </div>
      <div class="fast11-sim-bar" style="margin-block-start:8px;">
        <button type="button" class="fast11-sim-btn is-ok" data-run-fast11="4line_recommended">${isJa ? '3D再生：確定方式＋高消費バッファ（59台・2×タクト余裕）' : 'Chạy 3D: Quy tắc mới + đệm mã nhanh (59 xe · +2×Takt)'}</button>
        <button type="button" class="fast11-sim-btn is-crit" data-run-fast11="pull_box_place_1box">${isJa ? `3D再生：全品番1箱固定（バッファなし・${early1BoxMin}分で停止）` : `Chạy 3D: Ép chỉ 1 thùng/mã (không đệm · dừng ở ${early1BoxMin.replace('.', ',')} ph)`}</button>
        <button type="button" class="fast11-sim-btn" data-run-fast11="pull_legacy_piece">${isJa ? '3D再生：旧方式対照（CTU端数個数）' : 'Chạy 3D: Đối chiếu cách cũ (CTU gọi theo pcs)'}</button>
      </div>
    </div>` : '';

  const activePlanLblJa = issuesFastPlanMode === 'A'
    ? '案A（CTU 100%・9 ACR）'
    : (issuesFastPlanMode === 'C' ? '案C（CTU 90%・18 ACR）' : '案B 推奨（CTU 95%・14 ACR）');
  const activePlanLblVi = issuesFastPlanMode === 'A'
    ? 'Phương án A (CTU 100% · 9 ACR)'
    : (issuesFastPlanMode === 'C' ? 'Phương án C (CTU 90% · 18 ACR)' : 'Phương án B đề xuất (CTU 95% · 14 ACR)');

  const glossaryItems = isJa ? [
    { t: '基本供給時間 ＋ 渋滞・異常余裕 2×タクト（230秒）', d: '要求条件ファイル通りの基本供給時間（<b>CTU</b>：ACR 340s＋コンベア194s＋交換26s＋往路、<b>AGV</b>：混載待300s＋往路＋供給回収100s、<b>AMM</b>：往路＋5×127s）に、渋滞・異常余裕として一律 <b>2×タクト（2×115s＝230秒）</b> を加算して発注点を算出します。' },
    { t: '発注点（自動呼出のしきい値）', d: '次の1箱を自動呼出する残数の目安です。<b>切上げ((基本供給時間 + 230秒) ÷ 115秒/台) × 1台あたり使用数</b> で算出し、残数がこの値以下になると車両を自動配車します。' },
    { t: '作業台配置からの省スペース補充（PULL）', d: '作業台に新しい箱を置いた時点から <b>115秒/台</b> ごとに残数を自動カウントダウンし、発注点に達した時点で＋1箱を呼出します。案Bでは <b>${leanB1BoxCnt}/488品番</b> が工程1箱保持で成立します。' },
    { t: '生産ペース（タクト 115秒/台）', d: '各ラインが <b>115秒ごとに1台</b> 生産する速度です（実稼働7.6時間で <b>238台/日</b>、休憩10:00・昼11:30–12:30・15:00はラインと車両が同時停止）。' },
    { t: '4車種と3種類の箱', d: '<b>ACR</b>（AMS倉庫内）、<b>CTU</b>（<b>ORI-CON</b> を1箱届けて空箱1箱を回収する1対1搬送）、<b>AGV</b>（<b>非ORI-CON</b> を最大300秒待ちで別工程最大3箱混載）、<b>AMM</b>（小物箱 <b>CELL-CON</b> を <b>HAN-CON</b> に最大5個載せて搬送）。' },
    { t: 'CTU稼働安定率（100% / 95% / 90%）と稼働率（≤80%）', d: '<b>CTU稼働安定率</b> は小停止（平均3分復旧）を除いた正常稼働割合（95%＝5%分の小停止を想定）。各車種の <b>稼働率（%）</b> はピーク余裕のため <b>80%以下</b> を安全目安としています。' },
    { t: 'STD棚・後方1〜3段棚・補助棚', d: '<b>STD棚</b> はライン横の供給口（計80箇所）、<b>後方棚</b> は消費量に応じた1〜3段の保管棚です。<b>補助棚</b> は4箱以上必要な超高速工程のみ追加します。' },
    { t: 'HAN_C棚・Baffa・Matecon PC', d: '<b>HAN_C棚</b> は空HAN-CON 96箱の重力スライド棚、<b>Baffa</b> はEV3横の空CELL-CON仕分け用バッファコンベア、<b>Matecon（ACR/CTU）</b> はAMSコンベア南端の制御PC 2台です。' },
  ] : [
    { t: 'Công thức ngưỡng gọi hàng chuẩn: Đường thông + 2×Takt (230 s)', d: 'Tính đúng theo bảng yêu cầu khách hàng: <b>CTU</b> = ACR 340s + Băng tải 194s + Đổi thùng 26s + Đi; <b>AGV</b> = Chờ gom 300s + Đi + Cấp & thu vỏ 100s; <b>AMM</b> = Đi + Thao tác 5×127s (bỏ dự phòng 900s). Phần kẹt đường & lỗi đặt cố định <b>+ 2×Takt (2×115s = 230 s)</b> cho cả 3 loại xe.' },
    { t: 'Ngưỡng gọi hàng (điểm phát lệnh gọi xe)', d: 'Số pcs linh kiện còn lại trên công đoạn làm mốc gọi thùng mới. Tính bằng: <b>Làm tròn lên((Đường thông + 230 s) ÷ 115 giây/máy) × số pcs/máy</b>. Tồn kho giảm tới mức này là xe tự động xuất phát.' },
    { t: 'Cách gọi bù khi đặt thùng lên bàn (kéo bù gọn nhẹ / PULL)', d: 'Khi công nhân đặt thùng mới lên bàn thao tác, hệ thống bắt đầu đếm ngược lượng hàng còn lại theo nhịp <b>115 giây/máy</b> (chưa gọi xe ngay), tới ngưỡng mới gọi thêm 1 thùng. Với công thức +2×Takt, có <b>${leanB1BoxCnt}/488 mã</b> chỉ cần giữ đúng <b>1 thùng</b> trên công đoạn.' },
    { t: 'Nhịp sản xuất (Takt 115 giây/máy)', d: 'Cứ mỗi <b>115 giây</b>, mỗi dây chuyền hoàn thành 1 máy (tương đương <b>238 máy/ngày</b> trong 7,6 giờ chạy thực tế; các khung nghỉ 10:00, trưa 11:30–12:30 và 15:00 dây chuyền và xe cùng tạm dừng).' },
    { t: '4 loại xe & 3 loại thùng linh kiện', d: '<b>ACR</b> (lấy/cất thùng trong kho AMS), <b>CTU</b> (chở thùng <b>Oricon / ORI-CON</b> chạy 1 đổi 1: mang 1 thùng đầy đổi lấy 1 vỏ rỗng), <b>AGV</b> (chở thùng <b>ngoài Oricon / 非ORI-CON</b>, chờ gom tối đa 300 giây/chuyến để chở tối đa 3 thùng khác công đoạn), <b>AMM</b> (chở hộp nhỏ <b>Cellcon</b> xếp trong thùng <b>HAN-CON</b>, tối đa 5 hộp/chuyến).' },
    { t: 'Độ ổn định CTU (100% / 95% / 90%) & Tỷ lệ hoạt động (≤80%)', d: '<b>Độ ổn định CTU</b> là phần trăm thời gian xe chạy bình thường không dừng lỗi nhỏ (95% nghĩa là dự phòng 5% thời gian sửa lỗi, trung bình 3 phút/lần). <b>Tỷ lệ hoạt động (%)</b> mỗi đội xe nên giữ <b>từ 80% trở xuống</b> để còn dư sức tải giờ cao điểm.' },
    { t: 'Giá STD, giá sau 1–3 tầng & giá phụ', d: '<b>Giá STD</b> là kệ nhận thùng cạnh bàn thao tác (80 giá cho 4 line). <b>Giá sau</b> đặt sau lưng công nhân có 1 đến 3 tầng tùy mức tiêu thụ. <b>Giá phụ</b> chỉ cần kê thêm ở các trạm siêu nhanh cần từ 4 thùng trở lên.' },
    { t: 'Giá HAN_C棚, Baffa & máy tính Matecon', d: '<b>Giá HAN_C棚</b> là kệ trượt chứa 96 vỏ thùng HAN-CON rỗng; <b>Baffa</b> là băng tải đệm tại trạm phân loại vỏ nhựa (P) / kim loại (S) cạnh thang máy EV3; <b>Matecon ACR / CTU</b> là 2 máy tính điều phối lệnh ở đầu Nam băng tải kho AMS.' },
  ];

  el.innerHTML = `
    <div class="issues-hero">
      <div class="issues-hero-top">
        <div>
          <h2>${isJa ? '検討課題・未確定事項一覧（会議用）' : 'Danh sách điểm vấn đề cần giải quyết'}</h2>
          <p>${isJa
            ? `要求条件表（Dữ liệu mô phỏng 4 line 1 (2).xlsx）、レイアウト図（Total layout.2・Detail layout）、5日間シミュレーション（案B ${totalVehB}台）から抽出した12課題と、統一発注点基準（基本供給時間＋2×タクト 230秒）に基づく超高速${fastBCnt}品番の実運用検証です。`
            : `12 điểm vấn đề cần giải quyết và kiểm chứng thực tế nhóm mã tiêu thụ nhanh theo công thức ngưỡng gọi hàng chuẩn (Đường thông + 2×Takt = 230 s; ${fastBCnt} mã cần >1 thùng, ${leanB1BoxCnt} mã chỉ giữ 1 thùng; đối chiếu bảng yêu cầu Dữ liệu mô phỏng 4 line 1 (2).xlsx, Detail layout, Total layout.2 và mô phỏng 5 ngày ${totalVehB} xe).`}</p>
        </div>
        <div class="issues-kpis">
          <span class="issues-kpi-pill is-crit">${isJa ? `複数箱必要（案${issuesFastPlanMode}）：${allFast.length}品番（CTU ${ctuFastCnt}・AGV ${agvFastCnt}）` : `Cần >1 thùng (PA ${issuesFastPlanMode}): ${allFast.length} mã (${ctuFastCnt} CTU · ${agvFastCnt} AGV)`}</span>
          <span class="issues-kpi-pill is-warn">${isJa ? '要検討課題：12件（A4 / B4 / C4）' : 'Vấn đề cần bàn: 12 mục (A4 · B4 · C4)'}</span>
          <span class="issues-kpi-pill is-info">${isJa ? `確認済：${checkedCount}/${checklistItems.length}` : `Đã chốt họp: ${checkedCount}/${checklistItems.length}`}</span>
        </div>
      </div>
      <details class="issues-glossary" id="issues-glossary-box"${issuesGlossaryOpen ? ' open' : ''}>
        <summary>${isJa
          ? '用語と計算基準のかんたん解説（基本時間＋2×タクト 230秒・115秒/台・1対1搬送・300秒混載待ち・AMM最大5個…）— クリックで開閉'
          : 'Giải thích nhanh các thuật ngữ & cách tính (Đường thông + 2×Takt 230s, nhịp 115 giây/máy, chạy 1 đổi 1, chờ gom 300 s, AMM 5 hộp…) — Bấm để xem'}</summary>
        <dl class="glossary-grid">
          ${glossaryItems.map(g => `<div class="glossary-item"><dt>${g.t}</dt><dd>${g.d}</dd></div>`).join('')}
        </dl>
      </details>
    </div>

    ${q7CardHtml}

    <div class="card">
      <h2>${isJa
        ? `1. 複数箱の予備が必要な超高速品番一覧（${activePlanLblJa}：計 ${allFast.length}品番 ＝ CTU ${ctuFastCnt}・AGV ${agvFastCnt} / 残り ${lean1BoxCnt}品番は1箱保持）`
        : `1. Danh sách đủ ${allFast.length} mã tiêu thụ nhanh cần >1 thùng (${activePlanLblVi} · ${ctuFastCnt} CTU · ${agvFastCnt} AGV · còn lại ${lean1BoxCnt} mã chỉ giữ 1 thùng)`}</h2>
      <p class="lead">${isJa
        ? `統一発注点基準（要求条件の基本供給時間＋渋滞・異常余裕 2×タクト＝230秒）で計算すると、${activePlanLblJa} では全488品番中 ${lean1BoxCnt}品番（AMM 75品番を含む）が工程1箱保持となり、複数箱の予備が必要なのは ${allFast.length}品番のみです（うち ${fit3tCnt}品番は後方3段棚単体で収容可、${hotAuxCnt}品番は3段棚＋補助棚）。下のボタンで案A/B/Cの切替や3D再生比較ができます。`
        : `Tính theo công thức ngưỡng gọi hàng chuẩn (thời gian cấp đường thông đúng theo file dữ liệu mô phỏng + dự phòng kẹt đường & lỗi 2×Takt = 230 s), ở ${activePlanLblVi} có ${lean1BoxCnt}/488 mã (gồm toàn bộ 75 mã AMM và 127/127 mã FUSER) chỉ cần giữ 1 thùng trên công đoạn; chỉ ${allFast.length} mã tiêu thụ nhanh cần >1 thùng (trong đó ${fit3tCnt} mã xếp vừa gọn giá sau 3 tầng, ${hotAuxCnt} mã cần thêm giá phụ). Bấm chọn từng Phương án A / B / C hoặc chạy thử trực tiếp trên 3D/2D bên dưới.`}</p>
      <div class="issues-toolbar">
        <div class="issues-filter-group" role="group" aria-label="${isJa ? '車種で絞り込み' : 'Lọc theo loại xe'}">
          <button type="button" class="chip-btn" data-fast-mode="all" aria-pressed="${issuesFastModeFilter === 'all'}">${isJa ? `すべて (${allFast.length})` : `Tất cả (${allFast.length} mã)`}</button>
          <button type="button" class="chip-btn" data-fast-mode="CTU" aria-pressed="${issuesFastModeFilter === 'CTU'}">${isJa ? `CTU のみ (${ctuFastCnt})` : `Chỉ CTU (${ctuFastCnt} mã)`}</button>
          <button type="button" class="chip-btn" data-fast-mode="AGV" aria-pressed="${issuesFastModeFilter === 'AGV'}">${isJa ? `AGV のみ (${agvFastCnt})` : `Chỉ AGV (${agvFastCnt} mã)`}</button>
        </div>
        <div class="issues-filter-group" role="group" aria-label="${isJa ? '基準案を切替' : 'Chọn phương án đối chiếu'}">
          <button type="button" class="chip-btn" data-fast-plan="A" aria-pressed="${issuesFastPlanMode === 'A'}">${isJa ? `案A（CTU 100%・${fastA.length}品番）` : `Phương án A (CTU 100% · ${fastA.length} mã)`}</button>
          <button type="button" class="chip-btn" data-fast-plan="B" aria-pressed="${issuesFastPlanMode === 'B'}">${isJa ? `案B 推奨（CTU 95%・${fastB.length}品番）` : `Phương án B (CTU 95% · ${fastB.length} mã)`}</button>
          <button type="button" class="chip-btn" data-fast-plan="C" aria-pressed="${issuesFastPlanMode === 'C'}">${isJa ? `案C（CTU 90%・${fastC.length}品番）` : `Phương án C (CTU 90% · ${fastC.length} mã)`}</button>
        </div>
      </div>
      <div tabindex="0" role="region" aria-labelledby="fast-parts-cap" class="table-wrapper fast-table-wrap">
        <table class="fast-table">
          <caption id="fast-parts-cap">${isJa
            ? `対象 ${visibleFast.length}/${allFast.length} 品番（生産ペース 115秒/台・238台/日・速度 25 m/分・${activePlanLblJa}）`
            : `Hiển thị ${visibleFast.length}/${allFast.length} mã tiêu thụ nhanh (nhịp 115 giây/máy · 238 máy/ngày · tốc độ 25 m/phút · ${activePlanLblVi})`}</caption>
          <thead>
            <tr>
              <th class="num-col">#</th>
              <th>${isJa ? '車種' : 'Loại xe'}</th>
              <th>${isJa ? '品番・品名' : 'Mã & Tên linh kiện'}</th>
              <th>${isJa ? 'ライン・工程・STD' : 'Line · Công đoạn · Giá STD'}</th>
              <th>${isJa ? '入数・消費速度' : 'Đóng gói & Tiêu thụ'}</th>
              <th>${isJa ? '距離・供給所要時間' : 'Quãng đường & Thời gian cấp'}</th>
              <th>${isJa ? '推奨箱数・配置案' : 'Sức chứa & Bố trí giá'}</th>
              <th>${isJa ? '超過要因・条件' : 'Điều kiện vận hành'}</th>
              <th>${isJa ? '確認' : 'Xem'}</th>
            </tr>
          </thead>
          <tbody>${fastRowsHtml}</tbody>
        </table>
      </div>
      <div class="issues-proof-callout">
        ${isJa
          ? `<b>案B（${totalVehB}台）5日間×5試行の3条件比較：</b><br>
            ① <b>柔軟配置（1〜3段棚＋上位4工程補助棚）</b>：停止 <b>${fmt1(sFlex)}回</b>（0/5試行） · ② <b>後方3段棚のみ（CTU最大6箱・AGV最大5箱・補助棚なし）</b>：停止 <b>${fmt1(sThree)}回</b>（${sThreeSeeds}/${sThreeN}試行・${sThree === 0 ? `実レイアウトの3段棚で全${fastBCnt}品番を吸収可能` : 'ほぼ0停止だが上位工程の補助棚で0/5達成'}） · ③ <b>旧固定仮定（CTU 3箱・AGV 2箱）</b>：停止 <b>${fmt1(sRigid)}回</b>（5/5試行・開始 ${earlyRigidMin}分で初回停止）。`
          : `<b>Kết quả mô phỏng thực tế 5 ngày × 5 lượt cho ${fastBCnt} mã nhanh trên Phương án B (${totalVehB} xe):</b><br>
            ① <b>Linh hoạt theo ngày (1–3 tầng + giá phụ 4 trạm nóng)</b>: dừng <b>${fmt1(sFlex)} lần</b> (0/5 lượt) ·
            ② <b>Chỉ 1 giá sau 3 tầng (≤6 CTU / ≤5 AGV · chưa kê giá phụ)</b>: dừng <b>${fmt1(sThree)} lần</b> (${sThreeSeeds}/${sThreeN} lượt${sThree === 0 ? ' — chứng minh giá 3 tầng thực tế tại xưởng đã đủ gánh trọn nhóm mã nhanh' : ' — sát ngưỡng an toàn, cần thêm giá phụ ở 4 trạm nóng để đạt 0/5 tuyệt đối'}) ·
            ③ <b>Giả định cứng cũ (≤3 CTU / ≤2 AGV)</b>: dừng <b>${fmt1(sRigid)} lần</b> (5/5 lượt, dừng sớm nhất ở phút <b>${earlyRigidMin.replace('.', ',')}</b>).`}
        <div class="fast11-sim-bar">
          <button type="button" class="fast11-sim-btn is-ok" data-run-fast11="4line_recommended">${isJa ? '3D再生：柔軟配置（1〜3段＋補助棚・0停止）' : 'Chạy 3D: Linh hoạt theo ngày (1–3 tầng + giá phụ · 0 dừng)'}</button>
          <button type="button" class="fast11-sim-btn" data-run-fast11="fast11_three_tier">${isJa ? `3D再生：後方3段棚のみ（補助棚なし・${sThree === 0 ? '0停止' : `${fmt1(sThree)}回`}）` : `Chạy 3D: Chỉ 1 giá 3 tầng (chưa kê giá phụ · ${sThree === 0 ? '0 dừng' : `${fmt1(sThree)} lần`})`}</button>
          <button type="button" class="fast11-sim-btn is-crit" data-run-fast11="fast11_rigid">${isJa ? '3D再生：旧固定上限 3/2箱（停止を再現）' : 'Chạy 3D: Ép cứng 3/2 cũ (xem dừng line)'}</button>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="issues-toolbar" style="margin-block-end:4px;">
        <h2 style="margin:0;">${isJa ? '2. 解決が必要な12の課題' : '2. Chi tiết 12 điểm vấn đề cần giải quyết'}</h2>
        <div class="issues-filter-group" role="group" aria-label="${isJa ? '課題グループで絞り込み' : 'Lọc nhóm vấn đề'}">
          <button type="button" class="chip-btn" data-issue-grp="all" aria-pressed="${issuesGroupFilter === 'all'}">${isJa ? 'すべて (12)' : 'Tất cả (12)'}</button>
          <button type="button" class="chip-btn" data-issue-grp="A" aria-pressed="${issuesGroupFilter === 'A'}">${isJa ? 'A: 最優先 (4)' : 'Nhóm A: Chốt gấp (4)'}</button>
          <button type="button" class="chip-btn" data-issue-grp="B" aria-pressed="${issuesGroupFilter === 'B'}">${isJa ? 'B: 動線・設備 (4)' : 'Nhóm B: Mặt bằng (4)'}</button>
          <button type="button" class="chip-btn" data-issue-grp="C" aria-pressed="${issuesGroupFilter === 'C'}">${isJa ? 'C: 条件・運用 (4)' : 'Nhóm C: Điều kiện (4)'}</button>
        </div>
      </div>
      ${cardsSectionHtml}
    </div>

    <div class="card">
      <div class="issues-toolbar">
        <h2 style="margin:0;">${isJa ? '3. 会議で確認・決定する5項目（自動保存）' : '3. 5 mục cần chốt trong buổi họp (tự lưu trên máy)'}</h2>
        <button type="button" class="chip-btn" id="btn-issues-reset-chk">${isJa ? 'チェック解除' : 'Xóa dấu tích'}</button>
      </div>
      <ul class="checklist-list">
        ${checklistItems.map(it => {
          const done = issuesCheckedSet.has(it.id);
          return `<li><label class="checklist-item${done ? ' is-done' : ''}">
            <input type="checkbox" data-issue-chk="${it.id}"${done ? ' checked' : ''}>
            <span class="checklist-txt">${it.txt}</span>
          </label></li>`;
        }).join('')}
      </ul>
    </div>
  `;

  const glossEl = el.querySelector('#issues-glossary-box');
  if (glossEl) {
    glossEl.addEventListener('toggle', () => {
      issuesGlossaryOpen = glossEl.open;
    });
  }
  el.querySelectorAll('[data-fast-mode]').forEach(btn => {
    btn.addEventListener('click', () => {
      issuesFastModeFilter = btn.dataset.fastMode;
      renderIssues();
    });
  });
  el.querySelectorAll('[data-fast-plan]').forEach(btn => {
    btn.addEventListener('click', () => {
      issuesFastPlanMode = btn.dataset.fastPlan;
      renderIssues();
    });
  });
  el.querySelectorAll('[data-issue-grp]').forEach(btn => {
    btn.addEventListener('click', () => {
      issuesGroupFilter = btn.dataset.issueGrp;
      renderIssues();
    });
  });
  el.querySelectorAll('[data-issue-chk]').forEach(cb => {
    cb.addEventListener('change', () => {
      const cid = cb.dataset.issueChk;
      if (cb.checked) issuesCheckedSet.add(cid);
      else issuesCheckedSet.delete(cid);
      saveIssuesChecks();
      renderIssues();
    });
  });
  const rstBtn = el.querySelector('#btn-issues-reset-chk');
  if (rstBtn) {
    rstBtn.addEventListener('click', () => {
      issuesCheckedSet.clear();
      saveIssuesChecks();
      renderIssues();
    });
  }
  el.querySelectorAll('[data-jump-st]').forEach(btn => {
    btn.addEventListener('click', () => {
      const stKey = btn.dataset.jumpSt;
      const skuIdx = Number(btn.dataset.jumpSku);
      activateMainTab(document.getElementById('tab-3d'), false);
      selectStation(stKey, true, Number.isFinite(skuIdx) ? skuIdx : null, null, true);
    });
  });
  el.querySelectorAll('[data-run-fast11]').forEach(btn => {
    btn.addEventListener('click', async () => {
      const scKey = btn.dataset.runFast11;
      whatIfDirty = false;
      activateMainTab(document.getElementById('tab-3d'), false);
      await loadScenario(scKey);
      if (scKey === 'fast11_rigid' || scKey === 'pull_box_place_1box') {
        const sc = DES_TRACES && DES_TRACES.scenarios[scKey];
        if (sc && sc.first_stop_s !== null) {
          simTime = Math.min(sc.horizon_s, sc.first_stop_s + 10);
        }
      }
      selectStation('CONVEYING ASSY|STD6', true, null, null, scKey === 'pull_box_place_1box');
    });
  });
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
          <li>下部の青い <b>再生</b> ボタン（または <b>Space</b> キー）を押します。初期倍率はプレゼン見やすい <b>5x</b>（<b>1x～600x</b> 切替可）です。通常画面でも全画面でも <b>← / →</b> キーで <b>±5秒</b>（<b>Shift + ← / →</b> で <b>±60秒</b>）のコマ戻し・早送りができます。</li>
          <li>右欄の <b>状態カラー（チェックで抽出）</b> で <b>待機・渋滞</b> にチェックを入れると、1車線追越不可・2 m間隔保持の上で連なり待機する車両とタイムチャート上の待機区間だけを強調し、下の <b>待機・渋滞の内訳</b> で車種別％と主な渋滞箇所を確認できます。</li>
        </ol>
      </div>
      <div class="guide-card">
        <h2>2. マウス操作と主なボタン</h2>
        <ul class="guide-list">
          <li><span class="guide-key">3D表示</span><span>左ドラッグで回転、右ドラッグで平行移動、マウスホイールで拡大縮小できます。</span></li>
          <li><span class="guide-key">視点ボタン（6種）と全画面操作</span><span>3D画面の左上：工場全体、倉庫・コンベア、FUSER・CONV、DLP・IMAGE、HAN_C棚、工程クローズアップへ即座に移動します。右上の <b>全画面</b> ボタンを押すと下部に専用バー（再生/停止・-5s/+5s・倍率・シークバー・時刻）が表示され、<b>Space</b> で再生/一時停止、<b>← / →</b> で ±5秒（<b>Shift</b> で ±60秒）操作できます。</span></li>
          <li><span class="guide-key">1日目(月)～5日目(金)・STD棚在庫</span><span>再生バーで <b>1日目(月)～5日目(金)</b> の全5日間（136,850秒・実稼働7.6h/日）を切替可能。工場時刻 <b>07:45～17:15</b> の休憩（10:00–10:10、昼 11:30–12:30、15:00–15:10）はライン・車両とも同時停止します。<b>リアルタイム在庫</b> では80箇所のSTD棚が在庫状態（緑＝安全、黄＝発注点以下で搬送待ち＋車両への信号線、緑点滅＝供給直後、赤＝欠品）で変化し、棚クリックで品番別在庫と棚在庫の推移グラフを表示します。</span></li>
          <li><span class="guide-key">1日目初期在庫 3パターン</span><span>上部 <b>案の選択</b> および集計表の <b>1日目初期在庫</b> タブで <b>初期在庫=0（488品番空）</b>・<b>各1箱</b>・<b>安定在庫</b> の3パターンを比較できます。</span></li>
          <li><span class="guide-key">ACR / CTU / AGV / AMM</span><span>画面の右上：車種ごとの表示 / 非表示を切り替え、特定車種だけを追跡できます。</span></li>
          <li><span class="guide-key">UI非表示 / UIを再表示</span><span>画面の右上スイッチ（または <b>H</b> キー）：文字ラベル・ボタン・ダッシュボード・配車ラインを全て隠し、車両や箱の動きだけを全画面で観賞できます。右上のコンパクトバーから <b>AMS倉庫（1キー）</b>・<b>組立ライン（2キー）</b>・<b>AMSライン全体配置（3キー）</b> の3視点へ滑らかに移動でき、<b>UIを再表示</b>（または <b>H / Esc</b>）で元に戻せます。</span></li>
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
          <tr><th><span class="swatch" style="display:inline-block;background:var(--st-charge)"></span> 緑（充電中）</th><td>Total layout.2 記載の充電ポイントで各20秒充電：<b>青丸C（CTU・EV左側）</b>、<b>緑丸A（AMM・EV左側下方）</b>、<b>黄丸A（AGV・EV右側シャッター横）</b>、および<b>紫丸R（ACR Block 3・Block 2の2箇所、西側コンベア横）</b>。</td></tr>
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
        <h2>5. よく出る用語・計算基準のかんたん辞典</h2>
        <table class="guide-table"><tbody>
          <tr><th>基本供給時間 ＋ 2×タクト（230秒）</th><td>要求条件ファイル通りの基本供給時間（<b>CTU</b>：ACR 340s＋コンベア194s＋交換26s＋往路、<b>AGV</b>：混載待300s＋往路＋供給回収100s、<b>AMM</b>：往路＋5×127s）に、渋滞・異常余裕として <b>2×タクト（230秒）</b> を加算して発注点を決めています。</td></tr>
          <tr><th>発注点（呼出のしきい値）</th><td>次の1箱を自動呼出する残数の目安です。<b>切上げ((基本供給時間 + 230秒) ÷ 115秒/台) × 1台あたり使用数</b> で算出し、残数がこの値以下になると自動で車両を配車します。</td></tr>
          <tr><th>省スペース補充方式（PULL）</th><td>作業台に新しい箱を置いた時点から <b>115秒/台</b> ごとに残数を自動カウントダウンし、発注点に達したら＋1箱を呼出します。<b>481/488品番</b> が工程1箱保持となり、超高速7品番のみ予備箱を置きます。</td></tr>
          <tr><th>生産ペース（タクト 115秒/台）</th><td>各ラインが <b>115秒ごとに1台</b> 生産する速度です（実稼働7.6時間で <b>238台/日</b>、休憩10:00・昼11:30–12:30・15:00はラインと車両が同時停止）。</td></tr>
          <tr><th>4車種と3種類の箱</th><td><b>ACR</b>（AMS倉庫内入出庫）、<b>CTU</b>（<b>ORI-CON</b> を1箱届けて空箱1箱を持ち帰る1対1搬送）、<b>AGV</b>（<b>非ORI-CON</b> を最大300秒待ちで別工程最大3箱混載）、<b>AMM</b>（小物箱 <b>CELL-CON</b> を <b>HAN-CON</b> に最大5個載せて搬送）。</td></tr>
          <tr><th>CTU稼働安定率（95%）と稼働率（≤80%）</th><td><b>CTU稼働安定率</b> は小停止（平均3分復旧）を除いた正常稼働割合（95%＝5%の小停止を想定）。各車種の <b>稼働率（%）</b> はピーク余裕を残すため <b>80%以下</b> を安全目安としています。</td></tr>
          <tr><th>STD棚・後方1〜3段棚・補助棚</th><td><b>STD棚</b> はライン横の供給口（計80箇所）、<b>後方棚</b> は消費量に応じた1〜3段の保管棚です。<b>補助棚</b> は1日50箱超の超高速4工程（4〜8箱必要）のみ追加します。</td></tr>
          <tr><th>HAN_C棚・Baffa・Matecon PC</th><td><b>HAN_C棚</b> は空HAN-CON 96箱の重力スライド棚、<b>Baffa</b> はEV3横の空CELL-CON仕分け用バッファコンベア、<b>Matecon（ACR/CTU）</b> はAMSコンベア南端の制御PC 2台です。</td></tr>
        </tbody></table>
      </div>
      <div class="guide-card full">
        <h2>6. 推奨の確認手順（約2分）</h2>
        <ol class="guide-steps">
          <li><b>推奨案の動きを確認（45秒）：</b>初期表示の <b>案B（推奨）：59台</b> のまま <b>3D表示</b> で倍率 <b>60x</b>・<b>再生</b> を押します。<b>待機・渋滞</b> にチェックを入れると、AGVの100秒/箱停車による DLP・CONVEYING・FUSER 中央通路の連なり待ちと、AGV 300秒混載待ちを即座に区別できます。</li>
          <li><b>台数を自由に変えてそのまま3D/2Dで確認（30秒）：</b><b>台数調整</b> タブで <b>案A・案B・案C</b> を切り替えたり、各車種の <b>− / +</b> を1台ずつ動かすとブラウザ内で自動的に実シミュレーションが走り、<b>3D表示</b> や <b>2D平面図</b> で変更後の台数の動きをそのまま確認できます。</li>
          <li><b>集計表で条件を比較（45秒）：</b><b>集計表</b> タブの表1で <b>51台・59台・67台</b> および旧構成（19台）を比較します。入庫量やCTU不具合率の影響は、表2の <b>ACR入庫量</b>・<b>CTU稼働率・充電</b> タブで確認できます。</li>
        </ol>
        <p class="table-note">注記：このHTMLファイルを開くだけで、事前計算済みの5日分データ表示も、台数調整からのカスタム3D/2Dシミュレーションもすべてブラウザ内で完結します（インターネット接続や追加ソフト不要）。</p>
      </div>
    </div>`;
    return;
  }
  el.innerHTML = `<div class="guide-grid">
    <div class="guide-card">
      <h2>1. Cách mở và chạy nhanh (30 giây)</h2>
      <ol class="guide-steps">
        <li>Ở ô <b>Phương án</b> trên thanh đầu trang, chọn phương án muốn xem (mặc định đang mở sẵn <b>Phương án B đề xuất: 59 xe</b>).</li>
        <li>Chọn chế độ <b>Xem 3D</b> (đúng tỷ lệ 1:1 <code>Total layout.2</code>: kho AMS 8 dãy dọc + vòng băng tải thuận chiều kim đồng hồ ↻, thùng xuất nắp xanh dương / thùng nhập nắp xanh lá, 2 trạm sạc ACR + 3 điểm sạc CTU/AMM/AGV và 4 line chạy xuyên giữa) hoặc <b>Sơ đồ 2D</b> (nhẹ máy, dễ soi vị trí xe).</li>
        <li>Bấm nút xanh <b>Chạy</b> ở thanh điều khiển bên dưới (hoặc phím <b>Space</b>). Mặc định đang đặt tốc độ <b>5x</b> (phù hợp trình chiếu thực tế; có thể đổi <b>1x–600x</b>) để thấy xe nối đuôi trên đường 1 làn không vượt (giữ khoảng cách 2 m, tuyệt đối không xuyên nhau). Dùng phím <b>← / →</b> để tua lùi/tiến <b>5 giây</b> mô phỏng (giữ <b>Shift + ← / →</b> để tua <b>±60 giây</b>) ở cả màn hình thường lẫn toàn màn hình.</li>
        <li>Tích vào ô <b>Chờ đường / kẹt</b> ở khung <b>Ý nghĩa màu sắc</b> bên phải để làm nổi bật riêng các xe đang bị chờ trên bản đồ 2D/3D và lịch trình xe, đồng thời xem chi tiết <b>% kẹt đường, chờ gom 300 s, lỗi nhỏ CTU</b> và Top đoạn đường tắc nặng nhất ở khung ngay bên dưới.</li>
      </ol>
    </div>
    <div class="guide-card">
      <h2>2. Thao tác chuột và các nút chính</h2>
      <ul class="guide-list">
        <li><span class="guide-key">Xem 3D</span><span>Kéo chuột trái để xoay góc nhìn. Kéo chuột phải để trượt bản đồ. Cuộn con lăn chuột để phóng to hoặc thu nhỏ.</span></li>
        <li><span class="guide-key">6 nút góc nhìn &amp; Toàn màn hình</span><span>Góc trên khung 3D: bấm chuyển nhanh 6 góc nhìn hoặc bấm <b>Toàn màn hình</b> để phóng rộng kèm thanh điều khiển nổi ở đáy (Chạy/Dừng, -5s/+5s, tốc độ, thanh kéo, đồng hồ) và phím tắt <b>Space</b> (chạy/dừng), <b>← / →</b> (tua ±5 s), <b>Shift + ← / →</b> (tua ±60 s).</span></li>
        <li><span class="guide-key">Chọn Ngày 1 (T2)–Ngày 5 (T6) &amp; Tồn kho STD</span><span>Chọn <b>Ngày 1 (T2)</b> đến <b>Ngày 5 (T6)</b> ngay trên thanh phát (đủ 5 ngày = 136.850 s, đồng hồ khớp lịch xưởng <b>07:45–17:15</b>; các khung nghỉ 10:00–10:10, trưa 11:30–12:30, 15:00–15:10 dây chuyền và xe cùng tạm dừng). Chế độ <b>Tồn kho trực tiếp</b> tô màu 80 giá STD theo tồn thực tế (xanh an toàn, vàng chờ cấp kèm tia nối tới đúng xe đang chạy tới, chớp xanh vừa giao +1 thùng, đỏ cạn tồn); bấm vào bất kỳ giá STD nào để xem từng mã linh kiện và biểu đồ tồn kho trên giá.</span></li>
        <li><span class="guide-key">3 kịch bản tồn đầu Ngày 1</span><span>Chọn ngay ở ô <b>Phương án</b> hoặc tab <b>Tồn đầu Ngày 1</b> trong Bảng số liệu để so sánh <b>Đầu Ngày 1 = 0</b> (trống 488 mã, đo thời gian chờ khởi động), <b>Sẵn 1 thùng/mã</b> và <b>Đủ tồn kho ban đầu</b>.</span></li>
        <li><span class="guide-key">ACR / CTU / AGV / AMM</span><span>Nằm góc trên bên phải: bấm để ẩn hoặc hiện từng loại xe khi muốn soi riêng một đội.</span></li>
        <li><span class="guide-key">Ẩn giao diện / Hiện giao diện</span><span>Công tắc góc trên bên phải (hoặc phím <b>H</b>): tắt toàn bộ chữ, nút, bảng thông số, thẻ và dây gọi xe để chỉ nhìn vật thể di chuyển toàn màn hình; giữ lại thanh gọn ở góc trên bên phải để chuyển mượt giữa 3 góc trình chiếu <b>Góc kho AMS (phím 1)</b> · <b>Góc line (phím 2)</b> · <b>Tổng thể mặt bằng line AMS (phím 3)</b> và nút <b>Hiện giao diện</b> (hoặc bấm <b>H / Esc</b>) để bật lại giao diện.</span></li>
        <li><span class="guide-key">Sơ đồ 2D</span><span>Bấm trực tiếp vào một hình tròn xe bất kỳ để xem tọa độ, số thùng đầy/rỗng và việc xe đang làm ở khung <b>Xe đang chọn</b>.</span></li>
        <li><span class="guide-key">Cả ngày / Từ đầu ngày</span><span>Nút cạnh 4 biểu đồ tròn: chuyển đổi giữa tỷ lệ chạy tính cho cả ngày 7,6 giờ và tỷ lệ tính dồn từ 07:45 đến đúng giờ hiện tại.</span></li>
        <li><span class="guide-key">Đến lúc dừng line</span><span>Nút màu đỏ chỉ sáng ở phương án có xảy ra thiếu hàng (ví dụ: thử giảm số CTU trong <b>Thử chỉnh số xe</b> hoặc chọn <b>Đầu Ngày 1 = sẵn 1 thùng/mã</b>). Bấm vào sẽ nhảy thẳng tới đúng giây dây chuyền dừng đầu tiên.</span></li>
      </ul>
    </div>
    <div class="guide-card">
      <h2>3. Ý nghĩa màu trên xe và trên giá STD</h2>
      <table class="guide-table"><tbody>
        <tr><th><span class="swatch" style="display:inline-block;background:var(--st-loaded)"></span> Vàng (Đang chở hàng)</th><td>Xe đang mang thùng linh kiện đầy ra line (hoặc ACR đang lấy hàng từ kệ).</td></tr>
        <tr><th><span class="swatch" style="display:inline-block;background:var(--st-empty)"></span> Cam (Chạy không tải)</th><td>Xe đang quay về kho (có thể kèm vỏ rỗng) hoặc đi đón thùng mới.</td></tr>
        <tr><th><span class="swatch" style="display:inline-block;background:var(--st-blocked)"></span> Xanh dương (Chờ đường)</th><td>Xe đang dừng chờ xe phía trước trên đường 1 chiều, chờ qua cửa cuốn hoặc xử lý lỗi nhỏ.</td></tr>
        <tr><th><span class="swatch" style="display:inline-block;background:var(--st-load)"></span> Tím (Lấy / giao thùng)</th><td>Xe đang đổi thùng tại giá STD, lấy vỏ gầm bàn, nâng hạ hoặc chờ soạn hàng.</td></tr>
        <tr><th><span class="swatch" style="display:inline-block;background:var(--st-charge)"></span> Xanh lá (Đang sạc)</th><td>Xe sạc 20 giây đúng tại các điểm sạc trên <b>Total layout.2</b>: <b>vòng xanh dương C (CTU, trái EV)</b>, <b>vòng xanh lá A (AMM, dưới trái EV cạnh 4 Cellcon Rack)</b>, <b>vòng vàng A (AGV, trên phải EV sát cửa cuốn)</b> và <b>2 trạm sạc tím R của ACR (Block 3 &amp; Block 2, ngay phía trên cổng xuất sát băng tải Tây)</b>.</td></tr>
        <tr><th><span class="swatch" style="display:inline-block;background:var(--st-idle)"></span> Xám (Nghỉ tại bãi)</th><td>Xe rảnh, đang chờ lệnh gọi hàng mới.</td></tr>
        <tr><th>Màu ô giá STD</th><td>Lượng thùng giá STD đó nhận trong 1 ngày: xanh lá (dưới 10), vàng (10 đến 25), cam (25 đến 50), đỏ (từ 50 thùng/ngày trở lên).</td></tr>
      </tbody></table>
    </div>
    <div class="guide-card">
      <h2>4. Cách đọc các cột trong tab Bảng số liệu</h2>
      <table class="guide-table"><tbody>
        <tr><th>ACR/CTU/AGV/AMM</th><td>Số lượng từng loại xe trong phương án đang xét.</td></tr>
        <tr><th>ACR / CTU / AGV / AMM %</th><td>Phần trăm thời gian xe phải làm việc trong ngày (gồm cả chạy, giao nhận, sạc và chờ đường). Nên giữ từ 80% trở xuống để có độ dư an toàn.</td></tr>
        <tr><th>Loại xe (chờ)</th><td>Thanh màu chia tỷ lệ thời gian của loại xe đang theo dõi; con số bên cạnh là riêng phần % bị chờ đường hoặc dừng lỗi nhỏ.</td></tr>
        <tr><th>AGV (th/ch)</th><td>Số thùng ngoài Oricon trung bình 1 xe AGV chở được trong mỗi chuyến đi (tối đa 3 thùng khác công đoạn).</td></tr>
        <tr><th>AMM (hộp/ch)</th><td>Số hộp nhỏ Cellcon trung bình 1 xe AMM chở mỗi chuyến (tối đa 5 hoặc 6 hộp trong 1 thùng HAN-CON).</td></tr>
        <tr><th>Chờ CTU (95%)</th><td>95% số lần gọi thùng Oricon sẽ nhận được hàng trong khoảng thời gian này (tính từ lúc phát lệnh đến khi CTU giao xong).</td></tr>
        <tr><th>Cửa cuốn (2 chiều)</th><td>Tổng số lượt xe đi qua cửa cuốn chung mỗi giờ, đã cộng cả lượt ra xưởng lẫn lượt về kho.</td></tr>
        <tr><th>Dừng line (5 ngày)</th><td>Số lần thiếu hàng trung bình trong 5 ngày liên tiếp, kèm số lượt bị dừng trên tổng 5 lượt chạy thử (mục tiêu là Không dừng).</td></tr>
      </tbody></table>
    </div>
    <div class="guide-card full">
      <h2>5. Giải thích dễ hiểu các thuật ngữ &amp; cách tính trong mô phỏng</h2>
      <table class="guide-table"><tbody>
        <tr><th>Đường thông + 2×Takt (230 s)</th><td>Lấy đúng thời gian cấp khi đường thông theo bảng dữ liệu mô phỏng (<b>CTU</b>: ACR 340s + Băng tải 194s + Đổi thùng 26s + Đi; <b>AGV</b>: Chờ gom 300s + Đi + Cấp & thu vỏ 100s; <b>AMM</b>: Đi + Thao tác 5×127s, bỏ dự phòng 900s), rồi cộng cố định <b>2×Takt (2×115s = 230 s)</b> dự phòng kẹt đường & lỗi.</td></tr>
        <tr><th>Ngưỡng gọi hàng</th><td>Số pcs linh kiện còn lại trên công đoạn để hệ thống tự động gọi thùng mới. Tính bằng: <b>Làm tròn lên((Đường thông + 230 s) ÷ 115 giây/máy) × số pcs/máy</b>. Khi tồn kho giảm tới mức này, xe sẽ tự xuất phát mang thêm 1 thùng.</td></tr>
        <tr><th>Gọi bù khi đặt thùng lên bàn (kéo bù / PULL)</th><td>Khi công nhân đặt thùng mới lên bàn thao tác, hệ thống bắt đầu đếm ngược số pcs còn lại theo nhịp <b>115 giây/máy</b> (chưa gọi xe ngay), tới ngưỡng mới gọi thêm 1 thùng. Nhờ công thức mới, <b>481/488 mã</b> chỉ giữ đúng <b>1 thùng</b> trên công đoạn; chỉ 7 mã tiêu thụ nhanh mới cần giữ thêm thùng dự phòng.</td></tr>
        <tr><th>Nhịp sản xuất (Takt 115 giây/máy)</th><td>Cứ mỗi <b>115 giây</b>, mỗi dây chuyền lắp xong 1 máy thành phẩm (tương đương <b>238 máy/ngày</b> trong 7,6 giờ chạy thực tế; các khung nghỉ 10:00, trưa 11:30–12:30 và 15:00 dây chuyền và xe cùng tạm dừng).</td></tr>
        <tr><th>4 loại xe &amp; 3 loại thùng hàng</th><td><b>ACR</b> (lấy/cất thùng trong kho AMS), <b>CTU</b> (chở thùng <b>Oricon / ORI-CON</b> chạy 1 đổi 1: mang 1 thùng đầy ra đổi lấy 1 vỏ rỗng mang về), <b>AGV</b> (chở thùng <b>ngoài Oricon / 非ORI-CON</b>, chờ gom tối đa 300 giây/chuyến để chở tối đa 3 thùng khác công đoạn), <b>AMM</b> (xe robot chở hộp nhỏ <b>Cellcon</b> xếp trong thùng <b>HAN-CON</b>, tối đa 5 hộp/chuyến).</td></tr>
        <tr><th>Độ ổn định CTU (95%) &amp; Tỷ lệ hoạt động (≤80%)</th><td><b>Độ ổn định CTU</b> là tỷ lệ thời gian xe chạy bình thường không gặp lỗi nhỏ (95% nghĩa là dự phòng 5% thời gian dừng sửa lỗi, trung bình 3 phút/lần). <b>Tỷ lệ hoạt động (%)</b> mỗi đội xe nên giữ từ <b>80% trở xuống</b> để còn dư công suất cho giờ cao điểm.</td></tr>
        <tr><th>Giá STD, giá sau 1–3 tầng &amp; giá phụ</th><td><b>Giá STD</b> là kệ nhận thùng nằm cạnh bàn thao tác (80 giá cho 4 line). <b>Giá sau</b> đặt sau lưng công nhân có 1 đến 3 tầng tùy lượng tiêu thụ. <b>Giá phụ</b> chỉ cần kê bổ sung ở 4 trạm tiêu thụ trên 50 thùng/ngày (cần giữ 4–8 thùng).</td></tr>
        <tr><th>Giá HAN_C棚, Baffa &amp; Matecon</th><td><b>Giá HAN_C棚</b> là kệ trượt chứa 96 vỏ thùng HAN-CON rỗng; <b>Baffa</b> là băng tải đệm tại trạm phân loại vỏ nhựa (P) / kim loại (S) cạnh thang máy EV3; <b>Matecon ACR / CTU</b> là 2 máy tính điều phối lệnh ở đầu Nam băng tải kho AMS.</td></tr>
      </tbody></table>
    </div>
    <div class="guide-card full">
      <h2>6. Gợi ý trình tự xem nhanh (khoảng 2 phút)</h2>
      <ol class="guide-steps">
        <li><b>Xem phương án đề xuất (45 giây):</b> Giữ nguyên <b>Phương án B (Đề xuất): 59 xe</b> ở tab <b>Xem 3D</b> hoặc <b>Sơ đồ 2D</b>, bấm tốc độ <b>60x</b> rồi bấm <b>Chạy</b>. Tích vào ô <b>Chờ đường / kẹt</b> để nhìn rõ dòng xe nối đuôi sau AGV dừng 100 s/thùng dọc hành lang giữa DLP, CONVEYING và FUSER (tuyệt đối 0 xe xuyên nhau).</li>
        <li><b>Tự chỉnh số xe rồi xem thẳng trên 3D/2D (30 giây):</b> Chuyển sang tab <b>Thử chỉnh số xe</b>, bấm chọn nhanh <b>Phương án A / B / C</b> hoặc nhích từng nút <b>− / +</b> cho ACR, CTU, AGV, AMM. Trình duyệt sẽ tự chạy mô phỏng thật ngay lập tức; bấm <b>Xem trực tiếp trên 3D</b> hoặc <b>Sơ đồ 2D</b> là thấy ngay đúng số xe vừa chỉnh đang chạy trên xưởng.</li>
        <li><b>Mở bảng so sánh điều kiện (45 giây):</b> Chuyển sang tab <b>Bảng số liệu</b>. Bảng 1 so sánh ngay 3 phương án <b>51, 59 và 67 xe</b> cùng cấu hình thử cũ (19 xe). Khi cần xem rõ lý do số ACR đổi từ 9 lên 18 xe hoặc ảnh hưởng lỗi CTU, bấm vào hai thẻ <b>Nhập kho ACR</b> và <b>Tỷ lệ lỗi và sạc CTU</b> ở bảng 2.</li>
      </ol>
      <p class="table-note">Lưu ý: Chỉ cần mở trực tiếp file HTML này bằng trình duyệt (không cần mạng internet, không cần cài thêm phần mềm hay gõ lệnh) là xem đầy đủ 3D/2D và tự chỉnh số xe mô phỏng trực tiếp.</p>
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
  document.getElementById('tab-whatif').textContent = ui.tabWhatif;
  document.getElementById('tab-analytics').textContent = ui.tabAnalytics;
  document.getElementById('tab-issues').textContent = ui.tabIssues;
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
  document.getElementById('btn-std-inv').textContent = ui.btnStdInv;
  document.getElementById('btn-std-heat').textContent = ui.btnStdHeat;
  const alertBtn = document.getElementById('btn-toggle-alerts');
  if (alertBtn) {
    alertBtn.textContent = ui.btnToggleAlerts;
    alertBtn.title = ui.btnToggleAlertsTitle;
  }
  const measBtn = document.getElementById('btn-measure');
  if (measBtn) {
    measBtn.textContent = ui.btnMeasure;
    measBtn.title = ui.btnMeasureTitle;
  }
  const bMLen = document.getElementById('btn-meas-len');
  if (bMLen) bMLen.textContent = ui.btnMeasLen;
  const bMArea = document.getElementById('btn-meas-area');
  if (bMArea) bMArea.textContent = ui.btnMeasArea;
  const bMUndo = document.getElementById('btn-meas-undo');
  if (bMUndo) { bMUndo.textContent = ui.btnMeasUndo; bMUndo.title = ui.btnMeasUndoTitle; }
  const bMClr = document.getElementById('btn-meas-clear');
  if (bMClr) bMClr.textContent = ui.btnMeasClear;
  populateMeasurePresets();
  updateMeasureHint();
  rebuildMeasure3D();
  const cleanBtn = document.getElementById('btn-clean-view');
  if (cleanBtn) {
    const lbl = cleanBtn.querySelector('.btn-lbl');
    if (lbl) lbl.textContent = ui.btnCleanView;
    cleanBtn.title = ui.btnCleanViewTitle;
  }
  const restoreBtn = document.getElementById('btn-clean-restore');
  if (restoreBtn) {
    const lbl = restoreBtn.querySelector('.btn-lbl');
    if (lbl) lbl.textContent = ui.btnCleanRestore;
    restoreBtn.title = ui.btnCleanRestoreTitle;
  }
  const cleanBar = document.getElementById('clean-view-bar');
  if (cleanBar) cleanBar.setAttribute('aria-label', ui.cleanBarLabel);
  const cleanCamGrp = document.getElementById('clean-cam-group');
  if (cleanCamGrp) cleanCamGrp.setAttribute('aria-label', ui.cleanCamGroupLabel);
  const btnKho = document.getElementById('btn-clean-cam-kho');
  if (btnKho) {
    const lbl = btnKho.querySelector('.btn-lbl');
    if (lbl) lbl.textContent = ui.btnCleanCamKho;
    btnKho.title = ui.btnCleanCamKhoTitle;
  }
  const btnLine = document.getElementById('btn-clean-cam-line');
  if (btnLine) {
    const lbl = btnLine.querySelector('.btn-lbl');
    if (lbl) lbl.textContent = ui.btnCleanCamLine;
    btnLine.title = ui.btnCleanCamLineTitle;
  }
  const btnOverview = document.getElementById('btn-clean-cam-overview');
  if (btnOverview) {
    const lbl = btnOverview.querySelector('.btn-lbl');
    if (lbl) lbl.textContent = ui.btnCleanCamOverview;
    btnOverview.title = ui.btnCleanCamOverviewTitle;
  }
  const btnCleanTourEl = document.getElementById('btn-clean-cam-tour');
  if (btnCleanTourEl) btnCleanTourEl.title = ui.btnCleanCamTourTitle;
  const btnCleanFollowEl = document.getElementById('btn-clean-cam-follow');
  if (btnCleanFollowEl) {
    const lbl = btnCleanFollowEl.querySelector('.btn-lbl');
    if (lbl) lbl.textContent = ui.btnCleanCamFollow;
    btnCleanFollowEl.title = ui.btnCleanCamFollowTitle;
  }
  const btnHudTourEl = document.getElementById('btn-hud-tour');
  if (btnHudTourEl) btnHudTourEl.title = ui.btnCleanCamTourTitle;
  const btnHudFollowEl = document.getElementById('btn-hud-follow');
  if (btnHudFollowEl) {
    btnHudFollowEl.textContent = ui.btnHudFollow;
    btnHudFollowEl.title = ui.btnCleanCamFollowTitle;
  }
  const vcamDock = document.getElementById('veh-cam-dock');
  if (vcamDock) vcamDock.setAttribute('aria-label', ui.vcamDockLabel);
  const vcam3 = document.getElementById('btn-vcam-3rd');
  if (vcam3) { vcam3.textContent = ui.vcam3rd; vcam3.title = ui.vcam3rdTitle; }
  const vcam1 = document.getElementById('btn-vcam-1st');
  if (vcam1) { vcam1.textContent = ui.vcam1st; vcam1.title = ui.vcam1stTitle; }
  const vcamP = document.getElementById('btn-vcam-prev');
  if (vcamP) vcamP.title = ui.vcamPrevTitle;
  const vcamN = document.getElementById('btn-vcam-next');
  if (vcamN) vcamN.title = ui.vcamNextTitle;
  const vcamC = document.getElementById('btn-vcam-close');
  if (vcamC) vcamC.title = ui.vcamCloseTitle;
  syncCleanCamButtons();
  const fsBtn = document.getElementById('btn-fullscreen');
  const isFs = Boolean(document.fullscreenElement === stageCardEl || stageCardEl.classList.contains('is-fullscreen'));
  if (fsBtn) fsBtn.textContent = isFs ? ui.btnExitFullscreen : ui.btnFullscreen;
  document.getElementById('hdr-watchlist').textContent = ui.hdrWatchlist;
  document.getElementById('hdr-std-insp').textContent = ui.hdrStdInsp;
  if (activeMateconId) renderMateconPop(lastEvalMap);
  if (stationPopOpen && DES_TRACES) renderStationPop(DES_TRACES.scenarios[currentKey]);
  document.getElementById('btn-saw-scope').textContent = sawtoothAllShifts ? ui.btnSawAll : ui.btnSawShift;
  document.getElementById('lbl-kpi-total').textContent = ui.lblKpiTotal;
  document.getElementById('lbl-kpi-stop').textContent = ui.lblKpiStop;
  document.getElementById('lbl-kpi-door').textContent = ui.lblKpiDoor;
  document.getElementById('lbl-kpi-moving').textContent = ui.lblKpiMoving;
  document.getElementById('hdr-util').textContent = ui.hdrUtil;
  const donutBtn = document.getElementById('btn-donut-mode');
  donutBtn.textContent = donutCumMode ? ui.donutCum : ui.donutAll;
  donutBtn.title = ui.donutTitle;
  const donutHint = document.getElementById('donut-hint');
  if (donutHint) donutHint.textContent = ui.donutHint;
  document.getElementById('hdr-legend').textContent = ui.hdrLegend;
  document.getElementById('btn-state-all').textContent = ui.btnStateAll;
  document.getElementById('hdr-blocking').textContent = ui.hdrBlocking;
  document.querySelectorAll('#legend-grid .legend-item').forEach((item, idx) => {
    const labelSpan = item.querySelector('span:last-child');
    if (labelSpan && ui.legendItems[idx]) labelSpan.textContent = ui.legendItems[idx];
  });
  syncLegendFilterUI();
  document.getElementById('hdr-inspector').textContent = ui.hdrInspector;
  syncPlayButtons();
  for (const id of ['btn-rew', 'fs-btn-rew']) {
    const b = document.getElementById(id);
    if (b) b.title = ui.btnRewTitle;
  }
  for (const id of ['btn-fwd', 'fs-btn-fwd']) {
    const b = document.getElementById(id);
    if (b) b.title = ui.btnFwdTitle;
  }
  const fsBarEl = document.getElementById('fs-playback-bar');
  if (fsBarEl) fsBarEl.setAttribute('aria-label', ui.fsBarAria);
  const fsHintEl = document.getElementById('fs-kbd-hint');
  if (fsHintEl) fsHintEl.textContent = ui.fsKbdHint;
  const fsClkEl = document.getElementById('fs-clock-readout');
  if (fsClkEl) fsClkEl.title = ui.clockTitle;
  document.getElementById('btn-reset').textContent = ui.btnReset;
  const jumpBtn = document.getElementById('btn-jump-stop');
  jumpBtn.textContent = ui.btnJumpStop;
  jumpBtn.title = ui.btnJumpTitle;
  document.getElementById('hdr-gantt').textContent = ui.hdrGantt;
  document.getElementById('clock-readout').title = ui.clockTitle;
  stageTipEl.textContent = activeView === '2d' ? ui.tip2d : ui.tip3d;
  document.getElementById('hdr-sens').textContent = ui.hdrSens;
  document.getElementById('lead-sens').textContent = ui.leadSens;
  for (const [id, txt] of Object.entries(ui.stabs)) {
    const b = document.getElementById(id);
    if (b) b.textContent = txt;
  }
  populateScenarioSelect();
  populateAnalytics();
  renderWhatIf();
  renderIssues();
  renderGuide();
  syncShiftButtons();
  map2dBgDirty = true;
  ganttDirty = true;
  if (threeOk) update3DLabelsText();
  if (!threeOk) document.getElementById('hud-activity').textContent = ui.webglErrHud;
  if (rerender && DES_TRACES) {
    renderTelemetryStatic();
    renderFrame(true);
  }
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
    ganttDirty = true;
    renderFrame(true);
  });
});

document.getElementById('btn-state-all').addEventListener('click', () => {
  selectedStates.clear();
  syncLegendFilterUI();
  ganttDirty = true;
  renderFrame(true);
});

async function bootApp() {
  const glbNames = Object.keys(GLB_B64);
  const [rep, meta, glbArr] = await Promise.all([
    decodeGzJson(DES_REPORT_GZ_B64),
    decodeGzJson(DES_TRACES_META_GZ_B64),
    Promise.all(glbNames.map(k => decodeGzBytes(GLB_B64[k]))),
  ]);
  for (let i = 0; i < glbNames.length; i++) glbBytesMap[glbNames[i]] = glbArr[i];
  DES_REPORT = rep;
  DES_TRACES = { ...meta, scenarios: {} };
  NOTE_POOL = DES_TRACES.note_pool || [];
  STATES = DES_TRACES.states;
  STATE_COLORS = STATES.map(s => DES_TRACES.colors[s]);
  const allKeys = Object.keys(DES_SCENARIO_GZ_B64).concat(Object.keys(VIRTUAL_SCENARIO_CFGS));
  SCENARIO_KEYS = SCENARIO_ORDER.filter(k => (k in DES_SCENARIO_GZ_B64) || (k in VIRTUAL_SCENARIO_CFGS))
    .concat(allKeys.filter(k => !SCENARIO_ORDER.includes(k)));
  currentKey = SCENARIO_KEYS.includes('4line_recommended') ? '4line_recommended' : SCENARIO_KEYS[0];

  // Populate stationByKey independently of WebGL availability
  for (const st of (DES_TRACES.geometry.stations || [])) {
    const isSouth = st.std_num <= 10;
    const zRack = st.rack_z !== undefined ? st.rack_z : (isSouth ? st.z + 1.35 : st.z - 1.35);
    const stKey = `${st.unit}|${st.std}`;
    stationByKey[stKey] = { ...st, rackZ: zRack, stKey };
  }

  init3D();
  applyLanguage(currentLang, false);
  await loadScenario(currentKey);
  requestAnimationFrame(tick);
}

bootApp().catch(err => {
  console.error('Boot error:', err);
  document.getElementById('hud-activity').textContent = 'Lỗi giải nén dữ liệu: ' + String(err);
});
</script>
</body>
</html>
"""


def build_replay() -> Path:
    if not REPORT_PATH.exists():
        raise FileNotFoundError("Run mo-phong-des/des_engine.py first to generate des_report.json.")
    if TRACES_GZ_PATH.exists():
        traces = json.loads(gzip.decompress(TRACES_GZ_PATH.read_bytes()).decode("utf-8"))
    elif TRACES_PATH.exists():
        traces = json.loads(TRACES_PATH.read_text(encoding="utf-8"))
    else:
        raise FileNotFoundError("Run mo-phong-des/des_engine.py first to generate des_traces.json.gz.")

    all_scenarios = traces.get("scenarios", {})
    # Keep only real 4-line scenarios in the user-facing replay dropdown (FlexSim 23-part benchmark stays in report table)
    scenarios = {k: sc for k, sc in all_scenarios.items() if not k.startswith("fuser23_")}

    # Export exact 214-cell ControlPoint topology & 488-SKU distances for instant in-browser JS DES simulation
    _spec, skus_bom, _stations = de.load_inputs()
    net = de.ControlPointNetwork(enable_blocking=True)
    sim_net = {
        "cells": [
            [
                c.name,
                c.x,
                c.z,
                c.cause,
                1 if c.is_crossing else 0,
                1 if c.is_door_out else 0,
                1 if c.is_door_ret else 0,
            ]
            for c in net.cells
        ],
        "by_name": net.by_name,
        "chains": net.chains,
        "station_cid": {f"{u}|{sn}": cid for (u, sn), cid in net.station_cid.items()},
        "crossing_watchers": {str(k): v for k, v in net.crossing_watchers.items()},
        "all_causes": list(de.ALL_BLOCK_CAUSES),
    }
    sku_sim = [
        [
            round(b.ctu_go_m if b.mode == "CTU" else (b.agv_go_m if b.mode == "AGV" else b.amm_go_m), 2),
            round(b.ctu_back_m if b.mode == "CTU" else (b.agv_back_m if b.mode == "AGV" else b.amm_back_m), 2),
            b.process_k,
            b.cellcon_material,
            round(b.boxes_day, 4),
        ]
        for b in skus_bom
    ]
    assert len(sku_sim) == len(traces.get("skus", [])), "sku_sim length mismatch with traces['skus']"

    fresh_geo = de.build_geometry_payload(_stations, skus_bom)
    geo_payload = dict(traces["geometry"])
    geo_payload["stations"] = fresh_geo["stations"]
    geo_payload["charging_points"] = fresh_geo["charging_points"]
    wh_payload = dict(geo_payload.get("warehouse", {}))
    wh_payload["main_conveyors"] = fresh_geo["warehouse"]["main_conveyors"]
    wh_payload["feeder_conveyors"] = fresh_geo["warehouse"]["feeder_conveyors"]
    wh_payload["matecon_pcs"] = fresh_geo["warehouse"]["matecon_pcs"]
    geo_payload["warehouse"] = wh_payload

    traces_meta = {
        "trace_encoding": traces.get("trace_encoding", "raw"),
        "states": traces["states"],
        "colors": traces["colors"],
        "note_pool": traces.get("note_pool", []),
        "skus": traces.get("skus", []),
        "sku_sim": sku_sim,
        "sim_net": sim_net,
        "geometry": geo_payload,
        "scenario_labels": {k: sc.get("label", k) for k, sc in scenarios.items()},
    }
    traces_meta_gz_b64 = _gzip_b64_json(traces_meta)
    scenario_chunks = {k: _gzip_b64_json(sc) for k, sc in scenarios.items()}

    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    report_gz_b64 = _gzip_b64_json(report)
    glbs, svgs, three_js, orbit_js = _load_assets()

    html = (
        HTML_TEMPLATE
        .replace("__THREE_JS__", three_js)
        .replace("__ORBIT_JS__", orbit_js)
        .replace("__REPORT_GZ_B64__", report_gz_b64)
        .replace("__TRACES_META_GZ_B64__", traces_meta_gz_b64)
        .replace("__SCENARIO_CHUNKS_JSON__", _safe_json(scenario_chunks))
        .replace("__GLB_JSON__", _safe_json(glbs))
        .replace("__SVG_JSON__", _safe_json(svgs))
    )
    pp.REPORT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(html, encoding="utf-8")
    # Quick sanity count of embedded GLB/SVG keys
    assert all(re.search(re.escape(f'"{k}"'), html) for k in GLB_FILES)
    assert all(re.search(re.escape(f'"{k}"'), html) for k in SVG_FILES)
    return OUT_HTML


if __name__ == "__main__":
    out = build_replay()
    print(f"Built {out} ({out.stat().st_size:,} bytes)")
