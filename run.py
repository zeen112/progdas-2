#!/usr/bin/env python3
"""Satu perintah untuk menjalankan Planner Pencahayaan SNI (backend + antarmuka) di localhost.

    python run.py              # siapkan semuanya lalu jalankan di http://127.0.0.1:8000
    python run.py --port 8010  # port lain
    python run.py --no-browser # jangan membuka browser otomatis
    python run.py --rebuild    # paksa bangun ulang antarmuka (perlu Node.js 20+)
    python run.py --check      # siapkan dan verifikasi saja (venv, dependensi, pandapower, antarmuka), tanpa menjalankan server
    python run.py --test       # jalankan seluruh tes pytest

Yang dikerjakan, berurutan:
 1. Membuat .venv di folder ini dan menjalankan ulang dirinya di dalamnya (tidak menyentuh Python sistem).
 2. Memasang backend/requirements.txt bila perlu. Bila pemasangan gagal, berhenti dan menampilkan galat aslinya.
    pandapower wajib dan tidak pernah diganti rumus tangan.
 3. Memastikan pandapower.runpp berjalan (jaringan uji kecil). Bila gagal, berhenti dan menampilkan galat aslinya.
 4. Membangun antarmuka (frontend/dist) hanya bila sumbernya berubah. Build yang disertakan tidak butuh Node.js.
 5. Menjalankan server FastAPI di 127.0.0.1 (hanya localhost, tanpa login) yang juga menyajikan antarmuka web.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
VENV = ROOT / ".venv"
REQUIREMENTS = BACKEND / "requirements.txt"
HOST = "127.0.0.1"  # sengaja tidak bisa diubah: aplikasi ini hanya untuk localhost


def die(message: str, code: int = 1) -> "None":
    print(f"\nBERHENTI: {message}", file=sys.stderr)
    sys.exit(code)


def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def inside_venv() -> bool:
    return os.environ.get("PLANNER_IN_VENV") == "1" or Path(sys.prefix).resolve() == VENV.resolve()


# ---- langkah 1 dan 2: venv dan dependensi --------------------------------------------------------------------
def bootstrap_and_reexec(argv: list[str]) -> None:
    if sys.version_info < (3, 10):
        die(f"Dibutuhkan Python 3.10 atau lebih baru; yang dipakai {sys.version.split()[0]}.")
    vpy = venv_python()
    if not vpy.exists():
        print(f"Membuat lingkungan Python di {VENV} ...")
        r = subprocess.run([sys.executable, "-m", "venv", str(VENV)])
        if r.returncode != 0:
            die("Gagal membuat .venv (galat asli ada di atas). Di Debian/Ubuntu mungkin perlu: sudo apt install python3-venv")
    probe = "import fastapi, uvicorn, numpy, pandapower, matplotlib, reportlab, multipart"
    if subprocess.run([str(vpy), "-c", probe], capture_output=True).returncode != 0:
        print("Memasang dependensi Python (pertama kali, bisa beberapa menit) ...")
        r = subprocess.run([str(vpy), "-m", "pip", "install", "-r", str(REQUIREMENTS)])
        if r.returncode != 0:
            die("Pemasangan dependensi gagal; galat asli pip ada di atas. Aplikasi tidak dijalankan: pandapower wajib "
                "dan tidak diganti dengan rumus tangan. Periksa koneksi internet atau versi Python, lalu jalankan ulang.")
    env = {**os.environ, "PLANNER_IN_VENV": "1"}
    sys.exit(subprocess.call([str(vpy), str(Path(__file__).resolve()), *argv], env=env))


# ---- langkah 3: pandapower -------------------------------------------------------------------------------------
def check_pandapower() -> str:
    try:
        import pandapower as pp
        net = pp.create_empty_network()
        b0 = pp.create_bus(net, vn_kv=0.4)
        b1 = pp.create_bus(net, vn_kv=0.4)
        pp.create_ext_grid(net, bus=b0, vm_pu=1.0)
        pp.create_line_from_parameters(net, b0, b1, length_km=0.03, r_ohm_per_km=44.46, x_ohm_per_km=0.48, c_nf_per_km=0, max_i_ka=0.03)
        pp.create_load(net, b1, p_mw=0.000765, q_mvar=0.00037)
        pp.runpp(net, numba=False)  # sama dengan engine/circuit.py: jaringan 2 bus tidak butuh numba
        if not net.converged:
            raise RuntimeError("pandapower.runpp tidak konvergen pada jaringan uji")
        return pp.__version__
    except Exception:
        import traceback
        traceback.print_exc()
        die("pandapower tidak bisa dijalankan (galat asli di atas). pandapower wajib dan tidak diganti rumus tangan.")


# ---- langkah 4: antarmuka ----------------------------------------------------------------------------------------
def source_hash() -> str:
    """Sidik sumber antarmuka. Build dianggap terbaru bila sidik ini sama dengan yang tercatat di dist/.src-hash;
    dengan begitu salinan baru (waktu berkas berubah) tidak memicu build dan tidak butuh Node.js."""
    h = hashlib.sha256()
    files = sorted(p for p in (FRONTEND / "src").rglob("*") if p.is_file())
    files += [FRONTEND / n for n in ("index.html", "package.json", "vite.config.js")]
    for p in files:
        h.update(p.relative_to(FRONTEND).as_posix().encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def ensure_frontend(force: bool) -> None:
    dist = FRONTEND / "dist"
    stamp = dist / ".src-hash"
    current = source_hash()
    fresh = (dist / "index.html").is_file() and stamp.is_file() and stamp.read_text().strip() == current
    if fresh and not force:
        print("Antarmuka: build terbaru, dipakai apa adanya.")
        return
    npm = shutil.which("npm")
    if npm is None:
        if (dist / "index.html").is_file():
            print("PERINGATAN: Node.js/npm tidak ditemukan, jadi antarmuka tidak dibangun ulang. Memakai build yang ada "
                  "(mungkin tidak sesuai sumber terbaru).", file=sys.stderr)
            return
        die("frontend/dist belum ada dan Node.js/npm tidak ditemukan. Pasang Node.js 20+ dari https://nodejs.org lalu jalankan ulang.")
    print("Membangun antarmuka (npm install + npm run build) ...")
    if not (FRONTEND / "node_modules").is_dir():
        if subprocess.run([npm, "install", "--no-audit", "--no-fund"], cwd=FRONTEND).returncode != 0:
            die("npm install gagal (galat asli di atas).")
    if subprocess.run([npm, "run", "build"], cwd=FRONTEND).returncode != 0:
        die("npm run build gagal (galat asli di atas).")
    stamp.write_text(current + "\n")


# ---- langkah 5: server ---------------------------------------------------------------------------------------------
def pick_port(preferred: int) -> int:
    for port in range(preferred, preferred + 20):
        with socket.socket() as s:
            try:
                s.bind((HOST, port))
                return port
            except OSError:
                continue
    die(f"Tidak ada port kosong di {preferred}-{preferred + 19}. Tutup program lain atau pakai --port.")


def open_browser_when_ready(url: str, port: int) -> None:
    for _ in range(100):
        with socket.socket() as s:
            s.settimeout(0.2)
            if s.connect_ex((HOST, port)) == 0:
                webbrowser.open(url)
                return
        time.sleep(0.2)


def main() -> None:
    ap = argparse.ArgumentParser(description="Planner Pencahayaan SNI: satu perintah untuk menjalankan semuanya di localhost.")
    ap.add_argument("--port", type=int, default=8000, help="port awal (bawaan 8000; bila terpakai dicoba berikutnya)")
    ap.add_argument("--no-browser", action="store_true", help="jangan buka browser otomatis")
    ap.add_argument("--rebuild", action="store_true", help="bangun ulang antarmuka (perlu Node.js 20+)")
    ap.add_argument("--check", action="store_true", help="siapkan dan verifikasi saja, tanpa menjalankan server")
    ap.add_argument("--test", action="store_true", help="jalankan seluruh tes pytest")
    args = ap.parse_args()

    if not inside_venv():
        bootstrap_and_reexec(sys.argv[1:])

    ver = check_pandapower()
    print(f"pandapower {ver}: runpp berjalan.")
    ensure_frontend(args.rebuild)

    if args.test:
        sys.exit(subprocess.call([sys.executable, "-m", "pytest", "-q"], cwd=BACKEND))
    if args.check:
        print("Semua pemeriksaan lulus. Jalankan `python run.py` untuk memulai.")
        return

    port = pick_port(args.port)
    url = f"http://{HOST}:{port}"
    print(f"\nPlanner Pencahayaan SNI berjalan di {url}  (hanya localhost, tanpa login; Ctrl+C untuk berhenti)\n")
    if not args.no_browser and not os.environ.get("CI"):
        threading.Thread(target=open_browser_when_ready, args=(url, port), daemon=True).start()
    sys.path.insert(0, str(BACKEND))
    import uvicorn
    from app.main import create_app
    uvicorn.run(create_app(), host=HOST, port=port, log_level="warning")


if __name__ == "__main__":
    main()
