import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  root: fileURLToPath(new URL('./monitor/', import.meta.url)),
  plugins: [react()],
  cacheDir: fileURLToPath(new URL('./node_modules/.vite-monitor/', import.meta.url)),
  server: {
    host: '127.0.0.1',
    port: 5174,
    strictPort: true,
    fs: {
      allow: [
        fileURLToPath(new URL('./', import.meta.url)),
        fileURLToPath(new URL('../contracts/', import.meta.url)),
      ],
    },
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
});
