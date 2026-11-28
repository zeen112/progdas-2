import NumInput from './NumInput';

// Semua asumsi dipertahankan sebagai masukan yang terlihat: tidak ada angka tersembunyi di perhitungan.
const FIELDS = [
  ['llf', 'LLF (faktor kehilangan cahaya)', '', 0.01, 1, 'Cahaya yang tersisa setelah lampu kotor atau menua.'],
  ['cu', 'CU (koefisien pemanfaatan)', '', 0.01, 1, 'Dipakai untuk metode lumen dan saran otomatis.'],
  ['reflection_k', 'k (pantulan sederhana)', '', 0, 1, '0 berarti cahaya langsung saja.'],
  ['dim_min_power_f', 'f (daya minimum driver)', '', 0, 0.99, 'Bagian daya yang tetap terpakai saat lampu diredupkan.'],
  ['default_beam_deg', 'Sudut sebar bawaan', '°', 1, 179, 'Dipakai bila sudut sebar lampu kosong.'],
  ['default_power_factor', 'Faktor daya bawaan', '', 0.01, 1, 'Dipakai bila faktor daya lampu kosong.'],
  ['max_drop_percent', 'Batas drop tegangan', '%', 0.1, 100, 'Belum dicocokkan dengan PUIL 2011.'],
  ['grid_m', 'Jarak titik heatmap', 'm', 0.05, 2, 'Makin kecil makin halus tetapi makin lambat.'],
];

export default function ParamsPanel({ params, onParams }) {
  return (
    <div className="fields params">
      {FIELDS.map(([key, label, unit, min, max, help]) => (
        <label key={key} title={help}>{label}
          <NumInput label={label} value={params[key]} onCommit={(v) => onParams({ [key]: v })} min={min} max={max} unit={unit} />
        </label>
      ))}
      <p className="help">Semua nilai ini adalah asumsi, bukan data terukur. Ubah sesuai kondisi ruangan dan datasheet produsen.</p>
    </div>
  );
}
