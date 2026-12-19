"""Integrated 4-fleet Discrete-Event Simulation engine (_SeedSimulator + run_integrated_scenario)."""

from __future__ import annotations

import heapq
import math
import random
from collections import Counter, deque
from dataclasses import dataclass
from typing import Any

import numpy as np

import domain_rules as dr
from des.config import (
    ALL_BLOCK_CAUSES,
    BomSku,
    FLEXSIM_STATES,
    LiveSku,
    SimConfig,
    UNITS_ORDER,
)
from des.geometry import (
    ACR_OPP_CHARGE_S,
    ACR_PORT_DWELL_S,
    ACR_SPEED_M_S,
    ACR_TURN_180_S,
    AGV_DEPOT_ROWS,
    AMM_DEPOT_ROWS,
    CTU_CONVEYOR_PRECALL_S,
    DEPOT_STEP_S_PER_M,
    FUSER_ONLY_RETURN_SAVING_M,
    _acr_aux_slot,
    _acr_home_coords_and_slots,
    _agv_init_slot,
    _amm_init_slot,
    _assign_acr_sku_slots,
    _ctu_init_slot,
    _make_home_positions,
    acr_lane_for_face,
    station_route_order,
)
from des.network import ActiveMover, ControlPointNetwork, DepotQueueManager
from des.tracking import (
    ProductionCalendar,
    VehicleTracker,
    _summarize_blocking,
    travel_time_split_s,
)


@dataclass
class _ScenarioShared:
    """Immutable scenario-wide precomputed layout, calendar, and ACR slotting state."""

    cal: ProductionCalendar
    prod_shift_s: float
    total_prod_s: float
    shift_s: float
    horizon_s: float
    total_ticks: int
    n_b2: int
    n_b3: int
    b2_share: float
    sku_acr_block: dict[int, int]
    acr_block_of_idx: list[int]
    acr_home_slots: list[tuple[int, int, int]]
    sku_acr_slot: dict[int, tuple[int, int, str, int]]
    base_s_per_m: float
    ctu_s_per_m: float


def _prepare_scenario_shared(skus_bom: list[BomSku], cfg: SimConfig) -> _ScenarioShared:
    cal = ProductionCalendar(enabled=cfg.enable_calendar, lunch_mode=cfg.lunch_mode, n_days=cfg.n_shifts)
    prod_shift_s = cfg.machines_per_shift * cfg.takt_s
    total_prod_s = cfg.n_shifts * prod_shift_s
    shift_s = cal.day_wall_s
    horizon_s = cal.horizon_wall_s
    total_ticks = cfg.n_shifts * cfg.machines_per_shift

    active_set = set(cfg.active_units)
    ctu_boms = [b for b in skus_bom if b.mode == 'CTU' and b.unit in active_set]
    sku_acr_block: dict[int, int] = {}
    if cfg.acr_block_split is not None:
        n_b2, n_b3, b2_share = cfg.acr_block_split
        assert n_b2 + n_b3 == cfg.n_acr, 'acr_block_split must sum to n_acr'
    else:
        n_b2 = (cfg.n_acr + 1) // 2
        n_b3 = cfg.n_acr - n_b2
        b2_share = (n_b2 / cfg.n_acr) if cfg.n_acr > 0 else 1.0

    tot_b = sum(b.boxes_day for b in ctu_boms)
    hancon_est = 6.0 if (cfg.include_hancon_supply and cfg.acr_block_split is None and n_b3 > 0) else 0.0
    target_b2 = max(0.0, (tot_b + hancon_est) * b2_share - hancon_est) if n_b3 > 0 else tot_b
    target_b3 = max(0.0, tot_b - target_b2)
    cur_b2 = 0.0
    cur_b3 = 0.0
    for b in sorted(ctu_boms, key=lambda x: (-x.boxes_day, x.idx)):
        if n_b3 == 0 or (target_b2 - cur_b2) >= (target_b3 - cur_b3) - 1e-6:
            sku_acr_block[b.idx] = 0
            cur_b2 += b.boxes_day
        else:
            sku_acr_block[b.idx] = 1
            cur_b3 += b.boxes_day
    acr_block_of_idx = [0] * n_b2 + [1] * n_b3
    _, acr_home_slots = _acr_home_coords_and_slots(acr_block_of_idx)
    sku_acr_slot = _assign_acr_sku_slots(ctu_boms, sku_acr_block)
    base_s_per_m = dr.SEC_PER_METER  # 30 m/min = 2.0 s/m (all moving vehicles: CTU, AGV, AMM)
    ctu_s_per_m = (60.0 / cfg.ctu_speed_m_per_min) if cfg.ctu_use_excel_speed else (1.0 / cfg.ctu_speed_straight_m_s)
    return _ScenarioShared(
        cal=cal, prod_shift_s=prod_shift_s, total_prod_s=total_prod_s,
        shift_s=shift_s, horizon_s=horizon_s, total_ticks=total_ticks,
        n_b2=n_b2, n_b3=n_b3, b2_share=b2_share,
        sku_acr_block=sku_acr_block, acr_block_of_idx=acr_block_of_idx,
        acr_home_slots=acr_home_slots, sku_acr_slot=sku_acr_slot,
        base_s_per_m=base_s_per_m, ctu_s_per_m=ctu_s_per_m,
    )


class _SeedSimulator:
    """Per-seed integrated 4-fleet DES runner with cohesive dispatcher methods."""

    def __init__(
        self,
        skus_bom: list[BomSku],
        cfg: SimConfig,
        shared: _ScenarioShared,
        seed_i: int,
        seed: int,
        stop_counter_by_mode: dict[str, Counter[str]],
        key_buffers: dict[str, int],
    ) -> None:
        self.skus_bom = skus_bom
        self.cfg = cfg
        self.cal = shared.cal
        self.prod_shift_s = shared.prod_shift_s
        self.total_prod_s = shared.total_prod_s
        self.shift_s = shared.shift_s
        self.horizon_s = shared.horizon_s
        self.total_ticks = shared.total_ticks
        self.n_b2 = shared.n_b2
        self.n_b3 = shared.n_b3
        self.b2_share = shared.b2_share
        self.sku_acr_block = shared.sku_acr_block
        self.acr_block_of_idx = shared.acr_block_of_idx
        self.acr_home_slots = shared.acr_home_slots
        self.sku_acr_slot = shared.sku_acr_slot
        self.base_s_per_m = shared.base_s_per_m
        self.ctu_s_per_m = shared.ctu_s_per_m
        self.stop_counter_by_mode = stop_counter_by_mode
        self.key_buffers = key_buffers
        self.seed_i = seed_i
        self.seed = seed
        self.rng = random.Random(seed)
        self.active_unit_set = set(cfg.active_units)
        self.active_units = tuple(u for u in UNITS_ORDER if u in self.active_unit_set)
        self.fuser_only = bool(cfg.fuser_only_short_return or (len(self.active_units) == 1 and self.active_units[0] == "FUSER"))
        self.rec_h = self.horizon_s if (cfg.record_trace_shift1 and seed_i == 0) else 0.0
        self.net = ControlPointNetwork(enable_blocking=cfg.enable_blocking, fuser_only=self.fuser_only)
        self.homes = _make_home_positions(cfg.n_acr, cfg.n_ctu, cfg.n_agv, cfg.n_amm, acr_block_of_idx=self.acr_block_of_idx)
        self.acrs = [VehicleTracker(f'ACR_{i + 1}', 'ACR', self.homes['ACR'][i]) for i in range(cfg.n_acr)]
        self.ctus = [VehicleTracker(f'CTU_{i + 1}', 'CTU', self.homes['CTU'][i]) for i in range(cfg.n_ctu)]
        self.agvs = [VehicleTracker(f'AGV_{i + 1}', 'AGV', self.homes['AGV'][i]) for i in range(cfg.n_agv)]
        self.amms = [VehicleTracker(f'AMM_{i + 1}', 'AMM', self.homes['AMM'][i]) for i in range(cfg.n_amm)]
        self.veh_offset = {
            'ACR': 0,
            'CTU': cfg.n_acr,
            'AGV': cfg.n_acr + cfg.n_ctu,
            'AMM': cfg.n_acr + cfg.n_ctu + cfg.n_agv,
        }
        self.acr_s_per_m = 1.0 / ACR_SPEED_M_S
        self._init_live_skus()
        self._init_queues_and_counters()
        self._schedule_inbound_arrivals()

    def _leg_time(self, dist_m: float, corner_m: float, mode: str = "AGV") -> float:
        if mode == "CTU":
            if self.cfg.ctu_use_excel_speed:
                return dist_m * (60.0 / self.cfg.ctu_speed_m_per_min)
            return travel_time_split_s(dist_m, self.cfg.ctu_speed_straight_m_s, corner_m)
        return dist_m * dr.SEC_PER_METER

    def _init_live_skus(self) -> None:
        # Initialize all 488 SKUs in steady-state (s, Q) renewal phase (locked +2xTakt baseline in domain_rules.py)
        eff_policy = "rigid_3_2" if self.cfg.rigid_buffers else self.cfg.rack_policy
        trig_mode = self.cfg.pull_trigger_mode  # "box_place" (Hanazaki rule) | "box_place_1box" | "legacy_piece"
        extra_box_map = dict(self.cfg.hot_sku_extra_boxes)
        prestage_map_by_part = dict(self.cfg.morning_prestage_extra_boxes)
        delay_override_map = dict(self.cfg.fault_sku_delay_takts)
        ret_save_m = FUSER_ONLY_RETURN_SAVING_M if self.fuser_only else 0.0
        self.live_skus: list[LiveSku] = []
        self.morning_prestage_map: dict[int, int] = {}
        for b in self.skus_bom:
            prep_est = self.cfg.agv_load_per_box_s if self.cfg.agv_instant_batch else self.cfg.agv_batch_window_s
            amm_precall_lt_est = 0.0
            if b.mode == "CTU":
                go_s = self._leg_time(b.ctu_go_m, 9.0, mode="CTU")
                bk_m = max(40.0, b.ctu_back_m - (ret_save_m if b.unit == "FUSER" else 0.0))
                back_s = self._leg_time(bk_m, 11.0, mode="CTU")
                base_lt = self.cfg.acr_cycle_s + self.cfg.conv_total_s + self.cfg.ctu_pick_s + go_s + self.cfg.ctu_swap_s
            elif b.mode == "AGV":
                go_m = max(40.0, b.agv_go_m - self.cfg.agv_rt_delta_m / 2.0)
                bk_m = max(40.0, b.agv_back_m - self.cfg.agv_rt_delta_m / 2.0 - (ret_save_m if b.unit == "FUSER" else 0.0))
                go_s = self._leg_time(go_m, 9.0, mode="AGV")
                back_s = self._leg_time(bk_m, 9.0, mode="AGV")
                prep_est = self.cfg.agv_load_per_box_s if (self.cfg.agv_instant_batch or self.cfg.agv_max_batch <= 1) else self.cfg.agv_batch_window_s
                agv_line_op_s = 2.0 * self.cfg.agv_xyz_dwell_s + (self.cfg.agv_under_table_travel_s if self.cfg.agv_separate_under_table else 0.0)
                base_lt = prep_est + go_s + agv_line_op_s
            else:  # AMM (single-SKU threshold uses 1 x 127 s; precall tracks max_batch x 127 s for multi-stop departure shift)
                go_s = self._leg_time(b.amm_go_m, 9.0, mode="AMM")
                bk_m = max(40.0, b.amm_back_m - (ret_save_m if b.unit == "FUSER" else 0.0))
                back_s = self._leg_time(bk_m, 9.0, mode="AMM")
                one_box_handle = (
                    self.cfg.amm_wh_flat_swap_s
                    + self.cfg.amm_wh_load_per_box_s
                    + self.cfg.amm_wh_drop_per_box_s
                    + self.cfg.amm_open_lid_s
                    + self.cfg.amm_collect_empty_s
                    + self.cfg.amm_supply_full_s
                )
                base_lt = go_s + one_box_handle + self.cfg.amm_safety_margin_s
                lid_est_batch = self.cfg.amm_open_lid_s * (self.cfg.amm_max_batch if (self.cfg.amm_lid_per_box or self.cfg.amm_lid_per_stop) else 1)
                amm_precall_lt_est = go_s + (
                    self.cfg.amm_wh_flat_swap_s
                    + self.cfg.amm_max_batch * (self.cfg.amm_wh_load_per_box_s + self.cfg.amm_wh_drop_per_box_s)
                    + lid_est_batch
                    + self.cfg.amm_max_batch * (self.cfg.amm_collect_empty_s + self.cfg.amm_supply_full_s)
                ) + self.cfg.amm_safety_margin_s

            sku_delay_takts = float(delay_override_map.get(b.part_no, dr.DELAY_MARGIN_TAKTS))
            pol = dr.compute_sku_pull_policy(
                mode=b.mode,
                usage=b.usage,
                qty_box=b.qty_box,
                sec_per_box=b.sec_per_box,
                base_lt=base_lt,
                takt_s=self.cfg.takt_s,
                trigger_mode=trig_mode,
                rack_policy=eff_policy,
                acr_cycle_s=self.cfg.acr_cycle_s,
                prep_est_s=prep_est,
                enable_blocking=self.cfg.enable_blocking,
                ctu_availability=self.cfg.ctu_availability,
                delay_margin_takts=sku_delay_takts,
            )
            max_b = pol.max_boxes
            rop = pol.rop
            rop_lt_use = pol.rop_lt_use
            init_lo = pol.init_lo
            init_hi = pol.init_hi
            extra_b = extra_box_map.get(b.part_no, 0)
            if extra_b > 0:
                # Diagnostic Tier-1 local buffer upgrade (within 2x3T rear rack ceiling); never mutates domain_rules.py
                max_b += extra_b
                rop = min(max_b * b.qty_box - b.usage, rop + extra_b * b.qty_box)
                rop_lt_use = min((max_b - 1) * b.sec_per_box, rop_lt_use + extra_b * b.sec_per_box)
                init_lo = min(max_b * b.qty_box, init_lo + extra_b * b.qty_box)
                init_hi = min(max_b * b.qty_box, init_hi + extra_b * b.qty_box)
            init_h = self.rng.uniform(init_lo, init_hi)

            if b.unit not in self.active_unit_set:
                init_h = float(b.qty_box)
            elif self.cfg.init_stock_mode == "zero":
                init_h = 0.0
            elif self.cfg.init_stock_mode == "one_box":
                init_h = float(b.qty_box)

            pre_b = int(prestage_map_by_part.get(b.part_no, 0))
            if pre_b > 0 and b.unit in self.active_unit_set:
                # Countermeasure 1 (DS1): Start-of-day pre-staged buffer boxes at bottleneck stations (keeps +2xTakt ROP)
                self.morning_prestage_map[b.idx] = pre_b
                max_b += pre_b
                init_h += pre_b * b.qty_box
            if self.seed_i == 0 and b.part_no in ("3V2L700140", "3V2ND29010", "3V2XC29011", "3V2L712010"):
                self.key_buffers[b.part_no] = max_b
            amm_precall_p = 0.0
            if b.mode == "AMM":
                pre_lt_tot = amm_precall_lt_est + sku_delay_takts * self.cfg.takt_s
                amm_precall_p = min(max_b * b.qty_box - b.usage, max(rop, math.ceil(pre_lt_tot / self.cfg.takt_s) * b.usage))
            self.live_skus.append(LiveSku(
                bom=b,
                go_s=go_s,
                back_s=back_s,
                max_boxes=max_b,
                rop_parts=rop,
                on_hand=init_h,
                amm_precall_parts=amm_precall_p,
                lead_time_s=rop_lt_use,
                delay_takts=sku_delay_takts,
            ))

    def _init_queues_and_counters(self) -> None:
        # Event heap: (time_s, seq, kind, payload)
        self.ev_seq = 0
        self.pq: list[tuple[float, int, str, Any]] = []
        # Queues & instrumentation
        self.acr_queues: list[list[tuple[float, str, int, int | None]]] = [[], []]
        self.ctu_ready: list[tuple[float, float, str, int, int | None, float]] = []
        self.agv_pending: dict[str, list[tuple[float, int]]] = {"UPPER": [], "LOWER": []}
        self.agv_staging: list[dict[str, Any]] = []
        self.amm_pending: list[tuple[float, float, int]] = []

        self.depot_s_per_m = max(self.base_s_per_m, DEPOT_STEP_S_PER_M)
        self.ctu_depot = DepotQueueManager(
            self.net, "CTU", self.ctus, self.net.ctu_en_cids, self.net.ctu_bay_cids, self.net.ctu_ex_cids,
            self.net.by_name["WH_RET_EV_10"], _ctu_init_slot, min_active_lanes=3, step_s_per_m=self.depot_s_per_m,
        )
        self.agv_depot = DepotQueueManager(
            self.net, "AGV", self.agvs, self.net.agv_en_cids, self.net.agv_bay_cids, self.net.agv_ex_cids,
            self.net.by_name["AGV_CHARGE_A"], _agv_init_slot, min_active_lanes=AGV_DEPOT_ROWS, step_s_per_m=self.depot_s_per_m,
        )
        self.amm_depot = DepotQueueManager(
            self.net, "AMM", self.amms, self.net.amm_en_cids, self.net.amm_bay_cids, self.net.amm_ex_cids,
            self.net.by_name["WH_RET_EV_15"], _amm_init_slot, min_active_lanes=AMM_DEPOT_ROWS, step_s_per_m=self.depot_s_per_m,
        )

        # WCS narrow-aisle lock: enforces max 1 active ACR per isolated rack lane (Lanes 0..8)
        # Prevents both opposite-direction deadlocks AND same-direction trailing waits behind a lifting ACR
        self.acr_aisle_lock: dict[tuple[int, int], list[Any]] = {
            (blk, ln): ["", 0] for blk in (0, 1) for ln in range(10)
        }
        self.conv_out_count = 0
        self.conv_out_peak = 0
        self.conv_pt1_peak = 0
        self.conv_out_full_events = 0
        self.conv_out_block_s = 0.0
        self.conv_out_waiters: deque[tuple[ActiveMover, float]] = deque()
        unit_idx_map = {u: i for i, u in enumerate(UNITS_ORDER)}
        self.st_code_of_sku = [unit_idx_map[b.unit] * 20 + (b.std_num - 1) for b in self.skus_bom]
        self.conv_items: list[list[int]] = []  # [kind, t_enter_ds, t_arr_ds, t_exit_ds, ref_id]
        self.v_swaps: list[list[int]] = []     # [kind, t_start_ds, t_end_ds, st_code, veh_gidx]
        self.op_swaps: list[list[int]] = []    # [mode_id, t_ds, st_code]

        self.lead_times: dict[str, list[float]] = {"CTU": [], "AGV": [], "AMM": []}
        self.lead_times_by_line: dict[str, dict[str, list[float]]] = {
            u: {"CTU": [], "AGV": [], "AMM": []} for u in UNITS_ORDER
        }
        self.cycle_times: dict[str, list[float]] = {"CTU": [], "AGV": [], "AMM": []}
        self.veh_trip_start: dict[str, float] = {}
        self.veh_trip_cycles_s: dict[str, list[float]] = {
            v.vid: [] for v in (self.acrs + self.ctus + self.agvs + self.amms)
        }
        self._agv_disp_sched_t: float = -1.0
        self.line_stopped: dict[str, bool] = {u: False for u in UNITS_ORDER}
        self.line_stop_start: dict[str, float | None] = {u: None for u in UNITS_ORDER}
        self.line_stop_last_t: dict[str, float] = {u: 0.0 for u in UNITS_ORDER}
        self.line_stop_cause: dict[str, int | None] = {u: None for u in UNITS_ORDER}
        self.line_blocking_skus: dict[str, dict[int, float]] = {u: {} for u in UNITS_ORDER}
        self.line_machines_shift: dict[str, list[int]] = {u: [0] * self.cfg.n_shifts for u in UNITS_ORDER}
        self.line_stop_s_shift: dict[str, list[float]] = {u: [0.0] * self.cfg.n_shifts for u in UNITS_ORDER}
        self.line_stop_cnt_shift: dict[str, list[int]] = {u: [0] * self.cfg.n_shifts for u in UNITS_ORDER}
        self.line_stop_intervals: dict[str, list[tuple[float, float, int]]] = {u: [] for u in UNITS_ORDER}
        self.line_stop_sku_s: dict[int, float] = {}
        self.line_stop_sku_cnt: dict[int, int] = {}
        self.inbound_completed = 0
        self.hancon_supplied = 0
        self.cellcon_consumed_since_hancon = 0
        self.cellcon_empty_buf = {"P": 0, "S": 0}
        self.hancon_sorted_full = {"P": 0, "S": 0}
        self.hancon_baffa_recycled = 0
        self.hancon_rack_level = self.cfg.hancon_rack_capacity
        self.hancon_rack_min = self.cfg.hancon_rack_capacity

        self.max_batch_seen = {"ACR": 0, "CTU": 0, "AGV": 0, "AMM": 0}
        self.agv_same_process_violations = 0
        self.agv_under_table_stops = 0
        self.agv_sequence_violations = 0
        self.amm_sequence_violations = 0
        self.agv_cross_corridor_violations = 0
        self.amm_cross_corridor_violations = 0
        self.amm_lower_tray_used = 0
        self.first_stop_s: float | None = None
        self.first_stop_info: str = ""
        self.stockout_events_log: list[dict[str, Any]] = []
        self.inv_sku_cfg: list[list[Any]] = (
            [[round(sk.rop_parts, 2), int(sk.max_boxes), round(sk.on_hand, 2)] for sk in self.live_skus]
            if self.rec_h > 0.0
            else []
        )
        self.inv_orders: list[list[Any]] = []
        self.inv_dispatches: list[list[Any]] = []
        self.inv_deliveries: list[list[Any]] = []
        self.inv_deliveries_detail: list[list[int]] = []
        self.inv_prestages: list[list[Any]] = []
        self.inv_stockouts: list[list[Any]] = []
        self.pre_dispatches_in_breaks = 0
        self.first_deliv_t: list[float | None] = [None] * len(self.live_skus)
        self.day1_line_blocked_ticks: dict[str, int] = {u: 0 for u in UNITS_ORDER}
        self.day1_stops_total = 0
        self.day2to5_stops_total = 0
        self.skus_by_unit: dict[str, list[LiveSku]] = {u: [] for u in UNITS_ORDER}
        for sk in self.live_skus:
            self.skus_by_unit[sk.bom.unit].append(sk)

        est_ctu_cycle = 59.0 + 300.0 * self.ctu_s_per_m + 34.0
        if self.cfg.ctu_availability >= 0.9999:
            self.ctu_fail_prob = 0.0
            self.ctu_eff_mttr = 0.0
        elif self.cfg.ctu_availability <= 0.30:
            self.ctu_fail_prob = 8.0 / 11.0
            self.ctu_eff_mttr = 360.0
        else:
            raw_ratio = (1.0 - self.cfg.ctu_availability) / self.cfg.ctu_availability
            self.ctu_fail_prob = min(0.55, raw_ratio * est_ctu_cycle / self.cfg.ctu_mttr_s)
            self.ctu_eff_mttr = (raw_ratio * est_ctu_cycle) / self.ctu_fail_prob

    def _schedule_inbound_arrivals(self) -> None:
        # Schedule ACR Inbound putaway arrivals
        if self.cfg.inbound_boxes_per_shift > 0 and self.cfg.n_acr > 0:
            total_in = round(self.cfg.inbound_boxes_per_shift * self.cfg.n_shifts)
            per_shift_in = round(self.cfg.inbound_boxes_per_shift)
            idx_in = 0
            for sh in range(self.cfg.n_shifts):
                base_t = sh * self.shift_s
                count_sh = per_shift_in if sh < self.cfg.n_shifts - 1 else max(0, total_in - idx_in)
                for k in range(count_sh):
                    if self.cfg.inbound_pattern == "two_wave_peak":
                        u = self.rng.random()
                        if u < 0.35:
                            off = self.rng.uniform(1800.0, 7200.0)
                        elif u < 0.70:
                            off = self.rng.uniform(14400.0, 19800.0)
                        else:
                            off = self.rng.uniform(0.0, self.shift_s - 60.0)
                    else:
                        step_in = self.shift_s / max(1, count_sh)
                        off = (k + 0.5) * step_in
                    if self.n_b3 == 0:
                        blk = 0
                    else:
                        blk = 0 if (int((idx_in + 1) * self.b2_share + 1e-9) > int(idx_in * self.b2_share + 1e-9)) else 1
                    self._push(base_t + off, "INBOUND_ARRIVE", (blk, idx_in))
                    idx_in += 1

    def _push(self, t: float, kind: str, payload: Any = None) -> None:
        self.ev_seq += 1
        heapq.heappush(self.pq, (t, self.ev_seq, kind, payload))

    def _try_wake_cell(self, cid: int, now: float) -> None:
        c = self.net.cells[cid]
        while c.waiters:
            if self.net.enable_blocking and c.occupant is not None:
                return
            chosen_i: int | None = None
            if c.is_crossing:
                # Priority 1: return-draining vehicles clearing the workshop loop
                for wi, w in enumerate(c.waiters):
                    if w.is_return_priority and self.net.can_enter(w, cid, w.step_idx + 1):
                        chosen_i = wi
                        break
            if chosen_i is None:
                for wi, w in enumerate(c.waiters):
                    if self.net.can_enter(w, cid, w.step_idx + 1):
                        chosen_i = wi
                        break
            if chosen_i is None:
                return
            if chosen_i == 0:
                w = c.waiters.popleft()
            else:
                del_list = list(c.waiters)
                w = del_list.pop(chosen_i)
                c.waiters = deque(del_list)
            w.waiting_on_cid = None
            self._attempt_enter(w, w.step_idx + 1, now)
            if self.net.enable_blocking:
                return

    def _release_cell(self, cid: int, mover: ActiveMover, now: float) -> None:
        c = self.net.cells[cid]
        if self.net.enable_blocking and c.occupant is mover:
            c.occupant = None
        self._try_wake_cell(cid, now)
        for xcid in self.net.crossing_watchers.get(cid, ()):
            self._try_wake_cell(xcid, now)

    def _run_dwell_or_advance(self, mover: ActiveMover, now: float) -> None:
        step = mover.steps[mover.step_idx]
        dwells = step["dwells"]
        if mover.dwell_idx < len(dwells):
            dur, d_state, dfull, dempty, dnote, demit, dcause, doff_x = dwells[mover.dwell_idx]
            if dcause == "CONV_OUT_GATE":
                if self.net.enable_blocking and self.cfg.conv_out_capacity > 0 and self.conv_out_count >= self.cfg.conv_out_capacity:
                    self.conv_out_waiters.append((mover, now))
                    return
                self.conv_out_count += 1
                if self.conv_out_count > self.conv_out_peak:
                    self.conv_out_peak = self.conv_out_count
                dcause = ""
            elif dcause == "AGV_BAY_RELEASE":
                # Diagnostic Tier-2 Kaizen: AGV pulls into side passing bay during line dwell so trailing vehicles pass freely
                if self.net.enable_blocking and mover.curr_cell is not None:
                    self._release_cell(mover.curr_cell, mover, now)
                dcause = ""
            elif dcause.startswith("CONV_AT:"):
                arr_t = float(dcause[8:])
                if now < arr_t - 1e-6:
                    assert mover.curr_cell is not None
                    c_wait = self.net.cells[mover.curr_cell]
                    mover.tracker.add_interval(now, arr_t, "LoadUnload", self.horizon_s, self.rec_h, [(c_wait.x, c_wait.z)], 0, 0, "Wait Oricon @1")
                    self._push(arr_t, "MOVER_DWELL_NEXT", mover)
                    return
                dcause = ""
            mover.dwell_idx += 1
            assert mover.curr_cell is not None
            c = self.net.cells[mover.curr_cell]
            pt = (round(c.x + doff_x, 2), c.z)
            pts_d = [(c.x, c.z), pt] if (doff_x != 0.0 and d_state in ("LoadedTravel", "EmptyTravel")) else [pt]
            mover.tracker.add_interval(now, now + dur, d_state, self.horizon_s, self.rec_h, pts_d, dfull, dempty, dnote, blk_cause=dcause)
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
                blk_dur = now - mover.blocked_since
                mover.tracker.add_interval(
                    mover.blocked_since, now, "Blocked", self.horizon_s, self.rec_h,
                    [mover.blocked_pos], mover.blocked_full, mover.blocked_empty,
                    f"{mover.blocked_cause} wait", blk_cause=mover.blocked_cause,
                )
                target_cell.total_block_s += blk_dur
                if blk_dur > target_cell.max_block_s:
                    target_cell.max_block_s = blk_dur
                mover.blocked_since = None
                mover.waiting_on_cid = None
            if self.net.enable_blocking:
                target_cell.occupant = mover
            if target_cell.is_door_out or target_cell.is_door_ret:
                target_cell.passages += 1
                target_cell.passage_times.append(now)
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
                    now, now + t_s, step["state"], self.horizon_s, self.rec_h,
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
                mover.is_return_priority = step.get("ret_prio", False)
            if mover.waiting_on_cid != target_cid:
                mover.waiting_on_cid = target_cid
                target_cell.waiters.append(mover)

    def _start_mover(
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
            if self.net.enable_blocking:
                self.net.cells[first_cid].occupant = m
            m.curr_cell = first_cid
            m.step_idx = 0
            m.dwell_idx = 0
            self._run_dwell_or_advance(m, now)
        else:
            self._attempt_enter(m, 0, now)

    def _build_scaled_steps(
        self,
        seq: list[int],
        first_stop_idx: int,
        last_stop_idx: int,
        target_go_s: float,
        target_back_s: float,
        dwells_by_idx: dict[int, list[tuple[Any, ...]]],
        cargo_by_idx: list[tuple[str, int, int, str]],
        ret_prio_indices: set[int] | None = None,
        go_start_idx: int = 0,
        step_s_per_m: float | None = None,
    ) -> list[dict[str, Any]]:
        """Build cell-by-cell steps preserving fleet baseline speed inside lines/depots and matching go_s/back_s."""
        s_per_m = self.base_s_per_m if step_s_per_m is None else step_s_per_m
        n_seq = len(seq)
        dist_fn = self.net.dist
        is_line = self.net.cell_is_line
        base_ts = [0.0] * n_seq
        line_go = 0.0
        ext_go = 0.0
        line_bk = 0.0
        ext_bk = 0.0
        for k in range(1, n_seq):
            bt = dist_fn(seq[k - 1], seq[k]) * s_per_m
            base_ts[k] = bt
            if go_start_idx < k <= first_stop_idx:
                if is_line[seq[k]]:
                    line_go += bt
                else:
                    ext_go += bt
            elif k > last_stop_idx:
                if is_line[seq[k]]:
                    line_bk += bt
                else:
                    ext_bk += bt

        go_scale = min(1.85, max(0.55, (target_go_s - line_go) / ext_go)) if ext_go > 1e-6 else 1.0
        bk_scale = min(1.85, max(0.55, (target_back_s - line_bk) / ext_bk)) if ext_bk > 1e-6 else 1.0

        rprio = ret_prio_indices
        steps: list[dict[str, Any]] = []
        append_step = steps.append
        get_dwells = dwells_by_idx.get
        for k in range(n_seq):
            cid = seq[k]
            st_str, fc, ec, note_str = cargo_by_idx[k]
            if k == 0:
                ts = 0.0
            elif k <= go_start_idx:
                ts = base_ts[k]
            elif k <= first_stop_idx:
                ts = base_ts[k] if is_line[cid] else base_ts[k] * go_scale
            elif k <= last_stop_idx:
                ts = base_ts[k]
            else:
                ts = base_ts[k] if is_line[cid] else base_ts[k] * bk_scale
            append_step({
                "cid": cid,
                "travel_s": ts if ts > 0.0 else 0.0,
                "state": st_str,
                "full": fc,
                "empty": ec,
                "note": note_str,
                "dwells": get_dwells(k, ()),
                "ret_prio": (cid is not None and rprio is not None and k in rprio),
            })
        return steps

    def _find_free_vehicle(self, fleet_list: list[VehicleTracker], now: float, allowed_blk: int | None = None) -> int | None:
        best_i = None
        best_avail = float("inf")
        for i, v in enumerate(fleet_list):
            if allowed_blk is not None and self.acr_block_of_idx[i] != allowed_blk:
                continue
            if v.available_at <= now + 1e-9 and v.available_at < best_avail:
                best_avail = v.available_at
                best_i = i
        return best_i

    def _wake_conv_out_waiter(self, now: float) -> None:
        while self.conv_out_waiters and (self.cfg.conv_out_capacity <= 0 or self.conv_out_count < self.cfg.conv_out_capacity):
            wmover, wait_since = self.conv_out_waiters.popleft()
            blk_dur = max(0.0, now - wait_since)
            self.conv_out_full_events += 1
            self.conv_out_block_s += blk_dur
            if blk_dur > 1e-9 and wmover.curr_cell is not None:
                wc = self.net.cells[wmover.curr_cell]
                wdwell = wmover.steps[wmover.step_idx]["dwells"][wmover.dwell_idx]
                wmover.tracker.add_interval(
                    wait_since, now, "Blocked", self.horizon_s, self.rec_h,
                    [(wc.x, wc.z)], wdwell[2], wdwell[3], "Outbound conveyor full", blk_cause="CONV_OUT_FULL",
                )
            self._run_dwell_or_advance(wmover, now)

    def _acr_target_for_job(self, blk: int, job_type: str, sidx: int) -> tuple[int, int, int, int, str]:
        """Return (rack_idx, face, bay_z_idx, lane, needed_dir) for an ACR job."""
        if job_type == "OUTBOUND":
            _, rack_idx, face, bay_z_idx = self.sku_acr_slot[sidx]
        else:
            rack_idx, face, bay_z_idx = _acr_aux_slot(blk, sidx)
        lane = acr_lane_for_face(rack_idx, face)
        return rack_idx, face, bay_z_idx, lane, ("N" if face == 0 else "S")

    def _pick_acr_job_idx(self, blk: int, q: list[tuple[float, str, int, int | None]]) -> int | None:
        """WCS narrow-aisle EDF urgency picker: max 1 active ACR per rack lane (0..8), accounting for in-flight boxes."""
        q_cnt_by_sku: dict[int, int] = {}
        for _, jt, si, _ in q:
            if jt == "OUTBOUND":
                q_cnt_by_sku[si] = q_cnt_by_sku.get(si, 0) + 1
        seen_sku: set[int] = set()
        best_key: tuple[int, float] | None = None
        best_i: int | None = None
        for i, (rq, jt, sidx, _) in enumerate(q):
            _, _, _, lane, _needed_dir = self._acr_target_for_job(blk, jt, sidx)
            _, cnt = self.acr_aisle_lock[(blk, lane)]
            if cnt > 0:
                continue  # Narrow rack aisle currently occupied by a lifting ACR -> skip to free aisle
            if jt == "OUTBOUND":
                if sidx in seen_sku:
                    continue  # Always serve earliest queued order of this SKU first
                seen_sku.add(sidx)
                sk = self.live_skus[sidx]
                past_acr = max(0, sk.on_order - q_cnt_by_sku.get(sidx, 1))
                eff_parts = sk.on_hand + past_acr * sk.bom.qty_box
                urg = (eff_parts / sk.bom.usage) * self.cfg.takt_s - sk.go_s
                key = (0, urg)
            elif jt == "HANCON":
                key = (1, rq)
            else:
                key = (2, rq)
            if best_key is None or key < best_key:
                best_key = key
                best_i = i
        return best_i

    def _try_dispatch_acr(self, now: float) -> None:
        for blk in (0, 1):
            q = self.acr_queues[blk]
            while q:
                vid = self._find_free_vehicle(self.acrs, now, allowed_blk=blk)
                if vid is None:
                    break
                pick_i = self._pick_acr_job_idx(blk, q)
                if pick_i is None:
                    break
                req_t, job_type, sidx, in_cidx = q.pop(pick_i)
                v = self.acrs[vid]
                v.trips += 1
                v.boxes += 1
                self.veh_trip_start[v.vid] = now
                self.max_batch_seen["ACR"] = max(self.max_batch_seen["ACR"], 1)

                rack_idx, face, bay_z_idx, lane, needed_dir = self._acr_target_for_job(blk, job_type, sidx)
                lk = self.acr_aisle_lock[(blk, lane)]
                lk[0] = needed_dir
                lk[1] += 1

                is_inb = job_type == "INBOUND"
                do_charge = (v.trips % 3 == 0)
                seq, meta = self.net.build_acr_route_cells(
                    blk, rack_idx, face, bay_z_idx, is_inb, self.acr_home_slots[vid], charge_trip=do_charge,
                )
                bay_idx = meta["bay_idx"]
                port_idx = meta["port_idx"]
                charge_idx = meta["charge_idx"]
                aisle_exit_idx = meta["aisle_exit_idx"]
                turn1_idx = meta["turn1_idx"]
                turn2_idx = meta["turn2_idx"]
                needs_turn = bool(meta["needs_turnaround"])

                n_seq = len(seq)
                travel_ts = [0.0] * n_seq
                total_travel_s = 0.0
                for k in range(1, n_seq):
                    dt = self.net.dist(seq[k - 1], seq[k]) * self.acr_s_per_m
                    travel_ts[k] = dt
                    total_travel_s += dt

                port_dwell = min(ACR_PORT_DWELL_S, self.cfg.acr_cycle_s * 0.25)
                charge_dwell = ACR_OPP_CHARGE_S if charge_idx is not None else 0.0
                turn_total_s = (2.0 * ACR_TURN_180_S) if needs_turn else 0.0
                rem_cycle = max(45.0, self.cfg.acr_cycle_s - total_travel_s - port_dwell - charge_dwell - turn_total_s)
                # Realistic narrow-aisle shelf lift/put (<= 125 s) so ACR frees the narrow aisle promptly,
                # while remaining Excel 340 s cycle turnaround runs off-track at Home bay (exact 340 s utilization)
                shelf_dwell = min(125.0, rem_cycle)
                home_sync_dwell = max(0.0, rem_cycle - shelf_dwell)
                b_lbl = "B3" if blk == 1 else "B2"

                if is_inb:
                    tag = f"IN#{sidx}"
                    dwells_map: dict[int, list[tuple[Any, ...]]] = {
                        port_idx: [(port_dwell, "LoadUnload", 1, 0, f"{tag} pick @Enter", None, "", 0.0)],
                        bay_idx: [(shelf_dwell, "LoadUnload", 1, 0, f"{tag} put R{rack_idx + 1}", None, "", 0.0)],
                    }
                    if needs_turn and turn1_idx is not None:
                        dwells_map[turn1_idx] = [(ACR_TURN_180_S, "LoadedTravel", 1, 0, "Turn 180° N→S", None, "", 0.0)]
                    if needs_turn and turn2_idx is not None:
                        dwells_map[turn2_idx] = [(ACR_TURN_180_S, "EmptyTravel", 0, 0, "Turn 180° S→N", None, "", 0.0)]
                    if charge_idx is not None:
                        dwells_map[charge_idx] = [(charge_dwell, "Charging", 0, 0, f"Charge {charge_dwell:.0f}s @ACR {b_lbl}", None, "", 0.0)]
                    if home_sync_dwell > 0.5:
                        dwells_map[n_seq - 1] = [(home_sync_dwell, "LoadUnload", 0, 0, "WCS turnaround", None, "", 0.0)]
                    steps: list[dict[str, Any]] = []
                    for k in range(n_seq):
                        if k <= port_idx:
                            st_s, fc, ec, nt = "EmptyTravel", 0, 0, f"{tag}→Enter"
                        elif k <= bay_idx:
                            st_s, fc, ec, nt = "LoadedTravel", 1, 0, f"{tag}→R{rack_idx + 1}"
                        else:
                            st_s, fc, ec, nt = "EmptyTravel", 0, 0, f"{tag}→Home"
                        ev_arr = None
                        if k == port_idx and in_cidx is not None:
                            ev_arr = ("INBOUND_PICKED", in_cidx)
                        elif aisle_exit_idx is not None and k == aisle_exit_idx:
                            ev_arr = ("ACR_AISLE_EXIT", (blk, lane))
                        steps.append({
                            "cid": seq[k],
                            "travel_s": travel_ts[k],
                            "state": st_s,
                            "full": fc,
                            "empty": ec,
                            "note": nt,
                            "dwells": dwells_map.get(k, ()),
                            "ret_prio": False,
                            "on_arrive": ev_arr,
                        })
                    self._start_mover(v, steps, now, ("INBOUND_DONE", vid))
                else:
                    if self.rec_h > 0.0 and job_type == "OUTBOUND" and now <= self.rec_h:
                        self.inv_dispatches.append([round(now, 1), sidx, self.veh_offset["ACR"] + vid, 0])
                    tag = f"HANC#{sidx}" if job_type == "HANCON" else self.live_skus[sidx].bom.part_no
                    dwells_map = {
                        bay_idx: [(shelf_dwell, "LoadUnload", 1, 0, f"{tag} lift R{rack_idx + 1}", None, "", 0.0)],
                        port_idx: [(port_dwell, "LoadUnload", 1, 0, f"{tag} drop @Exit", ("ACR_CONV_DROP", (blk, req_t, job_type, sidx)), "CONV_OUT_GATE", 0.0)],
                    }
                    if needs_turn and turn1_idx is not None:
                        dwells_map[turn1_idx] = [(ACR_TURN_180_S, "EmptyTravel", 0, 0, "Turn 180° N→S", None, "", 0.0)]
                    if needs_turn and turn2_idx is not None:
                        dwells_map[turn2_idx] = [(ACR_TURN_180_S, "LoadedTravel", 1, 0, "Turn 180° S→N", None, "", 0.0)]
                    if charge_idx is not None:
                        dwells_map[charge_idx] = [(charge_dwell, "Charging", 0, 0, f"Charge {charge_dwell:.0f}s @ACR {b_lbl}", None, "", 0.0)]
                    if home_sync_dwell > 0.5:
                        dwells_map[n_seq - 1] = [(home_sync_dwell, "LoadUnload", 0, 0, "WCS turnaround", None, "", 0.0)]
                    steps = []
                    for k in range(n_seq):
                        if k <= bay_idx:
                            st_s, fc, ec, nt = "EmptyTravel", 0, 0, f"{tag}→R{rack_idx + 1}"
                        elif k <= port_idx:
                            st_s, fc, ec, nt = "LoadedTravel", 1, 0, f"{tag}→Exit"
                        else:
                            st_s, fc, ec, nt = "EmptyTravel", 0, 0, f"{tag}→Home"
                        ev_arr = ("ACR_AISLE_EXIT", (blk, lane)) if (aisle_exit_idx is not None and k == aisle_exit_idx) else None
                        steps.append({
                            "cid": seq[k],
                            "travel_s": travel_ts[k],
                            "state": st_s,
                            "full": fc,
                            "empty": ec,
                            "note": nt,
                            "dwells": dwells_map.get(k, ()),
                            "ret_prio": False,
                            "on_arrive": ev_arr,
                        })
                    self._start_mover(v, steps, now, ("ACR_RETURNED", vid))

    def _try_dispatch_ctu(self, now: float) -> None:
        while self.ctu_ready:
            picked = self.ctu_depot.pick_head_vehicle(now)
            if picked is None:
                break
            vid, depot_lane = picked

            def _urgency(item: tuple[float, float, str, int, int | None, float]) -> float:
                _, _rq, _jt, si, _ci, _rt = item
                sk = self.live_skus[si]
                eff_parts = sk.on_hand + sk.in_transit_deliv * sk.bom.qty_box
                return (eff_parts / sk.bom.usage) * self.cfg.takt_s - sk.go_s

            best_pos = min(range(len(self.ctu_ready)), key=lambda i: _urgency(self.ctu_ready[i]))
            _, req_t, job_type, sidx, out_cidx, conv_ready_t = self.ctu_ready.pop(best_pos)
            self.ctu_depot.mark_departing(vid)
            v = self.ctus[vid]
            v.trips += 1
            v.boxes += 1
            self.veh_trip_start[v.vid] = now
            self.max_batch_seen["CTU"] = max(self.max_batch_seen["CTU"], 1)

            sk = self.live_skus[sidx]
            sk.in_transit_deliv += 1
            ctu_gv = self.veh_offset["CTU"] + vid
            if self.rec_h > 0.0 and now <= self.rec_h:
                self.inv_dispatches.append([round(now, 1), sidx, ctu_gv, 1])
            u, sn = sk.bom.unit, sk.bom.std_num
            seq, stop_pos = self.net.build_route_cells("CTU", [(sk.bom.corridor, [(u, sn)])], depot_lane=depot_lane)
            chg_idx = seq.index(self.net.by_name["CTU_CHARGE_C"])
            pt1_idx = seq.index(self.net.by_name["PT1_PICKUP"])
            st_idx = stop_pos[(0, u, sn)]
            pt32_idx = seq.index(self.net.by_name["PT32_EMPTY"])
            xing_amm_idx = seq.index(self.net.by_name["XING_AMM"])

            down_s = 0.0
            down_on_line = False
            if self.ctu_fail_prob > 0.0 and self.rng.random() < self.ctu_fail_prob:
                v.breakdowns += 1
                down_s = self.rng.uniform(0.65, 1.35) * self.ctu_eff_mttr
                # Realistic spatial split: 45% occur on-track inside line aisle (blocking trailing vehicles),
                # 55% occur at warehouse staging / RFID / battery reset off-track before entering the main loop.
                down_on_line = self.rng.random() < 0.45

            ctu_meta: dict[str, Any] = {
                "batch_nb": 1,
                "stop_rank": 1,
                "depart_pt1_t": conv_ready_t + self.cfg.ctu_pick_s,
                "travel_s": sk.go_s,
                "op_s": self.cfg.ctu_swap_s,
            }
            dwells_map: dict[int, list[tuple[Any, ...]]] = {
                pt1_idx: [(self.cfg.ctu_pick_s, "LoadUnload", 1, 0, f"{sk.bom.part_no} pick", ("CONV_PICKED", (out_cidx, ctu_meta)), f"CONV_AT:{conv_ready_t:.3f}", 0.0)],
                st_idx: [],
                pt32_idx: [(self.cfg.ctu_empty_drop_s, "LoadUnload", 0, 1, "Drop empty Oricon @ 32", ("PT32_EMPTY_DROP", sidx), "", 0.0)],
            }
            if self.cfg.ctu_charge_s > 0.0:
                dwells_map[chg_idx] = [(self.cfg.ctu_charge_s, "Charging", 0, 0, f"Charge {self.cfg.ctu_charge_s:.0f}s @C", None, "", 0.0)]
            if down_s > 0.0 and not down_on_line:
                # Off-track warehouse/staging minor fault recovery right at the CTU's current front depot bay
                dwells_map[0] = [(down_s, "Blocked", 0, 0, f"CTU staging reset {down_s:.0f}s", None, "CTU_MINOR_STOP", 0.0)]
            if down_s > 0.0 and down_on_line:
                dwells_map[st_idx].append((down_s, "Blocked", 1, 0, f"CTU minor stop {down_s:.0f}s", None, "CTU_MINOR_STOP", 0.0))
            dwells_map[st_idx].append((self.cfg.ctu_swap_s, "LoadUnload", 1, 1, f"Swap 1-1 @ {u} {sk.bom.std}", ("SKU_DELIVER", (req_t, sidx, "CTU", ctu_gv, ctu_meta)), "", 0.0))

            cargo_list = []
            for k in range(len(seq)):
                if k < pt1_idx:
                    cargo_list.append(("EmptyTravel", 0, 0, "Bãi→C→1"))
                elif k <= st_idx:
                    cargo_list.append(("LoadedTravel", 1, 0, f"→{u} {sk.bom.std}"))
                elif k <= pt32_idx:
                    cargo_list.append(("EmptyTravel", 0, 1, f"Ret {u}→32"))
                else:
                    cargo_list.append(("EmptyTravel", 0, 0, "→Bãi chờ CTU"))
            # Full Depot->C->Pt1->STD matches go_s (no double-count of warehouse loop);
            # STD->Pt32->DepotEntry subtracts ~42 s in-depot maneuvering/shift travel so total round-trip matches back_s.
            target_bk_s = max(60.0, sk.back_s - 42.0)
            steps = self._build_scaled_steps(
                seq, st_idx, st_idx, sk.go_s, target_bk_s,
                dwells_map, cargo_list, ret_prio_indices={xing_amm_idx}, go_start_idx=0,
                step_s_per_m=self.ctu_s_per_m,
            )
            ctu_meta["travel_s"] = sum(steps[k]["travel_s"] for k in range(pt1_idx + 1, st_idx + 1))
            self._start_mover(
                v, steps, now, ("CTU_DEPOT_ENTER", vid),
                already_at_first_cell=True, keep_last_cell=True,
            )

    def _agv_urgency(self, sidx: int) -> float:
        sk = self.live_skus[sidx]
        eff_parts = sk.on_hand + sk.in_transit_deliv * sk.bom.qty_box
        return (eff_parts / sk.bom.usage) * self.cfg.takt_s - sk.go_s

    def _schedule_agv_dispatch(self, now: float) -> None:
        """Coalesce simultaneous same-timestamp line cycles before taking an instantaneous AGV snapshot."""
        if abs(self._agv_disp_sched_t - now) > 1e-9:
            self._agv_disp_sched_t = now
            self._push(now, "AGV_DISPATCH_NOW", None)

    def _pull_agv_lookahead(self, corr: str, now: float) -> None:
        """Pull same-corridor AGV SKUs whose required departure is within [now, now + lookahead_takts * Takt]."""
        q = self.agv_pending[corr]
        if self.cfg.agv_different_process_only:
            used_procs = {(self.live_skus[si].bom.unit, self.live_skus[si].bom.process_k) for _, si in q}
            eligible_cnt = len(used_procs)
        else:
            used_procs = set()
            eligible_cnt = len(q)
        if eligible_cnt >= self.cfg.agv_max_batch:
            return
        win_takts = self.cfg.agv_lookahead_takts
        cands: list[tuple[float, int, LiveSku]] = []
        for sk2 in self.live_skus:
            if sk2.bom.mode != "AGV" or sk2.bom.corridor != corr:
                continue
            if sk2.bom.unit not in self.active_unit_set or self.line_stopped[sk2.bom.unit]:
                continue
            if sk2.on_order > 0:
                continue
            gap_takts = (sk2.on_hand - sk2.rop_parts) / max(1e-9, sk2.bom.usage)
            if gap_takts <= win_takts + 1e-9 and (sk2.on_hand + sk2.bom.qty_box <= sk2.max_boxes * sk2.bom.qty_box + 2.0 * sk2.bom.usage + 1e-9):
                cands.append((gap_takts, sk2.bom.idx, sk2))
        if not cands:
            return
        cands.sort(key=lambda x: (x[0], x[1]))
        added = False
        for _, _, sk2 in cands:
            if eligible_cnt >= self.cfg.agv_max_batch:
                break
            pk2 = (sk2.bom.unit, sk2.bom.process_k)
            if self.cfg.agv_different_process_only and pk2 in used_procs:
                continue
            self._fire_sku_order(sk2, now)
            used_procs.add(pk2)
            eligible_cnt += 1
            added = True
        if added and len(q) > 1:
            q.sort(key=lambda item: (self._agv_urgency(item[1]), item[0]))

    def _assign_agv_pending(self, now: float) -> None:
        for corr in ("UPPER", "LOWER"):
            if len(self.agv_pending[corr]) > 1:
                self.agv_pending[corr].sort(key=lambda item: (self._agv_urgency(item[1]), item[0]))
        if not self.cfg.agv_instant_batch:
            # Legacy 300 s waiting window: allow newly arriving same-branch requests to join already-staging AGVs
            for st in self.agv_staging:
                corr = st["corr"]
                q = self.agv_pending[corr]
                used_procs: set[tuple[str, str]] = st["used_procs"]
                i = 0
                while i < len(q) and len(st["items"]) < self.cfg.agv_max_batch:
                    req_t, sidx = q[i]
                    proc_key = (self.live_skus[sidx].bom.unit, self.live_skus[sidx].bom.process_k)
                    if self.cfg.agv_different_process_only and proc_key in used_procs:
                        i += 1
                        continue
                    cand_start = max(now, st["loader_free"])
                    cand_done = cand_start + self.cfg.agv_load_per_box_s
                    if self.cfg.agv_strict_window and cand_done > st["start_t"] + self.cfg.agv_batch_window_s + 1e-9:
                        break
                    q.pop(i)
                    self.live_skus[sidx].in_transit_deliv += 1
                    v = self.agvs[st["vid"]]
                    bay_xy = st["bay_xy"]
                    if cand_start > st["loader_free"] + 1e-9:
                        v.add_interval(st["loader_free"], cand_start, "Blocked", self.horizon_s, self.rec_h, [bay_xy], len(st["items"]), 0, "Wait batch window", blk_cause="AGV_BATCH_WAIT")
                    v.add_interval(cand_start, cand_done, "LoadUnload", self.horizon_s, self.rec_h, [bay_xy], len(st["items"]) + 1, 0, f"Pick+Scan {self.live_skus[sidx].bom.part_no}")
                    if self.rec_h > 0.0 and cand_start <= self.rec_h:
                        self.inv_dispatches.append([round(cand_start, 1), sidx, self.veh_offset["AGV"] + st["vid"], 1])
                    st["items"].append((req_t, sidx))
                    used_procs.add(proc_key)
                    st["loader_free"] = cand_done
                    if len(st["items"]) == self.cfg.agv_max_batch:
                        st["depart_t"] = cand_done
                        self._push(cand_done, "AGV_DEPART", st["id"])
                    elif cand_done > st["depart_t"]:
                        st["depart_t"] = cand_done
                        self._push(cand_done, "AGV_DEPART", st["id"])

        while True:
            picked = self.agv_depot.pick_head_vehicle(now)
            if picked is None:
                break
            candidates = []
            for corr in ("UPPER", "LOWER"):
                if self.agv_pending[corr]:
                    candidates.append((self._agv_urgency(self.agv_pending[corr][0][1]), self.agv_pending[corr][0][0], corr))
            if not candidates:
                break
            candidates.sort()
            _, _, corr = candidates[0]
            if self.cfg.agv_instant_batch and self.cfg.agv_lookahead_takts > 0.0 and self.cfg.agv_max_batch > 1:
                self._pull_agv_lookahead(corr, now)
            vid, depot_lane = picked
            _, bay_xy = self.agv_depot.mark_staging(vid)
            v = self.agvs[vid]
            self.veh_trip_start[v.vid] = now
            req_t, sidx = self.agv_pending[corr].pop(0)
            self.live_skus[sidx].in_transit_deliv += 1
            proc_key = (self.live_skus[sidx].bom.unit, self.live_skus[sidx].bom.process_k)
            load_end = now + self.cfg.agv_load_per_box_s
            v.add_interval(now, load_end, "LoadUnload", self.horizon_s, self.rec_h, [bay_xy], 1, 0, f"Pick+Scan {self.live_skus[sidx].bom.part_no}")
            if self.rec_h > 0.0 and now <= self.rec_h:
                self.inv_dispatches.append([round(now, 1), sidx, self.veh_offset["AGV"] + vid, 1])
            st_id = self.ev_seq + 1
            if self.cfg.agv_instant_batch:
                depart_t = load_end
            else:
                depart_t = load_end if self.cfg.agv_max_batch == 1 else (now + self.cfg.agv_batch_window_s)
            st_rec = {
                "id": st_id,
                "vid": vid,
                "depot_lane": depot_lane,
                "bay_xy": bay_xy,
                "corr": corr,
                "start_t": now,
                "loader_free": load_end,
                "depart_t": max(depart_t, load_end),
                "items": [(req_t, sidx)],
                "used_procs": {proc_key},
            }
            self.agv_staging.append(st_rec)
            q = self.agv_pending[corr]
            i = 0
            while i < len(q) and len(st_rec["items"]) < self.cfg.agv_max_batch:
                rq2, s2 = q[i]
                pk2 = (self.live_skus[s2].bom.unit, self.live_skus[s2].bom.process_k)
                if self.cfg.agv_different_process_only and pk2 in st_rec["used_procs"]:
                    i += 1
                    continue
                c_start = st_rec["loader_free"]
                c_done = c_start + self.cfg.agv_load_per_box_s
                if (not self.cfg.agv_instant_batch) and self.cfg.agv_strict_window and c_done > st_rec["start_t"] + self.cfg.agv_batch_window_s + 1e-9:
                    break
                q.pop(i)
                self.live_skus[s2].in_transit_deliv += 1
                v.add_interval(c_start, c_done, "LoadUnload", self.horizon_s, self.rec_h, [bay_xy], len(st_rec["items"]) + 1, 0, f"Pick+Scan {self.live_skus[s2].bom.part_no}")
                if self.rec_h > 0.0 and c_start <= self.rec_h:
                    self.inv_dispatches.append([round(c_start, 1), s2, self.veh_offset["AGV"] + vid, 1])
                st_rec["items"].append((rq2, s2))
                st_rec["used_procs"].add(pk2)
                st_rec["loader_free"] = c_done
            if self.cfg.agv_instant_batch:
                # Instantaneous snapshot dispatch: zero post-load batch wait (AGV_BATCH_WAIT == 0)
                st_rec["depart_t"] = st_rec["loader_free"]
            elif len(st_rec["items"]) == self.cfg.agv_max_batch or st_rec["loader_free"] > st_rec["depart_t"]:
                st_rec["depart_t"] = st_rec["loader_free"]
            self._push(st_rec["depart_t"], "AGV_DEPART", st_id)

    def _execute_agv_trip(self, now: float, st_id: int) -> None:
        match_idx = next((i for i, s in enumerate(self.agv_staging) if s["id"] == st_id), None)
        if match_idx is None:
            return
        st = self.agv_staging[match_idx]
        if now + 1e-9 < st["depart_t"]:
            return
        self.agv_staging.pop(match_idx)

        vid = st["vid"]
        depot_lane = st["depot_lane"]
        bay_xy = st["bay_xy"]
        self.agv_depot.mark_departing(vid)
        v = self.agvs[vid]
        if now > st["loader_free"] + 1e-9:
            v.add_interval(st["loader_free"], now, "Blocked", self.horizon_s, self.rec_h, [bay_xy], len(st["items"]), 0, "Wait batch cutoff", blk_cause="AGV_BATCH_WAIT")
        items = sorted(st["items"], key=lambda x: station_route_order(self.live_skus[x[1]].bom.unit, self.live_skus[x[1]].bom.std_num))
        nb = len(items)
        v.trips += 1
        v.boxes += nb
        self.max_batch_seen["AGV"] = max(self.max_batch_seen["AGV"], nb)
        if self.cfg.agv_different_process_only:
            pkeys = [(self.live_skus[si].bom.unit, self.live_skus[si].bom.process_k) for _, si in items]
            if len(pkeys) != len(set(pkeys)):
                self.agv_same_process_violations += 1
        if len({self.live_skus[si].bom.corridor for _, si in items}) > 1:
            self.agv_cross_corridor_violations += 1

        first_sk = self.live_skus[items[0][1]]
        last_sk = self.live_skus[items[-1][1]]
        corr = first_sk.bom.corridor
        stop_pairs = [(self.live_skus[si].bom.unit, self.live_skus[si].bom.std_num) for _, si in items]
        seq, stop_pos = self.net.build_route_cells("AGV", [(corr, stop_pairs)], depot_lane=depot_lane)
        stop_indices = [stop_pos[(0, self.live_skus[si].bom.unit, self.live_skus[si].bom.std_num)] for _, si in items]
        first_st_idx = stop_indices[0]
        last_st_idx = stop_indices[-1]
        # AGV return passes XING_33 heading North to yellow A (return priority!)
        xing_33_cid = self.net.by_name["XING_33"]
        xing_ret_idx = next(k for k in range(last_st_idx, len(seq)) if seq[k] == xing_33_cid)

        # Build stop dwells (AGV holds the 2 m cell for full 43+14+43 = 100 s/box; passes Point 32 without stop!)
        dwells_map: dict[int, list[tuple[Any, ...]]] = {}
        full_cnt = nb
        empty_cnt = 0
        cargo_after_step: dict[int, tuple[int, int]] = {}
        agv_gv = self.veh_offset["AGV"] + vid
        agv_line_op_s = 2.0 * self.cfg.agv_xyz_dwell_s + (
            self.cfg.agv_under_table_travel_s if self.cfg.agv_separate_under_table else 0.0
        )
        agv_prep_s = nb * self.cfg.agv_load_per_box_s
        agv_metas: list[tuple[int, dict[str, Any]]] = []
        for stop_rank, ((req_t, sidx), s_pos) in enumerate(zip(items, stop_indices), start=1):
            sk = self.live_skus[sidx]
            dlist = dwells_map.setdefault(s_pos, [])
            bay_cause = "AGV_BAY_RELEASE" if (self.cfg.agv_bypass_line_lock and sk.bom.unit in ("DLP", "CONVEYING ASSY")) else ""
            agv_meta: dict[str, Any] = {
                "batch_nb": nb,
                "stop_rank": stop_rank,
                "prep_s": agv_prep_s,
                "travel_s": 0.0,
                "op_s": (stop_rank - 1) * agv_line_op_s + self.cfg.agv_xyz_dwell_s,
            }
            agv_metas.append((s_pos, agv_meta))
            dlist.append((self.cfg.agv_xyz_dwell_s, "LoadUnload", full_cnt, empty_cnt, f"Supply @ {sk.bom.unit} {sk.bom.std}", ("SKU_DELIVER", (req_t, sidx, "AGV", agv_gv, agv_meta)), bay_cause, 0.0))
            full_cnt -= 1
            if self.cfg.agv_separate_under_table:
                dlist.append((self.cfg.agv_under_table_travel_s, "LoadedTravel" if full_cnt > 0 else "EmptyTravel", full_cnt, empty_cnt, "→Under Table", None, "", 0.18))
                dlist.append((self.cfg.agv_xyz_dwell_s, "LoadUnload", full_cnt, empty_cnt + 1, "Collect empty (Under Table)", None, "", 0.18))
                self.agv_under_table_stops += 1
            else:
                dlist.append((self.cfg.agv_xyz_dwell_s, "LoadUnload", full_cnt, empty_cnt + 1, "Collect empty (same stop)", None, "", 0.0))
            empty_cnt += 1
            cargo_after_step[s_pos] = (full_cnt, empty_cnt)

        if self.cfg.agv_wh_empty_unload_s > 0.0:
            dwells_map.setdefault(len(seq) - 1, []).append((nb * self.cfg.agv_wh_empty_unload_s, "LoadUnload", 0, empty_cnt, f"Unload {nb} empty", None, "", 0.0))
        if self.cfg.agv_charge_s > 0.0:
            dwells_map.setdefault(len(seq) - 1, []).append((self.cfg.agv_charge_s, "Charging", 0, 0, f"Charge {self.cfg.agv_charge_s:.0f}s @A (AGV)", None, "", 0.0))

        cargo_list: list[tuple[str, int, int, str]] = []
        cur_f, cur_e = nb, 0
        for k in range(len(seq)):
            if k <= first_st_idx:
                cargo_list.append(("LoadedTravel", cur_f, cur_e, f"AGV({nb}b)→{first_sk.bom.unit} {first_sk.bom.std}"))
            elif k <= last_st_idx:
                cargo_list.append(("LoadedTravel" if cur_f > 0 else "EmptyTravel", cur_f, cur_e, f"AGV→next ({cur_f}f/{cur_e}e)"))
            else:
                cargo_list.append(("EmptyTravel", 0, cur_e, "→AGV Charge A"))
            if k in cargo_after_step:
                cur_f, cur_e = cargo_after_step[k]

        # Subtract ~40 s AGV in-depot maneuvering + domino shift travel so total round-trip matches Excel back_s.
        agv_target_bk_s = max(60.0, last_sk.back_s - 40.0)
        steps = self._build_scaled_steps(
            seq, first_st_idx, last_st_idx, first_sk.go_s, agv_target_bk_s,
            dwells_map, cargo_list, ret_prio_indices={xing_ret_idx},
        )
        cum_tr = [0.0] * len(steps)
        for k in range(1, len(steps)):
            cum_tr[k] = cum_tr[k - 1] + steps[k]["travel_s"]
        for s_pos, agv_meta in agv_metas:
            agv_meta["travel_s"] = cum_tr[s_pos]
        self._start_mover(
            v, steps, now, ("AGV_DEPOT_ENTER", vid),
            already_at_first_cell=True, keep_last_cell=True,
        )

    def _try_dispatch_amm(self, now: float) -> None:
        while self.amm_pending:
            picked = self.amm_depot.pick_head_vehicle(now)
            if picked is None:
                break
            self.amm_pending.sort(key=lambda x: x[0])
            by_corr: dict[str, list[tuple[float, float, int]]] = {"UPPER": [], "LOWER": []}
            for item in self.amm_pending:
                by_corr[self.live_skus[item[2]].bom.corridor].append(item)
            earliest_dl = self.amm_pending[0][0]
            lead_corr: str | None = None
            if now >= earliest_dl - 1e-6:
                lead_corr = self.live_skus[self.amm_pending[0][2]].bom.corridor
            else:
                full_corrs = [c for c in ("UPPER", "LOWER") if len(by_corr[c]) >= self.cfg.amm_max_batch]
                if full_corrs:
                    lead_corr = min(full_corrs, key=lambda c: by_corr[c][0][0])
            if lead_corr is None:
                break
            vid, depot_lane = picked
            self.amm_depot.mark_departing(vid)

            # Same-branch batching ONLY: never merge UPPER (FUSER+CONVEYING) and LOWER (DLP+IMAGE)
            same_c = by_corr[lead_corr]
            chosen = list(same_c[: self.cfg.amm_max_batch])
            chosen_ids = {id(x) for x in chosen}
            self.amm_pending[:] = [x for x in self.amm_pending if id(x) not in chosen_ids]

            # Proactive T0-sorted fill (up to amm_max_batch = 6) for same-corridor Cellcon SKUs whose 2nd slot is empty
            if self.cfg.amm_proactive_batch and len(chosen) < self.cfg.amm_max_batch:
                other_urgent = self.cfg.n_amm == 1 and any(
                    self.live_skus[x[2]].bom.corridor != lead_corr and x[0] <= now + 600.0
                    for x in self.amm_pending
                )
                if not other_urgent:
                    need_fill = self.cfg.amm_max_batch - len(chosen)
                    pro_cands: list[tuple[float, int, LiveSku]] = []
                    for sk_p in self.live_skus:
                        if sk_p.bom.mode != "AMM" or sk_p.bom.corridor != lead_corr:
                            continue
                        if sk_p.bom.unit not in self.active_unit_set or self.line_stopped[sk_p.bom.unit]:
                            continue
                        if sk_p.on_order > 0 or sk_p.in_transit_deliv > 0:
                            continue
                        if sk_p.on_hand <= sk_p.bom.qty_box + 1e-9:
                            t_dep_p = (sk_p.on_hand / max(1e-9, sk_p.bom.usage)) * self.cfg.takt_s - sk_p.go_s
                            pro_cands.append((t_dep_p, sk_p.bom.idx, sk_p))
                    pro_cands.sort(key=lambda x: (x[0], x[1]))
                    for t_dep_p, _, sk_p in pro_cands[:need_fill]:
                        self._fire_sku_order_proactive_amm(sk_p, now)
                        chosen.append((now + max(0.0, t_dep_p), now, sk_p.bom.idx))

            items = sorted(
                chosen,
                key=lambda x: station_route_order(self.live_skus[x[2]].bom.unit, self.live_skus[x[2]].bom.std_num),
            )
            nb = len(items)
            v = self.amms[vid]
            v.trips += 1
            v.boxes += nb
            self.veh_trip_start[v.vid] = now
            self.max_batch_seen["AMM"] = max(self.max_batch_seen["AMM"], nb)
            if nb > self.cfg.amm_max_batch:
                self.amm_sequence_violations += 1
            if len({self.live_skus[it[2]].bom.corridor for it in items}) > 1:
                self.amm_cross_corridor_violations += 1

            self.hancon_rack_level = max(0, self.hancon_rack_level - 1)
            self.hancon_rack_min = min(self.hancon_rack_min, self.hancon_rack_level)

            corr_groups: list[tuple[str, list[tuple[float, float, int]]]] = []
            for it in items:
                c_it = self.live_skus[it[2]].bom.corridor
                if not corr_groups or corr_groups[-1][0] != c_it:
                    corr_groups.append((c_it, [it]))
                else:
                    corr_groups[-1][1].append(it)

            corridors_stops = [
                (c_name, [(self.live_skus[it[2]].bom.unit, self.live_skus[it[2]].bom.std_num) for it in g_its])
                for c_name, g_its in corr_groups
            ]
            seq, stop_pos = self.net.build_route_cells("AMM", corridors_stops, depot_lane=depot_lane)
            stop_indices: list[int] = []
            for g_idx, (_, g_its) in enumerate(corr_groups):
                for it in g_its:
                    sk_i = self.live_skus[it[2]]
                    stop_indices.append(stop_pos[(g_idx, sk_i.bom.unit, sk_i.bom.std_num)])

            first_sk = self.live_skus[items[0][2]]
            last_sk = self.live_skus[items[-1][2]]
            first_st_idx = stop_indices[0]
            last_st_idx = stop_indices[-1]
            amm_chg_idx = seq.index(self.net.by_name["AMM_CHARGE_A"])
            hanc_idx = seq.index(self.net.by_name["HANC_LOAD"])
            cellcon_pick_idx = seq.index(self.net.by_name["CELLCON_PICK"])
            sorter_drop_idx = seq.index(self.net.by_name["AMM_SORTER_DROP"])

            wh_total_load = self.cfg.amm_wh_flat_swap_s + nb * self.cfg.amm_wh_load_per_box_s
            wh_hanc_swap = self.cfg.amm_wh_flat_swap_s if self.cfg.amm_wh_flat_swap_s > 0.0 else min(15.0, wh_total_load * 0.35)
            wh_cell_pick = max(0.0, wh_total_load - wh_hanc_swap)
            wh_drop = self.cfg.amm_wh_flat_swap_s + nb * self.cfg.amm_wh_drop_per_box_s
            dwells_map: dict[int, list[tuple[Any, ...]]] = {}
            if self.cfg.amm_charge_s > 0.0:
                dwells_map[amm_chg_idx] = [(self.cfg.amm_charge_s, "Charging", 0, 0, f"Charge {self.cfg.amm_charge_s:.0f}s @A (AMM)", None, "", 0.0)]
            if wh_hanc_swap > 0.0:
                dwells_map[hanc_idx] = [(wh_hanc_swap, "LoadUnload", 0, 1, "Pull empty HAN-CON @ HAN_C棚", None, "", 0.0)]
            if wh_cell_pick > 0.0:
                dwells_map[cellcon_pick_idx] = [(wh_cell_pick, "LoadUnload", nb, 0, f"Pick {nb} Cellcon @ 4 CELL-CON", None, "", 0.0)]

            full_cnt = nb
            empty_cnt = 0
            lid_opened = False
            prev_loc: tuple[str, str] | None = None
            mats_returned: list[str] = []
            cargo_after_step: dict[int, tuple[int, int]] = {}
            amm_gv = self.veh_offset["AMM"] + vid
            amm_prep_s = wh_hanc_swap + wh_cell_pick
            cum_op_s = 0.0
            amm_metas: list[tuple[int, dict[str, Any]]] = []
            if self.rec_h > 0.0 and now <= self.rec_h:
                for _, _, sidx_i in items:
                    self.inv_dispatches.append([round(now, 1), sidx_i, amm_gv, 1])
            for stop_rank, ((_, req_t, sidx), s_pos) in enumerate(zip(items, stop_indices), start=1):
                sk = self.live_skus[sidx]
                loc = (sk.bom.unit, sk.bom.std)
                dlist = dwells_map.setdefault(s_pos, [])
                if self.cfg.amm_open_lid_s > 0.0 and (self.cfg.amm_lid_per_box or (not lid_opened) or (self.cfg.amm_lid_per_stop and loc != prev_loc)):
                    dlist.append((self.cfg.amm_open_lid_s, "LoadUnload", full_cnt, empty_cnt, f"Open HAN-CON lid ({self.cfg.amm_open_lid_s:.0f}s)", None, "", 0.0))
                    cum_op_s += self.cfg.amm_open_lid_s
                    lid_opened = True
                dlist.append((self.cfg.amm_collect_empty_s, "LoadUnload", full_cnt, empty_cnt + 1, f"Collect empty Cellcon ({sk.bom.cellcon_material})", None, "", 0.0))
                cum_op_s += self.cfg.amm_collect_empty_s
                empty_cnt += 1
                cum_op_s += self.cfg.amm_supply_full_s
                amm_meta: dict[str, Any] = {
                    "batch_nb": nb,
                    "stop_rank": stop_rank,
                    "prep_s": amm_prep_s,
                    "travel_s": 0.0,
                    "op_s": cum_op_s,
                }
                amm_metas.append((s_pos, amm_meta))
                dlist.append((self.cfg.amm_supply_full_s, "LoadUnload", full_cnt, empty_cnt, f"Supply {sk.bom.part_no} (On Table)", ("SKU_DELIVER", (req_t, sidx, "AMM", amm_gv, amm_meta)), "", 0.0))
                full_cnt -= 1
                mats_returned.append(sk.bom.cellcon_material)
                prev_loc = loc
                cargo_after_step[s_pos] = (full_cnt, empty_cnt)

            if wh_drop > 0.0:
                dwells_map.setdefault(sorter_drop_idx, []).append(
                    (wh_drop, "LoadUnload", 0, empty_cnt, "Drop/sort empty HAN-CON", ("AMM_SORTER_SORTED", mats_returned), "", 0.0)
                )

            cargo_list: list[tuple[str, int, int, str]] = []
            cur_f, cur_e = nb, 0
            for k in range(len(seq)):
                if k <= hanc_idx:
                    cargo_list.append(("EmptyTravel", 0, 0, "Bãi→A→HAN_C棚"))
                elif k <= cellcon_pick_idx:
                    cargo_list.append(("EmptyTravel", 0, 1, "空HAN-C→4 giá CELL-CON"))
                elif k <= first_st_idx:
                    cargo_list.append(("LoadedTravel", cur_f, cur_e, f"AMM({nb}c)→{first_sk.bom.unit} {first_sk.bom.std}"))
                elif k <= last_st_idx:
                    cargo_list.append(("LoadedTravel" if cur_f > 0 else "EmptyTravel", cur_f, cur_e, f"AMM→next ({cur_f}f/{cur_e}e)"))
                elif k <= sorter_drop_idx:
                    cargo_list.append(("EmptyTravel", 0, cur_e, "Ret→Phân loại vỏ P/S"))
                else:
                    cargo_list.append(("EmptyTravel", 0, 0, "→Bãi chờ AMM"))
                if k in cargo_after_step:
                    cur_f, cur_e = cargo_after_step[k]

            # Subtract ~27 s AMM in-depot maneuvering + FIFO shift travel so total round-trip matches Excel back_s.
            amm_target_bk_s = max(60.0, last_sk.back_s - 27.0)
            steps = self._build_scaled_steps(
                seq, first_st_idx, last_st_idx, first_sk.go_s, amm_target_bk_s,
                dwells_map, cargo_list,
            )
            cum_tr = [0.0] * len(steps)
            for k in range(1, len(steps)):
                cum_tr[k] = cum_tr[k - 1] + steps[k]["travel_s"]
            for s_pos, amm_meta in amm_metas:
                amm_meta["travel_s"] = cum_tr[s_pos]
            self._start_mover(
                v, steps, now, ("AMM_DEPOT_ENTER", (vid, [] if wh_drop > 0.0 else mats_returned)),
                already_at_first_cell=True, keep_last_cell=True,
            )

    def _process_amm_sorted_mats(self, mats_returned: list[str]) -> None:
        if not mats_returned:
            return
        packed_cnt = 0
        for m in mats_returned:
            self.cellcon_empty_buf[m] += 1
            if self.cellcon_empty_buf[m] >= 6:
                self.cellcon_empty_buf[m] -= 6
                self.hancon_sorted_full[m] += 1
                packed_cnt += 1
        if packed_cnt == 0:
            # No full 6P/6S pack completed: recycle the emptied 空HAN-C via Baffa back to empty pool
            self.hancon_baffa_recycled += 1
            self.hancon_rack_level = min(self.cfg.hancon_rack_capacity, self.hancon_rack_level + 1)
        elif packed_cnt > 1:
            # Simultaneous 6P + 6S pack uses 1 extra empty HAN-CON beyond AMM's returned tote
            self.hancon_rack_level = max(0, self.hancon_rack_level - (packed_cnt - 1))
            self.hancon_rack_min = min(self.hancon_rack_min, self.hancon_rack_level)

    def _fire_sku_order_proactive_amm(self, sk: LiveSku, now: float) -> None:
        """Fire a proactive same-corridor AMM batch-fill order directly into the departing trip (no amm_pending push)."""
        sk.on_order += 1
        sk.orders_placed += 1
        if self.rec_h > 0.0 and now <= self.rec_h:
            self.inv_orders.append([round(now, 1), sk.bom.idx])
        self.cellcon_consumed_since_hancon += 1
        if self.cfg.include_hancon_supply and self.cellcon_consumed_since_hancon >= 6:
            self.cellcon_consumed_since_hancon -= 6
            self.acr_queues[0].append((now, "HANCON", self.hancon_supplied, None))

    def _fire_sku_order(self, sk: LiveSku, now: float) -> None:
        sk.on_order += 1
        sk.orders_placed += 1
        if self.cal.is_break(sk.bom.unit, now):
            self.pre_dispatches_in_breaks += 1
        if self.rec_h > 0.0 and now <= self.rec_h:
            self.inv_orders.append([round(now, 1), sk.bom.idx])
        if sk.bom.mode == "CTU":
            self.acr_queues[self.sku_acr_block[sk.bom.idx]].append((now, "OUTBOUND", sk.bom.idx, None))
        elif sk.bom.mode == "AGV":
            self.agv_pending[sk.bom.corridor].append((now, sk.bom.idx))
        else:
            if self.cal.enabled:
                cur_p = self.cal.wall_to_prod(sk.bom.unit, now)
                emp_p = cur_p + (sk.on_hand / sk.bom.usage) * self.cfg.takt_s
                time_to_empty = max(0.0, self.cal.prod_to_wall(sk.bom.unit, emp_p) - now)
            else:
                time_to_empty = (sk.on_hand / sk.bom.usage) * self.cfg.takt_s
            est_service = (
                self.cfg.amm_wh_flat_swap_s
                + self.cfg.amm_max_batch * self.cfg.amm_wh_load_per_box_s
                + self.cfg.amm_open_lid_s * (self.cfg.amm_max_batch if (self.cfg.amm_lid_per_box or self.cfg.amm_lid_per_stop) else 1)
                + self.cfg.amm_max_batch * (self.cfg.amm_collect_empty_s + self.cfg.amm_supply_full_s)
                + sk.go_s
                + self.cfg.amm_safety_margin_s
                + (sk.delay_takts * self.cfg.takt_s if self.cfg.enable_blocking else 0.0)
            )
            dl = max(now, now + time_to_empty - est_service)
            self.amm_pending.append((dl, now, sk.bom.idx))
            self._push(dl, "AMM_DEADLINE", None)
            self.cellcon_consumed_since_hancon += 1
            if self.cfg.include_hancon_supply and self.cellcon_consumed_since_hancon >= 6:
                self.cellcon_consumed_since_hancon -= 6
                self.acr_queues[0].append((now, "HANCON", self.hancon_supplied, None))

    def _schedule_sku_supply(self, sk: LiveSku, now: float) -> None:
        if not self.cal.enabled:
            trig_p = sk.amm_precall_parts if (sk.bom.mode == "AMM" and self.cfg.amm_proactive_batch and sk.amm_precall_parts > sk.rop_parts) else sk.rop_parts
            while sk.on_hand + sk.on_order * sk.bom.qty_box <= trig_p + 1e-9:
                self._fire_sku_order(sk, now)
            return
        # 3-Layer APS Supply -> Transport Back-Scheduling: T_dispatch_wall = T_need_wall - LeadTime_mode
        cur_prod = self.cal.wall_to_prod(sk.bom.unit, now)
        while True:
            i_eff = sk.on_hand + sk.on_order * sk.bom.qty_box
            ticks_until_stockout = math.floor(i_eff / sk.bom.usage + 1e-9) + 1
            need_prod = cur_prod + ticks_until_stockout * self.cfg.takt_s
            if need_prod > self.total_prod_s + 1e-6:
                break
            t_need_wall = self.cal.prod_to_wall(sk.bom.unit, need_prod)
            t_disp_wall = t_need_wall - sk.lead_time_s
            if t_disp_wall <= now + 1e-6:
                self._fire_sku_order(sk, now)
            else:
                if t_disp_wall < sk.scheduled_disp_t - 1e-6 and t_disp_wall < self.horizon_s - 1e-6:
                    sk.scheduled_disp_t = t_disp_wall
                    self._push(t_disp_wall, "PRE_DISPATCH", (sk.bom.idx, t_disp_wall))
                break

    def _process_sku_tick(self, sk: LiveSku, now: float) -> bool:
        short = False
        prev_hand = sk.on_hand
        sk.on_hand -= sk.bom.usage
        if self.rec_h > 0.0 and now <= self.rec_h and prev_hand > 1e-9:
            b_before = math.ceil(prev_hand / sk.bom.qty_box - 1e-9)
            b_after = math.ceil(max(0.0, sk.on_hand) / sk.bom.qty_box - 1e-9)
            if b_after < b_before:
                mid = 0 if sk.bom.mode == "CTU" else (1 if sk.bom.mode == "AGV" else 2)
                self.op_swaps.append([mid, int(round(now * 10.0)), self.st_code_of_sku[sk.bom.idx]])
        if sk.on_hand < -1e-9:
            short = True
            sk.stockout_events += 1
            sk.stockout_s += self.cfg.takt_s
            if now <= self.shift_s + 1e-6:
                self.day1_stops_total += 1
            else:
                self.day2to5_stops_total += 1
            self.stop_counter_by_mode[sk.bom.mode][sk.bom.part_no] += 1
            if self.first_stop_s is None:
                self.first_stop_s = now
                self.first_stop_info = f"{sk.bom.mode}: {sk.bom.part_no} @ {sk.bom.unit} {sk.bom.std}"
            if self.rec_h > 0.0 and now <= self.rec_h:
                if len(self.inv_stockouts) < 5000:
                    self.inv_stockouts.append([round(now, 1), sk.bom.idx])
                if len(self.stockout_events_log) < 50:
                    self.stockout_events_log.append({
                        "t": round(now, 1),
                        "mode": sk.bom.mode,
                        "part_no": sk.bom.part_no,
                        "unit": sk.bom.unit,
                        "std": sk.bom.std,
                    })
            sk.on_hand = 0.0
        self._schedule_sku_supply(sk, now)
        return short

    def _record_line_stop_interval(self, u: str, t0: float, t1: float, cause_sidx: int) -> None:
        c0 = max(0.0, t0)
        c1 = min(self.horizon_s, t1)
        if c1 <= c0 + 1e-9:
            return
        self.line_stop_intervals[u].append((c0, c1, cause_sidx))
        for sh in range(self.cfg.n_shifts):
            s0 = sh * self.shift_s
            s1 = (sh + 1) * self.shift_s
            ov = min(c1, s1) - max(c0, s0)
            if ov > 1e-9:
                self.line_stop_s_shift[u][sh] += ov

    def _attribute_blocker_elapsed(self, u: str, now: float) -> None:
        dt = max(0.0, min(now, self.horizon_s) - self.line_stop_last_t[u])
        if dt > 1e-9 and self.line_blocking_skus[u]:
            share = dt / len(self.line_blocking_skus[u])
            for sidx in self.line_blocking_skus[u]:
                self.live_skus[sidx].line_stop_s += share
                self.line_stop_sku_s[sidx] = self.line_stop_sku_s.get(sidx, 0.0) + share
        self.line_stop_last_t[u] = min(now, self.horizon_s)

    def _try_start_line_cycle(self, u: str, now: float) -> None:
        """Line-Stop mode (Hanazaki/Yagi): halt line u if ANY SKU on line u is below usage; otherwise consume & run 1 Takt."""
        if now >= self.horizon_s - 1e-6:
            return
        missing: list[LiveSku] = [sk for sk in self.skus_by_unit[u] if sk.on_hand < sk.bom.usage - 1e-9]
        if missing:
            self.line_stopped[u] = True
            self.line_stop_start[u] = now
            self.line_stop_last_t[u] = now
            missing.sort(key=lambda s: (s.on_hand / max(1e-9, s.bom.usage), -s.bom.boxes_day, s.bom.idx))
            self.line_stop_cause[u] = missing[0].bom.idx
            sh = min(self.cfg.n_shifts - 1, max(0, int(now // self.shift_s)))
            self.line_stop_cnt_shift[u][sh] += 1
            for sk in missing:
                self.line_blocking_skus[u][sk.bom.idx] = now
                sk.line_stop_events += 1
                self.line_stop_sku_cnt[sk.bom.idx] = self.line_stop_sku_cnt.get(sk.bom.idx, 0) + 1
                if self.first_stop_s is None:
                    self.first_stop_s = now
                    self.first_stop_info = f"{sk.bom.mode}: {sk.bom.part_no} @ {sk.bom.unit} {sk.bom.std}"
                if self.rec_h > 0.0 and now <= self.rec_h:
                    if len(self.inv_stockouts) < 5000:
                        self.inv_stockouts.append([round(now, 1), sk.bom.idx])
                    if len(self.stockout_events_log) < 50:
                        self.stockout_events_log.append({
                            "t": round(now, 1),
                            "mode": sk.bom.mode,
                            "part_no": sk.bom.part_no,
                            "unit": sk.bom.unit,
                            "std": sk.bom.std,
                        })
                self._schedule_sku_supply(sk, now)
            self._try_dispatch_acr(now)
            self._try_dispatch_ctu(now)
            self._schedule_agv_dispatch(now)
            self._try_dispatch_amm(now)
            return

        # All SKUs on line u have sufficient stock -> consume 1 machine and advance 1 Takt
        for sk in self.skus_by_unit[u]:
            prev_hand = sk.on_hand
            sk.on_hand = max(0.0, sk.on_hand - sk.bom.usage)
            if self.rec_h > 0.0 and now <= self.rec_h and prev_hand > 1e-9:
                b_before = math.ceil(prev_hand / sk.bom.qty_box - 1e-9)
                b_after = math.ceil(max(0.0, sk.on_hand) / sk.bom.qty_box - 1e-9)
                if b_after < b_before:
                    mid = 0 if sk.bom.mode == "CTU" else (1 if sk.bom.mode == "AGV" else 2)
                    self.op_swaps.append([mid, int(round(now * 10.0)), self.st_code_of_sku[sk.bom.idx]])
            self._schedule_sku_supply(sk, now)
        self._try_dispatch_acr(now)
        self._try_dispatch_ctu(now)
        self._schedule_agv_dispatch(now)
        self._try_dispatch_amm(now)
        t_end = now + self.cfg.takt_s
        if t_end <= self.horizon_s + 1e-6:
            self._push(t_end, "LINE_END_CYCLE", u)

    def _seed_initial_orders(self) -> None:
        if self.cal.enabled:
            for sk in self.live_skus:
                if sk.bom.unit in self.active_unit_set:
                    self._schedule_sku_supply(sk, 0.0)
            for u in self.active_units:
                self._push(self.cal.prod_to_wall(u, self.cfg.takt_s), "LINE_TICK", (u, 1))
        else:
            # Fire initial PULL orders at t=0.0 in breadth-first waves (Wave 1 = Box #1 of every active SKU
            # interleaved across active lines, then Wave 2..N up to ROP) so no line starves behind
            # another line's multi-box safety stock during cold start.
            if self.cfg.init_stock_mode != "steady":
                unit_buckets = [list(self.skus_by_unit[u]) for u in self.active_units]
                max_len = max((len(b) for b in unit_buckets), default=0)
                interleaved: list[LiveSku] = []
                for idx_i in range(max_len):
                    for bucket in unit_buckets:
                        if idx_i < len(bucket):
                            interleaved.append(bucket[idx_i])
                while True:
                    fired_any = False
                    for sk in interleaved:
                        if sk.on_hand + sk.on_order * sk.bom.qty_box <= sk.rop_parts + 1e-9:
                            self._fire_sku_order(sk, 0.0)
                            fired_any = True
                    if not fired_any:
                        break
                self._try_dispatch_acr(0.0)
                self._try_dispatch_ctu(0.0)
                self._assign_agv_pending(0.0)
                self._try_dispatch_amm(0.0)
            if self.cfg.line_wait_on_stockout:
                for u in self.active_units:
                    self._try_start_line_cycle(u, 0.0)
            else:
                self._push(self.cfg.takt_s, "TICK", 1)
        if self.morning_prestage_map:
            for sh in range(1, self.cfg.n_shifts):
                t_pre = sh * self.shift_s - 0.001
                if 0.0 < t_pre < self.horizon_s:
                    self._push(t_pre, "DAY_MORNING_PRESTAGE", sh)

    def _run_event_loop(self) -> None:
        while self.pq:
            now, _, kind, payload = heapq.heappop(self.pq)
            if now > self.horizon_s + 1e-6:
                break

            if kind == "MOVER_ARRIVE":
                m_obj, p_cid, c_cid, s_idx = payload
                m_obj.curr_cell = c_cid
                m_obj.step_idx = s_idx
                m_obj.dwell_idx = 0
                self._release_cell(p_cid, m_obj, now)
                if p_cid in self.ctu_depot.bay_to_rc:
                    self.ctu_depot.on_bay_released(p_cid, m_obj.vid, now, self._start_mover, "CTU_DEPOT_ARRIVED")
                elif p_cid in self.agv_depot.bay_to_rc:
                    self.agv_depot.on_bay_released(p_cid, m_obj.vid, now, self._start_mover, "AGV_DEPOT_ARRIVED")
                elif p_cid in self.amm_depot.bay_to_rc:
                    self.amm_depot.on_bay_released(p_cid, m_obj.vid, now, self._start_mover, "AMM_DEPOT_ARRIVED")
                ev_arr = m_obj.steps[s_idx].get("on_arrive")
                if ev_arr is not None:
                    self._push(now, ev_arr[0], ev_arr[1])
                self._run_dwell_or_advance(m_obj, now)

            elif kind == "MOVER_DWELL_NEXT":
                self._run_dwell_or_advance(payload, now)

            elif kind == "START_MOVER_DELAYED":
                dv, dsteps, ddone = payload
                self._start_mover(dv, dsteps, now, ddone)

            elif kind == "ACR_AISLE_EXIT":
                blk_ex, lane_ex = payload
                lk = self.acr_aisle_lock[(blk_ex, lane_ex)]
                if lk[1] > 0:
                    lk[1] -= 1
                    if lk[1] == 0:
                        lk[0] = ""
                self._try_dispatch_acr(now)

            elif kind == "INBOUND_PICKED":
                in_ci = payload
                if in_ci is not None and self.rec_h > 0.0 and in_ci < len(self.conv_items):
                    self.conv_items[in_ci][3] = int(round(now * 10.0))

            elif kind == "LINE_END_CYCLE":
                u_end: str = payload
                sh_end = min(self.cfg.n_shifts - 1, max(0, int((now - 1e-6) // self.shift_s)))
                self.line_machines_shift[u_end][sh_end] += 1
                self._try_start_line_cycle(u_end, now)

            elif kind == "TICK":
                tick_no: int = payload
                short_units: set[str] = set()
                for sk in self.live_skus:
                    if sk.bom.unit not in self.active_unit_set:
                        continue
                    if self._process_sku_tick(sk, now):
                        short_units.add(sk.bom.unit)
                sh_tk = min(self.cfg.n_shifts - 1, max(0, int((now - 1e-6) // self.shift_s)))
                for u_act in self.active_units:
                    if u_act not in short_units:
                        self.line_machines_shift[u_act][sh_tk] += 1
                if tick_no <= self.cfg.machines_per_shift:
                    for su in short_units:
                        self.day1_line_blocked_ticks[su] += 1
                self._try_dispatch_acr(now)
                self._try_dispatch_ctu(now)
                self._assign_agv_pending(now)
                self._try_dispatch_amm(now)
                if tick_no < self.total_ticks:
                    self._push((tick_no + 1) * self.cfg.takt_s, "TICK", tick_no + 1)

            elif kind == "LINE_TICK":
                u_tick, tick_no_u = payload
                any_short = False
                for sk in self.skus_by_unit[u_tick]:
                    if self._process_sku_tick(sk, now):
                        any_short = True
                if any_short and tick_no_u <= self.cfg.machines_per_shift:
                    self.day1_line_blocked_ticks[u_tick] += 1
                self._try_dispatch_acr(now)
                self._try_dispatch_ctu(now)
                self._assign_agv_pending(now)
                self._try_dispatch_amm(now)
                if tick_no_u < self.total_ticks:
                    self._push(self.cal.prod_to_wall(u_tick, (tick_no_u + 1) * self.cfg.takt_s), "LINE_TICK", (u_tick, tick_no_u + 1))

            elif kind == "PRE_DISPATCH":
                sidx_p, sched_t_p = payload
                sk_p = self.live_skus[sidx_p]
                if abs(sched_t_p - sk_p.scheduled_disp_t) < 1e-3:
                    sk_p.scheduled_disp_t = float("inf")
                    self._schedule_sku_supply(sk_p, now)
                    self._try_dispatch_acr(now)
                    self._try_dispatch_ctu(now)
                    self._assign_agv_pending(now)
                    self._try_dispatch_amm(now)

            elif kind == "INBOUND_ARRIVE":
                blk, idx_in = payload
                in_cidx: int | None = None
                if self.rec_h > 0.0 and now <= self.rec_h:
                    # Inbound kinds: 2 = Block 3 VirtualEnter buffer (Z=-7.10), 3 = Block 2 VirtualEnter buffer (Z=+15.30)
                    in_kind = 2 if blk == 1 else 3
                    in_cidx = len(self.conv_items)
                    self.conv_items.append([
                        in_kind,
                        int(round(max(0.0, now - 97.0) * 10.0)),
                        int(round(now * 10.0)),
                        int(round((self.horizon_s + 60.0) * 10.0)),
                        idx_in,
                    ])
                self.acr_queues[blk].append((now, "INBOUND", idx_in, in_cidx))
                self._try_dispatch_acr(now)

            elif kind == "INBOUND_DONE":
                t_st = self.veh_trip_start.pop(self.acrs[payload].vid, None)
                if t_st is not None and now > t_st:
                    self.veh_trip_cycles_s[self.acrs[payload].vid].append(now - t_st)
                self.inbound_completed += 1
                self._try_dispatch_acr(now)

            elif kind == "ACR_CONV_DROP":
                vis_blk, req_t, job_type, sidx = payload
                out_cidx: int | None = None
                if self.rec_h > 0.0 and now <= self.rec_h:
                    # Outbound kinds: 0 = Block 3 VirtualExit (-17.35), 1 = Block 2 VirtualExit (+3.00), 5 = HAN-CON (+3.00)
                    if job_type == "HANCON":
                        out_kind = 5
                    elif vis_blk == 1:
                        out_kind = 0
                    else:
                        out_kind = 1
                    out_cidx = len(self.conv_items)
                    self.conv_items.append([
                        out_kind,
                        int(round(now * 10.0)),
                        int(round((now + self.cfg.conv_total_s) * 10.0)),
                        int(round((self.horizon_s + 60.0) * 10.0)),
                        sidx,
                    ])
                ready_t = now + self.cfg.conv_total_s
                if job_type == "HANCON":
                    self._push(ready_t, "CONV_READY", (req_t, job_type, sidx, out_cidx, ready_t))
                else:
                    pre_lead = min(self.cfg.conv_total_s, CTU_CONVEYOR_PRECALL_S)
                    self._push(ready_t - pre_lead, "CONV_READY", (req_t, job_type, sidx, out_cidx, ready_t))

            elif kind == "ACR_RETURNED":
                t_st = self.veh_trip_start.pop(self.acrs[payload].vid, None)
                if t_st is not None and now > t_st:
                    self.veh_trip_cycles_s[self.acrs[payload].vid].append(now - t_st)
                self._try_dispatch_acr(now)

            elif kind == "CONV_READY":
                req_t, job_type, sidx, out_cidx, ready_t = payload
                if job_type == "HANCON":
                    # Per Total layout.2 & 11.18 Slide 3: HAN-CON flows directly down AMS East conveyor
                    # to grey CELL-入庫 robot & purple cross-transfer spur -> HAN_C棚 (no CTU diversion)
                    if out_cidx is not None and self.rec_h > 0.0 and out_cidx < len(self.conv_items):
                        self.conv_items[out_cidx][3] = int(round(now * 10.0))
                    if self.conv_out_count > 0:
                        self.conv_out_count -= 1
                    self._wake_conv_out_waiter(now)
                    self._push(now, "HANCON_DELIVERED", None)
                else:
                    self.ctu_ready.append((now, req_t, job_type, sidx, out_cidx, ready_t))
                    if len(self.ctu_ready) > self.conv_pt1_peak:
                        self.conv_pt1_peak = len(self.ctu_ready)
                    self._try_dispatch_ctu(now)

            elif kind == "CONV_PICKED":
                picked_cidx, ctu_meta = payload
                if ctu_meta is not None:
                    ctu_meta["depart_pt1_t"] = now
                if picked_cidx is not None and self.rec_h > 0.0 and picked_cidx < len(self.conv_items):
                    self.conv_items[picked_cidx][3] = int(round(now * 10.0))
                if self.conv_out_count > 0:
                    self.conv_out_count -= 1
                self._wake_conv_out_waiter(now)

            elif kind == "PT32_EMPTY_DROP":
                if self.rec_h > 0.0 and now <= self.rec_h:
                    self.conv_items.append([
                        4,
                        int(round(max(0.0, now - self.cfg.ctu_empty_drop_s) * 10.0)),
                        int(round(now * 10.0)),
                        int(round((now + 45.0) * 10.0)),
                        payload,
                    ])

            elif kind == "CTU_DEPOT_ENTER":
                t_st = self.veh_trip_start.pop(self.ctus[payload].vid, None)
                if t_st is not None and now > t_st:
                    dur_c = now - t_st
                    self.cycle_times["CTU"].append(dur_c)
                    self.veh_trip_cycles_s[self.ctus[payload].vid].append(dur_c)
                self.ctu_depot.begin_return_entry(payload, now, self._start_mover, "CTU_DEPOT_ARRIVED")

            elif kind == "CTU_DEPOT_ARRIVED":
                d_vid, d_r, d_p = payload
                self.ctu_depot.on_depot_step_arrived(d_vid, d_r, d_p, now, self._start_mover, "CTU_DEPOT_ARRIVED", self._try_dispatch_ctu)

            elif kind == "CTU_FREE":
                self._try_dispatch_ctu(now)

            elif kind == "HANCON_DELIVERED":
                self.hancon_supplied += 1
                self.hancon_rack_level = min(self.cfg.hancon_rack_capacity, self.hancon_rack_level + 1)

            elif kind == "AGV_DISPATCH_NOW":
                self._agv_disp_sched_t = -1.0
                self._assign_agv_pending(now)

            elif kind == "AGV_DEPART":
                self._execute_agv_trip(now, payload)

            elif kind == "AGV_DEPOT_ENTER":
                t_st = self.veh_trip_start.pop(self.agvs[payload].vid, None)
                if t_st is not None and now > t_st:
                    dur_g = now - t_st
                    self.cycle_times["AGV"].append(dur_g)
                    self.veh_trip_cycles_s[self.agvs[payload].vid].append(dur_g)
                self.agv_depot.begin_return_entry(payload, now, self._start_mover, "AGV_DEPOT_ARRIVED")

            elif kind == "AGV_DEPOT_ARRIVED":
                d_vid, d_r, d_p = payload
                self.agv_depot.on_depot_step_arrived(d_vid, d_r, d_p, now, self._start_mover, "AGV_DEPOT_ARRIVED", self._assign_agv_pending)

            elif kind == "AGV_FREE":
                self._assign_agv_pending(now)

            elif kind == "AMM_DEADLINE":
                self._try_dispatch_amm(now)

            elif kind == "AMM_SORTER_SORTED":
                self._process_amm_sorted_mats(payload)

            elif kind == "AMM_DEPOT_ENTER":
                amm_vid, mats_returned = payload
                t_st = self.veh_trip_start.pop(self.amms[amm_vid].vid, None)
                if t_st is not None and now > t_st:
                    dur_a = now - t_st
                    self.cycle_times["AMM"].append(dur_a)
                    self.veh_trip_cycles_s[self.amms[amm_vid].vid].append(dur_a)
                self._process_amm_sorted_mats(mats_returned)
                self.amm_depot.begin_return_entry(amm_vid, now, self._start_mover, "AMM_DEPOT_ARRIVED")

            elif kind == "AMM_DEPOT_ARRIVED":
                d_vid, d_r, d_p = payload
                self.amm_depot.on_depot_step_arrived(d_vid, d_r, d_p, now, self._start_mover, "AMM_DEPOT_ARRIVED", self._try_dispatch_amm)

            elif kind == "AMM_FREE":
                amm_vid, mats_returned = payload
                t_st = self.veh_trip_start.pop(self.amms[amm_vid].vid, None)
                if t_st is not None and now > t_st:
                    dur_a = now - t_st
                    self.cycle_times["AMM"].append(dur_a)
                    self.veh_trip_cycles_s[self.amms[amm_vid].vid].append(dur_a)
                self._process_amm_sorted_mats(mats_returned)
                self._try_dispatch_amm(now)

            elif kind == "DAY_MORNING_PRESTAGE":
                for sidx_p, pre_b in self.morning_prestage_map.items():
                    sk_p = self.live_skus[sidx_p]
                    if sk_p.bom.unit not in self.active_unit_set:
                        continue
                    target_eff = sk_p.rop_parts + (pre_b + 1) * sk_p.bom.qty_box
                    cur_eff = sk_p.on_hand + sk_p.on_order * sk_p.bom.qty_box
                    if cur_eff < target_eff:
                        sk_p.on_hand += (target_eff - cur_eff)
                        if self.rec_h > 0.0 and now <= self.rec_h:
                            self.inv_prestages.append([round(now, 1), sidx_p, round(sk_p.on_hand, 2)])

            elif kind == "SKU_DELIVER":
                req_t, sidx, mode, g_vidx, deliv_meta = payload
                sk = self.live_skus[sidx]
                if self.first_deliv_t[sidx] is None:
                    self.first_deliv_t[sidx] = now
                sk.on_hand += sk.bom.qty_box
                sk.on_order -= 1
                if mode in ("CTU", "AGV") and sk.in_transit_deliv > 0:
                    sk.in_transit_deliv -= 1
                sk.orders_delivered += 1
                lt_val = now - req_t
                self.lead_times[mode].append(lt_val)
                self.lead_times_by_line[sk.bom.unit][mode].append(lt_val)
                if self.rec_h > 0.0 and now <= self.rec_h:
                    self.inv_deliveries.append([round(now, 1), sidx, g_vidx, round(sk.on_hand, 2)])
                    if mode == "CTU":
                        prep_s_int = max(0, int(round(deliv_meta["depart_pt1_t"] - req_t)))
                    else:
                        prep_s_int = max(0, int(round(deliv_meta["prep_s"])))
                    travel_s_int = max(0, int(round(deliv_meta["travel_s"])))
                    op_s_int = max(0, int(round(deliv_meta["op_s"])))
                    block_s_int = max(0, int(round((now - req_t) - prep_s_int - travel_s_int - op_s_int)))
                    self.inv_deliveries_detail.append([
                        int(round(req_t * 10.0)),
                        int(round(now * 10.0)),
                        int(sidx),
                        int(g_vidx),
                        int(deliv_meta["batch_nb"]),
                        int(deliv_meta["stop_rank"]),
                        prep_s_int,
                        travel_s_int,
                        block_s_int,
                        op_s_int,
                    ])
                    sc_i = self.st_code_of_sku[sidx]
                    if mode == "CTU":
                        self.v_swaps.append([0, int(round(max(0.0, now - self.cfg.ctu_swap_s) * 10.0)), int(round(now * 10.0)), sc_i, g_vidx])
                    elif mode == "AGV":
                        self.v_swaps.append([1, int(round(max(0.0, now - self.cfg.agv_xyz_dwell_s) * 10.0)), int(round(now * 10.0)), sc_i, g_vidx])
                        ut_t = self.cfg.agv_under_table_travel_s if self.cfg.agv_separate_under_table else 0.0
                        self.v_swaps.append([2, int(round((now + ut_t) * 10.0)), int(round((now + ut_t + self.cfg.agv_xyz_dwell_s) * 10.0)), sc_i, g_vidx])
                    else:  # AMM: empty collect (Tier 1) followed immediately by full supply (Tier 2)
                        t_mid = max(0.0, now - self.cfg.amm_supply_full_s)
                        t_beg = max(0.0, t_mid - self.cfg.amm_collect_empty_s)
                        self.v_swaps.append([3, int(round(t_beg * 10.0)), int(round(t_mid * 10.0)), sc_i, g_vidx])
                        self.v_swaps.append([4, int(round(t_mid * 10.0)), int(round(now * 10.0)), sc_i, g_vidx])
                if self.cfg.line_wait_on_stockout:
                    u_del = sk.bom.unit
                    if self.line_stopped[u_del] and sidx in self.line_blocking_skus[u_del] and sk.on_hand >= sk.bom.usage - 1e-9:
                        self._attribute_blocker_elapsed(u_del, now)
                        t_blk0 = self.line_blocking_skus[u_del].pop(sidx)
                        dur_sk = max(0.0, now - t_blk0)
                        missed_t = max(1, int(math.ceil(dur_sk / self.cfg.takt_s - 1e-9)))
                        sk.stockout_events += missed_t
                        sk.stockout_s += dur_sk
                        self.stop_counter_by_mode[sk.bom.mode][sk.bom.part_no] += missed_t
                        if t_blk0 <= self.shift_s + 1e-6:
                            self.day1_stops_total += missed_t
                        else:
                            self.day2to5_stops_total += missed_t
                        if not self.line_blocking_skus[u_del]:
                            stop_t0 = self.line_stop_start[u_del]
                            cause_id = self.line_stop_cause[u_del] if self.line_stop_cause[u_del] is not None else sidx
                            if stop_t0 is not None:
                                self._record_line_stop_interval(u_del, stop_t0, now, cause_id)
                            self.line_stopped[u_del] = False
                            self.line_stop_start[u_del] = None
                            self.line_stop_cause[u_del] = None
                            self._try_start_line_cycle(u_del, now)

    def _finalize_seed_outputs(self) -> tuple[dict[str, Any], dict[str, Any] | None]:
        # Flush any lines still stopped at horizon_s under line_wait_on_stockout
        if self.cfg.line_wait_on_stockout:
            for u in self.active_units:
                if self.line_stopped[u]:
                    self._attribute_blocker_elapsed(u, self.horizon_s)
                    for sidx_rem, t_blk0 in list(self.line_blocking_skus[u].items()):
                        sk_r = self.live_skus[sidx_rem]
                        dur_sk = max(0.0, self.horizon_s - t_blk0)
                        missed_t = max(1, int(math.ceil(dur_sk / self.cfg.takt_s - 1e-9)))
                        sk_r.stockout_events += missed_t
                        sk_r.stockout_s += dur_sk
                        self.stop_counter_by_mode[sk_r.bom.mode][sk_r.bom.part_no] += missed_t
                        if t_blk0 <= self.shift_s + 1e-6:
                            self.day1_stops_total += missed_t
                        else:
                            self.day2to5_stops_total += missed_t
                    self.line_blocking_skus[u].clear()
                    if self.line_stop_start[u] is not None:
                        cause_id = self.line_stop_cause[u] if self.line_stop_cause[u] is not None else self.skus_by_unit[u][0].bom.idx
                        self._record_line_stop_interval(u, self.line_stop_start[u], self.horizon_s, cause_id)
                    self.line_stopped[u] = False
                self.day1_line_blocked_ticks[u] = max(0, self.cfg.machines_per_shift - self.line_machines_shift[u][0])

        # Flush any still-blocked movers, ACR conveyor-full waiters, or batch-waiting AGVs up to horizon_s
        for wmover, wait_since in self.conv_out_waiters:
            if wait_since < self.horizon_s and wmover.curr_cell is not None:
                wc = self.net.cells[wmover.curr_cell]
                wdwell = wmover.steps[wmover.step_idx]["dwells"][wmover.dwell_idx]
                self.conv_out_block_s += self.horizon_s - wait_since
                wmover.tracker.add_interval(
                    wait_since, self.horizon_s, "Blocked", self.horizon_s, self.rec_h,
                    [(wc.x, wc.z)], wdwell[2], wdwell[3], "Outbound conveyor full", blk_cause="CONV_OUT_FULL",
                )
        self.conv_out_waiters.clear()
        for m in list(self.net.active_movers):
            if m.blocked_since is not None and m.blocked_since < self.horizon_s:
                m.tracker.add_interval(
                    m.blocked_since, self.horizon_s, "Blocked", self.horizon_s, self.rec_h,
                    [m.blocked_pos], m.blocked_full, m.blocked_empty,
                    f"{m.blocked_cause} wait", blk_cause=m.blocked_cause,
                )
                m.blocked_since = None
        if not self.cfg.agv_instant_batch:
            for st in self.agv_staging:
                if st["loader_free"] < self.horizon_s:
                    v = self.agvs[st["vid"]]
                    v.add_interval(
                        st["loader_free"], self.horizon_s, "Blocked", self.horizon_s, self.rec_h,
                        [st["bay_xy"]], len(st["items"]), 0, "Wait batch cutoff", blk_cause="AGV_BATCH_WAIT",
                    )

        # Finalize exact Idle state & validate state conservation for every vehicle
        fleet_groups = {"ACR": self.acrs, "CTU": self.ctus, "AGV": self.agvs, "AMM": self.amms}
        fleet_states_pct: dict[str, dict[str, float]] = {}
        fleet_util_pct: dict[str, float] = {}
        fleet_active_no_blk_pct: dict[str, float] = {}
        max_state_err_s = 0.0

        for fname, flist in fleet_groups.items():
            if not flist:
                fleet_states_pct[fname] = {s: 0.0 for s in FLEXSIM_STATES}
                fleet_util_pct[fname] = 0.0
                fleet_active_no_blk_pct[fname] = 0.0
                continue
            totals = {s: 0.0 for s in FLEXSIM_STATES}
            for v in flist:
                fin = v.finalize_idle(self.horizon_s)
                err = abs(sum(fin.values()) - self.horizon_s)
                if err > max_state_err_s:
                    max_state_err_s = err
                for s in FLEXSIM_STATES:
                    totals[s] += fin[s]
            denom = len(flist) * self.horizon_s
            pct = {s: totals[s] / denom * 100.0 for s in FLEXSIM_STATES}
            fleet_states_pct[fname] = pct
            fleet_util_pct[fname] = 100.0 - pct["Idle"]
            fleet_active_no_blk_pct[fname] = 100.0 - pct["Idle"] - pct["Blocked"]

        stops_by_mode = {
            m: sum(sk.stockout_events for sk in self.live_skus if sk.bom.mode == m)
            for m in ("CTU", "AGV", "AMM")
        }
        door_out_n, door_ret_n, door_total_h, door_peak_h, door_avg_blk_s = self.net.doorway_stats(self.horizon_s)
        door_max_blk_s = max(
            (c.max_block_s for c in self.net.cells if c.cause in ("SHUTTER_OUT", "SHUTTER_RET")),
            default=0.0,
        )

        ctu_trips_tot = sum(v.trips for v in self.ctus)
        agv_trips_tot = sum(v.trips for v in self.agvs)
        amm_trips_tot = sum(v.trips for v in self.amms)
        ctu_boxes_tot = sum(v.boxes for v in self.ctus)
        agv_boxes_tot = sum(v.boxes for v in self.agvs)
        amm_boxes_tot = sum(v.boxes for v in self.amms)

        blk_seed = _summarize_blocking(fleet_groups, self.horizon_s, float(self.cfg.n_shifts), use_sh1=False)
        if self.cfg.init_stock_mode == "zero":
            line_ready_s = {
                u: (
                    round(max((self.first_deliv_t[sk.bom.idx] if self.first_deliv_t[sk.bom.idx] is not None else self.shift_s) for sk in self.skus_by_unit[u]), 1)
                    if u in self.active_unit_set and self.skus_by_unit[u]
                    else 0.0
                )
                for u in UNITS_ORDER
            }
        else:
            line_ready_s = {u: 0.0 for u in UNITS_ORDER}
        all_lines_ready_s = max(line_ready_s.values()) if line_ready_s else 0.0
        short_skus_cnt = sum(1 for sk in self.live_skus if sk.bom.unit in self.active_unit_set and sk.stockout_events > 0)

        def _dist_stats(vals: list[float]) -> dict[str, float]:
            if not vals:
                return {"avg": 0.0, "p50": 0.0, "p95": 0.0, "max": 0.0, "n": 0}
            arr = np.asarray(vals, dtype=float)
            return {
                "avg": float(np.mean(arr)),
                "p50": float(np.percentile(arr, 50)),
                "p95": float(np.percentile(arr, 95)),
                "max": float(np.max(arr)),
                "n": int(len(vals)),
            }

        lt_stats = {m: _dist_stats(self.lead_times[m]) for m in ("CTU", "AGV", "AMM")}
        lt_by_line_stats = {
            u: {m: _dist_stats(self.lead_times_by_line[u][m]) for m in ("CTU", "AGV", "AMM")}
            for u in UNITS_ORDER
        }
        ct_stats = {m: _dist_stats(self.cycle_times[m]) for m in ("CTU", "AGV", "AMM")}

        # Exact per-trip time stage decomposition in minutes (from VehicleTracker busy_s / trips)
        stage_min_seed: dict[str, dict[str, float]] = {}
        for fname, flist in fleet_groups.items():
            trips_f = sum(v.trips for v in flist)
            boxes_f = sum(v.boxes for v in flist)
            if trips_f > 0:
                loaded_m = sum(v.busy_s["LoadedTravel"] for v in flist) / trips_f / 60.0
                empty_m = sum(v.busy_s["EmptyTravel"] for v in flist) / trips_f / 60.0
                blocked_m = sum(v.busy_s["Blocked"] for v in flist) / trips_f / 60.0
                load_m = sum(v.busy_s["LoadUnload"] for v in flist) / trips_f / 60.0
                charge_m = sum(v.busy_s["Charging"] for v in flist) / trips_f / 60.0
                batch_blk_m = sum(v.blocked_by_cause.get("AGV_BATCH_WAIT", 0.0) for v in flist) / trips_f / 60.0
                minor_blk_m = sum(v.blocked_by_cause.get("CTU_MINOR_STOP", 0.0) for v in flist) / trips_f / 60.0
                track_blk_m = max(0.0, blocked_m - batch_blk_m - minor_blk_m)
                stage_min_seed[fname] = {
                    "loaded_min": loaded_m,
                    "empty_min": empty_m,
                    "track_block_min": track_blk_m,
                    "batch_wait_min": batch_blk_m,
                    "minor_stop_min": minor_blk_m,
                    "blocked_min": blocked_m,
                    "load_unload_min": load_m,
                    "charge_min": charge_m,
                    "cycle_total_min": loaded_m + empty_m + blocked_m + load_m + charge_m,
                    "boxes_per_trip": boxes_f / trips_f,
                    "trips_per_day": trips_f / max(1, self.cfg.n_shifts),
                }
            else:
                stage_min_seed[fname] = {
                    "loaded_min": 0.0, "empty_min": 0.0, "track_block_min": 0.0,
                    "batch_wait_min": 0.0, "minor_stop_min": 0.0, "blocked_min": 0.0,
                    "load_unload_min": 0.0, "charge_min": 0.0, "cycle_total_min": 0.0,
                    "boxes_per_trip": 0.0, "trips_per_day": 0.0,
                }

        # Per-vehicle runtime management stats across all 4 fleets (ACR_1..N, CTU_1..N, AGV_1..N, AMM_1..N)
        veh_stats_seed: list[dict[str, Any]] = []
        n_sh_div = max(1, self.cfg.n_shifts)
        for fname in ("ACR", "CTU", "AGV", "AMM"):
            for v in fleet_groups[fname]:
                c_stat = _dist_stats(self.veh_trip_cycles_s[v.vid])
                tr_n = v.trips
                act_s = sum(v.busy_s[s] for s in FLEXSIM_STATES if s != "Idle")
                veh_stats_seed.append({
                    "id": v.vid,
                    "fleet": v.fleet,
                    "trips_day": round(tr_n / n_sh_div, 2),
                    "boxes_day": round(v.boxes / n_sh_div, 2),
                    "avg_batch": round(v.boxes / tr_n, 2) if tr_n > 0 else 0.0,
                    "cycle_avg_min": round(c_stat["avg"] / 60.0, 2),
                    "cycle_p95_min": round(c_stat["p95"] / 60.0, 2),
                    "cycle_max_min": round(c_stat["max"] / 60.0, 2),
                    "loaded_min": round((v.busy_s["LoadedTravel"] / tr_n) / 60.0, 2) if tr_n > 0 else 0.0,
                    "empty_min": round((v.busy_s["EmptyTravel"] / tr_n) / 60.0, 2) if tr_n > 0 else 0.0,
                    "block_min": round((v.busy_s["Blocked"] / tr_n) / 60.0, 2) if tr_n > 0 else 0.0,
                    "op_min": round((v.busy_s["LoadUnload"] / tr_n) / 60.0, 2) if tr_n > 0 else 0.0,
                    "charge_min": round((v.busy_s["Charging"] / tr_n) / 60.0, 2) if tr_n > 0 else 0.0,
                    "active_util_pct": round(act_s / self.horizon_s * 100.0, 1) if self.horizon_s > 0.0 else 0.0,
                })

        # Chronological concrete line-stop event log (seed 0 aligns directly with 3D/2D replay!)
        line_stop_log_seed: list[dict[str, Any]] = []
        if self.seed_i == 0 and self.cfg.line_wait_on_stockout:
            raw_ev: list[tuple[float, float, str, int]] = []
            for u in self.active_units:
                for t0_iv, t1_iv, c_sidx in self.line_stop_intervals[u]:
                    raw_ev.append((t0_iv, t1_iv, u, c_sidx))
            raw_ev.sort(key=lambda x: x[0])
            for t0_iv, t1_iv, u, c_sidx in raw_ev[:80]:
                sk_c = self.live_skus[c_sidx]
                sh_i = min(self.cfg.n_shifts - 1, max(0, int(t0_iv // self.shift_s)))
                line_stop_log_seed.append({
                    "day": sh_i + 1,
                    "t_start_s": round(t0_iv, 1),
                    "t_end_s": round(t1_iv, 1),
                    "dur_min": round((t1_iv - t0_iv) / 60.0, 2),
                    "unit": u,
                    "std": sk_c.bom.std,
                    "std_num": sk_c.bom.std_num,
                    "process_k": sk_c.bom.process_k,
                    "part_no": sk_c.bom.part_no,
                    "mode": sk_c.bom.mode,
                })

        line_prod_seed: dict[str, dict[str, Any]] = {}
        for u in UNITS_ORDER:
            is_act = u in self.active_unit_set
            machs = self.line_machines_shift[u] if is_act else [0] * self.cfg.n_shifts
            stops_s = self.line_stop_s_shift[u] if is_act else [0.0] * self.cfg.n_shifts
            stops_c = self.line_stop_cnt_shift[u] if is_act else [0] * self.cfg.n_shifts
            ivs = self.line_stop_intervals[u] if is_act else []
            max_one_s = max((t1 - t0 for t0, t1, _ in ivs), default=0.0)
            tot_m = sum(machs)
            tot_stop_s = sum(stops_s)
            line_prod_seed[u] = {
                "active": is_act,
                "plan_day": self.cfg.machines_per_shift if is_act else 0,
                "actual_per_shift": list(machs),
                "stoptime_s_per_shift": list(stops_s),
                "actual_5d": tot_m,
                "actual_day_avg": tot_m / max(1, self.cfg.n_shifts),
                "actual_day_min": min(machs) if machs else 0,
                "stoptime_s_5d": tot_stop_s,
                "stoptime_s_day_avg": tot_stop_s / max(1, self.cfg.n_shifts),
                "stop_events_5d": sum(stops_c),
                "max_single_stop_s": max_one_s,
            }

        # Station-cell blocking breakdown (minutes/day vehicles waited behind each line aisle cell)
        station_blk_seed: dict[str, float] = {}
        seen_cids: set[int] = set()
        for (u, sn), cid in self.net.station_cid.items():
            if cid in seen_cids or u not in self.active_unit_set:
                continue
            seen_cids.add(cid)
            cell = self.net.cells[cid]
            if cell.total_block_s > 0.0:
                sn_lo = min(sn, 21 - sn)
                sn_hi = 21 - sn_lo
                station_blk_seed[f"{u}|K{sn_lo}/K{sn_hi}"] = (cell.total_block_s / max(1, self.cfg.n_shifts)) / 60.0

        sku_stop_s_seed: dict[int, float] = {}
        sku_stop_cnt_seed: dict[int, int] = {}
        for sk in self.live_skus:
            if sk.bom.unit not in self.active_unit_set:
                continue
            s_val = sk.line_stop_s if self.cfg.line_wait_on_stockout else sk.stockout_s
            c_val = sk.line_stop_events if self.cfg.line_wait_on_stockout else sk.stockout_events
            if s_val > 0.0 or c_val > 0:
                sku_stop_s_seed[sk.bom.idx] = s_val
                sku_stop_cnt_seed[sk.bom.idx] = c_val

        seed_metric = {
            "fleet_util_pct": fleet_util_pct,
            "fleet_active_no_blk_pct": fleet_active_no_blk_pct,
            "fleet_states_pct": fleet_states_pct,
            "blocked_summary": blk_seed,
            "max_state_err_s": max_state_err_s,
            "stops_ctu": stops_by_mode["CTU"],
            "stops_agv": stops_by_mode["AGV"],
            "stops_amm": stops_by_mode["AMM"],
            "stops_total": sum(stops_by_mode.values()),
            "day1_stops": self.day1_stops_total,
            "day2to5_stops": self.day2to5_stops_total,
            "short_skus_cnt": short_skus_cnt,
            "line_ready_s": line_ready_s,
            "all_lines_ready_s": all_lines_ready_s,
            "day1_missed_machines": dict(self.day1_line_blocked_ticks),
            "any_stop": 1 if sum(stops_by_mode.values()) > 0 else 0,
            "first_stop_s": self.first_stop_s,
            "ctu_trips_h": ctu_trips_tot / (self.horizon_s / 3600.0),
            "agv_trips_h": agv_trips_tot / (self.horizon_s / 3600.0),
            "amm_trips_h": amm_trips_tot / (self.horizon_s / 3600.0),
            "ctu_avg_batch": ctu_boxes_tot / max(1, ctu_trips_tot),
            "agv_avg_batch": agv_boxes_tot / max(1, agv_trips_tot),
            "amm_avg_batch": amm_boxes_tot / max(1, amm_trips_tot),
            "ctu_p95_lt_s": lt_stats["CTU"]["p95"],
            "ctu_avg_lt_s": lt_stats["CTU"]["avg"],
            "agv_p95_lt_s": lt_stats["AGV"]["p95"],
            "amm_p95_lt_s": lt_stats["AMM"]["p95"],
            "lt_stats_s": lt_stats,
            "lt_by_line_stats_s": lt_by_line_stats,
            "ct_stats_s": ct_stats,
            "stage_min_seed": stage_min_seed,
            "vehicle_stats_seed": veh_stats_seed,
            "amm_cross_corridor_violations": self.amm_cross_corridor_violations,
            "agv_cross_corridor_violations": self.agv_cross_corridor_violations,
            "line_stop_log_seed": line_stop_log_seed,
            "line_prod_seed": line_prod_seed,
            "station_blk_seed": station_blk_seed,
            "sku_stop_s_seed": sku_stop_s_seed,
            "sku_stop_cnt_seed": sku_stop_cnt_seed,
            "ctu_breakdowns_shift": sum(v.breakdowns for v in self.ctus) / self.cfg.n_shifts,
            "inbound_per_shift": self.inbound_completed / self.cfg.n_shifts,
            "hancon_per_shift": self.hancon_supplied / self.cfg.n_shifts,
            "hancon_rack_min": self.hancon_rack_min,
            "hancon_baffa_shift": self.hancon_baffa_recycled / self.cfg.n_shifts,
            "hancon_sorted_p_shift": self.hancon_sorted_full["P"] / self.cfg.n_shifts,
            "hancon_sorted_s_shift": self.hancon_sorted_full["S"] / self.cfg.n_shifts,
            "door_passages_h": door_total_h,
            "door_peak_h": door_peak_h,
            "door_headway_avg_s": 3600.0 / door_total_h if door_total_h > 0 else 0.0,
            "door_avg_block_s": door_avg_blk_s,
            "door_max_block_s": door_max_blk_s,
            "pre_dispatches_per_day": self.pre_dispatches_in_breaks / self.cfg.n_shifts,
            "conv_out_peak": self.conv_out_peak,
            "conv_pt1_peak": self.conv_pt1_peak,
            "conv_out_full_events_shift": self.conv_out_full_events / self.cfg.n_shifts,
            "conv_out_block_min_shift": (self.conv_out_block_s / self.cfg.n_shifts) / 60.0,
        }

        exported_trace: dict[str, Any] | None = None
        if self.rec_h > 0.0:
            veh_traces = []
            for fname in ("ACR", "CTU", "AGV", "AMM"):
                for v in fleet_groups[fname]:
                    sh1_totals = {s: 0.0 for s in FLEXSIM_STATES}
                    for seg_item in v.trace:
                        sh1_totals[FLEXSIM_STATES[seg_item[2]]] += seg_item[1] - seg_item[0]
                    act1 = sum(sh1_totals[s] for s in FLEXSIM_STATES if s != "Idle")
                    sh1_totals["Idle"] = max(0.0, self.rec_h - act1)
                    veh_traces.append({
                        "id": v.vid,
                        "fleet": v.fleet,
                        "home": list(v.home_xy),
                        "pct": {s: round(sh1_totals[s] / self.rec_h * 100.0, 1) for s in FLEXSIM_STATES},
                        "util": round(act1 / self.rec_h * 100.0, 1),
                        "segs": v.exported_segs(),
                    })
            sh1_blk = _summarize_blocking(fleet_groups, self.rec_h, float(self.cfg.n_shifts), use_sh1=True)
            exported_trace = {
                "label": self.cfg.label,
                "horizon_s": self.rec_h,
                "n_shifts": self.cfg.n_shifts,
                "shift_s": self.shift_s,
                "machines_per_shift": self.cfg.machines_per_shift,
                "takt_s": self.cfg.takt_s,
                "calendar": self.cal.to_payload(),
                "init_stock_mode": self.cfg.init_stock_mode,
                "rack_policy": "rigid_3_2" if self.cfg.rigid_buffers else self.cfg.rack_policy,
                "pull_trigger_mode": self.cfg.pull_trigger_mode,
                "active_units": list(self.active_units),
                "fuser_only": self.fuser_only,
                "line_wait_on_stockout": self.cfg.line_wait_on_stockout,
                "line_stops": {
                    u: [
                        [int(round(t0 * 10.0)), int(round(min(t1, self.rec_h) * 10.0)), cid]
                        for (t0, t1, cid) in self.line_stop_intervals[u]
                        if t0 <= self.rec_h
                    ]
                    for u in self.active_units
                },
                "line_production": {
                    u: {
                        "plan_day": self.cfg.machines_per_shift,
                        "actual_per_shift": list(self.line_machines_shift[u]),
                        "stoptime_s_per_shift": [round(x, 1) for x in self.line_stop_s_shift[u]],
                        "stop_events_per_shift": list(self.line_stop_cnt_shift[u]),
                    }
                    for u in self.active_units
                },
                "startup": {
                    "line_ready_s": line_ready_s,
                    "all_lines_ready_s": round(all_lines_ready_s, 1),
                    "day1_missed_machines": dict(self.day1_line_blocked_ticks),
                    "day1_stops": self.day1_stops_total,
                    "day2to5_stops": self.day2to5_stops_total,
                    "short_skus_cnt": short_skus_cnt,
                },
                "pre_dispatches_per_day": round(self.pre_dispatches_in_breaks / self.cfg.n_shifts, 1),
                "fleet_counts": {"ACR": self.cfg.n_acr, "CTU": self.cfg.n_ctu, "AGV": self.cfg.n_agv, "AMM": self.cfg.n_amm},
                "first_stop_s": round(self.first_stop_s, 1) if self.first_stop_s is not None and self.first_stop_s <= self.rec_h else None,
                "first_stop_info": self.first_stop_info if self.first_stop_s is not None and self.first_stop_s <= self.rec_h else "",
                "stockouts": self.stockout_events_log,
                "door_passages_h": round(door_total_h, 1),
                "door_peak_h": round(door_peak_h, 1),
                "blocked_summary": sh1_blk,
                "vehicles": veh_traces,
                "vehicle_stats": veh_stats_seed,
                "formula_params": {
                    "ctu_speed_m_per_min": (
                        self.cfg.ctu_speed_m_per_min
                        if self.cfg.ctu_use_excel_speed
                        else round(self.cfg.ctu_speed_straight_m_s * 60.0, 2)
                    ),
                    "speed_m_per_min": dr.SPEED_M_PER_MIN,
                    "agv_instant_batch": self.cfg.agv_instant_batch,
                    "agv_lookahead_takts": self.cfg.agv_lookahead_takts,
                    "agv_different_process_only": self.cfg.agv_different_process_only,
                    "amm_max_batch": self.cfg.amm_max_batch,
                    "amm_proactive_batch": self.cfg.amm_proactive_batch,
                    "conv_s": self.cfg.conv_total_s,
                    "ctu_avail": self.cfg.ctu_availability,
                    "fault_sku_delay_takts": {str(k): float(v) for k, v in self.cfg.fault_sku_delay_takts},
                },
                "inv": {
                    "sku_cfg": self.inv_sku_cfg,
                    "orders": self.inv_orders,
                    "dispatches": self.inv_dispatches,
                    "deliveries": self.inv_deliveries,
                    "deliveries_detail": self.inv_deliveries_detail,
                    "prestages": self.inv_prestages,
                    "stockouts": self.inv_stockouts,
                },
                "conv_items": self.conv_items,
                "v_swaps": self.v_swaps,
                "op_swaps": self.op_swaps,
            }
        return seed_metric, exported_trace

    def run(self) -> tuple[dict[str, Any], dict[str, Any] | None]:
        self._seed_initial_orders()
        self._run_event_loop()
        return self._finalize_seed_outputs()


def _build_root_cause_diagnostics(
    skus_bom: list[BomSku],
    last_sim: _SeedSimulator,
    seed_metrics: list[dict[str, Any]],
    cfg: SimConfig,
) -> dict[str, Any]:
    """Build Meeting 2026-12-17 Row-13 root-cause tables: top stopping SKUs/K-stations & top aisle-blocking stations."""
    n_seeds = max(1, len(seed_metrics))
    n_shifts = max(1, cfg.n_shifts)
    active_set = set(cfg.active_units)

    # Current CTU+AGV and AMM box counts per (unit, std) for workstation capacity check (Ave 2/9 · Max 3/10)
    st_boxes_map: dict[tuple[str, str], int] = {}
    st_amm_map: dict[tuple[str, str], int] = {}
    st_mode_boxes_day: dict[tuple[str, int, str], float] = {}
    st_top_agv_part: dict[tuple[str, int], tuple[float, str, str]] = {}
    for sk in last_sim.live_skus:
        b = sk.bom
        if b.unit not in active_set:
            continue
        if b.mode in ("CTU", "AGV"):
            st_boxes_map[(b.unit, b.std)] = st_boxes_map.get((b.unit, b.std), 0) + sk.max_boxes
        else:
            st_amm_map[(b.unit, b.std)] = st_amm_map.get((b.unit, b.std), 0) + sk.max_boxes
        sn_lo = min(b.std_num, 21 - b.std_num)
        st_mode_boxes_day[(b.unit, sn_lo, b.mode)] = st_mode_boxes_day.get((b.unit, sn_lo, b.mode), 0.0) + b.boxes_day
        if b.mode == "AGV":
            prev = st_top_agv_part.get((b.unit, sn_lo))
            if prev is None or b.boxes_day > prev[0]:
                st_top_agv_part[(b.unit, sn_lo)] = (b.boxes_day, b.part_no, b.process_k)

    # Aggregate stop seconds & events per SKU across seeds
    sku_s_sum: dict[int, float] = {}
    sku_cnt_sum: dict[int, float] = {}
    for sm in seed_metrics:
        for sidx, sv in sm["sku_stop_s_seed"].items():
            sku_s_sum[sidx] = sku_s_sum.get(sidx, 0.0) + sv
        for sidx, cv in sm["sku_stop_cnt_seed"].items():
            sku_cnt_sum[sidx] = sku_cnt_sum.get(sidx, 0.0) + cv

    top_stop_skus: list[dict[str, Any]] = []
    for sidx, tot_s in sorted(sku_s_sum.items(), key=lambda kv: -kv[1]):
        if tot_s <= 1e-6:
            continue
        sk = last_sim.live_skus[sidx]
        b = sk.bom
        st_b = st_boxes_map.get((b.unit, b.std), sk.max_boxes if b.mode != "AMM" else 0)
        st_amm = st_amm_map.get((b.unit, b.std), sk.max_boxes if b.mode == "AMM" else 0)
        rear_cap_ave = dr.STATION_NON_CELLCON_AVE  # 9
        rear_cap_max = dr.STATION_NON_CELLCON_MAX  # 10
        cellcon_ave = dr.STATION_CELLCON_AVE       # 2
        cellcon_max = dr.STATION_CELLCON_MAX       # 3
        mean_5d_min = (tot_s / n_seeds) / 60.0
        mean_day_min = mean_5d_min / n_shifts
        spare_base = max(0, rear_cap_ave - st_b)
        spare_cap11 = max(0, rear_cap_max - st_b)
        spare_amm = max(0, cellcon_max - st_amm)
        cur_L = int(sk.max_boxes)
        max_b_cap11 = (cur_L + spare_amm) if b.mode == "AMM" else (cur_L + spare_cap11)
        go_m = b.ctu_go_m if b.mode == "CTU" else (b.agv_go_m if b.mode == "AGV" else b.amm_go_m)
        top_stop_skus.append({
            "part_no": b.part_no,
            "part_name": b.part_name,
            "unit": b.unit,
            "std": b.std,
            "std_num": int(b.std_num),
            "process_k": b.process_k,
            "mode": b.mode,
            "stop_min_day": round(mean_day_min, 2),
            "stop_min_5d": round(mean_5d_min, 2),
            "stop_events_5d": round(sku_cnt_sum.get(sidx, 0.0) / n_seeds, 1),
            "cur_boxes_col_L": cur_L,
            "rop_parts": round(sk.rop_parts, 1),
            "usage": round(b.usage, 2),
            "qty_box": round(b.qty_box, 1),
            "go_m": round(go_m, 1),
            "station_ctu_agv_boxes": int(st_b),
            "station_amm_boxes": int(st_amm),
            "rear_cap_ave": rear_cap_ave,
            "rear_cap_max": rear_cap_max,
            "rear_cap_base": rear_cap_ave,
            "rear_cap_upgraded": rear_cap_max,
            "cellcon_ave": cellcon_ave,
            "cellcon_max": cellcon_max,
            "spare_slots_base": spare_base,
            "spare_slots_upgraded": spare_cap11,
            "max_boxes_cap11": int(max_b_cap11),
            "max_boxes_cap10": int(max_b_cap11),
            "max_boxes_base10": int(max_b_cap11),
            "max_boxes_up12": int(max_b_cap11),
            "can_add_box": (b.mode == "AMM" and st_amm < cellcon_max) or (b.mode != "AMM" and st_b < rear_cap_max),
            "sec_per_box": round(b.sec_per_box, 1),
            "boxes_day": round(b.boxes_day, 2),
        })

    # Aggregate corridor aisle-cell blocking across seeds
    st_blk_sum: dict[str, float] = {}
    for sm in seed_metrics:
        for k_pair, bmin in sm["station_blk_seed"].items():
            st_blk_sum[k_pair] = st_blk_sum.get(k_pair, 0.0) + bmin
    top_blocking_stations: list[dict[str, Any]] = []
    for k_pair, tot_min in sorted(st_blk_sum.items(), key=lambda kv: -kv[1])[:12]:
        u, pair_lbl = k_pair.split("|", 1)
        sn_lo = int(pair_lbl.split("/")[0].lstrip("K"))
        hot_agv = st_top_agv_part.get((u, sn_lo))
        top_blocking_stations.append({
            "unit": u,
            "pair_k": pair_lbl,
            "block_min_day": round(tot_min / n_seeds, 1),
            "agv_boxes_day": round(st_mode_boxes_day.get((u, sn_lo, "AGV"), 0.0), 1),
            "ctu_boxes_day": round(st_mode_boxes_day.get((u, sn_lo, "CTU"), 0.0), 1),
            "amm_boxes_day": round(st_mode_boxes_day.get((u, sn_lo, "AMM"), 0.0), 1),
            "hot_agv_part": hot_agv[1] if hot_agv else "",
            "hot_agv_k": hot_agv[2] if hot_agv else "",
            "hot_agv_boxes_day": round(hot_agv[0], 1) if hot_agv else 0.0,
        })

    all_fault_part_nos = [
        last_sim.live_skus[sidx].bom.part_no
        for sidx, tot_s in sorted(sku_s_sum.items(), key=lambda kv: -kv[1])
        if tot_s > 1e-6
    ]
    return {
        "top_stop_skus": top_stop_skus,
        "all_fault_part_nos": all_fault_part_nos,
        "total_fault_sku_count": len(all_fault_part_nos),
        "top_blocking_stations": top_blocking_stations,
        "line_stop_log": seed_metrics[0].get("line_stop_log_seed", []) if seed_metrics else [],
    }


def run_integrated_scenario(
    skus_bom: list[BomSku],
    cfg: SimConfig,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Run integrated 4-fleet DES on 2.0 m ControlPoint network across all seeds."""
    shared = _prepare_scenario_shared(skus_bom, cfg)
    seed_metrics: list[dict[str, Any]] = []
    exported_trace: dict[str, Any] | None = None
    stop_counter_by_mode: dict[str, Counter[str]] = {'CTU': Counter(), 'AGV': Counter(), 'AMM': Counter()}
    key_buffers: dict[str, int] = {}
    last_sim: _SeedSimulator | None = None

    for seed_i, seed in enumerate(cfg.seeds):
        sim = _SeedSimulator(skus_bom, cfg, shared, seed_i, seed, stop_counter_by_mode, key_buffers)
        metric, trace_out = sim.run()
        seed_metrics.append(metric)
        last_sim = sim
        if trace_out is not None:
            exported_trace = trace_out
    assert last_sim is not None

    def avg(key: str) -> float:
        return float(np.mean([m[key] for m in seed_metrics]))

    mean_states = {
        fn: {
            s: round(float(np.mean([m["fleet_states_pct"][fn][s] for m in seed_metrics])), 2)
            for s in FLEXSIM_STATES
        }
        for fn in ("ACR", "CTU", "AGV", "AMM")
    }
    mean_blk_fleet = {
        fn: {
            "n_veh": seed_metrics[0]["blocked_summary"]["by_fleet"][fn]["n_veh"],
            "total_pct": round(float(np.mean([m["blocked_summary"]["by_fleet"][fn]["total_pct"] for m in seed_metrics])), 2),
            "total_min_per_shift": round(float(np.mean([m["blocked_summary"]["by_fleet"][fn]["total_min_per_shift"] for m in seed_metrics])), 1),
            "track_pct": round(float(np.mean([m["blocked_summary"]["by_fleet"][fn]["track_pct"] for m in seed_metrics])), 2),
            "track_min_per_shift": round(float(np.mean([m["blocked_summary"]["by_fleet"][fn]["track_min_per_shift"] for m in seed_metrics])), 1),
            "batch_wait_pct": round(float(np.mean([m["blocked_summary"]["by_fleet"][fn]["batch_wait_pct"] for m in seed_metrics])), 2),
            "batch_wait_min_per_shift": round(float(np.mean([m["blocked_summary"]["by_fleet"][fn]["batch_wait_min_per_shift"] for m in seed_metrics])), 1),
            "minor_stop_pct": round(float(np.mean([m["blocked_summary"]["by_fleet"][fn]["minor_stop_pct"] for m in seed_metrics])), 2),
            "minor_stop_min_per_shift": round(float(np.mean([m["blocked_summary"]["by_fleet"][fn]["minor_stop_min_per_shift"] for m in seed_metrics])), 1),
        }
        for fn in ("ACR", "CTU", "AGV", "AMM")
    }
    mean_blk_seg = {
        ckey: {
            "total_s_per_shift": round(float(np.mean([m["blocked_summary"]["by_segment"][ckey]["total_s_per_shift"] for m in seed_metrics])), 1),
            "total_min_per_shift": round(float(np.mean([m["blocked_summary"]["by_segment"][ckey]["total_min_per_shift"] for m in seed_metrics])), 1),
            "share_of_blocked_pct": round(float(np.mean([m["blocked_summary"]["by_segment"][ckey]["share_of_blocked_pct"] for m in seed_metrics])), 1),
            "by_fleet_min_per_shift": {
                fn: round(float(np.mean([m["blocked_summary"]["by_segment"][ckey]["by_fleet_min_per_shift"][fn] for m in seed_metrics])), 1)
                for fn in ("ACR", "CTU", "AGV", "AMM")
            },
        }
        for ckey in ALL_BLOCK_CAUSES
    }
    # Aggregate per-vehicle runtime stats across seeds by vehicle ID (preserving fleet order)
    veh_stats_agg: list[dict[str, Any]] = []
    if seed_metrics and seed_metrics[0].get("vehicle_stats_seed"):
        by_vid: dict[str, list[dict[str, Any]]] = {}
        vid_order: list[str] = []
        for sm in seed_metrics:
            for row in sm["vehicle_stats_seed"]:
                vid_k = row["id"]
                if vid_k not in by_vid:
                    by_vid[vid_k] = []
                    vid_order.append(vid_k)
                by_vid[vid_k].append(row)
        for vid_k in vid_order:
            rows_v = by_vid[vid_k]
            veh_stats_agg.append({
                "id": vid_k,
                "fleet": rows_v[0]["fleet"],
                "trips_day": round(float(np.mean([r["trips_day"] for r in rows_v])), 2),
                "boxes_day": round(float(np.mean([r["boxes_day"] for r in rows_v])), 2),
                "avg_batch": round(float(np.mean([r["avg_batch"] for r in rows_v])), 2),
                "cycle_avg_min": round(float(np.mean([r["cycle_avg_min"] for r in rows_v])), 2),
                "cycle_p95_min": round(float(np.mean([r["cycle_p95_min"] for r in rows_v])), 2),
                "cycle_max_min": round(float(np.max([r["cycle_max_min"] for r in rows_v])), 2),
                "loaded_min": round(float(np.mean([r["loaded_min"] for r in rows_v])), 2),
                "empty_min": round(float(np.mean([r["empty_min"] for r in rows_v])), 2),
                "block_min": round(float(np.mean([r["block_min"] for r in rows_v])), 2),
                "op_min": round(float(np.mean([r["op_min"] for r in rows_v])), 2),
                "charge_min": round(float(np.mean([r["charge_min"] for r in rows_v])), 2),
                "active_util_pct": round(float(np.mean([r["active_util_pct"] for r in rows_v])), 1),
            })

    amm_cross_viol_total = int(sum(m["amm_cross_corridor_violations"] for m in seed_metrics))
    agv_cross_viol_total = int(sum(m["agv_cross_corridor_violations"] for m in seed_metrics))

    summary = {
        "label": cfg.label,
        "fleet": {"ACR": cfg.n_acr, "CTU": cfg.n_ctu, "AGV": cfg.n_agv, "AMM": cfg.n_amm},
        "total_vehicles": cfg.n_acr + cfg.n_ctu + cfg.n_agv + cfg.n_amm,
        "agv_capex_usd": cfg.n_agv * 8857,
        "params": {
            "inbound_boxes_shift": cfg.inbound_boxes_per_shift,
            "inbound_pattern": cfg.inbound_pattern,
            "acr_block_split": list(cfg.acr_block_split) if cfg.acr_block_split else None,
            "include_hancon_supply": cfg.include_hancon_supply,
            "hancon_rack_capacity": cfg.hancon_rack_capacity,
            "conv_total_s": cfg.conv_total_s,
            "conv_out_capacity": cfg.conv_out_capacity,
            "agv_instant_batch": cfg.agv_instant_batch,
            "agv_lookahead_takts": cfg.agv_lookahead_takts,
            "agv_strict_window": cfg.agv_strict_window,
            "agv_different_process_only": cfg.agv_different_process_only,
            "agv_separate_under_table": cfg.agv_separate_under_table,
            "agv_xyz_dwell_s": cfg.agv_xyz_dwell_s,
            "agv_rt_delta_m": cfg.agv_rt_delta_m,
            "ctu_availability": cfg.ctu_availability,
            "ctu_charge_s": cfg.ctu_charge_s,
            "ctu_speed_m_per_min": cfg.ctu_speed_m_per_min,
            "ctu_use_excel_speed": cfg.ctu_use_excel_speed,
            "amm_max_batch": cfg.amm_max_batch,
            "amm_proactive_batch": cfg.amm_proactive_batch,
            "amm_lid_per_stop": cfg.amm_lid_per_stop,
            "amm_open_lid_s": cfg.amm_open_lid_s,
            "amm_wh_load_per_box_s": cfg.amm_wh_load_per_box_s,
            "enable_blocking": cfg.enable_blocking,
            "rigid_buffers": cfg.rigid_buffers or cfg.rack_policy == "rigid_3_2",
            "rack_policy": "rigid_3_2" if cfg.rigid_buffers else cfg.rack_policy,
            "pull_trigger_mode": cfg.pull_trigger_mode,
            "init_stock_mode": cfg.init_stock_mode,
            "enable_calendar": cfg.enable_calendar,
            "lunch_mode": cfg.lunch_mode if cfg.enable_calendar else "none",
            "active_units": list(cfg.active_units),
            "fuser_only_short_return": bool(cfg.fuser_only_short_return or (len(cfg.active_units) == 1 and cfg.active_units[0] == "FUSER")),
            "line_wait_on_stockout": cfg.line_wait_on_stockout,
            "hot_sku_extra_boxes": [list(x) for x in cfg.hot_sku_extra_boxes],
            "agv_bypass_line_lock": cfg.agv_bypass_line_lock,
            "morning_prestage_extra_boxes": [list(x) for x in cfg.morning_prestage_extra_boxes],
            "fault_sku_delay_takts": [list(x) for x in cfg.fault_sku_delay_takts],
        },
        "util_pct": {fn: round(float(np.mean([m["fleet_util_pct"][fn] for m in seed_metrics])), 1) for fn in ("ACR", "CTU", "AGV", "AMM")},
        "active_no_block_pct": {fn: round(float(np.mean([m["fleet_active_no_blk_pct"][fn] for m in seed_metrics])), 1) for fn in ("ACR", "CTU", "AGV", "AMM")},
        "states_pct": mean_states,
        "blocked_by_fleet": mean_blk_fleet,
        "blocked_by_segment": mean_blk_seg,
        "trips_h": {"CTU": round(avg("ctu_trips_h"), 2), "AGV": round(avg("agv_trips_h"), 2), "AMM": round(avg("amm_trips_h"), 2)},
        "avg_batch": {"CTU": round(avg("ctu_avg_batch"), 2), "AGV": round(avg("agv_avg_batch"), 2), "AMM": round(avg("amm_avg_batch"), 2)},
        "lead_time_s": {
            "CTU_avg": round(avg("ctu_avg_lt_s"), 1),
            "CTU_p95": round(avg("ctu_p95_lt_s"), 1),
            "AGV_p95": round(avg("agv_p95_lt_s"), 1),
            "AMM_p95": round(avg("amm_p95_lt_s"), 1),
        },
        "delivery_time_min": {
            m: {
                "lead_avg_min": round(float(np.mean([sm["lt_stats_s"][m]["avg"] for sm in seed_metrics])) / 60.0, 2),
                "lead_p50_min": round(float(np.mean([sm["lt_stats_s"][m]["p50"] for sm in seed_metrics])) / 60.0, 2),
                "lead_p95_min": round(float(np.mean([sm["lt_stats_s"][m]["p95"] for sm in seed_metrics])) / 60.0, 2),
                "lead_max_min": round(float(np.max([sm["lt_stats_s"][m]["max"] for sm in seed_metrics])) / 60.0, 2),
                "cycle_avg_min": round(float(np.mean([sm["ct_stats_s"][m]["avg"] for sm in seed_metrics])) / 60.0, 2),
                "cycle_p95_min": round(float(np.mean([sm["ct_stats_s"][m]["p95"] for sm in seed_metrics])) / 60.0, 2),
                "cycle_max_min": round(float(np.max([sm["ct_stats_s"][m]["max"] for sm in seed_metrics])) / 60.0, 2),
            }
            for m in ("CTU", "AGV", "AMM")
        },
        "delivery_time_by_line_min": {
            u: {
                m: {
                    "lead_avg_min": round(float(np.mean([sm["lt_by_line_stats_s"][u][m]["avg"] for sm in seed_metrics])) / 60.0, 2),
                    "lead_p50_min": round(float(np.mean([sm["lt_by_line_stats_s"][u][m]["p50"] for sm in seed_metrics])) / 60.0, 2),
                    "lead_p95_min": round(float(np.mean([sm["lt_by_line_stats_s"][u][m]["p95"] for sm in seed_metrics])) / 60.0, 2),
                    "lead_max_min": round(float(np.max([sm["lt_by_line_stats_s"][u][m]["max"] for sm in seed_metrics])) / 60.0, 2),
                    "n": int(round(float(np.mean([sm["lt_by_line_stats_s"][u][m]["n"] for sm in seed_metrics])))),
                }
                for m in ("CTU", "AGV", "AMM")
            }
            for u in UNITS_ORDER
        },
        "delivery_stage_min": {
            fn: {
                k: round(float(np.mean([sm["stage_min_seed"][fn][k] for sm in seed_metrics])), 2)
                for k in (
                    "loaded_min", "empty_min", "track_block_min", "batch_wait_min",
                    "minor_stop_min", "blocked_min", "load_unload_min", "charge_min",
                    "cycle_total_min", "boxes_per_trip", "trips_per_day",
                )
            }
            for fn in ("ACR", "CTU", "AGV", "AMM")
        },
        "vehicle_stats": veh_stats_agg,
        "line_production": {
            u: {
                "active": bool(seed_metrics[0]["line_prod_seed"][u]["active"]),
                "plan_day": int(seed_metrics[0]["line_prod_seed"][u]["plan_day"]),
                "plan_5d": int(seed_metrics[0]["line_prod_seed"][u]["plan_day"]) * cfg.n_shifts,
                "actual_day_mean": round(float(np.mean([sm["line_prod_seed"][u]["actual_day_avg"] for sm in seed_metrics])), 2),
                "actual_day_min": int(min(sm["line_prod_seed"][u]["actual_day_min"] for sm in seed_metrics)),
                "actual_per_day_mean": [
                    round(float(np.mean([sm["line_prod_seed"][u]["actual_per_shift"][sh] for sm in seed_metrics])), 1)
                    for sh in range(cfg.n_shifts)
                ],
                "stoptime_min_per_day_mean": [
                    round(float(np.mean([sm["line_prod_seed"][u]["stoptime_s_per_shift"][sh] for sm in seed_metrics])) / 60.0, 2)
                    for sh in range(cfg.n_shifts)
                ],
                "actual_5d_mean": round(float(np.mean([sm["line_prod_seed"][u]["actual_5d"] for sm in seed_metrics])), 1),
                "missed_day_mean": round(
                    max(0.0, float(seed_metrics[0]["line_prod_seed"][u]["plan_day"]) - float(np.mean([sm["line_prod_seed"][u]["actual_day_avg"] for sm in seed_metrics]))),
                    2,
                ),
                "stoptime_min_day_mean": round(float(np.mean([sm["line_prod_seed"][u]["stoptime_s_day_avg"] for sm in seed_metrics])) / 60.0, 2),
                "stoptime_min_5d_mean": round(float(np.mean([sm["line_prod_seed"][u]["stoptime_s_5d"] for sm in seed_metrics])) / 60.0, 1),
                "stop_events_day_mean": round(float(np.mean([sm["line_prod_seed"][u]["stop_events_5d"] for sm in seed_metrics])) / max(1, cfg.n_shifts), 2),
                "avg_single_stop_min": round(
                    (float(np.mean([sm["line_prod_seed"][u]["stoptime_s_day_avg"] for sm in seed_metrics])) / 60.0)
                    / max(1e-6, float(np.mean([sm["line_prod_seed"][u]["stop_events_5d"] for sm in seed_metrics])) / max(1, cfg.n_shifts)),
                    2,
                ) if float(np.mean([sm["line_prod_seed"][u]["stop_events_5d"] for sm in seed_metrics])) > 0 else 0.0,
                "max_single_stop_min": round(float(np.max([sm["line_prod_seed"][u]["max_single_stop_s"] for sm in seed_metrics])) / 60.0, 2),
            }
            for u in UNITS_ORDER
        },
        "stops": {
            "mean_total": round(avg("stops_total"), 1),
            "mean_ctu": round(avg("stops_ctu"), 1),
            "mean_agv": round(avg("stops_agv"), 1),
            "mean_amm": round(avg("stops_amm"), 1),
            "seeds_with_stop": sum(m["any_stop"] for m in seed_metrics),
            "n_seeds": len(cfg.seeds),
            "earliest_stop_s": round(min((m["first_stop_s"] for m in seed_metrics if m["first_stop_s"] is not None), default=-1.0), 1),
            "top_skus": {m: stop_counter_by_mode[m].most_common(3) for m in ("CTU", "AGV", "AMM")},
        },
        "doorway": {
            "passages_per_h": round(avg("door_passages_h"), 1),
            "peak_passages_per_h": round(avg("door_peak_h"), 1),
            "avg_headway_s": round(avg("door_headway_avg_s"), 1),
            "avg_block_s": round(avg("door_avg_block_s"), 2),
            "max_block_s": round(float(np.max([m["door_max_block_s"] for m in seed_metrics])), 2),
        },
        "aux": {
            "ctu_breakdowns_per_shift": round(avg("ctu_breakdowns_shift"), 2),
            "inbound_done_per_shift": round(avg("inbound_per_shift"), 1),
            "hancon_supplied_per_shift": round(avg("hancon_per_shift"), 2),
            "hancon_rack_min_boxes": int(min(m["hancon_rack_min"] for m in seed_metrics)),
            "hancon_baffa_recycled_per_shift": round(avg("hancon_baffa_shift"), 2),
            "hancon_sorted_p_per_shift": round(avg("hancon_sorted_p_shift"), 2),
            "hancon_sorted_s_per_shift": round(avg("hancon_sorted_s_shift"), 2),
            "pre_dispatches_per_day": round(avg("pre_dispatches_per_day"), 1),
            "conveyor": {
                "out_capacity": cfg.conv_out_capacity,
                "out_peak_boxes": int(max(m["conv_out_peak"] for m in seed_metrics)),
                "pt1_peak_boxes": int(max(m["conv_pt1_peak"] for m in seed_metrics)),
                "out_full_events_shift": round(avg("conv_out_full_events_shift"), 2),
                "out_block_min_shift": round(avg("conv_out_block_min_shift"), 2),
            },
            "startup": {
                "line_ready_s": {
                    u: round(float(np.mean([m["line_ready_s"][u] for m in seed_metrics])), 1)
                    for u in UNITS_ORDER
                },
                "all_lines_ready_s": round(avg("all_lines_ready_s"), 1),
                "day1_missed_machines": {
                    u: round(float(np.mean([m["day1_missed_machines"][u] for m in seed_metrics])), 1)
                    for u in UNITS_ORDER
                },
                "day1_stops": round(avg("day1_stops"), 1),
                "day2to5_stops": round(avg("day2to5_stops"), 1),
                "short_skus_cnt": round(avg("short_skus_cnt"), 1),
            },
            "key_buffers": key_buffers,
            "amm_cross_corridor_violations": amm_cross_viol_total,
            "agv_cross_corridor_violations": agv_cross_viol_total,
            "root_cause": _build_root_cause_diagnostics(skus_bom, last_sim, seed_metrics, cfg),
        },
        "invariants": {
            "max_state_error_s": round(float(np.max([m["max_state_err_s"] for m in seed_metrics])), 6),
            "max_batch_seen": last_sim.max_batch_seen,
            "agv_same_process_violations": last_sim.agv_same_process_violations,
            "agv_under_table_stops": last_sim.agv_under_table_stops,
            "agv_sequence_violations": last_sim.agv_sequence_violations,
            "amm_sequence_violations": last_sim.amm_sequence_violations,
            "agv_cross_corridor_violations": agv_cross_viol_total,
            "amm_cross_corridor_violations": amm_cross_viol_total,
            "amm_lower_tray_used": last_sim.amm_lower_tray_used,
        },
    }
    return summary, exported_trace
