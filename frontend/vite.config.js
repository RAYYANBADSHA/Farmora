import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: true,
    port: 5173,
    // Docker Desktop on Windows doesn't reliably forward native filesystem
    // change events from a bind-mounted volume into the Linux container —
    // Vite's watcher (chokidar) would just sit there never noticing edited
    // files. Polling instead of relying on native fs events fixes that.
    watch: {
      usePolling: true,
      interval: 300,
    },
  },
})
