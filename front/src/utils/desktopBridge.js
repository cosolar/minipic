// 桌面端桥接：监听托盘/全局快捷键事件、读取剪贴板图片、系统通知与自动更新
import { reactive } from 'vue'
import { isDesktop } from './desktop'
import { isAuthenticated } from './auth'
import { queueUploadFiles } from './uploadQueue'

let initialized = false
let checkingUpdate = false
let pendingUpdate = null

// 更新状态：侧边栏据此显示「下载更新」图标
export const desktopUpdate = reactive({
  available: false,
  version: '',
  downloading: false,
  progress: 0,
})

// 应用内更新弹窗状态（支持 Markdown 渲染更新日志）
export const updateDialog = reactive({
  visible: false,
  version: '',
  body: '',
  downloading: false,
  progress: 0,
  error: '',
})

export async function initDesktopBridge(router) {
  if (!isDesktop() || initialized) return
  initialized = true

  const { listen } = await import('@tauri-apps/api/event')

  listen('desktop://upload-clipboard', () => {
    handleClipboardUpload(router)
  })

  listen('desktop://check-update', () => {
    checkForUpdates({ silent: false })
  })

  // 启动后静默检查更新（未配置更新源时静默忽略）
  setTimeout(() => checkForUpdates({ silent: true }), 5000)
}

async function handleClipboardUpload(router) {
  try {
    const { readImage } = await import('@tauri-apps/plugin-clipboard-manager')
    const image = await readImage()
    if (!image) {
      await notifyDesktop('MiniPic', '剪贴板中没有图片')
      return
    }
    const { width, height } = await image.size()
    const rgba = await image.rgba()
    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    const ctx = canvas.getContext('2d')
    ctx.putImageData(new ImageData(new Uint8ClampedArray(rgba), width, height), 0, 0)
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/png'))
    if (!blob) throw new Error('图片转换失败')
    const file = new File([blob], `clipboard-${Date.now()}.png`, { type: 'image/png' })
    queueUploadFiles([file])
    if (!isAuthenticated()) {
      await router.push('/login')
      await notifyDesktop('MiniPic', '请先登录后再上传剪贴板图片')
      return
    }
    if (router.currentRoute.value.path !== '/upload') {
      await router.push('/upload')
    }
    window.dispatchEvent(new CustomEvent('minipic:desktop-upload-files'))
  } catch (e) {
    const text = String((e && e.message) || e || '')
    const empty = /not.*image|image.*not|no image|empty/i.test(text)
    await notifyDesktop('MiniPic', empty ? '剪贴板中没有图片' : '读取剪贴板图片失败')
  }
}

export async function notifyDesktop(title, body) {
  if (!isDesktop()) return
  try {
    const { isPermissionGranted, requestPermission, sendNotification } = await import('@tauri-apps/plugin-notification')
    let granted = await isPermissionGranted()
    if (!granted) {
      const permission = await requestPermission()
      granted = permission === 'granted'
    }
    if (granted) sendNotification({ title, body })
  } catch {
    // 通知失败不影响主流程
  }
}

async function showDialogMessage(text, options = {}) {
  try {
    const { message: dialogMessage } = await import('@tauri-apps/plugin-dialog')
    await dialogMessage(text, { title: 'MiniPic 更新', kind: 'info', ...options })
  } catch {
    // 忽略弹窗失败
  }
}

function openUpdateDialog(update) {
  pendingUpdate = update
  desktopUpdate.available = true
  desktopUpdate.version = update.version
  updateDialog.version = update.version
  updateDialog.body = update.body || ''
  updateDialog.progress = 0
  updateDialog.error = ''
  updateDialog.downloading = false
  updateDialog.visible = true
}

export function closeUpdateDialog() {
  if (updateDialog.downloading) return
  updateDialog.visible = false
}

// 通过后端命令并发探测 GitCode / GitHub 更新源，按延迟自动选择
async function checkDesktopUpdate() {
  const { invoke } = await import('@tauri-apps/api/core')
  const { Update } = await import('@tauri-apps/plugin-updater')
  const metadata = await invoke('check_update')
  return metadata ? new Update(metadata) : null
}

// 检查更新：静默模式只更新侧边栏图标状态；非静默模式弹出应用内更新弹窗
export async function checkForUpdates({ silent = true } = {}) {
  if (!isDesktop() || checkingUpdate) return null
  checkingUpdate = true
  try {
    const update = await checkDesktopUpdate()
    if (!update) {
      pendingUpdate = null
      desktopUpdate.available = false
      desktopUpdate.version = ''
      if (!silent) await showDialogMessage('当前已是最新版本')
      return null
    }
    if (silent) {
      pendingUpdate = update
      desktopUpdate.available = true
      desktopUpdate.version = update.version
    } else {
      openUpdateDialog(update)
    }
    return update
  } catch (e) {
    if (!silent) {
      await showDialogMessage('检查更新失败：' + ((e && e.message) || e), { kind: 'warning' })
    }
    return null
  } finally {
    checkingUpdate = false
  }
}

// 点击侧边栏更新图标 / 托盘检查更新：弹出更新弹窗
export async function installPendingUpdate() {
  if (!isDesktop() || updateDialog.downloading) return
  let update = pendingUpdate
  if (!update) {
    try {
      update = await checkDesktopUpdate()
    } catch (e) {
      await showDialogMessage('检查更新失败：' + ((e && e.message) || e), { kind: 'warning' })
      return
    }
    if (!update) {
      desktopUpdate.available = false
      desktopUpdate.version = ''
      await showDialogMessage('当前已是最新版本')
      return
    }
  }
  openUpdateDialog(update)
}

// 在更新弹窗中确认下载并安装，完成后自动重启
export async function confirmUpdateInstall() {
  if (!pendingUpdate || updateDialog.downloading) return
  await runInstall(pendingUpdate)
}

async function runInstall(update) {
  desktopUpdate.downloading = true
  desktopUpdate.progress = 0
  updateDialog.downloading = true
  updateDialog.progress = 0
  updateDialog.error = ''
  try {
    const { relaunch } = await import('@tauri-apps/plugin-process')
    let downloaded = 0
    let total = 0
    await update.downloadAndInstall((event) => {
      if (event.event === 'Started') {
        total = event.data.contentLength || 0
      } else if (event.event === 'Progress') {
        downloaded += event.data.chunkLength || 0
        const percent = total > 0 ? Math.min(99, Math.round((downloaded / total) * 100)) : 0
        desktopUpdate.progress = percent
        updateDialog.progress = percent
      } else if (event.event === 'Finished') {
        desktopUpdate.progress = 100
        updateDialog.progress = 100
      }
    })
    await relaunch()
  } catch (e) {
    updateDialog.error = '更新失败：' + ((e && e.message) || e)
  } finally {
    desktopUpdate.downloading = false
    updateDialog.downloading = false
  }
}
