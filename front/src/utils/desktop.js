// 桌面端（Tauri）环境适配：运行时服务器地址、持久化登录态与桌面 UI 状态
import { reactive } from 'vue'

export function isDesktop() {
  return typeof window !== 'undefined' && !!window.__TAURI_INTERNALS__
}

const SERVER_KEY = 'minipic_server_url'

export function normalizeServerUrl(input) {
  let value = String(input || '').trim()
  if (!value) return ''
  if (!/^https?:\/\//i.test(value)) value = 'https://' + value
  return value.replace(/\/+$/, '')
}

export function getServerUrl() {
  if (!isDesktop()) return ''
  try {
    return normalizeServerUrl(localStorage.getItem(SERVER_KEY) || '')
  } catch {
    return ''
  }
}

export function setServerUrl(url) {
  const value = normalizeServerUrl(url)
  if (value) localStorage.setItem(SERVER_KEY, value)
  else localStorage.removeItem(SERVER_KEY)
  return value
}

// Web 端沿用构建期 VITE_API_BASE；桌面端每次请求读取运行时配置的服务器地址
export function getApiBase() {
  if (isDesktop()) return getServerUrl()
  return import.meta.env.VITE_API_BASE || ''
}

// 对外链接/图片外链使用的站点源地址：桌面端为所连接的服务器，Web 端为当前浏览器地址
export function getServerOrigin() {
  if (isDesktop()) return getServerUrl() || window.location.origin
  return window.location.origin
}

// 登录态统一持久化到 localStorage（Web 端与桌面端一致，24 小时内免登录，
// 关闭标签页/浏览器或新开标签页均保持登录）；隐私模式等不可用时回退 sessionStorage。
export function getAuthStorage() {
  try {
    const probe = '__minipic_probe__'
    localStorage.setItem(probe, '1')
    localStorage.removeItem(probe)
    return localStorage
  } catch {
    return sessionStorage
  }
}

// 一次性迁移：把旧版本存在 sessionStorage 的登录态搬到 localStorage，避免升级后被迫重新登录
export function migrateLegacyAuth() {
  try {
    const storage = getAuthStorage()
    if (storage !== localStorage) return
    if (storage.getItem('minipic_token')) return
    const token = sessionStorage.getItem('minipic_token')
    if (!token) return
    storage.setItem('minipic_token', token)
    const user = sessionStorage.getItem('minipic_user')
    if (user) storage.setItem('minipic_user', user)
    sessionStorage.removeItem('minipic_token')
    sessionStorage.removeItem('minipic_user')
  } catch {
    /* 读取失败不影响正常登录流程 */
  }
}

// 同步桌面端原生窗口标题栏主题，避免深色界面配白色标题栏
export async function syncDesktopWindowTheme(theme) {
  if (!isDesktop()) return
  try {
    const { getCurrentWindow } = await import('@tauri-apps/api/window')
    await getCurrentWindow().setTheme(theme === 'dark' ? 'dark' : 'light')
  } catch {
    // 非桌面环境或平台不支持时忽略
  }
}

export const desktopUi = reactive({
  setupOpen: false,
  openSetup() {
    this.setupOpen = true
  },
  closeSetup() {
    this.setupOpen = false
  },
})
