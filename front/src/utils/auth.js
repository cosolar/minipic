// 鉴权模块：对接后端 /api/auth 登录，保存 JWT，不再内置任何 S3 凭据。
import { getApiBase, getAuthStorage } from './desktop'
import { isTokenExpired } from './token'

const TOKEN_KEY = 'minipic_token'
const USER_KEY = 'minipic_user'

function clearStoredAuth() {
  const storage = getAuthStorage()
  storage.removeItem(TOKEN_KEY)
  storage.removeItem(USER_KEY)
}

export function isAuthenticated() {
  const token = getAuthStorage().getItem(TOKEN_KEY)
  if (!token) return false
  if (isTokenExpired(token)) {
    clearStoredAuth()
    return false
  }
  return true
}

export function getToken() {
  const token = getAuthStorage().getItem(TOKEN_KEY)
  if (!token) return null
  if (isTokenExpired(token)) {
    clearStoredAuth()
    return null
  }
  return token
}

async function saveLoginSession(data) {
  const storage = getAuthStorage()
  storage.setItem(TOKEN_KEY, data.access_token)
  try {
    const meRes = await fetch(getApiBase() + '/api/auth/me', {
      headers: { Authorization: 'Bearer ' + data.access_token },
    })
    if (meRes.ok) {
      const me = await meRes.json()
      storage.setItem(USER_KEY, JSON.stringify(me))
    }
  } catch {
    /* 取用户信息失败不阻塞登录 */
  }
}

function detailMessage(detail, fallback) {
  if (typeof detail === 'string') return detail
  if (detail && typeof detail === 'object') {
    if (detail.message) return detail.message
    if (Array.isArray(detail) && detail.length) return detail[0].msg || fallback
  }
  return fallback
}

async function postJson(path, payload) {
  let res
  try {
    res = await fetch(getApiBase() + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
  } catch (e) {
    throw new Error('无法连接服务器：' + (e.message || e))
  }
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    throw new Error(detailMessage(data && data.detail, '请求失败'))
  }
  return data
}

export async function login(username, password, captchaId = '', captchaCode = '') {
  const body = new URLSearchParams()
  body.set('username', username)
  body.set('password', password)
  body.set('captcha_id', captchaId)
  body.set('captcha_code', captchaCode)

  let res
  try {
    res = await fetch(getApiBase() + '/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body,
    })
  } catch (e) {
    throw new Error('无法连接服务器：' + (e.message || e))
  }
  const data = await res.json().catch(() => null)
  if (res.ok && data && data.access_token) {
    await saveLoginSession(data)
    return { ok: true }
  }
  const detail = data && data.detail
  if (res.status === 403 && detail && typeof detail === 'object' && detail.email_verify_required) {
    return {
      ok: false,
      emailRequired: true,
      emailMasked: detail.email_masked || '',
      message: detail.message || '密码错误次数过多，请使用邮箱验证码登录',
    }
  }
  return { ok: false, message: detailMessage(detail, '用户名或密码错误') }
}

export async function fetchCaptcha() {  let res
  try {
    res = await fetch(getApiBase() + '/api/auth/captcha')
  } catch (e) {
    throw new Error('无法连接服务器：' + (e.message || e))
  }
  if (!res.ok) throw new Error('获取图形验证码失败')
  return res.json()
}

export async function sendLoginCode(email, username = '') {
  return postJson('/api/auth/send-login-code', { email: (email || '').trim(), username })
}

export async function loginByCode(email, code, username = '') {
  const data = await postJson('/api/auth/login-by-code', {
    email: (email || '').trim(),
    code: (code || '').trim(),
    username,
  })
  await saveLoginSession(data)
  return data
}

// 使用个人 API Token（mtr_ 开头）登录，后端校验通过后签发登录 JWT
export async function loginByToken(token) {
  const data = await postJson('/api/auth/login-by-token', {
    token: (token || '').trim(),
  })
  await saveLoginSession(data)
  return data
}

export async function changePasswordByTicket(ticket, newPassword) {
  return postJson('/api/auth/change-password-by-ticket', {
    ticket,
    new_password: newPassword,
  })
}

export async function sendResetCode(email) {
  return postJson('/api/auth/send-reset-code', { email: (email || '').trim() })
}

export async function resetPassword(email, code, newPassword) {
  return postJson('/api/auth/reset-password', {
    email: (email || '').trim(),
    code: (code || '').trim(),
    new_password: newPassword,
  })
}

export async function register(username, password, nickname, email, code, captchaId = '', captchaCode = '') {
  let res
  try {
    res = await fetch(getApiBase() + '/api/auth/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        username: username.trim(),
        password,
        nickname: nickname ? nickname.trim() : null,
        email: email ? email.trim() : null,
        code: code ? code.trim() : null,
        captcha_id: captchaId || null,
        captcha_code: captchaCode ? captchaCode.trim() : null
      })
    })
  } catch (e) {
    throw new Error('无法连接服务器：' + (e.message || e))
  }
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const detail = data && data.detail
    if (typeof detail === 'string') throw new Error(detail)
    if (Array.isArray(detail) && detail.length) throw new Error(detail[0].msg || '注册失败')
    throw new Error('注册失败')
  }
  return data
}

// 发送注册邮箱验证码（需管理员在系统设置中启用 SMTP 邮件服务）
export async function sendCode(email) {
  let res
  try {
    res = await fetch(getApiBase() + '/api/auth/send-code', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: (email || '').trim() })
    })
  } catch (e) {
    throw new Error('无法连接服务器：' + (e.message || e))
  }
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const detail = data && data.detail
    if (typeof detail === 'string') throw new Error(detail)
    if (Array.isArray(detail) && detail.length) throw new Error(detail[0].msg || '发送失败')
    throw new Error('发送失败')
  }
  return data
}

export function logout() {
  const storage = getAuthStorage()
  storage.removeItem(TOKEN_KEY)
  storage.removeItem(USER_KEY)
}

// 兼容旧调用：返回当前登录用户（含 username/nickname/role/id 等），未登录返回 null。
export function getConfig() {
  const raw = getAuthStorage().getItem(USER_KEY)
  if (!raw) return null
  try {
    return JSON.parse(raw)
  } catch {
    return null
  }
}

export function getUser() {
  return getConfig()
}

// 更新本地缓存的当前用户信息（个人中心保存资料后同步侧边栏/顶部展示）
export function updateCachedUser(user) {
  if (!user) return
  try {
    getAuthStorage().setItem(USER_KEY, JSON.stringify(user))
  } catch {
    /* 忽略存储异常 */
  }
}

export function getUserId() {
  const u = getConfig()
  return u && u.id ? String(u.id) : ''
}
