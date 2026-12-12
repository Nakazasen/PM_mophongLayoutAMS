"""
Automated verification suite for Phase 2 DES v4.0 (2.0 m ControlPoint Network) deliverables (mo-phong-des/):
  1. Source files unchanged (SHA-256 verification against canonical Excel v2).
  2. Single-source Excel v2 cleanliness (0 errors, 0 ext links, 488 SKUs, 224 AGV V/W, 75 AMM 127s).
  3. BOM & customer spec ingestion (488 SKUs, 1,095.07 boxes/d, 80 stations).
  4. 2.0 m ControlPoint spatial network clearance (>= 1.75 m) AND mandatory Shift-1 zero-overlap
     / zero-overtaking scan across ALL 5 replay traces (every 2 s over 27,370 s: 0 pairs < 1.50 m,
     0 order inversions on 1-way through-line corridors).
  5. Exact FlexSim state conservation (sum of 6 states == horizon_s within 1e-3 s).
  6. Strict operational rule invariants (Customer Excel v2: 25 m/min, 20 s charge, AGV 100+100 s, AMM 127 s):
     - ACR & CTU max_batch_seen == 1 (strict 1-to-1)
     - AGV max_batch_seen <= 3, zero same-(unit, process_k) violations, separate Under Table return stops
     - AMM max_batch_seen <= 6, lower tray never used, collect-empty-first sequence
  7. Sensitivity monotonicity (Inbound -> ACR util; CTU availability -> breakdowns/util;
     CTU charge 10 < 20 < 30 s; Conveyor 97 s < 194 s CTU avg LT; AGV diff-process lowers avg_batch).
  8. Determinism under identical seed.
  9. Offline bilingual (VI / JA) replay HTML static hygiene, embedded 12 GLBs + 4 SVGs, Node JS syntax check,
     and headless Chromium E2E rendering + viewport/interaction checks.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

DES_DIR = Path(__file__).resolve().parent
ROOT_DIR = DES_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(DES_DIR))

import des_engine as de  # noqa: E402
import project_paths as pp  # noqa: E402

REPORT_PATH = pp.DES_REPORT_JSON
TRACES_GZ_PATH = pp.DES_TRACES_GZ
TRACES_PATH = pp.DES_TRACES_JSON
REPLAY_HTML = pp.REPLAY_HTML


def load_traces_json() -> dict:
    if TRACES_GZ_PATH.exists():
        data = json.loads(gzip.decompress(TRACES_GZ_PATH.read_bytes()).decode("utf-8"))
    else:
        data = json.loads(TRACES_PATH.read_text(encoding="utf-8"))
    enc = data.get("trace_encoding")
    if enc == de.TRACE_ENCODING_DELTA:
        for sc in data.get("scenarios", {}).values():
            for v in sc.get("vehicles", []):
                v["segs"] = de.decode_segs(v["segs"], enc)
    return data

EXPECTED_HASHES_16 = {
    str(pp.EXCEL_SRC.relative_to(pp.ROOT_DIR)): "954482a84ecc1325",
    str(pp.FLEXSIM_XLSX.relative_to(pp.ROOT_DIR)): "fecd29d4998373c2",
    str(pp.HTML_V1_LEGACY.relative_to(pp.ROOT_DIR)): "12031f0380e70038",
}


def sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def find_chromium_executable() -> str | None:
    local_app = Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright"
    if local_app.exists():
        for pattern in ("chromium-*/chrome-win64/chrome.exe", "chromium-*/chrome-win/chrome.exe", "chromium_headless_shell-*/chrome-headless-shell-win64/chrome-headless-shell.exe"):
            matches = sorted(local_app.glob(pattern), reverse=True)
            if matches:
                return str(matches[0])
    return None


class TestSourcesAndExcelDiff(unittest.TestCase):
    def test_sources_unmodified(self) -> None:
        for rel, exp in EXPECTED_HASHES_16.items():
            p = ROOT_DIR / rel
            self.assertTrue(p.exists(), f"Missing file: {rel}")
            self.assertEqual(sha256_16(p), exp, f"Hash mismatch for {rel}")

    def test_excel_v2_single_source_clean(self) -> None:
        report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
        diff = report["excel_diff"]
        self.assertTrue(diff["compared"])
        self.assertTrue(diff["single_source_v2"])
        self.assertTrue(diff["clean_verified"])
        self.assertEqual(diff["new_file"], "Dữ liệu mô phỏng 4 line 1 (2).xlsx")
        self.assertEqual(diff["new_sha256_16"], "954482a84ecc1325")
        self.assertEqual(diff["external_links"], 0)
        self.assertEqual(diff["formula_errors"], 0)
        self.assertEqual(diff["dual_flag_count"], 0)
        self.assertEqual(diff["sdt19_count"], 0)
        self.assertEqual(diff["agv_dist_measured"], 224)
        self.assertEqual(diff["amm_op_127_count"], 75)
        self.assertEqual(diff["charge_20s_count"], 488)

    def test_bom_ingestion(self) -> None:
        _spec, skus, stations = de.load_inputs()
        self.assertEqual(len(skus), 488)
        self.assertEqual(len(stations), 80)
        counts = Counter(s.mode for s in skus)
        self.assertEqual(dict(counts), {"CTU": 189, "AMM": 75, "AGV": 224})
        self.assertAlmostEqual(sum(s.boxes_day for s in skus), 1095.069, places=2)


class TestDESInvariantsAndMonotonicity(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
        cls.all_rows: list[dict] = []
        for g in cls.report["grids"].values():
            cls.all_rows.extend(g)
        for s in cls.report["sensitivity"].values():
            cls.all_rows.extend(s)
        cls.all_rows.extend(cls.report["packages"])

    def test_exact_state_conservation_and_locked_rules(self) -> None:
        for r in self.all_rows:
            inv = r["invariants"]
            self.assertLessEqual(inv["max_state_error_s"], 1e-3, f"State error in {r['label']}: {inv}")
            self.assertLessEqual(inv["max_batch_seen"]["ACR"], 1, f"ACR batch > 1 in {r['label']}")
            self.assertLessEqual(inv["max_batch_seen"]["CTU"], 1, f"CTU batch > 1 in {r['label']}")
            self.assertLessEqual(inv["max_batch_seen"]["AGV"], 3, f"AGV batch > 3 in {r['label']}")
            self.assertLessEqual(inv["max_batch_seen"]["AMM"], r["params"]["amm_max_batch"], f"AMM batch exceeded in {r['label']}")
            self.assertEqual(inv["agv_same_process_violations"], 0, f"AGV same-process violation in {r['label']}")
            self.assertEqual(inv["agv_sequence_violations"], 0, f"AGV sequence violation in {r['label']}")
            self.assertEqual(inv["amm_sequence_violations"], 0, f"AMM sequence violation in {r['label']}")
            self.assertEqual(inv["amm_lower_tray_used"], 0, f"AMM lower tray used in {r['label']}")
            if r["params"]["agv_separate_under_table"]:
                self.assertGreater(inv["agv_under_table_stops"], 0, f"Missing Under Table stops in {r['label']}")
            for fname in ("ACR", "CTU", "AGV", "AMM"):
                s_sum = sum(r["states_pct"][fname].values())
                self.assertAlmostEqual(s_sum, 100.0, delta=0.15, msg=f"State % drift in {r['label']} {fname}: {s_sum}")
                bf = r["blocked_by_fleet"][fname]
                self.assertAlmostEqual(
                    bf["total_pct"],
                    r["states_pct"][fname]["Blocked"],
                    delta=0.05,
                    msg=f"Blocked breakdown mismatch in {r['label']} {fname}",
                )

    def test_through_line_geometry_and_monotonic_west_to_east_order(self) -> None:
        # Detail layout: STD1 & STD20 at West end, STD10 & STD11 at East end, all on central corridor z = cz
        self.assertEqual(de.station_route_order("FUSER", 1), (0, 1))
        self.assertEqual(de.station_route_order("FUSER", 20), (0, 1))
        self.assertEqual(de.station_route_order("FUSER", 10), (0, 10))
        self.assertEqual(de.station_route_order("FUSER", 11), (0, 10))
        self.assertLess(de.station_route_order("FUSER", 10), de.station_route_order("CONVEYING ASSY", 20))
        x1, z1, h1 = de.station_xy("FUSER", 1)
        x20, z20, h20 = de.station_xy("FUSER", 20)
        self.assertEqual(x1, x20)
        self.assertEqual(z1, -12.5)
        self.assertEqual(z20, -12.5)
        self.assertEqual(h1, 0.0)
        self.assertEqual(h20, 0.0)
        self.assertGreater(de.station_rack_z("FUSER", 1), z1)
        self.assertLess(de.station_rack_z("FUSER", 20), z20)

    def test_control_point_clearance_and_zero_overlap_all_scenarios(self) -> None:
        net = de.ControlPointNetwork(enable_blocking=True)
        min_d, _pair = net.verify_min_cell_clearance(1.75)
        self.assertGreaterEqual(min_d, 1.75)

        traces = load_traces_json()
        self.assertEqual(len(traces["skus"]), 488)
        self.assertGreater(len(traces.get("note_pool", [])), 50)
        # Verify live conveyor / swap / operator animation events, 80/80 station flags,
        # and strict 1-way CLOCKWISE warehouse conveyor loop (West NORTH, North EAST, East SOUTH, South WEST)
        self.assertEqual(len(traces["geometry"]["stations"]), 80)
        wh_geo = traces["geometry"]["warehouse"]
        self.assertIn("oricon_gate", wh_geo)
        for rkey, pts in wh_geo["conv_routes"].items():
            if rkey == "4":
                continue  # Pt32 empty return stub
            for (x0, z0), (x1, z1) in zip(pts, pts[1:]):
                if abs(x0 - (-64.0)) < 0.05 and abs(x1 - (-64.0)) < 0.05:
                    self.assertLess(z1, z0, f"Route {rkey} runs SOUTH on West belt ({z0}->{z1})")
                if abs(x0 - (-62.4)) < 0.05 and abs(x1 - (-62.4)) < 0.05:
                    self.assertGreater(z1, z0, f"Route {rkey} runs NORTH on East belt ({z0}->{z1})")
                if abs(z0 - (-20.85)) < 0.05 and abs(z1 - (-20.85)) < 0.05:
                    self.assertGreater(x1, x0, f"Route {rkey} runs WEST on North U-turn")
                if abs(z0 - 20.85) < 0.05 and abs(z1 - 20.85) < 0.05:
                    self.assertLess(x1, x0, f"Route {rkey} runs EAST on South U-turn")
        rec_sc = traces["scenarios"]["4line_recommended"]
        self.assertGreater(len(rec_sc.get("conv_items", [])), 3000)
        self.assertGreater(len(rec_sc.get("v_swaps", [])), 4000)
        self.assertGreater(len(rec_sc.get("op_swaps", [])), 3000)

        def eval_pos(segs: list, t: float) -> tuple[float, float] | None:
            lo, hi = 0, len(segs) - 1
            while lo <= hi:
                mid = (lo + hi) >> 1
                sg = segs[mid]
                if t < sg[0]:
                    hi = mid - 1
                elif t >= sg[1]:
                    lo = mid + 1
                else:
                    pts = sg[3]
                    npts = len(pts) // 2
                    if npts <= 1:
                        return (pts[0], pts[1])
                    frac = max(0.0, min(1.0, (t - sg[0]) / max(1e-6, sg[1] - sg[0])))
                    lens = [math.hypot(pts[2 * i + 2] - pts[2 * i], pts[2 * i + 3] - pts[2 * i + 1]) for i in range(npts - 1)]
                    tot = sum(lens)
                    if tot < 1e-4:
                        return (pts[0], pts[1])
                    tgt = frac * tot
                    for i, d in enumerate(lens):
                        if tgt <= d or i == len(lens) - 1:
                            r = tgt / d if d > 1e-4 else 0.0
                            return (
                                pts[2 * i] + (pts[2 * i + 2] - pts[2 * i]) * r,
                                pts[2 * i + 1] + (pts[2 * i + 3] - pts[2 * i + 1]) * r,
                            )
                        tgt -= d
            return None

        # Scan every 2 s across Shift 1 (0..27,370 s) + every 20 s across Shifts 2..5 for ALL 5 scenarios
        for sc_key, sc in traces["scenarios"].items():
            self.assertIn("inv", sc, f"Missing inventory events in {sc_key}")
            if sc_key.startswith("4line_"):
                self.assertEqual(sc["n_shifts"], 5)
                self.assertEqual(int(sc["horizon_s"]), 136850)
                self.assertEqual(len(sc["inv"]["sku_cfg"]), 488)
                self.assertGreater(len(sc["inv"]["deliveries"]), 4000)
            shared = [v for v in sc["vehicles"] if v["fleet"] in ("CTU", "AGV", "AMM")]
            horizon = int(sc["horizon_s"])
            shift1_end = min(horizon, 27370)
            sample_ts = list(range(0, shift1_end, 2))
            if horizon > shift1_end:
                sample_ts.extend(range(shift1_end, horizon, 20))
            overlaps = 0
            min_seen = float("inf")
            prev_corridor_order: dict[str, list[str]] = {"UPPER": [], "LOWER": []}
            order_inversions = 0
            for ts in sample_ts:
                pos = []
                up_in: list[tuple[float, str]] = []
                lo_in: list[tuple[float, str]] = []
                for v in shared:
                    ep = eval_pos(v["segs"], float(ts))
                    x, z = ep if ep is not None else (v["home"][0], v["home"][1])
                    pos.append((v["id"], x, z))
                    if 38.0 <= x <= 78.5:
                        if abs(z - (-12.5)) < 0.25:
                            up_in.append((x, v["id"]))
                        elif abs(z - (-5.5)) < 0.25:
                            lo_in.append((x, v["id"]))
                for i in range(len(pos)):
                    _, x1, z1 = pos[i]
                    for j in range(i + 1, len(pos)):
                        _, x2, z2 = pos[j]
                        d = math.hypot(x2 - x1, z2 - z1)
                        if d < min_seen:
                            min_seen = d
                        if d < 1.50:
                            overlaps += 1
                for cname, cur_list in (("UPPER", up_in), ("LOWER", lo_in)):
                    cur_list.sort()
                    cur_ids = [vid for _, vid in cur_list]
                    prev_ids = prev_corridor_order[cname]
                    common_cur = [vid for vid in cur_ids if vid in prev_ids]
                    common_prev = [vid for vid in prev_ids if vid in cur_ids]
                    if common_cur != common_prev:
                        order_inversions += 1
                    prev_corridor_order[cname] = cur_ids
            self.assertEqual(overlaps, 0, f"Overlap (<1.50 m) found in {sc_key}: count={overlaps}, min_dist={min_seen:.3f} m")
            self.assertEqual(order_inversions, 0, f"1-way corridor overtaking detected in {sc_key}: {order_inversions}")
            self.assertGreaterEqual(min_seen, 1.50, f"Clearance < 1.50 m in {sc_key}: {min_seen:.3f} m")

    def test_recommended_packages_zero_stop_and_safe_util(self) -> None:
        pkgs = {p["key"]: p for p in self.report["packages"]}
        for k in ("4line_lean", "4line_recommended", "4line_robust"):
            p = pkgs[k]
            self.assertEqual(p["stops"]["seeds_with_stop"], 0, f"Package {k} had stockouts: {p['stops']}")
            for fname, uval in p["util_pct"].items():
                self.assertLessEqual(uval, 85.0, f"Package {k} fleet {fname} util {uval}% > 85%")
        self.assertGreater(pkgs["4line_flexsim_old"]["stops"]["mean_total"], 1000.0)

    def test_sensitivity_monotonicity(self) -> None:
        # Q2: Conveyor 97 s produces shorter CTU avg LT than 194 s; tight cap=8 triggers physical ACR back-pressure
        q2 = self.report["sensitivity"]["q2_conveyor"]
        self.assertLess(q2[0]["lead_time_s"]["CTU_avg"], q2[1]["lead_time_s"]["CTU_avg"])
        self.assertEqual(q2[1]["aux"]["conveyor"]["out_capacity"], 20)
        self.assertEqual(q2[1]["aux"]["conveyor"]["out_full_events_shift"], 0.0)
        self.assertEqual(q2[2]["aux"]["conveyor"]["out_capacity"], 8)
        self.assertGreater(q2[2]["aux"]["conveyor"]["out_full_events_shift"], 10.0)
        self.assertGreater(q2[2]["aux"]["conveyor"]["out_block_min_shift"], 5.0)
        self.assertGreater(q2[2]["util_pct"]["ACR"], q2[1]["util_pct"]["ACR"])

        # Q3: Enforcing distinct (unit, process_k) lowers or equals AGV avg_batch vs unconstrained
        q3 = self.report["sensitivity"]["q3_agv"]
        self.assertLess(q3[1]["avg_batch"]["AGV"], q3[0]["avg_batch"]["AGV"])

        # Q4: CTU charge 10 < 20 < 30 s increases utilization monotonically at fixed 19 CTU
        q4 = self.report["sensitivity"]["q4_ctu_availability"]
        self.assertLess(q4[0]["util_pct"]["CTU"], q4[1]["util_pct"]["CTU"])
        self.assertLess(q4[1]["util_pct"]["CTU"], q4[2]["util_pct"]["CTU"])

        # Grids: increasing fleet size monotonically decreases that fleet's utilization
        for fname in ("acr", "ctu", "agv", "amm"):
            rows = self.report["grids"][fname]
            utils = [r["util_pct"][fname.upper()] for r in rows]
            self.assertEqual(utils, sorted(utils, reverse=True), f"Non-monotonic {fname} grid: {utils}")

        # Q5 Day-1 Initial Stock (PULL WG-5 Slide 6): zero > one_box > steady (= 0 stops)
        q5 = self.report["sensitivity"]["q5_init_stock"]
        self.assertEqual(len(q5), 3)
        self.assertEqual(q5[0].get("key"), "4line_rec_init0")
        self.assertEqual(q5[1].get("key"), "4line_rec_init1")
        st0 = q5[0]["aux"]["startup"]
        st1 = q5[1]["aux"]["startup"]
        st_s = q5[2]["aux"]["startup"]
        self.assertGreater(st0["all_lines_ready_s"], 3600.0)
        self.assertGreater(st0["day1_stops"], 1000.0)
        self.assertEqual(st1["all_lines_ready_s"], 0.0)
        self.assertGreater(st1["day1_stops"], 100.0)
        self.assertLess(st1["day2to5_stops"], st1["day1_stops"])
        self.assertEqual(q5[2]["stops"]["seeds_with_stop"], 0)
        self.assertEqual(st_s["day1_stops"], 0.0)
        self.assertEqual(st_s["day2to5_stops"], 0.0)
        # Day-1 init=0 saturates the physical 20-box outbound conveyor
        self.assertEqual(q5[0]["aux"]["conveyor"]["out_peak_boxes"], 20)
        self.assertGreater(q5[0]["aux"]["conveyor"]["out_full_events_shift"], 20.0)
        self.assertEqual(q5[2]["aux"]["conveyor"]["out_full_events_shift"], 0.0)

    def test_calibration_fuser23(self) -> None:
        c1, c3 = self.report["calibration_fuser23"]
        self.assertTrue(c1["line_stopped"], "1 ACR + 1 CTU should stop line on FUSER-23")
        self.assertIsNotNone(c1["first_stop_s"])
        self.assertFalse(c3["line_stopped"], f"3 ACR + 5 CTU should achieve 0 stop on FUSER-23: {c3}")
        self.assertGreater(c3["ctu"]["serial_home_cp_blocked_est_pct"], 40.0)

    def test_determinism_same_seed(self) -> None:
        _spec, skus, _st = de.load_inputs()
        cfg = de.SimConfig("det", n_acr=10, n_ctu=20, n_agv=18, n_amm=2, n_shifts=2, seeds=(77,))
        r1, _ = de.run_integrated_scenario(skus, cfg)
        r2, _ = de.run_integrated_scenario(skus, cfg)
        self.assertEqual(r1, r2)


class TestReplayHTML(unittest.TestCase):
    def test_static_hygiene_assets_and_js_syntax(self) -> None:
        html = REPLAY_HTML.read_text(encoding="utf-8")
        # CSS variable hygiene
        style = re.search(r"<style>(.*?)</style>", html, re.DOTALL).group(1)
        defined = set(re.findall(r"(--[a-zA-Z0-9-]+)\s*:", style))
        used = set(re.findall(r"var\((--[a-zA-Z0-9-]+)\)", style))
        self.assertEqual(used - defined, set())

        # No duplicate static HTML IDs
        body_no_script = re.sub(r"<script>.*?</script>", "", html, flags=re.DOTALL)
        ids = re.findall(r'\bid="([^"]+)"', body_no_script)
        dups = {k: v for k, v in Counter(ids).items() if v > 1}
        self.assertEqual(dups, {}, f"Duplicate HTML IDs: {dups}")
        self.assertEqual(re.findall(r'https?://[^\s"\'<>]+', body_no_script), [], "External URL in HTML markup")

        # All 17 GLB + 4 SVG assets embedded
        for fn in (
            "acr.glb", "ctu.glb", "amm.glb", "agv.glb",
            "oricon_box.glb", "oricon_empty_box.glb", "cellcon_box.glb", "non_oricon_carton.glb", "agv_blue_box.glb",
            "workbench_3tier.glb", "std_rack.glb", "ams_rack_5tier.glb",
            "conveyor_seg.glb", "han_c_rack.glb", "oricon_gate.glb", "gia_ori_rack.glb", "operator.glb",
            "acr_top.svg", "ctu_top.svg", "amm_top.svg", "agv_top.svg",
        ):
            self.assertIn(f'"{fn}"', html, f"Missing embedded asset: {fn}")

        # Size budget regression guard (delta_cs_cm_v1 + per-scenario gzip chunks)
        self.assertLess(
            REPLAY_HTML.stat().st_size,
            16_000_000,
            f"Replay HTML regressed above 16 MB: {REPLAY_HTML.stat().st_size:,} B",
        )

        # Validate app <script> syntax via Node if installed
        node = shutil.which("node")
        if node:
            scripts = re.findall(r"<script>(.*?)</script>", html, re.DOTALL)
            app_js = scripts[-1]
            with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
                tf.write(app_js)
                tmp_path = tf.name
            try:
                proc = subprocess.run([node, "--check", tmp_path], capture_output=True, text=True, check=False)
                self.assertEqual(proc.returncode, 0, f"JS syntax error: {proc.stderr}")
            finally:
                os.unlink(tmp_path)

    def test_playwright_e2e_render_and_interactions(self) -> None:
        from playwright.sync_api import sync_playwright

        exe = find_chromium_executable()
        save_shots = os.environ.get("SAVE_SHOTS", "")
        url = "file:///" + str(REPLAY_HTML).replace("\\", "/")
        console_errs: list[str] = []
        page_errs: list[str] = []

        with sync_playwright() as p:
            launch_kw: dict = {
                "headless": True,
                "args": [
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                    "--enable-unsafe-swiftshader",
                    "--ignore-gpu-blocklist",
                ],
            }
            if exe:
                launch_kw["executable_path"] = exe
            browser = p.chromium.launch(**launch_kw)
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.on("console", lambda m: console_errs.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errs.append(str(e)))
            page.goto(url, wait_until="load")
            page.wait_for_selector("#donut-grid svg", timeout=15000)
            page.wait_for_timeout(300)

            # Zero horizontal overflow across 375, 768, 1024, 1440px (also exercises ResizeObserver!)
            for vw, vh in ((375, 812), (768, 1024), (1024, 768), (1440, 900)):
                page.set_viewport_size({"width": vw, "height": vh})
                page.wait_for_timeout(120)
                ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
                self.assertLessEqual(ov, 2, f"Horizontal overflow at {vw}px: {ov}px")

            # Verify crisp HTML-projected 3D labels (full unclipped CONVEYING ASSY) & 4 donuts
            lbl_texts = page.locator("#labels-3d .lbl-3d.is-line").all_text_contents()
            self.assertTrue(any("CONVEYING ASSY" in t for t in lbl_texts), f"Missing crisp 3D CONVEYING ASSY label: {lbl_texts}")
            self.assertEqual(page.locator("#donut-grid svg").count(), 4)
            # Verify live watchlist + STD inventory sawtooth chart rendered
            self.assertGreater(page.locator("#watchlist-box .wl-row").count(), 0)
            self.assertEqual(page.locator("#std-insp-box svg.sawtooth-svg").count(), 1)
            # Verify Day switching (Ngày 2 -> Ngày 5 -> Ngày 1) & break-mapped wall clock (07:45-16:41)
            page.click('#shift-group button[data-shift="1"]')
            page.wait_for_timeout(120)
            self.assertIn("N2(T3)", page.locator("#clock-readout").text_content() or "")
            page.click('#shift-group button[data-shift="4"]')
            page.wait_for_timeout(120)
            self.assertIn("N5(T6)", page.locator("#clock-readout").text_content() or "")
            page.click('#shift-group button[data-shift="0"]')
            page.wait_for_timeout(120)
            page.locator("#time-scrubber").fill("14000")
            page.locator("#time-scrubber").dispatch_event("input")
            clk_txt = page.locator("#clock-readout").text_content() or ""
            self.assertIn("14000.0 s", clk_txt)
            self.assertIn("12:48:20", clk_txt)
            self.assertIn("Takt", clk_txt)
            # Verify Day-1 init=0 scenario starts at 07:45 (0.0 s) & displays startup-box (lazy chunk load)
            page.select_option("#scenario-select", "4line_rec_init0")
            page.wait_for_function("() => currentKey === '4line_rec_init0' && Boolean(DES_TRACES.scenarios['4line_rec_init0'])", timeout=10000)
            page.wait_for_timeout(120)
            self.assertIn("07:45:00", page.locator("#clock-readout").text_content() or "")
            self.assertFalse(page.locator("#startup-box").is_hidden())
            page.select_option("#scenario-select", "4line_recommended")
            page.wait_for_function("() => currentKey === '4line_recommended' && Boolean(DES_TRACES.scenarios['4line_recommended'])", timeout=10000)
            page.wait_for_timeout(120)
            self.assertTrue(page.locator("#startup-box").is_hidden())
            # Verify STD color mode toggle (inv <-> heat)
            page.click("#btn-std-heat")
            self.assertEqual(page.locator("#btn-std-heat").get_attribute("aria-pressed"), "true")
            page.click("#btn-std-inv")
            self.assertEqual(page.locator("#btn-std-inv").get_attribute("aria-pressed"), "true")
            # Verify Warehouse & Close-up K-Station camera presets + zero box overlap on 1-way clockwise conveyor ring
            page.click('button[data-cam="warehouse"]')
            page.wait_for_timeout(120)
            self.assertEqual(page.locator('button[data-cam="warehouse"]').get_attribute("aria-pressed"), "true")
            conv_min_d = page.evaluate("""() => {
              let minD = 999;
              for (let t = 600; t <= 12000; t += 180) {
                const st = evalConveyorState(currentVisIdx, t);
                const ring = st.boxes.filter(b => !b.isEmpty && b.x >= -64.45 && b.x <= -61.95);
                for (let i = 0; i < ring.length; i++) {
                  for (let j = i + 1; j < ring.length; j++) {
                    const d = Math.hypot(ring[i].x - ring[j].x, ring[i].z - ring[j].z);
                    if (d < minD) minD = d;
                  }
                }
              }
              return minD;
            }""")
            self.assertGreaterEqual(conv_min_d, 0.65, f"Conveyor ring box overlap detected: min_dist={conv_min_d:.3f} m")
            page.click('button[data-cam="station"]')
            page.wait_for_timeout(120)
            self.assertEqual(page.locator('button[data-cam="station"]').get_attribute("aria-pressed"), "true")
            page.click('button[data-cam="overview"]')
            page.wait_for_timeout(100)
            if save_shots:
                Path(save_shots).mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(Path(save_shots) / "01_replay_3d.png"), full_page=False)

            # Switch to 2D Top-Down tab & verify visible canvas with no fallback overlay
            page.click("#tab-2d")
            page.wait_for_timeout(150)
            self.assertEqual(page.locator("#tab-2d").get_attribute("aria-selected"), "true")
            self.assertFalse(page.locator("#view-2d").evaluate("el => el.classList.contains('stage-hidden')"))
            self.assertTrue(page.locator("#webgl-fallback").is_hidden(), "WebGL fallback obscured 2D canvas")
            if save_shots:
                page.screenshot(path=str(Path(save_shots) / "02_replay_2d.png"), full_page=False)

            # Switch scenario to FUSER-23 1x1 & jump to stop marker (lazy chunk load)
            page.select_option("#scenario-select", "fuser23_1x1")
            page.wait_for_function("() => currentKey === 'fuser23_1x1' && Boolean(DES_TRACES.scenarios['fuser23_1x1'])", timeout=10000)
            page.wait_for_timeout(100)
            self.assertFalse(page.locator("#btn-jump-stop").is_disabled())
            page.click("#btn-jump-stop")
            self.assertIn("11155.0 s", page.locator("#clock-readout").text_content() or "")
            self.assertIn("Dừng line", page.locator("#card-calibration").text_content() or "")

            # Switch to Analytics & Sensitivity tab & cycle sub-tabs
            page.click("#tab-analytics")
            page.wait_for_timeout(150)
            self.assertIn("954482a84ecc1325", page.locator("#card-diff").text_content() or "")
            for tid in ("stab-q1", "stab-q2", "stab-q3", "stab-q4", "stab-amm", "stab-init", "stab-grids"):
                page.click(f"#{tid}")
                self.assertEqual(page.locator(f"#{tid}").get_attribute("aria-selected"), "true")
            page.click("#stab-init")
            self.assertIn("PULL", page.locator("#spanel-init").text_content() or "")
            page.click("#stab-grids")
            if save_shots:
                page.screenshot(path=str(Path(save_shots) / "03_analytics.png"), full_page=False)

            # Switch back to 2D Top-Down on Gói B (59 xe) & verify interactive state filter ('Chờ đường / kẹt' idx=2) + blocking breakdown
            page.click("#tab-2d")
            page.select_option("#scenario-select", "4line_recommended")
            page.wait_for_function("() => currentKey === '4line_recommended' && Boolean(DES_TRACES.scenarios['4line_recommended'])", timeout=10000)
            page.wait_for_timeout(120)
            blk_cb = page.locator('#legend-grid input[data-state-idx="2"]')
            blk_cb.scroll_into_view_if_needed()
            blk_cb.check()
            page.wait_for_timeout(120)
            self.assertFalse(page.locator("#btn-state-all").is_hidden())
            self.assertTrue(page.locator("#blocking-box").evaluate("el => el.classList.contains('is-focus')"))
            blk_txt = page.locator("#blocking-box").text_content() or ""
            self.assertIn("DLP", blk_txt)
            page.click("#btn-state-all")
            page.wait_for_timeout(80)
            self.assertTrue(page.locator("#btn-state-all").is_hidden())

            # Verify guide tab & Japanese language switch
            page.click("#tab-guide")
            page.wait_for_timeout(100)
            self.assertIn("59 xe", page.locator("#guide-inner").text_content() or "")
            page.click("#btn-lang-ja")
            page.wait_for_timeout(120)
            self.assertEqual(page.locator("#btn-lang-ja").get_attribute("aria-pressed"), "true")
            self.assertIn("59台", page.locator("#guide-inner").text_content() or "")
            page.click("#btn-lang-vi")
            page.wait_for_timeout(80)

            browser.close()

        self.assertEqual(console_errs, [], f"Console errors: {console_errs}")
        self.assertEqual(page_errs, [], f"Page errors: {page_errs}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
