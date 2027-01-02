// JWT 有效期判断：前端解析 token payload 的 exp，避免用过期 token 误判为已登录。
export function isTokenExpired(token, skewSeconds = 30) {
  if (!token) return true
  try {
    const part = token.split('.')[1]
    if (!part) return false
    const json = atob(part.replace(/-/g, '+').replace(/_/g, '/'))
    const payload = JSON.parse(json)
    if (!payload || !payload.exp) return false
    // 提前 skewSeconds 秒视为过期，避免临界点请求被 401
    return Date.now() >= (payload.exp - skewSeconds) * 1000
  } catch {
    return false
  }
}
