<script setup>
// 左侧「浣熊刮削」入口：整页刮削记录、成功/失败状态与重新匹配。
import ScrapeDashboard from './ScrapeDashboard.vue'

defineProps({
  api: { type: Object, default: () => ({}) },
  pluginId: { type: String, default: '' },
  sourcePluginId: { type: String, default: '' },
})
</script>

<template>
  <ScrapeDashboard :api="api" :plugin-id="pluginId || sourcePluginId || 'RaccoonAdult'" />
</template>
