<script setup>
import { computed, inject, nextTick, onMounted, reactive, ref } from 'vue'
import {
  DEFAULT_FEATURES as featureDefaults,
  DEFAULT_RUN_LIMIT,
  DEFAULT_SCAN_INTERVAL,
  FEATURE_SWITCH_KEYS as featureSwitchKeys,
  FEATURE_TEXT_KEYS as featureTextKeys,
  MAX_RUN_LIMIT,
  MAX_SCAN_INTERVAL,
  MIN_RUN_LIMIT,
  MIN_SCAN_INTERVAL,
  canonicalSignature,
  metaTubeUrlProblem,
  normalizeProviderList,
} from '../utils/settingsCanonical.js'
// Vuetify 控件由宿主全局注册（MoviePilot-Frontend createVuetify components），
// 模板直接使用 <v-*> 标签，不再在插件内打包第二份 Vuetify（开发指南 8.2/8.3）。

const props = defineProps({
  initialConfig: { type: Object, default: () => ({}) },
  api: { type: Object, default: () => ({}) },
  pluginId: { type: String, default: 'RaccoonAdult' },
  directSave: { type: Boolean, default: false },
  surface: { type: String, default: 'dialog' },
  initialTab: { type: String, default: 'connect' },
})
const emit = defineEmits(['save', 'close', 'saved', 'open-dashboard', 'layout'])
// 官方 Page/Config 宿主会注入主应用统一 Toast；不要在本插件另建 VSnackbar。
// 旧宿主未提供该注入时保持配置窗打开，让下方已有的页内成功提示可见。
const hostToast = inject('moviepilot:toast', null)

const base = computed(() => `plugin/${props.pluginId || 'RaccoonAdult'}`)
const version = ref('0.3.0')
const form = reactive({
  enabled: false,
  delete_torrent_enabled: false,
  metatube_enabled: true,
  url: '',
  token: '',
  javdb_enabled: false,
  javdb_username: '',
  javdb_password: '',
  javdb_token: '',
  tpdb_enabled: false,
  tpdb_token: '',
  interval: DEFAULT_SCAN_INTERVAL,
  limit: DEFAULT_RUN_LIMIT,
  bindings: [],
  media_profile: 'feiniu',
  ...featureDefaults,
})
const directories = ref([])
const pick = ref('')
const loading = ref(false)
const saving = ref(false)
const checking = ref(false)
const metatubeDialog = ref(false)
const javdbDialog = ref(false)
const tpdbDialog = ref(false)
const notice = ref('')
const failures = ref([])
const errorDialog = reactive({ show: false, title: '', lines: [] })
const checkResult = ref(null)
const loadedSnapshot = ref('')
const panelEl = ref(null)
const reveal = reactive({
  metatube: false, javdb_token: false, javdb_password: false,
  tpdb: false, translation: false,
})

const featureDetailKeys = [
  'enable_collections', 'enable_directors', 'enable_ratings', 'enable_trailers',
  'enable_real_actor_names', 'enable_badges', 'enable_movie_provider_filter',
  'enable_template', 'enable_title_substitution', 'enable_actor_substitution',
  'enable_genre_substitution',
]

function unwrap(response) {
  if (response && response.success !== undefined && Object.prototype.hasOwnProperty.call(response, 'data')) return response.data
  return response?.data ?? response
}
function errText(e) {
  const d = e?.response?.data || {}
  return typeof (d.detail || d.message) === 'string' ? (d.detail || d.message) : (e?.message || '请求失败')
}
function newId() {
  return 'b-' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6)
}
function asInt(value, fallback) {
  const n = Number(value)
  return Number.isFinite(n) ? Math.round(n) : fallback
}
function asNumber(value, fallback) {
  const n = Number(value)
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
  const c = value || {}
  form.enabled = Boolean(c.enabled)
  form.delete_torrent_enabled = Boolean(c.delete_torrent_enabled)
  form.metatube_enabled = c.metatube_enabled === undefined ? true : Boolean(c.metatube_enabled)
  form.url = c.metatube_url || ''
  form.token = c.metatube_token || ''
  form.javdb_enabled = Boolean(c.javdb_enabled)
  form.javdb_username = c.javdb_username || ''
  form.javdb_password = c.javdb_password || ''
  form.javdb_token = c.javdb_token || ''
  form.tpdb_enabled = Boolean(c.tpdb_enabled)
  form.tpdb_token = c.tpdb_token || ''
  form.interval = asInt(c.scan_interval ?? DEFAULT_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
  form.limit = asInt(c.run_limit ?? DEFAULT_RUN_LIMIT, DEFAULT_RUN_LIMIT)
  form.media_profile = c.media_profile === 'emby' ? 'emby' : 'feiniu'
  form.bindings = rowsFrom(c.bindings)
  for (const key of featureSwitchKeys) {
    form[key] = c[key] === undefined ? featureDefaults[key] : Boolean(c[key])
  }
  for (const key of featureTextKeys) form[key] = c[key] ?? featureDefaults[key]
  form.badge_url = c.badge_url || featureDefaults.badge_url
  form.name_template = c.name_template || featureDefaults.name_template
  form.tagline_template = c.tagline_template || featureDefaults.tagline_template
  form.translation_mode = c.translation_mode || featureDefaults.translation_mode
  form.translation_engine = c.translation_engine || featureDefaults.translation_engine
  form.primary_image_ratio = asNumber(c.primary_image_ratio, featureDefaults.primary_image_ratio)
  form.default_image_quality = asInt(c.default_image_quality, featureDefaults.default_image_quality)
  directories.value = Array.isArray(c.directories) ? c.directories : []
  if (c.version) version.value = String(c.version)
  loadedSnapshot.value = signature()
}
function collectModel() {
  const model = {
    enabled: Boolean(form.enabled),
    delete_torrent_enabled: Boolean(form.delete_torrent_enabled),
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
  }
  for (const key of featureSwitchKeys) model[key] = Boolean(form[key])
  for (const key of featureTextKeys) model[key] = (form[key] || '').trim()
  return model
}
function signature() {
  return canonicalSignature(collectModel())
}
const dirty = computed(() => loadedSnapshot.value !== '' && signature() !== loadedSnapshot.value)
// 名称可以留空：后端会按下载目录名自动推导，与手填一样用于界面显示。
const enabledBindings = computed(() => form.bindings.filter(row => row.enabled && row.download_root.trim() && row.library_root.trim()).length)
const activeFeatureCount = computed(() => {
  let count = featureDetailKeys.filter(key => form[key]).length
  if (form.translation_mode !== 'disabled') count += 1
  return count
})
const sourceLabels = computed(() => [
  form.metatube_enabled ? 'MetaTube' : '',
  form.javdb_enabled ? 'JavDB' : '',
  form.tpdb_enabled ? 'ThePornDB' : '',
].filter(Boolean))
const javdbCredentialCount = computed(() => [
  form.javdb_username, form.javdb_password, form.javdb_token,
].filter(value => String(value || '').trim()).length)
const javdbSummary = computed(() => {
  if (String(form.javdb_token || '').trim()) return '登录令牌已自动生成'
  const hasUser = Boolean(String(form.javdb_username || '').trim())
  const hasPassword = Boolean(String(form.javdb_password || '').trim())
  if (hasUser && hasPassword) return '账号和密码已填写 · 登录后自动生成令牌'
  if (hasUser || hasPassword) return '账号或密码未填完整'
  return '尚未填写账号和密码'
})
const tpdbSummary = computed(() => String(form.tpdb_token || '').trim()
  ? '访问令牌已填写' : '尚未填写访问令牌')
const summary = computed(() => {
  const sources = sourceLabels.value.length ? `刮削源 ${sourceLabels.value.join(' → ')}` : '未启用刮削源'
  return `${sources} · 已启用 ${enabledBindings.value}/${form.bindings.length} 条绑定 · 目录有新增视频才自动整理`
})

const translationModeItems = [
  { title: '关闭翻译', value: 'disabled' },
  { title: '仅标题', value: 'title' },
  { title: '仅简介', value: 'summary' },
  { title: '标题和简介', value: 'both' },
]
const translationEngineItems = [
  { title: '百度翻译', value: 'baidu' },
  { title: 'Google 翻译', value: 'google' },
  { title: 'Google（免费）', value: 'googlefree' },
  { title: 'DeepL', value: 'deepl' },
  { title: 'OpenAI', value: 'openai' },
]
const profileItems = [
  { title: '飞牛影视', value: 'feiniu' },
  { title: 'Emby', value: 'emby' },
]

function clearFeedback() {
  notice.value = ''
  failures.value = []
  checkResult.value = null
}
function showFailure(title, lines) {
  errorDialog.title = title
  errorDialog.lines = (Array.isArray(lines) ? lines : [lines]).filter(Boolean)
  errorDialog.show = true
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
    const problem = urlProblem(model.metatube_url)
    if (problem) return 'MetaTube：' + problem
  }
  return ''
}
function setPluginEnabled(next) {
  if (next) {
    const model = collectModel()
    const names = ['metatube', 'javdb', 'tpdb'].filter(name => model[`${name}_enabled`])
    if (!names.length) {
      showFailure('无法启用插件', ['请先启用并配置至少一个刮削源（MetaTube、JavDB 或 ThePornDB）。'])
      resetRejectedSwitch('enabled')
      return
    }
    if (!names.some(name => sourceReady(name, model))) {
      const reasons = names.map(name => sourceEnableProblem(name, model)).filter(Boolean)
      showFailure('无法启用插件', reasons.length ? reasons : ['请先填写所选刮削源的凭据或服务地址。'])
      resetRejectedSwitch('enabled')
      return
    }
  }
  form.enabled = Boolean(next)
  onEdit()
}
function resetRejectedSwitch(key) {
  // A controlled v-switch can keep its optimistic internal state when the
  // parent rejects an enable without changing the prop. Pass through the
  // requested state for one render, then restore the authoritative false.
  form[key] = true
  nextTick(() => {
    form[key] = false
    onEdit()
  })
}
function setSourceEnabled(name, next) {
  if (next) {
    const reason = sourceEnableProblem(name)
    if (reason) {
      showFailure(`无法启用 ${name === 'javdb' ? 'JavDB' : 'ThePornDB'}`, [reason])
      resetRejectedSwitch(`${name}_enabled`)
      return
    }
  }
  form[`${name}_enabled`] = Boolean(next)
  onEdit()
}
// 凭据输入过程中不改变启用开关。用户全选删除旧值准备重输时，开关必须
// 保持开启；真正未填完整时由保存校验明确提示，而不是静默停用该源。
function onEdit() {
  clearFeedback()
}
function openMetatubeConfig() {
  metatubeDialog.value = true
}
function openJavdbConfig() {
  javdbDialog.value = true
}
function openTpdbConfig() {
  tpdbDialog.value = true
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
  const x = normalizedPath(a)
  const y = normalizedPath(b)
  if (x === '/' || y === '/') return true
  return x === y || x.startsWith(y + '/') || y.startsWith(x + '/')
}
function isManagedBinding(row) {
  return directories.value.some(d => samePath(d.download_path, row.download_root) && samePath(d.library_path, row.library_root))
}
const pickedDirectory = computed(() => directories.value.find(d => d.key === pick.value) || null)
const pickBound = computed(() => {
  const d = pickedDirectory.value
  if (!d) return false
  return form.bindings.some(row => samePath(row.download_root, d.download_path) && samePath(row.library_root, d.library_path))
})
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
  const problems = []
  if (model.enable_badges) {
    if (!model.badge_url) problems.push('启用徽章时请填写徽章图片名称或地址（例如 zimu.png）。')
    else if (model.badge_url.length > 2048) problems.push('徽章图片地址不能超过 2048 个字符。')
  }
  if (String(form.primary_image_ratio).trim() === '' || !Number.isFinite(model.primary_image_ratio)
    || model.primary_image_ratio === 0) {
    problems.push('主图裁切比例须为非 0 的有限数值（任意负数使用 MetaTube 默认值）。')
  }
  if (String(form.default_image_quality).trim() === ''
    || !Number.isInteger(model.default_image_quality)
    || model.default_image_quality < 0 || model.default_image_quality > 100) {
    problems.push('默认图片质量须为 0–100 的整数。')
  }
  if (model.enable_movie_provider_filter && !parseProviderList(model.movie_provider_filter).length) {
    problems.push('启用提供方过滤时请填写至少一个提供方名称，用英文逗号分隔，例如 JavBus,FC2。')
  }
  if (model.enable_template) {
    if (!model.name_template) problems.push('启用模板时请填写名称模板。')
    else if (model.name_template.length > 300) problems.push('名称模板不能超过 300 个字符。')
    if (!model.tagline_template) problems.push('启用模板时请填写标语模板。')
    else if (model.tagline_template.length > 300) problems.push('标语模板不能超过 300 个字符。')
  }
  if (model.translation_mode !== 'disabled') {
    const engine = model.translation_engine
    if (engine === 'baidu' && (!model.translation_baidu_app_id || !model.translation_baidu_app_key)) {
      problems.push('使用百度翻译时请填写 App ID 和 App Key。')
    }
    if (engine === 'google' && !model.translation_google_api_key) {
      problems.push('使用 Google 翻译时请填写 API Key。')
    }
    if (engine === 'deepl' && !model.translation_deepl_api_key) {
      problems.push('使用 DeepL 翻译时请填写 API Key。')
    }
    if (engine === 'openai' && !model.translation_openai_api_key) {
      problems.push('使用 OpenAI 翻译时请填写 API Key。')
    }
  }
  for (const [enabledKey, tableKey, label] of [
    ['enable_title_substitution', 'title_substitution_table', '标题替换'],
    ['enable_actor_substitution', 'actor_substitution_table', '演员替换'],
    ['enable_genre_substitution', 'genre_substitution_table', '类型替换'],
  ]) {
    if (model[enabledKey] && !hasSubstitutionRule(model[tableKey])) {
      problems.push(`启用${label}时请至少填写一条“原文=替换内容”规则（等号右侧留空表示删除）。`)
    }
  }
  return problems
}
function collectProblems(requireReady) {
  const model = collectModel()
  const problems = []
  if (requireReady && !model.enabled) problems.push('插件当前未启用。')
  if (!model.metatube_enabled && !model.javdb_enabled && !model.tpdb_enabled) {
    problems.push('至少需要启用一个刮削源（JavDB、MetaTube 或 ThePornDB）。')
  }
  if (model.metatube_enabled) {
    if (!model.metatube_url) problems.push('已启用 MetaTube，请点击“配置 MetaTube 功能”填写服务地址。')
    else {
      const problem = urlProblem(model.metatube_url)
      if (problem) problems.push(problem)
    }
    problems.push(...featureProblems(model))
  } else if (model.metatube_url) {
    const problem = urlProblem(model.metatube_url)
    if (problem) problems.push(problem)
  }
  if (model.javdb_enabled && !model.javdb_token
    && !(model.javdb_username && model.javdb_password)) {
    problems.push('已启用 JavDB，请先填写账号和密码；登录令牌由系统自动生成，不需要手动填写。')
  }
  if (model.tpdb_enabled && !model.tpdb_token) {
    problems.push('已启用 ThePornDB，请填写访问令牌。')
  }
  if (!Number.isInteger(model.scan_interval) || model.scan_interval < MIN_SCAN_INTERVAL || model.scan_interval > MAX_SCAN_INTERVAL) {
    problems.push(`新增监听检查间隔须为 ${MIN_SCAN_INTERVAL}–${MAX_SCAN_INTERVAL} 秒的整数。`)
  }
  if (!Number.isInteger(model.run_limit) || model.run_limit < MIN_RUN_LIMIT || model.run_limit > MAX_RUN_LIMIT) {
    problems.push(`每批最多处理须为 ${MIN_RUN_LIMIT}–${MAX_RUN_LIMIT} 条的整数。`)
  }
  model.bindings.forEach((row, index) => {
    if (!row.enabled) return
    const no = `绑定 ${index + 1}`
    if (!row.download_root) problems.push(`${no} 缺少下载目录。`)
    else if (!isAbsolutePath(row.download_root)) problems.push(`${no} 的下载目录须为绝对路径。`)
    if (!row.library_root) problems.push(`${no} 缺少媒体库根目录。`)
    else if (!isAbsolutePath(row.library_root)) problems.push(`${no} 的媒体库根目录须为绝对路径。`)
    if (row.download_root && row.library_root && isAbsolutePath(row.download_root) && isAbsolutePath(row.library_root)
      && pathsOverlap(row.download_root, row.library_root)) {
      problems.push(`${no} 的下载目录与媒体库目录不能相同或相互包含。`)
    }
  })
  const filled = model.bindings.filter(row => row.enabled
    && isAbsolutePath(row.download_root) && isAbsolutePath(row.library_root))
  for (let i = 0; i < filled.length; i += 1) {
    for (let j = i + 1; j < filled.length; j += 1) {
      const a = filled[i]
      const b = filled[j]
      const ai = model.bindings.indexOf(a) + 1
      const bi = model.bindings.indexOf(b) + 1
      if (pathsOverlap(a.download_root, b.download_root)) {
        problems.push(`绑定 ${bi} 的下载目录与绑定 ${ai} 的下载目录重叠。`)
      }
      if (pathsOverlap(a.download_root, b.library_root) || pathsOverlap(b.download_root, a.library_root)) {
        problems.push(`绑定 ${ai} 与绑定 ${bi} 的下载目录和媒体库目录重叠或嵌套。`)
      }
      if (!samePath(a.library_root, b.library_root) && pathsOverlap(a.library_root, b.library_root)) {
        problems.push(`绑定 ${ai} 与绑定 ${bi} 的媒体库目录相互嵌套。`)
      }
    }
  }
  if (requireReady && !model.bindings.some(row => row.enabled)) {
    problems.push('至少需要一条启用的目录绑定。')
  }
  return [...new Set(problems)]
}
function addBlank() {
  onEdit()
  form.bindings.push({
    id: newId(), name: '', download_root: '', library_root: '',
    media_profile: form.media_profile === 'emby' ? 'emby' : 'feiniu', enabled: true,
  })
  nextTick(() => {
    const rows = panelEl.value?.querySelectorAll('.ra-binding-row') || []
    const input = rows[rows.length - 1]?.querySelector('input')
    if (input) input.focus()
  })
}
function addFromDirectory() {
  const d = pickedDirectory.value
  if (!d) return
  clearFeedback()
  if (form.bindings.some(row => samePath(row.download_root, d.download_path)
    && samePath(row.library_root, d.library_path))) {
    failures.value = ['该 MoviePilot 目录已经在绑定列表中。']
    return
  }
  form.bindings.push({
    id: newId(), name: d.name || '', download_root: d.download_path || '',
    library_root: d.library_path || '', media_profile: form.media_profile === 'emby' ? 'emby' : 'feiniu',
    enabled: true,
  })
  pick.value = ''
}
function removeBinding(index) {
  onEdit()
  form.bindings.splice(index, 1)
}
function directoryLabel(d) {
  return `${d.name || d.download_path} · ${d.download_path} → ${d.library_path}`
}
const directoryItems = computed(() => directories.value.map(d => ({ title: directoryLabel(d), value: d.key })))

async function load(quiet = false) {
  if (!quiet) loading.value = true
  try {
    const data = unwrap(await props.api.get(`${base.value}/settings`))
    if (data && typeof data === 'object') apply(data)
    else apply(props.initialConfig)
    return true
  } catch (e) {
    if (!loadedSnapshot.value) apply(props.initialConfig)
    failures.value = ['读取已保存配置失败：' + errText(e)]
    return false
  } finally {
    loading.value = false
  }
}
async function save() {
  if (saving.value || loading.value) return
  clearFeedback()
  const model = collectModel()
  const problems = collectProblems(Boolean(model.enabled))
  if (problems.length) {
    failures.value = problems
    showFailure('无法保存设置', problems)
    return
  }
  saving.value = true
  const previousSnapshot = loadedSnapshot.value
  const wantedSignature = signature()
  try {
    if (!props.directSave) {
      emit('save', model)
      return
    }
    const raw = await props.api.put(base.value, model)
    // PUT 的成功与拒绝都是顶层 {success, message} envelope。必须先看原始
    // 响应，不能先 unwrap（拒绝时的 data:null 会把失败伪装成空值）。
    const res = raw && typeof raw === 'object' && raw.success === undefined
      && raw.data && typeof raw.data === 'object' && raw.data.success !== undefined
      ? raw.data : raw
    if (res && res.success === false) {
      throw new Error(res.message || res.detail || 'MoviePilot 拒绝了这次保存')
    }
    const ok = await load(true)
    if (ok && loadedSnapshot.value === wantedSignature) {
      const savedNotice = model.enabled
        ? `设置已保存，当前启用 ${sourceLabels.value.join(' → ')}；检测到目录新增视频后会自动整理。`
        : '设置已保存。插件当前处于停用状态，启用后才会监听目录新增。'
      notice.value = savedNotice
      emit('saved', model)
      if (hostToast && typeof hostToast.success === 'function') {
        hostToast.success('插件 浣熊成人刮削增强版 配置已保存')
        emit('close')
      }
    } else {
      if (ok) {
        // 宿主接受请求但回读内容不一致：恢复刚才的草稿并保留 dirty，
        // 不关闭弹窗，避免把未生效的修改当成保存成功。
        apply({ ...model, directories: directories.value, version: version.value })
        loadedSnapshot.value = previousSnapshot
      }
      const why = failures.value.length ? failures.value : ['保存后重新读取的配置与提交内容不一致，修改尚未确认保存，请检查后重试。']
      showFailure('保存结果确认失败', why)
    }
  } catch (e) {
    const reason = errText(e)
    // 明确拒绝时保留用户正在编辑的表单，不能 load() 用旧配置覆盖草稿。
    failures.value = ['保存失败：' + reason]
    showFailure('保存失败', ['原因：' + reason])
  } finally {
    saving.value = false
  }
}
async function runCheck() {
  if (checking.value || loading.value) return
  checking.value = true
  clearFeedback()
  try {
    const problems = collectProblems(true)
    if (problems.length) {
      checkResult.value = { state: 'err', title: `发现 ${problems.length} 个需要处理的问题`, lines: problems }
      return
    }
    if (dirty.value) {
      checkResult.value = { state: 'warn', title: '表单填写完整，修改尚未保存', lines: ['请先点击“保存设置”，再检测已经生效的运行配置。'] }
      return
    }
    const raw = await props.api.get(`${base.value}/self_check`)
    // self_check 的顶层同时带有 success 和引擎快照 data；顶层才是自检结论。
    const data = (raw && raw.success !== undefined ? raw : unwrap(raw)) || {}
    const backendProblems = Array.isArray(data.problems) ? data.problems : []
    if (data.healthy && !backendProblems.length) {
      checkResult.value = {
        state: 'ok', title: '配置检测通过',
        lines: [`已保存的配置可以自动整理 · v${data.version || version.value} · 监听目录新增，不按间隔全盘重刮`],
      }
    } else {
      checkResult.value = {
        state: 'err', title: '已保存配置发现需要处理的问题',
        lines: backendProblems.length ? backendProblems : ['配置尚未满足运行条件。'],
      }
    }
  } catch (e) {
    checkResult.value = { state: 'err', title: '检测请求失败', lines: [errText(e)] }
  } finally {
    checking.value = false
  }
}
onMounted(() => {
  emit('layout', { maxWidth: '52rem' })
  load()
})
</script>

<template>
  <div ref="panelEl" class="ra-settings">
    <v-sheet color="transparent" class="ra-sheet">
      <v-progress-linear v-if="loading" color="primary" indeterminate rounded class="mb-4" />

      <div class="ra-head">
        <v-avatar color="primary" variant="tonal" rounded="lg" size="40">
          <v-icon icon="mdi-movie-open-outline" size="22" />
        </v-avatar>
        <div class="ra-head-text">
          <div class="ra-title">浣熊成人刮削增强版</div>
          <div class="ra-subtitle text-caption text-medium-emphasis">JavDB / MetaTube / ThePornDB 多源聚合 · v{{ version }}</div>
        </div>
        <v-spacer />
        <v-switch
          :model-value="form.enabled"
          color="primary"
          inset
          hide-details
          label="启用"
          class="ra-enable"
          @update:model-value="setPluginEnabled"
        />
      </div>

      <v-alert v-if="notice" type="success" variant="tonal" closable class="mb-4" @click:close="notice = ''">
        {{ notice }}
      </v-alert>
      <v-alert v-if="failures.length" type="error" variant="tonal" class="mb-4">
        <div class="font-weight-medium">请先处理以下问题</div>
        <ul class="ps-5 mt-1">
          <li v-for="(item, i) in failures" :key="i">{{ item }}</li>
        </ul>
      </v-alert>

      <div class="ra-section-title">
        <v-icon color="primary" size="20" icon="mdi-database-cog-outline" />
        <span>刮削源</span>
      </div>
      <div class="ra-hint text-body-2 text-medium-emphasis">启用 MetaTube 时优先使用 MetaTube，JavDB → ThePornDB 仅作备用；MetaTube 未启用、未命中或异常时自动回退到 JavDB → ThePornDB。欧美无番号作品可由 ThePornDB 按文件名匹配。</div>

      <div class="ra-source-grid">
        <div class="ra-source-column">
          <v-card variant="outlined" rounded="lg" class="ra-source-card ra-source-card--javdb" :class="{ 'ra-source-on': form.javdb_enabled }">
            <div class="ra-source-head">
              <v-avatar color="primary" variant="tonal" rounded="lg" size="36">
                <v-icon icon="mdi-database-search-outline" size="20" />
              </v-avatar>
              <div class="ra-source-heading">
                <div class="ra-source-name">JavDB</div>
                <div class="ra-source-sub">番号目录 · 评分与演员</div>
              </div>
              <v-spacer />
              <v-switch
                :model-value="form.javdb_enabled"
                color="primary"
                inset
                hide-details
                label="启用"
                class="ra-source-switch"
                @update:model-value="setSourceEnabled('javdb', $event)"
              />
            </div>
            <div class="ra-source-body">
              <div class="ra-source-url">
                <v-icon size="16" icon="mdi-account-key-outline" />
                <span>{{ javdbSummary }}</span>
              </div>
              <v-btn
                color="primary"
                variant="tonal"
                prepend-icon="mdi-tune-variant"
                block
                class="mt-3"
                @click="openJavdbConfig"
              >
                配置 JavDB
                <v-chip v-if="javdbCredentialCount" size="x-small" class="ms-2" color="primary">{{ javdbCredentialCount }} 项</v-chip>
              </v-btn>
              <div class="ra-source-note text-caption text-medium-emphasis">只需填写账号和密码；登录令牌由系统自动生成并保存，无需手动填写。</div>
            </div>
          </v-card>

          <v-card variant="outlined" rounded="lg" class="ra-source-card ra-source-card--tpdb" :class="{ 'ra-source-on': form.tpdb_enabled }">
            <div class="ra-source-head">
              <v-avatar color="primary" variant="tonal" rounded="lg" size="36">
                <v-icon icon="mdi-filmstrip-box-multiple" size="20" />
              </v-avatar>
              <div class="ra-source-heading">
                <div class="ra-source-name">ThePornDB</div>
                <div class="ra-source-sub">外部资料库 · 欧美场景与 JAV 补充</div>
              </div>
              <v-spacer />
              <v-switch
                :model-value="form.tpdb_enabled"
                color="primary"
                inset
                hide-details
                label="启用"
                class="ra-source-switch"
                @update:model-value="setSourceEnabled('tpdb', $event)"
              />
            </div>
            <div class="ra-source-body">
              <div class="ra-source-url">
                <v-icon size="16" icon="mdi-key-outline" />
                <span>{{ tpdbSummary }}</span>
              </div>
              <v-btn
                color="primary"
                variant="tonal"
                prepend-icon="mdi-tune-variant"
                block
                class="mt-3"
                @click="openTpdbConfig"
              >
                配置 ThePornDB
                <v-chip v-if="form.tpdb_token && String(form.tpdb_token).trim()" size="x-small" class="ms-2" color="primary">1 项</v-chip>
              </v-btn>
              <div class="ra-source-note text-caption text-medium-emphasis">访问令牌在弹窗中配置，不在主设置页平铺。</div>
            </div>
          </v-card>
        </div>

        <v-card variant="outlined" rounded="lg" class="ra-source-card ra-source-card--metatube" :class="{ 'ra-source-on': form.metatube_enabled }">
          <div class="ra-source-head">
            <v-avatar color="primary" variant="tonal" rounded="lg" size="36">
              <v-icon icon="mdi-cube-outline" size="20" />
            </v-avatar>
            <div class="ra-source-heading">
              <div class="ra-source-name">MetaTube</div>
              <div class="ra-source-sub">聚合资料 · 精确番号匹配</div>
            </div>
            <v-spacer />
            <v-switch
              v-model="form.metatube_enabled"
              color="primary"
              inset
              hide-details
              label="启用"
              class="ra-source-switch"
              @update:model-value="onEdit"
            />
          </div>
          <div class="ra-source-body">
            <div class="ra-source-url">
              <v-icon size="16" icon="mdi-server-network" />
              <span>{{ form.url || '尚未配置服务地址' }}</span>
            </div>
            <v-btn
              color="primary"
              variant="tonal"
              prepend-icon="mdi-tune-variant"
              block
              class="mt-3"
              @click="openMetatubeConfig"
            >
              配置 MetaTube 功能
              <v-chip v-if="activeFeatureCount" size="x-small" class="ms-2" color="primary">{{ activeFeatureCount }} 项</v-chip>
            </v-btn>
            <div class="ra-source-note text-caption text-medium-emphasis">服务地址、评分、徽章、模板、翻译、提供方过滤与名称替换均在弹窗中配置。</div>
          </div>
        </v-card>
      </div>

      <div class="ra-section-title">
        <v-icon color="primary" size="20" icon="mdi-folder-sync-outline" />
        <span>目录绑定</span>
      </div>
      <div class="ra-hint text-body-2 text-medium-emphasis">下载目录只读，硬链接进入媒体库；两目录不能相同或相互包含。来自 MoviePilot 的目录只读，避免两份配置漂移；手动绑定的路径可以编辑。</div>

      <v-select
        v-if="directories.length"
        v-model="pick"
        :items="directoryItems"
        item-title="title"
        item-value="value"
        label="选择 MoviePilot 已配置的目录"
        variant="outlined"
        color="primary"
        hide-details
        class="mb-3"
        @update:model-value="onEdit"
      />
      <div class="ra-actions-row">
        <v-btn
          v-if="directories.length"
          color="primary"
          variant="tonal"
          prepend-icon="mdi-plus"
          :disabled="!pick || pickBound"
          @click="addFromDirectory"
        >{{ pickBound ? '该目录已添加' : '添加所选目录' }}</v-btn>
        <v-btn variant="outlined" prepend-icon="mdi-plus" @click="addBlank">手动添加绑定</v-btn>
      </div>

      <v-alert v-if="!directories.length" type="info" variant="tonal" class="mb-4">
        MoviePilot 尚未配置可用目录，可以手动添加下载目录和媒体库目录。
      </v-alert>
      <v-alert v-if="!form.bindings.length" type="info" variant="tonal" class="mb-4">
        还没有目录绑定，可从上方选择 MoviePilot 目录或手动添加。
      </v-alert>

      <v-card v-for="(row, index) in form.bindings" :key="row.id" variant="outlined" rounded="lg" class="ra-binding-row mb-5">
        <div class="ra-bind-title">
          <span>绑定 {{ index + 1 }}</span>
          <v-chip v-if="isManagedBinding(row)" size="x-small" color="primary" variant="tonal">来自 MoviePilot</v-chip>
          <v-chip v-if="!row.enabled" size="x-small" variant="tonal">已停用</v-chip>
        </div>
        <div class="ra-bind-fields">
          <v-text-field v-model="row.name" label="名称" variant="outlined" color="primary" placeholder="例如：成人无码" hide-details @update:model-value="onEdit" />
          <v-select v-model="row.media_profile" :items="profileItems" label="输出方案" variant="outlined" color="primary" hide-details @update:model-value="onEdit" />
          <v-text-field
            v-model="row.download_root"
            label="下载目录（只读）"
            variant="outlined"
            color="primary"
            prepend-inner-icon="mdi-download-outline"
            placeholder="下载目录绝对路径"
            spellcheck="false"
            hide-details
            :readonly="isManagedBinding(row)"
            @update:model-value="onEdit"
          />
          <v-text-field
            v-model="row.library_root"
            label="媒体库根目录"
            variant="outlined"
            color="primary"
            prepend-inner-icon="mdi-library"
            placeholder="媒体库根目录绝对路径"
            spellcheck="false"
            hide-details
            :readonly="isManagedBinding(row)"
            @update:model-value="onEdit"
          />
        </div>
        <div class="ra-bind-foot">
          <v-switch v-model="row.enabled" color="primary" label="启用此绑定" inset hide-details @update:model-value="onEdit" />
          <v-spacer />
          <v-btn variant="text" color="error" prepend-icon="mdi-delete-outline" @click="removeBinding(index)">移除</v-btn>
        </div>
      </v-card>

      <v-alert
        v-if="checkResult"
        :type="checkResult.state === 'ok' ? 'success' : checkResult.state === 'warn' ? 'warning' : 'error'"
        variant="tonal"
        class="mb-4"
        :title="checkResult.title"
      >
        <div v-for="(line, i) in checkResult.lines" :key="i" class="text-body-2">{{ line }}</div>
      </v-alert>

      <div class="ra-two-col">
        <v-text-field
          v-model.number="form.interval"
          type="number"
          :min="MIN_SCAN_INTERVAL"
          :max="MAX_SCAN_INTERVAL"
          step="1"
          label="新增监听检查间隔（秒）"
          variant="outlined"
          color="primary"
          hint="只检查监听器是否收到新增信号，不会重扫目录；发现新增视频后自动整理"
          persistent-hint
          @update:model-value="onEdit"
        />
        <v-text-field
          v-model.number="form.limit"
          type="number"
          :min="MIN_RUN_LIMIT"
          :max="MAX_RUN_LIMIT"
          step="1"
          label="每批最多处理（条）"
          variant="outlined"
          color="primary"
          hint="单次最多处理条数；没处理完的队列会在当前批次结束后自动继续"
          persistent-hint
          @update:model-value="onEdit"
        />
      </div>

      <div class="ra-section-title">
        <v-icon color="primary" size="20" icon="mdi-link-variant" />
        <span>下载器联动</span>
      </div>
      <div class="ra-linkage-setting">
        <v-switch
          v-model="form.delete_torrent_enabled"
          color="primary"
          inset
          hide-details
          label="删除下载源后联动删种"
          aria-label="删除下载源后联动删种"
          @update:model-value="onEdit"
        />
        <div class="ra-hint ra-hint-tight text-caption text-medium-emphasis">
          默认关闭。开启后，只有下载源文件确实被删除，才会通知 MoviePilot 的下载器助手移除对应种子；需要已安装并启用 DownloaderHelper。只删除记录或只删除媒体库文件不会触发删种。
        </div>
      </div>

      <div class="ra-foot">
        <span class="ra-summary text-body-2 text-medium-emphasis">{{ loading ? '正在读取配置…' : summary }}</span>
        <v-spacer />
        <v-btn variant="tonal" prepend-icon="mdi-shield-check" :loading="checking" :disabled="checking || loading" @click="runCheck">检测配置</v-btn>
        <v-btn color="primary" prepend-icon="mdi-content-save" :loading="saving" :disabled="saving || loading" @click="save">保存设置</v-btn>
      </div>
    </v-sheet>

    <v-dialog v-model="metatubeDialog" max-width="920" scrollable>
      <v-card rounded="xl" class="ra-modal-card">
        <v-card-title class="ra-modal-head">
          <v-avatar color="primary" variant="tonal" rounded="lg" size="40">
            <v-icon icon="mdi-tune-variant" size="22" />
          </v-avatar>
          <div class="ra-modal-heading">
            <div class="ra-modal-title">MetaTube 功能配置</div>
            <div class="ra-modal-sub text-caption text-medium-emphasis">在弹窗内修改后点击“完成”，再保存设置页。自动更新由 MoviePilot 管理，本插件不重复提供。</div>
          </div>
          <v-spacer />
          <v-btn icon variant="text" aria-label="关闭 MetaTube 配置" @click="metatubeDialog = false">
            <v-icon icon="mdi-close" />
          </v-btn>
        </v-card-title>
        <v-divider />
        <v-card-text class="ra-modal-body">
          <div class="ra-dialog-section">
            <div class="ra-dialog-title"><v-icon color="primary" size="20" icon="mdi-server-network" /><span>连接</span></div>
            <div class="ra-two-col">
              <v-text-field
                v-model="form.url"
                label="MetaTube 服务地址"
                variant="outlined"
                color="primary"
                prepend-inner-icon="mdi-server-network"
                placeholder="http://192.168.5.120:18080，可带 /v1"
                hide-details
                spellcheck="false"
                autocomplete="off"
                @update:model-value="onEdit"
              />
              <v-text-field
                v-model="form.token"
                label="MetaTube 访问令牌"
                variant="outlined"
                color="primary"
                prepend-inner-icon="mdi-key-outline"
                :type="reveal.metatube ? 'text' : 'password'"
                :append-inner-icon="reveal.metatube ? 'mdi-eye-off-outline' : 'mdi-eye-outline'"
                placeholder="服务端无鉴权时可留空"
                hide-details
                autocomplete="new-password"
                spellcheck="false"
                @click:append-inner="reveal.metatube = !reveal.metatube"
                @update:model-value="onEdit"
              />
            </div>
          </div>

          <div class="ra-dialog-section">
            <div class="ra-dialog-title"><v-icon color="primary" size="20" icon="mdi-tune" /><span>基础能力</span></div>
            <div class="ra-feature-grid">
              <div class="ra-feature-row">
                <div class="ra-feature-copy">
                  <div class="ra-feature-label">启用合集</div>
                  <div class="ra-feature-desc text-caption text-medium-emphasis">由系列信息写入 NFO 合集标签；原版默认关闭。</div>
                </div>
                <v-switch v-model="form.enable_collections" color="primary" inset hide-details aria-label="启用合集" @update:model-value="onEdit" />
              </div>
              <div class="ra-feature-row">
                <div class="ra-feature-copy">
                  <div class="ra-feature-label">启用导演</div>
                  <div class="ra-feature-desc text-caption text-medium-emphasis">写入导演信息到 NFO；仅使用刮削源实际提供的导演字段。</div>
                </div>
                <v-switch v-model="form.enable_directors" color="primary" inset hide-details aria-label="启用导演" @update:model-value="onEdit" />
              </div>
              <div class="ra-feature-row">
                <div class="ra-feature-copy">
                  <div class="ra-feature-label">启用评分</div>
                  <div class="ra-feature-desc text-caption text-medium-emphasis">把 MetaTube 社区评分换算为 0–10 写入 NFO，来源标记为 metatube。</div>
                </div>
                <v-switch v-model="form.enable_ratings" color="primary" inset hide-details aria-label="启用评分" @update:model-value="onEdit" />
              </div>
              <div class="ra-feature-row">
                <div class="ra-feature-copy">
                  <div class="ra-feature-label">启用预告片</div>
                  <div class="ra-feature-desc text-caption text-medium-emphasis">保留源提供的预告片地址并写入 NFO。</div>
                </div>
                <v-switch v-model="form.enable_trailers" color="primary" inset hide-details aria-label="启用预告片" @update:model-value="onEdit" />
              </div>
              <div class="ra-feature-row">
                <div class="ra-feature-copy">
                  <div class="ra-feature-label">启用真实演员名</div>
                  <div class="ra-feature-desc text-caption text-medium-emphasis">对 DUGA、FANZA、Getchu、MGS 来源，通过 AVBASE 查询并替换为真实演员名；查询失败时保留原名。</div>
                </div>
                <v-switch v-model="form.enable_real_actor_names" color="primary" inset hide-details aria-label="启用真实演员名" @update:model-value="onEdit" />
              </div>
            </div>
          </div>

          <div class="ra-dialog-section">
            <div class="ra-dialog-title"><v-icon color="primary" size="20" icon="mdi-image-outline" /><span>徽章与主图</span></div>
            <div class="ra-feature-grid ra-feature-single">
              <div class="ra-feature-row">
                <div class="ra-feature-copy">
                  <div class="ra-feature-label">启用徽章</div>
                  <div class="ra-feature-desc text-caption text-medium-emphasis">检测到中文字幕时，通过 MetaTube 主图接口合成徽章，并添加「中文字幕」标签。</div>
                </div>
                <v-switch v-model="form.enable_badges" color="primary" inset hide-details aria-label="启用徽章" @update:model-value="onEdit" />
              </div>
            </div>
            <div v-if="form.enable_badges" class="ra-stack-field">
              <v-text-field
                v-model="form.badge_url"
                label="徽章图片地址"
                variant="outlined"
                color="primary"
                prepend-inner-icon="mdi-card-account-details-outline"
                placeholder="zimu.png"
                hint="可填 MetaTube 内置徽章名（例如 zimu.png），或服务端能访问到的徽章图片 URL，建议使用 PNG。"
                persistent-hint
                spellcheck="false"
                autocomplete="off"
                @update:model-value="onEdit"
              />
            </div>
            <div class="ra-two-col ra-two-col-tight">
              <v-text-field
                v-model.number="form.primary_image_ratio"
                type="number"
                step="0.01"
                label="主图裁切比例"
                variant="outlined"
                color="primary"
                prepend-inner-icon="mdi-image-sync-outline"
                placeholder="-1"
                hint="负数使用服务端默认；正数按该宽高比请求主图。"
                persistent-hint
                hide-spin-buttons
                @update:model-value="onEdit"
              />
              <v-text-field
                v-model.number="form.default_image_quality"
                type="number"
                min="0"
                max="100"
                step="1"
                label="默认图片质量"
                variant="outlined"
                color="primary"
                prepend-inner-icon="mdi-image-outline"
                placeholder="90"
                hint="请求主图时使用的 JPEG 压缩质量，范围 0–100，默认 90。"
                persistent-hint
                @update:model-value="onEdit"
              />
            </div>
          </div>

          <div class="ra-dialog-section">
            <div class="ra-dialog-title"><v-icon color="primary" size="20" icon="mdi-filter-variant" /><span>提供方过滤</span></div>
            <div class="ra-feature-grid ra-feature-single">
              <div class="ra-feature-row">
                <div class="ra-feature-copy">
                  <div class="ra-feature-label">启用提供方过滤</div>
                  <div class="ra-feature-desc text-caption text-medium-emphasis">只保留白名单中的 MetaTube 提供方；列表顺序也是匹配优先级。</div>
                </div>
                <v-switch v-model="form.enable_movie_provider_filter" color="primary" inset hide-details aria-label="启用提供方过滤" @update:model-value="onEdit" />
              </div>
            </div>
            <v-text-field
              v-if="form.enable_movie_provider_filter"
              v-model="form.movie_provider_filter"
              label="提供方列表"
              variant="outlined"
              color="primary"
              prepend-inner-icon="mdi-format-list-bulleted"
              placeholder="例如：JavBus,FC2"
              hint="提供方名称不区分大小写，用英文逗号分隔，越靠前优先级越高。"
              persistent-hint
              spellcheck="false"
              autocomplete="off"
              @update:model-value="onEdit"
            />
          </div>

          <div class="ra-dialog-section">
            <div class="ra-dialog-title"><v-icon color="primary" size="20" icon="mdi-format-title" /><span>名称与标语模板</span></div>
            <div class="ra-feature-grid ra-feature-single">
              <div class="ra-feature-row">
                <div class="ra-feature-copy">
                  <div class="ra-feature-label">启用模板</div>
                  <div class="ra-feature-desc text-caption text-medium-emphasis">与原版一致：关闭时仍使用默认模板（{number} {title} / 配信開始日 {date}）；开启后使用下方自定义模板。</div>
                </div>
                <v-switch v-model="form.enable_template" color="primary" inset hide-details aria-label="启用模板" @update:model-value="onEdit" />
              </div>
            </div>
            <div class="ra-stack-field">
              <v-text-field
                v-model="form.name_template"
                label="名称模板"
                variant="outlined"
                color="primary"
                prepend-inner-icon="mdi-format-title"
                placeholder="{number} {title}"
                hide-details
                spellcheck="false"
                autocomplete="off"
                @update:model-value="onEdit"
              />
              <v-text-field
                v-model="form.tagline_template"
                label="标语模板"
                variant="outlined"
                color="primary"
                prepend-inner-icon="mdi-format-quote-close"
                placeholder="配信開始日 {date}"
                hide-details
                spellcheck="false"
                autocomplete="off"
                @update:model-value="onEdit"
              />
              <div class="ra-hint text-caption text-medium-emphasis ra-hint-tight">
                可用变量：{number} {title} {series} {maker} {label} {director} {actors} {first_actor} {date} {year} {month} {provider} {id}
              </div>
            </div>
          </div>

          <div class="ra-dialog-section">
            <div class="ra-dialog-title"><v-icon color="primary" size="20" icon="mdi-translate" /><span>翻译</span></div>
            <div class="ra-two-col ra-two-col-tight">
              <v-select
                v-model="form.translation_mode"
                :items="translationModeItems"
                label="翻译模式"
                variant="outlined"
                color="primary"
                prepend-inner-icon="mdi-translate"
                hide-details
                @update:model-value="onEdit"
              />
              <v-select
                v-model="form.translation_engine"
                :items="translationEngineItems"
                label="翻译引擎"
                variant="outlined"
                color="primary"
                prepend-inner-icon="mdi-cog-outline"
                hide-details
                @update:model-value="onEdit"
              />
            </div>
            <div class="ra-hint text-caption text-medium-emphasis ra-hint-tight">
              {{ form.translation_mode === 'disabled'
                ? '翻译已关闭，不会调用翻译引擎；下方引擎与凭据会保留，开启后生效。'
                : form.translation_engine === 'googlefree'
                  ? '使用 MetaTube 内置的 Google 免费通道，无需填写密钥。'
                  : '由 MetaTube 服务端调用所选引擎，请填写对应凭据；失败时保留原文并继续入库。' }}
            </div>
            <template v-if="form.translation_mode !== 'disabled' && form.translation_engine === 'baidu'">
              <div class="ra-two-col ra-two-col-tight ra-field-row">
                <v-text-field v-model="form.translation_baidu_app_id" label="百度翻译 App ID" variant="outlined" color="primary" hide-details autocomplete="off" spellcheck="false" @update:model-value="onEdit" />
                <v-text-field v-model="form.translation_baidu_app_key" label="百度翻译 App Key" variant="outlined" color="primary" type="password" hide-details autocomplete="new-password" spellcheck="false" @update:model-value="onEdit" />
              </div>
            </template>
            <template v-if="form.translation_mode !== 'disabled' && form.translation_engine === 'google'">
              <div class="ra-two-col ra-two-col-tight ra-field-row">
                <v-text-field v-model="form.translation_google_api_key" label="Google 翻译 API Key" variant="outlined" color="primary" type="password" hide-details autocomplete="new-password" spellcheck="false" @update:model-value="onEdit" />
                <v-text-field v-model="form.translation_google_api_url" label="Google API 地址（可选）" variant="outlined" color="primary" placeholder="留空使用服务端默认" hide-details autocomplete="off" spellcheck="false" @update:model-value="onEdit" />
              </div>
            </template>
            <template v-if="form.translation_mode !== 'disabled' && form.translation_engine === 'deepl'">
              <div class="ra-two-col ra-two-col-tight ra-field-row">
                <v-text-field v-model="form.translation_deepl_api_key" label="DeepL API Key" variant="outlined" color="primary" type="password" hide-details autocomplete="new-password" spellcheck="false" @update:model-value="onEdit" />
                <v-text-field v-model="form.translation_deepl_api_url" label="DeepL API 地址（可选）" variant="outlined" color="primary" placeholder="留空使用服务端默认" hide-details autocomplete="off" spellcheck="false" @update:model-value="onEdit" />
              </div>
            </template>
            <template v-if="form.translation_mode !== 'disabled' && form.translation_engine === 'openai'">
              <div class="ra-three-col ra-field-row">
                <v-text-field v-model="form.translation_openai_api_key" label="OpenAI API Key" variant="outlined" color="primary" type="password" hide-details autocomplete="new-password" spellcheck="false" @update:model-value="onEdit" />
                <v-text-field v-model="form.translation_openai_api_url" label="OpenAI API 地址（可选）" variant="outlined" color="primary" placeholder="留空使用服务端默认" hide-details autocomplete="off" spellcheck="false" @update:model-value="onEdit" />
                <v-text-field v-model="form.translation_openai_model" label="OpenAI 模型（可选）" variant="outlined" color="primary" placeholder="留空使用服务端默认" hide-details autocomplete="off" spellcheck="false" @update:model-value="onEdit" />
              </div>
            </template>
          </div>

          <div class="ra-dialog-section">
            <div class="ra-dialog-title"><v-icon color="primary" size="20" icon="mdi-text-box-search-outline" /><span>名称替换</span></div>
            <div class="ra-hint text-caption text-medium-emphasis">每行一条规则，格式为「原文=替换内容」，仅替换首次出现的等号；等号右侧留空表示删除匹配到的原文。</div>
            <div class="ra-feature-grid ra-feature-single">
              <div class="ra-feature-row">
                <div class="ra-feature-copy">
                  <div class="ra-feature-label">启用标题替换</div>
                  <div class="ra-feature-desc text-caption text-medium-emphasis">完成翻译后、套用模板前，对标题执行替换。</div>
                </div>
                <v-switch v-model="form.enable_title_substitution" color="primary" inset hide-details aria-label="启用标题替换" @update:model-value="onEdit" />
              </div>
            </div>
            <v-textarea
              v-if="form.enable_title_substitution"
              v-model="form.title_substitution_table"
              label="标题替换表"
              variant="outlined"
              color="primary"
              rows="3"
              auto-grow
              placeholder="原文=替换内容"
              spellcheck="false"
              hide-details
              class="mb-4"
              @update:model-value="onEdit"
            />
            <div class="ra-feature-grid ra-feature-single">
              <div class="ra-feature-row">
                <div class="ra-feature-copy">
                  <div class="ra-feature-label">启用演员替换</div>
                  <div class="ra-feature-desc text-caption text-medium-emphasis">逐名处理演员列表；替换结果为空时移除该演员。</div>
                </div>
                <v-switch v-model="form.enable_actor_substitution" color="primary" inset hide-details aria-label="启用演员替换" @update:model-value="onEdit" />
              </div>
            </div>
            <v-textarea
              v-if="form.enable_actor_substitution"
              v-model="form.actor_substitution_table"
              label="演员替换表"
              variant="outlined"
              color="primary"
              rows="3"
              auto-grow
              placeholder="原文=替换内容"
              spellcheck="false"
              hide-details
              class="mb-4"
              @update:model-value="onEdit"
            />
            <div class="ra-feature-grid ra-feature-single">
              <div class="ra-feature-row">
                <div class="ra-feature-copy">
                  <div class="ra-feature-label">启用类型替换</div>
                  <div class="ra-feature-desc text-caption text-medium-emphasis">逐项处理类型标签；替换结果为空时移除该标签。</div>
                </div>
                <v-switch v-model="form.enable_genre_substitution" color="primary" inset hide-details aria-label="启用类型替换" @update:model-value="onEdit" />
              </div>
            </div>
            <v-textarea
              v-if="form.enable_genre_substitution"
              v-model="form.genre_substitution_table"
              label="类型替换表"
              variant="outlined"
              color="primary"
              rows="3"
              auto-grow
              placeholder="原文=替换内容"
              spellcheck="false"
              hide-details
              @update:model-value="onEdit"
            />
          </div>
        </v-card-text>
        <v-divider />
        <v-card-actions class="ra-modal-actions">
          <span class="text-caption text-medium-emphasis">修改后请点击“完成”，再点击设置页底部的“保存设置”。</span>
          <v-spacer />
          <v-btn color="primary" variant="tonal" prepend-icon="mdi-check" @click="metatubeDialog = false">完成</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-dialog v-model="javdbDialog" max-width="720" scrollable>
      <v-card rounded="xl" class="ra-modal-card">
        <v-card-title class="ra-modal-head">
          <v-avatar color="primary" variant="tonal" rounded="lg" size="40">
            <v-icon icon="mdi-database-search-outline" size="22" />
          </v-avatar>
          <div class="ra-modal-heading">
            <div class="ra-modal-title">JavDB 配置</div>
              <div class="ra-modal-sub text-caption text-medium-emphasis">填写账号和密码并保存；首次登录时由系统自动获取并保存登录令牌，无需手动填写。</div>
          </div>
          <v-spacer />
          <v-btn icon variant="text" aria-label="关闭 JavDB 配置" @click="javdbDialog = false">
            <v-icon icon="mdi-close" />
          </v-btn>
        </v-card-title>
        <v-divider />
        <v-card-text class="ra-modal-body">
          <div class="ra-dialog-section">
            <div class="ra-dialog-title"><v-icon color="primary" size="20" icon="mdi-account-key-outline" /><span>登录凭据</span></div>
            <v-alert v-if="!form.javdb_enabled" type="info" variant="tonal" density="compact" class="mb-4">JavDB 当前关闭。可以先填写凭据，回到设置页打开开关后再保存。</v-alert>
            <div class="ra-stack-field ra-stack-field-tight">
              <v-text-field
                v-model="form.javdb_username"
                label="账号"
                variant="outlined"
                color="primary"
                prepend-inner-icon="mdi-account-outline"
                autocomplete="off"
                spellcheck="false"
                hide-details
                @update:model-value="onEdit"
              />
              <v-text-field
                v-model="form.javdb_password"
                label="密码"
                variant="outlined"
                color="primary"
                prepend-inner-icon="mdi-lock-outline"
                :type="reveal.javdb_password ? 'text' : 'password'"
                :append-inner-icon="reveal.javdb_password ? 'mdi-eye-off-outline' : 'mdi-eye-outline'"
                autocomplete="new-password"
                spellcheck="false"
                hide-details
                @click:append-inner="reveal.javdb_password = !reveal.javdb_password"
                @update:model-value="onEdit"
              />
              <v-text-field
                :model-value="form.javdb_token"
                label="登录令牌（系统自动生成）"
                placeholder="无需填写，使用账号和密码首次登录后自动生成"
                variant="outlined"
                color="primary"
                prepend-inner-icon="mdi-key-outline"
                :type="reveal.javdb_token ? 'text' : 'password'"
                :append-inner-icon="reveal.javdb_token ? 'mdi-eye-off-outline' : 'mdi-eye-outline'"
                autocomplete="new-password"
                spellcheck="false"
                readonly
                persistent-placeholder
                hide-details
                @click:append-inner="reveal.javdb_token = !reveal.javdb_token"
              />
            </div>
            <div class="ra-source-note text-caption text-medium-emphasis">只需填写账号和密码。登录令牌会在首次登录时自动生成并保存，无需手动填写；已有令牌会自动复用，失效后自动重新登录更新。</div>
          </div>
        </v-card-text>
        <v-divider />
        <v-card-actions class="ra-modal-actions">
          <span class="text-caption text-medium-emphasis">修改后请点击“完成”，再点击设置页底部的“保存设置”。</span>
          <v-spacer />
          <v-btn color="primary" variant="tonal" prepend-icon="mdi-check" @click="javdbDialog = false">完成</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-dialog v-model="tpdbDialog" max-width="640" scrollable>
      <v-card rounded="xl" class="ra-modal-card">
        <v-card-title class="ra-modal-head">
          <v-avatar color="primary" variant="tonal" rounded="lg" size="40">
            <v-icon icon="mdi-filmstrip-box-multiple" size="22" />
          </v-avatar>
          <div class="ra-modal-heading">
            <div class="ra-modal-title">ThePornDB 配置</div>
            <div class="ra-modal-sub text-caption text-medium-emphasis">在弹窗内修改后点击“完成”，再保存设置页。</div>
          </div>
          <v-spacer />
          <v-btn icon variant="text" aria-label="关闭 ThePornDB 配置" @click="tpdbDialog = false">
            <v-icon icon="mdi-close" />
          </v-btn>
        </v-card-title>
        <v-divider />
        <v-card-text class="ra-modal-body">
          <div class="ra-dialog-section">
            <div class="ra-dialog-title"><v-icon color="primary" size="20" icon="mdi-key-outline" /><span>访问令牌</span></div>
            <v-alert v-if="!form.tpdb_enabled" type="info" variant="tonal" density="compact" class="mb-4">ThePornDB 当前关闭。可以先填写令牌，回到设置页打开开关后再保存。</v-alert>
            <v-text-field
              v-model="form.tpdb_token"
              label="ThePornDB 访问令牌"
              variant="outlined"
              color="primary"
              prepend-inner-icon="mdi-key-outline"
              :type="reveal.tpdb ? 'text' : 'password'"
              :append-inner-icon="reveal.tpdb ? 'mdi-eye-off-outline' : 'mdi-eye-outline'"
              autocomplete="new-password"
              spellcheck="false"
              hide-details
              @click:append-inner="reveal.tpdb = !reveal.tpdb"
              @update:model-value="onEdit"
            />
            <div class="ra-source-note text-caption text-medium-emphasis">用于番号补充查找，以及欧美无番号作品按文件名查找场景。</div>
          </div>
        </v-card-text>
        <v-divider />
        <v-card-actions class="ra-modal-actions">
          <span class="text-caption text-medium-emphasis">修改后请点击“完成”，再点击设置页底部的“保存设置”。</span>
          <v-spacer />
          <v-btn color="primary" variant="tonal" prepend-icon="mdi-check" @click="tpdbDialog = false">完成</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-dialog v-model="errorDialog.show" max-width="560">
      <v-card rounded="xl" role="alertdialog" aria-modal="true">
        <v-card-title class="d-flex align-center ga-2">
          <v-icon color="error" icon="mdi-alert-circle-outline" />
          <span>{{ errorDialog.title }}</span>
        </v-card-title>
        <v-card-text>
          <ul v-if="errorDialog.lines.length > 1" class="ps-5">
            <li v-for="(item, i) in errorDialog.lines" :key="i" class="mb-1">{{ item }}</li>
          </ul>
          <div v-else>{{ errorDialog.lines[0] }}</div>
        </v-card-text>
        <v-card-actions class="justify-end">
          <v-btn color="primary" variant="flat" @click="errorDialog.show = false">知道了</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </div>
</template>

<style scoped>
.ra-settings { min-width: 0; }
.ra-sheet { padding: 24px 24px 20px; }
.ra-head { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 20px; }
.ra-head-text { display: flex; flex-direction: column; min-width: 0; }
.ra-title { font-size: 20px; font-weight: 600; line-height: 28px; }
.ra-subtitle { line-height: 18px; }
.ra-section-title { display: flex; align-items: center; gap: 8px; font-size: 16px; font-weight: 600; line-height: 24px; margin-bottom: 6px; }
.ra-hint { line-height: 20px; margin-bottom: 14px; }
.ra-hint-tight { margin-bottom: 0; }
.ra-source-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); grid-template-areas: "javdb tpdb" "metatube tpdb"; gap: 16px; margin-bottom: 24px; align-items: start; }
.ra-source-column { display: contents; }
.ra-source-card--javdb { grid-area: javdb; }
.ra-source-card--metatube { grid-area: metatube; }
.ra-source-card--tpdb { grid-area: tpdb; align-self: start; }
.ra-source-card { padding: 14px; border-color: rgba(128, 128, 128, .28); }
.ra-source-on { border-color: rgba(25, 118, 210, .55); }
.ra-source-wide { grid-column: 1 / -1; }
.ra-source-head { display: flex; align-items: center; gap: 10px; min-width: 0; flex-wrap: wrap; }
.ra-source-heading { display: flex; flex-direction: column; min-width: 0; }
.ra-source-name { font-size: 15px; font-weight: 600; line-height: 20px; }
.ra-source-sub { font-size: 12px; line-height: 17px; color: rgba(128, 128, 128, .95); }
.ra-source-switch { flex: 0 0 auto; margin: 0; }
.ra-source-body { margin-top: 12px; }
.ra-source-off { margin-top: 10px; font-size: 12px; line-height: 18px; color: rgba(128, 128, 128, .95); }
.ra-source-url { display: flex; align-items: center; gap: 6px; min-height: 32px; padding: 6px 10px; border-radius: 8px; background: rgba(128, 128, 128, .1); font-size: 13px; overflow-wrap: anywhere; }
.ra-source-note { margin-top: 8px; line-height: 17px; }
.ra-actions-row { display: flex; flex-wrap: wrap; gap: 16px; margin-bottom: 24px; }
.ra-two-col { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 16px; margin-bottom: 24px; }
.ra-two-col-tight { margin-bottom: 0; }
.ra-linkage-setting { padding: 12px 14px; border: 1px solid rgba(128, 128, 128, .28); border-radius: 12px; margin-bottom: 24px; }
.ra-linkage-setting :deep(.v-switch) { margin: 0; }
.ra-three-col { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; margin-bottom: 0; }
.ra-feature-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px 16px; margin-bottom: 16px; }
.ra-feature-grid.ra-feature-single { grid-template-columns: minmax(0, 1fr); }
.ra-feature-row { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; padding: 12px 14px; border: 1px solid rgba(128, 128, 128, .28); border-radius: 12px; min-width: 0; }
.ra-feature-copy { flex: 1 1 auto; min-width: 0; }
.ra-feature-label { font-size: 14px; font-weight: 500; line-height: 20px; }
.ra-feature-desc { line-height: 18px; margin-top: 2px; }
.ra-feature-row :deep(.v-switch) { flex: 0 0 auto; margin: 0; }
.ra-stack-field { display: flex; flex-direction: column; gap: 16px; margin-bottom: 24px; }
.ra-stack-field-tight { margin-bottom: 0; }
.ra-field-row { margin: 12px 0 0; }
.ra-binding-row { padding: 16px; }
.ra-bind-title { display: flex; align-items: center; gap: 8px; font-size: 14px; font-weight: 500; margin-bottom: 12px; }
.ra-bind-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
.ra-bind-foot { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-top: 16px; }
.ra-summary { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ra-enable { flex: 0 0 auto; }
.ra-foot { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; padding-top: 8px; }
.ra-modal-card { overflow: hidden; }
.ra-modal-head { display: flex; align-items: flex-start; gap: 12px; flex-wrap: nowrap; padding: 20px 20px 16px; }
.ra-modal-heading { min-width: 0; padding-top: 2px; }
.ra-modal-title { font-size: 18px; font-weight: 600; line-height: 24px; }
.ra-modal-sub { line-height: 18px; margin-top: 2px; }
.ra-modal-body { padding: 20px 24px 4px; }
.ra-dialog-section { padding-bottom: 20px; margin-bottom: 20px; border-bottom: 1px solid rgba(128, 128, 128, .2); }
.ra-dialog-section:last-child { margin-bottom: 0; border-bottom: 0; }
.ra-dialog-title { display: flex; align-items: center; gap: 8px; font-size: 15px; font-weight: 600; line-height: 22px; margin-bottom: 12px; }
.ra-modal-actions { padding: 12px 20px; gap: 12px; flex-wrap: wrap; }
@media (max-width: 720px) {
  .ra-sheet { padding: 20px 16px 16px; }
  .ra-two-col, .ra-three-col, .ra-bind-fields, .ra-feature-grid, .ra-source-grid { grid-template-columns: 1fr; }
  .ra-source-grid { grid-template-areas: "javdb" "metatube" "tpdb"; }
  .ra-modal-body { padding: 16px 16px 4px; }
  .ra-modal-head { padding: 16px 16px 12px; }
}
</style>
