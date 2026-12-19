"""Build canonical 5-slide Vietnamese & Japanese workflow PPTX decks from the approved designer template.

Template:
  phan-tich/templates/Bao_cao_nguong_ton_kho_va_gom_nhom_cap_phat_template.pptx
  (byte-identical copy of colleague/requester's approved 5-slide deck)

Outputs (single canonical VI + JP pair in bao-cao/, matching NAS 1:1):
  - bao-cao/Bao_cao_nguong_ton_kho_va_gom_nhom_cap_phat.pptx
  - bao-cao/Bao_cao_nguong_ton_kho_va_gom_nhom_cap_phat - JP.pptx

Optional `--write-nas`:
  Also publishes both VI and JP decks to the PE Dept Layout folder on NAS.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pptx import Presentation
from pptx.oxml.ns import qn
from pptx.util import Pt

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import project_paths as pp  # noqa: E402

TEMPLATE_PPTX = SCRIPT_DIR / "templates" / "Bao_cao_nguong_ton_kho_va_gom_nhom_cap_phat_template.pptx"
CHART_DIR = Path(os.environ.get("WORKFLOW_CHART_DIR", Path(tempfile.gettempdir()) / "ams_workflow_charts_v3"))
CHART_DIR.mkdir(parents=True, exist_ok=True)

OUT_VI_MAIN = pp.WORKFLOW_SLIDES_VI_PPTX
OUT_JP_MAIN = pp.WORKFLOW_SLIDES_JP_PPTX

NAS_DIR = Path(
    r"\\fstvn01\Data\10_Production Engineering Department(製造技術部)"
    r"\02.製造技術課\PE Dept\13. TRAINNING-教育\5. Tài liệu đào tạo phòng PTHTCT\Layout"
)
NAS_VI = NAS_DIR / "Bao_cao_nguong_ton_kho_va_gom_nhom_cap_phat.pptx"
NAS_JP = NAS_DIR / "Bao_cao_nguong_ton_kho_va_gom_nhom_cap_phat - JP.pptx"

HEX_NAVY = "#0F223D"
HEX_WHITE = "#FFFFFF"
HEX_BORDER = "#D8E0EA"
HEX_MUTED = "#4E5D73"
HEX_CTU = "#1D5B9B"
HEX_AGV = "#D97706"
HEX_AMM = "#0D9488"
HEX_RED = "#C81E2B"
HEX_GREEN = "#15803D"
HEX_RED_BG = "#FEF2F2"
HEX_BLUE_BG = "#EFF6FF"
HEX_AMB_BG = "#FFFBEB"


def configure_mpl(lang: str) -> None:
    fonts = (
        ["Yu Gothic", "Meiryo", "Segoe UI", "DejaVu Sans"]
        if lang == "jp"
        else ["Segoe UI", "Yu Gothic", "Meiryo", "DejaVu Sans"]
    )
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": fonts,
        "axes.unicode_minus": False,
        "figure.facecolor": HEX_WHITE,
        "axes.facecolor": HEX_WHITE,
        "savefig.dpi": 300,
    })


def make_amm_gantt_chart(path: Path, w_in: float, h_in: float, lang: str) -> Path:
    """Slide 3 chart: 2 AMM trips (A-E depart 10:45, F-H depart 11:20)."""
    is_jp = lang == "jp"
    configure_mpl(lang)
    fig, ax = plt.subplots(figsize=(w_in, h_in))
    fig.patch.set_facecolor(HEX_WHITE)
    ax.set_facecolor("#FAFCFF")

    def hm(h: int, m: int) -> float:
        return h + m / 60.0

    data = [
        (7, "A", hm(10, 0), hm(10, 45), hm(10, 45), 1, 0),
        (6, "B", hm(10, 10), hm(10, 50), hm(10, 45), 1, 5),
        (5, "C", hm(10, 20), hm(10, 55), hm(10, 45), 1, 10),
        (4, "D", hm(10, 30), hm(11, 0), hm(10, 45), 1, 15),
        (3, "E", hm(10, 40), hm(11, 5), hm(10, 45), 1, 20),
        (2, "F", hm(10, 50), hm(11, 20), hm(11, 20), 2, 0),
        (1, "G", hm(11, 0), hm(11, 30), hm(11, 20), 2, 10),
        (0, "H", hm(11, 10), hm(11, 40), hm(11, 20), 2, 20),
    ]

    ax.axhspan(2.55, 7.6, color=HEX_AMB_BG, alpha=0.55, zorder=0)
    ax.axhspan(-0.55, 2.45, color=HEX_BLUE_BG, alpha=0.65, zorder=0)

    t_dep1, t_dep2 = hm(10, 45), hm(11, 20)
    ax.axvline(t_dep1, color=HEX_RED, lw=1.9, ls="--", zorder=2)
    ax.axvline(t_dep2, color=HEX_CTU, lw=1.9, ls="--", zorder=2)

    ax.text(
        t_dep1, 7.72,
        "便1 出発: 10:45" if is_jp else "Chuyến 1 đi: 10:45",
        ha="center", va="bottom", fontsize=7.2, fontweight="bold", color=HEX_RED,
        bbox=dict(boxstyle="round,pad=0.18", facecolor=HEX_RED_BG, edgecolor=HEX_RED, lw=0.9),
    )
    ax.text(
        t_dep2, 7.72,
        "便2 出発: 11:20" if is_jp else "Chuyến 2 đi: 11:20",
        ha="center", va="bottom", fontsize=7.2, fontweight="bold", color=HEX_CTU,
        bbox=dict(boxstyle="round,pad=0.18", facecolor=HEX_BLUE_BG, edgecolor=HEX_CTU, lw=0.9),
    )

    for ry, _code, t_sig, t_need, t_act, grp, early_m in data:
        col = HEX_AGV if grp == 1 else HEX_CTU
        ax.plot([t_sig, t_act], [ry, ry], color=col, lw=4.5, alpha=0.75, solid_capstyle="round", zorder=3)
        if early_m > 0:
            ax.plot([t_act, t_need], [ry, ry], color=HEX_GREEN, lw=6.0, alpha=0.9, solid_capstyle="round", zorder=4)
            ax.text(
                t_need + 0.025, ry,
                f"+{early_m} 分早" if is_jp else f"+{early_m} ph sớm",
                va="center", ha="left", fontsize=6.9, fontweight="bold", color=HEX_GREEN,
            )
        else:
            ax.text(
                t_need + 0.025, ry,
                "定時" if is_jp else "đúng giờ",
                va="center", ha="left", fontsize=6.8, fontweight="bold", color=HEX_MUTED,
            )
        ax.scatter([t_sig], [ry], s=60, color=HEX_WHITE, edgecolor=col, lw=1.8, zorder=5)
        ax.scatter([t_need], [ry], s=58, color=col, edgecolor=HEX_WHITE, lw=1.0, zorder=5)

    h_sig = plt.Line2D(
        [0], [0], marker="o", color="w",
        label="信号発生時刻" if is_jp else "Tín hiệu cấp xong",
        markerfacecolor=HEX_WHITE, markeredgecolor=HEX_NAVY, markeredgewidth=1.6, markersize=6.8,
    )
    h_need = plt.Line2D(
        [0], [0], marker="o", color="w",
        label="個別必要出発時刻" if is_jp else "Giờ cần đi riêng",
        markerfacecolor=HEX_AGV, markersize=7.2,
    )
    h_early = plt.Line2D(
        [0], [0], color=HEX_GREEN, lw=5.0,
        label="前倒し供給分（残数加算）" if is_jp else "Phần phát sớm (cộng dồn)",
    )
    ax.legend(
        handles=[h_sig, h_need, h_early],
        loc="upper center", bbox_to_anchor=(0.48, -0.11),
        ncol=3 if not is_jp else 2, frameon=False, fontsize=6.9 if is_jp else 7.1,
    )

    ax.set_yticks([r[0] for r in data])
    ax.set_yticklabels([f"{'品番' if is_jp else 'Mã'} {r[1]}" for r in data], fontsize=8.0, fontweight="bold", color=HEX_NAVY)
    xticks = [hm(10, 0), hm(10, 15), hm(10, 30), hm(10, 45), hm(11, 0), hm(11, 15), hm(11, 30), hm(11, 45)]
    ax.set_xticks(xticks)
    ax.set_xticklabels(["10:00", "10:15", "10:30", "10:45", "11:00", "11:15", "11:30", "11:45"], fontsize=7.5)
    ax.set_xlim(hm(9, 55), hm(12, 3))
    ax.set_ylim(-0.6, 8.25)
    ax.grid(axis="x", linestyle=":", color="#CBD5E1", zorder=1)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.spines["left"].set_color(HEX_BORDER)
    ax.spines["bottom"].set_color(HEX_BORDER)
    ax.set_title(
        "AMM 2便のタイムライン（A〜E は 10:45 出発、F〜H は 11:20 出発）"
        if is_jp else "Biểu đồ 2 chuyến AMM (A đến E cùng đi 10:45, F đến H cùng đi 11:20)",
        fontsize=8.3 if is_jp else 8.6, fontweight="bold", color=HEX_NAVY, pad=10,
    )
    fig.savefig(path, dpi=300, bbox_inches="tight", pad_inches=0.06, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_agv_window_chart(path: Path, w_in: float, h_in: float, lang: str) -> Path:
    """Slide 4 chart: 1-row broken-axis AGV batching window timeline (matches approved Slide 4 crop)."""
    is_jp = lang == "jp"
    configure_mpl(lang)
    fig = plt.figure(figsize=(w_in, h_in))
    fig.patch.set_facecolor(HEX_WHITE)
    gs = fig.add_gridspec(1, 2, width_ratios=[4.3, 1.0], wspace=0.06)
    ax1 = fig.add_subplot(gs[0, 0])
    ax1r = fig.add_subplot(gs[0, 1], sharey=ax1)

    ax1.set_facecolor("#FAFCFF")
    ax1r.set_facecolor("#FAFCFF")

    def mm(m: float) -> float:
        return 10.0 + m / 60.0

    ax1.axvspan(mm(40), mm(42), color=HEX_BLUE_BG, alpha=0.95, zorder=1)
    ax1.axvspan(mm(50), mm(52), color=HEX_AMB_BG, alpha=0.95, zorder=1)
    ax1.axvline(mm(42), color=HEX_CTU, lw=1.7, ls="--", zorder=2)
    ax1.axvline(mm(51), color=HEX_AGV, lw=1.7, ls="--", zorder=2)
    ax1.axvline(mm(62), color=HEX_AMM, lw=1.6, ls="--", zorder=2)

    lbl_bg = dict(boxstyle="round,pad=0.14", facecolor=HEX_WHITE, edgecolor="none", alpha=0.94)
    ax1.text(mm(41), 6.55, "便1\n10:42" if is_jp else "Nhóm 1\n10:42", ha="center", va="bottom",
             fontsize=7.3, fontweight="bold", color=HEX_CTU, bbox=lbl_bg, zorder=6)
    ax1.text(mm(51), 6.55, "便2\n10:51" if is_jp else "Nhóm 2\n10:51", ha="center", va="bottom",
             fontsize=7.3, fontweight="bold", color="#B45309", bbox=lbl_bg, zorder=6)
    ax1.text(mm(62), 6.55, "便3\n11:02" if is_jp else "Nhóm 3\n11:02", ha="center", va="bottom",
             fontsize=7.3, fontweight="bold", color=HEX_AMM, bbox=lbl_bg, zorder=6)

    rows_l = [
        (6, "A", mm(40), mm(42), HEX_CTU, "10:40 -> 10:42"),
        (5, "B", mm(40), mm(42), HEX_CTU, "10:40 -> 10:42"),
        (4, "C", mm(42), mm(42), HEX_CTU, "10:42 (上限3品番)" if is_jp else "10:42 (đủ 3 mã)"),
        (3, "D", mm(50), mm(51), HEX_AGV, "10:50 -> 10:51"),
        (2, "E", mm(51), mm(51), HEX_AGV, "10:51 (2品番)" if is_jp else "10:51 (2 mã)"),
        (1, "F", mm(62), mm(62), HEX_AMM, "11:02 (1品番)" if is_jp else "11:02 (1 mã)"),
    ]
    for ry, _, t_need, t_go, col, lbl in rows_l:
        if t_go > t_need:
            ax1.plot([t_need, t_go], [ry, ry], color=col, lw=4.5, alpha=0.68, zorder=3)
        ax1.scatter([t_need], [ry], s=76, color=col, edgecolor=HEX_WHITE, lw=1.2, zorder=4)
        ax1.text(t_go + 0.008, ry, lbl, va="center", ha="left", fontsize=7.3, fontweight="bold", color=col, zorder=6)

    ax1r.axvline(12.5, color=HEX_GREEN, lw=1.7, ls="--", zorder=2)
    ax1r.scatter([12.5], [0], s=82, color=HEX_GREEN, edgecolor=HEX_WHITE, lw=1.2, zorder=4)
    ax1r.text(12.5, 6.55, "便4\n12:30" if is_jp else "Nhóm 4\n12:30", ha="center", va="bottom",
              fontsize=7.3, fontweight="bold", color=HEX_GREEN, bbox=lbl_bg, zorder=6)
    ax1r.text(12.5, 0.56, "12:30\n(1品番)" if is_jp else "12:30\n(1 mã)", ha="center", va="bottom",
              fontsize=7.1, fontweight="bold", color=HEX_GREEN, bbox=lbl_bg, zorder=6)

    ax1.set_xlim(mm(37.5), mm(69.5))
    ax1r.set_xlim(12.46, 12.54)
    ax1.set_ylim(-0.65, 7.65)
    ax1.set_yticks([6, 5, 4, 3, 2, 1, 0])
    ax1.set_yticklabels(
        [f"{'品番' if is_jp else 'Mã'} {c}" for c in ("A", "B", "C", "D", "E", "F", "G")],
        fontsize=8.3, fontweight="bold", color=HEX_NAVY,
    )
    ax1.set_xticks([mm(40), mm(45), mm(50), mm(55), mm(60), mm(65)])
    ax1.set_xticklabels(["10:40", "10:45", "10:50", "10:55", "11:00", "11:05"], fontsize=7.6)
    ax1r.set_xticks([12.5])
    ax1r.set_xticklabels(["12:30"], fontsize=7.6)
    ax1.grid(axis="x", linestyle=":", color="#CBD5E1", zorder=0)
    ax1r.grid(axis="x", linestyle=":", color="#CBD5E1", zorder=0)

    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.spines["left"].set_color(HEX_BORDER)
    ax1.spines["bottom"].set_color(HEX_BORDER)
    ax1r.spines["top"].set_visible(False)
    ax1r.spines["left"].set_visible(False)
    ax1r.spines["right"].set_visible(False)
    ax1r.spines["bottom"].set_color(HEX_BORDER)
    ax1r.tick_params(axis="y", left=False, labelleft=False)

    d = 0.018
    ax1.plot((1 - d, 1 + d), (-d, +d), transform=ax1.transAxes, color="#64748B", clip_on=False, lw=1.3)
    ax1r.plot((-d * 3.0, +d * 3.0), (-d, +d), transform=ax1r.transAxes, color="#64748B", clip_on=False, lw=1.3)

    fig.suptitle(
        "AGV 混載ウィンドウ（例：2×タクト = 2分・最大3品番/便）"
        if is_jp else "Biểu đồ cửa sổ gom AGV (ví dụ 2×Takt = 2 phút · tối đa 3 mã/chuyến)",
        fontsize=9.1 if is_jp else 9.3, fontweight="bold", color=HEX_NAVY, y=0.99,
    )
    fig.subplots_adjust(left=0.11, right=0.97, top=0.88, bottom=0.11)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def _apply_font_clean(r, font_name: str, is_jp: bool = False) -> None:
    """Set latin/ea/cs typeface cleanly in valid OOXML order without stale Times New Roman panose."""
    rpr_el = r._r.get_or_add_rPr()
    if is_jp:
        rpr_el.set("lang", "ja-JP")
    for tag in ("a:latin", "a:ea", "a:cs"):
        old = rpr_el.find(qn(tag))
        if old is not None:
            rpr_el.remove(old)
    for tag in ("a:latin", "a:ea", "a:cs"):
        el = rpr_el.makeelement(qn(tag))
        el.set("typeface", font_name)
        rpr_el.append(el)


def _set_para_text(
    para,
    new_text: str,
    font_name: str | None = None,
    size_pt: float | None = None,
    spc_aft_pt: float | None = None,
    is_jp: bool = False,
) -> None:
    """Replace paragraph text using real <a:p> siblings for newlines (100% reliable in PowerPoint)."""
    p_el = para._p
    parent = p_el.getparent()
    ppr_orig = p_el.find(qn("a:pPr"))
    saved_pPr = deepcopy(ppr_orig) if ppr_orig is not None else None
    saved_rPr = None
    for el in list(p_el):
        if el.tag == qn("a:r"):
            rpr = el.find(qn("a:rPr"))
            if rpr is not None:
                saved_rPr = deepcopy(rpr)
            break

    lines = new_text.split("\n")

    def _fill_one(target_p_el, txt: str, set_spc: float | None) -> None:
        for ch in list(target_p_el):
            if ch.tag != qn("a:pPr"):
                target_p_el.remove(ch)
        if set_spc is not None:
            ppr_el = target_p_el.find(qn("a:pPr"))
            if ppr_el is None:
                ppr_el = target_p_el.makeelement(qn("a:pPr"))
                target_p_el.insert(0, ppr_el)
            spc_el = ppr_el.find(qn("a:spcAft"))
            if spc_el is None:
                spc_el = ppr_el.makeelement(qn("a:spcAft"))
                ppr_el.append(spc_el)
            spc_el.clear()
            spc_pts = spc_el.makeelement(qn("a:spcPts"))
            spc_pts.set("val", str(int(round(set_spc * 100))))
            spc_el.append(spc_pts)
        r_el = target_p_el.makeelement(qn("a:r"))
        if saved_rPr is not None:
            r_el.append(deepcopy(saved_rPr))
        t_el = r_el.makeelement(qn("a:t"))
        t_el.text = txt
        r_el.append(t_el)
        target_p_el.append(r_el)
        # Re-use python-pptx Run helper for size/font updates
        from pptx.text.text import _Run
        r_obj = _Run(r_el, para)
        if size_pt is not None:
            r_obj.font.size = Pt(size_pt)
        if font_name is not None:
            _apply_font_clean(r_obj, font_name, is_jp=is_jp)
        elif is_jp:
            r_obj._r.get_or_add_rPr().set("lang", "ja-JP")

    _fill_one(p_el, lines[0], spc_aft_pt)
    anchor_el = p_el
    for line_txt in lines[1:]:
        new_p = parent.makeelement(qn("a:p"))
        if saved_pPr is not None:
            new_p.append(deepcopy(saved_pPr))
        _fill_one(new_p, line_txt, spc_aft_pt)
        anchor_el.addnext(new_p)
        anchor_el = new_p


def _set_shape_font_ea(shape, font_name: str) -> None:
    """Update all existing runs inside a shape to use `font_name` cleanly (latin + ea + cs)."""
    if not shape.has_text_frame:
        return
    for p in shape.text_frame.paragraphs:
        for r in p.runs:
            _apply_font_clean(r, font_name, is_jp=True)


def _replace_picture_exact(slide, shape_name: str, new_png: Path) -> None:
    """Replace named picture shape at its exact EMU (left, top, width, height) position."""
    target = next((sh for sh in slide.shapes if sh.name == shape_name), None)
    if target is None:
        raise RuntimeError(f"Picture shape {shape_name!r} not found in template slide")
    left, top, width, height = target.left, target.top, target.width, target.height
    sp_el = target._element
    sp_el.getparent().remove(sp_el)
    slide.shapes.add_picture(str(new_png), left, top, width, height)


def _set_table_cell(cell, text: str, font_name: str | None = None, size_pt: float | None = None, is_jp: bool = False) -> None:
    tf = cell.text_frame
    while len(tf.paragraphs) > 1:
        p_rm = tf.paragraphs[-1]._p
        p_rm.getparent().remove(p_rm)
    _set_para_text(tf.paragraphs[0], text, font_name=font_name, size_pt=size_pt, is_jp=is_jp)


def build_vi_deck(amm_png: Path, agv_png: Path) -> Presentation:
    prs = Presentation(str(TEMPLATE_PPTX))
    # Normalize en-dashes & fix the 5 minor Vietnamese typos while keeping 100% of designer layout
    s1, s2, s3, s4, s5 = prs.slides

    # Slide 1: replace en-dash in footer
    _set_para_text(s1.shapes[13].text_frame.paragraphs[0], "Báo cáo nguyên tắc vận hành - theo dữ liệu ví dụ được cung cấp")

    # Slide 2: fix TIÊU THU -> TIÊU THỤ, clean P2 line breaks for readability
    _set_para_text(
        s2.shapes[4].text_frame.paragraphs[2],
        "Lead time AGV: Chuẩn bị 1 thùng (100s) + di chuyển + cấp vào line (100s)\n"
        "Lead time CTU: ACR (340s) + băng tải (194s) + lấy (13s) + di chuyển + cấp (13s)\n"
        "Lead time AMM: Chuẩn bị 1 thùng (67s) + di chuyển + cấp vào line (60s)  [tổng 127s/thùng]",
        size_pt=10.2,
        spc_aft_pt=1.5,
    )
    _set_para_text(s2.shapes[7].text_frame.paragraphs[0], "LƯỢNG TIÊU THỤ TRONG LEAD TIME", size_pt=8.9)

    # Slide 3: fix en-dashes, clean rules, fix table header typo, trim rule box slightly to avoid white notch, refresh chart
    _set_para_text(s3.shapes[0].text_frame.paragraphs[0], "2. Điều kiện gom nhóm cấp phát - AMM")
    s3.shapes[4].width = s3.shapes[4].width - 90000
    _set_para_text(
        s3.shapes[4].text_frame.paragraphs[2],
        "4. Tối đa 6 thùng 1 chuyến.",
        size_pt=10.2,
        spc_aft_pt=1.0,
    )
    _set_para_text(
        s3.shapes[4].text_frame.paragraphs[1],
        "1. Chọn thời điểm xe cần xuất phát sớm nhất làm mốc cho chuyến vận chuyển.\n"
        "2. Gom các mã có thời điểm kích hoạt tín hiệu cấp phát trước mốc này vào cùng chuyến.\n"
        "3. Cùng tuyến đường vận chuyển.",
        size_pt=10.2,
        spc_aft_pt=1.0,
    )
    _set_para_text(s3.shapes[6].text_frame.paragraphs[0], "NHÓM 1: A - E  |  5 mã")
    _set_para_text(s3.shapes[7].text_frame.paragraphs[0], "NHÓM 2: F - H  |  3 mã")
    _set_table_cell(s3.shapes[13].table.cell(0, 1), "Tín hiệu cấp phát")
    _replace_picture_exact(s3, "Picture 16", amm_png)

    # Slide 4: fix en-dashes, Tối đã -> Tối đa, thờ điểm -> thời điểm, strip duplicate numbering (buAutoNum exists!)
    _set_para_text(s4.shapes[0].text_frame.paragraphs[0], "3. Điều kiện gom nhóm cấp phát - AGV")
    _set_para_text(s4.shapes[4].text_frame.paragraphs[1], "Gom các mã có thời điểm xe cần xuất phát bằng nhau hoặc chênh lệch trong phạm vi 2 × Tact time vào cùng một chuyến.", size_pt=10.5, spc_aft_pt=2.0)
    _set_para_text(s4.shapes[4].text_frame.paragraphs[2], "Cùng tuyến đường vận chuyển.", size_pt=10.5, spc_aft_pt=2.0)
    _set_para_text(s4.shapes[4].text_frame.paragraphs[3], "Tối đa 3 thùng 1 chuyến.", size_pt=10.5, spc_aft_pt=1.0)
    _set_para_text(s4.shapes[5].text_frame.paragraphs[0], "Ví dụ với Tact time 1 phút: Những mã có thời điểm xuất phát chênh nhau không quá 2 phút sẽ là 1 nhóm.")
    _set_table_cell(s4.shapes[8].table.cell(0, 1), "Tín hiệu cấp phát")
    _set_para_text(s4.shapes[9].text_frame.paragraphs[0], "NHÓM 1: A - C  |  3 mã")
    _set_para_text(s4.shapes[10].text_frame.paragraphs[0], "NHÓM 2: D - E  |  2 mã")
    _replace_picture_exact(s4, "Picture 23", agv_png)

    # Slide 5: fix Mục đich : -> Mục đích:
    _set_para_text(
        s5.shapes[5].text_frame.paragraphs[0],
        "Mục đích: Gọi xe đúng thời điểm để tránh thiếu linh kiện; gom nhóm hợp lý để giảm số chuyến vận chuyển.",
    )
    # Remove any stray en/em dash across all shapes/tables just in case
    for sl in prs.slides:
        for sh in sl.shapes:
            if sh.has_text_frame:
                for p in sh.text_frame.paragraphs:
                    for r in p.runs:
                        if "\u2013" in r.text or "\u2014" in r.text:
                            r.text = r.text.replace("\u2013", "-").replace("\u2014", "-")
            if sh.has_table:
                for row in sh.table.rows:
                    for c in row.cells:
                        for p in c.text_frame.paragraphs:
                            for r in p.runs:
                                if "\u2013" in r.text or "\u2014" in r.text:
                                    r.text = r.text.replace("\u2013", "-").replace("\u2014", "-")
    return prs


def build_jp_deck(amm_png: Path, agv_png: Path) -> Presentation:
    prs = Presentation(str(TEMPLATE_PPTX))
    fn = "Yu Gothic UI"
    s1, s2, s3, s4, s5 = prs.slides

    # --- SLIDE 1 ---
    _set_para_text(s1.shapes[2].text_frame.paragraphs[0], "ライン在庫しきい値の設定\nおよび部品混載供給ルール", font_name=fn, size_pt=28.0)
    _set_para_text(s1.shapes[3].text_frame.paragraphs[0], "倉庫からの車両出発トリガー条件と、1便で複数品番を混載搬送する運用原則", font_name=fn, size_pt=14.5)
    _set_para_text(s1.shapes[5].text_frame.paragraphs[0], "01  ライン在庫しきい値", font_name=fn)
    _set_para_text(s1.shapes[6].text_frame.paragraphs[0], "リードタイム消費量＋安全在庫", font_name=fn)
    _set_para_text(s1.shapes[8].text_frame.paragraphs[0], "02  AMM 混載ルール", font_name=fn)
    _set_para_text(s1.shapes[9].text_frame.paragraphs[0], "最大 6 品番 / 便", font_name=fn)
    _set_para_text(s1.shapes[11].text_frame.paragraphs[0], "03  AGV 混載ルール", font_name=fn)
    _set_para_text(s1.shapes[12].text_frame.paragraphs[0], "最大 3 品番 / 便", font_name=fn)
    _set_para_text(s1.shapes[13].text_frame.paragraphs[0], "運用ルール報告書 - 提供された例題データに基づく整理", font_name=fn)

    # --- SLIDE 2 ---
    _set_para_text(s2.shapes[0].text_frame.paragraphs[0], "1. ライン在庫しきい値の設定原則", font_name=fn, size_pt=23.0)
    _set_para_text(s2.shapes[1].text_frame.paragraphs[0], "車両が倉庫を出発してからラインへの供給を完了するまでの間、生産を継続できる在庫量を確保する。", font_name=fn, size_pt=10.2)
    _set_para_text(s2.shapes[3].text_frame.paragraphs[0], "在庫しきい値", font_name=fn)

    _set_para_text(s2.shapes[4].text_frame.paragraphs[0], "設定計算式", font_name=fn)
    _set_para_text(s2.shapes[4].text_frame.paragraphs[1], "起動しきい値 ＝ リードタイム内の消費量 ＋ 安全在庫（予備量）", font_name=fn, size_pt=17.0)
    _set_para_text(
        s2.shapes[4].text_frame.paragraphs[2],
        "AGV リードタイム：1箱準備(100秒)＋移動＋ライン供給(100秒)\n"
        "CTU リードタイム：ACR(340秒)＋コンベヤ(194秒)＋受取(13秒)＋移動＋供給(13秒)\n"
        "AMM リードタイム：1箱準備(67秒)＋移動＋ライン供給(60秒)  ※計127秒",
        font_name=fn, size_pt=9.6, spc_aft_pt=1.5, is_jp=True,
    )
    _set_para_text(s2.shapes[23].text_frame.paragraphs[0], "部品Aの計算例：", font_name=fn, size_pt=9.0)

    _set_para_text(s2.shapes[5].text_frame.paragraphs[0], "LEAD TIME", font_name=fn)
    _set_para_text(s2.shapes[5].text_frame.paragraphs[1], "10 分", font_name=fn)
    _set_para_text(s2.shapes[5].text_frame.paragraphs[2], "倉庫出発から\n供給完了までの所要時間。", font_name=fn, size_pt=9.2)

    _set_para_text(s2.shapes[6].text_frame.paragraphs[0], "TACT TIME", font_name=fn)
    _set_para_text(s2.shapes[6].text_frame.paragraphs[1], "1 分/個", font_name=fn)
    _set_para_text(s2.shapes[6].text_frame.paragraphs[2], "ラインは1分ごとに\n1個を消費。", font_name=fn, size_pt=9.2)

    _set_para_text(s2.shapes[7].text_frame.paragraphs[0], "リードタイム内消費量", font_name=fn, size_pt=9.5)
    _set_para_text(s2.shapes[7].text_frame.paragraphs[1], "10 個", font_name=fn)
    _set_para_text(s2.shapes[7].text_frame.paragraphs[2], "10分 × 1個/分\n＝ 10個。", font_name=fn, size_pt=9.2)

    _set_para_text(s2.shapes[8].text_frame.paragraphs[0], "安全在庫（予備量）", font_name=fn, size_pt=9.5)
    _set_para_text(s2.shapes[8].text_frame.paragraphs[1], "2 個", font_name=fn)
    _set_para_text(s2.shapes[8].text_frame.paragraphs[2], "タクトタイム2回分に\n相当。", font_name=fn, size_pt=9.2)

    _set_para_text(s2.shapes[9].text_frame.paragraphs[0], "起動しきい値： 10 個 ＋ 2 個 ＝ 12 個", font_name=fn, size_pt=18.0)
    _set_para_text(s2.shapes[9].text_frame.paragraphs[1], "ライン在庫が 12 個まで減少した時点でシステムが信号を発信し、倉庫から車両が出発する。", font_name=fn, size_pt=10.5)

    _set_para_text(s2.shapes[10].text_frame.paragraphs[0], "在庫減少", font_name=fn)
    _set_para_text(s2.shapes[11].text_frame.paragraphs[0], "ラインで部品を消費", font_name=fn)
    _set_para_text(s2.shapes[13].text_frame.paragraphs[0], "しきい値到達", font_name=fn)
    _set_para_text(s2.shapes[14].text_frame.paragraphs[0], "残り 12 個", font_name=fn)
    _set_para_text(s2.shapes[16].text_frame.paragraphs[0], "信号発信", font_name=fn)
    _set_para_text(s2.shapes[17].text_frame.paragraphs[0], "倉庫へ配車指示", font_name=fn)
    _set_para_text(s2.shapes[19].text_frame.paragraphs[0], "車両出発", font_name=fn)
    _set_para_text(s2.shapes[20].text_frame.paragraphs[0], "欠品前に供給完了", font_name=fn)
    _set_para_text(s2.shapes[21].text_frame.paragraphs[0], "ライン在庫しきい値・混載供給ルール  |  運用原則レポート", font_name=fn)

    # --- SLIDE 3 ---
    _set_para_text(s3.shapes[0].text_frame.paragraphs[0], "2. 混載供給の条件 - AMM", font_name=fn, size_pt=23.0)
    _set_para_text(s3.shapes[1].text_frame.paragraphs[0], "AMMは最も早い必要出発時刻を基準とし、その時刻より前に供給信号が発生した品番を同便にまとめる。", font_name=fn, size_pt=10.2)
    _set_para_text(s3.shapes[3].text_frame.paragraphs[0], "AMM", font_name=fn)

    s3.shapes[4].width = s3.shapes[4].width - 90000
    _set_para_text(s3.shapes[4].text_frame.paragraphs[0], "混載ルール", font_name=fn, is_jp=True)
    _set_para_text(s3.shapes[4].text_frame.paragraphs[2], "4. 1便あたり最大 6 箱まで。", font_name=fn, size_pt=9.8, spc_aft_pt=1.0, is_jp=True)
    _set_para_text(
        s3.shapes[4].text_frame.paragraphs[1],
        "1. 最も早い車両必要出発時刻を、その便の基準時刻とする。\n"
        "2. 基準時刻より前に供給信号が発生した品番を同一便に混載する。\n"
        "3. 同一の搬送ルート（同一通路）であること。",
        font_name=fn, size_pt=9.8, spc_aft_pt=1.0, is_jp=True,
    )
    _set_para_text(s3.shapes[5].text_frame.paragraphs[0], "混載の具体例", font_name=fn, is_jp=True)

    t3 = s3.shapes[13].table
    hdr3 = ["品番", "供給信号", "必要出発", "実際の出発", "便", "前倒し", "ライン残"]
    for ci, h in enumerate(hdr3):
        _set_table_cell(t3.cell(0, ci), h, font_name=fn, size_pt=7.3, is_jp=True)
    for ri in range(1, 9):
        val7 = "なし" if ri in (1, 6) else "あり"
        _set_table_cell(t3.cell(ri, 6), val7, font_name=fn, size_pt=7.9, is_jp=True)
        for ci in range(0, 6):
            for p in t3.cell(ri, ci).text_frame.paragraphs:
                for r in p.runs:
                    _apply_font_clean(r, fn, is_jp=True)

    _set_para_text(s3.shapes[10].text_frame.paragraphs[0], "※次回の\n車両出発時刻：", font_name=fn, size_pt=11.0, spc_aft_pt=2.0, is_jp=True)
    _set_para_text(
        s3.shapes[10].text_frame.paragraphs[2],
        "前倒し供給された品番は、ライン上の残数を加算して次回の車両出発時刻を算出する。",
        font_name=fn, size_pt=10.3, is_jp=True,
    )
    _set_para_text(s3.shapes[6].text_frame.paragraphs[0], "グループ1: A - E  |  5 品番", font_name=fn, size_pt=11.0, is_jp=True)
    _set_para_text(s3.shapes[7].text_frame.paragraphs[0], "グループ2: F - H  |  3 品番", font_name=fn, size_pt=11.0, is_jp=True)
    _set_para_text(s3.shapes[11].text_frame.paragraphs[0], "※Cellcon部品は各品番とも「作業用1箱＋待機用1箱」を配置", font_name=fn, size_pt=9.5, is_jp=True)
    _set_para_text(s3.shapes[8].text_frame.paragraphs[0], "ライン在庫しきい値・混載供給ルール  |  運用原則レポート", font_name=fn, is_jp=True)
    _replace_picture_exact(s3, "Picture 16", amm_png)

    # --- SLIDE 4 ---
    _set_para_text(s4.shapes[0].text_frame.paragraphs[0], "3. 混載供給の条件 - AGV", font_name=fn, size_pt=23.0, is_jp=True)
    _set_para_text(s4.shapes[1].text_frame.paragraphs[0], "AGVは必要出発時刻が同一、または許容時間窓内にある品番を同便にまとめる。", font_name=fn, size_pt=10.2, is_jp=True)
    _set_para_text(s4.shapes[3].text_frame.paragraphs[0], "AGV", font_name=fn, is_jp=True)

    _set_para_text(s4.shapes[4].text_frame.paragraphs[0], "混載ルール", font_name=fn, is_jp=True)
    _set_para_text(
        s4.shapes[4].text_frame.paragraphs[1],
        "車両の必要出発時刻が同一、または「2 × タクトタイム」以内の差にある品番を同一便に混載する。",
        font_name=fn, size_pt=10.2, spc_aft_pt=2.0, is_jp=True,
    )
    _set_para_text(s4.shapes[4].text_frame.paragraphs[2], "同一の搬送ルート（同一通路）であること。", font_name=fn, size_pt=10.2, spc_aft_pt=2.0, is_jp=True)
    _set_para_text(s4.shapes[4].text_frame.paragraphs[3], "1便あたり最大 3 箱まで。", font_name=fn, size_pt=10.2, spc_aft_pt=1.0, is_jp=True)
    _set_para_text(
        s4.shapes[5].text_frame.paragraphs[0],
        "例（タクトタイム1分の場合）：必要出発時刻の差が2分以内の車両は同一グループになる",
        font_name=fn, size_pt=9.6,
    )

    t4 = s4.shapes[8].table
    hdr4 = ["品番", "供給信号", "必要出発", "実際の出発", "便"]
    for ci, h in enumerate(hdr4):
        _set_table_cell(t4.cell(0, ci), h, font_name=fn, size_pt=7.5)
    for ri in range(1, 8):
        for ci in range(0, 5):
            for p in t4.cell(ri, ci).text_frame.paragraphs:
                for r in p.runs:
                    _apply_font_clean(r, fn, is_jp=True)

    _set_para_text(s4.shapes[9].text_frame.paragraphs[0], "グループ1: A - C  |  3 品番", font_name=fn, size_pt=10.3)
    _set_para_text(s4.shapes[10].text_frame.paragraphs[0], "グループ2: D - E  |  2 品番", font_name=fn, size_pt=10.3)
    _set_para_text(s4.shapes[11].text_frame.paragraphs[0], "グループ3・4はそれぞれの時刻に単独で供給", font_name=fn, size_pt=11.0)
    _set_para_text(s4.shapes[6].text_frame.paragraphs[0], "ライン在庫しきい値・混載供給ルール  |  運用原則レポート", font_name=fn)
    _replace_picture_exact(s4, "Picture 23", agv_png)

    # --- SLIDE 5 ---
    _set_para_text(s5.shapes[0].text_frame.paragraphs[0], "4. 運用原則のまとめ", font_name=fn, size_pt=23.0)
    _set_para_text(s5.shapes[1].text_frame.paragraphs[0], "在庫しきい値は「いつ配車するか」を決め、混載ルールは「どの品番を同便に載せるか」を決める。", font_name=fn, size_pt=10.2)
    _set_para_text(s5.shapes[3].text_frame.paragraphs[0], "まとめ", font_name=fn)

    t5 = s5.shapes[4].table
    rows5 = [
        ["項目", "ライン在庫しきい値", "混載供給ルール"],
        ["目的", "供給待ちの間、ライン上の部品が欠品しないよう維持する。", "1回の搬送便で複数品番をまとめて運ぶ。"],
        [
            "基準・条件",
            "リードタイム内消費量 ＋ 安全在庫（予備量）。",
            "AMM：最も早い必要出発時刻より前に供給信号がある品番。\nAGV：必要出発時刻が同一、または 2 × タクトタイム以内。\nAMM/AGV：同一の搬送ルート（同一通路）。",
        ],
        ["混載上限", "-", "AMM：最大 6 品番 / 便。\nAGV：最大 3 品番 / 便。"],
    ]
    for ri, rvals in enumerate(rows5):
        sz = 10.5 if ri == 0 else (12.0 if ri == 2 else 13.0)
        for ci, txt in enumerate(rvals):
            _set_table_cell(t5.cell(ri, ci), txt, font_name=fn, size_pt=sz, is_jp=True)

    _set_para_text(s5.shapes[5].text_frame.paragraphs[0], "目的：適切なタイミングで配車して欠品を防ぎ、合理的な混載で搬送便数を削減する。", font_name=fn, size_pt=10.0)
    _set_para_text(s5.shapes[6].text_frame.paragraphs[0], "ライン在庫しきい値・混載供給ルール  |  運用原則レポート", font_name=fn)

    for sl in prs.slides:
        for sh in sl.shapes:
            if sh.has_text_frame:
                _set_shape_font_ea(sh, fn)
    return prs


def main() -> None:
    write_nas = "--write-nas" in sys.argv
    if not TEMPLATE_PPTX.exists():
        raise FileNotFoundError(f"Missing template: {TEMPLATE_PPTX}")

    amm_vi = make_amm_gantt_chart(CHART_DIR / "amm_gantt_vi.png", 5.39, 4.82, "vi")
    agv_vi = make_agv_window_chart(CHART_DIR / "agv_win_vi.png", 6.31, 4.15, "vi")
    amm_jp = make_amm_gantt_chart(CHART_DIR / "amm_gantt_jp.png", 5.39, 4.82, "jp")
    agv_jp = make_agv_window_chart(CHART_DIR / "agv_win_jp.png", 6.31, 4.15, "jp")

    pp.REPORT_DIR.mkdir(parents=True, exist_ok=True)
    prs_vi = build_vi_deck(amm_vi, agv_vi)
    prs_vi.save(str(OUT_VI_MAIN))
    print(f"Saved VI deck: {OUT_VI_MAIN.name} ({OUT_VI_MAIN.stat().st_size:,} B)")

    prs_jp = build_jp_deck(amm_jp, agv_jp)
    prs_jp.save(str(OUT_JP_MAIN))
    print(f"Saved JP deck: {OUT_JP_MAIN.name} ({OUT_JP_MAIN.stat().st_size:,} B)")

    if write_nas:
        if NAS_DIR.exists():
            shutil.copy2(OUT_VI_MAIN, NAS_VI)
            shutil.copy2(OUT_JP_MAIN, NAS_JP)
            print(f"Published VI + JP decks -> NAS: {NAS_DIR}")
        else:
            print(f"WARNING: NAS directory unreachable: {NAS_DIR}")


if __name__ == "__main__":
    main()
