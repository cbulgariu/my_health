import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// The browser only talks to the Vite server; /api requests are forwarded to
// the backend container (service name "backend" on the Compose network).
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    proxy: {
      '/api': 'http://backend:8000',
    },
    watch: { usePolling: true },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
  },
})
