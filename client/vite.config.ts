import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { resolve } from 'path'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  // Vite auto-detects the root index.html as the build entry; no explicit
  // rollupOptions.input needed.
  envPrefix: 'VITE', // Only allow VITE_* prefixed variables
  envDir: '..', // env files read from repo root .env
  resolve: {
    alias: {
      '@': resolve(__dirname, 'src'),
    },
  },
  build: {
    outDir: 'build',
    emptyOutDir: true,
  },
})