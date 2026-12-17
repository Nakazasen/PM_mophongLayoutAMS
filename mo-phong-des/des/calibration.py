"""FlexSim 2025 23-part FUSER benchmark calibration simulation."""

from __future__ import annotations

import heapq
import math
from collections import deque
from typing import Any

from des.config import FLEXSIM_23_PARTS, FLEXSIM_STATES, StationMeta
from des.geometry import (
    _acr_home_coords_and_slots,
    _acr_valid_bay_zs,
    _ctu_init_slot,
    _make_home_positions,
    acr_lane_for_face,
)
from des.network import ActiveMover, ControlPointNetwork, DepotQueueManager
from des.tracking import VehicleTracker, _summarize_blocking, travel_time_split_s


class _Fuser23CalibrationSim:
    """Replicates FlexSim 2025 IRIS2020 RPS FUSER.fsm (23 Oricon SKUs)."""

    def __init__(
        self,
        stations: list[StationMeta],
        n_acr: int,
        n_ctu: int,
        label: str,
        inventory_trigger_units: int = 8,
        record_trace: bool = True,
    ) -> None:
        self.stations = stations
        self.n_acr = n_acr
        self.n_ctu = n_ctu
        self.label = label
        self.inventory_trigger_units = inventory_trigger_units
        self.record_trace = record_trace
        self.takt_s = 115.0
        self.machines_per_shift = 238
        self.n_shifts = 5
        self.shift_s = self.machines_per_shift * self.takt_s  # 27,370 s
        self.active_horizon_s = self.n_shifts * self.shift_s  # 136,850 s
        self.calendar_span_s = 381600.0  # 106 h wall-clock matching image2..6 header

        self.fuser_dist = {st.std_num: (st.ctu_go_m, st.ctu_back_m) for st in self.stations if st.unit == "FUSER"}
        self.net = ControlPointNetwork(enable_blocking=True)
        self.n_b2_cal = (self.n_acr + 1) // 2
        self.cal_acr_blks = [0] * self.n_b2_cal + [1] * (self.n_acr - self.n_b2_cal)
        _, self.cal_home_slots = _acr_home_coords_and_slots(self.cal_acr_blks)

        self.homes = _make_home_positions(self.n_acr, self.n_ctu, 0, 0, acr_block_of_idx=self.cal_acr_blks)
        self.acrs = [VehicleTracker(f"ACR_{i + 1}", "ACR", self.homes["ACR"][i]) for i in range(self.n_acr)]
        self.ctus = [VehicleTracker(f"CTU_{i + 1}", "CTU", self.homes["CTU"][i]) for i in range(self.n_ctu)]

        self.parts_state = []
        for code, no, _k, std_n, qty, usage, start_qty in FLEXSIM_23_PARTS:
            go_m, bk_m = self.fuser_dist[std_n]
            init_hand = float(start_qty + (qty if start_qty <= self.inventory_trigger_units * usage + 1 else 0))
            rop = float(self.inventory_trigger_units * usage)
            self.parts_state.append({
                "code": code,
                "no": no,
                "std_num": std_n,
                "qty": float(qty),
                "usage": float(usage),
                "on_hand": init_hand,
                "rop": rop,
                "on_order": 0,
                "go_s": travel_time_split_s(go_m, 0.500, 9.0),
                "back_s": travel_time_split_s(bk_m, 0.500, 11.0),
            })

        self.stop_on_first = (self.n_acr == 1 and self.n_ctu == 1)
        self.acr_q: list[tuple[float, int]] = []
        self.ctu_q: list[tuple[float, float, int]] = []
        self.ev_seq = 0
        self.pq: list[tuple[float, int, str, Any]] = []
        self.acr_cal_s = 185.0
        self.conv_s = 97.0
        self.ctu_pick_s = 13.0
        self.ctu_swap_s = 13.0
        self.ctu_empty_s = 13.0
        self.ctu_charge_s = 30.0
        self.line_causes = frozenset(("UPPER_FUSER", "UPPER_CONVEYING", "LOWER_DLP", "LOWER_IMAGE"))

        self.acr_rr = 0
        self.trips_completed = 0
        self.stop_time_s: float | None = None
        self.stop_part: str = ""
        self.rec_h = self.active_horizon_s if self.record_trace else 0.0
        self.inv_sku_cfg = (
            [[round(ps["rop"], 2), 3, round(ps["on_hand"], 2)] for ps in self.parts_state]
            if self.rec_h > 0.0
            else []
        )
        self.inv_orders: list[list[Any]] = []
        self.inv_dispatches: list[list[Any]] = []
        self.inv_deliveries: list[list[Any]] = []
        self.inv_stockouts: list[list[Any]] = []
        self.cal_conv_items: list[list[int]] = []
        self.cal_v_swaps: list[list[int]] = []
        self.cal_op_swaps: list[list[int]] = []
        self.cal_acr_aisle_lock: dict[tuple[int, int], list[Any]] = {
            (blk, ln): ["", 0] for blk in (0, 1) for ln in range(10)
        }
        self.cal_ctu_depot = DepotQueueManager(
            self.net, "CTU", self.ctus, self.net.ctu_en_cids, self.net.ctu_bay_cids, self.net.ctu_ex_cids,
            self.net.by_name["WH_RET_EV_10"], _ctu_init_slot, min_active_lanes=1, step_s_per_m=2.0,
        )

    def _push(self, t: float, kind: str, payload: Any = None) -> None:
        self.ev_seq += 1
        heapq.heappush(self.pq, (t, self.ev_seq, kind, payload))

    def _try_wake_cell(self, cid: int, now: float) -> None:
        c = self.net.cells[cid]
        while c.waiters:
            if c.occupant is not None:
                return
            chosen_i = next((wi for wi, w in enumerate(c.waiters) if self.net.can_enter(w, cid, w.step_idx + 1)), None)
            if chosen_i is None:
                return
            if chosen_i == 0:
                w = c.waiters.popleft()
            else:
                dl = list(c.waiters)
                w = dl.pop(chosen_i)
                c.waiters = deque(dl)
            w.waiting_on_cid = None
            self._attempt_enter(w, w.step_idx + 1, now)
            return

    def _release_cell(self, cid: int, mover: ActiveMover, now: float) -> None:
        c = self.net.cells[cid]
        if c.occupant is mover:
            c.occupant = None
        self._try_wake_cell(cid, now)
        for xcid in self.net.crossing_watchers.get(cid, ()):
            self._try_wake_cell(xcid, now)

    def _run_dwell_or_advance(self, mover: ActiveMover, now: float) -> None:
        step = mover.steps[mover.step_idx]
        dwells = step["dwells"]
        if mover.dwell_idx < len(dwells):
            dur, d_state, dfull, dempty, dnote, demit, dcause = dwells[mover.dwell_idx]
            mover.dwell_idx += 1
            assert mover.curr_cell is not None
            c = self.net.cells[mover.curr_cell]
            mover.tracker.add_interval(now, now + dur, d_state, self.active_horizon_s, self.rec_h, [(c.x, c.z)], dfull, dempty, dnote, blk_cause=dcause)
            if demit is not None:
                self._push(now + dur, demit[0], demit[1])
            self._push(now + dur, "MOVER_DWELL_NEXT", mover)
            return
        next_idx = mover.step_idx + 1
        if next_idx >= len(mover.steps):
            last_cid = mover.curr_cell
            mover.curr_cell = None
            self.net.active_movers.discard(mover)
            if not mover.keep_last_cell:
                mover.tracker.available_at = now
                if last_cid is not None:
                    self._release_cell(last_cid, mover, now)
            self._push(now, mover.done_event[0], mover.done_event[1])
            return
        self._attempt_enter(mover, next_idx, now)

    def _attempt_enter(self, mover: ActiveMover, next_idx: int, now: float) -> None:
        step = mover.steps[next_idx]
        target_cid = step["cid"]
        target_cell = self.net.cells[target_cid]
        if self.net.can_enter(mover, target_cid, next_idx):
            if mover.blocked_since is not None:
                mover.tracker.add_interval(
                    mover.blocked_since, now, "Blocked", self.active_horizon_s, self.rec_h,
                    [mover.blocked_pos], mover.blocked_full, mover.blocked_empty,
                    f"{mover.blocked_cause} wait", blk_cause=mover.blocked_cause,
                )
                mover.blocked_since = None
                mover.waiting_on_cid = None
            target_cell.occupant = mover
            if mover.curr_cell is None:
                mover.curr_cell = target_cid
                mover.step_idx = next_idx
                mover.dwell_idx = 0
                self._run_dwell_or_advance(mover, now)
            else:
                prev_cid = mover.curr_cell
                prev_cell = self.net.cells[prev_cid]
                t_s = step["travel_s"]
                mover.tracker.add_interval(
                    now, now + t_s, step["state"], self.active_horizon_s, self.rec_h,
                    [(prev_cell.x, prev_cell.z), (target_cell.x, target_cell.z)],
                    step["full"], step["empty"], step["note"],
                )
                self._push(now + t_s, "MOVER_ARRIVE", (mover, prev_cid, target_cid, next_idx))
        else:
            if mover.blocked_since is None:
                mover.blocked_since = now
                if mover.curr_cell is not None:
                    cc = self.net.cells[mover.curr_cell]
                    mover.blocked_pos = (cc.x, cc.z)
                else:
                    mover.blocked_pos = mover.tracker.home_xy
                mover.blocked_cause = target_cell.cause
                mover.blocked_full = step["full"]
                mover.blocked_empty = step["empty"]
            if mover.waiting_on_cid != target_cid:
                mover.waiting_on_cid = target_cid
                target_cell.waiters.append(mover)

    def _start_cal_mover(
        self,
        v: VehicleTracker,
        steps: list[dict[str, Any]],
        now: float,
        done_event: tuple[str, Any],
        already_at_first_cell: bool = False,
        keep_last_cell: bool = False,
    ) -> None:
        v.available_at = float("inf")
        m = ActiveMover(v, steps, done_event, keep_last_cell=keep_last_cell)
        self.net.active_movers.add(m)
        if already_at_first_cell:
            first_cid = steps[0]["cid"]
            self.net.cells[first_cid].occupant = m
            m.curr_cell = first_cid
            m.step_idx = 0
            m.dwell_idx = 0
            self._run_dwell_or_advance(m, now)
        else:
            self._attempt_enter(m, 0, now)

    def _try_acr(self, now: float) -> None:
        while self.acr_q:
            chosen = None
            for off in range(self.n_acr):
                cand = (self.acr_rr + off) % self.n_acr
                if self.acrs[cand].available_at <= now + 1e-9:
                    chosen = cand
                    self.acr_rr = (cand + 1) % self.n_acr
                    break
            if chosen is None:
                break
            req_t, pidx = self.acr_q[0]
            v = self.acrs[chosen]
            vis_blk = self.cal_acr_blks[chosen]
            # Place FUSER-23 parts on nearby 1-pass East faces (Racks 5..7 -> Lanes 7..9) for compact 185 s FlexSim calibration loop
            rack_idx = 5 + (pidx % 3)
            face = 0
            vzs = _acr_valid_bay_zs(vis_blk, rack_idx)
            bay_z = vzs[(pidx // 3) % len(vzs)]
            lane = acr_lane_for_face(rack_idx, face)
            needed_dir = "N" if face == 0 else "S"
            lk = self.cal_acr_aisle_lock[(vis_blk, lane)]
            if lk[1] > 0:
                break
            lk[0] = needed_dir
            lk[1] += 1
            self.acr_q.pop(0)
            if self.rec_h > 0.0 and now <= self.rec_h:
                self.inv_dispatches.append([round(now, 1), pidx, chosen, 0])
            v.trips += 1
            v.boxes += 1
            seq, meta = self.net.build_acr_route_cells(vis_blk, rack_idx, face, bay_z, False, self.cal_home_slots[chosen])
            bay_idx = meta["bay_idx"]
            port_idx = meta["port_idx"]
            aisle_exit_idx = meta["aisle_exit_idx"]
            n_seq = len(seq)
            cal_s_per_m = 1.0 / 1.50
            travel_ts = [0.0] + [self.net.dist(seq[k - 1], seq[k]) * cal_s_per_m for k in range(1, n_seq)]
            tr_to_port = sum(travel_ts[: port_idx + 1])
            port_d = 15.0
            # Match FlexSim 2025 185 s delivery-to-conveyor benchmark for 1x1 stop calibration
            shelf_d = max(25.0, self.acr_cal_s - tr_to_port - port_d)
            dwells_map: dict[int, list[tuple[Any, ...]]] = {
                bay_idx: [(shelf_d, "LoadUnload", 1, 0, f"Lift {self.parts_state[pidx]['code']}", None, "")],
                port_idx: [(port_d, "LoadUnload", 1, 0, "Drop @Exit", ("ACR_DONE", (req_t, pidx, vis_blk)), "")],
            }
            steps = []
            for k in range(n_seq):
                if k <= bay_idx:
                    st_s, fc, ec, nt = "EmptyTravel", 0, 0, self.parts_state[pidx]["code"]
                elif k <= port_idx:
                    st_s, fc, ec, nt = "LoadedTravel", 1, 0, "→VirtualExit"
                else:
                    st_s, fc, ec, nt = "EmptyTravel", 0, 0, "→Home"
                ev_arr = ("CAL_ACR_AISLE_EXIT", (vis_blk, lane)) if (aisle_exit_idx is not None and k == aisle_exit_idx) else None
                steps.append({
                    "cid": seq[k], "travel_s": travel_ts[k], "state": st_s,
                    "full": fc, "empty": ec, "note": nt,
                    "dwells": dwells_map.get(k, ()), "on_arrive": ev_arr,
                })
            v.available_at = float("inf")
            m = ActiveMover(v, steps, ("CAL_ACR_RET", None))
            self.net.active_movers.add(m)
            self._attempt_enter(m, 0, now)

    def _try_ctu(self, now: float) -> None:
        while self.ctu_q:
            picked = self.cal_ctu_depot.pick_head_vehicle(now)
            if picked is None:
                break
            chosen, depot_lane = picked
            _, req_t, pidx, out_cidx = self.ctu_q.pop(0)
            self.cal_ctu_depot.mark_departing(chosen)
            ps = self.parts_state[pidx]
            v = self.ctus[chosen]
            ctu_gv = self.n_acr + chosen
            if self.rec_h > 0.0 and now <= self.rec_h:
                self.inv_dispatches.append([round(now, 1), pidx, ctu_gv, 1])
            v.trips += 1
            v.boxes += 1
            seq, stop_pos = self.net.build_route_cells("CTU", [("UPPER", [("FUSER", ps["std_num"])])], depot_lane=depot_lane)
            chg_idx = seq.index(self.net.by_name["CTU_CHARGE_C"])
            pt1_idx = seq.index(self.net.by_name["PT1_PICKUP"])
            st_idx = stop_pos[(0, "FUSER", ps["std_num"])]
            pt32_idx = seq.index(self.net.by_name["PT32_EMPTY"])
            n_seq = len(seq)
            base_ts = [0.0] + [self.net.dist(seq[k - 1], seq[k]) * 2.0 for k in range(1, n_seq)]
            depot_to_pt1_s = sum(base_ts[1 : pt1_idx + 1])
            line_go = sum(base_ts[k] for k in range(pt1_idx + 1, st_idx + 1) if self.net.cells[seq[k]].cause in self.line_causes)
            ext_go = sum(base_ts[k] for k in range(pt1_idx + 1, st_idx + 1) if self.net.cells[seq[k]].cause not in self.line_causes)
            go_sc = min(1.8, max(0.55, (ps["go_s"] - line_go) / max(1e-6, ext_go)))
            line_bk = sum(base_ts[k] for k in range(st_idx + 1, n_seq) if self.net.cells[seq[k]].cause in self.line_causes)
            ext_bk = sum(base_ts[k] for k in range(st_idx + 1, n_seq) if self.net.cells[seq[k]].cause not in self.line_causes)
            target_bk = max(50.0, ps["back_s"] - depot_to_pt1_s - 15.0)
            bk_sc = min(1.8, max(0.55, (target_bk - line_bk) / max(1e-6, ext_bk)))
            dwells_map = {
                chg_idx: [(self.ctu_charge_s, "Charging", 0, 0, "Charge 30s @C", None, "")],
                pt1_idx: [(self.ctu_pick_s, "LoadUnload", 1, 0, f"{ps['code']} pick", ("CAL_CONV_PICKED", out_cidx), "")],
                st_idx: [(self.ctu_swap_s, "LoadUnload", 1, 1, f"Swap @ STD{ps['std_num']}", ("DELIVER", (pidx, ctu_gv)), "")],
                pt32_idx: [(self.ctu_empty_s, "LoadUnload", 0, 1, "Drop empty Oricon @ 32", ("CAL_PT32_DROP", pidx), "")],
            }
            steps = []
            for k in range(n_seq):
                if k == 0:
                    ts = 0.0
                elif k <= pt1_idx:
                    ts = base_ts[k]
                elif k <= st_idx:
                    ts = base_ts[k] if self.net.cells[seq[k]].cause in self.line_causes else base_ts[k] * go_sc
                else:
                    ts = base_ts[k] if self.net.cells[seq[k]].cause in self.line_causes else base_ts[k] * bk_sc
                if k < pt1_idx:
                    st_str, fc, ec, note_s = "EmptyTravel", 0, 0, "Bãi→C→1"
                elif k <= st_idx:
                    st_str, fc, ec, note_s = "LoadedTravel", 1, 0, f"→FUSER STD{ps['std_num']}"
                elif k <= pt32_idx:
                    st_str, fc, ec, note_s = "EmptyTravel", 0, 1, "→EmptyBoxReturn (32)"
                else:
                    st_str, fc, ec, note_s = "EmptyTravel", 0, 0, "→Bãi chờ CTU"
                steps.append({"cid": seq[k], "travel_s": ts, "state": st_str, "full": fc, "empty": ec, "note": note_s, "dwells": dwells_map.get(k, [])})
            self._start_cal_mover(v, steps, now, ("CAL_CTU_DEPOT_ENTER", chosen), already_at_first_cell=True, keep_last_cell=True)

    def _summarize_fleet(self, flist: list[VehicleTracker], add_home_queue_est: bool) -> dict[str, Any]:
        tot = {s: 0.0 for s in FLEXSIM_STATES}
        for v in flist:
            v_fin = {s: v.busy_s[s] for s in FLEXSIM_STATES}
            # Truncate if sim ended early on line stop
            if self.stop_on_first and self.sim_end_s < self.active_horizon_s:
                v_fin = {s: 0.0 for s in FLEXSIM_STATES}
                for seg_item in v.trace:
                    if seg_item[0] < self.sim_end_s:
                        v_fin[FLEXSIM_STATES[seg_item[2]]] += min(self.sim_end_s, seg_item[1]) - seg_item[0]
            act = sum(v_fin[s] for s in FLEXSIM_STATES if s != "Idle")
            v_fin["Idle"] = max(0.0, self.sim_end_s - act)
            for s in FLEXSIM_STATES:
                tot[s] += v_fin[s]
        denom = len(flist) * self.sim_end_s
        pct = {s: round(tot[s] / denom * 100.0, 2) for s in FLEXSIM_STATES}
        active_pct = round(100.0 - pct["Idle"], 2)
        out = {
            "active_util_pct": active_pct,
            "states_pct": pct,
        }
        if add_home_queue_est and len(flist) > 1:
            # In a strict serial home-point queue of size N with round-robin dispatch and no siding bypass,
            # the (N - 1)/N trailing fraction of idle vehicles waits blocked behind the front leader's allocation.
            home_blk = round(pct["Idle"] * ((len(flist) - 1.0) / len(flist)), 2)
            out["serial_home_cp_blocked_est_pct"] = home_blk
            out["flexsim_equiv_total_pct"] = round(active_pct + home_blk, 2)
        return out

    def run(self) -> tuple[dict[str, Any], dict[str, Any]]:
        self._push(self.takt_s, "TICK", 1)
        self.sim_end_s = self.active_horizon_s
        while self.pq:
            now, _, kind, payload = heapq.heappop(self.pq)
            if now > self.active_horizon_s + 1e-6:
                break
            if kind == "MOVER_ARRIVE":
                m_obj, p_cid, c_cid, s_idx = payload
                m_obj.curr_cell = c_cid
                m_obj.step_idx = s_idx
                m_obj.dwell_idx = 0
                self._release_cell(p_cid, m_obj, now)
                if p_cid in self.cal_ctu_depot.bay_to_rc:
                    self.cal_ctu_depot.on_bay_released(p_cid, m_obj.vid, now, self._start_cal_mover, "CAL_CTU_DEPOT_ARRIVED")
                ev_arr = m_obj.steps[s_idx].get("on_arrive")
                if ev_arr is not None:
                    self._push(now, ev_arr[0], ev_arr[1])
                self._run_dwell_or_advance(m_obj, now)
            elif kind == "MOVER_DWELL_NEXT":
                self._run_dwell_or_advance(payload, now)
            elif kind == "CAL_ACR_AISLE_EXIT":
                b_ex, l_ex = payload
                lk = self.cal_acr_aisle_lock[(b_ex, l_ex)]
                if lk[1] > 0:
                    lk[1] -= 1
                    if lk[1] == 0:
                        lk[0] = ""
                self._try_acr(now)
            elif kind == "CAL_ACR_RET":
                self._try_acr(now)
            elif kind == "TICK":
                tick_no = payload
                stopped = False
                for pidx, ps in enumerate(self.parts_state):
                    prev_h = ps["on_hand"]
                    ps["on_hand"] -= ps["usage"]
                    if self.rec_h > 0.0 and now <= self.rec_h and prev_h > 1e-9:
                        if math.ceil(max(0.0, ps["on_hand"]) / ps["qty"] - 1e-9) < math.ceil(prev_h / ps["qty"] - 1e-9):
                            self.cal_op_swaps.append([0, int(round(now * 10.0)), ps["std_num"] - 1])
                    if ps["on_hand"] < -1e-9:
                        if self.rec_h > 0.0 and now <= self.rec_h:
                            self.inv_stockouts.append([round(now, 1), pidx])
                        if self.stop_time_s is None:
                            self.stop_time_s = now
                            self.stop_part = f"{ps['code']} (STD{ps['std_num']})"
                        if self.stop_on_first:
                            self.sim_end_s = now
                            stopped = True
                            break
                        ps["on_hand"] = 0.0
                    if ps["on_hand"] + ps["on_order"] * ps["qty"] <= ps["rop"] + 1e-9:
                        ps["on_order"] += 1
                        self.acr_q.append((now, pidx))
                        if self.rec_h > 0.0 and now <= self.rec_h:
                            self.inv_orders.append([round(now, 1), pidx])
                if stopped:
                    break
                self._try_acr(now)
                self._try_ctu(now)
                if tick_no < self.n_shifts * self.machines_per_shift:
                    self._push((tick_no + 1) * self.takt_s, "TICK", tick_no + 1)
            elif kind == "ACR_DONE":
                req_t, pidx, vis_blk = payload
                out_cidx: int | None = None
                if self.rec_h > 0.0 and now <= self.rec_h:
                    out_cidx = len(self.cal_conv_items)
                    self.cal_conv_items.append([0 if vis_blk == 1 else 1, int(round(now * 10.0)), int(round((now + self.conv_s) * 10.0)), int(round((self.active_horizon_s + 60.0) * 10.0)), pidx])
                self._push(now + self.conv_s, "CONV_DONE", (req_t, pidx, out_cidx))
                self._try_acr(now)
            elif kind == "CONV_DONE":
                req_t, pidx, out_cidx = payload
                self.ctu_q.append((now, req_t, pidx, out_cidx))
                self._try_ctu(now)
            elif kind == "CAL_CONV_PICKED":
                if payload is not None and self.rec_h > 0.0 and payload < len(self.cal_conv_items):
                    self.cal_conv_items[payload][3] = int(round(now * 10.0))
            elif kind == "CAL_PT32_DROP":
                if self.rec_h > 0.0 and now <= self.rec_h:
                    self.cal_conv_items.append([4, int(round(max(0.0, now - self.ctu_empty_s) * 10.0)), int(round(now * 10.0)), int(round((now + 45.0) * 10.0)), payload])
            elif kind == "DELIVER":
                pidx, g_vidx = payload
                self.parts_state[pidx]["on_hand"] += self.parts_state[pidx]["qty"]
                self.parts_state[pidx]["on_order"] -= 1
                self.trips_completed += 1
                if self.rec_h > 0.0 and now <= self.rec_h:
                    self.inv_deliveries.append([round(now, 1), pidx, g_vidx, round(self.parts_state[pidx]["on_hand"], 2)])
                    self.cal_v_swaps.append([0, int(round(max(0.0, now - self.ctu_swap_s) * 10.0)), int(round(now * 10.0)), self.parts_state[pidx]["std_num"] - 1, g_vidx])
            elif kind == "CAL_CTU_DEPOT_ENTER":
                self.cal_ctu_depot.begin_return_entry(payload, now, self._start_cal_mover, "CAL_CTU_DEPOT_ARRIVED")
            elif kind == "CAL_CTU_DEPOT_ARRIVED":
                d_vid, d_r, d_p = payload
                self.cal_ctu_depot.on_depot_step_arrived(d_vid, d_r, d_p, now, self._start_cal_mover, "CAL_CTU_DEPOT_ARRIVED", self._try_ctu)
            elif kind == "CTU_DONE":
                self._try_ctu(now)

        # Flush blocked movers up to sim_end_s
        for m in list(self.net.active_movers):
            if m.blocked_since is not None and m.blocked_since < self.sim_end_s:
                m.tracker.add_interval(
                    m.blocked_since, self.sim_end_s, "Blocked", self.active_horizon_s, self.rec_h,
                    [m.blocked_pos], m.blocked_full, m.blocked_empty,
                    f"{m.blocked_cause} wait", blk_cause=m.blocked_cause,
                )
                m.blocked_since = None
        trace_h = min(self.sim_end_s, self.rec_h) if self.stop_on_first else self.rec_h
        veh_traces = []
        for flist in (self.acrs, self.ctus):
            for v in flist:
                clipped = []
                sh1 = {s: 0.0 for s in FLEXSIM_STATES}
                for seg_item in v.trace:
                    if seg_item[0] < trace_h:
                        c1 = min(trace_h, seg_item[1])
                        if c1 - seg_item[0] >= 0.02:
                            clipped.append([round(seg_item[0], 2), round(c1, 2), seg_item[2], seg_item[3], seg_item[4], seg_item[5], seg_item[6]])
                        sh1[FLEXSIM_STATES[seg_item[2]]] += c1 - seg_item[0]
                act1 = sum(sh1[s] for s in FLEXSIM_STATES if s != "Idle")
                sh1["Idle"] = max(0.0, trace_h - act1)
                veh_traces.append({
                    "id": v.vid,
                    "fleet": v.fleet,
                    "home": list(v.home_xy),
                    "pct": {s: round(sh1[s] / max(1.0, trace_h) * 100.0, 1) for s in FLEXSIM_STATES},
                    "util": round(act1 / max(1.0, trace_h) * 100.0, 1),
                    "segs": clipped,
                })

        summary = {
            "label": self.label,
            "n_acr": self.n_acr,
            "n_ctu": self.n_ctu,
            "inventory_trigger_units": self.inventory_trigger_units,
            "takt_s": self.takt_s,
            "active_horizon_s": self.active_horizon_s,
            "calendar_span_s": self.calendar_span_s,
            "sim_end_s": round(self.sim_end_s, 2),
            "line_stopped": self.stop_time_s is not None,
            "first_stop_s": round(self.stop_time_s, 2) if self.stop_time_s is not None else None,
            "first_stop_part": self.stop_part,
            "trips_completed_5d": self.trips_completed,
            "trips_per_shift": round(self.trips_completed / self.n_shifts, 2),
            "acr": self._summarize_fleet(self.acrs, add_home_queue_est=(self.n_acr > 1)),
            "ctu": self._summarize_fleet(self.ctus, add_home_queue_est=(self.n_ctu > 1)),
            "flexsim_reference": (
                {"first_stop_s": 7047.93, "ctu_util_pct": 73.79, "acr_util_pct": 17.77, "source": "Ảnh FlexSim.xlsx image4 & image5"}
                if (self.n_acr == 1 and self.n_ctu == 1)
                else {"first_stop_s": None, "trips_5d_log": 195, "ctu_util_range_pct": [77.22, 83.16], "acr_util_range_pct": [64.50, 67.96], "source": "Ảnh FlexSim.xlsx image6 (gồm Blocked Before Home Point)"}
            ),
        }
        cal_blk = _summarize_blocking({"ACR": self.acrs, "CTU": self.ctus, "AGV": [], "AMM": []}, trace_h, max(1.0, trace_h / self.shift_s), use_sh1=True)
        trace_obj = {
            "label": self.label,
            "horizon_s": round(trace_h, 1),
            "n_shifts": max(1, math.ceil(trace_h / self.shift_s)),
            "shift_s": self.shift_s,
            "machines_per_shift": self.machines_per_shift,
            "takt_s": self.takt_s,
            "fleet_counts": {"ACR": self.n_acr, "CTU": self.n_ctu, "AGV": 0, "AMM": 0},
            "first_stop_s": round(self.stop_time_s, 1) if self.stop_time_s is not None else None,
            "first_stop_info": self.stop_part,
            "stockouts": ([{"t": round(self.stop_time_s, 1), "mode": "CTU", "part_no": self.stop_part, "unit": "FUSER", "std": ""}] if self.stop_time_s is not None else []),
            "door_passages_h": round((sum(v.trips for v in self.ctus) * 2) / (self.sim_end_s / 3600.0), 1),
            "door_peak_h": round((sum(v.trips for v in self.ctus) * 2) / (self.sim_end_s / 3600.0), 1),
            "blocked_summary": cal_blk,
            "vehicles": veh_traces,
            "skus_local": [
                [ps["code"], f"FUSER Oricon {ps['code']}", "FUSER", f"STD{ps['std_num']}", ps["std_num"], 0, round(ps["usage"], 4), round(ps["qty"], 4)]
                for ps in self.parts_state
            ],
            "inv": {
                "sku_cfg": self.inv_sku_cfg,
                "orders": self.inv_orders,
                "dispatches": self.inv_dispatches,
                "deliveries": self.inv_deliveries,
                "stockouts": self.inv_stockouts,
            },
            "conv_items": self.cal_conv_items,
            "v_swaps": self.cal_v_swaps,
            "op_swaps": self.cal_op_swaps,
        }
        return summary, trace_obj


def run_fuser23_calibration(
    stations: list[StationMeta],
    n_acr: int,
    n_ctu: int,
    label: str,
    inventory_trigger_units: int = 8,
    record_trace: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run FlexSim 2025 23-part FUSER benchmark calibration."""
    return _Fuser23CalibrationSim(
        stations, n_acr, n_ctu, label,
        inventory_trigger_units=inventory_trigger_units,
        record_trace=record_trace,
    ).run()
