"""API FastAPI — ringkas, hanya glue: validasi input, panggil fitur-fitur, kembalikan JSON."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from typing import Any
from dataclasses import asdict

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from fastapi import FastAPI, HTTPException, UploadFile, File, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.store import (load_catalog, load_standards, load_tariffs,
                       save_design, load_design, list_designs,
                       check_design_id, read_lamp_rows,
                       append_lamp_rows, DESIGN_ID_RE, DesignNotFound, RowError)
from app.engine.model import DesignError, LampSpec, Params
from app.engine.analysis import analyze_design
from app.engine.lumen import suggest, suggest_multiple
from app.engine.circuit import analyze_circuit
from app.pdf import build_pdf, slug
from app.engine.geometry import validate_polygon


# ---- Pydantic models at module level for proper OpenAPI schema ----
class DesignIn(BaseModel):
    id: str | None = None
    name: str | None = None
    version: int | None = 1
    standard_id: str | None = None
    room: dict
    lamps: list[dict] = []
    circuits: list[dict] = []
    params: dict | None = None
    cost: dict | None = None
    wiring_type: str | None = "parallel"


class SuggestionIn(BaseModel):
    room: dict
    standard_id: str | None = None
    catalog_id: str | None = None
    catalog_ids: list[str] | None = None
    target_lux: float | None = None
    params: dict | None = None
    max_lpd_w_m2: float | None = None
    cri_min: float | None = None
    max_lux: float | None = None


class CircuitIn(BaseModel):
    power_w: float
    power_factor: float = 0.9
    length_m: float
    cross_section_mm2: float
    wiring_type: str | None = "parallel"


def create_app(data_dir: Path | None = None, designs_dir: Path | None = None) -> FastAPI:
    """Factory untuk tes dan run.py: inject folder data/designs."""
    if data_dir is None:
        data_dir = Path(__file__).resolve().parents[1] / "data"
    if designs_dir is None:
        designs_dir = Path(__file__).resolve().parents[1] / "designs"

    catalog = load_catalog(data_dir / "lamps.csv")
    standards = load_standards(data_dir / "standards.json")
    tariffs = load_tariffs(data_dir / "tariffs.json")

    app = FastAPI(title="Lighting Planner API", version="1.0")

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={"detail": "Masukan tidak valid: " + "; ".join(
                f"{'.'.join(str(loc) for loc in e['loc'])}: {e['msg']}" for e in exc.errors()
            )}
        )

    cors_origins = ["*"] if os.environ.get("CORS_ALLOW_ALL") == "1" else [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://zeen112.github.io",
        "https://zeen112.github.io/progdas-2",
    ]
    cors_origins += [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials="*" not in cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Serve frontend static files (built in frontend/dist)
    frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if frontend_dist.is_dir():
        # Mount assets (JS, CSS, images) at /assets
        assets_dir = frontend_dist / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.middleware("http")
    async def host_guard(request, call_next):
        if os.environ.get("LOCAL_ONLY", "1") == "1":
            host = request.headers.get("host", "")
            if host and not host.startswith(("127.0.0.1", "localhost", "[::1]", "testserver")):
                return JSONResponse({"detail": "Akses hanya diizinkan dari localhost"}, status_code=400)
        return await call_next(request)

    def _err(e: DesignError) -> HTTPException:
        return HTTPException(422, detail=str(e))

    def _req(success: dict[str, Any], status: int = 200) -> dict[str, Any]:
        return {"ok": True, **success}

    # ---- Katalog ----
    @app.get("/api/lamps")
    def get_catalog(dimmable: str | None = None, watt_min: float | None = None,
                    watt_max: float | None = None, q: str | None = None,
                    cct_min: float | None = None, cct_max: float | None = None):
        lamps = []
        for s in catalog.values():
            if dimmable == "true" and s.dimmable is not True:
                continue
            if dimmable == "false" and s.dimmable is not False:
                continue
            if watt_min is not None and (s.watt is None or s.watt < watt_min):
                continue
            if watt_max is not None and (s.watt is None or s.watt > watt_max):
                continue
            if cct_min is not None and (s.cct_max_k is None or s.cct_max_k < cct_min):
                continue
            if cct_max is not None and (s.cct_min_k is None or s.cct_min_k > cct_max):
                continue
            if q and q.lower() not in (s.name or "").lower() and q.lower() not in s.id.lower():
                continue
            missing = []
            if s.beam_deg is None:
                missing.append("beam_deg")
            if s.dimmable is None:
                missing.append("dimmable")
            if s.power_factor is None:
                missing.append("power_factor")
            d = asdict(s)
            d["missing_fields"] = missing
            lamps.append(d)
        return _req({"lamps": lamps, "count": len(lamps)})

    # ---- Standar ----
    @app.get("/api/standards")
    def get_standards():
        return _req({
            "standards": [{
                "id": s["id"], "name": s["name"], "source_note": s.get("source_note"),
                "source_urls": s.get("source_urls", []),
                "rooms": [{
                    "id": r["id"], "name": r["name"],
                    "lux_min": r.get("lux_min"), "lux_max": r.get("lux_max"),
                    "lpd_max_w_m2": r.get("lpd_max_w_m2"), "cri_min": r.get("cri_min")
                } for r in s["rooms"].values()]
            } for s in standards.values()]
        })

    # ---- Tarif ----
    @app.get("/api/tariffs")
    def get_tariffs():
        return _req({
            "tariffs": [{
                "id": t["id"], "label": t["label"], "rp_per_kwh": t["rp_per_kwh"],
                "hours_per_day": t.get("hours_per_day"), "days_per_month": t.get("days_per_month"),
                "effective_from": t.get("effective_from"), "effective_to": t.get("effective_to")
            } for t in tariffs["tariffs"].values()],
            "period": tariffs.get("period"),
            "effective_from": tariffs.get("effective_from"),
            "effective_to": tariffs.get("effective_to"),
            "source_note": tariffs.get("source_note"),
            "source_url": tariffs.get("source_url"),
        })

    # ---- Analisis utama ----
    @app.post("/api/analyze")
    def analyze(design: DesignIn):
        try:
            if design.standard_id and design.standard_id not in standards:
                raise DesignError(f"Standar '{design.standard_id}' tidak dikenal.")
            result = analyze_design(design.model_dump(), catalog, standards, tariffs, include_grid=True)
            # Add wiring description
            wiring = design.wiring_type or "parallel"
            result["wiring_description"] = "terhubung seri" if wiring == "series" else "terhubung paralel"
            result["disclaimer"] = "Estimasi desain, bukan sertifikasi"
            for a in result.get("assumptions", []):
                if "key" not in a and "label" in a:
                    a["key"] = a["label"].lower().replace(" ", "_").replace(".", "").replace(",", "")
            return _req(result)
        except DesignError as e:
            raise _err(e)

    @app.post("/api/analyze-no-grid")
    def analyze_no_grid(design: DesignIn):
        try:
            if design.standard_id and design.standard_id not in standards:
                raise DesignError(f"Standar '{design.standard_id}' tidak dikenal.")
            result = analyze_design(design.model_dump(), catalog, standards, tariffs, include_grid=False)
            # Add wiring description
            wiring = design.wiring_type or "parallel"
            result["wiring_description"] = "terhubung seri" if wiring == "series" else "terhubung paralel"
            result["disclaimer"] = "Estimasi desain, bukan sertifikasi"
            for a in result.get("assumptions", []):
                if "key" not in a and "label" in a:
                    a["key"] = a["label"].lower().replace(" ", "_").replace(".", "").replace(",", "")
            return _req(result)
        except DesignError as e:
            raise _err(e)

    # ---- Saran otomatis (satu atau multi tipe lampu) ----
    @app.post("/api/suggest")
    def suggest_endpoint(req: SuggestionIn):
        try:
            # Ambil room_std dulu untuk validasi CRI
            room_std = None
            if req.standard_id and req.standard_id in standards:
                r = req.room
                if r.get("type_id") and r["type_id"] in standards[req.standard_id]["rooms"]:
                    room_std = standards[req.standard_id]["rooms"][r["type_id"]]

            is_multi = req.catalog_ids is not None
            if is_multi:
                if not req.catalog_ids:
                    raise DesignError("catalog_ids tidak boleh kosong.")
                lamps = [catalog.get(cid) for cid in req.catalog_ids]
                if not all(lamps):
                    missing = [cid for cid, l in zip(req.catalog_ids, lamps) if l is None]
                    raise DesignError(f"Lampu tidak ditemukan di katalog: {', '.join(missing)}")
            else:
                if not req.catalog_id:
                    raise DesignError("catalog_id wajib diisi untuk saran satu tipe lampu.")
                lamp = catalog.get(req.catalog_id)
                if not lamp:
                    raise DesignError(f"Lampu '{req.catalog_id}' tidak ada di katalog.")
                lamps = [lamp]

            poly, ceiling, plane = req.room.get("polygon_m"), req.room.get("ceiling_height_m"), req.room.get("work_plane_height_m")
            if poly is None or ceiling is None or plane is None:
                raise DesignError("Data ruangan tidak lengkap.")
            params = Params(**(req.params or {}))
            params.validate()
            target = req.target_lux
            if target is None and room_std and room_std.get("lux_min"):
                target = room_std["lux_min"]
            if target is None:
                std_name = standards.get(req.standard_id, {}).get("name", req.standard_id)
                room_name = room_std.get("name", "ruangan ini")
                raise DesignError(
                    f"Nilai lux untuk {room_name} belum tersedia di {std_name}. "
                    "Pindah ke standar lain atau isi target lux sendiri."
                )

            # Validasi standar lengkap (mirip original): jika pakai standar, semua butir wajib ada
            if room_std:
                missing = []
                if room_std.get("lux_min") is None:
                    missing.append("lux")
                if room_std.get("lpd_max_w_m2") is None:
                    missing.append("daya per luas")
                if room_std.get("cri_min") is None:
                    missing.append("CRI")
                if missing:
                    std_name = standards.get(req.standard_id, {}).get("name", req.standard_id)
                    room_name = room_std.get("name", "ruangan ini")
                    raise DesignError(
                        f"Saran otomatis belum bisa menjamin semua butir untuk {room_name}: "
                        f"nilai {', '.join(missing)} tidak tersedia di data {std_name}. "
                        "Pilih jenis ruangan atau standar yang punya nilai lengkap; nilainya tidak kami tebak."
                    )

            # Validasi CRI individual lamp vs standar (hanya untuk single mode)
            if not is_multi and room_std and room_std.get("cri_min") is not None and lamps[0].cri is not None:
                if lamps[0].cri < room_std["cri_min"]:
                    raise DesignError(f"CRI minimum {room_std['cri_min']} tidak terpenuhi lampu {lamps[0].id}")

            if is_multi:
                res = suggest_multiple(poly, ceiling, plane, lamps, target, params,
                                       max_lpd_w_m2=req.max_lpd_w_m2, cri_min=req.cri_min, max_lux=req.max_lux)
                standard_name = standards.get(req.standard_id, {}).get("name", req.standard_id)
                res["target_source"] = standard_name
                return _req(res)
            else:
                res = suggest(poly, ceiling, plane, lamps[0], target, params)
                standard_name = standards.get(req.standard_id, {}).get("name", req.standard_id)
                res["target_source"] = standard_name
                res["lamps"] = []
                for x, y in res["positions"]:
                    res["lamps"].append({
                        "catalog_id": lamps[0].id,
                        "x_m": x,
                        "y_m": y,
                        "dim_level": 1.0
                    })
                return _req(res)
        except DesignError as e:
            raise _err(e)

    # ---- Sirkuit (pandapower) ----
    @app.post("/api/circuit")
    def circuit_endpoint(req: CircuitIn):
        try:
            from app.engine.circuit import reactive_from_pf
            q = reactive_from_pf(req.power_w, req.power_factor)
            res = analyze_circuit(req.power_w, q, req.length_m, req.cross_section_mm2)
            res["assumptions"] = [
                {"label": "Faktor daya bawaan", "note": f"PF = {req.power_factor}", "key": "faktor_daya_bawaan"},
                {"label": "Standar PUIL 2011", "note": "PUIL 2011: Batas drop tegangan 5% untuk instalasi penerangan", "key": "standar_puil_2011"},
                {"label": "Faktor 1 fase (×6)", "note": "ΔV 1 fase = 6 × ΔV 3 fase (asumsi kabel serupa)", "key": "faktor_1_fase"},
            ]
            return _req(res)
        except DesignError as e:
            raise _err(e)

    # ---- Desain (simpan/buka/hapus) ----
    @app.get("/api/designs")
    def get_designs():
        return _req({"designs": list_designs(designs_dir)})

    @app.put("/api/designs/{design_id}")
    def create_design(design_id: str, design: DesignIn):
        try:
            check_design_id(design_id)
            design_dict = design.model_dump(exclude_unset=True)
            # Validate polygon before saving
            room = design_dict.get("room", {})
            polygon = room.get("polygon_m", [])
            validate_polygon(polygon)
            save_design(designs_dir, design_id, design_dict)
            return {"id": design_id, "name": design.name or design_id, "saved": True}
        except (DesignError, RowError) as e:
            raise _err(e)

    @app.get("/api/designs/{design_id}")
    def get_design(design_id: str):
        try:
            check_design_id(design_id)
            d = load_design(designs_dir, design_id)
            return d
        except (DesignError, DesignNotFound, RowError) as e:
            raise HTTPException(404, detail=str(e))

    @app.delete("/api/designs/{design_id}")
    def delete_design(design_id: str):
        try:
            check_design_id(design_id)
            path = designs_dir / f"{design_id}.json"
            if not path.is_file():
                raise FileNotFoundError
            path.unlink()
            return _req({"deleted": design_id})
        except (DesignError, FileNotFoundError, RowError):
            raise HTTPException(404, detail="Desain tidak ditemukan")

    # ---- Ekspor PDF ----
    @app.post("/api/export/pdf")
    def export_pdf(design: DesignIn):
        try:
            design_dict = design.model_dump()
            # Validate polygon before processing
            room = design_dict.get("room", {})
            polygon = room.get("polygon_m", [])
            validate_polygon(polygon)
            result = analyze_design(design_dict, catalog, standards, tariffs, include_grid=True)
            pdf_bytes = build_pdf(design_dict, result)
            # Use design name from input, fallback to result name, then to 'desain'
            design_name = design.name or result.get("name") or "desain"
            fname = f"{slug(design_name)}.pdf"
            with tempfile.NamedTemporaryFile(prefix="planner-", suffix=".pdf", delete=False) as tmp:
                tmp.write(pdf_bytes)
                tmp_path = tmp.name
            return FileResponse(tmp_path, filename=fname, media_type="application/pdf")
        except DesignError as e:
            raise _err(e)
        except FileNotFoundError as e:
            raise HTTPException(404, detail=str(e))

    # ---- Impor katalog CSV ----
    @app.post("/api/lamps/import")
    async def import_catalog(file: UploadFile = File(...)):
        nonlocal catalog
        content = await file.read()
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(422, detail="Berkas harus di-encode UTF-8")
        if not text.strip():
            raise HTTPException(422, detail="Berkas CSV kosong")
        rows, errors = read_lamp_rows(text)
        added = []
        rejected = []
        for r in rows:
            if r["id"] in catalog:
                rejected.append({"line": 0, "id": r["id"], "message": f"Lampu '{r['id']}' sudah ada di katalog"})
                continue
            added.append(r["id"])
        for e in errors:
            rejected.append({"line": e["line"], "id": e.get("id"), "message": e["message"]})
        if added:
            append_lamp_rows(data_dir / "lamps.csv", [r for r in rows if r["id"] in added])
            catalog = load_catalog(data_dir / "lamps.csv")
        return _req({"added": added, "rejected": rejected})

    # ---- OpenAPI schema at /api/openapi.json for tests ----
    @app.get("/api/openapi.json")
    def openapi_json():
        return app.openapi()

    # ---- Frontend SPA routes (must be last to not intercept API routes) ----
    frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if frontend_dist.is_dir():
        # Serve index.html for root
        @app.get("/")
        async def serve_index():
            return FileResponse(frontend_dist / "index.html")

        # Middleware to serve index.html for SPA routes (non-API) that would otherwise 404
        @app.middleware("http")
        async def spa_fallback(request, call_next):
            response = await call_next(request)
            # If 404 and not an API path, serve index.html for client-side routing
            if response.status_code == 404 and not request.url.path.startswith("/api/"):
                return FileResponse(frontend_dist / "index.html")
            return response

    return app


# ---- Entry point untuk `python -m app.main` ----
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(create_app(), host="0.0.0.0", port=8000)