<template>
  <div class="audit-panel">
    <!-- 顶部概览 -->
    <section class="audit-hero">
      <div class="hero-main">
        <div class="hero-icon">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 3l7 3v5.5c0 4.4-2.9 8.2-7 9.5-4.1-1.3-7-5.1-7-9.5V6l7-3z" />
            <path d="M9 12l2 2 4-4" />
          </svg>
        </div>
        <div class="hero-text">
          <span class="hero-eyebrow">SECURITY &amp; AUDIT</span>
          <h2>操作审计</h2>
          <p>记录平台上的关键操作与登录行为，方便追溯每一次上传、修改与配置变更。</p>
        </div>
      </div>
      <div class="hero-side">
        <div class="hero-stat">
          <span class="hero-stat-label">记录总数</span>
          <b class="hero-stat-value">{{ total }}</b>
        </div>
        <button class="hero-refresh" type="button" :disabled="loading" @click="fetchLogs">
          <svg :class="{ 'is-spin': loading }" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <polyline points="23 4 23 10 17 10" />
            <polyline points="1 20 1 14 7 14" />
            <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15" />
          </svg>
          刷新
        </button>
      </div>
    </section>

    <!-- 筛选栏 -->
    <section class="audit-filters">
      <div class="filter-search">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <circle cx="11" cy="11" r="7" />
          <line x1="21" y1="21" x2="16.65" y2="16.65" />
        </svg>
        <input
          v-model="filters.keyword"
          type="text"
          placeholder="搜索操作人、目标或详情关键词…"
          @keyup.enter="reload"
        />
        <button v-if="filters.keyword" class="clear-btn" type="button" title="清空" @click="filters.keyword = ''; reload()">×</button>
      </div>

      <div class="filter-select">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M4 6h16M7 12h10M10 18h4" />
        </svg>
        <el-select v-model="filters.action" placeholder="全部动作" clearable class="action-select" @change="reload">
          <el-option v-for="a in actions" :key="a" :label="actionLabel(a)" :value="a" />
        </el-select>
      </div>

      <div class="status-seg" role="tablist">
        <button
          v-for="s in statusOptions"
          :key="s.value"
          type="button"
          :class="{ 'is-active': filters.status === s.value }"
          @click="setStatus(s.value)"
        >
          <i v-if="s.dot" class="seg-dot" :class="s.dot"></i>
          {{ s.label }}
        </button>
      </div>

      <button v-if="hasFilter" class="reset-btn" type="button" @click="resetFilters">重置筛选</button>
    </section>

    <!-- 日志列表 -->
    <section class="audit-card">
      <div class="card-head">
        <div class="card-title">
          <h3>操作记录</h3>
          <span class="count-pill">{{ total }}</span>
          <span v-if="hasFilter" class="filter-hint">已按条件筛选</span>
        </div>
        <div class="card-tools">
          <span class="tool-label">每页</span>
          <el-select v-model="pageSize" size="small" class="size-select" @change="reload">
            <el-option :value="20" label="20 条" />
            <el-option :value="50" label="50 条" />
            <el-option :value="100" label="100 条" />
          </el-select>
        </div>
      </div>

      <div class="table-wrap">
        <el-table
          v-loading="loading"
          :data="items"
          class="audit-table"
          size="small"
          row-key="id"
          @row-click="openDetail"
        >
          <el-table-column label="时间" width="128">
            <template #default="{ row }">
              <div class="time-cell">
                <span class="time-date">{{ splitTime(row.created_at).date }}</span>
                <span class="time-clock">{{ splitTime(row.created_at).time }}</span>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="操作人" width="150">
            <template #default="{ row }">
              <div class="user-cell">
                <span class="user-avatar" :style="{ background: avatarBg(row.username) }">
                  {{ initialOf(row.username) }}
                </span>
                <span class="user-name">{{ row.username || '未知用户' }}</span>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="动作" width="152">
            <template #default="{ row }">
              <span class="action-tag" :class="'tone-' + actionTone(row.action)">
                <i class="action-dot"></i>{{ actionLabel(row.action) }}
              </span>
            </template>
          </el-table-column>

          <el-table-column label="目标" min-width="170" show-overflow-tooltip>
            <template #default="{ row }">
              <span v-if="row.target" class="target-chip">{{ row.target }}</span>
              <span v-else class="cell-muted">—</span>
            </template>
          </el-table-column>

          <el-table-column label="详情" min-width="240" show-overflow-tooltip>
            <template #default="{ row }">
              <span v-if="row.detail" class="detail-text">{{ row.detail }}</span>
              <span v-else class="cell-muted">—</span>
            </template>
          </el-table-column>

          <el-table-column label="IP" width="128">
            <template #default="{ row }">
              <span v-if="row.ip" class="ip-chip">{{ row.ip }}</span>
              <span v-else class="cell-muted">—</span>
            </template>
          </el-table-column>

          <el-table-column label="状态" width="96" align="center">
            <template #default="{ row }">
              <span class="status-tag" :class="row.status === 'success' ? 'is-ok' : 'is-fail'">
                <i class="status-dot"></i>{{ row.status === 'success' ? '成功' : '失败' }}
              </span>
            </template>
          </el-table-column>

          <template #empty>
            <div class="audit-empty">
              <div class="empty-art">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M12 3l7 3v5.5c0 4.4-2.9 8.2-7 9.5-4.1-1.3-7-5.1-7-9.5V6l7-3z" />
                  <path d="M9 12l2 2 4-4" />
                </svg>
              </div>
              <h4>{{ hasFilter ? '没有符合条件的记录' : '暂无审计记录' }}</h4>
              <p>{{ hasFilter ? '试试更换关键词或清空筛选条件。' : '平台上的关键操作会自动记录在这里。' }}</p>
              <button v-if="hasFilter" class="reset-btn" type="button" @click="resetFilters">清空筛选</button>
            </div>
          </template>
        </el-table>
      </div>

      <div class="audit-pager">
        <span class="pager-info">共 <b>{{ total }}</b> 条记录</span>
        <el-pagination
          v-model:current-page="page"
          :page-size="pageSize"
          :total="total"
          :page-sizes="[20, 50, 100]"
          layout="prev, pager, next, jumper"
          background
          small
          @current-change="fetchLogs"
        />
      </div>
    </section>

    <!-- 详情弹窗 -->
    <el-dialog v-model="detailVisible" width="560px" class="audit-detail-dialog" :show-close="false" append-to-body>
      <template #header>
        <div class="detail-head">
          <div class="detail-head-icon" :class="detailRow && detailRow.status !== 'success' ? 'is-fail' : 'is-ok'">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M12 3l7 3v5.5c0 4.4-2.9 8.2-7 9.5-4.1-1.3-7-5.1-7-9.5V6l7-3z" />
              <path v-if="detailRow && detailRow.status === 'success'" d="M9 12l2 2 4-4" />
              <path v-else d="M12 8v5M12 16h.01" />
            </svg>
          </div>
          <div class="detail-head-text">
            <h3>{{ detailRow ? actionLabel(detailRow.action) : '记录详情' }}</h3>
            <p>{{ detailRow ? formatDate(detailRow.created_at) : '' }}</p>
          </div>
          <button class="detail-close" type="button" @click="detailVisible = false">×</button>
        </div>
      </template>
      <div v-if="detailRow" class="detail-body">
        <div class="detail-grid">
          <div class="detail-item">
            <span>操作人</span>
            <b>{{ detailRow.username || '未知用户' }}</b>
          </div>
          <div class="detail-item">
            <span>状态</span>
            <b :class="detailRow.status === 'success' ? 'txt-ok' : 'txt-fail'">{{ detailRow.status === 'success' ? '成功' : '失败' }}</b>
          </div>
          <div class="detail-item">
            <span>动作标识</span>
            <b class="mono">{{ detailRow.action }}</b>
          </div>
          <div class="detail-item">
            <span>IP 地址</span>
            <b class="mono">{{ detailRow.ip || '—' }}</b>
          </div>
        </div>
        <div class="detail-block">
          <span>目标</span>
          <p class="mono">{{ detailRow.target || '—' }}</p>
        </div>
        <div class="detail-block">
          <span>详情</span>
          <p class="detail-pre">{{ detailRow.detail || '—' }}</p>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, reactive, ref, onMounted } from 'vue'
import { apiFetch } from '../utils/api'
import { message } from '../utils/message'
import { formatDate } from '../utils/file'

const ACTION_LABELS = {
  'auth.login': '登录',
  'auth.register': '注册',
  'auth.email_change': '更换邮箱',
  'auth.email_bind': '绑定邮箱',
  'auth.profile_update': '修改资料',
  'file.upload': '上传文件',
  'file.update': '修改文件',
  'file.recycle': '移入回收站',
  'file.restore': '恢复文件',
  'file.purge': '彻底删除',
  'file.batch_recycle': '批量删除',
  'user.create': '新建用户',
  'user.update': '修改用户',
  'user.reset_password': '重置密码',
  'bucket.create': '新建存储桶',
  'bucket.update': '修改存储桶',
  'bucket.delete': '删除存储桶',
  'settings.site': '修改站点设置',
  'settings.storage': '修改存储配置',
  'shortlink.create': '生成短链',
  'shortlink.update': '修改短链',
  'shortlink.delete': '删除短链',
}

const ACTION_TONES = {
  auth: 'blue',
  file: 'teal',
  user: 'amber',
  bucket: 'cyan',
  settings: 'violet',
  shortlink: 'pink',
}

const AVATAR_BGS = [
  'linear-gradient(135deg, #4f8cff, #2f6bf6)',
  'linear-gradient(135deg, #38bdf8, #0ea5e9)',
  'linear-gradient(135deg, #8b5cf6, #6d4aff)',
  'linear-gradient(135deg, #34d399, #10b981)',
  'linear-gradient(135deg, #f59e0b, #f97316)',
  'linear-gradient(135deg, #f472b6, #ec4899)',
]

function actionLabel(a) {
  return ACTION_LABELS[a] || a
}

function actionTone(a) {
  const prefix = String(a || '').split('.')[0]
  return ACTION_TONES[prefix] || 'gray'
}

function splitTime(v) {
  const text = formatDate(v) || ''
  const [date = '—', ...rest] = text.split(' ')
  return { date, time: rest.join(' ') || '' }
}

function initialOf(name) {
  const s = String(name || '').trim()
  return s ? s[0].toUpperCase() : '?'
}

function avatarBg(name) {
  const s = String(name || '')
  let h = 0
  for (let i = 0; i < s.length; i += 1) h = (h * 31 + s.charCodeAt(i)) >>> 0
  return AVATAR_BGS[h % AVATAR_BGS.length]
}

const statusOptions = [
  { value: '', label: '全部' },
  { value: 'success', label: '成功', dot: 'is-ok' },
  { value: 'failure', label: '失败', dot: 'is-fail' },
]

const loading = ref(false)
const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const actions = ref([])
const filters = reactive({ keyword: '', action: '', status: '' })
const detailVisible = ref(false)
const detailRow = ref(null)

const hasFilter = computed(() => !!(filters.keyword.trim() || filters.action || filters.status))

function openDetail(row) {
  detailRow.value = row
  detailVisible.value = true
}

function setStatus(value) {
  if (filters.status === value) return
  filters.status = value
  reload()
}

function resetFilters() {
  filters.keyword = ''
  filters.action = ''
  filters.status = ''
  reload()
}

async function fetchLogs() {
  loading.value = true
  try {
    const params = new URLSearchParams({ page: String(page.value), page_size: String(pageSize.value) })
    if (filters.keyword.trim()) params.set('keyword', filters.keyword.trim())
    if (filters.action) params.set('action', filters.action)
    if (filters.status) params.set('status', filters.status)
    const data = await apiFetch(`/api/audit-logs?${params.toString()}`)
    items.value = data.items || []
    total.value = data.total || 0
  } catch (e) {
    message.error('加载审计日志失败：' + (e.message || e))
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  fetchLogs()
}

async function fetchActions() {
  try {
    const data = await apiFetch('/api/audit-logs/actions')
    actions.value = data.actions || []
  } catch { /* ignore */ }
}

onMounted(() => {
  fetchActions()
  fetchLogs()
})
</script>

<style scoped>
.audit-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

/* ===== 顶部概览 ===== */
.audit-hero {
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
.audit-hero::before {
  content: "";
  position: absolute;
  inset: 0 0 auto 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(162, 173, 255, 0.5), transparent);
}
.audit-hero::after {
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
  background: var(--grad-brand);
  box-shadow: 0 10px 22px -12px rgba(47, 125, 246, 0.7), inset 0 1px 0 rgba(255, 255, 255, 0.32);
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
.hero-refresh {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 34px;
  padding: 0 14px;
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
.hero-refresh svg { width: 14px; height: 14px; }
.hero-refresh:hover:not(:disabled) {
  color: var(--accent-light);
  border-color: var(--border-accent);
  background: var(--accent-bg);
}
.hero-refresh:disabled { opacity: 0.6; cursor: not-allowed; }
.is-spin { animation: audit-spin 0.9s linear infinite; }
@keyframes audit-spin { to { transform: rotate(360deg); } }

/* ===== 筛选栏 ===== */
.audit-filters {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  box-shadow: var(--shadow-sm);
}
.filter-search {
  position: relative;
  display: flex;
  align-items: center;
  gap: 7px;
  flex: 1 1 240px;
  min-width: 200px;
  max-width: 380px;
  height: 32px;
  padding: 0 10px;
  border-radius: 9px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  transition: border-color 0.16s ease, box-shadow 0.16s ease, background 0.16s ease;
}
.filter-search:focus-within {
  border-color: var(--accent);
  background: var(--bg-card);
  box-shadow: 0 0 0 3px var(--accent-bg);
}
.filter-search svg { width: 14px; height: 14px; color: var(--text-tertiary); flex-shrink: 0; }
.filter-search input {
  flex: 1;
  min-width: 0;
  height: 100%;
  border: none;
  outline: none;
  background: transparent;
  color: var(--text-primary);
  font-size: 12.5px;
}
.filter-search input::placeholder { color: var(--text-tertiary); }
.clear-btn {
  width: 18px;
  height: 18px;
  border: none;
  border-radius: 50%;
  background: var(--bg-hover);
  color: var(--text-tertiary);
  font-size: 13px;
  line-height: 1;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.clear-btn:hover { color: var(--text-primary); }

.filter-select {
  display: flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 4px 0 10px;
  border-radius: 9px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
}
.filter-select > svg { width: 14px; height: 14px; color: var(--text-tertiary); flex-shrink: 0; }
.action-select { width: 138px; }
.action-select :deep(.el-select__wrapper),
.action-select :deep(.el-input__wrapper) {
  box-shadow: none !important;
  background: transparent !important;
  padding-left: 2px;
  min-height: 28px;
}
.size-select { width: 88px; }

.status-seg {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 3px;
  height: 32px;
  border-radius: 9px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
}
.status-seg button {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 24px;
  padding: 0 11px;
  border: none;
  border-radius: 7px;
  background: transparent;
  color: var(--text-tertiary);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.15s ease;
}
.status-seg button:hover { color: var(--text-secondary); }
.status-seg button.is-active {
  background: var(--bg-card);
  color: var(--accent-light);
  font-weight: 650;
  box-shadow: var(--shadow-sm);
}
.seg-dot { width: 6px; height: 6px; border-radius: 50%; }
.seg-dot.is-ok { background: #22c55e; }
.seg-dot.is-fail { background: #ef4444; }

.reset-btn {
  height: 30px;
  padding: 0 12px;
  border-radius: 9px;
  border: 1px solid var(--border-subtle);
  background: transparent;
  color: var(--text-secondary);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s ease;
  white-space: nowrap;
}
.reset-btn:hover {
  color: var(--accent-light);
  border-color: var(--border-accent);
  background: var(--accent-bg);
}

/* ===== 列表卡片 ===== */
.audit-card {
  border-radius: var(--radius-lg);
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  box-shadow: var(--shadow-sm);
  overflow: hidden;
}
.card-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 11px 14px;
  border-bottom: 1px solid var(--border-subtle);
  background: linear-gradient(180deg, var(--bg-elevated), var(--bg-card));
}
.card-title {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.card-title h3 {
  margin: 0;
  font-size: 14px;
  font-weight: 650;
  color: var(--text-primary);
}
.count-pill {
  min-width: 22px;
  height: 20px;
  padding: 0 7px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 999px;
  background: var(--accent-bg);
  color: var(--accent-light);
  font-size: 11.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.filter-hint {
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--warning-bg);
  color: var(--warning);
  font-size: 11px;
  font-weight: 600;
}
.card-tools {
  display: flex;
  align-items: center;
  gap: 6px;
}
.tool-label { font-size: 11.5px; color: var(--text-tertiary); }
.size-select :deep(.el-select__wrapper),
.size-select :deep(.el-input__wrapper) {
  min-height: 28px;
  border-radius: 8px;
  background: var(--bg-elevated);
  box-shadow: 0 0 0 1px var(--border-subtle) inset;
}

.table-wrap { padding: 2px 6px 0; }

.audit-table {
  --el-table-border-color: transparent;
  --el-table-row-hover-bg-color: var(--bg-elevated);
  --el-table-header-bg-color: transparent;
  --el-table-bg-color: transparent;
  --el-table-tr-bg-color: transparent;
  background: transparent;
  width: 100%;
}
.audit-table :deep(.el-table__inner-wrapper::before) { display: none; }
.audit-table :deep(th.el-table__cell) {
  background: transparent !important;
  border-bottom: 1px solid var(--border-subtle) !important;
  padding: 8px 0;
  font-size: 11.5px;
  font-weight: 650;
  letter-spacing: 0.03em;
  color: var(--text-tertiary);
}
.audit-table :deep(td.el-table__cell) {
  border-bottom: 1px solid var(--border-subtle) !important;
  padding: 9px 0;
}
.audit-table :deep(.el-table__row) { cursor: pointer; }
.audit-table :deep(.el-table__row:last-child td.el-table__cell) { border-bottom: none !important; }
.audit-table :deep(.el-table__body tr:hover > td.el-table__cell) { background: var(--bg-elevated) !important; }
.audit-table :deep(.cell) { padding: 0 10px; line-height: 1.45; }
.audit-table :deep(.el-table__empty-block) { background: transparent; }

.time-cell { display: flex; flex-direction: column; gap: 1px; font-variant-numeric: tabular-nums; }
.time-date { font-size: 12px; font-weight: 600; color: var(--text-primary); white-space: nowrap; }
.time-clock { font-size: 11.5px; color: var(--text-tertiary); white-space: nowrap; }

.user-cell { display: flex; align-items: center; gap: 7px; min-width: 0; }
.user-avatar {
  width: 24px;
  height: 24px;
  flex-shrink: 0;
  border-radius: 8px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-size: 11px;
  font-weight: 700;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.28);
}
.user-name {
  font-size: 12.5px;
  font-weight: 550;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.action-tag {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 22px;
  padding: 0 8px;
  border-radius: 7px;
  font-size: 11.5px;
  font-weight: 600;
  white-space: nowrap;
  border: 1px solid transparent;
}
.action-dot { width: 5px; height: 5px; border-radius: 50%; background: currentColor; flex-shrink: 0; }
.action-tag.tone-blue { color: #2563eb; background: rgba(59, 130, 246, 0.11); border-color: rgba(59, 130, 246, 0.18); }
.action-tag.tone-teal { color: #0d9488; background: rgba(20, 184, 166, 0.11); border-color: rgba(20, 184, 166, 0.18); }
.action-tag.tone-amber { color: #d97706; background: rgba(245, 158, 11, 0.12); border-color: rgba(245, 158, 11, 0.2); }
.action-tag.tone-cyan { color: #0891b2; background: rgba(6, 182, 212, 0.11); border-color: rgba(6, 182, 212, 0.18); }
.action-tag.tone-violet { color: #7c3aed; background: rgba(139, 92, 246, 0.11); border-color: rgba(139, 92, 246, 0.18); }
.action-tag.tone-pink { color: #db2777; background: rgba(236, 72, 153, 0.11); border-color: rgba(236, 72, 153, 0.18); }
.action-tag.tone-gray { color: var(--text-secondary); background: var(--bg-elevated); border-color: var(--border-subtle); }

.target-chip {
  display: inline-block;
  max-width: 100%;
  padding: 1px 7px;
  border-radius: 6px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 11.5px;
  color: var(--text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  vertical-align: middle;
}
.detail-text {
  font-size: 12px;
  color: var(--text-secondary);
  display: inline-block;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  vertical-align: middle;
}
.ip-chip {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 11.5px;
  color: var(--text-tertiary);
}
.cell-muted { color: var(--text-tertiary); }

.status-tag {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 22px;
  padding: 0 9px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 650;
  white-space: nowrap;
}
.status-dot { width: 5px; height: 5px; border-radius: 50%; background: currentColor; }
.status-tag.is-ok { color: #16a34a; background: var(--success-bg); }
.status-tag.is-fail { color: #dc2626; background: var(--error-bg); }

.audit-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 7px;
  padding: 34px 16px;
}
.empty-art {
  width: 52px;
  height: 52px;
  border-radius: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--accent-bg);
  border: 1px solid var(--border-subtle);
  color: var(--accent-light);
  margin-bottom: 2px;
}
.empty-art svg { width: 26px; height: 26px; }
.audit-empty h4 { margin: 0; font-size: 13.5px; font-weight: 650; color: var(--text-primary); }
.audit-empty p { margin: 0; font-size: 12px; color: var(--text-tertiary); }

.audit-pager {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 14px;
  border-top: 1px solid var(--border-subtle);
  background: linear-gradient(0deg, var(--bg-elevated), var(--bg-card));
}
.pager-info { font-size: 12px; color: var(--text-tertiary); }
.pager-info b { color: var(--text-primary); font-weight: 650; font-variant-numeric: tabular-nums; }
.audit-pager :deep(.el-pagination) { --el-pagination-button-bg-color: transparent; }
.audit-pager :deep(.el-pagination.is-background .el-pager li) {
  border-radius: 8px;
  background: transparent;
  color: var(--text-secondary);
  font-weight: 500;
}
.audit-pager :deep(.el-pagination.is-background .el-pager li.is-active) {
  background: var(--grad-brand);
  color: #fff;
  font-weight: 650;
}
.audit-pager :deep(.el-pagination.is-background .btn-prev),
.audit-pager :deep(.el-pagination.is-background .btn-next) {
  border-radius: 8px;
  background: transparent;
}

/* ===== 详情弹窗 ===== */
.detail-head {
  display: flex;
  align-items: center;
  gap: 11px;
  padding-right: 6px;
}
.detail-head-icon {
  width: 38px;
  height: 38px;
  flex-shrink: 0;
  border-radius: 11px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
}
.detail-head-icon.is-ok {
  background: linear-gradient(135deg, #34d399, #10b981);
  box-shadow: 0 8px 18px -10px rgba(16, 185, 129, 0.8);
}
.detail-head-icon.is-fail {
  background: linear-gradient(135deg, #f87171, #ef4444);
  box-shadow: 0 8px 18px -10px rgba(239, 68, 68, 0.8);
}
.detail-head-icon svg { width: 19px; height: 19px; }
.detail-head-text { min-width: 0; flex: 1; }
.detail-head-text h3 { margin: 0; font-size: 15px; font-weight: 700; color: var(--text-primary); }
.detail-head-text p { margin: 2px 0 0; font-size: 12px; color: var(--text-tertiary); }
.detail-close {
  width: 26px;
  height: 26px;
  border: none;
  border-radius: 8px;
  background: var(--bg-elevated);
  color: var(--text-tertiary);
  font-size: 16px;
  line-height: 1;
  cursor: pointer;
}
.detail-close:hover { color: var(--text-primary); background: var(--bg-hover); }

.detail-body { display: flex; flex-direction: column; gap: 10px; }
.detail-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}
.detail-item {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 9px 11px;
  border-radius: 10px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
  min-width: 0;
}
.detail-item span { font-size: 11px; color: var(--text-tertiary); }
.detail-item b {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-primary);
  word-break: break-all;
}
.detail-block {
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
}
.detail-block > span { font-size: 11px; color: var(--text-tertiary); }
.detail-block p {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.65;
  color: var(--text-primary);
  word-break: break-all;
  white-space: pre-wrap;
}
.detail-block .detail-pre {
  max-height: 220px;
  overflow-y: auto;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
  color: var(--text-secondary);
}
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
.txt-ok { color: #16a34a !important; }
.txt-fail { color: #dc2626 !important; }

@media (max-width: 900px) {
  .audit-hero { flex-direction: column; align-items: flex-start; }
  .hero-side { width: 100%; justify-content: flex-start; }
}
@media (max-width: 640px) {
  .audit-filters { padding: 8px; }
  .filter-search { max-width: none; }
  .detail-grid { grid-template-columns: minmax(0, 1fr); }
}
</style>
