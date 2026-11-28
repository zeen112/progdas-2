"""FastAPI: semua rute /api/* (Fase 2).

Hanya untuk localhost tanpa login. Backend dijalankan di 127.0.0.1 (lihat run.py), dan Host selain
127.0.0.1/localhost ditolak supaya halaman web lain tidak bisa memakai DNS rebinding untuk menembak API ini.
Semua pesan galat berbahasa Indonesia karena tampil apa adanya di antarmuka.
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

from fastapi import Body, FastAPI, File, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import pdf, store
from .engine import analysis, lumen
from .engine.circuit import (CABLE_R_OHM_PER_KM, DEFAULT_X_OHM_PER_KM, analyze_circuit,
                             reactive_from_pf)
from .engine.model import DesignError

ROOT = Path(__file__).resolve().parents[2]
MAX_UPLOAD_BYTES = 1_000_000  # CSV katalog; batas kecil cukup dan mencegah unggahan tak masuk akal
_LAMP_FIELDS_TO_FLAG = ("watt", "lumen", "cri", "beam_deg", "dimmable")


def _flag_missing(row: dict) -> dict:
    """Tandai sel yang kosong di sumber supaya antarmuka menampilkannya sebagai 'tidak tersedia'."""
    return {**row, "missing_fields": [k for k in _LAMP_FIELDS_TO_FLAG if row.get(k) is None]}


_WARM = {"started": False}


def _warm_up() -> None:
    """Muat pandapower dan jalankan satu sirkuit kecil di latar belakang, supaya perhitungan sirkuit pertama
    pengguna tidak menunggu impor paket (beberapa detik). Galatnya tidak ditelan: dicetak, dan permintaan
    sirkuit berikutnya tetap melaporkan galat aslinya."""
    try:
        analyze_circuit(100.0, 48.4, 10.0, 2.5)
    except Exception as exc:  # noqa: BLE001
        print(f"[peringatan] pemanasan pandapower gagal: {exc!r}", file=sys.stderr)


def create_app(data_dir: Path | None = None, designs_dir: Path | None = None) -> FastAPI:
    data_dir = Path(data_dir) if data_dir else store.DATA_DIR
    designs_dir = Path(designs_dir) if designs_dir else ROOT / "backend" / "designs"
    lamps_path = data_dir / "lamps.csv"
    lamps_lock = threading.Lock()  # impor CSV menulis ulang lamps.csv; satu penulis dalam satu waktu

    if not _WARM["started"]:
        _WARM["started"] = True
        threading.Thread(target=_warm_up, daemon=True).start()

    app = FastAPI(title="Planner Pencahayaan SNI", docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
                       allow_methods=["GET", "POST", "PUT"], allow_headers=["Content-Type"])

    # ---- penanganan galat: selalu {"detail": "<pesan Indonesia>"} ------------------------------------
    @app.exception_handler(DesignError)
    async def _design_error(_: Request, exc: DesignError):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(store.RowError)
    async def _row_error(_: Request, exc: store.RowError):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(store.DesignNotFound)
    async def _not_found(_: Request, exc: store.DesignNotFound):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(RuntimeError)
    async def _runtime_error(_: Request, exc: RuntimeError):
        # pandapower wajib dan tidak diganti rumus tangan: galat aslinya diteruskan apa adanya.
        return JSONResponse({"detail": f"Perhitungan gagal: {exc}"}, status_code=500)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", []) if p != "body")
        return JSONResponse({"detail": f"Masukan tidak valid{' pada ' + where if where else ''}: {first.get('msg', 'format salah')}."},
                            status_code=422)

    # ---- data rujukan ---------------------------------------------------------------------------------
    def _catalog():
        return store.load_catalog(lamps_path)

    def _standards():
        return store.load_standards(data_dir / "standards.json")

    def _tariffs():
        return store.load_tariffs(data_dir / "tariffs.json")

    @app.get("/api/lamps")
    def get_lamps(q: str | None = None, dimmable: bool | None = None,
                  watt_min: float | None = Query(None, ge=0), watt_max: float | None = Query(None, ge=0),
                  cct_min: float | None = Query(None, gt=0), cct_max: float | None = Query(None, gt=0)):
        """Katalog + filter. Lampu dengan data kosong tidak pernah lolos filter yang menyangkut data itu
        (tidak ditebak), tetapi tetap tampil bila filter tidak dipakai."""
        rows = store.load_lamps(lamps_path)
        if q:
            needle = q.strip().lower()
            rows = [r for r in rows if needle in " ".join(str(r.get(k) or "") for k in ("id", "brand", "name", "type")).lower()]
        if dimmable is not None:
            rows = [r for r in rows if r["dimmable"] is dimmable]
        if watt_min is not None:
            rows = [r for r in rows if r["watt"] is not None and r["watt"] >= watt_min]
        if watt_max is not None:
            rows = [r for r in rows if r["watt"] is not None and r["watt"] <= watt_max]
        if cct_min is not None or cct_max is not None:
            lo, hi = cct_min or 0.0, cct_max or float("inf")
            # rentang suhu warna lampu beririsan dengan rentang filter
            rows = [r for r in rows if r["cct_min_k"] is not None and r["cct_max_k"] >= lo and r["cct_min_k"] <= hi]
        return {"count": len(rows), "lamps": [_flag_missing(r) for r in rows]}

    @app.post("/api/lamps/import")
    async def import_lamps(file: UploadFile = File(...)):
        raw = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(raw) > MAX_UPLOAD_BYTES:
            raise store.RowError("Berkas CSV terlalu besar (maksimal 1 MB).")
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise store.RowError("Berkas CSV harus berenkode UTF-8.") from None
        if not text.strip():
            raise store.RowError("Berkas CSV kosong.")
        ok, errors = store.read_lamp_rows(text)
        with lamps_lock:
            existing = {r["id"] for r in store.load_lamps(lamps_path)}
            fresh = []
            for r in ok:
                if r["id"] in existing:
                    errors.append({"line": None, "id": r["id"], "message": f"id '{r['id']}' sudah ada di katalog dan tidak ditimpa"})
                else:
                    fresh.append(r)
            if fresh:
                store.append_lamp_rows(lamps_path, fresh)
        return {"added": [r["id"] for r in fresh], "rejected": errors,
                "message": f"{len(fresh)} lampu ditambahkan, {len(errors)} baris ditolak."}

    @app.get("/api/standards")
    def get_standards():
        d = _standards()
        return {"standards": [{"id": s["id"], "name": s["name"], "source_urls": s.get("source_urls", []),
                               "source_note": s.get("source_note", ""),
                               "rooms": list(s["rooms"].values())} for s in d.values()]}

    @app.get("/api/tariffs")
    def get_tariffs():
        d = _tariffs()
        return {"period": d.get("period"), "effective_from": d.get("effective_from"), "effective_to": d.get("effective_to"),
                "source_url": d.get("source_url"), "source_note": d.get("source_note"),
                "tariffs": list(d["tariffs"].values())}

    # ---- perhitungan ----------------------------------------------------------------------------------
    @app.post("/api/suggest")
    def suggest(body: dict = Body(...)):
        """Cari susunan dari tipe lampu pilihan, lalu cek hasilnya terhadap batas standar yang tersedia."""
        params = analysis.parse_params(body.get("params"))
        poly, ceiling, plane = analysis.parse_room(body.get("room"))
        catalog = _catalog()
        ids = body.get("catalog_ids")
        if ids is None:
            ids = [body.get("catalog_id")]
        if not isinstance(ids, list) or not ids or any(not isinstance(cid, str) or not cid for cid in ids):
            raise DesignError("Pilih minimal satu tipe lampu untuk saran otomatis.")
        if len(set(ids)) != len(ids):
            raise DesignError("Tipe lampu yang sama tidak perlu dipilih dua kali.")
        for cid in ids:
            if cid not in catalog:
                raise DesignError(f"Lampu '{cid}' tidak ada di katalog.")
        selected_lamps = [catalog[cid] for cid in ids]
        target = body.get("target_lux")
        source = "manual"
        room_std = None
        if target is None:
            std_id = body.get("standard_id")
            type_id = (body.get("room") or {}).get("type_id")
            standards = _standards()
            if std_id not in standards or type_id not in standards[std_id]["rooms"]:
                raise DesignError("Pilih standar dan jenis ruangan dulu, atau isi target lux sendiri.")
            room_std = standards[std_id]["rooms"][type_id]
            target = room_std["lux_min"]
            if target is None:
                raise DesignError(f"Nilai lux untuk {room_std['name']} belum tersedia di {standards[std_id]['name']}. "
                                  "Pindah ke standar lain atau isi target lux sendiri.")
            source = standards[std_id]["name"]
        elif body.get("standard_id") and (body.get("room") or {}).get("type_id"):
            standards = _standards()
            std_id = body["standard_id"]
            type_id = body["room"]["type_id"]
            if std_id not in standards or type_id not in standards[std_id]["rooms"]:
                raise DesignError("Standar atau jenis ruangan yang dipilih tidak dikenal.")
            room_std = standards[std_id]["rooms"][type_id]
        try:
            target = float(target)
        except (TypeError, ValueError):
            raise DesignError("Target lux harus berupa angka.") from None
        if target <= 0:
            raise DesignError("Target lux harus lebih besar dari 0.")
        if room_std:
            missing = []
            if room_std.get("lux_min") is None and body.get("target_lux") is None:
                missing.append("lux")
            if room_std.get("lpd_max_w_m2") is None:
                missing.append("daya per luas")
            if room_std.get("cri_min") is None:
                missing.append("CRI")
            if missing:
                raise DesignError(
                    f"Saran otomatis belum bisa menjamin semua butir untuk {room_std['name']}: "
                    f"nilai {', '.join(missing)} tidak tersedia di data {standards[std_id]['name']}. "
                    "Pilih jenis ruangan atau standar yang punya nilai lengkap; nilainya tidak kami tebak."
                )
        res = lumen.suggest_multiple(
            poly, ceiling, plane, selected_lamps, target, params,
            max_lpd_w_m2=room_std.get("lpd_max_w_m2") if room_std else None,
            cri_min=room_std.get("cri_min") if room_std else None,
            max_lux=room_std.get("lux_max") if room_std else None,
        )
        res["target_source"] = source
        res["target_max_lux"] = room_std.get("lux_max") if room_std else None
        res["positions"] = [[lamp["x_m"], lamp["y_m"]] for lamp in res["lamps"]]
        return res

    @app.post("/api/analyze")
    def analyze(design: dict = Body(...), include_grid: bool = True):
        return analysis.analyze_design(design, _catalog(), _standards(), _tariffs(), include_grid=include_grid)

    @app.post("/api/circuit")
    def circuit(body: dict = Body(...)):
        """Arus dan drop tegangan satu sirkuit lewat pandapower (F10)."""
        try:
            power = float(body.get("power_w"))
            length = float(body.get("length_m"))
            section = float(body.get("cross_section_mm2"))
        except (TypeError, ValueError):
            raise DesignError("Daya, panjang kabel, dan penampang harus berupa angka.") from None
        pf = body.get("power_factor")
        pf_assumed = pf is None
        pf = 0.9 if pf_assumed else float(pf)
        if not (0 < pf <= 1):
            raise DesignError("Faktor daya harus lebih besar dari 0 dan paling besar 1.")
        max_drop = float(body.get("max_drop_percent", 5.0))
        res = analyze_circuit(power, reactive_from_pf(power, pf), length, section,
                              r_ohm_per_km=body.get("r_ohm_per_km"), x_ohm_per_km=body.get("x_ohm_per_km"),
                              max_drop_percent=max_drop)
        res["power_factor"] = pf
        res["assumptions"] = [
            {"label": "Batas drop tegangan", "value": f"{max_drop:g}%", "note": "Belum dicocokkan dengan PUIL 2011."},
            {"label": "Data kabel tembaga", "value": "R: " + "; ".join(f"{k:g} mm² = {v:g} Ω/km" for k, v in CABLE_R_OHM_PER_KM.items())
                                                     + f"; X = {DEFAULT_X_OHM_PER_KM:g} Ω/km",
             "note": "R (IEC 60228, 20 °C) dari ingatan penulis PRD dan belum diverifikasi; X adalah asumsi."},
        ]
        if pf_assumed:
            res["assumptions"].append({"label": "Faktor daya bawaan", "value": "0,9", "note": "Dipakai karena faktor daya tidak diisi."})
        return res

    # ---- desain tersimpan -----------------------------------------------------------------------------
    @app.get("/api/designs")
    def list_designs():
        return {"designs": store.list_designs(designs_dir)}

    @app.get("/api/designs/{design_id}")
    def get_design(design_id: str):
        return store.load_design(designs_dir, design_id)

    @app.put("/api/designs/{design_id}")
    def put_design(design_id: str, design: dict = Body(...)):
        store.check_design_id(design_id)
        # desain tidak valid ditolak sebelum menyentuh disk (poligon, tinggi, dim_level, posisi lampu, sirkuit)
        analysis.analyze_design(design, _catalog(), _standards(), _tariffs(), include_grid=False)
        design.setdefault("version", 1)
        store.save_design(designs_dir, design_id, design)
        return {"id": design_id, "name": design.get("name"), "saved": True}

    # ---- PDF (Fase 4) ---------------------------------------------------------------------------------
    @app.post("/api/export/pdf")
    def export_pdf(design: dict = Body(...)):
        """PDF disusun dari hasil analisis yang sama dengan layar; tidak ada angka yang dihitung ulang di pdf.py."""
        result = analysis.analyze_design(design, _catalog(), _standards(), _tariffs(), include_grid=True)
        data = pdf.build_pdf(design, result, tariff_info=_tariffs())
        return Response(data, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{pdf.slug(str(design.get("name", "")))}.pdf"'})

    # ---- antarmuka web hasil build (bila ada): satu proses untuk backend + frontend ---------------------
    dist = ROOT / "frontend" / "dist"
    if (dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")
    return app


app = create_app()

if __name__ == "__main__":  # pragma: no cover
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)  # hanya localhost
