import { createApp } from 'vue'
import 'element-plus/theme-chalk/dark/css-vars.css'
// ElMessageBox 以 JS API 方式调用，不会被按需组件插件自动引入样式，需显式加载
import 'element-plus/es/components/message-box/style/css'
// 全站思源黑体（Noto Sans SC Variable，与思源黑体同源设计，按字符分片加载）
import '@fontsource-variable/noto-sans-sc/index.css'
import App from './App.vue'
import router from './router'
import './styles/global.css'
import { applyTheme, getInitialTheme } from './utils/theme'
import { initDesktopBridge } from './utils/desktopBridge'
import { migrateLegacyAuth } from './utils/desktop'
import { initA11yEnhancer } from './utils/a11y'

// 部署更新后，旧标签页里残留的入口脚本会去加载已被删除的旧分包（404）。
// Vite 触发预加载失败事件时自动整页刷新一次（用 sessionStorage 防止无限刷新），
// 让浏览器重新拿到新的 index.html。
const CHUNK_RELOAD_KEY = 'mrf:chunk-reload'
function reloadOnceOnChunkError(event) {
  if (event && typeof event.preventDefault === 'function') event.preventDefault()
  try {
    if (sessionStorage.getItem(CHUNK_RELOAD_KEY)) return
    sessionStorage.setItem(CHUNK_RELOAD_KEY, String(Date.now()))
  } catch (e) {
    // sessionStorage 不可用时仍然尝试刷新一次
  }
  window.location.reload()
}
window.addEventListener('vite:preloadError', reloadOnceOnChunkError)

applyTheme(getInitialTheme())
migrateLegacyAuth()

const app = createApp(App)
app.use(router)
app.mount('#app')
initDesktopBridge(router)
initA11yEnhancer()
