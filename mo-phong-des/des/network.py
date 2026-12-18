"""FlexSim-style 2.0 m ControlPoint spatial block network and sequential FIFO depot managers."""

from __future__ import annotations

import math
from collections import deque
from typing import Any

from des.config import LINE_CAUSE_SET
from des.geometry import (
    AGV_CHARGE_XY,
    AGV_DEPOT_BAY_XS,
    AGV_DEPOT_COLS,
    AGV_DEPOT_EN_X,
    AGV_DEPOT_EX_X,
    AGV_DEPOT_ROWS,
    AGV_DEPOT_ZS,
    AMM_CHARGE_XY,
    AMM_DEPOT_BAY_ZS,
    AMM_DEPOT_COLS,
    AMM_DEPOT_EN_Z,
    AMM_DEPOT_EX_Z,
    AMM_DEPOT_ROWS,
    AMM_DEPOT_X,
    AMM_SORTER_DROP_XY,
    AMM_SORTER_IN_XY,
    AMS_APRON_FEED_Z_B2,
    AMS_APRON_FEED_Z_B3,
    AMS_EAST_HWY_X,
    AMS_HOME_SLOTS,
    AMS_HOME_Z2_B2,
    AMS_HOME_Z2_B3,
    AMS_HOME_Z_B2,
    AMS_HOME_Z_B3,
    AMS_LANE_XS,
    AMS_PORT_Z_IDX,
    AMS_Z_B2,
    AMS_Z_B3,
    CELLCON_PICK_XY,
    CORRIDOR_EAST_X,
    CTU_CHARGE_XY,
    CTU_DEPOT_BAY_XS,
    CTU_DEPOT_COLS,
    CTU_DEPOT_EN_X,
    CTU_DEPOT_EX_X,
    CTU_DEPOT_ROWS,
    CTU_DEPOT_ZS,
    CTU_PICKUP_XY,
    FUSER_ONLY_EAST_X,
    HANC_LOAD_XY,
    SHUTTER_Z_OUT,
    SHUTTER_Z_RET,
    acr_lane_for_face,
    station_xy,
)
from des.tracking import VehicleTracker


class CPCell:
    """Single ~2.0 m ControlPoint spatial block cell (capacity = 1 vehicle)."""

    __slots__ = (
        "cid",
        "name",
        "x",
        "z",
        "cause",
        "is_crossing",
        "is_door_out",
        "is_door_ret",
        "occupant",
        "waiters",
        "passages",
        "total_block_s",
        "max_block_s",
        "passage_times",
    )

    def __init__(
        self,
        cid: int,
        name: str,
        x: float,
        z: float,
        cause: str,
        is_crossing: bool = False,
        is_door_out: bool = False,
        is_door_ret: bool = False,
    ) -> None:
        self.cid = cid
        self.name = name
        self.x = round(x, 2)
        self.z = round(z, 2)
        self.cause = cause
        self.is_crossing = is_crossing
        self.is_door_out = is_door_out
        self.is_door_ret = is_door_ret
        self.occupant: ActiveMover | None = None
        self.waiters: deque[ActiveMover] = deque()
        self.passages: int = 0
        self.total_block_s: float = 0.0
        self.max_block_s: float = 0.0
        self.passage_times: list[float] = []


class ActiveMover:
    """Tracks one vehicle traversing a sequence of ControlPoint cells on the shared track."""

    __slots__ = (
        "vid",
        "tracker",
        "steps",
        "step_idx",
        "dwell_idx",
        "curr_cell",
        "done_event",
        "blocked_since",
        "blocked_pos",
        "blocked_cause",
        "blocked_full",
        "blocked_empty",
        "waiting_on_cid",
        "is_return_priority",
        "keep_last_cell",
    )

    def __init__(
        self,
        tracker: VehicleTracker,
        steps: list[dict[str, Any]],
        done_event: tuple[str, Any],
        keep_last_cell: bool = False,
    ) -> None:
        self.vid = tracker.vid
        self.tracker = tracker
        self.steps = steps
        self.step_idx = -1
        self.dwell_idx = 0
        self.curr_cell: int | None = None
        self.done_event = done_event
        self.blocked_since: float | None = None
        self.blocked_pos: tuple[float, float] = tracker.home_xy
        self.blocked_cause: str = ""
        self.blocked_full: int = 0
        self.blocked_empty: int = 0
        self.waiting_on_cid: int | None = None
        self.is_return_priority: bool = False
        self.keep_last_cell: bool = keep_last_cell


class ControlPointNetwork:
    """Directed ~2.0 m ControlPoint network linking AMS warehouse, shutter doorway, and 4 U-lines.

    Guarantees:
      - Capacity = 1 vehicle per cell across 100% of shared warehouse & workshop routes.
      - Vehicles hold their current cell continuously during travel, blocking, docking/load/unload,
        empty drop @ 32, charging, and CTU minor breakdown recovery.
      - Guarded intersections (XING_33, XING_AMM, WS_SPLIT) enforce keep-clear & return-drain priority
        for 100% deadlock freedom.
    """

    def __init__(self, enable_blocking: bool = True, fuser_only: bool = False) -> None:
        self.enable_blocking = enable_blocking
        self.fuser_only = fuser_only
        self.cells: list[CPCell] = []
        self.cell_is_line: list[bool] = []
        self.by_name: dict[str, int] = {}
        self.station_cid: dict[tuple[str, int], int] = {}
        self.crossing_watchers: dict[int, list[int]] = {}
        self.active_movers: set[ActiveMover] = set()
        self.chains: dict[str, list[int]] = {}
        self._dist_cache: dict[tuple[int, int], float] = {}
        self._build_topology()

    def _add(
        self,
        name: str,
        x: float,
        z: float,
        cause: str,
        is_crossing: bool = False,
        is_door_out: bool = False,
        is_door_ret: bool = False,
    ) -> int:
        if name in self.by_name:
            return self.by_name[name]
        cid = len(self.cells)
        self.cells.append(CPCell(cid, name, x, z, cause, is_crossing, is_door_out, is_door_ret))
        self.cell_is_line.append(cause in LINE_CAUSE_SET)
        self.by_name[name] = cid
        return cid

    def _add_seq(self, prefix: str, pts: list[tuple[float, float]], cause: str) -> list[int]:
        out: list[int] = []
        for idx, (x, z) in enumerate(pts):
            out.append(self._add(f"{prefix}_{idx}", x, z, cause))
        return out

    def dist(self, c1: int, c2: int) -> float:
        key = (c1, c2)
        d = self._dist_cache.get(key)
        if d is not None:
            return d
        a = self.cells[c1]
        b = self.cells[c2]
        d = math.hypot(b.x - a.x, b.z - a.z)
        self._dist_cache[key] = d
        return d

    def _build_topology(self) -> None:
        # 1. Warehouse Outbound (CTU C -> 36 -> 1 -> 2 -> East, AMM 4 Cellcon Rack, AGV Yellow A)
        #    All East-of-Conveyor CTU/AMM cells stay strictly X >= -60.50 (>= 1.45 m East of East belt edge -61.95)
        #    and strictly straight NORTH through CTU_PT36 (-59.90, 6.2) -> PT1_PICKUP (-59.90, 4.0) -> CTU_OUT_0 (-59.90, 1.6)!
        ctu_pt36 = self._add("CTU_PT36", CTU_PICKUP_XY[0], 6.2, "CTU_CHARGE_Q")
        pt1 = self._add("PT1_PICKUP", CTU_PICKUP_XY[0], CTU_PICKUP_XY[1], "CTU_CHARGE_Q")
        ctu_out_mid = self._add_seq("CTU_OUT", [(-59.90, 1.6), (-59.90, -0.8), (-57.70, -0.8)], "WH_OUT")
        out_merge_amm = self._add("OUT_MERGE_AMM", -55.50, -0.8, "WH_OUT")

        hanc = self._add("HANC_LOAD", HANC_LOAD_XY[0], HANC_LOAD_XY[1], "CTU_CHARGE_Q")
        amm_out_0 = self._add("AMM_OUT_0", -53.70, 15.50, "WH_OUT")
        cellcon_pick = self._add("CELLCON_PICK", CELLCON_PICK_XY[0], CELLCON_PICK_XY[1], "WH_OUT")
        amm_out_rest = self._add_seq(
            "AMM_OUT_N",
            [(-56.00, 12.20), (-55.50, 9.60)],
            "WH_OUT",
        )
        amm_out_pre = [amm_out_0, cellcon_pick, *amm_out_rest]
        xing_amm = self._add("XING_AMM", -55.50, 7.2, "WH_RET", is_crossing=True)
        amm_out_post = self._add_seq("AMM_OUT_POST", [(-55.50, 4.6), (-55.50, 1.9)], "WH_OUT")

        # Main warehouse outbound across EV (-53.48 .. -15.0, 20 steps ~2.025 m)
        wh_out_xs = [round(-55.50 + (i + 1) * (40.50 / 20.0), 2) for i in range(20)]
        wh_out_ev = self._add_seq("WH_OUT_EV", [(x, SHUTTER_Z_OUT) for x in wh_out_xs], "WH_OUT")
        xing_33 = self._add("XING_33", -13.0, SHUTTER_Z_OUT, "WH_OUT", is_crossing=True)
        wh_out_after33 = self._add("WH_OUT_AFTER33", -10.5, SHUTTER_Z_OUT, "WH_OUT")
        out_merge_agv = self._add("OUT_MERGE_AGV", -8.0, SHUTTER_Z_OUT, "WH_OUT")

        agv_out_seq = self._add_seq(
            "AGV_OUT",
            [(-8.0, -5.8), (-8.0, -3.3)],
            "WH_OUT",
        )

        # 2. Shared Shutter Outbound & Workshop Trunk Out
        sh_out_pre = self._add("SH_OUT_PRE", -6.0, SHUTTER_Z_OUT, "WH_OUT")
        sh_out_0 = self._add("SH_OUT_0", -4.0, SHUTTER_Z_OUT, "SHUTTER_OUT")
        sh_out_1 = self._add("SH_OUT_1", -2.0, SHUTTER_Z_OUT, "SHUTTER_OUT")
        sh_out_door = self._add("SHUTTER_OUT_DOOR", 0.0, SHUTTER_Z_OUT, "SHUTTER_OUT", is_door_out=True)
        sh_out_2 = self._add("SH_OUT_2", 2.0, SHUTTER_Z_OUT, "SHUTTER_OUT")

        ws_trunk_out = self._add_seq("WS_OUT", [(float(x), SHUTTER_Z_OUT) for x in range(4, 28, 2)], "TRUNK_OUT")
        ws_split = self._add("WS_SPLIT", 28.0, SHUTTER_Z_OUT, "TRUNK_OUT", is_crossing=True)

        # 3. Upper Corridor: FUSER -> CONVEYING ASSY (Z = -12.5)
        upper_entry = self._add_seq(
            "UP_IN",
            [
                (28.0, -3.1), (28.0, -5.4), (28.0, -7.7), (28.0, -10.0), (28.0, -12.5),
                (30.2, -12.5), (32.4, -12.5), (34.6, -12.5), (36.8, -12.5),
            ],
            "TRUNK_OUT",
        )
        fuser_cells: list[int] = []
        for idx in range(10):
            sx, sz, _ = station_xy("FUSER", idx + 1)
            cid = self._add(f"FUSER_{idx}", sx, sz, "UPPER_FUSER")
            fuser_cells.append(cid)
            self.station_cid[("FUSER", idx + 1)] = cid
            self.station_cid[("FUSER", 20 - idx)] = cid

        conv_cells: list[int] = []
        upper_east: list[int] = []
        lower_entry: list[int] = []
        dlp_cells: list[int] = []
        img_cells: list[int] = []
        lower_east: list[int] = []
        east_merge: int | None = None
        east_drop: list[int] = []
        ws_ret_east: list[int] = []

        if self.fuser_only:
            # 1-Line FUSER verification topology: shift East turnaround directly behind FUSER at X = 59.2 m
            # (strict >= 2.20 m spacing, completely clear of FUSER East KIT gantry X=57.57..58.07 m)
            fuser_east_pts = [
                (FUSER_ONLY_EAST_X, -12.5),
                (FUSER_ONLY_EAST_X, -10.2),
                (FUSER_ONLY_EAST_X, -7.9),
                (FUSER_ONLY_EAST_X, -5.6),
                (FUSER_ONLY_EAST_X, -3.3),
                (FUSER_ONLY_EAST_X, -0.9),
            ]
            upper_east = self._add_seq("FUSER_EAST", fuser_east_pts, "TRUNK_RET")
            east_merge = self._add("FUSER_EAST_RET", FUSER_ONLY_EAST_X, SHUTTER_Z_RET, "TRUNK_RET")
            fuser_ret_xs = [57.0, 54.8, 52.6, 50.4, 48.2, 46.0, 43.8, 41.6, 39.4, 37.2, 35.0, 32.8, 30.4]
            ws_ret_east = self._add_seq("WS_RET_F", [(x, SHUTTER_Z_RET) for x in fuser_ret_xs], "TRUNK_RET")
            ws_cross_ret = self._add("WS_CROSS_RET", 28.0, SHUTTER_Z_RET, "TRUNK_RET")
            ws_ret_west = self._add_seq("WS_RET_W", [(float(x), SHUTTER_Z_RET) for x in range(26, 2, -2)], "TRUNK_RET")
        else:
            for idx in range(10):
                sx, sz, _ = station_xy("CONVEYING ASSY", idx + 1)
                cid = self._add(f"CONV_{idx}", sx, sz, "UPPER_CONVEYING")
                conv_cells.append(cid)
                self.station_cid[("CONVEYING ASSY", idx + 1)] = cid
                self.station_cid[("CONVEYING ASSY", 20 - idx)] = cid

            upper_east = self._add_seq(
                "UP_EAST",
                [(79.8, -12.5), (CORRIDOR_EAST_X, -12.5), (CORRIDOR_EAST_X, -10.2), (CORRIDOR_EAST_X, -7.8)],
                "TRUNK_RET",
            )

            # 4. Lower Corridor: DLP -> IMAGE (Z = -5.5), strict orthogonal West entry per Total layout.2 (2.50 m East of UP_IN)
            lower_entry = self._add_seq(
                "LO_IN",
                [
                    (30.5, SHUTTER_Z_OUT), (30.5, -3.2), (30.5, -5.5),
                    (32.6, -5.5), (34.7, -5.5), (36.8, -5.5),
                ],
                "TRUNK_OUT",
            )
            for idx in range(10):
                sx, sz, _ = station_xy("DLP", idx + 1)
                cid = self._add(f"DLP_{idx}", sx, sz, "LOWER_DLP")
                dlp_cells.append(cid)
                self.station_cid[("DLP", idx + 1)] = cid
                self.station_cid[("DLP", 20 - idx)] = cid

            for idx in range(10):
                sx, sz, _ = station_xy("IMAGE", idx + 1)
                cid = self._add(f"IMAGE_{idx}", sx, sz, "LOWER_IMAGE")
                img_cells.append(cid)
                self.station_cid[("IMAGE", idx + 1)] = cid
                self.station_cid[("IMAGE", 20 - idx)] = cid

            lower_east = [self._add("LO_EAST_0", 79.8, -5.5, "TRUNK_RET")]

            # 5. East Merge & Single South Workshop Return Trunk (Z = +1.5)
            east_merge = self._add("EAST_MERGE", CORRIDOR_EAST_X, -5.5, "TRUNK_RET")
            east_drop = self._add_seq(
                "EAST_DROP",
                [(CORRIDOR_EAST_X, -3.2), (CORRIDOR_EAST_X, -0.9), (CORRIDOR_EAST_X, SHUTTER_Z_RET)],
                "TRUNK_RET",
            )
            ws_ret_east = self._add_seq("WS_RET_E", [(float(x), SHUTTER_Z_RET) for x in range(80, 28, -2)], "TRUNK_RET")
            ws_cross_ret = self._add("WS_CROSS_RET", 28.0, SHUTTER_Z_RET, "TRUNK_RET")
            ws_ret_west = self._add_seq("WS_RET_W", [(float(x), SHUTTER_Z_RET) for x in range(26, 2, -2)], "TRUNK_RET")

        # 6. Shared Shutter Return & Point 30 -> 31 -> 32 (CTU EmptyBoxReturn) -> 33
        sh_ret_0 = self._add("SH_RET_0", 2.0, SHUTTER_Z_RET, "SHUTTER_RET")
        sh_ret_door = self._add("SHUTTER_RET_DOOR", 0.0, SHUTTER_Z_RET, "SHUTTER_RET", is_door_ret=True)
        sh_ret_1 = self._add("SH_RET_1", -2.0, SHUTTER_Z_RET, "SHUTTER_RET")
        sh_ret_2 = self._add("SH_RET_2", -4.0, SHUTTER_Z_RET, "SHUTTER_RET")

        wh_ret_30_31 = self._add_seq(
            "WH_RET_30",
            [(-6.0, SHUTTER_Z_RET), (-6.0, 3.75), (-6.0, 6.0), (-8.3, 6.0), (-10.6, 6.0), (-13.0, 6.0)],
            "EMPTY_BAY",
        )
        pt32_empty = self._add("PT32_EMPTY", -13.0, 4.0, "EMPTY_BAY")
        pt33_split = self._add("PT33_SPLIT", -13.0, 2.0, "WH_RET")

        # 7a. AGV Return North across XING_33 -> Yellow Charge A (-19.0, -6.0)
        agv_ret_post33 = self._add_seq("AGV_RET", [(-13.0, -3.4), (-16.0, -3.4), (-19.0, -3.4)], "WH_RET")
        agv_charge = self._add("AGV_CHARGE_A", AGV_CHARGE_XY[0], AGV_CHARGE_XY[1], "CTU_CHARGE_Q")

        # 7b. CTU & AMM Return West across EV (34 -> 35 -> EV -> -49.50 split)
        # Align WH_RET_EV_10 (-36.75) with CTU_DEPOT_EN_X and WH_RET_EV_14 (-45.55) with CTU_DEPOT_EX_X for 100% orthogonal 90-deg turns
        wh_ret_ev_pts = [
            (-15.5, 2.0), (-18.0, 2.0), (-20.5, 2.0), (-22.8, 3.2), (-25.0, 4.5),
            (-27.0, 4.5), (-29.0, 4.5), (-31.0, 4.5), (-33.0, 4.5), (-34.95, 4.5),
            (CTU_DEPOT_EN_X, 4.5), (-38.95, 4.5), (-41.15, 4.5), (-43.35, 4.5), (CTU_DEPOT_EX_X, 4.5), (-47.55, 4.5),
        ]
        wh_ret_ev = self._add_seq("WH_RET_EV", wh_ret_ev_pts, "WH_RET")
        amm_ret_split = self._add("AMM_RET_SPLIT", -49.50, 4.5, "WH_RET")
        wh_ret_post_split = self._add_seq("WH_RET_W", [(-51.60, 4.5), (-51.60, 7.2)], "WH_RET")

        # 7c. AMM South past AMM parking -> Green Charge A (-49.5, 17.6) -> South loop (<-) -> East face of 4 Cellcon Rack (-53.7, 17.6)
        amm_ret_south = self._add_seq(
            "AMM_RET_S",
            [(-49.50, 6.80), (-49.50, 9.00), (-49.50, 11.20), (-49.50, 13.40), (-49.50, 15.50)],
            "WH_RET",
        )
        amm_charge = self._add("AMM_CHARGE_A", AMM_CHARGE_XY[0], AMM_CHARGE_XY[1], "CTU_CHARGE_Q")
        amm_south_loop = self._add_seq(
            "AMM_SOUTH",
            [(-49.50, 20.10), (-51.60, 20.40), (-53.70, 20.10)],
            "WH_RET",
        )

        # 7d. CTU straight WEST across XING_AMM (-55.50, 7.2) directly into Blue Charge C (-57.70, 7.2) per Total layout.2
        ctu_ret_post = self._add("CTU_RET_POST", -53.55, 7.2, "CTU_CHARGE_Q")
        ctu_charge = self._add("CTU_CHARGE_C", CTU_CHARGE_XY[0], CTU_CHARGE_XY[1], "CTU_CHARGE_Q")

        # 7e. Sequential 1-way FIFO Depots for CTU (9x4=36 bays), AGV (6x5=30 bays), and AMM (1x4=4 bays)
        #     + dedicated off-track AMM empty-Cellcon sorting pocket beside orange P/S sorter (zero CTU blocking)
        amm_sorter_in = self._add("AMM_SORTER_IN", AMM_SORTER_IN_XY[0], AMM_SORTER_IN_XY[1], "WH_RET")
        amm_sorter_drop = self._add("AMM_SORTER_DROP", AMM_SORTER_DROP_XY[0], AMM_SORTER_DROP_XY[1], "EMPTY_BAY")
        self.ctu_en_cids = [self._add(f"CTU_EN_{r}", CTU_DEPOT_EN_X, CTU_DEPOT_ZS[r], "CTU_CHARGE_Q") for r in range(CTU_DEPOT_ROWS)]
        self.ctu_ex_cids = [self._add(f"CTU_EX_{r}", CTU_DEPOT_EX_X, CTU_DEPOT_ZS[r], "CTU_CHARGE_Q") for r in range(CTU_DEPOT_ROWS)]
        self.ctu_bay_cids = [
            [self._add(f"CTU_B_{r}_{p}", CTU_DEPOT_BAY_XS[p], CTU_DEPOT_ZS[r], "CTU_CHARGE_Q") for p in range(CTU_DEPOT_COLS)]
            for r in range(CTU_DEPOT_ROWS)
        ]
        self.agv_en_cids = [self._add(f"AGV_EN_{r}", AGV_DEPOT_EN_X, AGV_DEPOT_ZS[r], "WH_RET") for r in range(AGV_DEPOT_ROWS)]
        self.agv_ex_cids = [self._add(f"AGV_EX_{r}", AGV_DEPOT_EX_X, AGV_DEPOT_ZS[r], "WH_OUT") for r in range(AGV_DEPOT_ROWS)]
        self.agv_bay_cids = [
            [self._add(f"AGV_B_{r}_{p}", AGV_DEPOT_BAY_XS[p], AGV_DEPOT_ZS[r], "WH_OUT") for p in range(AGV_DEPOT_COLS)]
            for r in range(AGV_DEPOT_ROWS)
        ]
        self.amm_en_cids = [self._add(f"AMM_EN_{r}", AMM_DEPOT_X, AMM_DEPOT_EN_Z, "CTU_CHARGE_Q") for r in range(AMM_DEPOT_ROWS)]
        self.amm_ex_cids = [self._add(f"AMM_EX_{r}", AMM_DEPOT_X, AMM_DEPOT_EX_Z, "CTU_CHARGE_Q") for r in range(AMM_DEPOT_ROWS)]
        self.amm_bay_cids = [
            [self._add(f"AMM_B_{r}_{p}", AMM_DEPOT_X, AMM_DEPOT_BAY_ZS[p], "CTU_CHARGE_Q") for p in range(AMM_DEPOT_COLS)]
            for r in range(AMM_DEPOT_ROWS)
        ]

        # 8. HAN-CON replenishment flows directly down AMS vertical East conveyor into CELL-入庫 (grey robot)
        #    and purple cross-transfer spur -> HAN_C棚 (no CTU track crosses the 4 CELL-CON RACK zone Z=12.1..16.0).

        # 9. Complete 1:1 Total layout.2 ACR Circular Network (Block 2 South & Block 3 North)
        #    Exact 11 vertical lanes per block (ZERO extra Exp_W or Exp_N lines):
        #      - Conveyor-side outer lane E (-65.80): strictly SOUTH (E_0 -> E_10): Charger -> VirtualExit -> VirtualEnter -> South
        #        (conveyor sits on +X East = robot's LEFT side when heading SOUTH -> direct handover, ZERO 180° spin!)
        #      - South perimeter (Z_10):              strictly WEST  (E_10 -> S_9 .. S_0)
        #      - 10 Rack Lanes L0..L9 (L4 & L5 = 2 parallel lanes in wide center gap): primary circular flow strictly NORTH (S_l -> A_9..A_1 -> N_l)
        #      - North perimeter (Z_0):               strictly EAST  (N_0 .. N_9 -> E_0)
        #    Strict 1-way LEFT-HAND-ONLY rack pick/put:
        #      - East rack face (face=0, LEFT side of aisle from viewer): ACR heads NORTH (LEFT = -X West directly onto rack) -> 1-pass straight out!
        #      - West rack face (face=1, RIGHT side of aisle from viewer): ACR runs 3 passes with 180° turns ONLY at open aisle ends (N_l & S_l):
        #        Pass 1 NORTH to N_l -> Turn 180° N->S -> Pass 2 SOUTH to bay (LEFT = +X East onto rack) -> S_l -> Turn 180° S->N -> Pass 3 NORTH out!
        for blk_idx, btag, z_arr, z_home1, z_ap_feed, z_home2, cause_str in (
            (0, "B2", AMS_Z_B2, AMS_HOME_Z_B2, AMS_APRON_FEED_Z_B2, AMS_HOME_Z2_B2, "ACR_B2_EXIT"),
            (1, "B3", AMS_Z_B3, AMS_HOME_Z_B3, AMS_APRON_FEED_Z_B3, AMS_HOME_Z2_B3, "ACR_B3_EXIT"),
        ):
            for k, zv in enumerate(z_arr):
                self._add(f"ACR_{btag}_E_{k}", AMS_EAST_HWY_X, zv, cause_str)
            for l_idx, lx in enumerate(AMS_LANE_XS):
                self._add(f"ACR_{btag}_N_{l_idx}", lx, z_arr[0], cause_str)
                self._add(f"ACR_{btag}_S_{l_idx}", lx, z_arr[10], cause_str)
                for k in range(1, 10):
                    self._add(f"ACR_{btag}_A{l_idx}_{k}", lx, z_arr[k], cause_str)
            # Row 1 vertical apron connectors at L4 & E, plus Row 2 1-way horizontal apron feeder (col 4..10)
            self._add(f"ACR_{btag}_AP_L4_V", AMS_LANE_XS[4], z_home1, cause_str)
            self._add(f"ACR_{btag}_AP_E_V", AMS_EAST_HWY_X, z_home1, cause_str)
            for c_idx in range(4, 10):
                self._add(f"ACR_{btag}_AP_{c_idx}", AMS_LANE_XS[c_idx], z_ap_feed, cause_str)
            self._add(f"ACR_{btag}_AP_10", AMS_EAST_HWY_X, z_ap_feed, cause_str)
            # 12 off-track home bays on East half (Row 1 slots 0..4, Row 2 slots 5..11)
            for slot_i, (hx, h_row, _h_col) in enumerate(AMS_HOME_SLOTS):
                self._add(f"ACR_{btag}_H_{slot_i}", hx, z_home1 if h_row == 0 else z_home2, cause_str)

        # Register crossing exit watchers so freeing ANY exit cell wakes blocked crossing waiters
        for exit_cid in (wh_out_after33, agv_ret_post33[0]):
            self.crossing_watchers.setdefault(exit_cid, []).append(xing_33)
        for exit_cid in (amm_out_post[0], ctu_charge):
            self.crossing_watchers.setdefault(exit_cid, []).append(xing_amm)
        split_exits = [upper_entry[0]] + ([lower_entry[0]] if lower_entry else [])
        for exit_cid in split_exits:
            self.crossing_watchers.setdefault(exit_cid, []).append(ws_split)

        assert east_merge is not None
        # Store named reusable chain slices for route assembly & 2D/3D track export
        self.chains = {
            "ctu_out_prefix": [ctu_pt36, pt1, *ctu_out_mid, out_merge_amm, *wh_out_ev, xing_33, wh_out_after33, out_merge_agv],
            "ctu_depot_to_pt1": [wh_ret_ev[14], wh_ret_ev[15], amm_ret_split, *wh_ret_post_split, ctu_ret_post, xing_amm, ctu_charge, ctu_pt36, pt1],
            "ctu_main_out": [*ctu_out_mid, out_merge_amm, *wh_out_ev, xing_33, wh_out_after33, out_merge_agv],
            "ctu_ret_to_depot": list(wh_ret_ev[:11]),
            "amm_out_prefix": [hanc, *amm_out_pre, xing_amm, *amm_out_post, out_merge_amm, *wh_out_ev, xing_33, wh_out_after33, out_merge_agv],
            "amm_depot_to_hanc": [amm_ret_south[-1], amm_charge, *amm_south_loop, hanc],
            "amm_main_out": [*amm_out_pre, xing_amm, *amm_out_post, out_merge_amm, *wh_out_ev, xing_33, wh_out_after33, out_merge_agv],
            "amm_ret_to_depot": [*wh_ret_ev[:6], amm_sorter_in, amm_sorter_drop, *wh_ret_ev[6:16]],
            "agv_out_prefix": [*agv_out_seq, out_merge_agv],
            "shutter_ws_out": [sh_out_pre, sh_out_0, sh_out_1, sh_out_door, sh_out_2, *ws_trunk_out, ws_split],
            "upper_entry": upper_entry,
            "upper_fuser": fuser_cells,
            "upper_conveying": conv_cells,
            "upper_east": list(upper_east) if self.fuser_only else [*upper_east, east_merge],
            "lower_entry": lower_entry,
            "lower_dlp": dlp_cells,
            "lower_image": img_cells,
            "lower_east": [] if self.fuser_only else [*lower_east, east_merge],
            "east_to_cross": ([east_merge, *ws_ret_east, ws_cross_ret] if self.fuser_only else [*east_drop, *ws_ret_east, ws_cross_ret]),
            "cross_to_pt33": [*ws_ret_west, sh_ret_0, sh_ret_door, sh_ret_1, sh_ret_2, *wh_ret_30_31, pt32_empty, pt33_split],
            "agv_ret_suffix": [xing_33, *agv_ret_post33, agv_charge],
            "ctu_ret_suffix": [*wh_ret_ev, amm_ret_split, *wh_ret_post_split, ctu_ret_post, xing_amm, ctu_charge],
            "amm_ret_suffix": [*wh_ret_ev, amm_ret_split, *amm_ret_south, amm_charge, *amm_south_loop, hanc],
        }

    def verify_min_cell_clearance(self, min_m: float = 1.75, acr_min_m: float = 1.55) -> tuple[float, tuple[str, str]]:
        """Check Euclidean distance between every pair of distinct cells (shared >= 1.75 m, compact ACR >= 1.55 m)."""
        best_shared = float("inf")
        pair_shared = ("", "")
        best_acr = float("inf")
        pair_acr = ("", "")
        n = len(self.cells)
        for i in range(n):
            a = self.cells[i]
            a_acr = a.name.startswith("ACR_")
            for j in range(i + 1, n):
                b = self.cells[j]
                d = math.hypot(b.x - a.x, b.z - a.z)
                if a_acr and b.name.startswith("ACR_"):
                    if d < best_acr:
                        best_acr = d
                        pair_acr = (a.name, b.name)
                else:
                    if d < best_shared:
                        best_shared = d
                        pair_shared = (a.name, b.name)
        if best_shared < min_m:
            raise AssertionError(f"Shared CP cells too close: {pair_shared[0]} <-> {pair_shared[1]} = {best_shared:.3f} m < {min_m} m")
        if best_acr < acr_min_m:
            raise AssertionError(f"ACR CP cells too close: {pair_acr[0]} <-> {pair_acr[1]} = {best_acr:.3f} m < {acr_min_m} m")
        return (best_shared, pair_shared) if best_shared <= best_acr else (best_acr, pair_acr)

    def build_acr_route_cells(
        self,
        blk: int,
        rack_idx: int,
        face: int,
        bay_z_idx: int,
        is_inbound: bool,
        home_slot: int,
        charge_trip: bool = False,
    ) -> tuple[list[int], dict[str, Any]]:
        """Build 1:1 Total layout.2 circular ACR ControlPoint sequence with 1-way Left-Hand-Only 3-pass turnaround.

        Circular 11-vertical-line layout (ZERO extra Exp_W / Exp_N lines):
          - Conveyor-side outer lane E (-65.80): strictly SOUTH (E_0 -> E_10): Charger -> VirtualExit -> VirtualEnter -> South
            (left-hand fork faces +X East straight onto conveyor — ZERO 180° spin at conveyor port!)
          - South perimeter (Z_10):              strictly WEST  (E_10 -> S_9 .. S_0)
          - All 10 Rack Lanes L0..L9:            primary flow strictly NORTH (S_l -> A_9..A_1 -> N_l)
              * L4 (-80.55, wide center gap West) & L9 (-67.70, far East) serve East faces only -> NEVER turn around -> safe 1-way NORTH transit!
          - North perimeter (Z_0):               strictly EAST  (N_0 .. N_9 -> E_0)
        Rack pick/put (strictly LEFT-HAND-ONLY fork):
          - East face (face=0, LEFT of aisle from viewer): drives straight NORTH in 1 pass (S_l -> A_9..A_bay [pick/put LEFT -X] -> A_1 -> N_l)!
          - West face (face=1, RIGHT of aisle from viewer): 3-pass maneuver with 180° turns ONLY at open aisle ends (N_l & S_l):
            Pass 1 NORTH to N_l -> Turn 180° N->S -> Pass 2 SOUTH to bay [pick/put LEFT +X] -> S_l -> Turn 180° S->N -> Pass 3 NORTH to N_l!
        """
        btag = "B3" if blk == 1 else "B2"
        bn = self.by_name
        chg_k = AMS_PORT_Z_IDX[blk]["chg"]
        exit_k = AMS_PORT_Z_IDX[blk]["exit"]
        enter_k = AMS_PORT_Z_IDX[blk]["enter"]

        def cid_e(k: int) -> int:
            return bn[f"ACR_{btag}_E_{k}"]

        def cid_n(l_i: int) -> int:
            return bn[f"ACR_{btag}_N_{l_i}"]

        def cid_s(l_i: int) -> int:
            return bn[f"ACR_{btag}_S_{l_i}"]

        def cid_a(l_i: int, k: int) -> int:
            return bn[f"ACR_{btag}_A{l_i}_{k}"]

        def cid_ap(col_i: int) -> int:
            return bn[f"ACR_{btag}_AP_{col_i}"]

        ap_l4_v = bn[f"ACR_{btag}_AP_L4_V"]
        ap_e_v = bn[f"ACR_{btag}_AP_E_V"]

        slot_idx = home_slot % len(AMS_HOME_SLOTS)
        _hx, h_row, h_col = AMS_HOME_SLOTS[slot_idx]
        home_cid = bn[f"ACR_{btag}_H_{slot_idx}"]

        lane = acr_lane_for_face(rack_idx, face)
        needs_turnaround = (face == 1)

        seq: list[int] = [home_cid]

        def append_cells(cells: list[int]) -> None:
            for c in cells:
                if not seq or seq[-1] != c:
                    seq.append(c)

        def go_e_down(from_k: int, to_k: int) -> None:
            append_cells([cid_e(k) for k in range(from_k, to_k + 1)])

        def go_e10_to_s(target_l: int) -> None:
            append_cells([cid_s(l_i) for l_i in range(9, target_l - 1, -1)])

        def go_n_to_e0(start_l: int) -> None:
            append_cells([cid_n(l_i) for l_i in range(start_l, 10)] + [cid_e(0)])

        def go_s_up_to_n(start_l: int) -> int:
            """1-way NORTH transit from South Perim (start_l >= 4) up to North Perim via strictly-1-way L9 (far East) or L4 (wide center)."""
            up_l = 9 if start_l == 9 else 4
            append_cells([cid_s(l_i) for l_i in range(start_l, up_l - 1, -1)])
            append_cells([cid_a(up_l, k) for k in range(9, 0, -1)] + [cid_n(up_l)])
            return up_l

        def go_home_to_e0() -> None:
            """Leave Home bay along the strictly 1-way circular ring arriving at E_0."""
            if blk == 1:
                if h_row == 0:
                    go_n_to_e0(h_col)
                else:
                    append_cells([cid_ap(c) for c in range(h_col, 11)] + [ap_e_v, cid_e(0)])
            else:
                if h_row == 0:
                    up_l = go_s_up_to_n(h_col)
                    go_n_to_e0(up_l)
                else:
                    append_cells([cid_ap(c) for c in range(h_col, 3, -1)] + [ap_l4_v])
                    up_l = go_s_up_to_n(4)
                    go_n_to_e0(up_l)

        def go_e10_to_home() -> None:
            """Return from E_10 along the strictly 1-way circular ring into Home bay."""
            if blk == 0:
                if h_row == 0:
                    go_e10_to_s(h_col)
                    append_cells([home_cid])
                else:
                    append_cells([ap_e_v] + [cid_ap(c) for c in range(10, h_col - 1, -1)] + [home_cid])
            else:
                if h_row == 0:
                    up_l = 9 if h_col == 9 else 4
                    go_e10_to_s(up_l)
                    append_cells([cid_a(up_l, k) for k in range(9, 0, -1)])
                    append_cells([cid_n(l_i) for l_i in range(up_l, h_col + 1)] + [home_cid])
                else:
                    go_e10_to_s(4)
                    append_cells([cid_a(4, k) for k in range(9, 0, -1)] + [cid_n(4), ap_l4_v])
                    append_cells([cid_ap(c) for c in range(4, h_col + 1)] + [home_cid])

        def traverse_rack_lane() -> tuple[int, int, int | None, int | None]:
            """Traverse target lane matching real KDTVN Matecon Atlas_Course_A02_01/02/03 (Left-Hand-Only fork):
              - East face (face=0, LEFT side of aisle from viewer): single NORTH pass S_l -> A_9..A_bay (LEFT -X) -> A_1 -> N_l.
              - West face (face=1, RIGHT side of aisle from viewer): authentic 3-pass maneuver with 180° turns ONLY at open aisle ends
                (NEVER spinning inside the narrow rack aisle!):
                  Pass 1: S_l -> A_9..A_1 -> N_l (skip rack, exit to open North end) -> Turn 180° N->S (6 s)
                  Pass 2: N_l -> A_1..A_bay (pick/put LEFT +X) .. A_9 -> S_l (exit to open South end) -> Turn 180° S->N (6 s)
                  Pass 3: S_l -> A_9..A_1 -> N_l (return through aisle to North perimeter -> conveyor).
            Returns (bay_idx, aisle_exit_idx, turn1_idx, turn2_idx).
            """
            if not needs_turnaround:
                # East face (face=0): heading NORTH puts target rack directly on LEFT (-X West)
                append_cells([cid_a(lane, k) for k in range(9, bay_z_idx - 1, -1)])
                b_idx = len(seq) - 1
                append_cells([cid_a(lane, k) for k in range(bay_z_idx - 1, 0, -1)] + [cid_n(lane)])
                return b_idx, len(seq) - 1, None, None
            # Pass 1: drive straight NORTH through entire aisle to open North perimeter N_l -> spin 180° (N->S)
            append_cells([cid_a(lane, k) for k in range(9, 0, -1)] + [cid_n(lane)])
            t1_idx = len(seq) - 1
            # Pass 2: drive SOUTH down aisle -> pick/put on LEFT (+X East) at bay -> continue out to open South end S_l -> spin 180° (S->N)
            append_cells([cid_a(lane, k) for k in range(1, bay_z_idx + 1)])
            b_idx = len(seq) - 1
            append_cells([cid_a(lane, k) for k in range(bay_z_idx + 1, 10)] + [cid_s(lane)])
            t2_idx = len(seq) - 1
            # Pass 3: drive straight NORTH back through aisle to N_l to exit toward conveyor
            append_cells([cid_a(lane, k) for k in range(9, 0, -1)] + [cid_n(lane)])
            return b_idx, len(seq) - 1, t1_idx, t2_idx

        charge_idx: int | None = None
        turn1_idx: int | None = None
        turn2_idx: int | None = None
        if is_inbound:
            # Home -> E_0 -> E ↓ (optional charge @ E(chg_k)) -> E(enter_k) [pick Inbound] -> E_10 -> S ← -> Lane ↑ -> N → -> Home
            go_home_to_e0()
            if charge_trip:
                go_e_down(0, chg_k)
                charge_idx = len(seq) - 1
                go_e_down(chg_k + 1, enter_k)
            else:
                go_e_down(0, enter_k)
            port_idx = len(seq) - 1
            go_e_down(enter_k + 1, 10)
            go_e10_to_s(lane)
            bay_idx, aisle_exit_idx, turn1_idx, turn2_idx = traverse_rack_lane()
            if blk == 1 and h_row == 0 and h_col >= lane:
                append_cells([cid_n(l_i) for l_i in range(lane + 1, h_col + 1)] + [home_cid])
            elif blk == 1 and h_row == 1 and lane <= 4:
                append_cells([cid_n(l_i) for l_i in range(lane + 1, 5)] + [ap_l4_v])
                append_cells([cid_ap(c) for c in range(4, h_col + 1)] + [home_cid])
            else:
                go_n_to_e0(lane)
                go_e_down(0, 10)
                go_e10_to_home()
        else:
            # Outbound: Home -> S_lane -> Lane ↑ (optional 3-pass right-side turnaround) -> N → -> E_0 -> E(exit_k) [drop] -> E_10 -> (optional charge ring) -> Home
            if blk == 0 and h_row == 0 and h_col >= lane:
                append_cells([cid_s(l_i) for l_i in range(h_col, lane - 1, -1)])
            elif blk == 0 and h_row == 1 and lane <= 4:
                append_cells([cid_ap(c) for c in range(h_col, 3, -1)] + [ap_l4_v])
                append_cells([cid_s(l_i) for l_i in range(4, lane - 1, -1)])
            else:
                go_home_to_e0()
                go_e_down(0, 10)
                go_e10_to_s(lane)
            bay_idx, aisle_exit_idx, turn1_idx, turn2_idx = traverse_rack_lane()
            go_n_to_e0(lane)
            go_e_down(0, exit_k)
            port_idx = len(seq) - 1
            go_e_down(exit_k + 1, 10)

            if charge_trip:
                go_e10_to_s(4)
                append_cells([cid_a(4, k) for k in range(9, 0, -1)])
                go_n_to_e0(4)
                go_e_down(0, chg_k)
                charge_idx = len(seq) - 1
                go_e_down(chg_k + 1, 10)

            go_e10_to_home()

        return seq, {
            "bay_idx": bay_idx,
            "port_idx": port_idx,
            "charge_idx": charge_idx,
            "lane": lane,
            "needed_dir": "S" if needs_turnaround else "N",
            "aisle_exit_idx": aisle_exit_idx,
            "turn1_idx": turn1_idx,
            "turn2_idx": turn2_idx,
            "needs_turnaround": needs_turnaround,
        }

    def build_route_cells(
        self,
        fleet: str,
        corridors_stops: list[tuple[str, list[tuple[str, int]]]],
        depot_lane: int | None = None,
    ) -> tuple[list[int], dict[tuple[int, str, int], int]]:
        """Build full directed cell sequence for one trip & map each (corr_idx, unit, std_num) to its index in the route."""
        if fleet == "CTU":
            if depot_lane is not None:
                ex_spine = [self.ctu_ex_cids[k] for k in range(depot_lane, -1, -1)]
                seq = (
                    [self.ctu_bay_cids[depot_lane][0], *ex_spine]
                    + list(self.chains["ctu_depot_to_pt1"])
                    + list(self.chains["ctu_main_out"])
                    + list(self.chains["shutter_ws_out"])
                )
            else:
                seq = list(self.chains["ctu_out_prefix"]) + list(self.chains["shutter_ws_out"])
        elif fleet == "AGV":
            if depot_lane is not None:
                ex_spine = [self.agv_ex_cids[k] for k in range(depot_lane, -1, -1)]
                seq = [self.agv_bay_cids[depot_lane][0], *ex_spine] + list(self.chains["agv_out_prefix"]) + list(self.chains["shutter_ws_out"])
            else:
                seq = list(self.chains["agv_out_prefix"]) + list(self.chains["shutter_ws_out"])
        else:
            if depot_lane is not None:
                ex_spine = [self.amm_ex_cids[k] for k in range(depot_lane, -1, -1)]
                seq = (
                    [self.amm_bay_cids[depot_lane][0], *ex_spine]
                    + list(self.chains["amm_depot_to_hanc"])
                    + list(self.chains["amm_main_out"])
                    + list(self.chains["shutter_ws_out"])
                )
            else:
                seq = list(self.chains["amm_out_prefix"]) + list(self.chains["shutter_ws_out"])

        stop_pos: dict[tuple[int, str, int], int] = {}
        for g_idx, (corr, stops) in enumerate(corridors_stops):
            if g_idx > 0:
                # 2-corridor AMM loop: East -> WS_CROSS_RET (28, +1.5) -> WS_SPLIT (28, -0.8)
                seq.extend(self.chains["east_to_cross"])
                seq.append(self.by_name["WS_SPLIT"])
            if corr == "UPPER":
                base_idx = len(seq)
                seg = self.chains["upper_entry"] + self.chains["upper_fuser"] + self.chains["upper_conveying"] + self.chains["upper_east"]
                seq.extend(seg)
            else:
                base_idx = len(seq)
                seg = self.chains["lower_entry"] + self.chains["lower_dlp"] + self.chains["lower_image"] + self.chains["lower_east"]
                seq.extend(seg)
            for u, sn in stops:
                target_cid = self.station_cid[(u, sn)]
                pos = base_idx + seg.index(target_cid)
                stop_pos[(g_idx, u, sn)] = pos

        seq.extend(self.chains["east_to_cross"])
        seq.extend(self.chains["cross_to_pt33"])
        if fleet == "CTU":
            if depot_lane is not None:
                seq.extend(self.chains["ctu_ret_to_depot"])
            else:
                seq.extend(self.chains["ctu_ret_suffix"])
        elif fleet == "AGV":
            seq.extend(self.chains["agv_ret_suffix"])
        else:
            if depot_lane is not None:
                seq.extend(self.chains["amm_ret_to_depot"])
            else:
                seq.extend(self.chains["amm_ret_suffix"])
        return seq, stop_pos

    def can_enter(self, mover: ActiveMover, target_cid: int, next_step_idx: int) -> bool:
        if not self.enable_blocking:
            return True
        c = self.cells[target_cid]
        if c.occupant is not None:
            return False
        if c.is_crossing and next_step_idx + 1 < len(mover.steps):
            after_cid = mover.steps[next_step_idx + 1]["cid"]
            if self.cells[after_cid].occupant is not None:
                return False
        return True

    def peak_doorway_passages_per_hour(self, horizon_s: float) -> float:
        c_out = self.cells[self.by_name["SHUTTER_OUT_DOOR"]]
        c_ret = self.cells[self.by_name["SHUTTER_RET_DOOR"]]
        times = sorted(c_out.passage_times + c_ret.passage_times)
        if not times or horizon_s <= 0:
            return 0.0
        best = 0
        left = 0
        for right, t_r in enumerate(times):
            while t_r - times[left] > 3600.0:
                left += 1
            if right - left + 1 > best:
                best = right - left + 1
        return float(best)

    def doorway_stats(self, horizon_s: float) -> tuple[int, int, float, float, float]:
        c_out = self.cells[self.by_name["SHUTTER_OUT_DOOR"]]
        c_ret = self.cells[self.by_name["SHUTTER_RET_DOOR"]]
        out_n = c_out.passages
        ret_n = c_ret.passages
        tot_h = (out_n + ret_n) / (horizon_s / 3600.0) if horizon_s > 0 else 0.0
        peak_h = self.peak_doorway_passages_per_hour(horizon_s)
        blk_s = sum(c.total_block_s for c in self.cells if c.cause in ("SHUTTER_OUT", "SHUTTER_RET"))
        max_blk = max((c.max_block_s for c in self.cells if c.cause in ("SHUTTER_OUT", "SHUTTER_RET")), default=0.0)
        avg_blk = blk_s / max(1, out_n + ret_n)
        return out_n, ret_n, tot_h, peak_h, max_blk if avg_blk < 0 else avg_blk

    def export_track_polylines(self) -> dict[str, list[list[float]]]:
        """Export exact 1:1 track polylines directly from ControlPoint cell coordinates for 2D/3D."""
        def pts_of(cids: list[int]) -> list[list[float]]:
            return [[self.cells[c].x, self.cells[c].z] for c in cids]

        amm_out_end = self.chains["amm_out_prefix"].index(self.by_name["OUT_MERGE_AMM"]) + 1
        tracks: dict[str, list[list[float]]] = {
            # Closed seamless C -> 36 -> 1 (Pt1) -> 2 -> East loop matching Total layout.2 (zero gap & zero Cellcon spur)
            "ctu_out": [
                [CTU_CHARGE_XY[0], CTU_CHARGE_XY[1]],
                [-59.05, 7.12],
                [-59.72, 6.72],
            ] + pts_of(self.chains["ctu_out_prefix"] + self.chains["shutter_ws_out"]),
            "upper_through_out": pts_of(
                [self.by_name["WS_SPLIT"]]
                + self.chains["upper_entry"]
                + self.chains["upper_fuser"]
                + self.chains["upper_conveying"]
                + self.chains["upper_east"]
                + ([self.by_name["FUSER_EAST_RET"]] if self.fuser_only else [])
            ),
            "shared_trunk_ret": pts_of(
                (self.chains["east_to_cross"] if self.fuser_only else [self.by_name["EAST_MERGE"]] + self.chains["east_to_cross"])
                + self.chains["cross_to_pt33"]
                + self.chains["ctu_ret_suffix"]
            ),
            "agv_branch_out": pts_of([self.agv_ex_cids[0]] + self.chains["agv_out_prefix"]),
            "agv_branch_ret": pts_of([self.by_name["PT33_SPLIT"]] + self.chains["agv_ret_suffix"]),
            "amm_branch_out": pts_of(self.chains["amm_out_prefix"][:amm_out_end]),
            "amm_branch_ret": pts_of(self.chains["amm_depot_to_hanc"]),
            "amm_sorter_bypass": pts_of([
                self.by_name["WH_RET_EV_5"],
                self.by_name["AMM_SORTER_IN"],
                self.by_name["AMM_SORTER_DROP"],
                self.by_name["WH_RET_EV_6"],
            ]),
            "ctu_depot_en": pts_of([self.by_name["WH_RET_EV_10"]] + self.ctu_en_cids),
            "ctu_depot_ex": pts_of(list(reversed(self.ctu_ex_cids)) + [self.by_name["WH_RET_EV_14"]]),
            "agv_depot_en": pts_of([self.by_name["AGV_CHARGE_A"]] + self.agv_en_cids),
            "agv_depot_ex": pts_of(list(reversed(self.agv_ex_cids)) + [self.chains["agv_out_prefix"][0]]),
            "amm_depot_en": pts_of([self.by_name["WH_RET_EV_15"]] + self.amm_en_cids),
            "amm_depot_ex": pts_of(list(reversed(self.amm_ex_cids)) + [self.by_name["AMM_RET_S_4"]]),
        }
        if not self.fuser_only:
            tracks["lower_through_out"] = pts_of(
                [self.by_name["WS_SPLIT"]]
                + self.chains["lower_entry"]
                + self.chains["lower_dlp"]
                + self.chains["lower_image"]
                + self.chains["lower_east"]
            )
        for r in range(CTU_DEPOT_ROWS):
            tracks[f"ctu_depot_r{r}"] = pts_of([self.ctu_en_cids[r]] + list(reversed(self.ctu_bay_cids[r])) + [self.ctu_ex_cids[r]])
        for r in range(AGV_DEPOT_ROWS):
            tracks[f"agv_depot_r{r}"] = pts_of([self.agv_en_cids[r]] + list(reversed(self.agv_bay_cids[r])) + [self.agv_ex_cids[r]])
        for r in range(AMM_DEPOT_ROWS):
            tracks[f"amm_depot_r{r}"] = pts_of([self.amm_en_cids[r]] + list(reversed(self.amm_bay_cids[r])) + [self.amm_ex_cids[r]])
        # Export exact 1:1 Total layout.2 ACR circular tracks (10 vertical NORTH rack lanes L0..L9 + 1 SOUTH conveyor lane E)
        for btag, bkey in (("B3", "b3"), ("B2", "b2")):
            bn = self.by_name
            # North perimeter WEST->EAST (N_0 .. N_9 -> E_0)
            tracks[f"acr_{bkey}_north"] = pts_of(
                [bn[f"ACR_{btag}_N_{l_i}"] for l_i in range(10)] + [bn[f"ACR_{btag}_E_0"]]
            )
            # South perimeter EAST->WEST (E_10 -> S_9 .. S_0)
            tracks[f"acr_{bkey}_south"] = pts_of(
                [bn[f"ACR_{btag}_E_10"]] + [bn[f"ACR_{btag}_S_{l_i}"] for l_i in range(9, -1, -1)]
            )
            # Conveyor-side outer lane strictly SOUTH (E_0 -> E_10)
            tracks[f"acr_{bkey}_east_hwy"] = pts_of([bn[f"ACR_{btag}_E_{k}"] for k in range(11)])
            # 10 Vertical Rack Lanes strictly NORTH primary flow (L0..L9; L4 & L5 in wide middle gap)
            for l_i in range(10):
                tracks[f"acr_{bkey}_lane_{l_i}"] = pts_of(
                    [bn[f"ACR_{btag}_S_{l_i}"]]
                    + [bn[f"ACR_{btag}_A{l_i}_{k}"] for k in range(9, 0, -1)]
                    + [bn[f"ACR_{btag}_N_{l_i}"]]
                )
        return tracks


class DepotQueueManager:
    """Strict 1-way FIFO multi-lane depot manager (Entry Spine -> FIFO lanes -> Exit Spine).

    Guarantees:
      - Zero teleporting: every vehicle enters from the depot entry gate onto the Entry Spine,
        rolls sequentially forward to the front-most empty bay in its lane, shifts forward slot-by-slot
        whenever the vehicle ahead departs, and exits strictly from Front bay (col 0) onto the Exit Spine.
      - Zero overlaps & zero deadlocks: every parked/staging vehicle locks its bay's ControlPoint cell;
        lane capacity conservation (lane_count[r] <= n_cols) guarantees every returning vehicle has a free bay.
    """

    def __init__(
        self,
        net: ControlPointNetwork,
        fleet: str,
        vehicles: list[VehicleTracker],
        en_cids: list[int],
        bay_cids: list[list[int]],
        ex_cids: list[int],
        entry_gate_cid: int,
        init_slot_fn: Any,
        min_active_lanes: int,
        step_s_per_m: float,
    ) -> None:
        self.net = net
        self.fleet = fleet
        self.vehicles = vehicles
        self.en_cids = en_cids
        self.bay_cids = bay_cids
        self.ex_cids = ex_cids
        self.entry_gate_cid = entry_gate_cid
        self.n_lanes = len(bay_cids)
        self.n_cols = len(bay_cids[0]) if bay_cids else 0
        self.min_active_lanes = min(min_active_lanes, self.n_lanes)
        self.step_s_per_m = step_s_per_m

        self.lane_slots: list[list[int | None]] = [[None] * self.n_cols for _ in range(self.n_lanes)]
        self.lane_count: list[int] = [0] * self.n_lanes
        self._rr_lane = 0
        n_v = len(vehicles)
        self.veh_mode: list[str] = ["PARKED"] * n_v
        self.veh_lane: list[int] = [0] * n_v
        self.veh_pos: list[int] = [0] * n_v
        self.veh_parked_since: list[float] = [0.0] * n_v
        self.parked_tokens: list[object] = [object() for _ in range(n_v)]
        self.vid_by_name: dict[str, int] = {v.vid: i for i, v in enumerate(vehicles)}
        self.bay_to_rc: dict[int, tuple[int, int]] = {}
        for r in range(self.n_lanes):
            for p in range(self.n_cols):
                self.bay_to_rc[bay_cids[r][p]] = (r, p)

        for i in range(n_v):
            r, p = init_slot_fn(i, n_v)
            assert self.lane_slots[r][p] is None, f"Duplicate initial {fleet} depot slot ({r}, {p})"
            self.lane_slots[r][p] = i
            self.lane_count[r] += 1
            self.veh_mode[i] = "PARKED"
            self.veh_lane[i] = r
            self.veh_pos[i] = p
            self.veh_parked_since[i] = i * 1e-4
            cid = bay_cids[r][p]
            if net.enable_blocking:
                net.cells[cid].occupant = self.parked_tokens[i]  # type: ignore[assignment]
            vehicles[i].available_at = 0.0 if p == 0 else float("inf")

    def _build_steps(self, cids: list[int], note: str) -> list[dict[str, Any]]:
        steps: list[dict[str, Any]] = []
        for k, cid in enumerate(cids):
            ts = 0.0 if k == 0 else self.net.dist(cids[k - 1], cid) * self.step_s_per_m
            steps.append({
                "cid": cid,
                "travel_s": ts,
                "state": "EmptyTravel",
                "full": 0,
                "empty": 0,
                "note": note,
                "dwells": (),
                "ret_prio": False,
            })
        return steps

    def pick_head_vehicle(self, now: float) -> tuple[int, int] | None:
        """Select oldest parked vehicle currently at Front bay (col 0) across all lanes (strict FIFO)."""
        best_key: tuple[float, int, int] | None = None
        best_res: tuple[int, int] | None = None
        for r in range(self.n_lanes):
            vid = self.lane_slots[r][0]
            if vid is None or self.veh_mode[vid] != "PARKED":
                continue
            if self.vehicles[vid].available_at > now + 1e-9:
                continue
            key = (self.veh_parked_since[vid], r, vid)
            if best_key is None or key < best_key:
                best_key = key
                best_res = (vid, r)
        return best_res

    def mark_staging(self, vid: int) -> tuple[int, tuple[float, float]]:
        """Lock front-bay AGV in STAGING mode while loading/batching right at its front bay."""
        r = self.veh_lane[vid]
        self.veh_mode[vid] = "STAGING"
        self.vehicles[vid].available_at = float("inf")
        c = self.net.cells[self.bay_cids[r][0]]
        return r, (c.x, c.z)

    def mark_departing(self, vid: int) -> int:
        """Transition front-bay vehicle to ACTIVE as it launches onto Exit Spine."""
        r = self.veh_lane[vid]
        self.veh_mode[vid] = "ACTIVE"
        self.vehicles[vid].available_at = float("inf")
        return r

    def _choose_return_lane(self) -> int:
        """Balance returning vehicles across active lanes (shortest-lane round-robin) for clear multi-lane queuing."""
        for pool_n in (self.min_active_lanes, self.n_lanes):
            avail = [r for r in range(pool_n) if self.lane_count[r] < self.n_cols]
            if avail:
                best_r = min(avail, key=lambda r: (self.lane_count[r], (r - self._rr_lane) % pool_n))
                self._rr_lane = (best_r + 1) % pool_n
                return best_r
        return min(range(self.n_lanes), key=lambda r: self.lane_count[r])

    def begin_return_entry(self, vid: int, now: float, start_mover_fn: Any, done_event_name: str) -> None:
        """Route returning vehicle from depot entry gate down Entry Spine into tail bay of chosen lane."""
        r = self._choose_return_lane()
        tail_p = self.n_cols - 1
        self.lane_count[r] += 1
        self.veh_mode[vid] = "ENTERING"
        self.veh_lane[vid] = r
        self.veh_pos[vid] = tail_p
        self.veh_parked_since[vid] = now
        self.vehicles[vid].available_at = float("inf")
        cids = [self.entry_gate_cid, *self.en_cids[: r + 1], self.bay_cids[r][tail_p]]
        steps = self._build_steps(cids, f"{self.fleet}→Bãi chờ")
        start_mover_fn(
            self.vehicles[vid],
            steps,
            now,
            (done_event_name, (vid, r, tail_p)),
            already_at_first_cell=True,
            keep_last_cell=True,
        )

    def on_depot_step_arrived(
        self,
        vid: int,
        r: int,
        p: int,
        now: float,
        start_mover_fn: Any,
        done_event_name: str,
        on_head_ready_fn: Any,
    ) -> None:
        """Vehicle arrived at bay (r, p): roll forward sequentially if (r, p-1) is free, else park."""
        self.lane_slots[r][p] = vid
        self.veh_lane[vid] = r
        self.veh_pos[vid] = p
        front_free = (
            p > 0
            and self.lane_slots[r][p - 1] is None
            and (not self.net.enable_blocking or self.net.cells[self.bay_cids[r][p - 1]].occupant is None)
        )
        if front_free:
            self.veh_mode[vid] = "SHIFTING"
            cids = [self.bay_cids[r][p], self.bay_cids[r][p - 1]]
            steps = self._build_steps(cids, f"{self.fleet} dồn hàng bãi")
            start_mover_fn(
                self.vehicles[vid],
                steps,
                now,
                (done_event_name, (vid, r, p - 1)),
                already_at_first_cell=True,
                keep_last_cell=True,
            )
            return
        self.veh_mode[vid] = "PARKED"
        if self.net.enable_blocking:
            self.net.cells[self.bay_cids[r][p]].occupant = self.parked_tokens[vid]  # type: ignore[assignment]
        if p == 0:
            self.vehicles[vid].available_at = now
            on_head_ready_fn(now)

    def on_bay_released(
        self,
        cid: int,
        mover_vid_name: str,
        now: float,
        start_mover_fn: Any,
        done_event_name: str,
    ) -> None:
        """Triggered when a mover vacates bay cell `cid`; domino-advances trailing parked vehicle."""
        rc = self.bay_to_rc.get(cid)
        if rc is None:
            return
        r, p = rc
        mover_idx = self.vid_by_name.get(mover_vid_name)
        if mover_idx is not None and self.lane_slots[r][p] == mover_idx:
            self.lane_slots[r][p] = None
        if p == 0:
            self.lane_count[r] = max(0, self.lane_count[r] - 1)
        if p + 1 < self.n_cols:
            behind = self.lane_slots[r][p + 1]
            if (
                behind is not None
                and self.veh_mode[behind] == "PARKED"
                and self.veh_pos[behind] == p + 1
                and (not self.net.enable_blocking or self.net.cells[cid].occupant is None)
            ):
                self.veh_mode[behind] = "SHIFTING"
                cids = [self.bay_cids[r][p + 1], cid]
                steps = self._build_steps(cids, f"{self.fleet} dồn hàng bãi")
                start_mover_fn(
                    self.vehicles[behind],
                    steps,
                    now,
                    (done_event_name, (behind, r, p)),
                    already_at_first_cell=True,
                    keep_last_cell=True,
                )
