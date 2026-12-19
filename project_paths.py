"""Single source of truth for all project directory and file paths.

All Phase 1 (phan-tich/), Phase 2 (mo-phong-des/), and test scripts import
their input/output paths from this module so layout refactors never leave
stale hardcoded relative paths behind.
"""

from __future__ import annotations

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent

# Top-level functional directories
DOCS_DIR = ROOT_DIR / "tai-lieu-mo-phong"
INPUT_DIR = DOCS_DIR / "00-du-lieu-khach-hang"
REPORT_DIR = ROOT_DIR / "bao-cao"
ARCHIVE_DIR = REPORT_DIR / "luu-tru-cu"
PHAN_TICH_DIR = ROOT_DIR / "phan-tich"
DES_DIR = ROOT_DIR / "mo-phong-des"
ASSETS_DIR = ROOT_DIR / "assets-3d"

# Canonical immutable customer input workbooks (READ-ONLY)
EXCEL_SRC = INPUT_DIR / "Dữ liệu mô phỏng 4 line 1 (2).xlsx"
FLEXSIM_XLSX = INPUT_DIR / "Ảnh FlexSim.xlsx"
VIDEO_SRC = ROOT_DIR / "Mô phỏng 4 công đoạn line AMS-20261203_093537-Meeting Recording.mp4"

# Phase 1 artifacts & normalized data
CLEAN_XLSX = PHAN_TICH_DIR / "cleaned_bom_4lines.xlsx"
LOCKED_JSON = PHAN_TICH_DIR / "tham-so-nghiep-vu-chot.json"
LOCKED_MD = PHAN_TICH_DIR / "tham-so-nghiep-vu-chot.md"
VERIF_REPORT_JSON = PHAN_TICH_DIR / "verification_report.json"
VERIF_OUTPUT_TXT = PHAN_TICH_DIR / "verification_output.txt"

# Phase 2 DES outputs (intermediate data)
DES_REPORT_JSON = DES_DIR / "des_report.json"
DES_TRACES_GZ = DES_DIR / "des_traces.json.gz"
DES_TRACES_JSON = DES_DIR / "des_traces.json"
DES_SUMMARY_TXT = DES_DIR / "des_summary.txt"

# Final user-facing deliverables (bao-cao/)
REPLAY_HTML = REPORT_DIR / "replay_des_4lines.html"
HTML_V2 = REPORT_DIR / "ban-do-lien-ket-v2.html"
HTML_V1_LEGACY = ARCHIVE_DIR / "ban-do-lien-ket.html"
SLIDES_VI_PPTX = REPORT_DIR / "TinhtoanthietbiCTU_AMM_AGV-4 line AMS.pptx"
SLIDES_JP_PPTX = REPORT_DIR / "TinhtoanthietbiCTU_AMM_AGV-4 line AMS - JP.pptx"
WORKFLOW_SLIDES_VI_PPTX = REPORT_DIR / "Bao_cao_nguong_ton_kho_va_gom_nhom_cap_phat.pptx"
WORKFLOW_SLIDES_JP_PPTX = REPORT_DIR / "Bao_cao_nguong_ton_kho_va_gom_nhom_cap_phat - JP.pptx"
FILLED_COL_L_XLSX = REPORT_DIR / "Dữ liệu mô phỏng 4 line 1 (2) - Đã điền cột L.xlsx"
LINE_BOXES_BY_K_XLSX = REPORT_DIR / "Bang_so_luong_thung_tren_line_theo_K.xlsx"

# 3D asset sheets used by slides
PREVIEW_VEH_PNG = ASSETS_DIR / "preview_sheet.png"
PREVIEW_ENV_PNG = ASSETS_DIR / "preview_env_sheet.png"
