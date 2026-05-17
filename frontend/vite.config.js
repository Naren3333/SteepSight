import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  build: {
    chunkSizeWarningLimit: 6000,
  },
  server: {
    host: true,
    port: 5173,
    proxy: {
      '/api': 'http://localhost:5188',
      '/health': 'http://localhost:5188',
    },
  },
})
