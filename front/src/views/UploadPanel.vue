<template>
  <div class="upload-panel">
    <div class="upload-card" :class="{ 'has-files': fileList.length > 0 }">
      <!-- 左侧：拖拽上传区 -->
      <div class="upload-left">
        <div
          ref="dropZoneRef"
          class="drop-zone"
          :class="{ 'drag-over': isDragOver }"
          @click="triggerFileInput"
          @dragover.prevent="isDragOver = true"
          @dragleave="isDragOver = false"
          @drop.prevent="handleDrop"
        >
          <div class="drop-zone-inner" :class="{ 'drag-over': isDragOver }">
            <!-- 装饰性背景图形 -->
            <div class="drop-decor" aria-hidden="true">
              <span class="decor-ring decor-1"></span>
              <span class="decor-ring decor-2"></span>
              <span class="decor-dot decor-3"></span>
              <span class="decor-dot decor-4"></span>
            </div>

            <!-- 存储桶与上传模式：由前端指定目标桶，不再写死默认桶 -->
            <div class="upload-config-bar" @click.stop>
              <div class="upload-bucket-bar">
                <span class="ub-icon">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                    <ellipse cx="12" cy="6" rx="7" ry="3" />
                    <path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6" />
                    <path d="M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6" />
                  </svg>
                </span>
                <span class="ub-label">存储桶</span>
                <el-select
                  v-model="selectedBucket"
                  placeholder="选择存储桶"
                  size="default"
                  :loading="bucketLoading"
                  class="upload-bucket-select"
                  @focus="ensureBuckets"
                  @change="onBucketChange"
                >
                  <el-option v-for="b in bucketOptions" :key="b.name" :label="b.name" :value="b.name">
                    <div class="bucket-option">
                      <span class="bucket-option-name">{{ b.name }}</span>
                      <span v-if="b.count != null" class="bucket-option-count">{{ b.count }}</span>
                    </div>
                  </el-option>
                </el-select>
              </div>

              <div class="upload-mode-bar">
                <span class="ub-icon is-upload">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                    <path d="M12 16V4" />
                    <path d="M7.5 8.5 12 4l4.5 4.5" />
                    <path d="M5 19h14" />
                  </svg>
                </span>
                <span class="ub-label">上传方式</span>
                <el-radio-group v-model="uploadMode" size="small" class="upload-mode-group">
                  <el-radio-button value="original">原图上传</el-radio-button>
                  <el-radio-button value="compress">压缩上传</el-radio-button>
                </el-radio-group>
              </div>
            </div>

            <!-- 压缩参数：仅压缩上传时展示，在点击「开始上传」前生效 -->
            <div v-if="uploadMode === 'compress'" class="compress-options" @click.stop>
              <div class="compress-opts-head">
                <div class="compress-title-wrap">
                  <span class="compress-title-icon">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                      <path d="M4 7h9" /><circle cx="16" cy="7" r="2.2" />
                      <path d="M20 12h-9" /><circle cx="8" cy="12" r="2.2" />
                      <path d="M4 17h9" /><circle cx="16" cy="17" r="2.2" />
                    </svg>
                  </span>
                  <div class="compress-title-text">
                    <div class="compress-title-row">
                      <span class="compress-opts-title">压缩参数</span>
                    </div>
                    <p class="compress-subtitle">高效压缩，平衡画质与体积</p>
                  </div>
                </div>
                <div class="compress-presets">
                  <button type="button" class="preset-btn is-balanced" :class="{ active: isPresetActive('balanced') }" @click="applyPreset('balanced')">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3.2 19 9l-7 11.8L5 9z" /></svg>
                    <span>均衡</span>
                  </button>
                  <button type="button" class="preset-btn is-quality" :class="{ active: isPresetActive('quality') }" @click="applyPreset('quality')">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m12 3.5 2.6 5.4 5.9.8-4.3 4.2 1 5.9-5.2-2.8-5.2 2.8 1-5.9-4.3-4.2 5.9-.8z" /></svg>
                    <span>高画质</span>
                  </button>
                  <button type="button" class="preset-btn is-small" :class="{ active: isPresetActive('small') }" @click="applyPreset('small')">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 4C11.5 4 5 8.8 5 15.6c0 1.8.5 3 .5 3S9.2 13 14.6 11c-2.9 3.2-5.6 6.6-6.6 9 8.2 1 12-5.4 12-16z" /></svg>
                    <span>省空间</span>
                  </button>
                </div>
              </div>

              <div class="compress-opts-grid">
                <div class="compress-field is-quality">
                  <label>
                    <span class="cf-icon">
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                        <rect x="3" y="4" width="18" height="16" rx="3" />
                        <circle cx="8.5" cy="9.5" r="1.5" />
                        <path d="m4 17 5-4.5 3.5 3 3-2.5L20 17" />
                      </svg>
                    </span>
                    <span class="cf-label">画质</span>
                    <b>{{ compressOptions.quality }}</b>
                  </label>
                  <el-slider
                    v-model="compressOptions.quality"
                    :min="10"
                    :max="100"
                    :show-tooltip="false"
                    size="small"
                    class="compress-slider"
                  />
                  <div class="compress-slider-legend">
                    <span>更小文件</span>
                    <span class="is-recommended">推荐值</span>
                    <span>更高画质</span>
                  </div>
                </div>

                <div class="compress-field is-size">
                  <label>
                    <span class="cf-icon">
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M6 2v16h16" />
                        <path d="M2 6h16v16" />
                      </svg>
                    </span>
                    <span class="cf-label">最大边长</span>
                    <span class="label-info" title="0 表示不缩放，保留原始尺寸">
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                        <circle cx="12" cy="12" r="9" />
                        <line x1="12" y1="11" x2="12" y2="16" />
                        <circle cx="12" cy="7.8" r="0.9" fill="currentColor" stroke="none" />
                      </svg>
                    </span>
                    <span class="label-tip">0 = 不缩放</span>
                  </label>
                  <el-input-number
                    v-model="compressOptions.maxSide"
                    :min="0"
                    :max="8192"
                    :step="160"
                    size="small"
                    controls-position="right"
                    class="compress-number"
                  />
                  <div class="compress-field-hint">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                      <rect x="3" y="4" width="18" height="12" rx="2" />
                      <path d="M8 20h8" /><path d="M12 16v4" />
                    </svg>
                    <span>{{ maxSideHint }}</span>
                  </div>
                </div>

                <div class="compress-field is-format">
                  <label>
                    <span class="cf-icon">
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                        <polyline points="14 2 14 8 20 8" />
                      </svg>
                    </span>
                    <span class="cf-label">输出格式</span>
                  </label>
                  <div class="compress-format-wrap">
                    <span class="format-badge">{{ formatBadge }}</span>
                    <el-select v-model="compressOptions.format" size="small" class="compress-format">
                      <el-option label="WebP（推荐）" value="webp" />
                      <el-option label="JPEG（无透明）" value="jpeg" />
                      <el-option label="PNG（imagequant 量化）" value="png" />
                      <el-option label="AVIF（体积更小）" value="avif" />
                      <el-option label="保持原格式" value="auto" />
                    </el-select>
                  </div>
                </div>
              </div>

              <div class="compress-tip">
                <span class="tip-icon">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                    <circle cx="12" cy="12" r="9" />
                    <line x1="12" y1="11" x2="12" y2="16" />
                    <circle cx="12" cy="7.8" r="0.9" fill="currentColor" stroke="none" />
                  </svg>
                </span>
                <span>上传前自动压缩后再入库；动图 / SVG 自动跳过，压缩后体积未减小则保留原图。单张超过 {{ compressMaxMb }} MB 时跳过压缩。</span>
                <span class="tip-decor" aria-hidden="true">//</span>
              </div>
            </div>

            <div class="drop-icon-wrap" :class="{ bouncing: isDragOver }">
              <div class="drop-icon-ring"></div>
              <div class="drop-icon">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
                  <polyline points="17 8 12 3 7 8"/>
                  <line x1="12" y1="3" x2="12" y2="15"/>
                </svg>
              </div>
            </div>

            <h3 class="drop-title">
              拖拽文件到此处
            </h3>
            <p class="drop-or">或 <span class="text-link" @click.stop="triggerFileInput">点击选择文件</span></p>
            <p class="drop-subtitle">支持粘贴图片（Ctrl + V）上传</p>

            <div class="upload-actions" @click.stop>
              <button class="btn-upload-primary" @click="triggerFileInput">
                <svg class="btn-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
                  <polyline points="17 8 12 3 7 8"/>
                  <line x1="12" y1="3" x2="12" y2="15"/>
                </svg>
                <span>选择文件</span>
              </button>
              <button class="btn-upload-secondary" @click="handlePasteClick">
                <svg class="btn-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/>
                  <rect x="8" y="2" width="8" height="4" rx="1" ry="1"/>
                </svg>
                <span>粘贴上传</span>
              </button>
              <button class="btn-upload-secondary" @click="handlePasteClick">
                <svg class="btn-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <rect x="9" y="9" width="13" height="13" rx="2" ry="2"/>
                  <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>
                </svg>
                <span>从剪贴板上传</span>
              </button>
            </div>

            <div class="format-badges">
              <span class="fmt-badge">JPG</span>
              <span class="fmt-badge">PNG</span>
              <span class="fmt-badge">GIF</span>
              <span class="fmt-badge">WebP</span>
              <span class="fmt-badge">AVIF</span>
              <span class="fmt-badge">SVG</span>
            </div>
            <p class="upload-hint">
              单文件最大 <b>{{ maxFileSizeText }}</b>
            </p>
          </div>
        </div>
      </div>

      <!-- 右侧：上传队列 -->
      <div v-if="fileList.length > 0" class="upload-right">
        <div class="queue-card">
          <div class="queue-header">
            <div class="queue-title-wrap">
              <div class="queue-title-icon">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
              </div>
              <span class="queue-title">上传队列</span>
              <span class="queue-count">{{ doneCount }}/{{ fileList.length }}</span>
            </div>
            <div class="queue-status" :class="queueStatusClass">
              <i class="status-dot"></i>{{ queueStatusText }}
            </div>
          </div>

          <div class="queue-list">
            <transition-group name="queue-anim">
            <div
              v-for="item in fileList"
              :key="item.id"
              class="queue-item"
              :class="{ 'is-uploading': item.status === 'uploading', 'is-done': item.status === 'done', 'is-error': item.status === 'error', 'is-existing': item.alreadyExisted }"
            >
              <div class="queue-thumb">
                <template v-if="item.status === 'done'">
                  <div class="queue-thumb-success">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                  </div>
                </template>
                <template v-else-if="item.status === 'error'">
                  <div class="queue-thumb-error">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
                  </div>
                </template>
                <template v-else>
                  <img v-if="item.thumbUrl" :src="item.thumbUrl" alt="">
                  <span v-else class="queue-thumb-ext">{{ getExt(item.file) }}</span>
                  <div v-if="item.status === 'uploading'" class="queue-thumb-overlay">
                    <div class="mini-ring" :style="{ '--progress': item.progress + '%' }"></div>
                  </div>
                </template>
              </div>

              <div class="queue-info">
                <div class="queue-name" :title="item.originalName || item.file.name">{{ item.originalName || item.file.name }}</div>
                <div class="queue-meta">
                  <template v-if="item.compressing">本地压缩中…</template>
                  <template v-else>
                    {{ formatFileSize(item.file.size) }}
                    <span v-if="item.originalSize && item.originalSize !== item.file.size" class="queue-compressed">
                      ← {{ formatFileSize(item.originalSize) }} <em>-{{ Math.round((1 - item.file.size / item.originalSize) * 100) }}%</em>
                    </span>
                    <span v-else-if="item.compressNote" class="queue-compress-note">{{ item.compressNote }}</span>
                  </template>
                </div>
                <div v-if="item.status === 'error'" class="queue-error">{{ item.error }}</div>
              </div>

              <div class="queue-actions">
                <template v-if="item.status === 'done' && item.publicUrl">
                  <button class="q-btn q-btn--copy" title="复制链接" @click="copyText(item.publicUrl)">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>
                  </button>
                  <button class="q-btn q-btn--md" title="复制 Markdown" @click="copyText(`![${item.originalName || item.file.name}](${item.publicUrl})`)">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><line x1="10" y1="9" x2="8" y2="9"/></svg>
                  </button>
                  <button class="q-btn q-btn--open" title="新标签页打开" @click="openInNewTab(item.publicUrl)">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>
                  </button>
                </template>
                <button v-if="item.status === 'pending'" class="q-btn q-btn--remove" title="移除" @click="removeFromList(item.id)">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
                </button>
              </div>
            </div>
            </transition-group>
          </div>

          <div class="queue-footer">
            <div class="queue-summary">
              <span v-if="uploading">上传中 {{ doneCount }}/{{ fileList.length }}</span>
              <span v-else-if="hasResults">
                <span v-if="successCount > 0" class="summary-ok">{{ successCount }} 个成功</span>
                <span v-if="errorCount > 0" class="summary-err">{{ errorCount }} 个失败</span>
              </span>
              <span v-else>待上传 {{ pendingCount }} 个文件</span>
            </div>
            <div class="queue-btns">
              <button v-if="hasResults" class="qf-btn qf-btn-ghost" @click="resetAll">清空</button>
              <button v-if="hasResults && successCount > 0" class="qf-btn qf-btn-primary" @click="copyAllUrls">复制全部链接</button>
              <button v-if="!uploading && !hasResults" class="qf-btn qf-btn-primary" :disabled="pendingCount === 0" @click="uploadAll">
                开始上传 {{ pendingCount > 0 ? `(${pendingCount})` : '' }}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <input
      ref="fileInputRef"
      type="file"
      accept="image/jpeg,image/png,image/gif,image/webp,image/avif,image/svg+xml,image/bmp"
      multiple
      style="display:none"
      @change="handleFileSelect"
    >
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { message } from '../utils/message'
import { apiFetch } from '../utils/api'
import { calculateMD5, formatFileSize, getFileExtension, proxyFileUrl, validateFile } from '../utils/file'
import { compressImageOnServer } from '../utils/compress'
import { safeSetItem } from '../utils/storage'
import { isDesktop } from '../utils/desktop'
import { notifyDesktop } from '../utils/desktopBridge'
import { consumeUploadFiles } from '../utils/uploadQueue'

// 上传大小上限由后端 /api/files/stats 下发（后端 MAX_UPLOAD_SIZE_MB），
// 此处仅是拉取到之前的兜底值，避免前端硬编码导致与后端限制不一致。
const DEFAULT_MAX_FILE_SIZE = 100 * 1024 * 1024
const maxFileSize = ref(DEFAULT_MAX_FILE_SIZE)

const fileInputRef = ref(null)
const dropZoneRef = ref(null)
const isDragOver = ref(false)
const fileList = ref([])
const uploading = ref(false)

// 存储桶：由前端选择，上传时透传给后端（不写死默认桶）
const selectedBucket = ref(localStorage.getItem('minipic_bucket') || '')
const bucketOptions = ref([])
const bucketLoading = ref(false)

// 上传前压缩：默认原图上传，参数记住用户上次选择
const COMPRESS_KEY = 'minipic_upload_compress'
const COMPRESS_PRESETS = {
  balanced: { quality: 80, maxSide: 1920, format: 'webp' },
  quality: { quality: 92, maxSide: 2560, format: 'webp' },
  small: { quality: 65, maxSide: 1280, format: 'webp' },
}
const savedCompress = (() => {
  try { return JSON.parse(localStorage.getItem(COMPRESS_KEY) || '{}') } catch { return {} }
})()
const uploadMode = ref(savedCompress.mode === 'compress' ? 'compress' : 'original')
const compressOptions = ref({
  quality: Number(savedCompress.quality ?? COMPRESS_PRESETS.balanced.quality),
  maxSide: Number(savedCompress.maxSide ?? COMPRESS_PRESETS.balanced.maxSide),
  format: savedCompress.format || COMPRESS_PRESETS.balanced.format,
})
const compressMaxMb = ref(50)
async function fetchToolInfo() {
  try {
    const info = await apiFetch('/api/tools/image/info')
    if (info?.max_file_mb > 0) compressMaxMb.value = info.max_file_mb
  } catch {
    // 拉取失败不影响压缩上传，沿用默认值
  }
}
watch([uploadMode, compressOptions], () => {
  safeSetItem(COMPRESS_KEY, JSON.stringify({ mode: uploadMode.value, ...compressOptions.value }))
}, { deep: true })

function applyPreset(name) {
  const p = COMPRESS_PRESETS[name]
  if (!p) return
  compressOptions.value = { ...p }
}
function isPresetActive(name) {
  const p = COMPRESS_PRESETS[name]
  return p && compressOptions.value.quality === p.quality &&
    compressOptions.value.maxSide === p.maxSide &&
    compressOptions.value.format === p.format
}

// 最大边长对应的输出分辨率提示
const maxSideHint = computed(() => {
  const v = Number(compressOptions.value.maxSide) || 0
  if (!v) return '不缩放 · 保留原始尺寸'
  if (v >= 3840) return '约 4K · 超清画质'
  if (v >= 2560) return '约 2.5K · 高清无损'
  if (v >= 1920) return '约 1080P · 高清'
  if (v >= 1280) return '约 720P · 流畅'
  return `约 ${v}px 宽 · 轻量`
})
const formatBadge = computed(() => ({ webp: 'W', jpeg: 'J', png: 'P', avif: 'A', auto: '原' }[compressOptions.value.format] || 'W'))

let uploadIdCounter = 0

const uploadHistory = ref(JSON.parse(localStorage.getItem('minipic_history') || '[]'))

const pendingCount = computed(() => fileList.value.filter(f => f.status === 'pending').length)
const hasResults = computed(() => fileList.value.some(f => f.status === 'done' || f.status === 'error'))
// 上传上限文案随后端下发值动态变化
const maxFileSizeText = computed(() => formatFileSize(maxFileSize.value))
const successCount = computed(() => fileList.value.filter(f => f.status === 'done').length)
const errorCount = computed(() => fileList.value.filter(f => f.status === 'error').length)
const doneCount = computed(() => fileList.value.filter(f => f.status === 'done').length)

const queueStatusText = computed(() => {
  if (uploading.value) return '上传中'
  if (errorCount.value > 0) return '部分失败'
  if (successCount.value > 0 && successCount.value === fileList.value.length) return '全部完成'
  if (fileList.value.length > 0) return '等待上传'
  return ''
})

const queueStatusClass = computed(() => {
  if (uploading.value) return 'status-running'
  if (errorCount.value > 0) return 'status-error'
  if (successCount.value > 0 && successCount.value === fileList.value.length) return 'status-success'
  return 'status-waiting'
})

function getExt(file) {
  return getFileExtension(file)
}

function triggerFileInput() {
  fileInputRef.value.click()
}

function handleFileSelect(e) {
  if (e.target.files.length) addFiles(Array.from(e.target.files))
  fileInputRef.value.value = ''
}

function handleDrop(e) {
  isDragOver.value = false
  if (e.dataTransfer.files.length) addFiles(Array.from(e.dataTransfer.files))
}

function addFiles(files) {
  if (hasResults.value) {
    fileList.value = fileList.value.filter(f => f.status === 'pending')
  }
  for (const file of files) {
    const v = validateFile(file, maxFileSize.value)
    if (!v.valid) { message.error(`${file.name}: ${v.error}`); continue }
    const id = ++uploadIdCounter
    const item = { id, file, originalName: file.name, thumbUrl: null, status: 'pending', progress: 0, publicUrl: '', error: '', alreadyExisted: false, compressing: false }
    if (file.type.startsWith('image/')) {
      const reader = new FileReader()
      reader.onload = (e) => { item.thumbUrl = e.target.result }
      reader.readAsDataURL(file)
    }
    fileList.value.push(item)
  }
}

function revokeThumb(item) {
  if (item.thumbUrl && item.thumbUrl.startsWith('blob:')) URL.revokeObjectURL(item.thumbUrl)
}

function removeFromList(id) {
  const item = fileList.value.find(f => f.id === id)
  if (item) revokeThumb(item)
  fileList.value = fileList.value.filter(f => f.id !== id)
}

function resetAll() {
  fileList.value.forEach(revokeThumb)
  fileList.value = []
}

async function uploadAll() {
  const pending = fileList.value.filter(f => f.status === 'pending')
  if (pending.length === 0) return
  if (!selectedBucket.value) {
    message.warning('请先选择存储桶')
    return
  }
  uploading.value = true
  for (const item of pending) {
    try {
      await uploadSingleFile(item)
    } catch (err) {
      item.status = 'error'
      item.error = err.message || '上传失败'
    }
  }
  uploading.value = false
  const newItems = fileList.value.filter(r => r.status === 'done' && !r.alreadyExisted)
  const errorItems = fileList.value.filter(r => r.status === 'error')
  const existingItems = fileList.value.filter(r => r.alreadyExisted)
  if (errorItems.length === 0) {
    const msg = existingItems.length
      ? `上传 ${newItems.length} 个文件，${existingItems.length} 个已存在`
      : `成功上传 ${newItems.length} 个文件`
    message.success(msg)
    if (isDesktop()) notifyDesktop('MiniPic 上传完成', msg)
  } else {
    // 桶不存在是明确的用户可感知错误，单独用 error 级提示（避免只淹没在队列里）
    const bucketErr = errorItems.find(r => (r.error || '').includes('bucket not found'))
    if (bucketErr) {
      message.error(bucketErr.error)
    } else {
      message.warning(`${newItems.length} 个成功，${errorItems.length} 个失败`)
    }
    if (isDesktop()) notifyDesktop('MiniPic 上传完成', `${newItems.length} 个成功，${errorItems.length} 个失败`)
  }
}

// 拉取后端下发的上传大小上限，保持前后端校验一致
async function fetchUploadLimit() {
  try {
    const data = await apiFetch('/api/files/stats')
    const mb = Number(data.max_upload_size_mb)
    if (mb > 0) maxFileSize.value = mb * 1024 * 1024
  } catch {
    // 拉取失败沿用兜底值，不阻塞上传
  }
}

let bucketsPromise = null

async function fetchBuckets() {
  bucketLoading.value = true
  try {
    const data = await apiFetch('/api/files/buckets')
    const rows = data.buckets || []
    bucketOptions.value = rows.map(r => ({ name: r.bucket, count: r.count }))
    // 默认选中第一个桶（或上次记忆的桶），并校验记忆桶是否仍存在
    if (!selectedBucket.value && bucketOptions.value.length > 0) {
      selectedBucket.value = bucketOptions.value[0].name
    }
    validateSelectedBucket()
  } catch (e) {
    bucketsPromise = null
    message.warning(e.message || '获取存储桶列表失败，请检查服务或稍后重试')
  } finally {
    bucketLoading.value = false
  }
}

function ensureBucketsReady() {
  if (!bucketsPromise) bucketsPromise = fetchBuckets()
  return bucketsPromise
}

function ensureBuckets() {
  if (bucketOptions.value.length === 0) ensureBucketsReady()
}

function onBucketChange(val) {
  if (val) localStorage.setItem('minipic_bucket', val)
}

// 校验当前选中的存储桶是否仍存在；不存在则明确提示并切换到第一个可用桶
function validateSelectedBucket() {
  if (bucketOptions.value.length === 0) {
    if (selectedBucket.value) {
      message.warning(`存储桶「${selectedBucket.value}」不存在，当前没有可用的存储桶`)
      selectedBucket.value = ''
      localStorage.removeItem('minipic_bucket')
    }
    return
  }
  const exists = bucketOptions.value.some(b => b.name === selectedBucket.value)
  if (!exists) {
    const old = selectedBucket.value
    const fallback = bucketOptions.value[0].name
    selectedBucket.value = fallback
    localStorage.setItem('minipic_bucket', fallback)
    if (old) {
      message.warning(`存储桶「${old}」不存在（可能已删除），已切换到「${fallback}」`)
    }
  }
}

async function uploadSingleFile(item) {
  item.status = 'uploading'
  item.progress = 0
  const updateProgress = (p) => { item.progress = p }
  updateProgress(5)

  // 上传前服务端 pyvips 压缩：以点击「开始上传」时的模式和参数为准，压缩无收益则回退原图
  if (uploadMode.value === 'compress' && !item.compressedAttempted) {
    item.compressedAttempted = true
    if (item.file.size > compressMaxMb.value * 1024 * 1024) {
      item.compressNote = `超过压缩上限 ${compressMaxMb.value} MB，按原图上传`
    } else {
      item.compressing = true
      try {
        const result = await compressImageOnServer(item.file, compressOptions.value)
        if (!result.skipped) {
          item.originalSize = item.originalSize || item.file.size
          item.file = result.file
          if (item.thumbUrl && item.thumbUrl.startsWith('blob:')) URL.revokeObjectURL(item.thumbUrl)
          item.thumbUrl = URL.createObjectURL(item.file)
        } else {
          item.compressNote = result.reason
        }
      } catch (e) {
        item.compressNote = '压缩失败，按原图上传'
      } finally {
        item.compressing = false
      }
    }
  }
  updateProgress(10)

  // 秒传预检：本地先算内容 MD5，目标桶内已存在相同文件则直接复用，
  // 全程不传文件字节；未命中才走真实上传（后端同样按 md5 兜底去重）。
  let md5 = ''
  try {
    md5 = await calculateMD5(item.file, (p) => updateProgress(10 + p * 0.3))
  } catch {
    md5 = ''
  }
  if (md5 && selectedBucket.value) {
    try {
      const check = await apiFetch('/api/files/check', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ md5, bucket: selectedBucket.value }),
      })
      if (check && check.exists && check.file && check.file.url) {
        updateProgress(100)
        item.status = 'done'
        item.publicUrl = proxyFileUrl(check.file)
        item.alreadyExisted = true
        _recordUpload(item)
        return
      }
    } catch {
      // 预检失败（如后端未升级）不阻塞上传，继续走正常上传流程
    }
  }

  const form = new FormData()
  form.append('file', item.file, item.file.name)
  if (selectedBucket.value) form.append('bucket', selectedBucket.value)
  updateProgress(50)

  let rec
  try {
    rec = await apiFetch('/api/files/upload', { method: 'POST', body: form })
  } catch (e) {
    item.status = 'error'
    item.error = e.message || '上传失败'
    return
  }
  updateProgress(100)
  item.status = 'done'
  item.publicUrl = proxyFileUrl(rec)
  item.alreadyExisted = !!rec.duplicate
  _recordUpload(item)
}

function _recordUpload(item) {
  const record = { name: item.originalName || item.file.name, size: item.file.size, url: item.publicUrl, time: Date.now() }
  // 仅保留最近 50 条，避免 localStorage 无限增长（QuotaExceededError）
  uploadHistory.value = [record, ...uploadHistory.value].slice(0, 50)
  // 第三个参数传真实数组（而非 ref），safeSetItem 的降级清理才读得到 length
  safeSetItem('minipic_history', JSON.stringify(uploadHistory.value), { array: uploadHistory.value })
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text)
    message.success('已复制到剪贴板')
  } catch {
    message.error('复制失败')
  }
}

async function copyAllUrls() {
  const urls = fileList.value
    .filter(f => f.status === 'done' && f.publicUrl)
    .map(f => f.publicUrl)
    .join('\n')
  if (!urls) return
  try {
    await navigator.clipboard.writeText(urls)
    message.success(`已复制 ${successCount.value} 个链接`)
  } catch {
    message.error('复制失败')
  }
}

function openInNewTab(url) {
  window.open(url, '_blank')
}

async function handlePasteEvent(e) {
  if (!e.clipboardData || !e.clipboardData.items) return
  const files = []
  for (const item of e.clipboardData.items) {
    if (item.kind === 'file') {
      const file = item.getAsFile()
      if (file) files.push(file)
    }
  }
  if (files.length) {
    e.preventDefault()
    addFiles(files)
  }
}

async function handlePasteClick() {
  try {
    if (!navigator.clipboard || !navigator.clipboard.read) {
      message.warning('当前浏览器不支持主动读取剪贴板，请使用 Ctrl + V 粘贴')
      return
    }
    const items = await navigator.clipboard.read()
    const files = []
    for (const item of items) {
      for (const type of item.types) {
        if (type.startsWith('image/')) {
          const blob = await item.getType(type)
          const ext = type.split('/')[1] || 'png'
          files.push(new File([blob], `pasted-${Date.now()}.${ext}`, { type }))
        }
      }
    }
    if (files.length) {
      addFiles(files)
    } else {
      message.warning('剪贴板中没有图片')
    }
  } catch (e) {
    message.warning('无法读取剪贴板，请使用 Ctrl + V 粘贴')
  }
}

// 消费桌面端（托盘/全局快捷键）暂存的剪贴板图片并自动上传
async function consumeDesktopQueue() {
  const files = consumeUploadFiles()
  if (!files.length) return
  addFiles(files)
  await ensureBucketsReady()
  if (!uploading.value && selectedBucket.value) await uploadAll()
}

function onDesktopUploadFiles() {
  consumeDesktopQueue()
}

onMounted(() => {
  document.addEventListener('paste', handlePasteEvent)
  window.addEventListener('minipic:desktop-upload-files', onDesktopUploadFiles)
  ensureBucketsReady()
  fetchUploadLimit()
  fetchToolInfo()
  consumeDesktopQueue()
})
onUnmounted(() => {
  document.removeEventListener('paste', handlePasteEvent)
  window.removeEventListener('minipic:desktop-upload-files', onDesktopUploadFiles)
})
</script>

<style scoped>
.upload-panel {
  padding: 0;
  min-height: 100%;
  display: flex;
}

.upload-card {
  display: flex;
  gap: 0;
  flex: 1;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-md);
  overflow: hidden;
  min-height: 480px;
  transition: all 0.25s ease;
}

.upload-left {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.upload-right {
  width: 380px;
  flex-shrink: 0;
  padding: 8px 0 8px 12px;
}

/* ===== 拖拽区 ===== */
.drop-zone {
  width: 100%;
  cursor: pointer;
  transition: all 0.25s ease;
}

.drop-zone-inner {
  position: relative;
  text-align: center;
  padding: 36px 28px;
  border-radius: 22px;
  background:
    radial-gradient(90% 80% at 50% 0%, var(--glow-1), transparent 65%),
    var(--bg-elevated);
  border: 1.5px dashed var(--border-strong);
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  overflow: hidden;
}
.drop-zone-inner:hover {
  border-color: var(--border-accent);
  background:
    radial-gradient(90% 80% at 50% 0%, var(--glow-1), transparent 65%),
    var(--bg-elevated);
  box-shadow: 0 18px 44px -26px rgba(37, 99, 235, 0.55);
}
.drop-zone-inner.drag-over {
  border-color: var(--accent);
  background: var(--accent-bg);
  transform: scale(1.01);
  box-shadow: 0 20px 48px -22px rgba(37, 99, 235, 0.65);
}

/* 装饰性背景图形 */
.drop-decor {
  position: absolute;
  inset: 0;
  pointer-events: none;
  overflow: hidden;
}
.decor-ring {
  position: absolute;
  border-radius: 50%;
  border: 1px solid var(--border-accent);
  opacity: 0.5;
}
.decor-ring.decor-1 {
  width: 220px;
  height: 220px;
  top: -110px;
  right: -70px;
  background: radial-gradient(circle at 30% 70%, var(--glow-3), transparent 70%);
}
.decor-ring.decor-2 {
  width: 160px;
  height: 160px;
  bottom: -90px;
  left: -50px;
  background: radial-gradient(circle at 70% 30%, var(--glow-2), transparent 70%);
}
.decor-dot {
  position: absolute;
  border-radius: 50%;
  background: var(--accent);
  opacity: 0.18;
}
.decor-dot.decor-3 { width: 10px; height: 10px; top: 22%; left: 12%; }
.decor-dot.decor-4 { width: 6px; height: 6px; bottom: 24%; right: 14%; background: var(--accent-3); opacity: 0.3; }

/* 上传图标 + 脉冲环 */
.drop-icon-wrap {
  position: relative;
  width: 84px;
  height: 84px;
  margin: 0 auto 22px;
  display: flex;
  align-items: center;
  justify-content: center;
}
.drop-icon-ring {
  position: absolute;
  inset: 0;
  border-radius: 26px;
  border: 1.5px solid var(--border-accent);
  opacity: 0.5;
  animation: pulse-ring 2.6s ease-out infinite;
}
@keyframes pulse-ring {
  0% { transform: scale(0.88); opacity: 0.55; }
  100% { transform: scale(1.22); opacity: 0; }
}
.drop-icon {
  position: relative;
  width: 66px;
  height: 66px;
  border-radius: 20px;
  background: var(--grad-brand);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: var(--shadow-glow), inset 0 1px 0 rgba(255, 255, 255, 0.3);
  transition: all 0.3s ease;
}
.drop-icon svg {
  width: 28px;
  height: 28px;
}
.drop-zone-inner:hover .drop-icon {
  transform: translateY(-4px);
  box-shadow: 0 16px 34px -10px rgba(37, 99, 235, 0.7), inset 0 1px 0 rgba(255, 255, 255, 0.3);
}
.drop-icon-wrap.bouncing .drop-icon {
  animation: bounce-icon 0.6s ease;
}
@keyframes bounce-icon {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-8px); }
}

.drop-title {
  font-size: 21px;
  font-weight: 700;
  color: var(--text-primary);
  margin-bottom: 6px;
  letter-spacing: -0.01em;
}
.drop-or {
  font-size: 13.5px;
  color: var(--text-secondary);
  margin-bottom: 6px;
}
.text-link {
  color: var(--accent-light);
  font-weight: 600;
  cursor: pointer;
  border-bottom: 1px dashed var(--border-accent);
  transition: opacity 0.2s;
}
.text-link:hover { opacity: 0.8; }

.drop-subtitle {
  font-size: 12px;
  color: var(--text-tertiary);
  margin-bottom: 26px;
}

/* ===== 操作按钮 ===== */
.upload-actions {
  display: flex;
  justify-content: center;
  gap: 10px;
  margin-bottom: 20px;
  flex-wrap: wrap;
}
.btn-upload-primary {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  height: 42px;
  padding: 0 20px 0 14px;
  border: none;
  border-radius: 13px;
  background: var(--grad-brand);
  color: #fff;
  font-size: 14px;
  font-weight: 600;
  letter-spacing: 0.01em;
  cursor: pointer;
  transition: all 0.22s cubic-bezier(0.4, 0, 0.2, 1);
  box-shadow: 0 12px 24px -10px rgba(37, 99, 235, 0.7), inset 0 1px 0 rgba(255, 255, 255, 0.3);
  position: relative;
  overflow: hidden;
}
.btn-upload-primary::before {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(125deg, rgba(255,255,255,0.22), transparent 55%);
  opacity: 0;
  transition: opacity 0.22s;
}
.btn-upload-primary:hover {
  transform: translateY(-2px);
  box-shadow: 0 16px 30px -10px rgba(37, 99, 235, 0.8), inset 0 1px 0 rgba(255, 255, 255, 0.35);
}
.btn-upload-primary:hover::before { opacity: 1; }
.btn-upload-primary:active { transform: translateY(0); }

.btn-upload-secondary {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 42px;
  padding: 0 16px 0 9px;
  border: 1px solid var(--border-default);
  border-radius: 13px;
  background: var(--bg-card);
  color: var(--text-primary);
  font-size: 13.5px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: var(--shadow-sm);
  transition: all 0.22s cubic-bezier(0.4, 0, 0.2, 1);
}
.btn-upload-secondary:hover {
  border-color: var(--border-accent);
  color: var(--accent-light);
  background: var(--accent-bg);
  box-shadow: 0 10px 20px -12px rgba(37, 99, 235, 0.5);
  transform: translateY(-2px);
}
.btn-upload-secondary:active { transform: translateY(0); }

.btn-icon {
  width: 26px;
  height: 26px;
  padding: 5px;
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.18);
  color: inherit;
  box-sizing: border-box;
  flex-shrink: 0;
  transition: all 0.22s ease;
}
.btn-upload-secondary .btn-icon {
  background: var(--accent-bg);
  color: var(--accent-light);
}
.btn-upload-secondary:hover .btn-icon {
  background: var(--accent);
  color: #fff;
}

/* 格式徽章 */
.format-badges {
  display: flex;
  justify-content: center;
  gap: 6px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}
.fmt-badge {
  display: inline-flex;
  align-items: center;
  height: 22px;
  padding: 0 10px;
  border-radius: 99px;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.05em;
  background: var(--bg-card, #ffffff);
  border: 1px solid var(--border-subtle, rgba(0,0,0,0.06));
  color: var(--text-tertiary, #9ca3af);
  transition: all 0.2s ease;
}
.fmt-badge:hover { border-color: var(--border-accent); color: var(--accent-light); }

.upload-hint {
  font-size: 12px;
  color: var(--text-tertiary, #9ca3af);
}
.upload-hint b {
  color: var(--accent-light);
  font-weight: 700;
}

/* ===== 存储桶 / 上传方式 / 压缩参数 ===== */
.upload-config-bar {
  position: relative;
  z-index: 2;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 16px;
}
.upload-bucket-bar,
.upload-mode-bar {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 54px;
  padding: 6px 12px 6px 7px;
  border-radius: 999px;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  box-shadow: var(--shadow-sm);
}
.ub-icon {
  width: 38px;
  height: 38px;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: var(--accent-bg);
  color: var(--accent-light);
}
.ub-icon svg { width: 18px; height: 18px; }
.ub-label {
  font-size: 13px;
  font-weight: 650;
  color: var(--text-primary);
  white-space: nowrap;
}
.upload-bucket-select { width: 150px; }
.upload-mode-group {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 3px;
  border-radius: 999px;
  background: var(--bg-elevated);
}
.upload-mode-group :deep(.el-radio-button) { margin-left: 0; }
.upload-mode-group :deep(.el-radio-button__inner) {
  height: 34px;
  padding: 0 15px;
  display: inline-flex;
  align-items: center;
  border: none;
  border-left: none;
  border-radius: 999px !important;
  background: transparent;
  color: var(--text-secondary);
  font-size: 12.5px;
  font-weight: 650;
  box-shadow: none;
  transition: all 0.2s ease;
}
.upload-mode-group :deep(.el-radio-button__inner:hover) { color: var(--accent-light); }
.upload-mode-group :deep(.el-radio-button__original-radio:checked + .el-radio-button__inner) {
  background: var(--grad-brand);
  color: #fff;
  border: none;
  border-radius: 999px !important;
  box-shadow: 0 6px 14px -6px rgba(31, 111, 255, 0.7);
}

.compress-options {
  position: relative;
  z-index: 2;
  width: 100%;
  max-width: 900px;
  margin: 0 auto 18px;
  padding: 22px 24px 18px;
  text-align: left;
  border-radius: 26px;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  box-shadow: var(--shadow-md);
}
.compress-opts-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 20px;
}
.compress-title-wrap {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.compress-title-icon {
  width: 44px;
  height: 44px;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 13px;
  background: var(--accent-bg);
  color: var(--accent-light);
}
.compress-title-icon svg { width: 22px; height: 22px; }
.compress-title-row {
  display: flex;
  align-items: center;
  gap: 9px;
  flex-wrap: wrap;
}
.compress-opts-title {
  font-size: 19px;
  font-weight: 750;
  letter-spacing: -0.01em;
  color: var(--text-primary);
  line-height: 1.2;
}
.compress-subtitle {
  margin: 5px 0 0;
  font-size: 12.5px;
  color: var(--text-tertiary);
  line-height: 1.4;
}
.compress-presets {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px;
  border-radius: 999px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
}
.preset-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 36px;
  padding: 0 14px;
  border-radius: 999px;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  font-size: 12.5px;
  font-weight: 650;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.2s ease;
}
.preset-btn svg { width: 14px; height: 14px; flex-shrink: 0; }
.preset-btn.is-balanced svg { color: #3b82f6; }
.preset-btn.is-quality svg { color: #f59e0b; }
.preset-btn.is-small svg { color: #10b981; }
.preset-btn:hover {
  color: var(--text-primary);
  background: var(--bg-hover);
}
.preset-btn.active {
  background: var(--grad-brand);
  color: #fff;
  box-shadow: 0 6px 14px -6px rgba(31, 111, 255, 0.6);
}
.preset-btn.active svg { color: #fff; }
.preset-btn.active:hover {
  color: #fff;
  background: var(--grad-brand);
  filter: brightness(1.04);
}

.compress-opts-grid {
  display: grid;
  grid-template-columns: 1.25fr 1.15fr 1.05fr;
  gap: 0;
  align-items: start;
  margin-bottom: 18px;
}
.compress-field {
  min-width: 0;
  padding: 0 22px;
  border-left: 1px solid var(--border-subtle);
}
.compress-field:first-child {
  padding-left: 2px;
  border-left: none;
}
.compress-field:last-child { padding-right: 2px; }
.compress-field label {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 12px;
  font-size: 13px;
  font-weight: 650;
  color: var(--text-primary);
  line-height: 1.4;
}
.cf-icon {
  display: inline-flex;
  color: var(--accent-light);
}
.cf-icon svg { width: 16px; height: 16px; }
.cf-label { white-space: nowrap; }
.compress-field label b {
  margin-left: 2px;
  color: var(--accent-light);
  font-size: 15px;
  font-weight: 750;
  font-variant-numeric: tabular-nums;
}
.label-tip {
  font-size: 11.5px;
  font-weight: 400;
  color: var(--text-tertiary);
  white-space: nowrap;
}
.label-info {
  display: inline-flex;
  color: var(--text-tertiary);
  cursor: help;
}
.label-info svg { width: 14px; height: 14px; }

.compress-slider {
  --el-slider-height: 6px;
  --el-slider-button-size: 18px;
  padding: 0 2px;
}
.compress-slider :deep(.el-slider__runway) {
  height: 6px;
  border-radius: 999px;
  background: var(--bg-hover);
  margin: 9px 0;
}
.compress-slider :deep(.el-slider__bar) {
  height: 6px;
  border-radius: 999px;
  background: linear-gradient(90deg, #1f6fff, #3b9dff);
}
.compress-slider :deep(.el-slider__button) {
  width: 18px;
  height: 18px;
  border: 3px solid #fff;
  background: #1f6fff;
  box-shadow: 0 2px 8px rgba(31, 111, 255, 0.45);
}
.compress-slider-legend {
  display: flex;
  justify-content: space-between;
  margin-top: 3px;
  padding: 0 2px;
  font-size: 11px;
  color: var(--text-tertiary);
  line-height: 1.4;
}
.compress-slider-legend .is-recommended {
  position: relative;
  color: var(--accent-light);
  font-weight: 650;
}
.compress-slider-legend .is-recommended::before {
  content: '';
  position: absolute;
  top: -9px;
  left: 50%;
  transform: translateX(-50%);
  border-left: 4px solid transparent;
  border-right: 4px solid transparent;
  border-bottom: 5px solid var(--accent);
}

.compress-number { width: 100%; }
.compress-number :deep(.el-input__wrapper) {
  height: 42px;
  border-radius: 999px;
  padding: 0 12px 0 18px;
  background: var(--bg-elevated);
  box-shadow: 0 0 0 1px var(--border-subtle) inset;
  transition: box-shadow 0.2s ease;
}
.compress-number :deep(.el-input__wrapper:hover) {
  box-shadow: 0 0 0 1px var(--border-accent) inset;
}
.compress-number :deep(.el-input__wrapper.is-focus) {
  box-shadow: 0 0 0 1px var(--accent) inset, 0 0 0 4px var(--accent-bg);
}
.compress-number :deep(.el-input__inner) {
  text-align: center;
  font-size: 15px;
  font-weight: 700;
  color: var(--text-primary);
  font-variant-numeric: tabular-nums;
}
.compress-number :deep(.el-input-number__increase),
.compress-number :deep(.el-input-number__decrease) {
  width: 26px;
  right: 5px;
  border: none;
  background: transparent;
  color: var(--text-tertiary);
  transition: color 0.15s ease, background 0.15s ease;
}
.compress-number :deep(.el-input-number__increase) {
  top: 3px;
  border-radius: 0 999px 0 0;
}
.compress-number :deep(.el-input-number__decrease) {
  bottom: 3px;
  border-radius: 0 0 999px 0;
}
.compress-number :deep(.el-input-number__increase:hover),
.compress-number :deep(.el-input-number__decrease:hover) {
  color: var(--accent-light);
  background: var(--accent-bg);
}
.compress-field-hint {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 9px;
  font-size: 11.5px;
  color: var(--text-tertiary);
  line-height: 1.4;
}
.compress-field-hint svg { width: 14px; height: 14px; flex-shrink: 0; }

.compress-format-wrap { position: relative; }
.format-badge {
  position: absolute;
  left: 10px;
  top: 50%;
  transform: translateY(-50%);
  z-index: 2;
  width: 24px;
  height: 24px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 7px;
  background: linear-gradient(135deg, #2f8cff, #1f6fff);
  color: #fff;
  font-size: 12px;
  font-weight: 750;
  box-shadow: 0 3px 8px -3px rgba(31, 111, 255, 0.55);
  pointer-events: none;
}
.compress-format { width: 100%; }
.compress-format :deep(.el-select__wrapper) {
  min-height: 42px;
  border-radius: 999px;
  padding: 0 12px 0 44px;
  background: var(--bg-elevated);
  box-shadow: 0 0 0 1px var(--border-subtle) inset;
  font-size: 13.5px;
  font-weight: 600;
  transition: box-shadow 0.2s ease;
}
.compress-format :deep(.el-select__wrapper:hover) {
  box-shadow: 0 0 0 1px var(--border-accent) inset;
}
.compress-format :deep(.el-select__wrapper.is-focused) {
  box-shadow: 0 0 0 1px var(--accent) inset, 0 0 0 4px var(--accent-bg);
}
.compress-format :deep(.el-select__selected-item) {
  color: var(--text-primary);
  font-weight: 600;
}

.compress-tip {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 0;
  padding: 11px 14px;
  border-radius: 12px;
  background: var(--accent-bg);
  border: 1px solid var(--border-subtle);
  font-size: 11.5px;
  line-height: 1.65;
  color: var(--text-secondary);
  text-align: left;
}
.tip-icon {
  display: inline-flex;
  flex-shrink: 0;
  margin-top: 2px;
  color: var(--accent-light);
}
.tip-icon svg { width: 14px; height: 14px; }
.tip-decor {
  margin-left: auto;
  padding-left: 10px;
  flex-shrink: 0;
  color: var(--accent-light);
  opacity: 0.4;
  font-weight: 750;
  letter-spacing: 2px;
  user-select: none;
}

@media (max-width: 860px) {
  .compress-opts-grid {
    grid-template-columns: 1fr;
    gap: 16px;
  }
  .compress-field {
    padding: 14px 2px 0;
    border-left: none;
    border-top: 1px solid var(--border-subtle);
  }
  .compress-field:first-child {
    padding-top: 0;
    border-top: none;
  }
}
.upload-bucket-select :deep(.el-select__wrapper) {
  border-radius: 999px;
  box-shadow: none;
  background: transparent;
  min-height: 38px;
  padding: 0 8px 0 10px;
  transition: background 0.2s ease, box-shadow 0.2s ease;
}
.upload-bucket-select :deep(.el-select__wrapper:hover) {
  background: var(--bg-hover);
  box-shadow: none;
}
.upload-bucket-select :deep(.el-select__wrapper.is-focused) {
  background: var(--bg-hover);
  box-shadow: 0 0 0 1px var(--border-accent);
}
.upload-bucket-select :deep(.el-select__selected-item) {
  font-size: 13.5px;
  font-weight: 650;
  color: var(--text-primary);
}
.bucket-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  padding: 2px 0;
}
.bucket-option-name {
  font-size: 13px;
  font-weight: 500;
  color: var(--text-primary, #111827);
}
.bucket-option-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 28px;
  height: 20px;
  padding: 0 7px;
  border-radius: 10px;
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  background: var(--bg-elevated, #f3f4f6);
  color: var(--text-tertiary, #6b7280);
  border: 1px solid var(--border-subtle, rgba(0,0,0,0.06));
}
:deep(.el-select-dropdown__item.is-selected) .bucket-option-name {
  color: var(--accent-light);
  font-weight: 700;
}

/* ===== 右侧队列 ===== */
.queue-card {
  height: 100%;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  box-shadow: var(--shadow-sm);
}

.queue-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 15px 16px;
  border-bottom: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
}
.queue-title-wrap { display: flex; align-items: center; gap: 8px; }
.queue-title-icon {
  width: 28px; height: 28px;
  border-radius: 9px;
  display: flex; align-items: center; justify-content: center;
  background: var(--accent-bg);
  color: var(--accent-light);
}
.queue-title-icon svg { width: 14px; height: 14px; }
.queue-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-primary);
}
.queue-count {
  color: var(--accent-light);
  font-weight: 600;
  font-size: 11.5px;
  background: var(--accent-bg);
  padding: 2px 8px;
  border-radius: 99px;
}
.queue-status {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11px;
  font-weight: 600;
  padding: 3px 10px;
  border-radius: 10px;
  border: 1px solid transparent;
}
.status-dot { width: 6px; height: 6px; border-radius: 50%; flex-shrink: 0; }
.queue-status.status-success {
  background: var(--success-bg, #dcfce7);
  color: var(--success, #16a34a);
}
.queue-status.status-success .status-dot { background: var(--success, #22c55e); }
.queue-status.status-running {
  background: var(--info-bg);
  color: var(--info);
}
.queue-status.status-running .status-dot { background: var(--info); animation: blink 1s ease-in-out infinite; }
.queue-status.status-error {
  background: var(--error-bg, #fee2e2);
  color: var(--error, #dc2626);
}
.queue-status.status-error .status-dot { background: var(--error, #ef4444); }
.queue-status.status-waiting {
  background: var(--bg-card, #ffffff);
  color: var(--text-secondary, #6b7280);
}
.queue-status.status-waiting .status-dot { background: var(--text-tertiary, #9ca3af); }
@keyframes blink { 0%,100% { opacity: 1; } 50% { opacity: 0.3; } }

.queue-list {
  flex: 1;
  overflow-y: auto;
  padding: 12px;
}
.queue-list::-webkit-scrollbar { width: 4px; }
.queue-list::-webkit-scrollbar-track { background: transparent; }
.queue-list::-webkit-scrollbar-thumb { background: var(--border-default, #e5e7eb); border-radius: 99px; }

.queue-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px;
  border-radius: 12px;
  margin-bottom: 8px;
  background: var(--bg-elevated, #f9fafb);
  border: 1px solid transparent;
  transition: all 0.2s ease;
}
.queue-item:last-child { margin-bottom: 0; }
.queue-item.is-done {
  background: var(--success-bg);
  border-color: rgba(52, 211, 153, 0.16);
}
.queue-item.is-error {
  background: var(--error-bg, rgba(239,68,68,0.04));
  border-color: rgba(239,68,68,0.1);
}

.queue-thumb {
  width: 44px;
  height: 44px;
  border-radius: 10px;
  overflow: hidden;
  background: var(--bg-hover, #e5e7eb);
  flex-shrink: 0;
  position: relative;
}
.queue-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.queue-thumb-ext {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 10px;
  font-weight: 700;
  color: var(--text-secondary, #6b7280);
  text-transform: uppercase;
}
.queue-thumb-overlay {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(0,0,0,0.3);
}
.queue-thumb-success {
  width: 100%;
  height: 100%;
  background: var(--success, #22c55e);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
}
.queue-thumb-success svg { width: 22px; height: 22px; }
.queue-thumb-error {
  width: 100%;
  height: 100%;
  background: var(--error, #ef4444);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
}
.queue-thumb-error svg { width: 22px; height: 22px; }

.mini-ring {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: conic-gradient(var(--success, #22c55e) var(--progress), transparent var(--progress));
  mask: radial-gradient(farthest-side, transparent calc(100% - 3px), #fff calc(100% - 3px));
  -webkit-mask: radial-gradient(farthest-side, transparent calc(100% - 3px), #fff calc(100% - 3px));
}

.queue-info {
  flex: 1;
  min-width: 0;
  text-align: left;
}
.queue-name {
  font-size: 13px;
  font-weight: 500;
  color: var(--text-primary, #111827);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  margin-bottom: 3px;
}
.queue-meta {
  font-size: 11px;
  color: var(--text-tertiary, #9ca3af);
}
.queue-compressed { color: var(--text-tertiary, #9ca3af); margin-left: 4px; }
.queue-compressed em {
  font-style: normal;
  font-weight: 700;
  color: var(--success, #16a34a);
}
.queue-compress-note { color: var(--text-tertiary, #9ca3af); margin-left: 6px; font-size: 10.5px; }
.queue-error {
  font-size: 11px;
  color: var(--error, #ef4444);
  margin-top: 3px;
}

.queue-actions {
  display: flex;
  gap: 4px;
  flex-shrink: 0;
}
.q-btn {
  width: 30px;
  height: 30px;
  border-radius: 8px;
  border: 1px solid transparent;
  background: transparent;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--text-tertiary, #6b7280);
  transition: all 0.2s ease;
}
.q-btn svg { width: 14px; height: 14px; }
.q-btn:hover { transform: translateY(-1px); }
.q-btn--copy { background: var(--accent-bg); color: var(--accent-light); }
.q-btn--copy:hover { background: var(--accent-bg); color: var(--accent-light); filter: brightness(1.15); }
.q-btn--md { background: var(--success-bg); color: var(--success); }
.q-btn--md:hover { background: var(--success-bg); filter: brightness(1.12); }
.q-btn--open { background: var(--info-bg); color: var(--info); }
.q-btn--open:hover { background: var(--info-bg); filter: brightness(1.12); }
.q-btn--remove:hover { background: var(--error-bg); color: var(--error); }

.queue-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 16px;
  border-top: 1px solid var(--border-subtle, rgba(0,0,0,0.06));
  gap: 12px;
}
.queue-summary {
  font-size: 13px;
  color: var(--text-secondary, #6b7280);
}
.queue-summary .summary-ok { color: var(--success, #16a34a); font-weight: 600; margin-right: 8px; }
.queue-summary .summary-err { color: var(--error, #dc2626); font-weight: 600; }
.queue-btns {
  display: flex;
  gap: 8px;
}
.qf-btn {
  height: 32px;
  padding: 0 14px;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s ease;
  border: none;
}
.qf-btn-primary {
  background: var(--grad-brand);
  color: #fff;
  box-shadow: 0 8px 18px -8px rgba(37, 99, 235, 0.65);
}
.qf-btn-primary:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 10px 22px -8px rgba(37, 99, 235, 0.8);
}
.qf-btn-primary:disabled { opacity: 0.5; cursor: not-allowed; }
.qf-btn-ghost {
  background: var(--bg-elevated, #f3f4f6);
  color: var(--text-secondary, #6b7280);
  border: 1px solid var(--border-default, rgba(0,0,0,0.1));
}
.qf-btn-ghost:hover {
  border-color: var(--error, #ef4444);
  color: var(--error, #ef4444);
}

/* 队列入场动画 */
.queue-anim-enter-active { transition: all 0.3s cubic-bezier(0.4,0,0.2,1); }
.queue-anim-leave-active { transition: all 0.2s ease; position: absolute; }
.queue-anim-enter-from { opacity: 0; transform: translateX(20px); }
.queue-anim-leave-to { opacity: 0; transform: translateX(-20px); }

/* ===== 浅色主题：上传页融入浅蓝渐变背景，卡片玻璃化 ===== */
:global([data-theme="light"] .upload-card) {
  background: transparent;
  border-color: transparent;
  box-shadow: none;
  border-radius: 0;
}
:global([data-theme="light"] .drop-zone-inner) {
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.58), rgba(255, 255, 255, 0.32));
  border-color: rgba(47, 125, 246, 0.26);
  backdrop-filter: blur(10px) saturate(1.2);
  -webkit-backdrop-filter: blur(10px) saturate(1.2);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.85), 0 26px 60px -42px rgba(31, 72, 150, 0.5);
}
:global([data-theme="light"] .drop-zone-inner:hover) {
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.68), rgba(255, 255, 255, 0.44));
  border-color: rgba(47, 125, 246, 0.42);
  box-shadow: 0 24px 56px -32px rgba(31, 72, 150, 0.45), inset 0 1px 0 rgba(255, 255, 255, 0.9);
}
:global([data-theme="light"] .upload-bucket-bar),
:global([data-theme="light"] .upload-mode-bar) {
  background: rgba(255, 255, 255, 0.88);
  border-color: rgba(255, 255, 255, 0.96);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  box-shadow: 0 12px 28px -18px rgba(31, 72, 150, 0.55), inset 0 1px 0 rgba(255, 255, 255, 0.95);
}
:global([data-theme="light"] .ub-icon),
:global([data-theme="light"] .compress-title-icon) {
  background: linear-gradient(145deg, #eaf3ff, #dbeaff);
  color: #1f6fff;
}
:global([data-theme="light"] .upload-mode-group) {
  background: rgba(237, 243, 252, 0.95);
  box-shadow: inset 0 1px 2px rgba(31, 72, 150, 0.06);
}
:global([data-theme="light"] .compress-options) {
  background: rgba(255, 255, 255, 0.9);
  border-color: rgba(255, 255, 255, 0.98);
  backdrop-filter: blur(18px) saturate(1.15);
  -webkit-backdrop-filter: blur(18px) saturate(1.15);
  box-shadow: 0 26px 60px -34px rgba(31, 72, 150, 0.55), inset 0 1px 0 rgba(255, 255, 255, 0.98);
}
:global([data-theme="light"] .compress-presets) {
  background: rgba(245, 249, 255, 0.95);
  border-color: rgba(31, 111, 255, 0.08);
  box-shadow: 0 6px 16px -12px rgba(31, 72, 150, 0.4);
}
:global([data-theme="light"] .compress-number .el-input__wrapper),
:global([data-theme="light"] .compress-format .el-select__wrapper) {
  background: #fff;
  box-shadow: 0 0 0 1px rgba(31, 111, 255, 0.12) inset, 0 4px 12px -10px rgba(31, 72, 150, 0.5);
}
:global([data-theme="light"] .compress-slider .el-slider__runway) {
  background: #e6eef9;
}
:global([data-theme="light"] .compress-tip) {
  background: rgba(234, 243, 255, 0.75);
  border-color: rgba(31, 111, 255, 0.08);
  color: #5c7394;
}
:global([data-theme="light"] .btn-upload-secondary) {
  background: rgba(255, 255, 255, 0.82);
  border-color: rgba(47, 125, 246, 0.16);
}
:global([data-theme="light"] .fmt-badge) {
  background: rgba(255, 255, 255, 0.72);
  border-color: rgba(45, 104, 204, 0.12);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
}
:global([data-theme="light"] .queue-card) {
  background: rgba(255, 255, 255, 0.86);
  border-color: rgba(255, 255, 255, 0.9);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  box-shadow: 0 20px 46px -30px rgba(31, 72, 150, 0.45);
}

/* 空队列占位 */
.upload-card:not(.has-files) .upload-left {
  width: 100%;
}

@media (max-width: 860px) {
  .upload-card.has-files {
    flex-direction: column;
  }
  .upload-right {
    width: 100%;
    padding: 0 24px 24px;
  }
  .drop-zone-inner {
    padding: 36px 24px;
  }
}
</style>
