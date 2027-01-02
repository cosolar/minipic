<template>
  <div class="s3-panel">
    <!-- 顶部：接入信息 -->
    <section class="s3-hero">
      <div class="s3-hero-head">
        <div class="s3-hero-brand">
          <span class="s3-hero-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M18 10h-1.26A8 8 0 1 0 9 20h9a5 5 0 0 0 0-10z" /></svg>
          </span>
          <div class="s3-hero-copy">
            <span class="s3-eyebrow">S3 兼容接入</span>
            <h2>把 MiniPic 当作你的 S3 图床</h2>
            <p>在 PicGo、rclone、AWS CLI 等支持 S3 的软件里填入下面的地址和密钥，就能把图片直接上传到你的图库，和网页上传一样计入你的存储空间，并支持外链访问。</p>
          </div>
        </div>
        <el-button :icon="Refresh" :loading="loading" @click="fetchConfig">刷新</el-button>
      </div>

      <div class="s3-bucket-bar">
        <span class="s3-bucket-icon">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7l9-4 9 4-9 4-9-4z" /><path d="M3 7v10l9 4 9-4V7" /><path d="M12 11v10" /></svg>
        </span>
        <p v-if="cfg.is_admin">
          <b>存储桶怎么填？</b>填写 <code>{{ defaultBucket }}</code> 即可（平台默认桶）。
          <template v-if="otherBucketOptions.length">
            也可以选用其他已开启的存储桶：
            <button v-for="b in otherBucketOptions" :key="b.name" class="bucket-pill" type="button" :title="b.label || b.name" @click="copyText(b.name, '桶名 ' + b.name + ' 已复制')">{{ b.label ? b.label + '（' + b.name + '）' : b.name }}</button>
          </template>
          <span class="bucket-admin-note">填写存储端真实存在的其他桶名也会写入该桶；不存在的桶名将回退到默认桶。</span>
        </p>
        <p v-else>
          <b>存储桶怎么填？</b>填写你的专属存储桶 <code>{{ defaultBucket }}</code> 即可。填写其他桶名将无法上传，请直接复制下方桶名。
        </p>
      </div>

      <div class="s3-meta-grid">
        <div class="s3-meta-tile">
          <span class="meta-label">服务地址（Endpoint）</span>
          <div class="meta-value">
            <code>{{ cfg.endpoint }}</code>
            <button class="meta-copy" type="button" @click="copyText(cfg.endpoint, '服务地址已复制')">复制</button>
          </div>
        </div>
        <div class="s3-meta-tile">
          <span class="meta-label">存储桶（Bucket）</span>
          <div class="meta-value">
            <code>{{ defaultBucket }}</code>
            <button class="meta-copy" type="button" @click="copyText(defaultBucket, '桶名已复制')">复制</button>
          </div>
        </div>
        <div class="s3-meta-tile">
          <span class="meta-label">区域（Region）</span>
          <div class="meta-value">
            <code>{{ cfg.region }}</code>
          </div>
        </div>
        <div class="s3-meta-tile">
          <span class="meta-label">访问方式</span>
          <div class="meta-value">
            <code>{{ cfg.virtual_host_suffix ? '路径模式 / 虚拟主机模式' : '路径模式' }}</code>
          </div>
          <span v-if="cfg.virtual_host_suffix" class="meta-hint">虚拟主机：<code>{bucket}.{{ cfg.virtual_host_suffix }}</code></span>
        </div>
      </div>
    </section>

    <!-- 未配置存储提示 -->
    <div v-if="!cfg.storage_configured" class="s3-alert">
      <el-icon><WarningFilled /></el-icon>
      <span>平台暂未开启上传存储，S3 上传暂时不可用，请联系管理员处理。</span>
    </div>

    <!-- 我的 S3 密钥 -->
    <section class="s3-card">
      <header class="s3-card-head">
        <div class="s3-card-title">
          <span class="s3-card-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="7.5" cy="15.5" r="4.5" /><path d="M10.7 12.3 20 3m-3 3 2.5 2.5M14 9l2 2" /></svg>
          </span>
          <div>
            <h3>我的 S3 密钥</h3>
            <p>一对密钥相当于一个上传凭证，可以给不同软件分别创建，不用时随时删除。用哪对密钥上传，图片就保存在哪个账号下。</p>
          </div>
        </div>
        <el-button type="primary" size="small" :loading="creating" @click="createKey">+ 新建密钥</el-button>
      </header>

      <div v-if="!keys.length" class="key-empty">
        你还没有 S3 密钥，点击右上角「+ 新建密钥」创建第一对，之后就能在软件里填入了。
      </div>

      <div v-else class="key-list">
        <div v-for="k in keys" :key="k.id" class="key-item" :class="{ 'is-active': activeKeyId === k.id }">
          <div class="key-item-head">
            <div class="key-title">
              <span class="key-name">{{ k.name || '未命名密钥' }}</span>
              <span class="key-time">更新于 {{ k.updated_at ? formatDate(k.updated_at) : '-' }}</span>
            </div>
            <div class="key-actions">
              <el-button size="small" :type="activeKeyId === k.id ? 'primary' : 'default'" plain @click="activeKeyId = k.id">
                {{ activeKeyId === k.id ? '当前用于示例' : '用于下方示例' }}
              </el-button>
              <button type="button" class="op-btn is-rotate" title="轮换密钥" :disabled="busyId === k.id" @click="rotateKey(k)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36" /><path d="M21 3v6h-6" /></svg>
                <span>轮换</span>
              </button>
              <button type="button" class="op-btn is-danger" title="删除密钥" :disabled="busyId === k.id" @click="removeKey(k)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18" /><path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2" /><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" /></svg>
                <span>删除</span>
              </button>
            </div>
          </div>
          <div class="cred-grid">
            <div class="cred-item">
              <div class="cred-label">Access Key ID</div>
              <div class="cred-value">
                <code>{{ k.access_key_id }}</code>
                <button class="cred-op" type="button" @click="copyText(k.access_key_id, 'Access Key 已复制')">复制</button>
              </div>
            </div>
            <div class="cred-item">
              <div class="cred-label">Secret Access Key</div>
              <div class="cred-value">
                <code>{{ revealedIds.has(k.id) ? k.secret_access_key : maskSecret(k.secret_access_key) }}</code>
                <button class="cred-op" type="button" @click="toggleReveal(k.id)">{{ revealedIds.has(k.id) ? '隐藏' : '显示' }}</button>
                <button class="cred-op" type="button" @click="copyText(k.secret_access_key, 'Secret Key 已复制')">复制</button>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="s3-tip">
        <el-icon><WarningFilled /></el-icon>
        <span>「轮换」会生成一对新密钥，旧密钥立即失效，需要到软件里换成新密钥；「删除」后使用这对密钥的软件将无法继续上传，已上传的图片不受影响。请像保管密码一样妥善保存密钥。</span>
      </div>
    </section>

    <!-- 客户端配置 -->
    <section class="s3-card">
      <header class="s3-card-head">
        <div class="s3-card-title">
          <span class="s3-card-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="12" rx="2" /><path d="M8 20h8" /></svg>
          </span>
          <div>
            <h3>客户端配置</h3>
            <p>选择你常用的软件，复制下方配置粘贴过去即可；服务地址请填上面的接入地址，不要填成存储服务的地址。</p>
          </div>
        </div>
        <el-select v-if="keys.length" v-model="activeKeyId" size="small" style="width: 230px">
          <el-option v-for="k in keys" :key="k.id" :value="k.id" :label="(k.name || '未命名密钥') + '（' + k.access_key_id.slice(0, 10) + '…）'" />
        </el-select>
      </header>
      <div class="client-tabs">
        <button
          v-for="t in CLIENT_TABS"
          :key="t.key"
          type="button"
          class="client-tab"
          :class="{ 'is-active': activeClient === t.key }"
          @click="activeClient = t.key"
        >{{ t.label }}</button>
      </div>
      <div class="code-block">
        <div class="code-head">
          <span>{{ currentSnippet.title }}</span>
          <button class="code-copy" type="button" @click="copyText(currentSnippet.code, '配置已复制')">复制配置</button>
        </div>
        <pre><code>{{ currentSnippet.code }}</code></pre>
      </div>
      <div v-if="activeClient === 'picgo'" class="guide-card">
        <div class="guide-title">PicGo 使用提示</div>
        <ul class="guide-list">
          <li>
            <b>上传路径可以自由设置</b>
            <span>PicGo 里的 <code>uploadPath</code> 是它自己的命名规则，与平台默认的保存方式互不影响，按你的习惯填写即可。</span>
          </li>
          <li>
            <b>同名图片不会互相覆盖</b>
            <span>同名但内容不同的图片，上传会提示冲突并保留旧图；同名且内容相同时会直接上传成功，不会重复占用空间。</span>
          </li>
          <li>
            <b>推荐保持 <code>{year}/{md5}.{extName}</code></b>
            <span>与网页上传的命名方式一致，同一张图重复上传会自动识别，不会多占空间；若改成 <code>{fullName}</code>，同名但内容不同的图片会收到冲突提示（旧图不会被覆盖）。</span>
          </li>
          <li>
            <b>记得填写图片外链模板 <code>outputURLPattern</code></b>
            <span>PicGo 不会自动使用上传后返回的地址，需要按这个模板拼出最终写入文章的图片链接。生成的链接无需登录即可访问，并会自动压缩、统计访问量。</span>
          </li>
        </ul>
      </div>
    </section>

    <!-- 使用说明 -->
    <section class="s3-card">
      <header class="s3-card-head">
        <div class="s3-card-title">
          <span class="s3-card-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9" /><path d="M12 11v5" /><circle cx="12" cy="7.8" r="0.9" fill="currentColor" stroke="none" /></svg>
          </span>
          <div>
            <h3>使用说明</h3>
            <p>关于上传容量、访问权限和图片外链的常见问题</p>
          </div>
        </div>
      </header>
      <div class="faq-grid">
        <div class="faq-item">
          <span class="faq-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12" /><path d="M7 10l5 5 5-5" /><path d="M4 19h16" /></svg>
          </span>
          <div>
            <b>上传大小与容量</b>
            <p>单个文件最大 {{ cfg.max_upload_mb }} MB；上传的图片会占用你的个人存储空间，可在工作台查看已用容量。</p>
          </div>
        </div>
        <div class="faq-item">
          <span class="faq-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="10" width="16" height="10" rx="2" /><path d="M8 10V7a4 4 0 0 1 8 0v3" /></svg>
          </span>
          <div>
            <b>谁能看到我的图片</b>
            <p>密钥只能读取和管理自己上传的图片，其他用户无法使用你的密钥或读取你的文件。图片外链无需登录即可访问，请勿上传敏感内容。</p>
          </div>
        </div>
        <div class="faq-item">
          <span class="faq-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13a5 5 0 0 0 7.07 0l2.12-2.12a5 5 0 0 0-7.07-7.07L11 4.93" /><path d="M14 11a5 5 0 0 0-7.07 0L4.81 13.12a5 5 0 0 0 7.07 7.07L13 19.07" /></svg>
          </span>
          <div>
            <b>图片外链与短链</b>
            <p>上传成功后即可通过外链访问图片，也可以在「我的图库」为图片生成短链或复制不同尺寸的地址。</p>
          </div>
        </div>
        <div class="faq-item">
          <span class="faq-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2" /><circle cx="9" cy="10" r="2" /><path d="M4 18l5-4 4 3 3-2 4 3" /></svg>
          </span>
          <div>
            <b>自动生成缩略图</b>
            <p>上传后会自动生成缩略图与压缩版，网页加载更快；原图仍会保留，可在「我的图库」查看详情。</p>
          </div>
        </div>
        <div class="faq-item">
          <span class="faq-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16M4 12h16M4 17h10" /><circle cx="18" cy="17" r="2" /></svg>
          </span>
          <div>
            <b>支持的软件与操作</b>
            <p>支持常见 S3 客户端的上传、下载、删除和分片上传，PicGo、rclone、AWS CLI 等工具都可以直接使用。</p>
          </div>
        </div>
        <div class="faq-item">
          <span class="faq-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M8 9l-4 3 4 3M16 9l4 3-4 3M13 6l-2 12" /></svg>
          </span>
          <div>
            <b>需要接口上传？</b>
            <p>如果希望用接口或脚本上传图片，可以在左侧「API 管理」申请个人 API Token。</p>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { Refresh, WarningFilled } from '@element-plus/icons-vue'
import { apiFetch } from '../utils/api'
import { message } from '../utils/message'
import { copyText } from '../utils/clipboard'
import { formatDate } from '../utils/file'
import { getServerOrigin } from '../utils/desktop'

const origin = getServerOrigin()
const loading = ref(false)
const creating = ref(false)
const busyId = ref('')
const activeClient = ref('picgo')
const activeKeyId = ref('')
const revealedIds = ref(new Set())

const keys = ref([])
const cfg = reactive({
  endpoint: origin + '/s3',
  region: 'us-east-1',
  virtual_host_suffix: '',
  default_bucket: '',
  is_admin: false,
  buckets: [],
  bucket_options: [],
  max_upload_mb: 100,
  storage_configured: false,
})

const CLIENT_TABS = [
  { key: 'picgo', label: 'PicGo（S3）' },
  { key: 'rclone', label: 'rclone' },
  { key: 'cli', label: 'AWS CLI' },
  { key: 'python', label: 'Python SDK' },
]

const activeCred = computed(() => keys.value.find((k) => k.id === activeKeyId.value) || keys.value[0] || null)
const defaultBucket = computed(() => cfg.default_bucket || cfg.buckets[0] || 'img')
const otherBucketOptions = computed(() => (cfg.bucket_options || []).filter((b) => b.name !== defaultBucket.value))

const clientConfigs = computed(() => {
  const ak = activeCred.value ? activeCred.value.access_key_id : '<Access Key>'
  const sk = activeCred.value ? activeCred.value.secret_access_key : '<Secret Key>'
  return [
    {
      key: 'picgo',
      title: 'PicGo · S3 图床设置',
      code: `Access Key ID (accessKeyID):        ${ak}
Secret Access Key (secretAccessKey): ${sk}
桶名 (bucketName):                   ${defaultBucket.value}
Endpoint:                            ${cfg.endpoint}
Region:                              ${cfg.region}
Path-Style (pathStyleAccess):        true（开启）
上传路径 (uploadPath):               {year}/{md5}.{extName}
自定义输出URL模板 (outputURLPattern): ${origin}/proxy/plain/{bucket}/{path}`,
    },
    {
      key: 'rclone',
      title: 'rclone 配置与上传',
      code: `rclone config create minipic s3 \\
  provider Other \\
  access_key_id "${ak}" \\
  secret_access_key "${sk}" \\
  endpoint "${cfg.endpoint}" \\
  region "${cfg.region}" \\
  force_path_style true

rclone copy ./demo.png minipic:${defaultBucket.value}/2026/`,
    },
    {
      key: 'cli',
      title: 'AWS CLI 配置与上传',
      code: `aws configure set aws_access_key_id "${ak}"
aws configure set aws_secret_access_key "${sk}"
aws configure set region "${cfg.region}"

aws s3 cp ./demo.png s3://${defaultBucket.value}/2026/demo.png \\
  --endpoint-url ${cfg.endpoint}`,
    },
    {
      key: 'python',
      title: 'Python SDK 配置与上传',
      code: `from pathlib import Path

import boto3
from botocore.config import Config

s3 = boto3.client(
    "s3",
    endpoint_url="${cfg.endpoint}",
    aws_access_key_id="${ak}",
    aws_secret_access_key="${sk}",
    region_name="${cfg.region}",
    config=Config(s3={"addressing_style": "path"}),
)
s3.upload_file(
    str(Path("./demo.png")), "${defaultBucket.value}", "2026/demo.png"
)`,
    },
  ]
})

const currentSnippet = computed(
  () => clientConfigs.value.find((c) => c.key === activeClient.value) || clientConfigs.value[0]
)

function maskSecret(s) {
  if (!s) return '未配置'
  if (s.length <= 8) return '••••••••'
  return s.slice(0, 4) + '••••••••••••' + s.slice(-4)
}

function toggleReveal(id) {
  const next = new Set(revealedIds.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  revealedIds.value = next
}

async function fetchConfig() {
  loading.value = true
  try {
    const data = await apiFetch('/api/s3/config')
    cfg.endpoint = data.endpoint || origin + '/s3'
    cfg.region = data.region || 'us-east-1'
    cfg.virtual_host_suffix = data.virtual_host_suffix || ''
    cfg.default_bucket = data.default_bucket || ''
    cfg.is_admin = !!data.is_admin
    cfg.buckets = data.buckets || []
    cfg.bucket_options = data.bucket_options || []
    cfg.max_upload_mb = data.max_upload_mb || 100
    cfg.storage_configured = !!data.storage_configured
    keys.value = data.credentials || []
    if (!keys.value.some((k) => k.id === activeKeyId.value)) {
      activeKeyId.value = keys.value[0] ? keys.value[0].id : ''
    }
  } catch (e) {
    message.error('加载 S3 接入信息失败：' + (e.message || e))
  } finally {
    loading.value = false
  }
}

async function createKey() {
  let name = ''
  try {
    const { value } = await ElMessageBox.prompt('给这对密钥起个备注名，方便区分用途（如 PicGo、博客）', '新建 S3 密钥', {
      confirmButtonText: '生成密钥',
      cancelButtonText: '取消',
      inputPlaceholder: '选填，最多 64 个字符',
      inputValidator: (v) => (v && v.length > 64 ? '备注最多 64 个字符' : true),
    })
    name = (value || '').trim()
  } catch {
    return
  }
  creating.value = true
  try {
    const data = await apiFetch('/api/s3/keys', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: name || null }),
    })
    await fetchConfig()
    activeKeyId.value = String(data.id)
    toggleReveal(String(data.id))
    message.success('已生成新的 S3 密钥')
  } catch (e) {
    message.error('新建失败：' + (e.message || e))
  } finally {
    creating.value = false
  }
}

async function rotateKey(k) {
  try {
    await ElMessageBox.confirm(
      `确定轮换密钥「${k.name || k.access_key_id}」吗？轮换后会生成一对新密钥，旧密钥立即失效，需要到软件里更新配置。`,
      '轮换密钥',
      { confirmButtonText: '轮换', cancelButtonText: '取消', type: 'warning' }
    )
  } catch {
    return
  }
  busyId.value = k.id
  try {
    await apiFetch(`/api/s3/keys/${k.id}/rotate`, { method: 'POST' })
    await fetchConfig()
    activeKeyId.value = String(k.id)
    message.success('密钥已轮换，请同步更新客户端配置')
  } catch (e) {
    message.error('轮换失败：' + (e.message || e))
  } finally {
    busyId.value = ''
  }
}

async function removeKey(k) {
  try {
    await ElMessageBox.confirm(
      `确定删除密钥「${k.name || k.access_key_id}」吗？删除后使用这对密钥的软件将无法继续上传，已上传的图片不受影响。`,
      '删除密钥',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' }
    )
  } catch {
    return
  }
  busyId.value = k.id
  try {
    await apiFetch(`/api/s3/keys/${k.id}`, { method: 'DELETE' })
    await fetchConfig()
    message.success('密钥已删除')
  } catch (e) {
    message.error('删除失败：' + (e.message || e))
  } finally {
    busyId.value = ''
  }
}

onMounted(fetchConfig)
</script>

<style scoped>
.s3-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

/* ===== 顶部接入信息 ===== */
.s3-hero {
  position: relative;
  padding: 18px 20px;
  border-radius: var(--radius-lg);
  background:
    radial-gradient(120% 160% at 100% 0%, var(--glow-2), transparent 60%),
    var(--grad-brand-soft);
  border: 1px solid var(--border-accent);
  overflow: hidden;
}
.s3-hero::before {
  content: "";
  position: absolute;
  inset: 0 0 auto 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(162, 173, 255, 0.5), transparent);
}
.s3-hero::after {
  content: "";
  position: absolute;
  right: -70px;
  top: -90px;
  width: 240px;
  height: 240px;
  border-radius: 50%;
  background: radial-gradient(circle, var(--glow-1), transparent 68%);
  pointer-events: none;
}
.s3-hero-head {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}
.s3-hero-brand {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-width: 0;
}
.s3-hero-icon {
  width: 44px;
  height: 44px;
  flex-shrink: 0;
  border-radius: 13px;
  display: grid;
  place-items: center;
  color: #fff;
  background: var(--grad-brand);
  box-shadow: 0 10px 22px -12px rgba(47, 125, 246, 0.7), inset 0 1px 0 rgba(255, 255, 255, 0.32);
}
.s3-hero-icon svg { width: 22px; height: 22px; }
.s3-hero-copy { min-width: 0; }
.s3-eyebrow {
  display: inline-flex;
  align-items: center;
  font-size: 11px;
  font-weight: 650;
  letter-spacing: 0.08em;
  color: var(--accent-light);
  margin-bottom: 3px;
}
.s3-hero-copy h2 {
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1.35;
  letter-spacing: -0.01em;
}
.s3-hero-copy p {
  margin: 5px 0 0;
  max-width: 760px;
  font-size: 12.5px;
  color: var(--text-secondary);
  line-height: 1.7;
}

.s3-bucket-bar {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: flex-start;
  gap: 9px;
  margin-top: 14px;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  background: var(--surface-glass);
  border: 1px solid var(--border-subtle);
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
}
.s3-bucket-icon {
  width: 26px;
  height: 26px;
  flex-shrink: 0;
  border-radius: 8px;
  display: grid;
  place-items: center;
  background: var(--accent-bg);
  color: var(--accent-light);
}
.s3-bucket-icon svg { width: 14px; height: 14px; }
.s3-bucket-bar p {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.75;
  color: var(--text-secondary);
}
.s3-bucket-bar b { color: var(--text-primary); font-weight: 600; }
.s3-bucket-bar code,
.s3-meta-tile code {
  font-family: var(--font-mono);
  color: var(--accent-light);
}
.s3-bucket-bar code {
  padding: 1px 6px;
  border-radius: 6px;
  background: var(--accent-bg);
  font-size: 12px;
  font-weight: 600;
}
.bucket-pill {
  margin: 0 3px;
  padding: 1px 8px;
  border-radius: 6px;
  border: 1px solid var(--border-accent);
  background: var(--bg-card);
  color: var(--accent-light);
  font-size: 12px;
  line-height: 1.6;
  cursor: pointer;
  transition: all 0.16s ease;
}
.bucket-pill:hover { background: var(--accent-bg); }
.bucket-admin-note {
  display: block;
  margin-top: 4px;
  color: var(--text-tertiary, var(--text-secondary));
  font-size: 12px;
  line-height: 1.6;
}

.s3-meta-grid {
  position: relative;
  z-index: 1;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
  gap: 10px;
  margin-top: 12px;
}
.s3-meta-tile {
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  box-shadow: var(--shadow-sm);
  min-width: 0;
}
.meta-label {
  font-size: 11.5px;
  color: var(--text-tertiary);
  line-height: 1.4;
}
.meta-value {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.meta-value code {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}
.meta-copy {
  margin-left: auto;
  flex-shrink: 0;
  padding: 3px 9px;
  border-radius: 7px;
  border: 1px solid transparent;
  background: var(--accent-bg);
  color: var(--accent-light);
  font-size: 12px;
  font-weight: 600;
  line-height: 1.5;
  cursor: pointer;
  transition: all 0.16s ease;
}
.meta-copy:hover {
  border-color: var(--border-accent);
  transform: translateY(-1px);
}
.meta-hint {
  font-size: 11.5px;
  color: var(--text-tertiary);
  line-height: 1.5;
}
.meta-hint code {
  font-size: 11.5px;
  font-weight: 500;
  color: var(--accent-light);
  overflow: visible;
}

/* ===== 未开启存储提示 ===== */
.s3-alert {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 11px 14px;
  border-radius: var(--radius-md);
  background: var(--warning-bg);
  border: 1px solid rgba(217, 119, 6, 0.22);
  color: var(--warning);
  font-size: 12.5px;
  line-height: 1.6;
}

/* ===== 卡片通用 ===== */
.s3-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
  overflow: hidden;
}
.s3-card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 18px 12px;
}
.s3-card-title {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  min-width: 0;
}
.s3-card-icon {
  width: 34px;
  height: 34px;
  flex-shrink: 0;
  border-radius: 10px;
  display: grid;
  place-items: center;
  background: var(--accent-bg);
  border: 1px solid var(--border-subtle);
  color: var(--accent-light);
}
.s3-card-icon svg { width: 17px; height: 17px; }
.s3-card-head h3 {
  margin: 0;
  font-size: 14.5px;
  font-weight: 650;
  color: var(--text-primary);
  line-height: 1.4;
}
.s3-card-head p {
  margin: 3px 0 0;
  font-size: 12px;
  color: var(--text-tertiary);
  line-height: 1.65;
}
.s3-card-head .el-button {
  flex-shrink: 0;
  margin-top: 3px;
}

/* ===== 密钥列表 ===== */
.key-empty {
  margin: 2px 18px 16px;
  padding: 24px;
  text-align: center;
  font-size: 13px;
  color: var(--text-tertiary);
  border: 1px dashed var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-elevated);
}
.key-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 2px 18px 14px;
}
.key-item {
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  background: var(--bg-card);
  transition: border-color 0.16s ease, box-shadow 0.16s ease;
}
.key-item.is-active {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-bg);
}
.key-item-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  padding: 10px 14px 0;
}
.key-title { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }
.key-name { font-size: 13.5px; font-weight: 600; color: var(--text-primary); }
.key-time { font-size: 12px; color: var(--text-tertiary); }
.key-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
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
.op-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.op-btn.is-rotate {
  color: var(--accent-light);
  border-color: var(--border-accent);
  background: var(--accent-bg);
}
.op-btn.is-rotate:hover:not(:disabled) {
  background: var(--accent-bg);
  border-color: var(--accent);
}
.op-btn.is-danger {
  color: var(--error);
  border-color: rgba(239, 68, 68, 0.22);
  background: var(--error-bg);
}
.op-btn.is-danger:hover:not(:disabled) {
  border-color: var(--error);
}

.cred-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  padding: 10px 14px 14px;
}
.cred-item {
  padding: 10px 12px;
  border-radius: var(--radius-md);
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
  min-width: 0;
}
.cred-label {
  font-size: 11.5px;
  color: var(--text-tertiary);
  margin-bottom: 6px;
}
.cred-value {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.cred-value code {
  font-family: var(--font-mono);
  font-size: 13px;
  color: var(--text-primary);
  word-break: break-all;
}
.cred-op {
  border: 1px solid var(--border-subtle);
  background: var(--bg-card);
  color: var(--accent-light);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  padding: 3px 9px;
  border-radius: 7px;
  transition: all 0.18s ease;
}
.cred-op:hover {
  background: var(--accent-bg);
  border-color: var(--border-accent);
  transform: translateY(-1px);
}

.s3-tip {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 0 18px 16px;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  background: var(--warning-bg);
  border: 1px solid rgba(217, 119, 6, 0.18);
  color: var(--warning);
  font-size: 12.5px;
  line-height: 1.65;
}
.s3-tip .el-icon { margin-top: 2px; flex-shrink: 0; }

/* ===== 客户端配置 ===== */
.client-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 0 18px 12px;
}
.client-tab {
  padding: 6px 14px;
  border-radius: 999px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  color: var(--text-secondary);
  font-size: 12.5px;
  line-height: 1.4;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.18s ease;
}
.client-tab:hover {
  color: var(--text-primary);
  border-color: var(--border-default);
}
.client-tab.is-active {
  color: #fff;
  border-color: transparent;
  background: var(--grad-brand);
  font-weight: 600;
  box-shadow: 0 8px 18px -10px rgba(47, 125, 246, 0.6);
}
.code-block {
  margin: 0 18px 16px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  overflow: hidden;
}
.code-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 12px;
  font-size: 12px;
  font-weight: 500;
  color: var(--text-secondary);
  border-bottom: 1px solid var(--border-subtle);
}
.code-copy {
  flex-shrink: 0;
  padding: 3px 10px;
  border-radius: 7px;
  border: 1px solid transparent;
  background: var(--accent-bg);
  color: var(--accent-light);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.16s ease;
}
.code-copy:hover {
  border-color: var(--border-accent);
  transform: translateY(-1px);
}
.code-block pre {
  margin: 0;
  padding: 14px 16px;
  overflow-x: auto;
  font-size: 12.5px;
  line-height: 1.8;
  color: var(--text-secondary);
}
.code-block code { font-family: var(--font-mono); }

.guide-card {
  margin: 0 18px 18px;
  padding: 14px 16px;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  background: var(--bg-elevated);
}
.guide-title {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-primary);
}
.guide-title::before {
  content: "";
  width: 3px;
  height: 13px;
  border-radius: 2px;
  background: var(--accent);
}
.guide-list {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 10px;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--text-secondary);
}
.guide-list li {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding-left: 14px;
}
.guide-list li::before {
  content: "";
  position: absolute;
  left: 0;
  top: 8px;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--accent-light);
  opacity: 0.65;
}
.guide-list b { color: var(--text-primary); font-weight: 600; }
.guide-list code {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--accent-light);
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  padding: 1px 6px;
  border-radius: 5px;
}

/* ===== 使用说明 ===== */
.faq-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  padding: 2px 18px 18px;
}
.faq-item {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 14px;
  border-radius: var(--radius-md);
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
}
.faq-icon {
  width: 28px;
  height: 28px;
  flex-shrink: 0;
  border-radius: 9px;
  display: grid;
  place-items: center;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  color: var(--accent-light);
}
.faq-icon svg { width: 15px; height: 15px; }
.faq-item b {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
  line-height: 1.5;
}
.faq-item p {
  margin: 3px 0 0;
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.7;
}

@media (max-width: 900px) {
  .faq-grid { grid-template-columns: 1fr; }
}
@media (max-width: 768px) {
  .s3-hero { padding: 14px; }
  .s3-hero-head { flex-direction: column; }
  .s3-meta-grid { grid-template-columns: 1fr; }
  .cred-grid { grid-template-columns: 1fr; }
  .s3-card-head { flex-wrap: wrap; }
  .s3-card-head .el-select { width: 100% !important; }
}
</style>
