<template>
  <div class="app-backdrop" aria-hidden="true">
    <span class="app-orb orb-1"></span>
    <span class="app-orb orb-2"></span>
    <span class="app-orb orb-3"></span>
    <span class="app-grid"></span>
    <span class="app-noise"></span>
  </div>
  <el-config-provider :locale="zhCn">
    <router-view v-if="!setupRequired" />
    <DesktopSetup
      v-if="isDesktopEnv && (setupRequired || desktopUi.setupOpen)"
      :required="setupRequired"
      @close="desktopUi.closeSetup()"
    />
    <UpdateDialog v-if="isDesktopEnv" />
  </el-config-provider>
</template>

<script setup>
import { computed, onMounted } from 'vue'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import { applyTheme, getInitialTheme } from './utils/theme'
import { isDesktop, getServerUrl, desktopUi } from './utils/desktop'
import DesktopSetup from './components/DesktopSetup.vue'
import UpdateDialog from './components/UpdateDialog.vue'

const isDesktopEnv = isDesktop()
const setupRequired = computed(() => isDesktopEnv && !getServerUrl())

onMounted(() => {
  applyTheme(getInitialTheme())
})
</script>
