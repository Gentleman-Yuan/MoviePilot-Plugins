import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { g as genericComponent, p as propsFactory, i as makeTagProps, j as makeComponentProps, at as breakpoints, u as useProxiedModel, au as useLoader, av as useFocus, aw as SUPPORTS_MATCH_MEDIA, b as useRender, f as forwardRefs, ax as makeVSelectionControlProps, ay as makeVInputProps, az as filterInputAttrs, aA as VInput, aB as VSelectionControl, d as VDefaultsProvider, aC as VScaleTransition, ad as VIcon, aD as LoaderSlot, ac as VProgressCircular, a8 as _export_sfc, aE as VSheet, _ as VProgressLinear, ao as VAvatar, ab as VAlert, aa as VTextField, ah as VDivider, ai as VSelect, t as VBtn, ak as VCard, ap as VCardText, a9 as VChip, aj as VSpacer } from './_plugin-vue_export-helper-f9jHzkqn.js';

const {capitalize: capitalize$1,computed: computed$2,h: h$1} = await importShared('vue');
const breakpointProps = (() => {
  return breakpoints.reduce((props, val) => {
    props[val] = {
      type: [Boolean, String, Number],
      default: false
    };
    return props;
  }, {});
})();
const offsetProps = (() => {
  return breakpoints.reduce((props, val) => {
    const offsetKey = 'offset' + capitalize$1(val);
    props[offsetKey] = {
      type: [String, Number],
      default: null
    };
    return props;
  }, {});
})();
const orderProps = (() => {
  return breakpoints.reduce((props, val) => {
    const orderKey = 'order' + capitalize$1(val);
    props[orderKey] = {
      type: [String, Number],
      default: null
    };
    return props;
  }, {});
})();
const propMap$1 = {
  col: Object.keys(breakpointProps),
  offset: Object.keys(offsetProps),
  order: Object.keys(orderProps)
};
function breakpointClass$1(type, prop, val) {
  let className = type;
  if (val == null || val === false) {
    return undefined;
  }
  if (prop) {
    const breakpoint = prop.replace(type, '');
    className += `-${breakpoint}`;
  }
  if (type === 'col') {
    className = 'v-' + className;
  }
  // Handling the boolean style prop when accepting [Boolean, String, Number]
  // means Vue will not convert <v-col sm></v-col> to sm: true for us.
  // Since the default is false, an empty string indicates the prop's presence.
  if (type === 'col' && (val === '' || val === true)) {
    // .v-col-md
    return className.toLowerCase();
  }
  // .order-md-6
  className += `-${val}`;
  return className.toLowerCase();
}
const ALIGN_SELF_VALUES = ['auto', 'start', 'end', 'center', 'baseline', 'stretch'];
const makeVColProps = propsFactory({
  cols: {
    type: [Boolean, String, Number],
    default: false
  },
  ...breakpointProps,
  offset: {
    type: [String, Number],
    default: null
  },
  ...offsetProps,
  order: {
    type: [String, Number],
    default: null
  },
  ...orderProps,
  alignSelf: {
    type: String,
    default: null,
    validator: str => ALIGN_SELF_VALUES.includes(str)
  },
  ...makeComponentProps(),
  ...makeTagProps()
}, 'VCol');
const VCol = genericComponent()({
  name: 'VCol',
  props: makeVColProps(),
  setup(props, _ref) {
    let {
      slots
    } = _ref;
    const classes = computed$2(() => {
      const classList = [];

      // Loop through `col`, `offset`, `order` breakpoint props
      let type;
      for (type in propMap$1) {
        propMap$1[type].forEach(prop => {
          const value = props[prop];
          const className = breakpointClass$1(type, prop, value);
          if (className) classList.push(className);
        });
      }
      const hasColClasses = classList.some(className => className.startsWith('v-col-'));
      classList.push({
        // Default to .v-col if no other col-{bp}-* classes generated nor `cols` specified.
        'v-col': !hasColClasses || !props.cols,
        [`v-col-${props.cols}`]: props.cols,
        [`offset-${props.offset}`]: props.offset,
        [`order-${props.order}`]: props.order,
        [`align-self-${props.alignSelf}`]: props.alignSelf
      });
      return classList;
    });
    return () => h$1(props.tag, {
      class: [classes.value, props.class],
      style: props.style
    }, slots.default?.());
  }
});

const {capitalize,computed: computed$1,h} = await importShared('vue');
const ALIGNMENT = ['start', 'end', 'center'];
const SPACE = ['space-between', 'space-around', 'space-evenly'];
function makeRowProps(prefix, def) {
  return breakpoints.reduce((props, val) => {
    const prefixKey = prefix + capitalize(val);
    props[prefixKey] = def();
    return props;
  }, {});
}
const ALIGN_VALUES = [...ALIGNMENT, 'baseline', 'stretch'];
const alignValidator = str => ALIGN_VALUES.includes(str);
const alignProps = makeRowProps('align', () => ({
  type: String,
  default: null,
  validator: alignValidator
}));
const JUSTIFY_VALUES = [...ALIGNMENT, ...SPACE];
const justifyValidator = str => JUSTIFY_VALUES.includes(str);
const justifyProps = makeRowProps('justify', () => ({
  type: String,
  default: null,
  validator: justifyValidator
}));
const ALIGN_CONTENT_VALUES = [...ALIGNMENT, ...SPACE, 'stretch'];
const alignContentValidator = str => ALIGN_CONTENT_VALUES.includes(str);
const alignContentProps = makeRowProps('alignContent', () => ({
  type: String,
  default: null,
  validator: alignContentValidator
}));
const propMap = {
  align: Object.keys(alignProps),
  justify: Object.keys(justifyProps),
  alignContent: Object.keys(alignContentProps)
};
const classMap = {
  align: 'align',
  justify: 'justify',
  alignContent: 'align-content'
};
function breakpointClass(type, prop, val) {
  let className = classMap[type];
  if (val == null) {
    return undefined;
  }
  if (prop) {
    // alignSm -> Sm
    const breakpoint = prop.replace(type, '');
    className += `-${breakpoint}`;
  }
  // .align-items-sm-center
  className += `-${val}`;
  return className.toLowerCase();
}
const makeVRowProps = propsFactory({
  dense: Boolean,
  noGutters: Boolean,
  align: {
    type: String,
    default: null,
    validator: alignValidator
  },
  ...alignProps,
  justify: {
    type: String,
    default: null,
    validator: justifyValidator
  },
  ...justifyProps,
  alignContent: {
    type: String,
    default: null,
    validator: alignContentValidator
  },
  ...alignContentProps,
  ...makeComponentProps(),
  ...makeTagProps()
}, 'VRow');
const VRow = genericComponent()({
  name: 'VRow',
  props: makeVRowProps(),
  setup(props, _ref) {
    let {
      slots
    } = _ref;
    const classes = computed$1(() => {
      const classList = [];

      // Loop through `align`, `justify`, `alignContent` breakpoint props
      let type;
      for (type in propMap) {
        propMap[type].forEach(prop => {
          const value = props[prop];
          const className = breakpointClass(type, prop, value);
          if (className) classList.push(className);
        });
      }
      classList.push({
        'v-row--no-gutters': props.noGutters,
        'v-row--dense': props.dense,
        [`align-${props.align}`]: props.align,
        [`justify-${props.justify}`]: props.justify,
        [`align-content-${props.alignContent}`]: props.alignContent
      });
      return classList;
    });
    return () => h(props.tag, {
      class: ['v-row', classes.value, props.class],
      style: props.style
    }, slots.default?.());
  }
});

const {createElementVNode:_createElementVNode$1,normalizeClass:_normalizeClass,normalizeStyle:_normalizeStyle,Fragment:_Fragment$1,createVNode:_createVNode$1,mergeProps:_mergeProps} = await importShared('vue');
const {ref: ref$1,toRef,useId} = await importShared('vue');
const makeVSwitchProps = propsFactory({
  indeterminate: Boolean,
  inset: Boolean,
  flat: Boolean,
  loading: {
    type: [Boolean, String],
    default: false
  },
  ...makeVInputProps(),
  ...makeVSelectionControlProps()
}, 'VSwitch');
const VSwitch = genericComponent()({
  name: 'VSwitch',
  inheritAttrs: false,
  props: makeVSwitchProps(),
  emits: {
    'update:focused': focused => true,
    'update:modelValue': value => true,
    'update:indeterminate': value => true
  },
  setup(props, _ref) {
    let {
      attrs,
      slots
    } = _ref;
    const indeterminate = useProxiedModel(props, 'indeterminate');
    const model = useProxiedModel(props, 'modelValue');
    const {
      loaderClasses
    } = useLoader(props);
    const {
      isFocused,
      focus,
      blur
    } = useFocus(props);
    const control = ref$1();
    const inputRef = ref$1();
    const isForcedColorsModeActive = SUPPORTS_MATCH_MEDIA && window.matchMedia('(forced-colors: active)').matches;
    const loaderColor = toRef(() => {
      return typeof props.loading === 'string' && props.loading !== '' ? props.loading : props.color;
    });
    const uid = useId();
    const id = toRef(() => props.id || `switch-${uid}`);
    function onChange() {
      if (indeterminate.value) {
        indeterminate.value = false;
      }
    }
    function onTrackClick(e) {
      e.stopPropagation();
      e.preventDefault();
      control.value?.input?.click();
    }
    useRender(() => {
      const [rootAttrs, controlAttrs] = filterInputAttrs(attrs);
      const inputProps = VInput.filterProps(props);
      const controlProps = VSelectionControl.filterProps(props);
      return _createVNode$1(VInput, _mergeProps({
        "ref": inputRef,
        "class": ['v-switch', {
          'v-switch--flat': props.flat
        }, {
          'v-switch--inset': props.inset
        }, {
          'v-switch--indeterminate': indeterminate.value
        }, loaderClasses.value, props.class]
      }, rootAttrs, inputProps, {
        "modelValue": model.value,
        "onUpdate:modelValue": $event => model.value = $event,
        "id": id.value,
        "focused": isFocused.value,
        "style": props.style
      }), {
        ...slots,
        default: _ref2 => {
          let {
            id,
            messagesId,
            isDisabled,
            isReadonly,
            isValid
          } = _ref2;
          const slotProps = {
            model,
            isValid
          };
          return _createVNode$1(VSelectionControl, _mergeProps({
            "ref": control
          }, controlProps, {
            "modelValue": model.value,
            "onUpdate:modelValue": [$event => model.value = $event, onChange],
            "id": id.value,
            "aria-describedby": messagesId.value,
            "type": "checkbox",
            "aria-checked": indeterminate.value ? 'mixed' : undefined,
            "disabled": isDisabled.value,
            "readonly": isReadonly.value,
            "onFocus": focus,
            "onBlur": blur
          }, controlAttrs), {
            ...slots,
            default: _ref3 => {
              let {
                backgroundColorClasses,
                backgroundColorStyles
              } = _ref3;
              return _createElementVNode$1("div", {
                "class": _normalizeClass(['v-switch__track', !isForcedColorsModeActive ? backgroundColorClasses.value : undefined]),
                "style": _normalizeStyle(backgroundColorStyles.value),
                "onClick": onTrackClick
              }, [slots['track-true'] && _createElementVNode$1("div", {
                "key": "prepend",
                "class": "v-switch__track-true"
              }, [slots['track-true'](slotProps)]), slots['track-false'] && _createElementVNode$1("div", {
                "key": "append",
                "class": "v-switch__track-false"
              }, [slots['track-false'](slotProps)])]);
            },
            input: _ref4 => {
              let {
                inputNode,
                icon,
                backgroundColorClasses,
                backgroundColorStyles
              } = _ref4;
              return _createElementVNode$1(_Fragment$1, null, [inputNode, _createElementVNode$1("div", {
                "class": _normalizeClass(['v-switch__thumb', {
                  'v-switch__thumb--filled': icon || props.loading
                }, props.inset || isForcedColorsModeActive ? undefined : backgroundColorClasses.value]),
                "style": _normalizeStyle(props.inset ? undefined : backgroundColorStyles.value)
              }, [slots.thumb ? _createVNode$1(VDefaultsProvider, {
                "defaults": {
                  VIcon: {
                    icon,
                    size: 'x-small'
                  }
                }
              }, {
                default: () => [slots.thumb({
                  ...slotProps,
                  icon
                })]
              }) : _createVNode$1(VScaleTransition, null, {
                default: () => [!props.loading ? icon && _createVNode$1(VIcon, {
                  "key": String(icon),
                  "icon": icon,
                  "size": "x-small"
                }, null) : _createVNode$1(LoaderSlot, {
                  "name": "v-switch",
                  "active": true,
                  "color": isValid.value === false ? undefined : loaderColor.value
                }, {
                  default: slotProps => slots.loader ? slots.loader(slotProps) : _createVNode$1(VProgressCircular, {
                    "active": slotProps.isActive,
                    "color": slotProps.color,
                    "indeterminate": true,
                    "size": "16",
                    "width": "2"
                  }, null)
                })]
              })])]);
            }
          });
        }
      });
    });
    return forwardRefs({}, inputRef);
  }
});

const {unref:_unref,openBlock:_openBlock,createBlock:_createBlock,createCommentVNode:_createCommentVNode,createVNode:_createVNode,withCtx:_withCtx,createElementVNode:_createElementVNode,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,renderList:_renderList,Fragment:_Fragment,createElementBlock:_createElementBlock} = await importShared('vue');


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
  return (_openBlock(), _createElementBlock("div", {
    ref_key: "panelEl",
    ref: panelEl,
    class: "ra-settings"
  }, [
    _createVNode(_unref(VSheet), { color: "transparent" }, {
      default: _withCtx(() => [
        (loading.value)
          ? (_openBlock(), _createBlock(_unref(VProgressLinear), {
              key: 0,
              color: "primary",
              indeterminate: "",
              rounded: "",
              class: "mb-3"
            }))
          : _createCommentVNode("", true),
        _createElementVNode("div", _hoisted_1, [
          _createVNode(_unref(VAvatar), {
            color: "primary",
            variant: "tonal",
            rounded: "lg",
            size: "44"
          }, {
            default: _withCtx(() => [
              _createVNode(_unref(VIcon), {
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
          ? (_openBlock(), _createBlock(_unref(VAlert), {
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
          ? (_openBlock(), _createBlock(_unref(VAlert), {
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
        _createVNode(_unref(VSwitch), {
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
        _createVNode(_unref(VRow), {
          dense: "",
          class: "mt-1"
        }, {
          default: _withCtx(() => [
            _createVNode(_unref(VCol), {
              cols: "12",
              md: "6"
            }, {
              default: _withCtx(() => [
                _createVNode(_unref(VTextField), {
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
            _createVNode(_unref(VCol), {
              cols: "12",
              md: "6"
            }, {
              default: _withCtx(() => [
                _createVNode(_unref(VTextField), {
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
        _createVNode(_unref(VDivider), { class: "my-4" }),
        _createElementVNode("div", _hoisted_4, [
          _createVNode(_unref(VIcon), {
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
          ? (_openBlock(), _createBlock(_unref(VRow), {
              key: 3,
              dense: "",
              align: "center",
              class: "mb-2"
            }, {
              default: _withCtx(() => [
                _createVNode(_unref(VCol), {
                  cols: "12",
                  sm: "8"
                }, {
                  default: _withCtx(() => [
                    _createVNode(_unref(VSelect), {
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
                _createVNode(_unref(VCol), {
                  cols: "12",
                  sm: "4"
                }, {
                  default: _withCtx(() => [
                    _createVNode(_unref(VBtn), {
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
          ? (_openBlock(), _createBlock(_unref(VAlert), {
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
          return (_openBlock(), _createBlock(_unref(VCard), {
            key: row.id,
            variant: "tonal",
            rounded: "lg",
            class: "ra-binding-row mb-3"
          }, {
            default: _withCtx(() => [
              _createVNode(_unref(VCardText), null, {
                default: _withCtx(() => [
                  _createElementVNode("div", _hoisted_5, [
                    _createVNode(_unref(VChip), {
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
                    _createVNode(_unref(VSpacer)),
                    _createVNode(_unref(VSwitch), {
                      modelValue: row.enabled,
                      "onUpdate:modelValue": [$event => ((row.enabled) = $event), onEdit],
                      color: "primary",
                      label: "启用",
                      density: "compact",
                      inset: "",
                      "hide-details": ""
                    }, null, 8, ["modelValue", "onUpdate:modelValue"]),
                    _createVNode(_unref(VBtn), {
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
                  _createVNode(_unref(VRow), { dense: "" }, {
                    default: _withCtx(() => [
                      _createVNode(_unref(VCol), {
                        cols: "12",
                        md: "6"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_unref(VTextField), {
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
                      _createVNode(_unref(VCol), {
                        cols: "12",
                        md: "6"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_unref(VSelect), {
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
                      _createVNode(_unref(VCol), { cols: "12" }, {
                        default: _withCtx(() => [
                          _createVNode(_unref(VTextField), {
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
                      _createVNode(_unref(VCol), { cols: "12" }, {
                        default: _withCtx(() => [
                          _createVNode(_unref(VTextField), {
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
          _createVNode(_unref(VBtn), {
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
        _createVNode(_unref(VDivider), { class: "my-4" }),
        _createElementVNode("div", _hoisted_7, [
          _createVNode(_unref(VIcon), {
            color: "primary",
            icon: "mdi-timer-cog-outline",
            class: "mt-1"
          }),
          _cache[16] || (_cache[16] = _createElementVNode("div", null, [
            _createElementVNode("div", { class: "text-subtitle-1 font-weight-bold" }, "巡检与入库"),
            _createElementVNode("div", { class: "text-caption text-medium-emphasis" }, "启用且配置完整后，后台定时任务按间隔自动巡检。")
          ], -1))
        ]),
        _createVNode(_unref(VRow), { dense: "" }, {
          default: _withCtx(() => [
            _createVNode(_unref(VCol), {
              cols: "12",
              sm: "6"
            }, {
              default: _withCtx(() => [
                _createVNode(_unref(VTextField), {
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
            _createVNode(_unref(VCol), {
              cols: "12",
              sm: "6"
            }, {
              default: _withCtx(() => [
                _createVNode(_unref(VTextField), {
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
          ? (_openBlock(), _createBlock(_unref(VAlert), {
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
        _createVNode(_unref(VDivider), { class: "my-4" }),
        _createElementVNode("div", _hoisted_8, [
          _createVNode(_unref(VIcon), {
            size: "small",
            color: "medium-emphasis",
            icon: "mdi-information-outline"
          }),
          _createElementVNode("span", _hoisted_9, _toDisplayString(loading.value ? '正在读取配置…' : summary.value), 1),
          _createVNode(_unref(VSpacer)),
          _createVNode(_unref(VBtn), {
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
          _createVNode(_unref(VBtn), {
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
const SettingsPanel = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-3605f116"]]);

export { SettingsPanel as S };
