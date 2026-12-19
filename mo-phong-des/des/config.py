"""Canonical DES configuration constants, path aliases, and core data models."""

from __future__ import annotations

from dataclasses import dataclass

import domain_rules as dr
import project_paths as pp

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

UNITS_ORDER = tuple(dr.UNITS_ORDER)
CORRIDOR_OF_UNIT = dict(dr.CORRIDOR_OF_UNIT)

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
    # Open Question #3: AGV corridor 2xTakt (230 s) batching (or legacy 300 s window), same corridor any K (default), Under Table stop, 100 s/box (A32)
    agv_max_batch: int = dr.AGV_MAX_BATCH
    agv_batch_window_s: float = dr.AGV_BATCH_WINDOW_S
    agv_load_per_box_s: float = dr.AGV_LOAD_PER_BOX_S
    agv_instant_batch: bool = dr.AGV_INSTANT_BATCH
    agv_lookahead_takts: float = dr.AGV_LOOKAHEAD_TAKTS
    agv_strict_window: bool = True
    agv_different_process_only: bool = dr.AGV_DIFFERENT_PROCESS_ONLY
    agv_separate_under_table: bool = True
    agv_under_table_travel_s: float = 14.0  # part of 100 s/box total (43 + 14 + 43 = 100 s)
    agv_xyz_dwell_s: float = 43.0  # 43 s supply @ STD + 14 s ->Under Table + 43 s collect empty = 100 s/box (điều kiện A32)
    agv_wh_empty_unload_s: float = 0.0  # Empty return included in 100 s/box line+empty spec (A32); passes Point 32 without stop
    agv_charge_s: float = 20.0  # Data!R = 20 s
    agv_rt_delta_m: float = 0.0
    # Open Question #4: CTU steady-state availability, speed (30 m/min = 0.50 m/s for ALL moving vehicles), & charge time (20 s)
    ctu_availability: float = 1.0
    ctu_mttr_s: float = 180.0
    ctu_charge_s: float = 20.0  # Data!R = 20 s (vs 30 s RFID map sensitivity)
    ctu_pick_s: float = 13.0
    ctu_swap_s: float = 13.0
    ctu_empty_drop_s: float = 13.0  # CTU drops empty Oricon @ Point 32 (空オリコン 引き取り口)
    ctu_speed_m_per_min: float = dr.CTU_SPEED_M_PER_MIN  # 30.0 m/min = 0.50 m/s (2.0 s/m)
    ctu_speed_straight_m_s: float = 0.500
    ctu_use_excel_speed: bool = True  # True -> CTU, AGV, AMM all use 30 m/min (0.50 m/s)
    # AMM customer spec (điều kiện A33 & Data!Z = 127 s / 1 cellcon total: 35 WH load + 12 lid + 35 collect + 35 supply + 10 WH drop)
    amm_max_batch: int = dr.AMM_MAX_BATCH
    amm_proactive_batch: bool = dr.AMM_PROACTIVE_BATCH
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
    # Meeting 2026-12-17 extensions: 1-line FUSER verification, real Line-Stop wait mode, & Kaizen diagnostics
    # (Baseline +2xTakt formula in domain_rules.py remains strictly locked and unmodified.)
    active_units: tuple[str, ...] = UNITS_ORDER
    fuser_only_short_return: bool = False  # True -> shift East return lane to x=59.2 m behind FUSER (-45.6 m/trip)
    line_wait_on_stockout: bool = False    # True -> halt whole line on missing part until delivery arrives
    hot_sku_extra_boxes: tuple[tuple[str, int], ...] = ()  # Diagnostic-only Tier-1 local buffer overrides (within 2x3T cap)
    agv_bypass_line_lock: bool = False     # Diagnostic-only Tier-2 Kaizen (AGV passing bay on DLP/CONVEYING)
    # Dedicated Line-Stop Countermeasures (never mutates locked +2xTakt default in domain_rules.py):
    #   DS1: Pre-stage extra start-of-day buffer boxes at bottleneck stations before 07:45 each shift
    #   DS2: Raise congestion/error delay margin (k x Takt instead of global 2x Takt) ONLY for fault-causing SKUs
    morning_prestage_extra_boxes: tuple[tuple[str, int], ...] = ()
    fault_sku_delay_takts: tuple[tuple[str, float], ...] = ()


@dataclass
class LiveSku:
    bom: BomSku
    go_s: float
    back_s: float
    max_boxes: int
    rop_parts: float
    on_hand: float
    amm_precall_parts: float = 0.0
    lead_time_s: float = 0.0
    delay_takts: float = dr.DELAY_MARGIN_TAKTS
    scheduled_disp_t: float = float("inf")
    on_order: int = 0
    in_transit_deliv: int = 0
    stockout_events: int = 0
    stockout_s: float = 0.0
    line_stop_events: int = 0
    line_stop_s: float = 0.0
    orders_placed: int = 0
    orders_delivered: int = 0
