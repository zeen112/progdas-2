"""Fixture `record`: mencatat angka acuan (PRD) di samping hasil sebenarnya, lalu menulis hasil_tes.md/json."""
import json
from pathlib import Path

import pytest

_ROWS: list[dict] = []
_OUT = Path(__file__).resolve().parent


@pytest.fixture
def record():
    def _rec(test_id, what, expected, actual, tolerance, ok, diff="", note=""):
        _ROWS.append({"id": test_id, "uji": what, "acuan": str(expected), "hasil": str(actual),
                      "selisih": str(diff), "toleransi": str(tolerance),
                      "status": "LULUS" if ok else "GAGAL", "catatan": note})
        return ok
    return _rec


def pytest_sessionfinish(session, exitstatus):
    if not _ROWS:
        return
    rows = sorted(_ROWS, key=lambda r: (r["id"], r["uji"]))
    (_OUT / "hasil_tes.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# Hasil tes T1–T10 (angka acuan PRD di samping hasil sebenarnya)", "",
             "| ID | Yang diuji | Acuan PRD | Hasil sebenarnya | Selisih | Toleransi | Status |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        lines.append(f"| {r['id']} | {r['uji']} | {r['acuan']} | {r['hasil']} | {r['selisih']} | {r['toleransi']} | {r['status']} |")
    notes = [f"- **{r['id']} {r['uji']}**: {r['catatan']}" for r in rows if r["catatan"]]
    if notes:
        lines += ["", "Catatan:", *notes]
    (_OUT / "hasil_tes.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
