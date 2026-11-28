// Utilitas geometri sisi layar. Semua angka hasil (luas, lux, daya) tetap dihitung backend;
// di sini hanya untuk menggambar, menjepit posisi, dan menolak lampu di luar denah sebelum dikirim.

export const snap = (v, step = 0.05) => Math.round(v / step) * step;
export const round2 = (v) => Math.round(v * 100) / 100;

/** Titik di dalam poligon (ray casting). Titik tepat di sisi dianggap di dalam, sama seperti backend. */
export function pointInPolygon(x, y, poly) {
  const n = poly.length;
  if (n < 3) return false;
  let inside = false;
  for (let i = 0, j = n - 1; i < n; j = i++) {
    const [xi, yi] = poly[i];
    const [xj, yj] = poly[j];
    const cross = (xj - xi) * (y - yi) - (yj - yi) * (x - xi);
    if (Math.abs(cross) < 1e-9 && x >= Math.min(xi, xj) - 1e-9 && x <= Math.max(xi, xj) + 1e-9 &&
        y >= Math.min(yi, yj) - 1e-9 && y <= Math.max(yi, yj) + 1e-9) return true;
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

export function bboxOf(points) {
  if (!points.length) return null;
  const xs = points.map((p) => p[0]);
  const ys = points.map((p) => p[1]);
  return { minX: Math.min(...xs), maxX: Math.max(...xs), minY: Math.min(...ys), maxY: Math.max(...ys) };
}

/** Titik di dalam denah untuk penempatan awal: tengah kotak pembatas, bila di luar (bentuk L) cari titik terdekat di dalam. */
export function interiorPoint(poly) {
  const b = bboxOf(poly);
  if (!b) return null;
  const cx = (b.minX + b.maxX) / 2;
  const cy = (b.minY + b.maxY) / 2;
  if (pointInPolygon(cx, cy, poly)) return [round2(cx), round2(cy)];
  let best = null;
  const steps = 40;
  for (let i = 0; i <= steps; i++) {
    for (let j = 0; j <= steps; j++) {
      const x = b.minX + ((b.maxX - b.minX) * i) / steps;
      const y = b.minY + ((b.maxY - b.minY) * j) / steps;
      if (!pointInPolygon(x, y, poly)) continue;
      const d = (x - cx) ** 2 + (y - cy) ** 2;
      if (!best || d < best.d) best = { x, y, d };
    }
  }
  return best ? [round2(best.x), round2(best.y)] : null;
}

/** Proyeksi titik ke sisi terdekat: dipakai untuk menyisipkan titik sudut lewat klik ganda pada sisi. */
export function nearestOnSegment(p, a, b) {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const len2 = dx * dx + dy * dy || 1;
  const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / len2));
  return [a[0] + t * dx, a[1] + t * dy];
}

export function slugify(name) {
  const s = (name || '')
    .normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 64).replace(/-+$/g, '');
  return s || 'desain';
}

/** Nomor lampu (indeks 0) sebagai rentang bernomor 1: [0..19] menjadi "1–20"; run kurang dari 3 ditulis satu per satu.
 *  Aturan yang sama dipakai pdf.py supaya tabel sirkuit di layar dan di PDF identik. */
export function rangeLabel(indices) {
  const nums = [...indices].map((i) => i + 1).sort((a, b) => a - b);
  const out = [];
  for (let i = 0; i < nums.length;) {
    let j = i;
    while (j + 1 < nums.length && nums[j + 1] === nums[j] + 1) j += 1;
    if (j - i >= 2) out.push(`${nums[i]}–${nums[j]}`);
    else for (let k = i; k <= j; k++) out.push(String(nums[k]));
    i = j + 1;
  }
  return out.join(', ');
}
