import NumInput from './NumInput';
import { fmt } from '../format';

function Row({ label, value, unit, missing, children }) {
  return (
    <div className="std-row">
      <dt>{label}</dt>
      <dd>{missing ? <span className="na">Nilai belum tersedia di standar ini</span> : <>{value} {unit}</>}{children}</dd>
    </div>
  );
}

export default function StandardPanel({ standards, design, roomStd, manualTarget, onManualTarget, onStandard, onType }) {
  const std = standards.find((s) => s.id === design.standard_id);
  const others = standards.filter((s) => s.id !== design.standard_id);
  const rooms = standards[0]?.rooms ?? [];
  const missingLux = roomStd && roomStd.lux_min === null;
  const anyMissing = roomStd && (roomStd.lux_min === null || roomStd.lpd_max_w_m2 === null || roomStd.cri_min === null);

  return (
    <div className="fields">
      <label>Standar
        <select value={design.standard_id ?? ''} onChange={(e) => onStandard(e.target.value)}>
          {standards.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
      </label>
      <label>Jenis ruangan
        <select value={design.room.type_id ?? ''} onChange={(e) => onType(e.target.value || null)}>
          <option value="">Pilih jenis ruangan…</option>
          {rooms.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
        </select>
      </label>

      {roomStd && (
        <dl className="std">
          <Row label="Lux minimum" missing={roomStd.lux_min === null}
            value={roomStd.lux_max !== null ? `${fmt(roomStd.lux_min, 0)}–${fmt(roomStd.lux_max, 0)}` : fmt(roomStd.lux_min, 0)} unit="lux" />
          <Row label="Daya maksimum per luas" missing={roomStd.lpd_max_w_m2 === null} value={fmt(roomStd.lpd_max_w_m2, 2)} unit="W/m²" />
          <Row label="CRI minimum" missing={roomStd.cri_min === null} value={fmt(roomStd.cri_min, 0)} unit="" />
        </dl>
      )}
      {roomStd?.lux_max !== null && roomStd?.lux_max !== undefined && roomStd.lux_min !== null && (
        <p className="help">Standar ini memberi rentang. Batas bawah yang dinilai; batas atas hanya rekomendasi.</p>
      )}
      {anyMissing && (
        <div className="notice-inline" role="note">
          <p>{std?.name} tidak punya semua nilai untuk {roomStd.name}. Butir yang kosong ditampilkan sebagai “Tidak dapat dinilai”, tidak ditebak.</p>
          {others.map((s) => (
            <button key={s.id} type="button" className="btn" onClick={() => onStandard(s.id)}>Pindah ke {s.name}</button>
          ))}
        </div>
      )}
      {missingLux && (
        <label>Target lux manual (untuk saran otomatis)
          <NumInput label="Target lux manual" value={manualTarget} onCommit={onManualTarget} min={1} unit="lux" />
        </label>
      )}
      <p className="help">
        <b>Lux</b>: seberapa terang cahaya jatuh di meja kerja. <b>W/m²</b>: daya lampu terpasang dibagi luas ruangan. <b>CRI</b>: seberapa wajar warna benda tampak di bawah lampu.
      </p>
      {std && (
        <p className="source">
          Sumber nilai: {std.source_note}
          {std.source_urls.map((u, i) => <a key={u} href={u} target="_blank" rel="noopener noreferrer"> [{i + 1}]</a>)}
        </p>
      )}
    </div>
  );
}
