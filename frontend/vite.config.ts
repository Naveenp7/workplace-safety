import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import basicSsl from '@vitejs/plugin-basic-ssl';
import path from 'path';

// HTTPS=1 npm run dev  -> serves over https so phone browsers allow camera access
const https = process.env.HTTPS === '1';
const backend = process.env.BACKEND_URL || 'http://127.0.0.1:8000';

export default defineConfig({
  plugins: [react(), ...(https ? [basicSsl()] : [])],
  resolve: { alias: { '@': path.resolve(__dirname, './src') } },
  server: {
    host: true,
    port: 3000,
    proxy: {
      '/api': { target: backend, changeOrigin: true },
      '/snapshots': { target: backend, changeOrigin: true },
      '/ws': { target: backend.replace(/^http/, 'ws'), ws: true },
    },
  },
  preview: {
    host: true,
    port: 3000,
    proxy: {
      '/api': { target: backend, changeOrigin: true },
      '/snapshots': { target: backend, changeOrigin: true },
      '/ws': { target: backend.replace(/^http/, 'ws'), ws: true },
    },
  },
  build: { chunkSizeWarningLimit: 1200 },
});
