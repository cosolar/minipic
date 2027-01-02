// 桌面端跨页面暂存待上传文件（托盘/全局快捷键读取剪贴板后交给上传页消费）
let pendingFiles = []

export function queueUploadFiles(files) {
  if (!files || !files.length) return
  pendingFiles.push(...files)
}

export function hasQueuedUploadFiles() {
  return pendingFiles.length > 0
}

export function consumeUploadFiles() {
  const files = pendingFiles
  pendingFiles = []
  return files
}
