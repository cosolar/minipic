// 全局统一的消息提示：位置固定在顶部导航栏下方，避免遮挡导航菜单；
// 同时统一停留时长、可手动关闭、相同内容自动合并，避免多条提示堆叠。

// 顶部导航栏高度 64px，提示框顶部再留 16px 间距
const TOP_OFFSET = 80

const DURATION = {
  success: 2000,
  info: 2000,
  warning: 2500,
  error: 3000,
}

function show(type, input, options = {}) {
  const opts = typeof input === 'string' ? { message: input } : { ...input }
  return ElMessage({
    type,
    position: 'top',
    offset: TOP_OFFSET,
    duration: DURATION[type],
    showClose: true,
    grouping: true,
    ...opts,
    ...options,
  })
}

export const message = {
  success: (input, options) => show('success', input, options),
  info: (input, options) => show('info', input, options),
  warning: (input, options) => show('warning', input, options),
  error: (input, options) => show('error', input, options),
  closeAll: () => ElMessage.closeAll(),
}

export default message
