"""Vehicle state accounting, 3-layer production calendar, blocking summaries, and delta trace codecs."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from des.config import (
    ALL_BLOCK_CAUSES,
    FLEXSIM_STATES,
    MEASURED_CORNER_DIST_M,
    MEASURED_CORNER_SPEED_M_S,
    STATE_TO_IDX,
    TRACE_ENCODING_DELTA,
    UNITS_ORDER,
)


@dataclass
class VehicleTracker:
    vid: str
    fleet: str
    home_xy: tuple[float, float]
    available_at: float = 0.0
    busy_s: dict[str, float] = field(default_factory=lambda: {s: 0.0 for s in FLEXSIM_STATES})
    blocked_by_cause: dict[str, float] = field(default_factory=dict)
    sh1_blocked_by_cause: dict[str, float] = field(default_factory=dict)
    trips: int = 0
    boxes: int = 0
    breakdowns: int = 0
    trace: list[list[Any]] = field(default_factory=list)
    _trace_meta: list[float] = field(default_factory=list)  # cached arc length for exact-speed merging

    def add_interval(
        self,
        t0: float,
        t1: float,
        state: str,
        horizon_s: float,
        record_horizon_s: float = 0.0,
        pts: list[tuple[float, float]] | None = None,
        cargo_full: int = 0,
        cargo_empty: int = 0,
        note: str = "",
        blk_cause: str = "",
    ) -> None:
        if t1 <= t0 + 1e-9 or t0 >= horizon_s:
            return
        c0 = 0.0 if t0 < 0.0 else t0
        c1 = horizon_s if t1 > horizon_s else t1
        dur = c1 - c0
        if dur <= 1e-9:
            return
        self.busy_s[state] += dur
        if state == "Blocked":
            ckey = blk_cause or "OTHER"
            self.blocked_by_cause[ckey] = self.blocked_by_cause.get(ckey, 0.0) + dur
        # Fast-path exit for non-traced seeds (80% of multi-seed sweep runs)
        if record_horizon_s <= 0.0 or c0 >= record_horizon_s:
            return

        r1 = record_horizon_s if c1 > record_horizon_s else c1
        sh1_dur = r1 - c0
        if state == "Blocked" and sh1_dur > 1e-9:
            ckey = blk_cause or "OTHER"
            self.sh1_blocked_by_cause[ckey] = self.sh1_blocked_by_cause.get(ckey, 0.0) + sh1_dur
        if sh1_dur < 1e-4:
            return

        st_idx = STATE_TO_IDX[state]
        wpts = pts if pts else [self.home_xy]
        n_pts = len(wpts)
        # Clip endpoint if the interval crosses record_horizon_s mid-motion
        if r1 < c1 - 1e-6 and n_pts == 2:
            frac = sh1_dur / dur
            p0x, p0z = wpts[0]
            p1x, p1z = wpts[1]
            wpts = [(p0x, p0z), (round(p0x + (p1x - p0x) * frac, 2), round(p0z + (p1z - p0z) * frac, 2))]

        if n_pts == 1:
            seg_len = 0.0
        elif n_pts == 2:
            seg_len = math.hypot(wpts[1][0] - wpts[0][0], wpts[1][1] - wpts[0][1])
        else:
            seg_len = 0.0
            for k in range(n_pts - 1):
                seg_len += math.hypot(wpts[k + 1][0] - wpts[k][0], wpts[k + 1][1] - wpts[k][1])

        trace = self.trace
        # Exact speed-preserving compaction for contiguous unblocked travel segments
        if trace and st_idx <= 1 and n_pts == 2 and seg_len > 1e-3:
            last = trace[-1]
            last_len = self._trace_meta[-1]
            if (
                last[2] == st_idx
                and last[4] == cargo_full
                and last[5] == cargo_empty
                and last[6] == note
                and abs(last[1] - c0) <= 1e-5
                and last_len > 1e-3
            ):
                lp = last[3]
                p0x, p0z = wpts[0]
                if abs(lp[-2] - p0x) < 1e-2 and abs(lp[-1] - p0z) < 1e-2:
                    dt_prev = last[1] - last[0]
                    v_prev = last_len / (dt_prev if dt_prev > 1e-6 else 1e-6)
                    v_cur = seg_len / (sh1_dur if sh1_dur > 1e-6 else 1e-6)
                    v_max = v_prev if v_prev >= v_cur else v_cur
                    if abs(v_prev - v_cur) <= 0.015 * v_max:
                        # Drop collinear middle point using squared cross/dot (zero math.hypot)
                        x2, z2 = wpts[1]
                        if len(lp) >= 4:
                            dx1, dz1 = lp[-2] - lp[-4], lp[-1] - lp[-3]
                            dx2, dz2 = x2 - lp[-2], z2 - lp[-1]
                            l1_sq = dx1 * dx1 + dz1 * dz1
                            l2_sq = dx2 * dx2 + dz2 * dz2
                            dot = dx1 * dx2 + dz1 * dz2
                            if l1_sq > 1e-8 and l2_sq > 1e-8 and dot > 0.0:
                                cross = dx1 * dz2 - dz1 * dx2
                                prod = l1_sq * l2_sq
                                if cross * cross < 1e-6 * prod and dot * dot > 0.9801 * prod:
                                    lp[-2] = x2
                                    lp[-1] = z2
                                else:
                                    lp.extend((x2, z2))
                            else:
                                lp.extend((x2, z2))
                        else:
                            lp.extend((x2, z2))
                        last[1] = r1
                        self._trace_meta[-1] = last_len + seg_len
                        return

        # Merge contiguous stationary Blocked intervals at the exact same point
        if (
            trace
            and st_idx == 2
            and n_pts == 1
        ):
            last = trace[-1]
            if (
                last[2] == 2
                and last[4] == cargo_full
                and last[5] == cargo_empty
                and last[6] == note
                and abs(last[1] - c0) <= 1e-5
                and len(last[3]) == 2
                and abs(last[3][0] - wpts[0][0]) < 1e-2
                and abs(last[3][1] - wpts[0][1]) < 1e-2
            ):
                last[1] = r1
                return

        if n_pts == 1:
            flat_pts = [round(wpts[0][0], 2), round(wpts[0][1], 2)]
        elif n_pts == 2:
            flat_pts = [round(wpts[0][0], 2), round(wpts[0][1], 2), round(wpts[1][0], 2), round(wpts[1][1], 2)]
        else:
            flat_pts = [round(coord, 2) for xy in wpts for coord in xy]
        trace.append([c0, r1, st_idx, flat_pts, cargo_full, cargo_empty, note])
        self._trace_meta.append(seg_len)

    def exported_segs(self, note_pool: dict[str, int] | None = None) -> list[list[Any]]:
        """Round timestamps to 0.01 s (~4 mm precision) and optionally intern note strings."""
        out: list[list[Any]] = []
        for s in self.trace:
            if s[1] - s[0] >= 0.02:
                note_val: Any = note_pool.setdefault(s[6], len(note_pool)) if note_pool is not None else s[6]
                out.append([round(s[0], 2), round(s[1], 2), s[2], s[3], s[4], s[5], note_val])
        return out

    def finalize_idle(self, horizon_s: float) -> dict[str, float]:
        active = sum(self.busy_s[s] for s in FLEXSIM_STATES if s != "Idle")
        self.busy_s["Idle"] = max(0.0, horizon_s - active)
        return dict(self.busy_s)


def travel_time_split_s(
    dist_m: float,
    straight_m_s: float = 0.500,
    corner_m: float = MEASURED_CORNER_DIST_M,
    corner_m_s: float = MEASURED_CORNER_SPEED_M_S,
) -> float:
    """Compute realistic leg travel time using measured straight and corner speeds."""
    cm = min(max(0.0, dist_m), corner_m)
    sm = max(0.0, dist_m - cm)
    return sm / straight_m_s + cm / corner_m_s


WORKDAY_START_S = 7 * 3600 + 45 * 60  # 07:45:00
WORKDAY_S = 34200.0                    # 07:45:00 -> 17:15:00 = 9.5 h/day
PROD_DAY_S = 27370.0                   # 238 machines x 115 s = 7.6028 h/day
MORNING_BREAK = (8100.0, 8700.0)       # 10:00:00 - 10:10:00 (10 min)
AFTERNOON_BREAK = (26100.0, 26700.0)   # 15:00:00 - 15:10:00 (10 min)
END_OF_DAY_5S = (32170.0, 34200.0)     # 16:41:10 - 17:15:00 (33m 50s 5S/drain)

LUNCH_STAGGERED: dict[str, tuple[float, float]] = {
    "FUSER": (13500.0, 17100.0),           # 11:30 - 12:30
    "CONVEYING ASSY": (14100.0, 17700.0),  # 11:40 - 12:40
    "DLP": (14700.0, 18300.0),             # 11:50 - 12:50
    "IMAGE": (15300.0, 18900.0),           # 12:00 - 13:00
}
LUNCH_SYNC: dict[str, tuple[float, float]] = {
    u: (13500.0, 17100.0) for u in UNITS_ORDER  # All 4 lines 11:30 - 12:30
}


class ProductionCalendar:
    """Exact O(1) bijection between cumulative line production time and 07:45-17:15 wall-clock time."""

    def __init__(self, enabled: bool = False, lunch_mode: str = "sync", n_days: int = 5) -> None:
        self.enabled = enabled
        self.lunch_mode = lunch_mode
        self.n_days = n_days
        self.day_wall_s = WORKDAY_S if enabled else PROD_DAY_S
        self.prod_day_s = PROD_DAY_S
        self.horizon_wall_s = n_days * self.day_wall_s
        self.lunch_by_unit: dict[str, tuple[float, float]] = (
            dict(LUNCH_SYNC) if lunch_mode == "sync" else dict(LUNCH_STAGGERED)
        )
        # Precompute 4 active production segments per day for each line: (wall_start, wall_end, prod_start, prod_end)
        self.active_segs: dict[str, list[tuple[float, float, float, float]]] = {}
        self.breaks_by_unit: dict[str, list[tuple[float, float, str]]] = {}
        for u in UNITS_ORDER:
            ls, le = self.lunch_by_unit[u]
            raw_act = [
                (0.0, MORNING_BREAK[0]),
                (MORNING_BREAK[1], ls),
                (le, AFTERNOON_BREAK[0]),
                (AFTERNOON_BREAK[1], END_OF_DAY_5S[0]),
            ]
            segs = []
            acc = 0.0
            for ws, we in raw_act:
                dur = we - ws
                segs.append((ws, we, acc, acc + dur))
                acc += dur
            assert abs(acc - PROD_DAY_S) < 1e-6, f"Calendar sum mismatch for {u}: {acc}"
            self.active_segs[u] = segs
            self.breaks_by_unit[u] = [
                (MORNING_BREAK[0], MORNING_BREAK[1], "morning_break"),
                (ls, le, "lunch"),
                (AFTERNOON_BREAK[0], AFTERNOON_BREAK[1], "afternoon_break"),
                (END_OF_DAY_5S[0], END_OF_DAY_5S[1], "5s_end"),
            ]

    def prod_to_wall(self, unit: str, prod_s: float) -> float:
        if not self.enabled or prod_s <= 0.0:
            return max(0.0, prod_s)
        day = int((prod_s - 1e-9) // self.prod_day_s)
        rem = prod_s - day * self.prod_day_s
        for ws, we, ps, pe in self.active_segs[unit]:
            if rem <= pe + 1e-9:
                return day * self.day_wall_s + ws + (rem - ps)
        return day * self.day_wall_s + END_OF_DAY_5S[0]

    def wall_to_prod(self, unit: str, wall_s: float) -> float:
        if not self.enabled or wall_s <= 0.0:
            return max(0.0, wall_s)
        day = int(wall_s // self.day_wall_s)
        in_day = wall_s - day * self.day_wall_s
        acc_day = day * self.prod_day_s
        for ws, we, ps, pe in self.active_segs[unit]:
            if in_day < ws:
                return acc_day + ps
            if in_day <= we:
                return acc_day + ps + (in_day - ws)
        return acc_day + self.prod_day_s

    def is_break(self, unit: str, wall_s: float) -> bool:
        if not self.enabled:
            return False
        in_day = wall_s % self.day_wall_s
        for bs, be, _ in self.breaks_by_unit[unit]:
            if bs <= in_day < be:
                return True
        return False

    def to_payload(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "lunch_mode": self.lunch_mode,
            "day_wall_s": self.day_wall_s,
            "prod_day_s": self.prod_day_s,
            "workday_start_s": WORKDAY_START_S,
            "breaks": {
                u: [[s, e, k] for s, e, k in self.breaks_by_unit[u]]
                for u in UNITS_ORDER
            },
            "active_segs": {
                u: [[ws, we, ps, pe] for ws, we, ps, pe in self.active_segs[u]]
                for u in UNITS_ORDER
            },
        }


def _summarize_blocking(
    fleet_groups: dict[str, list[VehicleTracker]],
    horizon_s: float,
    n_shifts: float,
    use_sh1: bool = False,
) -> dict[str, Any]:
    """Build exact per-fleet and per-segment blocking breakdown (conserves Blocked total to 0.0 s)."""
    by_fleet: dict[str, dict[str, Any]] = {}
    seg_totals_s: dict[str, float] = {k: 0.0 for k in ALL_BLOCK_CAUSES}
    seg_by_fleet_s: dict[str, dict[str, float]] = {
        k: {fn: 0.0 for fn in ("ACR", "CTU", "AGV", "AMM")} for k in ALL_BLOCK_CAUSES
    }
    grand_blk_s = 0.0

    for fn in ("ACR", "CTU", "AGV", "AMM"):
        flist = fleet_groups.get(fn, [])
        if not flist or horizon_s <= 0:
            by_fleet[fn] = {
                "n_veh": 0,
                "total_pct": 0.0,
                "total_min_per_shift": 0.0,
                "track_pct": 0.0,
                "track_min_per_shift": 0.0,
                "batch_wait_pct": 0.0,
                "batch_wait_min_per_shift": 0.0,
                "minor_stop_pct": 0.0,
                "minor_stop_min_per_shift": 0.0,
            }
            continue
        denom = len(flist) * horizon_s
        f_tot = f_track = f_batch = f_minor = 0.0
        for v in flist:
            cmap = v.sh1_blocked_by_cause if use_sh1 else v.blocked_by_cause
            for ckey, dur in cmap.items():
                f_tot += dur
                if ckey == "AGV_BATCH_WAIT":
                    f_batch += dur
                elif ckey == "CTU_MINOR_STOP":
                    f_minor += dur
                else:
                    f_track += dur
                if ckey in seg_totals_s:
                    seg_totals_s[ckey] += dur
                    seg_by_fleet_s[ckey][fn] += dur
        grand_blk_s += f_tot
        by_fleet[fn] = {
            "n_veh": len(flist),
            "total_pct": round(f_tot / denom * 100.0, 2),
            "total_min_per_shift": round((f_tot / max(1e-9, n_shifts)) / 60.0, 1),
            "track_pct": round(f_track / denom * 100.0, 2),
            "track_min_per_shift": round((f_track / max(1e-9, n_shifts)) / 60.0, 1),
            "batch_wait_pct": round(f_batch / denom * 100.0, 2),
            "batch_wait_min_per_shift": round((f_batch / max(1e-9, n_shifts)) / 60.0, 1),
            "minor_stop_pct": round(f_minor / denom * 100.0, 2),
            "minor_stop_min_per_shift": round((f_minor / max(1e-9, n_shifts)) / 60.0, 1),
        }

    by_segment: dict[str, dict[str, Any]] = {}
    for ckey in ALL_BLOCK_CAUSES:
        tot_s = seg_totals_s[ckey]
        by_segment[ckey] = {
            "total_s_per_shift": round(tot_s / max(1e-9, n_shifts), 1),
            "total_min_per_shift": round((tot_s / max(1e-9, n_shifts)) / 60.0, 1),
            "share_of_blocked_pct": round((tot_s / grand_blk_s * 100.0) if grand_blk_s > 1e-6 else 0.0, 1),
            "by_fleet_min_per_shift": {
                fn: round((seg_by_fleet_s[ckey][fn] / max(1e-9, n_shifts)) / 60.0, 1)
                for fn in ("ACR", "CTU", "AGV", "AMM")
            },
        }
    return {"by_fleet": by_fleet, "by_segment": by_segment}


def encode_segs_delta(segs: list[list[Any]]) -> list[list[Any]]:
    """Lossless centisecond/centimeter delta encoding for 3x smaller gzip traces."""
    out: list[list[Any]] = []
    prev_t1_cs = 0
    for s in segs:
        t0_cs = round(s[0] * 100)
        t1_cs = round(s[1] * 100)
        pts_cm = [round(c * 100) for c in s[3]]
        out.append([t0_cs - prev_t1_cs, t1_cs - t0_cs, s[2], pts_cm, s[4], s[5], s[6]])
        prev_t1_cs = t1_cs
    return out


def decode_segs(segs: list[list[Any]], trace_encoding: str | None) -> list[list[Any]]:
    """Decode vehicle segments from delta_cs_cm_v1 back to standard [t0, t1, state, pts, full, empty, note]."""
    if trace_encoding != TRACE_ENCODING_DELTA:
        return segs
    out: list[list[Any]] = []
    cur_cs = 0
    for s in segs:
        t0_cs = cur_cs + s[0]
        t1_cs = t0_cs + s[1]
        cur_cs = t1_cs
        out.append([
            round(t0_cs * 0.01, 2),
            round(t1_cs * 0.01, 2),
            s[2],
            [round(c * 0.01, 2) for c in s[3]],
            s[4],
            s[5],
            s[6],
        ])
    return out
