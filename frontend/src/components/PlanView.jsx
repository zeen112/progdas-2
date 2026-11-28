import { useMemo, useRef, useState } from 'react';
import { bboxOf, nearestOnSegment, pointInPolygon, round2, snap } from '../geometry';
import { fmt } from '../format';
import { makeHeatImage, RAMP_CSS } from '../heat';

const DEFAULT_BOX = { minX: 0, minY: 0, maxX: 14, maxY: 9 };

function niceStep(span) {
  for (const s of [0.5, 1, 2, 5, 10, 20, 50]) if (span / s <= 14) return s;
  return 100;
}

export default function PlanView({
  poly, lamps, analysis, selected, onSelect, onPolygon, onLampMove, onLampRemove, onLampDrop, notify, targetLux, showHeatmap = true,
}) {
  const svgRef = useRef(null);
  const [drawing, setDrawing] = useState(false);
  const [drawPts, setDrawPts] = useState([]);
  const [cursor, setCursor] = useState(null);
  const [drag, setDrag] = useState(null); // {kind:'lamp'|'vertex', index, x, y}
  const [hover, setHover] = useState(null);

  const shownPoly = useMemo(() => {
    if (drag?.kind === 'vertex') return poly.map((p, i) => (i === drag.index ? [drag.x, drag.y] : p));
    return poly;
  }, [poly, drag]);

  const box = useMemo(() => {
    const pts = drawing ? [...drawPts, [DEFAULT_BOX.maxX, DEFAULT_BOX.maxY], [0, 0]] : poly.length >= 3 ? poly : [[0, 0], [DEFAULT_BOX.maxX, DEFAULT_BOX.maxY]];
    const b = bboxOf(pts);
    const w = b.maxX - b.minX || 1;
    const h = b.maxY - b.minY || 1;
    const pad = Math.max(w, h) * 0.1;
    return { x: b.minX - pad, y: b.minY - pad, w: w + pad * 2, h: h + pad * 2 };
  }, [poly, drawing, drawPts]);
  const u = Math.max(box.w, box.h) / 100; // satuan skala gambar: kira-kira 1% sisi terpanjang

  const heat = useMemo(() => (showHeatmap ? makeHeatImage(analysis?.heatmap) : null), [analysis?.heatmap, showHeatmap]);

  const toMeters = (e) => {
    const svg = svgRef.current;
    const pt = svg.createSVGPoint();
    pt.x = e.clientX;
    pt.y = e.clientY;
    const m = pt.matrixTransform(svg.getScreenCTM().inverse());
    return [m.x, m.y];
  };

  const luxAt = (x, y) => {
    const h = analysis?.heatmap;
    if (!h || !pointInPolygon(x, y, poly)) return null;
    const c = Math.round((x - h.xs[0]) / h.cell_m);
    const r = Math.round((y - h.ys[0]) / h.cell_m);
    return h.values[r]?.[c] ?? null;
  };

  // ---- gambar bentuk bebas -------------------------------------------------------------------------
  const startDraw = () => { setDrawing(true); setDrawPts([]); onSelect(null); };
  const cancelDraw = () => { setDrawing(false); setDrawPts([]); setCursor(null); };
  const finishDraw = (pts = drawPts) => {
    if (pts.length < 3) { notify('Denah minimal punya 3 titik sudut.'); return; }
    onPolygon(pts.map(([x, y]) => [round2(x), round2(y)]));
    cancelDraw();
  };
  const svgClick = (e) => {
    if (!drawing) { onSelect(null); return; }
    const [mx, my] = toMeters(e);
    const p = [snap(mx, 0.1), snap(my, 0.1)];
    if (drawPts.length >= 3 && Math.hypot(p[0] - drawPts[0][0], p[1] - drawPts[0][1]) <= u * 2.5) { finishDraw(); return; }
    setDrawPts((pts) => [...pts, p]);
  };

  // ---- geser titik sudut dan lampu -------------------------------------------------------------------
  const startDrag = (kind, index, x, y) => (e) => {
    if (drawing) return;
    e.stopPropagation();
    e.currentTarget.setPointerCapture?.(e.pointerId);
    if (kind === 'lamp') onSelect(index);
    setDrag({ kind, index, x, y });
  };
  const move = (e) => {
    const [mx, my] = toMeters(e);
    if (drawing) { setCursor([snap(mx, 0.1), snap(my, 0.1)]); return; }
    if (drag) { setDrag({ ...drag, x: snap(mx), y: snap(my) }); return; }
    setHover([mx, my]);
  };
  const up = () => {
    if (!drag) return;
    const d = drag;
    setDrag(null);
    if (d.kind === 'vertex') {
      onPolygon(poly.map((p, i) => (i === d.index ? [round2(d.x), round2(d.y)] : p)));
    } else if (!pointInPolygon(d.x, d.y, poly)) {
      notify(`Lampu ${d.index + 1} di luar denah dan ditolak; posisinya dikembalikan.`);
    } else {
      onLampMove(d.index, round2(d.x), round2(d.y));
    }
  };

  const insertVertex = (i) => (e) => {
    e.stopPropagation();
    const [mx, my] = toMeters(e);
    const a = poly[i];
    const b = poly[(i + 1) % poly.length];
    const [px, py] = nearestOnSegment([mx, my], a, b);
    const next = [...poly];
    next.splice(i + 1, 0, [round2(px), round2(py)]);
    onPolygon(next);
  };

  const lampKey = (i, e) => {
    const l = lamps[i];
    const step = e.shiftKey ? 0.5 : 0.05;
    const dir = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[e.key];
    if (dir) {
      e.preventDefault();
      const x = round2(l.x_m + dir[0]);
      const y = round2(l.y_m + dir[1]);
      if (pointInPolygon(x, y, poly)) onLampMove(i, x, y);
      else notify(`Lampu ${i + 1} di luar denah dan ditolak.`);
    } else if (e.key === 'Delete' || e.key === 'Backspace') {
      e.preventDefault();
      onLampRemove(i);
    }
  };

  const drop = (e) => {
    e.preventDefault();
    const id = e.dataTransfer.getData('text/lamp-id');
    if (!id || !svgRef.current) return;
    const [mx, my] = toMeters(e);
    onLampDrop(id, round2(snap(mx)), round2(snap(my)));
  };

  // ---- grid dan label sumbu -------------------------------------------------------------------------
  const step = niceStep(Math.max(box.w, box.h));
  const gx = [];
  for (let v = Math.ceil(box.x / step) * step; v <= box.x + box.w; v += step) gx.push(round2(v));
  const gy = [];
  for (let v = Math.ceil(box.y / step) * step; v <= box.y + box.h; v += step) gy.push(round2(v));
  // label sumbu hanya di dalam lembar, supaya angka di tepi tidak terpotong
  const labelX = gx.filter((v) => v - box.x > box.w * 0.04 && box.x + box.w - v > box.w * 0.04);
  const labelY = gy.filter((v) => v - box.y > box.h * 0.06 && box.y + box.h - v > box.h * 0.06);

  const polyPath = shownPoly.length >= 3 ? `M ${shownPoly.map((p) => p.join(' ')).join(' L ')} Z` : '';
  const hoverLux = hover ? luxAt(hover[0], hover[1]) : null;
  const tgt = targetLux && heat && targetLux >= heat.min && targetLux <= heat.max ? (targetLux - heat.min) / (heat.max - heat.min || 1) : null;
  const empty = !drawing && poly.length < 3;

  return (
    <section className="sheet" aria-label="Denah ruangan">
      <div className="sheet-bar">
        <h2>Denah dan peta lux</h2>
        <div className="sheet-tools">
          {drawing ? (
            <>
              <span className="hint">Klik untuk menaruh titik sudut. Klik titik pertama atau tombol Selesai untuk menutup.</span>
              <button type="button" className="btn primary" onClick={() => finishDraw()} disabled={drawPts.length < 3}>Selesai ({drawPts.length} titik)</button>
              <button type="button" className="btn" onClick={cancelDraw}>Batal</button>
            </>
          ) : (
            <button type="button" className="btn" onClick={startDraw}>Gambar bentuk bebas</button>
          )}
        </div>
      </div>

      <div className="sheet-paper" onDragOver={(e) => e.preventDefault()} onDrop={drop}>
        <svg
          ref={svgRef} className="plan" viewBox={`${box.x} ${box.y} ${box.w} ${box.h}`} role="img"
          aria-label={poly.length >= 3 ? `Denah dengan ${poly.length} titik sudut dan ${lamps.length} lampu` : 'Denah belum digambar'}
          style={{ aspectRatio: `${box.w} / ${box.h}`, cursor: drawing ? 'crosshair' : 'default' }}
          onPointerMove={move} onPointerUp={up} onPointerLeave={() => setHover(null)} onClick={svgClick}
        >
          <defs>{polyPath && <clipPath id="clip-room"><path d={polyPath} /></clipPath>}</defs>

          {gx.map((v) => <line key={`gx${v}`} x1={v} x2={v} y1={box.y} y2={box.y + box.h} className="grid" vectorEffect="non-scaling-stroke" />)}
          {gy.map((v) => <line key={`gy${v}`} y1={v} y2={v} x1={box.x} x2={box.x + box.w} className="grid" vectorEffect="non-scaling-stroke" />)}
          {labelX.map((v) => <text key={`tx${v}`} x={v} y={box.y + u * 2.4} className="tick" fontSize={u * 2} textAnchor="middle">{fmt(v, step < 1 ? 1 : 0)}</text>)}
          {labelY.map((v) => <text key={`ty${v}`} x={box.x + u * 0.8} y={v + u * 0.7} className="tick" fontSize={u * 2}>{fmt(v, step < 1 ? 1 : 0)}</text>)}
          <text x={box.x + box.w - u * 0.8} y={box.y + box.h - u * 1.2} className="tick" fontSize={u * 2} textAnchor="end">meter</text>

          {heat && <image href={heat.url} x={heat.x} y={heat.y} width={heat.w} height={heat.h} preserveAspectRatio="none" clipPath="url(#clip-room)" />}
          {polyPath && <path d={polyPath} className={`room ${heat ? 'has-heat' : ''}`} vectorEffect="non-scaling-stroke" />}

          {/* sisi yang bisa diklik dua kali untuk menyisipkan titik sudut */}
          {!drawing && shownPoly.length >= 3 && shownPoly.map((p, i) => {
            const q = shownPoly[(i + 1) % shownPoly.length];
            return <line key={`e${i}`} x1={p[0]} y1={p[1]} x2={q[0]} y2={q[1]} className="edge-hit" strokeWidth={u * 3} onDoubleClick={insertVertex(i)}><title>Klik dua kali untuk menambah titik sudut</title></line>;
          })}

          {!drawing && shownPoly.map((p, i) => (
            <rect key={`v${i}`} x={p[0] - u * 1.1} y={p[1] - u * 1.1} width={u * 2.2} height={u * 2.2} className="vertex"
              onPointerDown={startDrag('vertex', i, p[0], p[1])}><title>{`Titik sudut ${i + 1}: geser untuk mengubah bentuk`}</title></rect>
          ))}

          {lamps.map((l, i) => {
            const pos = drag?.kind === 'lamp' && drag.index === i ? [drag.x, drag.y] : [l.x_m, l.y_m];
            const lv = analysis?.lamps?.[i]?.dim_level ?? l.dim_level ?? 1;
            return (
              <g key={`l${i}`} className={`lamp ${selected === i ? 'sel' : ''}`} tabIndex={0} role="button"
                aria-label={`Lampu ${i + 1}, ${l.catalog_id}, x ${fmt(pos[0], 2)} y ${fmt(pos[1], 2)} meter`}
                onPointerDown={startDrag('lamp', i, pos[0], pos[1])} onClick={(e) => { e.stopPropagation(); onSelect(i); }}
                onFocus={() => onSelect(i)} onKeyDown={(e) => lampKey(i, e)}>
                <circle cx={pos[0]} cy={pos[1]} r={u * 2.6} className="lamp-halo" />
                <circle cx={pos[0]} cy={pos[1]} r={u * 1.5} className="lamp-dot" style={{ fillOpacity: 0.4 + 0.6 * lv }} />
                {selected === i && <text x={pos[0]} y={pos[1] - u * 3.4} fontSize={u * 2.4} textAnchor="middle" className="lamp-label">{i + 1}</text>}
                <title>{`Lampu ${i + 1} · ${l.catalog_id} · (${fmt(pos[0], 2)}; ${fmt(pos[1], 2)}) m`}</title>
              </g>
            );
          })}

          {drawing && drawPts.length > 0 && (
            <g className="draft">
              <polyline points={[...drawPts, ...(cursor ? [cursor] : [])].map((p) => p.join(',')).join(' ')} vectorEffect="non-scaling-stroke" />
              {drawPts.map((p, i) => <circle key={i} cx={p[0]} cy={p[1]} r={u * (i === 0 ? 1.6 : 1.1)} className={i === 0 ? 'first' : ''} />)}
            </g>
          )}
        </svg>

        {empty && (
          <div className="empty-plan">
            <strong>Denah masih kosong.</strong>
            <span>Isi panjang × lebar di panel Denah, atau pilih “Gambar bentuk bebas” lalu klik titik-titik sudut ruangan.</span>
          </div>
        )}
      </div>

      <div className="readout" aria-live="polite">
        {hover && poly.length >= 3
          ? <>Posisi {fmt(hover[0], 2)}; {fmt(hover[1], 2)} m{hoverLux !== null ? <> · <b>{fmt(hoverLux, 0)} lux</b> pada bidang kerja</> : null}</>
          : 'Arahkan kursor ke denah untuk melihat lux di titik itu. Seret lampu atau titik sudut untuk menggeser; panah di keyboard menggeser lampu terpilih.'}
      </div>

      {heat && (
        <div className="legend" aria-label="Legenda lux">
          <span className="legend-num">{fmt(heat.min, 0)}</span>
          <div className="legend-bar" style={{ background: RAMP_CSS }}>
            {tgt !== null && <i className="legend-target" style={{ left: `${tgt * 100}%` }} title={`Target standar ${fmt(targetLux, 0)} lux`} />}
          </div>
          <span className="legend-num">{fmt(heat.max, 0)} lux</span>
          {tgt !== null && <span className="legend-note">▲ garis putih = target standar {fmt(targetLux, 0)} lux</span>}
        </div>
      )}
    </section>
  );
}
