<template>
  <div class="bk-panel">
    <div class="ss-toolbar">
      <div class="ss-toolbar-left">
        <span class="ss-toolbar-icon">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="8" ry="3" /><path d="M4 5v14c0 1.66 3.58 3 8 3s8-1.34 8-3V5" /><path d="M4 12c0 1.66 3.58 3 8 3s8-1.34 8-3" /></svg>
        </span>
        <span class="ss-toolbar-title">存储桶管理</span>
        <span class="ss-toolbar-hint">设置展示名与用途、默认桶、上传开关，并查看各桶用量</span>
        <span class="ss-count-pill">{{ buckets.length }} 个桶</span>
      </div>
      <div class="ss-toolbar-right">
        <button class="ss-btn" :disabled="loading" @click="fetchBuckets">
          <el-icon v-if="loading" class="ss-spin"><Loading /></el-icon>
          <el-icon v-else><Refresh /></el-icon><span>刷新</span>
        </button>
        <button class="ss-btn ss-btn-primary" @click="openCreate">
          <el-icon><Plus /></el-icon><span>新建存储桶</span>
        </button>
      </div>
    </div>

    <div v-if="loadError" class="ss-notice is-error">
      <span class="ss-notice-icon"><el-icon><WarningFilled /></el-icon></span>
      <span class="ss-notice-main">{{ loadError }}</span>
    </div>

    <div v-loading="loading" class="bk-body">
      <div v-if="!loading && buckets.length === 0" class="ss-empty ss-card">
        <span class="ss-empty-icon">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="8" ry="3" /><path d="M4 5v14c0 1.66 3.58 3 8 3s8-1.34 8-3V5" /><path d="M4 12c0 1.66 3.58 3 8 3s8-1.34 8-3" /></svg>
        </span>
        <div class="ss-empty-title">还没有可用的存储桶</div>
        <div class="ss-empty-desc">请先在「存储连接」完成 S3 配置，或直接新建一个存储桶</div>
      </div>

      <div v-for="b in buckets" :key="b.name" class="bk-card ss-card" :class="{ 'is-disabled': !b.enabled }">
        <div class="bk-card-top">
          <div class="bk-card-main">
            <div class="bk-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.66 3.58 3 8 3s8-1.34 8-3V5"/><path d="M4 12c0 1.66 3.58 3 8 3s8-1.34 8-3"/>
              </svg>
            </div>
            <div class="bk-info">
              <div class="bk-title-row">
                <span class="bk-name">{{ b.name }}</span>
                <span v-if="b.is_default" class="ss-tag is-info is-plain">默认桶</span>
                <span v-if="!b.enabled" class="ss-tag is-warning is-plain">已停用上传</span>
                <span v-if="b.exists === false" class="ss-tag is-danger is-plain">存储端不存在</span>
                <span v-if="!b.has_config" class="ss-tag is-plain">仅存储端</span>
              </div>
              <div class="bk-sub">
                <span v-if="b.label" class="bk-label">{{ b.label }}</span>
                <span v-if="b.purpose" class="bk-purpose">{{ b.purpose }}</span>
                <span v-if="!b.label && !b.purpose" class="bk-muted">未设置展示名与用途</span>
              </div>
            </div>
          </div>
          <div class="bk-actions">
            <button v-if="!b.is_default" class="ss-btn" :disabled="!b.enabled" @click="setDefault(b)">设为默认</button>
            <button class="ss-btn" @click="openEdit(b)">编辑</button>
            <button v-if="b.has_config" class="ss-btn ss-btn-danger" @click="removeConfig(b)">移除配置</button>
          </div>
        </div>
        <div class="bk-usage">
          <div class="bk-usage-meta">
            <span>图片 <b>{{ b.file_count }}</b> 张</span>
            <span>占用 <b>{{ formatFileSize(b.total_size) }}</b></span>
            <span v-if="totalSize > 0" class="bk-usage-pct">占全部 {{ usagePercent(b) }}%</span>
          </div>
          <div class="bk-bar"><span :style="{ width: usagePercent(b) + '%' }"></span></div>
        </div>
      </div>
    </div>

    <!-- 新建存储桶 -->
    <el-dialog v-model="createVisible" title="新建存储桶" width="480px" :close-on-click-modal="false">
      <el-form label-position="top" @submit.prevent>
        <el-form-item label="桶名称（S3 命名规则）">
          <el-input v-model="createForm.name" placeholder="例如 images、static-assets" maxlength="63" @input="nameError = ''" />
          <div v-if="nameError" class="bk-name-error">{{ nameError }}</div>
          <div v-else class="bk-hint">仅小写字母、数字、点与连字符，3–63 位，且需与存储端保持一致</div>
        </el-form-item>
        <el-form-item label="展示名称（可选）">
          <el-input v-model="createForm.label" placeholder="例如：主图库" maxlength="64" />
        </el-form-item>
        <el-form-item label="用途说明（可选）">
          <el-input v-model="createForm.purpose" placeholder="例如：博客与文档图片" maxlength="128" />
        </el-form-item>
        <el-form-item>
          <el-checkbox v-model="createForm.is_default">设为默认存储桶（开放 API 未指定桶时使用）</el-checkbox>
        </el-form-item>
      </el-form>
      <template #footer>
        <button class="ss-btn" @click="createVisible = false">取消</button>
        <button class="ss-btn ss-btn-primary" :disabled="saving" @click="submitCreate">
          <el-icon v-if="saving" class="ss-spin"><Loading /></el-icon><span>{{ saving ? '创建中' : '创建 bucket' }}</span>
        </button>
      </template>
    </el-dialog>

    <!-- 编辑配置 -->
    <el-dialog v-model="editVisible" title="编辑存储桶配置" width="480px" :close-on-click-modal="false">
      <el-form label-position="top" @submit.prevent>
        <el-form-item label="桶名称">
          <el-input :model-value="editForm.name" disabled />
        </el-form-item>
        <el-form-item label="展示名称">
          <el-input v-model="editForm.label" placeholder="可选" maxlength="64" />
        </el-form-item>
        <el-form-item label="用途说明">
          <el-input v-model="editForm.purpose" placeholder="可选" maxlength="128" />
        </el-form-item>
        <el-form-item>
          <el-checkbox v-model="editForm.is_default">设为默认存储桶</el-checkbox>
        </el-form-item>
        <el-form-item>
          <el-checkbox v-model="editForm.enabled">允许向该桶上传（关闭后拒绝新上传）</el-checkbox>
        </el-form-item>
      </el-form>
      <template #footer>
        <button class="ss-btn" @click="editVisible = false">取消</button>
        <button class="ss-btn ss-btn-primary" :disabled="saving" @click="submitEdit">
          <el-icon v-if="saving" class="ss-spin"><Loading /></el-icon><span>{{ saving ? '保存中' : '保存设置' }}</span>
        </button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { Loading, Plus, Refresh, WarningFilled } from '@element-plus/icons-vue'
import { message } from '../utils/message'
import { apiFetch } from '../utils/api'
import { formatFileSize } from '../utils/file'

const loading = ref(false)
const saving = ref(false)
const loadError = ref('')
const buckets = ref([])
const nameError = ref('')

const totalSize = computed(() => buckets.value.reduce((sum, b) => sum + Number(b.total_size || 0), 0))
function usagePercent(b) {
  if (!totalSize.value) return 0
  return Math.round((Number(b.total_size || 0) / totalSize.value) * 100)
}

const createVisible = ref(false)
const createForm = reactive({ name: '', label: '', purpose: '', is_default: false })
const editVisible = ref(false)
const editForm = reactive({ name: '', label: '', purpose: '', is_default: false, enabled: true })

async function fetchBuckets() {
  loading.value = true
  loadError.value = ''
  try {
    buckets.value = await apiFetch('/api/buckets')
  } catch (e) {
    loadError.value = '加载存储桶失败：' + (e.message || e)
  } finally {
    loading.value = false
  }
}

function openCreate() {
  createForm.name = ''
  createForm.label = ''
  createForm.purpose = ''
  createForm.is_default = false
  nameError.value = ''
  createVisible.value = true
}

async function submitCreate() {
  const name = createForm.name.trim()
  if (!name) {
    nameError.value = '请输入桶名称'
    return
  }
  if (!/^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$/.test(name) || name.includes('..')) {
    nameError.value = '桶名需为 3–63 位小写字母、数字、点或连字符，首尾必须是字母或数字，且不能含连续的点'
    return
  }
  if (/^\d+\.\d+\.\d+\.\d+$/.test(name)) {
    nameError.value = '桶名不能为 IP 地址格式'
    return
  }
  saving.value = true
  try {
    await apiFetch('/api/buckets', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name,
        label: createForm.label.trim() || null,
        purpose: createForm.purpose.trim() || null,
        is_default: createForm.is_default,
      }),
    })
    message.success('存储桶创建成功')
    createVisible.value = false
    fetchBuckets()
  } catch (e) {
    message.error('创建失败：' + (e.message || e))
  } finally {
    saving.value = false
  }
}

function openEdit(b) {
  editForm.name = b.name
  editForm.label = b.label || ''
  editForm.purpose = b.purpose || ''
  editForm.is_default = !!b.is_default
  editForm.enabled = b.enabled !== false
  editVisible.value = true
}

async function submitEdit() {
  saving.value = true
  try {
    await apiFetch('/api/buckets/' + encodeURIComponent(editForm.name), {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        label: editForm.label.trim(),
        purpose: editForm.purpose.trim(),
        is_default: editForm.is_default,
        enabled: editForm.enabled,
      }),
    })
    message.success('已保存')
    editVisible.value = false
    fetchBuckets()
  } catch (e) {
    message.error('保存失败：' + (e.message || e))
  } finally {
    saving.value = false
  }
}

async function setDefault(b) {
  try {
    await apiFetch('/api/buckets/' + encodeURIComponent(b.name), {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ is_default: true }),
    })
    message.success(`已将 ${b.name} 设为默认存储桶`)
    fetchBuckets()
  } catch (e) {
    message.error('设置失败：' + (e.message || e))
  }
}

async function removeConfig(b) {
  try {
    await ElMessageBox.confirm(
      `移除 <strong>${b.name}</strong> 的本地配置？存储端的桶与对象不会被删除，仅清除展示名、默认桶等平台设置。`,
      '移除配置',
      { confirmButtonText: '移除', cancelButtonText: '取消', type: 'warning', dangerouslyUseHTMLString: true }
    )
    await apiFetch('/api/buckets/' + encodeURIComponent(b.name), { method: 'DELETE' })
    message.success('已移除配置')
    fetchBuckets()
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') message.error('移除失败：' + (e.message || e))
  }
}

onMounted(fetchBuckets)
</script>

<style scoped>
.bk-panel { display: flex; flex-direction: column; gap: 12px; }
.bk-body { display: flex; flex-direction: column; gap: 12px; min-height: 120px; }

.bk-card {
  padding: 16px 18px 14px;
  transition: border-color var(--transition), box-shadow var(--transition);
}
.bk-card:hover { border-color: var(--border-accent); box-shadow: var(--shadow-md); }
.bk-card.is-disabled .bk-icon { opacity: 0.6; }

.bk-card-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}
.bk-card-main { display: flex; align-items: flex-start; gap: 13px; min-width: 0; flex: 1; }
.bk-icon {
  width: 40px;
  height: 40px;
  border-radius: 11px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--grad-brand-soft);
  border: 1px solid var(--border-accent);
  color: var(--accent);
  flex-shrink: 0;
}
.bk-icon svg { width: 20px; height: 20px; }
.bk-info { min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.bk-title-row { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
.bk-name {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-primary);
  font-family: var(--font-mono);
  letter-spacing: -0.01em;
}
.bk-sub { font-size: 12.5px; color: var(--text-secondary); display: flex; gap: 10px; flex-wrap: wrap; }
.bk-label { font-weight: 600; color: var(--text-primary); }
.bk-purpose { color: var(--text-secondary); }
.bk-muted { color: var(--text-tertiary); }
.bk-actions { display: flex; gap: 8px; flex-shrink: 0; flex-wrap: wrap; }

.bk-usage {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--border-subtle);
}
.bk-usage-meta {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  font-size: 11.5px;
  color: var(--text-tertiary);
  margin-bottom: 8px;
}
.bk-usage-meta b { color: var(--text-secondary); font-weight: 700; font-variant-numeric: tabular-nums; }
.bk-usage-pct { margin-left: auto; }
.bk-bar {
  height: 5px;
  border-radius: 99px;
  background: var(--bg-elevated);
  overflow: hidden;
}
.bk-bar span {
  display: block;
  height: 100%;
  min-width: 2px;
  border-radius: 99px;
  background: var(--grad-brand);
  transition: width 0.35s cubic-bezier(0.4, 0, 0.2, 1);
}

.bk-hint { font-size: 11.5px; color: var(--text-tertiary); margin-top: 5px; line-height: 1.5; }
.bk-name-error { font-size: 11.5px; color: var(--error); margin-top: 5px; line-height: 1.5; }

.bk-panel :deep(.el-form-item__label) { font-size: 12px; font-weight: 600; color: var(--text-secondary); }
.bk-panel :deep(.el-input__wrapper) { border-radius: 10px; box-shadow: 0 0 0 1px var(--border-default) inset; }
.bk-panel :deep(.el-input__wrapper.is-focus) { box-shadow: 0 0 0 1px var(--accent) inset; }

/* ===== 响应式：窄屏下操作按钮换行并占满整行 ===== */
@media (max-width: 768px) {
  .bk-card-top { flex-direction: column; gap: 10px; }
  .bk-actions { width: 100%; }
  .bk-actions .ss-btn { flex: 1; justify-content: center; }
  .bk-usage-meta { gap: 8px 12px; }
  .bk-usage-pct { margin-left: 0; }
  .bk-name { word-break: break-all; }
}
@media (max-width: 520px) {
  .bk-actions .ss-btn { flex: 1 1 calc(50% - 4px); }
  .bk-card { padding: 14px 14px 12px; }
}
</style>
