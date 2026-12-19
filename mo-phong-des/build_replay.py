"""
Build standalone offline 2D/3D DES replay + Gantt + sensitivity dashboard HTML.

Reads:
  - mo-phong-des/replay_src/template.html
  - mo-phong-des/replay_src/styles/*.css
  - mo-phong-des/replay_src/js/*.js
  - mo-phong-des/des_report.json
  - mo-phong-des/des_traces.json.gz (or des_traces.json)
  - assets-3d/lib/three.min.js
  - assets-3d/lib/OrbitControls.js
  - assets-3d/*.glb (20 binary glTF 2.0 assets)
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
import domain_rules as dr  # noqa: E402
import project_paths as pp  # noqa: E402

DES_DIR = pp.DES_DIR
ROOT_DIR = pp.ROOT_DIR
ASSETS_DIR = pp.ASSETS_DIR
REPLAY_SRC_DIR = DES_DIR / "replay_src"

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


def _clean_replay_label(text: object) -> object:
    if not isinstance(text, str):
        return text
    s = text
    replacements = (
        ("Gói A — Tối thiểu Outbound (Inbound 0, CTU A=100%, Excel 2)", "Phương án A — Xuất hàng ngoài giờ (Nhập kho 0, CTU 100%)"),
        ("Gói B — Khuyến nghị thực tế (Inbound 300, CTU A=95%, Excel 2)", "Phương án B — Đề xuất thực tế (Nhập kho 300 thùng/ngày, CTU 95%)"),
        ("Gói C — Bền vững cân bằng 1:1 (Inbound 516, 2 sóng, CTU A=90%, Excel 2)", "Phương án C — Dự phòng cao (Nhập kho 516 thùng/ngày, CTU 90%)"),
        ("Gói A", "Phương án A"),
        ("Gói B", "Phương án B"),
        ("Gói C", "Phương án C"),
        ("Excel (2)", "chuẩn hiện trường"),
        ("Excel 2", "chuẩn hiện trường"),
        ("Inbound", "Nhập kho"),
        ("th/ngày", "thùng/ngày"),
        ("th/K", "thùng/công đoạn"),
        ("+1 th cục bộ", "+1 thùng cục bộ"),
        ("+169 th AGV", "+169 thùng AGV"),
        ("+308 th AGV", "+308 thùng AGV"),
        ("(+6 th)", "(+6 thùng)"),
        ("(+10 th)", "(+10 thùng)"),
        ("PA A", "Phương án A"),
        ("PA B", "Phương án B"),
        ("PA C", "Phương án C"),
        ("Đủ ngưỡng PULL ổn định", "Đủ tồn kho theo ngưỡng chuẩn"),
        (" · 6 cặp K tắc", " · 6 cặp công đoạn K tắc"),
    )
    for old, new in replacements:
        s = s.replace(old, new)
    s = re.sub(r"\b10 th\b", "10 thùng", s)
    s = re.sub(r"\s*·\s*CTU A=", " · CTU ", s)
    return s


def _prune_report_for_replay(report: dict[str, object]) -> dict[str, object]:
    """Strip legacy FlexSim/audit clutter & unused per-SKU stop logs for the user-facing HTML."""
    import copy

    rep = copy.deepcopy(report)
    rep.pop("calibration_fuser23", None)
    rep.pop("excel_diff", None)

    pkgs = rep.get("packages")
    if isinstance(pkgs, list):
        keep_pkgs = ("4line_lean", "4line_recommended", "4line_robust")
        rep["packages"] = [r for r in pkgs if isinstance(r, dict) and r.get("key") in keep_pkgs]

    keep_sens = {"q8_fuser_vs_4line", "q9_meeting1217_kaizen"}

    def _trim_row(row: dict[str, object]) -> None:
        row.pop("vehicle_stats", None)
        aux = row.get("aux")
        if isinstance(aux, dict):
            aux.pop("root_cause", None)

    def _clean_rows(rows: list[object]) -> None:
        for row in rows:
            if isinstance(row, dict) and "label" in row:
                row["label"] = _clean_replay_label(row["label"])

    if isinstance(rep.get("packages"), list):
        _clean_rows(rep["packages"])

    grids = rep.get("grids")
    if isinstance(grids, dict):
        for rows in grids.values():
            if isinstance(rows, list):
                for row in rows:
                    if isinstance(row, dict):
                        _trim_row(row)
                _clean_rows(rows)

    sens = rep.get("sensitivity")
    if isinstance(sens, dict):
        sens.pop("q6_fast11_racks", None)
        sens.pop("q7_hanazaki_pull", None)
        if isinstance(sens.get("q2_conveyor"), list):
            sens["q2_conveyor"] = sens["q2_conveyor"][:2]
        if isinstance(sens.get("q3_agv"), list):
            sens["q3_agv"] = [
                r for r in sens["q3_agv"]
                if isinstance(r, dict) and "cũ" not in str(r.get("label", "")).lower()
            ]
        if isinstance(sens.get("q4_ctu_availability"), list):
            sens["q4_ctu_availability"] = [
                r for r in sens["q4_ctu_availability"]
                if isinstance(r, dict)
                and "27,3%" not in str(r.get("label", ""))
                and "0,50/0,164" not in str(r.get("label", ""))
            ]
        if isinstance(sens.get("amm_details"), list):
            sens["amm_details"] = [
                r for r in sens["amm_details"]
                if isinstance(r, dict) and "KDC" not in str(r.get("label", ""))
            ]
        if isinstance(sens.get("q8_fuser_vs_4line"), list):
            sens["q8_fuser_vs_4line"] = [
                r for r in sens["q8_fuser_vs_4line"]
                if isinstance(r, dict) and r.get("key") != "4line_rec_no_wait"
            ]
        for skey, rows in sens.items():
            if not isinstance(rows, list):
                continue
            if skey not in keep_sens:
                for row in rows:
                    if isinstance(row, dict):
                        _trim_row(row)
            _clean_rows(rows)
    return rep


def _reencode_scenario_v2(sc: dict[str, object], src_encoding: str) -> dict[str, object]:
    """Losslessly compact delta_cs_cm_v1 vehicle segments into delta_cs_cm_v2 (exact 0.01 s / 0.01 m)."""
    if src_encoding != "delta_cs_cm_v1":
        return sc
    out = dict(sc)
    new_vehs = []
    for v in sc.get("vehicles", []):
        nv = dict(v)
        segs_out = []
        px: int | None = None
        pz: int | None = None
        pf: int | None = None
        pe: int | None = None
        pn: int | None = None
        for s in v.get("segs", []):
            dt, dur, st, pts, full, emp, nid = s
            npts = len(pts)
            if npts == 2 and px is not None and pts[0] == px and pts[1] == pz:
                p_enc: object = 0
                end_x, end_z = px, pz
            elif npts >= 4 and px is not None and pts[0] == px and pts[1] == pz:
                deltas: list[int] = []
                cx, cz = px, pz
                for k in range(2, npts, 2):
                    nx, nz = pts[k], pts[k + 1]
                    deltas.append(nx - cx)
                    deltas.append(nz - cz)
                    cx, cz = nx, nz
                p_enc = deltas
                end_x, end_z = cx, cz
            else:
                p_enc = [None, *pts]
                end_x, end_z = pts[-2], pts[-1]
            if full == pf and emp == pe and nid == pn:
                segs_out.append([dt, dur, st, p_enc])
            elif full == pf and emp == pe:
                segs_out.append([dt, dur, st, p_enc, nid])
            else:
                segs_out.append([dt, dur, st, p_enc, full, emp, nid])
            px, pz, pf, pe, pn = end_x, end_z, full, emp, nid
        nv["segs"] = segs_out
        new_vehs.append(nv)
    out["vehicles"] = new_vehs
    return out


def _assemble_html_template() -> str:
    tpl_path = REPLAY_SRC_DIR / "template.html"
    css_files = sorted((REPLAY_SRC_DIR / "styles").glob("*.css"))
    js_files = sorted((REPLAY_SRC_DIR / "js").glob("*.js"))
    if not tpl_path.exists() or not css_files or not js_files:
        raise FileNotFoundError(f"Missing replay_src template/styles/js under {REPLAY_SRC_DIR}")

    css = "".join(p.read_text(encoding="utf-8") for p in css_files).rstrip("\n")
    js = "".join(p.read_text(encoding="utf-8") for p in js_files).rstrip("\n")
    return (
        tpl_path.read_text(encoding="utf-8")
        .replace("__STYLE_CSS__", css)
        .replace("__APP_JS__", js)
    )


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
    # Keep only the 4 official scenarios in the user-facing replay HTML
    official_scenarios = ("4line_recommended", "4line_lean", "4line_robust", "fuser_only_lean")
    scenarios = {k: sc for k, sc in all_scenarios.items() if k in official_scenarios}

    # Export exact ControlPoint topology (4-line & 1-line FUSER shifted return) & 488-SKU distances for in-browser DES
    _spec, skus_bom, _stations = de.load_inputs()
    def _serialize_net(net_obj: de.ControlPointNetwork) -> dict[str, object]:
        return {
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
                for c in net_obj.cells
            ],
            "by_name": net_obj.by_name,
            "chains": net_obj.chains,
            "station_cid": {f"{u}|{sn}": cid for (u, sn), cid in net_obj.station_cid.items()},
            "crossing_watchers": {str(k): v for k, v in net_obj.crossing_watchers.items()},
            "all_causes": list(de.ALL_BLOCK_CAUSES),
        }

    sim_net = _serialize_net(de.ControlPointNetwork(enable_blocking=True, fuser_only=False))
    sim_net_fuser = _serialize_net(de.ControlPointNetwork(enable_blocking=True, fuser_only=True))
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
    geo_payload["zones"] = fresh_geo["zones"]
    geo_payload["tracks"] = fresh_geo["tracks"]
    geo_payload["tracks_fuser_only"] = fresh_geo["tracks_fuser_only"]
    wh_payload = dict(geo_payload.get("warehouse", {}))
    wh_payload["main_conveyors"] = fresh_geo["warehouse"]["main_conveyors"]
    wh_payload["feeder_conveyors"] = fresh_geo["warehouse"]["feeder_conveyors"]
    wh_payload["matecon_pcs"] = fresh_geo["warehouse"]["matecon_pcs"]
    geo_payload["warehouse"] = wh_payload

    src_enc = traces.get("trace_encoding", "raw")
    out_enc = "delta_cs_cm_v2" if src_enc == "delta_cs_cm_v1" else src_enc
    traces_meta = {
        "trace_encoding": out_enc,
        "states": traces["states"],
        "colors": traces["colors"],
        "note_pool": traces.get("note_pool", []),
        "skus": traces.get("skus", []),
        "sku_sim": sku_sim,
        "sim_net": sim_net,
        "sim_net_fuser": sim_net_fuser,
        "policy_params": dr.export_js_policy_params(),
        "geometry": geo_payload,
        "scenario_labels": {k: sc.get("label", k) for k, sc in scenarios.items()},
    }
    traces_meta_gz_b64 = _gzip_b64_json(traces_meta)
    scenario_chunks = {k: _gzip_b64_json(_reencode_scenario_v2(sc, src_enc)) for k, sc in scenarios.items()}

    report = _prune_report_for_replay(json.loads(REPORT_PATH.read_text(encoding="utf-8")))
    report_gz_b64 = _gzip_b64_json(report)
    glbs, svgs, three_js, orbit_js = _load_assets()

    html = (
        _assemble_html_template()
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
