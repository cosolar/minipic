<template>
  <div class="register-page">
    <span class="bg-orb orb-a"></span>
    <span class="bg-orb orb-b"></span>

    <div class="register-shell">
      <!-- 品牌展示区 -->
      <section class="reg-hero">
        <span class="hero-orb hero-orb-a"></span>
        <span class="hero-orb hero-orb-b"></span>

        <div class="hero-brand">
          <span class="hero-mark" :class="{ 'has-logo': siteInfo.site_logo }">
            <img v-if="siteInfo.site_logo" :src="siteInfo.site_logo" alt="logo" class="hero-logo" />
            <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <rect x="3" y="5" width="18" height="14" rx="3" />
              <path d="M3 15.5l4.5-4 3.5 3 3-2.5 7 5" />
              <circle cx="8.6" cy="9.4" r="1.3" fill="currentColor" stroke="none" />
            </svg>
          </span>
          <span class="hero-brand-text">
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

        <span class="hero-badge">免费注册 · 即开即用</span>
        <h1>创建你的<br /><span class="hero-grad">专属图床账号</span></h1>
        <p class="hero-desc">
          注册后立即拥有个人图片空间，支持拖拽上传、自动缩略图与 WebP、相册收藏、外链复制与 S3 协议接入。
        </p>

        <ul class="hero-points">
          <li>
            <span class="point-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="3" /><path d="M3 16l5-4.5 4 3.5 3-2.5 6 4.5" /><circle cx="8.5" cy="8.5" r="1.5" /></svg>
            </span>
            <span><b>个人图片空间</b><em>图片仅自己可见，外链随时分享</em></span>
          </li>
          <li>
            <span class="point-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M13 2L3 14h7l-1 8 10-12h-7l1-8z" /></svg>
            </span>
            <span><b>自动变体与压缩</b><em>上传即生成缩略图与 WebP，加载更快</em></span>
          </li>
          <li>
            <span class="point-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 17l6-6-6-6" /><path d="M12 19h8" /></svg>
            </span>
            <span><b>S3 协议与开放 API</b><em>PicGo、Halo 等客户端可直接接入</em></span>
          </li>
        </ul>

        <div class="hero-foot">
          <span>已有账号？</span>
          <button type="button" class="hero-login-btn" @click="goLogin">立即登录</button>
        </div>
      </section>

      <!-- 注册表单 -->
      <section class="reg-panel">
        <div class="panel-head">
          <span class="panel-eyebrow">SIGN UP</span>
          <h2>创建账号</h2>
          <p>{{ emailMode ? '使用邮箱接收验证码，快速完成注册' : '填写用户名与密码，创建你的个人账号' }}</p>
        </div>

        <div v-if="!siteInfo.register_enabled" class="reg-closed">
          <h3>自助注册已关闭</h3>
          <p>当前站点暂未开放自助注册，请联系管理员开通账号。</p>
          <el-button type="primary" size="large" class="submit-btn" @click="goLogin">返回登录</el-button>
        </div>

        <template v-else>
        <el-form ref="formRef" :model="form" :rules="rules" class="reg-form" @submit.prevent="handleSubmit">
          <template v-if="emailMode">
            <el-form-item prop="email">
              <el-input v-model="form.email" placeholder="请输入邮箱" size="large" autocomplete="email" @keyup.enter="handleSubmit">
                <template #prefix>
                  <svg class="input-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M3 7l9 6 9-6" /></svg>
                </template>
              </el-input>
            </el-form-item>
            <el-form-item prop="code">
              <div class="code-row">
                <el-input v-model="form.code" placeholder="6 位邮箱验证码" size="large" maxlength="6" autocomplete="one-time-code" @keyup.enter="handleSubmit">
                  <template #prefix>
                    <svg class="input-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6l7-3z" /><path d="M9 12l2 2 4-4" /></svg>
                  </template>
                </el-input>
                <button type="button" class="code-btn" :disabled="codeSending || codeCountdown > 0" @click="handleSendCode">
                  {{ codeCountdown > 0 ? `${codeCountdown}s 后重发` : codeSending ? '发送中...' : '获取验证码' }}
                </button>
              </div>
            </el-form-item>
          </template>
          <template v-else>
            <el-form-item prop="username">
              <el-input v-model="form.username" placeholder="用户名" size="large" autocomplete="off" @keyup.enter="handleSubmit">
                <template #prefix>
                  <svg class="input-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" /><circle cx="12" cy="7" r="4" /></svg>
                </template>
              </el-input>
            </el-form-item>
            <el-form-item prop="nickname">
              <el-input v-model="form.nickname" placeholder="昵称（选填）" size="large" maxlength="128" @keyup.enter="handleSubmit">
                <template #prefix>
                  <svg class="input-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9" /><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4Z" /></svg>
                </template>
              </el-input>
            </el-form-item>
          </template>

          <el-form-item prop="password">
            <el-input v-model="form.password" type="password" placeholder="密码（至少 6 位）" size="large" show-password autocomplete="new-password" @keyup.enter="handleSubmit">
              <template #prefix>
                <svg class="input-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2" /><path d="M7 11V7a5 5 0 0 1 10 0v4" /></svg>
              </template>
            </el-input>
            <div v-if="form.password" class="pwd-meter">
              <div class="pwd-bars">
                <span v-for="i in 3" :key="i" class="pwd-bar" :class="[i <= pwdScore ? 'is-active' : '', 'level-' + pwdScore]" />
              </div>
              <span class="pwd-label" :class="'level-' + pwdScore">密码强度：{{ pwdLabel }}</span>
            </div>
          </el-form-item>

          <el-form-item prop="confirmPassword">
            <el-input v-model="form.confirmPassword" type="password" placeholder="确认密码" size="large" show-password autocomplete="new-password" @keyup.enter="handleSubmit">
              <template #prefix>
                <svg class="input-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2" /><path d="M7 11V7a5 5 0 0 1 10 0v4" /></svg>
              </template>
            </el-input>
          </el-form-item>

          <el-form-item prop="captchaCode">
            <div class="captcha-row">
              <el-input v-model="form.captchaCode" placeholder="图形验证码" size="large" maxlength="4" autocomplete="off" @keyup.enter="handleSubmit" />
              <button type="button" class="captcha-box" title="点击刷新验证码" @click="refreshCaptcha">
                <img v-if="captchaImage" :src="captchaImage" alt="图形验证码" />
                <span v-else class="captcha-loading">加载中</span>
              </button>
            </div>
          </el-form-item>

          <el-button type="primary" size="large" :loading="loading" class="submit-btn" @click="handleSubmit">
            创建账号
          </el-button>
        </el-form>

        <div class="panel-foot">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9" /><path d="M12 11v5" /><path d="M12 7.5h.01" /></svg>
          <span v-if="emailMode">验证码将发送至你的邮箱，10 分钟内有效；登录时可直接使用邮箱</span>
          <span v-else>注册即创建个人空间，图片仅自己可见，外链地址可直接访问</span>
        </div>
        </template>

        <div class="mode-switch">
          已有账号？<button type="button" class="mode-link" @click="goLogin">返回登录</button>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, ref, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { message } from '../utils/message'
import { register, sendCode, fetchCaptcha } from '../utils/auth'
import { siteInfo, loadSiteInfo, subtitleAlignStyle } from '../utils/site'

const router = useRouter()
const formRef = ref(null)
const loading = ref(false)
const codeSending = ref(false)
const codeCountdown = ref(0)
const captchaId = ref('')
const captchaImage = ref('')
let countdownTimer = null

const emailMode = computed(() => siteInfo.email_verify_enabled)

const form = reactive({
  username: '',
  nickname: '',
  email: '',
  code: '',
  password: '',
  confirmPassword: '',
  captchaCode: ''
})

function refreshCaptcha() {
  form.captchaCode = ''
  try {
    fetchCaptcha().then((data) => {
      captchaId.value = data.captcha_id || ''
      captchaImage.value = data.image || ''
    }).catch(() => {
      captchaId.value = ''
      captchaImage.value = ''
    })
  } catch {
    captchaId.value = ''
    captchaImage.value = ''
  }
}

const rules = computed(() => {
  const pwdRules = [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 6, max: 128, message: '密码长度需为 6-128 位', trigger: 'blur' }
  ]
  const confirmRules = [
    { required: true, message: '请再次输入密码', trigger: 'blur' },
    {
      validator: (_rule, value, callback) => {
        if (value !== form.password) callback(new Error('两次输入的密码不一致'))
        else callback()
      },
      trigger: 'blur'
    }
  ]
  const captchaRules = [
    { required: true, message: '请输入图形验证码', trigger: 'blur' },
    { min: 4, max: 4, message: '图形验证码为 4 位', trigger: 'blur' }
  ]
  if (emailMode.value) {
    return {
      email: [
        { required: true, message: '请输入邮箱', trigger: 'blur' },
        { type: 'email', message: '邮箱格式不正确', trigger: 'blur' }
      ],
      code: [
        { required: true, message: '请输入邮箱验证码', trigger: 'blur' },
        { pattern: /^\d{6}$/, message: '请输入 6 位数字验证码', trigger: 'blur' }
      ],
      password: pwdRules,
      confirmPassword: confirmRules,
      captchaCode: captchaRules
    }
  }
  return {
    username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
    password: pwdRules,
    confirmPassword: confirmRules,
    captchaCode: captchaRules
  }
})

const pwdScore = computed(() => {
  const v = form.password || ''
  if (!v) return 0
  let score = 0
  if (v.length >= 6) score += 1
  if (v.length >= 10) score += 1
  if (/[A-Za-z]/.test(v) && /\d/.test(v)) score += 1
  if (/[^A-Za-z0-9]/.test(v)) score += 1
  return Math.min(3, Math.max(1, score))
})
const pwdLabel = computed(() => ['', '弱', '中', '强'][pwdScore.value])

function startCountdown(seconds = 60) {
  codeCountdown.value = seconds
  if (countdownTimer) clearInterval(countdownTimer)
  countdownTimer = setInterval(() => {
    codeCountdown.value -= 1
    if (codeCountdown.value <= 0) {
      clearInterval(countdownTimer)
      countdownTimer = null
    }
  }, 1000)
}

async function handleSendCode() {
  if (codeSending.value || codeCountdown.value > 0) return
  const email = (form.email || '').trim()
  if (!email) {
    message.error('请先输入邮箱')
    return
  }
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
    message.error('邮箱格式不正确')
    return
  }
  codeSending.value = true
  try {
    await sendCode(email)
    message.success('验证码已发送，请查收邮箱')
    startCountdown(60)
  } catch (e) {
    message.error('发送失败：' + (e.message || e))
  } finally {
    codeSending.value = false
  }
}

function goLogin() {
  router.push('/login')
}

async function handleSubmit() {
  if (loading.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  loading.value = true
  try {
    if (emailMode.value) {
      const email = form.email.trim()
      await register('', form.password, '', email, form.code.trim(), captchaId.value, form.captchaCode)
      message.success('注册成功，请使用邮箱登录')
      router.push('/login')
    } else {
      const username = form.username.trim()
      await register(username, form.password, form.nickname, '', '', captchaId.value, form.captchaCode)
      message.success('注册成功，请登录')
      router.push('/login')
    }
  } catch (e) {
    message.error('注册失败：' + (e.message || e))
    refreshCaptcha()
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  loadSiteInfo()
  refreshCaptcha()
})

onBeforeUnmount(() => {
  if (countdownTimer) clearInterval(countdownTimer)
})
</script>

<style scoped>
.register-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 28px 20px;
  position: relative;
  z-index: 1;
  overflow: hidden;
}
.bg-orb {
  position: fixed;
  border-radius: 50%;
  filter: blur(90px);
  pointer-events: none;
  z-index: -1;
  opacity: 0.55;
}
.orb-a {
  width: 420px;
  height: 420px;
  top: -160px;
  left: -120px;
  background: rgba(56, 189, 248, 0.35);
}
.orb-b {
  width: 380px;
  height: 380px;
  bottom: -150px;
  right: -100px;
  background: rgba(129, 140, 248, 0.32);
}

.register-shell {
  width: 100%;
  max-width: 1000px;
  display: grid;
  grid-template-columns: 0.92fr 1.08fr;
  border-radius: 28px;
  overflow: hidden;
  border: 1px solid var(--border-default);
  background: var(--surface-glass);
  backdrop-filter: blur(22px) saturate(150%);
  -webkit-backdrop-filter: blur(22px) saturate(150%);
  box-shadow: var(--shadow-lg);
  animation: shell-in 0.45s cubic-bezier(0.22, 1, 0.36, 1) both;
}
@keyframes shell-in {
  from { opacity: 0; transform: translateY(16px) scale(0.985); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}

/* ===== 品牌展示区 ===== */
.reg-hero {
  position: relative;
  overflow: hidden;
  padding: 40px 36px 34px;
  display: flex;
  flex-direction: column;
  color: #fff;
  background: linear-gradient(155deg, #1d4ed8 0%, #0ea5e9 55%, #2563eb 100%);
  isolation: isolate;
}
.hero-orb {
  position: absolute;
  border-radius: 50%;
  filter: blur(52px);
  pointer-events: none;
  z-index: -1;
}
.hero-orb-a {
  width: 280px;
  height: 280px;
  top: -100px;
  right: -80px;
  background: rgba(125, 211, 252, 0.55);
}
.hero-orb-b {
  width: 240px;
  height: 240px;
  bottom: -110px;
  left: -80px;
  background: rgba(196, 181, 253, 0.42);
}

.hero-brand {
  display: flex;
  align-items: center;
  gap: 11px;
}
.hero-mark {
  width: 40px;
  height: 40px;
  border-radius: 13px;
  display: grid;
  place-items: center;
  overflow: hidden;
  background: rgba(255, 255, 255, 0.16);
  border: 1px solid rgba(255, 255, 255, 0.28);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.3);
  backdrop-filter: blur(6px);
}
.hero-mark svg { width: 22px; height: 22px; }
.hero-mark.has-logo {
  background: transparent;
  border-color: transparent;
  box-shadow: none;
  backdrop-filter: none;
  -webkit-backdrop-filter: none;
}
.hero-mark.has-logo .hero-logo { object-fit: contain; }
.hero-logo { width: 100%; height: 100%; object-fit: cover; display: block; }
.hero-brand-text { display: inline-grid; grid-template-columns: max-content; line-height: 1.15; min-width: 0; }
.hero-brand-text b { font-size: 19px; font-weight: 700; letter-spacing: 1px; }
.hero-brand-text em {
  display: block;
  min-width: 0;
  font-style: normal;
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.22em;
  opacity: 0.68;
  margin-top: 3px;
  white-space: nowrap;
}
.hero-brand-text em.is-justify {
  display: flex;
  justify-content: space-between;
  letter-spacing: 0;
}
.hero-brand-text em.is-justify .subtitle-char {
  flex: 0 0 auto;
  white-space: pre;
}

.hero-badge {
  align-self: flex-start;
  margin-top: 30px;
  padding: 5px 12px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.5px;
  color: #e0f2fe;
  background: rgba(255, 255, 255, 0.14);
  border: 1px solid rgba(255, 255, 255, 0.22);
  backdrop-filter: blur(8px);
}

.reg-hero h1 {
  margin-top: 14px;
  font-size: 30px;
  font-weight: 700;
  line-height: 1.32;
  letter-spacing: 0.5px;
}
.hero-grad {
  background: linear-gradient(100deg, #ffffff, #c7d2fe 45%, #a5f3fc);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.hero-desc {
  margin-top: 14px;
  font-size: 13px;
  line-height: 1.75;
  color: rgba(255, 255, 255, 0.82);
  max-width: 340px;
}

.hero-points {
  list-style: none;
  margin: 26px 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.hero-points li {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 11px 13px;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.1);
  border: 1px solid rgba(255, 255, 255, 0.16);
  backdrop-filter: blur(8px);
  transition: transform 0.2s ease, background 0.2s ease;
}
.hero-points li:hover {
  transform: translateX(3px);
  background: rgba(255, 255, 255, 0.16);
}
.point-icon {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  background: rgba(255, 255, 255, 0.16);
  border: 1px solid rgba(255, 255, 255, 0.2);
}
.point-icon svg { width: 17px; height: 17px; }
.hero-points li > span:last-child { display: flex; flex-direction: column; gap: 2px; }
.hero-points b { font-size: 13px; font-weight: 600; }
.hero-points em {
  font-style: normal;
  font-size: 11px;
  color: rgba(255, 255, 255, 0.72);
  line-height: 1.5;
}

.hero-foot {
  margin-top: auto;
  padding-top: 26px;
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.78);
}
.hero-login-btn {
  border: 1px solid rgba(255, 255, 255, 0.32);
  background: rgba(255, 255, 255, 0.12);
  color: #fff;
  border-radius: 999px;
  padding: 5px 14px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.18s ease;
  backdrop-filter: blur(8px);
}
.hero-login-btn:hover {
  background: rgba(255, 255, 255, 0.24);
  transform: translateY(-1px);
}

/* ===== 图形验证码 ===== */
.captcha-row {
  display: flex;
  gap: 10px;
  width: 100%;
}
.captcha-row .el-input { flex: 1; min-width: 0; }
.captcha-box {
  width: 118px;
  height: 44px;
  flex-shrink: 0;
  padding: 0;
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid var(--border-subtle);
  background: #f2f7ff;
  cursor: pointer;
  display: grid;
  place-items: center;
  transition: border-color 0.18s ease, transform 0.18s ease;
}
.captcha-box:hover {
  border-color: var(--border-accent, rgba(37, 99, 235, 0.45));
  transform: translateY(-1px);
}
.captcha-box img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.captcha-loading { font-size: 12px; color: #64748b; }

/* ===== 注册已关闭 ===== */
.reg-closed {
  padding: 28px 6px 10px;
  text-align: center;
}
.reg-closed h3 {
  font-size: 18px;
  font-weight: 700;
  color: var(--text-primary);
  margin-bottom: 10px;
}
.reg-closed p {
  font-size: 13px;
  color: var(--text-tertiary);
  line-height: 1.7;
  margin-bottom: 22px;
}

/* ===== 注册表单区 ===== */
.reg-panel {
  padding: 38px 42px 32px;
  display: flex;
  flex-direction: column;
  background: var(--bg-surface, transparent);
}
.panel-head { margin-bottom: 22px; }
.panel-eyebrow {
  display: inline-block;
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.2em;
  color: var(--accent-light, #2563eb);
  margin-bottom: 6px;
}
.panel-head h2 {
  font-size: 25px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: 0.3px;
}
.panel-head p {
  margin-top: 6px;
  font-size: 13px;
  color: var(--text-tertiary);
  line-height: 1.6;
}

.reg-form :deep(.el-form-item) { margin-bottom: 17px; }
.reg-form :deep(.el-input__wrapper) {
  border-radius: 12px;
  padding: 3px 14px;
  background: var(--bg-elevated, rgba(255, 255, 255, 0.04));
  box-shadow: 0 0 0 1px var(--border-subtle) inset;
  transition: box-shadow 0.18s ease, background 0.18s ease;
}
.reg-form :deep(.el-input__wrapper:hover) {
  box-shadow: 0 0 0 1px var(--border-default, rgba(148, 163, 184, 0.4)) inset;
}
.reg-form :deep(.el-input__wrapper.is-focus) {
  box-shadow: 0 0 0 1.5px var(--accent-light, #2563eb) inset, 0 0 0 4px rgba(37, 99, 235, 0.12);
}
.reg-form :deep(.el-input__inner) {
  height: 42px;
  font-size: 14px;
}
.input-icon {
  width: 17px;
  height: 17px;
  color: var(--text-tertiary);
  flex-shrink: 0;
}

.code-row {
  display: flex;
  gap: 10px;
  width: 100%;
}
.code-row .el-input { flex: 1; min-width: 0; }
.code-btn {
  flex-shrink: 0;
  min-width: 116px;
  height: 48px;
  padding: 0 14px;
  border-radius: 12px;
  border: 1px solid rgba(37, 99, 235, 0.25);
  background: rgba(37, 99, 235, 0.08);
  color: var(--accent-light, #2563eb);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.18s ease;
  white-space: nowrap;
}
.code-btn:hover:not(:disabled) {
  background: rgba(37, 99, 235, 0.16);
  transform: translateY(-1px);
}
.code-btn:disabled { opacity: 0.6; cursor: not-allowed; }

.pwd-meter {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  margin-top: 8px;
}
.pwd-bars {
  display: flex;
  gap: 5px;
  flex: 1;
}
.pwd-bar {
  height: 4px;
  flex: 1;
  border-radius: 999px;
  background: var(--border-subtle);
  transition: background 0.2s ease;
}
.pwd-bar.is-active.level-1 { background: #f59e0b; }
.pwd-bar.is-active.level-2 { background: #38bdf8; }
.pwd-bar.is-active.level-3 { background: #22c55e; }
.pwd-label { font-size: 11.5px; color: var(--text-tertiary); }
.pwd-label.level-1 { color: #d97706; }
.pwd-label.level-2 { color: #0284c7; }
.pwd-label.level-3 { color: #16a34a; }

.reg-form .submit-btn {
  width: 100%;
  height: 48px;
  margin-top: 4px;
  border: none;
  border-radius: 12px;
  font-size: 15px;
  font-weight: 600;
  letter-spacing: 2px;
  background: var(--grad-brand, linear-gradient(135deg, #2563eb, #0ea5e9));
  box-shadow: 0 10px 24px -10px rgba(37, 99, 235, 0.65);
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}
.reg-form .submit-btn:hover {
  transform: translateY(-1px);
  box-shadow: 0 14px 28px -10px rgba(37, 99, 235, 0.75);
}

.panel-foot {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-top: 18px;
  padding: 10px 12px;
  border-radius: 12px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
  font-size: 12px;
  color: var(--text-tertiary);
  line-height: 1.6;
}
.panel-foot svg {
  width: 15px;
  height: 15px;
  flex-shrink: 0;
  margin-top: 2px;
  color: var(--accent-light, #2563eb);
}
.mode-switch {
  margin-top: 16px;
  text-align: center;
  font-size: 13px;
  color: var(--text-tertiary);
}
.mode-link {
  border: none;
  background: none;
  padding: 0 2px;
  color: var(--accent-light, #2563eb);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
}
.mode-link:hover { text-decoration: underline; }

@media (max-width: 860px) {
  .register-shell {
    grid-template-columns: 1fr;
    max-width: 520px;
  }
  .reg-hero { padding: 26px 24px 22px; }
  .hero-badge { margin-top: 18px; }
  .reg-hero h1 { font-size: 23px; }
  .hero-desc, .hero-points, .hero-foot { display: none; }
  .reg-panel { padding: 26px 24px 26px; }
}
</style>
