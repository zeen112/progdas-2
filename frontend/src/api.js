// Klien API. Semua pesan galat dari backend sudah berbahasa Indonesia dan ditampilkan apa adanya.
export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

const API_BASE = import.meta.env.VITE_API_BASE || '';

async function request(path, options) {
  let res;
  try {
    res = await fetch(`${API_BASE}${path}`, options);
  } catch (e) {
    if (e.name === 'AbortError') throw e;
    throw new ApiError('Tidak bisa terhubung ke backend. Pastikan VITE_API_BASE sudah benar.', 0);
  }
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { /* bukan JSON */ }
  if (!res.ok) throw new ApiError(data?.detail || `Permintaan gagal (HTTP ${res.status}).`, res.status);
  return data;
}

const json = (method, body, signal) => ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal });

export const api = {
  lamps: (params = {}) => {
    const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined));
    return request(`/api/lamps${qs.toString() ? `?${qs}` : ''}`);
  },
  importLamps: (file) => {
    const fd = new FormData();
    fd.append('file', file);
    return request('/api/lamps/import', { method: 'POST', body: fd });
  },
  standards: () => request('/api/standards'),
  tariffs: () => request('/api/tariffs'),
  analyze: (design, signal) => request('/api/analyze', json('POST', design, signal)),
  suggest: (body) => request('/api/suggest', json('POST', body)),
  circuit: (body, signal) => request('/api/circuit', json('POST', body, signal)),
  designs: () => request('/api/designs'),
  getDesign: (id) => request(`/api/designs/${encodeURIComponent(id)}`),
  saveDesign: (id, design) => request(`/api/designs/${encodeURIComponent(id)}`, json('PUT', design)),
  pdf: async (design) => {
    let res;
    try { res = await fetch(`${API_BASE}/api/export/pdf`, json('POST', design)); } catch { throw new ApiError('Tidak bisa terhubung ke backend.', 0); }
    if (!res.ok) {
      let detail = `Ekspor PDF gagal (HTTP ${res.status}).`;
      try { detail = (await res.json()).detail || detail; } catch { /* abaikan */ }
      throw new ApiError(detail, res.status);
    }
    return res.blob();
  },
};
