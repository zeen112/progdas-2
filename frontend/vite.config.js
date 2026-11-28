import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Mode dev: Vite di 127.0.0.1:5173 meneruskan /api ke backend 127.0.0.1:8000.
// Mode produksi: `vite build` menghasilkan dist/ yang disajikan langsung oleh FastAPI (satu proses).
export default defineConfig({
  plugins: [react()],
  server: { host: '127.0.0.1', port: 5173, proxy: { '/api': 'http://127.0.0.1:8000' } },
  build: { outDir: 'dist', emptyOutDir: true },
});
