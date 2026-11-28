"""Baca berkas data (lamps.csv, standards.json, tariffs.json) dan validasi baris katalog.

Nilai kosong di sumber tetap None; tidak ada nilai yang ditebak di sini.
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from .engine.model import LampSpec

BACKEND_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BACKEND_DIR / "data"
DESIGNS_DIR = BACKEND_DIR / "designs"

LAMP_COLUMNS = ["id", "brand", "name", "type", "watt", "lumen", "cct_k", "cri", "beam_deg",
                "dimmable", "power_factor", "life_hours", "price_idr", "source_url"]
OPTIONAL_COLUMNS = ["notes"]  # kolom tambahan di luar daftar PRD (catatan sumber/keterbatasan)


class RowError(ValueError):
    """Baris CSV tidak valid; pesan berbahasa Indonesia."""


def _blank(v) -> bool:
    return v is None or str(v).strip() == ""


def _num(row: dict, col: str, lo=None, hi=None, lo_excl=False, hi_excl=False, label=None) -> float | None:
    v = row.get(col)
    if _blank(v):
        return None
    label = label or col
    try:
        x = float(str(v).strip().replace(",", "."))
    except ValueError:
        raise RowError(f"kolom {label} bukan angka: '{v}'") from None
    if lo is not None and (x < lo or (lo_excl and x == lo)):
        raise RowError(f"kolom {label} harus {'lebih besar dari' if lo_excl else 'paling kecil'} {lo:g}: '{v}'")
    if hi is not None and (x > hi or (hi_excl and x == hi)):
        raise RowError(f"kolom {label} harus {'kurang dari' if hi_excl else 'paling besar'} {hi:g}: '{v}'")
    return x


def _range(row: dict, col: str) -> tuple[float | None, float | None]:
    """'2700-6500' atau '6500' → (min, max); kosong → (None, None)."""
    v = row.get(col)
    if _blank(v):
        return None, None
    parts = str(v).strip().replace("–", "-").split("-")
    try:
        nums = [float(p.strip().replace(",", ".")) for p in parts]
    except ValueError:
        raise RowError(f"kolom {col} bukan angka atau rentang (contoh 2700-6500): '{v}'") from None
    if len(nums) == 1:
        return nums[0], nums[0]
    if len(nums) == 2 and nums[0] <= nums[1] and nums[0] > 0:
        return nums[0], nums[1]
    raise RowError(f"kolom {col} bukan angka atau rentang yang valid: '{v}'")


def _bool(row: dict, col: str) -> bool | None:
    v = row.get(col)
    if _blank(v):
        return None
    s = str(v).strip().lower()
    if s in ("true", "ya", "1", "yes"):
        return True
    if s in ("false", "tidak", "0", "no"):
        return False
    raise RowError(f"kolom {col} harus true/false (atau ya/tidak), atau dikosongkan: '{v}'")


def parse_lamp_row(row: dict) -> dict:
    """Validasi satu baris katalog; mengembalikan dict siap pakai. Sel kosong tetap None."""
    lamp_id = (row.get("id") or "").strip()
    name = (row.get("name") or "").strip()
    if not lamp_id:
        raise RowError("kolom id wajib diisi")
    if not name:
        raise RowError("kolom name wajib diisi")
    cct_min, cct_max = _range(row, "cct_k")
    life_min, life_max = _range(row, "life_hours")
    return {
        "id": lamp_id,
        "brand": (row.get("brand") or "").strip() or None,
        "name": name,
        "type": (row.get("type") or "").strip() or None,
        "watt": _num(row, "watt", lo=0, lo_excl=True),
        "lumen": _num(row, "lumen", lo=0, lo_excl=True),
        "cct_k": (row.get("cct_k") or "").strip() or None,
        "cct_min_k": cct_min, "cct_max_k": cct_max,
        "cri": _num(row, "cri", lo=0, hi=100),
        "beam_deg": _num(row, "beam_deg", lo=0, hi=180, lo_excl=True, hi_excl=True),
        "dimmable": _bool(row, "dimmable"),
        "power_factor": _num(row, "power_factor", lo=0, hi=1, lo_excl=True),
        "life_hours": (row.get("life_hours") or "").strip() or None,
        "life_min_h": life_min, "life_max_h": life_max,
        "price_idr": _num(row, "price_idr", lo=0),
        "source_url": (row.get("source_url") or "").strip() or None,
        "notes": (row.get("notes") or "").strip() or None,
    }


def read_lamp_rows(text: str) -> tuple[list[dict], list[dict]]:
    """Parse teks CSV → (baris valid, galat per baris). Baris 1 = header, jadi data mulai di baris 2.

    Pemisah kolom ',' atau ';' (Excel berbahasa Indonesia sering menyimpan dengan ';') dikenali dari baris header.
    Angka memakai titik atau koma desimal, tanpa pemisah ribuan (1300, bukan 1.300).
    """
    text = text.lstrip("\ufeff")
    first = text.splitlines()[0] if text.strip() else ""
    delim = ";" if first.count(";") > first.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    header = [h.strip() for h in (reader.fieldnames or [])]
    missing = [c for c in ("id", "name") if c not in header]
    if missing:
        return [], [{"line": 1, "id": None, "message": f"header CSV tidak punya kolom wajib: {', '.join(missing)}"}]
    ok, errors, seen = [], [], set()
    for line_no, raw in enumerate(reader, start=2):
        raw = {(k or "").strip(): v for k, v in raw.items()}
        try:
            parsed = parse_lamp_row(raw)
            if parsed["id"] in seen:
                raise RowError(f"id '{parsed['id']}' dobel di berkas yang sama")
            seen.add(parsed["id"])
            ok.append(parsed)
        except RowError as exc:
            errors.append({"line": line_no, "id": (raw.get("id") or "").strip() or None, "message": str(exc)})
    return ok, errors


def load_lamps(path: Path | None = None) -> list[dict]:
    text = (path or DATA_DIR / "lamps.csv").read_text(encoding="utf-8")
    rows, errors = read_lamp_rows(text)
    if errors:
        raise RowError("; ".join(f"baris {e['line']}: {e['message']}" for e in errors))
    return rows


def lamp_spec(row: dict) -> LampSpec:
    return LampSpec(id=row["id"], name=row["name"], watt=row["watt"], lumen=row["lumen"], cri=row["cri"],
                    beam_deg=row["beam_deg"], dimmable=row["dimmable"], power_factor=row["power_factor"],
                    cct_min_k=row["cct_min_k"], cct_max_k=row["cct_max_k"])


def load_catalog(path: Path | None = None) -> dict[str, LampSpec]:
    return {r["id"]: lamp_spec(r) for r in load_lamps(path)}


def load_standards(path: Path | None = None) -> dict:
    """{standard_id: {'id','name','source_urls','source_note','rooms': {room_id: room}}}"""
    d = json.loads((path or DATA_DIR / "standards.json").read_text(encoding="utf-8"))
    if isinstance(d, dict) and isinstance(d.get("standards"), list):
        standards = d["standards"]
    elif isinstance(d, dict) and {"id", "name", "rooms"}.issubset(d):
        # Berkas satu standar boleh langsung berisi objek standar, tanpa pembungkus "standards".
        standards = [d]
    else:
        raise ValueError("Format standards.json harus berupa daftar standar atau satu objek standar.")
    out = {}
    for s in standards:
        out[s["id"]] = {**s, "rooms": {r["id"]: r for r in s["rooms"]}}
    return out


def load_tariffs(path: Path | None = None) -> dict:
    """{'period','effective_from','effective_to','source_url','source_note','tariffs': {id: {...}}}"""
    d = json.loads((path or DATA_DIR / "tariffs.json").read_text(encoding="utf-8"))
    return {**d, "tariffs": {t["id"]: t for t in d["tariffs"]}}


# ---- penulisan katalog (impor CSV) -----------------------------------------------------------------
_NUM_COLS = ("watt", "lumen", "cri", "beam_deg", "power_factor", "price_idr")


def _fmt(v) -> str:
    return "" if v is None else f"{v:g}"


def lamp_row_to_csv(row: dict, columns: list[str]) -> list[str]:
    out = []
    for c in columns:
        v = row.get(c)
        if c in _NUM_COLS:
            out.append(_fmt(v))
        elif c == "dimmable":
            out.append("" if v is None else ("true" if v else "false"))
        else:
            out.append("" if v is None else str(v))
    return out


def append_lamp_rows(path: Path, rows: list[dict]) -> None:
    """Tambahkan baris katalog yang sudah valid ke lamps.csv (menulis ulang lewat berkas sementara)."""
    import os
    text = path.read_text(encoding="utf-8")
    header = next(csv.reader(io.StringIO(text)))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    for r in rows:
        w.writerow(lamp_row_to_csv(r, header))
    if text and not text.endswith("\n"):
        text += "\n"
    tmp = path.with_suffix(".csv.tmp")
    tmp.write_text(text + buf.getvalue(), encoding="utf-8")
    os.replace(tmp, path)


# ---- penyimpanan desain (designs/{id}.json) ---------------------------------------------------------
import re as _re
from datetime import datetime, timezone

DESIGN_ID_RE = _re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


class DesignNotFound(LookupError):
    pass


def check_design_id(design_id: str) -> str:
    """id desain menjadi nama berkas, jadi dibatasi huruf kecil, angka, '-' dan '_' (mencegah path traversal)."""
    if not isinstance(design_id, str) or not DESIGN_ID_RE.match(design_id):
        raise RowError("ID desain hanya boleh berisi huruf kecil, angka, '-' dan '_' (maksimal 64 karakter, diawali huruf atau angka).")
    return design_id


def save_design(designs_dir: Path, design_id: str, design: dict) -> Path:
    import os
    check_design_id(design_id)
    designs_dir.mkdir(parents=True, exist_ok=True)
    path = designs_dir / f"{design_id}.json"
    tmp = designs_dir / f".{design_id}.json.tmp"
    tmp.write_text(json.dumps(design, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return path


def load_design(designs_dir: Path, design_id: str) -> dict:
    check_design_id(design_id)
    path = designs_dir / f"{design_id}.json"
    if not path.is_file():
        raise DesignNotFound(f"Desain '{design_id}' tidak ditemukan.")
    return json.loads(path.read_text(encoding="utf-8"))


def list_designs(designs_dir: Path) -> list[dict]:
    out = []
    if not designs_dir.is_dir():
        return out
    for path in sorted(designs_dir.glob("*.json")):
        did = path.stem
        if not DESIGN_ID_RE.match(did):
            continue
        item = {"id": did, "updated_at": datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat(timespec="seconds")}
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            item.update({"name": d.get("name"), "type_id": (d.get("room") or {}).get("type_id"),
                         "standard_id": d.get("standard_id"), "lamp_count": len(d.get("lamps") or [])})
        except (OSError, ValueError):
            item.update({"name": None, "error": "Berkas desain rusak dan tidak bisa dibaca."})
        out.append(item)
    return sorted(out, key=lambda x: x["updated_at"], reverse=True)
