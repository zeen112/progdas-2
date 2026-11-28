import { useEffect, useState } from 'react';
import { api } from '../api';
import { fmt, NA } from '../format';

const num = (s) => (s === '' ? '' : String(s).replace(',', '.'));
const cell = (v, d = 0) => (v === null || v === undefined ? <span className="na" title="Tidak ada di sumber data">–</span> : fmt(v, d));

export default function CatalogPanel({ selectedId, onSelect, onAdd, onSuggest, suggesting, suggestionIds, onSuggestionTypes,
  roomStd, refreshKey, onCatalogChanged, canPlace, notify }) {
  const [f, setF] = useState({ q: '', watt_min: '', watt_max: '', cct_min: '', cct_max: '', dimmable: '' });
  const [rows, setRows] = useState([]);
  const [err, setErr] = useState('');
  const [importMsg, setImportMsg] = useState(null);

  useEffect(() => {
    const t = setTimeout(async () => {
      try {
        const r = await api.lamps({ q: f.q, watt_min: num(f.watt_min), watt_max: num(f.watt_max), cct_min: num(f.cct_min), cct_max: num(f.cct_max), dimmable: f.dimmable });
        setRows(r.lamps);
        setErr('');
      } catch (e) {
        setErr(e.message);
      }
    }, 150);
    return () => clearTimeout(t);
  }, [f, refreshKey]);

  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const sel = rows.find((r) => r.id === selectedId);

  const doImport = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    try {
      const r = await api.importLamps(file);
      setImportMsg(r);
      onCatalogChanged();
    } catch (ex) {
      setImportMsg({ message: ex.message, rejected: [], added: [] });
    }
  };

  return (
    <div className="fields">
      <div className="filters">
        <label className="grow">Cari<input type="search" value={f.q} onChange={set('q')} placeholder="nama, id, atau tipe" /></label>
        <label>Watt min<input inputMode="decimal" value={f.watt_min} onChange={set('watt_min')} /></label>
        <label>Watt maks<input inputMode="decimal" value={f.watt_max} onChange={set('watt_max')} /></label>
        <label>Suhu warna min (K)<input inputMode="numeric" value={f.cct_min} onChange={set('cct_min')} /></label>
        <label>Suhu warna maks (K)<input inputMode="numeric" value={f.cct_max} onChange={set('cct_max')} /></label>
        <label>Redup
          <select value={f.dimmable} onChange={set('dimmable')}>
            <option value="">Semua</option><option value="true">Bisa diredupkan</option><option value="false">Tidak bisa</option>
          </select>
        </label>
      </div>
      {err && <p className="field-error" role="alert">{err}</p>}

      <div className="table-wrap" role="region" aria-label="Katalog lampu" tabIndex={0}>
        <table className="catalog">
          <thead><tr><th>Lampu</th><th>Saran</th><th>W</th><th>lm</th><th>K</th><th>CRI</th><th>Sudut</th><th>Redup</th></tr></thead>
          <tbody>
            {rows.map((l) => {
              const lowCri = roomStd?.cri_min != null && l.cri !== null && l.cri < roomStd.cri_min;
              return (
                <tr key={l.id} draggable aria-selected={selectedId === l.id} className={selectedId === l.id ? 'sel' : ''}
                  onDragStart={(e) => {
                    e.dataTransfer.setData('text/lamp-id', l.id);
                    e.dataTransfer.effectAllowed = 'copy';
                    const blankPreview = document.createElement('canvas');
                    blankPreview.width = blankPreview.height = 1;
                    e.dataTransfer.setDragImage(blankPreview, 0, 0);
                    onSelect(l.id);
                  }}
                  onClick={() => onSelect(l.id)}>
                  <td><button type="button" className="rowbtn" onClick={() => onSelect(l.id)}><b>{l.id}</b><small>{l.name}</small></button>
                    {lowCri && <span className="badge warn" title={`CRI ${l.cri} di bawah minimum ${roomStd.cri_min} untuk ruangan ini`}>CRI di bawah minimum</span>}</td>
                  <td><input type="checkbox" checked={suggestionIds.includes(l.id)} aria-label={`Gunakan ${l.id} pada saran otomatis`}
                    onClick={(e) => e.stopPropagation()} onChange={(e) => onSuggestionTypes(l.id, e.target.checked)} /></td>
                  <td>{cell(l.watt)}</td><td>{cell(l.lumen)}</td>
                  <td>{l.cct_k ?? <span className="na">–</span>}</td>
                  <td>{cell(l.cri)}</td><td>{l.beam_deg === null ? <span className="na" title="Kosong di katalog; dihitung dengan sudut bawaan sebagai asumsi">–</span> : `${fmt(l.beam_deg)}°`}</td>
                  <td>{l.dimmable === null ? <span className="na" title="Tidak diketahui">?</span> : l.dimmable ? 'Ya' : 'Tidak'}</td>
                </tr>
              );
            })}
            {rows.length === 0 && <tr><td colSpan={8} className="na">Tidak ada lampu yang cocok dengan filter.</td></tr>}
          </tbody>
        </table>
      </div>
      <p className="help">Centang satu atau beberapa tipe untuk dipakai di saran. Kalau tidak ada yang dicentang, saran memakai lampu yang sedang dipilih. Seret baris ke denah untuk menambah satu lampu; “–” berarti datanya tidak tersedia.</p>

      {sel && (
        <dl className="lamp-detail">
          <div><dt>Terpilih</dt><dd>{sel.name}</dd></div>
          <div><dt>Suhu warna</dt><dd>{sel.cct_k ? `${sel.cct_k} K` : NA}</dd></div>
          <div><dt>Umur</dt><dd>{sel.life_hours ? `${sel.life_hours} jam` : NA}</dd></div>
          {sel.notes && <div><dt>Catatan</dt><dd>{sel.notes}</dd></div>}
          {sel.source_url && <div><dt>Sumber</dt><dd><a href={sel.source_url} target="_blank" rel="noopener noreferrer">tautan datasheet / artikel</a></dd></div>}
        </dl>
      )}

      <div className="btn-row">
        <button type="button" className="btn" disabled={!selectedId || !canPlace} onClick={() => onAdd(selectedId)}>Tambah ke denah</button>
        <button type="button" className="btn primary" disabled={(!suggestionIds.length && !selectedId) || !canPlace || suggesting} onClick={onSuggest}>{suggesting ? 'Menghitung…' : 'Saran otomatis'}</button>
      </div>
      {!canPlace && <p className="help">Gambar denah dulu supaya lampu bisa ditempatkan.</p>}

      <label className="file">Impor katalog CSV
        <input type="file" accept=".csv,text/csv" onChange={doImport} />
      </label>
      {importMsg && (
        <div className="notice-inline" role="status">
          <p>{importMsg.message}</p>
          {importMsg.rejected?.length > 0 && (
            <ul>{importMsg.rejected.map((r, i) => <li key={i}>{r.line ? `Baris ${r.line}` : 'Berkas'}{r.id ? ` (${r.id})` : ''}: {r.message}</li>)}</ul>
          )}
        </div>
      )}
    </div>
  );
}
