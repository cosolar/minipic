<template>
  <div class="login-page">
    <div class="login-bg" aria-hidden="true">
      <span class="bg-blob blob-a"></span>
      <span class="bg-blob blob-b"></span>
      <span class="bg-blob blob-c"></span>
      <span class="bg-cloud cloud-a"></span>
      <span class="bg-cloud cloud-b"></span>
    </div>

    <div class="login-shell">
      <!-- 左侧品牌区 -->
      <section class="login-hero">
        <div class="hero-top">
          <span class="brand-mark" :class="{ 'has-logo': siteInfo.site_logo }">
            <img v-if="siteInfo.site_logo" :src="siteInfo.site_logo" alt="logo" class="brand-logo" />
            <span v-else class="brand-initials">{{ brandInitials }}</span>
          </span>
          <span class="brand-text">
            <b>{{ siteInfo.site_name }}</b>
            <em
              :class="{ 'is-justify': siteInfo.site_subtitle_align === 'justify' }"
              :style="subtitleAlignStyle(siteInfo.site_subtitle_align)"
            >
              <template v-if="siteInfo.site_subtitle_align === 'justify'">
                <span v-for="(ch, i) in siteInfo.site_subtitle.split('')" :key="i" class="subtitle-char">{{ ch }}</span>
              </template>
              <template v-else>{{ siteInfo.site_subtitle }}</template>
            </em>
          </span>
        </div>

        <div class="hero-copy">
          <h1>自托管的<br /><span class="hero-grad">S3 图床与资产管理</span></h1>
          <p>基于 S3 协议与 libvips 的轻量图库，图片文件自动生成，支持相册收藏、图片工坊与访问统计。</p>
        </div>

        <ul class="hero-points">
          <li>
            <span class="point-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M18 10h-1.26A8 8 0 1 0 9 20h9a5 5 0 0 0 0-10z" /></svg>
            </span>
            <span class="point-text"><b>多桶 S3 存储</b><em>兼容任意 S3 兼容服务</em></span>
          </li>
          <li>
            <span class="point-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M13 2L3 14h7l-1 8 10-12h-7l1-8z" /></svg>
            </span>
            <span class="point-text"><b>自如图片变体</b><em>按需生成 WebP / AVIF 格式</em></span>
          </li>
          <li>
            <span class="point-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1.6" /><rect x="14" y="3" width="7" height="7" rx="1.6" /><rect x="3" y="14" width="7" height="7" rx="1.6" /><rect x="14" y="14" width="7" height="7" rx="1.6" /></svg>
            </span>
            <span class="point-text"><b>图片工坊</b><em>压缩、格式转换、缩放与批量打包</em></span>
          </li>
          <li>
            <span class="point-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M8 6l-5 6 5 6" /><path d="M16 6l5 6-5 6" /><path d="M13.5 5l-3 14" /></svg>
            </span>
            <span class="point-text"><b>Token 与开放 API</b><em>面向脚本与 CI 的上传接口</em></span>
          </li>
        </ul>

        <div class="hero-art" aria-hidden="true">
          <img :src="heroArt" alt="" draggable="false" />
        </div>
      </section>

      <!-- 右侧登录区 -->
      <section class="login-panel">
        <div v-if="isDesktopEnv" class="desktop-server">
          <span class="desktop-server-url" :title="serverUrl">服务器：{{ serverUrl }}</span>
          <button type="button" class="desktop-server-btn" @click="desktopUi.openSetup()">切换服务器</button>
        </div>

        <div class="panel-brand">
          <span class="brand-mark" :class="{ 'has-logo': siteInfo.site_logo }">
            <img v-if="siteInfo.site_logo" :src="siteInfo.site_logo" alt="logo" class="brand-logo" />
            <span v-else class="brand-initials">{{ brandInitials }}</span>
          </span>
          <b>{{ siteInfo.site_name }}</b>
        </div>

        <div class="panel-head">
          <h2 v-if="emailMode">邮箱验证码登录</h2>
          <h2 v-else-if="mode === 'token'">Token 登录</h2>
          <h2 v-else>欢迎回来 <span class="wave">👋</span></h2>
          <p v-if="emailMode">密码已连续错误 3 次，请使用绑定邮箱验证码登录</p>
          <p v-else-if="mode === 'token'">粘贴个人 API Token，快速进入所属账号</p>
          <p v-else>请登录以继续管理你的图库</p>
        </div>

        <div v-if="emailMode" class="email-login-tip">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M3 7l9 6 9-6" /></svg>
          <span>验证码将发送至账号绑定邮箱{{ emailMasked ? `（${emailMasked}）` : '' }}，验证通过后可直接设置新密码</span>
        </div>

        <!-- 账号密码登录 -->
        <el-form v-if="!emailMode && mode === 'password'" ref="formRef" :model="form" :rules="rules" class="login-form" @submit.prevent="handleSubmit">
          <el-form-item prop="username">
            <el-input
              v-model="form.username"
              :placeholder="siteInfo.email_verify_enabled ? '用户名 / 邮箱' : '用户名'"
              size="large"
              autocomplete="username"
              clearable
              @keyup.enter="handleSubmit"
            >
              <template #prefix>
                <svg class="input-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" /><circle cx="12" cy="7" r="4" /></svg>
              </template>
            </el-input>
          </el-form-item>
          <el-form-item prop="password">
            <el-input
              v-model="form.password"
              type="password"
              placeholder="密码"
              size="large"
              show-password
              autocomplete="current-password"
              @keyup.enter="handleSubmit"
            >
              <template #prefix>
                <svg class="input-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2" /><path d="M7 11V7a5 5 0 0 1 10 0v4" /></svg>
              </template>
            </el-input>
          </el-form-item>
          <el-form-item v-if="siteInfo.captcha_enabled" prop="captchaCode">
            <div class="captcha-row">
              <el-input
                v-model="form.captchaCode"
                placeholder="图形验证码"
                size="large"
                maxlength="4"
                autocomplete="off"
                @keyup.enter="handleSubmit"
              >
                <template #prefix>
                  <svg class="input-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6l7-3z" /><path d="M9 12l2 2 4-4" /></svg>
                </template>
              </el-input>
              <button type="button" class="captcha-box" title="点击刷新验证码" @click="refreshCaptcha">
                <img v-if="captchaImage" :src="captchaImage" alt="图形验证码" />
                <span v-else class="captcha-loading">加载中</span>
              </button>
            </div>
          </el-form-item>

          <div class="form-meta">
            <el-checkbox v-model="remember" class="remember-check">记住账号</el-checkbox>
            <button type="button" class="text-link" @click="handleForgot">忘记密码？</button>
          </div>

          <el-form-item class="submit-item">
            <el-button type="primary" size="large" :loading="loading" class="login-btn" @click="handleSubmit">
              <svg class="btn-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14" /><path d="M13 6l6 6-6 6" /></svg>
              <span>登 录</span>
            </el-button>
          </el-form-item>
        </el-form>

        <!-- Token 登录 -->
        <el-form v-else-if="!emailMode && mode === 'token'" ref="tokenFormRef" :model="tokenForm" :rules="tokenRules" class="login-form" @submit.prevent="handleTokenLogin">
          <el-form-item prop="token">
            <el-input
              v-model="tokenForm.token"
              type="password"
              show-password
              placeholder="粘贴 API Token（mtr_ 开头）"
              size="large"
              autocomplete="off"
              @keyup.enter="handleTokenLogin"
            >
              <template #prefix>
                <svg class="input-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 2l-2 2m-7.61 7.61a5.5 5.5 0 1 1-7.778 7.778 5.5 5.5 0 0 1 7.777-7.777zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3m-3.5 3.5L19 4" /></svg>
              </template>
            </el-input>
          </el-form-item>
          <p class="token-hint">Token 可在登录后的「接入 → API 管理」中创建，登录后将进入该 Token 所属账号</p>
          <el-form-item class="submit-item">
            <el-button type="primary" size="large" :loading="tokenLoading" class="login-btn" @click="handleTokenLogin">
              <svg class="btn-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14" /><path d="M13 6l6 6-6 6" /></svg>
              <span>验证并登录</span>
            </el-button>
          </el-form-item>
        </el-form>

        <!-- 邮箱验证码登录 -->
        <el-form v-else ref="emailFormRef" :model="emailForm" :rules="emailRules" class="login-form" @submit.prevent="handleEmailLogin">
          <el-form-item prop="email">
            <el-input v-model="emailForm.email" placeholder="请输入账号绑定的邮箱" size="large" autocomplete="email" @keyup.enter="handleEmailLogin">
              <template #prefix>
                <svg class="input-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M3 7l9 6 9-6" /></svg>
              </template>
            </el-input>
          </el-form-item>
          <el-form-item prop="code">
            <div class="code-row">
              <el-input v-model="emailForm.code" placeholder="6 位邮箱验证码" size="large" maxlength="6" autocomplete="one-time-code" @keyup.enter="handleEmailLogin">
                <template #prefix>
                  <svg class="input-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6l7-3z" /><path d="M9 12l2 2 4-4" /></svg>
                </template>
              </el-input>
              <button type="button" class="code-btn" :disabled="codeSending || codeCountdown > 0" @click="handleSendLoginCode">
                {{ codeCountdown > 0 ? `${codeCountdown}s 后重发` : codeSending ? '发送中...' : '获取验证码' }}
              </button>
            </div>
          </el-form-item>
          <el-form-item class="submit-item">
            <el-button type="primary" size="large" :loading="emailLoading" class="login-btn" @click="handleEmailLogin">
              <span>验证并登录</span>
            </el-button>
          </el-form-item>
        </el-form>

        <!-- 登录方式切换 -->
        <template v-if="!emailMode">
          <div class="or-divider"><span>或使用</span></div>
          <button v-if="mode === 'password'" type="button" class="token-btn" @click="switchMode('token')">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09z" /><path d="M12 15l-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2z" /><path d="M9 12H4s.55-3.03 2-4c1.62-1.08 5 0 5 0" /><path d="M12 15v5s3.03-.55 4-2c1.08-1.62 0-5 0-5" /></svg>
            <span>Token 方式登录</span>
          </button>
          <button v-else type="button" class="token-btn" @click="switchMode('password')">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" /><circle cx="12" cy="7" r="4" /></svg>
            <span>账号密码登录</span>
          </button>
        </template>
        <div v-else class="mode-switch">
          <button type="button" class="text-link" @click="backToPassword">使用密码登录</button>
        </div>

        <div v-if="siteInfo.register_enabled" class="register-line">
          还没有账号？<button type="button" class="text-link" @click="router.push('/register')">立即注册</button>
        </div>

        <div class="panel-tip">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6l7-3z" /><path d="M9 12l2 2 4-4" /></svg>
          <span>{{ panelTipText }}</span>
        </div>
      </section>
    </div>

    <footer v-if="footerHtml" class="login-foot" v-html="footerHtml"></footer>

    <!-- 找回密码弹窗 -->
    <el-dialog v-model="resetVisible" title="找回密码" width="430px" :close-on-click-modal="false" class="reset-dialog">
      <div class="reset-tip">通过绑定邮箱验证身份后，重新设置登录密码</div>
      <el-form ref="resetFormRef" :model="resetForm" :rules="resetRules" label-position="top" class="reset-form">
        <el-form-item prop="email">
          <el-input v-model="resetForm.email" placeholder="注册邮箱" size="large" autocomplete="email" />
        </el-form-item>
        <el-form-item prop="code">
          <div class="code-row">
            <el-input v-model="resetForm.code" placeholder="6 位邮箱验证码" size="large" maxlength="6" autocomplete="one-time-code" />
            <button type="button" class="code-btn" :disabled="resetSending || resetCountdown > 0" @click="handleSendResetCode">
              {{ resetCountdown > 0 ? `${resetCountdown}s 后重发` : resetSending ? '发送中...' : '获取验证码' }}
            </button>
          </div>
        </el-form-item>
        <el-form-item prop="newPassword">
          <el-input v-model="resetForm.newPassword" type="password" show-password placeholder="新密码（至少 6 位）" size="large" autocomplete="new-password" />
        </el-form-item>
        <el-form-item prop="confirmPassword">
          <el-input v-model="resetForm.confirmPassword" type="password" show-password placeholder="确认新密码" size="large" autocomplete="new-password" @keyup.enter="handleResetSubmit" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="resetVisible = false">取消</el-button>
        <el-button type="primary" :loading="resetSubmitting" @click="handleResetSubmit">重置密码</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, reactive, ref, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { message } from '../utils/message'
import {
  login,
  fetchCaptcha,
  sendLoginCode,
  loginByCode,
  loginByToken,
  sendResetCode,
  resetPassword,
} from '../utils/auth'
import { siteInfo, loadSiteInfo, subtitleAlignStyle, footerHtml } from '../utils/site'
import { isDesktop, getServerUrl, desktopUi } from '../utils/desktop'
import heroArt from '../assets/login-hero.webp'

const REMEMBER_KEY = 'minipic_remember_username'

const isDesktopEnv = isDesktop()
const serverUrl = getServerUrl()

const router = useRouter()
const formRef = ref(null)
const loading = ref(false)
const captchaId = ref('')
const captchaImage = ref('')
const emailMode = ref(false)
const emailMasked = ref('')
const emailFormRef = ref(null)
const emailLoading = ref(false)
const codeSending = ref(false)
const codeCountdown = ref(0)
let codeTimer = null

// 登录方式：password（账号密码） / token（个人 API Token）
const mode = ref('password')
const remember = ref(false)

const form = reactive({
  username: '',
  password: '',
  captchaCode: '',
})

// 图形验证码开关由公开站点信息下发；关闭时不显示也不校验
const rules = computed(() => ({
  username: [{ required: true, message: '请输入用户名或邮箱', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
  captchaCode: siteInfo.captcha_enabled
    ? [{ required: true, message: '请输入图形验证码', trigger: 'blur' }]
    : [],
}))

const tokenFormRef = ref(null)
const tokenLoading = ref(false)
const tokenForm = reactive({
  token: '',
})
const tokenRules = {
  token: [{ required: true, message: '请输入 API Token', trigger: 'blur' }],
}

const emailForm = reactive({
  email: '',
  code: '',
})

const emailRules = {
  email: [
    { required: true, message: '请输入绑定邮箱', trigger: 'blur' },
    { type: 'email', message: '邮箱格式不正确', trigger: 'blur' },
  ],
  code: [
    { required: true, message: '请输入邮箱验证码', trigger: 'blur' },
    { pattern: /^\d{6}$/, message: '请输入 6 位数字验证码', trigger: 'blur' },
  ],
}

// 品牌图标：未配置 Logo 时取站点名首两位字母 / 汉字作为标识
const brandInitials = computed(() => {
  const raw = (siteInfo.site_name || '').trim()
  const latin = raw.match(/^[A-Za-z0-9]+/)
  if (latin) return latin[0].slice(0, 2).toUpperCase()
  return raw.slice(0, 2) || 'MP'
})

const panelTipText = computed(() =>
  siteInfo.email_verify_enabled
    ? '支持邮箱验证与多种登录方式，保障你的数据安全'
    : '支持账号密码与 Token 登录，保障你的数据安全'
)

// ===== 找回密码 =====
const resetVisible = ref(false)
const resetFormRef = ref(null)
const resetSubmitting = ref(false)
const resetSending = ref(false)
const resetCountdown = ref(0)
let resetTimer = null
const resetForm = reactive({
  email: '',
  code: '',
  newPassword: '',
  confirmPassword: '',
})
const resetRules = {
  email: [
    { required: true, message: '请输入注册邮箱', trigger: 'blur' },
    { type: 'email', message: '邮箱格式不正确', trigger: 'blur' },
  ],
  code: [
    { required: true, message: '请输入邮箱验证码', trigger: 'blur' },
    { pattern: /^\d{6}$/, message: '请输入 6 位数字验证码', trigger: 'blur' },
  ],
  newPassword: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    { min: 6, max: 128, message: '密码长度需为 6-128 位', trigger: 'blur' },
  ],
  confirmPassword: [
    { required: true, message: '请再次输入新密码', trigger: 'blur' },
    {
      validator: (_rule, value, callback) => {
        if (value !== resetForm.newPassword) callback(new Error('两次输入的密码不一致'))
        else callback()
      },
      trigger: 'blur',
    },
  ],
}

async function refreshCaptcha() {
  form.captchaCode = ''
  try {
    const data = await fetchCaptcha()
    captchaId.value = data.captcha_id || ''
    captchaImage.value = data.image || ''
  } catch {
    captchaId.value = ''
    captchaImage.value = ''
  }
}

function persistRemember() {
  try {
    const name = (form.username || '').trim()
    if (remember.value && name) localStorage.setItem(REMEMBER_KEY, name)
    else localStorage.removeItem(REMEMBER_KEY)
  } catch {
    /* 隐私模式下 localStorage 可能不可用，忽略即可 */
  }
}

async function handleSubmit() {
  if (loading.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  loading.value = true
  try {
    const result = await login(
      form.username.trim(),
      form.password,
      captchaId.value,
      form.captchaCode.trim()
    )
    if (result.ok) {
      persistRemember()
      message.success('登录成功')
      router.push('/')
      return
    }
    if (result.emailRequired) {
      emailMode.value = true
      emailMasked.value = result.emailMasked || ''
      emailForm.email = ''
      emailForm.code = ''
      message.warning(result.message || '密码错误次数过多，请使用邮箱验证码登录')
      return
    }
    message.error(result.message || '用户名或密码错误')
    if (siteInfo.captcha_enabled) await refreshCaptcha()
  } catch (e) {
    message.error('登录失败: ' + (e.message || e))
    if (siteInfo.captcha_enabled) await refreshCaptcha()
  } finally {
    loading.value = false
  }
}

async function handleTokenLogin() {
  if (tokenLoading.value) return
  const valid = await tokenFormRef.value.validate().catch(() => false)
  if (!valid) return
  tokenLoading.value = true
  try {
    await loginByToken(tokenForm.token)
    message.success('登录成功')
    router.push('/')
  } catch (e) {
    message.error('登录失败：' + (e.message || e))
  } finally {
    tokenLoading.value = false
  }
}

function switchMode(next) {
  mode.value = next
  if (next === 'token') {
    tokenForm.token = ''
  } else if (siteInfo.captcha_enabled) {
    refreshCaptcha()
  }
}

function handleForgot() {
  if (!siteInfo.email_verify_enabled) {
    message.info('管理员尚未开启邮箱验证服务，请联系管理员重置密码')
    return
  }
  openResetDialog()
}

function backToPassword() {
  emailMode.value = false
  emailMasked.value = ''
  if (siteInfo.captcha_enabled) refreshCaptcha()
}

function startCodeCountdown(seconds = 60) {
  codeCountdown.value = seconds
  if (codeTimer) clearInterval(codeTimer)
  codeTimer = setInterval(() => {
    codeCountdown.value -= 1
    if (codeCountdown.value <= 0) {
      clearInterval(codeTimer)
      codeTimer = null
    }
  }, 1000)
}

async function handleSendLoginCode() {
  if (codeSending.value || codeCountdown.value > 0) return
  const email = (emailForm.email || '').trim()
  if (!email || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
    message.error('请输入正确的邮箱')
    return
  }
  codeSending.value = true
  try {
    await sendLoginCode(email, form.username.trim())
    message.success('登录验证码已发送，请查收邮箱')
    startCodeCountdown(60)
  } catch (e) {
    message.error('发送失败：' + (e.message || e))
  } finally {
    codeSending.value = false
  }
}

async function handleEmailLogin() {
  if (emailLoading.value) return
  const valid = await emailFormRef.value.validate().catch(() => false)
  if (!valid) return
  emailLoading.value = true
  try {
    const data = await loginByCode(emailForm.email.trim(), emailForm.code.trim(), form.username.trim())
    if (data.password_change_ticket) {
      sessionStorage.setItem('minipic_pw_ticket', data.password_change_ticket)
    }
    message.success('登录成功')
    router.push('/')
  } catch (e) {
    message.error('登录失败：' + (e.message || e))
  } finally {
    emailLoading.value = false
  }
}

function openResetDialog() {
  resetForm.email = form.username.includes('@') ? form.username.trim() : ''
  resetForm.code = ''
  resetForm.newPassword = ''
  resetForm.confirmPassword = ''
  resetVisible.value = true
}

function startResetCountdown(seconds = 60) {
  resetCountdown.value = seconds
  if (resetTimer) clearInterval(resetTimer)
  resetTimer = setInterval(() => {
    resetCountdown.value -= 1
    if (resetCountdown.value <= 0) {
      clearInterval(resetTimer)
      resetTimer = null
    }
  }, 1000)
}

async function handleSendResetCode() {
  if (resetSending.value || resetCountdown.value > 0) return
  const email = (resetForm.email || '').trim()
  if (!email || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
    message.error('请输入正确的注册邮箱')
    return
  }
  resetSending.value = true
  try {
    await sendResetCode(email)
    message.success('验证码已发送，请查收邮箱')
    startResetCountdown(60)
  } catch (e) {
    message.error('发送失败：' + (e.message || e))
  } finally {
    resetSending.value = false
  }
}

async function handleResetSubmit() {
  if (resetSubmitting.value) return
  const valid = await resetFormRef.value.validate().catch(() => false)
  if (!valid) return
  resetSubmitting.value = true
  try {
    await resetPassword(resetForm.email.trim(), resetForm.code.trim(), resetForm.newPassword)
    message.success('密码已重置，请使用新密码登录')
    form.username = resetForm.email.trim()
    form.password = ''
    resetVisible.value = false
    if (siteInfo.captcha_enabled) await refreshCaptcha()
  } catch (e) {
    message.error('重置失败：' + (e.message || e))
  } finally {
    resetSubmitting.value = false
  }
}

onMounted(async () => {
  try {
    const saved = localStorage.getItem(REMEMBER_KEY)
    if (saved) {
      form.username = saved
      remember.value = true
    }
  } catch {
    /* 忽略存储不可用 */
  }
  await loadSiteInfo()
  if (siteInfo.captcha_enabled) refreshCaptcha()
})

onBeforeUnmount(() => {
  if (codeTimer) clearInterval(codeTimer)
  if (resetTimer) clearInterval(resetTimer)
})
</script>

<style scoped>
/* ===== 页面背景：浅蓝渐变 + 柔和光斑 ===== */
.login-page {
  position: relative;
  z-index: 2;
  height: 100vh;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 32px 24px 22px;
  background: linear-gradient(158deg, #f2f9ff 0%, #e2f0ff 38%, #cfe4ff 72%, #c2dcff 100%);
  color: #0f2b52;
}
.login-bg {
  position: absolute;
  inset: 0;
  overflow: hidden;
  pointer-events: none;
  z-index: 0;
}
.bg-blob {
  position: absolute;
  border-radius: 50%;
  filter: blur(70px);
  opacity: 0.75;
}
.blob-a {
  width: 520px;
  height: 520px;
  top: -200px;
  left: -120px;
  background: radial-gradient(circle, rgba(255, 255, 255, 0.95), rgba(191, 224, 255, 0) 68%);
}
.blob-b {
  width: 460px;
  height: 460px;
  bottom: -180px;
  right: -80px;
  background: radial-gradient(circle, rgba(120, 190, 255, 0.55), rgba(120, 190, 255, 0) 70%);
}
.blob-c {
  width: 380px;
  height: 380px;
  top: 38%;
  left: 46%;
  background: radial-gradient(circle, rgba(255, 255, 255, 0.7), rgba(255, 255, 255, 0) 70%);
}
.bg-cloud {
  position: absolute;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.55);
  filter: blur(26px);
}
.cloud-a {
  width: 300px;
  height: 84px;
  top: 12%;
  right: 8%;
}
.cloud-b {
  width: 240px;
  height: 70px;
  bottom: 14%;
  left: 6%;
  opacity: 0.7;
}

/* ===== 玻璃拟态主卡片 ===== */
.login-shell {
  position: relative;
  z-index: 1;
  width: 100%;
  max-width: 1060px;
  display: grid;
  grid-template-columns: 1.12fr 0.88fr;
  border-radius: 28px;
  overflow: hidden;
  background: rgba(255, 255, 255, 0.55);
  border: 1px solid rgba(255, 255, 255, 0.9);
  box-shadow:
    0 36px 80px rgba(23, 86, 170, 0.18),
    0 4px 14px rgba(23, 86, 170, 0.06),
    inset 0 1px 0 rgba(255, 255, 255, 0.9);
  backdrop-filter: blur(20px) saturate(140%);
  -webkit-backdrop-filter: blur(20px) saturate(140%);
  animation: shell-in 0.45s cubic-bezier(0.22, 1, 0.36, 1) both;
}
@keyframes shell-in {
  from { opacity: 0; transform: translateY(16px) scale(0.985); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}

/* ===== 左侧品牌区 ===== */
.login-hero {
  position: relative;
  overflow: hidden;
  padding: 38px 34px 36px 42px;
  min-height: 566px;
  display: flex;
  flex-direction: column;
  background: linear-gradient(158deg, #e9f4ff 0%, #d9eaff 44%, #c8dffb 100%);
  border-right: 1px solid rgba(255, 255, 255, 0.75);
}
.hero-top,
.hero-copy,
.hero-points {
  position: relative;
  z-index: 1;
}

.hero-top {
  display: flex;
  align-items: center;
  gap: 12px;
}
.brand-mark {
  width: 44px;
  height: 44px;
  border-radius: 14px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  overflow: hidden;
  background: linear-gradient(145deg, #4aa8ff 0%, #1677ff 58%, #0d5fe0 100%);
  box-shadow:
    0 10px 20px rgba(22, 119, 255, 0.32),
    inset 0 1px 0 rgba(255, 255, 255, 0.5);
  color: #fff;
}
.brand-initials {
  font-size: 16px;
  font-weight: 800;
  letter-spacing: 0.5px;
  line-height: 1;
}
.brand-mark.has-logo {
  background: transparent;
  box-shadow: none;
}
.brand-mark.has-logo .brand-logo {
  object-fit: contain;
  border-radius: 0;
}
.brand-logo {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.brand-text {
  display: inline-grid;
  grid-template-columns: max-content;
  line-height: 1.15;
  min-width: 0;
}
.brand-text b {
  font-size: 20px;
  font-weight: 800;
  color: #0d2b52;
  letter-spacing: 0.5px;
}
.brand-text em {
  display: block;
  min-width: 0;
  margin-top: 4px;
  font-style: normal;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.2em;
  color: #6d8cb5;
  white-space: nowrap;
}
.brand-text em.is-justify {
  display: flex;
  justify-content: space-between;
  letter-spacing: 0;
}
.brand-text em.is-justify .subtitle-char {
  flex: 0 0 auto;
  white-space: pre;
}

.hero-copy {
  margin-top: 40px;
  max-width: 318px;
}
.hero-copy h1 {
  font-size: 31px;
  font-weight: 800;
  line-height: 1.36;
  letter-spacing: 0.4px;
  color: #0d2b52;
}
.hero-grad {
  background: linear-gradient(98deg, #1677ff 0%, #2f92ff 48%, #4fb4ff 100%);
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
  color: transparent;
}
.hero-copy p {
  margin-top: 14px;
  font-size: 13px;
  line-height: 1.8;
  color: #58769e;
  max-width: 300px;
}

.hero-points {
  list-style: none;
  margin: 28px 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 13px;
  max-width: 320px;
}
.hero-points li {
  display: flex;
  align-items: center;
  gap: 11px;
}
.point-icon {
  width: 36px;
  height: 36px;
  border-radius: 11px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  color: #1f7bff;
  background: rgba(255, 255, 255, 0.82);
  border: 1px solid rgba(255, 255, 255, 0.95);
  box-shadow:
    0 6px 14px rgba(37, 99, 235, 0.12),
    inset 0 1px 0 #fff;
}
.point-icon svg { width: 17px; height: 17px; }
.point-text b {
  display: block;
  font-size: 13px;
  font-weight: 700;
  color: #102f57;
  line-height: 1.35;
}
.point-text em {
  display: block;
  margin-top: 2px;
  font-style: normal;
  font-size: 11.5px;
  color: #6d89ac;
  line-height: 1.4;
}

/* 3D 主视觉：独立背景资产，边缘径向渐隐融入面板 */
.hero-art {
  position: absolute;
  right: -22px;
  bottom: -14px;
  width: 50%;
  max-width: 384px;
  pointer-events: none;
  z-index: 0;
}
.hero-art img {
  display: block;
  width: 100%;
  height: auto;
  filter: brightness(1.05) saturate(1.04);
  -webkit-mask-image: radial-gradient(closest-side, #000 58%, rgba(0, 0, 0, 0.55) 78%, transparent 100%);
  mask-image: radial-gradient(closest-side, #000 58%, rgba(0, 0, 0, 0.55) 78%, transparent 100%);
  user-select: none;
}

/* ===== 右侧登录区 ===== */
.login-panel {
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 46px 42px 32px;
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.86) 0%, rgba(247, 251, 255, 0.92) 100%);
  /* 登录页固定浅色视觉：覆盖暗色主题下的 Element Plus 变量 */
  --el-color-primary: #1677ff;
  --el-bg-color: #ffffff;
  --el-fill-color-blank: #f3f8ff;
  --el-text-color-regular: #12325c;
  --el-text-color-placeholder: #9db2cc;
  --el-border-color: rgba(37, 99, 235, 0.14);
  --el-input-bg-color: #f3f8ff;
  --el-input-text-color: #12325c;
  --el-input-placeholder-color: #6f89a8;
  --el-input-icon-color: #8aa2c0;
  --el-input-border-color: rgba(37, 99, 235, 0.12);
  --el-input-hover-border-color: rgba(37, 99, 235, 0.26);
  --el-input-focus-border-color: #1677ff;
}
.desktop-server {
  position: absolute;
  top: 16px;
  right: 20px;
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: #8aa1bd;
}
.desktop-server-url {
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.desktop-server-btn {
  border: 0;
  background: transparent;
  color: #1677ff;
  font-size: 12px;
  cursor: pointer;
  padding: 0;
}
.desktop-server-btn:hover { text-decoration: underline; }

/* 移动端才显示的紧凑品牌栏 */
.panel-brand {
  display: none;
  align-items: center;
  gap: 10px;
  margin-bottom: 22px;
}
.panel-brand .brand-mark {
  width: 36px;
  height: 36px;
  border-radius: 11px;
}
.panel-brand .brand-initials { font-size: 13px; }
.panel-brand b { font-size: 16px; font-weight: 800; color: #0d2b52; }

.panel-head { margin-bottom: 24px; }
.panel-head h2 {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 26px;
  font-weight: 800;
  color: #0d2b52;
  letter-spacing: 0.3px;
  line-height: 1.3;
}
.panel-head .wave { font-size: 22px; line-height: 1; }
.panel-head p {
  margin-top: 8px;
  font-size: 13px;
  color: #6b86a8;
}

.login-form :deep(.el-form-item) { margin-bottom: 15px; }
.login-form :deep(.el-input__wrapper) {
  height: 48px;
  border-radius: 14px;
  padding: 0 14px;
  background: #f3f8ff !important;
  box-shadow: 0 0 0 1px rgba(37, 99, 235, 0.1) inset !important;
  transition: box-shadow 0.18s ease, background 0.18s ease;
}
.login-form :deep(.el-input__wrapper:hover) {
  background: #eef6ff !important;
  box-shadow: 0 0 0 1px rgba(37, 99, 235, 0.24) inset !important;
}
.login-form :deep(.el-input__wrapper.is-focus) {
  background: #fff !important;
  box-shadow:
    0 0 0 1px #1677ff inset,
    0 0 0 4px rgba(22, 119, 255, 0.12) !important;
}
.login-form :deep(.el-input__inner) {
  height: 46px;
  font-size: 14px;
  color: #12325c;
  background: transparent;
  caret-color: #1677ff;
}
.login-form :deep(.el-input__inner::placeholder) { color: #6f89a8; opacity: 1; }
.login-form :deep(.el-input__prefix-inner) { color: #7d97b8; }
.login-form :deep(.el-input__suffix-inner) { color: #8aa2c0; }
.input-icon {
  width: 17px;
  height: 17px;
  flex-shrink: 0;
}

/* 图形验证码 */
.captcha-row { display: flex; gap: 10px; width: 100%; }
.captcha-row .el-input { flex: 1; min-width: 0; }
.captcha-box {
  width: 116px;
  height: 48px;
  flex-shrink: 0;
  padding: 0;
  border-radius: 12px;
  overflow: hidden;
  border: 1px solid rgba(37, 99, 235, 0.14);
  background: #eef5ff;
  cursor: pointer;
  display: grid;
  place-items: center;
  transition: border-color 0.18s ease, transform 0.18s ease;
}
.captcha-box:hover {
  border-color: rgba(37, 99, 235, 0.45);
  transform: translateY(-1px);
}
.captcha-box img { width: 100%; height: 100%; object-fit: cover; display: block; }
.captcha-loading { font-size: 12px; color: #7d97b8; }

/* 记住账号 / 忘记密码 */
.form-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: -1px 2px 18px;
}
.remember-check {
  height: auto;
}
.remember-check :deep(.el-checkbox__input) {
  display: inline-flex;
  align-items: center;
}
.remember-check :deep(.el-checkbox__label) {
  font-size: 12.5px;
  color: #4d6b93;
  padding-left: 8px;
  line-height: 18px;
}
.remember-check :deep(.el-checkbox__inner) {
  width: 18px;
  height: 18px;
  border-radius: 6px;
  border: 1.5px solid #c5d5ea;
  background: #fff;
  transition: background-color 0.15s ease, border-color 0.15s ease, box-shadow 0.15s ease;
}
.remember-check :deep(.el-checkbox__inner:hover) {
  border-color: #1677ff;
}
.remember-check :deep(.el-checkbox__inner::after) {
  display: none;
}
.remember-check :deep(.el-checkbox__input.is-checked .el-checkbox__inner) {
  background: #1677ff;
  border-color: #1677ff;
  box-shadow: 0 2px 6px rgba(22, 119, 255, 0.28);
}
.remember-check :deep(.el-checkbox__input.is-checked .el-checkbox__inner::before) {
  content: '';
  position: absolute;
  inset: 0;
  background: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 12'%3E%3Cpath d='M2.3 6.3 4.9 8.9 9.8 3.6' fill='none' stroke='%23fff' stroke-width='1.9' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") center / 11px 11px no-repeat;
}
.text-link {
  border: none;
  background: none;
  padding: 0 2px;
  color: #1677ff;
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  font-family: inherit;
}
.text-link:hover { text-decoration: underline; }

.submit-item { margin-bottom: 0 !important; }
.login-btn {
  width: 100%;
  height: 48px;
  border-radius: 14px !important;
  border: none !important;
  background: linear-gradient(135deg, #1677ff 0%, #2f8cff 55%, #4aa5ff 100%) !important;
  font-size: 15px;
  font-weight: 700;
  letter-spacing: 3px;
  box-shadow: 0 12px 24px rgba(22, 119, 255, 0.32);
  transition: transform 0.18s ease, box-shadow 0.18s ease, filter 0.18s ease;
}
.login-btn:hover {
  transform: translateY(-1px);
  box-shadow: 0 16px 30px rgba(22, 119, 255, 0.38);
  filter: brightness(1.03);
}
.login-btn:active { transform: translateY(0); }
.login-btn :deep(span) {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}
.btn-icon { width: 17px; height: 17px; }

.or-divider {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 18px 0 14px;
  font-size: 12px;
  color: #93a9c4;
}
.or-divider::before,
.or-divider::after {
  content: '';
  flex: 1;
  height: 1px;
  background: linear-gradient(90deg, rgba(37, 99, 235, 0), rgba(37, 99, 235, 0.18), rgba(37, 99, 235, 0));
}
.or-divider span { flex: 0 0 auto; }

.token-btn {
  width: 100%;
  height: 46px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  border-radius: 14px;
  border: 1px solid rgba(37, 99, 235, 0.14);
  background: rgba(255, 255, 255, 0.88);
  color: #12325c;
  font-size: 14px;
  font-weight: 600;
  font-family: inherit;
  cursor: pointer;
  box-shadow: 0 6px 16px rgba(37, 99, 235, 0.07);
  transition: transform 0.18s ease, border-color 0.18s ease, background 0.18s ease;
}
.token-btn svg { width: 17px; height: 17px; color: #1677ff; }
.token-btn:hover {
  transform: translateY(-1px);
  border-color: rgba(37, 99, 235, 0.36);
  background: #fff;
}

.token-hint {
  margin: -2px 2px 16px;
  font-size: 11.5px;
  line-height: 1.65;
  color: #7d97b8;
}

.register-line {
  margin-top: 14px;
  text-align: center;
  font-size: 12.5px;
  color: #6b86a8;
}
.mode-switch {
  margin-top: 12px;
  text-align: center;
  font-size: 12.5px;
  color: #6b86a8;
}

.panel-tip {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  margin-top: 20px;
  font-size: 11.5px;
  color: #8aa1bd;
  text-align: center;
}
.panel-tip svg { width: 14px; height: 14px; flex-shrink: 0; color: #6f93bd; }

/* 邮箱验证码登录提示 / 找回密码 */
.email-login-tip {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 12px;
  margin-bottom: 16px;
  border-radius: 12px;
  background: rgba(22, 119, 255, 0.07);
  border: 1px solid rgba(22, 119, 255, 0.16);
  font-size: 12.5px;
  line-height: 1.6;
  color: #4d6b93;
}
.email-login-tip svg {
  width: 16px;
  height: 16px;
  flex-shrink: 0;
  margin-top: 2px;
  color: #1677ff;
}
.code-row { display: flex; gap: 10px; width: 100%; }
.code-row .el-input { flex: 1; min-width: 0; }
.code-btn {
  flex-shrink: 0;
  min-width: 112px;
  height: 48px;
  padding: 0 14px;
  border-radius: 12px;
  border: 1px solid rgba(37, 99, 235, 0.18);
  background: #fff;
  color: #1677ff;
  font-size: 13px;
  font-weight: 600;
  font-family: inherit;
  cursor: pointer;
  transition: background 0.18s ease, border-color 0.18s ease;
}
.code-btn:hover:not(:disabled) { background: #f3f9ff; border-color: rgba(37, 99, 235, 0.4); }
.code-btn:disabled { color: #a4b7d1; cursor: not-allowed; background: #f4f8ff; }

.reset-tip {
  font-size: 13px;
  color: #6b86a8;
  margin-bottom: 16px;
  line-height: 1.6;
}
.reset-form :deep(.el-form-item) { margin-bottom: 16px; }

/* ===== 页脚 ===== */
.login-foot {
  position: relative;
  z-index: 1;
  margin-top: 18px;
  font-size: 11.5px;
  letter-spacing: 0.02em;
  color: #6f8cae;
  text-align: center;
}
.login-foot :deep(p) { margin: 0; }
.login-foot :deep(a) { color: inherit; text-decoration: none; }
.login-foot :deep(a:hover) { color: #1677ff; text-decoration: underline; }
.login-foot :deep(img) { max-height: 16px; vertical-align: middle; }

/* ===== 响应式 ===== */
@media (max-width: 960px) {
  .login-shell {
    max-width: 440px;
    grid-template-columns: 1fr;
    border-radius: 24px;
  }
  .login-hero { display: none; }
  .panel-brand { display: flex; }
  .login-panel { padding: 34px 26px 28px; }
  .login-page { padding: 24px 16px 18px; }
}
@media (max-width: 480px) {
  .panel-head h2 { font-size: 23px; }
  .login-panel { padding: 30px 20px 24px; }
}
</style>
