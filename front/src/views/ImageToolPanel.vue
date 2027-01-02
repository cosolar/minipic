<template>
  <div
    class="tool-page"
    @dragenter.prevent="onDragEnter"
    @dragover.prevent="onDragOver"
    @dragleave.prevent="onDragLeave"
    @drop.prevent="onDrop"
  >
    <input
      ref="fileInputRef"
      class="tool-file-input"
      type="file"
      multiple
      accept="image/*,.avif,.heic,.heif,.bmp,.tif,.tiff,.svg"
      @change="onFilePick"
    />

    <!-- ===== 顶部介绍 ===== -->
    <section class="tool-hero">
      <div class="hero-main">
        <div class="hero-icon">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <rect x="3" y="4" width="18" height="16" rx="3" />
            <circle cx="8.5" cy="9.5" r="1.8" />
            <path d="M21 15.5l-4.2-4.2a1.5 1.5 0 0 0-2.1 0L6 20" />
            <path d="M15.5 3v4M13.5 5h4" />
          </svg>
        </div>
        <div class="hero-text">
          <span class="hero-eyebrow">图片工坊</span>
          <h2>批量压缩、转换格式与缩放图片</h2>
          <p>添加图片后自动处理，可左右对比前后效果，满意后打包下载或一键存入图库生成外链。</p>
        </div>
      </div>
      <div class="hero-side">
        <button class="hero-add-btn" type="button" @click="openPicker">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" /></svg>
          添加图片
        </button>
        <div class="hero-formats">
          <span v-for="fmt in ['JPG', 'PNG', 'WebP', 'AVIF', 'GIF']" :key="fmt" class="hero-fmt">{{ fmt }}</span>
          <span class="hero-limit">单张最大 {{ maxFileMb }} MB</span>
        </div>
      </div>
    </section>

    <div class="tool-layout">
      <!-- ===== 左侧工作区 ===== -->
      <div class="tool-workspace">
        <!-- 空态：上传区 -->
        <div v-if="!items.length" class="dropzone" role="button" tabindex="0" @click="openPicker" @keydown.enter="openPicker">
          <span class="dropzone-orb is-a"></span>
          <span class="dropzone-orb is-b"></span>
          <div class="dropzone-art">
            <span class="art-ring"></span>
            <span class="art-ring is-outer"></span>
            <svg viewBox="0 0 64 64" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
              <rect x="9" y="13" width="46" height="38" rx="9" opacity="0.4" />
              <circle cx="22" cy="26" r="4.2" />
              <path d="M13 45l11.5-11.5a2 2 0 0 1 2.8 0L36 42l5.5-5.5a2 2 0 0 1 2.8 0L51 43" />
              <path d="M32 6v12M27 11l5-5 5 5" />
            </svg>
          </div>
          <h3>拖拽图片到这里，或点击选择文件</h3>
          <p class="dropzone-sub">支持一次添加多张，也可以直接粘贴剪贴板中的图片（Ctrl / ⌘ + V）</p>
          <button class="primary-btn" type="button" @click.stop="openPicker">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
              <polyline points="17 8 12 3 7 8" />
              <line x1="12" y1="3" x2="12" y2="15" />
            </svg>
            选择图片
          </button>
          <div class="dropzone-feats">
            <span>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="8" y="8" width="12" height="12" rx="2.5" /><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2" /></svg>
              一次最多 60 张
            </span>
            <span>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v18M7 8l5-5 5 5M7 16l5 5 5-5" /></svg>
              自动前后对比
            </span>
            <span>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 10h-1.26A8 8 0 1 0 9 20h9a5 5 0 0 0 0-10z" /><polyline points="12 12 12 18" /><polyline points="9 15 12 12 15 15" /></svg>
              可上传图库
            </span>
          </div>
          <div class="dropzone-meta">
            <span>JPG</span><span>PNG</span><span>WebP</span><span>GIF</span><span>AVIF</span><span>BMP</span><span>TIFF</span><span>SVG</span>
            <em>单张最大 {{ maxFileMb }} MB</em>
          </div>
        </div>

        <!-- 已有文件：紧凑添加条 -->
        <button v-else class="add-bar" type="button" @click="openPicker">
          <span class="add-bar-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" />
            </svg>
          </span>
          <span class="add-bar-text">继续添加图片，或把文件拖到页面任意位置</span>
          <span class="add-bar-action">选择文件</span>
        </button>

        <!-- 处理队列 -->
        <section v-if="items.length" class="queue-card">
          <header class="queue-head">
            <div class="queue-head-main">
              <div class="queue-title-row">
                <h3>处理列表</h3>
                <span class="count-pill">{{ items.length }}</span>
                <span v-if="isBusy" class="busy-line"><i class="spinner"></i>正在处理 {{ pendingCount }} 张…</span>
                <span v-else-if="stats.doneCount" class="summary-line">
                  {{ formatFileSize(stats.orig) }}
                  <svg class="mini-arrow" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><line x1="5" y1="12" x2="19" y2="12" /><polyline points="13 6 19 12 13 18" /></svg>
                  <b>{{ formatFileSize(stats.out) }}</b>
                  <span class="save-badge" :class="{ 'is-up': stats.savedPct < 0, 'is-zero': stats.savedPct === 0 }">
                    {{ stats.savedPct > 0 ? '节省 ' + Math.abs(stats.savedPct) + '%' : stats.savedPct < 0 ? '增大 ' + Math.abs(stats.savedPct) + '%' : '体积持平' }}
                  </span>
                </span>
              </div>
              <div class="queue-sub-line">
                <template v-if="!isBusy && stats.doneCount">
                  共 {{ stats.doneCount }} 张处理完成{{ stats.errorCount ? `，${stats.errorCount} 张失败` : '' }}
                </template>
                <template v-else>设置变更后会自动重新处理，无需手动刷新</template>
              </div>
            </div>
            <div class="queue-actions">
              <button class="ghost-btn" type="button" :disabled="!stats.doneCount || isBusy || zipping" @click="downloadAll">
                <svg v-if="!zipping" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" /><polyline points="7 10 12 15 17 10" /><line x1="12" y1="15" x2="12" y2="3" /></svg>
                <i v-else class="spinner"></i>
                {{ zipping ? '打包中…' : '打包下载' }}
              </button>
              <button class="ghost-btn is-primary" type="button" :disabled="!stats.doneCount || isBusy || uploadingAll" @click="openUploadDialog">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 10h-1.26A8 8 0 1 0 9 20h9a5 5 0 0 0 0-10z" /><polyline points="12 12 12 18" /><polyline points="9 15 12 12 15 15" /></svg>
                上传到图库
              </button>
              <button class="text-btn danger" type="button" :disabled="uploadingAll" @click="clearAll">清空</button>
            </div>
          </header>

          <div class="queue-list">
            <article v-for="item in items" :key="item.id" class="queue-item" :class="'is-' + item.status">
              <!-- 缩略图 -->
              <div
                class="item-thumb"
                :class="{ 'is-clickable': item.status === 'done' }"
                :title="item.status === 'done' ? '点击对比预览' : item.name"
                @click="item.status === 'done' && openCompare(item)"
              >
                <img :src="item.outputUrl || item.originalUrl" :alt="item.name" draggable="false" />
                <span v-if="item.status === 'queued' || item.status === 'processing'" class="thumb-mask">
                  <i class="spinner"></i>
                </span>
                <span v-if="item.status === 'done'" class="thumb-hover">对比预览</span>
                <span v-if="item.status === 'done' && item.passthrough" class="thumb-flag">原样保留</span>
              </div>

              <!-- 信息 -->
              <div class="item-info">
                <div class="item-top">
                  <span class="item-name" :title="item.name">{{ item.name }}</span>
                  <span v-if="item.status === 'done'" class="fmt-flow">
                    <span class="fmt-badge">{{ fmtText(item.origFormat || item.ext) }}</span>
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="5" y1="12" x2="19" y2="12" /><polyline points="13 6 19 12 13 18" /></svg>
                    <span class="fmt-badge is-target">{{ fmtText(item.outFormat) }}</span>
                  </span>
                </div>

                <div v-if="item.status === 'done'" class="item-metrics">
                  <span class="metric-size">
                    {{ formatFileSize(item.originalSize) }}
                    <svg class="mini-arrow" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><line x1="5" y1="12" x2="19" y2="12" /><polyline points="13 6 19 12 13 18" /></svg>
                    <b>{{ formatFileSize(item.outSize) }}</b>
                  </span>

                  <template v-if="item.reason === 'ok' || item.reason === 'target_missed'">
                    <span class="save-badge" :class="{ 'is-up': item.savedPct < 0, 'is-zero': item.savedPct === 0 }">{{ pctLabel(item.savedPct) }}</span>
                  </template>
                  <span v-else class="note-tag">{{ itemReasonText(item) }}</span>

                  <span v-if="item.outWidth" class="metric-dim">
                    {{ item.origWidth }}×{{ item.origHeight }}
                    <template v-if="item.outWidth !== item.origWidth || item.outHeight !== item.origHeight">
                      → {{ item.outWidth }}×{{ item.outHeight }}
                    </template>
                  </span>

                  <span v-if="item.reason === 'target_missed'" class="metric-warn">未达到目标体积，已使用最低质量</span>
                </div>

                <div v-else-if="item.status === 'error'" class="item-metrics">
                  <span class="item-error">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10" /><line x1="12" y1="8" x2="12" y2="12" /><line x1="12" y1="16" x2="12.01" y2="16" /></svg>
                    {{ item.error || '处理失败' }}
                  </span>
                </div>

                <div v-else class="item-metrics">
                  <span class="metric-muted">{{ formatFileSize(item.originalSize) }} · {{ item.status === 'queued' ? '排队中…' : '正在处理…' }}</span>
                </div>
              </div>

              <!-- 操作 -->
              <div class="item-actions">
                <template v-if="item.status === 'done'">
                  <button class="item-btn" type="button" title="对比预览" @click="openCompare(item)">对比</button>
                  <button class="item-btn" type="button" title="下载处理后的图片" @click="downloadOne(item)">下载</button>
                  <button
                    class="item-btn"
                    :class="{ 'is-linked': !!item.uploadedUrl }"
                    type="button"
                    :disabled="item.uploading"
                    :title="item.uploadedUrl ? '复制图床外链' : '上传到图库'"
                    @click="item.uploadedUrl ? copyText(item.uploadedUrl, '外链已复制') : uploadSingle(item)"
                  >
                    {{ item.uploading ? '上传中' : item.uploadedUrl ? '复制外链' : '上传图库' }}
                  </button>
                </template>
                <button class="item-btn is-remove" type="button" title="移除" @click="removeItem(item)">移除</button>
              </div>
            </article>
          </div>
        </section>

        <p class="tool-footnote">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10" /><line x1="12" y1="16" x2="12" y2="12" /><line x1="12" y1="8" x2="12.01" y2="8" /></svg>
          <span>PNG 输出会自动压缩颜色并保留透明；动图（GIF / 动态 WebP / 动态 AVIF）与 SVG 会保持原样；同格式重新压缩后体积没有变小时，会自动保留原图。所有处理都会移除 EXIF 等元数据以减小体积。</span>
        </p>
      </div>

      <!-- ===== 右侧设置面板 ===== -->
      <aside class="tool-settings">
        <div class="settings-card">
          <div class="settings-head">
            <div class="settings-title">
              <span class="settings-title-icon">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0" /><circle cx="16" cy="6" r="2" /><circle cx="10" cy="12" r="2" /><circle cx="18" cy="18" r="2" /></svg>
              </span>
              <div>
                <h3>输出设置</h3>
                <p>修改后自动重新处理</p>
              </div>
            </div>
            <button v-if="isDirty" class="link-btn" type="button" @click="resetSettings">恢复默认</button>
          </div>

          <!-- 输出格式 -->
          <div class="field">
            <label class="field-label">输出格式</label>
            <div class="format-grid">
              <button
                v-for="f in formatOptions"
                :key="f.key"
                class="format-btn"
                :class="{ 'is-active': settings.format === f.key, 'is-wide': f.key === 'auto' }"
                type="button"
                @click="settings.format = f.key"
              >
                <span class="format-glyph" :class="'fg-' + f.key">{{ FORMAT_GLYPH[f.key] || f.key.slice(0, 1).toUpperCase() }}</span>
                <span class="format-copy">
                  <span class="format-name">{{ f.label }}</span>
                  <span class="format-sub">{{ f.sub }}</span>
                </span>
                <span v-if="settings.format === f.key" class="format-check">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12" /></svg>
                </span>
              </button>
            </div>
          </div>

          <!-- 压缩质量 -->
          <div class="field">
            <div class="field-head">
              <label class="field-label">压缩质量</label>
              <span class="field-value" :class="{ 'is-off': !qualityEnabled }">{{ settings.targetEnabled && targetSupported ? '自动' : settings.quality }}</span>
            </div>
            <div class="quality-row" :class="{ 'is-disabled': !qualityEnabled }">
              <el-slider
                v-model="settings.quality"
                :min="1"
                :max="100"
                :disabled="!qualityEnabled"
                :show-tooltip="false"
                class="quality-slider"
              />
            </div>
            <div class="quality-scale" :class="{ 'is-disabled': !qualityEnabled }">
              <span>更小体积</span><span>更好画质</span>
            </div>
            <p class="field-hint">{{ qualityHint }}</p>
          </div>

          <!-- 尺寸调整 -->
          <div class="field">
            <label class="field-label">尺寸调整</label>
            <div class="segmented">
              <button type="button" :class="{ 'is-active': settings.resizeMode === 'none' }" @click="settings.resizeMode = 'none'">不缩放</button>
              <button type="button" :class="{ 'is-active': settings.resizeMode === 'edge' }" @click="settings.resizeMode = 'edge'">限制最长边</button>
              <button type="button" :class="{ 'is-active': settings.resizeMode === 'box' }" @click="settings.resizeMode = 'box'">指定尺寸</button>
            </div>

            <div v-if="settings.resizeMode === 'edge'" class="resize-panel">
              <div class="num-row">
                <el-input-number v-model="settings.maxEdge" :min="16" :max="maxDimension" :step="100" controls-position="right" />
                <span class="unit">px</span>
              </div>
              <div class="quick-chips">
                <button v-for="n in EDGE_PRESETS" :key="n" type="button" :class="{ 'is-active': settings.maxEdge === n }" @click="settings.maxEdge = n">{{ n }}</button>
              </div>
              <p class="field-hint">保持原始比例，宽高都不会超过该值；小于该值的图片不会被放大。</p>
            </div>

            <div v-else-if="settings.resizeMode === 'box'" class="resize-panel">
              <div class="num-row">
                <el-input-number v-model="settings.width" :min="16" :max="maxDimension" :step="100" controls-position="right" />
                <span class="x-mark">×</span>
                <el-input-number v-model="settings.height" :min="16" :max="maxDimension" :step="100" controls-position="right" />
                <span class="unit">px</span>
              </div>
              <div class="segmented is-small">
                <button type="button" :class="{ 'is-active': settings.resize === 'fit' }" @click="settings.resize = 'fit'">保持比例</button>
                <button type="button" :class="{ 'is-active': settings.resize === 'fill' }" @click="settings.resize = 'fill'">裁剪填充</button>
                <button type="button" :class="{ 'is-active': settings.resize === 'force' }" @click="settings.resize = 'force'">拉伸铺满</button>
              </div>
              <div v-if="settings.resize === 'fill'" class="gravity-row">
                <span class="gravity-label">裁剪位置</span>
                <div class="gravity-chips">
                  <button v-for="g in GRAVITY_OPTIONS" :key="g.value" type="button" :class="{ 'is-active': settings.gravity === g.value }" @click="settings.gravity = g.value">{{ g.label }}</button>
                </div>
              </div>
              <label class="switch-line">
                <el-switch v-model="settings.allowUpscale" size="small" />
                <span>允许放大小图</span>
              </label>
              <p class="field-hint">保持比例时图片完整缩放到框内；裁剪填充会铺满并裁掉多余部分；拉伸会改变宽高比。</p>
            </div>
          </div>

          <!-- 目标大小 -->
          <div class="field field-target">
            <div class="field-head">
              <label class="field-label">限制目标大小</label>
              <el-switch v-model="settings.targetEnabled" size="small" :disabled="!targetSupported" />
            </div>
            <div v-if="settings.targetEnabled && targetSupported" class="num-row target-row">
              <el-input-number v-model="settings.targetKb" :min="1" :max="10240" :step="50" controls-position="right" />
              <span class="unit">KB 以内</span>
            </div>
            <p class="field-hint">{{ targetHint }}</p>
          </div>

          <div class="summary-box">
            <div class="summary-label">处理规则</div>
            <div class="summary-text">{{ settingsSummary }}</div>
          </div>
        </div>
      </aside>
    </div>

    <!-- ===== 拖拽遮罩 ===== -->
    <transition name="drop-fade">
      <div v-if="dragActive" class="drop-overlay">
        <div class="drop-overlay-inner">
          <svg viewBox="0 0 64 64" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <rect x="9" y="13" width="46" height="38" rx="9" opacity="0.4" />
            <circle cx="22" cy="26" r="4.2" />
            <path d="M13 45l11.5-11.5a2 2 0 0 1 2.8 0L36 42l5.5-5.5a2 2 0 0 1 2.8 0L51 43" />
            <path d="M32 6v12M27 11l5-5 5 5" />
          </svg>
          <p>释放鼠标，把图片加入处理列表</p>
        </div>
      </div>
    </transition>

    <!-- ===== 对比预览弹窗 ===== -->
    <el-dialog
      v-model="compareVisible"
      class="it-compare-dialog"
      width="min(1060px, 94vw)"
      top="5vh"
      :show-close="false"
      destroy-on-close
    >
      <template #header>
        <div v-if="compareItem" class="it-cmp-head">
          <div class="it-cmp-title-wrap">
            <span class="it-cmp-name" :title="compareItem.name">{{ compareItem.name }}</span>
            <span class="fmt-flow">
              <span class="fmt-badge">{{ fmtText(compareItem.origFormat || compareItem.ext) }}</span>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="5" y1="12" x2="19" y2="12" /><polyline points="13 6 19 12 13 18" /></svg>
              <span class="fmt-badge is-target">{{ fmtText(compareItem.outFormat) }}</span>
            </span>
          </div>
          <button class="it-cmp-close" type="button" title="关闭" @click="compareVisible = false">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" /></svg>
          </button>
        </div>
      </template>

      <template v-if="compareItem">
        <div
          ref="compareStageRef"
          class="it-cmp-stage"
          :class="{ 'is-kept': compareKeptOriginal, 'is-zoomed': compareZoom > 1 }"
          @pointerdown="onCompareDown"
          @pointermove="onCompareMove"
          @pointerup="onCompareUp"
          @pointercancel="onCompareUp"
          @wheel="onCompareWheel"
        >
          <div ref="compareCanvasRef" class="it-cmp-canvas" :style="compareCanvasStyle">
            <img class="it-cmp-img" :src="compareItem.originalUrl" alt="原图" draggable="false" />
            <div v-if="!compareKeptOriginal" class="it-cmp-after" :style="{ clipPath: `inset(0 0 0 ${comparePos}%)` }">
              <img class="it-cmp-img" :src="compareItem.outputUrl" alt="压缩后" draggable="false" />
            </div>
          </div>
          <template v-if="!compareKeptOriginal">
            <div class="it-cmp-divider" :style="compareDividerStyle">
              <span class="it-cmp-handle">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 18 9 12 15 6" /></svg>
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6" /></svg>
              </span>
            </div>
            <span class="it-cmp-tag is-right">处理后</span>
            <div class="it-cmp-zoom" @pointerdown.stop @wheel.stop>
              <button type="button" class="it-cmp-zoom-btn" title="缩小" :disabled="compareZoom <= 1" @click="zoomCompareBy(1 / 1.4)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><line x1="5" y1="12" x2="19" y2="12" /></svg>
              </button>
              <span class="it-cmp-zoom-val">{{ compareZoomPercent }}%</span>
              <button type="button" class="it-cmp-zoom-btn" title="放大" :disabled="compareZoom >= 8" @click="zoomCompareBy(1.4)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" /></svg>
              </button>
              <span class="it-cmp-zoom-sep"></span>
              <button type="button" class="it-cmp-zoom-btn is-text" title="适应窗口" :disabled="compareZoom <= 1" @click="resetCompareZoom">适应</button>
            </div>
          </template>
          <span class="it-cmp-tag is-left">{{ compareKeptOriginal ? '原图 · 未改动' : '原图' }}</span>
        </div>

        <div v-if="compareKeptOriginal" class="it-cmp-notice">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10" /><line x1="12" y1="16" x2="12" y2="12" /><line x1="12" y1="8" x2="12.01" y2="8" /></svg>
          <span>{{ compareKeepText }}</span>
        </div>

        <div class="it-cmp-meta">
          <div class="it-cmp-card">
            <div class="it-cmp-card-title">原图</div>
            <div class="it-cmp-rows">
              <div><span>格式</span><b>{{ fmtText(compareItem.origFormat || compareItem.ext) }}</b></div>
              <div><span>尺寸</span><b>{{ compareItem.origWidth || '-' }} × {{ compareItem.origHeight || '-' }} px</b></div>
              <div><span>体积</span><b>{{ formatFileSize(compareItem.originalSize) }}</b></div>
            </div>
          </div>
          <div class="it-cmp-meta-arrow">
            <span class="save-badge" :class="{ 'is-up': compareItem.savedPct < 0, 'is-zero': compareItem.savedPct === 0 }">
              {{ compareItem.reason === 'ok' || compareItem.reason === 'target_missed' ? pctLabel(compareItem.savedPct) : itemReasonText(compareItem) }}
            </span>
          </div>
          <div class="it-cmp-card is-result">
            <div class="it-cmp-card-title">{{ compareKeptOriginal ? '保留原图' : '处理后' }}</div>
            <div class="it-cmp-rows">
              <div><span>格式</span><b>{{ fmtText(compareItem.outFormat) }}<template v-if="compareItem.outQuality"> · 质量 {{ compareItem.outQuality }}</template></b></div>
              <div><span>尺寸</span><b>{{ compareItem.outWidth || '-' }} × {{ compareItem.outHeight || '-' }} px</b></div>
              <div><span>体积</span><b>{{ formatFileSize(compareItem.outSize) }}</b></div>
            </div>
          </div>
        </div>
      </template>

      <template #footer>
        <div v-if="compareItem" class="it-cmp-foot">
          <span class="it-cmp-tip">{{ compareKeptOriginal ? '本次处理未改动图片，下载/上传得到的仍是原图' : compareZoom > 1 ? '拖动平移画面，轻点画面定位分割线，滚轮继续缩放' : '滚轮可放大查看细节，拖动滑块左右对比' }}</span>
          <div class="it-cmp-foot-actions">
            <el-button @click="compareVisible = false">关闭</el-button>
            <el-button v-if="!compareItem.uploadedUrl" :loading="compareItem.uploading" @click="uploadFromCompare">上传到图库</el-button>
            <el-button v-else @click="copyText(compareItem.uploadedUrl, '外链已复制')">复制外链</el-button>
            <el-button type="primary" @click="downloadOne(compareItem)">下载处理结果</el-button>
          </div>
        </div>
      </template>
    </el-dialog>

    <!-- ===== 上传到图库弹窗 ===== -->
    <el-dialog v-model="uploadDialogVisible" class="it-upload-dialog" title="上传到图库" width="440px" :close-on-click-modal="false" :show-close="!uploadingAll" :close-on-press-escape="!uploadingAll">
      <div class="it-upload-body">
        <p class="it-upload-desc">
          将本次处理完成的 <b>{{ stats.doneCount }}</b> 张图片上传到图床，自动去重、生成缩略图并返回外链。
        </p>
        <div class="it-upload-field">
          <label>目标存储桶</label>
          <el-select v-model="uploadBucket" :loading="bucketLoading" placeholder="选择存储桶" style="width: 100%">
            <el-option v-for="b in buckets" :key="b.name" :label="b.name" :value="b.name">
              <div class="it-bucket-option">
                <span>{{ b.name }}</span>
                <span v-if="b.is_default" class="it-bucket-flag">默认</span>
              </div>
            </el-option>
          </el-select>
          <p v-if="!bucketLoading && !buckets.length" class="it-upload-empty">暂未读取到可用存储桶，请先在「存储配置」中添加。</p>
        </div>
        <div v-if="uploadingAll" class="it-upload-progress">
          <div class="it-upload-progress-text">正在上传 {{ uploadDone }} / {{ uploadTotal }}…</div>
          <div class="it-upload-progress-bar"><span :style="{ width: uploadTotal ? (uploadDone / uploadTotal) * 100 + '%' : '0%' }"></span></div>
        </div>
      </div>
      <template #footer>
        <el-button :disabled="uploadingAll" @click="uploadDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="uploadingAll" :disabled="!uploadBucket || !stats.doneCount" @click="uploadAll">
          开始上传（{{ stats.doneCount }} 张）
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { apiFetch, apiFetchBlob } from '../utils/api'
import { message } from '../utils/message'
import { copyText } from '../utils/clipboard'
import { formatFileSize, proxyFileUrl } from '../utils/file'
import { createZipBlob } from '../utils/zip'

const CONCURRENCY = 2
const MAX_ITEMS = 60
const MAX_DIMENSION_FALLBACK = 12000
const MAX_TARGET_KB = 10240

const EDGE_PRESETS = [3840, 1920, 1280, 800]
const GRAVITY_OPTIONS = [
  { value: 'ce', label: '居中' },
  { value: 'no', label: '顶部' },
  { value: 'so', label: '底部' },
  { value: 'we', label: '左侧' },
  { value: 'ea', label: '右侧' },
]
const FALLBACK_FORMATS = ['auto', 'webp', 'jpeg', 'avif', 'png']
const FORMAT_TEXT = {
  auto: { label: '保持原格式', sub: '不改变图片格式' },
  webp: { label: 'WebP', sub: '推荐 · 体积更小' },
  jpeg: { label: 'JPEG', sub: '兼容性最好' },
  avif: { label: 'AVIF', sub: '压缩率最高' },
  png: { label: 'PNG', sub: '无损 · 支持透明' },
}
const FORMAT_GLYPH = { auto: '原', webp: 'W', jpeg: 'J', avif: 'A', png: 'P' }
const DEFAULT_SETTINGS = {
  format: 'auto',
  quality: 82,
  resizeMode: 'none',
  maxEdge: 1920,
  width: 1280,
  height: 1280,
  resize: 'fit',
  allowUpscale: false,
  gravity: 'ce',
  targetEnabled: false,
  targetKb: 200,
}
const IMAGE_EXT_RE = /\.(jpe?g|png|webp|gif|bmp|tiff?|svg|avif|heic|heif)$/i

const fileInputRef = ref(null)
const compareStageRef = ref(null)
const compareCanvasRef = ref(null)
const info = ref(null)
const items = ref([])
const settings = reactive({ ...DEFAULT_SETTINGS })
const dragActive = ref(false)
const zipping = ref(false)

// 对比预览
const compareVisible = ref(false)
const compareItem = ref(null)
const comparePos = ref(50)
const compareZoom = ref(1)
const compareOffsetX = ref(0)
const compareOffsetY = ref(0)
const compareStageSize = reactive({ w: 0, h: 0 })
const COMPARE_ZOOM_MIN = 1
const COMPARE_ZOOM_MAX = 8
const COMPARE_ZOOM_STEP = 1.4
let compareDragMode = null // 'divider' | 'pan'
let comparePan = null
let compareObserver = null

// 服务端原样返回（无收益 / 动图 / 矢量 / 无法处理）时，输出就是原图字节，
// 对比弹窗改为单图展示并说明原因，避免左右两张看起来一样让人误以为没处理
const compareKeptOriginal = computed(() => {
  const it = compareItem.value
  if (!it) return false
  return !!it.passthrough || ['no_gain', 'animated', 'vector', 'unsupported'].includes(it.reason)
})
const compareKeepText = computed(() => {
  const it = compareItem.value
  if (!it) return ''
  switch (it.reason) {
    case 'no_gain':
      return '同格式重新编码后体积没有比原图更小，服务端已直接保留原图字节，未做任何改动，因此这里只展示原图。'
    case 'animated':
      return '动图需要保留原始帧与动画，服务端已原样返回，未重新编码。'
    case 'vector':
      return 'SVG 是矢量图，不参与像素压缩，服务端已原样返回。'
    case 'unsupported':
      return '当前引擎无法处理这张图片，服务端已原样返回。'
    default:
      return '本次未对图片做改动，保留原图。'
  }
})

// 对比区缩放：画布尺寸 = 图片按舞台等比适配后的实际尺寸，缩放/平移只作用于这个画布，
// 分割线放在舞台坐标系里，线宽和手柄保持固定屏幕大小，两张图始终以同一倍率同步放大
const compareFit = computed(() => {
  const sw = compareStageSize.w
  const sh = compareStageSize.h
  const it = compareItem.value
  if (!sw || !sh || !it) return { w: sw, h: sh }
  const ow = it.origWidth || it.outWidth || 0
  const oh = it.origHeight || it.outHeight || 0
  if (!ow || !oh) return { w: sw, h: sh }
  const k = Math.min(sw / ow, sh / oh)
  return { w: ow * k, h: oh * k }
})
const compareZoomPercent = computed(() => Math.round(compareZoom.value * 100))
const compareCanvasStyle = computed(() => ({
  width: `${compareFit.value.w}px`,
  height: `${compareFit.value.h}px`,
  transform: `translate(-50%, -50%) translate(${compareOffsetX.value}px, ${compareOffsetY.value}px) scale(${compareZoom.value})`,
}))
const compareImageBox = computed(() => {
  const sw = compareStageSize.w
  const sh = compareStageSize.h
  const fit = compareFit.value
  const z = compareZoom.value
  const w = fit.w * z
  const h = fit.h * z
  return {
    left: sw / 2 + compareOffsetX.value - w / 2,
    top: sh / 2 + compareOffsetY.value - h / 2,
    width: w,
    height: h,
  }
})
const compareDividerStyle = computed(() => {
  const box = compareImageBox.value
  return {
    left: `${box.left + (comparePos.value / 100) * box.width}px`,
    top: `${box.top}px`,
    height: `${box.height}px`,
  }
})

// 上传图库
const buckets = ref([])
const bucketLoading = ref(false)
const uploadDialogVisible = ref(false)
const uploadBucket = ref(localStorage.getItem('minipic_bucket') || '')
const uploadingAll = ref(false)
const uploadDone = ref(0)
const uploadTotal = ref(0)

// 队列调度
let seq = 0
let activeJobs = 0
let dragDepth = 0
let settingsTimer = null

const maxFileMb = computed(() => info.value?.max_file_mb || 50)
const maxFileBytes = computed(() => maxFileMb.value * 1024 * 1024)
const maxDimension = computed(() => info.value?.max_dimension || MAX_DIMENSION_FALLBACK)

const formatOptions = computed(() => {
  const keys = info.value?.formats?.length ? info.value.formats.map((f) => f.key) : FALLBACK_FORMATS
  return keys.map((key) => ({
    key,
    label: FORMAT_TEXT[key]?.label || key,
    sub: FORMAT_TEXT[key]?.sub || '',
  }))
})

// 所有输出格式都支持质量与目标大小：PNG 通过调色板量化控制体积
const targetSupported = computed(() => true)
const qualityEnabled = computed(() => !(settings.targetEnabled && targetSupported.value))
const isDirty = computed(() => Object.keys(DEFAULT_SETTINGS).some((k) => settings[k] !== DEFAULT_SETTINGS[k]))

const qualityHint = computed(() => {
  if (settings.targetEnabled && targetSupported.value) return '已启用目标大小，将自动匹配能满足体积的最高质量。'
  if (settings.format === 'png') return '质量越高颜色越丰富，越低体积越小，透明背景会保留。'
  if (settings.format === 'auto') return '质量作用于 JPEG / WebP / AVIF 输出；PNG 图片会自动压缩颜色并保留透明。'
  if (settings.quality >= 90) return '高画质，适合存档、打印等对细节要求高的场景。'
  if (settings.quality >= 70) return '推荐区间：画质与体积比较均衡，适合大多数网页与分享场景。'
  return '低质量，适合缩略图、聊天表情等对体积敏感的临时用途。'
})

const targetHint = computed(() => {
  if (!settings.targetEnabled) {
    return settings.format === 'auto'
      ? '可选：自动压到指定体积内；对 JPEG / WebP / AVIF / PNG 均生效。'
      : '可选：自动调整质量，使单张图片不超过指定体积。'
  }
  return '从高质量起自动搜索满足体积上限的最高质量；若最低质量仍超出会在结果中标注。'
})

const settingsSummary = computed(() => {
  const parts = []
  const fmt = formatOptions.value.find((f) => f.key === settings.format)
  parts.push(`输出 ${fmt?.label || settings.format}`)
  if (settings.targetEnabled && targetSupported.value) {
    parts.push(`目标 ≤ ${clampNum(settings.targetKb, 1, MAX_TARGET_KB)} KB（自动匹配质量）`)
  } else if (settings.format === 'png') {
    parts.push(`质量 ${settings.quality}`)
  } else {
    parts.push(`质量 ${settings.quality}`)
  }
  if (settings.resizeMode === 'edge') {
    parts.push(`最长边 ≤ ${clampNum(settings.maxEdge, 16, maxDimension.value)} px`)
  } else if (settings.resizeMode === 'box') {
    const modeText = { fit: '保持比例', fill: '裁剪填充', force: '拉伸铺满' }[settings.resize] || '保持比例'
    parts.push(`${clampNum(settings.width, 16, maxDimension.value)}×${clampNum(settings.height, 16, maxDimension.value)} px · ${modeText}`)
  } else {
    parts.push('保持原始尺寸')
  }
  return parts.join(' · ')
})

const isBusy = computed(() => items.value.some((i) => i.status === 'queued' || i.status === 'processing'))
const pendingCount = computed(() => items.value.filter((i) => i.status === 'queued' || i.status === 'processing').length)
const doneItems = computed(() => items.value.filter((i) => i.status === 'done'))

const stats = computed(() => {
  const done = doneItems.value
  const orig = done.reduce((sum, i) => sum + i.originalSize, 0)
  const out = done.reduce((sum, i) => sum + i.outSize, 0)
  const savedPct = orig > 0 ? Math.round((1 - out / orig) * 1000) / 10 : 0
  return {
    doneCount: done.length,
    errorCount: items.value.filter((i) => i.status === 'error').length,
    orig,
    out,
    savedPct,
  }
})

watch(
  settings,
  () => {
    if (!items.value.length || uploadingAll.value) return
    clearTimeout(settingsTimer)
    settingsTimer = setTimeout(() => reprocessAll(), 320)
  },
  { deep: true }
)

// ===== 工具函数 =====
function clampNum(value, min, max) {
  const n = Number(value)
  if (!Number.isFinite(n)) return min
  return Math.min(Math.max(Math.round(n), min), max)
}
function revokeUrl(url) {
  if (url) {
    try {
      URL.revokeObjectURL(url)
    } catch {
      /* ignore */
    }
  }
}
function stripExt(name) {
  const idx = name.lastIndexOf('.')
  return idx > 0 ? name.slice(0, idx) : name
}
function getExt(name) {
  const idx = name.lastIndexOf('.')
  return idx > 0 ? name.slice(idx + 1).toLowerCase() : ''
}
function fmtText(fmt) {
  if (!fmt) return '—'
  const lower = String(fmt).toLowerCase()
  if (lower === 'jpeg' || lower === 'jpg') return 'JPG'
  return lower.toUpperCase()
}
function pctLabel(pct) {
  if (!pct) return '0%'
  return (pct > 0 ? '-' : '+') + Math.abs(pct) + '%'
}
function itemReasonText(item) {
  switch (item.reason) {
    case 'animated':
      return '动图保持原样'
    case 'vector':
      return 'SVG 保持原样'
    case 'no_gain':
      return '原图已最优'
    case 'unsupported':
      return '无法处理，保留原图'
    case 'target_missed':
      return '未达目标体积'
    default:
      return ''
  }
}
function dateStamp() {
  const d = new Date()
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}_${p(d.getHours())}${p(d.getMinutes())}`
}
function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 4000)
}
function isImageFile(file) {
  return (file.type && file.type.startsWith('image/')) || IMAGE_EXT_RE.test(file.name || '')
}
function uniqueEntryNames(entries) {
  const used = new Set()
  const result = []
  for (const entry of entries) {
    let name = entry.name
    if (used.has(name)) {
      const dot = name.lastIndexOf('.')
      const base = dot > 0 ? name.slice(0, dot) : name
      const ext = dot > 0 ? name.slice(dot) : ''
      let n = 1
      do {
        n++
        name = `${base} (${n})${ext}`
      } while (used.has(name))
    }
    used.add(name)
    result.push({ ...entry, name })
  }
  return result
}

// ===== 文件添加 =====
function openPicker() {
  fileInputRef.value?.click()
}
function onFilePick(e) {
  const files = Array.from(e.target.files || [])
  e.target.value = ''
  addFiles(files)
}

function addFiles(fileList, source = 'pick') {
  const files = Array.from(fileList || [])
  if (!files.length) return

  const room = MAX_ITEMS - items.value.length
  if (room <= 0) {
    message.warning(`一次最多处理 ${MAX_ITEMS} 张图片，请先清空列表或移除部分图片`)
    return
  }

  const accepted = []
  let rejected = 0
  let oversize = 0
  let duplicated = 0

  for (const file of files) {
    if (!isImageFile(file) || file.size === 0) {
      rejected++
      continue
    }
    if (file.size > maxFileBytes.value) {
      oversize++
      continue
    }
    const dup = items.value.some(
      (i) => i.file.name === file.name && i.file.size === file.size && i.file.lastModified === file.lastModified
    )
    if (dup) {
      duplicated++
      continue
    }
    if (accepted.length >= room) break
    accepted.push(file)
  }

  if (accepted.length) {
    const created = accepted.map((file) => createItem(file))
    items.value.push(...created)
    pump()
  }

  if (oversize) message.warning(`${oversize} 张图片超过单张 ${maxFileMb.value} MB 上限，已跳过`)
  if (rejected) message.warning(`${rejected} 个文件不是受支持的图片，已跳过`)
  if (duplicated) message.info(`${duplicated} 张图片已在列表中，已自动去重`)
  if (accepted.length && files.length > accepted.length + rejected + oversize + duplicated) {
    message.warning(`列表最多 ${MAX_ITEMS} 张，超出部分未添加`)
  }
  if (source === 'paste' && accepted.length) message.success(`已从剪贴板添加 ${accepted.length} 张图片`)
}

function createItem(file) {
  return {
    id: ++seq,
    file,
    name: file.name,
    baseName: stripExt(file.name),
    ext: getExt(file.name),
    originalUrl: URL.createObjectURL(file),
    originalSize: file.size,
    status: 'queued',
    token: 0,
    // 处理结果
    resultBlob: null,
    outputUrl: '',
    outName: '',
    outSize: 0,
    outWidth: 0,
    outHeight: 0,
    outFormat: '',
    outExt: '',
    outQuality: 0,
    origWidth: 0,
    origHeight: 0,
    origFormat: '',
    savedPct: 0,
    passthrough: false,
    reason: '',
    engine: '',
    error: '',
    // 上传状态
    uploading: false,
    uploadedUrl: '',
  }
}

// ===== 处理队列 =====
function targetBox() {
  if (settings.resizeMode === 'edge') {
    const n = clampNum(settings.maxEdge, 16, maxDimension.value)
    return { width: n, height: n, resize: 'fit' }
  }
  if (settings.resizeMode === 'box') {
    return {
      width: clampNum(settings.width, 16, maxDimension.value),
      height: clampNum(settings.height, 16, maxDimension.value),
      resize: settings.resize || 'fit',
    }
  }
  return { width: 0, height: 0, resize: 'fit' }
}

function pump() {
  while (activeJobs < CONCURRENCY) {
    const next = items.value.find((i) => i.status === 'queued')
    if (!next) break
    next.status = 'processing'
    activeJobs++
    processItem(next).finally(() => {
      activeJobs--
      pump()
    })
  }
}

async function processItem(item) {
  const token = ++item.token
  const box = targetBox()
  const targetOn = settings.targetEnabled && targetSupported.value
  const form = new FormData()
  form.append('file', item.file, item.name)
  form.append('fmt', settings.format)
  form.append('quality', String(settings.quality))
  form.append('max_width', String(box.width))
  form.append('max_height', String(box.height))
  form.append('resize', box.resize)
  form.append('allow_upscale', settings.allowUpscale ? 'true' : 'false')
  form.append('gravity', settings.gravity)
  form.append('target_kb', String(targetOn ? clampNum(settings.targetKb, 1, MAX_TARGET_KB) : 0))

  try {
    const { blob, headers } = await apiFetchBlob('/api/tools/image/process', { method: 'POST', body: form })
    if (item.token !== token || !items.value.includes(item)) return

    const num = (key) => parseInt(headers.get(key) || '0', 10) || 0
    const outExt = headers.get('x-tool-ext') || 'bin'
    const origSize = num('x-tool-original-size') || item.originalSize
    const outSize = blob.size

    if (item.outputUrl) revokeUrl(item.outputUrl)
    item.resultBlob = blob
    item.outputUrl = URL.createObjectURL(blob)
    item.outExt = outExt
    item.outName = `${item.baseName}.${outExt}`
    item.outSize = outSize
    item.outWidth = num('x-tool-width')
    item.outHeight = num('x-tool-height')
    item.outFormat = headers.get('x-tool-format') || ''
    item.outQuality = num('x-tool-quality')
    item.origWidth = num('x-tool-original-width')
    item.origHeight = num('x-tool-original-height')
    item.origFormat = headers.get('x-tool-original-format') || ''
    item.passthrough = headers.get('x-tool-passthrough') === '1'
    item.reason = headers.get('x-tool-reason') || 'ok'
    item.engine = headers.get('x-tool-engine') || ''
    item.originalSize = origSize
    item.savedPct = origSize > 0 ? Math.round((1 - outSize / origSize) * 1000) / 10 : 0
    item.error = ''
    item.uploadedUrl = ''
    item.status = 'done'
  } catch (e) {
    if (item.token !== token) return
    item.status = 'error'
    item.error = e.message || '处理失败'
  }
}

function reprocessAll() {
  if (!items.value.length) return
  for (const item of items.value) {
    // 让进行中的旧请求结果失效，避免慢请求覆盖新结果
    item.token++
    item.status = 'queued'
  }
  pump()
}

// ===== 设置 =====
function resetSettings() {
  Object.assign(settings, { ...DEFAULT_SETTINGS })
}

// ===== 移除 / 清空 =====
function removeItem(item) {
  item.token++
  const idx = items.value.indexOf(item)
  if (idx >= 0) items.value.splice(idx, 1)
  revokeUrl(item.originalUrl)
  revokeUrl(item.outputUrl)
  if (compareItem.value && compareItem.value.id === item.id) compareVisible.value = false
}

function clearAll() {
  clearTimeout(settingsTimer)
  for (const item of items.value) {
    item.token++
    revokeUrl(item.originalUrl)
    revokeUrl(item.outputUrl)
  }
  items.value = []
}

// ===== 下载 =====
function downloadOne(item) {
  if (!item.resultBlob) {
    message.warning('图片尚未处理完成')
    return
  }
  saveBlob(item.resultBlob, item.outName || item.name)
}

async function downloadAll() {
  const list = items.value.filter((i) => i.status === 'done' && i.resultBlob)
  if (!list.length) {
    message.warning('还没有处理完成的图片')
    return
  }
  zipping.value = true
  try {
    const entries = []
    for (const item of list) {
      const buffer = await item.resultBlob.arrayBuffer()
      entries.push({ name: item.outName || item.name, data: new Uint8Array(buffer) })
    }
    const zipBlob = createZipBlob(uniqueEntryNames(entries))
    saveBlob(zipBlob, `图片工坊_${dateStamp()}.zip`)
    message.success(`已打包 ${list.length} 张图片`)
  } catch (e) {
    message.error('打包失败：' + (e.message || e))
  } finally {
    zipping.value = false
  }
}

// ===== 对比预览 =====
function measureCompareStage() {
  const el = compareStageRef.value
  if (!el) return
  compareStageSize.w = el.clientWidth
  compareStageSize.h = el.clientHeight
}
function observeCompareStage() {
  if (compareObserver) {
    compareObserver.disconnect()
    compareObserver = null
  }
  const el = compareStageRef.value
  if (!el) return
  if (typeof ResizeObserver !== 'undefined') {
    compareObserver = new ResizeObserver(() => measureCompareStage())
    compareObserver.observe(el)
  }
  measureCompareStage()
}
function openCompare(item) {
  if (!item || item.status !== 'done' || !item.outputUrl) return
  compareItem.value = item
  comparePos.value = 50
  compareZoom.value = 1
  compareOffsetX.value = 0
  compareOffsetY.value = 0
  compareDragMode = null
  comparePan = null
  compareVisible.value = true
  nextTick(() => observeCompareStage())
}
function clampCompareOffset(tx, ty, zoom) {
  const fit = compareFit.value
  const maxX = Math.max(0, (fit.w * zoom - compareStageSize.w) / 2)
  const maxY = Math.max(0, (fit.h * zoom - compareStageSize.h) / 2)
  return {
    x: Math.min(maxX, Math.max(-maxX, tx)),
    y: Math.min(maxY, Math.max(-maxY, ty)),
  }
}
function setCompareOffset(tx, ty) {
  const lim = clampCompareOffset(tx, ty, compareZoom.value)
  compareOffsetX.value = lim.x
  compareOffsetY.value = lim.y
}
function resetCompareZoom() {
  compareZoom.value = 1
  compareOffsetX.value = 0
  compareOffsetY.value = 0
}
function zoomCompareBy(mult) {
  if (compareKeptOriginal.value) return
  const oldZ = compareZoom.value
  const newZ = Math.min(COMPARE_ZOOM_MAX, Math.max(COMPARE_ZOOM_MIN, oldZ * mult))
  if (Math.abs(newZ - oldZ) < 0.001) return
  if (newZ <= COMPARE_ZOOM_MIN) {
    resetCompareZoom()
    return
  }
  // 以视口中心为锚点缩放：平移量同比例放大
  const ratio = newZ / oldZ
  compareZoom.value = newZ
  setCompareOffset(compareOffsetX.value * ratio, compareOffsetY.value * ratio)
}
function onCompareWheel(e) {
  if (compareKeptOriginal.value) return
  const stage = compareStageRef.value
  if (!stage) return
  e.preventDefault()
  const rect = stage.getBoundingClientRect()
  const mx = e.clientX - rect.left - rect.width / 2
  const my = e.clientY - rect.top - rect.height / 2
  const oldZ = compareZoom.value
  const delta = e.deltaY * (e.deltaMode === 1 ? 32 : 1)
  if (!delta) return
  const newZ = Math.min(COMPARE_ZOOM_MAX, Math.max(COMPARE_ZOOM_MIN, oldZ * (delta < 0 ? 1.18 : 1 / 1.18)))
  if (Math.abs(newZ - oldZ) < 0.001) return
  if (newZ <= COMPARE_ZOOM_MIN) {
    resetCompareZoom()
    return
  }
  // 以鼠标位置为锚点：缩放前后指针下的画面内容保持不动
  const px = (mx - compareOffsetX.value) / oldZ
  const py = (my - compareOffsetY.value) / oldZ
  compareZoom.value = newZ
  setCompareOffset(mx - newZ * px, my - newZ * py)
}
function updateComparePos(clientX) {
  const el = compareCanvasRef.value
  if (!el) return
  const rect = el.getBoundingClientRect()
  if (!rect.width) return
  const pos = ((clientX - rect.left) / rect.width) * 100
  comparePos.value = Math.min(100, Math.max(0, pos))
}
function onCompareDown(e) {
  if (compareKeptOriginal.value) return
  if (e.button !== undefined && e.button !== 0) return
  const stage = compareStageRef.value
  if (!stage) return
  try {
    stage.setPointerCapture?.(e.pointerId)
  } catch {
    /* ignore */
  }
  const onDivider = !!e.target?.closest?.('.it-cmp-divider')
  if (compareZoom.value <= 1 || onDivider) {
    // 未放大时任意拖动都是拉分割线；放大后只有拖分割线本身才是对比
    compareDragMode = 'divider'
    updateComparePos(e.clientX)
  } else {
    compareDragMode = 'pan'
    comparePan = {
      x: e.clientX,
      y: e.clientY,
      ox: compareOffsetX.value,
      oy: compareOffsetY.value,
      downX: e.clientX,
      moved: false,
    }
  }
  e.preventDefault?.()
}
function onCompareMove(e) {
  if (compareDragMode === 'divider') {
    updateComparePos(e.clientX)
  } else if (compareDragMode === 'pan' && comparePan) {
    const dx = e.clientX - comparePan.x
    const dy = e.clientY - comparePan.y
    if (!comparePan.moved && Math.hypot(dx, dy) > 4) comparePan.moved = true
    if (comparePan.moved) {
      const lim = clampCompareOffset(comparePan.ox + dx, comparePan.oy + dy, compareZoom.value)
      compareOffsetX.value = lim.x
      compareOffsetY.value = lim.y
    }
  }
}
function onCompareUp(e) {
  if (compareDragMode === 'pan' && comparePan && !comparePan.moved) {
    // 放大状态下轻点画面（没拖动）：把分割线定位到点击处
    updateComparePos(comparePan.downX)
  }
  compareDragMode = null
  comparePan = null
  try {
    e.currentTarget?.releasePointerCapture?.(e.pointerId)
  } catch {
    /* ignore */
  }
}

// ===== 上传到图库 =====
async function loadBuckets() {
  bucketLoading.value = true
  try {
    const rows = await apiFetch('/api/buckets')
    buckets.value = (rows || [])
      .filter((b) => b.enabled !== false)
      .map((b) => ({ name: b.name, is_default: !!b.is_default }))
  } catch {
    /* 上传弹窗内会提示无可用桶 */
  } finally {
    bucketLoading.value = false
  }
}

function ensureDefaultBucket() {
  if (buckets.value.some((b) => b.name === uploadBucket.value)) return
  const def = buckets.value.find((b) => b.is_default) || buckets.value[0]
  uploadBucket.value = def?.name || ''
}

function openUploadDialog() {
  if (!stats.value.doneCount) {
    message.warning('还没有处理完成的图片')
    return
  }
  if (!buckets.value.length) loadBuckets().then(ensureDefaultBucket)
  else ensureDefaultBucket()
  uploadDialogVisible.value = true
}

async function uploadOne(item, bucket, quiet = false) {
  if (!item?.resultBlob || item.uploading) return { ok: false, error: '图片尚未处理完成' }
  item.uploading = true
  try {
    const form = new FormData()
    form.append('file', item.resultBlob, item.outName || item.name)
    if (bucket) form.append('bucket', bucket)
    const rec = await apiFetch('/api/files/upload', { method: 'POST', body: form })
    item.uploadedUrl = proxyFileUrl(rec)
    if (!quiet) {
      message.success(rec?.duplicate ? '图库中已有相同图片，已复用外链' : '已上传到图库')
    }
    return { ok: true, duplicate: !!rec?.duplicate }
  } catch (e) {
    if (!quiet) message.error('上传失败：' + (e.message || e))
    return { ok: false, error: e.message || '上传失败' }
  } finally {
    item.uploading = false
  }
}

async function uploadSingle(item) {
  if (!buckets.value.length) {
    await loadBuckets()
    ensureDefaultBucket()
  }
  await uploadOne(item, uploadBucket.value)
}

async function uploadFromCompare() {
  if (!compareItem.value) return
  if (!buckets.value.length) {
    await loadBuckets()
    ensureDefaultBucket()
  }
  await uploadOne(compareItem.value, uploadBucket.value)
}

async function uploadAll() {
  if (!uploadBucket.value) {
    message.warning('请先选择目标存储桶')
    return
  }
  const list = items.value.filter((i) => i.status === 'done' && i.resultBlob && !i.uploadedUrl)
  if (!list.length) {
    message.info('处理完成的图片都已上传过图库')
    uploadDialogVisible.value = false
    return
  }
  uploadingAll.value = true
  uploadDone.value = 0
  uploadTotal.value = list.length
  let ok = 0
  let fail = 0
  let firstError = ''
  for (const item of list) {
    const result = await uploadOne(item, uploadBucket.value, true)
    uploadDone.value++
    if (result.ok) ok++
    else {
      fail++
      if (!firstError) firstError = result.error
    }
  }
  uploadingAll.value = false
  if (ok) localStorage.setItem('minipic_bucket', uploadBucket.value)
  if (fail === 0) {
    message.success(`已上传 ${ok} 张图片到图库，可在图库中查看并复制外链`)
    uploadDialogVisible.value = false
  } else if (ok) {
    message.warning(`成功 ${ok} 张，失败 ${fail} 张：${firstError}`)
  } else {
    message.error('上传失败：' + firstError)
  }
}

// ===== 拖拽与粘贴 =====
function hasFiles(e) {
  return Array.from(e.dataTransfer?.types || []).includes('Files')
}
function onDragEnter(e) {
  if (!hasFiles(e)) return
  dragDepth++
  dragActive.value = true
}
function onDragOver(e) {
  if (hasFiles(e) && e.dataTransfer) e.dataTransfer.dropEffect = 'copy'
}
function onDragLeave(e) {
  if (!hasFiles(e)) return
  dragDepth = Math.max(0, dragDepth - 1)
  if (dragDepth === 0) dragActive.value = false
}
function onDrop(e) {
  dragDepth = 0
  dragActive.value = false
  if (uploadingAll.value) return
  const files = Array.from(e.dataTransfer?.files || [])
  if (files.length) addFiles(files)
}
function onPaste(e) {
  if (uploadingAll.value || uploadDialogVisible.value || compareVisible.value) return
  const data = e.clipboardData
  if (!data) return
  const files = []
  if (data.files && data.files.length) {
    files.push(...Array.from(data.files))
  } else if (data.items) {
    for (const item of Array.from(data.items)) {
      if (item.kind === 'file') {
        const file = item.getAsFile()
        if (file) files.push(file)
      }
    }
  }
  if (!files.length) return
  e.preventDefault()
  addFiles(files, 'paste')
}

// ===== 生命周期 =====
async function loadInfo() {
  try {
    info.value = await apiFetch('/api/tools/image/info')
    const defaultQuality = info.value?.quality?.default
    if (defaultQuality && settings.quality === DEFAULT_SETTINGS.quality) settings.quality = defaultQuality
  } catch (e) {
    message.warning('未获取到图片处理引擎信息，已使用默认配置：' + (e.message || e))
  }
}

onMounted(() => {
  document.addEventListener('paste', onPaste)
  loadInfo()
  loadBuckets()
})

onBeforeUnmount(() => {
  document.removeEventListener('paste', onPaste)
  clearTimeout(settingsTimer)
  if (compareObserver) {
    compareObserver.disconnect()
    compareObserver = null
  }
  for (const item of items.value) {
    item.token++
    revokeUrl(item.originalUrl)
    revokeUrl(item.outputUrl)
  }
})
</script>

<style scoped>
.tool-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
  position: relative;
}
.tool-file-input { display: none; }

/* ===== 顶部介绍 ===== */
.tool-hero {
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
.tool-hero::before {
  content: "";
  position: absolute;
  inset: 0 0 auto 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(162, 173, 255, 0.5), transparent);
}
.tool-hero::after {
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
  font-size: 11px;
  font-weight: 650;
  letter-spacing: 0.08em;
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
  max-width: 720px;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--text-secondary);
}
.hero-side {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 9px;
  flex-shrink: 0;
}
.hero-add-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 34px;
  padding: 0 14px;
  border: none;
  border-radius: 10px;
  background: var(--grad-brand);
  color: #fff;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  box-shadow: 0 10px 20px -12px rgba(47, 125, 246, 0.75), inset 0 1px 0 rgba(255, 255, 255, 0.26);
  transition: transform 0.16s ease, box-shadow 0.16s ease;
}
.hero-add-btn svg { width: 15px; height: 15px; }
.hero-add-btn:hover {
  transform: translateY(-1px);
  box-shadow: 0 12px 24px -12px rgba(47, 125, 246, 0.85);
}
.hero-formats {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 5px;
}
.hero-fmt {
  padding: 2px 7px;
  border-radius: 6px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-card);
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.03em;
  color: var(--text-tertiary);
}
.hero-limit {
  margin-left: 3px;
  font-size: 11px;
  color: var(--text-tertiary);
  white-space: nowrap;
}

/* ===== 布局 ===== */
.tool-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 336px;
  gap: 12px;
  align-items: start;
}
.tool-workspace {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}

/* ===== 空态上传区 ===== */
.dropzone {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 11px;
  min-height: 430px;
  padding: 36px 24px;
  border-radius: var(--radius-lg);
  border: 1.5px dashed var(--border-accent);
  background:
    radial-gradient(70% 60% at 50% 0%, var(--accent-bg), transparent 72%),
    var(--bg-card);
  box-shadow: var(--shadow-sm);
  cursor: pointer;
  outline: none;
  overflow: hidden;
  transition: border-color 0.2s ease, box-shadow 0.2s ease, transform 0.2s ease;
  text-align: center;
}
.dropzone:hover,
.dropzone:focus-visible {
  border-color: var(--accent);
  box-shadow: 0 18px 44px -28px rgba(47, 125, 246, 0.55);
}
.dropzone:hover .dropzone-art { transform: translateY(-3px) scale(1.02); }
.dropzone:hover .art-ring.is-outer { transform: scale(1.06); opacity: 0.9; }
.dropzone-orb {
  position: absolute;
  border-radius: 50%;
  pointer-events: none;
  filter: blur(2px);
}
.dropzone-orb.is-a {
  left: -60px;
  bottom: -80px;
  width: 200px;
  height: 200px;
  background: radial-gradient(circle, var(--glow-1), transparent 68%);
}
.dropzone-orb.is-b {
  right: -50px;
  top: -70px;
  width: 190px;
  height: 190px;
  background: radial-gradient(circle, var(--glow-2), transparent 70%);
}
.dropzone-art {
  position: relative;
  width: 92px;
  height: 92px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 26px;
  color: var(--accent-light);
  background: linear-gradient(160deg, var(--accent-bg), var(--bg-card));
  border: 1px solid var(--border-subtle);
  box-shadow: 0 14px 30px -20px rgba(47, 125, 246, 0.6), inset 0 1px 0 rgba(255, 255, 255, 0.35);
  transition: transform 0.25s ease;
}
.dropzone-art svg { width: 50px; height: 50px; position: relative; z-index: 1; }
.art-ring {
  position: absolute;
  inset: -12px;
  border-radius: 34px;
  border: 1px dashed var(--border-subtle);
  opacity: 0.85;
}
.art-ring.is-outer {
  inset: -26px;
  border-radius: 46px;
  opacity: 0.45;
  transition: transform 0.3s ease, opacity 0.3s ease;
}
.dropzone h3 {
  margin-top: 8px;
  font-size: 17px;
  font-weight: 650;
  color: var(--text-primary);
  letter-spacing: -0.01em;
}
.dropzone-sub {
  font-size: 12.5px;
  color: var(--text-secondary);
  line-height: 1.7;
}
.primary-btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-top: 4px;
  padding: 10px 24px;
  border: none;
  border-radius: 999px;
  background: var(--grad-brand);
  color: #fff;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: 0 10px 22px -10px rgba(47, 125, 246, 0.7), inset 0 1px 0 rgba(255, 255, 255, 0.24);
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}
.primary-btn svg { width: 17px; height: 17px; }
.primary-btn:hover { transform: translateY(-1px); box-shadow: 0 14px 28px -12px rgba(47, 125, 246, 0.8); }
.primary-btn:active { transform: translateY(0); }
.dropzone-feats {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
  margin-top: 8px;
}
.dropzone-feats span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 10px;
  border-radius: 999px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
  font-size: 11.5px;
  color: var(--text-secondary);
  white-space: nowrap;
}
.dropzone-feats svg { width: 13px; height: 13px; color: var(--accent-light); }
.dropzone-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: center;
  gap: 5px;
  margin-top: 4px;
  font-size: 11.5px;
  color: var(--text-tertiary);
}
.dropzone-meta span {
  padding: 2px 6px;
  border-radius: 5px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.03em;
  color: var(--text-tertiary);
}
.dropzone-meta em {
  font-style: normal;
  margin-left: 4px;
  color: var(--text-tertiary);
}

/* ===== 紧凑添加条 ===== */
.add-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 10px 14px;
  border-radius: var(--radius-md);
  border: 1px dashed var(--border-accent);
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: 13px;
  cursor: pointer;
  transition: border-color 0.18s ease, background 0.18s ease, color 0.18s ease;
  text-align: left;
}
.add-bar:hover { border-color: var(--accent); background: var(--accent-bg); color: var(--text-primary); }
.add-bar-icon {
  width: 24px;
  height: 24px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 7px;
  background: var(--accent-bg);
  color: var(--accent-light);
  flex-shrink: 0;
}
.add-bar-icon svg { width: 15px; height: 15px; }
.add-bar-text { flex: 1; min-width: 0; }
.add-bar-action {
  color: var(--accent-light);
  font-weight: 600;
  font-size: 12.5px;
  flex-shrink: 0;
}

/* ===== 队列卡片 ===== */
.queue-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
  overflow: hidden;
}
.queue-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 13px 16px;
  border-bottom: 1px solid var(--border-subtle);
  background: linear-gradient(180deg, var(--bg-elevated), var(--bg-card));
}
.queue-head-main { min-width: 0; display: flex; flex-direction: column; gap: 4px; }
.queue-title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.queue-title-row h3 { font-size: 14.5px; font-weight: 650; color: var(--text-primary); }
.count-pill {
  min-width: 22px;
  height: 20px;
  padding: 0 7px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 999px;
  background: var(--accent-bg);
  color: var(--accent-light);
  font-size: 12px;
  font-weight: 700;
}
.busy-line,
.summary-line {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--text-secondary);
}
.summary-line {
  padding: 3px 10px;
  border-radius: 999px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
  font-variant-numeric: tabular-nums;
}
.summary-line b { color: var(--text-primary); font-weight: 650; }
.mini-arrow { width: 13px; height: 13px; color: var(--text-tertiary); flex-shrink: 0; }
.queue-sub-line { font-size: 11.5px; color: var(--text-tertiary); }
.queue-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }

.ghost-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 12px;
  border-radius: 9px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  color: var(--text-secondary);
  font-size: 12.5px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.16s ease;
  white-space: nowrap;
}
.ghost-btn svg { width: 14px; height: 14px; }
.ghost-btn:hover:not(:disabled) {
  color: var(--accent-light);
  border-color: var(--border-accent);
  background: var(--accent-bg);
  transform: translateY(-1px);
}
.ghost-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.ghost-btn.is-primary {
  border-color: transparent;
  background: var(--grad-brand);
  color: #fff;
  font-weight: 600;
  box-shadow: 0 8px 18px -12px rgba(47, 125, 246, 0.8);
}
.ghost-btn.is-primary:hover:not(:disabled) {
  color: #fff;
  background: var(--grad-brand);
  border-color: transparent;
  box-shadow: 0 10px 22px -12px rgba(47, 125, 246, 0.9);
}
.text-btn {
  height: 32px;
  padding: 0 8px;
  border: none;
  background: transparent;
  color: var(--text-tertiary);
  font-size: 12.5px;
  cursor: pointer;
  border-radius: 9px;
  transition: color 0.16s ease, background 0.16s ease;
}
.text-btn:hover:not(:disabled) { color: var(--text-primary); background: var(--bg-hover); }
.text-btn.danger:hover:not(:disabled) { color: var(--error); background: var(--error-bg); }
.text-btn:disabled { opacity: 0.45; cursor: not-allowed; }

.queue-list { display: flex; flex-direction: column; padding: 8px 10px 10px; gap: 6px; }
.queue-item {
  display: grid;
  grid-template-columns: 72px minmax(0, 1fr) auto;
  align-items: center;
  gap: 12px;
  padding: 10px 10px;
  border-radius: var(--radius-md);
  border: 1px solid transparent;
  transition: background 0.16s ease, border-color 0.16s ease;
}
.queue-item:hover {
  background: var(--bg-elevated);
  border-color: var(--border-subtle);
}
.queue-item.is-error { background: linear-gradient(90deg, var(--error-bg), transparent 70%); }

.item-thumb {
  position: relative;
  width: 72px;
  height: 54px;
  border-radius: 11px;
  overflow: hidden;
  border: 1px solid var(--border-subtle);
  background-color: var(--bg-elevated);
  background-image:
    linear-gradient(45deg, var(--border-subtle) 25%, transparent 25%, transparent 75%, var(--border-subtle) 75%),
    linear-gradient(45deg, var(--border-subtle) 25%, transparent 25%, transparent 75%, var(--border-subtle) 75%);
  background-size: 14px 14px;
  background-position: 0 0, 7px 7px;
  flex-shrink: 0;
}
.item-thumb.is-clickable { cursor: zoom-in; }
.item-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
  user-select: none;
}
.thumb-mask {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(10, 10, 15, 0.5);
  backdrop-filter: blur(1px);
  color: #fff;
}
.thumb-mask .spinner { border-color: rgba(255, 255, 255, 0.3); border-top-color: #fff; }
.thumb-hover {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(10, 10, 15, 0.55);
  color: #fff;
  font-size: 11px;
  font-weight: 500;
  opacity: 0;
  transition: opacity 0.16s ease;
}
.item-thumb.is-clickable:hover .thumb-hover { opacity: 1; }
.thumb-flag {
  position: absolute;
  left: 4px;
  bottom: 4px;
  padding: 1px 5px;
  border-radius: 4px;
  background: rgba(10, 10, 15, 0.72);
  color: #fbbf24;
  font-size: 9.5px;
  font-weight: 600;
  letter-spacing: 0.02em;
}

.item-info { min-width: 0; display: flex; flex-direction: column; gap: 5px; }
.item-top {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.item-name {
  font-size: 13.5px;
  font-weight: 550;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}
.fmt-flow {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
  color: var(--text-tertiary);
}
.fmt-flow svg { width: 12px; height: 12px; }
.fmt-badge {
  padding: 1px 6px;
  border-radius: 5px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.03em;
  color: var(--text-tertiary);
  line-height: 1.6;
}
.fmt-badge.is-target {
  color: var(--accent-light);
  border-color: var(--border-accent);
  background: var(--accent-bg);
}

.item-metrics {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px 9px;
  font-size: 12px;
  color: var(--text-tertiary);
  line-height: 1.5;
}
.metric-size {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-variant-numeric: tabular-nums;
}
.metric-size b { color: var(--text-primary); font-weight: 600; }
.metric-dim { font-variant-numeric: tabular-nums; }
.metric-muted { color: var(--text-tertiary); }
.metric-warn { color: var(--warning); }
.item-error {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--error);
  word-break: break-word;
}
.item-error svg { width: 14px; height: 14px; flex-shrink: 0; }

.save-badge {
  display: inline-flex;
  align-items: center;
  height: 20px;
  padding: 0 7px;
  border-radius: 999px;
  background: var(--success-bg);
  color: var(--success);
  font-size: 11.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.save-badge.is-up { background: var(--error-bg); color: var(--error); }
.save-badge.is-zero { background: var(--bg-elevated); color: var(--text-tertiary); }
.note-tag {
  display: inline-flex;
  align-items: center;
  height: 20px;
  padding: 0 7px;
  border-radius: 999px;
  background: var(--warning-bg);
  color: var(--warning);
  font-size: 11.5px;
  font-weight: 600;
  white-space: nowrap;
}

.item-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}
.item-btn {
  height: 28px;
  padding: 0 9px;
  border-radius: 8px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.15s ease;
}
.item-btn:hover:not(:disabled) {
  color: var(--accent-light);
  background: var(--accent-bg);
  border-color: var(--border-accent);
}
.item-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.item-btn.is-linked {
  color: var(--success);
  border-color: rgba(16, 185, 129, 0.3);
  background: var(--success-bg);
}
.item-btn.is-linked:hover { color: var(--success); background: var(--success-bg); border-color: rgba(16, 185, 129, 0.45); }
.item-btn.is-remove { border-color: transparent; background: transparent; color: var(--text-tertiary); }
.item-btn.is-remove:hover { color: var(--error); background: var(--error-bg); border-color: transparent; }

.tool-footnote {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  padding: 0 4px;
  font-size: 11.5px;
  line-height: 1.7;
  color: var(--text-tertiary);
}
.tool-footnote svg { width: 14px; height: 14px; flex-shrink: 0; margin-top: 2px; }

/* ===== 右侧设置 ===== */
.tool-settings { position: sticky; top: 0; }
.settings-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 13px;
}
.settings-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-bottom: 11px;
  border-bottom: 1px solid var(--border-subtle);
}
.settings-title {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
}
.settings-title-icon {
  width: 32px;
  height: 32px;
  flex-shrink: 0;
  border-radius: 10px;
  display: grid;
  place-items: center;
  background: var(--accent-bg);
  border: 1px solid var(--border-subtle);
  color: var(--accent-light);
}
.settings-title-icon svg { width: 16px; height: 16px; }
.settings-head h3 {
  margin: 0;
  font-size: 14.5px;
  font-weight: 650;
  color: var(--text-primary);
  line-height: 1.35;
}
.settings-title p {
  margin: 2px 0 0;
  font-size: 11.5px;
  color: var(--text-tertiary);
  line-height: 1.4;
}
.link-btn {
  border: none;
  background: transparent;
  color: var(--accent-light);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  padding: 3px 8px;
  border-radius: 7px;
  white-space: nowrap;
  transition: background 0.15s ease;
}
.link-btn:hover { background: var(--accent-bg); }

.field { display: flex; flex-direction: column; gap: 8px; }
.field + .field { padding-top: 12px; border-top: 1px solid var(--border-subtle); }
.field-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.field-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-secondary);
}
.field-label::before {
  content: "";
  width: 3px;
  height: 11px;
  border-radius: 2px;
  background: var(--accent);
  opacity: 0.75;
}
.field-value {
  font-size: 12px;
  font-weight: 700;
  color: var(--accent-light);
  font-variant-numeric: tabular-nums;
  padding: 1px 8px;
  border-radius: 6px;
  background: var(--accent-bg);
}
.field-value.is-off { color: var(--text-tertiary); background: var(--bg-elevated); }
.field-hint {
  font-size: 11.5px;
  line-height: 1.65;
  color: var(--text-tertiary);
}

.format-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 7px;
}
.format-btn {
  position: relative;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 9px;
  border-radius: 11px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  cursor: pointer;
  text-align: left;
  min-width: 0;
  transition: all 0.16s ease;
}
.format-btn.is-wide { grid-column: span 2; }
.format-btn:hover {
  border-color: var(--border-accent);
  transform: translateY(-1px);
}
.format-btn.is-active {
  border-color: var(--accent);
  background: var(--accent-bg);
  box-shadow: 0 0 0 3px var(--accent-bg);
}
.format-glyph {
  width: 26px;
  height: 26px;
  flex-shrink: 0;
  border-radius: 8px;
  display: grid;
  place-items: center;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.01em;
  color: var(--accent-light);
  background: var(--accent-bg);
  border: 1px solid var(--border-subtle);
}
.fg-webp { color: #0ea5e9; background: rgba(14, 165, 233, 0.12); }
.fg-jpeg { color: #f59e0b; background: rgba(245, 158, 11, 0.12); }
.fg-avif { color: #8b5cf6; background: rgba(139, 92, 246, 0.12); }
.fg-png { color: #10b981; background: rgba(16, 185, 129, 0.12); }
.format-copy {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}
.format-name {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-primary);
  line-height: 1.4;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.format-btn.is-active .format-name { color: var(--accent-light); }
.format-sub {
  font-size: 10.5px;
  color: var(--text-tertiary);
  line-height: 1.4;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.format-check {
  margin-left: auto;
  flex-shrink: 0;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--accent);
  color: #fff;
}
.format-check svg { width: 9px; height: 9px; }

.quality-row { padding: 0 2px; }
.quality-row.is-disabled { opacity: 0.5; }
.quality-slider { --el-slider-height: 6px; --el-slider-button-size: 16px; }
.quality-slider :deep(.el-slider__runway) { background-color: var(--bg-hover); }
.quality-slider :deep(.el-slider__bar) { background: linear-gradient(90deg, var(--accent), var(--accent-2)); }
.quality-slider :deep(.el-slider__button) {
  border: 2px solid var(--accent);
  background: #fff;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.2);
}
.quality-scale {
  display: flex;
  justify-content: space-between;
  margin-top: -6px;
  font-size: 11px;
  color: var(--text-tertiary);
}
.quality-scale.is-disabled { opacity: 0.5; }

.segmented {
  display: flex;
  padding: 3px;
  gap: 2px;
  border-radius: 10px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
}
.segmented button {
  flex: 1;
  min-width: 0;
  padding: 7px 4px;
  border: none;
  border-radius: 7px;
  background: transparent;
  color: var(--text-tertiary);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.16s ease;
}
.segmented button:hover { color: var(--text-secondary); }
.segmented button.is-active {
  background: var(--bg-card);
  color: var(--accent-light);
  font-weight: 600;
  box-shadow: var(--shadow-sm);
}
.segmented.is-small button { padding: 6px 4px; font-size: 11.5px; }

.resize-panel {
  display: flex;
  flex-direction: column;
  gap: 9px;
  padding: 10px;
  border-radius: 11px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
}
.num-row {
  display: flex;
  align-items: center;
  gap: 7px;
}
.num-row :deep(.el-input-number) { width: 118px; }
.num-row :deep(.el-input-number .el-input__inner) { text-align: left; font-variant-numeric: tabular-nums; }
.unit, .x-mark { font-size: 12px; color: var(--text-tertiary); flex-shrink: 0; }
.quick-chips, .gravity-chips { display: flex; flex-wrap: wrap; gap: 5px; }
.quick-chips button, .gravity-chips button {
  padding: 3px 9px;
  border-radius: 6px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: 11.5px;
  cursor: pointer;
  transition: all 0.15s ease;
}
.quick-chips button:hover, .gravity-chips button:hover { border-color: var(--border-accent); color: var(--accent-light); }
.quick-chips button.is-active, .gravity-chips button.is-active {
  border-color: var(--accent);
  background: var(--accent-bg);
  color: var(--accent-light);
  font-weight: 600;
}
.gravity-row { display: flex; align-items: center; gap: 8px; }
.gravity-label { font-size: 11.5px; color: var(--text-tertiary); flex-shrink: 0; }
.switch-line {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--text-secondary);
  cursor: pointer;
}
.field-target .field-head { margin-bottom: -2px; }
.target-row { margin-top: -2px; }

.summary-box {
  position: relative;
  padding: 11px 12px 11px 14px;
  border-radius: 11px;
  background: linear-gradient(135deg, var(--accent-bg), transparent);
  border: 1px solid var(--border-accent);
  overflow: hidden;
}
.summary-box::before {
  content: "";
  position: absolute;
  left: 0;
  top: 10px;
  bottom: 10px;
  width: 3px;
  border-radius: 0 3px 3px 0;
  background: var(--grad-brand);
}
.summary-label {
  font-size: 11px;
  font-weight: 650;
  letter-spacing: 0.04em;
  color: var(--accent-light);
  margin-bottom: 4px;
}
.summary-text {
  font-size: 12px;
  line-height: 1.65;
  color: var(--text-secondary);
}

.spinner {
  display: inline-block;
  width: 13px;
  height: 13px;
  border-radius: 50%;
  border: 2px solid var(--border-default);
  border-top-color: var(--accent-light);
  animation: tool-spin 0.7s linear infinite;
  flex-shrink: 0;
}
@keyframes tool-spin { to { transform: rotate(360deg); } }

/* ===== 拖拽遮罩 ===== */
.drop-overlay {
  position: fixed;
  inset: 0;
  z-index: 2500;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(10, 15, 30, 0.62);
  backdrop-filter: blur(6px);
  padding: 28px;
}
.drop-overlay-inner {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 16px;
  border-radius: 24px;
  border: 2px dashed rgba(255, 255, 255, 0.7);
  background: rgba(47, 125, 246, 0.16);
  color: #fff;
}
.drop-overlay-inner svg { width: 76px; height: 76px; color: #fff; }
.drop-overlay-inner p { font-size: 18px; font-weight: 600; letter-spacing: 0.02em; }
.drop-fade-enter-active, .drop-fade-leave-active { transition: opacity 0.16s ease; }
.drop-fade-enter-from, .drop-fade-leave-to { opacity: 0; }

/* ===== 响应式 ===== */
@media (max-width: 1120px) {
  .tool-layout { grid-template-columns: minmax(0, 1fr) 304px; }
}
@media (max-width: 960px) {
  .tool-layout { grid-template-columns: minmax(0, 1fr); }
  .tool-settings { position: static; order: -1; }
  .tool-hero { flex-direction: column; align-items: flex-start; }
  .hero-side { align-items: flex-start; }
  .hero-formats { justify-content: flex-start; }
  .queue-item { grid-template-columns: 64px minmax(0, 1fr); }
  .queue-item .item-actions { grid-column: 2; justify-content: flex-start; }
  .item-thumb { width: 64px; height: 50px; }
}
@media (max-width: 640px) {
  .queue-head { align-items: flex-start; }
  .dropzone { min-height: 320px; padding: 28px 16px; }
  .queue-item { padding: 10px 8px; gap: 10px; }
  .dropzone-feats span { font-size: 11px; }
}
</style>

<style>
/* 弹窗通过 Teleport 挂到 body，使用独立前缀的全局样式 */
.it-compare-dialog {
  border-radius: 18px !important;
  overflow: hidden;
  background: var(--bg-card) !important;
  border: 1px solid var(--border-subtle);
  padding: 0 !important;
}
.it-compare-dialog .el-dialog__header {
  padding: 16px 20px;
  margin: 0;
  border-bottom: 1px solid var(--border-subtle);
}
.it-compare-dialog .el-dialog__body { padding: 18px 20px 4px; }
.it-compare-dialog .el-dialog__footer {
  padding: 14px 20px 18px;
  border-top: 1px solid var(--border-subtle);
}
.it-cmp-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}
.it-cmp-title-wrap {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.it-cmp-name {
  font-size: 14.5px;
  font-weight: 600;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.it-cmp-close {
  width: 30px;
  height: 30px;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: 8px;
  background: transparent;
  color: var(--text-tertiary);
  cursor: pointer;
  transition: all 0.15s ease;
}
.it-cmp-close svg { width: 16px; height: 16px; }
.it-cmp-close:hover { color: var(--text-primary); background: var(--bg-hover); }

.it-cmp-stage {
  position: relative;
  height: clamp(300px, 58vh, 640px);
  border-radius: 14px;
  overflow: hidden;
  border: 1px solid var(--border-subtle);
  cursor: ew-resize;
  touch-action: none;
  user-select: none;
  background-color: var(--bg-elevated);
  background-image:
    linear-gradient(45deg, var(--border-subtle) 25%, transparent 25%, transparent 75%, var(--border-subtle) 75%),
    linear-gradient(45deg, var(--border-subtle) 25%, transparent 25%, transparent 75%, var(--border-subtle) 75%);
  background-size: 22px 22px;
  background-position: 0 0, 11px 11px;
}
.it-cmp-stage.is-zoomed { cursor: grab; }
.it-cmp-stage.is-zoomed:active { cursor: grabbing; }
.it-cmp-canvas {
  position: absolute;
  left: 50%;
  top: 50%;
  z-index: 1;
  transform-origin: center center;
  will-change: transform;
}
.it-cmp-img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: contain;
  pointer-events: none;
  -webkit-user-drag: none;
  display: block;
}
.it-cmp-after {
  position: absolute;
  inset: 0;
  background-color: var(--bg-elevated);
  background-image:
    linear-gradient(45deg, var(--border-subtle) 25%, transparent 25%, transparent 75%, var(--border-subtle) 75%),
    linear-gradient(45deg, var(--border-subtle) 25%, transparent 25%, transparent 75%, var(--border-subtle) 75%);
  background-size: 22px 22px;
  background-position: 0 0, 11px 11px;
  will-change: clip-path;
}
.it-cmp-divider {
  position: absolute;
  z-index: 2;
  width: 2px;
  margin-left: -1px;
  background: #fff;
  box-shadow: 0 0 0 1px rgba(10, 10, 15, 0.25), 0 0 14px rgba(0, 0, 0, 0.35);
  cursor: ew-resize;
  touch-action: none;
}
/* 分割线两侧的可拖动热区，放大后也好抓 */
.it-cmp-divider::before {
  content: '';
  position: absolute;
  top: 0;
  bottom: 0;
  left: -11px;
  right: -11px;
}
.it-cmp-handle {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: 38px;
  height: 38px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0;
  background: #fff;
  color: #1f2937;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.3);
}
.it-cmp-handle svg { width: 15px; height: 15px; }
.it-cmp-handle svg + svg { margin-left: -5px; }
.it-cmp-tag {
  position: absolute;
  z-index: 3;
  top: 12px;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 600;
  color: #fff;
  background: rgba(10, 10, 15, 0.62);
  backdrop-filter: blur(4px);
  pointer-events: none;
  letter-spacing: 0.02em;
}
.it-cmp-tag.is-left { left: 12px; }
.it-cmp-tag.is-right { right: 12px; }

/* 缩放工具条 */
.it-cmp-zoom {
  position: absolute;
  right: 12px;
  bottom: 12px;
  z-index: 4;
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 4px;
  border-radius: 12px;
  background: rgba(10, 10, 15, 0.62);
  border: 1px solid rgba(255, 255, 255, 0.14);
  backdrop-filter: blur(8px);
  color: #fff;
  cursor: default;
}
.it-cmp-zoom-btn {
  width: 28px;
  height: 28px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: 9px;
  background: transparent;
  color: #fff;
  cursor: pointer;
  transition: background 0.15s ease, opacity 0.15s ease;
}
.it-cmp-zoom-btn svg { width: 15px; height: 15px; }
.it-cmp-zoom-btn:hover:not(:disabled) { background: rgba(255, 255, 255, 0.16); }
.it-cmp-zoom-btn:disabled { opacity: 0.35; cursor: not-allowed; }
.it-cmp-zoom-btn.is-text { width: auto; padding: 0 9px; font-size: 12px; font-weight: 600; }
.it-cmp-zoom-val {
  min-width: 46px;
  text-align: center;
  font-size: 12px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.02em;
}
.it-cmp-zoom-sep {
  width: 1px;
  height: 16px;
  margin: 0 3px;
  background: rgba(255, 255, 255, 0.18);
}

.it-cmp-stage.is-kept { cursor: default; }
.it-cmp-notice {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-top: 14px;
  padding: 10px 14px;
  border-radius: 12px;
  font-size: 12.5px;
  line-height: 1.65;
  color: var(--text-secondary);
  background: var(--accent-bg);
  border: 1px solid var(--border-accent);
}
.it-cmp-notice svg {
  width: 15px;
  height: 15px;
  flex-shrink: 0;
  margin-top: 2px;
  color: var(--accent-light);
}

.it-cmp-meta {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
  align-items: center;
  gap: 14px;
  margin-top: 16px;
}
.it-cmp-card {
  padding: 12px 14px;
  border-radius: 12px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
  min-width: 0;
}
.it-cmp-card.is-result { border-color: var(--border-accent); background: linear-gradient(135deg, var(--accent-bg), var(--bg-elevated)); }
.it-cmp-card-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-tertiary);
  margin-bottom: 8px;
}
.it-cmp-card.is-result .it-cmp-card-title { color: var(--accent-light); }
.it-cmp-rows { display: flex; flex-direction: column; gap: 5px; }
.it-cmp-rows > div {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  font-size: 12px;
}
.it-cmp-rows span { color: var(--text-tertiary); flex-shrink: 0; }
.it-cmp-rows b {
  color: var(--text-primary);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  text-align: right;
  min-width: 0;
  word-break: break-word;
}
.it-cmp-meta-arrow { display: flex; align-items: center; justify-content: center; }
.it-cmp-meta-arrow .save-badge { height: 26px; padding: 0 10px; font-size: 12px; }
.it-cmp-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
}
.it-cmp-tip { font-size: 12px; color: var(--text-tertiary); }
.it-cmp-foot-actions { display: flex; align-items: center; gap: 6px; margin-left: auto; }

/* 上传弹窗 */
.it-upload-dialog {
  border-radius: 16px !important;
  background: var(--bg-card) !important;
  border: 1px solid var(--border-subtle);
}
.it-upload-dialog .el-dialog__header { padding: 18px 20px 10px; }
.it-upload-dialog .el-dialog__title { font-size: 15px; font-weight: 600; color: var(--text-primary); }
.it-upload-dialog .el-dialog__body { padding: 8px 20px 12px; }
.it-upload-dialog .el-dialog__footer { padding: 6px 20px 18px; }
.it-upload-body { display: flex; flex-direction: column; gap: 14px; }
.it-upload-desc { font-size: 13px; line-height: 1.7; color: var(--text-secondary); }
.it-upload-desc b { color: var(--accent-light); }
.it-upload-field label {
  display: block;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-secondary);
  margin-bottom: 7px;
}
.it-bucket-option { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.it-bucket-flag {
  font-size: 10.5px;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 4px;
  background: var(--accent-bg);
  color: var(--accent-light);
}
.it-upload-empty { margin-top: 7px; font-size: 12px; color: var(--warning); }
.it-upload-progress {
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
}
.it-upload-progress-text { font-size: 12px; color: var(--text-secondary); margin-bottom: 7px; font-variant-numeric: tabular-nums; }
.it-upload-progress-bar {
  height: 5px;
  border-radius: 999px;
  background: var(--bg-hover);
  overflow: hidden;
}
.it-upload-progress-bar span {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, var(--accent), #0ea5e9);
  transition: width 0.2s ease;
}

@media (max-width: 760px) {
  .it-cmp-meta { grid-template-columns: 1fr; }
  .it-cmp-meta-arrow { display: none; }
}
</style>
