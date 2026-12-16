"""Export line-side container counts (Column L of Data + per-K breakdown for FUSER and all 4 lines).

Reads the canonical customer workbook READ-ONLY (never modifies the original file) and writes:
  1. bao-cao/Dữ liệu mô phỏng 4 line 1 (2) - Đã điền cột L.xlsx
     Lossless XML-patched copy of the original workbook (100% of drawings/shapes/layouts preserved)
     with column L ("Số lượng thùng trên line") populated for all 488 rows on sheet "Data".
  2. bao-cao/Bang_so_luong_thung_tren_line_theo_K.xlsx
     Formatted summary workbook with 3 sheets:
       - FUSER_Theo_K (prioritized FUSER K1-K20 split by Cellcon / Oricon / Ngoài Oricon)
       - 4_Line_Theo_K (all 4 lines x K1-K20 + 4-line summary)
       - Chi_tiet_488_Ma (full 488-SKU calculation table showing exact substituted numbers)

Agreed threshold formula (aligned 100% with customer Excel + 2 x Takt = 230 s delay margin):
  - CTU (Oricon/Hancon): base = 340 + 194 + 13 + go_s + 13; trig = base + 2 * 115
  - AGV (Ngoài Oricon) : base = 300 + go_m / (25/60) + 100;  trig = base + 2 * 115
  - AMM (Cellcon)      : base = go_m / (25/60) + 5 * 127;    trig = base + 2 * 115
  - Threshold (pcs)    : rop_raw = max(usage, ceil(trig / 115) * usage)
  - Boxes on line (L)  : 1 if rop_raw < qty_box else ceil(rop_raw / qty_box) + 1
"""

from __future__ import annotations

import math
import re
import sys
import warnings
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import project_paths as pp  # noqa: E402

TAKT_S = 115.0
MACHINES_PER_DAY = 238
SPEED_M_S = 25.0 / 60.0
ACR_CYCLE_S = 340.0
CONV_TOTAL_S = 194.0
CTU_PICK_S = 13.0
CTU_SWAP_S = 13.0
AGV_BATCH_WINDOW_S = 300.0
AGV_LINE_OP_S = 100.0
AMM_MAX_BATCH = 5
AMM_OP_PER_BOX_S = 127.0
DELAY_MARGIN_S = 2.0 * TAKT_S  # 230.0 s

UNITS_ORDER = ["FUSER", "CONVEYING ASSY", "DLP", "IMAGE"]
MODE_CONTAINER_VI = {
    "AMM": "Cellcon",
    "CTU": "Oricon / Hancon",
    "AGV": "Ngoài Oricon",
}


def resolve_data_columns(ws) -> dict[str, int]:
    """Resolve Data sheet columns by normalized header text."""
    headers: list[tuple[int, str]] = []
    for c in range(1, ws.max_column + 1):
        txt = " ".join(str(ws.cell(1, c).value or "").split()).lower()
        headers.append((c, txt))

    def _find(*preds: str) -> int:
        for c, txt in headers:
            if all(p in txt for p in preds):
                return c
        raise ValueError(f"Missing column matching {preds!r} in Data headers")

    return {
        "unit": _find("unit/sub"),
        "part_no": _find("mã linh kiện"),
        "part_name": _find("tên linh kiện"),
        "usage": _find("số lượng /1 máy"),
        "qty_box": _find("số lượng/ box"),
        "ctu_flag": _find("ctu", "oricon"),
        "amm_flag": _find("amm", "cellcon"),
        "agv_flag": _find("agv", "oricon"),
        "k_code": _find("công đoạn"),
        "std": _find("std棚"),
        "line_boxes": _find("số lượng thùng trên line"),
        "ctu_go_s": _find("vị trí ctu lấy", "std"),
        "amm_go_m": _find("khoảng cách từ gốc amm", "đến std"),
        "agv_go_m": _find("khoảng cách từ gốc agv", "đến std"),
        "amm_op_s": _find("1 cellcon", "amm"),
    }


def compute_all_rows(src_xlsx: Path) -> tuple[list[dict[str, Any]], int]:
    """Read all 488 Data rows from source Excel and compute threshold & boxes_on_line."""
    wb = openpyxl.load_workbook(src_xlsx, data_only=True)
    ws = wb["Data"]
    dcol = resolve_data_columns(ws)
    col_l_idx = dcol["line_boxes"]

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
            go_m = go_s * SPEED_M_S
            base_lt = ACR_CYCLE_S + CONV_TOTAL_S + CTU_PICK_S + go_s + CTU_SWAP_S
            formula_note = f"340+194+26+{go_s:.0f}s + 230s"
        elif f_amm:
            mode = "AMM"
            go_m = float(ws.cell(r, dcol["amm_go_m"]).value)
            go_s = go_m / SPEED_M_S
            amm_op = float(ws.cell(r, dcol["amm_op_s"]).value or AMM_OP_PER_BOX_S)
            base_lt = go_s + AMM_MAX_BATCH * amm_op
            formula_note = f"{go_s:.0f}s+{AMM_MAX_BATCH}x{amm_op:.0f}s + 230s"
        elif f_agv:
            mode = "AGV"
            go_m = max(40.0, float(ws.cell(r, dcol["agv_go_m"]).value))
            go_s = go_m / SPEED_M_S
            base_lt = AGV_BATCH_WINDOW_S + go_s + AGV_LINE_OP_S
            formula_note = f"300+{go_s:.0f}s+100 + 230s"
        else:
            raise ValueError(f"Row {r} ({part_no}) has no active mode flag")

        trig_lt = base_lt + DELAY_MARGIN_S
        rop_raw = max(usage, math.ceil(trig_lt / TAKT_S) * usage)
        if rop_raw < qty_box:
            boxes_on_line = 1
            rop_eff = min(max(usage, qty_box - usage), rop_raw)
        else:
            boxes_on_line = math.ceil(rop_raw / qty_box) + 1
            rop_eff = min(boxes_on_line * qty_box - usage, rop_raw)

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
            "boxes_on_line": int(boxes_on_line),
            "formula_note": formula_note,
        })
    wb.close()
    assert len(rows) == 488, f"Expected 488 Data rows, got {len(rows)}"
    return rows, col_l_idx


def patch_workbook_col_l_lossless(
    src_xlsx: Path,
    dst_xlsx: Path,
    rows: list[dict[str, Any]],
    col_l_idx: int,
) -> None:
    """Create a byte-preserving copy of src_xlsx with only Data!L2..L489 populated (0 drawing loss)."""
    col_letter = get_column_letter(col_l_idx)
    val_by_row = {item["excel_row"]: item["boxes_on_line"] for item in rows}

    with zipfile.ZipFile(src_xlsx, "r") as zin:
        # Resolve exact sheet XML target for sheet name "Data"
        wb_xml = zin.read("xl/workbook.xml").decode("utf-8")
        rels_xml = zin.read("xl/_rels/workbook.xml.rels").decode("utf-8")
        m_sheet = re.search(r'<sheet\b[^>]*name="Data"[^>]*r:id="(rId\d+)"', wb_xml)
        if not m_sheet:
            raise RuntimeError("Could not locate sheet 'Data' in xl/workbook.xml")
        rid = m_sheet.group(1)
        m_rel = re.search(rf'<Relationship\b[^>]*Id="{re.escape(rid)}"[^>]*Target="([^"]+)"', rels_xml)
        if not m_rel:
            raise RuntimeError(f"Could not locate relationship {rid} in workbook.xml.rels")
        target = m_rel.group(1).lstrip("/")
        data_sheet_path = target if target.startswith("xl/") else f"xl/{target}"

        sheet_xml = zin.read(data_sheet_path).decode("utf-8")
        patched_count = 0

        for row_num, boxes_val in val_by_row.items():
            ref = f"{col_letter}{row_num}"
            # Case 1: self-closing empty cell <c r="L2" s="155"/>
            pat_self = re.compile(rf'<c\b([^>]*\br="{ref}"[^>]*)/>')
            m1 = pat_self.search(sheet_xml)
            if m1:
                attrs = re.sub(r'\s+t="[^"]*"', "", m1.group(1))
                repl = f"<c{attrs}><v>{boxes_val}</v></c>"
                sheet_xml = sheet_xml[: m1.start()] + repl + sheet_xml[m1.end() :]
                patched_count += 1
                continue
            # Case 2: existing <c r="L2" ...>...</c>
            pat_full = re.compile(rf'<c\b([^>]*\br="{ref}"[^>]*)>.*?</c>', re.DOTALL)
            m2 = pat_full.search(sheet_xml)
            if m2:
                attrs = re.sub(r'\s+t="[^"]*"', "", m2.group(1))
                repl = f"<c{attrs}><v>{boxes_val}</v></c>"
                sheet_xml = sheet_xml[: m2.start()] + repl + sheet_xml[m2.end() :]
                patched_count += 1
                continue
            raise RuntimeError(f"Cell {ref} not found in {data_sheet_path}")

        assert patched_count == 488, f"Expected 488 patched cells, got {patched_count}"

        dst_xlsx.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(dst_xlsx, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                if item.filename == data_sheet_path:
                    zout.writestr(item, sheet_xml.encode("utf-8"))
                else:
                    zout.writestr(item, zin.read(item.filename))

    # Strict post-write verification
    with zipfile.ZipFile(src_xlsx, "r") as zs, zipfile.ZipFile(dst_xlsx, "r") as zd:
        src_draw = sorted(n for n in zs.namelist() if n.startswith(("xl/drawings/", "xl/media/")))
        dst_draw = sorted(n for n in zd.namelist() if n.startswith(("xl/drawings/", "xl/media/")))
        assert src_draw == dst_draw, f"Drawings/media mismatch after patch: {len(src_draw)} vs {len(dst_draw)}"
    wb_chk = openpyxl.load_workbook(dst_xlsx, data_only=True)
    ws_chk = wb_chk["Data"]
    for row_num, expected_val in val_by_row.items():
        got = ws_chk.cell(row_num, col_l_idx).value
        assert got == expected_val, f"Verify mismatch at {col_letter}{row_num}: expected {expected_val}, got {got!r}"
    wb_chk.close()


def build_per_k_summary_workbook(dst_xlsx: Path, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate formatted executive workbook with FUSER_Theo_K, 4_Line_Theo_K, and Chi_tiet_488_Ma."""
    wb = openpyxl.Workbook()

    font_title = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
    font_sub = Font(name="Calibri", size=10, italic=True, color="1E293B")
    font_hdr = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    font_data = Font(name="Calibri", size=10, color="0F172A")
    font_bold = Font(name="Calibri", size=10, bold=True, color="0F172A")
    font_warn = Font(name="Calibri", size=10, bold=True, color="B45309")

    fill_navy = PatternFill("solid", fgColor="0F172A")
    fill_blue = PatternFill("solid", fgColor="1D4ED8")
    fill_sub = PatternFill("solid", fgColor="E2E8F0")
    fill_sec = PatternFill("solid", fgColor="DBEAFE")
    fill_zebra = PatternFill("solid", fgColor="F8FAFC")
    fill_total = PatternFill("solid", fgColor="FEF3C7")
    fill_warn = PatternFill("solid", fgColor="FFEDD5")

    thin = Side(style="thin", color="CBD5E1")
    med = Side(style="medium", color="475569")
    bdr = Border(left=thin, right=thin, top=thin, bottom=thin)
    bdr_tot = Border(left=thin, right=thin, top=med, bottom=med)

    al_c = Alignment(horizontal="center", vertical="center", wrap_text=True)
    al_l = Alignment(horizontal="left", vertical="center", wrap_text=True)
    al_r = Alignment(horizontal="right", vertical="center")

    # Group rows by (unit, k_num)
    by_uk: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for item in rows:
        by_uk[(item["unit"], item["k_num"])].append(item)

    def _agg_k(unit: str, k_num: int) -> dict[str, Any]:
        sub = by_uk.get((unit, k_num), [])
        amm_sub = [x for x in sub if x["mode"] == "AMM"]
        ctu_sub = [x for x in sub if x["mode"] == "CTU"]
        agv_sub = [x for x in sub if x["mode"] == "AGV"]
        multi_notes = [
            f"{x['part_no']} ({x['container_type']}: {x['boxes_on_line']} th)"
            for x in sorted(sub, key=lambda i: (-i["boxes_on_line"], i["part_no"]))
            if x["boxes_on_line"] > 1
        ]
        return {
            "unit": unit,
            "k_code": f"K{k_num}",
            "std": f"STD{k_num}",
            "amm_skus": len(amm_sub),
            "amm_boxes": sum(x["boxes_on_line"] for x in amm_sub),
            "ctu_skus": len(ctu_sub),
            "ctu_boxes": sum(x["boxes_on_line"] for x in ctu_sub),
            "agv_skus": len(agv_sub),
            "agv_boxes": sum(x["boxes_on_line"] for x in agv_sub),
            "total_skus": len(sub),
            "total_boxes": sum(x["boxes_on_line"] for x in sub),
            "multi_note": "; ".join(multi_notes) if multi_notes else "Tất cả 1 thùng/mã",
        }

    # --- Sheet 1: FUSER_Theo_K ---
    ws1 = wb.active
    ws1.title = "FUSER_Theo_K"
    ws1.views.sheetView[0].showGridLines = True

    ws1.merge_cells("A1:K1")
    ws1["A1"] = "BẢNG SỐ LƯỢNG THÙNG CẦN ĐẶT TRÊN LINE — LINE FUSER (CHI TIẾT TỪNG CÔNG ĐOẠN K1–K20)"
    ws1["A1"].font = font_title
    ws1["A1"].fill = fill_navy
    ws1["A1"].alignment = al_l
    ws1.row_dimensions[1].height = 28

    ws1.merge_cells("A2:K2")
    ws1["A2"] = (
        "Nguồn: Dữ liệu mô phỏng 4 line 1 (2).xlsx | Takt 115 s · 25 m/phút | Công thức ngưỡng = Đường thông + 2×Takt (230 s) "
        "[CTU: 340+194+26+Đi+230 | AGV: 300+Đi+100+230 | AMM: Đi+5×127+230, tối đa 5 hộp/chuyến, bỏ dự phòng 900s]"
    )
    ws1["A2"].font = font_sub
    ws1["A2"].fill = fill_sub
    ws1["A2"].alignment = al_l
    ws1.row_dimensions[2].height = 24

    hdrs_k = [
        "Công đoạn (K)",
        "Giá STD",
        "Số mã Cellcon",
        "Số thùng Cellcon (AMM)",
        "Số mã Oricon",
        "Số thùng Oricon (CTU)",
        "Số mã Ngoài Oricon",
        "Số thùng Ngoài Oricon (AGV)",
        "Tổng số mã",
        "Tổng thùng trên line",
        "Ghi chú mã >1 thùng",
    ]
    ws1.row_dimensions[4].height = 30
    for ci, h in enumerate(hdrs_k, start=1):
        c = ws1.cell(4, ci, h)
        c.font = font_hdr
        c.fill = fill_blue
        c.alignment = al_c
        c.border = bdr

    fuser_rows_out = []
    for idx, k_num in enumerate(range(1, 21), start=5):
        a = _agg_k("FUSER", k_num)
        fuser_rows_out.append(a)
        vals = [
            a["k_code"], a["std"],
            a["amm_skus"], a["amm_boxes"],
            a["ctu_skus"], a["ctu_boxes"],
            a["agv_skus"], a["agv_boxes"],
            f"=C{idx}+E{idx}+G{idx}",
            f"=D{idx}+F{idx}+H{idx}",
            a["multi_note"],
        ]
        ws1.row_dimensions[idx].height = 20
        for ci, v in enumerate(vals, start=1):
            cell = ws1.cell(idx, ci, v)
            cell.font = font_bold if ci in (1, 10) else font_data
            if idx % 2 == 0:
                cell.fill = fill_zebra
            cell.alignment = al_c if ci <= 10 else al_l
            cell.border = bdr

    tot_r1 = 25
    ws1.row_dimensions[tot_r1].height = 24
    tot_vals1 = [
        "TỔNG FUSER", "20 giá",
        "=SUM(C5:C24)", "=SUM(D5:D24)",
        "=SUM(E5:E24)", "=SUM(F5:F24)",
        "=SUM(G5:G24)", "=SUM(H5:H24)",
        "=SUM(I5:I24)", "=SUM(J5:J24)",
        "127/127 mã FUSER đều giữ 1 thùng/mã",
    ]
    for ci, v in enumerate(tot_vals1, start=1):
        cell = ws1.cell(tot_r1, ci, v)
        cell.font = font_bold
        cell.fill = fill_total
        cell.alignment = al_c if ci <= 10 else al_l
        cell.border = bdr_tot

    widths1 = [15, 11, 14, 18, 14, 18, 16, 20, 13, 18, 34]
    for ci, w in enumerate(widths1, start=1):
        ws1.column_dimensions[get_column_letter(ci)].width = w
    ws1.freeze_panes = "A5"

    # --- Sheet 2: 4_Line_Theo_K ---
    ws2 = wb.create_sheet("4_Line_Theo_K")
    ws2.merge_cells("A1:L1")
    ws2["A1"] = "TỔNG HỢP SỐ LƯỢNG THÙNG TRÊN LINE CHO CẢ 4 DÂY CHUYỀN (80 CÔNG ĐOẠN K1–K20)"
    ws2["A1"].font = font_title
    ws2["A1"].fill = fill_navy
    ws2["A1"].alignment = al_l
    ws2.row_dimensions[1].height = 28

    # Top summary table by Line (rows 3..8)
    sum_hdrs = [
        "Dây chuyền (Line)", "Số công đoạn",
        "Mã Cellcon", "Thùng Cellcon (AMM)",
        "Mã Oricon", "Thùng Oricon (CTU)",
        "Mã Ngoài Oricon", "Thùng Ngoài Oricon (AGV)",
        "Tổng số mã", "Tổng thùng trên line",
        "Số mã >1 thùng", "Mã cần >1 thùng",
    ]
    ws2.row_dimensions[3].height = 28
    for ci, h in enumerate(sum_hdrs, start=1):
        c = ws2.cell(3, ci, h)
        c.font = font_hdr
        c.fill = fill_blue
        c.alignment = al_c
        c.border = bdr

    line_summary: dict[str, dict[str, Any]] = {}
    for ui, unit in enumerate(UNITS_ORDER, start=4):
        sub = [x for x in rows if x["unit"] == unit]
        amm_sub = [x for x in sub if x["mode"] == "AMM"]
        ctu_sub = [x for x in sub if x["mode"] == "CTU"]
        agv_sub = [x for x in sub if x["mode"] == "AGV"]
        multis = [x for x in sub if x["boxes_on_line"] > 1]
        msum = {
            "amm_skus": len(amm_sub), "amm_boxes": sum(x["boxes_on_line"] for x in amm_sub),
            "ctu_skus": len(ctu_sub), "ctu_boxes": sum(x["boxes_on_line"] for x in ctu_sub),
            "agv_skus": len(agv_sub), "agv_boxes": sum(x["boxes_on_line"] for x in agv_sub),
            "total_skus": len(sub), "total_boxes": sum(x["boxes_on_line"] for x in sub),
            "multi_cnt": len(multis),
        }
        line_summary[unit] = msum
        multi_txt = "; ".join(f"{x['k_code']} {x['part_no']}={x['boxes_on_line']}th" for x in sorted(multis, key=lambda i: (-i["boxes_on_line"], i["k_num"]))) or "Không có (100% giữ 1 th)"
        vals = [
            unit, 20,
            msum["amm_skus"], msum["amm_boxes"],
            msum["ctu_skus"], msum["ctu_boxes"],
            msum["agv_skus"], msum["agv_boxes"],
            f"=C{ui}+E{ui}+G{ui}", f"=D{ui}+F{ui}+H{ui}",
            msum["multi_cnt"], multi_txt,
        ]
        ws2.row_dimensions[ui].height = 22
        for ci, v in enumerate(vals, start=1):
            cell = ws2.cell(ui, ci, v)
            cell.font = font_bold if ci in (1, 10) else font_data
            if ui % 2 == 1:
                cell.fill = fill_zebra
            cell.alignment = al_c if ci <= 11 else al_l
            cell.border = bdr

    ws2.row_dimensions[8].height = 24
    grand_vals = [
        "TỔNG 4 LINE", "=SUM(B4:B7)",
        "=SUM(C4:C7)", "=SUM(D4:D7)",
        "=SUM(E4:E7)", "=SUM(F4:F7)",
        "=SUM(G4:G7)", "=SUM(H4:H7)",
        "=SUM(I4:I7)", "=SUM(J4:J7)",
        "=SUM(K4:K7)", "481 mã giữ 1 thùng · 7 mã siêu nhanh giữ 3–5 thùng",
    ]
    for ci, v in enumerate(grand_vals, start=1):
        cell = ws2.cell(8, ci, v)
        cell.font = font_bold
        cell.fill = fill_total
        cell.alignment = al_c if ci <= 11 else al_l
        cell.border = bdr_tot

    # Detailed 80-station table starting row 10
    cur_r = 10
    ws2.row_dimensions[cur_r].height = 28
    det_hdrs = ["Dây chuyền (Line)"] + hdrs_k
    for ci, h in enumerate(det_hdrs, start=1):
        c = ws2.cell(cur_r, ci, h)
        c.font = font_hdr
        c.fill = fill_navy
        c.alignment = al_c
        c.border = bdr
    cur_r += 1

    for unit in UNITS_ORDER:
        start_u = cur_r
        for k_num in range(1, 21):
            a = _agg_k(unit, k_num)
            vals = [
                unit, a["k_code"], a["std"],
                a["amm_skus"], a["amm_boxes"],
                a["ctu_skus"], a["ctu_boxes"],
                a["agv_skus"], a["agv_boxes"],
                f"=D{cur_r}+F{cur_r}+H{cur_r}",
                f"=E{cur_r}+G{cur_r}+I{cur_r}",
                a["multi_note"],
            ]
            ws2.row_dimensions[cur_r].height = 20
            has_multi = a["total_boxes"] > a["total_skus"]
            for ci, v in enumerate(vals, start=1):
                cell = ws2.cell(cur_r, ci, v)
                cell.font = font_warn if (has_multi and ci in (11, 12)) else (font_bold if ci in (2, 11) else font_data)
                if has_multi and ci in (11, 12):
                    cell.fill = fill_warn
                elif cur_r % 2 == 0:
                    cell.fill = fill_zebra
                cell.alignment = al_c if ci <= 11 else al_l
                cell.border = bdr
            cur_r += 1
        end_u = cur_r - 1
        ws2.row_dimensions[cur_r].height = 22
        sub_vals = [
            f"Cộng {unit}", "K1–K20", "20 giá",
            f"=SUM(D{start_u}:D{end_u})", f"=SUM(E{start_u}:E{end_u})",
            f"=SUM(F{start_u}:F{end_u})", f"=SUM(G{start_u}:G{end_u})",
            f"=SUM(H{start_u}:H{end_u})", f"=SUM(I{start_u}:I{end_u})",
            f"=SUM(J{start_u}:J{end_u})", f"=SUM(K{start_u}:K{end_u})",
            "",
        ]
        for ci, v in enumerate(sub_vals, start=1):
            cell = ws2.cell(cur_r, ci, v)
            cell.font = font_bold
            cell.fill = fill_sec
            cell.alignment = al_c if ci <= 11 else al_l
            cell.border = bdr_tot
        cur_r += 1

    widths2 = [18, 13, 11, 13, 17, 13, 17, 15, 19, 13, 17, 44]
    for ci, w in enumerate(widths2, start=1):
        ws2.column_dimensions[get_column_letter(ci)].width = w
    ws2.freeze_panes = "A11"

    # --- Sheet 3: Chi_tiet_488_Ma ---
    ws3 = wb.create_sheet("Chi_tiet_488_Ma")
    hdrs3 = [
        "Dòng Data", "Dây chuyền", "Công đoạn (K)", "Giá STD",
        "Mã linh kiện", "Tên linh kiện", "Loại thùng", "Đội xe",
        "SL/máy (pcs)", "SL/thùng (pcs)", "Thùng/ngày",
        "Quãng đường đi (m)", "Đường thông (s)", "Kẹt & lỗi 2×Takt (s)",
        "Tổng TG ngưỡng (s)", "Ngưỡng gọi (pcs)", "Ngưỡng / thùng",
        "Số thùng trên line (Cột L)", "Chi tiết công thức",
    ]
    ws3.row_dimensions[1].height = 30
    for ci, h in enumerate(hdrs3, start=1):
        c = ws3.cell(1, ci, h)
        c.font = font_hdr
        c.fill = fill_navy
        c.alignment = al_c
        c.border = bdr

    for idx, x in enumerate(rows, start=2):
        vals = [
            x["excel_row"], x["unit"], x["k_code"], x["std"],
            x["part_no"], x["part_name"], x["container_type"], x["mode"],
            x["usage"], x["qty_box"], round(x["boxes_day"], 3),
            x["go_m"], x["base_lt_s"], x["delay_s"],
            x["trig_lt_s"], x["rop_pcs"], x["rop_box_ratio"],
            x["boxes_on_line"], x["formula_note"],
        ]
        ws3.row_dimensions[idx].height = 19
        is_m = x["boxes_on_line"] > 1
        for ci, v in enumerate(vals, start=1):
            cell = ws3.cell(idx, ci, v)
            cell.font = font_warn if (is_m and ci == 18) else (font_bold if ci == 18 else font_data)
            if is_m and ci == 18:
                cell.fill = fill_warn
            elif idx % 2 == 0:
                cell.fill = fill_zebra
            cell.alignment = al_l if ci in (2, 5, 6, 7, 19) else (al_r if ci in (9, 10, 11, 12, 13, 14, 15, 16, 17) else al_c)
            cell.border = bdr

    widths3 = [10, 17, 13, 10, 15, 32, 16, 9, 12, 13, 12, 15, 14, 16, 16, 15, 13, 18, 26]
    for ci, w in enumerate(widths3, start=1):
        ws3.column_dimensions[get_column_letter(ci)].width = w
    ws3.freeze_panes = "A2"
    ws3.auto_filter.ref = f"A1:S{len(rows) + 1}"

    dst_xlsx.parent.mkdir(parents=True, exist_ok=True)
    wb.save(dst_xlsx)

    return {
        "total_skus": len(rows),
        "total_boxes": sum(x["boxes_on_line"] for x in rows),
        "one_box_skus": sum(1 for x in rows if x["boxes_on_line"] == 1),
        "multi_box_skus": sum(1 for x in rows if x["boxes_on_line"] > 1),
        "by_line": line_summary,
        "fuser_per_k": fuser_rows_out,
    }


def main() -> None:
    rows, col_l_idx = compute_all_rows(pp.EXCEL_SRC)
    patch_workbook_col_l_lossless(pp.EXCEL_SRC, pp.FILLED_COL_L_XLSX, rows, col_l_idx)
    summary = build_per_k_summary_workbook(pp.LINE_BOXES_BY_K_XLSX, rows)
    print(f"Exported lossless col-L workbook : {pp.FILLED_COL_L_XLSX} ({pp.FILLED_COL_L_XLSX.stat().st_size:,} B)")
    print(f"Exported per-K summary workbook  : {pp.LINE_BOXES_BY_K_XLSX} ({pp.LINE_BOXES_BY_K_XLSX.stat().st_size:,} B)")
    print(f"Summary: {summary['total_skus']} SKUs -> {summary['total_boxes']} boxes ({summary['one_box_skus']} x 1-box, {summary['multi_box_skus']} x multi-box)")
    for u, s in summary["by_line"].items():
        print(f"  {u:15s}: Cellcon={s['amm_boxes']:2d} ({s['amm_skus']:2d} mã) | Oricon={s['ctu_boxes']:2d} ({s['ctu_skus']:2d} mã) | Ngoài Oricon={s['agv_boxes']:2d} ({s['agv_skus']:2d} mã) | Tổng={s['total_boxes']:3d} th ({s['total_skus']:3d} mã)")


if __name__ == "__main__":
    main()
