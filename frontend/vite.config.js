import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import process from 'node:process'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const hotes = (env.VITE_ALLOWED_HOSTS || '').split(',').map((h) => h.trim()).filter(Boolean)

  const backend = env.VITE_BACKEND_LOCAL || 'http://localhost:8000'
  const versDjango = { target: backend, changeOrigin: false }

  return {
    plugins: [react()],
    server: {
      ...(hotes.length ? { allowedHosts: hotes } : {}),
      proxy: {
        '/api': versDjango,
        '/share': versDjango,
        '/media': versDjango,
      },
    },
  }
})
