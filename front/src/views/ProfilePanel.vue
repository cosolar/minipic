<template>
  <div class="profile-page">
    <div class="profile-grid">
      <!-- 左侧：头像与身份信息 -->
      <section class="profile-card identity-card">
        <div class="avatar-stage">
          <div class="avatar-preview" :class="{ 'has-img': !!form.avatar }">
            <img v-if="form.avatar" :src="form.avatar" alt="头像预览" />
            <span v-else>{{ initial }}</span>
            <button class="avatar-mask" type="button" title="更换头像" @click="pickAvatar">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z" /><circle cx="12" cy="13" r="4" /></svg>
              <span>更换</span>
            </button>
          </div>
          <div class="avatar-actions">
            <button class="btn-chip is-primary" type="button" @click="pickAvatar">上传头像</button>
            <button v-if="form.avatar" class="btn-chip" type="button" @click="form.avatar = ''">移除</button>
          </div>
          <input ref="fileInput" type="file" accept="image/png,image/jpeg,image/webp,image/gif" class="hidden-input" @change="onAvatarFile" />
          <p class="avatar-tip">支持 JPG / PNG / WebP，自动裁剪为正方形并压缩，保存后生效</p>
        </div>

        <div class="identity-main">
          <h2 class="identity-name">
            {{ form.nickname || profile.username || '未命名用户' }}
            <span class="role-badge" :class="{ 'is-admin': profile.role === 'admin' }">{{ roleLabel }}</span>
          </h2>
          <p class="identity-account">@{{ profile.username || '-' }}</p>
          <p class="identity-bio" :class="{ 'is-empty': !form.bio }">{{ form.bio || '这个人很懒，还没有填写个人简介' }}</p>
        </div>

        <div class="meta-list">
          <div class="meta-row">
            <span class="meta-label">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2" /><line x1="16" y1="2" x2="16" y2="6" /><line x1="8" y1="2" x2="8" y2="6" /><line x1="3" y1="10" x2="21" y2="10" /></svg>
              注册时间
            </span>
            <span class="meta-value">{{ profile.created_at ? formatDate(profile.created_at) : '—' }}</span>
          </div>
          <div class="meta-row">
            <span class="meta-label">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10" /><polyline points="12 6 12 12 16 14" /></svg>
              最近登录
            </span>
            <span class="meta-value">{{ profile.last_login_at ? formatDate(profile.last_login_at) : '—' }}</span>
          </div>
          <div class="meta-row">
            <span class="meta-label">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z" /><polyline points="22,6 12,13 2,6" /></svg>
              绑定邮箱
            </span>
            <span class="meta-value" :title="profile.email || ''">{{ profile.email || '未绑定' }}</span>
          </div>
        </div>
      </section>

      <!-- 右侧：基本资料表单 -->
      <section class="profile-card form-card">
        <header class="card-head">
          <div>
            <h3>基本资料</h3>
            <p>修改后将同步更新到顶部账号展示</p>
          </div>
        </header>

        <el-form :model="form" label-position="top" class="profile-form" @submit.prevent>
          <div class="form-grid">
            <el-form-item label="用户名（登录账号）">
              <el-input v-model="form.username" placeholder="请输入用户名" maxlength="32" show-word-limit />
            </el-form-item>
            <el-form-item label="昵称">
              <el-input v-model="form.nickname" placeholder="展示给其他人的名字（可选）" maxlength="64" show-word-limit />
            </el-form-item>
          </div>
          <el-form-item label="邮箱">
            <div class="email-row">
              <el-input :model-value="profile.email || ''" :placeholder="profile.email ? '' : '未绑定邮箱'" disabled />
              <button
                class="btn-chip email-action"
                type="button"
                :disabled="!emailServiceEnabled"
                :title="emailServiceEnabled ? '' : '站点暂未开启邮件服务'"
                @click="openEmailDialog"
              >
                {{ profile.email ? '更换邮箱' : '绑定邮箱' }}
              </button>
            </div>
            <div class="field-hint">
              <template v-if="!emailServiceEnabled">站点暂未开启邮件服务，暂时无法绑定或更换邮箱，请联系管理员</template>
              <template v-else-if="profile.email">更换邮箱需先通过当前邮箱验证码验证，再验证新邮箱后生效</template>
              <template v-else>填写新邮箱并完成邮箱验证码验证后生效</template>
            </div>
          </el-form-item>
          <el-form-item label="个人简介">
            <el-input
              v-model="form.bio"
              type="textarea"
              :rows="3"
              maxlength="120"
              show-word-limit
              resize="none"
              placeholder="简单介绍一下自己吧，例如：专注收集矢量插画与设计素材"
            />
          </el-form-item>
          <div class="form-actions">
            <button class="btn-chip" type="button" :disabled="!dirty || saving" @click="resetForm">重置</button>
            <button class="btn-chip is-primary is-save" type="button" :disabled="!dirty || saving" @click="saveProfile">
              <svg v-if="!saving" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z" /><polyline points="17 21 17 13 7 13 7 21" /><polyline points="7 3 7 8 15 8" /></svg>
              <span>{{ saving ? '保存中...' : '保存修改' }}</span>
            </button>
          </div>
        </el-form>
      </section>
    </div>

    <!-- 更换 / 绑定邮箱弹窗 -->
    <el-dialog
      v-model="emailDialogVisible"
      :title="hasBoundEmail ? '更换邮箱' : '绑定邮箱'"
      width="460px"
      :close-on-click-modal="false"
      class="email-dialog"
      @closed="resetEmailDialog"
    >
      <div v-if="hasBoundEmail" class="email-steps">
        <div class="step-pill" :class="{ 'is-active': emailStep === 1, 'is-done': emailStep > 1 }">
          <span class="step-num">1</span>验证当前邮箱
        </div>
        <span class="step-line" :class="{ 'is-done': emailStep > 1 }"></span>
        <div class="step-pill" :class="{ 'is-active': emailStep === 2 }">
          <span class="step-num">2</span>绑定新邮箱
        </div>
      </div>

      <!-- 第一步：验证当前已绑定邮箱 -->
      <div v-if="hasBoundEmail && emailStep === 1" class="email-step-body">
        <p class="email-tip">
          为保障账号安全，更换邮箱前需先验证当前绑定的邮箱
          <strong>{{ profile.email }}</strong>，验证码将发送至该邮箱。
        </p>
        <label class="email-label">当前邮箱验证码</label>
        <div class="code-row">
          <el-input
            v-model="emailForm.oldCode"
            maxlength="6"
            placeholder="请输入 6 位验证码"
            @keyup.enter="verifyOldEmail"
          />
          <button
            class="btn-chip code-btn"
            type="button"
            :disabled="sendingOld || oldCountdown > 0"
            @click="sendEmailCode('old')"
          >
            {{ oldCountdown > 0 ? `${oldCountdown}s 后重发` : sendingOld ? '发送中...' : '发送验证码' }}
          </button>
        </div>
        <div class="email-dialog-actions">
          <button class="btn-chip" type="button" @click="emailDialogVisible = false">取消</button>
          <button
            class="btn-chip is-primary"
            type="button"
            :disabled="emailForm.oldCode.trim().length !== 6 || verifyingOld"
            @click="verifyOldEmail"
          >
            {{ verifyingOld ? '验证中...' : '下一步' }}
          </button>
        </div>
      </div>

      <!-- 第二步：填写并验证新邮箱 -->
      <div v-else class="email-step-body">
        <p class="email-tip">
          {{ hasBoundEmail ? '当前邮箱验证已通过，请填写新的邮箱地址并完成验证。' : '当前账号尚未绑定邮箱，请填写邮箱地址并完成验证。' }}
          <template v-if="hasBoundEmail">验证通过后，新邮箱将作为登录验证与找回密码的联系方式。</template>
        </p>
        <label class="email-label">新邮箱</label>
        <el-input v-model="emailForm.newEmail" type="email" maxlength="120" placeholder="请输入新邮箱地址" @keyup.enter="sendEmailCode('new')" />
        <label class="email-label code-label">新邮箱验证码</label>
        <div class="code-row">
          <el-input
            v-model="emailForm.newCode"
            maxlength="6"
            placeholder="请输入 6 位验证码"
            @keyup.enter="saveEmail"
          />
          <button
            class="btn-chip code-btn"
            type="button"
            :disabled="sendingNew || newCountdown > 0"
            @click="sendEmailCode('new')"
          >
            {{ newCountdown > 0 ? `${newCountdown}s 后重发` : sendingNew ? '发送中...' : '发送验证码' }}
          </button>
        </div>
        <div class="email-dialog-actions">
          <button v-if="hasBoundEmail" class="btn-chip" type="button" :disabled="savingEmail" @click="emailStep = 1">上一步</button>
          <button v-else class="btn-chip" type="button" @click="emailDialogVisible = false">取消</button>
          <button
            class="btn-chip is-primary"
            type="button"
            :disabled="savingEmail || !emailForm.newEmail.trim() || emailForm.newCode.trim().length !== 6"
            @click="saveEmail"
          >
            {{ savingEmail ? '提交中...' : hasBoundEmail ? '确认更换' : '确认绑定' }}
          </button>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onBeforeUnmount } from 'vue'
import { message } from '../utils/message'
import { apiFetch } from '../utils/api'
import { updateCachedUser } from '../utils/auth'
import { formatDate } from '../utils/file'

const fileInput = ref(null)
const saving = ref(false)
const profile = ref({ username: '', nickname: '', email: '', avatar: '', bio: '', role: '', created_at: null, last_login_at: null })
const form = reactive({ username: '', nickname: '', avatar: '', bio: '' })

const initial = computed(() => ((form.nickname || form.username || '?').charAt(0)).toUpperCase())
const roleLabel = computed(() => (profile.value.role === 'admin' ? '管理员' : '普通用户'))
const hasBoundEmail = computed(() => !!profile.value.email)
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

// ===== 更换 / 绑定邮箱 =====
const emailServiceEnabled = ref(true)
const emailDialogVisible = ref(false)
const emailStep = ref(1)
const emailForm = reactive({ oldCode: '', newEmail: '', newCode: '' })
const emailTicket = ref('')
const oldCountdown = ref(0)
const newCountdown = ref(0)
const sendingOld = ref(false)
const sendingNew = ref(false)
const verifyingOld = ref(false)
const savingEmail = ref(false)
const countdownTimers = { old: null, new: null }

function startCountdown(key) {
  const target = key === 'old' ? oldCountdown : newCountdown
  if (countdownTimers[key]) clearInterval(countdownTimers[key])
  target.value = 60
  countdownTimers[key] = setInterval(() => {
    target.value -= 1
    if (target.value <= 0) {
      clearInterval(countdownTimers[key])
      countdownTimers[key] = null
      target.value = 0
    }
  }, 1000)
}

function stopCountdowns() {
  for (const key of ['old', 'new']) {
    if (countdownTimers[key]) clearInterval(countdownTimers[key])
    countdownTimers[key] = null
  }
}

function openEmailDialog() {
  if (!emailServiceEnabled.value) {
    message.warning('站点暂未开启邮件服务，暂时无法更换邮箱')
    return
  }
  emailStep.value = hasBoundEmail.value ? 1 : 2
  emailForm.oldCode = ''
  emailForm.newEmail = ''
  emailForm.newCode = ''
  emailTicket.value = ''
  oldCountdown.value = 0
  newCountdown.value = 0
  stopCountdowns()
  emailDialogVisible.value = true
}

function resetEmailDialog() {
  stopCountdowns()
  emailForm.oldCode = ''
  emailForm.newEmail = ''
  emailForm.newCode = ''
  emailTicket.value = ''
  oldCountdown.value = 0
  newCountdown.value = 0
}

async function sendEmailCode(kind) {
  if (kind === 'old') {
    if (sendingOld.value || oldCountdown.value > 0) return
    sendingOld.value = true
  } else {
    if (sendingNew.value || newCountdown.value > 0) return
    const email = emailForm.newEmail.trim().toLowerCase()
    if (!EMAIL_RE.test(email)) {
      message.warning('请输入正确的新邮箱地址')
      return
    }
    sendingNew.value = true
  }
  try {
    const payload = kind === 'old' ? {} : { email: emailForm.newEmail.trim().toLowerCase() }
    const data = await apiFetch('/api/auth/email/send-code', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    startCountdown(kind)
    message.success(`验证码已发送至 ${data.masked_email || '邮箱'}，请查收`)
  } catch (e) {
    message.error(e.message || '验证码发送失败')
  } finally {
    if (kind === 'old') sendingOld.value = false
    else sendingNew.value = false
  }
}

async function verifyOldEmail() {
  const code = emailForm.oldCode.trim()
  if (code.length !== 6) {
    message.warning('请输入 6 位验证码')
    return
  }
  verifyingOld.value = true
  try {
    const data = await apiFetch('/api/auth/email/verify-current', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ code }),
    })
    emailTicket.value = data.ticket || ''
    emailStep.value = 2
    message.success('当前邮箱验证通过，请填写新邮箱')
  } catch (e) {
    message.error(e.message || '验证失败')
  } finally {
    verifyingOld.value = false
  }
}

async function saveEmail() {
  const email = emailForm.newEmail.trim().toLowerCase()
  const code = emailForm.newCode.trim()
  if (!EMAIL_RE.test(email)) {
    message.warning('请输入正确的新邮箱地址')
    return
  }
  if (code.length !== 6) {
    message.warning('请输入 6 位验证码')
    return
  }
  savingEmail.value = true
  try {
    const data = await apiFetch('/api/auth/email', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        email,
        code,
        ticket: hasBoundEmail.value ? emailTicket.value : null,
      }),
    })
    const bound = hasBoundEmail.value
    profile.value = { ...profile.value, email: data.email || '' }
    updateCachedUser(data)
    window.dispatchEvent(new CustomEvent('minipic:user-updated', { detail: data }))
    message.success(bound ? '邮箱更换成功' : '邮箱绑定成功')
    emailDialogVisible.value = false
  } catch (e) {
    message.error(e.message || '提交失败')
  } finally {
    savingEmail.value = false
  }
}

async function fetchEmailServiceEnabled() {
  try {
    const info = await apiFetch('/api/site/info')
    emailServiceEnabled.value = !!info.email_verify_enabled
  } catch {
    /* 获取失败时保持默认可尝试，发送时后端仍会校验 */
  }
}
const dirty = computed(() =>
  form.username !== (profile.value.username || '') ||
  form.nickname !== (profile.value.nickname || '') ||
  form.avatar !== (profile.value.avatar || '') ||
  form.bio !== (profile.value.bio || '')
)

function applyProfile(data) {
  profile.value = { ...profile.value, ...data }
  form.username = data.username || ''
  form.nickname = data.nickname || ''
  form.avatar = data.avatar || ''
  form.bio = data.bio || ''
}

async function fetchProfile() {
  try {
    const data = await apiFetch('/api/auth/me')
    applyProfile(data)
  } catch (e) {
    message.error('获取个人信息失败: ' + (e.message || e))
  }
}

function resetForm() {
  form.username = profile.value.username || ''
  form.nickname = profile.value.nickname || ''
  form.avatar = profile.value.avatar || ''
  form.bio = profile.value.bio || ''
}

function pickAvatar() {
  fileInput.value?.click()
}

function compressAvatar(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file)
    const img = new Image()
    img.onload = () => {
      try {
        const size = 256
        const canvas = document.createElement('canvas')
        canvas.width = size
        canvas.height = size
        const ctx = canvas.getContext('2d')
        const side = Math.min(img.naturalWidth, img.naturalHeight)
        const sx = (img.naturalWidth - side) / 2
        const sy = (img.naturalHeight - side) / 2
        // 保持透明通道：先直接绘制并尝试输出 WebP（支持透明）
        ctx.clearRect(0, 0, size, size)
        ctx.drawImage(img, sx, sy, side, side, 0, 0, size, size)
        URL.revokeObjectURL(url)
        const webp = canvas.toDataURL('image/webp', 0.86)
        if (webp.startsWith('data:image/webp')) {
          resolve(webp)
          return
        }
        // 浏览器不支持 WebP 时回退 JPEG：仅此时铺白底，避免透明区域发黑
        ctx.globalCompositeOperation = 'destination-over'
        ctx.fillStyle = '#ffffff'
        ctx.fillRect(0, 0, size, size)
        resolve(canvas.toDataURL('image/jpeg', 0.86))
      } catch (err) {
        URL.revokeObjectURL(url)
        reject(err)
      }
    }
    img.onerror = () => {
      URL.revokeObjectURL(url)
      reject(new Error('图片解析失败'))
    }
    img.src = url
  })
}

async function onAvatarFile(e) {
  const file = e.target.files?.[0]
  e.target.value = ''
  if (!file) return
  if (!file.type.startsWith('image/')) {
    message.warning('请选择图片文件')
    return
  }
  if (file.size > 8 * 1024 * 1024) {
    message.warning('图片不能超过 8MB')
    return
  }
  try {
    form.avatar = await compressAvatar(file)
  } catch {
    message.error('头像处理失败，请更换图片重试')
  }
}

async function saveProfile() {
  const username = form.username.trim()
  if (!username) {
    message.warning('用户名不能为空')
    return
  }
  saving.value = true
  try {
    const data = await apiFetch('/api/auth/profile', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        username,
        nickname: form.nickname.trim(),
        avatar: form.avatar || '',
        bio: form.bio.trim(),
      }),
    })
    applyProfile(data)
    updateCachedUser(data)
    window.dispatchEvent(new CustomEvent('minipic:user-updated', { detail: data }))
    message.success('个人资料已保存')
  } catch (e) {
    message.error('保存失败: ' + (e.message || e))
  } finally {
    saving.value = false
  }
}

onMounted(() => {
  fetchProfile()
  fetchEmailServiceEnabled()
})
onBeforeUnmount(stopCountdowns)
</script>

<style scoped>
.profile-page {
  width: 100%;
}
.profile-grid {
  display: grid;
  grid-template-columns: 340px minmax(0, 1fr);
  gap: 14px;
  align-items: start;
}
.profile-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
}
.identity-card {
  padding: 26px 24px 20px;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  position: relative;
  overflow: hidden;
}
.identity-card::before {
  content: "";
  position: absolute;
  inset: 0 0 auto 0;
  height: 110px;
  background: var(--grad-brand-soft);
  pointer-events: none;
}
.avatar-stage {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
}
.avatar-preview {
  position: relative;
  width: 108px;
  height: 108px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: var(--grad-brand);
  color: #fff;
  font-size: 40px;
  font-weight: 700;
  overflow: hidden;
  box-shadow: 0 14px 30px -12px rgba(31, 111, 255, 0.55), 0 0 0 5px var(--bg-card), 0 0 0 6px var(--border-subtle);
}
.avatar-preview.has-img { background: transparent; }
.avatar-preview img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.avatar-mask {
  position: absolute;
  inset: 0;
  border: none;
  border-radius: 50%;
  background: rgba(5, 8, 18, 0.55);
  color: #fff;
  font-family: inherit;
  font-size: 11px;
  font-weight: 600;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 3px;
  cursor: pointer;
  opacity: 0;
  transition: opacity 0.18s ease;
}
.avatar-mask svg { width: 18px; height: 18px; }
.avatar-preview:hover .avatar-mask,
.avatar-mask:focus-visible { opacity: 1; }
.avatar-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.hidden-input { display: none; }
.avatar-tip {
  margin: 0;
  max-width: 230px;
  font-size: 11.5px;
  line-height: 1.6;
  color: var(--text-tertiary);
}
.identity-main {
  position: relative;
  z-index: 1;
  margin-top: 16px;
  width: 100%;
}
.identity-name {
  margin: 0;
  font-size: 19px;
  font-weight: 700;
  color: var(--text-primary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  flex-wrap: wrap;
}
.role-badge {
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.02em;
  padding: 2px 8px;
  border-radius: 999px;
  color: var(--accent-light);
  background: var(--accent-bg);
  border: 1px solid var(--border-accent);
}
.role-badge.is-admin {
  color: var(--warning);
  background: var(--warning-bg);
  border-color: rgba(251, 191, 36, 0.28);
}
.identity-account {
  margin: 5px 0 0;
  font-size: 12.5px;
  color: var(--text-tertiary);
  font-family: var(--font-mono);
}
.identity-bio {
  margin: 12px 0 0;
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
  font-size: 12.5px;
  line-height: 1.65;
  color: var(--text-secondary);
  word-break: break-word;
}
.identity-bio.is-empty { color: var(--text-tertiary); font-style: italic; }

.meta-list {
  width: 100%;
  margin-top: 18px;
  padding-top: 6px;
  border-top: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
}
.meta-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid var(--border-subtle);
  font-size: 12.5px;
}
.meta-row:last-child { border-bottom: none; padding-bottom: 0; }
.meta-label {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: var(--text-tertiary);
  flex-shrink: 0;
}
.meta-label svg { width: 14px; height: 14px; }
.meta-value {
  color: var(--text-primary);
  font-weight: 500;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  text-align: right;
}

.form-card {
  padding: 24px 26px 22px;
}
.card-head { margin-bottom: 18px; }
.card-head h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 700;
  color: var(--text-primary);
}
.card-head p {
  margin: 5px 0 0;
  font-size: 12px;
  color: var(--text-tertiary);
}
.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}
.profile-form :deep(.el-form-item) { margin-bottom: 18px; }
.profile-form :deep(.el-form-item__label) {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-secondary);
  margin-bottom: 7px;
  padding: 0;
  line-height: 1.4;
}
.profile-form :deep(.el-input__wrapper),
.profile-form :deep(.el-textarea__inner) {
  background: var(--bg-input);
  box-shadow: 0 0 0 1px var(--border-default) inset;
  border-radius: var(--radius-sm);
}
.profile-form :deep(.el-input__wrapper) { min-height: 40px; }
.profile-form :deep(.el-input__wrapper.is-focus),
.profile-form :deep(.el-textarea__inner:focus) {
  box-shadow: 0 0 0 1px var(--accent) inset, 0 0 0 3px var(--accent-bg);
}
.profile-form :deep(.el-input.is-disabled .el-input__wrapper) {
  background: var(--bg-elevated);
  box-shadow: 0 0 0 1px var(--border-subtle) inset;
}
.profile-form :deep(.el-input.is-disabled .el-input__inner) {
  color: var(--text-tertiary);
  -webkit-text-fill-color: var(--text-tertiary);
}
.field-hint {
  margin-top: 6px;
  font-size: 11.5px;
  line-height: 1.5;
  color: var(--text-tertiary);
}
.form-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding-top: 4px;
}
.email-row {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
}
.email-row :deep(.el-input) { flex: 1; min-width: 0; }
.email-action {
  height: 40px;
  flex-shrink: 0;
  white-space: nowrap;
}

/* 更换 / 绑定邮箱弹窗 */
.email-steps {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 16px;
}
.step-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-tertiary);
  white-space: nowrap;
}
.step-num {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  font-size: 11px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-default);
  color: var(--text-tertiary);
}
.step-pill.is-active { color: var(--accent); }
.step-pill.is-active .step-num {
  background: var(--accent);
  border-color: transparent;
  color: #fff;
}
.step-pill.is-done { color: var(--success); }
.step-pill.is-done .step-num {
  background: var(--success-bg);
  border-color: transparent;
  color: var(--success);
}
.step-line {
  flex: 1;
  height: 1px;
  background: var(--border-subtle);
}
.step-line.is-done { background: var(--accent); }
.email-step-body {
  display: flex;
  flex-direction: column;
}
.email-tip {
  margin: 0 0 14px;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--text-secondary);
}
.email-tip strong {
  color: var(--text-primary);
  font-weight: 600;
  word-break: break-all;
}
.email-label {
  display: block;
  margin-bottom: 7px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-secondary);
}
.code-label { margin-top: 14px; }
.code-row {
  display: flex;
  align-items: center;
  gap: 10px;
}
.code-row :deep(.el-input) { flex: 1; min-width: 0; }
.code-btn {
  height: 40px;
  min-width: 112px;
  flex-shrink: 0;
  white-space: nowrap;
}
.email-dialog-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 20px;
}

/* 通用按钮 */
.btn-chip {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 34px;
  padding: 0 14px;
  border-radius: 9px;
  border: 1px solid var(--border-default);
  background: var(--bg-elevated);
  color: var(--text-secondary);
  font-family: inherit;
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.18s ease;
}
.btn-chip svg { width: 14px; height: 14px; }
.btn-chip:hover:not(:disabled) {
  color: var(--text-primary);
  border-color: var(--border-strong);
  background: var(--bg-hover);
}
.btn-chip:disabled { opacity: 0.45; cursor: not-allowed; }
.btn-chip.is-primary {
  border-color: transparent;
  background: var(--grad-brand);
  color: #fff;
  box-shadow: 0 6px 16px -8px rgba(31, 111, 255, 0.65);
}
.btn-chip.is-primary:hover:not(:disabled) {
  color: #fff;
  filter: brightness(1.06);
}
.btn-chip.is-save {
  height: 38px;
  padding: 0 20px;
  font-size: 13px;
  border-radius: 10px;
}

@media (max-width: 900px) {
  .profile-grid { grid-template-columns: 1fr; }
  .profile-card { border-radius: var(--radius-md); }
  .form-card { padding: 20px 18px 18px; }
}
@media (max-width: 560px) {
  .form-grid { grid-template-columns: 1fr; gap: 0; }
}
</style>
