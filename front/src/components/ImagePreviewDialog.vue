<template>
    <!-- 图片预览弹窗 -->
    <el-dialog v-model="visible" width="960px" destroy-on-close class="preview-dialog" :show-close="false" align-center>
      <div v-if="previewObj" class="preview-container">
        <!-- 自定义头部 -->
        <div class="preview-header">
          <div class="preview-header-left">
            <div class="preview-header-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>
            </div>
            <span class="preview-header-title" :title="getFileName(previewObj)">{{ getFileName(previewObj) }}</span>
          </div>
          <button class="preview-close-btn" @click="visible = false">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
          </button>
        </div>

        <div class="preview-body">
          <!-- 左侧：图片预览 -->
          <div
            class="preview-media"
            :class="{ 'is-dragging': previewDragging, 'is-zoomed': previewZoom > 1 }"
            @wheel="onPreviewWheel"
            @mousedown="onPreviewDragStart"
            @mousemove="onPreviewDragMove"
            @mouseup="onPreviewDragEnd"
            @mouseleave="onPreviewDragEnd"
          >
            <video
              v-if="isVideo(previewObj) && !previewObj._imgerror"
              :src="getFullUrl(previewObj)"
              class="preview-video"
              controls
              playsinline
              preload="metadata"
              @error="() => { previewObj._imgerror = true }"
              @loadedmetadata="onMediaLoad"
            ></video>
            <img
              v-else-if="isImage(previewObj) && !previewObj._imgerror"
              :src="getPreviewSrc(previewObj)"
              alt=""
              :style="{ transform: `translate(${previewOffsetX}px, ${previewOffsetY}px) scale(${previewZoom})` }"
              @error="() => { previewObj._imgerror = true }"
              @load="onMediaLoad"
            >
            <div v-if="(!isImage(previewObj) && !isVideo(previewObj)) || previewObj._imgerror" class="preview-media-placeholder">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>
              <span v-if="previewObj._imgerror">图片加载失败，可尝试新标签页打开或下载</span>
              <span v-else>{{ getExt(previewObj).toUpperCase() }}</span>
            </div>

            <!-- 缩放控制栏 -->
            <div v-if="isImage(previewObj) && !previewObj._imgerror" class="preview-zoom-bar">
              <button class="zoom-btn" @click="zoomOut" :disabled="previewZoom <= 0.2" title="缩小">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><line x1="5" y1="12" x2="19" y2="12"/></svg>
              </button>
              <span class="zoom-level" @click="resetPreviewZoom" title="点击重置">{{ Math.round(previewZoom * 100) }}%</span>
              <button class="zoom-btn" @click="zoomIn" :disabled="previewZoom >= 8" title="放大">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
              </button>
              <span class="zoom-divider"></span>
              <button class="zoom-btn" @click="resetPreviewZoom" title="重置">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/></svg>
              </button>
            </div>

            <!-- 拖拽提示 -->
            <div v-if="previewZoom > 1" class="preview-drag-hint">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="width:12px;height:12px"><polyline points="5 9 2 12 5 15"/><polyline points="9 5 12 2 15 5"/><polyline points="15 19 12 22 9 19"/><polyline points="19 9 22 12 19 15"/><line x1="2" y1="12" x2="22" y2="12"/><line x1="12" y1="2" x2="12" y2="22"/></svg>
              <span>拖拽移动</span>
            </div>
          </div>

          <!-- 右侧：信息面板 -->
          <div class="preview-side">
            <!-- 操作按钮组 -->
            <div class="preview-actions">
              <button class="preview-action-btn pa-download" :class="{ 'is-loading': downloadingId !== null }" :disabled="downloadingId !== null" @click="downloadFile(previewObj)">
                <svg v-if="downloadingId === null" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m21 15v4a2 2 0 0 1-2 2h5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
                <svg v-else class="loading-spin" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M21 12a9 9 0 1 1-6.219-8.56"/></svg>
                <span>{{ downloadingId !== null ? '下载中...' : '下载' }}</span>
              </button>
              <button class="preview-action-btn pa-open" @click="openInNewTab(getFullUrl(previewObj))">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m18 13v6a2 2 0 0 1-2 2h5a2 2 0 0 1-2-2v8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>
                <span>新标签打开</span>
              </button>
              <button class="preview-action-btn pa-rename" @click="emit('rename', obj)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
                <span>重命名</span>
              </button>
              <button class="preview-action-btn pa-delete" @click="emit('delete', obj)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>
                <span>删除</span>
              </button>
            </div>

            <!-- 文件信息卡片 -->
            <div class="preview-info-card">
              <div class="preview-info-item">
                <span class="preview-info-label">大小</span>
                <span class="preview-info-value">{{ formatFileSize(previewObj.size) }}</span>
              </div>
              <div class="preview-info-item">
                <span class="preview-info-label">类型</span>
                <span class="preview-info-value"><span class="info-badge">{{ getExt(previewObj).toUpperCase() || '未知' }}</span></span>
              </div>
              <div class="preview-info-item">
                <span class="preview-info-label">分辨率</span>
                <span class="preview-info-value">{{ resolutionText }}</span>
              </div>
              <div class="preview-info-item">
                <span class="preview-info-label">上传时间</span>
                <span class="preview-info-value">{{ formatDate(previewObj.created_at) }}</span>
              </div>
              <div class="preview-info-item">
                <span class="preview-info-label">上传人</span>
                <span class="preview-info-value preview-info-owner" :title="uploaderText">{{ uploaderText }}</span>
              </div>
              <div class="preview-info-item">
                <span class="preview-info-label">存储桶</span>
                <span class="preview-info-value preview-info-path" :title="previewObj.bucket">{{ previewObj.bucket || '默认' }}</span>
              </div>
            </div>

            <!-- 链接分享区 -->
            <div class="preview-links-section">
              <div class="preview-links-header">
                <span class="preview-links-title">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="width:13px;height:13px"><path d="m10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="m14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>
                  分享链接
                </span>
              </div>
              <div class="preview-link-tabs">
                <button
                  v-for="(link, i) in previewLinks"
                  :key="link.label"
                  class="preview-tab"
                  :class="{ 'is-active': activeLinkTab === i }"
                  @click="activeLinkTab = i"
                >{{ link.label }}</button>
              </div>
              <div class="preview-link-content">
                <code class="preview-link-code">{{ previewLinks[activeLinkTab]?.value }}</code>
                <button class="preview-copy-btn" @click="copyText(previewLinks[activeLinkTab]?.value)">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"/><path d="m5 15h4a2 2 0 0 1-2-2v4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
                  <span>复制</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </el-dialog>

</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { message } from '../utils/message'
import { formatFileSize, formatDate, proxyFileUrl } from '../utils/file'
import { getToken } from '../utils/api'
import { getApiBase } from '../utils/desktop'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  obj: { type: Object, default: null },
})
const emit = defineEmits(['update:modelValue', 'rename', 'delete'])

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v),
})
const previewObj = computed(() => props.obj)

const activeLinkTab = ref(0)
const previewZoom = ref(1)
const previewOffsetX = ref(0)
const previewOffsetY = ref(0)
const previewDragging = ref(false)
const downloadingId = ref(null)
// 图片/视频实际解码后的尺寸：旧数据缺少 width/height 时用自然尺寸兜底
const naturalSize = ref({ width: 0, height: 0 })

const uploaderText = computed(() => {
  const name = (previewObj.value?.owner_name || '').trim()
  return name || 'SYSTEM'
})

const resolutionText = computed(() => {
  const o = previewObj.value
  const w = Number(o?.width) || naturalSize.value.width
  const h = Number(o?.height) || naturalSize.value.height
  return w > 0 && h > 0 ? `${w} × ${h}` : '未知'
})

function onMediaLoad(e) {
  const el = e?.target
  const w = Number(el?.naturalWidth || el?.videoWidth || 0)
  const h = Number(el?.naturalHeight || el?.videoHeight || 0)
  if (w > 0 && h > 0) naturalSize.value = { width: w, height: h }
}

const previewLinks = computed(() => {
  if (!previewObj.value) return []
  const url = getFullUrl(previewObj.value)
  const name = getFileName(previewObj.value)
  return [
    { label: 'url', value: url },
    { label: 'markdown', value: `![${name}](${url})` },
    { label: 'html', value: `<img src="${url}" alt="${name}">` },
    { label: 'bbcode', value: `[img]${url}[/img]` }
  ]
})

function isImage(obj) {
  const ext = (obj?.ext || '').toLowerCase()
  // heic/heif：浏览器普遍不能直接解码原图，预览时改用派生版本（/v/{id}/medium）
  return ['jpg', 'jpeg', 'png', 'gif', 'webp', 'svg', 'bmp', 'avif', 'heic', 'heif'].includes(ext)
}
function isVideo(obj) {
  const ext = (obj?.ext || '').toLowerCase()
  return ['mp4', 'mov', 'webm', 'm4v'].includes(ext)
}
function getPreviewSrc(obj) {
  const ext = (obj?.ext || '').toLowerCase()
  if (ext === 'heic' || ext === 'heif') return `/v/${obj.id}/medium`
  return getFullUrl(obj)
}
function getExt(obj) {
  return (obj?.ext || '').toLowerCase()
}
function getFileName(obj) {
  return obj?.original_name || obj?.file_name || (obj?.object_key || '').split('/').pop() || ''
}
function getFullUrl(obj) {
  return proxyFileUrl(obj)
}

function resetView() {
  activeLinkTab.value = 0
  previewZoom.value = 1
  previewOffsetX.value = 0
  previewOffsetY.value = 0
  previewDragging.value = false
  naturalSize.value = { width: 0, height: 0 }
}
// 每次打开新图片时重置缩放与标签页
watch(() => [props.modelValue, props.obj?.id], ([open]) => {
  if (open) resetView()
})

function onPreviewWheel(e) {
  e.preventDefault()
  const delta = e.deltaY > 0 ? -0.1 : 0.1
  let newZoom = previewZoom.value + delta
  newZoom = Math.max(0.2, Math.min(8, newZoom))
  previewZoom.value = Math.round(newZoom * 100) / 100
}
function resetPreviewZoom() {
  previewZoom.value = 1
  previewOffsetX.value = 0
  previewOffsetY.value = 0
}
function zoomIn() {
  previewZoom.value = Math.min(8, Math.round((previewZoom.value + 0.2) * 100) / 100)
}
function zoomOut() {
  previewZoom.value = Math.max(0.2, Math.round((previewZoom.value - 0.2) * 100) / 100)
}

let dragStartX = 0
let dragStartY = 0
let dragOffsetStartX = 0
let dragOffsetStartY = 0
function onPreviewDragStart(e) {
  if (previewZoom.value <= 1) return
  previewDragging.value = true
  dragStartX = e.clientX
  dragStartY = e.clientY
  dragOffsetStartX = previewOffsetX.value
  dragOffsetStartY = previewOffsetY.value
  e.preventDefault()
}
function onPreviewDragMove(e) {
  if (!previewDragging.value) return
  previewOffsetX.value = dragOffsetStartX + (e.clientX - dragStartX)
  previewOffsetY.value = dragOffsetStartY + (e.clientY - dragStartY)
}
function onPreviewDragEnd() {
  previewDragging.value = false
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text)
    message.success('已复制到剪贴板')
  } catch {
    message.error('复制失败')
  }
}

async function downloadFile(obj) {
  if (downloadingId.value !== null) return
  const apiBase = getApiBase()
  const fileName = getFileName(obj)
  downloadingId.value = obj.id
  try {
    const res = await fetch(apiBase + '/api/files/' + obj.id + '/download', {
      headers: { 'authorization': 'bearer ' + getToken() },
    })
    if (!res.ok) throw new Error('http ' + res.status)
    const blob = await res.blob()
    const blobUrl = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = blobUrl
    a.download = fileName
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    setTimeout(() => URL.revokeObjectURL(blobUrl), 1000)
    message.success('下载成功')
  } catch (e) {
    message.error('下载失败: ' + (e.message || e))
  } finally {
    downloadingId.value = null
  }
}

function openInNewTab(url) {
  window.open(url, '_blank')
}
</script>

<style scoped>
/* 预览弹窗占位符 */
.preview-media-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 16px;
  height: 100%;
  min-height: 400px;
  background: var(--bg-hover);
}
.preview-media-placeholder svg {
  width: 64px;
  height: 64px;
  color: var(--text-tertiary);
  opacity: 0.3;
}
.preview-media-placeholder span {
  font-size: 14px;
  color: var(--text-tertiary);
  font-weight: 500;
}

/* ===== 预览弹窗 ===== */
/* el-dialog 覆盖样式见文件末尾全局 style 块 */

.preview-container {
  overflow: hidden;
  border-radius: 16px;
}

/* 自定义头部 */
.preview-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 18px;
  border-bottom: 1px solid var(--border-subtle);
  background: linear-gradient(180deg, var(--bg-card), var(--bg-elevated));
  flex-shrink: 0;
}
.preview-header-left {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  flex: 1;
}
.preview-header-icon {
  width: 34px;
  height: 34px;
  border-radius: 9px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, rgba(37,99,235,0.15), rgba(14,165,233,0.05));
  color: var(--accent-light);
  flex-shrink: 0;
  box-shadow: 0 2px 8px rgba(37,99,235,0.12);
}
.preview-header-icon svg {
  width: 17px;
  height: 17px;
}
.preview-header-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  letter-spacing: 0.01em;
}
.preview-close-btn {
  width: 34px;
  height: 34px;
  border-radius: 9px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  color: var(--text-secondary);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  transition: all 0.2s ease;
}
.preview-close-btn svg { width: 16px; height: 16px; }
.preview-close-btn:hover {
  background: rgba(239,68,68,0.1);
  border-color: rgba(239,68,68,0.3);
  color: #f87171;
  transform: rotate(90deg);
}

/* 主体 */
.preview-body {
  display: flex;
  gap: 20px;
  padding: 20px;
  align-items: stretch;
}

/* 左侧图片区 */
.preview-media {
  flex: 1 1 56%;
  min-width: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, var(--bg-hover), var(--bg-input));
  border: 1px solid var(--border-subtle);
  border-radius: 14px;
  overflow: hidden;
  min-height: 360px;
  max-height: 64vh;
  position: relative;
}

.preview-media img {
  max-width: 100%;
  max-height: 64vh;
  object-fit: contain;
  display: block;
  transition: transform 0.08s ease-out;
  user-select: none;
  -webkit-user-drag: none;
  pointer-events: none;
}

/* 放大时禁用过渡，拖拽更流畅 */
.preview-media.is-dragging img {
  transition: none;
}

/* 放大后允许拖拽光标 */
.preview-media.is-zoomed {
  cursor: grab;
}
.preview-media.is-zoomed.is-dragging {
  cursor: grabbing;
}

/* 缩放控制栏 */
.preview-zoom-bar {
  position: absolute;
  bottom: 12px;
  left: 50%;
  transform: translatex(-50%);
  display: flex;
  align-items: center;
  gap: 2px;
  padding: 5px 8px;
  background: rgba(0,0,0,0.55);
  backdrop-filter: blur(12px);
  border-radius: 10px;
  border: 1px solid rgba(255,255,255,0.1);
  z-index: 5;
}

.zoom-btn {
  width: 30px;
  height: 30px;
  border: none;
  border-radius: 7px;
  background: transparent;
  color: rgba(255,255,255,0.8);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s ease;
}
.zoom-btn svg { width: 15px; height: 15px; }
.zoom-btn:hover {
  background: rgba(255,255,255,0.15);
  color: #fff;
}
.zoom-btn:active {
  transform: scale(0.92);
}
.zoom-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

.zoom-level {
  font-size: 12px;
  font-weight: 600;
  color: rgba(255,255,255,0.9);
  font-variant-numeric: tabular-nums;
  min-width: 46px;
  text-align: center;
  cursor: pointer;
  padding: 3px 6px;
  border-radius: 5px;
  transition: all 0.15s ease;
}
.zoom-level:hover {
  background: rgba(255,255,255,0.15);
  color: #fff;
}

.zoom-divider {
  width: 1px;
  height: 18px;
  background: rgba(255,255,255,0.15);
  margin: 0 3px;
}

/* 拖拽提示 */
.preview-drag-hint {
  position: absolute;
  top: 12px;
  left: 50%;
  transform: translatex(-50%);
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 4px 10px;
  background: rgba(0,0,0,0.5);
  backdrop-filter: blur(8px);
  border-radius: 8px;
  color: rgba(255,255,255,0.8);
  font-size: 11px;
  font-weight: 500;
  pointer-events: none;
  z-index: 5;
  animation: hint-fade 3s ease forwards;
}

@keyframes hint-fade {
  0% { opacity: 0; transform: translatex(-50%) translatey(-6px); }
  15% { opacity: 1; transform: translatex(-50%) translatey(0); }
  85% { opacity: 1; }
  100% { opacity: 0; }
}

/* 右侧信息区 */
.preview-side {
  flex: 1 1 44%;
  min-width: 280px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* 操作按钮组 */
.preview-actions {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}
.preview-action-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 40px;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s cubic-bezier(0.4,0,0.2,1);
}
.preview-action-btn svg {
  width: 15px;
  height: 15px;
}
.preview-action-btn:hover {
  transform: translatey(-2px);
  box-shadow: 0 4px 12px rgba(0,0,0,0.08);
}
.preview-action-btn:active {
  transform: translatey(0) scale(0.97);
}
.pa-download {
  background: linear-gradient(135deg, rgba(34,197,94,0.1), rgba(34,197,94,0.03));
  border-color: rgba(34,197,94,0.2);
  color: #22c55e;
}
.pa-download:hover { background: linear-gradient(135deg, rgba(34,197,94,0.18), rgba(34,197,94,0.06)); border-color: rgba(34,197,94,0.4); }
.pa-download.is-loading {
  opacity: 0.7;
  cursor: wait;
  pointer-events: none;
}
.loading-spin {
  animation: spin 0.8s linear infinite;
}
@keyframes spin {
  to { transform: rotate(360deg); }
}
.pa-open {
  background: linear-gradient(135deg, rgba(6,182,212,0.1), rgba(6,182,212,0.03));
  border-color: rgba(6,182,212,0.2);
  color: #06b6d4;
}
.pa-open:hover { background: linear-gradient(135deg, rgba(6,182,212,0.18), rgba(6,182,212,0.06)); border-color: rgba(6,182,212,0.4); }
.pa-rename {
  background: linear-gradient(135deg, rgba(245,158,11,0.1), rgba(245,158,11,0.03));
  border-color: rgba(245,158,11,0.2);
  color: #f59e0b;
}
.pa-rename:hover { background: linear-gradient(135deg, rgba(245,158,11,0.18), rgba(245,158,11,0.06)); border-color: rgba(245,158,11,0.4); }
.pa-delete {
  background: linear-gradient(135deg, rgba(239,68,68,0.1), rgba(239,68,68,0.03));
  border-color: rgba(239,68,68,0.2);
  color: #ef4444;
}
.pa-delete:hover { background: linear-gradient(135deg, rgba(239,68,68,0.18), rgba(239,68,68,0.06)); border-color: rgba(239,68,68,0.4); }

/* 文件信息卡片 */
.preview-info-card {
  display: flex;
  flex-direction: column;
  gap: 0;
  background: linear-gradient(135deg, var(--bg-elevated), var(--bg-card));
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  padding: 4px 16px;
}

.preview-info-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid var(--border-subtle);
}
.preview-info-item:last-child {
  border-bottom: none;
}

.preview-info-label {
  font-size: 12px;
  color: var(--text-tertiary);
  flex-shrink: 0;
  min-width: 64px;
  font-weight: 500;
}

.preview-info-value {
  flex: 1;
  min-width: 0;
  font-size: 13px;
  color: var(--text-primary);
  text-align: right;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  font-variant-numeric: tabular-nums;
  font-weight: 500;
}
.preview-info-path {
  font-family: "sf mono", "fira code", monospace;
  font-size: 12px;
  color: var(--accent-light);
  font-weight: 600;
}
.preview-info-owner {
  font-weight: 600;
  color: var(--text-primary);
}
.info-badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 5px;
  background: rgba(37,99,235,0.12);
  color: var(--accent-light);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.03em;
}

/* 链接分享区 */
.preview-links-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.preview-links-header {
  display: flex;
  align-items: center;
}
.preview-links-title {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}
.preview-links-title svg { color: var(--accent-light); }

.preview-link-tabs {
  display: flex;
  gap: 4px;
  padding: 3px;
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: 9px;
}
.preview-tab {
  flex: 1;
  height: 30px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--text-tertiary);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s ease;
}
.preview-tab:hover {
  color: var(--text-primary);
  background: var(--bg-hover);
}
.preview-tab.is-active {
  background: linear-gradient(135deg, var(--accent), var(--accent-light));
  color: #fff;
  box-shadow: 0 2px 8px rgba(37,99,235,0.3);
}

.preview-link-content {
  display: flex;
  gap: 8px;
  align-items: stretch;
}
.preview-link-code {
  flex: 1;
  padding: 10px 12px;
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: 9px;
  font-size: 12px;
  color: var(--text-primary);
  font-family: "sf mono", "fira code", "cascadia code", monospace;
  word-break: break-all;
  max-height: 72px;
  overflow-y: auto;
  line-height: 1.6;
}
.preview-copy-btn {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 0 16px;
  border: none;
  border-radius: 9px;
  background: linear-gradient(135deg, var(--accent), var(--accent-light));
  color: #fff;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s cubic-bezier(0.4,0,0.2,1);
  box-shadow: 0 3px 10px rgba(37,99,235,0.3);
  white-space: nowrap;
  flex-shrink: 0;
}
.preview-copy-btn svg { width: 14px; height: 14px; }
.preview-copy-btn:hover {
  transform: translatey(-2px);
  box-shadow: 0 5px 16px rgba(37,99,235,0.45);
}
.preview-copy-btn:active {
  transform: translatey(0) scale(0.96);
}

/* 窄屏改为上下堆叠 */
@media (max-width: 768px) {
  .preview-body {
    flex-direction: column;
  }
  .preview-media {
    min-height: 240px;
  }
  .preview-info-value {
    text-align: left;
  }
}


.preview-video { max-width: 100%; max-height: 100%; border-radius: 10px; background: #000; display: block; }
</style>

<!-- 全局样式：预览弹窗覆盖（scoped :deep 无法匹配 el-dialog 内部元素） -->
<style>
.el-dialog.preview-dialog {
  margin-top: 8vh !important;
  border-radius: 16px !important;
  overflow: hidden !important;
  box-shadow: 0 24px 64px rgba(0,0,0,0.2) !important;
  padding: 0 !important;
}
.el-dialog.preview-dialog .el-dialog__header {
  display: none !important;
  padding: 0 !important;
  margin: 0 !important;
}
.el-dialog.preview-dialog .el-dialog__headerbtn {
  display: none !important;
}
.el-dialog.preview-dialog .el-dialog__body {
  padding: 0 !important;
  margin: 0 !important;
}
.el-dialog.preview-dialog .el-dialog__title {
  display: none !important;
}
</style>
