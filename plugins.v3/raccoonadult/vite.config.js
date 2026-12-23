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
        // 宿主 MoviePilot-Frontend 已提供 vue / vuetify 及其基础样式；
        // 这里只声明复用，不生成第二份运行时和全局 CSS（开发指南 8.3）。
        vue: { requiredVersion: false, generate: false, singleton: true },
        vuetify: { requiredVersion: false, generate: false, singleton: true },
        'vuetify/styles': { requiredVersion: false, generate: false, singleton: true },
      },
      format: 'esm',
    }),
  ],
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    target: 'esnext',
    minify: 'esbuild',
    cssCodeSplit: true,
  },
  css: {
    postcss: {
      plugins: [
        {
          postcssPlugin: 'internal:charset-removal',
          AtRule: {
            charset: atRule => {
              if (atRule.name === 'charset') atRule.remove()
            },
          },
        },
        {
          // 联邦组件与主程序共用同一个 document：Vuetify / MDI 的基础样式
          // 一律不进产物，宿主已加载；插件自己带作用域的覆盖规则保留。
          postcssPlugin: 'vuetify-filter',
          Root(root) {
            const sourcePath = (root.source?.input?.file || '').replaceAll('\\', '/')
            if (
              sourcePath.includes('/node_modules/vuetify/') ||
              sourcePath.includes('/node_modules/@mdi/')
            ) {
              root.nodes = []
              return
            }
            root.walkRules(rule => {
              const selectors = rule.selectors || []
              const isBareHostSelector = s => /^\.(?:v-|mdi-)/.test(s.trim())
              if (!selectors.some(isBareHostSelector)) return
              const kept = selectors.filter(s => !isBareHostSelector(s))
              if (kept.length) rule.selectors = kept
              else rule.remove()
            })
          },
        },
      ],
    },
  },
})
