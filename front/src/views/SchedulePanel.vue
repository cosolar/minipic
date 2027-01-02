<template>
  <div class="schedule-panel">
    <!-- ===== 概览统计 ===== -->
    <div class="ss-stats">
      <div class="ss-stat" :class="'tone-' + s.theme" v-for="s in statCards" :key="s.key">
        <span class="ss-stat-icon" :class="{ 'ss-stat-realtime': s.key === 'running' && stats.running > 0 }">
          <el-icon><component :is="s.icon" /></el-icon>
        </span>
        <div class="ss-stat-body">
          <div class="ss-stat-top">
            <span class="ss-stat-num">{{ s.value }}</span>
            <span class="ss-stat-label">{{ s.label }}</span>
          </div>
          <div class="ss-stat-desc">{{ s.desc }}</div>
        </div>
      </div>
    </div>

    <!-- ===== 任务表格 ===== -->
    <div class="task-section ss-card">
      <div class="ss-toolbar task-bar">
        <div class="ss-toolbar-left">
          <span class="ss-toolbar-icon"><el-icon><Timer /></el-icon></span>
          <span class="ss-toolbar-title">定时同步任务</span>
          <span class="ss-count-pill">{{ taskTotal }} 个</span>
        </div>
        <div class="ss-toolbar-right">
          <el-input
            v-model="keyword"
            placeholder="搜索任务名"
            size="small"
            clearable
            class="task-search"
            @keyup.enter="onSearch"
            @clear="onSearch"
          >
            <template #prefix><el-icon><Search /></el-icon></template>
          </el-input>
          <el-select v-model="enabledFilter" size="small" class="task-filter" @change="onFilterChange">
            <el-option label="全部状态" value="" />
            <el-option label="已启用" value="true" />
            <el-option label="已停用" value="false" />
          </el-select>
          <button class="ss-btn ss-btn-icon" :disabled="listLoading" title="刷新" @click="fetchAll">
            <el-icon v-if="listLoading" class="ss-spin"><Loading /></el-icon>
            <el-icon v-else><Refresh /></el-icon>
          </button>
          <button class="ss-btn ss-btn-primary" @click="openCreate">
            <el-icon><Plus /></el-icon><span>新建任务</span>
          </button>
        </div>
      </div>

      <div class="task-table-box ss-table">
        <el-table
          :data="tasks"
          v-loading="listLoading"
          class="task-table"
          empty-text="还没有定时任务，点击右上角「新建任务」开始"
          size="default"
          height="100%"
        >
          <el-table-column label="任务" min-width="150">
            <template #default="{ row }">
              <div class="cell-task">
                <span class="t-name" :title="row.name">{{ row.name }}</span>
                <span class="ss-tag is-plain" :class="row.force ? 'is-warning' : 'is-info'">{{ row.force ? '全量' : '增量' }}</span>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="桶 / 前缀" min-width="140">
            <template #default="{ row }">
              <span class="t-bucket" :title="row.bucket">{{ row.bucket }}</span>
              <span v-if="row.prefix" class="t-prefix" :title="row.prefix">{{ row.prefix }}</span>
            </template>
          </el-table-column>

          <el-table-column label="执行周期" min-width="140">
            <template #default="{ row }">
              <div class="cell-cron">
                <span class="t-cron-desc" :title="row.cron_desc || row.cron_expr">{{ row.cron_desc || row.cron_expr }}</span>
                <code class="t-cron">{{ row.cron_expr }}</code>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="下次执行" min-width="140">
            <template #default="{ row }">
              <div class="cell-next">
                <span v-if="!row.enabled" class="t-dash">已停用</span>
                <span v-else-if="row.running" class="t-running">
                  <el-icon class="ss-spin"><Loading /></el-icon>执行中
                </span>
                <template v-else>
                  <span class="t-time" :class="{ 'is-overdue': isOverdue(row.next_run_at) }">{{ fromNow(row.next_run_at) }}</span>
                  <el-tooltip v-if="isOverdue(row.next_run_at)" content="按当前时间重算下次执行" placement="top">
                    <button class="op-btn op-reschedule" @click="reschedule(row)"><el-icon><Clock /></el-icon></button>
                  </el-tooltip>
                </template>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="上次执行" min-width="155">
            <template #default="{ row }">
              <template v-if="row.last_run_at">
                <div class="cell-last">
                  <span class="ss-tag" :class="row.last_status === 'success' ? 'is-success' : 'is-danger'">
                    {{ row.last_status === 'success' ? '成功' : '失败' }}
                  </span>
                  <span class="t-time">{{ formatDate(row.last_run_at) }}</span>
                </div>
                <el-tooltip v-if="row.last_message" :content="row.last_message" placement="top" :show-after="200">
                  <div class="t-msg">{{ truncate(row.last_message, 26) }}</div>
                </el-tooltip>
              </template>
              <span v-else class="t-dash">尚未执行</span>
            </template>
          </el-table-column>

          <el-table-column label="执行 / 失败" width="96" align="center">
            <template #default="{ row }">
              <span class="t-count">{{ row.run_count }}</span>
              <span class="t-count-sep">/</span>
              <span :class="row.fail_count > 0 ? 't-fail' : 't-count'">{{ row.fail_count }}</span>
            </template>
          </el-table-column>

          <el-table-column label="启用" width="68" align="center">
            <template #default="{ row }">
              <div
                class="mini-switch"
                :class="{ active: row.enabled, disabled: row.running }"
                :title="row.running ? '任务正在执行，暂不可切换' : (row.enabled ? '点击停用' : '点击启用')"
                @click="toggleEnabled(row)"
              >
                <span class="mini-knob"></span>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="操作" width="136" align="center">
            <template #default="{ row }">
              <div class="row-ops">
                <el-tooltip content="立即执行一次（含已停用任务）" placement="top" :show-after="300">
                  <button class="op-btn" :disabled="row.running" @click="runTask(row)">
                    <el-icon><VideoPlay /></el-icon>
                  </button>
                </el-tooltip>
                <el-tooltip content="编辑" placement="top" :show-after="300">
                  <button class="op-btn" @click="openEdit(row)">
                    <el-icon><EditPen /></el-icon>
                  </button>
                </el-tooltip>
                <el-tooltip content="删除" placement="top" :show-after="300">
                  <button class="op-btn op-danger" :disabled="row.running" @click="removeTask(row)">
                    <el-icon><Delete /></el-icon>
                  </button>
                </el-tooltip>
              </div>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <div class="task-pager">
        <el-pagination
          layout="prev, pager, next"
          :total="taskTotal"
          :page-size="taskPageSize"
          :current-page="taskPage"
          size="small"
          background
          @current-change="onPageChange"
        />
      </div>
    </div>

    <!-- ===== 新建 / 编辑弹窗 ===== -->
    <el-dialog
      v-model="formVisible"
      :title="editing ? '编辑定时任务' : '新建定时任务'"
      width="520px"
      :close-on-click-modal="false"
      class="task-dialog"
    >
      <el-form :model="form" label-width="88px" @submit.prevent>
        <el-form-item label="任务名称" required>
          <el-input v-model="form.name" placeholder="如：halo 桶每日增量" maxlength="64" />
        </el-form-item>

        <el-form-item label="存储桶" required>
          <el-select
            v-model="form.bucket"
            placeholder="选择存储桶"
            :loading="bucketLoading"
            class="form-select"
            @focus="ensureBuckets"
          >
            <el-option v-for="b in bucketOptions" :key="b.name" :label="b.name" :value="b.name">
              <div class="bucket-option">
                <span class="bucket-option-name">{{ b.name }}</span>
                <span v-if="b.count != null" class="bucket-option-count">{{ b.count }}</span>
              </div>
            </el-option>
          </el-select>
        </el-form-item>

        <el-form-item label="前缀过滤">
          <el-input v-model="form.prefix" placeholder="如 2026/ 仅同步该前缀，留空同步整桶" clearable />
        </el-form-item>

        <el-form-item label="同步模式">
          <div class="switch-pill" :class="{ active: form.force }" @click="form.force = !form.force">
            <span class="switch-text">{{ form.force ? '全量覆盖' : '增量同步' }}</span>
            <span class="switch-knob"></span>
          </div>
        </el-form-item>

        <el-form-item label="执行周期" required>
          <el-select v-model="preset" size="default" class="form-select" @change="onPresetChange">
            <el-option v-for="p in cronPresets" :key="p.expr" :label="p.label" :value="p.expr" />
            <el-option label="自定义" value="__custom__" />
          </el-select>
        </el-form-item>

        <el-form-item v-if="preset === '__custom__'" label="cron 表达式">
          <el-input v-model="form.cron_expr" placeholder="分 时 日 月 周，如 0 3 * * *" />
        </el-form-item>
        <el-form-item label=" ">
          <div class="cron-preview">
            <code>{{ form.cron_expr || '—' }}</code>
            <span class="form-hint-inline">
              5 段：分 时 日 月 周，支持 *、*/n、a-b、a,b
            </span>
          </div>
        </el-form-item>

        <el-form-item label="启用状态">
          <div class="switch-pill" :class="{ active: form.enabled }" @click="form.enabled = !form.enabled">
            <span class="switch-text">{{ form.enabled ? '启用' : '停用' }}</span>
            <span class="switch-knob"></span>
          </div>
        </el-form-item>
      </el-form>

      <template #footer>
        <button class="ss-btn" @click="formVisible = false">取消</button>
        <button class="ss-btn ss-btn-primary" :disabled="submitting" @click="submitForm">
          <el-icon v-if="submitting" class="ss-spin"><Loading /></el-icon>
          <span>{{ editing ? '保存修改' : '创建任务' }}</span>
        </button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, onActivated, onDeactivated } from 'vue'
import { message } from '../utils/message'
import {
  Timer, Refresh, Plus, VideoPlay, EditPen, Delete, Loading, Search,
  CircleCheckFilled, CircleCloseFilled, Clock, Calendar, FolderOpened
} from '@element-plus/icons-vue'
import { apiFetch } from '../utils/api'
import { formatDate } from '../utils/file'

const stats = ref({ total: 0, enabled: 0, running: 0, failed_tasks: 0, runs_today: 0, last_run_at: null })

const tasks = ref([])
const taskTotal = ref(0)
const taskPage = ref(1)
const taskPageSize = 15
const listLoading = ref(false)
const enabledFilter = ref('')
const keyword = ref('')

const bucketOptions = ref([])
const bucketLoading = ref(false)

const formVisible = ref(false)
const submitting = ref(false)
const editing = ref(null)
const preset = ref('0 3 * * *')
const form = ref(blankForm())

let pollTimer = null

// 常用周期预设：覆盖绝大多数图库同步场景，避免用户手写 cron
const cronPresets = [
  { label: '每 5 分钟', expr: '*/5 * * * *' },
  { label: '每 30 分钟', expr: '*/30 * * * *' },
  { label: '每小时整点', expr: '0 * * * *' },
  { label: '每天 03:00', expr: '0 3 * * *' },
  { label: '每天 12:00', expr: '0 12 * * *' },
  { label: '每周一 03:00', expr: '0 3 * * 1' },
  { label: '每月 1 日 03:00', expr: '0 3 1 * *' }
]

const statCards = computed(() => [
  { key: 'total', theme: 'blue', icon: FolderOpened, label: '任务总数', value: stats.value.total, desc: '已创建的定时任务' },
  { key: 'enabled', theme: 'green', icon: CircleCheckFilled, label: '启用中', value: stats.value.enabled, desc: '按周期自动执行' },
  { key: 'running', theme: 'amber', icon: Clock, label: '执行中', value: stats.value.running, desc: '正在同步的任务' },
  { key: 'today', theme: 'slate', icon: Calendar, label: '今日执行', value: stats.value.runs_today, desc: '今日已触发次数' },
  { key: 'failed', theme: 'red', icon: CircleCloseFilled, label: '失败任务', value: stats.value.failed_tasks, desc: '最近一次执行失败' }
])

function blankForm() {
  return { name: '', bucket: '', prefix: '', force: false, cron_expr: '0 3 * * *', enabled: true }
}

onMounted(() => { fetchAll(); fetchBuckets(); startPolling() })
onUnmounted(() => { stopPolling() })
// keep-alive 缓存下切走不会触发 onUnmounted，必须在这里停表，避免定时器泄漏
onActivated(() => { startPolling() })
onDeactivated(() => { stopPolling() })

function startPolling() {
  stopPolling()
  pollTimer = setInterval(() => { fetchTasks(); fetchStats() }, 15000)
}
function stopPolling() { if (pollTimer) { clearInterval(pollTimer); pollTimer = null } }

function truncate(text, n) {
  if (!text) return ''
  return text.length > n ? text.slice(0, n) + '…' : text
}

/** 把时间渲染成「多久之后/之前」，比绝对时间更直观地反映排程状态 */
function fromNow(value) {
  const target = new Date(value).getTime()
  if (Number.isNaN(target)) return '—'
  const diff = target - Date.now()
  const abs = Math.abs(diff)
  const suffix = diff >= 0 ? '后' : '前'
  const minute = 60000
  const hour = 60 * minute
  const day = 24 * hour
  let text
  if (abs < minute) text = '不到 1 分钟'
  else if (abs < hour) text = `${Math.round(abs / minute)} 分钟`
  else if (abs < day) text = `${Math.round(abs / hour)} 小时`
  else text = `${Math.round(abs / day)} 天`
  return `${text}${suffix}`
}

function isOverdue(value) {
  if (!value) return false
  const t = new Date(value).getTime()
  return !Number.isNaN(t) && t < Date.now() - 60000
}

async function reschedule(row) {
  try {
    const data = await apiFetch(`/api/sync/tasks/${row.id}/reschedule`, { method: 'post' })
    Object.assign(row, data)
    message.success(`已重排「${row.name}」：${data.cron_desc || data.cron_expr}`)
    fetchStats()
  } catch (e) {
    message.error('重排失败: ' + (e.message || e))
  }
}

async function fetchStats() {
  try {
    const data = await apiFetch('/api/sync/tasks/stats')
    stats.value = {
      total: data.total || 0,
      enabled: data.enabled || 0,
      running: data.running || 0,
      failed_tasks: data.failed_tasks || 0,
      runs_today: data.runs_today || 0,
      last_run_at: data.last_run_at || null
    }
  } catch (e) { /* 静默 */ }
}

async function fetchTasks() {
  listLoading.value = true
  try {
    const params = new URLSearchParams({ page: String(taskPage.value), page_size: String(taskPageSize) })
    if (enabledFilter.value) params.set('enabled', enabledFilter.value)
    if (keyword.value.trim()) params.set('keyword', keyword.value.trim())
    const data = await apiFetch('/api/sync/tasks?' + params.toString())
    tasks.value = data.items || []
    taskTotal.value = data.total || 0
  } catch (e) {
    message.error('加载任务失败: ' + (e.message || e))
  } finally {
    listLoading.value = false
  }
}

async function fetchBuckets() {
  bucketLoading.value = true
  try {
    const data = await apiFetch('/api/files/buckets')
    bucketOptions.value = (data.buckets || []).map(r => ({ name: r.bucket, count: r.count }))
    if (!form.value.bucket && bucketOptions.value.length > 0) {
      form.value.bucket = bucketOptions.value[0].name
    }
  } catch (e) { /* 静默 */ } finally { bucketLoading.value = false }
}

function ensureBuckets() { if (bucketOptions.value.length === 0) fetchBuckets() }

async function fetchAll() { await Promise.all([fetchStats(), fetchTasks()]) }

function onSearch() { taskPage.value = 1; fetchTasks() }
function onFilterChange() { taskPage.value = 1; fetchTasks() }
function onPageChange(page) { taskPage.value = page; fetchTasks() }

function openCreate() {
  editing.value = null
  form.value = blankForm()
  preset.value = '0 3 * * *'
  ensureBuckets()
  if (!form.value.bucket && bucketOptions.value.length > 0) {
    form.value.bucket = bucketOptions.value[0].name
  }
  formVisible.value = true
}

function openEdit(row) {
  editing.value = row
  form.value = {
    name: row.name,
    bucket: row.bucket,
    prefix: row.prefix || '',
    force: !!row.force,
    cron_expr: row.cron_expr,
    enabled: !!row.enabled
  }
  // 命中预设就选中预设项，否则落到「自定义」
  preset.value = cronPresets.some(p => p.expr === row.cron_expr) ? row.cron_expr : '__custom__'
  ensureBuckets()
  formVisible.value = true
}

function onPresetChange(value) {
  if (value !== '__custom__') form.value.cron_expr = value
}

async function submitForm() {
  if (!form.value.name.trim()) { message.warning('请填写任务名称'); return }
  if (!form.value.bucket) { message.warning('请选择存储桶'); return }
  const expr = (form.value.cron_expr || '').trim()
  if (expr.split(/\s+/).length !== 5) { message.warning('cron 表达式需为 5 段：分 时 日 月 周'); return }

  submitting.value = true
  try {
    const payload = {
      name: form.value.name.trim(),
      bucket: form.value.bucket,
      prefix: form.value.prefix || '',
      force: form.value.force,
      cron_expr: expr,
      enabled: form.value.enabled
    }
    if (editing.value) {
      const data = await apiFetch('/api/sync/tasks/' + editing.value.id, {
        method: 'put',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(payload)
      })
      message.success('任务已更新：' + (data.cron_desc || data.cron_expr))
    } else {
      await apiFetch('/api/sync/tasks', {
        method: 'post',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(payload)
      })
      message.success('任务创建成功')
    }
    formVisible.value = false
    await fetchAll()
  } catch (e) {
    message.error((editing.value ? '保存失败: ' : '创建失败: ') + (e.message || e))
  } finally {
    submitting.value = false
  }
}

async function toggleEnabled(row) {
  if (row.running) { message.warning('任务正在执行中，无法切换'); return }
  const next = !row.enabled
  try {
    const data = await apiFetch('/api/sync/tasks/' + row.id, {
      method: 'put',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ enabled: next })
    })
    Object.assign(row, data)
    message.success(`已${next ? '启用' : '停用'}任务「${row.name}」`)
    fetchStats()
  } catch (e) {
    message.error('操作失败: ' + (e.message || e))
  }
}

async function runTask(row) {
  try {
    await apiFetch('/api/sync/tasks/' + row.id + '/run', { method: 'post' })
    message.success('已触发任务「' + row.name + '」，执行中')
    row.running = true
    setTimeout(() => { fetchTasks(); fetchStats() }, 1500)
  } catch (e) {
    message.error('触发失败: ' + (e.message || e))
  }
}

async function removeTask(row) {
  try {
    await ElMessageBox.confirm(`确定删除定时任务「${row.name}」吗？删除后不再自动同步。`, '删除确认', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning'
    })
  } catch { return }

  try {
    await apiFetch('/api/sync/tasks/' + row.id, { method: 'delete' })
    message.success('任务已删除')
    await fetchAll()
  } catch (e) {
    message.error('删除失败: ' + (e.message || e))
  }
}
</script>

<style scoped>
.schedule-panel {
  height: 100%;
  display: flex;
  flex-direction: column;
  gap: 12px;
  overflow: hidden;
  padding: 0;
}

/* ===== 任务区 ===== */
.task-section {
  flex: 1; display: flex; flex-direction: column; min-height: 0;
  padding: 14px 18px; overflow: hidden;
}
.task-bar { margin-bottom: 12px; }
.task-search { width: 160px; }
.task-filter { width: 110px; }

.task-table-box { flex: 1; min-height: 0; overflow: hidden; display: flex; flex-direction: column; }
.task-table { width: 100%; flex: 1; }

/* 单元格内容 */
.cell-task { display: flex; align-items: center; gap: 6px; min-width: 0; }
.t-name { font-size: 13px; font-weight: 600; color: var(--text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.t-bucket { color: var(--text-primary); font-size: 12px; font-weight: 600; }
.t-prefix { color: var(--text-tertiary); font-size: 11px; margin-left: 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.cell-cron { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.t-cron-desc { font-size: 12px; color: var(--text-primary); font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.t-cron {
  font-size: 10px; font-family: var(--font-mono);
  color: var(--text-tertiary); background: var(--bg-input);
  border: 1px solid var(--border-subtle); border-radius: 4px;
  padding: 1px 5px; align-self: flex-start;
}
.cell-next { display: inline-flex; align-items: center; gap: 6px; }
.cell-last { display: flex; align-items: center; gap: 6px; }
.t-msg {
  font-size: 11px; color: var(--text-tertiary); margin-top: 2px;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; cursor: help;
}

.t-count { color: var(--text-secondary); font-weight: 700; font-variant-numeric: tabular-nums; }
.t-count-sep { color: var(--text-tertiary); margin: 0 3px; }
.t-fail { color: var(--error); font-weight: 700; font-variant-numeric: tabular-nums; }

.t-time { color: var(--text-tertiary); font-size: 12px; font-variant-numeric: tabular-nums; white-space: nowrap; }
.t-time.is-overdue { color: var(--warning); font-weight: 600; }
.t-dash { color: var(--text-tertiary); font-size: 12px; }
.t-running { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; color: var(--warning); font-weight: 600; }

/* 迷你开关 */
.mini-switch {
  position: relative; width: 34px; height: 18px; border-radius: 9px;
  background: var(--bg-elevated); border: 1px solid var(--border-default);
  cursor: pointer; transition: all var(--transition); display: inline-block;
}
.mini-switch.active { background: var(--success-bg); border-color: color-mix(in srgb, var(--success) 45%, transparent); }
.mini-switch.disabled { opacity: 0.45; cursor: not-allowed; }
.mini-knob {
  position: absolute; top: 2px; left: 2px; width: 12px; height: 12px; border-radius: 50%;
  background: var(--text-tertiary); transition: all var(--transition);
}
.mini-switch.active .mini-knob { left: 18px; background: var(--success); }

.row-ops { display: flex; align-items: center; justify-content: center; gap: 4px; }
.op-btn {
  width: 26px; height: 26px; border: 1px solid var(--border-default); border-radius: 7px;
  background: var(--bg-elevated); color: var(--text-secondary); cursor: pointer;
  display: flex; align-items: center; justify-content: center; font-size: 13px;
  transition: all 0.18s ease;
}
.op-btn:hover:not(:disabled) { border-color: var(--border-accent); color: var(--accent); background: var(--accent-bg); }
.op-danger:hover:not(:disabled) { border-color: color-mix(in srgb, var(--error) 45%, transparent); color: var(--error); background: var(--error-bg); }
.op-reschedule { width: 22px; height: 22px; font-size: 11px; border-radius: 6px; }
.op-btn:disabled { opacity: 0.4; cursor: not-allowed; }

.task-pager { display: flex; justify-content: center; margin-top: 10px; flex-shrink: 0; }

/* ===== 表单 ===== */
.form-select { width: 100%; }
.form-hint { font-size: 11px; color: var(--text-tertiary); line-height: 1.5; margin-top: 6px; }

.switch-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 32px;
  padding: 0 6px 0 14px;
  border-radius: 16px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-default);
  cursor: pointer;
  transition: all 0.2s ease;
  user-select: none;
}
.switch-pill.active { background: var(--warning-bg); border-color: color-mix(in srgb, var(--warning) 40%, transparent); }
.switch-text { font-size: 12px; font-weight: 600; color: var(--text-secondary); transition: color 0.2s; }
.switch-pill.active .switch-text { color: var(--warning); }
.switch-knob {
  width: 24px; height: 24px; border-radius: 50%;
  background: var(--bg-card); border: 1px solid var(--border-default);
  box-shadow: var(--shadow-sm); transition: all var(--transition);
}
.switch-pill.active .switch-knob { background: var(--warning); border-color: transparent; }

.cron-preview { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.cron-preview code {
  font-size: 11px; font-family: var(--font-mono);
  background: var(--bg-input); border: 1px solid var(--border-subtle);
  border-radius: 5px; padding: 3px 8px; color: var(--text-secondary);
}
.form-hint-inline { font-size: 11px; color: var(--text-tertiary); }
.schedule-panel :deep(.el-input__wrapper),
.schedule-panel :deep(.el-select__wrapper) {
  border-radius: 10px;
  box-shadow: 0 0 0 1px var(--border-default) inset;
}
.schedule-panel :deep(.el-input__wrapper.is-focus),
.schedule-panel :deep(.el-select__wrapper.is-focused) {
  box-shadow: 0 0 0 1px var(--accent) inset;
}

.bucket-option { display: flex; align-items: center; justify-content: space-between; width: 100%; padding: 2px 0; }
.bucket-option-name { font-size: 13px; font-weight: 500; color: var(--text-primary); }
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
  background: var(--bg-elevated);
  color: var(--text-tertiary);
  border: 1px solid var(--border-subtle);
}

@media (max-width: 1024px) {
  .task-bar { flex-wrap: wrap; }
}
@media (max-width: 640px) {
  .task-bar-right { flex-wrap: wrap; }
  .task-search { width: 120px; }
}
</style>
