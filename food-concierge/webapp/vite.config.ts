import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  base: '/tdc/',
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
      '/tdc/api': {
        target: 'http://localhost:8000',
        rewrite: (path: string) => path.replace(/^\/tdc/, ''),
      },
    },
  },
})
