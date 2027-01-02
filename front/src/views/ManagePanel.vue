<template>
  <div class="manage-panel">
    <el-card shadow="never" class="manage-card">
      <div class="manage-body">
        <!-- 左侧：存储桶筛选（仅管理员可见） -->
        <aside v-if="isAdmin" class="bucket-sidebar">
          <div class="sidebar-section">
            <div class="sidebar-section-header">
              <span class="sidebar-section-icon">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 16V8a2 2 0 00-1-1.73l-7-4a2 2 0 00-2 0l-7 4A2 2 0 003 8v8a2 2 0 001 1.73l7 4a2 2 0 002 0l7-4A2 2 0 0021 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/></svg>
              </span>
              <span class="sidebar-section-title">存储桶</span>
            </div>
            <div class="bucket-list">
              <button class="bucket-item" :class="{ 'is-active': selectedBucket === '' }" @click="selectBucket('')">
                <span class="bucket-item-icon">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>
                </span>
                <span class="bucket-item-name">全部图片</span>
                <span class="bucket-item-count">{{ allCount }}</span>
              </button>
              <button v-for="b in buckets" :key="b.bucket" class="bucket-item" :class="{ 'is-active': selectedBucket === b.bucket }" @click="selectBucket(b.bucket)">
                <span class="bucket-item-icon">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M21 16V8a2 2 0 00-1-1.73l-7-4a2 2 0 00-2 0l-7 4A2 2 0 003 8v8a2 2 0 001 1.73l7 4a2 2 0 002 0l7-4A2 2 0 0021 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/></svg>
                </span>
                <span class="bucket-item-name" :title="b.bucket">{{ b.bucket }}</span>
                <span class="bucket-item-count">{{ b.count }}</span>
              </button>
            </div>
            <div v-if="bucketsLoading" class="bucket-loading"><el-icon class="is-loading" :size="16"><Loading /></el-icon></div>
            <div v-else-if="buckets.length === 0" class="bucket-empty">暂无存储桶</div>
          </div>
        </aside>

        <div class="manage-main">
      <!-- 工具栏 -->
      <div class="mgmt-toolbar">
        <div class="toolbar-row">
          <!-- 搜索区 -->
          <div class="toolbar-search-wrap">
            <el-input v-model="searchQuery" placeholder="搜索文件名..." clearable class="toolbar-search">
              <template #prefix>
                <el-icon><Search /></el-icon>
              </template>
            </el-input>
          </div>

          <!-- 筛选排序组 -->
          <div class="toolbar-group">
            <el-select
              v-model="selectedTag"
              placeholder="按标签筛选"
              clearable
              size="small"
              class="tag-filter-select"
              @change="onTagFilterChange"
            >
              <el-option v-for="t in tagOptions" :key="t.tag" :label="`${t.tag}（${t.count}）`" :value="t.tag" />
            </el-select>

            <el-dropdown trigger="click" @command="onSortCommand">
              <button class="tg-btn tg-sort" :class="{ 'is-active': sortOrder !== 'desc' }" title="排序方式">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18M6 12h12M9 18h6"/></svg>
                <span>{{ sortLabel }}</span>
                <svg class="tg-arrow" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>
              </button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item v-for="opt in sortOptions" :key="opt.value" :command="opt.value" :class="{ 'is-active': sortOrder === opt.value }">{{ opt.label }}</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>

            <button class="tg-btn tg-calendar" :class="{ 'is-active': showDateFilter || dateStart || dateEnd }" @click="showDateFilter = !showDateFilter" title="时间筛选">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
              <span>时间</span>
              <span v-if="dateStart || dateEnd" class="tg-dot"></span>
            </button>

          </div>

          <div class="toolbar-divider"></div>

          <!-- 操作组 -->
          <div class="toolbar-group">
            <button class="tg-btn tg-refresh tg-btn-icon" @click="refreshAll" title="刷新列表">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" :class="{ 'spin-once': loading }"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 11-2.12-9.36L23 10"/></svg>
              <span>刷新</span>
            </button>

            <button class="tg-btn tg-batch" :class="{ 'is-batch-active': selectionMode }" @click="toggleSelectionMode" title="批量选择">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 01-2 2H5a2 2 0 01-2-2V5a2 2 0 012-2h11"/></svg>
              <span>{{ selectionMode ? '退出' : '批量' }}</span>
            </button>
          </div>

          <!-- 视图切换 -->
          <div class="view-switch" title="切换视图">
            <button class="view-switch-btn" :class="{ 'is-active': viewMode === 'grid' }" @click="viewMode = 'grid'" title="网格视图">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>
            </button>
            <button class="view-switch-btn" :class="{ 'is-active': viewMode === 'list' }" @click="viewMode = 'list'" title="列表视图">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/></svg>
            </button>
          </div>
        </div>
        <!-- 批量选择状态栏 -->
        <transition name="batch-slide">
          <div v-if="selectionMode" class="batch-bar">
            <div class="batch-bar-accent"></div>
            <div class="batch-bar-inner">
              <div class="batch-bar-left">
                <div class="batch-count-badge" :class="{ 'has-count': selectedCount > 0 }">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                  <span class="batch-count-num">{{ selectedCount }}</span>
                </div>
                <span class="batch-count-label">已选项目</span>
              </div>
              <div class="batch-bar-actions">
                <button class="batch-action-btn" @click="selectAllVisible">全选当前页</button>
                <button class="batch-action-btn" :disabled="selectedCount === 0" @click="clearSelection">清空选择</button>
                <button class="batch-action-btn batch-action-danger" :disabled="selectedCount === 0 || batchDeleting" @click="batchDelete">{{ batchDeleting ? '删除中' : '删除选中' }}</button>
                <button class="batch-action-btn batch-action-close" @click="exitSelectionMode" title="退出选择"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg></button>
              </div>
            </div>
          </div>
        </transition>
        <transition name="filter-slide">
          <div v-show="showDateFilter" class="toolbar-filter-row">
            <div class="date-range-group">
              <el-date-picker v-model="dateStart" type="date" placeholder="开始日期" size="small" value-format="YYYY-MM-DD" clearable class="date-picker-single" />
              <span class="date-range-sep">→</span>
              <el-date-picker v-model="dateEnd" type="date" placeholder="结束日期" size="small" value-format="YYYY-MM-DD" clearable class="date-picker-single" />
            </div>
            <el-button-group size="small" class="date-presets">
              <el-button :type="datePreset === 'today' ? 'primary' : ''" @click="setDatePreset('today')">今天</el-button>
              <el-button :type="datePreset === 'week' ? 'primary' : ''" @click="setDatePreset('week')">本周</el-button>
              <el-button :type="datePreset === 'month' ? 'primary' : ''" @click="setDatePreset('month')">本月</el-button>
            </el-button-group>
          </div>
        </transition>
      </div>

      <!-- 内容区域（可滚动） -->
      <div class="mgmt-content">
      <!-- 加载中 -->
      <div v-if="loading" class="mgmt-loading">
        <div class="loading-spinner">
          <el-icon class="is-loading" :size="28"><Loading /></el-icon>
        </div>
        <p>加载中...</p>
      </div>

      <!-- 空状态 -->
      <div v-else-if="currentObjects.length === 0" class="mgmt-empty">
        <div class="empty-icon">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round">
            <rect x="3" y="3" width="18" height="18" rx="2" ry="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/>
          </svg>
        </div>
        <p class="empty-title">暂无文件</p>
      </div>

      <!-- 网格视图 -->
      <div v-else-if="viewMode === 'grid'" class="mgmt-grid">
        <div v-for="obj in displayObjects" :key="obj.id"
          class="mgmt-grid-item"
          :class="{ 'is-selected': isSelected(obj), 'is-selectable': selectionMode }"
          @click="handleItemClick(obj)">
          <div class="mgmt-grid-checkbox" :class="{ 'is-checked': isSelected(obj), 'is-visible': selectionMode }" @click.stop="toggleSelection(obj)">
            <svg v-if="isSelected(obj)" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
          </div>
          <div class="mgmt-grid-format">{{ getExt(obj).toUpperCase() }}</div>
          <div class="mgmt-grid-thumb">
            <img v-if="isImage(obj) && !obj._imgError" :src="getThumbUrl(obj)" alt="" loading="lazy" @error="() => { obj._imgError = true }">
            <div v-if="!isImage(obj) || obj._imgError" class="thumb-placeholder">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>
              <span v-if="obj._imgError" class="thumb-placeholder-text">加载失败</span>
              <span v-else class="ext-label">{{ getExt(obj).toUpperCase() }}</span>
            </div>
            <div class="mgmt-grid-overlay">
              <el-tooltip :content="isFavorite(obj) ? '取消收藏' : '收藏'" placement="top"><button class="overlay-btn" :class="{ 'is-fav': isFavorite(obj) }" @click.stop="toggleFavorite(obj)"><svg viewBox="0 0 24 24" :fill="isFavorite(obj) ? 'currentColor' : 'none'" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2 L15 9 L22 9.3 L16.5 13.8 L18.2 21 L12 17 L5.8 21 L7.5 13.8 L2 9.3 L9 9 Z"/></svg></button></el-tooltip>
              <el-tooltip content="复制链接" placement="top"><button class="overlay-btn" @click.stop="copyUrl(obj)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13a5 5 0 007.54.54l3-3a5 5 0 00-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 00-7.54-.54l-3 3a5 5 0 007.07 7.07l1.71-1.71"/></svg></button></el-tooltip>
              <el-tooltip :content="obj.short_url ? '复制短链' : '生成并复制短链'" placement="top"><button class="overlay-btn" @click.stop="copyShortLink(obj)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 17H7A5 5 0 0 1 7 7h2"/><path d="M15 7h2a5 5 0 1 1 0 10h-2"/><line x1="8" y1="12" x2="16" y2="12"/></svg></button></el-tooltip>
              <el-tooltip v-if="canDelete(obj)" content="删除" placement="top"><button class="overlay-btn danger" @click.stop="deleteObject(obj)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 01-2 2H7a2 2 0 01-2-2V6m3 0V4a2 2 0 012-2h4a2 2 0 012 2v2"/></svg></button></el-tooltip>
            </div>
          </div>
          <div class="mgmt-grid-info">
            <div class="mgmt-grid-name" :title="getFileName(obj)">{{ getFileName(obj) }}</div>
            <div class="mgmt-grid-meta">
              <span>{{ formatFileSize(obj.size) }}</span>
              <span v-if="formatResolution(obj)">· {{ formatResolution(obj) }}</span>
            </div>
            <div class="mgmt-grid-footer">
              <span class="mgmt-grid-time">{{ relativeTime(obj.created_at) }}</span>
              <span class="mgmt-grid-owner" :title="'上传人：' + (obj.owner_name || 'SYSTEM')">
                <img
                  v-if="obj.owner_avatar && !obj._ownerAvatarError"
                  class="owner-avatar-img"
                  :src="apiBase + obj.owner_avatar"
                  alt=""
                  loading="lazy"
                  @error="obj._ownerAvatarError = true"
                />
                <i v-else class="owner-avatar">{{ ownerInitial(obj.owner_name) }}</i>
                <span class="owner-name">{{ obj.owner_name || 'SYSTEM' }}</span>
              </span>
            </div>
            <div v-if="parseTags(obj.tags).length" class="mgmt-grid-tags">
              <span v-for="t in parseTags(obj.tags).slice(0, 4)" :key="t" class="mgmt-tag-chip" :title="t">{{ t }}</span>
              <span v-if="parseTags(obj.tags).length > 4" class="mgmt-tag-more">+{{ parseTags(obj.tags).length - 4 }}</span>
            </div>
          </div>
        </div>
      </div>

      <!-- 列表视图 -->
      <div v-else class="mgmt-list">
        <div v-for="obj in displayObjects" :key="obj.id"
          class="mgmt-list-item"
          :class="{ 'is-selected': isSelected(obj) }"
          @click="handleItemClick(obj)">
          <div v-if="selectionMode" class="mgmt-list-checkbox" :class="{ 'is-checked': isSelected(obj) }" @click.stop="toggleSelection(obj)">
            <svg v-if="isSelected(obj)" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
          </div>
          <div class="mgmt-list-thumb">
            <img v-if="isImage(obj) && !obj._imgError" :src="getThumbUrl(obj)" alt="" loading="lazy" @error="() => { obj._imgError = true }">
            <div v-if="!isImage(obj) || obj._imgError" class="thumb-placeholder thumb-placeholder-sm">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>
              <span v-if="!obj._imgError" class="ext-label">{{ getExt(obj).toUpperCase() }}</span>
            </div>
          </div>
          <div class="mgmt-list-info">
            <div class="mgmt-list-name" :title="getFileName(obj)">{{ getFileName(obj) }}</div>
            <div class="mgmt-list-meta">{{ formatFileSize(obj.size) }} · {{ formatDate(obj.created_at) }}</div>
            <div v-if="parseTags(obj.tags).length" class="mgmt-list-tags">
              <span v-for="t in parseTags(obj.tags)" :key="t" class="mgmt-tag-chip">{{ t }}</span>
            </div>
          </div>
          <div v-if="!selectionMode" class="mgmt-list-actions" @click.stop>
            <el-tooltip :content="isFavorite(obj) ? '取消收藏' : '收藏'" placement="top"><el-button :icon="isFavorite(obj) ? StarFilled : Star" size="small" text @click.stop="toggleFavorite(obj)">{{ isFavorite(obj) ? '已收藏' : '收藏' }}</el-button></el-tooltip>
            <el-tooltip content="复制链接" placement="top"><el-button :icon="Link" size="small" text @click.stop="copyUrl(obj)">复制</el-button></el-tooltip>
            <el-tooltip :content="obj.short_url ? '复制短链 ' + obj.short_url : '生成短链并复制'" placement="top"><el-button size="small" text @click.stop="copyShortLink(obj)">短链</el-button></el-tooltip>
            <el-tooltip v-if="canDelete(obj)" content="编辑名称 / 标签" placement="top"><el-button :icon="Edit" size="small" text @click.stop="renameObject(obj)">编辑</el-button></el-tooltip>
            <el-tooltip v-if="canDelete(obj)" content="删除" placement="top"><el-button :icon="Delete" size="small" text type="danger" @click.stop="deleteObject(obj)">删除</el-button></el-tooltip>
          </div>
        </div>
      </div>
      </div>

      <!-- 分页 - 始终在底部 -->
      <div class="mgmt-pagination">
        <span class="pagination-total">共 {{ total }} 张图片</span>
        <div class="pagination-controls">
          <button class="pagination-btn" :disabled="!hasPrevPage" @click="goPrevPage">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 18 9 12 15 6"/></svg>
          </button>
          <button v-for="p in visiblePages" :key="p" class="pagination-page" :class="{ 'is-active': p === currentPage, 'is-ellipsis': p === '...' }" :disabled="p === '...'" @click="typeof p === 'number' && goToPage(p)">{{ p }}</button>
          <button class="pagination-btn" :disabled="!hasNextPage" @click="goNextPage">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6"/></svg>
          </button>
        </div>
        <div class="pagination-size">
          <span>{{ pageSize }}条/页</span>
          <el-dropdown trigger="click" @command="onPageSizeChange">
            <el-icon class="size-arrow"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg></el-icon>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item v-for="s in pageSizeOptions" :key="s" :command="s" :class="{ 'is-active': pageSize === s }">{{ s }}条/页</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </div>
        </div><!-- /.manage-main -->
      </div><!-- /.manage-body -->
    </el-card>

    <ImagePreviewDialog v-model="previewVisible" :obj="previewObj" @rename="renameObject" @delete="deleteObject" />

    <!-- 重命名弹窗 -->
    <el-dialog v-model="renameVisible" title="编辑文件信息" width="480px" destroy-on-close>
      <div v-if="renameObj">
        <div class="rename-preview">
          <div class="rename-preview-thumb">
            <img v-if="isImage(renameObj)" :src="getThumbUrl(renameObj)" alt="">
          </div>
          <div class="rename-preview-info">
            <div class="rename-preview-old">{{ getFileName(renameObj) }}</div>
            <div class="rename-arrow">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="width: 14px; height: 14px;"><line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg>
              <span>{{ renameNewName }}</span>
            </div>
          </div>
        </div>
        <div class="rename-field">
          <label class="rename-label">文件名</label>
          <el-input v-model="renameNewName" placeholder="输入新文件名" />
        </div>
        <div class="rename-field">
          <label class="rename-label">标签</label>
          <el-input v-model="renameTagsText" placeholder="多个标签用逗号分隔，例如：风景, 壁纸" maxlength="512" clearable />
          <div class="rename-hint">最多 20 个标签，支持中英文逗号分隔，清空后保存即移除全部标签</div>
        </div>
      </div>
      <template #footer>
        <el-button @click="renameVisible = false">取消</el-button>
        <el-button type="primary" @click="doRename" :loading="renameLoading">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { message } from '../utils/message'
import { Loading, Link, Edit, Delete, Star, StarFilled } from '@element-plus/icons-vue'
import { apiFetch } from '../utils/api'
import ImagePreviewDialog from '../components/ImagePreviewDialog.vue'
import { formatFileSize, formatDate, getFileNameFromKey, proxyFileUrl } from '../utils/file'
import { getUser } from '../utils/auth'
import { getApiBase } from '../utils/desktop'

const apiBase = getApiBase()

const isAdmin = computed(() => (getUser()?.role || '') === 'admin')
const loading = ref(false)
const currentObjects = ref([])   // 当前页（后端已分页）
const total = ref(0)

// 存储桶
const buckets = ref([])
const bucketsLoading = ref(false)
const selectedBucket = ref('')
const allCount = ref(0)

const searchQuery = ref('')
const viewMode = ref('grid')
const sortOrder = ref('desc')     // 按创建时间排序（后端字段 created_at）
const sortOptions = [
  { label: '最新上传', value: 'desc' },
  { label: '最早上传', value: 'asc' },
]
const dateStart = ref(null)
const dateEnd = ref(null)
const datePreset = ref('')
const showDateFilter = ref(false)
const pageSize = ref(30)
const pageSizeOptions = [15, 30, 50, 100]
const currentPage = ref(1)

const previewVisible = ref(false)
const previewObj = ref(null)
const renameVisible = ref(false)
const renameObj = ref(null)
const renameNewName = ref('')
const renameTagsText = ref('')
const renameLoading = ref(false)

// 标签筛选
const tagOptions = ref([])
const selectedTag = ref('')

// 收藏夹
const favoriteIds = ref(new Set())

// 批量选择（以后端 id 为准）
const selectionMode = ref(false)
const selectedIds = ref(new Set())
const batchDeleting = ref(false)
const selectedCount = computed(() => selectedIds.value.size)

let searchTimer = null

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize.value)))
const hasPrevPage = computed(() => currentPage.value > 1)
const hasNextPage = computed(() => currentPage.value < totalPages.value)
const displayObjects = computed(() => currentObjects.value)

const visiblePages = computed(() => {
  const total = totalPages.value
  const current = currentPage.value
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1)
  if (current <= 4) return [1, 2, 3, 4, 5, '...', total]
  if (current >= total - 3) return [1, '...', total - 4, total - 3, total - 2, total - 1, total]
  return [1, '...', current - 1, current, current + 1, '...', total]
})

const sortLabel = computed(() => sortOptions.find(o => o.value === sortOrder.value)?.label || '最新上传')

watch(searchQuery, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    currentPage.value = 1
    fetchFiles()
  }, 300)
})

watch([dateStart, dateEnd], () => {
  currentPage.value = 1
  fetchFiles()
})

onMounted(() => {
  fetchBuckets()
  fetchFiles()
  fetchFavoriteIds()
  fetchTags()
})

async function fetchTags() {
  try {
    const data = await apiFetch('/api/files/tags')
    tagOptions.value = data.tags || []
  } catch {
    tagOptions.value = []
  }
}

function onTagFilterChange() {
  currentPage.value = 1
  fetchFiles()
}

function parseTags(raw) {
  return String(raw || '')
    .split(/[,，、;；]/)
    .map((s) => s.trim().replace(/^#+/, ''))
    .filter(Boolean)
}

async function fetchFavoriteIds() {
  try {
    const data = await apiFetch('/api/favorites/ids')
    favoriteIds.value = new Set((data.file_ids || []).map(String))
  } catch {
    // 收藏状态加载失败不影响图库浏览
  }
}

function isFavorite(obj) {
  return favoriteIds.value.has(String(obj.id))
}

async function toggleFavorite(obj) {
  const id = String(obj.id)
  const next = new Set(favoriteIds.value)
  try {
    if (next.has(id)) {
      await apiFetch('/api/favorites/' + obj.id, { method: 'DELETE' })
      next.delete(id)
      message.success('已取消收藏')
    } else {
      await apiFetch('/api/favorites', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ file_id: obj.id }),
      })
      next.add(id)
      message.success('已收藏到收藏夹')
    }
    favoriteIds.value = next
  } catch (e) {
    message.error('操作失败：' + (e.message || e))
  }
}

async function fetchBuckets() {
  bucketsLoading.value = true
  try {
    const data = await apiFetch('/api/files/buckets')
    buckets.value = data.buckets || []
    allCount.value = buckets.value.reduce((s, b) => s + (b.count || 0), 0)
  } catch (e) {
    // 桶列表失败不阻断主流程
    buckets.value = []
  } finally {
    bucketsLoading.value = false
  }
}

function selectBucket(bucket) {
  if (selectedBucket.value === bucket) return
  selectedBucket.value = bucket
  currentPage.value = 1
  fetchFiles()
}

// 将后端返回的元数据适配为组件内字段（Key/Size/LastModified 仅作兼容保留）
function adaptFile(f) {
  return {
    ...f,
    Key: f.object_key,
    Size: f.size,
    LastModified: f.created_at,
    DisplayName: f.original_name || f.file_name || f.object_key,
  }
}

async function fetchFiles() {
  loading.value = true
  try {
    const params = new URLSearchParams({
      page: String(currentPage.value),
      page_size: String(pageSize.value),
      sort_by: 'created_at',
      order: sortOrder.value,
    })
    if (searchQuery.value) params.set('keyword', searchQuery.value)
    if (dateStart.value) params.set('start_date', dateStart.value + 'T00:00:00')
    if (dateEnd.value) params.set('end_date', dateEnd.value + 'T23:59:59')
    if (selectedBucket.value) params.set('bucket', selectedBucket.value)
    if (selectedTag.value) params.set('tag', selectedTag.value)
    const data = await apiFetch('/api/files?' + params.toString())
    currentObjects.value = (data.items || []).map(adaptFile)
    total.value = data.total || 0
  } catch (e) {
    message.error('加载文件列表失败: ' + (e.message || e))
  } finally {
    loading.value = false
  }
}

async function refreshAll() {
  currentPage.value = 1
  await fetchBuckets()
  await fetchFiles()
}

function onPageSizeChange(size) {
  pageSize.value = size
  currentPage.value = 1
  fetchFiles()
}

function onSortCommand(cmd) {
  sortOrder.value = cmd
  currentPage.value = 1
  fetchFiles()
}

function isImage(obj) {
  const ext = (obj.ext || '').toLowerCase()
  return ['jpg', 'jpeg', 'png', 'gif', 'webp', 'svg', 'bmp'].includes(ext)
}

function getExt(obj) {
  return (obj.ext || '').toLowerCase()
}

function getFileName(obj) {
  return obj.DisplayName || getFileNameFromKey(obj.object_key || obj.Key || '')
}

function getThumbUrl(obj) {
  if (obj && obj.id) return `/v/${obj.id}/thumb`
  return obj?.url || ''
}

function getFullUrl(obj) {
  return proxyFileUrl(obj)
}

// 管理员图库：默认全部可删除（权限由后端 JWT 控制）
function canDelete() {
  return true
}

function toggleSort() {
  sortOrder.value = sortOrder.value === 'desc' ? 'asc' : 'desc'
  currentPage.value = 1
  fetchFiles()
}

function formatResolution(obj) {
  if (obj.width && obj.height) return `${obj.width} × ${obj.height}`
  return ''
}

function ownerInitial(name) {
  const s = String(name || 'SYSTEM').trim()
  return s ? s[0].toUpperCase() : 'S'
}

function relativeTime(d) {
  if (!d) return ''
  const then = new Date(d).getTime()
  const now = Date.now()
  const diff = Math.max(0, Math.floor((now - then) / 1000))
  if (diff < 60) return '刚刚'
  if (diff < 3600) return `${Math.floor(diff / 60)}分钟前`
  if (diff < 86400) return `${Math.floor(diff / 3600)}小时前`
  if (diff < 604800) return `${Math.floor(diff / 86400)}天前`
  return formatDate(d)
}

function setDatePreset(preset) {
  if (datePreset.value === preset) {
    datePreset.value = ''
    dateStart.value = null
    dateEnd.value = null
    return
  }
  datePreset.value = preset
  const now = new Date()
  const today = now.toISOString().slice(0, 10)
  if (preset === 'today') {
    dateStart.value = today
    dateEnd.value = today
  } else if (preset === 'week') {
    const weekAgo = new Date(now.getTime() - 7 * 24 * 60 * 60 * 1000).toISOString().slice(0, 10)
    dateStart.value = weekAgo
    dateEnd.value = today
  } else if (preset === 'month') {
    const monthAgo = new Date(now.getTime() - 30 * 24 * 60 * 60 * 1000).toISOString().slice(0, 10)
    dateStart.value = monthAgo
    dateEnd.value = today
  }
}

function previewObject(obj) {
  previewObj.value = obj
  previewVisible.value = true
}

async function copyUrl(obj) {
  await copyText(getFullUrl(obj))
}

async function copyShortLink(obj) {
  try {
    let url = obj.short_url
    if (!url) {
      const res = await apiFetch('/api/short-links', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ file_id: String(obj.id) }),
      })
      url = res.url
      obj.short_url = url
      obj.short_token = res.token
    }
    await copyText(url)
  } catch (e) {
    message.error(e?.message || '生成短链失败')
  }
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text)
    message.success('已复制到剪贴板')
  } catch {
    message.error('复制失败')
  }
}

function escapeHtml(text) {
  return String(text || '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
}

async function deleteObject(obj) {
  try {
    // 删除前拉取引用影响：相册引用、收藏数量与回收站保留天数
    let impact = null
    try {
      impact = await apiFetch(`/api/files/${obj.id}/impact`)
    } catch { /* 影响信息拉取失败不阻塞删除 */ }
    const lines = [`确定要将 <strong>${escapeHtml(getFileName(obj))}</strong> 移入回收站吗？`]
    if (impact?.albums?.length) {
      const names = impact.albums.slice(0, 3).map(a => escapeHtml(a.name)).join('、')
      lines.push(`该图被 ${impact.albums.length} 个相册引用：${names}${impact.albums.length > 3 ? ' 等' : ''}，恢复后引用继续有效。`)
    }
    if (impact?.favorite_count) lines.push(`有 ${impact.favorite_count} 位用户收藏了该图。`)
    lines.push(impact?.retention_days > 0 ? `图片将在回收站保留 ${impact.retention_days} 天，期间可随时恢复。` : '可在「回收站」中恢复。')
    await ElMessageBox.confirm(
      lines.join('<br>'),
      '移入回收站',
      { confirmButtonText: '移入回收站', cancelButtonText: '取消', type: 'warning', dangerouslyUseHTMLString: true }
    )
    await apiFetch('/api/files/' + obj.id, { method: 'DELETE' })
    currentObjects.value = currentObjects.value.filter(o => o.id !== obj.id)
    total.value = Math.max(0, total.value - 1)
    if (previewObj.value && previewObj.value.id === obj.id) {
      previewVisible.value = false
      previewObj.value = null
    }
    fetchBuckets()
    message.success('已移入回收站，可在回收站中恢复')
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') message.error('删除失败: ' + (e.message || e))
  }
}

// ===== 批量删除 =====
function toggleSelectionMode() {
  selectionMode.value = !selectionMode.value
  if (!selectionMode.value) clearSelection()
}

function exitSelectionMode() {
  selectionMode.value = false
  selectedIds.value = new Set()
}

function toggleSelection(obj) {
  const s = new Set(selectedIds.value)
  if (s.has(obj.id)) s.delete(obj.id)
  else s.add(obj.id)
  selectedIds.value = s
}

function isSelected(obj) {
  return selectedIds.value.has(obj.id)
}

function selectAllVisible() {
  const s = new Set(selectedIds.value)
  displayObjects.value.forEach(o => s.add(o.id))
  selectedIds.value = s
}

function clearSelection() {
  selectedIds.value = new Set()
}

function handleItemClick(obj) {
  if (selectionMode.value) {
    toggleSelection(obj)
    return
  }
  previewObject(obj)
}

async function batchDelete() {
  if (selectedIds.value.size === 0) return
  const ids = Array.from(selectedIds.value)
  try {
    await ElMessageBox.confirm(
      `确定要将选中的 <strong>${ids.length}</strong> 个文件移入回收站吗？<br>移入后不再对外访问，可在「回收站」中恢复或彻底删除。`,
      '批量移入回收站',
      { confirmButtonText: '移入回收站', cancelButtonText: '取消', type: 'warning', dangerouslyUseHTMLString: true }
    )
    batchDeleting.value = true
    const data = await apiFetch('/api/files/batch-delete', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ids }),
    })
    const deleted = data.deleted || []
    const deletedSet = new Set(deleted.map(String))
    currentObjects.value = currentObjects.value.filter(o => !deletedSet.has(String(o.id)))
    total.value = Math.max(0, total.value - deleted.length)
    if (deleted.length === 0 && ids.length > 0) {
      message.warning('没有文件被移入回收站（可能已删除或无权限）')
    } else {
      message.success(`已将 ${deleted.length} 个文件移入回收站`)
    }
    fetchBuckets()
    exitSelectionMode()
  } catch (e) {
    if (e !== 'cancel') message.error('批量删除失败: ' + (e.message || e))
  } finally {
    batchDeleting.value = false
  }
}

function renameObject(obj) {
  renameObj.value = obj
  renameNewName.value = getFileName(obj)
  renameTagsText.value = parseTags(obj.tags).join(', ')
  renameVisible.value = true
}

async function doRename() {
  if (!renameNewName.value || !renameObj.value) return
  renameLoading.value = true
  try {
    const rec = await apiFetch('/api/files/' + renameObj.value.id, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ original_name: renameNewName.value, tags: renameTagsText.value }),
    })
    const renamedId = renameObj.value.id
    const idx = currentObjects.value.findIndex(o => o.id === renamedId)
    if (idx !== -1) {
      currentObjects.value[idx].original_name = renameNewName.value
      currentObjects.value[idx].DisplayName = renameNewName.value
      if (rec && rec.tags !== undefined) currentObjects.value[idx].tags = rec.tags
    }
    // 同步更新预览弹窗中的对象
    if (previewObj.value && previewObj.value.id === renamedId) {
      previewObj.value.original_name = renameNewName.value
      previewObj.value.DisplayName = renameNewName.value
      if (rec && rec.tags !== undefined) previewObj.value.tags = rec.tags
    }
    message.success('文件信息已更新')
    renameVisible.value = false
    fetchTags()
  } catch (e) {
    message.error('保存失败: ' + (e.message || e))
  } finally {
    renameLoading.value = false
  }
}

async function goNextPage() {
  if (!hasNextPage.value) return
  currentPage.value++
  await fetchFiles()
}

async function goPrevPage() {
  if (!hasPrevPage.value) return
  currentPage.value--
  await fetchFiles()
}

async function goToPage(p) {
  if (!p || p === currentPage.value) return
  currentPage.value = p
  await fetchFiles()
}
</script>

<style scoped>
/* ===== 面板布局 ===== */
.manage-panel {
  height: 100%;
  width: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.manage-card {
  flex: 1;
  min-height: 0;
  width: 100%;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.manage-card :deep(.el-card__body) {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.manage-body {
  flex: 1;
  min-height: 0;
  display: flex;
  overflow: hidden;
}

/* ===== 左侧：存储桶侧边栏 ===== */
.bucket-sidebar {
  width: 232px;
  flex-shrink: 0;
  padding: 16px 12px;
  border-right: 1px solid var(--border-subtle);
  background: linear-gradient(180deg, var(--bg-elevated), var(--bg-card));
  overflow-y: auto;
}
.sidebar-section {
  display: flex;
  flex-direction: column;
}
.sidebar-section-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 2px 6px 12px;
}
.sidebar-section-icon {
  width: 24px;
  height: 24px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  background: linear-gradient(135deg, rgba(245, 158, 11, 0.16), rgba(245, 158, 11, 0.04));
  color: #f59e0b;
}
.sidebar-section-icon svg { width: 13px; height: 13px; }
.sidebar-section-title {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-secondary);
  letter-spacing: 0.02em;
}
.bucket-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.bucket-item {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 9px 10px;
  border-radius: 10px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--text-secondary);
  font-size: 13px;
  text-align: left;
  cursor: pointer;
  transition: all 0.16s ease;
}
.bucket-item:hover {
  background: var(--bg-hover);
  color: var(--text-primary);
}
.bucket-item.is-active {
  background: var(--accent-bg);
  border-color: var(--border-accent);
  color: var(--accent-light);
  font-weight: 600;
}
.bucket-item-icon {
  width: 16px;
  height: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  color: var(--text-tertiary);
}
.bucket-item-icon svg { width: 15px; height: 15px; }
.bucket-item.is-active .bucket-item-icon { color: var(--accent-light); }
.bucket-item-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.bucket-item-count {
  font-size: 11px;
  font-variant-numeric: tabular-nums;
  padding: 1px 7px;
  border-radius: 99px;
  background: var(--bg-hover);
  color: var(--text-tertiary);
  flex-shrink: 0;
}
.bucket-item.is-active .bucket-item-count {
  background: var(--accent);
  color: #fff;
}
.bucket-loading {
  display: flex;
  justify-content: center;
  padding: 12px 0;
  color: var(--accent);
}
.bucket-empty {
  text-align: center;
  padding: 14px 8px;
  font-size: 12px;
  color: var(--text-tertiary);
}

/* 图片管理主区域 */
.manage-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

/* ===== 工具栏 ===== */
.mgmt-toolbar {
  padding: 16px 22px 12px;
  border-bottom: 1px solid var(--border-subtle);
  flex-shrink: 0;
}

.toolbar-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.toolbar-search-wrap {
  flex: 1;
  max-width: 420px;
  min-width: 200px;
}

.toolbar-search {
  width: 100%;
}

.toolbar-search :deep(.el-input__wrapper) {
  border-radius: 10px;
  box-shadow: 0 0 0 1px var(--border-subtle) inset !important;
  background: var(--bg-input) !important;
  padding: 0 12px;
  height: 36px;
  transition: box-shadow 0.2s ease;
}

.toolbar-search :deep(.el-input__wrapper:hover) {
  box-shadow: 0 0 0 1px var(--border-default) inset !important;
}

.toolbar-search :deep(.el-input__wrapper.is-focus) {
  box-shadow: 0 0 0 1px var(--accent) inset, 0 0 0 3px var(--accent-bg) inset !important;
}

.toolbar-search :deep(.el-input__inner) {
  font-size: 13px;
  color: var(--text-primary);
}

.toolbar-search :deep(.el-input__prefix) {
  color: var(--text-tertiary);
  font-size: 15px;
  margin-right: 6px;
}

/* 工具栏分组 */
.toolbar-group {
  display: flex;
  align-items: center;
  gap: 6px;
}

.toolbar-divider {
  width: 1px;
  height: 20px;
  background: var(--border-subtle);
  flex-shrink: 0;
  margin: 0 2px;
}

/* 统一工具栏按钮 */
.tg-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 36px;
  padding: 0 13px;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  background: linear-gradient(135deg, var(--bg-elevated), var(--bg-card));
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
  white-space: nowrap;
  position: relative;
  overflow: hidden;
}
.tg-btn svg {
  width: 15px;
  height: 15px;
  flex-shrink: 0;
  transition: transform 0.2s ease;
}
.tg-arrow {
  width: 12px;
  height: 12px;
  transition: transform 0.2s ease;
}
.tg-btn:hover {
  border-color: var(--border-default);
  color: var(--text-primary);
  transform: translateY(-1px);
  box-shadow: 0 3px 10px rgba(0,0,0,0.06);
}
.tg-btn:hover svg { transform: scale(1.1); }
.tg-btn:active {
  transform: translateY(0) scale(0.97);
}
.tg-btn.is-active {
  border-color: var(--border-accent);
  background: var(--accent-bg);
  color: var(--accent-light);
  box-shadow: 0 2px 8px var(--accent-bg);
}
.tg-btn.is-batch-active {
  background: linear-gradient(135deg, #ef4444, #f87171);
  border-color: transparent;
  color: #fff;
  box-shadow: 0 3px 12px rgba(239, 68, 68, 0.35);
}
.tg-btn.is-batch-active:hover {
  box-shadow: 0 6px 18px rgba(239, 68, 68, 0.45);
  transform: translateY(-2px);
}
.tg-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--accent);
  flex-shrink: 0;
  box-shadow: 0 0 6px var(--accent);
  animation: dot-pulse 2s ease-in-out infinite;
}
@keyframes dot-pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}

/* ===== 工具栏按钮彩色图标配色 ===== */
/* 排序 - 紫色 */
.tg-sort { background: linear-gradient(135deg, rgba(14,165,233,0.08), rgba(14,165,233,0.02)); border-color: rgba(14,165,233,0.15); }
.tg-sort svg { color: #38bdf8; }
.tg-sort:hover { background: linear-gradient(135deg, rgba(14,165,233,0.15), rgba(14,165,233,0.05)); border-color: rgba(14,165,233,0.35); }
.tg-sort:hover svg { color: #0ea5e9; }
.tg-sort.is-active { background: linear-gradient(135deg, rgba(14,165,233,0.2), rgba(14,165,233,0.08)); border-color: rgba(14,165,233,0.4); }
.tg-sort.is-active svg { color: #0ea5e9; }

/* 时间 - 青色 */
.tg-calendar { background: linear-gradient(135deg, rgba(6,182,212,0.08), rgba(6,182,212,0.02)); border-color: rgba(6,182,212,0.15); }
.tg-calendar svg { color: #22d3ee; }
.tg-calendar:hover { background: linear-gradient(135deg, rgba(6,182,212,0.15), rgba(6,182,212,0.05)); border-color: rgba(6,182,212,0.35); }
.tg-calendar:hover svg { color: #06b6d4; }
.tg-calendar.is-active { background: linear-gradient(135deg, rgba(6,182,212,0.2), rgba(6,182,212,0.08)); border-color: rgba(6,182,212,0.4); }
.tg-calendar.is-active svg { color: #06b6d4; }

/* 刷新 - 绿色 */
.tg-refresh { background: linear-gradient(135deg, rgba(34,197,94,0.08), rgba(34,197,94,0.02)); border-color: rgba(34,197,94,0.15); }
.tg-refresh svg { color: #34d399; }
.tg-refresh:hover { background: linear-gradient(135deg, rgba(34,197,94,0.15), rgba(34,197,94,0.05)); border-color: rgba(34,197,94,0.35); }
.tg-refresh:hover svg { color: #10b981; }

/* 批量 - 粉色（未激活态） */
.tg-batch:not(.is-batch-active) { background: linear-gradient(135deg, rgba(236,72,153,0.08), rgba(236,72,153,0.02)); border-color: rgba(236,72,153,0.15); }
.tg-batch:not(.is-batch-active) svg { color: #f472b6; }
.tg-batch:not(.is-batch-active):hover { background: linear-gradient(135deg, rgba(236,72,153,0.15), rgba(236,72,153,0.05)); border-color: rgba(236,72,153,0.35); }
.tg-batch:not(.is-batch-active):hover svg { color: #ec4899; }
.tg-batch.is-batch-active svg { color: #fff; }

/* 刷新旋转 */
.spin-once { animation: spin-once 0.6s ease; }
@keyframes spin-once { from { transform: rotate(0); } to { transform: rotate(360deg); } }

/* 视图切换 */
.view-switch {
  display: flex;
  align-items: center;
  gap: 2px;
  padding: 3px;
  background: linear-gradient(135deg, rgba(37,99,235,0.06), var(--bg-card));
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  margin-left: auto;
  box-shadow: inset 0 1px 2px rgba(0,0,0,0.03);
}

.view-switch-btn {
  width: 30px;
  height: 30px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: 7px;
  background: transparent;
  color: var(--text-tertiary);
  cursor: pointer;
  transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
}

.view-switch-btn svg {
  width: 15px;
  height: 15px;
}

/* 网格视图图标 - 蓝 */
.view-switch-btn:not(.is-active) svg { color: #94a3b8; }
.view-switch-btn:hover:not(.is-active) { color: #60a5fa; background: var(--bg-hover); }
.view-switch-btn:hover:not(.is-active) svg { color: #3b82f6; }

.view-switch-btn.is-active {
  background: var(--grad-brand);
  color: #fff;
  box-shadow: 0 6px 14px -6px rgba(37, 99, 235, 0.6);
}

/* 筛选行 */
.toolbar-filter-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px dashed var(--border-subtle);
}

.filter-slide-enter-active, .filter-slide-leave-active {
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
  overflow: hidden;
}
.filter-slide-enter-from, .filter-slide-leave-to {
  opacity: 0;
  max-height: 0;
  margin-top: 0;
  padding-top: 0;
  border-top-color: transparent;
}
.filter-slide-enter-to, .filter-slide-leave-from {
  opacity: 1;
  max-height: 60px;
}

.date-range-group {
  display: flex;
  align-items: center;
  gap: 6px;
}

.date-range-sep {
  font-size: 13px;
  color: var(--text-tertiary);
  flex-shrink: 0;
  line-height: 1;
}

.date-picker-single {
  width: 140px !important;
}

.date-picker-single :deep(.el-input__wrapper) {
  height: 30px !important;
  padding: 0 8px !important;
  box-shadow: 0 0 0 1px var(--border-subtle) inset !important;
  background: var(--bg-input) !important;
}

.date-picker-single :deep(.el-input__wrapper:hover) {
  box-shadow: 0 0 0 1px var(--border-default) inset !important;
}

.date-picker-single :deep(.el-input__wrapper.is-focus) {
  box-shadow: 0 0 0 1px var(--accent) inset, 0 0 0 3px var(--accent-bg) inset !important;
}

.date-picker-single :deep(.el-input__inner) {
  font-size: 12px;
  color: var(--text-primary);
}

.date-picker-single :deep(.el-input__prefix) {
  font-size: 13px;
  color: var(--text-tertiary);
}

.date-picker-single :deep(.el-input__suffix) {
  font-size: 13px;
}

/* ===== 内容区域（可滚动） ===== */
.mgmt-content {
  flex: 1;
  overflow-y: auto;
  min-height: 0;
}

/* ===== 加载状态 ===== */
.mgmt-loading {
  padding: 80px 24px;
  text-align: center;
  color: var(--text-tertiary);
  font-size: 13px;
}

.loading-spinner {
  margin-bottom: 12px;
  color: var(--accent);
}

/* ===== 空状态 ===== */
.mgmt-empty {
  padding: 80px 24px;
  text-align: center;
}

.empty-icon {
  width: 56px;
  height: 56px;
  margin: 0 auto 16px;
  color: var(--text-tertiary);
  opacity: 0.4;
}

.empty-icon svg {
  width: 100%;
  height: 100%;
}

.empty-title {
  font-size: 14px;
  font-weight: 500;
  color: var(--text-secondary);
  margin-bottom: 4px;
}

.empty-sub {
  font-size: 12px;
  color: var(--text-tertiary);
}

/* ===== 网格视图 ===== */
.mgmt-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 12px;
  padding: 12px 14px 16px;
}

.mgmt-grid-item {
  background: linear-gradient(180deg, var(--bg-elevated), var(--bg-card));
  border: 1px solid var(--border-subtle);
  border-radius: 16px;
  overflow: hidden;
  cursor: pointer;
  position: relative;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.03);
  transition: all 0.28s cubic-bezier(0.4, 0, 0.2, 1);
}

.mgmt-grid-item:hover {
  border-color: var(--border-accent);
  box-shadow: 0 14px 32px -12px rgba(0, 0, 0, 0.22), 0 0 0 1px var(--border-accent);
  transform: translateY(-4px);
}

.mgmt-grid-thumb {
  width: 100%;
  aspect-ratio: 16 / 9;
  background: var(--bg-hover);
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  position: relative;
}

.mgmt-grid-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform 0.3s ease;
}

.mgmt-grid-item:hover .mgmt-grid-thumb img {
  transform: scale(1.05);
}

.mgmt-grid-thumb .ext-label {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-tertiary);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

/* 图片占位符（加载失败/非图片） */
.thumb-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  width: 100%;
  height: 100%;
  background: linear-gradient(135deg, var(--bg-hover), var(--bg-elevated));
}
.thumb-placeholder svg {
  width: 36px;
  height: 36px;
  color: var(--text-tertiary);
  opacity: 0.4;
}
.thumb-placeholder-text {
  font-size: 11px;
  color: var(--text-tertiary);
  font-weight: 500;
}
.thumb-placeholder .ext-label {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-tertiary);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  opacity: 0.5;
}
.thumb-placeholder-sm svg {
  width: 22px;
  height: 22px;
}

/* 格式标签 */
.mgmt-grid-format {
  position: absolute;
  top: 10px;
  right: 10px;
  z-index: 2;
  padding: 3px 8px;
  border-radius: var(--radius-xs);
  background: rgba(0, 0, 0, 0.45);
  backdrop-filter: blur(4px);
  color: #fff;
  font-size: 10px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.03em;
  pointer-events: none;
}

/* 网格复选框 */
.mgmt-grid-checkbox {
  position: absolute;
  top: 10px;
  left: 10px;
  width: 22px;
  height: 22px;
  border-radius: 6px;
  border: 2px solid rgba(255, 255, 255, 0.75);
  background: rgba(0, 0, 0, 0.35);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  z-index: 3;
  color: #fff;
  opacity: 0;
  transition: all 0.18s ease;
}

.mgmt-grid-item:hover .mgmt-grid-checkbox,
.mgmt-grid-checkbox.is-visible {
  opacity: 1;
}

.mgmt-grid-checkbox.is-checked {
  opacity: 1;
  background: var(--accent);
  border-color: var(--accent);
}

.mgmt-grid-checkbox svg {
  width: 14px;
  height: 14px;
}

/* 网格悬浮操作层 */
.mgmt-grid-overlay {
  position: absolute;
  inset: 0;
  background: linear-gradient(180deg, rgba(8, 12, 24, 0.08) 0%, rgba(8, 12, 24, 0.58) 100%);
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  opacity: 0;
  transition: opacity 0.22s ease;
}

.mgmt-grid-item:hover .mgmt-grid-overlay {
  opacity: 1;
}

.overlay-btn {
  width: 38px;
  height: 38px;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.15);
  background: rgba(255, 255, 255, 0.12);
  color: #fff;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
  backdrop-filter: blur(8px);
}

.overlay-btn svg {
  width: 16px;
  height: 16px;
}

.overlay-btn.is-fav { color: #f59e0b; }
.overlay-btn:hover {
  background: rgba(255, 255, 255, 0.25);
  border-color: rgba(255, 255, 255, 0.4);
  transform: scale(1.12) translateY(-2px);
  box-shadow: 0 4px 12px rgba(0,0,0,0.2);
}

.overlay-btn.danger:hover {
  background: linear-gradient(135deg, #ef4444, #f87171);
  border-color: transparent;
  box-shadow: 0 4px 14px rgba(239, 68, 68, 0.5);
}

.mgmt-grid-info {
  padding: 8px 10px 8px;
}

.mgmt-grid-name {
  font-size: 12.5px;
  font-weight: 600;
  line-height: 1.4;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  color: var(--text-primary);
}

.mgmt-grid-meta {
  font-size: 11px;
  color: var(--text-tertiary);
  margin-top: 2px;
  display: flex;
  align-items: center;
  gap: 5px;
  line-height: 1.5;
}

.mgmt-grid-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  margin-top: 5px;
  padding-top: 5px;
  border-top: 1px dashed var(--border-subtle);
}

.mgmt-grid-time {
  font-size: 10.5px;
  color: var(--text-tertiary);
  white-space: nowrap;
  flex-shrink: 0;
}

.mgmt-grid-owner {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex: 0 1 auto;
  min-width: 0;
  max-width: 62%;
  padding: 1px 7px 1px 2px;
  border-radius: 99px;
  background: var(--accent-bg);
  color: var(--accent-light);
  overflow: hidden;
}
.owner-avatar-img {
  width: 16px;
  height: 16px;
  flex-shrink: 0;
  border-radius: 50%;
  object-fit: cover;
  display: block;
  background: transparent;
}
.owner-avatar {
  width: 16px;
  height: 16px;
  flex-shrink: 0;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--grad-brand);
  color: #fff;
  font-size: 9px;
  font-weight: 700;
  font-style: normal;
  line-height: 1;
}
.owner-name {
  min-width: 0;
  flex: 1 1 auto;
  font-size: 10.5px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.mgmt-grid-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 3px;
  margin-top: 4px;
}
.mgmt-tag-chip {
  max-width: 88px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 10.5px;
  line-height: 1.6;
  padding: 0 7px;
  border-radius: 99px;
  color: var(--accent-light);
  background: var(--accent-bg);
  border: 1px solid var(--border-subtle);
}
.mgmt-tag-more { font-size: 10.5px; color: var(--text-tertiary); align-self: center; }
.mgmt-list-tags { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 5px; }
.tag-filter-select { width: 160px; }

/* ===== 列表视图 ===== */
.mgmt-list {
  padding: 0;
}

.mgmt-list-item {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 14px 24px;
  border-bottom: 1px solid var(--border-subtle);
  cursor: pointer;
  transition: background 0.15s ease;
}

.mgmt-list-item:last-child {
  border-bottom: none;
}

.mgmt-list-item:hover {
  background: var(--bg-elevated);
}

.mgmt-list-thumb {
  width: 48px;
  height: 48px;
  border-radius: var(--radius-sm);
  overflow: hidden;
  background: var(--bg-hover);
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}

.mgmt-list-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.mgmt-list-thumb .ext-label {
  font-size: 10px;
  font-weight: 700;
  color: var(--text-tertiary);
  text-transform: uppercase;
}

.mgmt-list-info {
  flex: 1;
  min-width: 0;
}

.mgmt-list-name {
  font-size: 13px;
  font-weight: 500;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  color: var(--text-primary);
}

.mgmt-list-meta {
  font-size: 11px;
  color: var(--text-tertiary);
  margin-top: 3px;
}

.mgmt-list-actions {
  display: flex;
  gap: 4px;
  flex-shrink: 0;
  opacity: 0;
  transition: opacity 0.15s ease;
}

.mgmt-list-item:hover .mgmt-list-actions {
  opacity: 1;
}

/* ===== 分页 ===== */
.mgmt-pagination {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 13px 22px;
  border-top: 1px solid var(--border-subtle);
  flex-shrink: 0;
}

.pagination-total {
  font-size: 13px;
  color: var(--text-secondary);
  font-variant-numeric: tabular-nums;
  min-width: 90px;
}

.pagination-controls {
  display: flex;
  align-items: center;
  gap: 6px;
}

.pagination-btn,
.pagination-page {
  width: 32px;
  height: 32px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-default);
  background: var(--bg-elevated);
  color: var(--text-primary);
  font-size: 14px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.18s ease;
}

.pagination-btn svg {
  width: 14px;
  height: 14px;
}

.pagination-btn:hover:not(:disabled),
.pagination-page:hover:not(:disabled):not(.is-ellipsis) {
  background: var(--bg-card);
  border-color: var(--accent);
  color: var(--accent);
}

.pagination-btn:disabled,
.pagination-page.is-ellipsis {
  opacity: 0.6;
  color: var(--text-tertiary);
  cursor: not-allowed;
}

.pagination-page.is-active {
  background: var(--grad-brand);
  border-color: transparent;
  color: #fff;
  font-weight: 600;
  box-shadow: 0 4px 12px -4px rgba(37, 99, 235, 0.55);
}

.pagination-page.is-active:hover {
  background: var(--accent);
  border-color: var(--accent);
  color: #fff;
}

.pagination-size {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 13px;
  color: var(--text-secondary);
  cursor: pointer;
  min-width: 90px;
  justify-content: flex-end;
}

.pagination-size .size-arrow {
  width: 12px;
  height: 12px;
  color: var(--text-tertiary);
}

.pagination-size .size-arrow svg {
  width: 12px;
  height: 12px;
}

/* ===== 重命名弹窗 ===== */
.rename-preview {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 14px 16px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  margin-bottom: 16px;
}

.rename-preview-thumb {
  width: 52px;
  height: 52px;
  border-radius: var(--radius-sm);
  overflow: hidden;
  background: var(--bg-hover);
  flex-shrink: 0;
}

.rename-preview-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.rename-preview-info {
  flex: 1;
  min-width: 0;
}

.rename-preview-old {
  font-size: 12px;
  color: var(--text-tertiary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  text-decoration: line-through;
}

.rename-arrow {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--accent-light);
  margin-top: 4px;
  font-weight: 500;
}
.rename-field { margin-bottom: 14px; }
.rename-field:last-child { margin-bottom: 0; }
.rename-label {
  display: block;
  font-size: 12.5px;
  font-weight: 500;
  color: var(--text-secondary);
  margin-bottom: 6px;
}
.rename-hint { font-size: 11.5px; color: var(--text-tertiary); margin-top: 5px; }

/* ===== 批量删除入口按钮 ===== */
.batch-toggle-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 14px;
  border-radius: var(--radius-sm);
  border: 1px solid rgba(239, 68, 68, 0.35);
  background: rgba(239, 68, 68, 0.06);
  color: #f87171;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
  letter-spacing: 0.02em;
}

.batch-toggle-icon {
  width: 15px;
  height: 15px;
  flex-shrink: 0;
}

.batch-toggle-btn:hover {
  border-color: rgba(239, 68, 68, 0.6);
  background: rgba(239, 68, 68, 0.12);
  color: #fca5a5;
  transform: translateY(-1px);
}

.batch-toggle-btn.is-active {
  background: linear-gradient(135deg, #ef4444, #f87171);
  border-color: transparent;
  color: #fff;
  box-shadow: 0 2px 12px rgba(239, 68, 68, 0.35);
}

.batch-toggle-btn.is-active:hover {
  box-shadow: 0 4px 18px rgba(239, 68, 68, 0.5);
  transform: translateY(-1px);
}

/* ===== 批量操作栏 ===== */
.batch-bar {
  position: relative;
  margin-top: 12px;
  border-radius: var(--radius-md);
  overflow: hidden;
  background: linear-gradient(135deg, rgba(239, 68, 68, 0.08), rgba(37, 99, 235, 0.05));
  border: 1px solid rgba(239, 68, 68, 0.18);
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.2);
}

.batch-bar-accent {
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 3px;
  background: linear-gradient(180deg, #ef4444, #f87171);
  box-shadow: 0 0 12px rgba(239, 68, 68, 0.5);
}

.batch-bar-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 16px 10px 20px;
  gap: 12px;
}

.batch-bar-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.batch-count-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-width: 30px;
  height: 26px;
  padding: 0 8px;
  border-radius: 13px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-default);
  color: var(--text-tertiary);
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
}

.batch-count-badge svg {
  width: 13px;
  height: 13px;
  opacity: 0;
  width: 0;
  transition: all 0.25s ease;
}

.batch-count-badge.has-count {
  background: linear-gradient(135deg, #ef4444, #f87171);
  border-color: transparent;
  color: #fff;
  box-shadow: 0 2px 10px rgba(239, 68, 68, 0.4);
}

.batch-count-badge.has-count svg {
  opacity: 1;
  width: 13px;
}

.batch-count-num {
  font-size: 13px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  line-height: 1;
}

.batch-count-label {
  font-size: 12px;
  color: var(--text-secondary);
  font-weight: 500;
}

.batch-bar-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}

.batch-action-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 30px;
  padding: 0 12px;
  border-radius: var(--radius-xs);
  border: 1px solid var(--border-default);
  background: var(--bg-elevated);
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.18s cubic-bezier(0.4, 0, 0.2, 1);
  white-space: nowrap;
}

.batch-action-btn svg {
  width: 14px;
  height: 14px;
  flex-shrink: 0;
}

.batch-action-btn:hover:not(:disabled) {
  color: var(--accent-light);
  border-color: var(--border-accent);
  background: var(--accent-bg);
  transform: translateY(-1px);
}

.batch-action-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.batch-action-btn.batch-action-danger {
  background: linear-gradient(135deg, #ef4444, #f87171);
  border-color: transparent;
  color: #fff;
  box-shadow: 0 2px 10px rgba(239, 68, 68, 0.3);
  font-weight: 600;
}

.batch-action-btn.batch-action-danger:hover:not(:disabled) {
  color: #fff;
  background: linear-gradient(135deg, #dc2626, #ef4444);
  border-color: transparent;
  box-shadow: 0 4px 16px rgba(239, 68, 68, 0.45);
  transform: translateY(-1px);
}

.batch-action-btn.batch-action-close {
  width: 30px;
  padding: 0;
  justify-content: center;
}

.batch-action-btn.batch-action-close:hover:not(:disabled) {
  color: #f87171;
  border-color: rgba(239, 68, 68, 0.4);
  background: rgba(239, 68, 68, 0.1);
}

.batch-spinner {
  width: 13px;
  height: 13px;
  border: 2px solid rgba(255, 255, 255, 0.35);
  border-top-color: #fff;
  border-radius: 50%;
  animation: batch-spin 0.6s linear infinite;
  flex-shrink: 0;
}

@keyframes batch-spin {
  to { transform: rotate(360deg); }
}

/* 批量操作栏进场动画 */
.batch-slide-enter-active,
.batch-slide-leave-active {
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
}

.batch-slide-enter-from,
.batch-slide-leave-to {
  opacity: 0;
  transform: translateY(-8px);
  max-height: 0;
  margin-top: 0;
}

.batch-slide-enter-to,
.batch-slide-leave-from {
  opacity: 1;
  max-height: 60px;
}

/* ===== 选择模式 ===== */
.mgmt-grid-checkbox {
  position: absolute;
  top: 8px;
  left: 8px;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  border: 2px solid rgba(255, 255, 255, 0.7);
  background: rgba(0, 0, 0, 0.4);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  z-index: 3;
  color: #fff;
  transition: all 0.15s ease;
}

.mgmt-grid-checkbox.is-checked {
  background: var(--accent);
  border-color: var(--accent);
}

.mgmt-grid-checkbox svg {
  width: 14px;
  height: 14px;
}

.mgmt-grid-checkbox:hover {
  border-color: var(--accent);
}

.mgmt-list-checkbox {
  width: 20px;
  height: 20px;
  border-radius: 4px;
  border: 2px solid var(--border-default);
  background: var(--bg-input);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
  color: #fff;
  transition: all 0.15s ease;
}

.mgmt-list-checkbox.is-checked {
  background: var(--accent);
  border-color: var(--accent);
}

.mgmt-list-checkbox svg {
  width: 13px;
  height: 13px;
}

.mgmt-list-checkbox:hover {
  border-color: var(--accent);
}

.mgmt-grid-item.is-selectable:hover {
  border-color: var(--border-accent);
}

.mgmt-grid-item.is-selected {
  border-color: var(--accent) !important;
  box-shadow: 0 0 0 1px var(--accent), var(--shadow-md);
}

.mgmt-list-item.is-selected {
  background: var(--accent-bg);
}

/* 科技蓝主题专属：网格悬浮操作按钮发光 */
::global([data-theme="dark"]) .overlay-btn {
  border-color: rgba(96,165,250,0.25);
  background: rgba(37,99,235,0.12);
  backdrop-filter: blur(6px);
}
::global([data-theme="dark"]) .overlay-btn:hover {
  background: rgba(37,99,235,0.25);
  border-color: rgba(96,165,250,0.5);
  box-shadow: 0 0 12px rgba(37,99,235,0.3);
}
::global([data-theme="dark"]) .overlay-btn.danger:hover {
  background: rgba(239,68,68,0.5);
  border-color: rgba(239,68,68,0.7);
  box-shadow: 0 0 12px rgba(239,68,68,0.3);
}
::global([data-theme="dark"]) .mgmt-grid-overlay {
  background: rgba(10,10,15,0.65);
  backdrop-filter: blur(4px);
}
::global([data-theme="dark"]) .mgmt-list-item:hover {
  background: rgba(37,99,235,0.04);
}
::global([data-theme="dark"]) .mgmt-toolbar {
  border-bottom-color: rgba(37,99,235,0.06);
}
::global([data-theme="dark"]) .mgmt-pagination {
  border-top-color: rgba(37,99,235,0.06);
}
::global([data-theme="dark"]) .pagination-page {
  text-shadow: 0 0 8px rgba(37,99,235,0.4);
}
::global([data-theme="dark"]) .rename-preview {
  background: rgba(26,26,38,0.8);
  border-color: rgba(37,99,235,0.1);
}
::global([data-theme="dark"]) .rename-arrow {
  text-shadow: 0 0 8px rgba(37,99,235,0.3);
}
@media (max-width: 900px) {
  .bucket-sidebar {
    width: 184px;
    padding: 12px 8px;
  }
  .toolbar-row {
    flex-wrap: wrap;
  }
  .toolbar-search-wrap {
    max-width: none;
    width: 100%;
    flex-basis: 100%;
  }
  .mgmt-grid {
    grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
    gap: 14px;
    padding: 16px;
  }
  .mgmt-pagination {
    flex-wrap: wrap;
    justify-content: center;
  }
}
</style>
