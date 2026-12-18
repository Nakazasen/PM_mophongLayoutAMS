"""True 1:1 Total layout.2 & Detail layout workshop/warehouse geometry and routing helpers."""

from __future__ import annotations

import math

from des.config import BomSku, CORRIDOR_OF_UNIT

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
CORRIDOR_EAST_X = 82.0
FUSER_ONLY_EAST_X = 59.2  # Shifted East turnaround lane right behind FUSER (when running 1-line FUSER mode)
FUSER_ONLY_RETURN_SAVING_M = round(2.0 * (CORRIDOR_EAST_X - FUSER_ONLY_EAST_X), 2)  # 45.6 m saved on return leg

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

# AMM Depot: 1 North->South lane x 4 bays = 4 slots (strictly between AMM_RET_S -49.50 & CTU_EX -45.55, North of Green Charge A)
AMM_DEPOT_ROWS = 1
AMM_DEPOT_COLS = 4
AMM_DEPOT_X = -47.55
AMM_DEPOT_EN_Z = 6.40
AMM_DEPOT_BAY_ZS: tuple[float, ...] = (13.60, 11.80, 10.00, 8.20)  # col 0 = Front (South, exit), col 3 = Back (North, entry)
AMM_DEPOT_EX_Z = 15.50
# Off-track empty Cellcon unloading pocket beside orange P/S sorter (空CELL-C分類位置 + Baffa, -31.30, 2.35; zero CTU blocking)
AMM_SORTER_IN_XY = (-27.0, 2.35)
AMM_SORTER_DROP_XY = (-29.0, 2.35)


def _ctu_init_slot(idx: int, _n_ctu: int) -> tuple[int, int]:
    """Pack initial CTU fleet front-lanes-first so each lane starts as a nose-to-tail FIFO queue."""
    return (idx // CTU_DEPOT_COLS) % CTU_DEPOT_ROWS, idx % CTU_DEPOT_COLS


def _agv_init_slot(idx: int, _n_agv: int) -> tuple[int, int]:
    """Distribute initial AGVs across all 6 front staging lanes so up to 6 AGVs can batch in parallel with FIFO queuing behind."""
    return idx % AGV_DEPOT_ROWS, (idx // AGV_DEPOT_ROWS) % AGV_DEPOT_COLS


def _amm_init_slot(idx: int, _n_amm: int) -> tuple[int, int]:
    """Pack initial AMMs nose-to-tail from Front bay (col 0) backwards in the 1-way North->South FIFO depot."""
    return (idx // AMM_DEPOT_COLS) % AMM_DEPOT_ROWS, idx % AMM_DEPOT_COLS


def station_xy(unit: str, std_num: int) -> tuple[float, float, float]:
    """Return (x_m, z_m, heading_rad) of vehicle docking point on the CENTRAL through-line aisle (+X West->East).

    Per Detail layout & real factory 0.86 m center aisle: operators stand on OUTER North/South sides;
    vehicles travel West->East through the center (z = cz, heading = 0.0) serving flush STD1..10 on
    South inner rack (cz + 0.84) and STD20..11 on North inner rack (cz - 0.84, STD20 opposite STD1).
    """
    ox = LINE_ORIGIN_X[unit]
    cz = LINE_CENTER_Z[unit]
    pitch = (LINE_LENGTH_M - 1.8) / 9.0  # 1.967 m spacing for 10 stations along 19.5 m
    idx_w2e = (std_num - 1) if std_num <= 10 else (20 - std_num)  # 0 at STD1/STD20 (West) -> 9 at STD10/STD11 (East)
    x = ox + 0.9 + idx_w2e * pitch
    return (round(x, 2), round(cz, 2), 0.0)


def station_rack_z(unit: str, std_num: int) -> float:
    """Return Z coordinate of the inner flush STD rack facing the 0.86 m central vehicle corridor."""
    cz = LINE_CENTER_Z[unit]
    return round(cz + 0.84 if std_num <= 10 else cz - 0.84, 2)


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
    # AMM sequential 1-way FIFO depot bays (1 North->South lane x 4 bays = 4 slots, strictly North of Green Charge A)
    amm_pos = [
        (AMM_DEPOT_X, AMM_DEPOT_BAY_ZS[_amm_init_slot(i, n_amm)[1]])
        for i in range(n_amm)
    ]
    return {"ACR": acr_pos, "CTU": ctu_pos, "AGV": agv_pos, "AMM": amm_pos}
