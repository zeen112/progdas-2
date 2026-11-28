import NumInput from './NumInput';
import { pointInPolygon } from '../geometry';
import { fmt } from '../format';

export default function LampsPanel({ lamps, analysis, catalog, selected, onSelect, onMove, onDim, onDimAll, onRemove, onClear, poly, notify }) {
  const dimmable = lamps.filter((l) => catalog[l.catalog_id]?.dimmable === true);
  const dimmableCount = dimmable.length;
  // Nilai penggeser berasal dari lampu sebenarnya, bukan dari ingatan penggeser itu sendiri.
  const uniform = dimmable.length > 0 && dimmable.every((l) => l.dim_level === dimmable[0].dim_level);
  const allLevel = uniform ? Math.round(dimmable[0].dim_level * 100) : 100;

  if (!lamps.length) return <p className="help">Belum ada lampu. Seret lampu dari katalog ke denah, atau pakai Saran otomatis.</p>;

  const setPos = (i, axis, v) => {
    const l = lamps[i];
    const x = axis === 0 ? v : l.x_m;
    const y = axis === 1 ? v : l.y_m;
    if (!pointInPolygon(x, y, poly)) { notify(`Lampu ${i + 1} di posisi (${fmt(x, 2)}; ${fmt(y, 2)}) m berada di luar denah dan ditolak.`); return; }
    onMove(i, x, y);
  };

  return (
    <div className="fields">
      <div className="dim-all">
        <label>Redupkan semua lampu yang bisa diredupkan
          <input type="range" min={10} max={100} step={5} value={allLevel} disabled={dimmableCount === 0}
            onChange={(e) => onDimAll(Number(e.target.value) / 100)} aria-label="Level redup semua lampu" />
        </label>
        <output>{dimmableCount > 0 && !uniform ? 'beragam' : `${allLevel}%`}</output>
      </div>
      {dimmableCount > 0 && !uniform && (
        <div className="btn-row"><button type="button" className="btn small" onClick={() => onDimAll(1)}>Kembalikan semua ke 100%</button></div>
      )}
      <p className="help">
        {dimmableCount === 0
          ? 'Tidak ada lampu terpasang yang bisa diredupkan. Lampu tanpa data redup tidak diubah.'
          : `${dimmableCount} dari ${lamps.length} lampu bisa diredupkan; lainnya tetap 100%.`}
        {' '}Daya turun lebih kecil dari cahaya karena driver punya daya minimum (asumsi f).
      </p>

      <div className="lamp-list" role="region" aria-label="Lampu terpasang" tabIndex={0}>
        <table className="mini">
          <thead><tr><th>#</th><th>Lampu</th><th>x (m)</th><th>y (m)</th><th>Redup</th><th>W</th><th><span className="sr">Hapus</span></th></tr></thead>
          <tbody>
            {lamps.map((l, i) => {
              const c = catalog[l.catalog_id];
              const can = c?.dimmable === true;
              const eff = analysis?.lamps?.[i];
              return (
                <tr key={i} className={selected === i ? 'sel' : ''} onClick={() => onSelect(i)}>
                  <td>{i + 1}</td><td>{l.catalog_id}</td>
                  <td><NumInput label={`x lampu ${i + 1}`} value={l.x_m} onCommit={(v) => setPos(i, 0, v)} /></td>
                  <td><NumInput label={`y lampu ${i + 1}`} value={l.y_m} onCommit={(v) => setPos(i, 1, v)} /></td>
                  <td>
                    {can
                      ? <span className="dimcell"><input type="range" min={10} max={100} step={5} value={Math.round(l.dim_level * 100)} aria-label={`Level redup lampu ${i + 1}`}
                          onChange={(e) => onDim(i, Number(e.target.value) / 100)} /><output>{Math.round(l.dim_level * 100)}%</output></span>
                      : <span className="na">{c?.dimmable === false ? 'tidak bisa' : 'tidak diketahui'}</span>}
                  </td>
                  <td>{eff?.watt != null ? fmt(eff.watt, 2) : '–'}</td>
                  <td><button type="button" className="icon" aria-label={`Hapus lampu ${i + 1}`} onClick={(e) => { e.stopPropagation(); onRemove(i); }}>×</button></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="btn-row"><button type="button" className="btn" onClick={onClear}>Hapus semua lampu</button></div>
    </div>
  );
}
