"""Ekspor PDF (Fase 4).

Satu aturan utama: PDF hanya MENYUSUN ULANG hasil `analysis.analyze_design`, tidak menghitung apa pun sendiri.
Dengan begitu angka di PDF sama dengan angka di layar (yang juga berasal dari hasil analisis yang sama).
Pembulatan angka mengikuti `Intl.NumberFormat('id-ID')` di layar: setengah ke atas pada representasi desimal
terpendek (bukan pembulatan biner Python), supaya tidak ada selisih 1 digit antara layar dan PDF.
"""
from __future__ import annotations

import datetime
import io
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from xml.sax.saxutils import escape

import matplotlib
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.patches import Circle, Polygon as MplPolygon
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm, mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)

DISCLAIMER = "Estimasi desain, bukan sertifikasi"
_BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]

# Skala warna yang sama dengan PlanView.jsx supaya heatmap di layar dan di PDF terbaca sama.
_RAMP = [(0.0, (28, 27, 77)), (0.2, (42, 75, 160)), (0.42, (31, 138, 156)), (0.62, (124, 196, 122)), (0.82, (242, 209, 92)), (1.0, (255, 246, 214))]
_CMAP = LinearSegmentedColormap.from_list("lux", [(t, tuple(c / 255 for c in rgb)) for t, rgb in _RAMP])
_CIRCUIT_COLORS = ["#d95f02", "#1b9e77", "#7570b3", "#e7298a", "#66a61e", "#e6ab02", "#a6761d", "#666666"]

INK = colors.HexColor("#17263a")
SOFT = colors.HexColor("#4a5a6c")
RULE = colors.HexColor("#b6c1cc")
PAPER2 = colors.HexColor("#f0f3f6")
OK_BG, OK_FG = colors.HexColor("#e2f2ec"), colors.HexColor("#17694f")
BAD_BG, BAD_FG = colors.HexColor("#fbe7e4"), colors.HexColor("#a8342a")
NA_BG, NA_FG = colors.HexColor("#e9edf1"), colors.HexColor("#5d6b7b")
AMBER = colors.HexColor("#e3a008")


# ---------------------------------------------------------------------------------------------------------
# Pemformat angka dan teks
# ---------------------------------------------------------------------------------------------------------
def fmt(v, d: int = 0) -> str:
    """Angka gaya Indonesia (1.234,5). None menjadi tanda hubung panjang, sama seperti layar."""
    if v is None:
        return "–"
    q = Decimal(repr(float(v))).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP)
    return f"{q:,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def fmt_rp(v) -> str:
    return "–" if v is None else f"Rp {fmt(v, 0)}"


def id_decimal(text: str) -> str:
    """Koma desimal pada teks bebas dari backend ('0.8' menjadi '0,8'); aturan yang sama dipakai di layar."""
    return re.sub(r"(?<=\d)\.(?=\d)", ",", text)


def slug(name: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFD", name or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:64].rstrip("-")
    return s or "desain"


def ranges(indices) -> str:
    """Nomor lampu (1-based) sebagai rentang: [0..19] -> '1–20'; run kurang dari 3 ditulis satu per satu. Aturan sama dengan layar."""
    nums = sorted(i + 1 for i in indices)
    out, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        if j - i >= 2:
            out.append(f"{nums[i]}–{nums[j]}")
        else:
            out.extend(str(n) for n in nums[i:j + 1])
        i = j + 1
    return ", ".join(out)


def _date_id(d: datetime.date) -> str:
    return f"{d.day} {_BULAN[d.month - 1]} {d.year}"


# ---------------------------------------------------------------------------------------------------------
# Font: DejaVu Sans ikut terpasang bersama matplotlib, jadi PDF tidak bergantung pada font sistem.
# ---------------------------------------------------------------------------------------------------------
_FONTS_READY = False


def _register_fonts() -> None:
    global _FONTS_READY
    if _FONTS_READY:
        return
    d = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    pdfmetrics.registerFont(TTFont("DejaVu", str(d / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(d / "DejaVuSans-Bold.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVu-Italic", str(d / "DejaVuSans-Oblique.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVu-BoldItalic", str(d / "DejaVuSans-BoldOblique.ttf")))
    pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold", italic="DejaVu-Italic", boldItalic="DejaVu-BoldItalic")
    _FONTS_READY = True


def _styles() -> dict[str, ParagraphStyle]:
    base = dict(fontName="DejaVu", textColor=INK, leading=12.5, fontSize=8.6)
    return {
        "body": ParagraphStyle("body", **base),
        "small": ParagraphStyle("small", **{**base, "fontSize": 7.4, "leading": 9.6, "textColor": SOFT}),
        "cell": ParagraphStyle("cell", **{**base, "fontSize": 8, "leading": 10}),
        "cellb": ParagraphStyle("cellb", **{**base, "fontName": "DejaVu-Bold", "fontSize": 8, "leading": 10}),
        "cellr": ParagraphStyle("cellr", **{**base, "fontSize": 8, "leading": 10, "alignment": 2}),
        "headr": ParagraphStyle("headr", **{**base, "fontName": "DejaVu-Bold", "fontSize": 7.6, "leading": 9.5, "textColor": SOFT, "alignment": 2}),
        "head": ParagraphStyle("head", **{**base, "fontName": "DejaVu-Bold", "fontSize": 7.6, "leading": 9.5, "textColor": SOFT}),
        "h1": ParagraphStyle("h1", **{**base, "fontName": "DejaVu-Bold", "fontSize": 17, "leading": 21}),
        "h2": ParagraphStyle("h2", **{**base, "fontName": "DejaVu-Bold", "fontSize": 10.5, "leading": 13, "spaceBefore": 10, "spaceAfter": 4}),
        "banner": ParagraphStyle("banner", **{**base, "fontName": "DejaVu-Bold", "fontSize": 10, "leading": 13, "textColor": colors.HexColor("#ffe39a")}),
        "big": ParagraphStyle("big", **{**base, "fontName": "DejaVu-Bold", "fontSize": 22, "leading": 26}),
    }


def _p(text, style) -> Paragraph:
    return Paragraph(escape(str(text)), style)


# ---------------------------------------------------------------------------------------------------------
# Gambar: denah dan heatmap (matplotlib Figure langsung, tanpa pyplot, aman untuk thread server)
# ---------------------------------------------------------------------------------------------------------
def _png(fig: Figure) -> bytes:
    buf = io.BytesIO()
    FigureCanvasAgg(fig)
    fig.savefig(buf, format="png", dpi=200, bbox_inches="tight")
    return buf.getvalue()


def _style_axes(ax, poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    padx = (max(xs) - min(xs)) * 0.06 or 0.5
    pady = (max(ys) - min(ys)) * 0.06 or 0.5
    ax.set_xlim(min(xs) - padx, max(xs) + padx)
    ax.set_ylim(max(ys) + pady, min(ys) - pady)  # y ke bawah, sama dengan layar
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)", fontsize=8)
    ax.set_ylabel("y (m)", fontsize=8)
    ax.tick_params(labelsize=7)
    ax.grid(True, color="#dbe2e9", linewidth=0.6)
    ax.set_axisbelow(True)


def _plan_png(result: dict, circuit_of: dict[int, int]) -> bytes:
    poly = result["room"]["polygon_m"]
    fig = Figure(figsize=(5.2, 4.2))
    ax = fig.add_subplot(111)
    ax.add_patch(MplPolygon(poly, closed=True, facecolor="#f4f7fb", edgecolor="#17263a", linewidth=1.8))
    _style_axes(ax, poly)
    multi = len(result.get("circuits", [])) > 0
    for lamp in result["lamps"]:
        ci = circuit_of.get(lamp["index"])
        face = _CIRCUIT_COLORS[ci % len(_CIRCUIT_COLORS)] if (multi and ci is not None) else "#e3a008"
        ax.scatter([lamp["x_m"]], [lamp["y_m"]], s=150, color=face, edgecolor="#3a2600", linewidth=0.8, zorder=3)
        ax.annotate(str(lamp["index"] + 1), (lamp["x_m"], lamp["y_m"]), ha="center", va="center", fontsize=5.6, color="white" if multi and ci is not None else "#1b1300", zorder=4, fontweight="bold")
    if multi:
        from matplotlib.lines import Line2D
        handles = [Line2D([0], [0], marker="o", linestyle="", markerfacecolor=_CIRCUIT_COLORS[i % len(_CIRCUIT_COLORS)], markeredgecolor="#3a2600", markersize=7, label=f"Sirkuit {c.get('id', i + 1)}")
                   for i, c in enumerate(result["circuits"])]
        if any(i not in circuit_of for i in range(len(result["lamps"]))):
            handles.append(Line2D([0], [0], marker="o", linestyle="", markerfacecolor="#e3a008", markeredgecolor="#3a2600", markersize=7, label="Tanpa sirkuit"))
        ax.legend(handles=handles, fontsize=6.5, loc="upper left", bbox_to_anchor=(1.01, 1.0), frameon=False)
    return _png(fig)


def _wiring_png(result: dict) -> bytes:
    """Gambar jalur kabel yang mudah dibaca, memakai nomor lampu yang sama dengan denah."""
    lamps = result.get("lamps", [])
    circuits = result.get("circuits", [])
    groups = []
    if circuits:
        groups.extend((str(c.get("id", f"S{i + 1}")), c.get("lamp_indices", []))
                      for i, c in enumerate(circuits))
        assigned = {index for _, indices in groups for index in indices}
        unassigned = [lamp["index"] for lamp in lamps if lamp["index"] not in assigned]
        if unassigned:
            groups.append(("Belum masuk sirkuit", unassigned))
    else:
        groups.append(("Sambungan utama", [lamp["index"] for lamp in lamps]))

    rows = []
    for label, indices in groups:
        if not indices:
            rows.append((label, []))
            continue
        ordered = sorted(indices)
        for start in range(0, len(ordered), 8):
            part = ordered[start:start + 8]
            suffix = f" · lampu {part[0] + 1}–{part[-1] + 1}" if len(part) > 1 else f" · lampu {part[0] + 1}"
            rows.append((label + suffix, part))
    if not rows:
        rows = [("Belum ada lampu", [])]

    topology = result.get("wiring_type", "parallel")
    fig = Figure(figsize=(8.6, max(1.7, 0.72 * len(rows) + 0.7)))
    ax = fig.add_subplot(111)
    ax.set_xlim(0, 10)
    ax.set_ylim(-0.2, len(rows) * 0.72 + 0.4)
    ax.axis("off")
    for row_i, (label, indices) in enumerate(rows):
        y = (len(rows) - row_i - 0.5) * 0.72
        ax.text(0.05, y, label, fontsize=7.5, va="center", color="#17263a")
        if not indices:
            ax.text(2.6, y, "Belum ada lampu untuk digambar", fontsize=7, va="center", color="#4a5a6c")
            continue
        count = len(indices)
        xs = [2.4 + (i + 0.5) * 7.0 / count for i in range(count)]
        if topology == "parallel":
            top, bottom = y + 0.18, y - 0.18
            ax.plot([2.3, 9.5], [top, top], color="#34495e", linewidth=1)
            ax.plot([2.3, 9.5], [bottom, bottom], color="#34495e", linewidth=1)
            ax.plot([2.3, 2.3], [y + 0.12, top], color="#34495e", linewidth=0.9)
            ax.plot([2.3, 2.3], [bottom, y - 0.12], color="#34495e", linewidth=0.9)
            ax.add_patch(Circle((2.3, y), 0.12, fill=False, linewidth=1, edgecolor="#17263a"))
            ax.text(2.3, y, "S", ha="center", va="center", fontsize=5.5)
            for x, index in zip(xs, indices):
                ax.plot([x, x], [top, y + 0.09], color="#34495e", linewidth=0.9)
                ax.plot([x, x], [y - 0.09, bottom], color="#34495e", linewidth=0.9)
                ax.add_patch(Circle((x, y), 0.09, fill=False, linewidth=1, edgecolor="#e3a008"))
                ax.text(x, y, "L", ha="center", va="center", fontsize=5)
                ax.text(x, y - 0.3, str(index + 1), ha="center", va="top", fontsize=6)
            ax.text(9.62, top, "+", fontsize=7, va="center")
            ax.text(9.62, bottom, "−", fontsize=7, va="center")
        else:
            top, bottom = y + 0.18, y - 0.18
            ax.add_patch(Circle((2.3, y), 0.12, fill=False, linewidth=1, edgecolor="#17263a"))
            ax.text(2.3, y, "S", ha="center", va="center", fontsize=5.5)
            ax.plot([2.3, 2.3], [y + 0.12, top], color="#34495e", linewidth=0.9)
            ax.plot([2.3, 2.3], [bottom, y - 0.12], color="#34495e", linewidth=0.9)
            ax.plot([2.3, *xs, 9.5], [top] * (count + 2), color="#34495e", linewidth=1)
            ax.plot([9.5, 9.5], [top, bottom], color="#34495e", linewidth=1)
            ax.plot([9.5, 2.3], [bottom, bottom], color="#34495e", linewidth=1)
            for x, index in zip(xs, indices):
                ax.add_patch(Circle((x, top), 0.09, facecolor="white", linewidth=1, edgecolor="#e3a008", zorder=3))
                ax.text(x, top, "L", ha="center", va="center", fontsize=5)
                ax.text(x, y - 0.29, str(index + 1), ha="center", va="top", fontsize=6)
    ax.text(0.05, 0.05, "S = sumber/sakelar · L = lampu · skema ilustrasi, bukan gambar instalasi berskala",
            fontsize=6.5, color="#4a5a6c")
    return _png(fig)


def _heat_png(result: dict, target_lux) -> bytes | None:
    h = result.get("heatmap")
    if not h or not h["values"]:
        return None
    poly = result["room"]["polygon_m"]
    cell = h["cell_m"]
    x0, y0 = h["xs"][0] - cell / 2, h["ys"][0] - cell / 2
    rows, cols = len(h["values"]), len(h["values"][0])
    import numpy as np
    arr = np.ma.masked_invalid(np.array([[np.nan if v is None else v for v in row] for row in h["values"]], dtype=float))
    fig = Figure(figsize=(5.6, 4.2))
    ax = fig.add_subplot(111)
    patch = MplPolygon(poly, closed=True, facecolor="none", edgecolor="#17263a", linewidth=1.8, zorder=3)
    ax.add_patch(patch)
    im = ax.imshow(arr, extent=(x0, x0 + cols * cell, y0 + rows * cell, y0), origin="upper", cmap=_CMAP, vmin=h["min"], vmax=h["max"], interpolation="bilinear", zorder=2)
    clip = MplPolygon(poly, closed=True, transform=ax.transData)
    im.set_clip_path(clip)
    _style_axes(ax, poly)
    ax.scatter([l["x_m"] for l in result["lamps"]], [l["y_m"] for l in result["lamps"]], s=16, color="#e3a008", edgecolor="#3a2600", linewidth=0.5, zorder=4)
    cb = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.03)
    cb.set_label("lux pada bidang kerja", fontsize=7.5)
    cb.ax.tick_params(labelsize=7)
    if target_lux is not None and h["min"] <= target_lux <= h["max"]:
        cb.ax.axhline(target_lux, color="white", linewidth=2.4)
        cb.ax.axhline(target_lux, color="#17263a", linewidth=0.8)
    return _png(fig)


# ---------------------------------------------------------------------------------------------------------
# Tabel
# ---------------------------------------------------------------------------------------------------------
def _status_cell(item: dict, st) -> Table:
    fg, bg = {"lulus": (OK_FG, OK_BG), "gagal": (BAD_FG, BAD_BG)}.get(item["status"], (NA_FG, NA_BG))
    para = Paragraph(f'<font color="{fg.hexval().replace("0x", "#")}"><b>{escape(item["label"])}</b></font>', st["cell"])
    t = Table([[para]])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                           ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5)]))
    return t


def _grid(rows, widths, header=True, align_right_cols=(), zebra=True, repeat=1):
    t = Table(rows, colWidths=widths, repeatRows=repeat if header else 0)
    style = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
             ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), PAPER2), ("LINEBELOW", (0, 0), (-1, 0), 0.9, INK)]
    for c in align_right_cols:
        style.append(("ALIGN", (c, 0), (c, -1), "RIGHT"))
    t.setStyle(TableStyle(style))
    return t


def _facts(pairs, st, widths=(4.6 * cm, 4.1 * cm)):
    rows = [[_p(k, st["cell"]), _p(v, st["cellb"])] for k, v in pairs]
    t = Table(rows, colWidths=widths)
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
                           ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2)]))
    return t


# ---------------------------------------------------------------------------------------------------------
# Dokumen
# ---------------------------------------------------------------------------------------------------------
def build_pdf(design: dict, result: dict, tariff_info: dict | None = None, today: datetime.date | None = None) -> bytes:
    """Susun PDF dari `design` (masukan pengguna) dan `result` (keluaran analyze_design untuk desain itu)."""
    _register_fonts()
    st = _styles()
    today = today or datetime.date.today()
    room, lux, comp, energy = result["room"], result["lux"], result["compliance"], result["energy"]
    lamps, circuits = result["lamps"], result.get("circuits", [])
    circuit_of = {i: ci for ci, c in enumerate(circuits) for i in c.get("lamp_indices", [])}
    name = result.get("name") or design.get("name") or "Tanpa nama"
    W = A4[0] - 3.2 * cm

    def banner():
        t = Table([[Paragraph(escape(result.get("disclaimer") or DISCLAIMER), st["banner"])]], colWidths=[W])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), INK), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        return t

    story: list = [
        _p("Laporan desain pencahayaan", st["h1"]),
        _p(f"{name} · dibuat {_date_id(today)}", st["body"]),
        Spacer(1, 6), banner(), Spacer(1, 8),
    ]

    # ---- ringkasan: ruangan | hasil terang ----
    room_facts = _facts([
        ("Jenis ruangan", comp["room_name"] if comp else "Belum dipilih"),
        ("Standar", comp["standard_name"] if comp else "Belum dipilih"),
        ("Luas denah", f"{fmt(room['area_m2'], 2)} m²"),
        ("Tinggi plafon", f"{fmt(room['ceiling_height_m'], 2)} m"),
        ("Tinggi bidang kerja", f"{fmt(room['work_plane_height_m'], 2)} m"),
        ("Jarak lampu ke bidang kerja", f"{fmt(room['h_m'], 2)} m"),
        ("Jumlah titik sudut", str(len(room["polygon_m"]))),
    ], st)
    if lux:
        lux_block = [Paragraph(f'{escape(fmt(lux["avg"], 0))} <font size="10">lux rata-rata</font>', st["big"]), Spacer(1, 4),
                     _facts([("Terendah", f"{fmt(lux['min'], 0)} lux"), ("Tertinggi", f"{fmt(lux['max'], 0)} lux"),
                             ("Kemerataan U0 (informasi)", fmt(lux["u0"], 2))], st)]
    else:
        lux_block = [_p(f"Tidak dapat dinilai: {result.get('lux_reason', '')}", st["body"])]
    two = Table([[room_facts, lux_block]], colWidths=[W * 0.5, W * 0.5])
    two.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story += [_p("Ringkasan", st["h2"]), two]

    # ---- kepatuhan ----
    story.append(_p("Kepatuhan terhadap standar", st["h2"]))
    if comp:
        items = comp["items"]
        rows = [[_p(h, st["head"]) for h in ("Butir", "Hasil", "Batas", "Status", "Keterangan")]]
        for label, key, d, cmp_ in (("Lux rata-rata", "lux", 0, "≥"), ("Daya per luas", "lpd", 2, "≤"), ("CRI", "cri", 0, "≥")):
            it = items[key]
            val = "–" if it["value"] is None else f"{fmt(it['value'], d)} {it['unit']}".strip()
            if it["limit"] is None:
                lim = "–"
            else:
                lim = f"{cmp_} {fmt(it['limit'], d)}" + (f"–{fmt(it['limit_max'], 0)}" if it.get("limit_max") else "") + (f" {it['unit']}" if it["unit"] else "")
            rows.append([_p(label, st["cellb"]), _p(val, st["cell"]), _p(lim, st["cell"]), _status_cell(it, st), _p(it.get("reason") or it.get("note") or "", st["small"])])
        story.append(_grid(rows, [3.0 * cm, 2.9 * cm, 3.1 * cm, 3.0 * cm, W - 12.0 * cm]))
        ov = Table([[_p(f"{comp['standard_name']} · {comp['room_name']}:", st["cellb"]), _status_cell(comp["overall"], st)]], colWidths=[W - 4 * cm, 3.0 * cm], hAlign="LEFT")
        ov.setStyle(TableStyle([("ALIGN", (1, 0), (1, 0), "RIGHT"), ("TOPPADDING", (0, 0), (-1, -1), 5)]))
        story.append(ov)
    else:
        story.append(_p("Standar dan jenis ruangan belum dipilih, sehingga kepatuhan belum bisa dinilai.", st["body"]))

    # ---- gambar ----
    target = comp["items"]["lux"]["limit"] if comp else None
    plan, heat = Image(io.BytesIO(_plan_png(result, circuit_of))), None
    heat_png = _heat_png(result, target)
    figs = []
    for img_bytes_img, cap in ((plan, "Denah dan posisi lampu (nomor sama dengan tabel lampu)"),):
        ratio = img_bytes_img.imageHeight / img_bytes_img.imageWidth
        img_bytes_img.drawWidth, img_bytes_img.drawHeight = W * 0.48, W * 0.48 * ratio
        figs.append([img_bytes_img, _p(cap, st["small"])])
    if heat_png:
        heat = Image(io.BytesIO(heat_png))
        ratio = heat.imageHeight / heat.imageWidth
        heat.drawWidth, heat.drawHeight = W * 0.52, W * 0.52 * ratio
        cap = "Peta lux pada bidang kerja (heatmap)" + (f"; garis putih pada skala = target {fmt(target, 0)} lux" if target is not None and heat_png else "")
        figs.append([heat, _p(cap, st["small"])])
    story.append(_p("Denah dan peta lux", st["h2"]))
    ft = Table([[f[0] for f in figs], [f[1] for f in figs]], colWidths=[W * 0.48, W * 0.52][: len(figs)])
    ft.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 2)]))
    story.append(KeepTogether([ft]))

    # Diagram ini menunjukkan pilihan seri/paralel yang sama dengan pengaturan di layar.
    story.append(_p("Rangkaian kabel yang dipilih", st["h2"]))
    story.append(_p(result.get("wiring_description", "Lampu terhubung paralel."), st["body"]))
    wiring = Image(io.BytesIO(_wiring_png(result)))
    wiring_ratio = wiring.imageHeight / wiring.imageWidth
    wiring.drawWidth, wiring.drawHeight = W * 0.92, W * 0.92 * wiring_ratio
    story.append(wiring)
    if result.get("wiring_type") == "series":
        story.append(_p("Catatan: skema seri hanya ilustrasi. Perhitungan arus dan drop tegangan menganggap beban paralel; cek rancangan nyata dengan teknisi dan datasheet lampu.", st["small"]))

    # ---- daya dan biaya ----
    story.append(_p("Daya dan biaya listrik", st["h2"]))
    total_w = energy["total_watt"] if energy else (sum(l["watt"] for l in lamps) if lamps and all(l["watt"] is not None for l in lamps) else None)
    pairs = [("Jumlah lampu", str(len(lamps))), ("Daya total saat ini", "–" if total_w is None else f"{fmt(total_w, 1)} W")]
    if energy:
        pairs += [("Pemakaian", f"{fmt(energy['hours_per_day'], 0)} jam/hari × {fmt(energy['days_per_month'], 0)} hari/bulan"),
                  ("Tarif", f"{fmt(energy['rp_per_kwh'], 2)} Rp/kWh" + (f" · {energy['tariff_label']}" if energy.get("tariff_label") else " · diisi sendiri")),
                  ("Energi per bulan", f"{fmt(energy['kwh_month'], 1)} kWh"), ("Biaya per bulan", fmt_rp(energy["rp_month"])), ("Biaya per tahun", fmt_rp(energy["rp_year"]))]
        story.append(_facts(pairs, st, widths=(6.2 * cm, W - 6.2 * cm)))
        if energy.get("tariff_label"):
            story.append(_p(f"Tarif {energy['tariff_label']}, berlaku {energy['tariff_effective_from']} s.d. {energy['tariff_effective_to']}.", st["small"]))
    else:
        story.append(_facts(pairs, st, widths=(6.2 * cm, W - 6.2 * cm)))
        story.append(_p(f"Biaya tidak dapat dihitung: {result.get('energy_reason', '')}", st["body"]))

    # ---- jenis lampu (dikelompokkan) dan daftar lampu ----
    groups: dict[str, dict] = {}
    for l in lamps:
        g = groups.setdefault(l["catalog_id"], {"l": l, "n": 0})
        g["n"] += 1
    if groups:
        rows = [[_p("Kode", st["head"]), _p("Nama", st["head"])] + [_p(h, st["headr"]) for h in ("Jumlah", "W (nominal)", "lm (nominal)", "CRI")]]
        for cid, g in groups.items():
            l = g["l"]
            rows.append([_p(cid, st["cellb"]), _p(l["name"], st["cell"])] + [_p(v, st["cellr"]) for v in (g["n"], fmt(l["watt_nominal"], 0), fmt(l["lumen_nominal"], 0), fmt(l["cri"], 0))])
        story.append(KeepTogether([_p("Jenis lampu", st["h2"]), _grid(rows, [2.2 * cm, W - 12.6 * cm, 1.8 * cm, 2.6 * cm, 2.8 * cm, 1.4 * cm])]))
    else:
        story += [_p("Jenis lampu", st["h2"]), _p("Belum ada lampu.", st["body"])]

    story.append(_p("Daftar lampu", st["h2"]))
    if lamps:
        rows = [[_p("#", st["headr"]), _p("Kode", st["head"]), _p("x (m)", st["headr"]), _p("y (m)", st["headr"]), _p("Redup", st["head"]), _p("W", st["headr"]), _p("lm", st["headr"]), _p("Sirkuit", st["head"])]]
        for l in lamps:
            ci = circuit_of.get(l["index"])
            redup = f"{fmt(l['dim_level'] * 100, 0)}%" if l["dimmable"] else ("tidak bisa" if l["dimmable"] is False else "tidak diketahui")
            rows.append([_p(l["index"] + 1, st["cellr"]), _p(l["catalog_id"], st["cell"]), _p(fmt(l["x_m"], 2), st["cellr"]), _p(fmt(l["y_m"], 2), st["cellr"]), _p(redup, st["cell"]),
                         _p(fmt(l["watt"], 2), st["cellr"]), _p(fmt(l["lumen"], 0), st["cellr"]), _p("–" if ci is None else circuits[ci].get("id", ci + 1), st["cell"])])
        story.append(_grid(rows, [1.0 * cm, 3.2 * cm, 2.3 * cm, 2.3 * cm, 2.8 * cm, 1.9 * cm, 2.0 * cm, W - 15.5 * cm]))
    else:
        story.append(_p("Belum ada lampu.", st["body"]))

    # ---- sirkuit ----
    story.append(_p("Sirkuit dan drop tegangan (pandapower)", st["h2"]))
    if circuits:
        rows = [[_p("Sirkuit", st["head"]), _p("Lampu", st["head"]), _p("Daya (W)", st["headr"]), _p("Kabel", st["head"]), _p("Arus (A)", st["headr"]), _p("Drop (V)", st["headr"]), _p("Drop (%)", st["headr"]), _p("Batas", st["head"])]]
        for c in circuits:
            rows.append([_p(c.get("id", ""), st["cellb"]), _p(ranges(c.get("lamp_indices", [])) or "–", st["cell"]), _p(fmt(c["power_w"], 1), st["cellr"]), _p(f"{fmt(c['length_m'], 1)} m, {fmt(c['cross_section_mm2'], 1)} mm²", st["cell"]),
                         _p(fmt(c["current_a"], 2), st["cellr"]), _p(fmt(c["drop_v"], 2), st["cellr"]), _p(fmt(c["drop_percent"], 2), st["cellr"]),
                         _p(f"Melebihi {fmt(c['max_drop_percent'], 1)}%" if c["exceeds_limit"] else f"Di bawah {fmt(c['max_drop_percent'], 1)}%", st["cellb" if c["exceeds_limit"] else "cell"])])
        story.append(_grid(rows, [1.5 * cm, W - 15.4 * cm, 1.9 * cm, 3.4 * cm, 1.8 * cm, 1.8 * cm, 1.8 * cm, 3.2 * cm]))
        ver = circuits[0].get("pandapower_version")
        story.append(_p(f"Dihitung dengan pandapower {ver}. Data kabel dan batas drop tegangan adalah asumsi (lihat daftar asumsi).", st["small"]))
    else:
        story.append(_p("Belum ada sirkuit.", st["body"]))

    # ---- peringatan, asumsi, sumber ----
    if result.get("warnings"):
        story.append(_p("Peringatan", st["h2"]))
        for w in result["warnings"]:
            story.append(Paragraph("• " + escape(w), st["body"]))
    story.append(_p("Asumsi yang dipakai", st["h2"]))
    for a in result["assumptions"]:
        story.append(Paragraph(f"<b>{escape(a['label'])}</b>: {escape(id_decimal(a['value']))}<br/><font size=\"7.4\" color=\"#4a5a6c\">{escape(id_decimal(a['note']))}</font>", st["body"]))
        story.append(Spacer(1, 2.5))

    story.append(_p("Sumber data", st["h2"]))
    if comp:
        story.append(_p(f"{comp['standard_name']}: {comp['source_note']}", st["small"]))
        for u in comp.get("source_urls", []):
            story.append(_p(u, st["small"]))
    if tariff_info:
        story.append(_p(f"Tarif PLN: {tariff_info.get('period')} (berlaku {tariff_info.get('effective_from')} s.d. {tariff_info.get('effective_to')}). {tariff_info.get('source_note')} {tariff_info.get('source_url')}", st["small"]))
    story += [Spacer(1, 10), banner()]

    def footer(canv, doc):
        canv.saveState()
        canv.setFont("DejaVu", 7.2)
        canv.setFillColor(SOFT)
        canv.drawString(1.6 * cm, 1.0 * cm, f"{DISCLAIMER} · Planner Pencahayaan SNI · {name}")
        canv.drawRightString(A4[0] - 1.6 * cm, 1.0 * cm, f"Halaman {doc.page}")
        canv.setStrokeColor(AMBER)
        canv.setLineWidth(1.4)
        canv.line(1.6 * cm, A4[1] - 1.1 * cm, A4[0] - 1.6 * cm, A4[1] - 1.1 * cm)
        canv.restoreState()

    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.5 * cm, bottomMargin=1.6 * cm,
                            title=f"Laporan pencahayaan: {name}", author="Planner Pencahayaan SNI", subject=DISCLAIMER)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
