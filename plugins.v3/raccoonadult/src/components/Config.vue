<script setup>
// 插件列表齿轮 / 菜单「设置」加载 ./Config。两个宿主入口都走面板自己的
// 直接保存：成功由面板通知宿主关闭弹窗，失败保留弹窗并展示具体原因。
import { computed } from 'vue'
import SettingsPanel from './SettingsPanel.vue'

const props = defineProps({
  api: { type: Object, default: () => ({}) },
  pluginId: { type: String, default: 'RaccoonAdult' },
  sourcePluginId: { type: String, default: '' },
  initialConfig: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['close', 'layout'])
const effectivePluginId = computed(() => props.pluginId || props.sourcePluginId || 'RaccoonAdult')
</script>

<template>
  <div class="ra-gear-settings">
    <SettingsPanel
      :api="api"
      :plugin-id="effectivePluginId"
      :initial-config="initialConfig"
      surface="dialog"
      direct-save
      @layout="emit('layout', $event)"
      @close="emit('close')"
    />
  </div>
</template>

<style scoped>
.ra-gear-settings{min-width:0}
</style>
