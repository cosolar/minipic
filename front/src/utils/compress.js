// 上传前压缩：复用后端「图片工坊」的 pyvips / libvips 处理接口（无状态，不写库、不写存储）。
// 相比浏览器 Canvas，libvips 走 shrink-on-load、EXIF 自动旋转、imagequant PNG 量化，
// 且能正确处理动图/SVG 跳过与色彩空间，画质与体积都更好。

import { apiFetchBlob } from './api'

const FORMAT_META = {
  webp: { ext: 'webp', mime: 'image/webp' },
  jpeg: { ext: 'jpg', mime: 'image/jpeg' },
  png: { ext: 'png', mime: 'image/png' },
  avif: { ext: 'avif', mime: 'image/avif' },
}

const REASON_TEXT = {
  no_gain: '压缩后体积未减小，保留原图',
  animated: '动图保留原图',
  vector: 'SVG 按原图上传',
  unsupported: '引擎不支持该图片，保留原图',
}

export async function compressImageOnServer(file, options = {}) {
  const fmt = options.format || 'webp'
  const quality = Math.min(100, Math.max(1, Number(options.quality ?? 80)))
  const maxSide = Math.max(0, Number(options.maxSide ?? 0))

  const form = new FormData()
  form.append('file', file, file.name)
  form.append('fmt', fmt)
  form.append('quality', String(quality))
  // fit + 同宽高上限 = 等比缩放到最长边不超过 maxSide（不会放大）
  form.append('max_width', String(maxSide))
  form.append('max_height', String(maxSide))
  form.append('resize', 'fit')
  form.append('allow_upscale', 'false')
  form.append('gravity', 'ce')

  const { blob, headers } = await apiFetchBlob('/api/tools/image/process', {
    method: 'POST',
    body: form,
  })

  const passthrough = headers.get('x-tool-passthrough') === '1'
  const reason = headers.get('x-tool-reason') || ''
  if (passthrough) {
    return { file, skipped: true, reason: REASON_TEXT[reason] || '保留原图' }
  }
  // 换了输出格式也可能变大；对用户「压缩上传」来说，变大一律回退原图
  if (blob.size >= file.size) {
    return { file, skipped: true, reason: '压缩后体积未减小，保留原图' }
  }

  const outFmt = (headers.get('x-tool-format') || fmt).toLowerCase()
  const meta = FORMAT_META[outFmt] || { ext: headers.get('x-tool-ext') || 'webp', mime: blob.type || 'image/webp' }
  const baseName = file.name.replace(/\.[^.]+$/, '') || 'image'
  const outFile = new File([blob], `${baseName}.${meta.ext}`, {
    type: meta.mime,
    lastModified: file.lastModified,
  })
  return { file: outFile, skipped: false, originalSize: file.size }
}
