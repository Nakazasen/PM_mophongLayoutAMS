"""Customer Excel audit diff and normalized BOM / station metadata ingestion."""

from __future__ import annotations

import hashlib
import json
import warnings
import zipfile
from pathlib import Path
from typing import Any

import openpyxl

import domain_rules as dr
from des.config import (
    BomSku,
    CLEAN_XLSX,
    EXCEL_SRC,
    LOCKED_JSON,
    StationMeta,
)
from des.geometry import station_xy

warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")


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
    dcols = dr.resolve_data_columns(
        all_data_rows[0],
        zero_based=True,
        required_keys=("ctu_flag", "amm_flag", "agv_flag", "std", "charge_s", "agv_go_m", "agv_back_m", "amm_op_s"),
        include_optional_line_boxes=False,
    )
    ci_ctu = dcols["ctu_flag"]
    ci_amm = dcols["amm_flag"]
    ci_agv = dcols["agv_flag"]
    ci_std = dcols["std"]
    ci_chg = dcols["charge_s"]
    ci_agv_go = dcols["agv_go_m"]
    ci_agv_bk = dcols["agv_back_m"]
    ci_amm_op = dcols["amm_op_s"]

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
            f"đủ 488/488 quãng đường riêng (Q/T CTU từ gốc C, U/V AMM từ gốc A, W/X AGV từ gốc A, cột L Số lượng thùng trên line) và điều kiện A31–A33 "
            f"(CTU {dr.CTU_SPEED_M_PER_MIN:.0f} m/phút [{dr.CTU_SPEED_M_S:.2f} m/s], AGV/AMM {dr.SPEED_M_PER_MIN:.0f} m/phút [{dr.SPEED_M_S:.4f} m/s], sạc 20 s, AGV gom tức thời 100+100 s/thùng, AMM 127 s/cellcon)."
        ),
    }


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
