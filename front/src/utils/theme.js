// 主题工具：网站仅保留「浅色 / 深色」两种模式，默认浅色。
import { syncDesktopWindowTheme } from './desktop'

const KEY = 'minipic_theme'
const EXPLICIT_KEY = 'minipic_theme_explicit'
const VALID = ['dark', 'light']

export function getInitialTheme() {
  const saved = localStorage.getItem(KEY)
  // 仅当用户主动切换过主题时才使用已保存值；兼容旧版默认保存 dark 的情况，统一回落到浅色
  const explicit = localStorage.getItem(EXPLICIT_KEY) === '1'
  if (explicit && VALID.includes(saved)) return saved
  return 'light'
}

export function applyTheme(theme) {
  const root = document.documentElement
  if (theme === 'light') {
    root.classList.remove('dark')
    root.setAttribute('data-theme', 'light')
  } else {
    root.classList.add('dark')
    root.setAttribute('data-theme', 'dark')
  }
  localStorage.setItem(KEY, theme)
  // 桌面端同步原生标题栏主题
  syncDesktopWindowTheme(theme)
}

// 用户手动切换主题：记录为显式偏好，后续启动沿用
export function setThemePreference(theme) {
  localStorage.setItem(EXPLICIT_KEY, '1')
  applyTheme(theme)
}

export function toggleTheme() {
  const next = getInitialTheme() === 'light' ? 'dark' : 'light'
  setThemePreference(next)
  return next
}
