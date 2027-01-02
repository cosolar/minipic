export function safeSetItem(key, value, dataRef) {
  try {
    localStorage.setItem(key, value)
  } catch (e) {
    console.warn('localStorage写入失败，尝试清理旧数据:', e)
    if (key === 'minipic_history' && dataRef) {
      while (dataRef.array.length > 0) {
        dataRef.array = dataRef.array.slice(0, Math.ceil(dataRef.array.length / 2))
        try {
          localStorage.setItem(key, JSON.stringify(dataRef.array))
          return
        } catch (_) {}
      }
    } else if (key === 'minipic_my_uploads' && dataRef) {
      const weekAgo = Date.now() - 7 * 24 * 60 * 60 * 1000
      dataRef.array = dataRef.array.filter(u => u.time > weekAgo)
      try {
        localStorage.setItem(key, JSON.stringify(dataRef.array))
        return
      } catch (_) {}
      while (dataRef.array.length > 0) {
        dataRef.array = dataRef.array.slice(0, Math.ceil(dataRef.array.length / 2))
        try {
          localStorage.setItem(key, JSON.stringify(dataRef.array))
          return
        } catch (_) {}
      }
    }
    console.error('localStorage清理后仍无法写入:', key)
  }
}