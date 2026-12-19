"""
Generate procedural 3D glTF 2.0 (.glb) assets, 2D top-down SVG sprites,
manifest.json, and an offline interactive Three.js preview.html for the
AMS 4-line simulation project (ACR, CTU, AMM, AGV + cargo totes/cartons).

Coordinate convention (standard glTF 2.0 right-handed):
  - Units   : meters (1.0 = 1 m)
  - Up axis : +Y (wheels touch floor plane y = 0.0)
  - Forward : +Z (front face / E-Stop / travel direction)
  - Origin  : center of footprint on the ground plane (0, 0, 0)
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import shutil
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

OUT_DIR = Path(__file__).resolve().parent
SVG_DIR = OUT_DIR / "svg"
LIB_DIR = OUT_DIR / "lib"
THREE_SRC_DIR = Path(r"D:\Sandbox\de_an_layout_giam_dien_tich\assets\lib")


# ---------------------------------------------------------------------------
# Color palette & PBR materials (linear sRGB helper)
# ---------------------------------------------------------------------------
def _srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_rgba(code: str, alpha: float = 1.0) -> list[float]:
    code = code.lstrip("#")
    r = _srgb_to_linear(int(code[0:2], 16) / 255.0)
    g = _srgb_to_linear(int(code[2:4], 16) / 255.0)
    b = _srgb_to_linear(int(code[4:6], 16) / 255.0)
    return [round(r, 5), round(g, 5), round(b, 5), alpha]


def hex_rgb(code: str) -> list[float]:
    return hex_rgba(code)[:3]


MATERIALS: dict[str, dict[str, Any]] = {
    "chassis_dark": {"color": "#232830", "metallic": 0.25, "roughness": 0.58},
    "chassis_mid": {"color": "#38414f", "metallic": 0.30, "roughness": 0.50},
    "chassis_light": {"color": "#e9edf2", "metallic": 0.12, "roughness": 0.42},
    "alu_silver": {"color": "#bcc5d0", "metallic": 0.78, "roughness": 0.34},
    "alu_frame": {"color": "#cfd6df", "metallic": 0.68, "roughness": 0.38},
    "steel_dark": {"color": "#4c5664", "metallic": 0.80, "roughness": 0.36},
    "white_powder": {"color": "#f3f5f8", "metallic": 0.08, "roughness": 0.40},
    "rubber_tire": {"color": "#16191e", "metallic": 0.02, "roughness": 0.88},
    "lidar_glass": {"color": "#0d131a", "metallic": 0.15, "roughness": 0.12},
    "estop_red": {"color": "#dc2626", "metallic": 0.05, "roughness": 0.32},
    "safety_yellow": {"color": "#facc15", "metallic": 0.05, "roughness": 0.40},
    "accent_acr": {"color": "#0284c7", "metallic": 0.20, "roughness": 0.38},
    "accent_ctu": {"color": "#2563eb", "metallic": 0.20, "roughness": 0.38},
    "accent_amm": {"color": "#059669", "metallic": 0.20, "roughness": 0.38},
    "accent_agv": {"color": "#ea580c", "metallic": 0.18, "roughness": 0.40},
    "oricon_black": {"color": "#1a1e24", "metallic": 0.04, "roughness": 0.54},
    "oricon_sky": {"color": "#7cc5e3", "metallic": 0.05, "roughness": 0.44},
    "oricon_sky_dark": {"color": "#5aa8c9", "metallic": 0.05, "roughness": 0.48},
    "hudson_orange": {"color": "#ea580c", "metallic": 0.02, "roughness": 0.46},
    "shroud_white": {"color": "#e9edf0", "metallic": 0.06, "roughness": 0.44},
    "paddle_steel": {"color": "#8f98a2", "metallic": 0.62, "roughness": 0.40},
    "paddle_inner": {"color": "#adb5be", "metallic": 0.58, "roughness": 0.42},
    "hole_dark": {"color": "#262d36", "metallic": 0.30, "roughness": 0.72},
    "belt_black": {"color": "#14171c", "metallic": 0.05, "roughness": 0.80},
    "start_green": {"color": "#16a34a", "metallic": 0.05, "roughness": 0.34},
    "tag_yellow": {"color": "#e6c82e", "metallic": 0.02, "roughness": 0.52},
    "tag_text_red": {"color": "#991b1b", "metallic": 0.0, "roughness": 0.60},
    "oricon_blue": {"color": "#1d5fd6", "metallic": 0.04, "roughness": 0.48},
    "oricon_rim": {"color": "#94a3b8", "metallic": 0.06, "roughness": 0.46},
    "tote_black": {"color": "#1c2026", "metallic": 0.04, "roughness": 0.56},
    "tote_lid_grey": {"color": "#9aa3ae", "metallic": 0.05, "roughness": 0.50},
    "cobot_grey": {"color": "#7b8490", "metallic": 0.48, "roughness": 0.34},
    "cobot_joint": {"color": "#4f5865", "metallic": 0.55, "roughness": 0.32},
    "cellcon_dark": {"color": "#374151", "metallic": 0.04, "roughness": 0.54},
    "cellcon_teal": {"color": "#0d9488", "metallic": 0.04, "roughness": 0.48},
    "carton_kraft": {"color": "#c7945c", "metallic": 0.02, "roughness": 0.82},
    "carton_tape": {"color": "#8c6239", "metallic": 0.02, "roughness": 0.58},
    "label_white": {"color": "#f8fafc", "metallic": 0.0, "roughness": 0.72},
    "hmi_screen": {"color": "#1e3a5f", "metallic": 0.10, "roughness": 0.16, "emissive": "#1d4ed8", "em_scale": 0.45},
    "led_blue": {"color": "#38bdf8", "metallic": 0.0, "roughness": 0.20, "emissive": "#2563eb", "em_scale": 1.35},
    "led_cyan": {"color": "#22d3ee", "metallic": 0.0, "roughness": 0.20, "emissive": "#06b6d4", "em_scale": 1.20},
    "led_amber": {"color": "#fbbf24", "metallic": 0.0, "roughness": 0.20, "emissive": "#f59e0b", "em_scale": 1.30},
    "beacon_default": {"color": "#facc15", "metallic": 0.0, "roughness": 0.22, "emissive": "#eab308", "em_scale": 1.25},
    "beacon_green": {"color": "#34d399", "metallic": 0.0, "roughness": 0.22, "emissive": "#10b981", "em_scale": 1.25},
    "agv_yellow": {"color": "#facc15", "metallic": 0.10, "roughness": 0.38},
    "agv_blue_tote": {"color": "#1e62d8", "metallic": 0.04, "roughness": 0.46},
    "agv_blue_lid": {"color": "#3b82f6", "metallic": 0.05, "roughness": 0.42},
    "fork_red": {"color": "#b91c1c", "metallic": 0.35, "roughness": 0.40},
    "pulley_orange": {"color": "#d97706", "metallic": 0.28, "roughness": 0.42},
    "esd_green": {"color": "#159947", "metallic": 0.04, "roughness": 0.56},
    "danpla_teal": {"color": "#134e4a", "metallic": 0.04, "roughness": 0.62},
    "shelf_teal": {"color": "#0f8a81", "metallic": 0.06, "roughness": 0.50},
    "portal_navy": {"color": "#1e3a8a", "metallic": 0.38, "roughness": 0.44},
    "conveyor_cream": {"color": "#e5e3db", "metallic": 0.14, "roughness": 0.44},
    "cellcon_orange": {"color": "#ea8c15", "metallic": 0.04, "roughness": 0.48},
    "uniform_shirt": {"color": "#d6dde6", "metallic": 0.02, "roughness": 0.76},
    "uniform_navy": {"color": "#1e293b", "metallic": 0.02, "roughness": 0.80},
    "cap_blue": {"color": "#2563eb", "metallic": 0.02, "roughness": 0.70},
    "skin_tone": {"color": "#eab691", "metallic": 0.01, "roughness": 0.72},
    "gia_ori_sky": {"color": "#38bdf8", "metallic": 0.14, "roughness": 0.42},
    "cellcon_clear": {"color": "#e0f2fe", "metallic": 0.04, "roughness": 0.26},
    "cross_purple": {"color": "#7c3aed", "metallic": 0.28, "roughness": 0.42},
}


# ---------------------------------------------------------------------------
# Pure-NumPy triangle mesh primitives (flat & smooth shading)
# ---------------------------------------------------------------------------
def _rot_matrix(rx: float = 0.0, ry: float = 0.0, rz: float = 0.0) -> np.ndarray:
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    mx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]], dtype=np.float32)
    my = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], dtype=np.float32)
    mz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]], dtype=np.float32)
    return mz @ my @ mx


def _transform(
    pos: np.ndarray,
    nrm: np.ndarray,
    center: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> tuple[np.ndarray, np.ndarray]:
    if rot != (0.0, 0.0, 0.0):
        rm = _rot_matrix(*rot)
        pos = pos @ rm.T
        nrm = nrm @ rm.T
    c = np.asarray(center, dtype=np.float32)
    return (pos + c).astype(np.float32), nrm.astype(np.float32)


def prim_box(
    sx: float,
    sy: float,
    sz: float,
    center: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    faces = [
        ((0, 0, 1), [(-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]),
        ((0, 0, -1), [(hx, -hy, -hz), (-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz)]),
        ((1, 0, 0), [(hx, -hy, hz), (hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz)]),
        ((-1, 0, 0), [(-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz), (-hx, hy, -hz)]),
        ((0, 1, 0), [(-hx, hy, hz), (hx, hy, hz), (hx, hy, -hz), (-hx, hy, -hz)]),
        ((0, -1, 0), [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz)]),
    ]
    pos_list: list[tuple[float, float, float]] = []
    nrm_list: list[tuple[float, float, float]] = []
    idx_list: list[int] = []
    for n, verts in faces:
        base = len(pos_list)
        pos_list.extend(verts)
        nrm_list.extend([n] * 4)
        idx_list.extend([base, base + 1, base + 2, base, base + 2, base + 3])
    pos, nrm = _transform(np.array(pos_list, dtype=np.float32), np.array(nrm_list, dtype=np.float32), center, rot)
    return pos, nrm, np.array(idx_list, dtype=np.uint32)


def prim_rounded_box(
    sx: float,
    sy: float,
    sz: float,
    radius: float,
    segments: int = 4,
    center: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Box with vertical rounded corners along Y."""
    r = min(radius, sx * 0.45, sz * 0.45)
    hx, hz = sx * 0.5 - r, sz * 0.5 - r
    hy = sy * 0.5
    corners = [(hx, hz, 0.0), (-hx, hz, math.pi * 0.5), (-hx, -hz, math.pi), (hx, -hz, math.pi * 1.5)]
    ring: list[tuple[float, float, float, float]] = []
    for cx, cz, a0 in corners:
        for i in range(segments + 1):
            ang = a0 + (math.pi * 0.5) * (i / segments)
            nx, nz = math.cos(ang), math.sin(ang)
            ring.append((cx + r * nx, cz + r * nz, nx, nz))
    n_pts = len(ring)
    pos_list: list[tuple[float, float, float]] = []
    nrm_list: list[tuple[float, float, float]] = []
    idx_list: list[int] = []
    # Side wall (CCW viewed from outside with Y up: ring goes +X -> +Z so flip quad winding)
    for i in range(n_pts):
        x0, z0, nx0, nz0 = ring[i]
        x1, z1, nx1, nz1 = ring[(i + 1) % n_pts]
        base = len(pos_list)
        pos_list.extend([(x0, -hy, z0), (x0, hy, z0), (x1, hy, z1), (x1, -hy, z1)])
        nrm_list.extend([(nx0, 0.0, nz0), (nx0, 0.0, nz0), (nx1, 0.0, nz1), (nx1, 0.0, nz1)])
        idx_list.extend([base, base + 1, base + 2, base, base + 2, base + 3])
    # Top cap (+Y)
    top_c = len(pos_list)
    pos_list.append((0.0, hy, 0.0))
    nrm_list.append((0.0, 1.0, 0.0))
    for x0, z0, _, _ in ring:
        pos_list.append((x0, hy, z0))
        nrm_list.append((0.0, 1.0, 0.0))
    for i in range(n_pts):
        idx_list.extend([top_c, top_c + 1 + ((i + 1) % n_pts), top_c + 1 + i])
    # Bottom cap (-Y)
    bot_c = len(pos_list)
    pos_list.append((0.0, -hy, 0.0))
    nrm_list.append((0.0, -1.0, 0.0))
    for x0, z0, _, _ in ring:
        pos_list.append((x0, -hy, z0))
        nrm_list.append((0.0, -1.0, 0.0))
    for i in range(n_pts):
        idx_list.extend([bot_c, bot_c + 1 + i, bot_c + 1 + ((i + 1) % n_pts)])
    pos, nrm = _transform(np.array(pos_list, dtype=np.float32), np.array(nrm_list, dtype=np.float32), center)
    return pos, nrm, np.array(idx_list, dtype=np.uint32)


def prim_cylinder(
    r_bottom: float,
    r_top: float,
    height: float,
    segments: int = 18,
    center: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cylinder/frustum centered along Y axis."""
    hy = height * 0.5
    slope = (r_bottom - r_top) / max(height, 1e-6)
    n_len = math.hypot(1.0, slope)
    ny_side = slope / n_len
    nr_side = 1.0 / n_len
    pos_list: list[tuple[float, float, float]] = []
    nrm_list: list[tuple[float, float, float]] = []
    idx_list: list[int] = []
    for i in range(segments + 1):
        ang = 2.0 * math.pi * (i / segments)
        ca, sa = math.cos(ang), math.sin(ang)
        pos_list.append((r_bottom * ca, -hy, r_bottom * sa))
        nrm_list.append((nr_side * ca, ny_side, nr_side * sa))
        pos_list.append((r_top * ca, hy, r_top * sa))
        nrm_list.append((nr_side * ca, ny_side, nr_side * sa))
    for i in range(segments):
        b = i * 2
        idx_list.extend([b, b + 1, b + 3, b, b + 3, b + 2])
    # Top cap
    if r_top > 1e-5:
        tc = len(pos_list)
        pos_list.append((0.0, hy, 0.0))
        nrm_list.append((0.0, 1.0, 0.0))
        for i in range(segments):
            ang = 2.0 * math.pi * (i / segments)
            pos_list.append((r_top * math.cos(ang), hy, r_top * math.sin(ang)))
            nrm_list.append((0.0, 1.0, 0.0))
        for i in range(segments):
            idx_list.extend([tc, tc + 1 + ((i + 1) % segments), tc + 1 + i])
    # Bottom cap
    if r_bottom > 1e-5:
        bc = len(pos_list)
        pos_list.append((0.0, -hy, 0.0))
        nrm_list.append((0.0, -1.0, 0.0))
        for i in range(segments):
            ang = 2.0 * math.pi * (i / segments)
            pos_list.append((r_bottom * math.cos(ang), -hy, r_bottom * math.sin(ang)))
            nrm_list.append((0.0, -1.0, 0.0))
        for i in range(segments):
            idx_list.extend([bc, bc + 1 + i, bc + 1 + ((i + 1) % segments)])
    pos, nrm = _transform(np.array(pos_list, dtype=np.float32), np.array(nrm_list, dtype=np.float32), center, rot)
    return pos, nrm, np.array(idx_list, dtype=np.uint32)


def prim_sphere(
    radius: float,
    rings: int = 10,
    sectors: int = 16,
    center: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    pos_list: list[tuple[float, float, float]] = []
    nrm_list: list[tuple[float, float, float]] = []
    idx_list: list[int] = []
    for r in range(rings + 1):
        phi = math.pi * (r / rings)
        sp, cp = math.sin(phi), math.cos(phi)
        for s in range(sectors + 1):
            th = 2.0 * math.pi * (s / sectors)
            nx, ny, nz = sp * math.cos(th), cp, sp * math.sin(th)
            pos_list.append((radius * nx, radius * ny, radius * nz))
            nrm_list.append((nx, ny, nz))
    stride = sectors + 1
    for r in range(rings):
        for s in range(sectors):
            a = r * stride + s
            b = a + stride
            idx_list.extend([a, a + 1, b, a + 1, b + 1, b])
    pos, nrm = _transform(np.array(pos_list, dtype=np.float32), np.array(nrm_list, dtype=np.float32), center)
    return pos, nrm, np.array(idx_list, dtype=np.uint32)


def prim_strut(
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    thickness: float,
    cylindrical: bool = False,
    segments: int = 12,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Box or cylinder spanning cleanly from 3D point p0 to p1."""
    v0 = np.array(p0, dtype=np.float64)
    v1 = np.array(p1, dtype=np.float64)
    d = v1 - v0
    length = float(np.linalg.norm(d))
    if length < 1e-6:
        return prim_box(thickness, thickness, thickness, p0)
    mid = tuple(((v0 + v1) * 0.5).tolist())
    u = d / length
    y_axis = np.array([0.0, 1.0, 0.0], dtype=np.float64)
    dot = float(np.clip(np.dot(y_axis, u), -1.0, 1.0))
    if dot > 0.999999:
        rm = np.eye(3, dtype=np.float32)
    elif dot < -0.999999:
        rm = _rot_matrix(rx=math.pi)
    else:
        axis = np.cross(y_axis, u)
        axis /= np.linalg.norm(axis)
        ang = math.acos(dot)
        kx, ky, kz = axis
        kmat = np.array([[0, -kz, ky], [kz, 0, -kx], [-ky, kx, 0]], dtype=np.float64)
        rm = (np.eye(3) + math.sin(ang) * kmat + (1.0 - math.cos(ang)) * (kmat @ kmat)).astype(np.float32)
    if cylindrical:
        pos, nrm, idx = prim_cylinder(thickness, thickness, length, segments=segments)
    else:
        pos, nrm, idx = prim_box(thickness, length, thickness)
    pos = (pos @ rm.T + np.asarray(mid, dtype=np.float32)).astype(np.float32)
    nrm = (nrm @ rm.T).astype(np.float32)
    return pos, nrm, idx


# ---------------------------------------------------------------------------
# Hierarchical glTF 2.0 Scene Builder & Binary (.glb) Serializer
# ---------------------------------------------------------------------------
@dataclass
class SceneNode:
    name: str
    translation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 1.0)
    parts: dict[str, list[tuple[np.ndarray, np.ndarray, np.ndarray]]] = field(default_factory=dict)
    children: list[SceneNode] = field(default_factory=list)

    def add(self, mat: str, geom: tuple[np.ndarray, np.ndarray, np.ndarray]) -> None:
        self.parts.setdefault(mat, []).append(geom)

    def box(
        self,
        mat: str,
        sx: float,
        sy: float,
        sz: float,
        center: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> None:
        self.add(mat, prim_box(sx, sy, sz, center, rot))

    def rbox(
        self,
        mat: str,
        sx: float,
        sy: float,
        sz: float,
        radius: float,
        center: tuple[float, float, float] = (0.0, 0.0, 0.0),
        segments: int = 4,
    ) -> None:
        self.add(mat, prim_rounded_box(sx, sy, sz, radius, segments=segments, center=center))

    def cyl(
        self,
        mat: str,
        rb: float,
        rt: float,
        h: float,
        center: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        segments: int = 16,
    ) -> None:
        self.add(mat, prim_cylinder(rb, rt, h, segments=segments, center=center, rot=rot))

    def sphere(
        self,
        mat: str,
        r: float,
        center: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rings: int = 9,
        sectors: int = 14,
    ) -> None:
        self.add(mat, prim_sphere(r, rings=rings, sectors=sectors, center=center))

    def strut(
        self,
        mat: str,
        p0: tuple[float, float, float],
        p1: tuple[float, float, float],
        thickness: float,
        cylindrical: bool = False,
        segments: int = 12,
    ) -> None:
        self.add(mat, prim_strut(p0, p1, thickness, cylindrical=cylindrical, segments=segments))

    def child(
        self,
        name: str,
        translation: tuple[float, float, float] = (0.0, 0.0, 0.0),
        euler: tuple[float, float, float] | None = None,
    ) -> SceneNode:
        quat = (0.0, 0.0, 0.0, 1.0)
        if euler is not None:
            quat = _euler_xyz_to_quat(*euler)
        node = SceneNode(name=name, translation=translation, rotation=quat)
        self.children.append(node)
        return node


def _euler_xyz_to_quat(rx: float, ry: float, rz: float) -> tuple[float, float, float, float]:
    cx, sx = math.cos(rx * 0.5), math.sin(rx * 0.5)
    cy, sy = math.cos(ry * 0.5), math.sin(ry * 0.5)
    cz, sz = math.cos(rz * 0.5), math.sin(rz * 0.5)
    return (
        round(sx * cy * cz + cx * sy * sz, 6),
        round(cx * sy * cz - sx * cy * sz, 6),
        round(cx * cy * sz + sx * sy * cz, 6),
        round(cx * cy * cz - sx * sy * sz, 6),
    )


def export_glb(root: SceneNode, path: Path) -> dict[str, Any]:
    """Serialize SceneNode hierarchy to a standards-compliant glTF 2.0 .glb file."""
    bin_buf = bytearray()
    buffer_views: list[dict[str, Any]] = []
    accessors: list[dict[str, Any]] = []
    mat_index: dict[str, int] = {}
    materials_out: list[dict[str, Any]] = []
    meshes_out: list[dict[str, Any]] = []
    nodes_out: list[dict[str, Any]] = []
    total_verts = 0
    total_tris = 0

    def get_mat(mat_key: str) -> int:
        if mat_key in mat_index:
            return mat_index[mat_key]
        spec = MATERIALS[mat_key]
        mdef: dict[str, Any] = {
            "name": mat_key,
            "pbrMetallicRoughness": {
                "baseColorFactor": hex_rgba(spec["color"]),
                "metallicFactor": spec["metallic"],
                "roughnessFactor": spec["roughness"],
            },
        }
        if "emissive" in spec:
            sc = float(spec.get("em_scale", 1.0))
            mdef["emissiveFactor"] = [round(min(1.0, v * sc), 5) for v in hex_rgb(spec["emissive"])]
        idx = len(materials_out)
        materials_out.append(mdef)
        mat_index[mat_key] = idx
        return idx

    def append_view(raw: bytes, target: int) -> int:
        while len(bin_buf) % 4 != 0:
            bin_buf.append(0)
        offset = len(bin_buf)
        bin_buf.extend(raw)
        bv_idx = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(raw), "target": target})
        return bv_idx

    def visit(node: SceneNode, world_offset: np.ndarray) -> tuple[int, list[np.ndarray]]:
        nonlocal total_verts, total_tris
        cur_pos = world_offset + np.array(node.translation, dtype=np.float32)
        ndict: dict[str, Any] = {"name": node.name}
        if node.translation != (0.0, 0.0, 0.0):
            ndict["translation"] = [round(float(v), 5) for v in node.translation]
        if node.rotation != (0.0, 0.0, 0.0, 1.0):
            ndict["rotation"] = [round(float(v), 6) for v in node.rotation]
        bounds_pts: list[np.ndarray] = []

        if node.parts:
            primitives: list[dict[str, Any]] = []
            for mat_key, geoms in node.parts.items():
                p_chunks, n_chunks, i_chunks = [], [], []
                v_off = 0
                for g_pos, g_nrm, g_idx in geoms:
                    p_chunks.append(g_pos)
                    n_chunks.append(g_nrm)
                    i_chunks.append(g_idx + v_off)
                    v_off += g_pos.shape[0]
                pos = np.concatenate(p_chunks, axis=0).astype("<f4")
                nrm = np.concatenate(n_chunks, axis=0).astype("<f4")
                norms = np.linalg.norm(nrm, axis=1, keepdims=True)
                nrm = np.divide(nrm, np.maximum(norms, 1e-8)).astype("<f4")
                idx = np.concatenate(i_chunks, axis=0).astype("<u4")
                total_verts += int(pos.shape[0])
                total_tris += int(idx.shape[0] // 3)
                pmin = pos.min(axis=0).tolist()
                pmax = pos.max(axis=0).tolist()
                bounds_pts.append(np.array([pmin, pmax], dtype=np.float32) + cur_pos)

                bv_p = append_view(pos.tobytes(), 34962)
                bv_n = append_view(nrm.tobytes(), 34962)
                bv_i = append_view(idx.tobytes(), 34963)
                acc_p = len(accessors)
                accessors.append({
                    "bufferView": bv_p,
                    "componentType": 5126,
                    "count": int(pos.shape[0]),
                    "type": "VEC3",
                    "min": [round(float(v), 5) for v in pmin],
                    "max": [round(float(v), 5) for v in pmax],
                })
                acc_n = len(accessors)
                accessors.append({
                    "bufferView": bv_n,
                    "componentType": 5126,
                    "count": int(nrm.shape[0]),
                    "type": "VEC3",
                })
                acc_i = len(accessors)
                accessors.append({
                    "bufferView": bv_i,
                    "componentType": 5125,
                    "count": int(idx.shape[0]),
                    "type": "SCALAR",
                    "min": [0],
                    "max": [int(idx.max())],
                })
                primitives.append({
                    "attributes": {"POSITION": acc_p, "NORMAL": acc_n},
                    "indices": acc_i,
                    "material": get_mat(mat_key),
                })
            mesh_idx = len(meshes_out)
            meshes_out.append({"name": f"{node.name}_mesh", "primitives": primitives})
            ndict["mesh"] = mesh_idx

        my_idx = len(nodes_out)
        nodes_out.append(ndict)
        child_indices: list[int] = []
        for ch in node.children:
            c_idx, c_pts = visit(ch, cur_pos)
            child_indices.append(c_idx)
            bounds_pts.extend(c_pts)
        if child_indices:
            ndict["children"] = child_indices
        return my_idx, bounds_pts

    root_idx, all_pts = visit(root, np.zeros(3, dtype=np.float32))
    while len(bin_buf) % 4 != 0:
        bin_buf.append(0)

    gltf: dict[str, Any] = {
        "asset": {
            "version": "2.0",
            "generator": "PM_mophongLayoutAMS procedural glTF 2.0 builder",
        },
        "scene": 0,
        "scenes": [{"name": root.name, "nodes": [root_idx]}],
        "nodes": nodes_out,
        "meshes": meshes_out,
        "materials": materials_out,
        "bufferViews": buffer_views,
        "accessors": accessors,
        "buffers": [{"byteLength": len(bin_buf)}],
    }
    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4 != 0:
        json_bytes += b" "

    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_buf)
    header = struct.pack("<III", 0x46546C67, 2, total_len)
    j_chunk = struct.pack("<II", len(json_bytes), 0x4E4F534A) + json_bytes
    b_chunk = struct.pack("<II", len(bin_buf), 0x004E4942) + bytes(bin_buf)
    glb_bytes = header + j_chunk + b_chunk
    path.write_bytes(glb_bytes)

    stacked = np.concatenate(all_pts, axis=0)
    bmin = stacked.min(axis=0)
    bmax = stacked.max(axis=0)
    size = bmax - bmin
    return {
        "file": path.name,
        "bytes": len(glb_bytes),
        "sha256": hashlib.sha256(glb_bytes).hexdigest()[:16],
        "vertices": total_verts,
        "triangles": total_tris,
        "nodes": len(nodes_out),
        "materials": len(materials_out),
        "size_m": {"x_width": round(float(size[0]), 3), "y_height": round(float(size[1]), 3), "z_length": round(float(size[2]), 3)},
        "min_y": round(float(bmin[1]), 4),
    }


# ---------------------------------------------------------------------------
# Reusable sub-assemblies (wheels, AMR base, totes, cartons, beacon)
# ---------------------------------------------------------------------------
def add_wheels(node: SceneNode, width: float, length: float, drive_r: float = 0.08, caster_r: float = 0.045) -> None:
    """Two central differential drive wheels + four corner swivel casters resting on y=0."""
    wx = width * 0.5 - 0.045
    rot_x = (0.0, 0.0, math.pi * 0.5)
    for sx in (-1.0, 1.0):
        node.cyl("rubber_tire", drive_r, drive_r, 0.055, (sx * wx, drive_r, 0.0), rot=rot_x, segments=18)
        node.cyl("alu_silver", drive_r * 0.52, drive_r * 0.52, 0.06, (sx * wx, drive_r, 0.0), rot=rot_x, segments=12)
    cx = width * 0.5 - 0.11
    cz = length * 0.5 - 0.15
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            node.cyl("rubber_tire", caster_r, caster_r, 0.032, (sx * cx, caster_r, sz * cz), rot=rot_x, segments=12)
            node.box("steel_dark", 0.042, 0.03, 0.042, (sx * cx, caster_r * 2.0 + 0.008, sz * cz))


def add_amr_base(
    node: SceneNode,
    width: float,
    length: float,
    height: float,
    clearance: float,
    accent_mat: str,
    led_mat: str,
    top_mat: str = "alu_silver",
    body_mat: str = "chassis_dark",
    corner_r: float = 0.075,
) -> float:
    """Industrial rounded AMR chassis with dual LiDAR pockets, LED strips, and E-Stop."""
    body_h = height - clearance - 0.018
    body_cy = clearance + body_h * 0.5
    add_wheels(node, width, length)
    node.rbox(body_mat, width, body_h, length, corner_r, (0.0, body_cy, 0.0))
    # Top brushed metal deck plate
    deck_y = clearance + body_h + 0.009
    node.rbox(top_mat, width + 0.008, 0.018, length + 0.008, corner_r, (0.0, deck_y, 0.0))
    # Side color accent stripe
    stripe_h = 0.034
    for sx in (-1.0, 1.0):
        node.box(accent_mat, 0.008, stripe_h, length * 0.72, (sx * (width * 0.5 + 0.002), body_cy + 0.028, 0.0))
    # Recessed LiDAR sensor bays (front & rear)
    lidar_w = min(0.24, width * 0.36)
    for sz in (-1.0, 1.0):
        z_face = sz * (length * 0.5)
        node.box("lidar_glass", lidar_w, 0.056, 0.014, (0.0, clearance + 0.062, z_face))
        node.cyl("safety_yellow", 0.018, 0.018, 0.036, (0.0, clearance + 0.062, z_face - sz * 0.008), segments=10)
        # Dual corner safety LED light bars near skirt bottom
        for sx in (-1.0, 1.0):
            node.box(led_mat, width * 0.22, 0.018, 0.010, (sx * (width * 0.30), clearance + 0.028, z_face + sz * 0.001))
    # Front E-Stop mushroom button + yellow collar + power switch
    fz = length * 0.5
    ex = width * 0.22
    ey = body_cy + 0.025
    rot_f = (math.pi * 0.5, 0.0, 0.0)
    node.cyl("safety_yellow", 0.029, 0.029, 0.010, (ex, ey, fz + 0.004), rot=rot_f, segments=14)
    node.cyl("estop_red", 0.020, 0.022, 0.022, (ex, ey, fz + 0.016), rot=rot_f, segments=14)
    node.box("alu_silver", 0.036, 0.024, 0.008, (-ex * 0.85, ey, fz + 0.002))
    return height


def add_oricon_tote(
    node: SceneNode,
    sx: float = 0.53,
    sy: float = 0.31,
    sz: float = 0.366,
    base_y: float = 0.0,
    body_mat: str = "oricon_black",
    rim_mat: str = "oricon_sky",
    open_lids: bool = False,
    closed_lid: bool = False,
    hudson_tags: bool = True,
) -> None:
    """Ribbed Kyocera KDTVN folding tote (black ribbed body + sky-blue hinged lid + orange HUDSON tag)."""
    wall = 0.016
    cy = base_y + sy * 0.5
    # Hollow open-top walls + bottom floor lip
    node.box(body_mat, sx + 0.008, 0.020, sz + 0.008, (0.0, base_y + 0.010, 0.0))
    for sz_s in (-1.0, 1.0):
        node.box(body_mat, sx, sy, wall, (0.0, cy, sz_s * (sz * 0.5 - wall * 0.5)))
    for sx_s in (-1.0, 1.0):
        node.box(body_mat, wall, sy, sz - 2 * wall, (sx_s * (sx * 0.5 - wall * 0.5), cy, 0.0))
    # Mid horizontal folding hinge belt
    node.box("chassis_dark", sx + 0.012, 0.018, sz + 0.012, (0.0, cy, 0.0))
    # Vertical structural ribs along long faces (±Z) and short corner pillars (±X)
    for frac in (-0.42, -0.22, 0.0, 0.22, 0.42):
        for sz_s in (-1.0, 1.0):
            node.box(body_mat, 0.015, sy * 0.84, 0.010, (frac * sx, cy, sz_s * (sz * 0.5 + 0.003)))
    for frac in (-0.36, 0.36):
        for sx_s in (-1.0, 1.0):
            node.box(body_mat, 0.010, sy * 0.84, 0.016, (sx_s * (sx * 0.5 + 0.003), cy, frac * sz))
    # Upper rim collar (light sky-blue on real KDTVN Oricon, ~5.5 cm deep)
    rim_h = 0.048
    ry = base_y + sy - rim_h * 0.5
    for sz_s in (-1.0, 1.0):
        node.box(rim_mat, sx + 0.016, rim_h, 0.024, (0.0, ry, sz_s * (sz * 0.5 - 0.005)))
    for sx_s in (-1.0, 1.0):
        node.box(rim_mat, 0.024, rim_h, sz + 0.016, (sx_s * (sx * 0.5 - 0.005), ry, 0.0))
    # Signature interlocking crocodile lid when closed (ref: IMG_20260928_104036.jpg)
    if closed_lid and not open_lids:
        lid_y = base_y + sy + 0.006
        node.box(rim_mat, sx + 0.006, 0.012, sz + 0.006, (0.0, lid_y, 0.0))
        # Raised interlocking teeth ribs down the center seam
        for frac in (-0.32, -0.10, 0.12, 0.34):
            node.box("oricon_sky_dark", sx * 0.14, 0.008, 0.042, (frac * sx, lid_y + 0.008, 0.012))
            node.box(rim_mat, sx * 0.14, 0.008, 0.042, ((frac - 0.08) * sx, lid_y + 0.008, -0.012))
        for sz_s in (-0.30, 0.30):
            node.box("oricon_sky_dark", sx * 0.88, 0.007, 0.016, (0.0, lid_y + 0.007, sz_s * sz))
    # Signature orange HUDSON badge on sky-blue rim collar + white QR/Kanban labels on black body
    if hudson_tags:
        for sz_s in (-1.0, 1.0):
            node.box("hudson_orange", 0.088, 0.028, 0.004, (-sx * 0.24, ry, sz_s * (sz * 0.5 + 0.008)))
            node.box("oricon_sky_dark", 0.092, 0.032, 0.003, (sx * 0.22, ry, sz_s * (sz * 0.5 + 0.0075)))
        for sx_s in (-1.0, 1.0):
            node.box("hudson_orange", 0.004, 0.028, 0.082, (sx_s * (sx * 0.5 + 0.008), ry, sz * 0.22))
            node.box("label_white", 0.004, 0.092, 0.088, (sx_s * (sx * 0.5 + 0.005), cy - 0.01, -sz * 0.08))
            node.box("label_white", 0.004, 0.072, 0.068, (sx_s * (sx * 0.5 + 0.005), cy + 0.005, sz * 0.28))
            node.box("hole_dark", 0.005, 0.012, 0.058, (sx_s * (sx * 0.5 + 0.0055), cy - 0.038, -sz * 0.08))
    node.box("label_white", 0.105, 0.068, 0.004, (0.0, cy + 0.032, sz * 0.5 + 0.007))
    node.box("hole_dark", 0.072, 0.014, 0.005, (0.0, cy + 0.018, sz * 0.5 + 0.0075))
    node.box("label_white", 0.105, 0.068, 0.004, (0.0, cy + 0.032, -sz * 0.5 - 0.007))
    # Optional hinged crocodile lids folded open upward along ±X long sides (like Kyocera AMM ref)
    if open_lids:
        lid_w = sx * 0.48
        tilt = math.radians(74.0)
        for sx_s in (-1.0, 1.0):
            hinge_x = sx_s * (sx * 0.5)
            ly = base_y + sy + lid_w * 0.5 * math.sin(tilt)
            lx = hinge_x + sx_s * (lid_w * 0.5 * math.cos(tilt))
            node.box(rim_mat, lid_w, 0.012, sz * 0.96, (lx, ly, 0.0), rot=(0.0, 0.0, sx_s * tilt))
            for frac in (-0.30, 0.0, 0.30):
                node.box("alu_silver", lid_w * 0.85, 0.018, 0.010, (lx, ly, frac * sz), rot=(0.0, 0.0, sx_s * tilt))


def add_cellcon_box(
    node: SceneNode,
    sx: float = 0.22,
    sy: float = 0.13,
    sz: float = 0.17,
    base_y: float = 0.0,
    mat: str = "cellcon_dark",
) -> None:
    """Compact open-top ESD parts picking bin (Cellcon) resting on base_y."""
    wall = 0.011
    cy = base_y + sy * 0.5
    node.box(mat, sx, 0.012, sz, (0.0, base_y + 0.006, 0.0))
    node.box(mat, sx, sy, wall, (0.0, cy, -sz * 0.5 + wall * 0.5))
    node.box(mat, sx, sy * 0.62, wall, (0.0, base_y + sy * 0.31, sz * 0.5 - wall * 0.5))
    for sx_s in (-1.0, 1.0):
        node.box(mat, wall, sy, sz - 2 * wall, (sx_s * (sx * 0.5 - wall * 0.5), cy, 0.0))
    # Hollow 3-sided upper rim + lowered front pick lip
    ry = base_y + sy - 0.006
    node.box("alu_silver", sx + 0.006, 0.012, 0.015, (0.0, ry, -sz * 0.5 + 0.005))
    for sx_s in (-1.0, 1.0):
        node.box("alu_silver", 0.015, 0.012, sz + 0.004, (sx_s * (sx * 0.5 - 0.005), ry, 0.0))
    node.box("alu_silver", sx + 0.004, 0.010, 0.014, (0.0, base_y + sy * 0.62, sz * 0.5 - 0.005))
    node.box("label_white", 0.068, 0.032, 0.003, (0.0, base_y + sy * 0.33, sz * 0.5 + 0.002))


def add_non_oricon_carton(
    node: SceneNode,
    sx: float = 0.38,
    sy: float = 0.29,
    sz: float = 0.35,
    base_y: float = 0.0,
) -> None:
    """Corrugated cardboard carton (non-Oricon) with tape seam and shipping label."""
    cy = base_y + sy * 0.5
    node.box("carton_kraft", sx, sy, sz, (0.0, cy, 0.0))
    # Packing tape strip across top + wrapped slightly over left/right faces
    node.box("carton_tape", sx + 0.004, 0.004, 0.048, (0.0, base_y + sy + 0.001, 0.0))
    for sx_s in (-1.0, 1.0):
        node.box("carton_tape", 0.004, 0.055, 0.048, (sx_s * (sx * 0.5 + 0.001), base_y + sy - 0.026, 0.0))
    # Shipping barcode label
    node.box("label_white", 0.10, 0.068, 0.003, (sx * 0.18, cy + 0.03, sz * 0.5 + 0.002))
    node.box("chassis_dark", 0.072, 0.014, 0.004, (sx * 0.18, cy + 0.018, sz * 0.5 + 0.003))


def add_beacon(node: SceneNode, pos: tuple[float, float, float], mat: str = "beacon_default", radius: float = 0.038) -> None:
    bx, by, bz = pos
    node.cyl("steel_dark", radius * 1.15, radius * 1.05, 0.026, (bx, by + 0.013, bz), segments=14)
    node.cyl(mat, radius, radius, 0.064, (bx, by + 0.058, bz), segments=14)
    node.cyl("chassis_dark", radius, radius * 0.88, 0.016, (bx, by + 0.098, bz), segments=14)


def add_paddle_fork_unit(node: SceneNode, base_y: float = 0.0, tote_span_z: float = 0.38, arm_len_x: float = 0.62) -> None:
    """
    Shared Kyocera KDTVN telescopic twin side-paddle extraction fork seen on both
    ACR #42 (IMG_20260928_111437) and CTU #128 (IMG_20260928_104532 / 104538):
    dual perforated steel vertical side plates, linear guide rails, base carriage,
    and slender inverted-U guide arches arching above the plate tops.
    """
    pz = tote_span_z * 0.5 + 0.028
    plate_h = 0.205
    # Two cross floor support rails tying left & right telescopic paddle cheeks
    for sx_s in (-0.25, 0.25):
        node.box("alu_silver", 0.036, 0.022, tote_span_z + 0.08, (sx_s, base_y - 0.011, 0.0))
    for sz_s in (-1.0, 1.0):
        zc = sz_s * pz
        # Bottom linear slide rail + vertical mounting end flanges
        node.box("alu_silver", arm_len_x + 0.04, 0.032, 0.042, (0.0, base_y + 0.008, zc))
        for sx_s in (-1.0, 1.0):
            node.box("alu_frame", 0.022, plate_h + 0.03, 0.048, (sx_s * (arm_len_x * 0.5 + 0.004), base_y + plate_h * 0.5 + 0.015, zc))
        # Inner telescopic sliding steel plate
        node.box("paddle_inner", arm_len_x - 0.02, plate_h, 0.014, (0.0, base_y + plate_h * 0.5 + 0.024, zc - sz_s * 0.012))
        # Outer perforated lightening plate with staggered circular punch holes
        z_out = zc + sz_s * 0.010
        node.box("paddle_steel", arm_len_x, plate_h * 0.90, 0.010, (0.0, base_y + plate_h * 0.48 + 0.024, z_out))
        rot_z = (math.pi * 0.5, 0.0, 0.0)
        for row_y in (0.085, 0.140, 0.188):
            for hx in (-0.23, -0.155, -0.08, -0.005, 0.07, 0.145, 0.22):
                # Real plate has a solid lower sliding shield over the right-front third
                if row_y < 0.145 and hx > 0.04 * sz_s and sz_s > 0:
                    continue
                node.cyl("hole_dark", 0.017, 0.017, 0.013, (hx, base_y + row_y, z_out), rot=rot_z, segments=10)
        # Front sliding protective shield strip mimicking telescoping inner stage
        node.box("paddle_inner", arm_len_x * 0.44, plate_h * 0.52, 0.008, (sz_s * 0.14, base_y + 0.086, z_out + sz_s * 0.006))
        # Lower edge grip lip supporting the Oricon tote flange
        node.box("steel_dark", arm_len_x - 0.02, 0.014, 0.028, (0.0, base_y + 0.018, zc - sz_s * 0.026))
        # Inverted-U slender tubular steel side retainer hoop curving above tote height
        arch_top = base_y + 0.345
        for sx_s in (-0.195, 0.195):
            node.cyl("paddle_inner", 0.0075, 0.0075, arch_top - (base_y + 0.18), (sx_s, (arch_top + base_y + 0.18) * 0.5, zc), segments=8)
        node.cyl("paddle_inner", 0.0075, 0.0075, 0.39, (0.0, arch_top, zc), rot=(0.0, 0.0, math.pi * 0.5), segments=8)


def add_id_and_caution_tags(node: SceneNode, pos_id: tuple[float, float, float], pos_warn: tuple[float, float, float], axis: str = "z") -> None:
    """Signature yellow unit number placard (42 / 128) + white/yellow pinch-hazard sign."""
    if axis == "z":
        node.box("label_white", 0.135, 0.125, 0.005, pos_id)
        node.box("tag_yellow", 0.118, 0.108, 0.007, pos_id)
        node.box("tag_text_red", 0.068, 0.042, 0.009, pos_id)
        node.box("label_white", 0.155, 0.135, 0.005, pos_warn)
        node.box("tag_yellow", 0.120, 0.068, 0.007, (pos_warn[0], pos_warn[1] + 0.016, pos_warn[2]))
        node.box("belt_black", 0.120, 0.028, 0.007, (pos_warn[0], pos_warn[1] - 0.036, pos_warn[2]))
    else:
        node.box("label_white", 0.005, 0.125, 0.135, pos_id)
        node.box("tag_yellow", 0.007, 0.108, 0.118, pos_id)
        node.box("tag_text_red", 0.009, 0.042, 0.068, pos_id)
        node.box("label_white", 0.005, 0.135, 0.155, pos_warn)
        node.box("tag_yellow", 0.007, 0.068, 0.120, (pos_warn[0], pos_warn[1] + 0.016, pos_warn[2]))
        node.box("belt_black", 0.007, 0.028, 0.120, (pos_warn[0], pos_warn[1] - 0.036, pos_warn[2]))


def add_kdtvn_corner_leds(root: SceneNode, width: float, length: float, y: float) -> None:
    """Four royal-blue corner LED bars (named beacon_led so simulation can tint them by state)."""
    leds = root.child("beacon_led")
    for sz_s in (-1.0, 1.0):
        zf = sz_s * (length * 0.5 + 0.002)
        for sx_s in (-1.0, 1.0):
            leds.box("led_blue", 0.088, 0.022, 0.010, (sx_s * (width * 0.36), y, zf))
            leds.box("led_blue", 0.010, 0.022, 0.056, (sx_s * (width * 0.5 + 0.002), y, sz_s * (length * 0.43)))


# ---------------------------------------------------------------------------
# 4 AMS Vehicle Builders
# ---------------------------------------------------------------------------
def build_acr() -> tuple[SceneNode, dict[str, Any]]:
    """
    Autonomous Case-handling Robot (1-to-1) — modeled directly from KDTVN factory photos
    IMG_20260928_103946, 111804, and 111437 (unit #42):
      - Black AMR base with royal-blue corner LED bars & contact bumper.
      - Tall smooth frosted-white 4-sided lower enclosure shroud (y = 0.24..0.88 m) with
        green Start button on left and red E-Stop + red label on right.
      - Slim silver aluminum twin-portal elevator tower (total H ~ 2.60 m) with 4 top corner
        pulleys, 4 vertical black timing belts, and a curved black cable drag chain.
      - Single animated vertical lift carriage with twin perforated steel side-paddle forks
        carrying 1 black/sky-blue KDTVN HUDSON Oricon tote (1-to-1).
    """
    root = SceneNode("ACR_Root")
    w, length = 0.80, 1.04
    base_h = 0.23
    shroud_top = 0.86
    top_y = 2.58

    chassis = root.child("chassis")
    add_wheels(chassis, w, length, drive_r=0.065, caster_r=0.036)
    chassis.rbox("belt_black", w, base_h - 0.03, length, 0.075, (0.0, 0.03 + (base_h - 0.03) * 0.5, 0.0))
    # Subtle rubber lower floor skirt / bumper + metallic collar seam
    chassis.rbox("chassis_mid", w + 0.012, 0.016, length + 0.012, 0.078, (0.0, base_h, 0.0))
    for sz_s in (-1.0, 1.0):
        chassis.box("belt_black", w * 0.72, 0.044, 0.030, (0.0, 0.068, sz_s * (length * 0.5 + 0.014)))

    # Tall frosted-white 4-sided lower shroud enclosing winch & motors (hollow top pocket)
    sh_h = shroud_top - base_h
    sh_cy = base_h + sh_h * 0.5
    wall = 0.022
    for sx_s in (-1.0, 1.0):
        chassis.box("shroud_white", wall, sh_h, length - 0.04, (sx_s * (w * 0.5 - wall * 0.5), sh_cy, 0.0))
    for sz_s in (-1.0, 1.0):
        chassis.box("shroud_white", w - 0.04, sh_h, wall, (0.0, sh_cy, sz_s * (length * 0.5 - wall * 0.5)))
    # Sloped lower front/rear panel strip with green Start button (left) & red E-Stop (right)
    rot_f = (math.pi * 0.5, 0.0, 0.0)
    for sz_s in (-1.0, 1.0):
        zf = sz_s * (length * 0.5)
        chassis.box("alu_silver", w - 0.08, 0.11, 0.012, (0.0, base_h + 0.055, zf))
        chassis.cyl("belt_black", 0.026, 0.026, 0.012, (-sz_s * 0.27, base_h + 0.058, zf + sz_s * 0.008), rot=rot_f, segments=14)
        chassis.cyl("start_green", 0.021, 0.021, 0.018, (-sz_s * 0.27, base_h + 0.058, zf + sz_s * 0.012), rot=rot_f, segments=14)
        chassis.cyl("safety_yellow", 0.025, 0.025, 0.010, (sz_s * 0.31, base_h + 0.066, zf + sz_s * 0.008), rot=rot_f, segments=14)
        chassis.cyl("estop_red", 0.019, 0.020, 0.020, (sz_s * 0.31, base_h + 0.066, zf + sz_s * 0.016), rot=rot_f, segments=14)
        chassis.box("estop_red", 0.058, 0.036, 0.004, (sz_s * 0.24, base_h + 0.042, zf + sz_s * 0.007))
    # Interior floor plate visible inside shroud top
    chassis.box("chassis_mid", w - 0.06, 0.02, length - 0.06, (0.0, 0.42, 0.0))

    # Slim extruded silver aluminum twin-portal elevator tower (y = 0.84..2.58 m)
    mast = root.child("mast_frame")
    px = w * 0.5 - 0.045
    pz = length * 0.5 - 0.048
    bar = 0.026
    h_mast = top_y - 0.44
    cy_mast = 0.44 + h_mast * 0.5
    for sz_s in (-1.0, 1.0):
        zc = sz_s * pz
        # Outer main portal columns + 2 slim inner divider mullions matching IMG_20260928_103946
        for sx_s in (-1.0, 1.0):
            mast.box("alu_frame", bar, h_mast, bar, (sx_s * px, cy_mast, zc))
        for mx in (-0.11, 0.11):
            mast.box("alu_silver", 0.016, top_y - shroud_top, 0.016, (mx, (shroud_top + top_y) * 0.5, zc))
        # Horizontal portal crossbars at lower shroud edge, mid, upper, and crown
        for hy in (1.03, 1.78, top_y):
            mast.box("alu_frame", px * 2 + bar, bar, bar, (0.0, hy, zc))
        # Top corner twin pulley housings + vertical black timing belts
        for sx_s in (-1.0, 1.0):
            bx = sx_s * (px - 0.072)
            mast.box("alu_silver", 0.068, 0.088, 0.038, (bx, top_y - 0.056, zc - sz_s * 0.018))
            mast.cyl("steel_dark", 0.026, 0.026, 0.044, (bx, top_y - 0.060, zc - sz_s * 0.018), rot=rot_f, segments=14)
            mast.box("belt_black", 0.010, top_y - 0.48, 0.016, (bx - sx_s * 0.020, (top_y + 0.44) * 0.5, zc - sz_s * 0.018))
            mast.box("belt_black", 0.010, top_y - 0.48, 0.016, (bx + sx_s * 0.020, (top_y + 0.44) * 0.5, zc - sz_s * 0.018))
    # Top side tie bars (leave left/right faces ±X completely open for lateral tote extraction)
    for sx_s in (-1.0, 1.0):
        mast.box("alu_frame", bar, bar, pz * 2 + bar, (sx_s * px, top_y, 0.0))
        mast.box("alu_frame", 0.018, 0.018, pz * 2, (sx_s * px, 1.78, 0.0))
    # Prominent curved black plastic cable drag chain along rear side (ref: IMG_20260928_111804)
    chain_z = -pz + 0.075
    mast.box("belt_black", 0.068, 1.12, 0.028, (0.20, 0.98, chain_z))
    mast.box("belt_black", 0.068, 0.032, 0.11, (0.20, 1.54, chain_z + 0.048))
    mast.box("belt_black", 0.068, 0.46, 0.028, (0.20, 1.31, chain_z + 0.095))
    # Yellow unit placard (#42) seated flush on y=1.78 crossbar & pinch-hazard sign on y=1.03 bar
    for sz_s in (-1.0, 1.0):
        add_id_and_caution_tags(mast, (0.0, 1.80, sz_s * (pz + 0.016)), (0.0, 1.03, sz_s * (pz + 0.016)), axis="z")

    # Single animated vertical lift carriage holding 1 KDTVN Oricon tote (ref: IMG_20260928_111437)
    lift_y = 1.18
    lift = root.child("telescopic_lift", translation=(0.0, lift_y, 0.0))
    forks = lift.child("fork_extend", translation=(0.0, 0.0, 0.0))
    add_paddle_fork_unit(forks, base_y=0.0, tote_span_z=0.382, arm_len_x=0.64)
    active_cargo = forks.child("cargo_active", translation=(0.0, 0.022, 0.0))
    add_oricon_tote(active_cargo, sx=0.53, sy=0.31, sz=0.366, base_y=0.0, closed_lid=True, hudson_tags=True)

    add_kdtvn_corner_leds(root, w, length, 0.092)

    meta = {
        "role": "Autonomous Case-handling Robot (tỉ lệ 1–1, mẫu xe #42 KDTVN) — quây trắng cao, thang đai răng 4 puly, 1 cụm kẹp kéo má thép đột lỗ lấy/trả Oricon kho AMS",
        "capacity": "1 thùng Oricon đen nắp xanh nhạt (1–1, chu kỳ 340 s lên băng tải)",
        "reference": "IMG_20260928_103946.jpg, 111804.jpg, 111437.jpg",
        "animatable_nodes": ["telescopic_lift", "fork_extend", "cargo_active", "beacon_led"],
        "cargo_slots": [{"name": "cargo_active", "pos_m": [0.0, lift_y + 0.022, 0.0], "note": "Vị trí duy nhất (1–1) trên thang nâng đai răng"}],
    }
    return root, meta


def build_ctu() -> tuple[SceneNode, dict[str, Any]]:
    """
    Carton Transfer Unit (1-to-1 exchange) — modeled directly from KDTVN factory photos
    IMG_20260928_104532, 104538, and 104540 (unit #128):
      - Two-tone AMR base: matte black front/rear noses with glowing royal-blue corner LEDs,
        green Start button & protruding rubber bumper (front), red E-Stop (rear); matte white
        side panels with square light-grey service cover; 4 visible small corner casters.
      - Open slim 4-post silver frame (total H ~ 1.28 m, no top mushroom beacon, no bulky console).
      - Two identical decks equipped with Kyocera twin perforated steel side-paddle fork units:
        upper deck carries 1 FULL black/sky-blue HUDSON Oricon tote (`cargo_slot_full`),
        lower deck stays ready to receive 1 EMPTY Oricon tote (`cargo_slot_empty`).
    """
    root = SceneNode("CTU_Root")
    w, length = 0.78, 1.04
    base_h = 0.24
    top_y = 1.26

    chassis = root.child("chassis")
    add_wheels(chassis, w, length, drive_r=0.058, caster_r=0.032)
    body_h = base_h - 0.036
    body_cy = 0.036 + body_h * 0.5
    # Matte black front/rear noses + matte frosted-white middle side shell (exact #128 color blocking)
    chassis.rbox("belt_black", w, body_h, length, 0.055, (0.0, body_cy, 0.0))
    chassis.box("shroud_white", w + 0.004, body_h + 0.002, length * 0.62, (0.0, body_cy, 0.0))
    # Small grey square access panel on each white side skirt (front corner)
    for sx_s in (-1.0, 1.0):
        chassis.box("alu_frame", 0.008, 0.135, 0.135, (sx_s * (w * 0.5 + 0.004), body_cy, 0.20))
    # Bright silver/white flat top deck plate overhanging slightly
    chassis.rbox("shroud_white", w + 0.016, 0.016, length + 0.016, 0.06, (0.0, base_h, 0.0))
    # Front protruding rubber safety bumper bar + green Start button + KYOCERA label plate + deck mini switch
    fz = length * 0.5
    rot_f = (math.pi * 0.5, 0.0, 0.0)
    chassis.cyl("belt_black", 0.022, 0.022, w * 0.78, (0.0, 0.065, fz + 0.032), rot=(0.0, 0.0, math.pi * 0.5), segments=12)
    for sx_s in (-0.24, 0.24):
        chassis.box("steel_dark", 0.026, 0.022, 0.036, (sx_s, 0.065, fz + 0.014))
    chassis.cyl("start_green", 0.019, 0.019, 0.016, (0.0, body_cy, fz + 0.008), rot=rot_f, segments=14)
    chassis.cyl("estop_red", 0.017, 0.018, 0.018, (-0.18, body_cy + 0.01, fz + 0.009), rot=rot_f, segments=12)
    chassis.box("label_white", 0.12, 0.026, 0.004, (0.08, body_cy + 0.032, fz + 0.004))
    chassis.box("chassis_dark", 0.065, 0.026, 0.085, (0.24, base_h + 0.018, fz - 0.055))
    chassis.box("estop_red", 0.018, 0.012, 0.018, (0.24, base_h + 0.035, fz - 0.04))
    # Rear black face: red E-Stop + red caution decal + white serial tags
    chassis.cyl("estop_red", 0.017, 0.018, 0.018, (-0.08, body_cy + 0.012, -fz - 0.009), rot=rot_f, segments=12)
    chassis.box("estop_red", 0.068, 0.044, 0.004, (-0.18, body_cy + 0.012, -fz - 0.004))
    chassis.box("label_white", 0.056, 0.036, 0.004, (0.06, body_cy - 0.005, -fz - 0.004))
    chassis.box("label_white", 0.056, 0.036, 0.004, (0.14, body_cy - 0.005, -fz - 0.004))

    # Open slim silver perforated-angle 4-post frame sitting slightly behind front bumper margin
    frame = root.child("rack_frame")
    px = w * 0.5 - 0.042
    z_rear = -length * 0.5 + 0.055
    z_front = length * 0.5 - 0.145
    bay_z = (z_rear + z_front) * 0.5
    y_mid = 0.74
    bar = 0.026
    for sx_s in (-1.0, 1.0):
        for zc in (z_rear, z_front):
            frame.box("alu_frame", bar, top_y - base_h, bar, (sx_s * px, (base_h + top_y) * 0.5, zc))
        for hy in (base_h + 0.018, y_mid, top_y):
            frame.box("alu_frame", bar, bar, z_front - z_rear + bar, (sx_s * px, hy, bay_z))
    for zc in (z_rear, z_front):
        for hy in (base_h + 0.018, y_mid, top_y):
            frame.box("alu_frame", px * 2 + bar, bar, bar, (0.0, hy, zc))
    # Yellow ID tag (#128) & pinch-hazard caution sign hung flush underneath top_y=1.26 rail
    add_id_and_caution_tags(frame, (-0.17, 1.188, z_rear - 0.015), (0.08, 1.184, z_rear - 0.015), axis="z")
    add_id_and_caution_tags(frame, (px + 0.015, 1.188, bay_z - 0.16), (px + 0.015, 1.184, bay_z + 0.06), axis="x")

    # Lower deck (y = 0.28 m): EMPTY twin perforated side-paddle fork ready to pull 1 empty Oricon
    y_empty = 0.285
    add_paddle_fork_unit(frame.child("lower_fork", translation=(0.0, y_empty, bay_z)), base_y=0.0, tote_span_z=0.382, arm_len_x=0.62)
    slot_empty = root.child("cargo_slot_empty", translation=(0.0, y_empty + 0.022, bay_z))
    add_oricon_tote(slot_empty, sx=0.53, sy=0.31, sz=0.366, base_y=0.0, closed_lid=False, hudson_tags=True)

    # Upper deck (y = 0.77 m): animated twin perforated side-paddle fork carrying 1 FULL HUDSON Oricon
    y_full = 0.77
    transfer = root.child("transfer_unit", translation=(0.0, y_full, bay_z))
    add_paddle_fork_unit(transfer, base_y=0.0, tote_span_z=0.382, arm_len_x=0.62)
    slot_full = transfer.child("cargo_slot_full", translation=(0.0, 0.022, 0.0))
    add_oricon_tote(slot_full, sx=0.53, sy=0.31, sz=0.366, base_y=0.0, closed_lid=True, hudson_tags=True)

    add_kdtvn_corner_leds(root, w, length, body_cy + 0.018)

    meta = {
        "role": "Carton Transfer Unit (tỉ lệ 1–1, mẫu xe #128 KDTVN) — đế đen/trắng, khung 4 trụ mảnh, 2 tầng kẹp kéo má thép đột lỗ (trên cấp 1 Oricon đầy, dưới thu 1 vỏ rỗng)",
        "capacity": "1 thùng đầy (tầng trên: cargo_slot_full) + 1 vị trí nhận vỏ rỗng (tầng dưới: cargo_slot_empty)",
        "reference": "IMG_20260928_104532.jpg, 104538.jpg, 104540.jpg",
        "animatable_nodes": ["transfer_unit", "cargo_slot_full", "cargo_slot_empty", "beacon_led"],
        "cargo_slots": [
            {"name": "cargo_slot_full", "pos_m": [0.0, round(y_full + 0.022, 3), round(bay_z, 3)], "note": "Tầng trên: cấp 1 thùng Oricon đầy"},
            {"name": "cargo_slot_empty", "pos_m": [0.0, round(y_empty + 0.022, 3), round(bay_z, 3)], "note": "Tầng dưới: thu 1 vỏ Oricon rỗng"},
        ],
    }
    return root, meta


def build_amm() -> tuple[SceneNode, dict[str, Any]]:
    """
    Autonomous Mobile Manipulator — faithfully modeled after Kyocera Detail layout (image6.png):
    dark low AMR base with blue corner LEDs + red E-Stop, stepped aluminum extrusion frame,
    controller PC on middle front shelf, 2 stacked black ribbed large totes with grey crocodile
    lids (upper lid hinged OPEN containing Cellcon boxes), and a metallic-grey 6-axis cobot arm
    with parallel gripper + side vision camera holding an angled dark Cellcon box.
    """
    root = SceneNode("AMM_Root")
    w, length, base_h = 0.68, 1.30, 0.27
    chassis = root.child("chassis")
    deck = add_amr_base(chassis, w, length, base_h, 0.032, "accent_amm", "led_blue", top_mat="alu_silver", body_mat="tote_black", corner_r=0.072)

    # Stepped anodized aluminum 35x35 extrusion frame matching ref_amm.png
    frame = root.child("extrusion_frame")
    fx = 0.295
    z_f = 0.57
    z_m = 0.14
    z_r = -0.57
    y_ped = 1.07
    y_mid = 0.72
    y_low = 0.49
    bar = 0.028

    for sx in (-1.0, 1.0):
        # Front tall robot pedestal tower (z_m .. z_f)
        frame.box("alu_frame", bar, y_ped - deck, bar, (sx * fx, (deck + y_ped) * 0.5, z_f))
        frame.box("alu_frame", bar, y_ped - deck, bar, (sx * fx, (deck + y_ped) * 0.5, z_m))
        frame.box("alu_frame", bar, bar, z_f - z_m, (sx * fx, y_ped, (z_f + z_m) * 0.5))
        frame.box("alu_frame", bar, bar, z_f - z_m, (sx * fx, y_mid, (z_f + z_m) * 0.5))
        frame.box("alu_frame", bar, bar, z_f - z_m, (sx * fx, y_low, (z_f + z_m) * 0.5))
        # Rear tote carrier cage (z_r .. z_m) up to y_mid with diagonal stiffening struts
        frame.box("alu_frame", bar, y_mid - deck, bar, (sx * fx, (deck + y_mid) * 0.5, z_r))
        frame.box("alu_frame", bar, bar, z_m - z_r, (sx * fx, y_mid, (z_m + z_r) * 0.5))
        frame.box("alu_frame", bar, bar, z_m - z_r, (sx * fx, deck + 0.02, (z_m + z_r) * 0.5))
        frame.strut("alu_frame", (sx * fx, y_ped, z_m), (sx * fx, y_mid, -0.14), 0.020)
        # Center vertical side post in rear bay
        frame.box("alu_frame", 0.022, y_mid - deck, 0.022, (sx * fx, (deck + y_mid) * 0.5, -0.22))
    # Crossbars & pedestal deck plates
    for zc in (z_f, z_m):
        frame.box("alu_frame", fx * 2, bar, bar, (0.0, y_ped, zc))
        frame.box("alu_frame", fx * 2, bar, bar, (0.0, y_mid, zc))
    frame.box("alu_frame", fx * 2, bar, bar, (0.0, y_mid, z_r))
    frame.box("alu_silver", fx * 2 + 0.02, 0.016, z_f - z_m + 0.03, (0.0, y_ped + 0.012, (z_f + z_m) * 0.5))
    frame.box("alu_silver", fx * 2, 0.012, z_f - z_m, (0.0, y_mid + 0.008, (z_f + z_m) * 0.5))
    # Industrial mini-PC controller box on front middle shelf
    frame.box("steel_dark", 0.24, 0.078, 0.20, (0.0, y_mid + 0.053, (z_f + z_m) * 0.5))
    frame.box("led_cyan", 0.04, 0.008, 0.004, (-0.07, y_mid + 0.064, (z_f + z_m) * 0.5 + 0.101))

    # 2 stacked HAN-CON folding totes (639 x 434 x 183 mm exact per KDTVN spec) in rear bay
    tote_z = (z_m + z_r) * 0.5 - 0.01
    slot1 = root.child("cargo_slot_1", translation=(0.0, deck + 0.03, tote_z))
    add_oricon_tote(slot1, sx=0.434, sy=0.183, sz=0.639, base_y=0.0, body_mat="tote_black", rim_mat="tote_lid_grey", open_lids=False, hudson_tags=False)
    # Closed split grey lid on lower tote (reserve tray — currently unused per Q&A KDC 07/2026)
    slot1.box("tote_lid_grey", 0.418, 0.012, 0.622, (0.0, 0.188, 0.0))

    slot2 = root.child("cargo_slot_2", translation=(0.0, y_mid + 0.015, tote_z))
    add_oricon_tote(slot2, sx=0.434, sy=0.183, sz=0.639, base_y=0.0, body_mat="tote_black", rim_mat="tote_lid_grey", open_lids=False, closed_lid=False, hudson_tags=False)
    # Six nested Cellcon boxes (190 x 189 x 140 mm, 2 x 3 grid) resting inside the open upper HAN-CON tote
    for cx, cz, cmat in (
        (-0.102, -0.198, "cellcon_teal"), (0.102, -0.198, "cellcon_dark"),
        (-0.102,  0.000, "cellcon_dark"), (0.102,  0.000, "cellcon_teal"),
        (-0.102,  0.198, "cellcon_teal"), (0.102,  0.198, "cellcon_dark"),
    ):
        sub = slot2.child(f"cell_{cx:+.2f}_{cz:+.2f}", translation=(cx, 0.024, cz))
        add_cellcon_box(sub, sx=0.190, sy=0.140, sz=0.189, base_y=0.0, mat=cmat)

    # Smooth metallic-grey 6-axis collaborative robot arm mounted on top pedestal (ref_amm.png pose)
    arm_base = root.child("arm_base", translation=(0.0, y_ped + 0.020, 0.34))
    arm_base.cyl("cobot_grey", 0.092, 0.068, 0.055, (0.0, 0.0275, 0.0), segments=18)
    arm_j1 = arm_base.child("arm_j1", translation=(0.0, 0.055, 0.0))
    arm_j1.cyl("cobot_grey", 0.066, 0.066, 0.21, (0.0, 0.105, 0.0), segments=18)
    arm_j1.sphere("cobot_joint", 0.068, (0.0, 0.21, 0.0))
    # Shoulder offset & upper arm rising backward-up toward the rear bin
    arm_j2 = arm_j1.child("arm_j2", translation=(-0.095, 0.21, 0.0))
    arm_j2.cyl("cobot_joint", 0.062, 0.062, 0.11, (0.045, 0.0, 0.0), rot=(0.0, 0.0, math.pi * 0.5), segments=16)
    arm_j2.sphere("cobot_grey", 0.064, (0.0, 0.0, 0.0))
    p_elbow = (0.0, 0.36, -0.34)
    arm_j2.strut("cobot_grey", (0.0, 0.0, 0.0), p_elbow, 0.054, cylindrical=True, segments=16)
    # Elbow & horizontal forearm reaching back forward/above the open upper tray
    arm_j3 = arm_j2.child("arm_j3", translation=p_elbow)
    arm_j3.sphere("cobot_joint", 0.060, (0.0, 0.0, 0.0))
    arm_j3.cyl("cobot_grey", 0.056, 0.056, 0.10, (0.045, 0.0, 0.0), rot=(0.0, 0.0, math.pi * 0.5), segments=16)
    p_wrist = (0.095, 0.02, -0.44)
    arm_j3.strut("cobot_grey", (0.095, 0.0, 0.0), p_wrist, 0.048, cylindrical=True, segments=16)
    # Wrist cylinder descending to gripper + vision camera + picked Cellcon bin
    wrist = arm_j3.child("arm_wrist", translation=p_wrist)
    wrist.sphere("cobot_joint", 0.052, (0.0, 0.0, 0.0))
    wrist.cyl("cobot_grey", 0.046, 0.048, 0.15, (0.0, -0.075, 0.0), segments=16)
    gripper = wrist.child("gripper", translation=(0.0, -0.175, 0.0))
    gripper.box("alu_silver", 0.20, 0.052, 0.16, (0.0, 0.0, 0.0))
    # Row of parallel suction/finger actuators underneath gripper plate
    for gx in (-0.065, -0.022, 0.022, 0.065):
        for gz in (-0.045, 0.045):
            gripper.cyl("steel_dark", 0.008, 0.008, 0.046, (gx, -0.048, gz), segments=8)
    # Side 3D vision camera head
    gripper.box("alu_frame", 0.085, 0.062, 0.078, (0.0, 0.01, -0.12))
    gripper.box("lidar_glass", 0.055, 0.028, 0.010, (0.0, -0.005, -0.16))
    # Held dark Cellcon picking box (190 x 189 x 140 mm exact)
    held = gripper.child("cargo_held", translation=(0.0, -0.205, 0.0))
    add_cellcon_box(held, sx=0.190, sy=0.140, sz=0.189, base_y=0.0, mat="cellcon_dark")

    beacon = root.child("beacon_led", translation=(0.24, y_ped + 0.020, z_f - 0.04))
    add_beacon(beacon, (0.0, 0.0, 0.0), mat="beacon_green", radius=0.032)

    meta = {
        "role": "Autonomous Mobile Manipulator (đế Atlas Slim) — cánh tay 6 trục (tải tối đa 3,5 kg sau khi trừ tay gắp & camera) + 2 khay thùng lớn cấp hộp Cellcon lên 2階/3階 và thu vỏ tầng dưới",
        "capacity": "Khay trên mở nắp chứa 1 Hancon (tối đa 6 Cellcon) + 1 hộp trên kẹp; khay dưới hiện chưa dùng/không vận hành (Q&A KDC 07/2026)",
        "reference": "Detail layout · image6.png; Q&A AMM 20260714",
        "animatable_nodes": ["arm_j1", "arm_j2", "arm_j3", "arm_wrist", "gripper", "cargo_held", "beacon_led"],
        "cargo_slots": [
            {"name": "cargo_slot_1", "pos_m": [0.0, round(deck + 0.03, 3), round(tote_z, 3)], "note": "Khay dưới (hiện chưa vận hành theo Q&A KDC)"},
            {"name": "cargo_slot_2", "pos_m": [0.0, round(y_mid + 0.015, 3), round(tote_z, 3)], "note": "Khay trên mở nắp (1 Hancon / tối đa 6 Cellcon)"},
        ],
    }
    return root, meta


def _add_blue_non_oricon_tote(node: SceneNode, sx: float, sy: float, sz: float) -> None:
    """Royal-blue stackable industrial non-Oricon tote used on the 3-tier automated AGV."""
    cy = sy * 0.5
    node.box("agv_blue_tote", sx, sy - 0.032, sz, (0.0, cy - 0.014, 0.0))
    # Subtle side stiffening ribs
    for frac in (-0.34, 0.0, 0.34):
        for sx_s in (-1.0, 1.0):
            node.box("agv_blue_tote", 0.008, sy * 0.78, 0.016, (sx_s * (sx * 0.5 + 0.003), cy - 0.01, frac * sz))
        for sz_s in (-1.0, 1.0):
            node.box("agv_blue_tote", 0.016, sy * 0.78, 0.008, (frac * sx, cy - 0.01, sz_s * (sz * 0.5 + 0.003)))
    # Top overhanging blue lid/rim collar + grip recess
    node.box("agv_blue_lid", sx + 0.022, 0.038, sz + 0.022, (0.0, sy - 0.019, 0.0))
    for sx_s in (-1.0, 1.0):
        node.box("label_white", 0.004, 0.072, 0.11, (sx_s * (sx * 0.5 + 0.005), cy + 0.02, 0.08))
        node.box("hole_dark", 0.005, 0.014, 0.076, (sx_s * (sx * 0.5 + 0.0055), cy + 0.005, 0.08))
    node.box("label_white", 0.11, 0.072, 0.004, (0.14, cy + 0.02, sz * 0.5 + 0.005))
    node.box("hole_dark", 0.076, 0.014, 0.005, (0.14, cy + 0.005, sz * 0.5 + 0.0055))


def build_agv() -> tuple[SceneNode, dict[str, Any]]:
    """
    Tandem 3-Tier Automated Supply AGV — modeled directly from KDTVN presentation
    AGV tự động.11.11.2026.pptx (Slide 3 CAD spec <= 1,600 x 800 x 2,200 mm,
    image15.png, and image20.png):
      - Front storage bay (+Z): bright yellow low underride traction AGV base (~220 mm H)
        carrying a welded square steel 3-tier vertical roller-shelf tower (tier 1: 400 mm,
        tiers 2 & 3: 600 mm clear) loaded with 3 blue non-Oricon totes + per-tier sensors.
      - Rear elevator bay (-Z): coupled twin-portal 3-axis (X-Y-Z) belt-driven transfer shaft
        resting on 4 OD100 fixed casters, top dark-grey plate with dual inspection cutouts,
        4 orange pulley sets + vertical S5M timing belts, and animated lift/shuttle carriage.
      - Side-mounted (+X) industrial touchscreen HMI + bracketed handheld barcode scanner.
    """
    root = SceneNode("AGV_Root")
    w = 0.76
    bar = 0.022
    top_y = 2.00

    # Bay Z extents (total frame length 1.50 m <= 1.60 m spec)
    z_st_f, z_st_r = 0.75, 0.03
    z_st_c = (z_st_f + z_st_r) * 0.5
    st_len = z_st_f - z_st_r

    z_el_f, z_el_r = 0.01, -0.75
    z_el_c = (z_el_f + z_el_r) * 0.5
    el_len = z_el_f - z_el_r

    # --- Front yellow underride AGV traction unit (deck y = 0.22 m) ---
    base_h = 0.22
    agv_node = root.child("chassis")
    tr_grp = agv_node.child("yellow_traction_unit", translation=(0.0, 0.0, z_st_c))
    add_wheels(tr_grp, w - 0.02, st_len, drive_r=0.056, caster_r=0.032)
    body_h = base_h - 0.036
    body_cy = 0.036 + body_h * 0.5
    tr_grp.rbox("agv_yellow", w - 0.01, body_h, st_len + 0.02, 0.04, (0.0, body_cy, 0.0))
    tr_grp.box("steel_dark", w - 0.04, 0.014, st_len - 0.01, (0.0, base_h - 0.005, 0.0))
    # Front recessed laser scanner window, rubber skirt trim, and compact E-Stop
    fz = st_len * 0.5 + 0.01
    tr_grp.box("lidar_glass", 0.24, 0.052, 0.012, (0.0, 0.095, fz))
    tr_grp.box("belt_black", w - 0.06, 0.024, 0.016, (0.0, 0.046, fz + 0.004))
    rot_f = (math.pi * 0.5, 0.0, 0.0)
    tr_grp.cyl("estop_red", 0.017, 0.018, 0.018, (0.24, 0.145, fz + 0.009), rot=rot_f, segments=12)
    tr_grp.cyl("start_green", 0.016, 0.016, 0.014, (-0.24, 0.145, fz + 0.007), rot=rot_f, segments=12)

    # Rear bay 4 fixed OD100 casters (r = 0.050 m resting on y = 0.0)
    px = w * 0.5 - 0.022
    rot_x = (0.0, 0.0, math.pi * 0.5)
    for sx_s in (-1.0, 1.0):
        for cz in (z_el_r + 0.055, z_el_f - 0.055):
            agv_node.cyl("rubber_tire", 0.050, 0.050, 0.032, (sx_s * (px - 0.03), 0.050, cz), rot=rot_x, segments=14)
            agv_node.cyl("alu_silver", 0.022, 0.022, 0.036, (sx_s * (px - 0.03), 0.050, cz), rot=rot_x, segments=10)
            agv_node.box("steel_dark", 0.048, 0.042, 0.064, (sx_s * (px - 0.03), 0.112, cz))

    # --- Front 3-tier vertical welded storage rack frame (tier heights 400 / 600 / 600 mm) ---
    rack = root.child("storage_rack")
    tier_ys = [0.265, 0.715, 1.345]
    for sx_s in (-1.0, 1.0):
        for zc in (z_st_r, z_st_f):
            rack.box("alu_frame", bar, top_y - base_h, bar, (sx_s * px, (base_h + top_y) * 0.5, zc))
        # Mid vertical center mullion visible on side profile in image15.png
        rack.box("alu_silver", 0.014, top_y - base_h, 0.014, (sx_s * px, (base_h + top_y) * 0.5, z_st_c))
        for hy in (*tier_ys, top_y):
            rack.box("alu_frame", bar, bar, st_len + bar, (sx_s * px, hy, z_st_c))
    for zc in (z_st_r, z_st_f):
        for hy in (*tier_ys, top_y):
            rack.box("alu_frame", px * 2 + bar, bar, bar, (0.0, hy, zc))
    # Cross tie bars on very top roof of storage bay
    rack.box("alu_silver", 0.014, 0.014, st_len, (0.0, top_y, z_st_c))
    rack.box("alu_silver", px * 2, 0.014, 0.014, (0.0, top_y, z_st_c))

    # 3 vertical roller beds + occupancy optical sensors + 3 blue non-Oricon totes
    tote_specs = [
        (0.56, 0.34, 0.56, "Tầng 1 (1段目 · khoang cao 400 mm)"),
        (0.58, 0.44, 0.56, "Tầng 2 (2段目 · khoang cao 600 mm)"),
        (0.58, 0.44, 0.56, "Tầng 3 (3段目 · khoang cao 600 mm)"),
    ]
    cargo_meta: list[dict[str, Any]] = []
    for idx, (ty, (tsx, tsy, tsz, note)) in enumerate(zip(tier_ys, tote_specs, strict=True), 1):
        for off in (-0.21, -0.07, 0.07, 0.21):
            rack.cyl("alu_silver", 0.012, 0.012, px * 2 - 0.04, (0.0, ty + 0.008, z_st_c + off), rot=rot_x, segments=10)
        # Compact side Autonics BS5-Y1M occupancy optical sensor + status dot on +X rail
        rack.box("belt_black", 0.026, 0.022, 0.036, (px + 0.004, ty + 0.026, z_st_c + 0.24))
        rack.box("beacon_green", 0.006, 0.010, 0.010, (px + 0.018, ty + 0.028, z_st_c + 0.24))
        slot = root.child(f"cargo_slot_{idx}", translation=(0.0, ty + 0.020, z_st_c))
        _add_blue_non_oricon_tote(slot, tsx, tsy, tsz)
        cargo_meta.append({"name": f"cargo_slot_{idx}", "pos_m": [0.0, round(ty + 0.020, 3), round(z_st_c, 3)], "note": note})

    # --- Rear coupled 3-axis (X-Y-Z) elevator transfer bay (ref: image15.png) ---
    elev = root.child("elevator_frame")
    el_bot = 0.14
    for sx_s in (-1.0, 1.0):
        for zc in (z_el_r, z_el_f):
            elev.box("alu_frame", bar, top_y - el_bot, bar, (sx_s * px, (el_bot + top_y) * 0.5, zc))
        for hy in (el_bot, top_y):
            elev.box("alu_frame", bar, bar, el_len + bar, (sx_s * px, hy, z_el_c))
        # Rigid tandem coupler ties bridging storage bay and elevator bay
        for hy in (0.265, 0.715, 1.345, top_y):
            elev.box("steel_dark", 0.028, 0.032, 0.045, (sx_s * px, hy, 0.02))
    for zc in (z_el_r, z_el_f):
        for hy in (el_bot, top_y):
            elev.box("alu_frame", px * 2 + bar, bar, bar, (0.0, hy, zc))
    # Dark-grey bottom motor deck plate & top crown plate with dual belt-access cutout recesses
    elev.box("chassis_mid", w - 0.02, 0.016, el_len, (0.0, el_bot + 0.008, z_el_c))
    elev.box("chassis_mid", w - 0.02, 0.018, el_len, (0.0, top_y + 0.004, z_el_c))
    for cz_off in (-0.17, 0.17):
        elev.box("belt_black", 0.19, 0.020, 0.14, (0.0, top_y + 0.0045, z_el_c + cz_off))
    # Rear lower wheel subframe rails matching image15.png
    for sx_s in (-1.0, 1.0):
        elev.box("alu_silver", 0.016, 0.016, el_len, (sx_s * px, 0.092, z_el_c))
    elev.box("alu_silver", px * 2, 0.016, 0.016, (0.0, 0.092, z_el_r))
    elev.box("steel_dark", px * 2 - 0.04, 0.032, 0.045, (0.0, 0.16, 0.02))
    # BLDC 300W X-axis lift motor drum tucked neatly under elevator floor
    elev.cyl("chassis_dark", 0.042, 0.042, 0.26, (0.0, el_bot + 0.056, z_el_c - 0.14), rot=rot_x, segments=12)

    # 4 vertical aluminum lift guide rails + orange S5M pulley blocks + vertical black timing belts
    for sx_s in (-1.0, 1.0):
        for zc in (z_el_r + 0.068, z_el_f - 0.068):
            gx = sx_s * (px - 0.028)
            elev.box("alu_silver", 0.032, top_y - el_bot - 0.03, 0.026, (gx, (el_bot + top_y) * 0.5, zc))
            for py in (el_bot + 0.042, top_y - 0.036):
                elev.box("pulley_orange", 0.044, 0.042, 0.036, (gx, py, zc))
            elev.box("belt_black", 0.010, top_y - el_bot - 0.09, 0.016, (gx - sx_s * 0.020, (el_bot + top_y) * 0.5, zc))
    # Extra vertical mounting mullions on rear face (-Z) matching image15.png
    for mx in (-0.12, 0.12):
        elev.box("alu_silver", 0.016, top_y - el_bot, 0.016, (mx, (el_bot + top_y) * 0.5, z_el_r))

    # --- Animated X-Y-Z elevator transfer carriage (agv_lift + agv_shuttle) ---
    lift_y = 0.715
    agv_lift = root.child("agv_lift", translation=(0.0, lift_y, z_el_c))
    for sz_s in (-1.0, 1.0):
        rz = sz_s * (el_len * 0.5 - 0.075)
        agv_lift.box("alu_silver", px * 2 - 0.04, 0.036, 0.036, (0.0, 0.0, rz))
        agv_lift.box("start_green", 0.018, 0.044, 0.024, (px - 0.032, 0.026, rz))
    for sx_s in (-1.0, 1.0):
        agv_lift.box("steel_dark", 0.030, 0.042, el_len - 0.13, (sx_s * (px - 0.055), 0.0, 0.0))
    agv_lift.cyl("belt_black", 0.014, 0.014, px * 2 - 0.06, (0.0, -0.022, -0.18), rot=rot_x, segments=10)
    # Lateral roller transfer shuttle (slides along ±X to serve STD/Under-Table racks)
    shuttle = agv_lift.child("agv_shuttle", translation=(0.0, 0.028, 0.0))
    for sz_s in (-0.21, -0.11, 0.0, 0.11, 0.21):
        shuttle.cyl("alu_frame", 0.016, 0.016, w - 0.14, (0.0, 0.0, sz_s), rot=rot_x, segments=10)
    for sz_s in (-0.16, 0.16):
        shuttle.box("alu_silver", w - 0.12, 0.022, 0.026, (0.0, 0.008, sz_s))
    shuttle.box("fork_red", 0.36, 0.010, 0.17, (-0.12, 0.018, 0.0))

    # --- Side-mounted (+X) Touchscreen HMI + Handheld Barcode Scanner (physically bracketed) ---
    hmi_y = 1.38
    hmi_z = z_el_c - 0.02
    # Steel bracket bar bolted cleanly across two elevator side mullions
    elev.box("alu_silver", 0.018, 0.18, 0.34, (px + 0.016, hmi_y, z_el_r + 0.17))
    elev.box("steel_dark", 0.046, 0.095, 0.055, (px + 0.036, hmi_y, hmi_z))
    hmi_x = px + 0.064
    hmi_tilt = (0.0, 0.0, -0.18)
    elev.box("alu_frame", 0.032, 0.23, 0.29, (hmi_x, hmi_y, hmi_z), rot=hmi_tilt)
    elev.box("chassis_dark", 0.012, 0.20, 0.26, (hmi_x + 0.014, hmi_y + 0.002, hmi_z), rot=hmi_tilt)
    elev.box("hmi_screen", 0.006, 0.17, 0.23, (hmi_x + 0.020, hmi_y + 0.003, hmi_z), rot=hmi_tilt)
    # Crisp HMI dashboard touch tiles matching image15.png
    for ty_off in (-0.042, 0.004, 0.048):
        for tz_off, tmat in ((-0.068, "led_cyan"), (0.0, "led_cyan"), (0.068, "beacon_green" if ty_off > 0 else "label_white")):
            elev.box(tmat, 0.005, 0.032, 0.052, (hmi_x + 0.024 + ty_off * 0.18, hmi_y + ty_off, hmi_z + tz_off), rot=hmi_tilt)
    # Handheld barcode scanner docked in holster clamped directly onto rear +X corner upright
    sc_z = z_el_r + 0.01
    elev.box("steel_dark", 0.042, 0.088, 0.052, (px + 0.026, hmi_y - 0.04, sc_z))
    elev.box("belt_black", 0.036, 0.11, 0.034, (px + 0.056, hmi_y - 0.035, sc_z - 0.005), rot=(0.0, 0.0, -0.15))
    elev.box("chassis_dark", 0.048, 0.058, 0.086, (px + 0.062, hmi_y + 0.032, sc_z + 0.018))
    elev.box("agv_yellow", 0.050, 0.014, 0.055, (px + 0.062, hmi_y + 0.010, sc_z + 0.012))
    # Vertical cable conduit routed along rear +X corner upright down to bottom control deck
    elev.cyl("belt_black", 0.008, 0.008, hmi_y - 0.26, (px + 0.022, (hmi_y - 0.08 + 0.18) * 0.5, z_el_r + 0.045), segments=8)
    elev.strut("belt_black", (px + 0.056, hmi_y - 0.09, sc_z - 0.005), (px + 0.022, hmi_y - 0.16, z_el_r + 0.045), 0.006, cylindrical=True, segments=8)

    # --- Status beacon LEDs (yellow base corners + crown coupler beacon) ---
    leds = root.child("beacon_led")
    for sx_s in (-1.0, 1.0):
        leds.box("beacon_green", 0.085, 0.020, 0.010, (sx_s * 0.26, 0.095, z_st_c + fz + 0.002))
        leds.box("beacon_green", 0.010, 0.020, 0.075, (sx_s * (w * 0.5 - 0.002), 0.095, z_st_f - 0.06))
    add_beacon(leds, (0.0, top_y + 0.012, 0.02), mat="led_amber", radius=0.034)

    meta = {
        "role": "AGV tự động 3 tầng + khung thang nâng 3 trục X-Y-Z (kéo bằng AGV gầm vàng) — cấp thùng 非Oricon vào STD/gầm bàn và thu vỏ rỗng ở gầm bàn (Under Table)",
        "capacity": "3 tầng dọc (tầng 1: 400 mm, tầng 2–3: 600 mm; tải ~80 kg). Quy tắc PULL: gom tối đa 3 thùng KHÁC công đoạn; CÙNG công đoạn chỉ 1 thùng/chuyến",
        "reference": "AGV tự động.11.11.2026.pptx (Slide 3–4, image15/image20) · <= 1.600 × 800 × 2.200 mm",
        "animatable_nodes": ["agv_lift", "agv_shuttle", "cargo_slot_1", "cargo_slot_2", "cargo_slot_3", "beacon_led"],
        "cargo_slots": cargo_meta,
    }
    return root, meta


# ---------------------------------------------------------------------------
# 5 Factory Environment Builders (true 1:1 KDTVN CAD / field photo scale)
# ---------------------------------------------------------------------------
def _add_pipe_joint(node: SceneNode, pos: tuple[float, float, float], size: float = 0.038) -> None:
    node.box("steel_dark", size, size, size, pos)


def build_workbench_3tier() -> tuple[SceneNode, dict[str, Any]]:
    """
    3-tier lean-pipe AMS assembly workbench — exact BVL-BTT-001-A 3.pdf dimensions:
      - Total top width 1,000 mm (frame outer 930 mm), total depth 850 mm (frame 715.5 mm).
      - Green ESD operator tabletop overhanging toward +Z at y = 891 mm (450 mm deep).
      - Leveling feet 44 mm; 4 under-table aluminum support bars at y = 200 mm (Under Table return).
      - Rear tier 1 (-Z, AMM side): dark-teal DANPLA empty Cellcon return deck at y = 771.5 mm.
      - Rear tier 2: teal SUS-lipped shelf at y = 1,019–1,050 mm with 4 blue Cellcon bins.
      - Rear tier 3: teal SUS-lipped top shelf at y = 1,237.5–1,264.5 mm with 2 Cellcon bins.
      - Max rear vertical post height 1,366 mm.
    """
    root = SceneNode("Workbench_3Tier_Root")
    frame = root.child("pipe_frame")
    pr = 0.014  # OD 28 mm lean-pipe
    fx = 0.451  # 0.902 + 0.028 = 0.930 m frame outer width
    z_rear = -0.344
    z_mid = -0.010
    z_front = 0.344  # 0.688 + 0.028 = 0.716 m frame outer depth
    foot_h = 0.044
    y_low = 0.200
    y_t1 = 0.7715
    y_desk = 0.891
    y_t2 = 1.032
    y_t3 = 1.248
    y_top = 1.366

    # 4 corner legs + leveling feet touching y = 0.0 + 2 mid-rear vertical uprights
    for sx_s in (-1.0, 1.0):
        x = sx_s * fx
        for zc, h_end in ((z_front, y_desk - 0.024), (z_rear, y_top)):
            frame.cyl("rubber_tire", 0.024, 0.022, 0.012, (x, 0.006, zc), segments=12)
            frame.cyl("steel_dark", 0.009, 0.009, foot_h - 0.012, (x, 0.012 + (foot_h - 0.012) * 0.5, zc), segments=10)
            frame.cyl("alu_frame", pr, pr, h_end - foot_h, (x, (foot_h + h_end) * 0.5, zc), segments=12)
            _add_pipe_joint(frame, (x, y_low, zc))
        # Mid vertical upright rising from y = 0.200 m to upper tier support
        frame.cyl("alu_frame", pr, pr, 1.335 - y_low, (x, (y_low + 1.335) * 0.5, z_mid), segments=12)
        _add_pipe_joint(frame, (x, y_low, z_mid))
        # Side lengthwise rails (lower, tabletop apron, tier 1, tier 2, tier 3, top)
        frame.strut("alu_frame", (x, y_low, z_rear), (x, y_low, z_front), pr, cylindrical=True, segments=10)
        frame.strut("alu_frame", (x, y_desk - 0.034, z_mid), (x, y_desk - 0.034, z_front), pr, cylindrical=True, segments=10)
        frame.strut("alu_frame", (x, y_t1 - 0.018, z_rear), (x, y_t1 - 0.018, z_mid), pr, cylindrical=True, segments=10)
        frame.strut("alu_frame", (x, y_t2 + 0.012, z_rear), (x, y_t2 - 0.014, z_mid), pr, cylindrical=True, segments=10)
        frame.strut("alu_frame", (x, y_t3 + 0.010, z_rear), (x, y_t3 - 0.010, z_rear + 0.22), pr, cylindrical=True, segments=10)
        frame.strut("alu_frame", (x, y_top - 0.014, z_rear), (x, 1.325, z_mid), pr * 0.88, cylindrical=True, segments=10)
        for jpos in (
            (x, y_desk - 0.034, z_front),
            (x, y_desk - 0.034, z_mid),
            (x, y_t1 - 0.018, z_rear),
            (x, y_t1 - 0.018, z_mid),
            (x, y_t2 + 0.012, z_rear),
            (x, y_t2 - 0.014, z_mid),
            (x, y_t3 + 0.010, z_rear),
            (x, y_top - 0.014, z_rear),
        ):
            _add_pipe_joint(frame, jpos, 0.035)

    # Transverse crossbars + 4 under-table lengthwise bars at y = 200 mm (AGV empty return support)
    for zc, hy in (
        (z_front, y_low),
        (z_rear, y_low),
        (z_mid, y_low),
        (z_front, y_desk - 0.034),
        (z_mid, y_desk - 0.034),
        (z_rear, y_t1 - 0.018),
        (z_mid, y_t1 - 0.018),
        (z_rear, y_t2 + 0.012),
        (z_mid, y_t2 - 0.014),
        (z_rear, y_t3 + 0.010),
        (z_rear + 0.215, y_t3 - 0.010),
        (z_rear, y_top - 0.014),
    ):
        frame.strut("alu_frame", (-fx, hy, zc), (fx, hy, zc), pr, cylindrical=True, segments=10)
    for bx in (-0.27, -0.09, 0.09, 0.27):
        frame.strut("alu_frame", (bx, y_low, z_rear), (bx, y_low, z_front), pr * 0.90, cylindrical=True, segments=10)
    # Red-tipped under-table AGV guide rails matching Kích thước bàn thao tác AMS.xlsx
    for gx in (-0.27, -0.09):
        frame.cyl("estop_red", pr * 1.05, pr * 1.05, 0.045, (gx, y_low, z_front - 0.04), rot=(math.pi * 0.5, 0.0, 0.0), segments=10)
    # Short vertical riser tying tier 3 front rail cleanly to mid cross rail on each side
    for sx_s in (-1.0, 1.0):
        frame.strut("alu_silver", (sx_s * fx, y_t3 - 0.010, z_rear + 0.215), (sx_s * fx, 1.330, z_rear + 0.215), pr * 0.78, cylindrical=True, segments=8)

    # Front green ESD work tabletop (1.000 x 0.450 m, overhanging 78.5 mm toward operator +Z)
    desk_z = z_front + 0.0785 - 0.225  # front edge = +0.4225 m -> depth with rear rail cap ~0.850 m
    surfaces = root.child("work_surfaces")
    surfaces.box("alu_silver", 1.000, 0.022, 0.450, (0.0, y_desk - 0.011, desk_z))
    surfaces.box("esd_green", 0.992, 0.005, 0.442, (0.0, y_desk - 0.002, desk_z))

    # Tier 1 rear dark empty-Cellcon return board (y = 771.5 mm, matching real photo & Slide 10)
    t1_z = (z_rear + z_mid) * 0.5
    surfaces.box("chassis_dark", 0.900, 0.012, 0.352, (0.0, y_t1 - 0.006, t1_z))
    empty_slot = root.child("cargo_slot_empty", translation=(-0.22, y_t1, t1_z))
    add_cellcon_box(empty_slot, sx=0.188, sy=0.132, sz=0.185, base_y=0.0, mat="cellcon_dark")

    # Tier 2 rear white shelf with AMM pick-side corner cutout (tilted ~4.5 deg toward operator +Z)
    t2_tilt = (math.radians(4.5), 0.0, 0.0)
    surfaces.box("label_white", 0.680, 0.014, 0.350, (-0.110, y_t2, t1_z), rot=t2_tilt)
    surfaces.box("label_white", 0.220, 0.014, 0.220, (0.340, y_t2 - 0.005, t1_z + 0.065), rot=t2_tilt)
    surfaces.box("alu_silver", 0.906, 0.028, 0.008, (0.0, y_t2 - 0.006, z_mid - 0.004))

    # Tier 3 rear top angled KIT roller rail (dual white Placon wheel tracks matching real factory photos 1, 2, 6, 7)
    t3_z = z_rear + 0.135
    t3_tilt = (math.radians(14.0), 0.0, 0.0)
    surfaces.box("alu_silver", 0.920, 0.022, 0.052, (0.0, y_t3 + 0.019, z_rear + 0.06), rot=t3_tilt)
    surfaces.box("alu_silver", 0.920, 0.022, 0.052, (0.0, y_t3 - 0.019, z_rear + 0.21), rot=t3_tilt)
    for rx in (-0.38, -0.26, -0.14, -0.02, 0.10, 0.22, 0.34):
        surfaces.cyl("label_white", 0.014, 0.014, 0.032, (rx, y_t3 + 0.034, z_rear + 0.06), rot=(0.0, 0.0, math.pi * 0.5), segments=8)
        surfaces.cyl("label_white", 0.014, 0.014, 0.032, (rx, y_t3 - 0.004, z_rear + 0.21), rot=(0.0, 0.0, math.pi * 0.5), segments=8)

    # Sample translucent Cellcon bins (190 x 189 x 140 mm official spec) on tier 2 + authentic black compartmented KIT tray on tier 3
    cargo_meta: list[dict[str, Any]] = [{"name": "cargo_slot_empty", "pos_m": [-0.22, y_t1, round(t1_z, 3)], "note": "Tầng 1 (mặt đen 771,5 mm): trả vỏ Cellcon rỗng cho AMM"}]
    for idx, cx in enumerate((-0.315, -0.105, 0.105, 0.315), 1):
        slot = root.child(f"cargo_slot_{idx}", translation=(cx, y_t2 + 0.008, t1_z + 0.03), euler=t2_tilt)
        add_cellcon_box(slot, sx=0.186, sy=0.132, sz=0.184, base_y=0.0, mat="cellcon_clear")
        cargo_meta.append({"name": f"cargo_slot_{idx}", "pos_m": [cx, round(y_t2 + 0.008, 3), round(t1_z + 0.03, 3)], "note": "Tầng 2 (mặt trắng): cấp Cellcon"})
    kit_slot = root.child("cargo_slot_5", translation=(0.0, y_t3 + 0.018, t3_z), euler=t3_tilt)
    kit_slot.box("oricon_black", 0.52, 0.016, 0.30, (0.0, 0.008, 0.0))
    kit_slot.box("oricon_black", 0.52, 0.072, 0.018, (0.0, 0.044, -0.141))
    kit_slot.box("oricon_black", 0.52, 0.072, 0.018, (0.0, 0.044, 0.141))
    kit_slot.box("oricon_black", 0.018, 0.072, 0.264, (-0.251, 0.044, 0.0))
    kit_slot.box("oricon_black", 0.018, 0.072, 0.264, (0.251, 0.044, 0.0))
    for dx in (-0.085, 0.085):
        kit_slot.box("chassis_mid", 0.012, 0.056, 0.260, (dx, 0.036, 0.0))
    kit_slot.box("label_white", 0.16, 0.036, 0.006, (0.0, 0.044, 0.152))
    cargo_meta.append({"name": "cargo_slot_5", "pos_m": [0.0, round(y_t3 + 0.018, 3), round(t3_z, 3)], "note": "Tầng 3 (2 dãy con lăn trắng nghiêng): khay KIT đen trượt giữa các ca thao tác"})

    meta = {
        "role": "Bàn thao tác lắp ráp 3 tầng khung ống nhôm (mặt trước +Z công nhân, mặt sau -Z xe AMM cấp/thu Cellcon, tầng 3 ray con lăn trượt khay KIT giữa các ca thao tác, gầm y = 200 mm trả vỏ AGV Under Table)",
        "capacity": "Tầng 1 DANPLA (y = 771,5 mm) thu vỏ Cellcon · Tầng 2 (1.019–1.050 mm) đặt hộp Cellcon · Tầng 3 (1.237,5–1.264,5 mm) ray con lăn trắng trượt khay KIT đen giữa các công đoạn K",
        "reference": "BVL-BTT-001-A 3.pdf · BTT2+BOX.PNG · Ảnh thực tế xưởng KDTVN",
        "animatable_nodes": ["cargo_slot_1", "cargo_slot_2", "cargo_slot_3", "cargo_slot_4", "cargo_slot_5", "cargo_slot_empty"],
        "cargo_slots": cargo_meta,
    }
    return root, meta


def build_std_rack() -> tuple[SceneNode, dict[str, Any]]:
    """
    2-tier longitudinal line-side ORI + non-ORI handover & 2-bay empty-return stand (STD rack)
    aligned dead-flush with the 0.86 m central vehicle aisle (|z - cz| = 0.43 -> 1.25 m):
      - Exact outer footprint: width 0.46 m x depth 0.82 m (fz = 0.410 m), zero protrusion into aisle.
      - Upper slide pipes (y = 768 mm): transient CTU/AGV handover deck — ALWAYS EMPTY at rest!
      - Lower slide pipes (y = 318 mm, gentle slope 326 mm rear -Z -> 310 mm aisle +Z):
        accommodates 2 sequential empty-Oricon return bays (front aisle bay & rear operator bay).
      - Ships EMPTY by default (zero static preview tote geometry; empty cargo_slot markers kept).
    """
    root = SceneNode("STD_Rack_Root")
    frame = root.child("pipe_frame")
    pr = 0.014
    fx = 0.216  # 2 * (0.216 + 0.014) = 0.460 m exact outer width
    fz_outer = 0.410  # 2 * 0.410 = 0.820 m exact outer depth (flush at |z - cz| = 0.43 m)
    fz = 0.392  # post center so joints (0.036 -> +0.018) & feet stay strictly <= 0.410 m
    y_empty_rear = 0.326
    y_empty_front = 0.310
    y_empty = 0.318
    y_full = 0.768
    y_low_frame = 0.284
    y_top_frame = 0.736
    y_foot_brace = 0.110
    post_h = 0.766

    # 4 corner posts + inward-tucked black floor anchor feet (flush inside 0.46 x 0.82 m envelope)
    for sx_s in (-1.0, 1.0):
        x = sx_s * fx
        for sz_s in (-1.0, 1.0):
            z = sz_s * fz
            frame.box("chassis_dark", 0.052, 0.014, 0.064, (sx_s * (fx - 0.012), 0.007, sz_s * (fz_outer - 0.032)))
            frame.box("chassis_dark", 0.036, 0.036, 0.036, (x, 0.024, z))
            frame.cyl("alu_frame", pr, pr, post_h - 0.014, (x, 0.014 + (post_h - 0.014) * 0.5, z), segments=8)
            _add_pipe_joint(frame, (x, y_foot_brace, z), 0.034)
            _add_pipe_joint(frame, (x, y_low_frame, z), 0.036)
            _add_pipe_joint(frame, (x, y_top_frame, z), 0.036)
        # Side longitudinal rails below decks (clean natural silver lean-pipe)
        frame.strut("alu_frame", (x, y_foot_brace, -fz), (x, y_foot_brace, fz), pr * 0.85, cylindrical=True, segments=8)
        frame.strut("alu_frame", (x, y_low_frame, -fz), (x, y_low_frame, fz), pr, cylindrical=True, segments=8)
        frame.strut("alu_frame", (x, y_top_frame, -fz), (x, y_top_frame, fz), pr, cylindrical=True, segments=8)
        # Mid-span brace joints supporting the 0.82 m 2-bay empty-return span
        _add_pipe_joint(frame, (x, y_low_frame, 0.0), 0.032)
        _add_pipe_joint(frame, (x, y_top_frame, 0.0), 0.032)

    # Transverse crossbars strictly UNDERNEATH the slide pipes (front, center bay divider, rear)
    for z in (-fz, 0.0, fz):
        frame.strut("alu_frame", (-fx, y_low_frame, z), (fx, y_low_frame, z), pr, cylindrical=True, segments=8)
        frame.strut("alu_frame", (-fx, y_top_frame, z), (fx, y_top_frame, z), pr, cylindrical=True, segments=8)
    frame.strut("alu_frame", (-fx, y_foot_brace, fz), (fx, y_foot_brace, fz), pr * 0.85, cylindrical=True, segments=8)

    # 2 inner + 2 outer flush longitudinal slide pipes spanning exact 0.82 m depth (-0.410 -> +0.410)
    r_slide = 0.013
    for rx in (-0.175, -0.085, 0.085, 0.175):
        if abs(rx) < 0.12:
            for sz_s in (-1.0, 1.0):
                _add_pipe_joint(frame, (rx, y_low_frame + 0.010, sz_s * fz), 0.030)
                _add_pipe_joint(frame, (rx, y_top_frame + 0.010, sz_s * fz), 0.030)
        frame.strut(
            "alu_silver",
            (rx, y_empty_rear - r_slide, -fz_outer),
            (rx, y_empty_front - r_slide, fz_outer),
            r_slide,
            cylindrical=True,
            segments=8,
        )
        frame.strut(
            "alu_silver",
            (rx, y_full - r_slide, -fz_outer),
            (rx, y_full - r_slide, fz_outer),
            r_slide,
            cylindrical=True,
            segments=8,
        )

    # Discreet small aisle-side tier ID labels flush inside fz_outer
    frame.box("label_white", 0.09, 0.016, 0.004, (0.09, y_top_frame - 0.002, fz_outer - 0.003))
    frame.box("label_white", 0.09, 0.016, 0.004, (0.09, y_low_frame - 0.002, fz_outer - 0.003))

    # Empty node markers ONLY (0 static tote geometry so std_rack.glb renders EMPTY by default!)
    root.child("cargo_slot_full", translation=(0.0, y_full, 0.0), euler=(0.0, -math.pi * 0.5, 0.0))
    root.child("cargo_slot_empty", translation=(0.0, y_empty, 0.13), euler=(0.0, -math.pi * 0.5, 0.0))
    root.child("cargo_slot_empty_rear", translation=(0.0, y_empty_rear, -0.18), euler=(0.0, -math.pi * 0.5, 0.0))

    meta = {
        "role": "Giá STD 2 tầng đặt phẳng mép lối đi 0,86 m (rộng 0,46 m × sâu 0,82 m; tầng trên 768 mm luôn trống ở trạng thái nghỉ, chỉ đặt thùng tạm khi CTU/AGV giao nhận; tầng dưới 318 mm dốc 1,1° đủ 2 khoang nối tiếp trả vỏ 空ORI)",
        "capacity": "Tầng trên 768 mm: giao nhận tức thời ORI/非ORI (trống khi nghỉ) · Tầng dưới 318 mm: 2 vị trí nối tiếp trả vỏ 空ORI",
        "reference": "Ảnh hiện trường STD KDTVN phẳng mép làn 0,86 m · Sheet Tổng hợp · AGV tự động.11.11.2026.pptx (318 / 768 mm)",
        "animatable_nodes": ["cargo_slot_full", "cargo_slot_empty", "cargo_slot_empty_rear"],
        "cargo_slots": [
            {"name": "cargo_slot_full", "pos_m": [0.0, y_full, 0.0], "note": "Tầng trên 768 mm: giao nhận tức thời CTU/AGV (trống mặc định)"},
            {"name": "cargo_slot_empty", "pos_m": [0.0, y_empty, 0.13], "note": "Tầng dưới 318 mm · Khoang trước (phía lối đi CTU): vỏ 空ORI chờ lấy"},
            {"name": "cargo_slot_empty_rear", "pos_m": [0.0, y_empty_rear, -0.18], "note": "Tầng dưới 318 mm · Khoang sau (phía công nhân): vị trí đẩy trả vỏ 空ORI thứ 2"},
        ],
    }
    return root, meta


def build_ams_rack_5tier() -> tuple[SceneNode, dict[str, Any]]:
    """
    5-tier x 4-bay tubular aluminum AMS warehouse storage rack (Block 2 / Block 3)
    modeled from KDTVN real warehouse photos & Matecon ACR spec (450-495 mm slot pitch):
      - Oricon totes sit LONGITUDINALLY (short 366 mm face with white EDI label & split-lid seam
        facing the ACR aisle +Z, long 530 mm depth going straight into the rack along Z).
      - Matches ACR onboard & fork orientation (zero 90-deg rotation from rack -> ACR -> conveyor -> CTU).
    """
    root = SceneNode("AMS_Rack_5Tier_Root")
    frame = root.child("rack_frame")
    pr = 0.015
    post_xs = [-0.99, -0.495, 0.0, 0.495, 0.99]
    bay_xs = [-0.7425, -0.2475, 0.2475, 0.7425]
    fz = 0.275
    level_ys = [0.22, 0.67, 1.12, 1.57, 2.02]
    top_y = 2.30

    for px in post_xs:
        for sz_s in (-1.0, 1.0):
            z = sz_s * fz
            frame.box("steel_dark", 0.072, 0.010, 0.072, (px, 0.005, z))
            frame.cyl("alu_frame", pr, pr, top_y - 0.010, (px, 0.010 + (top_y - 0.010) * 0.5, z), segments=8)
            for ly in (*level_ys, top_y):
                _add_pipe_joint(frame, (px, ly - 0.018, z), 0.032)
        for ly in (*level_ys, top_y):
            frame.strut("alu_frame", (px, ly - 0.018, -fz), (px, ly - 0.018, fz), pr * 0.9, cylindrical=True, segments=6)
    # End-frame X-bracing
    for px in (post_xs[0], post_xs[-1]):
        for y0, y1 in ((0.22, 1.12), (1.12, 2.02)):
            frame.strut("alu_silver", (px, y0, -fz), (px, y1, fz), 0.009, cylindrical=True, segments=6)
            frame.strut("alu_silver", (px, y0, fz), (px, y1, -fz), 0.009, cylindrical=True, segments=6)
    # Continuous longitudinal beams + QR bay address tags
    for ly in (*level_ys, top_y):
        for sz_s in (-1.0, 1.0):
            frame.strut("alu_frame", (post_xs[0], ly - 0.018, sz_s * fz), (post_xs[-1], ly - 0.018, sz_s * fz), pr, cylindrical=True, segments=6)

    # Tote L-guide rails + representative live inventory (16 filled bays, 4 open slots)
    # Each Oricon is rotated 90 deg around Y so short 366 mm face (+white label) faces +Z aisle and 530 mm depth goes deep into rack
    skip_cells = {(0, 3), (1, 1), (3, 2), (4, 0)}
    cargo_meta: list[dict[str, Any]] = []
    slot_idx = 0
    for r_i, ly in enumerate(level_ys):
        for c_i, bx in enumerate(bay_xs):
            for gx in (-0.195, 0.195):
                frame.box("alu_silver", 0.020, 0.012, fz * 2 - 0.02, (bx + gx, ly - 0.006, 0.0))
            frame.box("label_white", 0.088, 0.022, 0.004, (bx, ly - 0.018, fz + 0.016))
            frame.box("hole_dark", 0.022, 0.016, 0.005, (bx - 0.024, ly - 0.018, fz + 0.017))
            if (r_i, c_i) in skip_cells:
                continue
            slot_idx += 1
            slot = root.child(f"cargo_slot_{slot_idx}", translation=(bx, ly, 0.0), euler=(0.0, math.pi * 0.5, 0.0))
            # Lightweight high-parity longitudinal Oricon (530 mm deep along local X, 366 mm wide along local Z;
            # white EDI slip + barcode + orange HUDSON tag on +/-X short faces facing ACR aisle, matching Photos 1-2)
            slot.box("oricon_black", 0.530, 0.264, 0.366, (0.0, 0.132, 0.0))
            slot.box("chassis_dark", 0.538, 0.016, 0.374, (0.0, 0.155, 0.0))
            slot.box("oricon_sky", 0.544, 0.048, 0.380, (0.0, 0.288, 0.0))
            slot.box("oricon_sky_dark", 0.546, 0.008, 0.036, (0.0, 0.314, 0.0))
            for sx_s in (-1.0, 1.0):
                fx = sx_s * 0.269
                slot.box("hudson_orange", 0.004, 0.026, 0.080, (fx + sx_s * 0.005, 0.288, 0.080))
                slot.box("label_white", 0.004, 0.092, 0.090, (fx, 0.145, -0.025))
                slot.box("hole_dark", 0.005, 0.014, 0.062, (fx + sx_s * 0.001, 0.118, -0.025))
            cargo_meta.append({"name": f"cargo_slot_{slot_idx}", "pos_m": [bx, ly, 0.0], "note": f"Tầng {r_i + 1} · Khoang {c_i + 1}"})

    meta = {
        "role": "Mô-đun kệ kho tự động AMS 5 tầng × 4 khoang khung ống nhôm khớp kẹp (Block 2 / Block 3, thùng Oricon xếp dọc 366 mm quay mặt tem ra lối đi ACR, chiều sâu 530 mm)",
        "capacity": "20 vị trí thùng Oricon/mô-đun (bước khoang 495 mm, bước tầng 450 mm, đang hiển thị 16 thùng mẫu + 4 ô trống)",
        "reference": "Ảnh thực tế kho AMS KDTVN & thông số bước kệ 450 mm",
        "animatable_nodes": [c["name"] for c in cargo_meta],
        "cargo_slots": cargo_meta,
    }
    return root, meta


def build_conveyor_seg() -> tuple[SceneNode, dict[str, Any]]:
    """
    2.0 m modular straight motorized roller conveyor segment matching KDTVN field photos
    IMG_20260928_103946.jpg and 104036.jpg (cream side belt-cover rails, brushed rollers
    at y = 0.78 m matching CTU #128 / STD upper deck, extruded legs, rear safety guard).
    """
    root = SceneNode("Conveyor_Seg_Root")
    body = root.child("conveyor_frame")
    length = 2.00
    deck_y = 0.78
    rail_z = 0.30
    leg_bar = 0.040

    # 3 pairs of aluminum extrusion legs + leveling pads + tie bars
    for lx in (-0.90, 0.0, 0.90):
        for sz_s in (-1.0, 1.0):
            z = sz_s * 0.275
            body.cyl("rubber_tire", 0.028, 0.026, 0.014, (lx, 0.007, z), segments=12)
            body.cyl("steel_dark", 0.010, 0.010, 0.032, (lx, 0.030, z), segments=8)
            body.box("alu_frame", leg_bar, deck_y - 0.11, leg_bar, (lx, 0.046 + (deck_y - 0.11) * 0.5, z))
        body.box("alu_frame", leg_bar * 0.85, leg_bar * 0.85, 0.55, (lx, 0.22, 0.0))
        body.box("alu_silver", leg_bar * 0.85, leg_bar * 0.85, 0.58, (lx, deck_y - 0.095, 0.0))
    for sz_s in (-1.0, 1.0):
        body.box("alu_silver", 1.80, 0.030, 0.030, (0.0, 0.22, sz_s * 0.275))

    # Cream/off-white enclosed side drive-belt covers & silver guide edge rails
    for sz_s in (-1.0, 1.0):
        body.box("conveyor_cream", length, 0.125, 0.056, (0.0, deck_y - 0.048, sz_s * rail_z))
        body.box("alu_silver", length + 0.004, 0.026, 0.020, (0.0, deck_y + 0.026, sz_s * (rail_z - 0.012)))
    for sx_s in (-1.0, 1.0):
        body.box("safety_yellow", 0.008, 0.095, 0.054, (sx_s * (length * 0.5 + 0.002), deck_y - 0.048, rail_z))
        body.box("safety_yellow", 0.008, 0.095, 0.054, (sx_s * (length * 0.5 + 0.002), deck_y - 0.048, -rail_z))

    # Motorized drive cylinder & gearbox under middle span
    rot_z = (math.pi * 0.5, 0.0, 0.0)
    body.cyl("chassis_dark", 0.058, 0.058, 0.28, (-0.08, deck_y - 0.17, 0.04), rot=(0.0, 0.0, math.pi * 0.5), segments=12)
    body.box("steel_dark", 0.12, 0.11, 0.14, (0.10, deck_y - 0.165, 0.08))

    # 24 closely spaced brushed-steel rollers (top surface y = deck_y = 0.78 m)
    r_rad = 0.022
    for i in range(24):
        rx = -0.92 + i * 0.080
        body.cyl("alu_silver", r_rad, r_rad, 0.54, (rx, deck_y - r_rad, 0.0), rot=rot_z, segments=10)

    # Rear safety guard rail frame (-Z side) + front arrival photo-eye sensor
    gz = -rail_z - 0.036
    guard_top = 1.24
    for lx in (-0.90, 0.0, 0.90):
        body.box("alu_frame", 0.028, guard_top - (deck_y - 0.08), 0.028, (lx, (deck_y - 0.08 + guard_top) * 0.5, gz))
    for gy in (1.01, guard_top - 0.014):
        body.box("alu_frame", length, 0.026, 0.026, (0.0, gy, gz))
    for mx in (-0.45, 0.45):
        body.box("alu_silver", 0.014, guard_top - deck_y, 0.014, (mx, (deck_y + guard_top) * 0.5, gz))
    body.box("steel_dark", 0.026, 0.085, 0.022, (0.76, deck_y + 0.032, rail_z + 0.034))
    body.box("belt_black", 0.034, 0.028, 0.038, (0.76, deck_y + 0.072, rail_z + 0.032))
    body.box("led_amber", 0.012, 0.010, 0.006, (0.76, deck_y + 0.076, rail_z + 0.052))

    slot1 = root.child("cargo_slot_1", translation=(-0.22, deck_y, 0.0))
    add_oricon_tote(slot1, sx=0.53, sy=0.31, sz=0.366, base_y=0.0, closed_lid=True, hudson_tags=True)

    meta = {
        "role": "Mô-đun băng tải con lăn dẫn động dài 2,0 m kết nối kho AMS (ACR ↔ VirtualExitConveyor ↔ CTU, cao độ mặt con lăn y = 780 mm)",
        "capacity": "3 thùng Oricon nối tiếp / đoạn 2,0 m (đang hiển thị 1 thùng mẫu + cảm biến quang đầu ra)",
        "reference": "IMG_20260928_103946.jpg, 104036.jpg",
        "animatable_nodes": ["cargo_slot_1"],
        "cargo_slots": [{"name": "cargo_slot_1", "pos_m": [-0.22, deck_y, 0.0], "note": "Thùng Oricon trên băng tải"}],
    }
    return root, meta


def _add_sloped_roller_lane(
    node: SceneNode,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    zc: float,
    width: float,
    n_rollers: int,
    trim_mat: str,
) -> tuple[float, float]:
    """Sloped gravity-flow roller track spanning (x0, y0) -> (x1, y1) centered at zc."""
    dx, dy = x1 - x0, y1 - y0
    span = math.hypot(dx, dy)
    ang = math.atan2(dy, dx)
    mx, my = (x0 + x1) * 0.5, (y0 + y1) * 0.5
    hz = width * 0.5
    for sz_s in (-1.0, 1.0):
        node.box("alu_frame", span, 0.072, 0.028, (mx, my - 0.022, zc + sz_s * hz), rot=(0.0, 0.0, ang))
    node.box(trim_mat, 0.016, 0.064, width + 0.03, (x1, y1 - 0.020, zc))
    rot_z = (math.pi * 0.5, 0.0, 0.0)
    for i in range(n_rollers):
        t = (i + 0.5) / n_rollers
        rx = x0 + dx * t
        ry = y0 + dy * t
        node.cyl("alu_silver", 0.015, 0.015, width - 0.026, (rx, ry - 0.015, zc), rot=rot_z, segments=8)
    return ang, span


def _add_hancon_empty_tote(
    node: SceneNode,
    sx: float = 0.434,
    sy: float = 0.183,
    sz: float = 0.639,
    base_y: float = 0.0,
    filled_cellcon: bool = False,
) -> None:
    """Lean open-top HAN-CON tote (639 x 434 x 183 mm, placed transverse along X=434 mm, Z=639 mm)."""
    wall = 0.016
    cy = base_y + sy * 0.5
    node.box("tote_black", sx, 0.018, sz, (0.0, base_y + 0.009, 0.0))
    for sz_s in (-1.0, 1.0):
        node.box("tote_black", sx, sy - 0.030, wall, (0.0, cy - 0.006, sz_s * (sz * 0.5 - wall * 0.5)))
    for sx_s in (-1.0, 1.0):
        node.box("tote_black", wall, sy - 0.030, sz - 2 * wall, (sx_s * (sx * 0.5 - wall * 0.5), cy - 0.006, 0.0))
    # Light-grey folding rim collar (distinctive HAN-CON top profile)
    rim_y = base_y + sy - 0.016
    for sz_s in (-1.0, 1.0):
        node.box("tote_lid_grey", sx + 0.010, 0.030, 0.022, (0.0, rim_y, sz_s * (sz * 0.5 - 0.006)))
    for sx_s in (-1.0, 1.0):
        node.box("tote_lid_grey", 0.022, 0.030, sz + 0.010, (sx_s * (sx * 0.5 - 0.006), rim_y, 0.0))
    node.box("label_white", 0.004, 0.056, 0.095, (sx * 0.5 + 0.003, cy, 0.0))
    if filled_cellcon:
        for cx, cz, cmat in (
            (-0.098, -0.195, "cellcon_teal"), (0.098, -0.195, "cellcon_dark"),
            (-0.098,  0.000, "cellcon_dark"), (0.098,  0.000, "cellcon_teal"),
            (-0.098,  0.195, "cellcon_teal"), (0.098,  0.195, "cellcon_dark"),
        ):
            node.box(cmat, 0.184, 0.132, 0.184, (cx, base_y + 0.086, cz))
            node.box("oricon_sky", 0.188, 0.012, 0.188, (cx, base_y + 0.156, cz))


def _add_lean_cellcon_box(
    node: SceneNode,
    base_x: float,
    base_y: float,
    cz: float,
    mat: str,
    ang: float = 0.0,
) -> None:
    """Ultra-lean 190 x 189 x 140 mm Cellcon box resting flush on a sloped rail at angle ang (rad) with crisp inter-box seam."""
    ca, sa = math.cos(ang), math.sin(ang)
    rot = (0.0, 0.0, ang)
    node.box(mat, 0.180, 0.124, 0.184, (base_x - sa * 0.062, base_y + ca * 0.062, cz), rot=rot)
    node.box("oricon_sky", 0.184, 0.016, 0.188, (base_x - sa * 0.132, base_y + ca * 0.132, cz), rot=rot)


def _add_lift_portal(
    node: SceneNode,
    xc: float,
    z0: float,
    z1: float,
    height: float,
    deck_y: float,
    deck_parent: SceneNode | None = None,
    deck_name: str = "",
) -> None:
    """Cobalt-blue 4-post PLC electric end elevator portal tower (PA 2 spec)."""
    bar = 0.048
    hx = 0.25
    zc = (z0 + z1) * 0.5
    span_z = z1 - z0
    for sx_s in (-1.0, 1.0):
        for zp in (z0, z1):
            node.box("portal_navy", 0.12, 0.014, 0.12, (xc + sx_s * hx, 0.007, zp))
            node.box("portal_navy", bar, height - 0.014, bar, (xc + sx_s * hx, 0.014 + (height - 0.014) * 0.5, zp))
        node.box("portal_navy", bar, bar, span_z + bar, (xc + sx_s * hx, height - 0.024, zc))
    for zp in (z0, z1):
        node.box("portal_navy", hx * 2 + bar, bar, bar, (xc, height - 0.024, zp))
    # Top PLC hoist motor housing + amber status beacon
    node.box("steel_dark", 0.24, 0.11, 0.18, (xc, height + 0.055, zc))
    node.box("led_amber", 0.05, 0.05, 0.05, (xc, height + 0.135, z0 + 0.05))
    # Vertical lift carriage deck (optionally animatable child node)
    if deck_parent is not None and deck_name:
        carriage = deck_parent.child(deck_name, translation=(xc, deck_y, zc))
        carriage.box("steel_dark", hx * 2 - 0.02, 0.036, span_z - 0.04, (0.0, -0.018, 0.0))
        for off in (-0.16, 0.0, 0.16):
            carriage.box("alu_silver", 0.026, 0.018, span_z - 0.08, (off, 0.004, 0.0))
    else:
        node.box("steel_dark", hx * 2 - 0.02, 0.036, span_z - 0.04, (xc, deck_y - 0.018, zc))
        for off in (-0.16, 0.0, 0.16):
            node.box("alu_silver", 0.026, 0.018, span_z - 0.08, (xc + off, deck_y + 0.004, zc))


def build_han_c_rack() -> tuple[SceneNode, dict[str, Any]]:
    """
    7.00 m Empty HAN-CON Gravity Rack (HAN_C棚 — PA 2 Official Spec):
      - Source: Thông số giá Hancon rỗng.xlsx (33 specs) & 運搬設備説明資料2026.11.18.pptx Slide 4 (PA 2)
      - Structure: 1 single lane (inner W = 670 mm, outer W = 820 mm) x 8 tiers, ALL sloped 1-way
        West -> East (3.76 deg inside 3-5 deg spec, pitch 235 mm, total H = 2.56 m < 2,600 mm)
      - Physics: True gravity-flow queuing — every stored empty HAN-CON tote (639 x 434 x 183 mm,
        transverse) slides downhill and stacks tightly nose-to-tail against the East automatic
        stopper + shock damper (zero floating gaps mid-slope). Tiers fill sequentially (R17/R18)
        with AMM priority draw on tiers inside 600-1,000 mm (tiers 3-4) + live sliding tote on tier 8.
      - Capacity: 8 tiers x 12 transverse HAN-CON totes = 96 empty HAN-CON
      - 2 independent PLC electric lift portals (West feed from purple cross-transfer spur;
        East delivery deck inside 600-1,000 mm AMM horizontal roller window), side safety rails,
        Emergency Stop button (R31-R32), and 16 photo-eye sensors (8 West Sensor full + 8 East Sensor empty).
    """
    root = SceneNode("HAN_C_Rack_Root")
    rack = root.child("gravity_rack")
    x0, x1 = -2.74, 2.74  # 5.48 m sloped storage span (12 x 0.434 = 5.208 m + 14 mm gaps + end stops)
    inner_w = 0.67
    half_z = inner_w * 0.5  # 0.335 m
    rail_z = half_z + 0.022
    dy_slope = -0.36  # atan(0.36 / 5.48) = 3.76 deg (inside 3-5 deg spec)
    dx_span = x1 - x0
    slope_len = math.hypot(dx_span, dy_slope)
    ang = math.atan2(dy_slope, dx_span)
    ca, sa = math.cos(ang), math.sin(ang)
    pitch_y = 0.235  # 230-240 mm spec
    base_y_west = 0.56
    box_l = 0.434  # transverse HAN-CON length along rack X
    step_along = 0.448  # 434 mm tote + 14 mm anti-jam clearance (12 boxes fit cleanly inside 5.492 m)
    s_front_center = slope_len - 0.036 - box_l * 0.5  # first box rests snugly against East damper/stopper

    # Realistic PA 2 sequential-fill state (~88 stationary + 1 live sliding tote on tier 8 + 2 on lifts = 91/96):
    #   Tiers 1,2,5,6 full 12/12; Tiers 3,4 (AMM 600-1,000 mm priority draw) 11 & 10; Tiers 7,8 filling 11 & 8.
    tier_counts = (12, 12, 11, 10, 12, 12, 11, 8)
    cargo_meta: list[dict[str, Any]] = []
    slot_idx = 0

    # 8 1-way sloped gravity lanes (West -> East) + East automatic stopper/damper + 16 photo-eye sensors
    for tier in range(8):
        y_l = base_y_west + tier * pitch_y
        y_r = y_l + dy_slope
        my = (y_l + y_r) * 0.5
        # Side guide rails (silver aluminum) + twin gravity roller track strips
        for sz_s in (-1.0, 1.0):
            rack.box("alu_frame", slope_len, 0.042, 0.024, (0.0, my - 0.014, sz_s * rail_z), rot=(0.0, 0.0, ang))
        for rz in (-0.21, 0.21):
            rack.box("alu_silver", slope_len - 0.04, 0.016, 0.095, (0.0, my - 0.012, rz), rot=(0.0, 0.0, ang))
        # 5 cross tie bars per tier
        for ri in range(5):
            tf = (ri + 0.5) / 5.0
            rx = x0 + dx_span * tf
            ry = y_l + dy_slope * tf
            rack.box("steel_dark", 0.022, 0.016, inner_w - 0.03, (rx, ry - 0.014, 0.0))
        # East automatic escapement stopper (green) + rubber shock-damper pad facing West (R18-R20)
        rack.box("start_green", 0.018, 0.048, inner_w + 0.04, (x1, y_r + 0.008, 0.0))
        rack.box("rubber_tire", 0.016, 0.040, inner_w - 0.08, (x1 - 0.017, y_r + 0.014, 0.0))
        # 16 photo-eye sensors (R29-R30): 8 West Sensor-full (lit amber when 12/12 full) + 8 East Sensor-empty (cyan when stocked)
        n_boxes = tier_counts[tier]
        west_led = "led_amber" if n_boxes >= 12 else "chassis_dark"
        rack.box(west_led, 0.026, 0.026, 0.022, (x0 + 0.06, y_l + 0.032, rail_z + 0.022))
        rack.box("led_cyan", 0.026, 0.026, 0.022, (x1 - 0.06, y_r + 0.032, rail_z + 0.022))

        # Gravity-packed empty HAN-CON totes tightly queued uphill from East stopper (zero mid-slope hovering!)
        for k in range(n_boxes):
            slot_idx += 1
            s_pos = s_front_center - k * step_along
            bx = x0 + ca * s_pos
            by = y_l + sa * s_pos
            # Exact normal-aligned empty HAN-CON (639 x 434 x 183 mm, dark hollow top + distinct 18 mm inter-tote seam)
            rack.box("tote_black", box_l - 0.006, 0.153, 0.635, (bx - sa * 0.0765, by + ca * 0.0765, 0.0), rot=(0.0, 0.0, ang))
            rack.box("tote_lid_grey", box_l - 0.002, 0.030, 0.642, (bx - sa * 0.168, by + ca * 0.168, 0.0), rot=(0.0, 0.0, ang))
            rack.box("chassis_dark", box_l - 0.048, 0.006, 0.588, (bx - sa * 0.182, by + ca * 0.182, 0.0), rot=(0.0, 0.0, ang))
            if k == 0 or k == n_boxes - 1:
                lx = (box_l - 0.006) * 0.5 + 0.002
                rack.box(
                    "label_white",
                    0.004,
                    0.052,
                    0.092,
                    (bx + ca * lx - sa * 0.088, by + sa * lx + ca * 0.088, 0.0),
                    rot=(0.0, 0.0, ang),
                )
            if k == 0 or k == n_boxes - 1:
                cargo_meta.append({
                    "name": f"tier_{tier + 1}_slot_{k + 1}",
                    "tier": tier + 1,
                    "queue_idx": k,
                    "count_in_tier": n_boxes,
                    "pos_m": [round(bx, 3), round(by, 3), 0.0],
                    "note": f"Vỏ 空HAN-C tầng {tier + 1}/8 ({n_boxes}/12 dồn sát chặn Đông)",
                })

    # Live gravity-sliding empty HAN-CON tote on top tier 8 (rests docked behind box #8 at t=0; rolls downhill during playback)
    top_y_l = base_y_west + 7 * pitch_y
    s_slide_dock = s_front_center - tier_counts[7] * step_along  # 1.655 m (snug behind box #8!)
    slide_node = root.child(
        "han_c_slide_box",
        translation=(x0 + ca * s_slide_dock, top_y_l + sa * s_slide_dock, 0.0),
    )
    slide_node.box("tote_black", box_l - 0.006, 0.153, 0.635, (-sa * 0.0765, ca * 0.0765, 0.0), rot=(0.0, 0.0, ang))
    slide_node.box("tote_lid_grey", box_l - 0.002, 0.030, 0.642, (-sa * 0.168, ca * 0.168, 0.0), rot=(0.0, 0.0, ang))
    slide_node.box("chassis_dark", box_l - 0.048, 0.006, 0.588, (-sa * 0.182, ca * 0.182, 0.0), rot=(0.0, 0.0, ang))
    slide_node.box("label_white", 0.004, 0.052, 0.092, (ca * ((box_l - 0.006) * 0.5 + 0.002) - sa * 0.088, sa * ((box_l - 0.006) * 0.5 + 0.002) + ca * 0.088, 0.0), rot=(0.0, 0.0, ang))

    # 4 intermediate upright portal frames along the 5.48 m rack
    upright_h = 2.40
    for ux in (-1.88, -0.62, 0.62, 1.88):
        for sz_s in (-1.0, 1.0):
            uz = sz_s * (rail_z + 0.022)
            rack.box("steel_dark", 0.08, 0.014, 0.08, (ux, 0.007, uz))
            rack.box("alu_silver", 0.036, upright_h, 0.036, (ux, upright_h * 0.5, uz))
        rack.box("alu_silver", 0.032, 0.032, (rail_z + 0.022) * 2.0, (ux, upright_h - 0.016, 0.0))

    # West PLC feed portal (x = -3.02) & East AMM delivery portal (x = +3.02, deck at y = 0.78 m, total H = 2.56 m < 2.60 m)
    _add_lift_portal(rack, -3.02, -(rail_z + 0.04), +(rail_z + 0.04), 2.40, 1.97, deck_parent=root, deck_name="west_lift_deck")
    _add_lift_portal(rack, +3.02, -(rail_z + 0.04), +(rail_z + 0.04), 2.40, 0.78, deck_parent=root, deck_name="east_lift_deck")

    # Safety side guard bars protecting West & East lift zones (R31) + Emergency Stop switch on East lift pillar (R32)
    guard_z = rail_z + 0.055
    for lx_c in (-3.02, +3.02):
        for sz_s in (-1.0, 1.0):
            for gy in (0.55, 1.10, 1.65):
                rack.box("safety_yellow", 0.52, 0.024, 0.020, (lx_c, gy, sz_s * guard_z))
    rack.box("safety_yellow", 0.08, 0.11, 0.07, (3.29, 1.15, guard_z + 0.02))
    rack.cyl("estop_red", 0.024, 0.024, 0.026, (3.29, 1.16, guard_z + 0.06), rot=(math.pi * 0.5, 0.0, 0.0), segments=10)

    # Attach empty HAN-CON directly onto each animated lift deck so the tote rides vertically with the lift!
    for deck_node in root.children:
        if deck_node.name == "west_lift_deck":
            _add_hancon_empty_tote(deck_node, sx=0.434, sy=0.183, sz=0.639, base_y=0.012)
        elif deck_node.name == "east_lift_deck":
            _add_hancon_empty_tote(deck_node, sx=0.434, sy=0.183, sz=0.639, base_y=0.012)
    cargo_meta.append({"name": "west_lift_deck", "pos_m": [-3.02, 1.97, 0.0], "note": "Vỏ 空HAN-C trên thang nâng nạp Tây"})
    cargo_meta.append({"name": "east_lift_deck", "pos_m": [3.02, 0.78, 0.0], "note": "Vỏ 空HAN-C sẵn sàng cho AMM đầu Đông (780 mm)"})

    # West purple cross-transfer spur stub (x = -3.50 .. -3.26) connecting to AMS vertical East conveyor
    rack.box("steel_dark", 0.24, 0.74, 0.72, (-3.38, 0.37, 0.0))
    rack.box("cross_purple", 0.26, 0.06, 0.76, (-3.38, 0.77, 0.0))
    rack.box("alu_silver", 0.22, 0.02, 0.64, (-3.38, 0.81, 0.0))

    # East short AMM horizontal roller interface lip (x = +3.26 .. +3.50 at y = 0.76 m)
    for sz_s in (-1.0, 1.0):
        rack.box("alu_frame", 0.24, 0.04, 0.03, (3.38, 0.76, sz_s * 0.34))
        rack.box("alu_frame", 0.03, 0.76, 0.03, (3.46, 0.38, sz_s * 0.34))
    rack.box("alu_silver", 0.20, 0.02, 0.64, (3.38, 0.77, 0.0))

    meta = {
        "role": "Giá lưu trữ vỏ HAN-CON rỗng HAN_C棚 dài 7,0 m (PA 2: 1 hàng × 8 tầng trượt trọng lực 1 chiều Tây→Đông, vỏ dồn sát chặn tự động đầu Đông, 2 thang nâng PLC, 16 cảm biến, rào bảo vệ & E-Stop)",
        "capacity": "8 tầng × 1 hàng × 12 thùng xếp ngang (639 × 434 × 183 mm) = 96 vỏ 空HAN-C; đầu Đông cấp ngang cho AMM ở cao độ 600–1.000 mm",
        "reference": "Thông số giá Hancon rỗng.xlsx (33 mục PA 2) · 運搬設備説明資料2026.11.18.pptx Slide 4",
        "animatable_nodes": ["west_lift_deck", "east_lift_deck", "han_c_slide_box"],
        "cargo_slots": cargo_meta,
    }
    return root, meta


def build_cellcon_rack_12tier() -> tuple[SceneNode, dict[str, Any]]:
    """
    1 unit of the 4 parallel CELL-CON RACK gravity flow shelves (North of HAN_C棚):
      - Source: CELL-CON供給方法報告資料(説明)_2026.08.pptx Slide 7 & Giá RACK Cellcon.xlsx
      - Dimensions: 2,300 mm rack body + 2 x 300 mm slim end lift towers = 2,900 mm total L
                    x 500 mm W x 2,600 mm rack H (3,050 mm lift tower H)
      - Structure: 3 perforated navy posts/end (2 narrow lanes ~240 mm each) x 12 tiers (pitch 170 mm),
        all sloped 1-way West -> East (~3.0 deg), storing 190 x 189 x 140 mm Cellcon boxes
      - Physics: 1 lane = 1 SKU (uniform color per lane), all boxes slid downhill and stacked tightly
        nose-to-tail against the East pick-stop rail (zero hovering boxes mid-slope).
      - Capacity: 12 tiers x 2 lanes x 12 boxes = 288 Cellcon/rack (4 racks = 96 SKUs / 1,152 boxes)
    """
    root = SceneNode("Cellcon_Rack_12Tier_Root")
    rack = root.child("cellcon_rack_body")
    x0, x1 = -1.15, 1.15  # 2,300 mm rack body
    dx = x1 - x0
    dy = -0.12  # ~3.0 deg 1-way West -> East slope
    span = math.hypot(dx, dy)
    ang = math.atan2(dy, dx)
    ca, sa = math.cos(ang), math.sin(ang)
    rack_h = 2.60
    tower_h = 3.05
    step_along = 0.194  # 190 mm Cellcon + 4 mm Placon roller clearance (fits up to 11-12 boxes cleanly)
    s_front_center = span - 0.022 - 0.095  # first Cellcon rests directly against East pick-stop rail

    # 3 perforated cobalt-navy vertical uprights per end + center (creating 2 narrow lanes: z = -0.125, +0.125)
    for ux in (-1.15, 0.0, 1.15):
        for uz in (-0.24, 0.0, 0.24):
            rack.box("portal_navy", 0.036, rack_h, 0.030, (ux, rack_h * 0.5, uz))
        rack.box("portal_navy", 0.034, 0.034, 0.50, (ux, rack_h - 0.017, 0.0))
        rack.box("portal_navy", 0.034, 0.034, 0.50, (ux, 0.04, 0.0))
    # Top longitudinal tie rails
    for uz in (-0.24, 0.24):
        rack.box("portal_navy", dx, 0.034, 0.030, (0.0, rack_h - 0.017, uz))

    # 12 sloped tiers (pitch 170 mm) x 2 lanes stocked downhill against East stopper (1 lane = 1 SKU)
    for tier in range(12):
        y_l = 0.42 + tier * 0.170
        y_r = y_l + dy
        my = (y_l + y_r) * 0.5
        # Three slender guide rails across 500 mm width + twin Placon roller track strips
        for uz in (-0.23, 0.0, 0.23):
            rack.box("alu_frame", span, 0.022, 0.016, (0.0, my - 0.010, uz), rot=(0.0, 0.0, ang))
        for lz in (-0.120, 0.120):
            rack.box("alu_silver", span - 0.02, 0.010, 0.170, (0.0, my - 0.008, lz), rot=(0.0, 0.0, ang))
        # East pick-stop rail
        rack.box("start_green", 0.014, 0.030, 0.48, (x1, y_r + 0.004, 0.0))
        # Pack 7..11 identical-SKU Cellcon boxes per lane tightly nose-to-tail against East stopper
        for lane_i, lz in enumerate((-0.120, 0.120)):
            n_boxes = 7 + ((tier * 3 + lane_i * 5) % 5)  # 7..11 boxes/lane (empty space strictly uphill West)
            cmat = ("cellcon_teal", "cellcon_dark", "cellcon_clear")[(tier + lane_i) % 3]
            for k in range(n_boxes):
                s_pos = s_front_center - k * step_along
                bx = x0 + ca * s_pos
                by = y_l + sa * s_pos
                _add_lean_cellcon_box(rack, bx, by, lz, cmat, ang=ang)

    # 2 slim grey/silver vertical mini-lift towers (West x = -1.30, East x = +1.30; 300 mm deep each, 3.05 m H)
    for side_name, tx, lift_y_a, lift_y_b in (
        ("west", -1.30, 1.78, 1.12),
        ("east", +1.30, 0.92, 1.38),
    ):
        for sx_s in (-0.13, 0.13):
            for uz in (-0.24, 0.0, 0.24):
                rack.box("alu_frame", 0.028, tower_h, 0.026, (tx + sx_s, tower_h * 0.5, uz))
        rack.box("chassis_mid", 0.30, 0.07, 0.52, (tx, tower_h + 0.035, 0.0))
        rack.box("steel_dark", 0.30, 0.04, 0.52, (tx, 0.02, 0.0))
        # Two independent mini lift trays per tower (one per column)
        for lane_tag, lz, ly in (("a", -0.120, lift_y_a), ("b", +0.120, lift_y_b)):
            tray = root.child(f"{side_name}_lift_{lane_tag}", translation=(tx, ly, lz))
            tray.box("steel_dark", 0.24, 0.022, 0.21, (0.0, -0.011, 0.0))
            _add_lean_cellcon_box(tray, 0.0, 0.0, 0.0, "cellcon_teal" if lane_tag == "a" else "cellcon_dark")

    meta = {
        "role": "1 giá CELL-CON RACK 12 tầng × 2 hàng (trong cụm 4 giá song song phía Bắc HAN_C棚) — mỗi giá lưu 24 mã Cellcon (190 × 189 × 140 mm)",
        "capacity": "12 tầng × 2 hàng × 12 hộp = 288 hộp Cellcon/giá (4 giá = 96 mã / 1.152 hộp, đủ 75 mã Cellcon của 4 line)",
        "reference": "CELL-CON供給方法報告資料(説明)_2026.08.pptx Slide 7 · Total layout.2 image15.png",
        "animatable_nodes": ["west_lift_a", "west_lift_b", "east_lift_a", "east_lift_b"],
        "cargo_slots": [],
    }
    return root, meta


def build_cell_in_robot() -> tuple[SceneNode, dict[str, Any]]:
    """
    Grey 6-axis CELL-入庫 feeder robot running on a North-South linear rail (7th axis)
    between the AMS vertical East conveyor and the West face of the 4 parallel CELL-CON RACKs.
      - Source: Total layout.2 image15.png (top-left schematic) & 運搬設備説明資料2026.11.18.pptx Slide 3
      - Local Z spans 3.60 m (-1.80 .. +1.80) along the 4 Cellcon racks; local +X faces East toward racks.
    """
    root = SceneNode("Cell_In_Robot_Root")
    base = root.child("linear_rail")
    rail_len = 3.60
    # Heavy linear track beam + twin brushed-silver linear guides + safety yellow curb strips
    base.box("steel_dark", 0.36, 0.18, rail_len, (0.0, 0.09, 0.0))
    for rx in (-0.12, 0.12):
        base.box("alu_silver", 0.036, 0.032, rail_len - 0.08, (rx, 0.196, 0.0))
    for rx in (-0.19, 0.19):
        base.box("safety_yellow", 0.024, 0.018, rail_len, (rx, 0.009, 0.0))
    # End bumpers + cable drag chain
    for rz in (-rail_len * 0.5 + 0.04, rail_len * 0.5 - 0.04):
        base.box("chassis_dark", 0.38, 0.14, 0.06, (0.0, 0.25, rz))
    base.box("belt_black", 0.05, 0.04, rail_len - 0.3, (-0.21, 0.14, 0.0))

    # 2 West-side HAN-C intake transfer tables (connected to AMS vertical East conveyor)
    for tz in (-1.20, 1.20):
        base.box("conveyor_cream", 0.52, 0.06, 0.72, (-0.46, 0.76, tz))
        for lx in (-0.68, -0.24):
            for lz in (tz - 0.32, tz + 0.32):
                base.box("alu_frame", 0.032, 0.74, 0.032, (lx, 0.37, lz))
        tote_node = base.child(f"intake_hanc_{'n' if tz < 0 else 's'}", translation=(-0.46, 0.79, tz))
        _add_hancon_empty_tote(tote_node, sx=0.434, sy=0.183, sz=0.639, base_y=0.0, filled_cellcon=True)

    # Sliding carriage + metallic-grey 6-axis robot arm (animatable along Z!)
    carriage = root.child("rail_carriage", translation=(0.0, 0.21, 0.0))
    carriage.box("chassis_mid", 0.40, 0.52, 0.46, (0.0, 0.26, 0.0))
    carriage.box("alu_silver", 0.42, 0.024, 0.48, (0.0, 0.532, 0.0))
    turret = carriage.child("cell_in_robot", translation=(0.0, 0.544, 0.0))
    turret.cyl("cobot_grey", 0.105, 0.088, 0.18, (0.0, 0.09, 0.0), segments=10)
    turret.box("cobot_joint", 0.13, 0.12, 0.13, (0.0, 0.22, 0.0))
    turret.strut("cobot_grey", (0.0, 0.22, 0.0), (0.14, 0.68, 0.0), 0.052, cylindrical=True, segments=8)
    turret.box("cobot_joint", 0.11, 0.10, 0.11, (0.14, 0.68, 0.0))
    turret.strut("cobot_grey", (0.14, 0.68, 0.0), (0.50, 0.60, 0.0), 0.042, cylindrical=True, segments=8)
    turret.box("cobot_joint", 0.08, 0.08, 0.08, (0.50, 0.60, 0.0))
    turret.cyl("steel_dark", 0.030, 0.030, 0.12, (0.50, 0.51, 0.0), segments=8)
    turret.box("alu_silver", 0.16, 0.034, 0.14, (0.50, 0.44, 0.0))
    _add_lean_cellcon_box(turret, 0.50, 0.29, 0.0, "cellcon_teal")

    meta = {
        "role": "Robot 6 trục màu xám CELL-入庫 chạy trên ray trượt tuyến tính dọc Bắc–Nam — gắp hộp Cellcon từ băng tải kho AMS nạp vào cả 4 giá CELL-CON RACK",
        "capacity": "Hành trình ray 3,60 m bao phủ cả 4 giá CELL-CON RACK + 2 bàn trung chuyển thùng HAN-C đầy",
        "reference": "Total layout.2 image15.png · 運搬設備説明資料2026.11.18.pptx Slide 3",
        "animatable_nodes": ["rail_carriage", "cell_in_robot"],
        "cargo_slots": [],
    }
    return root, meta


def build_cellcon_sorter() -> tuple[SceneNode, dict[str, Any]]:
    """
    Empty Cellcon P/S Sorting Station (空CELL-C分類位置) + Baffa Buffer placed beside Elevator (EV3):
      - Source: 運搬設備説明資料2026.11.18.pptx Slides 2, 3, 5, 8, 9
      - Components: Orange 6-axis sorting robot + 2-tier x 2-lane P (plastic) / S (metal) QR chute
        + Baffa empty HAN-CON recycling conveyor + Elevator outfeed stub (6P or 6S packed HAN-CON)
      - Footprint: 2.20 m (X) x 1.45 m (Z)
    """
    root = SceneNode("Cellcon_Sorter_Root")
    body = root.child("sorter_station")

    # Safety floor mat border + pedestal for orange 6-axis robot (West side x = -0.72)
    body.box("safety_yellow", 0.52, 0.04, 0.52, (-0.72, 0.02, 0.0))
    body.box("chassis_mid", 0.40, 0.72, 0.40, (-0.72, 0.40, 0.0))
    robot = root.child("sorter_robot", translation=(-0.72, 0.76, 0.0))
    robot.cyl("hudson_orange", 0.11, 0.09, 0.16, (0.0, 0.08, 0.0), segments=10)
    robot.box("cobot_joint", 0.13, 0.12, 0.13, (0.0, 0.20, 0.0))
    robot.strut("hudson_orange", (0.0, 0.20, 0.0), (0.18, 0.64, -0.06), 0.052, cylindrical=True, segments=8)
    robot.box("cobot_joint", 0.11, 0.10, 0.11, (0.18, 0.64, -0.06))
    robot.strut("hudson_orange", (0.18, 0.64, -0.06), (0.56, 0.56, -0.18), 0.042, cylindrical=True, segments=8)
    robot.box("cobot_joint", 0.08, 0.08, 0.08, (0.56, 0.56, -0.18))
    robot.cyl("steel_dark", 0.030, 0.030, 0.12, (0.56, 0.47, -0.18), segments=8)
    robot.box("alu_silver", 0.16, 0.034, 0.14, (0.56, 0.40, -0.18))
    _add_lean_cellcon_box(robot, 0.56, 0.25, -0.18, "cellcon_dark")

    # P (plastic - teal) / S (metal - grey) 2-tier x 2-lane sorting chute (center-North x = +0.25, z = -0.34)
    chute_x, chute_z = 0.26, -0.34
    for lx in (-0.34, 0.86):
        for lz in (chute_z - 0.28, chute_z + 0.28):
            body.box("alu_frame", 0.034, 1.24, 0.034, (lx, 0.62, lz))
    for ty in (0.76, 1.12):
        body.box("alu_frame", 1.24, 0.04, 0.58, (chute_x, ty, chute_z))
        body.box("cellcon_teal", 1.18, 0.018, 0.24, (chute_x, ty + 0.028, chute_z - 0.14))  # P lane
        body.box("cobot_grey", 1.18, 0.018, 0.24, (chute_x, ty + 0.028, chute_z + 0.14))    # S lane
        body.box("steel_dark", 1.20, 0.044, 0.018, (chute_x, ty + 0.042, chute_z))
    # QR barcode vision scanner arch over P/S chute
    body.box("chassis_dark", 0.16, 0.42, 0.64, (chute_x - 0.22, 1.38, chute_z))
    body.box("led_cyan", 0.04, 0.03, 0.46, (chute_x - 0.22, 1.18, chute_z))
    # Queued empty Cellcon boxes in P & S lanes
    for bx in (-0.06, 0.22, 0.50):
        _add_lean_cellcon_box(body, bx, 0.79, chute_z - 0.14, "cellcon_teal")
        _add_lean_cellcon_box(body, bx, 0.79, chute_z + 0.14, "cellcon_dark")
    _add_lean_cellcon_box(body, 0.10, 1.15, chute_z - 0.14, "cellcon_teal")
    _add_lean_cellcon_box(body, 0.36, 1.15, chute_z + 0.14, "cellcon_dark")

    # Baffa buffer roller conveyor (South side x = +0.26, z = +0.36) holding empty HAN-C + packed EV HAN-C
    baf_z = 0.36
    for lx in (-0.34, 0.86):
        for lz in (baf_z - 0.34, baf_z + 0.34):
            body.box("alu_frame", 0.036, 0.76, 0.036, (lx, 0.38, lz))
    body.box("conveyor_cream", 1.26, 0.055, 0.72, (chute_x, 0.76, baf_z))
    body.box("alu_silver", 1.20, 0.018, 0.66, (chute_x, 0.795, baf_z))
    body.box("start_green", 0.02, 0.04, 0.70, (0.88, 0.81, baf_z))
    # Empty HAN-CON waiting on Baffa to recycle back to AMM
    baffa_empty = body.child("baffa_empty_hanc", translation=(-0.02, 0.805, baf_z))
    _add_hancon_empty_tote(baffa_empty, sx=0.434, sy=0.183, sz=0.639, base_y=0.0, filled_cellcon=False)
    # Packed 6-box HAN-CON ready for Elevator dispatch
    ev_packed = body.child("ev_packed_hanc", translation=(0.56, 0.805, baf_z))
    _add_hancon_empty_tote(ev_packed, sx=0.434, sy=0.183, sz=0.639, base_y=0.0, filled_cellcon=True)

    meta = {
        "role": "Vị trí phân loại vỏ Cellcon rỗng 空CELL-C分類位置 đặt cạnh thang máy Elevator — robot cam 6 trục + máng 2 làn P (nhựa) / S (kim loại) + băng tải đệm Baffa",
        "capacity": "Đủ 6 hộp P hoặc 6 hộp S cùng loại → đóng thùng HAN-C đẩy vào Elevator; chưa đủ 6 → hồi vỏ 空HAN-C qua Baffa cho AMM tái sử dụng ngay",
        "reference": "運搬設備説明資料2026.11.18.pptx Slide 2, 3, 5, 8, 9",
        "animatable_nodes": ["sorter_robot"],
        "cargo_slots": [],
    }
    return root, meta


def build_oricon_gate() -> tuple[SceneNode, dict[str, Any]]:
    """
    KDTVN AMS OriconGate1 inbound QR/EDI + weight scanning tunnel matching field photo
    IMG_20260928_104035.jpg and FlexSim image5 (1.15 x 1.05 x 1.85 m + signal tower).
    """
    root = SceneNode("Oricon_Gate_Root")
    body = root.child("gate_housing")
    # Support frame legs & roller conveyor bed at y = 0.78 m
    for sx_s in (-0.52, 0.52):
        for sz_s in (-0.42, 0.42):
            body.box("alu_frame", 0.05, 0.76, 0.05, (sx_s, 0.38, sz_s))
    body.box("conveyor_cream", 1.18, 0.07, 0.04, (0.0, 0.76, -0.34))
    body.box("conveyor_cream", 1.18, 0.07, 0.04, (0.0, 0.76, 0.34))
    for rx in (-0.46, -0.31, -0.15, 0.0, 0.15, 0.31, 0.46):
        body.cyl("alu_silver", 0.020, 0.020, 0.62, (rx, 0.77, 0.0), rot=(math.pi * 0.5, 0.0, 0.0), segments=8)

    # Matte black scanning hood (open along X so Oricon glides straight East->West through it)
    body.box("chassis_dark", 1.04, 0.74, 0.08, (0.0, 1.18, -0.42))
    body.box("chassis_dark", 1.04, 0.74, 0.08, (0.0, 1.18, 0.42))
    body.box("chassis_dark", 1.04, 0.14, 0.92, (0.0, 1.56, 0.0))
    # Internal camera bar + white status strip
    body.box("hmi_screen", 0.22, 0.04, 0.42, (0.0, 1.48, 0.0))
    body.box("label_white", 0.46, 0.08, 0.01, (0.0, 1.42, 0.465))

    # Top angled HMI monitor (matching IMG_20260928_104035.jpg)
    body.cyl("steel_dark", 0.025, 0.025, 0.22, (0.10, 1.72, 0.12), segments=8)
    body.box("chassis_dark", 0.50, 0.32, 0.04, (0.10, 1.88, 0.16), rot=(math.radians(-12), 0.0, 0.0))
    body.box("hmi_screen", 0.45, 0.27, 0.01, (0.10, 1.88, 0.182), rot=(math.radians(-12), 0.0, 0.0))

    # Vertical signal tower on corner (-0.44, 0.38) with toggleable beacon_led
    body.cyl("alu_silver", 0.016, 0.016, 0.34, (-0.44, 1.78, 0.38), segments=8)
    beacon = root.child("beacon_led", translation=(-0.44, 2.02, 0.38))
    beacon.cyl("beacon_green", 0.036, 0.036, 0.075, (0.0, 0.07, 0.0), segments=10)
    beacon.cyl("led_amber", 0.036, 0.036, 0.065, (0.0, 0.0, 0.0), segments=10)
    beacon.cyl("estop_red", 0.036, 0.036, 0.065, (0.0, -0.07, 0.0), segments=10)

    meta = {
        "role": "Cổng quét nhập kho OriconGate1 (đọc QR + phiếu hiện vật EDI + cân kiểm tra trọng lượng trước khi phân nhánh vào Block 2 / Block 3)",
        "capacity": "1 thùng Oricon đi xuyên hướng Đông → Tây ở cao độ con lăn 780 mm",
        "reference": "IMG_20260928_104035.jpg · Ảnh FlexSim.xlsx (image5)",
        "animatable_nodes": ["beacon_led"],
        "cargo_slots": [],
    }
    return root, meta


def build_gia_ori_rack() -> tuple[SceneNode, dict[str, Any]]:
    """
    L-shaped / stepped (hình bậc thang / chữ L cải tiến) middle transfer & extra-box buffer rack
    placed flush directly behind longitudinal STD rack (matching real KDTVN field photo 3):
      - Symmetrical along Z (depth 0.60 m, fz = 0.300 m) so yaw = 0 places the lower L-step on +X
        (toward workbench for stdSide='W') and yaw = pi places it on -X (for stdSide='E').
      - Tall 2-tier column (x in [-0.230, +0.230], width 0.46 m, flush with longitudinal STD):
          * Upper deck (y = 768 mm): 4 longitudinal open aluminum slide pipes receiving full ORI/非ORI.
          * Lower deck (y = 324 mm): smooth matte-black return deck aligned flush with STD lower rails
            so operator pushes 空ORI straight under STD without any step.
      - Stepped-down lower L wing (x in [+0.230, +0.660], width 0.43 m, height 324 mm ONLY):
          * Open tubular aluminum pipe terrace flush at y = 324 mm with 2 half-height outer legs,
            forming the unmistakable staircase / L profile to hold +1 extra box beside the upper lane.
    """
    root = SceneNode("Gia_Ori_Root")
    frame = root.child("pipe_frame")
    pr = 0.014
    fx, fz = 0.230, 0.300
    x_step_outer = 0.640
    y_bot_frame = 0.298
    y_bot_deck = 0.324
    y_top_frame = 0.736
    y_top_deck = 0.768
    post_h = 0.766
    step_post_h = 0.322

    # 1) Tall 2-tier column (x = -fx, +fx) aligned dead-flush behind longitudinal STD
    for x in (-fx, fx):
        for sz_s in (-1.0, 1.0):
            z = sz_s * fz
            frame.box("steel_dark", 0.056, 0.010, 0.056, (x, 0.005, z))
            frame.cyl("alu_frame", pr, pr, post_h - 0.010, (x, 0.010 + (post_h - 0.010) * 0.5, z), segments=8)
            _add_pipe_joint(frame, (x, y_bot_frame, z), 0.034)
            _add_pipe_joint(frame, (x, y_top_frame, z), 0.034)
        frame.strut("alu_frame", (x, y_bot_frame, -fz), (x, y_bot_frame, fz), pr, cylindrical=True, segments=8)
        frame.strut("alu_frame", (x, y_top_frame, -fz), (x, y_top_frame, fz), pr, cylindrical=True, segments=8)

    # Transverse crossbars on tall column (strictly underneath slide decks)
    for hy in (y_bot_frame, y_top_frame):
        for sz_s in (-1.0, 1.0):
            frame.strut("alu_frame", (-fx, hy, sz_s * fz), (fx, hy, sz_s * fz), pr, cylindrical=True, segments=8)

    # Lower smooth matte-black return deck under tall column (top strictly at y = 324 mm flush with STD)
    frame.box("chassis_dark", fx * 1.92, 0.014, fz * 1.96, (0.0, y_bot_deck - 0.007, 0.0))

    # Upper open longitudinal slide pipes on tall column (top strictly at y = 768 mm flush with STD)
    r_slide = 0.013
    for rx in (-0.185, -0.088, 0.088, 0.185):
        frame.strut(
            "alu_silver",
            (rx, y_top_deck - r_slide, -fz - 0.004),
            (rx, y_top_deck - r_slide, fz + 0.004),
            r_slide,
            cylindrical=True,
            segments=8,
        )

    # 2) Stepped-down lower L-wing (bậc thang thấp at y = 324 mm ONLY, x in [+fx .. +x_step_outer])
    for sz_s in (-1.0, 1.0):
        z = sz_s * fz
        frame.box("steel_dark", 0.052, 0.010, 0.052, (x_step_outer, 0.005, z))
        frame.cyl("alu_frame", pr, pr, step_post_h - 0.010, (x_step_outer, 0.010 + (step_post_h - 0.010) * 0.5, z), segments=8)
        _add_pipe_joint(frame, (x_step_outer, y_bot_frame, z), 0.034)
        # Transverse lower step crossbars linking middle column (+fx) to outer step post (+x_step_outer)
        frame.strut("alu_frame", (fx, y_bot_frame, z), (x_step_outer, y_bot_frame, z), pr, cylindrical=True, segments=8)
    # Outer longitudinal edge rail + 3 inner longitudinal open slide pipes on the L-step terrace (matching photo 3)
    frame.strut("alu_frame", (x_step_outer, y_bot_frame, -fz), (x_step_outer, y_bot_frame, fz), pr, cylindrical=True, segments=8)
    for rx in (0.330, 0.435, 0.540):
        frame.strut(
            "alu_silver",
            (rx, y_bot_deck - r_slide, -fz - 0.002),
            (rx, y_bot_deck - r_slide, fz + 0.002),
            r_slide,
            cylindrical=True,
            segments=8,
        )

    meta = {
        "role": "Giá chữ L hình bậc thang nối phẳng sau giá STD (cột cao 2 tầng thẳng hàng STD: trên 768 mm trượt dọc thùng đầy, dưới 324 mm tấm đen đẩy trả vỏ 空ORI không bậc; cánh bậc thang thấp 324 mm mở rộng sang cạnh bàn để đặt thêm thùng)",
        "capacity": "1 thùng đầy đặt dọc tầng trên (768 mm) · 1 làn trả vỏ rỗng tầng dưới (324 mm) · +1 thùng bổ sung trên bậc thang chữ L (324 mm)",
        "reference": "Ảnh thực tế hiện trường KDTVN (giá chữ L hình bậc thang) · Detail layout (矢視図A)",
        "animatable_nodes": [],
        "cargo_slots": [
            {"name": "bridge_upper", "pos_m": [0.0, y_top_deck, 0.0], "note": "Bậc trên 768 mm: trượt dọc thùng đầy từ STD"},
            {"name": "bridge_lower", "pos_m": [0.0, y_bot_deck, 0.0], "note": "Tấm đen tầng dưới 324 mm: đẩy trả vỏ 空ORI phẳng không bậc"},
            {"name": "l_step_extra", "pos_m": [0.445, y_bot_deck, 0.0], "note": "Cánh bậc thang thấp chữ L (324 mm): đặt thêm 1 thùng ORI/非ORI"},
        ],
    }
    return root, meta


def build_operator() -> tuple[SceneNode, dict[str, Any]]:
    """
    Compact stylized Kyocera factory operator (1.68 m tall, light-gray polo uniform,
    navy trousers, royal-blue cleanroom cap) facing +Z toward the workbench.
    """
    root = SceneNode("Operator_Root")
    body = root.child("body")
    # Shoes & navy trousers
    for sx_s in (-0.095, 0.095):
        body.box("chassis_dark", 0.095, 0.06, 0.19, (sx_s, 0.03, 0.03))
        body.cyl("uniform_navy", 0.062, 0.050, 0.78, (sx_s, 0.45, 0.0), segments=10)
    body.box("uniform_navy", 0.30, 0.14, 0.18, (0.0, 0.87, 0.0))

    # Torso: light-gray Kyocera short-sleeve uniform with navy shoulder/collar accent & ID badge
    torso = root.child("torso", translation=(0.0, 0.94, 0.0))
    torso.box("uniform_shirt", 0.34, 0.44, 0.20, (0.0, 0.22, 0.0))
    torso.box("uniform_navy", 0.35, 0.055, 0.21, (0.0, 0.415, 0.0))
    torso.box("label_white", 0.065, 0.085, 0.012, (0.08, 0.28, 0.105))  # chest ID badge
    torso.box("cap_blue", 0.04, 0.018, 0.014, (0.08, 0.315, 0.107))

    # Neck, head & royal-blue cleanroom cap (facing +Z)
    torso.cyl("skin_tone", 0.046, 0.048, 0.08, (0.0, 0.48, 0.0), segments=10)
    torso.sphere("skin_tone", 0.105, (0.0, 0.60, 0.01))
    torso.sphere("cap_blue", 0.114, (0.0, 0.635, -0.01))
    torso.box("cap_blue", 0.15, 0.025, 0.11, (0.0, 0.65, 0.085))  # cap brim facing +Z

    # Animated arms reaching forward (+Z) over green ESD tabletop
    arms = torso.child("arms_group", translation=(0.0, 0.36, 0.02))
    for sx_s in (-0.21, 0.21):
        arms.cyl("uniform_shirt", 0.048, 0.042, 0.22, (sx_s, -0.09, 0.04), rot=(math.radians(-28), 0.0, 0.0), segments=8)
        arms.cyl("skin_tone", 0.036, 0.032, 0.24, (sx_s * 0.85, -0.17, 0.19), rot=(math.radians(-78), 0.0, 0.0), segments=8)
        arms.sphere("skin_tone", 0.036, (sx_s * 0.72, -0.18, 0.31))

    meta = {
        "role": "Công nhân lắp ráp trên line AMS (80 người = 20 người/line, đứng phía ngoài bàn thao tác, tách biệt hoàn toàn với hành lang xe)",
        "capacity": "Thao tác theo nhịp Takt 115 s; nhấc thùng Oricon đầy từ tầng trên STD sang Giá Ori và đặt vỏ rỗng vào tầng dưới STD",
        "reference": "IMG_20260928_105307.jpg · Dữ liệu mô phỏng 4 line 1 (2).xlsx (Detail layout)",
        "animatable_nodes": ["torso", "arms_group"],
        "cargo_slots": [],
    }
    return root, meta


def build_env_assets() -> list[tuple[str, Any]]:
    return [
        ("workbench_3tier.glb", build_workbench_3tier),
        ("std_rack.glb", build_std_rack),
        ("ams_rack_5tier.glb", build_ams_rack_5tier),
        ("conveyor_seg.glb", build_conveyor_seg),
        ("han_c_rack.glb", build_han_c_rack),
        ("cellcon_rack_12tier.glb", build_cellcon_rack_12tier),
        ("cell_in_robot.glb", build_cell_in_robot),
        ("cellcon_sorter.glb", build_cellcon_sorter),
        ("oricon_gate.glb", build_oricon_gate),
        ("gia_ori_rack.glb", build_gia_ori_rack),
        ("operator.glb", build_operator),
    ]


def build_cargo_assets() -> list[tuple[str, SceneNode, str]]:
    ori = SceneNode("Oricon_Box_Root")
    add_oricon_tote(ori, sx=0.53, sy=0.31, sz=0.366, base_y=0.0, closed_lid=True, hudson_tags=True)
    ori_emp = SceneNode("Oricon_Empty_Box_Root")
    add_oricon_tote(ori_emp, sx=0.53, sy=0.25, sz=0.366, base_y=0.0, closed_lid=False, hudson_tags=False)
    ori_emp.box("safety_yellow", 0.38, 0.055, 0.008, (0.0, 0.14, 0.186))
    ori_emp.box("safety_yellow", 0.38, 0.055, 0.008, (0.0, 0.14, -0.186))
    cell = SceneNode("Cellcon_Box_Root")
    add_cellcon_box(cell, sx=0.190, sy=0.140, sz=0.189, base_y=0.0, mat="cellcon_clear")
    cell.box("oricon_sky", 0.194, 0.018, 0.193, (0.0, 0.135, 0.0))
    ctn = SceneNode("NonOricon_Carton_Root")
    add_non_oricon_carton(ctn, sx=0.45, sy=0.30, sz=0.35, base_y=0.0)
    agv_blue = SceneNode("Agv_Blue_Box_Root")
    agv_blue.box("agv_blue_tote", 0.48, 0.30, 0.36, (0.0, 0.15, 0.0))
    agv_blue.box("agv_blue_lid", 0.495, 0.024, 0.375, (0.0, 0.312, 0.0))
    agv_blue.box("label_white", 0.14, 0.09, 0.006, (0.0, 0.17, 0.182))
    agv_blue.box("label_white", 0.14, 0.09, 0.006, (0.0, 0.17, -0.182))
    return [
        ("oricon_box.glb", ori, "Thùng nhựa gập Oricon đầy KDTVN/HUDSON — thân đen nhám, nắp xanh da trời nhạt (CTU / ACR)"),
        ("oricon_empty_box.glb", ori_emp, "Vỏ thùng Oricon rỗng — mở nắp + dải vàng nhận diện trả về tầng dưới STD & điểm 32"),
        ("cellcon_box.glb", cell, "Hộp linh kiện nhỏ Cellcon nhựa trong nắp xanh (AMM)"),
        ("non_oricon_carton.glb", ctn, "Thùng carton thường 非Oricon (AGV)"),
        ("agv_blue_box.glb", agv_blue, "Thùng nhựa xanh dương lớn 非Oricon đặt gầm bàn / STD (AGV)"),
    ]


# ---------------------------------------------------------------------------
# Crisp 2D top-down SVG sprites (forward = right +X, easy to rotate by heading)
# ---------------------------------------------------------------------------
def write_svg_sprites() -> list[str]:
    SVG_DIR.mkdir(parents=True, exist_ok=True)
    sprites = {
        "acr_top.svg": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 96" width="120" height="96">
  <rect x="6" y="7" width="104" height="82" rx="12" fill="#e9edf0" stroke="#1a1e24" stroke-width="4"/>
  <rect x="14" y="13" width="88" height="70" rx="4" fill="#cfd6df" stroke="#64748b" stroke-width="2"/>
  <rect x="24" y="20" width="58" height="56" rx="3" fill="#7cc5e3" stroke="#1a1e24" stroke-width="2.5"/>
  <rect x="28" y="21" width="14" height="5" fill="#ea580c"/>
  <rect x="86" y="34" width="12" height="28" rx="1.5" fill="#e6c82e" stroke="#64748b" stroke-width="1"/>
  <rect x="8" y="11" width="6" height="12" rx="1.5" fill="#2563eb"/>
  <rect x="8" y="73" width="6" height="12" rx="1.5" fill="#2563eb"/>
  <rect x="102" y="11" width="6" height="12" rx="1.5" fill="#2563eb"/>
  <rect x="102" y="73" width="6" height="12" rx="1.5" fill="#2563eb"/>
  <polygon points="116,48 106,41 106,55" fill="#2563eb"/>
  <text x="53" y="52" font-family="Segoe UI,sans-serif" font-size="11.5" font-weight="700" fill="#0f172a" text-anchor="middle">ACR</text>
</svg>""",
        "ctu_top.svg": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 92" width="120" height="92">
  <rect x="6" y="7" width="104" height="78" rx="10" fill="#1a1e24" stroke="#475569" stroke-width="2.5"/>
  <rect x="24" y="7" width="68" height="78" fill="#e9edf0"/>
  <rect x="16" y="14" width="76" height="64" rx="3" fill="none" stroke="#94a3b8" stroke-width="2.5"/>
  <rect x="22" y="20" width="58" height="52" rx="3" fill="#7cc5e3" stroke="#1a1e24" stroke-width="2.5"/>
  <rect x="26" y="21" width="14" height="5" fill="#ea580c"/>
  <rect x="9" y="11" width="6" height="12" rx="1.5" fill="#2563eb"/>
  <rect x="9" y="69" width="6" height="12" rx="1.5" fill="#2563eb"/>
  <rect x="101" y="11" width="6" height="12" rx="1.5" fill="#2563eb"/>
  <rect x="101" y="69" width="6" height="12" rx="1.5" fill="#2563eb"/>
  <polygon points="116,46 106,39 106,53" fill="#2563eb"/>
  <text x="51" y="50" font-family="Segoe UI,sans-serif" font-size="11.5" font-weight="700" fill="#0f172a" text-anchor="middle">CTU</text>
</svg>""",
        "amm_top.svg": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 146 82" width="146" height="82">
  <rect x="6" y="7" width="130" height="68" rx="11" fill="#1c2026" stroke="#059669" stroke-width="4"/>
  <rect x="14" y="13" width="66" height="56" rx="3" fill="#272c35" stroke="#9aa3ae" stroke-width="2"/>
  <rect x="21" y="19" width="24" height="20" rx="2" fill="#0d9488"/>
  <rect x="49" y="19" width="24" height="20" rx="2" fill="#475569"/>
  <rect x="21" y="43" width="24" height="20" rx="2" fill="#475569"/>
  <rect x="49" y="43" width="24" height="20" rx="2" fill="#0d9488"/>
  <rect x="85" y="13" width="42" height="56" rx="3" fill="#bcc5d0" stroke="#64748b" stroke-width="1.5"/>
  <line x1="106" y1="41" x2="62" y2="30" stroke="#4f5865" stroke-width="9" stroke-linecap="round"/>
  <circle cx="106" cy="41" r="10" fill="#7b8490" stroke="#1e293b" stroke-width="1.8"/>
  <circle cx="122" cy="22" r="4.5" fill="#34d399" stroke="#064e3b" stroke-width="1.2"/>
  <circle cx="136" cy="54" r="3.8" fill="#dc2626" stroke="#facc15" stroke-width="1.5"/>
  <polygon points="141,41 131,34 131,48" fill="#38bdf8"/>
</svg>""",
        "agv_top.svg": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 162 92" width="162" height="92">
  <rect x="8" y="10" width="70" height="72" rx="4" fill="#38414f" stroke="#94a3b8" stroke-width="2.5"/>
  <rect x="20" y="20" width="18" height="22" rx="2" fill="#14171c"/>
  <rect x="46" y="20" width="18" height="22" rx="2" fill="#14171c"/>
  <rect x="20" y="50" width="44" height="20" rx="2" fill="#b91c1c" opacity="0.85"/>
  <rect x="26" y="82" width="28" height="6" rx="1.5" fill="#38bdf8" stroke="#1e293b" stroke-width="1"/>
  <rect x="82" y="9" width="68" height="74" rx="7" fill="#facc15" stroke="#a16207" stroke-width="2.5"/>
  <rect x="91" y="17" width="50" height="58" rx="3" fill="#1e62d8" stroke="#93c5fd" stroke-width="2"/>
  <circle cx="80" cy="46" r="4.5" fill="#fbbf24" stroke="#1e293b" stroke-width="1.2"/>
  <polygon points="158,46 148,39 148,53" fill="#eab308"/>
  <text x="116" y="50" font-family="Segoe UI,sans-serif" font-size="11" font-weight="700" fill="#ffffff" text-anchor="middle">AGV 3T</text>
</svg>""",
    }
    names: list[str] = []
    for fname, content in sprites.items():
        (SVG_DIR / fname).write_text(content + "\n", encoding="utf-8")
        names.append(f"svg/{fname}")
    return names


# ---------------------------------------------------------------------------
# Strict binary glTF 2.0 integrity check
# ---------------------------------------------------------------------------
def validate_glb(path: Path) -> None:
    data = path.read_bytes()
    magic, version, total_len = struct.unpack_from("<III", data, 0)
    assert magic == 0x46546C67, f"{path.name}: bad magic"
    assert version == 2, f"{path.name}: bad version {version}"
    assert total_len == len(data), f"{path.name}: length mismatch"
    j_len, j_type = struct.unpack_from("<II", data, 12)
    assert j_type == 0x4E4F534A and j_len % 4 == 0
    gltf = json.loads(data[20 : 20 + j_len].decode("utf-8"))
    b_off = 20 + j_len
    b_len, b_type = struct.unpack_from("<II", data, b_off)
    assert b_type == 0x004E4942 and b_len % 4 == 0
    assert b_len == gltf["buffers"][0]["byteLength"]
    blob = memoryview(data[b_off + 8 : b_off + 8 + b_len])
    for acc in gltf["accessors"]:
        bv = gltf["bufferViews"][acc["bufferView"]]
        seg = blob[bv["byteOffset"] : bv["byteOffset"] + bv["byteLength"]]
        if acc["componentType"] == 5126:
            arr = np.frombuffer(seg, dtype="<f4").reshape(acc["count"], 3)
            assert np.isfinite(arr).all(), f"{path.name}: non-finite floats"
        elif acc["componentType"] == 5125:
            arr = np.frombuffer(seg, dtype="<u4")
            assert len(arr) == acc["count"]


# ---------------------------------------------------------------------------
# Offline interactive Three.js preview (parses the REAL embedded .glb bytes)
# ---------------------------------------------------------------------------
def copy_three_libs() -> None:
    LIB_DIR.mkdir(parents=True, exist_ok=True)
    for fname in ("three.min.js", "OrbitControls.js"):
        src = THREE_SRC_DIR / fname
        if src.exists():
            shutil.copy2(src, LIB_DIR / fname)


def write_preview_html(manifest: dict[str, Any], glb_files: list[str]) -> None:
    b64_map = {fn: base64.b64encode((OUT_DIR / fn).read_bytes()).decode("ascii") for fn in glb_files}
    svg_map = {
        k: (OUT_DIR / f"svg/{k}_top.svg").read_text(encoding="utf-8")
        for k in ("acr", "ctu", "amm", "agv")
    }
    html = f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>AMS 4-Line — Xem trước Asset 3D &amp; 2D (ACR · CTU · AMM · AGV)</title>
<style>
  :root {{ --bg:#0f172a; --panel:#1e293b; --border:#334155; --txt:#f1f5f9; --muted:#94a3b8; --pri:#38bdf8; }}
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  body {{ font-family:'Segoe UI',system-ui,sans-serif; background:var(--bg); color:var(--txt); height:100vh; display:grid; grid-template-columns:300px 1fr; overflow:hidden; }}
  aside {{ background:var(--panel); border-right:1px solid var(--border); padding:16px; overflow-y:auto; display:flex; flex-direction:column; gap:14px; }}
  h1 {{ font-size:15px; line-height:1.35; color:#fff; }}
  .sub {{ font-size:12px; color:var(--muted); margin-top:3px; }}
  .sec-title {{ font-size:11px; font-weight:700; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); margin-bottom:6px; }}
  .btn-grid {{ display:grid; grid-template-columns:1fr 1fr; gap:6px; }}
  button {{ background:#0f172a; color:var(--txt); border:1px solid var(--border); border-radius:8px; padding:8px 10px; font-size:12px; font-weight:600; cursor:pointer; transition:.15s; text-align:left; }}
  button:hover {{ border-color:var(--pri); }}
  button.active {{ background:#0284c7; border-color:#38bdf8; color:#fff; }}
  button.full {{ grid-column:1 / -1; text-align:center; }}
  .state-row {{ display:flex; gap:6px; flex-wrap:wrap; }}
  .dot-btn {{ display:flex; align-items:center; gap:5px; padding:5px 8px; font-size:11px; }}
  .dot {{ width:10px; height:10px; border-radius:50%; display:inline-block; }}
  .toggle-row {{ display:flex; flex-direction:column; gap:6px; font-size:12px; }}
  label {{ display:flex; align-items:center; gap:8px; cursor:pointer; }}
  .info-box {{ background:#0f172a; border:1px solid var(--border); border-radius:8px; padding:10px; font-size:12px; line-height:1.5; }}
  .info-box code {{ color:#7dd3fc; font-size:11px; }}
  .svg-grid {{ display:grid; grid-template-columns:1fr 1fr; gap:6px; }}
  .svg-card {{ background:#0f172a; border:1px solid var(--border); border-radius:8px; padding:6px; text-align:center; }}
  .svg-card svg {{ width:100%; height:44px; display:block; }}
  .svg-card span {{ font-size:10px; color:var(--muted); }}
  main {{ position:relative; width:100%; height:100%; }}
  canvas {{ display:block; width:100%; height:100%; }}
  .hud {{ position:absolute; left:14px; top:14px; background:rgba(15,23,42,.78); backdrop-filter:blur(6px); border:1px solid var(--border); border-radius:10px; padding:8px 12px; font-size:12px; pointer-events:none; }}
  .hud b {{ color:#38bdf8; }}
  .hint {{ position:absolute; right:14px; bottom:12px; font-size:11px; color:#cbd5e1; background:rgba(15,23,42,.68); padding:5px 10px; border-radius:6px; pointer-events:none; }}
</style>
</head>
<body>
<aside>
  <div>
    <h1>AMS 4-Line 3D Asset Pack</h1>
    <div class="sub">Chuẩn glTF 2.0 (<code>.glb</code>) · 1 unit = 1 m · Y-up · +Z forward · chạy offline 100%</div>
  </div>
  <div>
    <div class="sec-title">Đội xe &amp; thùng hàng</div>
    <div class="btn-grid" id="model-btns">
      <button class="full active" data-key="lineup">Cả 4 xe cùng tỷ lệ thật</button>
      <button data-key="acr.glb">ACR #42 (1–1)</button>
      <button data-key="ctu.glb">CTU #128 (1–1)</button>
      <button data-key="amm.glb">AMM (Tay 6 trục)</button>
      <button data-key="agv.glb">AGV 3 tầng</button>
      <button class="full" data-key="cargo">3 loại thùng rời (Oricon / Cellcon / Carton)</button>
      <button class="full" data-key="station" style="border-color:#0ea5e9">Cụm mẫu cạnh line (tỷ lệ 1:1)</button>
      <button data-key="workbench_3tier.glb">Bàn 3 tầng</button>
      <button data-key="std_rack.glb">Giá STD 2 tầng</button>
      <button data-key="ams_rack_5tier.glb">Kệ AMS 5 tầng</button>
      <button data-key="conveyor_seg.glb">Băng tải 2 m</button>
      <button data-key="han_c_rack.glb">Giá HAN_C棚 7 m (PA 2 · 8 tầng)</button>
      <button data-key="cellcon_rack_12tier.glb">Giá CELL-CON 12 tầng (×4)</button>
      <button data-key="cell_in_robot.glb">Robot xám CELL-入庫 (ray)</button>
      <button data-key="cellcon_sorter.glb">Vị trí phân loại P/S + Baffa</button>
    </div>
  </div>
  <div>
    <div class="sec-title">Góc nhìn nhanh</div>
    <div class="btn-grid" id="cam-btns">
      <button data-cam="iso">Isometric 3/4</button>
      <button data-cam="front">Mặt trước (+Z)</button>
      <button data-cam="side">Mặt bên (+X)</button>
      <button data-cam="top">Từ trên (+Y)</button>
    </div>
  </div>
  <div>
    <div class="sec-title">Đèn trạng thái (kiểu FlexSim)</div>
    <div class="state-row" id="state-btns">
      <button class="dot-btn active" data-col="#facc15"><span class="dot" style="background:#facc15"></span>Loaded</button>
      <button class="dot-btn" data-col="#f97316"><span class="dot" style="background:#f97316"></span>Empty</button>
      <button class="dot-btn" data-col="#1d4ed8"><span class="dot" style="background:#1d4ed8"></span>Blocked</button>
      <button class="dot-btn" data-col="#a855f7"><span class="dot" style="background:#a855f7"></span>Load/Unload</button>
      <button class="dot-btn" data-col="#10b981"><span class="dot" style="background:#10b981"></span>Ready</button>
      <button class="dot-btn" data-col="#94a3b8"><span class="dot" style="background:#94a3b8"></span>Idle</button>
    </div>
  </div>
  <div class="toggle-row">
    <div class="sec-title">Tùy chọn động</div>
    <label><input type="checkbox" id="chk-cargo" checked> Hiển thị hàng đầy trên xe / kệ</label>
    <label><input type="checkbox" id="chk-empty"> Hiển thị vỏ rỗng (CTU / STD / Bàn / HAN-C)</label>
    <label><input type="checkbox" id="chk-anim" checked> Chuyển động thử (ACR / CTU / AMM / AGV / Robot)</label>
  </div>
  <div>
    <div class="sec-title">Thông số kỹ thuật</div>
    <div class="info-box" id="info-box"></div>
  </div>
  <div>
    <div class="sec-title">Icon 2D Top-Down (<code>svg/</code>)</div>
    <div class="svg-grid">
      <div class="svg-card">{svg_map["acr"]}<span>acr_top.svg</span></div>
      <div class="svg-card">{svg_map["ctu"]}<span>ctu_top.svg</span></div>
      <div class="svg-card">{svg_map["amm"]}<span>amm_top.svg</span></div>
      <div class="svg-card">{svg_map["agv"]}<span>agv_top.svg</span></div>
    </div>
  </div>
</aside>
<main id="viewport">
  <div class="hud" id="hud">Đang khởi tạo...</div>
  <div class="hint">Kéo trái: xoay · Cuộn: phóng to/nhỏ · Kéo phải: di chuyển</div>
</main>
<script src="lib/three.min.js"></script>
<script src="lib/OrbitControls.js"></script>
<script>
const MANIFEST = {json.dumps(manifest, ensure_ascii=False)};
const GLB_B64 = {json.dumps(b64_map)};

// Minimal standards-compliant binary glTF 2.0 loader for Three.js r12x (no CDN needed)
function parseGLB(b64) {{
  const binStr = atob(b64);
  const bytes = new Uint8Array(binStr.length);
  for (let i = 0; i < binStr.length; i++) bytes[i] = binStr.charCodeAt(i);
  const dv = new DataView(bytes.buffer);
  if (dv.getUint32(0, true) !== 0x46546C67) throw new Error('Invalid GLB header');
  const jLen = dv.getUint32(12, true);
  const gltf = JSON.parse(new TextDecoder().decode(bytes.subarray(20, 20 + jLen)));
  const bOff = 20 + jLen + 8;
  const bin = bytes.buffer.slice(bOff);

  const materials = (gltf.materials || []).map(m => {{
    const pbr = m.pbrMetallicRoughness || {{}};
    const c = pbr.baseColorFactor || [0.8, 0.8, 0.8, 1];
    const col = new THREE.Color().setRGB(c[0], c[1], c[2]);
    const mat = new THREE.MeshStandardMaterial({{
      name: m.name || '',
      color: col,
      metalness: pbr.metallicFactor ?? 0.2,
      roughness: pbr.roughnessFactor ?? 0.5,
    }});
    if (m.emissiveFactor) {{
      mat.emissive = new THREE.Color().setRGB(m.emissiveFactor[0], m.emissiveFactor[1], m.emissiveFactor[2]);
    }}
    return mat;
  }});

  function readAccessor(idx) {{
    const acc = gltf.accessors[idx];
    const bv = gltf.bufferViews[acc.bufferView];
    const off = (bv.byteOffset || 0) + (acc.byteOffset || 0);
    const comps = acc.type === 'VEC3' ? 3 : acc.type === 'VEC2' ? 2 : 1;
    if (acc.componentType === 5126) return new Float32Array(bin, off, acc.count * comps);
    if (acc.componentType === 5125) return new Uint32Array(bin, off, acc.count * comps);
    throw new Error('Unsupported componentType ' + acc.componentType);
  }}

  const objects = (gltf.nodes || []).map(n => {{
    const grp = new THREE.Group();
    grp.name = n.name || '';
    if (n.translation) grp.position.set(n.translation[0], n.translation[1], n.translation[2]);
    if (n.rotation) grp.quaternion.set(n.rotation[0], n.rotation[1], n.rotation[2], n.rotation[3]);
    if (n.mesh !== undefined) {{
      for (const pr of gltf.meshes[n.mesh].primitives) {{
        const geom = new THREE.BufferGeometry();
        geom.setAttribute('position', new THREE.BufferAttribute(readAccessor(pr.attributes.POSITION), 3));
        geom.setAttribute('normal', new THREE.BufferAttribute(readAccessor(pr.attributes.NORMAL), 3));
        geom.setIndex(new THREE.BufferAttribute(readAccessor(pr.indices), 1));
        const mesh = new THREE.Mesh(geom, materials[pr.material].clone());
        mesh.castShadow = true;
        mesh.receiveShadow = true;
        grp.add(mesh);
      }}
    }}
    return grp;
  }});
  (gltf.nodes || []).forEach((n, i) => {{
    for (const ci of (n.children || [])) objects[i].add(objects[ci]);
  }});
  const root = new THREE.Group();
  for (const ni of gltf.scenes[0].nodes) root.add(objects[ni]);
  return root;
}}

const container = document.getElementById('viewport');
const scene = new THREE.Scene();
scene.background = new THREE.Color('#c7d3e3');

const camera = new THREE.PerspectiveCamera(38, container.clientWidth / container.clientHeight, 0.05, 80);
const renderer = new THREE.WebGLRenderer({{ antialias: true, preserveDrawingBuffer: true }});
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setSize(container.clientWidth, container.clientHeight);
renderer.outputEncoding = THREE.sRGBEncoding;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.98;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
container.appendChild(renderer.domElement);

const controls = new THREE.OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;

// Studio lighting
scene.add(new THREE.HemisphereLight(0xf1f5f9, 0x475569, 0.88));
const key = new THREE.DirectionalLight(0xffffff, 1.08);
key.position.set(6, 10, 7);
key.castShadow = true;
key.shadow.mapSize.set(1024, 1024);
key.shadow.camera.left = -9; key.shadow.camera.right = 9;
key.shadow.camera.top = 9; key.shadow.camera.bottom = -9;
scene.add(key);
const rim = new THREE.DirectionalLight(0x93c5fd, 0.42);
rim.position.set(-6, 5, -6);
scene.add(rim);

// Ground + 0.5 m engineering grid
const floor = new THREE.Mesh(new THREE.PlaneGeometry(40, 40), new THREE.MeshStandardMaterial({{ color: 0xd5dfec, roughness: 0.92, metalness: 0.0 }}));
floor.rotation.x = -Math.PI / 2;
floor.receiveShadow = true;
scene.add(floor);
const grid = new THREE.GridHelper(16, 32, 0x475569, 0x9fb0c4);
grid.position.y = 0.002;
scene.add(grid);

const stage = new THREE.Group();
scene.add(stage);

let currentKey = 'lineup';
let beaconHex = '#2563eb';
let showCargo = true;
let showEmpty = false;
let animOn = true;
let activeRoots = [];

function applyState() {{
  const col = new THREE.Color(beaconHex);
  for (const r of activeRoots) {{
    r.traverse(obj => {{
      if (obj.name === 'cargo_slot_empty') {{
        obj.visible = showEmpty;
      }} else if (obj.name && (obj.name.startsWith('cargo_slot_') || obj.name === 'cargo_active' || obj.name === 'cargo_held')) {{
        obj.visible = showCargo;
      }}
      if (obj.name === 'beacon_led') {{
        obj.traverse(m => {{
          if (m.isMesh && m.material && m.material.name && (m.material.name.startsWith('beacon') || m.material.name === 'led_amber' || m.material.name === 'led_blue')) {{
            m.material.color.copy(col);
            m.material.emissive.copy(col);
          }}
        }});
      }}
    }});
  }}
}}

function frameView(mode) {{
  const box = new THREE.Box3().setFromObject(stage);
  const center = box.getCenter(new THREE.Vector3());
  const size = box.getSize(new THREE.Vector3());
  const d = Math.max(size.x, size.y, size.z) * 1.64;
  controls.target.copy(center);
  if (mode === 'front') camera.position.set(center.x, center.y + size.y * 0.12, center.z + d * 1.15);
  else if (mode === 'side') camera.position.set(center.x + d * 1.15, center.y + size.y * 0.12, center.z);
  else if (mode === 'top') camera.position.set(center.x, center.y + d * 1.35, center.z + 0.01);
  else camera.position.set(center.x + d * 0.72, center.y + d * 0.48, center.z + d * 0.86);
  controls.update();
}}

function showModel(key) {{
  currentKey = key;
  while (stage.children.length) stage.remove(stage.children[0]);
  activeRoots = [];
  const info = document.getElementById('info-box');
  const hud = document.getElementById('hud');

  if (key === 'lineup') {{
    const items = [
      ['acr.glb', -2.35],
      ['ctu.glb', -0.78],
      ['amm.glb', 0.78],
      ['agv.glb', 2.35],
    ];
    for (const [fn, x] of items) {{
      const g = parseGLB(GLB_B64[fn]);
      g.position.x = x;
      stage.add(g);
      activeRoots.push(g);
    }}
    hud.innerHTML = '<b>Đội hình 4 xe AMS (tỷ lệ 1:1)</b> — trái → phải: ACR #42 (2,6 m) · CTU #128 (1,3 m) · AMM (1,8 m) · AGV 3 tầng (2,0 m)';
    info.innerHTML = 'Mỗi ô lưới sàn = <b>0,5 m × 0,5 m</b>.<br>Tất cả 12 file <code>.glb</code> độc lập, trục <code>+Y</code> hướng lên, <code>+Z</code> hướng tiến, đáy tiếp xúc <code>y = 0</code>.<br>Bấm từng thiết bị ở trên để soi chi tiết kích thước &amp; node chuyển động.';
  }} else if (key === 'station') {{
    const layout = [
      ['ams_rack_5tier.glb', -1.85, -2.45, 0],
      ['acr.glb', -1.85, -1.48, Math.PI * 0.5],
      ['conveyor_seg.glb', 1.35, -2.35, 0],
      ['std_rack.glb', -2.05, 0.0, 0],
      ['workbench_3tier.glb', -0.96, 0.08, Math.PI],
      ['workbench_3tier.glb', 0.12, 0.08, Math.PI],
      ['std_rack.glb', 1.22, 0.0, 0],
      ['ctu.glb', -2.05, 0.94, Math.PI * 0.5],
      ['amm.glb', -0.42, 0.96, Math.PI * 0.5],
      ['agv.glb', 1.92, 0.98, Math.PI * 0.5],
    ];
    for (const [fn, x, z, ry] of layout) {{
      const g = parseGLB(GLB_B64[fn]);
      g.position.set(x, 0, z);
      g.rotation.y = ry;
      stage.add(g);
      activeRoots.push(g);
    }}
    hud.innerHTML = '<b>Cụm mẫu AMS (tỷ lệ 1:1)</b> — sau: Kệ AMS 5 tầng + ACR #42 + Băng tải 2 m · trước: Giá STD + 2 Bàn 3 tầng ↔ CTU #128 · AMM · AGV 3 tầng';
    info.innerHTML = 'Hành lang chung (phía trước <code>+Z</code>): CTU #128 phục vụ giá STD (1–1), AMM áp sát mặt sau bàn 3 tầng (cấp Cellcon), AGV 3 tầng căn khoang thang nâng vào giá STD/gầm bàn.<br>Mặt bàn xanh ESD quay vào phía trong line (<code>-Z</code>) cho công nhân lắp ráp.';
  }} else if (key === 'cargo') {{
    const items = [['oricon_box.glb', -0.75], ['cellcon_box.glb', 0.0], ['non_oricon_carton.glb', 0.75]];
    for (const [fn, x] of items) {{
      const g = parseGLB(GLB_B64[fn]);
      g.position.x = x;
      stage.add(g);
      activeRoots.push(g);
    }}
    hud.innerHTML = '<b>3 loại thùng rời</b> — Oricon KDTVN/HUDSON (đen/xanh nhạt) · Cellcon (ngọc) · Carton 非Oricon (nâu)';
    info.innerHTML = MANIFEST.cargo.map(c => `<b>${{c.file}}</b>: ${{c.size_m.x_width}}×${{c.size_m.z_length}}×${{c.size_m.y_height}} m (${{(c.bytes/1024).toFixed(1)}} KB)`).join('<br>');
  }} else {{
    const g = parseGLB(GLB_B64[key]);
    stage.add(g);
    activeRoots.push(g);
    const m = [...MANIFEST.vehicles, ...MANIFEST.environment].find(v => v.file === key);
    const refHtml = m.reference ? `<br><b>Nguồn:</b> ${{m.reference}}` : '';
    hud.innerHTML = `<b>${{m.file}}</b> · ${{m.size_m.x_width}} m (R) × ${{m.size_m.z_length}} m (D) × ${{m.size_m.y_height}} m (C) · ${{m.triangles}} tris · ${{(m.bytes/1024).toFixed(1)}} KB`;
    info.innerHTML = `${{m.role}}<br><br><b>Sức chứa:</b> ${{m.capacity}}${{refHtml}}<br><b>Node động:</b> <code>${{m.animatable_nodes.join(', ')}}</code><br><b>SHA-256:</b> <code>${{m.sha256}}...</code>`;
  }}
  applyState();
  frameView('iso');
}}

document.querySelectorAll('#model-btns button').forEach(b => b.onclick = () => {{
  document.querySelectorAll('#model-btns button').forEach(x => x.classList.remove('active'));
  b.classList.add('active');
  showModel(b.dataset.key);
}});
document.querySelectorAll('#cam-btns button').forEach(b => b.onclick = () => frameView(b.dataset.cam));
document.querySelectorAll('#state-btns button').forEach(b => b.onclick = () => {{
  document.querySelectorAll('#state-btns button').forEach(x => x.classList.remove('active'));
  b.classList.add('active');
  beaconHex = b.dataset.col;
  applyState();
}});
document.getElementById('chk-cargo').onchange = e => {{ showCargo = e.target.checked; applyState(); }};
document.getElementById('chk-empty').onchange = e => {{ showEmpty = e.target.checked; applyState(); }};
document.getElementById('chk-anim').onchange = e => {{ animOn = e.target.checked; }};
window.addEventListener('resize', () => {{
  camera.aspect = container.clientWidth / container.clientHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(container.clientWidth, container.clientHeight);
}});

// Expose hook for automated inspection
window.__preview = {{ showModel, frameView, setAnim: v => {{ animOn = v; }}, setCargo: v => {{ showCargo = v; applyState(); }}, setEmpty: v => {{ showEmpty = v; applyState(); }}, renderOnce: () => renderer.render(scene, camera) }};

const clock = new THREE.Clock();
let phase = 0;
function animate() {{
  requestAnimationFrame(animate);
  const dt = clock.getDelta();
  if (animOn) phase += dt;
  for (const r of activeRoots) {{
    const lift = r.getObjectByName('telescopic_lift');
    if (lift) lift.position.y = 1.48 + Math.sin(phase * 1.1) * 0.56;
    const tr = r.getObjectByName('transfer_unit');
    if (tr) tr.position.x = Math.sin(phase * 1.3) * 0.18;
    const j1 = r.getObjectByName('arm_j1');
    if (j1) j1.rotation.y = Math.sin(phase * 0.9) * 0.42;
    const al = r.getObjectByName('agv_lift');
    if (al) al.position.y = 0.84 + Math.sin(phase * 1.0) * 0.46;
    const ash = r.getObjectByName('agv_shuttle');
    if (ash) ash.position.x = Math.sin(phase * 2.0) * 0.14;
    const cr = r.getObjectByName('cell_in_robot');
    if (cr) cr.rotation.y = Math.sin(phase * 0.8) * 0.35;
    const rc = r.getObjectByName('rail_carriage');
    if (rc) rc.position.z = Math.sin(phase * 0.45) * 1.15;
    const sr = r.getObjectByName('sorter_robot');
    if (sr) sr.rotation.y = Math.sin(phase * 0.95) * 0.45;
    const eld = r.getObjectByName('east_lift_deck');
    if (eld) eld.position.y = 0.78 + Math.sin(phase * 0.7) * 0.16;
    const hsb = r.getObjectByName('han_c_slide_box');
    if (hsb) {{
      const u = (phase * 0.18) % 1.0;
      const ease = u < 0.78 ? Math.pow(u / 0.78, 1.35) : 1.0;
      const sPos = 0.26 + ease * (1.656 - 0.26);
      hsb.position.x = -2.74 + Math.cos(-0.065599) * sPos;
      hsb.position.y = 2.205 + Math.sin(-0.065599) * sPos;
    }}
  }}
  controls.update();
  renderer.render(scene, camera);
}}

showModel('lineup');
animate();
</script>
</body>
</html>
"""
    (OUT_DIR / "preview.html").write_text(html, encoding="utf-8")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    vehicles_meta: list[dict[str, Any]] = []
    glb_files: list[str] = []

    for fname, builder in [
        ("acr.glb", build_acr),
        ("ctu.glb", build_ctu),
        ("amm.glb", build_amm),
        ("agv.glb", build_agv),
    ]:
        root, extra = builder()
        out_path = OUT_DIR / fname
        stats = export_glb(root, out_path)
        validate_glb(out_path)
        stats.update(extra)
        vehicles_meta.append(stats)
        glb_files.append(fname)
        print(f"OK {fname:22s} | {stats['bytes']:7,d} B | {stats['triangles']:5d} tris | size={stats['size_m']} | min_y={stats['min_y']}")

    cargo_meta: list[dict[str, Any]] = []
    for fname, root, desc in build_cargo_assets():
        out_path = OUT_DIR / fname
        stats = export_glb(root, out_path)
        validate_glb(out_path)
        stats["role"] = desc
        cargo_meta.append(stats)
        glb_files.append(fname)
        print(f"OK {fname:22s} | {stats['bytes']:7,d} B | {stats['triangles']:5d} tris | size={stats['size_m']} | min_y={stats['min_y']}")

    env_meta: list[dict[str, Any]] = []
    for fname, builder in build_env_assets():
        root, extra = builder()
        out_path = OUT_DIR / fname
        stats = export_glb(root, out_path)
        validate_glb(out_path)
        stats.update(extra)
        env_meta.append(stats)
        glb_files.append(fname)
        print(f"OK {fname:22s} | {stats['bytes']:7,d} B | {stats['triangles']:5d} tris | size={stats['size_m']} | min_y={stats['min_y']}")

    svgs = write_svg_sprites()
    manifest = {
        "project": "PM_mophongLayoutAMS",
        "convention": {"format": "glTF 2.0 binary (.glb)", "units": "meters", "up": "+Y", "forward": "+Z", "ground_y": 0.0},
        "flexsim_state_colors": {
            "LoadedTravel": "#facc15",
            "EmptyTravel": "#f97316",
            "Blocked": "#1d4ed8",
            "LoadUnload": "#a855f7",
            "Charging": "#10b981",
            "Idle": "#94a3b8",
        },
        "vehicles": vehicles_meta,
        "cargo": cargo_meta,
        "environment": env_meta,
        "svg_sprites": svgs,
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    copy_three_libs()
    write_preview_html(manifest, glb_files)
    print(f"Generated preview.html ({(OUT_DIR / 'preview.html').stat().st_size:,} B), manifest.json, and {len(svgs)} SVGs.")


if __name__ == "__main__":
    main()
