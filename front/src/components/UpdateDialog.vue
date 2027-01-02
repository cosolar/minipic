<template>
  <Teleport to="body">
    <Transition name="upd-fade">
      <div v-if="updateDialog.visible" class="upd-mask" @click.self="onClose">
        <div class="upd-card" role="dialog" aria-modal="true" :aria-label="`发现新版本 v${updateDialog.version}`">
          <div class="upd-head">
            <span class="upd-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M12 3v12" />
                <path d="M7 11l5 5 5-5" />
                <path d="M5 20h14" />
              </svg>
            </span>
            <div class="upd-head-text">
              <h3>发现新版本 <span class="upd-ver">v{{ updateDialog.version }}</span></h3>
              <p>建议立即更新，获取最新功能与问题修复</p>
            </div>
            <button type="button" class="upd-close" :disabled="updateDialog.downloading" title="关闭" @click="onClose">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <line x1="6" y1="6" x2="18" y2="18" />
                <line x1="18" y1="6" x2="6" y2="18" />
              </svg>
            </button>
          </div>

          <div class="upd-body">
            <div v-if="renderedBody" class="upd-markdown" v-html="renderedBody" @click="onMarkdownClick"></div>
            <p v-else class="upd-empty">包含性能优化与问题修复，安装完成后应用会自动重启。</p>
          </div>

          <div v-if="updateDialog.downloading" class="upd-progress">
            <div class="upd-progress-track">
              <span class="upd-progress-bar" :style="{ width: updateDialog.progress + '%' }"></span>
            </div>
            <span class="upd-progress-text">
              {{ updateDialog.progress >= 100 ? '安装中，即将重启应用…' : `正在下载更新 ${updateDialog.progress}%` }}
            </span>
          </div>

          <div v-if="updateDialog.error" class="upd-error">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="9" />
              <line x1="12" y1="8" x2="12" y2="13" />
              <circle cx="12" cy="16.5" r="0.8" fill="currentColor" stroke="none" />
            </svg>
            <span>{{ updateDialog.error }}</span>
          </div>

          <div class="upd-foot">
            <button type="button" class="upd-btn ghost" :disabled="updateDialog.downloading" @click="onClose">稍后再说</button>
            <button type="button" class="upd-btn primary" :disabled="updateDialog.downloading" @click="onConfirm">
              <span v-if="updateDialog.downloading" class="upd-spinner"></span>
              <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M12 4v11" />
                <path d="M7.5 11.5 12 16l4.5-4.5" />
                <path d="M5 20h14" />
              </svg>
              <span>
                {{
                  updateDialog.downloading
                    ? (updateDialog.progress >= 100 ? '正在安装…' : '正在下载…')
                    : (updateDialog.error ? '重试更新' : '立即更新')
                }}
              </span>
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { computed } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import { updateDialog, closeUpdateDialog, confirmUpdateInstall } from '../utils/desktopBridge'

marked.setOptions({ gfm: true, breaks: true })

const renderedBody = computed(() => {
  const raw = (updateDialog.body || '').trim()
  if (!raw) return ''
  const html = marked.parse(raw)
  return DOMPurify.sanitize(html, {
    USE_PROFILES: { html: true },
    FORBID_TAGS: ['style', 'script', 'iframe', 'form', 'input', 'button'],
    FORBID_ATTR: ['style', 'onerror', 'onload'],
  })
})

function onClose() {
  closeUpdateDialog()
}

function onConfirm() {
  confirmUpdateInstall()
}

function onMarkdownClick(e) {
  const link = e.target && e.target.closest ? e.target.closest('a') : null
  if (!link) return
  e.preventDefault()
  const href = link.getAttribute('href')
  if (!href) return
  window.open(href, '_blank', 'noopener,noreferrer')
}
</script>

<style scoped>
.upd-mask {
  position: fixed;
  inset: 0;
  z-index: 3000;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: rgba(15, 23, 42, 0.46);
  backdrop-filter: blur(5px);
}
.upd-card {
  width: min(580px, 100%);
  max-height: min(82vh, 760px);
  display: flex;
  flex-direction: column;
  background: var(--bg-card);
  border: 1px solid var(--border-default);
  border-radius: 20px;
  box-shadow: var(--shadow-lg);
  overflow: hidden;
}
.upd-head {
  display: flex;
  align-items: flex-start;
  gap: 13px;
  padding: 20px 22px 14px;
}
.upd-icon {
  width: 42px;
  height: 42px;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 13px;
  color: #fff;
  background: linear-gradient(135deg, #2f8cff 0%, #1f6fff 55%, #1559d6 100%);
  box-shadow: 0 6px 16px rgba(31, 111, 255, 0.28);
}
.upd-icon svg { width: 21px; height: 21px; }
.upd-head-text { flex: 1; min-width: 0; }
.upd-head-text h3 {
  margin: 1px 0 4px;
  font-size: 16px;
  font-weight: 650;
  color: var(--text-primary);
  line-height: 1.4;
}
.upd-ver {
  display: inline-block;
  margin-left: 4px;
  padding: 1px 8px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  color: #1677ff;
  background: rgba(22, 119, 255, 0.1);
  vertical-align: 1px;
}
.upd-head-text p {
  margin: 0;
  font-size: 12.5px;
  color: var(--text-tertiary);
  line-height: 1.5;
}
.upd-close {
  width: 30px;
  height: 30px;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: 9px;
  background: transparent;
  color: var(--text-tertiary);
  cursor: pointer;
  transition: all 0.15s ease;
}
.upd-close:hover:not(:disabled) {
  background: var(--bg-hover);
  color: var(--text-primary);
}
.upd-close:disabled { opacity: 0.4; cursor: not-allowed; }
.upd-close svg { width: 17px; height: 17px; }

.upd-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 4px 22px 14px;
  overscroll-behavior: contain;
}
.upd-empty {
  margin: 4px 0;
  font-size: 13.5px;
  color: var(--text-secondary);
  line-height: 1.7;
}

.upd-markdown {
  font-size: 13.5px;
  line-height: 1.75;
  color: var(--text-secondary);
  word-break: break-word;
}
.upd-markdown :deep(> :first-child) { margin-top: 0; }
.upd-markdown :deep(> :last-child) { margin-bottom: 0; }
.upd-markdown :deep(h1),
.upd-markdown :deep(h2) {
  margin: 16px 0 8px;
  padding-bottom: 7px;
  font-size: 15px;
  font-weight: 650;
  color: var(--text-primary);
  border-bottom: 1px solid var(--border-subtle, var(--border-default));
  line-height: 1.45;
}
.upd-markdown :deep(h3) {
  margin: 15px 0 7px;
  font-size: 13.5px;
  font-weight: 650;
  color: var(--text-primary);
  line-height: 1.45;
}
.upd-markdown :deep(h4) {
  margin: 12px 0 6px;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
}
.upd-markdown :deep(p) { margin: 0 0 10px; }
.upd-markdown :deep(ul),
.upd-markdown :deep(ol) {
  margin: 0 0 11px;
  padding-left: 20px;
}
.upd-markdown :deep(li) { margin: 4px 0; }
.upd-markdown :deep(li::marker) { color: #1677ff; }
.upd-markdown :deep(strong) { color: var(--text-primary); font-weight: 650; }
.upd-markdown :deep(em) { color: var(--text-primary); }
.upd-markdown :deep(a) {
  color: #1677ff;
  text-decoration: underline;
  text-underline-offset: 2px;
  word-break: break-all;
}
.upd-markdown :deep(a:hover) { color: #0d5fd6; }
.upd-markdown :deep(code) {
  padding: 1px 6px;
  border-radius: 6px;
  border: 1px solid var(--border-subtle, var(--border-default));
  background: var(--bg-elevated);
  color: #2563eb;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12.5px;
}
.upd-markdown :deep(pre) {
  margin: 10px 0 12px;
  padding: 12px 14px;
  border-radius: 12px;
  border: 1px solid var(--border-default);
  background: var(--bg-elevated);
  overflow-x: auto;
  line-height: 1.65;
}
.upd-markdown :deep(pre code) {
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-primary);
  font-size: 12.5px;
  white-space: pre;
}
.upd-markdown :deep(blockquote) {
  margin: 10px 0;
  padding: 2px 0 2px 12px;
  border-left: 3px solid #1677ff;
  color: var(--text-tertiary);
}
.upd-markdown :deep(hr) {
  margin: 14px 0;
  border: none;
  border-top: 1px solid var(--border-default);
}
.upd-markdown :deep(table) {
  width: 100%;
  margin: 10px 0;
  border-collapse: collapse;
  font-size: 12.5px;
}
.upd-markdown :deep(th),
.upd-markdown :deep(td) {
  padding: 6px 10px;
  border: 1px solid var(--border-default);
  text-align: left;
}
.upd-markdown :deep(th) {
  background: var(--bg-elevated);
  color: var(--text-primary);
  font-weight: 600;
}
.upd-markdown :deep(img) { max-width: 100%; border-radius: 10px; }

.upd-progress {
  padding: 2px 22px 10px;
}
.upd-progress-track {
  height: 7px;
  border-radius: 999px;
  background: var(--bg-elevated);
  overflow: hidden;
}
.upd-progress-bar {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #2f8cff, #1559d6);
  transition: width 0.2s ease;
}
.upd-progress-text {
  display: block;
  margin-top: 7px;
  font-size: 12px;
  color: var(--text-tertiary);
  text-align: right;
}

.upd-error {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 0 22px 10px;
  padding: 9px 12px;
  border-radius: 10px;
  border: 1px solid rgba(239, 68, 68, 0.22);
  background: rgba(239, 68, 68, 0.08);
  color: #dc2626;
  font-size: 12.5px;
  line-height: 1.55;
}
.upd-error svg { width: 15px; height: 15px; flex-shrink: 0; margin-top: 1px; }

.upd-foot {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  padding: 12px 22px 18px;
  border-top: 1px solid var(--border-subtle, var(--border-default));
}
.upd-btn {
  height: 38px;
  padding: 0 18px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  border-radius: 10px;
  font-size: 13.5px;
  font-weight: 600;
  font-family: inherit;
  cursor: pointer;
  transition: all 0.16s ease;
}
.upd-btn:disabled { opacity: 0.65; cursor: not-allowed; }
.upd-btn svg { width: 15px; height: 15px; }
.upd-btn.ghost {
  background: var(--bg-elevated);
  border: 1px solid var(--border-default);
  color: var(--text-secondary);
}
.upd-btn.ghost:hover:not(:disabled) {
  background: var(--bg-hover);
  border-color: var(--border-strong, var(--border-default));
  color: var(--text-primary);
}
.upd-btn.primary {
  border: 1px solid transparent;
  background: linear-gradient(135deg, #2f8cff 0%, #1f6fff 60%, #1559d6 100%);
  color: #fff;
  box-shadow: 0 5px 14px rgba(31, 111, 255, 0.28);
}
.upd-btn.primary:hover:not(:disabled) {
  filter: brightness(1.06);
  transform: translateY(-1px);
}
.upd-spinner {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  border: 2px solid rgba(255, 255, 255, 0.4);
  border-top-color: #fff;
  animation: updSpin 0.8s linear infinite;
}
@keyframes updSpin { to { transform: rotate(360deg); } }

.upd-fade-enter-active,
.upd-fade-leave-active { transition: opacity 0.18s ease; }
.upd-fade-enter-active .upd-card,
.upd-fade-leave-active .upd-card { transition: transform 0.18s ease, opacity 0.18s ease; }
.upd-fade-enter-from,
.upd-fade-leave-to { opacity: 0; }
.upd-fade-enter-from .upd-card,
.upd-fade-leave-to .upd-card { transform: translateY(10px) scale(0.98); opacity: 0; }
</style>
