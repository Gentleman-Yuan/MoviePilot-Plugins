import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { _ as _export_sfc } from './_plugin-vue_export-helper-pcqpp-6-.js';

// Client-side mirror of the pure normalization in engine.py / bindings.py /
// metatube_features.py.  The settings dialog uses it to compare what it sent
// with what the backend read back, without treating harmless server-side
// canonicalization as a failed save.

const DEFAULT_FEATURES = Object.freeze({
  enable_collections: false,
  enable_directors: true,
  enable_ratings: true,
  enable_trailers: false,
  enable_real_actor_names: false,
  enable_badges: false,
  badge_url: 'zimu.png',
  primary_image_ratio: -1,
  default_image_quality: 90,
  enable_movie_provider_filter: false,
  movie_provider_filter: '',
  enable_template: false,
  name_template: '{number} {title}',
  tagline_template: '配信開始日 {date}',
  translation_mode: 'disabled',
  translation_engine: 'baidu',
  translation_baidu_app_id: '',
  translation_baidu_app_key: '',
  translation_google_api_key: '',
  translation_google_api_url: '',
  translation_deepl_api_key: '',
  translation_deepl_api_url: '',
  translation_openai_api_key: '',
  translation_openai_api_url: '',
  translation_openai_model: '',
  enable_title_substitution: false,
  title_substitution_table: '',
  enable_actor_substitution: false,
  actor_substitution_table: '',
  enable_genre_substitution: false,
  genre_substitution_table: '',
});

const FEATURE_SWITCH_KEYS = Object.freeze([
  'enable_collections', 'enable_directors', 'enable_ratings', 'enable_trailers',
  'enable_real_actor_names', 'enable_badges', 'enable_movie_provider_filter',
  'enable_template', 'enable_title_substitution', 'enable_actor_substitution',
  'enable_genre_substitution',
]);

const FEATURE_TEXT_KEYS = Object.freeze([
  'movie_provider_filter', 'translation_baidu_app_id', 'translation_baidu_app_key',
  'translation_google_api_key', 'translation_google_api_url',
  'translation_deepl_api_key', 'translation_deepl_api_url',
  'translation_openai_api_key', 'translation_openai_api_url',
  'translation_openai_model', 'title_substitution_table',
  'actor_substitution_table', 'genre_substitution_table',
]);

const FEATURE_TEXT_LIMITS = Object.freeze({
  translation_openai_model: 200,
  title_substitution_table: 20000,
  actor_substitution_table: 20000,
  genre_substitution_table: 20000,
});

const TRANSLATION_MODES = new Set(['disabled', 'title', 'summary', 'both']);
const TRANSLATION_ENGINES = new Set(['googlefree', 'google', 'baidu', 'deepl', 'openai']);

function hasOwn(object, key) {
  return Object.prototype.hasOwnProperty.call(object, key)
}

function trimmedText(value) {
  return value === null || value === undefined ? '' : String(value).trim()
}

// metatube_features._text(): drop NULs, trim, then truncate by Unicode code
// points (not UTF-16 code units).
function cleanFeatureText(value, limit = 4096) {
  if (value === null || value === undefined) return ''
  let text = typeof value === 'string' ? value : String(value);
  text = text.replace(/\u0000/g, '').trim();
  const chars = Array.from(text);
  return chars.length > limit ? chars.slice(0, limit).join('') : text
}

function backendFlag(value, fallback = false) {
  if (value === undefined) return fallback
  if (typeof value === 'string') {
    return ['1', 'true', 'yes', 'on', 'enabled'].includes(value.trim().toLowerCase())
  }
  return Boolean(value)
}

function bindingFlag(value, fallback = true) {
  if (typeof value === 'boolean') return value
  if (typeof value === 'number') return Boolean(value)
  if (typeof value === 'string') {
    const text = value.trim().toLowerCase();
    if (['1', 'true', 'yes', 'on', 'enabled'].includes(text)) return true
    if (['0', 'false', 'no', 'off', 'disabled', ''].includes(text)) return false
  }
  return fallback
}

function normalizeProfile(value) {
  const text = String(value || '').trim().toLowerCase();
  return text === 'emby' ? 'emby' : 'feiniu'
}

function integerOrDefault(value, fallback) {
  if (value === null || value === undefined || value === '') return fallback
  const number = Number(value);
  return Number.isFinite(number) ? Math.trunc(number) : fallback
}

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value))
}

// Python's str.casefold() expands a handful of characters that toLowerCase()
// leaves alone.  Provider de-duplication uses casefold() on the backend.
const CASEFOLD_EXTRA = Object.freeze({
  'ß': 'ss', 'ſ': 's', 'ς': 'σ', 'µ': 'μ',
  'ϐ': 'β', 'ϑ': 'θ', 'ϕ': 'φ', 'ϖ': 'π', 'ϰ': 'κ', 'ϱ': 'ρ', 'ϵ': 'ε',
  'և': 'եւ', 'ŉ': 'ʼn', 'ǰ': 'ǰ', 'ͅ': 'ι', 'ΐ': 'ΐ', 'ΰ': 'ΰ',
  'ﬀ': 'ff', 'ﬁ': 'fi', 'ﬂ': 'fl', 'ﬃ': 'ffi', 'ﬄ': 'ffl', 'ﬅ': 'st', 'ﬆ': 'st',
});

function casefoldKey(text) {
  return Array.from(text.toLowerCase()).map(ch => CASEFOLD_EXTRA[ch] || ch).join('')
}

function normalizeProviderList(value) {
  const seen = new Set();
  const result = [];
  for (const part of cleanFeatureText(value, 4096).split(',')) {
    const name = part.trim();
    if (!name) continue
    if (Array.from(name).length > 128) continue
    const key = casefoldKey(name);
    if (seen.has(key)) continue
    seen.add(key);
    result.push(name);
  }
  return result
}

function canonicalMetaTubeUrl(raw) {
  if (typeof raw !== 'string') return ''
  const text = raw.trim();
  if (!text || Array.from(text).length > 2048 || /[\\?#]/.test(text)
    || Array.from(text).some(ch => ch.codePointAt(0) <= 32 || ch.codePointAt(0) === 127)) return ''
  const parts = /^([A-Za-z][A-Za-z0-9+.-]*):\/\/([^/]*)(\/.*)?$/.exec(text);
  if (!parts) return ''
  const scheme = parts[1].toLowerCase();
  if (scheme !== 'http' && scheme !== 'https') return ''
  const authority = parts[2];
  const path = parts[3] || '';
  if (!authority || authority.includes('@') || authority.includes('%')) return ''
  let host = '';
  let port = '';
  let hostText = '';
  if (authority.startsWith('[')) {
    const ipv6 = /^\[([^\]]+)\](?::([0-9]+))?$/.exec(authority);
    if (!ipv6) return ''
    host = ipv6[1].toLowerCase();
    port = ipv6[2] || '';
    if (!host.includes(':') || host.includes('%')) return ''
    try {
      // URL is used only as an IPv6 syntax validator; the backend keeps the
      // address spelling from the request instead of compressing it.
      new URL(`http://[${host}]/`);
    } catch (_) {
      return ''
    }
    hostText = `[${host}]`;
  } else {
    if (authority.includes('[') || authority.includes(']')) return ''
    const hostPort = /^([^:]+)(?::([0-9]+))?$/.exec(authority);
    if (!hostPort) return ''
    host = hostPort[1].toLowerCase();
    port = hostPort[2] || '';
    if (host.length > 253 || host.split('.').some(label => !/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label))) return ''
    hostText = host;
  }
  if (port) {
    const portNumber = Number(port);
    if (!Number.isInteger(portNumber) || portNumber < 0 || portNumber > 65535 || String(portNumber) !== port) return ''
  }
  const netloc = hostText + (port ? `:${port}` : '');
  if (authority.toLowerCase() !== netloc) return ''
  if (path.replace(/\/+$/, '') !== '' && path.replace(/\/+$/, '') !== '/v1') return ''
  return `${scheme}://${netloc}`
}

function metaTubeUrlProblem(raw) {
  if (typeof raw !== 'string' || !raw.trim()) {
    return '请填写 MetaTube 服务地址，例如 http://192.168.5.120:18080。'
  }
  if (canonicalMetaTubeUrl(raw)) return ''
  return 'MetaTube 地址无效：只填写服务根地址（http/https，可带 /v1），不要包含账号、查询参数或其他路径。'
}

function canonicalBindings(rows) {
  if (!Array.isArray(rows)) return []
  return rows
    .filter(row => row && typeof row === 'object' && !Array.isArray(row))
    .map(row => {
      const id = typeof row.id === 'string' ? row.id.trim() : '';
      const name = typeof row.name === 'string' ? row.name.trim() : '';
      const download = typeof (row.download_root || row.download_path) === 'string'
        ? (row.download_root || row.download_path).trim() : '';
      const library = typeof (row.library_root || row.library_path) === 'string'
        ? (row.library_root || row.library_path).trim() : '';
      const stripped = download.replace(/[\/\\]+$/, '');
      const base = stripped.slice(stripped.lastIndexOf('/') + 1);
      return {
        id,
        name: name || base || id || '',
        download_root: download,
        library_root: library,
        media_profile: normalizeProfile(row.media_profile),
        enabled: bindingFlag(row.enabled, true),
      }
    })
}

function canonicalRatio(value) {
  if (value === null || value === undefined || value === '') return -1
  const number = Number(value);
  return Number.isFinite(number) && number !== 0 ? number : -1
}

function canonicalQuality(value) {
  let quality = 90;
  if (value !== null && value !== undefined && value !== '') {
    const number = Number(value);
    if (Number.isFinite(number)) quality = Math.trunc(number);
  }
  return clamp(quality, 0, 100)
}

function canonicalFeatures(cfg) {
  const out = {};
  for (const key of FEATURE_SWITCH_KEYS) out[key] = backendFlag(cfg[key], DEFAULT_FEATURES[key]);
  out.badge_url = cleanFeatureText(cfg.badge_url, 2048) || DEFAULT_FEATURES.badge_url;
  out.primary_image_ratio = canonicalRatio(cfg.primary_image_ratio);
  out.default_image_quality = canonicalQuality(cfg.default_image_quality);
  out.movie_provider_filter = normalizeProviderList(cfg.movie_provider_filter).join(',');
  out.name_template = cleanFeatureText(cfg.name_template, 300) || DEFAULT_FEATURES.name_template;
  out.tagline_template = cleanFeatureText(cfg.tagline_template, 300) || DEFAULT_FEATURES.tagline_template;
  const mode = cleanFeatureText(cfg.translation_mode, 32).toLowerCase();
  out.translation_mode = TRANSLATION_MODES.has(mode) ? mode : 'disabled';
  const engine = cleanFeatureText(cfg.translation_engine, 64).toLowerCase()
    .replaceAll('-', '').replaceAll('_', '').replaceAll(' ', '');
  out.translation_engine = TRANSLATION_ENGINES.has(engine) ? engine : 'baidu';
  for (const key of FEATURE_TEXT_KEYS) {
    if (key === 'movie_provider_filter') continue
    out[key] = cleanFeatureText(cfg[key], FEATURE_TEXT_LIMITS[key] || 4096);
  }
  return out
}

function canonicalizeSettings(input) {
  const cfg = input && typeof input === 'object' ? input : {};
  const rawUrl = trimmedText(cfg.metatube_url);
  const canonicalUrl = canonicalMetaTubeUrl(rawUrl);
  const javdbUsername = trimmedText(cfg.javdb_username);
  const javdbPassword = cfg.javdb_password ? String(cfg.javdb_password) : '';
  const javdbToken = trimmedText(cfg.javdb_token);
  const tpdbToken = trimmedText(cfg.tpdb_token);
  const javdbReady = Boolean(javdbToken || (javdbUsername && javdbPassword));
  const tpdbReady = Boolean(tpdbToken);
  const javdbRequested = hasOwn(cfg, 'javdb_enabled') ? backendFlag(cfg.javdb_enabled) : javdbReady;
  const tpdbRequested = hasOwn(cfg, 'tpdb_enabled') ? backendFlag(cfg.tpdb_enabled) : tpdbReady;
  const interval = clamp(integerOrDefault(cfg.scan_interval, 5), 3, 3600);
  const limit = clamp(integerOrDefault(cfg.run_limit, 5), 1, 50);
  return {
    enabled: Boolean(cfg.enabled),
    metatube_enabled: backendFlag(cfg.metatube_enabled, true),
    // init_plugin keeps an invalid URL visible for correction; a valid URL is
    // read back in normalize_base_url() form (lower-case host, explicit port
    // preserved, /v1 suffix removed).
    metatube_url: canonicalUrl || rawUrl,
    metatube_token: trimmedText(cfg.metatube_token),
    javdb_enabled: javdbRequested && javdbReady,
    javdb_username: javdbUsername,
    javdb_password: javdbPassword,
    javdb_token: javdbToken,
    tpdb_enabled: tpdbRequested && tpdbReady,
    tpdb_token: tpdbToken,
    bindings: canonicalBindings(cfg.bindings),
    scan_interval: interval,
    run_limit: limit,
    media_profile: normalizeProfile(cfg.media_profile),
    ...canonicalFeatures(cfg),
  }
}

function canonicalSignature(input) {
  return JSON.stringify(canonicalizeSettings(input))
}

const {resolveComponent:_resolveComponent,openBlock:_openBlock,createBlock:_createBlock,createCommentVNode:_createCommentVNode,createVNode:_createVNode,withCtx:_withCtx,createElementVNode:_createElementVNode,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,renderList:_renderList,Fragment:_Fragment,createElementBlock:_createElementBlock,normalizeClass:_normalizeClass} = await importShared('vue');


const _hoisted_1 = { class: "ra-head" };
const _hoisted_2 = { class: "ra-head-text" };
const _hoisted_3 = { class: "ra-subtitle text-caption text-medium-emphasis" };
const _hoisted_4 = { class: "ps-5 mt-1" };
const _hoisted_5 = { class: "ra-section-title" };
const _hoisted_6 = { class: "ra-source-grid" };
const _hoisted_7 = { class: "ra-source-column" };
const _hoisted_8 = { class: "ra-source-head" };
const _hoisted_9 = { class: "ra-source-body" };
const _hoisted_10 = { class: "ra-source-url" };
const _hoisted_11 = { class: "ra-source-head" };
const _hoisted_12 = { class: "ra-source-body" };
const _hoisted_13 = { class: "ra-source-url" };
const _hoisted_14 = { class: "ra-source-head" };
const _hoisted_15 = { class: "ra-source-body" };
const _hoisted_16 = { class: "ra-source-url" };
const _hoisted_17 = { class: "ra-section-title" };
const _hoisted_18 = { class: "ra-actions-row" };
const _hoisted_19 = { class: "ra-bind-title" };
const _hoisted_20 = { class: "ra-bind-fields" };
const _hoisted_21 = { class: "ra-bind-foot" };
const _hoisted_22 = { class: "ra-two-col" };
const _hoisted_23 = { class: "ra-foot" };
const _hoisted_24 = { class: "ra-summary text-body-2 text-medium-emphasis" };
const _hoisted_25 = { class: "ra-dialog-section" };
const _hoisted_26 = { class: "ra-dialog-title" };
const _hoisted_27 = { class: "ra-two-col" };
const _hoisted_28 = { class: "ra-dialog-section" };
const _hoisted_29 = { class: "ra-dialog-title" };
const _hoisted_30 = { class: "ra-feature-grid" };
const _hoisted_31 = { class: "ra-feature-row" };
const _hoisted_32 = { class: "ra-feature-row" };
const _hoisted_33 = { class: "ra-feature-row" };
const _hoisted_34 = { class: "ra-feature-row" };
const _hoisted_35 = { class: "ra-feature-row" };
const _hoisted_36 = { class: "ra-dialog-section" };
const _hoisted_37 = { class: "ra-dialog-title" };
const _hoisted_38 = { class: "ra-feature-grid ra-feature-single" };
const _hoisted_39 = { class: "ra-feature-row" };
const _hoisted_40 = {
  key: 0,
  class: "ra-stack-field"
};
const _hoisted_41 = { class: "ra-two-col ra-two-col-tight" };
const _hoisted_42 = { class: "ra-dialog-section" };
const _hoisted_43 = { class: "ra-dialog-title" };
const _hoisted_44 = { class: "ra-feature-grid ra-feature-single" };
const _hoisted_45 = { class: "ra-feature-row" };
const _hoisted_46 = { class: "ra-dialog-section" };
const _hoisted_47 = { class: "ra-dialog-title" };
const _hoisted_48 = { class: "ra-feature-grid ra-feature-single" };
const _hoisted_49 = { class: "ra-feature-row" };
const _hoisted_50 = { class: "ra-stack-field" };
const _hoisted_51 = { class: "ra-dialog-section" };
const _hoisted_52 = { class: "ra-dialog-title" };
const _hoisted_53 = { class: "ra-two-col ra-two-col-tight" };
const _hoisted_54 = { class: "ra-hint text-caption text-medium-emphasis ra-hint-tight" };
const _hoisted_55 = {
  key: 0,
  class: "ra-two-col ra-two-col-tight ra-field-row"
};
const _hoisted_56 = {
  key: 1,
  class: "ra-two-col ra-two-col-tight ra-field-row"
};
const _hoisted_57 = {
  key: 2,
  class: "ra-two-col ra-two-col-tight ra-field-row"
};
const _hoisted_58 = {
  key: 3,
  class: "ra-three-col ra-field-row"
};
const _hoisted_59 = { class: "ra-dialog-section" };
const _hoisted_60 = { class: "ra-dialog-title" };
const _hoisted_61 = { class: "ra-feature-grid ra-feature-single" };
const _hoisted_62 = { class: "ra-feature-row" };
const _hoisted_63 = { class: "ra-feature-grid ra-feature-single" };
const _hoisted_64 = { class: "ra-feature-row" };
const _hoisted_65 = { class: "ra-feature-grid ra-feature-single" };
const _hoisted_66 = { class: "ra-feature-row" };
const _hoisted_67 = { class: "ra-dialog-section" };
const _hoisted_68 = { class: "ra-dialog-title" };
const _hoisted_69 = { class: "ra-stack-field ra-stack-field-tight" };
const _hoisted_70 = { class: "ra-dialog-section" };
const _hoisted_71 = { class: "ra-dialog-title" };
const _hoisted_72 = {
  key: 0,
  class: "ps-5"
};
const _hoisted_73 = { key: 1 };

const {computed,inject,nextTick,onMounted,reactive,ref} = await importShared('vue');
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
// 官方 Page/Config 宿主会注入主应用统一 Toast；不要在本插件另建 VSnackbar。
// 旧宿主未提供该注入时保持配置窗打开，让下方已有的页内成功提示可见。
const hostToast = inject('moviepilot:toast', null);

const base = computed(() => `plugin/${props.pluginId || 'RaccoonAdult'}`);
const version = ref('0.3.0');
const form = reactive({
  enabled: false,
  metatube_enabled: true,
  url: '',
  token: '',
  javdb_enabled: false,
  javdb_username: '',
  javdb_password: '',
  javdb_token: '',
  tpdb_enabled: false,
  tpdb_token: '',
  interval: 5,
  limit: 5,
  bindings: [],
  media_profile: 'feiniu',
  ...DEFAULT_FEATURES,
});
const directories = ref([]);
const pick = ref('');
const loading = ref(false);
const saving = ref(false);
const checking = ref(false);
const metatubeDialog = ref(false);
const javdbDialog = ref(false);
const tpdbDialog = ref(false);
const notice = ref('');
const failures = ref([]);
const errorDialog = reactive({ show: false, title: '', lines: [] });
const checkResult = ref(null);
const loadedSnapshot = ref('');
const panelEl = ref(null);
const reveal = reactive({
  metatube: false, javdb_token: false, javdb_password: false,
  tpdb: false, translation: false,
});

const featureDetailKeys = [
  'enable_collections', 'enable_directors', 'enable_ratings', 'enable_trailers',
  'enable_real_actor_names', 'enable_badges', 'enable_movie_provider_filter',
  'enable_template', 'enable_title_substitution', 'enable_actor_substitution',
  'enable_genre_substitution',
];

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
function asNumber(value, fallback) {
  const n = Number(value);
  return Number.isFinite(n) ? n : fallback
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
  form.metatube_enabled = c.metatube_enabled === undefined ? true : Boolean(c.metatube_enabled);
  form.url = c.metatube_url || '';
  form.token = c.metatube_token || '';
  form.javdb_enabled = Boolean(c.javdb_enabled);
  form.javdb_username = c.javdb_username || '';
  form.javdb_password = c.javdb_password || '';
  form.javdb_token = c.javdb_token || '';
  form.tpdb_enabled = Boolean(c.tpdb_enabled);
  form.tpdb_token = c.tpdb_token || '';
  form.interval = asInt(c.scan_interval ?? 5, 5);
  form.limit = asInt(c.run_limit ?? 5, 5);
  form.media_profile = c.media_profile === 'emby' ? 'emby' : 'feiniu';
  form.bindings = rowsFrom(c.bindings);
  for (const key of FEATURE_SWITCH_KEYS) {
    form[key] = c[key] === undefined ? DEFAULT_FEATURES[key] : Boolean(c[key]);
  }
  for (const key of FEATURE_TEXT_KEYS) form[key] = c[key] ?? DEFAULT_FEATURES[key];
  form.badge_url = c.badge_url || DEFAULT_FEATURES.badge_url;
  form.name_template = c.name_template || DEFAULT_FEATURES.name_template;
  form.tagline_template = c.tagline_template || DEFAULT_FEATURES.tagline_template;
  form.translation_mode = c.translation_mode || DEFAULT_FEATURES.translation_mode;
  form.translation_engine = c.translation_engine || DEFAULT_FEATURES.translation_engine;
  form.primary_image_ratio = asNumber(c.primary_image_ratio, DEFAULT_FEATURES.primary_image_ratio);
  form.default_image_quality = asInt(c.default_image_quality, DEFAULT_FEATURES.default_image_quality);
  directories.value = Array.isArray(c.directories) ? c.directories : [];
  if (c.version) version.value = String(c.version);
  loadedSnapshot.value = signature();
}
function collectModel() {
  const model = {
    enabled: Boolean(form.enabled),
    metatube_enabled: Boolean(form.metatube_enabled),
    metatube_url: (form.url || '').trim(),
    metatube_token: (form.token || '').trim(),
    javdb_enabled: Boolean(form.javdb_enabled),
    javdb_username: (form.javdb_username || '').trim(),
    javdb_password: form.javdb_password || '',
    javdb_token: (form.javdb_token || '').trim(),
    tpdb_enabled: Boolean(form.tpdb_enabled),
    tpdb_token: (form.tpdb_token || '').trim(),
    bindings: rowsFrom(form.bindings).map(row => ({
      ...row,
      name: row.name.trim(),
      download_root: row.download_root.trim(),
      library_root: row.library_root.trim(),
    })),
    scan_interval: Number(form.interval),
    run_limit: Number(form.limit),
    media_profile: form.media_profile === 'emby' ? 'emby' : 'feiniu',
    badge_url: (form.badge_url || '').trim(),
    name_template: (form.name_template || '').trim(),
    tagline_template: (form.tagline_template || '').trim(),
    translation_mode: form.translation_mode,
    translation_engine: form.translation_engine,
    primary_image_ratio: Number(form.primary_image_ratio),
    default_image_quality: Number(form.default_image_quality),
  };
  for (const key of FEATURE_SWITCH_KEYS) model[key] = Boolean(form[key]);
  for (const key of FEATURE_TEXT_KEYS) model[key] = (form[key] || '').trim();
  return model
}
function signature() {
  return canonicalSignature(collectModel())
}
const dirty = computed(() => loadedSnapshot.value !== '' && signature() !== loadedSnapshot.value);
// 名称可以留空：后端会按下载目录名自动推导，与手填一样用于界面显示。
const enabledBindings = computed(() => form.bindings.filter(row => row.enabled && row.download_root.trim() && row.library_root.trim()).length);
const intervalText = computed(() => {
  const n = Number(form.interval);
  if (!Number.isInteger(n) || n < 3 || n > 3600) return `${form.interval || '—'} 秒`
  if (n < 60) return `${n} 秒`
  if (n % 60 === 0) return `${n / 60} 分钟`
  return `${Math.floor(n / 60)} 分 ${n % 60} 秒`
});
const activeFeatureCount = computed(() => {
  let count = featureDetailKeys.filter(key => form[key]).length;
  if (form.translation_mode !== 'disabled') count += 1;
  return count
});
const sourceLabels = computed(() => [
  form.metatube_enabled ? 'MetaTube' : '',
  form.javdb_enabled ? 'JavDB' : '',
  form.tpdb_enabled ? 'ThePornDB' : '',
].filter(Boolean));
const javdbCredentialCount = computed(() => [
  form.javdb_username, form.javdb_password, form.javdb_token,
].filter(value => String(value || '').trim()).length);
const javdbSummary = computed(() => {
  if (String(form.javdb_token || '').trim()) return '登录令牌已自动生成'
  const hasUser = Boolean(String(form.javdb_username || '').trim());
  const hasPassword = Boolean(String(form.javdb_password || '').trim());
  if (hasUser && hasPassword) return '账号和密码已填写 · 登录后自动生成令牌'
  if (hasUser || hasPassword) return '账号或密码未填完整'
  return '尚未填写账号和密码'
});
const tpdbSummary = computed(() => String(form.tpdb_token || '').trim()
  ? '访问令牌已填写' : '尚未填写访问令牌');
const summary = computed(() => {
  const sources = sourceLabels.value.length ? `刮削源 ${sourceLabels.value.join(' → ')}` : '未启用刮削源';
  return `${sources} · 已启用 ${enabledBindings.value}/${form.bindings.length} 条绑定 · 每 ${intervalText.value}检查文件变化（无变化不刮削）`
});

const translationModeItems = [
  { title: '关闭翻译', value: 'disabled' },
  { title: '仅标题', value: 'title' },
  { title: '仅简介', value: 'summary' },
  { title: '标题和简介', value: 'both' },
];
const translationEngineItems = [
  { title: '百度翻译', value: 'baidu' },
  { title: 'Google 翻译', value: 'google' },
  { title: 'Google（免费）', value: 'googlefree' },
  { title: 'DeepL', value: 'deepl' },
  { title: 'OpenAI', value: 'openai' },
];
const profileItems = [
  { title: '飞牛影视', value: 'feiniu' },
  { title: 'Emby', value: 'emby' },
];

function clearFeedback() {
  notice.value = '';
  failures.value = [];
  checkResult.value = null;
}
function showFailure(title, lines) {
  errorDialog.title = title;
  errorDialog.lines = (Array.isArray(lines) ? lines : [lines]).filter(Boolean);
  errorDialog.show = true;
}
function sourceReady(name, model = collectModel()) {
  if (name === 'metatube') return Boolean(model.metatube_enabled && model.metatube_url && !urlProblem(model.metatube_url))
  if (name === 'javdb') return Boolean(model.javdb_token || (model.javdb_username && model.javdb_password))
  if (name === 'tpdb') return Boolean(model.tpdb_token)
  return false
}
function sourceEnableProblem(name, model = collectModel()) {
  if (name === 'javdb' && !sourceReady('javdb', model)) {
    return '请先在“配置 JavDB”中填写账号和密码。登录令牌由系统自动生成，不需要手动填写。'
  }
  if (name === 'tpdb' && !sourceReady('tpdb', model)) {
    return '请先在“配置 ThePornDB”中填写访问令牌。'
  }
  if (name === 'metatube' && model.metatube_enabled) {
    if (!model.metatube_url) return '已启用 MetaTube，请先在“配置 MetaTube 功能”中填写服务地址。'
    const problem = urlProblem(model.metatube_url);
    if (problem) return 'MetaTube：' + problem
  }
  return ''
}
function setPluginEnabled(next) {
  if (next) {
    const model = collectModel();
    const names = ['metatube', 'javdb', 'tpdb'].filter(name => model[`${name}_enabled`]);
    if (!names.length) {
      showFailure('无法启用插件', ['请先启用并配置至少一个刮削源（MetaTube、JavDB 或 ThePornDB）。']);
      resetRejectedSwitch('enabled');
      return
    }
    if (!names.some(name => sourceReady(name, model))) {
      const reasons = names.map(name => sourceEnableProblem(name, model)).filter(Boolean);
      showFailure('无法启用插件', reasons.length ? reasons : ['请先填写所选刮削源的凭据或服务地址。']);
      resetRejectedSwitch('enabled');
      return
    }
  }
  form.enabled = Boolean(next);
  onEdit();
}
function resetRejectedSwitch(key) {
  // A controlled v-switch can keep its optimistic internal state when the
  // parent rejects an enable without changing the prop. Pass through the
  // requested state for one render, then restore the authoritative false.
  form[key] = true;
  nextTick(() => {
    form[key] = false;
    onEdit();
  });
}
function setSourceEnabled(name, next) {
  if (next) {
    const reason = sourceEnableProblem(name);
    if (reason) {
      showFailure(`无法启用 ${name === 'javdb' ? 'JavDB' : 'ThePornDB'}`, [reason]);
      resetRejectedSwitch(`${name}_enabled`);
      return
    }
  }
  form[`${name}_enabled`] = Boolean(next);
  onEdit();
}
// 凭据输入过程中不改变启用开关。用户全选删除旧值准备重输时，开关必须
// 保持开启；真正未填完整时由保存校验明确提示，而不是静默停用该源。
function onEdit() {
  clearFeedback();
}
function openMetatubeConfig() {
  metatubeDialog.value = true;
}
function openJavdbConfig() {
  javdbDialog.value = true;
}
function openTpdbConfig() {
  tpdbDialog.value = true;
}
function urlProblem(raw) {
  return metaTubeUrlProblem(raw)
}
function isAbsolutePath(value) {
  return value.startsWith('/') || /^[A-Za-z]:[\\/]/.test(value)
}
function normalizedPath(value) {
  return (value || '').replace(/\\/g, '/').replace(/\/+$/, '') || (String(value || '').startsWith('/') ? '/' : '')
}
function samePath(a, b) {
  return Boolean(normalizedPath(a)) && normalizedPath(a) === normalizedPath(b)
}
function pathsOverlap(a, b) {
  const x = normalizedPath(a);
  const y = normalizedPath(b);
  if (x === '/' || y === '/') return true
  return x === y || x.startsWith(y + '/') || y.startsWith(x + '/')
}
function isManagedBinding(row) {
  return directories.value.some(d => samePath(d.download_path, row.download_root) && samePath(d.library_path, row.library_root))
}
const pickedDirectory = computed(() => directories.value.find(d => d.key === pick.value) || null);
const pickBound = computed(() => {
  const d = pickedDirectory.value;
  if (!d) return false
  return form.bindings.some(row => samePath(row.download_root, d.download_path) && samePath(row.library_root, d.library_path))
});
function parseProviderList(value) {
  return normalizeProviderList(value)
}
function hasSubstitutionRule(value) {
  return String(value || '').split(/\r?\n/).some(line => {
    if (!line.includes('=')) return false
    return line.split('=')[0].trim().length > 0
  })
}
function featureProblems(model) {
  const problems = [];
  if (model.enable_badges) {
    if (!model.badge_url) problems.push('启用徽章时请填写徽章图片名称或地址（例如 zimu.png）。');
    else if (model.badge_url.length > 2048) problems.push('徽章图片地址不能超过 2048 个字符。');
  }
  if (String(form.primary_image_ratio).trim() === '' || !Number.isFinite(model.primary_image_ratio)
    || model.primary_image_ratio === 0) {
    problems.push('主图裁切比例须为非 0 的有限数值（任意负数使用 MetaTube 默认值）。');
  }
  if (String(form.default_image_quality).trim() === ''
    || !Number.isInteger(model.default_image_quality)
    || model.default_image_quality < 0 || model.default_image_quality > 100) {
    problems.push('默认图片质量须为 0–100 的整数。');
  }
  if (model.enable_movie_provider_filter && !parseProviderList(model.movie_provider_filter).length) {
    problems.push('启用提供方过滤时请填写至少一个提供方名称，用英文逗号分隔，例如 JavBus,FC2。');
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
  for (const [enabledKey, tableKey, label] of [
    ['enable_title_substitution', 'title_substitution_table', '标题替换'],
    ['enable_actor_substitution', 'actor_substitution_table', '演员替换'],
    ['enable_genre_substitution', 'genre_substitution_table', '类型替换'],
  ]) {
    if (model[enabledKey] && !hasSubstitutionRule(model[tableKey])) {
      problems.push(`启用${label}时请至少填写一条“原文=替换内容”规则（等号右侧留空表示删除）。`);
    }
  }
  return problems
}
function collectProblems(requireReady) {
  const model = collectModel();
  const problems = [];
  if (requireReady && !model.enabled) problems.push('插件当前未启用。');
  if (!model.metatube_enabled && !model.javdb_enabled && !model.tpdb_enabled) {
    problems.push('至少需要启用一个刮削源（JavDB、MetaTube 或 ThePornDB）。');
  }
  if (model.metatube_enabled) {
    if (!model.metatube_url) problems.push('已启用 MetaTube，请点击“配置 MetaTube 功能”填写服务地址。');
    else {
      const problem = urlProblem(model.metatube_url);
      if (problem) problems.push(problem);
    }
    problems.push(...featureProblems(model));
  } else if (model.metatube_url) {
    const problem = urlProblem(model.metatube_url);
    if (problem) problems.push(problem);
  }
  if (model.javdb_enabled && !model.javdb_token
    && !(model.javdb_username && model.javdb_password)) {
    problems.push('已启用 JavDB，请先填写账号和密码；登录令牌由系统自动生成，不需要手动填写。');
  }
  if (model.tpdb_enabled && !model.tpdb_token) {
    problems.push('已启用 ThePornDB，请填写访问令牌。');
  }
  if (!Number.isInteger(model.scan_interval) || model.scan_interval < 3 || model.scan_interval > 3600) {
    problems.push('文件变化检查间隔须为 3–3600 秒的整数。');
  }
  if (!Number.isInteger(model.run_limit) || model.run_limit < 1 || model.run_limit > 50) {
    problems.push('每轮最多处理须为 1–50 条的整数。');
  }
  model.bindings.forEach((row, index) => {
    if (!row.enabled) return
    const no = `绑定 ${index + 1}`;
    if (!row.download_root) problems.push(`${no} 缺少下载目录。`);
    else if (!isAbsolutePath(row.download_root)) problems.push(`${no} 的下载目录须为绝对路径。`);
    if (!row.library_root) problems.push(`${no} 缺少媒体库根目录。`);
    else if (!isAbsolutePath(row.library_root)) problems.push(`${no} 的媒体库根目录须为绝对路径。`);
    if (row.download_root && row.library_root && isAbsolutePath(row.download_root) && isAbsolutePath(row.library_root)
      && pathsOverlap(row.download_root, row.library_root)) {
      problems.push(`${no} 的下载目录与媒体库目录不能相同或相互包含。`);
    }
  });
  const filled = model.bindings.filter(row => row.enabled
    && isAbsolutePath(row.download_root) && isAbsolutePath(row.library_root));
  for (let i = 0; i < filled.length; i += 1) {
    for (let j = i + 1; j < filled.length; j += 1) {
      const a = filled[i];
      const b = filled[j];
      const ai = model.bindings.indexOf(a) + 1;
      const bi = model.bindings.indexOf(b) + 1;
      if (pathsOverlap(a.download_root, b.download_root)) {
        problems.push(`绑定 ${bi} 的下载目录与绑定 ${ai} 的下载目录重叠。`);
      }
      if (pathsOverlap(a.download_root, b.library_root) || pathsOverlap(b.download_root, a.library_root)) {
        problems.push(`绑定 ${ai} 与绑定 ${bi} 的下载目录和媒体库目录重叠或嵌套。`);
      }
      if (!samePath(a.library_root, b.library_root) && pathsOverlap(a.library_root, b.library_root)) {
        problems.push(`绑定 ${ai} 与绑定 ${bi} 的媒体库目录相互嵌套。`);
      }
    }
  }
  if (requireReady && !model.bindings.some(row => row.enabled)) {
    problems.push('至少需要一条启用的目录绑定。');
  }
  return [...new Set(problems)]
}
function addBlank() {
  onEdit();
  form.bindings.push({
    id: newId(), name: '', download_root: '', library_root: '',
    media_profile: form.media_profile === 'emby' ? 'emby' : 'feiniu', enabled: true,
  });
  nextTick(() => {
    const rows = panelEl.value?.querySelectorAll('.ra-binding-row') || [];
    const input = rows[rows.length - 1]?.querySelector('input');
    if (input) input.focus();
  });
}
function addFromDirectory() {
  const d = pickedDirectory.value;
  if (!d) return
  clearFeedback();
  if (form.bindings.some(row => samePath(row.download_root, d.download_path)
    && samePath(row.library_root, d.library_path))) {
    failures.value = ['该 MoviePilot 目录已经在绑定列表中。'];
    return
  }
  form.bindings.push({
    id: newId(), name: d.name || '', download_root: d.download_path || '',
    library_root: d.library_path || '', media_profile: form.media_profile === 'emby' ? 'emby' : 'feiniu',
    enabled: true,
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
    failures.value = problems;
    showFailure('无法保存设置', problems);
    return
  }
  saving.value = true;
  const previousSnapshot = loadedSnapshot.value;
  const wantedSignature = signature();
  try {
    if (!props.directSave) {
      emit('save', model);
      return
    }
    const raw = await props.api.put(base.value, model);
    // PUT 的成功与拒绝都是顶层 {success, message} envelope。必须先看原始
    // 响应，不能先 unwrap（拒绝时的 data:null 会把失败伪装成空值）。
    const res = raw && typeof raw === 'object' && raw.success === undefined
      && raw.data && typeof raw.data === 'object' && raw.data.success !== undefined
      ? raw.data : raw;
    if (res && res.success === false) {
      throw new Error(res.message || res.detail || 'MoviePilot 拒绝了这次保存')
    }
    const ok = await load(true);
    if (ok && loadedSnapshot.value === wantedSignature) {
      const savedNotice = model.enabled
        ? `设置已保存，当前启用 ${sourceLabels.value.join(' → ')}；插件将每 ${intervalText.value}检查文件变化，有新视频才唤醒刮削。`
        : '设置已保存。插件当前处于停用状态，启用后会按文件变化唤醒刮削。';
      notice.value = savedNotice;
      emit('saved', model);
      if (hostToast && typeof hostToast.success === 'function') {
        hostToast.success('插件 浣熊成人刮削增强版 配置已保存');
        emit('close');
      }
    } else {
      if (ok) {
        // 宿主接受请求但回读内容不一致：恢复刚才的草稿并保留 dirty，
        // 不关闭弹窗，避免把未生效的修改当成保存成功。
        apply({ ...model, directories: directories.value, version: version.value });
        loadedSnapshot.value = previousSnapshot;
      }
      const why = failures.value.length ? failures.value : ['保存后重新读取的配置与提交内容不一致，修改尚未确认保存，请检查后重试。'];
      showFailure('保存结果确认失败', why);
    }
  } catch (e) {
    const reason = errText(e);
    // 明确拒绝时保留用户正在编辑的表单，不能 load() 用旧配置覆盖草稿。
    failures.value = ['保存失败：' + reason];
    showFailure('保存失败', ['原因：' + reason]);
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
      checkResult.value = { state: 'err', title: `发现 ${problems.length} 个需要处理的问题`, lines: problems };
      return
    }
    if (dirty.value) {
      checkResult.value = { state: 'warn', title: '表单填写完整，修改尚未保存', lines: ['请先点击“保存设置”，再检测已经生效的运行配置。'] };
      return
    }
    const raw = await props.api.get(`${base.value}/self_check`);
    // self_check 的顶层同时带有 success 和引擎快照 data；顶层才是自检结论。
    const data = (raw && raw.success !== undefined ? raw : unwrap(raw)) || {};
    const backendProblems = Array.isArray(data.problems) ? data.problems : [];
    if (data.healthy && !backendProblems.length) {
      checkResult.value = {
        state: 'ok', title: '配置检测通过',
        lines: [`已保存的配置可以运行 · v${data.version || version.value} · 每 ${intervalText.value}检查文件变化（无变化不刮削）`],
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
  emit('layout', { maxWidth: '52rem' });
  load();
});

return (_ctx, _cache) => {
  const _component_v_progress_linear = _resolveComponent("v-progress-linear");
  const _component_v_icon = _resolveComponent("v-icon");
  const _component_v_avatar = _resolveComponent("v-avatar");
  const _component_v_spacer = _resolveComponent("v-spacer");
  const _component_v_switch = _resolveComponent("v-switch");
  const _component_v_alert = _resolveComponent("v-alert");
  const _component_v_chip = _resolveComponent("v-chip");
  const _component_v_btn = _resolveComponent("v-btn");
  const _component_v_card = _resolveComponent("v-card");
  const _component_v_select = _resolveComponent("v-select");
  const _component_v_text_field = _resolveComponent("v-text-field");
  const _component_v_sheet = _resolveComponent("v-sheet");
  const _component_v_card_title = _resolveComponent("v-card-title");
  const _component_v_divider = _resolveComponent("v-divider");
  const _component_v_textarea = _resolveComponent("v-textarea");
  const _component_v_card_text = _resolveComponent("v-card-text");
  const _component_v_card_actions = _resolveComponent("v-card-actions");
  const _component_v_dialog = _resolveComponent("v-dialog");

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
            _cache[58] || (_cache[58] = _createElementVNode("div", { class: "ra-title" }, "浣熊成人刮削增强版", -1)),
            _createElementVNode("div", _hoisted_3, "JavDB / MetaTube / ThePornDB 多源聚合 · v" + _toDisplayString(version.value), 1)
          ]),
          _createVNode(_component_v_spacer),
          _createVNode(_component_v_switch, {
            "model-value": form.enabled,
            color: "primary",
            inset: "",
            "hide-details": "",
            label: "启用",
            class: "ra-enable",
            "onUpdate:modelValue": setPluginEnabled
          }, null, 8, ["model-value"])
        ]),
        (notice.value)
          ? (_openBlock(), _createBlock(_component_v_alert, {
              key: 1,
              type: "success",
              variant: "tonal",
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
              class: "mb-4"
            }, {
              default: _withCtx(() => [
                _cache[59] || (_cache[59] = _createElementVNode("div", { class: "font-weight-medium" }, "请先处理以下问题", -1)),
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
          _createVNode(_component_v_icon, {
            color: "primary",
            size: "20",
            icon: "mdi-database-cog-outline"
          }),
          _cache[60] || (_cache[60] = _createElementVNode("span", null, "刮削源", -1))
        ]),
        _cache[80] || (_cache[80] = _createElementVNode("div", { class: "ra-hint text-body-2 text-medium-emphasis" }, "启用 MetaTube 时优先使用 MetaTube，JavDB → ThePornDB 仅作备用；MetaTube 未启用、未命中或异常时自动回退到 JavDB → ThePornDB。欧美无番号作品可由 ThePornDB 按文件名匹配。", -1)),
        _createElementVNode("div", _hoisted_6, [
          _createElementVNode("div", _hoisted_7, [
            _createVNode(_component_v_card, {
              variant: "outlined",
              rounded: "lg",
              class: _normalizeClass(["ra-source-card ra-source-card--javdb", { 'ra-source-on': form.javdb_enabled }])
            }, {
              default: _withCtx(() => [
                _createElementVNode("div", _hoisted_8, [
                  _createVNode(_component_v_avatar, {
                    color: "primary",
                    variant: "tonal",
                    rounded: "lg",
                    size: "36"
                  }, {
                    default: _withCtx(() => [
                      _createVNode(_component_v_icon, {
                        icon: "mdi-database-search-outline",
                        size: "20"
                      })
                    ]),
                    _: 1
                  }),
                  _cache[61] || (_cache[61] = _createElementVNode("div", { class: "ra-source-heading" }, [
                    _createElementVNode("div", { class: "ra-source-name" }, "JavDB"),
                    _createElementVNode("div", { class: "ra-source-sub" }, "番号目录 · 评分与演员")
                  ], -1)),
                  _createVNode(_component_v_spacer),
                  _createVNode(_component_v_switch, {
                    "model-value": form.javdb_enabled,
                    color: "primary",
                    inset: "",
                    "hide-details": "",
                    label: "启用",
                    class: "ra-source-switch",
                    "onUpdate:modelValue": _cache[1] || (_cache[1] = $event => (setSourceEnabled('javdb', $event)))
                  }, null, 8, ["model-value"])
                ]),
                _createElementVNode("div", _hoisted_9, [
                  _createElementVNode("div", _hoisted_10, [
                    _createVNode(_component_v_icon, {
                      size: "16",
                      icon: "mdi-account-key-outline"
                    }),
                    _createElementVNode("span", null, _toDisplayString(javdbSummary.value), 1)
                  ]),
                  _createVNode(_component_v_btn, {
                    color: "primary",
                    variant: "tonal",
                    "prepend-icon": "mdi-tune-variant",
                    block: "",
                    class: "mt-3",
                    onClick: openJavdbConfig
                  }, {
                    default: _withCtx(() => [
                      _cache[62] || (_cache[62] = _createTextVNode(" 配置 JavDB ", -1)),
                      (javdbCredentialCount.value)
                        ? (_openBlock(), _createBlock(_component_v_chip, {
                            key: 0,
                            size: "x-small",
                            class: "ms-2",
                            color: "primary"
                          }, {
                            default: _withCtx(() => [
                              _createTextVNode(_toDisplayString(javdbCredentialCount.value) + " 项", 1)
                            ]),
                            _: 1
                          }))
                        : _createCommentVNode("", true)
                    ]),
                    _: 1
                  }),
                  _cache[63] || (_cache[63] = _createElementVNode("div", { class: "ra-source-note text-caption text-medium-emphasis" }, "只需填写账号和密码；登录令牌由系统自动生成并保存，无需手动填写。", -1))
                ])
              ]),
              _: 1
            }, 8, ["class"]),
            _createVNode(_component_v_card, {
              variant: "outlined",
              rounded: "lg",
              class: _normalizeClass(["ra-source-card ra-source-card--tpdb", { 'ra-source-on': form.tpdb_enabled }])
            }, {
              default: _withCtx(() => [
                _createElementVNode("div", _hoisted_11, [
                  _createVNode(_component_v_avatar, {
                    color: "primary",
                    variant: "tonal",
                    rounded: "lg",
                    size: "36"
                  }, {
                    default: _withCtx(() => [
                      _createVNode(_component_v_icon, {
                        icon: "mdi-filmstrip-box-multiple",
                        size: "20"
                      })
                    ]),
                    _: 1
                  }),
                  _cache[64] || (_cache[64] = _createElementVNode("div", { class: "ra-source-heading" }, [
                    _createElementVNode("div", { class: "ra-source-name" }, "ThePornDB"),
                    _createElementVNode("div", { class: "ra-source-sub" }, "外部资料库 · 欧美场景与 JAV 补充")
                  ], -1)),
                  _createVNode(_component_v_spacer),
                  _createVNode(_component_v_switch, {
                    "model-value": form.tpdb_enabled,
                    color: "primary",
                    inset: "",
                    "hide-details": "",
                    label: "启用",
                    class: "ra-source-switch",
                    "onUpdate:modelValue": _cache[2] || (_cache[2] = $event => (setSourceEnabled('tpdb', $event)))
                  }, null, 8, ["model-value"])
                ]),
                _createElementVNode("div", _hoisted_12, [
                  _createElementVNode("div", _hoisted_13, [
                    _createVNode(_component_v_icon, {
                      size: "16",
                      icon: "mdi-key-outline"
                    }),
                    _createElementVNode("span", null, _toDisplayString(tpdbSummary.value), 1)
                  ]),
                  _createVNode(_component_v_btn, {
                    color: "primary",
                    variant: "tonal",
                    "prepend-icon": "mdi-tune-variant",
                    block: "",
                    class: "mt-3",
                    onClick: openTpdbConfig
                  }, {
                    default: _withCtx(() => [
                      _cache[66] || (_cache[66] = _createTextVNode(" 配置 ThePornDB ", -1)),
                      (form.tpdb_token && String(form.tpdb_token).trim())
                        ? (_openBlock(), _createBlock(_component_v_chip, {
                            key: 0,
                            size: "x-small",
                            class: "ms-2",
                            color: "primary"
                          }, {
                            default: _withCtx(() => [...(_cache[65] || (_cache[65] = [
                              _createTextVNode("1 项", -1)
                            ]))]),
                            _: 1
                          }))
                        : _createCommentVNode("", true)
                    ]),
                    _: 1
                  }),
                  _cache[67] || (_cache[67] = _createElementVNode("div", { class: "ra-source-note text-caption text-medium-emphasis" }, "访问令牌在弹窗中配置，不在主设置页平铺。", -1))
                ])
              ]),
              _: 1
            }, 8, ["class"])
          ]),
          _createVNode(_component_v_card, {
            variant: "outlined",
            rounded: "lg",
            class: _normalizeClass(["ra-source-card ra-source-card--metatube", { 'ra-source-on': form.metatube_enabled }])
          }, {
            default: _withCtx(() => [
              _createElementVNode("div", _hoisted_14, [
                _createVNode(_component_v_avatar, {
                  color: "primary",
                  variant: "tonal",
                  rounded: "lg",
                  size: "36"
                }, {
                  default: _withCtx(() => [
                    _createVNode(_component_v_icon, {
                      icon: "mdi-cube-scan",
                      size: "20"
                    })
                  ]),
                  _: 1
                }),
                _cache[68] || (_cache[68] = _createElementVNode("div", { class: "ra-source-heading" }, [
                  _createElementVNode("div", { class: "ra-source-name" }, "MetaTube"),
                  _createElementVNode("div", { class: "ra-source-sub" }, "聚合资料 · 精确番号匹配")
                ], -1)),
                _createVNode(_component_v_spacer),
                _createVNode(_component_v_switch, {
                  modelValue: form.metatube_enabled,
                  "onUpdate:modelValue": [
                    _cache[3] || (_cache[3] = $event => ((form.metatube_enabled) = $event)),
                    onEdit
                  ],
                  color: "primary",
                  inset: "",
                  "hide-details": "",
                  label: "启用",
                  class: "ra-source-switch"
                }, null, 8, ["modelValue"])
              ]),
              _createElementVNode("div", _hoisted_15, [
                _createElementVNode("div", _hoisted_16, [
                  _createVNode(_component_v_icon, {
                    size: "16",
                    icon: "mdi-server-network"
                  }),
                  _createElementVNode("span", null, _toDisplayString(form.url || '尚未配置服务地址'), 1)
                ]),
                _createVNode(_component_v_btn, {
                  color: "primary",
                  variant: "tonal",
                  "prepend-icon": "mdi-tune-variant",
                  block: "",
                  class: "mt-3",
                  onClick: openMetatubeConfig
                }, {
                  default: _withCtx(() => [
                    _cache[69] || (_cache[69] = _createTextVNode(" 配置 MetaTube 功能 ", -1)),
                    (activeFeatureCount.value)
                      ? (_openBlock(), _createBlock(_component_v_chip, {
                          key: 0,
                          size: "x-small",
                          class: "ms-2",
                          color: "primary"
                        }, {
                          default: _withCtx(() => [
                            _createTextVNode(_toDisplayString(activeFeatureCount.value) + " 项", 1)
                          ]),
                          _: 1
                        }))
                      : _createCommentVNode("", true)
                  ]),
                  _: 1
                }),
                _cache[70] || (_cache[70] = _createElementVNode("div", { class: "ra-source-note text-caption text-medium-emphasis" }, "服务地址、评分、徽章、模板、翻译、提供方过滤与名称替换均在弹窗中配置。", -1))
              ])
            ]),
            _: 1
          }, 8, ["class"])
        ]),
        _createElementVNode("div", _hoisted_17, [
          _createVNode(_component_v_icon, {
            color: "primary",
            size: "20",
            icon: "mdi-folder-link-outline"
          }),
          _cache[71] || (_cache[71] = _createElementVNode("span", null, "目录绑定", -1))
        ]),
        _cache[81] || (_cache[81] = _createElementVNode("div", { class: "ra-hint text-body-2 text-medium-emphasis" }, "下载目录只读，硬链接进入媒体库；两目录不能相同或相互包含。来自 MoviePilot 的目录只读，避免两份配置漂移；手动绑定的路径可以编辑。", -1)),
        (directories.value.length)
          ? (_openBlock(), _createBlock(_component_v_select, {
              key: 3,
              modelValue: pick.value,
              "onUpdate:modelValue": [
                _cache[4] || (_cache[4] = $event => ((pick).value = $event)),
                onEdit
              ],
              items: directoryItems.value,
              "item-title": "title",
              "item-value": "value",
              label: "选择 MoviePilot 已配置的目录",
              variant: "outlined",
              color: "primary",
              "hide-details": "",
              class: "mb-3"
            }, null, 8, ["modelValue", "items"]))
          : _createCommentVNode("", true),
        _createElementVNode("div", _hoisted_18, [
          (directories.value.length)
            ? (_openBlock(), _createBlock(_component_v_btn, {
                key: 0,
                color: "primary",
                variant: "tonal",
                "prepend-icon": "mdi-plus",
                disabled: !pick.value || pickBound.value,
                onClick: addFromDirectory
              }, {
                default: _withCtx(() => [
                  _createTextVNode(_toDisplayString(pickBound.value ? '该目录已添加' : '添加所选目录'), 1)
                ]),
                _: 1
              }, 8, ["disabled"]))
            : _createCommentVNode("", true),
          _createVNode(_component_v_btn, {
            variant: "outlined",
            "prepend-icon": "mdi-plus",
            onClick: addBlank
          }, {
            default: _withCtx(() => [...(_cache[72] || (_cache[72] = [
              _createTextVNode("手动添加绑定", -1)
            ]))]),
            _: 1
          })
        ]),
        (!directories.value.length)
          ? (_openBlock(), _createBlock(_component_v_alert, {
              key: 4,
              type: "info",
              variant: "tonal",
              class: "mb-4"
            }, {
              default: _withCtx(() => [...(_cache[73] || (_cache[73] = [
                _createTextVNode(" MoviePilot 尚未配置可用目录，可以手动添加下载目录和媒体库目录。 ", -1)
              ]))]),
              _: 1
            }))
          : _createCommentVNode("", true),
        (!form.bindings.length)
          ? (_openBlock(), _createBlock(_component_v_alert, {
              key: 5,
              type: "info",
              variant: "tonal",
              class: "mb-4"
            }, {
              default: _withCtx(() => [...(_cache[74] || (_cache[74] = [
                _createTextVNode(" 还没有目录绑定，可从上方选择 MoviePilot 目录或手动添加。 ", -1)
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
              _createElementVNode("div", _hoisted_19, [
                _createElementVNode("span", null, "绑定 " + _toDisplayString(index + 1), 1),
                (isManagedBinding(row))
                  ? (_openBlock(), _createBlock(_component_v_chip, {
                      key: 0,
                      size: "x-small",
                      color: "primary",
                      variant: "tonal"
                    }, {
                      default: _withCtx(() => [...(_cache[75] || (_cache[75] = [
                        _createTextVNode("来自 MoviePilot", -1)
                      ]))]),
                      _: 1
                    }))
                  : _createCommentVNode("", true),
                (!row.enabled)
                  ? (_openBlock(), _createBlock(_component_v_chip, {
                      key: 1,
                      size: "x-small",
                      variant: "tonal"
                    }, {
                      default: _withCtx(() => [...(_cache[76] || (_cache[76] = [
                        _createTextVNode("已停用", -1)
                      ]))]),
                      _: 1
                    }))
                  : _createCommentVNode("", true)
              ]),
              _createElementVNode("div", _hoisted_20, [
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
                  "hide-details": "",
                  readonly: isManagedBinding(row)
                }, null, 8, ["modelValue", "onUpdate:modelValue", "readonly"]),
                _createVNode(_component_v_text_field, {
                  modelValue: row.library_root,
                  "onUpdate:modelValue": [$event => ((row.library_root) = $event), onEdit],
                  label: "媒体库根目录",
                  variant: "outlined",
                  color: "primary",
                  "prepend-inner-icon": "mdi-library-outline",
                  placeholder: "媒体库根目录绝对路径",
                  spellcheck: "false",
                  "hide-details": "",
                  readonly: isManagedBinding(row)
                }, null, 8, ["modelValue", "onUpdate:modelValue", "readonly"])
              ]),
              _createElementVNode("div", _hoisted_21, [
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
                  default: _withCtx(() => [...(_cache[77] || (_cache[77] = [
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
              key: 6,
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
        _createElementVNode("div", _hoisted_22, [
          _createVNode(_component_v_text_field, {
            modelValue: form.interval,
            "onUpdate:modelValue": [
              _cache[5] || (_cache[5] = $event => ((form.interval) = $event)),
              onEdit
            ],
            modelModifiers: { number: true },
            type: "number",
            min: "3",
            max: "3600",
            step: "1",
            label: "文件变化检查间隔（秒）",
            variant: "outlined",
            color: "primary",
            "hide-details": ""
          }, null, 8, ["modelValue"]),
          _createVNode(_component_v_text_field, {
            modelValue: form.limit,
            "onUpdate:modelValue": [
              _cache[6] || (_cache[6] = $event => ((form.limit) = $event)),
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
        _createElementVNode("div", _hoisted_23, [
          _createElementVNode("span", _hoisted_24, _toDisplayString(loading.value ? '正在读取配置…' : summary.value), 1),
          _createVNode(_component_v_spacer),
          _createVNode(_component_v_btn, {
            variant: "tonal",
            "prepend-icon": "mdi-shield-check",
            loading: checking.value,
            disabled: checking.value || loading.value,
            onClick: runCheck
          }, {
            default: _withCtx(() => [...(_cache[78] || (_cache[78] = [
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
            default: _withCtx(() => [...(_cache[79] || (_cache[79] = [
              _createTextVNode("保存设置", -1)
            ]))]),
            _: 1
          }, 8, ["loading", "disabled"])
        ])
      ]),
      _: 1
    }),
    _createVNode(_component_v_dialog, {
      modelValue: metatubeDialog.value,
      "onUpdate:modelValue": _cache[43] || (_cache[43] = $event => ((metatubeDialog).value = $event)),
      "max-width": "920",
      scrollable: ""
    }, {
      default: _withCtx(() => [
        _createVNode(_component_v_card, {
          rounded: "xl",
          class: "ra-modal-card"
        }, {
          default: _withCtx(() => [
            _createVNode(_component_v_card_title, { class: "ra-modal-head" }, {
              default: _withCtx(() => [
                _createVNode(_component_v_avatar, {
                  color: "primary",
                  variant: "tonal",
                  rounded: "lg",
                  size: "40"
                }, {
                  default: _withCtx(() => [
                    _createVNode(_component_v_icon, {
                      icon: "mdi-tune-variant",
                      size: "22"
                    })
                  ]),
                  _: 1
                }),
                _cache[82] || (_cache[82] = _createElementVNode("div", { class: "ra-modal-heading" }, [
                  _createElementVNode("div", { class: "ra-modal-title" }, "MetaTube 功能配置"),
                  _createElementVNode("div", { class: "ra-modal-sub text-caption text-medium-emphasis" }, "在弹窗内修改后点击“完成”，再保存设置页。自动更新由 MoviePilot 管理，本插件不重复提供。")
                ], -1)),
                _createVNode(_component_v_spacer),
                _createVNode(_component_v_btn, {
                  icon: "",
                  variant: "text",
                  "aria-label": "关闭 MetaTube 配置",
                  onClick: _cache[7] || (_cache[7] = $event => (metatubeDialog.value = false))
                }, {
                  default: _withCtx(() => [
                    _createVNode(_component_v_icon, { icon: "mdi-close" })
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }),
            _createVNode(_component_v_divider),
            _createVNode(_component_v_card_text, { class: "ra-modal-body" }, {
              default: _withCtx(() => [
                _createElementVNode("div", _hoisted_25, [
                  _createElementVNode("div", _hoisted_26, [
                    _createVNode(_component_v_icon, {
                      color: "primary",
                      size: "20",
                      icon: "mdi-server-network"
                    }),
                    _cache[83] || (_cache[83] = _createElementVNode("span", null, "连接", -1))
                  ]),
                  _createElementVNode("div", _hoisted_27, [
                    _createVNode(_component_v_text_field, {
                      modelValue: form.url,
                      "onUpdate:modelValue": [
                        _cache[8] || (_cache[8] = $event => ((form.url) = $event)),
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
                        _cache[9] || (_cache[9] = $event => ((form.token) = $event)),
                        onEdit
                      ],
                      label: "MetaTube 访问令牌",
                      variant: "outlined",
                      color: "primary",
                      "prepend-inner-icon": "mdi-key-outline",
                      type: reveal.metatube ? 'text' : 'password',
                      "append-inner-icon": reveal.metatube ? 'mdi-eye-off-outline' : 'mdi-eye-outline',
                      placeholder: "服务端无鉴权时可留空",
                      "hide-details": "",
                      autocomplete: "new-password",
                      spellcheck: "false",
                      "onClick:appendInner": _cache[10] || (_cache[10] = $event => (reveal.metatube = !reveal.metatube))
                    }, null, 8, ["modelValue", "type", "append-inner-icon"])
                  ])
                ]),
                _createElementVNode("div", _hoisted_28, [
                  _createElementVNode("div", _hoisted_29, [
                    _createVNode(_component_v_icon, {
                      color: "primary",
                      size: "20",
                      icon: "mdi-tune"
                    }),
                    _cache[84] || (_cache[84] = _createElementVNode("span", null, "基础能力", -1))
                  ]),
                  _createElementVNode("div", _hoisted_30, [
                    _createElementVNode("div", _hoisted_31, [
                      _cache[85] || (_cache[85] = _createElementVNode("div", { class: "ra-feature-copy" }, [
                        _createElementVNode("div", { class: "ra-feature-label" }, "启用合集"),
                        _createElementVNode("div", { class: "ra-feature-desc text-caption text-medium-emphasis" }, "由系列信息写入 NFO 合集标签；原版默认关闭。")
                      ], -1)),
                      _createVNode(_component_v_switch, {
                        modelValue: form.enable_collections,
                        "onUpdate:modelValue": [
                          _cache[11] || (_cache[11] = $event => ((form.enable_collections) = $event)),
                          onEdit
                        ],
                        color: "primary",
                        inset: "",
                        "hide-details": "",
                        "aria-label": "启用合集"
                      }, null, 8, ["modelValue"])
                    ]),
                    _createElementVNode("div", _hoisted_32, [
                      _cache[86] || (_cache[86] = _createElementVNode("div", { class: "ra-feature-copy" }, [
                        _createElementVNode("div", { class: "ra-feature-label" }, "启用导演"),
                        _createElementVNode("div", { class: "ra-feature-desc text-caption text-medium-emphasis" }, "写入导演信息到 NFO；仅使用刮削源实际提供的导演字段。")
                      ], -1)),
                      _createVNode(_component_v_switch, {
                        modelValue: form.enable_directors,
                        "onUpdate:modelValue": [
                          _cache[12] || (_cache[12] = $event => ((form.enable_directors) = $event)),
                          onEdit
                        ],
                        color: "primary",
                        inset: "",
                        "hide-details": "",
                        "aria-label": "启用导演"
                      }, null, 8, ["modelValue"])
                    ]),
                    _createElementVNode("div", _hoisted_33, [
                      _cache[87] || (_cache[87] = _createElementVNode("div", { class: "ra-feature-copy" }, [
                        _createElementVNode("div", { class: "ra-feature-label" }, "启用评分"),
                        _createElementVNode("div", { class: "ra-feature-desc text-caption text-medium-emphasis" }, "把 MetaTube 社区评分换算为 0–10 写入 NFO，来源标记为 metatube。")
                      ], -1)),
                      _createVNode(_component_v_switch, {
                        modelValue: form.enable_ratings,
                        "onUpdate:modelValue": [
                          _cache[13] || (_cache[13] = $event => ((form.enable_ratings) = $event)),
                          onEdit
                        ],
                        color: "primary",
                        inset: "",
                        "hide-details": "",
                        "aria-label": "启用评分"
                      }, null, 8, ["modelValue"])
                    ]),
                    _createElementVNode("div", _hoisted_34, [
                      _cache[88] || (_cache[88] = _createElementVNode("div", { class: "ra-feature-copy" }, [
                        _createElementVNode("div", { class: "ra-feature-label" }, "启用预告片"),
                        _createElementVNode("div", { class: "ra-feature-desc text-caption text-medium-emphasis" }, "保留源提供的预告片地址并写入 NFO。")
                      ], -1)),
                      _createVNode(_component_v_switch, {
                        modelValue: form.enable_trailers,
                        "onUpdate:modelValue": [
                          _cache[14] || (_cache[14] = $event => ((form.enable_trailers) = $event)),
                          onEdit
                        ],
                        color: "primary",
                        inset: "",
                        "hide-details": "",
                        "aria-label": "启用预告片"
                      }, null, 8, ["modelValue"])
                    ]),
                    _createElementVNode("div", _hoisted_35, [
                      _cache[89] || (_cache[89] = _createElementVNode("div", { class: "ra-feature-copy" }, [
                        _createElementVNode("div", { class: "ra-feature-label" }, "启用真实演员名"),
                        _createElementVNode("div", { class: "ra-feature-desc text-caption text-medium-emphasis" }, "对 DUGA、FANZA、Getchu、MGS 来源，通过 AVBASE 查询并替换为真实演员名；查询失败时保留原名。")
                      ], -1)),
                      _createVNode(_component_v_switch, {
                        modelValue: form.enable_real_actor_names,
                        "onUpdate:modelValue": [
                          _cache[15] || (_cache[15] = $event => ((form.enable_real_actor_names) = $event)),
                          onEdit
                        ],
                        color: "primary",
                        inset: "",
                        "hide-details": "",
                        "aria-label": "启用真实演员名"
                      }, null, 8, ["modelValue"])
                    ])
                  ])
                ]),
                _createElementVNode("div", _hoisted_36, [
                  _createElementVNode("div", _hoisted_37, [
                    _createVNode(_component_v_icon, {
                      color: "primary",
                      size: "20",
                      icon: "mdi-image-multiple-outline"
                    }),
                    _cache[90] || (_cache[90] = _createElementVNode("span", null, "徽章与主图", -1))
                  ]),
                  _createElementVNode("div", _hoisted_38, [
                    _createElementVNode("div", _hoisted_39, [
                      _cache[91] || (_cache[91] = _createElementVNode("div", { class: "ra-feature-copy" }, [
                        _createElementVNode("div", { class: "ra-feature-label" }, "启用徽章"),
                        _createElementVNode("div", { class: "ra-feature-desc text-caption text-medium-emphasis" }, "检测到中文字幕时，通过 MetaTube 主图接口合成徽章，并添加「中文字幕」标签。")
                      ], -1)),
                      _createVNode(_component_v_switch, {
                        modelValue: form.enable_badges,
                        "onUpdate:modelValue": [
                          _cache[16] || (_cache[16] = $event => ((form.enable_badges) = $event)),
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
                    ? (_openBlock(), _createElementBlock("div", _hoisted_40, [
                        _createVNode(_component_v_text_field, {
                          modelValue: form.badge_url,
                          "onUpdate:modelValue": [
                            _cache[17] || (_cache[17] = $event => ((form.badge_url) = $event)),
                            onEdit
                          ],
                          label: "徽章图片地址",
                          variant: "outlined",
                          color: "primary",
                          "prepend-inner-icon": "mdi-badge-account-horizontal-outline",
                          placeholder: "zimu.png",
                          hint: "可填 MetaTube 内置徽章名（例如 zimu.png），或服务端能访问到的徽章图片 URL，建议使用 PNG。",
                          "persistent-hint": "",
                          spellcheck: "false",
                          autocomplete: "off"
                        }, null, 8, ["modelValue"])
                      ]))
                    : _createCommentVNode("", true),
                  _createElementVNode("div", _hoisted_41, [
                    _createVNode(_component_v_text_field, {
                      modelValue: form.primary_image_ratio,
                      "onUpdate:modelValue": [
                        _cache[18] || (_cache[18] = $event => ((form.primary_image_ratio) = $event)),
                        onEdit
                      ],
                      modelModifiers: { number: true },
                      type: "number",
                      step: "0.01",
                      label: "主图裁切比例",
                      variant: "outlined",
                      color: "primary",
                      "prepend-inner-icon": "mdi-crop",
                      placeholder: "-1",
                      hint: "负数使用服务端默认；正数按该宽高比请求主图。",
                      "persistent-hint": "",
                      "hide-spin-buttons": ""
                    }, null, 8, ["modelValue"]),
                    _createVNode(_component_v_text_field, {
                      modelValue: form.default_image_quality,
                      "onUpdate:modelValue": [
                        _cache[19] || (_cache[19] = $event => ((form.default_image_quality) = $event)),
                        onEdit
                      ],
                      modelModifiers: { number: true },
                      type: "number",
                      min: "0",
                      max: "100",
                      step: "1",
                      label: "默认图片质量",
                      variant: "outlined",
                      color: "primary",
                      "prepend-inner-icon": "mdi-image-quality-high",
                      placeholder: "90",
                      hint: "请求主图时使用的 JPEG 压缩质量，范围 0–100，默认 90。",
                      "persistent-hint": ""
                    }, null, 8, ["modelValue"])
                  ])
                ]),
                _createElementVNode("div", _hoisted_42, [
                  _createElementVNode("div", _hoisted_43, [
                    _createVNode(_component_v_icon, {
                      color: "primary",
                      size: "20",
                      icon: "mdi-filter-variant"
                    }),
                    _cache[92] || (_cache[92] = _createElementVNode("span", null, "提供方过滤", -1))
                  ]),
                  _createElementVNode("div", _hoisted_44, [
                    _createElementVNode("div", _hoisted_45, [
                      _cache[93] || (_cache[93] = _createElementVNode("div", { class: "ra-feature-copy" }, [
                        _createElementVNode("div", { class: "ra-feature-label" }, "启用提供方过滤"),
                        _createElementVNode("div", { class: "ra-feature-desc text-caption text-medium-emphasis" }, "只保留白名单中的 MetaTube 提供方；列表顺序也是匹配优先级。")
                      ], -1)),
                      _createVNode(_component_v_switch, {
                        modelValue: form.enable_movie_provider_filter,
                        "onUpdate:modelValue": [
                          _cache[20] || (_cache[20] = $event => ((form.enable_movie_provider_filter) = $event)),
                          onEdit
                        ],
                        color: "primary",
                        inset: "",
                        "hide-details": "",
                        "aria-label": "启用提供方过滤"
                      }, null, 8, ["modelValue"])
                    ])
                  ]),
                  (form.enable_movie_provider_filter)
                    ? (_openBlock(), _createBlock(_component_v_text_field, {
                        key: 0,
                        modelValue: form.movie_provider_filter,
                        "onUpdate:modelValue": [
                          _cache[21] || (_cache[21] = $event => ((form.movie_provider_filter) = $event)),
                          onEdit
                        ],
                        label: "提供方列表",
                        variant: "outlined",
                        color: "primary",
                        "prepend-inner-icon": "mdi-format-list-bulleted",
                        placeholder: "例如：JavBus,FC2",
                        hint: "提供方名称不区分大小写，用英文逗号分隔，越靠前优先级越高。",
                        "persistent-hint": "",
                        spellcheck: "false",
                        autocomplete: "off"
                      }, null, 8, ["modelValue"]))
                    : _createCommentVNode("", true)
                ]),
                _createElementVNode("div", _hoisted_46, [
                  _createElementVNode("div", _hoisted_47, [
                    _createVNode(_component_v_icon, {
                      color: "primary",
                      size: "20",
                      icon: "mdi-format-title"
                    }),
                    _cache[94] || (_cache[94] = _createElementVNode("span", null, "名称与标语模板", -1))
                  ]),
                  _createElementVNode("div", _hoisted_48, [
                    _createElementVNode("div", _hoisted_49, [
                      _cache[95] || (_cache[95] = _createElementVNode("div", { class: "ra-feature-copy" }, [
                        _createElementVNode("div", { class: "ra-feature-label" }, "启用模板"),
                        _createElementVNode("div", { class: "ra-feature-desc text-caption text-medium-emphasis" }, "与原版一致：关闭时仍使用默认模板（{number} {title} / 配信開始日 {date}）；开启后使用下方自定义模板。")
                      ], -1)),
                      _createVNode(_component_v_switch, {
                        modelValue: form.enable_template,
                        "onUpdate:modelValue": [
                          _cache[22] || (_cache[22] = $event => ((form.enable_template) = $event)),
                          onEdit
                        ],
                        color: "primary",
                        inset: "",
                        "hide-details": "",
                        "aria-label": "启用模板"
                      }, null, 8, ["modelValue"])
                    ])
                  ]),
                  _createElementVNode("div", _hoisted_50, [
                    _createVNode(_component_v_text_field, {
                      modelValue: form.name_template,
                      "onUpdate:modelValue": [
                        _cache[23] || (_cache[23] = $event => ((form.name_template) = $event)),
                        onEdit
                      ],
                      label: "名称模板",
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
                        _cache[24] || (_cache[24] = $event => ((form.tagline_template) = $event)),
                        onEdit
                      ],
                      label: "标语模板",
                      variant: "outlined",
                      color: "primary",
                      "prepend-inner-icon": "mdi-format-quote-open-outline",
                      placeholder: "配信開始日 {date}",
                      "hide-details": "",
                      spellcheck: "false",
                      autocomplete: "off"
                    }, null, 8, ["modelValue"]),
                    _cache[96] || (_cache[96] = _createElementVNode("div", { class: "ra-hint text-caption text-medium-emphasis ra-hint-tight" }, " 可用变量：{number} {title} {series} {maker} {label} {director} {actors} {first_actor} {date} {year} {month} {provider} {id} ", -1))
                  ])
                ]),
                _createElementVNode("div", _hoisted_51, [
                  _createElementVNode("div", _hoisted_52, [
                    _createVNode(_component_v_icon, {
                      color: "primary",
                      size: "20",
                      icon: "mdi-translate"
                    }),
                    _cache[97] || (_cache[97] = _createElementVNode("span", null, "翻译", -1))
                  ]),
                  _createElementVNode("div", _hoisted_53, [
                    _createVNode(_component_v_select, {
                      modelValue: form.translation_mode,
                      "onUpdate:modelValue": [
                        _cache[25] || (_cache[25] = $event => ((form.translation_mode) = $event)),
                        onEdit
                      ],
                      items: translationModeItems,
                      label: "翻译模式",
                      variant: "outlined",
                      color: "primary",
                      "prepend-inner-icon": "mdi-translate",
                      "hide-details": ""
                    }, null, 8, ["modelValue"]),
                    _createVNode(_component_v_select, {
                      modelValue: form.translation_engine,
                      "onUpdate:modelValue": [
                        _cache[26] || (_cache[26] = $event => ((form.translation_engine) = $event)),
                        onEdit
                      ],
                      items: translationEngineItems,
                      label: "翻译引擎",
                      variant: "outlined",
                      color: "primary",
                      "prepend-inner-icon": "mdi-cog-transfer-outline",
                      "hide-details": ""
                    }, null, 8, ["modelValue"])
                  ]),
                  _createElementVNode("div", _hoisted_54, _toDisplayString(form.translation_mode === 'disabled'
                ? '翻译已关闭，不会调用翻译引擎；下方引擎与凭据会保留，开启后生效。'
                : form.translation_engine === 'googlefree'
                  ? '使用 MetaTube 内置的 Google 免费通道，无需填写密钥。'
                  : '由 MetaTube 服务端调用所选引擎，请填写对应凭据；失败时保留原文并继续入库。'), 1),
                  (form.translation_mode !== 'disabled' && form.translation_engine === 'baidu')
                    ? (_openBlock(), _createElementBlock("div", _hoisted_55, [
                        _createVNode(_component_v_text_field, {
                          modelValue: form.translation_baidu_app_id,
                          "onUpdate:modelValue": [
                            _cache[27] || (_cache[27] = $event => ((form.translation_baidu_app_id) = $event)),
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
                            _cache[28] || (_cache[28] = $event => ((form.translation_baidu_app_key) = $event)),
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
                    ? (_openBlock(), _createElementBlock("div", _hoisted_56, [
                        _createVNode(_component_v_text_field, {
                          modelValue: form.translation_google_api_key,
                          "onUpdate:modelValue": [
                            _cache[29] || (_cache[29] = $event => ((form.translation_google_api_key) = $event)),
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
                            _cache[30] || (_cache[30] = $event => ((form.translation_google_api_url) = $event)),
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
                    ? (_openBlock(), _createElementBlock("div", _hoisted_57, [
                        _createVNode(_component_v_text_field, {
                          modelValue: form.translation_deepl_api_key,
                          "onUpdate:modelValue": [
                            _cache[31] || (_cache[31] = $event => ((form.translation_deepl_api_key) = $event)),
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
                            _cache[32] || (_cache[32] = $event => ((form.translation_deepl_api_url) = $event)),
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
                    ? (_openBlock(), _createElementBlock("div", _hoisted_58, [
                        _createVNode(_component_v_text_field, {
                          modelValue: form.translation_openai_api_key,
                          "onUpdate:modelValue": [
                            _cache[33] || (_cache[33] = $event => ((form.translation_openai_api_key) = $event)),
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
                            _cache[34] || (_cache[34] = $event => ((form.translation_openai_api_url) = $event)),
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
                            _cache[35] || (_cache[35] = $event => ((form.translation_openai_model) = $event)),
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
                _createElementVNode("div", _hoisted_59, [
                  _createElementVNode("div", _hoisted_60, [
                    _createVNode(_component_v_icon, {
                      color: "primary",
                      size: "20",
                      icon: "mdi-text-search-variant"
                    }),
                    _cache[98] || (_cache[98] = _createElementVNode("span", null, "名称替换", -1))
                  ]),
                  _cache[102] || (_cache[102] = _createElementVNode("div", { class: "ra-hint text-caption text-medium-emphasis" }, "每行一条规则，格式为「原文=替换内容」，仅替换首次出现的等号；等号右侧留空表示删除匹配到的原文。", -1)),
                  _createElementVNode("div", _hoisted_61, [
                    _createElementVNode("div", _hoisted_62, [
                      _cache[99] || (_cache[99] = _createElementVNode("div", { class: "ra-feature-copy" }, [
                        _createElementVNode("div", { class: "ra-feature-label" }, "启用标题替换"),
                        _createElementVNode("div", { class: "ra-feature-desc text-caption text-medium-emphasis" }, "完成翻译后、套用模板前，对标题执行替换。")
                      ], -1)),
                      _createVNode(_component_v_switch, {
                        modelValue: form.enable_title_substitution,
                        "onUpdate:modelValue": [
                          _cache[36] || (_cache[36] = $event => ((form.enable_title_substitution) = $event)),
                          onEdit
                        ],
                        color: "primary",
                        inset: "",
                        "hide-details": "",
                        "aria-label": "启用标题替换"
                      }, null, 8, ["modelValue"])
                    ])
                  ]),
                  (form.enable_title_substitution)
                    ? (_openBlock(), _createBlock(_component_v_textarea, {
                        key: 0,
                        modelValue: form.title_substitution_table,
                        "onUpdate:modelValue": [
                          _cache[37] || (_cache[37] = $event => ((form.title_substitution_table) = $event)),
                          onEdit
                        ],
                        label: "标题替换表",
                        variant: "outlined",
                        color: "primary",
                        rows: "3",
                        "auto-grow": "",
                        placeholder: "原文=替换内容",
                        spellcheck: "false",
                        "hide-details": "",
                        class: "mb-4"
                      }, null, 8, ["modelValue"]))
                    : _createCommentVNode("", true),
                  _createElementVNode("div", _hoisted_63, [
                    _createElementVNode("div", _hoisted_64, [
                      _cache[100] || (_cache[100] = _createElementVNode("div", { class: "ra-feature-copy" }, [
                        _createElementVNode("div", { class: "ra-feature-label" }, "启用演员替换"),
                        _createElementVNode("div", { class: "ra-feature-desc text-caption text-medium-emphasis" }, "逐名处理演员列表；替换结果为空时移除该演员。")
                      ], -1)),
                      _createVNode(_component_v_switch, {
                        modelValue: form.enable_actor_substitution,
                        "onUpdate:modelValue": [
                          _cache[38] || (_cache[38] = $event => ((form.enable_actor_substitution) = $event)),
                          onEdit
                        ],
                        color: "primary",
                        inset: "",
                        "hide-details": "",
                        "aria-label": "启用演员替换"
                      }, null, 8, ["modelValue"])
                    ])
                  ]),
                  (form.enable_actor_substitution)
                    ? (_openBlock(), _createBlock(_component_v_textarea, {
                        key: 1,
                        modelValue: form.actor_substitution_table,
                        "onUpdate:modelValue": [
                          _cache[39] || (_cache[39] = $event => ((form.actor_substitution_table) = $event)),
                          onEdit
                        ],
                        label: "演员替换表",
                        variant: "outlined",
                        color: "primary",
                        rows: "3",
                        "auto-grow": "",
                        placeholder: "原文=替换内容",
                        spellcheck: "false",
                        "hide-details": "",
                        class: "mb-4"
                      }, null, 8, ["modelValue"]))
                    : _createCommentVNode("", true),
                  _createElementVNode("div", _hoisted_65, [
                    _createElementVNode("div", _hoisted_66, [
                      _cache[101] || (_cache[101] = _createElementVNode("div", { class: "ra-feature-copy" }, [
                        _createElementVNode("div", { class: "ra-feature-label" }, "启用类型替换"),
                        _createElementVNode("div", { class: "ra-feature-desc text-caption text-medium-emphasis" }, "逐项处理类型标签；替换结果为空时移除该标签。")
                      ], -1)),
                      _createVNode(_component_v_switch, {
                        modelValue: form.enable_genre_substitution,
                        "onUpdate:modelValue": [
                          _cache[40] || (_cache[40] = $event => ((form.enable_genre_substitution) = $event)),
                          onEdit
                        ],
                        color: "primary",
                        inset: "",
                        "hide-details": "",
                        "aria-label": "启用类型替换"
                      }, null, 8, ["modelValue"])
                    ])
                  ]),
                  (form.enable_genre_substitution)
                    ? (_openBlock(), _createBlock(_component_v_textarea, {
                        key: 2,
                        modelValue: form.genre_substitution_table,
                        "onUpdate:modelValue": [
                          _cache[41] || (_cache[41] = $event => ((form.genre_substitution_table) = $event)),
                          onEdit
                        ],
                        label: "类型替换表",
                        variant: "outlined",
                        color: "primary",
                        rows: "3",
                        "auto-grow": "",
                        placeholder: "原文=替换内容",
                        spellcheck: "false",
                        "hide-details": ""
                      }, null, 8, ["modelValue"]))
                    : _createCommentVNode("", true)
                ])
              ]),
              _: 1
            }),
            _createVNode(_component_v_divider),
            _createVNode(_component_v_card_actions, { class: "ra-modal-actions" }, {
              default: _withCtx(() => [
                _cache[104] || (_cache[104] = _createElementVNode("span", { class: "text-caption text-medium-emphasis" }, "修改后请点击“完成”，再点击设置页底部的“保存设置”。", -1)),
                _createVNode(_component_v_spacer),
                _createVNode(_component_v_btn, {
                  color: "primary",
                  variant: "tonal",
                  "prepend-icon": "mdi-check",
                  onClick: _cache[42] || (_cache[42] = $event => (metatubeDialog.value = false))
                }, {
                  default: _withCtx(() => [...(_cache[103] || (_cache[103] = [
                    _createTextVNode("完成", -1)
                  ]))]),
                  _: 1
                })
              ]),
              _: 1
            })
          ]),
          _: 1
        })
      ]),
      _: 1
    }, 8, ["modelValue"]),
    _createVNode(_component_v_dialog, {
      modelValue: javdbDialog.value,
      "onUpdate:modelValue": _cache[50] || (_cache[50] = $event => ((javdbDialog).value = $event)),
      "max-width": "720",
      scrollable: ""
    }, {
      default: _withCtx(() => [
        _createVNode(_component_v_card, {
          rounded: "xl",
          class: "ra-modal-card"
        }, {
          default: _withCtx(() => [
            _createVNode(_component_v_card_title, { class: "ra-modal-head" }, {
              default: _withCtx(() => [
                _createVNode(_component_v_avatar, {
                  color: "primary",
                  variant: "tonal",
                  rounded: "lg",
                  size: "40"
                }, {
                  default: _withCtx(() => [
                    _createVNode(_component_v_icon, {
                      icon: "mdi-database-search-outline",
                      size: "22"
                    })
                  ]),
                  _: 1
                }),
                _cache[105] || (_cache[105] = _createElementVNode("div", { class: "ra-modal-heading" }, [
                  _createElementVNode("div", { class: "ra-modal-title" }, "JavDB 配置"),
                  _createElementVNode("div", { class: "ra-modal-sub text-caption text-medium-emphasis" }, "填写账号和密码并保存；首次登录时由系统自动获取并保存登录令牌，无需手动填写。")
                ], -1)),
                _createVNode(_component_v_spacer),
                _createVNode(_component_v_btn, {
                  icon: "",
                  variant: "text",
                  "aria-label": "关闭 JavDB 配置",
                  onClick: _cache[44] || (_cache[44] = $event => (javdbDialog.value = false))
                }, {
                  default: _withCtx(() => [
                    _createVNode(_component_v_icon, { icon: "mdi-close" })
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }),
            _createVNode(_component_v_divider),
            _createVNode(_component_v_card_text, { class: "ra-modal-body" }, {
              default: _withCtx(() => [
                _createElementVNode("div", _hoisted_67, [
                  _createElementVNode("div", _hoisted_68, [
                    _createVNode(_component_v_icon, {
                      color: "primary",
                      size: "20",
                      icon: "mdi-account-key-outline"
                    }),
                    _cache[106] || (_cache[106] = _createElementVNode("span", null, "登录凭据", -1))
                  ]),
                  (!form.javdb_enabled)
                    ? (_openBlock(), _createBlock(_component_v_alert, {
                        key: 0,
                        type: "info",
                        variant: "tonal",
                        density: "compact",
                        class: "mb-4"
                      }, {
                        default: _withCtx(() => [...(_cache[107] || (_cache[107] = [
                          _createTextVNode("JavDB 当前关闭。可以先填写凭据，回到设置页打开开关后再保存。", -1)
                        ]))]),
                        _: 1
                      }))
                    : _createCommentVNode("", true),
                  _createElementVNode("div", _hoisted_69, [
                    _createVNode(_component_v_text_field, {
                      modelValue: form.javdb_username,
                      "onUpdate:modelValue": [
                        _cache[45] || (_cache[45] = $event => ((form.javdb_username) = $event)),
                        onEdit
                      ],
                      label: "账号",
                      variant: "outlined",
                      color: "primary",
                      "prepend-inner-icon": "mdi-account-outline",
                      autocomplete: "off",
                      spellcheck: "false",
                      "hide-details": ""
                    }, null, 8, ["modelValue"]),
                    _createVNode(_component_v_text_field, {
                      modelValue: form.javdb_password,
                      "onUpdate:modelValue": [
                        _cache[46] || (_cache[46] = $event => ((form.javdb_password) = $event)),
                        onEdit
                      ],
                      label: "密码",
                      variant: "outlined",
                      color: "primary",
                      "prepend-inner-icon": "mdi-lock-outline",
                      type: reveal.javdb_password ? 'text' : 'password',
                      "append-inner-icon": reveal.javdb_password ? 'mdi-eye-off-outline' : 'mdi-eye-outline',
                      autocomplete: "new-password",
                      spellcheck: "false",
                      "hide-details": "",
                      "onClick:appendInner": _cache[47] || (_cache[47] = $event => (reveal.javdb_password = !reveal.javdb_password))
                    }, null, 8, ["modelValue", "type", "append-inner-icon"]),
                    _createVNode(_component_v_text_field, {
                      "model-value": form.javdb_token,
                      label: "登录令牌（系统自动生成）",
                      placeholder: "无需填写，使用账号和密码首次登录后自动生成",
                      variant: "outlined",
                      color: "primary",
                      "prepend-inner-icon": "mdi-key-outline",
                      type: reveal.javdb_token ? 'text' : 'password',
                      "append-inner-icon": reveal.javdb_token ? 'mdi-eye-off-outline' : 'mdi-eye-outline',
                      autocomplete: "new-password",
                      spellcheck: "false",
                      readonly: "",
                      "persistent-placeholder": "",
                      "hide-details": "",
                      "onClick:appendInner": _cache[48] || (_cache[48] = $event => (reveal.javdb_token = !reveal.javdb_token))
                    }, null, 8, ["model-value", "type", "append-inner-icon"])
                  ]),
                  _cache[108] || (_cache[108] = _createElementVNode("div", { class: "ra-source-note text-caption text-medium-emphasis" }, "只需填写账号和密码。登录令牌会在首次登录时自动生成并保存，无需手动填写；已有令牌会自动复用，失效后自动重新登录更新。", -1))
                ])
              ]),
              _: 1
            }),
            _createVNode(_component_v_divider),
            _createVNode(_component_v_card_actions, { class: "ra-modal-actions" }, {
              default: _withCtx(() => [
                _cache[110] || (_cache[110] = _createElementVNode("span", { class: "text-caption text-medium-emphasis" }, "修改后请点击“完成”，再点击设置页底部的“保存设置”。", -1)),
                _createVNode(_component_v_spacer),
                _createVNode(_component_v_btn, {
                  color: "primary",
                  variant: "tonal",
                  "prepend-icon": "mdi-check",
                  onClick: _cache[49] || (_cache[49] = $event => (javdbDialog.value = false))
                }, {
                  default: _withCtx(() => [...(_cache[109] || (_cache[109] = [
                    _createTextVNode("完成", -1)
                  ]))]),
                  _: 1
                })
              ]),
              _: 1
            })
          ]),
          _: 1
        })
      ]),
      _: 1
    }, 8, ["modelValue"]),
    _createVNode(_component_v_dialog, {
      modelValue: tpdbDialog.value,
      "onUpdate:modelValue": _cache[55] || (_cache[55] = $event => ((tpdbDialog).value = $event)),
      "max-width": "640",
      scrollable: ""
    }, {
      default: _withCtx(() => [
        _createVNode(_component_v_card, {
          rounded: "xl",
          class: "ra-modal-card"
        }, {
          default: _withCtx(() => [
            _createVNode(_component_v_card_title, { class: "ra-modal-head" }, {
              default: _withCtx(() => [
                _createVNode(_component_v_avatar, {
                  color: "primary",
                  variant: "tonal",
                  rounded: "lg",
                  size: "40"
                }, {
                  default: _withCtx(() => [
                    _createVNode(_component_v_icon, {
                      icon: "mdi-filmstrip-box-multiple",
                      size: "22"
                    })
                  ]),
                  _: 1
                }),
                _cache[111] || (_cache[111] = _createElementVNode("div", { class: "ra-modal-heading" }, [
                  _createElementVNode("div", { class: "ra-modal-title" }, "ThePornDB 配置"),
                  _createElementVNode("div", { class: "ra-modal-sub text-caption text-medium-emphasis" }, "在弹窗内修改后点击“完成”，再保存设置页。")
                ], -1)),
                _createVNode(_component_v_spacer),
                _createVNode(_component_v_btn, {
                  icon: "",
                  variant: "text",
                  "aria-label": "关闭 ThePornDB 配置",
                  onClick: _cache[51] || (_cache[51] = $event => (tpdbDialog.value = false))
                }, {
                  default: _withCtx(() => [
                    _createVNode(_component_v_icon, { icon: "mdi-close" })
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }),
            _createVNode(_component_v_divider),
            _createVNode(_component_v_card_text, { class: "ra-modal-body" }, {
              default: _withCtx(() => [
                _createElementVNode("div", _hoisted_70, [
                  _createElementVNode("div", _hoisted_71, [
                    _createVNode(_component_v_icon, {
                      color: "primary",
                      size: "20",
                      icon: "mdi-key-outline"
                    }),
                    _cache[112] || (_cache[112] = _createElementVNode("span", null, "访问令牌", -1))
                  ]),
                  (!form.tpdb_enabled)
                    ? (_openBlock(), _createBlock(_component_v_alert, {
                        key: 0,
                        type: "info",
                        variant: "tonal",
                        density: "compact",
                        class: "mb-4"
                      }, {
                        default: _withCtx(() => [...(_cache[113] || (_cache[113] = [
                          _createTextVNode("ThePornDB 当前关闭。可以先填写令牌，回到设置页打开开关后再保存。", -1)
                        ]))]),
                        _: 1
                      }))
                    : _createCommentVNode("", true),
                  _createVNode(_component_v_text_field, {
                    modelValue: form.tpdb_token,
                    "onUpdate:modelValue": [
                      _cache[52] || (_cache[52] = $event => ((form.tpdb_token) = $event)),
                      onEdit
                    ],
                    label: "ThePornDB 访问令牌",
                    variant: "outlined",
                    color: "primary",
                    "prepend-inner-icon": "mdi-key-outline",
                    type: reveal.tpdb ? 'text' : 'password',
                    "append-inner-icon": reveal.tpdb ? 'mdi-eye-off-outline' : 'mdi-eye-outline',
                    autocomplete: "new-password",
                    spellcheck: "false",
                    "hide-details": "",
                    "onClick:appendInner": _cache[53] || (_cache[53] = $event => (reveal.tpdb = !reveal.tpdb))
                  }, null, 8, ["modelValue", "type", "append-inner-icon"]),
                  _cache[114] || (_cache[114] = _createElementVNode("div", { class: "ra-source-note text-caption text-medium-emphasis" }, "用于番号补充查找，以及欧美无番号作品按文件名查找场景。", -1))
                ])
              ]),
              _: 1
            }),
            _createVNode(_component_v_divider),
            _createVNode(_component_v_card_actions, { class: "ra-modal-actions" }, {
              default: _withCtx(() => [
                _cache[116] || (_cache[116] = _createElementVNode("span", { class: "text-caption text-medium-emphasis" }, "修改后请点击“完成”，再点击设置页底部的“保存设置”。", -1)),
                _createVNode(_component_v_spacer),
                _createVNode(_component_v_btn, {
                  color: "primary",
                  variant: "tonal",
                  "prepend-icon": "mdi-check",
                  onClick: _cache[54] || (_cache[54] = $event => (tpdbDialog.value = false))
                }, {
                  default: _withCtx(() => [...(_cache[115] || (_cache[115] = [
                    _createTextVNode("完成", -1)
                  ]))]),
                  _: 1
                })
              ]),
              _: 1
            })
          ]),
          _: 1
        })
      ]),
      _: 1
    }, 8, ["modelValue"]),
    _createVNode(_component_v_dialog, {
      modelValue: errorDialog.show,
      "onUpdate:modelValue": _cache[57] || (_cache[57] = $event => ((errorDialog.show) = $event)),
      "max-width": "560"
    }, {
      default: _withCtx(() => [
        _createVNode(_component_v_card, {
          rounded: "xl",
          role: "alertdialog",
          "aria-modal": "true"
        }, {
          default: _withCtx(() => [
            _createVNode(_component_v_card_title, { class: "d-flex align-center ga-2" }, {
              default: _withCtx(() => [
                _createVNode(_component_v_icon, {
                  color: "error",
                  icon: "mdi-alert-circle-outline"
                }),
                _createElementVNode("span", null, _toDisplayString(errorDialog.title), 1)
              ]),
              _: 1
            }),
            _createVNode(_component_v_card_text, null, {
              default: _withCtx(() => [
                (errorDialog.lines.length > 1)
                  ? (_openBlock(), _createElementBlock("ul", _hoisted_72, [
                      (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(errorDialog.lines, (item, i) => {
                        return (_openBlock(), _createElementBlock("li", {
                          key: i,
                          class: "mb-1"
                        }, _toDisplayString(item), 1))
                      }), 128))
                    ]))
                  : (_openBlock(), _createElementBlock("div", _hoisted_73, _toDisplayString(errorDialog.lines[0]), 1))
              ]),
              _: 1
            }),
            _createVNode(_component_v_card_actions, { class: "justify-end" }, {
              default: _withCtx(() => [
                _createVNode(_component_v_btn, {
                  color: "primary",
                  variant: "flat",
                  onClick: _cache[56] || (_cache[56] = $event => (errorDialog.show = false))
                }, {
                  default: _withCtx(() => [...(_cache[117] || (_cache[117] = [
                    _createTextVNode("知道了", -1)
                  ]))]),
                  _: 1
                })
              ]),
              _: 1
            })
          ]),
          _: 1
        })
      ]),
      _: 1
    }, 8, ["modelValue"])
  ], 512))
}
}

};
const SettingsPanel = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-86daf409"]]);

export { SettingsPanel as S };
