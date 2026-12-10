import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import process from 'node:process'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  // Adresses publiques autorisées (tunnel ngrok…), séparées par des virgules dans frontend/.env
  const hotes = (env.VITE_ALLOWED_HOSTS || '').split(',').map((h) => h.trim()).filter(Boolean)

  // Démonstration en ligne avec UNE seule adresse publique (un seul tunnel vers le port 5173) :
  // Vite transmet l'API, les liens de partage et les images au backend Django.
  // changeOrigin: false garde l'adresse publique, pour que Django génère des liens publics.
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
