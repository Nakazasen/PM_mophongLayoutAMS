"""Scenario sweep orchestrators, Windows multiprocessing worker, and targeted trace refresh CLI helpers."""

from __future__ import annotations

import json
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
from des.network import ControlPointNetwork
from des.payloads import _write_traces_gz
from des.simulator import run_integrated_scenario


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
