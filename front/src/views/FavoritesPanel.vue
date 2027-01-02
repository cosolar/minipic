<template>
  <div class="fav-panel">
    <section class="fav-hero">
      <div class="hero-main">
        <div class="hero-icon">
          <svg viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 3.4l2.6 5.4 5.9.8-4.3 4.2 1 5.9L12 17l-5.2 2.7 1-5.9L3.5 9.6l5.9-.8z" />
          </svg>
        </div>
        <div class="hero-text">
          <span class="hero-eyebrow">FAVORITES</span>
          <h2>我的收藏</h2>
          <p>标记常用图片（Logo、头图、表情等），一屏快速取用与复制外链。</p>
        </div>
      </div>
      <div class="hero-side">
        <div class="hero-stat">
          <span class="hero-stat-label">收藏数量</span>
          <b class="hero-stat-value">{{ total }}</b>
        </div>
        <button class="hero-btn" type="button" :disabled="loading" @click="fetchFavorites(true)">
          <svg :class="{ 'is-spin': loading }" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <polyline points="23 4 23 10 17 10" />
            <polyline points="1 20 1 14 7 14" />
            <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15" />
          </svg>
          刷新
        </button>
        <router-link to="/library" class="hero-add">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="3" /><circle cx="8.5" cy="8.5" r="1.4" /><path d="M21 15l-5-5L5 21" /></svg>
          前往图库
        </router-link>
      </div>
    </section>

    <div v-if="loading && items.length === 0" class="fav-state">加载中...</div>
    <div v-else-if="items.length === 0" class="empty-state">
      <span class="empty-icon">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3.4l2.6 5.4 5.9.8-4.3 4.2 1 5.9L12 17l-5.2 2.7 1-5.9L3.5 9.6l5.9-.8z" /></svg>
      </span>
      <p>还没有收藏任何图片</p>
      <span>在「我的图库」点击图片上的星标即可收藏</span>
      <router-link to="/library"><el-button type="primary">前往我的图库</el-button></router-link>
    </div>
    <div v-else class="fav-grid">
      <div v-for="obj in items" :key="obj.id" class="fav-card">
        <div class="fav-thumb" @click="openPreview(obj)">
          <img v-if="isImage(obj) && !obj._imgError" :src="`/v/${obj.id}/thumb`" :alt="nameOf(obj)" loading="lazy" @error="obj._imgError = true" />
          <span v-else class="fav-ext">{{ (obj.ext || 'FILE').toUpperCase() }}</span>
          <div class="fav-shade"></div>
          <button class="fav-star" type="button" title="取消收藏" @click.stop="unfavorite(obj)">
            <svg viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2 L15 9 L22 9.3 L16.5 13.8 L18.2 21 L12 17 L5.8 21 L7.5 13.8 L2 9.3 L9 9 Z"/></svg>
          </button>
          <span class="fav-hover">点击预览</span>
        </div>
        <div class="fav-info">
          <div class="fav-name" :title="nameOf(obj)">{{ nameOf(obj) }}</div>
          <div class="fav-meta">
            <span class="fav-size">{{ formatFileSize(obj.size) }}</span>
            <span class="fav-sep">·</span>
            <span class="fav-time">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9" /><polyline points="12 7 12 12 15 14" /></svg>
              {{ formatDate(obj.created_at) }}
            </span>
          </div>
        </div>
        <div class="fav-ops">
          <el-dropdown trigger="click" placement="top" class="fav-copy" @command="(fmt) => copyFormat(obj, fmt)">
            <button class="fav-btn is-primary" type="button">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13a5 5 0 007.54.54l3-3a5 5 0 00-7.07-7.07l-1.72 1.71" /><path d="M14 11a5 5 0 00-7.54-.54l-3 3a5 5 0 007.07 7.07l1.71-1.71" /></svg>
              复制外链
            </button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item v-for="f in FORMATS" :key="f" :command="f">{{ FORMAT_LABELS[f] }}</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
          <el-tooltip content="预览图片" placement="top">
            <button class="fav-icon-btn" type="button" @click="openPreview(obj)">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7-11-7-11-7z" /><circle cx="12" cy="12" r="3" /></svg>
            </button>
          </el-tooltip>
        </div>
      </div>
    </div>

    <div v-if="items.length < total" class="fav-more">
      <button class="fav-more-btn" type="button" :disabled="loading" @click="loadMore">
        {{ loading ? '加载中...' : `加载更多（${items.length} / ${total}）` }}
      </button>
    </div>

    <ImagePreviewDialog v-model="previewVisible" :obj="previewObj" @rename="onRename" @delete="onDelete" />
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { message } from '../utils/message'
import { apiFetch } from '../utils/api'
import { copyText, buildShareFormats } from '../utils/clipboard'
import { formatFileSize, formatDate, proxyFileUrl } from '../utils/file'
import ImagePreviewDialog from '../components/ImagePreviewDialog.vue'

const FORMATS = ['url', 'markdown', 'html', 'bbcode']
const FORMAT_LABELS = { url: '复制 URL', markdown: '复制 Markdown', html: '复制 HTML', bbcode: '复制 BBCode' }

const loading = ref(false)
const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 24

const previewVisible = ref(false)
const previewObj = ref(null)

function isImage(obj) {
  return ['jpg', 'jpeg', 'png', 'gif', 'webp', 'svg', 'bmp'].includes((obj.ext || '').toLowerCase())
}
function nameOf(obj) {
  return obj.original_name || obj.file_name || (obj.object_key || '').split('/').pop() || '未命名'
}

async function fetchFavorites(reset = false) {
  if (reset) {
    page.value = 1
    items.value = []
  }
  loading.value = true
  try {
    const data = await apiFetch(`/api/favorites?page=${page.value}&page_size=${pageSize}`)
    const list = data.items || []
    items.value = reset ? list : [...items.value, ...list]
    total.value = data.total || 0
  } catch (e) {
    message.error('加载收藏夹失败：' + (e.message || e))
  } finally {
    loading.value = false
  }
}
function loadMore() {
  page.value += 1
  fetchFavorites(false)
}

async function unfavorite(obj) {
  try {
    await apiFetch('/api/favorites/' + obj.id, { method: 'DELETE' })
    items.value = items.value.filter((x) => x.id !== obj.id)
    total.value = Math.max(0, total.value - 1)
    message.success('已取消收藏')
  } catch (e) {
    message.error('取消收藏失败：' + (e.message || e))
  }
}

async function copyFormat(obj, fmt) {
  const formats = buildShareFormats(proxyFileUrl(obj), nameOf(obj))
  const target = formats.find((f) => f.key === fmt)
  if (target) await copyText(target.value, `已复制 ${target.label}`)
}

function openPreview(obj) {
  previewObj.value = obj
  previewVisible.value = true
}

async function onRename(obj) {
  try {
    const { value } = await ElMessageBox.prompt('输入新的文件名', '重命名', {
      inputValue: nameOf(obj),
      confirmButtonText: '保存',
      cancelButtonText: '取消',
      inputValidator: (v) => (!!v && !!v.trim()) || '文件名不能为空',
    })
    const name = value.trim()
    await apiFetch('/api/files/' + obj.id, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ original_name: name }),
    })
    obj.original_name = name
    if (previewObj.value && previewObj.value.id === obj.id) previewObj.value.original_name = name
    message.success('重命名成功')
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') message.error('重命名失败：' + (e.message || e))
  }
}

async function onDelete(obj) {
  try {
    await ElMessageBox.confirm(`确定要将 <strong>${nameOf(obj)}</strong> 移入回收站吗？可在回收站中恢复或彻底删除。`, '移入回收站', {
      confirmButtonText: '移入回收站',
      cancelButtonText: '取消',
      type: 'warning',
      dangerouslyUseHTMLString: true,
    })
    await apiFetch('/api/files/' + obj.id, { method: 'DELETE' })
    items.value = items.value.filter((x) => x.id !== obj.id)
    total.value = Math.max(0, total.value - 1)
    previewVisible.value = false
    message.success('已移入回收站')
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') message.error('删除失败：' + (e.message || e))
  }
}

onMounted(() => fetchFavorites(true))
</script>

<style scoped>
.fav-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

/* ===== 顶部概览 ===== */
.fav-hero {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 16px 20px;
  border-radius: var(--radius-lg);
  background:
    radial-gradient(120% 160% at 100% 0%, var(--glow-2), transparent 60%),
    var(--grad-brand-soft);
  border: 1px solid var(--border-accent);
  overflow: hidden;
}
.fav-hero::before {
  content: "";
  position: absolute;
  inset: 0 0 auto 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(162, 173, 255, 0.5), transparent);
}
.fav-hero::after {
  content: "";
  position: absolute;
  right: -70px;
  top: -100px;
  width: 240px;
  height: 240px;
  border-radius: 50%;
  background: radial-gradient(circle, var(--glow-1), transparent 68%);
  pointer-events: none;
}
.hero-main {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.hero-icon {
  width: 44px;
  height: 44px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 13px;
  color: #fff;
  background: linear-gradient(135deg, #fbbf24, #f59e0b);
  box-shadow: 0 10px 22px -12px rgba(245, 158, 11, 0.75), inset 0 1px 0 rgba(255, 255, 255, 0.32);
}
.hero-icon svg { width: 22px; height: 22px; }
.hero-text { min-width: 0; }
.hero-eyebrow {
  display: inline-flex;
  align-items: center;
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.1em;
  color: var(--accent-light);
  margin-bottom: 3px;
}
.hero-text h2 {
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1.35;
  letter-spacing: -0.01em;
}
.hero-text p {
  margin: 5px 0 0;
  max-width: 680px;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--text-secondary);
}
.hero-side {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}
.hero-stat {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 1px;
  padding: 6px 12px;
  border-radius: 11px;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  box-shadow: var(--shadow-sm);
}
.hero-stat-label { font-size: 10.5px; color: var(--text-tertiary); }
.hero-stat-value {
  font-size: 17px;
  font-weight: 750;
  color: var(--accent-light);
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
}
.hero-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 34px;
  padding: 0 13px;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: var(--shadow-sm);
  transition: all 0.16s ease;
  white-space: nowrap;
}
.hero-btn svg { width: 14px; height: 14px; }
.hero-btn:hover:not(:disabled) {
  color: var(--accent-light);
  border-color: var(--border-accent);
  background: var(--accent-bg);
}
.hero-btn:disabled { opacity: 0.6; cursor: not-allowed; }
.hero-add {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 34px;
  padding: 0 14px;
  border: none;
  border-radius: 10px;
  background: var(--grad-brand);
  color: #fff;
  font-size: 12.5px;
  font-weight: 650;
  cursor: pointer;
  white-space: nowrap;
  text-decoration: none;
  box-shadow: 0 10px 20px -12px rgba(47, 125, 246, 0.75), inset 0 1px 0 rgba(255, 255, 255, 0.26);
  transition: transform 0.16s ease, box-shadow 0.16s ease;
}
.hero-add svg { width: 14px; height: 14px; }
.hero-add:hover { transform: translateY(-1px); box-shadow: 0 12px 24px -12px rgba(47, 125, 246, 0.85); }
.is-spin { animation: fav-spin 0.9s linear infinite; }
@keyframes fav-spin { to { transform: rotate(360deg); } }

.fav-state {
  padding: 60px 0;
  font-size: 13px;
  color: var(--text-tertiary);
  text-align: center;
}
.empty-state span:not(.empty-icon) { font-size: 12.5px; }
.empty-state a { text-decoration: none; }

/* ===== 收藏卡片 ===== */
.fav-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(212px, 1fr));
  gap: 12px;
}
.fav-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: 14px;
  overflow: hidden;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
  display: flex;
  flex-direction: column;
  transition: transform 0.2s ease, border-color 0.2s ease, box-shadow 0.2s ease;
}
.fav-card:hover {
  transform: translateY(-2px);
  border-color: var(--border-accent);
  box-shadow: 0 14px 30px -20px rgba(47, 125, 246, 0.5);
}
.fav-thumb {
  position: relative;
  aspect-ratio: 16 / 10;
  background: var(--bg-hover);
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  cursor: pointer;
}
.fav-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
  transition: transform 0.3s ease;
}
.fav-card:hover .fav-thumb img { transform: scale(1.05); }
.fav-ext { font-size: 14px; font-weight: 700; letter-spacing: 0.08em; color: var(--text-tertiary); }
.fav-shade {
  position: absolute;
  inset: auto 0 0 0;
  height: 46%;
  background: linear-gradient(180deg, transparent, rgba(10, 18, 36, 0.4));
  pointer-events: none;
}
.fav-star {
  position: absolute;
  top: 8px;
  right: 8px;
  width: 28px;
  height: 28px;
  border-radius: 9px;
  border: 1px solid rgba(255, 255, 255, 0.35);
  background: rgba(15, 23, 42, 0.42);
  color: #fbbf24;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  backdrop-filter: blur(8px);
  box-shadow: 0 4px 12px -6px rgba(15, 23, 42, 0.35);
  transition: all 0.16s ease;
}
.fav-star:hover { background: rgba(15, 23, 42, 0.65); transform: scale(1.06); }
.fav-star svg { width: 14px; height: 14px; }
.fav-hover {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(10, 18, 36, 0.4);
  color: #fff;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.02em;
  opacity: 0;
  transition: opacity 0.18s ease;
}
.fav-card:hover .fav-hover { opacity: 1; }

.fav-info { padding: 8px 10px 2px; min-width: 0; }
.fav-name {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-primary);
  line-height: 1.4;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.fav-meta {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-top: 2px;
  font-size: 11px;
  color: var(--text-tertiary);
  min-width: 0;
}
.fav-size { flex-shrink: 0; font-variant-numeric: tabular-nums; }
.fav-sep { flex-shrink: 0; opacity: 0.7; }
.fav-time {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.fav-time svg { width: 10px; height: 10px; flex-shrink: 0; opacity: 0.8; }

.fav-ops {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 7px 10px 9px;
}
.fav-copy { flex: 1; min-width: 0; }
.fav-btn {
  width: 100%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  height: 28px;
  padding: 0 8px;
  border-radius: 8px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  color: var(--text-secondary);
  font-size: 11.5px;
  font-weight: 550;
  cursor: pointer;
  transition: all 0.16s ease;
  white-space: nowrap;
}
.fav-btn svg { width: 12px; height: 12px; flex-shrink: 0; }
.fav-btn.is-primary {
  color: var(--accent-light);
  border-color: var(--border-accent);
  background: var(--accent-bg);
}
.fav-btn.is-primary:hover { color: #fff; background: var(--grad-brand); border-color: transparent; }
.fav-icon-btn {
  width: 28px;
  height: 28px;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  color: var(--text-secondary);
  cursor: pointer;
  transition: all 0.16s ease;
}
.fav-icon-btn svg { width: 13px; height: 13px; }
.fav-icon-btn:hover { color: var(--accent-light); border-color: var(--border-accent); background: var(--accent-bg); }

.fav-more { display: flex; justify-content: center; padding: 4px 0 10px; }
.fav-more-btn {
  height: 34px;
  padding: 0 18px;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: var(--shadow-sm);
  transition: all 0.16s ease;
}
.fav-more-btn:hover:not(:disabled) { color: var(--accent-light); border-color: var(--border-accent); background: var(--accent-bg); }
.fav-more-btn:disabled { opacity: 0.6; cursor: not-allowed; }

@media (max-width: 900px) {
  .fav-hero { flex-direction: column; align-items: flex-start; }
  .hero-side { width: 100%; flex-wrap: wrap; }
}
@media (max-width: 640px) {
  .fav-grid { grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 10px; }
}
</style>
