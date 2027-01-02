<template>
  <div class="users-panel">
    <div class="panel-toolbar">
      <div class="toolbar-hint">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9.5" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>
        <span>平台统一存储：支持个人自助注册，管理员也可在此创建账号并分配个人配额；所有用户共用管理员配置的对象存储，图片、相册与访问统计彼此隔离（管理员可查看全平台图片）</span>
        <span class="count-pill">{{ users.length }} 人</span>
      </div>
      <div class="toolbar-actions">
        <el-button size="small" :loading="loading" @click="fetchUsers">刷新</el-button>
        <el-button size="small" type="primary" @click="openCreate">新建用户</el-button>
      </div>
    </div>

    <div class="table-card">
      <el-table :data="users" v-loading="loading" empty-text="暂无用户" height="100%">
        <el-table-column label="用户" min-width="180">
          <template #default="{ row }">
            <div class="user-cell">
              <span class="user-avatar" :class="{ 'is-admin': row.role === 'admin' }">{{ (row.nickname || row.username || '?').slice(0, 1).toUpperCase() }}</span>
              <div class="user-meta">
                <div class="user-name">{{ row.username }}<span v-if="row.id === currentId" class="self-tag">当前</span></div>
                <div class="user-sub">{{ row.nickname || '未设置昵称' }}</div>
              </div>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="角色" width="90" align="center">
          <template #default="{ row }">
            <el-tag :type="row.role === 'admin' ? 'danger' : 'info'" size="small" effect="plain">{{ row.role === 'admin' ? '管理员' : '普通用户' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="84" align="center">
          <template #default="{ row }">
            <el-tag :type="row.status === 1 ? 'success' : 'info'" size="small" effect="plain">{{ row.status === 1 ? '正常' : '已禁用' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="已用 / 配额" min-width="160">
          <template #default="{ row }">
            <div class="quota-cell">
              <span class="quota-used">{{ formatFileSize(row.used_bytes || 0) }}</span>
              <span class="quota-limit">{{ row.quota_gb ? '/ ' + row.quota_gb + ' GB' : '不限' }}</span>
            </div>
            <div class="quota-bar" v-if="row.quota_gb">
              <span class="quota-fill" :class="{ 'is-over': usagePercent(row) >= 90 }" :style="{ width: usagePercent(row) + '%' }"></span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="文件数" width="80" align="right">
          <template #default="{ row }"><span class="num">{{ row.file_count }}</span></template>
        </el-table-column>
        <el-table-column label="最近登录" width="150">
          <template #default="{ row }"><span class="time-text">{{ row.last_login_at ? formatDate(row.last_login_at) : '从未登录' }}</span></template>
        </el-table-column>
        <el-table-column label="操作" width="260" fixed="right">
          <template #default="{ row }">
            <div class="row-ops">
              <button type="button" class="op-btn is-edit" title="编辑用户" @click="openEdit(row)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9" /><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4Z" /></svg>
                <span>编辑</span>
              </button>
              <button type="button" class="op-btn is-key" title="重置密码" @click="openReset(row)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="7.5" cy="15.5" r="4.5" /><path d="M10.7 12.3L20 3" /><path d="M17 6l3 3" /></svg>
                <span>重置密码</span>
              </button>
              <button type="button" class="op-btn" :class="row.status === 1 ? 'is-warn' : 'is-ok'" :title="row.status === 1 ? '禁用账号' : '启用账号'" :disabled="row.id === currentId" @click="toggleStatus(row)">
                <svg v-if="row.status === 1" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9" /><path d="M5.6 5.6l12.8 12.8" /></svg>
                <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9" /><path d="M8.5 12.5l2.4 2.4 4.6-5" /></svg>
                <span>{{ row.status === 1 ? '禁用' : '启用' }}</span>
              </button>
            </div>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="formVisible" :title="editing ? '编辑用户' : '新建用户'" width="460px" destroy-on-close append-to-body>
      <el-form :model="form" label-width="88px" class="user-form">
        <el-form-item label="用户名" required>
          <el-input v-model="form.username" :disabled="editing" placeholder="登录账号" maxlength="64" />
        </el-form-item>
        <el-form-item v-if="!editing" label="密码" required>
          <el-input v-model="form.password" type="password" show-password placeholder="至少 6 位" maxlength="128" />
        </el-form-item>
        <el-form-item label="昵称">
          <el-input v-model="form.nickname" placeholder="可选" maxlength="128" />
        </el-form-item>
        <el-form-item label="角色">
          <el-radio-group v-model="form.role">
            <el-radio-button value="user">普通用户</el-radio-button>
            <el-radio-button value="admin">管理员</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="个人配额">
          <el-input-number v-model="form.quota_gb" :min="0" :max="100000" :step="1" controls-position="right" />
          <span class="form-hint">GB，0 表示不单独限制（仍受平台总配额约束）</span>
        </el-form-item>
        <el-form-item v-if="editing" label="状态">
          <el-switch v-model="form.status" :active-value="1" :inactive-value="0" active-text="正常" inactive-text="禁用" :disabled="editing.id === currentId" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="formVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitForm">{{ editing ? '保存' : '创建' }}</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="resetVisible" title="重置密码" width="400px" destroy-on-close append-to-body>
      <el-form label-width="80px">
        <el-form-item label="用户">
          <span>{{ resetTarget?.username }}</span>
        </el-form-item>
        <el-form-item label="新密码">
          <el-input v-model="newPassword" type="password" show-password placeholder="至少 6 位" maxlength="128" @keyup.enter="submitReset" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="resetVisible = false">取消</el-button>
        <el-button type="primary" :loading="resetting" @click="submitReset">确认重置</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { message } from '../utils/message'
import { apiFetch } from '../utils/api'
import { getUser } from '../utils/auth'
import { formatFileSize, formatDate } from '../utils/file'

const loading = ref(false)
const saving = ref(false)
const resetting = ref(false)
const users = ref([])
const currentId = ref(String(getUser()?.id || ''))

const formVisible = ref(false)
const editing = ref(null)
const form = reactive({ username: '', password: '', nickname: '', role: 'user', quota_gb: 0, status: 1 })

const resetVisible = ref(false)
const resetTarget = ref(null)
const newPassword = ref('')

function usagePercent(row) {
  if (!row.quota_gb) return 0
  const limit = row.quota_gb * 1024 * 1024 * 1024
  return Math.min(100, Math.round(((row.used_bytes || 0) / limit) * 100))
}

async function fetchUsers() {
  loading.value = true
  try {
    users.value = (await apiFetch('/api/users')) || []
  } catch (e) {
    message.error('加载用户失败：' + (e.message || e))
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editing.value = null
  Object.assign(form, { username: '', password: '', nickname: '', role: 'user', quota_gb: 0, status: 1 })
  formVisible.value = true
}

function openEdit(row) {
  editing.value = row
  Object.assign(form, {
    username: row.username,
    password: '',
    nickname: row.nickname || '',
    role: row.role,
    quota_gb: row.quota_gb || 0,
    status: row.status,
  })
  formVisible.value = true
}

async function submitForm() {
  if (!form.username.trim()) { message.warning('请填写用户名'); return }
  if (!editing.value && form.password.length < 6) { message.warning('密码至少 6 位'); return }
  saving.value = true
  try {
    if (editing.value) {
      await apiFetch('/api/users/' + editing.value.id, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          nickname: form.nickname || null,
          role: form.role,
          status: form.status,
          quota_gb: form.quota_gb > 0 ? form.quota_gb : null,
        }),
      })
      message.success('用户已更新')
    } else {
      await apiFetch('/api/users', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          username: form.username.trim(),
          password: form.password,
          nickname: form.nickname || null,
          role: form.role,
          quota_gb: form.quota_gb > 0 ? form.quota_gb : null,
        }),
      })
      message.success('用户已创建')
    }
    formVisible.value = false
    await fetchUsers()
  } catch (e) {
    message.error((e.message || String(e)))
  } finally {
    saving.value = false
  }
}

async function toggleStatus(row) {
  const next = row.status === 1 ? 0 : 1
  try {
    await apiFetch('/api/users/' + row.id, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status: next }),
    })
    row.status = next
    message.success(next === 1 ? '已启用' : '已禁用')
  } catch (e) {
    message.error('操作失败：' + (e.message || e))
  }
}

function openReset(row) {
  resetTarget.value = row
  newPassword.value = ''
  resetVisible.value = true
}

async function submitReset() {
  if (newPassword.value.length < 6) { message.warning('密码至少 6 位'); return }
  resetting.value = true
  try {
    await apiFetch(`/api/users/${resetTarget.value.id}/reset-password`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ new_password: newPassword.value }),
    })
    resetVisible.value = false
    message.success('密码已重置')
  } catch (e) {
    message.error('重置失败：' + (e.message || e))
  } finally {
    resetting.value = false
  }
}

onMounted(fetchUsers)
</script>

<style scoped>
.users-panel { display: flex; flex-direction: column; gap: 12px; height: 100%; min-height: 0; }
.table-card {
  flex: 1;
  min-height: 360px;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
  overflow: hidden;
  padding: 6px 8px;
}
.user-cell { display: flex; align-items: center; gap: 10px; }
.user-avatar {
  width: 32px; height: 32px; border-radius: 10px;
  display: grid; place-items: center;
  font-size: 13px; font-weight: 600;
  color: var(--accent);
  background: var(--accent-bg);
  border: 1px solid var(--border-accent);
  flex-shrink: 0;
}
.user-avatar.is-admin { color: var(--el-color-danger); background: var(--el-color-danger-light-9); border-color: var(--el-color-danger-light-7); }
.user-name { font-size: 13px; font-weight: 500; color: var(--text-primary); display: flex; align-items: center; gap: 6px; }
.self-tag { font-size: 10.5px; font-weight: 400; color: var(--accent); background: var(--accent-bg); border-radius: 999px; padding: 1px 6px; }
.user-sub { font-size: 12px; color: var(--text-tertiary); }
.quota-cell { display: flex; align-items: baseline; gap: 6px; }
.quota-used { font-size: 13px; color: var(--text-primary); font-variant-numeric: tabular-nums; }
.quota-limit { font-size: 12px; color: var(--text-tertiary); }
.quota-bar { margin-top: 6px; height: 4px; border-radius: 999px; background: var(--bg-hover); overflow: hidden; }
.quota-fill { display: block; height: 100%; border-radius: 999px; background: var(--accent); }
.quota-fill.is-over { background: var(--el-color-danger); }
.num { font-variant-numeric: tabular-nums; color: var(--text-secondary); }
.time-text { font-size: 12px; color: var(--text-tertiary); }
.form-hint { margin-left: 8px; font-size: 12px; color: var(--text-tertiary); }

/* ===== 操作按钮 ===== */
.row-ops {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: nowrap;
}
.op-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 30px;
  padding: 0 10px;
  border-radius: 9px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  color: var(--text-secondary);
  font-size: 12.5px;
  font-weight: 500;
  line-height: 1;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.18s ease;
}
.op-btn svg { width: 13px; height: 13px; flex-shrink: 0; }
.op-btn:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 6px 14px -8px rgba(15, 23, 42, 0.28);
}
.op-btn:active:not(:disabled) { transform: translateY(0); }
.op-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.op-btn.is-edit {
  color: var(--accent-light);
  border-color: rgba(37, 99, 235, 0.24);
  background: rgba(37, 99, 235, 0.08);
}
.op-btn.is-edit:hover:not(:disabled) {
  background: rgba(37, 99, 235, 0.16);
  border-color: rgba(37, 99, 235, 0.4);
}
.op-btn.is-key {
  color: #8b5cf6;
  border-color: rgba(139, 92, 246, 0.24);
  background: rgba(139, 92, 246, 0.08);
}
.op-btn.is-key:hover:not(:disabled) {
  background: rgba(139, 92, 246, 0.16);
  border-color: rgba(139, 92, 246, 0.4);
}
.op-btn.is-warn {
  color: #d97706;
  border-color: rgba(245, 158, 11, 0.26);
  background: rgba(245, 158, 11, 0.09);
}
.op-btn.is-warn:hover:not(:disabled) {
  background: rgba(245, 158, 11, 0.18);
  border-color: rgba(245, 158, 11, 0.42);
}
.op-btn.is-ok {
  color: #16a34a;
  border-color: rgba(34, 197, 94, 0.26);
  background: rgba(34, 197, 94, 0.09);
}
.op-btn.is-ok:hover:not(:disabled) {
  background: rgba(34, 197, 94, 0.18);
  border-color: rgba(34, 197, 94, 0.42);
}

/* ===== 响应式：窄屏工具栏纵向排列，表格保留横向滚动 ===== */
@media (max-width: 900px) {
  .panel-toolbar { flex-direction: column; align-items: stretch; gap: 10px; }
  .toolbar-actions { justify-content: flex-end; }
  .table-card { padding: 4px; }
}
@media (max-width: 640px) {
  .users-panel { height: auto; }
  .table-card { min-height: 300px; }
  .op-btn { padding: 0 8px; }
}
</style>
