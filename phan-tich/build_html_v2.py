"""
Build the self-contained interactive Vietnamese engineering report:
  phan-tich/ban-do-lien-ket-v2.html

Reads from:
  - phan-tich/verification_report.json
  - Primary evidence images extracted from read-only Excel & MP4 files.
"""

from __future__ import annotations

import base64
import html
import io
import json
import os
import zipfile
from typing import Any

import cv2
from PIL import Image

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT_DIR = os.path.abspath(os.path.dirname(__file__))

SRC_EXCEL = os.path.join(ROOT_DIR, "Dữ liệu mô phỏng 4 line 1 (1).xlsx")
SRC_FLEXSIM = os.path.join(ROOT_DIR, "Ảnh FlexSim.xlsx")
SRC_VIDEO = os.path.join(ROOT_DIR, "Mô phỏng 4 công đoạn line AMS-20261203_093537-Meeting Recording.mp4")

IN_JSON = os.path.join(OUT_DIR, "verification_report.json")
OUT_HTML = os.path.join(OUT_DIR, "ban-do-lien-ket-v2.html")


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
        imgs["kyocera_table"] = img_bytes_to_data_uri(z1.read("xl/media/image5.png"), max_w=1120, quality=78)
        imgs["amm_robot"] = img_bytes_to_data_uri(z1.read("xl/media/image6.png"), max_w=420, quality=82, bg=(248, 250, 252))
        imgs["uline_single"] = img_bytes_to_data_uri(z1.read("xl/media/image9.png"), max_w=1080, quality=80)
        imgs["han_c_rack"] = img_bytes_to_data_uri(z1.read("xl/media/image15.png"), max_w=1120, quality=78)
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
    """Clean schematic of Total layout.2: 2 ACR blocks, AMM HAN_C, AGV staging A, 1 shared shutter door, 2x2 U-lines."""
    return """<svg viewBox="0 0 980 420" class="svg-diagram" role="img" aria-label="Sơ đồ luồng giao thông thực tế trên Total layout.2">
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
    <pattern id="grid20" width="20" height="20" patternUnits="userSpaceOnUse">
      <path d="M 20 0 L 0 0 0 20" fill="none" stroke="#e2e8f0" stroke-width="0.6"/>
    </pattern>
  </defs>
  <rect x="0" y="0" width="980" height="420" rx="10" fill="#f8fafc" stroke="#cbd5e1"/>
  <rect x="12" y="34" width="448" height="330" fill="url(#grid20)" stroke="#cbd5e1" stroke-dasharray="4 3"/>
  <rect x="468" y="34" width="500" height="330" fill="url(#grid20)" stroke="#cbd5e1" stroke-dasharray="4 3"/>

  <!-- Zone headers -->
  <text x="24" y="23" font-size="11.5" font-weight="700" fill="#334155">KHU KHO AMS (Cột C16 – C104 · ~88 m)</text>
  <text x="480" y="23" font-size="11.5" font-weight="700" fill="#334155">XƯỞNG LẮP RÁP 4 LINE AMS — LƯỚI 2×2 (Cột C105 – C185)</text>

  <!-- Dividing wall + shutter doors -->
  <line x1="464" y1="34" x2="464" y2="364" stroke="#0f172a" stroke-width="4"/>
  <!-- Active single shared shutter door -->
  <rect x="456" y="138" width="16" height="48" rx="2" fill="#dc2626" stroke="#7f1d1d" stroke-width="1.5"/>
  <rect x="408" y="116" width="112" height="16" rx="3" fill="#ffffff" fill-opacity="0.92" stroke="#fecaca"/>
  <text x="464" y="127" font-size="9" font-weight="700" fill="#b91c1c" text-anchor="middle">1 CỬA NỐI DUY NHẤT</text>
  <rect x="424" y="191" width="80" height="24" rx="3" fill="#ffffff" fill-opacity="0.92" stroke="#fecaca"/>
  <text x="464" y="201" font-size="8" font-weight="600" fill="#991b1b" text-anchor="middle">CTU+AMM+AGV</text>
  <text x="464" y="211" font-size="8" fill="#991b1b" text-anchor="middle">đi chung 2 chiều</text>
  <!-- Unused second shutter door -->
  <rect x="458" y="302" width="12" height="28" rx="2" fill="#fca5a5" stroke="#b91c1c" stroke-dasharray="2 2"/>
  <text x="448" y="320" font-size="8.5" fill="#64748b" text-anchor="end">シャッタードア (chưa dùng)</text>

  <!-- EV yellow safety aisle -->
  <rect x="275" y="36" width="24" height="326" fill="#fef08a" opacity="0.7"/>
  <text x="287" y="55" font-size="9" font-weight="700" fill="#854d0e" text-anchor="middle">EV</text>

  <!-- ACR Block 3 (upper) & Block 2 (lower) -->
  <rect x="26" y="56" width="108" height="104" rx="5" fill="#dbeafe" stroke="#1d4ed8" stroke-width="1.5"/>
  <g fill="#64748b" opacity="0.55">
    <rect x="34" y="66" width="11" height="84"/><rect x="51" y="66" width="11" height="84"/>
    <rect x="68" y="66" width="11" height="84"/><rect x="85" y="66" width="11" height="84"/>
    <rect x="102" y="66" width="11" height="84"/><rect x="118" y="66" width="9" height="84"/>
  </g>
  <text x="80" y="112" font-size="11" font-weight="700" fill="#1e3a8a" text-anchor="middle">ACR Block 3</text>

  <rect x="26" y="176" width="108" height="104" rx="5" fill="#dbeafe" stroke="#1d4ed8" stroke-width="1.5"/>
  <g fill="#64748b" opacity="0.55">
    <rect x="34" y="186" width="11" height="84"/><rect x="51" y="186" width="11" height="84"/>
    <rect x="68" y="186" width="11" height="84"/><rect x="85" y="186" width="11" height="84"/>
    <rect x="102" y="186" width="11" height="84"/><rect x="118" y="186" width="9" height="84"/>
  </g>
  <text x="80" y="232" font-size="11" font-weight="700" fill="#1e3a8a" text-anchor="middle">ACR Block 2</text>

  <!-- Vertical Conveyor + ports -->
  <rect x="142" y="60" width="14" height="222" fill="#e2e8f0" stroke="#475569" stroke-width="1.2"/>
  <text x="149" y="297" font-size="8" font-weight="600" fill="#334155" text-anchor="middle">Băng tải</text>
  <text x="149" y="306" font-size="7.5" fill="#64748b" text-anchor="middle">97+97 s</text>

  <!-- CTU Badge -->
  <rect x="174" y="96" width="56" height="24" rx="4" fill="#1d4ed8"/>
  <text x="202" y="112" font-size="10.5" font-weight="700" fill="#fff" text-anchor="middle">CTU</text>
  <circle cx="174" cy="212" r="9" fill="#0284c7" stroke="#0f172a"/><text x="174" y="215" font-size="8.5" font-weight="700" fill="#fff" text-anchor="middle">C</text>

  <!-- AMM 4 Cellcon Rack + HAN_C棚 -->
  <rect x="132" y="314" width="96" height="40" rx="5" fill="#d1fae5" stroke="#047857" stroke-width="1.5"/>
  <text x="180" y="331" font-size="9.5" font-weight="700" fill="#065f46" text-anchor="middle">4 Cellcon Rack</text>
  <text x="180" y="344" font-size="8" fill="#047857" text-anchor="middle">HAN_C棚 7m + robot</text>
  <rect x="208" y="256" width="56" height="24" rx="4" fill="#059669"/>
  <text x="236" y="272" font-size="10.5" font-weight="700" fill="#fff" text-anchor="middle">AMM</text>
  <circle cx="204" cy="296" r="8" fill="#16a34a" stroke="#0f172a"/><text x="204" y="299" font-size="8" font-weight="700" fill="#fff" text-anchor="middle">A</text>

  <!-- AGV staging A (closer to door ~40m!) -->
  <rect x="336" y="64" width="84" height="36" rx="5" fill="#fef3c7" stroke="#d97706" stroke-width="1.5"/>
  <text x="378" y="80" font-size="10.5" font-weight="700" fill="#92400e" text-anchor="middle">AGV (bãi A)</text>
  <text x="378" y="93" font-size="7.8" fill="#b45309" text-anchor="middle">~40m gần cửa hơn</text>
  <circle cx="348" cy="112" r="8" fill="#facc15" stroke="#0f172a"/><text x="348" y="115" font-size="8" font-weight="700" fill="#0f172a" text-anchor="middle">A</text>

  <!-- Empty box return buffer (nodes 30-35) -->
  <rect x="364" y="196" width="22" height="30" rx="2" fill="#22c55e" stroke="#14532d"/>
  <text x="398" y="248" font-size="8" fill="#475569" text-anchor="middle">Trạm trả vỏ rỗng (30–35)</text>

  <!-- OUTBOUND TRUNK (Green one-way) -->
  <path d="M 156 150 L 505 150" fill="none" stroke="#16a34a" stroke-width="2.6" marker-end="url(#arr-g)"/>
  <!-- AMM merge up -->
  <path d="M 180 314 L 180 264 L 194 248 L 194 150" fill="none" stroke="#059669" stroke-width="2" marker-end="url(#arr-g)"/>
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
  <text x="634" y="115" font-size="8" font-weight="600" fill="#166534" text-anchor="middle">dưới: S1→10 · trên: S20←11</text>
  <text x="634" y="141" font-size="8.5" fill="#334155" text-anchor="middle">127 mã · 20 người · 196,8 th/ngày</text>

  <rect x="744" y="68" width="176" height="86" rx="6" fill="#fff7ed" stroke="#c2410c" stroke-width="1.8"/>
  <rect x="748" y="102" width="168" height="20" fill="#dcfce7" stroke="#86efac" stroke-dasharray="3 2"/>
  <text x="832" y="88" font-size="11.5" font-weight="700" fill="#9a3412" text-anchor="middle">CONVEYING ASSY</text>
  <text x="832" y="115" font-size="8" font-weight="600" fill="#166534" text-anchor="middle">dưới: S1→10 · trên: S20←11</text>
  <text x="832" y="141" font-size="8.5" fill="#334155" text-anchor="middle">139 mã · 20 người · 353,2 th/ngày</text>

  <!-- Lower pair: DLP -> IMAGE -->
  <rect x="548" y="184" width="172" height="86" rx="6" fill="#fef2f2" stroke="#be123c" stroke-width="1.8"/>
  <rect x="552" y="218" width="164" height="20" fill="#dcfce7" stroke="#86efac" stroke-dasharray="3 2"/>
  <text x="634" y="204" font-size="11.5" font-weight="700" fill="#9f1239" text-anchor="middle">DLP (19,5 × 5,2 m)</text>
  <text x="634" y="231" font-size="8" font-weight="600" fill="#166534" text-anchor="middle">dưới: S1→10 · trên: S20←11</text>
  <text x="634" y="257" font-size="8.5" fill="#334155" text-anchor="middle">125 mã · 20 người · 418,4 th/ngày</text>

  <rect x="744" y="184" width="176" height="86" rx="6" fill="#ecfdf5" stroke="#047857" stroke-width="1.8"/>
  <rect x="748" y="218" width="168" height="20" fill="#dcfce7" stroke="#86efac" stroke-dasharray="3 2"/>
  <text x="832" y="204" font-size="11.5" font-weight="700" fill="#065f46" text-anchor="middle">IMAGE (19,5 × 5,2 m)</text>
  <text x="832" y="231" font-size="8" font-weight="600" fill="#166534" text-anchor="middle">dưới: S1→10 · trên: S20←11</text>
  <text x="832" y="257" font-size="8.5" fill="#334155" text-anchor="middle">97 mã · 20 người · 126,7 th/ngày</text>

  <!-- Corridor connectors arrows between pairs -->
  <line x1="721" y1="112" x2="742" y2="112" stroke="#16a34a" stroke-width="2.6" marker-end="url(#arr-g)"/>
  <line x1="721" y1="228" x2="742" y2="228" stroke="#16a34a" stroke-width="2.6" marker-end="url(#arr-g)"/>

  <!-- SINGLE SHARED RETURN TRACK (Red) -->
  <path d="M 944 112 L 944 294 L 535 294 L 502 172 L 434 172 L 434 228 L 388 228" fill="none" stroke="#dc2626" stroke-width="2.4" marker-end="url(#arr-r)"/>
  <path d="M 944 228 L 944 294" fill="none" stroke="#dc2626" stroke-width="2.4"/>
  <!-- Return branch inside warehouse -->
  <path d="M 386 196 L 386 174 L 316 174 L 316 212 L 185 212" fill="none" stroke="#dc2626" stroke-width="2.2" marker-end="url(#arr-r)"/>
  <path d="M 386 174 L 348 122" fill="none" stroke="#dc2626" stroke-width="1.8" stroke-dasharray="4 2" marker-end="url(#arr-r)"/>
  <path d="M 204 212 L 204 287" fill="none" stroke="#dc2626" stroke-width="1.8" stroke-dasharray="4 2" marker-end="url(#arr-r)"/>
  <text x="740" y="311" font-size="9.5" font-weight="700" fill="#b91c1c" text-anchor="middle">⟵ 1 TUYẾN ĐƯỜNG VỀ DUY NHẤT (tất cả CTU + AMM + AGV dồn chung) ⟵</text>

  <!-- PrintArea warning note inside -->
  <rect x="490" y="330" width="464" height="24" rx="4" fill="#fef3c7" stroke="#f59e0b"/>
  <text x="722" y="346" font-size="9" fill="#92400e" text-anchor="middle">Lưu ý: File gốc đặt PrintArea = $CH$42:$HE$68 nên cắt bỏ toàn bộ khu vực kho &amp; 4 line (R88–R171) khi in!</text>

  <!-- Legend bar -->
  <g transform="translate(18, 382)" font-size="9.5" fill="#334155">
    <line x1="0" y1="10" x2="26" y2="10" stroke="#16a34a" stroke-width="2.8"/><text x="32" y="14">Tuyến cấp đi (1 chiều)</text>
    <line x1="168" y1="10" x2="194" y2="10" stroke="#dc2626" stroke-width="2.4"/><text x="200" y="14">Tuyến thu vỏ &amp; quay về</text>
    <rect x="342" y="4" width="14" height="12" fill="#dc2626" rx="2"/><text x="362" y="14">Cửa nối đơn (điểm nghẽn lưu lượng)</text>
    <text x="580" y="14" font-weight="600" fill="#0f172a">Tổng: 4 line × 20 người = 80 người · 80 cụm giá STD · 238 cụm/ca/line</text>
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
  <text x="275" y="90" font-size="8.5" fill="#1e40af" text-anchor="middle">CTU + AGV cấp thùng đầy</text>

  <!-- Lower inclined shelf (empty return) -->
  <line x1="195" y1="214" x2="355" y2="200" stroke="#dc2626" stroke-width="3.5"/>
  <rect x="242" y="176" width="54" height="28" rx="3" fill="#e2e8f0" stroke="#dc2626" stroke-dasharray="3 2"/>
  <text x="269" y="194" font-size="8.5" font-weight="700" fill="#991b1b" text-anchor="middle">空ORI</text>
  <line x1="234" y1="192" x2="152" y2="192" stroke="#dc2626" stroke-width="3" marker-end="url(#ar)"/>
  <text x="275" y="232" font-size="8.5" fill="#991b1b" text-anchor="middle">CTU thu vỏ Oricon rỗng tại STD</text>

  <!-- Right unit: 3-tier Workbench -->
  <text x="550" y="25" font-size="11" font-weight="700" fill="#0f172a" text-anchor="middle">BÀN THAO TÁC 3 TẦNG (作業台 — Slide Kyocera #10)</text>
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
  <text x="678" y="103" font-size="8" fill="#475569">AMM cấp Cellcon</text>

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
  <text x="678" y="185" font-size="9" font-weight="700" fill="#991b1b">1階 (thu vỏ)</text>
  <text x="678" y="196" font-size="8" fill="#475569">AMM thu vỏ Cellcon</text>

  <!-- Under-table (AGV large non-Oricon supply + empty return) -->
  <line x1="425" y1="258" x2="670" y2="258" stroke="#b45309" stroke-width="3"/>
  <rect x="444" y="218" width="84" height="38" rx="3" fill="#f59e0b" stroke="#92400e"/>
  <text x="486" y="241" font-size="8.5" font-weight="700" fill="#fff" text-anchor="middle">非ORI lớn (cấp)</text>
  <rect x="546" y="218" width="84" height="38" rx="3" fill="#fef2f2" stroke="#dc2626" stroke-dasharray="3 2"/>
  <text x="588" y="241" font-size="8.5" font-weight="700" fill="#991b1b" text-anchor="middle">空 非ORI (trả)</text>
  <line x1="382" y1="230" x2="438" y2="230" stroke="#ca8a04" stroke-width="3" marker-end="url(#ay)"/>
  <line x1="438" y1="248" x2="382" y2="248" stroke="#dc2626" stroke-width="2.6" marker-end="url(#ar)"/>
  <text x="678" y="234" font-size="9" font-weight="700" fill="#92400e">Gầm bàn</text>
  <text x="678" y="245" font-size="8" fill="#475569">AGV cấp thùng lớn</text>
  <text x="678" y="255" font-size="8" fill="#475569">&amp; thu vỏ 非Oricon</text>

  <!-- Legend -->
  <g transform="translate(36, 282)" font-size="9" fill="#334155">
    <line x1="0" y1="8" x2="24" y2="8" stroke="#ca8a04" stroke-width="3.2" marker-end="url(#ay)"/><text x="32" y="11">部品供給位置 (Vị trí cấp linh kiện đầy)</text>
    <line x1="255" y1="8" x2="279" y2="8" stroke="#dc2626" stroke-width="3" marker-end="url(#ar)"/><text x="287" y="11">空箱回収 (Vị trí thu hồi vỏ thùng rỗng)</text>
    <text x="515" y="11" fill="#64748b">Ghi chú Detail layout: tầng 2 (trên) cấp / tầng 1 (dưới) thu.</text>
  </g>
</svg>"""


def svg_distance_profiles(std_80: list[dict[str, Any]]) -> str:
    """2x2 mini-chart SVG showing CTU (P+T) and AMM (Q+U) round-trip loop distance (m) across STD1..20."""
    units = ["FUSER", "CONVEYING ASSY", "DLP", "IMAGE"]
    colors = {"FUSER": "#1d4ed8", "CONVEYING ASSY": "#c2410c", "DLP": "#be123c", "IMAGE": "#047857"}
    cw, ch = 440, 175
    pad_l, pad_r, pad_t, pad_b = 44, 18, 28, 28
    ymin, ymax = 270.0, 385.0

    parts = ['<svg viewBox="0 0 900 388" class="svg-diagram" role="img" aria-label="Biểu đồ vòng chạy CTU (P+T) và AMM (Q+U) theo STD1-STD20">']
    parts.append('<rect x="0" y="0" width="900" height="388" rx="10" fill="#ffffff" stroke="#dbe2ea"/>')

    def _render_panel(ui: int, unit: str) -> None:
        ox = (ui % 2) * 448 + 8
        oy = (ui // 2) * 180 + 6
        sub = sorted([r for r in std_80 if r["unit"] == unit], key=lambda x: x["k_num"])
        pw = cw - pad_l - pad_r
        ph = ch - pad_t - pad_b

        def gx(k: int) -> float:
            return ox + pad_l + (k - 1) / 19.0 * pw

        def gy(v: float) -> float:
            return oy + pad_t + (ymax - v) / (ymax - ymin) * ph

        parts.append(f'<rect x="{ox}" y="{oy}" width="{cw}" height="{ch}" rx="6" fill="#f8fafc" stroke="#e2e8f0"/>')
        parts.append(f'<text x="{ox+pad_l}" y="{oy+18}" font-size="11" font-weight="700" fill="{colors[unit]}">{unit}</text>')
        parts.append(f'<text x="{ox+cw-pad_r}" y="{oy+18}" font-size="8.5" fill="#64748b" text-anchor="end">● đo thực tế · ○ nội suy</text>')

        # Gridlines
        for yv in (280, 310, 340, 370):
            yy = gy(yv)
            parts.append(f'<line x1="{ox+pad_l}" y1="{yy:.1f}" x2="{ox+cw-pad_r}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="0.9"/>')
            parts.append(f'<text x="{ox+pad_l-5}" y="{yy+3:.1f}" font-size="8" fill="#64748b" text-anchor="end">{yv}m</text>')
        # Branch divider at STD10.5
        bx = gx(10) + (gx(11) - gx(10)) / 2
        parts.append(f'<line x1="{bx:.1f}" y1="{oy+pad_t}" x2="{bx:.1f}" y2="{oy+ch-pad_b}" stroke="#cbd5e1" stroke-dasharray="3 2"/>')

        # Polylines for PT_m (blue/unit) and QU_m (emerald)
        pt_pts = " ".join(f"{gx(r['k_num']):.1f},{gy(r['PT_m']):.1f}" for r in sub)
        qu_pts = " ".join(f"{gx(r['k_num']):.1f},{gy(r['QU_m']):.1f}" for r in sub)
        parts.append(f'<polyline points="{qu_pts}" fill="none" stroke="#059669" stroke-width="1.8" stroke-dasharray="4 2"/>')
        parts.append(f'<polyline points="{pt_pts}" fill="none" stroke="{colors[unit]}" stroke-width="2.1"/>')

        for r in sub:
            xx = gx(r["k_num"])
            is_m = r["dist_source"] != "INTERPOLATED_U_LINE"
            is_c = r["dist_source"] == "CONFLICT_RESOLVED"
            fill_pt = "#7c3aed" if is_c else (colors[unit] if is_m else "#ffffff")
            fill_qu = "#7c3aed" if is_c else ("#059669" if is_m else "#ffffff")
            parts.append(f'<circle cx="{xx:.1f}" cy="{gy(r["QU_m"]):.1f}" r="2.8" fill="{fill_qu}" stroke="#059669" stroke-width="1.2"/>')
            parts.append(f'<circle cx="{xx:.1f}" cy="{gy(r["PT_m"]):.1f}" r="3.1" fill="{fill_pt}" stroke="{colors[unit]}" stroke-width="1.2"/>')
            if r["k_num"] in (1, 5, 10, 11, 15, 20):
                parts.append(f'<text x="{xx:.1f}" y="{oy+ch-11}" font-size="8" fill="#475569" text-anchor="middle">S{r["k_num"]}</text>')

        # Callout anomalies
        if unit == "FUSER":
            parts.append(f'<text x="{gx(16):.1f}" y="{gy(376):.1f}" font-size="7.5" font-weight="600" fill="#b45309" text-anchor="middle">⚠ Q tăng nhầm dấu → 375m</text>')
        elif unit == "CONVEYING ASSY":
            parts.append(f'<text x="{gx(10.5):.1f}" y="{gy(313)-6:.1f}" font-size="7.5" fill="#9a3412" text-anchor="middle">CTU = 313m (751,2s) hằng</text>')
            parts.append(f'<text x="{gx(10.5):.1f}" y="{gy(348)-6:.1f}" font-size="7.5" fill="#065f46" text-anchor="middle">AMM = 348m hằng</text>')
        elif unit == "DLP":
            parts.append(f'<text x="{gx(18):.1f}" y="{gy(280)-11:.1f}" font-size="7.4" font-weight="600" fill="#9f1239" text-anchor="middle">min 280,5m (673,2s)</text>')
        elif unit == "IMAGE":
            parts.append(f'<text x="{gx(14.5):.1f}" y="{gy(320)+14:.1f}" font-size="7.4" font-weight="600" fill="#065f46" text-anchor="middle">S14: 334m (801,6s)</text>')
            parts.append(f'<text x="{gx(16.6):.1f}" y="{gy(368):.1f}" font-size="7.1" font-weight="600" fill="#b45309" text-anchor="middle">⚠ S15–20 ngoại suy → 358m (0 CTU)</text>')

    for ui, unit in enumerate(units):
        _render_panel(ui, unit)

    # Global legend
    parts.append('<g transform="translate(18, 376)" font-size="8.5" fill="#334155">')
    parts.append('<text x="0" y="0"><tspan font-weight="700">Chú giải:</tspan> Đường liền = Vòng CTU (P+T, m) · Đường đứt xanh lá = Vòng AMM (Q+U, m) · Chấm tím = 3 trạm đã xử lý xung đột (DLP STD10/16, FUSER STD11) · Chấm rỗng = 25 trạm nội suy theo nhánh U.</text>')
    parts.append('</g></svg>')
    return "\n".join(parts)


def svg_stockout_race() -> str:
    """Timeline race chart proving why rigid 3-box rule fails for 3V2L700140 (CTU K6) and 2-box fails for 3V2XC29011 (AGV K18)."""
    w, h = 860, 210
    xl, xr = 215, 825
    tmax = 1400.0

    def tx(s: float) -> float:
        return xl + (s / tmax) * (xr - xl)

    bars = [
        ("3V2L700140 — Sức trụ 3 thùng", 0, 1035, "#0f766e", "3 th × 3 cái × 115 s = 1.035 s (17,25 phút)"),
        ("– Nếu chờ hết thùng 1 (Kanban)", 0, 690, "#0284c7", "Còn 2 th = 690 s (thiếu 254 s ngay khi 0Q!)"),
        ("CTU Lead Time (0 s xếp hàng)", 0, 944, "#1d4ed8", "340+97+97+13+384+13 = 944 s (2,74 thùng)"),
        ("CTU Lead Time (+1 thùng ACR)", 0, 1284, "#dc2626", "944 + 340 = 1.284 s (3,72 th > 3 th → DỪNG LINE!)"),
        ("3V2XC29011 (AGV) — 2 thùng", 0, 690, "#d97706", "2 th × 3 cái = 690 s (cạn khi AGV đợi gom 300s!)"),
        ("AGV Lead Time (gom 300s + đi)", 0, 680, "#b45309", "300 + ~360 + 20 = 680 s (1,97 th; +1 vòng = 2,84 th)"),
    ]
    out = [f'<svg viewBox="0 0 {w} {h}" class="svg-diagram" role="img" aria-label="So sánh thời gian trụ tồn kho và thời gian cấp phát">']
    out.append(f'<rect x="0" y="0" width="{w}" height="{h}" rx="10" fill="#ffffff" stroke="#dbe2ea"/>')
    # X ticks
    for sec in range(0, 1401, 200):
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
        ("#1e3a8a", "Blocked Before Home Point (tắc đường chờ về gốc)"),
        ("#eab308", "Loaded Travel (chạy có tải)"),
        ("#f97316", "Empty Travel (chạy không tải)"),
        ("#8b5cf6", "Khác (Load/Unload/Wait/Charge)"),
        ("#cbd5e1", "Idle At Home Point (rảnh)"),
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


def svg_des_comparison(des: dict[str, Any]) -> str:
    """Two-panel SVG derived dynamically from DES outputs: Left = CTU fleet size by batching; Right = Single doorway passages/h."""
    dw = des["doorway"][:3]
    ctu_res = des["ctu_results"]

    def min_ctu(bs: int, cong: float) -> int | None:
        cands = [
            r["n_ctu"] for r in ctu_res
            if not r["rigid_3box"] and r["batch_size"] == bs and abs(r["congestion_mult"] - cong) < 1e-6
            and r.get("block_split") is None and r.get("acr_empty_return_s", 0.0) == 0.0
            and r["seeds_with_stop"] == 0 and r["ctu_util_pct"] <= 85.0 and r["acr_util_pct"] <= 85.0
        ]
        return min(cands) if cands else None

    c1 = min_ctu(1, 1.0) or 19
    c2 = min_ctu(2, 1.0) or 11
    c4 = min_ctu(4, 1.0) or 6
    c4c = min_ctu(4, 1.25) or 8
    c6 = min_ctu(6, 1.0) or 5
    c6c = min_ctu(6, 1.25) or 6

    w, h = 880, 235
    out = [f'<svg viewBox="0 0 {w} {h}" class="svg-diagram" role="img" aria-label="So sánh số xe CTU theo mức gom và lưu lượng qua 1 cửa nối">']
    out.append(f'<rect x="0" y="0" width="{w}" height="{h}" rx="10" fill="#ffffff" stroke="#dbe2ea"/>')

    # Left panel: Min CTU needed for 0 Line Stop & <=85% util (computed directly from DES scenarios)
    out.append('<text x="26" y="26" font-size="11" font-weight="700" fill="#0f172a">A. Số xe CTU đạt 0 dừng line &amp; ≤ 85% bận</text>')
    out.append('<text x="26" y="40" font-size="8.5" fill="#64748b">(516,27 thùng/ngày · 8–9 ACR · 4 line độc lập)</text>')
    ctu_bars = [
        ("1 th/ch", c1, None, "#dc2626"),
        ("Gom 2", c2, None, "#d97706"),
        ("Gom 4", c4, c4c, "#2563eb"),
        ("Gom 6", c6, c6c, "#059669"),
    ]
    bx0, by_base, max_h = 52, 188, 120
    ymax_ctu = max(24.0, float(c1) * 1.25)
    for i, (lbl, v_free, v_cong, col) in enumerate(ctu_bars):
        xx = bx0 + i * 94
        hf = v_free / ymax_ctu * max_h
        out.append(f'<rect x="{xx}" y="{by_base-hf:.1f}" width="32" height="{hf:.1f}" rx="3" fill="{col}"/>')
        out.append(f'<text x="{xx+16}" y="{by_base-hf-5:.1f}" font-size="9.5" font-weight="700" fill="{col}" text-anchor="middle">{v_free}</text>')
        if v_cong is not None:
            hc = v_cong / ymax_ctu * max_h
            out.append(f'<rect x="{xx+36}" y="{by_base-hc:.1f}" width="26" height="{hc:.1f}" rx="3" fill="{col}" opacity="0.4" stroke="{col}" stroke-dasharray="2 2"/>')
            out.append(f'<text x="{xx+49}" y="{by_base-hc-5:.1f}" font-size="8.5" font-weight="600" fill="{col}" text-anchor="middle">{v_cong}*</text>')
        out.append(f'<text x="{xx+24}" y="{by_base+15}" font-size="9" font-weight="600" fill="#1e293b" text-anchor="middle">{lbl}</text>')
    out.append(f'<line x1="34" y1="{by_base}" x2="412" y2="{by_base}" stroke="#94a3b8"/>')
    out.append(f'<text x="26" y="222" font-size="7.8" fill="#64748b">*Cột mờ bên phải: khi cộng +25% trễ tắc nghẽn đường đơn 1 chiều ({c4}→{c4c} xe ở gom 4; {c6}→{c6c} xe ở gom 6).</text>')

    # Divider
    out.append('<line x1="442" y1="18" x2="442" y2="218" stroke="#e2e8f0" stroke-width="1.5"/>')

    # Right panel: Doorway passages/h
    out.append('<text x="468" y="26" font-size="11" font-weight="700" fill="#0f172a">B. Lượt xe qua 1 cửa nối duy nhất / giờ</text>')
    out.append('<text x="468" y="40" font-size="8.5" fill="#64748b">(Cả 3 đội CTU + AGV + AMM · đi + về = 2 lượt/chuyến)</text>')
    dcols = ["#dc2626", "#2563eb", "#059669"]
    dlbls = ["Chạy lẻ (1 th/ch)", "Gom vừa (4 / 3 / 4)", "Gom tối ưu (6 / 3 / 6)"]
    dmax = max(310.0, dw[0]["door_passages_h"] * 1.08)
    for i, d in enumerate(dw):
        yy = 66 + i * 44
        pw = d["door_passages_h"] / dmax * 280.0
        out.append(f'<text x="468" y="{yy-4}" font-size="9.2" font-weight="600" fill="#1e293b">{dlbls[i]}</text>')
        out.append(f'<rect x="468" y="{yy}" width="{pw:.1f}" height="22" rx="4" fill="{dcols[i]}"/>')
        txt = f"{fmt_vi(d['door_passages_h'],1)} lượt/h ({fmt_vi(d['avg_headway_s'],1)} s/lượt)"
        if d["reduction_pct"] > 0:
            txt += f"  [−{fmt_vi(d['reduction_pct'],1)}%]"
        if pw > 195:
            out.append(f'<text x="476" y="{yy+14.5}" font-size="8.5" font-weight="700" fill="#fff">{txt}</text>')
        else:
            out.append(f'<text x="{468+pw+8:.1f}" y="{yy+14.5}" font-size="8.5" font-weight="700" fill="{dcols[i]}">{txt}</text>')
    out.append(
        f'<text x="468" y="222" font-size="7.8" fill="#64748b">'
        f'Giãn cách {fmt_vi(dw[0]["avg_headway_s"],1)} s/lượt ở cửa đơn gây dồn ứ tức thời; '
        f'gom chuyến mở rộng lên {fmt_vi(dw[-1]["avg_headway_s"],1)} s/lượt.</text>'
    )
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Main HTML Builder
# ---------------------------------------------------------------------------
def build_html() -> None:
    with open(IN_JSON, encoding="utf-8") as f:
        data = json.load(f)

    audit = data["audit"]
    des = data["des"]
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
        src_b = '<span class="pill pill-sky">Nội suy</span>' if rec["dist_source"] == "INTERPOLATED_U_LINE" else '<span class="pill pill-gray">Đo CTU</span>'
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

    # CTU raw distance by line table
    dist_tbl_html = []
    for unit in ["DLP", "CONVEYING ASSY", "IMAGE", "FUSER"]:
        d = audit["ctu_dist_by_unit"][unit]
        pt_s_str = f"{fmt_vi(d['pt_s_min'],1)} s" if d["pt_s_min"] == d["pt_s_max"] else f"{fmt_vi(d['pt_s_min'],1)} – {fmt_vi(d['pt_s_max'],1)} s"
        pt_m_str = f"{fmt_vi(d['pt_m_min'],1)} m" if d["pt_m_min"] == d["pt_m_max"] else f"{fmt_vi(d['pt_m_min'],1)} – {fmt_vi(d['pt_m_max'],1)} m"
        qu_m_str = f"{fmt_vi(d['qu_m_min'],1)} m" if d["qu_m_min"] == d["qu_m_max"] else f"{fmt_vi(d['qu_m_min'],1)} – {fmt_vi(d['qu_m_max'],1)} m"
        t_type = f"Hằng số ({d['t_literal_count']}/{d['count']})" if d["t_literal_count"] else f"Công thức ({d['count']}/{d['count']})"
        dist_tbl_html.append(
            f"<tr>"
            f"<td><b>{unit}</b></td><td class='num'>{d['count']}</td>"
            f"<td class='num'><span class='pill pill-ok'>{d['count']}/{d['count']} (0 trống)</span></td>"
            f"<td class='num'>{fmt_vi(d['p_m_min'],1)}–{fmt_vi(d['p_m_max'],1)} m</td>"
            f"<td class='num'>{fmt_vi(d['t_m_min'],1)}–{fmt_vi(d['t_m_max'],1)} m</td>"
            f"<td class='num'><b>{pt_s_str}</b><br><span class='muted'>({pt_m_str})</span></td>"
            f"<td>{t_type}</td>"
            f"<td class='num c-amm'><b>{qu_m_str}</b></td>"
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

    # Top 12 individual high-burn risk SKUs
    top_risk = sorted(audit["rows"], key=lambda x: -x["boxes_day"])[:12]
    risk_rows_html = []
    for r in top_risk:
        badge_cls = {"CRITICAL": "pill-err", "HIGH": "pill-warn", "WATCH": "pill-amber", "SAFE": "pill-ok"}[r["risk_tier"]]
        m_cls = {"CTU": "pill-blue", "AGV": "pill-amber", "AMM": "pill-ok"}[r["mode"]]
        vl_tag = ' <span class="pill pill-err" title="Phụ thuộc VLOOKUP ngoài">VL!</span>' if r["is_vlookup"] else ""
        risk_rows_html.append(
            f"<tr>"
            f"<td><code>{r['part_no']}</code>{vl_tag}<br><span class='muted'>{html.escape(r['part_name'][:26])}</span></td>"
            f"<td>{r['unit']}<br><span class='muted'>{r['k_code']} / {r['clean_std']}</span></td>"
            f"<td><span class='pill {m_cls}'>{r['mode']}</span></td>"
            f"<td class='num'>{int(r['usage'])} / {r['qty_box']:g}</td>"
            f"<td class='num'><b>{fmt_vi(r['boxes_day'],2)}</b></td>"
            f"<td class='num'>{fmt_vi(r['sec_per_box']/60.0,2)} phút</td>"
            f"<td class='num'>{fmt_vi(r['lead0_s'],0)} s</td>"
            f"<td class='num'>{fmt_vi(r['need_0q_boxes'],2)} th</td>"
            f"<td class='num'><b>{fmt_vi(r['need_stress_boxes'],2)} th</b></td>"
            f"<td class='num'><b>{r['rec_max_boxes']} th</b></td>"
            f"<td><span class='pill {badge_cls}'>{r['risk_tier']}</span></td>"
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
        flex23_html.append(
            f"<tr><td><code>{fp['part_no']}</code></td>"
            f"<td>{fp['flex_k']}/{fp['flex_std']}</td>"
            f"<td class='num'>{fp['flex_qty_box']} / {fp['flex_usage']}</td>"
            f"<td class='num'>{fp['flex_shift_start']}</td>"
            f"<td class='num'>{fmt_vi(fp['flex_boxes_day'],2)}</td>"
            f"<td>{fp['xl_mode'] or '—'}</td><td>{fp['xl_k_std'] or '—'}</td>"
            f"<td class='num'>{xl_qu}</td>"
            f"<td><span class='pill {st_cls}'>{html.escape(fp['diffs'] or fp['status'])}</span></td></tr>"
        )

    # DES tables HTML
    def status_pill(seeds_stop: int, n_seeds: int, util_ok: bool) -> str:
        if seeds_stop > 0:
            return f'<span class="pill pill-err">Dừng ({seeds_stop}/{n_seeds})</span>'
        if util_ok:
            return f'<span class="pill pill-ok">Đạt (0/{n_seeds})</span>'
        return f'<span class="pill pill-warn">Quá tải (0/{n_seeds})</span>'

    des_ctu_html = []
    for r in des["ctu_results"]:
        hi = " class='row-rec'" if (r["seeds_with_stop"] == 0 and r["n_acr"] == 9 and r["batch_size"] in (4, 6) and r["congestion_mult"] == 1.0 and r["n_ctu"] in (5, 7) and r.get("block_split") is None and r.get("acr_empty_return_s", 0.0) == 0.0) else ""
        max_acr_u = r.get("acr_max_block_util_pct", r["acr_util_pct"])
        uok = max_acr_u <= 85 and r["ctu_util_pct"] <= 85
        acr_str = f"{fmt_vi(r['acr_util_pct'],1)}%"
        if r.get("block_split") is not None:
            acr_str += f" <span class='muted'>(max {fmt_vi(max_acr_u,1)}%)</span>"
        des_ctu_html.append(
            f"<tr{hi}><td>{html.escape(r['label'])}</td>"
            f"<td class='num'>{r['n_acr']}</td><td class='num'>{r['n_ctu']}</td>"
            f"<td class='num'>{r['batch_size']} <span class='muted'>({fmt_vi(r['avg_batch'],2)})</span></td>"
            f"<td class='num'>+{round((r['congestion_mult']-1)*100)}%</td>"
            f"<td class='num'>{acr_str}</td>"
            f"<td class='num'><b>{fmt_vi(r['ctu_util_pct'],1)}%</b></td>"
            f"<td class='num'>{fmt_vi(r['trips_per_h'],1)}</td>"
            f"<td class='num'>{fmt_vi(r['p95_lead_s'],0)} s</td>"
            f"<td class='num'>{fmt_vi(r['mean_stop_events'],1)}</td>"
            f"<td>{status_pill(r['seeds_with_stop'], r['n_seeds'], uok)}</td></tr>"
        )

    des_agv_html = []
    for r in des["agv_results"]:
        hi = " class='row-rec'" if (r["seeds_with_stop"] == 0 and r["max_batch"] == 3 and r["congestion_mult"] == 1.0 and not r.get("strict_window", False) and ((r["rt_delta_m"] == 0 and r["n_agv"] == 11) or (r["rt_delta_m"] > 0 and r["n_agv"] == 10))) else ""
        des_agv_html.append(
            f"<tr{hi}><td>{html.escape(r['label'])}</td>"
            f"<td class='num'>{r['n_agv']}</td>"
            f"<td class='num'>{r['max_batch']} <span class='muted'>({fmt_vi(r['avg_batch'],2)})</span></td>"
            f"<td class='num'>{int(-r['rt_delta_m'])} m</td>"
            f"<td class='num'>+{round((r['congestion_mult']-1)*100)}%</td>"
            f"<td class='num'><b>{fmt_vi(r['util_pct'],1)}%</b></td>"
            f"<td class='num'>{fmt_vi(r['trips_per_h'],1)}</td>"
            f"<td class='num'>{fmt_vi(r['p95_lead_s'],0)} s</td>"
            f"<td class='num'>{fmt_vi(r['mean_stop_events'],1)}</td>"
            f"<td>{status_pill(r['seeds_with_stop'], r['n_seeds'], r['util_pct'] <= 85)}</td></tr>"
        )

    # Dynamic key buffer ranges & summary highlights straight from DES output (no hand-typed drift)
    ctu_dyn_base = [r for r in des["ctu_results"] if not r["rigid_3box"] and r.get("acr_empty_return_s", 0.0) == 0.0]
    b_l70 = sorted({r["key_buffers"]["3V2L700140"] for r in ctu_dyn_base if "key_buffers" in r})
    b_nd29 = sorted({r["key_buffers"]["3V2ND29010"] for r in ctu_dyn_base if "key_buffers" in r})
    b_nd00 = sorted({r["key_buffers"]["3V2ND00080"] for r in ctu_dyn_base if "key_buffers" in r})
    agv_dyn = [r for r in des["agv_results"] if not r["rigid_2box"] and r["max_batch"] == 3]
    b_xc29 = sorted({r["key_buffers"]["3V2XC29011"] for r in agv_dyn if "key_buffers" in r})
    b_l71 = sorted({r["key_buffers"]["3V2L712010"] for r in agv_dyn if "key_buffers" in r})
    agv_r2 = des["agv_results"][0]
    agv_11_ext = next(r for r in des["agv_results"] if r["n_agv"] == 11 and r["rt_delta_m"] == 0 and not r.get("strict_window"))
    agv_11_str = next(r for r in des["agv_results"] if r["n_agv"] == 11 and r.get("strict_window"))
    agv_13_str = next(r for r in des["agv_results"] if r["n_agv"] == 13 and r.get("strict_window"))
    ctu_1_ref = next(r for r in des["ctu_results"] if r["batch_size"] == 1 and r["n_ctu"] == 22 and not r["rigid_3box"])
    ctu_8acr = next(r for r in des["ctu_results"] if r["batch_size"] == 1 and r["n_acr"] == 8 and not r["rigid_3box"])
    agv_1_ref = next(r for r in des["agv_results"] if r["max_batch"] == 1 and r["n_agv"] == 24)
    amm_1_ref = next(r for r in des["amm_results"] if r["max_batch"] == 1 and r["n_amm"] == 2)
    amm_4_ref = next(r for r in des["amm_results"] if r["max_batch"] == 4 and r["n_amm"] == 1)
    amm_6_ref = next(r for r in des["amm_results"] if r["max_batch"] == 6 and r["n_amm"] == 1 and r["congestion_mult"] == 1.0)

    des_amm_html = []
    for r in des["amm_results"]:
        hi = " class='row-rec'" if (r["max_batch"] == 6 and r["congestion_mult"] == 1.0 and r["n_amm"] == 1) else ""
        des_amm_html.append(
            f"<tr{hi}><td>{html.escape(r['label'])}</td>"
            f"<td class='num'>{r['n_amm']}</td>"
            f"<td class='num'>{r['max_batch']} <span class='muted'>({fmt_vi(r['avg_batch'],2)})</span></td>"
            f"<td class='num'>+{round((r['congestion_mult']-1)*100)}%</td>"
            f"<td class='num'><b>{fmt_vi(r['util_pct'],1)}%</b></td>"
            f"<td class='num'>{fmt_vi(r['trips_per_h'],2)}</td>"
            f"<td class='num'>{fmt_vi(r['avg_lead_min'],1)} phút</td>"
            f"<td class='num'>{fmt_vi(r['mean_stop_events'],1)}</td>"
            f"<td>{status_pill(r['seeds_with_stop'], r['n_seeds'], r['util_pct'] <= 85)}</td></tr>"
        )

    door_html = "".join(
        f"<tr><td><b>{html.escape(d['scenario'])}</b></td>"
        f"<td class='num c-ctu'>{fmt_vi(d['ctu_trips_h'],1)}</td>"
        f"<td class='num c-agv'>{fmt_vi(d['agv_trips_h'],1)}</td>"
        f"<td class='num c-amm'>{fmt_vi(d['amm_trips_h'],2)}</td>"
        f"<td class='num'><b>{fmt_vi(d['total_trips_h'],1)}</b></td>"
        f"<td class='num'><b>{fmt_vi(d['door_passages_h'],1)}</b></td>"
        f"<td class='num'>{fmt_vi(d['avg_headway_s'],1)} s</td>"
        f"<td class='num'>{'<span class=\"pill pill-ok\">−'+fmt_vi(d['reduction_pct'],1)+'%</span>' if d['reduction_pct']>0 else '<span class=\"pill pill-gray\">Gốc</span>'}</td></tr>"
        for d in des["doorway"]
    )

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
    display: flex; align-items: center; gap: 8px;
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
      <a href="#dist">Khoảng cách P/T/Q/U</a>
      <a href="#clean">Chuẩn hóa BOM</a>
      <a href="#physical">Đặc tả vật lý</a>
      <a href="#flexsim">Rủi ro &amp; FlexSim</a>
      <a href="#des">Định cỡ thiết bị</a>
      <a href="#explorer">Tra cứu 488 mã</a>
      <a href="#roadmap">Lộ trình</a>
    </nav>
    <button class="btn-print" onclick="window.print()">In / Xuất PDF</button>
  </div>
</header>

<main class="wrap">
  <!-- HERO -->
  <div class="hero">
    <div class="hero-badge">Phân tích dữ liệu &amp; định cỡ thiết bị · 4 Line AMS</div>
    <h1>Mô phỏng cấp phát 4 Line AMS — Bản đồ liên kết &amp; Định cỡ thiết bị</h1>
    <p>Tổng hợp kiến trúc mặt bằng, chuẩn hóa dữ liệu BOM (488 mã), đối chứng kết quả chạy thử <b>FlexSim 2025</b> và mô phỏng định cỡ sơ bộ 4 đội xe (<b>ACR, CTU, AGV, AMM</b>) từ 3 tài liệu gốc: <b>Excel 6 sheet</b> (công thức, giá trị và bản vẽ nhúng), <b>6 ảnh FlexSim 2025</b> và <b>video họp 1080p (27 phút)</b>.</p>
    <div class="hero-meta">
      <span>Dữ liệu chuẩn hóa: <b>cleaned_bom_4lines.xlsx</b> (6 sheet công thức động)</span>
      <span>Mô phỏng DES: 5 ca × 5 lần chạy (136.850 s, 488 mã)</span>
      <span>Video họp: mất âm thanh — đối chiếu qua hình ảnh 1080p</span>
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
      <div class="sub"><b>488 mã</b> duy nhất · Takt <b>115 s</b> · <b>238</b> cụm/ca/line (7,6 h)</div>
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
    <div class="kpi k-err">
      <div class="lbl">Chuẩn hóa BOM gốc</div>
      <div class="val" style="color:var(--err)">78 <small>dòng</small></div>
      <div class="sub">22 trùng cờ · 45 VLOOKUP · 8 SDT19 · 3 KC · 299 ánh xạ (Q,U)</div>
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
      <span class="muted" style="margin-left:auto">Viền nét đứt = 25 trạm nội suy khoảng cách · Nhấn vào ô để lọc bảng BOM</span>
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

  <!-- SECTION 2: DISTANCES P, T, Q, S, U -->
  <section class="card" id="dist">
    <div class="sec-head">
      <h2><span class="sec-num">2</span>Quãng đường CTU (<code>P, T</code>) &amp; Chuẩn hóa đơn vị (<code>Q, S, U</code>)</h2>
      <span class="sec-tag">Đối chiếu công thức &amp; giá trị thực trên 488 dòng</span>
    </div>
    <div class="callout">
      Toàn bộ <b>189/189 dòng CTU</b> trong sheet <code>Data</code> đều có công thức <code>P = khoảng_cách / 25 * 60 &gt; 0</code> (không có dòng trống). Chu kỳ chạy <code>P + T</code> thay đổi theo tọa độ từng line (<code>280,5–334,0 m</code>), riêng <code>CONVEYING ASSY</code> có <code>P + T = 751,2 s (313,0 m)</code> cố định.
    </div>

    <div class="tbl-wrap">
      <table>
        <thead>
          <tr>
            <th>Line (UNIT/SUB)</th>
            <th class="num">Số mã CTU</th>
            <th class="num">Cột P có công thức</th>
            <th class="num">CTU đi P (m)</th>
            <th class="num">CTU về T (m)</th>
            <th class="num">Chu kỳ P + T</th>
            <th>Kiểu ô cột T</th>
            <th class="num">Vòng AMM Q + U (m)</th>
          </tr>
        </thead>
        <tbody>
          {"".join(dist_tbl_html)}
          <tr class="row-tot">
            <td>TỔNG CTU</td>
            <td class="num">189</td>
            <td class="num">189/189 (100%)</td>
            <td class="num">97,0–166,0 m</td>
            <td class="num">147,0–207,0 m</td>
            <td class="num">673,2–801,6 s <span class="muted">(280,5–334,0 m)</span></td>
            <td>132 công thức · 57 hằng</td>
            <td class="num c-amm">309,3–375,0 m</td>
          </tr>
        </tbody>
      </table>
    </div>

    <h3>Giải phẫu lỗi "dán nhầm dòng &amp; trộn đơn vị" trên 488 dòng (cột L → U)</h3>
    <div class="tbl-wrap">
      <table>
        <thead>
          <tr>
            <th>Nhóm dòng</th>
            <th class="num">Số dòng</th>
            <th>L, M, N, O, R</th>
            <th>P (đi CTU, giây)</th>
            <th>Q (header: <i>"KC gốc AMM→STD"</i>)</th>
            <th>S (sạc, giây)</th>
            <th>T (về CTU, giây)</th>
            <th>U (header: <i>"KC STD→gốc AMM"</i>)</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><b>CTU</b> <span class="muted">(gồm 22 trùng IMAGE)</span></td>
            <td class="num"><b>189</b></td>
            <td>340 · 97 · 97 · 13 · 13</td>
            <td><span class="pill pill-ok">189/189 công thức (s)</span></td>
            <td><span class="pill pill-warn">122,0 – 166,0 <b>mét (m)</b></span><br><span class="muted">Đặt nhầm ở dòng CTU!</span></td>
            <td class="num"><b>20 s</b> (189/189)</td>
            <td><span class="pill pill-ok">189/189 có số (s)</span></td>
            <td><span class="pill pill-warn">173,8 – 209,0 <b>mét (m)</b></span><br><span class="muted">Tổng vòng 309,3–375,0 m</span></td>
          </tr>
          <tr>
            <td><b>AMM</b> (Cellcon)</td>
            <td class="num"><b>75</b></td>
            <td class="muted">(trống)</td>
            <td class="muted">(trống)</td>
            <td><span class="pill pill-err"><code>=135/25*60</code> = <b>324 giây!</b></span><br><span class="muted">Trộn đơn vị giây vào cột mét</span></td>
            <td class="num"><b>20 s</b> (75/75)</td>
            <td class="muted">(trống)</td>
            <td><span class="pill pill-err"><code>=T+P</code> = <b>0</b></span><br><span class="muted">Công thức Table1 cộng 2 ô trống</span></td>
          </tr>
          <tr>
            <td><b>AGV</b> (非Oricon)</td>
            <td class="num"><b>224</b></td>
            <td class="muted">(trống)</td>
            <td class="muted">(trống)</td>
            <td><span class="pill pill-err"><code>=135/25*60</code> = <b>324 giây!</b></span><br><span class="muted">Trộn đơn vị giây vào cột mét</span></td>
            <td class="num"><b>20 s</b> (224/224)</td>
            <td class="muted">(trống)</td>
            <td><span class="pill pill-err"><code>=T+P</code> = <b>0</b></span><br><span class="muted">Công thức Table1 cộng 2 ô trống</span></td>
          </tr>
        </tbody>
      </table>
    </div>

    <h3>Biểu đồ vòng chạy CTU (<code>P+T</code>) &amp; AMM (<code>Q+U</code>) sau ánh xạ 80 trạm (mét)</h3>
    {svg_distance_profiles(audit['std_80'])}

    <div class="grid-2">
      <div class="mini-box">
        <h4>3 xung đột nội bộ thực tế đã chuẩn hóa (theo bước giá liền kề)</h4>
        <ul style="margin:4px 0 0; padding-left:18px; font-size:12px">
          <li><b>DLP – STD10 (<code>Q</code>):</b> 5/6 dòng = <code>144,0 m</code> (khớp bước <code>+1,5 m/STD</code>: STD4=135→STD10=144); chỉ <b>R202</b> (<code>3V2ND01220</code>) dán nhầm <code>135,5 m</code> của STD11 → chuẩn hóa <b>144,0 m</b>.</li>
          <li><b>DLP – STD16 (<code>T</code>):</b> <b>R236</b> = <code>187,5 m (450 s)</code> khớp bước <code>−1,0 m/STD</code> (STD15=188,5 → STD16=187,5 → STD17=186,5); <b>R234</b> lặp <code>188,5 m</code> → chuẩn hóa <b>187,5 m</b>.</li>
          <li><b>FUSER – STD11 (<code>U</code>):</b> <b>R333</b> = <code>195,5 m</code> khớp bước đối xứng <code>±1,7 m</code> quanh đỉnh (STD10=197,2 → STD11=195,5 → STD12=197,2); <b>R331</b> gõ <code>=U330+0,5 = 197,7 m</code> → chuẩn hóa <b>195,5 m</b>.</li>
        </ul>
      </div>
      <div class="mini-box">
        <h4>Bất thường công thức thô cần đo lại thực địa (giữ minh bạch, không sửa ngầm)</h4>
        <ul style="margin:4px 0 0; padding-left:18px; font-size:12px">
          <li><b>FUSER nhánh trên (STD12–19 &amp; ngoại suy STD20):</b> Cột <code>Q</code> <i>vẫn tăng</i> (<code>153→166 m</code>) cùng lúc <code>U</code> tăng (<code>195,5→209 m</code>), khiến <code>Q+U</code> phình từ <code>348,5</code> lên <b>375,0 m</b> (STD20 ngoại suy <b>378,6 m</b> — nghi nhầm dấu <code>+1,5</code> thay vì <code>−1,5</code>).</li>
          <li><b>IMAGE nhánh trên (STD11–14 &amp; ngoại suy STD15–20):</b> Cả <code>P</code> (<code>149→154 m</code>) lẫn <code>T</code> (<code>172→180 m</code>) cùng tăng (ngược chiều hình học chữ U <code>S20←S11</code>), khiến ngoại suy <code>P+T</code> lên tới <b>358,2 m</b> ở STD20 (0 mã CTU ở STD15–20; AGV/AMM dùng <code>Q+U ≈ 335 m</code> ổn định).</li>
          <li><b>CONVEYING – STD19:</b> Cột <code>P = 160 m</code> giống hệt STD15 (nghi copy-paste; đúng quy luật giảm là <code>154 m</code>).</li>
          <li><b>DLP – STD12:</b> Cột <code>P = 105 m</code> tụt đột ngột giữa STD11 (<code>125,5 m</code>) và STD14 (<code>125,0 m</code>) — đã loại outlier này khi nội suy <code>DLP-STD13</code>.</li>
          <li><b>25/80 trạm thiếu dòng CTU đo:</b> Nội suy tuyến tính riêng theo nhánh <code>STD1–10</code> và <code>STD11–20</code> (đã gắn cờ <code>INTERPOLATED_U_LINE</code> &amp; <code>EXTRAP_WARN</code> trong Excel sạch).</li>
        </ul>
      </div>
    </div>
  </section>

  <!-- SECTION 3: BOM CLEANING -->
  <section class="card" id="clean">
    <div class="sec-head">
      <h2><span class="sec-num">3</span>Phương án làm sạch BOM — Khớp 100% <code>Total纏め</code></h2>
      <span class="sec-tag">Xuất ra <code>phan-tich/cleaned_bom_4lines.xlsx</code> · 0 external link · 0 <code>#REF!</code></span>
    </div>
    <div class="grid-3">
      <div class="mini-box" style="border-top:3px solid var(--ctu)">
        <h4>1) 22 mã trùng cờ <code>CTU + AGV</code> (IMAGE)</h4>
        <p style="margin:0; font-size:12px">Tất cả 22 dòng (<code>20,32 th/ngày</code>, <b>100% nguồn VN</b>) đang đánh <code>"o"</code> cả cột G &amp; I. Đối chiếu <code>Total纏め</code> dòng IMAGE: <code>40 Oricon + 16 Cellcon + 41 非Oricon = 97 mã</code>. Thực tế <code>Data</code> có 18 CTU thuần + 22 trùng = <b>40 CTU</b>, 16 AMM, 41 AGV thuần → <b>Xóa cờ <code>"o"</code> thừa ở cột I (AGV)</b>.</p>
      </div>
      <div class="mini-box" style="border-top:3px solid var(--err)">
        <h4>2) 45 dòng <code>VLOOKUP</code> ngoài (CONVEYING)</h4>
        <p style="margin:0; font-size:12px">Cột G gọi <code>[14]Tuấn.All!$C:$H</code> (file trên ổ <code>D:\\use data C\\...</code> không có trong dự án), chiếm <b>206,38 th/ngày = 39,98% tải CTU</b> (<code>18,85%</code> tổng tải) — gồm cả 2 mã nghẽn CTU lớn nhất (<code>3V2L700140</code> &amp; <code>3V2ND29010</code>)! → <b>Đóng băng cache <code>"o"</code> thành hằng số tĩnh</b>.</p>
      </div>
      <div class="mini-box" style="border-top:3px solid #d97706">
        <h4>3) 8 dòng lỗi chính tả <code>SDT19</code> (DLP)</h4>
        <p style="margin:0; font-size:12px">Các dòng <code>R253–R260</code> thuộc <code>DLP - K19</code> gõ nhầm <code>SDT19</code> làm tách rời khỏi <code>STD19</code> → <b>Chuẩn hóa về <code>STD19</code></b>. Ngoài ra xóa sạch <code>196/387</code> Defined Name lỗi <code>#REF!</code> và <code>14</code> external link cũ khỏi file sạch.</p>
      </div>
    </div>

    <div class="grid-2" style="margin-top:12px; align-items:start">
      <div>
        <h3>Bảng tổng hợp BOM sau khi chuẩn hóa</h3>
        <div class="tbl-wrap">
          <table>
            <thead>
              <tr><th>Nhóm</th><th class="num">Cờ thô</th><th class="num">Sau sạch</th><th class="num">Thùng/ngày</th><th class="num">Thùng/h (7,6h)</th><th>Xuất xứ</th></tr>
            </thead>
            <tbody>
              <tr>
                <td><span class="pill pill-blue">CTU</span></td>
                <td class="num">189</td><td class="num"><b>189</b></td>
                <td class="num"><b>{fmt_vi(ms['CTU']['boxes_day'],2)}</b></td>
                <td class="num">{fmt_vi(ms['CTU']['boxes_h_nominal_7_6'],2)}</td>
                <td>VN: 189</td>
              </tr>
              <tr>
                <td><span class="pill pill-ok">AMM</span></td>
                <td class="num">75</td><td class="num"><b>75</b></td>
                <td class="num"><b>{fmt_vi(ms['AMM']['boxes_day'],2)}</b></td>
                <td class="num">{fmt_vi(ms['AMM']['boxes_h_nominal_7_6'],2)}</td>
                <td>VN: 75</td>
              </tr>
              <tr>
                <td><span class="pill pill-amber">AGV</span></td>
                <td class="num">246 <span class="muted">(−22)</span></td><td class="num"><b>224</b></td>
                <td class="num"><b>{fmt_vi(ms['AGV']['boxes_day'],2)}</b></td>
                <td class="num">{fmt_vi(ms['AGV']['boxes_h_nominal_7_6'],2)}</td>
                <td>VN: 112 · HK: 100 · JP: 12</td>
              </tr>
              <tr class="row-tot">
                <td>TỔNG</td><td class="num">510 cờ</td><td class="num">488 mã</td>
                <td class="num">{fmt_vi(audit['total_boxes_day'],2)}</td>
                <td class="num">{fmt_vi(audit['total_boxes_day']/7.6,2)}</td>
                <td>488 mã duy nhất (0 trùng)</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="muted">Ghi chú: Nếu chia theo thời lượng ca chính xác <code>238 × 115 = 27.370 s (7,6028 h)</code>, lưu lượng là CTU <code>67,91</code> · AMM <code>4,61</code> · AGV <code>71,53</code> thùng/giờ.</p>
      </div>
      <figure class="ev-card">
        <img class="pos-top-warn" src="{imgs['vid_excel_warn']}" alt="Cảnh báo Automatic update of links has been disabled trong video họp" onclick="openLb(this)">
        <figcaption><b>Bằng chứng video họp (23:00):</b> Excel hiển thị thanh <code>SECURITY WARNING: Automatic update of links has been disabled</code>. Bấm <i>Enable Content</i> sẽ làm 45 dòng <code>VLOOKUP</code> nhảy <code>#N/A</code> ngay lập tức.</figcaption>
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
      <h2><span class="sec-num">4</span>Đặc tả vật lý &amp; luồng giao thông (<code>Detail layout</code> &amp; <code>Total layout.2</code>)</h2>
      <span class="sec-tag">Mặt bằng tổng thể &amp; cơ chế cấp/thu vỏ rỗng 3 tầng</span>
    </div>

    <h3>4.1. Luồng giao thông tổng thể trên <code>Total layout.2</code> (sau khi bỏ <code>PrintArea = $CH$42:$HE$68</code>)</h3>
    {svg_factory_layout_2x2()}
    <div class="callout">
      <b>Phát hiện bố trí quan trọng cho bài toán lưu lượng:</b>
      (1) Toàn bộ <b>3 đội xe (CTU + AMM + AGV)</b> gộp vào <b>1 trục đi chung</b> và chui qua <b>1 cửa nối duy nhất</b> (<code>シャッタードア</code> phía trên; cửa phía dưới hiện chưa được nối ray).
      (2) Trong xưởng, xe chạy <b>1 chiều</b> xuyên qua từng cặp line (<code>FUSER → CONVEYING</code> và <code>DLP → IMAGE</code>), sau đó dồn vào <b>1 tuyến đường về duy nhất</b> đi qua trạm trả vỏ rỗng (nút <code>30–35</code>).
      (3) Trên lưới kết cấu ~1 m/cột của <code>Total layout.2</code>, <b>bãi AGV (A, cột 85–87, hàng 106–108) nằm gần cửa nối hơn ~40 m mỗi chiều so với cửa xuất CTU (C, cột 43–45, hàng 119–121) và điểm gốc AMM (A, cột 51–53, hàng 130–132)</b> — tức vòng chạy AGV thực tế có thể ngắn hơn ~80 m so với <code>Q+U</code> ánh xạ từ gốc AMM (đã đưa vào phân tích độ nhạy ở mục 6).
    </div>

    <h3>4.2. Cơ chế cấp phát &amp; thu hồi vỏ thùng rỗng 3 tầng tại bàn thao tác (<code>Detail layout</code>)</h3>
    {svg_workstation_3tier()}
    <div class="tbl-wrap">
      <table>
        <thead>
          <tr><th style="width:90px">Đội xe</th><th>Loại thùng</th><th>Điểm lấy hàng trong kho</th><th>Vị trí cấp đầy tại line</th><th>Vị trí thu hồi vỏ rỗng</th></tr>
        </thead>
        <tbody>
          <tr>
            <td><span class="pill pill-blue">CTU</span></td>
            <td>Oricon / Hancon</td>
            <td>Cổng băng tải xuất từ <code>ACR Block 2 &amp; 3</code> (340 s ACR + 97 s + 97 s băng tải)</td>
            <td>Tầng trên <b>giá STD</b> (cấp 13 s/thùng)</td>
            <td>Tầng dưới <b>giá STD</b> (<code>空ORI</code>)</td>
          </tr>
          <tr>
            <td><span class="pill pill-amber">AGV</span></td>
            <td>非Oricon (thùng thường &amp; lớn)</td>
            <td>Bãi chuẩn bị AGV <code>A</code> (~40 m gần cửa hơn; gom tối đa 3 thùng / 300 s)</td>
            <td><b>Giá STD</b> hoặc <b>gầm bàn tầng 1</b> (nếu thùng quá khổ)</td>
            <td><b>Gầm bàn thao tác</b> (<code>空 非ORI</code>)</td>
          </tr>
          <tr>
            <td><span class="pill pill-ok">AMM</span></td>
            <td>Cellcon (hộp nhỏ)</td>
            <td>Kệ trượt trọng lực zig-zag <b>7 m <code>HAN_C棚</code></b> + cánh tay robot <code>CELL-入庫</code></td>
            <td>Cánh tay robot gắp từ 2 khay thùng lớn đặt lên <b>tầng trên (<code>2階/3階</code>)</b></td>
            <td>Thu vỏ <code>空CELL</code> tại <b>tầng dưới (<code>1階</code>)</b> (cắt 1 góc bàn nghiêng cho tay gắp)</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p class="muted">Trích nguyên văn hộp chú thích song ngữ trên <code>Detail layout</code>: <i>"-CTU: cấp phát Oricon/hancon vao STD và thu hồi thùng rỗng ở STD · -AGV: cấp phát thùng thường vào STD và thu hồi thùng rỗng ở gầm bàn · -AMM: cấp phát Cellcon vào mặt bàn tầng 2 của bàn thao tác và thu hồi thùng rỗng ở mặt bàn thao tác tầng 1"</i> (trên slide CAD Kyocera #10 có thêm tầng kệ máng trên cùng đánh nhãn <code>3階</code>).</p>

    <h3>4.3. Tư liệu hình ảnh gốc trích xuất (nhấn để phóng to)</h3>
    <div class="gallery">
      <figure class="ev-card">
        <img src="{imgs['kyocera_table']}" alt="Slide Kyocera #10 bàn thao tác 3 tầng" onclick="openLb(this)">
        <figcaption><b>Slide Kyocera #10 (<code>Detail layout</code>):</b> CAD &amp; ảnh thực tế bàn thao tác 3 tầng (<code>3階/2階/1階</code> + gầm bàn) kèm 3 ghi chú cải tiến bàn nghiêng &amp; cắt góc cho AMM.</figcaption>
      </figure>
      <figure class="ev-card">
        <img class="contain" src="{imgs['han_c_rack']}" alt="Kệ trượt trọng lực 7m HAN_C棚" onclick="openLb(this)">
        <figcaption><b>Kệ trượt trọng lực 7 m <code>HAN_C棚</code>:</b> Robot <code>CELL-入庫</code> phân loại khay <code>A/B</code>; AMM gắp kit hỗn hợp <code>A-B-C</code> và trả <code>空HAN-C</code> bên dưới.</figcaption>
      </figure>
      <figure class="ev-card">
        <img class="contain" src="{imgs['amm_robot']}" alt="Robot AMM 6 trục mang 2 khay thùng lớn" onclick="openLb(this)">
        <figcaption><b>Robot AMM (<code>Detail layout</code> · <code>image6.png</code>):</b> Xe tự hành tích hợp cánh tay 6 trục + kẹp gắp hộp Cellcon và 2 khay thùng lớn xếp tầng (nắp mở) để gom nhiều hộp/chuyến.</figcaption>
      </figure>
      <figure class="ev-card">
        <img class="contain" src="{imgs['uline_single']}" alt="Bố trí 1 line chữ U 19,5 x 5,2m" onclick="openLb(this)">
        <figcaption><b>1 line chữ U (<code>Total layout.2</code> · <code>image9.png</code>, 19,5×5,2 m):</b> Lối giữa 1 chiều <code>CTU+AGV+AMM</code>, dưới <code>STD1–10</code>, trên <code>STD11–19</code> (<code>K20</code> kiểm tra cuối). Được lặp 4 lần tạo lưới 2×2.</figcaption>
      </figure>
      <figure class="ev-card">
        <img src="{imgs['vid_layout_wh']}" alt="Total layout.2 khu kho AMS trong video họp 24:30" onclick="openLb(this)">
        <figcaption><b><code>Total layout.2</code> render trực tiếp trên Excel (video 24:30):</b> 2 cụm kho ACR, lối CTU/AMM/AGV nhập chung qua 1 cửa đỏ duy nhất, trạm trả vỏ <code>30–35</code>.</figcaption>
      </figure>
      <figure class="ev-card">
        <img src="{imgs['vid_layout_lines']}" alt="Total layout.2 lối sang DLP và IMAGE trong video họp 25:00" onclick="openLb(this)">
        <figcaption><b><code>Total layout.2</code> (video 25:00):</b> Luồng từ cửa đỏ đi thẳng vào cặp line <code>DLP → IMAGE</code> và đường về mũi tên đỏ quay ngược lại cửa chung.</figcaption>
      </figure>
    </div>
  </section>

  <!-- SECTION 5: STOCKOUT RISK & FLEXSIM -->
  <section class="card" id="flexsim">
    <div class="sec-head">
      <h2><span class="sec-num">5</span>Rủi ro cạn tồn Oricon/AGV &amp; Đối chứng thực nghiệm FlexSim 2025</h2>
      <span class="sec-tag">File <code>Ảnh FlexSim.xlsx</code> (6 ảnh · <code>IRIS2020 RPS FUSER.fsm</code>) &amp; video 1080p</span>
    </div>

    <h3>5.1. Tại sao "quy tắc 3 thùng" sụp đổ ở <code>3V2L700140</code> (và 2 thùng sụp đổ ở <code>3V2XC29011</code>)?</h3>
    {svg_stockout_race()}
    <div class="tbl-wrap">
      <table>
        <thead>
          <tr>
            <th>Mã &amp; Tên linh kiện</th><th>Vị trí</th><th>Xe</th><th class="num">SL / 入数</th>
            <th class="num">Th/ngày</th><th class="num">Hết 1 th</th><th class="num">Lead 0Q</th>
            <th class="num">Cần (0Q)</th><th class="num">Cần (Stress*)</th><th class="num">Tồn gợi ý</th><th>Rủi ro</th>
          </tr>
        </thead>
        <tbody>{"".join(risk_rows_html)}</tbody>
      </table>
    </div>
    <p class="muted">*<b>Stress Lead Time:</b> CTU = <code>0Q + 340 s</code> (kẹt đúng 1 thùng trước ở ACR); AGV = <code>0Q + 300 s</code> (chờ thêm 1 chu kỳ gom); AMM = <code>0Q + 1.800 s</code> (chờ gom 30 phút). Mã có nhãn <span class="pill pill-err">VL!</span> nằm trong 45 dòng VLOOKUP ngoài.</p>

    <h3>5.2. Kết quả chạy thử mô hình 3D <code>FlexSim 2025 - IRIS2020 RPS FUSER.fsm</code></h3>
    <div class="grid-3">
      <div class="mini-box" style="border-top:3px solid var(--err)">
        <h4>Phạm vi mới = 7,3%–7,6% tải CTU</h4>
        <p style="margin:0; font-size:12px">Bảng <code>Oricon Usage</code> chỉ có <b>23 mã của riêng <code>FUSER</code></b> = <b>37,73 th/ngày</b> danh nghĩa (@238 máy = <b>7,31%</b> của 516,27 th/ngày). Log chạy 5 ngày (<code>CTU Confirm Log</code>, video 19:30) ghi <b>195 chuyến = 39,0 th/ngày (7,55%)</b>. Chưa có DLP, CONVEYING, IMAGE, AGV, AMM.</p>
      </div>
      <div class="mini-box" style="border-top:3px solid #d97706">
        <h4><code>1 ACR + 1 CTU</code> dừng line sớm</h4>
        <p style="margin:0; font-size:12px">Tại <code>Trigger = 8</code>, <code>TaktTime = 115 s</code> (<code>image2.png</code>), hệ thống báo <b><code>Line has been stopped</code></b> ở <b>7.047,93 s</b> (09:42:27, <code>image4.png</code> &amp; video 06:00) và dừng tiếp ở <b>11.520,39 s</b> (10:57:00, video 07:30). Lúc 11.960 s: <code>CTU = 73,79%</code>, <code>ACR = 17,77%</code> (0% tắc nghẽn do chỉ có 1 xe).</p>
      </div>
      <div class="mini-box" style="border-top:3px solid #1e3a8a">
        <h4><code>3 ACR + 5 CTU</code>: tắc <code>~53–59%</code>!</h4>
        <p style="margin:0; font-size:12px">Cấu hình <code>Block 2 ACR = 3, CTU = 5</code> (<code>image3.png</code>, ô nhập CTU giới hạn <code>1–5</code>) chạy hết 5 ngày (<code>381.600 s</code>, 07:45 09/10 → 17:45 13/10) với tổng độ bận <b>64,5%–83,2%</b>. Nhưng <b>lát màu xanh đậm <code>Blocked Before Home Point</code> chiếm ~52,6%–59,0%</b> (ước lượng từ biểu đồ vòng tròn, ±2–3 điểm %) — xe chạy hữu ích chỉ <code>~19–20%</code> (CTU) và <code>~5–7%</code> (ACR).</p>
      </div>
    </div>

    {svg_flexsim_3x5_breakdown()}
    <div class="callout err">
      <b>Kết luận từ kết quả FlexSim:</b> Chỉ tăng thêm số xe trên <b>đường đơn 1 chiều không có làn tránh / điểm đỗ nhánh</b> sẽ làm <code>Blocked Before Home Point</code> tăng mạnh tại nút <code>VirtualExitConveyor</code> và <code>VirtualExitBlock2</code>. Với 5 CTU phục vụ 39 th/ngày đã tắc quá nửa thời gian; nếu thả 19 CTU chạy lẻ 1 thùng/chuyến cho 516 th/ngày, mạng lưới sẽ bị <b>nghẽn cứng</b>.
    </div>

    <details>
      <summary>Đối chiếu chi tiết 23 mã Oricon trong FlexSim với BOM Excel (1 mã không có trong Excel · {param_diff_cnt}/22 lệch mode/入数/SL)</summary>
      <div class="tbl-wrap" style="margin-top:8px">
        <table>
          <thead><tr><th>Mã LK</th><th>Flex K/STD</th><th class="num">Flex 入数/SL</th><th class="num">ShiftStart</th><th class="num">Flex th/ng</th><th>XL Mode</th><th>XL K/STD</th><th class="num">XL 入数/SL</th><th>Khác biệt so với BOM Excel</th></tr></thead>
          <tbody>{"".join(flex23_html)}</tbody>
        </table>
      </div>
      <p class="muted" style="margin-top:6px">Đáng chú ý: <code>3W2V825040</code> khởi đầu ca với <code>Parts Shift Start = 9</code> (chỉ hơn <code>Inventory Trigger = 8</code> đúng 1 chi tiết!). Mô hình FlexSim đang dùng bản BOM <code>FUSER</code> cũ/nháp, cần nạp lại <code>cleaned_bom_4lines.xlsx</code>.</p>
    </details>

    <h3>5.3. Hình ảnh mô hình trong <code>Ảnh FlexSim.xlsx</code> (6 ảnh · nhấn để phóng to)</h3>
    <div class="gallery">
      <figure class="ev-card">
        <img src="{imgs['flex_table']}" alt="FlexSim Oricon Usage 23 dòng (image1.png)" onclick="openLb(this)">
        <figcaption><b>1/6 · <code>Oricon Usage</code> (<code>image1.png</code>):</b> Chỉ nạp 23 mã của riêng line FUSER (<code>STD1–STD18</code>); mặt bằng còn lại bỏ trống.</figcaption>
      </figure>
      <figure class="ev-card">
        <img class="pos-top-right" src="{imgs['flex_param']}" alt="FlexSim tab Parameter TaktTime=115 Inventory Trigger=8 và line chữ U 3D (image2.png)" onclick="openLb(this)">
        <figcaption><b>2/6 · Tab <code>Parameter</code> &amp; line 3D (<code>image2.png</code>):</b> Thiết lập <code>TaktTime = 115</code>, <code>Inventory Trigger = 8</code>; góc nhìn cận cảnh 1 line chữ U duy nhất (<code>STD1–STD19</code>) trên đường đơn 1 chiều, các ô nền xanh/vàng xung quanh chưa dựng 3 line còn lại.</figcaption>
      </figure>
      <figure class="ev-card">
        <img src="{imgs['flex_overview']}" alt="FlexSim toàn cảnh 3D VirtualExitBlock2/3, OriconSupply, EmptyBoxReturn và bảng Block 2 ACR=3 CTU=5 (image3.png)" onclick="openLb(this)">
        <figcaption><b>3/6 · Toàn cảnh 3D &amp; bảng <code>Transport</code> (<code>image3.png</code>):</b> Kết nối <code>VirtualExitBlock2/3</code>, <code>OriconSupply</code> qua nhánh <code>EmptyBoxReturn</code> tới line FUSER; bảng điều khiển đặt <code>Block 2 ACR = 3</code>, <code>CTU = 5</code> (spinbox CTU đang giới hạn tối đa <code>5,00</code>).</figcaption>
      </figure>
      <figure class="ev-card">
        <img src="{imgs['flex_stop1']}" alt="FlexSim 1 ACR + 1 CTU dừng tại 7047.93s (image4.png)" onclick="openLb(this)">
        <figcaption><b>4/6 · Dừng line #1 (<code>image4.png</code>):</b> <code>1 ACR + 1 CTU</code>, <code>Trigger=8</code> → <i>Line has been stopped</i> tại <b>7.047,93 s</b>.</figcaption>
      </figure>
      <figure class="ev-card">
        <img src="{imgs['flex_1x1']}" alt="1 ACR + 1 CTU utilization 73.79% / 17.77% (image5.png)" onclick="openLb(this)">
        <figcaption><b>5/6 · Độ bận <code>1+1</code> (<code>image5.png</code>, 11.960 s):</b> CTU <b>73,79%</b>, ACR <b>17,77%</b> — chủ yếu vàng/cam, không tắc.</figcaption>
      </figure>
      <figure class="ev-card">
        <img src="{imgs['flex_3x5']}" alt="3 ACR + 5 CTU kết thúc 381600s (image6.png)" onclick="openLb(this)">
        <figcaption><b>6/6 · Độ bận <code>3+5</code> (<code>image6.png</code>, 381.600 s):</b> CTU <b>77,2%–83,2%</b>, ACR <b>64,5%–68,0%</b> — vòng xanh đậm <i>Blocked Before Home Point</i> áp đảo!</figcaption>
      </figure>
    </div>

    <h3>5.4. Khung hình đối chứng bổ sung từ video họp 1080p</h3>
    <div class="gallery gallery-2">
      <figure class="ev-card">
        <img src="{imgs['vid_stop2']}" alt="Video họp 07:30 dừng tại 11520.39s" onclick="openLb(this)">
        <figcaption><b>Dừng line #2 (video 07:30):</b> Tiếp tục dừng tại <b>11.520,39 s</b> (10:57:00) cùng cấu hình <code>1 ACR + 1 CTU</code>.</figcaption>
      </figure>
      <figure class="ev-card">
        <img src="{imgs['vid_log195']}" alt="CTU Confirm Log 195 dòng (video 19:30)" onclick="openLb(this)">
        <figcaption><b><code>CTU Confirm Log</code> (video 19:30):</b> Chính xác <b>195 chuyến / 5 ngày</b> (= 39,0 th/ngày). Mã <code>3V2ND00160</code> lặp đều mỗi <code>2.300 s = 20 × 115 s</code>.</figcaption>
      </figure>
    </div>
  </section>

  <!-- SECTION 6: DES FLEET SIZING -->
  <section class="card" id="des">
    <div class="sec-head">
      <h2><span class="sec-num">6</span>Định cỡ sơ bộ &amp; Mô phỏng sự kiện rời rạc (DES) cho đủ 4 Line</h2>
      <span class="sec-tag">Mô phỏng DES · 5 ca (136.850 s) × 5 lần chạy · 488 mã</span>
    </div>

    <div class="grid-4">
      <div class="kpi">
        <div class="lbl">ACR (Block 2 + Block 3)</div>
        <div class="val" style="color:var(--ctu)">9 – 10 <small>xe*</small></div>
        <div class="sub">Xuất hàng: min 8 (80,1%) · 9–10 xe (71–64%). *Nếu kiêm cất vỏ: <b>13–17 xe</b></div>
      </div>
      <div class="kpi">
        <div class="lbl">CTU (gom 4–6 th/chuyến)</div>
        <div class="val" style="color:var(--ctu)">5 – 8 <small>xe</small></div>
        <div class="sub">Gom 6: <b>5–6 xe</b> (69,7–73,2%) · Gom 4: <b>6–8 xe</b></div>
      </div>
      <div class="kpi k-agv">
        <div class="lbl">AGV (gom ≤3 / 300 s)</div>
        <div class="val" style="color:var(--agv)">10 – 13 <small>xe</small></div>
        <div class="sub">Bãi A (−80 m): <b>10–11 xe</b> · Q+U gốc: <b>11–13 xe</b> (13 nếu cắt cứng 300s)</div>
      </div>
      <div class="kpi k-amm">
        <div class="lbl">AMM (gom 4–6 hộp/ch)</div>
        <div class="val" style="color:var(--amm)">1 – 2 <small>xe</small></div>
        <div class="sub">1 xe = <b>{fmt_vi(amm_6_ref['util_pct'],1)}%–{fmt_vi(amm_4_ref['util_pct'],1)}%</b> · 2 xe nếu dự phòng N+1</div>
      </div>
    </div>

    <div class="callout ok">
      <b>Đối chiếu mô phỏng DES với tính toán tĩnh:</b>
      <code>ACR</code> 8 xe: DES <b>{fmt_vi(ctu_8acr['acr_util_pct'],1)}%</b> vs lý thuyết <code>{fmt_vi(des['analytical']['acr_100_pct'],3)}/8 = {fmt_vi(des['analytical']['acr_100_pct']/8*100,2)}%</code> ·
      <code>CTU</code> chạy lẻ: DES <b>{fmt_vi(ctu_1_ref['trips_per_h'],1)} ch/h</b> vs lý thuyết <b>{fmt_vi(ms['CTU']['boxes_h_nominal_7_6'],2)}</b> ·
      <code>AGV</code> chạy lẻ: DES <b>{fmt_vi(agv_1_ref['trips_per_h'],1)} ch/h</b> vs lý thuyết <b>{fmt_vi(ms['AGV']['boxes_h_nominal_7_6'],2)}</b> ·
      <code>AMM</code> chạy lẻ: DES <b>{fmt_vi(amm_1_ref['trips_per_h'],2)} ch/h</b> vs lý thuyết <b>{fmt_vi(ms['AMM']['boxes_h_nominal_7_6'],2)}</b>. (Sai lệch &lt; 1% — không có sai số khởi động lạnh!).
    </div>

    {svg_des_comparison(des)}

    <div class="tab-bar" role="tablist">
      <button class="btn-chip active" data-tab="t-ctu">ACR + CTU ({len(des['ctu_results'])} kịch bản)</button>
      <button class="btn-chip" data-tab="t-agv">AGV ({len(des['agv_results'])} kịch bản)</button>
      <button class="btn-chip" data-tab="t-amm">AMM ({len(des['amm_results'])} kịch bản)</button>
      <button class="btn-chip" data-tab="t-door">Cửa nối đơn ({len(des['doorway'])} kịch bản)</button>
    </div>

    <div id="t-ctu" class="tab-pane active">
      <div class="tbl-wrap">
        <table>
          <thead>
            <tr>
              <th>Kịch bản (gom theo hành lang UPPER / LOWER)</th>
              <th class="num">ACR</th><th class="num">CTU</th><th class="num">Gom <span class="muted">(TB)</span></th>
              <th class="num">Kẹt</th><th class="num">Bận ACR</th><th class="num">Bận CTU</th>
              <th class="num">Ch/giờ</th><th class="num">p95 Lead</th><th class="num">TB dừng</th><th>Kết quả</th>
            </tr>
          </thead>
          <tbody>{"".join(des_ctu_html)}</tbody>
        </table>
      </div>
      <p class="muted">Lưu ý: Hai dòng đầu <code>S0a (8 ACR + 20 CTU)</code> và <code>S0b (10 ACR + 24 CTU)</code> cho thấy <b>ngay cả khi dư 40% công suất xe, quy tắc cứng 3 thùng vẫn dừng line ở 5/5 lần chạy</b> (do mã <code>3V2L700140</code> ở K6). Các kịch bản đạt <code>0/5</code> áp dụng đệm tồn kho thực tế: <code>3V2L700140 → {b_l70[0]}–{b_l70[-1]} thùng</code> (từ 1/ch tới gom 6 +40% kẹt), <code>3V2ND29010 → {b_nd29[0]}–{b_nd29[-1]} thùng</code>, <code>3V2ND00080/29040 → {b_nd00[0]}–{b_nd00[-1]} thùng</code>. Bốn dòng cuối kiểm tra độ nhạy tách hàng đợi <b>ACR Block 2 &amp; Block 3</b> (50:50 → <b>5+5=10 ACR</b>; 60:40 → <b>5+4=9 ACR</b>) và <b>ACR kiêm cất vỏ Oricon rỗng</b> (+170 s → <b>13 ACR</b>; +340 s → <b>17 ACR</b>).</p>
    </div>

    <div id="t-agv" class="tab-pane">
      <div class="tbl-wrap">
        <table>
          <thead>
            <tr>
              <th>Kịch bản AGV (quy tắc <code>điều kiện</code> mục 2 · 100 s lấy/thùng)</th>
              <th class="num">AGV</th><th class="num">Gom <span class="muted">(TB)</span></th>
              <th class="num">Δ Vòng</th><th class="num">Kẹt</th><th class="num">Bận AGV</th>
              <th class="num">Ch/giờ</th><th class="num">p95 Lead</th><th class="num">TB dừng</th><th>Kết quả</th>
            </tr>
          </thead>
          <tbody>{"".join(des_agv_html)}</tbody>
        </table>
      </div>
      <p class="muted">Quy tắc cứng 2 thùng dừng line <b>{fmt_vi(agv_r2['mean_stop_events'],1)} lần (5/5 seed)</b> tại <code>3V2XC29011</code> (K18, <code>入数=3</code>) ngay cả với 12 AGV! Các kịch bản gom 3 đạt <code>0/5</code> trong DES bố trí đệm <b>{b_xc29[0]}–{b_xc29[-1]} thùng</b> cho <code>3V2XC29011</code> và <b>{b_l71[0]}–{b_l71[-1]} thùng</b> cho <code>3V2L712010</code> (DLP K15). <b>Phát hiện quy tắc 100 s/thùng:</b> nếu cho AGV hoàn tất lấy 100 s khi thùng #3 đến ở <code>t0+230 s</code> (xuất phát <code>t0+330 s</code>), <b>11 AGV</b> đạt <b>{fmt_vi(agv_11_ext['util_pct'],1)}%</b> (0/5 dừng); nhưng nếu <b>cắt cứng 300 s</b> không nhận thùng trễ, 11 AGV vọt lên <b>{fmt_vi(agv_11_str['util_pct'],1)}%</b> (dừng {agv_11_str['seeds_with_stop']}/5 seed) và cần <b>13 AGV ({fmt_vi(agv_13_str['util_pct'],1)}%)</b>!</p>
    </div>

    <div id="t-amm" class="tab-pane">
      <div class="tbl-wrap">
        <table>
          <thead>
            <tr>
              <th>Kịch bản AMM (2-bin Kanban · 75 mã Cellcon)</th>
              <th class="num">AMM</th><th class="num">Gom <span class="muted">(TB)</span></th>
              <th class="num">Kẹt</th><th class="num">Bận AMM</th><th class="num">Ch/giờ</th>
              <th class="num">TB Lead</th><th class="num">TB dừng</th><th>Kết quả</th>
            </tr>
          </thead>
          <tbody>{"".join(des_amm_html)}</tbody>
        </table>
      </div>
      <p class="muted">Mã AMM tiêu thụ nhanh nhất là <code>3V2L714330</code> (DLP STD7, 2,07 th/ngày = <b>220,4 phút/hộp</b>), nên chờ gom 30–60 phút trong 2 khay thùng lớn của AMM hoàn toàn không có nguy cơ cạn tồn.</p>
    </div>

    <div id="t-door" class="tab-pane">
      <div class="tbl-wrap">
        <table>
          <thead>
            <tr>
              <th>Kịch bản vận hành qua 1 cửa nối duy nhất</th>
              <th class="num">CTU ch/h</th><th class="num">AGV ch/h</th><th class="num">AMM ch/h</th>
              <th class="num">Tổng ch/h</th><th class="num">Lượt cửa/h</th><th class="num">Giãn cách TB</th><th class="num">So chạy lẻ</th>
            </tr>
          </thead>
          <tbody>{door_html}</tbody>
        </table>
      </div>
    </div>

    <div class="callout warn" style="margin-top:12px">
      <b>Giới hạn giả định của DES cần kiểm chứng tiếp trong FlexSim 3D:</b>
      (1) <code>ACR = 340 s/thùng</code> chỉ tính chiều <b>xuất hàng</b> (theo <code>điều kiện</code> mục 4); nếu ACR kiêm cất vỏ Oricon rỗng hoặc nhập hàng mới, cần thêm ACR.
      (2) Thời gian dỡ AGV (<code>20 s/thùng</code>), tay gắp AMM (<code>40 s/hộp</code>) và trễ dừng thêm trạm (<code>10 s/trạm</code>) là giả định kỹ thuật do Excel để trống.
      (3) Hệ số tắc nghẽn <code>+25% / +40%</code> là xấp xỉ vĩ mô — cần dựng đủ 4 line, 2 làn / vịnh tránh và kiểm tra va chạm thực trên mạng ray FlexSim 3D.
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
        <option value="CRITICAL">CRITICAL</option>
        <option value="HIGH">HIGH</option>
        <option value="WATCH">WATCH</option>
        <option value="SAFE">SAFE</option>
      </select>
      <select id="f-flag" aria-label="Lọc theo ghi chú dữ liệu">
        <option value="">Mọi ghi chú dữ liệu</option>
        <option value="ov">22 trùng cờ CTU+AGV (IMAGE)</option>
        <option value="vl">45 VLOOKUP ngoài (CONVEYING)</option>
        <option value="sd">8 lỗi chính tả SDT19 (DLP)</option>
        <option value="ni">10 dòng 入数 lẻ</option>
        <option value="interp">Trạm nội suy khoảng cách</option>
        <option value="conf">3 trạm sửa xung đột KC</option>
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
            <th class="num">P/T (m)</th><th class="num">Q/U (m)</th><th class="num">Cần 0Q</th>
            <th class="num">Gợi ý</th><th>Rủi ro</th>
          </tr>
        </thead>
        <tbody id="bom-tbody"></tbody>
      </table>
    </div>
    <div id="bom-pager" class="hm-controls" style="justify-content:space-between"></div>
  </section>

  <!-- SECTION 8: ROADMAP -->
  <section class="card" id="roadmap">
    <div class="sec-head">
      <h2><span class="sec-num">8</span>Lộ trình triển khai tiếp theo</h2>
      <span class="sec-tag">Thứ tự ưu tiên P0 → P2</span>
    </div>
    <div class="grid-3">
      <div class="mini-box" style="border-left:4px solid #dc2626">
        <h4>P0 — Chốt dữ liệu &amp; đệm tồn kho</h4>
        <ul style="margin:4px 0 0; padding-left:16px; font-size:12px">
          <li>Dùng <code>cleaned_bom_4lines.xlsx</code> làm nguồn duy nhất thay file gốc.</li>
          <li>Nâng tồn kho cạnh line (khớp DES): <code>3V2L700140</code> (5 th 1/ch · {b_l70[0]}–{b_l70[-1]} th khi gom), <code>3V2ND29010</code> ({b_nd29[0]}–{b_nd29[-1]} th), <code>3V2XC29011</code> ({b_xc29[0]}–{b_xc29[-1]} th), <code>3V2L712010</code> ({b_l71[0]}–{b_l71[-1]} th).</li>
          <li>Đo thực địa lại <b>25 trạm nội suy</b> + kiểm tra dấu <code>Q</code> nhánh trên <code>FUSER</code>, <code>P/T</code> nhánh trên <code>IMAGE</code> &amp; <code>P</code> tại <code>DLP-STD12</code>, <code>CONVEYING-STD19</code>.</li>
        </ul>
      </div>
      <div class="mini-box" style="border-left:4px solid #2563eb">
        <h4>P1 — Gỡ nút thắt giao thông cửa đơn</h4>
        <ul style="margin:4px 0 0; padding-left:16px; font-size:12px">
          <li><b>Bắt buộc gom chuyến:</b> CTU 4–6 thùng/chuyến, AGV ≤3 thùng/300 s, AMM 4–6 hộp/chuyến (giảm <b>67–72%</b> lượt qua cửa).</li>
          <li>Cân nhắc mở thêm cửa <code>シャッタードア</code> phía nam (tách 1 cửa đi / 1 cửa về) và thêm làn tránh / bãi chờ nhánh tại <code>VirtualExitConveyor</code>.</li>
        </ul>
      </div>
      <div class="mini-box" style="border-left:4px solid #059669">
        <h4>P2 — Hoàn thiện mô phỏng đủ 4 Line</h4>
        <ul style="margin:4px 0 0; padding-left:16px; font-size:12px">
          <li>Mở rộng từ 23 mã <code>FUSER</code> sang đủ 488 mã lưới 2×2 (<code>CTU + AGV + AMM</code>) có khóa vùng đường chạy.</li>
          <li>Bổ sung thời gian thực tế: dỡ AGV, tay gắp AMM tại <code>HAN_C棚</code>, và chiều cất vỏ rỗng ACR.</li>
          <li>Đánh giá lại <code>Blocked Before Home Point</code> ở cấu hình khuyến nghị <b>9 ACR + 6 CTU + 11–13 AGV + 1–2 AMM</b>.</li>
        </ul>
      </div>
    </div>

    <p class="muted" style="margin-top:10px">
      Tệp dữ liệu kèm theo: <a href="cleaned_bom_4lines.xlsx"><b>cleaned_bom_4lines.xlsx</b></a>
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
  const dsLbl = rec.ds === "INTERPOLATED_U_LINE" ? "Nội suy theo nhánh U" : (rec.ds === "CONFLICT_RESOLVED" ? "Đo CTU (đã sửa xung đột)" : "Đo CTU trực tiếp");
  document.getElementById("heatmap-info").innerHTML =
    `<b>${{rec.u}} – ${{rec.s}} (Hạng #${{rec.rk}}/80)</b> · Tổng: <b>${{fmtVi(rec.t,2)}} th/ngày</b> (${{rec.n}} mã) ` +
    `| <span class="c-ctu">CTU: ${{fmtVi(rec.c,2)}} (${{rec.nc}})</span> ` +
    `| <span class="c-agv">AGV: ${{fmtVi(rec.g,2)}} (${{rec.ng}})</span> ` +
    `| <span class="c-amm">AMM: ${{fmtVi(rec.m,2)}} (${{rec.nm}})</span> ` +
    `<br><span class="muted">CTU P/T: ${{fmtVi(rec.pm,1)}} / ${{fmtVi(rec.tm,1)}} m · AMM Q/U: ${{fmtVi(rec.qm,1)}} / ${{fmtVi(rec.um,1)}} m (${{dsLbl}}) · Mã lớn nhất: <code>${{rec.tp}}</code> (${{rec.tmode}}, ${{fmtVi(rec.tb,2)}} th/ng) — nhấn để lọc BOM.</span>`;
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
  const tbody = document.getElementById("bom-tbody");
  if (!slice.length) {{
    tbody.innerHTML = '<tr><td colspan="14" style="text-align:center;padding:18px;color:#64748b">Không có mã linh kiện nào khớp bộ lọc.</td></tr>';
  }} else {{
    tbody.innerHTML = slice.map(r => {{
      const tags = [
        r.ov ? '<span class="pill pill-blue" title="Đã xóa cờ AGV trùng">22-OV</span>' : "",
        r.vl ? '<span class="pill pill-err" title="Đã đóng băng VLOOKUP ngoài">VL</span>' : "",
        r.sd ? '<span class="pill pill-warn" title="Sửa từ SDT19">SDT</span>' : "",
        r.ni ? '<span class="pill pill-sky" title="入数 không nguyên">Lẻ</span>' : "",
      ].filter(Boolean).join(" ");
      const dsDot = r.ds === "INTERPOLATED_U_LINE" ? ' title="Nội suy theo nhánh U" style="color:#0369a1"' : "";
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
        <td class="num"${{dsDot}}>${{fmtVi(r.pm,1)}}/${{fmtVi(r.tm,1)}}</td>
        <td class="num"${{dsDot}}>${{fmtVi(r.qm,1)}}/${{fmtVi(r.um,1)}}</td>
        <td class="num">${{fmtVi(r.n0,2)}}</td>
        <td class="num"><b>${{r.rb}} th</b></td>
        <td><span class="pill ${{rCls[r.rk]}}">${{r.rk}}</span></td>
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
