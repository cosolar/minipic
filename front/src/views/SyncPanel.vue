<template>
  <div class="sync-panel">
    <!-- ===== 概览统计 ===== -->
    <div class="ss-stats">
      <div class="ss-stat" :class="'tone-' + s.theme" v-for="s in statCards" :key="s.key">
        <span class="ss-stat-icon" :class="{ 'ss-stat-realtime': s.key === 'running' && stats.running > 0 }">
          <el-icon><component :is="s.icon" /></el-icon>
        </span>
        <div class="ss-stat-body">
          <div class="ss-stat-top">
            <span class="ss-stat-num" :class="{ 'is-text': s.isText }">{{ s.value }}</span>
            <span class="ss-stat-label">{{ s.label }}</span>
          </div>
          <div class="ss-stat-desc">{{ s.desc }}</div>
        </div>
      </div>
    </div>

    <!-- ===== 操作区 ===== -->
    <div class="sync-op-grid">
      <section class="sync-op-card ss-card">
        <div class="ss-card-head">
          <span class="ss-card-icon"><el-icon><Setting /></el-icon></span>
          <div class="ss-card-titles">
            <h3 class="ss-card-title">同步范围与模式</h3>
            <p class="ss-card-desc">选择要扫描的存储桶与前缀，留空前缀则扫描整桶；增量仅处理变化对象，全量会无条件重写元数据</p>
          </div>
        </div>
        <div class="config-fields">
          <div class="field">
            <span class="ss-field-label">存储桶</span>
            <el-select v-model="bucket" placeholder="选择存储桶" size="default" :loading="bucketLoading" class="bucket-select" @focus="ensureBuckets">
              <el-option v-for="b in bucketOptions" :key="b.name" :label="b.name" :value="b.name">
                <div class="bucket-option">
                  <span class="bucket-option-name">{{ b.name }}</span>
                  <span v-if="b.count != null" class="bucket-option-count">{{ b.count }}</span>
                </div>
              </el-option>
            </el-select>
          </div>
          <div class="field field-grow">
            <span class="ss-field-label">前缀过滤（选填）</span>
            <el-input v-model="prefix" placeholder="如 2026/，留空同步整桶" clearable size="default" />
          </div>
          <div class="field field-switch">
            <span class="ss-field-label">同步模式</span>
            <div class="switch-pill" :class="{ active: force }" @click="force = !force">
              <span class="switch-text">{{ force ? '全量覆盖' : '增量同步' }}</span>
              <span class="switch-knob"></span>
            </div>
          </div>
          <div class="field field-switch">
            <span class="ss-field-label">
              补全分辨率
              <el-tooltip content="读取图片头部提取宽高写入数据库（仅范围请求前 64KB，不整张下载）" placement="top">
                <el-icon class="field-tip"><InfoFilled /></el-icon>
              </el-tooltip>
            </span>
            <div class="switch-pill is-blue" :class="{ active: fillImageSize }" @click="fillImageSize = !fillImageSize">
              <span class="switch-text">{{ fillImageSize ? '自动补全' : '不补全' }}</span>
              <span class="switch-knob"></span>
            </div>
          </div>
        </div>
      </section>

      <section class="sync-op-card is-action ss-card">
        <div class="ss-card-head">
          <span class="ss-card-icon"><el-icon><Operation /></el-icon></span>
          <div class="ss-card-titles">
            <h3 class="ss-card-title">执行操作</h3>
            <p class="ss-card-desc">同步写入元数据并生成日志；差异分析只比对不改动数据</p>
          </div>
        </div>
        <div class="action-buttons">
          <button class="ss-btn ss-btn-primary" :disabled="syncing || repairing" @click="runSync">
            <el-icon v-if="syncing" class="ss-spin"><Loading /></el-icon>
            <el-icon v-else><VideoPlay /></el-icon>
            <span>{{ syncing ? '同步中...' : '开始同步' }}</span>
          </button>
          <button class="ss-btn ss-btn-soft" :disabled="diffing || syncing || repairing" @click="runDiff">
            <el-icon v-if="diffing" class="ss-spin"><Loading /></el-icon>
            <el-icon v-else><DataLine /></el-icon>
            <span>{{ diffing ? '分析中' : '差异分析' }}</span>
          </button>
        </div>
      </section>
    </div>

    <!-- ===== 同步结果 ===== -->
    <transition name="slide-fade">
      <div v-if="syncResult" class="result-box ss-card" :class="syncResult.status === 'failed' ? 'rb-fail' : 'rb-ok'">
        <div class="rb-header">
          <span class="rb-icon" :class="syncResult.status === 'failed' ? 'is-fail' : 'is-ok'">
            <el-icon v-if="syncResult.status === 'success'"><CircleCheckFilled /></el-icon>
            <el-icon v-else><CircleCloseFilled /></el-icon>
          </span>
          <span class="rb-title">本次同步结果</span>
          <span class="ss-tag is-plain" v-if="syncResult.bucket">{{ syncResult.bucket }}<template v-if="syncResult.prefix"> / {{ syncResult.prefix }}</template></span>
          <span class="ss-tag" :class="syncResult.status === 'failed' ? 'is-danger' : 'is-success'">{{ syncResult.status === 'failed' ? '失败' : (syncResult.force ? '全量' : '增量') }}</span>
        </div>
        <div class="rb-metrics">
          <div class="metric"><span class="m-label">扫描对象</span><b class="m-val">{{ syncResult.total }}</b></div>
          <div class="metric m-green"><span class="m-label">新增</span><b class="m-val">{{ syncResult.created }}</b></div>
          <div class="metric m-amber"><span class="m-label">更新</span><b class="m-val">{{ syncResult.updated }}</b></div>
          <div class="metric m-gray"><span class="m-label">跳过</span><b class="m-val">{{ syncResult.skipped }}</b></div>
          <div v-if="syncResult.dimensions" class="metric m-blue"><span class="m-label">填充分辨率</span><b class="m-val">{{ syncResult.dimensions }}</b></div>
          <div v-if="syncResult.missing" class="metric m-red"><span class="m-label">存储端缺失</span><b class="m-val">{{ syncResult.missing }}</b></div>
          <div class="metric"><span class="m-label">耗时</span><b class="m-val">{{ formatDuration(syncResult.duration_ms) }}</b></div>
        </div>
        <div v-if="syncResult.error" class="rb-error">
          <el-icon><WarningFilled /></el-icon><span>{{ syncResult.error }}</span>
        </div>
      </div>
    </transition>

    <!-- ===== 差异分析 ===== -->
    <transition name="slide-fade">
      <div v-if="diffResult" class="result-box ss-card rb-info">
        <div class="rb-header">
          <span class="rb-icon is-info"><el-icon><DataLine /></el-icon></span>
          <span class="rb-title">差异分析</span>
          <span class="ss-tag is-plain">{{ diffResult.bucket || '未指定' }}<template v-if="diffResult.prefix"> / {{ diffResult.prefix }}</template></span>
          <button class="ss-btn ss-btn-soft btn-repair" :disabled="repairing || !hasRepairWork || syncing || diffing" @click="runRepair">
            <el-icon v-if="repairing" class="ss-spin"><Loading /></el-icon>
            <el-icon v-else><MagicStick /></el-icon>
            <span>{{ repairing ? '修复中' : '一键修复' }}</span>
          </button>
        </div>
        <div class="rb-metrics">
          <div class="metric"><span class="m-label">存储端对象</span><b class="m-val">{{ diffResult.rustfs_count }}</b></div>
          <div class="metric"><span class="m-label">数据库记录</span><b class="m-val">{{ diffResult.mysql_count }}</b></div>
          <div class="metric m-green"><span class="m-label">仅存储端</span><b class="m-val">{{ diffResult.counts.only_in_rustfs }}</b></div>
          <div class="metric m-gray"><span class="m-label">仅数据库</span><b class="m-val">{{ diffResult.counts.only_in_mysql }}</b></div>
          <div class="metric m-amber"><span class="m-label">字段不一致</span><b class="m-val">{{ diffResult.counts.mismatch }}</b></div>
          <div v-if="diffResult.counts.missing_dimensions" class="metric m-blue"><span class="m-label">缺分辨率</span><b class="m-val">{{ diffResult.counts.missing_dimensions }}</b></div>
          <div v-if="diffResult.counts.derived_metadata" class="metric m-red"><span class="m-label">派生误入库</span><b class="m-val">{{ diffResult.counts.derived_metadata }}</b></div>
        </div>
        <div v-if="repairResult" class="repair-result">
          <el-icon><CircleCheckFilled /></el-icon>
          <span>修复完成：导入 {{ repairResult.imported }} · 更新 {{ repairResult.updated }} · 标记缺失 {{ repairResult.missing }} · 复活 {{ repairResult.revived }} · 补全分辨率 {{ repairResult.dimensions }} · 清理派生误入库 {{ repairResult.cleaned_derived }}</span>
        </div>
        <div v-else class="repair-hint">
          「一键修复」会导入存储端新增对象、同步不一致字段、补全图片分辨率、把存储端已消失的记录标记为缺失、清理被误当作用户图片的 derived/ 记录（不删除存储端对象）
        </div>
        <el-collapse v-if="hasDiffDetails" class="diff-fold">
          <el-collapse-item v-if="diffResult.only_in_rustfs.length" :title="`仅存储端存在 · ${diffResult.only_in_rustfs.length} 条`">
            <div class="diff-tags">
              <code v-for="k in diffResult.only_in_rustfs.slice(0, 200)" :key="'r'+k">{{ k }}</code>
              <span v-if="diffResult.only_in_rustfs.length > 200" class="diff-overflow">+{{ diffResult.only_in_rustfs.length - 200 }}</span>
            </div>
          </el-collapse-item>
          <el-collapse-item v-if="diffResult.only_in_mysql.length" :title="`仅数据库存在 · ${diffResult.only_in_mysql.length} 条`">
            <div class="diff-tags">
              <code v-for="k in diffResult.only_in_mysql.slice(0, 200)" :key="'m'+k">{{ k }}</code>
              <span v-if="diffResult.only_in_mysql.length > 200" class="diff-overflow">+{{ diffResult.only_in_mysql.length - 200 }}</span>
            </div>
          </el-collapse-item>
          <el-collapse-item v-if="diffResult.mismatch.length" :title="`字段不一致 · ${diffResult.mismatch.length} 条`">
            <div class="diff-tags">
              <code v-for="m in diffResult.mismatch.slice(0, 200)" :key="'x'+m.key">{{ m.key }} ({{ formatFileSize(m.mysql_size) }}→{{ formatFileSize(m.rustfs_size) }})</code>
              <span v-if="diffResult.mismatch.length > 200" class="diff-overflow">+{{ diffResult.mismatch.length - 200 }}</span>
            </div>
          </el-collapse-item>
        </el-collapse>
      </div>
    </transition>

    <!-- ===== 日志表格 ===== -->
    <div class="log-section ss-card">
      <div class="ss-toolbar log-bar">
        <div class="ss-toolbar-left">
          <span class="ss-toolbar-icon"><el-icon><Document /></el-icon></span>
          <span class="ss-toolbar-title">同步日志</span>
          <span class="ss-count-pill">{{ logTotal }} 条</span>
        </div>
        <div class="ss-toolbar-right">
          <el-select v-model="statusFilter" size="small" class="log-filter" @change="onFilterChange" placeholder="状态">
            <el-option label="全部状态" value="" />
            <el-option label="进行中" value="running" />
            <el-option label="成功" value="success" />
            <el-option label="失败" value="failed" />
          </el-select>
          <button class="ss-btn ss-btn-icon" :disabled="logLoading" title="刷新日志" @click="fetchLogs">
            <el-icon v-if="logLoading" class="ss-spin"><Loading /></el-icon>
            <el-icon v-else><Refresh /></el-icon>
          </button>
        </div>
      </div>

      <div class="log-table-box ss-table">
        <el-table :data="logs" v-loading="logLoading" class="log-table" empty-text="暂无同步记录" size="default" height="100%">
          <el-table-column label="开始时间" width="158">
            <template #default="{ row }"><span class="t-time">{{ formatDate(row.started_at) }}</span></template>
          </el-table-column>
          <el-table-column label="模式" width="74" align="center">
            <template #default="{ row }">
              <span class="ss-tag is-plain" :class="row.force ? 'is-warning' : 'is-info'">{{ row.force ? '全量' : '增量' }}</span>
            </template>
          </el-table-column>
          <el-table-column label="桶 / 前缀" min-width="140">
            <template #default="{ row }">
              <span class="t-bucket" :title="row.bucket || '未指定'">{{ row.bucket || '未指定' }}</span>
              <span v-if="row.prefix" class="t-prefix" :title="row.prefix">{{ row.prefix }}</span>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="88" align="center">
            <template #default="{ row }">
              <span class="ss-tag" :class="row.status === 'success' ? 'is-success' : row.status === 'failed' ? 'is-danger' : 'is-warning'">
                {{ statusTag(row.status).text }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="新增" width="62" align="right">
            <template #default="{ row }"><span :class="row.created > 0 ? 'n-green' : 'n-zero'">{{ row.created }}</span></template>
          </el-table-column>
          <el-table-column label="更新" width="62" align="right">
            <template #default="{ row }"><span :class="row.updated > 0 ? 'n-amber' : 'n-zero'">{{ row.updated }}</span></template>
          </el-table-column>
          <el-table-column label="跳过" width="62" align="right">
            <template #default="{ row }"><span :class="row.skipped > 0 ? 'n-gray' : 'n-zero'">{{ row.skipped }}</span></template>
          </el-table-column>
          <el-table-column label="耗时" width="78" align="right">
            <template #default="{ row }"><span class="t-time">{{ formatDuration(row.duration_ms) }}</span></template>
          </el-table-column>
          <el-table-column label="操作人" width="92">
            <template #default="{ row }"><span class="t-operator">{{ row.operator || '—' }}</span></template>
          </el-table-column>
          <el-table-column label="错误" min-width="120">
            <template #default="{ row }">
              <el-tooltip v-if="row.error" :content="row.error" placement="top" :show-after="200">
                <span class="t-error">{{ truncate(row.error, 20) }}</span>
              </el-tooltip>
              <span v-else class="t-dash">—</span>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <div class="log-pager">
        <el-pagination layout="prev, pager, next" :total="logTotal" :page-size="logPageSize" :current-page="logPage" size="small" background @current-change="onLogPageChange" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onUnmounted, onActivated, onDeactivated } from 'vue'
import { message } from '../utils/message'
import {
  Refresh, DataLine, WarningFilled, Document, InfoFilled,
  Cloudy, CircleCheckFilled, CircleCloseFilled, Clock, Calendar,
  VideoPlay, Loading, MagicStick, Setting, Operation
} from '@element-plus/icons-vue'
import { apiFetch } from '../utils/api'
import { formatDate, formatFileSize } from '../utils/file'
import { safeSetItem } from '../utils/storage'

const bucket = ref('')
const prefix = ref('')
const force = ref(false)
const fillImageSize = ref(localStorage.getItem('minipic_sync_fill_dims') !== '0')
const bucketOptions = ref([])
const bucketLoading = ref(false)

const syncing = ref(false)
const diffing = ref(false)
const repairing = ref(false)
const syncResult = ref(null)
const diffResult = ref(null)
const repairResult = ref(null)

const stats = ref({ total: 0, success: 0, failed: 0, running: 0, last_sync_at: null, last_status: null })

const logs = ref([])
const logTotal = ref(0)
const logPage = ref(1)
const logPageSize = 15
const logLoading = ref(false)
const statusFilter = ref('')

let pollTimer = null

const statCards = computed(() => [
  { key: 'total', theme: 'blue', icon: Cloudy, label: '累计同步', value: stats.value.total, desc: '历史总次数' },
  { key: 'success', theme: 'green', icon: CircleCheckFilled, label: '成功', value: stats.value.success, desc: '同步成功次数' },
  { key: 'failed', theme: 'red', icon: CircleCloseFilled, label: '失败', value: stats.value.failed, desc: '同步失败次数' },
  { key: 'running', theme: 'amber', icon: Clock, label: '运行中', value: stats.value.running, desc: '进行中任务' },
  {
    key: 'last', theme: 'slate', icon: Calendar, isText: true, label: '最后同步',
    value: stats.value.last_sync_at ? formatDate(stats.value.last_sync_at) : '—',
    desc: stats.value.last_status ? statusTag(stats.value.last_status).text : '暂无记录',
  },
])

const hasDiffDetails = computed(() => {
  if (!diffResult.value) return false
  const c = diffResult.value.counts || {}
  return (c.only_in_rustfs || 0) + (c.only_in_mysql || 0) + (c.mismatch || 0)
    + (c.missing_dimensions || 0) + (c.derived_metadata || 0) > 0
})
const hasRepairWork = computed(() => hasDiffDetails.value)

watch(fillImageSize, (v) => safeSetItem('minipic_sync_fill_dims', v ? '1' : '0'))

onMounted(() => { fetchStats(); fetchLogs(); fetchBuckets() })
onUnmounted(() => { stopPolling() })
// keep-alive 缓存下切走不会触发 onUnmounted，必须在这里停表，避免定时器泄漏
onActivated(() => { if (syncing.value) startPolling() })
onDeactivated(() => { stopPolling() })

function statusTag(status) {
  if (status === 'success') return { type: 'success', text: '成功' }
  if (status === 'failed') return { type: 'danger', text: '失败' }
  return { type: 'warning', text: '进行中' }
}

function formatDuration(ms) {
  if (ms == null) return '—'
  if (ms < 1000) return ms + 'ms'
  return (ms / 1000).toFixed(1) + 's'
}

function truncate(text, n) {
  if (!text) return ''
  return text.length > n ? text.slice(0, n) + '…' : text
}

async function fetchStats() {
  try {
    const data = await apiFetch('/api/sync/stats')
    stats.value = { total: data.total || 0, success: data.success || 0, failed: data.failed || 0, running: data.running || 0, last_sync_at: data.last_sync_at || null, last_status: data.last_status || null }
  } catch (e) { /* 静默 */ }
}

async function fetchBuckets() {
  bucketLoading.value = true
  try {
    const data = await apiFetch('/api/files/buckets')
    const rows = data.buckets || []
    bucketOptions.value = rows.map(r => ({ name: r.bucket, count: r.count }))
    // 默认选中第一个桶
    if (!bucket.value && bucketOptions.value.length > 0) {
      bucket.value = bucketOptions.value[0].name
    }
  } catch (e) {
    // 拉取失败时不阻塞主流程
  } finally {
    bucketLoading.value = false
  }
}

function ensureBuckets() {
  if (bucketOptions.value.length === 0) fetchBuckets()
}

async function fetchLogs() {
  logLoading.value = true
  try {
    const params = new URLSearchParams({ page: String(logPage.value), page_size: String(logPageSize) })
    if (statusFilter.value) params.set('status', statusFilter.value)
    const data = await apiFetch('/api/sync/logs?' + params.toString())
    logs.value = data.items || []
    logTotal.value = data.total || 0
  } catch (e) {
    message.error('加载日志失败: ' + (e.message || e))
  } finally {
    logLoading.value = false
  }
}

function onFilterChange() { logPage.value = 1; fetchLogs() }
function onLogPageChange(page) { logPage.value = page; fetchLogs() }

function startPolling() {
  stopPolling()
  pollTimer = setInterval(() => { fetchLogs(); fetchStats() }, 1500)
}
function stopPolling() { if (pollTimer) { clearInterval(pollTimer); pollTimer = null } }

async function runSync() {
  if (syncing.value) return
  if (!bucket.value) {
    message.warning('请先选择存储桶')
    return
  }
  syncing.value = true
  syncResult.value = null
  diffResult.value = null
  repairResult.value = null
  startPolling()
  try {
    const data = await apiFetch('/api/files/sync-from-rustfs', {
      method: 'post',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        bucket: bucket.value || null,
        prefix: prefix.value || '',
        force: force.value,
        fill_image_size: fillImageSize.value,
      }),
    })
    syncResult.value = {
      status: 'success', bucket: bucket.value, prefix: prefix.value || '', force: force.value,
      total: data.total || 0, created: data.created || 0, updated: data.updated || 0,
      skipped: data.skipped || 0, missing: data.missing || 0, dimensions: data.dimensions || 0,
      duration_ms: data.duration_ms ?? null, error: null,
    }
    const missText = data.missing ? `，标记缺失 ${data.missing}` : ''
    const dimText = data.dimensions ? `，填充分辨率 ${data.dimensions}` : ''
    message.success(`同步完成：新增 ${data.created}，更新 ${data.updated}，跳过 ${data.skipped}${dimText}${missText}`)
  } catch (e) {
    syncResult.value = { status: 'failed', total: 0, created: 0, updated: 0, skipped: 0, dimensions: 0, duration_ms: null, error: e.message || String(e) }
    message.error('同步失败: ' + (e.message || e))
  } finally {
    syncing.value = false
    stopPolling()
    await fetchStats()
    await fetchLogs()
  }
}

async function runDiff() {
  if (diffing.value) return
  if (!bucket.value) {
    message.warning('请先选择存储桶')
    return
  }
  diffing.value = true
  diffResult.value = null
  repairResult.value = null
  try {
    const params = new URLSearchParams()
    if (bucket.value) params.set('bucket', bucket.value)
    if (prefix.value) params.set('prefix', prefix.value)
    const data = await apiFetch('/api/files/diff?' + params.toString())
    diffResult.value = {
      bucket: data.bucket, prefix: data.prefix,
      rustfs_count: data.rustfs_count || 0, mysql_count: data.mysql_count || 0,
      only_in_rustfs: data.only_in_rustfs || [], only_in_mysql: data.only_in_mysql || [], mismatch: data.mismatch || [],
      counts: data.counts || { only_in_rustfs: 0, only_in_mysql: 0, mismatch: 0, missing_dimensions: 0, derived_metadata: 0 },
    }
    const c = diffResult.value.counts
    const dimText = c.missing_dimensions ? `，缺分辨率 ${c.missing_dimensions}` : ''
    message.success(`差异分析完成：缺失 ${c.only_in_rustfs}，孤儿 ${c.only_in_mysql}，不一致 ${c.mismatch}${dimText}`)
  } catch (e) {
    message.error('差异分析失败: ' + (e.message || e))
  } finally {
    diffing.value = false
  }
}

async function runRepair() {
  if (repairing.value || !bucket.value || !hasDiffDetails.value) return
  try {
    await ElMessageBox.confirm(
      `将按当前差异结果修复 <strong>${escapeHtml(bucket.value)}</strong>${prefix.value ? `（前缀 ${escapeHtml(prefix.value)}）` : ''} 的元数据：<br>导入新增对象、更新不一致字段、补全图片分辨率、标记存储端已缺失的记录并清理派生误入库记录。<br><strong>不会删除存储端对象</strong>，是否继续？`,
      '确认一键修复',
      { confirmButtonText: '开始修复', cancelButtonText: '取消', type: 'warning', dangerouslyUseHTMLString: true }
    )
  } catch { return }

  repairing.value = true
  repairResult.value = null
  try {
    const params = new URLSearchParams({ bucket: bucket.value })
    if (prefix.value) params.set('prefix', prefix.value)
    const data = await apiFetch('/api/files/diff/repair?' + params.toString(), { method: 'POST' })
    repairResult.value = {
      imported: data.imported || 0, updated: data.updated || 0,
      missing: data.missing || 0, revived: data.revived || 0,
      dimensions: data.dimensions || 0, cleaned_derived: data.cleaned_derived || 0,
    }
    message.success(`修复完成：导入 ${repairResult.value.imported}，补全分辨率 ${repairResult.value.dimensions}，标记缺失 ${repairResult.value.missing}，清理派生误入库 ${repairResult.value.cleaned_derived}`)
    await runDiff()
  } catch (e) {
    message.error('修复失败: ' + (e.message || e))
  } finally {
    repairing.value = false
  }
}

function escapeHtml(text) {
  return String(text || '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
}
</script>

<style scoped>
.sync-panel {
  height: 100%;
  display: flex;
  flex-direction: column;
  gap: 12px;
  overflow: hidden;
  padding: 0;
}

/* ===== 操作区 ===== */
.sync-op-grid {
  display: grid;
  grid-template-columns: minmax(0, 2.1fr) minmax(0, 1fr);
  gap: 12px;
  flex-shrink: 0;
}
.sync-op-card { padding: 0 0 16px; display: flex; flex-direction: column; gap: 4px; }
.sync-op-card.is-action { justify-content: space-between; }
.sync-op-card .ss-card-head { padding-bottom: 4px; }

.config-fields {
  display: flex;
  gap: 14px;
  align-items: flex-end;
  flex-wrap: wrap;
  padding: 12px 20px 0;
}
.field { display: flex; flex-direction: column; gap: 6px; width: 165px; }
.field-grow { flex: 1; min-width: 190px; }
.field-switch { width: auto; }
.field-tip { font-size: 13px; color: var(--text-tertiary); cursor: help; }
.bucket-select { width: 100%; }

.bucket-select :deep(.el-select__wrapper) {
  border-radius: 10px;
  box-shadow: 0 0 0 1px var(--border-default) inset;
  transition: box-shadow 0.2s ease;
  min-height: 36px;
}
.bucket-select :deep(.el-select__wrapper:hover) { box-shadow: 0 0 0 1px var(--border-accent) inset; }
.bucket-select :deep(.el-select__wrapper.is-focused) {
  box-shadow: 0 0 0 1px var(--accent) inset, 0 0 0 3px var(--accent-bg);
}
.sync-panel :deep(.el-input__wrapper) {
  border-radius: 10px;
  box-shadow: 0 0 0 1px var(--border-default) inset;
}
.sync-panel :deep(.el-input__wrapper.is-focus) { box-shadow: 0 0 0 1px var(--accent) inset; }
.sync-panel :deep(.el-select__selected-item) { font-weight: 600; font-size: 13px; }

.bucket-option { display: flex; align-items: center; justify-content: space-between; width: 100%; padding: 2px 0; }
.bucket-option-name { font-size: 13px; font-weight: 500; color: var(--text-primary); }
.bucket-option-count {
  display: inline-flex; align-items: center; justify-content: center;
  min-width: 28px; height: 20px; padding: 0 7px; border-radius: 10px;
  font-size: 11px; font-weight: 700; font-variant-numeric: tabular-nums;
  background: var(--bg-elevated); color: var(--text-tertiary); border: 1px solid var(--border-subtle);
}
:deep(.el-select-dropdown__item.is-selected) .bucket-option-name { color: var(--accent); font-weight: 700; }
:deep(.el-select-dropdown__item.hover) { background: var(--bg-hover); }

/* 模式切换胶囊 */
.switch-pill {
  display: inline-flex; align-items: center; gap: 8px; height: 36px;
  padding: 0 5px 0 14px; border-radius: 18px;
  background: var(--bg-elevated); border: 1px solid var(--border-default);
  cursor: pointer; transition: all var(--transition); user-select: none;
}
.switch-pill.active { background: var(--warning-bg); border-color: color-mix(in srgb, var(--warning) 40%, transparent); }
.switch-text { font-size: 12px; font-weight: 600; color: var(--text-secondary); }
.switch-pill.active .switch-text { color: var(--warning); }
.switch-knob {
  width: 24px; height: 24px; border-radius: 50%;
  background: var(--bg-card); border: 1px solid var(--border-default);
  box-shadow: var(--shadow-sm);
  transition: all var(--transition);
}
.switch-pill.active .switch-knob { background: var(--warning); border-color: transparent; }
.switch-pill.is-blue.active { background: var(--accent-bg); border-color: color-mix(in srgb, var(--accent) 40%, transparent); }
.switch-pill.is-blue.active .switch-text { color: var(--accent); }
.switch-pill.is-blue.active .switch-knob { background: var(--accent); }

.action-buttons { display: flex; gap: 10px; padding: 12px 20px 0; flex-wrap: wrap; }
.action-buttons .ss-btn { flex: 1; height: 38px; }

/* ===== 结果卡片 ===== */
.result-box { padding: 14px 18px; flex-shrink: 0; }
.rb-ok { border-left: 3px solid var(--success); }
.rb-fail { border-left: 3px solid var(--error); }
.rb-info { border-left: 3px solid var(--accent); }

.rb-header { display: flex; align-items: center; gap: 9px; margin-bottom: 12px; flex-wrap: wrap; }
.rb-icon {
  width: 28px; height: 28px; border-radius: 8px;
  display: inline-flex; align-items: center; justify-content: center;
  font-size: 15px; flex-shrink: 0;
}
.rb-icon.is-ok { background: var(--success-bg); color: var(--success); }
.rb-icon.is-fail { background: var(--error-bg); color: var(--error); }
.rb-icon.is-info { background: var(--accent-bg); color: var(--accent); }
.rb-title { font-size: 14px; font-weight: 700; color: var(--text-primary); }

.rb-metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(110px, 1fr)); gap: 9px; }
.metric {
  display: flex; flex-direction: column; gap: 4px;
  padding: 10px 12px; background: var(--bg-elevated);
  border-radius: 10px; border: 1px solid var(--border-subtle);
  border-top: 2px solid var(--tone, transparent);
}
.metric .m-val { color: var(--tone, var(--text-primary)); }
.m-green { --tone: var(--success); }
.m-blue { --tone: var(--accent); }
.m-amber { --tone: var(--warning); }
.m-red { --tone: var(--error); }
.m-gray { --tone: var(--text-secondary); }

.m-label { font-size: 11px; color: var(--text-tertiary); font-weight: 500; }
.m-val { font-size: 20px; font-weight: 800; color: var(--text-primary); font-variant-numeric: tabular-nums; line-height: 1.1; }

.rb-error {
  display: flex; align-items: flex-start; gap: 6px; margin-top: 10px; padding: 9px 12px;
  background: var(--error-bg); border-radius: 8px; font-size: 12px; color: var(--error); line-height: 1.5;
}
.rb-error .el-icon { flex-shrink: 0; margin-top: 2px; }

/* 差异折叠 */
.diff-fold { margin-top: 12px; border: none; }
.diff-fold :deep(.el-collapse-item__header) {
  background: var(--bg-elevated); border: 1px solid var(--border-subtle);
  border-radius: 8px; padding: 0 14px; font-size: 12px; font-weight: 600;
  color: var(--text-secondary); height: 36px; margin-bottom: 6px;
}
.diff-fold :deep(.el-collapse-item__wrap) { background: transparent; border: none; }
.diff-fold :deep(.el-collapse-item) { border: none; }
.diff-tags { display: flex; flex-wrap: wrap; gap: 5px; padding: 6px 2px; max-height: 180px; overflow-y: auto; }
.diff-tags code {
  font-size: 11px; font-family: var(--font-mono);
  background: var(--bg-input); border: 1px solid var(--border-subtle);
  border-radius: 5px; padding: 3px 8px; color: var(--text-secondary); word-break: break-all;
}
.diff-overflow { font-size: 11px; color: var(--text-tertiary); padding: 3px 6px; }

/* ===== 日志区 ===== */
.log-section {
  flex: 1; display: flex; flex-direction: column; min-height: 0;
  padding: 14px 18px; overflow: hidden;
}
.log-bar { margin-bottom: 12px; }
.log-filter { width: 112px; }

.log-table-box { flex: 1; min-height: 0; overflow: hidden; display: flex; flex-direction: column; }
.log-table { width: 100%; flex: 1; }

/* 单元格内容 */
.t-time { color: var(--text-tertiary); font-size: 12px; font-variant-numeric: tabular-nums; white-space: nowrap; }
.t-bucket { color: var(--text-primary); font-size: 12px; font-weight: 600; }
.t-prefix { color: var(--text-tertiary); font-size: 11px; margin-left: 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.t-operator {
  display: inline-flex; align-items: center; gap: 5px;
  font-size: 12px; color: var(--text-secondary); font-weight: 500;
}
.t-operator::before { content: ''; width: 5px; height: 5px; border-radius: 50%; background: var(--accent); }
.t-error { color: var(--error); font-size: 12px; cursor: help; display: inline-block; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.t-dash { color: var(--text-tertiary); font-size: 12px; }

.n-green { color: var(--success); font-weight: 700; font-variant-numeric: tabular-nums; }
.n-amber { color: var(--warning); font-weight: 700; font-variant-numeric: tabular-nums; }
.n-gray { color: var(--text-secondary); font-weight: 700; font-variant-numeric: tabular-nums; }
.n-zero { color: var(--text-tertiary); font-weight: 500; font-variant-numeric: tabular-nums; opacity: 0.55; }

.log-pager { display: flex; justify-content: center; margin-top: 10px; flex-shrink: 0; }

/* 旋转 & 过渡 */
.slide-fade-enter-active, .slide-fade-leave-active { transition: all 0.25s cubic-bezier(0.4,0,0.2,1); }
.slide-fade-enter-from, .slide-fade-leave-to { opacity: 0; transform: translateY(-6px); }

/* 响应式 */
@media (max-width: 1024px) {
  .sync-op-grid { grid-template-columns: 1fr; }
  .rb-metrics { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 640px) {
  .rb-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .config-fields { flex-direction: column; align-items: stretch; }
  .field, .field-grow { width: 100%; }
  .action-buttons { flex-direction: column; }
}

.btn-repair { margin-left: auto; height: 32px; }
.repair-result {
  display: flex; align-items: center; gap: 6px;
  margin-top: 10px; padding: 8px 12px; border-radius: 8px;
  background: var(--success-bg); color: var(--success);
  font-size: 12px; line-height: 1.55;
}
.repair-hint { margin-top: 10px; font-size: 11.5px; color: var(--text-tertiary); line-height: 1.6; }
</style>