"""
Generate a concise 10-slide 16:9 PowerPoint deck for reporting the 4-line AMS
transport equipment estimate (ACR, CTU, AGV, AMM) to management.

Inputs (READ-ONLY):
  - assets-3d/preview_sheet.png
  - assets-3d/preview_env_sheet.png

Output:
  - phan-tich/TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx

Numbers match mo-phong-des/des_report.json and phan-tich/cleaned_bom_4lines.xlsx.
Charts render at 300 DPI matching exact slide frame dimensions.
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
from PIL import Image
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

CHART_DIR = Path(os.environ.get("PPT_CHART_DIR", Path(tempfile.gettempdir()) / "ams_ppt_charts_clean"))
CHART_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Color Palette (Clean Industrial Light + Navy Cover/Closing)
# ---------------------------------------------------------------------------
HEX_NAVY = "#0F223D"
HEX_NAVY_MID = "#1A355B"
HEX_BG = "#F6F8FB"
HEX_WHITE = "#FFFFFF"
HEX_BORDER = "#D8E0EA"
HEX_BORDER_DARK = "#2B4973"
HEX_INK = "#142030"
HEX_MUTED = "#4E5D73"
HEX_LIGHT_TXT = "#CBD5E1"
HEX_ROW_ALT = "#F8FAFC"

HEX_ACR = "#334155"
HEX_CTU = "#1D5B9B"
HEX_AGV = "#D97706"
HEX_AMM = "#0D9488"
HEX_RED = "#C81E2B"
HEX_RED_BG = "#FEF2F2"
HEX_RED_BD = "#FECACA"
HEX_BLUE_BG = "#EFF6FF"
HEX_BLUE_BD = "#BFDBFE"
HEX_AMB_BG = "#FFFBEB"
HEX_AMB_BD = "#FDE68A"
HEX_TEAL_BG = "#F0FDFA"
HEX_TEAL_BD = "#99F6E4"

FONT_NAME = "Segoe UI"
SLIDE_W = 13.333
SLIDE_H = 7.5
TOTAL_SLIDES = 10

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Segoe UI", "Yu Gothic", "Meiryo", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "figure.facecolor": HEX_WHITE,
    "axes.facecolor": HEX_WHITE,
    "savefig.dpi": 300,
})


def rgb(hex_str: str) -> RGBColor:
    h = hex_str.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def vn_num(val: float, dec: int = 1) -> str:
    return f"{val + (1e-9 if val >= 0 else -1e-9):.{dec}f}".replace(".", ",")


# ---------------------------------------------------------------------------
# High-DPI Chart & Diagram Builders
# ---------------------------------------------------------------------------
def make_layout_diagram(path: Path, w_in: float, h_in: float) -> Path:
    """Slide 3: Schematic of warehouse zones, 1 shared shutter door, and 4 U-lines."""
    fig, ax = plt.subplots(figsize=(w_in, h_in))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 58)
    ax.axis("off")
    fig.patch.set_facecolor(HEX_WHITE)

    ax.add_patch(FancyBboxPatch((1.5, 4.2), 29.5, 50.6, boxstyle="round,pad=0.5,rounding_size=1.4",
                                facecolor="#EEF2F7", edgecolor="#94A3B8", linewidth=1.2))
    ax.text(16.25, 52.6, "KHO AMS VÀ BÃI ĐỖ", ha="center", va="center",
            fontsize=8.6, fontweight="bold", color=HEX_NAVY)

    ax.add_patch(FancyBboxPatch((34.8, 4.2), 63.6, 50.6, boxstyle="round,pad=0.5,rounding_size=1.4",
                                facecolor="#F8FAFC", edgecolor="#94A3B8", linewidth=1.2))
    ax.text(66.6, 52.6, "XƯỞNG LẮP RÁP: 4 LINE CHỮ U ĐỘC LẬP (80 GIÁ STD)", ha="center", va="center",
            fontsize=8.4, fontweight="bold", color=HEX_NAVY)

    wh_boxes = [
        (3.5, 42.0, 25.0, 7.2, HEX_AMB_BG, HEX_AGV, "Bãi AGV 3 tầng", "Soạn hàng 100 s/th, gom 1 đến 3"),
        (3.5, 32.1, 12.2, 8.0, "#E2E8F0", HEX_ACR, "AMS Block 3", "Kệ 5 tầng, xe ACR"),
        (17.0, 32.1, 11.5, 8.0, HEX_TEAL_BG, HEX_AMM, "Kệ HAN-C 7 m", "36 thùng, xe AMM"),
        (3.5, 16.5, 12.2, 8.4, "#E2E8F0", HEX_ACR, "AMS Block 2", "Kệ 5 tầng, xe ACR"),
        (17.0, 23.0, 11.5, 4.9, HEX_BLUE_BG, HEX_CTU, "Băng tải xuất", "97 s + 97 s"),
        (17.0, 14.0, 11.5, 5.2, "#F1F5F9", "#64748B", "Khu trả vỏ", "Thu vỏ Oricon rỗng"),
        (3.5, 6.4, 25.0, 5.6, HEX_BLUE_BG, HEX_CTU, "Bãi đỗ và sạc CTU", "Sạc 20 s (Excel) / 30 s (thực tế)"),
    ]
    for x, y, w, h, fc, ec, t1, t2 in wh_boxes:
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.25,rounding_size=0.9",
                                    facecolor=fc, edgecolor=ec, linewidth=1.15))
        ax.text(x + w / 2, y + h * 0.63, t1, ha="center", va="center", fontsize=7.0, fontweight="bold", color=HEX_INK)
        ax.text(x + w / 2, y + h * 0.28, t2, ha="center", va="center", fontsize=5.8, color=HEX_MUTED)

    ax.plot([32.9, 32.9], [31.9, 54.8], color=HEX_NAVY, linewidth=3.2)
    ax.plot([32.9, 32.9], [4.2, 22.3], color=HEX_NAVY, linewidth=3.2)
    ax.add_patch(FancyBboxPatch((30.5, 22.9), 4.8, 8.4, boxstyle="round,pad=0.15,rounding_size=0.5",
                                facecolor=HEX_RED_BG, edgecolor=HEX_RED, linewidth=1.7))
    ax.text(32.9, 27.1, "1 CỬA\nCHUNG", ha="center", va="center", fontsize=6.3, fontweight="bold", color=HEX_RED)

    lines = [
        (41.5, 34.0, "FUSER", "127 mã, 196,77 th/ca", "CTU 104,4 | AGV 85,5 | AMM 6,9", HEX_CTU),
        (71.5, 34.0, "CONVEYING ASSY", "139 mã, 353,23 th/ca", "CTU 217,3 | AGV 128,7 | AMM 7,2", HEX_RED),
        (41.5, 9.6, "DLP", "125 mã, 418,36 th/ca", "AGV 261,2 | CTU 140,2 | AMM 16,9", HEX_RED),
        (71.5, 9.6, "IMAGE", "97 mã, 126,71 th/ca", "AGV 68,4 | CTU 54,3 | AMM 4,0", HEX_CTU),
    ]
    lw, lh = 23.0, 11.4
    for lx, ly, name, sub1, sub2, accent in lines:
        ax.add_patch(FancyBboxPatch((lx, ly), lw, lh, boxstyle="round,pad=0.22,rounding_size=1.0",
                                    facecolor=HEX_WHITE, edgecolor=accent, linewidth=1.6))
        ax.add_patch(FancyBboxPatch((lx, ly + lh - 3.1), lw, 3.1, boxstyle="round,pad=0.08,rounding_size=0.55",
                                    facecolor=accent, edgecolor=accent, linewidth=0.5))
        ax.text(lx + lw / 2, ly + lh - 1.55, name, ha="center", va="center",
                fontsize=7.6, fontweight="bold", color=HEX_WHITE)
        ax.text(lx + lw / 2, ly + 5.75, sub1, ha="center", va="center",
                fontsize=7.1, fontweight="bold", color=HEX_INK)
        ax.text(lx + lw / 2, ly + 3.30, sub2, ha="center", va="center",
                fontsize=5.6, color=HEX_MUTED)
        ax.text(lx + lw / 2, ly + 1.25, "19,5 x 5,2 m, 20 người, 20 giá STD", ha="center", va="center",
                fontsize=5.4, color="#64748B")
        ax.text(lx + lw / 2, ly + lh + 0.85, "STD20 về STD11 (nhánh trên)", ha="center", va="bottom",
                fontsize=5.2, color="#334155")
        ax.text(lx + lw / 2, ly - 0.85, "STD1 đến STD10 (nhánh dưới)", ha="center", va="top",
                fontsize=5.2, color="#334155")

    def arrow(x1: float, y1: float, x2: float, y2: float, col: str, lw_a: float = 1.8) -> None:
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>,head_length=4.5,head_width=2.8",
                                     color=col, linewidth=lw_a, mutation_scale=1.0))

    arrow(28.7, 25.5, 30.4, 25.5, HEX_CTU, 2.0)
    arrow(35.4, 29.2, 38.6, 29.2, HEX_CTU, 2.0)
    ax.plot([38.6, 38.6], [6.4, 30.9], color=HEX_CTU, linewidth=1.8)
    arrow(38.6, 30.9, 68.5, 30.9, HEX_CTU, 1.7)
    arrow(68.5, 30.9, 71.2, 30.9, HEX_CTU, 1.7)
    arrow(38.6, 6.4, 68.5, 6.4, HEX_CTU, 1.7)
    arrow(68.5, 6.4, 71.2, 6.4, HEX_CTU, 1.7)

    ax.plot([95.9, 95.9], [30.9, 49.4], color=HEX_RED, linewidth=1.45, linestyle="--")
    ax.plot([95.9, 37.1], [49.4, 49.4], color=HEX_RED, linewidth=1.45, linestyle="--")
    ax.plot([37.1, 37.1], [49.4, 25.2], color=HEX_RED, linewidth=1.45, linestyle="--")
    ax.plot([95.9, 95.9], [6.4, 25.2], color=HEX_RED, linewidth=1.45, linestyle="--")
    arrow(95.9, 25.2, 35.5, 25.2, HEX_RED, 1.85)
    ax.text(67.2, 27.7, "Đường về chung qua 1 cửa cuốn (204 lượt/giờ, lúc đông 229 lượt/giờ, cả 2 chiều)",
            ha="center", va="center", fontsize=5.8, fontweight="bold", color=HEX_RED,
            bbox={"boxstyle": "round,pad=0.28", "facecolor": HEX_RED_BG, "edgecolor": HEX_RED_BD, "lw": 0.75})

    p_out = mpatches.Patch(color=HEX_CTU, label="Làn giao thùng đầy (1 chiều)")
    p_ret = mpatches.Patch(color=HEX_RED, label="Làn mang vỏ rỗng về và 2 line nặng tải")
    ax.legend(handles=[p_out, p_ret], loc="lower center", bbox_to_anchor=(0.5, -0.01),
              ncol=2, frameon=False, fontsize=7.0)

    fig.tight_layout(pad=0.25)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_demand_by_line_chart(path: Path, w_in: float, h_in: float) -> Path:
    """Slide 4 left: Stacked horizontal bar chart of boxes per shift by line and fleet."""
    lines = ["IMAGE\n(97 mã)", "FUSER\n(127 mã)", "CONVEYING ASSY\n(139 mã)", "DLP\n(125 mã)"]
    ctu = np.array([54.32, 104.40, 217.32, 140.22])
    agv = np.array([68.41, 85.48, 128.67, 261.22])
    amm = np.array([3.97, 6.88, 7.23, 16.92])
    totals = ctu + agv + amm

    fig, ax = plt.subplots(figsize=(w_in, h_in))
    y = np.arange(len(lines))
    bh = 0.56
    ax.barh(y, ctu, height=bh, color=HEX_CTU, label="CTU (Oricon/Hancon)")
    ax.barh(y, agv, left=ctu, height=bh, color=HEX_AGV, label="AGV (thùng thường)")
    ax.barh(y, amm, left=ctu + agv, height=bh, color=HEX_AMM, label="AMM (Cellcon)")

    for i in range(len(lines)):
        ax.text(ctu[i] / 2, y[i], f"{ctu[i]:.0f}", ha="center", va="center",
                color=HEX_WHITE, fontsize=8.5, fontweight="bold")
        ax.text(ctu[i] + agv[i] / 2, y[i], f"{agv[i]:.0f}", ha="center", va="center",
                color=HEX_WHITE, fontsize=8.5, fontweight="bold")
        pct = totals[i] / totals.sum() * 100
        ax.text(totals[i] + 7, y[i], f"{vn_num(totals[i])} th\n({vn_num(pct)}%)", ha="left", va="center",
                color=HEX_NAVY, fontsize=8.2, fontweight="bold")

    ax.set_yticks(y)
    ax.set_yticklabels(lines, fontsize=8.9, fontweight="bold", color=HEX_INK)
    ax.set_xlim(0, 505)
    ax.set_xlabel("Số thùng cần cấp trong 1 ca (238 máy)", fontsize=8.5, color=HEX_MUTED, labelpad=6)
    ax.set_title("Số thùng cần cấp theo từng dây chuyền", fontsize=10.4, fontweight="bold",
                 color=HEX_NAVY, loc="left", pad=10)
    ax.grid(axis="x", color="#E2E8F0", linestyle="--", linewidth=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#CBD5E1")
    ax.tick_params(axis="x", labelsize=8.2, colors=HEX_MUTED)
    ax.legend(loc="lower right", frameon=True, facecolor=HEX_WHITE, edgecolor=HEX_BORDER, fontsize=7.9)

    fig.tight_layout(pad=0.6)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_fleet_share_donut(path: Path, w_in: float, h_in: float) -> Path:
    """Slide 4 right: Donut chart showing share of boxes by vehicle type."""
    vals = [543.79, 516.27, 35.01]
    colors = [HEX_AGV, HEX_CTU, HEX_AMM]
    labels = ["AGV\n49,7%", "CTU\n47,1%", "AMM\n3,2%"]

    fig, ax = plt.subplots(figsize=(w_in, h_in))
    ax.pie(
        vals,
        labels=labels,
        colors=colors,
        startangle=90,
        counterclock=False,
        radius=0.79,
        labeldistance=1.18,
        wedgeprops={"width": 0.33, "edgecolor": HEX_WHITE, "linewidth": 2.2},
        textprops={"fontsize": 8.4, "fontweight": "bold", "color": HEX_INK},
    )
    ax.text(0, 0.08, "1.095,07", ha="center", va="center", fontsize=12.8, fontweight="bold", color=HEX_NAVY)
    ax.text(0, -0.17, "thùng/ca\n(144,1 th/giờ)", ha="center", va="center", fontsize=7.3, color=HEX_MUTED)
    ax.set_title("Tỷ trọng thùng theo loại xe", fontsize=10.0, fontweight="bold", color=HEX_NAVY, pad=12)
    fig.tight_layout(pad=0.35)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_stockout_race_chart(path: Path, w_in: float, h_in: float) -> Path:
    """Slide 5 left: Existing rack duration vs delivery waiting time for top 4 SKUs."""
    labels = [
        "3V2L712010 (AGV)\nDLP STD15, 20 cái/th",
        "3V2ND29010 (CTU)\nCONV STD11, 5 cái/th",
        "3V2XC29011 (AGV)\nCONV STD18, 3 cái/th",
        "3V2L700140 (CTU)\nCONV STD6, 3 cái/th",
    ]
    rigid_m = np.array([2 * 575, 3 * 575, 2 * 345, 3 * 345]) / 60.0
    wait_clear = np.array([690, 910, 680, 910]) / 60.0
    wait_delay = np.array([990, 1250, 980, 1250]) / 60.0

    fig, ax = plt.subplots(figsize=(w_in, h_in))
    y = np.arange(len(labels))
    h = 0.25
    ax.barh(y + h, rigid_m, height=h, color="#94A3B8", label="Kệ cũ đủ dùng (CTU: 3 thùng, AGV: 2 thùng)")
    ax.barh(y, wait_clear, height=h, color=HEX_CTU, label="Chờ giao hàng khi đường trống")
    ax.barh(y - h, wait_delay, height=h, color=HEX_RED, label="Chờ giao hàng khi kẹt thêm 1 lượt")

    for i in range(len(labels)):
        ax.text(rigid_m[i] + 0.4, y[i] + h, f"{vn_num(rigid_m[i])} ph", va="center", fontsize=7.4, color="#475569", fontweight="bold")
        ax.text(wait_clear[i] + 0.4, y[i], f"{vn_num(wait_clear[i])} ph", va="center", fontsize=7.4, color=HEX_CTU, fontweight="bold")
        ax.text(wait_delay[i] + 0.4, y[i] - h, f"{vn_num(wait_delay[i])} ph", va="center", fontsize=7.4, color=HEX_RED, fontweight="bold")

    for fail_idx in (2, 3):
        ax.axhspan(fail_idx - 0.43, fail_idx + 0.43, color=HEX_RED_BG, zorder=0)
        ax.text(31.8, fail_idx, "HẾT\nHÀNG", ha="right", va="center", fontsize=6.9,
                fontweight="bold", color=HEX_RED,
                bbox={"boxstyle": "round,pad=0.25", "facecolor": HEX_WHITE, "edgecolor": HEX_RED, "lw": 0.9})

    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=8.3, fontweight="bold", color=HEX_INK)
    ax.set_xlim(0, 32.8)
    ax.set_ylim(-1.02, 3.48)
    ax.set_xlabel("Thời gian (phút)", fontsize=8.5, color=HEX_MUTED, labelpad=5)
    ax.set_title("Sức chứa kệ cũ so với thời gian chờ giao hàng",
                 fontsize=10.2, fontweight="bold", color=HEX_NAVY, loc="left", pad=10)
    ax.grid(axis="x", color="#E2E8F0", linestyle="--", linewidth=0.75)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#CBD5E1")
    ax.legend(loc="lower center", ncol=2, frameon=True, facecolor=HEX_WHITE, edgecolor=HEX_BORDER, fontsize=7.0)

    fig.tight_layout(pad=0.55)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_cycle_timeline_diagram(path: Path, w_in: float, h_in: float) -> Path:
    """Slide 6: Proportional timelines for ACR/CTU, AGV, and AMM trips."""
    fig, ax = plt.subplots(figsize=(w_in, h_in))
    ax.set_xlim(0, 1420)
    ax.set_ylim(0, 10.6)
    ax.axis("off")

    def draw_seg(x: float, y: float, w: float, h: float, col: str, text: str, tcol: str = HEX_WHITE, fs: float = 6.7) -> None:
        gap = 2.5
        ax.add_patch(mpatches.Rectangle((x + gap / 2, y), max(2.0, w - gap), h,
                                        facecolor=col, edgecolor=HEX_WHITE, linewidth=0.8, zorder=2))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", color=tcol, fontsize=fs, fontweight="bold", zorder=3)

    # Lane 1: ACR, conveyor, and CTU
    y1 = 7.62
    ax.text(0, y1 + 1.44, "1. Thùng Oricon: ACR, băng tải và CTU (đơn vị: giây)",
            fontsize=8.9, fontweight="bold", color=HEX_NAVY)
    segs1 = [
        (0, 340, HEX_ACR, "ACR lấy kệ\n340 s"),
        (340, 97, "#64748B", "B.tải 1\n97 s"),
        (437, 97, "#475569", "B.tải 2\n97 s"),
        (534, 42, "#0E7490", "Lấy\n13 s"),
        (576, 322, HEX_CTU, "CTU chạy đi\nTB 354 s"),
        (898, 42, "#0E7490", "Đổi\n13 s"),
        (940, 376, "#3B82F6", "CTU mang vỏ về\nTB 400 s"),
        (1316, 80, "#10B981", "Sạc\n20 s*"),
    ]
    for x, w, c, txt in segs1:
        draw_seg(x, y1, w, 1.15, c, txt, fs=5.7 if w < 90 else 6.7)

    ax.annotate("", xy=(0, y1 - 0.25), xytext=(940, y1 - 0.25),
                arrowprops={"arrowstyle": "<->", "color": HEX_RED, "lw": 1.45})
    ax.text(470, y1 - 0.56, "Thời gian chờ hàng về: khoảng 910 đến 940 s (dùng tính số thùng để tại line)",
            ha="center", va="center", fontsize=6.7, fontweight="bold", color=HEX_RED)
    ax.annotate("", xy=(0, y1 - 0.94), xytext=(340, y1 - 0.94),
                arrowprops={"arrowstyle": "<->", "color": HEX_ACR, "lw": 1.25})
    ax.text(170, y1 - 1.22, "1 vòng ACR = 340 s", ha="center", va="center", fontsize=6.4, fontweight="bold", color=HEX_ACR)
    ax.annotate("", xy=(534, y1 - 0.94), xytext=(1396, y1 - 0.94),
                arrowprops={"arrowstyle": "<->", "color": HEX_CTU, "lw": 1.25})
    ax.text(965, y1 - 1.22, "1 vòng CTU: khoảng 800 s (dùng tính số xe CTU; cài đặt thực tế sạc 30 s)",
            ha="center", va="center", fontsize=6.4, fontweight="bold", color=HEX_CTU)

    # Lane 2: AGV
    y2 = 4.02
    ax.text(0, y2 + 1.44, "2. Thùng ngoài Oricon: AGV chờ gom tối đa 3 thùng trong 300 s (ví dụ chỉ có 2 lệnh A và B)",
            fontsize=8.9, fontweight="bold", color=HEX_NAVY)
    segs2 = [
        (0, 100, HEX_AGV, "Soạn A\n100 s"),
        (100, 50, "#FDE68A", "Chờ\n50 s"),
        (150, 100, HEX_AGV, "Soạn B\n100 s"),
        (250, 50, "#FDE68A", "Chờ\n50 s"),
        (300, 390, "#EA580C", "Xuất phát lúc 300 s, chạy ra line\nTB 380 đến 400 s"),
        (690, 145, "#9A3412", "Giao STD và\nthu vỏ*"),
        (835, 425, "#FB923C", "Chạy về bãi và hạ vỏ rỗng\nTB 410 đến 445 s"),
    ]
    for x, w, c, txt in segs2:
        tc = HEX_INK if c == "#FDE68A" else HEX_WHITE
        draw_seg(x, y2, w, 1.15, c, txt, tcol=tc, fs=5.9 if w <= 100 else 6.6)

    ax.annotate("", xy=(0, y2 - 0.28), xytext=(300, y2 - 0.28),
                arrowprops={"arrowstyle": "<->", "color": HEX_AGV, "lw": 1.35})
    ax.text(150, y2 - 0.58, "Chờ gom 300 s", ha="center", va="center", fontsize=6.5, fontweight="bold", color=HEX_AGV)
    ax.text(320, y2 - 0.58, "*Thực tế PTHTCT: chỉ gom thùng khác công đoạn, nâng hạ 30 s/lần, sang gầm bàn thu vỏ rỗng.",
            ha="left", va="center", fontsize=6.3, color=HEX_MUTED)

    # Lane 3: AMM
    y3 = 0.78
    ax.text(0, y3 + 1.44, "3. Hộp nhỏ Cellcon: AMM lấy hàng từ kệ HAN-C (35,01 hộp/ca)",
            fontsize=8.9, fontweight="bold", color=HEX_NAVY)
    segs3 = [
        (0, 295, "#CCFBF1", "Hết 1 hộp sẽ gửi lệnh gọi\nChờ gom tối đa 6 hộp"),
        (295, 215, HEX_AMM, "Đủ 6 hộp hoặc sắp hết\nLấy tại kệ HAN-C"),
        (510, 340, "#0F766E", "Chạy ra line\n(khay trên, 1 HAN-CON)"),
        (850, 265, "#115E59", "Mở nắp 60 s, lấy vỏ\n60 s, đặt đầy 60 s*"),
        (1115, 281, "#14B8A6", "Về kệ HAN-C\nPhân loại vỏ nhựa/sắt"),
    ]
    for x, w, c, txt in segs3:
        tc = HEX_INK if c == "#CCFBF1" else HEX_WHITE
        draw_seg(x, y3, w, 1.15, c, txt, tcol=tc, fs=6.4)
    ax.text(0, y3 - 0.38, "*Mức 60 s mỗi bước là ước tính từ KDC. Ngay cả ở mức này, 1 xe AMM vẫn chỉ bận 45,8%.",
            ha="left", va="center", fontsize=6.3, color=HEX_MUTED)

    fig.tight_layout(pad=0.35)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_floor_vs_des_chart(path: Path, w_in: float, h_in: float) -> Path:
    """Slide 7 left: Hand-calculation floor vs simulated outbound vs recommended plan."""
    fleets = ["ACR\n(kho AMS)", "CTU\n(1 đổi 1)", "AGV\n(gom tối đa 3)", "AMM\n(gom tối đa 6)"]
    floor_100 = np.array([6.4, 15.1, 9.1, 0.2])
    sim_out = np.array([9.0, 19.0, 15.0, 1.0])
    sim_rec = np.array([14.0, 21.0, 16.0, 2.0])

    fig, ax = plt.subplots(figsize=(w_in, h_in))
    x = np.arange(len(fleets))
    w = 0.25
    b1 = ax.bar(x - w, floor_100, width=w, color="#94A3B8", label="Nhẩm tay chạy kín 100% (chưa tính chờ)")
    b2 = ax.bar(x, sim_out, width=w, color=HEX_CTU, label="Mô phỏng chỉ xuất hàng (bận tối đa 81%)")
    b3 = ax.bar(x + w, sim_rec, width=w, color=HEX_NAVY, label="Gói B đề xuất (thêm nhập kho, CTU 95%)")

    for bars, col, dec in ((b1, "#475569", 1), (b2, HEX_CTU, 0), (b3, HEX_NAVY, 0)):
        for bar in bars:
            hv = bar.get_height()
            lbl_v = vn_num(hv, 1) if dec == 1 else f"{hv:.0f}"
            ax.text(bar.get_x() + bar.get_width() / 2, hv + 0.45, lbl_v,
                    ha="center", va="bottom", fontsize=7.9, fontweight="bold", color=col)

    ax.set_xticks(x)
    ax.set_xticklabels(fleets, fontsize=8.8, fontweight="bold", color=HEX_INK)
    ax.set_ylim(0, 25.8)
    ax.set_ylabel("Số lượng (xe)", fontsize=8.5, color=HEX_MUTED)
    ax.set_title("So sánh mức nhẩm tay và kết quả mô phỏng (4 line)", fontsize=10.2,
                 fontweight="bold", color=HEX_NAVY, loc="left", pad=10)
    ax.grid(axis="y", color="#E2E8F0", linestyle="--", linewidth=0.75)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#CBD5E1")
    ax.legend(loc="upper right", frameon=True, facecolor=HEX_WHITE, edgecolor=HEX_BORDER, fontsize=7.2)

    fig.tight_layout(pad=0.55)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_sensitivity_dual_chart(path: Path, w_in: float, h_in: float) -> Path:
    """Slide 8 right: ACR count by receiving volume and AGV count by batching rule."""
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(w_in, h_in), gridspec_kw={"height_ratios": [1, 1.18]})

    inb_lbl = ["0 th/ca\n(lệch ca)", "150 th/ca\n(rải đều)", "300 th/ca\n(rải đều)", "516 th/ca\n(rải đều)", "516 th/ca\n(2 đợt)"]
    acr_req = [9, 11, 14, 17, 18]
    acr_u = ["72,5%", "78,5%", "76,9%", "81,4%", "75,4%"]
    cols1 = ["#64748B", "#475569", HEX_CTU, HEX_NAVY, HEX_RED]
    bars1 = ax1.bar(inb_lbl, acr_req, width=0.55, color=cols1)
    for b, ut in zip(bars1, acr_u):
        hv = b.get_height()
        ax1.text(b.get_x() + b.get_width() / 2, hv + 0.45, f"{hv} xe\n({ut})",
                 ha="center", va="bottom", fontsize=6.7, fontweight="bold", color=HEX_INK)
    ax1.set_ylim(0, 23.4)
    ax1.set_title("1. Số ACR theo lượng thùng nhập kho mỗi ca", fontsize=8.8,
                  fontweight="bold", color=HEX_NAVY, loc="left", pad=6)
    ax1.tick_params(axis="x", labelsize=7.0, colors=HEX_INK)
    ax1.tick_params(axis="y", labelsize=7.0, colors=HEX_MUTED)
    ax1.grid(axis="y", color="#E2E8F0", linestyle="--", linewidth=0.7)
    ax1.set_axisbelow(True)
    for sp in ("top", "right"):
        ax1.spines[sp].set_visible(False)

    agv_lbl = ["Bãi gần hơn\n(-80 m/vòng)", "Gom tự do\n(cách cũ)", "Thêm điểm\nthu vỏ gầm", "Chỉ gom khác\ncông đoạn", "Nâng hạ\n45 s/lần", "Chạy lẻ\n1 th/chuyến"]
    agv_cnt = [16, 14, 16, 18, 20, 28]
    agv_b = ["2,10", "2,67", "2,62", "2,10", "2,10", "1,00"]
    cols2 = [HEX_AMM, "#94A3B8", "#F59E0B", HEX_AGV, "#B45309", HEX_RED]
    bars2 = ax2.bar(agv_lbl, agv_cnt, width=0.55, color=cols2)
    for b, ab in zip(bars2, agv_b):
        hv = b.get_height()
        ax2.text(b.get_x() + b.get_width() / 2, hv + 0.6, f"{hv} xe\n({ab} th/ch)",
                 ha="center", va="bottom", fontsize=6.1, fontweight="bold", color=HEX_INK)
    ax2.set_ylim(0, 35.8)
    ax2.set_title("2. Số AGV khi chạy 62% đến 66% ca (kèm số thùng/chuyến)", fontsize=8.6,
                  fontweight="bold", color=HEX_NAVY, loc="left", pad=6)
    ax2.tick_params(axis="x", labelsize=6.7, colors=HEX_INK)
    ax2.tick_params(axis="y", labelsize=7.0, colors=HEX_MUTED)
    ax2.grid(axis="y", color="#E2E8F0", linestyle="--", linewidth=0.7)
    ax2.set_axisbelow(True)
    for sp in ("top", "right"):
        ax2.spines[sp].set_visible(False)

    fig.tight_layout(pad=0.65, h_pad=1.25)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# PowerPoint Helper Primitives
# ---------------------------------------------------------------------------
def set_slide_bg(slide, hex_color: str) -> None:
    fill = slide.background.fill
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
    line_spacing: float = 1.18,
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


def add_paragraphs(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    lines: list[str],
    size_pt: float = 10.2,
    space_after_pt: float = 7.5,
    color_hex: str = HEX_INK,
    line_spacing: float = 1.24,
):
    """Add plain, clean paragraphs without decorative icons or repetitive bold tags."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    for idx, line in enumerate(lines):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.line_spacing = line_spacing
        p.space_after = Pt(space_after_pt)
        run = p.add_run()
        run.text = line
        run.font.name = FONT_NAME
        run.font.size = Pt(size_pt)
        run.font.color.rgb = rgb(color_hex)
        set_ea_font(run)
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
        set_ea_font(r)

    for ri, rvals in enumerate(rows):
        bg_hex = (row_highlights or {}).get(ri, HEX_ROW_ALT if ri % 2 == 1 else HEX_WHITE)
        for ci, val in enumerate(rvals):
            cell = tbl.cell(ri + 1, ci)
            cell.fill.solid()
            cell.fill.fore_color.rgb = rgb(bg_hex)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.08)
            cell.margin_right = Inches(0.08)
            cell.margin_top = Inches(0.05)
            cell.margin_bottom = Inches(0.05)
            set_cell_border(cell, HEX_BORDER, 5080)
            p = cell.text_frame.paragraphs[0]
            p.alignment = aligns[ci]
            p.line_spacing = 1.15
            r = p.add_run()
            r.text = val
            r.font.name = FONT_NAME
            r.font.size = Pt(font_pt)
            r.font.bold = (ci in bcols) or (row_highlights is not None and ri in row_highlights and ci == 0)
            r.font.color.rgb = rgb(HEX_INK)
            set_ea_font(r)
    return tbl_shape


def add_chrome(
    slide,
    slide_num: int,
    section: str,
    title: str,
    subtitle: str = "",
    accent_hex: str = HEX_CTU,
) -> float:
    """Clean light header and minimal footer; returns bottom y of the header divider."""
    set_slide_bg(slide, HEX_BG)
    add_rect(slide, 0, 0, SLIDE_W, 0.07, fill_hex=HEX_NAVY, border_hex=None)
    add_rect(slide, 0, 0, 2.2, 0.07, fill_hex=accent_hex, border_hex=None)

    add_textbox(
        slide, 0.60, 0.24, 6.0, 0.24,
        section, size_pt=9.0, color_hex=accent_hex, bold=True, margin_lr=0.0, margin_tb=0.0,
    )
    add_textbox(
        slide, 0.60, 0.50, 12.13, 0.48,
        title, size_pt=21.0, color_hex=HEX_NAVY, bold=True, margin_lr=0.0, margin_tb=0.0,
    )
    if subtitle:
        add_textbox(
            slide, 0.60, 0.98, 12.13, 0.26,
            subtitle, size_pt=10.0, color_hex=HEX_MUTED, margin_lr=0.0, margin_tb=0.0,
        )
        rule_y = 1.30
    else:
        rule_y = 1.08
    add_rect(slide, 0.60, rule_y, 12.13, 0.015, fill_hex=HEX_BORDER, border_hex=None)

    add_rect(slide, 0.60, 7.04, 12.13, 0.012, fill_hex=HEX_BORDER, border_hex=None)
    add_textbox(
        slide, 0.60, 7.09, 10.2, 0.26,
        "KDTVN  |  Tính số xe cấp linh kiện 4 line AMS  |  Tháng 12/2026",
        size_pt=8.2, color_hex="#64748B", margin_lr=0.0, margin_tb=0.0,
    )
    add_textbox(
        slide, 11.4, 7.09, 1.33, 0.26,
        f"{slide_num} / {TOTAL_SLIDES}",
        size_pt=8.6, color_hex=HEX_NAVY, bold=True, align=PP_ALIGN.RIGHT, margin_lr=0.0, margin_tb=0.0,
    )
    return rule_y


def set_notes(slide, text: str) -> None:
    slide.notes_slide.notes_text_frame.text = text.strip()


def add_picture_fit(slide, img_path: Path, x: float, y: float, w: float, h: float) -> None:
    with Image.open(img_path) as im:
        iw, ih = im.size
    ratio = iw / ih
    if ratio > w / h:
        fw = w
        fh = w / ratio
    else:
        fh = h
        fw = h * ratio
    fx = x + (w - fw) / 2.0
    fy = y + (h - fh) / 2.0
    slide.shapes.add_picture(str(img_path), Inches(fx), Inches(fy), width=Inches(fw), height=Inches(fh))


# ---------------------------------------------------------------------------
# Build 10-Slide Presentation
# ---------------------------------------------------------------------------
def build_deck() -> Path:
    img_layout = make_layout_diagram(CHART_DIR / "s03_layout.png", 7.80, 5.10)
    img_by_line = make_demand_by_line_chart(CHART_DIR / "s04_by_line.png", 6.90, 4.25)
    img_donut = make_fleet_share_donut(CHART_DIR / "s04_donut.png", 4.60, 2.72)
    img_race = make_stockout_race_chart(CHART_DIR / "s05_race.png", 7.00, 4.85)
    img_cycle = make_cycle_timeline_diagram(CHART_DIR / "s06_cycle.png", 11.80, 3.92)
    img_floor = make_floor_vs_des_chart(CHART_DIR / "s07_floor.png", 6.80, 4.42)
    img_sens = make_sensitivity_dual_chart(CHART_DIR / "s08_sens.png", 5.45, 5.30)

    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W)
    prs.slide_height = Inches(SLIDE_H)
    blank = prs.slide_layouts[6]

    # ======================================================================
    # SLIDE 1: COVER
    # ======================================================================
    s1 = prs.slides.add_slide(blank)
    set_slide_bg(s1, HEX_NAVY)
    add_rect(s1, 0, 0, 0.20, SLIDE_H, fill_hex=HEX_RED, border_hex=None)
    add_rect(s1, 6.95, 0, 6.383, SLIDE_H, fill_hex=HEX_NAVY_MID, border_hex=None)

    add_textbox(
        s1, 0.80, 1.25, 5.6, 0.30,
        "BÁO CÁO PHÒNG PHÁT TRIỂN HỆ THỐNG CHẾ TẠO",
        size_pt=9.5, color_hex="#FBBF24", bold=True, margin_lr=0.0,
    )
    add_textbox(
        s1, 0.80, 1.72, 5.75, 2.00,
        "Tính số xe cấp linh kiện\ncho 4 line AMS",
        size_pt=34.0, color_hex=HEX_WHITE, bold=True, line_spacing=1.14, margin_lr=0.0,
    )
    add_rect(s1, 0.80, 3.55, 1.25, 0.06, fill_hex=HEX_AGV, border_hex=None)
    add_textbox(
        s1, 0.80, 3.90, 5.55, 1.05,
        "Dự tính số lượng xe ACR, CTU, AGV và AMM cho 4 line FUSER, CONVEYING ASSY, DLP và IMAGE theo Takt 115 giây (238 máy/ca).",
        size_pt=12.5, color_hex=HEX_LIGHT_TXT, line_spacing=1.35, margin_lr=0.0,
    )

    cover_stats = [
        ("4 line", "80 giá STD"),
        ("488 mã", "Linh kiện sản xuất"),
        ("1.095,07", "Thùng mỗi ca"),
        ("4 loại xe", "ACR, CTU, AGV, AMM"),
    ]
    for i, (big, cap) in enumerate(cover_stats):
        cx = 0.80 + (i % 2) * 2.86
        cy = 5.12 + (i // 2) * 0.78
        add_rect(s1, cx, cy, 2.66, 0.64, fill_hex=HEX_NAVY_MID, border_hex=HEX_BORDER_DARK, border_pt=0.9, rounded=True, radius=0.08)
        add_textbox(s1, cx + 0.16, cy + 0.08, 2.34, 0.28, big, size_pt=13.0, color_hex=HEX_WHITE, bold=True, margin_lr=0.0)
        add_textbox(s1, cx + 0.16, cy + 0.36, 2.34, 0.22, cap, size_pt=8.2, color_hex=HEX_LIGHT_TXT, margin_lr=0.0)

    add_textbox(
        s1, 0.80, 6.84, 5.6, 0.28,
        "KDTVN  |  Tháng 12/2026",
        size_pt=9.0, color_hex="#94A3B8", margin_lr=0.0,
    )

    add_rect(s1, 7.40, 1.50, 5.40, 4.10, fill_hex=HEX_WHITE, border_hex=HEX_BORDER_DARK, border_pt=1.4, rounded=True, radius=0.025)
    add_picture_fit(s1, PREVIEW_VEH, 7.50, 1.60, 5.20, 3.58)
    add_textbox(
        s1, 7.50, 5.22, 5.20, 0.28,
        "4 mẫu xe dựng theo ảnh hiện trường: ACR, CTU, AMM và AGV 3 tầng",
        size_pt=8.2, color_hex=HEX_MUTED, align=PP_ALIGN.CENTER, margin_lr=0.0,
    )
    add_textbox(
        s1, 7.40, 5.84, 5.40, 0.68,
        "Nguồn: file Excel Dữ liệu mô phỏng 4 line 1 (1).xlsx",
        size_pt=8.8, color_hex=HEX_LIGHT_TXT, align=PP_ALIGN.CENTER, margin_lr=0.0,
    )

    set_notes(s1, """
Hôm nay em trình bày kết quả tính toán số lượng xe ACR, CTU, AGV và AMM cần cho 4 line AMS chạy ở nhịp 115 giây/máy (238 máy mỗi ca). Phần sau có thêm bản mô phỏng 2D và 3D để anh xem trực tiếp đường xe chạy.
""")

    # ======================================================================
    # SLIDE 2: SUMMARY
    # ======================================================================
    s2 = prs.slides.add_slide(blank)
    add_chrome(
        s2, 2, "Tóm tắt",
        "Cần 47 đến 61 xe cho 4 line, đề xuất chọn mức 53 xe",
        accent_hex=HEX_NAVY,
    )

    kpis = [
        ("1.095,07", "thùng/ca (238 máy)", "488 mã, tương đương 144,1 th/giờ", HEX_CTU),
        ("53 xe", "Phương án đề xuất", "14 ACR, 21 CTU, 16 AGV, 2 AMM", HEX_NAVY),
        ("4 mã hàng", "Cần tăng số thùng tại line", "Từ 2 hoặc 3 thùng lên 4 đến 8 thùng", HEX_RED),
        ("141.712 USD", "Chi phí AGV tham khảo", "16 x 8.857 USD (5.218 thân + 3.639 khung)\nChưa gồm ACR, CTU, AMM", HEX_AGV),
    ]
    for i, (val, unit, note, col) in enumerate(kpis):
        kx = 0.60 + i * 3.09
        add_rect(s2, kx, 1.48, 2.86, 1.62, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.05)
        add_rect(s2, kx, 1.48, 2.86, 0.08, fill_hex=col, border_hex=None)
        add_textbox(s2, kx + 0.20, 1.72, 2.46, 0.56, val, size_pt=25.0, color_hex=col, bold=True, margin_lr=0.0)
        add_textbox(s2, kx + 0.20, 2.36, 2.46, 0.28, unit, size_pt=10.5, color_hex=HEX_INK, bold=True, margin_lr=0.0)
        add_textbox(s2, kx + 0.20, 2.65, 2.48, 0.40, note, size_pt=7.9, color_hex=HEX_MUTED, line_spacing=1.18, margin_lr=0.0)

    # Two balanced plain-prose cards (generous font size and whitespace)
    add_rect(s2, 0.60, 3.48, 5.88, 3.04, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.04)
    add_rect(s2, 0.60, 3.48, 0.09, 3.04, fill_hex=HEX_CTU, border_hex=None)
    add_textbox(s2, 0.90, 3.70, 5.32, 0.34, "Vì sao con số chênh từ 47 đến 61 xe", size_pt=12.5, color_hex=HEX_NAVY, bold=True, margin_lr=0.0)
    add_rect(s2, 0.90, 4.10, 5.28, 0.015, fill_hex=HEX_BORDER, border_hex=None)
    add_paragraphs(s2, 0.90, 4.28, 5.28, 2.18, [
        "Gói A (47 xe) là mức thấp nhất. Chỉ tính việc xuất hàng ra line, giả định nhập kho dời sang ca khác và CTU không phát sinh lỗi.",
        "Gói B (53 xe, đề xuất) tính thêm 300 thùng nhập kho trong ca và CTU chạy không lỗi 95%. Xe hoạt động 23% đến 77% thời gian ca.",
        "Gói C (61 xe) dùng khi nhập 516 thùng/ca (bằng lượng xuất, dồn vào 2 khung giờ đông) và CTU chạy không lỗi 90%.",
    ], size_pt=10.4, space_after_pt=11.0)

    add_rect(s2, 6.85, 3.48, 5.88, 3.04, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.04)
    add_rect(s2, 6.85, 3.48, 0.09, 3.04, fill_hex=HEX_RED, border_hex=None)
    add_textbox(s2, 7.15, 3.70, 5.32, 0.34, "Hai việc cần chú ý ngoài số lượng xe", size_pt=12.5, color_hex=HEX_NAVY, bold=True, margin_lr=0.0)
    add_rect(s2, 7.15, 4.10, 5.28, 0.015, fill_hex=HEX_BORDER, border_hex=None)
    add_paragraphs(s2, 7.15, 4.28, 5.28, 2.02, [
        "1. Bốn mã linh kiện cỡ lớn (chỉ đóng 3 đến 5 máy/thùng) hết hàng nhanh hơn thời gian chờ xe giao. Nếu chỉ để 2 hoặc 3 thùng tại line thì dây chuyền vẫn dừng, kể cả khi mua đủ xe.",
        "2. Toàn bộ CTU, AGV và AMM đi chung một cửa cuốn nối kho với xưởng, trung bình khoảng 204 lượt qua cửa mỗi giờ (tính cả 2 chiều đi và về).",
    ], size_pt=10.4, space_after_pt=13.0)

    add_textbox(
        s2, 0.60, 6.68, 12.13, 0.26,
        "Ghi chú: dữ liệu file Excel gốc đã được lọc mã trùng và công thức lỗi trước khi tính.",
        size_pt=8.3, color_hex=HEX_MUTED, margin_lr=0.0,
    )

    set_notes(s2, """
Tóm nhanh có 4 điểm. Tổng lượng hàng cho 4 line là 1.095,07 thùng mỗi ca, lớn gấp 29 lần bản FlexSim chạy thử trước đây (mới có 23 mã của line FUSER, khoảng 37,7 thùng/ca). Tùy lượng nhập kho và độ ổn định của CTU, số xe chạy từ 47 đến 61 xe; em đề xuất lấy mức 53 xe để lập dự toán ban đầu. Phần AGV tạm tính theo đơn giá trong file AGV tự động.11.11.2026.pptx (Slide 6) của PTHTCT: thân xe AGV 5.218 USD + khung tự động 3 tầng 3.639 USD = 8.857 USD/xe; nhân 16 xe ra 141.712 USD (nếu tận dụng thân AGV cũ thì chỉ tính phần khung 3.639 USD/xe). Ba loại ACR, CTU, AMM chưa có báo giá. Ngoài số xe, cần tăng số thùng để sẵn tại line cho 4 mã vỏ lớn (làm thêm kệ phụ hoặc đặt pallet cạnh line) để tránh dừng line. Nếu anh muốn xem danh sách các dòng trùng và link ngoài đã sửa trong Excel, em có lưu riêng bản phụ lục.
""")

    # ======================================================================
    # SLIDE 3: LAYOUT & 4 VEHICLE ROLES
    # ======================================================================
    s3 = prs.slides.add_slide(blank)
    add_chrome(
        s3, 3, "Mặt bằng và đội xe",
        "Bốn line chữ U chạy độc lập, chung một cửa cuốn nối kho",
        accent_hex=HEX_CTU,
    )

    add_rect(s3, 0.60, 1.32, 8.00, 5.42, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s3, img_layout, 0.70, 1.44, 7.80, 5.18)

    fleets_info = [
        ("ACR (robot kho AMS)", HEX_ACR, "Lấy thùng Oricon từ kệ 5 tầng Block 2 và 3 đặt lên băng tải, mỗi lần 1 thùng (340 giây). Xe cũng làm luôn việc cất hàng nhập kho."),
        ("CTU (xe chở Oricon)", HEX_CTU, "Nhận thùng từ băng tải chạy ra giá STD. Mỗi chuyến giao 1 thùng đầy ở tầng trên và lấy 1 vỏ rỗng ở tầng dưới tại cùng 1 vị trí."),
        ("AGV 3 tầng (ngoài Oricon)", HEX_AGV, "Chở thùng carton và thùng ngoài Oricon. Công nhân soạn và quét mã trong tối đa 300 giây, gom 1 đến 3 thùng mỗi chuyến."),
        ("AMM (robot có cánh tay)", HEX_AMM, "Chở hộp nhỏ Cellcon (xếp trong thùng HAN-CON) lên bàn thao tác. Lấy vỏ rỗng trước, đặt hộp đầy vào sau."),
    ]
    for i, (fname, col, desc) in enumerate(fleets_info):
        fy = 1.32 + i * 1.12
        add_rect(s3, 8.82, fy, 3.91, 1.00, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.05)
        add_rect(s3, 8.82, fy, 0.10, 1.00, fill_hex=col, border_hex=None)
        add_textbox(s3, 9.04, fy + 0.09, 3.55, 0.27, fname, size_pt=10.4, color_hex=col, bold=True, margin_lr=0.0)
        add_textbox(s3, 9.04, fy + 0.37, 3.55, 0.56, desc, size_pt=8.7, color_hex=HEX_INK, line_spacing=1.18, margin_lr=0.0)

    add_rect(s3, 8.82, 5.82, 3.91, 0.92, fill_hex=HEX_NAVY, border_hex=None, rounded=True, radius=0.05)
    add_textbox(s3, 9.02, 5.93, 3.52, 0.24, "Điều kiện sản xuất chuẩn", size_pt=8.8, color_hex="#93C5FD", bold=True, margin_lr=0.0)
    add_textbox(
        s3, 9.02, 6.19, 3.52, 0.48,
        "20 người x 4 line = 80 người, 80 giá STD riêng.\n238 máy/ca x Takt 115 s = 27.370 s (khoảng 7,6 giờ).",
        size_pt=8.7, color_hex=HEX_WHITE, line_spacing=1.28, margin_lr=0.0,
    )

    set_notes(s3, """
Mặt bằng gồm 4 line chữ U xếp 2 hàng: phía trên là FUSER và CONVEYING ASSY, phía dưới là DLP và IMAGE. Mỗi line có 20 giá STD riêng nên tổng cộng phải cấp cho 80 điểm, không gộp chung STD1 đến 20 lại. Tất cả CTU, AGV và AMM từ kho sang xưởng đều qua một cửa cuốn duy nhất rồi chia làm hai nhánh một chiều. Một lưu ý nhỏ cần kiểm tra ngoài xưởng là cửa cuốn có đủ rộng để 2 làn đi và về chạy song song hay không.
""")

    # ======================================================================
    # SLIDE 4: DEMAND BY LINE & FLEET
    # ======================================================================
    s4 = prs.slides.add_slide(blank)
    add_chrome(
        s4, 4, "Lượng hàng cần cấp",
        "DLP và CONVEYING chiếm 70,5% tổng số thùng của cả xưởng",
        accent_hex=HEX_CTU,
    )

    add_rect(s4, 0.60, 1.28, 12.13, 0.46, fill_hex=HEX_BLUE_BG, border_hex=HEX_BLUE_BD, border_pt=0.85, rounded=True, radius=0.14)
    add_textbox(
        s4, 0.80, 1.34, 11.73, 0.34,
        "Thùng/ca = 238 x số cái mỗi máy / số cái mỗi thùng       |       Hết 1 thùng (giây) = 115 x số cái mỗi thùng / số cái mỗi máy",
        size_pt=9.9, color_hex=HEX_NAVY, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0,
    )

    add_rect(s4, 0.60, 1.92, 7.12, 4.82, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s4, img_by_line, 0.71, 2.02, 6.90, 4.25)
    add_textbox(
        s4, 0.84, 6.36, 6.66, 0.28,
        "3 giá STD nhiều hàng nhất: CONVEYING STD18 (80,34 th/ca), CONVEYING STD6 (80,05 th/ca), DLP STD15 (73,39 th/ca).",
        size_pt=7.5, color_hex=HEX_RED, bold=True, margin_lr=0.0,
    )

    add_rect(s4, 7.94, 1.92, 4.79, 2.78, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s4, img_donut, 8.04, 1.96, 4.59, 2.68)

    add_styled_table(
        s4, 7.94, 4.82, 4.79, 1.48,
        ["Loại xe", "Số mã", "Thùng/ca", "Th/giờ", "Xuất xứ"],
        [
            ["AGV", "224", "543,79", "71,55", "112 VN, 100 HK, 12 JP"],
            ["CTU", "189", "516,27", "67,93", "189 VN"],
            ["AMM", "75", "35,01", "4,61", "75 VN"],
            ["Tổng", "488", "1.095,07", "144,09", "376 VN, 100 HK, 12 JP"],
        ],
        col_widths=[0.78, 0.62, 0.86, 0.68, 1.85],
        col_aligns=[PP_ALIGN.LEFT, PP_ALIGN.RIGHT, PP_ALIGN.RIGHT, PP_ALIGN.RIGHT, PP_ALIGN.LEFT],
        font_pt=8.3, header_pt=8.4,
        row_highlights={3: HEX_BLUE_BG},
        bold_cols={0, 2},
    )

    add_textbox(
        s4, 7.94, 6.38, 4.79, 0.36,
        "So với bản FlexSim chạy thử trước đây (23 mã FUSER, 37,7 th/ca), tổng 4 line lớn gấp 29 lần.",
        size_pt=8.0, color_hex=HEX_MUTED, line_spacing=1.18, margin_lr=0.0,
    )

    set_notes(s4, """
Về tải vận chuyển, hai line DLP (418,36 thùng/ca) và CONVEYING ASSY (353,23 thùng/ca) chiếm 70,5% toàn xưởng. DLP nặng về thùng ngoài Oricon do AGV cấp, còn CONVEYING ASSY nặng về Oricon do CTU cấp. Xét theo đội xe, AGV và CTU gánh gần như toàn bộ với 96,8% tổng thùng; AMM chỉ chở 35,01 hộp nhỏ mỗi ca. Số lượng 1.095,07 thùng/ca cũng cho thấy vì sao không lấy kết quả FlexSim cũ (3 ACR và 5 CTU) áp cho cả 4 line được, vì bản cũ chỉ chạy 23 mã của riêng line FUSER (37,73 thùng/ca, bằng 7,3% tải CTU).
""")

    # ======================================================================
    # SLIDE 5: LINE-SIDE BUFFER FOR TOP 4 SKUS
    # ======================================================================
    s5 = prs.slides.add_slide(blank)
    add_chrome(
        s5, 5, "Số thùng để tại line",
        "Chỉ để 2 hoặc 3 thùng tại line sẽ vẫn dừng line dù mua đủ xe",
        accent_hex=HEX_RED,
    )

    add_rect(s5, 0.60, 1.32, 7.22, 5.40, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s5, img_race, 0.71, 1.44, 7.00, 4.85)
    add_textbox(
        s5, 0.84, 6.36, 6.74, 0.26,
        "Kẹt thêm 1 lượt: cộng 340 giây chờ ACR lấy thùng trước hoặc 300 giây chờ 1 lượt gom hàng của AGV.",
        size_pt=8.0, color_hex=HEX_MUTED, margin_lr=0.0,
    )

    add_textbox(
        s5, 8.04, 1.32, 4.69, 0.28,
        "Bốn mã hết hàng nhanh nhất",
        size_pt=11.0, color_hex=HEX_NAVY, bold=True, margin_lr=0.0,
    )
    add_styled_table(
        s5, 8.04, 1.66, 4.69, 2.34,
        ["Mã hàng / Trạm", "Xe", "Cái/th", "Th/ca", "Hết 1 th", "Cần để"],
        [
            ["3V2L700140\nCONV STD6", "CTU", "3", "79,3", "5,8 ph", "7 đến 8 th"],
            ["3V2XC29011\nCONV STD18", "AGV", "3", "79,3", "5,8 ph", "6 th"],
            ["3V2ND29010\nCONV STD11", "CTU", "5", "47,6", "9,6 ph", "5 th"],
            ["3V2L712010\nDLP STD15", "AGV", "20*", "47,6", "9,6 ph", "4 th"],
        ],
        col_widths=[1.44, 0.50, 0.54, 0.56, 0.72, 0.93],
        col_aligns=[PP_ALIGN.LEFT, PP_ALIGN.CENTER, PP_ALIGN.CENTER, PP_ALIGN.RIGHT, PP_ALIGN.RIGHT, PP_ALIGN.CENTER],
        font_pt=8.4, header_pt=8.4,
        row_highlights={0: HEX_RED_BG, 1: HEX_RED_BG},
        bold_cols={0, 5},
    )
    add_textbox(
        s5, 8.04, 4.05, 4.69, 0.24,
        "*3V2L712010 dùng 4 cái/máy, tương đương 5 máy hết 1 thùng.",
        size_pt=7.8, color_hex=HEX_MUTED, margin_lr=0.0,
    )

    add_rect(s5, 8.04, 4.44, 4.69, 1.12, fill_hex=HEX_RED_BG, border_hex=HEX_RED, border_pt=1.1, rounded=True, radius=0.05)
    add_textbox(s5, 8.24, 4.55, 4.29, 0.26, "Khi chạy thử với kệ cũ", size_pt=9.2, color_hex=HEX_RED, bold=True, margin_lr=0.0)
    add_textbox(
        s5, 8.24, 4.84, 4.29, 0.62,
        "Dùng 49 xe (hoạt động 64% đến 77% ca) nhưng chỉ để tối đa 3 thùng CTU và 2 thùng AGV, line vẫn dừng trung bình 166,2 lần trong 5 ca (khoảng 33 lần/ca).",
        size_pt=8.8, color_hex=HEX_INK, line_spacing=1.20, margin_lr=0.0,
    )

    add_rect(s5, 8.04, 5.72, 4.69, 1.00, fill_hex=HEX_TEAL_BG, border_hex=HEX_TEAL_BD, border_pt=1.0, rounded=True, radius=0.05)
    add_textbox(s5, 8.24, 5.83, 4.29, 0.24, "Cách xử lý", size_pt=9.2, color_hex=HEX_AMM, bold=True, margin_lr=0.0)
    add_textbox(
        s5, 8.24, 6.08, 4.29, 0.58,
        "4 mã trên cần để 4 đến 8 thùng (thêm kệ phụ hoặc đặt pallet). Thêm 5 mã AGV khác cần tăng từ 2 lên 3 thùng. 479 mã còn lại giữ mức cũ vẫn đủ.",
        size_pt=8.6, color_hex=HEX_INK, line_spacing=1.18, margin_lr=0.0,
    )

    set_notes(s5, """
Hai mã 3V2L700140 (BASE CONVEYING H ASSY) và 3V2XC29011 (GUIDE DU RIGHT) chỉ đóng 3 cái một thùng, nên cứ 5,8 phút là hết 1 thùng. Hai mã tiếp theo là 3V2ND29010 (COVER RIGHT) và 3V2L712010 (FRAME DRUM), cứ 9,6 phút hết 1 thùng. Với 3V2L700140, 3 thùng trên kệ chỉ đủ chạy 17,3 phút. Trong khi đó, từ lúc gọi hàng qua ACR, băng tải rồi CTU mang ra đã mất 15,2 phút khi đường trống; chỉ cần kẹt thêm 1 thùng trước ở ACR (340 giây) là lên 20,8 phút, gây dừng line ngay. Ngoài 4 mã cần 4 đến 8 thùng, còn 5 mã AGV chỉ cần tăng từ 2 lên 3 thùng (3V2L714020, 3V2L711100, 302L714010, 3V2ND25330, 302L711010). 479 mã còn lại giữ mức cũ (tổng 4 + 5 + 479 = 488 mã).
""")

    # ======================================================================
    # SLIDE 6: HOW EACH TRIP WORKS
    # ======================================================================
    s6 = prs.slides.add_slide(blank)
    add_chrome(
        s6, 6, "Cách chạy từng loại xe",
        "Thời gian chờ hàng tính số thùng tại line, 1 vòng xe tính số xe",
        accent_hex=HEX_CTU,
    )

    add_rect(s6, 0.60, 1.30, 12.13, 4.10, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s6, img_cycle, 0.76, 1.39, 11.81, 3.92)

    bottom_cards = [
        ("CTU: 1 đổi 1 tại giá STD", HEX_CTU,
         "Mỗi chuyến chở 1 thùng đầy ở tầng trên và mang 1 vỏ rỗng ở tầng dưới tại cùng một điểm dừng. Sạc 20 giây theo Excel (cài đặt thực tế là 30 giây)."),
        ("AGV: giao trước, thu vỏ sau", HEX_AGV,
         "Gom tối đa 3 thùng khác công đoạn trong 300 giây (cùng công đoạn đi 1 thùng/chuyến). Giao tại giá STD xong, xe sang gầm bàn (Under Table) lấy vỏ."),
        ("AMM: thu vỏ trước, giao sau", HEX_AMM,
         "Chỉ dùng khay trên chở 1 thùng HAN-CON (tối đa 6 hộp Cellcon), khay dưới chưa dùng. Tay gắp nâng tối đa 3,5 kg sau khi trừ đầu kẹp và camera."),
    ]
    for i, (head, col, body) in enumerate(bottom_cards):
        bx = 0.60 + i * 4.12
        add_rect(s6, bx, 5.58, 3.89, 1.24, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.05)
        add_rect(s6, bx, 5.58, 3.89, 0.07, fill_hex=col, border_hex=None)
        add_textbox(s6, bx + 0.18, 5.73, 3.53, 0.27, head, size_pt=10.3, color_hex=col, bold=True, margin_lr=0.0)
        add_textbox(s6, bx + 0.18, 6.03, 3.53, 0.70, body, size_pt=8.7, color_hex=HEX_INK, line_spacing=1.24, margin_lr=0.0)

    set_notes(s6, """
Khi tính số CTU, không cộng dồn cả 340 giây của ACR và 194 giây băng tải vào chu kỳ của CTU, vì trong lúc ACR rút kệ thì CTU vẫn đang đi giao chuyến khác. Thời gian chờ tổng (khoảng 910 đến 940 giây) dùng để tính số thùng cần để sẵn tại line. Còn số xe phải chia theo thời gian riêng của từng vòng: ACR là 340 giây/thùng, CTU khoảng 800 giây/vòng. Ba ô phía dưới là quy tắc giao nhận thực tế lấy theo tài liệu PTHTCT.
""")

    # ======================================================================
    # SLIDE 7: HAND CALCULATION CHECK
    # ======================================================================
    s7 = prs.slides.add_slide(blank)
    add_chrome(
        s7, 7, "Kiểm tra nhanh",
        "Ước tính nhanh bằng tay khớp với kết quả mô phỏng",
        accent_hex=HEX_CTU,
    )

    add_rect(s7, 0.60, 1.28, 12.13, 0.50, fill_hex=HEX_NAVY, border_hex=None, rounded=True, radius=0.14)
    add_textbox(
        s7, 0.72, 1.34, 11.89, 0.38,
        "Số xe tối thiểu = (Số chuyến/ca x Giây 1 vòng) / 27.370 giây (1 ca)   |   Chia 0,80 để xe chạy tối đa 80%, chừa 20% chờ và tránh tắc",
        size_pt=9.4, color_hex=HEX_WHITE, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0,
    )

    add_rect(s7, 0.60, 1.96, 7.02, 4.80, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s7, img_floor, 0.71, 2.04, 6.80, 4.40)
    add_textbox(
        s7, 0.78, 6.46, 6.70, 0.22,
        "Mức 100%: ACR = 516,3 x 340 s | CTU = 516,3 x 800 s | AGV = 217,5 chuyến (gom 2,5) x 1.144 s | AMM = 5,8 chuyến (gom 6) x 1.039 s.",
        size_pt=7.0, color_hex=HEX_MUTED, margin_lr=0.0,
    )

    add_rect(s7, 7.84, 1.96, 4.89, 4.80, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_textbox(s7, 8.10, 2.16, 4.38, 0.30, "Giải thích 3 cột bên trái", size_pt=11.5, color_hex=HEX_NAVY, bold=True, margin_lr=0.0)
    add_rect(s7, 8.10, 2.52, 4.34, 0.015, fill_hex=HEX_BORDER, border_hex=None)
    add_paragraphs(s7, 8.10, 2.70, 4.36, 3.16, [
        "ACR: 6,4 xe (nhẩm tay) lên 9 xe (mô phỏng xuất hàng) lên 14 xe (cộng 300 thùng nhập kho/ca).",
        "CTU: 15,1 xe (nhẩm tay 1 đổi 1) lên 19 xe (chừa 20% dự phòng) lên 21 xe (khi tính chạy không lỗi 95%).",
        "AGV: 9,1 xe (nhẩm tay) lên 15 rồi 16 xe vì không được gom chung công đoạn (trung bình chỉ được 2,1 thùng/chuyến) và phải sang gầm bàn lấy vỏ. Nếu đi lẻ 1 thùng cần 28 xe.",
        "AMM: 0,2 xe lên 1 xe (chỉ chạy 45,8% ca dù thao tác 60 giây/bước) lên 2 xe để có 1 xe dự phòng lúc bảo trì.",
    ], size_pt=9.3, space_after_pt=9.8, line_spacing=1.22)

    add_rect(s7, 8.10, 5.98, 4.36, 0.56, fill_hex=HEX_BLUE_BG, border_hex=HEX_BLUE_BD, border_pt=0.8, rounded=True, radius=0.10)
    add_textbox(
        s7, 8.26, 6.04, 4.04, 0.44,
        "Mốc kiểm tra: chạy đủ 4 line với CTU 1 đổi 1, phương án dưới 7 ACR hoặc dưới 15 CTU chắc chắn thiếu xe.",
        size_pt=8.4, color_hex=HEX_NAVY, bold=True, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0,
    )

    set_notes(s7, """
Slide này dùng phép nhân chia đơn giản để kiểm tra xem kết quả mô phỏng có bị tính thừa hay không. Chỉ riêng xuất 516,27 thùng Oricon nhân 340 giây rồi chia cho 27.370 giây đã ra 6,41 ACR chạy kín 100%; chia 0,80 ra 8 đến 9 xe, khớp với mức mô phỏng 9 xe (bận 72,5%). Tương tự, CTU chạy 1 đổi 1 ra 15,09 xe kín tải; chia 0,80 ra 19 xe, khớp mức mô phỏng 19 xe (bận 80,8%). Với AGV, nhờ gom tối đa 3 thùng nên giảm được từ 28 xe (nếu chạy lẻ) xuống còn 16 xe.
""")

    # ======================================================================
    # SLIDE 8: KEY FACTORS CHANGING FLEET SIZE
    # ======================================================================
    s8 = prs.slides.add_slide(blank)
    add_chrome(
        s8, 8, "Các yếu tố ảnh hưởng",
        "Lượng nhập kho và tỷ lệ lỗi của CTU quyết định số xe",
        accent_hex=HEX_AGV,
    )

    headers_s8 = ["Yếu tố chưa chốt", "Thông tin từ PTHTCT", "Ảnh hưởng đến số xe", "Mức"]
    rows_s8 = [
        ["Nhập kho Oricon\ndùng chung ACR", "Có dùng chung, chưa rõ số thùng mỗi ca.", "0 thùng: 9 xe.\n300 thùng: 14 xe.\n516 thùng: 17 đến 18 xe.", "Rất\ncao"],
        ["Tỷ lệ CTU chạy\nkhông lỗi", "Chạy 1 đổi 1. Thử nghiệm mới đạt 3/11 lần OK (27,3%).", "100%: 19 đến 20 xe.\n95%: 21 xe. 90%: 22 đến 23 xe.\n85%: 25 xe.", "Rất\ncao"],
        ["Cách gom AGV và\nvị trí bãi đỗ", "Gom tối đa 3 thùng khác công đoạn, thu vỏ gầm bàn.", "Trung bình 2,10 th/chuyến.\nDời bãi gần cửa 40 m mỗi chiều bớt được 2 xe.", "Cao"],
        ["Tốc độ cua và\nsạc xe CTU", "Thẳng 0,50 m/s, cua 0,164 m/s. Sạc thực tế 30 s (Excel 20 s).", "Chạy nhanh hơn Excel (25 m/phút) 4,4%. Tăng sạc từ 10 s lên 30 s làm xe chạy thêm 1,9%.", "Thấp"],
        ["Thời gian băng tải\nxuất kho", "Excel ghi 2 đoạn 97 s (chưa rõ 1 hay 2 chiều).", "Không đổi số xe. Thời gian chờ hàng tăng từ 807 lên 910 s.", "Thấp"],
    ]
    add_styled_table(
        s8, 0.60, 1.32, 6.46, 4.74,
        headers_s8, rows_s8,
        col_widths=[1.62, 1.98, 2.22, 0.64],
        col_aligns=[PP_ALIGN.LEFT, PP_ALIGN.LEFT, PP_ALIGN.LEFT, PP_ALIGN.CENTER],
        font_pt=8.4, header_pt=8.6,
        row_highlights={0: HEX_RED_BG, 1: HEX_RED_BG, 2: HEX_AMB_BG},
        bold_cols={0, 3},
    )

    add_rect(s8, 0.60, 6.18, 6.46, 0.58, fill_hex=HEX_BLUE_BG, border_hex=HEX_BLUE_BD, border_pt=0.85, rounded=True, radius=0.10)
    add_textbox(
        s8, 0.78, 6.24, 6.10, 0.46,
        "Việc cấp thùng HAN-CON sang kệ HAN-C (5,6 chuyến/ca) chỉ làm ACR bận thêm 0,8%. Tốc độ tay gắp AMM cũng không làm tăng số xe.",
        size_pt=8.2, color_hex=HEX_NAVY, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0,
    )

    add_rect(s8, 7.22, 1.32, 5.51, 5.44, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s8, img_sens, 7.25, 1.39, 5.45, 5.30)

    set_notes(s8, """
Hai yếu tố làm thay đổi chi phí đầu tư nhiều nhất là lượng nhập kho của ACR và độ ổn định của CTU. Cứ thêm khoảng 150 đến 170 thùng nhập kho trong ca sẽ cần thêm 2 đến 3 ACR. Nếu tổ chức nhập kho lệch ca hoặc ban đêm thì giữ được ở mức 9 ACR. Với CTU, kết quả chạy thử hiện mới đạt 3/11 lần OK (27,3%) do lỗi QR và kẹt tay gắp; cần sửa dứt điểm trước khi mua thêm, vì nếu sự cố kéo dài 15 đến 30 phút một lần thì 25 xe vẫn dừng line. Với AGV, dời bãi đỗ gần cửa thêm 40 m mỗi chiều (giảm 80 m mỗi vòng) bớt được khoảng 2 xe, tiết kiệm khoảng 17.714 USD.
""")

    # ======================================================================
    # SLIDE 9: 3 FLEET OPTIONS
    # ======================================================================
    s9 = prs.slides.add_slide(blank)
    add_chrome(
        s9, 9, "Phương án đề xuất",
        "Ba phương án xe đảm bảo không dừng line",
        subtitle="Chạy mô phỏng 5 ca liên tục cho cả 4 line, đi chung 1 cửa cuốn (204 lượt qua cửa/giờ, tính cả 2 chiều).",
        accent_hex=HEX_NAVY,
    )

    pkgs = [
        (
            "Gói A: Chỉ xuất hàng",
            "Mốc thấp nhất khi nhập kho lệch ca",
            "47 xe",
            [("ACR", "9", "72,5%"), ("CTU", "20", "76,8%"), ("AGV", "16", "73,4%"), ("AMM", "2", "22,9%")],
            "141.712 USD",
            [
                "Nhập kho tách khỏi ca lắp ráp (0 thùng/ca).",
                "CTU chạy không lỗi 100%, sạc 30 giây.",
                "AGV gom tối đa 3 thùng khác công đoạn, giao nhận 30 s.",
                "AMM gồm 1 xe chạy chính và 1 xe dự phòng.",
                "Để tại line: 3V2L700140 cần 7 thùng, 3V2XC29011 cần 6 thùng.",
            ],
            "Mức tối thiểu nếu nhập kho làm ở ca khác.",
            HEX_BORDER, 1.0, HEX_CTU, False,
        ),
        (
            "Gói B: Đề xuất chọn",
            "Phù hợp điều kiện vận hành thực tế",
            "53 xe",
            [("ACR", "14", "76,9%"), ("CTU", "21", "76,7%"), ("AGV", "16", "73,4%"), ("AMM", "2", "22,9%")],
            "141.712 USD",
            [
                "Nhập kho song song 300 thùng/ca.",
                "CTU chạy không lỗi 95%, sạc 30 giây.",
                "AGV gom tối đa 3 thùng khác công đoạn, giao nhận 30 s.",
                "AMM gồm 1 xe chạy chính và 1 xe dự phòng.",
                "Để tại line: 3V2L700140 cần 8 thùng, 3V2XC29011 cần 6 thùng.",
            ],
            "Đề xuất dùng để lập dự toán ban đầu và chốt với PTHTCT.",
            HEX_NAVY, 2.2, HEX_NAVY, True,
        ),
        (
            "Gói C: Dự phòng cao",
            "Khi nhập kho bằng xuất kho trong ca",
            "61 xe",
            [("ACR", "18", "75,4%"), ("CTU", "23", "73,6%"), ("AGV", "18", "68,6%"), ("AMM", "2", "27,7%")],
            "159.426 USD",
            [
                "Nhập 516 thùng/ca (bằng xuất), dồn 2 khung giờ đông.",
                "CTU chạy không lỗi 90%, sạc 30 giây.",
                "AGV mất 45 giây mỗi lần đưa thùng vào/ra giá.",
                "AMM chở tối đa 5 hộp (chừa 1 ô đổi vỏ), mở nắp mỗi trạm.",
                "Để tại line: 3V2L700140 cần 8 thùng, 3V2XC29011 cần 6 thùng.",
            ],
            "Phương án dự phòng khi kho nhập và xuất cùng lúc.",
            HEX_BORDER, 1.0, HEX_ACR, False,
        ),
    ]

    for i, (ptitle, psub, ptot, fl_rows, agv_cost, lines, verdict, bd, bpt, accent, is_rec) in enumerate(pkgs):
        cx = 0.60 + i * 4.12
        cy = 1.54 if not is_rec else 1.44
        ch = 4.62 if not is_rec else 4.72
        add_rect(s9, cx, cy, 3.89, ch, fill_hex=HEX_WHITE, border_hex=bd, border_pt=bpt, rounded=True, radius=0.03)
        add_rect(s9, cx, cy, 3.89, 0.72, fill_hex=accent, border_hex=None)
        if is_rec:
            rb = add_rect(s9, cx + 2.74, cy + 0.12, 0.98, 0.24, fill_hex=HEX_AGV, border_hex=None, rounded=True, radius=0.35)
            rb.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
            rbp = rb.text_frame.paragraphs[0]
            rbp.alignment = PP_ALIGN.CENTER
            rbr = rbp.add_run()
            rbr.text = "ĐỀ XUẤT"
            rbr.font.name = FONT_NAME
            rbr.font.size = Pt(7.2)
            rbr.font.bold = True
            rbr.font.color.rgb = rgb(HEX_WHITE)

        add_textbox(s9, cx + 0.18, cy + 0.10, 2.52 if is_rec else 3.52, 0.28, ptitle, size_pt=10.2, color_hex=HEX_WHITE, bold=True, margin_lr=0.0)
        add_textbox(s9, cx + 0.18, cy + 0.40, 3.52, 0.22, psub, size_pt=8.0, color_hex="#E2E8F0", margin_lr=0.0)

        add_textbox(s9, cx + 0.18, cy + 0.80, 1.75, 0.46, ptot, size_pt=24.0, color_hex=accent, bold=True, margin_lr=0.0)
        zb = add_rect(s9, cx + 2.18, cy + 0.90, 1.52, 0.28, fill_hex=HEX_TEAL_BG, border_hex=HEX_TEAL_BD, border_pt=0.8, rounded=True, radius=0.30)
        zb.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        zp = zb.text_frame.paragraphs[0]
        zp.alignment = PP_ALIGN.CENTER
        zr = zp.add_run()
        zr.text = "Không dừng line"
        zr.font.name = FONT_NAME
        zr.font.size = Pt(7.8)
        zr.font.bold = True
        zr.font.color.rgb = rgb("#0F766E")

        fcols = [HEX_ACR, HEX_CTU, HEX_AGV, HEX_AMM]
        for fi, ((fn, fcnt, futil), fc) in enumerate(zip(fl_rows, fcols)):
            fx = cx + 0.16 + fi * 0.905
            fy = cy + 1.38
            add_rect(s9, fx, fy, 0.84, 0.78, fill_hex=HEX_ROW_ALT, border_hex=HEX_BORDER, border_pt=0.75, rounded=True, radius=0.08)
            add_textbox(s9, fx, fy + 0.05, 0.84, 0.19, fn, size_pt=7.8, color_hex=fc, bold=True, align=PP_ALIGN.CENTER, margin_lr=0.0)
            add_textbox(s9, fx, fy + 0.23, 0.84, 0.30, fcnt, size_pt=14.5, color_hex=HEX_INK, bold=True, align=PP_ALIGN.CENTER, margin_lr=0.0)
            add_textbox(s9, fx, fy + 0.55, 0.84, 0.17, f"bận {futil}", size_pt=6.9, color_hex=HEX_MUTED, align=PP_ALIGN.CENTER, margin_lr=0.0)

        add_rect(s9, cx + 0.16, cy + 2.26, 3.57, 0.30, fill_hex=HEX_AMB_BG, border_hex=HEX_AMB_BD, border_pt=0.6, rounded=True, radius=0.12)
        add_textbox(
            s9, cx + 0.22, cy + 2.29, 3.45, 0.24,
            f"Riêng tiền AGV mới: {agv_cost} (chưa gồm 3 xe kia)",
            size_pt=7.9, color_hex="#92400E", bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0,
        )

        add_paragraphs(s9, cx + 0.18, cy + 2.66, 3.53, 1.38, lines, size_pt=8.7, space_after_pt=5.2, line_spacing=1.16)

        vbg = HEX_BLUE_BG if is_rec else "#F1F5F9"
        add_rect(s9, cx + 0.14, cy + ch - 0.56, 3.61, 0.44, fill_hex=vbg, border_hex=None, rounded=True, radius=0.10)
        add_textbox(
            s9, cx + 0.22, cy + ch - 0.52, 3.45, 0.36, verdict,
            size_pt=7.9, color_hex=HEX_NAVY if is_rec else HEX_MUTED, bold=is_rec,
            align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0,
        )

    add_rect(s9, 0.60, 6.32, 12.13, 0.54, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.85, rounded=True, radius=0.10)
    add_textbox(
        s9, 0.80, 6.38, 11.73, 0.42,
        "Giá AGV lấy từ tài liệu PTHTCT 11/2026: 8.857 USD/xe (5.218 thân + 3.639 khung). Cả 3 gói giữ xe chạy dưới 77% ca (mức an toàn dưới 80% đến 85%). Cấu hình thử cũ (3 ACR, 5 CTU, 10 AGV, 1 AMM) chạy 4 line sẽ thiếu hàng liên tục.",
        size_pt=8.2, color_hex=HEX_MUTED, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.20, margin_lr=0.0,
    )

    set_notes(s9, """
Em chia làm 3 gói để anh dễ chọn theo kế hoạch vận hành kho. Gói A (47 xe) áp dụng nếu toàn bộ việc nhập kho Oricon tách sang ca khác và CTU chạy không lỗi. Gói B (53 xe) là phương án em đề xuất vì đã dự trù 300 thùng nhập kho trong ca và CTU ổn định 95%. Gói C (61 xe) dành cho trường hợp nhập kho ngang với xuất kho (516 thùng/ca, dồn 2 đợt) và CTU mới đạt 90%. Khi có báo giá ACR, CTU và AMM, em sẽ ghép thêm cột tổng tiền đầu tư và thời gian hoàn vốn.
""")

    # ======================================================================
    # SLIDE 10: 5 ITEMS TO CONFIRM
    # ======================================================================
    s10 = prs.slides.add_slide(blank)
    set_slide_bg(s10, HEX_NAVY)
    add_rect(s10, 0, 0, 0.20, SLIDE_H, fill_hex=HEX_AGV, border_hex=None)

    add_textbox(
        s10, 0.72, 0.46, 6.0, 0.26,
        "VIỆC CẦN XÁC NHẬN",
        size_pt=9.5, color_hex="#FBBF24", bold=True, margin_lr=0.0,
    )
    add_textbox(
        s10, 0.72, 0.76, 11.9, 0.48,
        "Năm thông tin cần chốt để khóa số lượng xe",
        size_pt=22.0, color_hex=HEX_WHITE, bold=True, margin_lr=0.0,
    )
    add_rect(s10, 0.72, 1.36, 12.0, 0.016, fill_hex=HEX_BORDER_DARK, border_hex=None)

    decisions = [
        ("1", "Sản lượng và giờ nhập kho Oricon",
         "Chốt nhập trong ca (300 hay 516 thùng/ca) hay lệch ca. Việc này đổi số ACR từ 9 lên 18 xe."),
        ("2", "Kế hoạch sửa lỗi xe CTU",
         "Khắc phục lỗi QR và kẹt tay gắp từ mức chạy thử 27,3% (3/11 lần OK) lên 90% hoặc 95% trước khi mua thêm."),
        ("3", "Thời gian băng tải và vị trí bãi đỗ AGV",
         "Xác nhận băng tải 97 hay 194 giây. Dời bãi AGV gần cửa thêm 40 m mỗi chiều sẽ bớt 2 xe (17.714 USD)."),
        ("4", "Bấm giờ thao tác AGV và đo 25 giá STD",
         "Đo thời gian AGV đưa thùng vào giá STD (20, 30, 45 s) và khoảng cách 25/80 giá STD đang ước tính."),
        ("5", "Tăng chỗ để 4 mã lớn và bổ sung đơn giá",
         "Duyệt đặt 4 đến 8 thùng tại CONV STD6, STD18, STD11 và DLP STD15; lấy thêm báo giá ACR, CTU, AMM."),
    ]
    for i, (num, dhead, dsub) in enumerate(decisions):
        dy = 1.66 + i * 1.01
        add_rect(s10, 0.72, dy, 7.12, 0.87, fill_hex=HEX_NAVY_MID, border_hex=HEX_BORDER_DARK, border_pt=1.0, rounded=True, radius=0.07)
        circ = s10.shapes.add_shape(MSO_SHAPE.OVAL, Inches(0.92), Inches(dy + 0.21), Inches(0.44), Inches(0.44))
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

        add_textbox(s10, 1.54, dy + 0.12, 6.10, 0.28, dhead, size_pt=10.6, color_hex=HEX_WHITE, bold=True, margin_lr=0.0)
        add_textbox(s10, 1.54, dy + 0.42, 6.10, 0.36, dsub, size_pt=8.6, color_hex=HEX_LIGHT_TXT, line_spacing=1.18, margin_lr=0.0)

    add_rect(s10, 8.16, 1.66, 4.56, 3.06, fill_hex=HEX_WHITE, border_hex=HEX_BORDER_DARK, border_pt=1.3, rounded=True, radius=0.03)
    add_picture_fit(s10, PREVIEW_ENV, 8.24, 1.74, 4.40, 2.60)
    add_textbox(
        s10, 8.24, 4.38, 4.40, 0.26,
        "Mô hình 3D bàn thao tác 3 tầng, giá STD, kệ AMS và kệ HAN-C 7 m",
        size_pt=7.6, color_hex=HEX_MUTED, align=PP_ALIGN.CENTER, margin_lr=0.0,
    )

    add_rect(s10, 8.16, 4.92, 4.56, 1.66, fill_hex="#0B192E", border_hex=HEX_AMM, border_pt=1.1, rounded=True, radius=0.05)
    add_textbox(
        s10, 8.38, 5.05, 4.12, 0.26,
        "Điểm cần kiểm tra thêm ngoài hiện trường",
        size_pt=9.1, color_hex="#5EEAD4", bold=True, margin_lr=0.0,
    )
    add_paragraphs(s10, 8.38, 5.36, 4.12, 1.12, [
        "1. Tầng 3 bàn BVL-BTT-001-A cộng hộp Cellcon 140 mm cao khoảng 1.404 mm, vượt tầm với 1.300 mm của AMM.",
        "2. Cửa cuốn giữa kho và xưởng cần đủ rộng cho 2 làn xe đi và về song song.",
        "3. Khu đỗ 20 đến 23 CTU cần có nhánh rẽ để xe đi qua nhau, tránh xếp 1 hàng dọc gây tắc.",
    ], size_pt=8.1, space_after_pt=4.5, color_hex=HEX_LIGHT_TXT, line_spacing=1.18)

    add_textbox(
        s10, 0.72, 6.86, 10.2, 0.28,
        "Bản mô phỏng 2D và 3D xem trực tiếp tại: mo-phong-des/replay_des_4lines.html",
        size_pt=8.6, color_hex="#94A3B8", margin_lr=0.0,
    )
    add_textbox(
        s10, 11.4, 6.86, 1.32, 0.28,
        f"{TOTAL_SLIDES} / {TOTAL_SLIDES}",
        size_pt=8.6, color_hex=HEX_WHITE, bold=True, align=PP_ALIGN.RIGHT, margin_lr=0.0,
    )

    set_notes(s10, """
Sau khi phòng PTHTCT và kho chốt 5 thông tin trên, em chỉ cần nhập lại số và chạy mô phỏng trong khoảng 2 phút là ra bảng số xe cuối cùng. Riêng 3 điểm bên góc phải nên kiểm tra sớm cùng bên thiết kế mặt bằng: chiều cao tầng 3 bàn BVL-BTT-001-A đang vượt tầm với của tay robot AMM khoảng 104 mm, bề rộng cửa cuốn chung và khu đỗ CTU phải có làn vượt để tránh ùn như bản FlexSim cũ. Em xin mở sang file mô phỏng 2D và 3D để anh xem trực tiếp.
""")

    prs.save(str(OUT_PPTX))
    print(f"Saved PPTX: {OUT_PPTX} ({OUT_PPTX.stat().st_size:,} bytes, {len(prs.slides)} slides)")
    return OUT_PPTX


if __name__ == "__main__":
    build_deck()
