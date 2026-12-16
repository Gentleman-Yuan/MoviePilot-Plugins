import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { _ as _export_sfc } from './_plugin-vue_export-helper-pcqpp-6-.js';

const {resolveComponent:_resolveComponent,openBlock:_openBlock,createBlock:_createBlock,createCommentVNode:_createCommentVNode,createVNode:_createVNode,withCtx:_withCtx,createElementVNode:_createElementVNode,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,renderList:_renderList,Fragment:_Fragment,createElementBlock:_createElementBlock} = await importShared('vue');


const _hoisted_1 = { class: "d-flex align-center flex-wrap ga-3 mb-4" };
const _hoisted_2 = { class: "text-caption text-medium-emphasis" };
const _hoisted_3 = { class: "ps-5 mt-1" };
const _hoisted_4 = { class: "d-flex align-start ga-2 mb-3" };
const _hoisted_5 = { class: "d-flex align-center flex-wrap ga-2 mb-3" };
const _hoisted_6 = { class: "d-flex align-center flex-wrap ga-3" };
const _hoisted_7 = { class: "d-flex align-start ga-2 mb-3" };
const _hoisted_8 = { class: "d-flex align-center flex-wrap ga-2" };
const _hoisted_9 = { class: "text-caption text-medium-emphasis" };

const {computed,nextTick,onMounted,reactive,ref} = await importShared('vue');

// Vuetify 控件由宿主全局注册（MoviePilot-Frontend createVuetify components），
// 模板直接使用 <v-*> 标签，不再在插件内打包第二份 Vuetify（开发指南 8.2/8.3）。


const _sfc_main = {
  __name: 'SettingsPanel',
  props: {
  initialConfig: { type: Object, default: () => ({}) },
  api: { type: Object, default: () => ({}) },
  pluginId: { type: String, default: 'RaccoonAdult' },
  directSave: { type: Boolean, default: false },
  surface: { type: String, default: 'dialog' },
  initialTab: { type: String, default: 'connect' },
},
  emits: ['save', 'close', 'saved', 'open-dashboard'],
  setup(__props, { emit: __emit }) {

const props = __props;
const emit = __emit;

const base = computed(() => `plugin/${props.pluginId || 'RaccoonAdult'}`);
const version = ref('0.2.5');
const form = reactive({
  enabled: false,
  url: '',
  token: '',
  interval: 5,
  limit: 5,
  bindings: [],
});
const directories = ref([]);
const pick = ref('');
const loading = ref(false);
const saving = ref(false);
const checking = ref(false);
const showToken = ref(false);
const notice = ref('');
const failures = ref([]);
const checkResult = ref(null);
const loadedSnapshot = ref('');
const panelEl = ref(null);

function unwrap(response) {
  if (response && response.success !== undefined && Object.prototype.hasOwnProperty.call(response, 'data')) return response.data
  return response?.data ?? response
}
function errText(e) {
  const d = e?.response?.data || {};
  return typeof (d.detail || d.message) === 'string' ? (d.detail || d.message) : (e?.message || '请求失败')
}
function newId() {
  return 'b-' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6)
}
function asInt(value, fallback) {
  const n = Number(value);
  return Number.isFinite(n) ? Math.round(n) : fallback
}
function rowsFrom(source) {
  return (Array.isArray(source) ? source : []).map(row => ({
    id: row.id || newId(),
    name: row.name || '',
    download_root: row.download_root || '',
    library_root: row.library_root || '',
    media_profile: row.media_profile === 'emby' ? 'emby' : 'feiniu',
    enabled: row.enabled !== false,
  }))
}
function apply(value) {
  const c = value || {};
  form.enabled = Boolean(c.enabled);
  form.url = c.metatube_url || '';
  form.token = c.metatube_token || '';
  form.interval = asInt(c.scan_interval ?? 5, 5);
  form.limit = asInt(c.run_limit ?? 5, 5);
  form.bindings = rowsFrom(c.bindings);
  directories.value = Array.isArray(c.directories) ? c.directories : [];
  if (c.version) version.value = String(c.version);
  loadedSnapshot.value = signature();
}
function collectModel() {
  return {
    enabled: Boolean(form.enabled),
    metatube_url: (form.url || '').trim(),
    metatube_token: (form.token || '').trim(),
    bindings: rowsFrom(form.bindings).map(row => ({
      ...row,
      name: row.name.trim(),
      download_root: row.download_root.trim(),
      library_root: row.library_root.trim(),
    })),
    scan_interval: Number(form.interval),
    run_limit: Number(form.limit),
    media_profile: 'feiniu',
  }
}
function signature() {
  return JSON.stringify(collectModel())
}
const dirty = computed(() => loadedSnapshot.value !== '' && signature() !== loadedSnapshot.value);
const enabledBindings = computed(() => form.bindings.filter(row => row.enabled && row.name.trim() && row.download_root.trim() && row.library_root.trim()).length);
const intervalText = computed(() => {
  const n = Number(form.interval);
  if (!Number.isInteger(n) || n < 3 || n > 3600) return `${form.interval || '—'} 秒`
  if (n < 60) return `${n} 秒`
  if (n % 60 === 0) return `${n / 60} 分钟`
  return `${Math.floor(n / 60)} 分 ${n % 60} 秒`
});
const summary = computed(() => `${enabledBindings.value} 条启用绑定（共 ${form.bindings.length} 条）· 每 ${intervalText.value}巡检一次`);

function clearFeedback() {
  notice.value = '';
  failures.value = [];
  checkResult.value = null;
}
function onEdit() {
  clearFeedback();
}
function urlProblem(raw) {
  if (!raw) return '请填写 MetaTube 服务地址，例如 http://192.168.5.120:18080。'
  if (/[\s?#\\]/.test(raw)) return 'MetaTube 地址只填写服务根地址（http/https，可带 /v1），不要包含账号、查询参数或其他路径。'
  try {
    const parsed = new URL(raw);
    if (!['http:', 'https:'].includes(parsed.protocol) || parsed.username || parsed.password || parsed.search || parsed.hash) {
      return 'MetaTube 地址只填写服务根地址（http/https，可带 /v1），不要包含账号、查询参数或其他路径。'
    }
    const path = parsed.pathname.replace(/\/+$/, '');
    if (path && path !== '/v1') return 'MetaTube 地址只填写服务根地址（可带 /v1），不要包含其他路径。'
  } catch (_) {
    return 'MetaTube 地址格式不正确，例如：http://192.168.5.120:18080。'
  }
  return ''
}
function isAbsolutePath(value) {
  return value.startsWith('/') || /^[A-Za-z]:[\\/]/.test(value)
}
function pathsOverlap(a, b) {
  const x = a.replace(/\\/g, '/').replace(/\/+$/, '') || (a.startsWith('/') ? '/' : a);
  const y = b.replace(/\\/g, '/').replace(/\/+$/, '') || (b.startsWith('/') ? '/' : b);
  if (x === '/' || y === '/') return true
  return x === y || x.startsWith(y + '/') || y.startsWith(x + '/')
}
function collectProblems(requireReady) {
  const model = collectModel();
  const problems = [];
  if (requireReady && !model.enabled) problems.push('插件当前未启用。');
  if (model.metatube_url) {
    const problem = urlProblem(model.metatube_url);
    if (problem) problems.push(problem);
  } else if (requireReady || model.enabled) {
    problems.push('请填写 MetaTube 服务地址。');
  }
  if (!Number.isInteger(model.scan_interval) || model.scan_interval < 3 || model.scan_interval > 3600) {
    problems.push('自动巡检间隔须为 3–3600 秒的整数。');
  }
  if (!Number.isInteger(model.run_limit) || model.run_limit < 1 || model.run_limit > 50) {
    problems.push('每轮最多处理须为 1–50 条的整数。');
  }
  model.bindings.forEach((row, index) => {
    const no = `绑定 ${index + 1}`;
    if (!row.name) problems.push(`${no} 缺少名称。`);
    if (!row.download_root) problems.push(`${no} 缺少下载目录。`);
    else if (!isAbsolutePath(row.download_root)) problems.push(`${no} 的下载目录须为绝对路径。`);
    if (!row.library_root) problems.push(`${no} 缺少媒体库根目录。`);
    else if (!isAbsolutePath(row.library_root)) problems.push(`${no} 的媒体库根目录须为绝对路径。`);
    if (row.download_root && row.library_root && isAbsolutePath(row.download_root) && isAbsolutePath(row.library_root)
      && pathsOverlap(row.download_root, row.library_root)) {
      problems.push(`${no} 的下载目录与媒体库目录不能相同或相互包含。`);
    }
  });
  if (requireReady && !model.bindings.some(row => row.enabled)) {
    problems.push('至少需要一条启用的目录绑定。');
  }
  return problems
}
function addBlank() {
  onEdit();
  form.bindings.push({
    id: newId(), name: '', download_root: '', library_root: '',
    media_profile: 'feiniu', enabled: true,
  });
  nextTick(() => {
    const rows = panelEl.value?.querySelectorAll('.ra-binding-row') || [];
    const input = rows[rows.length - 1]?.querySelector('input');
    if (input) input.focus();
  });
}
function addFromDirectory() {
  const d = directories.value.find(item => item.key === pick.value);
  if (!d) return
  onEdit();
  form.bindings.push({
    id: newId(), name: d.name || '', download_root: d.download_path || '',
    library_root: d.library_path || '', media_profile: 'feiniu', enabled: true,
  });
  pick.value = '';
}
function removeBinding(index) {
  onEdit();
  form.bindings.splice(index, 1);
}
function directoryLabel(d) {
  return `${d.name || d.download_path} · ${d.download_path} → ${d.library_path}`
}
const directoryItems = computed(() => directories.value.map(d => ({ title: directoryLabel(d), value: d.key })));
const profileItems = [
  { title: '飞牛影视（feiniu）', value: 'feiniu' },
  { title: 'Emby（emby）', value: 'emby' },
];
async function load(quiet = false) {
  if (!quiet) loading.value = true;
  try {
    const data = unwrap(await props.api.get(`${base.value}/settings`));
    if (data && typeof data === 'object') apply(data);
    else apply(props.initialConfig);
    return true
  } catch (e) {
    if (!loadedSnapshot.value) apply(props.initialConfig);
    failures.value = ['读取已保存配置失败：' + errText(e)];
    return false
  } finally {
    loading.value = false;
  }
}
async function save() {
  if (saving.value || loading.value) return
  clearFeedback();
  const model = collectModel();
  const problems = collectProblems(Boolean(model.enabled));
  if (problems.length) {
    failures.value = [...new Set(problems)];
    return
  }
  saving.value = true;
  try {
    if (!props.directSave) {
      emit('save', model);
      return
    }
    const res = unwrap(await props.api.put(base.value, model));
    if (res && res.success === false) throw new Error(res.message || res.detail || 'MoviePilot 拒绝了这次保存')
    const ok = await load(true);
    if (ok) {
      notice.value = model.enabled
        ? `设置已保存。插件将每 ${intervalText.value}巡检一次。`
        : '设置已保存。插件当前处于停用状态，启用后才会开始巡检。';
      emit('saved', model);
    }
  } catch (e) {
    failures.value = ['保存失败：' + errText(e)];
  } finally {
    saving.value = false;
  }
}
async function runCheck() {
  if (checking.value || loading.value) return
  checking.value = true;
  clearFeedback();
  try {
    const problems = collectProblems(true);
    if (problems.length) {
      checkResult.value = { state: 'err', title: `发现 ${problems.length} 个需要处理的问题`, lines: [...new Set(problems)] };
      return
    }
    if (dirty.value) {
      checkResult.value = { state: 'warn', title: '表单填写完整，修改尚未保存', lines: ['请先点击「保存设置」，再检测已经生效的运行配置。'] };
      return
    }
    const raw = await props.api.get(`${base.value}/self_check`);
    // self_check 的顶层同时带有 success 和引擎快照 data；顶层才是自检结论。
    const data = (raw && raw.success !== undefined ? raw : unwrap(raw)) || {};
    const backendProblems = Array.isArray(data.problems) ? data.problems : [];
    if (data.healthy && !backendProblems.length) {
      checkResult.value = {
        state: 'ok', title: '配置检测通过',
        lines: [`已保存的配置可以巡检 · v${data.version || version.value} · 每 ${intervalText.value}巡检一次`],
      };
    } else {
      checkResult.value = {
        state: 'err', title: '已保存配置发现需要处理的问题',
        lines: backendProblems.length ? backendProblems : ['配置尚未满足运行条件。'],
      };
    }
  } catch (e) {
    checkResult.value = { state: 'err', title: '检测请求失败', lines: [errText(e)] };
  } finally {
    checking.value = false;
  }
}
onMounted(load);

return (_ctx, _cache) => {
  const _component_v_progress_linear = _resolveComponent("v-progress-linear");
  const _component_v_icon = _resolveComponent("v-icon");
  const _component_v_avatar = _resolveComponent("v-avatar");
  const _component_v_alert = _resolveComponent("v-alert");
  const _component_v_switch = _resolveComponent("v-switch");
  const _component_v_text_field = _resolveComponent("v-text-field");
  const _component_v_col = _resolveComponent("v-col");
  const _component_v_row = _resolveComponent("v-row");
  const _component_v_divider = _resolveComponent("v-divider");
  const _component_v_select = _resolveComponent("v-select");
  const _component_v_btn = _resolveComponent("v-btn");
  const _component_v_chip = _resolveComponent("v-chip");
  const _component_v_spacer = _resolveComponent("v-spacer");
  const _component_v_card_text = _resolveComponent("v-card-text");
  const _component_v_card = _resolveComponent("v-card");
  const _component_v_sheet = _resolveComponent("v-sheet");

  return (_openBlock(), _createElementBlock("div", {
    ref_key: "panelEl",
    ref: panelEl,
    class: "ra-settings"
  }, [
    _createVNode(_component_v_sheet, { color: "transparent" }, {
      default: _withCtx(() => [
        (loading.value)
          ? (_openBlock(), _createBlock(_component_v_progress_linear, {
              key: 0,
              color: "primary",
              indeterminate: "",
              rounded: "",
              class: "mb-3"
            }))
          : _createCommentVNode("", true),
        _createElementVNode("div", _hoisted_1, [
          _createVNode(_component_v_avatar, {
            color: "primary",
            variant: "tonal",
            rounded: "lg",
            size: "44"
          }, {
            default: _withCtx(() => [
              _createVNode(_component_v_icon, {
                icon: "mdi-movie-open-cog",
                size: "26"
              })
            ]),
            _: 1
          }),
          _createElementVNode("div", null, [
            _cache[8] || (_cache[8] = _createElementVNode("div", { class: "text-h6 font-weight-bold" }, "浣熊成人刮削", -1)),
            _createElementVNode("div", _hoisted_2, "MetaTube 配置 · v" + _toDisplayString(version.value), 1)
          ])
        ]),
        (notice.value)
          ? (_openBlock(), _createBlock(_component_v_alert, {
              key: 1,
              type: "success",
              variant: "tonal",
              density: "compact",
              closable: "",
              class: "mb-4",
              "onClick:close": _cache[0] || (_cache[0] = $event => (notice.value = ''))
            }, {
              default: _withCtx(() => [
                _createTextVNode(_toDisplayString(notice.value), 1)
              ]),
              _: 1
            }))
          : _createCommentVNode("", true),
        (failures.value.length)
          ? (_openBlock(), _createBlock(_component_v_alert, {
              key: 2,
              type: "error",
              variant: "tonal",
              density: "compact",
              class: "mb-4"
            }, {
              default: _withCtx(() => [
                _cache[9] || (_cache[9] = _createElementVNode("div", { class: "font-weight-medium" }, "请先处理以下问题", -1)),
                _createElementVNode("ul", _hoisted_3, [
                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(failures.value, (item, i) => {
                    return (_openBlock(), _createElementBlock("li", { key: i }, _toDisplayString(item), 1))
                  }), 128))
                ])
              ]),
              _: 1
            }))
          : _createCommentVNode("", true),
        _createVNode(_component_v_switch, {
          modelValue: form.enabled,
          "onUpdate:modelValue": [
            _cache[1] || (_cache[1] = $event => ((form.enabled) = $event)),
            onEdit
          ],
          color: "primary",
          inset: "",
          label: "启用浣熊成人刮削",
          messages: form.enabled ? '已启用：保存后按间隔自动巡检下载目录。' : '已停用：保存后不会开始新的自动巡检。'
        }, null, 8, ["modelValue", "messages"]),
        _createVNode(_component_v_row, {
          dense: "",
          class: "mt-1"
        }, {
          default: _withCtx(() => [
            _createVNode(_component_v_col, {
              cols: "12",
              md: "6"
            }, {
              default: _withCtx(() => [
                _createVNode(_component_v_text_field, {
                  modelValue: form.url,
                  "onUpdate:modelValue": [
                    _cache[2] || (_cache[2] = $event => ((form.url) = $event)),
                    onEdit
                  ],
                  label: "MetaTube 服务地址",
                  variant: "outlined",
                  density: "comfortable",
                  color: "primary",
                  "prepend-inner-icon": "mdi-server-network",
                  placeholder: "http://192.168.5.120:18080",
                  hint: "只填写 http/https 服务根地址，可带 /v1",
                  "persistent-hint": "",
                  spellcheck: "false",
                  autocomplete: "off"
                }, null, 8, ["modelValue"])
              ]),
              _: 1
            }),
            _createVNode(_component_v_col, {
              cols: "12",
              md: "6"
            }, {
              default: _withCtx(() => [
                _createVNode(_component_v_text_field, {
                  modelValue: form.token,
                  "onUpdate:modelValue": [
                    _cache[3] || (_cache[3] = $event => ((form.token) = $event)),
                    onEdit
                  ],
                  label: "MetaTube 访问令牌（可留空）",
                  variant: "outlined",
                  density: "comfortable",
                  color: "primary",
                  "prepend-inner-icon": "mdi-key-outline",
                  type: showToken.value ? 'text' : 'password',
                  "append-inner-icon": showToken.value ? 'mdi-eye-off-outline' : 'mdi-eye-outline',
                  placeholder: "填写 MetaTube 设置里的 Token",
                  hint: "令牌不会显示在日志或状态页面中",
                  "persistent-hint": "",
                  autocomplete: "new-password",
                  spellcheck: "false",
                  "onClick:appendInner": _cache[4] || (_cache[4] = $event => (showToken.value = !showToken.value))
                }, null, 8, ["modelValue", "type", "append-inner-icon"])
              ]),
              _: 1
            })
          ]),
          _: 1
        }),
        _createVNode(_component_v_divider, { class: "my-4" }),
        _createElementVNode("div", _hoisted_4, [
          _createVNode(_component_v_icon, {
            color: "primary",
            icon: "mdi-folder-link-outline",
            class: "mt-1"
          }),
          _cache[10] || (_cache[10] = _createElementVNode("div", null, [
            _createElementVNode("div", { class: "text-subtitle-1 font-weight-bold" }, "目录绑定"),
            _createElementVNode("div", { class: "text-caption text-medium-emphasis" }, "下载目录只读，成品通过硬链接进入媒体库。")
          ], -1))
        ]),
        (directories.value.length)
          ? (_openBlock(), _createBlock(_component_v_row, {
              key: 3,
              dense: "",
              align: "center",
              class: "mb-2"
            }, {
              default: _withCtx(() => [
                _createVNode(_component_v_col, {
                  cols: "12",
                  sm: "8"
                }, {
                  default: _withCtx(() => [
                    _createVNode(_component_v_select, {
                      modelValue: pick.value,
                      "onUpdate:modelValue": [
                        _cache[5] || (_cache[5] = $event => ((pick).value = $event)),
                        onEdit
                      ],
                      items: directoryItems.value,
                      "item-title": "title",
                      "item-value": "value",
                      label: "从 MoviePilot 已配置目录选择",
                      variant: "outlined",
                      density: "comfortable",
                      color: "primary",
                      "prepend-inner-icon": "mdi-folder-search-outline",
                      "hide-details": ""
                    }, null, 8, ["modelValue", "items"])
                  ]),
                  _: 1
                }),
                _createVNode(_component_v_col, {
                  cols: "12",
                  sm: "4"
                }, {
                  default: _withCtx(() => [
                    _createVNode(_component_v_btn, {
                      color: "primary",
                      variant: "tonal",
                      block: "",
                      height: "48",
                      "prepend-icon": "mdi-plus",
                      disabled: !pick.value,
                      onClick: addFromDirectory
                    }, {
                      default: _withCtx(() => [...(_cache[11] || (_cache[11] = [
                        _createTextVNode("添加此目录", -1)
                      ]))]),
                      _: 1
                    }, 8, ["disabled"])
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }))
          : _createCommentVNode("", true),
        (!form.bindings.length)
          ? (_openBlock(), _createBlock(_component_v_alert, {
              key: 4,
              type: "info",
              variant: "tonal",
              density: "compact",
              class: "mb-3"
            }, {
              default: _withCtx(() => [...(_cache[12] || (_cache[12] = [
                _createTextVNode(" 还没有目录绑定。可以从 MoviePilot 已配置目录添加，或手动填写绝对路径。 ", -1)
              ]))]),
              _: 1
            }))
          : _createCommentVNode("", true),
        (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(form.bindings, (row, index) => {
          return (_openBlock(), _createBlock(_component_v_card, {
            key: row.id,
            variant: "tonal",
            rounded: "lg",
            class: "ra-binding-row mb-3"
          }, {
            default: _withCtx(() => [
              _createVNode(_component_v_card_text, null, {
                default: _withCtx(() => [
                  _createElementVNode("div", _hoisted_5, [
                    _createVNode(_component_v_chip, {
                      size: "small",
                      color: "primary",
                      variant: "tonal",
                      "prepend-icon": "mdi-link-variant"
                    }, {
                      default: _withCtx(() => [
                        _createTextVNode("绑定 " + _toDisplayString(index + 1), 1)
                      ]),
                      _: 2
                    }, 1024),
                    _createVNode(_component_v_spacer),
                    _createVNode(_component_v_switch, {
                      modelValue: row.enabled,
                      "onUpdate:modelValue": [$event => ((row.enabled) = $event), onEdit],
                      color: "primary",
                      label: "启用",
                      density: "compact",
                      inset: "",
                      "hide-details": ""
                    }, null, 8, ["modelValue", "onUpdate:modelValue"]),
                    _createVNode(_component_v_btn, {
                      variant: "text",
                      color: "error",
                      size: "small",
                      "prepend-icon": "mdi-delete-outline",
                      onClick: $event => (removeBinding(index))
                    }, {
                      default: _withCtx(() => [...(_cache[13] || (_cache[13] = [
                        _createTextVNode("移除", -1)
                      ]))]),
                      _: 1
                    }, 8, ["onClick"])
                  ]),
                  _createVNode(_component_v_row, { dense: "" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_v_col, {
                        cols: "12",
                        md: "6"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_v_text_field, {
                            modelValue: row.name,
                            "onUpdate:modelValue": [$event => ((row.name) = $event), onEdit],
                            label: "名称",
                            variant: "outlined",
                            density: "comfortable",
                            color: "primary",
                            placeholder: "例如：成人无码"
                          }, null, 8, ["modelValue", "onUpdate:modelValue"])
                        ]),
                        _: 2
                      }, 1024),
                      _createVNode(_component_v_col, {
                        cols: "12",
                        md: "6"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_v_select, {
                            modelValue: row.media_profile,
                            "onUpdate:modelValue": [$event => ((row.media_profile) = $event), onEdit],
                            items: profileItems,
                            label: "输出方案",
                            variant: "outlined",
                            density: "comfortable",
                            color: "primary"
                          }, null, 8, ["modelValue", "onUpdate:modelValue"])
                        ]),
                        _: 2
                      }, 1024),
                      _createVNode(_component_v_col, { cols: "12" }, {
                        default: _withCtx(() => [
                          _createVNode(_component_v_text_field, {
                            modelValue: row.download_root,
                            "onUpdate:modelValue": [$event => ((row.download_root) = $event), onEdit],
                            label: "下载目录（保持只读）",
                            variant: "outlined",
                            density: "comfortable",
                            color: "primary",
                            "prepend-inner-icon": "mdi-download-outline",
                            placeholder: "下载目录绝对路径",
                            spellcheck: "false",
                            "persistent-hint": "",
                            hint: "只读取下载目录，不会移动或改名其中的原文件。"
                          }, null, 8, ["modelValue", "onUpdate:modelValue"])
                        ]),
                        _: 2
                      }, 1024),
                      _createVNode(_component_v_col, { cols: "12" }, {
                        default: _withCtx(() => [
                          _createVNode(_component_v_text_field, {
                            modelValue: row.library_root,
                            "onUpdate:modelValue": [$event => ((row.library_root) = $event), onEdit],
                            label: "媒体库根目录（硬链接目标）",
                            variant: "outlined",
                            density: "comfortable",
                            color: "primary",
                            "prepend-inner-icon": "mdi-library-outline",
                            placeholder: "媒体库根目录绝对路径",
                            spellcheck: "false",
                            "persistent-hint": "",
                            hint: "成品通过硬链接落入媒体库，两个目录不能相同或相互包含。"
                          }, null, 8, ["modelValue", "onUpdate:modelValue"])
                        ]),
                        _: 2
                      }, 1024)
                    ]),
                    _: 2
                  }, 1024)
                ]),
                _: 2
              }, 1024)
            ]),
            _: 2
          }, 1024))
        }), 128)),
        _createElementVNode("div", _hoisted_6, [
          _createVNode(_component_v_btn, {
            variant: "tonal",
            color: "primary",
            "prepend-icon": "mdi-plus",
            onClick: addBlank
          }, {
            default: _withCtx(() => [...(_cache[14] || (_cache[14] = [
              _createTextVNode("手动添加绑定", -1)
            ]))]),
            _: 1
          }),
          _cache[15] || (_cache[15] = _createElementVNode("span", { class: "text-caption text-medium-emphasis" }, "两个目录须为真实绝对路径，且互不重叠。", -1))
        ]),
        _createVNode(_component_v_divider, { class: "my-4" }),
        _createElementVNode("div", _hoisted_7, [
          _createVNode(_component_v_icon, {
            color: "primary",
            icon: "mdi-timer-cog-outline",
            class: "mt-1"
          }),
          _cache[16] || (_cache[16] = _createElementVNode("div", null, [
            _createElementVNode("div", { class: "text-subtitle-1 font-weight-bold" }, "巡检与入库"),
            _createElementVNode("div", { class: "text-caption text-medium-emphasis" }, "启用且配置完整后，后台定时任务按间隔自动巡检。")
          ], -1))
        ]),
        _createVNode(_component_v_row, { dense: "" }, {
          default: _withCtx(() => [
            _createVNode(_component_v_col, {
              cols: "12",
              sm: "6"
            }, {
              default: _withCtx(() => [
                _createVNode(_component_v_text_field, {
                  modelValue: form.interval,
                  "onUpdate:modelValue": [
                    _cache[6] || (_cache[6] = $event => ((form.interval) = $event)),
                    onEdit
                  ],
                  modelModifiers: { number: true },
                  type: "number",
                  min: "3",
                  max: "3600",
                  step: "1",
                  label: "自动巡检间隔",
                  suffix: "秒",
                  variant: "outlined",
                  density: "comfortable",
                  color: "primary",
                  "prepend-inner-icon": "mdi-timer-outline",
                  hint: "3–3600 秒的整数",
                  "persistent-hint": ""
                }, null, 8, ["modelValue"])
              ]),
              _: 1
            }),
            _createVNode(_component_v_col, {
              cols: "12",
              sm: "6"
            }, {
              default: _withCtx(() => [
                _createVNode(_component_v_text_field, {
                  modelValue: form.limit,
                  "onUpdate:modelValue": [
                    _cache[7] || (_cache[7] = $event => ((form.limit) = $event)),
                    onEdit
                  ],
                  modelModifiers: { number: true },
                  type: "number",
                  min: "1",
                  max: "50",
                  step: "1",
                  label: "每轮最多处理",
                  suffix: "条",
                  variant: "outlined",
                  density: "comfortable",
                  color: "primary",
                  "prepend-inner-icon": "mdi-format-list-numbered",
                  hint: "1–50 条的整数",
                  "persistent-hint": ""
                }, null, 8, ["modelValue"])
              ]),
              _: 1
            })
          ]),
          _: 1
        }),
        (checkResult.value)
          ? (_openBlock(), _createBlock(_component_v_alert, {
              key: 5,
              type: checkResult.value.state === 'ok' ? 'success' : checkResult.value.state === 'warn' ? 'warning' : 'error',
              variant: "tonal",
              density: "compact",
              class: "mt-4",
              title: checkResult.value.title
            }, {
              default: _withCtx(() => [
                (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(checkResult.value.lines, (line, i) => {
                  return (_openBlock(), _createElementBlock("div", {
                    key: i,
                    class: "text-body-2"
                  }, _toDisplayString(line), 1))
                }), 128))
              ]),
              _: 1
            }, 8, ["type", "title"]))
          : _createCommentVNode("", true),
        _createVNode(_component_v_divider, { class: "my-4" }),
        _createElementVNode("div", _hoisted_8, [
          _createVNode(_component_v_icon, {
            size: "small",
            color: "medium-emphasis",
            icon: "mdi-information-outline"
          }),
          _createElementVNode("span", _hoisted_9, _toDisplayString(loading.value ? '正在读取配置…' : summary.value), 1),
          _createVNode(_component_v_spacer),
          _createVNode(_component_v_btn, {
            variant: "tonal",
            "prepend-icon": "mdi-shield-check",
            loading: checking.value,
            disabled: checking.value || loading.value,
            onClick: runCheck
          }, {
            default: _withCtx(() => [...(_cache[17] || (_cache[17] = [
              _createTextVNode("检测配置", -1)
            ]))]),
            _: 1
          }, 8, ["loading", "disabled"]),
          _createVNode(_component_v_btn, {
            color: "primary",
            "prepend-icon": "mdi-content-save",
            loading: saving.value,
            disabled: saving.value || loading.value,
            onClick: save
          }, {
            default: _withCtx(() => [...(_cache[18] || (_cache[18] = [
              _createTextVNode("保存设置", -1)
            ]))]),
            _: 1
          }, 8, ["loading", "disabled"])
        ])
      ]),
      _: 1
    })
  ], 512))
}
}

};
const SettingsPanel = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-9fbc7630"]]);

export { SettingsPanel as S };
