import { useEffect, useState } from 'react';
import NumInput from './NumInput';
import { fmt } from '../format';
import { bboxOf, round2 } from '../geometry';

export default function RoomPanel({ design, analysis, onRoom, onPolygon, onRect, notify }) {
  const [len, setLen] = useState(10);
  const [wid, setWid] = useState(8);
  const room = design.room;
  const poly = room.polygon_m;
  const heightBad = room.ceiling_height_m !== null && room.work_plane_height_m !== null && room.ceiling_height_m <= room.work_plane_height_m;

  // Ukuran di sini selalu mengikuti denah, termasuk denah yang digambar atau dibuka dari berkas.
  useEffect(() => {
    if (poly.length < 3) return;
    const box = bboxOf(poly);
    setLen(round2(box.maxX - box.minX));
    setWid(round2(box.maxY - box.minY));
  }, [poly]);

  const setVertex = (i, axis, v) => onPolygon(poly.map((p, k) => (k === i ? (axis === 0 ? [v, p[1]] : [p[0], v]) : p)));
  const removeVertex = (i) => {
    if (poly.length <= 3) { notify('Denah minimal punya 3 titik sudut.'); return; }
    onPolygon(poly.filter((_, k) => k !== i));
  };

  return (
    <div className="fields">
      <div className="rect-row">
        <label>Panjang<NumInput label="Panjang ruangan" value={len} onCommit={setLen} min={0.1} unit="m" /></label>
        <label>Lebar<NumInput label="Lebar ruangan" value={wid} onCommit={setWid} min={0.1} unit="m" /></label>
        <button type="button" className="btn" onClick={() => onRect(len, wid)}>Buat persegi panjang</button>
      </div>
      <p className="help">Atau gambar bentuk bebas langsung di denah. Klik dua kali pada sisi untuk menambah titik sudut.</p>

      <div className="two">
        <label>Tinggi plafon<NumInput label="Tinggi plafon" value={room.ceiling_height_m} onCommit={(v) => onRoom({ ceiling_height_m: v })} min={0.1} unit="m" /></label>
        <label>Tinggi bidang kerja<NumInput label="Tinggi bidang kerja" value={room.work_plane_height_m} onCommit={(v) => onRoom({ work_plane_height_m: v })} min={0} unit="m" /></label>
      </div>
      {heightBad && <p className="field-error" role="alert">Tinggi plafon harus lebih besar dari tinggi bidang kerja.</p>}
      <p className="help">Bidang kerja adalah tinggi meja tempat terang diukur. Bawaan 0,75 m.</p>

      <dl className="facts">
        <div><dt>Luas denah</dt><dd>{analysis ? `${fmt(analysis.room.area_m2, 2)} m²` : '–'}</dd></div>
        <div><dt>Jarak lampu ke bidang kerja</dt><dd>{analysis ? `${fmt(analysis.room.h_m, 2)} m` : '–'}</dd></div>
      </dl>

      {poly.length >= 3 && (
        <details className="vertices">
          <summary>Titik sudut ({poly.length})</summary>
          <table className="mini">
            <thead><tr><th>#</th><th>x (m)</th><th>y (m)</th><th><span className="sr">Hapus</span></th></tr></thead>
            <tbody>
              {poly.map((p, i) => (
                <tr key={i}>
                  <td>{i + 1}</td>
                  <td><NumInput label={`x titik ${i + 1}`} value={p[0]} onCommit={(v) => setVertex(i, 0, v)} /></td>
                  <td><NumInput label={`y titik ${i + 1}`} value={p[1]} onCommit={(v) => setVertex(i, 1, v)} /></td>
                  <td><button type="button" className="icon" aria-label={`Hapus titik ${i + 1}`} onClick={() => removeVertex(i)}>×</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </div>
  );
}
