<script setup>
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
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

const base = computed(() => `plugin/${props.pluginId || 'RaccoonAdult'}`)
const version = ref('0.2.28')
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
}
const form = reactive({
  enabled: false,
  url: '',
  token: '',
  interval: 5,
  limit: 5,
  bindings: [],
  ...featureDefaults,
})
const directories = ref([])
const pick = ref('')
const loading = ref(false)
const saving = ref(false)
const checking = ref(false)
const showToken = ref(false)
const notice = ref('')
const failures = ref([])
const checkResult = ref(null)
const loadedSnapshot = ref('')
const panelEl = ref(null)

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
  form.url = c.metatube_url || ''
  form.token = c.metatube_token || ''
  form.interval = asInt(c.scan_interval ?? 5, 5)
  form.limit = asInt(c.run_limit ?? 5, 5)
  form.bindings = rowsFrom(c.bindings)
  form.enable_ratings = Boolean(c.enable_ratings)
  form.enable_badges = Boolean(c.enable_badges)
  form.badge_url = c.badge_url || featureDefaults.badge_url
  form.enable_template = Boolean(c.enable_template)
  form.name_template = c.name_template || featureDefaults.name_template
  form.tagline_template = c.tagline_template || featureDefaults.tagline_template
  form.translation_mode = c.translation_mode || featureDefaults.translation_mode
  form.translation_engine = c.translation_engine || featureDefaults.translation_engine
  for (const key of [
    'translation_baidu_app_id', 'translation_baidu_app_key',
    'translation_google_api_key', 'translation_google_api_url',
    'translation_deepl_api_key', 'translation_deepl_api_url',
    'translation_openai_api_key', 'translation_openai_api_url',
    'translation_openai_model',
  ]) form[key] = c[key] ?? featureDefaults[key]
  directories.value = Array.isArray(c.directories) ? c.directories : []
  if (c.version) version.value = String(c.version)
  loadedSnapshot.value = signature()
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
const dirty = computed(() => loadedSnapshot.value !== '' && signature() !== loadedSnapshot.value)
const enabledBindings = computed(() => form.bindings.filter(row => row.enabled && row.name.trim() && row.download_root.trim() && row.library_root.trim()).length)
const intervalText = computed(() => {
  const n = Number(form.interval)
  if (!Number.isInteger(n) || n < 3 || n > 3600) return `${form.interval || '—'} 秒`
  if (n < 60) return `${n} 秒`
  if (n % 60 === 0) return `${n / 60} 分钟`
  return `${Math.floor(n / 60)} 分 ${n % 60} 秒`
})
const featureBadges = computed(() => {
  const active = []
  if (form.enable_ratings) active.push('评分')
  if (form.enable_badges) active.push('徽章')
  if (form.enable_template) active.push('模板')
  if (form.translation_mode !== 'disabled') active.push('翻译')
  return active
})
const summary = computed(() => `已启用 ${enabledBindings.value}/${form.bindings.length} 条 · 每 ${intervalText.value}巡检一次${featureBadges.value.length ? ' · 增强：' + featureBadges.value.join('/') : ''}`)

const translationModeItems = [
  { title: '关闭翻译', value: 'disabled' },
  { title: 'Title 仅标题', value: 'title' },
  { title: 'Summary 仅简介', value: 'summary' },
  { title: 'Title and Summary 标题和摘要', value: 'both' },
]
const translationEngineItems = [
  { title: 'Google (Free) 谷歌（免费）', value: 'googlefree' },
  { title: 'Google 谷歌', value: 'google' },
  { title: 'Baidu 百度翻译', value: 'baidu' },
  { title: 'DeepL', value: 'deepl' },
  { title: 'OpenAI', value: 'openai' },
]

function clearFeedback() {
  notice.value = ''
  failures.value = []
  checkResult.value = null
}
function onEdit() {
  clearFeedback()
}
function urlProblem(raw) {
  if (!raw) return '请填写 MetaTube 服务地址，例如 http://192.168.5.120:18080。'
  if (/[\s?#\\]/.test(raw)) return 'MetaTube 地址只填写服务根地址（http/https，可带 /v1），不要包含账号、查询参数或其他路径。'
  try {
    const parsed = new URL(raw)
    if (!['http:', 'https:'].includes(parsed.protocol) || parsed.username || parsed.password || parsed.search || parsed.hash) {
      return 'MetaTube 地址只填写服务根地址（http/https，可带 /v1），不要包含账号、查询参数或其他路径。'
    }
    const path = parsed.pathname.replace(/\/+$/, '')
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
  const x = a.replace(/\\/g, '/').replace(/\/+$/, '') || (a.startsWith('/') ? '/' : a)
  const y = b.replace(/\\/g, '/').replace(/\/+$/, '') || (b.startsWith('/') ? '/' : b)
  if (x === '/' || y === '/') return true
  return x === y || x.startsWith(y + '/') || y.startsWith(x + '/')
}
function collectProblems(requireReady) {
  const model = collectModel()
  const problems = []
  if (requireReady && !model.enabled) problems.push('插件当前未启用。')
  if (model.metatube_url) {
    const problem = urlProblem(model.metatube_url)
    if (problem) problems.push(problem)
  } else if (requireReady || model.enabled) {
    problems.push('请填写 MetaTube 服务地址。')
  }
  if (!Number.isInteger(model.scan_interval) || model.scan_interval < 3 || model.scan_interval > 3600) {
    problems.push('自动巡检间隔须为 3–3600 秒的整数。')
  }
  if (!Number.isInteger(model.run_limit) || model.run_limit < 1 || model.run_limit > 50) {
    problems.push('每轮最多处理须为 1–50 条的整数。')
  }
  model.bindings.forEach((row, index) => {
    const no = `绑定 ${index + 1}`
    if (!row.name) problems.push(`${no} 缺少名称。`)
    if (!row.download_root) problems.push(`${no} 缺少下载目录。`)
    else if (!isAbsolutePath(row.download_root)) problems.push(`${no} 的下载目录须为绝对路径。`)
    if (!row.library_root) problems.push(`${no} 缺少媒体库根目录。`)
    else if (!isAbsolutePath(row.library_root)) problems.push(`${no} 的媒体库根目录须为绝对路径。`)
    if (row.download_root && row.library_root && isAbsolutePath(row.download_root) && isAbsolutePath(row.library_root)
      && pathsOverlap(row.download_root, row.library_root)) {
      problems.push(`${no} 的下载目录与媒体库目录不能相同或相互包含。`)
    }
  })
  if (requireReady && !model.bindings.some(row => row.enabled)) {
    problems.push('至少需要一条启用的目录绑定。')
  }
  if (model.enable_badges) {
    if (!model.badge_url) problems.push('启用徽章时请填写徽章图片名称或 URL（例如 zimu.png）。')
    else if (model.badge_url.length > 2048) problems.push('徽章图片地址不能超过 2048 个字符。')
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
  return problems
}
function addBlank() {
  onEdit()
  form.bindings.push({
    id: newId(), name: '', download_root: '', library_root: '',
    media_profile: 'feiniu', enabled: true,
  })
  nextTick(() => {
    const rows = panelEl.value?.querySelectorAll('.ra-binding-row') || []
    const input = rows[rows.length - 1]?.querySelector('input')
    if (input) input.focus()
  })
}
function addFromDirectory() {
  const d = directories.value.find(item => item.key === pick.value)
  if (!d) return
  onEdit()
  form.bindings.push({
    id: newId(), name: d.name || '', download_root: d.download_path || '',
    library_root: d.library_path || '', media_profile: 'feiniu', enabled: true,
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
const profileItems = [
  { title: '飞牛影视', value: 'feiniu' },
  { title: 'Emby', value: 'emby' },
]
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
    failures.value = [...new Set(problems)]
    return
  }
  saving.value = true
  try {
    if (!props.directSave) {
      emit('save', model)
      return
    }
    const res = unwrap(await props.api.put(base.value, model))
    if (res && res.success === false) throw new Error(res.message || res.detail || 'MoviePilot 拒绝了这次保存')
    const ok = await load(true)
    if (ok) {
      notice.value = model.enabled
        ? `设置已保存。插件将每 ${intervalText.value}巡检一次。`
        : '设置已保存。插件当前处于停用状态，启用后才会开始巡检。'
      emit('saved', model)
    }
  } catch (e) {
    failures.value = ['保存失败：' + errText(e)]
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
      checkResult.value = { state: 'err', title: `发现 ${problems.length} 个需要处理的问题`, lines: [...new Set(problems)] }
      return
    }
    if (dirty.value) {
      checkResult.value = { state: 'warn', title: '表单填写完整，修改尚未保存', lines: ['请先点击「保存设置」，再检测已经生效的运行配置。'] }
      return
    }
    const raw = await props.api.get(`${base.value}/self_check`)
    // self_check 的顶层同时带有 success 和引擎快照 data；顶层才是自检结论。
    const data = (raw && raw.success !== undefined ? raw : unwrap(raw)) || {}
    const backendProblems = Array.isArray(data.problems) ? data.problems : []
    if (data.healthy && !backendProblems.length) {
      checkResult.value = {
        state: 'ok', title: '配置检测通过',
        lines: [`已保存的配置可以巡检 · v${data.version || version.value} · 每 ${intervalText.value}巡检一次`],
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
  emit('layout', { maxWidth: '48rem' })
  load()
})
</script>

<template>
  <div ref="panelEl" class="ra-settings">
    <v-sheet color="transparent" class="ra-sheet">
      <v-progress-linear v-if="loading" color="primary" indeterminate rounded class="mb-4" />

      <div class="ra-head">
        <v-avatar color="primary" variant="tonal" rounded="lg" size="40">
          <v-icon icon="mdi-movie-open-cog" size="22" />
        </v-avatar>
        <div class="ra-head-text">
          <div class="ra-title">浣熊成人刮削</div>
          <div class="ra-subtitle text-caption text-medium-emphasis">MetaTube 聚合源 · v{{ version }}</div>
        </div>
        <v-spacer />
        <v-switch
          v-model="form.enabled"
          color="primary"
          inset
          hide-details
          label="启用"
          class="ra-enable"
          @update:model-value="onEdit"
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
          :type="showToken ? 'text' : 'password'"
          :append-inner-icon="showToken ? 'mdi-eye-off-outline' : 'mdi-eye-outline'"
          placeholder="服务端无鉴权时可留空"
          hide-details
          autocomplete="new-password"
          spellcheck="false"
          @click:append-inner="showToken = !showToken"
          @update:model-value="onEdit"
        />
      </div>

      <div class="ra-section-title">
        <v-icon color="primary" size="20" icon="mdi-tune-variant" />
        <span>MetaTube 增强</span>
      </div>
      <div class="ra-hint text-body-2 text-medium-emphasis">按需启用 MetaTube 的评分、中文字幕徽章、模板和翻译能力；关闭时保持原有刮削行为。</div>

      <div class="ra-feature-grid">
        <div class="ra-feature-row">
          <div class="ra-feature-copy">
            <div class="ra-feature-label">启用评分 <span class="ra-feature-en">Enable ratings</span></div>
            <div class="ra-feature-desc text-caption text-medium-emphasis">将 MetaTube 社区评分换算为 0–10 写入 NFO，来源标记为 metatube。</div>
          </div>
          <v-switch
            v-model="form.enable_ratings"
            color="primary"
            inset
            hide-details
            aria-label="启用评分"
            @update:model-value="onEdit"
          />
        </div>
        <div class="ra-feature-row">
          <div class="ra-feature-copy">
            <div class="ra-feature-label">启用徽章 <span class="ra-feature-en">Enable badges</span></div>
            <div class="ra-feature-desc text-caption text-medium-emphasis">检测到中文字幕时，通过 MetaTube 主图接口把徽章合成到海报，并添加「中文字幕」标签。</div>
          </div>
          <v-switch
            v-model="form.enable_badges"
            color="primary"
            inset
            hide-details
            aria-label="启用徽章"
            @update:model-value="onEdit"
          />
        </div>
      </div>

      <div v-if="form.enable_badges" class="ra-stack-field">
        <v-text-field
          v-model="form.badge_url"
          label="徽章图片（Badge url）"
          variant="outlined"
          color="primary"
          prepend-inner-icon="mdi-badge-account-horizontal-outline"
          placeholder="zimu.png"
          hint="MetaTube 内置徽章名（如 zimu.png），或服务端可访问的徽章图片地址"
          persistent-hint
          spellcheck="false"
          autocomplete="off"
          @update:model-value="onEdit"
        />
      </div>

      <div class="ra-feature-grid ra-feature-single">
        <div class="ra-feature-row">
          <div class="ra-feature-copy">
            <div class="ra-feature-label">启用模板 <span class="ra-feature-en">Enable template</span></div>
            <div class="ra-feature-desc text-caption text-medium-emphasis">开启后按模板生成作品标题与标语；关闭时保留 MetaTube 原始标题，不写入标语。</div>
          </div>
          <v-switch
            v-model="form.enable_template"
            color="primary"
            inset
            hide-details
            aria-label="启用模板"
            @update:model-value="onEdit"
          />
        </div>
      </div>

      <div v-if="form.enable_template" class="ra-stack-field">
        <v-text-field
          v-model="form.name_template"
          label="名称模板（Name template）"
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
          label="标语模板（Tagline template）"
          variant="outlined"
          color="primary"
          prepend-inner-icon="mdi-format-quote-open-outline"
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

      <div class="ra-stack-field ra-translation-block">
        <div class="ra-two-col ra-two-col-tight">
          <v-select
            v-model="form.translation_mode"
            :items="translationModeItems"
            label="翻译模式（Translation mode）"
            variant="outlined"
            color="primary"
            prepend-inner-icon="mdi-translate"
            hide-details
            @update:model-value="onEdit"
          />
          <v-select
            v-if="form.translation_mode !== 'disabled'"
            v-model="form.translation_engine"
            :items="translationEngineItems"
            label="翻译引擎（Translation engine）"
            variant="outlined"
            color="primary"
            prepend-inner-icon="mdi-cog-transfer-outline"
            hide-details
            @update:model-value="onEdit"
          />
        </div>
        <div v-if="form.translation_mode !== 'disabled'" class="ra-hint text-caption text-medium-emphasis ra-hint-tight">
          {{ form.translation_engine === 'googlefree'
            ? '使用 MetaTube 内置的 Google 免费翻译通道，无需填写密钥。'
            : '翻译由 MetaTube 服务端调用所选引擎完成；请填写对应引擎的凭据。' }}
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
          <div class="ra-two-col ra-two-col-tight ra-field-row">
            <v-text-field v-model="form.translation_openai_api_key" label="OpenAI API Key" variant="outlined" color="primary" type="password" hide-details autocomplete="new-password" spellcheck="false" @update:model-value="onEdit" />
            <v-text-field v-model="form.translation_openai_api_url" label="OpenAI API 地址（可选）" variant="outlined" color="primary" placeholder="留空使用服务端默认" hide-details autocomplete="off" spellcheck="false" @update:model-value="onEdit" />
            <v-text-field v-model="form.translation_openai_model" label="OpenAI 模型（可选）" variant="outlined" color="primary" placeholder="留空使用服务端默认" hide-details autocomplete="off" spellcheck="false" @update:model-value="onEdit" />
          </div>
        </template>
      </div>

      <div class="ra-section-title">
        <v-icon color="primary" size="20" icon="mdi-folder-link-outline" />
        <span>目录绑定</span>
      </div>
      <div class="ra-hint text-body-2 text-medium-emphasis">下载目录只读，硬链接进入媒体库；两目录不能相同或相互包含。</div>

      <v-select
        v-if="directories.length"
        v-model="pick"
        :items="directoryItems"
        item-title="title"
        item-value="value"
        label="从 MoviePilot 已配置目录选择"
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
          :disabled="!pick"
          @click="addFromDirectory"
        >添加此目录</v-btn>
        <v-btn variant="outlined" prepend-icon="mdi-plus" @click="addBlank">手动添加绑定</v-btn>
      </div>

      <v-alert v-if="!form.bindings.length" type="info" variant="tonal" class="mb-4">
        还没有目录绑定，可从上方选择目录或手动添加。
      </v-alert>

      <v-card v-for="(row, index) in form.bindings" :key="row.id" variant="outlined" rounded="lg" class="ra-binding-row mb-5">
        <div class="ra-bind-fields">
          <v-text-field v-model="row.name" label="名称" variant="outlined" color="primary" placeholder="例如：成人无码" hide-details @update:model-value="onEdit" />
          <v-select v-model="row.media_profile" :items="profileItems" label="输出方案" variant="outlined" color="primary" hide-details @update:model-value="onEdit" />
          <v-text-field v-model="row.download_root" label="下载目录（只读）" variant="outlined" color="primary" prepend-inner-icon="mdi-download-outline" placeholder="下载目录绝对路径" spellcheck="false" hide-details @update:model-value="onEdit" />
          <v-text-field v-model="row.library_root" label="媒体库根目录" variant="outlined" color="primary" prepend-inner-icon="mdi-library-outline" placeholder="媒体库根目录绝对路径" spellcheck="false" hide-details @update:model-value="onEdit" />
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
          min="3"
          max="3600"
          step="1"
          label="巡检间隔（秒）"
          variant="outlined"
          color="primary"
          hide-details
          @update:model-value="onEdit"
        />
        <v-text-field
          v-model.number="form.limit"
          type="number"
          min="1"
          max="50"
          step="1"
          label="每轮最多（条）"
          variant="outlined"
          color="primary"
          hide-details
          @update:model-value="onEdit"
        />
      </div>

      <div class="ra-foot">
        <span class="ra-summary text-body-2 text-medium-emphasis">{{ loading ? '正在读取配置…' : summary }}</span>
        <v-spacer />
        <v-btn variant="tonal" prepend-icon="mdi-shield-check" :loading="checking" :disabled="checking || loading" @click="runCheck">检测配置</v-btn>
        <v-btn color="primary" prepend-icon="mdi-content-save" :loading="saving" :disabled="saving || loading" @click="save">保存设置</v-btn>
      </div>
    </v-sheet>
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
.ra-actions-row { display: flex; flex-wrap: wrap; gap: 16px; margin-bottom: 24px; }
.ra-two-col { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 16px; margin-bottom: 24px; }
.ra-two-col-tight { margin-bottom: 0; }
.ra-feature-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px 16px; margin-bottom: 16px; }
.ra-feature-grid.ra-feature-single { grid-template-columns: minmax(0, 1fr); }
.ra-feature-row { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; padding: 12px 14px; border: 1px solid rgba(128, 128, 128, .28); border-radius: 12px; min-width: 0; }
.ra-feature-copy { flex: 1 1 auto; min-width: 0; }
.ra-feature-label { font-size: 14px; font-weight: 500; line-height: 20px; }
.ra-feature-en { margin-left: 4px; font-size: 12px; font-weight: 400; opacity: .6; }
.ra-feature-desc { line-height: 18px; margin-top: 2px; }
.ra-feature-row :deep(.v-switch) { flex: 0 0 auto; margin: 0; }
.ra-stack-field { display: flex; flex-direction: column; gap: 16px; margin-bottom: 24px; }
.ra-field-row { margin-bottom: 0; }
.ra-translation-block { gap: 12px; }
.ra-binding-row { padding: 16px; }
.ra-bind-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
.ra-bind-foot { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-top: 16px; }
.ra-summary { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ra-enable { flex: 0 0 auto; }
.ra-foot { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; padding-top: 8px; }
@media (max-width: 600px) {
  .ra-sheet { padding: 20px 16px 16px; }
  .ra-two-col, .ra-bind-fields, .ra-feature-grid { grid-template-columns: 1fr; }
}
</style>
