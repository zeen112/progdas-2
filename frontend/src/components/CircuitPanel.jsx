import { useEffect, useState } from 'react';
import { api } from '../api';
import NumInput from './NumInput';
import { fmt } from '../format';

/** Faktor daya efektif satu sirkuit dari faktor daya tiap lampu (P / S). Kosong bila tidak satu pun lampu punya faktor daya:
 *  backend lalu memakai faktor daya bawaan dan menandainya sebagai asumsi. */
function effectivePf(rows, catalog, defaultPf) {
  const pfs = rows.map((r) => catalog[r.catalog_id]?.power_factor ?? null);
  if (pfs.every((p) => p === null)) return undefined;
  let p = 0;
  let q = 0;
  rows.forEach((r, i) => {
    const pf = pfs[i] ?? defaultPf;
    p += r.watt;
    q += r.watt * Math.tan(Math.acos(pf));
  });
  return p / Math.hypot(p, q);
}

function CircuitRow({ c, analysis, catalog, usedElsewhere, onChange, onRemove, lampCount }) {
  const [res, setRes] = useState(null);
  const [err, setErr] = useState('');
  const rows = c.lamp_indices.map((i) => analysis?.lamps?.[i]).filter(Boolean);
  const missing = rows.some((r) => r.watt === null);
  const power = rows.reduce((s, r) => s + (r.watt ?? 0), 0);
  const maxDrop = analysis?.params?.max_drop_percent ?? 5;
  const pf = !missing && rows.length ? effectivePf(rows, catalog, analysis.params.default_power_factor) : undefined;
  const key = JSON.stringify([power, pf, c.length_m, c.cross_section_mm2, maxDrop, rows.length, missing]);

  useEffect(() => {
    if (!rows.length || missing || !(c.length_m > 0)) {
      setRes(null);
      setErr(missing ? 'Ada lampu yang dayanya kosong di katalog.' : '');
      return undefined;
    }
    const ctrl = new AbortController();
    const t = setTimeout(async () => {
      try {
        const r = await api.circuit({ power_w: power, power_factor: pf, length_m: c.length_m, cross_section_mm2: c.cross_section_mm2, max_drop_percent: maxDrop }, ctrl.signal);
        setRes(r);
        setErr('');
      } catch (e) {
        if (e.name === 'AbortError') return;
        setRes(null);
        setErr(e.message);
      }
    }, 150);
    return () => { clearTimeout(t); ctrl.abort(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const toggle = (i) => {
    const has = c.lamp_indices.includes(i);
    onChange({ lamp_indices: has ? c.lamp_indices.filter((k) => k !== i) : [...c.lamp_indices, i].sort((a, b) => a - b) });
  };
  const free = Array.from({ length: lampCount }, (_, i) => i).filter((i) => !usedElsewhere.has(i));

  return (
    <fieldset className="circuit">
      <legend>Sirkuit {c.id}</legend>
      <div className="two">
        <label>Panjang kabel<NumInput label={`Panjang kabel ${c.id}`} value={c.length_m} onCommit={(v) => onChange({ length_m: v })} min={0.1} unit="m" /></label>
        <label>Penampang
          <select value={c.cross_section_mm2} onChange={(e) => onChange({ cross_section_mm2: Number(e.target.value) })} aria-label={`Penampang kabel ${c.id}`}>
            <option value={1.5}>1,5 mm²</option><option value={2.5}>2,5 mm²</option>
          </select>
        </label>
      </div>
      <div className="chips" role="group" aria-label={`Lampu di sirkuit ${c.id}`}>
        {Array.from({ length: lampCount }, (_, i) => i).map((i) => {
          const on = c.lamp_indices.includes(i);
          const blocked = usedElsewhere.has(i);
          return <button key={i} type="button" className={`chip ${on ? 'on' : ''}`} aria-pressed={on} disabled={blocked} title={blocked ? 'Sudah dipakai sirkuit lain' : `Lampu ${i + 1}`} onClick={() => toggle(i)}>{i + 1}</button>;
        })}
      </div>
      <div className="btn-row">
        <button type="button" className="btn small" onClick={() => onChange({ lamp_indices: free })}>Semua lampu bebas</button>
        <button type="button" className="btn small" onClick={() => onChange({ lamp_indices: [] })}>Kosongkan</button>
        <button type="button" className="btn small" onClick={onRemove}>Hapus sirkuit</button>
      </div>
      {!rows.length && <p className="help">Pilih minimal satu lampu.</p>}
      {err && <p className="field-error" role="alert">{err}</p>}
      {res && (
        <>
          <dl className="facts row" aria-label={`Hasil sirkuit ${c.id}`}>
            <div><dt>Daya</dt><dd>{fmt(res.power_w, 1)} W</dd></div>
            <div><dt>Arus</dt><dd>{fmt(res.current_a, 2)} A</dd></div>
            <div><dt>Drop tegangan</dt><dd>{fmt(res.drop_v, 2)} V ({fmt(res.drop_percent, 2)}%)</dd></div>
          </dl>
          {res.exceeds_limit
            ? <p className="field-error" role="alert">Drop tegangan {fmt(res.drop_percent, 2)}% melebihi batas {fmt(res.max_drop_percent, 1)}%. Perpendek kabel atau naikkan penampang.</p>
            : <p className="ok-line">Di bawah batas {fmt(res.max_drop_percent, 1)}% (batas ini asumsi, belum dicocokkan dengan PUIL 2011).</p>}
          <p className="source">Dihitung dengan pandapower {res.pandapower_version}. {res.assumptions.map((a) => a.label).join(', ')} adalah asumsi.</p>
        </>
      )}
    </fieldset>
  );
}

export default function CircuitPanel({ circuits, lampCount, analysis, catalog, onCircuits, wiringType, onWiringType }) {
  const add = () => {
    let n = 1;
    while (circuits.some((c) => c.id === `S${n}`)) n += 1; // id unik walau ada sirkuit yang dihapus di tengah
    onCircuits([...circuits, { id: `S${n}`, name: `Sirkuit ${n}`, lamp_indices: [], length_m: 10, cross_section_mm2: 2.5 }]);
  };
  const patch = (idx, p) => onCircuits(circuits.map((c, k) => (k === idx ? { ...c, ...p } : c)));
  return (
    <div className="fields">
      <label>Susunan lampu
        <select value={wiringType} onChange={(e) => onWiringType(e.target.value)} aria-label="Susunan rangkaian lampu">
          <option value="parallel">Paralel (disarankan)</option>
          <option value="series">Seri</option>
        </select>
      </label>
      <p className="help">
        {wiringType === 'parallel'
          ? 'Paralel: tiap lampu mendapat tegangan yang sama. Kalau satu lampu mati, lampu lain biasanya tetap menyala.'
          : 'Seri: arus melewati lampu satu per satu. Kalau satu lampu putus, rangkaian bisa ikut padam; perhitungan kabel tetap memakai model paralel.'}
      </p>
      {circuits.map((c, idx) => (
        <CircuitRow key={c.id} c={c} analysis={analysis} catalog={catalog} lampCount={lampCount}
          usedElsewhere={new Set(circuits.filter((_, k) => k !== idx).flatMap((o) => o.lamp_indices))}
          onChange={(p) => patch(idx, p)} onRemove={() => onCircuits(circuits.filter((_, k) => k !== idx))} />
      ))}
      <div className="btn-row"><button type="button" className="btn" onClick={add} disabled={lampCount === 0}>Tambah sirkuit</button></div>
      {lampCount === 0 && <p className="help">Tambahkan lampu dulu, lalu kelompokkan ke sirkuit untuk melihat arus dan drop tegangan.</p>}
      <p className="help">Perhitungan memakai pandapower dengan kabel tembaga 1,5 atau 2,5 mm². Data kabel (R, X) adalah asumsi dan belum diverifikasi.</p>
    </div>
  );
}
