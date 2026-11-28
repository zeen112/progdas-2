import { useEffect, useRef, useState } from 'react';

const toText = (v) => (v === null || v === undefined || Number.isNaN(v) ? '' : String(v).replace('.', ','));
const parse = (t) => {
  const s = t.trim().replace(',', '.');
  if (s === '' || !/^-?\d*\.?\d*$/.test(s) || s === '-' || s === '.') return null;
  const n = Number(s);
  return Number.isFinite(n) ? n : null;
};

/** Input angka yang menerima koma atau titik desimal. Nilai valid langsung dikirim; teks tidak valid dikembalikan saat blur. */
export default function NumInput({ value, onCommit, label, min, max, unit, className = '', disabled, id, ...rest }) {
  const [text, setText] = useState(toText(value));
  const focused = useRef(false);
  useEffect(() => { if (!focused.current) setText(toText(value)); }, [value]);

  const change = (e) => {
    const t = e.target.value;
    setText(t);
    const n = parse(t);
    if (n !== null && (min === undefined || n >= min) && (max === undefined || n <= max)) onCommit(n);
  };
  return (
    <span className={`numinput ${className}`}>
      <input
        id={id} type="text" inputMode="decimal" aria-label={label} value={text} disabled={disabled}
        onFocus={() => { focused.current = true; }}
        onBlur={() => { focused.current = false; setText(toText(value)); }}
        onChange={change}
        {...rest}
      />
      {unit ? <span className="unit">{unit}</span> : null}
    </span>
  );
}
