// Skala warna dan bitmap heatmap, dipakai denah interaktif dan halaman ringkasan.
// Skala yang sama dipakai pdf.py supaya warna di layar dan di PDF terbaca sama.
const RAMP = [
  [0, [28, 27, 77]], [0.2, [42, 75, 160]], [0.42, [31, 138, 156]],
  [0.62, [124, 196, 122]], [0.82, [242, 209, 92]], [1, [255, 246, 214]],
];

export function rampRGB(t) {
  const x = Math.max(0, Math.min(1, t));
  for (let i = 1; i < RAMP.length; i++) {
    if (x <= RAMP[i][0]) {
      const [t0, c0] = RAMP[i - 1];
      const [t1, c1] = RAMP[i];
      const f = (x - t0) / (t1 - t0);
      return c0.map((v, k) => Math.round(v + (c1[k] - v) * f));
    }
  }
  return RAMP[RAMP.length - 1][1];
}

export const RAMP_CSS = `linear-gradient(90deg, ${RAMP.map(([t, c]) => `rgb(${c.join(',')}) ${t * 100}%`).join(', ')})`;

/** Bitmap heatmap (1 piksel per sel) lewat kanvas 2D, beserta posisinya dalam meter. null bila kanvas tidak tersedia. */
export function makeHeatImage(h) {
  if (!h) return null;
  const rows = h.values.length;
  const cols = rows ? h.values[0].length : 0;
  if (!rows || !cols) return null;
  const cv = document.createElement('canvas');
  cv.width = cols;
  cv.height = rows;
  const ctx = cv.getContext('2d');
  if (!ctx) return null;
  const img = ctx.createImageData(cols, rows);
  const span = h.max - h.min || 1;
  h.values.forEach((row, r) => row.forEach((v, c) => {
    const o = (r * cols + c) * 4;
    if (v === null) { img.data[o + 3] = 0; return; }
    const [R, G, B] = rampRGB((v - h.min) / span);
    img.data[o] = R; img.data[o + 1] = G; img.data[o + 2] = B; img.data[o + 3] = 238;
  }));
  ctx.putImageData(img, 0, 0);
  return { url: cv.toDataURL(), x: h.xs[0] - h.cell_m / 2, y: h.ys[0] - h.cell_m / 2, w: cols * h.cell_m, h: rows * h.cell_m, min: h.min, max: h.max };
}
