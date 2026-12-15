import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// Where the API runs during development: `uv run uvicorn api.main:create_app --factory --reload`.
const API = 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    // The dev server answers for the page and forwards the API's paths, so the browser
    // only ever talks to one origin and the API needs no CORS.
    proxy: {
      '^/(health|neurons|validation|analyze|microns)': API,
    },
  },
  test: {
    include: ['src/**/*.test.ts'],
  },
})