<template>
  <div class="ds-overlay">
    <div class="ds-card">
      <div class="ds-logo">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
          <rect x="3" y="5" width="18" height="14" rx="3" />
          <path d="M3 15.5l4.5-4 3.5 3 3-2.5 7 5" />
          <circle cx="8.6" cy="9.4" r="1.3" fill="currentColor" stroke="none" />
        </svg>
      </div>
      <h2>{{ required ? '连接 MiniPic 服务器' : '服务器设置' }}</h2>
      <p class="ds-desc">输入你部署的 MiniPic 服务地址，桌面端将通过该地址访问图库与上传接口</p>

      <div class="ds-field">
        <label>服务器地址</label>
        <el-input
          v-model="url"
          :placeholder="DEFAULT_SERVER_URL"
          size="large"
          clearable
          :disabled="testing"
          @keyup.enter="connect"
        />
        <div class="ds-hint">支持 http:// 或 https://，未填写协议时默认按 https:// 处理</div>
      </div>

      <div v-if="error" class="ds-error">
        <el-icon><WarningFilled /></el-icon>
        <span>{{ error }}</span>
      </div>
      <div v-else-if="siteName" class="ds-ok">
        <el-icon><CircleCheckFilled /></el-icon>
        <span>已连接「{{ siteName }}」</span>
      </div>

      <div class="ds-actions">
        <el-button v-if="!required" :disabled="testing" @click="$emit('close')">取消</el-button>
        <el-button type="primary" :loading="testing" @click="connect">
          {{ testing ? '连接中...' : '连接并保存' }}
        </el-button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { getServerUrl, normalizeServerUrl, setServerUrl } from '../utils/desktop'

const DEFAULT_SERVER_URL = 'https://pic.minims.cn'

const props = defineProps({
  required: { type: Boolean, default: false },
})
defineEmits(['close'])

const url = ref(getServerUrl() || DEFAULT_SERVER_URL)
const testing = ref(false)
const error = ref('')
const siteName = ref('')

onMounted(() => {
  if (props.required && !url.value) url.value = DEFAULT_SERVER_URL
})

async function connect() {
  error.value = ''
  siteName.value = ''
  const normalized = normalizeServerUrl(url.value)
  if (!normalized) {
    error.value = '请输入服务器地址'
    return
  }
  try {
    const parsed = new URL(normalized)
    if (!/^https?:$/.test(parsed.protocol)) throw new Error('protocol')
  } catch {
    error.value = '服务器地址格式不正确，请输入完整的 http(s) 地址'
    return
  }
  testing.value = true
  try {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 10000)
    let res
    try {
      res = await fetch(normalized + '/api/site/info', { signal: controller.signal })
    } finally {
      clearTimeout(timer)
    }
    if (!res.ok) throw new Error(`服务器返回错误（${res.status}）`)
    const data = await res.json().catch(() => null)
    if (!data || !data.site_name) throw new Error('该地址不是有效的 MiniPic 服务')
    siteName.value = data.site_name
    setServerUrl(normalized)
    setTimeout(() => window.location.reload(), 300)
  } catch (e) {
    if (e && e.name === 'AbortError') error.value = '连接超时，请检查服务器地址或网络'
    else error.value = '无法连接服务器：' + ((e && e.message) || e)
  } finally {
    testing.value = false
  }
}
</script>

<style scoped>
.ds-overlay {
  position: fixed;
  inset: 0;
  z-index: 4000;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: rgba(8, 18, 42, 0.55);
  backdrop-filter: blur(6px);
}
.ds-card {
  width: 100%;
  max-width: 440px;
  padding: 34px 32px 28px;
  border-radius: 20px;
  background: var(--bg-card, #fff);
  border: 1px solid var(--border-color, rgba(15, 35, 95, 0.08));
  box-shadow: 0 24px 70px rgba(8, 25, 70, 0.25);
  text-align: center;
}
.ds-logo {
  width: 54px;
  height: 54px;
  margin: 0 auto 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 16px;
  color: #fff;
  background: linear-gradient(135deg, #1f6fff 0%, #22b8ff 100%);
  box-shadow: 0 10px 24px rgba(31, 111, 255, 0.3);
}
.ds-logo svg { width: 28px; height: 28px; }
.ds-card h2 {
  margin: 0 0 8px;
  font-size: 21px;
  font-weight: 700;
  color: var(--text-primary, #12203a);
}
.ds-desc {
  margin: 0 0 24px;
  font-size: 13px;
  line-height: 1.6;
  color: var(--text-secondary, #64748b);
}
.ds-field { text-align: left; }
.ds-field label {
  display: block;
  margin-bottom: 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary, #12203a);
}
.ds-hint {
  margin-top: 8px;
  font-size: 12px;
  color: var(--text-tertiary, #94a3b8);
}
.ds-error,
.ds-ok {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 14px;
  padding: 10px 12px;
  border-radius: 10px;
  font-size: 13px;
  text-align: left;
}
.ds-error {
  color: #d92d20;
  background: rgba(240, 68, 56, 0.08);
}
.ds-ok {
  color: #079455;
  background: rgba(18, 183, 106, 0.1);
}
.ds-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 24px;
}
.ds-actions .el-button { min-width: 104px; }
</style>
