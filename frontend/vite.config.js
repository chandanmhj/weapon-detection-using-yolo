import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Dev: the browser talks to Vite (5173); Vite forwards API + WebSocket to Flask (8000).
const FLASK = process.env.VITE_BACKEND || 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': FLASK,
      '/static': FLASK,
      '/ws': { target: FLASK.replace('http', 'ws'), ws: true },
    },
  },
})
