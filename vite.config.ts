import {defineConfig} from 'vite'
import vue from '@vitejs/plugin-vue'
export default defineConfig({
  root: 'ui/app', plugins: [vue()],
  build: { outDir: '../../dist', emptyOutDir: true }
})
