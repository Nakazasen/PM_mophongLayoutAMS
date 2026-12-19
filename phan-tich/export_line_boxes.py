"""Export line-side container counts (baseline 500 boxes + DES-solved 238 machines/shift plan).

Reads the canonical customer workbook READ-ONLY (never modifies it) and writes:
  1. mo-phong-des/layout_boxes_238_plan.json
     Exact per-SKU & per-K container counts for:
       - Baseline threshold (30 m/min all, AGV 100 s, AMM 1×127 s, +2×Takt = 230 s -> 500 boxes)
       - 1 line FUSER (15 xe) solved to hit 238 máy/ca
       - 4 line PA B (59 xe) solved to hit 238 máy/ca
  2. bao-cao/Bang_so_luong_thung_tren_line_theo_K.xlsx
     Formatted 4-sheet executive workbook (zero customer jargon / zero "trạm"):
       - ALL_80K_Layout_238May (all 80 ca thao tác K1–K20 comparing Baseline 500 vs 4 line 238/ca vs 1 line FUSER 238/ca)
       - Bang_5Cot_Chuan_Tong_Hop (exact 5-column layout matching customer Tổng hợp!A1:E85 + side-by-side 4 line 238/ca)
       - 1_Line_FUSER_238May (focused FUSER K1–K20 layout comparison)
       - Chi_tiet_488_Ma (full 488-SKU breakdown: Cột M, Cột AB 1-line 238/ca, Cột AC 4-line 238/ca, delta, formula)

Single-SKU threshold formula (unified 30 m/min = 0.50 m/s = 2.0 s/m across CTU, AGV, AMM):
  - CTU (Oricon/Hancon): base = 340 + 194 + 13 + L/30 + 13;     trig = base + 2 × 115
  - AGV (Ngoài Oricon) : base = 100 + L/30 + 100;               trig = base + 2 × 115
  - AMM (Cellcon)      : base = L/30 + 127;                     trig = base + 2 × 115
"""

from __future__ import annotations

import json
import re
import sys
import warnings
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
DES_DIR = ROOT_DIR / "mo-phong-des"
if str(DES_DIR) not in sys.path:
    sys.path.insert(0, str(DES_DIR))

import domain_rules as dr  # noqa: E402
import project_paths as pp  # noqa: E402

PLAN_JSON = pp.DES_DIR / "layout_boxes_238_plan.json"

TAKT_S = dr.TAKT_S
MACHINES_PER_DAY = dr.MACHINES_PER_DAY
SPEED_M_S = dr.SPEED_M_S
CTU_SPEED_M_S = dr.CTU_SPEED_M_S
STATION_NON_CELLCON_MAX = dr.STATION_NON_CELLCON_MAX
STATION_NON_CELLCON_AVE = dr.STATION_NON_CELLCON_AVE
STATION_CELLCON_MAX = dr.STATION_CELLCON_MAX
STATION_CELLCON_AVE = dr.STATION_CELLCON_AVE
ACR_CYCLE_S = dr.ACR_CYCLE_S
CONV_TOTAL_S = dr.CONV_TOTAL_S
CTU_PICK_S = dr.CTU_PICK_S
CTU_SWAP_S = dr.CTU_SWAP_S
AGV_SINGLE_PREP_S = dr.AGV_SINGLE_PREP_S
AGV_LINE_OP_S = dr.AGV_LINE_OP_S
AMM_SINGLE_OP_S = dr.AMM_SINGLE_OP_S
DELAY_MARGIN_S = dr.DELAY_MARGIN_S

UNITS_ORDER = list(dr.UNITS_ORDER)
MODE_CONTAINER_VI = dict(dr.MODE_CONTAINER_VI)

_ELB_REQUIRED_COLS = (
    "unit",
    "part_no",
    "part_name",
    "usage",
    "qty_box",
    "ctu_flag",
    "amm_flag",
    "agv_flag",
    "k_code",
    "std",
    "ctu_go_s",
    "amm_go_m",
    "agv_go_m",
    "amm_op_s",
)


def resolve_data_columns(ws) -> dict[str, int]:
    """Resolve Data sheet columns via the shared domain_rules header resolver."""
    cols = dr.resolve_data_columns(
        ws,
        zero_based=False,
        required_keys=_ELB_REQUIRED_COLS,
        include_optional_line_boxes=True,
    )
    if "line_boxes" not in cols:
        raise ValueError("Missing column matching ('số lượng thùng trên line',) in Data headers")
    return cols


def compute_all_rows(src_xlsx: Path) -> tuple[list[dict[str, Any]], int]:
    """Read all 488 Data rows from source Excel and compute single-SKU threshold & boxes_on_line."""
    wb = openpyxl.load_workbook(src_xlsx, data_only=True)
    ws = wb["Data"]
    dcol = resolve_data_columns(ws)
    col_target_idx = dcol.get("line_boxes_after", dcol["line_boxes"])

    rows: list[dict[str, Any]] = []
    for r in range(2, ws.max_row + 1):
        unit_raw = ws.cell(r, dcol["unit"]).value
        if unit_raw is None or not str(unit_raw).strip():
            continue
        unit = str(unit_raw).strip()
        part_no = str(ws.cell(r, dcol["part_no"]).value).strip()
        part_name = str(ws.cell(r, dcol["part_name"]).value or "").strip()
        usage = float(ws.cell(r, dcol["usage"]).value)
        qty_box = float(ws.cell(r, dcol["qty_box"]).value)
        k_code = str(ws.cell(r, dcol["k_code"]).value).strip()
        std = str(ws.cell(r, dcol["std"]).value).strip()
        k_num = int(re.search(r"(\d+)", k_code).group(1))

        f_ctu = str(ws.cell(r, dcol["ctu_flag"]).value or "").strip().lower() == "o"
        f_amm = str(ws.cell(r, dcol["amm_flag"]).value or "").strip().lower() == "o"
        f_agv = str(ws.cell(r, dcol["agv_flag"]).value or "").strip().lower() == "o"
        if f_ctu:
            mode = "CTU"
            go_s = float(ws.cell(r, dcol["ctu_go_s"]).value)
            go_m = go_s * CTU_SPEED_M_S
            base_lt = ACR_CYCLE_S + CONV_TOTAL_S + CTU_PICK_S + go_s + CTU_SWAP_S
            formula_note = f"340+194+13+{go_s:.0f}s (30 m/phút)+13 + 230s"
        elif f_amm:
            mode = "AMM"
            go_m = float(ws.cell(r, dcol["amm_go_m"]).value)
            go_s = go_m / SPEED_M_S
            amm_op = float(ws.cell(r, dcol["amm_op_s"]).value or AMM_SINGLE_OP_S)
            base_lt = go_s + amm_op
            formula_note = f"{go_s:.0f}s (30 m/phút)+{amm_op:.0f}s + 230s"
        elif f_agv:
            mode = "AGV"
            go_m = max(40.0, float(ws.cell(r, dcol["agv_go_m"]).value))
            go_s = go_m / SPEED_M_S
            base_lt = AGV_SINGLE_PREP_S + go_s + AGV_LINE_OP_S
            formula_note = f"100+{go_s:.0f}s (30 m/phút)+100 + 230s"
        else:
            raise ValueError(f"Row {r} ({part_no}) has no active mode flag")

        pol = dr.compute_sku_pull_policy(
            mode=mode,
            usage=usage,
            qty_box=qty_box,
            sec_per_box=(qty_box / usage) * TAKT_S,
            base_lt=base_lt,
            takt_s=TAKT_S,
            trigger_mode="box_place",
            rack_policy="auto",
        )
        trig_lt = pol.trig_lt
        boxes_on_line = int(pol.max_boxes)
        rop_eff = pol.rop

        rows.append({
            "excel_row": r,
            "unit": unit,
            "k_code": k_code,
            "k_num": k_num,
            "std": std,
            "part_no": part_no,
            "part_name": part_name,
            "mode": mode,
            "container_type": MODE_CONTAINER_VI[mode],
            "usage": usage,
            "qty_box": qty_box,
            "boxes_day": MACHINES_PER_DAY * usage / qty_box,
            "go_m": round(go_m, 2),
            "go_s": round(go_s, 1),
            "base_lt_s": round(base_lt, 1),
            "delay_s": DELAY_MARGIN_S,
            "trig_lt_s": round(trig_lt, 1),
            "rop_pcs": round(rop_eff, 2),
            "rop_box_ratio": round(rop_eff / qty_box, 3),
            "boxes_on_line": boxes_on_line,
            "formula_note": formula_note,
        })
    wb.close()
    assert len(rows) == 488, f"Expected 488 Data rows, got {len(rows)}"
    return rows, col_target_idx


def solve_des_boxes_for_238(
    skus: list[Any],
    base_cfg: Any,
    max_rounds: int = 10,
    tag: str = "",
) -> dict[str, Any]:
    """Iteratively add +1 box on every SKU with stop_min_day > 0 until active lines hit 238 machines/shift.

    Does NOT cap at 10 boxes/K during solving so engineers can see the exact layout container demand
    versus the physical 10 non-Cellcon / 3 Cellcon ceiling.
    """
    from des.simulator import run_integrated_scenario

    extra_by_part: dict[str, int] = {}
    rounds_log: list[dict[str, Any]] = []
    final_prod: dict[str, Any] = {}
    final_stop_skus: list[dict[str, Any]] = []
    converged = False

    for rd in range(0, max_rounds + 1):
        cfg = replace(
            base_cfg,
            hot_sku_extra_boxes=tuple(sorted(extra_by_part.items())),
            line_wait_on_stockout=True,
            record_trace_shift1=False,
        )
        summary, _ = run_integrated_scenario(skus, cfg)
        prod = {
            u: {
                "actual_day_mean": float(summary["line_production"][u]["actual_day_mean"]),
                "actual_day_min": int(summary["line_production"][u]["actual_day_min"]),
                "stoptime_min_day_mean": float(summary["line_production"][u]["stoptime_min_day_mean"]),
                "stop_events_day_mean": float(summary["line_production"][u]["stop_events_day_mean"]),
            }
            for u in base_cfg.active_units
        }
        top_stops = summary.get("aux", {}).get("root_cause", {}).get("top_stop_skus", [])
        stopping = [x for x in top_stops if float(x.get("stop_min_day", 0.0)) > 0.0]
        added_total = sum(extra_by_part.values())
        prod_str = " | ".join(f"{u}={prod[u]['actual_day_mean']:.2f} (min {prod[u]['actual_day_min']})" for u in base_cfg.active_units)
        print(f"  [{tag}] round {rd:2d}: +{added_total:3d} boxes ({len(extra_by_part):3d} mã) | stops={len(stopping):3d} mã | {prod_str}")
        rounds_log.append({
            "round": rd,
            "extra_boxes_total": added_total,
            "extra_sku_count": len(extra_by_part),
            "stopping_sku_count": len(stopping),
            "line_production": prod,
        })
        final_prod = prod
        final_stop_skus = stopping
        if all(prod[u]["actual_day_mean"] >= 237.99 and prod[u]["stoptime_min_day_mean"] <= 0.01 for u in base_cfg.active_units):
            converged = True
            break
        if not stopping or rd == max_rounds:
            break
        # Increment +1 box on every SKU still stopping the line
        for x in stopping:
            pno = x["part_no"]
            extra_by_part[pno] = extra_by_part.get(pno, 0) + 1

    all_ge_236 = all(final_prod[u]["actual_day_mean"] >= 236.0 for u in base_cfg.active_units)
    return {
        "label": base_cfg.label,
        "fleet": {"ACR": base_cfg.n_acr, "CTU": base_cfg.n_ctu, "AGV": base_cfg.n_agv, "AMM": base_cfg.n_amm},
        "active_units": list(base_cfg.active_units),
        "converged": converged,
        "all_lines_ge_236": all_ge_236,
        "rounds_run": len(rounds_log) - 1,
        "extra_boxes_total": sum(extra_by_part.values()),
        "extra_sku_count": len(extra_by_part),
        "extra_by_part": {k: int(v) for k, v in sorted(extra_by_part.items())},
        "final_line_production": final_prod,
        "remaining_stopping_skus": [
            {"part_no": x["part_no"], "unit": x["unit"], "k": x["process_k"], "mode": x["mode"], "stop_min_day": x["stop_min_day"]}
            for x in final_stop_skus[:20]
        ],
        "rounds_log": rounds_log,
    }


def _agg_k_map(rows: list[dict[str, Any]], extra_map: dict[str, int] | None = None) -> dict[tuple[str, int], dict[str, Any]]:
    by_uk: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for item in rows:
        by_uk[(item["unit"], item["k_num"])].append(item)
    out: dict[tuple[str, int], dict[str, Any]] = {}
    emap = extra_map or {}
    for unit in UNITS_ORDER:
        for k_num in range(1, 21):
            sub = by_uk.get((unit, k_num), [])
            ctu_b = sum(x["boxes_on_line"] + emap.get(x["part_no"], 0) for x in sub if x["mode"] == "CTU")
            agv_b = sum(x["boxes_on_line"] + emap.get(x["part_no"], 0) for x in sub if x["mode"] == "AGV")
            amm_b = sum(x["boxes_on_line"] + emap.get(x["part_no"], 0) for x in sub if x["mode"] == "AMM")
            non_cell = ctu_b + agv_b
            tot = non_cell + amm_b
            added_notes = [
                f"{x['part_no']} ({MODE_CONTAINER_VI[x['mode']]}: {x['boxes_on_line']}→{x['boxes_on_line'] + emap[x['part_no']]})"
                for x in sorted(sub, key=lambda i: (-emap.get(i["part_no"], 0), i["part_no"]))
                if emap.get(x["part_no"], 0) > 0
            ]
            out[(unit, k_num)] = {
                "unit": unit,
                "k_code": f"K{k_num}",
                "std": f"STD{k_num}",
                "skus": len(sub),
                "ctu_boxes": int(ctu_b),
                "agv_boxes": int(agv_b),
                "non_cellcon_boxes": int(non_cell),
                "amm_boxes": int(amm_b),
                "total_boxes": int(tot),
                "over_non_cellcon": max(0, int(non_cell) - STATION_NON_CELLCON_MAX),
                "over_cellcon": max(0, int(amm_b) - STATION_CELLCON_MAX),
                "added_note": "; ".join(added_notes),
            }
    return out


def compute_and_save_plan(src_xlsx: Path, out_json: Path = PLAN_JSON, max_rounds: int = 10) -> dict[str, Any]:
    from des.config import SimConfig
    from des.data_loader import load_inputs

    rows, _ = compute_all_rows(src_xlsx)
    _, skus, _ = load_inputs()

    print("Solving DES layout container plan for 1 line FUSER (15 xe) -> 238 máy/ca...")
    cfg_1line = SimConfig(
        label="Chỉ 1 line FUSER — Thực tế (15 xe · nhập 75 thùng/ngày · CTU 95%)",
        n_acr=4, n_ctu=6, n_agv=4, n_amm=1,
        inbound_boxes_per_shift=75.0,
        ctu_availability=0.95,
        active_units=("FUSER",),
        fuser_only_short_return=True,
        line_wait_on_stockout=True,
    )
    sol_1line = solve_des_boxes_for_238(skus, cfg_1line, max_rounds=max_rounds, tag="1line_FUSER")

    print("Solving DES layout container plan for 4 line PA B (59 xe) -> 238 máy/ca...")
    cfg_4line = SimConfig(
        label="Phương án B — 4 line thực tế (59 xe · nhập 300 thùng/ngày · CTU 95%)",
        n_acr=14, n_ctu=27, n_agv=16, n_amm=2,
        inbound_boxes_per_shift=300.0,
        ctu_availability=0.95,
        line_wait_on_stockout=True,
    )
    sol_4line = solve_des_boxes_for_238(skus, cfg_4line, max_rounds=max_rounds, tag="4line_PAB")

    extra_1 = sol_1line["extra_by_part"]
    extra_4 = sol_4line["extra_by_part"]
    for x in rows:
        x["boxes_1line_238"] = int(x["boxes_on_line"] + (extra_1.get(x["part_no"], 0) if x["unit"] == "FUSER" else 0))
        x["boxes_4line_238"] = int(x["boxes_on_line"] + extra_4.get(x["part_no"], 0))
        x["delta_1line"] = int(x["boxes_1line_238"] - x["boxes_on_line"])
        x["delta_4line"] = int(x["boxes_4line_238"] - x["boxes_on_line"])

    agg_base = _agg_k_map(rows)
    agg_1 = _agg_k_map(rows, extra_1)
    agg_4 = _agg_k_map(rows, extra_4)

    over10_4line = [
        {"unit": u, "k": f"K{k}", "non_cellcon": agg_4[(u, k)]["non_cellcon_boxes"], "cellcon": agg_4[(u, k)]["amm_boxes"]}
        for u in UNITS_ORDER for k in range(1, 21)
        if agg_4[(u, k)]["over_non_cellcon"] > 0 or agg_4[(u, k)]["over_cellcon"] > 0
    ]
    over10_1line = [
        {"unit": "FUSER", "k": f"K{k}", "non_cellcon": agg_1[("FUSER", k)]["non_cellcon_boxes"], "cellcon": agg_1[("FUSER", k)]["amm_boxes"]}
        for k in range(1, 21)
        if agg_1[("FUSER", k)]["over_non_cellcon"] > 0 or agg_1[("FUSER", k)]["over_cellcon"] > 0
    ]

    plan = {
        "formula_spec": {
            "speed_m_per_min_all": dr.SPEED_M_PER_MIN,
            "agv_single_prep_s": dr.AGV_SINGLE_PREP_S,
            "agv_line_op_s": dr.AGV_LINE_OP_S,
            "agv_lookahead_takts": dr.AGV_LOOKAHEAD_TAKTS,
            "agv_different_process_only": dr.AGV_DIFFERENT_PROCESS_ONLY,
            "amm_single_op_s": dr.AMM_SINGLE_OP_S,
            "amm_max_batch": dr.AMM_MAX_BATCH,
            "amm_proactive_batch": dr.AMM_PROACTIVE_BATCH,
            "delay_margin_s": dr.DELAY_MARGIN_S,
            "station_non_cellcon_ave": STATION_NON_CELLCON_AVE,
            "station_non_cellcon_max": STATION_NON_CELLCON_MAX,
            "station_cellcon_ave": STATION_CELLCON_AVE,
            "station_cellcon_max": STATION_CELLCON_MAX,
        },
        "baseline_summary": {
            "total_skus": len(rows),
            "total_boxes": sum(x["boxes_on_line"] for x in rows),
            "one_box_skus": sum(1 for x in rows if x["boxes_on_line"] == 1),
            "multi_box_skus": sum(1 for x in rows if x["boxes_on_line"] > 1),
            "by_line": {
                u: {
                    "ctu_boxes": sum(agg_base[(u, k)]["ctu_boxes"] for k in range(1, 21)),
                    "agv_boxes": sum(agg_base[(u, k)]["agv_boxes"] for k in range(1, 21)),
                    "non_cellcon_boxes": sum(agg_base[(u, k)]["non_cellcon_boxes"] for k in range(1, 21)),
                    "amm_boxes": sum(agg_base[(u, k)]["amm_boxes"] for k in range(1, 21)),
                    "total_boxes": sum(agg_base[(u, k)]["total_boxes"] for k in range(1, 21)),
                }
                for u in UNITS_ORDER
            },
        },
        "sol_1line_fuser": sol_1line,
        "sol_4line_pab": sol_4line,
        "over_cap_4line": over10_4line,
        "over_cap_1line_fuser": over10_1line,
        "rows_488": rows,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved layout plan JSON -> {out_json} ({out_json.stat().st_size:,} B)")
    return plan


def build_per_k_summary_workbook(dst_xlsx: Path, plan: dict[str, Any]) -> None:
    """Generate formatted 4-sheet executive workbook matching customer Tổng hợp."""
    rows = plan["rows_488"]
    extra_1 = plan["sol_1line_fuser"]["extra_by_part"]
    extra_4 = plan["sol_4line_pab"]["extra_by_part"]
    agg_base = _agg_k_map(rows)
    agg_1 = _agg_k_map(rows, extra_1)
    agg_4 = _agg_k_map(rows, extra_4)

    wb = openpyxl.Workbook()
    font_title = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
    font_sub = Font(name="Calibri", size=10, italic=True, color="1E293B")
    font_hdr = Font(name="Calibri", size=9.5, bold=True, color="FFFFFF")
    font_data = Font(name="Calibri", size=9.5, color="0F172A")
    font_bold = Font(name="Calibri", size=9.5, bold=True, color="0F172A")
    font_warn = Font(name="Calibri", size=9.5, bold=True, color="B91C1C")
    font_ok = Font(name="Calibri", size=9.5, bold=True, color="047857")

    fill_navy = PatternFill("solid", fgColor="0F172A")
    fill_blue = PatternFill("solid", fgColor="1D4ED8")
    fill_teal = PatternFill("solid", fgColor="0F766E")
    fill_amber = PatternFill("solid", fgColor="B45309")
    fill_sub = PatternFill("solid", fgColor="E2E8F0")
    fill_sec = PatternFill("solid", fgColor="DBEAFE")
    fill_zebra = PatternFill("solid", fgColor="F8FAFC")
    fill_total = PatternFill("solid", fgColor="FEF3C7")
    fill_warn = PatternFill("solid", fgColor="FEE2E2")
    fill_add = PatternFill("solid", fgColor="FFEDD5")

    thin = Side(style="thin", color="CBD5E1")
    med = Side(style="medium", color="475569")
    bdr = Border(left=thin, right=thin, top=thin, bottom=thin)
    bdr_tot = Border(left=thin, right=thin, top=med, bottom=med)

    al_c = Alignment(horizontal="center", vertical="center", wrap_text=True)
    al_l = Alignment(horizontal="left", vertical="center", wrap_text=True)
    al_r = Alignment(horizontal="right", vertical="center")

    # --- Sheet 1: ALL_80K_Layout_238May ---
    ws1 = wb.active
    ws1.title = "ALL_80K_Layout_238May"
    ws1.merge_cells("A1:O1")
    ws1["A1"] = "BẢNG TỔNG HỢP SỐ THÙNG TRÊN LINE CHO TOÀN BỘ 80 CÔNG ĐOẠN (K1–K20 × 4 LINE) — NGƯỠNG CƠ SỞ 500 THÙNG SO VỚI ĐẠT 238 MÁY/CA"
    ws1["A1"].font = font_title
    ws1["A1"].fill = fill_navy
    ws1["A1"].alignment = al_l
    ws1.row_dimensions[1].height = 28

    p4_tot = plan["baseline_summary"]["total_boxes"] + plan["sol_4line_pab"]["extra_boxes_total"]
    ws1.merge_cells("A2:O2")
    ws1["A2"] = (
        f"Tốc độ 30 m/phút toàn bộ thiết bị (CTU, AGV, AMM) · Ngưỡng 1 mã: AGV 100 giây + L/30 + 100 giây + 230 giây · AMM L/30 + 127 giây + 230 giây · "
        f"Gom cùng nhánh (AGV cửa sổ 2×Takt tối đa 3 thùng · AMM chủ động tối đa 6 hộp) · Cơ sở: {plan['baseline_summary']['total_boxes']} thùng | "
        f"4 line đạt 238 máy/ca (59 xe): {p4_tot} thùng (+{plan['sol_4line_pab']['extra_boxes_total']} thùng) | "
        f"Sức chứa hiện tại: Trung bình 2 hộp Cellcon & 9 thùng ngoài Cellcon · Tối đa 3 hộp Cellcon & 10 thùng ngoài Cellcon"
    )
    ws1["A2"].font = font_sub
    ws1["A2"].fill = fill_sub
    ws1["A2"].alignment = al_l
    ws1.row_dimensions[2].height = 28

    # Grouped band header row 4 + column headers row 5
    ws1.row_dimensions[4].height = 22
    ws1.row_dimensions[5].height = 36
    ws1.merge_cells("A4:B4")
    ws1["A4"] = "Công đoạn"
    ws1.merge_cells("C4:G4")
    ws1["C4"] = "Ngưỡng cơ sở (đường thông 1 mã + 2×Takt)"
    ws1.merge_cells("H4:L4")
    ws1["H4"] = "Đủ thùng đạt 238 máy/ca — 4 Line (59 xe, Phương án B)"
    ws1.merge_cells("M4:O4")
    ws1["M4"] = "Chênh lệch & So với sức chứa tối đa (10 ngoài Cellcon / 3 Cellcon)"
    for rng, fl in (("A4:B4", fill_navy), ("C4:G4", fill_blue), ("H4:L4", fill_teal), ("M4:O4", fill_amber)):
        ws1[rng.split(":")[0]].font = font_hdr
        ws1[rng.split(":")[0]].fill = fl
        ws1[rng.split(":")[0]].alignment = al_c
        for row_cells in ws1[rng]:
            for cell in row_cells:
                cell.fill = fl
                cell.border = bdr

    hdrs1 = [
        "UNIT/SUB", "Công đoạn (K)",
        "Oricon (CTU)", "Ngoài Oricon (AGV)", "Oricon + Ngoài Oricon", "Cellcon (AMM)", "Tổng (cơ sở)",
        "Oricon (CTU)", "Ngoài Oricon (AGV)", "Oricon + Ngoài Oricon", "Cellcon (AMM)", "Tổng (238 máy/ca)",
        "Tăng thêm (thùng)", "So với sức chứa tối đa", "Ghi chú mã cần tăng thùng (4 line)",
    ]
    for ci, h in enumerate(hdrs1, start=1):
        c = ws1.cell(5, ci, h)
        c.font = font_hdr
        c.fill = fill_navy if ci <= 2 else (fill_blue if ci <= 7 else (fill_teal if ci <= 12 else fill_amber))
        c.alignment = al_c
        c.border = bdr

    cur = 6
    subtotal_rows: list[int] = []
    for unit in UNITS_ORDER:
        start_r = cur
        for k_num in range(1, 21):
            b0 = agg_base[(unit, k_num)]
            b4 = agg_4[(unit, k_num)]
            flags = []
            if b4["over_non_cellcon"] > 0:
                flags.append(f"Vượt +{b4['over_non_cellcon']} thùng ngoài Cellcon")
            if b4["over_cellcon"] > 0:
                flags.append(f"Vượt +{b4['over_cellcon']} hộp Cellcon")
            flag_txt = ", ".join(flags) if flags else "Đạt"
            vals = [
                unit, b0["k_code"],
                b0["ctu_boxes"], b0["agv_boxes"], f"=C{cur}+D{cur}", b0["amm_boxes"], f"=E{cur}+F{cur}",
                b4["ctu_boxes"], b4["agv_boxes"], f"=H{cur}+I{cur}", b4["amm_boxes"], f"=J{cur}+K{cur}",
                f"=L{cur}-G{cur}", flag_txt, b4["added_note"] or "Giữ nguyên cơ sở",
            ]
            ws1.row_dimensions[cur].height = 19 if not b4["added_note"] else 28
            over_any = bool(flags)
            has_add = b4["total_boxes"] > b0["total_boxes"]
            for ci, v in enumerate(vals, start=1):
                c = ws1.cell(cur, ci, v)
                c.border = bdr
                c.alignment = al_l if ci in (1, 15) else al_c
                if over_any and ci in (10, 12, 14):
                    c.font = font_warn
                    c.fill = fill_warn
                elif has_add and ci in (12, 13):
                    c.font = font_bold
                    c.fill = fill_add
                elif ci == 14 and not over_any:
                    c.font = font_ok
                    if cur % 2 == 0:
                        c.fill = fill_zebra
                else:
                    c.font = font_bold if ci in (2, 5, 7, 10, 12) else font_data
                    if cur % 2 == 0:
                        c.fill = fill_zebra
            cur += 1
        end_r = cur - 1
        ws1.row_dimensions[cur].height = 22
        sub_vals = [
            unit, "Tổng cộng",
            f"=SUM(C{start_r}:C{end_r})", f"=SUM(D{start_r}:D{end_r})", f"=SUM(E{start_r}:E{end_r})",
            f"=SUM(F{start_r}:F{end_r})", f"=SUM(G{start_r}:G{end_r})",
            f"=SUM(H{start_r}:H{end_r})", f"=SUM(I{start_r}:I{end_r})", f"=SUM(J{start_r}:J{end_r})",
            f"=SUM(K{start_r}:K{end_r})", f"=SUM(L{start_r}:L{end_r})",
            f"=L{cur}-G{cur}",
            f"{sum(1 for kk in range(1, 21) if agg_4[(unit, kk)]['over_non_cellcon'] > 0 or agg_4[(unit, kk)]['over_cellcon'] > 0)}/20 công đoạn vượt",
            "",
        ]
        for ci, v in enumerate(sub_vals, start=1):
            c = ws1.cell(cur, ci, v)
            c.font = font_bold
            c.fill = fill_sec
            c.alignment = al_l if ci in (1, 15) else al_c
            c.border = bdr_tot
        subtotal_rows.append(cur)
        cur += 1

    # Grand total row
    ws1.row_dimensions[cur].height = 24
    gt_vals = ["TỔNG 4 LINE", "80 công đoạn"]
    for col_i in range(3, 14):
        cl = get_column_letter(col_i)
        gt_vals.append("=" + "+".join(f"{cl}{sr}" for sr in subtotal_rows))
    gt_vals.extend([
        f"{len(plan['over_cap_4line'])}/80 công đoạn vượt",
        f"Đã tăng {plan['sol_4line_pab']['extra_sku_count']} mã (+{plan['sol_4line_pab']['extra_boxes_total']} thùng)",
    ])
    for ci, v in enumerate(gt_vals, start=1):
        c = ws1.cell(cur, ci, v)
        c.font = font_bold
        c.fill = fill_total
        c.alignment = al_l if ci in (1, 15) else al_c
        c.border = bdr_tot

    widths1 = [17, 14, 13, 16, 17, 13, 13, 13, 16, 17, 13, 15, 13, 25, 56]
    for ci, w in enumerate(widths1, start=1):
        ws1.column_dimensions[get_column_letter(ci)].width = w
    ws1.freeze_panes = "C6"
    ws1.auto_filter.ref = f"A5:O{cur - 1}"

    # --- Sheet 2: Bang_5Cot_Chuan_Tong_Hop ---
    ws2 = wb.create_sheet("Bang_5Cot_Chuan_Tong_Hop")
    hdrs2 = [
        "UNIT/SUB", "工程 / Công đoạn (K)",
        "Oricon-Hancon品 CTU + 非Oricon\n（ライン上の箱）",
        "Cellcon品 AMM\n（ライン上の箱）",
        "total",
        "",
        "Oricon + Ngoài Oricon (4 line 238 máy/ca)",
        "Cellcon (4 line 238 máy/ca)",
        "Tổng cộng (4 line 238 máy/ca)",
    ]
    ws2.row_dimensions[1].height = 36
    for ci, h in enumerate(hdrs2, start=1):
        c = ws2.cell(1, ci, h)
        if ci == 6:
            continue
        c.font = font_hdr
        c.fill = fill_blue if ci <= 5 else fill_teal
        c.alignment = al_c
        c.border = bdr
    r2 = 2
    for unit in UNITS_ORDER:
        sr2 = r2
        for k_num in range(1, 21):
            b0 = agg_base[(unit, k_num)]
            b4 = agg_4[(unit, k_num)]
            vals2 = [
                unit, b0["k_code"], b0["non_cellcon_boxes"], b0["amm_boxes"], f"=C{r2}+D{r2}",
                None, b4["non_cellcon_boxes"], b4["amm_boxes"], f"=G{r2}+H{r2}",
            ]
            ws2.row_dimensions[r2].height = 18
            for ci, v in enumerate(vals2, start=1):
                if ci == 6:
                    continue
                c = ws2.cell(r2, ci, v)
                c.font = font_bold if ci in (5, 9) else font_data
                if r2 % 2 == 1:
                    c.fill = fill_zebra
                c.alignment = al_c
                c.border = bdr
            r2 += 1
        er2 = r2 - 1
        ws2.row_dimensions[r2].height = 20
        sub2 = [
            unit, "Tổng cộng",
            f"=SUM(C{sr2}:C{er2})", f"=SUM(D{sr2}:D{er2})", f"=C{r2}+D{r2}",
            None,
            f"=SUM(G{sr2}:G{er2})", f"=SUM(H{sr2}:H{er2})", f"=G{r2}+H{r2}",
        ]
        for ci, v in enumerate(sub2, start=1):
            if ci == 6:
                continue
            c = ws2.cell(r2, ci, v)
            c.font = font_bold
            c.fill = fill_sec
            c.alignment = al_c
            c.border = bdr_tot
        r2 += 1
    for ci, w in enumerate([18, 16, 22, 16, 10, 3, 26, 20, 22], start=1):
        ws2.column_dimensions[get_column_letter(ci)].width = w
    ws2.freeze_panes = "A2"

    # --- Sheet 3: 1_Line_FUSER_238May ---
    ws3 = wb.create_sheet("1_Line_FUSER_238May")
    ws3.merge_cells("A1:N1")
    ws3["A1"] = "CHỈ 1 LINE FUSER (15 XE · NHẬP 75 THÙNG/NGÀY · CTU 95%) — SO SÁNH CƠ SỞ SO VỚI ĐẠT 238 MÁY/CA"
    ws3["A1"].font = font_title
    ws3["A1"].fill = fill_navy
    ws3["A1"].alignment = al_l
    ws3.row_dimensions[1].height = 28

    f1_p = plan["sol_1line_fuser"]["final_line_production"]["FUSER"]
    ws3.merge_cells("A2:N2")
    ws3["A2"] = (
        f"Kết quả mô phỏng sau khi bổ sung +{plan['sol_1line_fuser']['extra_boxes_total']} thùng ({plan['sol_1line_fuser']['extra_sku_count']} mã): "
        f"đạt Trung bình {f1_p['actual_day_mean']:.2f} máy/ca (thấp nhất {f1_p['actual_day_min']} máy/ca, dừng Trung bình {f1_p['stoptime_min_day_mean']:.2f} phút/ca)."
    )
    ws3["A2"].font = font_sub
    ws3["A2"].fill = fill_sub
    ws3["A2"].alignment = al_l
    ws3.row_dimensions[2].height = 22

    hdrs3 = [
        "Công đoạn (K)", "Giá STD",
        "Oricon cơ sở", "Ngoài Oricon cơ sở", "Cellcon cơ sở", "Tổng cơ sở",
        "Oricon 238 máy/ca", "Ngoài Oricon 238 máy/ca", "Oricon + Ngoài Oricon", "Cellcon 238 máy/ca", "Tổng 238 máy/ca",
        "Tăng thêm (thùng)", "So với sức chứa tối đa", "Ghi chú mã cần tăng thùng",
    ]
    ws3.row_dimensions[4].height = 36
    for ci, h in enumerate(hdrs3, start=1):
        c = ws3.cell(4, ci, h)
        c.font = font_hdr
        c.fill = fill_blue if ci <= 6 else (fill_teal if ci <= 11 else fill_amber)
        c.alignment = al_c
        c.border = bdr
    for idx, k_num in enumerate(range(1, 21), start=5):
        b0 = agg_base[("FUSER", k_num)]
        b1 = agg_1[("FUSER", k_num)]
        ov = []
        if b1["over_non_cellcon"] > 0:
            ov.append(f"Vượt +{b1['over_non_cellcon']} thùng ngoài Cellcon")
        if b1["over_cellcon"] > 0:
            ov.append(f"Vượt +{b1['over_cellcon']} hộp Cellcon")
        vals3 = [
            b0["k_code"], b0["std"],
            b0["ctu_boxes"], b0["agv_boxes"], b0["amm_boxes"], f"=C{idx}+D{idx}+E{idx}",
            b1["ctu_boxes"], b1["agv_boxes"], f"=G{idx}+H{idx}", b1["amm_boxes"], f"=I{idx}+J{idx}",
            f"=K{idx}-F{idx}", ", ".join(ov) if ov else "Đạt", b1["added_note"] or "Giữ nguyên cơ sở",
        ]
        ws3.row_dimensions[idx].height = 20 if not b1["added_note"] else 28
        for ci, v in enumerate(vals3, start=1):
            c = ws3.cell(idx, ci, v)
            c.border = bdr
            c.alignment = al_l if ci == 14 else al_c
            if ov and ci in (9, 11, 13):
                c.font = font_warn
                c.fill = fill_warn
            elif b1["total_boxes"] > b0["total_boxes"] and ci in (11, 12):
                c.font = font_bold
                c.fill = fill_add
            else:
                c.font = font_bold if ci in (1, 6, 9, 11) else font_data
                if idx % 2 == 0:
                    c.fill = fill_zebra
    ws3.row_dimensions[25].height = 24
    tot3 = [
        "TỔNG FUSER", "20 giá",
        "=SUM(C5:C24)", "=SUM(D5:D24)", "=SUM(E5:E24)", "=SUM(F5:F24)",
        "=SUM(G5:G24)", "=SUM(H5:H24)", "=SUM(I5:I24)", "=SUM(J5:J24)", "=SUM(K5:K24)",
        "=K25-F25", f"{len(plan['over_cap_1line_fuser'])}/20 công đoạn vượt", "",
    ]
    for ci, v in enumerate(tot3, start=1):
        c = ws3.cell(25, ci, v)
        c.font = font_bold
        c.fill = fill_total
        c.alignment = al_c
        c.border = bdr_tot
    for ci, w in enumerate([14, 10, 12, 16, 12, 12, 14, 18, 18, 14, 14, 14, 25, 44], start=1):
        ws3.column_dimensions[get_column_letter(ci)].width = w
    ws3.freeze_panes = "A5"

    # --- Sheet 4: Chi_tiet_488_Ma ---
    ws4 = wb.create_sheet("Chi_tiet_488_Ma")
    hdrs4 = [
        "Dòng Data", "Dây chuyền", "Công đoạn (K)", "Giá STD",
        "Mã linh kiện", "Tên linh kiện", "Loại thùng", "Đội xe",
        "Số lượng/máy (pcs)", "Số lượng/thùng (pcs)", "Thùng/ngày",
        "Đường đi (m)", "Đường thông (giây)", "Dự phòng 2×Takt (giây)",
        "Tổng thời gian tính ngưỡng (giây)", "Ngưỡng gọi (pcs)", "Ngưỡng / thùng",
        "Cột M (cơ sở)", "Cột AB (1 line FUSER 238 máy/ca)", "Cột AC (4 line 238 máy/ca)",
        "Tăng thêm (4 line)", "Chi tiết công thức 1 mã",
    ]
    ws4.row_dimensions[1].height = 36
    for ci, h in enumerate(hdrs4, start=1):
        c = ws4.cell(1, ci, h)
        c.font = font_hdr
        c.fill = fill_navy
        c.alignment = al_c
        c.border = bdr
    for idx, x in enumerate(rows, start=2):
        vals4 = [
            x["excel_row"], x["unit"], x["k_code"], x["std"],
            x["part_no"], x["part_name"], x["container_type"], x["mode"],
            x["usage"], x["qty_box"], round(x["boxes_day"], 3),
            x["go_m"], x["base_lt_s"], x["delay_s"],
            x["trig_lt_s"], x["rop_pcs"], x["rop_box_ratio"],
            x["boxes_on_line"], x["boxes_1line_238"], x["boxes_4line_238"],
            f"=T{idx}-R{idx}", x["formula_note"],
        ]
        ws4.row_dimensions[idx].height = 19
        has_d4 = x["delta_4line"] > 0
        for ci, v in enumerate(vals4, start=1):
            c = ws4.cell(idx, ci, v)
            c.border = bdr
            if has_d4 and ci in (20, 21):
                c.font = font_bold
                c.fill = fill_add
            elif x["boxes_on_line"] > 1 and ci == 18:
                c.font = font_bold
                c.fill = fill_total
            else:
                c.font = font_bold if ci in (18, 19, 20) else font_data
                if idx % 2 == 0:
                    c.fill = fill_zebra
            c.alignment = al_l if ci in (2, 5, 6, 7, 22) else (al_r if ci in (9, 10, 11, 12, 13, 14, 15, 16, 17) else al_c)
    for ci, w in enumerate([10, 16, 14, 9, 15, 32, 15, 8, 14, 14, 12, 12, 14, 16, 18, 14, 12, 13, 20, 20, 15, 32], start=1):
        ws4.column_dimensions[get_column_letter(ci)].width = w
    ws4.freeze_panes = "A2"
    ws4.auto_filter.ref = f"A1:V{len(rows) + 1}"

    dst_xlsx.parent.mkdir(parents=True, exist_ok=True)
    wb.save(dst_xlsx)


def main() -> None:
    if "--skip-solve" in sys.argv and PLAN_JSON.exists():
        plan = json.loads(PLAN_JSON.read_text(encoding="utf-8"))
        for row_obj in plan.get("rows_488", []):
            if "formula_note" in row_obj:
                row_obj["formula_note"] = str(row_obj["formula_note"]).replace("(30m/ph)", "(30 m/phút)")
        for sol_key in ("sol_1line_fuser", "sol_4line_pab"):
            if sol_key in plan and isinstance(plan[sol_key], dict) and "label" in plan[sol_key]:
                plan[sol_key]["label"] = str(plan[sol_key]["label"]).replace(" th/", " thùng/")
        PLAN_JSON.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Loaded and refreshed existing layout plan JSON: {PLAN_JSON}")
    else:
        plan = compute_and_save_plan(pp.EXCEL_SRC, PLAN_JSON, max_rounds=10)
    build_per_k_summary_workbook(pp.LINE_BOXES_BY_K_XLSX, plan)
    bs = plan["baseline_summary"]
    print(f"Exported 4-sheet per-K workbook  : {pp.LINE_BOXES_BY_K_XLSX} ({pp.LINE_BOXES_BY_K_XLSX.stat().st_size:,} B)")
    print(f"Baseline: {bs['total_skus']} SKUs -> {bs['total_boxes']} boxes ({bs['one_box_skus']} x 1-box, {bs['multi_box_skus']} x multi-box)")
    for u, s in bs["by_line"].items():
        print(f"  {u:15s}: Oricon={s['ctu_boxes']:2d} | Ngoài Oricon={s['agv_boxes']:2d} | Oricon + Ngoài Oricon={s['non_cellcon_boxes']:3d} | Cellcon={s['amm_boxes']:2d} | Tổng={s['total_boxes']:3d}")
    print(f"1 line FUSER 238 máy/ca: converged={plan['sol_1line_fuser']['converged']}, +{plan['sol_1line_fuser']['extra_boxes_total']} thùng ({plan['sol_1line_fuser']['extra_sku_count']} mã), over_cap={len(plan['over_cap_1line_fuser'])}")
    print(f"4 line Phương án B 238 máy/ca: converged={plan['sol_4line_pab']['converged']}, +{plan['sol_4line_pab']['extra_boxes_total']} thùng ({plan['sol_4line_pab']['extra_sku_count']} mã), over_cap={len(plan['over_cap_4line'])}")


if __name__ == "__main__":
    main()
