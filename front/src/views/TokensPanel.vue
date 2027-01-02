<template>
  <div class="tokens-panel">
    <!-- 顶部：接入概览 -->
    <section class="tp-hero">
      <div class="tp-hero-head">
        <div class="tp-hero-brand">
          <span class="tp-hero-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 17l6-6-6-6" /><path d="M12 19h8" /></svg>
          </span>
          <div class="tp-hero-copy">
            <span class="tp-eyebrow">开放 API</span>
            <h2>用接口把图片上传到 MiniPic</h2>
            <p>为 PicGo、脚本、CI 流水线等工具创建一把专属钥匙（Token），通过简单的 HTTP 请求上传图片，直接拿到图片外链、Markdown、HTML 与 BBCode。</p>
          </div>
        </div>
        <el-button type="primary" :icon="Plus" @click="openCreate">创建 Token</el-button>
      </div>

      <div class="tp-meta-grid">
        <div class="tp-meta-tile">
          <span class="meta-label">上传接口</span>
          <div class="meta-value">
            <code>{{ origin }}<wbr />/openapi/minipic/<wbr />upload</code>
            <button class="meta-copy" type="button" @click="copyText(`${origin}/openapi/minipic/upload`, '接口地址已复制')">复制</button>
          </div>
        </div>
        <div class="tp-meta-tile">
          <span class="meta-label">身份验证</span>
          <div class="meta-value">
            <code>Authorization: Bearer &lt;Token&gt;</code>
            <button class="meta-copy" type="button" @click="copyText('Authorization: Bearer ', '请求头前缀已复制')">复制</button>
          </div>
        </div>
        <div class="tp-meta-tile">
          <span class="meta-label">上传方式</span>
          <div class="meta-value">
            <code>POST · multipart/form-data</code>
          </div>
          <span class="meta-hint">字段 <code>file</code>（必填）、<code>bucket</code>（可选）</span>
        </div>
      </div>
    </section>

    <!-- 我的 Token -->
    <section class="tp-card">
      <header class="tp-card-head">
        <div class="tp-card-title">
          <span class="tp-card-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="7.5" cy="15.5" r="4.5" /><path d="M10.7 12.3 20 3m-3 3 2.5 2.5M14 9l2 2" /></svg>
          </span>
          <div>
            <h3>我的 API Token</h3>
            <p>Token 只在创建时完整显示一次，请像保管密码一样保存；如果怀疑泄露，随时吊销并重新创建。</p>
          </div>
        </div>
        <el-button size="small" :icon="Refresh" :loading="loading" @click="fetchTokens">刷新</el-button>
      </header>

      <div v-if="loading && !tokens.length" class="tk-empty">正在加载 Token…</div>

      <div v-else-if="!tokens.length" class="tk-empty">
        <span class="tk-empty-icon">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><circle cx="7.5" cy="15.5" r="4.5" /><path d="M10.7 12.3 20 3m-3 3 2.5 2.5M14 9l2 2" /></svg>
        </span>
        <b>还没有 API Token</b>
        <p>创建第一个 Token 后，就可以用下面的示例命令上传图片了。</p>
        <el-button type="primary" :icon="Plus" @click="openCreate">创建第一个 Token</el-button>
      </div>

      <div v-else class="tk-list">
        <div v-for="row in tokens" :key="row.id" class="tk-item" :class="'st-item-' + row.status">
          <div class="tk-item-head">
            <div class="tk-title">
              <span class="tk-title-icon">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="7.5" cy="15.5" r="4.5" /><path d="M10.7 12.3 20 3m-3 3 2.5 2.5M14 9l2 2" /></svg>
              </span>
              <div class="tk-title-text">
                <div class="tk-name-line">
                  <span class="tk-name">{{ row.name }}</span>
                  <span class="status-pill" :class="'st-' + row.status">{{ tokenStatusText(row.status) }}</span>
                </div>
                <span class="tk-sub">
                  创建人 {{ row.created_by || '未知' }}
                  <template v-if="row.created_at"> · 创建于 {{ formatDate(row.created_at) }}</template>
                </span>
              </div>
            </div>
            <div class="tk-actions">
              <template v-if="row.status === 'active'">
                <button type="button" class="op-btn is-edit" title="编辑 Token" @click="openEdit(row)">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9" /><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4Z" /></svg>
                  <span>编辑</span>
                </button>
                <button type="button" class="op-btn is-danger" title="吊销 Token" @click="revoke(row)">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9" /><path d="M5.6 5.6l12.8 12.8" /></svg>
                  <span>吊销</span>
                </button>
              </template>
              <button v-else type="button" class="op-btn is-danger" title="删除记录" @click="remove(row)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18" /><path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2" /><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" /></svg>
                <span>删除</span>
              </button>
            </div>
          </div>

          <div class="tk-fields">
            <div class="tk-field">
              <span class="tk-field-label">Token 前缀</span>
              <code class="tk-prefix">{{ row.prefix }}••••••••</code>
            </div>
            <div class="tk-field">
              <span class="tk-field-label">可用权限</span>
              <div class="tk-scopes">
                <span v-for="s in row.scopes" :key="s" class="scope-tag" :class="'sc-' + s">{{ scopeLabel(s) }}</span>
              </div>
            </div>
            <div class="tk-field">
              <span class="tk-field-label">最近使用</span>
              <span class="tk-field-value">{{ row.last_used_at ? formatDate(row.last_used_at) : '尚未使用过' }}</span>
            </div>
            <div class="tk-field">
              <span class="tk-field-label">有效期</span>
              <span class="tk-field-value">{{ row.expires_at ? '至 ' + formatDate(row.expires_at) : '永久有效' }}</span>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- 快速接入 -->
    <section class="tp-card">
      <header class="tp-card-head">
        <div class="tp-card-title">
          <span class="tp-card-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M13 2 3 14h8l-1 8 10-12h-8l1-8z" /></svg>
          </span>
          <div>
            <h3>快速接入</h3>
            <p>三步就能把图片传上来：创建 Token → 复制命令发起请求 → 使用返回的链接</p>
          </div>
        </div>
      </header>

      <div class="steps">
        <div class="step">
          <span class="step-no">1</span>
          <div>
            <b>创建 Token</b>
            <p>点击右上角「创建 Token」，按用途起个名字并勾选需要的权限。</p>
          </div>
        </div>
        <div class="step">
          <span class="step-no">2</span>
          <div>
            <b>发起上传</b>
            <p>把下面示例中的 <code>&lt;你的 Token&gt;</code> 换成刚创建的 Token，运行即可上传图片。</p>
          </div>
        </div>
        <div class="step">
          <span class="step-no">3</span>
          <div>
            <b>使用返回的链接</b>
            <p>返回结果里已经带好图片外链和 Markdown、HTML、BBCode，直接贴到文章里就行。</p>
          </div>
        </div>
      </div>

      <div class="example-tabs">
        <button
          v-for="t in EXAMPLE_TABS"
          :key="t.key"
          type="button"
          class="example-tab"
          :class="{ 'is-active': activeExample === t.key }"
          @click="activeExample = t.key"
        >{{ t.label }}</button>
      </div>
      <div class="code-block">
        <div class="code-head">
          <span>{{ currentExample.title }}</span>
          <button class="code-copy" type="button" @click="copyText(currentExample.code, currentExample.copied)">复制</button>
        </div>
        <pre><code>{{ currentExample.code }}</code></pre>
      </div>
    </section>

    <!-- 接口说明 -->
    <section class="tp-card">
      <header class="tp-card-head">
        <div class="tp-card-title">
          <span class="tp-card-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 5h16M4 12h16M4 19h10" /></svg>
          </span>
          <div>
            <h3>接口说明</h3>
            <p>所有接口都返回 JSON：成功时 <code>code</code> 为 0，失败时返回 <code>detail</code> 说明原因</p>
          </div>
        </div>
        <a class="tp-doc-link" href="/docs" target="_blank" rel="noopener">查看完整接口文档 →</a>
      </header>

      <div class="api-list">
        <div class="api-item">
          <div class="api-line">
            <span class="method post">POST</span>
            <code class="api-path">/openapi/minipic/upload</code>
            <span class="scope-tag sc-upload">上传文件</span>
          </div>
          <p>上传一张图片，返回完整图片外链（<code>{域名}/proxy/plain/{bucket}/{path}</code>）以及 Markdown、HTML、BBCode 三种写法。可通过 <code>bucket</code> 指定存储桶，不传则保存到默认桶。</p>
        </div>
        <div class="api-item">
          <div class="api-line">
            <span class="method get">GET</span>
            <code class="api-path">/openapi/minipic/files</code>
            <span class="scope-tag sc-read">读取文件</span>
          </div>
          <p>分页查看已上传的图片，支持按存储桶筛选或用关键字搜索。</p>
        </div>
        <div class="api-item">
          <div class="api-line">
            <span class="method del">DELETE</span>
            <code class="api-path">/openapi/minipic/files/{id}</code>
            <span class="scope-tag sc-delete">删除文件</span>
          </div>
          <p>把图片移入回收站，之后仍可以在「回收站」里恢复。</p>
        </div>
        <div class="api-item">
          <div class="api-line">
            <span class="method get">GET</span>
            <code class="api-path">/openapi/minipic/me</code>
            <span class="scope-tag sc-any">任意 Token</span>
          </div>
          <p>检查 Token 是否有效，并查看它的名称、权限和所属账号。</p>
        </div>
      </div>
    </section>

    <!-- 使用说明 -->
    <section class="tp-card">
      <header class="tp-card-head">
        <div class="tp-card-title">
          <span class="tp-card-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9" /><path d="M12 11v5" /><circle cx="12" cy="7.8" r="0.9" fill="currentColor" stroke="none" /></svg>
          </span>
          <div>
            <h3>使用说明</h3>
            <p>关于 Token 保管、权限选择和常见报错的小提示</p>
          </div>
        </div>
      </header>
      <div class="faq-grid">
        <div class="faq-item">
          <span class="faq-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="10" width="16" height="10" rx="2" /><path d="M8 10V7a4 4 0 0 1 8 0v3" /></svg>
          </span>
          <div>
            <b>Token 要妥善保管</b>
            <p>完整 Token 只在创建时显示一次，平台不会保存明文。请不要把它写进公开的代码仓库或截图里；一旦泄露，立即吊销并重新创建。</p>
          </div>
        </div>
        <div class="faq-item">
          <span class="faq-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l7 4v5c0 4.5-3 8-7 9-4-1-7-4.5-7-9V7l7-4z" /><path d="M9 12l2 2 4-4" /></svg>
          </span>
          <div>
            <b>权限按需勾选</b>
            <p>只给工具真正需要的权限：图床客户端只需「上传文件」，需要脚本批量管理图片时再勾选「读取文件」「删除文件」。</p>
          </div>
        </div>
        <div class="faq-item">
          <span class="faq-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12" /><path d="M7 10l5 5 5-5" /><path d="M4 19h16" /></svg>
          </span>
          <div>
            <b>图片存在哪里</b>
            <p>通过接口上传的图片和网页上传一样，计入你的个人存储空间，保存在你的默认存储桶里，也可以在「我的图库」中查看和管理。</p>
          </div>
        </div>
        <div class="faq-item">
          <span class="faq-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9" /><path d="M12 8v5" /><circle cx="12" cy="16.2" r="0.9" fill="currentColor" stroke="none" /></svg>
          </span>
          <div>
            <b>遇到报错怎么办</b>
            <p><code>401</code> Token 无效或已过期；<code>403</code> 缺少对应权限；<code>413</code> 文件超过大小限制；<code>404</code> 图片不存在或不属于你。</p>
          </div>
        </div>
        <div class="faq-item">
          <span class="faq-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13a5 5 0 0 0 7.07 0l2.12-2.12a5 5 0 0 0-7.07-7.07L11 4.93" /><path d="M14 11a5 5 0 0 0-7.07 0L4.81 13.12a5 5 0 0 0 7.07 7.07L13 19.07" /></svg>
          </span>
          <div>
            <b>图片外链与短链</b>
            <p>上传成功后返回的外链无需登录即可访问，也可以到「我的图库」为图片生成短链或复制不同尺寸的地址。</p>
          </div>
        </div>
        <div class="faq-item">
          <span class="faq-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M18 10h-1.26A8 8 0 1 0 9 20h9a5 5 0 0 0 0-10z" /></svg>
          </span>
          <div>
            <b>想用 PicGo 等 S3 客户端？</b>
            <p>如果软件支持 S3 协议（如 PicGo、rclone、AWS CLI），可以直接在左侧「S3 接入」里创建密钥，不必使用接口上传。</p>
          </div>
        </div>
      </div>
    </section>

    <!-- 创建 / 编辑 Token -->
    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑 Token' : '创建 API Token'" width="520px" :close-on-click-modal="false">
      <el-form label-position="top" @submit.prevent>
        <el-form-item label="名称" required>
          <el-input v-model="form.name" placeholder="如：PicGo 图床、博客 CI" maxlength="64" />
        </el-form-item>
        <el-form-item label="用途模板">
          <div class="preset-row">
            <button
              v-for="p in SCOPE_PRESETS"
              :key="p.key"
              type="button"
              class="preset-pill"
              :class="{ 'is-active': isPresetActive(p) }"
              :title="p.desc"
              @click="form.scopes = [...p.scopes]"
            >{{ p.label }}</button>
          </div>
          <div class="form-hint">选择常用组合，也可以在下方的权限里自行调整。</div>
        </el-form-item>
        <el-form-item label="权限范围">
          <el-checkbox-group v-model="form.scopes" class="scope-checks">
            <el-checkbox value="upload">上传文件（upload）</el-checkbox>
            <el-checkbox value="read">读取文件（read）</el-checkbox>
            <el-checkbox value="delete">删除文件（delete）</el-checkbox>
          </el-checkbox-group>
          <div class="form-hint">遵循最小权限原则：只给程序需要的权限，例如图床客户端只需「上传文件」</div>
        </el-form-item>
        <el-form-item v-if="!editingId" label="有效期">
          <el-select v-model="form.expires_in_days" class="w-full">
            <el-option :value="0" label="永久有效" />
            <el-option :value="30" label="30 天" />
            <el-option :value="90" label="90 天" />
            <el-option :value="365" label="365 天" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitForm">{{ editingId ? '保存' : '创建' }}</el-button>
      </template>
    </el-dialog>

    <!-- 新 Token 展示（仅一次） -->
    <el-dialog v-model="createdVisible" title="Token 创建成功" width="580px" :close-on-click-modal="false">
      <div class="created-tip">
        <el-icon><WarningFilled /></el-icon>
        <span>请立即复制并妥善保存。关闭本窗口后将无法再次查看完整 Token。</span>
      </div>
      <div class="created-token">
        <code>{{ createdToken }}</code>
        <el-button type="primary" size="small" @click="copyText(createdToken, 'Token 已复制')">复制 Token</el-button>
      </div>
      <div class="created-next">
        <div class="created-next-title">接下来可以</div>
        <div class="created-next-item">
          <span class="created-next-step">1</span>
          <div>
            <b>验证 Token 是否可用</b>
            <div class="created-cmd">
              <code>curl -H "Authorization: Bearer &lt;Token&gt;" {{ origin }}/openapi/minipic/me</code>
              <button class="code-copy" type="button" @click="copyText(`curl -H &quot;Authorization: Bearer ${createdToken}&quot; ${origin}/openapi/minipic/me`, '验证命令已复制')">复制</button>
            </div>
          </div>
        </div>
        <div class="created-next-item">
          <span class="created-next-step">2</span>
          <div>
            <b>上传第一张图片</b>
            <div class="created-cmd">
              <code>curl -X POST "{{ origin }}/openapi/minipic/upload" -H "Authorization: Bearer &lt;Token&gt;" -F "file=@./image.png"</code>
              <button class="code-copy" type="button" @click="copyText(`curl -X POST &quot;${origin}/openapi/minipic/upload&quot; -H &quot;Authorization: Bearer ${createdToken}&quot; -F &quot;file=@./image.png&quot;`, '上传命令已复制')">复制</button>
            </div>
          </div>
        </div>
      </div>
      <template #footer>
        <el-button type="primary" @click="createdVisible = false">我已保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { Plus, Refresh, WarningFilled } from '@element-plus/icons-vue'
import { apiFetch } from '../utils/api'
import { message } from '../utils/message'
import { copyText } from '../utils/clipboard'
import { formatDate } from '../utils/file'
import { getServerOrigin } from '../utils/desktop'

const origin = getServerOrigin()
const loading = ref(false)
const tokens = ref([])

const dialogVisible = ref(false)
const editingId = ref('')
const saving = ref(false)
const form = reactive({ name: '', scopes: ['upload'], expires_in_days: 0 })

const createdVisible = ref(false)
const createdToken = ref('')

const activeExample = ref('curl')

const SCOPE_LABELS = { upload: '上传', read: '读取', delete: '删除' }
const scopeLabel = (s) => SCOPE_LABELS[s] || s
const STATUS_TEXT = { active: '生效中', revoked: '已吊销', expired: '已过期' }
const tokenStatusText = (s) => STATUS_TEXT[s] || s

const SCOPE_PRESETS = [
  { key: 'upload', label: '图床上传', desc: '只允许上传图片，适合 PicGo、博客发布脚本', scopes: ['upload'] },
  { key: 'manage', label: '上传 + 查看', desc: '上传图片并查看已上传列表', scopes: ['upload', 'read'] },
  { key: 'all', label: '全部权限', desc: '上传、查看、删除都允许', scopes: ['upload', 'read', 'delete'] },
]
const isPresetActive = (p) => {
  if (form.scopes.length !== p.scopes.length) return false
  return p.scopes.every((s) => form.scopes.includes(s))
}

const EXAMPLE_TABS = [
  { key: 'curl', label: 'cURL' },
  { key: 'python', label: 'Python' },
  { key: 'node', label: 'Node.js' },
  { key: 'response', label: '返回示例' },
]

const examples = computed(() => [
  {
    key: 'curl',
    title: '上传示例（cURL）',
    copied: '已复制 cURL 命令',
    code: `curl -X POST "${origin}/openapi/minipic/upload" \\
  -H "Authorization: Bearer <你的 Token>" \\
  -F "file=@./image.png" \\
  -F "bucket=img"`,
  },
  {
    key: 'python',
    title: '上传示例（Python）',
    copied: '已复制 Python 代码',
    code: `import requests

resp = requests.post(
    "${origin}/openapi/minipic/upload",
    headers={"Authorization": "Bearer <你的 Token>"},
    files={"file": open("image.png", "rb")},
    data={"bucket": "img"},
    timeout=60,
)
data = resp.json()["data"]
print(data["url"])
print(data["markdown"])`,
  },
  {
    key: 'node',
    title: '上传示例（Node.js 18+）',
    copied: '已复制 Node.js 代码',
    code: `import { readFile } from "node:fs/promises";

const form = new FormData();
form.append("file", new Blob([await readFile("./image.png")]), "image.png");
form.append("bucket", "img");

const resp = await fetch("${origin}/openapi/minipic/upload", {
  method: "POST",
  headers: { Authorization: "Bearer <你的 Token>" },
  body: form,
});
const { data } = await resp.json();
console.log(data.url, data.markdown);`,
  },
  {
    key: 'response',
    title: '返回示例',
    copied: '已复制返回示例',
    code: `{
  "code": 0,
  "message": "ok",
  "data": {
    "id": "395539653475696640",
    "url": "https://img.example.com/proxy/plain/img/2026/20261227.png",
    "markdown": "![image.png](https://img.example.com/proxy/plain/img/2026/20261227.png)",
    "html": "<img src=\\"https://img.example.com/proxy/plain/img/2026/20261227.png\\" alt=\\"image.png\\">",
    "bbcode": "[img]https://img.example.com/proxy/plain/img/2026/20261227.png[/img]",
    "bucket": "img",
    "size": 102400,
    "duplicate": false
  }
}`,
  },
])

const currentExample = computed(
  () => examples.value.find((e) => e.key === activeExample.value) || examples.value[0]
)

async function fetchTokens() {
  loading.value = true
  try {
    tokens.value = await apiFetch('/api/tokens')
  } catch (e) {
    message.error('加载 Token 列表失败：' + (e.message || e))
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editingId.value = ''
  form.name = ''
  form.scopes = ['upload']
  form.expires_in_days = 0
  dialogVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  form.name = row.name
  form.scopes = [...row.scopes]
  form.expires_in_days = 0
  dialogVisible.value = true
}

async function submitForm() {
  if (!form.name.trim()) {
    message.warning('请输入 Token 名称')
    return
  }
  if (form.scopes.length === 0) {
    message.warning('请至少选择一项权限')
    return
  }
  saving.value = true
  try {
    if (editingId.value) {
      await apiFetch('/api/tokens/' + editingId.value, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: form.name.trim(), scopes: form.scopes }),
      })
      message.success('Token 已更新')
    } else {
      const body = { name: form.name.trim(), scopes: form.scopes }
      if (form.expires_in_days) body.expires_in_days = form.expires_in_days
      const data = await apiFetch('/api/tokens', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      createdToken.value = data.token
      createdVisible.value = true
    }
    dialogVisible.value = false
    fetchTokens()
  } catch (e) {
    message.error('保存失败：' + (e.message || e))
  } finally {
    saving.value = false
  }
}

async function revoke(row) {
  try {
    await ElMessageBox.confirm(
      `吊销后使用该 Token 的程序将立即无法调用 API，确定吊销「${row.name}」吗？`,
      '吊销 Token',
      { confirmButtonText: '吊销', cancelButtonText: '取消', type: 'warning' }
    )
    await apiFetch(`/api/tokens/${row.id}/revoke`, { method: 'POST' })
    message.success('Token 已吊销')
    fetchTokens()
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') message.error('吊销失败：' + (e.message || e))
  }
}

async function remove(row) {
  try {
    await ElMessageBox.confirm(`确定删除已吊销的 Token「${row.name}」记录吗？`, '删除 Token', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await apiFetch('/api/tokens/' + row.id, { method: 'DELETE' })
    message.success('已删除')
    fetchTokens()
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') message.error('删除失败：' + (e.message || e))
  }
}

onMounted(fetchTokens)
</script>

<style scoped>
.tokens-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

/* ===== 顶部概览 ===== */
.tp-hero {
  position: relative;
  padding: 18px 20px;
  border-radius: var(--radius-lg);
  background:
    radial-gradient(120% 160% at 100% 0%, var(--glow-2), transparent 60%),
    var(--grad-brand-soft);
  border: 1px solid var(--border-accent);
  overflow: hidden;
}
.tp-hero::before {
  content: "";
  position: absolute;
  inset: 0 0 auto 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(162, 173, 255, 0.5), transparent);
}
.tp-hero::after {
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
.tp-hero-head {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}
.tp-hero-brand {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-width: 0;
}
.tp-hero-icon {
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
.tp-hero-icon svg { width: 22px; height: 22px; }
.tp-hero-copy { min-width: 0; }
.tp-eyebrow {
  display: inline-flex;
  align-items: center;
  font-size: 11px;
  font-weight: 650;
  letter-spacing: 0.08em;
  color: var(--accent-light);
  margin-bottom: 3px;
}
.tp-hero-copy h2 {
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1.35;
  letter-spacing: -0.01em;
}
.tp-hero-copy p {
  margin: 5px 0 0;
  max-width: 760px;
  font-size: 12.5px;
  color: var(--text-secondary);
  line-height: 1.7;
}

.tp-meta-grid {
  position: relative;
  z-index: 1;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 10px;
  margin-top: 14px;
}
.tp-meta-tile {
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
  align-items: flex-start;
  gap: 8px;
  min-width: 0;
}
.meta-value code {
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 600;
  color: var(--text-primary);
  line-height: 1.55;
  white-space: normal;
  overflow-wrap: break-word;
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
  font-family: var(--font-mono);
  font-size: 11.5px;
  font-weight: 500;
  color: var(--accent-light);
}

/* ===== 卡片通用 ===== */
.tp-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
  overflow: hidden;
}
.tp-card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 18px 12px;
}
.tp-card-title {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  min-width: 0;
}
.tp-card-icon {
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
.tp-card-icon svg { width: 17px; height: 17px; }
.tp-card-head h3 {
  margin: 0;
  font-size: 14.5px;
  font-weight: 650;
  color: var(--text-primary);
  line-height: 1.4;
}
.tp-card-head p {
  margin: 3px 0 0;
  font-size: 12px;
  color: var(--text-tertiary);
  line-height: 1.65;
}
.tp-card-head p code,
.tp-doc-link {
  font-family: var(--font-mono);
}
.tp-card-head p code {
  font-size: 11.5px;
  color: var(--accent-light);
  padding: 1px 5px;
  border-radius: 5px;
  background: var(--accent-bg);
}
.tp-card-head .el-button {
  flex-shrink: 0;
  margin-top: 3px;
}
.tp-doc-link {
  flex-shrink: 0;
  margin-top: 3px;
  font-family: inherit;
  font-size: 13px;
  font-weight: 600;
  color: var(--accent-light);
  text-decoration: none;
  white-space: nowrap;
}
.tp-doc-link:hover { text-decoration: underline; }

/* ===== Token 列表 ===== */
.tk-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  margin: 2px 18px 18px;
  padding: 28px 20px;
  text-align: center;
  border: 1px dashed var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-elevated);
  font-size: 13px;
  color: var(--text-tertiary);
}
.tk-empty-icon {
  width: 46px;
  height: 46px;
  border-radius: 14px;
  display: grid;
  place-items: center;
  margin-bottom: 4px;
  background: var(--accent-bg);
  color: var(--accent-light);
}
.tk-empty-icon svg { width: 22px; height: 22px; }
.tk-empty b { font-size: 14px; font-weight: 600; color: var(--text-primary); }
.tk-empty p { margin: 0 0 8px; font-size: 12.5px; }

.tk-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 2px 18px 16px;
}
.tk-item {
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  background: var(--bg-card);
  transition: border-color 0.16s ease, box-shadow 0.16s ease;
}
.tk-item:hover {
  border-color: var(--border-accent);
  box-shadow: 0 10px 24px -18px rgba(47, 125, 246, 0.5);
}
.tk-item.st-item-revoked,
.tk-item.st-item-expired { background: var(--bg-elevated); }
.tk-item-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  padding: 10px 14px 0;
}
.tk-title {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.tk-title-icon {
  width: 32px;
  height: 32px;
  flex-shrink: 0;
  border-radius: 10px;
  display: grid;
  place-items: center;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
  color: var(--accent-light);
}
.tk-title-icon svg { width: 15px; height: 15px; }
.tk-title-text { min-width: 0; }
.tk-name-line {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.tk-name {
  font-size: 13.5px;
  font-weight: 600;
  color: var(--text-primary);
  line-height: 1.4;
}
.tk-sub {
  display: block;
  margin-top: 2px;
  font-size: 11.5px;
  color: var(--text-tertiary);
  line-height: 1.5;
}
.tk-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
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
.op-btn:hover {
  transform: translateY(-1px);
  box-shadow: 0 6px 14px -8px rgba(15, 23, 42, 0.28);
}
.op-btn.is-edit {
  color: var(--accent-light);
  border-color: var(--border-accent);
  background: var(--accent-bg);
}
.op-btn.is-edit:hover { border-color: var(--accent); }
.op-btn.is-danger {
  color: var(--error);
  border-color: rgba(239, 68, 68, 0.22);
  background: var(--error-bg);
}
.op-btn.is-danger:hover { border-color: var(--error); }

.tk-fields {
  display: grid;
  grid-template-columns: minmax(150px, 0.9fr) minmax(160px, 1fr) minmax(140px, 1fr) minmax(140px, 1fr);
  gap: 10px;
  padding: 10px 14px 14px;
}
.tk-field {
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding: 9px 11px;
  border-radius: var(--radius-md);
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
  min-width: 0;
}
.tk-field-label {
  font-size: 11.5px;
  color: var(--text-tertiary);
  line-height: 1.4;
}
.tk-field-value {
  font-size: 12.5px;
  color: var(--text-secondary);
  line-height: 1.6;
  word-break: break-word;
}
.tk-prefix {
  align-self: flex-start;
  font-family: var(--font-mono);
  font-size: 12px;
  padding: 3px 8px;
  border-radius: 6px;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  color: var(--text-secondary);
  line-height: 1.5;
}
.tk-scopes { display: flex; flex-wrap: wrap; gap: 5px; }
.scope-tag {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 99px;
  font-size: 11.5px;
  font-weight: 600;
  white-space: nowrap;
  line-height: 1.6;
}
.sc-upload { color: #10b981; background: rgba(16, 185, 129, 0.12); }
.sc-read { color: #3b82f6; background: rgba(59, 130, 246, 0.12); }
.sc-delete { color: #ef4444; background: rgba(239, 68, 68, 0.12); }
.sc-any { color: var(--text-secondary); background: var(--bg-hover); }

.status-pill {
  display: inline-block;
  padding: 2px 9px;
  border-radius: 99px;
  font-size: 11.5px;
  font-weight: 600;
  white-space: nowrap;
  line-height: 1.6;
}
.st-active { color: #10b981; background: rgba(16, 185, 129, 0.12); }
.st-revoked { color: var(--text-tertiary); background: var(--bg-hover); }
.st-expired { color: #f59e0b; background: rgba(245, 158, 11, 0.12); }

/* ===== 快速接入 ===== */
.steps {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  padding: 2px 18px 14px;
}
.step {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 14px;
  border-radius: var(--radius-md);
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
}
.step-no {
  width: 24px;
  height: 24px;
  flex-shrink: 0;
  border-radius: 50%;
  display: grid;
  place-items: center;
  font-size: 12px;
  font-weight: 700;
  color: #fff;
  background: var(--grad-brand);
  box-shadow: 0 6px 14px -8px rgba(47, 125, 246, 0.7);
}
.step b {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
  line-height: 1.5;
}
.step p {
  margin: 3px 0 0;
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.7;
}
.step p code {
  font-family: var(--font-mono);
  font-size: 11.5px;
  color: var(--accent-light);
  padding: 1px 5px;
  border-radius: 5px;
  background: var(--accent-bg);
}

.example-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 0 18px 12px;
}
.example-tab {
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
.example-tab:hover {
  color: var(--text-primary);
  border-color: var(--border-default);
}
.example-tab.is-active {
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

/* ===== 接口说明 ===== */
.api-list {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  padding: 2px 18px 18px;
}
.api-item {
  padding: 12px 14px;
  border-radius: var(--radius-md);
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
  min-width: 0;
}
.api-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 6px;
}
.method {
  display: inline-block;
  min-width: 48px;
  padding: 2px 7px;
  border-radius: 6px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 700;
  text-align: center;
  letter-spacing: 0.03em;
}
.method.post { color: #10b981; background: rgba(16, 185, 129, 0.12); }
.method.get { color: #3b82f6; background: rgba(59, 130, 246, 0.12); }
.method.del { color: #ef4444; background: rgba(239, 68, 68, 0.12); }
.api-path {
  font-family: var(--font-mono);
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-primary);
}
.api-item p {
  margin: 0;
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.7;
}
.api-item p code {
  font-family: var(--font-mono);
  font-size: 11.5px;
  color: var(--accent-light);
  padding: 1px 5px;
  border-radius: 5px;
  background: var(--bg-card);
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
.faq-item p code {
  font-family: var(--font-mono);
  font-size: 11.5px;
  color: var(--accent-light);
  padding: 1px 5px;
  border-radius: 5px;
  background: var(--bg-card);
}

/* ===== 弹窗 ===== */
.w-full { width: 100%; }
.preset-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  width: 100%;
}
.preset-pill {
  padding: 6px 14px;
  border-radius: 999px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  color: var(--text-secondary);
  font-size: 12.5px;
  line-height: 1.4;
  cursor: pointer;
  transition: all 0.16s ease;
}
.preset-pill:hover {
  color: var(--text-primary);
  border-color: var(--border-default);
}
.preset-pill.is-active {
  color: var(--accent-light);
  border-color: var(--accent);
  background: var(--accent-bg);
  font-weight: 600;
}
.scope-checks { display: flex; flex-direction: column; gap: 2px; }
.form-hint { font-size: 12px; color: var(--text-tertiary); margin-top: 4px; line-height: 1.6; }

.created-tip {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  background: var(--warning-bg);
  color: var(--warning);
  font-size: 13px;
  line-height: 1.6;
  margin-bottom: 14px;
}
.created-token {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px;
  border-radius: var(--radius-md);
  background: var(--bg-elevated);
  border: 1px solid var(--border-accent);
  margin-bottom: 14px;
}
.created-token code {
  flex: 1;
  font-family: var(--font-mono);
  font-size: 13px;
  color: var(--text-primary);
  word-break: break-all;
}
.created-next {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px;
  border-radius: var(--radius-md);
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
}
.created-next-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-primary);
}
.created-next-title::before {
  content: "";
  width: 3px;
  height: 13px;
  border-radius: 2px;
  background: var(--accent);
}
.created-next-item {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}
.created-next-step {
  width: 20px;
  height: 20px;
  flex-shrink: 0;
  margin-top: 1px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  font-size: 11px;
  font-weight: 700;
  color: var(--accent-light);
  background: var(--accent-bg);
  border: 1px solid var(--border-accent);
}
.created-next-item > div { min-width: 0; flex: 1; }
.created-next-item b {
  display: block;
  margin-bottom: 6px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-primary);
}
.created-cmd {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border-radius: var(--radius-sm);
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
}
.created-cmd code {
  flex: 1;
  min-width: 0;
  font-family: var(--font-mono);
  font-size: 11.5px;
  line-height: 1.6;
  color: var(--text-secondary);
  word-break: break-all;
}

@media (max-width: 1000px) {
  .tk-fields { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 900px) {
  .steps { grid-template-columns: 1fr; }
  .api-list { grid-template-columns: 1fr; }
  .faq-grid { grid-template-columns: 1fr; }
}
@media (max-width: 768px) {
  .tp-hero { padding: 14px; }
  .tp-hero-head { flex-direction: column; }
  .tp-meta-grid { grid-template-columns: 1fr; }
  .tk-fields { grid-template-columns: 1fr; }
  .tp-card-head { flex-wrap: wrap; }
}
</style>
