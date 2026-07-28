import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    // Proxy /api calls to the Python backend
    proxy: {
      '/upload': 'http://localhost:5000',
      '/health': 'http://localhost:5000',
    }
  }
})