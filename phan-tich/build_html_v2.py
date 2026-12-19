"""
Build the self-contained interactive Vietnamese engineering report:
  bao-cao/ban-do-lien-ket-v2.html

Reads from:
  - phan-tich/verification_report.json (Phase 1 Excel v2 BOM & 80-station audit)
  - mo-phong-des/des_report.json (Phase 2 DES v4.0/v4.1 2.0 m ControlPoint results)
  - Primary evidence images extracted from read-only Excel & MP4 files.
"""

from __future__ import annotations

import base64
import html
import io
import json
import os
import sys
import zipfile
from typing import Any

import cv2
from PIL import Image

_ROOT_STR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _ROOT_STR not in sys.path:
    sys.path.insert(0, _ROOT_STR)

import project_paths as pp  # noqa: E402

ROOT_DIR = str(pp.ROOT_DIR)
OUT_DIR = str(pp.PHAN_TICH_DIR)

SRC_EXCEL = str(pp.EXCEL_SRC)
SRC_FLEXSIM = str(pp.FLEXSIM_XLSX)
SRC_VIDEO = str(pp.VIDEO_SRC)

IN_JSON = str(pp.VERIF_REPORT_JSON)
DES_JSON = str(pp.DES_REPORT_JSON)
OUT_HTML = str(pp.HTML_V2)
pp.REPORT_DIR.mkdir(parents=True, exist_ok=True)


def fmt_vi(val: float, decimals: int = 2) -> str:
    """Format number in Vietnamese convention (dot thousands, comma decimal)."""
    s = f"{val:,.{decimals}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def img_bytes_to_data_uri(raw: bytes, max_w: int = 1080, quality: int = 76, bg=(255, 255, 255)) -> str:
    im = Image.open(io.BytesIO(raw))
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        canvas = Image.new("RGB", im.size, bg)
        rgba = im.convert("RGBA")
        canvas.paste(rgba, mask=rgba.split()[3])
        im = canvas
    else:
        im = im.convert("RGB")
    if im.width > max_w:
        nh = max(1, round(im.height * (max_w / im.width)))
        im = im.resize((max_w, nh), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def video_frame_to_data_uri(cap: cv2.VideoCapture, sec: float, max_w: int = 1080, quality: int = 75, crop_right_sidebar: bool = True) -> str:
    cap.set(cv2.CAP_PROP_POS_MSEC, sec * 1000.0)
    ok, frame = cap.read()
    if not ok:
        raise RuntimeError(f"Failed to read video frame at {sec}s")
    if crop_right_sidebar:
        # Remove Teams participant avatars bar on the right (x > 87%)
        frame = frame[:, : int(frame.shape[1] * 0.872)]
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    im = Image.fromarray(rgb)
    if im.width > max_w:
        nh = max(1, round(im.height * (max_w / im.width)))
        im = im.resize((max_w, nh), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def load_evidence_images() -> dict[str, str]:
    """Extract and compress primary evidence directly from the 3 read-only sources."""
    imgs: dict[str, str] = {}
    with zipfile.ZipFile(SRC_EXCEL) as z1:
        imgs["kyocera_table"] = img_bytes_to_data_uri(z1.read("xl/media/image6.png"), max_w=1120, quality=78)
        imgs["amm_robot"] = img_bytes_to_data_uri(z1.read("xl/media/image7.png"), max_w=420, quality=82, bg=(248, 250, 252))
        imgs["uline_single"] = img_bytes_to_data_uri(z1.read("xl/media/image10.png"), max_w=1080, quality=80)
        imgs["han_c_rack"] = img_bytes_to_data_uri(z1.read("xl/media/image16.png"), max_w=1120, quality=78)
    with zipfile.ZipFile(SRC_FLEXSIM) as z2:
        imgs["flex_table"] = img_bytes_to_data_uri(z2.read("xl/media/image1.png"), max_w=1080, quality=78)
        imgs["flex_param"] = img_bytes_to_data_uri(z2.read("xl/media/image2.png"), max_w=1040, quality=78)
        imgs["flex_overview"] = img_bytes_to_data_uri(z2.read("xl/media/image3.png"), max_w=1080, quality=78)
        imgs["flex_stop1"] = img_bytes_to_data_uri(z2.read("xl/media/image4.png"), max_w=1020, quality=74)
        imgs["flex_1x1"] = img_bytes_to_data_uri(z2.read("xl/media/image5.png"), max_w=1060, quality=78)
        imgs["flex_3x5"] = img_bytes_to_data_uri(z2.read("xl/media/image6.png"), max_w=1080, quality=80)

    cap = cv2.VideoCapture(SRC_VIDEO)
    try:
        imgs["vid_stop2"] = video_frame_to_data_uri(cap, 450, max_w=1000, quality=74)
        imgs["vid_log195"] = video_frame_to_data_uri(cap, 1170, max_w=1060, quality=76)
        imgs["vid_excel_warn"] = video_frame_to_data_uri(cap, 1380, max_w=1060, quality=76)
        imgs["vid_layout_wh"] = video_frame_to_data_uri(cap, 1470, max_w=1080, quality=78)
        imgs["vid_layout_lines"] = video_frame_to_data_uri(cap, 1500, max_w=1080, quality=78)
    finally:
        cap.release()
    return imgs


# ---------------------------------------------------------------------------
# Inline SVG Generators (crisp vector engineering schematics & charts)
# ---------------------------------------------------------------------------
def svg_factory_layout_2x2() -> str:
    """Clean schematic of Total layout.2: 1-way clockwise AMS conveyor loop, 2 ACR + 3 CTU/AMM/AGV charging points, 1-lane 2x2 U-lines."""
    return """<svg viewBox="0 0 980 426" class="svg-diagram" role="img" aria-label="Sơ đồ luồng giao thông thực tế trên Total layout.2 và mô phỏng 4 line AMS">
  <defs>
    <marker id="arr-g" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M0 1 L10 5 L0 9 z" fill="#16a34a"/>
    </marker>
    <marker id="arr-r" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M0 1 L10 5 L0 9 z" fill="#dc2626"/>
    </marker>
    <marker id="arr-b" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M0 1 L10 5 L0 9 z" fill="#1d4ed8"/>
    </marker>
    <marker id="arr-s" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
      <path d="M0 1 L10 5 L0 9 z" fill="#334155"/>
    </marker>
    <pattern id="grid20" width="20" height="20" patternUnits="userSpaceOnUse">
      <path d="M 20 0 L 0 0 0 20" fill="none" stroke="#e2e8f0" stroke-width="0.6"/>
    </pattern>
  </defs>
  <rect x="0" y="0" width="980" height="426" rx="10" fill="#f8fafc" stroke="#cbd5e1"/>
  <rect x="12" y="34" width="448" height="334" fill="url(#grid20)" stroke="#cbd5e1" stroke-dasharray="4 3"/>
  <rect x="468" y="34" width="500" height="334" fill="url(#grid20)" stroke="#cbd5e1" stroke-dasharray="4 3"/>

  <!-- Zone headers -->
  <text x="24" y="23" font-size="11.5" font-weight="700" fill="#334155">KHU KHO AMS DỌC (Block 2 &amp; 3 · 1 vòng băng tải ↻ · sạc ACR/CTU/AMM/AGV)</text>
  <text x="480" y="23" font-size="11.5" font-weight="700" fill="#334155">XƯỞNG LẮP RÁP 4 LINE AMS — LƯỚI 2×2 (đường 1 làn không vượt)</text>

  <!-- Dividing wall + shutter doors -->
  <line x1="464" y1="34" x2="464" y2="368" stroke="#0f172a" stroke-width="4"/>
  <!-- Active single shared shutter door -->
  <rect x="456" y="138" width="16" height="48" rx="2" fill="#dc2626" stroke="#7f1d1d" stroke-width="1.5"/>
  <rect x="408" y="114" width="112" height="16" rx="3" fill="#ffffff" fill-opacity="0.94" stroke="#fecaca"/>
  <text x="464" y="125" font-size="9" font-weight="700" fill="#b91c1c" text-anchor="middle">1 CỬA CUỐN CHUNG</text>
  <rect x="418" y="190" width="92" height="24" rx="3" fill="#ffffff" fill-opacity="0.94" stroke="#fecaca"/>
  <text x="464" y="200" font-size="7.8" font-weight="600" fill="#991b1b" text-anchor="middle">203,6 lượt/h (PA B)</text>
  <text x="464" y="210" font-size="7.5" fill="#991b1b" text-anchor="middle">đỉnh 231/h · đi &amp; về</text>
  <!-- Unused second shutter door -->
  <rect x="458" y="302" width="12" height="28" rx="2" fill="#fca5a5" stroke="#b91c1c" stroke-dasharray="2 2"/>
  <text x="448" y="320" font-size="8.2" fill="#64748b" text-anchor="end">シャッタードア (chưa dùng)</text>

  <!-- EV yellow safety aisle -->
  <rect x="282" y="36" width="22" height="330" fill="#fef08a" opacity="0.72"/>
  <text x="293" y="54" font-size="9" font-weight="700" fill="#854d0e" text-anchor="middle">EV</text>

  <!-- ACR Block 3 (upper) & Block 2 (lower) -->
  <rect x="20" y="56" width="102" height="102" rx="5" fill="#dbeafe" stroke="#1d4ed8" stroke-width="1.5"/>
  <g fill="#64748b" opacity="0.55">
    <rect x="28" y="66" width="10" height="82"/><rect x="43" y="66" width="10" height="82"/>
    <rect x="58" y="66" width="10" height="82"/><rect x="73" y="66" width="10" height="82"/>
    <rect x="88" y="66" width="10" height="82"/><rect x="103" y="66" width="10" height="82"/>
  </g>
  <text x="71" y="111" font-size="10.5" font-weight="700" fill="#1e3a8a" text-anchor="middle">ACR Block 3</text>

  <rect x="20" y="176" width="102" height="102" rx="5" fill="#dbeafe" stroke="#1d4ed8" stroke-width="1.5"/>
  <g fill="#64748b" opacity="0.55">
    <rect x="28" y="186" width="10" height="82"/><rect x="43" y="186" width="10" height="82"/>
    <rect x="58" y="186" width="10" height="82"/><rect x="73" y="186" width="10" height="82"/>
    <rect x="88" y="186" width="10" height="82"/><rect x="103" y="186" width="10" height="82"/>
  </g>
  <text x="71" y="231" font-size="10.5" font-weight="700" fill="#1e3a8a" text-anchor="middle">ACR Block 2</text>

  <!-- 2 on-line ACR chargers (just North of Block 3 & Block 2 conveyor exits) -->
  <circle cx="127" cy="66" r="5" fill="#7c3aed" stroke="#dc2626" stroke-width="1.2"/><text x="127" y="68.5" font-size="6.2" font-weight="800" fill="#fff" text-anchor="middle">R</text>
  <circle cx="127" cy="186" r="5" fill="#7c3aed" stroke="#dc2626" stroke-width="1.2"/><text x="127" y="188.5" font-size="6.2" font-weight="800" fill="#fff" text-anchor="middle">R</text>

  <!-- 1-way clockwise AMS conveyor loop (West up ↑, North →, East down ↓, South ←) -->
  <rect x="132" y="58" width="26" height="222" rx="5" fill="#e2e8f0" stroke="#334155" stroke-width="1.6"/>
  <rect x="138" y="65" width="14" height="208" rx="3" fill="#f8fafc" stroke="#94a3b8" stroke-width="0.9"/>
  <!-- Clockwise arrows on loop (West ↑, East North half blue ↓ to CTU, East South half green ↓ to Inbound buffers) -->
  <line x1="135" y1="215" x2="135" y2="100" stroke="#1d4ed8" stroke-width="1.8" marker-end="url(#arr-b)"/>
  <line x1="155" y1="74" x2="155" y2="130" stroke="#1d4ed8" stroke-width="1.8" marker-end="url(#arr-b)"/>
  <line x1="155" y1="152" x2="155" y2="262" stroke="#16a34a" stroke-width="1.8" marker-end="url(#arr-g)"/>
  <!-- Inbound entry (East -> West into East leg heading South ↓) -->
  <rect x="180" y="72" width="76" height="22" rx="3" fill="#dcfce7" stroke="#16a34a" stroke-width="1.2"/>
  <text x="218" y="86" font-size="7.8" font-weight="700" fill="#15803d" text-anchor="middle">Cổng nhập kho</text>
  <line x1="180" y1="83" x2="160" y2="83" stroke="#16a34a" stroke-width="1.8" marker-end="url(#arr-g)"/>
  <text x="71" y="294" font-size="7.6" font-weight="700" fill="#1e3a8a" text-anchor="middle">Băng tải 1 chiều ↻</text>
  <text x="71" y="303" font-size="7.2" fill="#475569" text-anchor="middle">sức chứa 20 th</text>

  <!-- CTU exit & charging C -->
  <rect x="176" y="114" width="68" height="22" rx="4" fill="#1d4ed8"/>
  <text x="210" y="128" font-size="8.4" font-weight="700" fill="#fff" text-anchor="middle">Cửa xuất CTU</text>
  <circle cx="176" cy="212" r="9" fill="#0284c7" stroke="#0f172a"/><text x="176" y="215" font-size="8.5" font-weight="700" fill="#fff" text-anchor="middle">C</text>
  <text x="176" y="232" font-size="7.0" fill="#0369a1" text-anchor="middle">Sạc 20 s</text>

  <!-- System A (North): 4 parallel CELL-CON RACKs + grey linear-rail feeder robot strictly East of AMS conveyor (x=158) -->
  <rect x="160" y="254" width="8" height="44" rx="2" fill="#64748b" stroke="#0f172a" stroke-width="1"/>
  <rect x="171" y="256" width="42" height="8" rx="1.5" fill="#ccfbf1" stroke="#1e3a8a" stroke-width="1"/>
  <rect x="171" y="267" width="42" height="8" rx="1.5" fill="#ccfbf1" stroke="#1e3a8a" stroke-width="1"/>
  <rect x="171" y="278" width="42" height="8" rx="1.5" fill="#ccfbf1" stroke="#1e3a8a" stroke-width="1"/>
  <rect x="171" y="289" width="42" height="8" rx="1.5" fill="#ccfbf1" stroke="#1e3a8a" stroke-width="1"/>
  <text x="190" y="250" font-size="7.3" font-weight="700" fill="#1e3a8a" text-anchor="middle">4 giá CELL-CON</text>
  <!-- System B (South): 1 x HAN_C棚 7 m empty-HAN-CON gravity rack (PA 2: 8 tiers x 1 lane = 96 boxes) + purple spur -->
  <rect x="136" y="318" width="8" height="26" rx="2" fill="#7c3aed"/>
  <rect x="144" y="318" width="76" height="26" rx="4" fill="#d1fae5" stroke="#047857" stroke-width="1.5"/>
  <text x="182" y="329" font-size="7.8" font-weight="700" fill="#065f46" text-anchor="middle">HAN_C棚 7 m (PA 2)</text>
  <text x="182" y="339" font-size="6.7" fill="#047857" text-anchor="middle">8 tầng · 96 vỏ rỗng</text>
  <!-- AMM staging North of A (strictly West of EV strip at x=282) -->
  <rect x="234" y="252" width="44" height="20" rx="4" fill="#65a30d"/>
  <text x="256" y="265" font-size="8.0" font-weight="700" fill="#fff" text-anchor="middle">AMM (≤6)</text>
  <!-- Green Circle A aligned horizontally East of HAN_C棚, West of EV -->
  <circle cx="256" cy="331" r="8.5" fill="#65a30d" stroke="#0f2c3f" stroke-width="1.8"/><text x="256" y="334" font-size="8.0" font-weight="700" fill="#fff" text-anchor="middle">A</text>
  <text x="256" y="317" font-size="7.0" font-weight="600" fill="#047857" text-anchor="middle">Sạc 20s</text>
  <!-- System C (East across yellow EV aisle, clear of unused South shutter label): Empty Cellcon P/S sorter + Baffa -->
  <rect x="305" y="268" width="66" height="28" rx="4" fill="#ffedd5" stroke="#ea580c" stroke-width="1.3"/>
  <text x="338" y="280" font-size="7.2" font-weight="700" fill="#9a3412" text-anchor="middle">Phân loại P/S</text>
  <text x="338" y="290" font-size="6.6" fill="#c2410c" text-anchor="middle">+ Baffa cạnh EV</text>

  <!-- AGV staging A (measured directly in Excel v2: V+W 235–263 m) -->
  <rect x="318" y="54" width="112" height="42" rx="5" fill="#fef3c7" stroke="#d97706" stroke-width="1.5"/>
  <text x="374" y="70" font-size="9.8" font-weight="700" fill="#92400e" text-anchor="middle">AGV · Gốc vàng A</text>
  <text x="374" y="82" font-size="7.5" fill="#b45309" text-anchor="middle">V+W 235–263 m (−85,9 m)</text>
  <text x="374" y="92" font-size="7.2" fill="#92400e" text-anchor="middle">rẽ lên tại #33 · sạc 20 s</text>
  <circle cx="348" cy="112" r="8" fill="#facc15" stroke="#0f172a"/><text x="348" y="115" font-size="8" font-weight="700" fill="#0f172a" text-anchor="middle">A</text>

  <!-- Empty box return point 32 (CTU only, 13 s) -->
  <rect x="358" y="196" width="26" height="30" rx="2" fill="#22c55e" stroke="#14532d"/>
  <text x="371" y="214" font-size="8" font-weight="700" fill="#fff" text-anchor="middle">32</text>
  <text x="374" y="242" font-size="7.6" font-weight="600" fill="#166534" text-anchor="middle">Điểm 32: riêng CTU</text>
  <text x="374" y="252" font-size="7.3" fill="#475569" text-anchor="middle">trả vỏ Oricon (13 s)</text>

  <!-- OUTBOUND TRUNK (Green one-way) -->
  <path d="M 158 150 L 505 150" fill="none" stroke="#16a34a" stroke-width="2.6" marker-end="url(#arr-g)"/>
  <!-- AMM loop: Down from red return trunk -> AMM bay -> Charge A -> South west loop (<-) -> East face of HAN_C & 4 CELL-CON -> North merge up -->
  <path d="M 256 174 L 256 250 M 256 274 L 256 307" fill="none" stroke="#c2410c" stroke-width="1.5" stroke-dasharray="3 2"/>
  <path d="M 256 340 L 256 359 L 225 359 L 225 150" fill="none" stroke="#16a34a" stroke-width="2" marker-end="url(#arr-g)"/>
  <!-- AGV merge down -->
  <path d="M 356 112 L 395 112 L 408 150" fill="none" stroke="#d97706" stroke-width="2" marker-end="url(#arr-g)"/>

  <!-- 2x2 U-LINES in assembly hall -->
  <!-- Split upper & lower corridors -->
  <path d="M 505 150 L 525 112 L 944 112" fill="none" stroke="#16a34a" stroke-width="2.5" marker-end="url(#arr-g)"/>
  <path d="M 505 150 L 525 228 L 944 228" fill="none" stroke="#16a34a" stroke-width="2.5" marker-end="url(#arr-g)"/>

  <!-- Upper pair: FUSER -> CONVEYING ASSY -->
  <rect x="548" y="68" width="172" height="86" rx="6" fill="#eff6ff" stroke="#1d4ed8" stroke-width="1.8"/>
  <rect x="552" y="102" width="164" height="20" fill="#dcfce7" stroke="#86efac" stroke-dasharray="3 2"/>
  <text x="634" y="88" font-size="11.5" font-weight="700" fill="#1e3a8a" text-anchor="middle">FUSER (19,5 × 5,2 m)</text>
  <text x="634" y="115" font-size="8" font-weight="600" fill="#166534" text-anchor="middle">1 làn Tây→Đông · S1–10 / S11–20</text>
  <text x="634" y="141" font-size="8.5" fill="#334155" text-anchor="middle">127 mã · 20 người · 196,8 th/ngày</text>

  <rect x="744" y="68" width="176" height="86" rx="6" fill="#fff7ed" stroke="#c2410c" stroke-width="1.8"/>
  <rect x="748" y="102" width="168" height="20" fill="#dcfce7" stroke="#86efac" stroke-dasharray="3 2"/>
  <text x="832" y="88" font-size="11.5" font-weight="700" fill="#9a3412" text-anchor="middle">CONVEYING ASSY</text>
  <text x="832" y="115" font-size="8" font-weight="600" fill="#166534" text-anchor="middle">1 làn Tây→Đông · S1–10 / S11–20</text>
  <text x="832" y="141" font-size="8.5" fill="#334155" text-anchor="middle">139 mã · 20 người · 353,2 th/ngày</text>

  <!-- Lower pair: DLP -> IMAGE -->
  <rect x="548" y="184" width="172" height="86" rx="6" fill="#fef2f2" stroke="#be123c" stroke-width="1.8"/>
  <rect x="552" y="218" width="164" height="20" fill="#dcfce7" stroke="#86efac" stroke-dasharray="3 2"/>
  <text x="634" y="204" font-size="11.5" font-weight="700" fill="#9f1239" text-anchor="middle">DLP (19,5 × 5,2 m)</text>
  <text x="634" y="231" font-size="8" font-weight="600" fill="#166534" text-anchor="middle">1 làn Tây→Đông · kẹt #1 (889,7 ph)</text>
  <text x="634" y="257" font-size="8.5" fill="#334155" text-anchor="middle">125 mã · 20 người · 418,4 th/ngày</text>

  <rect x="744" y="184" width="176" height="86" rx="6" fill="#ecfdf5" stroke="#047857" stroke-width="1.8"/>
  <rect x="748" y="218" width="168" height="20" fill="#dcfce7" stroke="#86efac" stroke-dasharray="3 2"/>
  <text x="832" y="204" font-size="11.5" font-weight="700" fill="#065f46" text-anchor="middle">IMAGE (19,5 × 5,2 m)</text>
  <text x="832" y="231" font-size="8" font-weight="600" fill="#166534" text-anchor="middle">1 làn Tây→Đông · S1–10 / S11–20</text>
  <text x="832" y="257" font-size="8.5" fill="#334155" text-anchor="middle">97 mã · 20 người · 126,7 th/ngày</text>

  <!-- Corridor connectors arrows between pairs -->
  <line x1="721" y1="112" x2="742" y2="112" stroke="#16a34a" stroke-width="2.6" marker-end="url(#arr-g)"/>
  <line x1="721" y1="228" x2="742" y2="228" stroke="#16a34a" stroke-width="2.6" marker-end="url(#arr-g)"/>

  <!-- SINGLE SHARED RETURN TRACK (Red) -->
  <path d="M 944 112 L 944 294 L 535 294 L 502 172 L 434 172 L 434 211 L 386 211" fill="none" stroke="#dc2626" stroke-width="2.4" marker-end="url(#arr-r)"/>
  <path d="M 944 228 L 944 294" fill="none" stroke="#dc2626" stroke-width="2.4"/>
  <!-- Return branch inside warehouse: AGV turns up at #33 (before EV), CTU/AMM cross EV -->
  <path d="M 358 211 L 320 211 L 320 174 L 222 174 L 222 212 L 187 212" fill="none" stroke="#dc2626" stroke-width="2.2" marker-end="url(#arr-r)"/>
  <path d="M 348 174 L 348 122" fill="none" stroke="#d97706" stroke-width="2.0" stroke-dasharray="4 2" marker-end="url(#arr-r)"/>
  <text x="740" y="311" font-size="9.5" font-weight="700" fill="#b91c1c" text-anchor="middle">⟵ 1 TUYẾN ĐƯỜNG VỀ DUY NHẤT (30→31→32→33 · AGV rẽ lên tại #33; CTU &amp; AMM vượt EV) ⟵</text>

  <!-- Simulation physics verification note -->
  <rect x="486" y="330" width="472" height="26" rx="4" fill="#ecfdf5" stroke="#10b981"/>
  <text x="722" y="346" font-size="8.4" font-weight="600" fill="#065f46" text-anchor="middle">Đường 1 làn không vượt (cách 2 m · 0 va chạm) · 80 ca thao tác + 80 người · (2).xlsx đã mở khóa vùng in</text>

  <!-- Legend bar -->
  <g transform="translate(18, 386)" font-size="9.2" fill="#334155">
    <line x1="0" y1="10" x2="24" y2="10" stroke="#16a34a" stroke-width="2.8"/><text x="30" y="14">Tuyến cấp đi (1 làn)</text>
    <line x1="150" y1="10" x2="174" y2="10" stroke="#dc2626" stroke-width="2.4"/><text x="180" y="14">Tuyến thu vỏ &amp; quay về</text>
    <rect x="318" y="4" width="13" height="12" fill="#dc2626" rx="2"/><text x="336" y="14">Cửa cuốn đơn (1 làn đi + 1 làn về)</text>
    <text x="546" y="14" font-weight="600" fill="#0f172a">Tổng: 80 người (mặt ngoài) · 80 cụm giá STD · 238 cụm/ngày/line</text>
  </g>
</svg>"""


def svg_workstation_3tier() -> str:
    """Side-elevation schematic of the 3-tier workstation + STD rack from Detail layout & Kyocera slide #10."""
    return """<svg viewBox="0 0 820 310" class="svg-diagram" role="img" aria-label="Mặt cắt bàn thao tác 3 tầng và giá STD">
  <defs>
    <marker id="ay" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">
      <path d="M0 1 L10 5 L0 9 z" fill="#ca8a04"/>
    </marker>
    <marker id="ar" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">
      <path d="M0 1 L10 5 L0 9 z" fill="#dc2626"/>
    </marker>
  </defs>
  <rect x="0" y="0" width="820" height="310" rx="10" fill="#f8fafc" stroke="#cbd5e1"/>
  <!-- Floor -->
  <line x1="25" y1="268" x2="795" y2="268" stroke="#64748b" stroke-width="2.5"/>
  <!-- Rear robot aisle label -->
  <rect x="35" y="34" width="110" height="234" fill="#eff6ff" stroke="#bfdbfe" stroke-dasharray="4 3"/>
  <text x="90" y="54" font-size="10.5" font-weight="700" fill="#1e3a8a" text-anchor="middle">LỐI XE CHẠY</text>
  <text x="90" y="68" font-size="9" fill="#475569" text-anchor="middle">(Phía sau line)</text>
  <text x="90" y="102" font-size="9" font-weight="700" fill="#047857" text-anchor="middle">AMM (tay gắp)</text>
  <text x="90" y="160" font-size="9" font-weight="700" fill="#1d4ed8" text-anchor="middle">CTU</text>
  <text x="90" y="232" font-size="9" font-weight="700" fill="#b45309" text-anchor="middle">AGV</text>

  <!-- Left unit: STD Rack -->
  <text x="275" y="25" font-size="11" font-weight="700" fill="#0f172a" text-anchor="middle">CỤM GIÁ STD (Oricon + 非Oricon)</text>
  <rect x="195" y="96" width="160" height="172" fill="none" stroke="#334155" stroke-width="2.5"/>
  <!-- Upper inclined shelf (supply) -->
  <line x1="195" y1="142" x2="355" y2="156" stroke="#1d4ed8" stroke-width="4"/>
  <rect x="218" y="106" width="52" height="34" rx="3" fill="#3b82f6" stroke="#1e3a8a"/>
  <text x="244" y="126" font-size="8.5" font-weight="700" fill="#fff" text-anchor="middle">ORI</text>
  <rect x="278" y="112" width="52" height="34" rx="3" fill="#f59e0b" stroke="#92400e"/>
  <text x="304" y="132" font-size="8.5" font-weight="700" fill="#fff" text-anchor="middle">非ORI</text>
  <line x1="150" y1="124" x2="210" y2="124" stroke="#ca8a04" stroke-width="3.2" marker-end="url(#ay)"/>
  <text x="275" y="90" font-size="8.2" fill="#1e40af" text-anchor="middle">CTU (1–1 · 13 s) + AGV cấp đầy</text>

  <!-- Lower inclined shelf (empty return) -->
  <line x1="195" y1="214" x2="355" y2="200" stroke="#dc2626" stroke-width="3.5"/>
  <rect x="242" y="176" width="54" height="28" rx="3" fill="#e2e8f0" stroke="#dc2626" stroke-dasharray="3 2"/>
  <text x="269" y="194" font-size="8.5" font-weight="700" fill="#991b1b" text-anchor="middle">空ORI</text>
  <line x1="234" y1="192" x2="152" y2="192" stroke="#dc2626" stroke-width="3" marker-end="url(#ar)"/>
  <text x="275" y="230" font-size="8.0" fill="#991b1b" text-anchor="middle">CTU đổi vỏ đồng thời tại STD</text>
  <text x="275" y="241" font-size="7.6" fill="#64748b" text-anchor="middle">(đặt kèm Giá Ori tại 55 ca thao tác)</text>

  <!-- Right unit: 3-tier Workbench -->
  <text x="550" y="25" font-size="11" font-weight="700" fill="#0f172a" text-anchor="middle">BÀN THAO TÁC 3 TẦNG (作業台 — theo Detail layout)</text>
  <rect x="425" y="54" width="245" height="214" fill="none" stroke="#334155" stroke-width="2.5"/>

  <!-- Tier 3 (supply AMM Cellcon / top chute) -->
  <line x1="425" y1="88" x2="670" y2="108" stroke="#059669" stroke-width="4"/>
  <rect x="448" y="60" width="44" height="24" rx="3" fill="#10b981" stroke="#065f46"/>
  <text x="470" y="75" font-size="8" font-weight="700" fill="#fff" text-anchor="middle">CELL</text>
  <rect x="502" y="64" width="44" height="24" rx="3" fill="#10b981" stroke="#065f46"/>
  <text x="524" y="79" font-size="8" font-weight="700" fill="#fff" text-anchor="middle">CELL</text>
  <rect x="558" y="70" width="54" height="24" rx="3" fill="#8b5cf6" stroke="#4c1d95" opacity="0.85"/>
  <text x="585" y="85" font-size="8" font-weight="700" fill="#fff" text-anchor="middle">KIT</text>
  <line x1="382" y1="72" x2="440" y2="72" stroke="#ca8a04" stroke-width="3.2" marker-end="url(#ay)"/>
  <text x="678" y="92" font-size="9" font-weight="700" fill="#065f46">3階 / Tầng trên</text>
  <text x="678" y="103" font-size="7.8" fill="#475569">AMM cấp sau (~1.404 mm*)</text>

  <!-- Tier 2 (inclined work table, corner cut) -->
  <line x1="425" y1="142" x2="670" y2="152" stroke="#0f766e" stroke-width="4"/>
  <rect x="446" y="118" width="38" height="20" rx="2" fill="#e2e8f0" stroke="#dc2626" stroke-dasharray="2 2"/>
  <text x="465" y="131" font-size="7.5" fill="#991b1b" text-anchor="middle">Cắt góc</text>
  <rect x="525" y="122" width="120" height="20" rx="2" fill="#bbf7d0" stroke="#16a34a"/>
  <text x="585" y="135" font-size="8" font-weight="600" fill="#14532d" text-anchor="middle">Bàn nghiêng lắp ráp</text>
  <text x="678" y="144" font-size="9" font-weight="700" fill="#0f766e">2階 (nghiêng)</text>
  <text x="678" y="155" font-size="8" fill="#475569">Cắt 1 góc cho AMM</text>

  <!-- Tier 1 (empty Cellcon return shelf) -->
  <line x1="425" y1="190" x2="670" y2="180" stroke="#dc2626" stroke-width="3.5"/>
  <rect x="452" y="162" width="44" height="20" rx="2" fill="#fee2e2" stroke="#dc2626"/>
  <text x="474" y="175" font-size="7.5" font-weight="700" fill="#991b1b" text-anchor="middle">空CELL</text>
  <line x1="446" y1="174" x2="384" y2="174" stroke="#dc2626" stroke-width="3" marker-end="url(#ar)"/>
  <text x="678" y="185" font-size="9" font-weight="700" fill="#991b1b">1階 (thu vỏ trước)</text>
  <text x="678" y="196" font-size="7.8" fill="#475569">AMM 127 s/hộp · khay trên ≤6</text>

  <!-- Under-table (AGV large non-Oricon supply + empty return) -->
  <line x1="425" y1="258" x2="670" y2="258" stroke="#b45309" stroke-width="3"/>
  <rect x="444" y="218" width="84" height="38" rx="3" fill="#f59e0b" stroke="#92400e"/>
  <text x="486" y="241" font-size="8.5" font-weight="700" fill="#fff" text-anchor="middle">非ORI lớn (cấp)</text>
  <rect x="546" y="218" width="84" height="38" rx="3" fill="#fef2f2" stroke="#dc2626" stroke-dasharray="3 2"/>
  <text x="588" y="241" font-size="8.5" font-weight="700" fill="#991b1b" text-anchor="middle">空 非ORI (trả)</text>
  <line x1="382" y1="230" x2="438" y2="230" stroke="#ca8a04" stroke-width="3" marker-end="url(#ay)"/>
  <line x1="438" y1="248" x2="382" y2="248" stroke="#dc2626" stroke-width="2.6" marker-end="url(#ar)"/>
  <text x="678" y="234" font-size="9" font-weight="700" fill="#92400e">Gầm bàn thao tác</text>
  <text x="678" y="245" font-size="7.8" fill="#475569">AGV tách điểm thu vỏ</text>
  <text x="678" y="255" font-size="7.8" fill="#475569">tổng cấp+thu 100 s/thùng</text>

  <!-- Legend -->
  <g transform="translate(36, 282)" font-size="9" fill="#334155">
    <line x1="0" y1="8" x2="24" y2="8" stroke="#ca8a04" stroke-width="3.2" marker-end="url(#ay)"/><text x="32" y="11">部品供給位置 (Vị trí cấp linh kiện đầy)</text>
    <line x1="255" y1="8" x2="279" y2="8" stroke="#dc2626" stroke-width="3" marker-end="url(#ar)"/><text x="287" y="11">空箱回収 (Vị trí thu hồi vỏ thùng rỗng)</text>
    <text x="515" y="11" fill="#64748b">Ghi chú Detail layout: tầng 2 (trên) cấp / tầng 1 (dưới) thu.</text>
  </g>
</svg>"""


def svg_distance_profiles(std_80: list[dict[str, Any]]) -> str:
    """2x2 mini-chart SVG showing CTU (P+S), AMM (T+U), and AGV (V+W) round-trip loop distance (m) across STD1..20 from Excel (2)."""
    units = ["FUSER", "CONVEYING ASSY", "DLP", "IMAGE"]
    colors = {"FUSER": "#1d4ed8", "CONVEYING ASSY": "#c2410c", "DLP": "#be123c", "IMAGE": "#047857"}
    cw, ch = 440, 178
    pad_l, pad_r, pad_t, pad_b = 44, 18, 28, 28
    ymin, ymax = 220.0, 385.0

    parts = ['<svg viewBox="0 0 900 396" class="svg-diagram" role="img" aria-label="Biểu đồ vòng chạy CTU (P+S), AMM (T+U) và AGV (V+W) theo STD1-STD20 từ Excel (2)">']
    parts.append('<rect x="0" y="0" width="900" height="396" rx="10" fill="#ffffff" stroke="#dbe2ea"/>')

    def _render_panel(ui: int, unit: str) -> None:
        ox = (ui % 2) * 448 + 8
        oy = (ui // 2) * 184 + 6
        sub = sorted([r for r in std_80 if r["unit"] == unit], key=lambda x: x["k_num"])
        pw = cw - pad_l - pad_r
        ph = ch - pad_t - pad_b

        def gx(k: int) -> float:
            return ox + pad_l + (k - 1) / 19.0 * pw

        def gy(v: float) -> float:
            return oy + pad_t + (ymax - v) / (ymax - ymin) * ph

        parts.append(f'<rect x="{ox}" y="{oy}" width="{cw}" height="{ch}" rx="6" fill="#f8fafc" stroke="#e2e8f0"/>')
        parts.append(f'<text x="{ox+pad_l}" y="{oy+18}" font-size="11" font-weight="700" fill="{colors[unit]}">{unit}</text>')
        parts.append(f'<text x="{ox+cw-pad_r}" y="{oy+18}" font-size="8.2" fill="#64748b" text-anchor="end">● đo trực tiếp Excel (2) · 0 nội suy</text>')

        # Gridlines
        for yv in (240, 280, 320, 360):
            yy = gy(yv)
            parts.append(f'<line x1="{ox+pad_l}" y1="{yy:.1f}" x2="{ox+cw-pad_r}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="0.9"/>')
            parts.append(f'<text x="{ox+pad_l-5}" y="{yy+3:.1f}" font-size="8" fill="#64748b" text-anchor="end">{yv}m</text>')
        # Branch divider at STD10.5
        bx = gx(10) + (gx(11) - gx(10)) / 2
        parts.append(f'<line x1="{bx:.1f}" y1="{oy+pad_t}" x2="{bx:.1f}" y2="{oy+ch-pad_b}" stroke="#cbd5e1" stroke-dasharray="3 2"/>')

        # Polylines for AMM (Q+U / T+U green dashed), CTU (P+T / P+S unit color), and AGV (V+W amber)
        qu_pts = " ".join(f"{gx(r['k_num']):.1f},{gy(r['QU_m']):.1f}" for r in sub)
        pt_pts = " ".join(f"{gx(r['k_num']):.1f},{gy(r['PT_m']):.1f}" for r in sub)
        vw_pts = " ".join(f"{gx(r['k_num']):.1f},{gy(r['VW_m']):.1f}" for r in sub)
        parts.append(f'<polyline points="{qu_pts}" fill="none" stroke="#059669" stroke-width="1.8" stroke-dasharray="4 2"/>')
        parts.append(f'<polyline points="{pt_pts}" fill="none" stroke="{colors[unit]}" stroke-width="2.1"/>')
        parts.append(f'<polyline points="{vw_pts}" fill="none" stroke="#d97706" stroke-width="2.0"/>')

        for r in sub:
            xx = gx(r["k_num"])
            is_c = r["dist_source"] == "CONFLICT_RESOLVED"
            fill_pt = "#7c3aed" if is_c else colors[unit]
            fill_qu = "#7c3aed" if is_c else "#059669"
            parts.append(f'<circle cx="{xx:.1f}" cy="{gy(r["QU_m"]):.1f}" r="2.5" fill="{fill_qu}" stroke="#059669" stroke-width="1.1"/>')
            parts.append(f'<circle cx="{xx:.1f}" cy="{gy(r["PT_m"]):.1f}" r="2.8" fill="{fill_pt}" stroke="{colors[unit]}" stroke-width="1.1"/>')
            parts.append(f'<circle cx="{xx:.1f}" cy="{gy(r["VW_m"]):.1f}" r="2.5" fill="#d97706" stroke="#92400e" stroke-width="0.9"/>')
            if r["k_num"] in (1, 5, 10, 11, 15, 20):
                parts.append(f'<text x="{xx:.1f}" y="{oy+ch-11}" font-size="8" fill="#475569" text-anchor="middle">S{r["k_num"]}</text>')

        # Callout anomalies (verified against Excel v2)
        if unit == "FUSER":
            parts.append(f'<text x="{gx(15.5):.1f}" y="{gy(376):.1f}" font-size="7.3" font-weight="600" fill="#b45309" text-anchor="middle">⚠ AMM S11–18: 348,5→371,9 m</text>')
            parts.append(f'<text x="{gx(5.5):.1f}" y="{gy(232):.1f}" font-size="7.3" font-weight="600" fill="#92400e" text-anchor="middle">AGV V+W: 248–251,4 m</text>')
        elif unit == "CONVEYING ASSY":
            parts.append(f'<text x="{gx(10.5):.1f}" y="{gy(352):.1f}" font-size="7.3" fill="#065f46" text-anchor="middle">AMM = 348 m · CTU = 313 m hằng</text>')
            parts.append(f'<text x="{gx(14.5):.1f}" y="{gy(232):.1f}" font-size="7.3" font-weight="600" fill="#92400e" text-anchor="middle">⚠ AGV 2 nhánh: 247–263,3 m</text>')
        elif unit == "DLP":
            parts.append(f'<text x="{gx(15.5):.1f}" y="{gy(268):.1f}" font-size="7.3" font-weight="600" fill="#9f1239" text-anchor="middle">CTU min 280,5 m (S16 sửa 187,5 m)</text>')
            parts.append(f'<text x="{gx(6.0):.1f}" y="{gy(226):.1f}" font-size="7.3" font-weight="600" fill="#92400e" text-anchor="middle">AGV ngắn nhất: 235–241 m</text>')
        elif unit == "IMAGE":
            parts.append(f'<text x="{gx(15.0):.1f}" y="{gy(352):.1f}" font-size="7.3" font-weight="600" fill="#b45309" text-anchor="middle">⚠ AMM S18 (159,5/177,3) cần rà</text>')
            parts.append(f'<text x="{gx(6.0):.1f}" y="{gy(226):.1f}" font-size="7.3" font-weight="600" fill="#92400e" text-anchor="middle">AGV = 238,0 m hằng</text>')

    for ui, unit in enumerate(units):
        _render_panel(ui, unit)

    # Global legend
    parts.append('<g transform="translate(18, 384)" font-size="8.4" fill="#334155">')
    parts.append('<text x="0" y="0"><tspan font-weight="700">Chú giải (Excel (2).xlsx):</tspan> Đường liền màu line = CTU (P+S, 280,5–334 m) · Đứt xanh lá = AMM (T+U, 309,3–371,9 m) · Đường cam = AGV (V+W, 235–263,3 m) · Chấm tím = 1 vị trí đã chuẩn hóa (DLP STD16).</text>')
    parts.append('</g></svg>')
    return "\n".join(parts)


def svg_stockout_race() -> str:
    """Timeline race chart proving why rigid 3-box rule fails for 3V2L700140 (CTU K6) and 2-box fails for 3V2XC29011 (AGV K18)."""
    w, h = 860, 210
    xl, xr = 215, 825
    tmax = 1500.0

    def tx(s: float) -> float:
        return xl + (s / tmax) * (xr - xl)

    bars = [
        ("3V2L700140 — Sức trụ 3 thùng", 0, 1035, "#0f766e", "3 th × 3 cái × 115 s = 1.035 s (17,25 phút)"),
        ("– Khi hết thùng 1 mới gọi", 0, 690, "#0284c7", "Còn 2 th = 690 s (thiếu ngay cả khi không chờ!)"),
        ("Thời gian cấp CTU (không chờ)", 0, 880, "#1d4ed8", "340+97+97+13+320+13 = 880 s (2,55 th @ 30 m/phút)"),
        ("Thời gian cấp CTU (95% chuyến)", 0, 1320, "#dc2626", "Mô phỏng PA B ≈ 1.320 s (3,83 th > 3 th → DỪNG!)"),
        ("3V2XC29011 (AGV) — 2 thùng", 0, 690, "#d97706", "2 th × 3 cái = 690 s (cạn khi AGV gom 2–3 thùng!)"),
        ("Thời gian cấp AGV (95% chuyến)", 0, 760, "#b45309", "Chuẩn bị 100 s (1 mã) / k×100 s + đi gốc A + 100 s"),
    ]
    out = [f'<svg viewBox="0 0 {w} {h}" class="svg-diagram" role="img" aria-label="So sánh thời gian trụ tồn kho và thời gian cấp phát trong mô phỏng">']
    out.append(f'<rect x="0" y="0" width="{w}" height="{h}" rx="10" fill="#ffffff" stroke="#dbe2ea"/>')
    # X ticks
    for sec in range(0, 1501, 250):
        xx = tx(sec)
        out.append(f'<line x1="{xx:.1f}" y1="22" x2="{xx:.1f}" y2="{h-24}" stroke="#e2e8f0" stroke-width="1"/>')
        out.append(f'<text x="{xx:.1f}" y="{h-9}" font-size="8.5" fill="#64748b" text-anchor="middle">{sec} s</text>')
    # Vertical threshold line 1035s (3 boxes)
    x3 = tx(1035)
    out.append(f'<line x1="{x3:.1f}" y1="18" x2="{x3:.1f}" y2="{h-24}" stroke="#dc2626" stroke-width="1.5" stroke-dasharray="4 2"/>')
    out.append(f'<text x="{x3:.1f}" y="13" font-size="8" font-weight="700" fill="#dc2626" text-anchor="middle">Giới hạn 3 th = 1.035 s</text>')

    for idx, (label, s0, s1, color, note) in enumerate(bars):
        yy = 28 + idx * 26
        bw = tx(s1) - tx(s0)
        out.append(f'<text x="{xl-8}" y="{yy+13}" font-size="9.2" font-weight="600" fill="#1e293b" text-anchor="end">{html.escape(label)}</text>')
        out.append(f'<rect x="{tx(s0):.1f}" y="{yy}" width="{bw:.1f}" height="18" rx="3" fill="{color}" opacity="0.88"/>')
        if bw > 270:
            out.append(f'<text x="{tx(s0)+8:.1f}" y="{yy+12.5}" font-size="8.2" font-weight="600" fill="#ffffff">{html.escape(note)}</text>')
        else:
            out.append(f'<text x="{tx(s1)+6:.1f}" y="{yy+12.5}" font-size="8.2" font-weight="600" fill="{color}">{html.escape(note)}</text>')
    out.append("</svg>")
    return "\n".join(out)


def svg_flexsim_3x5_breakdown() -> str:
    """Horizontal 100% stacked bar chart of FlexSim 3 ACR + 5 CTU donut breakdown (381,600 s run)."""
    # Exact printed total util from Ảnh FlexSim.xlsx image5 & image6; sub-slices scaled from
    # OpenCV connectedComponentsWithStats 720-angle mid-ring pixel sampling on 1080p frames
    # (video 13:30 for 1+1 at 11,960s and video 15:00 for 3+5 at 381,600s; raw busy matches printed within 0.1–2.2 pp).
    data = [
        ("CTU (1+1 stop)", 73.79, 0.0, 48.6, 16.2, 9.0),
        ("ACR (1+1 stop)", 17.77, 0.0, 5.4, 6.9, 5.5),
        ("CTU", 78.40, 53.4, 14.7, 4.9, 5.4),
        ("CTU_2", 81.04, 56.3, 14.8, 4.5, 5.5),
        ("CTU_3", 77.22, 52.8, 14.8, 5.3, 4.2),
        ("CTU_4", 83.16, 59.0, 14.8, 4.9, 4.4),
        ("CTU_5", 79.93, 55.0, 14.4, 4.7, 5.8),
        ("ACR", 64.50, 53.1, 2.3, 4.4, 4.7),
        ("ACR_2", 67.86, 53.9, 1.8, 3.2, 9.0),
        ("ACR_3", 67.96, 52.6, 2.2, 3.2, 10.0),
    ]
    w, h = 840, 290
    xl, xr = 122, 760
    bw_tot = xr - xl
    out = [f'<svg viewBox="0 0 {w} {h}" class="svg-diagram" role="img" aria-label="Phân rã trạng thái bận trong FlexSim 3 ACR + 5 CTU">']
    out.append(f'<rect x="0" y="0" width="{w}" height="{h}" rx="10" fill="#ffffff" stroke="#dbe2ea"/>')

    # Legend
    leg = [
        ("#1e3a8a", "Chờ đường về điểm gốc (tắc đường)"),
        ("#eab308", "Chạy có tải"),
        ("#f97316", "Chạy không tải"),
        ("#8b5cf6", "Khác (lấy / giao / sạc)"),
        ("#cbd5e1", "Nghỉ tại bãi"),
    ]
    lx = 18.0
    for col, txt in leg:
        out.append(f'<rect x="{lx:.1f}" y="11" width="11" height="11" rx="2" fill="{col}"/>')
        out.append(f'<text x="{lx+15:.1f}" y="20" font-size="8.2" fill="#334155">{txt}</text>')
        lx += len(txt) * 4.35 + 26.0

    # Divider between 1+1 and 3+5
    for idx, (nm, rep, blk, load, emp, oth) in enumerate(data):
        extra_y = 14 if idx >= 2 else 0
        yy = 36 + idx * 22 + extra_y
        if idx == 2:
            out.append(f'<line x1="18" y1="{yy-7}" x2="{w-18}" y2="{yy-7}" stroke="#cbd5e1" stroke-dasharray="4 3"/>')
            out.append(f'<text x="{xl}" y="{yy-10}" font-size="7.5" font-weight="700" fill="#1e3a8a">Kịch bản 3 ACR + 5 CTU — chạy hết 5 ngày (381.600 s, 195 chuyến):</text>')
        idle = max(0.0, 100.0 - rep)
        # Scale sub-slices slightly to match exact printed total utilization
        ssum = blk + load + emp + oth
        scale = rep / ssum if ssum > 0 else 1.0
        segs = [
            (blk * scale, "#1e3a8a"),
            (load * scale, "#eab308"),
            (emp * scale, "#f97316"),
            (oth * scale, "#8b5cf6"),
            (idle, "#e2e8f0"),
        ]
        out.append(f'<text x="{xl-8}" y="{yy+12}" font-size="9.5" font-weight="700" fill="#0f172a" text-anchor="end">{nm}</text>')
        cx = xl
        for pct, col in segs:
            sw = pct / 100.0 * bw_tot
            if sw > 0.3:
                out.append(f'<rect x="{cx:.1f}" y="{yy}" width="{sw:.1f}" height="15" fill="{col}"/>')
                if col == "#1e3a8a" and pct >= 25:
                    out.append(f'<text x="{cx+sw/2:.1f}" y="{yy+11}" font-size="8" font-weight="700" fill="#fff" text-anchor="middle">~{pct:.0f}% tắc</text>')
                elif col == "#eab308" and pct >= 14:
                    out.append(f'<text x="{cx+sw/2:.1f}" y="{yy+11}" font-size="7.5" font-weight="700" fill="#422006" text-anchor="middle">{pct:.0f}%</text>')
            cx += sw
        out.append(f'<text x="{xr+8}" y="{yy+12}" font-size="9" font-weight="700" fill="#0f172a">{fmt_vi(rep, 2)}%</text>')

    out.append(f'<text x="18" y="{h-8}" font-size="7.8" fill="#64748b">Ghi chú: Tổng % bận bên phải đọc trực tiếp từ FlexSim (Ảnh FlexSim.xlsx image5 &amp; image6). Tỷ lệ từng lát cắt màu (1+1 &amp; 3+5) ước lượng từ biểu đồ vòng tròn trên khung hình 1080p (±2–3 điểm %).</text>')
    out.append("</svg>")
    return "\n".join(out)


SEG_LABELS_VI = {
    "LOWER_DLP": "Hành lang DLP (AGV 100s chắn CTU)",
    "UPPER_CONVEYING": "Hành lang CONVEYING (1 làn)",
    "UPPER_FUSER": "Hành lang FUSER (1 làn)",
    "AGV_BATCH_WAIT": "AGV chờ gom hàng (đối chiếu cũ)",
    "CTU_MINOR_STOP": "CTU dừng lỗi nhỏ (95%)",
    "EMPTY_BAY": "Điểm 32 trả vỏ CTU (13 s)",
    "TRUNK_RET": "Đường về chung phía Nam",
    "LOWER_IMAGE": "Hành lang IMAGE (1 làn)",
    "TRUNK_OUT": "Nhánh ra vào 4 line",
    "CTU_CHARGE_Q": "Hàng chờ sạc CTU (vòng C)",
    "WH_OUT": "Tuyến kho ra cửa cuốn",
    "WH_RET": "Tuyến kho về vượt EV",
    "SHUTTER_RET": "Cửa cuốn chiều về",
    "ACR_B3_EXIT": "Cổng băng tải ACR Block 3",
    "ACR_B2_EXIT": "Cổng băng tải ACR Block 2",
    "SHUTTER_OUT": "Cửa cuốn chiều đi",
}


def svg_des_comparison(des4: dict[str, Any]) -> str:
    """Two-panel SVG derived directly from mo-phong-des/des_report.json:
    Left = Official options A/B/C vs analytical floor; Right = Top 7 bottlenecks in Phương án B."""
    pkgs = {p["key"]: p for p in des4["packages"]}
    pkg_a = pkgs["4line_lean"]
    pkg_b = pkgs["4line_recommended"]
    pkg_c = pkgs["4line_robust"]

    w, h = 900, 260
    out = [f'<svg viewBox="0 0 {w} {h}" class="svg-diagram" role="img" aria-label="So sánh 3 phương án mô phỏng 4 line và Top điểm kẹt đường ở Phương án B">']
    out.append(f'<rect x="0" y="0" width="{w}" height="{h}" rx="10" fill="#ffffff" stroke="#dbe2ea"/>')

    # Left panel: Stacked horizontal bars for Analytical Floor + Phương án A/B/C
    out.append('<text x="22" y="25" font-size="11" font-weight="700" fill="#0f172a">A. Cơ cấu 3 phương án đề xuất (0 dừng line · 0 va chạm)</text>')
    out.append('<text x="22" y="39" font-size="8.2" fill="#64748b">Đường 1 làn không vượt (giữ khoảng cách 2 m) · 5 ngày liên tiếp × 5 lần chạy</text>')

    fleet_cols = [("ACR", "#0284c7"), ("CTU", "#1d4ed8"), ("AGV", "#d97706"), ("AMM", "#059669")]
    lx = 22.0
    for nm, col in fleet_cols:
        out.append(f'<rect x="{lx:.1f}" y="47" width="10" height="10" rx="2" fill="{col}"/>')
        out.append(f'<text x="{lx+14:.1f}" y="55" font-size="8.2" font-weight="600" fill="#334155">{nm}</text>')
        lx += 54.0

    rows_left = [
        ("Tính tay (100%)", {"ACR": 6.41, "CTU": 15.34, "AGV": 10.62, "AMM": 0.34}, "32,7 xe (chưa kẹt)", False),
        ("PA A (Chỉ xuất)", pkg_a["fleet"], f"{pkg_a['total_vehicles']} xe · 0/5", False),
        ("PA B (Đề xuất)", pkg_b["fleet"], f"{pkg_b['total_vehicles']} xe · 0/5", True),
        ("PA C (Nhập 516)", pkg_c["fleet"], f"{pkg_c['total_vehicles']} xe · 0/5", False),
    ]
    bx0, max_w, max_v = 114.0, 224.0, 72.0
    for idx, (lbl, flt, tag, is_rec) in enumerate(rows_left):
        yy = 72 + idx * 38
        if is_rec:
            out.append(f'<rect x="14" y="{yy-5}" width="414" height="32" rx="5" fill="#ecfdf5" stroke="#a7f3d0"/>')
        out.append(f'<text x="{bx0-8:.1f}" y="{yy+14}" font-size="8.8" font-weight="{"700" if is_rec else "600"}" fill="#0f172a" text-anchor="end">{lbl}</text>')
        cx = bx0
        for nm, col in fleet_cols:
            val = float(flt[nm])
            sw = val / max_v * max_w
            out.append(f'<rect x="{cx:.1f}" y="{yy}" width="{sw:.1f}" height="21" fill="{col}" opacity="{"0.65" if idx==0 else "0.92"}"/>')
            if sw >= 20:
                vtxt = f"{val:.1f}" if idx == 0 else f"{int(val)}"
                out.append(f'<text x="{cx+sw/2:.1f}" y="{yy+13.5}" font-size="8" font-weight="700" fill="#fff" text-anchor="middle">{vtxt}</text>')
            cx += sw
        out.append(f'<text x="{cx+6:.1f}" y="{yy+14}" font-size="8.4" font-weight="700" fill="{"#047857" if is_rec else "#334155"}">{tag}</text>')

    out.append('<text x="22" y="236" font-size="7.8" fill="#475569">Chênh lệch CTU (15,3 → 25–30) do kẹt 1 làn sau AGV dừng 100 s/thùng tại DLP &amp; CONVEYING.</text>')
    out.append('<text x="22" y="248" font-size="7.8" font-weight="600" fill="#047857">Cải tiến: mở chỗ tránh cho AGV hoặc rút 100 s/th có thể giảm ngay 4–5 CTU &amp; 1 AGV.</text>')

    # Divider
    out.append('<line x1="440" y1="16" x2="440" y2="246" stroke="#e2e8f0" stroke-width="1.5"/>')

    # Right panel: Top 7 blocking hotspots in Phương án B (min/shift)
    out.append('<text x="458" y="25" font-size="11" font-weight="700" fill="#0f172a">B. Top 7 điểm chờ đường thực tế — Phương án B (59 xe)</text>')
    out.append('<text x="458" y="39" font-size="8.2" fill="#64748b">Phút chờ/ca trên đường 1 làn không vượt (CTU 22,2% · AGV 12,2%)</text>')
    segs_sorted = sorted(pkg_b["blocked_by_segment"].items(), key=lambda kv: -kv[1]["total_min_per_shift"])[:7]
    max_m = max(1.0, segs_sorted[0][1]["total_min_per_shift"])
    rx0, rmax_w = 648.0, 168.0
    for idx, (sk, sv) in enumerate(segs_sorted):
        yy = 56 + idx * 25
        mins = float(sv["total_min_per_shift"])
        shr = float(sv["share_of_blocked_pct"])
        bw = mins / max_m * rmax_w
        col = "#dc2626" if idx == 0 else ("#ea580c" if idx <= 2 else ("#d97706" if "AGV" in sk else "#2563eb"))
        slbl = SEG_LABELS_VI.get(sk, sk)
        out.append(f'<text x="{rx0-8:.1f}" y="{yy+12.5}" font-size="8.1" font-weight="{"700" if idx==0 else "500"}" fill="#1e293b" text-anchor="end">{html.escape(slbl)}</text>')
        out.append(f'<rect x="{rx0:.1f}" y="{yy+1}" width="{bw:.1f}" height="15" rx="3" fill="{col}" opacity="0.88"/>')
        out.append(f'<text x="{rx0+bw+6:.1f}" y="{yy+12}" font-size="8" font-weight="700" fill="{col}">{fmt_vi(mins,1)} ph ({fmt_vi(shr,1)}%)</text>')

    out.append('<text x="458" y="246" font-size="7.8" fill="#64748b">Băng tải xuất kho 20 thùng: đỉnh PA B = 14/20 th (0 lần chặn ACR); đầu Ngày 1 = 0 đầy 20/20.</text>')
    out.append("</svg>")
    return "\n".join(out)


def clean_sim_label(raw: str) -> str:
    """Rewrite simulation scenario labels into plain Vietnamese matching Excel (2).xlsx terminology."""
    return (
        str(raw)
        .replace("Đối chiếu: Cấu hình FlexSim cũ", "Đối chiếu cấu hình thử cũ")
        .replace("Stress test: Kệ cứng 3-thùng CTU / 2-thùng AGV", "Thử giữ kệ cũ (3 th CTU / 2 th AGV)")
        .replace("Gói A — Tối thiểu Outbound (Inbound 0, CTU A=100%, Excel 2)", "Phương án A — Chỉ xuất kho (nhập kho ngoài giờ SX, CTU không lỗi 100%)")
        .replace("Gói B — Khuyến nghị thực tế (Inbound 300, CTU A=95%, Excel 2)", "Phương án B — Đề xuất thực tế (nhập 300 th/ngày, CTU không lỗi 95%)")
        .replace("Gói C — Bền vững cân bằng 1:1 (Inbound 516, 2 sóng, CTU A=90%, Excel 2)", "Phương án C — Dự phòng cao (nhập 516 th/ngày 2 khung giờ đông, CTU 90%)")
        .replace("chỉ Outbound + HAN-CON", "chỉ xuất kho + cấp Hancon")
        .replace("HAN-CON", "Hancon")
        .replace("Inbound ", "Nhập kho ")
        .replace("cân bằng 1:1", "bằng lượng xuất")
        .replace("2 sóng cao điểm", "2 khung giờ đông")
        .replace("2 sóng", "2 khung giờ đông")
        .replace("Under Table", "gầm bàn")
        .replace("≠ CĐ", "khác công đoạn")
        .replace("≠ công đoạn", "khác công đoạn")
        .replace("cùng CĐ", "cùng công đoạn")
        .replace("Cắt cứng 300s", "Gom tối đa 300 s")
        .replace("nới 300s", "gia hạn 300 s")
        .replace("sạc 10 s (C1J cũ)", "sạc 10 s")
        .replace("sạc 20 s (Excel 2)", "sạc 20 s")
        .replace("sạc 30 s (RFID thực tế)", "sạc 30 s")
        .replace("A=100%", "không lỗi 100%")
        .replace("A=98%", "không lỗi 98%")
        .replace("A=95%", "không lỗi 95%")
        .replace("A=90%", "không lỗi 90%")
        .replace("A=85%", "không lỗi 85%")
        .replace("A=27,3% (chạy thử 3/11 OK)", "chạy thử 27,3% (3/11 lượt đạt)")
        .replace("KDC cũ 60/60/60 s", "mức thử nghiệm cũ 60 s/bước")
        .replace("(N+1)", "(1 chính + 1 dự phòng)")
        .replace("tối đa 5 hộp", "tối đa 6 hộp")
        .replace("Đủ ngưỡng PULL ổn định", "Đủ tồn kho ban đầu")
        .replace("Gói ", "Phương án ")
    )


# ---------------------------------------------------------------------------
# Main HTML Builder
# ---------------------------------------------------------------------------
def build_html() -> None:
    with open(IN_JSON, encoding="utf-8") as f:
        data = json.load(f)
    with open(DES_JSON, encoding="utf-8") as f:
        des4 = json.load(f)

    audit = data["audit"]
    ms = audit["mode_summary"]
    imgs = load_evidence_images()

    # Build slim JSON for interactive client-side widgets (heatmap + 488-row BOM explorer)
    js_std80 = [
        {
            "u": r["unit"], "k": r["k_num"], "s": r["std"], "rk": r["rank"],
            "n": r["total_items"], "nc": r["ctu_items"], "nm": r["amm_items"], "ng": r["agv_items"],
            "t": round(r["total_boxes"], 2), "c": round(r["ctu_boxes"], 2),
            "m": round(r["amm_boxes"], 2), "g": round(r["agv_boxes"], 2),
            "pm": r["P_m"], "tm": r["T_m"], "qm": r["Q_m"], "um": r["U_m"],
            "vm": r["V_m"], "wm": r["W_m"],
            "ds": r["dist_source"], "tp": r["top_part_no"], "tb": r["top_part_boxes"], "tmode": r["top_part_mode"],
        }
        for r in audit["std_80"]
    ]
    js_bom = [
        {
            "r": r["excel_row"], "u": r["unit"], "p": r["part_no"], "pn": r["part_name"],
            "o": r["origin"], "d": r["usage"], "f": r["qty_box"], "m": r["mode"],
            "k": r["k_code"], "s": r["clean_std"], "b": round(r["boxes_day"], 4),
            "spb": round(r["sec_per_box"] / 60.0, 2),
            "pm": r["P_m"], "tm": r["T_m"], "qm": r["Q_m"], "um": r["U_m"],
            "vm": r["V_m"], "wm": r["W_m"],
            "ds": r["dist_source"], "lt": round(r["lead0_s"], 1),
            "n0": round(r["need_0q_boxes"], 2), "ns": round(r["need_stress_boxes"], 2),
            "rb": r["rec_max_boxes"], "rk": r["risk_tier"],
            "ov": 1 if r["is_overlap"] else 0,
            "vl": 1 if r["is_vlookup"] else 0,
            "sd": 1 if r["raw_std"] == "SDT19" else 0,
            "ni": 1 if r["is_non_int_f"] else 0,
        }
        for r in audit["rows"]
    ]

    # Unit summary rows HTML
    unit_rows_html = []
    for u in audit["unit_summary"]:
        corr_badge = '<span class="pill pill-blue">Nhánh trên</span>' if u["corridor"] == "UPPER" else '<span class="pill pill-rose">Nhánh dưới</span>'
        unit_rows_html.append(
            f"<tr>"
            f"<td><b>{u['unit']}</b></td><td>{corr_badge}</td>"
            f"<td class='num'>{u['vn_items']}</td><td class='num'>{u['hk_items']}+{u['jp_items']} ({u['non_vn_items']})</td>"
            f"<td class='num'><b>{u['total_items']}</b></td>"
            f"<td class='num'>{u['ctu_items']} <span class='muted'>({fmt_vi(u['ctu_formula'],1)})</span></td>"
            f"<td class='num'>{u['amm_items']} <span class='muted'>({fmt_vi(u['amm_formula'],1)})</span></td>"
            f"<td class='num'>{u['agv_items']} <span class='muted'>({fmt_vi(u['agv_formula'],1)})</span></td>"
            f"<td class='num c-ctu'>{fmt_vi(u['ctu_boxes'],2)}</td>"
            f"<td class='num c-amm'>{fmt_vi(u['amm_boxes'],2)}</td>"
            f"<td class='num c-agv'>{fmt_vi(u['agv_boxes'],2)}</td>"
            f"<td class='num'><b>{fmt_vi(u['total_boxes'],2)}</b></td>"
            f"<td class='num'>{u['workers']}</td>"
            f"</tr>"
        )

    # Top 15 (UNIT, STD) rows HTML
    top15_html = []
    avg80 = audit["total_boxes_day"] / 80.0
    max_b = audit["std_80_ranked"][0]["total_boxes"]
    for rec in audit["std_80_ranked"][:15]:
        w_pct = rec["total_boxes"] / max_b * 100.0
        hot = "hot" if rec["rank"] <= 5 else ""
        src_b = (
            '<span class="pill pill-sky">Đã chuẩn hóa</span>'
            if rec["dist_source"] == "CONFLICT_RESOLVED"
            else '<span class="pill pill-gray">Đo trực tiếp</span>'
        )
        top15_html.append(
            f"<tr>"
            f"<td class='num'><b>#{rec['rank']}</b></td>"
            f"<td><b>{rec['unit']}</b></td>"
            f"<td><code>{rec['std']}</code> <span class='muted'>({rec['k_code']})</span></td>"
            f"<td class='num'><b>{fmt_vi(rec['total_boxes'],2)}</b></td>"
            f"<td class='num'>{fmt_vi(rec['total_boxes']/avg80,1)}×</td>"
            f"<td><div class='bar-track'><div class='bar-fill {hot}' style='width:{w_pct:.1f}%'></div></div></td>"
            f"<td class='num c-ctu'>{fmt_vi(rec['ctu_boxes'],2)}</td>"
            f"<td class='num c-amm'>{fmt_vi(rec['amm_boxes'],2)}</td>"
            f"<td class='num c-agv'>{fmt_vi(rec['agv_boxes'],2)}</td>"
            f"<td class='num'>{rec['total_items']}</td>"
            f"<td>{src_b}</td>"
            f"</tr>"
        )

    # 3-fleet distance by line table from Excel (2).xlsx
    dist_tbl_html = []
    for unit in ["DLP", "CONVEYING ASSY", "IMAGE", "FUSER"]:
        d = audit["ctu_dist_by_unit"][unit]
        pt_s_str = f"{fmt_vi(d['pt_s_min'],1)} s" if d["pt_s_min"] == d["pt_s_max"] else f"{fmt_vi(d['pt_s_min'],1)} – {fmt_vi(d['pt_s_max'],1)} s"
        pt_m_str = f"{fmt_vi(d['pt_m_min'],1)} m" if d["pt_m_min"] == d["pt_m_max"] else f"{fmt_vi(d['pt_m_min'],1)} – {fmt_vi(d['pt_m_max'],1)} m"
        qu_m_str = f"{fmt_vi(d['qu_m_min'],1)} m" if d["qu_m_min"] == d["qu_m_max"] else f"{fmt_vi(d['qu_m_min'],1)} – {fmt_vi(d['qu_m_max'],1)} m"
        vw_m_str = f"{fmt_vi(d['vw_m_min'],1)} m" if d["vw_m_min"] == d["vw_m_max"] else f"{fmt_vi(d['vw_m_min'],1)} – {fmt_vi(d['vw_m_max'],1)} m"
        dist_tbl_html.append(
            f"<tr>"
            f"<td><b>{unit}</b></td><td class='num'>{d['count']}</td>"
            f"<td class='num'>{fmt_vi(d['p_m_min'],1)}–{fmt_vi(d['p_m_max'],1)} m</td>"
            f"<td class='num'>{fmt_vi(d['t_m_min'],1)}–{fmt_vi(d['t_m_max'],1)} m</td>"
            f"<td class='num'><b>{pt_s_str}</b><br><span class='muted'>({pt_m_str})</span></td>"
            f"<td class='num c-amm'><b>{qu_m_str}</b></td>"
            f"<td class='num c-agv'><b>{vw_m_str}</b></td>"
            f"</tr>"
        )

    # 10 non-integer 入数 rows
    nonint_html = "".join(
        f"<tr><td class='num'>R{x['excel_row']}</td><td>{x['unit']}</td><td><code>{x['part_no']}</code></td>"
        f"<td>{html.escape(x['part_name'])}</td><td>{x['mode']}</td>"
        f"<td class='num'>{int(x['usage'])}</td><td class='num'><b>{fmt_vi(x['qty_box'],2)}</b></td>"
        f"<td class='num'>{fmt_vi(x['boxes_day'],2)}</td></tr>"
        for x in audit["non_int_f_rows"]
    )

    # Top 12 individual high-burn risk items (plain Vietnamese risk labels)
    risk_lbl_vi = {"CRITICAL": "Rất cao", "HIGH": "Cao", "WATCH": "Theo dõi", "SAFE": "An toàn"}
    top_risk = sorted(audit["rows"], key=lambda x: -x["boxes_day"])[:12]
    risk_rows_html = []
    for r in top_risk:
        badge_cls = {"CRITICAL": "pill-err", "HIGH": "pill-warn", "WATCH": "pill-amber", "SAFE": "pill-ok"}[r["risk_tier"]]
        m_cls = {"CTU": "pill-blue", "AGV": "pill-amber", "AMM": "pill-ok"}[r["mode"]]
        risk_rows_html.append(
            f"<tr>"
            f"<td><code>{r['part_no']}</code><br><span class='muted'>{html.escape(r['part_name'][:26])}</span></td>"
            f"<td>{r['unit']}<br><span class='muted'>{r['k_code']} / {r['clean_std']}</span></td>"
            f"<td><span class='pill {m_cls}'>{r['mode']}</span></td>"
            f"<td class='num'>{int(r['usage'])} / {r['qty_box']:g}</td>"
            f"<td class='num'><b>{fmt_vi(r['boxes_day'],2)}</b></td>"
            f"<td class='num'>{fmt_vi(r['sec_per_box']/60.0,2)} phút</td>"
            f"<td class='num'>{fmt_vi(r['lead0_s'],0)} s</td>"
            f"<td class='num'>{fmt_vi(r['need_0q_boxes'],2)} th</td>"
            f"<td class='num'><b>{fmt_vi(r['need_stress_boxes'],2)} th</b></td>"
            f"<td class='num'><b>{r['rec_max_boxes']} th</b></td>"
            f"<td><span class='pill {badge_cls}'>{risk_lbl_vi[r['risk_tier']]}</span></td>"
            f"</tr>"
        )

    # FlexSim 23 parts comparison table
    flex23_html = []
    param_diff_cnt = 0
    for fp in audit["flexsim_cmp"]:
        is_pd = fp["status"] == "DIFF" and any(k in fp["diffs"] for k in ("mode:", "入数:", "usage:"))
        if is_pd:
            param_diff_cnt += 1
        st_cls = "pill-err" if fp["status"] == "MISSING_IN_EXCEL" else ("pill-warn" if is_pd else "pill-sky")
        xl_qu = f"{fp['xl_qty_box']:g} / {fp['xl_usage']:g}" if fp["xl_qty_box"] is not None else "—"
        diff_txt = "Không có trong Excel" if fp["status"] == "MISSING_IN_EXCEL" else (fp["diffs"] or fp["status"])
        flex23_html.append(
            f"<tr><td><code>{fp['part_no']}</code></td>"
            f"<td>{fp['flex_k']}/{fp['flex_std']}</td>"
            f"<td class='num'>{fp['flex_qty_box']} / {fp['flex_usage']}</td>"
            f"<td class='num'>{fp['flex_shift_start']}</td>"
            f"<td class='num'>{fmt_vi(fp['flex_boxes_day'],2)}</td>"
            f"<td>{fp['xl_mode'] or '—'}</td><td>{fp['xl_k_std'] or '—'}</td>"
            f"<td class='num'>{xl_qu}</td>"
            f"<td><span class='pill {st_cls}'>{html.escape(diff_txt)}</span></td></tr>"
        )

    # Final simulation tables (pulled directly from mo-phong-des/des_report.json)
    pkgs = {p["key"]: p for p in des4["packages"]}
    pkg_old = pkgs["4line_flexsim_old"]
    pkg_rigid = pkgs["4line_rigid_fail"]
    pkg_a = pkgs["4line_lean"]
    pkg_b = pkgs["4line_recommended"]
    pkg_c = pkgs["4line_robust"]
    cal1 = des4["calibration_fuser23"][0]
    cal2 = des4["calibration_fuser23"][1]

    def sim_status_pill(stops: dict[str, Any], max_u: float) -> str:
        sw, ns = stops["seeds_with_stop"], stops["n_seeds"]
        if sw > 0:
            return f'<span class="pill pill-err">Dừng ({sw}/{ns})</span>'
        if max_u <= 80.5:
            return f'<span class="pill pill-ok">Đạt (0/{ns})</span>'
        return f'<span class="pill pill-warn">Sát tải (0/{ns})</span>'

    # Table 1: 5 integrated packages
    pkg_rows_html = []
    for p in des4["packages"]:
        hi = " class='row-rec'" if p["key"] == "4line_recommended" else ""
        flt = p["fleet"]
        u = p["util_pct"]
        st = p["stops"]
        dw = p["doorway"]
        max_u = max(u["ACR"], u["CTU"], u["AGV"], u["AMM"])
        pkg_rows_html.append(
            f"<tr{hi}><td><b>{html.escape(clean_sim_label(p['label']))}</b></td>"
            f"<td class='num'>({flt['ACR']}, {flt['CTU']}, {flt['AGV']}, {flt['AMM']})</td>"
            f"<td class='num'><b>{p['total_vehicles']}</b></td>"
            f"<td class='num'>{fmt_vi(p['agv_capex_usd'],0)} USD</td>"
            f"<td class='num'>{fmt_vi(u['ACR'],1)} / {fmt_vi(u['CTU'],1)} / {fmt_vi(u['AGV'],1)} / {fmt_vi(u['AMM'],1)}%</td>"
            f"<td class='num'>{fmt_vi(p['lead_time_s']['CTU_p95'],0)} s</td>"
            f"<td class='num'>{fmt_vi(dw['passages_per_h'],1)}/h <span class='muted'>(đỉnh {fmt_vi(dw['peak_passages_per_h'],0)})</span></td>"
            f"<td class='num'>{fmt_vi(st['mean_total'],1)}</td>"
            f"<td>{sim_status_pill(st, max_u)}</td></tr>"
        )

    # Q1 Inbound ACR + Q2 Conveyor + Q4 CTU rows
    def build_sens_rows(items: list[dict[str, Any]], focus: str) -> str:
        rows = []
        for r in items:
            flt = r["fleet"]
            u = r["util_pct"]
            st = r["stops"]
            dw = r["doorway"]
            blk = r["blocked_by_fleet"][focus]["total_pct"]
            rec_hi = ""
            if focus == "ACR" and flt["ACR"] == 14 and "300" in r["label"] and "đều" in r["label"]:
                rec_hi = " class='row-rec'"
            elif focus == "CTU" and flt["CTU"] == 27 and "A=95%" in r["label"]:
                rec_hi = " class='row-rec'"
            elif focus == "AGV" and flt["AGV"] == 16 and "Chuẩn Excel (2)" in r["label"]:
                rec_hi = " class='row-rec'"
            elif focus == "AMM" and flt["AMM"] == 2 and "max 6" in r["label"]:
                rec_hi = " class='row-rec'"
            extra = (
                f"{fmt_vi(r['avg_batch']['AGV'],2)} th/ch"
                if focus == "AGV"
                else (
                    f"{fmt_vi(r['avg_batch']['AMM'],2)} hộp/ch"
                    if focus == "AMM"
                    else f"{fmt_vi(r['lead_time_s']['CTU_p95'],0)} s"
                )
            )
            rows.append(
                f"<tr{rec_hi}><td>{html.escape(clean_sim_label(r['label']))}</td>"
                f"<td class='num'>{flt[focus]}</td>"
                f"<td class='num'><b>{fmt_vi(u[focus],1)}%</b></td>"
                f"<td class='num'>{fmt_vi(blk,1)}%</td>"
                f"<td class='num'>{extra}</td>"
                f"<td class='num'>{fmt_vi(dw['passages_per_h'],1)}/h</td>"
                f"<td class='num'>{fmt_vi(st['mean_total'],1)}</td>"
                f"<td>{sim_status_pill(st, u[focus])}</td></tr>"
            )
        return "".join(rows)

    q1_rows_html = build_sens_rows(des4["sensitivity"]["q1_inbound"], "ACR")
    q4_rows_html = build_sens_rows(des4["sensitivity"]["q4_ctu_availability"], "CTU")
    q3_agv_html = build_sens_rows(des4["sensitivity"]["q3_agv"], "AGV")
    amm_det_html = build_sens_rows(des4["sensitivity"]["amm_details"], "AMM")

    q2_conv_html = []
    for r in des4["sensitivity"]["q2_conveyor"]:
        cv = r["aux"]["conveyor"]
        st = r["stops"]
        q2_conv_html.append(
            f"<tr><td>{html.escape(clean_sim_label(r['label']))}</td>"
            f"<td class='num'>{fmt_vi(r['util_pct']['ACR'],1)}% / {fmt_vi(r['util_pct']['CTU'],1)}%</td>"
            f"<td class='num'>{fmt_vi(r['lead_time_s']['CTU_avg'],1)} s</td>"
            f"<td class='num'>{fmt_vi(r['lead_time_s']['CTU_p95'],1)} s</td>"
            f"<td class='num'>{cv['out_peak_boxes']} / {cv['out_capacity']} th</td>"
            f"<td class='num'>{fmt_vi(cv['out_full_events_shift'],1)} lần ({fmt_vi(cv['out_block_min_shift'],1)} ph)</td>"
            f"<td>{sim_status_pill(st, max(r['util_pct']['ACR'], r['util_pct']['CTU']))}</td></tr>"
        )

    # Doorway comparison + Phương án B blocking breakdown + Q5 Day-1 init stock (for #t-door)
    agv_single = des4["sensitivity"]["q3_agv"][-1]
    door_rows = [
        ("Đối chiếu cấu hình cũ (19 xe)", pkg_old),
        ("Phương án A — Chỉ xuất kho (51 xe)", pkg_a),
        ("Phương án B — Đề xuất thực tế (59 xe)", pkg_b),
        ("Phương án C — Dự phòng cao (67 xe)", pkg_c),
        ("Nếu AGV chạy lẻ 1 thùng/chuyến (27 AGV)", agv_single),
    ]
    door_html = "".join(
        f"<tr{' class=\"row-rec\"' if p is pkg_b else ''}><td><b>{html.escape(lbl)}</b></td>"
        f"<td class='num c-ctu'>{fmt_vi(p['trips_h']['CTU'],1)}</td>"
        f"<td class='num c-agv'>{fmt_vi(p['trips_h']['AGV'],1)}</td>"
        f"<td class='num c-amm'>{fmt_vi(p['trips_h']['AMM'],2)}</td>"
        f"<td class='num'><b>{fmt_vi(p['doorway']['passages_per_h'],1)}</b></td>"
        f"<td class='num'>{fmt_vi(p['doorway']['peak_passages_per_h'],0)}</td>"
        f"<td class='num'>{fmt_vi(p['doorway']['avg_headway_s'],1)} s</td></tr>"
        for lbl, p in door_rows
    )

    blk_fleet_html = []
    for fk, fnm in [("ACR", "ACR (14 xe)"), ("CTU", "CTU (27 xe)"), ("AGV", "AGV (16 xe)"), ("AMM", "AMM (2 xe)")]:
        bf = pkg_b["blocked_by_fleet"][fk]
        blk_fleet_html.append(
            f"<tr><td><b>{fnm}</b></td>"
            f"<td class='num'><b>{fmt_vi(bf['total_pct'],2)}%</b> ({fmt_vi(bf['total_min_per_shift'],1)} ph/ngày)</td>"
            f"<td class='num'>{fmt_vi(bf['track_pct'],2)}% ({fmt_vi(bf['track_min_per_shift'],1)} ph)</td>"
            f"<td class='num'>{fmt_vi(bf['batch_wait_pct'],2)}% ({fmt_vi(bf['batch_wait_min_per_shift'],1)} ph)</td>"
            f"<td class='num'>{fmt_vi(bf['minor_stop_pct'],2)}% ({fmt_vi(bf['minor_stop_min_per_shift'],1)} ph)</td></tr>"
        )

    q5_init_html = []
    for r in des4["sensitivity"]["q5_init_stock"]:
        su = r["aux"]["startup"]
        cv = r["aux"]["conveyor"]
        st = r["stops"]
        hi = " class='row-rec'" if st["seeds_with_stop"] == 0 else ""
        miss = su["day1_missed_machines"]
        miss_str = f"{fmt_vi(miss['FUSER'],0)} / {fmt_vi(miss['CONVEYING ASSY'],0)} / {fmt_vi(miss['DLP'],0)} / {fmt_vi(miss['IMAGE'],0)}"
        q5_init_html.append(
            f"<tr{hi}><td><b>{html.escape(clean_sim_label(r['label']))}</b></td>"
            f"<td class='num'>{fmt_vi(su['all_lines_ready_s']/60.0,1)} phút</td>"
            f"<td class='num'>{miss_str}</td>"
            f"<td class='num'>{fmt_vi(su['day1_stops'],1)}</td>"
            f"<td class='num'>{fmt_vi(su['day2to5_stops'],1)}</td>"
            f"<td class='num'>{fmt_vi(cv['out_full_events_shift'],1)} lần ({fmt_vi(cv['out_block_min_shift'],1)} ph)</td>"
            f"<td>{sim_status_pill(st, max(r['util_pct'].values()))}</td></tr>"
        )

    pb_blk_ctu = pkg_b["blocked_by_fleet"]["CTU"]
    pb_blk_agv = pkg_b["blocked_by_fleet"]["AGV"]
    amm1_m6 = des4["sensitivity"]["amm_details"][0]
    amm1_m5 = des4["sensitivity"]["amm_details"][1]

    page = f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Phân tích mặt bằng &amp; Định cỡ thiết bị — 4 Line AMS</title>
<style>
  :root {{
    --bg: #f1f5f9;
    --surface: #ffffff;
    --surface-alt: #f8fafc;
    --ink: #0f172a;
    --ink-2: #334155;
    --muted: #64748b;
    --border: #dbe2ea;
    --border-strong: #94a3b8;
    --ctu: #1d4ed8;
    --ctu-bg: #eff6ff;
    --agv: #b45309;
    --agv-bg: #fffbeb;
    --amm: #047857;
    --amm-bg: #ecfdf5;
    --err: #be123c;
    --err-bg: #fff1f2;
    --warn: #92400e;
    --warn-bg: #fef3c7;
    --sky: #0369a1;
    --sky-bg: #e0f2fe;
    --radius: 10px;
    --shadow: 0 1px 3px rgba(15,23,42,.06), 0 1px 2px rgba(15,23,42,.04);
  }}
  * {{ box-sizing: border-box; }}
  html {{ scroll-behavior: smooth; }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--ink);
    font-family: "Segoe UI", system-ui, -apple-system, Roboto, Arial, sans-serif;
    font-size: 13.5px;
    line-height: 1.55;
  }}
  a {{ color: var(--ctu); text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}

  /* Sticky Top Nav */
  .topbar {{
    position: sticky; top: 0; z-index: 40;
    background: rgba(15, 23, 42, 0.96);
    backdrop-filter: blur(8px);
    color: #f8fafc;
    border-bottom: 1px solid #1e293b;
  }}
  .topbar-inner {{
    max-width: 1260px; margin: 0 auto; padding: 8px 18px;
    display: flex; align-items: center; gap: 14px; flex-wrap: wrap;
  }}
  .brand {{
    font-weight: 700; font-size: 13.5px; letter-spacing: -.01em;
    display: flex; align-items: center; gap: 7px; white-space: nowrap;
  }}
  .brand-dot {{
    width: 9px; height: 9px; border-radius: 50%; background: #38bdf8;
    box-shadow: 0 0 0 3px rgba(56,189,248,.25);
  }}
  .nav-links {{
    display: flex; gap: 4px; flex-wrap: wrap; flex: 1;
  }}
  .nav-links a {{
    color: #cbd5e1; font-size: 11.5px; font-weight: 500;
    padding: 4px 8px; border-radius: 6px; white-space: nowrap;
  }}
  .nav-links a:hover {{ background: #1e293b; color: #fff; text-decoration: none; }}
  .btn-print {{
    background: #1d4ed8; color: #fff; border: none; border-radius: 6px;
    padding: 5px 11px; font-size: 11.5px; font-weight: 600; cursor: pointer;
  }}
  .btn-print:hover {{ background: #2563eb; }}

  /* Layout Container */
  .wrap {{ max-width: 1260px; margin: 0 auto; padding: 20px 18px 48px; }}

  /* Hero Banner */
  .hero {{
    background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 68%, #0f766e 100%);
    color: #f8fafc; border-radius: 14px; padding: 26px 28px;
    box-shadow: 0 10px 28px rgba(15,23,42,.15); margin-bottom: 18px;
  }}
  .hero-badge {{
    display: inline-block; background: rgba(255,255,255,.14);
    border: 1px solid rgba(255,255,255,.25); border-radius: 999px;
    padding: 2px 10px; font-size: 11px; font-weight: 600; letter-spacing: .04em;
    text-transform: uppercase; margin-bottom: 10px;
  }}
  .hero h1 {{ margin: 0 0 6px; font-size: 24px; line-height: 1.25; letter-spacing: -.02em; }}
  .hero p {{ margin: 0; color: #dbeafe; font-size: 13px; max-width: 920px; }}
  .hero code {{ background: rgba(255,255,255,.16); border-color: rgba(255,255,255,.28); color: #ffffff; }}
  .hero-meta {{
    margin-top: 14px; display: flex; gap: 10px; flex-wrap: wrap; font-size: 11.5px;
  }}
  .hero-meta span {{
    background: rgba(15,23,42,.38); border: 1px solid rgba(255,255,255,.16);
    padding: 3px 9px; border-radius: 6px; color: #e2e8f0;
  }}

  /* KPI Grid */
  .kpi-grid {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 185px), 1fr));
    gap: 11px; margin-bottom: 18px;
  }}
  .kpi {{
    background: var(--surface); border: 1px solid var(--border);
    border-top: 3px solid var(--ctu); border-radius: var(--radius);
    padding: 12px 14px; box-shadow: var(--shadow);
  }}
  .kpi.k-agv {{ border-top-color: #d97706; }}
  .kpi.k-amm {{ border-top-color: #059669; }}
  .kpi.k-slate {{ border-top-color: #0f172a; }}
  .kpi.k-err {{ border-top-color: #dc2626; }}
  .kpi .lbl {{ font-size: 10.5px; text-transform: uppercase; letter-spacing: .05em; color: var(--muted); font-weight: 600; }}
  .kpi .val {{ font-size: 22px; font-weight: 750; letter-spacing: -.02em; margin: 2px 0; font-variant-numeric: tabular-nums; }}
  .kpi .val small {{ font-size: 12px; font-weight: 600; color: var(--muted); }}
  .kpi .sub {{ font-size: 11px; color: var(--ink-2); }}

  /* Section Cards */
  section.card {{
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 12px; padding: 20px 22px; margin-bottom: 18px;
    box-shadow: var(--shadow); scroll-margin-top: 56px;
  }}
  .sec-head {{
    display: flex; align-items: baseline; justify-content: space-between;
    gap: 12px; flex-wrap: wrap; border-bottom: 1px solid var(--border);
    padding-bottom: 10px; margin-bottom: 14px;
  }}
  .sec-head h2 {{
    margin: 0; font-size: 16.5px; font-weight: 750; letter-spacing: -.01em;
    display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  }}
  .sec-num {{
    display: inline-flex; align-items: center; justify-content: center;
    width: 24px; height: 24px; border-radius: 7px;
    background: #0f172a; color: #fff; font-size: 12px; font-weight: 700;
  }}
  .sec-tag {{ font-size: 11px; color: var(--muted); font-weight: 500; }}
  h3 {{ font-size: 13.5px; font-weight: 700; margin: 16px 0 8px; color: var(--ink); }}

  /* Callouts */
  .callout {{
    border-left: 4px solid var(--ctu); background: var(--ctu-bg);
    padding: 10px 14px; border-radius: 0 8px 8px 0; margin: 10px 0 14px;
    font-size: 12.5px; color: var(--ink);
  }}
  .callout.warn {{ border-left-color: #d97706; background: var(--warn-bg); }}
  .callout.err {{ border-left-color: #dc2626; background: var(--err-bg); }}
  .callout.ok {{ border-left-color: #059669; background: var(--amm-bg); }}

  /* Tables */
  .tbl-wrap {{ overflow-x: auto; border: 1px solid var(--border); border-radius: 8px; margin: 8px 0; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 12px; }}
  th {{
    background: var(--surface-alt); color: var(--ink-2); font-weight: 700;
    font-size: 10.5px; text-transform: uppercase; letter-spacing: .04em;
    padding: 7px 9px; border-bottom: 1px solid var(--border); text-align: left;
    white-space: nowrap;
  }}
  td {{
    padding: 6px 9px; border-bottom: 1px solid #eef2f6; vertical-align: middle;
  }}
  tbody tr:hover {{ background: #f8fafc; }}
  tbody tr:last-child td {{ border-bottom: none; }}
  tr.row-tot td {{ background: #e2e8f0; font-weight: 700; border-top: 1.5px solid #94a3b8; }}
  tr.row-rec td {{ background: #ecfdf5; }}
  th.num, td.num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
  .muted {{ color: var(--muted); font-size: 10.8px; }}
  .c-ctu {{ color: var(--ctu); font-weight: 600; }}
  .c-agv {{ color: var(--agv); font-weight: 600; }}
  .c-amm {{ color: var(--amm); font-weight: 600; }}
  code {{
    font-family: ui-monospace, "Cascadia Code", Consolas, monospace;
    font-size: 11px; background: #f1f5f9; border: 1px solid #e2e8f0;
    padding: 1px 4px; border-radius: 4px; color: #0f172a;
  }}

  /* Pills & Badges */
  .pill {{
    display: inline-block; font-size: 10px; font-weight: 700;
    padding: 1.5px 6.5px; border-radius: 999px; white-space: nowrap;
    border: 1px solid transparent;
  }}
  .pill-blue {{ background: var(--ctu-bg); color: var(--ctu); border-color: #bfdbfe; }}
  .pill-amber {{ background: var(--agv-bg); color: var(--agv); border-color: #fde68a; }}
  .pill-ok {{ background: var(--amm-bg); color: var(--amm); border-color: #a7f3d0; }}
  .pill-err {{ background: var(--err-bg); color: var(--err); border-color: #fecdd3; }}
  .pill-warn {{ background: var(--warn-bg); color: var(--warn); border-color: #fcd34d; }}
  .pill-rose {{ background: #ffe4e6; color: #9f1239; border-color: #fecdd3; }}
  .pill-sky {{ background: var(--sky-bg); color: var(--sky); border-color: #bae6fd; }}
  .pill-gray {{ background: #f1f5f9; color: #475569; border-color: #cbd5e1; }}

  /* Progress Bars */
  .bar-track {{ width: 110px; height: 8px; background: #e2e8f0; border-radius: 999px; overflow: hidden; }}
  .bar-fill {{ height: 100%; background: #2563eb; border-radius: 999px; }}
  .bar-fill.hot {{ background: linear-gradient(90deg, #dc2626, #f97316); }}

  /* SVG diagrams */
  .svg-diagram {{ width: 100%; height: auto; display: block; margin: 10px 0; }}

  /* 2-col grids */
  .grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr)); gap: 14px; }}
  .grid-3 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr)); gap: 12px; }}
  .grid-4 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 200px), 1fr)); gap: 11px; }}
  .grid-2 > *, .grid-3 > *, .grid-4 > *, .kpi-grid > * {{ min-width: 0; }}
  @media (max-width: 1220px) {{
    section.card {{ scroll-margin-top: 84px; }}
  }}
  @media (max-width: 820px) {{
    section.card {{ scroll-margin-top: 114px; }}
  }}
  @media (max-width: 768px) {{
    .topbar-inner {{ padding: 6px 12px; gap: 8px; }}
    .nav-links {{
      order: 3; flex: 1 0 100%; flex-wrap: nowrap; overflow-x: auto;
      -webkit-overflow-scrolling: touch; scrollbar-width: none; padding-bottom: 2px;
    }}
    .nav-links::-webkit-scrollbar {{ display: none; }}
    .btn-print {{ margin-left: auto; padding: 4px 9px; font-size: 11px; }}
    .wrap {{ padding: 12px 10px 36px; }}
    .hero {{ padding: 18px 16px; }}
    .hero h1 {{ font-size: 19px; }}
    section.card {{ padding: 14px 12px; scroll-margin-top: 84px; }}
    .filter-bar input {{ min-width: 0; width: 100%; }}
  }}
  .mini-box {{
    background: var(--surface-alt); border: 1px solid var(--border);
    border-radius: 9px; padding: 12px 14px;
  }}
  .mini-box h4 {{ margin: 0 0 6px; font-size: 12.5px; color: var(--ink); }}

  /* Interactive Heatmap (4 x 20) */
  .hm-controls, .tab-bar, .filter-bar {{
    display: flex; gap: 6px; flex-wrap: wrap; align-items: center; margin: 8px 0 10px;
  }}
  .btn-chip {{
    background: var(--surface-alt); color: var(--ink-2); border: 1px solid var(--border);
    padding: 5px 11px; border-radius: 999px; font-size: 11.5px; font-weight: 600; cursor: pointer;
  }}
  .btn-chip.active {{ background: #0f172a; color: #fff; border-color: #0f172a; }}
  .hm-grid {{
    display: grid; grid-template-columns: 126px repeat(20, minmax(36px, 1fr));
    gap: 3px; font-size: 10px; overflow-x: auto; padding-bottom: 4px;
  }}
  .hm-hdr {{
    text-align: center; font-weight: 700; color: var(--muted); padding: 3px 0;
  }}
  .hm-row-lbl {{
    font-weight: 700; font-size: 10.5px; display: flex; align-items: center;
    padding-right: 6px; color: var(--ink);
  }}
  .hm-cell {{
    border-radius: 4px; padding: 6px 2px; text-align: center;
    font-weight: 700; font-variant-numeric: tabular-nums; cursor: pointer;
    border: 1px solid rgba(15,23,42,.08); transition: transform .1s ease;
    position: relative;
  }}
  .hm-cell:hover {{ transform: scale(1.08); z-index: 5; border-color: #0f172a; }}
  .hm-cell.interp {{ border-style: dashed; }}
  .hm-info {{
    margin-top: 8px; padding: 8px 12px; background: #f8fafc;
    border: 1px solid var(--border); border-radius: 7px; font-size: 12px; min-height: 36px;
  }}

  /* Evidence Gallery + Lightbox (balanced 3x2 and 2x1 grids on desktop) */
  .gallery {{
    display: grid; grid-template-columns: repeat(3, 1fr);
    gap: 12px; margin-top: 10px;
  }}
  .gallery.gallery-2 {{ grid-template-columns: repeat(2, 1fr); }}
  @media (max-width: 920px) {{ .gallery {{ grid-template-columns: repeat(2, 1fr); }} }}
  @media (max-width: 580px) {{ .gallery, .gallery.gallery-2 {{ grid-template-columns: 1fr; }} }}
  figure.ev-card {{
    margin: 0; background: var(--surface-alt); border: 1px solid var(--border);
    border-radius: 9px; overflow: hidden; display: flex; flex-direction: column;
  }}
  figure.ev-card img {{
    width: 100%; height: 175px; object-fit: cover; object-position: center;
    cursor: zoom-in; background: #fff; display: block; border-bottom: 1px solid var(--border);
  }}
  .gallery.gallery-2 img {{ height: 295px; object-fit: contain; background: #f8fafc; }}
  .grid-2 > figure.ev-card img {{ height: 245px; }}
  @media (max-width: 920px) {{
    .gallery.gallery-2 img {{ height: 225px; }}
    .grid-2 > figure.ev-card img {{ height: 215px; }}
  }}
  @media (max-width: 580px) {{
    .gallery.gallery-2 img, .grid-2 > figure.ev-card img {{ height: 195px; }}
  }}
  figure.ev-card img.contain {{ object-fit: contain; padding: 6px; background: #f8fafc; }}
  figure.ev-card img.pos-top {{ object-position: top center; }}
  figure.ev-card img.pos-top-right {{ object-position: top right; }}
  figure.ev-card img.pos-top-warn {{ object-position: 50% 8%; }}
  figure.ev-card figcaption {{
    padding: 8px 10px; font-size: 11.2px; color: var(--ink-2); line-height: 1.4;
  }}
  .lightbox {{
    position: fixed; inset: 0; z-index: 100; background: rgba(15,23,42,.92);
    display: none; align-items: center; justify-content: center; flex-direction: column;
    padding: 24px; cursor: zoom-out;
  }}
  .lightbox.open {{ display: flex; }}
  .lightbox img {{ max-width: 95vw; max-height: 84vh; border-radius: 6px; box-shadow: 0 20px 50px rgba(0,0,0,.5); background: #fff; }}
  .lightbox-cap {{ color: #e2e8f0; margin-top: 10px; font-size: 12.5px; text-align: center; max-width: 900px; }}

  /* BOM Explorer Controls */
  .filter-bar input, .filter-bar select {{
    padding: 6px 9px; border: 1px solid var(--border-strong); border-radius: 6px;
    font-size: 12px; background: #fff; color: var(--ink);
  }}
  .filter-bar input {{ min-width: 220px; }}
  .tab-pane {{ display: none; }}
  .tab-pane.active {{ display: block; }}

  /* Details / Collapsible */
  details {{
    border: 1px solid var(--border); border-radius: 8px;
    padding: 8px 12px; background: var(--surface-alt); margin-top: 10px;
  }}
  summary {{ cursor: pointer; font-weight: 700; font-size: 12.2px; color: var(--ink); }}

  /* Print */
  @media print {{
    .topbar, .btn-print, .hm-controls, .tab-bar, .filter-bar, .lightbox {{ display: none !important; }}
    body {{ background: #fff; font-size: 10.5px; }}
    section.card {{ box-shadow: none; border-color: #cbd5e1; padding: 12px 14px; margin-bottom: 12px; break-inside: auto; page-break-inside: auto; }}
    .hero, .sec-head, .kpi, .mini-box, .callout, .svg-diagram, figure.ev-card, tr {{
      break-inside: avoid; page-break-inside: avoid;
    }}
    h2, h3, h4, .sec-head {{ break-after: avoid; page-break-after: avoid; }}
    thead {{ display: table-header-group; }}
    .grid-3 {{ grid-template-columns: repeat(3, 1fr); gap: 8px; }}
    .grid-4 {{ grid-template-columns: repeat(4, 1fr); gap: 8px; }}
    .gallery, .gallery.gallery-2 {{ grid-template-columns: repeat(2, 1fr); gap: 8px; }}
    figure.ev-card img {{ height: 150px; }}
    .gallery.gallery-2 img, .grid-2 > figure.ev-card img {{ height: 185px; }}
    .wrap {{ padding: 0; max-width: 100%; }}
    .tab-pane {{ display: block !important; margin-bottom: 12px; }}
  }}
</style>
</head>
<body>

<header class="topbar">
  <div class="topbar-inner">
    <div class="brand"><span class="brand-dot"></span>AMS 4-Line Layout</div>
    <nav class="nav-links" aria-label="Điều hướng báo cáo">
      <a href="#arch">4 Line &amp; 80 Giá</a>
      <a href="#dist">Quãng đường 3 xe</a>
      <a href="#clean">Kiểm tra BOM</a>
      <a href="#physical">Mặt bằng &amp; cấp vỏ</a>
      <a href="#flexsim">Rủi ro &amp; FlexSim</a>
      <a href="#des">Kết quả số xe</a>
      <a href="#explorer">Tra cứu 488 mã</a>
      <a href="#roadmap">Điểm cần chốt</a>
    </nav>
    <button class="btn-print" onclick="window.print()">In / Xuất PDF</button>
  </div>
</header>

<main class="wrap">
  <!-- HERO -->
  <div class="hero">
    <div class="hero-badge">Kiểm tra dữ liệu &amp; tính toán số lượng thiết bị · 4 Line AMS</div>
    <h1>Mô phỏng cấp phát 4 Line AMS — Bản đồ liên kết &amp; Tính toán số xe</h1>
    <p>Tổng hợp bố trí mặt bằng, kiểm tra 488 mã linh kiện từ tệp nguồn duy nhất <b><code>Dữ liệu mô phỏng 4 line 1 (2).xlsx</code></b>, đối chiếu bản chạy thử <b>FlexSim 2025</b> (23 mã riêng line FUSER) và kết quả mô phỏng 4 đội xe (<b>ACR, CTU, AGV, AMM</b>) chạy đồng thời trên đường 1 làn không vượt.</p>
    <div class="hero-meta">
      <span>Nguồn chuẩn duy nhất: <b>Dữ liệu mô phỏng 4 line 1 (2).xlsx</b> (488 mã · 0 lỗi công thức)</span>
      <span>Mô phỏng 4 line: 5 ngày liên tiếp × 5 lần chạy (136.850 s · 07:45–17:15)</span>
      <span>Đề xuất chọn: <b>Phương án B — 59 xe</b> (14 ACR · 27 CTU · 16 AGV · 2 AMM · ngưỡng +2×Takt)</span>
    </div>
  </div>

  <!-- EXECUTIVE KPI CARDS -->
  <div class="kpi-grid">
    <div class="kpi k-slate">
      <div class="lbl">Kiến trúc thực tế</div>
      <div class="val">4 Line <small>(2×2)</small></div>
      <div class="sub"><b>80 người</b> (20×4) · <b>80 giá STD</b> · 19,5×5,2 m/line</div>
    </div>
    <div class="kpi k-slate">
      <div class="lbl">Tổng tải 4 Line / ca</div>
      <div class="val">1.095,07 <small>th/ngày</small></div>
      <div class="sub"><b>488 mã</b> duy nhất · Takt <b>115 s</b> · <b>238</b> cụm/ngày/line (7,6 h)</div>
    </div>
    <div class="kpi">
      <div class="lbl">CTU (Oricon / Hancon)</div>
      <div class="val" style="color:var(--ctu)">516,27 <small>th/ngày</small></div>
      <div class="sub"><b>189 mã</b> (100% VN) · <b>67,93 th/giờ</b> · 47,1% tải</div>
    </div>
    <div class="kpi k-agv">
      <div class="lbl">AGV (非Oricon)</div>
      <div class="val" style="color:var(--agv)">543,79 <small>th/ngày</small></div>
      <div class="sub"><b>224 mã</b> (112 VN · 100 HK · 12 JP) · <b>71,55 th/giờ</b></div>
    </div>
    <div class="kpi k-amm">
      <div class="lbl">AMM (Cellcon)</div>
      <div class="val" style="color:var(--amm)">35,01 <small>th/ngày</small></div>
      <div class="sub"><b>75 mã</b> (100% VN) · <b>4,61 th/giờ</b> · 3,2% tải</div>
    </div>
    <div class="kpi k-amm">
      <div class="lbl">Kiểm tra tệp nguồn (2).xlsx</div>
      <div class="val" style="color:var(--amm)">0 <small>lỗi</small></div>
      <div class="sub">0 trùng cờ · 0 link ngoài · 0 lỗi STD19 · 79/80 vị trí giá STD đo thẳng + 1 sửa DLP STD16</div>
    </div>
  </div>

  <!-- SECTION 1: 4-LINE ARCHITECTURE & 80 STD HEATMAP -->
  <section class="card" id="arch">
    <div class="sec-head">
      <h2><span class="sec-num">1</span>Kiến trúc 4 Line độc lập (Lưới 2×2) &amp; Bản đồ tải 80 giá STD</h2>
      <span class="sec-tag">Khớp 100% sheet <code>Total纏め</code> &amp; <code>Total layout.2</code></span>
    </div>
    <p>Mỗi dây chuyền lắp ráp 1 cụm bán thành phẩm riêng biệt (19,5 m × 5,2 m), sở hữu <b>20 nhân công riêng</b> và <b>20 cụm giá <code>STD1–STD20</code> riêng</b>. Sheet ẩn <code>Total layout.1</code> từng xếp 4 line song song 4×1; phiên bản hiện hành <code>Total layout.2</code> xếp thành <b>lưới 2×2</b> nối tiếp từng cặp trên 2 hành lang 1 chiều:</p>
    <div class="tbl-wrap">
      <table>
        <thead>
          <tr>
            <th>Line (UNIT/SUB)</th>
            <th>Nhánh lưới</th>
            <th class="num">VN品</th>
            <th class="num">HK+JP</th>
            <th class="num">Tổng mã</th>
            <th class="num">CTU <span class="muted">(50%VN)</span></th>
            <th class="num">AMM <span class="muted">(20%VN)</span></th>
            <th class="num">AGV <span class="muted">(còn lại)</span></th>
            <th class="num">CTU (th/ng)</th>
            <th class="num">AMM (th/ng)</th>
            <th class="num">AGV (th/ng)</th>
            <th class="num">Tổng (th/ng)</th>
            <th class="num">Nhân công</th>
          </tr>
        </thead>
        <tbody>
          {"".join(unit_rows_html)}
          <tr class="row-tot">
            <td>TỔNG 4 LINE</td>
            <td>2×2 độc lập</td>
            <td class="num">376</td>
            <td class="num">100+12 (112)</td>
            <td class="num">488</td>
            <td class="num">189 <span class="muted">(188,0)</span></td>
            <td class="num">75 <span class="muted">(75,2)</span></td>
            <td class="num">224 <span class="muted">(224,8)</span></td>
            <td class="num c-ctu">{fmt_vi(ms['CTU']['boxes_day'],2)}</td>
            <td class="num c-amm">{fmt_vi(ms['AMM']['boxes_day'],2)}</td>
            <td class="num c-agv">{fmt_vi(ms['AGV']['boxes_day'],2)}</td>
            <td class="num">{fmt_vi(audit['total_boxes_day'],2)}</td>
            <td class="num">80</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p class="muted" style="margin-top:4px">Lưu ý: Trong <code>Total纏め</code> gốc, cột <code>B (VN)</code> và <code>D (Total)</code> gõ tay hằng số (không tự cập nhật khi đổi <code>Data</code>). Trong <code>cleaned_bom_4lines.xlsx</code> sheet <code>Total_Summary_Dynamic</code>, toàn bộ đã chuyển sang công thức động <code>COUNTIFS/SUMIFS</code>. Chênh lệch 1 mã giữa <code>188,0</code> lý thuyết và <code>189</code> thực tế là do làm tròn lên đồng thời ở cả <code>DLP (48,5→49)</code> và <code>CONVEYING (56,5→57)</code>.</p>

    <h3>Bản đồ nhiệt tương tác 80 cụm giá <code>(UNIT/SUB, STD1–STD20)</code> (thùng/ngày)</h3>
    <div class="hm-controls">
      <span class="muted" style="font-weight:600">Hiển thị tải:</span>
      <button class="btn-chip active" data-hm="t">Tổng 3 đội xe (TB 13,69)</button>
      <button class="btn-chip" data-hm="c">Chỉ CTU (Oricon)</button>
      <button class="btn-chip" data-hm="g">Chỉ AGV (非Oricon)</button>
      <button class="btn-chip" data-hm="m">Chỉ AMM (Cellcon)</button>
      <span class="muted" style="margin-left:auto">79/80 vị trí giá STD đo trực tiếp từ file (2).xlsx + 1 vị trí chuẩn hóa DLP STD16 · Nhấn vào ô để lọc danh sách mã</span>
    </div>
    <div id="heatmap-box" class="hm-grid"></div>
    <div id="heatmap-info" class="hm-info">Di chuột hoặc nhấn vào bất kỳ ô <code>(UNIT/SUB, STD)</code> nào để xem chi tiết số mã, tải CTU/AMM/AGV, quãng đường và mã lớn nhất.</div>

    <h3>Top 15 điểm nghẽn thực tế theo khóa ghép <code>(UNIT/SUB, STD)</code></h3>
    <div class="tbl-wrap">
      <table>
        <thead>
          <tr>
            <th class="num" style="width:44px">Hạng</th>
            <th>Line (UNIT/SUB)</th>
            <th>Giá (CĐ)</th>
            <th class="num">Tổng th/ng</th>
            <th class="num">So TB 13,69</th>
            <th style="width:124px">Biểu đồ</th>
            <th class="num">CTU</th>
            <th class="num">AMM</th>
            <th class="num">AGV</th>
            <th class="num">Số mã</th>
            <th>Khoảng cách</th>
          </tr>
        </thead>
        <tbody>
          {"".join(top15_html)}
        </tbody>
      </table>
    </div>
  </section>

  <!-- SECTION 2: DISTANCES FOR ALL 3 FLEETS -->
  <section class="card" id="dist">
    <div class="sec-head">
      <h2><span class="sec-num">2</span>Quãng đường 3 đội xe trên <code>Total layout.2</code></h2>
      <span class="sec-tag">CTU (<code>P/S</code>) · AMM (<code>T/U</code>) · AGV (<code>V/W</code>) — Tất cả 30 m/phút · Sạc 20 s (cột <code>R</code>)</span>
    </div>
    <div class="callout ok">
      Toàn bộ <b>488/488 dòng</b> trong tệp nguồn <code>Dữ liệu mô phỏng 4 line 1 (2).xlsx</code> đã được tách riêng quãng đường theo đúng vị trí điểm sạc của từng đội xe (<b>tất cả chạy 30 m/phút = 0,50 m/s</b>):
      <b>CTU</b> xuất phát từ vòng xanh dương <code>C</code> (<code>280,5–334,0 m</code>, TB theo tải <b>314,20 m = 628,4 s</b>),
      <b>AMM</b> từ vòng xanh lá <code>A</code> (<code>309,3–371,9 m</code>, TB <b>332,93 m = 665,9 s</b>, thao tác trọn gói <code>127 s/cellcon</code> tại cột <code>X</code>),
      và <b>AGV</b> từ vòng vàng <code>A</code> sát cửa cuốn (<code>235,0–263,3 m</code>, TB <b>245,04 m = 490,1 s</b>, ngắn hơn AMM <b>85,9 m/vòng</b>).
    </div>

    <div class="tbl-wrap">
      <table>
        <thead>
          <tr>
            <th>Line (UNIT/SUB)</th>
            <th class="num">Số mã CTU</th>
            <th class="num">CTU đi P (m)</th>
            <th class="num">CTU về S (m)</th>
            <th class="num">Chu kỳ CTU (P + S)</th>
            <th class="num">Vòng AMM (T + U)</th>
            <th class="num">Vòng AGV (V + W)</th>
          </tr>
        </thead>
        <tbody>
          {"".join(dist_tbl_html)}
          <tr class="row-tot">
            <td>TỔNG 4 LINE</td>
            <td class="num">189</td>
            <td class="num">97,0–166,0 m</td>
            <td class="num">147,0–207,0 m</td>
            <td class="num">561,0–668,0 s <span class="muted">(280,5–334,0 m @ 30 m/phút)</span></td>
            <td class="num c-amm">309,3–371,9 m</td>
            <td class="num c-agv">235,0–263,3 m</td>
          </tr>
        </tbody>
      </table>
    </div>

    <h3>Tổng hợp tham số thời gian &amp; quãng đường đã khóa trong sheet <code>Data</code> &amp; <code>điều kiện</code></h3>
    <div class="tbl-wrap">
      <table>
        <thead>
          <tr>
            <th>Đội xe</th>
            <th class="num">Số mã</th>
            <th>Điểm sạc &amp; xuất phát</th>
            <th>Cột quãng đường</th>
            <th>Thời gian sạc (cột R)</th>
            <th>Thao tác cấp / thu vỏ</th>
            <th>Quy tắc điều xe trong mô phỏng</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><span class="pill pill-blue">CTU</span></td>
            <td class="num"><b>189</b></td>
            <td>Vòng xanh dương <code>C</code> (trái trục <code>EV</code>)</td>
            <td><code>P</code> đi · <code>S</code> về (<code>280,5–334,0 m</code>)</td>
            <td class="num"><b>20 s</b> (189/189)</td>
            <td>Lấy <code>13 s</code> · đổi tại <code>STD</code> <code>13 s</code> · trả vỏ điểm <code>32</code> <code>13 s</code></td>
            <td>Chạy <b>1 đổi 1</b> (1 thùng/chuyến) · ACR <code>340 s</code> + băng tải <code>97 s</code></td>
          </tr>
          <tr>
            <td><span class="pill pill-ok">AMM</span></td>
            <td class="num"><b>75</b></td>
            <td>Vòng xanh lá <code>A</code> (dưới trái <code>EV</code>)</td>
            <td><code>T</code> đi · <code>U</code> về (<code>309,3–371,9 m</code>)</td>
            <td class="num"><b>20 s</b> (75/75)</td>
            <td>Trọn gói <b>127 s/cellcon</b> (<code>điều kiện!A33</code>, cột <code>X</code>)</td>
            <td>Chỉ dùng khay trên (<b>tối đa 6 hộp cùng 1 nhánh</b>, ngưỡng 1 mã 127 s), thu vỏ tầng 1 trước → cấp tầng 2/3 sau</td>
          </tr>
          <tr>
            <td><span class="pill pill-amber">AGV</span></td>
            <td class="num"><b>224</b></td>
            <td>Vòng vàng <code>A</code> (phải <code>EV</code>, sát cửa cuốn)</td>
            <td><code>V</code> đi · <code>W</code> về (<code>235,0–263,3 m</code>)</td>
            <td class="num"><b>20 s</b> (224/224)</td>
            <td>Nhận kho <b>100 s/thùng</b> + cấp &amp; thu vỏ <b>100 s/thùng</b> (<code>A32</code>)</td>
            <td>Gom cùng 1 nhánh cửa sổ <b>2×Takt (230 s, tối đa 3 thùng, không ép khác K)</b>, ngưỡng 1 mã chuẩn bị 100 s · rẽ lên ở điểm <code>33</code></td>
          </tr>
        </tbody>
      </table>
    </div>

    <h3>Biểu đồ vòng chạy cả 3 đội xe CTU (<code>P+S</code>), AMM (<code>T+U</code>) &amp; AGV (<code>V+W</code>) theo 80 giá STD (mét)</h3>
    {svg_distance_profiles(audit['std_80'])}

    <div class="grid-2">
      <div class="mini-box">
        <h4>Kết quả kiểm tra quãng đường trên tệp nguồn <code>(2).xlsx</code></h4>
        <ul style="margin:4px 0 0; padding-left:18px; font-size:12px">
          <li><b>79/80 giá STD đo trực tiếp (0 vị trí phải nội suy):</b> toàn bộ lỗi trộn đơn vị (<code>324 s</code>), ô trống và 25 vị trí thiếu số đo ở bản nháp <code>(1)</code> đã được khắc phục hoàn toàn trong bản <code>(2).xlsx</code>.</li>
          <li><b>1 xung đột nội bộ duy nhất đã chuẩn hóa (<code>DLP – STD16</code>):</b> 1 dòng ghi chiều về CTU <code>187,5 m</code> (khớp bước <code>−1,0 m/STD</code> giữa STD15 <code>188,5 m</code> và STD17 <code>186,5 m</code>), dòng còn lại lặp <code>188,5 m</code> → chuẩn hóa thống nhất về <b>187,5 m</b>.</li>
          <li><b>Mở khóa vùng in:</b> sheet <code>Total layout.1</code> và <code>Total layout.2</code> đã bỏ giới hạn vùng in cũ để nhìn đủ cả khu kho và 4 dây chuyền.</li>
        </ul>
      </div>
      <div class="mini-box">
        <h4>3 điểm số đo thực tế trong <code>(2).xlsx</code> nên rà lại ngoài xưởng</h4>
        <ul style="margin:4px 0 0; padding-left:18px; font-size:12px">
          <li><b>Chênh lệch 2 nhánh chữ U của AGV:</b> quãng đường <code>V + W</code> giữa nhánh dưới và nhánh trên chênh từ <code>+3,4 m</code> đến <code>+16,3 m</code> (rõ nhất ở <code>CONVEYING ASSY</code>: <code>247,0–263,3 m</code>).</li>
          <li><b><code>AMM IMAGE – STD18</code>:</b> chiều đi/về ghi <code>159,5 / 177,3 m</code> hơi đảo thứ tự so với <code>STD17</code> và <code>STD19</code> (tổng vòng vẫn ổn định <code>336,8 m</code>).</li>
          <li><b><code>AMM FUSER – STD11 đến STD18</code>:</b> chiều đi và chiều về cùng tăng khiến tổng vòng phình từ <code>348,5 m</code> lên <b>371,9 m</b> (nghi nhầm dấu cộng/trừ trên nhánh trên).</li>
        </ul>
      </div>
    </div>
  </section>

  <!-- SECTION 3: BOM CLEANING -->
  <section class="card" id="clean">
    <div class="sec-head">
      <h2><span class="sec-num">3</span>Kiểm tra &amp; chuẩn hóa danh mục 488 mã linh kiện — Khớp 100% <code>Total纏め</code></h2>
      <span class="sec-tag">Tệp sạch <code>phan-tich/cleaned_bom_4lines.xlsx</code> · 0 link ngoài · 0 lỗi công thức</span>
    </div>
    <div class="grid-3">
      <div class="mini-box" style="border-top:3px solid var(--amm)">
        <h4>1) Đã sạch lỗi trùng cờ &amp; công thức ở bản <code>(2).xlsx</code></h4>
        <p style="margin:0; font-size:12px">Các lỗi từng xuất hiện ở bản đầu <code>(1)</code> (22 mã IMAGE trùng cờ <code>CTU+AGV</code>, 45 công thức <code>VLOOKUP</code> gọi tệp ngoài, 8 dòng gõ nhầm <code>SDT19</code>) đều đã được xử lý sạch về <b>0</b> trong tệp nguồn duy nhất <code>Dữ liệu mô phỏng 4 line 1 (2).xlsx</code>.</p>
      </div>
      <div class="mini-box" style="border-top:3px solid var(--ctu)">
        <h4>2) Chuyển công thức động &amp; dọn tên định nghĩa lỗi</h4>
        <p style="margin:0; font-size:12px">Tệp <code>cleaned_bom_4lines.xlsx</code> loại bỏ hoàn toàn <b>232/387</b> tên vùng lỗi <code>#REF!</code> còn sót trong file Excel, chuyển bảng tổng hợp <code>Total纏め</code> từ gõ tay sang công thức tự động <code>COUNTIFS/SUMIFS</code> và chuẩn hóa duy nhất 1 điểm <code>DLP STD16</code>.</p>
      </div>
      <div class="mini-box" style="border-top:3px solid #d97706">
        <h4>3) Giữ nguyên 10 dòng quy cách <code>入数</code> lẻ</h4>
        <p style="margin:0; font-size:12px">Có <b>10 mã</b> (4 mã <code>DLP</code> quy cách <code>21,4</code> và 6 mã <code>FUSER</code>) ghi số lượng/thùng không nguyên. Toàn bộ được giữ nguyên đúng theo tệp khách hàng để số thùng/ngày khớp tuyệt đối <b>1.095,07 thùng/ngày</b>.</p>
      </div>
    </div>

    <div class="grid-2" style="margin-top:12px; align-items:start">
      <div>
        <h3>Bảng tổng hợp 488 mã linh kiện theo phương thức cấp phát</h3>
        <div class="tbl-wrap">
          <table>
            <thead>
              <tr><th>Nhóm xe</th><th class="num">Số mã (bản v2)</th><th class="num">Thùng/ngày</th><th class="num">Thùng/h (7,6h)</th><th class="num">Tỷ trọng</th><th>Xuất xứ</th></tr>
            </thead>
            <tbody>
              <tr>
                <td><span class="pill pill-blue">CTU</span></td>
                <td class="num"><b>189</b></td>
                <td class="num"><b>{fmt_vi(ms['CTU']['boxes_day'],2)}</b></td>
                <td class="num">{fmt_vi(ms['CTU']['boxes_h_nominal_7_6'],2)}</td>
                <td class="num">47,1%</td>
                <td>VN: 189</td>
              </tr>
              <tr>
                <td><span class="pill pill-ok">AMM</span></td>
                <td class="num"><b>75</b></td>
                <td class="num"><b>{fmt_vi(ms['AMM']['boxes_day'],2)}</b></td>
                <td class="num">{fmt_vi(ms['AMM']['boxes_h_nominal_7_6'],2)}</td>
                <td class="num">3,2%</td>
                <td>VN: 75</td>
              </tr>
              <tr>
                <td><span class="pill pill-amber">AGV</span></td>
                <td class="num"><b>224</b></td>
                <td class="num"><b>{fmt_vi(ms['AGV']['boxes_day'],2)}</b></td>
                <td class="num">{fmt_vi(ms['AGV']['boxes_h_nominal_7_6'],2)}</td>
                <td class="num">49,7%</td>
                <td>VN: 112 · HK: 100 · JP: 12</td>
              </tr>
              <tr class="row-tot">
                <td>TỔNG</td><td class="num">488 mã</td>
                <td class="num">{fmt_vi(audit['total_boxes_day'],2)}</td>
                <td class="num">{fmt_vi(audit['total_boxes_day']/7.6,2)}</td>
                <td class="num">100,0%</td>
                <td>488 mã duy nhất (0 trùng)</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="muted">Ghi chú: Nếu chia theo thời lượng chạy chính xác <code>238 × 115 = 27.370 s (7,6028 h)</code>, lưu lượng là CTU <code>67,91</code> · AMM <code>4,61</code> · AGV <code>71,53</code> thùng/giờ.</p>
      </div>
      <figure class="ev-card">
        <img class="pos-top-warn" src="{imgs['vid_excel_warn']}" alt="Cảnh báo Automatic update of links has been disabled trong video họp bản cũ" onclick="openLb(this)">
        <figcaption><b>Bằng chứng lịch sử (video họp 23:00 — bản Excel cũ <code>(1)</code>):</b> Thanh cảnh báo <code>Automatic update of links has been disabled</code> từng làm 45 dòng <code>VLOOKUP</code> có nguy cơ lỗi <code>#N/A</code>. Lỗi này đã được xóa sạch ở tệp nguồn chuẩn <code>(2).xlsx</code>.</figcaption>
      </figure>
    </div>

    <details>
      <summary>Danh sách 10 dòng có quy cách đóng gói <code>入数</code> (cột F) không nguyên</summary>
      <div class="tbl-wrap" style="margin-top:8px">
        <table>
          <thead><tr><th class="num">Dòng</th><th>Line</th><th>Mã LK</th><th>Tên linh kiện</th><th>Xe</th><th class="num">SL/máy</th><th class="num">入数 (F)</th><th class="num">Th/ngày</th></tr></thead>
          <tbody>{nonint_html}</tbody>
        </table>
      </div>
    </details>
  </section>

  <!-- SECTION 4: PHYSICAL SPEC -->
  <section class="card" id="physical">
    <div class="sec-head">
      <h2><span class="sec-num">4</span>Bố trí mặt bằng, băng tải 1 chiều &amp; cơ chế cấp/thu vỏ (<code>Detail layout</code> &amp; <code>Total layout.2</code>)</h2>
      <span class="sec-tag">Khớp 100% mặt bằng kho dọc, 80 ca thao tác và bản mô phỏng 3D</span>
    </div>

    <h3>4.1. Luồng giao thông tổng thể trên <code>Total layout.2</code> &amp; quy tắc chạy xe đã khóa</h3>
    {svg_factory_layout_2x2()}
    <div class="callout">
      <b>4 quy tắc vật lý chính đã đưa vào mô phỏng 2D/3D (khớp <code>Total layout.2</code>):</b><br>
      (1) <b>3 đội xe đi chung 1 cửa cuốn (<code>シャッタードア</code> phía trên):</b> lưu lượng thực tế ở Phương án B đạt <b>203,6 lượt/giờ</b> (đỉnh <b>231 lượt/giờ</b> cả đi lẫn về); cửa cuốn phía dưới chưa nối tuyến.<br>
      (2) <b>Hành lang giữa 4 line là đường 1 làn không vượt (giữ khoảng cách 2 m):</b> công nhân (<code>K1–K10</code> mặt Nam, <code>K11–K20</code> mặt Bắc) đứng 2 mặt ngoài; toàn bộ <code>CTU + AGV + AMM</code> chạy 1 chiều Tây → Đông xuyên giữa lòng 4 line, tuyệt đối không vượt hay xuyên nhau. Mọi xe dừng cấp/thu hàng (<code>CTU 13 s</code>, <code>AGV 100 s/thùng</code>, <code>AMM</code>) hoặc dừng lỗi nhỏ đều giữ chặt làn, buộc đoàn xe sau nối đuôi chờ.<br>
      (3) <b>3 điểm sạc 20 s &amp; điểm trả vỏ <code>32</code>:</b> khi quay về qua cửa cuốn (<code>30→31→32→33</code>), riêng <b>CTU</b> dừng <code>13 s</code> trả vỏ Oricon tại điểm <code>32</code> rồi vượt <code>EV</code> về sạc tại vòng xanh dương <code>C</code>; <b>AMM</b> chạy thẳng qua <code>32</code> vượt <code>EV</code> về vòng xanh lá <code>A</code>; <b>AGV</b> rẽ lên ngay tại điểm <code>33</code> về vòng vàng <code>A</code> mà không vượt <code>EV</code> (nên vòng <code>V+W</code> ngắn hơn AMM <b>85,9 m</b>).<br>
      (4) <b>Vòng băng tải kho AMS 1 chiều thuận chiều kim đồng hồ (↻):</b> nhánh Tây chạy lên Bắc (↑) → cua Bắc sang Đông (→) → nhánh Đông chạy xuống Nam (↓) → cua Nam sang Tây (←). Phân biệt rõ màu nắp thùng trên 3D/2D: <b>thùng xuất kho (nắp xanh dương)</b> từ cổng xả Block 2/3 lên nhánh Tây → cua Bắc → xuống nhánh Đông và <b>rẽ dứt điểm ra Cửa xuất CTU</b> (không bao giờ đi quá xuống Nam); <b>thùng nhập kho (nắp xanh lá)</b> từ Cổng nhập kho vào nhánh Đông đi xuống Nam (qua ngang Cửa xuất CTU không rẽ ra) → cua Nam → lên nhánh Tây rẽ vào 2 băng tải đệm xanh để ACR cất kệ. Toàn vòng chạy cùng 1 tốc độ con lăn <code>0,68 m/s</code>, chống đè <code>≥ 0,72 m</code>; sức chứa xuất kho tối đa <b>20 thùng</b> (nếu đầy sẽ chặn ngược ACR tại cổng xả Block 2/3).<br>
      (5) <b>Luồng ACR cấp phát 1 chiều bên trái &amp; 2 điểm sạc ACR trên line:</b> làn sát băng tải chạy xuống Nam (↓) qua điểm sạc ACR (đặt ngay phía trên cổng xuất Block 3 và Block 2) → cổng xuất/nhập (giao/nhận thẳng bằng càng bên trái mà không cần xoay 180°) → rẽ Tây dọc biên Nam (←) → chạy lên Bắc (↑) vào đúng lối kệ cần lấy/cất (mặt bên trái lối đi lấy thẳng 1 lượt; mặt bên phải lối đi chạy 3 lượt và chỉ quay 180° tại 2 đầu lối thoáng ngoài kệ); riêng vùng trước mặt giá đầu tiên (dãy 8, làn ngoài cùng bên phải) xe đi thẳng 1 lượt lên Bắc khi có lệnh lấy/cất thùng Oricon trên mặt Đông giá đó.
    </div>

    <h3>4.2. Cơ chế cấp phát &amp; thu hồi vỏ thùng rỗng 3 tầng tại 80 ca thao tác (<code>Detail layout</code>)</h3>
    {svg_workstation_3tier()}
    <div class="tbl-wrap">
      <table>
        <thead>
          <tr><th style="width:90px">Đội xe</th><th>Loại thùng</th><th>Điểm lấy hàng trong kho</th><th>Vị trí cấp đầy tại line</th><th>Vị trí thu hồi vỏ rỗng</th></tr>
        </thead>
        <tbody>
          <tr>
            <td><span class="pill pill-blue">CTU</span></td>
            <td>Oricon / Hancon<br><span class="muted">(chạy 1 đổi 1)</span></td>
            <td>Cửa xuất băng tải từ <code>ACR Block 2 &amp; 3</code> (<code>340 s</code> ACR + <code>97 s</code> băng tải; lấy <code>13 s</code>)</td>
            <td>Tầng trên <b>giá STD</b> bằng mặt bàn (để trống khi nghỉ, chỉ giao nhận tức thời <code>13 s</code>; lưu trữ trên Giá Ori 2 bên hông, lối thoát <code>600 mm</code>)</td>
            <td>Thu tầng dưới <b>giá STD</b> (2 vị trí trống chờ trả <code>空ORI</code>) → trả tại <b>điểm <code>32</code></b> (<code>13 s</code>)</td>
          </tr>
          <tr>
            <td><span class="pill pill-amber">AGV</span></td>
            <td>非Oricon<br><span class="muted">(gom trong 2×Takt ≤3 cùng nhánh)</span></td>
            <td>Vòng vàng <code>A</code> sát cửa cuốn (<code>V+W 235–263 m</code>; nhận kho <b>100 s/thùng</b>)</td>
            <td>Cấp tức thời vào <b>Giá STD</b> (để trống khi nghỉ) → lưu trên Giá AGV 2 bên hông — tổng cấp &amp; thu <b>100 s/thùng</b></td>
            <td>Chỉ trả vỏ rỗng tại <b>gầm bàn dưới chân công nhân</b> (<code>空 非ORI</code>)</td>
          </tr>
          <tr>
            <td><span class="pill pill-ok">AMM</span></td>
            <td>Cellcon<br><span class="muted">(khay trên ≤6 hộp)</span></td>
            <td>Nhận vỏ <code>空HAN-C</code> đầu Đông <b>giá HAN_C棚 7 m (PA 2 · 8 tầng = 96 vỏ)</b> → gắp hộp dọc mặt Đông <b>4 giá Cellcon (12 tầng, 96 mã)</b> cạnh vòng xanh lá <code>A</code></td>
            <td><b>Thu vỏ trước → cấp đầy sau</b> lên tầng trên (<code>2階/3階</code>), trọn gói <b>127 s/cellcon</b></td>
            <td>Thu vỏ <code>空CELL</code> tại <b>tầng dưới (<code>1階</code>)</b> (cắt 1 góc bàn cho tay gắp)</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p class="muted">Ghi chú kỹ thuật: Trích chú thích trên <code>Detail layout</code>: <i>"-CTU: cấp phát Oricon/hancon vào STD và thu hồi thùng rỗng ở STD · -AGV: cấp phát thùng thường vào STD và thu hồi thùng rỗng ở gầm bàn · -AMM: cấp phát Cellcon vào mặt bàn tầng 2 của bàn thao tác và thu hồi thùng rỗng ở mặt bàn thao tác tầng 1"</i>. Theo thông số thực tế, AMM chỉ dùng <b>khay trên (tối đa 6 hộp)</b>, khay dưới không vận hành; cần kiểm tra thực địa tầm với tầng 3 bàn thao tác (<code>~1.404 mm</code> so với tầm với <code>1.300 mm</code> của AMM).</p>

    <h3>4.3. Tư liệu hình ảnh gốc trích xuất từ Excel &amp; video họp (nhấn để phóng to)</h3>
    <div class="gallery">
      <figure class="ev-card">
        <img src="{imgs['kyocera_table']}" alt="Bản vẽ và ảnh thực tế bàn thao tác 3 tầng trong Detail layout" onclick="openLb(this)">
        <figcaption><b>Bàn thao tác 3 tầng (<code>Detail layout</code>):</b> Ảnh &amp; kích thước bàn thao tác 3 tầng (<code>3階/2階/1階</code> + gầm bàn) kèm ghi chú bàn nghiêng &amp; cắt góc cho tay gắp AMM.</figcaption>
      </figure>
      <figure class="ev-card">
        <img class="contain" src="{imgs['han_c_rack']}" alt="Cụm kệ trượt trọng lực 7m cho hộp Cellcon" onclick="openLb(this)">
        <figcaption><b>Cụm 4 giá Cellcon (Bắc) &amp; giá HAN_C棚 7 m (Nam):</b> Băng tải kho AMS cấp thẳng cho robot xám chạy ray dọc nạp vào 4 giá Cellcon; giá <code>HAN_C棚</code> dài 7 m (PA 2: 8 tầng × 12 = 96 vỏ) cấp ngang vỏ <code>空HAN-C</code> rỗng ở đầu Đông (600–1.000 mm) cho AMM; còn vỏ Cellcon rỗng đưa về vị trí phân loại P/S + Baffa cạnh thang máy EV.</figcaption>
      </figure>
      <figure class="ev-card">
        <img class="contain" src="{imgs['amm_robot']}" alt="Robot AMM 6 trục trong Detail layout" onclick="openLb(this)">
        <figcaption><b>Robot AMM (<code>Detail layout</code> · <code>image6.png</code>):</b> Xe tự hành tích hợp tay gắp hộp Cellcon; khi vận hành thực tế chỉ dùng khay trên (chở tối đa 6 hộp/chuyến).</figcaption>
      </figure>
      <figure class="ev-card">
        <img class="contain" src="{imgs['uline_single']}" alt="Bố trí 1 line chữ U 19,5 x 5,2m" onclick="openLb(this)">
        <figcaption><b>1 line chữ U (<code>Total layout.2</code> · <code>image9.png</code>, 19,5×5,2 m):</b> Hành lang giữa 1 làn cho <code>CTU+AGV+AMM</code>, dưới <code>STD1–10</code>, trên <code>STD11–20</code>, 20 công nhân đứng mặt ngoài.</figcaption>
      </figure>
      <figure class="ev-card">
        <img src="{imgs['vid_layout_wh']}" alt="Total layout.2 khu kho AMS trong video họp 24:30" onclick="openLb(this)">
        <figcaption><b><code>Total layout.2</code> khu kho AMS (video 24:30):</b> 2 cụm kho ACR dọc, 3 điểm sạc <code>C / A / A</code>, điểm trả vỏ <code>32</code> và lối ra qua 1 cửa cuốn chung.</figcaption>
      </figure>
      <figure class="ev-card">
        <img src="{imgs['vid_layout_lines']}" alt="Total layout.2 lối sang DLP và IMAGE trong video họp 25:00" onclick="openLb(this)">
        <figcaption><b><code>Total layout.2</code> khu lắp ráp (video 25:00):</b> Luồng từ cửa cuốn đi thẳng xuyên giữa cặp line <code>DLP → IMAGE</code> và tuyến đường về phía Nam.</figcaption>
      </figure>
    </div>
  </section>

  <!-- SECTION 5: STOCKOUT RISK & FLEXSIM -->
  <section class="card" id="flexsim">
    <div class="sec-head">
      <h2><span class="sec-num">5</span>Rủi ro cạn tồn tại line &amp; Đối chiếu bản chạy thử FlexSim 2025</h2>
      <span class="sec-tag">Tệp <code>Ảnh FlexSim.xlsx</code> (6 ảnh · 23 mã riêng line FUSER) &amp; kiểm chứng đối chuẩn mô phỏng</span>
    </div>

    <h3>5.1. Vì sao không thể giữ cứng "3 thùng CTU / 2 thùng AGV" ở 4 mã vỏ lớn?</h3>
    {svg_stockout_race()}
    <div class="tbl-wrap">
      <table>
        <thead>
          <tr>
            <th>Mã &amp; Tên linh kiện</th><th>Vị trí</th><th>Xe</th><th class="num">SL / 入数</th>
            <th class="num">Th/ngày</th><th class="num">Hết 1 th</th><th class="num">Cấp (0 chờ)</th>
            <th class="num">Cần (0 chờ)</th><th class="num">Cần (có kẹt*)</th><th class="num">Tồn gợi ý</th><th>Mức rủi ro</th>
          </tr>
        </thead>
        <tbody>{"".join(risk_rows_html)}</tbody>
      </table>
    </div>
    <p class="muted">*<b>Khi có kẹt chờ:</b> CTU cộng thêm <code>340 s</code> (chờ 1 thùng trước ở ACR); AGV cộng thêm <code>100 s</code> chuẩn bị cơ sở (khi gom thực tế <code>k = 1..3</code> hộp thì cộng động <code>k × 100 s</code>); AMM cộng thêm <code>1.800 s</code> (chờ gom 30 phút). Thử nghiệm thực tế trong mô phỏng 4 line chứng minh: nếu giữ cứng kệ 3 thùng CTU / 2 thùng AGV (dù bố trí đủ <b>52 xe</b>), dây chuyền vẫn bị dừng <b>{fmt_vi(pkg_rigid['stops']['mean_total'],1)} lần / 5 ngày</b> (~71 lần/ngày)! Cần nâng sức chứa cho <b>4 mã vỏ lớn</b> (<code>3V2L700140</code>: <b>8–9 th</b>, <code>3V2XC29011</code>: <b>7 th</b>, <code>3V2ND29010</code>: <b>5–6 th</b>, <code>3V2L712010</code>: <b>5 th</b>) cộng 5 mã AGV từ 2 lên 3 thùng; <b>479 mã còn lại giữ nguyên</b>.</p>

    <h3>5.2. Đối chiếu mô phỏng hiện tại với kết quả chạy thử <code>FlexSim 2025</code> (23 mã riêng FUSER)</h3>
    <div class="grid-3">
      <div class="mini-box" style="border-top:3px solid var(--err)">
        <h4>Phạm vi cũ mới chỉ = 7,3% tải CTU</h4>
        <p style="margin:0; font-size:12px">Bản thử FlexSim 2025 chỉ nạp <b>23 mã của riêng <code>FUSER</code></b> = <b>37,73 th/ngày</b> (@238 máy = <b>7,31%</b> trong 516,27 th/ngày của CTU; log 5 ngày ghi <b>195 chuyến = 39,0 th/ngày</b>). Chưa có DLP, CONVEYING, IMAGE, AGV và AMM (tổng tải thực tế 4 line gấp <b>29 lần</b>).</p>
      </div>
      <div class="mini-box" style="border-top:3px solid #d97706">
        <h4>Đối chuẩn <code>1 ACR + 1 CTU</code> (dừng line sớm)</h4>
        <p style="margin:0; font-size:12px"><b>FlexSim 2025:</b> dừng line tại <b>7.047,93 s</b> (<code>image4.png</code>), CTU <b>73,79%</b>, ACR <b>17,77%</b>.<br><b>Mô phỏng 4 line:</b> dừng line tại <b>{fmt_vi(cal1['sim_end_s'],1)} s</b> (<code>{cal1['first_stop_part']}</code>), <code>{cal1['trips_completed_5d']}</code> chuyến, hoạt động thực CTU <b>{fmt_vi(cal1['ctu']['active_util_pct'],1)}%</b>, ACR <b>{fmt_vi(cal1['acr']['active_util_pct'],1)}%</b>.</p>
      </div>
      <div class="mini-box" style="border-top:3px solid #1e3a8a">
        <h4>Đối chuẩn <code>3 ACR + 5 CTU</code> (xếp hàng chờ bãi)</h4>
        <p style="margin:0; font-size:12px"><b>FlexSim 2025 (5 ngày):</b> 0 dừng line, CTU <b>77,2–83,2%</b>, ACR <b>64,5–68,0%</b> (phần lớn là chờ xếp hàng về gốc <code>~53–59%</code>).<br><b>Mô phỏng 4 line:</b> 0 dừng line, <b>{cal2['trips_completed_5d']}</b> chuyến, nếu cộng chờ xếp hàng ở bãi đạt CTU <b>{fmt_vi(cal2['ctu']['flexsim_equiv_total_pct'],1)}%</b>, ACR <b>{fmt_vi(cal2['acr']['flexsim_equiv_total_pct'],1)}%</b> — khớp sát bản gốc!</p>
      </div>
    </div>

    {svg_flexsim_3x5_breakdown()}
    <div class="callout warn">
      <b>Bài học rút ra cho mô phỏng đủ 4 Line:</b> Do thiết bị hiện hữu quy định <b>CTU chạy 1 đổi 1</b> và lòng giữa 4 line chỉ có <b>1 làn không vượt</b>, mỗi khi AGV dừng <code>100 s/thùng</code> tại <code>DLP</code> hoặc <code>CONVEYING</code> sẽ làm đoàn CTU phía sau nối đuôi chờ (~<code>18–22%</code> thời gian ca). Vì vậy, dù nhẩm tay lý thuyết chỉ cần <b>15,3 CTU</b>, mô phỏng đầy đủ trên đường 1 làn chứng minh cần <b>25–30 CTU</b> (và nếu mở chỗ tránh cho AGV sẽ tiết kiệm ngay <b>4–5 CTU</b>).
    </div>

    <details>
      <summary>Đối chiếu chi tiết 23 mã Oricon trong FlexSim với BOM Excel (1 mã không có trong Excel · {param_diff_cnt}/22 lệch loại xe/入数/SL)</summary>
      <div class="tbl-wrap" style="margin-top:8px">
        <table>
          <thead><tr><th>Mã LK</th><th>Flex K/STD</th><th class="num">Flex 入数/SL</th><th class="num">Tồn đầu ngày</th><th class="num">Flex th/ng</th><th>XL Xe</th><th>XL K/STD</th><th class="num">XL 入数/SL</th><th>Khác biệt so với BOM Excel</th></tr></thead>
          <tbody>{"".join(flex23_html)}</tbody>
        </table>
      </div>
      <p class="muted" style="margin-top:6px">Đáng chú ý: <code>3W2V825040</code> khởi đầu ngày với tồn đầu = 9 (chỉ hơn ngưỡng gọi = 8 đúng 1 chi tiết). Mô hình FlexSim cũ dùng danh mục FUSER nháp; mô phỏng hiện tại đã dùng chuẩn 488 mã từ <code>Dữ liệu mô phỏng 4 line 1 (2).xlsx</code>.</p>
    </details>

    <h3>5.3. Hình ảnh mô hình trong <code>Ảnh FlexSim.xlsx</code> (6 ảnh · nhấn để phóng to)</h3>
    <div class="gallery">
      <figure class="ev-card">
        <img src="{imgs['flex_table']}" alt="FlexSim Oricon Usage 23 dòng (image1.png)" onclick="openLb(this)">
        <figcaption><b>1/6 · Bảng 23 mã FUSER (<code>image1.png</code>):</b> Chỉ nạp 23 mã của riêng line FUSER (<code>STD1–STD18</code>); 3 line còn lại bỏ trống.</figcaption>
      </figure>
      <figure class="ev-card">
        <img class="pos-top-right" src="{imgs['flex_param']}" alt="FlexSim tab Parameter TaktTime=115 Inventory Trigger=8 và line chữ U 3D (image2.png)" onclick="openLb(this)">
        <figcaption><b>2/6 · Thông số &amp; line 3D (<code>image2.png</code>):</b> Thiết lập <code>Takt = 115 s</code>, ngưỡng gọi <code>8</code>; chỉ dựng 1 line chữ U trên đường đơn 1 chiều.</figcaption>
      </figure>
      <figure class="ev-card">
        <img src="{imgs['flex_overview']}" alt="FlexSim toàn cảnh 3D kho và bảng Block 2 ACR=3 CTU=5 (image3.png)" onclick="openLb(this)">
        <figcaption><b>3/6 · Toàn cảnh 3D &amp; bảng số xe (<code>image3.png</code>):</b> Kết nối kho Block 2/3, đường xuất Oricon và trả vỏ về line FUSER; ô nhập đặt <code>ACR = 3</code>, <code>CTU = 5</code>.</figcaption>
      </figure>
      <figure class="ev-card">
        <img src="{imgs['flex_stop1']}" alt="FlexSim 1 ACR + 1 CTU dừng tại 7047.93s (image4.png)" onclick="openLb(this)">
        <figcaption><b>4/6 · Dừng line #1 (<code>image4.png</code>):</b> <code>1 ACR + 1 CTU</code>, ngưỡng gọi <code>8</code> → dừng dây chuyền tại <b>7.047,93 s</b>.</figcaption>
      </figure>
      <figure class="ev-card">
        <img src="{imgs['flex_1x1']}" alt="1 ACR + 1 CTU utilization 73.79% / 17.77% (image5.png)" onclick="openLb(this)">
        <figcaption><b>5/6 · Tỷ lệ chạy <code>1+1</code> (<code>image5.png</code>, 11.960 s):</b> CTU <b>73,79%</b>, ACR <b>17,77%</b> — không có chờ xếp hàng do chỉ có 1 xe.</figcaption>
      </figure>
      <figure class="ev-card">
        <img src="{imgs['flex_3x5']}" alt="3 ACR + 5 CTU kết thúc 381600s (image6.png)" onclick="openLb(this)">
        <figcaption><b>6/6 · Tỷ lệ chạy <code>3+5</code> (<code>image6.png</code>, 381.600 s):</b> CTU <b>77,2%–83,2%</b>, ACR <b>64,5%–68,0%</b> — phần màu xanh đậm chờ đường về gốc chiếm hơn nửa.</figcaption>
      </figure>
    </div>

    <h3>5.4. Khung hình đối chứng bổ sung từ video họp 1080p</h3>
    <div class="gallery gallery-2">
      <figure class="ev-card">
        <img src="{imgs['vid_stop2']}" alt="Video họp 07:30 dừng tại 11520.39s" onclick="openLb(this)">
        <figcaption><b>Dừng line #2 (video 07:30):</b> Tiếp tục dừng tại <b>11.520,39 s</b> (10:57:00) cùng cấu hình <code>1 ACR + 1 CTU</code>.</figcaption>
      </figure>
      <figure class="ev-card">
        <img src="{imgs['vid_log195']}" alt="Lịch sử xác nhận 195 chuyến CTU (video 19:30)" onclick="openLb(this)">
        <figcaption><b>Nhật ký chuyến CTU (video 19:30):</b> Ghi nhận đúng <b>195 chuyến / 5 ngày</b> (= 39,0 th/ngày). Mã <code>3V2ND00160</code> lặp đều mỗi <code>2.300 s = 20 × 115 s</code>.</figcaption>
      </figure>
    </div>
  </section>

  <!-- SECTION 6: FINAL SIMULATION FLEET SIZING -->
  <section class="card" id="des">
    <div class="sec-head">
      <h2><span class="sec-num">6</span>Kết quả mô phỏng tính toán số xe cho đủ 4 Line (488 mã)</h2>
      <span class="sec-tag">5 ngày liên tiếp (136.850 s) × 5 lần chạy · Đường 1 làn không vượt (giữ khoảng cách 2 m · 0 va chạm)</span>
    </div>

    <div class="grid-4">
      <div class="kpi">
        <div class="lbl">ACR (Block 2 + Block 3)</div>
        <div class="val" style="color:var(--ctu)">{pkg_a['fleet']['ACR']} · {pkg_b['fleet']['ACR']} · {pkg_c['fleet']['ACR']} <small>xe</small></div>
        <div class="sub">PA A (chỉ xuất): <b>9</b> · PA B (nhập 300): <b>14</b> · PA C (nhập 516): <b>18</b></div>
      </div>
      <div class="kpi">
        <div class="lbl">CTU (chạy 1 đổi 1)</div>
        <div class="val" style="color:var(--ctu)">{pkg_a['fleet']['CTU']} · {pkg_b['fleet']['CTU']} · {pkg_c['fleet']['CTU']} <small>xe</small></div>
        <div class="sub">Không lỗi 100%: <b>25</b> · 95% (PA B): <b>27</b> · 90% (PA C): <b>30 xe</b></div>
      </div>
      <div class="kpi k-agv">
        <div class="lbl">AGV (gom 2×Takt ≤3 cùng nhánh)</div>
        <div class="val" style="color:var(--agv)">{pkg_a['fleet']['AGV']} · {pkg_b['fleet']['AGV']} · {pkg_c['fleet']['AGV']} <small>xe</small></div>
        <div class="sub">Gốc A (<code>V+W</code>) · 30 m/phút · 100+100 s/th · PA B <b>16 xe = {fmt_vi(pkg_b['agv_capex_usd'],0)} USD*</b></div>
      </div>
      <div class="kpi k-amm">
        <div class="lbl">AMM (khay trên ≤6 hộp)</div>
        <div class="val" style="color:var(--amm)">{pkg_b['fleet']['AMM']} <small>xe</small></div>
        <div class="sub">1 xe = <b>{fmt_vi(amm1_m5['util_pct']['AMM'],1)}%</b> (5 hộp) / <b>{fmt_vi(amm1_m6['util_pct']['AMM'],1)}%</b> (6 hộp) · <b>2 xe</b> (1 chính + 1 dự phòng)</div>
      </div>
    </div>

    <div class="callout ok">
      <b>Kết luận đề xuất — Phương án B ({pkg_b['total_vehicles']} xe: 14 ACR · 27 CTU · 16 AGV · 2 AMM):</b>
      Đáp ứng đủ cả 4 dây chuyền + <b>300 thùng nhập kho/ca</b> + CTU không lỗi <b>95%</b>, với <b>0 va chạm / 0 vượt xe</b> suốt 5 ngày làm việc liên tiếp (T2–T6, đồng bộ 3 khung nghỉ 10:00–10:10, 11:30–12:30, 15:00–15:10). Tỷ lệ chạy các đội xe đều dưới 80% (<code>ACR {fmt_vi(pkg_b['util_pct']['ACR'],1)}% · CTU {fmt_vi(pkg_b['util_pct']['CTU'],1)}% · AGV {fmt_vi(pkg_b['util_pct']['AGV'],1)}% · AMM {fmt_vi(pkg_b['util_pct']['AMM'],1)}%</code>); với ngưỡng gọi chuẩn bảng yêu cầu <code>Đường thông + 2×Takt (230 s)</code> có <b>{fmt_vi(pkg_b['stops']['mean_total'],1)} lượt thiếu/5 ngày</b> do kẹt đường 1 làn vượt quá 230 s. <span class="muted"><i>(Đơn giá AGV mới tham khảo: 8.857 USD/xe = 5.218 thân + 3.639 khung tự động; chưa gồm ACR, CTU, AMM.)</i></span>
    </div>

    {svg_des_comparison(des4)}

    <div class="tab-bar" role="tablist">
      <button class="btn-chip active" data-tab="t-ctu">3 Phương án xe &amp; ACR / CTU / Băng tải</button>
      <button class="btn-chip" data-tab="t-agv">Độ nhạy AGV (9 kịch bản)</button>
      <button class="btn-chip" data-tab="t-amm">Độ nhạy AMM (6 kịch bản)</button>
      <button class="btn-chip" data-tab="t-door">Cửa cuốn, Kẹt đường &amp; Tồn đầu Ngày 1</button>
    </div>

    <div id="t-ctu" class="tab-pane active">
      <div class="tbl-wrap">
        <table>
          <thead>
            <tr>
              <th>Phương án tích hợp 4 Line AMS</th>
              <th class="num">(ACR, CTU, AGV, AMM)</th>
              <th class="num">Tổng xe</th>
              <th class="num">Chi phí AGV*</th>
              <th class="num">Tỷ lệ chạy (ACR/CTU/AGV/AMM)</th>
              <th class="num">Chờ CTU (95%)</th>
              <th class="num">Cửa cuốn (2 chiều)</th>
              <th class="num">TB dừng</th>
              <th>Kết quả</th>
            </tr>
          </thead>
          <tbody>{"".join(pkg_rows_html)}</tbody>
        </table>
      </div>
      <p class="muted">Các mức sàn tính tay lý thuyết (chạy 100%, chưa tính chờ đường/tắc): <code>ACR = 6,41</code> · <code>CTU = 12,72</code> (30 m/phút) · <code>AGV = 10,62</code> · <code>AMM = 0,34</code>. Sức chứa ca thao tác theo sheet <code>Tổng hợp</code>: <b>TB 2 Cellcon &amp; 9 ngoài Cellcon · Tối đa 3 Cellcon &amp; 10 ngoài Cellcon</b> (lòng line <code>0,86 m</code>, lối thoát sau công nhân <code>600 mm</code>). Chi tiết từng kịch bản thay đổi thông số:</p>

      <details>
        <summary>Mở rộng: Độ nhạy nhập kho dùng chung ACR (11 kịch bản · từ 0 đến 516 thùng/ngày &amp; chia Block 2/3)</summary>
        <div class="tbl-wrap" style="margin-top:8px">
          <table>
            <thead><tr><th>Kịch bản nhập kho ACR</th><th class="num">ACR</th><th class="num">Tỷ lệ chạy</th><th class="num">Chờ đường</th><th class="num">Chờ CTU (95%)</th><th class="num">Cửa cuốn</th><th class="num">TB dừng</th><th>Kết quả</th></tr></thead>
            <tbody>{q1_rows_html}</tbody>
          </table>
        </div>
      </details>

      <details>
        <summary>Mở rộng: Thời gian băng tải xuất kho (97 s hay 194 s) &amp; sức chứa vật lý 20 thùng chặn ngược ACR (5 kịch bản)</summary>
        <div class="tbl-wrap" style="margin-top:8px">
          <table>
            <thead><tr><th>Kịch bản băng tải kho AMS</th><th class="num">ACR / CTU %</th><th class="num">Chờ CTU TB</th><th class="num">Chờ CTU (95%)</th><th class="num">Đỉnh băng tải</th><th class="num">Chặn ngược ACR/ca</th><th>Kết quả</th></tr></thead>
            <tbody>{"".join(q2_conv_html)}</tbody>
          </table>
        </div>
      </details>

      <details>
        <summary>Mở rộng: Ảnh hưởng tỷ lệ lỗi &amp; thời gian sạc CTU (10 kịch bản · 100% xuống 27,3%)</summary>
        <div class="tbl-wrap" style="margin-top:8px">
          <table>
            <thead><tr><th>Kịch bản tỷ lệ lỗi &amp; sạc CTU</th><th class="num">CTU</th><th class="num">Tỷ lệ chạy</th><th class="num">Chờ/Lỗi</th><th class="num">Chờ CTU (95%)</th><th class="num">Cửa cuốn</th><th class="num">TB dừng</th><th>Kết quả</th></tr></thead>
            <tbody>{q4_rows_html}</tbody>
          </table>
        </div>
      </details>
    </div>

    <div id="t-agv" class="tab-pane">
      <div class="tbl-wrap">
        <table>
          <thead>
            <tr>
              <th>Kịch bản AGV (tất cả 30 m/phút · gom cùng nhánh cửa sổ 2×Takt ≤3 thùng)</th>
              <th class="num">AGV</th>
              <th class="num">Tỷ lệ chạy</th>
              <th class="num">Chờ đường/gom</th>
              <th class="num">Cỡ mẻ TB</th>
              <th class="num">Cửa cuốn</th>
              <th class="num">TB dừng</th>
              <th>Kết quả</th>
            </tr>
          </thead>
          <tbody>{q3_agv_html}</tbody>
        </table>
      </div>
      <p class="muted">Với quãng đường <code>V/W</code> đo trực tiếp từ gốc vàng <code>A</code> sát cửa cuốn (<code>235–263 m</code>, tốc độ <b>30 m/phút</b>), quy tắc gom tối đa 3 thùng cùng hành lang trong cửa sổ <b>2×Takt (230 s, không ép khác công đoạn K)</b>, ngưỡng 1 mã chuẩn bị <code>100 s</code> (thực tế <code>k×100 s</code>) + cấp và thu vỏ gầm bàn <code>100 s/thùng</code> giúp giảm mạnh số lượt chạy lẻ.</p>
    </div>

    <div id="t-amm" class="tab-pane">
      <div class="tbl-wrap">
        <table>
          <thead>
            <tr>
              <th>Kịch bản AMM (75 mã Cellcon · 2 thùng tại công đoạn)</th>
              <th class="num">AMM</th>
              <th class="num">Tỷ lệ chạy</th>
              <th class="num">Chờ đường</th>
              <th class="num">Cỡ mẻ TB</th>
              <th class="num">Cửa cuốn</th>
              <th class="num">TB dừng</th>
              <th>Kết quả</th>
            </tr>
          </thead>
          <tbody>{amm_det_html}</tbody>
        </table>
      </div>
      <p class="muted">Mã AMM tiêu thụ nhanh nhất là <code>3V2L714330</code> (DLP STD7, 2,07 th/ngày = <b>220,4 phút/hộp</b>). Với thao tác khách hàng <code>127 s/cellcon</code>, tốc độ <code>30 m/phút</code> và đường 1 làn, 1 AMM chỉ bận <b>{fmt_vi(amm1_m6['util_pct']['AMM'],1)}%</b> (6 hộp) hoặc <b>{fmt_vi(amm1_m5['util_pct']['AMM'],1)}%</b> (5 hộp); đề xuất bố trí <b>2 AMM</b> (1 chạy chính + 1 dự phòng bảo trì, bận <b>21,3–26,3%</b>).</p>
    </div>

    <div id="t-door" class="tab-pane">
      <h3>A. Lưu lượng qua 1 cửa cuốn chung (2 chiều đi + về)</h3>
      <div class="tbl-wrap">
        <table>
          <thead>
            <tr>
              <th>Phương án</th>
              <th class="num">CTU ch/h</th><th class="num">AGV ch/h</th><th class="num">AMM ch/h</th>
              <th class="num">Lượt cửa/h (TB)</th><th class="num">Giờ đông nhất</th><th class="num">Giãn cách TB</th>
            </tr>
          </thead>
          <tbody>{door_html}</tbody>
        </table>
      </div>

      <h3>B. Phân rã thời gian chờ đường / kẹt theo đội xe — Phương án B (59 xe)</h3>
      <div class="tbl-wrap">
        <table>
          <thead>
            <tr>
              <th>Đội xe</th><th class="num">Tổng chờ (% · phút/ngày)</th><th class="num">Kẹt 1 làn &amp; đường nối</th><th class="num">Chờ gom AGV (2×Takt)</th><th class="num">Dừng lỗi nhỏ</th>
            </tr>
          </thead>
          <tbody>{"".join(blk_fleet_html)}</tbody>
        </table>
      </div>
      <p class="muted">CTU chịu chờ tổng <b>{fmt_vi(pb_blk_ctu['total_pct'],2)}%</b> (<b>{fmt_vi(pb_blk_ctu['track_pct'],2)}%</b> do xếp hàng sau AGV dừng 100 s/thùng trên hành lang 1 làn + <b>{fmt_vi(pb_blk_ctu['minor_stop_pct'],2)}%</b> lỗi nhỏ); AGV chịu chờ <b>{fmt_vi(pb_blk_agv['total_pct'],2)}%</b> (<b>{fmt_vi(pb_blk_agv['track_pct'],2)}%</b> kẹt đường + <b>{fmt_vi(pb_blk_agv['batch_wait_pct'],2)}%</b> chờ gom trong cửa sổ <code>2×Takt = 230 s</code>).</p>

      <h3>C. So sánh 3 kịch bản tồn kho đầu Ngày 1 (thử trên Phương án B — 59 xe)</h3>
      <div class="tbl-wrap">
        <table>
          <thead>
            <tr>
              <th>Kịch bản tồn đầu Ngày 1 (07:45 Thứ 2)</th>
              <th class="num">Chờ đủ 4 line</th>
              <th class="num">Máy hụt N1 (F/C/D/I)</th>
              <th class="num">Thiếu Ngày 1</th>
              <th class="num">Thiếu N2–N5</th>
              <th class="num">Đầy băng tải 20 th</th>
              <th>Kết quả</th>
            </tr>
          </thead>
          <tbody>{"".join(q5_init_html)}</tbody>
        </table>
      </div>
      <p class="muted"><b>Kết luận khởi động ca:</b> Nếu để trống 488 mã lúc 07:45 Ngày 1, băng tải xuất kho bị đầy <b>20/20 thùng</b> và phải chờ tới <b>336,5 phút</b> mới cấp đủ thùng đầu tiên cho cả 4 dây chuyền (hụt toàn bộ 238 máy/line ở Ngày 1). Bắt buộc bố trí đủ tồn kho ban đầu trên ngưỡng gọi hàng trước 07:45 để đạt <b>0 lần dừng</b> suốt cả tuần.</p>
    </div>

    <div class="callout" style="margin-top:12px">
      <b>Kiểm chứng trực quan đồng bộ:</b> Toàn bộ kết quả bảng trên được xuất chung từ cùng 1 bộ dữ liệu với trình xem 2D/3D ngoại tuyến <code>bao-cao/replay_des_4lines.html</code> (80 ca thao tác + 80 công nhân + vòng băng tải kho 1 chiều sống) và bộ slide thuyết trình song ngữ Việt–Nhật 10 trang.
    </div>
  </section>

  <!-- SECTION 7: INTERACTIVE 488-ROW BOM EXPLORER -->
  <section class="card" id="explorer">
    <div class="sec-head">
      <h2><span class="sec-num">7</span>Tra cứu tương tác 488 mã BOM đã làm sạch</h2>
      <span class="sec-tag" id="bom-stats">Đang hiển thị 488 / 488 mã · 1.095,07 thùng/ngày</span>
    </div>
    <div class="filter-bar">
      <input type="search" id="f-q" placeholder="Tìm mã LK, tên LK, STD..." aria-label="Tìm kiếm mã linh kiện">
      <select id="f-unit" aria-label="Lọc theo Line">
        <option value="">Tất cả 4 Line</option>
        <option value="FUSER">FUSER (127)</option>
        <option value="CONVEYING ASSY">CONVEYING ASSY (139)</option>
        <option value="DLP">DLP (125)</option>
        <option value="IMAGE">IMAGE (97)</option>
      </select>
      <select id="f-mode" aria-label="Lọc theo phương thức">
        <option value="">Tất cả xe</option>
        <option value="CTU">CTU (189)</option>
        <option value="AGV">AGV (224)</option>
        <option value="AMM">AMM (75)</option>
      </select>
      <select id="f-risk" aria-label="Lọc theo rủi ro">
        <option value="">Mọi mức rủi ro</option>
        <option value="CRITICAL">Rất cao</option>
        <option value="HIGH">Cao</option>
        <option value="WATCH">Theo dõi</option>
        <option value="SAFE">An toàn</option>
      </select>
      <select id="f-flag" aria-label="Lọc theo ghi chú dữ liệu">
        <option value="">Mọi ghi chú dữ liệu</option>
        <option value="ov">Trùng cờ CTU+AGV (0 ở bản v2)</option>
        <option value="vl">VLOOKUP ngoài (0 ở bản v2)</option>
        <option value="sd">Lỗi chính tả SDT19 (0 ở bản v2)</option>
        <option value="ni">10 dòng 入数 lẻ</option>
        <option value="interp">Vị trí nội suy (0 ở bản v2)</option>
        <option value="conf">1 vị trí sửa KC (DLP STD16)</option>
      </select>
      <select id="f-limit" aria-label="Số dòng hiển thị">
        <option value="25">25 dòng/trang</option>
        <option value="50">50 dòng/trang</option>
        <option value="500">Hiện tất cả</option>
      </select>
      <button class="btn-chip" id="f-reset">Xóa lọc</button>
    </div>
    <div class="tbl-wrap">
      <table>
        <thead>
          <tr>
            <th class="num">Row</th><th>Line</th><th>Mã LK &amp; Tên</th><th>XS</th><th>Xe</th><th>STD</th>
            <th class="num">SL/Box</th><th class="num">Th/ngày</th><th class="num">1 th (p)</th>
            <th class="num">Đi/Về (m)</th><th class="num">Tổng vòng</th><th class="num">Cần (0 chờ)</th>
            <th class="num">Gợi ý</th><th>Rủi ro</th>
          </tr>
        </thead>
        <tbody id="bom-tbody"></tbody>
      </table>
    </div>
    <div id="bom-pager" class="hm-controls" style="justify-content:space-between"></div>
  </section>

  <!-- SECTION 8: CONFIRMATION POINTS & NEXT STEPS -->
  <section class="card" id="roadmap">
    <div class="sec-head">
      <h2><span class="sec-num">8</span>5 điểm cần xác nhận trước khi khóa đơn đặt hàng &amp; hướng cải tiến</h2>
      <span class="sec-tag">Đồng bộ với báo cáo thuyết trình &amp; bản mô phỏng 2D/3D</span>
    </div>
    <div class="grid-3">
      <div class="mini-box" style="border-left:4px solid #dc2626">
        <h4>1. Chốt 5 điểm trước khi đặt xe</h4>
        <ul style="margin:4px 0 0; padding-left:16px; font-size:12px">
          <li><b>Lượng nhập kho dùng chung ACR:</b> tách ngoài giờ SX (<code>0 th/ngày → 9 ACR</code>) hay nhập song song (<code>300 → 14 ACR</code>, <code>516 → 18 ACR</code>).</li>
          <li><b>Kế hoạch giảm lỗi CTU:</b> nâng từ mức chạy thử <code>27,3%</code> lên ổn định <code>90–95%</code>.</li>
          <li><b>Băng tải xuất kho (<code>97 s</code> hay <code>194 s</code>)</b> &amp; quy tắc gom cùng nhánh của AGV (cửa sổ <code>2×Takt = 230 s</code>, <code>k×100 s</code> thực tế) / AMM (chủ động <code>≤6 mã</code>), tốc độ <code>30 m/phút</code> đồng nhất CTU/AGV/AMM.</li>
          <li><b>Rà lại 3 điểm số đo trong <code>(2).xlsx</code>:</b> 2 nhánh AGV, <code>AMM IMAGE STD18</code>, <code>AMM FUSER STD11–18</code>.</li>
          <li><b>Duyệt tăng sức chứa cho 4 mã vỏ lớn</b> (<code>5–9</code> thùng) &amp; bổ sung báo giá <code>ACR, CTU, AMM</code>.</li>
        </ul>
      </div>
      <div class="mini-box" style="border-left:4px solid #2563eb">
        <h4>2. Cơ hội cải tiến giảm số xe &amp; kiểm tra cơ khí</h4>
        <ul style="margin:4px 0 0; padding-left:16px; font-size:12px">
          <li><b>Giảm ngay 4–5 CTU và 1 AGV:</b> mở chỗ tránh cho AGV hoặc rút ngắn thời gian dừng <code>100 s/thùng</code> tại <code>DLP</code> và <code>CONVEYING</code> (2 điểm nghẽn lớn nhất).</li>
          <li><b>Kiểm tra hiện trường:</b> tầm với tầng 3 bàn thao tác (<code>~1.404 mm</code> so với tầm với <code>1.300 mm</code> của AMM) và bề rộng cửa cuốn chung cho 2 làn xe đi/về song song (<code>203,6 lượt/giờ</code>, đỉnh <code>231/giờ</code>).</li>
        </ul>
      </div>
      <div class="mini-box" style="border-left:4px solid #059669">
        <h4>3. Khởi động ca &amp; nghiệm thu trực quan</h4>
        <ul style="margin:4px 0 0; padding-left:16px; font-size:12px">
          <li><b>Bắt buộc bố trí tồn kho ban đầu trước 07:45 Ngày 1:</b> tránh chờ khởi động <code>336,5 phút</code> và đầy băng tải xuất kho <code>20/20</code> thùng.</li>
          <li><b>Mở nghiệm thu trực tiếp:</b> trình mô phỏng 2D/3D song ngữ (80 ca thao tác, 80 công nhân, băng tải 1 chiều sống) và bộ slide thuyết trình 10 trang VI / JP.</li>
        </ul>
      </div>
    </div>

    <p class="muted" style="margin-top:10px">
      Tệp liên quan:
      <a href="replay_des_4lines.html"><b>Trình mô phỏng 2D/3D (replay_des_4lines.html)</b></a> ·
      <a href="TinhtoanthietbiCTU_AMM_AGV-4%20line%20AMS.pptx"><b>Slide báo cáo (VI)</b></a> ·
      <a href="TinhtoanthietbiCTU_AMM_AGV-4%20line%20AMS%20-%20JP.pptx"><b>Slide báo cáo (JP)</b></a> ·
      <a href="../phan-tich/cleaned_bom_4lines.xlsx"><b>Bảng BOM sạch (cleaned_bom_4lines.xlsx)</b></a>
    </p>
  </section>
</main>

<!-- LIGHTBOX -->
<div class="lightbox" id="lightbox" onclick="closeLb()" role="dialog" aria-modal="true" aria-label="Phóng to hình ảnh">
  <img id="lb-img" src="" alt="">
  <div class="lightbox-cap" id="lb-cap"></div>
</div>

<script>
const STD80 = {json.dumps(js_std80, ensure_ascii=False, separators=(",", ":"))};
const BOM = {json.dumps(js_bom, ensure_ascii=False, separators=(",", ":"))};
const UNITS = ["FUSER", "CONVEYING ASSY", "DLP", "IMAGE"];

function fmtVi(v, d = 2) {{
  return Number(v).toLocaleString("vi-VN", {{ minimumFractionDigits: d, maximumFractionDigits: d }});
}}

// --- Heatmap ---
let hmMetric = "t";
const hmColors = {{
  t: [220, 38, 38],
  c: [29, 78, 216],
  g: [180, 83, 9],
  m: [4, 120, 87],
}};

function renderHeatmap() {{
  const box = document.getElementById("heatmap-box");
  const maxVal = Math.max(0.01, ...STD80.map(r => r[hmMetric]));
  const [cr, cg, cb] = hmColors[hmMetric];
  let html = '<div class="hm-hdr" style="text-align:left">Line \\\\ STD</div>';
  for (let k = 1; k <= 20; k++) html += `<div class="hm-hdr">S${{k}}</div>`;
  const byKey = new Map(STD80.map(r => [`${{r.u}}|${{r.k}}`, r]));
  for (const u of UNITS) {{
    const shortU = u === "CONVEYING ASSY" ? "CONVEYING" : u;
    html += `<div class="hm-row-lbl">${{shortU}}</div>`;
    for (let k = 1; k <= 20; k++) {{
      const rec = byKey.get(`${{u}}|${{k}}`);
      const v = rec[hmMetric];
      const ratio = v / maxVal;
      const alpha = v === 0 ? 0.04 : (0.12 + 0.84 * Math.pow(ratio, 0.72));
      const bg = v === 0 ? "#f1f5f9" : `rgba(${{cr}},${{cg}},${{cb}},${{alpha.toFixed(2)}})`;
      const fg = ratio > 0.45 ? "#ffffff" : "#0f172a";
      const cls = rec.ds === "INTERPOLATED_U_LINE" ? "hm-cell interp" : "hm-cell";
      const txt = v === 0 ? "–" : (v >= 10 ? fmtVi(v, 0) : fmtVi(v, 1));
      html += `<div class="${{cls}}" style="background:${{bg}};color:${{fg}}" data-u="${{u}}" data-s="${{rec.s}}" title="${{u}} ${{rec.s}}: ${{fmtVi(v,2)}} th/ng">${{txt}}</div>`;
    }}
  }}
  box.innerHTML = html;
  const metricToMode = {{ t: "", c: "CTU", g: "AGV", m: "AMM" }};
  box.querySelectorAll(".hm-cell").forEach(el => {{
    el.addEventListener("mouseenter", () => showHmInfo(el.dataset.u, el.dataset.s));
    el.addEventListener("click", () => {{
      showHmInfo(el.dataset.u, el.dataset.s);
      document.getElementById("f-unit").value = el.dataset.u;
      document.getElementById("f-mode").value = metricToMode[hmMetric] || "";
      document.getElementById("f-risk").value = "";
      document.getElementById("f-flag").value = "";
      document.getElementById("f-q").value = el.dataset.s;
      curPage = 1;
      renderBom();
      document.getElementById("explorer").scrollIntoView({{ behavior: "smooth" }});
    }});
  }});
}}

function showHmInfo(u, s) {{
  const rec = STD80.find(r => r.u === u && r.s === s);
  if (!rec) return;
  const dsLbl = rec.ds === "CONFLICT_RESOLVED" ? "Đã chuẩn hóa xung đột" : "Đo trực tiếp Excel (2)";
  document.getElementById("heatmap-info").innerHTML =
    `<b>${{rec.u}} – ${{rec.s}} (Hạng #${{rec.rk}}/80)</b> · Tổng: <b>${{fmtVi(rec.t,2)}} th/ngày</b> (${{rec.n}} mã) ` +
    `| <span class="c-ctu">CTU: ${{fmtVi(rec.c,2)}} (${{rec.nc}})</span> ` +
    `| <span class="c-agv">AGV: ${{fmtVi(rec.g,2)}} (${{rec.ng}})</span> ` +
    `| <span class="c-amm">AMM: ${{fmtVi(rec.m,2)}} (${{rec.nm}})</span> ` +
    `<br><span class="muted">Quãng đường: CTU ${{fmtVi(rec.pm,1)}}/${{fmtVi(rec.tm,1)}} m · AMM ${{fmtVi(rec.qm,1)}}/${{fmtVi(rec.um,1)}} m · AGV ${{fmtVi(rec.vm,1)}}/${{fmtVi(rec.wm,1)}} m (${{dsLbl}}) · Mã lớn nhất: <code>${{rec.tp}}</code> (${{rec.tmode}}, ${{fmtVi(rec.tb,2)}} th/ng) — nhấn để lọc danh sách mã.</span>`;
}}

document.querySelectorAll("[data-hm]").forEach(btn => {{
  btn.addEventListener("click", () => {{
    document.querySelectorAll("[data-hm]").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    hmMetric = btn.dataset.hm;
    renderHeatmap();
  }});
}});

// --- DES Tabs ---
document.querySelectorAll("[data-tab]").forEach(btn => {{
  btn.addEventListener("click", () => {{
    document.querySelectorAll("[data-tab]").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".tab-pane").forEach(p => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(btn.dataset.tab).classList.add("active");
  }});
}});

// --- BOM Explorer ---
let curPage = 1;
function getFilteredBom() {{
  const q = document.getElementById("f-q").value.trim().toUpperCase();
  const u = document.getElementById("f-unit").value;
  const m = document.getElementById("f-mode").value;
  const rk = document.getElementById("f-risk").value;
  const fl = document.getElementById("f-flag").value;
  return BOM.filter(r => {{
    if (u && r.u !== u) return false;
    if (m && r.m !== m) return false;
    if (rk && r.rk !== rk) return false;
    if (fl === "ov" && !r.ov) return false;
    if (fl === "vl" && !r.vl) return false;
    if (fl === "sd" && !r.sd) return false;
    if (fl === "ni" && !r.ni) return false;
    if (fl === "interp" && r.ds !== "INTERPOLATED_U_LINE") return false;
    if (fl === "conf" && r.ds !== "CONFLICT_RESOLVED") return false;
    if (q) {{
      const isStdCode = /^STD\\d+$/.test(q);
      const isKCode = /^K\\d+$/.test(q);
      const matchStdExact = isStdCode && r.s === q;
      const matchKExact = isKCode && r.k === q;
      const matchTypo = Boolean(r.sd) && (q === "SDT" || q === "SDT19");
      const matchText = r.p.toUpperCase().includes(q) || r.pn.toUpperCase().includes(q) || (!isStdCode && !isKCode && (r.s.includes(q) || r.k.includes(q)));
      if (!matchStdExact && !matchKExact && !matchTypo && !matchText) return false;
    }}
    return true;
  }}).sort((a, b) => b.b - a.b);
}}

function esc(s) {{
  return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
}}

function renderBom() {{
  const list = getFilteredBom();
  const lim = parseInt(document.getElementById("f-limit").value, 10);
  const pages = Math.max(1, Math.ceil(list.length / lim));
  if (curPage > pages) curPage = pages;
  const slice = list.slice((curPage - 1) * lim, curPage * lim);
  const sumB = list.reduce((acc, x) => acc + x.b, 0);
  document.getElementById("bom-stats").textContent =
    `Hiển thị ${{list.length}} / ${{BOM.length}} mã · Tổng ${{fmtVi(sumB, 2)}} thùng/ngày (sắp xếp giảm dần)`;

  const mCls = {{ CTU: "pill-blue", AGV: "pill-amber", AMM: "pill-ok" }};
  const rCls = {{ CRITICAL: "pill-err", HIGH: "pill-warn", WATCH: "pill-amber", SAFE: "pill-ok" }};
  const rLbl = {{ CRITICAL: "Rất cao", HIGH: "Cao", WATCH: "Theo dõi", SAFE: "An toàn" }};
  const tbody = document.getElementById("bom-tbody");
  if (!slice.length) {{
    tbody.innerHTML = '<tr><td colspan="14" style="text-align:center;padding:18px;color:#64748b">Không có mã linh kiện nào khớp bộ lọc.</td></tr>';
  }} else {{
    tbody.innerHTML = slice.map(r => {{
      const tags = [
        r.ov ? '<span class="pill pill-blue" title="Đã xóa cờ AGV trùng">Trùng</span>' : "",
        r.vl ? '<span class="pill pill-err" title="Đã đóng băng VLOOKUP ngoài">VL</span>' : "",
        r.sd ? '<span class="pill pill-warn" title="Sửa từ SDT19">SDT</span>' : "",
        r.ni ? '<span class="pill pill-sky" title="入数 không nguyên">Lẻ</span>' : "",
      ].filter(Boolean).join(" ");
      const dGo = r.m === "CTU" ? r.pm : (r.m === "AMM" ? r.qm : r.vm);
      const dRet = r.m === "CTU" ? r.tm : (r.m === "AMM" ? r.um : r.wm);
      const dTot = dGo + dRet;
      return `<tr>
        <td class="num muted">R${{r.r}}</td>
        <td>${{r.u === "CONVEYING ASSY" ? "CONVEYING" : r.u}}</td>
        <td><code>${{esc(r.p)}}</code> ${{tags}}<br><span class="muted">${{esc(r.pn.slice(0,32))}}</span></td>
        <td>${{r.o}}</td>
        <td><span class="pill ${{mCls[r.m]}}">${{r.m}}</span></td>
        <td><code>${{r.s}}</code></td>
        <td class="num">${{r.d}} / ${{r.ni ? fmtVi(r.f,2) : r.f}}</td>
        <td class="num"><b>${{fmtVi(r.b,2)}}</b></td>
        <td class="num">${{fmtVi(r.spb,1)}}</td>
        <td class="num">${{fmtVi(dGo,1)}}/${{fmtVi(dRet,1)}}</td>
        <td class="num"><b>${{fmtVi(dTot,1)}} m</b></td>
        <td class="num">${{fmtVi(r.n0,2)}}</td>
        <td class="num"><b>${{r.rb}} th</b></td>
        <td><span class="pill ${{rCls[r.rk]}}">${{rLbl[r.rk] || r.rk}}</span></td>
      </tr>`;
    }}).join("");
  }}

  const pager = document.getElementById("bom-pager");
  pager.innerHTML = `<span class="muted">Trang ${{curPage}} / ${{pages}}</span>
    <div style="display:flex;gap:6px">
      <button class="btn-chip" ${{curPage<=1?"disabled":""}} id="pg-prev">← Trước</button>
      <button class="btn-chip" ${{curPage>=pages?"disabled":""}} id="pg-next">Sau →</button>
    </div>`;
  document.getElementById("pg-prev")?.addEventListener("click", () => {{ if (curPage > 1) {{ curPage--; renderBom(); }} }});
  document.getElementById("pg-next")?.addEventListener("click", () => {{ if (curPage < pages) {{ curPage++; renderBom(); }} }});
}}

["f-q","f-unit","f-mode","f-risk","f-flag","f-limit"].forEach(id => {{
  document.getElementById(id).addEventListener(id === "f-q" ? "input" : "change", () => {{
    curPage = 1;
    renderBom();
  }});
}});
document.getElementById("f-reset").addEventListener("click", () => {{
  ["f-q","f-unit","f-mode","f-risk","f-flag"].forEach(id => document.getElementById(id).value = "");
  document.getElementById("f-limit").value = "25";
  curPage = 1;
  renderBom();
}});

// --- Lightbox ---
function openLb(imgEl) {{
  const lb = document.getElementById("lightbox");
  document.getElementById("lb-img").src = imgEl.src;
  const fig = imgEl.closest("figure");
  document.getElementById("lb-cap").innerHTML = fig ? fig.querySelector("figcaption").innerHTML : imgEl.alt;
  lb.classList.add("open");
}}
function closeLb() {{
  document.getElementById("lightbox").classList.remove("open");
}}
document.addEventListener("keydown", e => {{ if (e.key === "Escape") closeLb(); }});

renderHeatmap();
renderBom();
</script>
</body>
</html>
"""
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"Generated {OUT_HTML} ({os.path.getsize(OUT_HTML):,} bytes)")


if __name__ == "__main__":
    build_html()
