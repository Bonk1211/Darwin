import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { backendTarget } from './devProxy.ts';

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': backendTarget(mode),
      '/assets/audio_': backendTarget(mode),
    },
  },
}));
