import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import Obfuscator from 'rollup-plugin-obfuscator'
import AutoImport from 'unplugin-auto-import/vite'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'
import path from 'path'

// 代码混淆默认关闭：重度混淆会把主包从约 0.7MB 膨胀到 1MB 以上，且
// 控制流平坦化 / 调试保护会显著拖慢脚本启动与交互。确需混淆时用环境变量开启：
//   OBFUSCATE=1 npm run build   （Windows PowerShell: $env:OBFUSCATE="1"; npm run build）
const OBFUSCATE = process.env.OBFUSCATE === '1'
// 桌面端构建：产物输出到 desktop/dist，供 Tauri 打包
const DESKTOP = process.env.BUILD_TARGET === 'desktop'

export default defineConfig({
  base: DESKTOP ? './' : '/',
  server: {
    port: 5173,
    strictPort: true,
  },
  plugins: [
    vue(),
    // Element Plus 按需引入：只打包实际用到的组件与样式，入口 JS/CSS 体积可减少约 70%
    AutoImport({ resolvers: [ElementPlusResolver()], dts: false }),
    Components({
      resolvers: [ElementPlusResolver({ importStyle: 'css', directives: true })],
      dts: false
    })
  ],
  // Web 构建产物输出到后端 app/static；桌面端构建输出到 desktop/dist
  build: {
    outDir: DESKTOP ? path.resolve(__dirname, '../desktop/dist') : path.resolve(__dirname, '../app/static'),
    emptyOutDir: true,
    rollupOptions: {
      output: {
        manualChunks: undefined
      }
    },
    plugins: OBFUSCATE
      ? [
          Obfuscator({
            options: {
              compact: true,
              controlFlowFlattening: false,
              deadCodeInjection: false,
              debugProtection: false,
              disableConsoleOutput: false,
              identifierNamesGenerator: 'hexadecimal',
              log: false,
              numbersToExpressions: false,
              renameGlobals: false,
              selfDefending: false,
              simplify: true,
              splitStrings: true,
              splitStringsChunkLength: 10,
              stringArray: true,
              stringArrayEncoding: ['base64'],
              stringArrayThreshold: 0.5,
              transformObjectKeys: false,
              unicodeEscapeSequence: false
            }
          })
        ]
      : []
  }
})
