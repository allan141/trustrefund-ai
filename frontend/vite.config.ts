import { defineConfig } from 'vite';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('.', import.meta.url));

export default defineConfig({
  build: {
    rolldownOptions: {
      input: {
        main: resolve(root, 'index.html'),
        redirect: resolve(root, 'redirect.html'),
      },
    },
  },
  server: {
    port: 5173,
    strictPort: true,
    proxy: { '/api': { target: process.env.TRUSTREFUND_API_ORIGIN ?? 'http://127.0.0.1:8000',
      rewrite: path => path.replace(/^\/api/, '') } },
  },
});
