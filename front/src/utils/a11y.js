/**
 * 无障碍增强（兜底）：
 * - 纯图标按钮只有 title 时，同步补充 aria-label（读屏可读到按钮用途）；
 * - 按钮 / 链接内的装饰性 SVG 标记 aria-hidden="true" 与 focusable="false"，避免被读屏重复朗读。
 * 通过 MutationObserver 处理 Vue 动态渲染的节点，无需逐处修改模板。
 */
const INTERACTIVE_SELECTOR = 'button, [role="button"], a[href]'

function enhanceElement(el) {
  if (!el || el.nodeType !== 1) return
  const targets = []
  if (el.matches && el.matches(INTERACTIVE_SELECTOR)) targets.push(el)
  if (el.querySelectorAll) {
    targets.push(...el.querySelectorAll(INTERACTIVE_SELECTOR))
  }
  for (const target of targets) {
    const text = (target.textContent || '').trim()
    const title = target.getAttribute('title')
    if (!text && title && !target.getAttribute('aria-label') && !target.getAttribute('aria-labelledby')) {
      target.setAttribute('aria-label', title)
    }
    for (const icon of target.querySelectorAll('svg')) {
      if (icon.hasAttribute('aria-label') || icon.hasAttribute('aria-hidden')) continue
      // 保留带 <title> 语义的 SVG，其余视为装饰性图标
      if (!icon.querySelector('title')) {
        icon.setAttribute('aria-hidden', 'true')
        icon.setAttribute('focusable', 'false')
      }
    }
  }
}

export function initA11yEnhancer() {
  if (typeof window === 'undefined' || typeof MutationObserver === 'undefined') return
  const start = () => {
    enhanceElement(document.body)
    let scheduled = false
    const queued = new Set()
    const flush = () => {
      scheduled = false
      for (const node of queued) enhanceElement(node)
      queued.clear()
    }
    const observer = new MutationObserver((records) => {
      for (const record of records) {
        for (const node of record.addedNodes) {
          if (node.nodeType === 1) queued.add(node)
        }
      }
      if (queued.size && !scheduled) {
        scheduled = true
        window.requestAnimationFrame(flush)
      }
    })
    observer.observe(document.body, { childList: true, subtree: true })
  }
  if (document.body) start()
  else window.addEventListener('DOMContentLoaded', start, { once: true })
}
