<template>
  <div class="ab-panel">
    <!-- ===== 相册列表 ===== -->
    <template v-if="!activeAlbum">
      <section class="ab-hero">
        <div class="hero-main">
          <div class="hero-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <path d="M3 7.5A2.5 2.5 0 0 1 5.5 5h3.4a2 2 0 0 1 1.6.8l1 1.4h6.9A2.5 2.5 0 0 1 21 9.7v7.3a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17z" />
            </svg>
          </div>
          <div class="hero-text">
            <span class="hero-eyebrow">ALBUMS</span>
            <h2>相册管理</h2>
            <p>按主题或项目把图片归入相册，方便批量取用与外链分发。</p>
          </div>
        </div>
        <div class="hero-side">
          <div class="hero-stat">
            <span class="hero-stat-label">相册数量</span>
            <b class="hero-stat-value">{{ albums.length }}</b>
          </div>
          <button class="hero-btn" type="button" :disabled="loading" @click="fetchAlbums">
            <svg :class="{ 'is-spin': loading }" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <polyline points="23 4 23 10 17 10" />
              <polyline points="1 20 1 14 7 14" />
              <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15" />
            </svg>
            刷新
          </button>
          <button class="hero-add" type="button" @click="openCreate">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" /></svg>
            新建相册
          </button>
        </div>
      </section>

      <div v-if="loading && albums.length === 0" class="ab-state">加载中...</div>
      <div v-else-if="albums.length === 0" class="empty-state">
        <span class="empty-icon">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7.5A2.5 2.5 0 0 1 5.5 5h3.4a2 2 0 0 1 1.6.8l1 1.4h6.9A2.5 2.5 0 0 1 21 9.7v7.3a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17z" /></svg>
        </span>
        <p>还没有相册</p>
        <span>创建一个相册，把图库中的图片按主题归类</span>
        <button class="hero-add" type="button" @click="openCreate">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" /></svg>
          新建相册
        </button>
      </div>
      <div v-else class="ab-grid">
        <div v-for="a in albums" :key="a.id" class="ab-card" @click="openAlbum(a)">
          <div class="ab-cover">
            <img v-if="a.cover_file_id && !a._coverError" :src="`/v/${a.cover_file_id}/thumb`" alt="" loading="lazy" @error="onCoverError($event, a)" />
            <div v-else class="ab-cover-empty">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2" /><circle cx="8.5" cy="8.5" r="1.5" /><polyline points="21 15 16 10 5 21" /></svg>
            </div>
            <div class="ab-cover-shade"></div>
            <span class="ab-count">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="3" /><circle cx="8.5" cy="8.5" r="1.4" /><path d="M21 15l-5-5L5 21" /></svg>
              {{ a.item_count }} 张
            </span>
            <div class="ab-cover-ops" @click.stop>
              <button type="button" class="cover-op" title="编辑相册" @click="openEdit(a)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9" /><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4Z" /></svg>
              </button>
              <button type="button" class="cover-op is-danger" title="删除相册" @click="removeAlbum(a)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18" /><path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2" /><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" /></svg>
              </button>
            </div>
          </div>
          <div class="ab-info">
            <div class="ab-name" :title="a.name">{{ a.name }}</div>
            <div class="ab-desc" :title="a.description || ''">{{ a.description || '暂无描述' }}</div>
            <div class="ab-meta">
              <span class="ab-meta-time">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9" /><polyline points="12 7 12 12 15 14" /></svg>
                更新于 {{ formatDate(a.updated_at) }}
              </span>
              <span class="ab-meta-open">
                打开相册
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><line x1="5" y1="12" x2="19" y2="12" /><polyline points="12 5 19 12 12 19" /></svg>
              </span>
            </div>
          </div>
        </div>
      </div>
    </template>

    <!-- ===== 相册详情 ===== -->
    <template v-else>
      <section class="ab-detail-head">
        <div class="ab-detail-left">
          <button class="ab-back" type="button" @click="closeAlbum">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="19" y1="12" x2="5" y2="12" /><polyline points="12 19 5 12 12 5" /></svg>
            返回相册
          </button>
          <div class="ab-detail-title">
            <h2>{{ activeAlbum.name }}</h2>
            <span class="ab-detail-count">{{ activeAlbum.items.length }} 张图片</span>
          </div>
          <p v-if="activeAlbum.description" class="ab-detail-desc">{{ activeAlbum.description }}</p>
        </div>
        <div class="ab-head-actions">
          <button class="hero-btn" type="button" :disabled="detailLoading" @click="reloadActive">
            <svg :class="{ 'is-spin': detailLoading }" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <polyline points="23 4 23 10 17 10" />
              <polyline points="1 20 1 14 7 14" />
              <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15" />
            </svg>
            刷新
          </button>
          <button class="hero-btn" type="button" @click="openEdit(activeAlbum)">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9" /><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4Z" /></svg>
            编辑相册
          </button>
          <button class="hero-add" type="button" @click="openPicker">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" /></svg>
            添加图片
          </button>
        </div>
      </section>

      <div v-if="detailLoading && activeAlbum.items.length === 0" class="ab-state">加载中...</div>
      <div v-else-if="activeAlbum.items.length === 0" class="empty-state">
        <span class="empty-icon">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="3" /><circle cx="8.5" cy="8.5" r="1.5" /><polyline points="21 15 16 10 5 21" /></svg>
        </span>
        <p>相册里还没有图片</p>
        <span>从图库选择图片加入这个相册</span>
        <button class="hero-add" type="button" @click="openPicker">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" /></svg>
          添加图片
        </button>
      </div>
      <div v-else class="ab-img-grid">
        <div v-for="obj in activeAlbum.items" :key="obj.id" class="ab-img-card" :class="{ 'is-cover': activeAlbum.cover_file_id === String(obj.id) }">
          <div class="ab-img-thumb" @click="openPreview(obj)">
            <img v-if="isImage(obj) && !obj._imgError" :src="`/v/${obj.id}/thumb`" :alt="nameOf(obj)" loading="lazy" @error="obj._imgError = true" />
            <span v-else class="ab-ext">{{ (obj.ext || 'FILE').toUpperCase() }}</span>
            <span v-if="activeAlbum.cover_file_id === String(obj.id)" class="ab-cover-badge">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 15 9 22 9.3 16.5 13.8 18.2 21 12 17 5.8 21 7.5 13.8 2 9.3 9 9" /></svg>
              封面
            </span>
            <span class="ab-thumb-hover">点击预览</span>
          </div>
          <div class="ab-img-info">
            <div class="ab-img-name" :title="nameOf(obj)">{{ nameOf(obj) }}</div>
            <div class="ab-img-meta">{{ formatFileSize(obj.size) }}</div>
          </div>
          <div class="ab-img-ops">
            <el-dropdown trigger="click" placement="top" @command="(fmt) => copyFormat(obj, fmt)">
              <button class="ab-btn is-primary">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13a5 5 0 007.54.54l3-3a5 5 0 00-7.07-7.07l-1.72 1.71" /><path d="M14 11a5 5 0 00-7.54-.54l-3 3a5 5 0 007.07 7.07l1.71-1.71" /></svg>
                复制外链
              </button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item v-for="f in FORMATS" :key="f" :command="f">{{ FORMAT_LABELS[f] }}</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <el-tooltip :content="activeAlbum.cover_file_id === String(obj.id) ? '当前封面' : '设为封面'" placement="top">
              <button class="ab-icon-btn" :class="{ 'is-active': activeAlbum.cover_file_id === String(obj.id) }" :disabled="activeAlbum.cover_file_id === String(obj.id)" @click="setCover(obj)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 15 9 22 9.3 16.5 13.8 18.2 21 12 17 5.8 21 7.5 13.8 2 9.3 9 9" /></svg>
              </button>
            </el-tooltip>
            <el-tooltip content="移出相册" placement="top">
              <button class="ab-icon-btn is-danger" @click="removeFromAlbum(obj)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18" /><path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2" /><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" /></svg>
              </button>
            </el-tooltip>
          </div>
        </div>
      </div>
    </template>

    <!-- 新建/编辑相册 -->
    <el-dialog v-model="dialogVisible" :title="editing ? '编辑相册' : '新建相册'" width="460px" :close-on-click-modal="false">
      <el-form label-position="top" @submit.prevent>
        <el-form-item label="相册名称">
          <el-input v-model="form.name" placeholder="例如：博客头图" maxlength="64" />
        </el-form-item>
        <el-form-item label="描述（可选）">
          <el-input v-model="form.description" type="textarea" :rows="3" placeholder="这个相册用来放什么图片" maxlength="256" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitAlbum">保存</el-button>
      </template>
    </el-dialog>

    <!-- 选择图片加入相册 -->
    <el-dialog v-model="pickerVisible" title="添加图片到相册" width="860px" top="6vh" :close-on-click-modal="false">
      <div class="pk-toolbar">
        <el-input v-model="picker.keyword" placeholder="搜索文件名" clearable class="pk-search" @keyup.enter="searchPicker" @clear="searchPicker" />
        <el-button @click="searchPicker">搜索</el-button>
        <span class="pk-selected">已选 {{ picker.selected.size }} 张</span>
      </div>
      <div v-loading="picker.loading" class="pk-grid">
        <div
          v-for="obj in picker.items"
          :key="obj.id"
          class="pk-card"
          :class="{ 'is-selected': picker.selected.has(String(obj.id)), 'is-existing': existingIds.has(String(obj.id)) }"
          @click="togglePick(obj)"
        >
          <div class="pk-thumb">
            <img v-if="isImage(obj) && !obj._imgError" :src="`/v/${obj.id}/thumb`" alt="" loading="lazy" @error="obj._imgError = true" />
            <span v-else class="ab-ext">{{ (obj.ext || 'FILE').toUpperCase() }}</span>
            <span class="pk-check">
              <svg v-if="picker.selected.has(String(obj.id))" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12" /></svg>
            </span>
            <span v-if="existingIds.has(String(obj.id))" class="pk-existing-tag">已在相册</span>
          </div>
          <div class="pk-name" :title="nameOf(obj)">{{ nameOf(obj) }}</div>
        </div>
        <div v-if="!picker.loading && picker.items.length === 0" class="pk-empty">没有找到图片</div>
      </div>
      <div class="pk-more">
        <el-button v-if="picker.total > picker.items.length" size="small" :loading="picker.loading" @click="loadPickerMore">
          加载更多（{{ picker.items.length }} / {{ picker.total }}）
        </el-button>
      </div>
      <template #footer>
        <el-button @click="pickerVisible = false">取消</el-button>
        <el-button type="primary" :loading="adding" :disabled="picker.selected.size === 0" @click="confirmPick">
          加入相册（{{ picker.selected.size }}）
        </el-button>
      </template>
    </el-dialog>

    <ImagePreviewDialog v-model="previewVisible" :obj="previewObj" @rename="onPreviewRename" @delete="onPreviewDelete" />
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { message } from '../utils/message'
import { apiFetch } from '../utils/api'
import { copyText, buildShareFormats } from '../utils/clipboard'
import { formatFileSize, formatDate, proxyFileUrl } from '../utils/file'
import ImagePreviewDialog from '../components/ImagePreviewDialog.vue'

const FORMATS = ['url', 'markdown', 'html', 'bbcode']
const FORMAT_LABELS = { url: '复制 URL', markdown: '复制 Markdown', html: '复制 HTML', bbcode: '复制 BBCode' }

const loading = ref(false)
const saving = ref(false)
const albums = ref([])
const activeAlbum = ref(null)
const detailLoading = ref(false)

const dialogVisible = ref(false)
const editing = ref(null)
const form = reactive({ name: '', description: '' })

const pickerVisible = ref(false)
const adding = ref(false)
const existingIds = ref(new Set())
const picker = reactive({
  keyword: '',
  page: 1,
  pageSize: 30,
  total: 0,
  items: [],
  selected: new Map(),
  loading: false,
})

const previewVisible = ref(false)
const previewObj = ref(null)

function isImage(obj) {
  return ['jpg', 'jpeg', 'png', 'gif', 'webp', 'svg', 'bmp'].includes((obj.ext || '').toLowerCase())
}
function nameOf(obj) {
  return obj.original_name || obj.file_name || (obj.object_key || '').split('/').pop() || '未命名'
}
function onCoverError(e, album) {
  e.target.style.display = 'none'
  if (album) album._coverError = true
}

async function fetchAlbums() {
  loading.value = true
  try {
    albums.value = await apiFetch('/api/albums')
  } catch (e) {
    message.error('加载相册失败：' + (e.message || e))
  } finally {
    loading.value = false
  }
}

async function reloadActive() {
  if (!activeAlbum.value) return
  detailLoading.value = true
  try {
    const data = await apiFetch('/api/albums/' + activeAlbum.value.id)
    activeAlbum.value = data
  } catch (e) {
    message.error('加载相册详情失败：' + (e.message || e))
  } finally {
    detailLoading.value = false
  }
}

function openCreate() {
  editing.value = null
  form.name = ''
  form.description = ''
  dialogVisible.value = true
}

function openEdit(a) {
  editing.value = a
  form.name = a.name || ''
  form.description = a.description || ''
  dialogVisible.value = true
}

async function submitAlbum() {
  if (!form.name.trim()) {
    message.warning('请输入相册名称')
    return
  }
  saving.value = true
  try {
    if (editing.value) {
      const updated = await apiFetch('/api/albums/' + editing.value.id, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: form.name.trim(), description: form.description.trim() }),
      })
      message.success('相册已更新')
      dialogVisible.value = false
      if (activeAlbum.value && activeAlbum.value.id === updated.id) {
        activeAlbum.value = { ...activeAlbum.value, ...updated }
      }
      fetchAlbums()
    } else {
      await apiFetch('/api/albums', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: form.name.trim(), description: form.description.trim() || null }),
      })
      message.success('相册已创建')
      dialogVisible.value = false
      fetchAlbums()
    }
  } catch (e) {
    message.error('保存失败：' + (e.message || e))
  } finally {
    saving.value = false
  }
}

async function removeAlbum(a) {
  try {
    await ElMessageBox.confirm(
      `确定删除相册 <strong>${a.name}</strong> 吗？相册内的图片不会被删除。`,
      '删除相册',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning', dangerouslyUseHTMLString: true }
    )
    await apiFetch('/api/albums/' + a.id, { method: 'DELETE' })
    message.success('相册已删除')
    if (activeAlbum.value && activeAlbum.value.id === a.id) activeAlbum.value = null
    fetchAlbums()
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') message.error('删除失败：' + (e.message || e))
  }
}

function openAlbum(a) {
  activeAlbum.value = { ...a, items: [] }
  reloadActive()
}
function closeAlbum() {
  activeAlbum.value = null
  fetchAlbums()
}

async function openPicker() {
  existingIds.value = new Set((activeAlbum.value?.items || []).map((x) => String(x.id)))
  picker.keyword = ''
  picker.page = 1
  picker.items = []
  picker.selected = new Map()
  picker.total = 0
  pickerVisible.value = true
  await searchPicker()
}

async function fetchPickerPage(reset = false) {
  picker.loading = true
  try {
    const params = new URLSearchParams({
      page: String(picker.page),
      page_size: String(picker.pageSize),
      sort_by: 'created_at',
      order: 'desc',
    })
    if (picker.keyword.trim()) params.set('keyword', picker.keyword.trim())
    const data = await apiFetch('/api/files?' + params.toString())
    const list = data.items || []
    picker.items = reset ? list : [...picker.items, ...list]
    picker.total = data.total || 0
  } catch (e) {
    message.error('加载图库失败：' + (e.message || e))
  } finally {
    picker.loading = false
  }
}

async function searchPicker() {
  picker.page = 1
  picker.items = []
  await fetchPickerPage(true)
}

async function loadPickerMore() {
  picker.page += 1
  await fetchPickerPage(false)
}

function togglePick(obj) {
  const id = String(obj.id)
  if (existingIds.value.has(id)) return
  const next = new Map(picker.selected)
  if (next.has(id)) next.delete(id)
  else next.set(id, obj)
  picker.selected = next
}

async function confirmPick() {
  if (picker.selected.size === 0) return
  adding.value = true
  try {
    const res = await apiFetch(`/api/albums/${activeAlbum.value.id}/items`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ file_ids: [...picker.selected.keys()] }),
    })
    message.success(`已加入 ${res.added.length} 张图片`)
    pickerVisible.value = false
    await reloadActive()
  } catch (e) {
    message.error('添加失败：' + (e.message || e))
  } finally {
    adding.value = false
  }
}

async function removeFromAlbum(obj) {
  try {
    await apiFetch(`/api/albums/${activeAlbum.value.id}/items/${obj.id}`, { method: 'DELETE' })
    activeAlbum.value.items = activeAlbum.value.items.filter((x) => x.id !== obj.id)
    message.success('已移出相册')
  } catch (e) {
    message.error('移出失败：' + (e.message || e))
  }
}

async function setCover(obj) {
  try {
    const updated = await apiFetch('/api/albums/' + activeAlbum.value.id, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ cover_file_id: obj.id }),
    })
    activeAlbum.value.cover_file_id = updated.cover_file_id
    message.success('已设为相册封面')
  } catch (e) {
    message.error('设置封面失败：' + (e.message || e))
  }
}

async function copyFormat(obj, fmt) {
  const formats = buildShareFormats(proxyFileUrl(obj), nameOf(obj))
  const target = formats.find((f) => f.key === fmt)
  if (target) await copyText(target.value, `已复制 ${target.label}`)
}

function openPreview(obj) {
  previewObj.value = obj
  previewVisible.value = true
}

async function onPreviewRename(obj) {
  try {
    const { value } = await ElMessageBox.prompt('输入新的文件名', '重命名', {
      inputValue: nameOf(obj),
      confirmButtonText: '保存',
      cancelButtonText: '取消',
      inputValidator: (v) => (!!v && !!v.trim()) || '文件名不能为空',
    })
    const name = value.trim()
    await apiFetch('/api/files/' + obj.id, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ original_name: name }),
    })
    obj.original_name = name
    if (previewObj.value && previewObj.value.id === obj.id) previewObj.value.original_name = name
    message.success('重命名成功')
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') message.error('重命名失败：' + (e.message || e))
  }
}

async function onPreviewDelete(obj) {
  try {
    await ElMessageBox.confirm(`确定要删除文件 <strong>${nameOf(obj)}</strong> 吗？此操作不可恢复。`, '确认删除', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning',
      dangerouslyUseHTMLString: true,
    })
    await apiFetch('/api/files/' + obj.id, { method: 'DELETE' })
    previewVisible.value = false
    if (activeAlbum.value) {
      activeAlbum.value.items = activeAlbum.value.items.filter((x) => x.id !== obj.id)
    }
    message.success('删除成功')
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') message.error('删除失败：' + (e.message || e))
  }
}

onMounted(fetchAlbums)
</script>

<style scoped>
.ab-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

/* ===== 顶部概览（列表 / 详情共用） ===== */
.ab-hero,
.ab-detail-head {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 16px 20px;
  border-radius: var(--radius-lg);
  background:
    radial-gradient(120% 160% at 100% 0%, var(--glow-2), transparent 60%),
    var(--grad-brand-soft);
  border: 1px solid var(--border-accent);
  overflow: hidden;
}
.ab-hero::before,
.ab-detail-head::before {
  content: "";
  position: absolute;
  inset: 0 0 auto 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(162, 173, 255, 0.5), transparent);
}
.ab-hero::after,
.ab-detail-head::after {
  content: "";
  position: absolute;
  right: -70px;
  top: -100px;
  width: 240px;
  height: 240px;
  border-radius: 50%;
  background: radial-gradient(circle, var(--glow-1), transparent 68%);
  pointer-events: none;
}
.hero-main {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.hero-icon {
  width: 44px;
  height: 44px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 13px;
  color: #fff;
  background: var(--grad-brand);
  box-shadow: 0 10px 22px -12px rgba(47, 125, 246, 0.7), inset 0 1px 0 rgba(255, 255, 255, 0.32);
}
.hero-icon svg { width: 22px; height: 22px; }
.hero-text { min-width: 0; }
.hero-eyebrow {
  display: inline-flex;
  align-items: center;
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.1em;
  color: var(--accent-light);
  margin-bottom: 3px;
}
.hero-text h2 {
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1.35;
  letter-spacing: -0.01em;
}
.hero-text p {
  margin: 5px 0 0;
  max-width: 680px;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--text-secondary);
}
.hero-side {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}
.hero-stat {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 1px;
  padding: 6px 12px;
  border-radius: 11px;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  box-shadow: var(--shadow-sm);
}
.hero-stat-label { font-size: 10.5px; color: var(--text-tertiary); }
.hero-stat-value {
  font-size: 17px;
  font-weight: 750;
  color: var(--accent-light);
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
}
.hero-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 34px;
  padding: 0 13px;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: var(--shadow-sm);
  transition: all 0.16s ease;
  white-space: nowrap;
}
.hero-btn svg { width: 14px; height: 14px; }
.hero-btn:hover:not(:disabled) {
  color: var(--accent-light);
  border-color: var(--border-accent);
  background: var(--accent-bg);
}
.hero-btn:disabled { opacity: 0.6; cursor: not-allowed; }
.hero-add {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 34px;
  padding: 0 14px;
  border: none;
  border-radius: 10px;
  background: var(--grad-brand);
  color: #fff;
  font-size: 12.5px;
  font-weight: 650;
  cursor: pointer;
  white-space: nowrap;
  box-shadow: 0 10px 20px -12px rgba(47, 125, 246, 0.75), inset 0 1px 0 rgba(255, 255, 255, 0.26);
  transition: transform 0.16s ease, box-shadow 0.16s ease;
}
.hero-add svg { width: 14px; height: 14px; }
.hero-add:hover { transform: translateY(-1px); box-shadow: 0 12px 24px -12px rgba(47, 125, 246, 0.85); }
.is-spin { animation: ab-spin 0.9s linear infinite; }
@keyframes ab-spin { to { transform: rotate(360deg); } }

/* ===== 详情头部 ===== */
.ab-detail-left {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  min-width: 0;
}
.ab-back {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 30px;
  padding: 0 10px;
  border-radius: 9px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: var(--shadow-sm);
  transition: all 0.16s ease;
  white-space: nowrap;
}
.ab-back svg { width: 13px; height: 13px; }
.ab-back:hover { color: var(--accent-light); border-color: var(--border-accent); background: var(--accent-bg); }
.ab-detail-title { display: flex; align-items: center; gap: 9px; flex-wrap: wrap; min-width: 0; }
.ab-detail-title h2 {
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: -0.01em;
  line-height: 1.35;
}
.ab-detail-count {
  font-size: 11.5px;
  font-weight: 650;
  color: var(--accent-light);
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  padding: 2px 9px;
  border-radius: 99px;
  box-shadow: var(--shadow-sm);
}
.ab-detail-desc {
  flex-basis: 100%;
  margin: 0;
  font-size: 12px;
  color: var(--text-tertiary);
  line-height: 1.5;
}
.ab-head-actions {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  flex-shrink: 0;
}

.ab-state {
  padding: 60px 0;
  font-size: 13px;
  color: var(--text-tertiary);
  text-align: center;
}
.empty-state span:not(.empty-icon) { font-size: 12.5px; }

/* ===== 相册卡片 ===== */
.ab-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(232px, 1fr));
  gap: 14px;
}
.ab-card {
  position: relative;
  display: flex;
  flex-direction: column;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: 16px;
  overflow: hidden;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04), 0 8px 24px -20px rgba(15, 23, 42, 0.25);
  cursor: pointer;
  transition: transform 0.22s cubic-bezier(0.4, 0, 0.2, 1), border-color 0.22s ease, box-shadow 0.22s ease;
}
.ab-card:hover {
  transform: translateY(-3px);
  border-color: var(--border-accent);
  box-shadow: 0 18px 38px -22px rgba(47, 125, 246, 0.55), 0 0 0 1px var(--border-accent);
}
.ab-cover {
  position: relative;
  aspect-ratio: 16 / 10;
  background:
    radial-gradient(80% 80% at 50% 0%, var(--accent-bg), transparent 70%),
    var(--bg-elevated);
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}
.ab-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
  transition: transform 0.35s ease;
}
.ab-card:hover .ab-cover img { transform: scale(1.06); }
.ab-cover-empty { color: var(--text-tertiary); opacity: 0.6; }
.ab-cover-empty svg { width: 38px; height: 38px; }
.ab-cover-shade {
  position: absolute;
  inset: auto 0 0 0;
  height: 52%;
  background: linear-gradient(180deg, transparent, rgba(10, 18, 36, 0.42));
  pointer-events: none;
}
.ab-count {
  position: absolute;
  left: 9px;
  bottom: 9px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 23px;
  padding: 0 9px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 650;
  color: #fff;
  background: rgba(15, 23, 42, 0.5);
  border: 1px solid rgba(255, 255, 255, 0.24);
  backdrop-filter: blur(8px);
  font-variant-numeric: tabular-nums;
}
.ab-count svg { width: 11px; height: 11px; opacity: 0.9; }
.ab-cover-ops {
  position: absolute;
  top: 9px;
  right: 9px;
  display: flex;
  gap: 6px;
  opacity: 0;
  transform: translateY(-3px);
  transition: opacity 0.18s ease, transform 0.18s ease;
}
.ab-card:hover .ab-cover-ops { opacity: 1; transform: translateY(0); }
.cover-op {
  width: 28px;
  height: 28px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 9px;
  border: 1px solid rgba(255, 255, 255, 0.35);
  background: rgba(255, 255, 255, 0.82);
  color: var(--text-secondary);
  cursor: pointer;
  backdrop-filter: blur(8px);
  box-shadow: 0 4px 12px -6px rgba(15, 23, 42, 0.35);
  transition: all 0.16s ease;
}
.cover-op svg { width: 14px; height: 14px; }
.cover-op:hover { color: var(--accent-light); background: #fff; transform: translateY(-1px); }
.cover-op.is-danger:hover { color: var(--error); background: #fff; }

.ab-info {
  padding: 10px 12px 10px;
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}
.ab-name {
  font-size: 13.5px;
  font-weight: 650;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  line-height: 1.4;
}
.ab-desc {
  font-size: 11.5px;
  color: var(--text-tertiary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  line-height: 1.5;
}
.ab-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 5px;
  padding-top: 6px;
  border-top: 1px dashed var(--border-subtle);
  font-size: 10.5px;
  color: var(--text-tertiary);
}
.ab-meta-time {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.ab-meta-time svg { width: 11px; height: 11px; flex-shrink: 0; opacity: 0.8; }
.ab-meta-open {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  flex-shrink: 0;
  color: var(--accent-light);
  font-weight: 600;
  opacity: 0;
  transform: translateX(-3px);
  transition: opacity 0.18s ease, transform 0.18s ease;
}
.ab-meta-open svg { width: 11px; height: 11px; }
.ab-card:hover .ab-meta-open { opacity: 1; transform: translateX(0); }

/* ===== 相册内图片卡片 ===== */
.ab-img-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(212px, 1fr));
  gap: 12px;
}
.ab-img-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: 14px;
  overflow: hidden;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
  display: flex;
  flex-direction: column;
  transition: transform 0.2s ease, border-color 0.2s ease, box-shadow 0.2s ease;
}
.ab-img-card:hover {
  transform: translateY(-2px);
  border-color: var(--border-accent);
  box-shadow: 0 14px 30px -20px rgba(47, 125, 246, 0.5);
}
.ab-img-card.is-cover { border-color: rgba(47, 125, 246, 0.38); }
.ab-img-thumb {
  position: relative;
  aspect-ratio: 16 / 10;
  background: var(--bg-hover);
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  cursor: pointer;
}
.ab-img-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; transition: transform 0.3s ease; }
.ab-img-card:hover .ab-img-thumb img { transform: scale(1.05); }
.ab-thumb-hover {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(10, 18, 36, 0.4);
  color: #fff;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.02em;
  opacity: 0;
  transition: opacity 0.18s ease;
}
.ab-img-card:hover .ab-thumb-hover { opacity: 1; }
.ab-cover-badge {
  position: absolute;
  left: 8px;
  top: 8px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 22px;
  padding: 0 8px;
  border-radius: 999px;
  font-size: 10.5px;
  font-weight: 650;
  color: #fff;
  background: var(--grad-brand);
  box-shadow: 0 6px 14px -8px rgba(47, 125, 246, 0.9);
}
.ab-cover-badge svg { width: 10px; height: 10px; fill: currentColor; }
.ab-ext { font-size: 14px; font-weight: 700; letter-spacing: 0.08em; color: var(--text-tertiary); }
.ab-img-info { padding: 8px 10px 2px; min-width: 0; }
.ab-img-name {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-primary);
  line-height: 1.4;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.ab-img-meta { font-size: 11px; color: var(--text-tertiary); margin-top: 1px; }
.ab-img-ops {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 7px 10px 9px;
}
.ab-btn {
  flex: 1;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  min-width: 0;
  height: 28px;
  padding: 0 8px;
  border-radius: 8px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  color: var(--text-secondary);
  font-size: 11.5px;
  font-weight: 550;
  cursor: pointer;
  transition: all 0.16s ease;
  white-space: nowrap;
}
.ab-btn svg { width: 12px; height: 12px; flex-shrink: 0; }
.ab-btn.is-primary {
  color: var(--accent-light);
  border-color: var(--border-accent);
  background: var(--accent-bg);
}
.ab-btn.is-primary:hover { color: #fff; background: var(--grad-brand); border-color: transparent; }
.ab-icon-btn {
  width: 28px;
  height: 28px;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  color: var(--text-secondary);
  cursor: pointer;
  transition: all 0.16s ease;
}
.ab-icon-btn svg { width: 13px; height: 13px; }
.ab-icon-btn:hover:not(:disabled) { color: var(--accent-light); border-color: var(--border-accent); background: var(--accent-bg); }
.ab-icon-btn.is-active { color: var(--accent-light); border-color: var(--border-accent); background: var(--accent-bg); }
.ab-icon-btn.is-active svg { fill: currentColor; }
.ab-icon-btn:disabled { cursor: default; opacity: 0.85; }
.ab-icon-btn.is-danger:hover { color: var(--error); border-color: rgba(239, 68, 68, 0.35); background: var(--error-bg); }

/* ===== 图片选择器 ===== */
.pk-toolbar { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; flex-wrap: wrap; }
.pk-search { max-width: 320px; }
.pk-selected { margin-left: auto; font-size: 12.5px; color: var(--accent-light); font-weight: 600; }
.pk-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 12px;
  max-height: 52vh;
  overflow-y: auto;
  padding: 4px;
  min-height: 160px;
}
.pk-card {
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  overflow: hidden;
  background: var(--bg-card);
  cursor: pointer;
  transition: all 0.16s ease;
}
.pk-card:hover { border-color: var(--border-accent); transform: translateY(-1px); }
.pk-card.is-selected { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-bg); }
.pk-card.is-existing { opacity: 0.5; cursor: not-allowed; }
.pk-thumb {
  position: relative;
  aspect-ratio: 4 / 3;
  background: var(--bg-hover);
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}
.pk-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
.pk-check {
  position: absolute;
  top: 6px;
  right: 6px;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  border: 2px solid #fff;
  background: rgba(0, 0, 0, 0.35);
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
}
.pk-check svg { width: 12px; height: 12px; }
.pk-card.is-selected .pk-check { background: var(--accent); border-color: var(--accent); }
.pk-existing-tag {
  position: absolute;
  left: 6px;
  top: 6px;
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 99px;
  background: rgba(0, 0, 0, 0.55);
  color: #fff;
}
.pk-name {
  padding: 6px 8px;
  font-size: 12px;
  color: var(--text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.pk-empty { grid-column: 1 / -1; text-align: center; padding: 40px 0; color: var(--text-tertiary); font-size: 13px; }
.pk-more { display: flex; justify-content: center; margin-top: 10px; }

/* ===== 响应式 ===== */
@media (max-width: 900px) {
  .ab-hero,
  .ab-detail-head { flex-direction: column; align-items: flex-start; }
  .hero-side,
  .ab-head-actions { width: 100%; justify-content: flex-start; }
}
@media (max-width: 640px) {
  .ab-grid { grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 10px; }
  .ab-img-grid { grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 10px; }
  .ab-cover-ops { opacity: 1; transform: none; }
  .ab-meta-open { opacity: 1; transform: none; }
}
</style>
