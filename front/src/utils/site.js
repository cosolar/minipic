// 站点公开信息（网站名称 / 副标题 / Logo / 页脚 / 邮箱验证开关）：登录页与主界面共享
import { computed, reactive } from 'vue'
import DOMPurify from 'dompurify'
import { apiFetch } from './api'

const SUBTITLE_ALIGN_VALUES = ['left', 'center', 'right', 'justify']
export const DEFAULT_SITE_FOOTER = '© {year} MiniPic · {site_name} · 开源共建'

export const siteInfo = reactive({
  site_name: 'MiniPic',
  site_subtitle: 'MINIPIC',
  site_subtitle_align: 'left',
  site_logo: '',
  site_footer_enabled: true,
  site_footer: '',
  site_footer_text: '',
  email_verify_enabled: false,
  register_enabled: true,
  captcha_enabled: true,
})

// 副标题对齐样式：justify 需要 text-align-last 才能让单行文字两端对齐
export function subtitleAlignStyle(align) {
  const value = SUBTITLE_ALIGN_VALUES.includes(align) ? align : 'left'
  return {
    textAlign: value,
    textAlignLast: value === 'justify' ? 'justify' : 'auto',
  }
}

function escapeHtml(value) {
  return String(value || '').replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]))
}

// 页脚 HTML 白名单净化：允许排版标签、链接与内联样式，过滤 script / on* / javascript: 等风险内容
const FOOTER_SANITIZE_OPTIONS = {
  ALLOWED_TAGS: [
    'span', 'div', 'p', 'a', 'b', 'strong', 'i', 'em', 'u', 's', 'small',
    'sup', 'sub', 'br', 'hr', 'img', 'code',
  ],
  ALLOWED_ATTR: [
    'href', 'target', 'rel', 'title', 'style', 'class', 'src', 'alt', 'width', 'height',
  ],
}

let footerHooksReady = false
function ensureFooterHooks() {
  if (footerHooksReady) return
  footerHooksReady = true
  DOMPurify.addHook('afterSanitizeAttributes', (node) => {
    if (node.tagName === 'A') {
      // 外链默认新窗口打开并防反向劫持；用户显式写了 target 时保留
      const href = node.getAttribute('href') || ''
      if (href && !node.getAttribute('target')) node.setAttribute('target', '_blank')
      if (node.getAttribute('target') === '_blank') {
        node.setAttribute('rel', 'noopener noreferrer')
      }
    }
  })
}

// 页脚模板渲染：支持 HTML、{year} / {site_name} 占位符，兼容纯文本 [文字](https://...) 语法
export function renderFooterHtml(template, siteName) {
  const raw = (template || '').trim() || DEFAULT_SITE_FOOTER
  const replaced = raw
    .replaceAll('{year}', String(new Date().getFullYear()))
    .replaceAll('{site_name}', escapeHtml((siteName || '').trim() || 'MiniPic'))

  let html
  if (/<[a-zA-Z][^>]*>/.test(replaced)) {
    html = replaced
  } else {
    // 纯文本 / Markdown 链接模式：先转义 HTML，再把 [文字](url) 转为 <a>，换行转为 <br>
    html = escapeHtml(replaced)
      .replace(
        /\[([^\]]{1,120})\]\((https?:\/\/[^\s)]{1,500})\)/g,
        '<a href="$2">$1</a>',
      )
      .replace(/\r?\n/g, '<br>')
  }
  ensureFooterHooks()
  return DOMPurify.sanitize(html, FOOTER_SANITIZE_OPTIONS)
}

export const footerHtml = computed(() => {
  if (!siteInfo.site_footer_enabled) return ''
  return renderFooterHtml(siteInfo.site_footer, siteInfo.site_name)
})

let loaded = false

export function applySiteInfo(data) {
  if (!data) return
  siteInfo.site_name = (data.site_name || '').trim() || 'MiniPic'
  siteInfo.site_subtitle = (data.site_subtitle || '').trim() || 'MINIPIC'
  siteInfo.site_subtitle_align = SUBTITLE_ALIGN_VALUES.includes(data.site_subtitle_align)
    ? data.site_subtitle_align
    : 'left'
  siteInfo.site_logo = data.site_logo || ''
  siteInfo.site_footer_enabled = data.site_footer_enabled !== false
  siteInfo.site_footer = (data.site_footer || '').trim()
  siteInfo.site_footer_text = (data.site_footer_text || '').trim()
  siteInfo.email_verify_enabled = !!data.email_verify_enabled
  siteInfo.register_enabled = data.register_enabled !== false
  siteInfo.captcha_enabled = data.captcha_enabled !== false
  document.title = `${siteInfo.site_name} - 新一代轻量化图床服务平台`
}

export async function loadSiteInfo(force = false) {
  if (loaded && !force) return siteInfo
  try {
    const data = await apiFetch('/api/site/info')
    applySiteInfo(data)
    loaded = true
  } catch {
    // 站点信息加载失败时沿用默认品牌，不影响页面使用
  }
  return siteInfo
}
