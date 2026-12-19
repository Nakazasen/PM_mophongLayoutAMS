"""
Independent automated test suite for the AMS 4-line audit deliverables:
  - Source file immutability (SHA-256)
  - phan-tich/cleaned_bom_4lines.xlsx structure, formulas, sums, conflicts, edge cases
  - DES mathematical invariants (monotonicity, flow conservation, determinism, rigid-rule failure)
  - bao-cao/ban-do-lien-ket-v2.html headless Chromium Playwright E2E + screenshot capture
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import unittest
import zipfile
from collections import Counter, defaultdict

import openpyxl

OUT_DIR = os.path.abspath(os.path.dirname(__file__))
ROOT_DIR = os.path.abspath(os.path.join(OUT_DIR, ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
sys.path.insert(0, OUT_DIR)

import project_paths as pp  # noqa: E402

EXPECTED_SOURCE_HASH_PREFIXES = {
    str(pp.EXCEL_SRC.relative_to(pp.ROOT_DIR)): "e1fc988b38132522",
    str(pp.FLEXSIM_XLSX.relative_to(pp.ROOT_DIR)): "fecd29d4998373c2",
    str(pp.HTML_V1_LEGACY.relative_to(pp.ROOT_DIR)): "12031f0380e70038",
}
OPTIONAL_LOCAL_SOURCE_HASHES = {
    str(pp.VIDEO_SRC.relative_to(pp.ROOT_DIR)): "f185b959ef8249a1",
}

CLEAN_XLSX = str(pp.CLEAN_XLSX)
REPORT_JSON = str(pp.VERIF_REPORT_JSON)
HTML_V2 = str(pp.HTML_V2)


def sha256_prefix(path: str, n: int = 16) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:n]


class TestSourceImmutability(unittest.TestCase):
    def test_originals_untouched(self):
        for rel, exp_pref in EXPECTED_SOURCE_HASH_PREFIXES.items():
            p = os.path.join(ROOT_DIR, rel)
            self.assertTrue(os.path.exists(p), f"Missing source file: {rel}")
            self.assertEqual(sha256_prefix(p), exp_pref, f"Source modified: {rel}")
        for rel, exp_pref in OPTIONAL_LOCAL_SOURCE_HASHES.items():
            p = os.path.join(ROOT_DIR, rel)
            if os.path.exists(p):
                self.assertEqual(sha256_prefix(p), exp_pref, f"Source modified: {rel}")


class TestCleanedExcel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wb = openpyxl.load_workbook(CLEAN_XLSX, data_only=False)

    def test_zip_has_no_external_links(self):
        with zipfile.ZipFile(CLEAN_XLSX) as z:
            ext = [n for n in z.namelist() if "externalLink" in n]
            self.assertEqual(ext, [], f"Unexpected external links in cleaned xlsx: {ext}")

    def test_sheet_names_and_defined_names(self):
        self.assertEqual(
            self.wb.sheetnames,
            [
                "Executive_Summary",
                "Total_Summary_Dynamic",
                "Cleaned_BOM",
                "STD_80_Matrix",
                "Audit_Log_Changes",
                "DES_Fleet_Sizing",
            ],
        )
        self.assertEqual(len(self.wb.defined_names), 0)

    def test_bom_rows_flags_totals_and_distances(self):
        ws = self.wb["Cleaned_BOM"]
        self.assertEqual(ws.max_row, 489)  # 1 header + 488 data rows

        seen_parts = set()
        mode_boxes = defaultdict(float)
        mode_counts = Counter()
        unit_counts = Counter()
        unit_vn = Counter()
        unit_mode = Counter()
        std_boxes = defaultdict(float)
        std_dist_tuples = defaultdict(set)
        sources_by_std = {}

        for r in range(2, 490):
            unit = ws.cell(r, 2).value
            part_no = ws.cell(r, 4).value
            origin = ws.cell(r, 6).value
            usage = float(ws.cell(r, 7).value)
            qty_box = float(ws.cell(r, 8).value)
            fg, fh, fi = ws.cell(r, 9).value, ws.cell(r, 10).value, ws.cell(r, 11).value
            mode = ws.cell(r, 12).value
            std = ws.cell(r, 14).value
            pm = float(ws.cell(r, 18).value)
            tm = float(ws.cell(r, 19).value)
            qm = float(ws.cell(r, 23).value)
            um = float(ws.cell(r, 24).value)
            chg = float(ws.cell(r, 26).value)
            dsrc = ws.cell(r, 27).value

            # No duplicates, no SDT19, no external ref formulas in active flag col
            self.assertNotIn(part_no, seen_parts)
            seen_parts.add(part_no)
            self.assertRegex(std, r"^STD([1-9]|1[0-9]|20)$")
            self.assertNotEqual(std, "SDT19")
            for fval in (fg, fh, fi):
                self.assertIn(fval, ("o", "", None))
            self.assertEqual(sum(1 for fval in (fg, fh, fi) if fval == "o"), 1, f"Row {r} overlapping/missing flag")
            self.assertEqual(
                mode,
                "CTU" if fg == "o" else ("AMM" if fh == "o" else "AGV"),
            )

            # Valid positive distances (meters) — no 324s mixed unit and no U=0
            for dval in (pm, tm, qm, um):
                self.assertGreater(dval, 80.0, f"Row {r} distance too small: {dval}")
                self.assertLess(dval, 260.0, f"Row {r} distance too large: {dval}")
            self.assertEqual(chg, 20.0)

            boxes_day = 238.0 * usage / qty_box
            mode_boxes[mode] += boxes_day
            mode_counts[mode] += 1
            unit_counts[unit] += 1
            if origin == "VN":
                unit_vn[unit] += 1
            unit_mode[(unit, mode)] += 1
            std_boxes[(unit, std)] += boxes_day
            std_dist_tuples[(unit, std)].add((round(pm, 2), round(tm, 2), round(qm, 2), round(um, 2)))
            sources_by_std[(unit, std)] = dsrc

        # Exact counts & totals
        self.assertEqual(len(seen_parts), 488)
        self.assertEqual(dict(mode_counts), {"CTU": 189, "AMM": 75, "AGV": 224})
        self.assertAlmostEqual(sum(mode_boxes.values()), 1095.0690, places=3)
        self.assertAlmostEqual(mode_boxes["CTU"], 516.2677, places=3)
        self.assertAlmostEqual(mode_boxes["AMM"], 35.0104, places=3)
        self.assertAlmostEqual(mode_boxes["AGV"], 543.7909, places=3)

        # Match Total纏め
        self.assertEqual(dict(unit_counts), {"FUSER": 127, "DLP": 125, "CONVEYING ASSY": 139, "IMAGE": 97})
        self.assertEqual(dict(unit_vn), {"FUSER": 86, "DLP": 97, "CONVEYING ASSY": 113, "IMAGE": 80})
        self.assertEqual(unit_mode[("IMAGE", "CTU")], 40)
        self.assertEqual(unit_mode[("IMAGE", "AMM")], 16)
        self.assertEqual(unit_mode[("IMAGE", "AGV")], 41)

        # Zero intra-line distance conflicts remaining
        self.assertEqual(len(std_dist_tuples), 80)
        for key, tset in std_dist_tuples.items():
            self.assertEqual(len(tset), 1, f"Unresolved distance conflict at {key}: {tset}")

        # Excel v2 provides all 80 station distances directly (79 exact + 1 resolved conflict at DLP STD16)
        sc = Counter(sources_by_std.values())
        self.assertEqual(sc["EXACT_V2"], 79)
        self.assertEqual(sc["CONFLICT_RESOLVED"], 1)
        self.assertEqual(sc.get("INTERPOLATED_U_LINE", 0), 0)

        # Top 5 (UNIT, STD)
        ranked = sorted(std_boxes.items(), key=lambda x: -x[1])
        exp = [
            (("CONVEYING ASSY", "STD18"), 80.34),
            (("CONVEYING ASSY", "STD6"), 80.05),
            (("DLP", "STD15"), 73.39),
            (("CONVEYING ASSY", "STD11"), 55.24),
            (("DLP", "STD14"), 50.18),
        ]
        for i, (ek, ev) in enumerate(exp):
            self.assertEqual(ranked[i][0], ek)
            self.assertAlmostEqual(ranked[i][1], ev, places=2)

    def test_formula_syntax_and_zero_ref_errors(self):
        # 1. Verify raw XML inside .xlsx has ZERO external-link <f> nodes (including Raw_G_Formula & Audit_Log_Changes!)
        with zipfile.ZipFile(CLEAN_XLSX) as z:
            for name in z.namelist():
                if name.startswith("xl/worksheets/sheet") and name.endswith(".xml"):
                    raw = z.read(name).decode("utf-8")
                    ext_f = re.findall(r"<f[^>]*>[^<]*\[\d+\][^<]*</f>", raw)
                    self.assertEqual(ext_f, [], f"Live external-link <f> node in {name}: {ext_f[:2]}")
                    ref_f = re.findall(r"<f[^>]*>[^<]*#REF![^<]*</f>", raw)
                    self.assertEqual(ref_f, [], f"Live #REF! <f> node in {name}: {ref_f[:2]}")
                    vlookup_f = re.findall(r"<f[^>]*>[^<]*VLOOKUP[^<]*</f>", raw)
                    self.assertEqual(vlookup_f, [], f"Live VLOOKUP <f> node in {name}: {vlookup_f[:2]}")

        # 2. Verify audit-trail text columns are strictly literal strings (data_type == 's'), NEVER formulas
        ws_b = self.wb["Cleaned_BOM"]
        raw_g_vl = 0
        for r in range(2, 490):
            cell = ws_b.cell(r, 35)
            self.assertNotEqual(cell.data_type, "f", f"Cleaned_BOM!AI{r} must be literal text, not formula")
            if isinstance(cell.value, str) and "VLOOKUP" in cell.value:
                raw_g_vl += 1
        self.assertEqual(raw_g_vl, 0)

        ws_a = self.wb["Audit_Log_Changes"]
        log_vl = 0
        for r in range(5, ws_a.max_row + 1):
            cell = ws_a.cell(r, 7)
            self.assertNotEqual(cell.data_type, "f", f"Audit_Log_Changes!G{r} must be literal text, not formula")
            if isinstance(cell.value, str) and "VLOOKUP" in cell.value:
                log_vl += 1
        self.assertEqual(log_vl, 0)

        # 3. Verify NO leading " | " separator in Cleaned_BOM Cleaning_Notes (col 39)
        bad_notes = [r for r in range(2, 490) if str(ws_b.cell(r, 39).value or "").startswith(" | ")]
        self.assertEqual(bad_notes, [], f"Leading pipe in Cleaning_Notes rows: {bad_notes[:5]}")

        # 4. Validate EVERY formula cell across ALL sheets (zero skipped columns!)
        valid_sheets = set(self.wb.sheetnames)
        formula_coords = []
        for sname in self.wb.sheetnames:
            ws = self.wb[sname]
            for row in ws.iter_rows():
                for cell in row:
                    if cell.data_type == "f":
                        v = cell.value
                        self.assertIsInstance(v, str)
                        self.assertTrue(v.startswith("="), f"Non-= formula in {sname}!{cell.coordinate}: {v}")
                        self.assertEqual(v.count("("), v.count(")"), f"Unbalanced parens in {sname}!{cell.coordinate}: {v}")
                        self.assertNotIn("#REF!", v, f"#REF! in {sname}!{cell.coordinate}")
                        self.assertIsNone(re.search(r"\[\d+\]", v), f"External link in {sname}!{cell.coordinate}: {v}")
                        for ref_sheet in re.findall(r"([A-Za-z_][A-Za-z0-9_]*)!", v):
                            self.assertIn(ref_sheet, valid_sheets, f"Invalid sheet ref {ref_sheet} in {sname}!{cell.coordinate}")
                        formula_coords.append((sname, cell.coordinate))
        self.assertGreater(len(formula_coords), 7000)

        # 5. Verify 100% of formula cells have accurate cached <v> values under data_only=True
        wb_v = openpyxl.load_workbook(CLEAN_XLSX, data_only=True)
        missing_cache = [
            f"{sn}!{co}" for sn, co in formula_coords
            if wb_v[sn][co].value is None
        ]
        self.assertEqual(missing_cache, [], f"Formula cells missing cached value: {missing_cache[:10]}")
        self.assertEqual(wb_v["Executive_Summary"]["F9"].value, 488)
        self.assertAlmostEqual(float(wb_v["Executive_Summary"]["G9"].value), 1095.0690, places=3)
        self.assertAlmostEqual(float(wb_v["Executive_Summary"]["G6"].value), 516.2677, places=3)
        self.assertAlmostEqual(float(wb_v["Executive_Summary"]["G7"].value), 35.0104, places=3)
        self.assertAlmostEqual(float(wb_v["Executive_Summary"]["G8"].value), 543.7909, places=3)
        self.assertAlmostEqual(float(wb_v["Total_Summary_Dynamic"]["O9"].value), 1095.0690, places=3)
        self.assertEqual(wb_v["Total_Summary_Dynamic"]["Q9"].value, 115.0)
        self.assertAlmostEqual(float(wb_v["STD_80_Matrix"]["M85"].value), 1095.0690, places=3)
        risk_cnt = Counter(wb_v["Cleaned_BOM"].cell(r, 33).value for r in range(2, 490))
        self.assertEqual(dict(risk_cnt), {"SAFE": 482, "WATCH": 3, "CRITICAL": 2, "HIGH": 1})

    def test_executive_summary_headers_and_amm_stop_style(self):
        ws_ex = self.wb["Executive_Summary"]
        self.assertEqual(ws_ex["E12"].value, "Hạng mục kiểm toán")
        self.assertEqual(ws_ex["H12"].value, "Trước làm sạch")
        self.assertEqual(ws_ex["J12"].value, "Sau làm sạch")
        self.assertEqual(ws_ex["L12"].value, "Trạng thái")

        # AMM 1 hộp/chuyến (1 AMM) stops 2/5 seeds (at 30 m/min) -> must have red fill_crit (FEE2E2)
        ws_d = self.wb["DES_Fleet_Sizing"]
        found = False
        for r in range(1, ws_d.max_row + 1):
            if ws_d.cell(r, 1).value == "1 hộp/chuyến (1 AMM)":
                found = True
                self.assertEqual(ws_d.cell(r, 11).value, "2/5")
                self.assertTrue(str(ws_d.cell(r, 11).fill.fgColor.rgb).endswith("FEE2E2"))
        self.assertTrue(found, "AMM 1-box 1-vehicle row not found in DES_Fleet_Sizing")

        # Baseline doorway reduction must not render negative zero "-0.0%"
        self.assertEqual(ws_d["H63"].value, "0.0%")
        verif_txt_path = os.path.join(OUT_DIR, "verification_output.txt")
        with open(verif_txt_path, encoding="utf-8") as f:
            self.assertNotIn("-0.0%", f.read())

    def test_executive_summary_formula_targets(self):
        # Verify exact parameter row references used in Cleaned_BOM formulas
        ws_ex = self.wb["Executive_Summary"]
        self.assertEqual(ws_ex["B6"].value, 115.0)    # Takt
        self.assertEqual(ws_ex["B7"].value, 238)      # Machines/day
        self.assertEqual(ws_ex["B9"].value, 7.6)      # Nominal shift hours
        self.assertEqual(ws_ex["B10"].value, 30.0)    # Unified speed m/min (CTU, AGV, AMM)
        self.assertEqual(ws_ex["B20"].value, 30.0)    # CTU speed m/min
        self.assertEqual(ws_ex["B11"].value, 340.0)   # ACR pick
        self.assertEqual(ws_ex["B12"].value, 97.0)    # Conv exit
        self.assertEqual(ws_ex["B13"].value, 97.0)    # Conv CTU
        self.assertEqual(ws_ex["B14"].value, 13.0)    # CTU pick
        self.assertEqual(ws_ex["B15"].value, 13.0)    # CTU drop
        self.assertEqual(ws_ex["B17"].value, 100.0)   # AGV single-SKU prep time (dynamic k x 100 s)
        self.assertEqual(ws_ex["B18"].value, 100.0)   # AGV drop+empty (Excel v2 điều kiện A32)
        self.assertEqual(ws_ex["B19"].value, 127.0)   # AMM total handling (Excel v2 điều kiện A33 & Data!X)


class TestDESInvariants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(REPORT_JSON, encoding="utf-8") as f:
            cls.data = json.load(f)

    def test_rigid_rules_trigger_expected_stockouts(self):
        ctu = self.data["des"]["ctu_results"]
        s0a = ctu[0]
        s0b = ctu[1]
        self.assertTrue(s0a["rigid_3box"] and s0b["rigid_3box"])
        self.assertEqual(s0a["seeds_with_stop"], 5)
        self.assertGreaterEqual(s0b["seeds_with_stop"], 4)
        self.assertIn("3V2L700140", [p for p, _ in s0a["top_stop_skus"][:2]])
        # Verify rigid_3box steady-state renewal init no longer drops ACR load via cold-start surplus
        self.assertGreaterEqual(s0a["acr_util_pct"], 79.0, f"Cold-start bias in S0a ACR util: {s0a['acr_util_pct']}")

        agv = self.data["des"]["agv_results"][0]
        self.assertTrue(agv["rigid_2box"])
        self.assertEqual(agv["seeds_with_stop"], 5)
        self.assertEqual(agv["top_stop_skus"][0][0], "3V2XC29011")

    def test_agv_100s_loading_and_acr_sensitivity(self):
        agv_ext_11 = next(r for r in self.data["des"]["agv_results"] if r["n_agv"] == 11 and r["rt_delta_m"] == 0 and not r.get("strict_window"))
        agv_str_11 = next(r for r in self.data["des"]["agv_results"] if r["n_agv"] == 11 and r.get("strict_window"))
        self.assertLess(agv_str_11["avg_batch"], agv_ext_11["avg_batch"])
        self.assertGreater(agv_str_11["util_pct"], agv_ext_11["util_pct"])
        self.assertGreater(agv_str_11["seeds_with_stop"], 0)
        splits = [r for r in self.data["des"]["ctu_results"] if r.get("block_split") is not None]
        empties = [r for r in self.data["des"]["ctu_results"] if r.get("acr_empty_return_s", 0) > 0]
        self.assertEqual(len(splits), 2)
        self.assertEqual(len(empties), 2)

    def test_utilization_monotonicity(self):
        ctu = self.data["des"]["ctu_results"]
        # 1 box/trip dynamic buffer: n_ctu = 17, 19, 20, 22
        b1 = [r for r in ctu if r["batch_size"] == 1 and not r["rigid_3box"] and r.get("block_split") is None and r.get("acr_empty_return_s", 0) == 0]
        utils = [r["ctu_util_pct"] for r in sorted(b1, key=lambda x: x["n_ctu"])]
        self.assertEqual(utils, sorted(utils, reverse=True))
        self.assertEqual(len(set(utils)), len(utils))

        agv = [
            r for r in self.data["des"]["agv_results"]
            if r["max_batch"] == 3 and not r["rigid_2box"] and not r.get("strict_window")
            and r["rt_delta_m"] == 0 and r["congestion_mult"] == 1.0
            and "bãi AGV A" not in r["label"]
        ]
        au = [r["util_pct"] for r in sorted(agv, key=lambda x: x["n_agv"])]
        self.assertEqual(au, sorted(au, reverse=True))
        self.assertEqual(len(set(au)), len(au))

    def test_steady_state_flow_conservation(self):
        # All 0-stop CTU scenarios must move ~67.9 boxes/h (+/- 3%)
        for r in self.data["des"]["ctu_results"]:
            if r["seeds_with_stop"] == 0:
                flow = r["trips_per_h"] * r["avg_batch"]
                self.assertAlmostEqual(flow, 67.93, delta=2.0, msg=f"Flow drift in {r['label']}: {flow}")
        # All 0-stop AGV scenarios must move ~71.55 boxes/h (+/- 3%)
        for r in self.data["des"]["agv_results"]:
            if r["seeds_with_stop"] == 0:
                flow = r["trips_per_h"] * r["avg_batch"]
                self.assertAlmostEqual(flow, 71.55, delta=2.0, msg=f"Flow drift in {r['label']}: {flow}")
        # All 0-stop AMM scenarios must move ~4.61 boxes/h (+/- 0.35)
        for r in self.data["des"]["amm_results"]:
            if r["seeds_with_stop"] == 0:
                flow = r["trips_per_h"] * r["avg_batch"]
                self.assertAlmostEqual(flow, 4.61, delta=0.35, msg=f"Flow drift in {r['label']}: {flow}")

    def test_determinism_same_seed(self):
        import audit_and_build as ab
        ctu_rows = [r for r in self.data["audit"]["rows"] if r["mode"] == "CTU"]
        r1 = ab.simulate_ctu_acr(ctu_rows, 9, 6, 6, 600, seeds=(42,), n_shifts=2)
        r2 = ab.simulate_ctu_acr(ctu_rows, 9, 6, 6, 600, seeds=(42,), n_shifts=2)
        self.assertEqual(r1, r2)


class TestHtmlV2Playwright(unittest.TestCase):
    def test_css_vars_and_static_html_hygiene(self):
        with open(HTML_V2, encoding="utf-8") as f:
            txt = f.read()
        style = re.search(r"<style>(.*?)</style>", txt, re.DOTALL).group(1)
        defined = set(re.findall(r"(--[a-zA-Z0-9-]+)\s*:", style))
        used = set(re.findall(r"var\((--[a-zA-Z0-9-]+)\)", style))
        undef = used - defined
        self.assertEqual(undef, set(), f"Undefined CSS vars: {undef}")
        # Zero duplicate IDs, zero broken internal #anchors, zero external URLs, zero float noise, zero broken glyph ↳
        ids = re.findall(r'\bid="([^"]+)"', txt)
        dups = {k: v for k, v in Counter(ids).items() if v > 1}
        self.assertEqual(dups, {}, f"Duplicate HTML IDs: {dups}")
        broken = [h for h in re.findall(r'href="#([^"]+)"', txt) if h not in set(ids)]
        self.assertEqual(broken, [], f"Broken internal #anchors: {broken}")
        self.assertEqual(re.findall(r'https?://[^\s"\'<>]+', txt), [])
        no_script = re.sub(r"<script>.*?</script>", "", txt, flags=re.DOTALL)
        self.assertEqual(re.findall(r"\d+\.\d{5,}", no_script), [], "Unrounded float noise in HTML/SVG")
        self.assertNotIn("\u21b3", no_script, "Broken fallback arrow glyph U+21B3 found in HTML/SVG")
        self.assertNotIn("-0.0%", no_script, "Negative zero '-0.0%' found in HTML")
        print_css = re.search(r"@media print\s*\{(.*)\}\s*$", style, re.DOTALL)
        self.assertIsNotNone(print_css, "Missing @media print CSS block")
        self.assertIn("figure.ev-card", print_css.group(1))
        self.assertIn("break-after: avoid", print_css.group(1))
        self.assertNotRegex(print_css.group(1), r"section\.card\s*\{[^}]*break-inside:\s*avoid")

    def test_browser_render_and_interactions(self):
        from playwright.sync_api import sync_playwright

        save_shots = os.environ.get("SAVE_SHOTS") == "1"
        shot_dir = os.path.join(OUT_DIR, "_inspect", "shots")
        if save_shots:
            os.makedirs(shot_dir, exist_ok=True)
        url = "file:///" + HTML_V2.replace("\\", "/")

        console_errs = []
        page_errs = []

        with sync_playwright() as p:
            launch_kw: dict = {"headless": True}
            local_app = os.path.join(os.environ.get("LOCALAPPDATA", ""), "ms-playwright")
            if os.path.isdir(local_app):
                import glob
                for pat in (
                    "chromium-*/chrome-win64/chrome.exe",
                    "chromium-*/chrome-win/chrome.exe",
                    "chromium_headless_shell-*/chrome-headless-shell-win64/chrome-headless-shell.exe",
                ):
                    matches = sorted(glob.glob(os.path.join(local_app, pat)), reverse=True)
                    if matches:
                        launch_kw["executable_path"] = matches[0]
                        break
            browser = p.chromium.launch(**launch_kw)
            # Check mobile (375), tablet (768, 770), laptop (1024) zero overflow + sticky header clearance
            for vw, vh in ((375, 812), (768, 1024), (770, 1024), (1024, 768)):
                mp = browser.new_page(viewport={"width": vw, "height": vh})
                mp.goto(url, wait_until="load")
                mov = mp.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
                self.assertLessEqual(mov, 2, f"Horizontal overflow at {vw}px: {mov}px")
                nav_h = mp.evaluate("() => document.querySelector('.topbar').getBoundingClientRect().height")
                smt = mp.evaluate("() => parseFloat(getComputedStyle(document.querySelector('section.card')).scrollMarginTop)")
                self.assertGreaterEqual(smt, nav_h, f"scroll-margin-top ({smt}px) < topbar ({nav_h:.1f}px) at {vw}px")
                if vw == 375:
                    self.assertLess(nav_h, 110, f"Mobile sticky header too tall: {nav_h}px")
                    if save_shots:
                        mp.screenshot(path=os.path.join(shot_dir, "07_mobile_375.png"))
                mp.close()

            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.on("console", lambda m: console_errs.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errs.append(str(e)))
            page.goto(url, wait_until="load")

            # Verify no broken images (4 Excel + 6/6 FlexSim + 5 Video = 15)
            img_info = page.evaluate("""() => Array.from(document.querySelectorAll('img')).filter(i => i.id !== 'lb-img').map(i => ({
                alt: i.alt, ok: i.complete && i.naturalWidth > 0, w: i.naturalWidth, h: i.naturalHeight
            }))""")
            self.assertEqual(len(img_info), 15)
            for im in img_info:
                self.assertTrue(im["ok"], f"Broken image: {im}")

            # Verify all 6/6 Ảnh FlexSim.xlsx images (+ 2 video frames) are uniquely embedded in #flexsim
            flex_imgs = page.evaluate("""() => Array.from(document.querySelectorAll('#flexsim figure.ev-card')).map(f => ({
                src: f.querySelector('img').getAttribute('src'),
                cap: f.querySelector('figcaption').textContent
            }))""")
            self.assertEqual(len(flex_imgs), 8)
            self.assertEqual(len({x["src"] for x in flex_imgs}), 8, "Duplicate image URI inside #flexsim")
            flex_caps = "\n".join(x["cap"] for x in flex_imgs)
            for idx in range(1, 7):
                self.assertIn(f"image{idx}.png", flex_caps, f"Missing FlexSim image{idx}.png in #flexsim")

            # Verify no horizontal overflow at 1440px
            overflow = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
            self.assertLessEqual(overflow, 2, f"Horizontal overflow detected: {overflow}px")

            if save_shots:
                page.screenshot(path=os.path.join(shot_dir, "01_hero_diff.png"))

            # Verify initial BOM explorer stats sum EXACTLY 1.095,07
            st_all = page.locator("#bom-stats").text_content()
            self.assertIn("488 / 488", st_all)
            self.assertIn("1.095,07", st_all)

            # Test pagination next/prev
            page.click("#pg-next")
            self.assertIn("Trang 2 /", page.locator("#bom-pager").text_content())
            page.click("#pg-prev")
            self.assertIn("Trang 1 /", page.locator("#bom-pager").text_content())

            # Test exact K1 search (must NOT match K10..K19!) and SDT19 cleanly fixed (0 rows in Excel v2)
            page.fill("#f-q", "K1")
            st_k1 = page.locator("#bom-stats").text_content()
            self.assertIn("24 / 488", st_k1, f"K1 search leaked K10..K19: {st_k1}")
            page.fill("#f-q", "SDT19")
            self.assertIn("0 / 488", page.locator("#bom-stats").text_content())

            # Test audit filters (Excel v2 has 0 overlap, 0 VLOOKUP, 0 SDT19; 10 non-integer F rows)
            page.click("#f-reset")
            page.select_option("#f-flag", "ov")
            self.assertIn("0 / 488", page.locator("#bom-stats").text_content())
            page.select_option("#f-flag", "vl")
            self.assertIn("0 / 488", page.locator("#bom-stats").text_content())
            page.select_option("#f-flag", "sd")
            self.assertIn("0 / 488", page.locator("#bom-stats").text_content())
            page.select_option("#f-flag", "ni")
            self.assertIn("10 / 488", page.locator("#bom-stats").text_content())

            # Test clicking heatmap cell WITH stale f-flag="ni" active -> must reset f-flag and return exact 7 rows = 80,34!
            page.locator('.hm-cell[data-u="CONVEYING ASSY"][data-s="STD18"]').click()
            st_18 = page.locator("#bom-stats").text_content()
            self.assertIn("7 / 488", st_18)
            self.assertIn("80,34", st_18)

            # Test heatmap mode sync (AGV mode -> CONVEYING STD18 has 5 AGV rows = 80,06)
            page.click('[data-hm="g"]')
            page.locator('.hm-cell[data-u="CONVEYING ASSY"][data-s="STD18"]').click()
            st_18_agv = page.locator("#bom-stats").text_content()
            self.assertIn("5 / 488", st_18_agv)
            page.click('[data-hm="t"]')

            # Test empty search edge case
            page.click("#f-reset")
            page.fill("#f-q", "ZZZZ_NOT_FOUND")
            self.assertIn("0 / 488", page.locator("#bom-stats").text_content())
            self.assertIn("Không có mã linh kiện", page.locator("#bom-tbody").text_content())
            page.click("#f-reset")

            # Test DES tabs
            page.click('[data-tab="t-agv"]')
            self.assertTrue(page.locator("#t-agv").is_visible())
            self.assertFalse(page.locator("#t-ctu").is_visible())
            page.click('[data-tab="t-door"]')
            self.assertTrue(page.locator("#t-door").is_visible())
            page.click('[data-tab="t-ctu"]')

            # Test Lightbox open & Escape close across all 15 evidence images (incl. image2.png & image3.png)
            ev_imgs = page.locator("figure.ev-card img")
            self.assertEqual(ev_imgs.count(), 15)
            for idx in range(15):
                card_img = ev_imgs.nth(idx)
                card_img.scroll_into_view_if_needed()
                card_img.click()
                self.assertTrue(page.locator("#lightbox").evaluate("el => el.classList.contains('open')"), f"Lightbox failed on img #{idx}")
                lb_ok = page.evaluate("() => { const im = document.getElementById('lb-img'); return im.src.startsWith('data:image/') && im.naturalWidth > 0 && document.getElementById('lb-cap').textContent.trim().length > 0; }")
                self.assertTrue(lb_ok, f"Lightbox src/caption invalid on img #{idx}")
                page.keyboard.press("Escape")
                self.assertFalse(page.locator("#lightbox").evaluate("el => el.classList.contains('open')"), f"Lightbox Escape failed on img #{idx}")

            if save_shots:
                for name, sel in [
                    ("02_arch_heatmap.png", "#arch"),
                    ("03_dist_profiles.png", "#dist"),
                    ("04_physical_svg.png", "#physical"),
                    ("05_flexsim_svg.png", "#flexsim"),
                    ("06_des_sizing.png", "#des"),
                ]:
                    el = page.locator(sel)
                    el.scroll_into_view_if_needed()
                    page.wait_for_timeout(120)
                    el.screenshot(path=os.path.join(shot_dir, name))

            browser.close()

        self.assertEqual(console_errs, [], f"Browser console errors: {console_errs}")
        self.assertEqual(page_errs, [], f"Browser page errors: {page_errs}")


class TestWorkflowSlidesAndMax10(unittest.TestCase):
    def test_max10_rule_and_workflow_pptx_jargon_free(self):
        import domain_rules as dr
        from pathlib import Path
        from pptx import Presentation

        self.assertEqual(dr.STATION_NON_CELLCON_MAX, 10)
        banned_jargon = ("KDC", "ROP", "SKU", "ControlPoint", "PTHTCT", "WG-5", "Gói ")
        banned_ai = (
            "\u2014", "\u2013",
            "①", "②", "③", "④", "⑤", "•", "■", "⚠", "★", "✔",
            "toàn diện", "then chốt", "cốt lõi", "đột phá", "hệ sinh thái", "ròng",
        )
        tram_pat = re.compile(r"\btrạm\b", re.IGNORECASE)
        for p in (pp.WORKFLOW_SLIDES_VI_PPTX, pp.WORKFLOW_SLIDES_JP_PPTX):
            self.assertTrue(p.exists(), f"Missing workflow deck: {p}")
            prs = Presentation(str(p))
            self.assertEqual(len(prs.slides), 5, f"Expected 5 slides in {p.name}")
            chunks = []
            for sl in prs.slides:
                for sh in sl.shapes:
                    if sh.has_text_frame:
                        chunks.append(sh.text_frame.text)
                    if sh.has_table:
                        for row in sh.table.rows:
                            for cell in row.cells:
                                chunks.append(cell.text)
                if sl.has_notes_slide:
                    chunks.append(sl.notes_slide.notes_text_frame.text)
            full_txt = "\n".join(chunks)
            full_low = full_txt.lower()
            for b in banned_jargon:
                self.assertNotIn(b, full_txt, f"Forbidden jargon {b!r} found in {p.name}")
            for b in banned_ai:
                self.assertNotIn(b.lower(), full_low, f"Humanizer violation {b!r} found in {p.name}")
            if p == pp.WORKFLOW_SLIDES_VI_PPTX:
                self.assertIsNone(tram_pat.search(full_txt), f"Forbidden term 'trạm' found in {p.name}")
                for must in ("6 mã", "3 mã", "12 pcs", "100s", "340s", "194s", "127s", "10:45", "11:20", "10:42", "10:51", "2 × tact"):
                    self.assertIn(must, full_low, f"Missing key fact {must!r} in {p.name}")
                for wrong_hh in ("11:45", "12:45", "13:45", "14:45"):
                    self.assertNotIn(wrong_hh, full_txt, f"Stale AutoFill +1h time {wrong_hh!r} found in {p.name}")

        # Ensure SLIDES_VI_PPTX and HTML_V2 also stay free of 'trạm'
        prs_vi = Presentation(str(pp.SLIDES_VI_PPTX))
        vi_chunks = []
        for sl in prs_vi.slides:
            for sh in sl.shapes:
                if sh.has_text_frame:
                    vi_chunks.append(sh.text_frame.text)
                if sh.has_table:
                    for row in sh.table.rows:
                        for cell in row.cells:
                            vi_chunks.append(cell.text)
            if sl.has_notes_slide:
                vi_chunks.append(sl.notes_slide.notes_text_frame.text)
        self.assertIsNone(tram_pat.search("\n".join(vi_chunks)), f"Forbidden term 'trạm' found in {pp.SLIDES_VI_PPTX.name}")
        html_v2_txt = Path(HTML_V2).read_text(encoding="utf-8")
        html_v2_no_uri = re.sub(r"data:image/[^\"']+", "", html_v2_txt)
        self.assertIsNone(tram_pat.search(html_v2_no_uri), f"Forbidden term 'trạm' found in {Path(HTML_V2).name}")

    def test_ooxml_strict_row_and_cell_order(self):
        import xml.etree.ElementTree as ET
        from openpyxl.utils.cell import column_index_from_string, coordinate_from_string

        for x_path in (pp.EXCEL_SRC, pp.FILLED_COL_L_XLSX, pp.CLEAN_XLSX, pp.LINE_BOXES_BY_K_XLSX):
            self.assertTrue(x_path.exists(), f"Missing workbook: {x_path}")
            with zipfile.ZipFile(x_path, "r") as zf:
                self.assertIsNone(zf.testzip(), f"Corrupt ZIP entry in {x_path.name}")
                for nm in sorted(zf.namelist()):
                    if nm.startswith("xl/worksheets/sheet") and nm.endswith(".xml"):
                        root = ET.fromstring(zf.read(nm))
                        prev_r = 0
                        for row_el in root.iter():
                            if not row_el.tag.endswith("}row"):
                                continue
                            r_attr = row_el.attrib.get("r")
                            if r_attr is not None:
                                r_num = int(r_attr)
                                self.assertGreater(r_num, prev_r, f"{x_path.name}:{nm} row {r_num} out of order after {prev_r}")
                                prev_r = r_num
                            prev_col = 0
                            for c_el in row_el:
                                if not c_el.tag.endswith("}c"):
                                    continue
                                cref = c_el.attrib.get("r", "")
                                col_let, c_row = coordinate_from_string(cref)
                                col_idx = column_index_from_string(col_let)
                                if r_attr is not None:
                                    self.assertEqual(c_row, int(r_attr), f"{x_path.name}:{nm} cell {cref} in wrong row {r_attr}")
                                self.assertGreater(col_idx, prev_col, f"{x_path.name}:{nm} cell {cref} out of order in row {r_attr}")
                                prev_col = col_idx

    def test_excel_clean_wording_and_zero_dashes(self):
        banned_pats = (
            re.compile(r"\bth\b"),
            re.compile(r"30m/ph", re.I),
            re.compile(r"ngoài CC", re.I),
            re.compile(r"Ngoài Ori\b", re.I),
            re.compile(r"Ori\+", re.I),
            re.compile(r"\b4L\s", re.I),
            re.compile(r"\b1L\s", re.I),
        )
        wb = openpyxl.load_workbook(pp.EXCEL_SRC, data_only=True)
        ws_th = wb["Tổng hợp"]
        for r in range(26, 140):
            for c in range(7, 22):
                v = ws_th.cell(r, c).value
                if isinstance(v, str):
                    self.assertNotEqual(v.strip(), "—", f"Placeholder dash at Tổng hợp!{openpyxl.utils.get_column_letter(c)}{r}")
                    for pat in banned_pats:
                        self.assertIsNone(pat.search(v), f"Abbreviation {pat.pattern!r} in Tổng hợp!{openpyxl.utils.get_column_letter(c)}{r}: {v!r}")
        for r_hdr in (wb["Data"]["AB1"].value, wb["Data"]["AC1"].value, wb["Total纏め"]["K3"].value, wb["Total纏め"]["K4"].value):
            for pat in banned_pats:
                self.assertIsNone(pat.search(str(r_hdr or "")), f"Abbreviation {pat.pattern!r} in header: {r_hdr!r}")
        for r in range(1, 31):
            v = wb["điều kiện"].cell(r, 1).value
            if isinstance(v, str):
                for pat in banned_pats:
                    self.assertIsNone(pat.search(v), f"Abbreviation {pat.pattern!r} in điều kiện!A{r}: {v!r}")
        wb.close()

        wb_k = openpyxl.load_workbook(pp.LINE_BOXES_BY_K_XLSX, data_only=True)
        for sname in wb_k.sheetnames:
            ws = wb_k[sname]
            for row in ws.iter_rows(values_only=True):
                for v in row:
                    if isinstance(v, str):
                        self.assertNotEqual(v.strip(), "—", f"Placeholder dash in {pp.LINE_BOXES_BY_K_XLSX.name}:{sname}")
                        for pat in banned_pats:
                            self.assertIsNone(pat.search(v), f"Abbreviation {pat.pattern!r} in {sname}: {v!r}")
        wb_k.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
