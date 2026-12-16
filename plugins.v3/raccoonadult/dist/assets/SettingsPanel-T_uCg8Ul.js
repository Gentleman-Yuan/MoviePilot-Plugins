import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { _ as _export_sfc } from './_plugin-vue_export-helper-pcqpp-6-.js';

const {resolveComponent:_resolveComponent,openBlock:_openBlock,createBlock:_createBlock,createCommentVNode:_createCommentVNode,createVNode:_createVNode,withCtx:_withCtx,createElementVNode:_createElementVNode,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,renderList:_renderList,Fragment:_Fragment,createElementBlock:_createElementBlock} = await importShared('vue');


const _hoisted_1 = { class: "ra-head" };
const _hoisted_2 = { class: "ra-head-text" };
const _hoisted_3 = { class: "ra-subtitle text-caption text-medium-emphasis" };
const _hoisted_4 = { class: "ps-5 mt-1" };
const _hoisted_5 = { class: "ra-two-col" };
const _hoisted_6 = { class: "ra-section-title" };
const _hoisted_7 = { class: "ra-feature-grid" };
const _hoisted_8 = { class: "ra-feature-row" };
const _hoisted_9 = { class: "ra-feature-row" };
const _hoisted_10 = {
  key: 3,
  class: "ra-stack-field"
};
const _hoisted_11 = { class: "ra-feature-grid ra-feature-single" };
const _hoisted_12 = { class: "ra-feature-row" };
const _hoisted_13 = {
  key: 4,
  class: "ra-stack-field"
};
const _hoisted_14 = { class: "ra-stack-field ra-translation-block" };
const _hoisted_15 = { class: "ra-two-col ra-two-col-tight" };
const _hoisted_16 = {
  key: 0,
  class: "ra-hint text-caption text-medium-emphasis ra-hint-tight"
};
const _hoisted_17 = {
  key: 1,
  class: "ra-two-col ra-two-col-tight ra-field-row"
};
const _hoisted_18 = {
  key: 2,
  class: "ra-two-col ra-two-col-tight ra-field-row"
};
const _hoisted_19 = {
  key: 3,
  class: "ra-two-col ra-two-col-tight ra-field-row"
};
const _hoisted_20 = {
  key: 4,
  class: "ra-two-col ra-two-col-tight ra-field-row"
};
const _hoisted_21 = { class: "ra-section-title" };
const _hoisted_22 = { class: "ra-actions-row" };
const _hoisted_23 = { class: "ra-bind-fields" };
const _hoisted_24 = { class: "ra-bind-foot" };
const _hoisted_25 = { class: "ra-two-col" };
const _hoisted_26 = { class: "ra-foot" };
const _hoisted_27 = { class: "ra-summary text-body-2 text-medium-emphasis" };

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
  emits: ['save', 'close', 'saved', 'open-dashboard', 'layout'],
  setup(__props, { emit: __emit }) {

const props = __props;
const emit = __emit;

const base = computed(() => `plugin/${props.pluginId || 'RaccoonAdult'}`);
const version = ref('0.2.28');
const featureDefaults = {
  enable_ratings: false,
  enable_badges: false,
  badge_url: 'zimu.png',
  enable_template: false,
  name_template: '{number} {title}',
  tagline_template: '配信開始日 {date}',
  translation_mode: 'disabled',
  translation_engine: 'googlefree',
  translation_baidu_app_id: '',
  translation_baidu_app_key: '',
  translation_google_api_key: '',
  translation_google_api_url: '',
  translation_deepl_api_key: '',
  translation_deepl_api_url: '',
  translation_openai_api_key: '',
  translation_openai_api_url: '',
  translation_openai_model: '',
};
const form = reactive({
  enabled: false,
  url: '',
  token: '',
  interval: 5,
  limit: 5,
  bindings: [],
  ...featureDefaults,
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
  form.enable_ratings = Boolean(c.enable_ratings);
  form.enable_badges = Boolean(c.enable_badges);
  form.badge_url = c.badge_url || featureDefaults.badge_url;
  form.enable_template = Boolean(c.enable_template);
  form.name_template = c.name_template || featureDefaults.name_template;
  form.tagline_template = c.tagline_template || featureDefaults.tagline_template;
  form.translation_mode = c.translation_mode || featureDefaults.translation_mode;
  form.translation_engine = c.translation_engine || featureDefaults.translation_engine;
  for (const key of [
    'translation_baidu_app_id', 'translation_baidu_app_key',
    'translation_google_api_key', 'translation_google_api_url',
    'translation_deepl_api_key', 'translation_deepl_api_url',
    'translation_openai_api_key', 'translation_openai_api_url',
    'translation_openai_model',
  ]) form[key] = c[key] ?? featureDefaults[key];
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
    enable_ratings: Boolean(form.enable_ratings),
    enable_badges: Boolean(form.enable_badges),
    badge_url: (form.badge_url || '').trim(),
    enable_template: Boolean(form.enable_template),
    name_template: (form.name_template || '').trim(),
    tagline_template: (form.tagline_template || '').trim(),
    translation_mode: form.translation_mode,
    translation_engine: form.translation_engine,
    translation_baidu_app_id: (form.translation_baidu_app_id || '').trim(),
    translation_baidu_app_key: (form.translation_baidu_app_key || '').trim(),
    translation_google_api_key: (form.translation_google_api_key || '').trim(),
    translation_google_api_url: (form.translation_google_api_url || '').trim(),
    translation_deepl_api_key: (form.translation_deepl_api_key || '').trim(),
    translation_deepl_api_url: (form.translation_deepl_api_url || '').trim(),
    translation_openai_api_key: (form.translation_openai_api_key || '').trim(),
    translation_openai_api_url: (form.translation_openai_api_url || '').trim(),
    translation_openai_model: (form.translation_openai_model || '').trim(),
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
const featureBadges = computed(() => {
  const active = [];
  if (form.enable_ratings) active.push('评分');
  if (form.enable_badges) active.push('徽章');
  if (form.enable_template) active.push('模板');
  if (form.translation_mode !== 'disabled') active.push('翻译');
  return active
});
const summary = computed(() => `已启用 ${enabledBindings.value}/${form.bindings.length} 条 · 每 ${intervalText.value}巡检一次${featureBadges.value.length ? ' · 增强：' + featureBadges.value.join('/') : ''}`);

const translationModeItems = [
  { title: '关闭翻译', value: 'disabled' },
  { title: 'Title 仅标题', value: 'title' },
  { title: 'Summary 仅简介', value: 'summary' },
  { title: 'Title and Summary 标题和摘要', value: 'both' },
];
const translationEngineItems = [
  { title: 'Google (Free) 谷歌（免费）', value: 'googlefree' },
  { title: 'Google 谷歌', value: 'google' },
  { title: 'Baidu 百度翻译', value: 'baidu' },
  { title: 'DeepL', value: 'deepl' },
  { title: 'OpenAI', value: 'openai' },
];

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
  if (model.enable_badges) {
    if (!model.badge_url) problems.push('启用徽章时请填写徽章图片名称或 URL（例如 zimu.png）。');
    else if (model.badge_url.length > 2048) problems.push('徽章图片地址不能超过 2048 个字符。');
  }
  if (model.enable_template) {
    if (!model.name_template) problems.push('启用模板时请填写名称模板。');
    else if (model.name_template.length > 300) problems.push('名称模板不能超过 300 个字符。');
    if (!model.tagline_template) problems.push('启用模板时请填写标语模板。');
    else if (model.tagline_template.length > 300) problems.push('标语模板不能超过 300 个字符。');
  }
  if (model.translation_mode !== 'disabled') {
    const engine = model.translation_engine;
    if (engine === 'baidu' && (!model.translation_baidu_app_id || !model.translation_baidu_app_key)) {
      problems.push('使用百度翻译时请填写 App ID 和 App Key。');
    }
    if (engine === 'google' && !model.translation_google_api_key) {
      problems.push('使用 Google 翻译时请填写 API Key。');
    }
    if (engine === 'deepl' && !model.translation_deepl_api_key) {
      problems.push('使用 DeepL 翻译时请填写 API Key。');
    }
    if (engine === 'openai' && !model.translation_openai_api_key) {
      problems.push('使用 OpenAI 翻译时请填写 API Key。');
    }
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
  { title: '飞牛影视', value: 'feiniu' },
  { title: 'Emby', value: 'emby' },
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
onMounted(() => {
  emit('layout', { maxWidth: '48rem' });
  load();
});

return (_ctx, _cache) => {
  const _component_v_progress_linear = _resolveComponent("v-progress-linear");
  const _component_v_icon = _resolveComponent("v-icon");
  const _component_v_avatar = _resolveComponent("v-avatar");
  const _component_v_spacer = _resolveComponent("v-spacer");
  const _component_v_switch = _resolveComponent("v-switch");
  const _component_v_alert = _resolveComponent("v-alert");
  const _component_v_text_field = _resolveComponent("v-text-field");
  const _component_v_select = _resolveComponent("v-select");
  const _component_v_btn = _resolveComponent("v-btn");
  const _component_v_card = _resolveComponent("v-card");
  const _component_v_sheet = _resolveComponent("v-sheet");

  return (_openBlock(), _createElementBlock("div", {
    ref_key: "panelEl",
    ref: panelEl,
    class: "ra-settings"
  }, [
    _createVNode(_component_v_sheet, {
      color: "transparent",
      class: "ra-sheet"
    }, {
      default: _withCtx(() => [
        (loading.value)
          ? (_openBlock(), _createBlock(_component_v_progress_linear, {
              key: 0,
              color: "primary",
              indeterminate: "",
              rounded: "",
              class: "mb-4"
            }))
          : _createCommentVNode("", true),
        _createElementVNode("div", _hoisted_1, [
          _createVNode(_component_v_avatar, {
            color: "primary",
            variant: "tonal",
            rounded: "lg",
            size: "40"
          }, {
            default: _withCtx(() => [
              _createVNode(_component_v_icon, {
                icon: "mdi-movie-open-cog",
                size: "22"
              })
            ]),
            _: 1
          }),
          _createElementVNode("div", _hoisted_2, [
            _cache[25] || (_cache[25] = _createElementVNode("div", { class: "ra-title" }, "浣熊成人刮削", -1)),
            _createElementVNode("div", _hoisted_3, "MetaTube 聚合源 · v" + _toDisplayString(version.value), 1)
          ]),
          _createVNode(_component_v_spacer),
          _createVNode(_component_v_switch, {
            modelValue: form.enabled,
            "onUpdate:modelValue": [
              _cache[0] || (_cache[0] = $event => ((form.enabled) = $event)),
              onEdit
            ],
            color: "primary",
            inset: "",
            "hide-details": "",
            label: "启用",
            class: "ra-enable"
          }, null, 8, ["modelValue"])
        ]),
        (notice.value)
          ? (_openBlock(), _createBlock(_component_v_alert, {
              key: 1,
              type: "success",
              variant: "tonal",
              closable: "",
              class: "mb-4",
              "onClick:close": _cache[1] || (_cache[1] = $event => (notice.value = ''))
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
              class: "mb-4"
            }, {
              default: _withCtx(() => [
                _cache[26] || (_cache[26] = _createElementVNode("div", { class: "font-weight-medium" }, "请先处理以下问题", -1)),
                _createElementVNode("ul", _hoisted_4, [
                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(failures.value, (item, i) => {
                    return (_openBlock(), _createElementBlock("li", { key: i }, _toDisplayString(item), 1))
                  }), 128))
                ])
              ]),
              _: 1
            }))
          : _createCommentVNode("", true),
        _createElementVNode("div", _hoisted_5, [
          _createVNode(_component_v_text_field, {
            modelValue: form.url,
            "onUpdate:modelValue": [
              _cache[2] || (_cache[2] = $event => ((form.url) = $event)),
              onEdit
            ],
            label: "MetaTube 服务地址",
            variant: "outlined",
            color: "primary",
            "prepend-inner-icon": "mdi-server-network",
            placeholder: "http://192.168.5.120:18080，可带 /v1",
            "hide-details": "",
            spellcheck: "false",
            autocomplete: "off"
          }, null, 8, ["modelValue"]),
          _createVNode(_component_v_text_field, {
            modelValue: form.token,
            "onUpdate:modelValue": [
              _cache[3] || (_cache[3] = $event => ((form.token) = $event)),
              onEdit
            ],
            label: "MetaTube 访问令牌",
            variant: "outlined",
            color: "primary",
            "prepend-inner-icon": "mdi-key-outline",
            type: showToken.value ? 'text' : 'password',
            "append-inner-icon": showToken.value ? 'mdi-eye-off-outline' : 'mdi-eye-outline',
            placeholder: "服务端无鉴权时可留空",
            "hide-details": "",
            autocomplete: "new-password",
            spellcheck: "false",
            "onClick:appendInner": _cache[4] || (_cache[4] = $event => (showToken.value = !showToken.value))
          }, null, 8, ["modelValue", "type", "append-inner-icon"])
        ]),
        _createElementVNode("div", _hoisted_6, [
          _createVNode(_component_v_icon, {
            color: "primary",
            size: "20",
            icon: "mdi-tune-variant"
          }),
          _cache[27] || (_cache[27] = _createElementVNode("span", null, "MetaTube 增强", -1))
        ]),
        _cache[39] || (_cache[39] = _createElementVNode("div", { class: "ra-hint text-body-2 text-medium-emphasis" }, "按需启用 MetaTube 的评分、中文字幕徽章、模板和翻译能力；关闭时保持原有刮削行为。", -1)),
        _createElementVNode("div", _hoisted_7, [
          _createElementVNode("div", _hoisted_8, [
            _cache[28] || (_cache[28] = _createElementVNode("div", { class: "ra-feature-copy" }, [
              _createElementVNode("div", { class: "ra-feature-label" }, [
                _createTextVNode("启用评分 "),
                _createElementVNode("span", { class: "ra-feature-en" }, "Enable ratings")
              ]),
              _createElementVNode("div", { class: "ra-feature-desc text-caption text-medium-emphasis" }, "将 MetaTube 社区评分换算为 0–10 写入 NFO，来源标记为 metatube。")
            ], -1)),
            _createVNode(_component_v_switch, {
              modelValue: form.enable_ratings,
              "onUpdate:modelValue": [
                _cache[5] || (_cache[5] = $event => ((form.enable_ratings) = $event)),
                onEdit
              ],
              color: "primary",
              inset: "",
              "hide-details": "",
              "aria-label": "启用评分"
            }, null, 8, ["modelValue"])
          ]),
          _createElementVNode("div", _hoisted_9, [
            _cache[29] || (_cache[29] = _createElementVNode("div", { class: "ra-feature-copy" }, [
              _createElementVNode("div", { class: "ra-feature-label" }, [
                _createTextVNode("启用徽章 "),
                _createElementVNode("span", { class: "ra-feature-en" }, "Enable badges")
              ]),
              _createElementVNode("div", { class: "ra-feature-desc text-caption text-medium-emphasis" }, "检测到中文字幕时，通过 MetaTube 主图接口把徽章合成到海报，并添加「中文字幕」标签。")
            ], -1)),
            _createVNode(_component_v_switch, {
              modelValue: form.enable_badges,
              "onUpdate:modelValue": [
                _cache[6] || (_cache[6] = $event => ((form.enable_badges) = $event)),
                onEdit
              ],
              color: "primary",
              inset: "",
              "hide-details": "",
              "aria-label": "启用徽章"
            }, null, 8, ["modelValue"])
          ])
        ]),
        (form.enable_badges)
          ? (_openBlock(), _createElementBlock("div", _hoisted_10, [
              _createVNode(_component_v_text_field, {
                modelValue: form.badge_url,
                "onUpdate:modelValue": [
                  _cache[7] || (_cache[7] = $event => ((form.badge_url) = $event)),
                  onEdit
                ],
                label: "徽章图片（Badge url）",
                variant: "outlined",
                color: "primary",
                "prepend-inner-icon": "mdi-badge-account-horizontal-outline",
                placeholder: "zimu.png",
                hint: "MetaTube 内置徽章名（如 zimu.png），或服务端可访问的徽章图片地址",
                "persistent-hint": "",
                spellcheck: "false",
                autocomplete: "off"
              }, null, 8, ["modelValue"])
            ]))
          : _createCommentVNode("", true),
        _createElementVNode("div", _hoisted_11, [
          _createElementVNode("div", _hoisted_12, [
            _cache[30] || (_cache[30] = _createElementVNode("div", { class: "ra-feature-copy" }, [
              _createElementVNode("div", { class: "ra-feature-label" }, [
                _createTextVNode("启用模板 "),
                _createElementVNode("span", { class: "ra-feature-en" }, "Enable template")
              ]),
              _createElementVNode("div", { class: "ra-feature-desc text-caption text-medium-emphasis" }, "开启后按模板生成作品标题与标语；关闭时保留 MetaTube 原始标题，不写入标语。")
            ], -1)),
            _createVNode(_component_v_switch, {
              modelValue: form.enable_template,
              "onUpdate:modelValue": [
                _cache[8] || (_cache[8] = $event => ((form.enable_template) = $event)),
                onEdit
              ],
              color: "primary",
              inset: "",
              "hide-details": "",
              "aria-label": "启用模板"
            }, null, 8, ["modelValue"])
          ])
        ]),
        (form.enable_template)
          ? (_openBlock(), _createElementBlock("div", _hoisted_13, [
              _createVNode(_component_v_text_field, {
                modelValue: form.name_template,
                "onUpdate:modelValue": [
                  _cache[9] || (_cache[9] = $event => ((form.name_template) = $event)),
                  onEdit
                ],
                label: "名称模板（Name template）",
                variant: "outlined",
                color: "primary",
                "prepend-inner-icon": "mdi-format-title",
                placeholder: "{number} {title}",
                "hide-details": "",
                spellcheck: "false",
                autocomplete: "off"
              }, null, 8, ["modelValue"]),
              _createVNode(_component_v_text_field, {
                modelValue: form.tagline_template,
                "onUpdate:modelValue": [
                  _cache[10] || (_cache[10] = $event => ((form.tagline_template) = $event)),
                  onEdit
                ],
                label: "标语模板（Tagline template）",
                variant: "outlined",
                color: "primary",
                "prepend-inner-icon": "mdi-format-quote-open-outline",
                placeholder: "配信開始日 {date}",
                "hide-details": "",
                spellcheck: "false",
                autocomplete: "off"
              }, null, 8, ["modelValue"]),
              _cache[31] || (_cache[31] = _createElementVNode("div", { class: "ra-hint text-caption text-medium-emphasis ra-hint-tight" }, " 可用变量：{number} {title} {series} {maker} {label} {director} {actors} {first_actor} {date} {year} {month} {provider} {id} ", -1))
            ]))
          : _createCommentVNode("", true),
        _createElementVNode("div", _hoisted_14, [
          _createElementVNode("div", _hoisted_15, [
            _createVNode(_component_v_select, {
              modelValue: form.translation_mode,
              "onUpdate:modelValue": [
                _cache[11] || (_cache[11] = $event => ((form.translation_mode) = $event)),
                onEdit
              ],
              items: translationModeItems,
              label: "翻译模式（Translation mode）",
              variant: "outlined",
              color: "primary",
              "prepend-inner-icon": "mdi-translate",
              "hide-details": ""
            }, null, 8, ["modelValue"]),
            (form.translation_mode !== 'disabled')
              ? (_openBlock(), _createBlock(_component_v_select, {
                  key: 0,
                  modelValue: form.translation_engine,
                  "onUpdate:modelValue": [
                    _cache[12] || (_cache[12] = $event => ((form.translation_engine) = $event)),
                    onEdit
                  ],
                  items: translationEngineItems,
                  label: "翻译引擎（Translation engine）",
                  variant: "outlined",
                  color: "primary",
                  "prepend-inner-icon": "mdi-cog-transfer-outline",
                  "hide-details": ""
                }, null, 8, ["modelValue"]))
              : _createCommentVNode("", true)
          ]),
          (form.translation_mode !== 'disabled')
            ? (_openBlock(), _createElementBlock("div", _hoisted_16, _toDisplayString(form.translation_engine === 'googlefree'
            ? '使用 MetaTube 内置的 Google 免费翻译通道，无需填写密钥。'
            : '翻译由 MetaTube 服务端调用所选引擎完成；请填写对应引擎的凭据。'), 1))
            : _createCommentVNode("", true),
          (form.translation_mode !== 'disabled' && form.translation_engine === 'baidu')
            ? (_openBlock(), _createElementBlock("div", _hoisted_17, [
                _createVNode(_component_v_text_field, {
                  modelValue: form.translation_baidu_app_id,
                  "onUpdate:modelValue": [
                    _cache[13] || (_cache[13] = $event => ((form.translation_baidu_app_id) = $event)),
                    onEdit
                  ],
                  label: "百度翻译 App ID",
                  variant: "outlined",
                  color: "primary",
                  "hide-details": "",
                  autocomplete: "off",
                  spellcheck: "false"
                }, null, 8, ["modelValue"]),
                _createVNode(_component_v_text_field, {
                  modelValue: form.translation_baidu_app_key,
                  "onUpdate:modelValue": [
                    _cache[14] || (_cache[14] = $event => ((form.translation_baidu_app_key) = $event)),
                    onEdit
                  ],
                  label: "百度翻译 App Key",
                  variant: "outlined",
                  color: "primary",
                  type: "password",
                  "hide-details": "",
                  autocomplete: "new-password",
                  spellcheck: "false"
                }, null, 8, ["modelValue"])
              ]))
            : _createCommentVNode("", true),
          (form.translation_mode !== 'disabled' && form.translation_engine === 'google')
            ? (_openBlock(), _createElementBlock("div", _hoisted_18, [
                _createVNode(_component_v_text_field, {
                  modelValue: form.translation_google_api_key,
                  "onUpdate:modelValue": [
                    _cache[15] || (_cache[15] = $event => ((form.translation_google_api_key) = $event)),
                    onEdit
                  ],
                  label: "Google 翻译 API Key",
                  variant: "outlined",
                  color: "primary",
                  type: "password",
                  "hide-details": "",
                  autocomplete: "new-password",
                  spellcheck: "false"
                }, null, 8, ["modelValue"]),
                _createVNode(_component_v_text_field, {
                  modelValue: form.translation_google_api_url,
                  "onUpdate:modelValue": [
                    _cache[16] || (_cache[16] = $event => ((form.translation_google_api_url) = $event)),
                    onEdit
                  ],
                  label: "Google API 地址（可选）",
                  variant: "outlined",
                  color: "primary",
                  placeholder: "留空使用服务端默认",
                  "hide-details": "",
                  autocomplete: "off",
                  spellcheck: "false"
                }, null, 8, ["modelValue"])
              ]))
            : _createCommentVNode("", true),
          (form.translation_mode !== 'disabled' && form.translation_engine === 'deepl')
            ? (_openBlock(), _createElementBlock("div", _hoisted_19, [
                _createVNode(_component_v_text_field, {
                  modelValue: form.translation_deepl_api_key,
                  "onUpdate:modelValue": [
                    _cache[17] || (_cache[17] = $event => ((form.translation_deepl_api_key) = $event)),
                    onEdit
                  ],
                  label: "DeepL API Key",
                  variant: "outlined",
                  color: "primary",
                  type: "password",
                  "hide-details": "",
                  autocomplete: "new-password",
                  spellcheck: "false"
                }, null, 8, ["modelValue"]),
                _createVNode(_component_v_text_field, {
                  modelValue: form.translation_deepl_api_url,
                  "onUpdate:modelValue": [
                    _cache[18] || (_cache[18] = $event => ((form.translation_deepl_api_url) = $event)),
                    onEdit
                  ],
                  label: "DeepL API 地址（可选）",
                  variant: "outlined",
                  color: "primary",
                  placeholder: "留空使用服务端默认",
                  "hide-details": "",
                  autocomplete: "off",
                  spellcheck: "false"
                }, null, 8, ["modelValue"])
              ]))
            : _createCommentVNode("", true),
          (form.translation_mode !== 'disabled' && form.translation_engine === 'openai')
            ? (_openBlock(), _createElementBlock("div", _hoisted_20, [
                _createVNode(_component_v_text_field, {
                  modelValue: form.translation_openai_api_key,
                  "onUpdate:modelValue": [
                    _cache[19] || (_cache[19] = $event => ((form.translation_openai_api_key) = $event)),
                    onEdit
                  ],
                  label: "OpenAI API Key",
                  variant: "outlined",
                  color: "primary",
                  type: "password",
                  "hide-details": "",
                  autocomplete: "new-password",
                  spellcheck: "false"
                }, null, 8, ["modelValue"]),
                _createVNode(_component_v_text_field, {
                  modelValue: form.translation_openai_api_url,
                  "onUpdate:modelValue": [
                    _cache[20] || (_cache[20] = $event => ((form.translation_openai_api_url) = $event)),
                    onEdit
                  ],
                  label: "OpenAI API 地址（可选）",
                  variant: "outlined",
                  color: "primary",
                  placeholder: "留空使用服务端默认",
                  "hide-details": "",
                  autocomplete: "off",
                  spellcheck: "false"
                }, null, 8, ["modelValue"]),
                _createVNode(_component_v_text_field, {
                  modelValue: form.translation_openai_model,
                  "onUpdate:modelValue": [
                    _cache[21] || (_cache[21] = $event => ((form.translation_openai_model) = $event)),
                    onEdit
                  ],
                  label: "OpenAI 模型（可选）",
                  variant: "outlined",
                  color: "primary",
                  placeholder: "留空使用服务端默认",
                  "hide-details": "",
                  autocomplete: "off",
                  spellcheck: "false"
                }, null, 8, ["modelValue"])
              ]))
            : _createCommentVNode("", true)
        ]),
        _createElementVNode("div", _hoisted_21, [
          _createVNode(_component_v_icon, {
            color: "primary",
            size: "20",
            icon: "mdi-folder-link-outline"
          }),
          _cache[32] || (_cache[32] = _createElementVNode("span", null, "目录绑定", -1))
        ]),
        _cache[40] || (_cache[40] = _createElementVNode("div", { class: "ra-hint text-body-2 text-medium-emphasis" }, "下载目录只读，硬链接进入媒体库；两目录不能相同或相互包含。", -1)),
        (directories.value.length)
          ? (_openBlock(), _createBlock(_component_v_select, {
              key: 5,
              modelValue: pick.value,
              "onUpdate:modelValue": [
                _cache[22] || (_cache[22] = $event => ((pick).value = $event)),
                onEdit
              ],
              items: directoryItems.value,
              "item-title": "title",
              "item-value": "value",
              label: "从 MoviePilot 已配置目录选择",
              variant: "outlined",
              color: "primary",
              "hide-details": "",
              class: "mb-3"
            }, null, 8, ["modelValue", "items"]))
          : _createCommentVNode("", true),
        _createElementVNode("div", _hoisted_22, [
          (directories.value.length)
            ? (_openBlock(), _createBlock(_component_v_btn, {
                key: 0,
                color: "primary",
                variant: "tonal",
                "prepend-icon": "mdi-plus",
                disabled: !pick.value,
                onClick: addFromDirectory
              }, {
                default: _withCtx(() => [...(_cache[33] || (_cache[33] = [
                  _createTextVNode("添加此目录", -1)
                ]))]),
                _: 1
              }, 8, ["disabled"]))
            : _createCommentVNode("", true),
          _createVNode(_component_v_btn, {
            variant: "outlined",
            "prepend-icon": "mdi-plus",
            onClick: addBlank
          }, {
            default: _withCtx(() => [...(_cache[34] || (_cache[34] = [
              _createTextVNode("手动添加绑定", -1)
            ]))]),
            _: 1
          })
        ]),
        (!form.bindings.length)
          ? (_openBlock(), _createBlock(_component_v_alert, {
              key: 6,
              type: "info",
              variant: "tonal",
              class: "mb-4"
            }, {
              default: _withCtx(() => [...(_cache[35] || (_cache[35] = [
                _createTextVNode(" 还没有目录绑定，可从上方选择目录或手动添加。 ", -1)
              ]))]),
              _: 1
            }))
          : _createCommentVNode("", true),
        (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(form.bindings, (row, index) => {
          return (_openBlock(), _createBlock(_component_v_card, {
            key: row.id,
            variant: "outlined",
            rounded: "lg",
            class: "ra-binding-row mb-5"
          }, {
            default: _withCtx(() => [
              _createElementVNode("div", _hoisted_23, [
                _createVNode(_component_v_text_field, {
                  modelValue: row.name,
                  "onUpdate:modelValue": [$event => ((row.name) = $event), onEdit],
                  label: "名称",
                  variant: "outlined",
                  color: "primary",
                  placeholder: "例如：成人无码",
                  "hide-details": ""
                }, null, 8, ["modelValue", "onUpdate:modelValue"]),
                _createVNode(_component_v_select, {
                  modelValue: row.media_profile,
                  "onUpdate:modelValue": [$event => ((row.media_profile) = $event), onEdit],
                  items: profileItems,
                  label: "输出方案",
                  variant: "outlined",
                  color: "primary",
                  "hide-details": ""
                }, null, 8, ["modelValue", "onUpdate:modelValue"]),
                _createVNode(_component_v_text_field, {
                  modelValue: row.download_root,
                  "onUpdate:modelValue": [$event => ((row.download_root) = $event), onEdit],
                  label: "下载目录（只读）",
                  variant: "outlined",
                  color: "primary",
                  "prepend-inner-icon": "mdi-download-outline",
                  placeholder: "下载目录绝对路径",
                  spellcheck: "false",
                  "hide-details": ""
                }, null, 8, ["modelValue", "onUpdate:modelValue"]),
                _createVNode(_component_v_text_field, {
                  modelValue: row.library_root,
                  "onUpdate:modelValue": [$event => ((row.library_root) = $event), onEdit],
                  label: "媒体库根目录",
                  variant: "outlined",
                  color: "primary",
                  "prepend-inner-icon": "mdi-library-outline",
                  placeholder: "媒体库根目录绝对路径",
                  spellcheck: "false",
                  "hide-details": ""
                }, null, 8, ["modelValue", "onUpdate:modelValue"])
              ]),
              _createElementVNode("div", _hoisted_24, [
                _createVNode(_component_v_switch, {
                  modelValue: row.enabled,
                  "onUpdate:modelValue": [$event => ((row.enabled) = $event), onEdit],
                  color: "primary",
                  label: "启用此绑定",
                  inset: "",
                  "hide-details": ""
                }, null, 8, ["modelValue", "onUpdate:modelValue"]),
                _createVNode(_component_v_spacer),
                _createVNode(_component_v_btn, {
                  variant: "text",
                  color: "error",
                  "prepend-icon": "mdi-delete-outline",
                  onClick: $event => (removeBinding(index))
                }, {
                  default: _withCtx(() => [...(_cache[36] || (_cache[36] = [
                    _createTextVNode("移除", -1)
                  ]))]),
                  _: 1
                }, 8, ["onClick"])
              ])
            ]),
            _: 2
          }, 1024))
        }), 128)),
        (checkResult.value)
          ? (_openBlock(), _createBlock(_component_v_alert, {
              key: 7,
              type: checkResult.value.state === 'ok' ? 'success' : checkResult.value.state === 'warn' ? 'warning' : 'error',
              variant: "tonal",
              class: "mb-4",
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
        _createElementVNode("div", _hoisted_25, [
          _createVNode(_component_v_text_field, {
            modelValue: form.interval,
            "onUpdate:modelValue": [
              _cache[23] || (_cache[23] = $event => ((form.interval) = $event)),
              onEdit
            ],
            modelModifiers: { number: true },
            type: "number",
            min: "3",
            max: "3600",
            step: "1",
            label: "巡检间隔（秒）",
            variant: "outlined",
            color: "primary",
            "hide-details": ""
          }, null, 8, ["modelValue"]),
          _createVNode(_component_v_text_field, {
            modelValue: form.limit,
            "onUpdate:modelValue": [
              _cache[24] || (_cache[24] = $event => ((form.limit) = $event)),
              onEdit
            ],
            modelModifiers: { number: true },
            type: "number",
            min: "1",
            max: "50",
            step: "1",
            label: "每轮最多（条）",
            variant: "outlined",
            color: "primary",
            "hide-details": ""
          }, null, 8, ["modelValue"])
        ]),
        _createElementVNode("div", _hoisted_26, [
          _createElementVNode("span", _hoisted_27, _toDisplayString(loading.value ? '正在读取配置…' : summary.value), 1),
          _createVNode(_component_v_spacer),
          _createVNode(_component_v_btn, {
            variant: "tonal",
            "prepend-icon": "mdi-shield-check",
            loading: checking.value,
            disabled: checking.value || loading.value,
            onClick: runCheck
          }, {
            default: _withCtx(() => [...(_cache[37] || (_cache[37] = [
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
            default: _withCtx(() => [...(_cache[38] || (_cache[38] = [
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
const SettingsPanel = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-5db737fe"]]);

export { SettingsPanel as S };
