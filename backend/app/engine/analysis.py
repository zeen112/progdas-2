"""Menggabungkan semua mesin hitung menjadi satu analisis desain (dipakai /api/analyze, PDF, dan tes)."""
from __future__ import annotations

import math

import numpy as np

from . import cost as cost_mod
from . import standards as std_mod
from .circuit import CABLE_R_OHM_PER_KM, DEFAULT_X_OHM_PER_KM, analyze_circuit, reactive_from_pf
from .geometry import point_in_polygon, polygon_area, validate_polygon
from .model import DesignError, LampSpec, Notes, Params, PlacedLamp
from .photometry import compute_heatmap

DISCLAIMER = "Estimasi desain, bukan sertifikasi"
_PARAM_KEYS = {"llf", "cu", "reflection_k", "grid_m", "dim_min_power_f", "default_beam_deg",
               "default_power_factor", "max_drop_percent"}


def parse_params(raw: dict | None) -> Params:
    raw = raw or {}
    unknown = set(raw) - _PARAM_KEYS
    if unknown:
        raise DesignError(f"Parameter tidak dikenal: {', '.join(sorted(unknown))}.")
    try:
        p = Params(**{k: float(v) for k, v in raw.items()})
    except (TypeError, ValueError):
        raise DesignError("Semua parameter perhitungan harus berupa angka.") from None
    p.validate()
    return p


def parse_room(room: dict) -> tuple[list[tuple[float, float]], float, float]:
    if not isinstance(room, dict) or "polygon_m" not in room:
        raise DesignError("Data ruangan tidak lengkap: polygon_m wajib diisi.")
    poly = validate_polygon(room["polygon_m"])
    try:
        ceiling = float(room.get("ceiling_height_m"))
        plane = float(room.get("work_plane_height_m", 0.75))  # bawaan 0,75 m (F1)
    except (TypeError, ValueError):
        raise DesignError("Tinggi plafon dan tinggi bidang kerja harus berupa angka (meter).") from None
    if plane < 0:
        raise DesignError("Tinggi bidang kerja tidak boleh negatif.")
    if ceiling <= plane:
        raise DesignError("Tinggi plafon harus lebih besar dari tinggi bidang kerja.")
    return poly, ceiling, plane


def parse_lamps(raw_lamps: list, catalog: dict[str, LampSpec], poly) -> list[PlacedLamp]:
    placed = []
    for i, item in enumerate(raw_lamps or [], start=1):
        cid = item.get("catalog_id")
        if cid not in catalog:
            raise DesignError(f"Lampu {i}: '{cid}' tidak ada di katalog.")
        try:
            x, y = float(item["x_m"]), float(item["y_m"])
        except (KeyError, TypeError, ValueError):
            raise DesignError(f"Lampu {i}: posisi x_m dan y_m harus berupa angka (meter).") from None
        if not point_in_polygon(x, y, poly):
            raise DesignError(f"Lampu {i} ({cid}) di posisi ({x:g}; {y:g}) m berada di luar denah dan ditolak.")
        try:
            level = float(item.get("dim_level", 1.0))
        except (TypeError, ValueError):
            raise DesignError(f"Lampu {i}: dim_level harus berupa angka.") from None
        cost_mod.validate_level(level)
        placed.append(PlacedLamp(catalog[cid], x, y, level))
    return placed


def analyze_design(design: dict, catalog: dict[str, LampSpec], standards: dict, tariffs: dict,
                   *, include_grid: bool = True) -> dict:
    notes = Notes()
    params = parse_params(design.get("params"))
    poly, ceiling, plane = parse_room(design.get("room"))
    area = polygon_area(poly)
    h = ceiling - plane
    lamps = parse_lamps(design.get("lamps"), catalog, poly)
    wiring_type = design.get("wiring_type", "parallel")
    if wiring_type not in ("parallel", "series"):
        raise DesignError("Jenis rangkaian harus seri atau paralel.")

    # ---- asumsi yang selalu tampil ---------------------------------------------------------------
    notes.add_assumption("llf", "Faktor kehilangan cahaya (LLF)", f"{params.llf:g}", "Asumsi bawaan; ubah sesuai kondisi perawatan.")
    notes.add_assumption("cu", "Koefisien pemanfaatan (CU)", f"{params.cu:g}", "Asumsi; hanya dipakai pada metode lumen dan saran otomatis. Ganti sesuai tabel produsen.")
    notes.add_assumption("k", "Faktor pantulan sederhana (k)", f"{params.reflection_k:g}", "Asumsi; 0 berarti cahaya langsung saja.")
    notes.add_assumption("f", "Daya minimum driver saat diredupkan (f)", f"{params.dim_min_power_f:g}", "Asumsi; P = P nominal × (f + (1 − f) × level).")
    notes.add_assumption("grid", "Jarak titik heatmap", f"{params.grid_m:g} m", "Titik tengah sel di dalam denah, pada bidang kerja.")

    # ---- baris lampu -----------------------------------------------------------------------------
    lamp_rows = []
    missing_lumen = []
    for i, l in enumerate(lamps):
        s = l.spec
        eff = cost_mod.effective_level(s, l.dim_level)
        p_act = cost_mod.lamp_power(s.watt, eff, params.dim_min_power_f) if s.watt is not None else None
        lm_act = cost_mod.lamp_lumen(s.lumen, eff) if s.lumen is not None else None
        assumed_beam = s.beam_deg is None
        if assumed_beam:
            notes.add_assumption("beam", "Sudut sebar bawaan", f"{params.default_beam_deg:g}°",
                                 "Dipakai untuk lampu yang sudut sebarnya kosong di katalog; hasilnya berstatus asumsi.")
        if s.lumen is None:
            missing_lumen.append(s.id)
        if l.dim_level < 1.0 and eff == 1.0:
            notes.warn(f"Lampu {i + 1} ({s.id}) tidak bisa diredupkan atau datanya kosong, jadi tetap di level 100%.")
        lamp_rows.append({
            "index": i, "catalog_id": s.id, "name": s.name, "x_m": l.x, "y_m": l.y,
            "dim_level_requested": l.dim_level, "dim_level": eff, "dimmable": s.dimmable,
            "watt_nominal": s.watt, "watt": p_act, "lumen_nominal": s.lumen, "lumen": lm_act,
            "beam_deg": s.beam_deg if s.beam_deg is not None else params.default_beam_deg,
            "assumed_beam": assumed_beam, "cri": s.cri,
        })

    # ---- heatmap & lux ---------------------------------------------------------------------------
    heatmap = None
    lux = None
    lux_reason = ""
    if not lamps:
        lux_reason = "Belum ada lampu."
    elif missing_lumen:
        lux_reason = f"Lumen lampu kosong di katalog ({', '.join(sorted(set(missing_lumen)))}); lux tidak dihitung dan tidak ditebak."
        notes.warn(lux_reason)
    else:
        sources = [(r["x_m"], r["y_m"], r["lumen"], r["beam_deg"]) for r in lamp_rows]
        hm = compute_heatmap(poly, sources, h, params.llf, params.reflection_k, params.grid_m)
        lux = hm["stats"]
        if include_grid:
            heatmap = {
                "xs": [round(float(v), 6) for v in hm["xs"]],
                "ys": [round(float(v), 6) for v in hm["ys"]],
                "values": [[None if math.isnan(v) else round(float(v), 3) for v in row] for row in hm["lux"]],
                "cell_m": params.grid_m,
                "min": lux["min"], "max": lux["max"],
            }

    # ---- kepatuhan -------------------------------------------------------------------------------
    std_id = design.get("standard_id")
    type_id = (design.get("room") or {}).get("type_id")
    std = None
    room_std = None
    compliance = None
    if std_id or type_id:
        if std_id not in standards:
            raise DesignError(f"Standar '{std_id}' tidak dikenal.")
        std = standards[std_id]
        if type_id not in std["rooms"]:
            raise DesignError(f"Jenis ruangan '{type_id}' tidak ada di standar {std['name']}.")
        room_std = std["rooms"][type_id]
    if room_std is not None:
        total_nominal = None if any(r["watt_nominal"] is None for r in lamp_rows) else sum(r["watt_nominal"] for r in lamp_rows)
        items = {
            "lux": std_mod.check_lux(room_std, lux["avg"] if lux else None, lux_reason),
            "lpd": std_mod.check_lpd(room_std, total_nominal, area, len(lamp_rows)),
            "cri": std_mod.check_cri(room_std, [{"id": r["catalog_id"], "cri": r["cri"]} for r in lamp_rows]),
        }
        compliance = {
            "standard_id": std_id, "standard_name": std["name"], "room_id": type_id, "room_name": room_std["name"],
            "source_urls": std.get("source_urls", []), "source_note": std.get("source_note", ""),
            "items": items, "overall": std_mod.overall(items),
            "u0_info": lux["u0"] if lux else None,  # U0 hanya informasi, tidak dinilai
            "has_missing_values": any(v is None for k, v in room_std.items() if k in ("lux_min", "lpd_max_w_m2", "cri_min")),
        }
    else:
        notes.warn("Standar dan jenis ruangan belum dipilih; kepatuhan belum bisa dinilai.")

    # ---- energi & biaya --------------------------------------------------------------------------
    energy = None
    cost_in = design.get("cost") or {}
    rate = cost_in.get("rp_per_kwh")
    tariff_label = None
    if cost_in.get("tariff_id") and cost_in["tariff_id"] in tariffs["tariffs"]:
        tariff_label = tariffs["tariffs"][cost_in["tariff_id"]]["label"]
        if rate is None:
            rate = tariffs["tariffs"][cost_in["tariff_id"]]["rp_per_kwh"]
    energy_reason = ""
    if rate is None:
        energy_reason = "Golongan tarif atau tarif manual belum diisi."
    elif not lamps:
        energy_reason = "Belum ada lampu."
    elif any(r["watt"] is None for r in lamp_rows):
        energy_reason = "Ada lampu yang dayanya kosong di katalog."
    else:
        try:
            rate = float(rate)
            hours = float(cost_in.get("hours_per_day", 0))
            days = float(cost_in.get("days_per_month", 30))
        except (TypeError, ValueError):
            raise DesignError("Tarif, jam per hari, dan hari per bulan harus berupa angka.") from None
        energy = cost_mod.energy_cost([r["watt"] for r in lamp_rows], hours, days, rate)
        energy["tariff_id"] = cost_in.get("tariff_id")
        energy["tariff_label"] = tariff_label
        energy["tariff_period"] = tariffs.get("period") if tariff_label else None
        energy["tariff_effective_from"] = tariffs.get("effective_from") if tariff_label else None
        energy["tariff_effective_to"] = tariffs.get("effective_to") if tariff_label else None

    # ---- sirkuit (pandapower) --------------------------------------------------------------------
    circuits_out = []
    used: dict[int, str] = {}
    for c_i, c in enumerate(design.get("circuits") or [], start=1):
        cid = str(c.get("id") or f"S{c_i}")
        idxs = c.get("lamp_indices") or []
        if not idxs:
            raise DesignError(f"Sirkuit {cid}: pilih minimal satu lampu.")
        for ix in idxs:
            if not isinstance(ix, int) or ix < 0 or ix >= len(lamp_rows):
                raise DesignError(f"Sirkuit {cid}: nomor lampu {ix} tidak ada.")
            if ix in used:
                raise DesignError(f"Lampu {ix + 1} dipakai di dua sirkuit ({used[ix]} dan {cid}).")
            used[ix] = cid
        rows = [lamp_rows[ix] for ix in idxs]
        if any(r["watt"] is None for r in rows):
            raise DesignError(f"Sirkuit {cid}: ada lampu yang dayanya kosong di katalog.")
        p = sum(r["watt"] for r in rows)
        q = 0.0
        for r in rows:
            pf = catalog[r["catalog_id"]].power_factor
            if pf is None:
                pf = params.default_power_factor
                notes.add_assumption("pf", "Faktor daya bawaan", f"{params.default_power_factor:g}",
                                     "Dipakai untuk lampu yang faktor dayanya kosong di katalog.")
            q += reactive_from_pf(r["watt"], pf)
        try:
            length = float(c.get("length_m"))
            section = float(c.get("cross_section_mm2"))
        except (TypeError, ValueError):
            raise DesignError(f"Sirkuit {cid}: panjang kabel dan penampang harus berupa angka.") from None
        res = analyze_circuit(p, q, length, section, r_ohm_per_km=c.get("r_ohm_per_km"),
                              x_ohm_per_km=c.get("x_ohm_per_km"), max_drop_percent=params.max_drop_percent)
        res.update({"id": cid, "name": c.get("name"), "lamp_indices": idxs})
        circuits_out.append(res)
    if wiring_type == "series":
        notes.warn(
            "Rangkaian seri dipilih sebagai skema konsep. Lampu LED umumnya perlu sambungan paralel; "
            "hasil arus dan drop tegangan di sini tetap memakai model beban paralel."
        )
    if circuits_out:
        notes.add_assumption("drop_limit", "Batas drop tegangan", f"{params.max_drop_percent:g}%",
                             "Belum dicocokkan dengan PUIL 2011; verifikasi sebelum dipakai di luar demo.")
        notes.add_assumption("cable", "Data kabel tembaga",
                             "R: " + "; ".join(f"{k:g} mm² = {v:g} Ω/km" for k, v in CABLE_R_OHM_PER_KM.items())
                             + f"; X = {DEFAULT_X_OHM_PER_KM:g} Ω/km",
                             "R dari IEC 60228 (20 °C) dari ingatan penulis PRD dan belum diverifikasi; X adalah asumsi. R dan X dikali 6 untuk model satu fase di pandapower.")
        for r in circuits_out:
            if r["exceeds_limit"]:
                notes.warn(f"Sirkuit {r['id']}: drop tegangan {r['drop_percent']:.2f}% melebihi batas {r['max_drop_percent']:g}%.")

    return {
        "name": design.get("name"),
        "disclaimer": DISCLAIMER,
        "room": {"area_m2": area, "ceiling_height_m": ceiling, "work_plane_height_m": plane, "h_m": h,
                 "polygon_m": [list(p) for p in poly], "type_id": type_id},
        "params": {"llf": params.llf, "cu": params.cu, "reflection_k": params.reflection_k, "grid_m": params.grid_m,
                   "dim_min_power_f": params.dim_min_power_f, "default_beam_deg": params.default_beam_deg,
                   "default_power_factor": params.default_power_factor, "max_drop_percent": params.max_drop_percent},
        "lamps": lamp_rows,
        "wiring_type": wiring_type,
        "wiring_description": (
            "Lampu terhubung paralel: tiap lampu mendapat tegangan sumber yang sama dan dapat bekerja sendiri."
            if wiring_type == "parallel" else
            "Lampu terhubung seri: arus melewati lampu satu per satu; jika satu lampu putus, rangkaian dapat padam semua."
        ),
        "heatmap": heatmap,
        "lux": lux,
        "lux_reason": lux_reason,
        "compliance": compliance,
        "energy": energy,
        "energy_reason": energy_reason,
        "circuits": circuits_out,
        "assumptions": [{"key": a.key, "label": a.label, "value": a.value, "note": a.note} for a in notes.assumptions],
        "warnings": notes.warnings,
    }
