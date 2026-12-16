<script setup>
// 插件列表齿轮 / 菜单「设置」加载 ./Config：保存由 MoviePilot 宿主完成；
// 与卡片入口复用同一个紧凑的配置面板。
import { computed } from 'vue'
import SettingsPanel from './SettingsPanel.vue'

const props = defineProps({
  api: { type: Object, default: () => ({}) },
  pluginId: { type: String, default: 'RaccoonAdult' },
  sourcePluginId: { type: String, default: '' },
  initialConfig: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['save', 'close', 'layout'])
const effectivePluginId = computed(() => props.pluginId || props.sourcePluginId || 'RaccoonAdult')
function forwardSave(model) { emit('save', model) }
</script>

<template>
  <div class="ra-gear-settings">
    <SettingsPanel :api="api" :plugin-id="effectivePluginId" :initial-config="initialConfig" surface="dialog" @layout="emit('layout', $event)" @save="forwardSave" />
  </div>
</template>

<style scoped>
.ra-gear-settings{min-width:0}
</style>
