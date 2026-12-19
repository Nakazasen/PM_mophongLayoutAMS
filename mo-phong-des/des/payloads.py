"""2D/3D workshop geometry payload builder and compact gzipped trace serializer."""

from __future__ import annotations

import gzip
import json
import math
from pathlib import Path
from typing import Any

import domain_rules as dr
from des.config import (
    ASSETS_DIR,
    BomSku,
    CORRIDOR_OF_UNIT,
    FLEXSIM_STATES,
    MODE_IDX,
    OUT_TRACES_GZ,
    OUT_TRACES_JSON,
    StationMeta,
    TRACE_ENCODING_DELTA,
    UNITS_ORDER,
)
from des.data_loader import load_inputs
from des.geometry import (
    ACR_CHARGE_B2_XY,
    ACR_CHARGE_B3_XY,
    ACR_OPP_CHARGE_S,
    AGV_CHARGE_XY,
    AMM_CHARGE_XY,
    AMM_DEPOT_X,
    AMS_EAST_HWY_X,
    AMS_HOME_X,
    AMS_LANE_XS,
    AMS_PILLAR_COORDS,
    AMS_PORT_Z_IDX,
    AMS_RACK_W,
    AMS_RACK_XS,
    AMS_Z_B2,
    AMS_Z_B3,
    CELLCON_RACK_X,
    CELLCON_RACK_ZS,
    CELLCON_SORTER_XY,
    CELL_IN_ROBOT_XY,
    CTU_CHARGE_XY,
    EMPTY_BAY_XY,
    EV_CORRIDOR_X,
    HANC_RACK_XY,
    LINE_CENTER_Z,
    LINE_LENGTH_M,
    LINE_ORIGIN_X,
    LINE_WIDTH_M,
    SHUTTER_Z_OUT,
    SHUTTER_Z_RET,
    station_rack_z,
)
from des.network import ControlPointNetwork
from des.tracking import encode_segs_delta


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
    takt = dr.TAKT_S
    spd = dr.SPEED_M_S
    ctu_spd = dr.CTU_SPEED_M_S
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for st in stations:
        lst = by_std.get((st.unit, st.std), [])
        total_phys = 0
        peak_need = 0
        fast11_codes: list[str] = []
        for b in lst:
            if b.mode == "CTU":
                go_s = b.ctu_go_m / ctu_spd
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
                base_lt = dr.AGV_SINGLE_PREP_S + go_s + dr.AGV_LINE_OP_S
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
        # Workstation capacity standard (Sheet "Tổng hợp" & KDTVN layout):
        #   Cellcon (AMM): Ave 2 / Max 3 boxes per K-station
        #   Non-Cellcon (CTU + AGV rear rack): Ave 9 / Max 10 boxes per K-station
        aux_rack = False
        if peak_need >= 4 or total_phys >= 9:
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
        rear_left_tiers = 2
        rear_right_tiers = 3
        rear_cap_base = dr.STATION_NON_CELLCON_AVE
        rear_cap_max_upgraded = dr.STATION_NON_CELLCON_MAX
        out[(st.unit, st.std)] = {
            "rear_tiers": rear_tiers,
            "aux_rack": aux_rack,
            "phys_boxes": total_phys,
            "peak_need": peak_need,
            "std_supply_mode": sup_mode,
            "fast11_codes": fast11_codes,
            "rear_left_tiers": rear_left_tiers,
            "rear_right_tiers": rear_right_tiers,
            "rear_cap_base": rear_cap_base,
            "rear_cap_max_upgraded": rear_cap_max_upgraded,
            "rear_cap_ave": dr.STATION_NON_CELLCON_AVE,
            "rear_cap_max": dr.STATION_NON_CELLCON_MAX,
            "cellcon_ave": dr.STATION_CELLCON_AVE,
            "cellcon_max": dr.STATION_CELLCON_MAX,
        }
    return out


def build_geometry_payload(stations: list[StationMeta], skus: list[BomSku] | None = None) -> dict[str, Any]:
    """Export exact 1:1 Total layout.2 & PTHTCT warehouse/workshop layout for 2D Canvas and 3D Three.js."""
    net = ControlPointNetwork(enable_blocking=True)
    net_fuser = ControlPointNetwork(enable_blocking=True, fuser_only=True)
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
            "amm_home": {"x": AMM_DEPOT_X, "z": 10.90, "w": 2.4, "d": 10.4, "label": "Bãi chờ AMM"},
            "agv_staging": {"x": -13.50, "z": -12.75, "w": 12.6, "d": 11.0, "label": "Bãi chờ & soạn AGV"},
        },
        "tracks": net.export_track_polylines(),
        "tracks_fuser_only": net_fuser.export_track_polylines(),
    }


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
