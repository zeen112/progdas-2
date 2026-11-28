import { fmt, fmtRp, idDecimal } from '../format';

const SYM = { lulus: '✓', gagal: '✕', tidak_dapat_dinilai: '?' };

export function Status({ item }) {
  return <span className={`status ${item.status}`}><b aria-hidden="true">{SYM[item.status]}</b> {item.label}</span>;
}

function Check({ name, item, d = 0, cmp }) {
  return (
    <tr>
      <th scope="row">{name}</th>
      <td className="num">{item.value === null || item.value === undefined ? '–' : `${fmt(item.value, d)} ${item.unit}`}</td>
      <td className="num">{item.limit === null ? '–' : `${cmp} ${fmt(item.limit, d)}${item.limit_max ? `–${fmt(item.limit_max, 0)}` : ''} ${item.unit}`}</td>
      <td><Status item={item} />{(item.reason || item.note) && <small>{item.reason || item.note}</small>}</td>
    </tr>
  );
}

export default function ResultsPanel({ analysis, error, busy }) {
  if (error) return <div className="block"><h2>Hasil</h2><p className="field-error" role="alert">{error}</p></div>;
  if (!analysis) return <div className="block"><h2>Hasil</h2><p className="help">Gambar denah untuk melihat hasil perhitungan.</p></div>;
  const { lux, compliance, energy } = analysis;
  const items = compliance?.items;

  return (
    <div className={`results ${busy ? 'busy' : ''}`}>
      <div className="block lux-hero">
        <h2>Terang rata-rata</h2>
        {lux ? (
          <>
            <p className="big" aria-label={`Lux rata-rata ${fmt(lux.avg, 0)}`}><span>{fmt(lux.avg, 0)}</span> lux</p>
            <dl className="facts row">
              <div><dt>Terendah</dt><dd>{fmt(lux.min, 0)}</dd></div>
              <div><dt>Tertinggi</dt><dd>{fmt(lux.max, 0)}</dd></div>
              <div><dt title="Kemerataan: lux terendah dibagi rata-rata. Hanya informasi, tidak dinilai.">Kemerataan U0</dt><dd>{fmt(lux.u0, 2)}</dd></div>
            </dl>
          </>
        ) : <p className="na-line">Tidak dapat dinilai: {analysis.lux_reason}</p>}
      </div>

      <div className="block">
        <h2>Kepatuhan SNI</h2>
        {compliance ? (
          <>
            <p className="overall">{compliance.standard_name} · {compliance.room_name}: <Status item={compliance.overall} /></p>
            <table className="checks">
              <thead><tr><th>Butir</th><th>Hasil</th><th>Batas</th><th>Status</th></tr></thead>
              <tbody>
                <Check name="Lux rata-rata" item={items.lux} d={0} cmp="≥" />
                <Check name="Daya per luas" item={items.lpd} d={2} cmp="≤" />
                <Check name="CRI" item={items.cri} d={0} cmp="≥" />
              </tbody>
            </table>
          </>
        ) : <p className="help">Pilih standar dan jenis ruangan untuk menilai kepatuhan.</p>}
      </div>

      <div className="block">
        <h2>Daya dan biaya</h2>
        <dl className="facts">
          <div><dt>Jumlah lampu</dt><dd>{analysis.lamps.length}</dd></div>
          <div><dt>Daya total saat ini</dt><dd>{energy ? `${fmt(energy.total_watt, 1)} W` : analysis.lamps.every((l) => l.watt !== null) && analysis.lamps.length ? `${fmt(analysis.lamps.reduce((s, l) => s + l.watt, 0), 1)} W` : '–'}</dd></div>
          {energy ? (
            <>
              <div><dt>Energi per bulan</dt><dd>{fmt(energy.kwh_month, 1)} kWh</dd></div>
              <div><dt>Biaya per bulan</dt><dd className="strong">{fmtRp(energy.rp_month)}</dd></div>
              <div><dt>Biaya per tahun</dt><dd>{fmtRp(energy.rp_year)}</dd></div>
            </>
          ) : null}
        </dl>
        {!energy && <p className="na-line">Biaya tidak dapat dihitung: {analysis.energy_reason}</p>}
        {energy?.tariff_label && <p className="help">Tarif {energy.tariff_label}, berlaku {energy.tariff_effective_from} s.d. {energy.tariff_effective_to}.</p>}
      </div>

      <div className="block">
        <h2>Susunan kabel lampu</h2>
        <p className="help">{analysis.wiring_description}</p>
        {analysis.wiring_type === 'series' && <p className="help">Catatan: angka drop tegangan tetap dihitung dengan model paralel, jadi skema seri ini hanya gambaran sambungan.</p>}
      </div>

      {analysis.warnings.length > 0 && (
        <div className="block warnings">
          <h2>Peringatan</h2>
          <ul>{analysis.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>
        </div>
      )}

      <div className="block">
        <h2>Asumsi yang dipakai</h2>
        <ul className="assumptions">
          {analysis.assumptions.map((a) => (
            <li key={a.key}><b>{a.label}</b>: {idDecimal(a.value)}<small>{idDecimal(a.note)}</small></li>
          ))}
        </ul>
      </div>

      <p className="disclaimer">{analysis.disclaimer}</p>
    </div>
  );
}
