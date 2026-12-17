"""
Phase 2 Discrete-Event Simulation (DES v4.0 — 2.0 m FlexSim ControlPoint Network) for 4-Line AMS Layout.

Reads directly from (READ-ONLY — never modified):
  - Dữ liệu mô phỏng 4 line 1 (2).xlsx     (canonical customer specification, 2026-12-11 17:19)
  - phan-tich/cleaned_bom_4lines.xlsx      (488 cleaned SKUs + 80 station matrix from Excel v2)
  - phan-tich/tham-so-nghiep-vu-chot.json  (customer baseline + PTHTCT field reference)

Implements:
  1. Single-source Excel v2 integrity verification (SHA-256, 0 errors, 0 external links, 488 SKUs).
  2. True FlexSim-style ControlPoint spatial block network (~2.0 m cells, capacity = 1 vehicle/cell):
     - Zero vehicle overlap and zero overtaking across 100% of shared warehouse & workshop lanes.
     - Vehicles hold their current cell continuously while moving, waiting (Blocked), dwelling at STD
       (CTU 13 s swap, AGV 100 s/box supply + Under Table collect, AMM 82 s/box lid+collect+supply),
       dropping empty Oricon at point 32 (CTU 13 s only), charging (20 s), or recovering CTU minor stops.
     - Guarded intersections (XING_33, XING_AMM, WS_SPLIT) with keep-clear & return-drain priority
       guaranteeing 100% deadlock-freedom.
     - Off-track home parking bays separated from the shared track so idle vehicles never block lanes.
  3. True 1:1 Total layout.2 & PTHTCT warehouse geometry:
     - Vertical North-South AMS Block 3 & Block 2 (8 rack rows -> 4 vertical ACR aisles per block)
     - 2 parallel vertical main AMS conveyors + horizontal feeders + EV elevator corridor
     - Conventional East-West non-Oricon racks, 4 Cellcon Rack / HAN_C棚 (96 boxes), 3 charging points
       (Blue C = CTU, Green A = AMM, Yellow A = AGV), and point 32 CTU EmptyBoxReturn.
  4. Exact customer operational specs (Dữ liệu mô phỏng 4 line 1 (2).xlsx):
     - Speed: 25 m/min (0.4167 m/s = 2.4 s/m); Charge: 20 s/loop (Data!R)
     - ACR : strict 1-to-1, 340 s cycle, shares pool with Inbound putaway (+ HAN-CON supply)
     - CTU : strict 1-to-1, 13 s pick @ 1 + 13 s swap @ STD + 13 s empty drop @ 32 + 20 s charge @ C
     - AGV : 3-tier vertical rack, max 3 boxes strictly for different (unit, process_k) stops,
             100 s/box WH pick inside 300 s window, 100 s/box line supply+empty return (43+14+43 s),
             passes point 32 without stopping -> turns North at 33 to yellow A (20 s charge)
     - AMM : Atlas Slim + DOBOT CR5, upper tray only (<= 6 Cellcon), 127 s/cellcon total
             (35 s WH load + 12 s lid + 35 s collect + 35 s supply + 10 s WH drop), 20 s charge @ A
  5. FlexSim 2025 23-part FUSER benchmark calibration & multi-core 5-seed x 5-shift sweeps.

Outputs (written inside mo-phong-des/):
  - des_report.json   (full structured source check, calibration, sweeps, recommendations)
  - des_traces.json   (1-shift 27,370 s zero-overlap replay traces + 1:1 2D/3D warehouse/line geometry)
  - des_summary.txt   (concise deterministic text summary for verification)
"""

from __future__ import annotations

from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
import gzip
import hashlib
import heapq
import json
import math
import os
import random
import sys
import time
import warnings
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import openpyxl

warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")

_ROOT_STR = str(Path(__file__).resolve().parent.parent)
if _ROOT_STR not in sys.path:
    sys.path.insert(0, _ROOT_STR)

import project_paths as pp  # noqa: E402

DES_DIR = pp.DES_DIR
ROOT_DIR = pp.ROOT_DIR
PHAN_TICH_DIR = pp.PHAN_TICH_DIR
ASSETS_DIR = pp.ASSETS_DIR

CLEAN_XLSX = pp.CLEAN_XLSX
LOCKED_JSON = pp.LOCKED_JSON
EXCEL_SRC = pp.EXCEL_SRC

OUT_REPORT_JSON = pp.DES_REPORT_JSON
OUT_TRACES_JSON = pp.DES_TRACES_JSON
OUT_TRACES_GZ = pp.DES_TRACES_GZ
OUT_SUMMARY_TXT = pp.DES_SUMMARY_TXT

MODE_IDX = {"CTU": 0, "AGV": 1, "AMM": 2}
TRACE_ENCODING_DELTA = "delta_cs_cm_v1"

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
STATE_TO_IDX: dict[str, int] = {s: i for i, s in enumerate(FLEXSIM_STATES)}
LINE_CAUSE_SET: frozenset[str] = frozenset({"UPPER_FUSER", "UPPER_CONVEYING", "LOWER_DLP", "LOWER_IMAGE"})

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

# Warehouse spatial landmarks — exact 1:1 Total layout.2 & PTHTCT coordinates
EV_CORRIDOR_X = -34.5          # Yellow vertical EV aisle (col 70..73, X = -36..-33 m)
# Exact 8 continuous North-South double-sided rack columns per AMS Block (4+4 around wide 2-lane center aisle):
#   100% matching Total layout.2: Rack 0..3 West group, wide center gap (L4 & L5), Rack 4..7 East group
AMS_RACK_XS: tuple[float, ...] = (-90.35, -87.50, -84.65, -81.80, -77.50, -74.65, -71.80, -68.95)
AMS_RACK_W = 1.60              # Double-sided 5-tier rack width (2 back-to-back bays + spine)
# Exact 10 vertical 1-way NORTH (↑) ACR rack lanes matching Total layout.2 1-for-1 (ZERO extra Exp_W or Exp_N lines!):
#   L0 (-91.60) West of Rack 0 .. L3 (-83.23) | wide center gap: L4 (-80.55) & L5 (-78.75) | L6..L8 | L9 (-67.70) East of Rack 7
AMS_LANE_XS: tuple[float, ...] = (-91.60, -88.93, -86.08, -83.23, -80.55, -78.75, -76.08, -73.23, -70.38, -67.70)
AMS_AISLE_XS = AMS_LANE_XS     # Back-compat alias
AMS_EXP_N_X = AMS_LANE_XS[4]   # Wide-gap strictly 1-way NORTH transit lane L4 (-80.55, left-hand East face only, never turns around)
AMS_EXP_S_X = AMS_EXP_N_X      # Back-compat alias
AMS_EXP_W_X = AMS_LANE_XS[9]   # Far-East strictly 1-way NORTH outer lane L9 (-67.70, Rack 8 East face only, never turns around)
AMS_HOME_X = AMS_LANE_XS[9]    # Back-compat alias
AMS_EAST_HWY_X = -65.80        # 1-way SOUTH Conveyor-side outer lane snug along West Conveyor (Charger -> VirtualExit -> VirtualEnter -> South)
# 11 exact 2.05 m Z-grid levels per Block (idx 0 = North Perim, idx 1..9 = Rack Bays, idx 10 = South Perim)
# Gap between B3 South (-0.95) and B2 North (+0.95) = 1.90 m (>= 1.75 m ControlPoint clearance)
AMS_Z_B3: tuple[float, ...] = (-21.45, -19.40, -17.35, -15.30, -13.25, -11.20, -9.15, -7.10, -5.05, -3.00, -0.95)
AMS_Z_B2: tuple[float, ...] = (0.95, 3.00, 5.05, 7.10, 9.15, 11.20, 13.25, 15.30, 17.35, 19.40, 21.45)
AMS_HOME_Z_B3 = -23.35         # Off-track ACR home apron Row 1 (1.90 m North of Block 3 North Perimeter)
AMS_HOME_Z_B2 = 23.35          # Off-track ACR home apron Row 1 (1.90 m South of Block 2 South Perimeter)
AMS_APRON_FEED_Z_B3 = -25.25   # 1-way EAST apron feeder lane for Block 3 Row 2 home bays
AMS_APRON_FEED_Z_B2 = 25.25    # 1-way WEST apron feeder lane for Block 2 Row 2 home bays
AMS_HOME_Z2_B3 = -27.15        # Off-track ACR home apron Row 2 (Block 3 North, inside -28.0 m floor)
AMS_HOME_Z2_B2 = 27.15         # Off-track ACR home apron Row 2 (Block 2 South, inside +28.0 m floor)
# 12 off-track ACR home bays per block strictly on East half (L4..E) so transit ONLY uses 1-way L4 & L9 (ZERO 3-pass conflicts):
#   Tuple format: (x_m, row_idx 0=Row1/1=Row2, col_idx 4..9=L4..L9 / 10=East Hwy E)
AMS_HOME_SLOTS: tuple[tuple[float, int, int], ...] = (
    (AMS_LANE_XS[9], 0, 9),
    (AMS_LANE_XS[8], 0, 8),
    (AMS_LANE_XS[7], 0, 7),
    (AMS_LANE_XS[6], 0, 6),
    (AMS_LANE_XS[5], 0, 5),
    (AMS_LANE_XS[9], 1, 9),
    (AMS_LANE_XS[8], 1, 8),
    (AMS_LANE_XS[7], 1, 7),
    (AMS_LANE_XS[6], 1, 6),
    (AMS_LANE_XS[5], 1, 5),
    (AMS_LANE_XS[4], 1, 4),
    (AMS_EAST_HWY_X, 1, 10),
)
AMS_HOME_BAY_XS: tuple[float, ...] = tuple(x for x, _, _ in AMS_HOME_SLOTS)
# Exact structural concrete pillar cutouts in Block 2 (Rack 3 & Rack 7 at Z=+10.30) + East conveyor pillar
AMS_PILLAR_COORDS: tuple[tuple[float, float], ...] = ((-81.80, 10.30), (-68.95, 10.30), (-58.30, 10.30))
# Exact West-side conveyor handover & on-line ACR charging Z indices (blk 0 = Block 2 South, blk 1 = Block 3 North)
AMS_PORT_Z_IDX: dict[int, dict[str, int]] = {
    0: {"chg": 0, "exit": 1, "enter": 7},   # Block 2: Charger @ Z=+0.95, VirtualExit @ Z=+3.00, VirtualEnter @ Z=+15.30
    1: {"chg": 1, "exit": 2, "enter": 7},   # Block 3: Charger @ Z=-19.40, VirtualExit @ Z=-17.35, VirtualEnter @ Z=-7.10
}
ACR_CHARGE_B3_XY = (-65.05, -19.40)  # On-line ACR Charger Block 3 (just North of VirtualExitBlock3 beside West Conveyor)
ACR_CHARGE_B2_XY = (-65.05, 1.05)    # On-line ACR Charger Block 2 (just North of VirtualExitBlock2 beside West Conveyor)
ACR_OPP_CHARGE_S = 20.0              # Periodic ACR opportunity charge dwell (20 s matching Excel v2, every 3rd trip inside 340 s cycle)
ACR_TURN_180_S = 6.0                 # Real KDTVN Atlas TR 180 spin-turn duration (6 s, at open aisle ends N_l / S_l per Atlas_Course_A02_02)
ACR_SPEED_M_S = 1.50           # Real HaiPick/KDTVN ACR travel speed (1.5 m/s loaded, 1.8 m/s empty)
ACR_PORT_DWELL_S = 20.0        # Conveyor spur roller handover dwell (s)


def acr_lane_for_face(rack_idx: int, face: int) -> int:
    """Map (rack_idx 0..7, face 0=East/left-of-aisle / 1=West/right-of-aisle) to exact Total layout.2 lane 0..9."""
    if face == 1:  # West face sits EAST (+X, RIGHT of aisle -> LEFT of robot when facing SOUTH after 180° turnaround)
        return rack_idx if rack_idx <= 3 else (rack_idx + 1)
    # East face sits WEST (-X, LEFT of aisle -> LEFT of robot directly when heading NORTH in 1 pass)
    return (rack_idx + 1) if rack_idx <= 3 else (rack_idx + 2)
CTU_PICKUP_XY = (-59.90, 4.0)  # Point 1 (green bar): AMS exit conveyor Oricon pickup (0.19 m clear East of Pt1 roller end -60.49)
CTU_EMPTY_XY = (-13.0, 4.0)    # Point 32 (空オリコン 引き取り口): CTU 13 s empty Oricon return on shared return track
CTU_CHARGE_XY = (-57.70, 7.2)  # Blue circle C (AR120): CTU charging point (20 s), orthogonal South of CTU_RET_POST
HANC_RACK_XY = (-58.35, 17.60)      # 1 x HAN_C棚 7.0 m empty-HAN-CON rack (PA 2: 8 tiers x 1 lane x 12 = 96 boxes, South of 4 Cellcon Racks)
HANC_LOAD_XY = (-53.70, 17.60)      # AMM empty-HAN-CON horizontal roller pickup at EAST lift portal of HAN_C棚 (600-1,000 mm height)
CELLCON_RACK_X = -58.95             # 4 parallel CELL-CON RACKs (2.90 x 0.52 x 2.60 m, 12 tiers x 2 lanes = 24 SKUs/rack, North of HAN_C棚)
CELLCON_RACK_ZS = (12.35, 13.45, 14.55, 15.65)
CELL_IN_ROBOT_XY = (-61.10, 14.00)  # Grey 6-axis CELL-入庫 robot on 3.60 m N-S linear rail between AMS East conveyor & 4 Cellcon Racks
CELLCON_PICK_XY = (-56.00, 14.50)   # AMM Cellcon picking stop directly East of the 4 parallel CELL-CON RACKs (1.50 m arm reach)
CELLCON_SORTER_XY = (-31.30, 2.35)  # Empty Cellcon P/S sorting station (空CELL-C分類位置 + Baffa): East of middle EV3 across yellow EV aisle, between Outbound (Z=-0.8) & AMM Return (Z=+4.5) per 11/18 Slide 2
AMM_CHARGE_XY = (-49.50, 17.60)     # Green circle A (AZ131): AMM charging point (20 s), aligned horizontally East of HAN_C棚 & HANC_LOAD
AGV_CHARGE_XY = (-19.0, -6.0)  # Yellow circle A (CH107): AGV charging point (20 s), North of main lane, right of EV
EMPTY_BAY_XY = (-16.5, 4.0)    # Green bay visual beside Point 32 (空オリコン 引き取り口)
POINT33_XY = (-13.0, 2.0)      # Point 33 junction: AGV turns North to yellow A; CTU/AMM continue West across EV

# Sequential 1-way FIFO depots (Entry Spine -> parallel FIFO bays -> Exit Spine; all cells >= 1.76 m clear)
# CTU Depot: 9 East->West lanes x 4 bays = 36 slots (clear of amm_home -47.40 by 1.85 m & yellow EV -36.0 by 0.75 m)
CTU_DEPOT_ROWS = 9
CTU_DEPOT_COLS = 4
CTU_DEPOT_EX_X = -45.55
CTU_DEPOT_BAY_XS: tuple[float, ...] = (-43.79, -42.03, -40.27, -38.51)  # col 0 = Front (West), col 3 = Back (East)
CTU_DEPOT_EN_X = -36.75
CTU_DEPOT_ZS: tuple[float, ...] = tuple(round(6.40 + r * 1.80, 2) for r in range(CTU_DEPOT_ROWS))
# AMS conveyor photo-sensor upstream of Point 1 pre-calls front CTU out of depot while Oricon rides the final conveyor segment
CTU_CONVEYOR_PRECALL_S = 55.0
# Safe in-depot maneuvering speed (20 m/min = 0.333 m/s) for 90-deg turns & precise bay docking inside CTU/AGV depots
DEPOT_STEP_S_PER_M = 3.0

# AGV Depot: 6 West->East lanes x 5 bays = 30 slots (Entry straight North from Yellow A -19.0; Exit straight South at -8.0)
AGV_DEPOT_ROWS = 6
AGV_DEPOT_COLS = 5
AGV_DEPOT_EN_X = -19.00
AGV_DEPOT_BAY_XS: tuple[float, ...] = (-9.83, -11.67, -13.50, -15.33, -17.17)  # col 0 = Front (East), col 4 = Back (West)
AGV_DEPOT_EX_X = -8.00
AGV_DEPOT_ZS: tuple[float, ...] = tuple(round(-8.00 - r * 1.90, 2) for r in range(AGV_DEPOT_ROWS))


def _ctu_init_slot(idx: int, _n_ctu: int) -> tuple[int, int]:
    """Pack initial CTU fleet front-lanes-first so each lane starts as a nose-to-tail FIFO queue."""
    return (idx // CTU_DEPOT_COLS) % CTU_DEPOT_ROWS, idx % CTU_DEPOT_COLS


def _agv_init_slot(idx: int, _n_agv: int) -> tuple[int, int]:
    """Distribute initial AGVs across all 6 front staging lanes so up to 6 AGVs can batch in parallel with FIFO queuing behind."""
    return idx % AGV_DEPOT_ROWS, (idx // AGV_DEPOT_ROWS) % AGV_DEPOT_COLS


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
    """Build single-lane directed orthogonal polyline from warehouse origin through shutter down central aisle to STD."""
    pts: list[tuple[float, float]] = [start_xy]
    if abs(start_xy[1] - SHUTTER_Z_OUT) > 0.2:
        pts.append((start_xy[0], SHUTTER_Z_OUT))
    # Shared outbound shutter doorway lane (X=0, Z=-0.8) -> orthogonal West turn -> central aisle West->East
    pts.extend([(0.0, SHUTTER_Z_OUT), (28.0, SHUTTER_Z_OUT)])
    sx, sz, _ = station_xy(unit, std_num)
    turn_x = 28.0 if CORRIDOR_OF_UNIT[unit] == "UPPER" else 30.5
    if turn_x != 28.0:
        pts.append((turn_x, SHUTTER_Z_OUT))
    pts.extend([(turn_x, sz), (sx, sz)])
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
        # Must finish East exit of corridor 1 -> return along South trunk -> re-enter corridor 2 orthogonally
        turn_x = 28.0 if c2 == "UPPER" else 30.5
        pts = [
            p1,
            (CORRIDOR_EAST_X, p1[1]),
            (CORRIDOR_EAST_X, SHUTTER_Z_RET),
            (28.0, SHUTTER_Z_RET),
            (28.0, SHUTTER_Z_OUT),
        ]
        if turn_x != 28.0:
            pts.append((turn_x, SHUTTER_Z_OUT))
        pts.extend([(turn_x, p2[1]), p2])
        return _dedup_pts(pts)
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
    all_data_rows = list(wb_v["Data"].iter_rows(values_only=True))
    hdr_norm = [" ".join(str(v or "").split()).lower() for v in all_data_rows[0]]

    def _col_idx(*preds: str) -> int:
        for ci, txt in enumerate(hdr_norm):
            if all(p in txt for p in preds):
                return ci
        raise ValueError(f"Missing column matching {preds!r} in Data headers")

    ci_ctu = _col_idx("ctu", "oricon")
    ci_amm = _col_idx("amm", "cellcon")
    ci_agv = _col_idx("agv", "oricon")
    ci_std = _col_idx("std棚")
    ci_chg = _col_idx("thời gian sạc")
    ci_agv_go = _col_idx("khoảng cách từ gốc agv", "đến std")
    ci_agv_bk = _col_idx("khoảng cách từ std", "về gốc agv")
    ci_amm_op = _col_idx("1 cellcon", "amm")

    data_rows = [r for r in all_data_rows[1:] if any(x is not None for x in r[:11])]
    ctu_n = sum(1 for r in data_rows if str(r[ci_ctu] or "").strip().lower() == "o")
    amm_n = sum(1 for r in data_rows if str(r[ci_amm] or "").strip().lower() == "o")
    agv_n = sum(1 for r in data_rows if str(r[ci_agv] or "").strip().lower() == "o")
    dual_n = sum(1 for r in data_rows if str(r[ci_ctu] or "").strip().lower() == "o" and str(r[ci_agv] or "").strip().lower() == "o")
    sdt19_n = sum(1 for r in data_rows if r[ci_std] and "SDT" in str(r[ci_std]).upper())
    agv_dist_n = sum(1 for r in data_rows if str(r[ci_agv] or "").strip().lower() == "o" and r[ci_agv_go] is not None and r[ci_agv_bk] is not None)
    amm_x_n = sum(1 for r in data_rows if str(r[ci_amm] or "").strip().lower() == "o" and r[ci_amm_op] == 127)
    r_20_n = sum(1 for r in data_rows if r[ci_chg] == 20)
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
            "đủ 488/488 quãng đường riêng (Q/T CTU từ gốc C, U/V AMM từ gốc A, W/X AGV từ gốc A, cột L Số lượng thùng trên line) và điều kiện A31–A33 (25 m/phút, sạc 20 s, AGV 100+100 s/thùng, AMM 127 s/cellcon)."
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
    ctu_cnt: int = 0
    amm_cnt: int = 0
    agv_cnt: int = 0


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

    sku_mode_cnts: dict[tuple[str, str], dict[str, int]] = {}
    for b in skus:
        d_cnt = sku_mode_cnts.setdefault((b.unit, b.std), {"CTU": 0, "AMM": 0, "AGV": 0})
        d_cnt[b.mode] += 1

    ws_st = wb["STD_80_Matrix"]
    stations: list[StationMeta] = []
    for r in range(5, 85):
        unit = str(ws_st.cell(r, 2).value).strip()
        corridor = str(ws_st.cell(r, 3).value).strip()
        k_code = str(ws_st.cell(r, 4).value).strip()
        std = str(ws_st.cell(r, 5).value).strip()
        std_num = int(std.replace("STD", ""))
        x_m, z_m, heading = station_xy(unit, std_num)
        mc = sku_mode_cnts.get((unit, std), {"CTU": 0, "AMM": 0, "AGV": 0})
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
            ctu_cnt=mc["CTU"],
            amm_cnt=mc["AMM"],
            agv_cnt=mc["AGV"],
        ))
    wb.close()
    assert len(skus) == 488, f"Expected 488 SKUs, got {len(skus)}"
    assert len(stations) == 80, f"Expected 80 stations, got {len(stations)}"
    return spec, skus, stations


# ---------------------------------------------------------------------------
# FlexSim-style 2.0 m ControlPoint Spatial Block Network (Zero Overlap / Zero Overtaking)
# ---------------------------------------------------------------------------
ALL_BLOCK_CAUSES = (
    "WH_OUT",
    "SHUTTER_OUT",
    "TRUNK_OUT",
    "UPPER_FUSER",
    "UPPER_CONVEYING",
    "LOWER_DLP",
    "LOWER_IMAGE",
    "TRUNK_RET",
    "SHUTTER_RET",
    "EMPTY_BAY",
    "WH_RET",
    "CTU_CHARGE_Q",
    "ACR_B2_EXIT",
    "ACR_B3_EXIT",
    "CONV_OUT_FULL",
    "AGV_BATCH_WAIT",
    "CTU_MINOR_STOP",
)

CORRIDOR_EAST_X = 82.0


class CPCell:
    """Single ~2.0 m ControlPoint spatial block cell (capacity = 1 vehicle)."""

    __slots__ = (
        "cid",
        "name",
        "x",
        "z",
        "cause",
        "is_crossing",
        "is_door_out",
        "is_door_ret",
        "occupant",
        "waiters",
        "passages",
        "total_block_s",
        "max_block_s",
        "passage_times",
    )

    def __init__(
        self,
        cid: int,
        name: str,
        x: float,
        z: float,
        cause: str,
        is_crossing: bool = False,
        is_door_out: bool = False,
        is_door_ret: bool = False,
    ) -> None:
        self.cid = cid
        self.name = name
        self.x = round(x, 2)
        self.z = round(z, 2)
        self.cause = cause
        self.is_crossing = is_crossing
        self.is_door_out = is_door_out
        self.is_door_ret = is_door_ret
        self.occupant: ActiveMover | None = None
        self.waiters: deque[ActiveMover] = deque()
        self.passages: int = 0
        self.total_block_s: float = 0.0
        self.max_block_s: float = 0.0
        self.passage_times: list[float] = []


class ActiveMover:
    """Tracks one vehicle traversing a sequence of ControlPoint cells on the shared track."""

    __slots__ = (
        "vid",
        "tracker",
        "steps",
        "step_idx",
        "dwell_idx",
        "curr_cell",
        "done_event",
        "blocked_since",
        "blocked_pos",
        "blocked_cause",
        "blocked_full",
        "blocked_empty",
        "waiting_on_cid",
        "is_return_priority",
        "keep_last_cell",
    )

    def __init__(
        self,
        tracker: VehicleTracker,
        steps: list[dict[str, Any]],
        done_event: tuple[str, Any],
        keep_last_cell: bool = False,
    ) -> None:
        self.vid = tracker.vid
        self.tracker = tracker
        self.steps = steps
        self.step_idx = -1
        self.dwell_idx = 0
        self.curr_cell: int | None = None
        self.done_event = done_event
        self.blocked_since: float | None = None
        self.blocked_pos: tuple[float, float] = tracker.home_xy
        self.blocked_cause: str = ""
        self.blocked_full: int = 0
        self.blocked_empty: int = 0
        self.waiting_on_cid: int | None = None
        self.is_return_priority: bool = False
        self.keep_last_cell: bool = keep_last_cell


class ControlPointNetwork:
    """Directed ~2.0 m ControlPoint network linking AMS warehouse, shutter doorway, and 4 U-lines.

    Guarantees:
      - Capacity = 1 vehicle per cell across 100% of shared warehouse & workshop routes.
      - Vehicles hold their current cell continuously during travel, blocking, docking/load/unload,
        empty drop @ 32, charging, and CTU minor breakdown recovery.
      - Guarded intersections (XING_33, XING_AMM, WS_SPLIT) enforce keep-clear & return-drain priority
        for 100% deadlock freedom.
    """

    def __init__(self, enable_blocking: bool = True) -> None:
        self.enable_blocking = enable_blocking
        self.cells: list[CPCell] = []
        self.cell_is_line: list[bool] = []
        self.by_name: dict[str, int] = {}
        self.station_cid: dict[tuple[str, int], int] = {}
        self.crossing_watchers: dict[int, list[int]] = {}
        self.active_movers: set[ActiveMover] = set()
        self.chains: dict[str, list[int]] = {}
        self._dist_cache: dict[tuple[int, int], float] = {}
        self._build_topology()

    def _add(
        self,
        name: str,
        x: float,
        z: float,
        cause: str,
        is_crossing: bool = False,
        is_door_out: bool = False,
        is_door_ret: bool = False,
    ) -> int:
        if name in self.by_name:
            return self.by_name[name]
        cid = len(self.cells)
        self.cells.append(CPCell(cid, name, x, z, cause, is_crossing, is_door_out, is_door_ret))
        self.cell_is_line.append(cause in LINE_CAUSE_SET)
        self.by_name[name] = cid
        return cid

    def _add_seq(self, prefix: str, pts: list[tuple[float, float]], cause: str) -> list[int]:
        out: list[int] = []
        for idx, (x, z) in enumerate(pts):
            out.append(self._add(f"{prefix}_{idx}", x, z, cause))
        return out

    def dist(self, c1: int, c2: int) -> float:
        key = (c1, c2)
        d = self._dist_cache.get(key)
        if d is not None:
            return d
        a = self.cells[c1]
        b = self.cells[c2]
        d = math.hypot(b.x - a.x, b.z - a.z)
        self._dist_cache[key] = d
        return d

    def _build_topology(self) -> None:
        # 1. Warehouse Outbound (CTU C -> 36 -> 1 -> 2 -> East, AMM 4 Cellcon Rack, AGV Yellow A)
        #    All East-of-Conveyor CTU/AMM cells stay strictly X >= -60.50 (>= 1.45 m East of East belt edge -61.95)
        #    and strictly straight NORTH through CTU_PT36 (-59.90, 6.2) -> PT1_PICKUP (-59.90, 4.0) -> CTU_OUT_0 (-59.90, 1.6)!
        ctu_pt36 = self._add("CTU_PT36", CTU_PICKUP_XY[0], 6.2, "CTU_CHARGE_Q")
        pt1 = self._add("PT1_PICKUP", CTU_PICKUP_XY[0], CTU_PICKUP_XY[1], "CTU_CHARGE_Q")
        ctu_out_mid = self._add_seq("CTU_OUT", [(-59.90, 1.6), (-59.90, -0.8), (-57.70, -0.8)], "WH_OUT")
        out_merge_amm = self._add("OUT_MERGE_AMM", -55.50, -0.8, "WH_OUT")

        hanc = self._add("HANC_LOAD", HANC_LOAD_XY[0], HANC_LOAD_XY[1], "CTU_CHARGE_Q")
        amm_out_0 = self._add("AMM_OUT_0", -53.70, 15.50, "WH_OUT")
        cellcon_pick = self._add("CELLCON_PICK", CELLCON_PICK_XY[0], CELLCON_PICK_XY[1], "WH_OUT")
        amm_out_rest = self._add_seq(
            "AMM_OUT_N",
            [(-56.00, 12.20), (-55.50, 9.60)],
            "WH_OUT",
        )
        amm_out_pre = [amm_out_0, cellcon_pick, *amm_out_rest]
        xing_amm = self._add("XING_AMM", -55.50, 7.2, "WH_RET", is_crossing=True)
        amm_out_post = self._add_seq("AMM_OUT_POST", [(-55.50, 4.6), (-55.50, 1.9)], "WH_OUT")

        # Main warehouse outbound across EV (-53.48 .. -15.0, 20 steps ~2.025 m)
        wh_out_xs = [round(-55.50 + (i + 1) * (40.50 / 20.0), 2) for i in range(20)]
        wh_out_ev = self._add_seq("WH_OUT_EV", [(x, SHUTTER_Z_OUT) for x in wh_out_xs], "WH_OUT")
        xing_33 = self._add("XING_33", -13.0, SHUTTER_Z_OUT, "WH_OUT", is_crossing=True)
        wh_out_after33 = self._add("WH_OUT_AFTER33", -10.5, SHUTTER_Z_OUT, "WH_OUT")
        out_merge_agv = self._add("OUT_MERGE_AGV", -8.0, SHUTTER_Z_OUT, "WH_OUT")

        agv_out_seq = self._add_seq(
            "AGV_OUT",
            [(-8.0, -5.8), (-8.0, -3.3)],
            "WH_OUT",
        )

        # 2. Shared Shutter Outbound & Workshop Trunk Out
        sh_out_pre = self._add("SH_OUT_PRE", -6.0, SHUTTER_Z_OUT, "WH_OUT")
        sh_out_0 = self._add("SH_OUT_0", -4.0, SHUTTER_Z_OUT, "SHUTTER_OUT")
        sh_out_1 = self._add("SH_OUT_1", -2.0, SHUTTER_Z_OUT, "SHUTTER_OUT")
        sh_out_door = self._add("SHUTTER_OUT_DOOR", 0.0, SHUTTER_Z_OUT, "SHUTTER_OUT", is_door_out=True)
        sh_out_2 = self._add("SH_OUT_2", 2.0, SHUTTER_Z_OUT, "SHUTTER_OUT")

        ws_trunk_out = self._add_seq("WS_OUT", [(float(x), SHUTTER_Z_OUT) for x in range(4, 28, 2)], "TRUNK_OUT")
        ws_split = self._add("WS_SPLIT", 28.0, SHUTTER_Z_OUT, "TRUNK_OUT", is_crossing=True)

        # 3. Upper Corridor: FUSER -> CONVEYING ASSY (Z = -12.5)
        upper_entry = self._add_seq(
            "UP_IN",
            [
                (28.0, -3.1), (28.0, -5.4), (28.0, -7.7), (28.0, -10.0), (28.0, -12.5),
                (30.2, -12.5), (32.4, -12.5), (34.6, -12.5), (36.8, -12.5),
            ],
            "TRUNK_OUT",
        )
        fuser_cells: list[int] = []
        for idx in range(10):
            sx, sz, _ = station_xy("FUSER", idx + 1)
            cid = self._add(f"FUSER_{idx}", sx, sz, "UPPER_FUSER")
            fuser_cells.append(cid)
            self.station_cid[("FUSER", idx + 1)] = cid
            self.station_cid[("FUSER", 20 - idx)] = cid

        conv_cells: list[int] = []
        for idx in range(10):
            sx, sz, _ = station_xy("CONVEYING ASSY", idx + 1)
            cid = self._add(f"CONV_{idx}", sx, sz, "UPPER_CONVEYING")
            conv_cells.append(cid)
            self.station_cid[("CONVEYING ASSY", idx + 1)] = cid
            self.station_cid[("CONVEYING ASSY", 20 - idx)] = cid

        upper_east = self._add_seq(
            "UP_EAST",
            [(79.8, -12.5), (CORRIDOR_EAST_X, -12.5), (CORRIDOR_EAST_X, -10.2), (CORRIDOR_EAST_X, -7.8)],
            "TRUNK_RET",
        )

        # 4. Lower Corridor: DLP -> IMAGE (Z = -5.5), strict orthogonal West entry per Total layout.2 (2.50 m East of UP_IN)
        lower_entry = self._add_seq(
            "LO_IN",
            [
                (30.5, SHUTTER_Z_OUT), (30.5, -3.2), (30.5, -5.5),
                (32.6, -5.5), (34.7, -5.5), (36.8, -5.5),
            ],
            "TRUNK_OUT",
        )
        dlp_cells: list[int] = []
        for idx in range(10):
            sx, sz, _ = station_xy("DLP", idx + 1)
            cid = self._add(f"DLP_{idx}", sx, sz, "LOWER_DLP")
            dlp_cells.append(cid)
            self.station_cid[("DLP", idx + 1)] = cid
            self.station_cid[("DLP", 20 - idx)] = cid

        img_cells: list[int] = []
        for idx in range(10):
            sx, sz, _ = station_xy("IMAGE", idx + 1)
            cid = self._add(f"IMAGE_{idx}", sx, sz, "LOWER_IMAGE")
            img_cells.append(cid)
            self.station_cid[("IMAGE", idx + 1)] = cid
            self.station_cid[("IMAGE", 20 - idx)] = cid

        lower_east = [self._add("LO_EAST_0", 79.8, -5.5, "TRUNK_RET")]

        # 5. East Merge & Single South Workshop Return Trunk (Z = +1.5)
        east_merge = self._add("EAST_MERGE", CORRIDOR_EAST_X, -5.5, "TRUNK_RET")
        east_drop = self._add_seq(
            "EAST_DROP",
            [(CORRIDOR_EAST_X, -3.2), (CORRIDOR_EAST_X, -0.9), (CORRIDOR_EAST_X, SHUTTER_Z_RET)],
            "TRUNK_RET",
        )
        ws_ret_east = self._add_seq("WS_RET_E", [(float(x), SHUTTER_Z_RET) for x in range(80, 28, -2)], "TRUNK_RET")
        ws_cross_ret = self._add("WS_CROSS_RET", 28.0, SHUTTER_Z_RET, "TRUNK_RET")
        ws_ret_west = self._add_seq("WS_RET_W", [(float(x), SHUTTER_Z_RET) for x in range(26, 2, -2)], "TRUNK_RET")

        # 6. Shared Shutter Return & Point 30 -> 31 -> 32 (CTU EmptyBoxReturn) -> 33
        sh_ret_0 = self._add("SH_RET_0", 2.0, SHUTTER_Z_RET, "SHUTTER_RET")
        sh_ret_door = self._add("SHUTTER_RET_DOOR", 0.0, SHUTTER_Z_RET, "SHUTTER_RET", is_door_ret=True)
        sh_ret_1 = self._add("SH_RET_1", -2.0, SHUTTER_Z_RET, "SHUTTER_RET")
        sh_ret_2 = self._add("SH_RET_2", -4.0, SHUTTER_Z_RET, "SHUTTER_RET")

        wh_ret_30_31 = self._add_seq(
            "WH_RET_30",
            [(-6.0, SHUTTER_Z_RET), (-6.0, 3.75), (-6.0, 6.0), (-8.3, 6.0), (-10.6, 6.0), (-13.0, 6.0)],
            "EMPTY_BAY",
        )
        pt32_empty = self._add("PT32_EMPTY", -13.0, 4.0, "EMPTY_BAY")
        pt33_split = self._add("PT33_SPLIT", -13.0, 2.0, "WH_RET")

        # 7a. AGV Return North across XING_33 -> Yellow Charge A (-19.0, -6.0)
        agv_ret_post33 = self._add_seq("AGV_RET", [(-13.0, -3.4), (-16.0, -3.4), (-19.0, -3.4)], "WH_RET")
        agv_charge = self._add("AGV_CHARGE_A", AGV_CHARGE_XY[0], AGV_CHARGE_XY[1], "CTU_CHARGE_Q")

        # 7b. CTU & AMM Return West across EV (34 -> 35 -> EV -> -49.50 split)
        # Align WH_RET_EV_10 (-36.75) with CTU_DEPOT_EN_X and WH_RET_EV_14 (-45.55) with CTU_DEPOT_EX_X for 100% orthogonal 90-deg turns
        wh_ret_ev_pts = [
            (-15.5, 2.0), (-18.0, 2.0), (-20.5, 2.0), (-22.8, 3.2), (-25.0, 4.5),
            (-27.0, 4.5), (-29.0, 4.5), (-31.0, 4.5), (-33.0, 4.5), (-34.95, 4.5),
            (CTU_DEPOT_EN_X, 4.5), (-38.95, 4.5), (-41.15, 4.5), (-43.35, 4.5), (CTU_DEPOT_EX_X, 4.5), (-47.55, 4.5),
        ]
        wh_ret_ev = self._add_seq("WH_RET_EV", wh_ret_ev_pts, "WH_RET")
        amm_ret_split = self._add("AMM_RET_SPLIT", -49.50, 4.5, "WH_RET")
        wh_ret_post_split = self._add_seq("WH_RET_W", [(-51.60, 4.5), (-51.60, 7.2)], "WH_RET")

        # 7c. AMM South past AMM parking -> Green Charge A (-49.5, 17.6) -> South loop (<-) -> East face of 4 Cellcon Rack (-53.7, 17.6)
        amm_ret_south = self._add_seq(
            "AMM_RET_S",
            [(-49.50, 6.80), (-49.50, 9.00), (-49.50, 11.20), (-49.50, 13.40), (-49.50, 15.50)],
            "WH_RET",
        )
        amm_charge = self._add("AMM_CHARGE_A", AMM_CHARGE_XY[0], AMM_CHARGE_XY[1], "CTU_CHARGE_Q")
        amm_south_loop = self._add_seq(
            "AMM_SOUTH",
            [(-49.50, 20.10), (-51.60, 20.40), (-53.70, 20.10)],
            "WH_RET",
        )

        # 7d. CTU straight WEST across XING_AMM (-55.50, 7.2) directly into Blue Charge C (-57.70, 7.2) per Total layout.2
        ctu_ret_post = self._add("CTU_RET_POST", -53.55, 7.2, "CTU_CHARGE_Q")
        ctu_charge = self._add("CTU_CHARGE_C", CTU_CHARGE_XY[0], CTU_CHARGE_XY[1], "CTU_CHARGE_Q")

        # 7e. Sequential 1-way FIFO Depots for CTU (9x4=36 bays) and AGV (6x5=30 bays)
        self.ctu_en_cids = [self._add(f"CTU_EN_{r}", CTU_DEPOT_EN_X, CTU_DEPOT_ZS[r], "CTU_CHARGE_Q") for r in range(CTU_DEPOT_ROWS)]
        self.ctu_ex_cids = [self._add(f"CTU_EX_{r}", CTU_DEPOT_EX_X, CTU_DEPOT_ZS[r], "CTU_CHARGE_Q") for r in range(CTU_DEPOT_ROWS)]
        self.ctu_bay_cids = [
            [self._add(f"CTU_B_{r}_{p}", CTU_DEPOT_BAY_XS[p], CTU_DEPOT_ZS[r], "CTU_CHARGE_Q") for p in range(CTU_DEPOT_COLS)]
            for r in range(CTU_DEPOT_ROWS)
        ]
        self.agv_en_cids = [self._add(f"AGV_EN_{r}", AGV_DEPOT_EN_X, AGV_DEPOT_ZS[r], "WH_RET") for r in range(AGV_DEPOT_ROWS)]
        self.agv_ex_cids = [self._add(f"AGV_EX_{r}", AGV_DEPOT_EX_X, AGV_DEPOT_ZS[r], "WH_OUT") for r in range(AGV_DEPOT_ROWS)]
        self.agv_bay_cids = [
            [self._add(f"AGV_B_{r}_{p}", AGV_DEPOT_BAY_XS[p], AGV_DEPOT_ZS[r], "WH_OUT") for p in range(AGV_DEPOT_COLS)]
            for r in range(AGV_DEPOT_ROWS)
        ]

        # 8. HAN-CON replenishment flows directly down AMS vertical East conveyor into CELL-入庫 (grey robot)
        #    and purple cross-transfer spur -> HAN_C棚 (no CTU track crosses the 4 CELL-CON RACK zone Z=12.1..16.0).

        # 9. Complete 1:1 Total layout.2 ACR Circular Network (Block 2 South & Block 3 North)
        #    Exact 11 vertical lanes per block (ZERO extra Exp_W or Exp_N lines):
        #      - Conveyor-side outer lane E (-65.80): strictly SOUTH (E_0 -> E_10): Charger -> VirtualExit -> VirtualEnter -> South
        #        (conveyor sits on +X East = robot's LEFT side when heading SOUTH -> direct handover, ZERO 180° spin!)
        #      - South perimeter (Z_10):              strictly WEST  (E_10 -> S_9 .. S_0)
        #      - 10 Rack Lanes L0..L9 (L4 & L5 = 2 parallel lanes in wide center gap): primary circular flow strictly NORTH (S_l -> A_9..A_1 -> N_l)
        #      - North perimeter (Z_0):               strictly EAST  (N_0 .. N_9 -> E_0)
        #    Strict 1-way LEFT-HAND-ONLY rack pick/put:
        #      - East rack face (face=0, LEFT side of aisle from viewer): ACR heads NORTH (LEFT = -X West directly onto rack) -> 1-pass straight out!
        #      - West rack face (face=1, RIGHT side of aisle from viewer): ACR runs 3 passes with 180° turns ONLY at open aisle ends (N_l & S_l):
        #        Pass 1 NORTH to N_l -> Turn 180° N->S -> Pass 2 SOUTH to bay (LEFT = +X East onto rack) -> S_l -> Turn 180° S->N -> Pass 3 NORTH out!
        for blk_idx, btag, z_arr, z_home1, z_ap_feed, z_home2, cause_str in (
            (0, "B2", AMS_Z_B2, AMS_HOME_Z_B2, AMS_APRON_FEED_Z_B2, AMS_HOME_Z2_B2, "ACR_B2_EXIT"),
            (1, "B3", AMS_Z_B3, AMS_HOME_Z_B3, AMS_APRON_FEED_Z_B3, AMS_HOME_Z2_B3, "ACR_B3_EXIT"),
        ):
            for k, zv in enumerate(z_arr):
                self._add(f"ACR_{btag}_E_{k}", AMS_EAST_HWY_X, zv, cause_str)
            for l_idx, lx in enumerate(AMS_LANE_XS):
                self._add(f"ACR_{btag}_N_{l_idx}", lx, z_arr[0], cause_str)
                self._add(f"ACR_{btag}_S_{l_idx}", lx, z_arr[10], cause_str)
                for k in range(1, 10):
                    self._add(f"ACR_{btag}_A{l_idx}_{k}", lx, z_arr[k], cause_str)
            # Row 1 vertical apron connectors at L4 & E, plus Row 2 1-way horizontal apron feeder (col 4..10)
            self._add(f"ACR_{btag}_AP_L4_V", AMS_LANE_XS[4], z_home1, cause_str)
            self._add(f"ACR_{btag}_AP_E_V", AMS_EAST_HWY_X, z_home1, cause_str)
            for c_idx in range(4, 10):
                self._add(f"ACR_{btag}_AP_{c_idx}", AMS_LANE_XS[c_idx], z_ap_feed, cause_str)
            self._add(f"ACR_{btag}_AP_10", AMS_EAST_HWY_X, z_ap_feed, cause_str)
            # 12 off-track home bays on East half (Row 1 slots 0..4, Row 2 slots 5..11)
            for slot_i, (hx, h_row, _h_col) in enumerate(AMS_HOME_SLOTS):
                self._add(f"ACR_{btag}_H_{slot_i}", hx, z_home1 if h_row == 0 else z_home2, cause_str)

        # Register crossing exit watchers so freeing ANY exit cell wakes blocked crossing waiters
        for exit_cid in (wh_out_after33, agv_ret_post33[0]):
            self.crossing_watchers.setdefault(exit_cid, []).append(xing_33)
        for exit_cid in (amm_out_post[0], ctu_charge):
            self.crossing_watchers.setdefault(exit_cid, []).append(xing_amm)
        for exit_cid in (upper_entry[0], lower_entry[0]):
            self.crossing_watchers.setdefault(exit_cid, []).append(ws_split)

        # Store named reusable chain slices for route assembly & 2D/3D track export
        self.chains = {
            "ctu_out_prefix": [ctu_pt36, pt1, *ctu_out_mid, out_merge_amm, *wh_out_ev, xing_33, wh_out_after33, out_merge_agv],
            "ctu_depot_to_pt1": [wh_ret_ev[14], wh_ret_ev[15], amm_ret_split, *wh_ret_post_split, ctu_ret_post, xing_amm, ctu_charge, ctu_pt36, pt1],
            "ctu_main_out": [*ctu_out_mid, out_merge_amm, *wh_out_ev, xing_33, wh_out_after33, out_merge_agv],
            "ctu_ret_to_depot": list(wh_ret_ev[:11]),
            "amm_out_prefix": [hanc, *amm_out_pre, xing_amm, *amm_out_post, out_merge_amm, *wh_out_ev, xing_33, wh_out_after33, out_merge_agv],
            "agv_out_prefix": [*agv_out_seq, out_merge_agv],
            "shutter_ws_out": [sh_out_pre, sh_out_0, sh_out_1, sh_out_door, sh_out_2, *ws_trunk_out, ws_split],
            "upper_entry": upper_entry,
            "upper_fuser": fuser_cells,
            "upper_conveying": conv_cells,
            "upper_east": [*upper_east, east_merge],
            "lower_entry": lower_entry,
            "lower_dlp": dlp_cells,
            "lower_image": img_cells,
            "lower_east": [*lower_east, east_merge],
            "east_to_cross": [*east_drop, *ws_ret_east, ws_cross_ret],
            "cross_to_pt33": [*ws_ret_west, sh_ret_0, sh_ret_door, sh_ret_1, sh_ret_2, *wh_ret_30_31, pt32_empty, pt33_split],
            "agv_ret_suffix": [xing_33, *agv_ret_post33, agv_charge],
            "ctu_ret_suffix": [*wh_ret_ev, amm_ret_split, *wh_ret_post_split, ctu_ret_post, xing_amm, ctu_charge],
            "amm_ret_suffix": [*wh_ret_ev, amm_ret_split, *amm_ret_south, amm_charge, *amm_south_loop, hanc],
        }

    def verify_min_cell_clearance(self, min_m: float = 1.75, acr_min_m: float = 1.55) -> tuple[float, tuple[str, str]]:
        """Check Euclidean distance between every pair of distinct cells (shared >= 1.75 m, compact ACR >= 1.55 m)."""
        best_shared = float("inf")
        pair_shared = ("", "")
        best_acr = float("inf")
        pair_acr = ("", "")
        n = len(self.cells)
        for i in range(n):
            a = self.cells[i]
            a_acr = a.name.startswith("ACR_")
            for j in range(i + 1, n):
                b = self.cells[j]
                d = math.hypot(b.x - a.x, b.z - a.z)
                if a_acr and b.name.startswith("ACR_"):
                    if d < best_acr:
                        best_acr = d
                        pair_acr = (a.name, b.name)
                else:
                    if d < best_shared:
                        best_shared = d
                        pair_shared = (a.name, b.name)
        if best_shared < min_m:
            raise AssertionError(f"Shared CP cells too close: {pair_shared[0]} <-> {pair_shared[1]} = {best_shared:.3f} m < {min_m} m")
        if best_acr < acr_min_m:
            raise AssertionError(f"ACR CP cells too close: {pair_acr[0]} <-> {pair_acr[1]} = {best_acr:.3f} m < {acr_min_m} m")
        return (best_shared, pair_shared) if best_shared <= best_acr else (best_acr, pair_acr)

    def build_acr_route_cells(
        self,
        blk: int,
        rack_idx: int,
        face: int,
        bay_z_idx: int,
        is_inbound: bool,
        home_slot: int,
        charge_trip: bool = False,
    ) -> tuple[list[int], dict[str, Any]]:
        """Build 1:1 Total layout.2 circular ACR ControlPoint sequence with 1-way Left-Hand-Only 3-pass turnaround.

        Circular 11-vertical-line layout (ZERO extra Exp_W / Exp_N lines):
          - Conveyor-side outer lane E (-65.80): strictly SOUTH (E_0 -> E_10): Charger -> VirtualExit -> VirtualEnter -> South
            (left-hand fork faces +X East straight onto conveyor — ZERO 180° spin at conveyor port!)
          - South perimeter (Z_10):              strictly WEST  (E_10 -> S_9 .. S_0)
          - All 10 Rack Lanes L0..L9:            primary flow strictly NORTH (S_l -> A_9..A_1 -> N_l)
              * L4 (-80.55, wide center gap West) & L9 (-67.70, far East) serve East faces only -> NEVER turn around -> safe 1-way NORTH transit!
          - North perimeter (Z_0):               strictly EAST  (N_0 .. N_9 -> E_0)
        Rack pick/put (strictly LEFT-HAND-ONLY fork):
          - East face (face=0, LEFT of aisle from viewer): drives straight NORTH in 1 pass (S_l -> A_9..A_bay [pick/put LEFT -X] -> A_1 -> N_l)!
          - West face (face=1, RIGHT of aisle from viewer): 3-pass maneuver with 180° turns ONLY at open aisle ends (N_l & S_l):
            Pass 1 NORTH to N_l -> Turn 180° N->S -> Pass 2 SOUTH to bay [pick/put LEFT +X] -> S_l -> Turn 180° S->N -> Pass 3 NORTH to N_l!
        """
        btag = "B3" if blk == 1 else "B2"
        bn = self.by_name
        chg_k = AMS_PORT_Z_IDX[blk]["chg"]
        exit_k = AMS_PORT_Z_IDX[blk]["exit"]
        enter_k = AMS_PORT_Z_IDX[blk]["enter"]

        def cid_e(k: int) -> int:
            return bn[f"ACR_{btag}_E_{k}"]

        def cid_n(l_i: int) -> int:
            return bn[f"ACR_{btag}_N_{l_i}"]

        def cid_s(l_i: int) -> int:
            return bn[f"ACR_{btag}_S_{l_i}"]

        def cid_a(l_i: int, k: int) -> int:
            return bn[f"ACR_{btag}_A{l_i}_{k}"]

        def cid_ap(col_i: int) -> int:
            return bn[f"ACR_{btag}_AP_{col_i}"]

        ap_l4_v = bn[f"ACR_{btag}_AP_L4_V"]
        ap_e_v = bn[f"ACR_{btag}_AP_E_V"]

        slot_idx = home_slot % len(AMS_HOME_SLOTS)
        _hx, h_row, h_col = AMS_HOME_SLOTS[slot_idx]
        home_cid = bn[f"ACR_{btag}_H_{slot_idx}"]

        lane = acr_lane_for_face(rack_idx, face)
        needs_turnaround = (face == 1)

        seq: list[int] = [home_cid]

        def append_cells(cells: list[int]) -> None:
            for c in cells:
                if not seq or seq[-1] != c:
                    seq.append(c)

        def go_e_down(from_k: int, to_k: int) -> None:
            append_cells([cid_e(k) for k in range(from_k, to_k + 1)])

        def go_e10_to_s(target_l: int) -> None:
            append_cells([cid_s(l_i) for l_i in range(9, target_l - 1, -1)])

        def go_n_to_e0(start_l: int) -> None:
            append_cells([cid_n(l_i) for l_i in range(start_l, 10)] + [cid_e(0)])

        def go_s_up_to_n(start_l: int) -> int:
            """1-way NORTH transit from South Perim (start_l >= 4) up to North Perim via strictly-1-way L9 (far East) or L4 (wide center)."""
            up_l = 9 if start_l == 9 else 4
            append_cells([cid_s(l_i) for l_i in range(start_l, up_l - 1, -1)])
            append_cells([cid_a(up_l, k) for k in range(9, 0, -1)] + [cid_n(up_l)])
            return up_l

        def go_home_to_e0() -> None:
            """Leave Home bay along the strictly 1-way circular ring arriving at E_0."""
            if blk == 1:
                if h_row == 0:
                    go_n_to_e0(h_col)
                else:
                    append_cells([cid_ap(c) for c in range(h_col, 11)] + [ap_e_v, cid_e(0)])
            else:
                if h_row == 0:
                    up_l = go_s_up_to_n(h_col)
                    go_n_to_e0(up_l)
                else:
                    append_cells([cid_ap(c) for c in range(h_col, 3, -1)] + [ap_l4_v])
                    up_l = go_s_up_to_n(4)
                    go_n_to_e0(up_l)

        def go_e10_to_home() -> None:
            """Return from E_10 along the strictly 1-way circular ring into Home bay."""
            if blk == 0:
                if h_row == 0:
                    go_e10_to_s(h_col)
                    append_cells([home_cid])
                else:
                    append_cells([ap_e_v] + [cid_ap(c) for c in range(10, h_col - 1, -1)] + [home_cid])
            else:
                if h_row == 0:
                    up_l = 9 if h_col == 9 else 4
                    go_e10_to_s(up_l)
                    append_cells([cid_a(up_l, k) for k in range(9, 0, -1)])
                    append_cells([cid_n(l_i) for l_i in range(up_l, h_col + 1)] + [home_cid])
                else:
                    go_e10_to_s(4)
                    append_cells([cid_a(4, k) for k in range(9, 0, -1)] + [cid_n(4), ap_l4_v])
                    append_cells([cid_ap(c) for c in range(4, h_col + 1)] + [home_cid])

        def traverse_rack_lane() -> tuple[int, int, int | None, int | None]:
            """Traverse target lane matching real KDTVN Matecon Atlas_Course_A02_01/02/03 (Left-Hand-Only fork):
              - East face (face=0, LEFT side of aisle from viewer): single NORTH pass S_l -> A_9..A_bay (LEFT -X) -> A_1 -> N_l.
              - West face (face=1, RIGHT side of aisle from viewer): authentic 3-pass maneuver with 180° turns ONLY at open aisle ends
                (NEVER spinning inside the narrow rack aisle!):
                  Pass 1: S_l -> A_9..A_1 -> N_l (skip rack, exit to open North end) -> Turn 180° N->S (6 s)
                  Pass 2: N_l -> A_1..A_bay (pick/put LEFT +X) .. A_9 -> S_l (exit to open South end) -> Turn 180° S->N (6 s)
                  Pass 3: S_l -> A_9..A_1 -> N_l (return through aisle to North perimeter -> conveyor).
            Returns (bay_idx, aisle_exit_idx, turn1_idx, turn2_idx).
            """
            if not needs_turnaround:
                # East face (face=0): heading NORTH puts target rack directly on LEFT (-X West)
                append_cells([cid_a(lane, k) for k in range(9, bay_z_idx - 1, -1)])
                b_idx = len(seq) - 1
                append_cells([cid_a(lane, k) for k in range(bay_z_idx - 1, 0, -1)] + [cid_n(lane)])
                return b_idx, len(seq) - 1, None, None
            # Pass 1: drive straight NORTH through entire aisle to open North perimeter N_l -> spin 180° (N->S)
            append_cells([cid_a(lane, k) for k in range(9, 0, -1)] + [cid_n(lane)])
            t1_idx = len(seq) - 1
            # Pass 2: drive SOUTH down aisle -> pick/put on LEFT (+X East) at bay -> continue out to open South end S_l -> spin 180° (S->N)
            append_cells([cid_a(lane, k) for k in range(1, bay_z_idx + 1)])
            b_idx = len(seq) - 1
            append_cells([cid_a(lane, k) for k in range(bay_z_idx + 1, 10)] + [cid_s(lane)])
            t2_idx = len(seq) - 1
            # Pass 3: drive straight NORTH back through aisle to N_l to exit toward conveyor
            append_cells([cid_a(lane, k) for k in range(9, 0, -1)] + [cid_n(lane)])
            return b_idx, len(seq) - 1, t1_idx, t2_idx

        charge_idx: int | None = None
        turn1_idx: int | None = None
        turn2_idx: int | None = None
        if is_inbound:
            # Home -> E_0 -> E ↓ (optional charge @ E(chg_k)) -> E(enter_k) [pick Inbound] -> E_10 -> S ← -> Lane ↑ -> N → -> Home
            go_home_to_e0()
            if charge_trip:
                go_e_down(0, chg_k)
                charge_idx = len(seq) - 1
                go_e_down(chg_k + 1, enter_k)
            else:
                go_e_down(0, enter_k)
            port_idx = len(seq) - 1
            go_e_down(enter_k + 1, 10)
            go_e10_to_s(lane)
            bay_idx, aisle_exit_idx, turn1_idx, turn2_idx = traverse_rack_lane()
            if blk == 1 and h_row == 0 and h_col >= lane:
                append_cells([cid_n(l_i) for l_i in range(lane + 1, h_col + 1)] + [home_cid])
            elif blk == 1 and h_row == 1 and lane <= 4:
                append_cells([cid_n(l_i) for l_i in range(lane + 1, 5)] + [ap_l4_v])
                append_cells([cid_ap(c) for c in range(4, h_col + 1)] + [home_cid])
            else:
                go_n_to_e0(lane)
                go_e_down(0, 10)
                go_e10_to_home()
        else:
            # Outbound: Home -> S_lane -> Lane ↑ (optional 3-pass right-side turnaround) -> N → -> E_0 -> E(exit_k) [drop] -> E_10 -> (optional charge ring) -> Home
            if blk == 0 and h_row == 0 and h_col >= lane:
                append_cells([cid_s(l_i) for l_i in range(h_col, lane - 1, -1)])
            elif blk == 0 and h_row == 1 and lane <= 4:
                append_cells([cid_ap(c) for c in range(h_col, 3, -1)] + [ap_l4_v])
                append_cells([cid_s(l_i) for l_i in range(4, lane - 1, -1)])
            else:
                go_home_to_e0()
                go_e_down(0, 10)
                go_e10_to_s(lane)
            bay_idx, aisle_exit_idx, turn1_idx, turn2_idx = traverse_rack_lane()
            go_n_to_e0(lane)
            go_e_down(0, exit_k)
            port_idx = len(seq) - 1
            go_e_down(exit_k + 1, 10)

            if charge_trip:
                go_e10_to_s(4)
                append_cells([cid_a(4, k) for k in range(9, 0, -1)])
                go_n_to_e0(4)
                go_e_down(0, chg_k)
                charge_idx = len(seq) - 1
                go_e_down(chg_k + 1, 10)

            go_e10_to_home()

        return seq, {
            "bay_idx": bay_idx,
            "port_idx": port_idx,
            "charge_idx": charge_idx,
            "lane": lane,
            "needed_dir": "S" if needs_turnaround else "N",
            "aisle_exit_idx": aisle_exit_idx,
            "turn1_idx": turn1_idx,
            "turn2_idx": turn2_idx,
            "needs_turnaround": needs_turnaround,
        }

    def build_route_cells(
        self,
        fleet: str,
        corridors_stops: list[tuple[str, list[tuple[str, int]]]],
        depot_lane: int | None = None,
    ) -> tuple[list[int], dict[tuple[int, str, int], int]]:
        """Build full directed cell sequence for one trip & map each (corr_idx, unit, std_num) to its index in the route."""
        if fleet == "CTU":
            if depot_lane is not None:
                ex_spine = [self.ctu_ex_cids[k] for k in range(depot_lane, -1, -1)]
                seq = (
                    [self.ctu_bay_cids[depot_lane][0], *ex_spine]
                    + list(self.chains["ctu_depot_to_pt1"])
                    + list(self.chains["ctu_main_out"])
                    + list(self.chains["shutter_ws_out"])
                )
            else:
                seq = list(self.chains["ctu_out_prefix"]) + list(self.chains["shutter_ws_out"])
        elif fleet == "AGV":
            if depot_lane is not None:
                ex_spine = [self.agv_ex_cids[k] for k in range(depot_lane, -1, -1)]
                seq = [self.agv_bay_cids[depot_lane][0], *ex_spine] + list(self.chains["agv_out_prefix"]) + list(self.chains["shutter_ws_out"])
            else:
                seq = list(self.chains["agv_out_prefix"]) + list(self.chains["shutter_ws_out"])
        else:
            seq = list(self.chains["amm_out_prefix"]) + list(self.chains["shutter_ws_out"])

        stop_pos: dict[tuple[int, str, int], int] = {}
        for g_idx, (corr, stops) in enumerate(corridors_stops):
            if g_idx > 0:
                # 2-corridor AMM loop: East -> WS_CROSS_RET (28, +1.5) -> WS_SPLIT (28, -0.8)
                seq.extend(self.chains["east_to_cross"])
                seq.append(self.by_name["WS_SPLIT"])
            if corr == "UPPER":
                base_idx = len(seq)
                seg = self.chains["upper_entry"] + self.chains["upper_fuser"] + self.chains["upper_conveying"] + self.chains["upper_east"]
                seq.extend(seg)
            else:
                base_idx = len(seq)
                seg = self.chains["lower_entry"] + self.chains["lower_dlp"] + self.chains["lower_image"] + self.chains["lower_east"]
                seq.extend(seg)
            for u, sn in stops:
                target_cid = self.station_cid[(u, sn)]
                pos = base_idx + seg.index(target_cid)
                stop_pos[(g_idx, u, sn)] = pos

        seq.extend(self.chains["east_to_cross"])
        seq.extend(self.chains["cross_to_pt33"])
        if fleet == "CTU":
            if depot_lane is not None:
                seq.extend(self.chains["ctu_ret_to_depot"])
            else:
                seq.extend(self.chains["ctu_ret_suffix"])
        elif fleet == "AGV":
            seq.extend(self.chains["agv_ret_suffix"])
        else:
            seq.extend(self.chains["amm_ret_suffix"])
        return seq, stop_pos

    def can_enter(self, mover: ActiveMover, target_cid: int, next_step_idx: int) -> bool:
        if not self.enable_blocking:
            return True
        c = self.cells[target_cid]
        if c.occupant is not None:
            return False
        if c.is_crossing and next_step_idx + 1 < len(mover.steps):
            after_cid = mover.steps[next_step_idx + 1]["cid"]
            if self.cells[after_cid].occupant is not None:
                return False
        return True

    def peak_doorway_passages_per_hour(self, horizon_s: float) -> float:
        c_out = self.cells[self.by_name["SHUTTER_OUT_DOOR"]]
        c_ret = self.cells[self.by_name["SHUTTER_RET_DOOR"]]
        times = sorted(c_out.passage_times + c_ret.passage_times)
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

    def doorway_stats(self, horizon_s: float) -> tuple[int, int, float, float, float]:
        c_out = self.cells[self.by_name["SHUTTER_OUT_DOOR"]]
        c_ret = self.cells[self.by_name["SHUTTER_RET_DOOR"]]
        out_n = c_out.passages
        ret_n = c_ret.passages
        tot_h = (out_n + ret_n) / (horizon_s / 3600.0) if horizon_s > 0 else 0.0
        peak_h = self.peak_doorway_passages_per_hour(horizon_s)
        blk_s = sum(c.total_block_s for c in self.cells if c.cause in ("SHUTTER_OUT", "SHUTTER_RET"))
        max_blk = max((c.max_block_s for c in self.cells if c.cause in ("SHUTTER_OUT", "SHUTTER_RET")), default=0.0)
        avg_blk = blk_s / max(1, out_n + ret_n)
        return out_n, ret_n, tot_h, peak_h, max_blk if avg_blk < 0 else avg_blk

    def export_track_polylines(self) -> dict[str, list[list[float]]]:
        """Export exact 1:1 track polylines directly from ControlPoint cell coordinates for 2D/3D."""
        def pts_of(cids: list[int]) -> list[list[float]]:
            return [[self.cells[c].x, self.cells[c].z] for c in cids]

        amm_out_end = self.chains["amm_out_prefix"].index(self.by_name["OUT_MERGE_AMM"]) + 1
        amm_ret_start = self.chains["amm_ret_suffix"].index(self.by_name["AMM_RET_SPLIT"])
        tracks: dict[str, list[list[float]]] = {
            # Closed seamless C -> 36 -> 1 (Pt1) -> 2 -> East loop matching Total layout.2 (zero gap & zero Cellcon spur)
            "ctu_out": [
                [CTU_CHARGE_XY[0], CTU_CHARGE_XY[1]],
                [-59.05, 7.12],
                [-59.72, 6.72],
            ] + pts_of(self.chains["ctu_out_prefix"] + self.chains["shutter_ws_out"]),
            "upper_through_out": pts_of([self.by_name["WS_SPLIT"]] + self.chains["upper_entry"] + self.chains["upper_fuser"] + self.chains["upper_conveying"] + self.chains["upper_east"]),
            "lower_through_out": pts_of([self.by_name["WS_SPLIT"]] + self.chains["lower_entry"] + self.chains["lower_dlp"] + self.chains["lower_image"] + self.chains["lower_east"]),
            "shared_trunk_ret": pts_of([self.by_name["EAST_MERGE"]] + self.chains["east_to_cross"] + self.chains["cross_to_pt33"] + self.chains["ctu_ret_suffix"]),
            "agv_branch_out": pts_of([self.agv_ex_cids[0]] + self.chains["agv_out_prefix"]),
            "agv_branch_ret": pts_of([self.by_name["PT33_SPLIT"]] + self.chains["agv_ret_suffix"]),
            "amm_branch_out": pts_of(self.chains["amm_out_prefix"][:amm_out_end]),
            "amm_branch_ret": pts_of(self.chains["amm_ret_suffix"][amm_ret_start:]),
            "ctu_depot_en": pts_of([self.by_name["WH_RET_EV_10"]] + self.ctu_en_cids),
            "ctu_depot_ex": pts_of(list(reversed(self.ctu_ex_cids)) + [self.by_name["WH_RET_EV_14"]]),
            "agv_depot_en": pts_of([self.by_name["AGV_CHARGE_A"]] + self.agv_en_cids),
            "agv_depot_ex": pts_of(list(reversed(self.agv_ex_cids)) + [self.chains["agv_out_prefix"][0]]),
        }
        for r in range(CTU_DEPOT_ROWS):
            tracks[f"ctu_depot_r{r}"] = pts_of([self.ctu_en_cids[r]] + list(reversed(self.ctu_bay_cids[r])) + [self.ctu_ex_cids[r]])
        for r in range(AGV_DEPOT_ROWS):
            tracks[f"agv_depot_r{r}"] = pts_of([self.agv_en_cids[r]] + list(reversed(self.agv_bay_cids[r])) + [self.agv_ex_cids[r]])
        # Export exact 1:1 Total layout.2 ACR circular tracks (10 vertical NORTH rack lanes L0..L9 + 1 SOUTH conveyor lane E)
        for btag, bkey in (("B3", "b3"), ("B2", "b2")):
            bn = self.by_name
            # North perimeter WEST->EAST (N_0 .. N_9 -> E_0)
            tracks[f"acr_{bkey}_north"] = pts_of(
                [bn[f"ACR_{btag}_N_{l_i}"] for l_i in range(10)] + [bn[f"ACR_{btag}_E_0"]]
            )
            # South perimeter EAST->WEST (E_10 -> S_9 .. S_0)
            tracks[f"acr_{bkey}_south"] = pts_of(
                [bn[f"ACR_{btag}_E_10"]] + [bn[f"ACR_{btag}_S_{l_i}"] for l_i in range(9, -1, -1)]
            )
            # Conveyor-side outer lane strictly SOUTH (E_0 -> E_10)
            tracks[f"acr_{bkey}_east_hwy"] = pts_of([bn[f"ACR_{btag}_E_{k}"] for k in range(11)])
            # 10 Vertical Rack Lanes strictly NORTH primary flow (L0..L9; L4 & L5 in wide middle gap)
            for l_i in range(10):
                tracks[f"acr_{bkey}_lane_{l_i}"] = pts_of(
                    [bn[f"ACR_{btag}_S_{l_i}"]]
                    + [bn[f"ACR_{btag}_A{l_i}_{k}"] for k in range(9, 0, -1)]
                    + [bn[f"ACR_{btag}_N_{l_i}"]]
                )
        return tracks


class DepotQueueManager:
    """Strict 1-way FIFO multi-lane depot manager (Entry Spine -> FIFO lanes -> Exit Spine).

    Guarantees:
      - Zero teleporting: every vehicle enters from the depot entry gate onto the Entry Spine,
        rolls sequentially forward to the front-most empty bay in its lane, shifts forward slot-by-slot
        whenever the vehicle ahead departs, and exits strictly from Front bay (col 0) onto the Exit Spine.
      - Zero overlaps & zero deadlocks: every parked/staging vehicle locks its bay's ControlPoint cell;
        lane capacity conservation (lane_count[r] <= n_cols) guarantees every returning vehicle has a free bay.
    """

    def __init__(
        self,
        net: ControlPointNetwork,
        fleet: str,
        vehicles: list[VehicleTracker],
        en_cids: list[int],
        bay_cids: list[list[int]],
        ex_cids: list[int],
        entry_gate_cid: int,
        init_slot_fn: Any,
        min_active_lanes: int,
        step_s_per_m: float,
    ) -> None:
        self.net = net
        self.fleet = fleet
        self.vehicles = vehicles
        self.en_cids = en_cids
        self.bay_cids = bay_cids
        self.ex_cids = ex_cids
        self.entry_gate_cid = entry_gate_cid
        self.n_lanes = len(bay_cids)
        self.n_cols = len(bay_cids[0]) if bay_cids else 0
        self.min_active_lanes = min(min_active_lanes, self.n_lanes)
        self.step_s_per_m = step_s_per_m

        self.lane_slots: list[list[int | None]] = [[None] * self.n_cols for _ in range(self.n_lanes)]
        self.lane_count: list[int] = [0] * self.n_lanes
        self._rr_lane = 0
        n_v = len(vehicles)
        self.veh_mode: list[str] = ["PARKED"] * n_v
        self.veh_lane: list[int] = [0] * n_v
        self.veh_pos: list[int] = [0] * n_v
        self.veh_parked_since: list[float] = [0.0] * n_v
        self.parked_tokens: list[object] = [object() for _ in range(n_v)]
        self.vid_by_name: dict[str, int] = {v.vid: i for i, v in enumerate(vehicles)}
        self.bay_to_rc: dict[int, tuple[int, int]] = {}
        for r in range(self.n_lanes):
            for p in range(self.n_cols):
                self.bay_to_rc[bay_cids[r][p]] = (r, p)

        for i in range(n_v):
            r, p = init_slot_fn(i, n_v)
            assert self.lane_slots[r][p] is None, f"Duplicate initial {fleet} depot slot ({r}, {p})"
            self.lane_slots[r][p] = i
            self.lane_count[r] += 1
            self.veh_mode[i] = "PARKED"
            self.veh_lane[i] = r
            self.veh_pos[i] = p
            self.veh_parked_since[i] = i * 1e-4
            cid = bay_cids[r][p]
            if net.enable_blocking:
                net.cells[cid].occupant = self.parked_tokens[i]  # type: ignore[assignment]
            vehicles[i].available_at = 0.0 if p == 0 else float("inf")

    def _build_steps(self, cids: list[int], note: str) -> list[dict[str, Any]]:
        steps: list[dict[str, Any]] = []
        for k, cid in enumerate(cids):
            ts = 0.0 if k == 0 else self.net.dist(cids[k - 1], cid) * self.step_s_per_m
            steps.append({
                "cid": cid,
                "travel_s": ts,
                "state": "EmptyTravel",
                "full": 0,
                "empty": 0,
                "note": note,
                "dwells": (),
                "ret_prio": False,
            })
        return steps

    def pick_head_vehicle(self, now: float) -> tuple[int, int] | None:
        """Select oldest parked vehicle currently at Front bay (col 0) across all lanes (strict FIFO)."""
        best_key: tuple[float, int, int] | None = None
        best_res: tuple[int, int] | None = None
        for r in range(self.n_lanes):
            vid = self.lane_slots[r][0]
            if vid is None or self.veh_mode[vid] != "PARKED":
                continue
            if self.vehicles[vid].available_at > now + 1e-9:
                continue
            key = (self.veh_parked_since[vid], r, vid)
            if best_key is None or key < best_key:
                best_key = key
                best_res = (vid, r)
        return best_res

    def mark_staging(self, vid: int) -> tuple[int, tuple[float, float]]:
        """Lock front-bay AGV in STAGING mode while loading/batching right at its front bay."""
        r = self.veh_lane[vid]
        self.veh_mode[vid] = "STAGING"
        self.vehicles[vid].available_at = float("inf")
        c = self.net.cells[self.bay_cids[r][0]]
        return r, (c.x, c.z)

    def mark_departing(self, vid: int) -> int:
        """Transition front-bay vehicle to ACTIVE as it launches onto Exit Spine."""
        r = self.veh_lane[vid]
        self.veh_mode[vid] = "ACTIVE"
        self.vehicles[vid].available_at = float("inf")
        return r

    def _choose_return_lane(self) -> int:
        """Balance returning vehicles across active lanes (shortest-lane round-robin) for clear multi-lane queuing."""
        for pool_n in (self.min_active_lanes, self.n_lanes):
            avail = [r for r in range(pool_n) if self.lane_count[r] < self.n_cols]
            if avail:
                best_r = min(avail, key=lambda r: (self.lane_count[r], (r - self._rr_lane) % pool_n))
                self._rr_lane = (best_r + 1) % pool_n
                return best_r
        return min(range(self.n_lanes), key=lambda r: self.lane_count[r])

    def begin_return_entry(self, vid: int, now: float, start_mover_fn: Any, done_event_name: str) -> None:
        """Route returning vehicle from depot entry gate down Entry Spine into tail bay of chosen lane."""
        r = self._choose_return_lane()
        tail_p = self.n_cols - 1
        self.lane_count[r] += 1
        self.veh_mode[vid] = "ENTERING"
        self.veh_lane[vid] = r
        self.veh_pos[vid] = tail_p
        self.veh_parked_since[vid] = now
        self.vehicles[vid].available_at = float("inf")
        cids = [self.entry_gate_cid, *self.en_cids[: r + 1], self.bay_cids[r][tail_p]]
        steps = self._build_steps(cids, f"{self.fleet}→Bãi chờ")
        start_mover_fn(
            self.vehicles[vid],
            steps,
            now,
            (done_event_name, (vid, r, tail_p)),
            already_at_first_cell=True,
            keep_last_cell=True,
        )

    def on_depot_step_arrived(
        self,
        vid: int,
        r: int,
        p: int,
        now: float,
        start_mover_fn: Any,
        done_event_name: str,
        on_head_ready_fn: Any,
    ) -> None:
        """Vehicle arrived at bay (r, p): roll forward sequentially if (r, p-1) is free, else park."""
        self.lane_slots[r][p] = vid
        self.veh_lane[vid] = r
        self.veh_pos[vid] = p
        front_free = (
            p > 0
            and self.lane_slots[r][p - 1] is None
            and (not self.net.enable_blocking or self.net.cells[self.bay_cids[r][p - 1]].occupant is None)
        )
        if front_free:
            self.veh_mode[vid] = "SHIFTING"
            cids = [self.bay_cids[r][p], self.bay_cids[r][p - 1]]
            steps = self._build_steps(cids, f"{self.fleet} dồn hàng bãi")
            start_mover_fn(
                self.vehicles[vid],
                steps,
                now,
                (done_event_name, (vid, r, p - 1)),
                already_at_first_cell=True,
                keep_last_cell=True,
            )
            return
        self.veh_mode[vid] = "PARKED"
        if self.net.enable_blocking:
            self.net.cells[self.bay_cids[r][p]].occupant = self.parked_tokens[vid]  # type: ignore[assignment]
        if p == 0:
            self.vehicles[vid].available_at = now
            on_head_ready_fn(now)

    def on_bay_released(
        self,
        cid: int,
        mover_vid_name: str,
        now: float,
        start_mover_fn: Any,
        done_event_name: str,
    ) -> None:
        """Triggered when a mover vacates bay cell `cid`; domino-advances trailing parked vehicle."""
        rc = self.bay_to_rc.get(cid)
        if rc is None:
            return
        r, p = rc
        mover_idx = self.vid_by_name.get(mover_vid_name)
        if mover_idx is not None and self.lane_slots[r][p] == mover_idx:
            self.lane_slots[r][p] = None
        if p == 0:
            self.lane_count[r] = max(0, self.lane_count[r] - 1)
        if p + 1 < self.n_cols:
            behind = self.lane_slots[r][p + 1]
            if (
                behind is not None
                and self.veh_mode[behind] == "PARKED"
                and self.veh_pos[behind] == p + 1
                and (not self.net.enable_blocking or self.net.cells[cid].occupant is None)
            ):
                self.veh_mode[behind] = "SHIFTING"
                cids = [self.bay_cids[r][p + 1], cid]
                steps = self._build_steps(cids, f"{self.fleet} dồn hàng bãi")
                start_mover_fn(
                    self.vehicles[behind],
                    steps,
                    now,
                    (done_event_name, (behind, r, p)),
                    already_at_first_cell=True,
                    keep_last_cell=True,
                )


# ---------------------------------------------------------------------------
# Vehicle State Accounting & Exact Speed-Preserving Compact Trace Recorder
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
    _trace_meta: list[float] = field(default_factory=list)  # cached arc length for exact-speed merging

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
        c0 = 0.0 if t0 < 0.0 else t0
        c1 = horizon_s if t1 > horizon_s else t1
        dur = c1 - c0
        if dur <= 1e-9:
            return
        self.busy_s[state] += dur
        if state == "Blocked":
            ckey = blk_cause or "OTHER"
            self.blocked_by_cause[ckey] = self.blocked_by_cause.get(ckey, 0.0) + dur
        # Fast-path exit for non-traced seeds (80% of multi-seed sweep runs)
        if record_horizon_s <= 0.0 or c0 >= record_horizon_s:
            return

        r1 = record_horizon_s if c1 > record_horizon_s else c1
        sh1_dur = r1 - c0
        if state == "Blocked" and sh1_dur > 1e-9:
            ckey = blk_cause or "OTHER"
            self.sh1_blocked_by_cause[ckey] = self.sh1_blocked_by_cause.get(ckey, 0.0) + sh1_dur
        if sh1_dur < 1e-4:
            return

        st_idx = STATE_TO_IDX[state]
        wpts = pts if pts else [self.home_xy]
        n_pts = len(wpts)
        # Clip endpoint if the interval crosses record_horizon_s mid-motion
        if r1 < c1 - 1e-6 and n_pts == 2:
            frac = sh1_dur / dur
            p0x, p0z = wpts[0]
            p1x, p1z = wpts[1]
            wpts = [(p0x, p0z), (round(p0x + (p1x - p0x) * frac, 2), round(p0z + (p1z - p0z) * frac, 2))]

        if n_pts == 1:
            seg_len = 0.0
        elif n_pts == 2:
            seg_len = math.hypot(wpts[1][0] - wpts[0][0], wpts[1][1] - wpts[0][1])
        else:
            seg_len = 0.0
            for k in range(n_pts - 1):
                seg_len += math.hypot(wpts[k + 1][0] - wpts[k][0], wpts[k + 1][1] - wpts[k][1])

        trace = self.trace
        # Exact speed-preserving compaction for contiguous unblocked travel segments
        if trace and st_idx <= 1 and n_pts == 2 and seg_len > 1e-3:
            last = trace[-1]
            last_len = self._trace_meta[-1]
            if (
                last[2] == st_idx
                and last[4] == cargo_full
                and last[5] == cargo_empty
                and last[6] == note
                and abs(last[1] - c0) <= 1e-5
                and last_len > 1e-3
            ):
                lp = last[3]
                p0x, p0z = wpts[0]
                if abs(lp[-2] - p0x) < 1e-2 and abs(lp[-1] - p0z) < 1e-2:
                    dt_prev = last[1] - last[0]
                    v_prev = last_len / (dt_prev if dt_prev > 1e-6 else 1e-6)
                    v_cur = seg_len / (sh1_dur if sh1_dur > 1e-6 else 1e-6)
                    v_max = v_prev if v_prev >= v_cur else v_cur
                    if abs(v_prev - v_cur) <= 0.015 * v_max:
                        # Drop collinear middle point using squared cross/dot (zero math.hypot)
                        x2, z2 = wpts[1]
                        if len(lp) >= 4:
                            dx1, dz1 = lp[-2] - lp[-4], lp[-1] - lp[-3]
                            dx2, dz2 = x2 - lp[-2], z2 - lp[-1]
                            l1_sq = dx1 * dx1 + dz1 * dz1
                            l2_sq = dx2 * dx2 + dz2 * dz2
                            dot = dx1 * dx2 + dz1 * dz2
                            if l1_sq > 1e-8 and l2_sq > 1e-8 and dot > 0.0:
                                cross = dx1 * dz2 - dz1 * dx2
                                prod = l1_sq * l2_sq
                                if cross * cross < 1e-6 * prod and dot * dot > 0.9801 * prod:
                                    lp[-2] = x2
                                    lp[-1] = z2
                                else:
                                    lp.extend((x2, z2))
                            else:
                                lp.extend((x2, z2))
                        else:
                            lp.extend((x2, z2))
                        last[1] = r1
                        self._trace_meta[-1] = last_len + seg_len
                        return

        # Merge contiguous stationary Blocked intervals at the exact same point
        if (
            trace
            and st_idx == 2
            and n_pts == 1
        ):
            last = trace[-1]
            if (
                last[2] == 2
                and last[4] == cargo_full
                and last[5] == cargo_empty
                and last[6] == note
                and abs(last[1] - c0) <= 1e-5
                and len(last[3]) == 2
                and abs(last[3][0] - wpts[0][0]) < 1e-2
                and abs(last[3][1] - wpts[0][1]) < 1e-2
            ):
                last[1] = r1
                return

        if n_pts == 1:
            flat_pts = [round(wpts[0][0], 2), round(wpts[0][1], 2)]
        elif n_pts == 2:
            flat_pts = [round(wpts[0][0], 2), round(wpts[0][1], 2), round(wpts[1][0], 2), round(wpts[1][1], 2)]
        else:
            flat_pts = [round(coord, 2) for xy in wpts for coord in xy]
        trace.append([c0, r1, st_idx, flat_pts, cargo_full, cargo_empty, note])
        self._trace_meta.append(seg_len)

    def exported_segs(self, note_pool: dict[str, int] | None = None) -> list[list[Any]]:
        """Round timestamps to 0.01 s (~4 mm precision) and optionally intern note strings."""
        out: list[list[Any]] = []
        for s in self.trace:
            if s[1] - s[0] >= 0.02:
                note_val: Any = note_pool.setdefault(s[6], len(note_pool)) if note_pool is not None else s[6]
                out.append([round(s[0], 2), round(s[1], 2), s[2], s[3], s[4], s[5], note_val])
        return out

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
# 3-Layer Production Calendar (Cách B: 5 Working Days Mon-Fri, 07:45-17:15)
#   Layer 1: Production Calendar (per-line breaks: 10:00-10:10, 60-min lunch, 15:00-15:10, 16:41:10-17:15 5S)
#   Layer 2: Supply Schedule (APS T_need_wall per SKU on line's Production Calendar)
#   Layer 3: Transport Schedule Back-Scheduling (T_dispatch_wall = T_need_wall - LeadTime_mode)
# ---------------------------------------------------------------------------
WORKDAY_START_S = 7 * 3600 + 45 * 60  # 07:45:00
WORKDAY_S = 34200.0                    # 07:45:00 -> 17:15:00 = 9.5 h/day
PROD_DAY_S = 27370.0                   # 238 machines x 115 s = 7.6028 h/day
MORNING_BREAK = (8100.0, 8700.0)       # 10:00:00 - 10:10:00 (10 min)
AFTERNOON_BREAK = (26100.0, 26700.0)   # 15:00:00 - 15:10:00 (10 min)
END_OF_DAY_5S = (32170.0, 34200.0)     # 16:41:10 - 17:15:00 (33m 50s 5S/drain)

LUNCH_STAGGERED: dict[str, tuple[float, float]] = {
    "FUSER": (13500.0, 17100.0),           # 11:30 - 12:30
    "CONVEYING ASSY": (14100.0, 17700.0),  # 11:40 - 12:40
    "DLP": (14700.0, 18300.0),             # 11:50 - 12:50
    "IMAGE": (15300.0, 18900.0),           # 12:00 - 13:00
}
LUNCH_SYNC: dict[str, tuple[float, float]] = {
    u: (13500.0, 17100.0) for u in UNITS_ORDER  # All 4 lines 11:30 - 12:30
}


class ProductionCalendar:
    """Exact O(1) bijection between cumulative line production time and 07:45-17:15 wall-clock time."""

    def __init__(self, enabled: bool = False, lunch_mode: str = "sync", n_days: int = 5) -> None:
        self.enabled = enabled
        self.lunch_mode = lunch_mode
        self.n_days = n_days
        self.day_wall_s = WORKDAY_S if enabled else PROD_DAY_S
        self.prod_day_s = PROD_DAY_S
        self.horizon_wall_s = n_days * self.day_wall_s
        self.lunch_by_unit: dict[str, tuple[float, float]] = (
            dict(LUNCH_SYNC) if lunch_mode == "sync" else dict(LUNCH_STAGGERED)
        )
        # Precompute 4 active production segments per day for each line: (wall_start, wall_end, prod_start, prod_end)
        self.active_segs: dict[str, list[tuple[float, float, float, float]]] = {}
        self.breaks_by_unit: dict[str, list[tuple[float, float, str]]] = {}
        for u in UNITS_ORDER:
            ls, le = self.lunch_by_unit[u]
            raw_act = [
                (0.0, MORNING_BREAK[0]),
                (MORNING_BREAK[1], ls),
                (le, AFTERNOON_BREAK[0]),
                (AFTERNOON_BREAK[1], END_OF_DAY_5S[0]),
            ]
            segs = []
            acc = 0.0
            for ws, we in raw_act:
                dur = we - ws
                segs.append((ws, we, acc, acc + dur))
                acc += dur
            assert abs(acc - PROD_DAY_S) < 1e-6, f"Calendar sum mismatch for {u}: {acc}"
            self.active_segs[u] = segs
            self.breaks_by_unit[u] = [
                (MORNING_BREAK[0], MORNING_BREAK[1], "morning_break"),
                (ls, le, "lunch"),
                (AFTERNOON_BREAK[0], AFTERNOON_BREAK[1], "afternoon_break"),
                (END_OF_DAY_5S[0], END_OF_DAY_5S[1], "5s_end"),
            ]

    def prod_to_wall(self, unit: str, prod_s: float) -> float:
        if not self.enabled or prod_s <= 0.0:
            return max(0.0, prod_s)
        day = int((prod_s - 1e-9) // self.prod_day_s)
        rem = prod_s - day * self.prod_day_s
        for ws, we, ps, pe in self.active_segs[unit]:
            if rem <= pe + 1e-9:
                return day * self.day_wall_s + ws + (rem - ps)
        return day * self.day_wall_s + END_OF_DAY_5S[0]

    def wall_to_prod(self, unit: str, wall_s: float) -> float:
        if not self.enabled or wall_s <= 0.0:
            return max(0.0, wall_s)
        day = int(wall_s // self.day_wall_s)
        in_day = wall_s - day * self.day_wall_s
        acc_day = day * self.prod_day_s
        for ws, we, ps, pe in self.active_segs[unit]:
            if in_day < ws:
                return acc_day + ps
            if in_day <= we:
                return acc_day + ps + (in_day - ws)
        return acc_day + self.prod_day_s

    def is_break(self, unit: str, wall_s: float) -> bool:
        if not self.enabled:
            return False
        in_day = wall_s % self.day_wall_s
        for bs, be, _ in self.breaks_by_unit[unit]:
            if bs <= in_day < be:
                return True
        return False

    def to_payload(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "lunch_mode": self.lunch_mode,
            "day_wall_s": self.day_wall_s,
            "prod_day_s": self.prod_day_s,
            "workday_start_s": WORKDAY_START_S,
            "breaks": {
                u: [[s, e, k] for s, e, k in self.breaks_by_unit[u]]
                for u in UNITS_ORDER
            },
            "active_segs": {
                u: [[ws, we, ps, pe] for ws, we, ps, pe in self.active_segs[u]]
                for u in UNITS_ORDER
            },
        }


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
    acr_block_split: tuple[int, int, float] | None = None  # (n_b2, n_b3, b2_share)
    acr_cycle_s: float = 340.0
    include_hancon_supply: bool = True
    # Open Question #2: Conveyor transit 97 s (1-way) vs 194 s (97+97 s) + finite accumulating conveyor capacity
    conv_total_s: float = 194.0
    conv_out_capacity: int = 20  # 4 zones on VirtualExitConveyor spur + 16 zones on East main belt (0.75 m pitch); 0 = unlimited
    # Open Question #3: AGV batching window, PULL different-process rule, Under Table stop, line cycle 100 s/box (điều kiện A32)
    agv_max_batch: int = 3
    agv_batch_window_s: float = 300.0
    agv_load_per_box_s: float = 100.0
    agv_strict_window: bool = True
    agv_different_process_only: bool = True
    agv_separate_under_table: bool = True
    agv_under_table_travel_s: float = 14.0  # part of 100 s/box total (43 + 14 + 43 = 100 s)
    agv_xyz_dwell_s: float = 43.0  # 43 s supply @ STD + 14 s ->Under Table + 43 s collect empty = 100 s/box (điều kiện A32)
    agv_wh_empty_unload_s: float = 0.0  # Empty return included in 100 s/box line+empty spec (A32); passes Point 32 without stop
    agv_charge_s: float = 20.0  # Data!R = 20 s
    agv_rt_delta_m: float = 0.0
    # Open Question #4: CTU steady-state availability & charge time (Excel v2: 25 m/min & 20 s charge)
    ctu_availability: float = 1.0
    ctu_mttr_s: float = 180.0
    ctu_charge_s: float = 20.0  # Data!R = 20 s (vs 30 s RFID map sensitivity)
    ctu_pick_s: float = 13.0
    ctu_swap_s: float = 13.0
    ctu_empty_drop_s: float = 13.0  # CTU drops empty Oricon @ Point 32 (空オリコン 引き取り口)
    ctu_speed_straight_m_s: float = 0.500
    ctu_use_excel_speed: bool = True  # True -> customer Excel v2 speed 25 m/min = 0.4167 m/s (Total纏め!K4)
    # AMM customer spec (điều kiện A33 & Data!Y = 127 s / 1 cellcon total: 35 WH load + 12 lid + 35 collect + 35 supply + 10 WH drop)
    amm_max_batch: int = 5
    amm_open_lid_s: float = 12.0
    amm_lid_per_stop: bool = False
    amm_lid_per_box: bool = True  # True -> 12 s/cellcon so total handling == exact 127 s/cellcon
    amm_collect_empty_s: float = 35.0
    amm_supply_full_s: float = 35.0
    amm_wh_load_per_box_s: float = 35.0
    amm_wh_drop_per_box_s: float = 10.0
    amm_wh_flat_swap_s: float = 0.0
    amm_charge_s: float = 20.0  # Data!S = 20 s
    amm_safety_margin_s: float = 0.0
    amm_two_corridor_cross_m: float = 86.0
    hancon_rack_capacity: int = 96
    # Shared 2.0 m ControlPoint blocking & buffer policy
    enable_blocking: bool = True
    rigid_buffers: bool = False  # True -> legacy alias for rack_policy="rigid_3_2"
    rack_policy: str = "flexible"  # "flexible" (dynamic per-shift) | "three_tier_only" (max 6 CTU / 5 AGV) | "rigid_3_2" (legacy 3 CTU / 2 AGV)
    pull_trigger_mode: str = "box_place"  # "box_place" (Hanazaki: trigger on box placement + fast-SKU buffer) | "box_place_1box" (strict 1 box/SKU) | "legacy_piece" (piece-level ROP)
    init_stock_mode: str = "steady"  # "steady" (PULL ROP), "one_box" (1*qty_box), or "zero" (empty start)
    # 3-Layer Production Calendar (all 4 assembly lines share 1 synced schedule: 10:00, 11:30-12:30, 15:00 paused)
    enable_calendar: bool = False
    lunch_mode: str = "sync"  # "sync" (all 4 lines 11:30-12:30 per customer confirmation) or "staggered"
    record_trace_shift1: bool = False


@dataclass
class LiveSku:
    bom: BomSku
    go_s: float
    back_s: float
    max_boxes: int
    rop_parts: float
    on_hand: float
    lead_time_s: float = 0.0
    scheduled_disp_t: float = float("inf")
    on_order: int = 0
    in_transit_deliv: int = 0
    stockout_events: int = 0
    stockout_s: float = 0.0
    orders_placed: int = 0
    orders_delivered: int = 0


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


def _acr_valid_bay_zs(blk: int, rack_idx: int) -> tuple[int, ...]:
    """Return valid Z bay indices (1..9) for a rack column, skipping Block 2 pillar cutouts at Z=+10.30."""
    if blk == 0 and rack_idx in (3, 7):
        return (1, 2, 3, 6, 7, 8, 9)
    return (1, 2, 3, 4, 5, 6, 7, 8, 9)


# ABC Slotting order across the 16 rack faces per block (Left-Hand-Only ACR):
# Fastest Class-A SKUs take 1-pass NORTH East faces (face=0, LEFT of aisle) closest to conveyor (starting at Lane 9 Rack 8 East face!);
# slot #1 exercises Rack 8 West face (Lane 8, 3-pass) actively so both 1-pass & 3-pass are balanced across high-demand lanes.
ACR_ABC_FACE_SLOTS: tuple[tuple[int, int], ...] = (
    (7, 0),  # Lane 9 (1-pass N, Rack 8 East face — LEFT of aisle)
    (7, 1),  # Lane 8 (3-pass S, Rack 8 West face — RIGHT of aisle)
    (6, 0),  # Lane 8 (1-pass N, Rack 7 East face)
    (5, 0),  # Lane 7 (1-pass N, Rack 6 East face)
    (4, 0),  # Lane 6 (1-pass N, Rack 5 East face)
    (3, 0),  # Lane 4 (1-pass N, Rack 4 East face)
    (2, 0),  # Lane 3 (1-pass N, Rack 3 East face)
    (1, 0),  # Lane 2 (1-pass N, Rack 2 East face)
    (0, 0),  # Lane 1 (1-pass N, Rack 1 East face)
    (6, 1),  # Lane 7 (3-pass S, Rack 7 West face)
    (5, 1),  # Lane 6 (3-pass S, Rack 6 West face)
    (4, 1),  # Lane 5 (3-pass S, Rack 5 West face)
    (3, 1),  # Lane 3 (3-pass S, Rack 4 West face)
    (2, 1),  # Lane 2 (3-pass S, Rack 3 West face)
    (1, 1),  # Lane 1 (3-pass S, Rack 2 West face)
    (0, 1),  # Lane 0 (3-pass S, Rack 1 West face)
)


def _acr_aux_slot(blk: int, job_idx: int) -> tuple[int, int, int]:
    """Deterministic (rack_idx, face, bay_z_idx) for INBOUND / HAN-CON jobs inside blk (0=B2, 1=B3)."""
    rack_idx, face = ACR_ABC_FACE_SLOTS[job_idx % 16]
    vzs = _acr_valid_bay_zs(blk, rack_idx)
    bay_z = vzs[(job_idx // 16) % len(vzs)]
    return (rack_idx, face, bay_z)


def _assign_acr_sku_slots(
    ctu_boms: list[BomSku],
    sku_acr_block: dict[int, int],
) -> dict[int, tuple[int, int, int, int]]:
    """Assign each CTU SKU a deterministic ABC slot (blk, rack_idx, face, bay_z_idx) spreading fast SKUs across all 9 lanes."""
    slots: dict[int, tuple[int, int, int, int]] = {}
    for blk in (0, 1):
        blk_boms = sorted(
            (b for b in ctu_boms if sku_acr_block.get(b.idx, 0) == blk),
            key=lambda x: (-x.boxes_day, x.idx),
        )
        for pos, b in enumerate(blk_boms):
            rack_idx, face = ACR_ABC_FACE_SLOTS[pos % 16]
            vzs = _acr_valid_bay_zs(blk, rack_idx)
            bay_z = vzs[(pos // 16) % len(vzs)]
            slots[b.idx] = (blk, rack_idx, face, bay_z)
    return slots


def _acr_home_coords_and_slots(acr_block_of_idx: list[int]) -> tuple[list[tuple[float, float]], list[int]]:
    """Return exact off-track home coordinates (Row 1 Z=±23.35, Row 2 Z=±27.15 on East half L4..E) and slot index."""
    coords: list[tuple[float, float]] = []
    home_slots: list[int] = []
    blk_cnt = [0, 0]
    n_slots = len(AMS_HOME_SLOTS)
    for blk in acr_block_of_idx:
        slot = blk_cnt[blk]
        blk_cnt[blk] += 1
        home_slots.append(slot)
        hx, h_row, _h_col = AMS_HOME_SLOTS[slot % n_slots]
        if blk == 1:
            zh = AMS_HOME_Z_B3 if h_row == 0 else AMS_HOME_Z2_B3
        else:
            zh = AMS_HOME_Z_B2 if h_row == 0 else AMS_HOME_Z2_B2
        coords.append((hx, zh))
    return coords, home_slots


def _make_home_positions(
    n_acr: int,
    n_ctu: int,
    n_agv: int,
    n_amm: int,
    acr_block_of_idx: list[int] | None = None,
) -> dict[str, list[tuple[float, float]]]:
    if acr_block_of_idx is None:
        n_b2 = (n_acr + 1) // 2
        acr_block_of_idx = [0] * n_b2 + [1] * (n_acr - n_b2)
    acr_pos, _ = _acr_home_coords_and_slots(acr_block_of_idx)
    # CTU sequential FIFO depot bays (9 East->West lanes x 4 bays = 36 slots, clear of amm_home -47.4 & yellow EV -36.0)
    ctu_pos = [
        (CTU_DEPOT_BAY_XS[_ctu_init_slot(i, n_ctu)[1]], CTU_DEPOT_ZS[_ctu_init_slot(i, n_ctu)[0]])
        for i in range(n_ctu)
    ]
    # AGV sequential FIFO staging & parking depot bays (6 West->East lanes x 5 bays = 30 slots, North of Yellow A)
    agv_pos = [
        (AGV_DEPOT_BAY_XS[_agv_init_slot(i, n_agv)[1]], AGV_DEPOT_ZS[_agv_init_slot(i, n_agv)[0]])
        for i in range(n_agv)
    ]
    # AMM off-track staging strictly NORTH of green charging circle A (-49.5, 17.6), matching Total layout.2 (AY123..BB131)
    amm_pos = [
        (round(-47.4, 2), round(9.6 + i * 2.4, 2)) if i < 3 else (round(-45.0 + (i - 3) * 2.1, 2), 19.6)
        for i in range(n_amm)
    ]
    return {"ACR": acr_pos, "CTU": ctu_pos, "AGV": agv_pos, "AMM": amm_pos}


def run_integrated_scenario(
    skus_bom: list[BomSku],
    cfg: SimConfig,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Run integrated 4-fleet DES on 2.0 m ControlPoint network across all seeds."""
    cal = ProductionCalendar(enabled=cfg.enable_calendar, lunch_mode=cfg.lunch_mode, n_days=cfg.n_shifts)
    prod_shift_s = cfg.machines_per_shift * cfg.takt_s
    total_prod_s = cfg.n_shifts * prod_shift_s
    shift_s = cal.day_wall_s
    horizon_s = cal.horizon_wall_s
    total_ticks = cfg.n_shifts * cfg.machines_per_shift

    ctu_boms = [b for b in skus_bom if b.mode == "CTU"]
    sku_acr_block: dict[int, int] = {}
    if cfg.acr_block_split is not None:
        n_b2, n_b3, b2_share = cfg.acr_block_split
        assert n_b2 + n_b3 == cfg.n_acr, "acr_block_split must sum to n_acr"
    else:
        # Real factory physical separation: fixed Block 2 (South) vs Block 3 (North) ACR fleets
        n_b2 = (cfg.n_acr + 1) // 2
        n_b3 = cfg.n_acr - n_b2
        b2_share = (n_b2 / cfg.n_acr) if cfg.n_acr > 0 else 1.0

    tot_b = sum(b.boxes_day for b in ctu_boms)
    hancon_est = 6.0 if (cfg.include_hancon_supply and cfg.acr_block_split is None and n_b3 > 0) else 0.0
    target_b2 = max(0.0, (tot_b + hancon_est) * b2_share - hancon_est) if n_b3 > 0 else tot_b
    target_b3 = max(0.0, tot_b - target_b2)
    cur_b2 = 0.0
    cur_b3 = 0.0
    for b in sorted(ctu_boms, key=lambda x: (-x.boxes_day, x.idx)):
        if n_b3 == 0 or (target_b2 - cur_b2) >= (target_b3 - cur_b3) - 1e-6:
            sku_acr_block[b.idx] = 0
            cur_b2 += b.boxes_day
        else:
            sku_acr_block[b.idx] = 1
            cur_b3 += b.boxes_day
    acr_block_of_idx = [0] * n_b2 + [1] * n_b3
    _, acr_home_slots = _acr_home_coords_and_slots(acr_block_of_idx)
    sku_acr_slot = _assign_acr_sku_slots(ctu_boms, sku_acr_block)

    def leg_time(dist_m: float, corner_m: float) -> float:
        if cfg.ctu_use_excel_speed:
            return dist_m * (60.0 / 25.0)
        return travel_time_split_s(dist_m, cfg.ctu_speed_straight_m_s, corner_m)

    base_s_per_m = (60.0 / 25.0) if cfg.ctu_use_excel_speed else (1.0 / cfg.ctu_speed_straight_m_s)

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
        rec_h = horizon_s if (cfg.record_trace_shift1 and seed_i == 0) else 0.0
        net = ControlPointNetwork(enable_blocking=cfg.enable_blocking)
        homes = _make_home_positions(cfg.n_acr, cfg.n_ctu, cfg.n_agv, cfg.n_amm, acr_block_of_idx=acr_block_of_idx)
        acrs = [VehicleTracker(f"ACR_{i + 1}", "ACR", homes["ACR"][i]) for i in range(cfg.n_acr)]
        ctus = [VehicleTracker(f"CTU_{i + 1}", "CTU", homes["CTU"][i]) for i in range(cfg.n_ctu)]
        agvs = [VehicleTracker(f"AGV_{i + 1}", "AGV", homes["AGV"][i]) for i in range(cfg.n_agv)]
        amms = [VehicleTracker(f"AMM_{i + 1}", "AMM", homes["AMM"][i]) for i in range(cfg.n_amm)]
        veh_offset = {
            "ACR": 0,
            "CTU": cfg.n_acr,
            "AGV": cfg.n_acr + cfg.n_ctu,
            "AMM": cfg.n_acr + cfg.n_ctu + cfg.n_agv,
        }

        # Initialize all 488 SKUs in steady-state (s, Q) renewal phase
        eff_policy = "rigid_3_2" if cfg.rigid_buffers else cfg.rack_policy
        trig_mode = cfg.pull_trigger_mode  # "box_place" (Hanazaki rule) | "box_place_1box" | "legacy_piece"
        live_skus: list[LiveSku] = []
        for b in skus_bom:
            if b.mode == "CTU":
                go_s = leg_time(b.ctu_go_m, 9.0)
                back_s = leg_time(b.ctu_back_m, 11.0)
                base_lt = cfg.acr_cycle_s + cfg.conv_total_s + cfg.ctu_pick_s + go_s + cfg.ctu_swap_s
                if trig_mode in ("box_place", "box_place_1box"):
                    # Agreed customer formula (Excel base lead time + 2 x Takt = +230 s for congestion/errors):
                    #   - Placing a box on workbench starts theoretical stock countdown by Takt 115 s.
                    #   - Triggers +1 box at rop = ceil((base_lt + 2 * takt_s) / takt_s) * usage.
                    trig_lt = base_lt + 2.0 * cfg.takt_s
                    rop_raw = max(b.usage, math.ceil(trig_lt / cfg.takt_s) * b.usage)
                    if trig_mode == "box_place_1box" or rop_raw < b.qty_box:
                        max_b = 1
                        rop = min(max(b.usage, b.qty_box - b.usage), rop_raw)
                        rop_lt_use = min(trig_lt, max(cfg.takt_s, b.sec_per_box - cfg.takt_s))
                        init_h = rng.uniform(min(b.qty_box, rop + b.usage), b.qty_box)
                    else:
                        cap_b = 3 if eff_policy == "rigid_3_2" else (6 if eff_policy == "three_tier_only" else 99)
                        max_b = min(cap_b, math.ceil(rop_raw / b.qty_box) + 1)
                        rop = min(max_b * b.qty_box - b.usage, rop_raw)
                        rop_lt_use = min(trig_lt, (max_b - 1) * b.sec_per_box)
                        hi = min(max_b * b.qty_box, rop + b.qty_box)
                        lo = max(b.usage, min(rop, hi - b.usage))
                        init_h = rng.uniform(lo, hi)
                elif eff_policy == "rigid_3_2":
                    max_b = 3
                    rop_lt_use = base_lt
                    rop = min(max_b * b.qty_box - b.usage, max(b.qty_box, math.ceil(base_lt / cfg.takt_s) * b.usage))
                    hi = min(max_b * b.qty_box, rop + b.qty_box)
                    lo = max(b.usage, min(rop, hi - b.usage))
                    init_h = rng.uniform(lo, hi)
                else:
                    track_pad = 450.0 if cfg.enable_blocking else 0.0
                    avail_pad = 450.0 if cfg.ctu_availability < 0.999 else 0.0
                    # Real physical Block 2/3 split + narrow-aisle 1-ACR lock adds ~0.5 ACR cycle tail vs pooled queue
                    design_lt = base_lt + 3.0 * cfg.acr_cycle_s + track_pad + avail_pad
                    rop_lt = base_lt + 2.0 * cfg.acr_cycle_s + track_pad + avail_pad
                    rop_lt_use = rop_lt
                    rop = math.ceil(rop_lt / cfg.takt_s) * b.usage
                    max_b = max(3, math.ceil(design_lt / b.sec_per_box) + 1)
                    if rop + b.qty_box > max_b * b.qty_box:
                        max_b = math.ceil((rop + b.qty_box) / b.qty_box)
                    if eff_policy == "three_tier_only" and max_b > 6:
                        max_b = 6
                        rop = min(max_b * b.qty_box - b.usage, rop)
                        hi = min(max_b * b.qty_box, rop + b.qty_box)
                        lo = max(b.usage, min(rop, hi - b.usage))
                        init_h = rng.uniform(lo, hi)
                    else:
                        init_h = rng.uniform(rop + 0.05 * b.qty_box, rop + b.qty_box)
            elif b.mode == "AGV":
                go_m = max(40.0, b.agv_go_m - cfg.agv_rt_delta_m / 2.0)
                bk_m = max(40.0, b.agv_back_m - cfg.agv_rt_delta_m / 2.0)
                go_s = leg_time(go_m, 9.0)
                back_s = leg_time(bk_m, 9.0)
                prep_est = cfg.agv_batch_window_s if cfg.agv_max_batch > 1 else cfg.agv_load_per_box_s
                agv_line_op_s = 2.0 * cfg.agv_xyz_dwell_s + (cfg.agv_under_table_travel_s if cfg.agv_separate_under_table else 0.0)
                base_lt = prep_est + go_s + agv_line_op_s
                if trig_mode in ("box_place", "box_place_1box"):
                    trig_lt = base_lt + 2.0 * cfg.takt_s
                    rop_raw = max(b.usage, math.ceil(trig_lt / cfg.takt_s) * b.usage)
                    if trig_mode == "box_place_1box" or rop_raw < b.qty_box:
                        max_b = 1
                        rop = min(max(b.usage, b.qty_box - b.usage), rop_raw)
                        rop_lt_use = min(trig_lt, max(cfg.takt_s, b.sec_per_box - cfg.takt_s))
                        init_h = rng.uniform(min(b.qty_box, rop + b.usage), b.qty_box)
                    else:
                        cap_b = 2 if eff_policy == "rigid_3_2" else (5 if eff_policy == "three_tier_only" else 99)
                        max_b = min(cap_b, math.ceil(rop_raw / b.qty_box) + 1)
                        rop = min(max_b * b.qty_box - b.usage, rop_raw)
                        rop_lt_use = min(trig_lt, (max_b - 1) * b.sec_per_box)
                        hi = min(max_b * b.qty_box, rop + b.qty_box)
                        lo = max(b.usage, min(rop, hi - b.usage))
                        init_h = rng.uniform(lo, hi)
                elif eff_policy == "rigid_3_2":
                    max_b = 2
                    rop_lt_use = base_lt
                    rop = min(max_b * b.qty_box - b.usage, max(b.qty_box, math.ceil(base_lt / cfg.takt_s) * b.usage))
                    hi = min(max_b * b.qty_box, rop + b.qty_box)
                    lo = max(b.usage, min(rop, hi - b.usage))
                    init_h = rng.uniform(lo, hi)
                else:
                    track_pad_g = 350.0 if cfg.enable_blocking else 0.0
                    design_lt = base_lt + prep_est + 550.0 + track_pad_g
                    rop_lt = base_lt + 420.0 + track_pad_g
                    rop_lt_use = rop_lt
                    rop = max(b.qty_box, math.ceil(rop_lt / cfg.takt_s) * b.usage)
                    max_b = max(2, math.ceil(design_lt / b.sec_per_box) + 1)
                    if rop + b.qty_box > max_b * b.qty_box:
                        max_b = math.ceil((rop + b.qty_box) / b.qty_box)
                    if eff_policy == "three_tier_only" and max_b > 5:
                        max_b = 5
                        rop = min(max_b * b.qty_box - b.usage, rop)
                        hi = min(max_b * b.qty_box, rop + b.qty_box)
                        lo = max(b.usage, min(rop, hi - b.usage))
                        init_h = rng.uniform(lo, hi)
                    else:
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
                if trig_mode in ("box_place", "box_place_1box"):
                    trig_lt = base_lt + 2.0 * cfg.takt_s
                    rop_raw = max(b.usage, math.ceil(trig_lt / cfg.takt_s) * b.usage)
                    if trig_mode == "box_place_1box" or rop_raw < b.qty_box:
                        max_b = 1
                        rop = min(max(b.usage, b.qty_box - b.usage), rop_raw)
                        rop_lt_use = min(trig_lt, max(cfg.takt_s, b.sec_per_box - cfg.takt_s))
                        init_h = rng.uniform(min(b.qty_box, rop + b.usage), b.qty_box)
                    else:
                        max_b = math.ceil(rop_raw / b.qty_box) + 1
                        rop = rop_raw
                        rop_lt_use = trig_lt
                        init_h = rng.uniform(rop + 0.05 * b.qty_box, rop + b.qty_box)
                else:
                    rop_lt_use = base_lt + 1200.0
                    rop = max(b.qty_box, math.ceil(rop_lt_use / cfg.takt_s) * b.usage)
                    max_b = max(2, math.ceil((rop + b.qty_box) / b.qty_box))
                    init_h = rng.uniform(rop + 0.05 * b.qty_box, rop + b.qty_box)

            if cfg.init_stock_mode == "zero":
                init_h = 0.0
            elif cfg.init_stock_mode == "one_box":
                init_h = float(b.qty_box)
            if seed_i == 0 and b.part_no in ("3V2L700140", "3V2ND29010", "3V2XC29011", "3V2L712010"):
                key_buffers[b.part_no] = max_b
            live_skus.append(LiveSku(
                bom=b,
                go_s=go_s,
                back_s=back_s,
                max_boxes=max_b,
                rop_parts=rop,
                on_hand=init_h,
                lead_time_s=rop_lt_use,
            ))

        # Event heap: (time_s, seq, kind, payload)
        ev_seq = 0
        pq: list[tuple[float, int, str, Any]] = []

        def push(t: float, kind: str, payload: Any = None) -> None:
            nonlocal ev_seq
            ev_seq += 1
            heapq.heappush(pq, (t, ev_seq, kind, payload))

        # Queues & instrumentation
        acr_queues: list[list[tuple[float, str, int, int | None]]] = [[], []]
        ctu_ready: list[tuple[float, float, str, int, int | None, float]] = []
        agv_pending: dict[str, list[tuple[float, int]]] = {"UPPER": [], "LOWER": []}
        agv_staging: list[dict[str, Any]] = []
        amm_pending: list[tuple[float, float, int]] = []

        depot_s_per_m = max(base_s_per_m, DEPOT_STEP_S_PER_M)
        ctu_depot = DepotQueueManager(
            net, "CTU", ctus, net.ctu_en_cids, net.ctu_bay_cids, net.ctu_ex_cids,
            net.by_name["WH_RET_EV_10"], _ctu_init_slot, min_active_lanes=3, step_s_per_m=depot_s_per_m,
        )
        agv_depot = DepotQueueManager(
            net, "AGV", agvs, net.agv_en_cids, net.agv_bay_cids, net.agv_ex_cids,
            net.by_name["AGV_CHARGE_A"], _agv_init_slot, min_active_lanes=AGV_DEPOT_ROWS, step_s_per_m=depot_s_per_m,
        )

        # WCS narrow-aisle lock: enforces max 1 active ACR per isolated rack lane (Lanes 0..8)
        # Prevents both opposite-direction deadlocks AND same-direction trailing waits behind a lifting ACR
        acr_aisle_lock: dict[tuple[int, int], list[Any]] = {
            (blk, ln): ["", 0] for blk in (0, 1) for ln in range(10)
        }
        conv_out_count = 0
        conv_out_peak = 0
        conv_pt1_peak = 0
        conv_out_full_events = 0
        conv_out_block_s = 0.0
        conv_out_waiters: deque[tuple[ActiveMover, float]] = deque()
        unit_idx_map = {u: i for i, u in enumerate(UNITS_ORDER)}
        st_code_of_sku = [unit_idx_map[b.unit] * 20 + (b.std_num - 1) for b in skus_bom]
        conv_items: list[list[int]] = []  # [kind, t_enter_ds, t_arr_ds, t_exit_ds, ref_id]
        v_swaps: list[list[int]] = []     # [kind, t_start_ds, t_end_ds, st_code, veh_gidx]
        op_swaps: list[list[int]] = []    # [mode_id, t_ds, st_code]

        lead_times: dict[str, list[float]] = {"CTU": [], "AGV": [], "AMM": []}
        inbound_completed = 0
        hancon_supplied = 0
        cellcon_consumed_since_hancon = 0
        cellcon_empty_buf = {"P": 0, "S": 0}
        hancon_sorted_full = {"P": 0, "S": 0}
        hancon_baffa_recycled = 0
        hancon_rack_level = cfg.hancon_rack_capacity
        hancon_rack_min = cfg.hancon_rack_capacity

        max_batch_seen = {"ACR": 0, "CTU": 0, "AGV": 0, "AMM": 0}
        agv_same_process_violations = 0
        agv_under_table_stops = 0
        agv_sequence_violations = 0
        amm_sequence_violations = 0
        amm_lower_tray_used = 0
        first_stop_s: float | None = None
        first_stop_info: str = ""
        stockout_events_log: list[dict[str, Any]] = []
        inv_sku_cfg: list[list[Any]] = (
            [[round(sk.rop_parts, 2), int(sk.max_boxes), round(sk.on_hand, 2)] for sk in live_skus]
            if rec_h > 0.0
            else []
        )
        inv_orders: list[list[Any]] = []
        inv_dispatches: list[list[Any]] = []
        inv_deliveries: list[list[Any]] = []
        inv_stockouts: list[list[Any]] = []
        pre_dispatches_in_breaks = 0
        first_deliv_t: list[float | None] = [None] * len(live_skus)
        day1_line_blocked_ticks: dict[str, int] = {u: 0 for u in UNITS_ORDER}
        day1_stops_total = 0
        day2to5_stops_total = 0
        skus_by_unit: dict[str, list[LiveSku]] = {u: [] for u in UNITS_ORDER}
        for sk in live_skus:
            skus_by_unit[sk.bom.unit].append(sk)

        est_ctu_cycle = 813.0
        if cfg.ctu_availability >= 0.9999:
            ctu_fail_prob = 0.0
            ctu_eff_mttr = 0.0
        elif cfg.ctu_availability <= 0.30:
            ctu_fail_prob = 8.0 / 11.0
            ctu_eff_mttr = 360.0
        else:
            raw_ratio = (1.0 - cfg.ctu_availability) / cfg.ctu_availability
            ctu_fail_prob = min(0.55, raw_ratio * est_ctu_cycle / cfg.ctu_mttr_s)
            ctu_eff_mttr = (raw_ratio * est_ctu_cycle) / ctu_fail_prob

        # Schedule ACR Inbound putaway arrivals
        if cfg.inbound_boxes_per_shift > 0 and cfg.n_acr > 0:
            total_in = round(cfg.inbound_boxes_per_shift * cfg.n_shifts)
            per_shift_in = round(cfg.inbound_boxes_per_shift)
            idx_in = 0
            for sh in range(cfg.n_shifts):
                base_t = sh * shift_s
                count_sh = per_shift_in if sh < cfg.n_shifts - 1 else max(0, total_in - idx_in)
                for k in range(count_sh):
                    if cfg.inbound_pattern == "two_wave_peak":
                        u = rng.random()
                        if u < 0.35:
                            off = rng.uniform(1800.0, 7200.0)
                        elif u < 0.70:
                            off = rng.uniform(14400.0, 19800.0)
                        else:
                            off = rng.uniform(0.0, shift_s - 60.0)
                    else:
                        step_in = shift_s / max(1, count_sh)
                        off = (k + 0.5) * step_in
                    if n_b3 == 0:
                        blk = 0
                    else:
                        blk = 0 if (int((idx_in + 1) * b2_share + 1e-9) > int(idx_in * b2_share + 1e-9)) else 1
                    push(base_t + off, "INBOUND_ARRIVE", (blk, idx_in))
                    idx_in += 1

        # ---- ControlPointNetwork Event-Driven Mover Engine ----
        def try_wake_cell(cid: int, now: float) -> None:
            c = net.cells[cid]
            while c.waiters:
                if net.enable_blocking and c.occupant is not None:
                    return
                chosen_i: int | None = None
                if c.is_crossing:
                    # Priority 1: return-draining vehicles clearing the workshop loop
                    for wi, w in enumerate(c.waiters):
                        if w.is_return_priority and net.can_enter(w, cid, w.step_idx + 1):
                            chosen_i = wi
                            break
                if chosen_i is None:
                    for wi, w in enumerate(c.waiters):
                        if net.can_enter(w, cid, w.step_idx + 1):
                            chosen_i = wi
                            break
                if chosen_i is None:
                    return
                if chosen_i == 0:
                    w = c.waiters.popleft()
                else:
                    del_list = list(c.waiters)
                    w = del_list.pop(chosen_i)
                    c.waiters = deque(del_list)
                w.waiting_on_cid = None
                attempt_enter(w, w.step_idx + 1, now)
                if net.enable_blocking:
                    return

        def release_cell(cid: int, mover: ActiveMover, now: float) -> None:
            c = net.cells[cid]
            if net.enable_blocking and c.occupant is mover:
                c.occupant = None
            try_wake_cell(cid, now)
            for xcid in net.crossing_watchers.get(cid, ()):
                try_wake_cell(xcid, now)

        def run_dwell_or_advance(mover: ActiveMover, now: float) -> None:
            nonlocal conv_out_count, conv_out_peak
            step = mover.steps[mover.step_idx]
            dwells = step["dwells"]
            if mover.dwell_idx < len(dwells):
                dur, d_state, dfull, dempty, dnote, demit, dcause, doff_x = dwells[mover.dwell_idx]
                if dcause == "CONV_OUT_GATE":
                    if net.enable_blocking and cfg.conv_out_capacity > 0 and conv_out_count >= cfg.conv_out_capacity:
                        conv_out_waiters.append((mover, now))
                        return
                    conv_out_count += 1
                    if conv_out_count > conv_out_peak:
                        conv_out_peak = conv_out_count
                    dcause = ""
                elif dcause.startswith("CONV_AT:"):
                    arr_t = float(dcause[8:])
                    if now < arr_t - 1e-6:
                        assert mover.curr_cell is not None
                        c_wait = net.cells[mover.curr_cell]
                        mover.tracker.add_interval(now, arr_t, "LoadUnload", horizon_s, rec_h, [(c_wait.x, c_wait.z)], 0, 0, "Wait Oricon @1")
                        push(arr_t, "MOVER_DWELL_NEXT", mover)
                        return
                    dcause = ""
                mover.dwell_idx += 1
                assert mover.curr_cell is not None
                c = net.cells[mover.curr_cell]
                pt = (round(c.x + doff_x, 2), c.z)
                pts_d = [(c.x, c.z), pt] if (doff_x != 0.0 and d_state in ("LoadedTravel", "EmptyTravel")) else [pt]
                mover.tracker.add_interval(now, now + dur, d_state, horizon_s, rec_h, pts_d, dfull, dempty, dnote, blk_cause=dcause)
                if demit is not None:
                    push(now + dur, demit[0], demit[1])
                push(now + dur, "MOVER_DWELL_NEXT", mover)
                return
            next_idx = mover.step_idx + 1
            if next_idx >= len(mover.steps):
                last_cid = mover.curr_cell
                mover.curr_cell = None
                net.active_movers.discard(mover)
                if not mover.keep_last_cell:
                    mover.tracker.available_at = now
                    if last_cid is not None:
                        release_cell(last_cid, mover, now)
                push(now, mover.done_event[0], mover.done_event[1])
                return
            attempt_enter(mover, next_idx, now)

        def attempt_enter(mover: ActiveMover, next_idx: int, now: float) -> None:
            step = mover.steps[next_idx]
            target_cid = step["cid"]
            target_cell = net.cells[target_cid]
            if net.can_enter(mover, target_cid, next_idx):
                if mover.blocked_since is not None:
                    blk_dur = now - mover.blocked_since
                    mover.tracker.add_interval(
                        mover.blocked_since, now, "Blocked", horizon_s, rec_h,
                        [mover.blocked_pos], mover.blocked_full, mover.blocked_empty,
                        f"{mover.blocked_cause} wait", blk_cause=mover.blocked_cause,
                    )
                    target_cell.total_block_s += blk_dur
                    if blk_dur > target_cell.max_block_s:
                        target_cell.max_block_s = blk_dur
                    mover.blocked_since = None
                    mover.waiting_on_cid = None
                if net.enable_blocking:
                    target_cell.occupant = mover
                if target_cell.is_door_out or target_cell.is_door_ret:
                    target_cell.passages += 1
                    target_cell.passage_times.append(now)
                if mover.curr_cell is None:
                    mover.curr_cell = target_cid
                    mover.step_idx = next_idx
                    mover.dwell_idx = 0
                    run_dwell_or_advance(mover, now)
                else:
                    prev_cid = mover.curr_cell
                    prev_cell = net.cells[prev_cid]
                    t_s = step["travel_s"]
                    mover.tracker.add_interval(
                        now, now + t_s, step["state"], horizon_s, rec_h,
                        [(prev_cell.x, prev_cell.z), (target_cell.x, target_cell.z)],
                        step["full"], step["empty"], step["note"],
                    )
                    push(now + t_s, "MOVER_ARRIVE", (mover, prev_cid, target_cid, next_idx))
            else:
                if mover.blocked_since is None:
                    mover.blocked_since = now
                    if mover.curr_cell is not None:
                        cc = net.cells[mover.curr_cell]
                        mover.blocked_pos = (cc.x, cc.z)
                    else:
                        mover.blocked_pos = mover.tracker.home_xy
                    mover.blocked_cause = target_cell.cause
                    mover.blocked_full = step["full"]
                    mover.blocked_empty = step["empty"]
                    mover.is_return_priority = step.get("ret_prio", False)
                if mover.waiting_on_cid != target_cid:
                    mover.waiting_on_cid = target_cid
                    target_cell.waiters.append(mover)

        def start_mover(
            v: VehicleTracker,
            steps: list[dict[str, Any]],
            now: float,
            done_event: tuple[str, Any],
            already_at_first_cell: bool = False,
            keep_last_cell: bool = False,
        ) -> None:
            v.available_at = float("inf")
            m = ActiveMover(v, steps, done_event, keep_last_cell=keep_last_cell)
            net.active_movers.add(m)
            if already_at_first_cell:
                first_cid = steps[0]["cid"]
                if net.enable_blocking:
                    net.cells[first_cid].occupant = m
                m.curr_cell = first_cid
                m.step_idx = 0
                m.dwell_idx = 0
                run_dwell_or_advance(m, now)
            else:
                attempt_enter(m, 0, now)

        def build_scaled_steps(
            seq: list[int],
            first_stop_idx: int,
            last_stop_idx: int,
            target_go_s: float,
            target_back_s: float,
            dwells_by_idx: dict[int, list[tuple[Any, ...]]],
            cargo_by_idx: list[tuple[str, int, int, str]],
            ret_prio_indices: set[int] | None = None,
            go_start_idx: int = 0,
        ) -> list[dict[str, Any]]:
            """Build cell-by-cell steps preserving exact 25 m/min inside lines/depots and matching Excel v2 go_s/back_s."""
            n_seq = len(seq)
            dist_fn = net.dist
            is_line = net.cell_is_line
            base_ts = [0.0] * n_seq
            line_go = 0.0
            ext_go = 0.0
            line_bk = 0.0
            ext_bk = 0.0
            for k in range(1, n_seq):
                bt = dist_fn(seq[k - 1], seq[k]) * base_s_per_m
                base_ts[k] = bt
                if go_start_idx < k <= first_stop_idx:
                    if is_line[seq[k]]:
                        line_go += bt
                    else:
                        ext_go += bt
                elif k > last_stop_idx:
                    if is_line[seq[k]]:
                        line_bk += bt
                    else:
                        ext_bk += bt

            go_scale = min(1.85, max(0.55, (target_go_s - line_go) / ext_go)) if ext_go > 1e-6 else 1.0
            bk_scale = min(1.85, max(0.55, (target_back_s - line_bk) / ext_bk)) if ext_bk > 1e-6 else 1.0

            rprio = ret_prio_indices
            steps: list[dict[str, Any]] = []
            append_step = steps.append
            get_dwells = dwells_by_idx.get
            for k in range(n_seq):
                cid = seq[k]
                st_str, fc, ec, note_str = cargo_by_idx[k]
                if k == 0:
                    ts = 0.0
                elif k <= go_start_idx:
                    ts = base_ts[k]
                elif k <= first_stop_idx:
                    ts = base_ts[k] if is_line[cid] else base_ts[k] * go_scale
                elif k <= last_stop_idx:
                    ts = base_ts[k]
                else:
                    ts = base_ts[k] if is_line[cid] else base_ts[k] * bk_scale
                append_step({
                    "cid": cid,
                    "travel_s": ts if ts > 0.0 else 0.0,
                    "state": st_str,
                    "full": fc,
                    "empty": ec,
                    "note": note_str,
                    "dwells": get_dwells(k, ()),
                    "ret_prio": (cid is not None and rprio is not None and k in rprio),
                })
            return steps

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

        # ---- ACR Dispatch (Strict 1-Way Left-Hand-Only ControlPoint Network per Block) ----
        acr_s_per_m = 1.0 / ACR_SPEED_M_S

        def wake_conv_out_waiter(now: float) -> None:
            nonlocal conv_out_full_events, conv_out_block_s
            while conv_out_waiters and (cfg.conv_out_capacity <= 0 or conv_out_count < cfg.conv_out_capacity):
                wmover, wait_since = conv_out_waiters.popleft()
                blk_dur = max(0.0, now - wait_since)
                conv_out_full_events += 1
                conv_out_block_s += blk_dur
                if blk_dur > 1e-9 and wmover.curr_cell is not None:
                    wc = net.cells[wmover.curr_cell]
                    wdwell = wmover.steps[wmover.step_idx]["dwells"][wmover.dwell_idx]
                    wmover.tracker.add_interval(
                        wait_since, now, "Blocked", horizon_s, rec_h,
                        [(wc.x, wc.z)], wdwell[2], wdwell[3], "Outbound conveyor full", blk_cause="CONV_OUT_FULL",
                    )
                run_dwell_or_advance(wmover, now)

        def _acr_target_for_job(blk: int, job_type: str, sidx: int) -> tuple[int, int, int, int, str]:
            """Return (rack_idx, face, bay_z_idx, lane, needed_dir) for an ACR job."""
            if job_type == "OUTBOUND":
                _, rack_idx, face, bay_z_idx = sku_acr_slot[sidx]
            else:
                rack_idx, face, bay_z_idx = _acr_aux_slot(blk, sidx)
            lane = acr_lane_for_face(rack_idx, face)
            return rack_idx, face, bay_z_idx, lane, ("N" if face == 0 else "S")

        def _pick_acr_job_idx(blk: int, q: list[tuple[float, str, int, int | None]]) -> int | None:
            """WCS narrow-aisle EDF urgency picker: max 1 active ACR per rack lane (0..8), accounting for in-flight boxes."""
            q_cnt_by_sku: dict[int, int] = {}
            for _, jt, si, _ in q:
                if jt == "OUTBOUND":
                    q_cnt_by_sku[si] = q_cnt_by_sku.get(si, 0) + 1
            seen_sku: set[int] = set()
            best_key: tuple[int, float] | None = None
            best_i: int | None = None
            for i, (rq, jt, sidx, _) in enumerate(q):
                _, _, _, lane, _needed_dir = _acr_target_for_job(blk, jt, sidx)
                _, cnt = acr_aisle_lock[(blk, lane)]
                if cnt > 0:
                    continue  # Narrow rack aisle currently occupied by a lifting ACR -> skip to free aisle
                if jt == "OUTBOUND":
                    if sidx in seen_sku:
                        continue  # Always serve earliest queued order of this SKU first
                    seen_sku.add(sidx)
                    sk = live_skus[sidx]
                    past_acr = max(0, sk.on_order - q_cnt_by_sku.get(sidx, 1))
                    eff_parts = sk.on_hand + past_acr * sk.bom.qty_box
                    urg = (eff_parts / sk.bom.usage) * cfg.takt_s - sk.go_s
                    key = (0, urg)
                elif jt == "HANCON":
                    key = (1, rq)
                else:
                    key = (2, rq)
                if best_key is None or key < best_key:
                    best_key = key
                    best_i = i
            return best_i

        def try_dispatch_acr(now: float) -> None:
            for blk in (0, 1):
                q = acr_queues[blk]
                while q:
                    vid = find_free_vehicle(acrs, now, allowed_blk=blk)
                    if vid is None:
                        break
                    pick_i = _pick_acr_job_idx(blk, q)
                    if pick_i is None:
                        break
                    req_t, job_type, sidx, in_cidx = q.pop(pick_i)
                    v = acrs[vid]
                    v.trips += 1
                    v.boxes += 1
                    max_batch_seen["ACR"] = max(max_batch_seen["ACR"], 1)

                    rack_idx, face, bay_z_idx, lane, needed_dir = _acr_target_for_job(blk, job_type, sidx)
                    lk = acr_aisle_lock[(blk, lane)]
                    lk[0] = needed_dir
                    lk[1] += 1

                    is_inb = job_type == "INBOUND"
                    do_charge = (v.trips % 3 == 0)
                    seq, meta = net.build_acr_route_cells(
                        blk, rack_idx, face, bay_z_idx, is_inb, acr_home_slots[vid], charge_trip=do_charge,
                    )
                    bay_idx = meta["bay_idx"]
                    port_idx = meta["port_idx"]
                    charge_idx = meta["charge_idx"]
                    aisle_exit_idx = meta["aisle_exit_idx"]
                    turn1_idx = meta["turn1_idx"]
                    turn2_idx = meta["turn2_idx"]
                    needs_turn = bool(meta["needs_turnaround"])

                    n_seq = len(seq)
                    travel_ts = [0.0] * n_seq
                    total_travel_s = 0.0
                    for k in range(1, n_seq):
                        dt = net.dist(seq[k - 1], seq[k]) * acr_s_per_m
                        travel_ts[k] = dt
                        total_travel_s += dt

                    port_dwell = min(ACR_PORT_DWELL_S, cfg.acr_cycle_s * 0.25)
                    charge_dwell = ACR_OPP_CHARGE_S if charge_idx is not None else 0.0
                    turn_total_s = (2.0 * ACR_TURN_180_S) if needs_turn else 0.0
                    rem_cycle = max(45.0, cfg.acr_cycle_s - total_travel_s - port_dwell - charge_dwell - turn_total_s)
                    # Realistic narrow-aisle shelf lift/put (<= 125 s) so ACR frees the narrow aisle promptly,
                    # while remaining Excel 340 s cycle turnaround runs off-track at Home bay (exact 340 s utilization)
                    shelf_dwell = min(125.0, rem_cycle)
                    home_sync_dwell = max(0.0, rem_cycle - shelf_dwell)
                    b_lbl = "B3" if blk == 1 else "B2"

                    if is_inb:
                        tag = f"IN#{sidx}"
                        dwells_map: dict[int, list[tuple[Any, ...]]] = {
                            port_idx: [(port_dwell, "LoadUnload", 1, 0, f"{tag} pick @Enter", None, "", 0.0)],
                            bay_idx: [(shelf_dwell, "LoadUnload", 1, 0, f"{tag} put R{rack_idx + 1}", None, "", 0.0)],
                        }
                        if needs_turn and turn1_idx is not None:
                            dwells_map[turn1_idx] = [(ACR_TURN_180_S, "LoadedTravel", 1, 0, "Turn 180° N→S", None, "", 0.0)]
                        if needs_turn and turn2_idx is not None:
                            dwells_map[turn2_idx] = [(ACR_TURN_180_S, "EmptyTravel", 0, 0, "Turn 180° S→N", None, "", 0.0)]
                        if charge_idx is not None:
                            dwells_map[charge_idx] = [(charge_dwell, "Charging", 0, 0, f"Charge {charge_dwell:.0f}s @ACR {b_lbl}", None, "", 0.0)]
                        if home_sync_dwell > 0.5:
                            dwells_map[n_seq - 1] = [(home_sync_dwell, "LoadUnload", 0, 0, "WCS turnaround", None, "", 0.0)]
                        steps: list[dict[str, Any]] = []
                        for k in range(n_seq):
                            if k <= port_idx:
                                st_s, fc, ec, nt = "EmptyTravel", 0, 0, f"{tag}→Enter"
                            elif k <= bay_idx:
                                st_s, fc, ec, nt = "LoadedTravel", 1, 0, f"{tag}→R{rack_idx + 1}"
                            else:
                                st_s, fc, ec, nt = "EmptyTravel", 0, 0, f"{tag}→Home"
                            ev_arr = None
                            if k == port_idx and in_cidx is not None:
                                ev_arr = ("INBOUND_PICKED", in_cidx)
                            elif aisle_exit_idx is not None and k == aisle_exit_idx:
                                ev_arr = ("ACR_AISLE_EXIT", (blk, lane))
                            steps.append({
                                "cid": seq[k],
                                "travel_s": travel_ts[k],
                                "state": st_s,
                                "full": fc,
                                "empty": ec,
                                "note": nt,
                                "dwells": dwells_map.get(k, ()),
                                "ret_prio": False,
                                "on_arrive": ev_arr,
                            })
                        start_mover(v, steps, now, ("INBOUND_DONE", vid))
                    else:
                        if rec_h > 0.0 and job_type == "OUTBOUND" and now <= rec_h:
                            inv_dispatches.append([round(now, 1), sidx, veh_offset["ACR"] + vid, 0])
                        tag = f"HANC#{sidx}" if job_type == "HANCON" else live_skus[sidx].bom.part_no
                        dwells_map = {
                            bay_idx: [(shelf_dwell, "LoadUnload", 1, 0, f"{tag} lift R{rack_idx + 1}", None, "", 0.0)],
                            port_idx: [(port_dwell, "LoadUnload", 1, 0, f"{tag} drop @Exit", ("ACR_CONV_DROP", (blk, req_t, job_type, sidx)), "CONV_OUT_GATE", 0.0)],
                        }
                        if needs_turn and turn1_idx is not None:
                            dwells_map[turn1_idx] = [(ACR_TURN_180_S, "EmptyTravel", 0, 0, "Turn 180° N→S", None, "", 0.0)]
                        if needs_turn and turn2_idx is not None:
                            dwells_map[turn2_idx] = [(ACR_TURN_180_S, "LoadedTravel", 1, 0, "Turn 180° S→N", None, "", 0.0)]
                        if charge_idx is not None:
                            dwells_map[charge_idx] = [(charge_dwell, "Charging", 0, 0, f"Charge {charge_dwell:.0f}s @ACR {b_lbl}", None, "", 0.0)]
                        if home_sync_dwell > 0.5:
                            dwells_map[n_seq - 1] = [(home_sync_dwell, "LoadUnload", 0, 0, "WCS turnaround", None, "", 0.0)]
                        steps = []
                        for k in range(n_seq):
                            if k <= bay_idx:
                                st_s, fc, ec, nt = "EmptyTravel", 0, 0, f"{tag}→R{rack_idx + 1}"
                            elif k <= port_idx:
                                st_s, fc, ec, nt = "LoadedTravel", 1, 0, f"{tag}→Exit"
                            else:
                                st_s, fc, ec, nt = "EmptyTravel", 0, 0, f"{tag}→Home"
                            ev_arr = ("ACR_AISLE_EXIT", (blk, lane)) if (aisle_exit_idx is not None and k == aisle_exit_idx) else None
                            steps.append({
                                "cid": seq[k],
                                "travel_s": travel_ts[k],
                                "state": st_s,
                                "full": fc,
                                "empty": ec,
                                "note": nt,
                                "dwells": dwells_map.get(k, ()),
                                "ret_prio": False,
                                "on_arrive": ev_arr,
                            })
                        start_mover(v, steps, now, ("ACR_RETURNED", vid))

        # ---- CTU Dispatch (Strict 1-to-1 + Sequential FIFO Depot on 2.0 m ControlPoint Network) ----
        def try_dispatch_ctu(now: float) -> None:
            while ctu_ready:
                picked = ctu_depot.pick_head_vehicle(now)
                if picked is None:
                    break
                vid, depot_lane = picked

                def _urgency(item: tuple[float, float, str, int, int | None, float]) -> float:
                    _, _rq, _jt, si, _ci, _rt = item
                    sk = live_skus[si]
                    eff_parts = sk.on_hand + sk.in_transit_deliv * sk.bom.qty_box
                    return (eff_parts / sk.bom.usage) * cfg.takt_s - sk.go_s

                best_pos = min(range(len(ctu_ready)), key=lambda i: _urgency(ctu_ready[i]))
                _, req_t, job_type, sidx, out_cidx, conv_ready_t = ctu_ready.pop(best_pos)
                ctu_depot.mark_departing(vid)
                v = ctus[vid]
                v.trips += 1
                v.boxes += 1
                max_batch_seen["CTU"] = max(max_batch_seen["CTU"], 1)

                sk = live_skus[sidx]
                sk.in_transit_deliv += 1
                ctu_gv = veh_offset["CTU"] + vid
                if rec_h > 0.0 and now <= rec_h:
                    inv_dispatches.append([round(now, 1), sidx, ctu_gv, 1])
                u, sn = sk.bom.unit, sk.bom.std_num
                seq, stop_pos = net.build_route_cells("CTU", [(sk.bom.corridor, [(u, sn)])], depot_lane=depot_lane)
                chg_idx = seq.index(net.by_name["CTU_CHARGE_C"])
                pt1_idx = seq.index(net.by_name["PT1_PICKUP"])
                st_idx = stop_pos[(0, u, sn)]
                pt32_idx = seq.index(net.by_name["PT32_EMPTY"])
                xing_amm_idx = seq.index(net.by_name["XING_AMM"])

                down_s = 0.0
                down_on_line = False
                if ctu_fail_prob > 0.0 and rng.random() < ctu_fail_prob:
                    v.breakdowns += 1
                    down_s = rng.uniform(0.65, 1.35) * ctu_eff_mttr
                    # Realistic spatial split: 45% occur on-track inside line aisle (blocking trailing vehicles),
                    # 55% occur at warehouse staging / RFID / battery reset off-track before entering the main loop.
                    down_on_line = rng.random() < 0.45

                dwells_map: dict[int, list[tuple[Any, ...]]] = {
                    pt1_idx: [(cfg.ctu_pick_s, "LoadUnload", 1, 0, f"{sk.bom.part_no} pick", ("CONV_PICKED", out_cidx), f"CONV_AT:{conv_ready_t:.3f}", 0.0)],
                    st_idx: [],
                    pt32_idx: [(cfg.ctu_empty_drop_s, "LoadUnload", 0, 1, "Drop empty Oricon @ 32", ("PT32_EMPTY_DROP", sidx), "", 0.0)],
                }
                if cfg.ctu_charge_s > 0.0:
                    dwells_map[chg_idx] = [(cfg.ctu_charge_s, "Charging", 0, 0, f"Charge {cfg.ctu_charge_s:.0f}s @C", None, "", 0.0)]
                if down_s > 0.0 and not down_on_line:
                    # Off-track warehouse/staging minor fault recovery right at the CTU's current front depot bay
                    dwells_map[0] = [(down_s, "Blocked", 0, 0, f"CTU staging reset {down_s:.0f}s", None, "CTU_MINOR_STOP", 0.0)]
                if down_s > 0.0 and down_on_line:
                    dwells_map[st_idx].append((down_s, "Blocked", 1, 0, f"CTU minor stop {down_s:.0f}s", None, "CTU_MINOR_STOP", 0.0))
                dwells_map[st_idx].append((cfg.ctu_swap_s, "LoadUnload", 1, 1, f"Swap 1-1 @ {u} {sk.bom.std}", ("SKU_DELIVER", (req_t, sidx, "CTU", ctu_gv)), "", 0.0))

                cargo_list = []
                for k in range(len(seq)):
                    if k < pt1_idx:
                        cargo_list.append(("EmptyTravel", 0, 0, "Bãi→C→1"))
                    elif k <= st_idx:
                        cargo_list.append(("LoadedTravel", 1, 0, f"→{u} {sk.bom.std}"))
                    elif k <= pt32_idx:
                        cargo_list.append(("EmptyTravel", 0, 1, f"Ret {u}→32"))
                    else:
                        cargo_list.append(("EmptyTravel", 0, 0, "→Bãi chờ CTU"))
                # Full Depot->C->Pt1->STD matches Excel go_s (no double-count of warehouse loop);
                # STD->Pt32->DepotEntry subtracts ~42 s in-depot maneuvering/shift travel so total round-trip matches Excel back_s.
                target_bk_s = max(60.0, sk.back_s - 42.0)
                steps = build_scaled_steps(
                    seq, st_idx, st_idx, sk.go_s, target_bk_s,
                    dwells_map, cargo_list, ret_prio_indices={xing_amm_idx}, go_start_idx=0,
                )
                start_mover(
                    v, steps, now, ("CTU_DEPOT_ENTER", vid),
                    already_at_first_cell=True, keep_last_cell=True,
                )

        # ---- AGV Staging & Dispatch (Max 3 Distinct Processes, 100 s/box Line Dwell on 2.0 m Track) ----
        def _agv_urgency(sidx: int) -> float:
            sk = live_skus[sidx]
            eff_parts = sk.on_hand + sk.in_transit_deliv * sk.bom.qty_box
            return (eff_parts / sk.bom.usage) * cfg.takt_s - sk.go_s

        def assign_agv_pending(now: float) -> None:
            for corr in ("UPPER", "LOWER"):
                if len(agv_pending[corr]) > 1:
                    agv_pending[corr].sort(key=lambda item: (_agv_urgency(item[1]), item[0]))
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
                    live_skus[sidx].in_transit_deliv += 1
                    v = agvs[st["vid"]]
                    bay_xy = st["bay_xy"]
                    if cand_start > st["loader_free"] + 1e-9:
                        v.add_interval(st["loader_free"], cand_start, "Blocked", horizon_s, rec_h, [bay_xy], len(st["items"]), 0, "Wait batch window", blk_cause="AGV_BATCH_WAIT")
                    v.add_interval(cand_start, cand_done, "LoadUnload", horizon_s, rec_h, [bay_xy], len(st["items"]) + 1, 0, f"Pick+Scan {live_skus[sidx].bom.part_no}")
                    if rec_h > 0.0 and cand_start <= rec_h:
                        inv_dispatches.append([round(cand_start, 1), sidx, veh_offset["AGV"] + st["vid"], 1])
                    st["items"].append((req_t, sidx))
                    used_procs.add(proc_key)
                    st["loader_free"] = cand_done
                    if len(st["items"]) == cfg.agv_max_batch:
                        st["depart_t"] = cand_done
                        push(cand_done, "AGV_DEPART", st["id"])
                    elif cand_done > st["depart_t"]:
                        st["depart_t"] = cand_done
                        push(cand_done, "AGV_DEPART", st["id"])

            while True:
                picked = agv_depot.pick_head_vehicle(now)
                if picked is None:
                    break
                candidates = []
                for corr in ("UPPER", "LOWER"):
                    if agv_pending[corr]:
                        candidates.append((_agv_urgency(agv_pending[corr][0][1]), agv_pending[corr][0][0], corr))
                if not candidates:
                    break
                candidates.sort()
                _, _, corr = candidates[0]
                vid, depot_lane = picked
                _, bay_xy = agv_depot.mark_staging(vid)
                v = agvs[vid]
                req_t, sidx = agv_pending[corr].pop(0)
                live_skus[sidx].in_transit_deliv += 1
                proc_key = (live_skus[sidx].bom.unit, live_skus[sidx].bom.process_k)
                load_end = now + cfg.agv_load_per_box_s
                v.add_interval(now, load_end, "LoadUnload", horizon_s, rec_h, [bay_xy], 1, 0, f"Pick+Scan {live_skus[sidx].bom.part_no}")
                if rec_h > 0.0 and now <= rec_h:
                    inv_dispatches.append([round(now, 1), sidx, veh_offset["AGV"] + vid, 1])
                st_id = ev_seq + 1
                depart_t = load_end if cfg.agv_max_batch == 1 else (now + cfg.agv_batch_window_s)
                st_rec = {
                    "id": st_id,
                    "vid": vid,
                    "depot_lane": depot_lane,
                    "bay_xy": bay_xy,
                    "corr": corr,
                    "start_t": now,
                    "loader_free": load_end,
                    "depart_t": max(depart_t, load_end),
                    "items": [(req_t, sidx)],
                    "used_procs": {proc_key},
                }
                agv_staging.append(st_rec)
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
                    live_skus[s2].in_transit_deliv += 1
                    v.add_interval(c_start, c_done, "LoadUnload", horizon_s, rec_h, [bay_xy], len(st_rec["items"]) + 1, 0, f"Pick+Scan {live_skus[s2].bom.part_no}")
                    if rec_h > 0.0 and c_start <= rec_h:
                        inv_dispatches.append([round(c_start, 1), s2, veh_offset["AGV"] + vid, 1])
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
                return
            agv_staging.pop(match_idx)

            vid = st["vid"]
            depot_lane = st["depot_lane"]
            bay_xy = st["bay_xy"]
            agv_depot.mark_departing(vid)
            v = agvs[vid]
            if now > st["loader_free"] + 1e-9:
                v.add_interval(st["loader_free"], now, "Blocked", horizon_s, rec_h, [bay_xy], len(st["items"]), 0, "Wait batch cutoff", blk_cause="AGV_BATCH_WAIT")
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
            stop_pairs = [(live_skus[si].bom.unit, live_skus[si].bom.std_num) for _, si in items]
            seq, stop_pos = net.build_route_cells("AGV", [(corr, stop_pairs)], depot_lane=depot_lane)
            stop_indices = [stop_pos[(0, live_skus[si].bom.unit, live_skus[si].bom.std_num)] for _, si in items]
            first_st_idx = stop_indices[0]
            last_st_idx = stop_indices[-1]
            # AGV return passes XING_33 heading North to yellow A (return priority!)
            xing_33_cid = net.by_name["XING_33"]
            xing_ret_idx = next(k for k in range(last_st_idx, len(seq)) if seq[k] == xing_33_cid)

            # Build stop dwells (AGV holds the 2 m cell for full 43+14+43 = 100 s/box; passes Point 32 without stop!)
            dwells_map: dict[int, list[tuple[Any, ...]]] = {}
            full_cnt = nb
            empty_cnt = 0
            cargo_after_step: dict[int, tuple[int, int]] = {}
            agv_gv = veh_offset["AGV"] + vid
            for (req_t, sidx), s_pos in zip(items, stop_indices):
                sk = live_skus[sidx]
                dlist = dwells_map.setdefault(s_pos, [])
                dlist.append((cfg.agv_xyz_dwell_s, "LoadUnload", full_cnt, empty_cnt, f"Supply @ {sk.bom.unit} {sk.bom.std}", ("SKU_DELIVER", (req_t, sidx, "AGV", agv_gv)), "", 0.0))
                full_cnt -= 1
                if cfg.agv_separate_under_table:
                    dlist.append((cfg.agv_under_table_travel_s, "LoadedTravel" if full_cnt > 0 else "EmptyTravel", full_cnt, empty_cnt, "→Under Table", None, "", 0.18))
                    dlist.append((cfg.agv_xyz_dwell_s, "LoadUnload", full_cnt, empty_cnt + 1, "Collect empty (Under Table)", None, "", 0.18))
                    agv_under_table_stops += 1
                else:
                    dlist.append((cfg.agv_xyz_dwell_s, "LoadUnload", full_cnt, empty_cnt + 1, "Collect empty (same stop)", None, "", 0.0))
                empty_cnt += 1
                cargo_after_step[s_pos] = (full_cnt, empty_cnt)

            if cfg.agv_wh_empty_unload_s > 0.0:
                dwells_map.setdefault(len(seq) - 1, []).append((nb * cfg.agv_wh_empty_unload_s, "LoadUnload", 0, empty_cnt, f"Unload {nb} empty", None, "", 0.0))
            if cfg.agv_charge_s > 0.0:
                dwells_map.setdefault(len(seq) - 1, []).append((cfg.agv_charge_s, "Charging", 0, 0, f"Charge {cfg.agv_charge_s:.0f}s @A (AGV)", None, "", 0.0))

            cargo_list: list[tuple[str, int, int, str]] = []
            cur_f, cur_e = nb, 0
            for k in range(len(seq)):
                if k <= first_st_idx:
                    cargo_list.append(("LoadedTravel", cur_f, cur_e, f"AGV({nb}b)→{first_sk.bom.unit} {first_sk.bom.std}"))
                elif k <= last_st_idx:
                    cargo_list.append(("LoadedTravel" if cur_f > 0 else "EmptyTravel", cur_f, cur_e, f"AGV→next ({cur_f}f/{cur_e}e)"))
                else:
                    cargo_list.append(("EmptyTravel", 0, cur_e, "→AGV Charge A"))
                if k in cargo_after_step:
                    cur_f, cur_e = cargo_after_step[k]

            # Subtract ~40 s AGV in-depot maneuvering + domino shift travel so total round-trip matches Excel back_s.
            agv_target_bk_s = max(60.0, last_sk.back_s - 40.0)
            steps = build_scaled_steps(
                seq, first_st_idx, last_st_idx, first_sk.go_s, agv_target_bk_s,
                dwells_map, cargo_list, ret_prio_indices={xing_ret_idx},
            )
            start_mover(
                v, steps, now, ("AGV_DEPOT_ENTER", vid),
                already_at_first_cell=True, keep_last_cell=True,
            )

        # ---- AMM Dispatch (Upper HAN-CON <= 6 Cellcon, 127 s/cellcon on 2.0 m Track) ----
        def try_dispatch_amm(now: float) -> None:
            nonlocal hancon_rack_level, hancon_rack_min, amm_sequence_violations
            while amm_pending:
                vid = find_free_vehicle(amms, now)
                if vid is None:
                    break
                amm_pending.sort(key=lambda x: x[0])
                earliest_dl = amm_pending[0][0]
                ready_full = len(amm_pending) >= cfg.amm_max_batch
                due_now = now >= earliest_dl - 1e-6
                if not (ready_full or due_now):
                    break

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

                hancon_rack_level = max(0, hancon_rack_level - 1)
                hancon_rack_min = min(hancon_rack_min, hancon_rack_level)

                corr_groups: list[tuple[str, list[tuple[float, float, int]]]] = []
                for it in items:
                    c_it = live_skus[it[2]].bom.corridor
                    if not corr_groups or corr_groups[-1][0] != c_it:
                        corr_groups.append((c_it, [it]))
                    else:
                        corr_groups[-1][1].append(it)

                corridors_stops = [
                    (c_name, [(live_skus[it[2]].bom.unit, live_skus[it[2]].bom.std_num) for it in g_its])
                    for c_name, g_its in corr_groups
                ]
                seq, stop_pos = net.build_route_cells("AMM", corridors_stops)
                stop_indices: list[int] = []
                for g_idx, (_, g_its) in enumerate(corr_groups):
                    for it in g_its:
                        sk_i = live_skus[it[2]]
                        stop_indices.append(stop_pos[(g_idx, sk_i.bom.unit, sk_i.bom.std_num)])

                first_sk = live_skus[items[0][2]]
                last_sk = live_skus[items[-1][2]]
                first_st_idx = stop_indices[0]
                last_st_idx = stop_indices[-1]
                amm_chg_idx = seq.index(net.by_name["AMM_CHARGE_A"])
                cellcon_pick_idx = seq.index(net.by_name["CELLCON_PICK"])

                wh_total_load = cfg.amm_wh_flat_swap_s + nb * cfg.amm_wh_load_per_box_s
                wh_hanc_swap = cfg.amm_wh_flat_swap_s if cfg.amm_wh_flat_swap_s > 0.0 else min(15.0, wh_total_load * 0.35)
                wh_cell_pick = max(0.0, wh_total_load - wh_hanc_swap)
                wh_drop = cfg.amm_wh_flat_swap_s + nb * cfg.amm_wh_drop_per_box_s
                dwells_map: dict[int, list[tuple[Any, ...]]] = {}
                if wh_hanc_swap > 0.0:
                    dwells_map[0] = [(wh_hanc_swap, "LoadUnload", 0, 1, "Pull empty HAN-CON @ HAN_C棚", None, "", 0.0)]
                if wh_cell_pick > 0.0:
                    dwells_map[cellcon_pick_idx] = [(wh_cell_pick, "LoadUnload", nb, 0, f"Pick {nb} Cellcon @ 4 CELL-CON", None, "", 0.0)]

                full_cnt = nb
                empty_cnt = 0
                lid_opened = False
                prev_loc: tuple[str, str] | None = None
                mats_returned: list[str] = []
                cargo_after_step: dict[int, tuple[int, int]] = {}
                amm_gv = veh_offset["AMM"] + vid
                if rec_h > 0.0 and now <= rec_h:
                    for _, _, sidx_i in items:
                        inv_dispatches.append([round(now, 1), sidx_i, amm_gv, 1])
                for (_, req_t, sidx), s_pos in zip(items, stop_indices):
                    sk = live_skus[sidx]
                    loc = (sk.bom.unit, sk.bom.std)
                    dlist = dwells_map.setdefault(s_pos, [])
                    if cfg.amm_open_lid_s > 0.0 and (cfg.amm_lid_per_box or (not lid_opened) or (cfg.amm_lid_per_stop and loc != prev_loc)):
                        dlist.append((cfg.amm_open_lid_s, "LoadUnload", full_cnt, empty_cnt, f"Open HAN-CON lid ({cfg.amm_open_lid_s:.0f}s)", None, "", 0.0))
                        lid_opened = True
                    dlist.append((cfg.amm_collect_empty_s, "LoadUnload", full_cnt, empty_cnt + 1, f"Collect empty Cellcon ({sk.bom.cellcon_material})", None, "", 0.0))
                    empty_cnt += 1
                    dlist.append((cfg.amm_supply_full_s, "LoadUnload", full_cnt, empty_cnt, f"Supply {sk.bom.part_no} (On Table)", ("SKU_DELIVER", (req_t, sidx, "AMM", amm_gv)), "", 0.0))
                    full_cnt -= 1
                    mats_returned.append(sk.bom.cellcon_material)
                    prev_loc = loc
                    cargo_after_step[s_pos] = (full_cnt, empty_cnt)

                if cfg.amm_charge_s > 0.0:
                    dwells_map.setdefault(amm_chg_idx, []).append((cfg.amm_charge_s, "Charging", 0, empty_cnt, f"Charge {cfg.amm_charge_s:.0f}s @A (AMM)", None, "", 0.0))
                if wh_drop > 0.0:
                    dwells_map.setdefault(len(seq) - 1, []).append((wh_drop, "LoadUnload", 0, empty_cnt, "Drop/sort empty HAN-CON", None, "", 0.0))

                cargo_list: list[tuple[str, int, int, str]] = []
                cur_f, cur_e = nb, 0
                for k in range(len(seq)):
                    if k < cellcon_pick_idx:
                        cargo_list.append(("EmptyTravel", 0, 1, "空HAN-C→4 giá CELL-CON"))
                    elif k <= first_st_idx:
                        cargo_list.append(("LoadedTravel", cur_f, cur_e, f"AMM({nb}c)→{first_sk.bom.unit} {first_sk.bom.std}"))
                    elif k <= last_st_idx:
                        cargo_list.append(("LoadedTravel" if cur_f > 0 else "EmptyTravel", cur_f, cur_e, f"AMM→next ({cur_f}f/{cur_e}e)"))
                    else:
                        cargo_list.append(("EmptyTravel", 0, cur_e, "→AMM Charge A & HAN_C棚"))
                    if k in cargo_after_step:
                        cur_f, cur_e = cargo_after_step[k]

                steps = build_scaled_steps(
                    seq, first_st_idx, last_st_idx, first_sk.go_s, last_sk.back_s,
                    dwells_map, cargo_list,
                )
                start_mover(v, steps, now, ("AMM_FREE", (vid, mats_returned)))

        def fire_sku_order(sk: LiveSku, now: float) -> None:
            nonlocal cellcon_consumed_since_hancon, pre_dispatches_in_breaks
            sk.on_order += 1
            sk.orders_placed += 1
            if cal.is_break(sk.bom.unit, now):
                pre_dispatches_in_breaks += 1
            if rec_h > 0.0 and now <= rec_h:
                inv_orders.append([round(now, 1), sk.bom.idx])
            if sk.bom.mode == "CTU":
                acr_queues[sku_acr_block[sk.bom.idx]].append((now, "OUTBOUND", sk.bom.idx, None))
            elif sk.bom.mode == "AGV":
                agv_pending[sk.bom.corridor].append((now, sk.bom.idx))
            else:
                if cal.enabled:
                    cur_p = cal.wall_to_prod(sk.bom.unit, now)
                    emp_p = cur_p + (sk.on_hand / sk.bom.usage) * cfg.takt_s
                    time_to_empty = max(0.0, cal.prod_to_wall(sk.bom.unit, emp_p) - now)
                else:
                    time_to_empty = (sk.on_hand / sk.bom.usage) * cfg.takt_s
                est_service = (
                    cfg.amm_wh_flat_swap_s
                    + cfg.amm_max_batch * cfg.amm_wh_load_per_box_s
                    + cfg.amm_open_lid_s * (cfg.amm_max_batch if (cfg.amm_lid_per_box or cfg.amm_lid_per_stop) else 1)
                    + cfg.amm_max_batch * (cfg.amm_collect_empty_s + cfg.amm_supply_full_s)
                    + sk.go_s
                    + cfg.amm_safety_margin_s
                    + (2.0 * cfg.takt_s if cfg.enable_blocking else 0.0)
                )
                dl = max(now, now + time_to_empty - est_service)
                amm_pending.append((dl, now, sk.bom.idx))
                push(dl, "AMM_DEADLINE", None)
                cellcon_consumed_since_hancon += 1
                if cfg.include_hancon_supply and cellcon_consumed_since_hancon >= 6:
                    cellcon_consumed_since_hancon -= 6
                    acr_queues[0].append((now, "HANCON", hancon_supplied, None))

        def schedule_sku_supply(sk: LiveSku, now: float) -> None:
            if not cal.enabled:
                while sk.on_hand + sk.on_order * sk.bom.qty_box <= sk.rop_parts + 1e-9:
                    fire_sku_order(sk, now)
                return
            # 3-Layer APS Supply -> Transport Back-Scheduling: T_dispatch_wall = T_need_wall - LeadTime_mode
            cur_prod = cal.wall_to_prod(sk.bom.unit, now)
            while True:
                i_eff = sk.on_hand + sk.on_order * sk.bom.qty_box
                ticks_until_stockout = math.floor(i_eff / sk.bom.usage + 1e-9) + 1
                need_prod = cur_prod + ticks_until_stockout * cfg.takt_s
                if need_prod > total_prod_s + 1e-6:
                    break
                t_need_wall = cal.prod_to_wall(sk.bom.unit, need_prod)
                t_disp_wall = t_need_wall - sk.lead_time_s
                if t_disp_wall <= now + 1e-6:
                    fire_sku_order(sk, now)
                else:
                    if t_disp_wall < sk.scheduled_disp_t - 1e-6 and t_disp_wall < horizon_s - 1e-6:
                        sk.scheduled_disp_t = t_disp_wall
                        push(t_disp_wall, "PRE_DISPATCH", (sk.bom.idx, t_disp_wall))
                    break

        def process_sku_tick(sk: LiveSku, now: float) -> bool:
            nonlocal first_stop_s, first_stop_info, day1_stops_total, day2to5_stops_total
            short = False
            prev_hand = sk.on_hand
            sk.on_hand -= sk.bom.usage
            if rec_h > 0.0 and now <= rec_h and prev_hand > 1e-9:
                b_before = math.ceil(prev_hand / sk.bom.qty_box - 1e-9)
                b_after = math.ceil(max(0.0, sk.on_hand) / sk.bom.qty_box - 1e-9)
                if b_after < b_before:
                    mid = 0 if sk.bom.mode == "CTU" else (1 if sk.bom.mode == "AGV" else 2)
                    op_swaps.append([mid, int(round(now * 10.0)), st_code_of_sku[sk.bom.idx]])
            if sk.on_hand < -1e-9:
                short = True
                sk.stockout_events += 1
                sk.stockout_s += cfg.takt_s
                if now <= shift_s + 1e-6:
                    day1_stops_total += 1
                else:
                    day2to5_stops_total += 1
                stop_counter_by_mode[sk.bom.mode][sk.bom.part_no] += 1
                if first_stop_s is None:
                    first_stop_s = now
                    first_stop_info = f"{sk.bom.mode}: {sk.bom.part_no} @ {sk.bom.unit} {sk.bom.std}"
                if rec_h > 0.0 and now <= rec_h:
                    if len(inv_stockouts) < 5000:
                        inv_stockouts.append([round(now, 1), sk.bom.idx])
                    if len(stockout_events_log) < 50:
                        stockout_events_log.append({
                            "t": round(now, 1),
                            "mode": sk.bom.mode,
                            "part_no": sk.bom.part_no,
                            "unit": sk.bom.unit,
                            "std": sk.bom.std,
                        })
                sk.on_hand = 0.0
            schedule_sku_supply(sk, now)
            return short

        if cal.enabled:
            for sk in live_skus:
                schedule_sku_supply(sk, 0.0)
            for u in UNITS_ORDER:
                push(cal.prod_to_wall(u, cfg.takt_s), "LINE_TICK", (u, 1))
        else:
            # Fire initial PULL orders at t=0.0 in breadth-first waves (Wave 1 = Box #1 of every SKU
            # interleaved across all 4 lines, then Wave 2..N up to ROP) so no line starves behind
            # another line's multi-box safety stock during cold start.
            if cfg.init_stock_mode != "steady":
                unit_buckets = [list(skus_by_unit[u]) for u in UNITS_ORDER]
                max_len = max((len(b) for b in unit_buckets), default=0)
                interleaved: list[LiveSku] = []
                for idx_i in range(max_len):
                    for bucket in unit_buckets:
                        if idx_i < len(bucket):
                            interleaved.append(bucket[idx_i])
                while True:
                    fired_any = False
                    for sk in interleaved:
                        if sk.on_hand + sk.on_order * sk.bom.qty_box <= sk.rop_parts + 1e-9:
                            fire_sku_order(sk, 0.0)
                            fired_any = True
                    if not fired_any:
                        break
                try_dispatch_acr(0.0)
                try_dispatch_ctu(0.0)
                assign_agv_pending(0.0)
                try_dispatch_amm(0.0)
            push(cfg.takt_s, "TICK", 1)

        while pq:
            now, _, kind, payload = heapq.heappop(pq)
            if now > horizon_s + 1e-6:
                break

            if kind == "MOVER_ARRIVE":
                m_obj, p_cid, c_cid, s_idx = payload
                m_obj.curr_cell = c_cid
                m_obj.step_idx = s_idx
                m_obj.dwell_idx = 0
                release_cell(p_cid, m_obj, now)
                if p_cid in ctu_depot.bay_to_rc:
                    ctu_depot.on_bay_released(p_cid, m_obj.vid, now, start_mover, "CTU_DEPOT_ARRIVED")
                elif p_cid in agv_depot.bay_to_rc:
                    agv_depot.on_bay_released(p_cid, m_obj.vid, now, start_mover, "AGV_DEPOT_ARRIVED")
                ev_arr = m_obj.steps[s_idx].get("on_arrive")
                if ev_arr is not None:
                    push(now, ev_arr[0], ev_arr[1])
                run_dwell_or_advance(m_obj, now)

            elif kind == "MOVER_DWELL_NEXT":
                run_dwell_or_advance(payload, now)

            elif kind == "START_MOVER_DELAYED":
                dv, dsteps, ddone = payload
                start_mover(dv, dsteps, now, ddone)

            elif kind == "ACR_AISLE_EXIT":
                blk_ex, lane_ex = payload
                lk = acr_aisle_lock[(blk_ex, lane_ex)]
                if lk[1] > 0:
                    lk[1] -= 1
                    if lk[1] == 0:
                        lk[0] = ""
                try_dispatch_acr(now)

            elif kind == "INBOUND_PICKED":
                in_ci = payload
                if in_ci is not None and rec_h > 0.0 and in_ci < len(conv_items):
                    conv_items[in_ci][3] = int(round(now * 10.0))

            elif kind == "TICK":
                tick_no: int = payload
                short_units: set[str] = set()
                for sk in live_skus:
                    if process_sku_tick(sk, now):
                        short_units.add(sk.bom.unit)
                if tick_no <= cfg.machines_per_shift:
                    for su in short_units:
                        day1_line_blocked_ticks[su] += 1
                try_dispatch_acr(now)
                try_dispatch_ctu(now)
                assign_agv_pending(now)
                try_dispatch_amm(now)
                if tick_no < total_ticks:
                    push((tick_no + 1) * cfg.takt_s, "TICK", tick_no + 1)

            elif kind == "LINE_TICK":
                u_tick, tick_no_u = payload
                any_short = False
                for sk in skus_by_unit[u_tick]:
                    if process_sku_tick(sk, now):
                        any_short = True
                if any_short and tick_no_u <= cfg.machines_per_shift:
                    day1_line_blocked_ticks[u_tick] += 1
                try_dispatch_acr(now)
                try_dispatch_ctu(now)
                assign_agv_pending(now)
                try_dispatch_amm(now)
                if tick_no_u < total_ticks:
                    push(cal.prod_to_wall(u_tick, (tick_no_u + 1) * cfg.takt_s), "LINE_TICK", (u_tick, tick_no_u + 1))

            elif kind == "PRE_DISPATCH":
                sidx_p, sched_t_p = payload
                sk_p = live_skus[sidx_p]
                if abs(sched_t_p - sk_p.scheduled_disp_t) < 1e-3:
                    sk_p.scheduled_disp_t = float("inf")
                    schedule_sku_supply(sk_p, now)
                    try_dispatch_acr(now)
                    try_dispatch_ctu(now)
                    assign_agv_pending(now)
                    try_dispatch_amm(now)

            elif kind == "INBOUND_ARRIVE":
                blk, idx_in = payload
                in_cidx: int | None = None
                if rec_h > 0.0 and now <= rec_h:
                    # Inbound kinds: 2 = Block 3 VirtualEnter buffer (Z=-7.10), 3 = Block 2 VirtualEnter buffer (Z=+15.30)
                    in_kind = 2 if blk == 1 else 3
                    in_cidx = len(conv_items)
                    conv_items.append([
                        in_kind,
                        int(round(max(0.0, now - 97.0) * 10.0)),
                        int(round(now * 10.0)),
                        int(round((horizon_s + 60.0) * 10.0)),
                        idx_in,
                    ])
                acr_queues[blk].append((now, "INBOUND", idx_in, in_cidx))
                try_dispatch_acr(now)

            elif kind == "INBOUND_DONE":
                inbound_completed += 1
                try_dispatch_acr(now)

            elif kind == "ACR_CONV_DROP":
                vis_blk, req_t, job_type, sidx = payload
                out_cidx: int | None = None
                if rec_h > 0.0 and now <= rec_h:
                    # Outbound kinds: 0 = Block 3 VirtualExit (-17.35), 1 = Block 2 VirtualExit (+3.00), 5 = HAN-CON (+3.00)
                    if job_type == "HANCON":
                        out_kind = 5
                    elif vis_blk == 1:
                        out_kind = 0
                    else:
                        out_kind = 1
                    out_cidx = len(conv_items)
                    conv_items.append([
                        out_kind,
                        int(round(now * 10.0)),
                        int(round((now + cfg.conv_total_s) * 10.0)),
                        int(round((horizon_s + 60.0) * 10.0)),
                        sidx,
                    ])
                ready_t = now + cfg.conv_total_s
                if job_type == "HANCON":
                    push(ready_t, "CONV_READY", (req_t, job_type, sidx, out_cidx, ready_t))
                else:
                    pre_lead = min(cfg.conv_total_s, CTU_CONVEYOR_PRECALL_S)
                    push(ready_t - pre_lead, "CONV_READY", (req_t, job_type, sidx, out_cidx, ready_t))

            elif kind == "ACR_RETURNED":
                try_dispatch_acr(now)

            elif kind == "CONV_READY":
                req_t, job_type, sidx, out_cidx, ready_t = payload
                if job_type == "HANCON":
                    # Per Total layout.2 & 11.18 Slide 3: HAN-CON flows directly down AMS East conveyor
                    # to grey CELL-入庫 robot & purple cross-transfer spur -> HAN_C棚 (no CTU diversion)
                    if out_cidx is not None and rec_h > 0.0 and out_cidx < len(conv_items):
                        conv_items[out_cidx][3] = int(round(now * 10.0))
                    if conv_out_count > 0:
                        conv_out_count -= 1
                    wake_conv_out_waiter(now)
                    push(now, "HANCON_DELIVERED", None)
                else:
                    ctu_ready.append((now, req_t, job_type, sidx, out_cidx, ready_t))
                    if len(ctu_ready) > conv_pt1_peak:
                        conv_pt1_peak = len(ctu_ready)
                    try_dispatch_ctu(now)

            elif kind == "CONV_PICKED":
                picked_cidx = payload
                if picked_cidx is not None and rec_h > 0.0 and picked_cidx < len(conv_items):
                    conv_items[picked_cidx][3] = int(round(now * 10.0))
                if conv_out_count > 0:
                    conv_out_count -= 1
                wake_conv_out_waiter(now)

            elif kind == "PT32_EMPTY_DROP":
                if rec_h > 0.0 and now <= rec_h:
                    conv_items.append([
                        4,
                        int(round(max(0.0, now - cfg.ctu_empty_drop_s) * 10.0)),
                        int(round(now * 10.0)),
                        int(round((now + 45.0) * 10.0)),
                        payload,
                    ])

            elif kind == "CTU_DEPOT_ENTER":
                ctu_depot.begin_return_entry(payload, now, start_mover, "CTU_DEPOT_ARRIVED")

            elif kind == "CTU_DEPOT_ARRIVED":
                d_vid, d_r, d_p = payload
                ctu_depot.on_depot_step_arrived(d_vid, d_r, d_p, now, start_mover, "CTU_DEPOT_ARRIVED", try_dispatch_ctu)

            elif kind == "CTU_FREE":
                try_dispatch_ctu(now)

            elif kind == "HANCON_DELIVERED":
                hancon_supplied += 1
                hancon_rack_level = min(cfg.hancon_rack_capacity, hancon_rack_level + 1)

            elif kind == "AGV_DEPART":
                execute_agv_trip(now, payload)

            elif kind == "AGV_DEPOT_ENTER":
                agv_depot.begin_return_entry(payload, now, start_mover, "AGV_DEPOT_ARRIVED")

            elif kind == "AGV_DEPOT_ARRIVED":
                d_vid, d_r, d_p = payload
                agv_depot.on_depot_step_arrived(d_vid, d_r, d_p, now, start_mover, "AGV_DEPOT_ARRIVED", assign_agv_pending)

            elif kind == "AGV_FREE":
                assign_agv_pending(now)

            elif kind == "AMM_DEADLINE":
                try_dispatch_amm(now)

            elif kind == "AMM_FREE":
                _, mats_returned = payload
                packed_cnt = 0
                for m in mats_returned:
                    cellcon_empty_buf[m] += 1
                    if cellcon_empty_buf[m] >= 6:
                        cellcon_empty_buf[m] -= 6
                        hancon_sorted_full[m] += 1
                        packed_cnt += 1
                if packed_cnt == 0:
                    # No full 6P/6S pack completed: recycle the emptied 空HAN-C via Baffa back to empty pool
                    hancon_baffa_recycled += 1
                    hancon_rack_level = min(cfg.hancon_rack_capacity, hancon_rack_level + 1)
                elif packed_cnt > 1:
                    # Simultaneous 6P + 6S pack uses 1 extra empty HAN-CON beyond AMM's returned tote
                    hancon_rack_level = max(0, hancon_rack_level - (packed_cnt - 1))
                    hancon_rack_min = min(hancon_rack_min, hancon_rack_level)
                try_dispatch_amm(now)

            elif kind == "SKU_DELIVER":
                req_t, sidx, mode, g_vidx = payload
                sk = live_skus[sidx]
                if first_deliv_t[sidx] is None:
                    first_deliv_t[sidx] = now
                sk.on_hand += sk.bom.qty_box
                sk.on_order -= 1
                if mode in ("CTU", "AGV") and sk.in_transit_deliv > 0:
                    sk.in_transit_deliv -= 1
                sk.orders_delivered += 1
                lead_times[mode].append(now - req_t)
                if rec_h > 0.0 and now <= rec_h:
                    inv_deliveries.append([round(now, 1), sidx, g_vidx, round(sk.on_hand, 2)])
                    sc_i = st_code_of_sku[sidx]
                    if mode == "CTU":
                        v_swaps.append([0, int(round(max(0.0, now - cfg.ctu_swap_s) * 10.0)), int(round(now * 10.0)), sc_i, g_vidx])
                    elif mode == "AGV":
                        v_swaps.append([1, int(round(max(0.0, now - cfg.agv_xyz_dwell_s) * 10.0)), int(round(now * 10.0)), sc_i, g_vidx])
                        ut_t = cfg.agv_under_table_travel_s if cfg.agv_separate_under_table else 0.0
                        v_swaps.append([2, int(round((now + ut_t) * 10.0)), int(round((now + ut_t + cfg.agv_xyz_dwell_s) * 10.0)), sc_i, g_vidx])
                    else:  # AMM: empty collect (Tier 1) followed immediately by full supply (Tier 2)
                        t_mid = max(0.0, now - cfg.amm_supply_full_s)
                        t_beg = max(0.0, t_mid - cfg.amm_collect_empty_s)
                        v_swaps.append([3, int(round(t_beg * 10.0)), int(round(t_mid * 10.0)), sc_i, g_vidx])
                        v_swaps.append([4, int(round(t_mid * 10.0)), int(round(now * 10.0)), sc_i, g_vidx])

        # Flush any still-blocked movers, ACR conveyor-full waiters, or batch-waiting AGVs up to horizon_s
        for wmover, wait_since in conv_out_waiters:
            if wait_since < horizon_s and wmover.curr_cell is not None:
                wc = net.cells[wmover.curr_cell]
                wdwell = wmover.steps[wmover.step_idx]["dwells"][wmover.dwell_idx]
                conv_out_block_s += horizon_s - wait_since
                wmover.tracker.add_interval(
                    wait_since, horizon_s, "Blocked", horizon_s, rec_h,
                    [(wc.x, wc.z)], wdwell[2], wdwell[3], "Outbound conveyor full", blk_cause="CONV_OUT_FULL",
                )
        conv_out_waiters.clear()
        for m in list(net.active_movers):
            if m.blocked_since is not None and m.blocked_since < horizon_s:
                m.tracker.add_interval(
                    m.blocked_since, horizon_s, "Blocked", horizon_s, rec_h,
                    [m.blocked_pos], m.blocked_full, m.blocked_empty,
                    f"{m.blocked_cause} wait", blk_cause=m.blocked_cause,
                )
                m.blocked_since = None
        for st in agv_staging:
            if st["loader_free"] < horizon_s:
                v = agvs[st["vid"]]
                v.add_interval(
                    st["loader_free"], horizon_s, "Blocked", horizon_s, rec_h,
                    [st["bay_xy"]], len(st["items"]), 0, "Wait batch cutoff", blk_cause="AGV_BATCH_WAIT",
                )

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
        door_out_n, door_ret_n, door_total_h, door_peak_h, door_avg_blk_s = net.doorway_stats(horizon_s)
        door_max_blk_s = max(
            (c.max_block_s for c in net.cells if c.cause in ("SHUTTER_OUT", "SHUTTER_RET")),
            default=0.0,
        )

        ctu_trips_tot = sum(v.trips for v in ctus)
        agv_trips_tot = sum(v.trips for v in agvs)
        amm_trips_tot = sum(v.trips for v in amms)
        ctu_boxes_tot = sum(v.boxes for v in ctus)
        agv_boxes_tot = sum(v.boxes for v in agvs)
        amm_boxes_tot = sum(v.boxes for v in amms)

        blk_seed = _summarize_blocking(fleet_groups, horizon_s, float(cfg.n_shifts), use_sh1=False)
        if cfg.init_stock_mode == "zero":
            line_ready_s = {
                u: round(max((first_deliv_t[sk.bom.idx] if first_deliv_t[sk.bom.idx] is not None else shift_s) for sk in skus_by_unit[u]), 1)
                for u in UNITS_ORDER
            }
        else:
            line_ready_s = {u: 0.0 for u in UNITS_ORDER}
        all_lines_ready_s = max(line_ready_s.values()) if line_ready_s else 0.0
        short_skus_cnt = sum(1 for sk in live_skus if sk.stockout_events > 0)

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
            "day1_stops": day1_stops_total,
            "day2to5_stops": day2to5_stops_total,
            "short_skus_cnt": short_skus_cnt,
            "line_ready_s": line_ready_s,
            "all_lines_ready_s": all_lines_ready_s,
            "day1_missed_machines": dict(day1_line_blocked_ticks),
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
            "door_max_block_s": door_max_blk_s,
            "pre_dispatches_per_day": pre_dispatches_in_breaks / cfg.n_shifts,
            "conv_out_peak": conv_out_peak,
            "conv_pt1_peak": conv_pt1_peak,
            "conv_out_full_events_shift": conv_out_full_events / cfg.n_shifts,
            "conv_out_block_min_shift": (conv_out_block_s / cfg.n_shifts) / 60.0,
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
                        "segs": v.exported_segs(),
                    })
            sh1_blk = _summarize_blocking(fleet_groups, rec_h, float(cfg.n_shifts), use_sh1=True)
            exported_trace = {
                "label": cfg.label,
                "horizon_s": rec_h,
                "n_shifts": cfg.n_shifts,
                "shift_s": shift_s,
                "machines_per_shift": cfg.machines_per_shift,
                "takt_s": cfg.takt_s,
                "calendar": cal.to_payload(),
                "init_stock_mode": cfg.init_stock_mode,
                "rack_policy": "rigid_3_2" if cfg.rigid_buffers else cfg.rack_policy,
                "pull_trigger_mode": cfg.pull_trigger_mode,
                "startup": {
                    "line_ready_s": line_ready_s,
                    "all_lines_ready_s": round(all_lines_ready_s, 1),
                    "day1_missed_machines": dict(day1_line_blocked_ticks),
                    "day1_stops": day1_stops_total,
                    "day2to5_stops": day2to5_stops_total,
                    "short_skus_cnt": short_skus_cnt,
                },
                "pre_dispatches_per_day": round(pre_dispatches_in_breaks / cfg.n_shifts, 1),
                "fleet_counts": {"ACR": cfg.n_acr, "CTU": cfg.n_ctu, "AGV": cfg.n_agv, "AMM": cfg.n_amm},
                "first_stop_s": round(first_stop_s, 1) if first_stop_s is not None and first_stop_s <= rec_h else None,
                "first_stop_info": first_stop_info if first_stop_s is not None and first_stop_s <= rec_h else "",
                "stockouts": stockout_events_log,
                "door_passages_h": round(door_total_h, 1),
                "door_peak_h": round(door_peak_h, 1),
                "blocked_summary": sh1_blk,
                "vehicles": veh_traces,
                "inv": {
                    "sku_cfg": inv_sku_cfg,
                    "orders": inv_orders,
                    "dispatches": inv_dispatches,
                    "deliveries": inv_deliveries,
                    "stockouts": inv_stockouts,
                },
                "conv_items": conv_items,
                "v_swaps": v_swaps,
                "op_swaps": op_swaps,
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
            "hancon_rack_capacity": cfg.hancon_rack_capacity,
            "conv_total_s": cfg.conv_total_s,
            "conv_out_capacity": cfg.conv_out_capacity,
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
            "rigid_buffers": cfg.rigid_buffers or cfg.rack_policy == "rigid_3_2",
            "rack_policy": "rigid_3_2" if cfg.rigid_buffers else cfg.rack_policy,
            "pull_trigger_mode": cfg.pull_trigger_mode,
            "init_stock_mode": cfg.init_stock_mode,
            "enable_calendar": cfg.enable_calendar,
            "lunch_mode": cfg.lunch_mode if cfg.enable_calendar else "none",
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
            "pre_dispatches_per_day": round(avg("pre_dispatches_per_day"), 1),
            "conveyor": {
                "out_capacity": cfg.conv_out_capacity,
                "out_peak_boxes": int(max(m["conv_out_peak"] for m in seed_metrics)),
                "pt1_peak_boxes": int(max(m["conv_pt1_peak"] for m in seed_metrics)),
                "out_full_events_shift": round(avg("conv_out_full_events_shift"), 2),
                "out_block_min_shift": round(avg("conv_out_block_min_shift"), 2),
            },
            "startup": {
                "line_ready_s": {
                    u: round(float(np.mean([m["line_ready_s"][u] for m in seed_metrics])), 1)
                    for u in UNITS_ORDER
                },
                "all_lines_ready_s": round(avg("all_lines_ready_s"), 1),
                "day1_missed_machines": {
                    u: round(float(np.mean([m["day1_missed_machines"][u] for m in seed_metrics])), 1)
                    for u in UNITS_ORDER
                },
                "day1_stops": round(avg("day1_stops"), 1),
                "day2to5_stops": round(avg("day2to5_stops"), 1),
                "short_skus_cnt": round(avg("short_skus_cnt"), 1),
            },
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
    net = ControlPointNetwork(enable_blocking=True)
    n_b2_cal = (n_acr + 1) // 2
    cal_acr_blks = [0] * n_b2_cal + [1] * (n_acr - n_b2_cal)
    _, cal_home_slots = _acr_home_coords_and_slots(cal_acr_blks)

    homes = _make_home_positions(n_acr, n_ctu, 0, 0, acr_block_of_idx=cal_acr_blks)
    acrs = [VehicleTracker(f"ACR_{i + 1}", "ACR", homes["ACR"][i]) for i in range(n_acr)]
    ctus = [VehicleTracker(f"CTU_{i + 1}", "CTU", homes["CTU"][i]) for i in range(n_ctu)]

    parts_state = []
    for code, no, _k, std_n, qty, usage, start_qty in FLEXSIM_23_PARTS:
        go_m, bk_m = fuser_dist[std_n]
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

    stop_on_first = (n_acr == 1 and n_ctu == 1)
    acr_q: list[tuple[float, int]] = []
    ctu_q: list[tuple[float, float, int]] = []
    ev_seq = 0
    pq: list[tuple[float, int, str, Any]] = []

    def push(t: float, kind: str, payload: Any = None) -> None:
        nonlocal ev_seq
        ev_seq += 1
        heapq.heappush(pq, (t, ev_seq, kind, payload))

    acr_cal_s = 185.0
    conv_s = 97.0
    ctu_pick_s = 13.0
    ctu_swap_s = 13.0
    ctu_empty_s = 13.0
    ctu_charge_s = 30.0
    line_causes = frozenset(("UPPER_FUSER", "UPPER_CONVEYING", "LOWER_DLP", "LOWER_IMAGE"))

    acr_rr = 0
    trips_completed = 0
    stop_time_s: float | None = None
    stop_part: str = ""
    rec_h = active_horizon_s if record_trace else 0.0
    inv_sku_cfg = (
        [[round(ps["rop"], 2), 3, round(ps["on_hand"], 2)] for ps in parts_state]
        if rec_h > 0.0
        else []
    )
    inv_orders: list[list[Any]] = []
    inv_dispatches: list[list[Any]] = []
    inv_deliveries: list[list[Any]] = []
    inv_stockouts: list[list[Any]] = []
    cal_conv_items: list[list[int]] = []
    cal_v_swaps: list[list[int]] = []
    cal_op_swaps: list[list[int]] = []

    def try_wake_cell(cid: int, now: float) -> None:
        c = net.cells[cid]
        while c.waiters:
            if c.occupant is not None:
                return
            chosen_i = next((wi for wi, w in enumerate(c.waiters) if net.can_enter(w, cid, w.step_idx + 1)), None)
            if chosen_i is None:
                return
            if chosen_i == 0:
                w = c.waiters.popleft()
            else:
                dl = list(c.waiters)
                w = dl.pop(chosen_i)
                c.waiters = deque(dl)
            w.waiting_on_cid = None
            attempt_enter(w, w.step_idx + 1, now)
            return

    def release_cell(cid: int, mover: ActiveMover, now: float) -> None:
        c = net.cells[cid]
        if c.occupant is mover:
            c.occupant = None
        try_wake_cell(cid, now)
        for xcid in net.crossing_watchers.get(cid, ()):
            try_wake_cell(xcid, now)

    def run_dwell_or_advance(mover: ActiveMover, now: float) -> None:
        step = mover.steps[mover.step_idx]
        dwells = step["dwells"]
        if mover.dwell_idx < len(dwells):
            dur, d_state, dfull, dempty, dnote, demit, dcause = dwells[mover.dwell_idx]
            mover.dwell_idx += 1
            assert mover.curr_cell is not None
            c = net.cells[mover.curr_cell]
            mover.tracker.add_interval(now, now + dur, d_state, active_horizon_s, rec_h, [(c.x, c.z)], dfull, dempty, dnote, blk_cause=dcause)
            if demit is not None:
                push(now + dur, demit[0], demit[1])
            push(now + dur, "MOVER_DWELL_NEXT", mover)
            return
        next_idx = mover.step_idx + 1
        if next_idx >= len(mover.steps):
            last_cid = mover.curr_cell
            mover.curr_cell = None
            net.active_movers.discard(mover)
            if not mover.keep_last_cell:
                mover.tracker.available_at = now
                if last_cid is not None:
                    release_cell(last_cid, mover, now)
            push(now, mover.done_event[0], mover.done_event[1])
            return
        attempt_enter(mover, next_idx, now)

    def attempt_enter(mover: ActiveMover, next_idx: int, now: float) -> None:
        step = mover.steps[next_idx]
        target_cid = step["cid"]
        target_cell = net.cells[target_cid]
        if net.can_enter(mover, target_cid, next_idx):
            if mover.blocked_since is not None:
                mover.tracker.add_interval(
                    mover.blocked_since, now, "Blocked", active_horizon_s, rec_h,
                    [mover.blocked_pos], mover.blocked_full, mover.blocked_empty,
                    f"{mover.blocked_cause} wait", blk_cause=mover.blocked_cause,
                )
                mover.blocked_since = None
                mover.waiting_on_cid = None
            target_cell.occupant = mover
            if mover.curr_cell is None:
                mover.curr_cell = target_cid
                mover.step_idx = next_idx
                mover.dwell_idx = 0
                run_dwell_or_advance(mover, now)
            else:
                prev_cid = mover.curr_cell
                prev_cell = net.cells[prev_cid]
                t_s = step["travel_s"]
                mover.tracker.add_interval(
                    now, now + t_s, step["state"], active_horizon_s, rec_h,
                    [(prev_cell.x, prev_cell.z), (target_cell.x, target_cell.z)],
                    step["full"], step["empty"], step["note"],
                )
                push(now + t_s, "MOVER_ARRIVE", (mover, prev_cid, target_cid, next_idx))
        else:
            if mover.blocked_since is None:
                mover.blocked_since = now
                if mover.curr_cell is not None:
                    cc = net.cells[mover.curr_cell]
                    mover.blocked_pos = (cc.x, cc.z)
                else:
                    mover.blocked_pos = mover.tracker.home_xy
                mover.blocked_cause = target_cell.cause
                mover.blocked_full = step["full"]
                mover.blocked_empty = step["empty"]
            if mover.waiting_on_cid != target_cid:
                mover.waiting_on_cid = target_cid
                target_cell.waiters.append(mover)

    cal_acr_aisle_lock: dict[tuple[int, int], list[Any]] = {
        (blk, ln): ["", 0] for blk in (0, 1) for ln in range(10)
    }
    cal_ctu_depot = DepotQueueManager(
        net, "CTU", ctus, net.ctu_en_cids, net.ctu_bay_cids, net.ctu_ex_cids,
        net.by_name["WH_RET_EV_10"], _ctu_init_slot, min_active_lanes=1, step_s_per_m=2.0,
    )

    def start_cal_mover(
        v: VehicleTracker,
        steps: list[dict[str, Any]],
        now: float,
        done_event: tuple[str, Any],
        already_at_first_cell: bool = False,
        keep_last_cell: bool = False,
    ) -> None:
        v.available_at = float("inf")
        m = ActiveMover(v, steps, done_event, keep_last_cell=keep_last_cell)
        net.active_movers.add(m)
        if already_at_first_cell:
            first_cid = steps[0]["cid"]
            net.cells[first_cid].occupant = m
            m.curr_cell = first_cid
            m.step_idx = 0
            m.dwell_idx = 0
            run_dwell_or_advance(m, now)
        else:
            attempt_enter(m, 0, now)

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
            req_t, pidx = acr_q[0]
            v = acrs[chosen]
            vis_blk = cal_acr_blks[chosen]
            # Place FUSER-23 parts on nearby 1-pass East faces (Racks 5..7 -> Lanes 7..9) for compact 185 s FlexSim calibration loop
            rack_idx = 5 + (pidx % 3)
            face = 0
            vzs = _acr_valid_bay_zs(vis_blk, rack_idx)
            bay_z = vzs[(pidx // 3) % len(vzs)]
            lane = acr_lane_for_face(rack_idx, face)
            needed_dir = "N" if face == 0 else "S"
            lk = cal_acr_aisle_lock[(vis_blk, lane)]
            if lk[1] > 0:
                break
            lk[0] = needed_dir
            lk[1] += 1
            acr_q.pop(0)
            if rec_h > 0.0 and now <= rec_h:
                inv_dispatches.append([round(now, 1), pidx, chosen, 0])
            v.trips += 1
            v.boxes += 1
            seq, meta = net.build_acr_route_cells(vis_blk, rack_idx, face, bay_z, False, cal_home_slots[chosen])
            bay_idx = meta["bay_idx"]
            port_idx = meta["port_idx"]
            aisle_exit_idx = meta["aisle_exit_idx"]
            n_seq = len(seq)
            cal_s_per_m = 1.0 / 1.50
            travel_ts = [0.0] + [net.dist(seq[k - 1], seq[k]) * cal_s_per_m for k in range(1, n_seq)]
            tr_to_port = sum(travel_ts[: port_idx + 1])
            port_d = 15.0
            # Match FlexSim 2025 185 s delivery-to-conveyor benchmark for 1x1 stop calibration
            shelf_d = max(25.0, acr_cal_s - tr_to_port - port_d)
            dwells_map: dict[int, list[tuple[Any, ...]]] = {
                bay_idx: [(shelf_d, "LoadUnload", 1, 0, f"Lift {parts_state[pidx]['code']}", None, "")],
                port_idx: [(port_d, "LoadUnload", 1, 0, "Drop @Exit", ("ACR_DONE", (req_t, pidx, vis_blk)), "")],
            }
            steps = []
            for k in range(n_seq):
                if k <= bay_idx:
                    st_s, fc, ec, nt = "EmptyTravel", 0, 0, parts_state[pidx]["code"]
                elif k <= port_idx:
                    st_s, fc, ec, nt = "LoadedTravel", 1, 0, "→VirtualExit"
                else:
                    st_s, fc, ec, nt = "EmptyTravel", 0, 0, "→Home"
                ev_arr = ("CAL_ACR_AISLE_EXIT", (vis_blk, lane)) if (aisle_exit_idx is not None and k == aisle_exit_idx) else None
                steps.append({
                    "cid": seq[k], "travel_s": travel_ts[k], "state": st_s,
                    "full": fc, "empty": ec, "note": nt,
                    "dwells": dwells_map.get(k, ()), "on_arrive": ev_arr,
                })
            v.available_at = float("inf")
            m = ActiveMover(v, steps, ("CAL_ACR_RET", None))
            net.active_movers.add(m)
            attempt_enter(m, 0, now)

    def try_ctu(now: float) -> None:
        while ctu_q:
            picked = cal_ctu_depot.pick_head_vehicle(now)
            if picked is None:
                break
            chosen, depot_lane = picked
            _, req_t, pidx, out_cidx = ctu_q.pop(0)
            cal_ctu_depot.mark_departing(chosen)
            ps = parts_state[pidx]
            v = ctus[chosen]
            ctu_gv = n_acr + chosen
            if rec_h > 0.0 and now <= rec_h:
                inv_dispatches.append([round(now, 1), pidx, ctu_gv, 1])
            v.trips += 1
            v.boxes += 1
            seq, stop_pos = net.build_route_cells("CTU", [("UPPER", [("FUSER", ps["std_num"])])], depot_lane=depot_lane)
            chg_idx = seq.index(net.by_name["CTU_CHARGE_C"])
            pt1_idx = seq.index(net.by_name["PT1_PICKUP"])
            st_idx = stop_pos[(0, "FUSER", ps["std_num"])]
            pt32_idx = seq.index(net.by_name["PT32_EMPTY"])
            n_seq = len(seq)
            base_ts = [0.0] + [net.dist(seq[k - 1], seq[k]) * 2.0 for k in range(1, n_seq)]
            depot_to_pt1_s = sum(base_ts[1 : pt1_idx + 1])
            line_go = sum(base_ts[k] for k in range(pt1_idx + 1, st_idx + 1) if net.cells[seq[k]].cause in line_causes)
            ext_go = sum(base_ts[k] for k in range(pt1_idx + 1, st_idx + 1) if net.cells[seq[k]].cause not in line_causes)
            go_sc = min(1.8, max(0.55, (ps["go_s"] - line_go) / max(1e-6, ext_go)))
            line_bk = sum(base_ts[k] for k in range(st_idx + 1, n_seq) if net.cells[seq[k]].cause in line_causes)
            ext_bk = sum(base_ts[k] for k in range(st_idx + 1, n_seq) if net.cells[seq[k]].cause not in line_causes)
            target_bk = max(50.0, ps["back_s"] - depot_to_pt1_s - 15.0)
            bk_sc = min(1.8, max(0.55, (target_bk - line_bk) / max(1e-6, ext_bk)))
            dwells_map = {
                chg_idx: [(ctu_charge_s, "Charging", 0, 0, "Charge 30s @C", None, "")],
                pt1_idx: [(ctu_pick_s, "LoadUnload", 1, 0, f"{ps['code']} pick", ("CAL_CONV_PICKED", out_cidx), "")],
                st_idx: [(ctu_swap_s, "LoadUnload", 1, 1, f"Swap @ STD{ps['std_num']}", ("DELIVER", (pidx, ctu_gv)), "")],
                pt32_idx: [(ctu_empty_s, "LoadUnload", 0, 1, "Drop empty Oricon @ 32", ("CAL_PT32_DROP", pidx), "")],
            }
            steps = []
            for k in range(n_seq):
                if k == 0:
                    ts = 0.0
                elif k <= pt1_idx:
                    ts = base_ts[k]
                elif k <= st_idx:
                    ts = base_ts[k] if net.cells[seq[k]].cause in line_causes else base_ts[k] * go_sc
                else:
                    ts = base_ts[k] if net.cells[seq[k]].cause in line_causes else base_ts[k] * bk_sc
                if k < pt1_idx:
                    st_str, fc, ec, note_s = "EmptyTravel", 0, 0, "Bãi→C→1"
                elif k <= st_idx:
                    st_str, fc, ec, note_s = "LoadedTravel", 1, 0, f"→FUSER STD{ps['std_num']}"
                elif k <= pt32_idx:
                    st_str, fc, ec, note_s = "EmptyTravel", 0, 1, "→EmptyBoxReturn (32)"
                else:
                    st_str, fc, ec, note_s = "EmptyTravel", 0, 0, "→Bãi chờ CTU"
                steps.append({"cid": seq[k], "travel_s": ts, "state": st_str, "full": fc, "empty": ec, "note": note_s, "dwells": dwells_map.get(k, [])})
            start_cal_mover(v, steps, now, ("CAL_CTU_DEPOT_ENTER", chosen), already_at_first_cell=True, keep_last_cell=True)

    push(takt_s, "TICK", 1)
    sim_end_s = active_horizon_s
    while pq:
        now, _, kind, payload = heapq.heappop(pq)
        if now > active_horizon_s + 1e-6:
            break
        if kind == "MOVER_ARRIVE":
            m_obj, p_cid, c_cid, s_idx = payload
            m_obj.curr_cell = c_cid
            m_obj.step_idx = s_idx
            m_obj.dwell_idx = 0
            release_cell(p_cid, m_obj, now)
            if p_cid in cal_ctu_depot.bay_to_rc:
                cal_ctu_depot.on_bay_released(p_cid, m_obj.vid, now, start_cal_mover, "CAL_CTU_DEPOT_ARRIVED")
            ev_arr = m_obj.steps[s_idx].get("on_arrive")
            if ev_arr is not None:
                push(now, ev_arr[0], ev_arr[1])
            run_dwell_or_advance(m_obj, now)
        elif kind == "MOVER_DWELL_NEXT":
            run_dwell_or_advance(payload, now)
        elif kind == "CAL_ACR_AISLE_EXIT":
            b_ex, l_ex = payload
            lk = cal_acr_aisle_lock[(b_ex, l_ex)]
            if lk[1] > 0:
                lk[1] -= 1
                if lk[1] == 0:
                    lk[0] = ""
            try_acr(now)
        elif kind == "CAL_ACR_RET":
            try_acr(now)
        elif kind == "TICK":
            tick_no = payload
            stopped = False
            for pidx, ps in enumerate(parts_state):
                prev_h = ps["on_hand"]
                ps["on_hand"] -= ps["usage"]
                if rec_h > 0.0 and now <= rec_h and prev_h > 1e-9:
                    if math.ceil(max(0.0, ps["on_hand"]) / ps["qty"] - 1e-9) < math.ceil(prev_h / ps["qty"] - 1e-9):
                        cal_op_swaps.append([0, int(round(now * 10.0)), ps["std_num"] - 1])
                if ps["on_hand"] < -1e-9:
                    if rec_h > 0.0 and now <= rec_h:
                        inv_stockouts.append([round(now, 1), pidx])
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
                    if rec_h > 0.0 and now <= rec_h:
                        inv_orders.append([round(now, 1), pidx])
            if stopped:
                break
            try_acr(now)
            try_ctu(now)
            if tick_no < n_shifts * machines_per_shift:
                push((tick_no + 1) * takt_s, "TICK", tick_no + 1)
        elif kind == "ACR_DONE":
            req_t, pidx, vis_blk = payload
            out_cidx: int | None = None
            if rec_h > 0.0 and now <= rec_h:
                out_cidx = len(cal_conv_items)
                cal_conv_items.append([0 if vis_blk == 1 else 1, int(round(now * 10.0)), int(round((now + conv_s) * 10.0)), int(round((active_horizon_s + 60.0) * 10.0)), pidx])
            push(now + conv_s, "CONV_DONE", (req_t, pidx, out_cidx))
            try_acr(now)
        elif kind == "CONV_DONE":
            req_t, pidx, out_cidx = payload
            ctu_q.append((now, req_t, pidx, out_cidx))
            try_ctu(now)
        elif kind == "CAL_CONV_PICKED":
            if payload is not None and rec_h > 0.0 and payload < len(cal_conv_items):
                cal_conv_items[payload][3] = int(round(now * 10.0))
        elif kind == "CAL_PT32_DROP":
            if rec_h > 0.0 and now <= rec_h:
                cal_conv_items.append([4, int(round(max(0.0, now - ctu_empty_s) * 10.0)), int(round(now * 10.0)), int(round((now + 45.0) * 10.0)), payload])
        elif kind == "DELIVER":
            pidx, g_vidx = payload
            parts_state[pidx]["on_hand"] += parts_state[pidx]["qty"]
            parts_state[pidx]["on_order"] -= 1
            trips_completed += 1
            if rec_h > 0.0 and now <= rec_h:
                inv_deliveries.append([round(now, 1), pidx, g_vidx, round(parts_state[pidx]["on_hand"], 2)])
                cal_v_swaps.append([0, int(round(max(0.0, now - ctu_swap_s) * 10.0)), int(round(now * 10.0)), parts_state[pidx]["std_num"] - 1, g_vidx])
        elif kind == "CAL_CTU_DEPOT_ENTER":
            cal_ctu_depot.begin_return_entry(payload, now, start_cal_mover, "CAL_CTU_DEPOT_ARRIVED")
        elif kind == "CAL_CTU_DEPOT_ARRIVED":
            d_vid, d_r, d_p = payload
            cal_ctu_depot.on_depot_step_arrived(d_vid, d_r, d_p, now, start_cal_mover, "CAL_CTU_DEPOT_ARRIVED", try_ctu)
        elif kind == "CTU_DONE":
            try_ctu(now)

    # Flush blocked movers up to sim_end_s
    for m in list(net.active_movers):
        if m.blocked_since is not None and m.blocked_since < sim_end_s:
            m.tracker.add_interval(
                m.blocked_since, sim_end_s, "Blocked", active_horizon_s, rec_h,
                [m.blocked_pos], m.blocked_full, m.blocked_empty,
                f"{m.blocked_cause} wait", blk_cause=m.blocked_cause,
            )
            m.blocked_since = None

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
                    if c1 - seg_item[0] >= 0.02:
                        clipped.append([round(seg_item[0], 2), round(c1, 2), seg_item[2], seg_item[3], seg_item[4], seg_item[5], seg_item[6]])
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
    cal_blk = _summarize_blocking({"ACR": acrs, "CTU": ctus, "AGV": [], "AMM": []}, trace_h, max(1.0, trace_h / shift_s), use_sh1=True)
    trace_obj = {
        "label": label,
        "horizon_s": round(trace_h, 1),
        "n_shifts": max(1, math.ceil(trace_h / shift_s)),
        "shift_s": shift_s,
        "machines_per_shift": machines_per_shift,
        "takt_s": takt_s,
        "fleet_counts": {"ACR": n_acr, "CTU": n_ctu, "AGV": 0, "AMM": 0},
        "first_stop_s": round(stop_time_s, 1) if stop_time_s is not None else None,
        "first_stop_info": stop_part,
        "stockouts": ([{"t": round(stop_time_s, 1), "mode": "CTU", "part_no": stop_part, "unit": "FUSER", "std": ""}] if stop_time_s is not None else []),
        "door_passages_h": round((sum(v.trips for v in ctus) * 2) / (sim_end_s / 3600.0), 1),
        "door_peak_h": round((sum(v.trips for v in ctus) * 2) / (sim_end_s / 3600.0), 1),
        "blocked_summary": cal_blk,
        "vehicles": veh_traces,
        "skus_local": [
            [ps["code"], f"FUSER Oricon {ps['code']}", "FUSER", f"STD{ps['std_num']}", ps["std_num"], 0, round(ps["usage"], 4), round(ps["qty"], 4)]
            for ps in parts_state
        ],
        "inv": {
            "sku_cfg": inv_sku_cfg,
            "orders": inv_orders,
            "dispatches": inv_dispatches,
            "deliveries": inv_deliveries,
            "stockouts": inv_stockouts,
        },
        "conv_items": cal_conv_items,
        "v_swaps": cal_v_swaps,
        "op_swaps": cal_op_swaps,
    }
    return summary, trace_obj


# ---------------------------------------------------------------------------
# Full Sweep Orchestrator
# ---------------------------------------------------------------------------
def _compute_station_rack_configs(
    stations: list[StationMeta],
    skus: list[BomSku] | None = None,
) -> dict[tuple[str, str], dict[str, Any]]:
    """Compute realistic per-shift rear rack sizing (1..3 tiers + lean aux rack) under unified Takt-115s 1.15xP95 PULL."""
    if skus is None:
        _, skus, _ = load_inputs()
    by_std: dict[tuple[str, str], list[BomSku]] = {}
    for b in skus:
        if b.mode in ("CTU", "AGV"):
            by_std.setdefault((b.unit, b.std), []).append(b)
    takt = 115.0
    spd = 25.0 / 60.0
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for st in stations:
        lst = by_std.get((st.unit, st.std), [])
        total_phys = 0
        peak_need = 0
        fast11_codes: list[str] = []
        for b in lst:
            if b.mode == "CTU":
                go_s = b.ctu_go_m / spd
                base_lt = 340.0 + 194.0 + 13.0 + go_s + 13.0
                # Reference 11 fast-moving codes (>3 boxes CTU / >2 boxes AGV under legacy rigid assumptions)
                design_lt = base_lt + 3.0 * 340.0 + 450.0 + 450.0
                thresh_lt = base_lt + 2.0 * 340.0 + 450.0 + 450.0
                thresh_pcs = math.ceil(thresh_lt / takt) * b.usage
                des_b = max(3, math.ceil(design_lt / b.sec_per_box) + 1)
                if thresh_pcs + b.qty_box > des_b * b.qty_box:
                    des_b = math.ceil((thresh_pcs + b.qty_box) / b.qty_box)
                if des_b > 3:
                    fast11_codes.append(b.part_no)
                # Agreed Takt-115s PULL physical box requirement (base_lt + 2 x Takt = +230 s)
                trig_lt = base_lt + 2.0 * takt
                rop = max(b.usage, math.ceil(trig_lt / takt) * b.usage)
                phys_b = 1 if rop < b.qty_box else (math.ceil(rop / b.qty_box) + 1)
            else:
                go_s = max(40.0, b.agv_go_m) / spd
                base_lt = 300.0 + go_s + 100.0
                design_lt = base_lt + 300.0 + 550.0 + 350.0
                thresh_lt = base_lt + 420.0 + 350.0
                thresh_pcs = max(b.qty_box, math.ceil(thresh_lt / takt) * b.usage)
                des_b = max(2, math.ceil(design_lt / b.sec_per_box) + 1)
                if thresh_pcs + b.qty_box > des_b * b.qty_box:
                    des_b = math.ceil((thresh_pcs + b.qty_box) / b.qty_box)
                if des_b > 2:
                    fast11_codes.append(b.part_no)
                # Agreed Takt-115s PULL physical box requirement (base_lt + 2 x Takt = +230 s)
                trig_lt = base_lt + 2.0 * takt
                rop = max(b.usage, math.ceil(trig_lt / takt) * b.usage)
                phys_b = 1 if rop < b.qty_box else (math.ceil(rop / b.qty_box) + 1)
            total_phys += phys_b
            if phys_b > peak_need:
                peak_need = phys_b
        # Lean rear rack sizing: remove wasteful aux racks (keep ONLY the 4 ultra-fast >50 box/shift stations)
        aux_rack = peak_need >= 4 or total_phys >= 12
        if aux_rack or peak_need >= 4 or total_phys >= 9:
            rear_tiers = 3
        elif total_phys >= 6:
            rear_tiers = 2
        else:
            rear_tiers = 1
        if st.ctu_cnt > 0 and st.agv_cnt > 0:
            sup_mode = "ORI+NON_ORI"
        elif st.ctu_cnt > 0:
            sup_mode = "ORI"
        elif st.agv_cnt > 0:
            sup_mode = "NON_ORI"
        else:
            sup_mode = "NONE"
        out[(st.unit, st.std)] = {
            "rear_tiers": rear_tiers,
            "aux_rack": aux_rack,
            "phys_boxes": total_phys,
            "peak_need": peak_need,
            "std_supply_mode": sup_mode,
            "fast11_codes": fast11_codes,
        }
    return out


def build_geometry_payload(stations: list[StationMeta], skus: list[BomSku] | None = None) -> dict[str, Any]:
    """Export exact 1:1 Total layout.2 & PTHTCT warehouse/workshop layout for 2D Canvas and 3D Three.js."""
    net = ControlPointNetwork(enable_blocking=True)
    rack_cfg_map = _compute_station_rack_configs(stations, skus)
    # 8 continuous double-sided North-South 5-tier rack columns per AMS Block (4 + 4 around center pillar aisle)
    # Exact 1:1 Total layout.2: Block 2 Rack 3 (X=-84.15) & Rack 7 (X=-71.60) split around concrete pillars at Z=+10.30
    ams_racks = []
    for r_idx, rx in enumerate(AMS_RACK_XS):
        # Block 3 (North): continuous Z = -20.50 .. -1.80 (length 18.70 m)
        ams_racks.append({"block": "Block 3", "col": r_idx, "x": rx, "z": -11.15, "w": AMS_RACK_W, "d": 18.70})
        # Block 2 (South): continuous Z = +1.80 .. +20.50, notched at Z=+10.30 on Rack 3 & Rack 7 for concrete pillars
        if r_idx in (3, 7):
            ams_racks.append({"block": "Block 2", "col": r_idx, "x": rx, "z": 5.55, "w": AMS_RACK_W, "d": 7.50})
            ams_racks.append({"block": "Block 2", "col": r_idx, "x": rx, "z": 15.90, "w": AMS_RACK_W, "d": 9.20})
        else:
            ams_racks.append({"block": "Block 2", "col": r_idx, "x": rx, "z": 11.15, "w": AMS_RACK_W, "d": 18.70})
    ams_pillars = [{"x": px, "z": pz, "w": 0.95, "d": 0.95} for px, pz in AMS_PILLAR_COORDS]

    # Conventional non-Oricon East-West warehouse rack blocks (per Total layout.2 embedded drawing)
    conv_racks = []
    for rx, rw in ((-45.5, 11.5), (-27.0, 9.5)):
        for rz in (-19.5, -16.8, -14.1, -11.4):
            if rx == -27.0 and rz > -13.0:
                continue  # keep clear of AGV staging & yellow A
            conv_racks.append({"x": rx, "z": rz, "w": rw, "d": 1.45})
    for rx, rw in ((-25.0, 13.0), (-10.5, 8.5)):
        for rz in (12.0, 15.0, 18.0, 21.0):
            conv_racks.append({"x": rx, "z": rz, "w": rw, "d": 1.45})

    fuser_special_by_std = {
        7: "k7_clean_glue",
        9: "k9_glue",
        17: "k17_press_chk",
        19: "k19_unit_clean",
        20: "k20_final_chk",
    }

    return {
        "lines": [
            {
                "unit": u,
                "corridor": CORRIDOR_OF_UNIT[u],
                "x": LINE_ORIGIN_X[u],
                "z": LINE_CENTER_Z[u],
                "length": LINE_LENGTH_M,
                "width": LINE_WIDTH_M,
                "has_fuser_special": (u == "FUSER"),
            }
            for u in UNITS_ORDER
        ],
        "stations": [
            {
                "unit": s.unit,
                "corridor": s.corridor,
                "std": s.std,
                "std_num": s.std_num,
                "st_code": UNITS_ORDER.index(s.unit) * 20 + (s.std_num - 1),
                "k_code": s.k_code,
                "std_side": "E" if s.std_num == 10 else "W",
                "special_equip": fuser_special_by_std.get(s.std_num, "") if s.unit == "FUSER" else "",
                "ctu_b": s.ctu_boxes,
                "amm_b": s.amm_boxes,
                "agv_b": s.agv_boxes,
                "tot_b": s.total_boxes,
                "ctu_cnt": s.ctu_cnt,
                "amm_cnt": s.amm_cnt,
                "agv_cnt": s.agv_cnt,
                "x": s.x_m,
                "z": s.z_m,
                "rack_z": station_rack_z(s.unit, s.std_num),
                "h": s.heading_rad,
                "src": s.dist_source,
                **rack_cfg_map[(s.unit, s.std)],
            }
            for s in stations
        ],
        "shutter": {"x": 0.0, "z_min": -2.4, "z_max": 2.4, "z_out": SHUTTER_Z_OUT, "z_ret": SHUTTER_Z_RET},
        "ev_corridor": {"x": EV_CORRIDOR_X, "z": 0.0, "w": 3.0, "d": 44.0, "label": "EV"},
        "warehouse": {
            "ams_aisle_xs": list(AMS_LANE_XS),
            "ams_rack_xs": list(AMS_RACK_XS),
            "ams_lane_xs": list(AMS_LANE_XS),
            "ams_east_hwy_x": AMS_EAST_HWY_X,
            "ams_home_x": AMS_HOME_X,
            "ams_z_b3": list(AMS_Z_B3),
            "ams_z_b2": list(AMS_Z_B2),
            "ams_racks": ams_racks,
            "ams_pillars": ams_pillars,
            "main_conveyors": [
                {"x": -64.0, "z": 0.0, "w": 0.9, "d": 42.6, "dir": "NS"},
                {"x": -62.4, "z": 0.40, "w": 0.9, "d": 43.4, "dir": "NS"},
                {"x": -63.2, "z": -20.85, "w": 2.5, "d": 0.9, "dir": "EW"},
                {"x": -63.63, "z": 20.85, "w": 3.36, "d": 0.9, "dir": "EW"},
            ],
            "feeder_conveyors": [
                {"x": -64.90, "z": -17.35, "w": 1.3, "d": 1.0, "label": "VirtualExitBlock3", "kind": "exit_b3"},
                {"x": -64.88, "z": -7.0, "w": 0.86, "d": 9.0, "label": "VirtualEnterBlock3", "kind": "enter_b3"},
                {"x": -64.90, "z": 3.0, "w": 1.3, "d": 1.0, "label": "VirtualExitBlock2", "kind": "exit_b2"},
                {"x": -64.88, "z": 16.40, "w": 0.86, "d": 9.8, "label": "VirtualEnterBlock2", "kind": "enter_b2"},
                {"x": -59.5, "z": -5.5, "w": 5.4, "d": 1.0, "label": "Oricon Gate / PLC tổng", "kind": "inbound_gate"},
                {"x": -61.45, "z": 4.0, "w": 1.90, "d": 1.0, "label": "VirtualExit (Pt1)", "kind": "pt1_exit"},
                {"x": -61.10, "z": -15.20, "w": 1.70, "d": 1.0, "label": "Cổng xuất NG (2 Oricon)", "kind": "ng_exit", "capacity_boxes": 2},
            ],
            "oricon_gate": {"x": -59.6, "z": -5.5},
            "plc_cabinet": {"x": -63.20, "z": -22.15, "w": 0.96, "d": 0.56, "h": 1.68, "label": "Tủ PLC băng tải"},
            "qr_opcenter_gate": {"x": -62.40, "z": -20.05, "w": 1.06, "d": 0.42, "h": 1.48, "label": "Đầu đọc QR (Opcenter)"},
            "matecon_pcs": [
                {
                    "id": "matecon_acr",
                    "role": "ACR",
                    "side": "left",
                    "software": "YY2_Z151.002.006",
                    "x": -63.98,
                    "z": 21.70,
                    "w": 0.56,
                    "d": 0.72,
                    "h": 1.48,
                    "facing": "+Z",
                    "label": "Matecon ACR",
                },
                {
                    "id": "matecon_ctu",
                    "role": "CTU",
                    "side": "right",
                    "software": "YY2_Z152.002.007",
                    "x": -63.36,
                    "z": 21.70,
                    "w": 0.56,
                    "d": 0.72,
                    "h": 1.48,
                    "facing": "+Z",
                    "label": "Matecon CTU",
                },
            ],
            "ng_pallets": [
                {"x": -60.50, "z": -17.35, "w": 1.10, "d": 1.10, "boxes": 2},
                {"x": -59.15, "z": -17.35, "w": 1.10, "d": 1.10, "boxes": 0},
            ],
            # Single 1-way CLOCKWISE closed loop (100% matching on-line AMS conveyor flow):
            #   West belt (x=-64.0): strictly NORTH (z: +20.85 -> -20.85)
            #   North U-turn (z=-20.85): WEST -> EAST (-64.0 -> -62.4)
            #   East belt (x=-62.4): strictly SOUTH (z: -20.85 -> +20.85)
            #     -> Outbound (sky-blue lid): leaves West exits -> West NORTH -> North U-turn -> East SOUTH -> turns EAST into Pt1 (Z=+4.0) & STOPS!
            #     -> Inbound (emerald-green lid): enters East belt at Cổng nhập kho (Z=-5.5) -> East SOUTH -> South U-turn -> West NORTH -> green VirtualEnter buffers!
            #   South U-turn (z=+20.85): EAST -> WEST (-62.4 -> -64.0)
            "conv_routes": {
                # Outbound (ACR -> West belt NORTH -> North U-turn -> East belt SOUTH -> stops at Pt1 Exit Z=+4.0, NEVER passes South of Pt1!)
                "0": [[-65.35, -17.35], [-64.0, -17.35], [-64.0, -20.85], [-62.4, -20.85], [-62.4, 4.0], [-60.78, 4.0]],
                "1": [[-65.35, 3.0], [-64.0, 3.0], [-64.0, -20.85], [-62.4, -20.85], [-62.4, 4.0], [-60.78, 4.0]],
                # Full HAN-CON from Block 2 exits down AMS East conveyor straight to CELL-入庫 (Z=14) & purple cross-spur -> HAN_C棚 (Z=17.6)
                "5": [[-65.35, 3.0], [-64.0, 3.0], [-64.0, -20.85], [-62.4, -20.85], [-62.4, 17.60], [-61.60, 17.60]],
                # Inbound (Oricon Gate Z=-5.5 -> East belt SOUTH -> South U-turn -> West belt NORTH -> long parallel green Enter buffers!)
                "2": [[-56.8, -5.5], [-59.6, -5.5], [-62.4, -5.5], [-62.4, 20.85], [-64.0, 20.85], [-64.0, -2.5], [-64.88, -2.5], [-64.88, -7.1]],
                "3": [[-56.8, -5.5], [-59.6, -5.5], [-62.4, -5.5], [-62.4, 20.85], [-64.0, 20.85], [-64.0, 19.8], [-64.88, 19.8], [-64.88, 15.3]],
                # Empty Oricon return stub at Point 32
                "4": [[-13.2, 4.0], [-16.6, 4.0]],
            },
            "ev_shafts": [
                {"x": -56.2, "z": -5.5, "w": 3.2, "d": 3.8, "label": "EV1"},
                {"x": -37.60, "z": -15.50, "w": 3.2, "d": 3.6, "label": "EV2"},
                {"x": -37.60, "z": 1.85, "w": 3.2, "d": 2.8, "label": "EV3"},
            ],
            "conv_racks": conv_racks,
            "han_c_spec": {
                "x": HANC_RACK_XY[0], "z": HANC_RACK_XY[1],
                "w": 7.0, "d": 0.92, "tiers": 8, "lanes": 1, "boxes": 96, "pa": "PA 2",
            },
            "cellcon_racks": [
                {
                    "idx": i + 1, "x": CELLCON_RACK_X, "z": rz,
                    "w": 2.90, "d": 0.52, "tiers": 12, "lanes": 2, "boxes": 288,
                    "line": UNITS_ORDER[i],
                }
                for i, rz in enumerate(CELLCON_RACK_ZS)
            ],
            "cell_in_robot": {
                "x": CELL_IN_ROBOT_XY[0], "z": CELL_IN_ROBOT_XY[1],
                "w": 1.32, "d": 3.60, "label": "Robot xám CELL-入庫",
            },
            "cellcon_sorter": {
                "x": CELLCON_SORTER_XY[0], "z": CELLCON_SORTER_XY[1],
                "w": 1.87, "d": 1.38, "label": "空CELL-C分類位置 + Baffa",
            },
            "pt32_return": {"x": EMPTY_BAY_XY[0], "z": EMPTY_BAY_XY[1], "track_x": -13.0, "track_z": 4.0, "w": 3.6, "d": 3.0},
        },
        "charging_points": [
            {
                "id": "chg_ctu", "fleet": "CTU", "code": "C", "model": "D-Broad",
                "x": CTU_CHARGE_XY[0], "z": CTU_CHARGE_XY[1],
                "unit_x": CTU_CHARGE_XY[0], "unit_z": round(CTU_CHARGE_XY[1] + 1.06, 2),
                "pad_dir": "-Z", "has_top_box": False,
                "color": "#0284c7", "ring": "#0f2c3f", "charge_s": 20,
                "cell_ref": "AR120",
                "label_vi": "Điểm sạc CTU (C · 20 s)",
                "label_ja": "CTU充電 (C・20秒)",
            },
            {
                "id": "chg_amm", "fleet": "AMM", "code": "A", "model": "D-Broad",
                "x": AMM_CHARGE_XY[0], "z": AMM_CHARGE_XY[1],
                "unit_x": round(AMM_CHARGE_XY[0] + 1.06, 2), "unit_z": AMM_CHARGE_XY[1],
                "pad_dir": "-X", "has_top_box": False,
                "color": "#65a30d", "ring": "#0f2c3f", "charge_s": 20,
                "cell_ref": "AZ131",
                "label_vi": "Điểm sạc AMM (A · 20 s)",
                "label_ja": "AMM充電 (A・20秒)",
            },
            {
                "id": "chg_agv", "fleet": "AGV", "code": "A", "model": "D-Broad",
                "x": AGV_CHARGE_XY[0], "z": AGV_CHARGE_XY[1],
                "unit_x": round(AGV_CHARGE_XY[0] + 1.06, 2), "unit_z": AGV_CHARGE_XY[1],
                "pad_dir": "-X", "has_top_box": False,
                "color": "#eab308", "ring": "#dc2626", "charge_s": 20,
                "cell_ref": "CH107",
                "label_vi": "Điểm sạc AGV (A · 20 s)",
                "label_ja": "AGV充電 (A・20秒)",
            },
            {
                "id": "chg_acr_b3", "fleet": "ACR", "code": "R", "model": "D-Broad",
                "x": ACR_CHARGE_B3_XY[0], "z": ACR_CHARGE_B3_XY[1],
                "dock_x": AMS_EAST_HWY_X, "dock_z": AMS_Z_B3[AMS_PORT_Z_IDX[1]["chg"]],
                "unit_x": -64.86, "unit_z": AMS_Z_B3[AMS_PORT_Z_IDX[1]["chg"]],
                "pad_dir": "-X", "has_top_box": True, "conveyor_power": True,
                "color": "#7c3aed", "ring": "#dc2626", "charge_s": int(ACR_OPP_CHARGE_S),
                "cell_ref": "AMS-B3",
                "label_vi": "Điểm sạc ACR (B3)",
                "label_ja": "ACR充電 (B3)",
            },
            {
                "id": "chg_acr_b2", "fleet": "ACR", "code": "R", "model": "D-Broad",
                "x": ACR_CHARGE_B2_XY[0], "z": ACR_CHARGE_B2_XY[1],
                "dock_x": AMS_EAST_HWY_X, "dock_z": AMS_Z_B2[AMS_PORT_Z_IDX[0]["chg"]],
                "unit_x": -64.86, "unit_z": AMS_Z_B2[AMS_PORT_Z_IDX[0]["chg"]],
                "pad_dir": "-X", "has_top_box": True, "conveyor_power": True,
                "color": "#7c3aed", "ring": "#dc2626", "charge_s": int(ACR_OPP_CHARGE_S),
                "cell_ref": "AMS-B2",
                "label_vi": "Điểm sạc ACR (B2)",
                "label_ja": "ACR充電 (B2)",
            },
        ],
        "zones": {
            "ams_block3": {"x": -79.65, "z": -11.15, "w": 24.4, "d": 20.8, "label": "AMS Block 3 (8 dãy · 5 tầng)"},
            "ams_block2": {"x": -79.65, "z": 11.15, "w": 24.4, "d": 20.8, "label": "AMS Block 2 (8 dãy · 5 tầng)"},
            "conveyor_out": {"x": -63.2, "z": 0.0, "w": 2.8, "d": 43.0, "label": "Băng tải dọc AMS"},
            "empty_bay": {"x": EMPTY_BAY_XY[0], "z": EMPTY_BAY_XY[1], "w": 3.6, "d": 3.0, "label": "Trả vỏ Oricon (32)"},
            "ctu_home": {"x": -41.15, "z": 13.60, "w": 10.2, "d": 15.8, "label": "Bãi chờ CTU"},
            "han_c_rack": {"x": HANC_RACK_XY[0], "z": HANC_RACK_XY[1], "w": 7.0, "d": 0.96, "label": "Giá HAN_C棚 (7 m · 96 vỏ)"},
            "cellcon_racks": {"x": CELLCON_RACK_X, "z": 14.00, "w": 3.2, "d": 4.0, "label": "4 giá CELL-CON (12 tầng)"},
            "cellcon_sorter": {"x": CELLCON_SORTER_XY[0], "z": CELLCON_SORTER_XY[1], "w": 2.1, "d": 1.6, "label": "Phân loại vỏ P/S + Baffa"},
            "amm_home": {"x": -47.4, "z": 11.6, "w": 2.6, "d": 6.0, "label": "Bãi chờ AMM"},
            "agv_staging": {"x": -13.50, "z": -12.75, "w": 12.6, "d": 11.0, "label": "Bãi chờ & soạn AGV"},
        },
        "tracks": net.export_track_polylines(),
    }


def _eval_cfg_worker(args: tuple[list[BomSku], SimConfig]) -> tuple[dict[str, Any], dict[str, Any] | None]:
    skus, cfg = args
    return run_integrated_scenario(skus, cfg)


def run_all() -> dict[str, Any]:
    t0 = time.perf_counter()
    excel_diff = run_excel_diff()
    spec, skus, stations = load_inputs()

    # Verify ControlPoint geometric clearance upfront (fail-closed)
    cp_check = ControlPointNetwork(enable_blocking=True)
    min_cp_m, min_cp_pair = cp_check.verify_min_cell_clearance(1.75)

    # 1. Calibration: FlexSim 2025 23-part FUSER
    cal_1x1, tr_cal_1x1 = run_fuser23_calibration(stations, 1, 1, "FUSER-23: 1 ACR + 1 CTU (Stop benchmark)")
    cal_3x5, tr_cal_3x5 = run_fuser23_calibration(stations, 3, 5, "FUSER-23: 3 ACR + 5 CTU (Home-queue blocked)")

    # Collect all scenario configs and execute in parallel across CPU cores
    batch_items: list[tuple[str, str | None, SimConfig]] = []

    # 2. Fleet Baseline Grid (2.0 m ControlPoint non-overtaking network, Excel v2 specs)
    for n in (7, 8, 9, 10):
        batch_items.append(("acr_grid", None, SimConfig(f"ACR={n} (Chỉ xuất hàng + HAN-CON)", n_acr=n, n_ctu=28, n_agv=20, n_amm=2)))
    for n in (20, 21, 22, 23, 24, 25, 26, 27, 28):
        batch_items.append(("ctu_grid", None, SimConfig(f"CTU={n} (1-1, 25 m/ph, sạc 20s, A=100%)", n_acr=12, n_ctu=n, n_agv=20, n_amm=2)))
    for n in (12, 13, 14, 15, 16, 17, 18, 19):
        batch_items.append(("agv_grid", None, SimConfig(f"AGV={n} (V/W gốc A, ≤3 khác CĐ, 100+100s)", n_acr=12, n_ctu=28, n_agv=n, n_amm=2)))
    for n in (1, 2, 3):
        batch_items.append(("amm_grid", None, SimConfig(f"AMM={n} (≤6 Cellcon, 127s/hộp, sạc 20s)", n_acr=12, n_ctu=28, n_agv=20, n_amm=n)))

    # 3. Sensitivity Sweeps
    q1_specs = [
        ("Inbound 0 (chỉ Outbound + HAN-CON)", 9, 0.0, "uniform", None),
        ("Inbound 150 th/ngày (đều)", 11, 150.0, "uniform", None),
        ("Inbound 300 th/ngày (đều) · 13 ACR", 13, 300.0, "uniform", None),
        ("Inbound 300 th/ngày (đều) · 14 ACR", 14, 300.0, "uniform", None),
        ("Inbound 300 th/ngày (2 sóng cao điểm) · 14 ACR", 14, 300.0, "two_wave_peak", None),
        ("Inbound 300 th/ngày (chia Block 50:50 = 7+7)", 14, 300.0, "uniform", (7, 7, 0.50)),
        ("Inbound 300 th/ngày (chia Block 60:40 = 9+6)", 15, 300.0, "uniform", (9, 6, 0.60)),
        ("Inbound 516 th/ngày (cân bằng 1:1) · 16 ACR", 16, 516.0, "uniform", None),
        ("Inbound 516 th/ngày (cân bằng 1:1) · 17 ACR", 17, 516.0, "uniform", None),
        ("Inbound 516 th/ngày (2 sóng cao điểm) · 17 ACR", 17, 516.0, "two_wave_peak", None),
        ("Inbound 516 th/ngày (2 sóng) · 18 ACR", 18, 516.0, "two_wave_peak", None),
    ]
    for lbl, na, inb, pat, spl in q1_specs:
        batch_items.append(("q1_inbound", None, SimConfig(lbl, n_acr=na, n_ctu=28, n_agv=20, n_amm=2, inbound_boxes_per_shift=inb, inbound_pattern=pat, acr_block_split=spl)))

    batch_items.extend([
        ("q2_conveyor", None, SimConfig("Băng tải 97 s (1 chiều · đệm 20 thùng) · 9 ACR / 25 CTU", n_acr=9, n_ctu=25, n_agv=16, n_amm=2, conv_total_s=97.0, conv_out_capacity=20)),
        ("q2_conveyor", None, SimConfig("Băng tải 194 s (97+97 s · đệm 20 thùng) · 9 ACR / 25 CTU", n_acr=9, n_ctu=25, n_agv=16, n_amm=2, conv_total_s=194.0, conv_out_capacity=20)),
        ("q2_conveyor", None, SimConfig("Băng tải 194 s · đệm ra hẹp 8 thùng (chặn ngược ACR)", n_acr=9, n_ctu=25, n_agv=16, n_amm=2, conv_total_s=194.0, conv_out_capacity=8)),
        ("q2_conveyor", None, SimConfig("Băng tải 194 s · đệm không giới hạn (lý thuyết)", n_acr=9, n_ctu=25, n_agv=16, n_amm=2, conv_total_s=194.0, conv_out_capacity=0)),
        ("q2_conveyor", None, SimConfig("Băng tải 194 s (tắt tải phụ HAN-CON)", n_acr=9, n_ctu=25, n_agv=16, n_amm=2, conv_total_s=194.0, include_hancon_supply=False)),
    ])

    q3_specs = [
        ("Gom tự do (cùng CĐ, gộp trả vỏ, nới 300s, cấp+thu 74s) · 13 AGV", 13, False, False, False, 37.0, 0.0),
        ("Thêm luật ≠ công đoạn (gộp trả vỏ, nới 300s, cấp+thu 74s) · 13 AGV", 13, False, True, False, 37.0, 0.0),
        ("Cắt cứng 300s, ≠ CĐ, tách Under Table, cấp+thu 74s · 15 AGV", 15, True, True, True, 30.0, 0.0),
        ("Chuẩn Excel (2): gốc A, ≠ CĐ, cấp+thu 100s (43+14+43) · 15 AGV", 15, True, True, True, 43.0, 0.0),
        ("Chuẩn Excel (2): gốc A, ≠ CĐ, cấp+thu 100s (43+14+43) · 16 AGV", 16, True, True, True, 43.0, 0.0),
        ("Chuẩn Excel (2): gốc A, ≠ CĐ, cấp+thu 100s (43+14+43) · 17 AGV", 17, True, True, True, 43.0, 0.0),
        ("Dự phòng thao tác AGV chậm (cấp+thu 120s) · 17 AGV", 17, True, True, True, 53.0, 0.0),
        ("Đối chiếu bãi xa cũ (+86 m/vòng như AMM), cấp+thu 100s · 19 AGV", 19, True, True, True, 43.0, -86.0),
        ("Chạy lẻ 1 thùng/chuyến, gốc A, cấp+thu 100s · 27 AGV", 27, True, True, True, 43.0, 0.0),
    ]
    for lbl, ng, strict_w, diff_p, sep_ut, dwell, delta_m in q3_specs:
        mb = 1 if "Chạy lẻ 1" in lbl else 3
        batch_items.append((
            "q3_agv",
            None,
            SimConfig(
                lbl, n_acr=12, n_ctu=28, n_agv=ng, n_amm=2,
                agv_max_batch=mb, agv_strict_window=strict_w,
                agv_different_process_only=diff_p, agv_separate_under_table=sep_ut,
                agv_xyz_dwell_s=dwell, agv_rt_delta_m=delta_m,
            ),
        ))

    q4_specs = [
        ("CTU A=100% · sạc 10 s (C1J cũ) · 25 CTU", 25, 1.00, 10.0, True),
        ("CTU A=100% · sạc 20 s (Excel 2) · 25 CTU", 25, 1.00, 20.0, True),
        ("CTU A=100% · sạc 30 s (RFID thực tế) · 25 CTU", 25, 1.00, 30.0, True),
        ("CTU A=100% · tốc độ đo 0,50/0,164 m/s (sạc 30 s) · 25 CTU", 25, 1.00, 30.0, False),
        ("CTU A=98% · sạc 20 s (Excel 2) · 26 CTU", 26, 0.98, 20.0, True),
        ("CTU A=95% · sạc 20 s (Excel 2) · 27 CTU", 27, 0.95, 20.0, True),
        ("CTU A=90% · sạc 20 s (Excel 2) · 29 CTU", 29, 0.90, 20.0, True),
        ("CTU A=90% · sạc 20 s (Excel 2) · 30 CTU", 30, 0.90, 20.0, True),
        ("CTU A=85% · sạc 20 s (Excel 2) · 31 CTU", 31, 0.85, 20.0, True),
        ("CTU A=27,3% (chạy thử 3/11 OK) · 31 CTU", 31, 0.273, 20.0, True),
    ]
    for lbl, nc, av, chg, xl_sp in q4_specs:
        batch_items.append(("q4_ctu", None, SimConfig(lbl, n_acr=12, n_ctu=nc, n_agv=20, n_amm=2, ctu_availability=av, ctu_charge_s=chg, ctu_use_excel_speed=xl_sp)))

    batch_items.extend([
        ("amm_sens", None, SimConfig("AMM=1 · Chuẩn Excel (2) 127 s/cellcon, max 6", n_acr=12, n_ctu=28, n_agv=20, n_amm=1, amm_max_batch=6)),
        ("amm_sens", None, SimConfig("AMM=1 · Chuẩn Excel (2) 127 s/cellcon, max 5 (chừa 1 ô đổi)", n_acr=12, n_ctu=28, n_agv=20, n_amm=1, amm_max_batch=5)),
        ("amm_sens", None, SimConfig("AMM=1 · KDC cũ 60/60/60 s, mở nắp 1×/chuyến, max 6", n_acr=12, n_ctu=28, n_agv=20, n_amm=1, amm_max_batch=6, amm_lid_per_box=False, amm_open_lid_s=60.0, amm_collect_empty_s=60.0, amm_supply_full_s=60.0, amm_wh_load_per_box_s=60.0, amm_wh_drop_per_box_s=0.0, amm_wh_flat_swap_s=30.0)),
        ("amm_sens", None, SimConfig("AMM=1 · KDC cũ 60/60/60 s, mở nắp MỖI điểm dừng, max 6", n_acr=12, n_ctu=28, n_agv=20, n_amm=1, amm_max_batch=6, amm_lid_per_box=False, amm_lid_per_stop=True, amm_open_lid_s=60.0, amm_collect_empty_s=60.0, amm_supply_full_s=60.0, amm_wh_load_per_box_s=60.0, amm_wh_drop_per_box_s=0.0, amm_wh_flat_swap_s=30.0)),
        ("amm_sens", None, SimConfig("AMM=2 (N+1) · Chuẩn Excel (2) 127 s/cellcon, max 6", n_acr=12, n_ctu=28, n_agv=20, n_amm=2, amm_max_batch=6)),
        ("amm_sens", None, SimConfig("AMM=2 (N+1) · Chuẩn Excel (2) 127 s/cellcon, max 5", n_acr=12, n_ctu=28, n_agv=20, n_amm=2, amm_max_batch=5)),
    ])

    # 3b. Day-1 Initial Stock Sensitivity (PULL WG-5 Slide 6: 0 empty vs 1 box/SKU vs steady PULL ROP)
    batch_items.extend([
        ("q5_init_stock", "4line_rec_init0", SimConfig("Đầu Ngày 1 = 0 (trống trơn 488 mã) · Gói B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, init_stock_mode="zero", record_trace_shift1=True)),
        ("q5_init_stock", "4line_rec_init1", SimConfig("Đầu Ngày 1 = Sẵn 1 thùng/mã · Gói B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, init_stock_mode="one_box", record_trace_shift1=True)),
        ("q5_init_stock", None, SimConfig("Đầu Ngày 1 = Đủ ngưỡng PULL ổn định · Gói B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, init_stock_mode="steady")),
    ])

    # 3c. Realistic Line-Side Rack Policy Sensitivity for the 11 Fast-Moving SKUs (PA B: 59 xe)
    batch_items.extend([
        ("q6_fast11_racks", "fast11_flexible", SimConfig("Linh hoạt theo ngày (giá 1–3 tầng + giá phụ 4 mã nóng) · PA B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, rack_policy="flexible")),
        ("q6_fast11_racks", "fast11_three_tier", SimConfig("Chỉ 1 giá 3 tầng (tối đa 6 th CTU / 5 th AGV · chưa kê giá phụ) · PA B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, rack_policy="three_tier_only")),
        ("q6_fast11_racks", "fast11_rigid", SimConfig("Đối chiếu giả định cũ (ép cứng 3 th CTU / 2 th AGV) · PA B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, rack_policy="rigid_3_2")),
    ])

    # 3d. Hanazaki Confirmed Box-Placement Trigger Sensitivity (all 3 modes: ORI-CON / non-ORI-CON / CELL-CON)
    batch_items.extend([
        ("q7_hanazaki_pull", "pull_box_place", SimConfig("Quy tắc đặt thùng lên bàn + đệm mã nhanh · PA B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, pull_trigger_mode="box_place")),
        ("q7_hanazaki_pull", "pull_legacy_piece", SimConfig("Đối chiếu cách cũ (CTU gọi theo chiếc lẻ) · PA B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, pull_trigger_mode="legacy_piece")),
        ("q7_hanazaki_pull", "pull_box_place_1box", SimConfig("Ép cứng chỉ 1 thùng/mã (không đệm nhóm mã nhanh) · PA B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, pull_trigger_mode="box_place_1box")),
        ("q7_hanazaki_pull", "pull_bp_56", SimConfig("Thử giảm xuống 56 xe (14 ACR, 25 CTU, 15 AGV, 2 AMM) · Đặt thùng lên bàn", n_acr=14, n_ctu=25, n_agv=15, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, pull_trigger_mode="box_place")),
        ("q7_hanazaki_pull", "pull_bp_54", SimConfig("Thử giảm xuống 54 xe (13 ACR, 24 CTU, 15 AGV, 2 AMM) · Đặt thùng lên bàn", n_acr=13, n_ctu=24, n_agv=15, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, pull_trigger_mode="box_place")),
    ])

    # 4. Integrated Recommended End-to-End Packages (+ 5-day zero-overlap replay traces!)
    batch_items.extend([
        ("packages", "4line_flexsim_old", SimConfig("Đối chiếu: Cấu hình FlexSim cũ (3 ACR, 5 CTU, 10 AGV, 1 AMM)", n_acr=3, n_ctu=5, n_agv=10, n_amm=1)),
        ("packages", "4line_rigid_fail", SimConfig("Stress test: Kệ cứng 3-thùng CTU / 2-thùng AGV (9 ACR, 25 CTU, 16 AGV, 2 AMM)", n_acr=9, n_ctu=25, n_agv=16, n_amm=2, rigid_buffers=True)),
        ("packages", "4line_lean", SimConfig("Gói A — Tối thiểu Outbound (Inbound 0, CTU A=100%, Excel 2)", n_acr=9, n_ctu=25, n_agv=15, n_amm=2, inbound_boxes_per_shift=0.0, ctu_availability=1.0, record_trace_shift1=True)),
        ("packages", "4line_recommended", SimConfig("Gói B — Khuyến nghị thực tế (Inbound 300, CTU A=95%, Excel 2)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, record_trace_shift1=True)),
        ("packages", "4line_robust", SimConfig("Gói C — Bền vững cân bằng 1:1 (Inbound 516, 2 sóng, CTU A=90%, Excel 2)", n_acr=18, n_ctu=30, n_agv=17, n_amm=2, inbound_boxes_per_shift=516.0, inbound_pattern="two_wave_peak", ctu_availability=0.90, amm_max_batch=5, record_trace_shift1=True)),
    ])

    # Run lightweight summary-only scenarios across worker processes, and run the 5 heavy trace-recording
    # scenarios in-process (avoiding multi-hundred-MB Windows IPC pickle spikes that can trigger MemoryError).
    n_workers = max(1, min(6, (os.cpu_count() or 4) - 1))
    light_idx = [i for i, (_, _, cfg) in enumerate(batch_items) if not cfg.record_trace_shift1]
    trace_idx = [i for i, (_, _, cfg) in enumerate(batch_items) if cfg.record_trace_shift1]
    batch_out: list[tuple[dict[str, Any], dict[str, Any] | None] | None] = [None] * len(batch_items)
    if light_idx:
        with ProcessPoolExecutor(max_workers=n_workers) as pool:
            light_res = list(pool.map(_eval_cfg_worker, [(skus, batch_items[i][2]) for i in light_idx]))
        for idx, res in zip(light_idx, light_res):
            batch_out[idx] = res
    for idx in trace_idx:
        batch_out[idx] = run_integrated_scenario(skus, batch_items[idx][2])

    buckets: dict[str, list[dict[str, Any]]] = {
        "acr_grid": [], "ctu_grid": [], "agv_grid": [], "amm_grid": [],
        "q1_inbound": [], "q2_conveyor": [], "q3_agv": [], "q4_ctu": [],
        "amm_sens": [], "q5_init_stock": [], "q6_fast11_racks": [], "q7_hanazaki_pull": [], "packages": [],
    }
    traces: dict[str, Any] = {
        "fuser23_1x1": tr_cal_1x1,
        "fuser23_3x5": tr_cal_3x5,
    }
    for (bucket, key, _), pair_res in zip(batch_items, batch_out):
        assert pair_res is not None
        s_res, tr_res = pair_res
        if key is not None:
            s_res["key"] = key
        buckets[bucket].append(s_res)
        if tr_res is not None and key is not None:
            traces[key] = tr_res

    acr_grid = buckets["acr_grid"]
    ctu_grid = buckets["ctu_grid"]
    agv_grid = buckets["agv_grid"]
    amm_grid = buckets["amm_grid"]
    q1_inbound = buckets["q1_inbound"]
    q2_conveyor = buckets["q2_conveyor"]
    q3_agv = buckets["q3_agv"]
    q4_ctu = buckets["q4_ctu"]
    amm_sens = buckets["amm_sens"]
    q5_init_stock = buckets["q5_init_stock"]
    q6_fast11_racks = buckets["q6_fast11_racks"]
    q7_hanazaki_pull = buckets["q7_hanazaki_pull"]
    packages = buckets["packages"]

    elapsed_s = round(time.perf_counter() - t0, 2)
    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "engine_version": "DES v4.0 — 2.0 m FlexSim ControlPoint Network (Zero Overlap · 2026-12-12)",
        "elapsed_s": elapsed_s,
        "cp_network": {
            "total_cells": len(cp_check.cells),
            "min_cell_clearance_m": round(min_cp_m, 3),
            "min_pair": list(min_cp_pair),
        },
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
            "q5_init_stock": q5_init_stock,
            "q6_fast11_racks": q6_fast11_racks,
            "q7_hanazaki_pull": q7_hanazaki_pull,
        },
        "packages": packages,
    }

    OUT_REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_traces_gz(skus, stations, traces)

    # Write concise human-readable verification report
    lines = [
        "=" * 92,
        "AMS 4-LINE DES v4.0 — 2.0 m FLEXSIM CONTROLPOINT NETWORK (ZERO OVERLAP SUMMARY)",
        "=" * 92,
        f"Runtime: {elapsed_s:.2f} s ({n_workers} workers) | Horizon: 5 shifts = 136,850 s active x 5 seeds (11,22,33,44,55)",
        f"ControlPoint Network: {len(cp_check.cells)} cells (~2.0 m, cap=1) | Min clearance: {min_cp_m:.3f} m ({min_cp_pair[0]}<->{min_cp_pair[1]})",
        "Specs: 25 m/min (0.4167 m/s) | Charge 20 s | AGV V/W (origin A) & 100+100 s/box (1-lane lock) | CTU Pt32 13 s | AMM 127 s/cellcon",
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
            f"HAN_C min={r['aux']['hancon_rack_min_boxes']}/{r['params'].get('hancon_rack_capacity', 96)} baffa/sh={r['aux']['hancon_baffa_recycled_per_shift']} "
            f"keyBuf={r['aux']['key_buffers']}"
        )

    rec_pkg = next(p for p in packages if p["key"] == "4line_recommended")
    lines.extend(["", "10. BLOCKING BREAKDOWN BY FLEET & SEGMENT (GÓI B ĐỀ XUẤT):"])
    for fn in ("ACR", "CTU", "AGV", "AMM"):
        bf = rec_pkg["blocked_by_fleet"][fn]
        lines.append(
            f"   - {fn} ({bf['n_veh']:2d} xe): total={bf['total_pct']:5.2f}% ({bf['total_min_per_shift']:5.1f} ph/ngày) | "
            f"track={bf['track_pct']:5.2f}% ({bf['track_min_per_shift']:5.1f} ph) | "
            f"batch_wait={bf['batch_wait_pct']:5.2f}% ({bf['batch_wait_min_per_shift']:5.1f} ph) | "
            f"minor_stop={bf['minor_stop_pct']:5.2f}% ({bf['minor_stop_min_per_shift']:5.1f} ph)"
        )
    top_segs = sorted(rec_pkg["blocked_by_segment"].items(), key=lambda kv: -kv[1]["total_min_per_shift"])
    for skey, sv in top_segs:
        if sv["total_min_per_shift"] > 0:
            lines.append(f"     * {skey:<18s}: {sv['total_min_per_shift']:5.1f} ph/ngày ({sv['share_of_blocked_pct']:4.1f}%) | by_fleet={sv['by_fleet_min_per_shift']}")

    _fmt_table("11. Q5 SENSITIVITY — DAY-1 INITIAL STOCK (PULL WG-5 SLIDE 6, GÓI B 59 XE):", q5_init_stock, "CTU")
    for r in q5_init_stock:
        st = r["aux"]["startup"]
        ready_str = ", ".join(f"{u}={st['line_ready_s'][u]/60:.1f}ph" for u in UNITS_ORDER)
        miss_str = ", ".join(f"{u}={st['day1_missed_machines'][u]:.1f}" for u in UNITS_ORDER)
        lines.append(
            f"     * {r['label']}: all4_ready={st['all_lines_ready_s']/60:.1f}ph ({ready_str}) | "
            f"day1_missed_machines=[{miss_str}] | day1_stops={st['day1_stops']} | day2to5_stops={st['day2to5_stops']} | short_skus={st['short_skus_cnt']}"
        )

    _fmt_table("12. Q6 SENSITIVITY — 11 FAST SKUS RACK POLICY (PA B 59 XE):", q6_fast11_racks, "CTU")
    for r in q6_fast11_racks:
        st = r["stops"]
        lines.append(
            f"     * {r['label']}: policy={r['params'].get('rack_policy')} | "
            f"stops={st['mean_total']} (CTU={st['mean_ctu']}, AGV={st['mean_agv']}, earliest={st['earliest_stop_s']}s) | "
            f"top_skus={st['top_skus']}"
        )

    _fmt_table("13. Q7 SENSITIVITY — BOX-PLACEMENT PULL TRIGGER (ALL 3 MODES: ORI-CON / NON-ORI-CON / CELL-CON):", q7_hanazaki_pull, "CTU")
    for r in q7_hanazaki_pull:
        st = r["stops"]
        lt = r["lead_time_s"]
        lines.append(
            f"     * {r['label']}: trigger={r['params'].get('pull_trigger_mode')} | "
            f"LT CTU={lt['CTU_avg']}/{lt['CTU_p95']}s AGV_p95={lt['AGV_p95']}s AMM_p95={lt['AMM_p95']}s | "
            f"stops={st['mean_total']} ({st['seeds_with_stop']}/{st['n_seeds']}, earliest={st['earliest_stop_s']}s) | "
            f"top_skus={st['top_skus']}"
        )

    OUT_SUMMARY_TXT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def encode_segs_delta(segs: list[list[Any]]) -> list[list[Any]]:
    """Lossless centisecond/centimeter delta encoding for 3x smaller gzip traces."""
    out: list[list[Any]] = []
    prev_t1_cs = 0
    for s in segs:
        t0_cs = round(s[0] * 100)
        t1_cs = round(s[1] * 100)
        pts_cm = [round(c * 100) for c in s[3]]
        out.append([t0_cs - prev_t1_cs, t1_cs - t0_cs, s[2], pts_cm, s[4], s[5], s[6]])
        prev_t1_cs = t1_cs
    return out


def decode_segs(segs: list[list[Any]], trace_encoding: str | None) -> list[list[Any]]:
    """Decode vehicle segments from delta_cs_cm_v1 back to standard [t0, t1, state, pts, full, empty, note]."""
    if trace_encoding != TRACE_ENCODING_DELTA:
        return segs
    out: list[list[Any]] = []
    cur_cs = 0
    for s in segs:
        t0_cs = cur_cs + s[0]
        t1_cs = t0_cs + s[1]
        cur_cs = t1_cs
        out.append([
            round(t0_cs * 0.01, 2),
            round(t1_cs * 0.01, 2),
            s[2],
            [round(c * 0.01, 2) for c in s[3]],
            s[4],
            s[5],
            s[6],
        ])
    return out


def _write_traces_gz(skus: list[BomSku], stations: list[StationMeta], traces: dict[str, Any]) -> Path:
    """Intern repeated vehicle note strings, delta-encode segments (0.01 s / 0.01 m lossless), and write gzip JSON."""
    note_pool_map: dict[str, int] = {}
    note_pool: list[str] = []

    def intern(s: Any) -> int:
        txt = str(s)
        idx = note_pool_map.get(txt)
        if idx is None:
            idx = len(note_pool)
            note_pool_map[txt] = idx
            note_pool.append(txt)
        return idx

    encoded_scenarios: dict[str, Any] = {}
    for sk, sc in traces.items():
        enc_vehs = []
        for v in sc["vehicles"]:
            raw_segs = v["segs"]
            for sg in raw_segs:
                if isinstance(sg[6], str):
                    sg[6] = intern(sg[6])
            nv = dict(v)
            nv["segs"] = encode_segs_delta(raw_segs)
            enc_vehs.append(nv)
        nsc = dict(sc)
        nsc["vehicles"] = enc_vehs
        encoded_scenarios[sk] = nsc

    skus_compact = [
        [
            b.part_no,
            b.part_name,
            b.unit,
            b.std,
            b.std_num,
            MODE_IDX[b.mode],
            round(b.usage, 4),
            round(b.qty_box, 4),
        ]
        for b in skus
    ]
    traces_payload = {
        "trace_encoding": TRACE_ENCODING_DELTA,
        "states": list(FLEXSIM_STATES),
        "colors": json.loads((ASSETS_DIR / "manifest.json").read_text(encoding="utf-8"))["flexsim_state_colors"],
        "note_pool": note_pool,
        "skus": skus_compact,
        "geometry": build_geometry_payload(stations, skus),
        "scenarios": encoded_scenarios,
    }
    raw_bytes = json.dumps(traces_payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    gz_bytes = gzip.compress(raw_bytes, compresslevel=9)
    OUT_TRACES_GZ.write_bytes(gz_bytes)
    if OUT_TRACES_JSON.exists():
        OUT_TRACES_JSON.unlink()
    return OUT_TRACES_GZ


def refresh_traces_only(include_q5_report: bool = False) -> None:
    """Fast path (~45s): re-record 7 5-day replay traces + 488-SKU inventory events (+ optional 5-seed Q5 init stock table)."""
    t0 = time.perf_counter()
    _spec, skus, stations = load_inputs()
    _cal_1x1, tr_cal_1x1 = run_fuser23_calibration(stations, 1, 1, "FUSER-23: 1 ACR + 1 CTU (Stop benchmark)")
    _cal_3x5, tr_cal_3x5 = run_fuser23_calibration(stations, 3, 5, "FUSER-23: 3 ACR + 5 CTU (Home-queue blocked)")
    q5_seeds = (11, 22, 33, 44, 55) if include_q5_report else (11,)
    trace_cfgs = [
        ("4line_lean", False, SimConfig("Gói A — Tối thiểu Outbound (Inbound 0, CTU A=100%, Excel 2)", n_acr=9, n_ctu=25, n_agv=15, n_amm=2, inbound_boxes_per_shift=0.0, ctu_availability=1.0, seeds=(11,), record_trace_shift1=True)),
        ("4line_recommended", False, SimConfig("Gói B — Khuyến nghị thực tế (Inbound 300, CTU A=95%, Excel 2)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, seeds=(11,), record_trace_shift1=True)),
        ("4line_rec_init0", True, SimConfig("Đầu Ngày 1 = 0 (trống trơn 488 mã) · Gói B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, init_stock_mode="zero", seeds=q5_seeds, record_trace_shift1=True)),
        ("4line_rec_init1", True, SimConfig("Đầu Ngày 1 = Sẵn 1 thùng/mã · Gói B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, init_stock_mode="one_box", seeds=q5_seeds, record_trace_shift1=True)),
        ("4line_robust", False, SimConfig("Gói C — Bền vững cân bằng 1:1 (Inbound 516, 2 sóng, CTU A=90%, Excel 2)", n_acr=18, n_ctu=30, n_agv=17, n_amm=2, inbound_boxes_per_shift=516.0, inbound_pattern="two_wave_peak", ctu_availability=0.90, amm_max_batch=5, seeds=(11,), record_trace_shift1=True)),
    ]
    if include_q5_report:
        trace_cfgs.append(
            ("_q5_steady", True, SimConfig("Đầu Ngày 1 = Đủ ngưỡng PULL ổn định · Gói B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, init_stock_mode="steady", seeds=q5_seeds, record_trace_shift1=False))
        )

    n_workers = max(1, min(8, (os.cpu_count() or 4) - 1))
    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        results = list(pool.map(_eval_cfg_worker, [(skus, pcfg) for _, _, pcfg in trace_cfgs]))

    traces: dict[str, Any] = {"fuser23_1x1": tr_cal_1x1, "fuser23_3x5": tr_cal_3x5}
    q5_rows: list[dict[str, Any]] = []
    for (key, is_q5, _), (s_res, tr_res) in zip(trace_cfgs, results):
        if not key.startswith("_"):
            s_res["key"] = key
            assert tr_res is not None
            traces[key] = tr_res
        if is_q5:
            q5_rows.append(s_res)

    out_p = _write_traces_gz(skus, stations, traces)

    if include_q5_report and OUT_REPORT_JSON.exists():
        rep = json.loads(OUT_REPORT_JSON.read_text(encoding="utf-8"))
        rep["sensitivity"]["q5_init_stock"] = q5_rows
        OUT_REPORT_JSON.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        if OUT_SUMMARY_TXT.exists():
            txt = OUT_SUMMARY_TXT.read_text(encoding="utf-8")
            marker = "\n11. Q5 SENSITIVITY — DAY-1 INITIAL STOCK"
            if marker in txt:
                txt = txt[: txt.index(marker)]
            q5_lines = ["", "11. Q5 SENSITIVITY — DAY-1 INITIAL STOCK (PULL WG-5 SLIDE 6, GÓI B 59 XE):"]
            for r in q5_rows:
                u = r["util_pct"]
                blk = r["states_pct"]
                st_s = r["stops"]
                dw = r["doorway"]
                fl = r["fleet"]
                q5_lines.append(
                    f"   - {r['label']:<64s} | ({fl['ACR']:2d},{fl['CTU']:2d},{fl['AGV']:2d},{fl['AMM']:1d}) | "
                    f"U={u['ACR']:4.1f}/{u['CTU']:4.1f}/{u['AGV']:4.1f}/{u['AMM']:4.1f}% (blk {blk['CTU']['Blocked']:4.1f}%) | "
                    f"avgB AGV={r['avg_batch']['AGV']:.2f} AMM={r['avg_batch']['AMM']:.2f} | "
                    f"stops={st_s['mean_total']:5.1f} ({st_s['seeds_with_stop']}/{st_s['n_seeds']}) | "
                    f"door={dw['passages_per_h']:5.1f}/h (pk {dw['peak_passages_per_h']:4.0f}/h)"
                )
                st = r["aux"]["startup"]
                ready_str = ", ".join(f"{un}={st['line_ready_s'][un]/60:.1f}ph" for un in UNITS_ORDER)
                miss_str = ", ".join(f"{un}={st['day1_missed_machines'][un]:.1f}" for un in UNITS_ORDER)
                q5_lines.append(
                    f"     * {r['label']}: all4_ready={st['all_lines_ready_s']/60:.1f}ph ({ready_str}) | "
                    f"day1_missed_machines=[{miss_str}] | day1_stops={st['day1_stops']} | day2to5_stops={st['day2to5_stops']} | short_skus={st['short_skus_cnt']}"
                )
            OUT_SUMMARY_TXT.write_text(txt.rstrip() + "\n" + "\n".join(q5_lines) + "\n", encoding="utf-8")
            print("\n".join(q5_lines))

    print(f"Refreshed {out_p.name} ({out_p.stat().st_size:,} B, 5 days x {len(traces)} scenarios + 488-SKU inventory) in {time.perf_counter() - t0:.2f} s")


def refresh_q6_q7_comparisons() -> None:
    """Fast path (~30s): re-run the 3 stress/comparison scenarios affected by strict 1-box / rigid_3_2 rules and sync des_report.json & des_summary.txt."""
    t0 = time.perf_counter()
    _spec, skus, _stations = load_inputs()
    rep = json.loads(OUT_REPORT_JSON.read_text(encoding="utf-8"))
    cfgs = [
        ("packages", "4line_rigid_fail", SimConfig("Stress test: Kệ cứng 3-thùng CTU / 2-thùng AGV (9 ACR, 25 CTU, 16 AGV, 2 AMM)", n_acr=9, n_ctu=25, n_agv=16, n_amm=2, rigid_buffers=True)),
        ("q6_fast11_racks", "fast11_rigid", SimConfig("Đối chiếu giả định cũ (ép cứng 3 th CTU / 2 th AGV) · PA B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, rack_policy="rigid_3_2")),
        ("q7_hanazaki_pull", "pull_box_place_1box", SimConfig("Ép cứng chỉ 1 thùng/mã (không đệm nhóm mã nhanh) · PA B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, pull_trigger_mode="box_place_1box")),
    ]
    n_workers = max(1, min(3, (os.cpu_count() or 4) - 1))
    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        results = list(pool.map(_eval_cfg_worker, [(skus, cfg) for _, _, cfg in cfgs]))
    by_key: dict[str, dict[str, Any]] = {}
    for (bucket, key, _), (s_res, _) in zip(cfgs, results):
        s_res["key"] = key
        by_key[key] = s_res
        target_list = rep["packages"] if bucket == "packages" else rep["sensitivity"][bucket]
        for idx, row in enumerate(target_list):
            if row.get("key") == key:
                target_list[idx] = s_res
                break
    OUT_REPORT_JSON.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")

    # Re-render Sections 9, 12, 13 cleanly inside des_summary.txt
    def _fmt_row(r: dict[str, Any], focus: str) -> str:
        u = r["util_pct"]
        blk = r["states_pct"]
        st = r["stops"]
        dw = r["doorway"]
        fl = r["fleet"]
        return (
            f"   - {r['label']:<64s} | "
            f"({fl['ACR']:2d},{fl['CTU']:2d},{fl['AGV']:2d},{fl['AMM']:1d}) | "
            f"U={u['ACR']:4.1f}/{u['CTU']:4.1f}/{u['AGV']:4.1f}/{u['AMM']:4.1f}% "
            f"(blk {blk[focus]['Blocked']:4.1f}%) | "
            f"avgB AGV={r['avg_batch']['AGV']:.2f} AMM={r['avg_batch']['AMM']:.2f} | "
            f"stops={st['mean_total']:5.1f} ({st['seeds_with_stop']}/{st['n_seeds']}) | "
            f"door={dw['passages_per_h']:5.1f}/h (pk {dw['peak_passages_per_h']:4.0f}/h)"
        )

    txt = OUT_SUMMARY_TXT.read_text(encoding="utf-8")
    m9 = "\n9. INTEGRATED PACKAGES (ACR, CTU, AGV, AMM):"
    m10 = "\n10. BLOCKING BREAKDOWN BY FLEET & SEGMENT"
    m12 = "\n12. Q6 SENSITIVITY — 11 FAST SKUS RACK POLICY"
    if m9 in txt and m10 in txt and m12 in txt:
        head = txt[: txt.index(m9)]
        mid10_11 = txt[txt.index(m10) : txt.index(m12)]
        sec9 = ["", "9. INTEGRATED PACKAGES (ACR, CTU, AGV, AMM):"]
        for r in rep["packages"]:
            sec9.append(_fmt_row(r, "CTU"))
        for r in rep["packages"]:
            sec9.append(
                f"     * {r['label']}: total={r['total_vehicles']} xe | AGV CAPEX=${r['agv_capex_usd']:,} | "
                f"maxStateErr={r['invariants']['max_state_error_s']}s | "
                f"sameProcViol={r['invariants']['agv_same_process_violations']} | "
                f"UT_stops={r['invariants']['agv_under_table_stops']} | "
                f"HAN_C min={r['aux']['hancon_rack_min_boxes']}/{r['params'].get('hancon_rack_capacity', 96)} baffa/sh={r['aux']['hancon_baffa_recycled_per_shift']} "
                f"keyBuf={r['aux']['key_buffers']}"
            )
        sec12_13 = ["", "12. Q6 SENSITIVITY — 11 FAST SKUS RACK POLICY (PA B 59 XE):"]
        for r in rep["sensitivity"]["q6_fast11_racks"]:
            sec12_13.append(_fmt_row(r, "CTU"))
        for r in rep["sensitivity"]["q6_fast11_racks"]:
            st = r["stops"]
            sec12_13.append(
                f"     * {r['label']}: policy={r['params'].get('rack_policy')} | "
                f"stops={st['mean_total']} (CTU={st['mean_ctu']}, AGV={st['mean_agv']}, earliest={st['earliest_stop_s']}s) | "
                f"top_skus={st['top_skus']}"
            )
        sec12_13.extend(["", "13. Q7 SENSITIVITY — BOX-PLACEMENT PULL TRIGGER (ALL 3 MODES: ORI-CON / NON-ORI-CON / CELL-CON):"])
        for r in rep["sensitivity"]["q7_hanazaki_pull"]:
            sec12_13.append(_fmt_row(r, "CTU"))
        for r in rep["sensitivity"]["q7_hanazaki_pull"]:
            st = r["stops"]
            lt = r["lead_time_s"]
            sec12_13.append(
                f"     * {r['label']}: trigger={r['params'].get('pull_trigger_mode')} | "
                f"LT CTU={lt['CTU_avg']}/{lt['CTU_p95']}s AGV_p95={lt['AGV_p95']}s AMM_p95={lt['AMM_p95']}s | "
                f"stops={st['mean_total']} ({st['seeds_with_stop']}/{st['n_seeds']}, earliest={st['earliest_stop_s']}s) | "
                f"top_skus={st['top_skus']}"
            )
        OUT_SUMMARY_TXT.write_text(
            head.rstrip() + "\n" + "\n".join(sec9) + "\n" + mid10_11.rstrip() + "\n" + "\n".join(sec12_13) + "\n",
            encoding="utf-8",
        )
    for k, r in by_key.items():
        st = r["stops"]
        print(f"  {k:22s}: stops={st['mean_total']:6.1f} ({st['seeds_with_stop']}/5, earliest={st['earliest_stop_s']}s, amm={st['mean_amm']}) keyBuf={r['aux']['key_buffers']}")
    print(f"Refreshed 3 comparison scenarios in {time.perf_counter() - t0:.2f} s")


if __name__ == "__main__":
    if "--refresh-init-and-traces" in sys.argv:
        refresh_traces_only(include_q5_report=True)
    elif "--traces-only" in sys.argv:
        refresh_traces_only(include_q5_report=False)
    elif "--refresh-q6-q7" in sys.argv:
        refresh_q6_q7_comparisons()
    else:
        run_all()
        print(OUT_SUMMARY_TXT.read_text(encoding="utf-8"))
