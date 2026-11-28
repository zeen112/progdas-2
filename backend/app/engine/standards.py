"""Cek kepatuhan terhadap SNI (F9): Lulus, Gagal, atau Tidak dapat dinilai.

Tidak pernah menebak angka dan tidak pernah berpindah standar secara diam-diam:
bila standar yang dipilih tidak punya nilai untuk ruangan itu, statusnya Tidak dapat dinilai.
"""
from __future__ import annotations

LULUS = "lulus"
GAGAL = "gagal"
TDN = "tidak_dapat_dinilai"
LABEL = {LULUS: "Lulus", GAGAL: "Gagal", TDN: "Tidak dapat dinilai"}


def _item(status, value=None, limit=None, unit="", reason="", note="", limit_max=None):
    return {"status": status, "label": LABEL[status], "value": value, "limit": limit,
            "limit_max": limit_max, "unit": unit, "reason": reason, "note": note}


def check_lux(room: dict, avg_lux: float | None, cannot_reason: str = "") -> dict:
    lux_min = room.get("lux_min")
    lux_max = room.get("lux_max")
    if lux_min is None:
        return _item(TDN, avg_lux, None, "lux", "Nilai lux minimum belum tersedia di standar ini untuk ruangan ini.")
    if avg_lux is None:
        return _item(TDN, None, lux_min, "lux", cannot_reason or "Lux rata-rata belum bisa dihitung.", limit_max=lux_max)
    note = ""
    if lux_max is not None:
        note = f"Rentang standar {lux_min:g}–{lux_max:g} lux."
    status = LULUS if avg_lux >= lux_min and (lux_max is None or avg_lux <= lux_max) else GAGAL
    if lux_max is not None and avg_lux > lux_max:
        note += " Lux rata-rata melewati batas atas."
    return _item(status, avg_lux, lux_min, "lux", note=note, limit_max=lux_max)


def check_lpd(room: dict, total_nominal_w: float | None, area_m2: float, n_lamps: int) -> dict:
    limit = room.get("lpd_max_w_m2")
    if limit is None:
        return _item(TDN, None, None, "W/m²", "Batas W/m² belum tersedia di standar ini untuk ruangan ini.")
    if n_lamps == 0 or total_nominal_w is None:
        return _item(TDN, None, limit, "W/m²", "Belum ada lampu.")
    lpd = total_nominal_w / area_m2  # daya nominal, tanpa dimming (PRD)
    return _item(LULUS if lpd <= limit + 1e-12 else GAGAL, lpd, limit, "W/m²",
                 note="Dihitung dari daya nominal, tanpa dimming.")


def check_cri(room: dict, lamps: list[dict]) -> dict:
    """lamps: [{'id':…, 'cri': float|None}] — setiap lampu harus ≥ CRI minimum."""
    limit = room.get("cri_min")
    if limit is None:
        return _item(TDN, None, None, "", "Standar ini tidak mencantumkan CRI minimum untuk ruangan ini.")
    if not lamps:
        return _item(TDN, None, limit, "", "Belum ada lampu.")
    known = [l for l in lamps if l["cri"] is not None]
    low = [l for l in known if l["cri"] < limit]
    value = min((l["cri"] for l in known), default=None)
    if low:
        ids = ", ".join(sorted({l["id"] for l in low}))
        return _item(GAGAL, value, limit, "", f"Lampu di bawah CRI minimum: {ids}.")
    if len(known) < len(lamps):
        ids = ", ".join(sorted({l["id"] for l in lamps if l["cri"] is None}))
        return _item(TDN, value, limit, "", f"CRI lampu kosong di katalog: {ids}.")
    return _item(LULUS, value, limit, "")


def overall(items: dict[str, dict]) -> dict:
    """Jangan sebut desain lulus penuh bila masih ada butir standar yang belum punya nilai."""
    statuses = [i["status"] for i in items.values()]
    if GAGAL in statuses:
        s = GAGAL
    elif statuses and all(st == LULUS for st in statuses):
        s = LULUS
    else:
        s = TDN
    return {"status": s, "label": LABEL[s]}
