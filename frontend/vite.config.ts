import { defineConfig } from 'vite';

export default defineConfig({
  server: {
    port: 5173,
    strictPort: true,
    proxy: { '/api': { target: process.env.TRUSTREFUND_API_ORIGIN ?? 'http://127.0.0.1:8000',
      rewrite: path => path.replace(/^\/api/, '') } },
  },
});
