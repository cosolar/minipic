<template>
  <div class="settings-panel">
    <div class="ss-notice">
      <span class="ss-notice-icon"><el-icon><Connection /></el-icon></span>
      <span class="ss-notice-main">配置平台统一使用的 S3 兼容对象存储，所有用户上传的图片都写入这里，保存后立即生效，无需重启服务</span>
      <span class="ss-notice-side">
        <span class="ss-tag" :class="configured ? 'is-success' : 'is-warning'">{{ configured ? '存储已配置' : '存储未配置' }}</span>
      </span>
    </div>

    <div v-if="!loading && !configured" class="ss-notice is-warn">
      <span class="ss-notice-icon"><el-icon><WarningFilled /></el-icon></span>
      <span class="ss-notice-main">当前存储尚未完成配置，上传、同步、浏览等依赖存储的功能暂不可用。请填写下方 S3 协议信息并保存。</span>
    </div>

    <div v-if="loadError" class="ss-notice is-error">
      <span class="ss-notice-icon"><el-icon><WarningFilled /></el-icon></span>
      <span class="ss-notice-main">{{ loadError }}</span>
    </div>

    <div v-loading="loading" class="sp-body">
      <el-form label-position="top" class="sp-form" @submit.prevent>
        <!-- 协议连接 -->
        <section class="sp-card ss-card">
          <div class="ss-card-head">
            <span class="ss-card-icon"><el-icon><Connection /></el-icon></span>
            <div class="ss-card-titles">
              <h3 class="ss-card-title">S3 协议连接</h3>
              <p class="ss-card-desc">对象存储服务的访问地址与凭据，支持 RustFS、MinIO、AWS S3 等 S3 兼容实现</p>
            </div>
          </div>

          <div class="sp-grid">
            <el-form-item label="存储协议" class="span-1">
              <el-select v-model="form.protocol" class="w-full" disabled>
                <el-option label="S3 兼容协议（RustFS / MinIO / AWS S3）" value="s3" />
              </el-select>
            </el-form-item>

            <el-form-item label="Endpoint 地址" class="span-1">
              <el-input
                v-model="form.endpoint_url"
                placeholder="https://s3.example.com"
                clearable
                autocomplete="off"
              />
              <div class="sp-hint">存储服务的 S3 API 访问地址，需包含 http:// 或 https://</div>
            </el-form-item>

            <el-form-item label="Access Key ID" class="span-1">
              <el-input
                v-model="form.access_key_id"
                placeholder="请输入 Access Key ID"
                clearable
                autocomplete="off"
              />
            </el-form-item>

            <el-form-item label="Secret Access Key" class="span-1">
              <el-input
                v-model="form.secret_access_key"
                type="password"
                show-password
                :placeholder="secretSet ? '已配置，留空表示保持不变' : '请输入 Secret Access Key'"
                autocomplete="new-password"
              />
              <div class="sp-hint">
                <template v-if="secretSet">出于安全考虑不回显明文；如需更换请直接输入新值</template>
                <template v-else>凭据仅保存在服务端，接口不会回传明文</template>
              </div>
            </el-form-item>

            <el-form-item label="Region" class="span-1">
              <el-input v-model="form.region_name" placeholder="us-east-1" clearable />
            </el-form-item>

            <el-form-item label="对象 ACL" class="span-1">
              <el-select v-model="form.acl" class="w-full">
                <el-option label="public-read（公共读）" value="public-read" />
                <el-option label="private（私有）" value="private" />
                <el-option label="public-read-write（公共读写）" value="public-read-write" />
                <el-option label="authenticated-read（认证读）" value="authenticated-read" />
              </el-select>
            </el-form-item>

            <el-form-item label="寻址方式" class="span-2">
              <el-radio-group v-model="form.addressing_style">
                <el-radio-button value="path">Path Style（推荐，自建存储）</el-radio-button>
                <el-radio-button value="virtual">Virtual Hosted Style（云厂商）</el-radio-button>
              </el-radio-group>
              <div class="sp-hint">自建 RustFS / MinIO 没有泛域名解析，需使用 Path Style（endpoint/bucket/key）</div>
            </el-form-item>
          </div>
        </section>

        <!-- 路径与访问 -->
        <section class="sp-card ss-card">
          <div class="ss-card-head">
            <span class="ss-card-icon"><el-icon><Link /></el-icon></span>
            <div class="ss-card-titles">
              <h3 class="ss-card-title">对象路径与访问地址</h3>
              <p class="ss-card-desc">上传路径模板仅用于网页/开放 API 上传；S3 协议（PicGo 等）的对象 key 由客户端按协议指定，平台原样存储</p>
            </div>
          </div>

          <div class="sp-grid">
            <el-form-item label="上传路径模板" class="span-1">
              <el-input v-model="form.upload_path_pattern" placeholder="{year}/{md5}.{extName}" />
              <div class="sp-hint">
                可用占位符：<code>{bucket}</code> <code>{year}</code> <code>{month}</code>
                <code>{day}</code> <code>{md5}</code> <code>{stamp}</code> <code>{extName}</code>
              </div>
            </el-form-item>

            <el-form-item label="输出 URL 模板（选填）" class="span-1">
              <el-input
                v-model="form.output_url_pattern"
                placeholder="留空默认：/proxy/plain/{桶名}/{对象路径}"
              />
              <div class="sp-hint">
                留空统一走平台代理 <code>/proxy/plain/{桶名}/{对象路径}</code>（分享时自动跟随当前访问域名）；
                填写后按模板生成，<code>{RUSTFS_BUCKET_NAME}</code> 为桶名、<code>{path}</code> 为对象 key（需包含 <code>{path}</code>）
              </div>
            </el-form-item>
          </div>
        </section>

        <!-- 容量与限制 -->
        <section class="sp-card ss-card">
          <div class="ss-card-head">
            <span class="ss-card-icon"><el-icon><Files /></el-icon></span>
            <div class="ss-card-titles">
              <h3 class="ss-card-title">容量与上传限制</h3>
              <p class="ss-card-desc">用于前端使用统计展示与上传大小校验</p>
            </div>
          </div>

          <div class="sp-grid">
            <el-form-item label="存储配额（GB）" class="span-1">
              <el-input-number v-model="form.quota_gb" :min="1" :max="100000" controls-position="right" class="w-full" />
            </el-form-item>
            <el-form-item label="单文件上传上限（MB）" class="span-1">
              <el-input-number v-model="form.max_upload_size_mb" :min="1" :max="102400" controls-position="right" class="w-full" />
            </el-form-item>
          </div>
        </section>
      </el-form>

      <!-- 测试结果 -->
      <transition name="slide-fade">
        <div v-if="testResult" class="sp-test" :class="testResult.ok ? 'is-ok' : 'is-fail'">
          <div class="sp-test-head">
            <el-icon v-if="testResult.ok"><CircleCheckFilled /></el-icon>
            <el-icon v-else><CircleCloseFilled /></el-icon>
            <span>{{ testResult.ok ? '连接成功' : '连接失败' }}</span>
            <span v-if="testResult.latency_ms != null" class="sp-test-latency">{{ testResult.latency_ms }} ms</span>
            <span class="sp-test-scope">按当前表单配置测试（含未保存修改）</span>
          </div>
          <template v-if="testResult.ok">
            <div class="sp-test-buckets">
              <span class="sp-test-label">可用存储桶（{{ testResult.buckets.length }}）：</span>
              <template v-if="testResult.buckets.length">
                <el-tag v-for="b in testResult.buckets.slice(0, 40)" :key="b" size="small" effect="plain">{{ b }}</el-tag>
                <span v-if="testResult.buckets.length > 40" class="sp-test-more">+{{ testResult.buckets.length - 40 }}</span>
              </template>
              <span v-else class="sp-test-more">当前没有存储桶</span>
            </div>
          </template>
          <div v-else class="sp-test-error">{{ testResult.error || '未知错误' }}</div>
        </div>
      </transition>
    </div>

    <!-- 操作栏 -->
    <div class="sp-actions">
      <div class="sp-meta">
        <span v-if="meta.updated_at">最近更新：{{ formatTime(meta.updated_at) }}</span>
        <span v-if="meta.updated_by"> · 操作人：{{ meta.updated_by }}</span>
      </div>
      <div class="sp-buttons">
        <button class="ss-btn" :disabled="loading || saving || testing" @click="fetchSettings">
          <el-icon><Refresh /></el-icon><span>重新加载</span>
        </button>
        <button class="ss-btn ss-btn-soft" :disabled="loading || saving || testing" title="使用当前表单中的配置测试，包含尚未保存的修改" @click="runTest">
          <el-icon v-if="testing" class="ss-spin"><Loading /></el-icon>
          <el-icon v-else><Connection /></el-icon>
          <span>{{ testing ? '测试中' : '测试连接' }}</span>
        </button>
        <button class="ss-btn ss-btn-primary" :disabled="loading || saving || testing" @click="saveSettings">
          <el-icon v-if="saving" class="ss-spin"><Loading /></el-icon>
          <el-icon v-else><Check /></el-icon>
          <span>{{ saving ? '保存中' : '保存设置' }}</span>
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, watch, onMounted } from 'vue'
import { message } from '../utils/message'
import { apiFetch } from '../utils/api'
import {
  Connection, Link, Files, Refresh, Check, Loading,
  WarningFilled, CircleCheckFilled, CircleCloseFilled
} from '@element-plus/icons-vue'

const loading = ref(false)
const saving = ref(false)
const testing = ref(false)
const loadError = ref('')
const configured = ref(false)
const secretSet = ref(false)
const testResult = ref(null)

const meta = reactive({ updated_by: null, updated_at: null })

const form = reactive({
  protocol: 's3',
  endpoint_url: '',
  access_key_id: '',
  secret_access_key: '',
  region_name: 'us-east-1',
  acl: 'public-read',
  addressing_style: 'path',
  output_url_pattern: '',
  upload_path_pattern: '{year}/{stamp}.{extName}',
  quota_gb: 100,
  max_upload_size_mb: 100,
})

function fillForm(data) {
  form.protocol = data.protocol || 's3'
  form.endpoint_url = data.endpoint_url || ''
  form.access_key_id = data.access_key_id || ''
  form.secret_access_key = ''
  form.region_name = data.region_name || 'us-east-1'
  form.acl = data.acl || 'public-read'
  form.addressing_style = data.addressing_style || 'path'
  form.output_url_pattern = data.output_url_pattern || ''
  form.upload_path_pattern = data.upload_path_pattern || '{year}/{stamp}.{extName}'
  form.quota_gb = Number(data.quota_gb) || 100
  form.max_upload_size_mb = Number(data.max_upload_size_mb) || 100
  secretSet.value = !!data.secret_access_key_set
  configured.value = !!data.configured
  meta.updated_by = data.updated_by || null
  meta.updated_at = data.updated_at || null
}

async function fetchSettings() {
  loading.value = true
  loadError.value = ''
  try {
    const data = await apiFetch('/api/settings/storage')
    fillForm(data)
  } catch (e) {
    loadError.value = e.message || '加载存储配置失败'
    message.error(loadError.value)
  } finally {
    loading.value = false
  }
}

function buildPayload() {
  return {
    protocol: form.protocol,
    endpoint_url: form.endpoint_url.trim(),
    access_key_id: form.access_key_id.trim(),
    secret_access_key: form.secret_access_key,
    region_name: form.region_name.trim(),
    acl: form.acl,
    addressing_style: form.addressing_style,
    output_url_pattern: form.output_url_pattern.trim(),
    upload_path_pattern: form.upload_path_pattern.trim(),
    quota_gb: form.quota_gb,
    max_upload_size_mb: form.max_upload_size_mb,
  }
}

function validateLocal(payload) {
  if (!payload.endpoint_url) return '请填写 Endpoint 地址'
  if (!/^https?:\/\/.+/i.test(payload.endpoint_url)) return 'Endpoint 地址需以 http:// 或 https:// 开头'
  if (!payload.access_key_id) return '请填写 Access Key ID'
  if (!secretSet.value && !payload.secret_access_key) return '请填写 Secret Access Key'
  if (!payload.region_name) return '请填写 Region'
  if (payload.output_url_pattern && !payload.output_url_pattern.includes('{path}')) return '填写输出 URL 模板时必须包含 {path} 占位符'
  if (!payload.upload_path_pattern) return '请填写上传路径模板'
  return ''
}

async function runTest() {
  const payload = buildPayload()
  const err = validateLocal(payload)
  if (err) {
    message.warning(err)
    return
  }
  testing.value = true
  testResult.value = null
  try {
    const data = await apiFetch('/api/settings/storage/test', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    testResult.value = data
    if (data.ok) message.success(`连接成功，发现 ${data.buckets.length} 个存储桶`)
    else message.error('连接失败：' + (data.error || '未知错误'))
  } catch (e) {
    message.error('测试失败：' + (e.message || e))
  } finally {
    testing.value = false
  }
}

async function saveSettings() {
  const payload = buildPayload()
  const err = validateLocal(payload)
  if (err) {
    message.warning(err)
    return
  }
  saving.value = true
  try {
    const data = await apiFetch('/api/settings/storage', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    fillForm(data)
    testResult.value = null
    message.success('存储配置已保存并生效')
  } catch (e) {
    message.error('保存失败：' + (e.message || e))
  } finally {
    saving.value = false
  }
}

// 表单任意改动后，之前的连接测试结果即视为过期
watch(form, () => { testResult.value = null }, { deep: true })

function formatTime(v) {
  if (!v) return ''
  const d = new Date(v)
  if (Number.isNaN(d.getTime())) return v
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

onMounted(fetchSettings)
</script>

<style scoped>
.settings-panel {
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  width: 100%;
}

.sp-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 10px 14px;
  border-radius: var(--radius-md);
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  box-shadow: var(--shadow-sm);
}
.sp-top-desc {
  font-size: 12.5px;
  color: var(--text-tertiary);
  line-height: 1.5;
}
.sp-status {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  border-radius: 99px;
  font-size: 13px;
  font-weight: 600;
  border: 1px solid transparent;
  flex-shrink: 0;
}
.sp-status.is-ok {
  color: var(--success);
  background: var(--success-bg);
  border-color: rgba(34, 197, 94, 0.25);
}
.sp-status.is-warn {
  color: var(--warning);
  background: var(--warning-bg);
  border-color: rgba(245, 158, 11, 0.25);
}
.sp-status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: currentColor;
}

.sp-notice {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 12px 16px;
  border-radius: 12px;
  background: var(--warning-bg);
  border: 1px solid rgba(245, 158, 11, 0.22);
  color: var(--warning);
  font-size: 13px;
  line-height: 1.6;
}
.sp-notice .el-icon { flex-shrink: 0; margin-top: 2px; font-size: 16px; }
.sp-notice.is-error {
  background: var(--error-bg);
  border-color: rgba(239, 68, 68, 0.22);
  color: var(--error);
}

.sp-body {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-height: 120px;
}

.sp-card { padding: 0 0 6px; }
.sp-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  column-gap: 20px;
  padding: 16px 20px 0;
}
.sp-grid .span-2 { grid-column: 1 / -1; }
.w-full { width: 100%; }

.sp-form :deep(.el-form-item) {
  margin-bottom: 16px;
}
.sp-form :deep(.el-form-item__label) {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
  margin-bottom: 6px;
  line-height: 1.4;
}
.sp-form :deep(.el-input__wrapper),
.sp-form :deep(.el-select__wrapper) {
  background: var(--bg-input);
  box-shadow: 0 0 0 1px var(--border-default) inset;
  border-radius: 10px;
}
.sp-form :deep(.el-input__wrapper.is-focus),
.sp-form :deep(.el-select__wrapper.is-focused) {
  box-shadow: 0 0 0 1px var(--accent) inset;
}

.sp-hint {
  margin-top: 6px;
  font-size: 11.5px;
  color: var(--text-tertiary);
  line-height: 1.6;
}
.sp-hint code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 11px;
  padding: 1px 5px;
  border-radius: 5px;
  background: var(--bg-elevated);
  color: var(--accent-light);
}

.sp-test {
  border-radius: var(--radius-md);
  padding: 13px 16px;
  background: var(--success-bg);
  border: 1px solid color-mix(in srgb, var(--success) 28%, transparent);
  border-left: 3px solid var(--success);
}
.sp-test.is-fail {
  background: var(--error-bg);
  border-color: color-mix(in srgb, var(--error) 28%, transparent);
  border-left-color: var(--error);
}
.sp-test-head {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  font-weight: 700;
  color: var(--success);
  flex-wrap: wrap;
}
.sp-test.is-fail .sp-test-head { color: var(--error); }
.sp-test-latency {
  font-size: 11.5px;
  font-weight: 600;
  padding: 1px 8px;
  border-radius: 99px;
  background: var(--bg-card);
  color: var(--text-secondary);
}
.sp-test-scope {
  margin-left: auto;
  font-size: 11px;
  font-weight: 500;
  color: var(--text-tertiary);
}
.sp-test-buckets {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 10px;
  font-size: 12px;
  color: var(--text-secondary);
}
.sp-test-label { color: var(--text-tertiary); }
.sp-test-more { color: var(--text-tertiary); font-size: 12px; }
.sp-test-error {
  margin-top: 8px;
  font-size: 12.5px;
  color: var(--error);
  line-height: 1.6;
  word-break: break-word;
}

.sp-actions {
  position: sticky;
  bottom: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 12px 16px;
  border-radius: 14px;
  background: color-mix(in srgb, var(--bg-card) 88%, transparent);
  border: 1px solid var(--border-subtle);
  backdrop-filter: blur(12px);
  box-shadow: var(--shadow-md);
}
.sp-meta {
  font-size: 12px;
  color: var(--text-tertiary);
}
.sp-buttons {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-left: auto;
}
.sp-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 36px;
  padding: 0 16px;
  border-radius: 10px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
  font-family: inherit;
}
.sp-btn.ghost {
  border: 1px solid var(--border-default);
  background: var(--bg-elevated);
  color: var(--text-secondary);
}
.sp-btn.ghost:hover:not(:disabled) {
  border-color: var(--accent);
  color: var(--accent-light);
  background: var(--accent-bg);
}
.sp-btn.primary {
  border: none;
  background: var(--grad-brand);
  color: #fff;
  box-shadow: 0 8px 18px -8px rgba(37, 99, 235, 0.6);
}
.sp-btn.primary:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 6px 20px rgba(37, 99, 235, 0.45);
}
.sp-btn:disabled { opacity: 0.55; cursor: not-allowed; }

.spin { animation: sp-spin 0.9s linear infinite; }
@keyframes sp-spin { to { transform: rotate(360deg); } }

.slide-fade-enter-active, .slide-fade-leave-active {
  transition: all 0.2s ease;
}
.slide-fade-enter-from, .slide-fade-leave-to {
  opacity: 0;
  transform: translateY(-6px);
}

@media (max-width: 760px) {
  .settings-panel { padding: 12px; }
  .sp-grid { grid-template-columns: 1fr; }
  .sp-card { padding: 0; }
  .sp-grid { padding: 12px 14px 0; }
  .sp-actions { padding: 10px 12px; }
  .sp-buttons { width: 100%; }
  .sp-btn { flex: 1; }
}
</style>
