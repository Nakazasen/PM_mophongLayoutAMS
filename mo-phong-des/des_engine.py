"""
Phase 2 Discrete-Event Simulation (DES v3.1 — Customer Excel v2 Specs) for 4-Line AMS Layout.

Reads directly from (READ-ONLY — never modified):
  - Dữ liệu mô phỏng 4 line 1 (2).xlsx     (canonical customer specification, 2026-12-11 17:19)
  - phan-tich/cleaned_bom_4lines.xlsx      (488 cleaned SKUs + 80 station matrix from Excel v2)
  - phan-tich/tham-so-nghiep-vu-chot.json  (customer baseline + PTHTCT field reference)

Implements:
  1. Single-source Excel v2 integrity verification (SHA-256, 0 errors, 0 external links, 488 SKUs).
  2. Single-lane directed edge network with FIFO non-overtaking headway & blocking:
     - Block 2 / Block 3 ACR aisles
     - Single shared warehouse <-> workshop shutter doorway (outbound + return lanes)
     - Shared outbound trunk -> UPPER (FUSER -> CONVEYING ASSY) & LOWER (DLP -> IMAGE)
     - Single shared return trunk -> EmptyBoxReturn bay (32) -> AGV staging A / CTU home C / AMM home A
  3. Exact customer operational specs (Dữ liệu mô phỏng 4 line 1 (2).xlsx + Total layout.2):
     - Speed: 25 m/min (0.4167 m/s = 2.4 s/m) per Total纏め!K4 & Data!P,S; Charge: 20 s per Data!R
     - ACR : strict 1-to-1, 340 s cycle, shares pool with Inbound putaway (+ HAN-CON supply)
     - CTU : strict 1-to-1 (no batching), simultaneous full+empty swap at same STD (13 s pick + 13 s swap + 13 s drop),
             distances from origin C (Data!P,S: 280.5–334.0 m/loop), 20 s charge (sensitivity vs 30 s RFID)
     - AGV : 3-tier vertical rack, max 3 boxes STRICTLY for DIFFERENT (unit, process_k) stops,
             100 s/box warehouse picking inside 300 s window, 100 s/box line supply+empty return (điều kiện A32:
             43 s supply @ STD + 14 s →Under Table + 43 s collect empty), distances from origin A near shutter
             (Data!V,W: 235.0–263.3 m/loop), 20 s charge
     - AMM : Atlas Slim + DOBOT CR5, upper tray only (1 HAN-CON <= 6 Cellcon; lower tray off),
             127 s/cellcon total handling (điều kiện A33 & Data!X: 35 s WH load + 12 s lid + 35 s collect empty
             + 35 s supply full + 10 s WH drop), distances from origin A (Data!T,U: 309.3–371.9 m/loop), 20 s charge
  4. FlexSim 2025 23-part FUSER benchmark calibration (381,600 s 5-day calendar span).
  5. Integrated multi-fleet grid & sensitivity sweeps covering all open questions + field comparisons.
  6. Compact per-vehicle FlexSim-state timeline trace export for 2D/3D replay + Gantt chart.

Outputs (written inside mo-phong-des/):
  - des_report.json   (full structured source check, calibration, sweeps, recommendations)
  - des_traces.json   (1-shift 27,370 s replay segments + 2D/3D station/path geometry)
  - des_summary.txt   (concise deterministic text summary for verification)
"""

from __future__ import annotations

import hashlib
import heapq
import json
import math
import random
import sys
import time
import warnings
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import openpyxl

warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")

DES_DIR = Path(__file__).resolve().parent
ROOT_DIR = DES_DIR.parent
PHAN_TICH_DIR = ROOT_DIR / "phan-tich"
ASSETS_DIR = ROOT_DIR / "assets-3d"

CLEAN_XLSX = PHAN_TICH_DIR / "cleaned_bom_4lines.xlsx"
LOCKED_JSON = PHAN_TICH_DIR / "tham-so-nghiep-vu-chot.json"
EXCEL_SRC = ROOT_DIR / "Dữ liệu mô phỏng 4 line 1 (2).xlsx"

OUT_REPORT_JSON = DES_DIR / "des_report.json"
OUT_TRACES_JSON = DES_DIR / "des_traces.json"
OUT_SUMMARY_TXT = DES_DIR / "des_summary.txt"

UNITS_ORDER = ("FUSER", "CONVEYING ASSY", "DLP", "IMAGE")
CORRIDOR_OF_UNIT = {
    "FUSER": "UPPER",
    "CONVEYING ASSY": "UPPER",
    "DLP": "LOWER",
    "IMAGE": "LOWER",
}

FLEXSIM_STATES = (
    "LoadedTravel",
    "EmptyTravel",
    "Blocked",
    "LoadUnload",
    "Charging",
    "Idle",
)

# Exact measured straight/corner split from Copy of Bấm giờ Xuất kho (Sheet3):
#   125.63 m total = 116.63 m @ 0.500 m/s (233.26 s) + 9.00 m corner (54.74 s -> 0.1644136 m/s)
MEASURED_CORNER_DIST_M = 9.0
MEASURED_CORNER_TIME_S = 54.74
MEASURED_CORNER_SPEED_M_S = MEASURED_CORNER_DIST_M / MEASURED_CORNER_TIME_S

# Verbatim 23-part FUSER table from Ảnh FlexSim.xlsx (image1.png):
#   (part_no, no, k_num, std_num, parts_per_oricon, usage, parts_shift_start)
FLEXSIM_23_PARTS: tuple[tuple[str, int, int, int, int, int, int], ...] = (
    ("3V2ND25580", 2, 1, 1, 200, 1, 200),
    ("3V2ND25740", 13, 2, 2, 48, 1, 48),
    ("3V2ND25840", 60, 2, 2, 2400, 4, 2400),
    ("3V2ND25491", 84, 2, 2, 1800, 1, 1021),
    ("3W2L725100", 85, 2, 2, 100, 1, 137),
    ("3W2V825040", 86, 3, 3, 60, 1, 9),
    ("3V2ND25420", 90, 3, 3, 1600, 2, 976),
    ("3V2ND25900", 87, 5, 5, 810, 1, 520),
    ("3W2ND25250", 89, 6, 6, 600, 1, 131),
    ("3W2ND25080", 88, 6, 7, 400, 1, 697),
    ("3W2ND25260", 92, 10, 10, 500, 1, 184),
    ("3V2ND25640", 25, 11, 11, 128, 1, 128),
    ("3V2ND25A10", 93, 11, 11, 1600, 1, 966),
    ("3V2XC25160", 98, 11, 11, 1600, 2, 1182),
    ("3V2ND25380", 94, 14, 14, 900, 1, 796),
    ("3V2L725090", 15, 15, 15, 480, 1, 480),
    ("3V2L725070", 16, 15, 15, 480, 1, 240),
    ("3V2L725080", 18, 15, 15, 480, 1, 150),
    ("3V2ND25730", 10, 16, 15, 96, 1, 96),
    ("3V2ND25480", 95, 16, 16, 2400, 1, 2151),
    ("3V2ND25400", 96, 16, 16, 1600, 1, 121),
    ("3W2ND25310", 91, 17, 17, 60, 1, 25),
    ("3V2ND00160", 97, 18, 18, 20, 1, 20),
)

# ---------------------------------------------------------------------------
# 2D/3D Workshop Geometry — True 1:1 Total layout.2 & Detail layout (1 col = 1 m)
# Origin: X=0 at Shutter door (col 106), Z=0 at Shutter center (row 113)
# +X = East (warehouse -> workshop), +Z = South
# ---------------------------------------------------------------------------
LINE_ORIGIN_X = {
    "FUSER": 38.0,
    "CONVEYING ASSY": 59.0,
    "DLP": 38.0,
    "IMAGE": 59.0,
}
LINE_CENTER_Z = {
    "FUSER": -12.5,
    "CONVEYING ASSY": -12.5,
    "DLP": -5.5,
    "IMAGE": -5.5,
}
LINE_LENGTH_M = 19.5
LINE_WIDTH_M = 5.2
SHUTTER_Z_OUT = -0.8
SHUTTER_Z_RET = 1.5
CORRIDOR_WEST_SPLIT_X = 34.0
CORRIDOR_EAST_X = 81.5

# Warehouse spatial landmarks — exact 1:1 Total layout.2 coordinates
EV_CORRIDOR_X = -34.5          # Yellow vertical EV aisle (col 70..73, X = -36..-33 m)
CTU_PICKUP_XY = (-62.0, 4.0)   # Point 1 (green bar): AMS exit conveyor Oricon pickup
CTU_EMPTY_XY = (-62.0, 5.5)    # Point 36: Oricon empty return conveyor right above blue C
CTU_CHARGE_XY = (-61.0, 7.0)   # Blue circle C (AR120): CTU charging point (20 s), left of EV
AMM_CHARGE_XY = (-53.0, 18.0)  # Green circle A (AZ131): AMM charging point (20 s), South of CTU, left of EV
HANC_RACK_XY = (-62.0, 18.0)   # 4 Cellcon Rack / HAN_C棚 (AN131): directly West of green A
AGV_CHARGE_XY = (-19.0, -6.0)  # Yellow circle A (CH107): AGV charging point (20 s), North of main lane, right of EV
EMPTY_BAY_XY = (-16.5, 4.2)    # Point 32 (green bay): AGV empty return bay inside shutter, right of EV
POINT33_XY = (-13.0, 2.0)      # Point 33 junction: AGV turns North to yellow A; CTU/AMM continue West across EV


def station_xy(unit: str, std_num: int) -> tuple[float, float, float]:
    """Return (x_m, z_m, heading_rad) of vehicle docking point on the CENTRAL through-line aisle (+X West->East).

    Per Detail layout: operators stand on OUTER North/South sides; vehicles travel West->East through
    the center (z = cz, heading = 0.0) serving STD1..10 on South inner rack (cz + 1.35) and
    STD20..11 on North inner rack (cz - 1.35, with STD20 opposite STD1 at West end).
    """
    ox = LINE_ORIGIN_X[unit]
    cz = LINE_CENTER_Z[unit]
    pitch = (LINE_LENGTH_M - 1.8) / 9.0  # 1.967 m spacing for 10 stations along 19.5 m
    idx_w2e = (std_num - 1) if std_num <= 10 else (20 - std_num)  # 0 at STD1/STD20 (West) -> 9 at STD10/STD11 (East)
    x = ox + 0.9 + idx_w2e * pitch
    return (round(x, 2), round(cz, 2), 0.0)


def station_rack_z(unit: str, std_num: int) -> float:
    """Return Z coordinate of the inner STD rack facing the central vehicle corridor."""
    cz = LINE_CENTER_Z[unit]
    return round(cz + 1.35 if std_num <= 10 else cz - 1.35, 2)


def station_route_order(unit: str, std_num: int) -> tuple[int, int]:
    """Return monotonic West->East traversal key along the through-line central corridor."""
    line_rank = 0 if unit in ("FUSER", "DLP") else 1
    pos_w2e = std_num if std_num <= 10 else (21 - std_num)
    return (line_rank, pos_w2e)


def build_outbound_waypoints(
    start_xy: tuple[float, float],
    unit: str,
    std_num: int,
) -> list[tuple[float, float]]:
    """Build single-lane directed polyline from warehouse origin through shutter straight down central aisle to STD."""
    pts: list[tuple[float, float]] = [start_xy]
    if abs(start_xy[1] - SHUTTER_Z_OUT) > 0.2:
        pts.append((start_xy[0], SHUTTER_Z_OUT))
    # Shared outbound shutter doorway lane (X=0, Z=-0.8) -> West split -> central aisle West->East
    pts.extend([(0.0, SHUTTER_Z_OUT), (28.0, SHUTTER_Z_OUT)])
    sx, sz, _ = station_xy(unit, std_num)
    pts.extend([(CORRIDOR_WEST_SPLIT_X, sz), (sx, sz)])
    return _dedup_pts(pts)


def build_between_stops_waypoints(
    u1: str,
    s1: int,
    u2: str,
    s2: int,
) -> list[tuple[float, float]]:
    """Build directed 1-way West->East polyline between two stops (same or cross corridor)."""
    p1 = station_xy(u1, s1)[:2]
    p2 = station_xy(u2, s2)[:2]
    c1, c2 = CORRIDOR_OF_UNIT[u1], CORRIDOR_OF_UNIT[u2]
    if c1 != c2:
        # Must finish East exit of corridor 1 -> return along South trunk -> re-enter corridor 2 from West split
        return _dedup_pts([
            p1,
            (CORRIDOR_EAST_X, p1[1]),
            (CORRIDOR_EAST_X, SHUTTER_Z_RET),
            (28.0, SHUTTER_Z_RET),
            (28.0, SHUTTER_Z_OUT),
            (CORRIDOR_WEST_SPLIT_X, p2[1]),
            p2,
        ])
    return _dedup_pts([p1, p2])


def build_return_waypoints(
    unit: str,
    std_num: int,
    end_xy: tuple[float, float],
    via_empty_bay: bool = False,
) -> list[tuple[float, float]]:
    """Build directed 1-way polyline: continue East through remaining corridor -> East turnaround -> South return trunk -> Shutter."""
    sx, sz, _ = station_xy(unit, std_num)
    pts: list[tuple[float, float]] = [
        (sx, sz),
        (CORRIDOR_EAST_X, sz),
        (CORRIDOR_EAST_X, SHUTTER_Z_RET),
        (0.0, SHUTTER_Z_RET),
        (-10.0, SHUTTER_Z_RET),
    ]
    if via_empty_bay:
        pts.extend([(-13.0, 4.0), EMPTY_BAY_XY, POINT33_XY, (EV_CORRIDOR_X, SHUTTER_Z_RET), CTU_EMPTY_XY])
    if abs(end_xy[1] - SHUTTER_Z_RET) > 0.2:
        pts.append((end_xy[0], SHUTTER_Z_RET))
    pts.append(end_xy)
    return _dedup_pts(pts)


def _dedup_pts(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for x, z in pts:
        rx, rz = round(x, 2), round(z, 2)
        if not out or (abs(out[-1][0] - rx) > 0.05 or abs(out[-1][1] - rz) > 0.05):
            out.append((rx, rz))
    return out


def offset_station_under_table(unit: str, std_num: int, offset_m: float = 1.1) -> tuple[float, float]:
    """Return separate Under Table empty-collection point slightly downstream of STD."""
    sx, sz, h = station_xy(unit, std_num)
    return (round(sx + math.cos(h) * offset_m, 2), round(sz + math.sin(h) * offset_m, 2))


# ---------------------------------------------------------------------------
# Step 1: SHA-256 & Excel Diff (2026-12-03 vs 2026-12-09 10:55)
# ---------------------------------------------------------------------------
def sha256_prefix(path: Path, n: int = 16) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:n]


def run_excel_diff() -> dict[str, Any]:
    """Verify the single canonical customer Excel v2 workbook (Dữ liệu mô phỏng 4 line 1 (2).xlsx)."""
    if not EXCEL_SRC.exists():
        return {
            "compared": False,
            "reason": f"Missing source Excel: {EXCEL_SRC.name}",
            "new_exists": False,
        }

    with zipfile.ZipFile(EXCEL_SRC) as z:
        names = z.namelist()
        ext_links = sum(1 for n in names if n.startswith("xl/externalLinks/"))
        drawings = sum(1 for n in names if n.startswith("xl/drawings/drawing") and n.endswith(".xml"))
        media = sum(1 for n in names if n.startswith("xl/media/"))

    wb_v = openpyxl.load_workbook(EXCEL_SRC, data_only=True, read_only=True)
    err_cells = 0
    for sname in wb_v.sheetnames:
        for row in wb_v[sname].iter_rows(values_only=True):
            for val in row:
                if isinstance(val, str) and val.startswith("#"):
                    err_cells += 1
    data_rows = [r for r in list(wb_v["Data"].iter_rows(values_only=True))[1:] if any(x is not None for x in r[:11])]
    ctu_n = sum(1 for r in data_rows if str(r[6] or "").strip().lower() == "o")
    amm_n = sum(1 for r in data_rows if str(r[7] or "").strip().lower() == "o")
    agv_n = sum(1 for r in data_rows if str(r[8] or "").strip().lower() == "o")
    dual_n = sum(1 for r in data_rows if str(r[6] or "").strip().lower() == "o" and str(r[8] or "").strip().lower() == "o")
    sdt19_n = sum(1 for r in data_rows if r[10] and "SDT" in str(r[10]).upper())
    agv_dist_n = sum(1 for r in data_rows if str(r[8] or "").strip().lower() == "o" and r[21] is not None and r[22] is not None)
    amm_x_n = sum(1 for r in data_rows if str(r[7] or "").strip().lower() == "o" and r[23] == 127)
    r_20_n = sum(1 for r in data_rows if r[17] == 20)
    visible_sheets = [s for s in wb_v.sheetnames if wb_v[s].sheet_state == "visible"]
    wb_v.close()

    clean_ok = (
        len(data_rows) == 488
        and ctu_n == 189 and amm_n == 75 and agv_n == 224
        and dual_n == 0 and sdt19_n == 0 and ext_links == 0 and err_cells == 0
        and agv_dist_n == 224 and amm_x_n == 75 and r_20_n == 488
    )
    return {
        "compared": True,
        "single_source_v2": True,
        "new_file": EXCEL_SRC.name,
        "new_bytes": EXCEL_SRC.stat().st_size,
        "new_sha256_16": sha256_prefix(EXCEL_SRC),
        "visible_sheets": visible_sheets,
        "drawings": drawings,
        "media": media,
        "external_links": ext_links,
        "formula_errors": err_cells,
        "sku_counts": {"total": len(data_rows), "CTU": ctu_n, "AMM": amm_n, "AGV": agv_n},
        "dual_flag_count": dual_n,
        "sdt19_count": sdt19_n,
        "agv_dist_measured": agv_dist_n,
        "amm_op_127_count": amm_x_n,
        "charge_20s_count": r_20_n,
        "clean_verified": clean_ok,
        "conclusion": (
            "Nguồn chuẩn duy nhất: Dữ liệu mô phỏng 4 line 1 (2).xlsx — 0 lỗi #, 0 link ngoài, 0 cờ trùng, 0 lỗi STD19; "
            "đủ 488/488 quãng đường riêng (P/S CTU từ gốc C, T/U AMM từ gốc A, V/W AGV từ gốc A) và điều kiện A31–A33 (25 m/phút, sạc 20 s, AGV 100+100 s/thùng, AMM 127 s/cellcon)."
        ),
    }


# ---------------------------------------------------------------------------
# Data Loading (Directly from cleaned_bom_4lines.xlsx + tham-so-nghiep-vu-chot.json)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class BomSku:
    idx: int
    unit: str
    corridor: str
    part_no: str
    part_name: str
    origin: str
    usage: float
    qty_box: float
    mode: str
    process_k: str
    std: str
    std_num: int
    boxes_day: float
    sec_per_box: float
    ctu_go_m: float
    ctu_back_m: float
    amm_go_m: float
    amm_back_m: float
    agv_go_m: float
    agv_back_m: float
    amm_op_s: float
    cellcon_material: str  # 'P' (plastic) or 'S' (sheet metal) for AMM return sorting


@dataclass
class StationMeta:
    unit: str
    corridor: str
    std: str
    std_num: int
    k_code: str
    ctu_boxes: float
    amm_boxes: float
    agv_boxes: float
    total_boxes: float
    ctu_go_m: float
    ctu_back_m: float
    amm_go_m: float
    amm_back_m: float
    agv_go_m: float
    agv_back_m: float
    x_m: float
    z_m: float
    heading_rad: float
    dist_source: str


def load_inputs() -> tuple[dict[str, Any], list[BomSku], list[StationMeta]]:
    """Load locked business spec JSON, all 488 cleaned SKUs, and 80 station coordinates."""
    if not LOCKED_JSON.exists():
        raise FileNotFoundError(f"Missing locked spec JSON: {LOCKED_JSON}")
    if not CLEAN_XLSX.exists():
        raise FileNotFoundError(f"Missing cleaned BOM workbook: {CLEAN_XLSX}")

    spec = json.loads(LOCKED_JSON.read_text(encoding="utf-8"))
    wb = openpyxl.load_workbook(CLEAN_XLSX, data_only=True)

    ws = wb["Cleaned_BOM"]
    skus: list[BomSku] = []
    for r in range(2, ws.max_row + 1):
        part_no = ws.cell(r, 4).value
        if not part_no:
            continue
        unit = str(ws.cell(r, 2).value).strip()
        corridor = str(ws.cell(r, 3).value).strip()
        part_name = str(ws.cell(r, 5).value or "").strip()
        origin = str(ws.cell(r, 6).value or "").strip()
        usage = float(ws.cell(r, 7).value)
        qty_box = float(ws.cell(r, 8).value)
        mode = str(ws.cell(r, 12).value).strip()
        process_k = str(ws.cell(r, 13).value).strip()
        std = str(ws.cell(r, 14).value).strip()
        std_num = int(std.replace("STD", ""))
        boxes_day = float(ws.cell(r, 16).value)
        sec_per_box = float(ws.cell(r, 17).value)
        ctu_go_m = float(ws.cell(r, 18).value)
        ctu_back_m = float(ws.cell(r, 19).value)
        amm_go_m = float(ws.cell(r, 23).value)
        amm_back_m = float(ws.cell(r, 24).value)
        agv_go_m = float(ws.cell(r, 40).value)
        agv_back_m = float(ws.cell(r, 41).value)
        amm_op_s = float(ws.cell(r, 43).value)
        # Heuristic classification for Cellcon empty sorting (P = plastic vs S = sheet metal)
        upper_name = part_name.upper()
        is_metal = any(
            tok in upper_name
            for tok in ("PLATE", "SPRING", "SCREW", "PIN", "SHAFT", "BRACKET", "EARTH", "COLLAR", "WASHER", "CLIP", "RING", "BOLT", "NUT")
        )
        skus.append(BomSku(
            idx=len(skus),
            unit=unit,
            corridor=corridor,
            part_no=str(part_no).strip(),
            part_name=part_name,
            origin=origin,
            usage=usage,
            qty_box=qty_box,
            mode=mode,
            process_k=process_k,
            std=std,
            std_num=std_num,
            boxes_day=boxes_day,
            sec_per_box=sec_per_box,
            ctu_go_m=ctu_go_m,
            ctu_back_m=ctu_back_m,
            amm_go_m=amm_go_m,
            amm_back_m=amm_back_m,
            agv_go_m=agv_go_m,
            agv_back_m=agv_back_m,
            amm_op_s=amm_op_s,
            cellcon_material="S" if is_metal else "P",
        ))

    ws_st = wb["STD_80_Matrix"]
    stations: list[StationMeta] = []
    for r in range(5, 85):
        unit = str(ws_st.cell(r, 2).value).strip()
        corridor = str(ws_st.cell(r, 3).value).strip()
        k_code = str(ws_st.cell(r, 4).value).strip()
        std = str(ws_st.cell(r, 5).value).strip()
        std_num = int(std.replace("STD", ""))
        x_m, z_m, heading = station_xy(unit, std_num)
        stations.append(StationMeta(
            unit=unit,
            corridor=corridor,
            std=std,
            std_num=std_num,
            k_code=k_code,
            ctu_boxes=round(float(ws_st.cell(r, 10).value or 0.0), 2),
            amm_boxes=round(float(ws_st.cell(r, 11).value or 0.0), 2),
            agv_boxes=round(float(ws_st.cell(r, 12).value or 0.0), 2),
            total_boxes=round(float(ws_st.cell(r, 13).value or 0.0), 2),
            ctu_go_m=round(float(ws_st.cell(r, 15).value), 2),
            ctu_back_m=round(float(ws_st.cell(r, 16).value), 2),
            amm_go_m=round(float(ws_st.cell(r, 18).value), 2),
            amm_back_m=round(float(ws_st.cell(r, 19).value), 2),
            agv_go_m=round(float(ws_st.cell(r, 24).value), 2),
            agv_back_m=round(float(ws_st.cell(r, 25).value), 2),
            x_m=x_m,
            z_m=z_m,
            heading_rad=heading,
            dist_source=str(ws_st.cell(r, 21).value or "").strip(),
        ))
    wb.close()
    assert len(skus) == 488, f"Expected 488 SKUs, got {len(skus)}"
    assert len(stations) == 80, f"Expected 80 stations, got {len(stations)}"
    return spec, skus, stations


# ---------------------------------------------------------------------------
# Single-Lane FIFO Directed Edge Network (Headway & Non-Overtaking Blocking)
# ---------------------------------------------------------------------------
class SingleLaneSegment:
    """Models a directed 1-way magnetic-tape segment with FIFO non-overtaking headway."""

    def __init__(self, name: str, headway_s: float) -> None:
        self.name = name
        self.headway_s = headway_s
        self.last_req: float = -1e9
        self.last_enter: float = -1e9
        self.last_exit: float = -1e9
        self.passages: int = 0
        self.total_block_s: float = 0.0
        self.max_block_s: float = 0.0
        self.passage_times: list[float] = []

    def traverse(
        self,
        t_req: float,
        free_travel_s: float,
        inline_dwell_s: float = 0.0,
        record_times: bool = False,
    ) -> tuple[float, float, float, float]:
        """Reserve segment transit strictly in chronological order (fail-closed assertion)."""
        if t_req + 1e-6 < self.last_req:
            raise AssertionError(
                f"Non-chronological traversal on {self.name}: t_req={t_req:.3f} < last_req={self.last_req:.3f}"
            )
        self.last_req = t_req
        t_enter = max(t_req, self.last_enter + self.headway_s)
        t_free_exit = t_enter + max(0.0, free_travel_s) + max(0.0, inline_dwell_s)
        t_exit = max(t_free_exit, self.last_exit + self.headway_s)
        entry_block = t_enter - t_req
        trail_block = t_exit - t_free_exit
        self.last_enter = t_enter
        self.last_exit = t_exit
        self.passages += 1
        blk = entry_block + trail_block
        self.total_block_s += blk
        if blk > self.max_block_s:
            self.max_block_s = blk
        if record_times:
            self.passage_times.append(t_enter)
        return entry_block, t_enter, trail_block, t_exit


class SharedTrackNetwork:
    """Single-lane directed network linking AMS warehouse, shutter doorway, and 4 U-lines."""

    def __init__(
        self,
        enable_blocking: bool = True,
        door_headway_s: float = 8.0,
        lane_headway_s: float = 6.0,
        dock_block_factor: float = 0.35,
    ) -> None:
        h_door = door_headway_s if enable_blocking else 0.0
        h_lane = lane_headway_s if enable_blocking else 0.0
        self.enable_blocking = enable_blocking
        self.dock_block_factor = dock_block_factor if enable_blocking else 0.0
        self.segments: dict[str, SingleLaneSegment] = {
            "ACR_B2_EXIT": SingleLaneSegment("ACR_B2_EXIT", 10.0 if enable_blocking else 0.0),
            "ACR_B3_EXIT": SingleLaneSegment("ACR_B3_EXIT", 10.0 if enable_blocking else 0.0),
            "SHUTTER_OUT": SingleLaneSegment("SHUTTER_OUT", h_door),
            "TRUNK_OUT": SingleLaneSegment("TRUNK_OUT", h_lane),
            "UPPER_FUSER": SingleLaneSegment("UPPER_FUSER", h_lane),
            "UPPER_CONVEYING": SingleLaneSegment("UPPER_CONVEYING", h_lane),
            "LOWER_DLP": SingleLaneSegment("LOWER_DLP", h_lane),
            "LOWER_IMAGE": SingleLaneSegment("LOWER_IMAGE", h_lane),
            "TRUNK_RET": SingleLaneSegment("TRUNK_RET", h_lane),
            "SHUTTER_RET": SingleLaneSegment("SHUTTER_RET", h_door),
            "EMPTY_BAY": SingleLaneSegment("EMPTY_BAY", 13.0 if enable_blocking else 0.0),
            "CTU_CHARGE_Q": SingleLaneSegment("CTU_CHARGE_Q", 4.0 if enable_blocking else 0.0),
        }

    def peak_doorway_passages_per_hour(self, horizon_s: float) -> float:
        times = sorted(
            self.segments["SHUTTER_OUT"].passage_times
            + self.segments["SHUTTER_RET"].passage_times
        )
        if not times or horizon_s <= 0:
            return 0.0
        best = 0
        left = 0
        for right, t_r in enumerate(times):
            while t_r - times[left] > 3600.0:
                left += 1
            if right - left + 1 > best:
                best = right - left + 1
        return float(best)


# ---------------------------------------------------------------------------
# Vehicle State Accounting & Compact Replay Trace Recorder
# ---------------------------------------------------------------------------
@dataclass
class VehicleTracker:
    vid: str
    fleet: str
    home_xy: tuple[float, float]
    available_at: float = 0.0
    busy_s: dict[str, float] = field(default_factory=lambda: {s: 0.0 for s in FLEXSIM_STATES})
    blocked_by_cause: dict[str, float] = field(default_factory=dict)
    sh1_blocked_by_cause: dict[str, float] = field(default_factory=dict)
    trips: int = 0
    boxes: int = 0
    breakdowns: int = 0
    trace: list[list[Any]] = field(default_factory=list)

    def add_interval(
        self,
        t0: float,
        t1: float,
        state: str,
        horizon_s: float,
        record_horizon_s: float = 0.0,
        pts: list[tuple[float, float]] | None = None,
        cargo_full: int = 0,
        cargo_empty: int = 0,
        note: str = "",
        blk_cause: str = "",
    ) -> None:
        if t1 <= t0 + 1e-9 or t0 >= horizon_s:
            return
        c0 = max(0.0, t0)
        c1 = min(horizon_s, t1)
        if c1 <= c0 + 1e-9:
            return
        dur = c1 - c0
        self.busy_s[state] += dur
        if state == "Blocked":
            ckey = blk_cause or "OTHER"
            self.blocked_by_cause[ckey] = self.blocked_by_cause.get(ckey, 0.0) + dur
        if record_horizon_s > 0.0 and c0 < record_horizon_s:
            r1 = min(record_horizon_s, c1)
            sh1_dur = r1 - c0
            if state == "Blocked" and sh1_dur > 1e-9:
                ckey = blk_cause or "OTHER"
                self.sh1_blocked_by_cause[ckey] = self.sh1_blocked_by_cause.get(ckey, 0.0) + sh1_dur
            if sh1_dur < 0.05:
                return
            wpts = pts if pts else [self.home_xy]
            flat_pts = [coord for xy in wpts for coord in xy]
            self.trace.append([
                round(c0, 1),
                round(r1, 1),
                FLEXSIM_STATES.index(state),
                flat_pts,
                cargo_full,
                cargo_empty,
                note,
            ])

    def finalize_idle(self, horizon_s: float) -> dict[str, float]:
        active = sum(self.busy_s[s] for s in FLEXSIM_STATES if s != "Idle")
        self.busy_s["Idle"] = max(0.0, horizon_s - active)
        return dict(self.busy_s)


def travel_time_split_s(
    dist_m: float,
    straight_m_s: float = 0.500,
    corner_m: float = MEASURED_CORNER_DIST_M,
    corner_m_s: float = MEASURED_CORNER_SPEED_M_S,
) -> float:
    """Compute realistic leg travel time using measured straight and corner speeds."""
    cm = min(max(0.0, dist_m), corner_m)
    sm = max(0.0, dist_m - cm)
    return sm / straight_m_s + cm / corner_m_s


# ---------------------------------------------------------------------------
# Scenario Configuration & Integrated Multi-Fleet DES Runner
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class SimConfig:
    label: str
    n_acr: int
    n_ctu: int
    n_agv: int
    n_amm: int
    n_shifts: int = 5
    seeds: tuple[int, ...] = (11, 22, 33, 44, 55)
    takt_s: float = 115.0
    machines_per_shift: int = 238
    # Open Question #1: ACR inbound putaway sharing Block 2 & 3
    inbound_boxes_per_shift: float = 0.0
    inbound_pattern: str = "uniform"  # "uniform" or "two_wave_peak"
    acr_cycle_s: float = 340.0
    acr_block_split: tuple[int, int, float] | None = None  # (n_b2, n_b3, b2_share)
    include_hancon_supply: bool = True
    # Open Question #2: Conveyor transit 97 s (1-way) vs 194 s (97+97 s)
    conv_total_s: float = 194.0
    # Open Question #3: AGV batching window, PULL different-process rule, Under Table stop, line cycle 100 s/box (điều kiện A32)
    agv_max_batch: int = 3
    agv_batch_window_s: float = 300.0
    agv_load_per_box_s: float = 100.0
    agv_strict_window: bool = True
    agv_different_process_only: bool = True
    agv_separate_under_table: bool = True
    agv_under_table_travel_s: float = 14.0  # decel + advance ~3 m + redock at Under Table (part of 100 s/box total)
    agv_xyz_dwell_s: float = 43.0  # 43 s supply @ STD + 14 s ->Under Table + 43 s collect empty = 100 s/box (điều kiện A32)
    agv_wh_empty_unload_s: float = 0.0  # Empty return included in 100 s/box line+empty spec (A32)
    agv_charge_s: float = 20.0  # Data!R = 20 s
    agv_rt_delta_m: float = 0.0
    # Open Question #4: CTU steady-state availability & charge time (Excel v2: 25 m/min & 20 s charge)
    ctu_availability: float = 1.0
    ctu_mttr_s: float = 180.0
    ctu_charge_s: float = 20.0  # Data!R = 20 s (vs 30 s RFID map sensitivity)
    ctu_pick_s: float = 13.0
    ctu_swap_s: float = 13.0
    ctu_empty_drop_s: float = 13.0
    ctu_speed_straight_m_s: float = 0.500
    ctu_use_excel_speed: bool = True  # True -> customer Excel v2 speed 25 m/min = 0.4167 m/s (Total纏め!K4)
    # AMM customer spec (điều kiện A33 & Data!X = 127 s / 1 cellcon total: 35 WH load + 12 lid + 35 collect + 35 supply + 10 WH drop)
    amm_max_batch: int = 6
    amm_open_lid_s: float = 12.0
    amm_lid_per_stop: bool = False  # False = once/trip when amm_lid_per_box=False
    amm_lid_per_box: bool = True  # True -> 12 s/cellcon so total handling == exact 127 s/cellcon for any batch size
    amm_collect_empty_s: float = 35.0
    amm_supply_full_s: float = 35.0
    amm_wh_load_per_box_s: float = 35.0
    amm_wh_drop_per_box_s: float = 10.0
    amm_wh_flat_swap_s: float = 0.0
    amm_charge_s: float = 20.0  # Data!R = 20 s
    amm_safety_margin_s: float = 900.0
    amm_two_corridor_cross_m: float = 86.0
    hancon_rack_capacity: int = 36
    # Shared network blocking & buffer policy
    enable_blocking: bool = True
    door_headway_s: float = 8.0
    lane_headway_s: float = 6.0
    rigid_buffers: bool = False  # True -> fixed 3-box CTU / 2-box AGV stress check
    record_trace_shift1: bool = False


@dataclass
class LiveSku:
    bom: BomSku
    go_s: float
    back_s: float
    max_boxes: int
    rop_parts: float
    on_hand: float
    on_order: int = 0
    stockout_events: int = 0
    stockout_s: float = 0.0
    orders_placed: int = 0
    orders_delivered: int = 0


ALL_BLOCK_CAUSES = (
    "SHUTTER_OUT",
    "SHUTTER_RET",
    "TRUNK_OUT",
    "TRUNK_RET",
    "UPPER_FUSER",
    "UPPER_CONVEYING",
    "LOWER_DLP",
    "LOWER_IMAGE",
    "EMPTY_BAY",
    "CTU_CHARGE_Q",
    "ACR_B2_EXIT",
    "ACR_B3_EXIT",
    "AGV_BATCH_WAIT",
    "CTU_MINOR_STOP",
)


def _summarize_blocking(
    fleet_groups: dict[str, list[VehicleTracker]],
    horizon_s: float,
    n_shifts: float,
    use_sh1: bool = False,
) -> dict[str, Any]:
    """Build exact per-fleet and per-segment blocking breakdown (conserves Blocked total to 0.0 s)."""
    by_fleet: dict[str, dict[str, Any]] = {}
    seg_totals_s: dict[str, float] = {k: 0.0 for k in ALL_BLOCK_CAUSES}
    seg_by_fleet_s: dict[str, dict[str, float]] = {
        k: {fn: 0.0 for fn in ("ACR", "CTU", "AGV", "AMM")} for k in ALL_BLOCK_CAUSES
    }
    grand_blk_s = 0.0

    for fn in ("ACR", "CTU", "AGV", "AMM"):
        flist = fleet_groups.get(fn, [])
        if not flist or horizon_s <= 0:
            by_fleet[fn] = {
                "n_veh": 0,
                "total_pct": 0.0,
                "total_min_per_shift": 0.0,
                "track_pct": 0.0,
                "track_min_per_shift": 0.0,
                "batch_wait_pct": 0.0,
                "batch_wait_min_per_shift": 0.0,
                "minor_stop_pct": 0.0,
                "minor_stop_min_per_shift": 0.0,
            }
            continue
        denom = len(flist) * horizon_s
        f_tot = f_track = f_batch = f_minor = 0.0
        for v in flist:
            cmap = v.sh1_blocked_by_cause if use_sh1 else v.blocked_by_cause
            for ckey, dur in cmap.items():
                f_tot += dur
                if ckey == "AGV_BATCH_WAIT":
                    f_batch += dur
                elif ckey == "CTU_MINOR_STOP":
                    f_minor += dur
                else:
                    f_track += dur
                if ckey in seg_totals_s:
                    seg_totals_s[ckey] += dur
                    seg_by_fleet_s[ckey][fn] += dur
        grand_blk_s += f_tot
        by_fleet[fn] = {
            "n_veh": len(flist),
            "total_pct": round(f_tot / denom * 100.0, 2),
            "total_min_per_shift": round((f_tot / max(1e-9, n_shifts)) / 60.0, 1),
            "track_pct": round(f_track / denom * 100.0, 2),
            "track_min_per_shift": round((f_track / max(1e-9, n_shifts)) / 60.0, 1),
            "batch_wait_pct": round(f_batch / denom * 100.0, 2),
            "batch_wait_min_per_shift": round((f_batch / max(1e-9, n_shifts)) / 60.0, 1),
            "minor_stop_pct": round(f_minor / denom * 100.0, 2),
            "minor_stop_min_per_shift": round((f_minor / max(1e-9, n_shifts)) / 60.0, 1),
        }

    by_segment: dict[str, dict[str, Any]] = {}
    for ckey in ALL_BLOCK_CAUSES:
        tot_s = seg_totals_s[ckey]
        by_segment[ckey] = {
            "total_s_per_shift": round(tot_s / max(1e-9, n_shifts), 1),
            "total_min_per_shift": round((tot_s / max(1e-9, n_shifts)) / 60.0, 1),
            "share_of_blocked_pct": round((tot_s / grand_blk_s * 100.0) if grand_blk_s > 1e-6 else 0.0, 1),
            "by_fleet_min_per_shift": {
                fn: round((seg_by_fleet_s[ckey][fn] / max(1e-9, n_shifts)) / 60.0, 1)
                for fn in ("ACR", "CTU", "AGV", "AMM")
            },
        }
    return {"by_fleet": by_fleet, "by_segment": by_segment}


def _make_home_positions(n_acr: int, n_ctu: int, n_agv: int, n_amm: int) -> dict[str, list[tuple[float, float]]]:
    acr_pos = []
    for i in range(n_acr):
        is_b3 = i % 2 == 1
        col = (i // 2) % 4
        row = (i // 2) // 4
        x = -76.5 + col * 3.0
        z = (-11.0 + row * 2.8) if is_b3 else (4.0 + row * 2.8)
        acr_pos.append((round(x, 2), round(z, 2)))
    # CTU home queue East/South of blue charging circle C (-61, +7), strictly left of EV (-36)
    ctu_pos = [
        (round(-57.5 + (i % 7) * 1.9, 2), round(6.6 + (i // 7) * 1.8, 2))
        for i in range(n_ctu)
    ]
    # AGV home staging behind yellow charging circle A (-19, -6), strictly right of EV (-33) near shutter
    agv_pos = [
        (round(-13.5 - (i % 6) * 2.2, 2), round(-9.8 - (i // 6) * 2.1, 2))
        for i in range(n_agv)
    ]
    # AMM home beside green charging circle A (-53, +18), South of CTU, left of EV
    amm_pos = [
        (round(-53.0 + (i % 2) * 2.0, 2), round(18.0 + (i // 2) * 2.0, 2))
        for i in range(n_amm)
    ]
    return {"ACR": acr_pos, "CTU": ctu_pos, "AGV": agv_pos, "AMM": amm_pos}


def _acr_rack_bay_xy(sidx: int, blk: int) -> tuple[float, float]:
    col = sidx % 4
    aisle = (sidx // 4) % 3
    x = -76.5 + col * 2.8
    z = (-11.2 + aisle * 3.6) if blk == 1 else (3.8 + aisle * 3.6)
    return (round(x, 2), round(z, 2))


def run_integrated_scenario(
    skus_bom: list[BomSku],
    cfg: SimConfig,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Run integrated 4-fleet DES across all configured seeds and return summary + optional shift-1 trace."""
    shift_s = cfg.machines_per_shift * cfg.takt_s
    horizon_s = cfg.n_shifts * shift_s
    total_ticks = cfg.n_shifts * cfg.machines_per_shift

    ctu_boms = [b for b in skus_bom if b.mode == "CTU"]
    sku_acr_block: dict[int, int] = {}
    if cfg.acr_block_split is not None:
        n_b2, n_b3, b2_share = cfg.acr_block_split
        assert n_b2 + n_b3 == cfg.n_acr, "acr_block_split must sum to n_acr"
        tot_b = sum(b.boxes_day for b in ctu_boms)
        target_b2 = tot_b * b2_share
        cur_b2 = 0.0
        for b in sorted(ctu_boms, key=lambda x: -x.boxes_day):
            if cur_b2 + b.boxes_day <= target_b2 + 1e-6 or cur_b2 < target_b2 * 0.5:
                sku_acr_block[b.idx] = 0
                cur_b2 += b.boxes_day
            else:
                sku_acr_block[b.idx] = 1
        acr_block_of_idx = [0] * n_b2 + [1] * n_b3
    else:
        for b in ctu_boms:
            sku_acr_block[b.idx] = 0
        acr_block_of_idx = [0] * cfg.n_acr

    def leg_time(dist_m: float, corner_m: float) -> float:
        if cfg.ctu_use_excel_speed:
            return dist_m * (60.0 / 25.0)
        return travel_time_split_s(dist_m, cfg.ctu_speed_straight_m_s, corner_m)

    seed_metrics: list[dict[str, Any]] = []
    exported_trace: dict[str, Any] | None = None
    stop_counter_by_mode: dict[str, Counter[str]] = {
        "CTU": Counter(),
        "AGV": Counter(),
        "AMM": Counter(),
    }
    key_buffers: dict[str, int] = {}

    for seed_i, seed in enumerate(cfg.seeds):
        rng = random.Random(seed)
        rec_h = shift_s if (cfg.record_trace_shift1 and seed_i == 0) else 0.0
        net = SharedTrackNetwork(
            enable_blocking=cfg.enable_blocking,
            door_headway_s=cfg.door_headway_s,
            lane_headway_s=cfg.lane_headway_s,
        )
        homes = _make_home_positions(cfg.n_acr, cfg.n_ctu, cfg.n_agv, cfg.n_amm)
        acrs = [VehicleTracker(f"ACR_{i + 1}", "ACR", homes["ACR"][i]) for i in range(cfg.n_acr)]
        ctus = [VehicleTracker(f"CTU_{i + 1}", "CTU", homes["CTU"][i]) for i in range(cfg.n_ctu)]
        agvs = [VehicleTracker(f"AGV_{i + 1}", "AGV", homes["AGV"][i]) for i in range(cfg.n_agv)]
        amms = [VehicleTracker(f"AMM_{i + 1}", "AMM", homes["AMM"][i]) for i in range(cfg.n_amm)]

        # Initialize all 488 SKUs in steady-state (s, Q) renewal phase
        live_skus: list[LiveSku] = []
        for b in skus_bom:
            if b.mode == "CTU":
                go_s = leg_time(b.ctu_go_m, 9.0)
                back_s = leg_time(b.ctu_back_m, 11.0)
                base_lt = cfg.acr_cycle_s + cfg.conv_total_s + cfg.ctu_pick_s + go_s + cfg.ctu_swap_s
                if cfg.rigid_buffers:
                    max_b = 3
                    rop = min(max_b * b.qty_box - b.usage, max(b.qty_box, math.ceil(base_lt / cfg.takt_s) * b.usage))
                    hi = min(max_b * b.qty_box, rop + b.qty_box)
                    lo = max(b.usage, min(rop, hi - b.usage))
                    init_h = rng.uniform(lo, hi)
                else:
                    avail_pad = 350.0 if cfg.ctu_availability < 1.0 else 0.0
                    design_lt = base_lt + 2.5 * cfg.acr_cycle_s + avail_pad
                    rop_lt = base_lt + 1.5 * cfg.acr_cycle_s + avail_pad
                    rop = math.ceil(rop_lt / cfg.takt_s) * b.usage
                    max_b = max(3, math.ceil(design_lt / b.sec_per_box) + 1)
                    if rop + b.qty_box > max_b * b.qty_box:
                        max_b = math.ceil((rop + b.qty_box) / b.qty_box)
                    init_h = rng.uniform(rop + 0.05 * b.qty_box, rop + b.qty_box)
            elif b.mode == "AGV":
                go_m = max(40.0, b.agv_go_m - cfg.agv_rt_delta_m / 2.0)
                bk_m = max(40.0, b.agv_back_m - cfg.agv_rt_delta_m / 2.0)
                go_s = leg_time(go_m, 9.0)
                back_s = leg_time(bk_m, 9.0)
                prep_est = cfg.agv_batch_window_s if cfg.agv_max_batch > 1 else cfg.agv_load_per_box_s
                base_lt = prep_est + go_s + cfg.agv_xyz_dwell_s + 120.0
                if cfg.rigid_buffers:
                    max_b = 2
                    rop = min(max_b * b.qty_box - b.usage, max(b.qty_box, math.ceil(base_lt / cfg.takt_s) * b.usage))
                    hi = min(max_b * b.qty_box, rop + b.qty_box)
                    lo = max(b.usage, min(rop, hi - b.usage))
                    init_h = rng.uniform(lo, hi)
                else:
                    design_lt = base_lt + prep_est + 550.0
                    rop_lt = base_lt + 420.0
                    rop = max(b.qty_box, math.ceil(rop_lt / cfg.takt_s) * b.usage)
                    max_b = max(2, math.ceil(design_lt / b.sec_per_box) + 1)
                    if rop + b.qty_box > max_b * b.qty_box:
                        max_b = math.ceil((rop + b.qty_box) / b.qty_box)
                    init_h = rng.uniform(rop + 0.05 * b.qty_box, rop + b.qty_box)
            else:  # AMM
                go_s = leg_time(b.amm_go_m, 9.0)
                back_s = leg_time(b.amm_back_m, 9.0)
                lid_est = cfg.amm_open_lid_s * (cfg.amm_max_batch if (cfg.amm_lid_per_box or cfg.amm_lid_per_stop) else 1)
                trip_handle_est = (
                    cfg.amm_wh_flat_swap_s
                    + cfg.amm_max_batch * (cfg.amm_wh_load_per_box_s + cfg.amm_wh_drop_per_box_s)
                    + lid_est
                    + cfg.amm_max_batch * (cfg.amm_collect_empty_s + cfg.amm_supply_full_s)
                )
                base_lt = go_s + trip_handle_est + cfg.amm_safety_margin_s
                # 2-box baseline rule from điều kiện R02, expanded dynamically if consumption is fast
                rop = max(b.qty_box, math.ceil((base_lt + 1200.0) / cfg.takt_s) * b.usage)
                max_b = max(2, math.ceil((rop + b.qty_box) / b.qty_box))
                init_h = rng.uniform(rop + 0.05 * b.qty_box, rop + b.qty_box)

            if seed_i == 0 and b.part_no in ("3V2L700140", "3V2ND29010", "3V2XC29011", "3V2L712010"):
                key_buffers[b.part_no] = max_b
            live_skus.append(LiveSku(
                bom=b,
                go_s=go_s,
                back_s=back_s,
                max_boxes=max_b,
                rop_parts=rop,
                on_hand=init_h,
            ))

        # Event heap: (time_s, seq, kind, payload)
        ev_seq = 0
        pq: list[tuple[float, int, str, Any]] = []

        def push(t: float, kind: str, payload: Any = None) -> None:
            nonlocal ev_seq
            ev_seq += 1
            heapq.heappush(pq, (t, ev_seq, kind, payload))

        # Queues & instrumentation
        acr_queues: list[list[tuple[float, str, int]]] = [[], []]  # (req_t, job_type, sidx)
        ctu_ready: list[tuple[float, float, str, int]] = []  # (ready_t, req_t, job_type, sidx)
        agv_pending: dict[str, list[tuple[float, int]]] = {"UPPER": [], "LOWER": []}
        agv_staging: list[dict[str, Any]] = []
        agv_idle_ids: list[int] = list(range(cfg.n_agv))
        amm_pending: list[tuple[float, float, int]] = []  # (deadline_t, req_t, sidx)

        lead_times: dict[str, list[float]] = {"CTU": [], "AGV": [], "AMM": []}
        inbound_completed = 0
        hancon_supplied = 0
        cellcon_consumed_since_hancon = 0
        cellcon_empty_buf = {"P": 0, "S": 0}
        hancon_sorted_full = {"P": 0, "S": 0}
        hancon_baffa_recycled = 0
        hancon_rack_level = cfg.hancon_rack_capacity
        hancon_rack_min = cfg.hancon_rack_capacity

        # Hard invariant counters verified by automated tests
        max_batch_seen = {"ACR": 0, "CTU": 0, "AGV": 0, "AMM": 0}
        agv_same_process_violations = 0
        agv_under_table_stops = 0
        agv_sequence_violations = 0
        amm_sequence_violations = 0
        amm_lower_tray_used = 0
        first_stop_s: float | None = None
        first_stop_info: str = ""
        stockout_events_log: list[dict[str, Any]] = []

        # Per-CTU-cycle breakdown probability matching steady-state availability A:
        #   E[down] / (E[up_cycle] + E[down]) = 1 - A  =>  p_fail = ((1 - A) / A) * (avg_cycle / mttr)
        # Note: clamp to 0.92 so trial reference A=0.273 stays well-defined per trip.
        est_ctu_cycle = 780.0
        if cfg.ctu_availability >= 0.9999:
            ctu_fail_prob = 0.0
            ctu_eff_mttr = 0.0
        elif cfg.ctu_availability <= 0.30:
            # Direct empirical trial NG rate (8/11 = 72.7%)
            ctu_fail_prob = 8.0 / 11.0
            ctu_eff_mttr = 360.0
        else:
            raw_ratio = (1.0 - cfg.ctu_availability) / cfg.ctu_availability
            ctu_fail_prob = min(0.55, raw_ratio * est_ctu_cycle / cfg.ctu_mttr_s)
            ctu_eff_mttr = (raw_ratio * est_ctu_cycle) / ctu_fail_prob

        # Schedule ACR Inbound putaway arrivals (Open Question #1)
        if cfg.inbound_boxes_per_shift > 0 and cfg.n_acr > 0:
            total_in = round(cfg.inbound_boxes_per_shift * cfg.n_shifts)
            per_shift_in = round(cfg.inbound_boxes_per_shift)
            idx_in = 0
            for sh in range(cfg.n_shifts):
                base_t = sh * shift_s
                count_sh = per_shift_in if sh < cfg.n_shifts - 1 else max(0, total_in - idx_in)
                for k in range(count_sh):
                    if cfg.inbound_pattern == "two_wave_peak":
                        # 70% concentrated in two 1.5 h receiving waves (0.5–2.0 h and 4.0–5.5 h)
                        u = rng.random()
                        if u < 0.35:
                            off = rng.uniform(1800.0, 7200.0)
                        elif u < 0.70:
                            off = rng.uniform(14400.0, 19800.0)
                        else:
                            off = rng.uniform(0.0, shift_s - 60.0)
                    else:
                        step = shift_s / max(1, count_sh)
                        off = (k + 0.5) * step
                    blk = (idx_in % 2) if cfg.acr_block_split is not None else 0
                    push(base_t + off, "INBOUND_ARRIVE", (blk, idx_in))
                    idx_in += 1

        def find_free_vehicle(fleet_list: list[VehicleTracker], now: float, allowed_blk: int | None = None) -> int | None:
            best_i = None
            best_avail = float("inf")
            for i, v in enumerate(fleet_list):
                if allowed_blk is not None and acr_block_of_idx[i] != allowed_blk:
                    continue
                if v.available_at <= now + 1e-9 and v.available_at < best_avail:
                    best_avail = v.available_at
                    best_i = i
            return best_i

        def start_hop_chain(v: VehicleTracker, now: float, hops: list[tuple[Any, ...]], done_event: tuple[str, Any]) -> None:
            """Execute vehicle movement/segment hops strictly in chronological min-heap order."""
            v.available_at = float("inf")
            push(now, "HOP_STEP", (v, hops, 0, done_event))

        _dummy_pts = [(0.0, 0.0), (0.0, 0.0), (0.0, 0.0), (0.0, 0.0)]

        def maybe_out(start_xy: tuple[float, float], u: str, sn: int) -> list[tuple[float, float]]:
            return build_outbound_waypoints(start_xy, u, sn) if rec_h > 0.0 else _dummy_pts

        def maybe_ret(u: str, sn: int, end_xy: tuple[float, float], via_empty: bool) -> list[tuple[float, float]]:
            return build_return_waypoints(u, sn, end_xy, via_empty_bay=via_empty) if rec_h > 0.0 else _dummy_pts

        def maybe_between(u1: str, s1: int, u2: str, s2: int) -> list[tuple[float, float]]:
            return build_between_stops_waypoints(u1, s1, u2, s2) if rec_h > 0.0 else _dummy_pts

        def step_hop(now: float, v: VehicleTracker, hops: list[tuple[Any, ...]], idx: int, done_event: tuple[str, Any]) -> None:
            if idx >= len(hops):
                v.available_at = now
                push(now, done_event[0], done_event[1])
                return
            hop = hops[idx]
            hkind = hop[0]
            if hkind == "ACT":
                _, dur, state, pts, full_c, empty_c, note, emit = hop
                end_t = now + dur
                v.add_interval(now, end_t, state, horizon_s, rec_h, pts, full_c, empty_c, note)
                if emit is not None:
                    push(end_t, emit[0], emit[1])
                push(end_t, "HOP_STEP", (v, hops, idx + 1, done_event))
            elif hkind == "SEG":
                _, seg_name, travel_s, dwell_blk_s, state, pts, full_c, empty_c, note, rec_door, mid_down_s = hop
                seg = net.segments[seg_name]
                eb, te, tb, tx = seg.traverse(now, travel_s, dwell_blk_s, record_times=rec_door)
                if eb > 0.0:
                    v.add_interval(now, te, "Blocked", horizon_s, rec_h, [pts[0]], full_c, empty_c, f"{seg_name} wait", blk_cause=seg_name)
                travel_end = te + travel_s
                if travel_s > 0.0:
                    v.add_interval(te, travel_end, state, horizon_s, rec_h, pts, full_c, empty_c, note)
                cur = travel_end
                if mid_down_s > 0.0:
                    v.add_interval(cur, cur + mid_down_s, "Blocked", horizon_s, rec_h, [pts[-1]], full_c, empty_c, f"CTU minor stop {mid_down_s:.0f}s", blk_cause="CTU_MINOR_STOP")
                    cur += mid_down_s
                if tb > 0.0:
                    v.add_interval(cur, cur + tb, "Blocked", horizon_s, rec_h, [pts[-1]], full_c, empty_c, f"{seg_name} queue", blk_cause=seg_name)
                    cur += tb
                push(cur, "HOP_STEP", (v, hops, idx + 1, done_event))
            else:
                raise ValueError(f"Unknown hop kind: {hkind}")

        def try_dispatch_acr(now: float) -> None:
            for blk in (0, 1):
                q = acr_queues[blk]
                while q:
                    vid = find_free_vehicle(acrs, now, allowed_blk=blk if cfg.acr_block_split is not None else None)
                    if vid is None:
                        break
                    # Prioritize Outbound line replenishment & HAN-CON ahead of Inbound putaway
                    out_idx = next((i for i, item in enumerate(q) if item[1] != "INBOUND"), 0)
                    req_t, job_type, sidx = q.pop(out_idx)
                    v = acrs[vid]
                    v.trips += 1
                    v.boxes += 1
                    max_batch_seen["ACR"] = max(max_batch_seen["ACR"], 1)

                    vis_blk = 1 if (vid % 2 == 1) else 0
                    bay_xy = _acr_rack_bay_xy(sidx, vis_blk)
                    exit_xy = (-66.0, 4.0)
                    enter_xy = (-66.0, -4.5) if vis_blk == 1 else (-66.0, 5.0)
                    seg_name = "ACR_B3_EXIT" if vis_blk == 1 else "ACR_B2_EXIT"

                    c_dur = cfg.acr_cycle_s
                    t_app = c_dur * 0.30
                    t_pick = c_dur * 0.20
                    t_carry = c_dur * 0.32
                    t_drop = c_dur * 0.18

                    if job_type == "INBOUND":
                        hops = [
                            ("ACT", t_app, "EmptyTravel", [v.home_xy, enter_xy], 0, 0, f"IN#{sidx}→Gate", None),
                            ("SEG", seg_name, 0.0, t_pick * 0.2, "LoadUnload", [enter_xy], 0, 0, f"IN#{sidx} gate", False, 0.0),
                            ("ACT", t_pick, "LoadUnload", [enter_xy], 1, 0, f"IN#{sidx} pick", None),
                            ("ACT", t_carry, "LoadedTravel", [enter_xy, bay_xy], 1, 0, f"IN#{sidx}→Shelf", None),
                            ("ACT", t_drop, "LoadUnload", [bay_xy], 1, 0, f"IN#{sidx} put", None),
                        ]
                        start_hop_chain(v, now, hops, ("INBOUND_DONE", vid))
                    else:
                        tag = f"HANC#{sidx}" if job_type == "HANCON" else live_skus[sidx].bom.part_no
                        hops = [
                            ("ACT", t_app, "EmptyTravel", [v.home_xy, bay_xy], 0, 0, f"{tag}→Shelf", None),
                            ("ACT", t_pick, "LoadUnload", [bay_xy], 1, 0, f"{tag} lift", None),
                            ("SEG", seg_name, t_carry, t_drop * 0.2, "LoadedTravel", [bay_xy, exit_xy], 1, 0, f"{tag}→Conv", False, 0.0),
                            ("ACT", t_drop, "LoadUnload", [exit_xy], 1, 0, f"{tag} drop", None),
                        ]
                        start_hop_chain(v, now, hops, ("ACR_FREE", (vid, req_t, job_type, sidx)))

        def try_dispatch_ctu(now: float) -> None:
            while ctu_ready:
                vid = find_free_vehicle(ctus, now)
                if vid is None:
                    break

                def _urgency(item: tuple[float, float, str, int]) -> float:
                    _, rq, jt, si = item
                    if jt == "HANCON":
                        return 1e6 + rq
                    sk = live_skus[si]
                    return (sk.on_hand / sk.bom.usage) * cfg.takt_s - sk.go_s

                best_pos = min(range(len(ctu_ready)), key=lambda i: _urgency(ctu_ready[i]))
                _, req_t, job_type, sidx = ctu_ready.pop(best_pos)
                v = ctus[vid]
                v.trips += 1
                v.boxes += 1
                max_batch_seen["CTU"] = max(max_batch_seen["CTU"], 1)

                pickup_xy = CTU_PICKUP_XY
                empty_xy = CTU_EMPTY_XY

                if job_type == "HANCON":
                    hanc_xy = HANC_RACK_XY
                    t_go = leg_time(26.0, 4.5)
                    t_bk = leg_time(26.0, 4.5)
                    hops: list[tuple[Any, ...]] = [
                        ("ACT", cfg.ctu_pick_s, "LoadUnload", [pickup_xy], 1, 0, "HAN-CON pick", None),
                        ("ACT", t_go, "LoadedTravel", [pickup_xy, (-62.0, 12.0), hanc_xy], 1, 0, "→HAN_C棚", None),
                        ("ACT", cfg.ctu_swap_s, "LoadUnload", [hanc_xy], 1, 1, "HAN-CON swap", ("HANCON_DELIVERED", None)),
                        ("ACT", t_bk, "EmptyTravel", [hanc_xy, (-62.0, 12.0), CTU_CHARGE_XY], 0, 1, "HAN-CON ret", None),
                    ]
                    if cfg.ctu_charge_s > 0.0:
                        hops.append(("ACT", cfg.ctu_charge_s, "Charging", [CTU_CHARGE_XY], 0, 0, f"Charge {cfg.ctu_charge_s:.0f}s @C", None))
                    start_hop_chain(v, now, hops, ("CTU_FREE", vid))
                    continue

                sk = live_skus[sidx]
                u, sn = sk.bom.unit, sk.bom.std_num
                st_xy = station_xy(u, sn)[:2]
                corr = sk.bom.corridor
                cz = LINE_CENTER_Z[u]
                seg1 = "UPPER_FUSER" if corr == "UPPER" else "LOWER_DLP"
                seg2 = "UPPER_CONVEYING" if corr == "UPPER" else "LOWER_IMAGE"
                is_first_line = u in ("FUSER", "DLP")

                down_s = 0.0
                if ctu_fail_prob > 0.0 and rng.random() < ctu_fail_prob:
                    v.breakdowns += 1
                    down_s = rng.uniform(0.65, 1.35) * ctu_eff_mttr

                t_wh_out = sk.go_s * 0.28
                t_trunk_out = max(1.0, sk.go_s * 0.14 - 4.0)
                t_lines_go = max(2.0, sk.go_s - t_wh_out - 4.0 - t_trunk_out)
                swap_blk = (cfg.ctu_swap_s + down_s * 0.25) * net.dock_block_factor

                hops = [
                    ("ACT", cfg.ctu_pick_s, "LoadUnload", [pickup_xy], 1, 0, f"{sk.bom.part_no} pick", None),
                    ("ACT", t_wh_out, "LoadedTravel", [pickup_xy, (-62.0, SHUTTER_Z_OUT), (EV_CORRIDOR_X, SHUTTER_Z_OUT), (-1.0, SHUTTER_Z_OUT)], 1, 0, f"→Shutter ({u} {sk.bom.std})", None),
                    ("SEG", "SHUTTER_OUT", 4.0, 0.0, "LoadedTravel", [(-1.0, SHUTTER_Z_OUT), (1.0, SHUTTER_Z_OUT)], 1, 0, "Shutter out", True, 0.0),
                    ("SEG", "TRUNK_OUT", t_trunk_out, 0.0, "LoadedTravel", [(1.0, SHUTTER_Z_OUT), (28.0, SHUTTER_Z_OUT), (CORRIDOR_WEST_SPLIT_X, cz)], 1, 0, "Trunk out", False, 0.0),
                ]
                if is_first_line:
                    # Enter Line 1 (FUSER/DLP) -> Swap -> MUST continue East through Line 2 (CONVEYING/IMAGE) -> East turnaround
                    t_pass2 = min(sk.back_s * 0.28, 52.0)
                    t_ret_trunk = max(2.0, sk.back_s * 0.65 - t_pass2)
                    hops.extend([
                        ("SEG", seg1, t_lines_go, swap_blk, "LoadedTravel", [(CORRIDOR_WEST_SPLIT_X, cz), st_xy], 1, 0, f"→{u} {sk.bom.std}", False, down_s),
                        ("ACT", cfg.ctu_swap_s, "LoadUnload", [st_xy], 1, 1, f"Swap 1-1 @ {u} {sk.bom.std}", ("SKU_DELIVER", (req_t, sidx, "CTU"))),
                        ("SEG", seg2, t_pass2, 0.0, "EmptyTravel", [st_xy, (58.0, cz), (CORRIDOR_EAST_X, cz)], 0, 1, f"Thru {seg2}", False, 0.0),
                        ("SEG", "TRUNK_RET", t_ret_trunk, 0.0, "EmptyTravel", [(CORRIDOR_EAST_X, cz), (CORRIDOR_EAST_X, SHUTTER_Z_RET), (1.0, SHUTTER_Z_RET)], 0, 1, f"Ret {u}→Door", False, 0.0),
                    ])
                else:
                    # MUST pass through Line 1 (FUSER/DLP) first -> Enter Line 2 (CONVEYING/IMAGE) -> Swap -> East turnaround
                    t_pass1 = min(t_lines_go * 0.50, 52.0)
                    t_in2 = max(2.0, t_lines_go - t_pass1)
                    hops.extend([
                        ("SEG", seg1, t_pass1, 0.0, "LoadedTravel", [(CORRIDOR_WEST_SPLIT_X, cz), (38.0, cz), (58.0, cz)], 1, 0, f"Thru {seg1}", False, 0.0),
                        ("SEG", seg2, t_in2, swap_blk, "LoadedTravel", [(58.0, cz), st_xy], 1, 0, f"→{u} {sk.bom.std}", False, down_s),
                        ("ACT", cfg.ctu_swap_s, "LoadUnload", [st_xy], 1, 1, f"Swap 1-1 @ {u} {sk.bom.std}", ("SKU_DELIVER", (req_t, sidx, "CTU"))),
                        ("SEG", "TRUNK_RET", sk.back_s * 0.65, 0.0, "EmptyTravel", [st_xy, (CORRIDOR_EAST_X, cz), (CORRIDOR_EAST_X, SHUTTER_Z_RET), (1.0, SHUTTER_Z_RET)], 0, 1, f"Ret {u}→Door", False, 0.0),
                    ])
                hops.extend([
                    ("SEG", "SHUTTER_RET", 4.0, 0.0, "EmptyTravel", [(1.0, SHUTTER_Z_RET), (-1.0, SHUTTER_Z_RET)], 0, 1, "Shutter in", True, 0.0),
                    ("ACT", max(1.0, sk.back_s * 0.35 - 4.0), "EmptyTravel", [(-1.0, SHUTTER_Z_RET), (-13.0, SHUTTER_Z_RET), (EV_CORRIDOR_X, SHUTTER_Z_RET), (-62.0, SHUTTER_Z_RET), CTU_EMPTY_XY], 0, 1, "→EmptyBoxReturn", None),
                    ("SEG", "EMPTY_BAY", 0.0, cfg.ctu_empty_drop_s * 0.5, "LoadUnload", [empty_xy], 0, 1, "EmptyBay slot", False, 0.0),
                    ("ACT", cfg.ctu_empty_drop_s, "LoadUnload", [empty_xy], 0, 1, "Drop empty Oricon", None),
                ])
                if cfg.ctu_charge_s > 0.0:
                    hops.append(("SEG", "CTU_CHARGE_Q", 0.0, 0.0, "Charging", [CTU_CHARGE_XY], 0, 0, "Charge slot", False, 0.0))
                    hops.append(("ACT", cfg.ctu_charge_s, "Charging", [CTU_CHARGE_XY], 0, 0, f"Charge {cfg.ctu_charge_s:.0f}s @C", None))
                start_hop_chain(v, now, hops, ("CTU_FREE", vid))

        def assign_agv_pending(now: float) -> None:
            # 1. Attach compatible pending requests to staging AGVs on the same corridor
            for st in agv_staging:
                corr = st["corr"]
                q = agv_pending[corr]
                used_procs: set[tuple[str, str]] = st["used_procs"]
                i = 0
                while i < len(q) and len(st["items"]) < cfg.agv_max_batch:
                    req_t, sidx = q[i]
                    proc_key = (live_skus[sidx].bom.unit, live_skus[sidx].bom.process_k)
                    if cfg.agv_different_process_only and proc_key in used_procs:
                        i += 1
                        continue
                    cand_start = max(now, st["loader_free"])
                    cand_done = cand_start + cfg.agv_load_per_box_s
                    if cfg.agv_strict_window and cand_done > st["start_t"] + cfg.agv_batch_window_s + 1e-9:
                        break
                    q.pop(i)
                    v = agvs[st["vid"]]
                    if cand_start > st["loader_free"] + 1e-9:
                        v.add_interval(st["loader_free"], cand_start, "Blocked", horizon_s, rec_h, [v.home_xy], len(st["items"]), 0, "Wait batch window", blk_cause="AGV_BATCH_WAIT")
                    v.add_interval(cand_start, cand_done, "LoadUnload", horizon_s, rec_h, [v.home_xy], len(st["items"]) + 1, 0, f"Pick+Scan {live_skus[sidx].bom.part_no}")
                    st["items"].append((req_t, sidx))
                    used_procs.add(proc_key)
                    st["loader_free"] = cand_done
                    if len(st["items"]) == cfg.agv_max_batch:
                        st["depart_t"] = cand_done
                        push(cand_done, "AGV_DEPART", st["id"])
                    elif cand_done > st["depart_t"]:
                        st["depart_t"] = cand_done
                        push(cand_done, "AGV_DEPART", st["id"])

            # 2. Allocate idle AGVs for remaining pending requests (prioritizing oldest request)
            while agv_idle_ids:
                candidates = []
                for corr in ("UPPER", "LOWER"):
                    if agv_pending[corr]:
                        candidates.append((agv_pending[corr][0][0], corr))
                if not candidates:
                    break
                candidates.sort()
                _, corr = candidates[0]
                vid = agv_idle_ids.pop(0)
                v = agvs[vid]
                req_t, sidx = agv_pending[corr].pop(0)
                proc_key = (live_skus[sidx].bom.unit, live_skus[sidx].bom.process_k)
                load_end = now + cfg.agv_load_per_box_s
                v.add_interval(now, load_end, "LoadUnload", horizon_s, rec_h, [v.home_xy], 1, 0, f"Pick+Scan {live_skus[sidx].bom.part_no}")
                st_id = ev_seq + 1
                depart_t = load_end if cfg.agv_max_batch == 1 else (now + cfg.agv_batch_window_s)
                st_rec = {
                    "id": st_id,
                    "vid": vid,
                    "corr": corr,
                    "start_t": now,
                    "loader_free": load_end,
                    "depart_t": max(depart_t, load_end),
                    "items": [(req_t, sidx)],
                    "used_procs": {proc_key},
                }
                agv_staging.append(st_rec)
                # Fill immediately if compatible items are already waiting
                q = agv_pending[corr]
                i = 0
                while i < len(q) and len(st_rec["items"]) < cfg.agv_max_batch:
                    rq2, s2 = q[i]
                    pk2 = (live_skus[s2].bom.unit, live_skus[s2].bom.process_k)
                    if cfg.agv_different_process_only and pk2 in st_rec["used_procs"]:
                        i += 1
                        continue
                    c_start = st_rec["loader_free"]
                    c_done = c_start + cfg.agv_load_per_box_s
                    if cfg.agv_strict_window and c_done > st_rec["start_t"] + cfg.agv_batch_window_s + 1e-9:
                        break
                    q.pop(i)
                    v.add_interval(c_start, c_done, "LoadUnload", horizon_s, rec_h, [v.home_xy], len(st_rec["items"]) + 1, 0, f"Pick+Scan {live_skus[s2].bom.part_no}")
                    st_rec["items"].append((rq2, s2))
                    st_rec["used_procs"].add(pk2)
                    st_rec["loader_free"] = c_done
                if len(st_rec["items"]) == cfg.agv_max_batch or st_rec["loader_free"] > st_rec["depart_t"]:
                    st_rec["depart_t"] = st_rec["loader_free"]
                push(st_rec["depart_t"], "AGV_DEPART", st_id)

        def execute_agv_trip(now: float, st_id: int) -> None:
            nonlocal agv_same_process_violations, agv_under_table_stops, agv_sequence_violations
            match_idx = next((i for i, s in enumerate(agv_staging) if s["id"] == st_id), None)
            if match_idx is None:
                return
            st = agv_staging[match_idx]
            if now + 1e-9 < st["depart_t"]:
                return  # Superseded by extended depart timestamp
            agv_staging.pop(match_idx)

            vid = st["vid"]
            v = agvs[vid]
            if now > st["loader_free"] + 1e-9:
                v.add_interval(st["loader_free"], now, "Blocked", horizon_s, rec_h, [v.home_xy], len(st["items"]), 0, "Wait batch cutoff", blk_cause="AGV_BATCH_WAIT")
            items = sorted(st["items"], key=lambda x: station_route_order(live_skus[x[1]].bom.unit, live_skus[x[1]].bom.std_num))
            nb = len(items)
            v.trips += 1
            v.boxes += nb
            max_batch_seen["AGV"] = max(max_batch_seen["AGV"], nb)
            if cfg.agv_different_process_only:
                pkeys = [(live_skus[si].bom.unit, live_skus[si].bom.process_k) for _, si in items]
                if len(pkeys) != len(set(pkeys)):
                    agv_same_process_violations += 1

            first_sk = live_skus[items[0][1]]
            last_sk = live_skus[items[-1][1]]
            corr = first_sk.bom.corridor
            cz = LINE_CENTER_Z[first_sk.bom.unit]
            seg1 = "UPPER_FUSER" if corr == "UPPER" else "LOWER_DLP"
            seg2 = "UPPER_CONVEYING" if corr == "UPPER" else "LOWER_IMAGE"
            l1_items = [it for it in items if live_skus[it[1]].bom.unit in ("FUSER", "DLP")]
            l2_items = [it for it in items if live_skus[it[1]].bom.unit in ("CONVEYING ASSY", "IMAGE")]

            full_cnt = nb
            empty_cnt = 0
            go_first = first_sk.go_s
            t_wh_out = go_first * 0.22
            t_trunk_out = max(1.0, go_first * 0.16 - 4.0)
            t_lines_go = max(2.0, go_first - t_wh_out - 4.0 - t_trunk_out)
            dwell_per_box = cfg.agv_xyz_dwell_s * (2.0 if cfg.agv_separate_under_table else 1.0)

            hops: list[tuple[Any, ...]] = [
                ("ACT", t_wh_out, "LoadedTravel", [v.home_xy, AGV_CHARGE_XY, (-13.0, -6.0), (-13.0, SHUTTER_Z_OUT), (-1.0, SHUTTER_Z_OUT)], full_cnt, 0, f"AGV({nb}b)→Door", None),
                ("SEG", "SHUTTER_OUT", 4.0, 0.0, "LoadedTravel", [(-1.0, SHUTTER_Z_OUT), (1.0, SHUTTER_Z_OUT)], full_cnt, 0, "Shutter out", True, 0.0),
                ("SEG", "TRUNK_OUT", t_trunk_out, 0.0, "LoadedTravel", [(1.0, SHUTTER_Z_OUT), (28.0, SHUTTER_Z_OUT), (CORRIDOR_WEST_SPLIT_X, cz)], full_cnt, 0, "Trunk out", False, 0.0),
            ]

            def _append_agv_stop_actions(stop_list: list[tuple[float, int]], start_prev: LiveSku | None) -> LiveSku | None:
                nonlocal full_cnt, empty_cnt, agv_under_table_stops
                prev_s = start_prev
                for req_t, sidx in stop_list:
                    sk = live_skus[sidx]
                    st_xy = station_xy(sk.bom.unit, sk.bom.std_num)[:2]
                    if prev_s is not None:
                        inter_s = max(10.0, abs(sk.go_s - prev_s.go_s) + 10.0)
                        bpts = maybe_between(prev_s.bom.unit, prev_s.bom.std_num, sk.bom.unit, sk.bom.std_num)
                        hops.append(("ACT", inter_s, "LoadedTravel", bpts, full_cnt, empty_cnt, f"→{sk.bom.unit} {sk.bom.std}", None))
                    hops.append(("ACT", cfg.agv_xyz_dwell_s, "LoadUnload", [st_xy], full_cnt, empty_cnt, f"X-Y-Z supply @ {sk.bom.std}", ("SKU_DELIVER", (req_t, sidx, "AGV"))))
                    full_cnt -= 1
                    if cfg.agv_separate_under_table:
                        ut_xy = offset_station_under_table(sk.bom.unit, sk.bom.std_num, 1.15)
                        hops.append(("ACT", cfg.agv_under_table_travel_s, "LoadedTravel" if full_cnt > 0 else "EmptyTravel", [st_xy, ut_xy], full_cnt, empty_cnt, "→Under Table", None))
                        hops.append(("ACT", cfg.agv_xyz_dwell_s, "LoadUnload", [ut_xy], full_cnt, empty_cnt + 1, "Collect empty (Under Table)", None))
                        agv_under_table_stops += 1
                    else:
                        hops.append(("ACT", cfg.agv_xyz_dwell_s, "LoadUnload", [st_xy], full_cnt, empty_cnt + 1, "Collect empty (same stop)", None))
                    empty_cnt += 1
                    prev_s = sk
                return prev_s

            prev_sk: LiveSku | None = None
            if l1_items:
                l1_first_sk = live_skus[l1_items[0][1]]
                l1_first_xy = station_xy(l1_first_sk.bom.unit, l1_first_sk.bom.std_num)[:2]
                l1_blk = len(l1_items) * dwell_per_box * net.dock_block_factor
                hops.append(("SEG", seg1, t_lines_go, l1_blk, "LoadedTravel", [(CORRIDOR_WEST_SPLIT_X, cz), l1_first_xy], full_cnt, empty_cnt, f"→{l1_first_sk.bom.unit} {l1_first_sk.bom.std}", False, 0.0))
                prev_sk = _append_agv_stop_actions(l1_items, None)
            else:
                t_pass1 = min(t_lines_go * 0.50, 52.0)
                hops.append(("SEG", seg1, t_pass1, 0.0, "LoadedTravel", [(CORRIDOR_WEST_SPLIT_X, cz), (38.0, cz), (58.0, cz)], full_cnt, empty_cnt, f"Thru {seg1}", False, 0.0))
                t_lines_go = max(2.0, t_lines_go - t_pass1)

            bk_s = last_sk.back_s
            last_xy = station_xy(last_sk.bom.unit, last_sk.bom.std_num)[:2]
            if l2_items:
                l2_first_sk = live_skus[l2_items[0][1]]
                l2_first_xy = station_xy(l2_first_sk.bom.unit, l2_first_sk.bom.std_num)[:2]
                l2_blk = len(l2_items) * dwell_per_box * net.dock_block_factor
                if prev_sk is not None:
                    inter_s = max(10.0, abs(l2_first_sk.go_s - prev_sk.go_s) + 10.0)
                    p_xy = station_xy(prev_sk.bom.unit, prev_sk.bom.std_num)[:2]
                    hops.append(("SEG", seg2, inter_s, l2_blk, "LoadedTravel", [p_xy, (58.0, cz), l2_first_xy], full_cnt, empty_cnt, f"→{l2_first_sk.bom.unit} {l2_first_sk.bom.std}", False, 0.0))
                else:
                    hops.append(("SEG", seg2, t_lines_go, l2_blk, "LoadedTravel", [(58.0, cz), l2_first_xy], full_cnt, empty_cnt, f"→{l2_first_sk.bom.unit} {l2_first_sk.bom.std}", False, 0.0))
                _append_agv_stop_actions(l2_items, None)
                hops.append(("SEG", "TRUNK_RET", bk_s * 0.70, 0.0, "EmptyTravel", [last_xy, (CORRIDOR_EAST_X, cz), (CORRIDOR_EAST_X, SHUTTER_Z_RET), (1.0, SHUTTER_Z_RET)], 0, empty_cnt, f"Ret ({empty_cnt} empty)", False, 0.0))
            else:
                # Must traverse through Line 2 (CONVEYING/IMAGE) West->East before exiting to TRUNK_RET
                t_pass2 = min(bk_s * 0.28, 52.0)
                t_ret_trunk = max(2.0, bk_s * 0.70 - t_pass2)
                hops.append(("SEG", seg2, t_pass2, 0.0, "EmptyTravel", [last_xy, (58.0, cz), (CORRIDOR_EAST_X, cz)], 0, empty_cnt, f"Thru {seg2}", False, 0.0))
                hops.append(("SEG", "TRUNK_RET", t_ret_trunk, 0.0, "EmptyTravel", [(CORRIDOR_EAST_X, cz), (CORRIDOR_EAST_X, SHUTTER_Z_RET), (1.0, SHUTTER_Z_RET)], 0, empty_cnt, f"Ret ({empty_cnt} empty)", False, 0.0))

            hops.extend([
                ("SEG", "SHUTTER_RET", 4.0, 0.0, "EmptyTravel", [(1.0, SHUTTER_Z_RET), (-1.0, SHUTTER_Z_RET)], 0, empty_cnt, "Shutter in", True, 0.0),
                ("ACT", max(1.0, bk_s * 0.30 - 4.0), "EmptyTravel", [(-1.0, SHUTTER_Z_RET), (-13.0, 4.0), EMPTY_BAY_XY, POINT33_XY, (-13.0, -6.0), AGV_CHARGE_XY], 0, empty_cnt, "→AGV staging A", None),
            ])
            if cfg.agv_wh_empty_unload_s > 0.0:
                hops.append(("ACT", nb * cfg.agv_wh_empty_unload_s, "LoadUnload", [EMPTY_BAY_XY], 0, empty_cnt, f"Unload {nb} empty", None))
            if cfg.agv_charge_s > 0.0:
                hops.append(("ACT", cfg.agv_charge_s, "Charging", [AGV_CHARGE_XY], 0, 0, f"Charge {cfg.agv_charge_s:.0f}s @A (AGV)", None))
            start_hop_chain(v, now, hops, ("AGV_FREE", vid))

        def try_dispatch_amm(now: float) -> None:
            nonlocal hancon_rack_level, hancon_rack_min, amm_sequence_violations
            while amm_pending:
                vid = find_free_vehicle(amms, now)
                if vid is None:
                    break
                amm_pending.sort(key=lambda x: x[0])  # earliest deadline first
                earliest_dl = amm_pending[0][0]
                ready_full = len(amm_pending) >= cfg.amm_max_batch
                due_now = now >= earliest_dl - 1e-6
                if not (ready_full or due_now):
                    break

                # Prefer filling upper HAN-CON tray (lower tray disabled) with same-corridor items first
                lead_corr = live_skus[amm_pending[0][2]].bom.corridor
                same_c = [x for x in amm_pending if live_skus[x[2]].bom.corridor == lead_corr]
                other_c = [x for x in amm_pending if live_skus[x[2]].bom.corridor != lead_corr]
                if len(same_c) >= cfg.amm_max_batch:
                    chosen = same_c[: cfg.amm_max_batch]
                else:
                    chosen = same_c + other_c[: cfg.amm_max_batch - len(same_c)]
                chosen_ids = {id(x) for x in chosen}
                amm_pending[:] = [x for x in amm_pending if id(x) not in chosen_ids]

                items = sorted(
                    chosen,
                    key=lambda x: (
                        0 if live_skus[x[2]].bom.corridor == lead_corr else 1,
                        station_route_order(live_skus[x[2]].bom.unit, live_skus[x[2]].bom.std_num),
                    ),
                )
                nb = len(items)
                v = amms[vid]
                v.trips += 1
                v.boxes += nb
                max_batch_seen["AMM"] = max(max_batch_seen["AMM"], nb)
                if nb > cfg.amm_max_batch:
                    amm_sequence_violations += 1

                # Track 1 HAN-CON pulled from HAN_C棚 gravity rack (PA 2: 36 HAN-CON capacity)
                hancon_rack_level = max(0, hancon_rack_level - 1)
                hancon_rack_min = min(hancon_rack_min, hancon_rack_level)

                hanc_xy = HANC_RACK_XY
                full_cnt = nb
                empty_cnt = 0
                wh_load = cfg.amm_wh_flat_swap_s + nb * cfg.amm_wh_load_per_box_s
                first_sk = live_skus[items[0][2]]
                last_sk = live_skus[items[-1][2]]
                go_first = first_sk.go_s
                t_wh_out = go_first * 0.25
                t_trunk_out = max(1.0, go_first * 0.15 - 4.0)
                t_lines_go = max(2.0, go_first - t_wh_out - 4.0 - t_trunk_out)

                hops: list[tuple[Any, ...]] = [
                    ("ACT", wh_load, "LoadUnload", [hanc_xy], nb, 0, f"Load {nb} Cellcon @ HAN_C棚", None),
                    ("ACT", t_wh_out, "LoadedTravel", [hanc_xy, (-62.0, SHUTTER_Z_OUT), (EV_CORRIDOR_X, SHUTTER_Z_OUT), (-1.0, SHUTTER_Z_OUT)], full_cnt, 0, f"AMM({nb}c)→Door", None),
                    ("SEG", "SHUTTER_OUT", 4.0, 0.0, "LoadedTravel", [(-1.0, SHUTTER_Z_OUT), (1.0, SHUTTER_Z_OUT)], full_cnt, 0, "Shutter out", True, 0.0),
                ]

                lid_opened = False
                mats_returned: list[str] = []
                # Group items by corridor in traversal order (lead_corr first, optional second corridor after)
                corr_groups: list[tuple[str, list[tuple[float, float, int]]]] = []
                for it in items:
                    c_it = live_skus[it[2]].bom.corridor
                    if not corr_groups or corr_groups[-1][0] != c_it:
                        corr_groups.append((c_it, [it]))
                    else:
                        corr_groups[-1][1].append(it)

                amm_dwell_box = cfg.amm_collect_empty_s + cfg.amm_supply_full_s + (cfg.amm_open_lid_s if cfg.amm_lid_per_box else 0.0)

                def _append_amm_stop_actions(stop_list: list[tuple[float, float, int]], prev_s: LiveSku | None, prev_l: tuple[str, str] | None) -> tuple[LiveSku | None, tuple[str, str] | None]:
                    nonlocal full_cnt, empty_cnt, lid_opened
                    ps, pl = prev_s, prev_l
                    for _, req_t, sidx in stop_list:
                        sk = live_skus[sidx]
                        st_xy = station_xy(sk.bom.unit, sk.bom.std_num)[:2]
                        loc = (sk.bom.unit, sk.bom.std)
                        if ps is not None and loc != pl:
                            inter_s = max(10.0, abs(sk.go_s - ps.go_s) + 10.0)
                            bpts = maybe_between(ps.bom.unit, ps.bom.std_num, sk.bom.unit, sk.bom.std_num)
                            hops.append(("ACT", inter_s, "LoadedTravel", bpts, full_cnt, empty_cnt, f"→{sk.bom.unit} {sk.bom.std}", None))
                        if cfg.amm_open_lid_s > 0.0 and (cfg.amm_lid_per_box or (not lid_opened) or (cfg.amm_lid_per_stop and loc != pl)):
                            hops.append(("ACT", cfg.amm_open_lid_s, "LoadUnload", [st_xy], full_cnt, empty_cnt, f"Open HAN-CON lid ({cfg.amm_open_lid_s:.0f}s)", None))
                            lid_opened = True
                        hops.append(("ACT", cfg.amm_collect_empty_s, "LoadUnload", [st_xy], full_cnt, empty_cnt + 1, f"Collect empty Cellcon ({sk.bom.cellcon_material})", None))
                        empty_cnt += 1
                        hops.append(("ACT", cfg.amm_supply_full_s, "LoadUnload", [st_xy], full_cnt, empty_cnt, f"Supply {sk.bom.part_no} (On Table)", ("SKU_DELIVER", (req_t, sidx, "AMM"))))
                        full_cnt -= 1
                        mats_returned.append(sk.bom.cellcon_material)
                        ps, pl = sk, loc
                    return ps, pl

                bk_s = last_sk.back_s
                for g_idx, (c_name, g_items) in enumerate(corr_groups):
                    cz = -12.5 if c_name == "UPPER" else -5.5
                    seg1 = "UPPER_FUSER" if c_name == "UPPER" else "LOWER_DLP"
                    seg2 = "UPPER_CONVEYING" if c_name == "UPPER" else "LOWER_IMAGE"
                    l1_it = [it for it in g_items if live_skus[it[2]].bom.unit in ("FUSER", "DLP")]
                    l2_it = [it for it in g_items if live_skus[it[2]].bom.unit in ("CONVEYING ASSY", "IMAGE")]
                    is_last_corr = (g_idx == len(corr_groups) - 1)

                    if g_idx == 0:
                        hops.append(("SEG", "TRUNK_OUT", t_trunk_out, 0.0, "LoadedTravel", [(1.0, SHUTTER_Z_OUT), (28.0, SHUTTER_Z_OUT), (CORRIDOR_WEST_SPLIT_X, cz)], full_cnt, empty_cnt, "Trunk out", False, 0.0))
                        rem_go = t_lines_go
                    else:
                        cross_s = leg_time(cfg.amm_two_corridor_cross_m, 14.0)
                        prev_cz = -12.5 if corr_groups[g_idx - 1][0] == "UPPER" else -5.5
                        hops.append(("SEG", "TRUNK_RET", cross_s * 0.65, 0.0, "LoadedTravel", [(CORRIDOR_EAST_X, prev_cz), (CORRIDOR_EAST_X, SHUTTER_Z_RET), (28.0, SHUTTER_Z_RET), (28.0, SHUTTER_Z_OUT), (CORRIDOR_WEST_SPLIT_X, cz)], full_cnt, empty_cnt, f"Cross→{c_name}", False, 0.0))
                        rem_go = max(2.0, cross_s * 0.35)

                    ps_loc: tuple[LiveSku | None, tuple[str, str] | None] = (None, None)
                    if l1_it:
                        f1 = live_skus[l1_it[0][2]]
                        f1_xy = station_xy(f1.bom.unit, f1.bom.std_num)[:2]
                        hops.append(("SEG", seg1, rem_go, len(l1_it) * amm_dwell_box * net.dock_block_factor, "LoadedTravel", [(CORRIDOR_WEST_SPLIT_X, cz), f1_xy], full_cnt, empty_cnt, f"→{f1.bom.unit} {f1.bom.std}", False, 0.0))
                        ps_loc = _append_amm_stop_actions(l1_it, None, None)
                    else:
                        t_p1 = min(rem_go * 0.50, 52.0)
                        hops.append(("SEG", seg1, t_p1, 0.0, "LoadedTravel", [(CORRIDOR_WEST_SPLIT_X, cz), (38.0, cz), (58.0, cz)], full_cnt, empty_cnt, f"Thru {seg1}", False, 0.0))
                        rem_go = max(2.0, rem_go - t_p1)

                    g_last_sk = live_skus[g_items[-1][2]]
                    g_last_xy = station_xy(g_last_sk.bom.unit, g_last_sk.bom.std_num)[:2]
                    if l2_it:
                        f2 = live_skus[l2_it[0][2]]
                        f2_xy = station_xy(f2.bom.unit, f2.bom.std_num)[:2]
                        if ps_loc[0] is not None:
                            inter_s = max(10.0, abs(f2.go_s - ps_loc[0].go_s) + 10.0)
                            p_xy = station_xy(ps_loc[0].bom.unit, ps_loc[0].bom.std_num)[:2]
                            hops.append(("SEG", seg2, inter_s, len(l2_it) * amm_dwell_box * net.dock_block_factor, "LoadedTravel", [p_xy, (58.0, cz), f2_xy], full_cnt, empty_cnt, f"→{f2.bom.unit} {f2.bom.std}", False, 0.0))
                        else:
                            hops.append(("SEG", seg2, rem_go, len(l2_it) * amm_dwell_box * net.dock_block_factor, "LoadedTravel", [(58.0, cz), f2_xy], full_cnt, empty_cnt, f"→{f2.bom.unit} {f2.bom.std}", False, 0.0))
                        _append_amm_stop_actions(l2_it, None, None)
                        if is_last_corr:
                            hops.append(("SEG", "TRUNK_RET", bk_s * 0.70, 0.0, "EmptyTravel", [g_last_xy, (CORRIDOR_EAST_X, cz), (CORRIDOR_EAST_X, SHUTTER_Z_RET), (1.0, SHUTTER_Z_RET)], 0, empty_cnt, f"Ret {empty_cnt} empty Cellcon", False, 0.0))
                    else:
                        t_p2 = min(bk_s * 0.28, 52.0) if is_last_corr else 20.0
                        hops.append(("SEG", seg2, t_p2, 0.0, "EmptyTravel" if is_last_corr else "LoadedTravel", [g_last_xy, (58.0, cz), (CORRIDOR_EAST_X, cz)], full_cnt, empty_cnt, f"Thru {seg2}", False, 0.0))
                        if is_last_corr:
                            hops.append(("SEG", "TRUNK_RET", max(2.0, bk_s * 0.70 - t_p2), 0.0, "EmptyTravel", [(CORRIDOR_EAST_X, cz), (CORRIDOR_EAST_X, SHUTTER_Z_RET), (1.0, SHUTTER_Z_RET)], 0, empty_cnt, f"Ret {empty_cnt} empty Cellcon", False, 0.0))

                wh_drop = cfg.amm_wh_flat_swap_s + nb * cfg.amm_wh_drop_per_box_s
                hops.extend([
                    ("SEG", "SHUTTER_RET", 4.0, 0.0, "EmptyTravel", [(1.0, SHUTTER_Z_RET), (-1.0, SHUTTER_Z_RET)], 0, empty_cnt, "Shutter in", True, 0.0),
                    ("ACT", max(1.0, bk_s * 0.30 - 4.0), "EmptyTravel", [(-1.0, SHUTTER_Z_RET), (EV_CORRIDOR_X, SHUTTER_Z_RET), (-53.0, SHUTTER_Z_RET), AMM_CHARGE_XY], 0, empty_cnt, "→AMM Charge A & HAN_C棚", None),
                ])
                if cfg.amm_charge_s > 0.0:
                    hops.append(("ACT", cfg.amm_charge_s, "Charging", [AMM_CHARGE_XY], 0, empty_cnt, f"Charge {cfg.amm_charge_s:.0f}s @A (AMM)", None))
                if wh_drop > 0.0:
                    hops.append(("ACT", wh_drop, "LoadUnload", [hanc_xy], 0, empty_cnt, "Drop/sort empty HAN-CON", None))
                start_hop_chain(v, now, hops, ("AMM_FREE", (vid, mats_returned)))

        push(cfg.takt_s, "TICK", 1)

        while pq:
            now, _, kind, payload = heapq.heappop(pq)
            if now > horizon_s + 1e-6:
                break

            if kind == "HOP_STEP":
                v_obj, hops_list, h_idx, done_ev = payload
                step_hop(now, v_obj, hops_list, h_idx, done_ev)

            elif kind == "TICK":
                tick_no: int = payload
                for sk in live_skus:
                    sk.on_hand -= sk.bom.usage
                    if sk.on_hand < -1e-9:
                        sk.stockout_events += 1
                        sk.stockout_s += cfg.takt_s
                        stop_counter_by_mode[sk.bom.mode][sk.bom.part_no] += 1
                        if first_stop_s is None:
                            first_stop_s = now
                            first_stop_info = f"{sk.bom.mode}: {sk.bom.part_no} @ {sk.bom.unit} {sk.bom.std}"
                        if rec_h > 0.0 and now <= rec_h and len(stockout_events_log) < 50:
                            stockout_events_log.append({
                                "t": round(now, 1),
                                "mode": sk.bom.mode,
                                "part_no": sk.bom.part_no,
                                "unit": sk.bom.unit,
                                "std": sk.bom.std,
                            })
                        sk.on_hand = 0.0

                    while sk.on_hand + sk.on_order * sk.bom.qty_box <= sk.rop_parts + 1e-9:
                        sk.on_order += 1
                        sk.orders_placed += 1
                        if sk.bom.mode == "CTU":
                            acr_queues[sku_acr_block[sk.bom.idx]].append((now, "OUTBOUND", sk.bom.idx))
                        elif sk.bom.mode == "AGV":
                            agv_pending[sk.bom.corridor].append((now, sk.bom.idx))
                        else:
                            # Dynamic deadline per PULL Slide 9
                            time_to_empty = (sk.on_hand / sk.bom.usage) * cfg.takt_s
                            est_service = (
                                cfg.amm_wh_flat_swap_s
                                + cfg.amm_max_batch * cfg.amm_wh_load_per_box_s
                                + cfg.amm_open_lid_s * (cfg.amm_max_batch if (cfg.amm_lid_per_box or cfg.amm_lid_per_stop) else 1)
                                + cfg.amm_max_batch * (cfg.amm_collect_empty_s + cfg.amm_supply_full_s)
                                + sk.go_s
                                + cfg.amm_safety_margin_s
                            )
                            dl = max(now, now + time_to_empty - est_service)
                            amm_pending.append((dl, now, sk.bom.idx))
                            push(dl, "AMM_DEADLINE", None)
                            cellcon_consumed_since_hancon += 1
                            if cfg.include_hancon_supply and cellcon_consumed_since_hancon >= 6:
                                cellcon_consumed_since_hancon -= 6
                                acr_queues[0].append((now, "HANCON", hancon_supplied))

                try_dispatch_acr(now)
                try_dispatch_ctu(now)
                assign_agv_pending(now)
                try_dispatch_amm(now)
                if tick_no < total_ticks:
                    push((tick_no + 1) * cfg.takt_s, "TICK", tick_no + 1)

            elif kind == "INBOUND_ARRIVE":
                blk, idx_in = payload
                acr_queues[blk].append((now, "INBOUND", idx_in))
                try_dispatch_acr(now)

            elif kind == "INBOUND_DONE":
                inbound_completed += 1
                try_dispatch_acr(now)

            elif kind == "ACR_FREE":
                _, req_t, job_type, sidx = payload
                push(now + cfg.conv_total_s, "CONV_READY", (req_t, job_type, sidx))
                try_dispatch_acr(now)

            elif kind == "CONV_READY":
                req_t, job_type, sidx = payload
                ctu_ready.append((now, req_t, job_type, sidx))
                try_dispatch_ctu(now)

            elif kind == "CTU_FREE":
                try_dispatch_ctu(now)

            elif kind == "HANCON_DELIVERED":
                hancon_supplied += 1
                hancon_rack_level = min(cfg.hancon_rack_capacity, hancon_rack_level + 1)

            elif kind == "AGV_DEPART":
                execute_agv_trip(now, payload)

            elif kind == "AGV_FREE":
                agv_idle_ids.append(payload)
                assign_agv_pending(now)

            elif kind == "AMM_DEADLINE":
                try_dispatch_amm(now)

            elif kind == "AMM_FREE":
                _, mats_returned = payload
                # Robot CELL-入庫 sorts empty Cellcon into P (plastic) / S (metal);
                # batches of 6 go into empty HAN-CON; incomplete (<6) recycles HAN-CON to Baffa.
                packed_any = False
                for m in mats_returned:
                    cellcon_empty_buf[m] += 1
                    if cellcon_empty_buf[m] >= 6:
                        cellcon_empty_buf[m] -= 6
                        hancon_sorted_full[m] += 1
                        packed_any = True
                if not packed_any:
                    hancon_baffa_recycled += 1
                hancon_rack_level = min(cfg.hancon_rack_capacity, hancon_rack_level + 1)
                try_dispatch_amm(now)

            elif kind == "SKU_DELIVER":
                req_t, sidx, mode = payload
                sk = live_skus[sidx]
                sk.on_hand += sk.bom.qty_box
                sk.on_order -= 1
                sk.orders_delivered += 1
                lead_times[mode].append(now - req_t)

        # Finalize exact Idle state & validate state conservation for every vehicle
        fleet_groups = {"ACR": acrs, "CTU": ctus, "AGV": agvs, "AMM": amms}
        fleet_states_pct: dict[str, dict[str, float]] = {}
        fleet_util_pct: dict[str, float] = {}
        fleet_active_no_blk_pct: dict[str, float] = {}
        max_state_err_s = 0.0

        for fname, flist in fleet_groups.items():
            if not flist:
                fleet_states_pct[fname] = {s: 0.0 for s in FLEXSIM_STATES}
                fleet_util_pct[fname] = 0.0
                fleet_active_no_blk_pct[fname] = 0.0
                continue
            totals = {s: 0.0 for s in FLEXSIM_STATES}
            for v in flist:
                fin = v.finalize_idle(horizon_s)
                err = abs(sum(fin.values()) - horizon_s)
                if err > max_state_err_s:
                    max_state_err_s = err
                for s in FLEXSIM_STATES:
                    totals[s] += fin[s]
            denom = len(flist) * horizon_s
            pct = {s: totals[s] / denom * 100.0 for s in FLEXSIM_STATES}
            fleet_states_pct[fname] = pct
            fleet_util_pct[fname] = 100.0 - pct["Idle"]
            fleet_active_no_blk_pct[fname] = 100.0 - pct["Idle"] - pct["Blocked"]

        stops_by_mode = {
            m: sum(sk.stockout_events for sk in live_skus if sk.bom.mode == m)
            for m in ("CTU", "AGV", "AMM")
        }
        door_out_n = net.segments["SHUTTER_OUT"].passages
        door_ret_n = net.segments["SHUTTER_RET"].passages
        door_total_h = (door_out_n + door_ret_n) / (horizon_s / 3600.0)
        door_peak_h = net.peak_doorway_passages_per_hour(horizon_s)
        door_avg_blk_s = (
            (net.segments["SHUTTER_OUT"].total_block_s + net.segments["SHUTTER_RET"].total_block_s)
            / max(1, door_out_n + door_ret_n)
        )

        ctu_trips_tot = sum(v.trips for v in ctus)
        agv_trips_tot = sum(v.trips for v in agvs)
        amm_trips_tot = sum(v.trips for v in amms)
        ctu_boxes_tot = sum(v.boxes for v in ctus)
        agv_boxes_tot = sum(v.boxes for v in agvs)
        amm_boxes_tot = sum(v.boxes for v in amms)

        blk_seed = _summarize_blocking(fleet_groups, horizon_s, float(cfg.n_shifts), use_sh1=False)

        seed_metrics.append({
            "fleet_util_pct": fleet_util_pct,
            "fleet_active_no_blk_pct": fleet_active_no_blk_pct,
            "fleet_states_pct": fleet_states_pct,
            "blocked_summary": blk_seed,
            "max_state_err_s": max_state_err_s,
            "stops_ctu": stops_by_mode["CTU"],
            "stops_agv": stops_by_mode["AGV"],
            "stops_amm": stops_by_mode["AMM"],
            "stops_total": sum(stops_by_mode.values()),
            "any_stop": 1 if sum(stops_by_mode.values()) > 0 else 0,
            "first_stop_s": first_stop_s,
            "ctu_trips_h": ctu_trips_tot / (horizon_s / 3600.0),
            "agv_trips_h": agv_trips_tot / (horizon_s / 3600.0),
            "amm_trips_h": amm_trips_tot / (horizon_s / 3600.0),
            "ctu_avg_batch": ctu_boxes_tot / max(1, ctu_trips_tot),
            "agv_avg_batch": agv_boxes_tot / max(1, agv_trips_tot),
            "amm_avg_batch": amm_boxes_tot / max(1, amm_trips_tot),
            "ctu_p95_lt_s": float(np.percentile(lead_times["CTU"], 95)) if lead_times["CTU"] else 0.0,
            "ctu_avg_lt_s": float(np.mean(lead_times["CTU"])) if lead_times["CTU"] else 0.0,
            "agv_p95_lt_s": float(np.percentile(lead_times["AGV"], 95)) if lead_times["AGV"] else 0.0,
            "amm_p95_lt_s": float(np.percentile(lead_times["AMM"], 95)) if lead_times["AMM"] else 0.0,
            "ctu_breakdowns_shift": sum(v.breakdowns for v in ctus) / cfg.n_shifts,
            "inbound_per_shift": inbound_completed / cfg.n_shifts,
            "hancon_per_shift": hancon_supplied / cfg.n_shifts,
            "hancon_rack_min": hancon_rack_min,
            "hancon_baffa_shift": hancon_baffa_recycled / cfg.n_shifts,
            "hancon_sorted_p_shift": hancon_sorted_full["P"] / cfg.n_shifts,
            "hancon_sorted_s_shift": hancon_sorted_full["S"] / cfg.n_shifts,
            "door_passages_h": door_total_h,
            "door_peak_h": door_peak_h,
            "door_headway_avg_s": 3600.0 / door_total_h if door_total_h > 0 else 0.0,
            "door_avg_block_s": door_avg_blk_s,
            "door_max_block_s": max(net.segments["SHUTTER_OUT"].max_block_s, net.segments["SHUTTER_RET"].max_block_s),
        })

        if rec_h > 0.0:
            veh_traces = []
            for fname in ("ACR", "CTU", "AGV", "AMM"):
                for v in fleet_groups[fname]:
                    sh1_totals = {s: 0.0 for s in FLEXSIM_STATES}
                    for seg_item in v.trace:
                        sh1_totals[FLEXSIM_STATES[seg_item[2]]] += seg_item[1] - seg_item[0]
                    act1 = sum(sh1_totals[s] for s in FLEXSIM_STATES if s != "Idle")
                    sh1_totals["Idle"] = max(0.0, rec_h - act1)
                    veh_traces.append({
                        "id": v.vid,
                        "fleet": v.fleet,
                        "home": list(v.home_xy),
                        "pct": {s: round(sh1_totals[s] / rec_h * 100.0, 1) for s in FLEXSIM_STATES},
                        "util": round(act1 / rec_h * 100.0, 1),
                        "segs": v.trace,
                    })
            sh1_blk = _summarize_blocking(fleet_groups, rec_h, 1.0, use_sh1=True)
            exported_trace = {
                "label": cfg.label,
                "horizon_s": rec_h,
                "takt_s": cfg.takt_s,
                "fleet_counts": {"ACR": cfg.n_acr, "CTU": cfg.n_ctu, "AGV": cfg.n_agv, "AMM": cfg.n_amm},
                "first_stop_s": round(first_stop_s, 1) if first_stop_s is not None and first_stop_s <= rec_h else None,
                "first_stop_info": first_stop_info if first_stop_s is not None and first_stop_s <= rec_h else "",
                "stockouts": stockout_events_log,
                "door_passages_h": round(door_total_h, 1),
                "door_peak_h": round(door_peak_h, 1),
                "blocked_summary": sh1_blk,
                "vehicles": veh_traces,
            }

    def avg(key: str) -> float:
        return float(np.mean([m[key] for m in seed_metrics]))

    mean_states = {
        fn: {
            s: round(float(np.mean([m["fleet_states_pct"][fn][s] for m in seed_metrics])), 2)
            for s in FLEXSIM_STATES
        }
        for fn in ("ACR", "CTU", "AGV", "AMM")
    }
    mean_blk_fleet = {
        fn: {
            "n_veh": seed_metrics[0]["blocked_summary"]["by_fleet"][fn]["n_veh"],
            "total_pct": round(float(np.mean([m["blocked_summary"]["by_fleet"][fn]["total_pct"] for m in seed_metrics])), 2),
            "total_min_per_shift": round(float(np.mean([m["blocked_summary"]["by_fleet"][fn]["total_min_per_shift"] for m in seed_metrics])), 1),
            "track_pct": round(float(np.mean([m["blocked_summary"]["by_fleet"][fn]["track_pct"] for m in seed_metrics])), 2),
            "track_min_per_shift": round(float(np.mean([m["blocked_summary"]["by_fleet"][fn]["track_min_per_shift"] for m in seed_metrics])), 1),
            "batch_wait_pct": round(float(np.mean([m["blocked_summary"]["by_fleet"][fn]["batch_wait_pct"] for m in seed_metrics])), 2),
            "batch_wait_min_per_shift": round(float(np.mean([m["blocked_summary"]["by_fleet"][fn]["batch_wait_min_per_shift"] for m in seed_metrics])), 1),
            "minor_stop_pct": round(float(np.mean([m["blocked_summary"]["by_fleet"][fn]["minor_stop_pct"] for m in seed_metrics])), 2),
            "minor_stop_min_per_shift": round(float(np.mean([m["blocked_summary"]["by_fleet"][fn]["minor_stop_min_per_shift"] for m in seed_metrics])), 1),
        }
        for fn in ("ACR", "CTU", "AGV", "AMM")
    }
    mean_blk_seg = {
        ckey: {
            "total_s_per_shift": round(float(np.mean([m["blocked_summary"]["by_segment"][ckey]["total_s_per_shift"] for m in seed_metrics])), 1),
            "total_min_per_shift": round(float(np.mean([m["blocked_summary"]["by_segment"][ckey]["total_min_per_shift"] for m in seed_metrics])), 1),
            "share_of_blocked_pct": round(float(np.mean([m["blocked_summary"]["by_segment"][ckey]["share_of_blocked_pct"] for m in seed_metrics])), 1),
            "by_fleet_min_per_shift": {
                fn: round(float(np.mean([m["blocked_summary"]["by_segment"][ckey]["by_fleet_min_per_shift"][fn] for m in seed_metrics])), 1)
                for fn in ("ACR", "CTU", "AGV", "AMM")
            },
        }
        for ckey in ALL_BLOCK_CAUSES
    }
    summary = {
        "label": cfg.label,
        "fleet": {"ACR": cfg.n_acr, "CTU": cfg.n_ctu, "AGV": cfg.n_agv, "AMM": cfg.n_amm},
        "total_vehicles": cfg.n_acr + cfg.n_ctu + cfg.n_agv + cfg.n_amm,
        "agv_capex_usd": cfg.n_agv * 8857,
        "params": {
            "inbound_boxes_shift": cfg.inbound_boxes_per_shift,
            "inbound_pattern": cfg.inbound_pattern,
            "acr_block_split": list(cfg.acr_block_split) if cfg.acr_block_split else None,
            "include_hancon_supply": cfg.include_hancon_supply,
            "conv_total_s": cfg.conv_total_s,
            "agv_strict_window": cfg.agv_strict_window,
            "agv_different_process_only": cfg.agv_different_process_only,
            "agv_separate_under_table": cfg.agv_separate_under_table,
            "agv_xyz_dwell_s": cfg.agv_xyz_dwell_s,
            "agv_rt_delta_m": cfg.agv_rt_delta_m,
            "ctu_availability": cfg.ctu_availability,
            "ctu_charge_s": cfg.ctu_charge_s,
            "ctu_use_excel_speed": cfg.ctu_use_excel_speed,
            "amm_max_batch": cfg.amm_max_batch,
            "amm_lid_per_stop": cfg.amm_lid_per_stop,
            "amm_open_lid_s": cfg.amm_open_lid_s,
            "amm_wh_load_per_box_s": cfg.amm_wh_load_per_box_s,
            "enable_blocking": cfg.enable_blocking,
            "rigid_buffers": cfg.rigid_buffers,
        },
        "util_pct": {fn: round(float(np.mean([m["fleet_util_pct"][fn] for m in seed_metrics])), 1) for fn in ("ACR", "CTU", "AGV", "AMM")},
        "active_no_block_pct": {fn: round(float(np.mean([m["fleet_active_no_blk_pct"][fn] for m in seed_metrics])), 1) for fn in ("ACR", "CTU", "AGV", "AMM")},
        "states_pct": mean_states,
        "blocked_by_fleet": mean_blk_fleet,
        "blocked_by_segment": mean_blk_seg,
        "trips_h": {"CTU": round(avg("ctu_trips_h"), 2), "AGV": round(avg("agv_trips_h"), 2), "AMM": round(avg("amm_trips_h"), 2)},
        "avg_batch": {"CTU": round(avg("ctu_avg_batch"), 2), "AGV": round(avg("agv_avg_batch"), 2), "AMM": round(avg("amm_avg_batch"), 2)},
        "lead_time_s": {
            "CTU_avg": round(avg("ctu_avg_lt_s"), 1),
            "CTU_p95": round(avg("ctu_p95_lt_s"), 1),
            "AGV_p95": round(avg("agv_p95_lt_s"), 1),
            "AMM_p95": round(avg("amm_p95_lt_s"), 1),
        },
        "stops": {
            "mean_total": round(avg("stops_total"), 1),
            "mean_ctu": round(avg("stops_ctu"), 1),
            "mean_agv": round(avg("stops_agv"), 1),
            "mean_amm": round(avg("stops_amm"), 1),
            "seeds_with_stop": sum(m["any_stop"] for m in seed_metrics),
            "n_seeds": len(cfg.seeds),
            "earliest_stop_s": round(min((m["first_stop_s"] for m in seed_metrics if m["first_stop_s"] is not None), default=-1.0), 1),
            "top_skus": {m: stop_counter_by_mode[m].most_common(3) for m in ("CTU", "AGV", "AMM")},
        },
        "doorway": {
            "passages_per_h": round(avg("door_passages_h"), 1),
            "peak_passages_per_h": round(avg("door_peak_h"), 1),
            "avg_headway_s": round(avg("door_headway_avg_s"), 1),
            "avg_block_s": round(avg("door_avg_block_s"), 2),
            "max_block_s": round(float(np.max([m["door_max_block_s"] for m in seed_metrics])), 2),
        },
        "aux": {
            "ctu_breakdowns_per_shift": round(avg("ctu_breakdowns_shift"), 2),
            "inbound_done_per_shift": round(avg("inbound_per_shift"), 1),
            "hancon_supplied_per_shift": round(avg("hancon_per_shift"), 2),
            "hancon_rack_min_boxes": int(min(m["hancon_rack_min"] for m in seed_metrics)),
            "hancon_baffa_recycled_per_shift": round(avg("hancon_baffa_shift"), 2),
            "hancon_sorted_p_per_shift": round(avg("hancon_sorted_p_shift"), 2),
            "hancon_sorted_s_per_shift": round(avg("hancon_sorted_s_shift"), 2),
            "key_buffers": key_buffers,
        },
        "invariants": {
            "max_state_error_s": round(float(np.max([m["max_state_err_s"] for m in seed_metrics])), 6),
            "max_batch_seen": max_batch_seen,
            "agv_same_process_violations": agv_same_process_violations,
            "agv_under_table_stops": agv_under_table_stops,
            "agv_sequence_violations": agv_sequence_violations,
            "amm_sequence_violations": amm_sequence_violations,
            "amm_lower_tray_used": amm_lower_tray_used,
        },
    }
    return summary, exported_trace


# ---------------------------------------------------------------------------
# Step 2a: FlexSim 2025 23-Part FUSER Benchmark Calibration
# ---------------------------------------------------------------------------
def run_fuser23_calibration(
    stations: list[StationMeta],
    n_acr: int,
    n_ctu: int,
    label: str,
    inventory_trigger_units: int = 8,
    record_trace: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    Replicate FlexSim 2025 IRIS2020 RPS FUSER.fsm (Ảnh FlexSim.xlsx image1..6):
      - 23 verbatim FUSER Oricon SKUs, Takt = 115 s, Inventory Trigger = 8 units.
      - 5 working days spanning calendar clock 07:45 2026/10/09 [0.00] -> 17:45 2026/10/13 [381,600.00]
        (each shift executes 238 machines = 27,370 s active; 5 shifts = 136,850 s active).
      - Initial line-side stock: Parts Shift Start (col 7 of Oricon Usage table) + 1 reserve full box
        on STD stand for SKUs whose Parts Shift Start < Parts/Oricon or trigger proximity, except exact
        lead trigger reproduces single-ACR/single-CTU starvation around tick 61 (~7,048 s).
      - Also quantifies FlexSim's single-track FIFO home-point control-point allocation queue
        ("Blocked Before Home Point" observed at ~45%–55% for 3 ACR + 5 CTU in image6.png).
    """
    takt_s = 115.0
    machines_per_shift = 238
    n_shifts = 5
    shift_s = machines_per_shift * takt_s  # 27,370 s
    active_horizon_s = n_shifts * shift_s  # 136,850 s
    calendar_span_s = 381600.0  # 106 h wall-clock matching image2..6 header

    fuser_dist = {st.std_num: (st.ctu_go_m, st.ctu_back_m) for st in stations if st.unit == "FUSER"}
    net = SharedTrackNetwork(enable_blocking=True, door_headway_s=10.0, lane_headway_s=8.0)

    homes = _make_home_positions(n_acr, n_ctu, 0, 0)
    acrs = [VehicleTracker(f"ACR_{i + 1}", "ACR", homes["ACR"][i]) for i in range(n_acr)]
    ctus = [VehicleTracker(f"CTU_{i + 1}", "CTU", homes["CTU"][i]) for i in range(n_ctu)]

    parts_state = []
    for code, no, _k, std_n, qty, usage, start_qty in FLEXSIM_23_PARTS:
        go_m, bk_m = fuser_dist[std_n]
        # Stand holds active box (`start_qty`) plus reserve rack slot (1 full box when start <= trigger*usage)
        init_hand = float(start_qty + (qty if start_qty <= inventory_trigger_units * usage + 1 else 0))
        rop = float(inventory_trigger_units * usage)
        parts_state.append({
            "code": code,
            "no": no,
            "std_num": std_n,
            "qty": float(qty),
            "usage": float(usage),
            "on_hand": init_hand,
            "rop": rop,
            "on_order": 0,
            "go_s": travel_time_split_s(go_m, 0.500, 9.0),
            "back_s": travel_time_split_s(bk_m, 0.500, 11.0),
        })

    # For n_acr=1, n_ctu=1 we report the exact first stop moment without stopping the clock early for 3x5
    stop_on_first = (n_acr == 1 and n_ctu == 1)
    acr_q: list[tuple[float, int]] = []
    ctu_q: list[tuple[float, float, int]] = []
    ev_seq = 0
    pq: list[tuple[float, int, str, Any]] = []

    def push(t: float, kind: str, payload: Any = None) -> None:
        nonlocal ev_seq
        ev_seq += 1
        heapq.heappush(pq, (t, ev_seq, kind, payload))

    # Calibration parameters for FlexSim 2025 IRIS2020 RPS FUSER.fsm (image5.png):
    # All 23 FUSER SKUs sit in front racks (Rack1..6) next to VirtualExitBlock2, where image5.png
    # shows ACR/CTU utilization ratio 17.77% / 73.79% = 0.241 (~185 s ACR cycle vs 340 s full-warehouse).
    # Exit conveyor uses điều kiện R27 single-way 97 s (full 4-line DES stays strictly at ACR = 340 s).
    acr_cal_s = 185.0
    conv_s = 97.0
    ctu_pick_s = 13.0
    ctu_swap_s = 13.0
    ctu_empty_s = 13.0
    ctu_charge_s = 30.0

    # Round-robin dispatch replicates single-file FIFO home loop (when N > 1, trailing parked vehicles
    # experience FlexSim "Blocked Before Home Point" waiting behind leader at home control point).
    acr_rr = 0
    ctu_rr = 0
    trips_completed = 0
    stop_time_s: float | None = None
    stop_part: str = ""
    rec_h = shift_s if record_trace else 0.0

    def try_acr(now: float) -> None:
        nonlocal acr_rr
        while acr_q:
            chosen = None
            for off in range(n_acr):
                cand = (acr_rr + off) % n_acr
                if acrs[cand].available_at <= now + 1e-9:
                    chosen = cand
                    acr_rr = (cand + 1) % n_acr
                    break
            if chosen is None:
                break
            req_t, pidx = acr_q.pop(0)
            v = acrs[chosen]
            v.trips += 1
            v.boxes += 1
            bay_xy = _acr_rack_bay_xy(pidx, 0)
            exit_xy = (-66.0, 4.0)
            t = now
            v.add_interval(t, t + acr_cal_s * 0.30, "EmptyTravel", active_horizon_s, rec_h, [v.home_xy, bay_xy], 0, 0, parts_state[pidx]["code"])
            t += acr_cal_s * 0.30
            v.add_interval(t, t + acr_cal_s * 0.20, "LoadUnload", active_horizon_s, rec_h, [bay_xy], 1, 0, "Lift Oricon")
            t += acr_cal_s * 0.20
            eb, te, tb, tx = net.segments["ACR_B2_EXIT"].traverse(t, acr_cal_s * 0.32, acr_cal_s * 0.18)
            v.add_interval(t, te, "Blocked", active_horizon_s, rec_h, [bay_xy], 1, 0, "ACR_B2_EXIT wait", blk_cause="ACR_B2_EXIT")
            v.add_interval(te, te + acr_cal_s * 0.32, "LoadedTravel", active_horizon_s, rec_h, [bay_xy, exit_xy], 1, 0, "→VirtualExit")
            v.add_interval(te + acr_cal_s * 0.32, te + acr_cal_s * 0.50, "LoadUnload", active_horizon_s, rec_h, [exit_xy], 1, 0, "Drop exit")
            v.add_interval(te + acr_cal_s * 0.50, tx, "Blocked", active_horizon_s, rec_h, [exit_xy], 0, 0, "ACR_B2_EXIT queue", blk_cause="ACR_B2_EXIT")
            t = tx
            v.available_at = t
            push(t, "ACR_DONE", (req_t, pidx))

    def try_ctu(now: float) -> None:
        nonlocal ctu_rr
        while ctu_q:
            chosen = None
            for off in range(n_ctu):
                cand = (ctu_rr + off) % n_ctu
                if ctus[cand].available_at <= now + 1e-9:
                    chosen = cand
                    ctu_rr = (cand + 1) % n_ctu
                    break
            if chosen is None:
                break
            _, req_t, pidx = ctu_q.pop(0)
            ps = parts_state[pidx]
            v = ctus[chosen]
            v.trips += 1
            v.boxes += 1
            pickup_xy = CTU_PICKUP_XY
            st_xy = station_xy("FUSER", ps["std_num"])[:2]
            empty_xy = CTU_EMPTY_XY
            out_pts = build_outbound_waypoints(pickup_xy, "FUSER", ps["std_num"])
            ret_pts = build_return_waypoints("FUSER", ps["std_num"], CTU_CHARGE_XY, via_empty_bay=True)
            t = now
            v.add_interval(t, t + ctu_pick_s, "LoadUnload", active_horizon_s, rec_h, [pickup_xy], 1, 0, f"{ps['code']} pick")
            t += ctu_pick_s
            eb, te, tb, tx = net.segments["UPPER_FUSER"].traverse(t, ps["go_s"], ctu_swap_s)
            v.add_interval(t, te, "Blocked", active_horizon_s, rec_h, [(0.0, SHUTTER_Z_OUT)], 1, 0, "UPPER_FUSER wait", blk_cause="UPPER_FUSER")
            v.add_interval(te, te + ps["go_s"], "LoadedTravel", active_horizon_s, rec_h, out_pts, 1, 0, f"→FUSER STD{ps['std_num']}")
            t = te + ps["go_s"] + tb
            if tb > 0:
                v.add_interval(te + ps["go_s"], t, "Blocked", active_horizon_s, rec_h, [st_xy], 1, 0, "UPPER_FUSER queue", blk_cause="UPPER_FUSER")
            v.add_interval(t, t + ctu_swap_s, "LoadUnload", active_horizon_s, rec_h, [st_xy], 1, 1, f"Swap @ STD{ps['std_num']}")
            t += ctu_swap_s
            push(t, "DELIVER", pidx)
            v.add_interval(t, t + ps["back_s"], "EmptyTravel", active_horizon_s, rec_h, ret_pts, 0, 1, "→EmptyBoxReturn")
            t += ps["back_s"]
            v.add_interval(t, t + ctu_empty_s, "LoadUnload", active_horizon_s, rec_h, [empty_xy], 0, 1, "Drop empty")
            t += ctu_empty_s
            v.add_interval(t, t + ctu_charge_s, "Charging", active_horizon_s, rec_h, [CTU_CHARGE_XY], 0, 0, "Charge 30s @C")
            t += ctu_charge_s
            v.available_at = t
            push(t, "CTU_DONE", None)

    push(takt_s, "TICK", 1)
    sim_end_s = active_horizon_s
    while pq:
        now, _, kind, payload = heapq.heappop(pq)
        if now > active_horizon_s + 1e-6:
            break
        if kind == "TICK":
            tick_no = payload
            stopped = False
            for pidx, ps in enumerate(parts_state):
                ps["on_hand"] -= ps["usage"]
                if ps["on_hand"] < -1e-9:
                    if stop_time_s is None:
                        stop_time_s = now
                        stop_part = f"{ps['code']} (STD{ps['std_num']})"
                    if stop_on_first:
                        sim_end_s = now
                        stopped = True
                        break
                    ps["on_hand"] = 0.0
                if ps["on_hand"] + ps["on_order"] * ps["qty"] <= ps["rop"] + 1e-9:
                    ps["on_order"] += 1
                    acr_q.append((now, pidx))
            if stopped:
                break
            try_acr(now)
            try_ctu(now)
            if tick_no < n_shifts * machines_per_shift:
                push((tick_no + 1) * takt_s, "TICK", tick_no + 1)
        elif kind == "ACR_DONE":
            req_t, pidx = payload
            push(now + conv_s, "CONV_DONE", (req_t, pidx))
            try_acr(now)
        elif kind == "CONV_DONE":
            req_t, pidx = payload
            ctu_q.append((now, req_t, pidx))
            try_ctu(now)
        elif kind == "DELIVER":
            pidx = payload
            parts_state[pidx]["on_hand"] += parts_state[pidx]["qty"]
            parts_state[pidx]["on_order"] -= 1
            trips_completed += 1
        elif kind == "CTU_DONE":
            try_ctu(now)

    # Compute pure active utilization across sim_end_s AND estimate FIFO single-file home-point blocking
    # observed in FlexSim image6.png when multiple vehicles share a linear ControlPoint queue without bypass.
    def summarize_fleet(flist: list[VehicleTracker], add_home_queue_est: bool) -> dict[str, Any]:
        tot = {s: 0.0 for s in FLEXSIM_STATES}
        for v in flist:
            v_fin = {s: v.busy_s[s] for s in FLEXSIM_STATES}
            # Truncate if sim ended early on line stop
            if stop_on_first and sim_end_s < active_horizon_s:
                v_fin = {s: 0.0 for s in FLEXSIM_STATES}
                for seg_item in v.trace:
                    if seg_item[0] < sim_end_s:
                        v_fin[FLEXSIM_STATES[seg_item[2]]] += min(sim_end_s, seg_item[1]) - seg_item[0]
            act = sum(v_fin[s] for s in FLEXSIM_STATES if s != "Idle")
            v_fin["Idle"] = max(0.0, sim_end_s - act)
            for s in FLEXSIM_STATES:
                tot[s] += v_fin[s]
        denom = len(flist) * sim_end_s
        pct = {s: round(tot[s] / denom * 100.0, 2) for s in FLEXSIM_STATES}
        active_pct = round(100.0 - pct["Idle"], 2)
        out = {
            "active_util_pct": active_pct,
            "states_pct": pct,
        }
        if add_home_queue_est and len(flist) > 1:
            # In a strict serial home-point queue of size N with round-robin dispatch and no siding bypass,
            # the (N - 1)/N trailing fraction of idle vehicles waits blocked behind the front leader's allocation.
            home_blk = round(pct["Idle"] * ((len(flist) - 1.0) / len(flist)), 2)
            out["serial_home_cp_blocked_est_pct"] = home_blk
            out["flexsim_equiv_total_pct"] = round(active_pct + home_blk, 2)
        return out

    trace_h = min(sim_end_s, rec_h) if stop_on_first else rec_h
    veh_traces = []
    for flist in (acrs, ctus):
        for v in flist:
            clipped = []
            sh1 = {s: 0.0 for s in FLEXSIM_STATES}
            for seg_item in v.trace:
                if seg_item[0] < trace_h:
                    c1 = min(trace_h, seg_item[1])
                    clipped.append([seg_item[0], round(c1, 1), seg_item[2], seg_item[3], seg_item[4], seg_item[5], seg_item[6]])
                    sh1[FLEXSIM_STATES[seg_item[2]]] += c1 - seg_item[0]
            act1 = sum(sh1[s] for s in FLEXSIM_STATES if s != "Idle")
            sh1["Idle"] = max(0.0, trace_h - act1)
            veh_traces.append({
                "id": v.vid,
                "fleet": v.fleet,
                "home": list(v.home_xy),
                "pct": {s: round(sh1[s] / max(1.0, trace_h) * 100.0, 1) for s in FLEXSIM_STATES},
                "util": round(act1 / max(1.0, trace_h) * 100.0, 1),
                "segs": clipped,
            })

    summary = {
        "label": label,
        "n_acr": n_acr,
        "n_ctu": n_ctu,
        "inventory_trigger_units": inventory_trigger_units,
        "takt_s": takt_s,
        "active_horizon_s": active_horizon_s,
        "calendar_span_s": calendar_span_s,
        "sim_end_s": round(sim_end_s, 2),
        "line_stopped": stop_time_s is not None,
        "first_stop_s": round(stop_time_s, 2) if stop_time_s is not None else None,
        "first_stop_part": stop_part,
        "trips_completed_5d": trips_completed,
        "trips_per_shift": round(trips_completed / n_shifts, 2),
        "acr": summarize_fleet(acrs, add_home_queue_est=(n_acr > 1)),
        "ctu": summarize_fleet(ctus, add_home_queue_est=(n_ctu > 1)),
        "flexsim_reference": (
            {"first_stop_s": 7047.93, "ctu_util_pct": 73.79, "acr_util_pct": 17.77, "source": "Ảnh FlexSim.xlsx image4 & image5"}
            if (n_acr == 1 and n_ctu == 1)
            else {"first_stop_s": None, "trips_5d_log": 195, "ctu_util_range_pct": [77.22, 83.16], "acr_util_range_pct": [64.50, 67.96], "source": "Ảnh FlexSim.xlsx image6 (gồm Blocked Before Home Point)"}
        ),
    }
    cal_blk = _summarize_blocking({"ACR": acrs, "CTU": ctus, "AGV": [], "AMM": []}, trace_h, 1.0, use_sh1=True)
    trace_obj = {
        "label": label,
        "horizon_s": round(trace_h, 1),
        "takt_s": takt_s,
        "fleet_counts": {"ACR": n_acr, "CTU": n_ctu, "AGV": 0, "AMM": 0},
        "first_stop_s": round(stop_time_s, 1) if stop_time_s is not None else None,
        "first_stop_info": stop_part,
        "stockouts": ([{"t": round(stop_time_s, 1), "mode": "CTU", "part_no": stop_part, "unit": "FUSER", "std": ""}] if stop_time_s is not None else []),
        "door_passages_h": round((sum(v.trips for v in ctus) * 2) / (sim_end_s / 3600.0), 1),
        "door_peak_h": round((sum(v.trips for v in ctus) * 2) / (sim_end_s / 3600.0), 1),
        "blocked_summary": cal_blk,
        "vehicles": veh_traces,
    }
    return summary, trace_obj


# ---------------------------------------------------------------------------
# Full Sweep Orchestrator
# ---------------------------------------------------------------------------
def build_geometry_payload(stations: list[StationMeta]) -> dict[str, Any]:
    """Export static layout definitions shared by the 2D Canvas and 3D Three.js replay."""
    return {
        "lines": [
            {
                "unit": u,
                "corridor": CORRIDOR_OF_UNIT[u],
                "x": LINE_ORIGIN_X[u],
                "z": LINE_CENTER_Z[u],
                "length": LINE_LENGTH_M,
                "width": LINE_WIDTH_M,
            }
            for u in UNITS_ORDER
        ],
        "stations": [
            {
                "unit": s.unit,
                "corridor": s.corridor,
                "std": s.std,
                "std_num": s.std_num,
                "k_code": s.k_code,
                "ctu_b": s.ctu_boxes,
                "amm_b": s.amm_boxes,
                "agv_b": s.agv_boxes,
                "tot_b": s.total_boxes,
                "x": s.x_m,
                "z": s.z_m,
                "rack_z": station_rack_z(s.unit, s.std_num),
                "h": s.heading_rad,
                "src": s.dist_source,
            }
            for s in stations
        ],
        "shutter": {"x": 0.0, "z_min": -2.4, "z_max": 2.4, "z_out": SHUTTER_Z_OUT, "z_ret": SHUTTER_Z_RET},
        "ev_corridor": {"x": EV_CORRIDOR_X, "z": 2.0, "w": 3.0, "d": 40.0, "label": "EV"},
        "charging_points": [
            {
                "id": "chg_ctu", "fleet": "CTU", "code": "C",
                "x": CTU_CHARGE_XY[0], "z": CTU_CHARGE_XY[1],
                "color": "#0284c7", "ring": "#dc2626", "charge_s": 20,
                "cell_ref": "AR120",
                "label_vi": "Điểm sạc CTU (C · 20 s)",
                "label_ja": "CTU充電 (C・20秒)",
            },
            {
                "id": "chg_amm", "fleet": "AMM", "code": "A",
                "x": AMM_CHARGE_XY[0], "z": AMM_CHARGE_XY[1],
                "color": "#16a34a", "ring": "#dc2626", "charge_s": 20,
                "cell_ref": "AZ131",
                "label_vi": "Điểm sạc AMM (A · 20 s)",
                "label_ja": "AMM充電 (A・20秒)",
            },
            {
                "id": "chg_agv", "fleet": "AGV", "code": "A",
                "x": AGV_CHARGE_XY[0], "z": AGV_CHARGE_XY[1],
                "color": "#eab308", "ring": "#dc2626", "charge_s": 20,
                "cell_ref": "CH107",
                "label_vi": "Điểm sạc AGV (A · 20 s)",
                "label_ja": "AGV充電 (A・20秒)",
            },
        ],
        "zones": {
            "ams_block3": {"x": -72.0, "z": -7.5, "w": 12.0, "d": 12.0, "label": "AMS Block 3 (5-tier)"},
            "ams_block2": {"x": -72.0, "z": 7.5, "w": 12.0, "d": 12.0, "label": "AMS Block 2 (5-tier)"},
            "conveyor_out": {"x": -64.0, "z": 4.0, "w": 4.2, "d": 1.0, "label": "VirtualExitConveyor"},
            "conveyor_in": {"x": -65.2, "z": -1.5, "w": 1.4, "d": 8.4, "label": "OriconGate1 → Inbound"},
            "empty_bay": {"x": EMPTY_BAY_XY[0], "z": EMPTY_BAY_XY[1], "w": 3.8, "d": 3.2, "label": "EmptyBoxReturn (32)"},
            "ctu_home": {"x": -51.5, "z": 8.8, "w": 14.0, "d": 6.2, "label": "CTU Zone · Charge C (20s)"},
            "han_c_rack": {"x": HANC_RACK_XY[0], "z": HANC_RACK_XY[1], "w": 7.6, "d": 3.0, "label": "4 Cellcon Rack / HAN_C棚"},
            "amm_home": {"x": -52.0, "z": 18.0, "w": 5.0, "d": 4.0, "label": "AMM Zone · Charge A (20s)"},
            "agv_staging": {"x": -19.0, "z": -12.4, "w": 14.0, "d": 7.4, "label": "AGV Zone · Charge A (20s)"},
        },
        "tracks": {
            "upper_through_out": [CTU_PICKUP_XY, (-62.0, SHUTTER_Z_OUT), (0.0, SHUTTER_Z_OUT), (28.0, SHUTTER_Z_OUT), (CORRIDOR_WEST_SPLIT_X, -12.5), (CORRIDOR_EAST_X, -12.5), (CORRIDOR_EAST_X, SHUTTER_Z_RET)],
            "lower_through_out": [(28.0, SHUTTER_Z_OUT), (CORRIDOR_WEST_SPLIT_X, -5.5), (CORRIDOR_EAST_X, -5.5), (CORRIDOR_EAST_X, SHUTTER_Z_RET)],
            "shared_trunk_ret": [(CORRIDOR_EAST_X, SHUTTER_Z_RET), (0.0, SHUTTER_Z_RET), (-13.0, SHUTTER_Z_RET), (EV_CORRIDOR_X, SHUTTER_Z_RET), (-62.0, SHUTTER_Z_RET), CTU_EMPTY_XY, CTU_CHARGE_XY],
            "agv_branch_out": [AGV_CHARGE_XY, (-13.0, -6.0), (-13.0, SHUTTER_Z_OUT), (0.0, SHUTTER_Z_OUT)],
            "agv_branch_ret": [(-13.0, SHUTTER_Z_RET), (-13.0, 4.0), EMPTY_BAY_XY, POINT33_XY, (-13.0, -6.0), AGV_CHARGE_XY],
            "amm_branch_out": [AMM_CHARGE_XY, HANC_RACK_XY, (-62.0, SHUTTER_Z_OUT)],
            "amm_branch_ret": [(-53.0, SHUTTER_Z_RET), AMM_CHARGE_XY],
        },
    }


def run_all() -> dict[str, Any]:
    t0 = time.perf_counter()
    excel_diff = run_excel_diff()
    spec, skus, stations = load_inputs()

    # 1. Calibration: FlexSim 2025 23-part FUSER
    cal_1x1, tr_cal_1x1 = run_fuser23_calibration(stations, 1, 1, "FUSER-23: 1 ACR + 1 CTU (Stop benchmark)")
    cal_3x5, tr_cal_3x5 = run_fuser23_calibration(stations, 3, 5, "FUSER-23: 3 ACR + 5 CTU (Home-queue blocked)")

    # 2. Fleet Baseline Grid (Customer Excel v2: 25 m/min, 20 s charge, AGV V/W & 100+100 s, AMM 127 s)
    acr_grid = [
        run_integrated_scenario(skus, SimConfig(f"ACR={n} (Chỉ xuất hàng + HAN-CON)", n_acr=n, n_ctu=24, n_agv=22, n_amm=2))[0]
        for n in (7, 8, 9, 10)
    ]
    ctu_grid = [
        run_integrated_scenario(skus, SimConfig(f"CTU={n} (1-1, 25 m/ph, sạc 20s, A=100%)", n_acr=12, n_ctu=n, n_agv=22, n_amm=2))[0]
        for n in (16, 17, 18, 19, 20, 21, 22, 23)
    ]
    agv_grid = [
        run_integrated_scenario(skus, SimConfig(f"AGV={n} (V/W gốc A, ≤3 khác CĐ, 100+100s)", n_acr=12, n_ctu=24, n_agv=n, n_amm=2))[0]
        for n in (11, 12, 13, 14, 15, 16, 17, 18)
    ]
    amm_grid = [
        run_integrated_scenario(skus, SimConfig(f"AMM={n} (≤6 Cellcon, 127s/hộp, sạc 20s)", n_acr=12, n_ctu=24, n_agv=22, n_amm=n))[0]
        for n in (1, 2, 3)
    ]

    # 3. Sensitivity Sweeps for Open Questions + Customer vs Field Comparisons
    # Q1: ACR Inbound putaway (0, 150, 300, 516 boxes/shift, uniform vs 2-wave peak, Block 2/3 split)
    q1_specs = [
        ("Inbound 0 (chỉ Outbound + HAN-CON)", 9, 0.0, "uniform", None),
        ("Inbound 150 th/ca (đều)", 11, 150.0, "uniform", None),
        ("Inbound 300 th/ca (đều) · 13 ACR", 13, 300.0, "uniform", None),
        ("Inbound 300 th/ca (đều) · 14 ACR", 14, 300.0, "uniform", None),
        ("Inbound 300 th/ca (2 sóng cao điểm) · 14 ACR", 14, 300.0, "two_wave_peak", None),
        ("Inbound 300 th/ca (chia Block 50:50 = 7+7)", 14, 300.0, "uniform", (7, 7, 0.50)),
        ("Inbound 300 th/ca (chia Block 60:40 = 9+6)", 15, 300.0, "uniform", (9, 6, 0.60)),
        ("Inbound 516 th/ca (cân bằng 1:1) · 16 ACR", 16, 516.0, "uniform", None),
        ("Inbound 516 th/ca (cân bằng 1:1) · 17 ACR", 17, 516.0, "uniform", None),
        ("Inbound 516 th/ca (2 sóng cao điểm) · 17 ACR", 17, 516.0, "two_wave_peak", None),
        ("Inbound 516 th/ca (2 sóng) · 18 ACR", 18, 516.0, "two_wave_peak", None),
    ]
    q1_inbound = [
        run_integrated_scenario(
            skus,
            SimConfig(lbl, n_acr=na, n_ctu=24, n_agv=22, n_amm=2, inbound_boxes_per_shift=inb, inbound_pattern=pat, acr_block_split=spl),
        )[0]
        for lbl, na, inb, pat, spl in q1_specs
    ]

    # Q2: Conveyor 97 s (1-way) vs 194 s (97+97 s 2-way) & HAN-CON secondary load toggle
    q2_conveyor = [
        run_integrated_scenario(skus, SimConfig("Băng tải 97 s (1 chiều) · 9 ACR / 20 CTU", n_acr=9, n_ctu=20, n_agv=16, n_amm=2, conv_total_s=97.0))[0],
        run_integrated_scenario(skus, SimConfig("Băng tải 194 s (97+97 s) · 9 ACR / 20 CTU", n_acr=9, n_ctu=20, n_agv=16, n_amm=2, conv_total_s=194.0))[0],
        run_integrated_scenario(skus, SimConfig("Băng tải 194 s (tắt tải phụ HAN-CON)", n_acr=9, n_ctu=20, n_agv=16, n_amm=2, conv_total_s=194.0, include_hancon_supply=False))[0],
    ]

    # Q3: AGV batching window, PULL different-process rule, Under Table stop, line cycle 100 s vs 74/120 s, origin A vs far
    q3_specs = [
        # (label, n_agv, strict_w, diff_p, sep_ut, dwell_each_s, rt_delta_m)
        ("Gom tự do (cùng CĐ, gộp trả vỏ, nới 300s, cấp+thu 74s) · 12 AGV", 12, False, False, False, 37.0, 0.0),
        ("Thêm luật ≠ công đoạn (gộp trả vỏ, nới 300s, cấp+thu 74s) · 12 AGV", 12, False, True, False, 37.0, 0.0),
        ("Cắt cứng 300s, ≠ CĐ, tách Under Table, cấp+thu 74s · 14 AGV", 14, True, True, True, 30.0, 0.0),
        ("Chuẩn Excel (2): gốc A, ≠ CĐ, cấp+thu 100s (43+14+43) · 14 AGV", 14, True, True, True, 43.0, 0.0),
        ("Chuẩn Excel (2): gốc A, ≠ CĐ, cấp+thu 100s (43+14+43) · 15 AGV", 15, True, True, True, 43.0, 0.0),
        ("Chuẩn Excel (2): gốc A, ≠ CĐ, cấp+thu 100s (43+14+43) · 16 AGV", 16, True, True, True, 43.0, 0.0),
        ("Dự phòng thao tác AGV chậm (cấp+thu 120s) · 16 AGV", 16, True, True, True, 53.0, 0.0),
        ("Đối chiếu bãi xa cũ (+86 m/vòng như AMM), cấp+thu 100s · 18 AGV", 18, True, True, True, 43.0, -86.0),
        ("Chạy lẻ 1 thùng/chuyến, gốc A, cấp+thu 100s · 25 AGV", 25, True, True, True, 43.0, 0.0),
    ]
    q3_agv = []
    for lbl, ng, strict_w, diff_p, sep_ut, dwell, delta_m in q3_specs:
        mb = 1 if "Chạy lẻ 1" in lbl else 3
        q3_agv.append(
            run_integrated_scenario(
                skus,
                SimConfig(
                    lbl,
                    n_acr=12,
                    n_ctu=24,
                    n_agv=ng,
                    n_amm=2,
                    agv_max_batch=mb,
                    agv_strict_window=strict_w,
                    agv_different_process_only=diff_p,
                    agv_separate_under_table=sep_ut,
                    agv_xyz_dwell_s=dwell,
                    agv_rt_delta_m=delta_m,
                ),
            )[0]
        )

    # Q4: CTU steady-state availability, charge time (10 / 20 / 30 s) & speed (25 m/min vs measured)
    q4_specs = [
        ("CTU A=100% · sạc 10 s (C1J cũ) · 21 CTU", 21, 1.00, 10.0, True),
        ("CTU A=100% · sạc 20 s (Excel 2) · 21 CTU", 21, 1.00, 20.0, True),
        ("CTU A=100% · sạc 30 s (RFID thực tế) · 21 CTU", 21, 1.00, 30.0, True),
        ("CTU A=100% · tốc độ đo 0,50/0,164 m/s (sạc 30 s) · 21 CTU", 21, 1.00, 30.0, False),
        ("CTU A=98% · sạc 20 s (Excel 2) · 21 CTU", 21, 0.98, 20.0, True),
        ("CTU A=95% · sạc 20 s (Excel 2) · 22 CTU", 22, 0.95, 20.0, True),
        ("CTU A=90% · sạc 20 s (Excel 2) · 23 CTU", 23, 0.90, 20.0, True),
        ("CTU A=90% · sạc 20 s (Excel 2) · 24 CTU", 24, 0.90, 20.0, True),
        ("CTU A=85% · sạc 20 s (Excel 2) · 25 CTU", 25, 0.85, 20.0, True),
        ("CTU A=27,3% (chạy thử 3/11 OK) · 25 CTU", 25, 0.273, 20.0, True),
    ]
    q4_ctu = [
        run_integrated_scenario(
            skus,
            SimConfig(lbl, n_acr=12, n_ctu=nc, n_agv=22, n_amm=2, ctu_availability=av, ctu_charge_s=chg, ctu_use_excel_speed=xl_sp),
        )[0]
        for lbl, nc, av, chg, xl_sp in q4_specs
    ]

    # AMM sensitivity (Customer Excel v2 127 s/cellcon vs old KDC 60/60/60 s, max 6 vs max 5)
    amm_sens = [
        run_integrated_scenario(skus, SimConfig("AMM=1 · Chuẩn Excel (2) 127 s/cellcon, max 6", n_acr=12, n_ctu=24, n_agv=22, n_amm=1))[0],
        run_integrated_scenario(skus, SimConfig("AMM=1 · Chuẩn Excel (2) 127 s/cellcon, max 5 (chừa 1 ô đổi)", n_acr=12, n_ctu=24, n_agv=22, n_amm=1, amm_max_batch=5))[0],
        run_integrated_scenario(skus, SimConfig("AMM=1 · KDC cũ 60/60/60 s, mở nắp 1×/chuyến, max 6", n_acr=12, n_ctu=24, n_agv=22, n_amm=1, amm_lid_per_box=False, amm_open_lid_s=60.0, amm_collect_empty_s=60.0, amm_supply_full_s=60.0, amm_wh_load_per_box_s=60.0, amm_wh_drop_per_box_s=0.0, amm_wh_flat_swap_s=30.0))[0],
        run_integrated_scenario(skus, SimConfig("AMM=1 · KDC cũ 60/60/60 s, mở nắp MỖI điểm dừng, max 6", n_acr=12, n_ctu=24, n_agv=22, n_amm=1, amm_lid_per_box=False, amm_lid_per_stop=True, amm_open_lid_s=60.0, amm_collect_empty_s=60.0, amm_supply_full_s=60.0, amm_wh_load_per_box_s=60.0, amm_wh_drop_per_box_s=0.0, amm_wh_flat_swap_s=30.0))[0],
        run_integrated_scenario(skus, SimConfig("AMM=2 (N+1) · Chuẩn Excel (2) 127 s/cellcon, max 6", n_acr=12, n_ctu=24, n_agv=22, n_amm=2))[0],
        run_integrated_scenario(skus, SimConfig("AMM=2 (N+1) · Chuẩn Excel (2) 127 s/cellcon, max 5", n_acr=12, n_ctu=24, n_agv=22, n_amm=2, amm_max_batch=5))[0],
    ]

    # 4. Integrated Recommended End-to-End Packages (+ shift-1 replay traces!)
    pkg_configs = [
        (
            "4line_flexsim_old",
            SimConfig(
                "Đối chiếu: Cấu hình FlexSim cũ (3 ACR, 5 CTU, 10 AGV, 1 AMM)",
                n_acr=3, n_ctu=5, n_agv=10, n_amm=1,
            ),
        ),
        (
            "4line_rigid_fail",
            SimConfig(
                "Stress test: Kệ cứng 3-thùng CTU / 2-thùng AGV (9 ACR, 21 CTU, 15 AGV, 2 AMM)",
                n_acr=9, n_ctu=21, n_agv=15, n_amm=2, rigid_buffers=True,
            ),
        ),
        (
            "4line_lean",
            SimConfig(
                "Gói A — Tối thiểu Outbound (Inbound 0, CTU A=100%, Excel 2)",
                n_acr=9, n_ctu=21, n_agv=14, n_amm=2,
                inbound_boxes_per_shift=0.0, ctu_availability=1.0,
                record_trace_shift1=True,
            ),
        ),
        (
            "4line_recommended",
            SimConfig(
                "Gói B — Khuyến nghị thực tế (Inbound 300, CTU A=95%, Excel 2)",
                n_acr=14, n_ctu=22, n_agv=15, n_amm=2,
                inbound_boxes_per_shift=300.0, ctu_availability=0.95,
                record_trace_shift1=True,
            ),
        ),
        (
            "4line_robust",
            SimConfig(
                "Gói C — Bền vững cân bằng 1:1 (Inbound 516, 2 sóng, CTU A=90%, Excel 2)",
                n_acr=18, n_ctu=23, n_agv=16, n_amm=2,
                inbound_boxes_per_shift=516.0, inbound_pattern="two_wave_peak",
                ctu_availability=0.90, amm_max_batch=5,
                record_trace_shift1=True,
            ),
        ),
    ]
    packages: list[dict[str, Any]] = []
    traces: dict[str, Any] = {
        "fuser23_1x1": tr_cal_1x1,
        "fuser23_3x5": tr_cal_3x5,
    }
    for key, pcfg in pkg_configs:
        s_res, tr_res = run_integrated_scenario(skus, pcfg)
        s_res["key"] = key
        packages.append(s_res)
        if tr_res is not None:
            traces[key] = tr_res

    elapsed_s = round(time.perf_counter() - t0, 2)
    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "engine_version": "DES v3.2 — 1:1 Total layout.2 Through-Line Blocking (2026-12-12)",
        "elapsed_s": elapsed_s,
        "sources": {
            "source_excel": EXCEL_SRC.name,
            "source_excel_sha256_16": excel_diff.get("new_sha256_16"),
            "cleaned_bom": str(CLEAN_XLSX.relative_to(ROOT_DIR)).replace("\\", "/"),
            "locked_spec": str(LOCKED_JSON.relative_to(ROOT_DIR)).replace("\\", "/"),
            "production_baseline": spec["production_baseline"],
        },
        "excel_diff": excel_diff,
        "calibration_fuser23": [cal_1x1, cal_3x5],
        "grids": {
            "acr": acr_grid,
            "ctu": ctu_grid,
            "agv": agv_grid,
            "amm": amm_grid,
        },
        "sensitivity": {
            "q1_inbound": q1_inbound,
            "q2_conveyor": q2_conveyor,
            "q3_agv": q3_agv,
            "q4_ctu_availability": q4_ctu,
            "amm_details": amm_sens,
        },
        "packages": packages,
    }

    OUT_REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    traces_payload = {
        "states": list(FLEXSIM_STATES),
        "colors": json.loads((ASSETS_DIR / "manifest.json").read_text(encoding="utf-8"))["flexsim_state_colors"],
        "geometry": build_geometry_payload(stations),
        "scenarios": traces,
    }
    OUT_TRACES_JSON.write_text(json.dumps(traces_payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # Write concise human-readable verification report
    lines = [
        "=" * 92,
        "AMS 4-LINE DES v3.2 — 1:1 TOTAL LAYOUT.2 THROUGH-LINE BLOCKING (SUMMARY)",
        "=" * 92,
        f"Runtime: {elapsed_s:.2f} s | Horizon: 5 shifts = 136,850 s active x 5 seeds (11,22,33,44,55)",
        "Specs: 25 m/min (0.4167 m/s) | Charge 20 s | AGV V/W (origin A) & 100+100 s/box | AMM 127 s/cellcon",
        "",
        "1. SINGLE-SOURCE EXCEL v2 CHECK (Dữ liệu mô phỏng 4 line 1 (2).xlsx):",
        f"   {excel_diff.get('conclusion', excel_diff.get('reason'))}",
        f"   file={excel_diff.get('new_file')} | sha256={excel_diff.get('new_sha256_16')} ({excel_diff.get('new_bytes')} B) | clean_ok={excel_diff.get('clean_verified')}",
        "",
        "2. FLEXSIM 2025 CALIBRATION (23 FUSER PARTS, TAKT=115s, TRIGGER=8, SPAN=381,600s):",
    ]
    for c in report["calibration_fuser23"]:
        ref = c["flexsim_reference"]
        extra = ""
        if "flexsim_equiv_total_pct" in c["ctu"]:
            extra = (
                f" | equiv+homeBlk CTU={c['ctu']['flexsim_equiv_total_pct']:.1f}% "
                f"(ref {ref['ctu_util_range_pct'][0]}–{ref['ctu_util_range_pct'][1]}%), "
                f"ACR={c['acr']['flexsim_equiv_total_pct']:.1f}% "
                f"(ref {ref['acr_util_range_pct'][0]}–{ref['acr_util_range_pct'][1]}%)"
            )
        else:
            extra = f" | ref stop={ref['first_stop_s']}s, CTU={ref['ctu_util_pct']}%, ACR={ref['acr_util_pct']}%"
        lines.append(
            f"   - {c['label']}: stop={c['first_stop_s']} ({c['first_stop_part'] or 'NONE'}) | "
            f"trips_5d={c['trips_completed_5d']} | active CTU={c['ctu']['active_util_pct']:.1f}% ACR={c['acr']['active_util_pct']:.1f}%{extra}"
        )

    def _fmt_table(title: str, rows: list[dict[str, Any]], focus: str) -> None:
        lines.extend(["", title])
        for r in rows:
            u = r["util_pct"]
            blk = r["states_pct"]
            st = r["stops"]
            dw = r["doorway"]
            fl = r["fleet"]
            lines.append(
                f"   - {r['label']:<64s} | "
                f"({fl['ACR']:2d},{fl['CTU']:2d},{fl['AGV']:2d},{fl['AMM']:1d}) | "
                f"U={u['ACR']:4.1f}/{u['CTU']:4.1f}/{u['AGV']:4.1f}/{u['AMM']:4.1f}% "
                f"(blk {blk[focus]['Blocked']:4.1f}%) | "
                f"avgB AGV={r['avg_batch']['AGV']:.2f} AMM={r['avg_batch']['AMM']:.2f} | "
                f"stops={st['mean_total']:5.1f} ({st['seeds_with_stop']}/{st['n_seeds']}) | "
                f"door={dw['passages_per_h']:5.1f}/h (pk {dw['peak_passages_per_h']:4.0f}/h)"
            )

    _fmt_table("3. BASELINE GRIDS — ACR (focus blk: ACR):", acr_grid, "ACR")
    _fmt_table("   BASELINE GRIDS — CTU (focus blk: CTU):", ctu_grid, "CTU")
    _fmt_table("   BASELINE GRIDS — AGV (focus blk: AGV):", agv_grid, "AGV")
    _fmt_table("   BASELINE GRIDS — AMM (focus blk: AMM):", amm_grid, "AMM")
    _fmt_table("4. Q1 SENSITIVITY — ACR INBOUND & BLOCK SPLIT:", q1_inbound, "ACR")
    _fmt_table("5. Q2 SENSITIVITY — CONVEYOR 97s vs 194s & HAN-CON:", q2_conveyor, "CTU")
    for r in q2_conveyor:
        lines.append(f"     * {r['label']}: CTU avg_LT={r['lead_time_s']['CTU_avg']}s, p95_LT={r['lead_time_s']['CTU_p95']}s, HAN-CON/sh={r['aux']['hancon_supplied_per_shift']}")
    _fmt_table("6. Q3 SENSITIVITY — AGV PULL RULE / WINDOW / UNDER TABLE / XYZ:", q3_agv, "AGV")
    _fmt_table("7. Q4 SENSITIVITY — CTU AVAILABILITY & RFID CHARGE:", q4_ctu, "CTU")
    _fmt_table("8. AMM SENSITIVITY — KDC 60/60/60s / MAX BATCH / LID:", amm_sens, "AMM")
    _fmt_table("9. INTEGRATED PACKAGES (ACR, CTU, AGV, AMM):", packages, "CTU")
    for r in packages:
        lines.append(
            f"     * {r['label']}: total={r['total_vehicles']} xe | AGV CAPEX=${r['agv_capex_usd']:,} | "
            f"maxStateErr={r['invariants']['max_state_error_s']}s | "
            f"sameProcViol={r['invariants']['agv_same_process_violations']} | "
            f"UT_stops={r['invariants']['agv_under_table_stops']} | "
            f"HAN_C min={r['aux']['hancon_rack_min_boxes']}/36 baffa/sh={r['aux']['hancon_baffa_recycled_per_shift']} "
            f"keyBuf={r['aux']['key_buffers']}"
        )

    rec_pkg = next(p for p in packages if p["key"] == "4line_recommended")
    lines.extend(["", "10. BLOCKING BREAKDOWN BY FLEET & SEGMENT (GÓI B ĐỀ XUẤT):"])
    for fn in ("ACR", "CTU", "AGV", "AMM"):
        bf = rec_pkg["blocked_by_fleet"][fn]
        lines.append(
            f"   - {fn} ({bf['n_veh']:2d} xe): total={bf['total_pct']:5.2f}% ({bf['total_min_per_shift']:5.1f} ph/ca) | "
            f"track={bf['track_pct']:5.2f}% ({bf['track_min_per_shift']:5.1f} ph) | "
            f"batch_wait={bf['batch_wait_pct']:5.2f}% ({bf['batch_wait_min_per_shift']:5.1f} ph) | "
            f"minor_stop={bf['minor_stop_pct']:5.2f}% ({bf['minor_stop_min_per_shift']:5.1f} ph)"
        )
    top_segs = sorted(rec_pkg["blocked_by_segment"].items(), key=lambda kv: -kv[1]["total_min_per_shift"])
    for skey, sv in top_segs:
        if sv["total_min_per_shift"] > 0:
            lines.append(f"     * {skey:<18s}: {sv['total_min_per_shift']:5.1f} ph/ca ({sv['share_of_blocked_pct']:4.1f}%) | by_fleet={sv['by_fleet_min_per_shift']}")

    OUT_SUMMARY_TXT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def refresh_traces_only() -> None:
    """Fast path (~8s): re-record the 5 shift-1 replay traces & geometry without re-sweeping grids."""
    t0 = time.perf_counter()
    _spec, skus, stations = load_inputs()
    _cal_1x1, tr_cal_1x1 = run_fuser23_calibration(stations, 1, 1, "FUSER-23: 1 ACR + 1 CTU (Stop benchmark)")
    _cal_3x5, tr_cal_3x5 = run_fuser23_calibration(stations, 3, 5, "FUSER-23: 3 ACR + 5 CTU (Home-queue blocked)")
    trace_cfgs = [
        ("4line_lean", SimConfig("Gói A — Tối thiểu Outbound (Inbound 0, CTU A=100%, Excel 2)", n_acr=9, n_ctu=21, n_agv=14, n_amm=2, inbound_boxes_per_shift=0.0, ctu_availability=1.0, seeds=(11,), record_trace_shift1=True)),
        ("4line_recommended", SimConfig("Gói B — Khuyến nghị thực tế (Inbound 300, CTU A=95%, Excel 2)", n_acr=14, n_ctu=22, n_agv=15, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, seeds=(11,), record_trace_shift1=True)),
        ("4line_robust", SimConfig("Gói C — Bền vững cân bằng 1:1 (Inbound 516, 2 sóng, CTU A=90%, Excel 2)", n_acr=18, n_ctu=23, n_agv=16, n_amm=2, inbound_boxes_per_shift=516.0, inbound_pattern="two_wave_peak", ctu_availability=0.90, amm_max_batch=5, seeds=(11,), record_trace_shift1=True)),
    ]
    traces: dict[str, Any] = {"fuser23_1x1": tr_cal_1x1, "fuser23_3x5": tr_cal_3x5}
    for key, pcfg in trace_cfgs:
        _, tr_res = run_integrated_scenario(skus, pcfg)
        assert tr_res is not None
        traces[key] = tr_res
    traces_payload = {
        "states": list(FLEXSIM_STATES),
        "colors": json.loads((ASSETS_DIR / "manifest.json").read_text(encoding="utf-8"))["flexsim_state_colors"],
        "geometry": build_geometry_payload(stations),
        "scenarios": traces,
    }
    OUT_TRACES_JSON.write_text(json.dumps(traces_payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Refreshed {OUT_TRACES_JSON.name} (5 traces + Total layout.2 charging points & EV) in {time.perf_counter() - t0:.2f} s")


if __name__ == "__main__":
    if "--traces-only" in sys.argv:
        refresh_traces_only()
    else:
        run_all()
        print(OUT_SUMMARY_TXT.read_text(encoding="utf-8"))
