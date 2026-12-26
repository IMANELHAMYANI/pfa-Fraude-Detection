import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// base './' : le build fonctionne aussi hors racine (aperçu statique, sous-dossier)
export default defineConfig({
  plugins: [react()],
  base: './',
  // En développement, /api est redirigé vers l'API FastAPI (uvicorn sur le port 8000)
  server: { proxy: { '/api': 'http://localhost:8000' } },
})
