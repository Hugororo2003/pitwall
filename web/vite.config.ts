import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { defineConfig } from 'vite';

const pkg = JSON.parse(readFileSync(resolve(__dirname, 'package.json'), 'utf8')) as { version: string };

// Dev server on :5173; the Python backend (python -m backend.server) listens on 127.0.0.1:8000.
// En el build real ni el zip ni el instalador llevan /media (pesa ~7 MB y solo sirve a la web): el vídeo apunta a la web pública.
const WEB = 'https://pitwall-f1-es.vercel.app';

export default defineConfig(({ mode }) => ({
  plugins: [
    {
      name: 'promo-video-absoluto',
      apply: 'build', // en `npm run dev` se sirve el vídeo local de public/media
      transformIndexHtml: (html: string) => (mode === 'demo' ? html : html.replaceAll('"/media/', `"${WEB}/media/`)),
    },
  ],
  define: { __APP_VERSION__: JSON.stringify(pkg.version) },
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://127.0.0.1:8000',
      '/ws': { target: 'ws://127.0.0.1:8000', ws: true },
    },
  },
  build: {
    // La demo (Vercel, tests e2e) va a dist-demo para no pisar el panel real que sirve el backend.
    outDir: mode === 'demo' ? 'dist-demo' : 'dist',
    emptyOutDir: true,
    rollupOptions: {
      input: {
        main: resolve(__dirname, 'index.html'),
        app: resolve(__dirname, 'app.html'),
        instalar: resolve(__dirname, 'instalar.html'),
      },
    },
  },
}));
