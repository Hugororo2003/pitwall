import { defineConfig } from 'vite';

// Dev server on :5173; the Python backend (python -m backend.server) listens on 127.0.0.1:8000.
export default defineConfig({
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://127.0.0.1:8000',
      '/ws': { target: 'ws://127.0.0.1:8000', ws: true },
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
});
