"""Geometri denah: luas, validasi poligon, titik di dalam poligon, grid titik tengah sel."""
from __future__ import annotations

import math

import numpy as np

from .model import DesignError

_EPS = 1e-9


def polygon_area(poly: list[tuple[float, float]]) -> float:
    """Luas poligon (rumus tali sepatu), selalu positif."""
    a = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return abs(a) / 2.0


def polygon_centroid(poly: list[tuple[float, float]]) -> tuple[float, float]:
    a = 0.0
    cx = cy = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        f = x1 * y2 - x2 * y1
        a += f
        cx += (x1 + x2) * f
        cy += (y1 + y2) * f
    if abs(a) < _EPS:
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        return sum(xs) / len(xs), sum(ys) / len(ys)
    return cx / (3.0 * a), cy / (3.0 * a)


def _cross(o, a, b) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _on_segment(p, q, r) -> bool:
    """r (kolinear dengan p-q) berada di dalam kotak p-q."""
    return (min(p[0], q[0]) - _EPS <= r[0] <= max(p[0], q[0]) + _EPS
            and min(p[1], q[1]) - _EPS <= r[1] <= max(p[1], q[1]) + _EPS)


def _segments_intersect(p1, p2, p3, p4) -> bool:
    d1 = _cross(p3, p4, p1)
    d2 = _cross(p3, p4, p2)
    d3 = _cross(p1, p2, p3)
    d4 = _cross(p1, p2, p4)
    if ((d1 > _EPS and d2 < -_EPS) or (d1 < -_EPS and d2 > _EPS)) and \
       ((d3 > _EPS and d4 < -_EPS) or (d3 < -_EPS and d4 > _EPS)):
        return True
    if abs(d1) <= _EPS and _on_segment(p3, p4, p1):
        return True
    if abs(d2) <= _EPS and _on_segment(p3, p4, p2):
        return True
    if abs(d3) <= _EPS and _on_segment(p1, p2, p3):
        return True
    if abs(d4) <= _EPS and _on_segment(p1, p2, p4):
        return True
    return False


def validate_polygon(raw) -> list[tuple[float, float]]:
    """Memvalidasi poligon denah (F1): minimal 3 titik, tidak berpotongan sendiri, luas > 0.

    Mengembalikan daftar titik (x, y) dalam meter tanpa titik penutup berulang.
    """
    try:
        poly = [(float(p[0]), float(p[1])) for p in raw]
    except (TypeError, ValueError, IndexError):
        raise DesignError("Titik sudut denah harus berupa pasangan angka [x, y] dalam meter.") from None
    if any(not (math.isfinite(x) and math.isfinite(y)) for x, y in poly):
        raise DesignError("Titik sudut denah harus berupa angka yang valid.")
    if len(poly) >= 2 and math.dist(poly[0], poly[-1]) <= _EPS:
        poly = poly[:-1]
    if len(poly) < 3:
        raise DesignError("Denah minimal punya 3 titik sudut.")
    n = len(poly)
    for i in range(n):
        if math.dist(poly[i], poly[(i + 1) % n]) <= _EPS:
            raise DesignError("Ada dua titik sudut berurutan di posisi yang sama; hapus salah satunya.")
    # semua titik segaris: tidak membentuk bidang (pesannya lebih tepat daripada 'berpotongan')
    if all(abs(_cross(poly[0], poly[1], q)) <= _EPS for q in poly[2:]):
        raise DesignError("Luas denah nol; titik sudut tidak membentuk bidang.")
    for i in range(n):
        a1, a2 = poly[i], poly[(i + 1) % n]
        # sisi bersebelahan tidak boleh berbalik arah menumpuk (bentuk 'duri')
        b2 = poly[(i + 2) % n]
        if abs(_cross(a1, a2, b2)) <= _EPS and \
           ((a2[0] - a1[0]) * (b2[0] - a2[0]) + (a2[1] - a1[1]) * (b2[1] - a2[1])) < 0:
            raise DesignError("Denah berpotongan dengan dirinya sendiri; geser titik sudut agar sisinya tidak saling menyilang.")
        for j in range(i + 1, n):
            if j == i + 1 or (i == 0 and j == n - 1):
                continue  # sisi bersebelahan berbagi satu titik sudut
            if _segments_intersect(a1, a2, poly[j], poly[(j + 1) % n]):
                raise DesignError("Denah berpotongan dengan dirinya sendiri; geser titik sudut agar sisinya tidak saling menyilang.")
    if polygon_area(poly) <= _EPS:
        raise DesignError("Luas denah nol; titik sudut tidak membentuk bidang.")
    return poly


def points_in_polygon(px: np.ndarray, py: np.ndarray, poly: list[tuple[float, float]],
                      tol: float = 1e-9) -> np.ndarray:
    """Uji titik di dalam poligon (sinar ke kanan); titik tepat di sisi dihitung di dalam."""
    px = np.asarray(px, dtype=float)
    py = np.asarray(py, dtype=float)
    inside = np.zeros(px.shape, dtype=bool)
    boundary = np.zeros(px.shape, dtype=bool)
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        seg = math.hypot(x2 - x1, y2 - y1)
        cross = (px - x1) * (y2 - y1) - (py - y1) * (x2 - x1)
        on_seg = (np.abs(cross) <= tol * max(seg, 1.0)) \
            & (px >= min(x1, x2) - tol) & (px <= max(x1, x2) + tol) \
            & (py >= min(y1, y2) - tol) & (py <= max(y1, y2) + tol)
        boundary |= on_seg
        crosses = (y1 > py) != (y2 > py)
        with np.errstate(divide="ignore", invalid="ignore"):
            x_int = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
        inside ^= crosses & (px < x_int)
    return inside | boundary


def point_in_polygon(x: float, y: float, poly: list[tuple[float, float]]) -> bool:
    return bool(points_in_polygon(np.array([x]), np.array([y]), poly)[0])


def bbox(poly: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def cell_center_grid(poly: list[tuple[float, float]], grid_m: float):
    """Titik tengah sel berjarak grid_m yang menutupi kotak pembatas poligon.

    Mengembalikan (xs, ys, mask) dengan mask[j, i] = True bila titik (xs[i], ys[j]) di dalam poligon.
    """
    xmin, ymin, xmax, ymax = bbox(poly)
    nx = max(1, int(math.ceil((xmax - xmin) / grid_m - 1e-9)))
    ny = max(1, int(math.ceil((ymax - ymin) / grid_m - 1e-9)))
    xs = xmin + (np.arange(nx) + 0.5) * grid_m
    ys = ymin + (np.arange(ny) + 0.5) * grid_m
    gx, gy = np.meshgrid(xs, ys)
    mask = points_in_polygon(gx, gy, poly)
    return xs, ys, mask
