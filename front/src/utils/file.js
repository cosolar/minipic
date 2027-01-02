import SparkMD5 from 'spark-md5'
import { getServerOrigin } from './desktop'

export function calculateMD5(file, onProgress) {
  return new Promise((resolve, reject) => {
    const chunkSize = 2 * 1024 * 1024
    const chunks = Math.ceil(file.size / chunkSize)
    const spark = new SparkMD5.ArrayBuffer()
    const reader = new FileReader()
    let currentChunk = 0
    reader.onload = (e) => {
      spark.append(e.target.result)
      currentChunk++
      if (onProgress) onProgress(currentChunk / chunks)
      if (currentChunk < chunks) loadNext()
      else resolve(spark.end())
    }
    reader.onerror = () => reject(new Error('文件读取失败'))
    function loadNext() {
      const start = currentChunk * chunkSize
      reader.readAsArrayBuffer(file.slice(start, Math.min(start + chunkSize, file.size)))
    }
    loadNext()
  })
}

export function getFileExtension(file) {
  const name = file instanceof File ? file.name : String(file)
  const idx = name.lastIndexOf('.')
  // 无扩展名时返回空串；返回 'jpg' 会让调用方误判文件类型
  if (idx === -1 || idx === name.length - 1) return ''
  const ext = name.substring(idx + 1).toLowerCase()
  // 超长/含路径分隔符的不视为扩展名
  return ext.length <= 8 && !/[\/\\]/.test(ext) ? ext : ''
}

export function getExtFromKey(key) {
  const idx = key.lastIndexOf('.')
  if (idx === -1) return ''
  return key.substring(idx + 1).toLowerCase()
}

export function getFileNameFromKey(key) {
  const parts = key.split('/')
  return parts[parts.length - 1]
}

export function formatFileSize(bytes) {
  if (!bytes && bytes !== 0) return '-'
  if (bytes < 0) return '-'
  const KB = 1024
  const MB = KB * 1024
  const GB = MB * 1024
  const TB = GB * 1024
  if (bytes < KB) return bytes + ' B'
  if (bytes < MB) return (bytes / KB).toFixed(1) + ' KB'
  if (bytes < GB) return (bytes / MB).toFixed(2) + ' MB'
  if (bytes < TB) return (bytes / GB).toFixed(2) + ' GB'
  return (bytes / TB).toFixed(2) + ' TB'
}

export function formatDate(date) {
  return new Date(date).toLocaleString('zh-CN', {
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit'
  })
}

export function isToday(date) {
  const d = new Date(date)
  const now = new Date()
  return d.getFullYear() === now.getFullYear() &&
    d.getMonth() === now.getMonth() &&
    d.getDate() === now.getDate()
}

export function buildUploadPath(config, md5Hash, extName) {
  const year = new Date().getFullYear().toString()
  return config.uploadPathPattern
    .replace('{year}', year)
    .replace('{md5}', md5Hash)
    .replace('{extName}', extName)
}

export function buildPublicUrl(config, path) {
  return config.outputUrlPattern.replace('{path}', config.bucketName + '/' + path)
}

// 跟随当前浏览器访问地址生成 MiniPic 代理外链：{当前源}/proxy/plain/{桶名}/{文件路径}
// 不再使用数据库中按旧 output_url_pattern 存好的绝对域名（如 oss.towao.com）
export function proxyFileUrl(obj, origin) {
  if (!obj) return ''
  const bucket = obj.bucket || ''
  const key = obj.object_key || obj.Key || ''
  if (!bucket || !key) return obj.url || ''
  const base = String(origin || getServerOrigin() || '').replace(/\/$/, '')
  const encodedKey = String(key).split('/').map(encodeURIComponent).join('/')
  return `${base}/proxy/plain/${encodeURIComponent(bucket)}/${encodedKey}`
}

export function validateFile(file, maxFileSize) {
  if (file.size > maxFileSize) return { valid: false, error: `文件过大，最大支持 ${formatFileSize(maxFileSize)}` }
  if (file.size === 0) return { valid: false, error: '文件为空' }
  const ext = getFileExtension(file)
  const supportedMimes = Object.values(CONTENT_TYPE_MAP)
  const isImageMime = supportedMimes.includes(file.type) || file.type.startsWith('image/')
  if (!isImageMime && !SUPPORTED_EXTENSIONS.includes(ext)) return { valid: false, error: '不支持该格式' }
  return { valid: true }
}

export const CONTENT_TYPE_MAP = {
  'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'png': 'image/png',
  'gif': 'image/gif', 'webp': 'image/webp', 'svg': 'image/svg+xml', 'bmp': 'image/bmp'
}

export const SUPPORTED_EXTENSIONS = Object.keys(CONTENT_TYPE_MAP)