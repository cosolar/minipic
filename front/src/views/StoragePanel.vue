<template>
  <div class="storage-root">
    <div class="st-tabbar" role="tablist" aria-label="存储配置导航">
      <button
        v-for="t in visibleTabs"
        :key="t.key"
        type="button"
        role="tab"
        class="st-tab"
        :class="{ active: tab === t.key }"
        :aria-selected="tab === t.key"
        @click="tab = t.key"
      >
        <span class="st-tab-icon"><el-icon><component :is="t.icon" /></el-icon></span>
        <span class="st-tab-text">
          <span class="st-tab-label">{{ t.label }}</span>
          <span class="st-tab-desc">{{ t.desc }}</span>
        </span>
      </button>
    </div>

    <div class="st-tabbody" role="tabpanel">
      <KeepAlive>
        <component :is="componentMap[tab]" :key="tab" />
      </KeepAlive>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, markRaw } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Connection, Box, Refresh, Timer } from '@element-plus/icons-vue'
import { getUser } from '../utils/auth'
import '../styles/storage-shared.css'
import StorageConfigPanel from './StorageConfigPanel.vue'
import BucketsPanel from './BucketsPanel.vue'
import SyncPanel from './SyncPanel.vue'
import SchedulePanel from './SchedulePanel.vue'

const route = useRoute()
const router = useRouter()
const isAdmin = computed(() => (getUser()?.role || '') === 'admin')

const TABS = [
  { key: 'conn', label: '存储连接', desc: 'S3 协议与凭据', icon: markRaw(Connection) },
  { key: 'buckets', label: '存储桶管理', desc: '桶配置与用量', icon: markRaw(Box) },
  { key: 'sync', label: '元数据同步', desc: '目录扫描与差异修复', icon: markRaw(Refresh), admin: true },
  { key: 'schedule', label: '定时任务', desc: '周期自动同步', icon: markRaw(Timer), admin: true },
]

const visibleTabs = computed(() => TABS.filter((t) => !t.admin || isAdmin.value))
const componentMap = markRaw({
  conn: StorageConfigPanel,
  buckets: BucketsPanel,
  sync: SyncPanel,
  schedule: SchedulePanel,
})

const validKeys = computed(() => visibleTabs.value.map((t) => t.key))
const tab = ref(validKeys.value.includes(route.query.tab) ? route.query.tab : 'conn')

watch(tab, (val) => {
  if (route.query.tab !== val) router.replace({ path: '/storage', query: { tab: val } })
})
watch(() => route.query.tab, (val) => {
  if (validKeys.value.includes(val) && val !== tab.value) tab.value = val
})
</script>

<style scoped>
.storage-root {
  height: 100%;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.st-tabbar {
  display: flex;
  align-items: stretch;
  gap: 6px;
  flex-shrink: 0;
  padding: 5px;
  border-radius: 14px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
  box-shadow: var(--shadow-sm);
  overflow-x: auto;
}

.st-tab {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 1 1 0;
  min-width: 150px;
  padding: 9px 14px;
  border: 1px solid transparent;
  border-radius: 10px;
  background: transparent;
  color: var(--text-secondary);
  font-family: inherit;
  text-align: left;
  cursor: pointer;
  transition: all var(--transition);
}
.st-tab:hover:not(.active) {
  background: var(--bg-hover);
  color: var(--text-primary);
}
.st-tab.active {
  background: var(--bg-card);
  border-color: var(--border-accent);
  color: var(--text-primary);
  box-shadow: 0 4px 14px -8px var(--accent), inset 0 1px 0 var(--surface-sheen);
}
.st-tab.active::after {
  content: '';
  position: absolute;
  left: 16px;
  right: 16px;
  bottom: -1px;
  height: 2px;
  border-radius: 2px;
  background: var(--grad-brand);
}

.st-tab-icon {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  color: var(--text-tertiary);
  font-size: 16px;
  transition: all var(--transition);
}
.st-tab:hover:not(.active) .st-tab-icon { color: var(--accent); }
.st-tab.active .st-tab-icon {
  background: var(--grad-brand);
  border-color: transparent;
  color: #fff;
  box-shadow: 0 6px 14px -8px var(--accent);
}

.st-tab-text { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.st-tab-label { font-size: 13px; font-weight: 700; white-space: nowrap; }
.st-tab-desc { font-size: 10.5px; color: var(--text-tertiary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.st-tab.active .st-tab-desc { color: var(--accent); opacity: 0.85; }

.st-tabbody {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 0;
}
/* 子面板自带的整页内边距在标签页内去掉，避免双重留白 */
.st-tabbody :deep(.settings-panel) { padding: 0; max-width: none; }

@media (max-width: 760px) {
  .storage-root { height: auto; min-height: calc(100vh - 120px); }
  .st-tab { min-width: 130px; padding: 8px 10px; }
  .st-tab-desc { display: none; }
}
</style>
