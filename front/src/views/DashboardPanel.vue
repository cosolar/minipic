<template>
  <div class="dashboard">
    <!-- 概览指标 -->
    <div class="stat-grid">
      <div class="stat-card is-indigo">
        <div class="stat-top">
          <span class="stat-label">图片总数</span>
          <span class="stat-icon is-indigo">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="3" /><circle cx="8.5" cy="8.5" r="1.5" /><polyline points="21 15 16 10 5 21" /></svg>
          </span>
        </div>
        <div class="stat-value">{{ overview.total_count.toLocaleString() }}</div>
        <div class="stat-foot">今日新增 <b class="up">+{{ overview.today_uploaded }}</b> 张</div>
      </div>

      <div class="stat-card is-green">
        <div class="stat-top">
          <span class="stat-label">已用存储</span>
          <span class="stat-icon is-green">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="9" ry="3" /><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3" /><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5" /></svg>
          </span>
        </div>
        <div class="stat-value">{{ formatFileSize(overview.used_size || overview.total_size) }}</div>
        <div class="stat-progress">
          <div class="stat-progress-bar"><span :style="{ width: usedPercent + '%' }"></span></div>
          <span class="stat-progress-text">{{ usedPercent }}% / {{ overview.user_quota_gb || overview.quota_gb }} GB</span>
        </div>
        <div class="stat-foot">原图 {{ formatFileSize(overview.total_size) }} · 派生版本 {{ formatFileSize(overview.variant_size || 0) }}</div>
      </div>

      <div class="stat-card is-amber">
        <div class="stat-top">
          <span class="stat-label">今日访问</span>
          <span class="stat-icon is-amber">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7z" /><circle cx="12" cy="12" r="3" /></svg>
          </span>
        </div>
        <div class="stat-value">{{ overview.today_views.toLocaleString() }}</div>
        <div class="stat-foot">独立访客 <b>{{ (overview.today_unique_views || 0).toLocaleString() }}</b> · 今日流量 <b>{{ formatFileSize(overview.today_bytes) }}</b></div>
      </div>

      <div class="stat-card is-violet">
        <div class="stat-top">
          <span class="stat-label">API Token</span>
          <span class="stat-icon is-violet">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 17l6-6-6-6" /><path d="M12 19h8" /></svg>
          </span>
        </div>
        <div class="stat-value">{{ overview.token_count }} <small>个</small></div>
        <div class="stat-foot">累计访问 <b>{{ overview.total_views.toLocaleString() }}</b> 次 · 独立访客 <b>{{ (overview.total_unique_views || 0).toLocaleString() }}</b> · 相册 {{ overview.album_count }} · 收藏 {{ overview.favorite_count }}</div>
      </div>
    </div>

    <div class="dash-cols">
      <!-- 近 7 天趋势 -->
      <section class="panel-card trend-card">
        <div class="card-head">
          <div>
            <h3>近 7 天趋势</h3>
            <p>每日上传数量与图片访问次数</p>
          </div>
          <div class="legend">
            <span class="legend-item"><i class="dot dot-upload"></i>上传</span>
            <span class="legend-item"><i class="dot dot-view"></i>访问</span>
          </div>
        </div>
        <div class="trend-chart">
          <div v-for="d in overview.trend" :key="d.day" class="trend-col" :title="`${d.day} 上传 ${d.uploads} · 访问 ${d.views}`">
            <div class="trend-bars">
              <div class="trend-bar bar-upload" :style="{ height: barHeight(d.uploads) }"></div>
              <div class="trend-bar bar-view" :style="{ height: barHeight(d.views) }"></div>
            </div>
            <div class="trend-label">{{ d.day.slice(5) }}</div>
            <div class="trend-num">{{ d.uploads }} / {{ d.views }}</div>
          </div>
        </div>
      </section>

      <!-- 快捷操作 -->
      <section class="panel-card quick-card">
        <div class="card-head">
          <div>
            <h3>快捷操作</h3>
            <p>常用入口</p>
          </div>
        </div>
        <div class="quick-grid">
          <router-link to="/upload" class="quick-item">
            <span class="quick-icon is-green"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4" /><polyline points="17 8 12 3 7 8" /><line x1="12" y1="3" x2="12" y2="15" /></svg></span>
            <span class="quick-text"><b>上传图片</b><em>拖拽批量上传</em></span>
          </router-link>
          <router-link to="/library" class="quick-item">
            <span class="quick-icon is-blue"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="3" /><circle cx="8.5" cy="8.5" r="1.5" /><polyline points="21 15 16 10 5 21" /></svg></span>
            <span class="quick-text"><b>我的图库</b><em>浏览与搜索图片</em></span>
          </router-link>
          <router-link to="/tools" class="quick-item">
            <span class="quick-icon is-cyan"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 2v14a2 2 0 0 0 2 2h14" /><path d="M18 22V8a2 2 0 0 0-2-2H2" /></svg></span>
            <span class="quick-text"><b>图片工坊</b><em>压缩 / 转格式 / 缩放</em></span>
          </router-link>
          <router-link to="/albums" class="quick-item">
            <span class="quick-icon is-rose"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7.5A2.5 2.5 0 0 1 5.5 5h3.4a2 2 0 0 1 1.6.8l1 1.4h6.9A2.5 2.5 0 0 1 21 9.7v7.3a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17z" /></svg></span>
            <span class="quick-text"><b>相册管理</b><em>按主题整理图片</em></span>
          </router-link>
          <router-link to="/tokens" class="quick-item">
            <span class="quick-icon is-violet"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 17l6-6-6-6" /><path d="M12 19h8" /></svg></span>
            <span class="quick-text"><b>API 管理</b><em>接口上传与 Token</em></span>
          </router-link>
          <router-link to="/favorites" class="quick-item">
            <span class="quick-icon is-amber"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3.4l2.6 5.4 5.9.8-4.3 4.2 1 5.9L12 17l-5.2 2.7 1-5.9L3.5 9.6l5.9-.8z" /></svg></span>
            <span class="quick-text"><b>收藏夹</b><em>常用图片随时取用</em></span>
          </router-link>
        </div>
      </section>
    </div>

    <!-- 最近上传 -->
    <section class="panel-card recent-card">
      <div class="card-head">
        <div>
          <h3>最近上传</h3>
          <p>最新入库的 8 张图片</p>
        </div>
        <router-link to="/library" class="more-link">
          查看全部
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 6 15 12 9 18" /></svg>
        </router-link>
      </div>
      <div v-if="loading" class="recent-empty">加载中...</div>
      <div v-else-if="overview.recent.length === 0" class="recent-empty">
        <span class="empty-orb">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="3" /><circle cx="8.5" cy="8.5" r="1.5" /><polyline points="21 15 16 10 5 21" /></svg>
        </span>
        <p>还没有上传任何图片</p>
        <router-link to="/upload"><el-button type="primary">去上传</el-button></router-link>
      </div>
      <div v-else class="recent-grid">
        <div v-for="f in overview.recent" :key="f.id" class="recent-item">
          <a class="recent-thumb" :href="proxyFileUrl(f)" target="_blank" rel="noopener">
            <img v-if="f.url" :src="`/v/${f.id}/thumb`" :alt="fileLabel(f)" loading="lazy" @error="onImgError($event)" />
            <span v-else class="recent-ext">{{ (f.ext || '').toUpperCase() }}</span>
          </a>
          <div class="recent-info">
            <div class="recent-name" :title="fileLabel(f)">{{ fileLabel(f) }}</div>
            <div class="recent-meta">{{ formatFileSize(f.size) }} · {{ formatDate(f.created_at) }}</div>
          </div>
          <button class="recent-copy" title="复制外链" @click="copyUrl(f)">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2" /><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1" /></svg>
          </button>
        </div>
      </div>
    </section>

    <!-- 数据洞察 -->
    <div class="insight-grid">
      <section class="panel-card insight-card">
        <div class="card-head">
          <div>
            <h3>格式分布</h3>
            <p>按图片扩展名统计数量与占用</p>
          </div>
        </div>
        <div v-if="insights.formats.length === 0" class="insight-empty">暂无数据</div>
        <div v-else class="format-list">
          <div v-for="f in insights.formats.slice(0, 8)" :key="f.ext" class="format-row">
            <span class="format-ext">{{ (f.ext || 'other').toUpperCase() }}</span>
            <div class="format-bar"><span :style="{ width: formatPercent(f.count) }"></span></div>
            <span class="format-count">{{ f.count }} 张</span>
            <span class="format-bytes">{{ formatFileSize(f.bytes) }}</span>
          </div>
        </div>
      </section>

      <section class="panel-card insight-card">
        <div class="card-head">
          <div>
            <h3>存储占用 Top 5</h3>
            <p>体积最大的图片</p>
          </div>
        </div>
        <div v-if="insights.top_storage.length === 0" class="insight-empty">暂无数据</div>
        <div v-else class="rank-list">
          <div v-for="(item, idx) in insights.top_storage" :key="item.id" class="rank-row">
            <span class="rank-no">{{ idx + 1 }}</span>
            <span class="rank-name" :title="item.name">{{ item.name || '未命名' }}</span>
            <span class="rank-value">{{ formatFileSize(item.size) }}</span>
          </div>
        </div>
      </section>

      <section class="panel-card insight-card">
        <div class="card-head">
          <div>
            <h3>访问量 Top 5</h3>
            <p>累计访问次数最高的图片</p>
          </div>
        </div>
        <div v-if="insights.top_files.length === 0" class="insight-empty">暂无访问记录</div>
        <div v-else class="rank-list">
          <div v-for="(item, idx) in insights.top_files" :key="item.id" class="rank-row">
            <span class="rank-no">{{ idx + 1 }}</span>
            <span class="rank-name" :title="item.name">{{ item.name || '未命名' }}</span>
            <span class="rank-value">{{ item.views }} 次 <small>独立 {{ item.unique_views }}</small></span>
          </div>
        </div>
      </section>

      <section class="panel-card insight-card">
        <div class="card-head">
          <div>
            <h3>近 30 天访问</h3>
            <p>合计 {{ insights.month_views }} 次 · 日均 {{ insights.avg_daily_views }} 次<template v-if="insights.peak_day && insights.peak_day.day"> · 峰值 {{ insights.peak_day.views }} 次（{{ insights.peak_day.day.slice(5) }}）</template></p>
          </div>
        </div>
        <div v-if="insights.trend_30d.length === 0" class="insight-empty">暂无数据</div>
        <div v-else class="trend30">
          <div v-for="d in insights.trend_30d" :key="d.day" class="trend30-col" :title="`${d.day} 访问 ${d.views} 次`">
            <div class="trend30-bar" :style="{ height: trend30Height(d.views) }"></div>
          </div>
        </div>
        <div v-if="insights.buckets.length" class="bucket-chips">
          <span v-for="b in insights.buckets.slice(0, 6)" :key="b.bucket" class="bucket-chip">
            <b>{{ b.bucket }}</b>{{ b.count }} 张 · {{ formatFileSize(b.bytes) }}
          </span>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { apiFetch } from '../utils/api'
import { copyText } from '../utils/clipboard'
import { formatFileSize, formatDate, proxyFileUrl } from '../utils/file'

const loading = ref(true)
const overview = ref({
  total_count: 0,
  total_size: 0,
  variant_size: 0,
  used_size: 0,
  quota_gb: 100,
  user_quota_gb: null,
  today_uploaded: 0,
  today_views: 0,
  today_unique_views: 0,
  today_bytes: 0,
  total_views: 0,
  total_unique_views: 0,
  total_bytes: 0,
  token_count: 0,
  album_count: 0,
  favorite_count: 0,
  trend: [],
  recent: [],
})

const usedPercent = computed(() => {
  const quotaGb = overview.value.user_quota_gb || overview.value.quota_gb || 100
  const quota = quotaGb * 1024 * 1024 * 1024
  if (!quota) return 0
  const used = overview.value.used_size || overview.value.total_size || 0
  return Math.min(100, Math.round((used / quota) * 100))
})

const maxTrend = computed(() => {
  const values = overview.value.trend.flatMap((d) => [d.uploads, d.views])
  return Math.max(1, ...values)
})

function barHeight(v) {
  const h = Math.round((v / maxTrend.value) * 100)
  return Math.max(v > 0 ? 6 : 2, h) + '%'
}

function fileLabel(f) {
  return f.original_name || f.file_name || (f.object_key || '').split('/').pop() || '未命名'
}

function onImgError(e) {
  e.target.style.display = 'none'
}

async function fetchOverview() {
  loading.value = true
  try {
    const data = await apiFetch('/api/dashboard/overview')
    overview.value = { ...overview.value, ...data }
  } catch (e) {
    // 概览失败保持空态，不阻塞页面
  } finally {
    loading.value = false
  }
}

function copyUrl(f) {
  copyText(proxyFileUrl(f), '已复制图片外链')
}

const insights = ref({
  formats: [],
  top_storage: [],
  top_files: [],
  buckets: [],
  month_views: 0,
  avg_daily_views: 0,
  peak_day: { day: '', views: 0 },
  trend_30d: [],
})

const maxFormatCount = computed(() => Math.max(1, ...insights.value.formats.map((f) => f.count || 0)))
const maxTrend30 = computed(() => Math.max(1, ...insights.value.trend_30d.map((d) => d.views || 0)))

function formatPercent(count) {
  return Math.max(4, Math.round(((count || 0) / maxFormatCount.value) * 100)) + '%'
}

function trend30Height(views) {
  return Math.max(views > 0 ? 4 : 1, Math.round(((views || 0) / maxTrend30.value) * 100)) + '%'
}

async function fetchInsights() {
  try {
    const data = await apiFetch('/api/dashboard/insights')
    insights.value = { ...insights.value, ...data }
  } catch {
    // 洞察统计失败不影响主面板
  }
}

onMounted(() => {
  fetchOverview()
  fetchInsights()
})
</script>

<style scoped>
.dashboard {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

/* ===== 指标卡 ===== */
.stat-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}
.stat-card {
  position: relative;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  padding: 18px 20px 17px;
  box-shadow: var(--shadow-sm);
  overflow: hidden;
  transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
}
.stat-card::before {
  content: "";
  position: absolute;
  inset: 0 0 auto 0;
  height: 2px;
  background: linear-gradient(90deg, transparent, var(--card-tint, var(--accent)), transparent);
  opacity: 0.65;
}
.stat-card::after {
  content: "";
  position: absolute;
  width: 140px;
  height: 140px;
  right: -60px;
  top: -70px;
  border-radius: 50%;
  background: var(--card-tint, var(--accent));
  opacity: 0.08;
  filter: blur(28px);
  pointer-events: none;
}
.stat-card.is-indigo { --card-tint: #2563eb; }
.stat-card.is-green { --card-tint: #10b981; }
.stat-card.is-amber { --card-tint: #f59e0b; }
.stat-card.is-violet { --card-tint: #0ea5e9; }
.stat-card:hover {
  transform: translateY(-3px);
  border-color: var(--border-default);
  box-shadow: var(--shadow-md);
}
.stat-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.stat-label {
  font-size: 12.5px;
  font-weight: 500;
  color: var(--text-secondary);
  letter-spacing: 0.01em;
}
.stat-icon {
  width: 36px;
  height: 36px;
  border-radius: 11px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  border: 1px solid transparent;
}
.stat-icon svg { width: 17px; height: 17px; }
.stat-icon.is-indigo { color: #6ba2ff; background: rgba(37, 99, 235, 0.13); border-color: rgba(37, 99, 235, 0.22); }
.stat-icon.is-green { color: #34d399; background: rgba(16, 185, 129, 0.13); border-color: rgba(16, 185, 129, 0.22); }
.stat-icon.is-amber { color: #fbbf24; background: rgba(245, 158, 11, 0.13); border-color: rgba(245, 158, 11, 0.22); }
.stat-icon.is-violet { color: #7dd3fc; background: rgba(14, 165, 233, 0.14); border-color: rgba(14, 165, 233, 0.24); }

.stat-value {
  font-size: 28px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1.25;
  margin-top: 10px;
  letter-spacing: -0.01em;
  font-variant-numeric: tabular-nums;
}
.stat-value small {
  font-size: 14px;
  font-weight: 500;
  color: var(--text-tertiary);
}
.stat-foot {
  margin-top: 9px;
  font-size: 12px;
  color: var(--text-tertiary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.stat-foot b { color: var(--text-secondary); font-weight: 600; }
.stat-foot b.up { color: var(--success); }
.stat-progress {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 13px;
  height: 18px;
}
.stat-progress-bar {
  flex: 1;
  height: 6px;
  border-radius: 99px;
  background: var(--bg-hover);
  overflow: hidden;
}
.stat-progress-bar span {
  display: block;
  height: 100%;
  border-radius: 99px;
  background: linear-gradient(90deg, #10b981, #34d399);
  transition: width 0.5s cubic-bezier(0.4, 0, 0.2, 1);
}
.stat-progress-text {
  font-size: 11.5px;
  color: var(--text-tertiary);
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

/* ===== 两列布局 ===== */
.dash-cols {
  display: grid;
  grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr);
  gap: 16px;
}
.panel-card {
  position: relative;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  padding: 18px 20px;
  box-shadow: var(--shadow-sm);
}
.card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}
.card-head h3 {
  font-size: 15px;
  font-weight: 600;
  color: var(--text-primary);
  letter-spacing: 0.01em;
}
.card-head p {
  font-size: 12px;
  color: var(--text-tertiary);
  margin-top: 4px;
}
.legend {
  display: flex;
  gap: 13px;
  font-size: 12px;
  color: var(--text-tertiary);
  flex-shrink: 0;
}
.legend-item { display: inline-flex; align-items: center; gap: 5px; }
.dot { width: 8px; height: 8px; border-radius: 3px; display: inline-block; }
.dot-upload { background: #2563eb; }
.dot-view { background: #10b981; }

/* 趋势图 */
.trend-chart {
  display: flex;
  align-items: flex-end;
  gap: 8px;
  height: 184px;
  padding-top: 8px;
}
.trend-col {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  min-width: 0;
  padding: 6px 0 2px;
  border-radius: 10px;
  transition: background 0.18s ease;
}
.trend-col:hover { background: var(--bg-hover); }
.trend-bars {
  width: 100%;
  height: 124px;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  gap: 4px;
  border-bottom: 1px solid var(--border-subtle);
  padding-bottom: 2px;
}
.trend-bar {
  width: 12px;
  max-width: 34%;
  border-radius: 4px 4px 2px 2px;
  transition: height 0.35s cubic-bezier(0.4, 0, 0.2, 1);
  min-height: 2px;
}
.bar-upload { background: linear-gradient(180deg, #60a5fa, #2563eb); }
.bar-view { background: linear-gradient(180deg, #34d399, #10b981); }
.trend-label { font-size: 11px; color: var(--text-tertiary); }
.trend-num { font-size: 10.5px; color: var(--text-secondary); font-variant-numeric: tabular-nums; white-space: nowrap; }

/* 快捷操作 */
.quick-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.quick-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  text-decoration: none;
  transition: all 0.18s ease;
}
.quick-item:hover {
  border-color: var(--border-accent);
  background: var(--accent-bg);
  transform: translateY(-2px);
  box-shadow: var(--shadow-sm);
}
.quick-icon {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  border: 1px solid transparent;
}
.quick-icon svg { width: 16px; height: 16px; }
.quick-icon.is-green { color: #34d399; background: rgba(16, 185, 129, 0.12); border-color: rgba(16, 185, 129, 0.2); }
.quick-icon.is-blue { color: #60a5fa; background: rgba(59, 130, 246, 0.12); border-color: rgba(59, 130, 246, 0.2); }
.quick-icon.is-amber { color: #fbbf24; background: rgba(245, 158, 11, 0.12); border-color: rgba(245, 158, 11, 0.2); }
.quick-icon.is-violet { color: #7dd3fc; background: rgba(14, 165, 233, 0.13); border-color: rgba(14, 165, 233, 0.22); }
.quick-icon.is-cyan { color: #67e8f9; background: rgba(6, 182, 212, 0.12); border-color: rgba(6, 182, 212, 0.2); }
.quick-icon.is-rose { color: #fda4af; background: rgba(244, 63, 94, 0.12); border-color: rgba(244, 63, 94, 0.2); }
.quick-text { display: flex; flex-direction: column; min-width: 0; }
.quick-text b { font-size: 13px; font-weight: 600; color: var(--text-primary); white-space: nowrap; }
.quick-text em {
  font-style: normal;
  font-size: 11px;
  color: var(--text-tertiary);
  margin-top: 2px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* 最近上传 */
.more-link {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  font-size: 12.5px;
  font-weight: 500;
  color: var(--accent-light);
  text-decoration: none;
  white-space: nowrap;
  padding: 4px 8px;
  border-radius: 8px;
  transition: background 0.18s ease;
}
.more-link svg { width: 13px; height: 13px; }
.more-link:hover { background: var(--accent-bg); }
.recent-empty {
  padding: 38px 0;
  text-align: center;
  color: var(--text-tertiary);
  font-size: 13px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
}
.recent-empty p { font-size: 13px; }
.empty-orb {
  width: 52px;
  height: 52px;
  border-radius: 16px;
  display: grid;
  place-items: center;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
  color: var(--text-tertiary);
}
.empty-orb svg { width: 24px; height: 24px; }
.recent-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}
.recent-item {
  position: relative;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  overflow: hidden;
  background: var(--bg-elevated);
  transition: all 0.2s ease;
}
.recent-item:hover {
  border-color: var(--border-accent);
  transform: translateY(-3px);
  box-shadow: var(--shadow-md);
}
.recent-thumb {
  display: flex;
  align-items: center;
  justify-content: center;
  aspect-ratio: 16 / 10;
  background: var(--bg-hover);
  overflow: hidden;
}
.recent-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
  transition: transform 0.35s ease;
}
.recent-item:hover .recent-thumb img { transform: scale(1.04); }
.recent-ext { font-size: 13px; font-weight: 700; color: var(--text-tertiary); letter-spacing: 0.06em; }
.recent-info { padding: 9px 11px 11px; }
.recent-name {
  font-size: 13px;
  font-weight: 500;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.recent-meta { font-size: 11px; color: var(--text-tertiary); margin-top: 3px; }
.recent-copy {
  position: absolute;
  top: 8px;
  right: 8px;
  width: 28px;
  height: 28px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(8, 10, 20, 0.62);
  backdrop-filter: blur(6px);
  color: #fff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  opacity: 0;
  transition: opacity 0.18s ease, background 0.18s ease;
}
.recent-copy svg { width: 14px; height: 14px; }
.recent-item:hover .recent-copy { opacity: 1; }
.recent-copy:hover { background: var(--accent); }

/* ===== 数据洞察 ===== */
.insight-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}
.insight-card { min-width: 0; }
.insight-empty {
  padding: 24px 0;
  text-align: center;
  font-size: 12.5px;
  color: var(--text-tertiary);
}
.format-list { display: flex; flex-direction: column; gap: 10px; padding: 4px 2px 2px; }
.format-row { display: flex; align-items: center; gap: 10px; }
.format-ext {
  width: 54px;
  flex-shrink: 0;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--text-secondary);
}
.format-bar {
  flex: 1;
  height: 7px;
  border-radius: 99px;
  background: var(--bg-hover);
  overflow: hidden;
}
.format-bar span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--grad-brand);
}
.format-count {
  width: 54px;
  flex-shrink: 0;
  text-align: right;
  font-size: 12px;
  color: var(--text-primary);
}
.format-bytes {
  width: 68px;
  flex-shrink: 0;
  text-align: right;
  font-size: 11.5px;
  color: var(--text-tertiary);
}
.rank-list { display: flex; flex-direction: column; }
.rank-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 0;
  border-bottom: 1px dashed var(--border-subtle);
  font-size: 12.5px;
}
.rank-row:last-child { border-bottom: none; }
.rank-no {
  width: 20px;
  height: 20px;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 6px;
  font-size: 11px;
  font-weight: 700;
  color: var(--accent-light);
  background: var(--accent-bg);
}
.rank-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--text-primary);
}
.rank-value { flex-shrink: 0; font-size: 12px; color: var(--text-secondary); }
.rank-value small { color: var(--text-tertiary); font-size: 11px; }
.trend30 {
  display: flex;
  align-items: flex-end;
  gap: 3px;
  height: 98px;
  padding: 4px 2px 0;
}
.trend30-col {
  flex: 1;
  min-width: 2px;
  height: 100%;
  display: flex;
  align-items: flex-end;
}
.trend30-bar {
  width: 100%;
  border-radius: 3px 3px 0 0;
  background: var(--grad-brand);
  opacity: 0.8;
  transition: opacity 0.18s ease;
}
.trend30-col:hover .trend30-bar { opacity: 1; }
.bucket-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 14px; }
.bucket-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 9px;
  border-radius: 99px;
  font-size: 11.5px;
  color: var(--text-secondary);
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
}
.bucket-chip b { font-weight: 600; color: var(--text-primary); }

@media (max-width: 1200px) {
  .stat-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .dash-cols { grid-template-columns: 1fr; }
  .insight-grid { grid-template-columns: 1fr; }
}
@media (max-width: 760px) {
  .stat-grid { grid-template-columns: 1fr; }
  .recent-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
