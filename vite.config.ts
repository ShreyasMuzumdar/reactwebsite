import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  base: '/reactwebsite/',
  build: {
    rollupOptions: {
      // two pages: the portfolio, and the interactive robot viewer (robot.html?id=...)
      input: {
        main: 'index.html',
        robot: 'robot.html',
      },
    },
  },
})