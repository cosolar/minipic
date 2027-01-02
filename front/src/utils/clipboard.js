// 剪贴板与图床外链格式工具：统一各页面的复制行为与链接格式
import { message } from './message'
import { getServerOrigin } from './desktop'

export async function copyText(text, okMsg = '已复制到剪贴板') {
  if (!text) return false
  try {
    await navigator.clipboard.writeText(text)
    message.success(okMsg)
    return true
  } catch {
    message.error('复制失败')
    return false
  }
}

// 生成一键复制外链的四种格式：URL / Markdown / HTML / BBCode
export function buildShareFormats(url, name = 'image') {
  const safeName = (name || 'image').replace(/[[\]]/g, '')
  return [
    { key: 'url', label: 'URL', value: url },
    { key: 'markdown', label: 'Markdown', value: `![${safeName}](${url})` },
    { key: 'html', label: 'HTML', value: `<img src="${url}" alt="${safeName}">` },
    { key: 'bbcode', label: 'BBCode', value: `[img]${url}[/img]` },
  ]
}

// 把后端返回的相对路径（如 /i/abc）拼成当前站点的绝对地址
export function absoluteUrl(path) {
  if (!path) return ''
  if (/^https?:\/\//i.test(path)) return path
  return getServerOrigin() + (path.startsWith('/') ? path : '/' + path)
}
