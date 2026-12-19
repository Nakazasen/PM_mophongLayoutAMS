"""Sync updated NAS customer Excel into the project and losslessly XML-patch
the agreed 2026-12-18 conditions (instantaneous AGV batching, same-branch AGV/AMM,
CTU speed = 30 m/min, and updated Column M after-change container counts) while
preserving 100% of embedded CAD drawings, images, shapes, and formatting.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
import warnings
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

import openpyxl
from openpyxl.utils import get_column_letter
from openpyxl.utils.cell import column_index_from_string, coordinate_from_string

warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import domain_rules as dr  # noqa: E402
import project_paths as pp  # noqa: E402

NAS_EXCEL = Path(
    r"\\fstvn01\Data\10_Production Engineering Department(製造技術部)"
    r"\02.製造技術課\PE Dept\13. TRAINNING-教育\5. Tài liệu đào tạo phòng PTHTCT"
    r"\Layout\Dữ liệu mô phỏng 4 line 1 (2) - Đã điền cột L.xlsx"
)
BACKUP_DIR = pp.REPORT_DIR / "luu-tru-cu"


def sha256_prefix(path: Path, n: int = 16) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:n]


def _resolve_sheet_targets(zin: zipfile.ZipFile) -> dict[str, str]:
    wb = ET.fromstring(zin.read("xl/workbook.xml"))
    rels = {r.attrib["Id"]: r.attrib["Target"] for r in ET.fromstring(zin.read("xl/_rels/workbook.xml.rels"))}
    out: dict[str, str] = {}
    for sh in wb.iter():
        if sh.tag.endswith("}sheet"):
            nm = sh.attrib["name"]
            rid = next(v for k, v in sh.attrib.items() if k.endswith("}id"))
            tgt = rels[rid].lstrip("/")
            out[nm] = tgt if tgt.startswith("xl/") else f"xl/{tgt}"
    return out


def _replace_cell_numeric(xml_text: str, ref: str, new_val: int | float) -> str:
    pat_self = re.compile(rf'<c\b([^>]*\br="{ref}"[^>]*)/>')
    m1 = pat_self.search(xml_text)
    val_str = str(int(new_val)) if isinstance(new_val, int) else f"{new_val:.15f}".rstrip("0").rstrip(".")
    if m1:
        attrs = re.sub(r'\s+t="[^"]*"', "", m1.group(1))
        return xml_text[: m1.start()] + f"<c{attrs}><v>{val_str}</v></c>" + xml_text[m1.end() :]
    pat_full = re.compile(rf'<c\b([^>]*\br="{ref}"[^>]*)>(.*?)</c>', re.DOTALL)
    m2 = pat_full.search(xml_text)
    if m2:
        attrs = re.sub(r'\s+t="[^"]*"', "", m2.group(1))
        return xml_text[: m2.start()] + f"<c{attrs}><v>{val_str}</v></c>" + xml_text[m2.end() :]
    raise RuntimeError(f"Numeric cell {ref} not found")


def _replace_cell_ctu_speed_30(xml_text: str, ref: str) -> tuple[str, bool]:
    """Convert a CTU time cell from 25 m/min to 30 m/min (idempotent if already /30*60)."""
    pat_full = re.compile(rf'<c\b([^>]*\br="{ref}"[^>]*)>(.*?)</c>', re.DOTALL)
    m = pat_full.search(xml_text)
    if not m:
        raise RuntimeError(f"CTU cell {ref} not found")
    attrs, inner = m.group(1), m.group(2)
    mf = re.search(r"<f([^>]*)>(.*?)</f>", inner, re.DOTALL)
    mv = re.search(r"<v>(.*?)</v>", inner, re.DOTALL)
    if mf:
        f_attrs, f_expr = mf.group(1), mf.group(2)
        if "/30*60" in f_expr:
            return xml_text, False  # Already converted to 30 m/min
        if "/25*60" not in f_expr:
            raise RuntimeError(f"Unexpected CTU formula at {ref}: {f_expr!r}")
        new_expr = f_expr.replace("/25*60", "/30*60")
        m_num = re.search(r"([0-9]+(?:\.[0-9]+)?)/30\*60", new_expr)
        if m_num:
            new_v = float(m_num.group(1)) / 30.0 * 60.0
        elif mv:
            new_v = float(mv.group(1)) * (25.0 / 30.0)
        else:
            raise RuntimeError(f"Cannot compute cached value for {ref}")
        v_str = f"{new_v:.6f}".rstrip("0").rstrip(".")
        new_inner = f"<f{f_attrs}>{new_expr}</f><v>{v_str}</v>"
        return xml_text[: m.start()] + f"<c{attrs}>{new_inner}</c>" + xml_text[m.end() :], True
    if mv:
        old_v = float(mv.group(1))
        new_v = old_v * (25.0 / 30.0)
        v_str = f"{new_v:.6f}".rstrip("0").rstrip(".")
        new_inner = re.sub(r"<v>.*?</v>", f"<v>{v_str}</v>", inner, count=1, flags=re.DOTALL)
        return xml_text[: m.start()] + f"<c{attrs}>{new_inner}</c>" + xml_text[m.end() :], True
    raise RuntimeError(f"Empty CTU cell {ref}")


def _normalize_sheetdata_order(xml_text: str) -> str:
    """Sort <row r='N'> ascending inside <sheetData> and <c r='...'> ascending inside each row.

    OOXML SpreadsheetML requires strictly ascending row/cell order; Excel Desktop
    rejects out-of-order rows with a corruption/repair prompt under xlNormalLoad.
    """
    m_sd = re.search(r"(<sheetData>)(.*?)(</sheetData>)", xml_text, re.DOTALL)
    if not m_sd or not m_sd.group(2):
        return xml_text
    body = m_sd.group(2)
    row_blocks = re.findall(r'<row\b[^>]*\br="\d+"[^>]*(?:/>|>.*?</row>)', body, re.DOTALL)
    assert "".join(row_blocks) == body, "Unexpected content/tokens inside <sheetData> while normalizing row order"

    norm_rows: list[tuple[int, str]] = []
    for rb in row_blocks:
        mr = re.match(r'<row\b([^>]*\br="(\d+)"[^>]*)>', rb)
        if not mr:
            raise RuntimeError(f"Could not parse <row> header: {rb[:120]!r}")
        r_num = int(mr.group(2))
        if rb.endswith("/>"):
            norm_rows.append((r_num, rb))
            continue
        open_tag_end = rb.find(">")
        open_tag = rb[: open_tag_end + 1]
        inner = rb[open_tag_end + 1 : -len("</row>")]
        if inner:
            cell_blocks = re.findall(r'<c\b[^>]*\br="[A-Z]+\d+"[^>]*(?:/>|>.*?</c>)', inner, re.DOTALL)
            assert "".join(cell_blocks) == inner, f"Unexpected content inside <row r='{r_num}'> while sorting cells"
            paired_cells: list[tuple[tuple[int, int], str]] = []
            for cb in cell_blocks:
                mc = re.match(r'<c\b[^>]*\br="([A-Z]+\d+)"', cb)
                if not mc:
                    raise RuntimeError(f"Could not parse <c> ref in row {r_num}: {cb[:120]!r}")
                col_let, c_row = coordinate_from_string(mc.group(1))
                assert c_row == r_num, f"Cell {mc.group(1)} resides inside wrong row {r_num}"
                paired_cells.append(((column_index_from_string(col_let), c_row), cb))
            paired_cells.sort(key=lambda x: x[0])
            inner = "".join(b for _, b in paired_cells)
        norm_rows.append((r_num, f"{open_tag}{inner}</row>"))

    norm_rows.sort(key=lambda x: x[0])
    # Ensure no duplicate row numbers survived
    seen_r: set[int] = set()
    for r_num, _ in norm_rows:
        assert r_num not in seen_r, f"Duplicate <row r='{r_num}'> detected during normalization"
        seen_r.add(r_num)
    return xml_text[: m_sd.start(2)] + "".join(b for _, b in norm_rows) + xml_text[m_sd.end(2) :]


def _verify_ooxml_strict_order(xlsx_path: Path) -> None:
    """Assert valid XML and strictly ascending <row r> / <c r> order across every worksheet."""
    with zipfile.ZipFile(xlsx_path, "r") as zchk:
        bad_zip = zchk.testzip()
        assert bad_zip is None, f"Corrupt ZIP entry {bad_zip!r} in {xlsx_path}"
        for nm in sorted(zchk.namelist()):
            if nm.startswith("xl/worksheets/sheet") and nm.endswith(".xml"):
                root = ET.fromstring(zchk.read(nm))
                prev_r = 0
                for row_el in root.iter():
                    if not row_el.tag.endswith("}row"):
                        continue
                    r_attr = row_el.attrib.get("r")
                    if r_attr is not None:
                        r_num = int(r_attr)
                        assert r_num > prev_r, f"{xlsx_path.name}:{nm} out-of-order row {r_num} after {prev_r}"
                        prev_r = r_num
                    prev_col = 0
                    for c_el in row_el:
                        if not c_el.tag.endswith("}c"):
                            continue
                        cref = c_el.attrib.get("r", "")
                        col_let, c_row = coordinate_from_string(cref)
                        col_idx = column_index_from_string(col_let)
                        if r_attr is not None:
                            assert c_row == int(r_attr), f"{xlsx_path.name}:{nm} cell {cref} inside row {r_attr}"
                        assert col_idx > prev_col, f"{xlsx_path.name}:{nm} out-of-order cell {cref} in row {r_attr}"
                        prev_col = col_idx


def _set_cell_inline_str(xml_text: str, ref: str, text: str, default_row_num: int | None = None) -> str:
    """Set a worksheet cell to an inline string (preserves style & never mutates sharedStrings.xml)."""
    escaped = xml_escape(text)
    pat_self = re.compile(rf'<c\b([^>]*\br="{ref}"[^>]*)/>')
    m1 = pat_self.search(xml_text)
    if m1:
        attrs = re.sub(r'\s+t="[^"]*"', "", m1.group(1))
        return xml_text[: m1.start()] + f'<c{attrs} t="inlineStr"><is><t>{escaped}</t></is></c>' + xml_text[m1.end() :]
    pat_full = re.compile(rf'<c\b([^>]*\br="{ref}"[^>]*)>.*?</c>', re.DOTALL)
    m2 = pat_full.search(xml_text)
    if m2:
        attrs = re.sub(r'\s+t="[^"]*"', "", m2.group(1))
        return xml_text[: m2.start()] + f'<c{attrs} t="inlineStr"><is><t>{escaped}</t></is></c>' + xml_text[m2.end() :]
    if default_row_num is not None:
        # Handle self-closing <row r="N" .../> first
        pat_row_self = re.compile(rf'<row\b([^>]*\br="{default_row_num}"[^>]*)/>')
        mrs = pat_row_self.search(xml_text)
        if mrs:
            return xml_text[: mrs.start()] + f'<row{mrs.group(1)}><c r="{ref}" t="inlineStr"><is><t>{escaped}</t></is></c></row>' + xml_text[mrs.end() :]
        # Insert cell inside an existing non-self-closing <row r="N">...</row>
        pat_row = re.compile(rf'(<row\b(?![^>]*/>)[^>]*\br="{default_row_num}"[^>]*>)(.*?)(</row>)', re.DOTALL)
        mr = pat_row.search(xml_text)
        if mr:
            return xml_text[: mr.end(2)] + f'<c r="{ref}" t="inlineStr"><is><t>{escaped}</t></is></c>' + xml_text[mr.end(2) :]
        # Insert new <row r="N"> right before the FIRST existing row with int(r) > default_row_num
        new_row = f'<row r="{default_row_num}" spans="1:1"><c r="{ref}" t="inlineStr"><is><t>{escaped}</t></is></c></row>'
        for m_any in re.finditer(r'<row\b[^>]*\br="(\d+)"', xml_text):
            if int(m_any.group(1)) > default_row_num:
                return xml_text[: m_any.start()] + new_row + xml_text[m_any.start() :]
        idx_end = xml_text.rfind("</sheetData>")
        if idx_end >= 0:
            return xml_text[:idx_end] + new_row + xml_text[idx_end:]
    raise RuntimeError(f"Could not place inlineStr at {ref}")


def _compute_col_m_after_30m(src_xlsx: Path) -> tuple[list[int], dict[int, int], bool]:
    """Read Data sheet and return (ctu_rows, col_m_by_row, already_30m_in_sheet)."""
    wb_f = openpyxl.load_workbook(src_xlsx, data_only=False)
    wb_v = openpyxl.load_workbook(src_xlsx, data_only=True)
    ws_f, ws_v = wb_f["Data"], wb_v["Data"]
    dcol = dr.resolve_data_columns(ws_v, zero_based=False, include_optional_line_boxes=True)

    ctu_rows: list[int] = []
    already_30m = False
    col_m_by_row: dict[int, int] = {}

    for r in range(2, ws_v.max_row + 1):
        unit_raw = ws_v.cell(r, dcol["unit"]).value
        if unit_raw is None or not str(unit_raw).strip():
            continue
        usage = float(ws_v.cell(r, dcol["usage"]).value)
        qty_box = float(ws_v.cell(r, dcol["qty_box"]).value)
        f_ctu = str(ws_v.cell(r, dcol["ctu_flag"]).value or "").strip().lower() == "o"
        f_amm = str(ws_v.cell(r, dcol["amm_flag"]).value or "").strip().lower() == "o"
        f_agv = str(ws_v.cell(r, dcol["agv_flag"]).value or "").strip().lower() == "o"

        if f_ctu:
            ctu_rows.append(r)
            rf = str(ws_f.cell(r, dcol["ctu_go_s"]).value or "")
            raw_go_s = float(ws_v.cell(r, dcol["ctu_go_s"]).value)
            if "/30*60" in rf:
                already_30m = True
                go_s = raw_go_s
            else:
                go_s = raw_go_s * (25.0 / 30.0)
            base_lt = dr.ACR_CYCLE_S + dr.CONV_TOTAL_S + dr.CTU_PICK_S + go_s + dr.CTU_SWAP_S
            mode = "CTU"
        elif f_amm:
            go_m = float(ws_v.cell(r, dcol["amm_go_m"]).value)
            go_s = go_m / dr.SPEED_M_S
            amm_op = float(ws_v.cell(r, dcol["amm_op_s"]).value or dr.AMM_OP_PER_BOX_S)
            base_lt = go_s + amm_op  # single-SKU threshold: 1 x 127 s
            mode = "AMM"
        elif f_agv:
            go_m = max(40.0, float(ws_v.cell(r, dcol["agv_go_m"]).value))
            go_s = go_m / dr.SPEED_M_S
            base_lt = dr.AGV_SINGLE_PREP_S + go_s + dr.AGV_LINE_OP_S  # single-SKU threshold: 100 s prep
            mode = "AGV"
        else:
            raise ValueError(f"Row {r} has no active fleet flag")

        pol = dr.compute_sku_pull_policy(
            mode=mode,
            usage=usage,
            qty_box=qty_box,
            sec_per_box=(qty_box / usage) * dr.TAKT_S,
            base_lt=base_lt,
            takt_s=dr.TAKT_S,
            trigger_mode="box_place",
            rack_policy="auto",
        )
        col_m_by_row[r] = int(pol.max_boxes)

    wb_f.close()
    wb_v.close()
    assert len(col_m_by_row) == 488, f"Expected 488 rows, got {len(col_m_by_row)}"
    assert len(ctu_rows) == 189, f"Expected 189 CTU rows, got {len(ctu_rows)}"
    return ctu_rows, col_m_by_row, already_30m


def _replace_cell_cached_val_keep_formula(xml_text: str, ref: str, new_val: int | float) -> str:
    """Replace only <v>...</v> inside cell `ref`, preserving any existing <f ...> shared formula node."""
    val_str = str(int(new_val)) if isinstance(new_val, int) else f"{new_val:.15f}".rstrip("0").rstrip(".")
    pat_full = re.compile(rf'<c\b([^>]*\br="{ref}"[^>]*)>(.*?)</c>', re.DOTALL)
    m = pat_full.search(xml_text)
    if not m:
        raise RuntimeError(f"Formula cell {ref} not found")
    attrs, inner = m.group(1), m.group(2)
    if "<v>" in inner:
        new_inner = re.sub(r"<v>.*?</v>", f"<v>{val_str}</v>", inner, count=1, flags=re.DOTALL)
    else:
        new_inner = inner + f"<v>{val_str}</v>"
    return xml_text[: m.start()] + f"<c{attrs}>{new_inner}</c>" + xml_text[m.end() :]


def _upsert_cell_in_row(xml_text: str, row_num: int, ref: str, cell_xml: str) -> str:
    """Replace cell `ref` if present, or insert it inside `<row r="row_num">` (creating the row if absent)."""
    pat_self = re.compile(rf'<c\b[^>]*\br="{ref}"[^>]*/>')
    if pat_self.search(xml_text):
        return pat_self.sub(cell_xml, xml_text, count=1)
    pat_full = re.compile(rf'<c\b[^>]*\br="{ref}"[^>]*>.*?</c>', re.DOTALL)
    if pat_full.search(xml_text):
        return pat_full.sub(cell_xml, xml_text, count=1)
    pat_row_self = re.compile(rf'<row\b([^>]*\br="{row_num}"[^>]*)/>')
    mrs = pat_row_self.search(xml_text)
    if mrs:
        return xml_text[: mrs.start()] + f"<row{mrs.group(1)}>{cell_xml}</row>" + xml_text[mrs.end() :]
    pat_row = re.compile(rf'(<row\b(?![^>]*/>)[^>]*\br="{row_num}"[^>]*>)(.*?)(</row>)', re.DOTALL)
    mr = pat_row.search(xml_text)
    if mr:
        return xml_text[: mr.end(2)] + cell_xml + xml_text[mr.end(2) :]
    new_row = f'<row r="{row_num}">{cell_xml}</row>'
    idx_end = xml_text.rfind("</sheetData>")
    if idx_end >= 0:
        return xml_text[:idx_end] + new_row + xml_text[idx_end:]
    raise RuntimeError(f"Could not insert {ref} into row {row_num}")


def _make_cell_xml(ref: str, val: int | float | str, style_id: str | None = None) -> str:
    s_attr = f' s="{style_id}"' if style_id else ""
    if isinstance(val, (int, float)):
        v_str = str(int(val)) if isinstance(val, int) else f"{val:.15f}".rstrip("0").rstrip(".")
        return f'<c r="{ref}"{s_attr}><v>{v_str}</v></c>'
    return f'<c r="{ref}"{s_attr} t="inlineStr"><is><t>{xml_escape(str(val))}</t></is></c>'


def _make_formula_cell_xml(ref: str, formula: str, cached_val: int | float, style_id: str | None = None) -> str:
    s_attr = f' s="{style_id}"' if style_id else ""
    v_str = str(int(cached_val)) if isinstance(cached_val, int) else f"{cached_val:.15f}".rstrip("0").rstrip(".")
    return f'<c r="{ref}"{s_attr}><f>{xml_escape(formula)}</f><v>{v_str}</v></c>'


def _patch_data_with_plan(xml_data: str, plan: dict, m1_ss_idx: str | None = None) -> str:
    """Keep Data!M1 strictly as Table1 sharedString (t='s') and append Data!AB (1L FUSER 238/ca) & Data!AC (4L 238/ca)."""
    xml_data = re.sub(r'<dimension ref="A1:[A-Z]+\d+"/>', '<dimension ref="A1:AC490"/>', xml_data, count=1)
    if m1_ss_idx is not None:
        xml_data = re.sub(
            r'<c\b[^>]*\br="M1"[^>]*>.*?</c>',
            f'<c r="M1" s="189" t="s"><v>{m1_ss_idx}</v></c>',
            xml_data,
            count=1,
            flags=re.DOTALL,
        )
    # Upsert header cells AB1, AC1 using style 189 (outside Table1 A1:W489 so inlineStr is valid)
    xml_data = _upsert_cell_in_row(xml_data, 1, "AB1", _make_cell_xml("AB1", "Số thùng cần trên line (1 line FUSER đạt 238 máy/ca, 15 xe)", "189"))
    xml_data = _upsert_cell_in_row(xml_data, 1, "AC1", _make_cell_xml("AC1", "Số thùng cần trên line (4 line đạt 238 máy/ca, 59 xe, Phương án B)", "189"))
    # Ensure readable widths for columns AB (28) and AC (29) idempotently without altering cols 1..27
    m_cols = re.search(r"<cols>(.*?)</cols>", xml_data, re.DOTALL)
    if m_cols:
        kept = [c for c in re.findall(r"<col\b[^>]*/>", m_cols.group(1)) if int(re.search(r'min="(\d+)"', c).group(1)) < 28]
        added = [
            '<col min="28" max="28" width="26" customWidth="1"/>',
            '<col min="29" max="29" width="28" customWidth="1"/>',
        ]
        xml_data = xml_data[: m_cols.start(1)] + "".join(kept + added) + xml_data[m_cols.end(1) :]
    for row_obj in plan["rows_488"]:
        r = int(row_obj["excel_row"])
        xml_data = _upsert_cell_in_row(xml_data, r, f"AB{r}", _make_cell_xml(f"AB{r}", int(row_obj["boxes_1line_238"]), "155"))
        xml_data = _upsert_cell_in_row(xml_data, r, f"AC{r}", _make_cell_xml(f"AC{r}", int(row_obj["boxes_4line_238"]), "155"))
    return xml_data


def _patch_tong_hop_with_plan(xml_th: str, plan: dict) -> str:
    """Update Tổng hợp!C2:E85 to baseline 500 boxes (preserving shared formulas) and append ALL-80-K table at G26:V113."""
    from collections import defaultdict

    rows = plan["rows_488"]
    extra_1 = plan["sol_1line_fuser"]["extra_by_part"]
    extra_4 = plan["sol_4line_pab"]["extra_by_part"]
    by_uk: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for item in rows:
        by_uk[(item["unit"], int(item["k_num"]))].append(item)

    def _cnt(unit: str, k_num: int, emap: dict[str, int]) -> dict[str, int | str]:
        sub = by_uk.get((unit, k_num), [])
        ctu_b = sum(int(x["boxes_on_line"]) + int(emap.get(x["part_no"], 0)) for x in sub if x["mode"] == "CTU")
        agv_b = sum(int(x["boxes_on_line"]) + int(emap.get(x["part_no"], 0)) for x in sub if x["mode"] == "AGV")
        amm_b = sum(int(x["boxes_on_line"]) + int(emap.get(x["part_no"], 0)) for x in sub if x["mode"] == "AMM")
        notes = [
            f"{x['part_no']} ({int(x['boxes_on_line'])}→{int(x['boxes_on_line']) + int(emap[x['part_no']])})"
            for x in sorted(sub, key=lambda i: (-int(emap.get(i["part_no"], 0)), i["part_no"]))
            if int(emap.get(x["part_no"], 0)) > 0
        ]
        return {"ctu": ctu_b, "agv": agv_b, "non": ctu_b + agv_b, "amm": amm_b, "tot": ctu_b + agv_b + amm_b, "note": "; ".join(notes)}

    # 1. Update original 5-column table C2:E85 strictly in place (preserve shared formulas in E2:E85!)
    r_orig = 2
    for unit in dr.UNITS_ORDER:
        tot_non = 0
        tot_amm = 0
        for k_num in range(1, 21):
            b0 = _cnt(unit, k_num, {})
            xml_th = _replace_cell_numeric(xml_th, f"C{r_orig}", int(b0["non"]))
            xml_th = _replace_cell_numeric(xml_th, f"D{r_orig}", int(b0["amm"]))
            xml_th = _replace_cell_cached_val_keep_formula(xml_th, f"E{r_orig}", int(b0["tot"]))
            tot_non += int(b0["non"])
            tot_amm += int(b0["amm"])
            r_orig += 1
        # Subtotal row (22, 43, 64, 85)
        xml_th = _replace_cell_numeric(xml_th, f"C{r_orig}", tot_non)
        xml_th = _replace_cell_numeric(xml_th, f"D{r_orig}", tot_amm)
        xml_th = _replace_cell_cached_val_keep_formula(xml_th, f"E{r_orig}", tot_non + tot_amm)
        r_orig += 1
    assert r_orig == 86, f"Expected r_orig=86 after updating Tổng hợp!C2:E85, got {r_orig}"

    # 2. Expand sheet dimension (keep <autoFilter ref="A1:E85"/> untouched!) and add column widths G..U (7..21)
    xml_th = re.sub(r'<dimension ref="A1:[A-Z]+\d+"/>', '<dimension ref="A1:U139"/>', xml_th, count=1)
    # Remove any previously inserted col specs >= 6 so re-running is idempotent
    m_cols = re.search(r"<cols>(.*?)</cols>", xml_th, re.DOTALL)
    if m_cols:
        kept_cols = [c for c in re.findall(r"<col\b[^>]*/>", m_cols.group(1)) if int(re.search(r'min="(\d+)"', c).group(1)) <= 5]
        new_widths = [
            (7, 18), (8, 14), (9, 15), (10, 18), (11, 16), (12, 15), (13, 13),
            (14, 15), (15, 18), (16, 16), (17, 15), (18, 14), (19, 13), (20, 25),
            (21, 56),
        ]
        added_cols = [f'<col min="{ci}" max="{ci}" width="{w}" customWidth="1"/>' for ci, w in new_widths]
        xml_th = xml_th[: m_cols.start(1)] + "".join(kept_cols + added_cols) + xml_th[m_cols.end(1) :]

    # Remove any previously appended cells in G..V for rows >= 26 (dropping empty rows > 85) for idempotency
    def _strip_g_to_v(xml_txt: str) -> str:
        out_parts: list[str] = []
        pos = 0
        for mr in re.finditer(r'(<row\b[^>]*\br="(\d+)"[^>]*>)(.*?)(</row>)', xml_txt, re.DOTALL):
            r_num = int(mr.group(2))
            if r_num < 26:
                continue
            out_parts.append(xml_txt[pos : mr.start()])
            inner = re.sub(r'<c\b[^>]*\br="(?:[G-V])\d+"[^>]*(?:/>|>.*?</c>)', "", mr.group(3), flags=re.DOTALL)
            if inner or r_num <= 85:
                out_parts.append(mr.group(1) + inner + mr.group(4))
            pos = mr.end()
        out_parts.append(xml_txt[pos:])
        return "".join(out_parts)

    def _set_row_height(xml_txt: str, row_num: int, height: float) -> str:
        pat = re.compile(rf'<row\b([^>]*\br="{row_num}"[^>]*)>')
        m = pat.search(xml_txt)
        if not m:
            return xml_txt
        attrs = re.sub(r'\s+(?:ht|customHeight)="[^"]*"', "", m.group(1))
        ht_str = f"{height:g}"
        return xml_txt[: m.start()] + f'<row{attrs} ht="{ht_str}" customHeight="1">' + xml_txt[m.end() :]

    xml_th = _strip_g_to_v(xml_th)

    # 3. Build Bảng 1 (4-line, 80 K) strictly at G26:U113 (15 cols G..U, ZERO '—' dashes, s="191" left-aligned for banners & Col U)
    p4_tot = int(plan["baseline_summary"]["total_boxes"]) + int(plan["sol_4line_pab"]["extra_boxes_total"])
    p1_tot = sum(int(x["boxes_1line_238"]) for x in rows if x["unit"] == "FUSER")
    f_base_tot = int(plan["baseline_summary"]["by_line"]["FUSER"]["total_boxes"])
    banner_title = f"BẢNG 1 — TỔNG HỢP CẢ 4 DÂY CHUYỀN (80 CÔNG ĐOẠN): MỨC CƠ SỞ (500 THÙNG) SO VỚI MỨC ĐỦ ĐẠT 238 MÁY/CA ({p4_tot} THÙNG, 59 XE)"
    banner_sub = (
        f"Tốc độ di chuyển: 30 m/phút cho cả CTU, AGV, AMM · 4 dây chuyền đạt 238 máy/ca (59 xe, Phương án B): {p4_tot} thùng (+{plan['sol_4line_pab']['extra_boxes_total']} thùng) · "
        f"Sức chứa tối đa mỗi công đoạn: 10 thùng ngoài Cellcon và 3 hộp Cellcon"
    )
    xml_th = _upsert_cell_in_row(xml_th, 26, "G26", _make_cell_xml("G26", banner_title, "191"))
    xml_th = _upsert_cell_in_row(xml_th, 27, "G27", _make_cell_xml("G27", banner_sub, "191"))

    hdrs_gu = [
        "Dây chuyền (UNIT/SUB)", "Công đoạn (K)",
        "Thùng Oricon (CTU)\nmức cơ sở", "Thùng ngoài Oricon (AGV)\nmức cơ sở", "Tổng ngoài Cellcon\nmức cơ sở", "Hộp Cellcon (AMM)\nmức cơ sở", "Tổng cộng\nmức cơ sở",
        "Thùng Oricon (CTU)\n4 line 238 máy/ca", "Thùng ngoài Oricon (AGV)\n4 line 238 máy/ca", "Tổng ngoài Cellcon\n4 line 238 máy/ca", "Hộp Cellcon (AMM)\n4 line 238 máy/ca", "Tổng cộng\n4 line 238 máy/ca",
        "Số thùng\ntăng thêm", "So với sức chứa tối đa\n(10 ngoài Cellcon / 3 Cellcon)", "Mã linh kiện cần tăng thêm thùng (4 line)",
    ]
    for off, h_txt in enumerate(hdrs_gu):
        cl = get_column_letter(7 + off)
        xml_th = _upsert_cell_in_row(xml_th, 28, f"{cl}28", _make_cell_xml(f"{cl}28", h_txt, "193"))
    xml_th = _set_row_height(xml_th, 28, 36)

    cur = 29
    sub_rows: list[int] = []
    for unit in dr.UNITS_ORDER:
        sr = cur
        for k_num in range(1, 21):
            b0 = _cnt(unit, k_num, {})
            b4 = _cnt(unit, k_num, extra_4)
            ov = []
            if int(b4["non"]) > dr.STATION_NON_CELLCON_MAX:
                ov.append(f"Vượt +{int(b4['non']) - dr.STATION_NON_CELLCON_MAX} thùng ngoài Cellcon")
            if int(b4["amm"]) > dr.STATION_CELLCON_MAX:
                ov.append(f"Vượt +{int(b4['amm']) - dr.STATION_CELLCON_MAX} hộp Cellcon")
            ov_txt = ", ".join(ov) if ov else "Đạt"
            cells_spec = [
                _make_cell_xml(f"G{cur}", unit, "194"),
                _make_cell_xml(f"H{cur}", f"K{k_num}", "194"),
                _make_cell_xml(f"I{cur}", int(b0["ctu"]), "195"),
                _make_cell_xml(f"J{cur}", int(b0["agv"]), "195"),
                _make_formula_cell_xml(f"K{cur}", f"I{cur}+J{cur}", int(b0["non"]), "195"),
                _make_cell_xml(f"L{cur}", int(b0["amm"]), "195"),
                _make_formula_cell_xml(f"M{cur}", f"K{cur}+L{cur}", int(b0["tot"]), "201"),
                _make_cell_xml(f"N{cur}", int(b4["ctu"]), "195"),
                _make_cell_xml(f"O{cur}", int(b4["agv"]), "195"),
                _make_formula_cell_xml(f"P{cur}", f"N{cur}+O{cur}", int(b4["non"]), "195"),
                _make_cell_xml(f"Q{cur}", int(b4["amm"]), "195"),
                _make_formula_cell_xml(f"R{cur}", f"P{cur}+Q{cur}", int(b4["tot"]), "201"),
                _make_formula_cell_xml(f"S{cur}", f"R{cur}-M{cur}", int(b4["tot"]) - int(b0["tot"]), "195"),
                _make_cell_xml(f"T{cur}", ov_txt, "194"),
                _make_cell_xml(f"U{cur}", b4["note"] or "Giữ nguyên mức cơ sở", "191"),
            ]
            for off, cxml in enumerate(cells_spec):
                cl = get_column_letter(7 + off)
                xml_th = _upsert_cell_in_row(xml_th, cur, f"{cl}{cur}", cxml)
            cur += 1
        er = cur - 1
        unit_sum_0 = {k: sum(int(_cnt(unit, kk, {})[k]) for kk in range(1, 21)) for k in ("ctu", "agv", "non", "amm", "tot")}
        unit_sum_4 = {k: sum(int(_cnt(unit, kk, extra_4)[k]) for kk in range(1, 21)) for k in ("ctu", "agv", "non", "amm", "tot")}
        over_u = sum(
            1 for kk in range(1, 21)
            if int(_cnt(unit, kk, extra_4)["non"]) > dr.STATION_NON_CELLCON_MAX or int(_cnt(unit, kk, extra_4)["amm"]) > dr.STATION_CELLCON_MAX
        )
        sub_cells = [
            _make_cell_xml(f"G{cur}", unit, "196"),
            _make_cell_xml(f"H{cur}", "Tổng cộng", "196"),
            _make_formula_cell_xml(f"I{cur}", f"SUM(I{sr}:I{er})", unit_sum_0["ctu"], "197"),
            _make_formula_cell_xml(f"J{cur}", f"SUM(J{sr}:J{er})", unit_sum_0["agv"], "197"),
            _make_formula_cell_xml(f"K{cur}", f"SUM(K{sr}:K{er})", unit_sum_0["non"], "197"),
            _make_formula_cell_xml(f"L{cur}", f"SUM(L{sr}:L{er})", unit_sum_0["amm"], "197"),
            _make_formula_cell_xml(f"M{cur}", f"SUM(M{sr}:M{er})", unit_sum_0["tot"], "201"),
            _make_formula_cell_xml(f"N{cur}", f"SUM(N{sr}:N{er})", unit_sum_4["ctu"], "197"),
            _make_formula_cell_xml(f"O{cur}", f"SUM(O{sr}:O{er})", unit_sum_4["agv"], "197"),
            _make_formula_cell_xml(f"P{cur}", f"SUM(P{sr}:P{er})", unit_sum_4["non"], "197"),
            _make_formula_cell_xml(f"Q{cur}", f"SUM(Q{sr}:Q{er})", unit_sum_4["amm"], "197"),
            _make_formula_cell_xml(f"R{cur}", f"SUM(R{sr}:R{er})", unit_sum_4["tot"], "201"),
            _make_formula_cell_xml(f"S{cur}", f"R{cur}-M{cur}", unit_sum_4["tot"] - unit_sum_0["tot"], "197"),
            _make_cell_xml(f"T{cur}", f"{over_u}/20 công đoạn vượt", "196"),
            _make_cell_xml(f"U{cur}", "", "196"),
        ]
        for off, cxml in enumerate(sub_cells):
            cl = get_column_letter(7 + off)
            xml_th = _upsert_cell_in_row(xml_th, cur, f"{cl}{cur}", cxml)
        sub_rows.append(cur)
        cur += 1

    # Grand total row 113
    assert cur == 113, f"Expected grand total row 113, got {cur}"
    gt_0 = {k: sum(int(_cnt(u, kk, {})[k]) for u in dr.UNITS_ORDER for kk in range(1, 21)) for k in ("ctu", "agv", "non", "amm", "tot")}
    gt_4 = {k: sum(int(_cnt(u, kk, extra_4)[k]) for u in dr.UNITS_ORDER for kk in range(1, 21)) for k in ("ctu", "agv", "non", "amm", "tot")}
    gt_cells = [
        _make_cell_xml(f"G{cur}", "TỔNG 4 LINE", "196"),
        _make_cell_xml(f"H{cur}", "80 công đoạn", "196"),
    ]
    for off, key in enumerate(("ctu", "agv", "non", "amm", "tot"), start=2):
        cl = get_column_letter(7 + off)
        gt_cells.append(_make_formula_cell_xml(f"{cl}{cur}", "+".join(f"{cl}{sr}" for sr in sub_rows), gt_0[key], "201" if key == "tot" else "197"))
    for off, key in enumerate(("ctu", "agv", "non", "amm", "tot"), start=7):
        cl = get_column_letter(7 + off)
        gt_cells.append(_make_formula_cell_xml(f"{cl}{cur}", "+".join(f"{cl}{sr}" for sr in sub_rows), gt_4[key], "201" if key == "tot" else "197"))
    gt_cells.extend([
        _make_formula_cell_xml(f"S{cur}", f"R{cur}-M{cur}", gt_4["tot"] - gt_0["tot"], "197"),
        _make_cell_xml(f"T{cur}", f"{len(plan['over_cap_4line'])}/80 công đoạn vượt", "196"),
        _make_cell_xml(f"U{cur}", f"Tăng {plan['sol_4line_pab']['extra_sku_count']} mã (+{plan['sol_4line_pab']['extra_boxes_total']} thùng)", "196"),
    ])
    for off, cxml in enumerate(gt_cells):
        cl = get_column_letter(7 + off)
        xml_th = _upsert_cell_in_row(xml_th, cur, f"{cl}{cur}", cxml)

    # 4. Build Bảng 2 (1-line FUSER standalone, K1..K20) strictly at G116:U139 (ZERO '—' dashes!)
    over_f1_list = plan["over_cap_1line_fuser"]
    over_f1_desc = ", ".join(f"{x['k']}: {x['non_cellcon']} thùng" for x in over_f1_list) if over_f1_list else "không có"
    b2_title = "BẢNG 2 — TRƯỜNG HỢP CHỈ CHẠY RIÊNG 1 DÂY CHUYỀN FUSER ĐẠT 238 MÁY/CA (15 XE: 4 ACR, 6 CTU, 4 AGV, 1 AMM — 3 DÂY CHUYỀN KIA KHÔNG CHẠY)"
    b2_sub = (
        f"Tổng FUSER tăng từ {f_base_tot} thùng (mức cơ sở) lên {p1_tot} thùng (+{p1_tot - f_base_tot} thùng tại {plan['sol_1line_fuser']['extra_sku_count']} mã) để đạt đủ 238 máy/ca · "
        f"Có {len(over_f1_list)}/20 công đoạn vượt sức chứa 10 thùng ngoài Cellcon ({over_f1_desc})"
    )
    xml_th = _upsert_cell_in_row(xml_th, 116, "G116", _make_cell_xml("G116", b2_title, "191"))
    xml_th = _upsert_cell_in_row(xml_th, 117, "G117", _make_cell_xml("G117", b2_sub, "191"))
    hdrs_f1 = [
        "Dây chuyền (UNIT/SUB)", "Công đoạn (K)",
        "Thùng Oricon (CTU)\nmức cơ sở", "Thùng ngoài Oricon (AGV)\nmức cơ sở", "Tổng ngoài Cellcon\nmức cơ sở", "Hộp Cellcon (AMM)\nmức cơ sở", "Tổng cộng\nmức cơ sở",
        "Thùng Oricon (CTU)\n1 line FUSER 238 máy/ca", "Thùng ngoài Oricon (AGV)\n1 line FUSER 238 máy/ca", "Tổng ngoài Cellcon\n1 line FUSER 238 máy/ca", "Hộp Cellcon (AMM)\n1 line FUSER 238 máy/ca", "Tổng cộng\n1 line FUSER 238 máy/ca",
        "Số thùng\ntăng thêm", "So với sức chứa tối đa\n(10 ngoài Cellcon / 3 Cellcon)", "Mã linh kiện cần tăng thêm thùng (1 line FUSER)",
    ]
    for off, h_txt in enumerate(hdrs_f1):
        cl = get_column_letter(7 + off)
        xml_th = _upsert_cell_in_row(xml_th, 118, f"{cl}118", _make_cell_xml(f"{cl}118", h_txt, "193"))
    xml_th = _set_row_height(xml_th, 118, 36)

    cur_f = 119
    f_sum_0 = {"ctu": 0, "agv": 0, "non": 0, "amm": 0, "tot": 0}
    f_sum_1 = {"ctu": 0, "agv": 0, "non": 0, "amm": 0, "tot": 0}
    for k_num in range(1, 21):
        b0 = _cnt("FUSER", k_num, {})
        b1 = _cnt("FUSER", k_num, extra_1)
        for key in ("ctu", "agv", "non", "amm", "tot"):
            f_sum_0[key] += int(b0[key])
            f_sum_1[key] += int(b1[key])
        ov_f = []
        if int(b1["non"]) > dr.STATION_NON_CELLCON_MAX:
            ov_f.append(f"Vượt +{int(b1['non']) - dr.STATION_NON_CELLCON_MAX} thùng ngoài Cellcon")
        if int(b1["amm"]) > dr.STATION_CELLCON_MAX:
            ov_f.append(f"Vượt +{int(b1['amm']) - dr.STATION_CELLCON_MAX} hộp Cellcon")
        ov_f_txt = ", ".join(ov_f) if ov_f else "Đạt"
        cells_f = [
            _make_cell_xml(f"G{cur_f}", "FUSER", "194"),
            _make_cell_xml(f"H{cur_f}", f"K{k_num}", "194"),
            _make_cell_xml(f"I{cur_f}", int(b0["ctu"]), "195"),
            _make_cell_xml(f"J{cur_f}", int(b0["agv"]), "195"),
            _make_formula_cell_xml(f"K{cur_f}", f"I{cur_f}+J{cur_f}", int(b0["non"]), "195"),
            _make_cell_xml(f"L{cur_f}", int(b0["amm"]), "195"),
            _make_formula_cell_xml(f"M{cur_f}", f"K{cur_f}+L{cur_f}", int(b0["tot"]), "201"),
            _make_cell_xml(f"N{cur_f}", int(b1["ctu"]), "195"),
            _make_cell_xml(f"O{cur_f}", int(b1["agv"]), "195"),
            _make_formula_cell_xml(f"P{cur_f}", f"N{cur_f}+O{cur_f}", int(b1["non"]), "195"),
            _make_cell_xml(f"Q{cur_f}", int(b1["amm"]), "195"),
            _make_formula_cell_xml(f"R{cur_f}", f"P{cur_f}+Q{cur_f}", int(b1["tot"]), "201"),
            _make_formula_cell_xml(f"S{cur_f}", f"R{cur_f}-M{cur_f}", int(b1["tot"]) - int(b0["tot"]), "195"),
            _make_cell_xml(f"T{cur_f}", ov_f_txt, "194"),
            _make_cell_xml(f"U{cur_f}", b1["note"] or "Giữ nguyên mức cơ sở", "191"),
        ]
        for off, cxml in enumerate(cells_f):
            cl = get_column_letter(7 + off)
            xml_th = _upsert_cell_in_row(xml_th, cur_f, f"{cl}{cur_f}", cxml)
        cur_f += 1

    assert cur_f == 139, f"Expected FUSER total row 139, got {cur_f}"
    gt_f_cells = [
        _make_cell_xml(f"G{cur_f}", "TỔNG 1 LINE FUSER", "196"),
        _make_cell_xml(f"H{cur_f}", "20 công đoạn", "196"),
    ]
    for off, key in enumerate(("ctu", "agv", "non", "amm", "tot"), start=2):
        cl = get_column_letter(7 + off)
        gt_f_cells.append(_make_formula_cell_xml(f"{cl}{cur_f}", f"SUM({cl}119:{cl}138)", f_sum_0[key], "201" if key == "tot" else "197"))
    for off, key in enumerate(("ctu", "agv", "non", "amm", "tot"), start=7):
        cl = get_column_letter(7 + off)
        gt_f_cells.append(_make_formula_cell_xml(f"{cl}{cur_f}", f"SUM({cl}119:{cl}138)", f_sum_1[key], "201" if key == "tot" else "197"))
    gt_f_cells.extend([
        _make_formula_cell_xml(f"S{cur_f}", f"R{cur_f}-M{cur_f}", f_sum_1["tot"] - f_sum_0["tot"], "197"),
        _make_cell_xml(f"T{cur_f}", f"{len(over_f1_list)}/20 công đoạn vượt", "196"),
        _make_cell_xml(f"U{cur_f}", f"Tăng {plan['sol_1line_fuser']['extra_sku_count']} mã (+{plan['sol_1line_fuser']['extra_boxes_total']} thùng)", "196"),
    ])
    for off, cxml in enumerate(gt_f_cells):
        cl = get_column_letter(7 + off)
        xml_th = _upsert_cell_in_row(xml_th, cur_f, f"{cl}{cur_f}", cxml)
    return xml_th


def patch_excel_lossless(src_xlsx: Path, dst_xlsx: Path, plan: dict | None = None) -> dict[str, int | str]:
    """Apply lossless XML updates (CTU 30 m/min, Col M, AGV instantaneous rule) to src_xlsx -> dst_xlsx."""
    ctu_rows, col_m_by_row, already_30m = _compute_col_m_after_30m(src_xlsx)
    wb_chk_cols = openpyxl.load_workbook(src_xlsx, data_only=True, read_only=True)
    ws_hdr = next(wb_chk_cols["Data"].iter_rows(min_row=1, max_row=1, values_only=True))
    dcol = dr.resolve_data_columns(ws_hdr, zero_based=False, include_optional_line_boxes=True)
    wb_chk_cols.close()

    col_r_let = get_column_letter(dcol["ctu_go_s"])
    col_u_let = get_column_letter(dcol["ctu_back_s"])
    col_m_let = get_column_letter(dcol["line_boxes_after"]) if "line_boxes_after" in dcol else "M"

    with zipfile.ZipFile(src_xlsx, "r") as zin:
        targets = _resolve_sheet_targets(zin)
        p_data = targets["Data"]
        p_total = targets["Total纏め"]
        p_tong_hop = targets["Tổng hợp"]
        p_cond = targets["điều kiện"]
        p_cond8 = targets.get("điều kiện ngưỡng và gom")
        p_draw1 = "xl/drawings/drawing1.xml"

        xml_data = zin.read(p_data).decode("utf-8")
        xml_total = zin.read(p_total).decode("utf-8")
        xml_tong_hop = zin.read(p_tong_hop).decode("utf-8")
        xml_cond = zin.read(p_cond).decode("utf-8")
        xml_cond8 = zin.read(p_cond8).decode("utf-8") if p_cond8 else None
        xml_draw1 = zin.read(p_draw1).decode("utf-8")

        # Update sheet "Tổng hợp" textbox cap: Max 11 -> Max 10 pcs ngoài cellcon (idempotent)
        old_cap_str = "Max: 3pcs cellcon và 11 pcs ngoài cellcon"
        new_cap_str = "Max: 3pcs cellcon và 10 pcs ngoài cellcon"
        if old_cap_str in xml_draw1:
            xml_draw1 = xml_draw1.replace(old_cap_str, new_cap_str)
        assert new_cap_str in xml_draw1, f"Expected {new_cap_str!r} in {p_draw1}"
        assert "11 pcs ngoài cellcon" not in xml_draw1, f"Stale '11 pcs ngoài cellcon' remained in {p_draw1}"

        ctu_r_patched = 0
        ctu_u_patched = 0
        if not already_30m:
            for r in ctu_rows:
                xml_data, ch_r = _replace_cell_ctu_speed_30(xml_data, f"{col_r_let}{r}")
                if ch_r:
                    ctu_r_patched += 1
                xml_data, ch_u = _replace_cell_ctu_speed_30(xml_data, f"{col_u_let}{r}")
                if ch_u:
                    ctu_u_patched += 1

        for r, m_val in col_m_by_row.items():
            xml_data = _replace_cell_numeric(xml_data, f"{col_m_let}{r}", m_val)

        xml_total = _set_cell_inline_str(xml_total, "K3", "Tốc độ di chuyển", default_row_num=3)
        xml_total = _set_cell_inline_str(xml_total, "K4", "30 m/phút (CTU, AGV, AMM)", default_row_num=4)

        # Update sheet "điều kiện" rows 1..24, 29, 30 (agreed 2026-12-18/19 threshold & batching rules; rows 35..44 kept bilingual intact)
        cond_updates = {
            1: "1. Cellcon (Cấp phát bằng AMM — tối đa 6 hộp/chuyến, 127 giây/hộp, cùng 1 hành lang)",
            2: "Mỗi vị trí mã linh kiện trên bàn luôn có 1 hộp đang dùng + 1 ô chờ trống (tối thiểu 2 vị trí hộp; sức chứa trung bình 2, tối đa 3 hộp Cellcon/ca thao tác), vì vậy được phép cấp sớm mà không phát sinh thêm giá kệ.",
            3: "Theo dõi 2 mốc thời gian cho từng mã: 配膳完了 (thời điểm đặt hộp đầy lên bàn) và 0になる時間 (giờ dự kiến hết hàng trên bàn).",
            4: "Ngưỡng kích hoạt từng mã tính riêng 1 mã: L / 30 m/phút + 127 giây + 2×Takt (230 giây). Giờ xe cần xuất phát = giờ dự kiến hết hàng trên bàn trừ đi thời gian cấp hàng; khi gom chuyến nhiều mã thực tế tính theo số mã gom thực tế trong chuyến × 127 giây.",
            5: "Quy tắc gom nhóm 3 bước của AMM (chốt họp 18–19/12 với Hanazaki-san):",
            6: "Bước 1 — Chọn mốc giờ xe cần xuất phát sớm nhất trong các mã chưa phục vụ thuộc CÙNG 1 hành lang (FUSER+CONVEYING hoặc DLP+IMAGE). Bước 2 — Lọc các mã có tín hiệu cấp phát trước mốc này và còn ô chờ trống trên bàn (tồn thực tế <= số hộp định mức), sắp xếp theo giờ dự kiến hết hàng trên bàn tăng dần, gom tối đa 6 mã/chuyến (1 khay HAN-CON 2×3); khi gom nhiều điểm dừng phải lùi sớm giờ xuất phát để kịp giờ hết hàng sớm nhất.",
            7: "Bước 3 — Cộng dồn phần cấp sớm: với mã được giao sớm hơn giờ dự kiến hết hàng do đi cùng chuyến, tồn mới = lượng tồn còn lại trong hộp đang dùng + lượng linh kiện hộp phát mới để tính lại thời điểm kích hoạt xe kế tiếp.",
            8: "Khi lượng tồn kho tại bàn giảm xuống ngưỡng (Đường thông 1 mã + 2×Takt = 230 giây), phát yêu cầu cấp phát để kiểm tra điều kiện gom cùng hành lang.",
            9: "2. Các linh kiện không thuộc ORICON (Cấp phát bằng AGV — tối đa 3 thùng/chuyến, 30 m/phút, cùng 1 hành lang)",
            10: "Mỗi mã linh kiện ngoài Oricon KHÔNG có ô chờ trống dự phòng như AMM, nên chỉ thiết lập ngưỡng tồn kho tại dây chuyền và KHÔNG kéo sớm quá 2×Takt.",
            11: "Công thức thiết lập ngưỡng tồn kho đầu vào cho từng mã riêng lẻ (gồm biên đệm kẹt đường/lỗi 2×Takt = 230 giây):",
            12: "Thời gian chuẩn bị tại kho: công thức ngưỡng 1 mã dùng 100 giây (Chuẩn bị 100 giây + L/30 + cấp và thu hồi vỏ 100 giây + 230 giây); khi xe gom chuyến thực tế (1 đến 3 mã) tính ĐỘNG theo số mã gom thực tế trong chuyến × 100 giây (1 thùng = 100 giây, 2 thùng = 200 giây, 3 thùng = 300 giây).",
            13: "Thời gian di chuyển tuần tự trên cùng 1 hành lang từ kho đến từng điểm dừng (30 m/phút; ví dụ Kho -> K1 100 m -> K3 +10 m) + thao tác cấp và thu hồi vỏ rỗng (100 giây/thùng gồm 43 giây XYZ + 14 giây đi gầm bàn + 43 giây thu vỏ).",
            14: "Phạm vi gom nhóm (chốt họp 18–19/12): chỉ gom các yêu cầu nằm trên CÙNG 1 HÀNH LANG VẬN CHUYỂN (FUSER+CONVEYING hoặc DLP+IMAGE), KHÔNG bắt buộc cùng công đoạn K.",
            15: "Quy tắc gom nhóm trong cửa sổ đệm 2×Takt = 230 giây (KHÔNG chờ gom 300 giây, KHÔNG kéo sớm > 230 giây):",
            16: "Tại thời điểm xe AGV cần xuất phát: chỉ gom tối đa 3 thùng có giờ cần xuất phát bằng nhau hoặc muộn hơn trong vòng 230 giây (2×Takt) trên cùng hành lang. Thời gian chuẩn bị kho tính động theo số mã gom thực tế trong chuyến × 100 giây, giao tuần tự theo thứ tự vị trí trên nhánh và cộng dồn phần cấp sớm nếu có.",
            17: "Ví dụ cụ thể trên sheet điều kiện ngưỡng và gom (cùng hành lang, cửa sổ 2×Takt = 230 giây):",
            18: "- Mã A (10:40), B (10:40) và C (10:42, chênh +2 phút <= 2×Takt): gom chung 1 chuyến 3 thùng (xuất phát 10:42, chuẩn bị 300 giây).",
            19: "- Mã D (10:50) và E (10:51, chênh +1 phút <= 2×Takt): gom chung 1 chuyến 2 thùng (xuất phát 10:51, chuẩn bị 200 giây).",
            20: "- Mã F (11:02) và G (12:30): cách xa > 2×Takt -> chạy lẻ từng chuyến (100 giây chuẩn bị).",
            21: "- Tuyến chạy thực tế: đi tuần tự Kho -> K1 (100 m) -> K3 (+10 m), không chạy vòng chéo giữa 2 nhánh FUSER+CONVEYING và DLP+IMAGE.",
            22: "Đã cập nhật trực tiếp vào mô phỏng DES (Python + trình duyệt): AGV gom cửa sổ 2×Takt (230 giây) cùng hành lang, AMM chủ động gom tối đa 6 mã cùng hành lang, tốc độ 30 m/phút toàn bộ thiết bị (CTU, AGV, AMM).",
            23: "3. Về việc cấp phát Oricon・Hancon bằng CTU (cấp lẻ từng mã, không gom nhiều mã)",
            24: "Ngưỡng tồn kho tính theo tổng thời gian cấp 1 thùng Oricon・Hancon: ACR 340 giây + băng tải 194 giây (đệm 20 thùng) + CTU lấy 13 giây + di chuyển (L / 30 m/phút) + đổi 2 cánh tay đồng thời 13 giây + biên đệm 2×Takt (230 giây).",
            29: "5. Tốc độ di chuyển & phạm vi hành lang (cập nhật 19/12): TẤT CẢ thiết bị di chuyển (CTU, AGV và AMM) đều chạy trung bình 30 m/phút (0,50 m/s = 2,0 giây/m). Hành lang giữa rộng 0,86 m (1 làn không vượt), lối thoát hiểm giữa 2 công đoạn K rộng 600 mm. Cả AGV và AMM chỉ gom nhóm trong CÙNG 1 HÀNH LANG (FUSER+CONVEYING hoặc DLP+IMAGE), không phân biệt công đoạn K.",
            30: "6. Sức chứa ca thao tác & nguyên tắc trả vỏ (chốt 19/12 theo sheet Tổng hợp): trung bình 2 hộp Cellcon & 9 thùng ngoài Cellcon (1 trên mặt bàn xanh + 1 tầng 2 bên cao giá cải tiến + 1 tầng 1 bên thấp + 3 giá AGV trái + 3 giá AGV phải); tối đa 3 hộp Cellcon & 10 thùng ngoài Cellcon (chỉ nâng bên thấp đối diện từ 1 lên 2 tầng phẳng = 1+1+2+3+3 = 10, KHÔNG phải 11). Ca thao tác có Oricon luôn để trống vị trí 1–2–3 (gầm STD & tầng 1 bên cao giá cải tiến) để trả vỏ Oricon cho CTU; thùng ngoài Oricon trả dưới gầm bàn thao tác. Khi thiếu hàng hiển thị sản lượng thực tế chậm tiến độ (kế hoạch so với thực tế, ví dụ 238 so với 223 máy) thay vì đóng băng mô hình.",
        }
        for r_num, txt in cond_updates.items():
            xml_cond = _set_cell_inline_str(xml_cond, f"A{r_num}", txt, default_row_num=r_num)

        # Fix AutoFill +1h typo in sheet 8 ("điều kiện ngưỡng và gom"): E13:E16 -> 10:45, E18:E19 -> 11:20
        if xml_cond8 is not None:
            for ref in ("E13", "E14", "E15", "E16"):
                xml_cond8 = _replace_cell_numeric(xml_cond8, ref, 10.75 / 24.0)
            for ref in ("E18", "E19"):
                xml_cond8 = _replace_cell_numeric(xml_cond8, ref, (11 * 60 + 20) / 1440.0)
            xml_cond8 = _normalize_sheetdata_order(xml_cond8)

        if plan is not None:
            m1_ss_idx = None
            if "xl/sharedStrings.xml" in zin.namelist():
                ss_xml = zin.read("xl/sharedStrings.xml").decode("utf-8")
                for si_i, si_blk in enumerate(re.findall(r"<si\b[^>]*>.*?</si>", ss_xml, re.DOTALL)):
                    if "Số lượng thùng trên line sau" in si_blk:
                        m1_ss_idx = str(si_i)
                        break
            xml_data = _patch_data_with_plan(xml_data, plan, m1_ss_idx=m1_ss_idx)
            xml_tong_hop = _patch_tong_hop_with_plan(xml_tong_hop, plan)

        xml_data = _normalize_sheetdata_order(xml_data)
        xml_total = _normalize_sheetdata_order(xml_total)
        xml_tong_hop = _normalize_sheetdata_order(xml_tong_hop)
        xml_cond = _normalize_sheetdata_order(xml_cond)

        tmp_out = dst_xlsx.with_suffix(".tmp.xlsx")
        dst_xlsx.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(tmp_out, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                if item.filename == p_data:
                    zout.writestr(item, xml_data.encode("utf-8"))
                elif item.filename == p_total:
                    zout.writestr(item, xml_total.encode("utf-8"))
                elif item.filename == p_tong_hop:
                    zout.writestr(item, xml_tong_hop.encode("utf-8"))
                elif item.filename == p_cond:
                    zout.writestr(item, xml_cond.encode("utf-8"))
                elif p_cond8 is not None and item.filename == p_cond8 and xml_cond8 is not None:
                    zout.writestr(item, xml_cond8.encode("utf-8"))
                elif item.filename == p_draw1:
                    zout.writestr(item, xml_draw1.encode("utf-8"))
                else:
                    zout.writestr(item, zin.read(item.filename))

    # Strict lossless verification before replacing target
    with zipfile.ZipFile(src_xlsx, "r") as zs, zipfile.ZipFile(tmp_out, "r") as zd:
        src_media = sorted(n for n in zs.namelist() if n.startswith(("xl/drawings/", "xl/media/")))
        dst_media = sorted(n for n in zd.namelist() if n.startswith(("xl/drawings/", "xl/media/")))
        assert src_media == dst_media, f"Drawings/media mismatch: {len(src_media)} vs {len(dst_media)}"

    shutil.move(str(tmp_out), str(dst_xlsx))

    # Post-write value verification via openpyxl
    wb_v = openpyxl.load_workbook(dst_xlsx, data_only=True)
    ws_dv = wb_v["Data"]
    ws_cv = wb_v["điều kiện"]
    assert sum(int(ws_dv.cell(r, dcol["line_boxes_after"]).value) for r in col_m_by_row) == sum(col_m_by_row.values())
    assert "30 m/phút" in str(ws_cv["A29"].value)
    assert "KHÔNG chờ gom 300 giây" in str(ws_cv["A15"].value)
    assert "10 thùng ngoài Cellcon" in str(ws_cv["A30"].value)
    assert "lùi sớm" in str(ws_cv["A6"].value)
    wb_v.close()
    with zipfile.ZipFile(dst_xlsx, "r") as zchk:
        d1_txt = zchk.read("xl/drawings/drawing1.xml").decode("utf-8")
        assert "Max: 3pcs cellcon và 10 pcs ngoài cellcon" in d1_txt
        assert "11 pcs ngoài cellcon" not in d1_txt
    _verify_ooxml_strict_order(dst_xlsx)

    return {
        "ctu_r_patched": ctu_r_patched,
        "ctu_u_patched": ctu_u_patched,
        "col_m_sum": sum(col_m_by_row.values()),
        "sha16": sha256_prefix(dst_xlsx),
    }


def main() -> None:
    write_nas = "--write-nas" in sys.argv
    pull_nas = "--pull-nas" in sys.argv
    apply_plan = "--apply-plan" in sys.argv
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    bak_proj = BACKUP_DIR / "Dữ liệu mô phỏng 4 line 1 (2) - backup_pre_20261218.xlsx"
    if pp.EXCEL_SRC.exists() and not bak_proj.exists():
        shutil.copy2(pp.EXCEL_SRC, bak_proj)
        print(f"Backed up old project Excel -> {bak_proj}")

    if pull_nas:
        if NAS_EXCEL.exists():
            bak_nas = BACKUP_DIR / "NAS_Dữ liệu mô phỏng 4 line 1 (2) - backup_pre_20261218.xlsx"
            if not bak_nas.exists():
                shutil.copy2(NAS_EXCEL, bak_nas)
                print(f"Backed up original NAS Excel -> {bak_nas}")
            shutil.copy2(NAS_EXCEL, pp.EXCEL_SRC)
            print(f"Synced NAS Excel ({NAS_EXCEL.stat().st_size:,} B) -> {pp.EXCEL_SRC}")
        else:
            print(f"WARNING: NAS path not reachable: {NAS_EXCEL}; patching existing {pp.EXCEL_SRC}")

    plan = None
    plan_path = pp.DES_DIR / "layout_boxes_238_plan.json"
    if apply_plan:
        if not plan_path.exists():
            raise FileNotFoundError(f"Missing layout plan JSON: {plan_path} (run export_line_boxes.py first)")
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        print(f"Loaded layout plan JSON: {plan_path} (baseline={plan['baseline_summary']['total_boxes']} boxes)")

    stats = patch_excel_lossless(pp.EXCEL_SRC, pp.EXCEL_SRC, plan=plan)
    print(f"Patched project source Excel: {stats} ({pp.EXCEL_SRC.stat().st_size:,} B)")

    shutil.copy2(pp.EXCEL_SRC, pp.FILLED_COL_L_XLSX)
    print(f"Synced report copy -> {pp.FILLED_COL_L_XLSX}")

    if write_nas and NAS_EXCEL.exists():
        shutil.copy2(pp.EXCEL_SRC, NAS_EXCEL)
        print(f"Synced patched Excel -> NAS ({NAS_EXCEL}) | sha16={sha256_prefix(NAS_EXCEL)}")


if __name__ == "__main__":
    main()
