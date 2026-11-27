import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// The dev server proxies /api to the FastAPI backend (override with API_PROXY_TARGET).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    rollupOptions: {
      output: { manualChunks: { recharts: ['recharts'], react: ['react', 'react-dom', 'react-router-dom'] } },
    },
  },
  server: {
    port: 5320,
    proxy: {
      '/api': { target: process.env.API_PROXY_TARGET ?? 'http://localhost:8220', changeOrigin: true },
    },
  },
  preview: {
    port: 4320,
    proxy: {
      '/api': { target: process.env.API_PROXY_TARGET ?? 'http://localhost:8220', changeOrigin: true },
    },
  },
})
