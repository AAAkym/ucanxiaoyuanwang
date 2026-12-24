import { defineConfig } from 'vite'

export default defineConfig({
  base: '/',
  build: { outDir: 'dist', emptyOutDir: true, rollupOptions: { input:['index.html','registry.html'] } },
  server: {
    proxy: Object.fromEntries(['/api/', '/assets/', '/map/', '/data/', '/m/']
      .map(path => [path, 'http://127.0.0.1:3000'])),
  },
})
