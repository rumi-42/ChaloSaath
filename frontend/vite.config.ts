import { defineConfig, loadEnv } from 'vite'
import tailwind from '@tailwindcss/vite'

export default defineConfig(({mode}) => ({
  plugins: [tailwind()],
  server: {
    port: 3000,
    strictPort: true,
    proxy: {'/api': {target: loadEnv(mode, '.', 'CHALOSAATH_').CHALOSAATH_API || 'http://127.0.0.1:8000', ws: true}}
  }
}))