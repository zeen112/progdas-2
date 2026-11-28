"""Fixture tes antarmuka: backend sungguhan di 127.0.0.1 (data di folder sementara) + Chromium headless.

Setiap tes gagal bila ada galat atau peringatan di konsol browser (kriteria Fase 3)."""
import shutil
import socket
import threading
import time
from pathlib import Path

import pytest
import uvicorn

pytest.importorskip("playwright")
from playwright.sync_api import expect, sync_playwright  # noqa: E402

from app.main import create_app  # noqa: E402

BACKEND = Path(__file__).resolve().parents[2]
expect.set_options(timeout=10_000)
DIST = BACKEND.parent / "frontend" / "dist" / "index.html"


@pytest.fixture
def server(tmp_path):
    if not DIST.is_file():
        pytest.skip("frontend/dist belum ada; jalankan `npm run build` di folder frontend")
    shutil.copytree(BACKEND / "data", tmp_path / "data")
    shutil.copytree(BACKEND / "designs", tmp_path / "designs")     # termasuk dua desain demo; berkas asli tidak berubah
    app = create_app(data_dir=tmp_path / "data", designs_dir=tmp_path / "designs")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    srv.should_exit = True
    th.join(timeout=5)


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def page(browser, server):
    pg = browser.new_page(viewport={"width": 1500, "height": 1000})
    pg.console_errors = []
    pg.expected_errors = []   # potongan teks galat yang memang diharapkan tes ini (mis. 422 dari denah yang sengaja dirusak)
    pg.on("console", lambda m: pg.console_errors.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None)
    pg.on("pageerror", lambda e: pg.console_errors.append(f"pageerror: {e}"))
    pg.base = server
    pg.goto(server + "/")
    yield pg
    errors = [e for e in pg.console_errors if not any(x in e for x in pg.expected_errors)]
    pg.close()
    assert errors == [], f"galat/peringatan konsol browser: {errors}"
