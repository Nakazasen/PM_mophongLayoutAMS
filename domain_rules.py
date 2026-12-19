"""Single source of truth for shared AMS 4-line business rules, Excel column
resolution, and line-side PULL reorder / container count formulas.

Imported by:
  - phan-tich/audit_and_build.py
  - phan-tich/export_line_boxes.py
  - mo-phong-des/des_engine.py
  - mo-phong-des/build_replay.py (exported to replay_src/js/10_browser_des.js)

Any change to customer-locked Takt, lead-time components, +2xTakt delay margin,
or Excel header mappings happens ONCE here and stays synchronized across Python
analytics, DES simulation, Excel column-L export, and browser What-If DES.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Iterable

# ---------------------------------------------------------------------------
# Canonical Production & Equipment Constants (Customer-Locked)
# ---------------------------------------------------------------------------
TAKT_S: float = 115.0
MACHINES_PER_DAY: int = 238
SHIFT_EXACT_S: float = MACHINES_PER_DAY * TAKT_S  # 27,370 s = 7.602778 h
SHIFT_NOMINAL_H: float = 7.6

SPEED_M_PER_MIN: float = 30.0
SPEED_M_S: float = SPEED_M_PER_MIN / 60.0
SEC_PER_METER: float = 60.0 / SPEED_M_PER_MIN  # 2.0 s/m (all moving vehicles: CTU, AGV, AMM)

# CTU average speed (30 m/min = unified average speed across CTU, AGV, AMM)
CTU_SPEED_M_PER_MIN: float = 30.0
CTU_SPEED_M_S: float = CTU_SPEED_M_PER_MIN / 60.0
CTU_SEC_PER_METER: float = 60.0 / CTU_SPEED_M_PER_MIN  # 2.0 s/m

# Workstation capacity & aisle standards (Sheet "Tổng hợp" & real KDTVN factory layout)
CENTER_AISLE_WIDTH_M: float = 0.86
OPERATOR_ESCAPE_WIDTH_M: float = 0.60
STATION_CELLCON_AVE: int = 2
STATION_CELLCON_MAX: int = 3
STATION_NON_CELLCON_AVE: int = 9
STATION_NON_CELLCON_MAX: int = 10

# CTU / ACR fixed durations
ACR_CYCLE_S: float = 340.0
CONV_TO_EXIT_S: float = 97.0
CONV_TO_CTU_S: float = 97.0
CONV_TOTAL_S: float = CONV_TO_EXIT_S + CONV_TO_CTU_S  # 194.0 s
CTU_PICK_S: float = 13.0
CTU_SWAP_S: float = 13.0
CTU_EMPTY_DROP_S: float = 13.0
CHARGE_ALLOW_S: float = 20.0

# AGV parameters (single-SKU threshold uses 100 s prep; runtime batches same-corridor items within 2xTakt = 230 s, max 3)
AGV_BATCH_WINDOW_S: float = 300.0  # legacy waiting-window comparison only
AGV_LOAD_PER_BOX_S: float = 100.0
AGV_SINGLE_PREP_S: float = AGV_LOAD_PER_BOX_S  # 100.0 s for single-SKU threshold formula
AGV_MAX_BATCH: int = 3
AGV_INSTANT_BATCH: bool = True
AGV_DIFFERENT_PROCESS_ONLY: bool = False  # 2026-12-18/19: same corridor, any K allowed
AGV_LOOKAHEAD_TAKTS: float = 2.0  # 2 x Takt = 230 s corridor batching window
AGV_XYZ_DWELL_S: float = 43.0
AGV_UNDER_TABLE_TRAVEL_S: float = 14.0
AGV_LINE_OP_S: float = 2.0 * AGV_XYZ_DWELL_S + AGV_UNDER_TABLE_TRAVEL_S  # 100.0 s

# AMM parameters (single-SKU threshold uses 1 x 127 s; runtime proactively batches same-corridor items up to 6)
AMM_MAX_BATCH: int = 6
AMM_PROACTIVE_BATCH: bool = True
AMM_OPEN_LID_S: float = 12.0
AMM_COLLECT_EMPTY_S: float = 35.0
AMM_SUPPLY_FULL_S: float = 35.0
AMM_WH_LOAD_PER_BOX_S: float = 35.0
AMM_WH_DROP_PER_BOX_S: float = 10.0
AMM_OP_PER_BOX_S: float = (
    AMM_WH_LOAD_PER_BOX_S
    + AMM_WH_DROP_PER_BOX_S
    + AMM_OPEN_LID_S
    + AMM_COLLECT_EMPTY_S
    + AMM_SUPPLY_FULL_S
)  # 127.0 s / cellcon
AMM_SINGLE_OP_S: float = AMM_OP_PER_BOX_S  # 127.0 s for single-SKU threshold formula

# Agreed congestion / error delay margin (+2 x Takt = 230 s)
DELAY_MARGIN_TAKTS: float = 2.0
DELAY_MARGIN_S: float = DELAY_MARGIN_TAKTS * TAKT_S  # 230.0 s

UNITS_ORDER: list[str] = ["FUSER", "CONVEYING ASSY", "DLP", "IMAGE"]
CORRIDOR_OF_UNIT: dict[str, str] = {
    "FUSER": "UPPER",
    "CONVEYING ASSY": "UPPER",
    "DLP": "LOWER",
    "IMAGE": "LOWER",
}
MODE_CONTAINER_VI: dict[str, str] = {
    "AMM": "Cellcon",
    "CTU": "Oricon / Hancon",
    "AGV": "Ngoài Oricon",
}

# Canonical header-predicate mapping for sheet "Data" in the immutable customer Excel
DATA_COLUMN_PREDICATES: dict[str, tuple[str, ...]] = {
    "unit": ("unit/sub",),
    "part_no": ("mã linh kiện",),
    "part_name": ("tên linh kiện",),
    "usage": ("số lượng /1 máy",),
    "origin": ("phân loại lk",),
    "qty_box": ("số lượng/ box",),
    "ctu_flag": ("ctu", "oricon"),
    "amm_flag": ("amm", "cellcon"),
    "agv_flag": ("agv", "oricon"),
    "k_code": ("công đoạn",),
    "std": ("std棚",),
    "acr_s": ("acr", "băng tải"),
    "conv1_s": ("điểm nhận acr", "cổng xuất"),
    "conv2_s": ("cổng xuất", "chờ ctu"),
    "ctu_pick_s": ("lấy oricon từ băng tải",),
    "ctu_go_s": ("vị trí ctu lấy", "std"),
    "ctu_drop_s": ("cấp oricon vào std",),
    "charge_s": ("thời gian sạc",),
    "ctu_back_s": ("hoàn thành phát", "vị trí gốc"),
    "amm_go_m": ("khoảng cách từ gốc amm", "đến std"),
    "amm_back_m": ("khoảng cách từ std", "về gốc amm"),
    "agv_go_m": ("khoảng cách từ gốc agv", "đến std"),
    "agv_back_m": ("khoảng cách từ std", "về gốc agv"),
    "amm_op_s": ("1 cellcon", "amm"),
}


def resolve_data_columns(
    ws_or_headers: Any,
    *,
    zero_based: bool = False,
    required_keys: Iterable[str] | None = None,
    include_optional_line_boxes: bool = True,
) -> dict[str, int]:
    """Resolve semantic columns on sheet 'Data' by normalized header text.

    Accepts either an openpyxl worksheet (reads row 1) or a pre-extracted
    sequence of row-1 header cell values. Returns 1-based Excel column indices
    by default (or 0-based tuple indices when ``zero_based=True``).
    """
    headers: list[tuple[int, str]] = []
    if hasattr(ws_or_headers, "cell") and hasattr(ws_or_headers, "max_column"):
        for c in range(1, ws_or_headers.max_column + 1):
            val = ws_or_headers.cell(1, c).value
            txt = re.sub(r"\s+", " ", str(val or "")).strip().lower()
            headers.append((c - 1 if zero_based else c, txt))
    else:
        for idx, val in enumerate(ws_or_headers):
            txt = re.sub(r"\s+", " ", str(val or "")).strip().lower()
            headers.append((idx if zero_based else idx + 1, txt))

    def _find(predicates: tuple[str, ...]) -> int:
        for idx, txt in headers:
            if all(p in txt for p in predicates):
                return idx
        raise ValueError(f"Missing expected column matching {predicates!r} in Data headers: {headers}")

    keys = list(DATA_COLUMN_PREDICATES.keys()) if required_keys is None else list(required_keys)
    cols: dict[str, int] = {k: _find(DATA_COLUMN_PREDICATES[k]) for k in keys}

    if include_optional_line_boxes:
        for idx, txt in headers:
            if "số lượng thùng trên line sau" in txt:
                cols["line_boxes_after"] = idx
            elif "số lượng thùng trên line" in txt and "line_boxes" not in cols:
                cols["line_boxes"] = idx
    return cols


# ---------------------------------------------------------------------------
# Unified PULL Reorder Threshold & Line-Side Container Count Formula
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class PullPolicyResult:
    """Computed line-side buffer count, reorder threshold, and steady-state init range."""

    max_boxes: int
    rop: float
    rop_lt_use: float
    init_lo: float
    init_hi: float
    trig_lt: float
    rop_raw: float


def compute_sku_pull_policy(
    *,
    mode: str,
    usage: float,
    qty_box: float,
    sec_per_box: float,
    base_lt: float,
    takt_s: float = TAKT_S,
    trigger_mode: str = "box_place",
    rack_policy: str = "auto",
    acr_cycle_s: float = ACR_CYCLE_S,
    prep_est_s: float = AGV_SINGLE_PREP_S,
    enable_blocking: bool = True,
    ctu_availability: float = 0.95,
    delay_margin_takts: float = DELAY_MARGIN_TAKTS,
) -> PullPolicyResult:
    """Compute exact (max_boxes, rop, rop_lt_use, init_lo, init_hi) for a SKU.

    Matches the agreed customer formula (+2 x Takt delay margin in box_place mode)
    and preserves exact IEEE-754 parity with des_engine.py across all 3 trigger
    modes ('box_place', 'box_place_1box', 'legacy_piece') and rack policies
    ('auto'/'flexible', 'rigid_3_2', 'three_tier_only').
    """
    trig_lt = base_lt + delay_margin_takts * takt_s
    rop_raw = max(usage, math.ceil(trig_lt / takt_s) * usage)

    if mode == "CTU":
        if trigger_mode in ("box_place", "box_place_1box"):
            if trigger_mode == "box_place_1box" or rop_raw < qty_box:
                max_b = 1
                rop = min(max(usage, qty_box - usage), rop_raw)
                rop_lt_use = min(trig_lt, max(takt_s, sec_per_box - takt_s))
                init_lo = min(qty_box, rop + usage)
                init_hi = qty_box
            else:
                cap_b = 3 if rack_policy == "rigid_3_2" else (6 if rack_policy == "three_tier_only" else 99)
                max_b = min(cap_b, math.ceil(rop_raw / qty_box) + 1)
                rop = min(max_b * qty_box - usage, rop_raw)
                rop_lt_use = min(trig_lt, (max_b - 1) * sec_per_box)
                init_hi = min(max_b * qty_box, rop + qty_box)
                init_lo = max(usage, min(rop, init_hi - usage))
        elif rack_policy == "rigid_3_2":
            max_b = 3
            rop_lt_use = base_lt
            rop = min(max_b * qty_box - usage, max(qty_box, math.ceil(base_lt / takt_s) * usage))
            init_hi = min(max_b * qty_box, rop + qty_box)
            init_lo = max(usage, min(rop, init_hi - usage))
        else:
            track_pad = 450.0 if enable_blocking else 0.0
            avail_pad = 450.0 if ctu_availability < 0.999 else 0.0
            design_lt = base_lt + 3.0 * acr_cycle_s + track_pad + avail_pad
            rop_lt = base_lt + 2.0 * acr_cycle_s + track_pad + avail_pad
            rop_lt_use = rop_lt
            rop = math.ceil(rop_lt / takt_s) * usage
            max_b = max(3, math.ceil(design_lt / sec_per_box) + 1)
            if rop + qty_box > max_b * qty_box:
                max_b = math.ceil((rop + qty_box) / qty_box)
            if rack_policy == "three_tier_only" and max_b > 6:
                max_b = 6
                rop = min(max_b * qty_box - usage, rop)
                init_hi = min(max_b * qty_box, rop + qty_box)
                init_lo = max(usage, min(rop, init_hi - usage))
            else:
                init_lo = rop + 0.05 * qty_box
                init_hi = rop + qty_box
    elif mode == "AGV":
        if trigger_mode in ("box_place", "box_place_1box"):
            if trigger_mode == "box_place_1box" or rop_raw < qty_box:
                max_b = 1
                rop = min(max(usage, qty_box - usage), rop_raw)
                rop_lt_use = min(trig_lt, max(takt_s, sec_per_box - takt_s))
                init_lo = min(qty_box, rop + usage)
                init_hi = qty_box
            else:
                cap_b = 2 if rack_policy == "rigid_3_2" else (5 if rack_policy == "three_tier_only" else 99)
                max_b = min(cap_b, math.ceil(rop_raw / qty_box) + 1)
                rop = min(max_b * qty_box - usage, rop_raw)
                rop_lt_use = min(trig_lt, (max_b - 1) * sec_per_box)
                init_hi = min(max_b * qty_box, rop + qty_box)
                init_lo = max(usage, min(rop, init_hi - usage))
        elif rack_policy == "rigid_3_2":
            max_b = 2
            rop_lt_use = base_lt
            rop = min(max_b * qty_box - usage, max(qty_box, math.ceil(base_lt / takt_s) * usage))
            init_hi = min(max_b * qty_box, rop + qty_box)
            init_lo = max(usage, min(rop, init_hi - usage))
        else:
            track_pad_g = 350.0 if enable_blocking else 0.0
            design_lt = base_lt + prep_est_s + 550.0 + track_pad_g
            rop_lt = base_lt + 420.0 + track_pad_g
            rop_lt_use = rop_lt
            rop = max(qty_box, math.ceil(rop_lt / takt_s) * usage)
            max_b = max(2, math.ceil(design_lt / sec_per_box) + 1)
            if rop + qty_box > max_b * qty_box:
                max_b = math.ceil((rop + qty_box) / qty_box)
            if rack_policy == "three_tier_only" and max_b > 5:
                max_b = 5
                rop = min(max_b * qty_box - usage, rop)
                init_hi = min(max_b * qty_box, rop + qty_box)
                init_lo = max(usage, min(rop, init_hi - usage))
            else:
                init_lo = rop + 0.05 * qty_box
                init_hi = rop + qty_box
    else:  # AMM
        if trigger_mode in ("box_place", "box_place_1box"):
            if trigger_mode == "box_place_1box" or rop_raw < qty_box:
                max_b = 1
                rop = min(max(usage, qty_box - usage), rop_raw)
                rop_lt_use = min(trig_lt, max(takt_s, sec_per_box - takt_s))
                init_lo = min(qty_box, rop + usage)
                init_hi = qty_box
            else:
                max_b = math.ceil(rop_raw / qty_box) + 1
                rop = rop_raw
                rop_lt_use = trig_lt
                init_lo = rop + 0.05 * qty_box
                init_hi = rop + qty_box
        else:
            rop_lt_use = base_lt + 1200.0
            rop = max(qty_box, math.ceil(rop_lt_use / takt_s) * usage)
            max_b = max(2, math.ceil((rop + qty_box) / qty_box))
            init_lo = rop + 0.05 * qty_box
            init_hi = rop + qty_box

    return PullPolicyResult(
        max_boxes=int(max_b),
        rop=float(rop),
        rop_lt_use=float(rop_lt_use),
        init_lo=float(init_lo),
        init_hi=float(init_hi),
        trig_lt=float(trig_lt),
        rop_raw=float(rop_raw),
    )


def export_js_policy_params() -> dict[str, Any]:
    """Export canonical parameters for injection into replay_src/js/10_browser_des.js."""
    return {
        "takt_s": TAKT_S,
        "machines_per_day": MACHINES_PER_DAY,
        "delay_margin_takts": DELAY_MARGIN_TAKTS,
        "speed_m_per_min": SPEED_M_PER_MIN,
        "ctu_speed_m_per_min": CTU_SPEED_M_PER_MIN,
        "acr_cycle_s": ACR_CYCLE_S,
        "conv_total_s": CONV_TOTAL_S,
        "ctu_pick_s": CTU_PICK_S,
        "ctu_swap_s": CTU_SWAP_S,
        "ctu_empty_drop_s": CTU_EMPTY_DROP_S,
        "charge_allow_s": CHARGE_ALLOW_S,
        "agv_max_batch": AGV_MAX_BATCH,
        "agv_batch_window_s": AGV_BATCH_WINDOW_S,
        "agv_load_per_box_s": AGV_LOAD_PER_BOX_S,
        "agv_single_prep_s": AGV_SINGLE_PREP_S,
        "agv_instant_batch": AGV_INSTANT_BATCH,
        "agv_different_process_only": AGV_DIFFERENT_PROCESS_ONLY,
        "agv_lookahead_takts": AGV_LOOKAHEAD_TAKTS,
        "agv_xyz_dwell_s": AGV_XYZ_DWELL_S,
        "agv_under_table_travel_s": AGV_UNDER_TABLE_TRAVEL_S,
        "amm_max_batch": AMM_MAX_BATCH,
        "amm_proactive_batch": AMM_PROACTIVE_BATCH,
        "amm_single_op_s": AMM_SINGLE_OP_S,
        "amm_open_lid_s": AMM_OPEN_LID_S,
        "amm_collect_empty_s": AMM_COLLECT_EMPTY_S,
        "amm_supply_full_s": AMM_SUPPLY_FULL_S,
        "amm_wh_load_per_box_s": AMM_WH_LOAD_PER_BOX_S,
        "amm_wh_drop_per_box_s": AMM_WH_DROP_PER_BOX_S,
        "station_cellcon_ave": STATION_CELLCON_AVE,
        "station_cellcon_max": STATION_CELLCON_MAX,
        "station_non_cellcon_ave": STATION_NON_CELLCON_AVE,
        "station_non_cellcon_max": STATION_NON_CELLCON_MAX,
    }
