<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { createRequestGate, stopFeedback, unwrapDashboardResponse as unwrap } from '../utils/dashboardRuntime.js'
import { buildFolderGroups, buildFolderRows } from '../utils/dashboardFolders.js'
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
const retrying = ref('')
const choiceBusy = ref('')
const filter = ref('all')
const keyword = ref('')
const page = ref(1)
const pageSize = ref(50)
const pageSizes = [25, 50, 100, 500, 1000]
const sortBy = ref('')
const sortOrder = ref('asc')
const viewMode = ref('list')
// Only folder keys in this set render their records.  Entering folder mode
// starts collapsed, like a grouped list, so the directory overview stays clear.
const expandedFolders = reactive(new Set())
const toast = reactive({ show: false, text: '', color: 'success' })
// The backend serves only the artwork recorded for this history key.  Read
// it through the host API client so the same auth/session remains in use.
const posterState = reactive({})

const deleteOpen = ref(false)
const deleteTarget = ref(null)
const deleteSource = ref(false)
const deleteDestination = ref(false)
const deleteSubmitting = ref(false)
const deleteSubmitLabel = computed(() => {
  if (deleteSource.value && deleteDestination.value) return '删除记录和文件'
  if (deleteSource.value) return '删除记录和源文件'
  if (deleteDestination.value) return '删除记录和媒体库文件'
  return '删除记录并移出独占目录'
})
// 无状态行的媒体库目录只在显式请求下改变；检查本身严格只读。
const orphans = ref([])
const orphanLoading = ref(false)
const orphanBusy = ref('')
const orphanConfirm = ref(null)
const orphanDeleteConfirm = ref(null)

const matchOpen = ref(false)
const matchTarget = ref(null)
const matchTab = ref('code')
const matchCode = ref('')
const matchQuery = ref('')
const candidates = ref([])
const candidateCoverFailed = reactive({})
const searching = ref(false)
const searchAttempted = ref(false)
const searchHint = ref('')
// 按番号与候选搜索是两个独立表单，错误只能显示在产生它的页签里。
const codeError = ref('')
const searchError = ref('')
const activeMatchError = computed(() => matchTab.value === 'search' ? searchError.value : codeError.value)
const matchSubmitting = ref(false)
// 后端 status 不区分文件变化唤醒与手动匹配；本页提交成功的手动任务只能靠本地
// 状态识别，直到某次在提交之后发起的 status 读取确认 running=false。
const manualPending = ref(false)
let searchSeq = 0
let submitSeq = 0
const loadGate = createRequestGate()
let disposed = false
const loadTimers = new Set()

const STATUS = {
  done: { label: '成功', color: 'success', icon: 'mdi-check-circle-outline' },
  failed: { label: '失败', color: 'error', icon: 'mdi-alert-circle-outline' },
  pending: { label: '待处理', color: 'info', icon: 'mdi-clock-outline' },
  choice_required: { label: '待选择', color: 'warning', icon: 'mdi-source-branch' },
  skipped: { label: '已跳过', color: 'grey', icon: 'mdi-skip-next-circle-outline' },
  unsupported: { label: '无法识别', color: 'warning', icon: 'mdi-help-circle-outline' },
}
const FILTERS = [
  { value: 'all', label: '全部', icon: 'mdi-filter-multiple-outline', color: 'primary' },
  { value: 'done', label: '成功', icon: 'mdi-check-circle', color: 'success' },
  { value: 'failed', label: '失败', icon: 'mdi-alert-circle', color: 'error' },
  { value: 'pending', label: '待处理', icon: 'mdi-clock-outline', color: 'info' },
  { value: 'choice_required', label: '待选择', icon: 'mdi-source-branch', color: 'warning' },
  { value: 'skipped', label: '已跳过', icon: 'mdi-skip-next-circle-outline', color: 'grey' },
  { value: 'unsupported', label: '无法识别', icon: 'mdi-help-circle-outline', color: 'warning' },
]
const SORT_OPTIONS = [
  { title: '标题', value: 'title' },
  { title: '番号', value: 'code' },
  { title: '路径', value: 'path' },
  { title: '状态', value: 'status' },
  { title: '时间', value: 'updated_at' },
  { title: '处理次数', value: 'attempts' },
]
const STATUS_SORT_ORDER = { failed: 0, choice_required: 1, unsupported: 2, pending: 3, skipped: 4, done: 5 }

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
// 新后端的 status 带 task_kind（scan/manual），/stop 也接受手动任务的取消
// 请求；旧后端两者都没有，只能靠本页提交记录识别并保守地不提供停止。
const hasTaskKind = computed(() => Boolean(status.value && Object.prototype.hasOwnProperty.call(status.value, 'task_kind')))
const manualRunning = computed(() => running.value && status.value?.task_kind === 'manual')
const manualActive = computed(() => {
  if (hasTaskKind.value && running.value) return manualRunning.value
  return manualPending.value || manualRunning.value
})
const manualStopUnsupported = computed(() => manualActive.value && !hasTaskKind.value)
const runButtonLabel = computed(() => {
  if (manualStopUnsupported.value || (manualActive.value && !running.value)) return '手动匹配中'
  if (running.value) return manualRunning.value ? '停止手动匹配' : '停止当前扫描'
  return '立即扫描'
})
const runButtonIcon = computed(() => {
  if (manualStopUnsupported.value || (manualActive.value && !running.value)) return 'mdi-timer-sand'
  return running.value ? 'mdi-stop' : 'mdi-play'
})
const runButtonColor = computed(() => (running.value && !manualStopUnsupported.value ? 'error' : 'primary'))
const runButtonLoading = computed(() => {
  if (manualStopUnsupported.value) return false
  return running.value ? action.value === 'stop' : action.value === 'run'
})
const runButtonDisabled = computed(() => {
  if (manualStopUnsupported.value) return true
  if (manualPending.value && !running.value) return true
  if (running.value) return Boolean(action.value) && action.value !== 'stop'
  return !enabled.value || Boolean(action.value) || Boolean(retrying.value)
})
const runButtonTitle = computed(() => {
  if (manualStopUnsupported.value) return '手动匹配进行中，当前后端暂不支持停止；请等待任务完成'
  if (manualActive.value && !running.value) return '正在启动手动匹配'
  if (running.value) return manualRunning.value ? '停止手动匹配' : '停止当前扫描'
  return '立即扫描'
})
const problems = computed(() => Array.isArray(status.value?.problems) ? status.value.problems : [])
const retryableCount = computed(() => Number(counts.value.failed || 0) + Number(counts.value.unsupported || 0))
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
const currentFilter = computed(() => FILTERS.find(f => f.value === filter.value) || FILTERS[0])
const filterButtonColor = computed(() => filter.value === 'all' ? 'grey' : currentFilter.value.color)
const sorted = computed(() => {
  const list = filtered.value.slice()
  if (!sortBy.value) return list
  const key = sortBy.value
  const direction = sortOrder.value === 'desc' ? -1 : 1
  const valueFor = item => {
    switch (key) {
      case 'title': return displayTitle(item)
      case 'code': return item.code || ''
      case 'path': return sourcePath(item)
      case 'status': return STATUS_SORT_ORDER[item.status] ?? 99
      case 'updated_at': return Number(item.updated_at) || 0
      case 'attempts': return Number(item.attempts) || 0
      default: return ''
    }
  }
  return list.sort((a, b) => {
    const av = valueFor(a)
    const bv = valueFor(b)
    const compared = typeof av === 'number' && typeof bv === 'number'
      ? av - bv
      : String(av ?? '').localeCompare(String(bv ?? ''), 'zh-CN', { numeric: true, sensitivity: 'base' })
    return compared * direction
  })
})
const pageCount = computed(() => Math.max(1, Math.ceil(sorted.value.length / pageSize.value)))
const paged = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return sorted.value.slice(start, start + pageSize.value)
})
// Folder mode is a complete directory overview, independent of the list page.
// It uses disclosure rows instead of the removed status-group view.
const folderGroups = computed(() => buildFolderGroups(sorted.value, bindings.value))
const tableRows = computed(() => {
  if (viewMode.value === 'folder') {
    return buildFolderRows(folderGroups.value, expandedFolders)
  }
  return paged.value.map(item => ({ kind: 'item', key: item.key, item }))
})
// Only records that are actually rendered should request artwork.  Expanding
// one directory therefore does not fetch posters for the other folders.
const visibleItems = computed(() => tableRows.value
  .filter(row => row.kind === 'item')
  .map(row => row.item))
const expandedFolderCount = computed(() => folderGroups.value
  .filter(group => expandedFolders.has(group.key)).length)
const allFoldersExpanded = computed(() => folderGroups.value.length > 0
  && expandedFolderCount.value === folderGroups.value.length)
const rangeText = computed(() => {
  if (!sorted.value.length) return '共 0 条记录'
  if (viewMode.value === 'folder') {
    return `${folderGroups.value.length} 个文件夹 · 共 ${sorted.value.length} 条记录`
  }
  const start = (page.value - 1) * pageSize.value + 1
  const end = Math.min(page.value * pageSize.value, sorted.value.length)
  return `显示 ${start}–${end} / 共 ${sorted.value.length} 条`
})
const FOLDER_STATUS_KEYS = ['failed', 'choice_required', 'unsupported', 'pending', 'skipped', 'done', 'unknown']
function folderStats(group) {
  return FOLDER_STATUS_KEYS.map(status => {
    const info = STATUS[status] || { label: '未知', color: 'grey', icon: 'mdi-help-circle-outline' }
    return { status, info, count: Number(group?.counts?.[status] || 0) }
  }).filter(stat => stat.count > 0)
}
const lastRunText = computed(() => {
  const run = status.value?.last_run || {}
  if (!run.finished_at) return '尚无扫描记录'
  return `上次扫描 ${formatTime(run.finished_at)}：扫描 ${run.scanned || 0} 条，处理 ${run.processed || 0} 条，`
    + `成功 ${run.done || 0}，失败 ${run.failed || 0}`
})

watch([sorted, pageSize], () => {
  if (page.value > pageCount.value) page.value = pageCount.value
  if (page.value < 1) page.value = 1
})
watch(keyword, () => {
  page.value = 1
})

function filterCount(value) {
  return value === 'all' ? items.value.length : Number(counts.value[value] || 0)
}
function onFilter(value) {
  filter.value = value
  page.value = 1
}
function setSort(value) {
  if (sortBy.value !== value) page.value = 1
  sortBy.value = value
  if (!value) sortOrder.value = 'asc'
}
function toggleSortOrder() {
  if (!sortBy.value) return
  sortOrder.value = sortOrder.value === 'asc' ? 'desc' : 'asc'
}
function setViewMode(value) {
  const next = value === 'folder' ? 'folder' : 'list'
  if (next === 'folder' && viewMode.value !== 'folder') expandedFolders.clear()
  viewMode.value = next
}
function toggleFolder(key) {
  if (!key) return
  if (expandedFolders.has(key)) expandedFolders.delete(key)
  else expandedFolders.add(key)
}
function expandAllFolders() {
  for (const group of folderGroups.value) expandedFolders.add(group.key)
}
function collapseAllFolders() {
  expandedFolders.clear()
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
function fileIssues(item) {
  return Array.isArray(item?.file_issues) ? item.file_issues : []
}
function choiceOf(item) {
  return item?.status === 'choice_required' && item?.choice && typeof item.choice === 'object'
    ? item.choice : null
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
async function load(silent = false) {
  const token = loadGate.begin()
  if (!silent) loading.value = true
  try {
    const data = unwrap(await props.api.get(`${base.value}/status`))
    if (disposed || !loadGate.isCurrent(token)) return false
    if (!data || typeof data !== 'object') throw new Error('后端未返回状态')
    status.value = data
    const reportsTaskKind = Object.prototype.hasOwnProperty.call(data, 'task_kind')
    if (!data.running || (reportsTaskKind && data.task_kind && data.task_kind !== 'manual')) {
      manualPending.value = false
    }
    prunePosters()
    loadError.value = ''
    return true
  } catch (e) {
    if (disposed || !loadGate.isCurrent(token)) return false
    loadError.value = '读取刮削状态失败：' + errorText(e)
    return false
  } finally {
    // 较早的非静默刷新可能被后来的静默轮询/动作刷新取代；只允许最新请求
    // 收尾 loading，避免旧请求提前熄灭进度条，也避免它永久卡住。
    if (!disposed && loadGate.isCurrent(token)) loading.value = false
  }
}
async function loadOrphans() {
  if (!props.api?.get || orphanLoading.value) return
  orphanLoading.value = true
  try {
    const res = unwrap(await props.api.get(`${base.value}/orphans`))
    if (disposed) return
    if (res?.success === false) throw new Error(res?.message || '读取无记录目录失败')
    orphans.value = Array.isArray(res?.items) ? res.items : []
  } catch (e) {
    if (!disposed) notify('检查未登记残留目录失败：' + errorText(e), 'error')
  } finally {
    if (!disposed) orphanLoading.value = false
  }
}
async function repairOrphan(item) {
  if (!item || orphanBusy.value) return
  orphanBusy.value = 'quarantine:' + item.code
  try {
    const res = unwrap(await props.api.post(`${base.value}/orphans/repair`, {
      codes: [item.code], action: 'quarantine',
    }))
    if (res?.success === false) throw new Error(res?.message || '处理未完成')
    notify(res?.message || '已移入恢复区')
    orphanConfirm.value = null
    await Promise.all([load(true), loadOrphans()])
  } catch (e) {
    notify('处理未完成：' + errorText(e), 'error')
  } finally {
    orphanBusy.value = ''
  }
}
function askOrphan(item) {
  if (orphanBusy.value) return
  orphanConfirm.value = item
}
async function deleteOrphan(item) {
  if (!item || orphanBusy.value) return
  orphanBusy.value = 'delete:' + item.code
  try {
    const res = unwrap(await props.api.post(`${base.value}/orphans/delete`, {
      codes: [item.code],
    }))
    if (res?.success === false) throw new Error(res?.message || '删除未完成')
    notify(res?.message || '已永久删除残留目录')
    orphanDeleteConfirm.value = null
    await Promise.all([load(true), loadOrphans()])
  } catch (e) {
    notify('删除未完成：' + errorText(e), 'error')
    await loadOrphans()
  } finally {
    orphanBusy.value = ''
  }
}
function askOrphanDelete(item) {
  if (orphanBusy.value || running.value) return
  orphanDeleteConfirm.value = item
}
function scheduleLoad(delay) {
  const timer = setTimeout(() => {
    loadTimers.delete(timer)
    if (!disposed) load(true)
  }, delay)
  loadTimers.add(timer)
}
function clearLoadTimers() {
  for (const timer of loadTimers) clearTimeout(timer)
  loadTimers.clear()
}
async function post(path, payload = {}) {
  return unwrap(await props.api.post(`${base.value}${path}`, payload))
}
async function refreshDashboard() {
  await Promise.all([load(), loadOrphans()])
}
async function runNow() {
  if (action.value || retrying.value || manualPending.value) return
  action.value = 'run'
  try {
    const res = await post('/run', { limit: status.value?.run_limit })
    if (res?.started || res?.queued) notify(res.message || '已开始扫描', res?.queued ? 'info' : 'success')
    else notify(res?.message || '无法开始扫描', 'error')
    await load(true)
  } catch (e) {
    notify('开始扫描失败：' + errorText(e), 'error')
  } finally {
    action.value = ''
  }
}
async function stopNow() {
  if (action.value || retrying.value) return
  const legacyManualAtRequest = manualStopUnsupported.value
  action.value = 'stop'
  try {
    const res = await post('/stop')
    // 新后端允许协作取消手动任务；旧后端的 /stop 也会返回 stopped=true，
    // 但旧手动 worker 不检查停止标志，那种响应不能当成“已成功停止”。
    const feedback = stopFeedback(res, legacyManualAtRequest || manualStopUnsupported.value)
    notify(feedback.text, feedback.color)
    scheduleLoad(600)
  } catch (e) {
    if (legacyManualAtRequest || manualStopUnsupported.value) {
      const feedback = stopFeedback(null, true)
      notify(feedback.text, feedback.color)
      scheduleLoad(600)
    } else {
      notify('停止失败：' + errorText(e), 'error')
    }
  } finally {
    action.value = ''
  }
}
async function retryRows(keys) {
  if (retrying.value || action.value || deleteSubmitting.value) return
  const selected = Array.isArray(keys) ? [...new Set(keys.filter(key => typeof key === 'string' && key))] : null
  if (selected && !selected.length) return
  retrying.value = selected ? selected[0] : 'all'
  try {
    const res = unwrap(await post('/retry', selected ? { keys: selected } : {}))
    const changed = Number(res?.changed || 0)
    if (res?.success === false) {
      notify(res?.message || '重试提交失败', 'error')
    } else if (res?.queued) {
      notify(res?.message || '已加入待处理队列，当前任务结束后自动重试', 'info')
    } else if (!changed) {
      notify(res?.message || '没有需要重试的失败或无法识别条目', 'info')
    } else if (!res?.started) {
      notify(`已重置 ${changed} 条记录，但未能启动扫描：${res?.message || '未知原因'}`, 'warning')
    } else {
      notify(res?.message || `已重置 ${changed} 条记录，正在重试`)
    }
    await load(true)
  } catch (e) {
    notify('重试失败：' + errorText(e), 'error')
  } finally {
    retrying.value = ''
  }
}
async function submitChoice(item, option) {
  const value = String(option?.value || '')
  if (!item?.key || !value || choiceBusy.value || action.value || retrying.value || deleteSubmitting.value) return
  choiceBusy.value = item.key + ':' + value
  try {
    const res = unwrap(await post('/choice', { key: item.key, action: value }))
    if (res?.success === false) {
      notify(res?.message || '保存选择失败', 'error')
    } else {
      notify(res?.message || '已保存选择')
    }
    await load(true)
  } catch (e) {
    notify('保存选择失败：' + errorText(e), 'error')
  } finally {
    choiceBusy.value = ''
  }
}
function forgetPoster(key) {
  const state = posterState[key]
  if (state?.url) {
    try { URL.revokeObjectURL(state.url) } catch (_) { /* already revoked */ }
  }
  delete posterState[key]
}
function invalidatePosters(keys) {
  for (const key of keys) forgetPoster(key)
}
function posterVersion(item) {
  return `${Number(item?.updated_at) || 0}:${Number(item?.cover_refreshed_at) || 0}:${item?.poster || ''}`
}
function prunePosters() {
  const active = new Set(items.value.map(item => item.key))
  for (const key of Object.keys(posterState)) {
    if (!active.has(key)) forgetPoster(key)
  }
}
async function loadPoster(item) {
  const key = item?.key
  if (!key || item?.status !== 'done') return
  const version = posterVersion(item)
  const old = posterState[key]
  if (old?.version === version) {
    if (old.loading || old.loaded) return
    // 临时失败不把封面永久判死；轮询超过退避时间后允许重新获取。
    if (old.failed && Date.now() - (old.failedAt || 0) < 15000) return
  }
  if (old?.url) {
    try { URL.revokeObjectURL(old.url) } catch (_) { /* already revoked */ }
  }
  const requestId = Symbol('poster')
  posterState[key] = { requestId, version, loading: true, loaded: false, failed: false, url: '' }
  try {
    const res = await props.api.get(`${base.value}/poster`, {
      params: { key, t: Date.now() },
      responseType: 'blob',
    })
    const blob = res?.data !== undefined ? res.data : res
    if (!(blob instanceof Blob) || !/^image\/(jpeg|png|webp)$/.test(blob.type || '')) {
      throw new Error('封面响应不是图片')
    }
    // A row may have been removed or force-reloaded while this was pending.
    if (posterState[key]?.requestId !== requestId) return
    const url = URL.createObjectURL(blob)
    posterState[key] = { requestId, version, loading: false, loaded: true, failed: false, url }
  } catch (_) {
    if (posterState[key]?.requestId === requestId) {
      posterState[key] = { requestId, version, loading: false, loaded: false, failed: true, failedAt: Date.now(), url: '' }
    }
  }
}
function loadVisiblePosters() {
  for (const item of visibleItems.value) loadPoster(item)
}
function askDelete(item) {
  if (!item || action.value || retrying.value || deleteSubmitting.value) return
  deleteTarget.value = item
  deleteSource.value = false
  deleteDestination.value = false
  deleteOpen.value = true
}
async function confirmDelete() {
  if (!deleteTarget.value || deleteSubmitting.value || retrying.value) return
  const removedKey = deleteTarget.value.key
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
    invalidatePosters([removedKey])
    notify(result.message || '已删除刮削记录')
    await load(true)
    await loadOrphans()
  } catch (e) {
    notify('删除失败：' + errorText(e), 'error')
  } finally {
    deleteSubmitting.value = false
  }
}

function openMatch(item, tab) {
  if (!item || retrying.value) return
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
  // 关闭弹窗后重开时，旧请求已由 submitSeq 作废，不能让它遗留的
  // matchSubmitting=true 锁住新弹窗。
  matchSubmitting.value = false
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
    candidates.value.forEach(c => {
      c._detail = null
      c._detailState = 'loading'
      c._detailError = ''
    })
    searchAttempted.value = true
    if (!res?.success) {
      searchError.value = res?.message || '搜索失败'
      candidates.value = []
    } else if (!candidates.value.length) {
      searchHint.value = res.message || '没有找到候选结果，可更换关键词或改用番号重试'
    } else {
      // 详情会按需翻译标题、简介、演员和标签。少量并发既能逐张显示结果，
      // 又能避免一次搜索同时向翻译服务发出大量请求触发限流。
      const queue = [...candidates.value]
      await Promise.all(Array.from({ length: Math.min(3, queue.length) }, async () => {
        while (queue.length && seq === searchSeq && matchOpen.value) {
          await loadCandidateDetail(queue.shift(), seq)
        }
      }))
    }
  } catch (e) {
    if (seq !== searchSeq || !matchOpen.value) return
    searchError.value = '搜索失败：' + errorText(e)
    candidates.value = []
  } finally {
    if (seq === searchSeq) searching.value = false
  }
}
function candidateCover(c) {
  const url = String(c?._detail?.cover || c?.cover || '').trim()
  if (!/^https?:\/\//i.test(url) || candidateCoverFailed[url]) return ''
  return url
}
function candidateActors(c) {
  return Array.isArray(c?._detail?.actors) && c._detail.actors.length
    ? c._detail.actors : (Array.isArray(c?.actors) ? c.actors : [])
}
async function loadCandidateDetail(c, seq) {
  c._detailState = 'loading'
  c._detailError = ''
  try {
    const res = unwrap(await props.api.post(`${base.value}/candidate`, {
      provider: c.provider, movie_id: c.movie_id,
    }))
    if (seq !== searchSeq || !matchOpen.value) return
    if (!res?.success || !res.item) {
      c._detailState = 'error'
      c._detailError = res?.message || '未获取到候选详情'
      return
    }
    c._detail = res.item
    c._detailState = 'ready'
  } catch (e) {
    if (seq !== searchSeq || !matchOpen.value) return
    c._detailState = 'error'
    c._detailError = errorText(e)
  }
}
async function submitMatch(extra) {
  if (matchSubmitting.value || retrying.value || !matchTarget.value) return
  const tab = matchTab.value === 'search' ? 'search' : 'code'
  const seq = ++submitSeq
  const targetKey = matchTarget.value.key
  const fail = message => {
    if (tab === 'search') searchError.value = message
    else codeError.value = message
  }
  matchSubmitting.value = true
  if (tab === 'search') searchError.value = ''
  else codeError.value = ''
  try {
    const payload = { key: targetKey, ...extra }
    const res = unwrap(await post('/manual_match', payload))
    const started = res?.started === true
    if (started) {
      // 即使弹窗已被关闭/重开，只要后端确实启动了手动任务，就要记录它，
      // 并作废提交前发出的 status 读取，避免旧的 running=false 立即清掉标记。
      manualPending.value = true
      loadGate.invalidate()
      loading.value = false
      invalidatePosters([targetKey])
      scheduleLoad(120)
      scheduleLoad(500)
      scheduleLoad(1800)
    }
    const stillCurrent = seq === submitSeq && matchOpen.value
    if (!stillCurrent) return
    if (!started) {
      fail(res?.message || '无法开始这次匹配')
      return
    }
    matchOpen.value = false
    notify(res.message || '已提交手动匹配')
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
  disposed = false
  load()
  loadOrphans()
  watch(visibleItems, loadVisiblePosters, { immediate: true })
  pollTimer = setInterval(() => {
    if (!document.hidden && !matchOpen.value) load(true)
  }, 3000)
})
onBeforeUnmount(() => {
  disposed = true
  loadGate.invalidate()
  if (pollTimer) clearInterval(pollTimer)
  pollTimer = null
  clearLoadTimers()
  invalidatePosters(Object.keys(posterState))
})
</script>

<template>
  <section class="ra-page" :class="{ 'ra-page--compact': compact }">
    <header class="ra-toolbar">
      <div class="ra-heading">
        <h2 class="ms-1 truncate text-2xl font-bold leading-7 text-high-emphasis sm:overflow-visible sm:text-3xl sm:leading-9 md:mb-0">
          <span class="text-moviepilot">浣熊刮削</span>
        </h2>
        <div class="ra-count-line">
          <v-chip size="small" variant="tonal" class="ra-count-chip" :title="lastRunText">
            共 {{ items.length }} 条记录<template v-if="status"> · 成功 {{ Number(counts.done || 0) }} · 失败 {{ Number(counts.failed || 0) }} · 无法识别 {{ Number(counts.unsupported || 0) }}</template>
          </v-chip>
          <v-chip v-if="Number(status?.queued_actions || 0)" size="small" variant="tonal" color="info">
            待处理 {{ Number(status.queued_actions) }} 项
          </v-chip>
          <v-btn
            v-if="retryableCount"
            size="small"
            rounded="pill"
            variant="tonal"
            color="warning"
            prepend-icon="mdi-refresh"
            :loading="Boolean(retrying)"
            :disabled="Boolean(action) || Boolean(retrying) || deleteSubmitting"
            title="重置失败与无法识别条目的退避，并立即开始重试"
            @click="retryRows()"
          >重试失败项 {{ retryableCount }}</v-btn>
          <v-btn
            size="default"
            rounded="pill"
            variant="flat"
            class="ra-run-button"
            :color="runButtonColor"
            :prepend-icon="runButtonIcon"
            :loading="runButtonLoading"
            :disabled="runButtonDisabled"
            :title="runButtonTitle"
            :aria-label="runButtonTitle"
            @click="running ? stopNow() : runNow()"
          >{{ runButtonLabel }}</v-btn>
          <span v-if="status" class="ra-run-note" :title="lastRunText">文件变化唤醒 · 每 {{ intervalText }}检查目录（无变化不刮削）· 每轮最多 {{ status.run_limit || 5 }} 条</span>
        </div>
      </div>
      <div class="ra-tools">
        <v-text-field
          v-model="keyword"
          class="ra-search"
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
        <v-menu location="bottom end">
          <template #activator="{ props }">
            <v-btn
              v-bind="props"
              icon
              class="ra-tool-button"
              :color="filterButtonColor"
              :variant="filter === 'all' ? 'text' : 'tonal'"
              aria-label="状态筛选"
              title="状态筛选"
            >
              <v-icon :icon="currentFilter.icon" />
            </v-btn>
          </template>
          <v-card min-width="200" rounded="lg">
            <v-list class="px-2 py-1">
              <v-list-subheader>状态筛选</v-list-subheader>
              <v-list-item
                v-for="f in FILTERS"
                :key="f.value"
                :active="filter === f.value"
                @click="onFilter(f.value)"
              >
                <template #prepend><v-icon :icon="f.icon" :color="f.color" /></template>
                <v-list-item-title>{{ f.label }}</v-list-item-title>
                <template #append>
                  <span class="ra-menu-count">{{ filterCount(f.value) }}</span>
                  <v-icon v-if="filter === f.value" icon="mdi-check" color="primary" />
                </template>
              </v-list-item>
            </v-list>
          </v-card>
        </v-menu>
        <v-menu location="bottom end" :close-on-content-click="false">
          <template #activator="{ props }">
            <v-btn
              v-bind="props"
              icon
              variant="text"
              class="ra-tool-button"
              :color="sortBy ? 'primary' : 'grey'"
              aria-label="本页排序"
              title="本页排序"
            >
              <v-icon icon="mdi-sort-variant" />
            </v-btn>
          </template>
          <v-card min-width="220" rounded="lg">
            <v-list class="px-2 py-1">
              <v-list-subheader>本页排序</v-list-subheader>
              <v-list-item :active="!sortBy" @click="setSort('')">
                <v-list-item-title>默认顺序</v-list-item-title>
                <template #append><v-icon v-if="!sortBy" icon="mdi-check" color="primary" /></template>
              </v-list-item>
              <v-list-item
                v-for="option in SORT_OPTIONS"
                :key="option.value"
                :active="sortBy === option.value"
                @click="setSort(option.value)"
              >
                <v-list-item-title>{{ option.title }}</v-list-item-title>
                <template #append><v-icon v-if="sortBy === option.value" icon="mdi-check" color="primary" /></template>
              </v-list-item>
              <v-divider />
              <v-list-item :disabled="!sortBy" @click="toggleSortOrder">
                <template #prepend>
                  <v-icon :icon="sortOrder === 'desc' ? 'mdi-sort-descending' : 'mdi-sort-ascending'" />
                </template>
                <v-list-item-title>{{ sortOrder === 'desc' ? '升序' : '降序' }}</v-list-item-title>
              </v-list-item>
            </v-list>
          </v-card>
        </v-menu>
        <v-menu location="bottom end">
          <template #activator="{ props }">
            <v-btn
              v-bind="props"
              icon
              variant="text"
              class="ra-tool-button"
              :color="viewMode !== 'list' ? 'primary' : 'grey'"
              aria-label="显示方式"
              title="显示方式"
            >
              <v-icon :icon="viewMode === 'folder' ? 'mdi-folder-multiple-outline' : 'mdi-format-list-bulleted'" />
            </v-btn>
          </template>
          <v-card min-width="200" rounded="lg">
            <v-list class="px-2 py-1">
              <v-list-item
                :active="viewMode === 'list'"
                prepend-icon="mdi-format-list-bulleted"
                @click="setViewMode('list')"
              >
                <v-list-item-title>列表模式</v-list-item-title>
              </v-list-item>
              <v-list-item
                :active="viewMode === 'folder'"
                prepend-icon="mdi-folder-multiple-outline"
                @click="setViewMode('folder')"
              >
                <v-list-item-title>文件夹模式</v-list-item-title>
              </v-list-item>
            </v-list>
          </v-card>
        </v-menu>
        <v-btn
          icon
          variant="text"
          class="ra-tool-button"
          :loading="loading && Boolean(status)"
          :disabled="Boolean(action)"
          title="刷新刮削记录"
          aria-label="刷新刮削记录"
          @click="refreshDashboard"
        >
          <v-icon icon="mdi-refresh" />
        </v-btn>
      </div>
    </header>

    <v-progress-linear v-if="running" indeterminate color="primary" rounded />
    <v-alert v-if="loadError" type="error" variant="tonal" density="compact" closable @click:close="loadError = ''">{{ loadError }}</v-alert>
    <v-alert v-if="status && !enabled" type="warning" variant="tonal" density="compact">
      插件尚未启用。请到卡片右上角「更多 → 设置」中启用并保存，有新视频时才会开始刮削。
    </v-alert>
    <v-alert v-else-if="status && problems.length" type="warning" variant="tonal" density="compact">
      <div class="font-weight-medium">当前配置有 {{ problems.length }} 项需要处理</div>
      <div v-for="(p, i) in problems" :key="i" class="text-caption">{{ p }}</div>
    </v-alert>

    <v-card v-if="orphans.length" variant="outlined" rounded="lg" class="ra-orphans">
      <div class="ra-orphans-head">
        <v-icon icon="mdi-folder-alert-outline" color="warning" />
        <div>
          <div class="font-weight-medium">发现 {{ orphans.length }} 个未登记的媒体库残留目录</div>
          <div class="text-caption text-medium-emphasis">
            磁盘上有产物，但当前没有正常的刮削记录。磁盘产物不能恢复成正常刮削记录，它们不会计入成功，也不会自动入库；可确认后把整个目录移入恢复区，文件不会删除；也可二次确认后永久删除该目录。
          </div>
        </div>
        <v-progress-circular v-if="orphanLoading" size="18" width="2" indeterminate />
      </div>
      <div v-for="item in orphans" :key="item.binding_id + ':' + item.lib_dir" class="ra-orphan-row">
        <div class="ra-orphan-info">
          <div class="font-weight-medium">{{ item.title || item.name }} <span class="text-medium-emphasis">· {{ item.code }}</span></div>
          <div class="text-caption text-medium-emphasis">{{ item.binding_name }} · {{ item.video_count }} 个视频 / {{ item.file_count }} 个文件</div>
          <div class="text-caption text-medium-emphasis ra-orphan-path" :title="item.lib_dir">{{ item.lib_dir }}</div>
        </div>
        <div class="ra-orphan-actions">
          <v-btn
            size="small"
            variant="tonal"
            color="warning"
            prepend-icon="mdi-folder-move-outline"
            :loading="orphanBusy === 'quarantine:' + item.code"
            :disabled="Boolean(orphanBusy) || running"
            title="把整个目录移出媒体库到可恢复区，不删除文件"
            @click="askOrphan(item)"
          >移入恢复区</v-btn>
          <v-btn
            size="small"
            variant="tonal"
            color="error"
            prepend-icon="mdi-delete-forever-outline"
            :loading="orphanBusy === 'delete:' + item.code"
            :disabled="Boolean(orphanBusy) || running"
            title="永久删除该媒体库残留目录及其中的文件，不可恢复"
            @click="askOrphanDelete(item)"
          >永久删除</v-btn>
        </div>
      </div>
    </v-card>

    <v-table v-if="!status && loading" class="ra-history-table ra-history-table--loading">
      <div class="ra-loading"><v-progress-circular indeterminate color="primary" size="34" /><span>正在读取刮削记录…</span></div>
    </v-table>
    <div v-else-if="!filtered.length" class="ra-empty">
      <v-icon size="48" icon="mdi-movie-open-outline" />
      <div class="ra-empty-title">{{ items.length ? '没有符合筛选条件的记录' : '还没有刮削记录' }}</div>
      <div class="ra-empty-text">{{ items.length ? '换一个状态或关键词试试。' : '开始刮削后，扫描过的种子、成功与失败结果都会显示在这里。' }}</div>
      <v-btn v-if="items.length" variant="tonal" size="small" @click="keyword = ''; onFilter('all')">清除筛选</v-btn>
    </div>
    <v-table v-else class="ra-history-table">
      <tbody>
        <template v-for="row in tableRows" :key="row.key">
          <tr v-if="row.kind === 'group'" class="ra-group-row">
            <td>
              <button
                type="button"
                class="ra-folder-head"
                :class="{ 'ra-folder-head--history': !row.group.bound }"
                :aria-expanded="row.expanded"
                :aria-label="`${row.expanded ? '收起' : '展开'}文件夹 ${row.group.name}，共 ${row.group.items.length} 条记录`"
                :title="`${row.expanded ? '收起' : '展开'}文件夹 ${row.group.name}`"
                @click="toggleFolder(row.group.key)"
              >
                <span class="ra-folder-chevron" aria-hidden="true">
                  <v-icon :icon="row.expanded ? 'mdi-chevron-down' : 'mdi-chevron-right'" size="20" />
                </span>
                <span class="ra-folder-glyph" aria-hidden="true">
                  <v-icon :icon="row.group.bound ? 'mdi-folder-outline' : 'mdi-folder-alert-outline'" :color="row.group.bound ? 'primary' : 'warning'" size="24" />
                </span>
                <span class="ra-folder-main">
                  <span class="ra-folder-title-line">
                    <strong class="ra-folder-name">{{ row.group.name }}</strong>
                    <v-chip :color="row.group.bound ? 'primary' : 'warning'" size="x-small" variant="tonal">{{ row.group.items.length }} 条</v-chip>
                    <v-chip v-if="!row.group.bound" color="warning" size="x-small" variant="outlined">历史记录 · 未绑定当前目录</v-chip>
                  </span>
                  <span v-if="row.group.bound" class="ra-folder-path" :title="row.group.root">{{ row.group.root || '目录路径未提供' }}</span>
                  <span v-else class="ra-folder-path">未绑定当前启用的下载目录，仅保留历史记录</span>
                </span>
                <span class="ra-folder-stats" aria-label="该目录的刮削状态">
                  <span v-for="stat in folderStats(row.group)" :key="stat.status" class="ra-folder-stat">
                    <v-icon :icon="stat.info.icon" :color="stat.info.color" size="14" />
                    <span>{{ stat.info.label }} {{ stat.count }}</span>
                  </span>
                </span>
              </button>
            </td>
          </tr>
          <tr v-else class="ra-record-row" :class="{ 'ra-record-row--nested': Boolean(row.folderKey) }">
            <td>
              <article class="ra-record" :class="`ra-record--${row.item.status || 'pending'}`">
                <div class="ra-row-state" :title="statusInfo(row.item).label">
                  <v-icon :icon="statusInfo(row.item).icon" :color="statusInfo(row.item).color" size="20" />
                </div>
                <div class="ra-cell">
                  <div class="ra-poster-frame rounded-md">
                    <img
                      v-if="posterState[row.item.key]?.url"
                      class="ra-poster-image"
                      :src="posterState[row.item.key].url"
                      alt=""
                      draggable="false"
                    >
                    <div v-else class="ra-poster-placeholder" aria-hidden="true">
                      <v-progress-circular
                        v-if="posterState[row.item.key]?.loading"
                        indeterminate
                        size="16"
                        width="2"
                      />
                      <v-icon icon="mdi-filmstrip-box-multiple" size="22" />
                    </div>
                  </div>
                  <div class="ra-identity">
                    <strong :title="displayTitle(row.item)">{{ displayTitle(row.item) }}</strong>
                    <small :title="subtitle(row.item)">{{ subtitle(row.item) }}</small>
                  </div>
                </div>
                <div class="ra-paths">
                  <div
                    class="ra-path ra-path--source"
                    :class="{ 'ra-path--linked': row.item.status === 'done' }"
                    :title="sourcePath(row.item)"
                  >
                    <span class="ra-path-node" aria-hidden="true"></span>
                    <span class="ra-storage">{{ row.item.binding_name || '下载' }}</span>
                    <span class="ra-path-text">{{ sourcePath(row.item) }}</span>
                  </div>
                  <div
                    class="ra-path"
                    :class="hasError(row.item) ? 'ra-path--error' : 'ra-path--destination'"
                    :title="destinationText(row.item)"
                  >
                    <span class="ra-path-node" aria-hidden="true"></span>
                    <span class="ra-storage">{{ hasError(row.item) ? '原因' : '媒体库' }}</span>
                    <span class="ra-path-text">{{ destinationText(row.item) }}</span>
                  </div>
                </div>
                <div v-if="choiceOf(row.item)" class="ra-choice">
                  <div class="ra-choice-title">
                    <v-icon icon="mdi-source-branch" size="18" color="warning" />
                    需要你选择保留哪个版本
                  </div>
                  <div class="ra-choice-reason">{{ row.item.reason || choiceOf(row.item).reason }}</div>
                  <div class="ra-choice-grid">
                    <div>
                      <strong>媒体库现有视频</strong>
                      <template v-if="choiceOf(row.item).existing?.length">
                        <div v-for="file in choiceOf(row.item).existing" :key="file.path" class="ra-choice-file">
                          {{ file.name }} · {{ file.size }} 字节
                          <small>{{ file.path }}</small>
                        </div>
                      </template>
                      <div v-else class="text-caption text-medium-emphasis">媒体库暂无现有视频，选择使用下载源即可入库。</div>
                    </div>
                    <div>
                      <strong>此下载源视频</strong>
                      <div v-for="file in choiceOf(row.item).incoming || []" :key="file.path" class="ra-choice-file">
                        {{ file.name }} · {{ file.size }} 字节
                        <small>{{ file.path }}</small>
                      </div>
                    </div>
                  </div>
                  <div v-if="choiceOf(row.item).peers?.length" class="ra-choice-peers">
                    <strong>同时发现的其他待选下载源</strong>
                    <div v-for="peer in choiceOf(row.item).peers" :key="peer.key" class="ra-choice-file">
                      {{ peer.name }}：{{ (peer.videos || []).map(v => `${v.name}（${v.size} 字节）`).join('、') || '无视频信息' }}
                    </div>
                  </div>
                  <div class="ra-choice-actions">
                    <v-btn
                      v-for="option in choiceOf(row.item).options || []"
                      :key="option.value"
                      size="small"
                      variant="tonal"
                      :color="option.value === 'use_source' ? 'warning' : 'primary'"
                      :loading="choiceBusy === row.item.key + ':' + option.value"
                      :disabled="Boolean(choiceBusy) || Boolean(action) || Boolean(retrying) || deleteSubmitting"
                      :title="option.description"
                      @click="submitChoice(row.item, option)"
                    >{{ option.label }}</v-btn>
                  </div>
                  <div class="text-caption text-medium-emphasis">
                    使用此下载源时，旧媒体库作品目录会完整移入恢复区，不会删除源文件；保留媒体库则跳过本次下载，不修改现有文件。
                  </div>
                </div>
                <div v-if="row.item.status === 'done' && fileIssues(row.item).length" class="ra-integrity">
                  <div class="ra-integrity-title">
                    <v-icon icon="mdi-link-variant-off" size="18" color="warning" />
                    发现 {{ fileIssues(row.item).length }} 个文件异常，需要检查源文件或硬链接
                  </div>
                  <div v-for="(issue, idx) in fileIssues(row.item)" :key="idx" class="ra-integrity-row">
                    {{ issue.message }}
                  </div>
                  <div class="text-caption text-medium-emphasis">
                    如果源文件已删除或移走，请恢复原下载文件；如果媒体库硬链接丢失，可在源文件恢复后重新刮削或手动匹配此条以重新建立硬链接。
                  </div>
                </div>
                <div class="ra-facts">
                  <div class="ra-status">
                    <v-chip :color="statusInfo(row.item).color" size="small" variant="tonal">{{ statusInfo(row.item).label }}</v-chip>
                    <v-btn
                      icon
                      variant="text"
                      color="default"
                      :disabled="deleteSubmitting"
                      :aria-label="`${displayTitle(row.item)} 的更多操作`"
                      :title="`${displayTitle(row.item)} 的更多操作`"
                    >
                      <v-icon icon="mdi-dots-vertical" />
                      <v-menu activator="parent" close-on-content-click>
                        <v-list>
                          <v-list-item
                            :disabled="Boolean(action) || Boolean(retrying) || deleteSubmitting"
                            v-if="['failed', 'unsupported'].includes(row.item.status)"
                            @click="retryRows([row.item.key])"
                          >
                            <template #prepend><v-icon icon="mdi-refresh" /></template>
                            <v-list-item-title>重试此条</v-list-item-title>
                          </v-list-item>
                          <v-list-item
                            :disabled="Boolean(action) || Boolean(retrying) || deleteSubmitting"
                            @click="openMatch(row.item, 'code')"
                          >
                            <template #prepend><v-icon icon="mdi-redo-variant" /></template>
                            <v-list-item-title>重新匹配</v-list-item-title>
                          </v-list-item>
                          <v-list-item
                            base-color="error"
                            :disabled="Boolean(action) || Boolean(retrying) || deleteSubmitting"
                            @click="askDelete(row.item)"
                          >
                            <template #prepend><v-icon icon="mdi-trash-can-outline" /></template>
                            <v-list-item-title>删除</v-list-item-title>
                          </v-list-item>
                        </v-list>
                      </v-menu>
                    </v-btn>
                  </div>
                  <div class="ra-metadata num">
                    <v-chip v-if="row.item.stage" size="x-small" variant="tonal">{{ row.item.stage }}</v-chip>
                    <span v-if="row.item.code">{{ row.item.code }}</span>
                    <time :datetime="fullTime(row.item.updated_at)" :title="fullTime(row.item.updated_at)">{{ formatTime(row.item.updated_at) }}</time>
                  </div>
                </div>
              </article>
            </td>
          </tr>
        </template>
      </tbody>
    </v-table>

    <footer v-if="status && filtered.length" class="ra-pagination">
      <template v-if="viewMode === 'folder'">
        <span class="ra-folder-mode-note">
          <v-icon icon="mdi-folder-multiple-outline" size="16" />
          按下载目录归组 · 点击文件夹展开或收起
        </span>
        <v-btn
          class="ra-folder-batch-btn"
          size="small"
          variant="tonal"
          color="primary"
          rounded="pill"
          prepend-icon="mdi-chevron-up"
          :disabled="!expandedFolderCount"
          @click="collapseAllFolders"
        >收起全部</v-btn>
        <v-btn
          class="ra-folder-batch-btn"
          size="small"
          variant="tonal"
          color="primary"
          rounded="pill"
          prepend-icon="mdi-chevron-down"
          :disabled="allFoldersExpanded"
          @click="expandAllFolders"
        >展开全部</v-btn>
        <v-spacer />
        <span class="ra-pagination-summary">{{ rangeText }}</span>
      </template>
      <template v-else>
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
      </template>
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
                hint="按番号在已启用的刮削源中重新获取标题、演员、标签、NFO 和封面"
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
                <div class="ra-candidates">
                  <article v-for="c in candidates" :key="`${c.provider}:${c.movie_id}`" class="ra-candidate-card">
                    <div class="ra-candidate-cover">
                      <img v-if="candidateCover(c)" :src="candidateCover(c)" alt="" loading="lazy" referrerpolicy="no-referrer" @error="candidateCoverFailed[candidateCover(c)] = true">
                      <div v-else class="ra-candidate-cover-empty"><v-icon icon="mdi-filmstrip" size="36" /></div>
                    </div>
                    <div class="ra-candidate-body">
                      <div class="ra-candidate-head">
                        <h3 class="ra-candidate-title">{{ c._detail?.title || c.title || c.movie_id }}</h3>
                        <v-btn size="small" color="primary" variant="tonal" :loading="matchSubmitting" @click="chooseCandidate(c)">用此结果</v-btn>
                      </div>
                      <div class="ra-candidate-facts">
                        <span>番号：{{ c._detail?.movie_id || c.number || c.movie_id }}</span>
                        <span>来源：{{ c.provider }}</span>
                        <span v-if="c._detail?.date || c.date">日期：{{ c._detail?.date || c.date }}</span>
                        <span v-if="c._detail?.duration">时长：{{ c._detail.duration }} 分钟</span>
                        <span v-if="c._detail?.maker">片商：{{ c._detail.maker }}</span>
                        <span v-if="c._detail?.label">厂牌：{{ c._detail.label }}</span>
                        <span v-if="c._detail?.series">系列：{{ c._detail.series }}</span>
                        <span v-if="c._detail?.director">导演：{{ c._detail.director }}</span>
                      </div>
                      <div v-if="c._detailState === 'loading'" class="ra-candidate-loading">
                        <v-progress-circular indeterminate size="16" width="2" /> 正在读取并翻译标题、简介、演员和标签…
                      </div>
                      <template v-else-if="c._detailState === 'ready'">
                        <p v-if="c._detail.plot" class="ra-candidate-plot">{{ c._detail.plot }}</p>
                        <p v-else class="ra-candidate-muted">该来源未提供简介</p>
                        <p v-if="candidateActors(c).length" class="ra-candidate-line"><b>演员：</b>{{ candidateActors(c).join('、') }}</p>
                        <p v-else class="ra-candidate-muted">该来源未提供演员</p>
                        <div v-if="c._detail.tags?.length" class="ra-candidate-tags">
                          <span v-for="tag in c._detail.tags" :key="tag" class="ra-candidate-tag">{{ tag }}</span>
                        </div>
                        <p v-if="c._detail.localization === 'partial'" class="ra-candidate-muted">
                          部分日文暂未翻译成功，重新打开此候选会重试。
                        </p>
                      </template>
                      <div v-else-if="c._detailState === 'error'" class="ra-candidate-error">
                        详情读取失败：{{ c._detailError }}
                        <v-btn size="x-small" variant="text" color="primary" @click="loadCandidateDetail(c, searchSeq)">重试</v-btn>
                      </div>
                    </div>
                  </article>
                </div>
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
            请选择是否同时删除下载源和媒体库文件。不勾选“删除媒体库文件”时，独占的作品目录会从媒体库移入恢复区，不会被销毁；仍被其他记录引用的目录会保留。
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
            不勾选任何文件时，下载源不动；独占的媒体库目录会移入同级的隐藏目录 <code>.raccoonadult-recovery</code>，不再出现在 Emby/飞牛媒体库中。恢复区文件目前需要从磁盘手动取回。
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

    <v-dialog :model-value="Boolean(orphanConfirm)" max-width="560" @update:model-value="v => { if (!v) orphanConfirm = null }">
      <v-card v-if="orphanConfirm" rounded="lg">
        <v-card-title class="text-subtitle-1 font-weight-bold">把未登记残留目录移入恢复区？</v-card-title>
        <v-card-text>
          <p class="mb-2">{{ orphanConfirm.binding_name }} / {{ orphanConfirm.name }}（{{ orphanConfirm.file_count }} 个文件）会从媒体库移出，不再出现在 Emby/飞牛中。</p>
          <p class="text-medium-emphasis mb-0">文件不会被删除，可在媒体库根目录同级的 <code>.raccoonadult-recovery</code> 中取回。本操作不会改动下载源或其他记录。</p>
        </v-card-text>
        <v-card-actions class="pa-4 pt-0">
          <v-spacer />
          <v-btn variant="text" :disabled="Boolean(orphanBusy)" @click="orphanConfirm = null">取消</v-btn>
          <v-btn
            color="warning"
            variant="flat"
            prepend-icon="mdi-folder-move-outline"
            :loading="orphanBusy === 'quarantine:' + orphanConfirm.code"
            @click="repairOrphan(orphanConfirm)"
          >移入恢复区</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-dialog :model-value="Boolean(orphanDeleteConfirm)" max-width="580" :persistent="Boolean(orphanBusy)" @update:model-value="v => { if (!v) orphanDeleteConfirm = null }">
      <v-card v-if="orphanDeleteConfirm" rounded="lg">
        <v-card-title class="text-subtitle-1 font-weight-bold">永久删除这个未登记残留目录？</v-card-title>
        <v-card-text>
          <p class="mb-2">{{ orphanDeleteConfirm.binding_name }} / {{ orphanDeleteConfirm.name }}（{{ orphanDeleteConfirm.video_count }} 个视频 / {{ orphanDeleteConfirm.file_count }} 个文件）将从磁盘永久删除。</p>
          <div class="text-caption text-medium-emphasis mb-2 ra-orphan-path" :title="orphanDeleteConfirm.lib_dir">{{ orphanDeleteConfirm.lib_dir }}</div>
          <p class="text-error mb-2">此操作不可恢复，不会移入恢复区。只删除该媒体库残留目录，不改动下载源、Transmission 任务、其他媒体库目录或刮削记录。</p>
        </v-card-text>
        <v-card-actions class="pa-4 pt-0">
          <v-spacer />
          <v-btn variant="text" :disabled="Boolean(orphanBusy)" @click="orphanDeleteConfirm = null">取消</v-btn>
          <v-btn
            color="error"
            variant="flat"
            prepend-icon="mdi-delete-forever-outline"
            :loading="orphanBusy === 'delete:' + orphanDeleteConfirm.code"
            :disabled="Boolean(orphanBusy)"
            @click="deleteOrphan(orphanDeleteConfirm)"
          >确认永久删除</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-snackbar v-model="toast.show" :color="toast.color" :timeout="3200" location="bottom">
      {{ toast.text }}
    </v-snackbar>
  </section>
</template>

<style scoped>
.ra-page{display:flex;flex-direction:column;gap:.75rem;min-inline-size:0;min-block-size:0;flex:0 0 auto;overflow:hidden;padding:4px 2px 0;block-size:calc(100vh - 112px);block-size:calc(100dvh - 112px)}
.ra-page--compact{block-size:min(76vh,760px);max-height:76vh;overflow:hidden;padding-inline:2px}
.ra-toolbar{flex:0 0 auto;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:.75rem}
.ra-heading{flex:1 1 20rem;min-inline-size:0}
.ra-count-line{display:flex;align-items:center;flex-wrap:wrap;gap:8px 10px;margin-top:6px;margin-inline-start:4px}
.ra-count-chip{font-variant-numeric:tabular-nums}
.ra-run-button{min-block-size:36px;block-size:36px;padding-inline:1rem;font-size:.88rem;font-weight:700;letter-spacing:0;text-transform:none;box-shadow:0 4px 14px rgba(var(--v-theme-primary),.32)}
.ra-run-button.v-btn--variant-flat:not(.v-btn--disabled){background:rgb(var(--v-theme-primary))!important;color:rgb(var(--v-theme-on-primary))!important}
.ra-run-button.v-btn--disabled{box-shadow:none;opacity:.55}
.ra-run-note{font-size:.8rem;line-height:1.5;color:rgba(var(--v-theme-on-surface),.82)}
.ra-tools{display:flex;align-items:center;justify-content:flex-end;flex-wrap:nowrap;gap:.25rem;min-inline-size:0;flex:0 1 auto}
.ra-search{inline-size:clamp(12rem,24vw,24rem);flex:0 1 auto;margin-inline-end:.5rem}
.ra-search :deep(.v-field){border:1px solid var(--mp-reading-border,rgba(var(--v-theme-on-surface),.14))!important;border-radius:9999px;background:var(--mp-reading-surface,rgba(var(--v-theme-surface),.72))!important;box-shadow:none!important;min-block-size:2.625rem}
[data-theme="glass"] .ra-search :deep(.v-field){-webkit-backdrop-filter:none!important;backdrop-filter:none!important;background-image:none!important}
.ra-search :deep(.v-field__outline),.ra-search :deep(.v-field__overlay){display:none}
.ra-search :deep(.v-field__prepend-inner){color:rgba(var(--v-theme-on-surface),.45)}
[data-theme="glass"] .ra-search :deep(.v-field__prepend-inner),[data-theme="glass"] .ra-search :deep(input::placeholder){color:var(--mp-muted-fg,rgba(var(--v-theme-on-surface),.62))!important;opacity:1}
.ra-tool-button{flex:0 0 auto}
[data-theme="glass"] .ra-page .ra-tool-button{border:1px solid var(--mp-reading-border,rgba(var(--v-theme-on-surface),.14));background:var(--mp-reading-surface,rgba(var(--v-theme-surface),.62))!important}
.ra-menu-count{margin-inline-start:auto;padding-inline-start:1rem;font-size:.78rem;font-variant-numeric:tabular-nums;color:rgba(var(--v-theme-on-surface),.55)}
.ra-page .ra-history-table{flex:1 1 auto;min-block-size:140px;overflow:auto;scrollbar-gutter:stable;overscroll-behavior:contain;color:rgba(var(--v-theme-on-surface),.92);border:var(--app-grouped-list-border,1px solid rgba(var(--v-theme-on-surface),.1));border-radius:var(--app-surface-radius,16px);background:var(--app-grouped-list-background,rgba(var(--v-theme-surface),.62));box-shadow:var(--app-card-rest-shadow,none);backdrop-filter:var(--app-grouped-list-backdrop-filter,none);-webkit-backdrop-filter:var(--app-grouped-list-backdrop-filter,none)}
[data-theme="glass"] .ra-page .ra-history-table{border:1px solid var(--glass-border)!important;background:var(--glass-v3-card-background)!important;box-shadow:var(--glass-v3-surface-edge,inset 0 1px 0 var(--glass-highlight)),var(--glass-v3-shadow)!important;backdrop-filter:var(--glass-native-surface-backdrop-filter)!important;-webkit-backdrop-filter:var(--glass-native-surface-backdrop-filter)!important}
.ra-page .ra-history-table :deep(.v-table__wrapper){padding-inline:0;border-radius:inherit}
.ra-page .ra-history-table :deep(table){table-layout:fixed;inline-size:100%}
.ra-page .ra-history-table :deep(tbody > tr > td){padding:0!important;border:0!important;block-size:auto!important;background:transparent!important}
.ra-page .ra-history-table :deep(tbody > tr:hover > td){background:transparent!important}
.ra-history-table--loading{display:flex;align-items:center;justify-content:center;min-block-size:220px}
.ra-loading{display:flex;align-items:center;justify-content:center;gap:12px;padding:64px 16px;color:rgba(var(--v-theme-on-surface),var(--v-medium-emphasis-opacity))}
.ra-empty{flex:1 1 auto;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;min-block-size:260px;padding:36px 20px;border:var(--app-grouped-list-border,1px solid rgba(var(--v-theme-on-surface),.1));border-radius:var(--app-surface-radius,16px);background:var(--app-grouped-list-background,rgba(var(--v-theme-surface),.62));box-shadow:var(--app-card-rest-shadow,none);backdrop-filter:var(--app-grouped-list-backdrop-filter,none);-webkit-backdrop-filter:var(--app-grouped-list-backdrop-filter,none);color:rgba(var(--v-theme-on-surface),.76);text-align:center}
[data-theme="glass"] .ra-page .ra-empty{border:1px solid var(--glass-border)!important;background:var(--glass-v3-card-background)!important;box-shadow:var(--glass-v3-surface-edge,inset 0 1px 0 var(--glass-highlight)),var(--glass-v3-shadow)!important;backdrop-filter:var(--glass-native-surface-backdrop-filter)!important;-webkit-backdrop-filter:var(--glass-native-surface-backdrop-filter)!important}
.ra-empty-title{font-size:1.05rem;font-weight:600;color:rgba(var(--v-theme-on-surface),.86)}
.ra-empty-text{font-size:.85rem;max-inline-size:30rem;line-height:1.6}
.ra-group-row{background:transparent}
.ra-folder-head{appearance:none;-webkit-appearance:none;display:flex;align-items:center;flex-wrap:wrap;gap:.55rem .75rem;inline-size:100%;min-inline-size:0;min-block-size:4.2rem;padding:.625rem 1rem;border:0;border-block-end:1px solid var(--mp-list-row-divider,rgba(var(--v-theme-on-surface),.08));border-radius:0;background-color:var(--mp-list-group-bg,rgba(var(--v-theme-on-surface),.06));background-image:linear-gradient(90deg,rgba(var(--v-theme-primary),.12),rgba(var(--v-theme-primary),.025) 55%,transparent);color:inherit;font:inherit;text-align:start;cursor:pointer;transition:background-color .15s ease,box-shadow .15s ease}
.ra-folder-head:hover{background-color:rgba(var(--v-theme-primary),.09);box-shadow:inset 0 0 0 1px rgba(var(--v-theme-primary),.24)}
.ra-folder-head:focus-visible{outline:2px solid rgb(var(--v-theme-primary));outline-offset:-3px}
.ra-folder-head--history{background-image:linear-gradient(90deg,rgba(var(--v-theme-warning),.11),rgba(var(--v-theme-warning),.025) 55%,transparent)}
.ra-folder-head--history:hover{background-color:rgba(var(--v-theme-warning),.06)}
.ra-folder-chevron{display:inline-flex;align-items:center;justify-content:center;flex:0 0 1.75rem;inline-size:1.75rem;block-size:1.75rem;border-radius:50%;background:rgba(var(--v-theme-primary),.13);color:rgba(var(--v-theme-on-surface),.86);transition:background-color .15s ease}
.ra-folder-head:hover .ra-folder-chevron{background:rgba(var(--v-theme-primary),.22)}
.ra-folder-glyph{display:inline-flex;align-items:center;justify-content:center;flex:0 0 2.75rem;inline-size:2.75rem;block-size:2.75rem;border-radius:.75rem;background:rgba(var(--v-theme-primary),.12);box-shadow:inset 0 0 0 1px rgba(var(--v-theme-primary),.08)}
.ra-folder-head--history .ra-folder-glyph{background:rgba(var(--v-theme-warning),.13);box-shadow:inset 0 0 0 1px rgba(var(--v-theme-warning),.12)}
.ra-folder-main{display:flex;flex:1 1 18rem;flex-direction:column;gap:.25rem;min-inline-size:0}
.ra-folder-title-line{display:flex;align-items:center;flex-wrap:wrap;gap:.3rem .5rem;min-inline-size:0}
.ra-folder-name{overflow-wrap:anywhere;font-size:var(--mp-text-title,1rem);font-weight:650;line-height:1.4;color:rgba(var(--v-theme-on-surface),.92)}
.ra-folder-path{min-inline-size:0;font-size:.78rem;line-height:1.5;overflow-wrap:anywhere;color:rgba(var(--v-theme-on-surface),.7)}
.ra-folder-stats{display:flex;align-items:center;flex-wrap:wrap;gap:.3rem .75rem;margin-inline-start:auto;font-size:.75rem;line-height:1.5;font-variant-numeric:tabular-nums;color:rgba(var(--v-theme-on-surface),.78)}
.ra-folder-stat{display:inline-flex;align-items:center;gap:.22rem;white-space:nowrap}
.ra-folder-mode-note{display:inline-flex;align-items:center;gap:.35rem;font-size:.8rem;color:rgba(var(--v-theme-on-surface),.78)}
.ra-folder-batch-btn{letter-spacing:0}
.ra-folder-batch-btn.v-btn--disabled{opacity:.55}
.ra-page .ra-record{display:grid;grid-template-columns:36px minmax(16rem,32rem) minmax(0,1fr) minmax(14rem,19rem);align-items:center;gap:.75rem;min-inline-size:0;padding:.625rem 1rem;border:0;border-block-end:1px solid var(--mp-list-row-divider,rgba(var(--v-theme-on-surface),.08));border-radius:0;background:transparent;box-shadow:none;transition:background-color .15s ease}
.ra-page .ra-record:hover{background:var(--mp-list-row-hover,rgba(var(--v-theme-on-surface),.04))}
.ra-page .ra-record-row--nested .ra-record{padding-inline-start:3rem;background:rgba(var(--v-theme-on-surface),.012)}
.ra-page .ra-record-row--nested .ra-record:hover{background:var(--mp-list-row-hover,rgba(var(--v-theme-on-surface),.04))}
.ra-row-state{grid-column:1;grid-row:1;display:flex;align-items:center;justify-content:center;min-block-size:36px}
.ra-cell{grid-column:2;grid-row:1;display:flex;align-items:center;gap:.625rem;min-inline-size:0;padding-block:.375rem}
.ra-poster-frame{overflow:hidden;flex:0 0 2.625rem;inline-size:2.625rem;block-size:3.9375rem;max-inline-size:2.625rem;max-block-size:3.9375rem;min-inline-size:2.625rem;min-block-size:3.9375rem;background:rgba(var(--v-theme-on-surface),.08)}
.ra-poster-image{display:block;inline-size:100%;block-size:100%;object-fit:cover;object-position:center;user-select:none}
.ra-poster-placeholder{display:flex;align-items:center;justify-content:center;inline-size:100%;block-size:100%;color:rgba(var(--v-theme-on-surface),.5);background:linear-gradient(145deg,rgba(var(--v-theme-primary),.24),rgba(var(--v-theme-primary),.05))}
.ra-identity{display:flex;flex-direction:column;gap:.375rem;min-inline-size:0}
.ra-identity strong,.ra-identity small{overflow:hidden;text-overflow:ellipsis}
.ra-page .ra-identity strong{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow-wrap:anywhere;white-space:normal;font-size:var(--mp-text-title,1rem);line-height:1.35}
.ra-identity small{white-space:nowrap;color:rgba(var(--v-theme-on-surface),var(--v-medium-emphasis-opacity))}
.ra-paths{grid-column:3;grid-row:1;display:grid;grid-template-columns:.75rem max-content minmax(0,1fr);column-gap:.625rem;row-gap:10px;align-content:center;min-inline-size:0;--ra-node-offset:calc(.675rem - 4.5px);--ra-path-gap:10px}
.ra-path{display:contents;font-size:var(--mp-text-body,.875rem)}
.ra-path-node{position:relative;align-self:stretch;justify-self:center;inline-size:.5625rem}
.ra-path-node::before{position:absolute;box-sizing:border-box;border:1.5px solid rgba(var(--v-theme-on-surface),var(--v-medium-emphasis-opacity));border-radius:50%;block-size:.5625rem;content:'';inline-size:.5625rem;inset-block-start:var(--ra-node-offset);inset-inline-start:0}
.ra-path--destination .ra-path-node::before{border-color:rgb(var(--v-theme-primary));background:rgb(var(--v-theme-primary))}
.ra-path--linked .ra-path-node::after{position:absolute;background:rgba(var(--v-theme-on-surface),.2);content:'';inline-size:1px;inset-block:calc(var(--ra-node-offset) + 12px) calc(3px - var(--ra-path-gap) - var(--ra-node-offset));inset-inline-start:4px}
.ra-storage{align-self:start;margin-block-start:.1rem;padding-block:.1rem;padding-inline:.4rem;border-radius:.25rem;background:var(--mp-muted,rgba(var(--v-theme-on-surface),.08));color:var(--mp-muted-fg,rgba(var(--v-theme-on-surface),.7));font-size:var(--mp-text-caption,.75rem);line-height:1.5;white-space:nowrap}
.ra-path-text{min-inline-size:0;color:rgba(var(--v-theme-on-surface),var(--v-medium-emphasis-opacity));white-space:normal;overflow-wrap:anywhere;line-height:1.5}
.ra-path--error .ra-storage{color:rgb(var(--v-theme-error))}
.ra-path--error .ra-path-text{color:rgba(var(--v-theme-error),.9)}
.ra-choice{grid-column:1 / -1;display:flex;flex-direction:column;gap:.5rem;padding:.65rem .75rem;border:1px solid rgba(var(--v-theme-warning),.35);border-radius:10px;background:rgba(var(--v-theme-warning),.06);min-inline-size:0}
.ra-choice-title{display:flex;align-items:center;gap:.35rem;font-size:.86rem;font-weight:650;color:rgba(var(--v-theme-on-surface),.92)}
.ra-choice-reason{font-size:.8rem;line-height:1.55;color:rgba(var(--v-theme-on-surface),.8);overflow-wrap:anywhere}
.ra-choice-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(14rem,1fr));gap:.5rem .9rem;min-inline-size:0}
.ra-choice-grid>div,.ra-choice-peers{display:flex;flex-direction:column;gap:.25rem;min-inline-size:0}
.ra-choice-grid strong,.ra-choice-peers strong{font-size:.76rem;color:rgba(var(--v-theme-on-surface),.72)}
.ra-choice-file{font-size:.78rem;line-height:1.45;overflow-wrap:anywhere;color:rgba(var(--v-theme-on-surface),.86)}
.ra-choice-file small{display:block;font-size:.7rem;color:rgba(var(--v-theme-on-surface),.58);word-break:break-all}
.ra-choice-actions{display:flex;flex-wrap:wrap;gap:.4rem;margin-block-start:.15rem}
.ra-choice-actions .v-btn{text-transform:none;letter-spacing:0}
.ra-integrity{grid-column:1 / -1;display:flex;flex-direction:column;gap:.35rem;padding:.6rem .75rem;border:1px solid rgba(var(--v-theme-warning),.3);border-radius:10px;background:rgba(var(--v-theme-warning),.05);min-inline-size:0}
.ra-integrity-title{display:flex;align-items:center;gap:.35rem;font-size:.83rem;font-weight:650;color:rgba(var(--v-theme-on-surface),.92)}
.ra-integrity-row{font-size:.78rem;line-height:1.5;color:rgba(var(--v-theme-on-surface),.82);overflow-wrap:anywhere;word-break:break-word}
.ra-facts{grid-column:4;grid-row:1;display:flex;flex-direction:column;gap:.5rem;min-inline-size:0}
.ra-status{display:flex;align-items:center;justify-content:space-between;gap:.5rem}
.ra-metadata{display:grid;grid-template-columns:max-content max-content minmax(0,1fr);align-items:center;gap:.5rem;min-inline-size:0;font-size:var(--mp-text-subbody,.82rem);color:rgba(var(--v-theme-on-surface),var(--v-medium-emphasis-opacity))}
.ra-metadata time{grid-column:3;min-inline-size:max-content;text-align:end;white-space:nowrap}
.ra-record--pending .ra-identity strong{font-weight:600}
.ra-delete-option{margin-bottom:14px}
.ra-delete-path{margin:4px 0 0 32px;padding:8px 10px;border-radius:8px;background:rgba(var(--v-theme-on-surface),.05);font-size:.78rem;line-height:1.5;overflow-wrap:anywhere;color:rgba(var(--v-theme-on-surface),.78)}
.ra-pagination{flex:0 0 auto;display:flex;align-items:center;flex-wrap:wrap;gap:.75rem}
.ra-page-size{flex:0 0 100px;inline-size:100px}
.ra-page-size :deep(.v-field){border:0!important;border-radius:9999px;background:rgba(var(--v-theme-surface-variant),.04)!important;box-shadow:none!important;min-block-size:2.625rem}
.ra-page-size :deep(.v-field__outline),.ra-page-size :deep(.v-field__overlay){display:none}
.ra-pagination-summary{font-size:.82rem;color:rgba(var(--v-theme-on-surface),.82)}
.ra-candidates{display:grid;gap:.75rem;max-height:min(62vh,42rem);overflow:auto;padding:.125rem 2px .25rem}
.ra-candidate-card{display:grid;grid-template-columns:7.5rem minmax(0,1fr);gap:1rem;padding:1rem;border-radius:.85rem;background:rgba(var(--v-theme-on-surface),.035);box-shadow:inset 0 0 0 1px rgba(var(--v-theme-on-surface),.1)}
.ra-candidate-cover{aspect-ratio:3/4;align-self:start;overflow:hidden;border-radius:.6rem;background:rgba(var(--v-theme-on-surface),.07);box-shadow:0 2px 10px rgba(0,0,0,.13)}
.ra-candidate-cover img{display:block;inline-size:100%;block-size:100%;object-fit:contain}
.ra-candidate-cover-empty{display:flex;align-items:center;justify-content:center;inline-size:100%;block-size:100%;color:rgba(var(--v-theme-on-surface),.45)}
.ra-candidate-body{display:flex;flex-direction:column;gap:.55rem;min-inline-size:0}
.ra-candidate-head{display:flex;align-items:flex-start;gap:.75rem;justify-content:space-between}
.ra-candidate-title{margin:0;font-size:1rem;font-weight:650;line-height:1.55;letter-spacing:0;white-space:normal;overflow-wrap:anywhere;color:rgba(var(--v-theme-on-surface),.92)}
.ra-candidate-facts{display:flex;flex-wrap:wrap;gap:.25rem .85rem;font-size:.79rem;line-height:1.55;color:rgba(var(--v-theme-on-surface),.72)}
.ra-candidate-loading{display:flex;align-items:center;gap:.45rem;font-size:.8rem;color:rgba(var(--v-theme-on-surface),.65)}
.ra-candidate-plot,.ra-candidate-line,.ra-candidate-muted{margin:0;font-size:.86rem;line-height:1.65;white-space:pre-wrap;overflow-wrap:anywhere;color:rgba(var(--v-theme-on-surface),.84)}
.ra-candidate-muted{color:rgba(var(--v-theme-on-surface),.58)}
.ra-candidate-tags{display:flex;flex-wrap:wrap;gap:.35rem}
.ra-candidate-tag{padding:.12rem .5rem;border-radius:999px;font-size:.74rem;line-height:1.5;background:rgba(var(--v-theme-primary),.11);color:rgba(var(--v-theme-on-surface),.82)}
.ra-candidate-error{font-size:.8rem;line-height:1.55;color:rgba(var(--v-theme-error),.9)}
@media (max-width:600px){
  .ra-candidate-card{grid-template-columns:5.25rem minmax(0,1fr);gap:.65rem;padding:.7rem}
  .ra-candidate-head{flex-wrap:wrap;gap:.5rem}
}
@media (max-width:1100px){
  .ra-page .ra-record{grid-template-columns:32px minmax(12rem,32rem) minmax(0,1fr) minmax(14rem,19rem);gap:.625rem}
}
@media (max-width:900px){
  .ra-run-note{display:none}
  .ra-search{inline-size:min(60vw,20rem)}
  .ra-pagination :deep(.v-pagination){margin-inline-start:0}
}
@media (max-width:760px){
  .ra-tools{inline-size:100%;justify-content:flex-end}
  .ra-search{flex:1 1 10rem;inline-size:auto}
  .ra-page .ra-record{grid-template-columns:28px minmax(0,1fr) auto;row-gap:.5rem;padding:.55rem .75rem}
  .ra-row-state{align-self:start;min-block-size:24px;padding-block-start:.15rem}
  .ra-cell{grid-column:2;grid-row:1}
  .ra-facts{grid-column:3;grid-row:1;align-self:start}
  .ra-paths{grid-column:2 / 4;grid-row:2}
  .ra-page .ra-record-row--nested .ra-record{padding-inline-start:1.75rem}
  .ra-folder-stats{margin-inline-start:0;inline-size:100%}
}
/* 无记录目录是待判断的异常，不伪装成普通历史记录或完成项。 */
.ra-orphans{margin:0 0 12px;border-color:rgba(var(--v-theme-warning),.38);background:rgba(var(--v-theme-warning),.045)}
.ra-orphans-head{display:flex;align-items:flex-start;gap:10px;padding:12px 14px;border-bottom:1px solid rgba(var(--v-theme-warning),.16)}
.ra-orphans-head>div{flex:1 1 auto;min-inline-size:0}
.ra-orphan-row{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px 14px;padding:11px 14px}
.ra-orphan-row+.ra-orphan-row{border-top:1px solid rgba(var(--v-theme-on-surface),.08)}
.ra-orphan-info{flex:1 1 210px;min-inline-size:0}
.ra-orphan-path{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ra-orphan-actions{display:flex;align-items:center;flex-wrap:wrap;gap:6px}
@media (max-width:520px){
  .ra-poster-frame{flex-basis:2.25rem;inline-size:2.25rem;block-size:3.375rem;max-inline-size:2.25rem;max-block-size:3.375rem;min-inline-size:2.25rem;min-block-size:3.375rem}
  .ra-identity strong{font-size:.92rem}
  .ra-path-text{font-size:.8rem}
}
</style>
