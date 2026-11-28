import { useMemo } from 'react';
import { Status } from './ResultsPanel';
import { fmt, fmtRp, idDecimal } from '../format';
import { bboxOf, rangeLabel } from '../geometry';
import { makeHeatImage } from '../heat';

/** Denah mini hanya-baca: bitmap heatmap + garis denah + titik lampu. */
function MiniPlan({ analysis }) {
  const poly = analysis.room.polygon_m;
  const heat = useMemo(() => makeHeatImage(analysis.heatmap), [analysis.heatmap]);
  const b = bboxOf(poly);
  const pad = Math.max(b.maxX - b.minX, b.maxY - b.minY) * 0.06;
  const w = b.maxX - b.minX + pad * 2;
  const h = b.maxY - b.minY + pad * 2;
  const u = Math.max(w, h) / 100;
  const path = `M ${poly.map((p) => p.join(' ')).join(' L ')} Z`;
  return (
    <svg className="miniplan" viewBox={`${b.minX - pad} ${b.minY - pad} ${w} ${h}`} role="img" aria-label="Denah dan peta lux" style={{ aspectRatio: `${w} / ${h}` }}>
      <defs><clipPath id="sum-clip"><path d={path} /></clipPath></defs>
      {heat && <image href={heat.url} x={heat.x} y={heat.y} width={heat.w} height={heat.h} preserveAspectRatio="none" clipPath="url(#sum-clip)" />}
      <path d={path} fill="none" stroke="#17263a" strokeWidth={2.2} vectorEffect="non-scaling-stroke" />
      {analysis.lamps.map((l) => <circle key={l.index} cx={l.x_m} cy={l.y_m} r={u * 1.1} fill="#e3a008" stroke="#3a2600" strokeWidth={1} vectorEffect="non-scaling-stroke" />)}
    </svg>
  );
}

function Fact({ label, children, pdf }) {
  return <div><dt>{label}</dt><dd data-pdf={pdf}>{children}</dd></div>;
}

export default function SummaryPage({ name, analysis, error, onBack, onPdf, pdfBusy }) {
  if (!analysis) {
    return (
      <section className="summary">
        <h2>Ringkasan desain</h2>
        <p className={error ? 'field-error' : 'help'} role={error ? 'alert' : undefined}>{error || 'Gambar denah dulu untuk melihat ringkasan.'}</p>
        <button type="button" className="btn" onClick={onBack}>Kembali ke perancangan</button>
      </section>
    );
  }
  const { room, lux, compliance: comp, energy, lamps, circuits } = analysis;
  const today = new Date().toLocaleDateString('id-ID', { day: 'numeric', month: 'long', year: 'numeric' });
  const groups = Object.values(lamps.reduce((acc, l) => {
    (acc[l.catalog_id] ||= { l, n: 0 }).n += 1;
    return acc;
  }, {}));
  const totalW = energy ? energy.total_watt : lamps.length && lamps.every((l) => l.watt !== null) ? lamps.reduce((s, l) => s + l.watt, 0) : null;

  const rowsDef = comp && [
    ['Lux rata-rata', comp.items.lux, 0, '≥'],
    ['Daya per luas', comp.items.lpd, 2, '≤'],
    ['CRI', comp.items.cri, 0, '≥'],
  ];

  return (
    <section className="summary" aria-label="Ringkasan desain">
      <div className="sum-head">
        <div>
          <h2>{name || 'Tanpa nama'}</h2>
          <p className="help">Ringkasan desain pencahayaan · {today}</p>
        </div>
        <div className="btn-row">
          <button type="button" className="btn" onClick={onBack}>Kembali ke perancangan</button>
          <button type="button" className="btn primary" onClick={onPdf} disabled={pdfBusy}>{pdfBusy ? 'Menyusun PDF…' : 'Ekspor PDF'}</button>
        </div>
      </div>
      <p className="disclaimer" data-pdf={analysis.disclaimer}>{analysis.disclaimer}</p>

      <div className="sum-grid">
        <div className="block">
          <h3>Ruangan</h3>
          <dl className="facts">
            <Fact label="Jenis ruangan" pdf={comp?.room_name}>{comp ? comp.room_name : 'Belum dipilih'}</Fact>
            <Fact label="Standar" pdf={comp?.standard_name}>{comp ? comp.standard_name : 'Belum dipilih'}</Fact>
            <Fact label="Luas denah" pdf={`${fmt(room.area_m2, 2)} m²`}>{fmt(room.area_m2, 2)} m²</Fact>
            <Fact label="Tinggi plafon" pdf={`${fmt(room.ceiling_height_m, 2)} m`}>{fmt(room.ceiling_height_m, 2)} m</Fact>
            <Fact label="Tinggi bidang kerja" pdf={`${fmt(room.work_plane_height_m, 2)} m`}>{fmt(room.work_plane_height_m, 2)} m</Fact>
            <Fact label="Jarak lampu ke bidang kerja" pdf={`${fmt(room.h_m, 2)} m`}>{fmt(room.h_m, 2)} m</Fact>
          </dl>
        </div>

        <div className="block lux-hero">
          <h3>Terang</h3>
          {lux ? (
            <>
              <p className="big"><span data-pdf={fmt(lux.avg, 0)}>{fmt(lux.avg, 0)}</span> lux rata-rata</p>
              <dl className="facts">
                <Fact label="Terendah" pdf={`${fmt(lux.min, 0)} lux`}>{fmt(lux.min, 0)} lux</Fact>
                <Fact label="Tertinggi" pdf={`${fmt(lux.max, 0)} lux`}>{fmt(lux.max, 0)} lux</Fact>
                <Fact label="Kemerataan U0 (informasi)" pdf={fmt(lux.u0, 2)}>{fmt(lux.u0, 2)}</Fact>
              </dl>
            </>
          ) : <p className="na-line">Tidak dapat dinilai: {analysis.lux_reason}</p>}
        </div>

        <div className="block sum-plan"><h3>Denah dan peta lux</h3><MiniPlan analysis={analysis} /></div>

        <div className="block">
          <h3>Kepatuhan terhadap standar</h3>
          {comp ? (
            <table className="checks">
              <thead><tr><th>Butir</th><th>Hasil</th><th>Batas</th><th>Status</th></tr></thead>
              <tbody>
                {rowsDef.map(([label, it, d, cmp]) => (
                  <tr key={label}>
                    <th scope="row">{label}</th>
                    <td className="num" data-pdf={it.value === null ? undefined : `${fmt(it.value, d)} ${it.unit}`.trim()}>{it.value === null ? '–' : `${fmt(it.value, d)} ${it.unit}`.trim()}</td>
                    <td className="num" data-pdf={it.limit === null ? undefined : `${cmp} ${fmt(it.limit, d)}`}>{it.limit === null ? '–' : `${cmp} ${fmt(it.limit, d)}${it.limit_max ? `–${fmt(it.limit_max, 0)}` : ''}${it.unit ? ` ${it.unit}` : ''}`}</td>
                    <td><Status item={it} />{(it.reason || it.note) && <small>{it.reason || it.note}</small>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <p className="help">Standar dan jenis ruangan belum dipilih, sehingga kepatuhan belum bisa dinilai.</p>}
          {comp && <p className="overall">Keseluruhan: <Status item={comp.overall} /></p>}
        </div>

        <div className="block">
          <h3>Daya dan biaya listrik</h3>
          <dl className="facts">
            <Fact label="Jumlah lampu">{lamps.length}</Fact>
            <Fact label="Daya total saat ini" pdf={totalW === null ? undefined : `${fmt(totalW, 1)} W`}>{totalW === null ? '–' : `${fmt(totalW, 1)} W`}</Fact>
            {energy && (
              <>
                <Fact label="Energi per bulan" pdf={`${fmt(energy.kwh_month, 1)} kWh`}>{fmt(energy.kwh_month, 1)} kWh</Fact>
                <Fact label="Biaya per bulan" pdf={fmtRp(energy.rp_month)}>{fmtRp(energy.rp_month)}</Fact>
                <Fact label="Biaya per tahun" pdf={fmtRp(energy.rp_year)}>{fmtRp(energy.rp_year)}</Fact>
              </>
            )}
          </dl>
          {energy
            ? <p className="help">{fmt(energy.hours_per_day, 0)} jam/hari × {fmt(energy.days_per_month, 0)} hari/bulan, tarif {fmt(energy.rp_per_kwh, 2)} Rp/kWh{energy.tariff_label ? ` (${energy.tariff_label})` : ' (diisi sendiri)'}.</p>
            : <p className="na-line">Biaya tidak dapat dihitung: {analysis.energy_reason}</p>}
        </div>

        <div className="block">
          <h3>Daftar lampu</h3>
          {groups.length ? (
            <table className="checks">
              <thead><tr><th>Kode</th><th>Nama</th><th className="num">Jumlah</th><th className="num">W</th><th className="num">lm</th></tr></thead>
              <tbody>
                {groups.map(({ l, n }) => (
                  <tr key={l.catalog_id}><th scope="row">{l.catalog_id}</th><td>{l.name}</td><td className="num">{n}</td>
                    <td className="num" data-pdf={fmt(l.watt_nominal, 0)}>{fmt(l.watt_nominal, 0)}</td><td className="num" data-pdf={fmt(l.lumen_nominal, 0)}>{fmt(l.lumen_nominal, 0)}</td></tr>
                ))}
              </tbody>
            </table>
          ) : <p className="help">Belum ada lampu.</p>}
          <p className="help">Posisi tiap lampu ada di tabel “Daftar lampu” pada PDF.</p>
        </div>

        <div className="block">
          <h3>Sirkuit dan drop tegangan</h3>
          <p className="help">{analysis.wiring_description}</p>
          {analysis.wiring_type === 'series' && <p className="help">Perhitungan drop kabel memakai model paralel; gambar seri hanya sebagai ilustrasi.</p>}
          {circuits.length ? (
            <table className="checks">
              <thead><tr><th>Sirkuit</th><th>Lampu</th><th className="num">Daya (W)</th><th className="num">Arus (A)</th><th className="num">Drop (V)</th><th className="num">Drop (%)</th></tr></thead>
              <tbody>
                {circuits.map((c) => (
                  <tr key={c.id}>
                    <th scope="row">{c.id}</th><td data-pdf={rangeLabel(c.lamp_indices) || undefined}>{rangeLabel(c.lamp_indices) || '–'}</td>
                    <td className="num" data-pdf={fmt(c.power_w, 1)}>{fmt(c.power_w, 1)}</td><td className="num" data-pdf={fmt(c.current_a, 2)}>{fmt(c.current_a, 2)}</td>
                    <td className="num" data-pdf={fmt(c.drop_v, 2)}>{fmt(c.drop_v, 2)}</td>
                    <td className="num" data-pdf={fmt(c.drop_percent, 2)}>{fmt(c.drop_percent, 2)}{c.exceeds_limit && <small>melebihi {fmt(c.max_drop_percent, 1)}%</small>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <p className="help">Belum ada sirkuit.</p>}
        </div>

        <div className="block sum-wide">
          <h3>Asumsi yang dipakai</h3>
          <ul className="assumptions compact">
            {analysis.assumptions.map((a) => <li key={a.key} data-pdf={idDecimal(a.value)}><b>{a.label}</b>: {idDecimal(a.value)}</li>)}
          </ul>
          {analysis.warnings.length > 0 && <ul className="warn-list">{analysis.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>}
        </div>
      </div>
    </section>
  );
}
