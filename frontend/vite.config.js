import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    react(),
    tailwindcss()
  ],
  server: {
    port: 3000,
    proxy: {
      '/api': 'http://127.0.0.1:15100',
      '/ws': {
        target: 'ws://127.0.0.1:15100',
        ws: true
      }
    }
  },
  build: {
    outDir: '../vps-server/static',
    emptyOutDir: false,
    chunkSizeWarningLimit: 1200
  }
});
