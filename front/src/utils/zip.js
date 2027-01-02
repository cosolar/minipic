// 极简 ZIP 打包（仅存储模式 store，不做二次压缩）。
// 图片本身已是压缩格式，直接存储打包不会膨胀，且无第三方依赖；
// 文件名按 UTF-8 编码（通用标志位 bit 11），中文文件名在各系统解压均正常。

const CRC_TABLE = (() => {
  const table = new Uint32Array(256)
  for (let n = 0; n < 256; n++) {
    let c = n
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1
    table[n] = c >>> 0
  }
  return table
})()

function crc32(bytes) {
  let crc = 0xffffffff
  for (let i = 0; i < bytes.length; i++) {
    crc = CRC_TABLE[(crc ^ bytes[i]) & 0xff] ^ (crc >>> 8)
  }
  return (crc ^ 0xffffffff) >>> 0
}

function dosDateTime(date = new Date()) {
  const time = (date.getHours() << 11) | (date.getMinutes() << 5) | Math.floor(date.getSeconds() / 2)
  const day = ((date.getFullYear() - 1980) << 9) | ((date.getMonth() + 1) << 5) | date.getDate()
  return { time, day }
}

/**
 * 把若干文件打包成 ZIP Blob。
 * @param {Array<{ name: string, data: Uint8Array }>} entries
 * @returns {Blob}
 */
export function createZipBlob(entries) {
  if (!entries || entries.length === 0) throw new Error('没有可打包的文件')
  if (entries.length > 0xffff) throw new Error('打包文件数量过多（最多 65535 个）')

  const encoder = new TextEncoder()
  const { time, day } = dosDateTime()
  const parts = []
  const central = []
  let offset = 0

  for (const entry of entries) {
    const nameBytes = encoder.encode(entry.name)
    const data = entry.data instanceof Uint8Array ? entry.data : new Uint8Array(entry.data)
    const crc = crc32(data)
    const size = data.length
    if (offset + 30 + nameBytes.length + size > 0xffffffff) {
      throw new Error('打包内容超过 4GB 上限，请分批下载')
    }

    const local = new Uint8Array(30 + nameBytes.length)
    const lv = new DataView(local.buffer)
    lv.setUint32(0, 0x04034b50, true) // 本地文件头签名
    lv.setUint16(4, 20, true) // 解压所需版本
    lv.setUint16(6, 0x0800, true) // bit 11：文件名为 UTF-8
    lv.setUint16(8, 0, true) // 存储模式（不压缩）
    lv.setUint16(10, time, true)
    lv.setUint16(12, day, true)
    lv.setUint32(14, crc, true)
    lv.setUint32(18, size, true)
    lv.setUint32(22, size, true)
    lv.setUint16(26, nameBytes.length, true)
    lv.setUint16(28, 0, true) // 扩展字段长度
    local.set(nameBytes, 30)
    parts.push(local, data)

    const cd = new Uint8Array(46 + nameBytes.length)
    const cv = new DataView(cd.buffer)
    cv.setUint32(0, 0x02014b50, true) // 中央目录头签名
    cv.setUint16(4, 20, true) // 创建版本
    cv.setUint16(6, 20, true) // 解压所需版本
    cv.setUint16(8, 0x0800, true)
    cv.setUint16(10, 0, true)
    cv.setUint16(12, time, true)
    cv.setUint16(14, day, true)
    cv.setUint32(16, crc, true)
    cv.setUint32(20, size, true)
    cv.setUint32(24, size, true)
    cv.setUint16(28, nameBytes.length, true)
    cv.setUint16(30, 0, true)
    cv.setUint16(32, 0, true)
    cv.setUint16(34, 0, true)
    cv.setUint16(36, 0, true)
    cv.setUint32(38, 0, true) // 外部属性
    cv.setUint32(42, offset, true) // 本地文件头偏移
    cd.set(nameBytes, 46)
    central.push(cd)

    offset += local.length + size
  }

  const cdSize = central.reduce((sum, item) => sum + item.length, 0)
  const eocd = new Uint8Array(22)
  const ev = new DataView(eocd.buffer)
  ev.setUint32(0, 0x06054b50, true) // 中央目录结束记录
  ev.setUint16(4, 0, true)
  ev.setUint16(6, 0, true)
  ev.setUint16(8, entries.length, true)
  ev.setUint16(10, entries.length, true)
  ev.setUint32(12, cdSize, true)
  ev.setUint32(16, offset, true)
  ev.setUint16(20, 0, true) // 注释长度

  return new Blob([...parts, ...central, eocd], { type: 'application/zip' })
}
