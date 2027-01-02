import { createRouter, createWebHashHistory } from 'vue-router'
import { isAuthenticated, getUser } from '../utils/auth'
// 图片工坊直接打进主包：页面本身不大，但列表页缩略图多时浏览器同域连接会被占满，
// 懒加载的分包要排队等待，容易出现「点了菜单没反应」，预加载后点击即可立即进入。
import ImageToolPanel from '../views/ImageToolPanel.vue'

const routes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('../views/Login.vue'),
    meta: { guest: true }
  },
  {
    path: '/register',
    name: 'Register',
    component: () => import('../views/Register.vue'),
    meta: { guest: true }
  },
  {
    path: '/',
    component: () => import('../views/Home.vue'),
    meta: { requiresAuth: true },
    redirect: '/dashboard',
    children: [
      {
        path: 'dashboard',
        name: 'Dashboard',
        component: () => import('../views/DashboardPanel.vue'),
        meta: { title: '工作台', sub: '图床运行概览与快捷入口' }
      },
      {
        path: 'library',
        name: 'Library',
        component: () => import('../views/ManagePanel.vue'),
        meta: { title: '我的图库', sub: '按存储桶管理全部图片资产' }
      },
      {
        // 「最近上传」独立页面已移除，旧书签/链接统一跳到我的图库
        path: 'recent',
        redirect: '/library'
      },
      {
        path: 'albums',
        name: 'Albums',
        component: () => import('../views/AlbumsPanel.vue'),
        meta: { title: '相册管理', sub: '按主题整理图片资产' }
      },
      {
        path: 'favorites',
        name: 'Favorites',
        component: () => import('../views/FavoritesPanel.vue'),
        meta: { title: '收藏夹', sub: '标记常用图片，随时取用' }
      },
      {
        path: 'trash',
        name: 'Trash',
        component: () => import('../views/TrashPanel.vue'),
        meta: { title: '回收站', sub: '删除的图片暂存于此，可恢复或彻底清理' }
      },
      {
        path: 'short-links',
        name: 'ShortLinks',
        component: () => import('../views/ShortLinksPanel.vue'),
        meta: { title: '短链管理', sub: '集中管理已生成的短链，支持复制与删除' }
      },
      {
        path: 'tools',
        name: 'ImageTools',
        component: ImageToolPanel,
        meta: { title: '图片工坊', sub: '在线压缩、格式转换与尺寸调整' }
      },
      {
        path: 'tokens',
        name: 'Tokens',
        component: () => import('../views/TokensPanel.vue'),
        meta: { title: 'API 管理', sub: '接口上传与访问凭证' }
      },
      {
        path: 's3',
        name: 'S3Gateway',
        component: () => import('../views/S3Panel.vue'),
        meta: { title: 'S3 密钥', sub: '接入地址、密钥与客户端配置' }
      },
      {
        path: 'users',
        name: 'Users',
        component: () => import('../views/UsersPanel.vue'),
        meta: { title: '用户管理', sub: '账号、角色、状态与个人存储配额', admin: true }
      },
      {
        path: 'storage',
        name: 'Storage',
        component: () => import('../views/StoragePanel.vue'),
        meta: { title: '存储配置', sub: '平台对象存储与存储桶', admin: true }
      },
      {
        path: 'audit',
        name: 'Audit',
        component: () => import('../views/AuditPanel.vue'),
        meta: { title: '审计日志', sub: '关键操作与登录记录', admin: true }
      },
      {
        path: 'settings',
        name: 'Settings',
        component: () => import('../views/SettingsPanel.vue'),
        meta: { title: '系统设置', sub: '站点策略与防盗链', admin: true }
      },
      {
        path: 'upload',
        name: 'Upload',
        component: () => import('../views/UploadPanel.vue'),
        meta: { title: '图片上传', sub: '拖拽批量上传，自动去重' }
      },
      {
        path: 'profile',
        name: 'Profile',
        component: () => import('../views/ProfilePanel.vue'),
        meta: { title: '个人中心', sub: '管理头像、昵称与账号资料' }
      }
    ]
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: '/dashboard'
  }
]

const router = createRouter({
  history: createWebHashHistory(),
  routes
})

const CHUNK_RELOAD_KEY = 'mrf:chunk-reload'
// 发布更新后浏览器可能仍在执行旧入口脚本，懒加载页面分包会 404 并报
// "Failed to fetch dynamically imported module"。检测到这类错误自动整页刷新一次，
// 重新获取最新的 index.html（带 no-store，不会被缓存）。
router.onError((error) => {
  const text = String((error && error.message) || error || '')
  if (!/Failed to fetch dynamically imported module|Importing a module script failed|error loading dynamically imported module|Loading chunk .* failed/i.test(text)) return
  try {
    if (sessionStorage.getItem(CHUNK_RELOAD_KEY)) return
    sessionStorage.setItem(CHUNK_RELOAD_KEY, String(Date.now()))
  } catch (e) {
    // 忽略存储异常
  }
  window.location.reload()
})
// 任意一次导航成功后清掉标记，后续发版仍可自动恢复
router.afterEach(() => {
  try {
    sessionStorage.removeItem(CHUNK_RELOAD_KEY)
  } catch (e) {
    // 忽略存储异常
  }
})

router.beforeEach((to, from, next) => {
  if (to.meta.requiresAuth && !isAuthenticated()) {
    next({ name: 'Login' })
  } else if (to.meta.guest && isAuthenticated()) {
    next('/dashboard')
  } else if (to.meta.admin) {
    // 管理员页面：本地缓存的角色不是 admin 时直接回退工作台（后端接口同样会做 403 校验）
    const role = getUser()?.role
    if (role && role !== 'admin') {
      next('/dashboard')
    } else {
      next()
    }
  } else {
    next()
  }
})

export default router
