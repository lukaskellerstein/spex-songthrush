import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    // The gateway of the running system serves the API.
    proxy: { '/api': 'http://localhost:8080' },
  },
})
