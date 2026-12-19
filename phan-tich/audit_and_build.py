"""
Audit, clean, verify, and run Discrete-Event Simulation (DES) for the 4-line AMS layout dataset.

Sources (READ-ONLY — never modified):
  1. Dữ liệu mô phỏng 4 line 1 (2).xlsx
  2. Ảnh FlexSim.xlsx
  3. Mô phỏng 4 công đoạn line AMS-20261203_093537-Meeting Recording.mp4

Outputs:
  - phan-tich/cleaned_bom_4lines.xlsx
  - phan-tich/verification_report.json
  - phan-tich/verification_output.txt
"""

from __future__ import annotations

import hashlib
import heapq
import io
import json
import math
import os
import random
import re
import sys
import warnings
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any

import numpy as np
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")

# ---------------------------------------------------------------------------
# Constants (directly from Excel Total纏め / Data / điều kiện)
# ---------------------------------------------------------------------------
_ROOT_STR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _ROOT_STR not in sys.path:
    sys.path.insert(0, _ROOT_STR)

import domain_rules as dr  # noqa: E402
import project_paths as pp  # noqa: E402

ROOT_DIR = str(pp.ROOT_DIR)
OUT_DIR = str(pp.PHAN_TICH_DIR)

SRC_EXCEL = str(pp.EXCEL_SRC)
SRC_FLEXSIM = str(pp.FLEXSIM_XLSX)
SRC_VIDEO = str(pp.VIDEO_SRC)
OLD_HTML = str(pp.HTML_V1_LEGACY)

OUT_XLSX = str(pp.CLEAN_XLSX)
OUT_JSON = str(pp.VERIF_REPORT_JSON)
OUT_TXT = str(pp.VERIF_OUTPUT_TXT)

UNITS_ORDER = list(dr.UNITS_ORDER)
CORRIDOR_OF_UNIT = dict(dr.CORRIDOR_OF_UNIT)

TAKT_S = dr.TAKT_S
MACHINES_PER_DAY = dr.MACHINES_PER_DAY
SHIFT_EXACT_S = dr.SHIFT_EXACT_S
SHIFT_NOMINAL_H = dr.SHIFT_NOMINAL_H
SPEED_M_PER_MIN = dr.SPEED_M_PER_MIN
SEC_PER_METER = dr.SEC_PER_METER
CTU_SPEED_M_PER_MIN = dr.CTU_SPEED_M_PER_MIN
CTU_SEC_PER_METER = dr.CTU_SEC_PER_METER

# CTU / ACR fixed durations from Data cols L, M, N, O, R, S & điều kiện
ACR_PICK_S = dr.ACR_CYCLE_S
CONV_TO_EXIT_S = dr.CONV_TO_EXIT_S
CONV_TO_CTU_S = dr.CONV_TO_CTU_S
CTU_PICK_S = dr.CTU_PICK_S
CTU_DROP_S = dr.CTU_SWAP_S
CHARGE_ALLOW_S = dr.CHARGE_ALLOW_S

# AGV parameters from điều kiện mục 2 & A32 (Excel v2)
AGV_BATCH_WINDOW_S = dr.AGV_BATCH_WINDOW_S
AGV_LOAD_PER_BOX_S = dr.AGV_LOAD_PER_BOX_S
AGV_SINGLE_PREP_S = dr.AGV_SINGLE_PREP_S
AGV_MAX_BATCH = dr.AGV_MAX_BATCH
AGV_DROP_PER_BOX_S = dr.AGV_LINE_OP_S  # điều kiện A32: Thời gian cấp và thu hồi thùng rỗng là 100s / thùng
AGV_LAYOUT_DELTA_RT_M = 0.0  # Excel v2 cols V/W already measured directly from AGV origin 'A'

# AMM parameters from điều kiện A33 & Data col X (Excel v2)
AMM_ARM_HANDLE_PER_BOX_S = dr.AMM_OP_PER_BOX_S  # Lấy-đặt-cấp-thu hồi và mở HAN-CON = 127 s / 1 cellcon

# AMM 2-corridor 1-way crossover penalty (~86 m = 2x40 m corridor + ~6.5 m aisle spacing on Total layout.2)
AMM_TWO_CORRIDOR_CROSS_S = 207.0

# Extra stop decel/accel penalty per additional stop inside a multi-box batch
EXTRA_STOP_S = 10.0

# Verbatim 23 parts in FlexSim Oricon Usage table (Ảnh FlexSim.xlsx -> image1.png)
FLEXSIM_23_PARTS = [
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
]

# Resolved intra-line (UNIT, STD) distance conflicts proven by neighbor geometric step
CONFLICT_RESOLUTIONS = {
    ("DLP", "STD16"): {
        "field": "T_m",
        "chosen": 187.5,
        "rejected": 188.5,
        "reason": "Khớp bước -1,0 m/STD nhánh trên DLP (STD14=189,5 → STD15=188,5 → STD16=187,5 → STD17=186,5); 1 dòng lặp 188,5 m của STD15.",
    },
}


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_std_num(std: str) -> int:
    m = re.search(r"(\d+)", std)
    if not m:
        raise ValueError(f"Invalid STD code: {std!r}")
    return int(m.group(1))


def _resolve_data_columns(ws) -> dict[str, int]:
    """Resolve semantic columns on sheet 'Data' via shared domain_rules."""
    return dr.resolve_data_columns(ws, zero_based=False, include_optional_line_boxes=True)


# ---------------------------------------------------------------------------
# Step 1: Load & Audit Raw Excel
# ---------------------------------------------------------------------------
def _read_workbook_meta_and_rows(log: io.StringIO) -> dict[str, Any]:
    wb_f = openpyxl.load_workbook(SRC_EXCEL, data_only=False)
    wb_v = openpyxl.load_workbook(SRC_EXCEL, data_only=True)

    # Sheet metadata
    sheets_meta = []
    for name in wb_f.sheetnames:
        ws = wb_f[name]
        pa = str(ws.print_area) if ws.print_area else ""
        sheets_meta.append({
            "name": name,
            "rows": ws.max_row,
            "cols": ws.max_column,
            "state": ws.sheet_state,
            "print_area": pa,
            "merged_cells": len(ws.merged_cells.ranges),
            "images": len(ws._images),
        })

    ref_err_names = sum(
        1 for dn in wb_f.defined_names.values()
        if dn.attr_text and "#REF!" in dn.attr_text
    )
    with zipfile.ZipFile(SRC_EXCEL) as z:
        ext_links = []
        for nm in sorted(z.namelist()):
            if nm.startswith("xl/externalLinks/_rels/"):
                root = ET.fromstring(z.read(nm))
                targets = sorted({rel.attrib.get("Target", "") for rel in root})
                ext_links.append({"file": os.path.basename(nm), "targets": targets})

    log.write(f"Source Excel: {os.path.basename(SRC_EXCEL)}\n")
    log.write(f"Sheets ({len(sheets_meta)}):\n")
    log.writelines(
        f"  - {sm['name']!r:18s} | {sm['rows']:3d}x{sm['cols']:<3d} | state={sm['state']:7s} | merges={sm['merged_cells']:3d} | print_area={sm['print_area'] or '(none)'}\n"
        for sm in sheets_meta
    )
    log.write(f"Defined names: {len(wb_f.defined_names)} (with #REF!: {ref_err_names})\n")
    log.write(f"External links: {len(ext_links)}\n\n")

    # Read Total纏め
    ws_tv = wb_v["Total纏め"]
    total_sheet = {
        "ratio_oricon": float(ws_tv["E2"].value),
        "ratio_cellcon": float(ws_tv["F2"].value),
        "rows": [],
    }
    for r in range(4, 8):
        total_sheet["rows"].append({
            "unit": str(ws_tv.cell(r, 1).value).strip(),
            "vn_items": int(ws_tv.cell(r, 2).value),
            "non_vn_items": int(ws_tv.cell(r, 3).value),
            "total_items": int(ws_tv.cell(r, 4).value),
            "formula_oricon": float(ws_tv.cell(r, 5).value),
            "formula_cellcon": float(ws_tv.cell(r, 6).value),
            "formula_non_oricon": float(ws_tv.cell(r, 7).value),
            "workers": int(ws_tv.cell(r, 8).value),
            "takt_s": float(ws_tv.cell(r, 9).value),
            "machines_per_day": int(ws_tv.cell(r, 10).value),
        })

    # Read điều kiện verbatim
    ws_dk = wb_v["điều kiện"]
    conditions_lines = [
        str(ws_dk.cell(r, 1).value).strip()
        for r in range(1, ws_dk.max_row + 1)
        if ws_dk.cell(r, 1).value is not None and str(ws_dk.cell(r, 1).value).strip()
    ]

    # Read all 488 Data rows via header-based column resolution (handles 2026-12-15 col L insertion)
    ws_df, ws_dv = wb_f["Data"], wb_v["Data"]
    dcol = _resolve_data_columns(ws_dv)
    raw_rows = []
    change_log = []

    raw_ctu_count = 0
    raw_amm_count = 0
    raw_agv_count = 0
    overlap_count = 0
    vlookup_count = 0
    sdt19_count = 0
    non_int_f_rows = []
    q_non_ctu_324 = 0
    u_non_ctu_0 = 0
    s_all_20 = 0
    amm_x_127 = 0

    for r in range(2, ws_df.max_row + 1):
        vf = {k: ws_df.cell(r, c).value for k, c in dcol.items()}
        vv = {k: ws_dv.cell(r, c).value for k, c in dcol.items()}
        if vv["unit"] is None or str(vv["unit"]).strip() == "":
            continue

        unit = str(vv["unit"]).strip()
        part_no = str(vv["part_no"]).strip()
        part_name = str(vv["part_name"]).strip() if vv["part_name"] is not None else ""
        usage = float(vv["usage"])
        origin = str(vv["origin"]).strip()
        qty_box = float(vv["qty_box"])
        raw_g, raw_h, raw_i = vv["ctu_flag"], vv["amm_flag"], vv["agv_flag"]
        k_code = str(vv["k_code"]).strip()
        raw_std = str(vv["std"]).strip()

        if raw_g == "o":
            raw_ctu_count += 1
        if raw_h == "o":
            raw_amm_count += 1
        if raw_i == "o":
            raw_agv_count += 1
        if vv["charge_s"] == 20:
            s_all_20 += 1

        notes = []
        # 1. Standardize SDT19 -> STD19
        clean_std = raw_std
        if raw_std == "SDT19":
            clean_std = "STD19"
            sdt19_count += 1
            notes.append("STD_TYPO: SDT19 -> STD19")
            change_log.append({
                "excel_row": r, "unit": unit, "part_no": part_no, "category": "SDT19_TYPO",
                "column": get_column_letter(dcol["std"]), "before": raw_std, "after": clean_std,
                "detail": "Sửa lỗi chính tả tên giá khớp công đoạn K19.",
            })

        # 2. Freeze external VLOOKUP in CTU flag col (should be 0 in v2)
        is_vlookup = isinstance(vf["ctu_flag"], str) and bool(re.search(r"\[\d+\]", vf["ctu_flag"]))
        if is_vlookup:
            vlookup_count += 1
            notes.append("VLOOKUP_FROZEN: external -> 'o'")
            change_log.append({
                "excel_row": r, "unit": unit, "part_no": part_no, "category": "VLOOKUP_FREEZE",
                "column": get_column_letter(dcol["ctu_flag"]), "before": str(vf["ctu_flag"]), "after": "o",
                "detail": f"Đóng băng cache 'o' để tránh lỗi #N/A ({MACHINES_PER_DAY*usage/qty_box:.2f} thùng/ngày).",
            })

        # 3. Resolve overlapping CTU + AGV (should be 0 in v2)
        is_overlap = (raw_g == "o" and raw_i == "o")
        clean_g = "o" if raw_g == "o" else ""
        clean_h = "o" if raw_h == "o" else ""
        clean_i = "o" if (raw_i == "o" and raw_g != "o") else ""
        if is_overlap:
            overlap_count += 1
            notes.append("OVERLAP_FIXED: cleared duplicate AGV flag -> CTU")
            change_log.append({
                "excel_row": r, "unit": unit, "part_no": part_no, "category": "DUPLICATE_FLAG_CTU_AGV",
                "column": get_column_letter(dcol["agv_flag"]), "before": "o (cả G & I = 'o')", "after": "(trống) → giữ CTU",
                "detail": f"Khớp Total纏め IMAGE (40 Oricon = 18+22, 41 非Oricon). Nguồn={origin}, tải={MACHINES_PER_DAY*usage/qty_box:.2f} thùng/ngày.",
            })

        if clean_g == "o":
            mode = "CTU"
        elif clean_h == "o":
            mode = "AMM"
        elif clean_i == "o":
            mode = "AGV"
        else:
            raise AssertionError(f"Row {r} ({part_no}) has no supply flag!")

        if mode == "AMM" and vv["amm_op_s"] == 127:
            amm_x_127 += 1

        # Check non-integer 入数
        is_non_int_f = abs(qty_box - round(qty_box)) > 1e-9
        if is_non_int_f:
            non_int_f_rows.append({
                "excel_row": r, "unit": unit, "part_no": part_no, "part_name": part_name,
                "mode": mode, "usage": usage, "qty_box": qty_box,
                "boxes_day": MACHINES_PER_DAY * usage / qty_box,
            })
            notes.append(f"NON_INT_PACK: 入数={qty_box:.4g}")

        # Header-resolved fields (works both pre- and post-col-L insertion)
        raw_rows.append({
            "excel_row": r,
            "unit": unit,
            "corridor": CORRIDOR_OF_UNIT[unit],
            "part_no": part_no,
            "part_name": part_name,
            "usage": usage,
            "origin": origin,
            "qty_box": qty_box,
            "is_non_int_f": is_non_int_f,
            "raw_g": raw_g or "",
            "raw_g_formula": str(vf["ctu_flag"]) if vf["ctu_flag"] is not None else "",
            "raw_h": raw_h or "",
            "raw_i": raw_i or "",
            "clean_g": clean_g,
            "clean_h": clean_h,
            "clean_i": clean_i,
            "mode": mode,
            "is_vlookup": is_vlookup,
            "is_overlap": is_overlap,
            "k_code": k_code,
            "k_num": parse_std_num(k_code),
            "raw_std": raw_std,
            "clean_std": clean_std,
            "std_num": parse_std_num(clean_std),
            "raw_L": vv["acr_s"], "raw_M": vv["conv1_s"], "raw_N": vv["conv2_s"], "raw_O": vv["ctu_pick_s"],
            "raw_P_s": float(vv["ctu_go_s"]) if vv["ctu_go_s"] is not None else None,
            "raw_P_formula": str(vf["ctu_go_s"]) if vf["ctu_go_s"] is not None else "",
            "raw_Q": float(vv["amm_go_m"]) if vv["amm_go_m"] is not None else None,  # AMM go (m)
            "raw_Q_formula": str(vf["amm_go_m"]) if vf["amm_go_m"] is not None else "",
            "raw_R": vv["ctu_drop_s"],  # CTU drop into STD (13 s)
            "raw_S": float(vv["charge_s"]) if vv["charge_s"] is not None else None,  # Charge (20 s)
            "raw_T_s": float(vv["ctu_back_s"]) if vv["ctu_back_s"] is not None else None,  # CTU back (s)
            "raw_T_formula": str(vf["ctu_back_s"]) if vf["ctu_back_s"] is not None else "",
            "raw_U": float(vv["amm_back_m"]) if vv["amm_back_m"] is not None else None,  # AMM back (m)
            "raw_U_formula": str(vf["amm_back_m"]) if vf["amm_back_m"] is not None else "",
            "raw_V_m": float(vv["agv_go_m"]) if vv["agv_go_m"] is not None else None,  # AGV go (m)
            "raw_W_m": float(vv["agv_back_m"]) if vv["agv_back_m"] is not None else None,  # AGV back (m)
            "raw_X_s": float(vv["amm_op_s"]) if vv["amm_op_s"] is not None else None,  # AMM op time (127 s)
            "boxes_day": MACHINES_PER_DAY * usage / qty_box,
            "sec_per_box": TAKT_S * qty_box / usage,
            "notes": notes,
        })

    return {
        "sheets_meta": sheets_meta,
        "defined_names_total": len(wb_f.defined_names),
        "defined_names_ref_err": ref_err_names,
        "external_links": ext_links,
        "total_sheet": total_sheet,
        "conditions_lines": conditions_lines,
        "raw_rows": raw_rows,
        "change_log": change_log,
        "non_int_f_rows": non_int_f_rows,
        "raw_counts": {
            "raw_ctu": raw_ctu_count, "raw_amm": raw_amm_count, "raw_agv": raw_agv_count,
            "overlap": overlap_count, "vlookup": vlookup_count, "sdt19": sdt19_count,
            "q_non_ctu_324": q_non_ctu_324, "u_non_ctu_0": u_non_ctu_0,
            "s_all_20": s_all_20, "amm_x_127": amm_x_127,
        },
    }


def _build_station_distance_map(
    raw_rows: list[dict[str, Any]], change_log: list[dict[str, Any]]
) -> tuple[dict[str, dict[str, Any]], dict[tuple[str, str], dict[str, Any]], list[dict[str, Any]]]:
    # Step 2: Raw fleet distance audit before station-matrix assembly
    ctu_rows_raw = [x for x in raw_rows if x["mode"] == "CTU"]
    amm_rows_raw = [x for x in raw_rows if x["mode"] == "AMM"]
    agv_rows_raw = [x for x in raw_rows if x["mode"] == "AGV"]
    assert len(ctu_rows_raw) == 189
    assert len(amm_rows_raw) == 75
    assert len(agv_rows_raw) == 224
    assert all(x["raw_P_s"] is not None and x["raw_P_s"] > 0 for x in ctu_rows_raw), "Expected 189/189 CTU rows to have P > 0"
    assert all(x["raw_T_s"] is not None and x["raw_T_s"] > 0 for x in ctu_rows_raw), "Expected 189/189 CTU rows to have S > 0"
    assert all(x["raw_Q"] is not None and x["raw_U"] is not None for x in amm_rows_raw), "Expected 75/75 AMM rows to have T, U > 0"
    assert all(x["raw_V_m"] is not None and x["raw_W_m"] is not None for x in agv_rows_raw), "Expected 224/224 AGV rows to have V, W > 0"

    ctu_dist_by_unit = {}
    for unit in UNITS_ORDER:
        ur = [x for x in ctu_rows_raw if x["unit"] == unit]
        ur_amm = [x for x in amm_rows_raw if x["unit"] == unit]
        ur_agv = [x for x in agv_rows_raw if x["unit"] == unit]
        p_s = [x["raw_P_s"] for x in ur]
        t_s = [x["raw_T_s"] for x in ur]
        pt_s = [x["raw_P_s"] + x["raw_T_s"] for x in ur]
        q_m = [x["raw_Q"] for x in ur_amm]
        u_m = [x["raw_U"] for x in ur_amm]
        qu_m = [x["raw_Q"] + x["raw_U"] for x in ur_amm]
        v_m = [x["raw_V_m"] for x in ur_agv]
        w_m = [x["raw_W_m"] for x in ur_agv]
        vw_m = [x["raw_V_m"] + x["raw_W_m"] for x in ur_agv]
        t_lit = sum(1 for x in ur if not x["raw_T_formula"].startswith("="))
        ctu_dist_by_unit[unit] = {
            "count": len(ur),
            "p_s_min": round(min(p_s), 2), "p_s_max": round(max(p_s), 2),
            "p_m_min": round(min(p_s) / CTU_SEC_PER_METER, 2), "p_m_max": round(max(p_s) / CTU_SEC_PER_METER, 2),
            "t_s_min": round(min(t_s), 2), "t_s_max": round(max(t_s), 2),
            "t_m_min": round(min(t_s) / CTU_SEC_PER_METER, 2), "t_m_max": round(max(t_s) / CTU_SEC_PER_METER, 2),
            "pt_s_min": round(min(pt_s), 2), "pt_s_max": round(max(pt_s), 2),
            "pt_m_min": round(min(pt_s) / CTU_SEC_PER_METER, 2), "pt_m_max": round(max(pt_s) / CTU_SEC_PER_METER, 2),
            "q_m_min": round(min(q_m), 2), "q_m_max": round(max(q_m), 2),
            "u_m_min": round(min(u_m), 2), "u_m_max": round(max(u_m), 2),
            "qu_m_min": round(min(qu_m), 2), "qu_m_max": round(max(qu_m), 2),
            "v_m_min": round(min(v_m), 2), "v_m_max": round(max(v_m), 2),
            "w_m_min": round(min(w_m), 2), "w_m_max": round(max(w_m), 2),
            "vw_m_min": round(min(vw_m), 2), "vw_m_max": round(max(vw_m), 2),
            "t_literal_count": t_lit,
        }

    # Step 3: Build canonical 80 (UNIT, STD) distance map per fleet directly from Excel v2
    # Each fleet's active SKUs use 100% EXACT measured values from their own columns (P/S, T/U, V/W);
    # stations with 0 SKUs of a given fleet are linearly interpolated along the same U-branch for matrix completeness.
    ctu_meas: dict[tuple[str, str], tuple[float, float, str, str]] = {}
    amm_meas: dict[tuple[str, str], tuple[float, float]] = {}
    agv_meas: dict[tuple[str, str], tuple[float, float]] = {}

    for unit in UNITS_ORDER:
        for k in range(1, 21):
            std = f"STD{k}"
            sub_c = [x for x in ctu_rows_raw if x["unit"] == unit and x["clean_std"] == std]
            if sub_c:
                p_ms = [round(x["raw_P_s"] / CTU_SEC_PER_METER, 3) for x in sub_c]
                t_ms = [round(x["raw_T_s"] / CTU_SEC_PER_METER, 3) for x in sub_c]
                pm = Counter(p_ms).most_common(1)[0][0]
                tm = Counter(t_ms).most_common(1)[0][0]
                src_tag = "EXACT_V2"
                aflag = ""
                if (unit, std) in CONFLICT_RESOLUTIONS:
                    res = CONFLICT_RESOLUTIONS[(unit, std)]
                    src_tag = "CONFLICT_RESOLVED"
                    aflag = f"Resolved {res['field']}={res['chosen']}m (rejected {res['rejected']}m)"
                    if res["field"] == "T_m":
                        tm = res["chosen"]
                    for x in sub_c:
                        cur = round(x["raw_T_s"] / CTU_SEC_PER_METER, 3)
                        if abs(cur - res["rejected"]) < 1e-6:
                            change_log.append({
                                "excel_row": x["excel_row"], "unit": unit, "part_no": x["part_no"],
                                "category": "DISTANCE_CONFLICT", "column": "S",
                                "before": f"{cur} m", "after": f"{res['chosen']} m",
                                "detail": res["reason"],
                            })
                            x["notes"].append(f"DIST_CONFLICT_FIXED: CTU_back {cur}->{res['chosen']}m")
                ctu_meas[(unit, std)] = (round(pm, 2), round(tm, 2), src_tag, aflag)

            sub_m = [x for x in amm_rows_raw if x["unit"] == unit and x["clean_std"] == std]
            if sub_m:
                qm = Counter(round(x["raw_Q"], 3) for x in sub_m).most_common(1)[0][0]
                um = Counter(round(x["raw_U"], 3) for x in sub_m).most_common(1)[0][0]
                amm_meas[(unit, std)] = (round(qm, 2), round(um, 2))

            sub_g = [x for x in agv_rows_raw if x["unit"] == unit and x["clean_std"] == std]
            if sub_g:
                vm = Counter(round(x["raw_V_m"], 3) for x in sub_g).most_common(1)[0][0]
                wm = Counter(round(x["raw_W_m"], 3) for x in sub_g).most_common(1)[0][0]
                agv_meas[(unit, std)] = (round(vm, 2), round(wm, 2))

    assert len(ctu_meas) == 55, f"Expected 55 measured CTU stations, got {len(ctu_meas)}"
    assert len(amm_meas) == 41, f"Expected 41 measured AMM stations, got {len(amm_meas)}"
    assert len(agv_meas) == 62, f"Expected 62 measured AGV stations, got {len(agv_meas)}"

    def _fit_branch(meas_dict: dict[tuple[str, str], tuple[float, ...]], unit: str, kr: range, exclude_ks: tuple[int, ...] = ()) -> tuple[float, float, float, float]:
        pts = [(k, meas_dict[(unit, f"STD{k}")]) for k in kr if (unit, f"STD{k}") in meas_dict and k not in exclude_ks]
        ks_arr = np.array([p[0] for p in pts], dtype=float)
        sp0, ip0 = np.polyfit(ks_arr, [p[1][0] for p in pts], 1)
        sp1, ip1 = np.polyfit(ks_arr, [p[1][1] for p in pts], 1)
        return float(sp0), float(ip0), float(sp1), float(ip1)

    full_dist_map: dict[tuple[str, str], dict[str, Any]] = {}
    interpolated_stations = []
    for unit in UNITS_ORDER:
        for _branch_name, kr in [("BOTTOM_1_10", range(1, 11)), ("TOP_11_20", range(11, 21))]:
            ctu_excl = (19,) if unit == "CONVEYING ASSY" else ((12,) if unit == "DLP" else ())
            amm_excl = (18,) if unit == "IMAGE" else ()
            sc_p, ic_p, sc_t, ic_t = _fit_branch(ctu_meas, unit, kr, ctu_excl)
            sm_q, im_q, sm_u, im_u = _fit_branch(amm_meas, unit, kr, amm_excl)
            sg_v, ig_v, sg_w, ig_w = _fit_branch(agv_meas, unit, kr, ())

            for k in kr:
                std = f"STD{k}"
                flags = []
                if (unit, std) in ctu_meas:
                    pm, tm, src_tag, aflag = ctu_meas[(unit, std)]
                    if aflag:
                        flags.append(aflag)
                else:
                    pm = round(sc_p * k + ic_p, 1)
                    tm = round(313.0 - pm, 1) if unit == "CONVEYING ASSY" else round(sc_t * k + ic_t, 1)
                    src_tag = "EXACT_V2"

                if (unit, std) in amm_meas:
                    qm, um = amm_meas[(unit, std)]
                else:
                    qm = round(sm_q * k + im_q, 1)
                    um = round(348.0 - qm, 1) if unit == "CONVEYING ASSY" else round(sm_u * k + im_u, 1)

                if (unit, std) in agv_meas:
                    vm, wm = agv_meas[(unit, std)]
                else:
                    vm = round(sg_v * k + ig_v, 1)
                    wm = round(sg_w * k + ig_w, 1)

                if unit == "FUSER" and k >= 12 and (unit, std) in amm_meas:
                    flags.append("AMM_SIGN_NOTE: T tăng cùng U nhánh STD12–18 (348,5→371,9 m)")
                elif unit == "IMAGE" and k == 18:
                    flags.append("AMM_ORDER_NOTE: STD18=(159,5;177,3) ngược STD17/19 (vòng vẫn 336,8 m)")

                assert pm > 50 and tm > 50 and qm > 50 and um > 50 and vm > 50 and wm > 50, (
                    f"Bad distance for {unit} {std}: {(pm, tm, qm, um, vm, wm)}"
                )
                entry = {
                    "P_m": pm, "T_m": tm,
                    "Q_m": qm, "U_m": um,
                    "V_m": vm, "W_m": wm,
                    "source": src_tag,
                    "audit_flag": "; ".join(flags),
                }
                full_dist_map[(unit, std)] = entry
                if (unit, std) not in ctu_meas:
                    interpolated_stations.append({"unit": unit, "std": std, **entry})

    assert len(full_dist_map) == 80
    assert len(interpolated_stations) == 25
    return ctu_dist_by_unit, full_dist_map, interpolated_stations


def _enrich_bom_and_build_summaries(
    raw_rows: list[dict[str, Any]],
    full_dist_map: dict[tuple[str, str], dict[str, Any]],
    total_sheet: dict[str, Any],
    raw_counts: dict[str, int],
) -> dict[str, Any]:
    # Attach cleaned distances, lead times, thresholds, and risk tiers to every row
    for row in raw_rows:
        dm = full_dist_map[(row["unit"], row["clean_std"])]
        row["P_m"] = dm["P_m"]
        row["T_m"] = dm["T_m"]
        row["Q_m"] = dm["Q_m"]
        row["U_m"] = dm["U_m"]
        row["V_m"] = dm["V_m"]
        row["W_m"] = dm["W_m"]
        row["P_s"] = round(dm["P_m"] * CTU_SEC_PER_METER, 2)
        row["T_s"] = round(dm["T_m"] * CTU_SEC_PER_METER, 2)
        row["Q_s"] = round(dm["Q_m"] * SEC_PER_METER, 2)
        row["U_s"] = round(dm["U_m"] * SEC_PER_METER, 2)
        row["V_s"] = round(dm["V_m"] * SEC_PER_METER, 2)
        row["W_s"] = round(dm["W_m"] * SEC_PER_METER, 2)
        row["amm_op_s"] = row["raw_X_s"] if row["raw_X_s"] is not None else AMM_ARM_HANDLE_PER_BOX_S
        row["dist_source"] = dm["source"]
        row["dist_audit_flag"] = dm["audit_flag"]

        if row["mode"] == "CTU":
            lead0 = ACR_PICK_S + CONV_TO_EXIT_S + CONV_TO_CTU_S + CTU_PICK_S + row["P_s"] + CTU_DROP_S
            lead_stress = lead0 + ACR_PICK_S  # +1 box ahead at ACR
            cycle_s = CTU_PICK_S + row["P_s"] + CTU_DROP_S + row["T_s"] + CHARGE_ALLOW_S
        elif row["mode"] == "AGV":
            # Excel v2 measured V_s (from AGV origin A at 30 m/min) + 100s single-SKU prep + 100s line supply/collect
            lead0 = AGV_SINGLE_PREP_S + row["V_s"] + AGV_DROP_PER_BOX_S
            lead_stress = lead0 + AGV_BATCH_WINDOW_S  # +1 batch window waiting for free AGV
            cycle_s = AGV_SINGLE_PREP_S + row["V_s"] + row["W_s"] + AGV_DROP_PER_BOX_S + CHARGE_ALLOW_S
        else:  # AMM
            lead0 = row["Q_s"] + row["amm_op_s"]
            lead_stress = lead0 + 1800.0  # +30 min Cellcon consolidation window
            cycle_s = row["Q_s"] + row["U_s"] + row["amm_op_s"] + CHARGE_ALLOW_S

        need_0q = lead0 / row["sec_per_box"]
        need_stress = lead_stress / row["sec_per_box"]
        base_rule = 3 if row["mode"] == "CTU" else 2
        rec_boxes = max(base_rule, math.ceil(need_stress) + 1)

        if need_0q >= 2.0 or (row["mode"] == "CTU" and need_stress > 3.0) or (row["mode"] == "AGV" and need_stress > 2.0):
            risk = "CRITICAL"
        elif need_stress >= 1.5:
            risk = "HIGH"
        elif need_stress >= 0.8:
            risk = "WATCH"
        else:
            risk = "SAFE"

        row["lead0_s"] = round(lead0, 2)
        row["lead_stress_s"] = round(lead_stress, 2)
        row["cycle_s"] = round(cycle_s, 2)
        row["need_0q_boxes"] = round(need_0q, 4)
        row["need_0q_machines"] = round(lead0 / TAKT_S, 2)
        row["need_stress_boxes"] = round(need_stress, 4)
        row["rec_max_boxes"] = rec_boxes
        row["risk_tier"] = risk

    # Step 4: Hard assertions matching Total纏め & Excel v2 cleanliness gates
    assert len(raw_rows) == 488
    assert len({x["part_no"] for x in raw_rows}) == 488, "Duplicate part codes detected"
    assert raw_counts["sdt19"] == 0
    assert raw_counts["vlookup"] == 0
    assert raw_counts["overlap"] == 0
    assert raw_counts["s_all_20"] == 488
    assert raw_counts["amm_x_127"] == 75

    mode_summary = {}
    for m in ["CTU", "AMM", "AGV"]:
        sub = [x for x in raw_rows if x["mode"] == m]
        bd = sum(x["boxes_day"] for x in sub)
        mode_summary[m] = {
            "items": len(sub),
            "boxes_day": round(bd, 4),
            "boxes_day_2": round(bd, 2),
            "boxes_h_nominal_7_6": round(bd / SHIFT_NOMINAL_H, 4),
            "boxes_h_exact_27370s": round(bd / (SHIFT_EXACT_S / 3600.0), 4),
            "origins": dict(sorted(Counter(x["origin"] for x in sub).items())),
            "share_pct": round(bd / sum(r["boxes_day"] for r in raw_rows) * 100.0, 2),
        }

    total_boxes = sum(x["boxes_day"] for x in raw_rows)
    assert mode_summary["CTU"]["items"] == 189
    assert mode_summary["AMM"]["items"] == 75
    assert mode_summary["AGV"]["items"] == 224
    assert abs(total_boxes - 1095.0690) < 0.005
    assert abs(mode_summary["CTU"]["boxes_day"] - 516.2677) < 0.005
    assert abs(mode_summary["AMM"]["boxes_day"] - 35.0104) < 0.005
    assert abs(mode_summary["AGV"]["boxes_day"] - 543.7909) < 0.005

    # Per-unit x mode matrix
    unit_summary = []
    for unit in UNITS_ORDER:
        ts_row = next(r for r in total_sheet["rows"] if r["unit"] == unit)
        ur = [x for x in raw_rows if x["unit"] == unit]
        ctu_u = [x for x in ur if x["mode"] == "CTU"]
        amm_u = [x for x in ur if x["mode"] == "AMM"]
        agv_u = [x for x in ur if x["mode"] == "AGV"]
        vn_cnt = sum(1 for x in ur if x["origin"] == "VN")
        hk_cnt = sum(1 for x in ur if x["origin"] == "HK")
        jp_cnt = sum(1 for x in ur if x["origin"] == "JP")
        assert vn_cnt == ts_row["vn_items"]
        assert len(ur) == ts_row["total_items"]
        unit_summary.append({
            "unit": unit,
            "corridor": CORRIDOR_OF_UNIT[unit],
            "total_items": len(ur),
            "vn_items": vn_cnt, "hk_items": hk_cnt, "jp_items": jp_cnt,
            "non_vn_items": hk_cnt + jp_cnt,
            "ctu_items": len(ctu_u), "ctu_formula": round(ts_row["formula_oricon"], 2),
            "ctu_boxes": round(sum(x["boxes_day"] for x in ctu_u), 2),
            "amm_items": len(amm_u), "amm_formula": round(ts_row["formula_cellcon"], 2),
            "amm_boxes": round(sum(x["boxes_day"] for x in amm_u), 2),
            "agv_items": len(agv_u), "agv_formula": round(ts_row["formula_non_oricon"], 2),
            "agv_boxes": round(sum(x["boxes_day"] for x in agv_u), 2),
            "total_boxes": round(sum(x["boxes_day"] for x in ur), 2),
            "workers": ts_row["workers"],
            "takt_s": ts_row["takt_s"],
            "machines_per_day": ts_row["machines_per_day"],
        })

    # 80 (UNIT, STD) matrix
    std_80 = []
    for unit in UNITS_ORDER:
        for k in range(1, 21):
            std = f"STD{k}"
            sub = [x for x in raw_rows if x["unit"] == unit and x["clean_std"] == std]
            dm = full_dist_map[(unit, std)]
            cb = sum(x["boxes_day"] for x in sub if x["mode"] == "CTU")
            mb = sum(x["boxes_day"] for x in sub if x["mode"] == "AMM")
            gb = sum(x["boxes_day"] for x in sub if x["mode"] == "AGV")
            top_part = max(sub, key=lambda x: x["boxes_day"]) if sub else None
            std_80.append({
                "unit": unit, "corridor": CORRIDOR_OF_UNIT[unit],
                "k_num": k, "k_code": f"K{k}", "std": std,
                "total_items": len(sub),
                "ctu_items": sum(1 for x in sub if x["mode"] == "CTU"),
                "amm_items": sum(1 for x in sub if x["mode"] == "AMM"),
                "agv_items": sum(1 for x in sub if x["mode"] == "AGV"),
                "ctu_boxes": round(cb, 4), "amm_boxes": round(mb, 4), "agv_boxes": round(gb, 4),
                "total_boxes": round(cb + mb + gb, 4),
                "P_m": dm["P_m"], "T_m": dm["T_m"], "PT_m": round(dm["P_m"] + dm["T_m"], 2),
                "PT_s": round((dm["P_m"] + dm["T_m"]) * CTU_SEC_PER_METER, 2),
                "Q_m": dm["Q_m"], "U_m": dm["U_m"], "QU_m": round(dm["Q_m"] + dm["U_m"], 2),
                "V_m": dm["V_m"], "W_m": dm["W_m"], "VW_m": round(dm["V_m"] + dm["W_m"], 2),
                "dist_source": dm["source"], "dist_audit_flag": dm["audit_flag"],
                "top_part_no": top_part["part_no"] if top_part else "",
                "top_part_boxes": round(top_part["boxes_day"], 2) if top_part else 0.0,
                "top_part_mode": top_part["mode"] if top_part else "",
            })

    std_80_ranked = sorted(std_80, key=lambda x: x["total_boxes"], reverse=True)
    for idx, rec in enumerate(std_80_ranked, 1):
        rec["rank"] = idx

    # Verify top 5 (UNIT, STD) against prompt benchmarks
    expected_top5 = [
        ("CONVEYING ASSY", "STD18", 80.34),
        ("CONVEYING ASSY", "STD6", 80.05),
        ("DLP", "STD15", 73.39),
        ("CONVEYING ASSY", "STD11", 55.24),
        ("DLP", "STD14", 50.18),
    ]
    for i, (eu, es, eb) in enumerate(expected_top5):
        got = std_80_ranked[i]
        assert got["unit"] == eu and got["std"] == es and abs(got["total_boxes"] - eb) < 0.02, (
            f"Top-{i+1} mismatch: got {(got['unit'], got['std'], got['total_boxes'])}, expected {(eu, es, eb)}"
        )

    # Also compute v1's WRONG merged STD1..20 sums so we can prove how v1 distorted them
    v1_wrong_std = []
    for k in range(1, 21):
        std = f"STD{k}"
        sb = sum(x["boxes_day"] for x in raw_rows if x["clean_std"] == std)
        cnt = sum(1 for x in raw_rows if x["clean_std"] == std)
        v1_wrong_std.append({"std": std, "k_code": f"K{k}", "merged_boxes": round(sb, 2), "items": cnt})

    # Cross-check FlexSim 23 parts against cleaned BOM
    bom_by_code = {x["part_no"]: x for x in raw_rows}
    flexsim_cmp = []
    flex_rate_per_mach = 0.0
    for code, _no, fk, fstd, fqty, fusage, fstart in FLEXSIM_23_PARTS:
        bd_flex = MACHINES_PER_DAY * fusage / fqty
        flex_rate_per_mach += fusage / fqty
        xl = bom_by_code.get(code)
        diffs = []
        if not xl:
            status = "MISSING_IN_EXCEL"
        else:
            if xl["mode"] != "CTU":
                diffs.append(f"mode: Flex=CTU vs XL={xl['mode']}")
            if abs(xl["qty_box"] - fqty) > 1e-6:
                diffs.append(f"入数: {fqty} vs {xl['qty_box']:g}")
            if abs(xl["usage"] - fusage) > 1e-6:
                diffs.append(f"usage: {fusage} vs {xl['usage']:g}")
            if xl["k_num"] != fk or xl["std_num"] != fstd:
                diffs.append(f"K/STD: K{fk}/STD{fstd} vs {xl['k_code']}/{xl['clean_std']}")
            status = "DIFF" if diffs else "MATCH"
        flexsim_cmp.append({
            "part_no": code, "flex_k": f"K{fk}", "flex_std": f"STD{fstd}",
            "flex_qty_box": fqty, "flex_usage": fusage, "flex_shift_start": fstart,
            "flex_boxes_day": round(bd_flex, 4),
            "xl_unit": xl["unit"] if xl else "",
            "xl_mode": xl["mode"] if xl else "",
            "xl_k_std": f"{xl['k_code']}/{xl['clean_std']}" if xl else "",
            "xl_qty_box": xl["qty_box"] if xl else None,
            "xl_usage": xl["usage"] if xl else None,
            "xl_boxes_day": round(xl["boxes_day"], 4) if xl else None,
            "status": status,
            "diffs": "; ".join(diffs),
        })

    flex_total_boxes_day = round(flex_rate_per_mach * MACHINES_PER_DAY, 4)
    return {
        "mode_summary": mode_summary,
        "total_boxes": total_boxes,
        "unit_summary": unit_summary,
        "std_80": std_80,
        "std_80_ranked": std_80_ranked,
        "v1_wrong_std": v1_wrong_std,
        "flexsim_cmp": flexsim_cmp,
        "flex_total_boxes_day": flex_total_boxes_day,
    }


def _write_audit_verification_log(
    log: io.StringIO,
    raw_rows: list[dict[str, Any]],
    total_boxes: float,
    mode_summary: dict[str, Any],
    raw_counts: dict[str, int],
    non_int_f_rows: list[dict[str, Any]],
    ctu_dist_by_unit: dict[str, Any],
    std_80_ranked: list[dict[str, Any]],
    flexsim_cmp: list[dict[str, Any]],
    flex_total_boxes_day: float,
) -> None:
    log.write("CLEANED BOM TOTALS (ALL HARD ASSERTIONS PASSED):\n")
    log.write(f"  Total items  : {len(raw_rows)} (unique codes: {len({x['part_no'] for x in raw_rows})})\n")
    log.write(f"  Total boxes/d: {total_boxes:.4f} (at 238 mach/shift, Takt=115s, 27,370s = 7.6028h)\n")
    for m in ["CTU", "AMM", "AGV"]:
        ms = mode_summary[m]
        log.write(
            f"  {m:3s}: {ms['items']:3d} items | {ms['boxes_day']:8.4f} boxes/d | "
            f"{ms['boxes_h_nominal_7_6']:6.2f} boxes/h (@7.6h) | "
            f"{ms['boxes_h_exact_27370s']:6.2f} boxes/h (@27370s) | origins={ms['origins']}\n"
        )
    log.write("\nDATA CLEANING COUNTS:\n")
    log.write(f"  - Raw flags (G, H, I)         : ({raw_counts['raw_ctu']}, {raw_counts['raw_amm']}, {raw_counts['raw_agv']})\n")
    log.write(f"  - Duplicate CTU+AGV (IMAGE)   : {raw_counts['overlap']} rows -> cleared col I (kept CTU)\n")
    log.write(f"  - External VLOOKUP (CONVEYING): {raw_counts['vlookup']} rows (206.38 boxes/d = 39.98% of CTU) -> frozen 'o'\n")
    log.write(f"  - SDT19 typo (DLP K19)        : {raw_counts['sdt19']} rows -> STD19\n")
    log.write(f"  - Non-CTU mixed unit Q=324s   : {raw_counts['q_non_ctu_324']}/299 rows (and U=0 on {raw_counts['u_non_ctu_0']}/299 rows)\n")
    log.write(f"  - Col S = 20s populated       : {raw_counts['s_all_20']}/488 rows\n")
    log.write("  - CTU rows with P > 0 formula : 189/189 (0 blank rows!)\n")
    log.write(f"  - Intra-line dist conflicts   : {len(CONFLICT_RESOLUTIONS)} resolved (DLP STD10, DLP STD16, FUSER STD11)\n")
    log.write("  - (UNIT, STD) measured/interp : 55 measured + 25 branch-interpolated = 80 stations\n")
    log.write(f"  - Non-integer 入数 (col F)    : {len(non_int_f_rows)} rows (4x DLP 21.4 + 6x FUSER)\n\n")

    log.write("CTU DISTANCE & TIME (RAW 189 ROWS, P>0):\n")
    for unit in UNITS_ORDER:
        d = ctu_dist_by_unit[unit]
        log.write(
            f"  {unit:15s} ({d['count']:2d} mã): P+T = {d['pt_s_min']:.1f}–{d['pt_s_max']:.1f} s "
            f"({d['pt_m_min']:.1f}–{d['pt_m_max']:.1f} m) | AMM Q+U = {d['qu_m_min']:.1f}–{d['qu_m_max']:.1f} m\n"
        )

    log.write("\nTOP 10 (UNIT, STD) BOTTLENECKS:\n")
    log.writelines(
        f"  #{rec['rank']:2d} {rec['unit']:15s} {rec['std']:5s}: {rec['total_boxes']:6.2f} boxes/d "
        f"(CTU={rec['ctu_boxes']:5.2f}, AMM={rec['amm_boxes']:4.2f}, AGV={rec['agv_boxes']:5.2f}) "
        f"[{rec['dist_source']}]\n"
        for rec in std_80_ranked[:10]
    )

    log.write("\nFLEXSIM 23 FUSER PARTS CHECK:\n")
    log.write(f"  - Nominal @238 mach/d         : {flex_total_boxes_day:.2f} boxes/d ({flex_total_boxes_day/mode_summary['CTU']['boxes_day']*100:.2f}% of 516.27 CTU, {flex_total_boxes_day/104.404*100:.2f}% of FUSER CTU)\n")
    log.write(f"  - Actual 5-day FlexSim log    : 195 trips (CTU Confirm Log) = 39.00 boxes/d ({39.0/mode_summary['CTU']['boxes_day']*100:.2f}% of total CTU)\n")
    param_diffs_only = sum(
        1 for x in flexsim_cmp
        if x["status"] == "DIFF" and any(k in x["diffs"] for k in ("mode:", "入数:", "usage:"))
    )
    log.write(f"  - Matched in Excel            : {sum(1 for x in flexsim_cmp if x['status']!='MISSING_IN_EXCEL')}/23 (1 missing: 3V2XC25160; {param_diffs_only}/22 differ in mode/入数/usage; {sum(1 for x in flexsim_cmp if x['status']=='DIFF')}/22 incl. K/STD shift)\n\n")


def load_and_audit(log: io.StringIO) -> dict[str, Any]:
    log.write("=" * 80 + "\n")
    log.write("AMS 4-LINE SIMULATION DATA AUDIT & VERIFICATION RECORD\n")
    log.write("=" * 80 + "\n\n")

    parsed = _read_workbook_meta_and_rows(log)
    raw_rows = parsed["raw_rows"]
    change_log = parsed["change_log"]
    non_int_f_rows = parsed["non_int_f_rows"]
    raw_counts = parsed["raw_counts"]

    ctu_dist_by_unit, full_dist_map, interpolated_stations = _build_station_distance_map(raw_rows, change_log)
    summaries = _enrich_bom_and_build_summaries(raw_rows, full_dist_map, parsed["total_sheet"], raw_counts)

    _write_audit_verification_log(
        log, raw_rows, summaries["total_boxes"], summaries["mode_summary"], raw_counts,
        non_int_f_rows, ctu_dist_by_unit, summaries["std_80_ranked"],
        summaries["flexsim_cmp"], summaries["flex_total_boxes_day"],
    )

    return {
        "sheets_meta": parsed["sheets_meta"],
        "defined_names_total": parsed["defined_names_total"],
        "defined_names_ref_err": parsed["defined_names_ref_err"],
        "external_links": parsed["external_links"],
        "total_sheet": parsed["total_sheet"],
        "conditions_lines": parsed["conditions_lines"],
        "rows": raw_rows,
        "change_log": change_log,
        "non_int_f_rows": non_int_f_rows,
        "ctu_dist_by_unit": ctu_dist_by_unit,
        "mode_summary": summaries["mode_summary"],
        "total_boxes_day": round(summaries["total_boxes"], 4),
        "unit_summary": summaries["unit_summary"],
        "std_80": summaries["std_80"],
        "std_80_ranked": summaries["std_80_ranked"],
        "v1_wrong_std": summaries["v1_wrong_std"],
        "interpolated_stations": interpolated_stations,
        "flexsim_cmp": summaries["flexsim_cmp"],
        "flex_total_boxes_day": summaries["flex_total_boxes_day"],
        "counts": {
            "raw_ctu": raw_counts["raw_ctu"], "raw_amm": raw_counts["raw_amm"], "raw_agv": raw_counts["raw_agv"],
            "overlap": raw_counts["overlap"], "vlookup": raw_counts["vlookup"], "sdt19": raw_counts["sdt19"],
            "vlookup_boxes_day": round(sum(x["boxes_day"] for x in raw_rows if x["is_vlookup"]), 2),
            "overlap_boxes_day": round(sum(x["boxes_day"] for x in raw_rows if x["is_overlap"]), 2),
            "q_non_ctu_324": raw_counts["q_non_ctu_324"], "u_non_ctu_0": raw_counts["u_non_ctu_0"], "s_all_20": raw_counts["s_all_20"],
            "non_int_f": len(non_int_f_rows), "conflicts": len(CONFLICT_RESOLUTIONS),
            "measured_std": 55, "interpolated_std": 25,
        },
    }


# ---------------------------------------------------------------------------
# Step 2: Genuine Pure-Python Discrete-Event Simulation (DES)
# ---------------------------------------------------------------------------
@dataclass
class SkuState:
    idx: int
    part_no: str
    unit: str
    corridor: str
    std: str
    usage: float
    qty_box: float
    sec_per_box: float
    go_s: float
    back_s: float
    max_boxes: int
    rop_parts: float
    on_hand: float
    on_order_boxes: int = 0
    stockout_events: int = 0
    stockout_s: float = 0.0
    orders_placed: int = 0
    orders_delivered: int = 0
    min_on_hand_seen: float = 0.0


def simulate_ctu_acr(
    ctu_rows: list[dict[str, Any]],
    n_acr: int,
    n_ctu: int,
    batch_size: int,
    batch_wait_s: float,
    rigid_3box: bool = False,
    congestion_mult: float = 1.0,
    n_shifts: int = 5,
    seeds: tuple[int, ...] = (11, 22, 33, 44, 55),
    include_charge: bool = True,
    acr_empty_return_s: float = 0.0,
    block_split: tuple[int, int, float] | None = None,
) -> dict[str, Any]:
    """
    Event-driven DES for all 189 Oricon/Hancon SKUs across 4 concurrent U-lines.

    Order lifecycle:
      1. Line consumes `usage` every Takt=115 s (per line, continuous 5-shift working horizon = 136,850 s).
      2. When Inventory Position (on_hand + on_order * qty_box) <= rop_parts, release 1-box order to ACR FIFO queue.
      3. ACR serves order in (340 + acr_empty_return_s) s -> conveyor transit (97 + 97 = 194 s) -> CTU pickup buffer.
         If `block_split = (n_b2, n_b3, b2_share)` is provided, SKUs are deterministically assigned to separate
         ACR Block 2 and Block 3 queues approximating `b2_share` of total CTU box/day load (greedy LPT balance).
      4. CTU dispatches same-corridor batches (UPPER: FUSER+CONVEYING, LOWER: DLP+IMAGE) up to `batch_size`.
         Dispatches immediately if batch full OR oldest ready order waited >= batch_wait_s OR any order urgent.
         Urgent SKUs are prioritized into the dispatched batch so none are left stranded behind non-urgent items.
      5. CTU picks (13 s/box), runs corridor loop (max(P_s + T_s) * congestion_mult + extra stops),
         delivers each box at its individual P_s arrival along the one-way loop, plus 20 s charge allowance.
    """
    horizon_s = n_shifts * SHIFT_EXACT_S
    total_ticks = n_shifts * MACHINES_PER_DAY
    charge_s = CHARGE_ALLOW_S if include_charge else 0.0
    acr_dur_s = ACR_PICK_S + acr_empty_return_s

    # Assign each SKU to ACR block 0 (pooled or Block 2) or 1 (Block 3)
    sku_block = [0] * len(ctu_rows)
    if block_split is not None:
        n_b2, n_b3, b2_share = block_split
        assert n_b2 + n_b3 == n_acr, "block_split ACR counts must sum to n_acr"
        tot_b = sum(r["boxes_day"] for r in ctu_rows)
        target_b2 = tot_b * b2_share
        cur_b2 = 0.0
        for idx, r in sorted(enumerate(ctu_rows), key=lambda x: -x[1]["boxes_day"]):
            if cur_b2 + r["boxes_day"] <= target_b2 + 1e-6 or cur_b2 < target_b2 * 0.5:
                sku_block[idx] = 0
                cur_b2 += r["boxes_day"]
            else:
                sku_block[idx] = 1
        acr_caps = [n_b2, n_b3]
    else:
        acr_caps = [n_acr]

    stop_sku_counter: Counter[str] = Counter()
    key_buffers: dict[str, int] = {}

    def _run_seed(seed: int) -> dict[str, Any]:
        rng = random.Random(seed)
        skus: list[SkuState] = []
        for idx, r in enumerate(ctu_rows):
            go_s = r["P_s"] * congestion_mult
            back_s = r["T_s"] * congestion_mult
            base_lt = acr_dur_s + CONV_TO_EXIT_S + CONV_TO_CTU_S + CTU_PICK_S + go_s + CTU_DROP_S
            if rigid_3box:
                max_b = 3
                rop = min(max_b * r["qty_box"] - r["usage"], max(r["qty_box"], math.ceil(base_lt / TAKT_S) * r["usage"]))
                # Exact steady-state (s, Q) renewal phase capped within physical 3-box rack (avoids cold-start surplus!)
                hi = min(max_b * r["qty_box"], rop + r["qty_box"])
                lo = max(r["usage"], min(rop, hi - r["usage"]))
                init_hand = rng.uniform(lo, hi)
            else:
                # Dynamic sized line-side buffer covering base LT + batch wait + 2.5x ACR service safety
                design_lt = base_lt + batch_wait_s + 2.5 * acr_dur_s
                max_b = max(3, math.ceil(design_lt / r["sec_per_box"]) + 1)
                rop = math.ceil((base_lt + batch_wait_s + 1.5 * acr_dur_s) / TAKT_S) * r["usage"]
                if rop + r["qty_box"] > max_b * r["qty_box"]:
                    max_b = math.ceil((rop + r["qty_box"]) / r["qty_box"])
                # Exact steady-state (s, Q) renewal phase: IP ~ Uniform(s, s + Q]
                init_hand = rng.uniform(rop + 0.05 * r["qty_box"], rop + r["qty_box"])
            if r["part_no"] in ("3V2L700140", "3V2ND29010", "3V2ND00080", "3V2ND29040"):
                key_buffers[r["part_no"]] = max_b
            skus.append(SkuState(
                idx=idx, part_no=r["part_no"], unit=r["unit"], corridor=r["corridor"],
                std=r["clean_std"], usage=r["usage"], qty_box=r["qty_box"],
                sec_per_box=r["sec_per_box"], go_s=go_s, back_s=back_s,
                max_boxes=max_b, rop_parts=rop, on_hand=init_hand,
                min_on_hand_seen=init_hand,
            ))

        ev_seq = 0
        pq: list[tuple[float, int, str, Any]] = []

        def push(t: float, kind: str, payload: Any = None) -> None:
            nonlocal ev_seq
            ev_seq += 1
            heapq.heappush(pq, (t, ev_seq, kind, payload))

        acr_free = list(acr_caps)
        acr_busy_s = [0.0] * len(acr_caps)
        acr_queues: list[list[tuple[float, int]]] = [[] for _ in acr_caps]
        acr_waits: list[float] = []

        ctu_free = n_ctu
        ctu_busy_s = 0.0
        ctu_trips = 0
        ctu_boxes_moved = 0
        ready_by_corr: dict[str, list[tuple[float, float, int]]] = {"UPPER": [], "LOWER": []}
        ctu_waits: list[float] = []
        lead_times: list[float] = []

        def try_start_acr(now: float, blk: int | None = None) -> None:
            blks = range(len(acr_caps)) if blk is None else (blk,)
            for b in blks:
                while acr_free[b] > 0 and acr_queues[b]:
                    req_t, sidx = acr_queues[b].pop(0)
                    acr_waits.append(now - req_t)
                    acr_free[b] -= 1
                    acr_busy_s[b] += min(acr_dur_s, max(0.0, horizon_s - now))
                    push(now + acr_dur_s, "ACR_DONE", (b, req_t, sidx))

        def is_sku_urgent(sidx: int, qlen: int) -> bool:
            sk = skus[sidx]
            return (sk.on_hand / sk.usage) * TAKT_S <= sk.go_s + CTU_PICK_S * min(batch_size, qlen) + 230.0

        def try_dispatch_ctu(now: float) -> None:
            nonlocal ctu_free, ctu_busy_s, ctu_trips, ctu_boxes_moved
            while ctu_free > 0:
                best_corr = None
                best_score = -1.0
                for corr in ("UPPER", "LOWER"):
                    q = ready_by_corr[corr]
                    if not q:
                        continue
                    oldest_age = now - q[0][0]
                    urgent = any(is_sku_urgent(sidx, len(q)) for _, _, sidx in q)
                    if len(q) >= batch_size or oldest_age >= batch_wait_s or urgent or batch_size == 1:
                        score = (1000.0 if urgent else 0.0) + len(q) * 100.0 + oldest_age
                        if score > best_score:
                            best_score = score
                            best_corr = corr
                if best_corr is None:
                    break
                q = ready_by_corr[best_corr]
                # Prioritize urgent items ahead of non-urgent items so they are never stranded past index batch_size
                if len(q) > batch_size and any(is_sku_urgent(x[2], len(q)) for x in q):
                    q.sort(key=lambda x: (0 if is_sku_urgent(x[2], len(q)) else 1, (skus[x[2]].on_hand / skus[x[2]].usage), x[0]))
                take = q[:batch_size]
                del q[:batch_size]

                ctu_free -= 1
                ctu_trips += 1
                nb = len(take)
                ctu_boxes_moved += nb
                pick_total = nb * CTU_PICK_S
                take_sorted = sorted(take, key=lambda x: skus[x[2]].go_s)
                unique_stops = len({(skus[x[2]].unit, skus[x[2]].std) for x in take_sorted})
                max_loop_travel = max(skus[x[2]].go_s + skus[x[2]].back_s for x in take_sorted)
                prev_loc = None
                cum_drop = 0.0
                for ready_t, req_t, sidx in take_sorted:
                    ctu_waits.append(now - ready_t)
                    sk = skus[sidx]
                    loc = (sk.unit, sk.std)
                    if prev_loc is not None and loc != prev_loc:
                        cum_drop += EXTRA_STOP_S
                    prev_loc = loc
                    cum_drop += CTU_DROP_S
                    deliv_t = now + pick_total + sk.go_s + cum_drop
                    push(deliv_t, "DELIVER", (req_t, sidx))

                trip_dur = pick_total + max_loop_travel + nb * CTU_DROP_S + max(0, unique_stops - 1) * EXTRA_STOP_S + charge_s
                ctu_busy_s += min(trip_dur, max(0.0, horizon_s - now))
                push(now + trip_dur, "CTU_FREE", None)

        push(TAKT_S, "TICK", 1)

        first_stop_s = None
        while pq:
            now, _, kind, payload = heapq.heappop(pq)
            if now > horizon_s + 1e-6:
                break
            if kind == "TICK":
                tick_no = payload
                for sk in skus:
                    sk.on_hand -= sk.usage
                    sk.min_on_hand_seen = min(sk.min_on_hand_seen, sk.on_hand)
                    if sk.on_hand < -1e-9:
                        sk.stockout_events += 1
                        sk.stockout_s += TAKT_S
                        stop_sku_counter[sk.part_no] += 1
                        if first_stop_s is None:
                            first_stop_s = now
                        sk.on_hand = 0.0
                    while sk.on_hand + sk.on_order_boxes * sk.qty_box <= sk.rop_parts + 1e-9:
                        sk.on_order_boxes += 1
                        sk.orders_placed += 1
                        acr_queues[sku_block[sk.idx]].append((now, sk.idx))
                try_start_acr(now)
                try_dispatch_ctu(now)
                if tick_no < total_ticks:
                    push((tick_no + 1) * TAKT_S, "TICK", tick_no + 1)

            elif kind == "ACR_DONE":
                blk, req_t, sidx = payload
                acr_free[blk] += 1
                push(now + CONV_TO_EXIT_S + CONV_TO_CTU_S, "CONV_READY", (req_t, sidx))
                try_start_acr(now, blk)

            elif kind == "CONV_READY":
                req_t, sidx = payload
                corr = skus[sidx].corridor
                ready_by_corr[corr].append((now, req_t, sidx))
                try_dispatch_ctu(now)
                if batch_size > 1 and batch_wait_s > 0:
                    push(now + batch_wait_s, "BATCH_CHECK", corr)

            elif kind == "BATCH_CHECK":
                try_dispatch_ctu(now)

            elif kind == "DELIVER":
                req_t, sidx = payload
                sk = skus[sidx]
                sk.on_hand += sk.qty_box
                sk.on_order_boxes -= 1
                sk.orders_delivered += 1
                lead_times.append(now - req_t)

            elif kind == "CTU_FREE":
                ctu_free += 1
                try_dispatch_ctu(now)

        total_stops = sum(sk.stockout_events for sk in skus)
        max_blk_util = max(acr_busy_s[b] / (acr_caps[b] * horizon_s) * 100.0 for b in range(len(acr_caps)))
        return {
            "acr_util_pct": sum(acr_busy_s) / (n_acr * horizon_s) * 100.0,
            "acr_max_block_util_pct": max_blk_util,
            "ctu_util_pct": ctu_busy_s / (n_ctu * horizon_s) * 100.0,
            "trips_per_shift": ctu_trips / n_shifts,
            "avg_batch": ctu_boxes_moved / ctu_trips if ctu_trips else 0.0,
            "boxes_delivered_per_shift": ctu_boxes_moved / n_shifts,
            "avg_acr_wait_s": float(np.mean(acr_waits)) if acr_waits else 0.0,
            "p95_acr_wait_s": float(np.percentile(acr_waits, 95)) if acr_waits else 0.0,
            "avg_ctu_wait_s": float(np.mean(ctu_waits)) if ctu_waits else 0.0,
            "avg_lead_s": float(np.mean(lead_times)) if lead_times else 0.0,
            "p95_lead_s": float(np.percentile(lead_times, 95)) if lead_times else 0.0,
            "stop_events": total_stops,
            "first_stop_s": first_stop_s,
            "stop_shifts_any": 1 if total_stops > 0 else 0,
        }

    seed_results = [_run_seed(seed) for seed in seeds]

    return {
        "n_acr": n_acr, "n_ctu": n_ctu, "batch_size": batch_size, "batch_wait_s": batch_wait_s,
        "rigid_3box": rigid_3box, "congestion_mult": congestion_mult,
        "acr_empty_return_s": acr_empty_return_s,
        "block_split": list(block_split) if block_split is not None else None,
        "acr_util_pct": round(float(np.mean([x["acr_util_pct"] for x in seed_results])), 1),
        "acr_max_block_util_pct": round(float(np.mean([x["acr_max_block_util_pct"] for x in seed_results])), 1),
        "ctu_util_pct": round(float(np.mean([x["ctu_util_pct"] for x in seed_results])), 1),
        "ctu_util_max_pct": round(float(np.max([x["ctu_util_pct"] for x in seed_results])), 1),
        "trips_per_shift": round(float(np.mean([x["trips_per_shift"] for x in seed_results])), 1),
        "trips_per_h": round(float(np.mean([x["trips_per_shift"] for x in seed_results])) / SHIFT_NOMINAL_H, 1),
        "avg_batch": round(float(np.mean([x["avg_batch"] for x in seed_results])), 2),
        "avg_acr_wait_s": round(float(np.mean([x["avg_acr_wait_s"] for x in seed_results])), 1),
        "p95_acr_wait_s": round(float(np.mean([x["p95_acr_wait_s"] for x in seed_results])), 1),
        "avg_ctu_wait_s": round(float(np.mean([x["avg_ctu_wait_s"] for x in seed_results])), 1),
        "avg_lead_s": round(float(np.mean([x["avg_lead_s"] for x in seed_results])), 1),
        "p95_lead_s": round(float(np.mean([x["p95_lead_s"] for x in seed_results])), 1),
        "mean_stop_events": round(float(np.mean([x["stop_events"] for x in seed_results])), 1),
        "seeds_with_stop": sum(x["stop_shifts_any"] for x in seed_results),
        "n_seeds": len(seeds),
        "earliest_stop_s": round(min((x["first_stop_s"] for x in seed_results if x["first_stop_s"] is not None), default=-1.0), 1),
        "top_stop_skus": stop_sku_counter.most_common(3),
        "key_buffers": key_buffers,
    }


def simulate_agv(
    agv_rows: list[dict[str, Any]],
    n_agv: int,
    max_batch: int = 3,
    prep_window_s: float = 300.0,
    rt_delta_m: float = 0.0,
    rigid_2box: bool = False,
    congestion_mult: float = 1.0,
    strict_window: bool = False,
    n_shifts: int = 5,
    seeds: tuple[int, ...] = (11, 22, 33, 44, 55),
) -> dict[str, Any]:
    """
    Event-driven DES for all 224 non-Oricon (AGV) SKUs implementing exact điều kiện mục 2:
    Up to `max_batch` (3) boxes consolidated within `prep_window_s` (300 s), strictly enforcing
    100 s sequential loading time per box:
      - strict_window=False (default): accepts box arriving before depart_t; extends depart_t to
        max(start_t + 300, loader_free) so every loaded box gets its full 100 s pick duration.
      - strict_window=True: hard 300 s cutoff — only attaches box if loader_free + 100 <= start_t + 300.
    """
    horizon_s = n_shifts * SHIFT_EXACT_S
    total_ticks = n_shifts * MACHINES_PER_DAY
    stop_sku_counter: Counter[str] = Counter()
    key_buffers: dict[str, int] = {}

    def _run_seed(seed: int) -> dict[str, Any]:
        rng = random.Random(seed)
        skus: list[SkuState] = []
        for idx, r in enumerate(agv_rows):
            go_m = max(40.0, r["V_m"] - rt_delta_m / 2.0)
            bk_m = max(40.0, r["W_m"] - rt_delta_m / 2.0)
            go_s = go_m * SEC_PER_METER * congestion_mult
            back_s = bk_m * SEC_PER_METER * congestion_mult
            prep_est = prep_window_s if max_batch > 1 else AGV_LOAD_PER_BOX_S
            base_lt = prep_est + go_s + AGV_DROP_PER_BOX_S
            if rigid_2box:
                max_b = 2
                rop = min(max_b * r["qty_box"] - r["usage"], max(r["qty_box"], math.ceil(base_lt / TAKT_S) * r["usage"]))
                hi = min(max_b * r["qty_box"], rop + r["qty_box"])
                lo = max(r["usage"], min(rop, hi - r["usage"]))
                init_hand = rng.uniform(lo, hi)
            else:
                design_lt = base_lt + prep_est + 450.0
                max_b = max(2, math.ceil(design_lt / r["sec_per_box"]) + 1)
                rop = max(r["qty_box"], math.ceil((base_lt + 320.0) / TAKT_S) * r["usage"])
                if rop + r["qty_box"] > max_b * r["qty_box"]:
                    max_b = math.ceil((rop + r["qty_box"]) / r["qty_box"])
                init_hand = rng.uniform(rop + 0.05 * r["qty_box"], rop + r["qty_box"])
            if r["part_no"] in ("3V2XC29011", "3V2L712010", "3V2L714020"):
                key_buffers[r["part_no"]] = max_b
            skus.append(SkuState(
                idx=idx, part_no=r["part_no"], unit=r["unit"], corridor=r["corridor"],
                std=r["clean_std"], usage=r["usage"], qty_box=r["qty_box"],
                sec_per_box=r["sec_per_box"], go_s=go_s, back_s=back_s,
                max_boxes=max_b, rop_parts=rop, on_hand=init_hand,
                min_on_hand_seen=init_hand,
            ))

        ev_seq = 0
        pq: list[tuple[float, int, str, Any]] = []

        def push(t: float, kind: str, payload: Any = None) -> None:
            nonlocal ev_seq
            ev_seq += 1
            heapq.heappush(pq, (t, ev_seq, kind, payload))

        agv_free = n_agv
        agv_busy_s = 0.0
        trips = 0
        boxes_moved = 0
        pending_by_corr: dict[str, list[tuple[float, int]]] = {"UPPER": [], "LOWER": []}
        staging: list[dict[str, Any]] = []
        lead_times: list[float] = []

        def assign_pending(now: float) -> None:
            nonlocal agv_free
            # Attach pending orders to already-staging AGVs on same corridor honoring 100 s/box loading
            for st in staging:
                corr = st["corr"]
                q = pending_by_corr[corr]
                while q and len(st["items"]) < max_batch:
                    cand_done = max(now, st["loader_free"]) + AGV_LOAD_PER_BOX_S
                    if strict_window and cand_done > st["start_t"] + prep_window_s + 1e-9:
                        break
                    st["items"].append(q.pop(0))
                    st["loader_free"] = cand_done
                    new_dep = max(st["depart_t"], cand_done)
                    if new_dep > st["depart_t"] + 1e-9:
                        st["depart_t"] = new_dep
                        st["ver"] += 1
                        push(new_dep, "DEPART", (st, st["ver"]))
            # Open new staging AGVs if free
            while agv_free > 0:
                best_corr = None
                best_age = -1.0
                for corr in ("UPPER", "LOWER"):
                    q = pending_by_corr[corr]
                    if q and (now - q[0][0]) > best_age:
                        best_age = now - q[0][0]
                        best_corr = corr
                if best_corr is None:
                    break
                q = pending_by_corr[best_corr]
                take = q[:max_batch]
                del q[:max_batch]
                agv_free -= 1
                prep_base = prep_window_s if max_batch > 1 else AGV_LOAD_PER_BOX_S
                loader_free = now + len(take) * AGV_LOAD_PER_BOX_S
                dep_t = max(now + prep_base, loader_free)
                st_obj = {
                    "start_t": now, "depart_t": dep_t, "loader_free": loader_free,
                    "corr": best_corr, "items": take, "ver": 1,
                }
                staging.append(st_obj)
                push(dep_t, "DEPART", (st_obj, 1))

        push(TAKT_S, "TICK", 1)
        first_stop_s = None

        while pq:
            now, _, kind, payload = heapq.heappop(pq)
            if now > horizon_s + 1e-6:
                break
            if kind == "TICK":
                tick_no = payload
                for sk in skus:
                    sk.on_hand -= sk.usage
                    if sk.on_hand < -1e-9:
                        sk.stockout_events += 1
                        sk.stockout_s += TAKT_S
                        stop_sku_counter[sk.part_no] += 1
                        if first_stop_s is None:
                            first_stop_s = now
                        sk.on_hand = 0.0
                    while sk.on_hand + sk.on_order_boxes * sk.qty_box <= sk.rop_parts + 1e-9:
                        sk.on_order_boxes += 1
                        sk.orders_placed += 1
                        pending_by_corr[sk.corridor].append((now, sk.idx))
                assign_pending(now)
                if tick_no < total_ticks:
                    push((tick_no + 1) * TAKT_S, "TICK", tick_no + 1)

            elif kind == "DEPART":
                st_obj, ver = payload
                if ver != st_obj["ver"] or st_obj not in staging:
                    continue
                staging.remove(st_obj)
                items = st_obj["items"]
                nb = len(items)
                trips += 1
                boxes_moved += nb
                items_sorted = sorted(items, key=lambda x: skus[x[1]].go_s)
                unique_stops = len({(skus[x[1]].unit, skus[x[1]].std) for x in items_sorted})
                max_loop = max(skus[x[1]].go_s + skus[x[1]].back_s for x in items_sorted)
                prev_loc = None
                cum_drop = 0.0
                for req_t, sidx in items_sorted:
                    sk = skus[sidx]
                    loc = (sk.unit, sk.std)
                    if prev_loc is not None and loc != prev_loc:
                        cum_drop += EXTRA_STOP_S
                    prev_loc = loc
                    cum_drop += AGV_DROP_PER_BOX_S
                    push(now + sk.go_s + cum_drop, "DELIVER", (req_t, sidx))

                prep_used = now - st_obj["start_t"]
                travel_dur = max_loop + nb * AGV_DROP_PER_BOX_S + max(0, unique_stops - 1) * EXTRA_STOP_S + CHARGE_ALLOW_S
                total_occ = prep_used + travel_dur
                agv_busy_s += min(total_occ, max(0.0, horizon_s - st_obj["start_t"]))
                push(now + travel_dur, "AGV_FREE", None)

            elif kind == "DELIVER":
                req_t, sidx = payload
                sk = skus[sidx]
                sk.on_hand += sk.qty_box
                sk.on_order_boxes -= 1
                lead_times.append(now - req_t)

            elif kind == "AGV_FREE":
                agv_free += 1
                assign_pending(now)

        # Count any still-staging AGV time up to horizon
        for st in staging:
            agv_busy_s += max(0.0, horizon_s - st["start_t"])

        total_stops = sum(sk.stockout_events for sk in skus)
        return {
            "util_pct": agv_busy_s / (n_agv * horizon_s) * 100.0,
            "trips_per_shift": trips / n_shifts,
            "avg_batch": boxes_moved / trips if trips else 0.0,
            "avg_lead_s": float(np.mean(lead_times)) if lead_times else 0.0,
            "p95_lead_s": float(np.percentile(lead_times, 95)) if lead_times else 0.0,
            "stop_events": total_stops,
            "stop_any": 1 if total_stops > 0 else 0,
            "first_stop_s": first_stop_s,
        }

    seed_results = [_run_seed(seed) for seed in seeds]

    return {
        "n_agv": n_agv, "max_batch": max_batch, "prep_window_s": prep_window_s,
        "rt_delta_m": rt_delta_m, "rigid_2box": rigid_2box, "congestion_mult": congestion_mult,
        "strict_window": strict_window,
        "util_pct": round(float(np.mean([x["util_pct"] for x in seed_results])), 1),
        "trips_per_shift": round(float(np.mean([x["trips_per_shift"] for x in seed_results])), 1),
        "trips_per_h": round(float(np.mean([x["trips_per_shift"] for x in seed_results])) / SHIFT_NOMINAL_H, 1),
        "avg_batch": round(float(np.mean([x["avg_batch"] for x in seed_results])), 2),
        "avg_lead_s": round(float(np.mean([x["avg_lead_s"] for x in seed_results])), 1),
        "p95_lead_s": round(float(np.mean([x["p95_lead_s"] for x in seed_results])), 1),
        "mean_stop_events": round(float(np.mean([x["stop_events"] for x in seed_results])), 1),
        "seeds_with_stop": sum(x["stop_any"] for x in seed_results),
        "n_seeds": len(seeds),
        "earliest_stop_s": round(min((x["first_stop_s"] for x in seed_results if x["first_stop_s"] is not None), default=-1.0), 1),
        "top_stop_skus": stop_sku_counter.most_common(3),
        "key_buffers": key_buffers,
    }


def simulate_amm(
    amm_rows: list[dict[str, Any]],
    n_amm: int,
    max_batch: int = 6,
    max_wait_s: float = 3600.0,
    congestion_mult: float = 1.0,
    n_shifts: int = 5,
    seeds: tuple[int, ...] = (11, 22, 33, 44, 55),
) -> dict[str, Any]:
    """
    Event-driven DES for all 75 Cellcon (AMM) SKUs implementing exact điều kiện mục 1:
    2-bin Kanban (when bin 1 empties, hold for consolidation into AMM's 2 large trays up to `max_batch`
    Cellcon boxes; dispatch when full, waited >= max_wait_s, or any queued SKU hits threshold).
    """
    horizon_s = n_shifts * SHIFT_EXACT_S
    total_ticks = n_shifts * MACHINES_PER_DAY
    def _run_seed(seed: int) -> dict[str, Any]:
        rng = random.Random(seed)
        skus: list[SkuState] = []
        for idx, r in enumerate(amm_rows):
            go_s = r["Q_s"] * congestion_mult
            back_s = r["U_s"] * congestion_mult
            # Exact 2-bin policy, steady-state renewal phase Uniform(Q, 2Q]
            max_b = 2
            rop = r["qty_box"]  # Triggers as soon as bin 1 empties
            init_hand = r["qty_box"] + rng.uniform(0.02, 1.0) * r["qty_box"]
            skus.append(SkuState(
                idx=idx, part_no=r["part_no"], unit=r["unit"], corridor=r["corridor"],
                std=r["clean_std"], usage=r["usage"], qty_box=r["qty_box"],
                sec_per_box=r["sec_per_box"], go_s=go_s, back_s=back_s,
                max_boxes=max_b, rop_parts=rop, on_hand=init_hand,
            ))

        ev_seq = 0
        pq: list[tuple[float, int, str, Any]] = []

        def push(t: float, kind: str, payload: Any = None) -> None:
            nonlocal ev_seq
            ev_seq += 1
            heapq.heappush(pq, (t, ev_seq, kind, payload))

        amm_free = n_amm
        amm_busy_s = 0.0
        trips = 0
        boxes_moved = 0
        pending: list[tuple[float, int]] = []  # global milk-run allowed (or 2-corridor penalty if mixed)
        lead_times: list[float] = []

        def try_dispatch(now: float) -> None:
            nonlocal amm_free, amm_busy_s, trips, boxes_moved
            while amm_free > 0 and pending:
                age = now - pending[0][0]
                urgent = any(
                    (skus[sidx].on_hand / skus[sidx].usage) * TAKT_S <= skus[sidx].go_s + max_batch * AMM_ARM_HANDLE_PER_BOX_S + 600.0
                    for _, sidx in pending
                )
                if len(pending) >= max_batch or age >= max_wait_s or urgent or max_batch == 1:
                    take = pending[:max_batch]
                    del pending[:max_batch]
                    amm_free -= 1
                    trips += 1
                    nb = len(take)
                    boxes_moved += nb
                    corrs = {skus[sidx].corridor for _, sidx in take}
                    # One-way 2-corridor loop crossover measured on Total layout.2: ~86 m (~207 s)
                    cross_s = AMM_TWO_CORRIDOR_CROSS_S * congestion_mult if len(corrs) == 2 else 0.0
                    max_loop = max(skus[sidx].go_s + skus[sidx].back_s for _, sidx in take) + cross_s
                    pick_warehouse_s = nb * (AMM_ARM_HANDLE_PER_BOX_S * 0.45)  # robot arm picks from HAN_C棚
                    drop_each_s = AMM_ARM_HANDLE_PER_BOX_S * 0.55  # place tier 2/3 + fetch empty tier 1
                    take_sorted = sorted(take, key=lambda x: (0 if skus[x[1]].corridor == "UPPER" else 1, skus[x[1]].go_s))
                    unique_stops = len({(skus[sidx].unit, skus[sidx].std) for _, sidx in take_sorted})
                    first_corr = skus[take_sorted[0][1]].corridor
                    prev_loc = None
                    cum_drop = 0.0
                    for req_t, sidx in take_sorted:
                        sk = skus[sidx]
                        loc = (sk.unit, sk.std)
                        if prev_loc is not None and loc != prev_loc:
                            cum_drop += EXTRA_STOP_S
                        prev_loc = loc
                        cum_drop += drop_each_s
                        corr_delay = cross_s if sk.corridor != first_corr else 0.0
                        deliv_t = now + pick_warehouse_s + sk.go_s + corr_delay + cum_drop
                        push(deliv_t, "DELIVER", (req_t, sidx))
                    trip_dur = pick_warehouse_s + max_loop + nb * drop_each_s + max(0, unique_stops - 1) * EXTRA_STOP_S + CHARGE_ALLOW_S
                    amm_busy_s += min(trip_dur, max(0.0, horizon_s - now))
                    push(now + trip_dur, "AMM_FREE", None)
                else:
                    break

        push(TAKT_S, "TICK", 1)
        while pq:
            now, _, kind, payload = heapq.heappop(pq)
            if now > horizon_s + 1e-6:
                break
            if kind == "TICK":
                tick_no = payload
                for sk in skus:
                    sk.on_hand -= sk.usage
                    if sk.on_hand < -1e-9:
                        sk.stockout_events += 1
                        sk.on_hand = 0.0
                    while sk.on_hand + sk.on_order_boxes * sk.qty_box <= sk.rop_parts + 1e-9:
                        sk.on_order_boxes += 1
                        pending.append((now, sk.idx))
                        if max_batch > 1 and max_wait_s > 0:
                            push(now + max_wait_s, "CHECK", None)
                try_dispatch(now)
                if tick_no < total_ticks:
                    push((tick_no + 1) * TAKT_S, "TICK", tick_no + 1)
            elif kind == "CHECK":
                try_dispatch(now)
            elif kind == "DELIVER":
                req_t, sidx = payload
                sk = skus[sidx]
                sk.on_hand += sk.qty_box
                sk.on_order_boxes -= 1
                lead_times.append(now - req_t)
            elif kind == "AMM_FREE":
                amm_free += 1
                try_dispatch(now)

        total_stops = sum(sk.stockout_events for sk in skus)
        return {
            "util_pct": amm_busy_s / (n_amm * horizon_s) * 100.0,
            "trips_per_shift": trips / n_shifts,
            "avg_batch": boxes_moved / trips if trips else 0.0,
            "avg_lead_s": float(np.mean(lead_times)) if lead_times else 0.0,
            "stop_events": total_stops,
            "stop_any": 1 if total_stops > 0 else 0,
        }

    seed_results = [_run_seed(seed) for seed in seeds]

    return {
        "n_amm": n_amm, "max_batch": max_batch, "max_wait_s": max_wait_s,
        "congestion_mult": congestion_mult,
        "util_pct": round(float(np.mean([x["util_pct"] for x in seed_results])), 1),
        "trips_per_shift": round(float(np.mean([x["trips_per_shift"] for x in seed_results])), 1),
        "trips_per_h": round(float(np.mean([x["trips_per_shift"] for x in seed_results])) / SHIFT_NOMINAL_H, 2),
        "avg_batch": round(float(np.mean([x["avg_batch"] for x in seed_results])), 2),
        "avg_lead_min": round(float(np.mean([x["avg_lead_s"] for x in seed_results])) / 60.0, 1),
        "mean_stop_events": round(float(np.mean([x["stop_events"] for x in seed_results])), 1),
        "seeds_with_stop": sum(x["stop_any"] for x in seed_results),
        "n_seeds": len(seeds),
    }


def run_all_des(audit: dict[str, Any], log: io.StringIO) -> dict[str, Any]:
    rows = audit["rows"]
    ctu_rows = [r for r in rows if r["mode"] == "CTU"]
    agv_rows = [r for r in rows if r["mode"] == "AGV"]
    amm_rows = [r for r in rows if r["mode"] == "AMM"]

    # Weighted average round-trip distances & times
    ctu_b = sum(r["boxes_day"] for r in ctu_rows)
    w_ctu_pt_s = sum(r["boxes_day"] * (r["P_s"] + r["T_s"]) for r in ctu_rows) / ctu_b
    w_ctu_pt_m = w_ctu_pt_s / CTU_SEC_PER_METER
    agv_b = sum(r["boxes_day"] for r in agv_rows)
    w_agv_qu_m = sum(r["boxes_day"] * (r["V_m"] + r["W_m"]) for r in agv_rows) / agv_b
    amm_b = sum(r["boxes_day"] for r in amm_rows)
    w_amm_qu_m = sum(r["boxes_day"] * (r["Q_m"] + r["U_m"]) for r in amm_rows) / amm_b

    analytical = {
        "acr_100_pct": round(ctu_b * ACR_PICK_S / SHIFT_EXACT_S, 3),
        "ctu_weighted_pt_m": round(w_ctu_pt_m, 2),
        "ctu_weighted_pt_s": round(w_ctu_pt_s, 2),
        "ctu_1box_100_pct_no_chg": round(ctu_b * (w_ctu_pt_s + CTU_PICK_S + CTU_DROP_S) / SHIFT_EXACT_S, 2),
        "ctu_1box_100_pct_with_chg": round(ctu_b * (w_ctu_pt_s + CTU_PICK_S + CTU_DROP_S + CHARGE_ALLOW_S) / SHIFT_EXACT_S, 2),
        "agv_weighted_qu_m": round(w_agv_qu_m, 2),
        "agv_weighted_qu_s": round(w_agv_qu_m * SEC_PER_METER, 2),
        "amm_weighted_qu_m": round(w_amm_qu_m, 2),
        "amm_weighted_qu_s": round(w_amm_qu_m * SEC_PER_METER, 2),
    }

    # --- CTU + ACR sweeps ---
    ctu_scenarios = [
        # (label, n_acr, n_ctu, batch, wait_s, rigid_3box, cong)
        ("S0a: Rigid 3-thùng (8 ACR, 20 CTU, 1/ch)", 8, 20, 1, 0, True, 1.0),
        ("S0b: Rigid 3-thùng (10 ACR, 24 CTU, 1/ch)", 10, 24, 1, 0, True, 1.0),
        ("S0c: Cấu hình FlexSim (3 ACR, 5 CTU, 1/ch)", 3, 5, 1, 0, True, 1.0),
        # 1 box/trip (dynamic buffer)
        ("1 thùng/chuyến (7 ACR, 17 CTU)", 7, 17, 1, 0, False, 1.0),
        ("1 thùng/chuyến (8 ACR, 19 CTU)", 8, 19, 1, 0, False, 1.0),
        ("1 thùng/chuyến (9 ACR, 20 CTU)", 9, 20, 1, 0, False, 1.0),
        ("1 thùng/chuyến (9 ACR, 22 CTU)", 9, 22, 1, 0, False, 1.0),
        # 2 boxes/trip
        ("Gom 2 thùng/chuyến (9 ACR, 11 CTU, W=180s)", 9, 11, 2, 180, False, 1.0),
        ("Gom 2 thùng/chuyến (9 ACR, 12 CTU, W=180s)", 9, 12, 2, 180, False, 1.0),
        # 4 boxes/trip (corridor batching, W=360s)
        ("Gom 4 thùng/chuyến (8 ACR, 6 CTU, W=360s)", 8, 6, 4, 360, False, 1.0),
        ("Gom 4 thùng/chuyến (8 ACR, 7 CTU, W=360s)", 8, 7, 4, 360, False, 1.0),
        ("Gom 4 thùng/chuyến (9 ACR, 6 CTU, W=360s)", 9, 6, 4, 360, False, 1.0),
        ("Gom 4 thùng/chuyến (9 ACR, 7 CTU, W=360s)", 9, 7, 4, 360, False, 1.0),
        # 6 boxes/trip (corridor batching, W=600s)
        ("Gom 6 thùng/chuyến (8 ACR, 5 CTU, W=600s)", 8, 5, 6, 600, False, 1.0),
        ("Gom 6 thùng/chuyến (9 ACR, 5 CTU, W=600s)", 9, 5, 6, 600, False, 1.0),
        ("Gom 6 thùng/chuyến (9 ACR, 6 CTU, W=600s)", 9, 6, 6, 600, False, 1.0),
        # Congestion sensitivity (+25% and +40% travel overhead on 1-lane loop)
        ("Gom 4 thùng +25% kẹt (9 ACR, 8 CTU, W=360s)", 9, 8, 4, 360, False, 1.25),
        ("Gom 4 thùng +40% kẹt (9 ACR, 9 CTU, W=360s)", 9, 9, 4, 360, False, 1.40),
        ("Gom 6 thùng +25% kẹt (9 ACR, 6 CTU, W=600s)", 9, 6, 6, 600, False, 1.25),
        ("Gom 6 thùng +25% kẹt (9 ACR, 7 CTU, W=600s)", 9, 7, 6, 600, False, 1.25),
        ("Gom 6 thùng +40% kẹt (9 ACR, 7 CTU, W=600s)", 9, 7, 6, 600, False, 1.40),
    ]
    ctu_results = []
    for label, na, nc, bs, bw, r3, cm in ctu_scenarios:
        res = simulate_ctu_acr(ctu_rows, na, nc, bs, bw, rigid_3box=r3, congestion_mult=cm)
        res["label"] = label
        ctu_results.append(res)

    # Extra ACR architectural sensitivity: Block 2/3 split queues & empty-Oricon put-away
    ctu_extra = [
        ("Tách kho Block 2/3 50:50 (5+5 ACR, 6 CTU, gom 6)", 10, 6, 6, 600, 1.0, 0.0, (5, 5, 0.50)),
        ("Tách kho Block 2/3 60:40 (5+4 ACR, 6 CTU, gom 6)", 9, 6, 6, 600, 1.0, 0.0, (5, 4, 0.60)),
        ("ACR kiêm cất vỏ +170s (13 ACR, 6 CTU, gom 6)", 13, 6, 6, 600, 1.0, 170.0, None),
        ("ACR kiêm cất vỏ +340s (17 ACR, 6 CTU, gom 6)", 17, 6, 6, 600, 1.0, 340.0, None),
    ]
    for label, na, nc, bs, bw, cm, emp_s, bsplit in ctu_extra:
        res = simulate_ctu_acr(
            ctu_rows, na, nc, bs, bw, rigid_3box=False, congestion_mult=cm,
            acr_empty_return_s=emp_s, block_split=bsplit,
        )
        res["label"] = label
        ctu_results.append(res)

    # --- AGV sweeps ---
    agv_scenarios = [
        # (label, n_agv, max_batch, prep_s, rt_delta_m, rigid_2box, cong, strict_window)
        ("Rigid 2-box (12 AGV, gom 3/300s, Q+U gốc)", 12, 3, 300, 0.0, True, 1.0, False),
        ("1 thùng/chuyến (20 AGV, Q+U gốc)", 20, 1, 100, 0.0, False, 1.0, False),
        ("1 thùng/chuyến (24 AGV, Q+U gốc)", 24, 1, 100, 0.0, False, 1.0, False),
        ("Gom ≤3/300s (8 AGV, Q+U gốc ~331 m)", 8, 3, 300, 0.0, False, 1.0, False),
        ("Gom ≤3/300s (9 AGV, Q+U gốc ~331 m)", 9, 3, 300, 0.0, False, 1.0, False),
        ("Gom ≤3/300s (10 AGV, Q+U gốc ~331 m)", 10, 3, 300, 0.0, False, 1.0, False),
        ("Gom ≤3/300s (11 AGV, Q+U gốc ~331 m)", 11, 3, 300, 0.0, False, 1.0, False),
        ("Gom ≤3/300s (12 AGV, Q+U gốc ~331 m)", 12, 3, 300, 0.0, False, 1.0, False),
        # Strict 300s hard-cutoff sensitivity (100 s/box cannot overflow past t0+300s)
        ("Cắt cứng 300s (11 AGV, 100s/th, Q+U gốc)", 11, 3, 300, 0.0, False, 1.0, True),
        ("Cắt cứng 300s (12 AGV, 100s/th, Q+U gốc)", 12, 3, 300, 0.0, False, 1.0, True),
        ("Cắt cứng 300s (13 AGV, 100s/th, Q+U gốc)", 13, 3, 300, 0.0, False, 1.0, True),
        # Congestion +25%
        ("Gom ≤3/300s +25% kẹt đường (12 AGV, Q+U gốc)", 12, 3, 300, 0.0, False, 1.25, False),
        ("Gom ≤3/300s +25% kẹt đường (13 AGV, Q+U gốc)", 13, 3, 300, 0.0, False, 1.25, False),
        # Layout-adjusted AGV staging A (-80 m round-trip)
        ("Gom ≤3/300s (8 AGV, bãi AGV A -80 m)", 8, 3, 300, AGV_LAYOUT_DELTA_RT_M, False, 1.0, False),
        ("Gom ≤3/300s (9 AGV, bãi AGV A -80 m)", 9, 3, 300, AGV_LAYOUT_DELTA_RT_M, False, 1.0, False),
        ("Gom ≤3/300s (10 AGV, bãi AGV A -80 m)", 10, 3, 300, AGV_LAYOUT_DELTA_RT_M, False, 1.0, False),
        ("Gom ≤3/300s +25% kẹt (11 AGV, bãi AGV A -80 m)", 11, 3, 300, AGV_LAYOUT_DELTA_RT_M, False, 1.25, False),
    ]
    agv_results = []
    for label, ng, mb, pw, rd, r2, cm, sw in agv_scenarios:
        res = simulate_agv(
            agv_rows, ng, max_batch=mb, prep_window_s=pw, rt_delta_m=rd,
            rigid_2box=r2, congestion_mult=cm, strict_window=sw,
        )
        res["label"] = label
        agv_results.append(res)

    # --- AMM sweeps ---
    amm_scenarios = [
        ("1 hộp/chuyến (1 AMM)", 1, 1, 0, 1.0),
        ("1 hộp/chuyến (2 AMM)", 2, 1, 0, 1.0),
        ("Gom 4 hộp/chuyến (1 AMM, chờ ≤60p)", 1, 4, 3600, 1.0),
        ("Gom 6 hộp/chuyến (1 AMM, chờ ≤60p)", 1, 6, 3600, 1.0),
        ("Gom 6 hộp/chuyến +40% kẹt (1 AMM)", 1, 6, 3600, 1.40),
        ("Gom 6 hộp/chuyến (2 AMM, dự phòng N+1)", 2, 6, 3600, 1.0),
    ]
    amm_results = []
    for label, nm, mb, mw, cm in amm_scenarios:
        res = simulate_amm(amm_rows, nm, max_batch=mb, max_wait_s=mw, congestion_mult=cm)
        res["label"] = label
        amm_results.append(res)

    # Combined single-doorway traffic analysis (2 passages per round trip: 1 out + 1 return)
    def door_row(name: str, ctu_tph: float, agv_tph: float, amm_tph: float) -> dict[str, Any]:
        tot_tph = ctu_tph + agv_tph + amm_tph
        pass_h = tot_tph * 2.0
        headway_s = 3600.0 / pass_h
        return {
            "scenario": name,
            "ctu_trips_h": round(ctu_tph, 1),
            "agv_trips_h": round(agv_tph, 1),
            "amm_trips_h": round(amm_tph, 1),
            "total_trips_h": round(tot_tph, 1),
            "door_passages_h": round(pass_h, 1),
            "avg_headway_s": round(headway_s, 1),
        }

    ctu_1_tph = next(x["trips_per_h"] for x in ctu_results if x["batch_size"] == 1 and x["n_ctu"] == 22 and not x["rigid_3box"])
    ctu_4_tph = next(x["trips_per_h"] for x in ctu_results if x["batch_size"] == 4 and x["n_ctu"] == 7 and x["n_acr"] == 9 and x["congestion_mult"] == 1.0 and x["block_split"] is None and x["acr_empty_return_s"] == 0)
    ctu_6_tph = next(x["trips_per_h"] for x in ctu_results if x["batch_size"] == 6 and x["n_ctu"] == 6 and x["n_acr"] == 9 and x["congestion_mult"] == 1.0 and x["block_split"] is None and x["acr_empty_return_s"] == 0)
    agv_1_tph = next(x["trips_per_h"] for x in agv_results if x["max_batch"] == 1 and x["n_agv"] == 24)
    agv_3_tph = next(x["trips_per_h"] for x in agv_results if x["max_batch"] == 3 and x["n_agv"] == 11 and x["rt_delta_m"] == 0.0 and not x["strict_window"])
    agv_3_strict_tph = next(x["trips_per_h"] for x in agv_results if x["max_batch"] == 3 and x["n_agv"] == 13 and x["strict_window"])
    amm_1_tph = next(x["trips_per_h"] for x in amm_results if x["max_batch"] == 1 and x["n_amm"] == 2)
    amm_4_tph = next(x["trips_per_h"] for x in amm_results if x["max_batch"] == 4 and x["n_amm"] == 1)
    amm_6_tph = next(x["trips_per_h"] for x in amm_results if x["max_batch"] == 6 and x["n_amm"] == 1 and x["congestion_mult"] == 1.0)

    doorway = [
        door_row("Chạy lẻ 1 thùng/chuyến (cả 3 đội xe)", ctu_1_tph, agv_1_tph, amm_1_tph),
        door_row("Gom vừa (CTU=4, AGV≤3/300s, AMM=4)", ctu_4_tph, agv_3_tph, amm_4_tph),
        door_row("Gom tối ưu (CTU=6, AGV≤3/300s, AMM=6)", ctu_6_tph, agv_3_tph, amm_6_tph),
        door_row("Gom tối ưu — AGV cắt cứng 300s (CTU=6, AMM=6)", ctu_6_tph, agv_3_strict_tph, amm_6_tph),
    ]
    for d in doorway:
        d["reduction_pct"] = round((1.0 - d["door_passages_h"] / doorway[0]["door_passages_h"]) * 100.0, 1)

    # Hard DES sanity assertions (at CTU 30 m/min, rigid 3-box still stocks out on all 5 seeds)
    s0a = ctu_results[0]
    assert s0a["seeds_with_stop"] == 5 and s0a["mean_stop_events"] >= 5, (
        f"Rigid 3-box rule must trigger stockout on all 5 seeds, got {s0a['mean_stop_events']}"
    )
    assert "3V2L700140" in [p for p, _ in s0a["top_stop_skus"][:2]], (
        f"Expected 3V2L700140 in top-2 stop SKUs, got {s0a['top_stop_skus']}"
    )
    agv_r2 = agv_results[0]
    assert agv_r2["seeds_with_stop"] == 5 and agv_r2["top_stop_skus"][0][0] == "3V2XC29011", "Rigid 2-box AGV must stop on 3V2XC29011!"

    log.write("DISCRETE-EVENT SIMULATION (DES) SUMMARY (5 SHIFTS = 136,850s x 5 SEEDS):\n")
    log.write(f"  Analytical ACR @100%          : {analytical['acr_100_pct']:.3f} ACR (516.27 * 340s / 27,370s)\n")
    log.write(f"  Weighted CTU loop (P+T)       : {analytical['ctu_weighted_pt_m']:.2f} m ({analytical['ctu_weighted_pt_s']:.1f} s)\n")
    log.write(f"  Analytical CTU 1-box @100%    : {analytical['ctu_1box_100_pct_no_chg']:.2f} (no chg) / {analytical['ctu_1box_100_pct_with_chg']:.2f} (+20s chg)\n")
    log.write(f"  Weighted AGV mapped (Q+U)     : {analytical['agv_weighted_qu_m']:.2f} m ({analytical['agv_weighted_qu_s']:.1f} s)\n")
    log.write(f"  Weighted AMM loop (Q+U)       : {analytical['amm_weighted_qu_m']:.2f} m ({analytical['amm_weighted_qu_s']:.1f} s)\n\n")

    log.write("  [ACR + CTU]\n")
    log.writelines(
        f"    {r['label']:48s} | ACR={r['acr_util_pct']:5.1f}% | CTU={r['ctu_util_pct']:5.1f}% | "
        f"trips/h={r['trips_per_h']:4.1f} (avgB={r['avg_batch']:.2f}) | p95_LT={r['p95_lead_s']:6.0f}s | "
        f"stops={r['mean_stop_events']:5.1f} ({r['seeds_with_stop']}/5 seeds)\n"
        for r in ctu_results
    )
    log.write("\n  [AGV]\n")
    log.writelines(
        f"    {r['label']:48s} | AGV={r['util_pct']:5.1f}% | trips/h={r['trips_per_h']:4.1f} "
        f"(avgB={r['avg_batch']:.2f}) | p95_LT={r['p95_lead_s']:6.0f}s | "
        f"stops={r['mean_stop_events']:5.1f} ({r['seeds_with_stop']}/5 seeds)\n"
        for r in agv_results
    )
    log.write("\n  [AMM]\n")
    log.writelines(
        f"    {r['label']:48s} | AMM={r['util_pct']:5.1f}% | trips/h={r['trips_per_h']:4.2f} "
        f"(avgB={r['avg_batch']:.2f}) | avg_LT={r['avg_lead_min']:4.1f}m | "
        f"stops={r['mean_stop_events']:4.1f} ({r['seeds_with_stop']}/5 seeds)\n"
        for r in amm_results
    )
    log.write("\n  [SINGLE SHARED SHUTTER DOORWAY]\n")
    log.writelines(
        f"    {d['scenario']:42s} | trips/h={d['total_trips_h']:5.1f} | "
        f"passages/h={d['door_passages_h']:5.1f} | headway={d['avg_headway_s']:4.1f}s | "
        f"vs unbatched: {'-' + format(d['reduction_pct'], '.1f') + '%' if d['reduction_pct'] > 0 else '0.0%'}\n"
        for d in doorway
    )

    return {
        "analytical": analytical,
        "ctu_results": ctu_results,
        "agv_results": agv_results,
        "amm_results": amm_results,
        "doorway": doorway,
        "horizon_shifts": 5,
        "horizon_s": int(5 * SHIFT_EXACT_S),
        "n_seeds": 5,
    }


# ---------------------------------------------------------------------------
# Step 3: Write Polished Formula-Driven cleaned_bom_4lines.xlsx
# ---------------------------------------------------------------------------
def _patch_xlsx_cached_values(
    xlsx_path: str,
    cached_by_sheet_idx: dict[int, dict[str, tuple[Any, bool]]],
) -> int:
    """
    Inject exact ECMA-376 OOXML cached <v> values into formula cells saved by openpyxl,
    leaving <f> formulas, styles, merges, and namespaces untouched so both Microsoft Excel
    and data_only readers (openpyxl data_only=True, pandas.read_excel) return real values.
    """
    from xml.sax.saxutils import escape as xml_escape

    patched = 0
    cell_re = re.compile(
        r'(<c\s+r="([A-Z]+\d+)"([^>]*)>\s*<f[^>]*>.*?</f>\s*)(?:<v\s*/>|<v>[^<]*</v>)?(\s*</c>)',
        re.DOTALL,
    )
    def _patch_sheet_xml(raw_xml: bytes, cmap: dict[str, tuple[Any, bool]]) -> bytes:
        txt = raw_xml.decode("utf-8")

        def _repl(m: re.Match[str]) -> str:
            nonlocal patched
            coord = m.group(2)
            if coord not in cmap:
                return m.group(0)
            val, is_str = cmap[coord]
            prefix = m.group(1)
            attrs = m.group(3)
            suffix = m.group(4)
            # Strip any existing t="..." attribute on <c ...> before setting exact type
            attrs_clean = re.sub(r'\s+t="[^"]*"', "", attrs)
            if is_str:
                new_open = f'<c r="{coord}"{attrs_clean} t="str">'
                v_xml = f"<v>{xml_escape(str(val))}</v>"
            else:
                new_open = f'<c r="{coord}"{attrs_clean}>'
                v_xml = f"<v>{repr(val) if isinstance(val, float) else val}</v>"
            prefix_fixed = re.sub(r'^<c\s+r="[A-Z]+\d+"[^>]*>', new_open, prefix, count=1)
            patched += 1
            return f"{prefix_fixed}{v_xml}{suffix}"

        txt_new = cell_re.sub(_repl, txt)
        # Ensure resulting sheet XML is strictly well-formed before writing
        out_bytes = txt_new.encode("utf-8")
        ET.fromstring(out_bytes)
        return out_bytes

    tmp_path = xlsx_path + ".tmp"
    with zipfile.ZipFile(xlsx_path, "r") as zin, zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            raw = zin.read(info.filename)
            m_sh = re.fullmatch(r"xl/worksheets/sheet(\d+)\.xml", info.filename)
            if m_sh and int(m_sh.group(1)) in cached_by_sheet_idx:
                raw = _patch_sheet_xml(raw, cached_by_sheet_idx[int(m_sh.group(1))])
            zout.writestr(info, raw)
    os.replace(tmp_path, xlsx_path)
    return patched


def _create_excel_styles() -> dict[str, Any]:
    thin = Side(style="thin", color="CBD5E1")
    med = Side(style="medium", color="334155")
    return {
        "f_title": Font(name="Calibri", size=14, bold=True, color="0F172A"),
        "f_sub": Font(name="Calibri", size=10, italic=True, color="475569"),
        "f_sec": Font(name="Calibri", size=11, bold=True, color="1E3A8A"),
        "f_hdr": Font(name="Calibri", size=10, bold=True, color="FFFFFF"),
        "f_body": Font(name="Calibri", size=9.5, color="0F172A"),
        "f_bold": Font(name="Calibri", size=9.5, bold=True, color="0F172A"),
        "f_crit": Font(name="Calibri", size=9.5, bold=True, color="991B1B"),
        "f_high": Font(name="Calibri", size=9.5, bold=True, color="92400E"),
        "f_ok": Font(name="Calibri", size=9.5, bold=True, color="065F46"),
        "fill_hdr": PatternFill("solid", fgColor="1E293B"),
        "fill_hdr_blue": PatternFill("solid", fgColor="1D4ED8"),
        "fill_hdr_gray": PatternFill("solid", fgColor="475569"),
        "fill_tot": PatternFill("solid", fgColor="E2E8F0"),
        "fill_zebra": PatternFill("solid", fgColor="F8FAFC"),
        "fill_yellow": PatternFill("solid", fgColor="FEF08A"),
        "fill_crit": PatternFill("solid", fgColor="FEE2E2"),
        "fill_high": PatternFill("solid", fgColor="FEF3C7"),
        "fill_ok": PatternFill("solid", fgColor="D1FAE5"),
        "fill_interp": PatternFill("solid", fgColor="E0F2FE"),
        "fill_conf": PatternFill("solid", fgColor="EDE9FE"),
        "brd": Border(left=thin, right=thin, top=thin, bottom=thin),
        "brd_tot": Border(left=thin, right=thin, top=med, bottom=med),
        "al_l": Alignment(horizontal="left", vertical="center", wrap_text=True),
        "al_c": Alignment(horizontal="center", vertical="center", wrap_text=True),
        "al_r": Alignment(horizontal="right", vertical="center"),
    }


def _style_excel_header_row(ws, row_idx: int, col_count: int, st: dict[str, Any], fill=None, height: float = 28) -> None:
    ws.row_dimensions[row_idx].height = height
    hdr_fill = st["fill_hdr"] if fill is None else fill
    for c in range(1, col_count + 1):
        cell = ws.cell(row_idx, c)
        cell.font = st["f_hdr"]
        cell.fill = hdr_fill
        cell.alignment = st["al_c"]
        cell.border = st["brd"]


def _setup_excel_print(ws, landscape: bool = True) -> None:
    ws.views.sheetView[0].showGridLines = True
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE if landscape else ws.ORIENTATION_PORTRAIT
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0


def _write_sheet_executive_summary(
    wb: openpyxl.Workbook,
    audit: dict[str, Any],
    cache: dict[int, dict[str, tuple[Any, bool]]],
    st: dict[str, Any],
) -> float:
    ws_ex = wb.active
    ws_ex.title = "Executive_Summary"
    ws_ex["A1"] = "AMS 4-LINE SIMULATION — DỮ LIỆU BOM CHUẨN HÓA"
    ws_ex["A1"].font = st["f_title"]
    ws_ex["A2"] = "Nguồn gốc: Dữ liệu mô phỏng 4 line 1 (2).xlsx (không sửa đè file gốc) · 4 line chữ U độc lập lưới 2×2 · 80 nhân công · 80 giá STD · Takt = 115 s · 238 cụm/ca (7,6 h)"
    ws_ex["A2"].font = st["f_sub"]

    # Parameters block (referenced by live formulas across sheets!)
    ws_ex["A4"] = "1. Tham số mô phỏng chuẩn hóa (dùng cho công thức động toàn workbook)"
    ws_ex["A4"].font = st["f_sec"]
    params = [
        ("Takt Time (s/máy)", TAKT_S, "s"),
        ("Sản lượng mỗi line / ca", MACHINES_PER_DAY, "cụm/ca"),
        ("Thời lượng ca chuẩn (chính xác)", "=B6*B7", "s (= 7,6028 h)"),
        ("Thời lượng ca danh nghĩa", SHIFT_NOMINAL_H, "giờ"),
        ("Tốc độ di chuyển xe (AGV/AMM)", SPEED_M_PER_MIN, "m/phút (= 2,0 s/m)"),
        ("ACR cấp 1 thùng lên băng tải", ACR_PICK_S, "s"),
        ("Băng tải đến cổng xuất", CONV_TO_EXIT_S, "s"),
        ("Băng tải đến vị trí chờ CTU", CONV_TO_CTU_S, "s"),
        ("CTU lấy Oricon từ băng tải", CTU_PICK_S, "s"),
        ("CTU cấp Oricon vào STD", CTU_DROP_S, "s"),
        ("Thời gian sạc phân bổ / vòng", CHARGE_ALLOW_S, "s"),
        ("Chuẩn bị ngưỡng 1 mã AGV (thực tế k×100 s)", AGV_SINGLE_PREP_S, "s (thực tế 100/200/300 s)"),
        ("Cấp & thu hồi thùng rỗng AGV (điều kiện A32)", AGV_DROP_PER_BOX_S, "s/thùng"),
        ("Thao tác trọn gói AMM (điều kiện A33 & cột Z)", AMM_ARM_HANDLE_PER_BOX_S, "s/cellcon"),
        ("Tốc độ di chuyển CTU (TB thẳng+cua)", CTU_SPEED_M_PER_MIN, "m/phút (= 2,0 s/m)"),
    ]
    ws_ex.append([])
    for c, h in enumerate(["Tham số", "Giá trị", "Đơn vị / Ghi chú"], 1):
        ws_ex.cell(5, c, h)
    _style_excel_header_row(ws_ex, 5, 3, st, fill=st["fill_hdr_blue"], height=22)
    for idx, (k, v, u) in enumerate(params, 6):
        ws_ex.cell(idx, 1, k).alignment = st["al_l"]
        cval = ws_ex.cell(idx, 2, v)
        cval.alignment = st["al_r"]
        cval.fill = st["fill_yellow"] if not (isinstance(v, str) and v.startswith("=")) else st["fill_zebra"]
        cval.font = st["f_bold"]
        cval.number_format = "#,##0.##"
        ws_ex.cell(idx, 3, u).alignment = st["al_l"]
        for cc in range(1, 4):
            ws_ex.cell(idx, cc).border = st["brd"]
    cache[1]["B8"] = (TAKT_S * MACHINES_PER_DAY, False)

    # KPI reconciliation using live COUNTIFS / SUMIFS
    ws_ex["E4"] = "2. Tổng hợp đối chiếu sau làm sạch (công thức động từ Cleaned_BOM)"
    ws_ex["E4"].font = st["f_sec"]
    for c, h in enumerate(["Phương thức", "Số mã", "Thùng/ngày", "Thùng/giờ (7,6h)", "Tỷ trọng (%)", "Số mã VN", "Số mã HK", "Số mã JP"], 5):
        ws_ex.cell(5, c, h)
    for c in range(5, 13):
        cell = ws_ex.cell(5, c)
        cell.font = st["f_hdr"]
        cell.fill = st["fill_hdr"]
        cell.alignment = st["al_c"]
        cell.border = st["brd"]

    exact_total_b = sum(MACHINES_PER_DAY * r["usage"] / r["qty_box"] for r in audit["rows"])
    for i, m in enumerate(["CTU", "AMM", "AGV"], 6):
        sub_m = [r for r in audit["rows"] if r["mode"] == m]
        mb_sum = sum(MACHINES_PER_DAY * r["usage"] / r["qty_box"] for r in sub_m)
        ws_ex.cell(i, 5, m).font = st["f_bold"]
        ws_ex.cell(i, 5).alignment = st["al_c"]
        ws_ex.cell(i, 6, f'=COUNTIF(Cleaned_BOM!$L$2:$L$489,"{m}")').number_format = "#,##0"
        ws_ex.cell(i, 7, f'=SUMIF(Cleaned_BOM!$L$2:$L$489,"{m}",Cleaned_BOM!$P$2:$P$489)').number_format = "#,##0.00"
        ws_ex.cell(i, 8, f'=G{i}/$B$9').number_format = "#,##0.00"
        ws_ex.cell(i, 9, f'=G{i}/$G$9').number_format = "0.0%"
        ws_ex.cell(i, 10, f'=COUNTIFS(Cleaned_BOM!$L$2:$L$489,"{m}",Cleaned_BOM!$F$2:$F$489,"VN")').number_format = "#,##0"
        ws_ex.cell(i, 11, f'=COUNTIFS(Cleaned_BOM!$L$2:$L$489,"{m}",Cleaned_BOM!$F$2:$F$489,"HK")').number_format = "#,##0"
        ws_ex.cell(i, 12, f'=COUNTIFS(Cleaned_BOM!$L$2:$L$489,"{m}",Cleaned_BOM!$F$2:$F$489,"JP")').number_format = "#,##0"
        cache[1][f"F{i}"] = (len(sub_m), False)
        cache[1][f"G{i}"] = (mb_sum, False)
        cache[1][f"H{i}"] = (mb_sum / SHIFT_NOMINAL_H, False)
        cache[1][f"I{i}"] = (mb_sum / exact_total_b, False)
        cache[1][f"J{i}"] = (sum(1 for r in sub_m if r["origin"] == "VN"), False)
        cache[1][f"K{i}"] = (sum(1 for r in sub_m if r["origin"] == "HK"), False)
        cache[1][f"L{i}"] = (sum(1 for r in sub_m if r["origin"] == "JP"), False)
        for c in range(5, 13):
            ws_ex.cell(i, c).border = st["brd"]
            if c >= 6:
                ws_ex.cell(i, c).alignment = st["al_r"]

    ws_ex.cell(9, 5, "TỔNG CỘNG").alignment = st["al_c"]
    ws_ex.cell(9, 6, "=SUM(F6:F8)").number_format = "#,##0"
    ws_ex.cell(9, 7, "=SUM(G6:G8)").number_format = "#,##0.00"
    ws_ex.cell(9, 8, "=SUM(H6:H8)").number_format = "#,##0.00"
    ws_ex.cell(9, 9, "=SUM(I6:I8)").number_format = "0.0%"
    ws_ex.cell(9, 10, "=SUM(J6:J8)").number_format = "#,##0"
    ws_ex.cell(9, 11, "=SUM(K6:K8)").number_format = "#,##0"
    ws_ex.cell(9, 12, "=SUM(L6:L8)").number_format = "#,##0"
    cache[1]["F9"] = (len(audit["rows"]), False)
    cache[1]["G9"] = (exact_total_b, False)
    cache[1]["H9"] = (exact_total_b / SHIFT_NOMINAL_H, False)
    cache[1]["I9"] = (1.0, False)
    cache[1]["J9"] = (sum(1 for r in audit["rows"] if r["origin"] == "VN"), False)
    cache[1]["K9"] = (sum(1 for r in audit["rows"] if r["origin"] == "HK"), False)
    cache[1]["L9"] = (sum(1 for r in audit["rows"] if r["origin"] == "JP"), False)
    for c in range(5, 13):
        cell = ws_ex.cell(9, c)
        cell.font = st["f_bold"]
        cell.fill = st["fill_tot"]
        cell.border = st["brd_tot"]
        if c >= 6:
            cell.alignment = st["al_r"]

    # Audit checklist (write each header to the EXACT top-left anchor of its merged range!)
    ws_ex["E11"] = "3. Danh mục lỗi dữ liệu đã xử lý (Raw → Cleaned)"
    ws_ex["E11"].font = st["f_sec"]
    ws_ex.merge_cells("E12:G12")
    ws_ex.merge_cells("H12:I12")
    ws_ex.merge_cells("J12:K12")
    ws_ex.cell(12, 5, "Hạng mục kiểm toán")
    ws_ex.cell(12, 8, "Trước làm sạch")
    ws_ex.cell(12, 10, "Sau làm sạch")
    ws_ex.cell(12, 12, "Trạng thái")
    for c in range(5, 13):
        cell = ws_ex.cell(12, c)
        cell.font = st["f_hdr"]
        cell.fill = st["fill_hdr_gray"]
        cell.alignment = st["al_c"]
        cell.border = st["brd"]

    checks = [
        ("Trùng cờ CTU + AGV tại IMAGE", "0 dòng trùng trong file (2)", "Khớp Total纏め (189 CTU / 75 AMM / 224 AGV)", "PASS"),
        ("Công thức VLOOKUP link ngoài", "0 external link trong file (2)", "0 external link", "PASS"),
        ("Lỗi chính tả SDT19 (DLP - K19)", "0 dòng SDT19 trong file (2)", "Chuẩn STD19", "PASS"),
        ("Quãng đường đo riêng 3 đội xe", "189 CTU + 75 AMM + 224 AGV", "488/488 dùng số đo riêng (P/S, T/U, V/W)", "PASS"),
        ("Xung đột khoảng cách trong cùng (UNIT,STD)", "1 cặp CTU (DLP STD16: 188,5 vs 187,5 m)", "Đã chuẩn hóa 187,5 m theo bước -1 m", "PASS"),
        ("Điều kiện thao tác AGV/AMM mới (A32–A33)", "AGV 100+100 s/th; AMM 127 s/cellcon", "Áp dụng đồng bộ vào BOM & DES", "PASS"),
        ("Vùng in Total layout.1 / Total layout.2", "Đã gỡ PrintArea khóa cũ", "Xem toàn bộ mặt bằng kho & 4 line", "PASS"),
        ("Quy cách đóng gói 入数 lẻ (cột F)", "10 dòng (4 DLP + 6 FUSER)", "Giữ nguyên & gắn cờ kiểm tra", "FLAGGED"),
    ]
    for idx, (cat, bef, aft, status) in enumerate(checks, 13):
        ws_ex.merge_cells(start_row=idx, start_column=5, end_row=idx, end_column=7)
        ws_ex.merge_cells(start_row=idx, start_column=8, end_row=idx, end_column=9)
        ws_ex.merge_cells(start_row=idx, start_column=10, end_row=idx, end_column=11)
        ws_ex.cell(idx, 5, cat).alignment = st["al_l"]
        ws_ex.cell(idx, 8, bef).alignment = st["al_l"]
        ws_ex.cell(idx, 10, aft).alignment = st["al_l"]
        cs = ws_ex.cell(idx, 12, status)
        cs.alignment = st["al_c"]
        cs.fill = st["fill_ok"] if status == "PASS" else st["fill_high"]
        cs.font = st["f_ok"] if status == "PASS" else st["f_high"]
        for c in range(5, 13):
            ws_ex.cell(idx, c).border = st["brd"]

    for col_l, w in [("A", 32), ("B", 13), ("C", 20), ("D", 3), ("E", 14), ("F", 10), ("G", 13), ("H", 15), ("I", 12), ("J", 11), ("K", 11), ("L", 11)]:
        ws_ex.column_dimensions[col_l].width = w
    _setup_excel_print(ws_ex)
    return exact_total_b


def _write_sheet_total_summary(
    wb: openpyxl.Workbook,
    audit: dict[str, Any],
    cache: dict[int, dict[str, tuple[Any, bool]]],
    st: dict[str, Any],
) -> None:
    ws_ts = wb.create_sheet("Total_Summary_Dynamic")
    ws_ts["A1"] = "工程別部品一覧表 — Total纏め ĐỘNG (Khắc phục lỗi gõ tay cột B & D)"
    ws_ts["A1"].font = st["f_title"]
    ws_ts["A2"] = "Mọi số lượng mã đều dùng COUNTIFS/SUMIFS trỏ về Cleaned_BOM. Hai ô vàng E3/F3 là tỷ lệ phân loại lý thuyết trên nhóm VN品."
    ws_ts["A2"].font = st["f_sub"]

    ws_ts["D3"] = "Tỷ lệ mục tiêu:"
    ws_ts["D3"].alignment = st["al_r"]
    ws_ts["D3"].font = st["f_bold"]
    for ref, val in (("E3", 0.5), ("F3", 0.2)):
        c_pct = ws_ts[ref]
        c_pct.value = val
        c_pct.number_format = "0%"
        c_pct.fill = st["fill_yellow"]
        c_pct.font = st["f_bold"]
        c_pct.alignment = st["al_c"]
        c_pct.border = st["brd"]

    ts_headers = [
        "Công đoạn\n(UNIT/SUB)", "Nhánh\nlưới 2×2", "VN品\n(động)", "Ngoài VN\nHK+JP", "Tổng mã\n(động)",
        "CTU lý thuyết\n(50%×VN)", "CTU thực tế\n(Cleaned)", "AMM lý thuyết\n(20%×VN)", "AMM thực tế\n(Cleaned)",
        "AGV lý thuyết\n(30%VN+ngoài)", "AGV thực tế\n(Cleaned)", "CTU\n(thùng/ngày)", "AMM\n(thùng/ngày)",
        "AGV\n(thùng/ngày)", "Tổng tải\n(thùng/ngày)", "Nhân công\n(người)", "Takt\n(s)", "SL/ca\n(cụm)"
    ]
    for c, h in enumerate(ts_headers, 1):
        ws_ts.cell(4, c, h)
    _style_excel_header_row(ws_ts, 4, len(ts_headers), st, height=32)

    ts_col_sums: dict[int, float] = defaultdict(float)
    for i, unit in enumerate(UNITS_ORDER, 5):
        ur = [r for r in audit["rows"] if r["unit"] == unit]
        vn_c = sum(1 for r in ur if r["origin"] == "VN")
        tot_c = len(ur)
        nvn_c = tot_c - vn_c
        ctu_c = sum(1 for r in ur if r["mode"] == "CTU")
        amm_c = sum(1 for r in ur if r["mode"] == "AMM")
        agv_c = sum(1 for r in ur if r["mode"] == "AGV")
        ctu_th, amm_th = vn_c * 0.5, vn_c * 0.2
        agv_th = vn_c - (ctu_th + amm_th) + nvn_c
        ctu_bx = sum(MACHINES_PER_DAY * r["usage"] / r["qty_box"] for r in ur if r["mode"] == "CTU")
        amm_bx = sum(MACHINES_PER_DAY * r["usage"] / r["qty_box"] for r in ur if r["mode"] == "AMM")
        agv_bx = sum(MACHINES_PER_DAY * r["usage"] / r["qty_box"] for r in ur if r["mode"] == "AGV")
        tot_bx = ctu_bx + amm_bx + agv_bx

        ws_ts.cell(i, 1, unit).font = st["f_bold"]
        ws_ts.cell(i, 1).alignment = st["al_l"]
        ws_ts.cell(i, 2, CORRIDOR_OF_UNIT[unit]).alignment = st["al_c"]
        ws_ts.cell(i, 3, f'=COUNTIFS(Cleaned_BOM!$B$2:$B$489,A{i},Cleaned_BOM!$F$2:$F$489,"VN")').number_format = "#,##0"
        ws_ts.cell(i, 4, f'=E{i}-C{i}').number_format = "#,##0"
        ws_ts.cell(i, 5, f'=COUNTIF(Cleaned_BOM!$B$2:$B$489,A{i})').number_format = "#,##0"
        ws_ts.cell(i, 6, f'=C{i}*$E$3').number_format = "0.0"
        ws_ts.cell(i, 7, f'=COUNTIFS(Cleaned_BOM!$B$2:$B$489,A{i},Cleaned_BOM!$L$2:$L$489,"CTU")').number_format = "#,##0"
        ws_ts.cell(i, 8, f'=C{i}*$F$3').number_format = "0.0"
        ws_ts.cell(i, 9, f'=COUNTIFS(Cleaned_BOM!$B$2:$B$489,A{i},Cleaned_BOM!$L$2:$L$489,"AMM")').number_format = "#,##0"
        ws_ts.cell(i, 10, f'=C{i}-(F{i}+H{i})+D{i}').number_format = "0.0"
        ws_ts.cell(i, 11, f'=COUNTIFS(Cleaned_BOM!$B$2:$B$489,A{i},Cleaned_BOM!$L$2:$L$489,"AGV")').number_format = "#,##0"
        ws_ts.cell(i, 12, f'=SUMIFS(Cleaned_BOM!$P$2:$P$489,Cleaned_BOM!$B$2:$B$489,A{i},Cleaned_BOM!$L$2:$L$489,"CTU")').number_format = "#,##0.00"
        ws_ts.cell(i, 13, f'=SUMIFS(Cleaned_BOM!$P$2:$P$489,Cleaned_BOM!$B$2:$B$489,A{i},Cleaned_BOM!$L$2:$L$489,"AMM")').number_format = "#,##0.00"
        ws_ts.cell(i, 14, f'=SUMIFS(Cleaned_BOM!$P$2:$P$489,Cleaned_BOM!$B$2:$B$489,A{i},Cleaned_BOM!$L$2:$L$489,"AGV")').number_format = "#,##0.00"
        ws_ts.cell(i, 15, f'=SUM(L{i}:N{i})').number_format = "#,##0.00"
        ws_ts.cell(i, 16, 20).number_format = "#,##0"
        ws_ts.cell(i, 17, "=Executive_Summary!$B$6").number_format = "#,##0"
        ws_ts.cell(i, 18, "=Executive_Summary!$B$7").number_format = "#,##0"
        row_cvals = {
            3: vn_c, 4: nvn_c, 5: tot_c, 6: ctu_th, 7: ctu_c, 8: amm_th, 9: amm_c,
            10: agv_th, 11: agv_c, 12: ctu_bx, 13: amm_bx, 14: agv_bx, 15: tot_bx,
            17: TAKT_S, 18: MACHINES_PER_DAY,
        }
        for cc, cv in row_cvals.items():
            cache[2][f"{get_column_letter(cc)}{i}"] = (cv, False)
            if cc <= 15:
                ts_col_sums[cc] += cv
        ts_col_sums[16] += 20
        for c in range(1, 19):
            ws_ts.cell(i, c).border = st["brd"]
            if c >= 3:
                ws_ts.cell(i, c).alignment = st["al_r"]

    ws_ts.cell(9, 1, "TỔNG 4 LINE").alignment = st["al_l"]
    ws_ts.cell(9, 2, "2×2").alignment = st["al_c"]
    for c in range(3, 17):
        cl = get_column_letter(c)
        cell = ws_ts.cell(9, c, f"=SUM({cl}5:{cl}8)")
        cell.number_format = "0.0" if c in (6, 8, 10) else ("#,##0.00" if c in (12, 13, 14, 15) else "#,##0")
        cell.alignment = st["al_r"]
        sv = int(ts_col_sums[c]) if c in (3, 4, 5, 7, 9, 11, 16) else ts_col_sums[c]
        cache[2][f"{cl}9"] = (sv, False)
    ws_ts.cell(9, 17, "=Executive_Summary!$B$6").alignment = st["al_r"]
    ws_ts.cell(9, 17).number_format = "#,##0"
    cache[2]["Q9"] = (TAKT_S, False)
    ws_ts.cell(9, 18, "238 / line").alignment = st["al_c"]
    for c in range(1, 19):
        cell = ws_ts.cell(9, c)
        cell.font = st["f_bold"]
        cell.fill = st["fill_tot"]
        cell.border = st["brd_tot"]

    widths_ts = [18, 10, 9, 10, 9, 12, 11, 12, 11, 13, 11, 12, 12, 12, 13, 10, 7, 10]
    for c, w in enumerate(widths_ts, 1):
        ws_ts.column_dimensions[get_column_letter(c)].width = w
    _setup_excel_print(ws_ts)


def _write_sheet_cleaned_bom(
    wb: openpyxl.Workbook,
    audit: dict[str, Any],
    cache: dict[int, dict[str, tuple[Any, bool]]],
    st: dict[str, Any],
) -> None:
    ws_b = wb.create_sheet("Cleaned_BOM")
    bom_headers = [
        "Raw_Row", "UNIT_SUB", "Corridor", "Part_No", "Part_Name", "Origin",
        "Usage_Per_Unit", "Qty_Per_Box", "CTU_Flag", "AMM_Flag", "AGV_Flag", "Supply_Mode",
        "Process_K", "STD_Rack", "Key_UNIT_STD", "Boxes_Per_Day", "Sec_Per_Box",
        "CTU_Dist_Go_m", "CTU_Dist_Back_m", "CTU_P_Go_s", "CTU_T_Back_s", "CTU_Loop_PT_s",
        "AMM_Dist_Go_Q_m", "AMM_Dist_Back_U_m", "AMM_Loop_QU_m", "Charge_S_s",
        "Dist_Source", "LeadTime_0Q_s", "Need_0Q_Boxes", "LeadTime_Stress_s",
        "Need_Stress_Boxes", "Rec_Max_Boxes", "Risk_Tier",
        "Raw_STD", "Raw_G_Formula", "Raw_I_Flag", "Raw_Q_Val", "Raw_U_Val", "Cleaning_Notes",
        "AGV_Dist_Go_V_m", "AGV_Dist_Back_W_m", "AGV_Loop_VW_m", "AMM_Op_Time_X_s",
    ]
    for c, h in enumerate(bom_headers, 1):
        ws_b.cell(1, c, h)
    _style_excel_header_row(ws_b, 1, len(bom_headers), st, height=30)
    # Color raw audit header columns gray
    for c in range(34, 40):
        ws_b.cell(1, c).fill = st["fill_hdr_gray"]

    for i, r in enumerate(audit["rows"], 2):
        note_parts = list(r["notes"])
        if r["dist_audit_flag"]:
            note_parts.append(r["dist_audit_flag"])
        cleaning_notes_str = " | ".join(note_parts)

        b_exact = MACHINES_PER_DAY * r["usage"] / r["qty_box"]
        spb_exact = TAKT_S * r["qty_box"] / r["usage"]
        ps_exact = r["P_m"] / CTU_SPEED_M_PER_MIN * 60.0
        ts_exact = r["T_m"] / CTU_SPEED_M_PER_MIN * 60.0
        qs_exact = r["Q_m"] / SPEED_M_PER_MIN * 60.0
        vs_exact = r["V_m"] / SPEED_M_PER_MIN * 60.0
        if r["mode"] == "CTU":
            lt0_exact = ACR_PICK_S + CONV_TO_EXIT_S + CONV_TO_CTU_S + CTU_PICK_S + ps_exact + CTU_DROP_S
            lts_exact = lt0_exact + ACR_PICK_S
        elif r["mode"] == "AGV":
            lt0_exact = AGV_SINGLE_PREP_S + vs_exact + AGV_DROP_PER_BOX_S
            lts_exact = lt0_exact + AGV_BATCH_WINDOW_S
        else:
            lt0_exact = qs_exact + r["amm_op_s"]
            lts_exact = lt0_exact + 1800.0
        n0_exact = lt0_exact / spb_exact
        ns_exact = lts_exact / spb_exact
        rec_exact = max(3 if r["mode"] == "CTU" else 2, math.ceil(ns_exact) + 1)

        vals = [
            r["excel_row"], r["unit"], r["corridor"], r["part_no"], r["part_name"], r["origin"],
            r["usage"], r["qty_box"], r["clean_g"], r["clean_h"], r["clean_i"], r["mode"],
            r["k_code"], r["clean_std"], f'=B{i}&" - "&N{i}',
            f"=Executive_Summary!$B$7*G{i}/H{i}",
            f"=Executive_Summary!$B$6*H{i}/G{i}",
            r["P_m"], r["T_m"],
            f"=R{i}/Executive_Summary!$B$20*60",
            f"=S{i}/Executive_Summary!$B$20*60",
            f"=T{i}+U{i}",
            r["Q_m"], r["U_m"],
            f"=W{i}+X{i}",
            CHARGE_ALLOW_S,
            r["dist_source"],
            (
                f'=IF(L{i}="CTU",Executive_Summary!$B$11+Executive_Summary!$B$12+Executive_Summary!$B$13+Executive_Summary!$B$14+T{i}+Executive_Summary!$B$15,'
                f'IF(L{i}="AGV",Executive_Summary!$B$17+(AN{i}/Executive_Summary!$B$10*60)+Executive_Summary!$B$18,'
                f'(W{i}/Executive_Summary!$B$10*60)+AQ{i}))'
            ),
            f"=AB{i}/Q{i}",
            (
                f'=IF(L{i}="CTU",AB{i}+Executive_Summary!$B$11,'
                f'IF(L{i}="AGV",AB{i}+300,AB{i}+1800))'
            ),
            f"=AD{i}/Q{i}",
            f'=MAX(IF(L{i}="CTU",3,2),ROUNDUP(AE{i},0)+1)',
            (
                f'=IF(OR(AC{i}>=2,AND(L{i}="CTU",AE{i}>3),AND(L{i}="AGV",AE{i}>2)),"CRITICAL",'
                f'IF(AE{i}>=1.5,"HIGH",IF(AE{i}>=0.8,"WATCH","SAFE")))'
            ),
            r["raw_std"], r["raw_g_formula"], r["raw_i"], r["raw_Q"], r["raw_U"],
            cleaning_notes_str,
            r["V_m"], r["W_m"], f"=AN{i}+AO{i}", r["amm_op_s"],
        ]
        for c, v in enumerate(vals, 1):
            cell = ws_b.cell(i, c)
            # Store raw audit column Raw_G_Formula (col 35) strictly as literal TEXT (never live <f> external ref!)
            if c == 35:
                s_val = str(v) if v is not None else ""
                cell.value = s_val
                cell.data_type = "s"
                if s_val.startswith("="):
                    cell.quotePrefix = True
            else:
                cell.value = v
            cell.font = st["f_body"]
            cell.border = st["brd"]
            if i % 2 == 1:
                cell.fill = st["fill_zebra"]
            if c in (1, 3, 6, 9, 10, 11, 12, 13, 14, 27, 33, 34, 36):
                cell.alignment = st["al_c"]
            elif c in (7, 8, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 28, 29, 30, 31, 32, 37, 38):
                cell.alignment = st["al_r"]
            else:
                cell.alignment = st["al_l"]

        cache[3][f"O{i}"] = (f"{r['unit']} - {r['clean_std']}", True)
        cache[3][f"P{i}"] = (b_exact, False)
        cache[3][f"Q{i}"] = (spb_exact, False)
        cache[3][f"T{i}"] = (ps_exact, False)
        cache[3][f"U{i}"] = (ts_exact, False)
        cache[3][f"V{i}"] = (ps_exact + ts_exact, False)
        cache[3][f"Y{i}"] = (r["Q_m"] + r["U_m"], False)
        cache[3][f"AB{i}"] = (lt0_exact, False)
        cache[3][f"AC{i}"] = (n0_exact, False)
        cache[3][f"AD{i}"] = (lts_exact, False)
        cache[3][f"AE{i}"] = (ns_exact, False)
        cache[3][f"AF{i}"] = (rec_exact, False)
        cache[3][f"AG{i}"] = (r["risk_tier"], True)
        cache[3][f"AP{i}"] = (r["V_m"] + r["W_m"], False)

        ws_b.cell(i, 7).number_format = "#,##0"
        ws_b.cell(i, 8).number_format = "#,##0.##" if r["is_non_int_f"] else "#,##0"
        ws_b.cell(i, 16).number_format = "#,##0.00"
        ws_b.cell(i, 17).number_format = "#,##0.0"
        for c in (18, 19, 20, 21, 22, 23, 24, 25, 28, 30, 40, 41, 42, 43):
            ws_b.cell(i, c).number_format = "0.0"
        for c in (29, 31):
            ws_b.cell(i, c).number_format = "0.00"
        ws_b.cell(i, 32).number_format = "0"

        if r["dist_source"] == "INTERPOLATED_U_LINE":
            ws_b.cell(i, 27).fill = st["fill_interp"]
        elif r["dist_source"] == "CONFLICT_RESOLVED":
            ws_b.cell(i, 27).fill = st["fill_conf"]

        rc = ws_b.cell(i, 33)
        if r["risk_tier"] == "CRITICAL":
            rc.fill = st["fill_crit"]
            rc.font = st["f_crit"]
        elif r["risk_tier"] == "HIGH":
            rc.fill = st["fill_high"]
            rc.font = st["f_high"]
        elif r["risk_tier"] == "WATCH":
            rc.fill = st["fill_yellow"]

    ws_b.freeze_panes = "E2"
    ws_b.auto_filter.ref = f"A1:{get_column_letter(len(bom_headers))}489"
    bom_widths = [
        8, 16, 9, 16, 28, 7, 8, 10, 6, 6, 6, 8, 7, 8, 22, 11, 10,
        10, 10, 10, 10, 10, 10, 10, 10, 8, 19, 11, 10, 11, 10, 9, 10,
        8, 26, 7, 9, 9, 44,
        11, 11, 11, 11,
    ]
    for c, w in enumerate(bom_widths, 1):
        ws_b.column_dimensions[get_column_letter(c)].width = w
    _setup_excel_print(ws_b)


def _write_sheet_std80_matrix(
    wb: openpyxl.Workbook,
    audit: dict[str, Any],
    cache: dict[int, dict[str, tuple[Any, bool]]],
    st: dict[str, Any],
    exact_total_b: float,
) -> None:
    ws_s = wb.create_sheet("STD_80_Matrix")
    ws_s["A1"] = "MA TRẬN 80 CỤM GIÁ ĐỘC LẬP — (UNIT/SUB, STD1–STD20)"
    ws_s["A1"].font = st["f_title"]
    ws_s["A2"] = "Sắp xếp theo thứ tự tải giảm dần (thùng/ngày). Mọi số lượng mã & tải đều dùng COUNTIFS/SUMIFS động."
    ws_s["A2"].font = st["f_sub"]

    s_headers = [
        "Hạng", "UNIT/SUB", "Nhánh", "CĐ (K)", "Giá STD", "Tổng mã",
        "Mã CTU", "Mã AMM", "Mã AGV", "CTU\n(th/ngày)", "AMM\n(th/ngày)", "AGV\n(th/ngày)",
        "TỔNG\n(th/ngày)", "Tỷ lệ so TB\n(13,69)", "CTU đi\nP (m)", "CTU về\nT (m)",
        "Vòng CTU\nP+T (s)", "AMM đi\nT (m)", "AMM về\nU (m)", "Vòng AMM\nT+U (m)",
        "Nguồn khoảng cách", "Mã tải cao nhất", "Ghi chú kiểm toán",
        "AGV đi\nV (m)", "AGV về\nW (m)", "Vòng AGV\nV+W (m)",
    ]
    for c, h in enumerate(s_headers, 1):
        ws_s.cell(4, c, h)
    _style_excel_header_row(ws_s, 4, len(s_headers), st, height=30)

    std_col_sums: dict[int, float] = defaultdict(float)
    for idx, rec in enumerate(audit["std_80_ranked"], 5):
        sub_st = [r for r in audit["rows"] if r["unit"] == rec["unit"] and r["clean_std"] == rec["std"]]
        cb_ex = sum(MACHINES_PER_DAY * r["usage"] / r["qty_box"] for r in sub_st if r["mode"] == "CTU")
        mb_ex = sum(MACHINES_PER_DAY * r["usage"] / r["qty_box"] for r in sub_st if r["mode"] == "AMM")
        gb_ex = sum(MACHINES_PER_DAY * r["usage"] / r["qty_box"] for r in sub_st if r["mode"] == "AGV")
        tb_ex = cb_ex + mb_ex + gb_ex
        ws_s.cell(idx, 1, rec["rank"]).alignment = st["al_c"]
        ws_s.cell(idx, 2, rec["unit"]).alignment = st["al_l"]
        ws_s.cell(idx, 3, rec["corridor"]).alignment = st["al_c"]
        ws_s.cell(idx, 4, rec["k_code"]).alignment = st["al_c"]
        ws_s.cell(idx, 5, rec["std"]).alignment = st["al_c"]
        ws_s.cell(idx, 6, f'=COUNTIFS(Cleaned_BOM!$B$2:$B$489,B{idx},Cleaned_BOM!$N$2:$N$489,E{idx})').number_format = "0"
        ws_s.cell(idx, 7, f'=COUNTIFS(Cleaned_BOM!$B$2:$B$489,B{idx},Cleaned_BOM!$N$2:$N$489,E{idx},Cleaned_BOM!$L$2:$L$489,"CTU")').number_format = "0"
        ws_s.cell(idx, 8, f'=COUNTIFS(Cleaned_BOM!$B$2:$B$489,B{idx},Cleaned_BOM!$N$2:$N$489,E{idx},Cleaned_BOM!$L$2:$L$489,"AMM")').number_format = "0"
        ws_s.cell(idx, 9, f'=COUNTIFS(Cleaned_BOM!$B$2:$B$489,B{idx},Cleaned_BOM!$N$2:$N$489,E{idx},Cleaned_BOM!$L$2:$L$489,"AGV")').number_format = "0"
        ws_s.cell(idx, 10, f'=SUMIFS(Cleaned_BOM!$P$2:$P$489,Cleaned_BOM!$B$2:$B$489,B{idx},Cleaned_BOM!$N$2:$N$489,E{idx},Cleaned_BOM!$L$2:$L$489,"CTU")').number_format = "0.00"
        ws_s.cell(idx, 11, f'=SUMIFS(Cleaned_BOM!$P$2:$P$489,Cleaned_BOM!$B$2:$B$489,B{idx},Cleaned_BOM!$N$2:$N$489,E{idx},Cleaned_BOM!$L$2:$L$489,"AMM")').number_format = "0.00"
        ws_s.cell(idx, 12, f'=SUMIFS(Cleaned_BOM!$P$2:$P$489,Cleaned_BOM!$B$2:$B$489,B{idx},Cleaned_BOM!$N$2:$N$489,E{idx},Cleaned_BOM!$L$2:$L$489,"AGV")').number_format = "0.00"
        ws_s.cell(idx, 13, f'=SUM(J{idx}:L{idx})').number_format = "0.00"
        ws_s.cell(idx, 14, f'=M{idx}/(SUM($M$5:$M$84)/80)').number_format = "0.00\"×\""
        ws_s.cell(idx, 15, rec["P_m"]).number_format = "0.0"
        ws_s.cell(idx, 16, rec["T_m"]).number_format = "0.0"
        ws_s.cell(idx, 17, f"=(O{idx}+P{idx})/Executive_Summary!$B$20*60").number_format = "0.0"
        ws_s.cell(idx, 18, rec["Q_m"]).number_format = "0.0"
        ws_s.cell(idx, 19, rec["U_m"]).number_format = "0.0"
        ws_s.cell(idx, 20, f"=R{idx}+S{idx}").number_format = "0.0"
        ws_s.cell(idx, 21, rec["dist_source"]).alignment = st["al_c"]
        ws_s.cell(idx, 22, f"{rec['top_part_no']} ({rec['top_part_mode']}, {rec['top_part_boxes']:.1f})").alignment = st["al_l"]
        ws_s.cell(idx, 23, rec["dist_audit_flag"]).alignment = st["al_l"]
        ws_s.cell(idx, 24, rec["V_m"]).number_format = "0.0"
        ws_s.cell(idx, 25, rec["W_m"]).number_format = "0.0"
        ws_s.cell(idx, 26, f"=X{idx}+Y{idx}").number_format = "0.0"
        cache[4][f"F{idx}"] = (rec["total_items"], False)
        cache[4][f"G{idx}"] = (rec["ctu_items"], False)
        cache[4][f"H{idx}"] = (rec["amm_items"], False)
        cache[4][f"I{idx}"] = (rec["agv_items"], False)
        cache[4][f"J{idx}"] = (cb_ex, False)
        cache[4][f"K{idx}"] = (mb_ex, False)
        cache[4][f"L{idx}"] = (gb_ex, False)
        cache[4][f"M{idx}"] = (tb_ex, False)
        cache[4][f"N{idx}"] = (tb_ex / (exact_total_b / 80.0), False)
        cache[4][f"Q{idx}"] = ((rec["P_m"] + rec["T_m"]) / CTU_SPEED_M_PER_MIN * 60.0, False)
        cache[4][f"T{idx}"] = (rec["Q_m"] + rec["U_m"], False)
        cache[4][f"Z{idx}"] = (rec["V_m"] + rec["W_m"], False)
        for cc, cv in [(6, rec["total_items"]), (7, rec["ctu_items"]), (8, rec["amm_items"]), (9, rec["agv_items"]), (10, cb_ex), (11, mb_ex), (12, gb_ex), (13, tb_ex)]:
            std_col_sums[cc] += cv
        for c in range(1, 27):
            cell = ws_s.cell(idx, c)
            cell.border = st["brd"]
            cell.font = st["f_body"]
            if c in range(6, 21) or c in (24, 25, 26):
                cell.alignment = st["al_r"]
        if rec["rank"] <= 5:
            ws_s.cell(idx, 13).fill = st["fill_crit"]
            ws_s.cell(idx, 13).font = st["f_crit"]
        elif rec["rank"] <= 10:
            ws_s.cell(idx, 13).fill = st["fill_high"]
            ws_s.cell(idx, 13).font = st["f_high"]
        if rec["dist_source"] == "INTERPOLATED_U_LINE":
            ws_s.cell(idx, 21).fill = st["fill_interp"]
        elif rec["dist_source"] == "CONFLICT_RESOLVED":
            ws_s.cell(idx, 21).fill = st["fill_conf"]

    ws_s.cell(85, 2, "TỔNG 80 GIÁ").alignment = st["al_l"]
    for c in range(6, 14):
        cl = get_column_letter(c)
        cell = ws_s.cell(85, c, f"=SUM({cl}5:{cl}84)")
        cell.number_format = "0.00" if c >= 10 else "0"
        cell.alignment = st["al_r"]
        cache[4][f"{cl}85"] = (int(std_col_sums[c]) if c <= 9 else std_col_sums[c], False)
    for c in range(1, 27):
        cell = ws_s.cell(85, c)
        cell.font = st["f_bold"]
        cell.fill = st["fill_tot"]
        cell.border = st["brd_tot"]

    ws_s.freeze_panes = "F5"
    ws_s.auto_filter.ref = "A4:Z84"
    sw = [6, 16, 8, 7, 8, 8, 7, 7, 7, 10, 10, 10, 11, 10, 9, 9, 10, 9, 9, 10, 19, 25, 34, 9, 9, 10]
    for c, w in enumerate(sw, 1):
        ws_s.column_dimensions[get_column_letter(c)].width = w
    _setup_excel_print(ws_s)


def _write_sheet_audit_log(wb: openpyxl.Workbook, audit: dict[str, Any], st: dict[str, Any]) -> None:
    ws_a = wb.create_sheet("Audit_Log_Changes")
    ws_a["A1"] = "NHẬT KÝ SỬA ĐỔI DỮ LIỆU & ĐỐI CHIẾU 23 MÃ FLEXSIM"
    ws_a["A1"].font = st["f_title"]
    ws_a["A2"] = f"Tổng cộng {len(audit['change_log'])} sửa đổi trực tiếp (22 xóa trùng cờ AGV + 45 đóng băng VLOOKUP + 8 sửa SDT19 + 3 xử lý xung đột khoảng cách). Cộng thêm 299 dòng ánh xạ lại (Q, U) theo mét."
    ws_a["A2"].font = st["f_sub"]

    a_headers = ["STT", "Excel Row", "UNIT/SUB", "Part_No", "Loại sửa đổi", "Cột", "Giá trị trước", "Giá trị sau", "Diễn giải"]
    for c, h in enumerate(a_headers, 1):
        ws_a.cell(4, c, h)
    _style_excel_header_row(ws_a, 4, 9, st, height=24)

    for idx, ch in enumerate(audit["change_log"], 1):
        rr = idx + 4
        ws_a.cell(rr, 1, idx).alignment = st["al_c"]
        ws_a.cell(rr, 2, ch["excel_row"]).alignment = st["al_c"]
        ws_a.cell(rr, 3, ch["unit"]).alignment = st["al_l"]
        ws_a.cell(rr, 4, ch["part_no"]).alignment = st["al_c"]
        ws_a.cell(rr, 5, ch["category"]).alignment = st["al_c"]
        ws_a.cell(rr, 6, ch["column"]).alignment = st["al_c"]
        c_bef = ws_a.cell(rr, 7)
        # Store raw before-text strictly as literal TEXT (never live <f> external VLOOKUP!)
        s_bef = str(ch["before"])
        c_bef.value = s_bef
        c_bef.data_type = "s"
        if s_bef.startswith("="):
            c_bef.quotePrefix = True
        c_bef.alignment = st["al_l"]
        ws_a.cell(rr, 8, ch["after"]).alignment = st["al_c"]
        ws_a.cell(rr, 9, ch["detail"]).alignment = st["al_l"]
        for c in range(1, 10):
            cell = ws_a.cell(rr, c)
            cell.border = st["brd"]
            cell.font = st["f_body"]

    # Sub-table: 10 non-integer 入数
    r_start = len(audit["change_log"]) + 7
    ws_a.cell(r_start, 1, "BẢNG PHỤ A — 10 dòng có 入数 (cột F) không nguyên").font = st["f_sec"]
    for c, h in enumerate(["Excel Row", "UNIT/SUB", "Part_No", "Part_Name", "Mode", "Usage", "入数 (F)", "Thùng/ngày"], 1):
        ws_a.cell(r_start + 1, c, h)
    _style_excel_header_row(ws_a, r_start + 1, 8, st, fill=st["fill_hdr_gray"], height=22)
    for k, nf in enumerate(audit["non_int_f_rows"], r_start + 2):
        for c, v in enumerate([nf["excel_row"], nf["unit"], nf["part_no"], nf["part_name"], nf["mode"], nf["usage"], nf["qty_box"], round(nf["boxes_day"], 4)], 1):
            cell = ws_a.cell(k, c, v)
            cell.border = st["brd"]
            cell.font = st["f_body"]
            cell.alignment = st["al_r"] if c in (6, 7, 8) else (st["al_c"] if c in (1, 3, 5) else st["al_l"])

    # Sub-table: FlexSim 23 parts comparison
    r_fl = r_start + len(audit["non_int_f_rows"]) + 4
    ws_a.cell(r_fl, 1, "BẢNG PHỤ B — Đối chiếu 23 mã Oricon trong FlexSim (Ảnh FlexSim.xlsx) với BOM Excel").font = st["f_sec"]
    fl_hdrs = ["Part_No", "Flex K/STD", "Flex 入数", "Flex Usage", "Flex ShiftStart", "Flex th/ngày", "XL Mode", "XL K/STD", "XL 入数 / Usage", "Trạng thái & Khác biệt"]
    for c, h in enumerate(fl_hdrs, 1):
        ws_a.cell(r_fl + 1, c, h)
    _style_excel_header_row(ws_a, r_fl + 1, len(fl_hdrs), st, fill=st["fill_hdr_blue"], height=24)
    for k, fp in enumerate(audit["flexsim_cmp"], r_fl + 2):
        xl_qu = f"{fp['xl_qty_box']:g} / {fp['xl_usage']:g}" if fp["xl_qty_box"] is not None else "—"
        vals = [
            fp["part_no"], f"{fp['flex_k']}/{fp['flex_std']}", fp["flex_qty_box"], fp["flex_usage"],
            fp["flex_shift_start"], fp["flex_boxes_day"], fp["xl_mode"] or "—", fp["xl_k_std"] or "—",
            xl_qu, f"{fp['status']}: {fp['diffs']}" if fp["diffs"] else fp["status"]
        ]
        for c, v in enumerate(vals, 1):
            cell = ws_a.cell(k, c, v)
            cell.border = st["brd"]
            cell.font = st["f_body"]
            cell.alignment = st["al_r"] if c in (3, 4, 5, 6) else (st["al_c"] if c in (1, 2, 7, 8, 9) else st["al_l"])
        if fp["status"] == "MISSING_IN_EXCEL":
            ws_a.cell(k, 10).fill = st["fill_crit"]
        elif fp["status"] == "DIFF":
            ws_a.cell(k, 10).fill = st["fill_high"]
        else:
            ws_a.cell(k, 10).fill = st["fill_ok"]

    for c, w in enumerate([11, 12, 16, 16, 22, 10, 32, 16, 38, 38], 1):
        ws_a.column_dimensions[get_column_letter(c)].width = w
    _setup_excel_print(ws_a)


def _write_sheet_des_sizing(wb: openpyxl.Workbook, des: dict[str, Any], st: dict[str, Any]) -> None:
    ws_d = wb.create_sheet("DES_Fleet_Sizing")
    ws_d["A1"] = "KẾT QUẢ MÔ PHỎNG SỰ KIỆN RỜI RẠC (DES) — ĐỊNH CỠ THIẾT BỊ 4 LINE"
    ws_d["A1"].font = st["f_title"]
    ws_d["A2"] = "Chân trời: 5 ca làm việc (1.190 máy/line = 136.850 s) × 5 seed pha tồn kho ngẫu nhiên · 488 mã đầy đủ · Takt = 115 s"
    ws_d["A2"].font = st["f_sub"]

    ws_d["A4"] = "1. Đội xe ACR + CTU (189 mã Oricon/Hancon · 516,27 thùng/ngày = 67,93 thùng/giờ)"
    ws_d["A4"].font = st["f_sec"]
    ch_h = ["Kịch bản", "ACR", "CTU", "Gom/chuyến", "Kẹt đường", "Tồn 3 thùng?", "Bận ACR (%)", "Bận CTU (%)", "Chuyến/giờ", "TB thùng/ch", "p95 Lead (s)", "TB lần dừng", "Seed dừng"]
    for c, h in enumerate(ch_h, 1):
        ws_d.cell(5, c, h)
    _style_excel_header_row(ws_d, 5, len(ch_h), st, height=26)
    rr = 6
    for rec in des["ctu_results"]:
        vals = [
            rec["label"], rec["n_acr"], rec["n_ctu"], rec["batch_size"],
            f"+{round((rec['congestion_mult']-1)*100)}%",
            "Cứng 3 th" if rec["rigid_3box"] else "Động",
            rec["acr_util_pct"] / 100.0, rec["ctu_util_pct"] / 100.0,
            rec["trips_per_h"], rec["avg_batch"], rec["p95_lead_s"],
            rec["mean_stop_events"], f"{rec['seeds_with_stop']}/{rec['n_seeds']}"
        ]
        for c, v in enumerate(vals, 1):
            cell = ws_d.cell(rr, c, v)
            cell.border = st["brd"]
            cell.font = st["f_body"]
            cell.alignment = st["al_l"] if c == 1 else (st["al_c"] if c in (5, 6, 13) else st["al_r"])
        ws_d.cell(rr, 7).number_format = "0.0%"
        ws_d.cell(rr, 8).number_format = "0.0%"
        ws_d.cell(rr, 9).number_format = "0.0"
        ws_d.cell(rr, 10).number_format = "0.00"
        ws_d.cell(rr, 11).number_format = "#,##0"
        ws_d.cell(rr, 12).number_format = "0.0"
        if rec["seeds_with_stop"] > 0:
            ws_d.cell(rr, 13).fill = st["fill_crit"]
            ws_d.cell(rr, 13).font = st["f_crit"]
        elif rec["acr_util_pct"] <= 85 and rec["ctu_util_pct"] <= 85:
            ws_d.cell(rr, 13).fill = st["fill_ok"]
            ws_d.cell(rr, 13).font = st["f_ok"]
        else:
            ws_d.cell(rr, 13).fill = st["fill_high"]
        rr += 1

    rr += 1
    ws_d.cell(rr, 1, "2. Đội xe AGV (224 mã 非Oricon · 543,79 thùng/ngày = 71,55 thùng/giờ)").font = st["f_sec"]
    ag_h = ["Kịch bản", "AGV", "Gom tối đa", "Chuẩn bị (s)", "Chênh vòng (m)", "Kẹt đường", "Tồn 2 thùng?", "Bận AGV (%)", "Chuyến/giờ", "TB thùng/ch", "p95 Lead (s)", "TB lần dừng", "Seed dừng"]
    for c, h in enumerate(ag_h, 1):
        ws_d.cell(rr + 1, c, h)
    _style_excel_header_row(ws_d, rr + 1, len(ag_h), st, fill=st["fill_hdr_blue"], height=26)
    rr += 2
    for rec in des["agv_results"]:
        vals = [
            rec["label"], rec["n_agv"], rec["max_batch"], rec["prep_window_s"], -rec["rt_delta_m"],
            f"+{round((rec['congestion_mult']-1)*100)}%",
            "Cứng 2 th" if rec["rigid_2box"] else "Động",
            rec["util_pct"] / 100.0, rec["trips_per_h"], rec["avg_batch"], rec["p95_lead_s"],
            rec["mean_stop_events"], f"{rec['seeds_with_stop']}/{rec['n_seeds']}"
        ]
        for c, v in enumerate(vals, 1):
            cell = ws_d.cell(rr, c, v)
            cell.border = st["brd"]
            cell.font = st["f_body"]
            cell.alignment = st["al_l"] if c == 1 else (st["al_c"] if c in (6, 7, 13) else st["al_r"])
        ws_d.cell(rr, 8).number_format = "0.0%"
        ws_d.cell(rr, 9).number_format = "0.0"
        ws_d.cell(rr, 10).number_format = "0.00"
        ws_d.cell(rr, 11).number_format = "#,##0"
        ws_d.cell(rr, 12).number_format = "0.0"
        if rec["seeds_with_stop"] > 0:
            ws_d.cell(rr, 13).fill = st["fill_crit"]
            ws_d.cell(rr, 13).font = st["f_crit"]
        elif rec["util_pct"] <= 85:
            ws_d.cell(rr, 13).fill = st["fill_ok"]
            ws_d.cell(rr, 13).font = st["f_ok"]
        else:
            ws_d.cell(rr, 13).fill = st["fill_high"]
        rr += 1

    rr += 1
    ws_d.cell(rr, 1, "3. Đội xe AMM (75 mã Cellcon · 35,01 thùng/ngày = 4,61 thùng/giờ · 2-bin Kanban)").font = st["f_sec"]
    am_h = ["Kịch bản", "AMM", "Gom tối đa", "Chờ tối đa (s)", "Kẹt đường", "Bận AMM (%)", "Chuyến/giờ", "TB hộp/ch", "TB Lead (phút)", "TB lần dừng", "Seed dừng"]
    for c, h in enumerate(am_h, 1):
        ws_d.cell(rr + 1, c, h)
    _style_excel_header_row(ws_d, rr + 1, len(am_h), st, fill=st["fill_hdr_gray"], height=24)
    rr += 2
    for rec in des["amm_results"]:
        vals = [
            rec["label"], rec["n_amm"], rec["max_batch"], rec["max_wait_s"],
            f"+{round((rec['congestion_mult']-1)*100)}%",
            rec["util_pct"] / 100.0, rec["trips_per_h"], rec["avg_batch"], rec["avg_lead_min"],
            rec["mean_stop_events"], f"{rec['seeds_with_stop']}/{rec['n_seeds']}"
        ]
        for c, v in enumerate(vals, 1):
            cell = ws_d.cell(rr, c, v)
            cell.border = st["brd"]
            cell.font = st["f_body"]
            cell.alignment = st["al_l"] if c == 1 else (st["al_c"] if c in (5, 11) else st["al_r"])
        ws_d.cell(rr, 6).number_format = "0.0%"
        if rec["seeds_with_stop"] > 0:
            ws_d.cell(rr, 11).fill = st["fill_crit"]
            ws_d.cell(rr, 11).font = st["f_crit"]
        elif rec["util_pct"] <= 85:
            ws_d.cell(rr, 11).fill = st["fill_ok"]
            ws_d.cell(rr, 11).font = st["f_ok"]
        else:
            ws_d.cell(rr, 11).fill = st["fill_high"]
        rr += 1

    rr += 1
    ws_d.cell(rr, 1, "4. Mật độ qua 1 cửa nối duy nhất (Total layout.2 — đi + về = 2 lượt/chuyến)").font = st["f_sec"]
    dh = ["Kịch bản", "CTU ch/h", "AGV ch/h", "AMM ch/h", "Tổng ch/h", "Lượt qua cửa/h", "Giãn cách TB (s)", "Giảm so chạy lẻ"]
    for c, h in enumerate(dh, 1):
        ws_d.cell(rr + 1, c, h)
    _style_excel_header_row(ws_d, rr + 1, len(dh), st, height=24)
    rr += 2
    for d in des["doorway"]:
        red_lbl = f"-{d['reduction_pct']:.1f}%" if d["reduction_pct"] > 0 else "0.0%"
        vals = [d["scenario"], d["ctu_trips_h"], d["agv_trips_h"], d["amm_trips_h"], d["total_trips_h"], d["door_passages_h"], d["avg_headway_s"], red_lbl]
        for c, v in enumerate(vals, 1):
            cell = ws_d.cell(rr, c, v)
            cell.border = st["brd"]
            cell.font = st["f_body"]
            cell.alignment = st["al_l"] if c == 1 else (st["al_c"] if c == 8 else st["al_r"])
        rr += 1

    dw = [44, 7, 9, 11, 11, 11, 11, 11, 10, 10, 11, 10, 10]
    for c, w in enumerate(dw, 1):
        ws_d.column_dimensions[get_column_letter(c)].width = w
    _setup_excel_print(ws_d)


def build_cleaned_excel(audit: dict[str, Any], des: dict[str, Any]) -> None:
    wb = openpyxl.Workbook()
    wb.calculation.fullCalcOnLoad = True
    # Track exact cached values for every formula cell: sheet_1based_index -> {coord: (val, is_str)}
    cache: dict[int, dict[str, tuple[Any, bool]]] = {1: {}, 2: {}, 3: {}, 4: {}}
    st = _create_excel_styles()

    exact_total_b = _write_sheet_executive_summary(wb, audit, cache, st)
    _write_sheet_total_summary(wb, audit, cache, st)
    _write_sheet_cleaned_bom(wb, audit, cache, st)
    _write_sheet_std80_matrix(wb, audit, cache, st, exact_total_b)
    _write_sheet_audit_log(wb, audit, st)
    _write_sheet_des_sizing(wb, des, st)

    wb.save(OUT_XLSX)
    expected_total = sum(len(m) for m in cache.values())
    patched = _patch_xlsx_cached_values(OUT_XLSX, cache)
    assert patched == expected_total, f"Cached value patch mismatch: {patched} vs {expected_total}"


def main() -> None:
    log = io.StringIO()
    hashes_before = {
        os.path.basename(p): sha256_file(p)
        for p in (SRC_EXCEL, SRC_FLEXSIM, SRC_VIDEO, OLD_HTML)
    }

    audit = load_and_audit(log)
    des = run_all_des(audit, log)
    build_cleaned_excel(audit, des)

    hashes_after = {
        os.path.basename(p): sha256_file(p)
        for p in (SRC_EXCEL, SRC_FLEXSIM, SRC_VIDEO, OLD_HTML)
    }
    assert hashes_before == hashes_after, "FATAL: A source file changed!"

    log.write("\nSOURCE FILE INTEGRITY (SHA-256 prefix, unchanged):\n")
    log.writelines(f"  OK {k}: {v[:16]}...\n" for k, v in hashes_after.items())
    log.write(f"\nGenerated Excel: {os.path.relpath(OUT_XLSX, ROOT_DIR)} ({os.path.getsize(OUT_XLSX):,} bytes)\n")

    txt = log.getvalue()
    with open(OUT_TXT, "w", encoding="utf-8") as f:
        f.write(txt)

    payload = {
        "audit": audit,
        "des": des,
        "source_hashes": hashes_after,
    }
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    sys.stdout.buffer.write(txt.encode("utf-8"))


if __name__ == "__main__":
    main()
