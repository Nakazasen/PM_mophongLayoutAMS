"""
Generate an executive 12-slide 16:9 PowerPoint presentation (.pptx) for pitching
the 4-Line AMS material-supply analysis & fleet sizing (DES v3.0) to management.

Inputs (READ-ONLY):
  - assets-3d/preview_sheet.png
  - assets-3d/preview_env_sheet.png
  - mo-phong-des/des_report.json
  - phan-tich/cleaned_bom_4lines.xlsx

Output:
  - phan-tich/TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx

Every single chart is rendered at 300 DPI matching its exact slide frame aspect ratio,
and every slide uses editable native PowerPoint shapes, tables, text, and speaker notes.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
import numpy as np
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
OUT_PPTX = SCRIPT_DIR / "TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx"
PREVIEW_VEH = ROOT_DIR / "assets-3d" / "preview_sheet.png"
PREVIEW_ENV = ROOT_DIR / "assets-3d" / "preview_env_sheet.png"

# Use SCRATCH_DIR env var when provided so temp artifacts stay organized
CHART_DIR = Path(os.environ.get("PPT_CHART_DIR", Path(tempfile.gettempdir()) / "ams_ppt_charts"))
CHART_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Brand & Semantic Palette (Industrial Executive Light + Deep Navy Anchors)
# ---------------------------------------------------------------------------
HEX_NAVY = "#0F223D"
HEX_NAVY_MID = "#1A355B"
HEX_BG = "#F5F7FA"
HEX_WHITE = "#FFFFFF"
HEX_BORDER = "#D8E0EA"
HEX_BORDER_DARK = "#2B4973"
HEX_INK = "#142030"
HEX_MUTED = "#4E5D73"
HEX_LIGHT_TXT = "#CBD5E1"
HEX_ROW_ALT = "#F8FAFC"

HEX_ACR = "#334155"   # Slate Indigo
HEX_CTU = "#1D5B9B"   # Industrial Steel Blue
HEX_AGV = "#D97706"   # Warm Amber
HEX_AMM = "#0D9488"   # Emerald Teal
HEX_RED = "#C81E2B"   # Critical / Kyocera Crimson
HEX_RED_BG = "#FEF2F2"
HEX_RED_BD = "#FECACA"
HEX_BLUE_BG = "#EFF6FF"
HEX_BLUE_BD = "#BFDBFE"
HEX_AMB_BG = "#FFFBEB"
HEX_AMB_BD = "#FDE68A"
HEX_TEAL_BG = "#F0FDFA"
HEX_TEAL_BD = "#99F6E4"


def rgb(hex_str: str) -> RGBColor:
    h = hex_str.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


FONT_NAME = "Segoe UI"
SLIDE_W = 13.333
SLIDE_H = 7.5
TOTAL_SLIDES = 12

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Segoe UI", "Yu Gothic", "Meiryo", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "figure.facecolor": HEX_WHITE,
    "axes.facecolor": HEX_WHITE,
    "savefig.dpi": 300,
})


def vn_num(val: float, dec: int = 1) -> str:
    return f"{val + (1e-9 if val >= 0 else -1e-9):.{dec}f}".replace(".", ",")


# ---------------------------------------------------------------------------
# High-DPI Chart & Diagram Builders (exact aspect ratios = zero distortion)
# ---------------------------------------------------------------------------
def make_layout_diagram(path: Path, w_in: float, h_in: float) -> Path:
    """Slide 3: Clean 2x2 independent U-lines + AMS warehouse + 1 shared doorway schematic."""
    fig, ax = plt.subplots(figsize=(w_in, h_in))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 58)
    ax.axis("off")
    fig.patch.set_facecolor(HEX_WHITE)

    # Zone backgrounds
    ax.add_patch(FancyBboxPatch((1.5, 4.2), 29.5, 50.6, boxstyle="round,pad=0.5,rounding_size=1.4",
                                facecolor="#EEF2F7", edgecolor="#94A3B8", linewidth=1.2))
    ax.text(16.25, 52.6, "KHU KHO AMS & BÃI ĐỖ", ha="center", va="center",
            fontsize=8.6, fontweight="bold", color=HEX_NAVY)

    ax.add_patch(FancyBboxPatch((34.8, 4.2), 63.6, 50.6, boxstyle="round,pad=0.5,rounding_size=1.4",
                                facecolor="#F8FAFC", edgecolor="#94A3B8", linewidth=1.2))
    ax.text(66.6, 52.6, "XƯỞNG LẮP RÁP — 4 LINE CHỮ U ĐỘC LẬP (LƯỚI 2×2 · 80 GIÁ STD)", ha="center", va="center",
            fontsize=8.4, fontweight="bold", color=HEX_NAVY)

    # Warehouse sub-blocks
    wh_boxes = [
        (3.5, 42.0, 25.0, 7.2, HEX_AMB_BG, HEX_AGV, "Bãi AGV 3 tầng (Non-Oricon)", "Picking + scan 100 s/th · gom ≤3"),
        (3.5, 32.1, 12.2, 8.0, "#E2E8F0", HEX_ACR, "AMS Block 3", "Kệ 5 tầng · ACR"),
        (17.0, 32.1, 11.5, 8.0, HEX_TEAL_BG, HEX_AMM, "Kệ HAN-C 7m", "36 thùng · AMM"),
        (3.5, 16.5, 12.2, 8.4, "#E2E8F0", HEX_ACR, "AMS Block 2", "Kệ 5 tầng · ACR"),
        (17.0, 23.0, 11.5, 4.9, HEX_BLUE_BG, HEX_CTU, "Băng tải xuất", "M=97s + N=97s"),
        (17.0, 14.0, 11.5, 5.2, "#F1F5F9", "#64748B", "EmptyBoxReturn", "Trả vỏ Oricon"),
        (3.5, 6.4, 25.0, 5.6, HEX_BLUE_BG, HEX_CTU, "Khu đỗ & Sạc CTU (addr 73)", "Sạc 20 s (Excel) / 30 s (Atlas)"),
    ]
    for x, y, w, h, fc, ec, t1, t2 in wh_boxes:
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.25,rounding_size=0.9",
                                    facecolor=fc, edgecolor=ec, linewidth=1.15))
        ax.text(x + w / 2, y + h * 0.63, t1, ha="center", va="center", fontsize=6.8, fontweight="bold", color=HEX_INK)
        ax.text(x + w / 2, y + h * 0.28, t2, ha="center", va="center", fontsize=5.7, color=HEX_MUTED)

    # Dividing wall + 1 shared shutter doorway
    ax.plot([32.9, 32.9], [31.9, 54.8], color=HEX_NAVY, linewidth=3.2)
    ax.plot([32.9, 32.9], [4.2, 22.3], color=HEX_NAVY, linewidth=3.2)
    ax.add_patch(FancyBboxPatch((30.6, 22.9), 4.6, 8.4, boxstyle="round,pad=0.15,rounding_size=0.5",
                                facecolor=HEX_RED_BG, edgecolor=HEX_RED, linewidth=1.7))
    ax.text(32.9, 27.1, "1 CỬA\nCHUNG", ha="center", va="center", fontsize=6.2, fontweight="bold", color=HEX_RED)

    # 4 Independent U-lines (extra vertical clearance for return lanes & STD labels)
    lines = [
        (41.5, 34.0, "FUSER", "127 mã · 196,77 th/ca", "CTU 104,4 | AGV 85,5 | AMM 6,9", "#1D5B9B"),
        (71.5, 34.0, "CONVEYING ASSY", "139 mã · 353,23 th/ca", "CTU 217,3 | AGV 128,7 | AMM 7,2", "#C81E2B"),
        (41.5, 9.6, "DLP", "125 mã · 418,36 th/ca", "AGV 261,2 | CTU 140,2 | AMM 16,9", "#C81E2B"),
        (71.5, 9.6, "IMAGE", "97 mã · 126,71 th/ca", "AGV 68,4 | CTU 54,3 | AMM 4,0", "#1D5B9B"),
    ]
    lw, lh = 23.0, 11.4
    for lx, ly, name, sub1, sub2, accent in lines:
        ax.add_patch(FancyBboxPatch((lx, ly), lw, lh, boxstyle="round,pad=0.22,rounding_size=1.0",
                                    facecolor=HEX_WHITE, edgecolor=accent, linewidth=1.6))
        # Header band
        ax.add_patch(FancyBboxPatch((lx, ly + lh - 3.1), lw, 3.1, boxstyle="round,pad=0.08,rounding_size=0.55",
                                    facecolor=accent, edgecolor=accent, linewidth=0.5))
        ax.text(lx + lw / 2, ly + lh - 1.55, name, ha="center", va="center",
                fontsize=7.5, fontweight="bold", color=HEX_WHITE)
        ax.text(lx + lw / 2, ly + 5.65, sub1, ha="center", va="center",
                fontsize=7.0, fontweight="bold", color=HEX_INK)
        ax.text(lx + lw / 2, ly + 3.25, sub2, ha="center", va="center",
                fontsize=5.5, color=HEX_MUTED)
        ax.text(lx + lw / 2, ly + 1.2, "19,5 × 5,2 m · 20 người · STD1–20", ha="center", va="center",
                fontsize=5.3, color="#64748B", style="italic")
        # STD edge markers tucked cleanly inside track lanes
        ax.text(lx + lw / 2, ly + lh + 0.85, "←  STD20 ··· STD11 (nhánh trên)", ha="center", va="bottom",
                fontsize=5.1, color="#334155")
        ax.text(lx + lw / 2, ly - 0.85, "STD1 ··· STD10 (nhánh dưới)  →", ha="center", va="top",
                fontsize=5.1, color="#334155")

    # Directed single-lane flow arrows
    def arrow(x1: float, y1: float, x2: float, y2: float, col: str, lw_a: float = 1.8) -> None:
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>,head_length=4.5,head_width=2.8",
                                     color=col, linewidth=lw_a, mutation_scale=1.0))

    # Outbound (blue)
    arrow(28.7, 25.5, 30.5, 25.5, HEX_CTU, 2.0)
    arrow(35.3, 29.2, 38.6, 29.2, HEX_CTU, 2.0)
    ax.plot([38.6, 38.6], [6.4, 30.9], color=HEX_CTU, linewidth=1.8)
    arrow(38.6, 30.9, 68.5, 30.9, HEX_CTU, 1.7)
    arrow(68.5, 30.9, 71.2, 30.9, HEX_CTU, 1.7)
    arrow(38.6, 6.4, 68.5, 6.4, HEX_CTU, 1.7)
    arrow(68.5, 6.4, 71.2, 6.4, HEX_CTU, 1.7)

    # Return shared trunk (crimson dashed, clear of all STD text labels)
    ax.plot([95.9, 95.9], [30.9, 49.4], color=HEX_RED, linewidth=1.45, linestyle="--")
    ax.plot([95.9, 37.1], [49.4, 49.4], color=HEX_RED, linewidth=1.45, linestyle="--")
    ax.plot([37.1, 37.1], [49.4, 25.2], color=HEX_RED, linewidth=1.45, linestyle="--")
    ax.plot([95.9, 95.9], [6.4, 25.2], color=HEX_RED, linewidth=1.45, linestyle="--")
    arrow(95.9, 25.2, 35.4, 25.2, HEX_RED, 1.85)
    ax.text(67.2, 27.6, "Tuyến về 1 chiều chung nhập lại 1 cửa cuốn  (~204 lượt qua cửa/giờ · đỉnh 229/giờ)",
            ha="center", va="center", fontsize=5.8, fontweight="bold", color=HEX_RED,
            bbox={"boxstyle": "round,pad=0.26", "facecolor": HEX_RED_BG, "edgecolor": HEX_RED_BD, "lw": 0.75})

    # Legend at bottom
    p_out = mpatches.Patch(color=HEX_CTU, label="Làn cấp thùng đầy (1 chiều)")
    p_ret = mpatches.Patch(color=HEX_RED, label="Làn hồi vỏ rỗng & 2 line tải cao (70,5% tổng thùng)")
    ax.legend(handles=[p_out, p_ret], loc="lower center", bbox_to_anchor=(0.5, -0.01),
              ncol=2, frameon=False, fontsize=6.8)

    fig.tight_layout(pad=0.25)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_demand_by_line_chart(path: Path, w_in: float, h_in: float) -> Path:
    """Slide 5 left: Stacked horizontal bar chart of boxes/day by assembly line & fleet."""
    lines = ["IMAGE\n(97 mã)", "FUSER\n(127 mã)", "CONVEYING ASSY\n(139 mã)", "DLP\n(125 mã)"]
    ctu = np.array([54.32, 104.40, 217.32, 140.22])
    agv = np.array([68.41, 85.48, 128.67, 261.22])
    amm = np.array([3.97, 6.88, 7.23, 16.92])
    totals = ctu + agv + amm

    fig, ax = plt.subplots(figsize=(w_in, h_in))
    y = np.arange(len(lines))
    bh = 0.56
    ax.barh(y, ctu, height=bh, color=HEX_CTU, label="CTU · Oricon/Hancon")
    ax.barh(y, agv, left=ctu, height=bh, color=HEX_AGV, label="AGV · Non-Oricon")
    ax.barh(y, amm, left=ctu + agv, height=bh, color=HEX_AMM, label="AMM · Cellcon")

    for i in range(len(lines)):
        ax.text(ctu[i] / 2, y[i], f"{ctu[i]:.0f}", ha="center", va="center",
                color=HEX_WHITE, fontsize=8.3, fontweight="bold")
        ax.text(ctu[i] + agv[i] / 2, y[i], f"{agv[i]:.0f}", ha="center", va="center",
                color=HEX_WHITE, fontsize=8.3, fontweight="bold")
        pct = totals[i] / totals.sum() * 100
        ax.text(totals[i] + 7, y[i], f"{vn_num(totals[i])} th\n({vn_num(pct)}%)", ha="left", va="center",
                color=HEX_NAVY, fontsize=8.0, fontweight="bold")

    ax.set_yticks(y)
    ax.set_yticklabels(lines, fontsize=8.8, fontweight="bold", color=HEX_INK)
    ax.set_xlim(0, 505)
    ax.set_xlabel("Số thùng cần cấp / ca 238 máy (thùng/ca)", fontsize=8.3, color=HEX_MUTED, labelpad=6)
    ax.set_title("Phân bổ tải vận chuyển theo từng dây chuyền", fontsize=10.2, fontweight="bold",
                 color=HEX_NAVY, loc="left", pad=10)
    ax.grid(axis="x", color="#E2E8F0", linestyle="--", linewidth=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#CBD5E1")
    ax.tick_params(axis="x", labelsize=8, colors=HEX_MUTED)
    ax.legend(loc="lower right", frameon=True, facecolor=HEX_WHITE, edgecolor=HEX_BORDER, fontsize=7.6)

    fig.tight_layout(pad=0.6)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_fleet_share_donut(path: Path, w_in: float, h_in: float) -> Path:
    """Slide 5 right: Donut chart showing fleet box share."""
    vals = [543.79, 516.27, 35.01]
    colors = [HEX_AGV, HEX_CTU, HEX_AMM]
    labels = ["AGV\n49,7%", "CTU\n47,1%", "AMM\n3,2%"]

    fig, ax = plt.subplots(figsize=(w_in, h_in))
    wedges, texts = ax.pie(
        vals,
        labels=labels,
        colors=colors,
        startangle=90,
        counterclock=False,
        radius=0.88,
        labeldistance=1.14,
        wedgeprops={"width": 0.36, "edgecolor": HEX_WHITE, "linewidth": 2.2},
        textprops={"fontsize": 8.0, "fontweight": "bold", "color": HEX_INK},
    )
    ax.text(0, 0.06, "1.095,07", ha="center", va="center", fontsize=13.5, fontweight="bold", color=HEX_NAVY)
    ax.text(0, -0.15, "thùng / ca\n(144,1 th/giờ)", ha="center", va="center", fontsize=7.3, color=HEX_MUTED)
    ax.set_title("Tỷ trọng số thùng theo đội xe", fontsize=9.8, fontweight="bold", color=HEX_NAVY, pad=6)
    fig.tight_layout(pad=0.35)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_stockout_race_chart(path: Path, w_in: float, h_in: float) -> Path:
    """Slide 6 left: Rigid buffer survival time vs Lead Time for top 4 high-velocity SKUs."""
    labels = [
        "3V2L712010 (AGV)\nDLP STD15 · 20 cái/th",
        "3V2ND29010 (CTU)\nCONV STD11 · 5 cái/th",
        "3V2XC29011 (AGV)\nCONV STD18 · 3 cái/th",
        "3V2L700140 (CTU)\nCONV STD6 · 3 cái/th",
    ]
    # Seconds covered by rigid rack (CTU: 2 full reserve + active = ~2 boxes after ROP trigger; show exact 3-box & 2-box full capacity)
    # Use exact consumption time of 1 rigid rack allowance: CTU = 3 boxes, AGV = 2 boxes (minus 1st trigger? Show exact N_rigid boxes & Lead Time Stress)
    rigid_s = np.array([2 * 575, 3 * 575, 2 * 345, 3 * 345]) / 60.0       # minutes (full rigid capacity)
    lead_0q = np.array([690, 910, 680, 910]) / 60.0                       # minutes (0-queue lead time)
    lead_stress = np.array([990, 1250, 980, 1250]) / 60.0                 # minutes (+1 ACR 340s or +1 AGV 300s queue)

    fig, ax = plt.subplots(figsize=(w_in, h_in))
    y = np.arange(len(labels))
    h = 0.25
    ax.barh(y + h, rigid_s, height=h, color="#94A3B8", label="Trữ lượng kệ cứng (CTU: 3 th · AGV: 2 th)")
    ax.barh(y, lead_0q, height=h, color=HEX_CTU, label="Lead Time không xếp hàng (0Q)")
    ax.barh(y - h, lead_stress, height=h, color=HEX_RED, label="Lead Time khi chờ thêm 1 nhịp (Stress)")

    for i in range(len(labels)):
        ax.text(rigid_s[i] + 0.4, y[i] + h, f"{vn_num(rigid_s[i])} ph", va="center", fontsize=7.1, color="#475569", fontweight="bold")
        ax.text(lead_0q[i] + 0.4, y[i], f"{vn_num(lead_0q[i])} ph", va="center", fontsize=7.1, color=HEX_CTU, fontweight="bold")
        ax.text(lead_stress[i] + 0.4, y[i] - h, f"{vn_num(lead_stress[i])} ph", va="center", fontsize=7.1, color=HEX_RED, fontweight="bold")

    # Highlight the 2 failing SKUs (lead_stress > rigid_s)
    for fail_idx in (2, 3):
        ax.axhspan(fail_idx - 0.43, fail_idx + 0.43, color=HEX_RED_BG, zorder=0)
        ax.text(31.8, fail_idx, "VỠ KỆ\nCỨNG!", ha="right", va="center", fontsize=6.7,
                fontweight="bold", color=HEX_RED,
                bbox={"boxstyle": "round,pad=0.22", "facecolor": HEX_WHITE, "edgecolor": HEX_RED, "lw": 0.9})

    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=8.0, fontweight="bold", color=HEX_INK)
    ax.set_xlim(0, 32.8)
    ax.set_xlabel("Thời gian (phút)", fontsize=8.3, color=HEX_MUTED, labelpad=5)
    ax.set_title("Cuộc đua tốc độ rút thùng vs. Lead Time cấp hàng (Top 4 mã nhanh nhất)",
                 fontsize=9.6, fontweight="bold", color=HEX_NAVY, loc="left", pad=10)
    ax.grid(axis="x", color="#E2E8F0", linestyle="--", linewidth=0.75)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#CBD5E1")
    ax.legend(loc="lower right", frameon=True, facecolor=HEX_WHITE, edgecolor=HEX_BORDER, fontsize=7.0)

    fig.tight_layout(pad=0.55)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_cycle_timeline_diagram(path: Path, w_in: float, h_in: float) -> Path:
    """Slide 7: Proportional swimlane timelines for ACR+CTU, AGV (Excel example), and AMM."""
    fig, ax = plt.subplots(figsize=(w_in, h_in))
    ax.set_xlim(0, 1420)
    ax.set_ylim(0, 10.6)
    ax.axis("off")

    def draw_seg(x: float, y: float, w: float, h: float, col: str, text: str, tcol: str = HEX_WHITE, fs: float = 6.5) -> None:
        gap = 2.5
        ax.add_patch(mpatches.Rectangle((x + gap / 2, y), max(2.0, w - gap), h,
                                        facecolor=col, edgecolor=HEX_WHITE, linewidth=0.8, zorder=2))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", color=tcol, fontsize=fs, fontweight="bold", zorder=3)

    # Lane 1: ACR -> Conveyor -> CTU
    y1 = 7.62
    ax.text(0, y1 + 1.44, "1. Oricon / Hancon — Chuỗi nối tiếp 2 tầng: ACR → Băng tải → CTU (cột L → T, đơn vị: giây)",
            fontsize=8.6, fontweight="bold", color=HEX_NAVY)
    segs1 = [
        (0, 340, HEX_ACR, "ACR rút kệ\nL = 340 s"),
        (340, 97, "#64748B", "BT M\n97 s"),
        (437, 97, "#475569", "BT N\n97 s"),
        (534, 38, "#0E7490", "O\n13s"),
        (572, 326, HEX_CTU, "CTU chạy đi P\nTB ≈ 354 s"),
        (898, 38, "#0E7490", "R\n13s"),
        (936, 380, "#3B82F6", "CTU chạy về T (mang vỏ rỗng)\nTB ≈ 400 s"),
        (1316, 80, "#10B981", "Sạc S\n20 s*"),
    ]
    for x, w, c, txt in segs1:
        draw_seg(x, y1, w, 1.15, c, txt, fs=5.8 if w < 90 else 6.6)
    # Lead time vs Cycle brackets
    ax.annotate("", xy=(0, y1 - 0.25), xytext=(936, y1 - 0.25),
                arrowprops={"arrowstyle": "<->", "color": HEX_RED, "lw": 1.45})
    ax.text(468, y1 - 0.56, "LEAD TIME 0Q ≈ 910–940 s (dùng để tính tồn kho & ngưỡng gọi hàng)",
            ha="center", va="center", fontsize=6.6, fontweight="bold", color=HEX_RED)
    ax.annotate("", xy=(0, y1 - 0.94), xytext=(340, y1 - 0.94),
                arrowprops={"arrowstyle": "<->", "color": HEX_ACR, "lw": 1.25})
    ax.text(170, y1 - 1.22, "Cycle ACR = 340 s", ha="center", va="center", fontsize=6.2, fontweight="bold", color=HEX_ACR)
    ax.annotate("", xy=(534, y1 - 0.94), xytext=(1396, y1 - 0.94),
                arrowprops={"arrowstyle": "<->", "color": HEX_CTU, "lw": 1.25})
    ax.text(965, y1 - 1.22, "Cycle CTU ≈ 800 s (dùng để tính số xe CTU 1–1; *Atlas RFID sạc 30 s)",
            ha="center", va="center", fontsize=6.2, fontweight="bold", color=HEX_CTU)

    # Lane 2: AGV (verbatim Excel điều kiện mục 2 example)
    y2 = 4.02
    ax.text(0, y2 + 1.44, "2. Non-Oricon — AGV 3 tầng gom tối đa 3 thùng trong cửa sổ 300 s (ví dụ nguyên văn sheet điều kiện mục 2)",
            fontsize=8.6, fontweight="bold", color=HEX_NAVY)
    segs2 = [
        (0, 100, HEX_AGV, "Lấy A\n0–100 s"),
        (100, 50, "#FDE68A", "Chờ\n50 s"),
        (150, 100, HEX_AGV, "Lấy B\n150–250 s"),
        (250, 50, "#FDE68A", "Chờ\n50 s"),
        (300, 390, "#EA580C", "Xuất phát đúng t = 300 s → Chạy đi Q\nTB ≈ 380–400 s"),
        (690, 145, "#9A3412", "Cấp STD +\nthu vỏ*"),
        (835, 425, "#FB923C", "Chạy về bãi AGV (U) + trả vỏ rỗng\nTB ≈ 410–445 s"),
    ]
    for x, w, c, txt in segs2:
        tc = HEX_INK if c == "#FDE68A" else HEX_WHITE
        draw_seg(x, y2, w, 1.15, c, txt, tcol=tc, fs=5.8 if w <= 100 else 6.5)
    ax.annotate("", xy=(0, y2 - 0.28), xytext=(300, y2 - 0.28),
                arrowprops={"arrowstyle": "<->", "color": HEX_AGV, "lw": 1.35})
    ax.text(150, y2 - 0.58, "Cửa sổ gom 300 s", ha="center", va="center", fontsize=6.4, fontweight="bold", color=HEX_AGV)
    ax.text(320, y2 - 0.58, "*Excel chưa ghi thời gian dỡ/trả vỏ. Thực tế PTHTCT: ≠ công đoạn, dỡ X–Y–Z (≈30 s), trả vỏ riêng tại Under Table.",
            ha="left", va="center", fontsize=6.1, color=HEX_MUTED, style="italic")

    # Lane 3: AMM (Cellcon)
    y3 = 0.78
    ax.text(0, y3 + 1.44, "3. Cellcon — AMM gom động theo ngưỡng tồn kho (2 thùng/mã tại bàn thao tác · tải nhẹ 35,01 hộp/ca)",
            fontsize=8.6, fontweight="bold", color=HEX_NAVY)
    segs3 = [
        (0, 295, "#CCFBF1", "Hết thùng 1 → Tạo yêu cầu\nChờ gom thêm (tối đa 6 Cellcon)"),
        (295, 215, HEX_AMM, "Chạm Threshold\nChuẩn bị @ Kệ HAN-C"),
        (510, 340, "#0F766E", "AMM chạy đi Q\n(chỉ dùng khay trên · 1 HAN-CON)"),
        (850, 265, "#115E59", "Mở nắp 60s · Thu vỏ\ntrước 60s → Cấp 60s*"),
        (1115, 281, "#14B8A6", "Chạy về Kệ HAN-C\nPhân loại vỏ P / S"),
    ]
    for x, w, c, txt in segs3:
        tc = HEX_INK if c == "#CCFBF1" else HEX_WHITE
        draw_seg(x, y3, w, 1.15, c, txt, tcol=tc, fs=6.2)
    ax.text(0, y3 - 0.38, "*Thời gian 60 / 60 / 60 s là mức dự kiến của KDC (Q&A 07/2026); dù tăng gấp 3 so với giả định cũ 40 s/hộp, 1 AMM vẫn chỉ bận ~45,8%.",
            ha="left", va="center", fontsize=6.1, color=HEX_MUTED, style="italic")

    fig.tight_layout(pad=0.35)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_floor_vs_des_chart(path: Path, w_in: float, h_in: float) -> Path:
    """Slide 8 left: Theoretical 100% floor vs Outbound DES (<=80%) vs Recommended Gói B."""
    fleets = ["ACR\n(rút kệ AMS)", "CTU\n(1–1 Oricon)", "AGV\n(gom ≤3)", "AMM\n(gom ≤6)"]
    # Exact formula @ 100%:
    #   ACR: 516.27 * 340 / 27370 = 6.4
    #   CTU (1-1, 800s): 516.27 * 800 / 27370 = 15.1
    #   AGV (avgB=2.5, 300+794+50=1144s): (543.79/2.5) * 1144 / 27370 = 9.1
    #   AMM (avgB=6, 799+240=1039s): (35.01/6) * 1039 / 27370 = 0.2
    floor_100 = np.array([6.4, 15.1, 9.1, 0.2])
    des_out = np.array([9.0, 19.0, 15.0, 1.0])      # From des_summary.txt baseline grids (0 stop & <=81% util)
    des_rec = np.array([14.0, 21.0, 16.0, 2.0])     # Gói B (Inbound 300, CTU A=95%, AGV XYZ 30s, AMM N+1)

    fig, ax = plt.subplots(figsize=(w_in, h_in))
    x = np.arange(len(fleets))
    w = 0.25
    b1 = ax.bar(x - w, floor_100, width=w, color="#94A3B8", label="Sàn lý thuyết Excel @100% (chưa tắc)")
    b2 = ax.bar(x, des_out, width=w, color=HEX_CTU, label="DES v3 Outbound thuần (0 stop, ≤81%)")
    b3 = ax.bar(x + w, des_rec, width=w, color=HEX_NAVY, label="Gói B Khuyến nghị (Inbound 300, A=95%)")

    for bars, col, dec in ((b1, "#475569", 1), (b2, HEX_CTU, 0), (b3, HEX_NAVY, 0)):
        for bar in bars:
            hv = bar.get_height()
            lbl_v = vn_num(hv, 1) if dec == 1 else f"{hv:.0f}"
            ax.text(bar.get_x() + bar.get_width() / 2, hv + 0.45, lbl_v,
                    ha="center", va="bottom", fontsize=7.6, fontweight="bold", color=col)

    ax.set_xticks(x)
    ax.set_xticklabels(fleets, fontsize=8.6, fontweight="bold", color=HEX_INK)
    ax.set_ylim(0, 25.5)
    ax.set_ylabel("Số lượng thiết bị (xe)", fontsize=8.3, color=HEX_MUTED)
    ax.set_title("Từ sàn nhẩm tay 100% đến số xe DES thực tế (4 line)", fontsize=9.8,
                 fontweight="bold", color=HEX_NAVY, loc="left", pad=10)
    ax.grid(axis="y", color="#E2E8F0", linestyle="--", linewidth=0.75)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#CBD5E1")
    ax.legend(loc="upper right", frameon=True, facecolor=HEX_WHITE, edgecolor=HEX_BORDER, fontsize=6.9)

    fig.tight_layout(pad=0.55)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_sensitivity_dual_chart(path: Path, w_in: float, h_in: float) -> Path:
    """Slide 10 right: Two stacked compact charts — Q1 ACR vs Inbound & Q3 AGV rule steps."""
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(w_in, h_in), gridspec_kw={"height_ratios": [1, 1.18]})

    # Top: Q1 ACR needed (0 stop, <=82% util) by Inbound boxes/shift
    inb_lbl = ["0 th/ca\n(Outbound)", "150 th/ca\n(đều)", "300 th/ca\n(đều)", "516 th/ca\n(1:1 đều)", "516 th/ca\n(2 sóng)"]
    acr_req = [9, 11, 14, 17, 18]
    acr_u = ["72,5%", "78,5%", "76,9%", "81,4%", "75,4%"]
    cols1 = ["#64748B", "#475569", HEX_CTU, HEX_NAVY, HEX_RED]
    bars1 = ax1.bar(inb_lbl, acr_req, width=0.56, color=cols1)
    for b, ut in zip(bars1, acr_u):
        hv = b.get_height()
        ax1.text(b.get_x() + b.get_width() / 2, hv + 0.45, f"{hv} xe\n({ut})",
                 ha="center", va="bottom", fontsize=6.4, fontweight="bold", color=HEX_INK)
    ax1.set_ylim(0, 23.2)
    ax1.set_title("Q1: Số ACR cần thiết theo sản lượng nhập kho (Inbound)", fontsize=8.4,
                  fontweight="bold", color=HEX_NAVY, loc="left", pad=6)
    ax1.tick_params(axis="x", labelsize=6.8, colors=HEX_INK)
    ax1.tick_params(axis="y", labelsize=6.8, colors=HEX_MUTED)
    ax1.grid(axis="y", color="#E2E8F0", linestyle="--", linewidth=0.7)
    ax1.set_axisbelow(True)
    for sp in ("top", "right"):
        ax1.spines[sp].set_visible(False)

    # Bottom: Q3 AGV fleet count at comparable ~62–66% util across rule steps (from des_summary.txt)
    agv_lbl = ["Bãi AGV A\n(−80 m)", "Gom cũ\n(nới 300s)", "+Tách trả\nUnder Table", "+Cắt cứng\n300s + ≠CĐ", "XYZ 45 s\n(cắt 300s)", "Chạy lẻ\n1 th/ch"]
    agv_cnt = [16, 14, 16, 18, 20, 28]
    agv_b = ["2,10", "2,67", "2,62", "2,10", "2,10", "1,00"]
    cols2 = [HEX_AMM, "#94A3B8", "#F59E0B", HEX_AGV, "#B45309", HEX_RED]
    bars2 = ax2.bar(agv_lbl, agv_cnt, width=0.56, color=cols2)
    for b, ab in zip(bars2, agv_b):
        hv = b.get_height()
        ax2.text(b.get_x() + b.get_width() / 2, hv + 0.6, f"{hv} xe\n(B={ab})",
                 ha="center", va="bottom", fontsize=6.2, fontweight="bold", color=HEX_INK)
    ax2.set_ylim(0, 35.5)
    ax2.set_title("Q3: Số AGV (tại mức bận ~62–66%) theo từng luật gom & XYZ", fontsize=8.4,
                  fontweight="bold", color=HEX_NAVY, loc="left", pad=6)
    ax2.tick_params(axis="x", labelsize=6.5, colors=HEX_INK)
    ax2.tick_params(axis="y", labelsize=6.8, colors=HEX_MUTED)
    ax2.grid(axis="y", color="#E2E8F0", linestyle="--", linewidth=0.7)
    ax2.set_axisbelow(True)
    for sp in ("top", "right"):
        ax2.spines[sp].set_visible(False)

    fig.tight_layout(pad=0.65, h_pad=1.2)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# PowerPoint Helper Primitives
# ---------------------------------------------------------------------------
def set_slide_bg(slide, hex_color: str) -> None:
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = rgb(hex_color)


def add_rect(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    fill_hex: str | None = HEX_WHITE,
    border_hex: str | None = HEX_BORDER,
    border_pt: float = 0.75,
    rounded: bool = False,
    radius: float = 0.04,
):
    stype = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(stype, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.shadow.inherit = False
    if rounded:
        try:
            shp.adjustments[0] = radius
        except Exception:
            pass
    if fill_hex is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = rgb(fill_hex)
    if border_hex is None or border_pt <= 0:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = rgb(border_hex)
        shp.line.width = Pt(border_pt)
    return shp


def set_ea_font(run, ea_name: str = "Yu Gothic UI") -> None:
    """Set explicit East Asian fallback typeface so CJK glyphs never collide with Segoe UI."""
    rPr = run._r.get_or_add_rPr()
    old = rPr.find(qn("a:ea"))
    if old is not None:
        rPr.remove(old)
    ea = OxmlElement("a:ea")
    ea.set("typeface", ea_name)
    rPr.append(ea)


def add_textbox(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str = "",
    size_pt: float = 11.0,
    color_hex: str = HEX_INK,
    bold: bool = False,
    italic: bool = False,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
    line_spacing: float = 1.15,
    margin_lr: float = 0.04,
    margin_tb: float = 0.02,
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(margin_lr)
    tf.margin_right = Inches(margin_lr)
    tf.margin_top = Inches(margin_tb)
    tf.margin_bottom = Inches(margin_tb)
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = line_spacing
    if text:
        run = p.add_run()
        run.text = text
        run.font.name = FONT_NAME
        run.font.size = Pt(size_pt)
        run.font.bold = bold
        run.font.italic = italic
        run.font.color.rgb = rgb(color_hex)
        set_ea_font(run)
    return tb


def add_rich_bullets(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    items: list[tuple[str, str]],
    size_pt: float = 10.0,
    space_after_pt: float = 5.5,
    bullet_char: str = "▪  ",
    bullet_hex: str = HEX_CTU,
    text_hex: str = HEX_INK,
    line_spacing: float = 1.18,
):
    """Add paragraphs with colored bullet + bold lead phrase + regular body."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.03)
    tf.margin_right = Inches(0.03)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.line_spacing = line_spacing
        p.space_after = Pt(space_after_pt)
        if bullet_char:
            rb = p.add_run()
            rb.text = bullet_char
            rb.font.name = FONT_NAME
            rb.font.size = Pt(size_pt)
            rb.font.bold = True
            rb.font.color.rgb = rgb(bullet_hex)
        if lead:
            rl = p.add_run()
            rl.text = lead
            rl.font.name = FONT_NAME
            rl.font.size = Pt(size_pt)
            rl.font.bold = True
            rl.font.color.rgb = rgb(text_hex)
            set_ea_font(rl)
        if body:
            rt = p.add_run()
            rt.text = body
            rt.font.name = FONT_NAME
            rt.font.size = Pt(size_pt)
            rt.font.color.rgb = rgb(text_hex)
            set_ea_font(rt)
    return tb


def set_cell_border(cell, color_hex: str = "D8E0EA", width_emu: int = 6350) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        old = tcPr.find(qn(tag))
        if old is not None:
            tcPr.remove(old)
        ln = OxmlElement(tag)
        ln.set("w", str(width_emu))
        ln.set("cap", "flat")
        ln.set("cmpd", "sng")
        ln.set("algn", "ctr")
        solidFill = OxmlElement("a:solidFill")
        srgbClr = OxmlElement("a:srgbClr")
        srgbClr.set("val", color_hex.lstrip("#"))
        solidFill.append(srgbClr)
        ln.append(solidFill)
        tcPr.append(ln)


def add_styled_table(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    headers: list[str],
    rows: list[list[str]],
    col_widths: list[float],
    col_aligns: list[PP_ALIGN] | None = None,
    header_hex: str = HEX_NAVY,
    font_pt: float = 9.0,
    header_pt: float = 9.0,
    row_highlights: dict[int, str] | None = None,
    bold_cols: set[int] | None = None,
):
    tbl_shape = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(x), Inches(y), Inches(w), Inches(h))
    tbl = tbl_shape.table
    tbl.first_row = False
    tbl.horz_banding = False
    for ci, cw in enumerate(col_widths):
        tbl.columns[ci].width = Inches(cw)

    aligns = col_aligns or [PP_ALIGN.LEFT] * len(headers)
    bcols = bold_cols or set()

    for ci, htxt in enumerate(headers):
        cell = tbl.cell(0, ci)
        cell.fill.solid()
        cell.fill.fore_color.rgb = rgb(header_hex)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_left = Inches(0.08)
        cell.margin_right = Inches(0.08)
        cell.margin_top = Inches(0.05)
        cell.margin_bottom = Inches(0.05)
        set_cell_border(cell, HEX_NAVY_MID, 6350)
        p = cell.text_frame.paragraphs[0]
        p.alignment = aligns[ci]
        r = p.add_run()
        r.text = htxt
        r.font.name = FONT_NAME
        r.font.size = Pt(header_pt)
        r.font.bold = True
        r.font.color.rgb = rgb(HEX_WHITE)

    for ri, rvals in enumerate(rows):
        bg_hex = (row_highlights or {}).get(ri, HEX_ROW_ALT if ri % 2 == 1 else HEX_WHITE)
        for ci, val in enumerate(rvals):
            cell = tbl.cell(ri + 1, ci)
            cell.fill.solid()
            cell.fill.fore_color.rgb = rgb(bg_hex)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.08)
            cell.margin_right = Inches(0.08)
            cell.margin_top = Inches(0.04)
            cell.margin_bottom = Inches(0.04)
            set_cell_border(cell, HEX_BORDER, 5080)
            p = cell.text_frame.paragraphs[0]
            p.alignment = aligns[ci]
            p.line_spacing = 1.12
            r = p.add_run()
            r.text = val
            r.font.name = FONT_NAME
            r.font.size = Pt(font_pt)
            r.font.bold = (ci in bcols) or (row_highlights is not None and ri in row_highlights and ci == 0)
            r.font.color.rgb = rgb(HEX_INK)
            set_ea_font(r)
    return tbl_shape


def add_chrome(slide, slide_num: int, kicker: str, title: str, subtitle: str, kicker_hex: str = HEX_CTU) -> None:
    """Consistent clean light header + bottom metadata bar for content slides 2..11."""
    set_slide_bg(slide, HEX_BG)
    # Top slim accent bar
    add_rect(slide, 0, 0, SLIDE_W, 0.08, fill_hex=HEX_NAVY, border_hex=None)
    add_rect(slide, 0, 0, 2.4, 0.08, fill_hex=kicker_hex, border_hex=None)

    # Kicker pill
    pill_w = max(1.9, min(4.3, len(kicker) * 0.088 + 0.36))
    pill = add_rect(slide, 0.55, 0.25, pill_w, 0.27, fill_hex=kicker_hex, border_hex=None, rounded=True, radius=0.35)
    tf = pill.text_frame
    tf.margin_left = tf.margin_right = Inches(0.08)
    tf.margin_top = tf.margin_bottom = Inches(0.01)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = kicker
    r.font.name = FONT_NAME
    r.font.size = Pt(8.3)
    r.font.bold = True
    r.font.color.rgb = rgb(HEX_WHITE)

    add_textbox(slide, 0.55, 0.57, 12.23, 0.44, title, size_pt=20.5, color_hex=HEX_NAVY, bold=True, margin_lr=0.0, margin_tb=0.0)
    add_textbox(slide, 0.55, 1.00, 12.23, 0.28, subtitle, size_pt=10.5, color_hex=HEX_MUTED, italic=True, margin_lr=0.0, margin_tb=0.0)
    # Subtle rule under header
    add_rect(slide, 0.55, 1.32, 12.23, 0.016, fill_hex=HEX_BORDER, border_hex=None)

    # Footer
    add_rect(slide, 0.55, 7.05, 12.23, 0.012, fill_hex=HEX_BORDER, border_hex=None)
    add_textbox(
        slide, 0.55, 7.10, 10.6, 0.26,
        "KDTVN  ·  Dự án Mô phỏng cấp phát 4 Line AMS   |   Nguồn: Dữ liệu mô phỏng 4 line 1 (1).xlsx · PTHTCT (2026-12-10) · DES v3.0",
        size_pt=8.0, color_hex="#64748B", margin_lr=0.0, margin_tb=0.0,
    )
    add_textbox(
        slide, 11.4, 7.10, 1.38, 0.26,
        f"{slide_num:02d} / {TOTAL_SLIDES:02d}",
        size_pt=8.5, color_hex=HEX_NAVY, bold=True, align=PP_ALIGN.RIGHT, margin_lr=0.0, margin_tb=0.0,
    )


def set_notes(slide, text: str) -> None:
    ns = slide.notes_slide
    ns.notes_text_frame.text = text.strip()


def add_picture_fit(slide, img_path: Path, x: float, y: float, w: float, h: float) -> None:
    """Place an image preserving its natural aspect ratio centered inside (x, y, w, h)."""
    from PIL import Image
    with Image.open(img_path) as im:
        iw, ih = im.size
    ratio = iw / ih
    box_ratio = w / h
    if ratio > box_ratio:
        fw = w
        fh = w / ratio
    else:
        fh = h
        fw = h * ratio
    fx = x + (w - fw) / 2.0
    fy = y + (h - fh) / 2.0
    slide.shapes.add_picture(str(img_path), Inches(fx), Inches(fy), width=Inches(fw), height=Inches(fh))


# ---------------------------------------------------------------------------
# Build Presentation
# ---------------------------------------------------------------------------
def build_deck() -> Path:
    # 1. Generate high-DPI visual charts matched to exact card dimensions
    img_layout = make_layout_diagram(CHART_DIR / "s03_layout.png", 7.85, 4.95)
    img_by_line = make_demand_by_line_chart(CHART_DIR / "s05_by_line.png", 6.95, 4.15)
    img_donut = make_fleet_share_donut(CHART_DIR / "s05_donut.png", 4.65, 2.75)
    img_race = make_stockout_race_chart(CHART_DIR / "s06_race.png", 7.10, 4.70)
    img_cycle = make_cycle_timeline_diagram(CHART_DIR / "s07_cycle.png", 11.90, 3.85)
    img_floor = make_floor_vs_des_chart(CHART_DIR / "s08_floor.png", 6.85, 4.35)
    img_sens = make_sensitivity_dual_chart(CHART_DIR / "s10_sens.png", 5.50, 5.15)

    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W)
    prs.slide_height = Inches(SLIDE_H)
    blank = prs.slide_layouts[6]

    # ======================================================================
    # SLIDE 1 — COVER
    # ======================================================================
    s1 = prs.slides.add_slide(blank)
    set_slide_bg(s1, HEX_NAVY)
    # Architectural side stripe + subtle geometric corner accent
    add_rect(s1, 0, 0, 0.22, SLIDE_H, fill_hex=HEX_RED, border_hex=None)
    add_rect(s1, 6.95, 0, 6.383, SLIDE_H, fill_hex=HEX_NAVY_MID, border_hex=None)

    badge = add_rect(s1, 0.78, 1.05, 3.55, 0.36, fill_hex=HEX_RED, border_hex=None, rounded=True, radius=0.35)
    bp = badge.text_frame.paragraphs[0]
    bp.alignment = PP_ALIGN.CENTER
    badge.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    br = bp.add_run()
    br.text = "BÁO CÁO Ý TƯỞNG & ĐỊNH CỠ THIẾT BỊ"
    br.font.name = FONT_NAME
    br.font.size = Pt(9.2)
    br.font.bold = True
    br.font.color.rgb = rgb(HEX_WHITE)

    add_textbox(
        s1, 0.78, 1.72, 5.75, 1.95,
        "Tính toán & Mô phỏng\nĐội xe Cấp phát\n4 Line AMS",
        size_pt=35.0, color_hex=HEX_WHITE, bold=True, line_spacing=1.10, margin_lr=0.0,
    )
    add_rect(s1, 0.78, 3.82, 1.35, 0.06, fill_hex=HEX_AGV, border_hex=None)
    add_textbox(
        s1, 0.78, 4.10, 5.65, 1.15,
        "8 câu hỏi cốt lõi từ file Excel đề bài, kết quả kiểm toán làm sạch 488 mã BOM và mô phỏng DES cho đội xe ACR · CTU · AGV · AMM.",
        size_pt=13.0, color_hex=HEX_LIGHT_TXT, line_spacing=1.30, margin_lr=0.0,
    )

    # Bottom metric pills on cover
    cover_stats = [
        ("4 LINE", "80 trạm STD · Takt 115 s"),
        ("488 MÃ", "1.095,07 thùng / ca"),
        ("4 ĐỘI XE", "ACR · CTU · AGV · AMM"),
    ]
    for i, (big, cap) in enumerate(cover_stats):
        cx = 0.78 + i * 1.94
        add_rect(s1, cx, 5.58, 1.80, 0.88, fill_hex=HEX_NAVY_MID, border_hex=HEX_BORDER_DARK, border_pt=1.0, rounded=True, radius=0.08)
        add_textbox(s1, cx + 0.12, 5.68, 1.56, 0.36, big, size_pt=14.0, color_hex=HEX_WHITE, bold=True, margin_lr=0.0)
        add_textbox(s1, cx + 0.12, 6.06, 1.56, 0.30, cap, size_pt=7.8, color_hex=HEX_LIGHT_TXT, margin_lr=0.0)

    add_textbox(s1, 0.78, 6.82, 5.6, 0.32, "KDTVN · Dự án PM_mophongLayoutAMS   |   Tháng 12 / 2026",
                size_pt=9.0, color_hex="#94A3B8", margin_lr=0.0)

    # Right framed 3D preview visual
    add_rect(s1, 7.38, 1.48, 5.45, 4.12, fill_hex=HEX_WHITE, border_hex=HEX_BORDER_DARK, border_pt=1.5, rounded=True, radius=0.025)
    add_picture_fit(s1, PREVIEW_VEH, 7.48, 1.58, 5.25, 3.60)
    add_textbox(s1, 7.48, 5.22, 5.25, 0.30,
                "Bộ mô hình 3D tỷ lệ 1:1 dùng trong replay mô phỏng: ACR #42 · CTU #128 · AMM Atlas Slim · AGV 3 tầng",
                size_pt=7.8, color_hex=HEX_MUTED, align=PP_ALIGN.CENTER, margin_lr=0.0)
    add_textbox(s1, 7.38, 5.82, 5.45, 0.80,
                "Tài liệu nguồn chính: Dữ liệu mô phỏng 4 line 1 (1).xlsx\nĐối chiếu ràng buộc thực tế: Bộ tài liệu đào tạo PTHTCT (2026-12-10)",
                size_pt=8.8, color_hex="#CBD5E1", align=PP_ALIGN.CENTER, line_spacing=1.35, margin_lr=0.0)

    set_notes(s1, """
Lời mở đầu (30 giây):
- Mục tiêu buổi trình bày hôm nay là làm rõ cách hiểu cốt lõi bài toán tính số xe cấp phát (ACR, CTU, AGV, AMM) từ file Excel đề bài "Dữ liệu mô phỏng 4 line 1 (1).xlsx".
- Báo cáo đi qua 8 câu hỏi ngắn gọn: Quy mô & dữ liệu → Tải & nút cổ chai → Cách tính → 5 bẫy dữ liệu trong Excel → Các giả định còn thiếu → 3 gói số xe từ mô phỏng DES v3.0.
- Sau phần slide sẽ mở nhanh trình mô phỏng 2D/3D offline (replay_des_4lines.html) để minh họa trực quan.
""")

    # ======================================================================
    # SLIDE 2 — EXECUTIVE SUMMARY
    # ======================================================================
    s2 = prs.slides.add_slide(blank)
    add_chrome(
        s2, 2, "TÓM TẮT ĐIỀU HÀNH · 1 PHÚT",
        "Đề xuất 47–61 xe (khuyến nghị 53 xe) kèm tăng buffer 4 mã rút nhanh",
        "Tổng hợp bức tranh chính trước khi đi sâu vào 8 cặp câu hỏi – đáp cốt lõi",
        HEX_NAVY,
    )

    kpis = [
        ("1.095,07", "thùng / ca (238 máy)", "488 mã · 144,1 thùng/giờ", HEX_CTU),
        ("5 lỗi lớn", "đã kiểm toán & xử lý", "Tránh mất 40% tải CTU & sai Q/U", HEX_RED),
        ("53 xe", "Gói B khuyến nghị", "14 ACR · 21 CTU · 16 AGV · 2 AMM", HEX_NAVY),
        ("$141.712", "CAPEX tham khảo AGV", "16 xe × $8.857/xe (chưa gồm ACR/CTU/AMM)", HEX_AGV),
    ]
    for i, (val, unit, note, col) in enumerate(kpis):
        kx = 0.55 + i * 3.12
        add_rect(s2, kx, 1.56, 2.88, 1.48, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.05)
        add_rect(s2, kx, 1.56, 2.88, 0.08, fill_hex=col, border_hex=None)
        add_textbox(s2, kx + 0.18, 1.74, 2.52, 0.56, val, size_pt=27.0, color_hex=col, bold=True, margin_lr=0.0)
        add_textbox(s2, kx + 0.18, 2.34, 2.52, 0.28, unit, size_pt=10.0, color_hex=HEX_INK, bold=True, margin_lr=0.0)
        add_textbox(s2, kx + 0.18, 2.64, 2.52, 0.28, note, size_pt=8.2, color_hex=HEX_MUTED, margin_lr=0.0)

    pillars = [
        ("01 · Trọng tâm tải nằm ở đâu?", HEX_CTU, [
            ("DLP & CONVEYING: ", "gánh 771,59 / 1.095,07 thùng/ca (70,5% toàn xưởng)."),
            ("AGV & CTU: ", "chiếm 96,8% số thùng (543,79 và 516,27 th/ca)."),
            ("AMM (Cellcon): ", "chỉ 35,01 hộp/ca (3,2%) — 1 xe đủ tải, thêm 1 xe dự phòng N+1."),
            ("Nút cổ chai mặt bằng: ", "toàn bộ 3 đội xe đều đi chung 1 cửa cuốn (~204 lượt/giờ)."),
        ]),
        ("02 · Tại sao không áp cứng kệ cũ?", HEX_RED, [
            ("2 mã rút cực nhanh: ", "3V2L700140 (CTU) và 3V2XC29011 (AGV) hết 1 thùng mỗi 5,8 phút."),
            ("Nhỏ hơn Lead Time: ", "1 vòng gọi hàng CTU đã mất ~15,2 phút (0Q) chưa kể xếp hàng."),
            ("Bằng chứng stress test: ", "giữ kệ cứng 3 th CTU / 2 th AGV dù đủ 49 xe vẫn dừng 166,2 lần."),
            ("Giải pháp: ", "tăng buffer cục bộ cho đúng 4 mã top (4–8 thùng/mã)."),
        ]),
        ("03 · Vì sao biên độ là 47 → 61 xe?", HEX_AGV, [
            ("Gói A — 47 xe: ", "mốc tối thiểu chỉ tính Outbound (Inbound = 0, CTU A = 100%)."),
            ("Gói B — 53 xe (Đề xuất): ", "cộng Inbound 300 th/ca & CTU availability 95%."),
            ("Gói C — 61 xe (Bền vững): ", "Inbound 516 th/ca cân bằng 1:1 (2 sóng) & CTU A = 90%."),
            ("Chìa khóa tiết kiệm: ", "chốt tải Inbound, nâng ổn định CTU & dời bãi AGV gần line."),
        ]),
    ]
    for i, (head, col, bullets) in enumerate(pillars):
        px = 0.55 + i * 4.16
        add_rect(s2, px, 3.28, 3.91, 2.74, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.04)
        add_rect(s2, px, 3.28, 0.08, 2.74, fill_hex=col, border_hex=None)
        add_textbox(s2, px + 0.22, 3.44, 3.55, 0.34, head, size_pt=12.0, color_hex=HEX_NAVY, bold=True, margin_lr=0.0)
        add_rect(s2, px + 0.22, 3.82, 3.48, 0.015, fill_hex=HEX_BORDER, border_hex=None)
        add_rich_bullets(s2, px + 0.20, 3.94, 3.55, 1.95, bullets, size_pt=9.6, space_after_pt=6.0, bullet_hex=col)

    # Bottom roadmap strip
    add_rect(s2, 0.55, 6.24, 12.23, 0.60, fill_hex=HEX_NAVY, border_hex=None, rounded=True, radius=0.14)
    add_textbox(
        s2, 0.80, 6.32, 11.75, 0.44,
        "MẠCH TRÌNH BÀY:    Q1–Q2 Đề bài & Dữ liệu   →   Q3–Q4 Tải & Điểm nghẽn   →   Q5–Q6 Chu kỳ & Cách nhẩm   →   Q7 Bẫy Excel   →   Q8 Giả định mở   →   3 Gói xe & 5 Quyết định",
        size_pt=9.4, color_hex=HEX_WHITE, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0,
    )

    set_notes(s2, """
Nếu Sếp chỉ có 1 phút, chốt đúng 4 con số ở trên cùng:
1. Tổng tải 4 line là 1.095,07 thùng/ca (488 mã), gấp ~28 lần mô hình nháp FlexSim cũ (23 mã FUSER = 37,7 th/ca).
2. Trước khi tính đã xử lý 5 lỗi dữ liệu trong Excel gốc để số không bị lệch tới 40%.
3. Kết quả DES v3.0 (5 ca × 5 seed, 0 Line Stop): Gói B khuyến nghị 53 xe (14 ACR, 21 CTU, 16 AGV, 2 AMM). Riêng AGV có đơn giá tham khảo $8.857/xe → $141.712.
4. Điểm quan trọng nhất: tăng số xe KHÔNG đủ — bắt buộc mở rộng sức chứa buffer tại line cho 4 mã vỏ lớn rút nhanh nhất.
""")

    # ======================================================================
    # SLIDE 3 — Q1: QUY MÔ BÀI TOÁN & 4 ĐỘI XE
    # ======================================================================
    s3 = prs.slides.add_slide(blank)
    add_chrome(
        s3, 3, "Q1 / 08 · QUY MÔ & MỤC TIÊU",
        "Cấp phát cho 4 line chữ U độc lập qua 1 cửa cuốn chung, Takt 115 s",
        "Q1: Bài toán yêu cầu tính gì, ở quy mô nào và 4 đội thiết bị phân vai ra sao?",
        HEX_CTU,
    )

    # Left schematic card
    add_rect(s3, 0.55, 1.50, 8.05, 5.15, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s3, img_layout, 0.65, 1.60, 7.85, 4.95)

    # Right 4 fleet cards + baseline box
    fleets_info = [
        ("ACR · Robot kho AMS", HEX_ACR, "Rút thùng Oricon từ kệ 5 tầng Block 2/3 đặt lên băng tải xuất (tỉ lệ 1–1, 340 s/th). Kiêm nhập kho Inbound."),
        ("CTU · Xe cấp Oricon/Hancon", HEX_CTU, "Nhận Oricon từ băng tải → chạy ra giá STD đổi đồng thời 1 thùng đầy (tầng trên) & 1 vỏ rỗng (tầng dưới)."),
        ("AGV · Xe 3 tầng tự động", HEX_AGV, "Chở thùng 非Oricon (carton/thùng ngoài). Công nhân picking/scan trong cửa sổ 300 s, gom tối đa 3 thùng."),
        ("AMM · Robot có cánh tay", HEX_AMM, "Đế Atlas Slim + tay DOBOT CR5. Cấp hộp nhỏ Cellcon lên bàn thao tác (thu vỏ trước → cấp đầy sau)."),
    ]
    for i, (fname, col, desc) in enumerate(fleets_info):
        fy = 1.50 + i * 1.05
        add_rect(s3, 8.80, fy, 3.98, 0.93, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.06)
        add_rect(s3, 8.80, fy, 0.11, 0.93, fill_hex=col, border_hex=None)
        add_textbox(s3, 9.02, fy + 0.08, 3.64, 0.27, fname, size_pt=10.3, color_hex=col, bold=True, margin_lr=0.0)
        add_textbox(s3, 9.02, fy + 0.35, 3.64, 0.52, desc, size_pt=8.4, color_hex=HEX_INK, line_spacing=1.16, margin_lr=0.0)

    # Bottom baseline card
    add_rect(s3, 8.80, 5.72, 3.98, 0.93, fill_hex=HEX_NAVY, border_hex=None, rounded=True, radius=0.06)
    add_textbox(s3, 8.98, 5.80, 3.62, 0.25, "ĐỊNH MỨC CHUẨN (SHEET Total 纏め)", size_pt=8.3, color_hex="#93C5FD", bold=True, margin_lr=0.0)
    add_textbox(
        s3, 8.98, 6.06, 3.62, 0.52,
        "• 20 người × 4 line = 80 người  |  80 giá STD riêng\n• 238 máy/ca × 115 s = 27.370 s (≈ 7,60 giờ)\n• Tốc độ giả định Excel: 25 m/phút (0,417 m/s)",
        size_pt=8.2, color_hex=HEX_WHITE, line_spacing=1.22, margin_lr=0.0,
    )

    set_notes(s3, """
Nhấn mạnh 3 ý khi trình bày Slide 3:
- Bài toán phải cấp đồng thời cho 4 dây chuyền chữ U độc lập (FUSER, CONVEYING ASSY, DLP, IMAGE) — mỗi line có 20 giá STD riêng nên tổng là 80 trạm, không được gộp chung STD1..20.
- Toàn bộ CTU, AGV và AMM sau khi rời kho đều phải chui qua duy nhất 1 cửa cuốn chung để vào 2 nhánh hành lang 1 chiều, rồi gom lại 1 tuyến về duy nhất.
- Sản lượng mục tiêu 238 máy/ca ứng với Takt 115 s → thời gian sản xuất hiệu dụng 27.370 s (≈ 7,60 giờ/ca). Mục tiêu kép: tìm số lượng 4 đội xe VÀ ngưỡng tồn kho cạnh line để 0 Line Stop.
""")

    # ======================================================================
    # SLIDE 4 — Q2: CẤU TRÚC 6 SHEET & NGUỒN DỮ LIỆU
    # ======================================================================
    s4 = prs.slides.add_slide(blank)
    add_chrome(
        s4, 4, "Q2 / 08 · CẤU TRÚC ĐẦU VÀO",
        "Trong 6 sheet Excel, sheet Data & điều kiện là nguồn tính toán cốt lõi",
        "Q2: File Excel đề bài gồm những sheet nào, còn ảnh/video FlexSim và tài liệu PTHTCT đóng vai trò gì?",
        HEX_CTU,
    )

    headers_s4 = ["Tên Sheet", "Kích thước", "Trạng thái", "Vai trò", "Nội dung & lưu ý khi sử dụng"]
    rows_s4 = [
        ["Data", "489 × 21 (A–U)", "Hiển thị", "NGUỒN CHÍNH", "488 mã linh kiện duy nhất, định mức SL/máy, 入数/Box, cờ xe (G/H/I), vị trí (K/STD) và thời gian/khoảng cách (L–U)."],
        ["điều kiện", "27 × 1", "Hiển thị", "NGUỒN CHÍNH", "Luật vận hành cho AMM (2 thùng/mã, ngưỡng Threshold), AGV (gom ≤3 thùng / 300 s + ví dụ), CTU & ACR (340 s / 97 s)."],
        ["Total 纏め", "7 × 11", "Hiển thị", "Định mức", "Tổng số mã, nhân công (20), Takt (115 s), 238 máy/ca, tốc độ 25 m/phút. Cột E–G chia theo tỷ lệ ước lượng (ra số lẻ)."],
        ["Total layout.2", "183 × 251", "Hiển thị", "Mặt bằng", "Bản vẽ vị trí kho AMS, cửa nối chung và 4 line chữ U (PrintArea gốc chỉ khoanh $CH$42:$HE$68, cần bỏ khi xem)."],
        ["Detail layout", "1 × 1 (ảnh)", "Hiển thị", "Tham chiếu", "Hình minh họa cơ chế cấp đầy / trả vỏ 3 tầng tại bàn thao tác & giá STD."],
        ["Total layout.1", "183 × 251", "Đang ẩn", "Bản lưu cũ", "Trùng cấu trúc với Total layout.2 — không dùng để tính toán."],
    ]
    add_styled_table(
        s4, 0.55, 1.54, 12.23, 3.12,
        headers_s4, rows_s4,
        col_widths=[1.85, 1.45, 1.10, 1.55, 6.28],
        col_aligns=[PP_ALIGN.LEFT, PP_ALIGN.CENTER, PP_ALIGN.CENTER, PP_ALIGN.CENTER, PP_ALIGN.LEFT],
        font_pt=9.2, header_pt=9.3,
        row_highlights={0: HEX_BLUE_BG, 1: HEX_BLUE_BG},
        bold_cols={0, 3},
    )

    # Bottom 2 insight cards
    add_rect(s4, 0.55, 4.92, 5.95, 1.82, fill_hex=HEX_AMB_BG, border_hex=HEX_AMB_BD, border_pt=1.0, rounded=True, radius=0.04)
    add_textbox(s4, 0.78, 5.07, 5.48, 0.30, "Kiểm tra nhanh 2 điểm dễ nhầm trên file Excel", size_pt=11.0, color_hex="#92400E", bold=True, margin_lr=0.0)
    add_rich_bullets(s4, 0.76, 5.42, 5.50, 1.22, [
        ("Tỷ lệ ước lượng ở Total 纏め: ", "cột E–G nhân cứng 50% / 20% / 30% trên hàng VN nên ra số mã lẻ (188,0 / 75,2 / 224,8). Khi tính luôn đếm thực tế từ Data (189 / 75 / 224 = 488 mã)."),
        ("Đã diff bản 03/12 vs 09/12: ", "trên toàn bộ 6 sheet (công thức & giá trị), chỉ khác đúng 8 ô Data!K253:K260 sửa typo SDT19 → STD19. 0 dòng BOM hay khoảng cách thay đổi."),
    ], size_pt=9.1, space_after_pt=6.0, bullet_hex=HEX_AGV)

    add_rect(s4, 6.83, 4.92, 5.95, 1.82, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=1.0, rounded=True, radius=0.04)
    add_rect(s4, 6.83, 4.92, 0.09, 1.82, fill_hex=HEX_NAVY, border_hex=None)
    add_textbox(s4, 7.08, 5.07, 5.48, 0.30, "Phân vai rõ các tài liệu bổ trợ ngoài Excel", size_pt=11.0, color_hex=HEX_NAVY, bold=True, margin_lr=0.0)
    add_rich_bullets(s4, 7.06, 5.42, 5.50, 1.22, [
        ("Ảnh & video FlexSim 2025: ", "mới chạy nháp 23 mã của riêng line FUSER (≈ 7,3% tải CTU). Chủ yếu lấy cảm hứng cách mô phỏng 3D, bố cục dashboard & biểu đồ tròn độ bận."),
        ("Tài liệu đào tạo PTHTCT: ", "dùng để bổ sung các thông số Excel bỏ trống (tải Inbound ACR, tốc độ bấm giờ CTU, sạc 30 s, luật AGV ≠ công đoạn, thời gian tay robot AMM)."),
    ], size_pt=9.1, space_after_pt=6.0, bullet_hex=HEX_NAVY)

    set_notes(s4, """
Slide 4 giúp chốt phạm vi nguồn dữ liệu ngay từ đầu:
- Đề bài chính là file Excel "Dữ liệu mô phỏng 4 line 1 (1).xlsx", trong đó sheet Data và điều kiện quyết định 100% logic tính.
- Hai điểm cộng về độ cẩn thận: (1) Không lấy số mã ước lượng lẻ từ Total纏め; (2) Đã đối chiếu tự động bản Excel lưu ngày 09/12 với bản gốc 03/12 — xác nhận 100% BOM & khoảng cách giữ nguyên, chỉ sửa 8 ô chính tả SDT19 → STD19.
- Định vị đúng ảnh/video FlexSim chỉ làm tham khảo hình ảnh/dashboard, tránh hiểu nhầm cấu hình 3 ACR + 5 CTU trong ảnh là đủ cho cả 4 line.
""")

    # ======================================================================
    # SLIDE 5 — Q3: PHÂN BỔ TẢI VẬN CHUYỂN
    # ======================================================================
    s5 = prs.slides.add_slide(blank)
    add_chrome(
        s5, 5, "Q3 / 08 · TẢI VẬN CHUYỂN",
        "DLP & CONVEYING chiếm 70,5% tải; CTU & AGV gánh 96,8% tổng thùng",
        "Q3: Từ 488 mã linh kiện, đổi ra nhu cầu vận chuyển (thùng/ca) bằng cách nào và dồn vào đâu?",
        HEX_CTU,
    )

    # Top formula ribbon
    add_rect(s5, 0.55, 1.48, 12.23, 0.48, fill_hex=HEX_BLUE_BG, border_hex=HEX_BLUE_BD, border_pt=0.9, rounded=True, radius=0.14)
    add_textbox(
        s5, 0.75, 1.54, 11.83, 0.36,
        "Công thức quy đổi:    Số thùng/ca  =  238 × SL/1 máy (cột D) ÷ 入数/Box (cột F)       |       Thời gian hết 1 thùng (s)  =  115 × F ÷ D",
        size_pt=10.1, color_hex=HEX_NAVY, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0,
    )

    # Left chart card
    add_rect(s5, 0.55, 2.12, 7.15, 4.62, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s5, img_by_line, 0.65, 2.22, 6.95, 4.15)
    add_textbox(s5, 0.78, 6.40, 6.70, 0.26,
                "★ 3 trạm tải cao nhất: CONVEYING STD18 (80,34 th · AGV) · CONVEYING STD6 (80,05 th · CTU) · DLP STD15 (73,39 th · AGV+CTU)",
                size_pt=7.7, color_hex=HEX_RED, bold=True, margin_lr=0.0)

    # Right donut + summary table
    add_rect(s5, 7.92, 2.12, 4.86, 2.86, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s5, img_donut, 8.02, 2.18, 4.66, 2.74)

    add_styled_table(
        s5, 7.92, 5.10, 4.86, 1.64,
        ["Đội xe", "Số mã", "Thùng/ca", "Th/giờ", "Xuất xứ LK"],
        [
            ["AGV (I)", "224", "543,79", "71,55", "112 VN · 100 HK · 12 JP"],
            ["CTU (G)", "189", "516,27", "67,93", "100% VN (189)"],
            ["AMM (H)", "75", "35,01", "4,61", "100% VN (75)"],
            ["Tổng", "488", "1.095,07", "144,09", "376 VN · 100 HK · 12 JP"],
        ],
        col_widths=[0.96, 0.60, 0.84, 0.66, 1.80],
        col_aligns=[PP_ALIGN.LEFT, PP_ALIGN.RIGHT, PP_ALIGN.RIGHT, PP_ALIGN.RIGHT, PP_ALIGN.LEFT],
        font_pt=8.2, header_pt=8.3,
        row_highlights={3: HEX_BLUE_BG},
        bold_cols={0, 2},
    )

    set_notes(s5, """
Số liệu trên slide này đã được kiểm chứng khớp 100% sau khi gỡ 22 dòng trùng cờ bên IMAGE:
- DLP là line nặng nhất (418,36 th/ca, chiếm 38,2%), chủ yếu là thùng carton/ngoài Oricon do AGV cấp (261,22 th/ca).
- CONVEYING ASSY nặng thứ hai (353,23 th/ca, chiếm 32,3%), chủ yếu là Oricon do CTU cấp (217,32 th/ca).
- Riêng 2 line này chiếm 70,5% tổng lưu lượng — nên bất kỳ giải pháp tối ưu bố trí mặt bằng hay gom chuyến nào cũng nên ưu tiên DLP và CONVEYING trước.
- Lưu ý: nếu cả 3 đội xe đều chạy lẻ 1 thùng/chuyến thì riêng lượng xe chui qua cửa cuốn chung là 144,1 × 2 ≈ 288 lượt/giờ (~12,5 s/lượt!).
""")

    # ======================================================================
    # SLIDE 6 — Q4: RỦI RO CẠN TỒN & BUFFER CẠNH LINE
    # ======================================================================
    s6 = prs.slides.add_slide(blank)
    add_chrome(
        s6, 6, "Q4 / 08 · ĐIỂM NGHẼN TỒN KHO",
        "Đủ xe vẫn dừng line nếu giữ cứng 2–3 thùng ở các mã vỏ lớn",
        "Q4: Tại sao bài toán tính số xe bắt buộc phải giải cùng bài toán buffer cạnh line?",
        HEX_RED,
    )

    # Left chart card
    add_rect(s6, 0.55, 1.50, 7.30, 5.20, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s6, img_race, 0.65, 1.62, 7.10, 4.70)
    add_textbox(s6, 0.78, 6.38, 6.85, 0.26,
                "Ghi chú: 0Q = chưa tính chờ hàng đợi; Stress = +340 s (chờ 1 thùng ở ACR) hoặc +300 s (chờ 1 nhịp gom AGV).",
                size_pt=7.7, color_hex=HEX_MUTED, italic=True, margin_lr=0.0)

    # Right table + stress-test callout + takeaway
    add_textbox(s6, 8.05, 1.50, 4.73, 0.28, "Top 4 mã rút nhanh nhất & buffer gợi ý (DES v3.0)",
                size_pt=10.3, color_hex=HEX_NAVY, bold=True, margin_lr=0.0)
    add_styled_table(
        s6, 8.05, 1.84, 4.73, 2.25,
        ["Mã LK / Trạm", "Xe", "入数", "Th/ca", "Hết 1 th", "Gợi ý"],
        [
            ["3V2L700140\nCONV · STD6", "CTU", "3", "79,3", "5,8 ph", "7–8 th"],
            ["3V2XC29011\nCONV · STD18", "AGV", "3", "79,3", "5,8 ph", "6 th"],
            ["3V2ND29010\nCONV · STD11", "CTU", "5", "47,6", "9,6 ph", "5 th"],
            ["3V2L712010\nDLP · STD15", "AGV", "20*", "47,6", "9,6 ph", "4 th"],
        ],
        col_widths=[1.48, 0.54, 0.52, 0.60, 0.78, 0.81],
        col_aligns=[PP_ALIGN.LEFT, PP_ALIGN.CENTER, PP_ALIGN.CENTER, PP_ALIGN.RIGHT, PP_ALIGN.RIGHT, PP_ALIGN.CENTER],
        header_hex=HEX_NAVY, font_pt=8.4, header_pt=8.4,
        row_highlights={0: HEX_RED_BG, 1: HEX_RED_BG},
        bold_cols={0, 5},
    )
    add_textbox(s6, 8.05, 4.13, 4.73, 0.22, "*3V2L712010 dùng 4 cái/máy → 20 ÷ 4 = 5 máy/thùng (575 s = 9,6 phút).",
                size_pt=7.5, color_hex=HEX_MUTED, italic=True, margin_lr=0.0)

    # Crimson evidence box
    add_rect(s6, 8.05, 4.46, 4.73, 1.12, fill_hex=HEX_RED_BG, border_hex=HEX_RED, border_pt=1.2, rounded=True, radius=0.05)
    add_textbox(s6, 8.24, 4.56, 4.35, 0.26, "BẰNG CHỨNG STRESS TEST (DES v3.0 · 5 CA × 5 SEED)",
                size_pt=8.2, color_hex=HEX_RED, bold=True, margin_lr=0.0)
    add_textbox(
        s6, 8.24, 4.83, 4.35, 0.66,
        "Giữ kệ cứng 3 thùng CTU / 2 thùng AGV ngay cả khi cấp đủ 49 xe (9 ACR · 20 CTU · 18 AGV · 2 AMM, độ bận chỉ 64%–77%) → vẫn dừng line TB 166,2 lần (5/5 seed)!",
        size_pt=8.9, color_hex=HEX_INK, line_spacing=1.20, margin_lr=0.0,
    )

    # Action takeaway card
    add_rect(s6, 8.05, 5.72, 4.73, 0.98, fill_hex=HEX_TEAL_BG, border_hex=HEX_TEAL_BD, border_pt=1.0, rounded=True, radius=0.05)
    add_textbox(s6, 8.24, 5.82, 4.35, 0.24, "ĐỀ XUẤT XỬ LÝ THỰC TẾ", size_pt=8.2, color_hex=HEX_AMM, bold=True, margin_lr=0.0)
    add_textbox(
        s6, 8.24, 6.07, 4.35, 0.54,
        "Chỉ 4–10 mã / 488 mã (≈ 1%–2%) cần mở rộng giá đệm (4–8 thùng) hoặc cấp làn riêng/pallet gần line; 479 mã còn lại giữ nguyên 2–3 thùng an toàn.",
        size_pt=8.6, color_hex=HEX_INK, line_spacing=1.18, margin_lr=0.0,
    )

    set_notes(s6, """
Đây là phát hiện dễ thuyết phục Sếp nhất về mặt kỹ thuật:
- Chỉ cần nhìn 2 mã đầu bảng: 3V2L700140 (BASE CONVEYING H ASSY) và 3V2XC29011 (GUIDE DU RIGHT). Mỗi thùng chỉ chứa 3 cái → 3 × 115 s = 345 s (5,8 phút) là hết sạch 1 thùng.
- Trong khi đó, 1 lệnh gọi Oricon phải qua ACR (340 s) + băng tải (194 s) + CTU lấy/chạy/cấp (~380 s) ≈ 15,2 phút (nếu phải chờ thêm 1 thùng trước ở ACR là 20,8 phút) — dài hơn cả 3 thùng cộng lại (17,3 phút)!
- Không cần mở rộng cả 80 giá STD; chỉ cần mở rộng giá đệm cục bộ cho đúng 4 mã top (hoặc đặt giá phụ/line-side pallet) để đạt 0 Line Stop.
""")

    # ======================================================================
    # SLIDE 7 — Q5: CHU KỲ (CYCLE TIME) VS LEAD TIME
    # ======================================================================
    s7 = prs.slides.add_slide(blank)
    add_chrome(
        s7, 7, "Q5 / 08 · LUỒNG & THỜI GIAN",
        "Tách biệt Lead Time (tính tồn kho) và Cycle Time (tính số lượng xe)",
        "Q5: Cơ chế cấp hàng và cấu trúc thời gian của ACR/CTU, AGV và AMM trong Excel hoạt động thế nào?",
        HEX_CTU,
    )

    add_rect(s7, 0.55, 1.48, 12.23, 4.02, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s7, img_cycle, 0.70, 1.56, 11.93, 3.86)

    bottom_cards = [
        ("CTU · Đổi đồng thời 1–1 tại STD", HEX_CTU,
         "• 1 chuyến = 1 đầy (trên) + 1 rỗng (dưới).\n• Cấp đầy & thu vỏ tại cùng 1 điểm dừng STD.\n• Sạc 20 s trong Excel (map Atlas RFID: 30 s)."),
        ("AGV · Cấp trước → Thu vỏ sau", HEX_AGV,
         "• Cửa sổ gom 300 s (100 s picking/scan mỗi thùng).\n• Luật PTHTCT: gom ≤3 thùng KHÁC công đoạn.\n• Thu vỏ rỗng tách điểm riêng ở gầm bàn (Under Table)."),
        ("AMM · Thu vỏ trước → Cấp sau", HEX_AMM,
         "• Khay trên chở 1 HAN-CON (tối đa 6 Cellcon).\n• Khay dưới hiện chưa vận hành (Q&A KDC).\n• Tải tay DOBOT CR5 hữu ích ≤ 3,5 kg (không AI)."),
    ]
    for i, (head, col, body) in enumerate(bottom_cards):
        bx = 0.55 + i * 4.16
        add_rect(s7, bx, 5.66, 3.91, 1.18, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.05)
        add_rect(s7, bx, 5.66, 3.91, 0.07, fill_hex=col, border_hex=None)
        add_textbox(s7, bx + 0.18, 5.79, 3.55, 0.27, head, size_pt=10.1, color_hex=col, bold=True, margin_lr=0.0)
        add_textbox(s7, bx + 0.18, 6.08, 3.55, 0.68, body, size_pt=8.4, color_hex=HEX_INK, line_spacing=1.24, margin_lr=0.0)

    set_notes(s7, """
Slide 7 giải thích một lỗi rất hay gặp khi tính tay:
- Nhiều người cộng cả ACR (340 s) + băng tải (194 s) + CTU (800 s) = 1.334 s rồi chia để tính số CTU → SAI vì trong lúc ACR rút kệ và thùng chạy trên băng tải, CTU không đứng chết mà đi chuyến khác!
- Quy tắc chuẩn: Lead Time (tổng từ lúc gọi đến khi thùng đặt lên STD ≈ 910–940 s) dùng để tính tồn kho/ngưỡng gọi hàng. Còn tính số xe phải dùng Cycle Time riêng của từng nút: ACR = 340 s/thùng, CTU = ~800 s/vòng.
- 3 thẻ bên dưới tóm tắt luôn điểm khác nhau quan trọng nhất về trình tự cấp/thu vỏ theo tài liệu PTHTCT.
""")

    # ======================================================================
    # SLIDE 8 — Q6: NHẨM NHANH SÀN LÝ THUYẾT VS DES
    # ======================================================================
    s8 = prs.slides.add_slide(blank)
    add_chrome(
        s8, 8, "Q6 / 08 · CÔNG THỨC NHẨM NHANH",
        "Công thức sàn 100% giúp kiểm tra nhanh độ hợp lý của mô phỏng",
        "Q6: Không cần phần mềm phức tạp, nhẩm tay tối thiểu phải cần bao nhiêu xe cho 4 line?",
        HEX_CTU,
    )

    add_rect(s8, 0.55, 1.48, 12.23, 0.52, fill_hex=HEX_NAVY, border_hex=None, rounded=True, radius=0.14)
    add_textbox(
        s8, 0.75, 1.54, 11.83, 0.40,
        "Số xe tối thiểu @100%  =  ( Số chuyến / ca  ×  Chu kỳ TB 1 chuyến )  ÷  27.370 s      →      Chia 0,80 để dự phòng xếp hàng & tắc đường",
        size_pt=10.3, color_hex=HEX_WHITE, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0,
    )

    # Left chart card
    add_rect(s8, 0.55, 2.16, 7.05, 4.64, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s8, img_floor, 0.65, 2.24, 6.85, 4.30)
    add_textbox(s8, 0.78, 6.53, 6.65, 0.22,
                "Sàn 100%: ACR=516,3×340 | CTU=516,3×800 | AGV=(543,8/2,5)×1.144 | AMM=(35,0/6)×1.039 (tất cả ÷ 27.370 s).",
                size_pt=7.3, color_hex=HEX_MUTED, italic=True, margin_lr=0.0)

    # Right explanation card
    add_rect(s8, 7.82, 2.16, 4.96, 4.64, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_textbox(s8, 8.06, 2.34, 4.50, 0.30, "Giải thích chênh lệch từ sàn 100% → DES",
                size_pt=11.3, color_hex=HEX_NAVY, bold=True, margin_lr=0.0)
    add_rect(s8, 8.06, 2.69, 4.46, 0.015, fill_hex=HEX_BORDER, border_hex=None)
    add_rich_bullets(s8, 8.04, 2.84, 4.50, 3.15, [
        ("ACR (6,4 → 9 → 14 xe): ", "chỉ xuất kho cần 6,4 ÷ 0,8 ≈ 8–9 xe (DES: 9 xe bận 72,5%). Cộng thêm 300 th/ca nhập kho Inbound tăng lên 14 xe (bận 76,9%)."),
        ("CTU (15,1 → 19 → 21 xe): ", "chạy cứng 1–1 nên 15 xe là trần vật lý không thể thấp hơn. Dự phòng 80% cần 19 xe; hạ availability xuống 95% cần 21 xe."),
        ("AGV (9,1 → 15 → 16 xe): ", "cắt cứng cửa sổ 300 s + cấm gom cùng công đoạn kéo lô TB từ 2,67 → 2,10 th/ch và thêm điểm trả Under Table. (Nếu chạy lẻ 1 th/ch phải cần 28 xe!)"),
        ("AMM (0,2 → 1 → 2 xe): ", "tải nhẹ (35 th/ca); ngay cả với tay robot 60/60/60 s, 1 AMM chỉ bận 45,8%. Đề xuất 2 xe để dự phòng N+1 khi bảo trì."),
    ], size_pt=9.4, space_after_pt=8.5, bullet_hex=HEX_CTU)

    add_rect(s8, 8.06, 6.06, 4.48, 0.56, fill_hex=HEX_BLUE_BG, border_hex=HEX_BLUE_BD, border_pt=0.8, rounded=True, radius=0.10)
    add_textbox(s8, 8.20, 6.13, 4.20, 0.42,
                "Mẹo kiểm chứng: nếu ai đó đề xuất < 7 ACR hoặc < 15 CTU (chạy 1–1) cho đủ 4 line → chắc chắn thiếu công suất vật lý.",
                size_pt=8.2, color_hex=HEX_NAVY, bold=True, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0)

    set_notes(s8, """
Sếp thường hay hỏi: "Sao mô phỏng lại ra nhiều xe thế, có bị lỗi code không?". Slide 8 trả lời bằng phép nhân chia cấp 1:
- Riêng xuất 516,27 thùng Oricon/ca × 340 s ÷ 27.370 s = 6,41 ACR chạy không ngừng nghỉ 100%. Chia 0,80 ra ngay 8–9 ACR — khớp sát DES v3.0 (9 ACR bận 72,5%).
- Tương tự, 516,27 × 800 s ÷ 27.370 s = 15,09 CTU chạy 100% — chia 0,80 ra ngay 19 CTU — khớp sát DES v3.0 (19 CTU bận 80,8% khi sạc 30 s, tốc độ đo thực).
- Với AGV, gom chuyến là yếu tố sống còn: chạy lẻ cần tới 28 xe (và 278 lượt qua cửa/giờ), gom ≤3 thùng giảm gần một nửa xuống 15–16 xe.
""")

    # ======================================================================
    # SLIDE 9 — Q7: 5 BẪY DỮ LIỆU TRONG EXCEL GỐC
    # ======================================================================
    s9 = prs.slides.add_slide(blank)
    add_chrome(
        s9, 9, "Q7 / 08 · KIỂM TOÁN DỮ LIỆU",
        "Làm sạch 5 lỗi dữ liệu gốc giúp tránh sai lệch tới 40%–50% tải",
        "Q7: Nếu đổ thẳng sheet Data vào công thức hoặc phần mềm mô phỏng mà không kiểm toán sẽ sai ở đâu?",
        HEX_RED,
    )

    traps = [
        ("RẤT CAO", HEX_RED, HEX_RED_BG, "45 dòng VLOOKUP ra file ngoài",
         "Cột G ở CONVEYING ASSY trỏ tới [14]Tuấn.All (206,38 th/ca). File có 14 external link & 196 #REF!.",
         "Bấm 'Update Links' trong Excel sẽ nổ #N/A → bay mất 40% tải CTU!",
         "Đóng băng giá trị cache 'o', loại bỏ toàn bộ 14 link ngoài."),
        ("RẤT CAO", HEX_RED, HEX_RED_BG, "299/299 dòng AMM & AGV sai Q, U",
         "Cột Q ghi tiêu đề (m) nhưng dán '=135/25*60 = 324' (giây!). Cột U cộng P+T (rỗng) nên ra 0.",
         "Sai toàn bộ quãng đường & bỏ mất chiều về của 299 mã AGV/AMM.",
         "Ánh xạ Q, U (m) từ 55 trạm CTU đo thực + nội suy 25 trạm nhánh U."),
        ("CAO", HEX_AGV, HEX_AMB_BG, "22 dòng trùng cờ CTU + AGV",
         "Bên line IMAGE, 22 dòng đánh dấu 'o' đồng thời ở cả cột G (CTU) và cột I (AGV).",
         "Đếm đôi 22 mã, làm phình giả tải AGV và lệch tổng IMAGE.",
         "Xóa cờ trùng cột I, giữ CTU (khớp 40 CTU · 16 AMM · 41 AGV)."),
        ("CAO", HEX_AGV, HEX_AMB_BG, "Trùng tên STD1–STD20 giữa 4 line",
         "Cả 4 dây chuyền đều dùng cùng nhãn STD1..STD20 ở cột K.",
         "Pivot theo riêng cột K sẽ gộp 4 trạm thành 1, xác định sai cổ chai.",
         "Chuẩn hóa khóa ghép (UNIT/SUB, STD) = đúng 80 trạm độc lập."),
        ("TRUNG BÌNH", HEX_CTU, HEX_BLUE_BG, "Xung đột khoảng cách & số lẻ",
         "3 trạm lệch mét giữa các dòng (DLP STD10/16, FUSER STD11); 10 dòng 入数 lẻ (21,4); 8 typo SDT19*.",
         "Tạo 2 quãng đường khác nhau cho cùng 1 giá đỡ & tách sai STD19.",
         "Chốt theo bước hình học lân cận; *bản 09/12 đã tự sửa SDT19→STD19."),
    ]

    # Column labels above cards
    col_lbls = [(0.55, 1.12, "MỨC ĐỘ"), (1.76, 2.75, "LỖI TRONG FILE GỐC"), (4.60, 3.05, "BIỂU HIỆN CỤ THỂ"),
                (7.74, 2.50, "HẬU QUẢ NẾU BỎ QUA"), (10.33, 2.45, "CÁCH ĐÃ XỬ LÝ")]
    for lx, lw, ltxt in col_lbls:
        add_textbox(s9, lx, 1.48, lw, 0.25, ltxt, size_pt=7.9, color_hex=HEX_MUTED, bold=True, margin_lr=0.04)

    for i, (sev, scol, sbg, name, symptom, impact, fix) in enumerate(traps):
        ry = 1.78 + i * 0.89
        add_rect(s9, 0.55, ry, 12.23, 0.78, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.85, rounded=True, radius=0.06)
        add_rect(s9, 0.55, ry, 0.08, 0.78, fill_hex=scol, border_hex=None)
        sp = add_rect(s9, 0.72, ry + 0.22, 0.90, 0.34, fill_hex=sbg, border_hex=scol, border_pt=0.8, rounded=True, radius=0.25)
        sp.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        pp = sp.text_frame.paragraphs[0]
        pp.alignment = PP_ALIGN.CENTER
        pr = pp.add_run()
        pr.text = sev
        pr.font.name = FONT_NAME
        pr.font.size = Pt(7.1)
        pr.font.bold = True
        pr.font.color.rgb = rgb(scol)

        add_textbox(s9, 1.74, ry + 0.12, 2.76, 0.54, name, size_pt=9.6, color_hex=HEX_NAVY, bold=True, valign=MSO_ANCHOR.MIDDLE)
        add_textbox(s9, 4.58, ry + 0.08, 3.06, 0.62, symptom, size_pt=8.4, color_hex=HEX_INK, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.14)
        add_textbox(s9, 7.72, ry + 0.08, 2.52, 0.62, impact, size_pt=8.4, color_hex=HEX_RED if scol == HEX_RED else "#92400E", bold=(scol == HEX_RED), valign=MSO_ANCHOR.MIDDLE, line_spacing=1.14)
        add_textbox(s9, 10.31, ry + 0.08, 2.38, 0.62, fix, size_pt=8.4, color_hex="#0F766E", valign=MSO_ANCHOR.MIDDLE, line_spacing=1.14)

    # Bottom validation banner
    add_rect(s9, 0.55, 6.32, 12.23, 0.50, fill_hex=HEX_TEAL_BG, border_hex=HEX_TEAL_BD, border_pt=1.0, rounded=True, radius=0.14)
    add_textbox(
        s9, 0.78, 6.39, 11.78, 0.36,
        "✓  Đầu ra sạch: phan-tich/cleaned_bom_4lines.xlsx  —  488 mã · 1.095,07 th/ca · 7.336/7.336 ô công thức có cache · 0 link ngoài · Có sheet Audit_Log_Changes truy vết từng ô · Không sửa đè file gốc.",
        size_pt=8.7, color_hex="#0F766E", bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0,
    )

    set_notes(s9, """
Slide 9 thể hiện tính minh bạch và kỷ luật dữ liệu:
- Lỗi nguy hiểm nhất là 45 dòng VLOOKUP ngoài ở CONVEYING ASSY (206,38 th/ca ≈ 40% tải CTU) và 299 dòng AMM/AGV bị trộn đơn vị (Q=324 giây bị để trong cột mét, chiều về U=0).
- Toàn bộ thao tác sửa đều KHÔNG ghi đè file gốc mà xuất sang file mới cleaned_bom_4lines.xlsx kèm nhật ký thay đổi Audit_Log_Changes để bất kỳ ai cũng kiểm tra lại được.
- Lưu ý: 25/80 trạm hiện được nội suy dọc nhánh chữ U vì không có mã CTU đo sẵn tại đó — cần đo thực địa bổ sung ở giai đoạn chi tiết.
""")

    # ======================================================================
    # SLIDE 10 — Q8: KHOẢNG TRỐNG EXCEL & PHÂN TÍCH ĐỘ NHẠY
    # ======================================================================
    s10 = prs.slides.add_slide(blank)
    add_chrome(
        s10, 10, "Q8 / 08 · KHOẢNG TRỐNG & ĐỘ NHẠY",
        "Cùng 1 file Excel, 4 giả định thực tế quyết định biên độ 47 → 61 xe",
        "Q8: File Excel còn bỏ ngỏ những thông số nào và từng giả định làm đổi số xe ra sao (DES v3.0)?",
        HEX_AGV,
    )

    # Left gap table
    headers_s10 = ["Thông số Excel bỏ ngỏ", "Đối chiếu PTHTCT", "Tác động DES v3.0", "Mức"]
    rows_s10 = [
        ["ACR có kiêm nhập kho\n(Inbound) hay không?", "CÓ — chung cụm ACR từ Oricon Gate (chưa rõ SL/ca).", "0 → 300 → 516 th/ca:\n9 → 14 → 17–18 ACR", "Rất\ncao"],
        ["CTU chạy 1–1 hay gom\n& độ sẵn sàng (%)?", "Chốt 1–1. Chạy thử mới 3/11 OK (27,3%).", "A = 100% → 95% → 90% → 85%:\n19 → 21 → 22 → 25 CTU", "Rất\ncao"],
        ["Luật gom AGV, cắt 300 s\n& dwell thang X–Y–Z?", "≤3 thùng KHÁC CĐ; trả vỏ riêng tại Under Table.", "avgB: 2,67 → 2,10 th/ch.\nBãi A (−80 m) bớt ~2 AGV.", "Cao"],
        ["Tốc độ cua & sạc CTU\n(cột S = 20 s)?", "Thẳng 0,50 / cua 0,164 m/s. C1J: 10 s · Atlas: 30 s.", "Nhanh hơn 25 m/ph ~4,4%.\nSạc 10→30 s: +1,9 pp bận.", "Thấp\n– TB"],
        ["Băng tải M=97, N=97\n(1 chiều hay 2 đoạn)?", "Cột M & N tách 2 đoạn (= 194 s).", "avg LT CTU: 807 → 910 s\n(+102 s), không đổi số xe.", "Thấp"],
        ["Thời gian tay robot\n& khay chứa AMM?", "DOBOT CR5: 60 s mở nắp / 60 s thu / 60 s cấp. Chỉ khay trên.", "Độ bận 1 AMM: 26,5% →\n45,8% (max 5 + mở mỗi trạm: 51,5%).", "Thấp"],
    ]
    add_styled_table(
        s10, 0.55, 1.50, 6.42, 4.65,
        headers_s10, rows_s10,
        col_widths=[1.78, 1.98, 2.06, 0.60],
        col_aligns=[PP_ALIGN.LEFT, PP_ALIGN.LEFT, PP_ALIGN.LEFT, PP_ALIGN.CENTER],
        font_pt=8.1, header_pt=8.3,
        row_highlights={0: HEX_RED_BG, 1: HEX_RED_BG, 2: HEX_AMB_BG},
        bold_cols={0, 3},
    )

    add_rect(s10, 0.55, 6.26, 6.42, 0.58, fill_hex=HEX_BLUE_BG, border_hex=HEX_BLUE_BD, border_pt=0.85, rounded=True, radius=0.10)
    add_textbox(
        s10, 0.72, 6.32, 6.08, 0.46,
        "Điểm phụ đã tính kèm trong DES v3.0: tải cấp HAN-CON từ kho sang kệ HAN-C (≈ 5,6 chuyến/ca) chỉ làm tăng độ bận ACR +0,8 pp & CTU +0,1 pp.",
        size_pt=8.0, color_hex=HEX_NAVY, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0,
    )

    # Right dual sensitivity chart
    add_rect(s10, 7.15, 1.50, 5.63, 5.34, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s10, img_sens, 7.22, 1.59, 5.49, 5.16)

    set_notes(s10, """
Slide 10 giải thích với Sếp 2 đòn bẩy nhạy nhất quyết định ngân sách đầu tư:
1. Tải nhập kho Inbound của ACR: cứ thêm ~150–170 thùng nhập/ca sẽ tốn thêm ~2–3 ACR. Nếu kho nhập ban đêm/lệch ca sản xuất thì có thể giữ ở mức 9 ACR; nếu nhập song song 1:1 trong ca (516 th/ca) thì cần 17–18 ACR.
2. Độ sẵn sàng & luật chạy CTU: ở mức thử nghiệm 27,3% (3/11 OK do lỗi QR và slider arm), ngay cả 25 CTU vẫn dừng line. Cần cải tiến thiết bị đạt 90%–95% trước khi triển khai đại trà.
3. Với AGV: dời bãi đỗ sang vị trí A (gần cửa hơn 40 m mỗi chiều = −80 m/vòng) tiết kiệm được ~2 AGV (≈ $17.714) tại cùng độ bận ~65%.
""")

    # ======================================================================
    # SLIDE 11 — SO SÁNH 3 GÓI PHƯƠNG ÁN ĐỘI XE
    # ======================================================================
    s11 = prs.slides.add_slide(blank)
    add_chrome(
        s11, 11, "PHƯƠNG ÁN ĐỀ XUẤT · DES v3.0",
        "So sánh 3 gói đội xe đạt 0 Line Stop (mô phỏng 5 ca × 5 seed)",
        "Tất cả gói đều áp luật thực tế PTHTCT 2026-12-10, chạy đồng thời 4 line qua 1 cửa cuốn chung (~204 lượt/giờ, đỉnh 229/giờ)",
        HEX_NAVY,
    )

    pkgs = [
        (
            "GÓI A · TỐI THIỂU OUTBOUND",
            "Mốc sàn đối chiếu thuần đề bài Excel",
            "47 xe",
            [("ACR", "9", "72,5%"), ("CTU", "20", "76,8%"), ("AGV", "16", "73,4%"), ("AMM", "2", "22,9%")],
            "$141.712",
            [
                ("Inbound ACR: ", "0 th/ca (giả định nhập lệch ca)."),
                ("CTU: ", "Availability 100% · sạc 30 s."),
                ("AGV: ", "Cắt 300 s · ≠ CĐ · Under Table · XYZ 30 s."),
                ("AMM: ", "Max 6 · mở nắp 1×/ch · 60/60/60 s."),
                ("Buffer top: ", "3V2L700140 = 7 th · 3V2XC29011 = 6 th."),
            ],
            "Phù hợp làm đường cơ sở tối thiểu khi nhập kho tách khỏi ca lắp ráp.",
            HEX_WHITE, HEX_BORDER, 1.0, HEX_CTU, False,
        ),
        (
            "GÓI B · KHUYẾN NGHỊ THỰC TẾ",
            "Cân bằng tối ưu giữa đầu tư & rủi ro",
            "53 xe",
            [("ACR", "14", "76,9%"), ("CTU", "21", "76,7%"), ("AGV", "16", "73,4%"), ("AMM", "2", "22,9%")],
            "$141.712",
            [
                ("Inbound ACR: ", "300 th/ca (rải đều hoặc 2 sóng)."),
                ("CTU: ", "Availability 95% · sạc 30 s · blk 7,1%."),
                ("AGV: ", "Cắt 300 s · ≠ CĐ · Under Table · XYZ 30 s."),
                ("AMM: ", "Max 6 · N+1 dự phòng (bận 22,9%)."),
                ("Buffer top: ", "3V2L700140 = 8 th · 3V2XC29011 = 6 th."),
            ],
            "ĐỀ XUẤT CHỌN cho bước lập dự toán sơ bộ & xác nhận cùng PTHTCT.",
            HEX_WHITE, HEX_NAVY, 2.2, HEX_NAVY, True,
        ),
        (
            "GÓI C · BỀN VỮNG CÂN BẰNG 1:1",
            "Dự phòng cao nhất cho điều kiện khắc nghiệt",
            "61 xe",
            [("ACR", "18", "75,4%"), ("CTU", "23", "73,6%"), ("AGV", "18", "68,6%"), ("AMM", "2", "27,7%")],
            "$159.426",
            [
                ("Inbound ACR: ", "516 th/ca (= Outbound, 2 sóng đỉnh)."),
                ("CTU: ", "Availability 90% · sạc 30 s · blk 10,1%."),
                ("AGV: ", "Cắt 300 s · ≠ CĐ · Under Table · XYZ 45 s."),
                ("AMM: ", "Max 5 (1 slot đổi) · mở nắp mỗi trạm."),
                ("Buffer top: ", "3V2L700140 = 8 th · 3V2XC29011 = 6 th."),
            ],
            "Phù hợp làm phương án trần ngân sách khi kho nhập = xuất trong ca.",
            HEX_WHITE, HEX_BORDER, 1.0, HEX_ACR, False,
        ),
    ]

    for i, (ptitle, psub, ptot, fl_rows, capex, bullets, verdict, bg, bd, bpt, accent, is_rec) in enumerate(pkgs):
        cx = 0.55 + i * 4.16
        cy = 1.52 if not is_rec else 1.42
        ch = 4.66 if not is_rec else 4.76
        add_rect(s11, cx, cy, 3.91, ch, fill_hex=bg, border_hex=bd, border_pt=bpt, rounded=True, radius=0.03)
        add_rect(s11, cx, cy, 3.91, 0.72, fill_hex=accent, border_hex=None)
        if is_rec:
            rb = add_rect(s11, cx + 2.75, cy + 0.11, 1.00, 0.24, fill_hex=HEX_AGV, border_hex=None, rounded=True, radius=0.35)
            rb.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
            rbp = rb.text_frame.paragraphs[0]
            rbp.alignment = PP_ALIGN.CENTER
            rbr = rbp.add_run()
            rbr.text = "★ ĐỀ XUẤT"
            rbr.font.name = FONT_NAME
            rbr.font.size = Pt(7.0)
            rbr.font.bold = True
            rbr.font.color.rgb = rgb(HEX_WHITE)

        add_textbox(s11, cx + 0.18, cy + 0.10, 2.60 if is_rec else 3.55, 0.28, ptitle, size_pt=9.3, color_hex=HEX_WHITE, bold=True, margin_lr=0.0)
        add_textbox(s11, cx + 0.18, cy + 0.39, 3.55, 0.24, psub, size_pt=7.8, color_hex="#E2E8F0", margin_lr=0.0)

        # Total + 0 stop badge
        add_textbox(s11, cx + 0.18, cy + 0.80, 1.75, 0.48, ptot, size_pt=24.0, color_hex=accent, bold=True, margin_lr=0.0)
        zb = add_rect(s11, cx + 2.15, cy + 0.90, 1.56, 0.30, fill_hex=HEX_TEAL_BG, border_hex=HEX_TEAL_BD, border_pt=0.8, rounded=True, radius=0.30)
        zb.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        zp = zb.text_frame.paragraphs[0]
        zp.alignment = PP_ALIGN.CENTER
        zr = zp.add_run()
        zr.text = "✓ 0 Line Stop (0/5)"
        zr.font.name = FONT_NAME
        zr.font.size = Pt(7.6)
        zr.font.bold = True
        zr.font.color.rgb = rgb("#0F766E")

        # 4 mini vehicle boxes
        fcols = [HEX_ACR, HEX_CTU, HEX_AGV, HEX_AMM]
        for fi, ((fn, fcnt, futil), fc) in enumerate(zip(fl_rows, fcols)):
            fx = cx + 0.16 + fi * 0.91
            fy = cy + 1.38
            add_rect(s11, fx, fy, 0.85, 0.80, fill_hex=HEX_ROW_ALT, border_hex=HEX_BORDER, border_pt=0.75, rounded=True, radius=0.08)
            add_textbox(s11, fx, fy + 0.05, 0.85, 0.20, fn, size_pt=7.6, color_hex=fc, bold=True, align=PP_ALIGN.CENTER, margin_lr=0.0)
            add_textbox(s11, fx, fy + 0.23, 0.85, 0.32, fcnt, size_pt=14.5, color_hex=HEX_INK, bold=True, align=PP_ALIGN.CENTER, margin_lr=0.0)
            add_textbox(s11, fx, fy + 0.56, 0.85, 0.18, f"bận {futil}", size_pt=6.8, color_hex=HEX_MUTED, align=PP_ALIGN.CENTER, margin_lr=0.0)

        # AGV CAPEX line
        add_rect(s11, cx + 0.16, cy + 2.28, 3.59, 0.30, fill_hex=HEX_AMB_BG, border_hex=HEX_AMB_BD, border_pt=0.6, rounded=True, radius=0.12)
        add_textbox(s11, cx + 0.24, cy + 2.31, 3.43, 0.24, f"CAPEX AGV tham khảo:  {capex}  ($8.857/xe)",
                    size_pt=8.0, color_hex="#92400E", bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0)

        add_rich_bullets(s11, cx + 0.16, cy + 2.68, 3.59, 1.38, bullets, size_pt=8.2, space_after_pt=3.6, bullet_hex=accent, line_spacing=1.14)

        vbg = HEX_BLUE_BG if is_rec else "#F1F5F9"
        add_rect(s11, cx + 0.14, cy + ch - 0.58, 3.63, 0.46, fill_hex=vbg, border_hex=None, rounded=True, radius=0.10)
        add_textbox(s11, cx + 0.22, cy + ch - 0.54, 3.47, 0.38, verdict,
                    size_pt=7.7, color_hex=HEX_NAVY if is_rec else HEX_MUTED, bold=is_rec, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0)

    # Bottom caveat strip
    add_rect(s11, 0.55, 6.32, 12.23, 0.56, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.85, rounded=True, radius=0.10)
    add_textbox(
        s11, 0.74, 6.38, 11.85, 0.44,
        "Lưu ý:  • Đối chiếu cấu hình nháp cũ (3 ACR · 5 CTU · 10 AGV · 1 AMM = 19 xe) chạy trên 4 line sẽ sụp đổ (>97.600 sự kiện thiếu hàng/5 ca).   "
        "• Độ bận mọi đội ở cả 3 gói đều ≤ 77% (dưới trần an toàn 80%–85%).   • Chưa tính đơn giá ACR, CTU, AMM do file chưa có báo giá 3 loại này.",
        size_pt=8.0, color_hex=HEX_MUTED, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.22, margin_lr=0.0,
    )

    set_notes(s11, """
Trình bày 3 phương án rõ ràng để Sếp chọn mức khẩu vị rủi ro:
- Gói A (47 xe): trần dưới để đối chiếu với đề bài Excel thuần (chưa cộng nhập kho ACR, CTU không lỗi).
- Gói B (53 xe — Đề xuất): thực tế nhất nếu nhập kho song song ~300 th/ca và độ sẵn sàng CTU đạt 95%. Độ bận cả 4 đội đều nằm ở vùng an toàn 73%–77% (riêng AMM 22,9% do giữ 1 xe dự phòng N+1).
- Gói C (61 xe): kịch bản phòng thủ tối đa khi nhập kho = xuất kho 1:1 (516 th/ca dồn 2 sóng cao điểm), CTU A = 90%, thời gian nâng X–Y–Z 45 s và AMM chừa 1 ô trống đổi hộp.
- Lưu ý: nếu bổ sung được đơn giá ACR/CTU/AMM, có thể ghép ngay bảng CAPEX tổng & thời gian hoàn vốn ROI (tương tự slide AGV 11/11 tính hoàn vốn AGV 1,1 năm).
""")

    # ======================================================================
    # SLIDE 12 — 5 QUYẾT ĐỊNH XIN CHỐT & DEMO (DARK NAVY CLOSING)
    # ======================================================================
    s12 = prs.slides.add_slide(blank)
    set_slide_bg(s12, HEX_NAVY)
    add_rect(s12, 0, 0, 0.22, SLIDE_H, fill_hex=HEX_AGV, border_hex=None)

    add_textbox(s12, 0.72, 0.48, 7.2, 0.28, "BƯỚC TIẾP THEO & PHÊ DUYỆT",
                size_pt=9.5, color_hex="#FBBF24", bold=True, margin_lr=0.0)
    add_textbox(s12, 0.72, 0.78, 11.8, 0.50,
                "5 đầu mục xin Sếp & PTHTCT chốt để khóa phương án đầu tư cuối cùng",
                size_pt=21.5, color_hex=HEX_WHITE, bold=True, margin_lr=0.0)
    add_rect(s12, 0.72, 1.38, 12.0, 0.018, fill_hex=HEX_BORDER_DARK, border_hex=None)

    decisions = [
        ("1", "Chốt sản lượng nhập kho Oricon (Inbound/ca) & khung giờ nhập",
         "Xác nhận nhập song song (300 / 516 th/ca) hay lệch ca — quyết định trực tiếp từ 9 đến 18 ACR."),
        ("2", "Chốt mục tiêu độ sẵn sàng CTU (90% / 95%) & kế hoạch sửa lỗi",
         "Cải thiện lỗi QR và slider arm từ mức chạy thử 27,3% (3/11 OK) lên ≥ 90%–95% trước khi nhân rộng."),
        ("3", "Xác nhận băng tải M=97 / N=97 s & vị trí bãi đỗ AGV",
         "Kiểm tra khả năng đặt bãi AGV gần cửa hơn (vị trí A, −80 m/vòng) để tiết kiệm ~2 xe AGV."),
        ("4", "Đo bấm giờ thực địa các tham số chưa có số đo",
         "Thời gian nâng X–Y–Z của AGV (20/30/45 s), cách cắt biên 300 s, và đo lại 25/80 trạm đang nội suy."),
        ("5", "Duyệt nguyên tắc tăng buffer cục bộ cho 4 mã vỏ lớn",
         "Cho phép đặt 4–8 thùng (hoặc giá đệm phụ) tại CONV STD6, STD18, STD11 và DLP STD15 + bổ sung đơn giá ACR/CTU/AMM."),
    ]
    for i, (num, dhead, dsub) in enumerate(decisions):
        dy = 1.66 + i * 1.00
        add_rect(s12, 0.72, dy, 7.15, 0.86, fill_hex=HEX_NAVY_MID, border_hex=HEX_BORDER_DARK, border_pt=1.0, rounded=True, radius=0.07)
        circ = s12.shapes.add_shape(MSO_SHAPE.OVAL, Inches(0.92), Inches(dy + 0.21), Inches(0.44), Inches(0.44))
        circ.fill.solid()
        circ.fill.fore_color.rgb = rgb(HEX_AGV if i < 2 else HEX_CTU)
        circ.line.fill.background()
        circ.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        cp = circ.text_frame.paragraphs[0]
        cp.alignment = PP_ALIGN.CENTER
        cr = cp.add_run()
        cr.text = num
        cr.font.name = FONT_NAME
        cr.font.size = Pt(12.0)
        cr.font.bold = True
        cr.font.color.rgb = rgb(HEX_WHITE)

        add_textbox(s12, 1.52, dy + 0.11, 6.16, 0.30, dhead, size_pt=10.3, color_hex=HEX_WHITE, bold=True, margin_lr=0.0)
        add_textbox(s12, 1.52, dy + 0.42, 6.16, 0.36, dsub, size_pt=8.4, color_hex=HEX_LIGHT_TXT, line_spacing=1.16, margin_lr=0.0)

    # Right demo box with preview_env_sheet.png
    add_rect(s12, 8.18, 1.66, 4.54, 3.08, fill_hex=HEX_WHITE, border_hex=HEX_BORDER_DARK, border_pt=1.4, rounded=True, radius=0.03)
    add_picture_fit(s12, PREVIEW_ENV, 8.26, 1.74, 4.38, 2.62)
    add_textbox(s12, 8.26, 4.40, 4.38, 0.26, "Cụm thiết bị xưởng 3D 1:1 (Bàn 3 tầng · STD · AMS Rack · Kệ HAN-C 7m)",
                size_pt=7.4, color_hex=HEX_MUTED, align=PP_ALIGN.CENTER, margin_lr=0.0)

    add_rect(s12, 8.18, 4.94, 4.54, 1.60, fill_hex="#0B192E", border_hex=HEX_AMM, border_pt=1.2, rounded=True, radius=0.05)
    add_textbox(s12, 8.40, 5.06, 4.10, 0.28, "MỞ DEMO & PHỤ LỤC TRỰC TIẾP (OFFLINE)",
                size_pt=8.7, color_hex="#5EEAD4", bold=True, margin_lr=0.0)
    add_textbox(
        s12, 8.40, 5.38, 4.10, 1.05,
        "• mo-phong-des/replay_des_4lines.html\n   Xem mô phỏng 3D/2D, biểu đồ Gantt & bảng độ nhạy\n• phan-tich/cleaned_bom_4lines.xlsx\n   Phụ lục 488 mã BOM sạch & nhật ký Audit_Log\n• phan-tich/ban-do-lien-ket-v2.html (hồ sơ kiểm toán)",
        size_pt=8.0, color_hex=HEX_LIGHT_TXT, line_spacing=1.26, margin_lr=0.0,
    )

    add_textbox(s12, 0.72, 6.86, 10.2, 0.30,
                "Cảm ơn Sếp đã lắng nghe — Sẵn sàng thảo luận & chạy trực tiếp kịch bản trên mô phỏng 2D/3D.",
                size_pt=9.6, color_hex="#93C5FD", italic=True, margin_lr=0.0)
    add_textbox(s12, 11.4, 6.86, 1.32, 0.30, f"{TOTAL_SLIDES:02d} / {TOTAL_SLIDES:02d}",
                size_pt=8.8, color_hex=HEX_WHITE, bold=True, align=PP_ALIGN.RIGHT, margin_lr=0.0)

    set_notes(s12, """
Kết thúc bài trình bày và dẫn sang phiên Hỏi–Đáp / Demo:
- Chốt lại 5 đầu việc cần xác nhận ngắn với bộ phận PTHTCT/Kho — ngay khi có 5 con số này, chỉ mất vài phút để chạy lại mo-phong-des/des_engine.py và khóa bảng số xe + CAPEX cuối cùng.
- Chuyển cửa sổ sang mo-phong-des/replay_des_4lines.html để Sếp xem trực quan 4 line vận hành ở chế độ 3D Workshop / 2D Top-Down và biểu đồ Gantt trạng thái xe.
""")

    prs.save(str(OUT_PPTX))
    print(f"Saved PPTX: {OUT_PPTX} ({OUT_PPTX.stat().st_size:,} bytes, {len(prs.slides)} slides)")
    return OUT_PPTX


if __name__ == "__main__":
    build_deck()
