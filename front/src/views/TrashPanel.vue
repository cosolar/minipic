<template>
  <div class="trash-panel">
    <section class="trash-hero">
      <div class="hero-main">
        <div class="hero-icon is-danger">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <polyline points="3 6 5 6 21 6" />
            <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
            <line x1="10" y1="11" x2="10" y2="17" />
            <line x1="14" y1="11" x2="14" y2="17" />
          </svg>
        </div>
        <div class="hero-text">
          <span class="hero-eyebrow is-danger">TRASH</span>
          <h2>回收站</h2>
          <p>回收站中的图片不会再对外访问，可随时恢复{{ retentionText }}。</p>
        </div>
      </div>
      <div class="hero-side">
        <div class="hero-stat">
          <span class="hero-stat-label">待处理</span>
          <b class="hero-stat-value is-danger">{{ total }}</b>
        </div>
        <button class="hero-btn" type="button" :disabled="loading" @click="fetchTrash(true)">
          <svg :class="{ 'is-spin': loading }" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <polyline points="23 4 23 10 17 10" />
            <polyline points="1 20 1 14 7 14" />
            <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15" />
          </svg>
          刷新
        </button>
        <button class="hero-danger" type="button" :disabled="total === 0 || emptying" @click="emptyAll">
          <svg v-if="!emptying" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6" /><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" /></svg>
          <svg v-else class="is-spin" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="23 4 23 10 17 10" /><polyline points="1 20 1 14 7 14" /><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15" /></svg>
          {{ emptying ? '清空中...' : '清空回收站' }}
        </button>
      </div>
    </section>

    <div v-if="loading && items.length === 0" class="trash-state">加载中...</div>
    <div v-else-if="items.length === 0" class="empty-state">
      <span class="empty-icon">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
      </span>
      <p>回收站是空的</p>
      <span>在「我的图库」删除图片后会先移到这里，删除后一定天数内可恢复</span>
      <router-link to="/library"><el-button type="primary">前往我的图库</el-button></router-link>
    </div>
    <div v-else class="trash-grid">
      <div v-for="obj in items" :key="obj.id" class="trash-card">
        <div class="trash-thumb">
          <img v-if="thumbUrls[obj.id]" :src="thumbUrls[obj.id]" alt="" />
          <span v-else class="trash-ext">{{ (obj.ext || 'FILE').toUpperCase() }}</span>
          <div class="trash-shade"></div>
          <span class="trash-badge">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6" /><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" /></svg>
            已删除
          </span>
        </div>
        <div class="trash-info">
          <div class="trash-name" :title="nameOf(obj)">{{ nameOf(obj) }}</div>
          <div class="trash-meta">
            <span class="trash-size">{{ formatFileSize(obj.size) }}</span>
            <span class="trash-sep">·</span>
            <span class="trash-by" :title="'操作人：' + (obj.deleted_by || '未知操作人')">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" /><circle cx="12" cy="7" r="4" /></svg>
              {{ obj.deleted_by || '未知操作人' }}
            </span>
          </div>
          <div class="trash-meta is-sub">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9" /><polyline points="12 7 12 12 15 14" /></svg>
            删除于 {{ formatDate(obj.deleted_at) }}
          </div>
        </div>
        <div class="trash-ops">
          <button class="trash-btn is-primary" type="button" @click="restore(obj)">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="1 4 1 10 7 10" /><path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10" /></svg>
            恢复
          </button>
          <button class="trash-btn is-danger" type="button" @click="purge(obj)">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6" /><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" /></svg>
            彻底删除
          </button>
        </div>
      </div>
    </div>

    <div v-if="items.length < total" class="trash-more">
      <button class="trash-more-btn" type="button" :disabled="loading" @click="loadMore">
        {{ loading ? '加载中...' : `加载更多（${items.length} / ${total}）` }}
      </button>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { message } from '../utils/message'
import { apiFetch, apiFetchBlob } from '../utils/api'
import { formatFileSize, formatDate } from '../utils/file'

const loading = ref(false)
const emptying = ref(false)
const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 24
const retentionDays = ref(0)
const thumbUrls = ref({})
const thumbFailed = ref({})

function revokeThumb(id) {
  const url = thumbUrls.value[id]
  if (url) {
    URL.revokeObjectURL(url)
    delete thumbUrls.value[id]
  }
}

function clearThumbs() {
  Object.keys(thumbUrls.value).forEach(revokeThumb)
  thumbFailed.value = {}
}

// 回收站缩略图需 Bearer 鉴权，拉取为本地 Blob URL；失败则回退格式占位
async function loadThumb(obj) {
  if (thumbUrls.value[obj.id] || thumbFailed.value[obj.id]) return
  try {
    const { blob } = await apiFetchBlob(`/api/files/${obj.id}/trash-thumb`)
    if (!blob || !blob.size) throw new Error('empty')
    if (!items.value.some((x) => x.id === obj.id)) return
    thumbUrls.value[obj.id] = URL.createObjectURL(blob)
  } catch {
    thumbFailed.value[obj.id] = true
  }
}

const retentionText = computed(() => {
  if (!retentionDays.value) return ''
  return `；超过 ${retentionDays.value} 天未恢复将被自动彻底清理`
})

function nameOf(obj) {
  return obj.original_name || obj.file_name || (obj.object_key || '').split('/').pop() || '未命名'
}

async function fetchTrash(reset = false) {
  if (reset) {
    page.value = 1
    items.value = []
    clearThumbs()
  }
  loading.value = true
  try {
    const data = await apiFetch(`/api/files/trash?page=${page.value}&page_size=${pageSize}`)
    const list = data.items || []
    items.value = reset ? list : [...items.value, ...list]
    total.value = data.total || 0
    retentionDays.value = data.retention_days || 0
    list.forEach(loadThumb)
  } catch (e) {
    message.error('加载回收站失败：' + (e.message || e))
  } finally {
    loading.value = false
  }
}

function loadMore() {
  page.value += 1
  fetchTrash(false)
}

async function restore(obj) {
  try {
    await apiFetch(`/api/files/${obj.id}/restore`, { method: 'POST' })
    revokeThumb(obj.id)
    items.value = items.value.filter((x) => x.id !== obj.id)
    total.value = Math.max(0, total.value - 1)
    message.success('已恢复到图库')
  } catch (e) {
    message.error('恢复失败：' + (e.message || e))
  }
}

async function purge(obj) {
  try {
    await ElMessageBox.confirm(
      `确定要彻底删除 <strong>${escapeHtml(nameOf(obj))}</strong> 吗？<br>对象存储中的原图与派生版本将一并删除，<strong>不可恢复</strong>。`,
      '彻底删除',
      { confirmButtonText: '彻底删除', cancelButtonText: '取消', type: 'error', dangerouslyUseHTMLString: true }
    )
    await apiFetch(`/api/files/${obj.id}/purge`, { method: 'DELETE' })
    revokeThumb(obj.id)
    items.value = items.value.filter((x) => x.id !== obj.id)
    total.value = Math.max(0, total.value - 1)
    message.success('已彻底删除')
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') message.error('彻底删除失败：' + (e.message || e))
  }
}

async function emptyAll() {
  try {
    await ElMessageBox.confirm(
      `确定要清空回收站吗？共 <strong>${total.value}</strong> 张图片将被彻底删除，对象存储中的文件与派生版本一并清理，<strong>不可恢复</strong>。`,
      '清空回收站',
      { confirmButtonText: '清空', cancelButtonText: '取消', type: 'error', dangerouslyUseHTMLString: true }
    )
    emptying.value = true
    const data = await apiFetch('/api/files/trash/empty', { method: 'POST' })
    clearThumbs()
    items.value = []
    total.value = 0
    const failed = (data.failed || []).length
    if (failed > 0) message.warning(`已彻底删除 ${data.deleted || 0} 张，失败 ${failed} 张`)
    else message.success(`已彻底删除 ${data.deleted || 0} 张图片`)
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') message.error('清空失败：' + (e.message || e))
  } finally {
    emptying.value = false
  }
}

function escapeHtml(text) {
  return String(text || '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
}

onMounted(() => fetchTrash(true))
onUnmounted(clearThumbs)
</script>

<style scoped>
.trash-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

/* ===== 顶部概览（危险语义） ===== */
.trash-hero {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 16px 20px;
  border-radius: var(--radius-lg);
  background:
    radial-gradient(120% 160% at 100% 0%, rgba(239, 68, 68, 0.14), transparent 60%),
    linear-gradient(135deg, rgba(239, 68, 68, 0.09), rgba(248, 113, 113, 0.04));
  border: 1px solid rgba(239, 68, 68, 0.24);
  overflow: hidden;
}
.trash-hero::before {
  content: "";
  position: absolute;
  inset: 0 0 auto 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(248, 113, 113, 0.55), transparent);
}
.trash-hero::after {
  content: "";
  position: absolute;
  right: -70px;
  top: -100px;
  width: 240px;
  height: 240px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(239, 68, 68, 0.18), transparent 68%);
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
}
.hero-icon.is-danger {
  background: linear-gradient(135deg, #fb7185, #ef4444);
  box-shadow: 0 10px 22px -12px rgba(239, 68, 68, 0.7), inset 0 1px 0 rgba(255, 255, 255, 0.3);
}
.hero-icon svg { width: 22px; height: 22px; }
.hero-text { min-width: 0; }
.hero-eyebrow {
  display: inline-flex;
  align-items: center;
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.1em;
  margin-bottom: 3px;
  color: var(--accent-light);
}
.hero-eyebrow.is-danger { color: var(--error); }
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
.hero-stat-value.is-danger { color: var(--error); }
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
.hero-danger {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 34px;
  padding: 0 14px;
  border: none;
  border-radius: 10px;
  background: linear-gradient(135deg, #fb7185, #ef4444);
  color: #fff;
  font-size: 12.5px;
  font-weight: 650;
  cursor: pointer;
  white-space: nowrap;
  box-shadow: 0 10px 20px -12px rgba(239, 68, 68, 0.75), inset 0 1px 0 rgba(255, 255, 255, 0.26);
  transition: transform 0.16s ease, box-shadow 0.16s ease, opacity 0.16s ease;
}
.hero-danger svg { width: 14px; height: 14px; }
.hero-danger:hover:not(:disabled) { transform: translateY(-1px); box-shadow: 0 12px 24px -12px rgba(239, 68, 68, 0.85); }
.hero-danger:disabled { opacity: 0.5; cursor: not-allowed; }
.is-spin { animation: trash-spin 0.9s linear infinite; }
@keyframes trash-spin { to { transform: rotate(360deg); } }

.trash-state {
  padding: 60px 0;
  font-size: 13px;
  color: var(--text-tertiary);
  text-align: center;
}
.empty-state span:not(.empty-icon) { font-size: 12.5px; }
.empty-state a { text-decoration: none; }

/* ===== 回收站卡片 ===== */
.trash-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(212px, 1fr));
  gap: 12px;
}
.trash-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: 14px;
  overflow: hidden;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
  display: flex;
  flex-direction: column;
  transition: transform 0.2s ease, border-color 0.2s ease, box-shadow 0.2s ease;
}
.trash-card:hover {
  transform: translateY(-2px);
  border-color: rgba(239, 68, 68, 0.32);
  box-shadow: 0 14px 30px -20px rgba(239, 68, 68, 0.45);
}
.trash-thumb {
  position: relative;
  aspect-ratio: 16 / 10;
  background: var(--bg-hover);
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}
.trash-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
  filter: saturate(0.85);
  transition: transform 0.3s ease, filter 0.25s ease;
}
.trash-card:hover .trash-thumb img { transform: scale(1.04); filter: none; }
.trash-ext { font-size: 14px; font-weight: 700; letter-spacing: 0.08em; color: var(--text-tertiary); }
.trash-shade {
  position: absolute;
  inset: 0 0 auto 0;
  height: 44%;
  background: linear-gradient(180deg, rgba(10, 18, 36, 0.32), transparent);
  pointer-events: none;
}
.trash-badge {
  position: absolute;
  top: 8px;
  left: 8px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 22px;
  padding: 0 8px;
  border-radius: 999px;
  font-size: 10.5px;
  font-weight: 650;
  color: #fff;
  background: rgba(220, 38, 38, 0.72);
  border: 1px solid rgba(255, 255, 255, 0.26);
  backdrop-filter: blur(8px);
  box-shadow: 0 6px 14px -8px rgba(15, 23, 42, 0.45);
}
.trash-badge svg { width: 10px; height: 10px; }

.trash-info {
  padding: 8px 10px 2px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.trash-name {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-primary);
  line-height: 1.4;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.trash-meta {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  color: var(--text-tertiary);
  min-width: 0;
  line-height: 1.5;
}
.trash-meta svg { width: 10px; height: 10px; flex-shrink: 0; opacity: 0.8; }
.trash-size { flex-shrink: 0; font-variant-numeric: tabular-nums; }
.trash-sep { flex-shrink: 0; opacity: 0.7; }
.trash-by {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.trash-meta.is-sub { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

.trash-ops {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 7px 10px 9px;
}
.trash-btn {
  flex: 1;
  min-width: 0;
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
.trash-btn svg { width: 12px; height: 12px; flex-shrink: 0; }
.trash-btn.is-primary {
  color: var(--accent-light);
  border-color: var(--border-accent);
  background: var(--accent-bg);
}
.trash-btn.is-primary:hover { color: #fff; background: var(--grad-brand); border-color: transparent; }
.trash-btn.is-danger {
  color: var(--error);
  border-color: rgba(239, 68, 68, 0.3);
  background: var(--error-bg);
}
.trash-btn.is-danger:hover { color: #fff; background: linear-gradient(135deg, #fb7185, #ef4444); border-color: transparent; }

.trash-more { display: flex; justify-content: center; padding: 4px 0 10px; }
.trash-more-btn {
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
.trash-more-btn:hover:not(:disabled) { color: var(--accent-light); border-color: var(--border-accent); background: var(--accent-bg); }
.trash-more-btn:disabled { opacity: 0.6; cursor: not-allowed; }

@media (max-width: 900px) {
  .trash-hero { flex-direction: column; align-items: flex-start; }
  .hero-side { width: 100%; flex-wrap: wrap; }
}
@media (max-width: 640px) {
  .trash-grid { grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 10px; }
}
</style>
