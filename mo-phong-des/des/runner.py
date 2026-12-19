"""Scenario sweep orchestrators, Windows multiprocessing worker, and targeted trace refresh CLI helpers."""

from __future__ import annotations

import json
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor
from typing import Any

from des.calibration import run_fuser23_calibration
from des.config import (
    BomSku,
    CLEAN_XLSX,
    EXCEL_SRC,
    LOCKED_JSON,
    OUT_REPORT_JSON,
    OUT_SUMMARY_TXT,
    ROOT_DIR,
    SimConfig,
    UNITS_ORDER,
)
from des.data_loader import load_inputs, run_excel_diff
from des.geometry import FUSER_ONLY_RETURN_SAVING_M
from des.network import ControlPointNetwork
from des.payloads import _write_traces_gz
from des.simulator import run_integrated_scenario
import domain_rules as dr


def _compute_delivery_theory_minutes(skus: list[BomSku]) -> dict[str, dict[str, Any]]:
    """Compute exact theoretical (free-flow, zero congestion) Lead Time & Cycle Time in minutes from locked Excel + domain_rules."""
    spd = dr.SPEED_M_S
    ctu_spd = dr.CTU_SPEED_M_S
    out: dict[str, dict[str, Any]] = {}
    for scope_key, unit_filter in (("4line", set(UNITS_ORDER)), ("fuser_1line", {"FUSER"})):
        ret_save = FUSER_ONLY_RETURN_SAVING_M if scope_key == "fuser_1line" else 0.0
        by_mode: dict[str, Any] = {}
        for mode in ("CTU", "AGV", "AMM"):
            ms = [b for b in skus if b.mode == mode and b.unit in unit_filter]
            if not ms:
                continue
            lts: list[tuple[float, float]] = []
            cts: list[tuple[float, float]] = []
            for b in ms:
                if mode == "CTU":
                    go_s = b.ctu_go_m / ctu_spd
                    bk_s = max(40.0, b.ctu_back_m - ret_save) / ctu_spd
                    lt_s = dr.ACR_CYCLE_S + dr.CONV_TOTAL_S + dr.CTU_PICK_S + go_s + dr.CTU_SWAP_S
                    ct_s = dr.CHARGE_ALLOW_S + dr.CTU_PICK_S + go_s + dr.CTU_SWAP_S + bk_s + dr.CTU_EMPTY_DROP_S
                elif mode == "AGV":
                    go_s = max(40.0, b.agv_go_m) / spd
                    bk_s = max(40.0, b.agv_back_m - ret_save) / spd
                    lt_s = dr.AGV_SINGLE_PREP_S + go_s + dr.AGV_LINE_OP_S
                    # Theoretical 1-trip cycle (avg ~2.1 boxes/trip): k*100s load + travel + 2.1*line_op + charge
                    ct_s = 2.1 * dr.AGV_LOAD_PER_BOX_S + go_s + 2.1 * dr.AGV_LINE_OP_S + bk_s + dr.CHARGE_ALLOW_S
                else:
                    go_s = b.amm_go_m / spd
                    bk_s = max(40.0, b.amm_back_m - ret_save) / spd
                    # Single-SKU threshold formula: 1 x 127 s
                    lt_s = go_s + dr.AMM_SINGLE_OP_S
                    # Full-batch cycle estimate (max 6 cellcon/trip = 6 x 127 s = 762 s)
                    ct_s = go_s + bk_s + dr.AMM_MAX_BATCH * dr.AMM_OP_PER_BOX_S + dr.CHARGE_ALLOW_S
                lts.append((lt_s, b.boxes_day))
                cts.append((ct_s, b.boxes_day))
            w_tot = sum(w for _, w in lts) or 1.0
            lt_wavg = sum(v * w for v, w in lts) / w_tot
            ct_wavg = sum(v * w for v, w in cts) / w_tot
            by_mode[mode] = {
                "lead_min_min": round(min(v for v, _ in lts) / 60.0, 2),
                "lead_avg_min": round(lt_wavg / 60.0, 2),
                "lead_max_min": round(max(v for v, _ in lts) / 60.0, 2),
                "lead_plus_2takt_avg_min": round((lt_wavg + dr.DELAY_MARGIN_S) / 60.0, 2),
                "cycle_min_min": round(min(v for v, _ in cts) / 60.0, 2),
                "cycle_avg_min": round(ct_wavg / 60.0, 2),
                "cycle_max_min": round(max(v for v, _ in cts) / 60.0, 2),
            }
        out[scope_key] = by_mode
    return out


def _compute_distance_policy_by_line(skus: list[BomSku]) -> dict[str, dict[str, Any]]:
    """Compute per-line distance -> theoretical lead time -> +2xTakt threshold -> box counts (Meeting 17/12 Rows 4-5)."""
    spd = dr.SPEED_M_S
    ctu_spd = dr.CTU_SPEED_M_S
    out: dict[str, dict[str, Any]] = {}
    for unit in ("FUSER", "DLP", "CONVEYING ASSY", "IMAGE"):
        by_mode: dict[str, Any] = {}
        for mode in ("CTU", "AGV", "AMM"):
            ms = [b for b in skus if b.unit == unit and b.mode == mode]
            if not ms:
                continue
            w_tot = sum(b.boxes_day for b in ms) or 1.0
            go_ms: list[float] = []
            lts: list[float] = []
            trigs: list[float] = []
            tot_boxes = 0
            multi_cnt = 0
            for b in ms:
                if mode == "CTU":
                    gm = b.ctu_go_m
                    go_s = gm / ctu_spd
                    base_lt = dr.ACR_CYCLE_S + dr.CONV_TOTAL_S + dr.CTU_PICK_S + go_s + dr.CTU_SWAP_S
                elif mode == "AGV":
                    gm = max(40.0, b.agv_go_m)
                    go_s = gm / spd
                    base_lt = dr.AGV_SINGLE_PREP_S + go_s + dr.AGV_LINE_OP_S
                else:
                    gm = b.amm_go_m
                    go_s = gm / spd
                    base_lt = go_s + dr.AMM_SINGLE_OP_S
                pol = dr.compute_sku_pull_policy(mode=mode, usage=b.usage, qty_box=b.qty_box, sec_per_box=b.sec_per_box, base_lt=base_lt)
                go_ms.append(gm)
                lts.append(base_lt)
                trigs.append(pol.trig_lt)
                tot_boxes += pol.max_boxes
                if pol.max_boxes > 1:
                    multi_cnt += 1
            go_wavg = sum(g * b.boxes_day for g, b in zip(go_ms, ms)) / w_tot
            lt_wavg = sum(v * b.boxes_day for v, b in zip(lts, ms)) / w_tot
            tr_wavg = sum(v * b.boxes_day for v, b in zip(trigs, ms)) / w_tot
            by_mode[mode] = {
                "sku_count": len(ms),
                "boxes_on_line": int(tot_boxes),
                "multi_box_skus": int(multi_cnt),
                "boxes_day": round(sum(b.boxes_day for b in ms), 2),
                "go_min_m": round(min(go_ms), 1),
                "go_avg_m": round(go_wavg, 1),
                "go_max_m": round(max(go_ms), 1),
                "theory_lt_avg_min": round(lt_wavg / 60.0, 2),
                "trig_2takt_avg_min": round(tr_wavg / 60.0, 2),
            }
        out[unit] = by_mode
    return out


def _select_ds1_morning_prestage(
    base_pkg: dict[str, Any],
    skus: list[BomSku],
    hours_cov: float = 3.8,
    top_n_pairs: int = 6,
    modes: tuple[str, ...] = ("AGV",),
) -> tuple[tuple[tuple[str, int], ...], dict[str, Any]]:
    """Countermeasure 1 (DS1): Pre-stage start-of-day buffer boxes at the top aisle-blocking bottleneck K-stations."""
    rc = base_pkg.get("aux", {}).get("root_cause", {})
    top_pairs_raw = rc.get("top_blocking_stations", [])[:top_n_pairs]
    pairs: list[tuple[str, set[int], str, float]] = []
    for item in top_pairs_raw:
        ks = {int(tok.lstrip("K")) for tok in item["pair_k"].split("/") if tok.lstrip("K").isdigit()}
        pairs.append((item["unit"], ks, item["pair_k"], float(item.get("block_min_day", 0.0))))

    frac = max(0.0, min(1.0, hours_cov / (dr.SHIFT_EXACT_S / 3600.0)))
    overrides: list[tuple[str, int]] = []
    by_station: dict[tuple[str, str], dict[str, Any]] = {}
    sku_rows: list[dict[str, Any]] = []
    for b in skus:
        if b.mode not in modes:
            continue
        matched_pair = None
        for u, ks, plbl, bmin in pairs:
            if b.unit == u and b.std_num in ks:
                matched_pair = (plbl, bmin)
                break
        if matched_pair is None:
            continue
        add_b = max(1, math.ceil(b.boxes_day * frac))
        overrides.append((b.part_no, add_b))
        sku_rows.append({
            "part_no": b.part_no,
            "part_name": b.part_name,
            "unit": b.unit,
            "std": b.std,
            "process_k": b.process_k,
            "mode": b.mode,
            "boxes_day": round(b.boxes_day, 2),
            "prestage_boxes": add_b,
        })
        st_key = (b.unit, b.process_k)
        st_rec = by_station.setdefault(st_key, {
            "unit": b.unit,
            "process_k": b.process_k,
            "std": b.std,
            "pair_k": matched_pair[0],
            "block_min_day": matched_pair[1],
            "sku_count": 0,
            "prestage_boxes": 0,
            "boxes_day": 0.0,
        })
        st_rec["sku_count"] += 1
        st_rec["prestage_boxes"] += add_b
        st_rec["boxes_day"] = round(st_rec["boxes_day"] + b.boxes_day, 2)

    plan = {
        "hours_cov": round(hours_cov, 2),
        "top_n_pairs": top_n_pairs,
        "modes": list(modes),
        "rear_cap_max": dr.STATION_NON_CELLCON_MAX,
        "sku_count": len(overrides),
        "total_prestage_boxes": sum(n for _, n in overrides),
        "stations": sorted(by_station.values(), key=lambda x: -x["prestage_boxes"]),
        "top_skus": sorted(sku_rows, key=lambda x: -x["prestage_boxes"])[:20],
    }
    return tuple(overrides), plan


def _select_ds2_fault_delay_overrides(
    base_pkg: dict[str, Any],
    skus: list[BomSku],
    target_takts: float = 6.0,
) -> tuple[tuple[tuple[str, float], ...], dict[str, Any]]:
    """Countermeasure 2 (DS2): Raise congestion/error delay margin (k x Takt) ONLY for fault-causing SKUs."""
    spd = dr.SPEED_M_S
    ctu_spd = dr.CTU_SPEED_M_S
    rc = base_pkg.get("aux", {}).get("root_cause", {})
    fault_parts = list(rc.get("all_fault_part_nos") or [x["part_no"] for x in rc.get("top_stop_skus", []) if x.get("stop_min_day", 0.0) > 0.0])
    fault_set = set(fault_parts)
    sku_by_part = {b.part_no: b for b in skus}

    overrides: list[tuple[str, float]] = []
    changed_rows: list[dict[str, Any]] = []
    tot_old_boxes = 0
    tot_new_boxes = 0
    same_box_cnt = 0
    for part_no in fault_parts:
        b = sku_by_part.get(part_no)
        if b is None:
            continue
        if b.mode == "CTU":
            go_s = b.ctu_go_m / ctu_spd
            base_lt = dr.ACR_CYCLE_S + dr.CONV_TOTAL_S + dr.CTU_PICK_S + go_s + dr.CTU_SWAP_S
        elif b.mode == "AGV":
            go_s = max(40.0, b.agv_go_m) / spd
            base_lt = dr.AGV_SINGLE_PREP_S + go_s + dr.AGV_LINE_OP_S
        else:
            go_s = b.amm_go_m / spd
            base_lt = go_s + dr.AMM_SINGLE_OP_S
        p2 = dr.compute_sku_pull_policy(mode=b.mode, usage=b.usage, qty_box=b.qty_box, sec_per_box=b.sec_per_box, base_lt=base_lt, delay_margin_takts=dr.DELAY_MARGIN_TAKTS)
        pk = dr.compute_sku_pull_policy(mode=b.mode, usage=b.usage, qty_box=b.qty_box, sec_per_box=b.sec_per_box, base_lt=base_lt, delay_margin_takts=target_takts)
        overrides.append((part_no, float(target_takts)))
        tot_old_boxes += p2.max_boxes
        tot_new_boxes += pk.max_boxes
        if pk.max_boxes == p2.max_boxes:
            same_box_cnt += 1
        changed_rows.append({
            "part_no": b.part_no,
            "unit": b.unit,
            "std": b.std,
            "process_k": b.process_k,
            "mode": b.mode,
            "old_rop_pcs": round(p2.rop, 1),
            "new_rop_pcs": round(pk.rop, 1),
            "old_boxes": int(p2.max_boxes),
            "new_boxes": int(pk.max_boxes),
            "delta_boxes": int(pk.max_boxes - p2.max_boxes),
        })

    plan = {
        "target_takts": float(target_takts),
        "target_delay_min": round(target_takts * dr.TAKT_S / 60.0, 2),
        "fault_sku_count": len(overrides),
        "unchanged_sku_count": len(skus) - len(fault_set),
        "same_box_earlier_call_count": same_box_cnt,
        "extra_boxes_total": int(tot_new_boxes - tot_old_boxes),
        "top_changes": sorted(changed_rows, key=lambda x: (-x["delta_boxes"], -(x["new_rop_pcs"] - x["old_rop_pcs"])))[:25],
    }
    return tuple(overrides), plan


def _select_tier1_local_buffer_overrides(
    base_pkg: dict[str, Any],
    skus: list[BomSku],
    max_skus: int = 20,
    rear_cap_upgraded: int = dr.STATION_NON_CELLCON_MAX,
) -> tuple[tuple[tuple[str, int], ...], list[dict[str, Any]]]:
    """Select targeted +1 box local buffer overrides for top stopping SKUs strictly within station capacity (Max 10 rear / Max 3 Cellcon)."""
    spd = dr.SPEED_M_S
    ctu_spd = dr.CTU_SPEED_M_S
    st_boxes: dict[tuple[str, str], int] = {}
    st_amm_boxes: dict[tuple[str, str], int] = {}
    for b in skus:
        if b.mode == "CTU":
            base_lt = dr.ACR_CYCLE_S + dr.CONV_TOTAL_S + dr.CTU_PICK_S + (b.ctu_go_m / ctu_spd) + dr.CTU_SWAP_S
        elif b.mode == "AGV":
            base_lt = dr.AGV_SINGLE_PREP_S + (max(40.0, b.agv_go_m) / spd) + dr.AGV_LINE_OP_S
        else:
            base_lt = (b.amm_go_m / spd) + dr.AMM_SINGLE_OP_S
        pol = dr.compute_sku_pull_policy(mode=b.mode, usage=b.usage, qty_box=b.qty_box, sec_per_box=b.sec_per_box, base_lt=base_lt)
        if b.mode == "AMM":
            st_amm_boxes[(b.unit, b.std)] = st_amm_boxes.get((b.unit, b.std), 0) + pol.max_boxes
        else:
            st_boxes[(b.unit, b.std)] = st_boxes.get((b.unit, b.std), 0) + pol.max_boxes

    overrides: list[tuple[str, int]] = []
    plan_log: list[dict[str, Any]] = []
    top_list = base_pkg.get("aux", {}).get("root_cause", {}).get("top_stop_skus", [])
    for item in top_list[:max_skus]:
        if item.get("stop_min_day", 0.0) <= 0.05:
            continue
        mode = item["mode"]
        st_key = (item["unit"], item["std"])
        if mode == "AMM":
            cur_amm = st_amm_boxes.get(st_key, 0)
            if cur_amm + 1 <= dr.STATION_CELLCON_MAX:
                st_amm_boxes[st_key] = cur_amm + 1
                overrides.append((item["part_no"], 1))
                plan_log.append({**item, "added_boxes": 1, "new_station_boxes": cur_amm + 1, "upgrade_2t_to_3t": False})
        else:
            cur_st = st_boxes.get(st_key, 0)
            if cur_st + 1 <= rear_cap_upgraded:
                st_boxes[st_key] = cur_st + 1
                overrides.append((item["part_no"], 1))
                plan_log.append({
                    **item,
                    "added_boxes": 1,
                    "new_station_boxes": cur_st + 1,
                    "upgrade_2t_to_3t": (cur_st + 1) > dr.STATION_NON_CELLCON_AVE,
                })
    return tuple(overrides), plan_log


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
        batch_items.append(("ctu_grid", None, SimConfig(f"CTU={n} (1-1, CTU 30 m/phút, sạc 20s, A=100%)", n_acr=12, n_ctu=n, n_agv=20, n_amm=2)))
    for n in (12, 13, 14, 15, 16, 17, 18, 19):
        batch_items.append(("agv_grid", None, SimConfig(f"AGV={n} (30 m/phút, gom 2×Takt ≤3 cùng nhánh, 100+100s)", n_acr=12, n_ctu=28, n_agv=n, n_amm=2)))
    for n in (1, 2, 3):
        batch_items.append(("amm_grid", None, SimConfig(f"AMM={n} (30 m/phút, ≤6 Cellcon cùng nhánh, 127s/hộp, sạc 20s)", n_acr=12, n_ctu=28, n_agv=20, n_amm=n)))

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
        ("Gom tự do cũ (chờ 300s, cùng CĐ, gộp trả vỏ, cấp+thu 74s) · 13 AGV", 13, False, False, False, 37.0, 0.0, False, 0.0),
        ("Thêm luật ≠ công đoạn (chờ 300s, gộp trả vỏ, cấp+thu 74s) · 13 AGV", 13, False, True, False, 37.0, 0.0, False, 0.0),
        ("Cắt cứng 300s cũ, ≠ CĐ, tách Under Table, cấp+thu 74s · 15 AGV", 15, True, True, True, 30.0, 0.0, False, 0.0),
        ("Đối chiếu chờ gom 300s cũ: gốc A, ≠ CĐ, cấp+thu 100s · 16 AGV", 16, True, True, True, 43.0, 0.0, False, 0.0),
        ("Đối chiếu tức thời 0s cũ: gốc A, ≠ CĐ, cấp+thu 100s · 16 AGV", 16, True, True, True, 43.0, 0.0, True, 0.0),
        ("Chuẩn AGV gom 2×Takt (230s) cùng nhánh, 30 m/phút · 15 AGV", 15, True, False, True, 43.0, 0.0, True, 2.0),
        ("Chuẩn AGV gom 2×Takt (230s) cùng nhánh, 30 m/phút · 16 AGV", 16, True, False, True, 43.0, 0.0, True, 2.0),
        ("Chuẩn AGV gom 2×Takt (230s) cùng nhánh, 30 m/phút · 17 AGV", 17, True, False, True, 43.0, 0.0, True, 2.0),
        ("Dự phòng thao tác AGV chậm (gom 2×Takt, cấp+thu 120s) · 17 AGV", 17, True, False, True, 53.0, 0.0, True, 2.0),
        ("Đối chiếu bãi xa cũ (+86 m/vòng như AMM), cấp+thu 100s · 19 AGV", 19, True, False, True, 43.0, -86.0, True, 2.0),
        ("Chạy lẻ 1 thùng/chuyến, gốc A, 30 m/phút, cấp+thu 100s · 27 AGV", 27, True, False, True, 43.0, 0.0, True, 0.0),
    ]
    for lbl, ng, strict_w, diff_p, sep_ut, dwell, delta_m, inst_b, look_t in q3_specs:
        mb = 1 if "Chạy lẻ 1" in lbl else 3
        batch_items.append((
            "q3_agv",
            None,
            SimConfig(
                lbl, n_acr=12, n_ctu=28, n_agv=ng, n_amm=2,
                agv_max_batch=mb, agv_instant_batch=inst_b, agv_lookahead_takts=look_t, agv_strict_window=strict_w,
                agv_different_process_only=diff_p, agv_separate_under_table=sep_ut,
                agv_xyz_dwell_s=dwell, agv_rt_delta_m=delta_m,
            ),
        ))

    q4_specs = [
        ("CTU A=100% · CTU 30 m/phút · sạc 10 s · 25 CTU", 25, 1.00, 10.0, True),
        ("CTU A=100% · CTU 30 m/phút · sạc 20 s · 25 CTU", 25, 1.00, 20.0, True),
        ("CTU A=100% · CTU 30 m/phút · sạc 30 s (RFID thực tế) · 25 CTU", 25, 1.00, 30.0, True),
        ("CTU A=100% · tốc độ đo 0,50/0,164 m/s (sạc 30 s) · 25 CTU", 25, 1.00, 30.0, False),
        ("CTU A=98% · CTU 30 m/phút · sạc 20 s · 26 CTU", 26, 0.98, 20.0, True),
        ("CTU A=95% · CTU 30 m/phút · sạc 20 s · 27 CTU", 27, 0.95, 20.0, True),
        ("CTU A=90% · CTU 30 m/phút · sạc 20 s · 29 CTU", 29, 0.90, 20.0, True),
        ("CTU A=90% · CTU 30 m/phút · sạc 20 s · 30 CTU", 30, 0.90, 20.0, True),
        ("CTU A=85% · CTU 30 m/phút · sạc 20 s · 31 CTU", 31, 0.85, 20.0, True),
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
        ("q5_init_stock", "4line_rec_init0", SimConfig("Đầu Ngày 1 = 0 (trống trơn 488 mã) · Gói B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, init_stock_mode="zero", line_wait_on_stockout=True, record_trace_shift1=True)),
        ("q5_init_stock", "4line_rec_init1", SimConfig("Đầu Ngày 1 = Sẵn 1 thùng/mã · Gói B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, init_stock_mode="one_box", line_wait_on_stockout=True, record_trace_shift1=True)),
        ("q5_init_stock", None, SimConfig("Đầu Ngày 1 = Đủ ngưỡng PULL ổn định · Gói B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, init_stock_mode="steady", line_wait_on_stockout=True)),
    ])

    # 3c. Realistic Line-Side Rack Policy Sensitivity for the 11 Fast-Moving SKUs (PA B: 59 xe)
    batch_items.extend([
        ("q6_fast11_racks", "fast11_flexible", SimConfig("Linh hoạt theo ngày (giá 1–3 tầng + giá phụ 4 mã nóng) · PA B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, rack_policy="flexible", line_wait_on_stockout=True)),
        ("q6_fast11_racks", "fast11_three_tier", SimConfig("Chỉ 1 giá 3 tầng (tối đa 6 th CTU / 5 th AGV · chưa kê giá phụ) · PA B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, rack_policy="three_tier_only", line_wait_on_stockout=True)),
        ("q6_fast11_racks", "fast11_rigid", SimConfig("Đối chiếu giả định cũ (ép cứng 3 th CTU / 2 th AGV) · PA B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, rack_policy="rigid_3_2", line_wait_on_stockout=True)),
    ])

    # 3d. Hanazaki Confirmed Box-Placement Trigger Sensitivity (all 3 modes: ORI-CON / non-ORI-CON / CELL-CON)
    batch_items.extend([
        ("q7_hanazaki_pull", "pull_box_place", SimConfig("Quy tắc đặt thùng lên bàn + đệm mã nhanh · PA B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, pull_trigger_mode="box_place", line_wait_on_stockout=True)),
        ("q7_hanazaki_pull", "pull_legacy_piece", SimConfig("Đối chiếu cách cũ (CTU gọi theo chiếc lẻ) · PA B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, pull_trigger_mode="legacy_piece", line_wait_on_stockout=True)),
        ("q7_hanazaki_pull", "pull_box_place_1box", SimConfig("Ép cứng chỉ 1 thùng/mã (không đệm nhóm mã nhanh) · PA B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, pull_trigger_mode="box_place_1box", line_wait_on_stockout=True)),
        ("q7_hanazaki_pull", "pull_bp_56", SimConfig("Thử giảm xuống 56 xe (14 ACR, 25 CTU, 15 AGV, 2 AMM) · Đặt thùng lên bàn", n_acr=14, n_ctu=25, n_agv=15, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, pull_trigger_mode="box_place", line_wait_on_stockout=True)),
        ("q7_hanazaki_pull", "pull_bp_54", SimConfig("Thử giảm xuống 54 xe (13 ACR, 24 CTU, 15 AGV, 2 AMM) · Đặt thùng lên bàn", n_acr=13, n_ctu=24, n_agv=15, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, pull_trigger_mode="box_place", line_wait_on_stockout=True)),
    ])

    # 3e. Meeting 2026-12-17: 1-Line FUSER (shifted East return X=59.2 m) vs 4-Line real Line-Stop comparison
    batch_items.extend([
        ("q8_fuser_vs_4line", "fuser_only_outbound", SimConfig("Chỉ 1 line FUSER — Chỉ xuất hàng (12 xe · vòng về sát FUSER)", n_acr=3, n_ctu=5, n_agv=3, n_amm=1, inbound_boxes_per_shift=0.0, ctu_availability=1.0, active_units=("FUSER",), fuser_only_short_return=True, line_wait_on_stockout=True)),
        ("q8_fuser_vs_4line", "fuser_only_lean", SimConfig("Chỉ 1 line FUSER — Thực tế (15 xe · Inbound 75 · CTU 95% · vòng về sát FUSER)", n_acr=4, n_ctu=6, n_agv=4, n_amm=1, inbound_boxes_per_shift=75.0, ctu_availability=0.95, active_units=("FUSER",), fuser_only_short_return=True, line_wait_on_stockout=True, record_trace_shift1=True)),
        ("q8_fuser_vs_4line", "fuser_only_buffer", SimConfig("Chỉ 1 line FUSER — Dự phòng rộng (19 xe · Inbound 75 · CTU 95%)", n_acr=5, n_ctu=7, n_agv=5, n_amm=2, inbound_boxes_per_shift=75.0, ctu_availability=0.95, active_units=("FUSER",), fuser_only_short_return=True, line_wait_on_stockout=True)),
        ("q8_fuser_vs_4line", "4line_rec_no_wait", SimConfig("Đối chiếu PA B (59 xe) — Chế độ đếm lượt thiếu cũ (không dừng line)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, line_wait_on_stockout=False)),
    ])

    # 4. Integrated Recommended End-to-End Packages (+ 5-day zero-overlap replay traces under real Line-Stop!)
    batch_items.extend([
        ("packages", "4line_flexsim_old", SimConfig("Đối chiếu: Cấu hình FlexSim cũ (3 ACR, 5 CTU, 10 AGV, 1 AMM)", n_acr=3, n_ctu=5, n_agv=10, n_amm=1, line_wait_on_stockout=True)),
        ("packages", "4line_rigid_fail", SimConfig("Stress test: Kệ cứng 3-thùng CTU / 2-thùng AGV (9 ACR, 25 CTU, 16 AGV, 2 AMM)", n_acr=9, n_ctu=25, n_agv=16, n_amm=2, rigid_buffers=True, line_wait_on_stockout=True)),
        ("packages", "4line_lean", SimConfig("Gói A — Tối thiểu Outbound (Inbound 0, CTU A=100%, Excel 2)", n_acr=9, n_ctu=25, n_agv=15, n_amm=2, inbound_boxes_per_shift=0.0, ctu_availability=1.0, line_wait_on_stockout=True, record_trace_shift1=True)),
        ("packages", "4line_recommended", SimConfig("Gói B — Khuyến nghị thực tế (Inbound 300, CTU A=95%, Excel 2)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, line_wait_on_stockout=True, record_trace_shift1=True)),
        ("packages", "4line_robust", SimConfig("Gói C — Bền vững cân bằng 1:1 (Inbound 516, 2 sóng, CTU A=90%, Excel 2)", n_acr=18, n_ctu=30, n_agv=17, n_amm=2, inbound_boxes_per_shift=516.0, inbound_pattern="two_wave_peak", ctu_availability=0.90, line_wait_on_stockout=True, record_trace_shift1=True)),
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
        "amm_sens": [], "q5_init_stock": [], "q6_fast11_racks": [], "q7_hanazaki_pull": [],
        "q8_fuser_vs_4line": [], "q9_meeting1217_kaizen": [], "packages": [],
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
    q8_fuser_vs_4line = buckets["q8_fuser_vs_4line"]
    packages = buckets["packages"]

    # 4b. Meeting 2026-12-17 Row-13 Diagnostic 3-Tier Kaizen Tree + Dedicated Line-Stop Countermeasures (DS1 & DS2)
    #     (Built strictly from PA B's actual root-cause metrics; never alters locked +2xTakt baseline in domain_rules.py)
    rec_pkg = next(p for p in packages if p["key"] == "4line_recommended")
    tier1_overrides, tier1_plan = _select_tier1_local_buffer_overrides(rec_pkg, skus, max_skus=15, rear_cap_upgraded=dr.STATION_NON_CELLCON_MAX)
    ds1_half_ov, ds1_half_plan = _select_ds1_morning_prestage(rec_pkg, skus, hours_cov=3.8, top_n_pairs=6, modes=("AGV",))
    ds1_full_ov, ds1_full_plan = _select_ds1_morning_prestage(rec_pkg, skus, hours_cov=7.6, top_n_pairs=6, modes=("AGV",))
    ds2_x4_ov, ds2_x4_plan = _select_ds2_fault_delay_overrides(rec_pkg, skus, target_takts=4.0)
    ds2_x6_ov, ds2_x6_plan = _select_ds2_fault_delay_overrides(rec_pkg, skus, target_takts=6.0)
    q9_cfgs = [
        (
            "kaizen_tier1_local_buf",
            SimConfig(
                f"Tầng 1 — Thêm +1 th cục bộ trong trần tối đa 10 th/K ({len(tier1_overrides)} mã nóng) · PA B (59 xe)",
                n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95,
                line_wait_on_stockout=True, hot_sku_extra_boxes=tier1_overrides,
            ),
        ),
        (
            "kaizen_tier2_agv_bay",
            SimConfig(
                "Tầng 2a — Giữ nguyên +2×Takt · Thêm hốc tránh AGV tại DLP & CONVEYING · PA B (59 xe)",
                n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95,
                line_wait_on_stockout=True, agv_bypass_line_lock=True,
            ),
        ),
        (
            "kaizen_tier2_combo",
            SimConfig(
                f"Tầng 2b — Kết hợp Thêm cục bộ trần tối đa 10 th/K ({len(tier1_overrides)} mã) + Hốc tránh AGV · PA B (59 xe)",
                n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95,
                line_wait_on_stockout=True, hot_sku_extra_boxes=tier1_overrides, agv_bypass_line_lock=True,
            ),
        ),
        (
            "ds1_morning_agv_half",
            SimConfig(
                f"Đối sách 1a — Buffer đầu ngày nửa ca (3,8h · +{ds1_half_plan['total_prestage_boxes']} th AGV tại 6 cặp K tắc) · PA B",
                n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95,
                line_wait_on_stockout=True, morning_prestage_extra_boxes=ds1_half_ov,
            ),
        ),
        (
            "ds1_morning_agv_full",
            SimConfig(
                f"Đối sách 1b — Buffer đầu ngày đủ cả ngày (7,6h · +{ds1_full_plan['total_prestage_boxes']} th AGV tại 6 cặp K tắc) · PA B",
                n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95,
                line_wait_on_stockout=True, morning_prestage_extra_boxes=ds1_full_ov,
            ),
        ),
        (
            "ds2_fault_x4_takt",
            SimConfig(
                f"Đối sách 2a — Tăng buffer kẹt & lỗi lên ×4 Takt riêng {ds2_x4_plan['fault_sku_count']} mã gây lỗi (+{ds2_x4_plan['extra_boxes_total']} th) · PA B",
                n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95,
                line_wait_on_stockout=True, fault_sku_delay_takts=ds2_x4_ov,
            ),
        ),
        (
            "ds2_fault_x6_takt",
            SimConfig(
                f"Đối sách 2b — Tăng buffer kẹt & lỗi lên ×6 Takt riêng {ds2_x6_plan['fault_sku_count']} mã gây lỗi (+{ds2_x6_plan['extra_boxes_total']} th) · PA B",
                n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95,
                line_wait_on_stockout=True, fault_sku_delay_takts=ds2_x6_ov,
            ),
        ),
        (
            "ds_combo_ds1_ds2",
            SimConfig(
                f"Kết hợp Đối sách 1a (buffer đầu ngày 3,8h) + Đối sách 2b (×6 Takt riêng {ds2_x6_plan['fault_sku_count']} mã lỗi) · PA B",
                n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95,
                line_wait_on_stockout=True, morning_prestage_extra_boxes=ds1_half_ov, fault_sku_delay_takts=ds2_x6_ov,
            ),
        ),
        (
            "ds_combo_ds2_bay",
            SimConfig(
                f"Kết hợp Đối sách 2b (×6 Takt riêng {ds2_x6_plan['fault_sku_count']} mã lỗi) + Hốc tránh AGV (DLP & CONV) · PA B",
                n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95,
                line_wait_on_stockout=True, fault_sku_delay_takts=ds2_x6_ov, agv_bypass_line_lock=True,
            ),
        ),
    ]
    with ProcessPoolExecutor(max_workers=min(len(q9_cfgs), n_workers)) as pool:
        q9_res = list(pool.map(_eval_cfg_worker, [(skus, qcfg) for _, qcfg in q9_cfgs]))
    q9_meeting1217_kaizen: list[dict[str, Any]] = []
    for (qkey, _), (s_res, _) in zip(q9_cfgs, q9_res):
        s_res["key"] = qkey
        if qkey in ("kaizen_tier1_local_buf", "kaizen_tier2_combo"):
            s_res["aux"]["tier1_buffer_plan"] = tier1_plan
        elif qkey == "ds1_morning_agv_half":
            s_res["aux"]["ds1_plan"] = ds1_half_plan
        elif qkey == "ds1_morning_agv_full":
            s_res["aux"]["ds1_plan"] = ds1_full_plan
        elif qkey == "ds2_fault_x4_takt":
            s_res["aux"]["ds2_plan"] = ds2_x4_plan
        elif qkey == "ds2_fault_x6_takt":
            s_res["aux"]["ds2_plan"] = ds2_x6_plan
        elif qkey == "ds_combo_ds1_ds2":
            s_res["aux"]["ds1_plan"] = ds1_half_plan
            s_res["aux"]["ds2_plan"] = ds2_x6_plan
        elif qkey == "ds_combo_ds2_bay":
            s_res["aux"]["ds2_plan"] = ds2_x6_plan
        q9_meeting1217_kaizen.append(s_res)
    buckets["q9_meeting1217_kaizen"] = q9_meeting1217_kaizen
    delivery_theory_min = _compute_delivery_theory_minutes(skus)
    distance_policy_by_line = _compute_distance_policy_by_line(skus)
    cp_fuser_check = ControlPointNetwork(enable_blocking=True, fuser_only=True)
    min_cp_fuser_m, min_cp_fuser_pair = cp_fuser_check.verify_min_cell_clearance(1.75)

    elapsed_s = round(time.perf_counter() - t0, 2)
    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "engine_version": "DES v4.0 — 2.0 m FlexSim ControlPoint Network (Zero Overlap · 2026-12-12)",
        "elapsed_s": elapsed_s,
        "cp_network": {
            "total_cells": len(cp_check.cells),
            "min_cell_clearance_m": round(min_cp_m, 3),
            "min_pair": list(min_cp_pair),
            "fuser_only_total_cells": len(cp_fuser_check.cells),
            "fuser_only_min_clearance_m": round(min_cp_fuser_m, 3),
            "fuser_only_min_pair": list(min_cp_fuser_pair),
        },
        "delivery_time_theory_min": delivery_theory_min,
        "distance_policy_by_line": distance_policy_by_line,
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
            "q8_fuser_vs_4line": q8_fuser_vs_4line,
            "q9_meeting1217_kaizen": q9_meeting1217_kaizen,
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
        "Specs: ALL moving vehicles (CTU/AGV/AMM) 30 m/min (0.50 m/s) | Charge 20 s | Threshold 1-SKU: AGV 100 s prep, AMM 1x127 s | Runtime batching: AGV 2xTakt (230 s) same-corridor any-K, AMM <=6 same-corridor proactive | Cap Ave 2/9 Max 3/10",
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
            f"crossCorrViol=(AGV={r['aux'].get('agv_cross_corridor_violations', 0)},AMM={r['aux'].get('amm_cross_corridor_violations', 0)}) | "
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

    _fmt_table("14. Q8 — 1-LINE FUSER (SHIFTED RETURN X=59.2m) VS 4-LINE REAL LINE-STOP PRODUCTION:", q8_fuser_vs_4line, "CTU")
    for r in q8_fuser_vs_4line + [p for p in packages if p["key"] in ("4line_lean", "4line_recommended", "4line_robust")]:
        lp_parts = []
        for u in UNITS_ORDER:
            lp = r["line_production"][u]
            if lp["active"]:
                lp_parts.append(f"{u}={lp['actual_day_mean']:.1f}/{lp['plan_day']} (stop {lp['stoptime_min_day_mean']:.1f}ph/d)")
        dtm = r["delivery_time_min"]
        lines.append(
            f"     * {r['label']}: {' | '.join(lp_parts)} || "
            f"LT(min) CTU={dtm['CTU']['lead_avg_min']}/{dtm['CTU']['lead_p95_min']} "
            f"AGV={dtm['AGV']['lead_avg_min']}/{dtm['AGV']['lead_p95_min']} "
            f"AMM={dtm['AMM']['lead_avg_min']}/{dtm['AMM']['lead_p95_min']}"
        )

    _fmt_table("15. Q9 — MEETING 2026-12-17 KAIZEN TIERS & COUNTERMEASURES DS1 / DS2 (PA B 59 XE):", q9_meeting1217_kaizen, "CTU")
    for r in q9_meeting1217_kaizen:
        lp_parts = [
            f"{u}={r['line_production'][u]['actual_day_mean']:.1f}/238 ({r['line_production'][u]['stoptime_min_day_mean']:.1f}ph)"
            for u in UNITS_ORDER
        ]
        lines.append(f"     * {r['label']}: {' | '.join(lp_parts)}")

    lines.extend(["", "16. PER-LINE DELIVERY MINUTES & STAGE BREAKDOWN (PA B 59 XE):"])
    dl_b = rec_pkg.get("delivery_time_by_line_min", {})
    for u in UNITS_ORDER:
        um = dl_b.get(u, {})
        lines.append(
            f"   - {u:<15s} | CTU={um.get('CTU',{}).get('lead_avg_min',0):.2f}/{um.get('CTU',{}).get('lead_p95_min',0):.2f}ph "
            f"| AGV={um.get('AGV',{}).get('lead_avg_min',0):.2f}/{um.get('AGV',{}).get('lead_p95_min',0):.2f}ph "
            f"| AMM={um.get('AMM',{}).get('lead_avg_min',0):.2f}/{um.get('AMM',{}).get('lead_p95_min',0):.2f}ph"
        )
    ds_b = rec_pkg.get("delivery_stage_min", {})
    for fn in ("ACR", "CTU", "AGV", "AMM"):
        stf = ds_b.get(fn, {})
        lines.append(
            f"   - Stage {fn:<3s} (1 trip = {stf.get('cycle_total_min',0):.2f} ph, {stf.get('boxes_per_trip',0):.2f} th/ch): "
            f"loaded={stf.get('loaded_min',0):.2f} empty={stf.get('empty_min',0):.2f} "
            f"trackBlk={stf.get('track_block_min',0):.2f} batchW={stf.get('batch_wait_min',0):.2f} "
            f"minor={stf.get('minor_stop_min',0):.2f} op={stf.get('load_unload_min',0):.2f} chg={stf.get('charge_min',0):.2f} ph"
        )

    vs_b = rec_pkg.get("vehicle_stats", [])
    if vs_b:
        lines.extend(["", "17. PER-VEHICLE RUNTIME SUMMARY BY FLEET (PA B 59 XE):"])
        for fn in ("ACR", "CTU", "AGV", "AMM"):
            f_rows = [r for r in vs_b if r["fleet"] == fn]
            if not f_rows:
                continue
            tr_lo = min(r["trips_day"] for r in f_rows)
            tr_hi = max(r["trips_day"] for r in f_rows)
            cy_avg = sum(r["cycle_avg_min"] for r in f_rows) / len(f_rows)
            cy_p95 = max(r["cycle_p95_min"] for r in f_rows)
            cy_max = max(r["cycle_max_min"] for r in f_rows)
            ut_lo = min(r["active_util_pct"] for r in f_rows)
            ut_hi = max(r["active_util_pct"] for r in f_rows)
            lines.append(
                f"   - {fn:<3s} ({len(f_rows):2d} xe): trips/day={tr_lo:.1f}..{tr_hi:.1f} | "
                f"cycle avg/p95/max={cy_avg:.2f}/{cy_p95:.2f}/{cy_max:.2f} ph | active_util={ut_lo:.1f}..{ut_hi:.1f}%"
            )

    OUT_SUMMARY_TXT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def refresh_traces_only(include_q5_report: bool = False) -> None:
    """Fast path (~45s): re-record 7 5-day replay traces + 488-SKU inventory events (+ optional 5-seed Q5 init stock table)."""
    t0 = time.perf_counter()
    _spec, skus, stations = load_inputs()
    _cal_1x1, tr_cal_1x1 = run_fuser23_calibration(stations, 1, 1, "FUSER-23: 1 ACR + 1 CTU (Stop benchmark)")
    _cal_3x5, tr_cal_3x5 = run_fuser23_calibration(stations, 3, 5, "FUSER-23: 3 ACR + 5 CTU (Home-queue blocked)")
    q5_seeds = (11, 22, 33, 44, 55) if include_q5_report else (11,)
    trace_cfgs = [
        ("4line_lean", False, SimConfig("Gói A — Tối thiểu Outbound (Inbound 0, CTU A=100%, Excel 2)", n_acr=9, n_ctu=25, n_agv=15, n_amm=2, inbound_boxes_per_shift=0.0, ctu_availability=1.0, seeds=(11,), line_wait_on_stockout=True, record_trace_shift1=True)),
        ("4line_recommended", False, SimConfig("Gói B — Khuyến nghị thực tế (Inbound 300, CTU A=95%, Excel 2)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, seeds=(11,), line_wait_on_stockout=True, record_trace_shift1=True)),
        ("4line_rec_init0", True, SimConfig("Đầu Ngày 1 = 0 (trống trơn 488 mã) · Gói B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, init_stock_mode="zero", seeds=q5_seeds, line_wait_on_stockout=True, record_trace_shift1=True)),
        ("4line_rec_init1", True, SimConfig("Đầu Ngày 1 = Sẵn 1 thùng/mã · Gói B (59 xe)", n_acr=14, n_ctu=27, n_agv=16, n_amm=2, inbound_boxes_per_shift=300.0, ctu_availability=0.95, init_stock_mode="one_box", seeds=q5_seeds, line_wait_on_stockout=True, record_trace_shift1=True)),
        ("4line_robust", False, SimConfig("Gói C — Bền vững cân bằng 1:1 (Inbound 516, 2 sóng, CTU A=90%, Excel 2)", n_acr=18, n_ctu=30, n_agv=17, n_amm=2, inbound_boxes_per_shift=516.0, inbound_pattern="two_wave_peak", ctu_availability=0.90, amm_max_batch=5, seeds=(11,), line_wait_on_stockout=True, record_trace_shift1=True)),
        ("fuser_only_lean", False, SimConfig("Chỉ 1 line FUSER — Thực tế (15 xe · Inbound 75 · CTU 95% · vòng về sát FUSER)", n_acr=4, n_ctu=6, n_agv=4, n_amm=1, inbound_boxes_per_shift=75.0, ctu_availability=0.95, active_units=("FUSER",), fuser_only_short_return=True, seeds=(11,), line_wait_on_stockout=True, record_trace_shift1=True)),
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
