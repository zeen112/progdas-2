import NumInput from './NumInput';

const MANUAL = '__manual__';

export default function CostPanel({ cost, tariffs, onCost }) {
  const sel = cost.tariff_id ?? (cost.rp_per_kwh !== null ? MANUAL : '');
  const pick = (e) => {
    const id = e.target.value;
    if (id === '') onCost({ tariff_id: null, rp_per_kwh: null });
    else if (id === MANUAL) onCost({ tariff_id: null, rp_per_kwh: cost.rp_per_kwh ?? 0 });
    else onCost({ tariff_id: id, rp_per_kwh: tariffs.tariffs.find((t) => t.id === id).rp_per_kwh });
  };
  return (
    <div className="fields">
      <label>Golongan tarif PLN
        <select value={sel} onChange={pick}>
          <option value="">Pilih golongan…</option>
          {tariffs.tariffs.map((t) => <option key={t.id} value={t.id}>{t.label}</option>)}
          <option value={MANUAL}>Isi tarif sendiri</option>
        </select>
      </label>
      <label>Tarif per kWh
        <NumInput label="Tarif per kWh" value={cost.rp_per_kwh} onCommit={(v) => onCost({ tariff_id: null, rp_per_kwh: v })} min={0} unit="Rp" />
      </label>
      <div className="two">
        <label>Jam pakai per hari<NumInput label="Jam per hari" value={cost.hours_per_day} onCommit={(v) => onCost({ hours_per_day: v })} min={0} max={24} unit="jam" /></label>
        <label>Hari per bulan<NumInput label="Hari per bulan" value={cost.days_per_month} onCommit={(v) => onCost({ days_per_month: v })} min={0} max={31} unit="hari" /></label>
      </div>
      <p className="help">Tarif triwulan IV 2026 ({tariffs.effective_from} s.d. {tariffs.effective_to}). {tariffs.source_note}{' '}
        <a href={tariffs.source_url} target="_blank" rel="noopener noreferrer">sumber</a></p>
    </div>
  );
}
