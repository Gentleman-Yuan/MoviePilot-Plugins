<script setup>
// MoviePilot 点击插件卡片时固定加载 ./Page。这里只承载插件配置；
// 刮削记录、成功/失败状态和重新匹配位于左侧栏整页 ./AppPage。
// 卡片弹窗与菜单「设置」加载的 ./Config 都由面板直接保存并回读；
// 保存成功后主动请求宿主关闭弹窗，失败则由面板弹出原因。
import { computed } from 'vue'
import SettingsPanel from './SettingsPanel.vue'

const props = defineProps({
  api: { type: Object, default: () => ({}) },
  pluginId: { type: String, default: 'RaccoonAdult' },
  sourcePluginId: { type: String, default: '' },
  initialConfig: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['save', 'close', 'saved', 'layout'])
const effectivePluginId = computed(() => props.pluginId || props.sourcePluginId || 'RaccoonAdult')
</script>

<template>
  <div class="ra-card-settings">
    <SettingsPanel
      :api="api"
      :plugin-id="effectivePluginId"
      :initial-config="initialConfig"
      surface="dialog"
      direct-save
      @saved="emit('saved', $event)"
      @layout="emit('layout', $event)"
      @close="emit('close')"
    />
  </div>
</template>

<style scoped>
.ra-card-settings{min-width:0}
</style>
