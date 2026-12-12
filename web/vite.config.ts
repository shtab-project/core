import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Keep the app and API on the same origin for session cookies.
const backend = 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    strictPort: true,
    proxy: {
      '/api': {
        target: backend,
        changeOrigin: false,
      },
      '/mcp/': backend,
    },
  },
})
