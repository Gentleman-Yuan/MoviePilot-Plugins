import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import federation from '@originjs/vite-plugin-federation'

export default defineConfig({
  plugins: [
    vue(),
    federation({
      name: 'RaccoonAdult',
      filename: 'remoteEntry.js',
      exposes: {
        // `./Page`: host's plugin-card dialog — configuration only.
        // `./Config`: host's menu/gear settings dialog — the same configuration panel.
        // `./AppPage`: left-sidebar full page — scrape records and manual matching only.
        './Page': './src/components/Page.vue',
        './AppPage': './src/components/AppPage.vue',
        './Config': './src/components/Config.vue',
      },
      shared: {
        vue: { requiredVersion: false, generate: false, singleton: true },
      },
      format: 'esm',
    }),
  ],
  build: {
    outDir: '../dist',
    emptyOutDir: true,
    target: 'esnext',
    minify: false,
    cssCodeSplit: true,
  },
})
