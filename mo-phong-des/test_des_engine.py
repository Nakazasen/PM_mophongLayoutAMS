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

import base64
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
import domain_rules as dr  # noqa: E402
import project_paths as pp  # noqa: E402

REPORT_PATH = pp.DES_REPORT_JSON
TRACES_GZ_PATH = pp.DES_TRACES_GZ
TRACES_PATH = pp.DES_TRACES_JSON
REPLAY_HTML = pp.REPLAY_HTML


_TRACES_CACHE: dict | None = None


def load_traces_json() -> dict:
    global _TRACES_CACHE
    if _TRACES_CACHE is not None:
        return _TRACES_CACHE
    if TRACES_GZ_PATH.exists():
        with gzip.open(TRACES_GZ_PATH, "rt", encoding="utf-8") as fh:
            data = json.load(fh)
    else:
        with TRACES_PATH.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    enc = data.get("trace_encoding")
    if enc == de.TRACE_ENCODING_DELTA:
        for sc in data.get("scenarios", {}).values():
            for v in sc.get("vehicles", []):
                v["segs"] = de.decode_segs(v["segs"], enc)
    _TRACES_CACHE = data
    return data

EXPECTED_HASHES_16 = {
    str(pp.EXCEL_SRC.relative_to(pp.ROOT_DIR)): "58fd0720b39bcaf3",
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
        self.assertEqual(diff["new_sha256_16"], "58fd0720b39bcaf3")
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
            self.assertEqual(inv.get("agv_cross_corridor_violations", 0), 0, f"AGV cross-corridor violation in {r['label']}")
            self.assertEqual(inv.get("amm_cross_corridor_violations", 0), 0, f"AMM cross-corridor violation in {r['label']}")
            if r["params"].get("agv_instant_batch"):
                self.assertEqual(
                    r["blocked_by_fleet"]["AGV"]["batch_wait_pct"],
                    0.0,
                    f"Instantaneous AGV must have 0% AGV_BATCH_WAIT in {r['label']}",
                )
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
        min_d, _pair = net.verify_min_cell_clearance(1.75, 1.55)
        self.assertGreaterEqual(min_d, 1.55)

        traces = load_traces_json()
        self.assertEqual(len(traces["skus"]), 488)
        self.assertGreater(len(traces.get("note_pool", [])), 50)
        # Verify live conveyor / swap / operator animation events, 80/80 station flags,
        # and strict 1-way CLOCKWISE warehouse conveyor loop (West NORTH, North EAST, East SOUTH, South WEST)
        # where Outbound stops strictly at Pt1 Exit (Z <= +4.0, never passes South of Pt1) and Inbound uses green lids
        self.assertEqual(len(traces["geometry"]["stations"]), 80)
        wh_geo = traces["geometry"]["warehouse"]
        self.assertIn("oricon_gate", wh_geo)
        for rkey, pts in wh_geo["conv_routes"].items():
            if rkey == "4":
                continue  # Pt32 empty return stub
            is_oricon_outbound = rkey in ("0", "1")
            is_hancon_direct = rkey == "5"
            for (x0, z0), (x1, z1) in zip(pts, pts[1:]):
                if abs(x0 - (-64.0)) < 0.05 and abs(x1 - (-64.0)) < 0.05:
                    self.assertLess(z1, z0, f"Route {rkey} runs SOUTH on West belt ({z0}->{z1})")
                if abs(x0 - (-62.4)) < 0.05 and abs(x1 - (-62.4)) < 0.05:
                    self.assertGreater(z1, z0, f"Route {rkey} runs NORTH on East belt ({z0}->{z1})")
                    if is_oricon_outbound:
                        self.assertLessEqual(max(z0, z1), 4.05, f"Oricon outbound route {rkey} overshot Pt1 Exit ({z0}->{z1})")
                    elif is_hancon_direct:
                        self.assertLessEqual(max(z0, z1), 18.0, f"HAN-CON direct route {rkey} overshot HAN_C棚 ({z0}->{z1})")
                if abs(z0 - (-20.85)) < 0.05 and abs(z1 - (-20.85)) < 0.05:
                    self.assertGreater(x1, x0, f"Route {rkey} runs WEST on North U-turn")
                if abs(z0 - 20.85) < 0.05 and abs(z1 - 20.85) < 0.05:
                    self.assertLess(x1, x0, f"Route {rkey} runs EAST on South U-turn")
            if is_hancon_direct:
                self.assertAlmostEqual(pts[-1][1], de.HANC_RACK_XY[1], delta=0.5, msg="HAN-CON direct route must reach HAN_C棚")
        rec_sc = traces["scenarios"]["4line_recommended"]
        self.assertGreater(len(rec_sc.get("conv_items", [])), 3000)
        self.assertGreater(len(rec_sc.get("v_swaps", [])), 4000)
        self.assertGreater(len(rec_sc.get("op_swaps", [])), 3000)

        def eval_pos(v_obj: dict, t: float) -> tuple[float, float]:
            segs = v_obj["segs"]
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
            if v_obj["fleet"] in ("CTU", "AGV", "AMM") and segs and lo > 0:
                lp = segs[lo - 1][3]
                return (lp[-2], lp[-1])
            return (v_obj["home"][0], v_obj["home"][1])

        note_pool = traces.get("note_pool", [])

        # Scan every 2 s across Shift 1 (0..27,370 s) + every 20 s across Shifts 2..5 for ALL scenarios
        for sc_key, sc in traces["scenarios"].items():
            self.assertIn("inv", sc, f"Missing inventory events in {sc_key}")
            if sc_key.startswith("4line_"):
                self.assertEqual(sc["n_shifts"], 5)
                self.assertEqual(int(sc["horizon_s"]), 136850)
                self.assertEqual(len(sc["inv"]["sku_cfg"]), 488)
                self.assertGreater(len(sc["inv"]["deliveries"]), 4000)
            shared = [v for v in sc["vehicles"] if v["fleet"] in ("CTU", "AGV", "AMM")]
            # Verify strict continuous motion (0 depot teleport) & sequential FIFO bay shifting for CTU, AGV, and AMM
            depot_shifts = {"CTU": 0, "AGV": 0, "AMM": 0}
            depot_entries = {"CTU": 0, "AGV": 0, "AMM": 0}
            for v in shared:
                fl = v["fleet"]
                if fl not in ("CTU", "AGV", "AMM"):
                    continue
                px, pz = v["home"][0], v["home"][1]
                for sg in v["segs"]:
                    pts = sg[3]
                    jump = math.hypot(pts[0] - px, pts[1] - pz)
                    self.assertLessEqual(
                        jump, 0.25,
                        f"Depot teleport detected for {v['id']} in {sc_key}: {jump:.2f} m ({px},{pz})->({pts[0]},{pts[1]})",
                    )
                    px, pz = pts[-2], pts[-1]
                    nt_val = sg[6]
                    nt_txt = note_pool[nt_val] if isinstance(nt_val, int) and 0 <= nt_val < len(note_pool) else str(nt_val)
                    if "dồn hàng bãi" in nt_txt:
                        depot_shifts[fl] += 1
                    elif "→Bãi chờ" in nt_txt:
                        depot_entries[fl] += 1
            if sc_key.startswith("4line_"):
                self.assertGreater(depot_entries["CTU"], 500, f"CTU must physically re-enter FIFO depot in {sc_key}")
                self.assertGreater(depot_shifts["CTU"], 500, f"CTU must sequentially advance in FIFO depot in {sc_key}")
                self.assertGreater(depot_entries["AGV"], 100, f"AGV must physically re-enter FIFO depot in {sc_key}")
                self.assertGreater(depot_shifts["AGV"], 100, f"AGV must sequentially advance in FIFO depot in {sc_key}")
                self.assertGreater(depot_entries["AMM"], 50, f"AMM must physically re-enter FIFO depot in {sc_key}")
                self.assertGreater(depot_shifts["AMM"], 50, f"AMM must sequentially advance in FIFO depot in {sc_key}")
            elif sc_key.startswith("fuser_only_"):
                self.assertGreater(depot_entries["AMM"], 10, f"AMM must physically re-enter FIFO depot in {sc_key}")
                self.assertGreater(depot_shifts["AMM"], 10, f"AMM must sequentially advance in FIFO depot in {sc_key}")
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
                    x, z = eval_pos(v, float(ts))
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

    def test_acr_left_hand_only_zero_rack_crossing_and_zero_overlap(self) -> None:
        traces = load_traces_json()
        wh_geo = traces["geometry"]["warehouse"]
        racks = wh_geo["ams_racks"]
        pillars = wh_geo.get("ams_pillars", [])
        note_pool = traces.get("note_pool", [])
        # Exact Total layout.2: 8 continuous cols in B3 + 6 continuous + 2 split pairs around B2 pillars = 18 segments
        self.assertEqual(len(racks), 18)
        self.assertEqual(len(pillars), 3)
        # Verify 2 on-line ACR charging points exported beside West conveyor (Block 3 & Block 2)
        acr_chgs = [cp for cp in traces["geometry"].get("charging_points", []) if cp.get("fleet") == "ACR"]
        self.assertEqual(len(acr_chgs), 2)
        tracks = traces["geometry"]["tracks"]
        for bkey in ("b2", "b3"):
            for suffix in ("north", "south", "east_hwy"):
                self.assertIn(f"acr_{bkey}_{suffix}", tracks)
            # Total layout.2 exact 11 vertical lines: ZERO extra exp_n or exp_w bypass tracks!
            self.assertNotIn(f"acr_{bkey}_exp_n", tracks)
            self.assertNotIn(f"acr_{bkey}_exp_w", tracks)
            for l_i in range(10):
                self.assertIn(f"acr_{bkey}_lane_{l_i}", tracks)

        def seg_hits_rack(x0: float, z0: float, x1: float, z1: float) -> bool:
            for rk in racks:
                rx0, rx1 = rk["x"] - rk["w"] / 2 + 0.05, rk["x"] + rk["w"] / 2 - 0.05
                rz0, rz1 = rk["z"] - rk["d"] / 2 + 0.05, rk["z"] + rk["d"] / 2 - 0.05
                if max(x0, x1) < rx0 or min(x0, x1) > rx1 or max(z0, z1) < rz0 or min(z0, z1) > rz1:
                    continue
                for s in range(11):
                    t_f = s / 10.0
                    px = x0 + (x1 - x0) * t_f
                    pz = z0 + (z1 - z0) * t_f
                    if rx0 < px < rx1 and rz0 < pz < rz1:
                        return True
            return False

        def pos_at(segs: list, home: list[float], t: float) -> tuple[float, float]:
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
                    if len(pts) <= 2:
                        return (pts[0], pts[1])
                    frac = max(0.0, min(1.0, (t - sg[0]) / max(1e-6, sg[1] - sg[0])))
                    lens = [math.hypot(pts[2 * i + 2] - pts[2 * i], pts[2 * i + 3] - pts[2 * i + 1]) for i in range(len(pts) // 2 - 1)]
                    tot = sum(lens)
                    if tot < 1e-4:
                        return (pts[0], pts[1])
                    tgt = frac * tot
                    for i, d in enumerate(lens):
                        if tgt <= d or i == len(lens) - 1:
                            r = tgt / d if d > 1e-4 else 0.0
                            return (pts[2 * i] + (pts[2 * i + 2] - pts[2 * i]) * r, pts[2 * i + 1] + (pts[2 * i + 3] - pts[2 * i + 1]) * r)
                        tgt -= d
            return (home[0], home[1])

        for sc_key, sc in traces["scenarios"].items():
            acrs = [v for v in sc["vehicles"] if v["fleet"] == "ACR"]
            self.assertGreater(len(acrs), 0)
            rack_hits = 0
            diag_steps = 0
            rh_violations = 0
            rh_checked = 0
            hwy_dir_violations = 0
            r8_front_ops = 0
            turn_ns_ops = 0
            turn_sn_ops = 0
            turns_in_rack = 0
            acr_charge_events = 0
            for v in acrs:
                segs = v["segs"]
                for si, sg in enumerate(segs):
                    pts = sg[3]
                    npts = len(pts) // 2
                    for k in range(npts - 1):
                        x0, z0, x1, z1 = pts[2 * k], pts[2 * k + 1], pts[2 * k + 2], pts[2 * k + 3]
                        if abs(x1 - x0) > 0.05 and abs(z1 - z0) > 0.05:
                            diag_steps += 1
                        if seg_hits_rack(x0, z0, x1, z1):
                            rack_hits += 1
                        # Verify factory-exact Total layout.2 1-way highway directions inside active blocks:
                        # Conveyor-side E strictly SOUTH, wide-center transit L4 & far-East L9 strictly NORTH (never turn around!)
                        in_active_blk = abs(z0) <= 22.0 and abs(z1) <= 22.0
                        if in_active_blk and abs(x0 - de.AMS_EAST_HWY_X) < 0.08 and abs(x1 - de.AMS_EAST_HWY_X) < 0.08 and abs(z1 - z0) > 0.05:
                            if z1 < z0:
                                hwy_dir_violations += 1
                        if in_active_blk and abs(x0 - de.AMS_LANE_XS[4]) < 0.08 and abs(x1 - de.AMS_LANE_XS[4]) < 0.08 and abs(z1 - z0) > 0.05:
                            if z1 > z0:
                                hwy_dir_violations += 1
                        if in_active_blk and abs(x0 - de.AMS_LANE_XS[9]) < 0.08 and abs(x1 - de.AMS_LANE_XS[9]) < 0.08 and abs(z1 - z0) > 0.05:
                            if z1 > z0:
                                hwy_dir_violations += 1
                    raw_note_cur = sg[6]
                    note_cur = note_pool[raw_note_cur] if isinstance(raw_note_cur, int) and raw_note_cur < len(note_pool) else str(raw_note_cur)
                    if note_cur == "Turn 180° N→S":
                        turn_ns_ops += 1
                        if 1.80 < abs(pts[1]) < 20.50:
                            turns_in_rack += 1
                    elif note_cur == "Turn 180° S→N":
                        turn_sn_ops += 1
                        if 1.80 < abs(pts[1]) < 20.50:
                            turns_in_rack += 1
                    if sg[2] == 4:
                        acr_charge_events += 1
                    if sg[2] == 3 and si > 0:
                        px = pts[0]
                        prev_raw = segs[si - 1][6]
                        prev_note = note_pool[prev_raw] if isinstance(prev_raw, int) and prev_raw < len(note_pool) else str(prev_raw)
                        if prev_note == "Turn 180° N→S":
                            prev_dir = (0.0, 1.0)  # Explicitly rotated 180° to face SOUTH
                        else:
                            prev_dir = None
                            for pj in range(si - 1, -1, -1):
                                pp_pts = segs[pj][3]
                                if len(pp_pts) >= 4:
                                    dx = pp_pts[-2] - pp_pts[-4]
                                    dz = pp_pts[-1] - pp_pts[-3]
                                    if abs(dx) + abs(dz) > 0.05:
                                        prev_dir = (dx, dz)
                                        break
                        if prev_dir is not None:
                            _dx, dz = prev_dir
                            rh_checked += 1
                            if abs(px - de.AMS_EAST_HWY_X) < 0.1 and abs(pts[1]) < 20.5:
                                # Conveyor-side lane E runs strictly SOUTH (dz > 0) -> LEFT fork faces +X East onto conveyor!
                                if not (dz > 0.1):
                                    rh_violations += 1
                            else:
                                m_rack = re.search(r"\bR(\d+)\b", note_cur)
                                if m_rack:
                                    r_num = int(m_rack.group(1))
                                    rx = de.AMS_RACK_XS[r_num - 1]
                                    if r_num == 8 and abs(px - de.AMS_LANE_XS[9]) < 0.1:
                                        r8_front_ops += 1
                                    # Strictly LEFT-HAND-ONLY ACR:
                                    #   Target rack WEST of lane (rx < px, LEFT side from viewer): must head NORTH (dz < -0.1, 1 pass!)
                                    #   Target rack EAST of lane (rx > px, RIGHT side from viewer): must head SOUTH (dz > 0.1, Pass 2 after 180° turn!)
                                    if rx < px and not (dz < -0.1):
                                        rh_violations += 1
                                    elif rx > px and not (dz > 0.1):
                                        rh_violations += 1
            self.assertEqual(rack_hits, 0, f"ACR crossed rack interior in {sc_key}: {rack_hits}")
            self.assertEqual(diag_steps, 0, f"ACR diagonal travel in {sc_key}: {diag_steps}")
            self.assertEqual(hwy_dir_violations, 0, f"ACR highway direction violation in {sc_key}: {hwy_dir_violations}")
            self.assertGreater(rh_checked, 10, f"Too few ACR LoadUnload checks in {sc_key}")
            self.assertEqual(rh_violations, 0, f"ACR left-hand-only violation in {sc_key}: {rh_violations}/{rh_checked}")
            if sc_key.startswith("4line_"):
                self.assertGreater(r8_front_ops, 5, f"Rack 8 East face (Lane 9, 1-pass NORTH) never served in {sc_key}")
                self.assertGreater(turn_ns_ops, 20, f"West-face 180° N->S turnarounds never executed in {sc_key}")
                self.assertEqual(turns_in_rack, 0, f"ACR spun 180° inside narrow rack interior in {sc_key}: {turns_in_rack}")
                self.assertLessEqual(
                    abs(turn_ns_ops - turn_sn_ops), len(acrs),
                    f"Unmatched N->S ({turn_ns_ops}) vs S->N ({turn_sn_ops}) turnarounds in {sc_key}",
                )
                self.assertGreater(acr_charge_events, 5, f"On-line ACR chargers never used in {sc_key}")

            # Pairwise ACR zero-overlap scan across Shift 1 (every 5 s)
            horizon = int(sc["horizon_s"])
            min_acr_d = float("inf")
            acr_ov = 0
            for ts in range(0, min(horizon, 27370), 5):
                ps = [pos_at(v["segs"], v["home"], float(ts)) for v in acrs]
                for i in range(len(ps)):
                    for j in range(i + 1, len(ps)):
                        d = math.hypot(ps[j][0] - ps[i][0], ps[j][1] - ps[i][1])
                        if d < min_acr_d:
                            min_acr_d = d
                        if d < 1.50:
                            acr_ov += 1
            self.assertEqual(acr_ov, 0, f"ACR overlap (<1.50 m) in {sc_key}: {acr_ov} (min={min_acr_d:.2f} m)")
            self.assertGreaterEqual(min_acr_d, 1.50, f"ACR clearance < 1.50 m in {sc_key}: {min_acr_d:.2f} m")

    def test_recommended_packages_zero_stop_and_safe_util(self) -> None:
        pkgs = {p["key"]: p for p in self.report["packages"]}
        for k in ("4line_lean", "4line_recommended", "4line_robust"):
            p = pkgs[k]
            self.assertEqual(p["params"]["amm_max_batch"], 5, f"Package {k} must use amm_max_batch=5")
            self.assertEqual(p["params"]["ctu_speed_m_per_min"], 30.0, f"Package {k} must use CTU speed 30 m/min")
            self.assertTrue(p["params"]["agv_instant_batch"], f"Package {k} must use instantaneous AGV snapshot batching")
            self.assertEqual(
                p["aux"]["key_buffers"],
                {"3V2L700140": 5, "3V2ND29010": 3, "3V2XC29011": 4, "3V2L712010": 3},
                f"Package {k} key buffers must match agreed +2xTakt formula at CTU 30 m/min: {p['aux']['key_buffers']}",
            )
            self.assertEqual(len(p.get("vehicle_stats", [])), p["total_vehicles"], f"Missing per-vehicle stats in {k}")
            for fname, uval in p["util_pct"].items():
                lim = 93.0 if fname == "AGV" else 80.0
                self.assertLessEqual(uval, lim, f"Package {k} fleet {fname} util {uval}% > {lim}%")
        # Under strict +2xTakt (230s) margin on 1-lane blocking, congestion/error stockouts scale monotonically A < B < C << FlexSim old
        self.assertLess(pkgs["4line_lean"]["stops"]["mean_total"], pkgs["4line_recommended"]["stops"]["mean_total"])
        self.assertLess(pkgs["4line_recommended"]["stops"]["mean_total"], pkgs["4line_robust"]["stops"]["mean_total"])
        self.assertGreater(pkgs["4line_flexsim_old"]["stops"]["mean_total"], 1000.0)

    def test_sensitivity_monotonicity(self) -> None:
        # Q2: Conveyor 97 s produces shorter CTU avg LT than 194 s; tight cap=8 triggers physical ACR back-pressure
        q2 = self.report["sensitivity"]["q2_conveyor"]
        self.assertLess(q2[0]["lead_time_s"]["CTU_avg"], q2[1]["lead_time_s"]["CTU_avg"])
        self.assertEqual(q2[1]["aux"]["conveyor"]["out_capacity"], 20)
        self.assertEqual(q2[1]["aux"]["conveyor"]["out_full_events_shift"], 0.0)
        self.assertEqual(q2[2]["aux"]["conveyor"]["out_capacity"], 8)
        self.assertEqual(q2[2]["aux"]["conveyor"]["out_peak_boxes"], 8)
        self.assertGreater(q2[2]["aux"]["conveyor"]["out_full_events_shift"], 0.5)
        self.assertGreater(q2[2]["aux"]["conveyor"]["out_block_min_shift"], 0.2)
        self.assertGreaterEqual(q2[2]["states_pct"]["ACR"]["Blocked"], q2[1]["states_pct"]["ACR"]["Blocked"])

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

        # Q5 Day-1 Initial Stock (PULL WG-5 Slide 6): zero >> one_box > steady (+2xTakt)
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
        self.assertGreater(st1["day1_stops"], 0.0)
        self.assertGreater(st1["day1_stops"] + st1["day2to5_stops"], st_s["day1_stops"] + st_s["day2to5_stops"])
        self.assertLess(st1["day1_stops"] + st1["day2to5_stops"], st0["day1_stops"])
        self.assertEqual(st_s["all_lines_ready_s"], 0.0)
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

    def test_des_package_facade_and_windows_worker_pickle(self) -> None:
        """Verify des_engine.py Facade exports match des/* and Windows ProcessPoolExecutor spawn works cleanly."""
        import pickle
        from concurrent.futures import ProcessPoolExecutor
        import des.calibration as des_cal
        import des.config as des_cfg
        import des.data_loader as des_dl
        import des.geometry as des_geo
        import des.network as des_net
        import des.payloads as des_pay
        import des.runner as des_run
        import des.simulator as des_sim
        import des.tracking as des_trk

        self.assertIs(de.SimConfig, des_cfg.SimConfig)
        self.assertIs(de.BomSku, des_cfg.BomSku)
        self.assertIs(de.StationMeta, des_cfg.StationMeta)
        self.assertIs(de.ControlPointNetwork, des_net.ControlPointNetwork)
        self.assertIs(de.DepotQueueManager, des_net.DepotQueueManager)
        self.assertIs(de.ProductionCalendar, des_trk.ProductionCalendar)
        self.assertIs(de.load_inputs, des_dl.load_inputs)
        self.assertIs(de.build_geometry_payload, des_pay.build_geometry_payload)
        self.assertIs(de.run_integrated_scenario, des_sim.run_integrated_scenario)
        self.assertIs(de.run_fuser23_calibration, des_cal.run_fuser23_calibration)
        self.assertIs(de._eval_cfg_worker, des_run._eval_cfg_worker)
        self.assertEqual(de.CORRIDOR_EAST_X, 82.0)
        self.assertEqual(des_geo.CORRIDOR_EAST_X, 82.0)

        _spec, skus, _stations = de.load_inputs()
        c1 = de.SimConfig("spawn_t1", n_acr=8, n_ctu=24, n_agv=16, n_amm=2, n_shifts=1, seeds=(11,), record_trace_shift1=False)
        c2 = de.SimConfig("spawn_t2", n_acr=10, n_ctu=26, n_agv=17, n_amm=2, n_shifts=1, seeds=(22,), record_trace_shift1=False)
        self.assertEqual(pickle.loads(pickle.dumps(c1)), c1)
        self.assertIs(pickle.loads(pickle.dumps(des_run._eval_cfg_worker)), des_run._eval_cfg_worker)
        with ProcessPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(des_run._eval_cfg_worker, [(skus, c1), (skus, c2)]))
        self.assertEqual(len(results), 2)
        for res, tr in results:
            self.assertIsNone(tr)
            self.assertEqual(res["invariants"]["max_state_error_s"], 0.0)

    def test_17_locked_2xtakt_formula_immutable(self) -> None:
        """Verify hard constraint: locked +2xTakt (+230s) & AMM max 5 baseline in domain_rules.py is strictly untouched."""
        import domain_rules as dr

        self.assertEqual(dr.DELAY_MARGIN_TAKTS, 2.0)
        self.assertEqual(dr.DELAY_MARGIN_S, 230.0)
        self.assertEqual(dr.AMM_MAX_BATCH, 5)
        self.assertEqual(dr.CTU_SPEED_M_PER_MIN, 30.0)
        self.assertEqual(dr.CTU_SPEED_M_S, 0.50)
        self.assertTrue(dr.AGV_INSTANT_BATCH)
        self.assertEqual(dr.STATION_CELLCON_MAX, 3)
        self.assertEqual(dr.STATION_NON_CELLCON_MAX, 11)
        _spec, skus, _stations = de.load_inputs()
        one_box = 0
        multi = 0
        tot_boxes = 0
        fuser_boxes = 0
        for b in skus:
            if b.mode == "CTU":
                base_lt = dr.ACR_CYCLE_S + dr.CONV_TOTAL_S + dr.CTU_PICK_S + (b.ctu_go_m / dr.CTU_SPEED_M_S) + dr.CTU_SWAP_S
            elif b.mode == "AGV":
                base_lt = dr.AGV_BATCH_WINDOW_S + (max(40.0, b.agv_go_m) / dr.SPEED_M_S) + dr.AGV_LINE_OP_S
            else:
                base_lt = (b.amm_go_m / dr.SPEED_M_S) + dr.AMM_MAX_BATCH * dr.AMM_OP_PER_BOX_S
            pol = dr.compute_sku_pull_policy(mode=b.mode, usage=b.usage, qty_box=b.qty_box, sec_per_box=b.sec_per_box, base_lt=base_lt)
            tot_boxes += pol.max_boxes
            if b.unit == "FUSER":
                fuser_boxes += pol.max_boxes
            if pol.max_boxes == 1:
                one_box += 1
            else:
                multi += 1
        self.assertEqual(len(skus), 488)
        self.assertEqual(one_box, 481)
        self.assertEqual(multi, 7)
        self.assertEqual(tot_boxes, 503)
        self.assertEqual(fuser_boxes, 127)

    def test_18_fuser_only_network_shifted_return_and_clearance(self) -> None:
        """Verify 1-line FUSER ControlPointNetwork shifts East return lane to X=59.2 m with zero duplicates and >=1.75 m clearance."""
        net_f = de.ControlPointNetwork(enable_blocking=True, fuser_only=True)
        self.assertEqual(de.FUSER_ONLY_EAST_X, 59.2)
        self.assertAlmostEqual(de.FUSER_ONLY_RETURN_SAVING_M, 45.6, places=2)
        min_d, pair = net_f.verify_min_cell_clearance(1.75, 1.55)
        self.assertGreaterEqual(min_d, 1.55, f"FUSER-only network clearance failed: {min_d:.3f} m ({pair})")
        for cname, chain in net_f.chains.items():
            self.assertEqual(len(chain), len(set(chain)), f"Duplicate cell in FUSER chain {cname}")
        self.assertEqual(net_f.chains["upper_conveying"], [])
        self.assertIn("FUSER_EAST_RET", net_f.by_name)
        fer = net_f.cells[net_f.by_name["FUSER_EAST_RET"]]
        self.assertAlmostEqual(fer.x, 59.2, places=2)
        seq_ctu, pos_ctu = net_f.build_route_cells("CTU", [("UPPER", [("FUSER", 10)])])
        self.assertIn((0, "FUSER", 10), pos_ctu)
        self.assertLessEqual(max(net_f.cells[c].x for c in seq_ctu), 59.3)
        tracks_f = net_f.export_track_polylines()
        self.assertIn("upper_through_out", tracks_f)
        self.assertIn("shared_trunk_ret", tracks_f)
        self.assertLessEqual(max(p[0] for p in tracks_f["shared_trunk_ret"]), 59.3)

    def test_19_line_wait_on_stockout_conservation_and_fuser_comparison(self) -> None:
        """Verify real Line-Stop production conservation and 1-line FUSER vs 4-line comparison in des_report.json."""
        q8 = {r["key"]: r for r in self.report["sensitivity"]["q8_fuser_vs_4line"]}
        self.assertIn("fuser_only_lean", q8)
        f15 = q8["fuser_only_lean"]
        self.assertTrue(f15["params"]["fuser_only_short_return"])
        self.assertTrue(f15["params"]["line_wait_on_stockout"])
        lp_f = f15["line_production"]
        self.assertTrue(lp_f["FUSER"]["active"])
        self.assertFalse(lp_f["CONVEYING ASSY"]["active"])
        self.assertFalse(lp_f["DLP"]["active"])
        self.assertFalse(lp_f["IMAGE"]["active"])
        self.assertGreaterEqual(lp_f["FUSER"]["actual_day_mean"], 230.0)
        self.assertLessEqual(lp_f["FUSER"]["actual_day_mean"], 238.0)

        pkgs = {p["key"]: p for p in self.report["packages"]}
        pb = pkgs["4line_recommended"]
        self.assertTrue(pb["params"]["line_wait_on_stockout"])
        for u in ("FUSER", "CONVEYING ASSY", "DLP", "IMAGE"):
            info = pb["line_production"][u]
            self.assertTrue(info["active"])
            self.assertEqual(info["plan_day"], 238)
            self.assertGreater(info["actual_day_mean"], 200.0)
            self.assertLessEqual(info["actual_day_mean"], 238.0)
            self.assertGreaterEqual(info["stoptime_min_day_mean"], 0.0)
        # 1-line FUSER must have dramatically less CTU blocking than 4-line PA B
        self.assertLess(f15["states_pct"]["CTU"]["Blocked"], pb["states_pct"]["CTU"]["Blocked"] * 0.5)

    def test_20_meeting1217_delivery_minutes_and_kaizen_tiers(self) -> None:
        """Verify Meeting 2026-12-17 delivery time (minutes), root-cause diagnostics & 3-tier Kaizen results."""
        th = self.report["delivery_time_theory_min"]
        for scope in ("4line", "fuser_1line"):
            for mode in ("CTU", "AGV", "AMM"):
                self.assertGreater(th[scope][mode]["lead_avg_min"], 0.0)
                self.assertGreater(th[scope][mode]["lead_plus_2takt_avg_min"], th[scope][mode]["lead_avg_min"])
        pkgs = {p["key"]: p for p in self.report["packages"]}
        pb = pkgs["4line_recommended"]
        for mode in ("CTU", "AGV", "AMM"):
            dm = pb["delivery_time_min"][mode]
            self.assertGreater(dm["lead_avg_min"], 0.0)
            self.assertGreaterEqual(dm["lead_p95_min"], dm["lead_avg_min"])
            self.assertGreater(dm["cycle_avg_min"], 0.0)
        rc = pb["aux"]["root_cause"]
        self.assertGreater(len(rc["top_stop_skus"]), 0)
        self.assertGreater(len(rc["top_blocking_stations"]), 0)

        q9 = {r["key"]: r for r in self.report["sensitivity"]["q9_meeting1217_kaizen"]}
        for k in ("kaizen_tier1_local_buf", "kaizen_tier2_agv_bay", "kaizen_tier2_combo"):
            self.assertIn(k, q9)
        t2a = q9["kaizen_tier2_agv_bay"]
        t2b = q9["kaizen_tier2_combo"]
        # Tier 2a AGV passing bay must sharply cut CTU blocking vs Tier 0 PA B
        self.assertLess(t2a["states_pct"]["CTU"]["Blocked"], pb["states_pct"]["CTU"]["Blocked"] - 5.0)
        # Tier 2b combo must raise all 4 lines to >= 234 machines/day
        for u in ("FUSER", "CONVEYING ASSY", "DLP", "IMAGE"):
            self.assertGreaterEqual(t2b["line_production"][u]["actual_day_mean"], 234.0)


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

        # All 20 GLB + 4 SVG assets embedded
        for fn in (
            "acr.glb", "ctu.glb", "amm.glb", "agv.glb",
            "oricon_box.glb", "oricon_empty_box.glb", "cellcon_box.glb", "non_oricon_carton.glb", "agv_blue_box.glb",
            "workbench_3tier.glb", "std_rack.glb", "ams_rack_5tier.glb",
            "conveyor_seg.glb", "han_c_rack.glb", "cellcon_rack_12tier.glb", "cell_in_robot.glb", "cellcon_sorter.glb",
            "oricon_gate.glb", "gia_ori_rack.glb", "operator.glb",
            "acr_top.svg", "ctu_top.svg", "amm_top.svg", "agv_top.svg",
        ):
            self.assertIn(f'"{fn}"', html, f"Missing embedded asset: {fn}")

        # Size budget regression guard (delta_cs_cm_v1 + per-scenario gzip chunks)
        self.assertLess(
            REPLAY_HTML.stat().st_size,
            16_000_000,
            f"Replay HTML regressed above 16 MB: {REPLAY_HTML.stat().st_size:,} B",
        )

        # Validate each modular replay_src/js/*.js file AND the assembled <script> via Node
        node = shutil.which("node")
        js_src_files = sorted((DES_DIR / "replay_src" / "js").glob("*.js"))
        self.assertGreaterEqual(len(js_src_files), 10, "Expected modular replay_src/js/*.js source files")
        if node:
            for js_file in js_src_files:
                proc_m = subprocess.run([node, "--check", str(js_file)], capture_output=True, text=True, check=False)
                self.assertEqual(proc_m.returncode, 0, f"JS syntax error in {js_file.name}: {proc_m.stderr}")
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


    def test_14_ctu_track_conveyor_clearance_and_orthogonal_pt1_docking(self) -> None:
        """Zero CTU/AMM/AGV track segments may enter the AMS conveyor loop or clip VirtualExit (Pt1); Pt1 & Charge C must be orthogonal."""
        net = de.ControlPointNetwork(enable_blocking=True)
        min_d, pair = net.verify_min_cell_clearance(1.75, 1.55)
        self.assertGreaterEqual(min_d, 1.55, f"ControlPoint clearance failed: {min_d:.3f} m ({pair})")
        # 1. Every non-ACR cell must stay strictly East of the AMS East conveyor East edge (-61.95) with >= 0.40 m body margin
        for c in net.cells:
            if c.name.startswith("ACR_"):
                continue
            self.assertGreaterEqual(
                c.x, -61.50,
                f"Non-ACR ControlPoint {c.name} at x={c.x} enters/grazes AMS East conveyor (-61.95)",
            )
        # 2. Every non-ACR exported track polyline point must stay strictly East of -61.50 (never submerged in conveyor!)
        tracks = net.export_track_polylines()
        for tname, pts in tracks.items():
            if tname.startswith("acr_"):
                continue
            for px, pz in pts:
                self.assertGreaterEqual(
                    px, -61.50,
                    f"Track {tname} point ({px}, {pz}) enters/submerges into AMS conveyor (East edge -61.95)",
                )
        # 3. CTU at PT1_PICKUP must have positive body air gap East of VirtualExit (Pt1) roller end (-60.49)
        pt1 = net.cells[net.by_name["PT1_PICKUP"]]
        self.assertGreater(pt1.x - 0.40, -60.49, f"CTU at PT1_PICKUP ({pt1.x}) clips Pt1 conveyor (-60.49)")
        # 4. Closed C -> 36 -> 1 (Pt1) -> 2 -> East loop per Total layout.2 (straight West into C, straight North past Pt1, zero Cellcon spur)
        pt36 = net.cells[net.by_name["CTU_PT36"]]
        ctu_out_0 = net.cells[net.by_name["CTU_OUT_0"]]
        self.assertAlmostEqual(pt36.x, pt1.x, places=3, msg="CTU_PT36 -> PT1_PICKUP must be strictly straight NORTH")
        self.assertGreater(pt36.z, pt1.z)
        self.assertAlmostEqual(pt1.x, ctu_out_0.x, places=3, msg="PT1_PICKUP -> CTU_OUT_0 must be strictly straight NORTH")
        self.assertLess(ctu_out_0.z, pt1.z)
        xing_amm = net.cells[net.by_name["XING_AMM"]]
        chg_c = net.cells[net.by_name["CTU_CHARGE_C"]]
        self.assertAlmostEqual(xing_amm.z, chg_c.z, places=3, msg="XING_AMM -> CTU_CHARGE_C must enter strictly horizontal WEST")
        self.assertLess(chg_c.x, xing_amm.x)
        ctu_out_pts = tracks["ctu_out"]
        self.assertAlmostEqual(ctu_out_pts[0][0], chg_c.x, places=2)
        self.assertAlmostEqual(ctu_out_pts[0][1], chg_c.z, places=2)
        for px, pz in ctu_out_pts:
            self.assertLessEqual(pz, 7.5, f"CTU track must not drop South toward 4 Cellcon Rack: ({px}, {pz})")

    def test_15_amm_charging_and_cellcon_rack_layout(self) -> None:
        """Verify 3 separate systems (4 CELL-CON RACK + grey rail, PA 2 7 m HAN_C棚 96 boxes, EV3 orange P/S sorter + Baffa), AMM loop, and zero CTU intrusion."""
        net = de.ControlPointNetwork(enable_blocking=True)
        self.assertEqual(de.SimConfig("cap_chk", 14, 27, 16, 2).hancon_rack_capacity, 96)
        rack_x, rack_z = de.HANC_RACK_XY
        rack_east_edge = rack_x + 3.50  # 7.0 m PA 2 han_c_rack.glb (+3.50 m East portal)
        rack_west_edge = rack_x - 3.50
        self.assertGreater(rack_west_edge, -61.95, "7 m HAN_C棚 must stay strictly East of East conveyor (-61.95)")

        # 1. HANC_LOAD (AMM empty HAN-CON horizontal pickup) sits strictly EAST of HAN_C棚 East portal (0.8..1.6 m)
        hanc_load = net.cells[net.by_name["HANC_LOAD"]]
        east_gap = hanc_load.x - rack_east_edge
        self.assertGreaterEqual(east_gap, 0.80, f"AMM HANC_LOAD clips East edge of HAN_C棚: gap={east_gap:.2f} m")
        self.assertLessEqual(east_gap, 1.60, f"AMM HANC_LOAD too far from East portal: gap={east_gap:.2f} m")
        self.assertAlmostEqual(hanc_load.z, rack_z, delta=0.30)

        # 2. No CTU hancon_service or HANC_FEED track crosses the 4 CELL-CON RACK zone (AMS conveyor feeds directly)
        self.assertNotIn("HANC_FEED", net.by_name, "CTU HANC_FEED must be removed (AMS conveyor feeds directly)")
        self.assertNotIn("hancon_service", net.chains, "CTU hancon_service chain must be removed")
        self.assertNotIn("hancon_chute_out", net.export_track_polylines())

        # 3. 4 parallel CELL-CON RACKs (North of HAN_C棚, South of concrete pillar (-58.30, 10.30)) + grey linear rail
        _, _, stations = de.load_inputs()
        geo = de.build_geometry_payload(stations)
        wh = geo["warehouse"]
        self.assertEqual(wh["han_c_spec"]["tiers"], 8)
        self.assertEqual(wh["han_c_spec"]["boxes"], 96)
        self.assertEqual(wh["han_c_spec"]["lanes"], 1)
        cracks = wh["cellcon_racks"]
        self.assertEqual(len(cracks), 4, "Must export exactly 4 parallel CELL-CON RACK units")
        rail = wh["cell_in_robot"]
        self.assertGreater(rail["x"] - 0.68, -61.95, "Grey CELL-入庫 intake must stay East of AMS East conveyor (-61.95)")
        for cr in cracks:
            self.assertGreater(cr["x"] - cr["w"] * 0.5, rail["x"] + 0.19, "CELL-CON RACK must stay East of grey linear rail")
            self.assertGreater(cr["z"] - cr["d"] * 0.5, 10.30 + 0.475 + 0.50, "CELL-CON RACK must clear red-X concrete pillar at Z=10.30")
            self.assertLess(cr["z"] + cr["d"] * 0.5, rack_z - 0.46 - 0.50, "CELL-CON RACK must clear 7 m HAN_C棚 to the South")

        # 4. AMM CELLCON_PICK stop sits cleanly along East pick face of the 4 parallel CELL-CON RACKs (1.0..1.8 m gap)
        cell_pick = net.cells[net.by_name["CELLCON_PICK"]]
        cr_east_edge = cracks[0]["x"] + cracks[0]["w"] * 0.5
        pick_gap = cell_pick.x - cr_east_edge
        self.assertGreaterEqual(pick_gap, 1.00, f"AMM CELLCON_PICK clips East face of 4 CELL-CON RACKs: gap={pick_gap:.2f} m")
        self.assertLessEqual(pick_gap, 1.80, f"AMM CELLCON_PICK too far from 4 CELL-CON RACKs: gap={pick_gap:.2f} m")

        # 5. EV2 & EV3 sit West of yellow EV strip (100% open EV aisle per Total layout.2);
        #    EV3 & Empty Cellcon P/S sorter + Baffa sit cleanly between Outbound (Z=-0.8) & AMM Return (Z=+4.5) per 11/18 Slide 2
        ev_corr = geo["ev_corridor"]
        ev_west = ev_corr["x"] - ev_corr["w"] * 0.5  # -36.0
        ev_east = ev_corr["x"] + ev_corr["w"] * 0.5  # -33.0
        ev2 = next(s for s in wh["ev_shafts"] if s["label"] == "EV2")
        ev3 = next(s for s in wh["ev_shafts"] if s["label"] == "EV3")
        for ev_sh in (ev2, ev3):
            self.assertLessEqual(ev_sh["x"] + ev_sh["w"] * 0.5, ev_west + 0.05, f"{ev_sh['label']} must not block yellow EV corridor")
        self.assertGreater(ev3["z"] - ev3["d"] * 0.5, de.SHUTTER_Z_OUT + 1.00, "Middle EV3 must clear Outbound track (Z=-0.8)")
        self.assertLess(ev3["z"] + ev3["d"] * 0.5, 4.50 - 1.00, "Middle EV3 must clear Return track (Z=+4.5)")

        sorter = wh["cellcon_sorter"]
        self.assertGreaterEqual(sorter["x"] - sorter["w"] * 0.5, ev_east + 0.50, "Sorter must sit East of yellow EV aisle (zero aisle blockage)")
        self.assertGreater(sorter["z"] - sorter["d"] * 0.5, de.SHUTTER_Z_OUT + 1.20, "Sorter must clear Outbound track (Z=-0.8)")
        self.assertLess(sorter["z"] + sorter["d"] * 0.5, 4.50 - 1.20, "Sorter must clear Return track (Z=+4.5) while facing AMM return")
        self.assertLess(abs(sorter["z"] - ev3["z"]), 1.50, "Sorter must align horizontally across from middle EV3")
        for cr in wh["conv_racks"]:
            overlap_x = abs(sorter["x"] - cr["x"]) < (sorter["w"] + cr["w"]) * 0.5
            overlap_z = abs(sorter["z"] - cr["z"]) < (sorter["d"] + cr["d"]) * 0.5
            self.assertFalse(overlap_x and overlap_z, f"Sorter overlaps conventional rack {cr}")

        # 6. AMM_CHARGE_A must sit strictly EAST of HANC_LOAD (>= 3.0 m) on same horizontal row as HAN_C棚
        chg_a = net.cells[net.by_name["AMM_CHARGE_A"]]
        self.assertGreaterEqual(chg_a.x - hanc_load.x, 3.0, f"AMM Charge A too close to HANC_LOAD: {chg_a.x - hanc_load.x:.2f} m")
        self.assertAlmostEqual(chg_a.z, rack_z, delta=0.30)

        # 7. Return path AMM_CHARGE_A -> HANC_LOAD must route strictly SOUTH of HAN_C棚
        amm_ret = net.chains["amm_ret_suffix"]
        idx_a = amm_ret.index(net.by_name["AMM_CHARGE_A"])
        idx_h = amm_ret.index(net.by_name["HANC_LOAD"])
        self.assertLess(idx_a, idx_h, "AMM must charge at A before looping into HANC_LOAD")
        mid_cells = [net.cells[cid] for cid in amm_ret[idx_a + 1 : idx_h]]
        self.assertGreaterEqual(len(mid_cells), 2, "Missing South loop cells between Charge A and HANC_LOAD")
        for mc in mid_cells:
            self.assertGreater(mc.z, rack_z + 1.5, f"AMM South loop cell {mc.name} (z={mc.z}) must stay South of HAN_C棚 (z={rack_z})")

        # 8. Departure HANC_LOAD -> AMM_OUT_0 heads strictly NORTH before stepping to CELLCON_PICK, zero self-loops
        amm_out = net.chains["amm_out_prefix"]
        self.assertEqual(len(amm_out), len(set(amm_out)), "Duplicate cell ID (self-loop deadlock!) in amm_out_prefix")
        amm_out_0 = net.cells[net.by_name["AMM_OUT_0"]]
        self.assertAlmostEqual(amm_out_0.x, hanc_load.x, delta=0.10)
        self.assertLess(amm_out_0.z, hanc_load.z - 1.5)

        # 9. Idle AMM parking (2 vehicles) must sit strictly NORTH of Charge A, clear of AMM_RET_S & CTU staging
        homes = de._make_home_positions(14, 27, 16, 2)
        for ax, az in homes["AMM"]:
            self.assertLess(az, chg_a.z - 2.0, f"AMM home ({ax}, {az}) must be North of Charge A ({chg_a.x}, {chg_a.z})")
            self.assertGreater(abs(ax - chg_a.x), 1.5, f"AMM home ({ax}, {az}) blocks southbound AMM_RET_S lane ({chg_a.x})")
            for cx, cz in homes["CTU"]:
                self.assertGreater(math.hypot(ax - cx, az - cz), 1.8, f"AMM home ({ax}, {az}) overlaps CTU home ({cx}, {cz})")

        # 10. Gravity-flow physics on han_c_rack.glb: every tier's front tote rests against East stopper (x >= +2.40 m), zero floating gaps
        manifest = json.loads((pp.ASSETS_DIR / "manifest.json").read_text(encoding="utf-8"))
        hanc_asset = next(a for a in manifest["environment"] if a["file"] == "han_c_rack.glb")
        self.assertIn("han_c_slide_box", hanc_asset.get("animatable_nodes", []))
        front_slots = [s for s in hanc_asset.get("cargo_slots", []) if s.get("queue_idx") == 0]
        self.assertEqual(len(front_slots), 8, f"Expected 8 East-stopper front totes (1 per tier), got {len(front_slots)}")
        for fs in front_slots:
            self.assertGreaterEqual(fs["pos_m"][0], 2.40, f"Tier {fs.get('tier')} front tote hovering away from East stopper: {fs}")

        # 11. Sequential 1-way FIFO AMM Depot (1 lane x 4 bays, North->South at X=-47.55) + off-track P/S sorter pocket
        min_d, pair = net.verify_min_cell_clearance(1.75, 1.55)
        self.assertGreaterEqual(min_d, 1.75, f"AMM FIFO depot broke ControlPoint clearance: {min_d:.3f} m ({pair})")
        wh_ev15 = net.cells[net.by_name["WH_RET_EV_15"]]
        amm_en = net.cells[net.by_name["AMM_EN_0"]]
        amm_ex = net.cells[net.by_name["AMM_EX_0"]]
        amm_ret4 = net.cells[net.by_name["AMM_RET_S_4"]]
        amm_bays = [net.cells[net.by_name[f"AMM_B_0_{p}"]] for p in range(de.AMM_DEPOT_COLS)]
        self.assertAlmostEqual(wh_ev15.x, de.AMM_DEPOT_X, places=2)
        for c in (amm_en, *amm_bays, amm_ex):
            self.assertAlmostEqual(c.x, de.AMM_DEPOT_X, places=2, msg=f"AMM depot cell {c.name} misaligned from {de.AMM_DEPOT_X}")
        # Monotonic North -> South FIFO ordering: WH_RET_EV_15 -> AMM_EN_0 -> B_0_3 -> B_0_2 -> B_0_1 -> B_0_0 -> AMM_EX_0
        z_seq = [wh_ev15.z, amm_en.z, *(b.z for b in reversed(amm_bays)), amm_ex.z]
        for z0, z1 in zip(z_seq, z_seq[1:]):
            self.assertGreaterEqual(z1 - z0, 1.78, f"AMM FIFO depot Z spacing too tight: {z0} -> {z1}")
        self.assertAlmostEqual(amm_ex.z, amm_ret4.z, places=2, msg="AMM_EX_0 must turn strictly 90-deg West into AMM_RET_S_4")
        for ck in ("amm_depot_to_hanc", "amm_main_out", "amm_ret_to_depot"):
            ch = net.chains[ck]
            self.assertEqual(len(ch), len(set(ch)), f"Duplicate cell ID (self-loop!) in {ck}")
        # Off-track empty Cellcon sorting pocket sits East of orange P/S sorter without blocking CTU WH_RET_EV
        s_in = net.cells[net.by_name["AMM_SORTER_IN"]]
        s_drop = net.cells[net.by_name["AMM_SORTER_DROP"]]
        self.assertAlmostEqual(s_in.z, s_drop.z, places=2)
        sorter_east = sorter["x"] + sorter["w"] * 0.5
        self.assertGreaterEqual(s_drop.x - sorter_east, 1.00)
        self.assertLessEqual(s_drop.x - sorter_east, 1.80)
        tracks = net.export_track_polylines()
        for tk in ("amm_depot_en", "amm_depot_ex", "amm_depot_r0", "amm_sorter_bypass"):
            self.assertIn(tk, tracks, f"Missing exported AMM FIFO track polyline: {tk}")

    def test_16_four_line_detail_layout_orthogonal_entry_and_sync_breaks(self) -> None:
        """Verify orthogonal LO_IN West entry, synced 4-line break schedule, K10 East inversion, and FUSER-only special props."""
        net = de.ControlPointNetwork(enable_blocking=True)
        min_d, pair = net.verify_min_cell_clearance(1.75, 1.55)
        self.assertGreaterEqual(min_d, 1.75, f"ControlPoint clearance fell below 1.75 m: {min_d:.3f} m ({pair})")
        # 1. LO_IN (WS_SPLIT -> lower_entry -> DLP_0) must be 100% orthogonal (zero diagonal cut)
        lo_chain = [net.by_name["WS_SPLIT"]] + net.chains["lower_entry"] + [net.chains["lower_dlp"][0]]
        for c1, c2 in zip(lo_chain, lo_chain[1:]):
            a, b = net.cells[c1], net.cells[c2]
            self.assertTrue(
                abs(a.x - b.x) < 1e-6 or abs(a.z - b.z) < 1e-6,
                f"Diagonal step in LO_IN: {a.name}({a.x},{a.z}) -> {b.name}({b.x},{b.z})",
            )
        # 2. All 4 lines share identical synced break/lunch schedule (11:30-12:30)
        cfg = de.SimConfig("sync_check", 14, 27, 16, 2)
        self.assertEqual(cfg.lunch_mode, "sync")
        cal = de.ProductionCalendar(enabled=True, lunch_mode=cfg.lunch_mode)
        lunches = {cal.lunch_by_unit[u] for u in de.UNITS_ORDER}
        self.assertEqual(lunches, {(13500.0, 17100.0)}, f"All 4 lines must share identical lunch window: {lunches}")
        # 3. Geometry payload metadata: K10 inverted East on all 4 lines; 5 special props strictly on FUSER
        _, _, stations = de.load_inputs()
        geo = de.build_geometry_payload(stations)
        self.assertEqual(len(geo["stations"]), 80)
        k10_east = [s for s in geo["stations"] if s["std_num"] == 10 and s["std_side"] == "E"]
        self.assertEqual(len(k10_east), 4)
        other_east = [s for s in geo["stations"] if s["std_num"] != 10 and s["std_side"] != "W"]
        self.assertEqual(other_east, [])
        fuser_spec = sorted(s["special_equip"] for s in geo["stations"] if s["unit"] == "FUSER" and s["special_equip"])
        other_spec = [s for s in geo["stations"] if s["unit"] != "FUSER" and s["special_equip"]]
        self.assertEqual(fuser_spec, ["k17_press_chk", "k19_unit_clean", "k20_final_chk", "k7_clean_glue", "k9_glue"])
        self.assertEqual(other_spec, [])
        # 4. North AMS conveyor equipment: PLC cabinet (#1), QR Opcenter scanner (#2), 2-box NG spur + 2 NG pallets (#3)
        wh = geo["warehouse"]
        plc = wh["plc_cabinet"]
        qr = wh["qr_opcenter_gate"]
        ng_spurs = [fc for fc in wh["feeder_conveyors"] if fc.get("kind") == "ng_exit"]
        self.assertEqual(len(ng_spurs), 1)
        self.assertEqual(ng_spurs[0]["capacity_boxes"], 2)
        self.assertLess(plc["z"], -21.3, "PLC cabinet must sit North of North U-turn (-21.3)")
        self.assertAlmostEqual(qr["x"], -62.40, places=2)
        self.assertGreater(ng_spurs[0]["x"] - ng_spurs[0]["w"] * 0.5, -62.05)
        self.assertEqual(len(wh["ng_pallets"]), 2)
        for pal in wh["ng_pallets"]:
            self.assertGreater(pal["x"] - pal["w"] * 0.5, -61.95, f"NG pallet clips East conveyor: {pal}")
            self.assertLess(pal["z"] + pal["d"] * 0.5, ng_spurs[0]["z"] - 0.5, f"NG pallet must sit North (left) of NG spur: {pal}")
        # 5. South AMS conveyor Matecon PCs: 2 workstations flush against South U-turn (z=21.30), backs to conveyor (facing +Z)
        mcs = wh.get("matecon_pcs", [])
        self.assertEqual(len(mcs), 2, f"Expected 2 Matecon PCs (ACR left, CTU right), got: {mcs}")
        mc_acr = next((m for m in mcs if m["role"] == "ACR"), None)
        mc_ctu = next((m for m in mcs if m["role"] == "CTU"), None)
        self.assertIsNotNone(mc_acr)
        self.assertIsNotNone(mc_ctu)
        self.assertEqual(mc_acr["side"], "left")
        self.assertEqual(mc_ctu["side"], "right")
        self.assertEqual(mc_acr["software"], "YY2_Z151.002.006")
        self.assertEqual(mc_ctu["software"], "YY2_Z152.002.007")
        self.assertLess(mc_acr["x"], mc_ctu["x"], "Matecon ACR must be on Left (West) and CTU on Right (East)")
        self.assertGreater(
            (mc_ctu["x"] - mc_ctu["w"] * 0.5) - (mc_acr["x"] + mc_acr["w"] * 0.5),
            0.05,
            "Matecon ACR and CTU desks must not overlap",
        )
        for mc in (mc_acr, mc_ctu):
            self.assertEqual(mc["facing"], "+Z", "Matecon PCs must back against conveyor and face South (+Z)")
            north_edge = mc["z"] - mc["d"] * 0.5
            self.assertGreaterEqual(north_edge, 21.30, f"{mc['id']} clips South U-turn conveyor (z=21.30): {north_edge}")
            self.assertLessEqual(north_edge, 21.40, f"{mc['id']} not flush against South U-turn conveyor: {north_edge}")
            self.assertGreaterEqual(mc["x"] - mc["w"] * 0.5, -64.45, f"{mc['id']} protrudes West past conveyor edge (-64.45)")
            self.assertLessEqual(mc["x"] + mc["w"] * 0.5, -62.85, f"{mc['id']} clips protruding East conveyor South bay (-62.85)")
        # 5b. South conveyor L-nook & 5 low DAIHEN D-Broad wireless chargers
        east_belt = next(m for m in wh["main_conveyors"] if abs(m["x"] - (-62.4)) < 0.05 and m["dir"] == "NS")
        self.assertGreaterEqual(east_belt["z"] + east_belt["d"] * 0.5, 22.0, "East belt must protrude South beside Matecon table")
        enter_b2 = next(fc for fc in wh["feeder_conveyors"] if fc.get("kind") == "enter_b2")
        self.assertGreaterEqual(enter_b2["z"] + enter_b2["d"] * 0.5, 21.25, "VirtualEnterBlock2 must join flush into South transfer")
        self.assertEqual(len(geo["charging_points"]), 5)
        for cp in geo["charging_points"]:
            self.assertEqual(cp.get("model"), "D-Broad", f"Charger {cp.get('id')} must use D-Broad model")
            self.assertIn("unit_x", cp)
            self.assertIn("unit_z", cp)
        # 6. Dynamic 80-station rear rack sizing (1..3 tiers max) & mixed ORI+NON_ORI supply modes + Q6 11-item policy verification
        tier_set = {s["rear_tiers"] for s in geo["stations"]}
        self.assertEqual(tier_set, {1, 2, 3}, f"Stations must dynamically span 1..3 rear tiers based on shift demand: {tier_set}")
        sup_modes = {s["std_supply_mode"] for s in geo["stations"]}
        self.assertTrue({"ORI", "NON_ORI", "ORI+NON_ORI"}.issubset(sup_modes), f"Expected mixed ORI/NON_ORI modes: {sup_modes}")
        self.assertTrue(
            all(
                (not s["aux_rack"])
                and s["rear_cap_base"] == 9
                and s["rear_cap_max_upgraded"] == 11
                and s.get("cellcon_ave") == 2
                and s.get("cellcon_max") == 3
                for s in geo["stations"]
            ),
            "Station capacity must match Sheet Tổng hợp: Ave 2/9 · Max 3/11 (no aux_rack)",
        )
        all_f11 = [c for s in geo["stations"] for c in s["fast11_codes"]]
        self.assertEqual(len(all_f11), 11, f"Expected exactly 11 fast-moving codes tagged across 80 stations, got {len(all_f11)}")
        rep = json.loads(de.OUT_REPORT_JSON.read_text(encoding="utf-8"))
        q6 = rep["sensitivity"].get("q6_fast11_racks", [])
        self.assertEqual(len(q6), 3, "Expected 3 Q6 rack policy comparison scenarios in des_report.json")
        q6_by_key = {r["key"]: r for r in q6}
        self.assertEqual(
            q6_by_key["fast11_flexible"]["stops"]["mean_total"],
            q6_by_key["fast11_three_tier"]["stops"]["mean_total"],
        )
        self.assertGreater(
            q6_by_key["fast11_rigid"]["stops"]["mean_total"],
            q6_by_key["fast11_flexible"]["stops"]["mean_total"] + 100.0,
        )
        # 7. Q7 Hanazaki confirmed box-placement trigger (all 3 modes: ORI-CON / non-ORI-CON / CELL-CON)
        q7 = rep["sensitivity"].get("q7_hanazaki_pull", [])
        self.assertEqual(len(q7), 5, "Expected 5 Q7 box-placement trigger comparison scenarios in des_report.json")
        q7_by_key = {r["key"]: r for r in q7}
        self.assertEqual(q7_by_key["pull_legacy_piece"]["stops"]["mean_total"], 0.0)
        self.assertGreater(
            q7_by_key["pull_box_place_1box"]["stops"]["mean_total"],
            q7_by_key["pull_box_place"]["stops"]["mean_total"] + 800.0,
        )

    def test_17_domain_rules_and_python_js_pull_policy_parity(self) -> None:
        """Verify Python domain_rules.py and JS computeSkuPullPolicyJS match 100% across all 488 SKUs x 7 policies."""
        # 1. Verify policy_params embedded inside replay_des_4lines.html match domain_rules.export_js_policy_params()
        html = REPLAY_HTML.read_text(encoding="utf-8")
        m_meta = re.search(r'const DES_TRACES_META_GZ_B64 = "([^"]+)";', html)
        self.assertIsNotNone(m_meta, "Missing DES_TRACES_META_GZ_B64 in replay HTML")
        meta = json.loads(gzip.decompress(base64.b64decode(m_meta.group(1))).decode("utf-8"))
        self.assertEqual(
            meta.get("policy_params"),
            dr.export_js_policy_params(),
            "Embedded JS policy_params drifted from domain_rules.export_js_policy_params()",
        )

        # 2. Verify Python vs JS computeSkuPullPolicyJS exact numerical parity over all 488 SKUs x 7 modes
        node = shutil.which("node")
        self.assertIsNotNone(node, "Node.js is required to verify Python-JS DES policy parity")
        js_src = (DES_DIR / "replay_src" / "js" / "10_browser_des.js").read_text(encoding="utf-8")
        m_fn = re.search(r"(function computeSkuPullPolicyJS\([\s\S]*?\n\})", js_src)
        self.assertIsNotNone(m_fn, "Missing computeSkuPullPolicyJS in 10_browser_des.js")

        _spec, skus_bom, _stations = de.load_inputs()
        self.assertEqual(len(skus_bom), 488)
        mode_map = {"CTU": 0, "AGV": 1, "AMM": 2}
        combos = [
            ("box_place", "flexible"),
            ("box_place", "rigid_3_2"),
            ("box_place", "three_tier_only"),
            ("box_place_1box", "flexible"),
            ("legacy_piece", "flexible"),
            ("legacy_piece", "rigid_3_2"),
            ("legacy_piece", "three_tier_only"),
        ]
        s_per_m = dr.SEC_PER_METER
        cases = []
        expected = []
        for b in skus_bom:
            mode_idx = mode_map[b.mode]
            if b.mode == "CTU":
                go_s = b.ctu_go_m * dr.CTU_SEC_PER_METER
                base_lt = dr.ACR_CYCLE_S + dr.CONV_TOTAL_S + dr.CTU_PICK_S + go_s + dr.CTU_SWAP_S
            elif b.mode == "AGV":
                go_s = max(40.0, b.agv_go_m) * s_per_m
                base_lt = dr.AGV_BATCH_WINDOW_S + go_s + dr.AGV_LINE_OP_S
            else:
                go_s = b.amm_go_m * s_per_m
                base_lt = go_s + dr.AMM_MAX_BATCH * dr.AMM_OP_PER_BOX_S
            sec_per_box = (b.qty_box / b.usage) * dr.TAKT_S
            for tmode, rpol in combos:
                py_pol = dr.compute_sku_pull_policy(
                    mode=b.mode,
                    usage=b.usage,
                    qty_box=b.qty_box,
                    sec_per_box=sec_per_box,
                    base_lt=base_lt,
                    takt_s=dr.TAKT_S,
                    trigger_mode=tmode,
                    rack_policy=rpol,
                    acr_cycle_s=dr.ACR_CYCLE_S,
                    prep_est_s=dr.AGV_BATCH_WINDOW_S,
                    enable_blocking=True,
                    ctu_availability=0.95,
                    delay_margin_takts=dr.DELAY_MARGIN_TAKTS,
                )
                cases.append([mode_idx, b.usage, b.qty_box, sec_per_box, base_lt, tmode, rpol])
                expected.append((py_pol.max_boxes, py_pol.rop, py_pol.init_lo, py_pol.init_hi, py_pol.trig_lt, py_pol.rop_raw))

        runner_js = (
            m_fn.group(1)
            + "\nconst fs = require('fs');\n"
            + "const payload = JSON.parse(fs.readFileSync(0, 'utf8'));\n"
            + "const optsBase = payload.opts;\n"
            + "const out = payload.cases.map(([m, u, q, spb, blt, tm, rp]) => {\n"
            + "  const r = computeSkuPullPolicyJS(m, u, q, spb, blt, { ...optsBase, pullTriggerMode: tm, rackPolicy: rp });\n"
            + "  return [r.maxB, r.rop, r.initLo, r.initHi, r.trigLt, r.ropRaw];\n"
            + "});\n"
            + "process.stdout.write(JSON.stringify(out));\n"
        )
        js_payload = json.dumps({
            "opts": {
                "taktS": dr.TAKT_S,
                "delayMarginTakts": dr.DELAY_MARGIN_TAKTS,
                "acrCycleS": dr.ACR_CYCLE_S,
                "agvBatchWinS": dr.AGV_BATCH_WINDOW_S,
                "ctuAvail": 0.95,
            },
            "cases": cases,
        })
        proc = subprocess.run(
            [node, "-e", runner_js],
            input=js_payload,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node parity runner failed: {proc.stderr}")
        got = json.loads(proc.stdout)
        self.assertEqual(len(got), len(expected))
        for idx, (exp_row, got_row) in enumerate(zip(expected, got)):
            self.assertEqual(got_row[0], exp_row[0], f"maxB mismatch at case {idx}: {got_row} vs {exp_row}")
            for col_i in range(1, 6):
                self.assertAlmostEqual(
                    got_row[col_i],
                    exp_row[col_i],
                    places=9,
                    msg=f"Field {col_i} mismatch at case {idx}: {got_row} vs {exp_row}",
                )

    def test_19_countermeasures_ds1_ds2_and_delivery_telemetry(self) -> None:
        """Verify per-line delivery minutes, stage conservation, distance policy, and DS1/DS2 countermeasures."""
        rep = json.loads((DES_DIR / "des_report.json").read_text(encoding="utf-8"))
        pkg_b = next(p for p in rep["packages"] if p["key"] == "4line_recommended")

        # 1. Per-line delivery minutes (FUSER / DLP / CONVEYING ASSY / IMAGE)
        d_line = pkg_b.get("delivery_time_by_line_min", {})
        for u in ("FUSER", "DLP", "CONVEYING ASSY", "IMAGE"):
            self.assertIn(u, d_line)
            for mode in ("CTU", "AGV", "AMM"):
                self.assertGreater(d_line[u][mode]["lead_avg_min"], 0.0, f"Missing {u}/{mode} lead_avg_min")
                self.assertGreaterEqual(d_line[u][mode]["lead_p95_min"], d_line[u][mode]["lead_avg_min"])

        # 2. Per-trip stage breakdown conservation in minutes
        stg = pkg_b.get("delivery_stage_min", {})
        for fn in ("ACR", "CTU", "AGV", "AMM"):
            s = stg[fn]
            part_sum = s["loaded_min"] + s["empty_min"] + s["blocked_min"] + s["load_unload_min"] + s["charge_min"]
            self.assertAlmostEqual(part_sum, s["cycle_total_min"], delta=0.06, msg=f"Stage sum drift for {fn}: {s}")
            self.assertGreater(s["trips_per_day"], 0.0)

        # 3. Distance -> +2xTakt policy table across all 4 lines
        dp = rep.get("distance_policy_by_line", {})
        for u in ("FUSER", "DLP", "CONVEYING ASSY", "IMAGE"):
            self.assertIn(u, dp)
            self.assertGreater(dp[u]["CTU"]["go_avg_m"], 50.0)
            self.assertGreater(dp[u]["CTU"]["trig_2takt_avg_min"], dp[u]["CTU"]["theory_lt_avg_min"])

        # 4. Root cause diagnostics: 100% untruncated fault list + hard 10-box/K cap + stop event log
        rc = pkg_b["aux"]["root_cause"]
        self.assertGreater(rc["total_fault_sku_count"], 0)
        self.assertEqual(len(rc["all_fault_part_nos"]), rc["total_fault_sku_count"])
        self.assertEqual(len(rc["top_stop_skus"]), rc["total_fault_sku_count"], "top_stop_skus must export 100% of fault SKUs without truncation")
        self.assertGreater(len(rc["line_stop_log"]), 0)
        top0 = rc["top_stop_skus"][0]
        self.assertEqual(top0["rear_cap_max"], 11)
        self.assertEqual(top0["max_boxes_cap10"], top0["max_boxes_base10"])
        self.assertEqual(top0["max_boxes_up12"], top0["max_boxes_cap10"])
        self.assertEqual(len(pkg_b.get("vehicle_stats", [])), 59, "PA B must export all 59 individual vehicle stats")

        # 5. Dedicated DS1 & DS2 countermeasure benchmarks reduce line stops vs PA B baseline
        q9 = {r["key"]: r for r in rep["sensitivity"]["q9_meeting1217_kaizen"]}
        for req_key in (
            "ds1_morning_agv_half",
            "ds1_morning_agv_full",
            "ds2_fault_x4_takt",
            "ds2_fault_x6_takt",
            "ds_combo_ds1_ds2",
            "ds_combo_ds2_bay",
        ):
            self.assertIn(req_key, q9, f"Missing countermeasure benchmark {req_key}")

        base_stop_tot = sum(pkg_b["line_production"][u]["stoptime_min_day_mean"] for u in ("FUSER", "CONVEYING ASSY", "DLP", "IMAGE"))
        ds1_stop_tot = sum(q9["ds1_morning_agv_full"]["line_production"][u]["stoptime_min_day_mean"] for u in ("FUSER", "CONVEYING ASSY", "DLP", "IMAGE"))
        ds2_stop_tot = sum(q9["ds2_fault_x6_takt"]["line_production"][u]["stoptime_min_day_mean"] for u in ("FUSER", "CONVEYING ASSY", "DLP", "IMAGE"))
        combo_stop_tot = sum(q9["ds_combo_ds1_ds2"]["line_production"][u]["stoptime_min_day_mean"] for u in ("FUSER", "CONVEYING ASSY", "DLP", "IMAGE"))
        self.assertLess(ds1_stop_tot, base_stop_tot, f"DS1 full-day must reduce stops: {ds1_stop_tot} vs {base_stop_tot}")
        self.assertLess(ds2_stop_tot, base_stop_tot, f"DS2 x6 must reduce stops: {ds2_stop_tot} vs {base_stop_tot}")
        self.assertLess(combo_stop_tot, min(ds1_stop_tot, ds2_stop_tot) + 2.0, f"Combo DS1+DS2 should improve strongly: {combo_stop_tot}")
        self.assertEqual(dr.DELAY_MARGIN_TAKTS, 2.0, "Global locked +2xTakt rule must stay immutable")



class TestReplayPlaywrightE2E(unittest.TestCase):
    """Modular Playwright WebGL E2E suite sharing a single Chromium session for fast isolated testing."""

    _pw = None
    _browser = None
    page = None
    save_shots: str = ""
    console_errs: list[str] = []
    page_errs: list[str] = []
    _fresh_boot: bool = True

    @classmethod
    def setUpClass(cls) -> None:
        from playwright.sync_api import sync_playwright

        exe = find_chromium_executable()
        cls.save_shots = os.environ.get("SAVE_SHOTS", "")
        url = "file:///" + str(REPLAY_HTML).replace("\\", "/")
        cls.console_errs = []
        cls.page_errs = []
        cls._fresh_boot = True
        cls._pw = sync_playwright().start()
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
        cls._browser = cls._pw.chromium.launch(**launch_kw)
        cls.page = cls._browser.new_page(viewport={"width": 1440, "height": 900})
        cls.page.on("console", lambda m: cls.console_errs.append(m.text) if m.type == "error" else None)
        cls.page.on("pageerror", lambda e: cls.page_errs.append(str(e)))
        cls.page.goto(url, wait_until="load")
        cls.page.wait_for_selector("#donut-grid svg", timeout=15000)
        cls.page.wait_for_timeout(300)

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._browser is not None:
            cls._browser.close()
            cls._browser = None
        if cls._pw is not None:
            cls._pw.stop()
            cls._pw = None

    def setUp(self) -> None:
        self._err_c0 = len(self.console_errs)
        self._err_p0 = len(self.page_errs)
        # Keep untouched initial boot state for the very first test when it checks fresh boot defaults
        if self._fresh_boot and self._testMethodName == "test_e2e_01_boot_responsive_labels_and_days":
            type(self)._fresh_boot = False
            return
        type(self)._fresh_boot = False
        self._reset_replay_ui_state()

    def tearDown(self) -> None:
        new_c = self.console_errs[self._err_c0 :]
        new_p = self.page_errs[self._err_p0 :]
        self.assertEqual(new_c, [], f"Console errors in {self._testMethodName}: {new_c}")
        self.assertEqual(new_p, [], f"Page errors in {self._testMethodName}: {new_p}")

    def _reset_replay_ui_state(self) -> None:
        """Restore deterministic baseline UI state (1440x900, VI, 3D, default PA B, speed 5x, paused)."""
        page = self.page
        page.set_viewport_size({"width": 1440, "height": 900})
        page.evaluate(
            """() => {
              if (typeof stopVideoTour === 'function' && videoTour && videoTour.active) stopVideoTour();
              if (typeof stopFollowCam === 'function' && followCam && followCam.active) stopFollowCam();
              if (typeof setCleanViewMode === 'function' && cleanViewMode) setCleanViewMode(false);
              if (typeof isStageFullscreen === 'function' && isStageFullscreen()) {
                if (document.fullscreenElement) { document.exitFullscreen().catch(() => {}); }
                if (stageCardEl) stageCardEl.classList.remove('is-fullscreen');
                if (typeof syncFullscreenBtn === 'function') syncFullscreenBtn();
              }
              if (typeof setMeasureMode === 'function') setMeasureMode('off');
              if (typeof clearMeasurements === 'function') clearMeasurements();
              const stPop = document.getElementById('station-pop');
              if (stPop && !stPop.hidden && typeof closeStationPop === 'function') closeStationPop();
              const mcPop = document.getElementById('matecon-pop');
              if (mcPop && !mcPop.hidden && typeof closeMateconInspector === 'function') closeMateconInspector();
              if (typeof selectedStates !== 'undefined' && selectedStates.size) {
                selectedStates.clear();
                if (typeof syncLegendFilterUI === 'function') syncLegendFilterUI();
              }
              if (typeof currentLang !== 'undefined' && currentLang !== 'vi') {
                const viBtn = document.getElementById('btn-lang-vi');
                if (viBtn) viBtn.click();
              }
              const tab3d = document.getElementById('tab-3d');
              if (tab3d && tab3d.getAttribute('aria-selected') !== 'true') tab3d.click();
              const stdInv = document.getElementById('btn-std-inv');
              if (stdInv && stdInv.getAttribute('aria-pressed') !== 'true') stdInv.click();
              if (typeof setSpeed === 'function') setSpeed(5);
              playing = false;
              if (typeof syncPlayButtons === 'function') syncPlayButtons();
            }"""
        )
        cur_key = page.evaluate('() => currentKey')
        if cur_key != "4line_recommended":
            page.select_option("#scenario-select", "4line_recommended")
            page.wait_for_timeout(180)
        page.evaluate("() => { setCameraPreset('overview'); renderFrame(true); }")
        page.wait_for_timeout(80)

    def test_e2e_01_boot_responsive_labels_and_days(self) -> None:
        """Verify 5x default speed, responsive widths 375-1440px, 0-overlap 3D labels, watchlist, day switching, init=0 & inv/heat toggle."""
        page = self.page
        # Verify 5x speed button exists and is selected by default on both playback bars
        self.assertEqual(page.evaluate("() => speed"), 5, "Default playback speed must be 5x")
        self.assertEqual(page.locator('.playback-bar button[data-speed="5"]').get_attribute("aria-pressed"), "true")
        self.assertEqual(page.locator('#fs-playback-bar button[data-speed="5"]').get_attribute("aria-pressed"), "true")
        self.assertEqual(page.locator('.playback-bar button[data-speed="30"]').get_attribute("aria-pressed"), "false")

        # Zero horizontal overflow across 375, 768, 1024, 1440px (also exercises ResizeObserver!)
        for vw, vh in ((375, 812), (768, 1024), (1024, 768), (1440, 900)):
            page.set_viewport_size({"width": vw, "height": vh})
            page.wait_for_timeout(120)
            ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
            self.assertLessEqual(ov, 2, f"Horizontal overflow at {vw}px: {ov}px")

        # Verify crisp HTML-projected 3D labels (full unclipped CONVEYING ASSY), zero pairwise overlap across camera views, & 4 donuts
        lbl_texts = page.locator("#labels-3d .lbl-3d.is-line").all_text_contents()
        self.assertTrue(any("CONVEYING ASSY" in t for t in lbl_texts), f"Missing crisp 3D CONVEYING ASSY label: {lbl_texts}")
        self.assertEqual(page.locator("#donut-grid svg").count(), 4)
        for cam_name in ("overview", "warehouse", "upper", "lower", "station", "overview"):
            page.click(f'button[data-cam="{cam_name}"]')
            page.wait_for_timeout(120)
            overlaps = page.evaluate("""() => {
              const els = Array.from(document.querySelectorAll('#labels-3d .lbl-3d')).filter(el => el.style.display !== 'none');
              const rects = els.map(el => ({ t: el.textContent, r: el.getBoundingClientRect() }));
              const hits = [];
              for (let i = 0; i < rects.length; i++) {
                for (let j = i + 1; j < rects.length; j++) {
                  const a = rects[i].r, b = rects[j].r;
                  if (!(a.right <= b.left - 1 || b.right <= a.left - 1 || a.bottom <= b.top - 1 || b.bottom <= a.top - 1)) {
                    hits.push([rects[i].t, rects[j].t]);
                  }
                }
              }
              return hits;
            }""")
            self.assertEqual(overlaps, [], f"3D label overlap in cam={cam_name}: {overlaps}")
        # Verify #btn-toggle-alerts hides/shows alert pills cleanly
        page.click("#btn-toggle-alerts")
        page.wait_for_timeout(80)
        self.assertEqual(page.locator("#btn-toggle-alerts").get_attribute("aria-pressed"), "false")
        vis_alerts_off = page.evaluate("() => Array.from(document.querySelectorAll('#labels-3d .lbl-3d.is-alert')).filter(e => e.style.display !== 'none').length")
        self.assertEqual(vis_alerts_off, 0)
        page.click("#btn-toggle-alerts")
        page.wait_for_timeout(80)
        self.assertEqual(page.locator("#btn-toggle-alerts").get_attribute("aria-pressed"), "true")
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
        page.wait_for_function("() => currentKey === '4line_rec_init0' && Boolean(DES_TRACES.scenarios['4line_rec_init0'])", timeout=30000)
        page.wait_for_timeout(120)
        self.assertIn("07:45:00", page.locator("#clock-readout").text_content() or "")
        self.assertFalse(page.locator("#startup-box").is_hidden())
        self.assertTrue(page.locator("#startup-box").evaluate("el => el.classList.contains('is-crit')"))
        page.select_option("#scenario-select", "4line_recommended")
        page.wait_for_function("() => currentKey === '4line_recommended' && Boolean(DES_TRACES.scenarios['4line_recommended'])", timeout=30000)
        page.wait_for_timeout(120)
        self.assertFalse(page.locator("#startup-box").evaluate("el => el.classList.contains('is-crit')"))
        # Verify STD color mode toggle (inv <-> heat)
        page.click("#btn-std-heat")
        self.assertEqual(page.locator("#btn-std-heat").get_attribute("aria-pressed"), "true")
        page.click("#btn-std-inv")
        self.assertEqual(page.locator("#btn-std-inv").get_attribute("aria-pressed"), "true")

    def test_e2e_02_3d_mechanical_fidelity_and_equipment(self) -> None:
        """Verify 1-way conveyor, ACR left-hand fork 3 cases, CTU simultaneous dual-arm swap, Pt1 orthogonal docking, 4-line Detail layout, Matecon & D-Broad chargers."""
        page = self.page
        save_shots = self.save_shots
        # Verify Warehouse & Close-up K-Station camera presets + zero box overlap on 1-way clockwise conveyor ring
        page.click('button[data-cam="warehouse"]')
        page.wait_for_timeout(120)
        self.assertEqual(page.locator('button[data-cam="warehouse"]').get_attribute("aria-pressed"), "true")
        conv_min_d = page.evaluate("""() => {
          let minD = 999, badYaw = 0;
          for (let t = 600; t <= 12000; t += 180) {
            const st = evalConveyorState(currentVisIdx, t);
            for (const b of st.boxes) {
              if (Math.abs(b.yaw) > 1e-4) badYaw++;
            }
            const ring = st.boxes.filter(b => !b.isEmpty && b.x >= -64.45 && b.x <= -61.95);
            for (let i = 0; i < ring.length; i++) {
              for (let j = i + 1; j < ring.length; j++) {
                const d = Math.hypot(ring[i].x - ring[j].x, ring[i].z - ring[j].z);
                if (d < minD) minD = d;
              }
            }
          }
          return { minD, badYaw };
        }""")
        self.assertEqual(conv_min_d["badYaw"], 0, f"Conveyor Oricon box rotated sideways (yaw!=0): {conv_min_d}")
        self.assertGreaterEqual(conv_min_d["minD"], 0.65, f"Conveyor ring box overlap detected: min_dist={conv_min_d['minD']:.3f} m")

        # Verify 3D ACR Left-Hand-Only fork (+X local):
        #   1) Conveyor port (@Exit/@Enter): straight SOUTH (yaw=0, ZERO 180° spin) + forkX > 0 (+X East onto conveyor)
        #   2) LEFT-side rack (rx < x, East face): straight NORTH (yaw=PI, 1-pass) + forkX > 0 (-X West into left rack)
        #   3) RIGHT-side rack (rx > x, West face): facing SOUTH (yaw=0, Pass 2) + forkX > 0 (+X East into right rack)
        acr_3d_chk = page.evaluate("""() => {
          const sc = DES_TRACES.scenarios[currentKey];
          const rkXs = (DES_TRACES.geometry.warehouse && DES_TRACES.geometry.warehouse.ams_rack_xs)
            || [-90.35, -87.50, -84.65, -81.80, -77.50, -74.65, -71.80, -68.95];
          let convSample = null, leftRackSample = null, rightRackSample = null;
          for (const v of sc.vehicles) {
            if (v.fleet !== 'ACR') continue;
            for (const s of v.segs) {
              if (s[2] !== 3 || (s[1] - s[0]) < 10) continue;
              const note = noteText(s[6]);
              const px = s[3][0], pz = s[3][1];
              if (!convSample && Math.abs(px - (-65.80)) < 0.45 && Math.abs(pz) < 20.5 && /@(Exit|Enter)/.test(note)) {
                convSample = { v, tMid: (s[0] + s[1]) * 0.5, note };
              }
              const m = note.match(/\\bR(\\d+)\\b/);
              if (m && Math.abs(pz) < 22.0) {
                const rx = rkXs[parseInt(m[1], 10) - 1];
                if (!leftRackSample && rx < px) leftRackSample = { v, tMid: (s[0] + s[1]) * 0.5, note, rx, px };
                if (!rightRackSample && rx > px) rightRackSample = { v, tMid: (s[0] + s[1]) * 0.5, note, rx, px };
              }
              if (convSample && leftRackSample && rightRackSample) break;
            }
            if (convSample && leftRackSample && rightRackSample) break;
          }
          const prevT = simTime;
          const inspect = samp => {
            if (!samp) return null;
            simTime = samp.tMid;
            renderFrame(true);
            const e = vehicleMeshes[samp.v.id];
            return {
              note: samp.note,
              yaw: e ? e.holder.rotation.y : null,
              forkX: (e && e.acrFork) ? e.acrFork.position.x : null,
            };
          };
          const out = {
            conv: inspect(convSample),
            leftRack: inspect(leftRackSample),
            rightRack: inspect(rightRackSample),
          };
          simTime = prevT;
          renderFrame(true);
          return out;
        }""")
        self.assertIsNotNone(acr_3d_chk["conv"], "No ACR conveyor port handover found")
        self.assertAlmostEqual(acr_3d_chk["conv"]["yaw"], 0.0, places=3, msg=f"ACR spun at conveyor port (must stay straight SOUTH yaw=0): {acr_3d_chk['conv']}")
        self.assertGreater(acr_3d_chk["conv"]["forkX"], 0.30, f"ACR conveyor left-hand fork (+X) did not extend East: {acr_3d_chk['conv']}")
        self.assertIsNotNone(acr_3d_chk["leftRack"], "No ACR left-of-aisle (East face) pick/put found")
        self.assertAlmostEqual(acr_3d_chk["leftRack"]["yaw"], math.pi, places=3, msg=f"ACR on LEFT-side rack must head NORTH (yaw=PI, 1-pass): {acr_3d_chk['leftRack']}")
        self.assertGreater(acr_3d_chk["leftRack"]["forkX"], 0.30, f"ACR left-hand fork (+X) did not extend West into left rack: {acr_3d_chk['leftRack']}")
        self.assertIsNotNone(acr_3d_chk["rightRack"], "No ACR right-of-aisle (West face) pick/put found")
        self.assertAlmostEqual(acr_3d_chk["rightRack"]["yaw"], 0.0, places=3, msg=f"ACR on RIGHT-side rack must face SOUTH (yaw=0, Pass 2): {acr_3d_chk['rightRack']}")
        self.assertGreater(acr_3d_chk["rightRack"]["forkX"], 0.30, f"ACR left-hand fork (+X) did not extend East into right rack: {acr_3d_chk['rightRack']}")

        page.click('button[data-cam="station"]')
        page.wait_for_timeout(120)
        self.assertEqual(page.locator('button[data-cam="station"]').get_attribute("aria-pressed"), "true")
        # Verify CTU simultaneous dual-arm (upper + lower) extension & counter-moving swap at STD midpoint
        ctu_dual_chk = page.evaluate("""() => {
          const sc = DES_TRACES.scenarios[currentKey];
          const sw = currentVisIdx.vRaw.find(r => r[0] === 0 && (r[2] - r[1]) >= 80);
          if (!sw) return { found: false };
          const vObj = sc.vehicles[sw[4]];
          const midT = ((sw[1] + sw[2]) * 0.5) / 10.0;
          const prevT = simTime;
          simTime = midT;
          renderFrame(true);
          const entry = vehicleMeshes[vObj.id];
          const res = {
            found: true,
            veh: vObj.id,
            upperX: entry && entry.ctuUpperFork ? entry.ctuUpperFork.position.x : 0,
            lowerX: entry && entry.ctuLowerFork ? entry.ctuLowerFork.position.x : 0,
            staticFullVis: entry ? entry.cargoNodes.full.some(n => n.visible) : true,
            staticEmptyVis: entry ? entry.cargoNodes.empty.some(n => n.visible) : true,
          };
          simTime = (sw[2] + 50) / 10.0;
          renderFrame(true);
          res.afterUpperX = entry && entry.ctuUpperFork ? entry.ctuUpperFork.position.x : -1;
          res.afterLowerX = entry && entry.ctuLowerFork ? entry.ctuLowerFork.position.x : -1;
          simTime = prevT;
          renderFrame(true);
          return res;
        }""")
        self.assertTrue(ctu_dual_chk["found"], "No CTU swap event found in trace")
        self.assertGreater(abs(ctu_dual_chk["upperX"]), 0.42, f"CTU upper arm did not extend to flush STD: {ctu_dual_chk}")
        self.assertAlmostEqual(ctu_dual_chk["upperX"], ctu_dual_chk["lowerX"], places=4, msg=f"CTU arms not simultaneous: {ctu_dual_chk}")
        self.assertFalse(ctu_dual_chk["staticFullVis"], "Static CTU full box should hide during active swap")
        self.assertFalse(ctu_dual_chk["staticEmptyVis"], "Static CTU empty box should hide during active swap")

        # Verify CTU at Point 1 (Cửa xuất CTU) docks strictly orthogonally (NORTH, yaw=PI) clear of Pt1 conveyor
        ctu_pt1_chk = page.evaluate("""() => {
          const sc = DES_TRACES.scenarios[currentKey];
          let found = null;
          for (const v of sc.vehicles) {
            if (v.fleet !== 'CTU') continue;
            for (const s of v.segs) {
              if (s[2] === 3 && s[3].length === 2 && Math.abs(s[3][0] - (-59.90)) < 0.5 && Math.abs(s[3][1] - 4.0) < 0.5 && (s[1] - s[0]) >= 8) {
                found = { v, tMid: (s[0] + s[1]) * 0.5 };
                break;
              }
            }
            if (found) break;
          }
          if (!found) return { found: false };
          const prevT = simTime;
          simTime = found.tMid;
          renderFrame(true);
          const ev = evalVehicleAt(found.v, found.tMid);
          const entry = vehicleMeshes[found.v.id];
          const res = {
            found: true,
            x: ev.x,
            z: ev.z,
            yaw: ev.yaw,
            upperX: entry && entry.ctuUpperFork ? entry.ctuUpperFork.position.x : 0,
            lowerX: entry && entry.ctuLowerFork ? entry.ctuLowerFork.position.x : 0,
          };
          simTime = prevT;
          renderFrame(true);
          return res;
        }""")
        self.assertTrue(ctu_pt1_chk["found"], "No CTU Point-1 pickup dwell found in trace")
        self.assertGreater(ctu_pt1_chk["x"] - 0.40, -60.49, f"CTU clips VirtualExit (Pt1): {ctu_pt1_chk}")
        self.assertAlmostEqual(abs(ctu_pt1_chk["yaw"]), math.pi, places=3, msg=f"CTU not straight NORTH at Pt1: {ctu_pt1_chk}")
        self.assertGreater(ctu_pt1_chk["upperX"], 0.40, f"CTU upper left-side arm did not extend at Pt1: {ctu_pt1_chk}")
        self.assertAlmostEqual(ctu_pt1_chk["lowerX"], 0.0, places=4, msg=f"CTU lower arm should stay retracted at Pt1: {ctu_pt1_chk}")
        self.assertEqual(ctu_dual_chk["afterUpperX"], 0)
        self.assertEqual(ctu_dual_chk["afterLowerX"], 0)

        # Verify Detail layout 4-line 3D fidelity: AGV bay behind Giá Ori (not operator), K10 inverted East, FUSER-only special props, Takt 115s
        st_chk = page.evaluate("""() => {
          const all = stationList3d;
          const k10East = all.filter(s => s.std_num === 10 && s.stdSide === 'E' && s.stdX > s.wbX).length;
          const agvBehindOp = all.filter(s => Math.abs(s.agvX - s.opX) < 0.65).length;
          const agvOnStdCol = all.filter(s => Math.abs(s.agvX - s.rearX) <= 0.14 && Math.abs(s.agvX - s.stdX) <= 0.28).length;
          const fuserSpec = all.filter(s => s.unit === 'FUSER' && s.specEquip).map(s => s.specEquip).sort();
          const otherSpec = all.filter(s => s.unit !== 'FUSER' && s.specEquip).length;
          return { total: all.length, k10East, agvBehindOp, agvOnStdCol, fuserSpec, otherSpec };
        }""")
        self.assertEqual(st_chk["total"], 80)
        self.assertEqual(st_chk["k10East"], 4, f"All 4 K10 stations must invert STD to East: {st_chk}")
        self.assertEqual(st_chk["agvBehindOp"], 0, f"AGV bay must never sit behind operator heels: {st_chk}")
        self.assertEqual(st_chk["agvOnStdCol"], 80, f"AGV bay must align with STD/Giá Ori column: {st_chk}")
        self.assertEqual(
            st_chk["fuserSpec"],
            ["k17_press_chk", "k19_unit_clean", "k20_final_chk", "k7_clean_glue", "k9_glue"],
        )
        self.assertEqual(st_chk["otherSpec"], 0, f"Special FUSER machines must not appear on other 3 lines: {st_chk}")
        self.assertIn("Takt 115s", page.locator("#clock-readout").text_content() or "")


        # Verify 2 Matecon PCs (ACR left, CTU right), live inspector popup & 5 low DAIHEN D-Broad wireless chargers
        self.assertEqual(page.evaluate("() => mateconPickList3d.length"), 2)
        chg_chk = page.evaluate(
            """() => chargerGroups3d.map(g => {
                g.updateMatrixWorld(true);
                const b = new THREE.Box3().setFromObject(g);
                return { id: g.userData.chargerId, model: g.userData.chargerModel, maxY: +b.max.y.toFixed(3) };
            })"""
        )
        self.assertEqual(len(chg_chk), 5, f"Expected 5 D-Broad chargers, got: {chg_chk}")
        for ch in chg_chk:
            self.assertEqual(ch["model"], "D-Broad")
            self.assertLessEqual(ch["maxY"], 0.70, f"Charger {ch['id']} too tall (must be low D-Broad stand): {ch}")
        page.evaluate("() => openMateconInspector('matecon_acr')")
        self.assertFalse(page.locator("#matecon-pop").is_hidden())
        self.assertIn("YY2_Z151.002.006", page.locator("#matecon-pop").text_content() or "")
        page.click("#btn-mc-switch")
        self.assertIn("YY2_Z152.002.007", page.locator("#matecon-pop").text_content() or "")
        page.keyboard.press("Escape")
        self.assertTrue(page.locator("#matecon-pop").is_hidden())

        page.click('button[data-cam="overview"]')
        page.wait_for_timeout(100)
        if save_shots:
            Path(save_shots).mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(Path(save_shots) / "01_replay_3d.png"), full_page=False)


    def test_e2e_03_2d_canvas_whatif_and_analytics(self) -> None:
        """Verify 2D top-down canvas, 4-line dropdown, pure-JS What-If simulator (0 depot teleport), Analytics sub-tabs & SVG donut tooltips/filters."""
        page = self.page
        save_shots = self.save_shots
        # Switch to 2D Top-Down tab & verify visible canvas with no fallback overlay
        page.click("#tab-2d")
        page.wait_for_timeout(150)
        self.assertEqual(page.locator("#tab-2d").get_attribute("aria-selected"), "true")
        self.assertFalse(page.locator("#view-2d").evaluate("el => el.classList.contains('stage-hidden')"))
        self.assertTrue(page.locator("#webgl-fallback").is_hidden(), "WebGL fallback obscured 2D canvas")
        if save_shots:
            page.screenshot(path=str(Path(save_shots) / "02_replay_2d.png"), full_page=False)

        # Verify dropdown has only 4-line options (no confusing fuser23 entries) & jump-to-stop on init1
        opt_vals = page.locator("#scenario-select option").evaluate_all("els => els.map(e => e.value)")
        self.assertNotIn("fuser23_1x1", opt_vals)
        self.assertNotIn("fuser23_3x5", opt_vals)
        page.select_option("#scenario-select", "4line_rec_init1")
        page.wait_for_function("() => currentKey === '4line_rec_init1' && Boolean(DES_TRACES.scenarios['4line_rec_init1'])", timeout=30000)
        page.wait_for_timeout(100)
        self.assertFalse(page.locator("#btn-jump-stop").is_disabled())
        page.click("#btn-jump-stop")
        exp_stop = page.evaluate("() => DES_TRACES.scenarios['4line_rec_init1'].first_stop_s.toFixed(1) + ' s'")
        self.assertIn(exp_stop, page.locator("#clock-readout").text_content() or "")
        self.assertIn("Dừng line", page.locator("#card-calibration").text_content() or "")

        # Verify pure-JS in-browser What-If simulator: bump CTU 27 -> 32, switch straight to 3D, & verify 0 depot teleport + FIFO shifts
        page.click("#tab-whatif")
        page.wait_for_selector("#btn-apply-3d", timeout=10000)
        self.assertNotIn("serve_interactive", page.locator("#whatif-inner").text_content() or "")
        for _ in range(5):
            page.click('button[data-step-key="n_ctu"][data-step-dir="1"]')
        page.wait_for_function("() => Boolean(browserSimSnapshot && browserSimSnapshot.summary.fleet.CTU === 32)", timeout=15000)
        page.click("#tab-3d")
        page.wait_for_function("() => currentKey === 'custom_live' && activeView === '3d'", timeout=15000)
        page.wait_for_timeout(150)
        self.assertEqual(page.locator("#kpi-total").text_content(), "64 xe")
        self.assertIn("14 ACR, 32 CTU, 16 AGV, 2 AMM", page.locator("#kpi-split").text_content() or "")
        js_depot_chk = page.evaluate("""() => {
          const sc = DES_TRACES.scenarios.custom_live;
          if (!sc || !sc.vehicles) return { ok: false };
          let maxJump = 0, ctuShifts = 0, agvShifts = 0, ammShifts = 0, ctuEntries = 0, agvEntries = 0, ammEntries = 0;
          for (const v of sc.vehicles) {
            if (v.fleet !== 'CTU' && v.fleet !== 'AGV' && v.fleet !== 'AMM') continue;
            let px = v.home[0], pz = v.home[1];
            for (const sg of v.segs) {
              const pts = sg[3];
              const d = Math.hypot(pts[0] - px, pts[1] - pz);
              if (d > maxJump) maxJump = d;
              px = pts[pts.length - 2]; pz = pts[pts.length - 1];
              const nt = String(noteText(sg[6]) || '');
              if (nt.includes('dồn hàng bãi')) {
                if (v.fleet === 'CTU') ctuShifts++; else if (v.fleet === 'AGV') agvShifts++; else ammShifts++;
              } else if (nt.includes('→Bãi chờ')) {
                if (v.fleet === 'CTU') ctuEntries++; else if (v.fleet === 'AGV') agvEntries++; else ammEntries++;
              }
            }
          }
          return { ok: true, maxJump, ctuShifts, agvShifts, ammShifts, ctuEntries, agvEntries, ammEntries };
        }""")
        self.assertTrue(js_depot_chk["ok"])
        self.assertLessEqual(js_depot_chk["maxJump"], 0.25, f"In-browser JS DES depot teleport detected: {js_depot_chk}")
        self.assertGreater(js_depot_chk["ctuEntries"], 50, f"In-browser JS DES CTU must re-enter depot sequentially: {js_depot_chk}")
        self.assertGreater(js_depot_chk["ctuShifts"], 50, f"In-browser JS DES CTU must shift forward sequentially: {js_depot_chk}")
        self.assertGreater(js_depot_chk["agvEntries"], 20, f"In-browser JS DES AGV must re-enter depot sequentially: {js_depot_chk}")
        self.assertGreater(js_depot_chk["agvShifts"], 20, f"In-browser JS DES AGV must shift forward sequentially: {js_depot_chk}")
        self.assertGreater(js_depot_chk["ammEntries"], 10, f"In-browser JS DES AMM must re-enter depot sequentially: {js_depot_chk}")
        self.assertGreater(js_depot_chk["ammShifts"], 5, f"In-browser JS DES AMM must shift forward sequentially: {js_depot_chk}")

        # Switch to Analytics & Sensitivity tab & cycle sub-tabs
        page.click("#tab-analytics")
        page.wait_for_timeout(150)
        self.assertIn("58fd0720b39bcaf3", page.locator("#card-diff").text_content() or "")
        for tid in ("stab-q1", "stab-q2", "stab-q3", "stab-q4", "stab-amm", "stab-init", "stab-grids"):
            page.click(f"#{tid}")
            self.assertEqual(page.locator(f"#{tid}").get_attribute("aria-selected"), "true")
        page.click("#stab-init")
        self.assertIn("PULL", page.locator("#spanel-init").text_content() or "")
        page.click("#stab-grids")
        if save_shots:
            page.screenshot(path=str(Path(save_shots) / "03_analytics.png"), full_page=False)

        # Switch back to 2D Top-Down on Phương án B (59 xe) & verify interactive donut tooltips + state selector + blocking breakdown
        page.click("#tab-2d")
        page.select_option("#scenario-select", "4line_recommended")
        page.wait_for_function("() => currentKey === '4line_recommended' && Boolean(DES_TRACES.scenarios['4line_recommended'])", timeout=10000)
        page.wait_for_timeout(120)
        # Default: no hardcoded Chờ/Giao text under donuts when 0 states are selected
        ctu_meta_default = (page.locator('.donut-card[data-fleet="CTU"] .donut-meta').text_content() or "").strip()
        self.assertEqual(ctu_meta_default, "", f"Expected clean empty default donut-meta, got {ctu_meta_default!r}")
        # Hovering / focusing a specific CTU arc opens #donut-tip with exact % and previews in center
        ctu_loaded_arc = page.locator('.donut-arc[data-fleet="CTU"][data-state-idx="0"]')
        ctu_loaded_arc.scroll_into_view_if_needed()
        ctu_loaded_pct = ctu_loaded_arc.get_attribute("data-pct") or ""
        ctu_loaded_arc.focus()
        page.wait_for_timeout(100)
        self.assertFalse(page.locator("#donut-tip").is_hidden())
        tip_txt = page.locator("#donut-tip").text_content() or ""
        self.assertIn("CTU", tip_txt)
        self.assertIn(f"{ctu_loaded_pct}%", tip_txt)
        self.assertEqual(
            (page.locator('.donut-card[data-fleet="CTU"] .donut-center-val').text_content() or "").strip(),
            f"{ctu_loaded_pct}%",
        )
        tip_box = page.locator("#donut-tip").bounding_box()
        vp_w = page.evaluate("() => window.innerWidth")
        self.assertIsNotNone(tip_box)
        self.assertGreaterEqual(tip_box["x"], 0)
        self.assertLessEqual(tip_box["x"] + tip_box["width"], vp_w + 1)
        page.keyboard.press("Escape")
        page.wait_for_timeout(80)
        self.assertTrue(page.locator("#donut-tip").is_hidden())
        # Checking states in legend displays selected state % chips under all 4 donuts
        blk_cb = page.locator('#legend-grid input[data-state-idx="2"]')
        blk_cb.scroll_into_view_if_needed()
        blk_cb.check()
        page.locator('#legend-grid input[data-state-idx="0"]').check()
        page.wait_for_timeout(120)
        self.assertFalse(page.locator("#btn-state-all").is_hidden())
        self.assertEqual(page.locator('#donut-grid .donut-chip').count(), 8)
        self.assertTrue(page.locator("#blocking-box").evaluate("el => el.classList.contains('is-focus')"))
        blk_txt = page.locator("#blocking-box").text_content() or ""
        self.assertIn("DLP", blk_txt)
        page.click("#btn-state-all")
        page.wait_for_timeout(80)
        self.assertTrue(page.locator("#btn-state-all").is_hidden())
        self.assertEqual(page.locator('#donut-grid .donut-chip').count(), 0)


    def test_e2e_04_issues_tab_bilingual_and_fast_jump(self) -> None:
        """Verify Issues & Discussion tab live metrics, glossary, PA A/B/C counts, JP wording hygiene & Soi 3D jump to #station-pop."""
        page = self.page
        # Verify Issues & Discussion tab (live 7 fast parts under +2xTakt formula, live DES_REPORT metrics, zero typos/jargon, VI/JA, jump to 3D)
        page.click("#tab-issues")
        page.wait_for_timeout(120)
        self.assertEqual(page.locator("#tab-issues").get_attribute("aria-selected"), "true")
        issues_txt_vi = page.locator("#issues-inner").text_content() or ""
        expected_fast_codes_b = (
            "3V2L700140", "3V2ND29010", "3V2ND00080", "3V2ND29040",
            "3V2XC29011", "3V2L712010", "3V2L711100",
        )
        for code in expected_fast_codes_b:
            self.assertIn(code, issues_txt_vi, f"Missing PA B fast part {code} in Issues tab")
        # Compute live DES_REPORT tokens dynamically so Issues tab stays strictly synced to des_report.json
        rep_live = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
        pkg_b_live = next(p for p in rep_live["packages"] if p.get("key") == "4line_recommended")
        q6_rigid_live = next(r for r in rep_live["sensitivity"]["q6_fast11_racks"] if r.get("key") == "fast11_rigid")
        q4_85_live = next(r for r in rep_live["sensitivity"]["q4_ctu_availability"] if abs(r["params"]["ctu_availability"] - 0.85) < 0.01)

        def _fmt1_vi(val: float) -> str:
            return f"{val:.1f}".replace(".", ",")

        def _fmt1_ja(val: float) -> str:
            return f"{val:.1f}"

        live_nums = (
            float(q6_rigid_live["stops"]["mean_total"]),
            float(pkg_b_live["doorway"]["peak_passages_per_h"]),
            float(q4_85_live["stops"]["mean_total"]),
            float(pkg_b_live["blocked_by_segment"]["LOWER_DLP"]["total_min_per_shift"]),
            float(pkg_b_live["blocked_by_segment"]["UPPER_CONVEYING"]["total_min_per_shift"]),
        )
        self.assertEqual(page.locator("#issues-inner .fast-table tbody tr").count(), 7)
        for live_tok in (*(_fmt1_vi(v) for v in live_nums), "camera đơn sắc", "2×Takt"):
            self.assertIn(live_tok, issues_txt_vi, f"Issues tab missing live synced metric/text {live_tok!r}")
        for banned in ("PTHTCT", "KDC", "WG-5", "ControlPoint", "ROP", "SKU", "điểm mù", "Điểm mù", "Excel khách hàng", "ngàymera", "tải ngàyo", "396,2", "230,4", "1.294", "846,5", "1,15 × P95", "trigger"):
            self.assertNotIn(banned, issues_txt_vi, f"Forbidden jargon/stale text {banned!r} in Issues tab (VI)")
        # Expandable glossary box inside Issues tab should toggle open and stay legible
        self.assertFalse(page.locator("#issues-glossary-box").evaluate("el => el.open"))
        page.click("#issues-glossary-box summary")
        page.wait_for_timeout(80)
        self.assertTrue(page.locator("#issues-glossary-box").evaluate("el => el.open"))
        self.assertGreaterEqual(page.locator("#issues-glossary-box .glossary-item").count(), 8)
        page.click("#issues-glossary-box summary")
        page.wait_for_timeout(60)
        page.click('#issues-inner [data-fast-mode="CTU"]')
        self.assertEqual(page.locator("#issues-inner .fast-table tbody tr").count(), 4)
        page.click('#issues-inner [data-fast-mode="AGV"]')
        self.assertEqual(page.locator("#issues-inner .fast-table tbody tr").count(), 3)
        page.click('#issues-inner [data-fast-mode="all"]')
        self.assertEqual(page.locator("#issues-inner .fast-table tbody tr").count(), 7)
        # Verify PA A and PA C plan toggles match exact +2xTakt formula counts (7 parts across A/B/C)
        page.click('#issues-inner [data-fast-plan="A"]')
        self.assertEqual(page.locator("#issues-inner .fast-table tbody tr").count(), 7)
        page.click('#issues-inner [data-fast-plan="C"]')
        self.assertEqual(page.locator("#issues-inner .fast-table tbody tr").count(), 7)
        page.click('#issues-inner [data-fast-plan="B"]')
        self.assertEqual(page.locator("#issues-inner .fast-table tbody tr").count(), 7)
        # Check JP language in Issues tab
        page.click("#btn-lang-ja")
        page.wait_for_timeout(120)
        issues_txt_ja = page.locator("#issues-inner").text_content() or ""
        self.assertIn("検討課題", page.locator("#tab-issues").text_content() or "")
        self.assertIn("3V2L700140", issues_txt_ja)
        self.assertIn("3V2XC29011", issues_txt_ja)
        for live_ja in (*(_fmt1_ja(v) for v in live_nums), "2×タクト"):
            self.assertIn(live_ja, issues_txt_ja, f"Issues tab (JA) missing live synced metric {live_ja!r}")
        for banned in ("PTHTCT", "KDC", "WG-5", "ControlPoint", "ROP", "SKU", "盲点", "顧客Excel", "396.2", "230.4", "1,294", "846.5", "1.15×P95"):
            self.assertNotIn(banned, issues_txt_ja, f"Forbidden jargon/stale text {banned!r} in Issues tab (JA)")
        page.click("#btn-lang-vi")
        page.wait_for_timeout(80)
        # Jump directly from first fast part (3V2L700140 @ CONVEYING ASSY|STD6) to 3D inspector
        page.click('#issues-inner [data-jump-st="CONVEYING ASSY|STD6"]')
        page.wait_for_timeout(140)
        self.assertEqual(page.locator("#tab-3d").get_attribute("aria-selected"), "true")
        std6_txt = page.locator("#std-insp-box").text_content() or ""
        self.assertIn("3V2L700140", std6_txt)
        self.assertIn("ORI + 非ORI", std6_txt)
        self.assertIn("11 thùng ngoài Cellcon", std6_txt)

        # Verify clicking ANY K bay (including yellow K8 floor badge at z=st.z+dir*2.42) opens live #station-pop with threshold indicators
        self.assertFalse(page.locator("#station-pop").is_hidden(), "Soi 3D jump should open floating #station-pop")
        page.keyboard.press("Escape")
        page.wait_for_timeout(80)
        self.assertTrue(page.locator("#station-pop").is_hidden(), "Escape must close #station-pop")
        self.assertFalse(page.evaluate("() => Boolean(selectedStationHighlight3d && selectedStationHighlight3d.visible)"))


    def test_e2e_05_station_popup_rear_racks_and_pull_modes(self) -> None:
        """Verify K8 floor badge click -> #station-pop, K8->K9 filter, dynamic 1T-3T/aux racks, 72 KIT bridges, 8 gantries, 1-box PULL & 3D SKU beacon."""
        page = self.page
        save_shots = self.save_shots
        # Project CONVEYING ASSY K8 yellow floor badge (z = st.z + dir*2.42) to screen px & click via real mouse
        k8_pt = page.evaluate("""() => {
          const st = stationByKey['CONVEYING ASSY|STD8'];
          focusCameraOn(st.x + 1.0, st.z + 1.2, 10.5, 11.5);
          camera.updateMatrixWorld(true);
          const v = new THREE.Vector3(st.wbX, 0.09, st.z + st.dir * 2.42);
          v.project(camera);
          const r = renderer.domElement.getBoundingClientRect();
          return {
            x: r.left + (v.x * 0.5 + 0.5) * r.width,
            y: r.top + (-v.y * 0.5 + 0.5) * r.height,
            nSkus: (currentInvIdx.byStation['CONVEYING ASSY|STD8'] || []).length,
          };
        }""")
        page.mouse.click(k8_pt["x"], k8_pt["y"])
        page.wait_for_timeout(160)
        self.assertFalse(page.locator("#station-pop").is_hidden(), "Clicking yellow K8 floor badge must open #station-pop")
        pop_k8_txt = page.locator("#station-pop").text_content() or ""
        self.assertIn("K8", pop_k8_txt)
        self.assertIn("CONVEYING ASSY", pop_k8_txt)
        self.assertEqual(page.locator("#station-pop .st-part-card").count(), k8_pt["nSkus"])
        self.assertEqual(page.locator("#station-pop .st-bar-thresh").count(), k8_pt["nSkus"])
        self.assertTrue(page.evaluate("() => Boolean(selectedStationHighlight3d && selectedStationHighlight3d.visible)"))
        for banned in ("ROP", "SKU", "ControlPoint", "PTHTCT", "KDC", "WG-5"):
            self.assertNotIn(banned, pop_k8_txt, f"Forbidden jargon {banned!r} in #station-pop (VI)")

        # Step K8 -> K9 via next button & verify threshold filter at a moment when a K9/K8 part reaches threshold
        page.click('#station-pop [data-st-act="next"]')
        page.wait_for_timeout(120)
        pop_k9_txt = page.locator("#station-pop").text_content() or ""
        self.assertIn("K9", pop_k9_txt)
        self.assertIn("STD9", pop_k9_txt)
        # Jump to first order timestamp of any part on K9 so at least 1 part is visibly at/below threshold
        has_thresh = page.evaluate("""() => {
          const ids = currentInvIdx.byStation['CONVEYING ASSY|STD9'] || [];
          let bestT = null;
          for (const id of ids) {
            const ords = currentInvIdx.ordersBySku[id] || [];
            if (ords.length && (bestT === null || ords[0] < bestT)) bestT = ords[0];
          }
          if (bestT !== null) { simTime = bestT + 5; renderFrame(true); return true; }
          return false;
        }""")
        if has_thresh:
            page.wait_for_timeout(120)
            self.assertGreaterEqual(page.locator("#station-pop .st-part-card.st-s1, #station-pop .st-part-card.st-s2").count(), 1)
            page.click('#station-pop [data-st-filter="thresh"]')
            page.wait_for_timeout(80)
            self.assertGreaterEqual(page.locator("#station-pop .st-part-card").count(), 1)
            page.click('#station-pop [data-st-filter="all"]')
            page.wait_for_timeout(80)
        # Verify JA translation inside #station-pop has zero banned jargon
        page.click("#btn-lang-ja")
        page.wait_for_timeout(100)
        pop_ja_txt = page.locator("#station-pop").text_content() or ""
        self.assertIn("発注点", pop_ja_txt)
        for banned in ("ROP", "SKU", "ControlPoint", "PTHTCT", "KDC", "WG-5"):
            self.assertNotIn(banned, pop_ja_txt, f"Forbidden jargon {banned!r} in #station-pop (JA)")
        page.click("#btn-lang-vi")
        page.wait_for_timeout(80)
        page.keyboard.press("Escape")
        page.wait_for_timeout(80)
        self.assertTrue(page.locator("#station-pop").is_hidden())

        # Verify 3D dynamic rear racks (1T/2T/3T + 12 aux racks), 72 inter-station KIT bridges, 8 overhead KIT pulley gantries, 80 gliding KIT trays & dark-green totes
        rack3d_chk = page.evaluate("""() => {
          const prevT = simTime;
          simTime = 50; renderFrame(true);
          const kitCnt = poolKitTray ? poolKitTray.parts[0].im.count : -1;
          const m50 = new THREE.Matrix4();
          poolKitTray.parts[0].im.getMatrixAt(4, m50);
          const x50 = new THREE.Vector3().setFromMatrixPosition(m50).x;
          simTime = 109.0; renderFrame(true);
          const m109k10 = new THREE.Matrix4(), m109k20 = new THREE.Matrix4();
          poolKitTray.parts[0].im.getMatrixAt(9, m109k10);
          poolKitTray.parts[0].im.getMatrixAt(19, m109k20);
          const k10OverheadY = new THREE.Vector3().setFromMatrixPosition(m109k10).y;
          const k20OverheadY = new THREE.Vector3().setFromMatrixPosition(m109k20).y;
          const kitCradleCnt = poolKitCradle ? poolKitCradle.parts[0].im.count : -1;
          const kitCwCnt = poolKitCw ? poolKitCw.parts[0].im.count : -1;
          simTime = 111; renderFrame(true);
          const m111 = new THREE.Matrix4();
          poolKitTray.parts[0].im.getMatrixAt(4, m111);
          const x111 = new THREE.Vector3().setFromMatrixPosition(m111).x;
          const grnCnt = poolGreenTote ? poolGreenTote.parts[0].im.count : -1;
          simTime = 0; renderFrame(true);
          const getPoolPts = (pool) => {
            const pts = [];
            if (!pool || !pool.parts || !pool.parts.length) return pts;
            const im = pool.parts[0].im;
            const m = new THREE.Matrix4();
            const p = new THREE.Vector3();
            for (let i = 0; i < im.count; i++) {
              im.getMatrixAt(i, m);
              p.setFromMatrixPosition(m);
              pts.push([p.x, p.y, p.z]);
            }
            return pts;
          };
          const fullPts = getPoolPts(poolOriFull);
          const storedPts = [
            ...getPoolPts(poolOriRack),
            ...getPoolPts(poolAgvBlue),
            ...getPoolPts(poolGreenTote),
          ];
          const nonOriPts = [...getPoolPts(poolAgvBlue), ...getPoolPts(poolGreenTote)];
          let stdTopOccupied = 0;
          let oriCount = 0;
          let oriBadSlots = 0;
          let oriBlockedRender = 0;
          let nonOriCount = 0;
          let nonOriMissingPos2 = 0;
          let nonOriMissingPos3 = 0;
          let nonOriTooCloseAisle = 0;
          const hasPtNear = (pts, tx, ty, tz) => pts.some(pt => Math.abs(pt[0] - tx) < 0.09 && Math.abs(pt[1] - ty) < 0.06 && Math.abs(pt[2] - tz) < 0.09);
          const sampleChecks = {};
          for (const st of stationList3d) {
            const dFromCz = (ptZ) => st.dir * (ptZ - st.z);
            for (const pt of [...fullPts, ...storedPts]) {
              if (Math.abs(pt[0] - st.stdX) < 0.25 && pt[1] > 0.70 && dFromCz(pt[2]) >= 0.43 && dFromCz(pt[2]) <= 1.25) {
                stdTopOccupied++;
              }
            }
            const sMap = Object.values(getStationSkuSlotMap(st.stKey) || {});
            const halfOff = st.compactGia ? 0.185 : 0.21;
            const tallOff = st.stdSide === 'E' ? halfOff : -halfOff;
            const tallX = st.oriX + tallOff;
            const stdLowZ = st.stdZ + st.dir * 0.17;
            if (st.hasCtu) {
              oriCount++;
              if (sMap.some(sl => Math.abs(sl.x - st.stdX) < 0.25 && sl.y < 0.55 && dFromCz(sl.z) >= 0.43 && dFromCz(sl.z) <= 1.90)) {
                oriBadSlots++;
              }
              if (storedPts.some(pt => Math.abs(pt[0] - st.stdX) < 0.25 && pt[1] < 0.55 && dFromCz(pt[2]) >= 0.43 && dFromCz(pt[2]) <= 1.90)) {
                oriBlockedRender++;
              }
            } else if (st.hasAgv && !st.skipBridge) {
              nonOriCount++;
              const hasPos2 = sMap.some(sl => Math.abs(sl.x - tallX) < 0.06 && Math.abs(sl.y - 0.34) < 0.05 && Math.abs(sl.z - st.oriZ) < 0.06);
              const hasPos3 = sMap.some(sl => Math.abs(sl.x - st.stdX) < 0.06 && Math.abs(sl.y - 0.40) < 0.05 && Math.abs(sl.z - stdLowZ) < 0.06);
              if (!hasPos2) nonOriMissingPos2++;
              if (!hasPos3) nonOriMissingPos3++;
              if (sMap.some(sl => Math.abs(sl.x - st.stdX) < 0.25 && sl.y < 0.55 && dFromCz(sl.z) < 0.75)) {
                nonOriTooCloseAisle++;
              }
              if (st.stKey === 'IMAGE|STD2' || st.stKey === 'FUSER|STD5') {
                sampleChecks[st.stKey] = {
                  pos2Rendered: hasPtNear(nonOriPts, tallX, 0.34, st.oriZ),
                  pos3Rendered: hasPtNear(nonOriPts, st.stdX, 0.40, stdLowZ),
                };
              }
            }
          }
          simTime = prevT; renderFrame(true);
          return {
            r1: instRear1T ? instRear1T.parts[0].im.count : -1,
            r2: instRear2T ? instRear2T.parts[0].im.count : -1,
            r3: instRear3T ? instRear3T.parts[0].im.count : -1,
            aux: instAuxRack ? instAuxRack.parts[0].im.count : -1,
            auxBase: auxRackBaseCount,
            woodBr: instWoodBridge ? instWoodBridge.parts[0].im.count : -1,
            kanban3d: Object.keys(kanbanBoards3d || {}).length,
            kitBr: instKitBridge ? instKitBridge.parts[0].im.count : -1,
            kitStub: instKitStub ? instKitStub.parts[0].im.count : -1,
            kitGantry: instKitGantry ? instKitGantry.parts[0].im.count : -1,
            kitCradleCnt,
            kitCwCnt,
            k10OverheadY,
            k20OverheadY,
            kitCnt,
            kitDx: Math.abs(x111 - x50),
            grnCnt,
            k8OriYaw: Math.abs(stationByKey['CONVEYING ASSY|STD8'].oriLongYaw),
            k5FlushDiff: Math.abs((Math.abs(stationByKey['FUSER|STD5'].stdZ - stationByKey['FUSER|STD5'].z) - 0.410) - (Math.abs(stationByKey['FUSER|STD5'].wbZ - stationByKey['FUSER|STD5'].z) - 0.425)),
            k5AisleHalf: Math.abs(stationByKey['FUSER|STD5'].stdZ - stationByKey['FUSER|STD5'].z) - 0.410,
            k5ClearEscapeX: Math.abs(stationByKey['FUSER|STD6'].stdX - stationByKey['FUSER|STD5'].stdX) - 0.84,
            k5LowWingClear: Object.values(getStationSkuSlotMap('FUSER|STD5') || {}).every(sl => !(/Bên thấp/i.test(sl.locVi || '') && sl.y > 0.50)),
            stdTopOccupied,
            oriCount,
            oriBadSlots,
            oriBlockedRender,
            nonOriCount,
            nonOriMissingPos2,
            nonOriMissingPos3,
            nonOriTooCloseAisle,
            sampleChecks,
          };
        }""")
        # Real-factory side-column racks: 78 stations x (1x2T Giá Ori + 1x3T Giá AGV) = Ave 9 / Max 11 non-Cellcon, 600mm open escape
        self.assertEqual(rack3d_chk["r1"], 0, f"Side-column dual-rack spec replaces 1T with 2T+3T pair: {rack3d_chk}")
        self.assertEqual(rack3d_chk["r2"], 78, f"Expected 78 inner 2-tier flat Giá Ori side racks: {rack3d_chk}")
        self.assertEqual(rack3d_chk["r3"], 78, f"Expected 78 outer 3-tier open-pipe Giá AGV side racks: {rack3d_chk}")
        self.assertEqual(rack3d_chk["aux"], 0, f"Expected 0 legacy aux 2T->3T upgrade modules: {rack3d_chk}")
        self.assertEqual(rack3d_chk["woodBr"], 72, f"Expected 72 wooden WIP transfer bridges (18 x 4 lines, Photos 3 & 4): {rack3d_chk}")
        self.assertEqual(rack3d_chk["kanban3d"], 4, f"Expected 4 pole-mounted 3D Kanban TV boards (Photo 1): {rack3d_chk}")
        self.assertEqual(rack3d_chk["kitBr"], 72, f"Expected 72 inter-station KIT bridges (18 x 4 lines): {rack3d_chk}")
        self.assertEqual(rack3d_chk["kitStub"], 16, f"Expected 16 end KIT feeder stubs (4 corners x 4 lines): {rack3d_chk}")
        self.assertEqual(rack3d_chk["kitGantry"], 8, f"Expected 8 overhead KIT pulley gantries (2 ends x 4 lines): {rack3d_chk}")
        self.assertEqual(rack3d_chk["kitCradleCnt"], 16, f"Expected 16 animated pulley roller cradles: {rack3d_chk}")
        self.assertEqual(rack3d_chk["kitCwCnt"], 16, f"Expected 16 animated pulley counterweights: {rack3d_chk}")
        self.assertGreaterEqual(rack3d_chk["k10OverheadY"], 2.35, f"K10->K11 KIT tray must cross OVERHEAD above corridor at t=109s: {rack3d_chk}")
        self.assertGreaterEqual(rack3d_chk["k20OverheadY"], 2.35, f"K20->K1 KIT tray must return OVERHEAD above corridor at t=109s: {rack3d_chk}")
        self.assertEqual(rack3d_chk["kitCnt"], 80, f"Expected 80 KIT trays across 4 lines: {rack3d_chk}")
        self.assertGreater(rack3d_chk["kitDx"], 0.60, f"KIT tray did not glide along bridge between t=50s and t=111s: {rack3d_chk}")
        self.assertGreater(rack3d_chk["grnCnt"], 0, f"Expected dark-green crates on lower side racks: {rack3d_chk}")
        self.assertAlmostEqual(rack3d_chk["k8OriYaw"], 1.5707963, places=3, msg="STD Oricon must orient longitudinally (pi/2)")
        self.assertLessEqual(rack3d_chk["k5FlushDiff"], 0.015, f"STD must sit dead-flush with workbench front: {rack3d_chk}")
        self.assertAlmostEqual(rack3d_chk["k5AisleHalf"], 0.43, delta=0.01, msg=f"Center aisle must be 0.86 m (half=0.43 m): {rack3d_chk}")
        self.assertGreaterEqual(rack3d_chk["k5ClearEscapeX"], 0.60, f"Operator escape walkway must be >= 600 mm clear: {rack3d_chk}")
        self.assertEqual(rack3d_chk["stdTopOccupied"], 0, f"STD top tier must stay EMPTY at rest across all 80 stations: {rack3d_chk}")
        self.assertEqual(rack3d_chk["oriCount"], 55, f"Expected 55 K-stations with Oricon (37 mixed + 18 ORI-only): {rack3d_chk}")
        self.assertEqual(rack3d_chk["oriBadSlots"], 0, f"Oricon stations must reserve positions 1, 2, 3 EMPTY in slot map: {rack3d_chk}")
        self.assertEqual(rack3d_chk["oriBlockedRender"], 0, f"Oricon stations must render ZERO stored boxes in positions 1, 2, 3: {rack3d_chk}")
        self.assertEqual(rack3d_chk["nonOriCount"], 23, f"Expected 23 non-Oricon-only K-stations with side racks: {rack3d_chk}")
        self.assertEqual(rack3d_chk["nonOriMissingPos2"], 0, f"Non-Oricon-only stations must allow position 2 (tall T1): {rack3d_chk}")
        self.assertEqual(rack3d_chk["nonOriMissingPos3"], 0, f"Non-Oricon-only stations must allow position 3 (STD lower rear bay): {rack3d_chk}")
        self.assertEqual(rack3d_chk["nonOriTooCloseAisle"], 0, f"STD lower rear slot must stay clear of front aisle edge (|z-cz| >= 0.75 m): {rack3d_chk}")
        for sample_k in ("IMAGE|STD2", "FUSER|STD5"):
            self.assertTrue(rack3d_chk["sampleChecks"][sample_k]["pos2Rendered"], f"{sample_k} must render box at position 2: {rack3d_chk}")
            self.assertTrue(rack3d_chk["sampleChecks"][sample_k]["pos3Rendered"], f"{sample_k} must render box at position 3: {rack3d_chk}")
        self.assertTrue(rack3d_chk["k5LowWingClear"], "L-stepped improved rack low wing must stay 1-tier open above y=0.50m")

        page.click("#tab-issues")
        page.wait_for_timeout(100)
        self.assertEqual(page.locator("#issues-inner [data-run-fast11]").count(), 6)
        # Verify Unified Takt-115s Countdown PULL (1.15 x P95 LT): ~476 SKUs keep 1 box; only ~12 ultra-fast SKUs keep multi-box buffers
        bp_chk = page.evaluate("""() => {
          const skus = currentInvIdx ? currentInvIdx.skus : [];
          let oneBoxCnt = 0, oneBoxBadRop = 0;
          let multiCnt = 0, multiBadMax = 0, maxBuf = 0;
          for (const sk of skus) {
            if (sk.max_boxes === 1) {
              oneBoxCnt++;
              if (sk.rop >= sk.qty_box - 1e-6) oneBoxBadRop++;
            } else {
              multiCnt++;
              if (sk.rop < sk.qty_box - 1e-6) multiBadMax++;
              if (sk.max_boxes > maxBuf) maxBuf = sk.max_boxes;
            }
          }
          return { total: skus.length, oneBoxCnt, oneBoxBadRop, multiCnt, multiBadMax, maxBuf };
        }""")
        self.assertEqual(bp_chk["total"], 488)
        self.assertEqual(bp_chk["oneBoxCnt"], 481, f"Exactly 481 SKUs must hold only 1 box on station under +2xTakt: {bp_chk}")
        self.assertEqual(bp_chk["oneBoxBadRop"], 0, f"1-box SKUs must have rop < qty_box: {bp_chk}")
        self.assertEqual(bp_chk["multiCnt"], 7, f"Exactly 7 ultra-fast SKUs must keep multi-box buffers under +2xTakt: {bp_chk}")
        self.assertEqual(bp_chk["multiBadMax"], 0, f"Multi-box SKUs must have rop >= qty_box: {bp_chk}")
        self.assertEqual(bp_chk["maxBuf"], 5, f"Fastest SKU (3V2L700140) buffer must be 5 boxes under +2xTakt: {bp_chk}")

        # Verify 1-click strict 1-box-only scenario: ALL 488 SKUs strictly <= 1 box (max_boxes=1, init<=qty_box), rapid stops on fast SKUs & K6 popup clean
        page.click('#issues-inner [data-run-fast11="pull_box_place_1box"]')
        page.wait_for_function("() => currentKey === 'pull_box_place_1box'", timeout=30000)
        self.assertIsNotNone(page.evaluate("() => DES_TRACES.scenarios.pull_box_place_1box.first_stop_s"))
        self.assertFalse(page.locator("#station-pop").is_hidden())
        strict1b_chk = page.evaluate("""() => {
          const skus = currentInvIdx ? currentInvIdx.skus : [];
          let badMax = 0, badInit = 0, washer = null;
          for (const sk of skus) {
            if (sk.max_boxes !== 1) badMax++;
            if (sk.init_hand > sk.qty_box + 1e-6) badInit++;
            if (sk.part_no === '3V2HG12310') {
              const ev = evalSkuAt(currentInvIdx, sk.idx, simTime);
              washer = { maxB: sk.max_boxes, initB: sk.init_hand / sk.qty_box, curB: ev.boxes, rop: sk.rop };
            }
          }
          return { total: skus.length, badMax, badInit, washer };
        }""")
        self.assertEqual(strict1b_chk["total"], 488)
        self.assertEqual(strict1b_chk["badMax"], 0, f"pull_box_place_1box must enforce max_boxes===1 across all 488 SKUs: {strict1b_chk}")
        self.assertEqual(strict1b_chk["badInit"], 0, f"pull_box_place_1box must never init > 1.0 box on any SKU: {strict1b_chk}")
        self.assertIsNotNone(strict1b_chk["washer"])
        self.assertLessEqual(strict1b_chk["washer"]["curB"], 1.001, f"Slow AMM SKU 3V2HG12310 must stay <= 1.0 box in 1-box mode: {strict1b_chk['washer']}")
        k6_1b_txt = page.locator("#station-pop").text_content() or ""
        self.assertIn("Ép 1 thùng", k6_1b_txt)
        self.assertNotIn("Dự phòng (", k6_1b_txt, f"Strict 1-box mode must never mislabel any SKU as Dự phòng: {k6_1b_txt}")
        if save_shots:
            page.evaluate("() => window.scrollTo(0, 0)")
            page.wait_for_timeout(80)
            page.screenshot(path=str(Path(save_shots) / "07_k6_1box_strict_fix.png"), full_page=False)
        page.keyboard.press("Escape")
        page.wait_for_timeout(80)

        page.click("#tab-issues")
        page.wait_for_timeout(100)
        page.click('#issues-inner [data-run-fast11="fast11_three_tier"]')
        page.wait_for_function("() => currentKey === 'fast11_three_tier'", timeout=30000)
        self.assertEqual(page.evaluate("() => instAuxRack.parts[0].im.count"), 0, "Aux racks must hide in three_tier_only mode")

        page.click("#tab-issues")
        page.wait_for_timeout(100)
        page.click('#issues-inner [data-run-fast11="fast11_rigid"]')
        page.wait_for_function("() => currentKey === 'fast11_rigid'", timeout=30000)
        self.assertIsNotNone(page.evaluate("() => DES_TRACES.scenarios.fast11_rigid.first_stop_s"))

        # Restore default PA B flexible scenario & confirm hard 10-box/K ceiling (0 aux racks) + verify K1 lean PULL, call-time formula & 3D SKU box highlight
        page.select_option("#scenario-select", "4line_recommended")
        page.wait_for_function("() => currentKey === '4line_recommended'", timeout=30000)
        self.assertEqual(page.evaluate("() => instAuxRack.parts[0].im.count"), 0)

        page.evaluate("() => { window.scrollTo(0, 0); playing = false; syncPlayButtons(); simTime = 1440; openStationPop('CONVEYING ASSY|STD1', null, null, true); }")
        page.wait_for_timeout(160)
        k1_txt = page.locator("#station-pop").text_content() or ""
        self.assertIn("Giá hông", k1_txt, f"Station popup must display side-rack 600mm escape spec: {k1_txt}")
        self.assertIn("600 mm", k1_txt, f"Station popup must state 600 mm escape walkway: {k1_txt}")
        self.assertIn("11 thùng ngoài Cellcon", k1_txt, f"Station popup must state Max 11 non-Cellcon spec: {k1_txt}")
        self.assertIn("Gọi bù 1 thùng", k1_txt, "K1 SKUs must display plain 1-box replenishment tag")
        self.assertIn("Công thức ngưỡng gọi hàng", k1_txt, "Station popup must show transparent threshold formula")
        self.assertIn("Thời gian gọi xe kế tiếp", k1_txt, "Station popup must show transparent call-time formula")
        self.assertIn("Đường thông + 2×Takt", k1_txt, "Station popup formula must show agreed +2xTakt rule")
        self.assertNotIn("P95", k1_txt, "Station popup should avoid bare P95 jargon")
        self.assertNotIn("(LT ", k1_txt, "Station popup should avoid cryptic LT abbreviation")
        formula_metrics = page.evaluate("""() => {
          const pop = document.getElementById('station-pop');
          const box = pop ? pop.querySelector('.st-formula-box') : null;
          const code = box ? box.querySelector('code') : null;
          return {
            popW: pop ? pop.getBoundingClientRect().width : 0,
            boxFs: box ? parseFloat(getComputedStyle(box).fontSize) : 0,
            codeFs: code ? parseFloat(getComputedStyle(code).fontSize) : 0,
          };
        }""")
        self.assertGreaterEqual(formula_metrics["popW"], 500.0, f"Station popup should be wide & readable: {formula_metrics}")
        self.assertGreaterEqual(formula_metrics["boxFs"], 12.0, f"Formula box font must be >=12px: {formula_metrics}")
        self.assertGreaterEqual(formula_metrics["codeFs"], 12.0, f"Formula code font must be >=12px: {formula_metrics}")
        # Verify dynamic actual-trip & threshold formula for CTU (30 m/ph), AGV (instantaneous), and AMM (same-branch)
        page.evaluate("() => { simTime = 5400; renderFrame(true); openStationPop('CONVEYING ASSY|STD6', null, null, true); const idx = currentInvIdx.skus.findIndex(s => s.part_no === '3V2L700140'); if (idx >= 0) { selectedSkuIdx = idx; renderStationPop(DES_TRACES.scenarios[currentKey]); } }")
        page.wait_for_timeout(120)
        k6_form_txt = page.locator("#station-pop .st-formula-box").text_content() or ""
        for tok in ("3V2L700140", "160,0m", "30m/ph", "880s", "2×Takt(230s)", "1.110s", "10 pcs", "5 thùng", "CTU_"):
            self.assertIn(tok, k6_form_txt, f"K6 3V2L700140 threshold formula missing {tok!r}: {k6_form_txt}")
        self.assertNotIn("% th", k6_form_txt, f"K6 formula must use unified box units (not % th): {k6_form_txt}")
        page.evaluate("() => { openStationPop('CONVEYING ASSY|STD18', null, null, true); const idx = currentInvIdx.skus.findIndex(s => s.part_no === '3V2XC29011'); if (idx >= 0) { selectedSkuIdx = idx; renderStationPop(DES_TRACES.scenarios[currentKey]); } }")
        page.wait_for_timeout(120)
        k18_form_txt = page.locator("#station-pop .st-formula-box").text_content() or ""
        for tok in ("3V2XC29011", "104,0m", "Gom tức thời", "AGV_", "Cấp & thu vỏ 100s", "650s", "2×Takt(230s)", "880s", "8 pcs", "4 thùng"):
            self.assertIn(tok, k18_form_txt, f"K18 3V2XC29011 dynamic formula missing {tok!r}: {k18_form_txt}")
        for banned_agv in ("Cấp 43s", "Trạm trước", "Chờ gom 300s"):
            self.assertNotIn(banned_agv, k18_form_txt, f"AGV formula must not include {banned_agv!r}: {k18_form_txt}")
        page.evaluate("() => { const idx = currentInvIdx.skus.findIndex(s => s.part_no === '3V2A806250'); if (idx >= 0) { const sk = currentInvIdx.skus[idx]; openStationPop(sk.stKey, idx, null, true); } }")
        page.wait_for_timeout(120)
        amm_form_txt = page.locator("#station-pop .st-formula-box").text_content() or ""
        for tok in ("3V2A806250", "152,0m", "AMM_", "cùng nhánh", "k×127s", "1.000s", "2×Takt(230s)", "1.230s", "88 pcs", "1 thùng"):
            self.assertIn(tok, amm_form_txt, f"AMM 3V2A806250 dynamic formula missing {tok!r}: {amm_form_txt}")
        for banned_amm in ("Dự phòng 900s", "1.200s", "6×127s", "Thao tác 5×127s"):
            self.assertNotIn(banned_amm, amm_form_txt, f"AMM formula must not include {banned_amm!r}: {amm_form_txt}")
        # Verify slow/1-box SKU (302L711060: 4pcs/máy · 70pcs/thùng) uses unified 'th' units on both stock & threshold (no '% th')
        page.evaluate("() => { const idx = currentInvIdx.skus.findIndex(s => s.part_no === '302L711060'); if (idx >= 0) { const sk = currentInvIdx.skus[idx]; openStationPop(sk.stKey, idx, null, true); } }")
        page.wait_for_timeout(120)
        roller_pop_txt = page.locator("#station-pop").text_content() or ""
        for tok in ("4pcs/máy · 70pcs/thùng", "32 pcs (0,5 th)", "70pcs/thùng"):
            self.assertIn(tok, roller_pop_txt, f"302L711060 popup missing unified unit {tok!r}: {roller_pop_txt[:500]}")
        self.assertNotIn("% th", roller_pop_txt, f"302L711060 popup must not mix % th with decimal th: {roller_pop_txt[:500]}")
        self.assertNotIn("chiếc", roller_pop_txt, f"302L711060 popup must use pcs instead of chiếc: {roller_pop_txt[:500]}")
        # Restore K1 for screenshot / 3D SKU box check
        page.evaluate("() => { openStationPop('CONVEYING ASSY|STD1', null, null, true); }")
        page.wait_for_timeout(120)
        self.assertTrue(page.evaluate("() => Boolean(selectedSkuHighlight3d && selectedSkuHighlight3d.visible)"), "Selected SKU 3D box highlight must be visible")
        self.assertTrue(page.evaluate("() => Boolean(selectedSkuPin3d && selectedSkuPin3d.active)"), "Selected SKU 3D pin label must be active")
        if save_shots:
            page.screenshot(path=str(Path(save_shots) / "06_k1_lean_pull_sku_box.png"), full_page=False)
            # Capture Block 2 warehouse close-up showing Left-hand ACR + zero-spin conveyor port
            page.keyboard.press("Escape")
            page.wait_for_timeout(80)
            page.evaluate("""() => {
              const sc = DES_TRACES.scenarios[currentKey];
              let tShow = 2400;
              for (const v of sc.vehicles) {
                if (v.fleet !== 'ACR') continue;
                const s = v.segs.find(sg => sg[2] === 3 && Math.abs(sg[3][0] - (-65.80)) < 0.45 && sg[3][1] > 1.0 && sg[3][1] < 19.0 && /@(Exit|Enter)/.test(noteText(sg[6])));
                if (s) { tShow = (s[0] + s[1]) * 0.5; break; }
              }
              simTime = tShow;
              focusCameraOn(-72.0, 10.5, 16.0, 18.0);
              renderFrame(true);
            }""")
            page.wait_for_timeout(140)
            page.screenshot(path=str(Path(save_shots) / "05_acr_left_hand_closeup.png"), full_page=False)
        else:
            page.keyboard.press("Escape")
            page.wait_for_timeout(80)


    def test_e2e_06_fullscreen_playback_and_keyboard_shortcuts(self) -> None:
        """Verify fullscreen floating bar, Space zero focus trap, Arrow +/-5s & Shift +/-60s, speed sync & 0 label overlap in fullscreen."""
        page = self.page
        save_shots = self.save_shots
        # Verify fullscreen floating playback bar + Space play/pause (zero focus trap) + ArrowLeft/ArrowRight ±5s & Shift ±60s
        page.evaluate("() => { playing = false; syncPlayButtons(); simTime = 1200; renderFrame(true); }")
        self.assertTrue(page.locator("#fs-playback-bar").is_hidden(), "Fullscreen bar must stay hidden in normal view")
        page.click("#btn-fullscreen")
        page.wait_for_timeout(150)
        self.assertTrue(page.evaluate("() => isStageFullscreen()"), "Clicking #btn-fullscreen must enter fullscreen")
        self.assertFalse(page.locator("#fs-playback-bar").is_hidden(), "Fullscreen playback bar must appear in fullscreen")
        fs_box = page.locator("#fs-playback-bar").bounding_box()
        hud_bot_box = page.locator(".hud-bottom").bounding_box()
        self.assertIsNotNone(fs_box)
        self.assertIsNotNone(hud_bot_box)
        self.assertLessEqual(
            hud_bot_box["y"] + hud_bot_box["height"],
            fs_box["y"] + 1,
            f"hud-bottom overlaps #fs-playback-bar in fullscreen: hud={hud_bot_box}, fs={fs_box}",
        )
        # Pressing Space immediately after clicking #btn-fullscreen must toggle play/pause (NOT exit fullscreen)
        page.keyboard.press("Space")
        page.wait_for_timeout(80)
        self.assertTrue(page.evaluate("() => isStageFullscreen()"), "Space must not accidentally exit fullscreen")
        self.assertTrue(page.evaluate("() => playing"), "Space in fullscreen must start playback")
        self.assertEqual(page.locator("#fs-btn-play").text_content(), "Tạm dừng")
        self.assertEqual(page.locator("#btn-play").text_content(), "Tạm dừng")
        page.keyboard.press("Space")
        page.wait_for_timeout(80)
        self.assertFalse(page.evaluate("() => playing"), "Second Space in fullscreen must pause playback")
        self.assertEqual(page.locator("#fs-btn-play").text_content(), "Chạy")
        # ArrowRight (+5s), ArrowLeft (-5s), Shift+ArrowRight (+60s), Shift+ArrowLeft (-60s)
        page.evaluate("() => { simTime = 1200; renderFrame(true); }")
        page.keyboard.press("ArrowRight")
        ar_state = page.evaluate("""() => ({
          simTime,
          clock: (document.getElementById('fs-clock-readout') || {}).textContent || '',
          toastShow: (document.getElementById('stage-seek-toast') || { getAttribute: () => null }).getAttribute('data-show'),
        })""")
        self.assertAlmostEqual(ar_state["simTime"], 1205.0, places=2)
        self.assertIn("1205.0 s", ar_state["clock"])
        self.assertEqual(ar_state["toastShow"], "true")
        page.keyboard.press("ArrowLeft")
        page.wait_for_timeout(60)
        self.assertAlmostEqual(page.evaluate("() => simTime"), 1200.0, places=2)
        page.keyboard.press("Shift+ArrowRight")
        page.wait_for_timeout(60)
        self.assertAlmostEqual(page.evaluate("() => simTime"), 1260.0, places=2)
        page.keyboard.press("Shift+ArrowLeft")
        page.wait_for_timeout(60)
        self.assertAlmostEqual(page.evaluate("() => simTime"), 1200.0, places=2)
        # Clicking fullscreen -5s/+5s and speed syncs with main bar and keeps Space working
        page.click("#fs-btn-fwd")
        page.wait_for_timeout(60)
        self.assertAlmostEqual(page.evaluate("() => simTime"), 1205.0, places=2)
        page.click("#fs-btn-rew")
        page.wait_for_timeout(60)
        self.assertAlmostEqual(page.evaluate("() => simTime"), 1200.0, places=2)
        page.click('#fs-playback-bar button[data-speed="60"]')
        page.wait_for_timeout(60)
        self.assertEqual(page.evaluate("() => speed"), 60)
        self.assertEqual(page.locator('.playback-bar button[data-speed="60"]').get_attribute("aria-pressed"), "true")
        page.keyboard.press("Space")
        page.wait_for_timeout(60)
        self.assertTrue(page.evaluate("() => playing"), "Space after clicking speed button in fullscreen must still toggle playback")
        page.keyboard.press("Space")
        page.wait_for_timeout(60)
        self.assertFalse(page.evaluate("() => playing"))
        # Zero 3D label overlap in fullscreen too
        fs_lbl_overlaps = page.evaluate("""() => {
          const els = Array.from(document.querySelectorAll('#labels-3d .lbl-3d')).filter(el => el.style.display !== 'none');
          const rects = els.map(el => ({ t: el.textContent, r: el.getBoundingClientRect() }));
          const fsR = document.getElementById('fs-playback-bar').getBoundingClientRect();
          const hits = [];
          for (const it of rects) {
            const a = it.r;
            if (!(a.right <= fsR.left || fsR.right <= a.left || a.bottom <= fsR.top || fsR.bottom <= a.top)) {
              hits.push(['FS_BAR', it.t]);
            }
          }
          return hits;
        }""")
        self.assertEqual(fs_lbl_overlaps, [], f"3D label overlapped fullscreen playback bar: {fs_lbl_overlaps}")
        if save_shots:
            page.screenshot(path=str(Path(save_shots) / "04_fullscreen_playback.png"), full_page=False)
        # Exit fullscreen cleanly
        page.click("#btn-fullscreen")
        page.wait_for_timeout(120)
        self.assertFalse(page.evaluate("() => isStageFullscreen()"), "Clicking #btn-fullscreen again must exit fullscreen")
        self.assertTrue(page.locator("#fs-playback-bar").is_hidden(), "Fullscreen bar must hide after exiting fullscreen")


    def test_e2e_07_measurement_tool_3d_and_2d(self) -> None:
        """Verify 1:1 Executive Measurement Tool (3D preset area, 2D drag, cumulative multi-segment auto-sum, 3D floor badge, undo, clear & Esc)."""
        page = self.page
        save_shots = self.save_shots
        # Verify 1:1 Executive Measurement Tool (3D preset area + 2D drag length + clear + Esc restore)
        page.click("#btn-measure")
        page.wait_for_timeout(80)
        self.assertEqual(page.locator("#btn-measure").get_attribute("aria-pressed"), "true")
        self.assertFalse(page.locator("#measure-bar").is_hidden())
        self.assertFalse(page.evaluate("() => controls.enableRotate"))
        page.select_option("#measure-preset", "line_fuser")
        page.wait_for_timeout(120)
        meas_txt = page.locator("#measure-labels-3d").text_content() or ""
        self.assertIn("101,40 m²", meas_txt, f"Expected exact 19.5x5.2=101.40 m2 label, got: {meas_txt!r}")
        self.assertEqual(page.evaluate("() => measureItems.length"), 1)
        page.click("#btn-meas-clear")
        self.assertEqual(page.evaluate("() => measureItems.length"), 0)
        page.keyboard.press("Escape")
        page.wait_for_timeout(80)
        self.assertTrue(page.locator("#measure-bar").is_hidden())
        self.assertTrue(page.evaluate("() => controls.enableRotate"))


        # Verify cumulative multi-segment measurement auto-sum, 3D floor total badge & undo button
        page.click("#btn-measure")
        page.wait_for_timeout(80)
        self.assertFalse(page.locator("#measure-bar").is_hidden())
        page.evaluate("""() => {
          measureItems.push(
            { id: 1, kind: 'len', x1: -20.0, z1: -6.0, x2: -10.0, z2: -6.0 },
            { id: 2, kind: 'len', x1: -10.0, z1: -6.0, x2: -10.0, z2: 0.0 },
            { id: 3, kind: 'len', x1: -10.0, z1: 0.0, x2: 14.0, z2: 0.0 },
          );
          focusCameraOn(-2.0, -3.0, 26.0, 26.0);
          updateMeasureHint();
          rebuildMeasure3D();
          renderer.render(scene, camera);
        }""")
        page.wait_for_timeout(120)
        meas_tot_txt = page.locator("#measure-total").text_content() or ""
        self.assertFalse(page.locator("#measure-total").is_hidden())
        self.assertIn("Tổng 3 đoạn: 40,00 m", meas_tot_txt)
        self.assertIn("96 s", meas_tot_txt)
        floor_tot_txt = page.locator("#measure-labels-3d .lbl-3d.is-meas-total").text_content() or ""
        self.assertIn("Tổng 3 đoạn: 40,00 m", floor_tot_txt)
        if save_shots:
            page.evaluate("() => window.scrollTo(0, 0)")
            page.wait_for_timeout(80)
            page.screenshot(path=str(Path(save_shots) / "08_measure_cumulative_sum.png"), full_page=False)
        page.click("#btn-meas-undo")
        page.wait_for_timeout(80)
        self.assertIn("Tổng 2 đoạn: 16,00 m", page.locator("#measure-total").text_content() or "")
        page.click("#btn-meas-clear")
        page.wait_for_timeout(60)
        self.assertTrue(page.locator("#measure-total").is_hidden())
        page.click("#btn-measure")
        page.wait_for_timeout(80)
        self.assertTrue(page.locator("#measure-bar").is_hidden())


    def test_e2e_08_clean_view_video_tour_and_follow_cam(self) -> None:
        """Verify Clean View (H), 3 calibrated camera angles (1/2/3), 8-scene Video Tour (4) keeping speed 5x/10x, Follow Cam (5) 1st/3rd & 2D Clean View."""
        page = self.page
        save_shots = self.save_shots
        # Verify Clean View toggle switch (hides all textboxes, buttons, dashboard, cards, status pads/halos & dispatch beams; keeps compact camera switcher + restore toggle)
        page.evaluate("() => { playing = false; syncPlayButtons(); simTime = 3600; setCameraPreset('overview'); renderFrame(true); }")
        page.wait_for_timeout(120)
        self.assertFalse(page.locator("#btn-clean-view").is_hidden())
        self.assertTrue(page.locator("#clean-view-bar").is_hidden())
        self.assertTrue(page.locator("#btn-clean-restore").is_hidden())
        self.assertIn("Ẩn giao diện", page.locator("#btn-clean-view").text_content() or "")
        page.click("#btn-clean-view")
        page.wait_for_timeout(160)
        self.assertTrue(page.evaluate("() => cleanViewMode && document.body.classList.contains('is-clean-view')"))
        self.assertTrue(page.evaluate("() => playing"), "Entering Clean View while paused should auto-start moving simulation")
        for hidden_sel in (
            "header.topbar",
            "aside.side-panel",
            ".playback-bar",
            ".gantt-card",
            ".hud-top",
            ".hud-bottom",
            "#fs-playback-bar",
            "#labels-3d",
            "#measure-labels-3d",
            "#station-pop",
            "#matecon-pop",
        ):
            self.assertTrue(
                page.locator(hidden_sel).is_hidden(),
                f"Element {hidden_sel!r} must be hidden in Clean View",
            )
        self.assertFalse(page.locator("#clean-view-bar").is_hidden(), "Compact Clean View toolbar must stay visible")
        self.assertFalse(page.locator("#btn-clean-cam-kho").is_hidden(), "Warehouse camera button must stay visible in Clean View 3D")
        self.assertFalse(page.locator("#btn-clean-cam-line").is_hidden(), "Line camera button must stay visible in Clean View 3D")
        self.assertFalse(page.locator("#btn-clean-cam-overview").is_hidden(), "Overview camera button must stay visible in Clean View 3D")
        self.assertFalse(page.locator("#btn-clean-restore").is_hidden(), "Restore switch must stay visible in Clean View")
        self.assertIn("Hiện giao diện", page.locator("#btn-clean-restore").text_content() or "")
        clean_3d_chk = page.evaluate("""() => {
          const stageR = document.getElementById('stage-card').getBoundingClientRect();
          const visBeams = beamPool3d.filter(b => b.line && b.line.visible).length;
          const visPads = Object.values(stationMeshes3d).filter(r => r.mesh && r.mesh.visible).length;
          const visHalos = Object.values(vehicleMeshes).filter(v => v.halo && v.halo.visible).length;
          const visBtns = Array.from(document.querySelectorAll('button')).filter(b => {
            const r = b.getBoundingClientRect();
            return r.width > 0 && r.height > 0 && getComputedStyle(b).visibility !== 'hidden';
          }).map(b => b.id || b.textContent.trim());
          return {
            w: stageR.width,
            h: stageR.height,
            vw: window.innerWidth,
            vh: window.innerHeight,
            visBeams,
            visPads,
            visHalos,
            visBtns,
          };
        }""")
        self.assertGreaterEqual(clean_3d_chk["w"], clean_3d_chk["vw"] - 2)
        self.assertGreaterEqual(clean_3d_chk["h"], clean_3d_chk["vh"] - 2)
        self.assertEqual(clean_3d_chk["visBeams"], 0, f"Dispatch beams must be hidden in Clean View: {clean_3d_chk}")
        self.assertEqual(clean_3d_chk["visPads"], 0, f"STD status pads must be hidden in Clean View: {clean_3d_chk}")
        self.assertEqual(clean_3d_chk["visHalos"], 0, f"Vehicle status halos must be hidden in Clean View: {clean_3d_chk}")
        self.assertEqual(
            clean_3d_chk["visBtns"],
            [
                "btn-clean-cam-kho",
                "btn-clean-cam-line",
                "btn-clean-cam-overview",
                "btn-clean-cam-tour",
                "btn-clean-cam-follow",
                "btn-clean-restore",
            ],
            f"Only Clean View 5-button camera/tour/follow switcher + restore may remain visible in 3D: {clean_3d_chk}",
        )
        # Clicking Góc kho AMS, Góc line & Tổng thể mặt bằng line AMS + pressing keys 1/2/3 smoothly glides camera to calibrated targets
        page.click("#btn-clean-cam-kho")
        page.wait_for_function("() => !camAnim", timeout=15000)
        self.assertEqual(page.locator("#btn-clean-cam-kho").get_attribute("aria-pressed"), "true")
        self.assertEqual(page.locator("#btn-clean-cam-line").get_attribute("aria-pressed"), "false")
        self.assertEqual(page.locator("#btn-clean-cam-overview").get_attribute("aria-pressed"), "false")
        kho_pos = page.evaluate("() => ({ p: [camera.position.x, camera.position.y, camera.position.z], t: [controls.target.x, controls.target.y, controls.target.z], anim: Boolean(camAnim) })")
        self.assertFalse(kho_pos["anim"])
        self.assertAlmostEqual(kho_pos["p"][0], -52.6, places=1)
        self.assertAlmostEqual(kho_pos["t"][0], -70.8, places=1)
        if save_shots:
            page.screenshot(path=str(Path(save_shots) / "09_clean_view_3d_kho.png"), full_page=False)
        page.keyboard.press("2")
        page.wait_for_function("() => !camAnim", timeout=15000)
        self.assertEqual(page.locator("#btn-clean-cam-line").get_attribute("aria-pressed"), "true")
        self.assertEqual(page.locator("#btn-clean-cam-kho").get_attribute("aria-pressed"), "false")
        self.assertEqual(page.locator("#btn-clean-cam-overview").get_attribute("aria-pressed"), "false")
        line_pos = page.evaluate("() => ({ p: [camera.position.x, camera.position.y, camera.position.z], t: [controls.target.x, controls.target.y, controls.target.z], anim: Boolean(camAnim) })")
        self.assertFalse(line_pos["anim"])
        self.assertAlmostEqual(line_pos["p"][0], 58.2, places=1)
        self.assertAlmostEqual(line_pos["t"][0], 45.8, places=1)
        page.keyboard.press("3")
        page.wait_for_function("() => !camAnim", timeout=15000)
        self.assertEqual(page.locator("#btn-clean-cam-overview").get_attribute("aria-pressed"), "true")
        self.assertEqual(page.locator("#btn-clean-cam-kho").get_attribute("aria-pressed"), "false")
        self.assertEqual(page.locator("#btn-clean-cam-line").get_attribute("aria-pressed"), "false")
        ov_pos = page.evaluate("() => ({ p: [camera.position.x, camera.position.y, camera.position.z], t: [controls.target.x, controls.target.y, controls.target.z], anim: Boolean(camAnim) })")
        self.assertFalse(ov_pos["anim"])
        self.assertAlmostEqual(ov_pos["p"][0], 52.5, places=1)
        self.assertAlmostEqual(ov_pos["t"][0], 16.6, places=1)
        if save_shots:
            page.screenshot(path=str(Path(save_shots) / "09_clean_view_3d.png"), full_page=False)
        # Pressing key 4 starts the 8-scene Video Tour; interactive playback preserves user speed (e.g. 5x) across scenes and into Follow mode
        page.evaluate("() => setSpeed(5)")
        page.keyboard.press("4")
        page.wait_for_timeout(140)
        self.assertEqual(page.locator("#btn-clean-cam-tour").get_attribute("aria-pressed"), "true")
        tour_spd = page.evaluate("""() => {
            // Step interactively across scenes (2x, 2x, 5x, 3x in offline VIDEO_TOUR_SCENES) and confirm UI speed stays 5x
            for (const t of [0.5, 15.0, 60.0, 102.0]) {
                applyVideoTourPose(t, lastEvalMap, false);
            }
            const pressed = Array.from(document.querySelectorAll('[data-speed][aria-pressed="true"]')).map(b => Number(b.dataset.speed));
            const sceneSpeeds = (window.VIDEO_TOUR_SCENES || []).map(s => s.speed);
            return { speed, pressed, sceneSpeeds };
        }""")
        self.assertEqual(tour_spd["speed"], 5)
        self.assertEqual(tour_spd["pressed"], [5, 5], "Both playback bar and fullscreen bar must keep 5x pressed during Video Tour")
        self.assertEqual(tour_spd["sceneSpeeds"], [2, 2, 2, 2, 5, 2, 3, 5], "Offline recorder scene speeds remain intact")
        tour_mid = page.evaluate("""() => {
            window.stepVideoTourAt(60.0);
            const sc = VIDEO_TOUR_SCENES[videoTour.lastSceneIdx];
            return { kind: sc ? sc.kind : null, vehicleId: videoTour.followVehId, cam: window.getCameraState() };
        }""")
        self.assertIsNotNone(tour_mid)
        self.assertEqual(tour_mid["kind"], "follow_ctu")
        self.assertTrue(tour_mid["vehicleId"])
        # Switching directly from active Video Tour -> Follow (key 5) must also preserve speed 5x
        page.keyboard.press("5")
        page.wait_for_timeout(140)
        self.assertEqual(page.locator("#btn-clean-cam-tour").get_attribute("aria-pressed"), "false")
        self.assertEqual(page.locator("#btn-clean-cam-follow").get_attribute("aria-pressed"), "true")
        follow_spd = page.evaluate("""() => ({
            speed,
            pressed: Array.from(document.querySelectorAll('[data-speed][aria-pressed="true"]')).map(b => Number(b.dataset.speed)),
        })""")
        self.assertEqual(follow_spd["speed"], 5)
        self.assertEqual(follow_spd["pressed"], [5, 5], "Switching directly from Tour -> Follow must keep 5x pressed")
        page.keyboard.press("Escape")
        page.wait_for_timeout(120)
        self.assertEqual(page.locator("#btn-clean-cam-follow").get_attribute("aria-pressed"), "false")
        # Re-verify Escape stops active Video Tour without exiting Clean View and preserves custom speed (e.g. 10x)
        page.evaluate("() => setSpeed(10)")
        page.keyboard.press("4")
        page.wait_for_timeout(120)
        page.keyboard.press("Escape")
        page.wait_for_timeout(120)
        self.assertEqual(page.locator("#btn-clean-cam-tour").get_attribute("aria-pressed"), "false")
        self.assertTrue(page.evaluate("() => cleanViewMode"), "First Escape stops Video Tour without exiting Clean View")
        self.assertEqual(page.evaluate("() => speed"), 10)
        self.assertEqual(
            page.evaluate("""() => Array.from(document.querySelectorAll('[data-speed][aria-pressed="true"]')).map(b => Number(b.dataset.speed))"""),
            [10, 10],
        )
        page.evaluate("() => setSpeed(5)")

        # Pressing key 5 opens 1st/3rd-person Vehicle Follow Camera dock across all 4 fleets (ACR, CTU, AGV, AMM)
        page.keyboard.press("5")
        page.wait_for_timeout(140)
        self.assertEqual(page.locator("#btn-clean-cam-follow").get_attribute("aria-pressed"), "true")
        self.assertFalse(page.locator("#veh-cam-dock").is_hidden())
        for fleet_name in ("ACR", "CTU", "AGV", "AMM"):
            page.click(f'#veh-cam-dock button[data-vcam-fleet="{fleet_name}"]')
            page.wait_for_timeout(100)
            st3 = page.evaluate("() => ({ active: followCam.active, fleet: followCam.fleet, id: followCam.vehId, pov: followCam.pov, fov: Math.round(camera.fov) })")
            self.assertTrue(st3["active"], f"Follow-cam must be active for {fleet_name}")
            self.assertEqual(st3["fleet"], fleet_name)
            self.assertTrue(
                st3["id"].startswith(f"{fleet_name}_") or st3["id"].startswith(f"{fleet_name}-"),
                f"Unexpected vehicle ID for {fleet_name}: {st3}",
            )
            self.assertEqual(st3["pov"], "3rd")
            self.assertEqual(st3["fov"], 42)
            page.keyboard.press("v")
            page.wait_for_timeout(80)
            st1 = page.evaluate("() => ({ pov: followCam.pov, fov: Math.round(camera.fov), ctrl: controls.enabled })")
            self.assertEqual(st1["pov"], "1st")
            self.assertEqual(st1["fov"], 58)
            self.assertFalse(st1["ctrl"])
            page.keyboard.press("v")
            page.wait_for_timeout(80)
        page.click("#btn-vcam-close")
        page.wait_for_timeout(100)
        self.assertTrue(page.locator("#veh-cam-dock").is_hidden())
        self.assertEqual(page.locator("#btn-clean-cam-follow").get_attribute("aria-pressed"), "false")
        self.assertEqual(round(page.evaluate("() => camera.fov")), 42)

        # Clicking #btn-clean-restore brings back all UI, labels & overlays cleanly
        page.click("#btn-clean-restore")
        page.wait_for_timeout(160)
        self.assertFalse(page.evaluate("() => cleanViewMode || document.body.classList.contains('is-clean-view')"))
        self.assertTrue(page.locator("#clean-view-bar").is_hidden())
        self.assertTrue(page.locator("#btn-clean-restore").is_hidden())
        self.assertFalse(page.locator("header.topbar").is_hidden())
        self.assertFalse(page.locator("aside.side-panel").is_hidden())
        self.assertFalse(page.locator(".hud-top").is_hidden())
        self.assertFalse(page.locator("#labels-3d").is_hidden())
        self.assertGreater(page.evaluate("() => Object.values(stationMeshes3d).filter(r => r.mesh && r.mesh.visible).length"), 0)
        self.assertGreater(page.evaluate("() => Object.values(vehicleMeshes).filter(v => v.halo && v.halo.visible).length"), 0)
        # Also verify Clean View works cleanly in 2D mode (hides 3D camera buttons) & toggles via H / Escape + JA labels
        page.click("#tab-2d")
        page.wait_for_timeout(120)
        page.keyboard.press("h")
        page.wait_for_timeout(140)
        self.assertTrue(page.evaluate("() => cleanViewMode"))
        self.assertFalse(page.locator("#btn-clean-restore").is_hidden())
        self.assertTrue(page.locator("#btn-clean-cam-kho").is_hidden(), "3D camera switcher must stay hidden in Clean View 2D")
        self.assertTrue(page.locator("#btn-clean-cam-line").is_hidden(), "3D camera switcher must stay hidden in Clean View 2D")
        self.assertTrue(page.locator("#btn-clean-cam-overview").is_hidden(), "3D camera switcher must stay hidden in Clean View 2D")
        self.assertTrue(page.locator("#btn-clean-cam-tour").is_hidden(), "3D tour button must stay hidden in Clean View 2D")
        self.assertTrue(page.locator("#btn-clean-cam-follow").is_hidden(), "3D follow button must stay hidden in Clean View 2D")
        self.assertTrue(page.locator("header.topbar").is_hidden())
        if save_shots:
            page.screenshot(path=str(Path(save_shots) / "10_clean_view_2d.png"), full_page=False)
        page.keyboard.press("Escape")
        page.wait_for_timeout(120)
        self.assertFalse(page.evaluate("() => cleanViewMode"))
        self.assertTrue(page.locator("#btn-clean-restore").is_hidden())
        page.evaluate("() => { playing = false; syncPlayButtons(); }")
        page.click("#tab-3d")
        page.wait_for_timeout(100)


    def test_e2e_09_guide_tab_and_japanese_switch(self) -> None:
        """Verify Guide tab and global Japanese language switch across all controls and labels."""
        page = self.page
        # Verify guide tab & Japanese language switch
        page.click("#tab-guide")
        page.wait_for_timeout(100)
        self.assertIn("59 xe", page.locator("#guide-inner").text_content() or "")
        page.click("#btn-lang-ja")
        page.wait_for_timeout(120)
        self.assertEqual(page.locator("#btn-lang-ja").get_attribute("aria-pressed"), "true")
        self.assertIn("59台", page.locator("#guide-inner").text_content() or "")
        self.assertIn("UI非表示", page.locator("#btn-clean-view").text_content() or "")
        self.assertIn("UIを再表示", page.locator("#btn-clean-restore").text_content() or "")
        self.assertIn("AMS倉庫", page.locator("#btn-clean-cam-kho").text_content() or "")
        self.assertIn("組立ライン", page.locator("#btn-clean-cam-line").text_content() or "")
        self.assertIn("AMSライン全体配置", page.locator("#btn-clean-cam-overview").text_content() or "")
        self.assertIn("自動ツアー", page.locator("#btn-clean-cam-tour").text_content() or "")
        self.assertIn("車両追従", page.locator("#btn-clean-cam-follow").text_content() or "")
        self.assertIn("3人称", page.locator("#btn-vcam-3rd").text_content() or "")
        self.assertIn("1人称", page.locator("#btn-vcam-1st").text_content() or "")
        self.assertIn("タクト115s", page.locator("#clock-readout").text_content() or "")
        page.click("#btn-lang-vi")
        page.wait_for_timeout(80)

    def test_e2e_10_fuser_mode_kanban_bridges_and_meeting17(self) -> None:
        """Verify 4-Line <-> 1-Line FUSER toggle (shifted X=59.2m track), Kanban TV/HUD, wooden bridges & Meeting 17/12 analytics."""
        page = self.page
        page.click("#tab-3d")
        page.wait_for_timeout(120)

        # 1. Confirm 4-line Kanban HUD + side panel + 4 active lines
        kb4 = page.evaluate("""() => ({
          panelCards: document.querySelectorAll('#kanban-panel .kb-card').length,
          hudRows: document.querySelectorAll('#kanban-hud .kb-hud-row').length,
          kbBoardsVis: Object.values(kanbanBoards3d).filter(r => r.group && r.group.visible).length,
          woodBr: instWoodBridge ? instWoodBridge.parts[0].im.count : -1,
          tracks4: tracks4LineGroup3d ? tracks4LineGroup3d.visible : null,
          tracksF: tracksFuserGroup3d ? tracksFuserGroup3d.visible : null,
        })""")
        self.assertEqual(kb4["panelCards"], 4)
        self.assertEqual(kb4["hudRows"], 4)
        self.assertEqual(kb4["kbBoardsVis"], 4)
        self.assertEqual(kb4["woodBr"], 72)
        self.assertTrue(kb4["tracks4"])
        self.assertFalse(kb4["tracksF"])

        # 2. Switch to 1-Line FUSER mode -> hides 3 lines, shifts East return to X=59.2m, updates Kanban to 1 card
        page.click("#btn-mode-fuser")
        page.wait_for_function("() => currentKey === 'fuser_only_lean' && isFuserOnlyMode === true", timeout=30000)
        page.wait_for_timeout(180)
        f1 = page.evaluate("""() => ({
          btn4: document.getElementById('btn-mode-4line').getAttribute('aria-pressed'),
          btnF: document.getElementById('btn-mode-fuser').getAttribute('aria-pressed'),
          visLines: Object.entries(lineGroups3d).filter(([, g]) => g.visible).map(([k]) => k),
          tracks4: tracks4LineGroup3d.visible,
          tracksF: tracksFuserGroup3d.visible,
          woodBr: instWoodBridge.parts[0].im.count,
          r2: instRear2T.parts[0].im.count,
          r3: instRear3T.parts[0].im.count,
          panelCards: document.querySelectorAll('#kanban-panel .kb-card').length,
          hudRows: document.querySelectorAll('#kanban-hud .kb-hud-row').length,
          kbText: document.getElementById('kanban-panel').textContent || '',
        })""")
        self.assertEqual(f1["btn4"], "false")
        self.assertEqual(f1["btnF"], "true")
        self.assertEqual(f1["visLines"], ["FUSER"])
        self.assertFalse(f1["tracks4"])
        self.assertTrue(f1["tracksF"])
        self.assertEqual(f1["woodBr"], 18, f"1-line FUSER must render 18 wooden bridges: {f1}")
        self.assertEqual(f1["r2"], 18, f"1-line FUSER must render 18 left 2T rear racks (20 - K7/K20): {f1}")
        self.assertEqual(f1["r3"], 18, f"1-line FUSER must render 18 right 3T rear racks: {f1}")
        self.assertEqual(f1["panelCards"], 1)
        self.assertEqual(f1["hudRows"], 1)
        self.assertIn("238", f1["kbText"])

        # Also verify 2D mode renders cleanly AND Meeting 17/12 stop log / B4 table sync strictly to 1-Line FUSER (0 non-FUSER rows!)
        page.click("#tab-2d")
        page.wait_for_timeout(140)
        self.assertEqual(page.evaluate("() => hitStations2d.length"), 20, "2D mode in 1-Line FUSER must draw only 20 FUSER stations")
        page.click("#tab-analytics")
        page.wait_for_timeout(100)
        page.click("#stab-meeting17")
        page.wait_for_timeout(120)
        fuser_log_sum = page.locator("#m17-stop-log-details summary").text_content() or ""
        self.assertIn("FUSER", fuser_log_sum, f"1-Line FUSER stop log summary must reflect FUSER mode: {fuser_log_sum}")
        fuser_log_rows = page.locator("#m17-a2-table tbody tr").all_text_contents()
        for row_txt in fuser_log_rows:
            self.assertIn("FUSER", row_txt, f"1-Line FUSER stop log leaked non-FUSER row: {row_txt}")
            for other_u in ("CONVEYING ASSY", "DLP", "IMAGE"):
                self.assertNotIn(other_u, row_txt, f"1-Line FUSER stop log leaked {other_u}: {row_txt}")
        self.assertEqual(page.locator("#m17-b4-table tbody tr").count(), 15, "1-Line FUSER B4 table must list 15 FUSER vehicles")

        # 3. Toggle back to 4 Line AMS -> restores all 4 lines, 72 bridges, 78+78 rear racks & 4-line tracks
        page.click("#tab-3d")
        page.wait_for_timeout(100)
        page.click("#btn-mode-4line")
        page.wait_for_function("() => currentKey === '4line_recommended' && isFuserOnlyMode === false", timeout=30000)
        page.wait_for_timeout(160)
        rest4 = page.evaluate("""() => ({
          visLines: Object.entries(lineGroups3d).filter(([, g]) => g.visible).length,
          tracks4: tracks4LineGroup3d.visible,
          tracksF: tracksFuserGroup3d.visible,
          woodBr: instWoodBridge.parts[0].im.count,
          panelCards: document.querySelectorAll('#kanban-panel .kb-card').length,
        })""")
        self.assertEqual(rest4["visLines"], 4)
        self.assertTrue(rest4["tracks4"])
        self.assertFalse(rest4["tracksF"])
        self.assertEqual(rest4["woodBr"], 72)
        self.assertEqual(rest4["panelCards"], 4)

        # 4. Verify Meeting 17/12 Analytics sub-tab in VI and JA (zero banned internal jargon)
        page.click("#tab-analytics")
        page.wait_for_timeout(100)
        page.click("#stab-meeting17")
        page.wait_for_timeout(120)
        m17_vi = page.locator("#spanel-meeting17").text_content() or ""
        self.assertIn("FUSER", m17_vi)
        self.assertIn("238", m17_vi)
        self.assertIn("CTU", m17_vi)
        self.assertIn("AGV", m17_vi)
        self.assertIn("AMM", m17_vi)
        self.assertIn("Tầng 2b", m17_vi)
        for banned in ("P95", "ROP", "SKU", "ControlPoint", "PTHTCT", "Gói "):
            self.assertNotIn(banned, m17_vi, f"Banned internal jargon {banned!r} leaked into Meeting 17/12 VI panel")
        page.click("#btn-lang-ja")
        page.wait_for_timeout(120)
        m17_ja = page.locator("#spanel-meeting17").text_content() or ""
        self.assertIn("FUSER", m17_ja)
        self.assertIn("段階2b", m17_ja)
        page.click("#btn-lang-vi")
        page.wait_for_timeout(80)
        page.click("#tab-3d")
        page.wait_for_timeout(80)

    def test_e2e_11_countermeasures_quicknav_and_3d_fixes(self) -> None:
        """Verify sidebar quick-nav, dedicated Countermeasures (DS1 & DS2) live run + 3D jump, and 3D bridge/rack fixes."""
        page = self.page

        # 1. Verify sidebar quick-nav jumps straight to Meeting 17/12 Delivery & Root-Cause sections
        page.click("#btn-jump-delivery")
        page.wait_for_timeout(120)
        self.assertEqual(page.locator("#tab-analytics").get_attribute("aria-selected"), "true")
        self.assertEqual(page.locator("#stab-meeting17").get_attribute("aria-selected"), "true")
        self.assertGreater(page.locator("#m17-sec-delivery table").count(), 3, "Expected B1 + B2 + B3 + B4 per-vehicle tables")
        self.assertEqual(page.locator("#m17-b4-table tbody tr").count(), 59, "Table B4 must list all 59 individual vehicles in PA B")
        page.click('[data-m17-veh-fleet="AMM"]')
        page.wait_for_timeout(60)
        self.assertEqual(page.locator("#m17-b4-table tbody tr").count(), 2, "B4 AMM filter must show 2 AMMs")
        page.click('[data-m17-veh-fleet="ALL"]')
        page.wait_for_timeout(60)
        self.assertGreater(page.locator("#m17-dist-calc-out .dist-calc-pill").count(), 3, "Distance calculator output missing")
        page.fill("#dc-dist", "180")
        page.locator("#dc-dist").dispatch_event("input")
        page.wait_for_timeout(60)
        dc_txt = page.locator("#m17-dist-calc-out").text_content() or ""
        self.assertIn("ph", dc_txt)
        self.assertNotIn("undefined", dc_txt)
        self.assertNotIn("NaN", dc_txt)

        # 1b. Verify Mục C Sheet Tổng hợp Max 11-box ceiling, Plan selector (PA B/A/C/1-line FUSER), Line filter & Top-12 <-> 100% expand toggle
        m17_all_vi = page.locator("#spanel-meeting17").text_content() or ""
        for banned_12 in ("12 thùng", "12 th)", "12箱", "2T→3T", "2段→3段", "/ 12 th", "/ 12)"):
            self.assertNotIn(banned_12, m17_all_vi, f"Stale 12-box text {banned_12!r} leaked into Meeting 17/12 VI panel")
        self.assertIsNone(re.search(r"Tổng tại K\s*/\s*12\b", m17_all_vi), "Mục C1 header must cap at / 11, never / 12")

        # Default PA B shows Top 12 rows; expand button reveals 100% of all fault SKUs (> 12) and collapses cleanly back to 12
        c1_rows_top = page.locator("#m17-c1-table tbody tr").count()
        self.assertEqual(c1_rows_top, 12, f"Expected default Top 12 rows in Mục C1, got {c1_rows_top}")
        self.assertIn("12 /", page.locator("#m17-rc-summary").text_content() or "")
        page.click("#btn-m17-rc-toggle")
        page.wait_for_timeout(80)
        c1_rows_all = page.locator("#m17-c1-table tbody tr").count()
        self.assertGreater(c1_rows_all, 12, f"Expanding 100% must display all fault SKUs (> 12), got {c1_rows_all}")
        self.assertIn("100%", page.locator("#m17-rc-summary").text_content() or "")
        page.click("#btn-m17-rc-toggle")
        page.wait_for_timeout(80)
        self.assertEqual(page.locator("#m17-c1-table tbody tr").count(), 12)

        # Test Line filter (FUSER -> IMAGE -> ALL) & Plan selector (PA A -> PA C -> 1-line FUSER -> back to PA B)
        page.click('[data-m17-rc-unit="IMAGE"]')
        page.wait_for_timeout(60)
        img_rows = page.locator("#m17-c1-table tbody tr").count()
        self.assertGreaterEqual(img_rows, 1)
        page.click('[data-m17-rc-unit="ALL"]')
        page.wait_for_timeout(60)

        for plan_key in ("4line_lean", "4line_robust", "fuser_only_lean", "4line_recommended"):
            page.click(f'[data-m17-rc-scen="{plan_key}"]')
            page.wait_for_timeout(60)
            self.assertEqual(page.locator(f'[data-m17-rc-scen="{plan_key}"]').get_attribute("aria-pressed"), "true")

        # 2. Click root-cause Soi 3D button -> returns to 3D and opens station popup
        page.locator("#m17-sec-rootcause .btn-jump-3d").first.click()
        page.wait_for_timeout(150)
        self.assertEqual(page.locator("#tab-3d").get_attribute("aria-selected"), "true")
        self.assertFalse(page.locator("#station-pop").is_hidden())
        page.keyboard.press("Escape")
        page.wait_for_timeout(80)

        # 3. Verify dedicated Countermeasures tab (VI & JA, zero banned jargon, zero 12-box text, live DS1+DS2 run & 3D trace)
        page.click("#btn-jump-cm")
        page.wait_for_timeout(140)
        self.assertEqual(page.locator("#tab-countermeasures").get_attribute("aria-selected"), "true")
        cm_vi = page.locator("#cm-inner").text_content() or ""
        self.assertIn("Đối sách 1", cm_vi)
        self.assertIn("Đối sách 2", cm_vi)
        for banned in ("P95", "ROP", "SKU", "ControlPoint", "PTHTCT", "Gói ", "12 thùng", "/ 12 th", "/ 12)", "2T→3T", "NaN", "undefined"):
            self.assertNotIn(banned, cm_vi, f"Banned jargon {banned!r} leaked into Countermeasures VI tab")

        page.click('[data-cm-preset="combo"]')
        page.wait_for_timeout(80)
        page.click("#btn-cm-run")
        page.wait_for_function("() => !cmSimBusy && cmLiveSnapshot !== null", timeout=30000)
        page.wait_for_timeout(120)
        pre_cnt = page.evaluate("() => cmLiveSnapshot && cmLiveSnapshot.trace && cmLiveSnapshot.trace.inv ? cmLiveSnapshot.trace.inv.prestages.length : -1")
        self.assertGreaterEqual(pre_cnt, 0)

        page.click("#btn-cm-view3d")
        page.wait_for_function("() => currentKey === 'custom_live' && activeView === '3d'", timeout=30000)
        page.wait_for_timeout(160)
        self.assertEqual(page.locator("#tab-3d").get_attribute("aria-selected"), "true")

        # Switch back to PA B and verify Japanese translation on Countermeasures tab
        page.select_option("#scenario-select", "4line_recommended")
        page.wait_for_function("() => currentKey === '4line_recommended'", timeout=30000)
        page.click("#tab-countermeasures")
        page.wait_for_timeout(100)
        page.click("#btn-lang-ja")
        page.wait_for_timeout(120)
        cm_ja = page.locator("#cm-inner").text_content() or ""
        self.assertIn("対策1", cm_ja)
        self.assertIn("対策2", cm_ja)
        page.click("#btn-lang-vi")
        page.wait_for_timeout(80)
        page.click("#tab-3d")
        page.wait_for_timeout(80)

        # 4. Programmatic verification of 3D bridge placement (over empty STD gap, zero Oricon blocked) & guideway ribbons
        chk3d = page.evaluate("""() => {
          const m = new THREE.Matrix4();
          let bridgeY = -1, bridgeZ = 0;
          if (instWoodBridge && instWoodBridge.parts && instWoodBridge.parts.length) {
            instWoodBridge.parts[0].im.getMatrixAt(0, m);
            bridgeY = m.elements[13];
            bridgeZ = m.elements[14];
          }
          const ribbonCnt = tracks4LineGroup3d ? tracks4LineGroup3d.children.filter(c => c.isMesh).length : 0;
          return { bridgeY, bridgeZ, ribbonCnt };
        }""")
        self.assertAlmostEqual(chk3d["bridgeY"], 1.18, delta=0.02, msg=f"Wood bridge must sit cleanly at y=1.18m over empty STD gap: {chk3d}")
        self.assertGreater(chk3d["ribbonCnt"], 0, f"Floor guideway ribbons missing from 4-line track group: {chk3d}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
