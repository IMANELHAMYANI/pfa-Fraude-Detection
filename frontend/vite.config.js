import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// En-têtes de sécurité envoyés avec les pages de l'interface
const EN_TETES = {
  'X-Content-Type-Options': 'nosniff',      // le navigateur ne devine pas le type des fichiers
  'X-Frame-Options': 'DENY',                // l'interface ne peut pas être affichée dans un cadre (clickjacking)
  'Referrer-Policy': 'no-referrer',
  'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
}

// Politique de sécurité du contenu (CSP) de la version construite : seuls les scripts, styles, polices et appels
// de l'application elle-même sont autorisés (pas de script injecté ni de serveur tiers).
// En développement, Vite a besoin de scripts en ligne pour le rechargement à chaud : la CSP n'est ajoutée qu'au build.
const CSP = [
  "default-src 'self'",
  "script-src 'self'",
  "style-src 'self' 'unsafe-inline'",       // React applique des styles en ligne (attribut style)
  "img-src 'self' data:",
  "font-src 'self' data:",
  "connect-src 'self'",
  "base-uri 'self'",
  "form-action 'self'",
].join('; ')

const cspAuBuild = {
  name: 'fraudsense-csp',
  apply: 'build',
  transformIndexHtml: (html) => html.replace('<head>', `<head>\n    <meta http-equiv="Content-Security-Policy" content="${CSP}" />`),
}

// base './' : le build fonctionne aussi hors racine (aperçu statique, sous-dossier)
export default defineConfig({
  plugins: [react(), cspAuBuild],
  base: './',
  // En développement, /api est redirigé vers l'API FastAPI (uvicorn sur le port 8000).
  // host: true -> l'interface est aussi joignable depuis un téléphone sur le même Wi-Fi (lien du SMS client).
  server: { host: true, port: 5173, strictPort: true, headers: EN_TETES, proxy: { '/api': 'http://localhost:8000' } },
  preview: { headers: EN_TETES },
})
