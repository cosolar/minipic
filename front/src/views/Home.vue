<template>
  <div class="layout">
    <!-- ===== 左侧边栏 ===== -->
    <aside class="sidebar" :class="{ collapsed: sidebarCollapsed }">
      <router-link to="/dashboard" class="brand">
        <span class="brand-mark" :class="{ 'has-logo': siteInfo.site_logo }">
          <img v-if="siteInfo.site_logo" :src="siteInfo.site_logo" alt="logo" class="brand-logo" />
          <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <rect x="3" y="5" width="18" height="14" rx="3" />
            <path d="M3 15.5l4.5-4 3.5 3 3-2.5 7 5" />
            <circle cx="8.6" cy="9.4" r="1.3" fill="currentColor" stroke="none" />
          </svg>
        </span>
        <span class="brand-text">
          <span class="brand-name">{{ siteInfo.site_name }}</span>
          <span
            class="brand-sub"
            :class="{ 'is-justify': siteInfo.site_subtitle_align === 'justify' }"
            :style="subtitleAlignStyle(siteInfo.site_subtitle_align)"
          >
            <template v-if="siteInfo.site_subtitle_align === 'justify'">
              <span v-for="(ch, i) in siteInfo.site_subtitle.split('')" :key="i" class="subtitle-char">{{ ch }}</span>
            </template>
            <template v-else>{{ siteInfo.site_subtitle }}</template>
          </span>
        </span>
      </router-link>

      <nav class="side-nav">
        <div v-for="group in navGroups" :key="group.title" class="nav-group">
          <div class="nav-group-title">{{ group.title }}</div>
          <router-link
            v-for="item in group.items"
            :key="item.key"
            :to="item.to"
            class="nav-item"
            :class="{ active: currentKey === item.key }"
            :title="item.label"
          >
            <span class="nav-icon" :class="'is-' + (item.tone || 'blue')">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                <path v-for="d in item.icon" :key="d" :d="d" />
              </svg>
            </span>
            <span class="nav-label">{{ item.label }}</span>
          </router-link>
        </div>
      </nav>

      <div class="sidebar-foot">
        <span class="foot-pill">
          <span class="status-dot"></span>
          <span class="sidebar-foot-text">服务在线</span>
        </span>
        <span class="sidebar-foot-right">
          <button
            v-if="isDesktopEnv && desktopUpdate.available"
            type="button"
            class="foot-update"
            :class="{ 'is-downloading': desktopUpdate.downloading }"
            :title="desktopUpdate.downloading ? `正在下载新版本 ${desktopUpdate.progress}%` : `发现新版本 v${desktopUpdate.version}，点击下载更新`"
            @click="handleUpdate"
          >
            <svg v-if="!desktopUpdate.downloading" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M12 3v12" />
              <path d="M7 11l5 5 5-5" />
              <path d="M5 20h14" />
            </svg>
            <span v-else class="foot-update-spinner"></span>
          </button>
          <button v-if="isDesktopEnv" type="button" class="foot-server" title="切换服务器" @click="desktopUi.openSetup()">服务器</button>
        </span>
      </div>
    </aside>

    <!-- ===== 右侧主区域 ===== -->
    <div class="main">
      <header class="navbar">
        <div class="navbar-left">
          <button class="sidebar-toggle" :title="sidebarCollapsed ? '展开侧边栏' : '收起侧边栏'" @click="sidebarCollapsed = !sidebarCollapsed">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <line x1="3" y1="6" x2="21" y2="6" />
              <line x1="3" y1="12" x2="21" y2="12" />
              <line x1="3" y1="18" x2="21" y2="18" />
            </svg>
          </button>
          <nav class="crumbs" aria-label="面包屑">
            <span class="crumb-section">{{ currentGroup }}</span>
            <svg class="crumb-sep" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <polyline points="9 6 15 12 9 18" />
            </svg>
            <span class="crumb-page">{{ pageTitle }}</span>
            <span v-if="pageSubtitle" class="crumb-sub">{{ pageSubtitle }}</span>
          </nav>
        </div>

        <div class="top-actions">
          <button class="icon-action" :title="currentTheme === 'dark' ? '切换到浅色主题' : '切换到深色主题'" @click="toggleTheme">
            <svg v-if="currentTheme === 'dark'" viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" /></svg>
            <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4.5" /><line x1="12" y1="2" x2="12" y2="4.5" /><line x1="12" y1="19.5" x2="12" y2="22" /><line x1="4.9" y1="4.9" x2="6.7" y2="6.7" /><line x1="17.3" y1="17.3" x2="19.1" y2="19.1" /><line x1="2" y1="12" x2="4.5" y2="12" /><line x1="19.5" y1="12" x2="22" y2="12" /><line x1="4.9" y1="19.1" x2="6.7" y2="17.3" /><line x1="17.3" y1="6.7" x2="19.1" y2="4.9" /></svg>
          </button>

          <a
            class="icon-action github-action"
            href="https://github.com/cosolar/minipic"
            target="_blank"
            rel="noopener noreferrer"
            title="开源项目 · GitHub"
            aria-label="开源项目 GitHub 仓库"
          >
            <svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82a7.42 7.42 0 0 1 2-.27c.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8Z" /></svg>
          </a>

          <!-- 用户胶囊下拉 -->
          <el-dropdown trigger="click" @command="onUserCommand" placement="bottom-end">
            <button class="user-chip" type="button">
              <span class="avatar" :class="{ 'has-img': !!userInfo.avatar }">
                <img v-if="userInfo.avatar" :src="userInfo.avatar" alt="头像" />
                <template v-else>{{ userInitial }}</template>
              </span>
              <span class="user-meta">
                <span class="user-name">{{ userInfo.nickname || userInfo.username || '用户' }}</span>
                <span class="user-role">{{ userInfo.role === 'admin' ? '管理员' : '普通用户' }}</span>
              </span>
              <svg class="user-caret" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9" /></svg>
            </button>
            <template #dropdown>
              <el-dropdown-menu>
                <div class="dropdown-user-info">
                  <span class="dropdown-avatar" :class="{ 'has-img': !!userInfo.avatar }">
                    <img v-if="userInfo.avatar" :src="userInfo.avatar" alt="头像" />
                    <template v-else>{{ userInitial }}</template>
                  </span>
                  <span class="dropdown-user-text">
                    <span class="dropdown-username">{{ userInfo.nickname || userInfo.username || '用户' }}</span>
                    <span class="dropdown-role">{{ userInfo.role === 'admin' ? '管理员' : '普通用户' }} · {{ userInfo.username || '-' }}</span>
                  </span>
                </div>
                <el-dropdown-item command="center">
                  <span class="dd-item">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4" /><path d="M4 21a8 8 0 0 1 16 0" /></svg>
                    个人中心
                  </span>
                </el-dropdown-item>
                <el-dropdown-item command="password">
                  <span class="dd-item">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2" /><path d="M7 11V7a5 5 0 0 1 10 0v4" /></svg>
                    修改密码
                  </span>
                </el-dropdown-item>
                <el-dropdown-item divided command="logout">
                  <span class="dd-item is-danger">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4" /><polyline points="16 17 21 12 16 7" /><line x1="21" y1="12" x2="9" y2="12" /></svg>
                    退出登录
                  </span>
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </header>

      <!-- ===== 内容区 ===== -->
      <main class="content">
        <router-view v-slot="{ Component }">
          <transition name="page-fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </main>

      <footer v-if="footerHtml" class="footer" v-html="footerHtml"></footer>
    </div>

    <!-- ===== 修改密码弹窗 ===== -->
    <el-dialog v-model="passwordVisible" title="修改密码" width="420px" :close-on-click-modal="false" class="profile-dialog">
      <el-form :model="passwordForm" label-width="80px" @submit.prevent>
        <el-form-item label="原密码">
          <el-input v-model="passwordForm.old_password" type="password" show-password placeholder="输入当前密码" />
        </el-form-item>
        <el-form-item label="新密码">
          <el-input v-model="passwordForm.new_password" type="password" show-password placeholder="输入新密码（至少6位）" />
        </el-form-item>
        <el-form-item label="确认密码">
          <el-input v-model="passwordForm.confirm_password" type="password" show-password placeholder="再次输入新密码" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="passwordVisible = false">取消</el-button>
        <el-button type="primary" :loading="passwordLoading" @click="savePassword">保存</el-button>
      </template>
    </el-dialog>

    <!-- ===== 邮箱验证码登录后引导修改密码（免原密码） ===== -->
    <el-dialog v-model="ticketPwVisible" title="设置新密码" width="420px" :close-on-click-modal="false" class="profile-dialog">
      <div class="ticket-pw-tip">你刚刚通过邮箱验证码登录，无需输入原密码，直接设置新密码即可。</div>
      <el-form :model="ticketPwForm" label-width="80px" @submit.prevent>
        <el-form-item label="新密码">
          <el-input v-model="ticketPwForm.new_password" type="password" show-password placeholder="输入新密码（至少6位）" />
        </el-form-item>
        <el-form-item label="确认密码">
          <el-input v-model="ticketPwForm.confirm_password" type="password" show-password placeholder="再次输入新密码" @keyup.enter="saveTicketPassword" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="ticketPwVisible = false">暂不修改</el-button>
        <el-button type="primary" :loading="ticketPwLoading" @click="saveTicketPassword">保存新密码</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { message } from '../utils/message'
import { logout, isAuthenticated, changePasswordByTicket } from '../utils/auth'
import { ElMessageBox } from 'element-plus'
import { getInitialTheme, setThemePreference } from '../utils/theme'
import { siteInfo, loadSiteInfo, subtitleAlignStyle, footerHtml } from '../utils/site'
import { apiFetch } from '../utils/api'
import { isDesktop, desktopUi } from '../utils/desktop'
import { desktopUpdate, installPendingUpdate } from '../utils/desktopBridge'

const isDesktopEnv = isDesktop()

const route = useRoute()
const router = useRouter()
const currentTheme = ref('dark')
const sidebarCollapsed = ref(localStorage.getItem('minipic_sidebar_collapsed') === '1')

// ===== 用户信息 =====
const userInfo = ref({ username: '', nickname: '', role: '', avatar: '' })
const userInitial = computed(() =>
  ((userInfo.value.nickname || userInfo.value.username || '?').charAt(0)).toUpperCase()
)

const passwordVisible = ref(false)
const passwordLoading = ref(false)
const passwordForm = ref({ old_password: '', new_password: '', confirm_password: '' })

const ticketPwVisible = ref(false)
const ticketPwLoading = ref(false)
const ticketPwForm = ref({ new_password: '', confirm_password: '' })
let ticketPwTicket = ''

async function fetchUserInfo() {
  try {
    const data = await apiFetch('/api/auth/me')
    userInfo.value = data
  } catch (e) {
    // 静默失败，不影响主界面
  }
}

function onUserCommand(cmd) {
  if (cmd === 'center') goProfile()
  else if (cmd === 'password') openPassword()
  else if (cmd === 'logout') handleLogout()
}

function goProfile() {
  router.push('/profile')
}

function onUserUpdated(e) {
  if (e?.detail) userInfo.value = e.detail
}

function openPassword() {
  passwordForm.value = { old_password: '', new_password: '', confirm_password: '' }
  passwordVisible.value = true
}

async function savePassword() {
  if (!passwordForm.value.old_password) {
    message.warning('请输入原密码')
    return
  }
  if (passwordForm.value.new_password.length < 6) {
    message.warning('新密码至少 6 位')
    return
  }
  if (passwordForm.value.new_password !== passwordForm.value.confirm_password) {
    message.warning('两次输入的密码不一致')
    return
  }
  passwordLoading.value = true
  try {
    await apiFetch('/api/auth/password', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        old_password: passwordForm.value.old_password,
        new_password: passwordForm.value.new_password,
      }),
    })
    message.success('密码修改成功')
    passwordVisible.value = false
  } catch (e) {
    message.error('修改失败: ' + (e.message || e))
  } finally {
    passwordLoading.value = false
  }
}

function promptPasswordChange(ticket) {
  ElMessageBox.confirm('你刚刚通过邮箱验证码登录，是否现在修改登录密码？', '安全提示', {
    confirmButtonText: '修改密码',
    cancelButtonText: '暂不修改',
    type: 'info',
    distinguishCancelAndClose: true,
  })
    .then(() => {
      ticketPwTicket = ticket
      ticketPwForm.value = { new_password: '', confirm_password: '' }
      ticketPwVisible.value = true
    })
    .catch(() => {})
}

async function saveTicketPassword() {
  const f = ticketPwForm.value
  if (f.new_password.length < 6) {
    message.warning('新密码至少 6 位')
    return
  }
  if (f.new_password !== f.confirm_password) {
    message.warning('两次输入的密码不一致')
    return
  }
  ticketPwLoading.value = true
  try {
    await changePasswordByTicket(ticketPwTicket, f.new_password)
    message.success('密码修改成功')
    ticketPwVisible.value = false
  } catch (e) {
    message.error('修改失败: ' + (e.message || e))
  } finally {
    ticketPwLoading.value = false
  }
}

// ===== 侧边栏导航（分组：概览 / 资产 / 接入 / 系统） =====
const navGroups = computed(() => {
  const groups = [
    {
      title: '概览',
      items: [
        {
          key: 'dashboard', label: '工作台', tone: 'blue', to: '/dashboard',
          icon: ['M4 4h6.5v6.5H4z', 'M13.5 4H20v6.5h-6.5z', 'M4 13.5h6.5V20H4z', 'M13.5 13.5H20V20h-6.5z'],
        },
      ],
    },
    {
      title: '资产',
      items: [
        {
          key: 'upload', label: '图片上传', tone: 'blue', to: '/upload',
          icon: ['M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4', 'M17 8l-5-5-5 5', 'M12 3v12'],
        },
        {
          key: 'library', label: '我的图库', tone: 'cyan', to: '/library',
          icon: ['M3 5.5A2.5 2.5 0 0 1 5.5 3h13A2.5 2.5 0 0 1 21 5.5v13a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 18.5z', 'M3 16.2l4.6-4.4 3.6 3.4 3-2.8L21 17.8', 'M8.6 8.4h.01'],
        },
        {
          key: 'albums', label: '相册管理', tone: 'amber', to: '/albums',
          icon: ['M3 7.5A2.5 2.5 0 0 1 5.5 5h3.4a2 2 0 0 1 1.6.8l1 1.4h6.9A2.5 2.5 0 0 1 21 9.7v7.3a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17z'],
        },
        {
          key: 'shortlinks', label: '短链管理', tone: 'sky', to: '/short-links',
          icon: ['M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71', 'M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71'],
        },
        {
          key: 'tools', label: '图片工坊', tone: 'lime', to: '/tools',
          icon: ['M6 2v14a2 2 0 0 0 2 2h14', 'M18 22V8a2 2 0 0 0-2-2H2'],
        },
        {
          key: 'favorites', label: '收藏夹', tone: 'rose', to: '/favorites',
          icon: ['M12 3.4l2.6 5.4 5.9.8-4.3 4.2 1 5.9L12 17l-5.2 2.7 1-5.9L3.5 9.6l5.9-.8z'],
        },
        {
          key: 'trash', label: '回收站', tone: 'slate', to: '/trash',
          icon: ['M3 6h18', 'M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2', 'M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6', 'M10 11v6', 'M14 11v6'],
        },
      ],
    },
    {
      title: '接入',
      items: [
        {
          key: 'tokens', label: 'API 管理', tone: 'orange', to: '/tokens',
          icon: ['M4 17l6-6-6-6', 'M12 19h8'],
        },
        {
          key: 's3', label: 'S3 密钥', tone: 'sky', to: '/s3',
          icon: ['M18 10h-1.26A8 8 0 1 0 9 20h9a5 5 0 0 0 0-10z'],
        },
      ],
    },
  ]
  // 系统管理仅管理员可见：账号管理与平台级存储配置
  if (userInfo.value.role === 'admin') {
    groups.push({
      title: '系统',
      items: [
        {
          key: 'users', label: '用户管理', tone: 'rose', to: '/users',
          icon: ['M17 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2', 'M9.5 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z', 'M22 21v-2a4 4 0 0 0-3-3.87', 'M16 3.13a4 4 0 0 1 0 7.75'],
        },
        {
          key: 'storage', label: '存储配置', tone: 'teal', to: '/storage',
          icon: ['M4 4h16a1 1 0 0 1 1 1v4a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z', 'M4 14h16a1 1 0 0 1 1 1v4a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-4a1 1 0 0 1 1-1z', 'M7 7h.01', 'M7 17h.01'],
        },
        {
          key: 'settings', label: '系统设置', tone: 'slate', to: '/settings',
          icon: ['M4 21v-6.5', 'M4 10.5V3', 'M12 21v-9', 'M12 8V3', 'M20 21v-5', 'M20 12V3', 'M1.8 14.5h4.4', 'M9.8 8h4.4', 'M17.8 16h4.4'],
        },
        {
          key: 'audit', label: '审计日志', tone: 'amber', to: '/audit',
          icon: ['M9 11l3 3L22 4', 'M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11'],
        },
      ],
    })
  }
  return groups
})

const KEY_BY_ROUTE = {
  dashboard: 'dashboard',
  upload: 'upload',
  library: 'library',
  albums: 'albums',
  favorites: 'favorites',
  shortlinks: 'shortlinks',
  imagetools: 'tools',
  tokens: 'tokens',
  s3gateway: 's3',
  storage: 'storage',
  settings: 'settings',
  audit: 'audit',
  profile: 'profile',
}

const currentKey = computed(() => KEY_BY_ROUTE[(route.name || '').toLowerCase()] || '')
const currentGroup = computed(() => {
  if (currentKey.value === 'profile') return '账户'
  for (const group of navGroups.value) {
    if (group.items.some((it) => it.key === currentKey.value)) return group.title
  }
  return '概览'
})

const PAGE_META = {
  dashboard: { title: '工作台', sub: '图床运行概览与快捷入口' },
  upload: { title: '图片上传', sub: '拖拽批量上传，自动去重' },
  library: { title: '我的图库', sub: '按存储桶管理全部图片资产' },
  albums: { title: '相册管理', sub: '按主题整理图片资产' },
  favorites: { title: '收藏夹', sub: '标记常用图片，随时取用' },
  shortlinks: { title: '短链管理', sub: '集中管理已生成的短链，支持复制与删除' },
  imagetools: { title: '图片工坊', sub: '在线压缩、格式转换与尺寸调整' },
  tools: { title: '图片工坊', sub: '在线压缩、格式转换与尺寸调整' },
  tokens: { title: 'API 管理', sub: '接口上传与访问凭证' },
  s3gateway: { title: 'S3 密钥', sub: '接入地址、密钥与客户端配置' },
  s3: { title: 'S3 密钥', sub: '接入地址、密钥与客户端配置' },
  storage: { title: '存储配置', sub: '平台对象存储与存储桶' },
  settings: { title: '系统设置', sub: '站点策略与防盗链' },
  audit: { title: '审计日志', sub: '关键操作与登录记录' },
  profile: { title: '个人中心', sub: '管理头像、昵称与账号资料' },
}

const pageTitle = computed(() => route.meta.title || PAGE_META[(route.name || '').toLowerCase()]?.title || '工作台')
const pageSubtitle = computed(() => route.meta.sub || PAGE_META[(route.name || '').toLowerCase()]?.sub || '')

watch(sidebarCollapsed, (v) => {
  localStorage.setItem('minipic_sidebar_collapsed', v ? '1' : '0')
})

// 非管理员访问系统页面时回退工作台
watch(() => userInfo.value.role, (role) => {
  if (role && role !== 'admin' && route.meta.admin) {
    router.replace('/dashboard')
  }
})

onMounted(() => {
  loadSiteInfo()
  if (!isAuthenticated()) {
    router.push('/login')
    return
  }
  currentTheme.value = getInitialTheme()
  fetchUserInfo()
  window.addEventListener('minipic:user-updated', onUserUpdated)
  const pwTicket = sessionStorage.getItem('minipic_pw_ticket')
  if (pwTicket) {
    sessionStorage.removeItem('minipic_pw_ticket')
    promptPasswordChange(pwTicket)
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('minipic:user-updated', onUserUpdated)
})

function toggleTheme() {
  const next = currentTheme.value === 'dark' ? 'light' : 'dark'
  currentTheme.value = next
  setThemePreference(next)
}

function handleUpdate() {
  installPendingUpdate()
}

async function handleLogout() {
  try {
    await ElMessageBox.confirm('确定要退出登录吗？', '提示', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    })
    logout()
    router.push('/login')
    message.success('已退出登录')
  } catch {}
}
</script>

<style scoped>
.layout {
  position: relative;
  z-index: 1;
  display: flex;
  height: 100vh;
  overflow: hidden;
}

/* ===== 左侧边栏 ===== */
.sidebar {
  position: relative;
  width: 244px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  background: var(--bg-card);
  border-right: 1px solid var(--border-subtle);
  transition: width 0.22s cubic-bezier(0.4, 0, 0.2, 1);
  overflow: hidden;
  z-index: 20;
}
.sidebar::after {
  content: "";
  position: absolute;
  inset: 0 0 auto 0;
  height: 230px;
  background: radial-gradient(120% 100% at 16% 0%, var(--glow-1), transparent 70%);
  pointer-events: none;
}
.sidebar.collapsed { width: 78px; }

.brand {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 11px;
  height: 60px;
  padding: 0 18px;
  flex-shrink: 0;
  text-decoration: none;
  border-bottom: 1px solid var(--border-subtle);
}
.brand-mark {
  width: 36px;
  height: 36px;
  border-radius: 12px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  background: var(--grad-brand);
  color: #fff;
  box-shadow: var(--shadow-glow), inset 0 1px 0 rgba(255, 255, 255, 0.3);
}
.brand-mark svg { width: 20px; height: 20px; }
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
  border-radius: inherit;
  display: block;
}
.brand-text {
  display: inline-grid;
  grid-template-columns: max-content;
  line-height: 1.15;
  min-width: 0;
}
.brand-name {
  font-size: 19px;
  font-weight: 700;
  letter-spacing: 0.5px;
  background: var(--grad-text);
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
  color: transparent;
  white-space: nowrap;
}
.brand-sub {
  display: block;
  min-width: 0;
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.2em;
  color: var(--text-tertiary);
  margin-top: 3px;
  white-space: nowrap;
}
.brand-sub.is-justify {
  display: flex;
  justify-content: space-between;
  letter-spacing: 0;
}
.brand-sub.is-justify .subtitle-char {
  flex: 0 0 auto;
  white-space: pre;
}
.sidebar.collapsed .brand { padding: 0; justify-content: center; }
.sidebar.collapsed .brand-text { display: none; }

.side-nav {
  position: relative;
  z-index: 1;
  flex: 1;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 12px 10px 10px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.nav-group { display: flex; flex-direction: column; gap: 3px; }
.nav-group-title {
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.16em;
  color: var(--text-tertiary);
  padding: 0 10px 6px;
  white-space: nowrap;
}
.sidebar.collapsed .nav-group-title {
  text-align: center;
  padding: 0 0 6px;
  font-size: 9px;
  letter-spacing: 0.06em;
}

.nav-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 11px;
  height: 40px;
  padding: 0 10px;
  border-radius: 10px;
  border: 1px solid transparent;
  box-sizing: border-box;
  color: var(--text-secondary);
  font-family: var(--font-sans);
  font-size: 13.5px;
  font-weight: 500;
  letter-spacing: 0.01em;
  text-decoration: none;
  white-space: nowrap;
  transition: background 0.18s ease, color 0.18s ease, border-color 0.18s ease;
}
.nav-label {
  font-family: var(--font-sans);
}
.nav-item:hover {
  color: var(--text-primary);
  background: var(--bg-hover);
}
.nav-item.active,
.nav-item.active:hover {
  color: var(--accent-light);
  font-weight: 600;
  background: var(--accent-bg);
  border-color: rgba(77, 141, 255, 0.16);
}
.nav-item.active::before {
  content: '';
  position: absolute;
  left: 3px;
  top: 11px;
  bottom: 11px;
  width: 3px;
  border-radius: 99px;
  background: var(--accent);
}
.nav-icon {
  width: 28px;
  height: 28px;
  border-radius: 9px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  color: var(--tone-fg, var(--text-secondary));
  background: var(--tone-bg, var(--bg-elevated));
  border: 1px solid var(--tone-border, var(--border-subtle));
  transition: background 0.18s ease, color 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
}
.nav-icon svg { width: 15px; height: 15px; }

/* 彩色图标色调：每个导航项一个专属色 */
.nav-icon.is-blue   { --tone-fg: #60a5fa; --tone-bg: rgba(59, 130, 246, 0.14); --tone-border: rgba(59, 130, 246, 0.26); }
.nav-icon.is-cyan   { --tone-fg: #22d3ee; --tone-bg: rgba(34, 211, 238, 0.13); --tone-border: rgba(34, 211, 238, 0.26); }
.nav-icon.is-green  { --tone-fg: #34d399; --tone-bg: rgba(52, 211, 153, 0.13); --tone-border: rgba(52, 211, 153, 0.26); }
.nav-icon.is-amber  { --tone-fg: #fbbf24; --tone-bg: rgba(251, 191, 36, 0.13); --tone-border: rgba(251, 191, 36, 0.26); }
.nav-icon.is-rose   { --tone-fg: #fb7185; --tone-bg: rgba(251, 113, 133, 0.13); --tone-border: rgba(251, 113, 133, 0.26); }
.nav-icon.is-lime   { --tone-fg: #a3e635; --tone-bg: rgba(163, 230, 53, 0.12); --tone-border: rgba(163, 230, 53, 0.24); }
.nav-icon.is-orange { --tone-fg: #fb923c; --tone-bg: rgba(251, 146, 60, 0.13); --tone-border: rgba(251, 146, 60, 0.26); }
.nav-icon.is-sky    { --tone-fg: #38bdf8; --tone-bg: rgba(56, 189, 248, 0.14); --tone-border: rgba(56, 189, 248, 0.28); }
.nav-icon.is-teal   { --tone-fg: #2dd4bf; --tone-bg: rgba(45, 212, 191, 0.13); --tone-border: rgba(45, 212, 191, 0.26); }
.nav-icon.is-slate  { --tone-fg: #94a3b8; --tone-bg: rgba(148, 163, 184, 0.14); --tone-border: rgba(148, 163, 184, 0.26); }

.nav-item:hover .nav-icon {
  border-color: var(--tone-border, var(--border-default));
  box-shadow: 0 0 0 3px var(--tone-bg, transparent);
}
.nav-item.active .nav-icon,
.nav-item.active:hover .nav-icon {
  --tone-fg: #fff;
  --tone-bg: var(--accent);
  --tone-border: transparent;
  box-shadow: none;
}
.sidebar.collapsed .nav-item { justify-content: center; padding: 0; }
.sidebar.collapsed .nav-label { display: none; }

.sidebar-foot {
  position: relative;
  z-index: 1;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 10px 12px 12px;
  border-top: 1px solid var(--border-subtle);
  white-space: nowrap;
}
.foot-pill {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 28px;
  padding: 0 10px;
  border-radius: 999px;
  background: var(--success-bg);
  border: 1px solid rgba(52, 211, 153, 0.22);
  color: var(--success);
  font-size: 11.5px;
  font-weight: 600;
}
.sidebar-foot-right {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.foot-server {
  height: 24px;
  padding: 0 8px;
  border-radius: 999px;
  border: 1px solid var(--border-subtle);
  background: transparent;
  color: var(--text-tertiary);
  font-size: 11px;
  cursor: pointer;
  transition: all 0.16s ease;
}
.foot-server:hover {
  color: var(--accent, #1f6fff);
  border-color: rgba(31, 111, 255, 0.35);
  background: rgba(31, 111, 255, 0.06);
}
.foot-update {
  position: relative;
  width: 26px;
  height: 26px;
  padding: 0;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid rgba(31, 111, 255, 0.28);
  background: rgba(31, 111, 255, 0.08);
  color: var(--accent, #1f6fff);
  cursor: pointer;
  transition: all 0.16s ease;
}
.foot-update:hover {
  background: rgba(31, 111, 255, 0.16);
  transform: translateY(-1px);
}
.foot-update svg {
  width: 14px;
  height: 14px;
}
.foot-update::after {
  content: '';
  position: absolute;
  top: 1px;
  right: 1px;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #f04438;
  box-shadow: 0 0 0 2px var(--bg-card, #fff);
  animation: updatePulse 1.8s ease-in-out infinite;
}
.foot-update.is-downloading {
  cursor: wait;
}
.foot-update.is-downloading::after {
  display: none;
}
.foot-update-spinner {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  border: 2px solid currentColor;
  border-top-color: transparent;
  animation: updateSpin 0.8s linear infinite;
}
@keyframes updatePulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.45; transform: scale(0.78); }
}
@keyframes updateSpin {
  to { transform: rotate(360deg); }
}
.sidebar.collapsed .sidebar-foot { justify-content: center; padding: 12px 0; }
.sidebar.collapsed .foot-pill { width: 28px; padding: 0; justify-content: center; }
.sidebar.collapsed .sidebar-foot-text,
.sidebar.collapsed .sidebar-foot-right { display: none; }

.status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--success);
  box-shadow: 0 0 0 3px rgba(52, 211, 153, 0.18);
  animation: pulse-dot 2.2s ease-in-out infinite;
  flex-shrink: 0;
}
@keyframes pulse-dot {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.45; transform: scale(0.82); }
}

/* ===== 主区域 ===== */
.main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  height: 100vh;
  overflow: hidden;
}

.navbar {
  flex-shrink: 0;
  height: 60px;
  padding: 0 18px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  background: var(--surface-glass);
  backdrop-filter: blur(18px) saturate(150%);
  -webkit-backdrop-filter: blur(18px) saturate(150%);
  border-bottom: 1px solid var(--border-subtle);
  z-index: 15;
}
.navbar-left {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
}
.sidebar-toggle {
  width: 36px;
  height: 36px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--border-subtle);
  border-radius: 11px;
  background: var(--bg-elevated);
  color: var(--text-secondary);
  cursor: pointer;
  flex-shrink: 0;
  transition: all 0.18s ease;
}
.sidebar-toggle:hover {
  color: var(--accent-light);
  border-color: var(--border-accent);
  background: var(--accent-bg);
}
.sidebar-toggle svg { width: 16px; height: 16px; }

.crumbs {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.crumb-section {
  font-size: 12.5px;
  font-weight: 500;
  color: var(--text-tertiary);
  white-space: nowrap;
}
.crumb-sep {
  width: 13px;
  height: 13px;
  color: var(--text-tertiary);
  opacity: 0.55;
  flex-shrink: 0;
}
.crumb-page {
  font-size: 15px;
  font-weight: 650;
  color: var(--text-primary);
  letter-spacing: 0.01em;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.crumb-sub {
  font-size: 12px;
  color: var(--text-tertiary);
  margin-left: 4px;
  padding-left: 12px;
  border-left: 1px solid var(--border-subtle);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* 操作区 */
.top-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}
.icon-action {
  width: 36px;
  height: 36px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--border-subtle);
  border-radius: 11px;
  background: var(--bg-elevated);
  color: var(--text-secondary);
  cursor: pointer;
  flex-shrink: 0;
  transition: all 0.18s ease;
}
.icon-action:hover {
  color: var(--accent-light);
  border-color: var(--border-accent);
  background: var(--accent-bg);
  transform: translateY(-1px);
}
.icon-action svg { width: 16px; height: 16px; }
.github-action { text-decoration: none; }
.github-action:hover { color: var(--text-primary); }
.github-action svg { width: 17px; height: 17px; }

.user-chip {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  height: 40px;
  padding: 0 10px 0 5px;
  border-radius: 999px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  cursor: pointer;
  transition: all 0.18s ease;
  font-family: inherit;
}
.user-chip:hover {
  border-color: var(--border-accent);
  background: var(--bg-hover);
}
.avatar {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: var(--grad-brand);
  color: #fff;
  font-size: 13px;
  font-weight: 700;
  flex-shrink: 0;
  overflow: hidden;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.28);
}
.avatar.has-img { background: transparent; box-shadow: none; }
.avatar img,
.dropdown-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.user-meta {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  line-height: 1.2;
  min-width: 0;
}
.user-name {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-primary);
  max-width: 96px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.user-role {
  font-size: 10.5px;
  color: var(--text-tertiary);
  margin-top: 2px;
  white-space: nowrap;
}
.user-caret {
  width: 13px;
  height: 13px;
  color: var(--text-tertiary);
  flex-shrink: 0;
  margin-left: 1px;
}

/* 下拉菜单用户信息块 */
.dropdown-user-info {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px 12px;
  border-bottom: 1px solid var(--border-subtle);
  margin-bottom: 4px;
}
.dropdown-avatar {
  width: 36px;
  height: 36px;
  border-radius: 11px;
  background: var(--grad-brand);
  color: #fff;
  font-size: 15px;
  font-weight: 700;
  display: grid;
  place-items: center;
  flex-shrink: 0;
  overflow: hidden;
}
.dropdown-avatar.has-img { background: transparent; }
.dropdown-user-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.3;
}
.dropdown-username {
  font-size: 13.5px;
  font-weight: 600;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.dropdown-role {
  font-size: 11.5px;
  color: var(--text-tertiary);
  margin-top: 2px;
  white-space: nowrap;
}
.dd-item {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}
.dd-item svg { width: 15px; height: 15px; opacity: 0.75; }
.dd-item.is-danger { color: var(--error); }

/* ===== 内容区 ===== */
.content {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 8px 10px;
}

/* ===== 页脚 ===== */
.footer {
  flex-shrink: 0;
  text-align: center;
  font-size: 11px;
  color: var(--text-tertiary);
  letter-spacing: 0.02em;
  padding: 5px 0;
  border-top: 1px solid var(--border-subtle);
  background: transparent;
}
.footer :deep(p) {
  margin: 0;
}
.footer :deep(a) {
  color: inherit;
  text-decoration: none;
}
.footer :deep(a:hover) {
  color: var(--accent-light);
  text-decoration: underline;
}
.footer :deep(img) {
  max-height: 18px;
  vertical-align: middle;
}

/* ===== 浅色主题微调 ===== */
:global([data-theme="light"] .nav-icon.is-blue)   { --tone-fg: #2563eb; --tone-bg: rgba(37, 99, 235, 0.1); --tone-border: rgba(37, 99, 235, 0.2); }
:global([data-theme="light"] .nav-icon.is-cyan)   { --tone-fg: #0891b2; --tone-bg: rgba(8, 145, 178, 0.1); --tone-border: rgba(8, 145, 178, 0.2); }
:global([data-theme="light"] .nav-icon.is-green)  { --tone-fg: #059669; --tone-bg: rgba(5, 150, 105, 0.1); --tone-border: rgba(5, 150, 105, 0.2); }
:global([data-theme="light"] .nav-icon.is-amber)  { --tone-fg: #d97706; --tone-bg: rgba(217, 119, 6, 0.1); --tone-border: rgba(217, 119, 6, 0.2); }
:global([data-theme="light"] .nav-icon.is-rose)   { --tone-fg: #e11d48; --tone-bg: rgba(225, 29, 72, 0.09); --tone-border: rgba(225, 29, 72, 0.18); }
:global([data-theme="light"] .nav-icon.is-lime)   { --tone-fg: #65a30d; --tone-bg: rgba(101, 163, 13, 0.1); --tone-border: rgba(101, 163, 13, 0.2); }
:global([data-theme="light"] .nav-icon.is-orange) { --tone-fg: #ea580c; --tone-bg: rgba(234, 88, 12, 0.1); --tone-border: rgba(234, 88, 12, 0.2); }
:global([data-theme="light"] .nav-icon.is-sky)    { --tone-fg: #0284c7; --tone-bg: rgba(2, 132, 199, 0.1); --tone-border: rgba(2, 132, 199, 0.2); }
:global([data-theme="light"] .nav-icon.is-teal)   { --tone-fg: #0d9488; --tone-bg: rgba(13, 148, 136, 0.1); --tone-border: rgba(13, 148, 136, 0.2); }
:global([data-theme="light"] .nav-icon.is-slate)  { --tone-fg: #64748b; --tone-bg: rgba(100, 116, 139, 0.1); --tone-border: rgba(100, 116, 139, 0.2); }
:global([data-theme="light"] .sidebar) {
  background: rgba(255, 255, 255, 0.78);
  backdrop-filter: blur(22px) saturate(1.35);
  -webkit-backdrop-filter: blur(22px) saturate(1.35);
  border-right-color: rgba(45, 104, 204, 0.10);
  box-shadow: 10px 0 34px -28px rgba(31, 72, 150, 0.45);
}
:global([data-theme="light"] .navbar) {
  background: rgba(255, 255, 255, 0.62);
  backdrop-filter: blur(20px) saturate(1.4);
  -webkit-backdrop-filter: blur(20px) saturate(1.4);
  border-bottom-color: rgba(45, 104, 204, 0.10);
}
:global([data-theme="light"] .nav-item:hover) { background: rgba(255, 255, 255, 0.72); }
:global([data-theme="light"] .nav-item.active),
:global([data-theme="light"] .nav-item.active:hover) {
  color: #2568dc;
  background: linear-gradient(135deg, rgba(59, 130, 246, 0.14), rgba(56, 182, 255, 0.08));
  border-color: rgba(59, 130, 246, 0.20);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.7), 0 8px 18px -14px rgba(31, 72, 150, 0.55);
}
:global([data-theme="light"] .nav-item.active .nav-icon) { --tone-fg: #fff; --tone-bg: var(--accent); --tone-border: transparent; }

/* 响应式：窄屏自动收起为图标栏 */
@media (max-width: 1180px) {
  .crumb-sub { display: none; }
}
@media (max-width: 1024px) {
  .sidebar { width: 78px; }
  .sidebar .brand { padding: 0; justify-content: center; }
  .sidebar .brand-text,
  .sidebar .nav-label,
  .sidebar .sidebar-foot-text { display: none; }
  .sidebar .nav-group-title { text-align: center; padding: 0 0 6px; font-size: 9px; letter-spacing: 0.06em; }
  .sidebar .nav-item { justify-content: center; padding: 0; }
  .sidebar .sidebar-foot { justify-content: center; padding: 12px 0; }
  .sidebar .foot-pill { width: 28px; padding: 0; justify-content: center; }
  .content { padding: 8px; }
  .user-meta { display: none; }
  .user-chip { padding: 0 6px 0 4px; }
}
@media (max-width: 720px) {
  .navbar { padding: 0 12px; height: 56px; }
  .crumb-section, .crumb-sep { display: none; }
  .content { padding: 6px; }
  .footer { font-size: 10.5px; }
}

.ticket-pw-tip {
  font-size: 13px;
  color: var(--text-secondary);
  line-height: 1.6;
  margin-bottom: 14px;
}
</style>
