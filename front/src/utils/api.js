// 统一后端 API 请求封装：自动附带 JWT、处理 401 过期跳转、统一错误格式。
// 后端基地址：Web 端开发环境走 Vite 代理（留空），生产环境通过 VITE_API_BASE 配置；
// 桌面端（Tauri）读取运行时配置的服务器地址。
import { getApiBase, getAuthStorage } from './desktop'
import { isTokenExpired } from './token'

export function getToken() {
  const token = getAuthStorage().getItem('minipic_token') || ''
  if (token && isTokenExpired(token)) {
    const storage = getAuthStorage()
    storage.removeItem('minipic_token')
    storage.removeItem('minipic_user')
    return ''
  }
  return token
}

export function setToken(token) {
  const storage = getAuthStorage()
  if (token) storage.setItem('minipic_token', token)
  else storage.removeItem('minipic_token')
}

export function clearAuth() {
  const storage = getAuthStorage()
  storage.removeItem('minipic_token')
  storage.removeItem('minipic_user')
}

export async function apiFetch(path, options = {}) {
  const headers = { ...(options.headers || {}) }
  const token = getToken()
  if (token) headers['Authorization'] = 'Bearer ' + token

  let res
  try {
    res = await fetch(getApiBase() + path, { ...options, headers })
  } catch (e) {
    throw new Error('网络请求失败：' + (e.message || e))
  }

  // 401：token 失效，清除并跳登录
  if (res.status === 401) {
    clearAuth()
    if (location.hash !== '#/login') location.hash = '#/login'
    throw new Error('登录已过期，请重新登录')
  }

  let data = null
  try {
    data = await res.json()
  } catch {
    /* 无响应体 */
  }

  if (!res.ok) {
    const detail = data && (data.detail || data.message)
    const msg =
      typeof detail === 'string'
        ? detail
        : detail
          ? JSON.stringify(detail)
          : `请求失败（${res.status}）`
    throw new Error(msg)
  }
  return data
}

// 二进制响应（如图片工坊返回的处理后图片）：返回 { blob, headers }
export async function apiFetchBlob(path, options = {}) {
  const headers = { ...(options.headers || {}) }
  const token = getToken()
  if (token) headers['Authorization'] = 'Bearer ' + token

  let res
  try {
    res = await fetch(getApiBase() + path, { ...options, headers })
  } catch (e) {
    throw new Error('网络请求失败：' + (e.message || e))
  }

  if (res.status === 401) {
    clearAuth()
    if (location.hash !== '#/login') location.hash = '#/login'
    throw new Error('登录已过期，请重新登录')
  }

  if (!res.ok) {
    let msg = ''
    try {
      const data = await res.json()
      const detail = data && (data.detail || data.message)
      msg = typeof detail === 'string' ? detail : detail ? JSON.stringify(detail) : ''
    } catch {
      /* 非 JSON 错误体 */
    }
    throw new Error(msg || `请求失败（${res.status}）`)
  }

  return { blob: await res.blob(), headers: res.headers }
}
