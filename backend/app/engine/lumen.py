"""Jumlah lampu (metode lumen) dan saran penempatan grid (F5).

N = E·A / (Φ·LLF·CU), dibulatkan ke atas. Saran otomatis tidak berhenti di N itu:
dari N metode lumen, susun grid, hitung heatmap, lalu tambah/kurangi satu lampu sampai
lux rata-rata heatmap paling dekat di atas target (lihat catatan Fase 1 dan bagian Risiko di PRD).
"""
from __future__ import annotations

import math

import numpy as np

from .geometry import bbox, points_in_polygon, polygon_area, polygon_centroid
from .model import DesignError, LampSpec, Params
from .photometry import compute_heatmap


def lumen_method(target_lux: float, area_m2: float, lumen: float, llf: float, cu: float) -> dict:
    if target_lux <= 0 or area_m2 <= 0:
        raise DesignError("Target lux dan luas ruangan harus lebih besar dari 0.")
    if lumen is None or lumen <= 0:
        raise DesignError("Lampu ini tidak punya nilai lumen, jadi jumlah lampu tidak dapat dihitung.")
    n_exact = (target_lux * area_m2) / (lumen * llf * cu)
    # round(…, 9) menahan galat floating point (mis. 45,0000000001 jangan jadi 46)
    return {"n_exact": n_exact, "n": int(math.ceil(round(n_exact, 9)))}


def grid_layout(poly, n: int) -> list[tuple[float, float]]:
    """n titik tersebar merata di dalam poligon: grid kolom×baris pada kotak pembatas, titik tengah sel.

    Memilih (kolom, baris) dengan sel paling mendekati persegi dan kelebihan titik sesedikit mungkin;
    bila masih ada kelebihan, titik dibuang berjarak merata sepanjang urutan baris agar sebaran tetap rata.
    """
    if n <= 0:
        return []
    xmin, ymin, xmax, ymax = bbox(poly)
    w, h = xmax - xmin, ymax - ymin
    limit = 3 * n + 10
    best = None
    for cols in range(1, n + 1):
        for rows in range(1, n + 1):
            if cols * rows < n:
                continue
            if cols * rows > limit:
                break
            sx, sy = w / cols, h / rows
            xs = xmin + (np.arange(cols) + 0.5) * sx
            ys = ymin + (np.arange(rows) + 0.5) * sy
            gx, gy = np.meshgrid(xs, ys)
            inside = points_in_polygon(gx.ravel(), gy.ravel(), poly)
            count = int(inside.sum())
            if count < n:
                continue
            score = abs(math.log(sx / sy)) + 10.0 * (count - n) / n
            key = (score, cols * rows)
            if best is None or key < best[0]:
                best = (key, gx.ravel()[inside], gy.ravel()[inside])
    if best is None:
        raise DesignError("Tidak bisa menyusun grid lampu di dalam denah ini; periksa bentuk dan ukuran denah.")
    _, px, py = best
    surplus = len(px) - n
    if surplus > 0:
        drop = set(np.round(np.linspace(0, len(px) - 1, surplus + 2)[1:-1]).astype(int).tolist())
        keep = [i for i in range(len(px)) if i not in drop]
        px, py = px[keep], py[keep]
    return [(round(float(x), 4), round(float(y), 4)) for x, y in zip(px, py)]


def suggest(poly, ceiling_m: float, work_plane_m: float, lamp: LampSpec, target_lux: float,
            params: Params, area_m2: float | None = None) -> dict:
    """Saran otomatis F5: jumlah lampu dan posisi grid.

    Mulai dari N metode lumen; tambah atau kurangi satu lampu sampai lux rata-rata heatmap paling dekat di atas target.
    """
    params.validate()
    if ceiling_m <= work_plane_m:
        raise DesignError("Tinggi plafon harus lebih besar dari tinggi bidang kerja.")
    if lamp.lumen is None:
        raise DesignError(f"Lampu {lamp.id} tidak punya nilai lumen, jadi saran otomatis tidak dapat dihitung.")
    area = area_m2 if area_m2 is not None else polygon_area(poly)
    lm = lumen_method(target_lux, area, lamp.lumen, params.llf, params.cu)
    beam = lamp.beam_deg if lamp.beam_deg is not None else params.default_beam_deg
    h = ceiling_m - work_plane_m
    trace: dict[int, float] = {}

    def avg_for(n: int) -> float:
        if n not in trace:
            pts = grid_layout(poly, n)
            hm = compute_heatmap(poly, [(x, y, lamp.lumen, beam) for x, y in pts], h,
                                 params.llf, params.reflection_k, params.grid_m)
            trace[n] = hm["stats"]["avg"]
        return trace[n]

    n0 = lm["n"]
    n = n0
    if avg_for(n) >= target_lux:
        while n > 1 and avg_for(n - 1) >= target_lux:
            n -= 1
    else:
        cap = 4 * n0 + 10
        while avg_for(n) < target_lux:
            n += 1
            if n > cap:
                raise DesignError("Target lux tidak tercapai walau jumlah lampu diperbanyak; pilih lampu dengan lumen lebih besar.")
    positions = grid_layout(poly, n)
    return {
        "target_lux": target_lux,
        "n_lumen_exact": lm["n_exact"],
        "n_lumen": n0,
        "n_final": n,
        "avg_lux_final": trace[n],
        "positions": positions,
        "trace": [{"n": k, "avg_lux": v} for k, v in sorted(trace.items())],
        "assumed_beam": lamp.beam_deg is None,
    }


def suggest_multiple(poly, ceiling_m: float, work_plane_m: float, lamps: list[LampSpec],
                     target_lux: float, params: Params, *, area_m2: float | None = None,
                     max_lpd_w_m2: float | None = None, cri_min: float | None = None,
                     max_lux: float | None = None) -> dict:
    """Susun lampu pilihan pengguna dan cari jumlah paling hemat yang tetap masuk batas standar.

    Semua tipe yang dipilih dipakai minimal sekali. Setelah itu lampu ditambah atau dikurangi
    mengikuti hasil heatmap, bukan cuma perkiraan metode lumen.
    """
    params.validate()
    if ceiling_m <= work_plane_m:
        raise DesignError("Tinggi plafon harus lebih besar dari tinggi bidang kerja.")
    if not lamps:
        raise DesignError("Pilih minimal satu tipe lampu untuk saran otomatis.")
    if target_lux <= 0:
        raise DesignError("Target lux harus lebih besar dari 0.")
    if max_lux is not None and max_lux < target_lux:
        raise DesignError("Batas atas lux standar lebih kecil dari target lux minimum.")
    if max_lpd_w_m2 is not None and max_lpd_w_m2 <= 0:
        raise DesignError("Batas daya per luas standar harus lebih besar dari 0.")

    area = area_m2 if area_m2 is not None else polygon_area(poly)
    for lamp in lamps:
        if lamp.lumen is None or lamp.lumen <= 0:
            raise DesignError(f"Lampu {lamp.id} tidak punya data lumen yang bisa dipakai untuk saran.")
        if lamp.watt is None or lamp.watt <= 0:
            raise DesignError(f"Lampu {lamp.id} tidak punya data daya yang bisa dipakai untuk saran.")
        if cri_min is not None and (lamp.cri is None or lamp.cri < cri_min):
            raise DesignError(
                f"Lampu {lamp.id} tidak memenuhi CRI minimum {cri_min:g} "
                "atau nilai CRI-nya belum tersedia. Hapus lampu itu dari pilihan."
            )

    h = ceiling_m - work_plane_m
    max_watt = max_lpd_w_m2 * area if max_lpd_w_m2 is not None else None
    best = max(lamps, key=lambda lamp: (lamp.lumen / lamp.watt, lamp.lumen))
    n_lumen = lumen_method(target_lux, area, best.lumen, params.llf, params.cu)["n"]
    minimum_counts = [1] * len(lamps)
    min_watt = sum(lamp.watt for lamp in lamps)
    if max_watt is not None and min_watt > max_watt + 1e-9:
        raise DesignError(
            f"Satu lampu dari tiap tipe pilihan saja memakai {min_watt / area:.2f} W/m², "
            f"melewati batas {max_lpd_w_m2:g} W/m². Kurangi tipe yang dipilih."
        )

    max_lamps = (int(max_watt // min(lamp.watt for lamp in lamps))
                 if max_watt is not None else min(500, max(4 * n_lumen + 10, len(lamps))))
    max_lamps = max(max_lamps, len(lamps))
    cache: dict[tuple[int, ...], tuple[float, list[tuple[float, float]], list[int]]] = {}

    def evaluate(counts: list[int]) -> tuple[float, list[tuple[float, float]], list[int]]:
        key = tuple(counts)
        if key in cache:
            return cache[key]
        count = sum(counts)
        positions = grid_layout(poly, count)
        # Sebar semua tipe di seluruh denah, jangan mengumpulkan tipe yang sama di satu sisi.
        used = [0] * len(lamps)
        assigned: list[int] = []
        for i in range(count):
            kind = max(
                (j for j in range(len(lamps)) if used[j] < counts[j]),
                key=lambda j: ((i + 1) * counts[j] / count) - used[j],
            )
            assigned.append(kind)
            used[kind] += 1
        sources = []
        for (x, y), kind in zip(positions, assigned):
            lamp = lamps[kind]
            beam = lamp.beam_deg if lamp.beam_deg is not None else params.default_beam_deg
            sources.append((x, y, lamp.lumen, beam))
        heat = compute_heatmap(poly, sources, h, params.llf, params.reflection_k, params.grid_m)
        result = (heat["stats"]["avg"], positions, assigned)
        cache[key] = result
        return result

    # Mulai dari perkiraan lumen supaya tidak perlu menambah lampu satu demi satu sejak angka 1.
    counts = minimum_counts[:]
    while sum(counts) < max(n_lumen, len(lamps)):
        possible = [i for i, lamp in enumerate(lamps)
                    if sum(counts) < max_lamps and
                    (max_watt is None or sum(counts[j] * lamps[j].watt for j in range(len(lamps)) if j != i)
                     + (counts[i] + 1) * lamp.watt <= max_watt + 1e-9)]
        if not possible:
            break
        kind = max(possible, key=lambda i: (lamps[i].lumen / lamps[i].watt, lamps[i].lumen))
        counts[kind] += 1

    average, _, _ = evaluate(counts)
    while average < target_lux:
        if sum(counts) >= max_lamps:
            raise DesignError("Target lux tidak tercapai tanpa melewati batas daya per luas. Pilih lampu yang lebih efisien.")
        possible = [i for i, lamp in enumerate(lamps)
                    if max_watt is None or sum(counts[j] * lamps[j].watt for j in range(len(lamps)) if j != i)
                    + (counts[i] + 1) * lamp.watt <= max_watt + 1e-9]
        if not possible:
            raise DesignError("Target lux tidak tercapai tanpa melewati batas daya per luas. Pilih lampu yang lebih efisien.")
        kind = max(possible, key=lambda i: (lamps[i].lumen / lamps[i].watt, lamps[i].lumen))
        counts[kind] += 1
        average, _, _ = evaluate(counts)

    # Kurangi lampu selama target bawah tetap aman; bila standar punya rentang lux,
    # pilih susunan yang masuk ke dalam rentang itu, bukan yang terlalu terang.
    while True:
        options = []
        above_range = []
        for i in range(len(lamps)):
            if counts[i] <= 1:
                continue
            candidate = counts[:]
            candidate[i] -= 1
            candidate_avg, _, _ = evaluate(candidate)
            if candidate_avg < target_lux:
                continue
            power = sum(candidate[j] * lamps[j].watt for j in range(len(lamps)))
            entry = (power, sum(candidate), candidate_avg, candidate)
            if max_lux is None or candidate_avg <= max_lux:
                options.append(entry)
            else:
                above_range.append(entry)
        if options:
            _, _, average, counts = min(options, key=lambda x: (x[0], x[1], x[2]))
        elif max_lux is not None and average > max_lux and above_range:
            _, _, average, counts = min(above_range, key=lambda x: (x[2], x[0]))
        else:
            break

    if max_lux is not None and average > max_lux:
        raise DesignError(
            f"Lux terendah yang bisa dicapai dengan tipe lampu pilihan masih {average:.1f} lux, "
            f"melewati batas atas standar {max_lux:g} lux. Coba pilih lampu dengan lumen lebih kecil."
        )

    average, positions, assigned = evaluate(counts)
    suggestions = [
        {"catalog_id": lamps[kind].id, "x_m": x, "y_m": y, "dim_level": 1.0}
        for (x, y), kind in zip(positions, assigned)
    ]
    total_watt = sum(counts[i] * lamps[i].watt for i in range(len(lamps)))
    known_cri = [lamp.cri for lamp in lamps if lamp.cri is not None]
    trace = [{"n": sum(key), "avg_lux": value} for key, (value, _, _) in cache.items()]
    return {
        "target_lux": target_lux,
        "n_lumen": n_lumen,
        "n_final": sum(counts),
        "avg_lux_final": average,
        "total_watt": total_watt,
        "lpd_w_m2": total_watt / area,
        "cri_min_used": min(known_cri) if known_cri else None,
        "lamp_counts": [{"catalog_id": lamp.id, "count": counts[i]} for i, lamp in enumerate(lamps)],
        "lamps": suggestions,
        "trace": trace,
        "assumed_beam": any(lamp.beam_deg is None for lamp in lamps),
    }
