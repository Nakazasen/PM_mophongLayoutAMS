"""Sync updated NAS customer Excel into the project and losslessly XML-patch
the agreed 2026-12-18 conditions (instantaneous AGV batching, same-branch AGV/AMM,
CTU speed = 30 m/min, and updated Column M after-change container counts) while
preserving 100% of embedded CAD drawings, images, shapes, and formatting.
"""

from __future__ import annotations

import hashlib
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
    val_str = str(int(new_val)) if isinstance(new_val, int) else f"{new_val:.6f}".rstrip("0").rstrip(".")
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
        # Insert cell inside an existing <row r="N"> or insert new <row r="N"> before next row
        pat_row = re.compile(rf'(<row\b[^>]*\br="{default_row_num}"[^>]*>)(.*?)(</row>)', re.DOTALL)
        mr = pat_row.search(xml_text)
        if mr:
            return xml_text[: mr.end(2)] + f'<c r="{ref}" t="inlineStr"><is><t>{escaped}</t></is></c>' + xml_text[mr.end(2) :]
        pat_next = re.compile(rf'<row\b[^>]*\br="{default_row_num + 1}"')
        mn = pat_next.search(xml_text)
        new_row = f'<row r="{default_row_num}"><c r="{ref}" t="inlineStr"><is><t>{escaped}</t></is></c></row>'
        if mn:
            return xml_text[: mn.start()] + new_row + xml_text[mn.start() :]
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
            base_lt = go_s + dr.AMM_MAX_BATCH * amm_op
            mode = "AMM"
        elif f_agv:
            go_m = max(40.0, float(ws_v.cell(r, dcol["agv_go_m"]).value))
            go_s = go_m / dr.SPEED_M_S
            base_lt = dr.AGV_BATCH_WINDOW_S + go_s + dr.AGV_LINE_OP_S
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


def patch_excel_lossless(src_xlsx: Path, dst_xlsx: Path) -> dict[str, int | str]:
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
        p_cond = targets["điều kiện"]

        xml_data = zin.read(p_data).decode("utf-8")
        xml_total = zin.read(p_total).decode("utf-8")
        xml_cond = zin.read(p_cond).decode("utf-8")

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

        xml_total = _set_cell_inline_str(xml_total, "K4", "CTU: 30m/phút · AGV/AMM: 25m/phút")

        # Update sheet "điều kiện" rows 12..22 (AGV instantaneous batching rule) + row 29 (CTU 30 m/min & same-branch)
        cond_updates = {
            12: "Thời gian AGV chuẩn bị thùng tại kho tính ĐỘNG theo đúng số lệnh có mặt tại cùng thời điểm phát lệnh (100 s/thùng: 1 thùng = 100 s, 2 thùng = 200 s, 3 thùng = 300 s; không chờ 300 s).",
            13: "Thời gian AGV di chuyển từ kho đến dây chuyền (25 m/phút) và hoàn tất việc cấp phát + thu hồi vỏ rỗng (100 s/thùng) tại từng điểm dừng trên cùng 1 nhánh.",
            14: "Khi lượng tồn kho đạt đến ngưỡng này, yêu cầu cấp phát sẽ được phát ra (cả AGV và AMM chỉ gom nhóm trong CÙNG 1 NHÁNH: FUSER+CONVEYING hoặc DLP+IMAGE).",
            15: "Quy tắc gom nhóm tức thời của AGV (tính theo thời điểm, KHÔNG chờ gom 300 giây):",
            16: "Tại đúng thời điểm AGV nhận lệnh xuất phát (t): nếu đang có đồng thời 3 yêu cầu khác công đoạn trên cùng nhánh (A, B, C) thì gom cả 3 (tốn 300 s); nếu có 2 (A, B) thì gom 2 (tốn 200 s); nếu chỉ có 1 (A) thì chỉ chuẩn bị 1 thùng A (tốn 100 s) rồi xuất phát ngay.",
            17: "Ví dụ cụ thể (cập nhật 18/12):",
            18: "- Lúc 11:00:00 nhận đồng thời tín hiệu A, B, C (khác công đoạn, cùng nhánh) -> AGV chuẩn bị cả 3 thùng tốn 300 s rồi khởi hành.",
            19: "- Lúc 11:00:00 nhận đồng thời tín hiệu A, B -> AGV chuẩn bị 2 thùng tốn 200 s rồi khởi hành ngay (không chờ thêm 100 s).",
            20: "- Lúc 11:00:00 chỉ nhận tín hiệu linh kiện A -> AGV chỉ chuẩn bị thùng A (100 s) rồi xuất phát ngay.",
            21: "- Nếu ở giây thứ 99 (trong lúc AGV đang lấy thùng A) mới phát sinh tín hiệu linh kiện B -> KHÔNG gom chung vào xe đang lấy A; xe chở A đi ngay, còn B sẽ được chuyến AGV tiếp theo phục vụ.",
            22: "Trong trường hợp có từ 3 yêu cầu khác công đoạn cùng nhánh tại cùng thời điểm, AGV gom tối đa 3 thùng trong 1 chuyến (biên tối đa 300 s dùng để đặt ngưỡng dự phòng đầu vào).",
            29: "5. Tốc độ di chuyển & phạm vi gom nhóm (cập nhật 18/12): CTU chạy trung bình 30 m/phút (0,50 m/s, trung bình đi thẳng nhanh & vào cua chậm); AGV và AMM chạy 25 m/phút (0,4167 m/s). Cả AGV và AMM chỉ gom nhóm trong CÙNG 1 NHÁNH (nhánh trên FUSER+CONVEYING hoặc nhánh dưới DLP+IMAGE), không gom chéo 2 nhánh.",
        }
        for r_num, txt in cond_updates.items():
            xml_cond = _set_cell_inline_str(xml_cond, f"A{r_num}", txt, default_row_num=r_num)

        tmp_out = dst_xlsx.with_suffix(".tmp.xlsx")
        dst_xlsx.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(tmp_out, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                if item.filename == p_data:
                    zout.writestr(item, xml_data.encode("utf-8"))
                elif item.filename == p_total:
                    zout.writestr(item, xml_total.encode("utf-8"))
                elif item.filename == p_cond:
                    zout.writestr(item, xml_cond.encode("utf-8"))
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
    wb_v.close()

    return {
        "ctu_r_patched": ctu_r_patched,
        "ctu_u_patched": ctu_u_patched,
        "col_m_sum": sum(col_m_by_row.values()),
        "sha16": sha256_prefix(dst_xlsx),
    }


def main() -> None:
    write_nas = "--write-nas" in sys.argv
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    bak_proj = BACKUP_DIR / "Dữ liệu mô phỏng 4 line 1 (2) - backup_pre_20261218.xlsx"
    if pp.EXCEL_SRC.exists() and not bak_proj.exists():
        shutil.copy2(pp.EXCEL_SRC, bak_proj)
        print(f"Backed up old project Excel -> {bak_proj}")

    if NAS_EXCEL.exists():
        bak_nas = BACKUP_DIR / "NAS_Dữ liệu mô phỏng 4 line 1 (2) - backup_pre_20261218.xlsx"
        if not bak_nas.exists():
            shutil.copy2(NAS_EXCEL, bak_nas)
            print(f"Backed up original NAS Excel -> {bak_nas}")
        # Sync updated NAS Excel into project source FIRST, then patch conditions
        shutil.copy2(NAS_EXCEL, pp.EXCEL_SRC)
        print(f"Synced NAS Excel ({NAS_EXCEL.stat().st_size:,} B) -> {pp.EXCEL_SRC}")
    else:
        print(f"WARNING: NAS path not reachable: {NAS_EXCEL}; patching existing {pp.EXCEL_SRC}")

    stats = patch_excel_lossless(pp.EXCEL_SRC, pp.EXCEL_SRC)
    print(f"Patched project source Excel: {stats} ({pp.EXCEL_SRC.stat().st_size:,} B)")

    shutil.copy2(pp.EXCEL_SRC, pp.FILLED_COL_L_XLSX)
    print(f"Synced report copy -> {pp.FILLED_COL_L_XLSX}")

    if write_nas and NAS_EXCEL.exists():
        shutil.copy2(pp.EXCEL_SRC, NAS_EXCEL)
        print(f"Synced patched Excel -> NAS ({NAS_EXCEL}) | sha16={sha256_prefix(NAS_EXCEL)}")


if __name__ == "__main__":
    main()
