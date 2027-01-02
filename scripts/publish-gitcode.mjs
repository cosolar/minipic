// 将桌面端安装包、签名与更新清单发布到 GitCode Releases
// 用法：GITCODE_TOKEN=xxx node scripts/publish-gitcode.mjs
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const owner = process.env.GITCODE_OWNER || 'Cosolar'
const repo = process.env.GITCODE_REPO || 'minipic'
const token = process.env.GITCODE_TOKEN
if (!token) {
  console.error('缺少环境变量 GITCODE_TOKEN')
  process.exit(1)
}

const conf = JSON.parse(fs.readFileSync(path.join(root, 'desktop/src-tauri/tauri.conf.json'), 'utf8'))
const version = conf.version
const tag = `v${version}`
const nsisDir = path.join(root, 'desktop/src-tauri/target/release/bundle/nsis')
const installerName = `MiniPic_${version}_x64-setup.exe`
const installerPath = path.join(nsisDir, installerName)
const sigPath = `${installerPath}.sig`
for (const file of [installerPath, sigPath]) {
  if (!fs.existsSync(file)) {
    console.error(`找不到构建产物：${file}`)
    process.exit(1)
  }
}

const apiBase = `https://api.gitcode.com/api/v5/repos/${owner}/${repo}`
const withToken = (url) => {
  const u = new URL(url)
  u.searchParams.set('access_token', token)
  return u.toString()
}

async function api(url, options = {}) {
  const res = await fetch(withToken(url), {
    ...options,
    headers: {
      Accept: 'application/json',
      ...(options.body && typeof options.body === 'string' ? { 'Content-Type': 'application/json' } : {}),
      ...(options.headers || {}),
    },
  })
  const text = await res.text()
  let data = null
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    data = text
  }
  if (!res.ok) {
    throw new Error(`GitCode API ${res.status} ${options.method || 'GET'} ${url}: ${typeof data === 'string' ? data : JSON.stringify(data)}`)
  }
  return data
}

function releaseBody() {
  if (process.env.RELEASE_BODY) return process.env.RELEASE_BODY
  const changelog = fs.readFileSync(path.join(root, 'CHANGELOG.md'), 'utf8')
  const start = changelog.indexOf(`## [${version}]`)
  if (start >= 0) {
    const rest = changelog.slice(start)
    const next = rest.indexOf('\n## [', 5)
    const section = (next >= 0 ? rest.slice(0, next) : rest).trim()
    // 去掉 CHANGELOG 的版本标题行（含日期），避免发布内容重复标题与日期
    return section.split(/\r?\n/).slice(1).join('\n').trim()
  }
  return 'Windows 桌面端安装包见附件，支持自动更新。'
}

async function findRelease() {
  try {
    return await api(`${apiBase}/releases/tags/${encodeURIComponent(tag)}`)
  } catch (err) {
    if (/ 404 /.test(String(err))) return null
    throw err
  }
}

async function ensureRelease(body) {
  const existing = await findRelease()
  const name = `MiniPic ${tag}`
  if (existing) {
    console.log(`Release ${tag} 已存在，更新标题与说明`)
    try {
      return await api(`${apiBase}/releases/${encodeURIComponent(tag)}`, {
        method: 'PATCH',
        body: JSON.stringify({ tag_name: tag, name, body }),
      })
    } catch (err) {
      console.warn(`更新 GitCode Release 失败，保留现有发布：${err}`)
      return existing
    }
  }
  console.log(`创建 GitCode Release ${tag}`)
  return api(`${apiBase}/releases`, {
    method: 'POST',
    body: JSON.stringify({
      tag_name: tag,
      name,
      body,
      target_commitish: 'main',
      release_status: 'latest',
    }),
  })
}

async function uploadAsset(releaseTag, name, filePath, existingAssets = []) {
  for (const asset of existingAssets) {
    if (asset.name === name && asset.type !== 'source' && asset.id) {
      console.log(`删除旧附件：${name} (${asset.id})`)
      await api(`${apiBase}/releases/${encodeURIComponent(releaseTag)}/attach_files/${asset.id}`, { method: 'DELETE' })
    }
  }
  const upload = await api(`${apiBase}/releases/${encodeURIComponent(releaseTag)}/upload_url?file_name=${encodeURIComponent(name)}`)
  if (!upload || !upload.url || !upload.headers) {
    throw new Error(`获取上传地址失败：${name}`)
  }
  const data = fs.readFileSync(filePath)
  const res = await fetch(upload.url, {
    method: 'PUT',
    headers: upload.headers,
    body: data,
  })
  if (!res.ok) {
    throw new Error(`上传失败 ${name}: ${res.status} ${await res.text()}`)
  }
  console.log(`已上传：${name} (${data.length} bytes)`)
}

async function publishManifest(latestPath) {
  const manifestTag = 'updates'
  let release = null
  try {
    release = await api(`${apiBase}/releases/tags/${manifestTag}`)
  } catch (err) {
    if (!/ 404 /.test(String(err))) throw err
  }
  if (!release) {
    console.log(`创建固定更新清单 Release：${manifestTag}`)
    release = await api(`${apiBase}/releases`, {
      method: 'POST',
      body: JSON.stringify({
        tag_name: manifestTag,
        name: '自动更新清单',
        body: 'MiniPic 桌面端自动更新清单（由发布脚本自动维护，请勿删除）',
        target_commitish: 'main',
        release_status: 'pre',
      }),
    })
  }
  const assets = Array.isArray(release.assets) ? release.assets : []
  await uploadAsset(manifestTag, 'latest.json', latestPath, assets)
}

const body = releaseBody()
const release = await ensureRelease(body)
const existingAssets = Array.isArray(release.assets) ? release.assets : []

const signature = fs.readFileSync(sigPath, 'utf8').trim()
const downloadBase = `https://gitcode.com/${owner}/${repo}/releases/download/${tag}`
const latest = {
  version,
  notes: body,
  pub_date: new Date().toISOString(),
  platforms: {
    'windows-x86_64': {
      signature,
      url: `${downloadBase}/${installerName}`,
    },
  },
}
const latestPath = path.join(nsisDir, 'latest.json')
fs.writeFileSync(latestPath, JSON.stringify(latest, null, 2) + '\n', 'utf8')

await uploadAsset(tag, installerName, installerPath, existingAssets)
await uploadAsset(tag, `${installerName}.sig`, sigPath, existingAssets)
await uploadAsset(tag, 'latest.json', latestPath, existingAssets)
await publishManifest(latestPath)

console.log(`GitCode 发布完成：https://gitcode.com/${owner}/${repo}/releases/tag/${tag}`)
console.log(`更新清单地址：https://gitcode.com/${owner}/${repo}/releases/download/updates/latest.json`)
