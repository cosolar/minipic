// 统一同步项目各处的版本号
// 用法：node scripts/set-version.mjs 2027.1.3（或 2027.1.3-beta.1）
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const version = (process.argv[2] || '').trim().replace(/^v/, '')
if (!/^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$/.test(version)) {
  console.error('用法：node scripts/set-version.mjs <版本号>，例如 2027.1.3 或 2027.1.3-beta.1')
  process.exit(1)
}

// PEP 440 规范：2027.1.3-beta.1 → 2027.1.3b1
function pep440(v) {
  const [base, pre] = v.split('-')
  if (!pre) return base
  const m = pre.match(/^(alpha|beta|rc|a|b)\.?(\d+)$/i)
  if (!m) return v
  const kind = { alpha: 'a', beta: 'b', rc: 'rc', a: 'a', b: 'b' }[m[1].toLowerCase()]
  return `${base}${kind}${m[2]}`
}

function update(rel, replacer) {
  const file = path.join(root, rel)
  const before = fs.readFileSync(file, 'utf8')
  const after = replacer(before)
  if (after === before) {
    console.warn(`未变化：${rel}`)
    return
  }
  fs.writeFileSync(file, after)
  console.log(`已更新：${rel}`)
}

const setJsonVersion = (rel) =>
  update(rel, (s) => {
    const data = JSON.parse(s)
    data.version = version
    if (data.packages && data.packages['']) data.packages[''].version = version
    return JSON.stringify(data, null, 2) + '\n'
  })

update('pyproject.toml', (s) => s.replace(/^version = "[^"]+"/m, `version = "${version}"`))
update('app/config.py', (s) =>
  s.replace(/APP_VERSION: str = "[^"]+"/, `APP_VERSION: str = "${version}"`)
)
setJsonVersion('front/package.json')
setJsonVersion('front/package-lock.json')
setJsonVersion('desktop/package.json')
setJsonVersion('desktop/package-lock.json')
setJsonVersion('desktop/src-tauri/tauri.conf.json')
update('desktop/src-tauri/Cargo.toml', (s) =>
  s.replace(/^version = "[^"]+"/m, `version = "${version}"`)
)
update('desktop/src-tauri/Cargo.lock', (s) =>
  s.replace(
    /(\[\[package\]\]\r?\nname = "minipic-desktop"\r?\nversion = ")[^"]+(")/,
    `$1${version}$2`
  )
)
update('uv.lock', (s) =>
  s.replace(
    /(\[\[package\]\]\r?\nname = "minipic"\r?\nversion = ")[^"]+(")/,
    `$1${pep440(version)}$2`
  )
)

console.log(`版本号已统一为 ${version}（PEP 440: ${pep440(version)}）`)
