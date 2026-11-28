// Format angka gaya Indonesia (koma desimal, titik ribuan).
const nf = (d) => new Intl.NumberFormat('id-ID', { minimumFractionDigits: d, maximumFractionDigits: d });
const cache = {};
export function fmt(v, d = 0) {
  if (v === null || v === undefined || Number.isNaN(v)) return '–';
  return (cache[d] ||= nf(d)).format(v);
}
export const fmtRp = (v) => (v === null || v === undefined ? '–' : `Rp ${fmt(v, 0)}`);
export const NA = 'Tidak tersedia';

/** Koma desimal pada teks bebas dari backend ("0.8" menjadi "0,8"). Aturan yang sama dipakai di pdf.py. */
export const idDecimal = (t) => String(t).replace(/(?<=\d)\.(?=\d)/g, ',');
