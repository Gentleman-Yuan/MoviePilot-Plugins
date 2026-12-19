import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { S as SettingsPanel } from './SettingsPanel-DqBGkpbx.js';
import { _ as _export_sfc } from './_plugin-vue_export-helper-pcqpp-6-.js';

const {createVNode:_createVNode,openBlock:_openBlock,createElementBlock:_createElementBlock} = await importShared('vue');


const _hoisted_1 = { class: "ra-gear-settings" };

const {computed} = await importShared('vue');


const _sfc_main = {
  __name: 'Config',
  props: {
  api: { type: Object, default: () => ({}) },
  pluginId: { type: String, default: 'RaccoonAdult' },
  sourcePluginId: { type: String, default: '' },
  initialConfig: { type: Object, default: () => ({}) },
},
  emits: ['close', 'layout'],
  setup(__props, { emit: __emit }) {

// 插件列表齿轮 / 菜单「设置」加载 ./Config。两个宿主入口都走面板自己的
// 直接保存：成功由面板通知宿主关闭弹窗，失败保留弹窗并展示具体原因。
const props = __props;
const emit = __emit;
const effectivePluginId = computed(() => props.pluginId || props.sourcePluginId || 'RaccoonAdult');

return (_ctx, _cache) => {
  return (_openBlock(), _createElementBlock("div", _hoisted_1, [
    _createVNode(SettingsPanel, {
      api: __props.api,
      "plugin-id": effectivePluginId.value,
      "initial-config": __props.initialConfig,
      surface: "dialog",
      "direct-save": "",
      onLayout: _cache[0] || (_cache[0] = $event => (emit('layout', $event))),
      onClose: _cache[1] || (_cache[1] = $event => (emit('close')))
    }, null, 8, ["api", "plugin-id", "initial-config"])
  ]))
}
}

};
const Config = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-ff602e7e"]]);

export { Config as default };
