<template>
  <div class="sl-panel">
    <!-- 顶部说明 -->
    <div class="sl-hero">
      <div class="sl-hero-text">
        <span class="sl-eyebrow">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13a5 5 0 007.54.54l3-3a5 5 0 00-7.07-7.07l-1.72 1.71" /><path d="M14 11a5 5 0 00-7.54-.54l-3 3a5 5 0 007.07 7.07l1.71-1.71" /></svg>
          SHORT LINKS
        </span>
        <p>把图片地址缩短为 <code>{{ origin }}/view/{token}</code>，无需登录即可访问；删除短链只会让该链接立即失效，不影响原图。</p>
        <div class="sl-hero-meta">
          <span class="sl-chip"><b>短链前缀</b><code>{{ origin }}/view/</code></span>
          <span class="sl-chip"><b>当前数量</b><code>{{ links.length }} 条</code></span>
        </div>
      </div>
      <el-button :icon="Refresh" :loading="loading" @click="fetchLinks">刷新</el-button>
    </div>

    <!-- 短链列表 -->
    <div class="sl-card">
      <div class="sl-card-head">
        <div>
          <h3>短链列表</h3>
          <p>{{ isAdmin ? '管理员可查看并管理全平台短链' : '仅展示你名下图片生成的短链' }}</p>
        </div>
        <el-input v-model="keyword" size="small" :prefix-icon="Search" placeholder="搜索文件名或短链 token" clearable class="sl-search" />
      </div>

      <el-table :data="filteredLinks" v-loading="loading" class="sl-table">
        <el-table-column label="图片" min-width="210">
          <template #default="{ row }">
            <div class="sl-file">
              <div class="sl-thumb">
                <img v-if="!thumbFailed[row.id]" :src="`/v/${row.file_id}/thumb`" alt="" loading="lazy" @error="markThumbFailed(row.id)" />
                <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="3" /><circle cx="8.5" cy="8.5" r="1.5" /><polyline points="21 15 16 10 5 21" /></svg>
              </div>
              <div class="sl-file-info">
                <div class="sl-name" :title="row.file_name || ''">{{ row.file_name || '未命名文件' }}</div>
                <div class="sl-sub sl-id" :title="`文件 ID ${row.file_id}`">文件 ID {{ row.file_id }}</div>
              </div>
            </div>
          </template>
        </el-table-column>

        <el-table-column label="短链地址" min-width="200">
          <template #default="{ row }">
            <a class="sl-url" :href="shortUrl(row)" target="_blank" rel="noopener" :title="shortUrl(row)">{{ shortUrl(row) }}</a>
          </template>
        </el-table-column>

        <el-table-column label="创建时间" width="152">
          <template #default="{ row }">
            <span class="sl-sub">{{ row.created_at ? formatDate(row.created_at) : '-' }}</span>
          </template>
        </el-table-column>

        <el-table-column label="状态 / 访问" width="196">
          <template #default="{ row }">
            <div class="sl-state">
              <span class="sl-badge" :class="row.expired ? 'is-expired' : 'is-active'">{{ row.expired ? '已过期' : '有效' }}</span>
              <span v-if="row.has_password" class="sl-badge is-locked">需密码</span>
            </div>
            <div class="sl-sub" :title="row.last_accessed_at ? `最近访问 ${formatDate(row.last_accessed_at)}` : '尚未访问'">
              {{ row.hits || 0 }} 次访问 · {{ row.expires_at ? `${formatDate(row.expires_at)} 到期` : '永久有效' }}
            </div>
          </template>
        </el-table-column>

        <el-table-column label="操作" width="352" class-name="sl-ops-col">
          <template #default="{ row }">
            <div class="row-ops">
              <button type="button" class="op-btn is-setting" title="设置有效期 / 密码" @click="openSettings(row)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 11-2.83 2.83l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 11-4 0v-.09a1.65 1.65 0 00-1-1.51 1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 11-2.83-2.83l.06-.06a1.65 1.65 0 00.33-1.82 1.65 1.65 0 00-1.51-1H3a2 2 0 110-4h.09a1.65 1.65 0 001.51-1 1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 112.83-2.83l.06.06a1.65 1.65 0 001.82.33h.01a1.65 1.65 0 001-1.51V3a2 2 0 114 0v.09a1.65 1.65 0 001 1.51h.01a1.65 1.65 0 001.82-.33l.06-.06a2 2 0 112.83 2.83l-.06.06a1.65 1.65 0 00-.33 1.82v.01a1.65 1.65 0 001.51 1H21a2 2 0 110 4h-.09a1.65 1.65 0 00-1.51 1z" /></svg>
                <span>设置</span>
              </button>
              <button type="button" class="op-btn is-copy" title="复制短链" @click="copyLink(row)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="12" height="12" rx="2" /><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" /></svg>
                <span>复制</span>
              </button>
              <button type="button" class="op-btn is-md" title="复制 Markdown" @click="copyMarkdown(row)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 6l-5 6 5 6" /><path d="M16 6l5 6-5 6" /></svg>
                <span>Markdown</span>
              </button>
              <button type="button" class="op-btn is-open" title="新窗口打开" @click="openLink(row)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 3h7v7" /><path d="M10 14L21 3" /><path d="M21 14v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5" /></svg>
                <span>打开</span>
              </button>
              <button type="button" class="op-btn is-danger" title="删除短链" @click="removeLink(row)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18" /><path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2" /><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" /></svg>
                <span>删除</span>
              </button>
            </div>
          </template>
        </el-table-column>

        <template #empty>
          <div class="sl-empty">
            <span class="sl-empty-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13a5 5 0 007.54.54l3-3a5 5 0 00-7.07-7.07l-1.72 1.71" /><path d="M14 11a5 5 0 00-7.54-.54l-3 3a5 5 0 007.07 7.07l1.71-1.71" /></svg>
            </span>
            <p>{{ keyword ? '没有匹配的短链' : '还没有生成短链' }}</p>
            <span>{{ keyword ? '换个关键词试试' : '在「我的图库」点击「短链」即可为图片生成' }}</span>
          </div>
        </template>
      </el-table>
    </div>

    <el-dialog v-model="editDialog.visible" title="短链设置" width="480px" append-to-body>
      <div class="sl-edit-url">{{ editDialog.token ? shortUrl({ token: editDialog.token }) : '' }}</div>
      <div class="sl-edit-row">
        <span class="sl-edit-label">有效期</span>
        <el-radio-group v-model="editForm.expiryMode">
          <el-radio value="keep">不修改</el-radio>
          <el-radio value="forever">永久有效</el-radio>
          <el-radio value="days">指定天数</el-radio>
        </el-radio-group>
      </div>
      <div v-if="editForm.expiryMode === 'days'" class="sl-edit-row">
        <span class="sl-edit-label">有效天数</span>
        <el-input-number v-model="editForm.expires_in_days" :min="1" :max="3650" :step="1" />
      </div>
      <div class="sl-edit-row">
        <span class="sl-edit-label">访问密码</span>
        <el-input v-model="editForm.password" type="password" show-password maxlength="64" :disabled="editForm.clearPassword" :placeholder="editDialog.hasPassword ? '留空表示不修改现有密码' : '留空表示不设置密码'" />
      </div>
      <div v-if="editDialog.hasPassword" class="sl-edit-row">
        <span class="sl-edit-label"></span>
        <el-checkbox v-model="editForm.clearPassword">清除访问密码</el-checkbox>
      </div>
      <template #footer>
        <el-button @click="editDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="editDialog.saving" @click="saveSettings">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { Refresh, Search } from '@element-plus/icons-vue'
import { apiFetch } from '../utils/api'
import { message } from '../utils/message'
import { copyText } from '../utils/clipboard'
import { formatDate } from '../utils/file'
import { getUser } from '../utils/auth'
import { getServerOrigin } from '../utils/desktop'

const origin = getServerOrigin()
const loading = ref(false)
const links = ref([])
const keyword = ref('')
const thumbFailed = ref({})
const editDialog = reactive({ visible: false, saving: false, id: null, token: '', hasPassword: false })
const editForm = reactive({ expiryMode: 'keep', expires_in_days: 30, password: '', clearPassword: false })

const isAdmin = computed(() => (getUser()?.role || '') === 'admin')

const filteredLinks = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  if (!kw) return links.value
  return links.value.filter((row) => {
    return (
      String(row.token || '').toLowerCase().includes(kw) ||
      String(row.file_name || '').toLowerCase().includes(kw) ||
      String(row.file_id || '').toLowerCase().includes(kw)
    )
  })
})

function shortUrl(row) {
  return `${origin}/view/${row.token}`
}

function markThumbFailed(id) {
  thumbFailed.value = { ...thumbFailed.value, [id]: true }
}

async function fetchLinks() {
  loading.value = true
  try {
    links.value = (await apiFetch('/api/short-links')) || []
  } catch (e) {
    message.error('加载短链列表失败：' + (e.message || e))
  } finally {
    loading.value = false
  }
}

async function copyLink(row) {
  await copyText(shortUrl(row), '短链已复制')
}

async function copyMarkdown(row) {
  const name = String(row.file_name || 'image').replace(/[[\]]/g, '')
  await copyText(`![${name}](${shortUrl(row)})`, 'Markdown 已复制')
}

function openLink(row) {
  window.open(shortUrl(row), '_blank', 'noopener')
}

function openSettings(row) {
  editDialog.id = row.id
  editDialog.token = row.token
  editDialog.hasPassword = !!row.has_password
  editDialog.visible = true
  editForm.expiryMode = 'keep'
  editForm.expires_in_days = 30
  editForm.password = ''
  editForm.clearPassword = false
}

async function saveSettings() {
  if (editForm.expiryMode === 'days' && (!editForm.expires_in_days || editForm.expires_in_days < 1)) {
    message.error('请输入有效的有效天数')
    return
  }
  const body = {}
  if (editForm.expiryMode === 'forever') body.clear_expiry = true
  else if (editForm.expiryMode === 'days') body.expires_in_days = Number(editForm.expires_in_days)
  if (editForm.clearPassword) body.clear_password = true
  else if (editForm.password) body.password = String(editForm.password)
  editDialog.saving = true
  try {
    await apiFetch(`/api/short-links/${editDialog.id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    message.success('短链设置已更新')
    editDialog.visible = false
    await fetchLinks()
  } catch (e) {
    message.error('保存失败：' + (e.message || e))
  } finally {
    editDialog.saving = false
  }
}

async function removeLink(row) {
  try {
    await ElMessageBox.confirm(
      `确定删除短链 ${shortUrl(row)} 吗？删除后该链接立即失效，原图不受影响。`,
      '删除短链',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' }
    )
    await apiFetch(`/api/short-links/${row.id}`, { method: 'DELETE' })
    message.success('短链已删除')
    fetchLinks()
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') message.error('删除失败：' + (e.message || e))
  }
}

onMounted(fetchLinks)
</script>

<style scoped>
.sl-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.sl-hero {
  position: relative;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
  padding: 16px 18px;
  border-radius: var(--radius-lg);
  background:
    radial-gradient(120% 160% at 100% 0%, var(--glow-2), transparent 60%),
    var(--grad-brand-soft);
  border: 1px solid var(--border-accent);
  overflow: hidden;
}
.sl-hero::before {
  content: "";
  position: absolute;
  inset: 0 0 auto 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(162, 173, 255, 0.5), transparent);
}
.sl-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.16em;
  color: var(--accent-light);
  margin-bottom: 8px;
}
.sl-eyebrow svg { width: 14px; height: 14px; }
.sl-hero-text p {
  font-size: 13px;
  color: var(--text-secondary);
  line-height: 1.7;
}
.sl-hero-text code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  color: var(--accent-light);
}
.sl-hero-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 14px;
}
.sl-chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  border-radius: var(--radius-sm);
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  font-size: 12px;
}
.sl-chip b { font-weight: 500; color: var(--text-tertiary); }
.sl-chip code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
  color: var(--accent-light);
}

.sl-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
  overflow: hidden;
}
.sl-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 18px 20px 14px;
  flex-wrap: wrap;
}
.sl-card-head h3 { font-size: 15px; font-weight: 600; color: var(--text-primary); }
.sl-card-head p { font-size: 12px; color: var(--text-tertiary); margin-top: 3px; }
.sl-search { width: 240px; }

.sl-table { width: 100%; background: transparent; }
.sl-table :deep(.el-table__inner-wrapper::before) { display: none; }
.sl-table :deep(th.el-table__cell) {
  background: var(--bg-elevated);
  color: var(--text-secondary);
  font-weight: 600;
  font-size: 12.5px;
}
.sl-table :deep(td.el-table__cell) { border-bottom-color: var(--border-subtle); }
.sl-table :deep(.el-table__row:hover > td.el-table__cell) { background: var(--bg-hover); }

.sl-file { display: flex; align-items: center; gap: 10px; width: 100%; min-width: 0; max-width: 100%; }
.sl-thumb {
  width: 42px;
  height: 42px;
  border-radius: var(--radius-sm);
  overflow: hidden;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
  color: var(--text-tertiary);
}
.sl-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
.sl-thumb svg { width: 20px; height: 20px; }
.sl-file-info { flex: 1 1 auto; min-width: 0; overflow: hidden; }
.sl-name {
  display: block;
  font-size: 13px;
  font-weight: 500;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.sl-sub { display: block; font-size: 11.5px; color: var(--text-tertiary); margin-top: 2px; }
.sl-id { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sl-url {
  display: block;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  word-break: normal;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
  color: var(--accent-light);
  text-decoration: none;
}
.sl-url:hover { text-decoration: underline; }

.sl-table :deep(.sl-ops-col .cell) { padding-left: 8px; padding-right: 8px; }
.row-ops {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: nowrap;
  white-space: nowrap;
}
.op-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  gap: 4px;
  height: 28px;
  padding: 0 6px;
  border-radius: 8px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 500;
  line-height: 1;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.18s ease;
}
.op-btn svg {
  width: 13px;
  height: 13px;
  flex-shrink: 0;
}
.op-btn:hover {
  transform: translateY(-1px);
  box-shadow: 0 6px 14px -8px rgba(15, 23, 42, 0.28);
}
.op-btn:active { transform: translateY(0); }
.op-btn.is-copy {
  color: var(--accent-light);
  border-color: rgba(37, 99, 235, 0.24);
  background: rgba(37, 99, 235, 0.08);
}
.op-btn.is-copy:hover {
  background: rgba(37, 99, 235, 0.16);
  border-color: rgba(37, 99, 235, 0.4);
}
.op-btn.is-md {
  color: #8b5cf6;
  border-color: rgba(139, 92, 246, 0.24);
  background: rgba(139, 92, 246, 0.08);
}
.op-btn.is-md:hover {
  background: rgba(139, 92, 246, 0.16);
  border-color: rgba(139, 92, 246, 0.4);
}
.op-btn.is-open:hover {
  color: var(--text-primary);
  border-color: var(--border-accent);
  background: var(--bg-card);
}
.op-btn.is-setting {
  color: #0ea5e9;
  border-color: rgba(14, 165, 233, 0.24);
  background: rgba(14, 165, 233, 0.08);
}
.op-btn.is-setting:hover {
  background: rgba(14, 165, 233, 0.16);
  border-color: rgba(14, 165, 233, 0.4);
}
.sl-state { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.sl-badge {
  display: inline-flex;
  align-items: center;
  padding: 1px 8px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 500;
  line-height: 1.7;
}
.sl-badge.is-active { color: var(--success); background: var(--success-bg); }
.sl-badge.is-expired { color: var(--error); background: var(--error-bg); }
.sl-badge.is-locked { color: var(--warning); background: var(--warning-bg); }
.sl-edit-url {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12.5px;
  color: var(--accent-light);
  word-break: break-all;
  margin-bottom: 16px;
}
.sl-edit-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 14px;
}
.sl-edit-label {
  width: 68px;
  flex-shrink: 0;
  font-size: 13px;
  color: var(--text-secondary);
}
.op-btn.is-danger {
  color: var(--error);
  border-color: rgba(239, 68, 68, 0.22);
  background: rgba(239, 68, 68, 0.07);
}
.op-btn.is-danger:hover {
  background: rgba(239, 68, 68, 0.15);
  border-color: rgba(239, 68, 68, 0.4);
}

.sl-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 34px 16px 38px;
  color: var(--text-tertiary);
}
.sl-empty-icon {
  width: 44px;
  height: 44px;
  border-radius: var(--radius-md);
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--accent-bg);
  color: var(--accent-light);
  margin-bottom: 4px;
}
.sl-empty-icon svg { width: 22px; height: 22px; }
.sl-empty p { font-size: 13.5px; font-weight: 500; color: var(--text-secondary); }
.sl-empty span { font-size: 12px; }

@media (max-width: 900px) {
  .sl-hero { flex-direction: column; }
  .sl-search { width: 100%; }
}
</style>
