import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { S as SettingsPanel } from './SettingsPanel-BJ7XFQ0i.js';
import { _ as _export_sfc } from './_plugin-vue_export-helper-pcqpp-6-.js';

const {createVNode:_createVNode,openBlock:_openBlock,createElementBlock:_createElementBlock} = await importShared('vue');


const _hoisted_1 = { class: "ra-card-settings" };

const {computed} = await importShared('vue');


const _sfc_main = {
  __name: 'Page',
  props: {
  api: { type: Object, default: () => ({}) },
  pluginId: { type: String, default: 'RaccoonAdult' },
  sourcePluginId: { type: String, default: '' },
  initialConfig: { type: Object, default: () => ({}) },
},
  emits: ['save', 'close', 'saved', 'layout'],
  setup(__props, { emit: __emit }) {

// MoviePilot 点击插件卡片时固定加载 ./Page。这里只承载插件配置；
// 刮削记录、成功/失败状态和重新匹配位于左侧栏整页 ./AppPage。
// 卡片弹窗没有宿主配置表单的 save 转发，因此由面板直接保存并回读；
// 菜单「设置」加载的 ./Config 仍由 MoviePilot 宿主负责保存。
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
      onSave: _cache[0] || (_cache[0] = $event => (emit('save', $event))),
      onSaved: _cache[1] || (_cache[1] = $event => (emit('saved', $event))),
      onLayout: _cache[2] || (_cache[2] = $event => (emit('layout', $event))),
      onClose: _cache[3] || (_cache[3] = $event => (emit('close')))
    }, null, 8, ["api", "plugin-id", "initial-config"])
  ]))
}
}

};
const Page = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-96da2df0"]]);

export { Page as default };
