<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
// Vuetify 控件由宿主全局注册（MoviePilot-Frontend createVuetify components），
// 模板直接使用 <v-*> 标签，不再在插件内打包第二份 Vuetify（开发指南 8.2/8.3）。

const props = defineProps({
  api: { type: Object, default: () => ({}) },
  pluginId: { type: String, default: 'RaccoonAdult' },
  compact: { type: Boolean, default: false },
})

const base = computed(() => `plugin/${props.pluginId || 'RaccoonAdult'}`)
const status = ref(null)
const loading = ref(true)
const loadError = ref('')
const action = ref('')
const filter = ref('all')
const keyword = ref('')
const page = ref(1)
const pageSize = ref(20)
const pageSizes = [20, 50, 100, 150, 200]
const toast = reactive({ show: false, text: '', color: 'success' })

const deleteOpen = ref(false)
const deleteTarget = ref(null)
const deleteSource = ref(false)
const deleteDestination = ref(false)
const deleteSubmitting = ref(false)
const deleteSubmitLabel = computed(() => {
  if (deleteSource.value && deleteDestination.value) return '删除记录和文件'
  if (deleteSource.value) return '删除记录和源文件'
  if (deleteDestination.value) return '删除记录和媒体库文件'
  return '仅删除记录'
})

const matchOpen = ref(false)
const matchTarget = ref(null)
const matchTab = ref('code')
const matchCode = ref('')
const matchQuery = ref('')
const candidates = ref([])
const searching = ref(false)
const searchAttempted = ref(false)
const searchHint = ref('')
// 按番号与候选搜索是两个独立表单，错误只能显示在产生它的页签里。
const codeError = ref('')
const searchError = ref('')
const activeMatchError = computed(() => matchTab.value === 'search' ? searchError.value : codeError.value)
const matchSubmitting = ref(false)
let searchSeq = 0
let submitSeq = 0

const STATUS = {
  done: { label: '成功', color: 'success', icon: 'mdi-check-circle-outline' },
  failed: { label: '失败', color: 'error', icon: 'mdi-alert-circle-outline' },
  pending: { label: '待处理', color: 'info', icon: 'mdi-clock-outline' },
  unsupported: { label: '无法识别', color: 'warning', icon: 'mdi-help-circle-outline' },
}
const FILTERS = [
  { value: 'all', label: '全部', icon: 'mdi-view-list-outline' },
  { value: 'done', label: '成功', icon: 'mdi-check-circle-outline' },
  { value: 'failed', label: '失败', icon: 'mdi-alert-circle-outline' },
  { value: 'pending', label: '待处理', icon: 'mdi-clock-outline' },
  { value: 'unsupported', label: '无法识别', icon: 'mdi-help-circle-outline' },
]

function unwrap(response) {
  if (response && response.success !== undefined && response.data !== undefined) return response.data
  return response?.data ?? response
}
function errorText(e) {
  const d = e?.response?.data || {}
  return typeof (d.detail || d.message) === 'string' ? (d.detail || d.message) : (e?.message || '请求失败')
}
function statusInfo(item) {
  return STATUS[item?.status] || { label: item?.status || '未知', color: 'grey', icon: 'mdi-help-circle-outline' }
}
function notify(text, color = 'success') {
  toast.text = text
  toast.color = color
  toast.show = true
}
function formatTime(ts) {
  const n = Number(ts)
  if (!Number.isFinite(n) || n <= 0) return '—'
  const date = new Date(n * 1000)
  const diff = Math.max(0, Date.now() - date.getTime())
  const minutes = Math.floor(diff / 60000)
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes} 分钟前`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} 小时前`
  const days = Math.floor(hours / 24)
  if (days === 1) return '昨天'
  if (days < 7) return `${days} 天前`
  return date.toLocaleDateString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false })
}
function fullTime(ts) {
  const n = Number(ts)
  if (!Number.isFinite(n) || n <= 0) return ''
  return new Date(n * 1000).toLocaleString('zh-CN', { hour12: false })
}
function names(value) {
  return (Array.isArray(value) ? value : []).map(x => String(x)).filter(Boolean).join('、')
}

const items = computed(() => Array.isArray(status.value?.items) ? status.value.items : [])
const bindings = computed(() => Array.isArray(status.value?.bindings) ? status.value.bindings : [])
const counts = computed(() => status.value?.counts || {})
const running = computed(() => Boolean(status.value?.running))
const enabled = computed(() => Boolean(status.value?.enabled))
const problems = computed(() => Array.isArray(status.value?.problems) ? status.value.problems : [])
const intervalText = computed(() => {
  const n = Number(status.value?.scan_interval || 5)
  if (n >= 60 && n % 60 === 0) return `${n / 60} 分钟`
  return `${n} 秒`
})
const filtered = computed(() => {
  const q = keyword.value.trim().toLowerCase()
  return items.value.filter(item => {
    if (filter.value !== 'all' && item.status !== filter.value) return false
    if (!q) return true
    return [item.name, item.code, item.title, item.binding_name, item.reason]
      .some(value => String(value || '').toLowerCase().includes(q))
  })
})
const pageCount = computed(() => Math.max(1, Math.ceil(filtered.value.length / pageSize.value)))
const paged = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return filtered.value.slice(start, start + pageSize.value)
})
const rangeText = computed(() => {
  if (!filtered.value.length) return '共 0 条记录'
  const start = (page.value - 1) * pageSize.value + 1
  const end = Math.min(page.value * pageSize.value, filtered.value.length)
  return `显示 ${start}–${end} / 共 ${filtered.value.length} 条`
})
const lastRunText = computed(() => {
  const run = status.value?.last_run || {}
  if (!run.finished_at) return '尚无巡检记录'
  return `上次巡检 ${formatTime(run.finished_at)}：扫描 ${run.scanned || 0} 条，处理 ${run.processed || 0} 条，`
    + `成功 ${run.done || 0}，失败 ${run.failed || 0}`
})

watch([filtered, pageSize], () => {
  if (page.value > pageCount.value) page.value = pageCount.value
  if (page.value < 1) page.value = 1
})

function filterCount(value) {
  return value === 'all' ? items.value.length : Number(counts.value[value] || 0)
}
function onFilter(value) {
  filter.value = value
  page.value = 1
}
function bindingFor(item) {
  return bindings.value.find(row => row.id === item?.binding_id) || null
}
function displayTitle(item) {
  return item?.title || item?.name || '未命名种子'
}
function subtitle(item) {
  const bits = [item?.code || '待识别']
  if (item?.binding_name) bits.push(item.binding_name)
  if (item?.attempts) bits.push(`第 ${item.attempts} 次`)
  return bits.join(' · ')
}
function sourcePath(item) {
  const root = String(bindingFor(item)?.download_root || '').replace(/\/+$/, '')
  if (root && item?.name) return `${root}/${item.name}`
  return item?.name || item?.key || ''
}
function hasError(item) {
  return ['failed', 'unsupported'].includes(item?.status)
}
function destinationText(item) {
  const row = bindingFor(item)
  if (hasError(item)) {
    const stage = item?.stage ? `${item.stage}：` : ''
    return `${stage}${item?.reason || '处理失败'}`
  }
  if (item?.lib_dir) return item.lib_dir
  if (row?.library_root) return row.library_root
  return item?.status === 'pending' ? '等待处理' : '媒体库路径'
}
function isRetryable(item) {
  return ['failed', 'unsupported'].includes(item?.status)
}

async function load(silent = false) {
  if (!silent) loading.value = true
  try {
    const data = unwrap(await props.api.get(`${base.value}/status`))
    if (!data || typeof data !== 'object') throw new Error('后端未返回状态')
    status.value = data
    loadError.value = ''
  } catch (e) {
    loadError.value = '读取刮削状态失败：' + errorText(e)
  } finally {
    if (!silent) loading.value = false
  }
}
async function post(path, payload = {}) {
  return unwrap(await props.api.post(`${base.value}${path}`, payload))
}
async function runNow() {
  if (action.value) return
  action.value = 'run'
  try {
    const res = await post('/run', { limit: status.value?.run_limit })
    if (res?.started) notify(res.message || '已开始巡检')
    else notify(res?.message || '无法开始巡检', 'error')
    await load(true)
  } catch (e) {
    notify('开始巡检失败：' + errorText(e), 'error')
  } finally {
    action.value = ''
  }
}
async function stopNow() {
  if (action.value) return
  action.value = 'stop'
  try {
    const res = await post('/stop')
    notify(res?.message || '已请求停止')
    setTimeout(() => load(true), 600)
  } catch (e) {
    notify('停止失败：' + errorText(e), 'error')
  } finally {
    action.value = ''
  }
}
async function retryRow(item) {
  if (!item || !isRetryable(item) || action.value) return
  action.value = 'retry'
  try {
    const res = await post('/retry', { keys: [item.key] })
    notify(res?.started ? (res.message || '已加入重试') : (res?.message || '重试请求已提交'),
      res?.started ? 'success' : 'warning')
    await load(true)
  } catch (e) {
    notify('重试失败：' + errorText(e), 'error')
  } finally {
    action.value = ''
  }
}

function askDelete(item) {
  if (!item || action.value || deleteSubmitting.value) return
  deleteTarget.value = item
  deleteSource.value = false
  deleteDestination.value = false
  deleteOpen.value = true
}
async function confirmDelete() {
  if (!deleteTarget.value || deleteSubmitting.value) return
  deleteSubmitting.value = true
  try {
    const result = unwrap(await props.api.delete(`${base.value}/items`, {
      data: {
        key: deleteTarget.value.key,
        delete_source: deleteSource.value,
        delete_destination: deleteDestination.value,
      },
      feedback: 'silent',
    }))
    if (!result?.success) {
      notify(result?.message || '删除失败', 'error')
      await load(true)
      return
    }
    deleteOpen.value = false
    deleteTarget.value = null
    notify(result.message || '已删除刮削记录')
    await load(true)
  } catch (e) {
    notify('删除失败：' + errorText(e), 'error')
  } finally {
    deleteSubmitting.value = false
  }
}

function openMatch(item, tab) {
  if (!item) return
  // 让上一次弹窗里仍在途的请求失效，避免迟到错误串到新表单。
  searchSeq += 1
  submitSeq += 1
  matchTarget.value = item
  matchTab.value = tab
  matchCode.value = item.code || ''
  matchQuery.value = item.code || item.name || ''
  candidates.value = []
  searchAttempted.value = false
  searchHint.value = ''
  codeError.value = ''
  searchError.value = ''
  searching.value = false
  matchOpen.value = true
  if (tab === 'search') nextTick(() => runSearch())
}
function onMatchTabChange(tab) {
  if (tab === 'search' && matchOpen.value && !searching.value && !searchAttempted.value) {
    nextTick(() => runSearch())
  }
}
async function runSearch() {
  const seq = ++searchSeq
  const q = matchQuery.value.trim()
  searchError.value = ''
  searchHint.value = ''
  if (q.length < 2) {
    searchError.value = '请至少输入 2 个字符的番号或标题'
    candidates.value = []
    searching.value = false
    return
  }
  searching.value = true
  try {
    const res = unwrap(await props.api.post(`${base.value}/search`, { query: q }))
    if (seq !== searchSeq || !matchOpen.value) return
    candidates.value = Array.isArray(res?.items) ? res.items : []
    searchAttempted.value = true
    if (!res?.success) {
      searchError.value = res?.message || '搜索失败'
      candidates.value = []
    } else if (!candidates.value.length) {
      searchHint.value = res.message || '没有找到候选结果，可更换关键词或改用番号重试'
    }
  } catch (e) {
    if (seq !== searchSeq || !matchOpen.value) return
    searchError.value = '搜索失败：' + errorText(e)
    candidates.value = []
  } finally {
    if (seq === searchSeq) searching.value = false
  }
}
async function submitMatch(extra) {
  if (matchSubmitting.value || !matchTarget.value) return
  const tab = matchTab.value === 'search' ? 'search' : 'code'
  const seq = ++submitSeq
  const fail = message => {
    if (tab === 'search') searchError.value = message
    else codeError.value = message
  }
  matchSubmitting.value = true
  if (tab === 'search') searchError.value = ''
  else codeError.value = ''
  try {
    const payload = { key: matchTarget.value.key, ...extra }
    const res = unwrap(await post('/manual_match', payload))
    if (seq !== submitSeq || !matchOpen.value) return
    if (!res?.started) {
      fail(res?.message || '无法开始这次匹配')
      return
    }
    matchOpen.value = false
    notify(res.message || '已提交手动匹配')
    setTimeout(() => load(true), 500)
    setTimeout(() => load(true), 1800)
  } catch (e) {
    if (seq === submitSeq && matchOpen.value) fail('提交失败：' + errorText(e))
  } finally {
    if (seq === submitSeq) matchSubmitting.value = false
  }
}
function submitCode() {
  const code = matchCode.value.trim()
  if (!code) {
    codeError.value = '请输入要重新匹配的番号'
    return
  }
  return submitMatch({ code })
}
function chooseCandidate(candidate) {
  const code = String(candidate.number || candidate.movie_id || '').trim()
  if (!code) {
    searchError.value = '该候选没有可用于入库的番号'
    return
  }
  return submitMatch({ code, provider: candidate.provider, movie_id: candidate.movie_id })
}

let pollTimer = null
onMounted(() => {
  load()
  pollTimer = setInterval(() => {
    if (!document.hidden && !matchOpen.value) load(true)
  }, 3000)
})
onBeforeUnmount(() => {
  if (pollTimer) clearInterval(pollTimer)
})
</script>

<template>
  <section class="ra-page transfer-history-desktop-page" :class="{ 'ra-page--compact': compact }">
    <header class="transfer-history-desktop-toolbar ra-toolbar">
      <div class="min-w-0 flex-1">
        <h2 class="ms-1 truncate text-2xl font-bold leading-7 text-high-emphasis sm:overflow-visible sm:text-3xl sm:leading-9 md:mb-0">
          <span class="text-moviepilot">浣熊刮削</span>
        </h2>
        <div class="ra-count-line">
          <v-chip size="small" variant="tonal" class="ra-count-chip" :title="lastRunText">
            共 {{ items.length }} 条记录<template v-if="status"> · 成功 {{ Number(counts.done || 0) }} · 失败 {{ Number(counts.failed || 0) }} · 无法识别 {{ Number(counts.unsupported || 0) }}</template>
          </v-chip>
          <span v-if="status" class="ra-run-note">MetaTube 自动巡检 · 每 {{ intervalText }}一次 · 每轮最多 {{ status.run_limit || 5 }} 条</span>
        </div>
      </div>
      <div class="transfer-history-desktop-tools ra-tools">
        <v-text-field
          v-model="keyword"
          class="transfer-history-desktop-search ra-search"
          placeholder="搜索番号、标题或种子"
          variant="solo"
          flat
          rounded="pill"
          density="compact"
          hide-details
          clearable
          prepend-inner-icon="mdi-magnify"
          aria-label="搜索刮削记录"
        />
        <v-btn
          v-if="running"
          icon="mdi-stop"
          variant="tonal"
          color="error"
          :loading="action === 'stop'"
          :disabled="Boolean(action) && action !== 'stop'"
          title="停止当前巡检"
          aria-label="停止当前巡检"
          @click="stopNow"
        />
        <v-btn
          icon="mdi-play"
          variant="tonal"
          color="primary"
          :loading="action === 'run'"
          :disabled="running || !enabled || Boolean(action)"
          title="立即巡检一次"
          aria-label="立即巡检一次"
          @click="runNow"
        />
        <v-btn
          icon="mdi-refresh"
          variant="tonal"
          :loading="loading && Boolean(status)"
          :disabled="Boolean(action)"
          title="刷新刮削记录"
          aria-label="刷新刮削记录"
          @click="load()"
        />
      </div>
    </header>

    <div class="ra-filter-row" role="group" aria-label="按刮削状态筛选">
      <v-chip
        v-for="f in FILTERS"
        :key="f.value"
        :color="filter === f.value ? (f.value === 'all' ? 'primary' : STATUS[f.value]?.color) : undefined"
        :variant="filter === f.value ? 'flat' : 'tonal'"
        :prepend-icon="f.icon"
        size="small"
        @click="onFilter(f.value)"
      >{{ f.label }} {{ filterCount(f.value) }}</v-chip>
      <span class="ra-filter-hint">{{ running ? '正在巡检，记录会自动刷新…' : lastRunText }}</span>
    </div>

    <v-progress-linear v-if="running" indeterminate color="primary" rounded />
    <v-alert v-if="loadError" type="error" variant="tonal" density="compact" closable @click:close="loadError = ''">{{ loadError }}</v-alert>
    <v-alert v-if="status && !enabled" type="warning" variant="tonal" density="compact">
      插件尚未启用。请到卡片右上角「更多 → 设置」中启用并保存，自动巡检才会开始。
    </v-alert>
    <v-alert v-else-if="status && problems.length" type="warning" variant="tonal" density="compact">
      <div class="font-weight-medium">当前配置有 {{ problems.length }} 项需要处理</div>
      <div v-for="(p, i) in problems" :key="i" class="text-caption">{{ p }}</div>
    </v-alert>

    <v-table v-if="!status && loading" class="ra-history-table ra-history-table--loading">
      <div class="ra-loading"><v-progress-circular indeterminate color="primary" size="34" /><span>正在读取刮削记录…</span></div>
    </v-table>
    <div v-else-if="!filtered.length" class="ra-empty transfer-history-desktop-empty">
      <v-icon size="48" icon="mdi-movie-open-outline" />
      <div class="ra-empty-title">{{ items.length ? '没有符合筛选条件的记录' : '还没有刮削记录' }}</div>
      <div class="ra-empty-text">{{ items.length ? '换一个状态或关键词试试。' : '自动巡检开始后，扫描过的种子、成功与失败结果都会显示在这里。' }}</div>
      <v-btn v-if="items.length" variant="tonal" size="small" @click="keyword = ''; onFilter('all')">清除筛选</v-btn>
    </div>
    <v-table v-else class="ra-history-table transfer-history-desktop-virtual">
      <tbody>
        <tr v-for="item in paged" :key="item.key" class="transfer-history-desktop-record-row">
          <td>
            <article class="transfer-history-desktop-record ra-record" :class="`ra-record--${item.status || 'pending'}`">
              <div class="ra-row-state" :title="statusInfo(item).label">
                <v-icon :icon="statusInfo(item).icon" :color="statusInfo(item).color" size="20" />
              </div>
              <div class="transfer-history-desktop-media-cell">
                <div class="transfer-history-desktop-poster-frame rounded-md" aria-hidden="true">
                  <div class="transfer-history-desktop-poster-placeholder ra-poster-placeholder">
                    <v-icon icon="mdi-filmstrip-box-multiple" size="22" />
                  </div>
                </div>
                <div class="transfer-history-desktop-record__identity">
                  <strong :title="displayTitle(item)">{{ displayTitle(item) }}</strong>
                  <small :title="subtitle(item)">{{ subtitle(item) }}</small>
                </div>
              </div>
              <div class="transfer-history-desktop-record__paths">
                <div
                  class="transfer-history-desktop-record__path transfer-history-path--source"
                  :class="{ 'transfer-history-path--linked': item.status === 'done' }"
                  :title="sourcePath(item)"
                >
                  <span class="transfer-history-path-node" aria-hidden="true"></span>
                  <span class="transfer-history-path-storage">{{ item.binding_name || '下载' }}</span>
                  <span class="transfer-history-desktop-record__path-text ra-path-text">{{ sourcePath(item) }}</span>
                </div>
                <div
                  class="transfer-history-desktop-record__path"
                  :class="hasError(item) ? 'ra-path-error' : 'transfer-history-path--destination'"
                  :title="destinationText(item)"
                >
                  <span class="transfer-history-path-node" aria-hidden="true"></span>
                  <span class="transfer-history-path-storage">{{ hasError(item) ? '原因' : '媒体库' }}</span>
                  <span class="transfer-history-desktop-record__path-text ra-path-text">{{ destinationText(item) }}</span>
                </div>
              </div>
              <div class="transfer-history-desktop-record__facts">
                <div class="transfer-history-desktop-record__status ra-record-statusline">
                  <v-chip :color="statusInfo(item).color" size="small" variant="tonal">{{ statusInfo(item).label }}</v-chip>
                  <v-btn
                    v-if="isRetryable(item)"
                    icon="mdi-refresh"
                    size="x-small"
                    variant="text"
                    color="warning"
                    :disabled="Boolean(action) || deleteSubmitting"
                    :aria-label="`${displayTitle(item)} 重置失败状态并重试`"
                    title="重置失败状态并重试"
                    @click="retryRow(item)"
                  />
                </div>
                <div class="ra-record-actions">
                  <v-btn
                    size="small"
                    variant="tonal"
                    color="primary"
                    prepend-icon="mdi-barcode-scan"
                    :disabled="Boolean(action) || deleteSubmitting"
                    :title="`${displayTitle(item)} 按番号重新匹配`"
                    @click="openMatch(item, 'code')"
                  >按番号重新匹配</v-btn>
                  <v-btn
                    size="small"
                    variant="tonal"
                    color="primary"
                    prepend-icon="mdi-movie-search-outline"
                    :disabled="Boolean(action) || deleteSubmitting"
                    :title="`${displayTitle(item)} 搜索后手动匹配`"
                    @click="openMatch(item, 'search')"
                  >搜索后手动匹配</v-btn>
                  <v-btn
                    icon="mdi-delete-outline"
                    size="small"
                    variant="text"
                    color="error"
                    :disabled="Boolean(action) || deleteSubmitting || running"
                    :title="running ? '正在巡检，完成后再删除' : '删除刮削记录'"
                    :aria-label="`删除 ${displayTitle(item)} 的刮削记录`"
                    @click="askDelete(item)"
                  />
                </div>
                <div class="transfer-history-desktop-record__metadata num">
                  <v-chip v-if="item.stage" size="x-small" variant="tonal">{{ item.stage }}</v-chip>
                  <span v-if="item.code">{{ item.code }}</span>
                  <time :datetime="fullTime(item.updated_at)" :title="fullTime(item.updated_at)">{{ formatTime(item.updated_at) }}</time>
                </div>
              </div>
            </article>
          </td>
        </tr>
      </tbody>
    </v-table>

    <footer v-if="status && filtered.length" class="ra-pagination">
      <v-select
        v-model="pageSize"
        :items="pageSizes"
        class="ra-page-size"
        variant="solo"
        flat
        rounded="pill"
        density="compact"
        hide-details
        aria-label="每页显示条数"
      />
      <span class="ra-pagination-summary">{{ rangeText }}</span>
      <v-spacer />
      <v-pagination
        v-model="page"
        :length="pageCount"
        :total-visible="5"
        density="compact"
        color="primary"
        size="small"
      />
    </footer>

    <v-dialog v-model="matchOpen" max-width="720" scrollable>
      <v-card v-if="matchTarget" rounded="lg">
        <v-card-item>
          <template #prepend>
            <v-avatar color="primary" variant="tonal" rounded="lg" size="44">
              <v-icon icon="mdi-movie-open-cog" size="26" />
            </v-avatar>
          </template>
          <v-card-title class="text-subtitle-1 font-weight-bold">重新匹配刮削结果</v-card-title>
          <v-card-subtitle class="text-truncate">{{ matchTarget.name }} · {{ matchTarget.code || '待识别' }}</v-card-subtitle>
        </v-card-item>
        <v-tabs v-model="matchTab" color="primary" density="comfortable" @update:model-value="onMatchTabChange">
          <v-tab value="code" prepend-icon="mdi-barcode">按番号重新匹配</v-tab>
          <v-tab value="search" prepend-icon="mdi-movie-search">搜索候选影片</v-tab>
        </v-tabs>
        <v-divider />
        <v-card-text>
          <v-alert v-if="activeMatchError" type="error" variant="tonal" density="compact" class="mb-4">{{ activeMatchError }}</v-alert>
          <v-window v-model="matchTab">
            <v-window-item value="code">
              <v-text-field
                v-model="matchCode"
                @update:model-value="codeError = ''"
                label="标准番号"
                variant="outlined"
                prepend-inner-icon="mdi-barcode"
                placeholder="例如 ABC-123 或 FC2-PPV-1234567"
                hint="按番号在 MetaTube 中重新获取标题、演员、标签、NFO 和封面"
                persistent-hint
                autofocus
                @keyup.enter="submitCode"
              />
            </v-window-item>
            <v-window-item value="search">
              <div class="d-flex flex-wrap ga-2 align-start">
                <v-text-field
                  v-model="matchQuery"
                  @update:model-value="searchError = ''"
                  class="flex-grow-1"
                  label="搜索番号或标题"
                  variant="outlined"
                  prepend-inner-icon="mdi-magnify"
                  hide-details
                  @keyup.enter="runSearch"
                />
                <v-btn color="primary" variant="tonal" height="56" :loading="searching" prepend-icon="mdi-magnify" @click="runSearch">搜索</v-btn>
              </div>
              <div class="text-caption text-medium-emphasis mt-2 mb-3">先搜索 MetaTube 候选，再选择一条作为这个种子的刮削结果。</div>
              <div v-if="searching" class="text-center py-6">
                <v-progress-circular indeterminate color="primary" size="32" />
                <div class="text-caption mt-2">正在搜索 MetaTube…</div>
              </div>
              <template v-else-if="candidates.length">
                <v-list variant="tonal" density="compact" rounded="lg" borders class="ra-candidates">
                  <v-list-item v-for="c in candidates" :key="`${c.provider}:${c.movie_id}`">
                    <template #prepend>
                      <v-avatar color="primary" variant="tonal" rounded="lg" size="38">
                        <v-icon icon="mdi-filmstrip" />
                      </v-avatar>
                    </template>
                    <v-list-item-title class="font-weight-medium">{{ c.number || c.movie_id }} · {{ c.title }}</v-list-item-title>
                    <v-list-item-subtitle>
                      {{ c.provider }}<span v-if="c.date"> · {{ c.date }}</span><span v-if="c.actors?.length"> · {{ c.actors.slice(0, 4).join('、') }}</span>
                    </v-list-item-subtitle>
                    <template #append>
                      <v-btn size="small" color="primary" variant="tonal" :loading="matchSubmitting" @click="chooseCandidate(c)">用此结果</v-btn>
                    </template>
                  </v-list-item>
                </v-list>
              </template>
              <div v-else-if="searchAttempted" class="text-center text-medium-emphasis py-8">
                <v-icon size="40" color="grey-lighten-1" icon="mdi-movie-off-outline" />
                <div class="text-body-2 mt-2">{{ searchHint || '没有找到候选结果' }}</div>
              </div>
            </v-window-item>
          </v-window>
        </v-card-text>
        <v-card-actions class="pa-4 pt-0">
          <span class="text-caption text-medium-emphasis">成功后只更新该条目的媒体库结果</span>
          <v-spacer />
          <v-btn variant="text" :disabled="matchSubmitting" @click="matchOpen = false">取消</v-btn>
          <v-btn v-if="matchTab === 'code'" color="primary" prepend-icon="mdi-sync" :loading="matchSubmitting" @click="submitCode">开始重新匹配</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-dialog v-model="deleteOpen" max-width="620" :persistent="deleteSubmitting" scrollable>
      <v-card v-if="deleteTarget" rounded="lg">
        <v-card-item>
          <template #prepend>
            <v-avatar color="error" variant="tonal" rounded="lg" size="44">
              <v-icon icon="mdi-delete-alert-outline" size="26" />
            </v-avatar>
          </template>
          <v-card-title class="text-subtitle-1 font-weight-bold">删除刮削记录</v-card-title>
          <v-card-subtitle class="text-truncate">{{ displayTitle(deleteTarget) }} · {{ deleteTarget.code || '待识别' }}</v-card-subtitle>
        </v-card-item>
        <v-divider />
        <v-card-text>
          <v-alert type="warning" variant="tonal" density="compact" class="mb-4">
            删除后无法恢复。请选择是否同时删除下载源和媒体库文件；未勾选的文件会保留。
          </v-alert>
          <div class="ra-delete-option">
            <v-checkbox
              v-model="deleteSource"
              density="compact"
              hide-details
              :disabled="deleteSubmitting"
              color="error"
            >
              <template #label>
                <span class="font-weight-medium">同时删除源文件</span>
                <span class="text-caption text-medium-emphasis ms-1">（下载目录中的该条目）</span>
              </template>
            </v-checkbox>
            <div class="ra-delete-path" :title="sourcePath(deleteTarget)">{{ sourcePath(deleteTarget) }}</div>
          </div>
          <div class="ra-delete-option">
            <v-checkbox
              v-model="deleteDestination"
              density="compact"
              hide-details
              :disabled="deleteSubmitting || !deleteTarget.lib_dir"
              color="error"
            >
              <template #label>
                <span class="font-weight-medium">同时删除媒体库文件</span>
                <span class="text-caption text-medium-emphasis ms-1">
                  {{ deleteTarget.lib_dir ? '（整个作品目录，含视频、NFO、海报）' : '（该记录暂无媒体库目录）' }}
                </span>
              </template>
            </v-checkbox>
            <div v-if="deleteTarget.lib_dir" class="ra-delete-path" :title="deleteTarget.lib_dir">{{ deleteTarget.lib_dir }}</div>
          </div>
          <div class="text-caption text-medium-emphasis mt-3">
            不勾选任何文件时只删除这条记录，下载文件与媒体库文件都会保留。
          </div>
        </v-card-text>
        <v-card-actions class="pa-4 pt-0">
          <span class="text-caption text-medium-emphasis">源文件与媒体库是硬链接，删除一侧不会影响另一侧。</span>
          <v-spacer />
          <v-btn variant="text" :disabled="deleteSubmitting" @click="deleteOpen = false">取消</v-btn>
          <v-btn
            color="error"
            variant="flat"
            prepend-icon="mdi-delete-outline"
            :loading="deleteSubmitting"
            @click="confirmDelete"
          >{{ deleteSubmitLabel }}</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-snackbar v-model="toast.show" :color="toast.color" :timeout="3200" location="bottom">
      {{ toast.text }}
    </v-snackbar>
  </section>
</template>

<style scoped>
.ra-page{--ra-panel-fill:rgba(var(--v-theme-surface),.78);--ra-panel-line:rgba(var(--v-theme-on-surface),.14);--ra-panel-shadow:0 10px 28px rgba(0,0,0,.2),inset 0 1px 0 rgba(255,255,255,.1);display:flex;flex-direction:column;gap:12px;min-inline-size:0;min-block-size:0;flex:0 0 auto;overflow:hidden;padding:4px 2px 0;block-size:calc(100vh - 112px);block-size:calc(100dvh - 112px)}
.ra-page--compact{block-size:min(76vh,760px);max-height:76vh;overflow:hidden;padding-inline:2px}
.ra-toolbar{flex:0 0 auto;flex-wrap:wrap;justify-content:space-between;align-items:flex-start;gap:12px}
.ra-count-line{display:flex;align-items:center;flex-wrap:wrap;gap:8px 12px;margin-top:6px;margin-inline-start:4px}
.ra-count-chip{font-variant-numeric:tabular-nums}
.ra-run-note{font-size:.8rem;line-height:1.5;color:rgba(var(--v-theme-on-surface),.82)}
.ra-tools{justify-content:flex-end;gap:6px;min-inline-size:0;flex-wrap:wrap}
.ra-search{inline-size:clamp(13rem,26vw,22rem);flex:0 1 auto;margin-inline-end:6px}
.ra-filter-row{flex:0 0 auto;display:flex;align-items:center;flex-wrap:wrap;gap:8px;padding-inline:4px;min-block-size:30px}
.ra-filter-hint{flex:1 1 14rem;min-inline-size:0;overflow:hidden;margin-inline-start:auto;font-size:.78rem;line-height:1.5;color:rgba(var(--v-theme-on-surface),.78);text-align:end;text-overflow:ellipsis;white-space:nowrap}
.ra-page .ra-record{grid-template-columns:36px minmax(9.5rem,12.5rem) minmax(0,1fr) minmax(19rem,23rem)}
.ra-record-statusline{display:flex;align-items:center;justify-content:flex-end;gap:4px}
.ra-record-actions{display:flex;align-items:center;justify-content:flex-end;flex-wrap:wrap;gap:6px}
.ra-page .transfer-history-desktop-record__metadata{gap:6px}
.ra-page .ra-history-table{flex:1 1 auto;min-block-size:140px;overflow:auto;scrollbar-gutter:stable;overscroll-behavior:contain;border:1px solid var(--ra-panel-line);border-radius:var(--app-surface-radius,14px);background:linear-gradient(var(--ra-panel-fill),var(--ra-panel-fill)),var(--glass-v3-card-background,rgba(var(--v-theme-surface),.36));box-shadow:var(--ra-panel-shadow);backdrop-filter:blur(18px) saturate(1.12);-webkit-backdrop-filter:blur(18px) saturate(1.12);color:rgba(var(--v-theme-on-surface),.92)}
[data-theme="glass"] .ra-page .ra-history-table.v-table{border-color:var(--ra-panel-line)!important;background:linear-gradient(var(--ra-panel-fill),var(--ra-panel-fill)),var(--glass-v3-card-background,rgba(var(--v-theme-surface),.36))!important;box-shadow:var(--ra-panel-shadow)!important;backdrop-filter:blur(18px) saturate(1.12)!important;-webkit-backdrop-filter:blur(18px) saturate(1.12)!important}
.ra-history-table--loading{display:flex;align-items:center;justify-content:center;min-block-size:220px}
.ra-loading{display:flex;align-items:center;justify-content:center;gap:12px;padding:64px 16px;color:rgba(var(--v-theme-on-surface),var(--v-medium-emphasis-opacity))}
.ra-empty{flex:1 1 auto;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;min-block-size:260px;padding:36px 20px;border:1px solid var(--ra-panel-line);border-radius:var(--app-surface-radius,14px);background:linear-gradient(var(--ra-panel-fill),var(--ra-panel-fill)),var(--glass-v3-card-background,rgba(var(--v-theme-surface),.36));box-shadow:var(--ra-panel-shadow);backdrop-filter:blur(18px) saturate(1.12);-webkit-backdrop-filter:blur(18px) saturate(1.12);color:rgba(var(--v-theme-on-surface),.76);text-align:center}
.ra-empty-title{font-size:1.05rem;font-weight:600;color:rgba(var(--v-theme-on-surface),.86)}
.ra-empty-text{font-size:.85rem;max-inline-size:30rem;line-height:1.6}
.ra-poster-placeholder{display:flex;align-items:center;justify-content:center;color:rgba(var(--v-theme-on-surface),.5);background:linear-gradient(145deg,rgba(var(--v-theme-primary),.24),rgba(var(--v-theme-primary),.05))}
.ra-row-state{display:flex;align-items:center;justify-content:center;min-block-size:36px}
.ra-path-text{overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow-wrap:anywhere}
.ra-path-error .transfer-history-path-storage{color:rgb(var(--v-theme-error))}
.ra-path-error .ra-path-text{color:rgba(var(--v-theme-error),.9)}
.ra-record--pending .transfer-history-desktop-record__identity strong{font-weight:600}
.ra-delete-option{margin-bottom:14px}
.ra-delete-path{margin:4px 0 0 32px;padding:8px 10px;border-radius:8px;background:rgba(var(--v-theme-on-surface),.05);font-size:.78rem;line-height:1.5;overflow-wrap:anywhere;color:rgba(var(--v-theme-on-surface),.78)}
.ra-pagination{flex:0 0 auto;display:flex;align-items:center;flex-wrap:wrap;gap:10px;padding:6px 10px;border:1px solid var(--ra-panel-line);border-radius:var(--app-surface-radius,14px);background:linear-gradient(var(--ra-panel-fill),var(--ra-panel-fill)),var(--glass-v3-card-background,rgba(var(--v-theme-surface),.36));box-shadow:0 6px 20px rgba(0,0,0,.16),inset 0 1px 0 rgba(255,255,255,.08);backdrop-filter:blur(18px) saturate(1.12);-webkit-backdrop-filter:blur(18px) saturate(1.12)}
.ra-page-size{flex:0 0 112px;inline-size:112px}
.ra-pagination-summary{font-size:.82rem;color:rgba(var(--v-theme-on-surface),.82)}
.ra-candidates{max-height:320px;overflow:auto}
@media (max-width:900px){
  .ra-run-note{display:none}
  .ra-search{inline-size:min(65vw,20rem)}
  .ra-filter-hint{display:none}
  .ra-pagination :deep(.v-pagination){margin-inline-start:0}
}
@media (max-width:640px){
  .ra-toolbar{gap:8px}
  .ra-tools{inline-size:100%;justify-content:flex-start}
  .ra-search{flex:1 1 12rem}
  .ra-record{gap:8px;padding:10px}
  .ra-row-state{display:none}
}
</style>
