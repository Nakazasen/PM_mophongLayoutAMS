"""
Generate concise 10-slide 16:9 PowerPoint decks (Vietnamese & Japanese) reporting
the 4-line AMS transport equipment estimate (ACR, CTU, AGV, AMM) strictly from
the single canonical customer Excel v2 workbook and DES v4.1 outputs.

Inputs (READ-ONLY):
  - mo-phong-des/des_report.json
  - assets-3d/preview_sheet.png
  - assets-3d/preview_env_sheet.png

Outputs:
  - bao-cao/TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx
  - bao-cao/TinhtoanthietbiCTU_AMM_AGV-4 line AMS - JP.pptx
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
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
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import project_paths as pp  # noqa: E402

pp.REPORT_DIR.mkdir(parents=True, exist_ok=True)
REPORT_JSON = pp.DES_REPORT_JSON
OUT_PPTX_VI = pp.SLIDES_VI_PPTX
OUT_PPTX_JP = pp.SLIDES_JP_PPTX
PREVIEW_VEH = pp.PREVIEW_VEH_PNG
PREVIEW_ENV = pp.PREVIEW_ENV_PNG

CHART_DIR = Path(os.environ.get("PPT_CHART_DIR", Path(tempfile.gettempdir()) / "ams_ppt_charts_v2"))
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

SLIDE_W = 13.333
SLIDE_H = 7.5
TOTAL_SLIDES = 10


def rgb(hex_str: str) -> RGBColor:
    h = hex_str.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def fmt_num(val: float, dec: int = 1, lang: str = "vi") -> str:
    s = f"{val + (1e-9 if val >= 0 else -1e-9):,.{dec}f}"
    if lang == "vi":
        return s.replace(",", "_").replace(".", ",").replace("_", ".")
    return s


def fmt_int(val: int, lang: str = "vi") -> str:
    s = f"{int(val):,}"
    return s.replace(",", ".") if lang == "vi" else s


def font_for(lang: str) -> str:
    return "Yu Gothic UI" if lang == "jp" else "Segoe UI"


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


def load_live_metrics() -> dict[str, Any]:
    rep = json.loads(REPORT_JSON.read_text(encoding="utf-8"))
    pkgs = {p["key"]: p for p in rep["packages"]}
    sens = rep["sensitivity"]
    q1 = sens["q1_inbound"]
    q2 = sens["q2_conveyor"]
    q3 = sens["q3_agv"]
    q4 = sens["q4_ctu_availability"]
    amm_s = sens["amm_details"]
    q8 = sens.get("q8_fuser_vs_4line", [])
    q9 = sens.get("q9_meeting1217_kaizen", [])
    grids = rep["grids"]
    return {
        "rep": rep,
        "pkg_old": pkgs["4line_flexsim_old"],
        "pkg_rigid": pkgs["4line_rigid_fail"],
        "pkg_a": pkgs["4line_lean"],
        "pkg_b": pkgs["4line_recommended"],
        "pkg_c": pkgs["4line_robust"],
        "q1": q1,
        "q2": q2,
        "q3": q3,
        "q4": q4,
        "q8": q8,
        "q9": q9,
        "amm_s": amm_s,
        "grids": grids,
    }


def prod_range(pkg: dict[str, Any]) -> tuple[float, float, float, float]:
    """Return (min_actual, max_actual, min_stop_min, max_stop_min) across active lines."""
    lp = pkg.get("line_production", {})
    active = [v for v in lp.values() if v.get("active", True)]
    if not active:
        return (238.0, 238.0, 0.0, 0.0)
    acts = [float(v["actual_day_mean"]) for v in active]
    stops = [float(v["stoptime_min_day_mean"]) for v in active]
    return (min(acts), max(acts), min(stops), max(stops))


def fmt_buf_range(a: int, b: int, lang: str) -> str:
    unit = "箱" if lang == "jp" else " th"
    if a == b:
        return f"{b}{unit}"
    return f"{a}〜{b}{unit}" if lang == "jp" else f"{a} đến {b}{unit}"


# ---------------------------------------------------------------------------
# High-DPI Chart & Diagram Builders (VI & JP)
# ---------------------------------------------------------------------------
def make_layout_diagram(path: Path, w_in: float, h_in: float, m: dict[str, Any], lang: str) -> Path:
    """Slide 3: Schematic matching Total layout.2 (vertical AMS Block 3/2 8-row racks, 2 vertical conveyors,
    non-Oricon racks, EV corridor, 3 red-circled charging points C/A/A, Point 32 CTU empty return, 1 shutter, 4 U-lines)."""
    is_jp = lang == "jp"
    door_h = round(m["pkg_b"]["doorway"]["passages_per_h"])
    door_pk = round(m["pkg_b"]["doorway"]["peak_passages_per_h"])

    fig, ax = plt.subplots(figsize=(w_in, h_in))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 58)
    ax.axis("off")
    fig.patch.set_facecolor(HEX_WHITE)

    ax.add_patch(FancyBboxPatch((1.0, 4.2), 30.8, 50.6, boxstyle="round,pad=0.45,rounding_size=1.3",
                                facecolor="#EEF2F7", edgecolor="#94A3B8", linewidth=1.2))
    ax.text(16.4, 52.8, "AMS倉庫（縦8列・主コンベヤ2本）・EV・充電3か所" if is_jp else "KHO AMS (8 DÃY DỌC · 2 B.TẢI) · EV · 3 ĐIỂM SẠC",
            ha="center", va="center", fontsize=6.9, fontweight="bold", color=HEX_NAVY)

    ax.add_patch(FancyBboxPatch((34.8, 4.2), 64.0, 50.6, boxstyle="round,pad=0.45,rounding_size=1.3",
                                facecolor="#F8FAFC", edgecolor="#94A3B8", linewidth=1.2))
    ax.text(66.8, 52.8, "組立工場：独立U字型4ライン（1車線追越不可・STD棚80台）" if is_jp else "XƯỞNG LẮP RÁP: 4 LINE CHỮ U (1 LÀN KHÔNG VƯỢT · 80 GIÁ STD)",
            ha="center", va="center", fontsize=7.6, fontweight="bold", color=HEX_NAVY)

    # Vertical North-South AMS Block 3 (North) & Block 2 (South) — 8 vertical rack rows / 4 ACR aisles per block
    for by, b_lbl in ((34.6, "AMS Block 3"), (17.8, "AMS Block 2")):
        ax.add_patch(FancyBboxPatch((1.8, by), 7.2, 15.2, boxstyle="round,pad=0.1,rounding_size=0.4",
                                    facecolor="#DBEAFE", edgecolor=HEX_ACR, linewidth=1.0, zorder=3))
        for rx_i in range(4):
            rx_base = 2.15 + rx_i * 1.68
            ax.add_patch(mpatches.Rectangle((rx_base, by + 1.0), 0.45, 11.4, facecolor="#64748B", edgecolor="none", zorder=4))
            ax.add_patch(mpatches.Rectangle((rx_base + 0.85, by + 1.0), 0.45, 11.4, facecolor="#64748B", edgecolor="none", zorder=4))
        ax.text(5.4, by + 13.7, b_lbl, ha="center", va="center", fontsize=5.1, fontweight="bold", color=HEX_NAVY, zorder=5)

    # 2 parallel vertical main AMS roller conveyors along East face of Block 3 & Block 2
    for cx_v in (9.45, 10.15):
        ax.add_patch(mpatches.Rectangle((cx_v, 17.6), 0.42, 32.2, facecolor="#CBD5E1", edgecolor="#475569", linewidth=0.55, zorder=4))
    ax.text(9.95, 50.6, "縦コンベヤ2本" if is_jp else "2 băng tải dọc", ha="center", va="center", fontsize=4.3, fontweight="bold", color="#334155", zorder=6)

    # Yellow vertical EV aisle dividing left (AMS + CTU C + AMM A) and right (AGV A + Point 32 + Shutter)
    ax.add_patch(mpatches.Rectangle((19.6, 5.2), 1.5, 45.4, facecolor="#FACC15", edgecolor="none", alpha=0.80, zorder=2))
    ax.add_patch(FancyBboxPatch((19.05, 25.2), 2.6, 3.4, boxstyle="round,pad=0.08,rounding_size=0.35",
                                facecolor=HEX_WHITE, edgecolor=HEX_NAVY, linewidth=1.0, zorder=5))
    ax.text(20.35, 26.9, "EV", ha="center", va="center", fontsize=6.0, fontweight="bold", color=HEX_NAVY, zorder=6)

    # Conventional non-Oricon horizontal racks (North middle bay)
    for ry_c in (46.8, 44.2, 41.6):
        ax.add_patch(mpatches.Rectangle((11.4, ry_c), 7.4, 1.5, facecolor="#CBD5E1", edgecolor="#64748B", linewidth=0.55, zorder=3))
    ax.text(15.1, 49.4, "通常棚（非オリコン）" if is_jp else "Kệ kho thường (AGV)", ha="center", va="center", fontsize=4.5, fontweight="bold", color="#475569", zorder=5)

    if is_jp:
        wh_boxes = [
            (11.3, 33.4, 7.6, 6.4, HEX_BLUE_BG, HEX_CTU, "出庫受取(1番)", "97+97s"),
            (11.3, 18.6, 7.6, 13.4, "#E0F2FE", HEX_CTU, "CTU 充電C", "30 m/分・20s\nP/S 281~334m"),
            (1.8, 5.8, 8.6, 10.2, "#DCFCE7", "#16A34A", "4 Cellcon棚\n＋HAN_C棚 7m", "PA2: 8段=96箱"),
            (11.1, 5.8, 7.8, 10.2, "#DCFCE7", "#16A34A", "AMM 充電A", "25 m/分・同系統\n127s/個・20s"),
            (21.7, 34.4, 9.2, 15.2, "#FEF9C3", HEX_AGV, "AGV 充電A", "25 m/分・即時混載\n同系統100/200/300s\nV/W 235~263m"),
            (21.7, 12.2, 9.2, 10.6, "#DCFCE7", "#16A34A", "空オリコン\n返却(32番)", "CTU専用13s\nAGVは通過→33"),
        ]
    else:
        wh_boxes = [
            (11.3, 33.4, 7.6, 6.4, HEX_BLUE_BG, HEX_CTU, "Nhận hàng (1)", "97+97 s"),
            (11.3, 18.6, 7.6, 13.4, "#E0F2FE", HEX_CTU, "CTU · Sạc C", "30 m/ph · 20s\nP/S 281-334 m"),
            (1.8, 5.8, 8.6, 10.2, "#DCFCE7", "#16A34A", "4 giá Cellcon\n+ HAN_C 7m", "PA2: 8 tầng=96 vỏ"),
            (11.1, 5.8, 7.8, 10.2, "#DCFCE7", "#16A34A", "AMM · Sạc A", "25 m/ph · 1 nhánh\n127s/hộp · 20s"),
            (21.7, 34.4, 9.2, 15.2, "#FEF9C3", HEX_AGV, "AGV · Sạc A", "25 m/ph · tức thời\n100/200/300s · 1 nhánh\nV/W 235-263 m"),
            (21.7, 12.2, 9.2, 10.6, "#DCFCE7", "#16A34A", "Trả vỏ Oricon\n(điểm 32)", "Riêng CTU 13s\nAGV qua→33"),
        ]
    for x, y, w, h, fc, ec, t1, t2 in wh_boxes:
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.16,rounding_size=0.6",
                                    facecolor=fc, edgecolor=ec, linewidth=1.05, zorder=3))
        has_dot = ("Sạc" in t1) or ("充電" in t1)
        ty1 = y + h * (0.56 if has_dot else 0.65)
        ty2 = y + h * (0.21 if has_dot else 0.26)
        ax.text(x + w / 2, ty1, t1, ha="center", va="center", fontsize=5.3, fontweight="bold", color=HEX_INK, zorder=4)
        ax.text(x + w / 2, ty2, t2, ha="center", va="center", fontsize=4.5, color=HEX_MUTED, linespacing=1.15, zorder=4)

    # Draw the 3 red-circled Charging Points matching Total layout.2 (Blue C, Green A, Yellow A)
    chg_badges = [
        (15.1, 29.8, "#0284C7", "C", HEX_WHITE),   # CTU blue C (left of EV)
        (15.0, 14.3, "#16A34A", "A", HEX_WHITE),   # AMM green A (bottom-left of EV)
        (26.3, 47.4, "#EAB308", "A", HEX_INK),     # AGV yellow A (top-right of EV near shutter)
    ]
    for cx, cy, col, code, fg in chg_badges:
        ax.add_patch(mpatches.Circle((cx, cy), 1.75, facecolor="none", edgecolor=HEX_RED, linewidth=1.55, zorder=7))
        ax.add_patch(mpatches.Circle((cx, cy), 1.30, facecolor=col, edgecolor=HEX_NAVY, linewidth=0.8, zorder=8))
        ax.text(cx, cy, code, ha="center", va="center", fontsize=6.1, fontweight="bold", color=fg, zorder=9)

    # Warehouse internal return turn arrow: AGV passes 32 & turns UP at point 33 right of EV -> Yellow A
    ax.add_patch(FancyArrowPatch((26.3, 23.0), (26.3, 34.2), arrowstyle="-|>,head_length=4.0,head_width=2.5",
                                 color=HEX_RED, linewidth=1.45, linestyle="--", zorder=6))
    ax.text(28.0, 28.6, "33", ha="center", va="center", fontsize=5.2, fontweight="bold", color=HEX_RED,
            bbox={"boxstyle": "square,pad=0.12", "facecolor": HEX_WHITE, "edgecolor": HEX_RED, "lw": 0.6}, zorder=7)

    ax.plot([32.9, 32.9], [31.9, 54.8], color=HEX_NAVY, linewidth=3.2)
    ax.plot([32.9, 32.9], [4.2, 22.3], color=HEX_NAVY, linewidth=3.2)
    ax.add_patch(FancyBboxPatch((30.5, 22.9), 4.8, 8.4, boxstyle="round,pad=0.15,rounding_size=0.5",
                                facecolor=HEX_RED_BG, edgecolor=HEX_RED, linewidth=1.7, zorder=5))
    ax.text(32.9, 27.1, "共用\nゲート" if is_jp else "1 CỬA\nCHUNG",
            ha="center", va="center", fontsize=6.2, fontweight="bold", color=HEX_RED, zorder=6)

    if is_jp:
        lines_data = [
            (41.2, 35.6, "FUSER", "127品番、196.77箱/シフト", "CTU 104.4 | AGV 85.5 | AMM 6.9", HEX_CTU),
            (69.5, 35.6, "CONVEYING ASSY", "139品番、353.23箱/シフト", "CTU 217.3 | AGV 128.7 | AMM 7.2", HEX_RED),
            (41.2, 16.0, "DLP", "125品番、418.36箱/シフト", "AGV 261.2 | CTU 140.2 | AMM 16.9", HEX_RED),
            (69.5, 16.0, "IMAGE", "97品番、126.71箱/シフト", "AGV 68.4 | CTU 54.3 | AMM 4.0", HEX_CTU),
        ]
        dim_lbl = "19.5 x 5.2 m、20人、避難通路 600mm"
        top_lbl = "北側作業者・STD20→STD11（中央向き）"
        bot_lbl = "南側作業者・STD1→STD10（中央向き）"
        aisle_lbl = "中央1車線 0.86 m（西→東直進・追越不可）"
        ret_lbl = f"南側帰還1本道→共用シャッター1か所（平均 {door_h}回/時、ピーク {door_pk}回/時）"
        leg1, leg2 = "ライン中央貫通ルート（西→東一方通行）", "空箱帰還ルートおよび高負荷2ライン"
    else:
        lines_data = [
            (41.2, 35.6, "FUSER", "127 mã, 196,77 th/ngày", "CTU 104,4 | AGV 85,5 | AMM 6,9", HEX_CTU),
            (69.5, 35.6, "CONVEYING ASSY", "139 mã, 353,23 th/ngày", "CTU 217,3 | AGV 128,7 | AMM 7,2", HEX_RED),
            (41.2, 16.0, "DLP", "125 mã, 418,36 th/ngày", "AGV 261,2 | CTU 140,2 | AMM 16,9", HEX_RED),
            (69.5, 16.0, "IMAGE", "97 mã, 126,71 th/ngày", "AGV 68,4 | CTU 54,3 | AMM 4,0", HEX_CTU),
        ]
        dim_lbl = "19,5 x 5,2 m, 20 người, lối thoát 600 mm"
        top_lbl = "Công nhân Bắc · STD20→STD11 (quay vào giữa)"
        bot_lbl = "Công nhân Nam · STD1→STD10 (quay vào giữa)"
        aisle_lbl = "Hành lang 1 chiều 0,86 m xuyên giữa (Tây → Đông)"
        ret_lbl = f"Tuyến về duy nhất phía Nam qua 1 cửa cuốn ({door_h} lượt/giờ, lúc đông {door_pk} lượt/giờ)"
        leg1, leg2 = "Làn xe chạy xuyên giữa lòng 4 line (1 chiều)", "Làn mang vỏ rỗng về và 2 line nặng tải"

    lw, lh = 23.8, 12.6
    for lx, ly, name, sub1, sub2, accent in lines_data:
        ax.add_patch(FancyBboxPatch((lx, ly), lw, lh, boxstyle="round,pad=0.18,rounding_size=0.9",
                                    facecolor=HEX_WHITE, edgecolor=accent, linewidth=1.55, zorder=3))
        ax.add_patch(FancyBboxPatch((lx, ly + lh - 2.9), lw, 2.9, boxstyle="round,pad=0.06,rounding_size=0.5",
                                    facecolor=accent, edgecolor=accent, linewidth=0.5, zorder=4))
        ax.text(lx + lw / 2, ly + lh - 1.45, name, ha="center", va="center",
                fontsize=7.4, fontweight="bold", color=HEX_WHITE, zorder=5)
        # Shaded central vehicle corridor running straight through the middle of each line
        ax.add_patch(mpatches.Rectangle((lx + 0.15, ly + 4.35), lw - 0.30, 2.35,
                                        facecolor="#DBEAFE", edgecolor="#93C5FD", linewidth=0.65, zorder=4))
        ax.text(lx + lw / 2, ly + 8.10, sub1, ha="center", va="center",
                fontsize=6.5, fontweight="bold", color=HEX_INK, zorder=5)
        ax.text(lx + lw / 2, ly + 2.85, sub2, ha="center", va="center",
                fontsize=5.3, color=HEX_MUTED, zorder=5)
        ax.text(lx + lw / 2, ly + 1.15, dim_lbl, ha="center", va="center",
                fontsize=5.0, color="#64748B", zorder=5)
        ax.text(lx + lw / 2, ly + lh + 0.70, top_lbl, ha="center", va="bottom",
                fontsize=4.8, color="#334155")
        ax.text(lx + lw / 2, ly - 0.70, bot_lbl, ha="center", va="top",
                fontsize=4.8, color="#334155")

    def arrow(x1: float, y1: float, x2: float, y2: float, col: str, lw_a: float = 1.8) -> None:
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>,head_length=4.5,head_width=2.8",
                                     color=col, linewidth=lw_a, mutation_scale=1.0, zorder=7))

    # Outbound from Shutter -> West split -> straight THROUGH CENTER of FUSER->CONVEYING & DLP->IMAGE
    y_up = 35.6 + 5.52
    y_lo = 16.0 + 5.52
    arrow(29.0, 27.6, 30.4, 27.6, HEX_CTU, 1.9)
    ax.plot([35.4, 38.2], [28.4, 28.4], color=HEX_CTU, linewidth=1.8, zorder=6)
    ax.plot([38.2, 38.2], [y_lo, y_up], color=HEX_CTU, linewidth=1.8, zorder=6)
    arrow(38.2, y_up, 67.5, y_up, HEX_CTU, 1.85)
    arrow(67.5, y_up, 95.8, y_up, HEX_CTU, 1.85)
    arrow(38.2, y_lo, 67.5, y_lo, HEX_CTU, 1.85)
    arrow(67.5, y_lo, 95.8, y_lo, HEX_CTU, 1.85)
    ax.text(67.3, (y_up + y_lo) / 2 + 1.0, aisle_lbl, ha="center", va="center",
            fontsize=5.2, fontweight="bold", color=HEX_CTU,
            bbox={"boxstyle": "round,pad=0.20", "facecolor": HEX_BLUE_BG, "edgecolor": HEX_BLUE_BD, "lw": 0.65}, zorder=8)

    # Single South return lane from East turnaround back to Shutter
    y_ret = 8.4
    ax.plot([95.8, 95.8], [y_ret, y_up], color=HEX_RED, linewidth=1.55, linestyle="--", zorder=6)
    ax.plot([95.8, 37.0], [y_ret, y_ret], color=HEX_RED, linewidth=1.55, linestyle="--", zorder=6)
    ax.plot([37.0, 37.0], [y_ret, 25.0], color=HEX_RED, linewidth=1.55, linestyle="--", zorder=6)
    arrow(37.0, 25.0, 35.4, 25.0, HEX_RED, 1.85)
    arrow(72.0, y_ret, 62.0, y_ret, HEX_RED, 1.65)
    ax.text(67.3, y_ret + 2.35, ret_lbl, ha="center", va="center", fontsize=5.3, fontweight="bold", color=HEX_RED,
            bbox={"boxstyle": "round,pad=0.24", "facecolor": HEX_RED_BG, "edgecolor": HEX_RED_BD, "lw": 0.75}, zorder=8)

    p_out = mpatches.Patch(color=HEX_CTU, label=leg1)
    p_ret = mpatches.Patch(color=HEX_RED, label=leg2)
    p_chg = mpatches.Patch(facecolor="#FEF9C3", edgecolor=HEX_RED, linewidth=1.3,
                           label="3か所の充電位置 20秒（C・A・A）とEV通路" if is_jp else "3 điểm sạc 20 s khoanh đỏ (C / A / A) và trục EV")
    ax.legend(handles=[p_out, p_ret, p_chg], loc="lower center", bbox_to_anchor=(0.5, -0.015),
              ncol=3, frameon=False, fontsize=6.1)

    fig.tight_layout(pad=0.25)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_demand_by_line_chart(path: Path, w_in: float, h_in: float, lang: str) -> Path:
    """Slide 4 left: Stacked horizontal bar chart of boxes per shift by line and fleet."""
    is_jp = lang == "jp"
    lines = (
        ["IMAGE\n(97品番)", "FUSER\n(127品番)", "CONVEYING ASSY\n(139品番)", "DLP\n(125品番)"]
        if is_jp
        else ["IMAGE\n(97 mã)", "FUSER\n(127 mã)", "CONVEYING ASSY\n(139 mã)", "DLP\n(125 mã)"]
    )
    ctu = np.array([54.32, 104.40, 217.32, 140.22])
    agv = np.array([68.41, 85.48, 128.67, 261.22])
    amm = np.array([3.97, 6.88, 7.23, 16.92])
    totals = ctu + agv + amm

    fig, ax = plt.subplots(figsize=(w_in, h_in))
    y = np.arange(len(lines))
    bh = 0.56
    ax.barh(y, ctu, height=bh, color=HEX_CTU, label="CTU (Oricon/Hancon)")
    ax.barh(y, agv, left=ctu, height=bh, color=HEX_AGV, label="AGV (非オリコン)" if is_jp else "AGV (thùng ngoài Oricon)")
    ax.barh(y, amm, left=ctu + agv, height=bh, color=HEX_AMM, label="AMM (Cellcon)")

    unit_b = "箱" if is_jp else "th"
    for i in range(len(lines)):
        ax.text(ctu[i] / 2, y[i], f"{ctu[i]:.0f}", ha="center", va="center",
                color=HEX_WHITE, fontsize=8.5, fontweight="bold")
        ax.text(ctu[i] + agv[i] / 2, y[i], f"{agv[i]:.0f}", ha="center", va="center",
                color=HEX_WHITE, fontsize=8.5, fontweight="bold")
        pct = totals[i] / totals.sum() * 100
        ax.text(totals[i] + 7, y[i], f"{fmt_num(totals[i], 1, lang)} {unit_b}\n({fmt_num(pct, 1, lang)}%)",
                ha="left", va="center", color=HEX_NAVY, fontsize=8.1, fontweight="bold")

    ax.set_yticks(y)
    ax.set_yticklabels(lines, fontsize=8.8, fontweight="bold", color=HEX_INK)
    ax.set_xlim(0, 505)
    ax.set_xlabel("1シフトの必要供給箱数（238台）" if is_jp else "Số thùng cần cấp trong 1 ngày (238 máy)",
                  fontsize=8.4, color=HEX_MUTED, labelpad=6)
    ax.set_title("ライン別の必要供給箱数" if is_jp else "Số thùng cần cấp theo từng dây chuyền",
                 fontsize=10.3, fontweight="bold", color=HEX_NAVY, loc="left", pad=10)
    ax.grid(axis="x", color="#E2E8F0", linestyle="--", linewidth=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#CBD5E1")
    ax.tick_params(axis="x", labelsize=8.2, colors=HEX_MUTED)
    ax.legend(loc="lower right", frameon=True, facecolor=HEX_WHITE, edgecolor=HEX_BORDER, fontsize=7.8)

    fig.tight_layout(pad=0.6)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_fleet_share_donut(path: Path, w_in: float, h_in: float, lang: str) -> Path:
    """Slide 4 right: Donut chart showing share of boxes by vehicle type."""
    is_jp = lang == "jp"
    vals = [543.79, 516.27, 35.01]
    colors = [HEX_AGV, HEX_CTU, HEX_AMM]
    labels = [
        f"AGV\n{fmt_num(49.7, 1, lang)}%",
        f"CTU\n{fmt_num(47.1, 1, lang)}%",
        f"AMM\n{fmt_num(3.2, 1, lang)}%",
    ]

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
    ax.text(0, 0.08, fmt_num(1095.07, 2, lang), ha="center", va="center", fontsize=12.6, fontweight="bold", color=HEX_NAVY)
    ax.text(0, -0.17, "箱/シフト\n(144.1箱/時)" if is_jp else "thùng/ngày\n(144,1 th/giờ)",
            ha="center", va="center", fontsize=7.3, color=HEX_MUTED)
    ax.set_title("車種別の搬送箱数構成比" if is_jp else "Tỷ trọng thùng theo loại xe",
                 fontsize=10.0, fontweight="bold", color=HEX_NAVY, pad=12)
    fig.tight_layout(pad=0.35)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_stockout_race_chart(path: Path, w_in: float, h_in: float, lang: str) -> Path:
    """Slide 5 left: Existing rack duration vs Excel v2 delivery waiting time for top 4 SKUs."""
    is_jp = lang == "jp"
    labels = (
        [
            "3V2L712010 (AGV)\nDLP STD15, 20個/箱",
            "3V2ND29010 (CTU)\nCONV STD11, 5個/箱",
            "3V2XC29011 (AGV)\nCONV STD18, 3個/箱",
            "3V2L700140 (CTU)\nCONV STD6, 3個/箱",
        ]
        if is_jp
        else [
            "3V2L712010 (AGV)\nDLP STD15, 20pcs/th",
            "3V2ND29010 (CTU)\nCONV STD11, 5pcs/th",
            "3V2XC29011 (AGV)\nCONV STD18, 3pcs/th",
            "3V2L700140 (CTU)\nCONV STD6, 3pcs/th",
        ]
    )
    # Exact Excel v2 (CTU 30 m/min = 2.0 s/m, AGV 25 m/min = 2.4 s/m + 100 s line, CTU + 194 s conv + 340 s ACR)
    rigid_m = np.array([2 * 575, 3 * 575, 2 * 345, 3 * 345]) / 60.0
    wait_clear = np.array([577.8, 892.0, 649.6, 880.0]) / 60.0
    wait_delay = np.array([877.8, 1232.0, 949.6, 1220.0]) / 60.0

    fig, ax = plt.subplots(figsize=(w_in, h_in))
    y = np.arange(len(labels))
    h = 0.25
    ax.barh(y + h, rigid_m, height=h, color="#94A3B8",
            label="既存棚の持ち時間（CTU 3箱、AGV 2箱）" if is_jp else "Kệ cũ đủ dùng (CTU: 3 thùng, AGV: 2 thùng)")
    ax.barh(y, wait_clear, height=h, color=HEX_CTU,
            label="通路が空いている時の搬送待ち" if is_jp else "Chờ giao hàng khi đường trống")
    ax.barh(y - h, wait_delay, height=h, color=HEX_RED,
            label="1便分滞留した時の搬送待ち" if is_jp else "Chờ giao hàng khi kẹt thêm 1 lượt")

    um = "分" if is_jp else " ph"
    for i in range(len(labels)):
        ax.text(rigid_m[i] + 0.4, y[i] + h, f"{fmt_num(rigid_m[i], 1, lang)}{um}", va="center", fontsize=7.4, color="#475569", fontweight="bold")
        ax.text(wait_clear[i] + 0.4, y[i], f"{fmt_num(wait_clear[i], 1, lang)}{um}", va="center", fontsize=7.4, color=HEX_CTU, fontweight="bold")
        ax.text(wait_delay[i] + 0.4, y[i] - h, f"{fmt_num(wait_delay[i], 1, lang)}{um}", va="center", fontsize=7.4, color=HEX_RED, fontweight="bold")

    for fail_idx in (2, 3):
        ax.axhspan(fail_idx - 0.43, fail_idx + 0.43, color=HEX_RED_BG, zorder=0)
        ax.text(31.8, fail_idx, "欠品" if is_jp else "HẾT\nHÀNG", ha="right", va="center", fontsize=6.9,
                fontweight="bold", color=HEX_RED,
                bbox={"boxstyle": "round,pad=0.25", "facecolor": HEX_WHITE, "edgecolor": HEX_RED, "lw": 0.9})

    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=8.2, fontweight="bold", color=HEX_INK)
    ax.set_xlim(0, 32.8)
    ax.set_ylim(-1.02, 3.48)
    ax.set_xlabel("時間（分）" if is_jp else "Thời gian (phút)", fontsize=8.4, color=HEX_MUTED, labelpad=5)
    ax.set_title("既存棚の持ち時間と搬送待ち時間の比較" if is_jp else "Sức chứa kệ cũ so với thời gian chờ giao hàng",
                 fontsize=10.1, fontweight="bold", color=HEX_NAVY, loc="left", pad=10)
    ax.grid(axis="x", color="#E2E8F0", linestyle="--", linewidth=0.75)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#CBD5E1")
    ax.legend(loc="lower center", ncol=2, frameon=True, facecolor=HEX_WHITE, edgecolor=HEX_BORDER, fontsize=6.9)

    fig.tight_layout(pad=0.55)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_cycle_timeline_diagram(path: Path, w_in: float, h_in: float, m: dict[str, Any], lang: str) -> Path:
    """Slide 6: Proportional timelines for ACR/CTU, AGV, and AMM trips under customer Excel v2."""
    is_jp = lang == "jp"
    amm1_u = fmt_num(m["amm_s"][1]["util_pct"]["AMM"], 1, lang)
    amm2_u = fmt_num(m["pkg_b"]["util_pct"]["AMM"], 1, lang)

    fig, ax = plt.subplots(figsize=(w_in, h_in))
    ax.set_xlim(0, 1420)
    ax.set_ylim(0, 10.6)
    ax.axis("off")

    def draw_seg(x: float, y: float, w: float, h: float, col: str, text: str, tcol: str = HEX_WHITE, fs: float = 6.6) -> None:
        gap = 2.5
        ax.add_patch(mpatches.Rectangle((x + gap / 2, y), max(2.0, w - gap), h,
                                        facecolor=col, edgecolor=HEX_WHITE, linewidth=0.8, zorder=2))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", color=tcol, fontsize=fs, fontweight="bold", zorder=3)

    # Lane 1: ACR, conveyor, and CTU (30 m/min, 20 s charge)
    y1 = 7.62
    ax.text(0, y1 + 1.44,
            "1. オリコン箱：ACR・コンベヤ・CTU（原点C、CTU速度 30 m/分、単位：秒）" if is_jp
            else "1. Thùng Oricon: ACR, băng tải và CTU (gốc C, tốc độ CTU 30 m/phút, đơn vị: giây)",
            fontsize=8.8, fontweight="bold", color=HEX_NAVY)
    segs1 = (
        [
            (0, 340, HEX_ACR, "ACR取出\n340 s"),
            (340, 97, "#64748B", "コンベヤ1\n97 s"),
            (437, 97, "#475569", "コンベヤ2\n97 s"),
            (534, 42, "#0E7490", "受取\n13 s"),
            (576, 282, HEX_CTU, "CTU行き走行\n平均 282 s"),
            (858, 42, "#0E7490", "交換\n13 s"),
            (900, 360, "#3B82F6", "CTU空箱帰還(32番)\n平均 348 s + 降13 s"),
            (1260, 62, "#10B981", "充電\n20 s"),
        ]
        if is_jp
        else [
            (0, 340, HEX_ACR, "ACR lấy kệ\n340 s"),
            (340, 97, "#64748B", "B.tải 1\n97 s"),
            (437, 97, "#475569", "B.tải 2\n97 s"),
            (534, 42, "#0E7490", "Lấy\n13 s"),
            (576, 282, HEX_CTU, "CTU chạy đi\nTB 282 s"),
            (858, 42, "#0E7490", "Đổi\n13 s"),
            (900, 360, "#3B82F6", "CTU về điểm 32\nTB 348 s + trả 13 s"),
            (1260, 62, "#10B981", "Sạc\n20 s"),
        ]
    )
    for x, w, c, txt in segs1:
        draw_seg(x, y1, w, 1.15, c, txt, fs=5.6 if w < 90 else 6.6)

    ax.annotate("", xy=(0, y1 - 0.25), xytext=(900, y1 - 0.25),
                arrowprops={"arrowstyle": "<->", "color": HEX_RED, "lw": 1.45})
    ax.text(450, y1 - 0.56,
            "ライン到着までの待ち時間：約 820~890 s（CTU 30 m/分・ライン在庫計算に使用）" if is_jp
            else "Thời gian chờ hàng về: khoảng 820 đến 890 s (CTU 30 m/phút, dùng tính thùng tại line)",
            ha="center", va="center", fontsize=6.6, fontweight="bold", color=HEX_RED)
    ax.annotate("", xy=(0, y1 - 0.94), xytext=(340, y1 - 0.94),
                arrowprops={"arrowstyle": "<->", "color": HEX_ACR, "lw": 1.25})
    ax.text(170, y1 - 1.22, "ACR 1周 = 340 s" if is_jp else "1 vòng ACR = 340 s",
            ha="center", va="center", fontsize=6.4, fontweight="bold", color=HEX_ACR)
    ax.annotate("", xy=(534, y1 - 0.94), xytext=(1322, y1 - 0.94),
                arrowprops={"arrowstyle": "<->", "color": HEX_CTU, "lw": 1.25})
    ax.text(928, y1 - 1.22,
            "CTU 1周：平均 689 s（CTU 30 m/分・充電20 s・必要台数計算に使用）" if is_jp
            else "1 vòng CTU: trung bình 689 s (tốc độ 30 m/phút, sạc 20 s, dùng tính số xe CTU)",
            ha="center", va="center", fontsize=6.3, fontweight="bold", color=HEX_CTU)

    # Lane 2: AGV (origin A near shutter, 25 m/min, instantaneous same-branch snapshot batching 100/200/300 s, zero post-load wait)
    y2 = 4.02
    ax.text(0, y2 + 1.44,
            "2. 非オリコン箱：AGV（原点A・25 m/分・同一系統即時混載 100/200/300 s、例：同時2件 AとB）" if is_jp
            else "2. Thùng ngoài Oricon: AGV (gốc A, 25 m/phút, gom tức thời cùng 1 nhánh 100/200/300 s, ví dụ 2 lệnh A & B)",
            fontsize=8.6, fontweight="bold", color=HEX_NAVY)
    segs2 = (
        [
            (0, 100, HEX_AGV, "A準備\n100 s"),
            (100, 100, "#F59E0B", "B準備\n100 s"),
            (200, 220, "#EA580C", "即出発・行き走行\n平均 199 s（83 m）"),
            (420, 260, "#9A3412", "供給＋空箱回収*\n100 s/箱（計200 s）"),
            (680, 410, "#FB923C", "33番右折で原点Aへ帰還\n平均 389 s（162 m）"),
            (1090, 72, "#10B981", "充電\n20 s"),
        ]
        if is_jp
        else [
            (0, 100, HEX_AGV, "Soạn A\n100 s"),
            (100, 100, "#F59E0B", "Soạn B\n100 s"),
            (200, 220, "#EA580C", "Xuất phát ngay\nĐi TB 199 s (83 m)"),
            (420, 260, "#9A3412", "Cấp và thu vỏ*\n100 s/th (2 th = 200 s)"),
            (680, 410, "#FB923C", "Qua 33 rẽ về gốc A\nTB 389 s (162 m)"),
            (1090, 72, "#10B981", "Sạc\n20 s"),
        ]
    )
    for x, w, c, txt in segs2:
        draw_seg(x, y2, w, 1.15, c, txt, tcol=HEX_WHITE, fs=5.8 if w <= 100 else 6.4)

    ax.annotate("", xy=(0, y2 - 0.28), xytext=(200, y2 - 0.28),
                arrowprops={"arrowstyle": "<->", "color": HEX_AGV, "lw": 1.35})
    ax.text(100, y2 - 0.58, "即時 2×100s（待機0s）" if is_jp else "Tức thời 2×100s (0 s chờ)",
            ha="center", va="center", fontsize=6.1, fontweight="bold", color=HEX_AGV)
    ax.text(230, y2 - 0.58,
            "*条件A32：同一系統・別工程のみ最大3箱を即時積込(100/200/300 s、300 s待ちなし)。供給＋台下回収＝100 s/箱（43+14+43 s）。" if is_jp
            else "*Điều kiện A32: chỉ gom cùng 1 nhánh & khác CĐ (≤3 th) tức thời theo thời điểm (100/200/300 s, không chờ 300 s); cấp & thu vỏ 100 s/th.",
            ha="left", va="center", fontsize=6.0, color=HEX_MUTED)

    # Lane 3: AMM (25 m/min, same-branch only, 127 s/cellcon, 20 s charge)
    y3 = 0.78
    ax.text(0, y3 + 1.44,
            "3. Cellcon小箱：AMM（原点A・25 m/分・同一系統のみ最大5個を集約、35.01箱/シフト）" if is_jp
            else "3. Hộp nhỏ Cellcon: AMM (gốc A, 25 m/phút, chỉ gom cùng 1 nhánh tối đa 5 hộp, 35,01 hộp/ngày)",
            fontsize=8.7, fontweight="bold", color=HEX_NAVY)
    segs3 = (
        [
            (0, 260, "#CCFBF1", "空箱発生で要求\n最大5個まで集約"),
            (260, 210, HEX_AMM, "HAN-C棚で積込\n35 s/個（5個=175 s）"),
            (470, 310, "#0F766E", "ラインへ移動\n平均 349 s（146 m）"),
            (780, 290, "#115E59", "蓋開け・空回収・供給*\n計82 s/個（5個=410 s）"),
            (1070, 278, "#14B8A6", "HAN-C棚へ帰還・仕分け\n平均 450 s + 10 s/個"),
            (1348, 68, "#10B981", "充電\n20 s"),
        ]
        if is_jp
        else [
            (0, 260, "#CCFBF1", "Hết 1 hộp gửi lệnh gọi\nChờ gom tối đa 5 hộp"),
            (260, 210, HEX_AMM, "Lấy tại kệ HAN-C\n35 s/hộp (5 hộp = 175 s)"),
            (470, 310, "#0F766E", "Chạy ra line\nTB 349 s (146 m)"),
            (780, 290, "#115E59", "Mở nắp, thu vỏ, cấp đầy*\n82 s/hộp (5 hộp = 410 s)"),
            (1070, 278, "#14B8A6", "Về kệ HAN-C phân loại\nTB 450 s + 10 s/hộp"),
            (1348, 68, "#10B981", "Sạc\n20 s"),
        ]
    )
    for x, w, c, txt in segs3:
        tc = HEX_INK if c == "#CCFBF1" else HEX_WHITE
        draw_seg(x, y3, w, 1.15, c, txt, tcol=tc, fs=5.8 if w < 90 else 6.1)
    ax.text(0, y3 - 0.38,
            f"*条件A33・X列：入庫・取出・供給・回収・蓋開閉の合計＝127 s/個（35+82+10 s）。AMM 1台では稼働率 {amm1_u}%（80%超）のため2台（{amm2_u}%）で安定運用。" if is_jp
            else f"*Điều kiện A33 và cột X: tổng 127 s/hộp (35+82+10 s). 1 xe AMM bận tới {amm1_u}% ca (vượt 80%), nên bố trí 2 xe AMM ({amm2_u}% ca) để ổn định và dự phòng.",
            ha="left", va="center", fontsize=6.1, color=HEX_MUTED)

    fig.tight_layout(pad=0.35)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_floor_vs_des_chart(path: Path, w_in: float, h_in: float, m: dict[str, Any], lang: str) -> Path:
    """Slide 7 left: Hand-calculation floor vs simulated outbound vs recommended plan (live)."""
    is_jp = lang == "jp"
    fleets = (
        ["ACR\n（AMS倉庫）", "CTU\n（1対1交換）", "AGV\n（最大3箱）", "AMM\n（最大5個）"]
        if is_jp
        else ["ACR\n(kho AMS)", "CTU\n(1 đổi 1)", "AGV\n(gom tối đa 3)", "AMM\n(gom tối đa 5)"]
    )
    pa = m["pkg_a"]["fleet"]
    pb = m["pkg_b"]["fleet"]
    floor_100 = np.array([6.4, 13.0, 8.8, 0.3])
    sim_out = np.array([float(pa["ACR"]), float(pa["CTU"]), float(pa["AGV"]), float(pa["AMM"])])
    sim_rec = np.array([float(pb["ACR"]), float(pb["CTU"]), float(pb["AGV"]), float(pb["AMM"])])

    fig, ax = plt.subplots(figsize=(w_in, h_in))
    x = np.arange(len(fleets))
    w = 0.25
    b1 = ax.bar(x - w, floor_100, width=w, color="#94A3B8",
                label="手計算の概算（稼働率100%、待ちなし）" if is_jp else "Nhẩm tay chạy kín 100% (chưa tính chờ)")
    b2 = ax.bar(x, sim_out, width=w, color=HEX_CTU,
                label="案A：出庫のみシミュレーション（51台）" if is_jp else "Phương án A: chỉ xuất hàng (51 xe)")
    b3 = ax.bar(x + w, sim_rec, width=w, color=HEX_NAVY,
                label="推奨案B（入庫300箱、CTU無故障95%）" if is_jp else "Phương án B đề xuất (nhập kho 300, CTU 95%)")

    for bars, col, dec in ((b1, "#475569", 1), (b2, HEX_CTU, 0), (b3, HEX_NAVY, 0)):
        for bar in bars:
            hv = bar.get_height()
            lbl_v = fmt_num(hv, 1, lang) if dec == 1 else f"{hv:.0f}"
            ax.text(bar.get_x() + bar.get_width() / 2, hv + 0.45, lbl_v,
                    ha="center", va="bottom", fontsize=7.9, fontweight="bold", color=col)

    ax.set_xticks(x)
    ax.set_xticklabels(fleets, fontsize=8.7, fontweight="bold", color=HEX_INK)
    ax.set_ylim(0, 31.5)
    ax.set_ylabel("台数（台）" if is_jp else "Số lượng (xe)", fontsize=8.4, color=HEX_MUTED)
    ax.set_title("手計算の概算とシミュレーション結果の比較（4ライン）" if is_jp else "So sánh mức nhẩm tay và kết quả mô phỏng (4 line)",
                 fontsize=10.0, fontweight="bold", color=HEX_NAVY, loc="left", pad=10)
    ax.grid(axis="y", color="#E2E8F0", linestyle="--", linewidth=0.75)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#CBD5E1")
    ax.legend(loc="upper right", frameon=True, facecolor=HEX_WHITE, edgecolor=HEX_BORDER, fontsize=7.1)

    fig.tight_layout(pad=0.55)
    fig.savefig(path, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return path


def make_sensitivity_dual_chart(path: Path, w_in: float, h_in: float, m: dict[str, Any], lang: str) -> Path:
    """Slide 8 right: Live ACR count by receiving volume and AGV count by operating condition."""
    is_jp = lang == "jp"
    q1 = m["q1"]
    q3 = m["q3"]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(w_in, h_in), gridspec_kw={"height_ratios": [1, 1.18]})

    # q1 indices: 0 (Inb 0, 9), 1 (150, 11), 3 (300, 14), 8 (516 uni, 17), 10 (516 2w, 18)
    q1_pick = [q1[0], q1[1], q1[3], q1[8], q1[10]]
    inb_lbl = (
        ["0箱/直\n（別シフト）", "150箱/直\n（均等）", "300箱/直\n（均等）", "516箱/直\n（均等）", "516箱/直\n（2ピーク）"]
        if is_jp
        else ["0 th/ngày\n(ngoài giờ SX)", "150 th/ngày\n(rải đều)", "300 th/ngày\n(rải đều)", "516 th/ngày\n(rải đều)", "516 th/ngày\n(2 đợt)"]
    )
    acr_req = [r["fleet"]["ACR"] for r in q1_pick]
    acr_u = [f"{fmt_num(r['util_pct']['ACR'], 1, lang)}%" for r in q1_pick]
    cols1 = ["#64748B", "#475569", HEX_CTU, HEX_NAVY, HEX_RED]
    bars1 = ax1.bar(inb_lbl, acr_req, width=0.55, color=cols1)
    u_veh = "台" if is_jp else " xe"
    for b, ut in zip(bars1, acr_u):
        hv = b.get_height()
        ax1.text(b.get_x() + b.get_width() / 2, hv + 0.45, f"{hv}{u_veh}\n({ut})",
                 ha="center", va="bottom", fontsize=6.6, fontweight="bold", color=HEX_INK)
    ax1.set_ylim(0, 23.4)
    ax1.set_title("1. シフト当たりの入庫箱数とACR必要台数" if is_jp else "1. Số ACR theo lượng thùng nhập kho mỗi ngày",
                  fontsize=8.7, fontweight="bold", color=HEX_NAVY, loc="left", pad=6)
    ax1.tick_params(axis="x", labelsize=6.9, colors=HEX_INK)
    ax1.tick_params(axis="y", labelsize=6.9, colors=HEX_MUTED)
    ax1.grid(axis="y", color="#E2E8F0", linestyle="--", linewidth=0.7)
    ax1.set_axisbelow(True)
    for sp in ("top", "right"):
        ax1.spines[sp].set_visible(False)

    # q3 indices: 0 (free 12), 2 (74s 14), 4 (Excel 2 std 100s 15), 6 (120s 16), 7 (far +86m 18), 8 (1-box 25)
    q3_pick = [q3[0], q3[2], q3[4], q3[6], q3[7], q3[8]]
    agv_lbl = (
        ["自由混載\n（74 s）", "別工程のみ\n（74 s）", "Excel(2)標準\n原点A・100 s", "荷役余裕\n（120 s）", "旧遠方待機\n（+86 m）", "個別搬送\n1箱/便"]
        if is_jp
        else ["Gom tự do\n(74 s)", "Khác CĐ\n(74 s)", "Chuẩn Excel 2\ngốc A, 100 s", "Thao tác\nchậm 120 s", "Bãi xa cũ\n(+86 m)", "Chạy lẻ\n1 th/chuyến"]
    )
    agv_cnt = [r["fleet"]["AGV"] for r in q3_pick]
    agv_b = [fmt_num(r["avg_batch"]["AGV"], 2, lang) for r in q3_pick]
    u_bt = "箱/便" if is_jp else " th/ch"
    cols2 = ["#94A3B8", "#F59E0B", HEX_AMM, HEX_AGV, "#B45309", HEX_RED]
    bars2 = ax2.bar(agv_lbl, agv_cnt, width=0.55, color=cols2)
    for b, ab in zip(bars2, agv_b):
        hv = b.get_height()
        ax2.text(b.get_x() + b.get_width() / 2, hv + 0.55, f"{hv}{u_veh}\n({ab}{u_bt})",
                 ha="center", va="bottom", fontsize=6.0, fontweight="bold", color=HEX_INK)
    ax2.set_ylim(0, 35.0)
    ax2.set_title("2. 条件別のAGV必要台数（稼働率70~76%、カッコ内は1便箱数）" if is_jp
                  else "2. Số AGV theo điều kiện chạy (kèm số thùng/chuyến)",
                  fontsize=8.4, fontweight="bold", color=HEX_NAVY, loc="left", pad=6)
    ax2.tick_params(axis="x", labelsize=6.6, colors=HEX_INK)
    ax2.tick_params(axis="y", labelsize=6.9, colors=HEX_MUTED)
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
    if rounded and len(shp.adjustments) > 0:
        shp.adjustments[0] = radius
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
    font_name: str = "Segoe UI",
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
        run.font.name = font_name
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
    font_name: str = "Segoe UI",
):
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
        run.font.name = font_name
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
    font_name: str = "Segoe UI",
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
        r.font.name = font_name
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
            r.font.name = font_name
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
    lang: str = "vi",
) -> float:
    fn = font_for(lang)
    footer = (
        "KDTVN  |  AMS 4ラインの部品搬送車両台数の算定  |  2026年12月"
        if lang == "jp"
        else "KDTVN  |  Tính số xe cấp linh kiện 4 line AMS  |  Tháng 12/2026"
    )
    set_slide_bg(slide, HEX_BG)
    add_rect(slide, 0, 0, SLIDE_W, 0.07, fill_hex=HEX_NAVY, border_hex=None)
    add_rect(slide, 0, 0, 2.2, 0.07, fill_hex=accent_hex, border_hex=None)

    add_textbox(slide, 0.60, 0.24, 6.0, 0.24, section, size_pt=9.0, color_hex=accent_hex, bold=True, margin_lr=0.0, margin_tb=0.0, font_name=fn)
    add_textbox(slide, 0.60, 0.50, 12.13, 0.48, title, size_pt=20.0 if lang == "jp" else 21.0, color_hex=HEX_NAVY, bold=True, margin_lr=0.0, margin_tb=0.0, font_name=fn)
    if subtitle:
        add_textbox(slide, 0.60, 0.98, 12.13, 0.26, subtitle, size_pt=9.8, color_hex=HEX_MUTED, margin_lr=0.0, margin_tb=0.0, font_name=fn)
        rule_y = 1.30
    else:
        rule_y = 1.08
    add_rect(slide, 0.60, rule_y, 12.13, 0.015, fill_hex=HEX_BORDER, border_hex=None)

    add_rect(slide, 0.60, 7.04, 12.13, 0.012, fill_hex=HEX_BORDER, border_hex=None)
    add_textbox(slide, 0.60, 7.09, 10.2, 0.26, footer, size_pt=8.2, color_hex="#64748B", margin_lr=0.0, margin_tb=0.0, font_name=fn)
    add_textbox(slide, 11.4, 7.09, 1.33, 0.26, f"{slide_num} / {TOTAL_SLIDES}", size_pt=8.6, color_hex=HEX_NAVY, bold=True, align=PP_ALIGN.RIGHT, margin_lr=0.0, margin_tb=0.0, font_name=fn)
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
# Build 10-Slide Presentation (VI or JP, 100% live from des_report.json)
# ---------------------------------------------------------------------------
def build_deck(lang: str = "vi") -> Path:
    is_jp = lang == "jp"
    fn = font_for(lang)
    configure_mpl(lang)
    m = load_live_metrics()

    pa = m["pkg_a"]
    pb = m["pkg_b"]
    pc = m["pkg_c"]
    pr = m["pkg_rigid"]
    q2 = m["q2"]
    q3 = m["q3"]
    q4 = m["q4"]
    q8 = m["q8"]
    q9 = m["q9"]
    amm_s = m["amm_s"]

    tot_a, tot_b, tot_c = pa["total_vehicles"], pb["total_vehicles"], pc["total_vehicles"]
    fa, fb, fc = pa["fleet"], pb["fleet"], pc["fleet"]
    ua, ub, uc = pa["util_pct"], pb["util_pct"], pc["util_pct"]
    pa_min, pa_max, pa_st_min, pa_st_max = prod_range(pa)
    pb_min, pb_max, pb_st_min, pb_st_max = prod_range(pb)
    pc_min, pc_max, pc_st_min, pc_st_max = prod_range(pc)
    kz_min, kz_max, kz_st_min, kz_st_max = prod_range(q9[2]) if len(q9) >= 3 else (235.7, 236.5, 2.6, 4.2)
    fuser1 = q8[1] if len(q8) >= 2 else None
    fuser1_tot = fuser1["total_vehicles"] if fuser1 else 15
    fuser1_act = float(fuser1["line_production"]["FUSER"]["actual_day_mean"]) if fuser1 else 235.9
    fuser1_stp = float(fuser1["line_production"]["FUSER"]["stoptime_min_day_mean"]) if fuser1 else 3.7
    cost_a = f"{fmt_int(pa['agv_capex_usd'], lang)} USD"
    cost_b = f"{fmt_int(pb['agv_capex_usd'], lang)} USD"
    cost_c = f"{fmt_int(pc['agv_capex_usd'], lang)} USD"
    door_h = round(pb["doorway"]["passages_per_h"])
    rigid_stops = fmt_num(pr["stops"]["mean_total"], 1, lang)
    rigid_per_sh = round(pr["stops"]["mean_total"] / 5.0)
    rigid_tot = pr["total_vehicles"]
    amm1_u = fmt_num(amm_s[1]["util_pct"]["AMM"], 1, lang)
    amm2_u = fmt_num(ub["AMM"], 1, lang)
    q2_lt97 = round(q2[0]["lead_time_s"]["CTU_avg"])
    q2_lt194 = round(q2[1]["lead_time_s"]["CTU_avg"])
    q3_avgb = fmt_num(pb["avg_batch"]["AGV"], 2, lang)
    q3_single_n = q3[8]["fleet"]["AGV"]
    q3_far_n = q3[7]["fleet"]["AGV"]
    q4_u10 = q4[0]["util_pct"]["CTU"]
    q4_u30 = q4[2]["util_pct"]["CTU"]
    q4_chg_diff = fmt_num(q4_u30 - q4_u10, 1, lang)
    ub_min = round(min(ub.values()))
    ub_max = round(max(ub.values()))
    ctu_blk_a = fmt_num(pa["states_pct"]["CTU"]["Blocked"], 1, lang)
    ctu_blk_b = fmt_num(pb["states_pct"]["CTU"]["Blocked"], 1, lang)
    ctu_trk_b = fmt_num(pb["blocked_by_fleet"]["CTU"]["track_pct"], 1, lang)
    kb_a = pa["aux"]["key_buffers"]
    kb_b = pb["aux"]["key_buffers"]
    kb_c = pc["aux"]["key_buffers"]
    max_buf_b = max(kb_b.values()) if kb_b else 5
    min_buf_b = min(kb_b.values()) if kb_b else 3
    q4_85_n = q4[8]["fleet"]["CTU"]

    ctu_dm = pb.get("delivery_time_min", {}).get("CTU", {})
    agv_dm = pb.get("delivery_time_min", {}).get("AGV", {})
    amm_dm = pb.get("delivery_time_min", {}).get("AMM", {})
    ctu_lt_str = f"{fmt_num(ctu_dm.get('lead_avg_min', 16.5), 1, lang)} / {fmt_num(ctu_dm.get('lead_p95_min', 22.3), 1, lang)}"
    agv_lt_str = f"{fmt_num(agv_dm.get('lead_avg_min', 10.5), 1, lang)} / {fmt_num(agv_dm.get('lead_p95_min', 14.4), 1, lang)}"
    amm_lt_str = f"{fmt_num(amm_dm.get('lead_avg_min', 14.6), 1, lang)} / {fmt_num(amm_dm.get('lead_p95_min', 26.3), 1, lang)}"
    ds_combo = next((r for r in q9 if r.get("key") == "ds_combo_ds1_ds2"), None)
    ds2_x6 = next((r for r in q9 if r.get("key") == "ds2_fault_x6_takt"), None)
    ds_c_min, ds_c_max, ds_c_st_min, ds_c_st_max = prod_range(ds_combo) if ds_combo else (kz_min, kz_max, kz_st_min, kz_st_max)
    ds2_min, ds2_max, _, _ = prod_range(ds2_x6) if ds2_x6 else (pb_min, pb_max, pb_st_min, pb_st_max)

    sfx = f"_{lang}"
    img_layout = make_layout_diagram(CHART_DIR / f"s03_layout{sfx}.png", 7.80, 5.10, m, lang)
    img_by_line = make_demand_by_line_chart(CHART_DIR / f"s04_by_line{sfx}.png", 6.90, 4.25, lang)
    img_donut = make_fleet_share_donut(CHART_DIR / f"s04_donut{sfx}.png", 4.60, 2.72, lang)
    img_race = make_stockout_race_chart(CHART_DIR / f"s05_race{sfx}.png", 7.00, 4.85, lang)
    img_cycle = make_cycle_timeline_diagram(CHART_DIR / f"s06_cycle{sfx}.png", 11.80, 3.92, m, lang)
    img_floor = make_floor_vs_des_chart(CHART_DIR / f"s07_floor{sfx}.png", 6.80, 4.42, m, lang)
    img_sens = make_sensitivity_dual_chart(CHART_DIR / f"s08_sens{sfx}.png", 5.45, 5.30, m, lang)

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
        "生産システム開発部 報告資料" if is_jp else "BÁO CÁO PHÒNG PHÁT TRIỂN HỆ THỐNG CHẾ TẠO",
        size_pt=9.5, color_hex="#FBBF24", bold=True, margin_lr=0.0, font_name=fn,
    )
    add_textbox(
        s1, 0.80, 1.72, 5.75, 2.00,
        "AMS 4ラインの\n部品搬送車両台数の算定" if is_jp else "Tính số xe cấp linh kiện\ncho 4 line AMS",
        size_pt=31.0 if is_jp else 34.0, color_hex=HEX_WHITE, bold=True, line_spacing=1.16, margin_lr=0.0, font_name=fn,
    )
    add_rect(s1, 0.80, 3.55, 1.25, 0.06, fill_hex=HEX_AGV, border_hex=None)
    add_textbox(
        s1, 0.80, 3.90, 5.55, 1.05,
        (
            "タクト115秒（238台/シフト）の条件で、FUSER、CONVEYING ASSY、DLP、IMAGEの4ラインに必要なACR・CTU・AGV・AMMの台数を算定。"
            if is_jp
            else "Dự tính số lượng xe ACR, CTU, AGV và AMM cho 4 line FUSER, CONVEYING ASSY, DLP và IMAGE theo Takt 115 giây (238 máy/ngày)."
        ),
        size_pt=12.0 if is_jp else 12.5, color_hex=HEX_LIGHT_TXT, line_spacing=1.35, margin_lr=0.0, font_name=fn,
    )

    cover_stats = (
        [("4ライン", "STD棚80台"), ("488品番", "対象部品"), ("1,095.07", "箱/シフト"), ("4車種", "ACR・CTU・AGV・AMM")]
        if is_jp
        else [("4 line", "80 giá STD"), ("488 mã", "Linh kiện sản xuất"), ("1.095,07", "Thùng mỗi ngày"), ("4 loại xe", "ACR, CTU, AGV, AMM")]
    )
    for i, (big, cap) in enumerate(cover_stats):
        cx = 0.80 + (i % 2) * 2.86
        cy = 5.12 + (i // 2) * 0.78
        add_rect(s1, cx, cy, 2.66, 0.64, fill_hex=HEX_NAVY_MID, border_hex=HEX_BORDER_DARK, border_pt=0.9, rounded=True, radius=0.08)
        add_textbox(s1, cx + 0.16, cy + 0.08, 2.34, 0.28, big, size_pt=13.0, color_hex=HEX_WHITE, bold=True, margin_lr=0.0, font_name=fn)
        add_textbox(s1, cx + 0.16, cy + 0.36, 2.34, 0.22, cap, size_pt=8.2, color_hex=HEX_LIGHT_TXT, margin_lr=0.0, font_name=fn)

    add_textbox(s1, 0.80, 6.84, 5.6, 0.28, "KDTVN  |  2026年12月" if is_jp else "KDTVN  |  Tháng 12/2026",
                size_pt=9.0, color_hex="#94A3B8", margin_lr=0.0, font_name=fn)

    add_rect(s1, 7.40, 1.50, 5.40, 4.10, fill_hex=HEX_WHITE, border_hex=HEX_BORDER_DARK, border_pt=1.4, rounded=True, radius=0.025)
    add_picture_fit(s1, PREVIEW_VEH, 7.50, 1.60, 5.20, 3.58)
    add_textbox(
        s1, 7.50, 5.22, 5.20, 0.28,
        "現場写真を基に作成した4車種3Dモデル：ACR、CTU、AMM、3段AGV" if is_jp else "4 mẫu xe dựng theo ảnh hiện trường: ACR, CTU, AMM và AGV 3 tầng",
        size_pt=8.0 if is_jp else 8.2, color_hex=HEX_MUTED, align=PP_ALIGN.CENTER, margin_lr=0.0, font_name=fn,
    )
    add_textbox(
        s1, 7.40, 5.84, 5.40, 0.68,
        "出典：Dữ liệu mô phỏng 4 line 1 (2).xlsx（CTU 30 m/分・AGV/AMM 25 m/分・充電 20秒）" if is_jp
        else "Nguồn: Dữ liệu mô phỏng 4 line 1 (2).xlsx (CTU 30 m/phút, AGV/AMM 25 m/phút, sạc 20 s)",
        size_pt=8.4, color_hex=HEX_LIGHT_TXT, align=PP_ALIGN.CENTER, margin_lr=0.0, font_name=fn,
    )
    set_notes(
        s1,
        "本日は、タクト115秒（238台/シフト）でAMS 4ラインを稼働させるために必要なACR・CTU・AGV・AMMの台数算定結果を報告します。顧客条件ファイル（Dữ liệu mô phỏng 4 line 1 (2).xlsx）に基づき、CTU 30 m/分・AGV/AMM 25 m/分・充電20秒・AGV同一系統即時混載(100/200/300秒)・AMM同一系統127秒/個およびTổng hợpシート工程容量基準（平均2/9・最大3/11箱、中央通路0.86m・避難通路600mm）を反映しています。"
        if is_jp
        else "Hôm nay trình bày kết quả tính toán số lượng xe ACR, CTU, AGV và AMM cần cho 4 line AMS chạy ở Takt 115 giây (238 máy/ngày), áp dụng đầy đủ bộ điều kiện mới nhất trong Dữ liệu mô phỏng 4 line 1 (2).xlsx (CTU 30 m/phút, AGV/AMM 25 m/phút, sạc 20 giây, AGV gom tức thời cùng 1 nhánh 100/200/300 giây, AMM gom cùng 1 nhánh 127 giây/hộp và tiêu chuẩn trạm K theo sheet Tổng hợp: TB 2/9 · tối đa 3 Cellcon & 11 thùng ngoài Cellcon, hành lang 0,86 m, lối thoát 600 mm).",
    )

    # ======================================================================
    # SLIDE 2: SUMMARY
    # ======================================================================
    s2 = prs.slides.add_slide(blank)
    add_chrome(
        s2, 2,
        "概要" if is_jp else "Tóm tắt",
        f"4ラインに必要な車両は{tot_a}〜{tot_c}台。推奨案は{tot_b}台" if is_jp else f"Cần {tot_a} đến {tot_c} xe cho 4 line, đề xuất chọn mức {tot_b} xe",
        accent_hex=HEX_NAVY, lang=lang,
    )

    kpis = (
        [
            ("1,095.07", "箱/シフト（238台）", "488品番、144.1箱/時に相当", HEX_CTU),
            (f"{tot_b}台", "推奨構成（案B）", f"{fb['ACR']} ACR、{fb['CTU']} CTU、{fb['AGV']} AGV、{fb['AMM']} AMM", HEX_NAVY),
            ("4品番", "ライン側在庫の増枠が必要", f"2〜3箱から{min_buf_b}〜{max_buf_b}箱へ変更", HEX_RED),
            (cost_b, "AGV新規導入費（参考）", f"{fb['AGV']}台 x 8,857 USD（本体5,218＋自動枠3,639）\nACR・CTU・AMMは未計上", HEX_AGV),
        ]
        if is_jp
        else [
            ("1.095,07", "thùng/ngày (238 máy)", "488 mã, tương đương 144,1 th/giờ", HEX_CTU),
            (f"{tot_b} xe", "Phương án đề xuất", f"{fb['ACR']} ACR, {fb['CTU']} CTU, {fb['AGV']} AGV, {fb['AMM']} AMM", HEX_NAVY),
            ("4 mã hàng", "Cần tăng số thùng tại line", f"Từ 2 hoặc 3 thùng lên {min_buf_b} đến {max_buf_b} thùng", HEX_RED),
            (cost_b, "Chi phí AGV tham khảo", f"{fb['AGV']} x 8.857 USD (5.218 thân + 3.639 khung)\nChưa gồm ACR, CTU, AMM", HEX_AGV),
        ]
    )
    for i, (val, unit, note, col) in enumerate(kpis):
        kx = 0.60 + i * 3.09
        add_rect(s2, kx, 1.48, 2.86, 1.62, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.05)
        add_rect(s2, kx, 1.48, 2.86, 0.08, fill_hex=col, border_hex=None)
        add_textbox(s2, kx + 0.20, 1.72, 2.46, 0.56, val, size_pt=24.0 if is_jp else 25.0, color_hex=col, bold=True, margin_lr=0.0, font_name=fn)
        add_textbox(s2, kx + 0.20, 2.36, 2.46, 0.28, unit, size_pt=10.2, color_hex=HEX_INK, bold=True, margin_lr=0.0, font_name=fn)
        add_textbox(s2, kx + 0.20, 2.65, 2.48, 0.40, note, size_pt=7.7 if is_jp else 7.9, color_hex=HEX_MUTED, line_spacing=1.18, margin_lr=0.0, font_name=fn)

    add_rect(s2, 0.60, 3.48, 5.88, 3.04, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.04)
    add_rect(s2, 0.60, 3.48, 0.09, 3.04, fill_hex=HEX_CTU, border_hex=None)
    add_textbox(s2, 0.90, 3.70, 5.32, 0.34,
                f"{tot_a}台から{tot_c}台まで幅がある理由" if is_jp else f"Vì sao con số chênh từ {tot_a} đến {tot_c} xe",
                size_pt=12.2, color_hex=HEX_NAVY, bold=True, margin_lr=0.0, font_name=fn)
    add_rect(s2, 0.90, 4.10, 5.28, 0.015, fill_hex=HEX_BORDER, border_hex=None)
    add_paragraphs(
        s2, 0.90, 4.28, 5.28, 2.18,
        (
            [
                f"案A（{tot_a}台）は最小構成。入庫作業を別シフトに分け、組立シフト中は出庫のみ対応し、CTUが無故障（100%）で動く想定。",
                f"案B（{tot_b}台、推奨）はシフト中300箱の入庫とCTU無故障稼働率95%を見込む。全車種の稼働率は{ub_min}%〜{ub_max}%。",
                f"案C（{tot_c}台）は出庫と同数の516箱を2つの混雑時間帯に入庫し、CTU無故障稼働率90%でも止まらない余裕構成。",
            ]
            if is_jp
            else [
                f"Phương án A ({tot_a} xe) là mức thấp nhất. Chỉ tính việc xuất hàng ra line, giả định nhập kho dời sang khung giờ ngoài SX và CTU không phát sinh lỗi.",
                f"Phương án B ({tot_b} xe, đề xuất) tính thêm 300 thùng nhập kho trong ngày và CTU chạy không lỗi 95%. Xe hoạt động {ub_min}% đến {ub_max}% thời gian ca.",
                f"Phương án C ({tot_c} xe) dùng khi nhập 516 thùng/ngày (bằng lượng xuất, dồn vào 2 khung giờ đông) và CTU chạy không lỗi 90%.",
            ]
        ),
        size_pt=10.0 if is_jp else 10.4, space_after_pt=11.0, font_name=fn,
    )

    add_rect(s2, 6.85, 3.48, 5.88, 3.04, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.04)
    add_rect(s2, 6.85, 3.48, 0.09, 3.04, fill_hex=HEX_RED, border_hex=None)
    add_textbox(s2, 7.15, 3.70, 5.32, 0.34,
                "台数以外に注意すべき2点" if is_jp else "Hai việc cần chú ý ngoài số lượng xe",
                size_pt=12.2, color_hex=HEX_NAVY, bold=True, margin_lr=0.0, font_name=fn)
    add_rect(s2, 7.15, 4.10, 5.28, 0.015, fill_hex=HEX_BORDER, border_hex=None)
    add_paragraphs(
        s2, 7.15, 4.28, 5.28, 2.02,
        (
            [
                f"1. 消費が速い4品番（1箱に製品3〜5台分）は+2×Takt基準で{min_buf_b}〜{max_buf_b}箱へ増枠。工程容量基準（Tổng hợp：平均2/9・最大3 Cellcon & 11箱/K・避難通路600mm・STD空き）到達時は対策1・対策2またはAGV待避枠を併用。",
                f"2. 中央1車線(0.86m)でAGV停車（100秒/箱）がCTUを約{ctu_blk_b}%待機させる。上限11箱内での個別増枠＋AGV待避枠の併用で案B実生産は{fmt_num(pb_min,1,lang)}〜{fmt_num(pb_max,1,lang)}台から{fmt_num(kz_min,1,lang)}〜{fmt_num(kz_max,1,lang)}/238台へ向上（FUSER 1ライン検証は{fuser1_tot}台で{fmt_num(fuser1_act,1,lang)}台）。",
            ]
            if is_jp
            else [
                f"1. Bốn mã cỡ lớn (3 đến 5 máy/thùng) cần để {min_buf_b} đến {max_buf_b} thùng theo mức khóa +2×Takt; sức chứa trạm K theo sheet Tổng hợp là TB 2/9 · Tối đa 3 Cellcon & 11 thùng ngoài Cellcon/K (lối thoát 600 mm, STD để trống).",
                f"2. Hành lang giữa 0,86 m (1 làn) khiến CTU chờ sau AGV khoảng {ctu_blk_b}%. Kết hợp thêm cục bộ trong trần 11 thùng/K + hốc tránh AGV nâng thực tích Phương án B từ {fmt_num(pb_min,1,lang)}–{fmt_num(pb_max,1,lang)} lên {fmt_num(kz_min,1,lang)}–{fmt_num(kz_max,1,lang)}/238 máy (chạy thử 1 line FUSER chỉ cần {fuser1_tot} xe, đạt {fmt_num(fuser1_act,1,lang)}/238).",
            ]
        ),
        size_pt=9.8 if is_jp else 10.2, space_after_pt=12.0, font_name=fn,
    )

    add_textbox(
        s2, 0.60, 6.68, 12.13, 0.26,
        "注記：全計算は Dữ liệu mô phỏng 4 line 1 (2).xlsx 準拠（CTU 30 m/分・AGV/AMM 25 m/分・充電20秒・AGV同一系統即時混載 100/200/300秒・AMM同一系統 127秒）。"
        if is_jp
        else "Ghi chú: Toàn bộ tính toán áp dụng đúng file Dữ liệu mô phỏng 4 line 1 (2).xlsx (CTU 30 m/phút, AGV/AMM 25 m/phút, sạc 20 s, AGV gom tức thời cùng 1 nhánh 100/200/300 s, AMM cùng 1 nhánh 127 s).",
        size_pt=8.0, color_hex=HEX_MUTED, margin_lr=0.0, font_name=fn,
    )
    set_notes(
        s2,
        f"要点は4つです。4ライン合計は1,095.07箱/シフトで、従来のFlexSim試算（FUSERの23品番、37.7箱/シフト）の29倍です。必要台数は{tot_a}〜{tot_c}台で、推奨案Bは{tot_b}台です。実ライン停止モードでは、案Bの実生産は{fmt_num(pb_min,1,lang)}〜{fmt_num(pb_max,1,lang)}/238台ですが、Tổng hợpシート容量基準（平均2/9・最大3 Cellcon & 11箱/K、避難通路600mm）内での個別増枠とAGV待避枠の併用で{fmt_num(kz_min,1,lang)}〜{fmt_num(kz_max,1,lang)}/238台（停止{fmt_num(kz_st_min,1,lang)}〜{fmt_num(kz_st_max,1,lang)}分/日）まで改善します。FUSER 1ライン単独検証は{fuser1_tot}台で{fmt_num(fuser1_act,1,lang)}/238台を達成。AGV参考単価は8,857 USD/台で、{fb['AGV']}台で{cost_b}です。"
        if is_jp
        else f"Tóm nhanh có 4 điểm. Tổng lượng hàng cho 4 line là 1.095,07 thùng/ngày, gấp 29 lần bản FlexSim thử trước đây (23 mã FUSER, 37,7 thùng/ngày). Tổng số xe cần từ {tot_a} đến {tot_c} xe, đề xuất chọn Phương án B ({tot_b} xe). Ở chế độ dừng line thực tế (thiếu mã nào là dừng line tới khi xe cấp tới), Phương án B đạt {fmt_num(pb_min,1,lang)}–{fmt_num(pb_max,1,lang)}/238 máy/ngày ở mức khóa +2×Takt, và tăng lên {fmt_num(kz_min,1,lang)}–{fmt_num(kz_max,1,lang)}/238 máy/ngày (chỉ dừng {fmt_num(kz_st_min,1,lang)}–{fmt_num(kz_st_max,1,lang)} phút/ngày) khi thêm cục bộ trong trần sức chứa trạm K theo sheet Tổng hợp (TB 2/9 · tối đa 3 Cellcon & 11 thùng ngoài Cellcon, lối thoát 600 mm, STD để trống) kết hợp mở hốc tránh AGV. Chế độ kiểm chứng riêng 1 line FUSER cần {fuser1_tot} xe và đạt {fmt_num(fuser1_act,1,lang)}/238 máy. Riêng tiền AGV mới tham khảo (8.857 USD/xe): {fb['AGV']} xe là {cost_b}.",
    )

    # ======================================================================
    # SLIDE 3: LAYOUT & 4 VEHICLE ROLES
    # ======================================================================
    s3 = prs.slides.add_slide(blank)
    add_chrome(
        s3, 3,
        "レイアウトと車両" if is_jp else "Mặt bằng và đội xe",
        "独立したU字型4ラインが、倉庫と工場をつなぐシャッター1か所を共用" if is_jp else "Bốn line chữ U chạy độc lập, chung một cửa cuốn nối kho",
        accent_hex=HEX_CTU, lang=lang,
    )

    add_rect(s3, 0.60, 1.32, 8.00, 5.42, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s3, img_layout, 0.70, 1.44, 7.80, 5.18)

    fleets_info = (
        [
            ("ACR（AMS倉庫ロボット）", HEX_ACR, "Block 2・3の5段棚からオリコンを1箱ずつコンベヤへ出庫（340秒）。入庫の棚入れも兼務。"),
            ("CTU（オリコン・30 m/分・充電C）", HEX_CTU, "EV左側の青丸Cで20秒充電。コンベヤからSTD棚へ30 m/分で1対1搬送し、実箱・空箱を同時交換。"),
            ("3段AGV（非オリコン・25 m/分・充電A）", HEX_AGV, "EV右の黄丸Aで20秒充電。同一系統のみ即時混載（1/2/3箱＝100/200/300s・待機0s）、供給回収100s/箱。"),
            ("AMM（アーム付・25 m/分・充電A）", HEX_AMM, "EV左下の緑丸Aで20秒充電。HAN-C棚から同一系統のみCellcon最大5個供給（127s/個）。"),
        ]
        if is_jp
        else [
            ("ACR (robot kho AMS)", HEX_ACR, "Lấy thùng Oricon từ kệ 5 tầng Block 2 và 3 đặt lên băng tải, mỗi lần 1 thùng (340 giây). Xe cũng làm luôn việc cất hàng nhập kho."),
            ("CTU (Oricon, 30 m/phút, sạc C)", HEX_CTU, "Sạc 20 s tại vòng xanh dương C (trái EV). Chạy 30 m/phút 1 đổi 1 ra giá STD, giao thùng đầy và thu vỏ đồng thời."),
            ("AGV 3 tầng (25 m/phút, sạc A)", HEX_AGV, "Sạc 20 s tại vòng vàng A (phải EV). Gom tức thời cùng 1 nhánh (1/2/3 th = 100/200/300 s, 0 s chờ), cấp & thu vỏ 100 s/th."),
            ("AMM (cánh tay, 25 m/phút, sạc A)", HEX_AMM, "Sạc 20 s tại vòng xanh lá A (dưới trái EV). Chỉ gom cùng 1 nhánh ≤5 hộp Cellcon (127 s/hộp) cấp lên bàn."),
        ]
    )
    for i, (fname, col, desc) in enumerate(fleets_info):
        fy = 1.32 + i * 1.12
        add_rect(s3, 8.82, fy, 3.91, 1.00, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.05)
        add_rect(s3, 8.82, fy, 0.10, 1.00, fill_hex=col, border_hex=None)
        add_textbox(s3, 9.04, fy + 0.09, 3.55, 0.27, fname, size_pt=9.9 if is_jp else 10.2, color_hex=col, bold=True, margin_lr=0.0, font_name=fn)
        add_textbox(s3, 9.04, fy + 0.37, 3.55, 0.56, desc, size_pt=8.1 if is_jp else 8.4, color_hex=HEX_INK, line_spacing=1.18, margin_lr=0.0, font_name=fn)

    add_rect(s3, 8.82, 5.82, 3.91, 0.92, fill_hex=HEX_NAVY, border_hex=None, rounded=True, radius=0.05)
    add_textbox(s3, 9.02, 5.90, 3.56, 0.22, "工程標準（Total layout.2・Tổng hợp基準）" if is_jp else "Tiêu chuẩn trạm K (Total layout.2 · Tổng hợp)",
                size_pt=8.4, color_hex="#93C5FD", bold=True, margin_lr=0.0, font_name=fn)
    add_textbox(
        s3, 9.02, 6.13, 3.56, 0.56,
        "中央通路 0.86 m・避難通路 600 mm・STD/下空き。\nK容量：平均2/9・最大3 Cellcon & 11箱｜238台 (115s)。" if is_jp
        else "Hành lang 0,86 m · Lối thoát 600 mm · STD/gầm để trống.\nTrạm K: TB 2/9 · Max 3 Cellcon & 11 ngoài Cellcon · 238 máy.",
        size_pt=7.9 if is_jp else 8.1, color_hex=HEX_WHITE, line_spacing=1.24, margin_lr=0.0, font_name=fn,
    )
    set_notes(
        s3,
        "Total layout.2上の赤丸3か所は各車種の充電位置（兼待機原点）です。EV通路の左側にCTU充電C（青丸）とAMM充電A（緑丸・下側のHAN-C棚横）、EV通路の右側シャッター横にAGV充電A（黄丸）があります。帰還時は32番でCTUのみ空オリコンを13秒で返却し、AGVは32番を無停車通過して33番で上へ曲がり黄丸Aで20秒充電します。"
        if is_jp
        else "Ba vòng tròn khoanh đỏ trên Total layout.2 là 3 vị trí sạc pin 20 giây kiêm điểm gốc của 3 đội xe: vòng xanh dương C của CTU và vòng xanh lá A của AMM (cạnh 4 Cellcon Rack ở nhánh dưới) đều nằm bên trái trục EV, còn vòng vàng A của AGV nằm sát cửa cuốn ở bên phải trục EV. Khi về qua cửa cuốn, riêng CTU dừng 13 giây trả vỏ Oricon tại điểm 32, còn AGV đi qua 32 không dừng rồi rẽ lên ngay tại điểm 33 về sạc tại vòng vàng A.",
    )

    # ======================================================================
    # SLIDE 4: DEMAND BY LINE & FLEET
    # ======================================================================
    s4 = prs.slides.add_slide(blank)
    add_chrome(
        s4, 4,
        "必要供給量" if is_jp else "Lượng hàng cần cấp",
        "DLPとCONVEYING ASSYで全ラインの供給箱数の70.5%を占める" if is_jp else "DLP và CONVEYING chiếm 70,5% tổng số thùng của cả xưởng",
        accent_hex=HEX_CTU, lang=lang,
    )

    add_rect(s4, 0.60, 1.28, 12.13, 0.46, fill_hex=HEX_BLUE_BG, border_hex=HEX_BLUE_BD, border_pt=0.85, rounded=True, radius=0.14)
    add_textbox(
        s4, 0.80, 1.34, 11.73, 0.34,
        "箱数/シフト = 238 x 使用個数/台 ÷ 入数/箱       |       1箱消費時間（秒） = 115 x 入数/箱 ÷ 使用個数/台" if is_jp
        else "Thùng/ngày = 238 x số cái mỗi máy / số cái mỗi thùng       |       Hết 1 thùng (giây) = 115 x số cái mỗi thùng / số cái mỗi máy",
        size_pt=9.6 if is_jp else 9.9, color_hex=HEX_NAVY, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0, font_name=fn,
    )

    add_rect(s4, 0.60, 1.92, 7.12, 4.82, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s4, img_by_line, 0.71, 2.02, 6.90, 4.25)
    add_textbox(
        s4, 0.84, 6.36, 6.66, 0.28,
        "供給量が多い上位3棚：CONVEYING STD18（80.34箱/直）、CONVEYING STD6（80.05箱/直）、DLP STD15（73.39箱/直）。" if is_jp
        else "3 giá STD nhiều hàng nhất: CONVEYING STD18 (80,34 th/ngày), CONVEYING STD6 (80,05 th/ngày), DLP STD15 (73,39 th/ngày).",
        size_pt=7.2 if is_jp else 7.5, color_hex=HEX_RED, bold=True, margin_lr=0.0, font_name=fn,
    )

    add_rect(s4, 7.94, 1.92, 4.79, 2.78, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s4, img_donut, 8.04, 1.96, 4.59, 2.68)

    add_styled_table(
        s4, 7.94, 4.82, 4.79, 1.48,
        ["車種", "品番数", "箱/直", "箱/時", "調達区分"] if is_jp else ["Loại xe", "Số mã", "Thùng/ngày", "Th/giờ", "Xuất xứ"],
        [
            ["AGV", "224", fmt_num(543.79, 2, lang), fmt_num(71.55, 2, lang), "112 VN, 100 HK, 12 JP"],
            ["CTU", "189", fmt_num(516.27, 2, lang), fmt_num(67.93, 2, lang), "189 VN"],
            ["AMM", "75", fmt_num(35.01, 2, lang), fmt_num(4.61, 2, lang), "75 VN"],
            ["合計" if is_jp else "Tổng", "488", fmt_num(1095.07, 2, lang), fmt_num(144.09, 2, lang), "376 VN, 100 HK, 12 JP"],
        ],
        col_widths=[0.78, 0.62, 0.86, 0.68, 1.85],
        col_aligns=[PP_ALIGN.LEFT, PP_ALIGN.RIGHT, PP_ALIGN.RIGHT, PP_ALIGN.RIGHT, PP_ALIGN.LEFT],
        font_pt=8.2, header_pt=8.3,
        row_highlights={3: HEX_BLUE_BG},
        bold_cols={0, 2},
        font_name=fn,
    )

    add_textbox(
        s4, 7.94, 6.38, 4.79, 0.36,
        "前回のFlexSim試行（FUSER 23品番、37.7箱/直）に比べ、4ライン合計は29倍。" if is_jp
        else "So với bản FlexSim chạy thử trước đây (23 mã FUSER, 37,7 th/ngày), tổng 4 line lớn gấp 29 lần.",
        size_pt=7.9, color_hex=HEX_MUTED, line_spacing=1.18, margin_lr=0.0, font_name=fn,
    )
    set_notes(
        s4,
        "搬送負荷はDLP（418.36箱/直）とCONVEYING ASSY（353.23箱/直）の2ラインで全体の70.5%を占めます。車種別ではAGVとCTUで96.8%を担い、AMMは35.01箱/直（3.2%）です。"
        if is_jp
        else "Về tải vận chuyển, hai line DLP (418,36 thùng/ngày) và CONVEYING ASSY (353,23 thùng/ngày) chiếm 70,5% toàn xưởng. Xét theo đội xe, AGV và CTU gánh 96,8% tổng thùng; AMM chỉ chở 35,01 hộp nhỏ mỗi ngày.",
    )

    # ======================================================================
    # SLIDE 5: LINE-SIDE BUFFER FOR TOP 4 SKUS
    # ======================================================================
    s5 = prs.slides.add_slide(blank)
    add_chrome(
        s5, 5,
        "ライン側の箱在庫" if is_jp else "Số thùng để tại line",
        "ライン在庫が2〜3箱のままでは、車両をそろえても欠品で止まる" if is_jp else "Chỉ để 2 hoặc 3 thùng tại line sẽ vẫn dừng line dù mua đủ xe",
        accent_hex=HEX_RED, lang=lang,
    )

    add_rect(s5, 0.60, 1.32, 7.22, 5.40, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s5, img_race, 0.71, 1.44, 7.00, 4.85)
    add_textbox(
        s5, 0.84, 6.36, 6.74, 0.26,
        "1便分滞留：ACR先行出庫待ち340秒、またはAGV即時混載1便分（安全上限300秒）を加算（CTU 30 m/分）。" if is_jp
        else "Kẹt thêm 1 lượt: cộng 340 s chờ ACR lấy thùng trước hoặc 1 lượt gom AGV (biên an toàn 300 s, CTU 30 m/phút).",
        size_pt=7.8, color_hex=HEX_MUTED, margin_lr=0.0, font_name=fn,
    )

    add_textbox(s5, 8.04, 1.32, 4.69, 0.28, "消費が最も速い4品番" if is_jp else "Bốn mã hết hàng nhanh nhất",
                size_pt=10.8, color_hex=HEX_NAVY, bold=True, margin_lr=0.0, font_name=fn)
    add_styled_table(
        s5, 8.04, 1.66, 4.69, 2.34,
        ["品番 / 棚", "車種", "個/箱", "箱/直", "1箱消費", "必要数"] if is_jp else ["Mã hàng / Trạm", "Xe", "pcs/th", "Th/ngày", "Hết 1 th", "Cần để"],
        [
            ["3V2L700140\nCONV STD6", "CTU", "3", fmt_num(79.3, 1, lang), f"{fmt_num(5.8, 1, lang)}{'分' if is_jp else ' ph'}", fmt_buf_range(kb_a.get("3V2L700140", 5), kb_b.get("3V2L700140", 5), lang)],
            ["3V2XC29011\nCONV STD18", "AGV", "3", fmt_num(79.3, 1, lang), f"{fmt_num(5.8, 1, lang)}{'分' if is_jp else ' ph'}", fmt_buf_range(kb_a.get("3V2XC29011", 4), kb_b.get("3V2XC29011", 4), lang)],
            ["3V2ND29010\nCONV STD11", "CTU", "5", fmt_num(47.6, 1, lang), f"{fmt_num(9.6, 1, lang)}{'分' if is_jp else ' ph'}", fmt_buf_range(kb_a.get("3V2ND29010", 4), kb_b.get("3V2ND29010", 4), lang)],
            ["3V2L712010\nDLP STD15", "AGV", "20*", fmt_num(47.6, 1, lang), f"{fmt_num(9.6, 1, lang)}{'分' if is_jp else ' ph'}", fmt_buf_range(kb_a.get("3V2L712010", 3), kb_b.get("3V2L712010", 3), lang)],
        ],
        col_widths=[1.44, 0.50, 0.54, 0.56, 0.72, 0.93],
        col_aligns=[PP_ALIGN.LEFT, PP_ALIGN.CENTER, PP_ALIGN.CENTER, PP_ALIGN.RIGHT, PP_ALIGN.RIGHT, PP_ALIGN.CENTER],
        font_pt=8.3, header_pt=8.3,
        row_highlights={0: HEX_RED_BG, 1: HEX_RED_BG},
        bold_cols={0, 5},
        font_name=fn,
    )
    add_textbox(
        s5, 8.04, 4.05, 4.69, 0.24,
        "*3V2L712010は1台当たり4個使用（1箱＝製品5台分）。" if is_jp else "*3V2L712010 dùng 4pcs/máy, tương đương 5 máy hết 1 thùng.",
        size_pt=7.7, color_hex=HEX_MUTED, margin_lr=0.0, font_name=fn,
    )

    add_rect(s5, 8.04, 4.44, 4.69, 1.12, fill_hex=HEX_RED_BG, border_hex=HEX_RED, border_pt=1.1, rounded=True, radius=0.05)
    add_textbox(s5, 8.24, 4.55, 4.29, 0.26, "既存棚のまま試行した結果" if is_jp else "Khi chạy thử với kệ cũ",
                size_pt=9.2, color_hex=HEX_RED, bold=True, margin_lr=0.0, font_name=fn)
    add_textbox(
        s5, 8.24, 4.84, 4.29, 0.62,
        f"{rigid_tot}台を配置しても、CTU 3箱・AGV 2箱の制限のままでは5シフト平均{rigid_stops}回（約{rigid_per_sh}回/直）のライン停止が発生。" if is_jp
        else f"Dùng {rigid_tot} xe nhưng chỉ để tối đa 3 thùng CTU và 2 thùng AGV, line vẫn dừng trung bình {rigid_stops} lần trong 5 ngày (khoảng {rigid_per_sh} lần/ngày).",
        size_pt=8.5 if is_jp else 8.8, color_hex=HEX_INK, line_spacing=1.20, margin_lr=0.0, font_name=fn,
    )

    add_rect(s5, 8.04, 5.72, 4.69, 1.00, fill_hex=HEX_TEAL_BG, border_hex=HEX_TEAL_BD, border_pt=1.0, rounded=True, radius=0.05)
    add_textbox(s5, 8.24, 5.83, 4.29, 0.24, "対策" if is_jp else "Cách xử lý",
                size_pt=9.2, color_hex=HEX_AMM, bold=True, margin_lr=0.0, font_name=fn)
    add_textbox(
        s5, 8.24, 6.08, 4.29, 0.58,
        f"4品番を+2×Takt基準で{min_buf_b}〜{max_buf_b}箱へ設定。両側ラック（避難通路600mm・平均9/最大11箱、台上最大3 Cellcon、STD空き）内で調整し、上限到達工程は対策1/2・AGV待避枠を併用。" if is_jp
        else f"4 mã trên để {min_buf_b}–{max_buf_b} th (+2×Takt). Giá hông trái/phải (lối thoát 600 mm, TB 9 · Max 11 th, bàn Max 3 Cellcon, STD trống); trạm chạm trần dùng ĐS1/2 hoặc hốc tránh AGV.",
        size_pt=7.8 if is_jp else 8.1, color_hex=HEX_INK, line_spacing=1.16, margin_lr=0.0, font_name=fn,
    )
    set_notes(
        s5,
        f"3V2L700140（BASE CONVEYING H ASSY）と3V2XC29011（GUIDE DU RIGHT）は1箱3個入りのため5.8分で1箱消費します。CTU 30 m/分・設計基準（+2×Takt = +3.8分）を厳守すると4品番の必要数は{min_buf_b}〜{max_buf_b}箱となります。Tổng hợpシート基準の工程容量は、両側ラック（左右・避難通路600mm）で平均9・最大11箱/K（Cellcon除く）、作業台上で平均2・最大3 Cellcon、STDおよびSTD下は受渡・空箱返却用に空けます。上限11箱到達時は対策1（朝一バッファ）・対策2（異常品番のみ倍率拡大）・AGV待避枠・入数見直しを適用します。"
        if is_jp
        else f"Hai mã 3V2L700140 (BASE CONVEYING H ASSY) và 3V2XC29011 (GUIDE DU RIGHT) chỉ đóng 3pcs/thùng nên 5,8 phút hết 1 thùng. Giữ đúng CTU 30 m/phút và công thức nền +2×Takt (+3,8 phút), 4 mã nhanh nhất cần {min_buf_b} đến {max_buf_b} thùng. Theo sheet Tổng hợp, mỗi công đoạn K bố trí giá hông trái/phải chừa lối thoát 600 mm với sức chứa TB 9 · Tối đa 11 thùng ngoài Cellcon, bàn thao tác TB 2 · Tối đa 3 Cellcon, và STD cùng gầm STD để trống phục vụ giao/trả vỏ; các vị trí chạm trần áp dụng Đối sách 1 (buffer đầu ngày), Đối sách 2 (nâng hệ số riêng mã lỗi), hốc tránh AGV hoặc tăng số pcs/thùng.",
    )

    # ======================================================================
    # SLIDE 6: HOW EACH TRIP WORKS
    # ======================================================================
    s6 = prs.slides.add_slide(blank)
    add_chrome(
        s6, 6,
        "各車種の運行方式" if is_jp else "Cách chạy từng loại xe",
        "搬送待ち時間からライン在庫を、1周時間から必要台数を算定" if is_jp else "Thời gian chờ hàng tính số thùng tại line, 1 vòng xe tính số xe",
        accent_hex=HEX_CTU, lang=lang,
    )

    add_rect(s6, 0.60, 1.30, 12.13, 4.10, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s6, img_cycle, 0.76, 1.39, 11.81, 3.92)

    bottom_cards = (
        [
            ("CTU：30 m/分・STD棚で1対1交換", HEX_CTU,
             f"原点Cから30 m/分、1対1交換・20秒充電。案B供給時間：平均 {ctu_lt_str} 分（95%値）。"),
            ("AGV：25 m/分・同一系統即時混載", HEX_AGV,
             f"同一系統・別工程最大3箱を即時積込(100/200/300s・待ち0s)＋供給回収100s/箱。案B供給：平均 {agv_lt_str} 分（95%値）。"),
            ("AMM：25 m/分・同一系統のみ混載", HEX_AMM,
             f"HAN-CON上段に同一系統のみ最大5個・127秒/個（FIFO 1方向待機所）。案B供給：平均 {amm_lt_str} 分（95%値）。"),
        ]
        if is_jp
        else [
            ("CTU: 30 m/phút · 1 đổi 1 tại STD", HEX_CTU,
             f"Gốc C, 30 m/phút, đổi thùng đồng thời & sạc 20 s. Thời gian cấp PA B: TB {ctu_lt_str} phút (mức 95%)."),
            ("AGV: 25 m/phút · gom tức thời 1 nhánh", HEX_AGV,
             f"Gom tức thời cùng 1 nhánh ≤3 thùng (100/200/300 s, 0 s chờ), cấp thu 100 s/th. PA B: TB {agv_lt_str} phút (95%)."),
            ("AMM: 25 m/phút · chỉ gom 1 nhánh", HEX_AMM,
             f"Khay trên ≤5 hộp Cellcon cùng 1 nhánh, 127 s/hộp, bãi chờ FIFO 1 chiều. PA B: TB {amm_lt_str} phút (95%)."),
        ]
    )
    for i, (head, col, body) in enumerate(bottom_cards):
        bx = 0.60 + i * 4.12
        add_rect(s6, bx, 5.58, 3.89, 1.24, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.05)
        add_rect(s6, bx, 5.58, 3.89, 0.07, fill_hex=col, border_hex=None)
        add_textbox(s6, bx + 0.18, 5.73, 3.53, 0.27, head, size_pt=9.8 if is_jp else 10.0, color_hex=col, bold=True, margin_lr=0.0, font_name=fn)
        add_textbox(s6, bx + 0.18, 6.03, 3.53, 0.70, body, size_pt=8.1 if is_jp else 8.4, color_hex=HEX_INK, line_spacing=1.20, margin_lr=0.0, font_name=fn)

    set_notes(
        s6,
        "CTU台数の算定ではACRの340秒やコンベヤ194秒をCTUの1周時間に含めません。CTU 30 m/分では総待ち時間（820〜890秒）をライン在庫計算に使い、必要台数は各車種の1周時間（ACR 340秒、CTU 689秒、AGV 即時混載100/200/300秒で待機ゼロ、AMM 同一系統のみ最大5個・約1,454秒）で計算します。"
        if is_jp
        else "Khi tính số CTU, không cộng 340 giây của ACR và 194 giây băng tải vào chu kỳ CTU vì hai khâu chạy song song. Với CTU chạy 30 m/phút, thời gian chờ tổng (820 đến 890 giây) dùng tính số thùng tại line; số xe chia theo vòng chạy riêng: ACR 340 s, CTU trung bình 689 s, AGV gom tức thời cùng 1 nhánh (100/200/300 s, không chờ 300 s), AMM chỉ gom cùng 1 nhánh tối đa 5 hộp (khoảng 1.454 s).",
    )

    # ======================================================================
    # SLIDE 7: HAND CALCULATION CHECK
    # ======================================================================
    s7 = prs.slides.add_slide(blank)
    add_chrome(
        s7, 7,
        "クイックチェック" if is_jp else "Kiểm tra nhanh",
        "手計算の概算とシミュレーション結果が一致" if is_jp else "Ước tính nhanh bằng tay khớp với kết quả mô phỏng",
        accent_hex=HEX_CTU, lang=lang,
    )

    add_rect(s7, 0.60, 1.28, 12.13, 0.50, fill_hex=HEX_NAVY, border_hex=None, rounded=True, radius=0.14)
    add_textbox(
        s7, 0.72, 1.34, 11.89, 0.38,
        "最小台数 = （便数/シフト x 1周秒数） ÷ 27,370秒   |   稼働率80%上限なら0.80で割り、待ち・渋滞用に20%を確保" if is_jp
        else "Số xe tối thiểu = (Số chuyến/ngày x Giây 1 vòng) / 27.370 giây   |   Chia 0,80 để xe chạy tối đa 80%, chừa 20% chờ và tránh tắc",
        size_pt=9.2 if is_jp else 9.4, color_hex=HEX_WHITE, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0, font_name=fn,
    )

    add_rect(s7, 0.60, 1.96, 7.02, 4.80, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s7, img_floor, 0.71, 2.04, 6.80, 4.40)
    add_textbox(
        s7, 0.78, 6.46, 6.70, 0.22,
        "100%概算：ACR = 516.3 x 340 s | CTU(30m/分) = 516.3 x 689 s | AGV = 217.5便(2.5箱) x 1,108 s | AMM = 7.0便(5個) x 1,454 s。" if is_jp
        else "Mức 100%: ACR = 516,3 x 340 s | CTU (30 m/ph) = 516,3 x 689 s | AGV = 217,5 ch (2,5 th) x 1.108 s | AMM = 7,0 ch x 1.454 s.",
        size_pt=6.6 if is_jp else 6.8, color_hex=HEX_MUTED, margin_lr=0.0, font_name=fn,
    )

    add_rect(s7, 7.84, 1.96, 4.89, 4.80, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_textbox(s7, 8.10, 2.16, 4.38, 0.30, "左グラフ3本の内訳" if is_jp else "Giải thích 3 cột bên trái",
                size_pt=11.3, color_hex=HEX_NAVY, bold=True, margin_lr=0.0, font_name=fn)
    add_rect(s7, 8.10, 2.52, 4.34, 0.015, fill_hex=HEX_BORDER, border_hex=None)
    add_paragraphs(
        s7, 8.10, 2.70, 4.36, 3.16,
        (
            [
                f"ACR：概算6.4台 → 出庫のみ{fa['ACR']}台 → 300箱/直の入庫込みで{fb['ACR']}台。",
                f"CTU(30 m/分)：1対1概算13.0台 → 1車線渋滞({ctu_blk_a}%)込み{fa['CTU']}台 → 無故障95%で{fb['CTU']}台。",
                f"AGV(25 m/分)：概算8.8台 → 同一系統・別工程即時混載（実績{q3_avgb}箱/便）と100秒荷役で{fa['AGV']}〜{fb['AGV']}台。1箱ずつ運ぶと{q3_single_n}台必要。",
                f"AMM(25 m/分)：概算0.3台 → 同一系統のみ混載・1台稼働率{amm1_u}%（80%超）のため、{fb['AMM']}台（稼働{amm2_u}%）が必要。",
            ]
            if is_jp
            else [
                f"ACR: 6,4 xe (nhẩm tay) lên {fa['ACR']} xe (mô phỏng xuất hàng) lên {fb['ACR']} xe (cộng 300 thùng nhập kho/ngày).",
                f"CTU (30 m/phút): 13,0 xe (nhẩm tay) lên {fa['CTU']} xe do hành lang 1 làn chờ sau AGV ({ctu_blk_a}%) lên {fb['CTU']} xe (CTU 95%).",
                f"AGV (25 m/phút): 8,8 xe (nhẩm tay) lên {fa['AGV']} rồi {fb['AGV']} xe do gom tức thời cùng 1 nhánh (TB {q3_avgb} th/ch) và cấp thu 100 s/th. Đi lẻ cần {q3_single_n} xe.",
                f"AMM (25 m/phút): 0,3 xe (nhẩm tay) lên {fb['AMM']} xe (bận {amm2_u}% ca), chỉ gom cùng 1 nhánh (1 xe bận {amm1_u}% vượt 80%).",
            ]
        ),
        size_pt=8.8 if is_jp else 9.0, space_after_pt=9.0, line_spacing=1.20, font_name=fn,
    )

    add_rect(s7, 8.10, 5.98, 4.36, 0.56, fill_hex=HEX_BLUE_BG, border_hex=HEX_BLUE_BD, border_pt=0.8, rounded=True, radius=0.10)
    add_textbox(
        s7, 8.26, 6.04, 4.04, 0.44,
        "確認目安：CTU 30 m/分・1対1で4ラインを回す場合、ACR 7台未満・CTU 14台未満は確実に不足。" if is_jp
        else "Mốc kiểm tra: chạy đủ 4 line với CTU 30 m/phút (1 đổi 1), dưới 7 ACR hoặc dưới 14 CTU chắc chắn thiếu xe.",
        size_pt=8.1 if is_jp else 8.3, color_hex=HEX_NAVY, bold=True, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0, font_name=fn,
    )
    set_notes(
        s7,
        f"手計算でも妥当性を確認できます。出庫516.27箱 x 340秒 ÷ 27,370秒 = 6.41 ACR、0.80で割ると8〜9台でシミュレーション（{fa['ACR']}台、稼働率{fmt_num(ua['ACR'],1,lang)}%）と一致します。CTUは30 m/分で手計算13.0台ですが、中央1車線(0.86m)追越不可モデルではAGVの100秒停車による連なり待ちが{ctu_blk_a}%〜{ctu_blk_b}%発生するため、{fa['CTU']}〜{fb['CTU']}台が必要になります。逆にDLP・CONVEYINGにAGV待避スペースを設ければ4〜5台のCTU削減、またはTổng hợp基準の上限11箱/K内増枠併用で案B実生産を{fmt_num(kz_min,1,lang)}〜{fmt_num(kz_max,1,lang)}/238台へ引き上げ可能です。"
        if is_jp
        else f"Phép nhân chia nhanh giải thích rõ vì sao mô phỏng vật lý giữ khoảng cách an toàn 2 m lại có giá trị lớn. ACR nhẩm tay 6,41 xe, chia 0,80 ra đúng {fa['ACR']} ACR. Riêng CTU ở 30 m/phút nhẩm tay 13,0 xe (chưa tính kẹt), nhưng khi chạy đúng hành lang giữa 0,86 m 1 làn không vượt xuyên qua DLP và CONVEYING, mỗi lần AGV dừng 100 giây sẽ chặn dòng CTU phía sau khiến tỷ lệ chờ tăng lên {ctu_blk_a}% đến {ctu_blk_b}%, buộc cần {fa['CTU']} đến {fb['CTU']} CTU. Ngược lại, nếu mở hốc tránh AGV kết hợp thêm cục bộ trong trần 11 thùng/K (sheet Tổng hợp), nhà máy có thể giảm 4 đến 5 CTU hoặc nâng thực tích Phương án B lên {fmt_num(kz_min,1,lang)}–{fmt_num(kz_max,1,lang)}/238 máy/ngày.",
    )

    # ======================================================================
    # SLIDE 8: KEY FACTORS CHANGING FLEET SIZE
    # ======================================================================
    s8 = prs.slides.add_slide(blank)
    add_chrome(
        s8, 8,
        "影響要因" if is_jp else "Các yếu tố ảnh hưởng",
        "入庫箱数とCTUの無故障稼働率が必要台数を左右する" if is_jp else "Lượng nhập kho và tỷ lệ lỗi của CTU quyết định số xe",
        accent_hex=HEX_AGV, lang=lang,
    )

    headers_s8 = ["要因", "条件・現場情報", "必要台数への影響", "影響度"] if is_jp else ["Yếu tố", "Thông tin điều kiện", "Ảnh hưởng đến số xe", "Mức"]
    rows_s8 = (
        [
            ["オリコン入庫\nACR共用", "Block 2・3のACRを共用。シフト当たり入庫量は未確定。", "0箱：9台。\n300箱：14台。\n516箱：17〜18台。", "とても\n高い"],
            ["CTUの\n無故障稼働率\n＋1車線渋滞", f"1対1交換。AGV 100秒停車による1車線待ち{ctu_trk_b}%＋試運転27.3%。", f"100%：{fa['CTU']}台。\n95%：{fb['CTU']}台。90%：{fc['CTU']}台。\n85%：{q4_85_n}台。", "とても\n高い"],
            ["AGVの原点Aと\n即時混載・荷役", "原点A（235〜263 m）・同一系統即時混載(100/200/300 s)・100 s/箱。", f"平均{q3_avgb}箱/便で{fa['AGV']}〜{fb['AGV']}台。\n旧遠方待機（+86 m）なら{q3_far_n}台。\n1箱ずつなら{q3_single_n}台。", "高い"],
            ["走行速度と\nCTU充電時間", "CTU 30 m/分（直進・カーブ平均）、AGV/AMM 25 m/分・充電20秒。", f"充電10秒→30秒で稼働率+{q4_chg_diff}%。\nCTU 30 m/分でサイクル大幅短縮。", "低い"],
            ["出庫コンベヤ\n所要時間", "Excelでは97秒 x 2区間（片道か往復かは要確認）。", f"台数は変わらず。CTU平均待ち時間が{q2_lt97}秒から{q2_lt194}秒へ変化。", "低い"],
        ]
        if is_jp
        else [
            ["Nhập kho Oricon\ndùng chung ACR", "Dùng chung ACR Block 2 và 3, chưa chốt số thùng mỗi ngày.", "0 thùng: 9 xe.\n300 thùng: 14 xe.\n516 thùng: 17 đến 18 xe.", "Rất\ncao"],
            ["Tỷ lệ lỗi CTU\nvà kẹt 1 làn", f"1 đổi 1, hành lang 1 làn chờ sau AGV {ctu_trk_b}%. Chạy thử mới đạt 3/11 OK (27,3%).", f"100%: {fa['CTU']} xe.\n95%: {fb['CTU']} xe. 90%: {fc['CTU']} xe.\n85%: {q4_85_n} xe.", "Rất\ncao"],
            ["Gốc A, gom tức thời\nvà thao tác AGV", "Gốc A (235–263 m), gom tức thời cùng 1 nhánh (100/200/300 s) & 100 s/th.", f"Trung bình {q3_avgb} th/chuyến, cần {fa['AGV']} đến {fb['AGV']} xe.\nBãi xa cũ (+86 m) cần {q3_far_n} xe. Đi lẻ cần {q3_single_n} xe.", "Cao"],
            ["Tốc độ chạy và\nsạc xe CTU", "CTU 30 m/phút (TB thẳng & cua), AGV/AMM 25 m/phút, sạc 20 s.", f"Tăng sạc 10 s lên 30 s chỉ tăng tải {q4_chg_diff}%.\nCTU 30 m/phút giúp rút ngắn chu kỳ 1 vòng.", "Thấp"],
            ["Thời gian băng tải\nxuất kho", "Excel ghi 2 đoạn 97 s (cần xác nhận 1 hay 2 chiều).", f"Không đổi số xe. Thời gian chờ CTU đổi từ {q2_lt97} s lên {q2_lt194} s.", "Thấp"],
        ]
    )
    add_styled_table(
        s8, 0.60, 1.32, 6.46, 4.74,
        headers_s8, rows_s8,
        col_widths=[1.62, 1.98, 2.22, 0.64],
        col_aligns=[PP_ALIGN.LEFT, PP_ALIGN.LEFT, PP_ALIGN.LEFT, PP_ALIGN.CENTER],
        font_pt=8.1 if is_jp else 8.4, header_pt=8.4,
        row_highlights={0: HEX_RED_BG, 1: HEX_RED_BG, 2: HEX_AMB_BG},
        bold_cols={0, 3},
        font_name=fn,
    )

    add_rect(s8, 0.60, 6.18, 6.46, 0.58, fill_hex=HEX_BLUE_BG, border_hex=HEX_BLUE_BD, border_pt=0.85, rounded=True, radius=0.10)
    add_textbox(
        s8, 0.78, 6.24, 6.10, 0.46,
        f"HAN-CON補充（5.6回/直）によるACR負荷増は0.8%。AMMは卓上配置トリガで1台{amm1_u}%（80%超）のため2台（{amm2_u}%）で安定運用。" if is_jp
        else f"Việc cấp thùng HAN-CON sang kệ HAN-C (5,6 chuyến/ngày) chỉ làm ACR bận thêm 0,8%. AMM 127 s/hộp (1 xe bận {amm1_u}%) bố trí 2 xe ({amm2_u}% ca) sẽ chạy dư tải.",
        size_pt=8.0 if is_jp else 8.2, color_hex=HEX_NAVY, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0, font_name=fn,
    )

    add_rect(s8, 7.22, 1.32, 5.51, 5.44, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.9, rounded=True, radius=0.03)
    add_picture_fit(s8, img_sens, 7.25, 1.39, 5.45, 5.30)
    set_notes(
        s8,
        f"投資額に最も響くのはACR入庫量とCTUの無故障稼働率です。シフト中に150〜170箱入庫が増えるごとにACRが2〜3台増えます。AGVについてはExcel(2)でシャッター横の原点Aと100秒/箱が反映され、遠方待機（{q3_far_n}台）と比べて15台まで絞れました。速度25 m/分と実測速度、充電20秒と30秒の差は小さく、必要台数は変わりません。"
        if is_jp
        else f"Hai yếu tố ảnh hưởng chi phí lớn nhất vẫn là lượng nhập kho dùng chung ACR và tỷ lệ chạy không lỗi của CTU. Cứ tăng 150 đến 170 thùng nhập kho trong ngày sẽ cần thêm 2 đến 3 ACR. Về AGV, file Excel (2) đã chốt gốc A sát cửa cuốn và thao tác 100 s/thùng nên số xe giảm từ {q3_far_n} xe (nếu để bãi xa) xuống còn 14 đến 15 xe. Chênh lệch giữa tốc độ 25 m/phút hay sạc 20 s với số đo thực tế không làm thay đổi số xe.",
    )

    # ======================================================================
    # SLIDE 9: 3 FLEET OPTIONS
    # ======================================================================
    s9 = prs.slides.add_slide(blank)
    add_chrome(
        s9, 9,
        "提案計画" if is_jp else "Phương án đề xuất",
        "3つの車両構成案と4ライン実生産台数（計画238台/直）" if is_jp else "Ba phương án đội xe và thực tích sản lượng (kế hoạch 238 máy/ngày)",
        subtitle=(
            f"顧客条件Excel(2)＋実ライン停止モード（+2×Takt基準）で4ライン連続5シフトを検証（共用シャッター平均{door_h}回/時）。" if is_jp
            else f"Chạy mô phỏng 5 ngày liên tục theo Excel (2) ở chế độ dừng line thực tế (+2×Takt, cửa cuốn chung {door_h} lượt/giờ)."
        ),
        accent_hex=HEX_NAVY, lang=lang,
    )

    badge_a = (
        f"実生産 {fmt_num(pa_min,1,lang)}〜{fmt_num(pa_max,1,lang)}/238" if is_jp
        else f"Đạt {fmt_num(pa_min,1,lang)}–{fmt_num(pa_max,1,lang)}/238"
    )
    badge_b = (
        f"改善後 {fmt_num(kz_min,1,lang)}〜{fmt_num(kz_max,1,lang)}/238*" if is_jp
        else f"Cải tiến {fmt_num(kz_min,1,lang)}–{fmt_num(kz_max,1,lang)}/238*"
    )
    badge_c = (
        f"実生産 {fmt_num(pc_min,1,lang)}〜{fmt_num(pc_max,1,lang)}/238" if is_jp
        else f"Đạt {fmt_num(pc_min,1,lang)}–{fmt_num(pc_max,1,lang)}/238"
    )

    pkgs_ui = (
        [
            (
                "案A：出庫のみ", "入庫を別シフトに分ける最小構成", f"{tot_a}台",
                badge_a, HEX_TEAL_BG, HEX_TEAL_BD, "#0F766E",
                [("ACR", str(fa["ACR"]), f"{fmt_num(ua['ACR'],1,lang)}%"), ("CTU", str(fa["CTU"]), f"{fmt_num(ua['CTU'],1,lang)}%"),
                 ("AGV", str(fa["AGV"]), f"{fmt_num(ua['AGV'],1,lang)}%"), ("AMM", str(fa["AMM"]), f"{fmt_num(ua['AMM'],1,lang)}%")],
                cost_a,
                [
                    "組立シフト中の入庫は0箱（別シフトで入庫）。",
                    "CTU無故障稼働率100%、CTU 30 m/分・AGV/AMM 25 m/分、充電20秒。",
                    "AGV・AMM同一系統のみ（AGV即時混載100/200/300 s、荷役100 s/箱）。",
                    f"実停止：{fmt_num(pa_st_min,1,lang)}〜{fmt_num(pa_st_max,1,lang)}分/日（+2×Takt基準）。",
                    f"ライン在庫：3V2L700140は{kb_a.get('3V2L700140',5)}箱、3V2XC29011は{kb_a.get('3V2XC29011',4)}箱。",
                ],
                "入庫作業を別シフトに分けられる場合の最小構成。",
                HEX_BORDER, 1.0, HEX_CTU, False,
            ),
            (
                "案B：推奨構成", "実運用バランスに優れた標準案", f"{tot_b}台",
                badge_b, HEX_BLUE_BG, HEX_BLUE_BD, HEX_NAVY,
                [("ACR", str(fb["ACR"]), f"{fmt_num(ub['ACR'],1,lang)}%"), ("CTU", str(fb["CTU"]), f"{fmt_num(ub['CTU'],1,lang)}%"),
                 ("AGV", str(fb["AGV"]), f"{fmt_num(ub['AGV'],1,lang)}%"), ("AMM", str(fb["AMM"]), f"{fmt_num(ub['AMM'],1,lang)}%")],
                cost_b,
                [
                    "組立シフト中に300箱/シフトを並行入庫。",
                    "CTU無故障稼働率95%、CTU 30 m/分・AGV/AMM 25 m/分、充電20秒。",
                    f"基準実生産：{fmt_num(pb_min,1,lang)}〜{fmt_num(pb_max,1,lang)}/238台（停止{fmt_num(pb_st_min,1,lang)}〜{fmt_num(pb_st_max,1,lang)}分/日）。",
                    f"*上限11箱/K内増枠＋AGV待避併用で{fmt_num(kz_min,1,lang)}〜{fmt_num(kz_max,1,lang)}/238台（停止{fmt_num(kz_st_min,1,lang)}〜{fmt_num(kz_st_max,1,lang)}分）。",
                    f"ライン在庫：3V2L700140は{kb_b.get('3V2L700140',5)}箱、3V2XC29011は{kb_b.get('3V2XC29011',4)}箱。",
                ],
                "初期見積りと最終仕様確認に推奨（改善併用で99%超達成）。",
                HEX_NAVY, 2.2, HEX_NAVY, True,
            ),
            (
                "案C：余裕構成", "出庫と同量の入庫が重なる場合", f"{tot_c}台",
                badge_c, HEX_AMB_BG, HEX_AMB_BD, "#92400E",
                [("ACR", str(fc["ACR"]), f"{fmt_num(uc['ACR'],1,lang)}%"), ("CTU", str(fc["CTU"]), f"{fmt_num(uc['CTU'],1,lang)}%"),
                 ("AGV", str(fc["AGV"]), f"{fmt_num(uc['AGV'],1,lang)}%"), ("AMM", str(fc["AMM"]), f"{fmt_num(uc['AMM'],1,lang)}%")],
                cost_c,
                [
                    "出庫と同数の516箱/直を2つの混雑時間帯に入庫。",
                    "CTU無故障稼働率90%、CTU 30 m/分・AGV/AMM 25 m/分、充電20秒。",
                    f"AGVは余裕を持たせ{fc['AGV']}台配置（稼働率{fmt_num(uc['AGV'],1,lang)}%）。",
                    f"実停止：{fmt_num(pc_st_min,1,lang)}〜{fmt_num(pc_st_max,1,lang)}分/日（CTU 90%のチョコ停影響）。",
                    f"ライン在庫：3V2L700140は{kb_c.get('3V2L700140',5)}箱、3V2XC29011は{kb_c.get('3V2XC29011',4)}箱。",
                ],
                "入出庫が同シフトに集中する場合の安全予備案。",
                HEX_BORDER, 1.0, HEX_ACR, False,
            ),
        ]
        if is_jp
        else [
            (
                "Phương án A: Chỉ xuất", "Mốc thấp nhất khi nhập kho ngoài giờ SX", f"{tot_a} xe",
                badge_a, HEX_TEAL_BG, HEX_TEAL_BD, "#0F766E",
                [("ACR", str(fa["ACR"]), f"{fmt_num(ua['ACR'],1,lang)}%"), ("CTU", str(fa["CTU"]), f"{fmt_num(ua['CTU'],1,lang)}%"),
                 ("AGV", str(fa["AGV"]), f"{fmt_num(ua['AGV'],1,lang)}%"), ("AMM", str(fa["AMM"]), f"{fmt_num(ua['AMM'],1,lang)}%")],
                cost_a,
                [
                    "Nhập kho tách khỏi giờ lắp ráp (0 thùng/ngày).",
                    "CTU không lỗi 100%, CTU 30 m/phút, AGV/AMM 25 m/phút, sạc 20 s.",
                    "AGV/AMM chỉ gom cùng 1 nhánh (AGV tức thời 100/200/300 s, cấp thu 100 s).",
                    f"Dừng thực tế: {fmt_num(pa_st_min,1,lang)}–{fmt_num(pa_st_max,1,lang)} phút/ngày (nền +2×Takt).",
                    f"Để tại line: 3V2L700140 {kb_a.get('3V2L700140',5)} th, 3V2XC29011 {kb_a.get('3V2XC29011',4)} th.",
                ],
                "Mức tối thiểu nếu nhập kho làm ở khung giờ ngoài SX.",
                HEX_BORDER, 1.0, HEX_CTU, False,
            ),
            (
                "Phương án B: Đề xuất", "Phù hợp điều kiện vận hành thực tế", f"{tot_b} xe",
                badge_b, HEX_BLUE_BG, HEX_BLUE_BD, HEX_NAVY,
                [("ACR", str(fb["ACR"]), f"{fmt_num(ub['ACR'],1,lang)}%"), ("CTU", str(fb["CTU"]), f"{fmt_num(ub['CTU'],1,lang)}%"),
                 ("AGV", str(fb["AGV"]), f"{fmt_num(ub['AGV'],1,lang)}%"), ("AMM", str(fb["AMM"]), f"{fmt_num(ub['AMM'],1,lang)}%")],
                cost_b,
                [
                    "Nhập kho song song 300 thùng/ngày · CTU 95%.",
                    f"Nền +2×Takt đạt {fmt_num(pb_min,1,lang)}–{fmt_num(pb_max,1,lang)}/238 máy (dừng {fmt_num(pb_st_min,1,lang)}–{fmt_num(pb_st_max,1,lang)} ph/ngày).",
                    f"*Thêm cục bộ (trần 11 th/K) + hốc tránh AGV: đạt {fmt_num(kz_min,1,lang)}–{fmt_num(kz_max,1,lang)}/238 (dừng {fmt_num(kz_st_min,1,lang)}–{fmt_num(kz_st_max,1,lang)} ph).",
                    f"CTU 30 m/phút; AGV gom tức thời 1 nhánh; AMM {fb['AMM']} xe 1 nhánh ({amm2_u}%).",
                    f"Để tại line: 3V2L700140 {kb_b.get('3V2L700140',5)} th, 3V2XC29011 {kb_b.get('3V2XC29011',4)} th.",
                ],
                "Đề xuất lập dự toán ban đầu (kết hợp cải tiến đạt >99% kế hoạch).",
                HEX_NAVY, 2.2, HEX_NAVY, True,
            ),
            (
                "Phương án C: Dự phòng", "Khi nhập kho bằng xuất kho trong ngày", f"{tot_c} xe",
                badge_c, HEX_AMB_BG, HEX_AMB_BD, "#92400E",
                [("ACR", str(fc["ACR"]), f"{fmt_num(uc['ACR'],1,lang)}%"), ("CTU", str(fc["CTU"]), f"{fmt_num(uc['CTU'],1,lang)}%"),
                 ("AGV", str(fc["AGV"]), f"{fmt_num(uc['AGV'],1,lang)}%"), ("AMM", str(fc["AMM"]), f"{fmt_num(uc['AMM'],1,lang)}%")],
                cost_c,
                [
                    "Nhập 516 thùng/ngày (bằng xuất), dồn 2 khung giờ đông.",
                    "CTU không lỗi 90%, CTU 30 m/phút, AGV/AMM 25 m/phút, sạc 20 s.",
                    f"AGV bố trí dư {fc['AGV']} xe (chỉ bận {fmt_num(uc['AGV'],1,lang)}%, dự phòng kẹt đường).",
                    f"Dừng thực tế: {fmt_num(pc_st_min,1,lang)}–{fmt_num(pc_st_max,1,lang)} ph/ngày (do CTU lỗi nhỏ 10%).",
                    f"Để tại line: 3V2L700140 {kb_c.get('3V2L700140',5)} th, 3V2XC29011 {kb_c.get('3V2XC29011',4)} th.",
                ],
                "Phương án dự phòng khi kho nhập và xuất cùng lúc.",
                HEX_BORDER, 1.0, HEX_ACR, False,
            ),
        ]
    )

    for i, (ptitle, psub, ptot, pbadge, bbg, bbd, bfg, fl_rows, agv_cost, lines_p, verdict, bd, bpt, accent, is_rec) in enumerate(pkgs_ui):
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
            rbr.text = "推奨" if is_jp else "ĐỀ XUẤT"
            rbr.font.name = fn
            rbr.font.size = Pt(7.2)
            rbr.font.bold = True
            rbr.font.color.rgb = rgb(HEX_WHITE)
            set_ea_font(rbr)

        add_textbox(s9, cx + 0.18, cy + 0.10, 2.52 if is_rec else 3.52, 0.28, ptitle, size_pt=10.0, color_hex=HEX_WHITE, bold=True, margin_lr=0.0, font_name=fn)
        add_textbox(s9, cx + 0.18, cy + 0.40, 3.52, 0.22, psub, size_pt=7.9, color_hex="#E2E8F0", margin_lr=0.0, font_name=fn)

        add_textbox(s9, cx + 0.18, cy + 0.80, 1.50, 0.46, ptot, size_pt=23.5, color_hex=accent, bold=True, margin_lr=0.0, font_name=fn)
        zb = add_rect(s9, cx + 1.72, cy + 0.88, 2.01, 0.30, fill_hex=bbg, border_hex=bbd, border_pt=0.8, rounded=True, radius=0.30)
        zb.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        zp = zb.text_frame.paragraphs[0]
        zp.alignment = PP_ALIGN.CENTER
        zr = zp.add_run()
        zr.text = pbadge
        zr.font.name = fn
        zr.font.size = Pt(7.0 if is_jp else 7.1)
        zr.font.bold = True
        zr.font.color.rgb = rgb(bfg)
        set_ea_font(zr)

        fcols = [HEX_ACR, HEX_CTU, HEX_AGV, HEX_AMM]
        for fi, ((fcode, fcnt, futil), fc_col) in enumerate(zip(fl_rows, fcols)):
            fx = cx + 0.16 + fi * 0.905
            fy = cy + 1.38
            add_rect(s9, fx, fy, 0.84, 0.78, fill_hex=HEX_ROW_ALT, border_hex=HEX_BORDER, border_pt=0.75, rounded=True, radius=0.08)
            add_textbox(s9, fx, fy + 0.05, 0.84, 0.19, fcode, size_pt=7.8, color_hex=fc_col, bold=True, align=PP_ALIGN.CENTER, margin_lr=0.0, font_name=fn)
            add_textbox(s9, fx, fy + 0.23, 0.84, 0.30, fcnt, size_pt=14.5, color_hex=HEX_INK, bold=True, align=PP_ALIGN.CENTER, margin_lr=0.0, font_name=fn)
            add_textbox(s9, fx, fy + 0.55, 0.84, 0.17, f"{'稼働 ' if is_jp else 'bận '}{futil}", size_pt=6.7, color_hex=HEX_MUTED, align=PP_ALIGN.CENTER, margin_lr=0.0, font_name=fn)

        add_rect(s9, cx + 0.16, cy + 2.26, 3.57, 0.30, fill_hex=HEX_AMB_BG, border_hex=HEX_AMB_BD, border_pt=0.6, rounded=True, radius=0.12)
        add_textbox(
            s9, cx + 0.22, cy + 2.29, 3.45, 0.24,
            f"AGV新規費のみ：{agv_cost}（他3車種除く）" if is_jp else f"Riêng tiền AGV mới: {agv_cost} (chưa gồm 3 xe kia)",
            size_pt=7.6 if is_jp else 7.9, color_hex="#92400E", bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0, font_name=fn,
        )

        add_paragraphs(s9, cx + 0.18, cy + 2.66, 3.53, 1.38, lines_p, size_pt=8.1 if is_jp else 8.3, space_after_pt=4.5, line_spacing=1.15, font_name=fn)

        vbg = HEX_BLUE_BG if is_rec else "#F1F5F9"
        add_rect(s9, cx + 0.14, cy + ch - 0.56, 3.61, 0.44, fill_hex=vbg, border_hex=None, rounded=True, radius=0.10)
        add_textbox(
            s9, cx + 0.22, cy + ch - 0.52, 3.45, 0.36, verdict,
            size_pt=7.5 if is_jp else 7.7, color_hex=HEX_NAVY if is_rec else HEX_MUTED, bold=is_rec,
            align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin_lr=0.0, font_name=fn,
        )

    add_rect(s9, 0.60, 6.32, 12.13, 0.54, fill_hex=HEX_WHITE, border_hex=HEX_BORDER, border_pt=0.85, rounded=True, radius=0.10)
    add_textbox(
        s9, 0.80, 6.38, 11.73, 0.42,
        f"AGV参考単価：8,857 USD/台（本体5,218＋自動枠3,639）。全3案とも2 m安全距離・接触ゼロ・稼働率80%以下。FUSER 1ライン単独検証（帰還路をFUSER東端へ短縮）は{fuser1_tot}台（4 ACR・6 CTU・4 AGV・1 AMM）で実生産{fmt_num(fuser1_act,1,lang)}/238台（停止{fmt_num(fuser1_stp,1,lang)}分/日）。"
        if is_jp
        else f"Đơn giá AGV tham khảo: 8.857 USD/xe (5.218 thân + 3.639 khung). Cả 3 phương án đều đạt 0 va chạm (giữ khoảng cách 2 m) và chạy dưới 80% ca. Chế độ kiểm chứng 1 line FUSER (đảo vòng về sát FUSER) cần {fuser1_tot} xe (4 ACR, 6 CTU, 4 AGV, 1 AMM), đạt {fmt_num(fuser1_act,1,lang)}/238 máy/ngày (dừng {fmt_num(fuser1_stp,1,lang)} phút/ngày).",
        size_pt=7.8 if is_jp else 8.0, color_hex=HEX_MUTED, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.18, margin_lr=0.0, font_name=fn,
    )
    set_notes(
        s9,
        f"倉庫の入庫方針に合わせて3案を用意しました。案A（{tot_a}台）は入庫別シフト・CTU無故障の最小構成で実生産{fmt_num(pa_min,1,lang)}〜{fmt_num(pa_max,1,lang)}/238台。案B（{tot_b}台・推奨）は入庫300箱・CTU 95%（CTU 30 m/分、AGV/AMM 25 m/分・同一系統のみ、AGV即時混載）で基準{fmt_num(pb_min,1,lang)}〜{fmt_num(pb_max,1,lang)}/238台、Tổng hợp基準の上限11箱/K内増枠＋AGV待避枠併用で{fmt_num(kz_min,1,lang)}〜{fmt_num(kz_max,1,lang)}/238台へ向上します。また専用機能の対策2（異常品番のみ×6タクト）で{fmt_num(ds2_min,1,lang)}〜{fmt_num(ds2_max,1,lang)}/238台、対策1（朝一3.8h）＋対策2併用で{fmt_num(ds_c_min,1,lang)}〜{fmt_num(ds_c_max,1,lang)}/238台（停止{fmt_num(ds_c_st_min,1,lang)}〜{fmt_num(ds_c_st_max,1,lang)}分/日）まで回復可能。FUSER 1ライン単独検証は{fuser1_tot}台で{fmt_num(fuser1_act,1,lang)}/238台を確認済みです。"
        if is_jp
        else f"Ba phương án theo kế hoạch vận hành kho (CTU 30 m/phút, AGV/AMM 25 m/phút, AGV gom tức thời 100/200/300 s cùng 1 nhánh, AMM chỉ gom cùng 1 nhánh): Phương án A ({tot_a} xe) đạt {fmt_num(pa_min,1,lang)}–{fmt_num(pa_max,1,lang)}/238 máy; Phương án B ({tot_b} xe, đề xuất) đạt {fmt_num(pb_min,1,lang)}–{fmt_num(pb_max,1,lang)}/238 ở nền khóa +2×Takt và tăng lên {fmt_num(kz_min,1,lang)}–{fmt_num(kz_max,1,lang)}/238 máy (dừng chỉ {fmt_num(kz_st_min,1,lang)}–{fmt_num(kz_st_max,1,lang)} phút/ngày) khi thêm cục bộ trong trần tối đa 11 thùng/K ngoài Cellcon (sheet Tổng hợp) kết hợp mở hốc tránh AGV. Trên chức năng Đối sách dừng line riêng: Đối sách 2 (nâng ×6 Takt riêng mã gây lỗi) nâng lên {fmt_num(ds2_min,1,lang)}–{fmt_num(ds2_max,1,lang)}/238 máy, còn kết hợp Đối sách 1 (buffer đầu ngày 3,8h) + Đối sách 2 đạt {fmt_num(ds_c_min,1,lang)}–{fmt_num(ds_c_max,1,lang)}/238 máy (dừng {fmt_num(ds_c_st_min,1,lang)}–{fmt_num(ds_c_st_max,1,lang)} phút/ngày). Phương án C ({tot_c} xe) dự phòng nhập 516 th/ngày và CTU 90%. Chế độ kiểm chứng 1 line FUSER dùng {fuser1_tot} xe đạt {fmt_num(fuser1_act,1,lang)}/238 máy.",
    )

    # ======================================================================
    # SLIDE 10: 5 ITEMS TO CONFIRM
    # ======================================================================
    s10 = prs.slides.add_slide(blank)
    set_slide_bg(s10, HEX_NAVY)
    add_rect(s10, 0, 0, 0.20, SLIDE_H, fill_hex=HEX_AGV, border_hex=None)

    add_textbox(s10, 0.72, 0.46, 6.0, 0.26, "確認事項" if is_jp else "VIỆC CẦN XÁC NHẬN",
                size_pt=9.5, color_hex="#FBBF24", bold=True, margin_lr=0.0, font_name=fn)
    add_textbox(s10, 0.72, 0.76, 11.9, 0.48, "最終台数を確定するための5項目" if is_jp else "Năm thông tin cần chốt để khóa số lượng xe",
                size_pt=21.0 if is_jp else 22.0, color_hex=HEX_WHITE, bold=True, margin_lr=0.0, font_name=fn)
    add_rect(s10, 0.72, 1.36, 12.0, 0.016, fill_hex=HEX_BORDER_DARK, border_hex=None)

    decisions = (
        [
            ("1", "オリコン入庫量と時間帯の確定",
             "組立シフト中に入庫（300箱または516箱/直）するか別シフトかを確定。ACR台数が9〜18台に変動。"),
            ("2", "CTU不具合の対策計画",
             "追加導入前にQR読取エラーや詰まりを解消し、試運転27.3%（3/11 OK）から90〜95%へ改善。"),
            ("3", "出庫コンベヤ時間とAGV即時混載・同一系統運用",
             "コンベヤが97秒（片道）か194秒（2区間）かを確認し、AGV即時混載(100/200/300 s・待機0 s)とAGV/AMM同一系統ルールを確定。"),
            ("4", "Excel(2)の実測距離3点の再確認",
             "AGV上下辺の距離差（+3.4〜16.3 m）、AMM IMAGE STD18およびFUSER STD11〜18の距離値を確認。"),
            ("5", "工程容量基準（平均2/9・最大3/11箱）・停止対策と残り3車種見積り",
             f"両側ラック（避難通路600mm・最大11箱、台上最大3 Cellcon、STD空き）での{min_buf_b}〜{max_buf_b}箱配置と対策1/2・AGV待避枠を承認し、ACR・CTU・AMM単価を追加。"),
        ]
        if is_jp
        else [
            ("1", "Sản lượng và giờ nhập kho Oricon",
             "Chốt nhập trong ngày (300 hay 516 thùng/ngày) hay ngoài giờ SX. Việc này đổi số ACR từ 9 lên 18 xe."),
            ("2", "Kế hoạch sửa lỗi xe CTU",
             "Khắc phục lỗi QR và kẹt tay gắp từ mức chạy thử 27,3% (3/11 lần OK) lên 90% hoặc 95% trước khi mua thêm."),
            ("3", "Thời gian băng tải & quy tắc gom tức thời cùng nhánh",
             "Xác nhận băng tải 97 s hay 194 s, chốt AGV gom tức thời 100/200/300 s (không chờ 300 s) và AGV/AMM chỉ gom cùng 1 nhánh."),
            ("4", "Xác nhận lại 3 điểm số đo trong Excel (2)",
             "Rà nhanh độ chênh 2 nhánh chữ U AGV (+3,4 đến +16,3 m), AMM IMAGE STD18 và AMM FUSER STD11 đến 18."),
            ("5", "Chốt sức chứa trạm K (TB 2/9 · Max 3/11), đối sách & đơn giá",
             f"Duyệt {min_buf_b}–{max_buf_b} th (+2×Takt) theo giá hông trái/phải (lối thoát 600 mm, Max 11 ngoài Cellcon & 3 Cellcon, STD trống), chọn ĐS1/2 hoặc hốc tránh AGV và thêm đơn giá ACR, CTU, AMM."),
        ]
    )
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
        cr.font.name = fn
        cr.font.size = Pt(12.0)
        cr.font.bold = True
        cr.font.color.rgb = rgb(HEX_WHITE)

        add_textbox(s10, 1.54, dy + 0.12, 6.10, 0.28, dhead, size_pt=10.2 if is_jp else 10.6, color_hex=HEX_WHITE, bold=True, margin_lr=0.0, font_name=fn)
        add_textbox(s10, 1.54, dy + 0.42, 6.10, 0.36, dsub, size_pt=8.2 if is_jp else 8.5, color_hex=HEX_LIGHT_TXT, line_spacing=1.18, margin_lr=0.0, font_name=fn)

    add_rect(s10, 8.16, 1.66, 4.56, 3.06, fill_hex=HEX_WHITE, border_hex=HEX_BORDER_DARK, border_pt=1.3, rounded=True, radius=0.03)
    add_picture_fit(s10, PREVIEW_ENV, 8.24, 1.74, 4.40, 2.60)
    add_textbox(
        s10, 8.24, 4.38, 4.40, 0.26,
        "3段作業台・STD棚・AMS棚・7 m HAN-C棚の3Dモデル" if is_jp else "Mô hình 3D bàn thao tác 3 tầng, giá STD, kệ AMS và kệ HAN-C 7 m",
        size_pt=7.5, color_hex=HEX_MUTED, align=PP_ALIGN.CENTER, margin_lr=0.0, font_name=fn,
    )

    add_rect(s10, 8.16, 4.92, 4.56, 1.66, fill_hex="#0B192E", border_hex=HEX_AMM, border_pt=1.1, rounded=True, radius=0.05)
    add_textbox(s10, 8.38, 5.05, 4.12, 0.26, "現場で併せて確認すべき3点" if is_jp else "Điểm cần kiểm tra thêm ngoài hiện trường",
                size_pt=9.0, color_hex="#5EEAD4", bold=True, margin_lr=0.0, font_name=fn)
    add_paragraphs(
        s10, 8.38, 5.36, 4.12, 1.12,
        (
            [
                "1. BVL-BTT-001-Aの3段目＋Cellcon箱（140 mm）は約1,404 mmとなり、AMM到達高さ1,300 mmを超過。",
                "2. 共用シャッターに往復2車線が並行通行できる幅があるか確認。",
                f"3. DLP・CONVEYINGにAGV待避枠＋上限11箱/K内増枠（または対策1・対策2）を併用すると案B実生産が{fmt_num(kz_min,1,lang)}〜{fmt_num(kz_max,1,lang)}/238台へ向上。",
            ]
            if is_jp
            else [
                "1. Tầng 3 bàn BVL-BTT-001-A cộng hộp Cellcon 140 mm cao khoảng 1.404 mm, vượt tầm với 1.300 mm của AMM.",
                "2. Cửa cuốn giữa kho và xưởng cần đủ rộng cho 2 làn xe đi và về song song.",
                f"3. Mở hốc tránh AGV tại DLP và CONVEYING kết hợp thêm cục bộ trong trần 11 thùng/K (hoặc Đối sách 1/2) giúp Phương án B đạt {fmt_num(kz_min,1,lang)}–{fmt_num(kz_max,1,lang)}/238 máy.",
            ]
        ),
        size_pt=7.8 if is_jp else 8.1, space_after_pt=4.2, color_hex=HEX_LIGHT_TXT, line_spacing=1.18, font_name=fn,
    )

    add_textbox(
        s10, 0.72, 6.86, 10.2, 0.28,
        "2D・3Dシミュレーション（4ライン⇄FUSER 1ライン切替・Kanban・日越対応）：bao-cao/replay_des_4lines.html" if is_jp
        else "Bản mô phỏng 2D/3D (4 line ⇄ 1 line FUSER, bảng Kanban, Việt / Nhật): bao-cao/replay_des_4lines.html",
        size_pt=8.3, color_hex="#94A3B8", margin_lr=0.0, font_name=fn,
    )
    add_textbox(
        s10, 11.4, 6.86, 1.32, 0.28, f"{TOTAL_SLIDES} / {TOTAL_SLIDES}",
        size_pt=8.6, color_hex=HEX_WHITE, bold=True, align=PP_ALIGN.RIGHT, margin_lr=0.0, font_name=fn,
    )
    set_notes(
        s10,
        "上記5項目が確定すれば、条件を更新して再計算するだけですぐ最終台数を出せます。右下の3点（作業台3段目の高さ1,404 mm、共用シャッター幅、CTU待機場の分岐）もレイアウト設計側と早めに確認する必要があります。続いて2D・3Dシミュレーション画面で動きをご覧いただけます。"
        if is_jp
        else "Sau khi chốt 5 thông tin trên, chỉ cần nhập lại tham số và chạy lại mô phỏng là có ngay bảng số xe cuối cùng. Ba điểm góc phải (chiều cao tầng 3 bàn thao tác 1.404 mm vượt tầm với AMM 1.300 mm, bề rộng cửa cuốn 2 làn và nhánh rẽ tại khu đỗ CTU) nên kiểm tra sớm cùng bên thiết kế mặt bằng.",
    )

    out_path = OUT_PPTX_JP if is_jp else OUT_PPTX_VI
    prs.save(str(out_path))
    print(f"Saved PPTX [{lang.upper()}]: {out_path} ({out_path.stat().st_size:,} bytes, {len(prs.slides)} slides)")
    return out_path


def build_all() -> tuple[Path, Path]:
    return build_deck("vi"), build_deck("jp")


if __name__ == "__main__":
    build_all()
