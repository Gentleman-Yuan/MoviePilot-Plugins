import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { _ as _export_sfc } from './_plugin-vue_export-helper-pcqpp-6-.js';

// Small pure helpers behind ScrapeDashboard's request lifecycle.  Keeping the
// ordering and stop-message rules here makes the race behaviour testable with
// plain Node, without mounting the Vuetify component.

function createRequestGate() {
  let generation = 0;
  return {
    begin() {
      generation += 1;
      return generation
    },
    invalidate() {
      generation += 1;
    },
    isCurrent(token) {
      return token === generation
    },
  }
}

// 插件接口可能直接返回 {success:false,...}，也可能被宿主包装成 resolved value。
// 失败信封必须先抛错，不能解包成 null 后被当作一次成功的空操作。
function unwrapDashboardResponse(response) {
  if (response == null) return undefined
  if (response && response.success !== undefined) {
    if (response.success === false) {
      const message = typeof response.message === 'string' && response.message
        ? response.message : '操作未完成';
      throw new Error(message)
    }
    if (response.data !== undefined) return response.data
  }
  return response.data ?? response
}

// Current backends expose status.task_kind and let /stop cancel a manual
// worker cooperatively.  An older backend has no task_kind and its manual
// worker ignores the stop flag even though /stop still answers
// {stopped:true}; in that legacy case never present it as a successful stop.
function stopFeedback(response, manualStopUnsupported = false) {
  const stopped = response?.stopped === true;
  const message = typeof response?.message === 'string' ? response.message : '';
  if (manualStopUnsupported) {
    return {
      text: '当前后端不支持停止手动匹配，请等待任务完成。',
      color: 'info',
      stopped: false,
    }
  }
  const text = message || (stopped ? '已请求停止' : '当前没有正在运行的任务');
  return {
    text,
    color: stopped ? 'success' : (text.includes('尚未初始化') ? 'error' : 'info'),
    stopped,
  }
}

// Pure folder view model for ScrapeDashboard.  A folder is the configured
// download binding that owns a record, never a status or a guessed title.
// Historical records whose binding no longer exists stay visible in their own
// group; they are never merged into a current directory with the same name.

const EMPTY_COUNTS = () => ({
  failed: 0, unsupported: 0, pending: 0, done: 0, unknown: 0,
});

function text(value) {
  return value == null ? '' : String(value).trim()
}

function cleanRoot(value) {
  const raw = text(value);
  return raw.length > 1 ? raw.replace(/[\\/]+$/, '') : raw
}

function basename(path) {
  const parts = cleanRoot(path).replace(/\\/g, '/').split('/').filter(Boolean);
  return parts.pop() || ''
}

/**
 * Group records by their active binding ID, preserving the directory order
 * configured in MoviePilot and the sort order of records inside each group.
 * Records without a matching active binding are grouped separately by their
 * historical binding ID so unrelated old directories are never mixed.
 */
function buildFolderGroups(items, bindings) {
  const records = Array.isArray(items) ? items : [];
  const active = new Map();
  for (const binding of Array.isArray(bindings) ? bindings : []) {
    const id = text(binding?.id);
    if (id && !active.has(id)) active.set(id, { binding, order: active.size });
  }

  const groups = new Map();
  for (const item of records) {
    const bindingId = text(item?.binding_id);
    const configured = bindingId ? active.get(bindingId) : null;
    const key = configured
      ? `binding:${bindingId}`
      : `history:${bindingId || 'unbound'}`;
    let group = groups.get(key);
    if (!group) {
      const root = configured ? cleanRoot(configured.binding.download_root) : '';
      const name = configured
        ? text(configured.binding.name) || basename(root) || bindingId
        : text(item?.binding_name) || (bindingId ? '历史目录' : '未绑定目录');
      group = {
        key,
        binding_id: bindingId,
        name,
        root,
        bound: Boolean(configured),
        order: configured ? configured.order : Number.MAX_SAFE_INTEGER,
        counts: EMPTY_COUNTS(),
        items: [],
      };
      groups.set(key, group);
    }
    group.items.push(item);
    const status = text(item?.status);
    const bucket = ['failed', 'unsupported', 'pending', 'done'].includes(status)
      ? status : 'unknown';
    group.counts[bucket] += 1;
  }

  return [...groups.values()].sort((a, b) => {
    if (a.bound !== b.bound) return a.bound ? -1 : 1
    return a.order - b.order || a.key.localeCompare(b.key)
  })
}

/**
 * Turn folder groups into table rows.  Every folder gets a disclosure row;
 * its records are emitted only while that folder is expanded.  The table can
 * therefore stay lightweight when collapsed and poster loading can follow the
 * rows that are actually visible.  `expandedKeys` is never mutated here.
 */
function buildFolderRows(groups, expandedKeys) {
  const expanded = expandedKeys instanceof Set
    ? expandedKeys
    : new Set(Array.isArray(expandedKeys) ? expandedKeys : []);
  const rows = [];
  for (const group of Array.isArray(groups) ? groups : []) {
    const key = text(group?.key);
    if (!key) continue
    const open = expanded.has(key);
    rows.push({
      kind: 'group',
      key: `folder:${key}`,
      folder: true,
      expanded: open,
      group,
    });
    if (!open) continue
    for (const item of Array.isArray(group.items) ? group.items : []) {
      rows.push({
        kind: 'item',
        key: `folder:${key}:${text(item?.key)}`,
        folderKey: key,
        item,
      });
    }
  }
  return rows
}

const {createElementVNode:_createElementVNode,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,Fragment:_Fragment,openBlock:_openBlock$1,createElementBlock:_createElementBlock,createCommentVNode:_createCommentVNode,resolveComponent:_resolveComponent,withCtx:_withCtx,createVNode:_createVNode,createBlock:_createBlock$1,mergeProps:_mergeProps,renderList:_renderList,normalizeClass:_normalizeClass,withKeys:_withKeys,unref:_unref} = await importShared('vue');


const _hoisted_1 = { class: "ra-toolbar" };
const _hoisted_2 = { class: "ra-heading" };
const _hoisted_3 = { class: "ra-count-line" };
const _hoisted_4 = ["title"];
const _hoisted_5 = { class: "ra-tools" };
const _hoisted_6 = { class: "ra-menu-count" };
const _hoisted_7 = { class: "font-weight-medium" };
const _hoisted_8 = { class: "ra-orphans-head" };
const _hoisted_9 = { class: "font-weight-medium" };
const _hoisted_10 = { class: "ra-orphan-info" };
const _hoisted_11 = { class: "font-weight-medium" };
const _hoisted_12 = { class: "text-medium-emphasis" };
const _hoisted_13 = { class: "text-caption text-medium-emphasis" };
const _hoisted_14 = ["title"];
const _hoisted_15 = { class: "ra-orphan-actions" };
const _hoisted_16 = { class: "ra-loading" };
const _hoisted_17 = {
  key: 6,
  class: "ra-empty"
};
const _hoisted_18 = { class: "ra-empty-title" };
const _hoisted_19 = { class: "ra-empty-text" };
const _hoisted_20 = {
  key: 0,
  class: "ra-group-row"
};
const _hoisted_21 = ["aria-expanded", "aria-label", "title", "onClick"];
const _hoisted_22 = {
  class: "ra-folder-chevron",
  "aria-hidden": "true"
};
const _hoisted_23 = {
  class: "ra-folder-glyph",
  "aria-hidden": "true"
};
const _hoisted_24 = { class: "ra-folder-main" };
const _hoisted_25 = { class: "ra-folder-title-line" };
const _hoisted_26 = { class: "ra-folder-name" };
const _hoisted_27 = ["title"];
const _hoisted_28 = {
  key: 1,
  class: "ra-folder-path"
};
const _hoisted_29 = {
  class: "ra-folder-stats",
  "aria-label": "该目录的刮削状态"
};
const _hoisted_30 = ["title"];
const _hoisted_31 = { class: "ra-cell" };
const _hoisted_32 = { class: "ra-poster-frame rounded-md" };
const _hoisted_33 = ["src"];
const _hoisted_34 = {
  key: 1,
  class: "ra-poster-placeholder",
  "aria-hidden": "true"
};
const _hoisted_35 = { class: "ra-identity" };
const _hoisted_36 = ["title"];
const _hoisted_37 = ["title"];
const _hoisted_38 = { class: "ra-paths" };
const _hoisted_39 = ["title"];
const _hoisted_40 = { class: "ra-storage" };
const _hoisted_41 = { class: "ra-path-text" };
const _hoisted_42 = ["title"];
const _hoisted_43 = { class: "ra-storage" };
const _hoisted_44 = { class: "ra-path-text" };
const _hoisted_45 = {
  key: 0,
  class: "ra-choice"
};
const _hoisted_46 = { class: "ra-choice-title" };
const _hoisted_47 = { class: "ra-choice-reason" };
const _hoisted_48 = { class: "ra-choice-grid" };
const _hoisted_49 = {
  key: 1,
  class: "text-caption text-medium-emphasis"
};
const _hoisted_50 = {
  key: 0,
  class: "ra-choice-peers"
};
const _hoisted_51 = { class: "ra-choice-actions" };
const _hoisted_52 = {
  key: 1,
  class: "ra-integrity"
};
const _hoisted_53 = { class: "ra-integrity-title" };
const _hoisted_54 = { class: "ra-facts" };
const _hoisted_55 = { class: "ra-status" };
const _hoisted_56 = { class: "ra-metadata num" };
const _hoisted_57 = { key: 1 };
const _hoisted_58 = ["datetime", "title"];
const _hoisted_59 = {
  key: 8,
  class: "ra-pagination"
};
const _hoisted_60 = { class: "ra-folder-mode-note" };
const _hoisted_61 = { class: "ra-pagination-summary" };
const _hoisted_62 = { class: "ra-pagination-summary" };
const _hoisted_63 = { class: "d-flex flex-wrap ga-2 align-start" };
const _hoisted_64 = {
  key: 0,
  class: "text-center py-6"
};
const _hoisted_65 = {
  key: 1,
  class: "ra-candidates"
};
const _hoisted_66 = { class: "ra-candidate-cover" };
const _hoisted_67 = ["src", "onError"];
const _hoisted_68 = {
  key: 1,
  class: "ra-candidate-cover-empty"
};
const _hoisted_69 = { class: "ra-candidate-body" };
const _hoisted_70 = { class: "ra-candidate-head" };
const _hoisted_71 = { class: "ra-candidate-title" };
const _hoisted_72 = { class: "ra-candidate-facts" };
const _hoisted_73 = { key: 0 };
const _hoisted_74 = { key: 1 };
const _hoisted_75 = { key: 2 };
const _hoisted_76 = { key: 3 };
const _hoisted_77 = { key: 4 };
const _hoisted_78 = { key: 5 };
const _hoisted_79 = {
  key: 0,
  class: "ra-candidate-loading"
};
const _hoisted_80 = {
  key: 0,
  class: "ra-candidate-plot"
};
const _hoisted_81 = {
  key: 1,
  class: "ra-candidate-muted"
};
const _hoisted_82 = {
  key: 2,
  class: "ra-candidate-line"
};
const _hoisted_83 = {
  key: 3,
  class: "ra-candidate-muted"
};
const _hoisted_84 = {
  key: 4,
  class: "ra-candidate-tags"
};
const _hoisted_85 = {
  key: 5,
  class: "ra-candidate-muted"
};
const _hoisted_86 = {
  key: 2,
  class: "ra-candidate-error"
};
const _hoisted_87 = {
  key: 2,
  class: "text-center text-medium-emphasis py-8"
};
const _hoisted_88 = { class: "text-body-2 mt-2" };
const _hoisted_89 = { class: "ra-delete-option" };
const _hoisted_90 = ["title"];
const _hoisted_91 = { class: "ra-delete-option" };
const _hoisted_92 = { class: "text-caption text-medium-emphasis ms-1" };
const _hoisted_93 = ["title"];
const _hoisted_94 = { class: "mb-2" };
const _hoisted_95 = { class: "mb-2" };
const _hoisted_96 = ["title"];

const {computed,nextTick,onBeforeUnmount,onMounted,reactive,ref,watch} = await importShared('vue');
// Vuetify 控件由宿主全局注册（MoviePilot-Frontend createVuetify components），
// 模板直接使用 <v-*> 标签，不再在插件内打包第二份 Vuetify（开发指南 8.2/8.3）。


const _sfc_main$1 = {
  __name: 'ScrapeDashboard',
  props: {
  api: { type: Object, default: () => ({}) },
  pluginId: { type: String, default: 'RaccoonAdult' },
  compact: { type: Boolean, default: false },
},
  setup(__props) {

const props = __props;

const base = computed(() => `plugin/${props.pluginId || 'RaccoonAdult'}`);
const status = ref(null);
const loading = ref(true);
const loadError = ref('');
const action = ref('');
const retrying = ref('');
const choiceBusy = ref('');
const filter = ref('all');
const keyword = ref('');
const page = ref(1);
const pageSize = ref(50);
const pageSizes = [25, 50, 100, 500, 1000];
const sortBy = ref('');
const sortOrder = ref('asc');
const viewMode = ref('list');
// Only folder keys in this set render their records.  Entering folder mode
// starts collapsed, like a grouped list, so the directory overview stays clear.
const expandedFolders = reactive(new Set());
const toast = reactive({ show: false, text: '', color: 'success' });
// The backend serves only the artwork recorded for this history key.  Read
// it through the host API client so the same auth/session remains in use.
const posterState = reactive({});

const deleteOpen = ref(false);
const deleteTarget = ref(null);
const deleteSource = ref(false);
const deleteDestination = ref(false);
const deleteSubmitting = ref(false);
const deleteSubmitLabel = computed(() => {
  if (deleteSource.value && deleteDestination.value) return '删除记录和文件'
  if (deleteSource.value) return '删除记录和源文件'
  if (deleteDestination.value) return '删除记录和媒体库文件'
  return '删除记录并移出独占目录'
});
// 无状态行的媒体库目录只在显式请求下改变；检查本身严格只读。
const orphans = ref([]);
const orphanLoading = ref(false);
const orphanBusy = ref('');
const orphanConfirm = ref(null);
const orphanDeleteConfirm = ref(null);

const matchOpen = ref(false);
const matchTarget = ref(null);
const matchTab = ref('code');
const matchCode = ref('');
const matchQuery = ref('');
const candidates = ref([]);
const candidateCoverFailed = reactive({});
const searching = ref(false);
const searchAttempted = ref(false);
const searchHint = ref('');
// 按番号与候选搜索是两个独立表单，错误只能显示在产生它的页签里。
const codeError = ref('');
const searchError = ref('');
const activeMatchError = computed(() => matchTab.value === 'search' ? searchError.value : codeError.value);
const matchSubmitting = ref(false);
// 后端 status 不区分文件变化唤醒与手动匹配；本页提交成功的手动任务只能靠本地
// 状态识别，直到某次在提交之后发起的 status 读取确认 running=false。
const manualPending = ref(false);
let searchSeq = 0;
let submitSeq = 0;
const loadGate = createRequestGate();
let disposed = false;
const loadTimers = new Set();

const STATUS = {
  done: { label: '成功', color: 'success', icon: 'mdi-check-circle-outline' },
  failed: { label: '失败', color: 'error', icon: 'mdi-alert-circle-outline' },
  pending: { label: '待处理', color: 'info', icon: 'mdi-clock-outline' },
  choice_required: { label: '待选择', color: 'warning', icon: 'mdi-source-branch' },
  skipped: { label: '已跳过', color: 'grey', icon: 'mdi-skip-next-circle-outline' },
  unsupported: { label: '无法识别', color: 'warning', icon: 'mdi-help-circle-outline' },
};
const FILTERS = [
  { value: 'all', label: '全部', icon: 'mdi-filter-multiple-outline', color: 'primary' },
  { value: 'done', label: '成功', icon: 'mdi-check-circle', color: 'success' },
  { value: 'failed', label: '失败', icon: 'mdi-alert-circle', color: 'error' },
  { value: 'pending', label: '待处理', icon: 'mdi-clock-outline', color: 'info' },
  { value: 'choice_required', label: '待选择', icon: 'mdi-source-branch', color: 'warning' },
  { value: 'skipped', label: '已跳过', icon: 'mdi-skip-next-circle-outline', color: 'grey' },
  { value: 'unsupported', label: '无法识别', icon: 'mdi-help-circle-outline', color: 'warning' },
];
const SORT_OPTIONS = [
  { title: '标题', value: 'title' },
  { title: '番号', value: 'code' },
  { title: '路径', value: 'path' },
  { title: '状态', value: 'status' },
  { title: '时间', value: 'updated_at' },
  { title: '处理次数', value: 'attempts' },
];
const STATUS_SORT_ORDER = { failed: 0, choice_required: 1, unsupported: 2, pending: 3, skipped: 4, done: 5 };

function errorText(e) {
  const d = e?.response?.data || {};
  return typeof (d.detail || d.message) === 'string' ? (d.detail || d.message) : (e?.message || '请求失败')
}
function statusInfo(item) {
  return STATUS[item?.status] || { label: item?.status || '未知', color: 'grey', icon: 'mdi-help-circle-outline' }
}
function notify(text, color = 'success') {
  toast.text = text;
  toast.color = color;
  toast.show = true;
}
function formatTime(ts) {
  const n = Number(ts);
  if (!Number.isFinite(n) || n <= 0) return '—'
  const date = new Date(n * 1000);
  const diff = Math.max(0, Date.now() - date.getTime());
  const minutes = Math.floor(diff / 60000);
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes} 分钟前`
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} 小时前`
  const days = Math.floor(hours / 24);
  if (days === 1) return '昨天'
  if (days < 7) return `${days} 天前`
  return date.toLocaleDateString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false })
}
function fullTime(ts) {
  const n = Number(ts);
  if (!Number.isFinite(n) || n <= 0) return ''
  return new Date(n * 1000).toLocaleString('zh-CN', { hour12: false })
}

const items = computed(() => Array.isArray(status.value?.items) ? status.value.items : []);
const bindings = computed(() => Array.isArray(status.value?.bindings) ? status.value.bindings : []);
const counts = computed(() => status.value?.counts || {});
const running = computed(() => Boolean(status.value?.running));
const enabled = computed(() => Boolean(status.value?.enabled));
// 新后端的 status 带 task_kind（scan/manual），/stop 也接受手动任务的取消
// 请求；旧后端两者都没有，只能靠本页提交记录识别并保守地不提供停止。
const hasTaskKind = computed(() => Boolean(status.value && Object.prototype.hasOwnProperty.call(status.value, 'task_kind')));
const manualRunning = computed(() => running.value && status.value?.task_kind === 'manual');
const manualActive = computed(() => {
  if (hasTaskKind.value && running.value) return manualRunning.value
  return manualPending.value || manualRunning.value
});
const manualStopUnsupported = computed(() => manualActive.value && !hasTaskKind.value);
const runButtonLabel = computed(() => {
  if (manualStopUnsupported.value || (manualActive.value && !running.value)) return '手动匹配中'
  if (running.value) return manualRunning.value ? '停止手动匹配' : '停止当前扫描'
  return '立即扫描'
});
const runButtonIcon = computed(() => {
  if (manualStopUnsupported.value || (manualActive.value && !running.value)) return 'mdi-timer-sand'
  return running.value ? 'mdi-stop' : 'mdi-play'
});
const runButtonColor = computed(() => (running.value && !manualStopUnsupported.value ? 'error' : 'primary'));
const runButtonLoading = computed(() => {
  if (manualStopUnsupported.value) return false
  return running.value ? action.value === 'stop' : action.value === 'run'
});
const runButtonDisabled = computed(() => {
  if (manualStopUnsupported.value) return true
  if (manualPending.value && !running.value) return true
  if (running.value) return Boolean(action.value) && action.value !== 'stop'
  return !enabled.value || Boolean(action.value) || Boolean(retrying.value)
});
const runButtonTitle = computed(() => {
  if (manualStopUnsupported.value) return '手动匹配进行中，当前后端暂不支持停止；请等待任务完成'
  if (manualActive.value && !running.value) return '正在启动手动匹配'
  if (running.value) return manualRunning.value ? '停止手动匹配' : '停止当前扫描'
  return '立即扫描'
});
const problems = computed(() => Array.isArray(status.value?.problems) ? status.value.problems : []);
const retryableCount = computed(() => Number(counts.value.failed || 0) + Number(counts.value.unsupported || 0));
const intervalText = computed(() => {
  const n = Number(status.value?.scan_interval || 5);
  if (n >= 60 && n % 60 === 0) return `${n / 60} 分钟`
  return `${n} 秒`
});
const filtered = computed(() => {
  const q = keyword.value.trim().toLowerCase();
  return items.value.filter(item => {
    if (filter.value !== 'all' && item.status !== filter.value) return false
    if (!q) return true
    return [item.name, item.code, item.title, item.binding_name, item.reason]
      .some(value => String(value || '').toLowerCase().includes(q))
  })
});
const currentFilter = computed(() => FILTERS.find(f => f.value === filter.value) || FILTERS[0]);
const filterButtonColor = computed(() => filter.value === 'all' ? 'grey' : currentFilter.value.color);
const sorted = computed(() => {
  const list = filtered.value.slice();
  if (!sortBy.value) return list
  const key = sortBy.value;
  const direction = sortOrder.value === 'desc' ? -1 : 1;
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
  };
  return list.sort((a, b) => {
    const av = valueFor(a);
    const bv = valueFor(b);
    const compared = typeof av === 'number' && typeof bv === 'number'
      ? av - bv
      : String(av ?? '').localeCompare(String(bv ?? ''), 'zh-CN', { numeric: true, sensitivity: 'base' });
    return compared * direction
  })
});
const pageCount = computed(() => Math.max(1, Math.ceil(sorted.value.length / pageSize.value)));
const paged = computed(() => {
  const start = (page.value - 1) * pageSize.value;
  return sorted.value.slice(start, start + pageSize.value)
});
// Folder mode is a complete directory overview, independent of the list page.
// It uses disclosure rows instead of the removed status-group view.
const folderGroups = computed(() => buildFolderGroups(sorted.value, bindings.value));
const tableRows = computed(() => {
  if (viewMode.value === 'folder') {
    return buildFolderRows(folderGroups.value, expandedFolders)
  }
  return paged.value.map(item => ({ kind: 'item', key: item.key, item }))
});
// Only records that are actually rendered should request artwork.  Expanding
// one directory therefore does not fetch posters for the other folders.
const visibleItems = computed(() => tableRows.value
  .filter(row => row.kind === 'item')
  .map(row => row.item));
const expandedFolderCount = computed(() => folderGroups.value
  .filter(group => expandedFolders.has(group.key)).length);
const allFoldersExpanded = computed(() => folderGroups.value.length > 0
  && expandedFolderCount.value === folderGroups.value.length);
const rangeText = computed(() => {
  if (!sorted.value.length) return '共 0 条记录'
  if (viewMode.value === 'folder') {
    return `${folderGroups.value.length} 个文件夹 · 共 ${sorted.value.length} 条记录`
  }
  const start = (page.value - 1) * pageSize.value + 1;
  const end = Math.min(page.value * pageSize.value, sorted.value.length);
  return `显示 ${start}–${end} / 共 ${sorted.value.length} 条`
});
const FOLDER_STATUS_KEYS = ['failed', 'choice_required', 'unsupported', 'pending', 'skipped', 'done', 'unknown'];
function folderStats(group) {
  return FOLDER_STATUS_KEYS.map(status => {
    const info = STATUS[status] || { label: '未知', color: 'grey', icon: 'mdi-help-circle-outline' };
    return { status, info, count: Number(group?.counts?.[status] || 0) }
  }).filter(stat => stat.count > 0)
}
const lastRunText = computed(() => {
  const run = status.value?.last_run || {};
  if (!run.finished_at) return '尚无扫描记录'
  return `上次扫描 ${formatTime(run.finished_at)}：扫描 ${run.scanned || 0} 条，处理 ${run.processed || 0} 条，`
    + `成功 ${run.done || 0}，失败 ${run.failed || 0}`
});

watch([sorted, pageSize], () => {
  if (page.value > pageCount.value) page.value = pageCount.value;
  if (page.value < 1) page.value = 1;
});
watch(keyword, () => {
  page.value = 1;
});

function filterCount(value) {
  return value === 'all' ? items.value.length : Number(counts.value[value] || 0)
}
function onFilter(value) {
  filter.value = value;
  page.value = 1;
}
function setSort(value) {
  if (sortBy.value !== value) page.value = 1;
  sortBy.value = value;
  if (!value) sortOrder.value = 'asc';
}
function toggleSortOrder() {
  if (!sortBy.value) return
  sortOrder.value = sortOrder.value === 'asc' ? 'desc' : 'asc';
}
function setViewMode(value) {
  const next = value === 'folder' ? 'folder' : 'list';
  if (next === 'folder' && viewMode.value !== 'folder') expandedFolders.clear();
  viewMode.value = next;
}
function toggleFolder(key) {
  if (!key) return
  if (expandedFolders.has(key)) expandedFolders.delete(key);
  else expandedFolders.add(key);
}
function expandAllFolders() {
  for (const group of folderGroups.value) expandedFolders.add(group.key);
}
function collapseAllFolders() {
  expandedFolders.clear();
}
function bindingFor(item) {
  return bindings.value.find(row => row.id === item?.binding_id) || null
}
function displayTitle(item) {
  return item?.title || item?.name || '未命名种子'
}
function subtitle(item) {
  const bits = [item?.code || '待识别'];
  if (item?.binding_name) bits.push(item.binding_name);
  if (item?.attempts) bits.push(`第 ${item.attempts} 次`);
  return bits.join(' · ')
}
function sourcePath(item) {
  const root = String(bindingFor(item)?.download_root || '').replace(/\/+$/, '');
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
  const row = bindingFor(item);
  if (hasError(item)) {
    const stage = item?.stage ? `${item.stage}：` : '';
    return `${stage}${item?.reason || '处理失败'}`
  }
  if (item?.lib_dir) return item.lib_dir
  if (row?.library_root) return row.library_root
  return item?.status === 'pending' ? '等待处理' : '媒体库路径'
}
async function load(silent = false) {
  const token = loadGate.begin();
  if (!silent) loading.value = true;
  try {
    const data = unwrapDashboardResponse(await props.api.get(`${base.value}/status`));
    if (disposed || !loadGate.isCurrent(token)) return false
    if (!data || typeof data !== 'object') throw new Error('后端未返回状态')
    status.value = data;
    const reportsTaskKind = Object.prototype.hasOwnProperty.call(data, 'task_kind');
    if (!data.running || (reportsTaskKind && data.task_kind && data.task_kind !== 'manual')) {
      manualPending.value = false;
    }
    prunePosters();
    loadError.value = '';
    return true
  } catch (e) {
    if (disposed || !loadGate.isCurrent(token)) return false
    loadError.value = '读取刮削状态失败：' + errorText(e);
    return false
  } finally {
    // 较早的非静默刷新可能被后来的静默轮询/动作刷新取代；只允许最新请求
    // 收尾 loading，避免旧请求提前熄灭进度条，也避免它永久卡住。
    if (!disposed && loadGate.isCurrent(token)) loading.value = false;
  }
}
async function loadOrphans() {
  if (!props.api?.get || orphanLoading.value) return
  orphanLoading.value = true;
  try {
    const res = unwrapDashboardResponse(await props.api.get(`${base.value}/orphans`));
    if (disposed) return
    if (res?.success === false) throw new Error(res?.message || '读取无记录目录失败')
    orphans.value = Array.isArray(res?.items) ? res.items : [];
  } catch (e) {
    if (!disposed) notify('检查未登记残留目录失败：' + errorText(e), 'error');
  } finally {
    if (!disposed) orphanLoading.value = false;
  }
}
async function repairOrphan(item) {
  if (!item || orphanBusy.value) return
  orphanBusy.value = 'quarantine:' + item.code;
  try {
    const res = unwrapDashboardResponse(await props.api.post(`${base.value}/orphans/repair`, {
      codes: [item.code], action: 'quarantine',
    }));
    if (res?.success === false) throw new Error(res?.message || '处理未完成')
    notify(res?.message || '已移入恢复区');
    orphanConfirm.value = null;
    await Promise.all([load(true), loadOrphans()]);
  } catch (e) {
    notify('处理未完成：' + errorText(e), 'error');
  } finally {
    orphanBusy.value = '';
  }
}
function askOrphan(item) {
  if (orphanBusy.value) return
  orphanConfirm.value = item;
}
async function deleteOrphan(item) {
  if (!item || orphanBusy.value) return
  orphanBusy.value = 'delete:' + item.code;
  try {
    const res = unwrapDashboardResponse(await props.api.post(`${base.value}/orphans/delete`, {
      codes: [item.code],
    }));
    if (res?.success === false) throw new Error(res?.message || '删除未完成')
    notify(res?.message || '已永久删除残留目录');
    orphanDeleteConfirm.value = null;
    await Promise.all([load(true), loadOrphans()]);
  } catch (e) {
    notify('删除未完成：' + errorText(e), 'error');
    await loadOrphans();
  } finally {
    orphanBusy.value = '';
  }
}
function askOrphanDelete(item) {
  if (orphanBusy.value || running.value) return
  orphanDeleteConfirm.value = item;
}
function scheduleLoad(delay) {
  const timer = setTimeout(() => {
    loadTimers.delete(timer);
    if (!disposed) load(true);
  }, delay);
  loadTimers.add(timer);
}
function clearLoadTimers() {
  for (const timer of loadTimers) clearTimeout(timer);
  loadTimers.clear();
}
async function post(path, payload = {}) {
  return unwrapDashboardResponse(await props.api.post(`${base.value}${path}`, payload))
}
async function refreshDashboard() {
  await Promise.all([load(), loadOrphans()]);
}
async function runNow() {
  if (action.value || retrying.value || manualPending.value) return
  action.value = 'run';
  try {
    const res = await post('/run', { limit: status.value?.run_limit });
    if (res?.started || res?.queued) notify(res.message || '已开始扫描', res?.queued ? 'info' : 'success');
    else notify(res?.message || '无法开始扫描', 'error');
    await load(true);
  } catch (e) {
    notify('开始扫描失败：' + errorText(e), 'error');
  } finally {
    action.value = '';
  }
}
async function stopNow() {
  if (action.value || retrying.value) return
  const legacyManualAtRequest = manualStopUnsupported.value;
  action.value = 'stop';
  try {
    const res = await post('/stop');
    // 新后端允许协作取消手动任务；旧后端的 /stop 也会返回 stopped=true，
    // 但旧手动 worker 不检查停止标志，那种响应不能当成“已成功停止”。
    const feedback = stopFeedback(res, legacyManualAtRequest || manualStopUnsupported.value);
    notify(feedback.text, feedback.color);
    scheduleLoad(600);
  } catch (e) {
    if (legacyManualAtRequest || manualStopUnsupported.value) {
      const feedback = stopFeedback(null, true);
      notify(feedback.text, feedback.color);
      scheduleLoad(600);
    } else {
      notify('停止失败：' + errorText(e), 'error');
    }
  } finally {
    action.value = '';
  }
}
async function retryRows(keys) {
  if (retrying.value || action.value || deleteSubmitting.value) return
  const selected = Array.isArray(keys) ? [...new Set(keys.filter(key => typeof key === 'string' && key))] : null;
  if (selected && !selected.length) return
  retrying.value = selected ? selected[0] : 'all';
  try {
    const res = unwrapDashboardResponse(await post('/retry', selected ? { keys: selected } : {}));
    const changed = Number(res?.changed || 0);
    if (res?.success === false) {
      notify(res?.message || '重试提交失败', 'error');
    } else if (res?.queued) {
      notify(res?.message || '已加入待处理队列，当前任务结束后自动重试', 'info');
    } else if (!changed) {
      notify(res?.message || '没有需要重试的失败或无法识别条目', 'info');
    } else if (!res?.started) {
      notify(`已重置 ${changed} 条记录，但未能启动扫描：${res?.message || '未知原因'}`, 'warning');
    } else {
      notify(res?.message || `已重置 ${changed} 条记录，正在重试`);
    }
    await load(true);
  } catch (e) {
    notify('重试失败：' + errorText(e), 'error');
  } finally {
    retrying.value = '';
  }
}
async function submitChoice(item, option) {
  const value = String(option?.value || '');
  if (!item?.key || !value || choiceBusy.value || action.value || retrying.value || deleteSubmitting.value) return
  choiceBusy.value = item.key + ':' + value;
  try {
    const res = unwrapDashboardResponse(await post('/choice', { key: item.key, action: value }));
    if (res?.success === false) {
      notify(res?.message || '保存选择失败', 'error');
    } else {
      notify(res?.message || '已保存选择');
    }
    await load(true);
  } catch (e) {
    notify('保存选择失败：' + errorText(e), 'error');
  } finally {
    choiceBusy.value = '';
  }
}
function forgetPoster(key) {
  const state = posterState[key];
  if (state?.url) {
    try { URL.revokeObjectURL(state.url); } catch (_) { /* already revoked */ }
  }
  delete posterState[key];
}
function invalidatePosters(keys) {
  for (const key of keys) forgetPoster(key);
}
function posterVersion(item) {
  return `${Number(item?.updated_at) || 0}:${Number(item?.cover_refreshed_at) || 0}:${item?.poster || ''}`
}
function prunePosters() {
  const active = new Set(items.value.map(item => item.key));
  for (const key of Object.keys(posterState)) {
    if (!active.has(key)) forgetPoster(key);
  }
}
async function loadPoster(item) {
  const key = item?.key;
  if (!key || item?.status !== 'done') return
  const version = posterVersion(item);
  const old = posterState[key];
  if (old?.version === version) {
    if (old.loading || old.loaded) return
    // 临时失败不把封面永久判死；轮询超过退避时间后允许重新获取。
    if (old.failed && Date.now() - (old.failedAt || 0) < 15000) return
  }
  if (old?.url) {
    try { URL.revokeObjectURL(old.url); } catch (_) { /* already revoked */ }
  }
  const requestId = Symbol('poster');
  posterState[key] = { requestId, version, loading: true, loaded: false, failed: false, url: '' };
  try {
    const res = await props.api.get(`${base.value}/poster`, {
      params: { key, t: Date.now() },
      responseType: 'blob',
    });
    const blob = res?.data !== undefined ? res.data : res;
    if (!(blob instanceof Blob) || !/^image\/(jpeg|png|webp)$/.test(blob.type || '')) {
      throw new Error('封面响应不是图片')
    }
    // A row may have been removed or force-reloaded while this was pending.
    if (posterState[key]?.requestId !== requestId) return
    const url = URL.createObjectURL(blob);
    posterState[key] = { requestId, version, loading: false, loaded: true, failed: false, url };
  } catch (_) {
    if (posterState[key]?.requestId === requestId) {
      posterState[key] = { requestId, version, loading: false, loaded: false, failed: true, failedAt: Date.now(), url: '' };
    }
  }
}
function loadVisiblePosters() {
  for (const item of visibleItems.value) loadPoster(item);
}
function askDelete(item) {
  if (!item || action.value || retrying.value || deleteSubmitting.value) return
  deleteTarget.value = item;
  deleteSource.value = false;
  deleteDestination.value = false;
  deleteOpen.value = true;
}
async function confirmDelete() {
  if (!deleteTarget.value || deleteSubmitting.value || retrying.value) return
  const removedKey = deleteTarget.value.key;
  deleteSubmitting.value = true;
  try {
    const result = unwrapDashboardResponse(await props.api.delete(`${base.value}/items`, {
      data: {
        key: deleteTarget.value.key,
        delete_source: deleteSource.value,
        delete_destination: deleteDestination.value,
      },
      feedback: 'silent',
    }));
    if (!result?.success) {
      notify(result?.message || '删除失败', 'error');
      await load(true);
      return
    }
    deleteOpen.value = false;
    deleteTarget.value = null;
    invalidatePosters([removedKey]);
    notify(result.message || '已删除刮削记录');
    await load(true);
    await loadOrphans();
  } catch (e) {
    notify('删除失败：' + errorText(e), 'error');
  } finally {
    deleteSubmitting.value = false;
  }
}

function openMatch(item, tab) {
  if (!item || retrying.value) return
  // 让上一次弹窗里仍在途的请求失效，避免迟到错误串到新表单。
  searchSeq += 1;
  submitSeq += 1;
  matchTarget.value = item;
  matchTab.value = tab;
  matchCode.value = item.code || '';
  matchQuery.value = item.code || item.name || '';
  candidates.value = [];
  searchAttempted.value = false;
  searchHint.value = '';
  codeError.value = '';
  searchError.value = '';
  searching.value = false;
  // 关闭弹窗后重开时，旧请求已由 submitSeq 作废，不能让它遗留的
  // matchSubmitting=true 锁住新弹窗。
  matchSubmitting.value = false;
  matchOpen.value = true;
}
function onMatchTabChange(tab) {
  if (tab === 'search' && matchOpen.value && !searching.value && !searchAttempted.value) {
    nextTick(() => runSearch());
  }
}
async function runSearch() {
  const seq = ++searchSeq;
  const q = matchQuery.value.trim();
  searchError.value = '';
  searchHint.value = '';
  if (q.length < 2) {
    searchError.value = '请至少输入 2 个字符的番号或标题';
    candidates.value = [];
    searching.value = false;
    return
  }
  searching.value = true;
  try {
    const res = unwrapDashboardResponse(await props.api.post(`${base.value}/search`, { query: q }));
    if (seq !== searchSeq || !matchOpen.value) return
    candidates.value = Array.isArray(res?.items) ? res.items : [];
    candidates.value.forEach(c => {
      c._detail = null;
      c._detailState = 'loading';
      c._detailError = '';
    });
    searchAttempted.value = true;
    if (!res?.success) {
      searchError.value = res?.message || '搜索失败';
      candidates.value = [];
    } else if (!candidates.value.length) {
      searchHint.value = res.message || '没有找到候选结果，可更换关键词或改用番号重试';
    } else {
      // 详情会按需翻译标题、简介、演员和标签。少量并发既能逐张显示结果，
      // 又能避免一次搜索同时向翻译服务发出大量请求触发限流。
      const queue = [...candidates.value];
      await Promise.all(Array.from({ length: Math.min(3, queue.length) }, async () => {
        while (queue.length && seq === searchSeq && matchOpen.value) {
          await loadCandidateDetail(queue.shift(), seq);
        }
      }));
    }
  } catch (e) {
    if (seq !== searchSeq || !matchOpen.value) return
    searchError.value = '搜索失败：' + errorText(e);
    candidates.value = [];
  } finally {
    if (seq === searchSeq) searching.value = false;
  }
}
function candidateCover(c) {
  const url = String(c?._detail?.cover || c?.cover || '').trim();
  if (!/^https?:\/\//i.test(url) || candidateCoverFailed[url]) return ''
  return url
}
function candidateActors(c) {
  return Array.isArray(c?._detail?.actors) && c._detail.actors.length
    ? c._detail.actors : (Array.isArray(c?.actors) ? c.actors : [])
}
async function loadCandidateDetail(c, seq) {
  c._detailState = 'loading';
  c._detailError = '';
  try {
    const res = unwrapDashboardResponse(await props.api.post(`${base.value}/candidate`, {
      provider: c.provider, movie_id: c.movie_id,
    }));
    if (seq !== searchSeq || !matchOpen.value) return
    if (!res?.success || !res.item) {
      c._detailState = 'error';
      c._detailError = res?.message || '未获取到候选详情';
      return
    }
    c._detail = res.item;
    c._detailState = 'ready';
  } catch (e) {
    if (seq !== searchSeq || !matchOpen.value) return
    c._detailState = 'error';
    c._detailError = errorText(e);
  }
}
async function submitMatch(extra) {
  if (matchSubmitting.value || retrying.value || !matchTarget.value) return
  const tab = matchTab.value === 'search' ? 'search' : 'code';
  const seq = ++submitSeq;
  const targetKey = matchTarget.value.key;
  const fail = message => {
    if (tab === 'search') searchError.value = message;
    else codeError.value = message;
  };
  matchSubmitting.value = true;
  if (tab === 'search') searchError.value = '';
  else codeError.value = '';
  try {
    const payload = { key: targetKey, ...extra };
    const res = unwrapDashboardResponse(await post('/manual_match', payload));
    const started = res?.started === true;
    if (started) {
      // 即使弹窗已被关闭/重开，只要后端确实启动了手动任务，就要记录它，
      // 并作废提交前发出的 status 读取，避免旧的 running=false 立即清掉标记。
      manualPending.value = true;
      loadGate.invalidate();
      loading.value = false;
      invalidatePosters([targetKey]);
      scheduleLoad(120);
      scheduleLoad(500);
      scheduleLoad(1800);
    }
    const stillCurrent = seq === submitSeq && matchOpen.value;
    if (!stillCurrent) return
    if (!started) {
      fail(res?.message || '无法开始这次匹配');
      return
    }
    matchOpen.value = false;
    notify(res.message || '已提交手动匹配');
  } catch (e) {
    if (seq === submitSeq && matchOpen.value) fail('提交失败：' + errorText(e));
  } finally {
    if (seq === submitSeq) matchSubmitting.value = false;
  }
}
function submitCode() {
  const code = matchCode.value.trim();
  if (!code) {
    codeError.value = '请输入要重新匹配的番号';
    return
  }
  return submitMatch({ code })
}
function chooseCandidate(candidate) {
  const code = String(candidate.number || candidate.movie_id || '').trim();
  if (!code) {
    searchError.value = '该候选没有可用于入库的番号';
    return
  }
  return submitMatch({ code, provider: candidate.provider, movie_id: candidate.movie_id })
}

let pollTimer = null;
onMounted(() => {
  disposed = false;
  load();
  loadOrphans();
  watch(visibleItems, loadVisiblePosters, { immediate: true });
  pollTimer = setInterval(() => {
    if (!document.hidden && !matchOpen.value) load(true);
  }, 3000);
});
onBeforeUnmount(() => {
  disposed = true;
  loadGate.invalidate();
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = null;
  clearLoadTimers();
  invalidatePosters(Object.keys(posterState));
});

return (_ctx, _cache) => {
  const _component_v_chip = _resolveComponent("v-chip");
  const _component_v_btn = _resolveComponent("v-btn");
  const _component_v_text_field = _resolveComponent("v-text-field");
  const _component_v_icon = _resolveComponent("v-icon");
  const _component_v_list_subheader = _resolveComponent("v-list-subheader");
  const _component_v_list_item_title = _resolveComponent("v-list-item-title");
  const _component_v_list_item = _resolveComponent("v-list-item");
  const _component_v_list = _resolveComponent("v-list");
  const _component_v_card = _resolveComponent("v-card");
  const _component_v_menu = _resolveComponent("v-menu");
  const _component_v_divider = _resolveComponent("v-divider");
  const _component_v_progress_linear = _resolveComponent("v-progress-linear");
  const _component_v_alert = _resolveComponent("v-alert");
  const _component_v_progress_circular = _resolveComponent("v-progress-circular");
  const _component_v_table = _resolveComponent("v-table");
  const _component_v_spacer = _resolveComponent("v-spacer");
  const _component_v_select = _resolveComponent("v-select");
  const _component_v_pagination = _resolveComponent("v-pagination");
  const _component_v_avatar = _resolveComponent("v-avatar");
  const _component_v_card_title = _resolveComponent("v-card-title");
  const _component_v_card_subtitle = _resolveComponent("v-card-subtitle");
  const _component_v_card_item = _resolveComponent("v-card-item");
  const _component_v_tab = _resolveComponent("v-tab");
  const _component_v_tabs = _resolveComponent("v-tabs");
  const _component_v_window_item = _resolveComponent("v-window-item");
  const _component_v_window = _resolveComponent("v-window");
  const _component_v_card_text = _resolveComponent("v-card-text");
  const _component_v_card_actions = _resolveComponent("v-card-actions");
  const _component_v_dialog = _resolveComponent("v-dialog");
  const _component_v_checkbox = _resolveComponent("v-checkbox");
  const _component_v_snackbar = _resolveComponent("v-snackbar");

  return (_openBlock$1(), _createElementBlock("section", {
    class: _normalizeClass(["ra-page", { 'ra-page--compact': __props.compact }])
  }, [
    _createElementVNode("header", _hoisted_1, [
      _createElementVNode("div", _hoisted_2, [
        _cache[29] || (_cache[29] = _createElementVNode("h2", { class: "ms-1 truncate text-2xl font-bold leading-7 text-high-emphasis sm:overflow-visible sm:text-3xl sm:leading-9 md:mb-0" }, [
          _createElementVNode("span", { class: "text-moviepilot" }, "浣熊刮削")
        ], -1)),
        _createElementVNode("div", _hoisted_3, [
          _createVNode(_component_v_chip, {
            size: "small",
            variant: "tonal",
            class: "ra-count-chip",
            title: lastRunText.value
          }, {
            default: _withCtx(() => [
              _createTextVNode(" 共 " + _toDisplayString(items.value.length) + " 条记录", 1),
              (status.value)
                ? (_openBlock$1(), _createElementBlock(_Fragment, { key: 0 }, [
                    _createTextVNode(" · 成功 " + _toDisplayString(Number(counts.value.done || 0)) + " · 失败 " + _toDisplayString(Number(counts.value.failed || 0)) + " · 无法识别 " + _toDisplayString(Number(counts.value.unsupported || 0)), 1)
                  ], 64))
                : _createCommentVNode("", true)
            ]),
            _: 1
          }, 8, ["title"]),
          (Number(status.value?.queued_actions || 0))
            ? (_openBlock$1(), _createBlock$1(_component_v_chip, {
                key: 0,
                size: "small",
                variant: "tonal",
                color: "info"
              }, {
                default: _withCtx(() => [
                  _createTextVNode(" 待处理 " + _toDisplayString(Number(status.value.queued_actions)) + " 项 ", 1)
                ]),
                _: 1
              }))
            : _createCommentVNode("", true),
          (retryableCount.value)
            ? (_openBlock$1(), _createBlock$1(_component_v_btn, {
                key: 1,
                size: "small",
                rounded: "pill",
                variant: "tonal",
                color: "warning",
                "prepend-icon": "mdi-refresh",
                loading: Boolean(retrying.value),
                disabled: Boolean(action.value) || Boolean(retrying.value) || deleteSubmitting.value,
                title: "重置失败与无法识别条目的退避，并立即开始重试",
                onClick: _cache[0] || (_cache[0] = $event => (retryRows()))
              }, {
                default: _withCtx(() => [
                  _createTextVNode("重试失败项 " + _toDisplayString(retryableCount.value), 1)
                ]),
                _: 1
              }, 8, ["loading", "disabled"]))
            : _createCommentVNode("", true),
          _createVNode(_component_v_btn, {
            size: "default",
            rounded: "pill",
            variant: "flat",
            class: "ra-run-button",
            color: runButtonColor.value,
            "prepend-icon": runButtonIcon.value,
            loading: runButtonLoading.value,
            disabled: runButtonDisabled.value,
            title: runButtonTitle.value,
            "aria-label": runButtonTitle.value,
            onClick: _cache[1] || (_cache[1] = $event => (running.value ? stopNow() : runNow()))
          }, {
            default: _withCtx(() => [
              _createTextVNode(_toDisplayString(runButtonLabel.value), 1)
            ]),
            _: 1
          }, 8, ["color", "prepend-icon", "loading", "disabled", "title", "aria-label"]),
          (status.value)
            ? (_openBlock$1(), _createElementBlock("span", {
                key: 2,
                class: "ra-run-note",
                title: lastRunText.value
              }, "文件变化唤醒 · 每 " + _toDisplayString(intervalText.value) + "检查目录（无变化不刮削）· 每轮最多 " + _toDisplayString(status.value.run_limit || 5) + " 条", 9, _hoisted_4))
            : _createCommentVNode("", true)
        ])
      ]),
      _createElementVNode("div", _hoisted_5, [
        _createVNode(_component_v_text_field, {
          modelValue: keyword.value,
          "onUpdate:modelValue": _cache[2] || (_cache[2] = $event => ((keyword).value = $event)),
          class: "ra-search",
          placeholder: "搜索番号、标题或种子",
          variant: "solo",
          flat: "",
          rounded: "pill",
          density: "compact",
          "hide-details": "",
          clearable: "",
          "prepend-inner-icon": "mdi-magnify",
          "aria-label": "搜索刮削记录"
        }, null, 8, ["modelValue"]),
        _createVNode(_component_v_menu, { location: "bottom end" }, {
          activator: _withCtx(({ props }) => [
            _createVNode(_component_v_btn, _mergeProps(props, {
              icon: "",
              class: "ra-tool-button",
              color: filterButtonColor.value,
              variant: filter.value === 'all' ? 'text' : 'tonal',
              "aria-label": "状态筛选",
              title: "状态筛选"
            }), {
              default: _withCtx(() => [
                _createVNode(_component_v_icon, {
                  icon: currentFilter.value.icon
                }, null, 8, ["icon"])
              ]),
              _: 1
            }, 16, ["color", "variant"])
          ]),
          default: _withCtx(() => [
            _createVNode(_component_v_card, {
              "min-width": "200",
              rounded: "lg"
            }, {
              default: _withCtx(() => [
                _createVNode(_component_v_list, { class: "px-2 py-1" }, {
                  default: _withCtx(() => [
                    _createVNode(_component_v_list_subheader, null, {
                      default: _withCtx(() => [...(_cache[30] || (_cache[30] = [
                        _createTextVNode("状态筛选", -1)
                      ]))]),
                      _: 1
                    }),
                    (_openBlock$1(), _createElementBlock(_Fragment, null, _renderList(FILTERS, (f) => {
                      return _createVNode(_component_v_list_item, {
                        key: f.value,
                        active: filter.value === f.value,
                        onClick: $event => (onFilter(f.value))
                      }, {
                        prepend: _withCtx(() => [
                          _createVNode(_component_v_icon, {
                            icon: f.icon,
                            color: f.color
                          }, null, 8, ["icon", "color"])
                        ]),
                        append: _withCtx(() => [
                          _createElementVNode("span", _hoisted_6, _toDisplayString(filterCount(f.value)), 1),
                          (filter.value === f.value)
                            ? (_openBlock$1(), _createBlock$1(_component_v_icon, {
                                key: 0,
                                icon: "mdi-check",
                                color: "primary"
                              }))
                            : _createCommentVNode("", true)
                        ]),
                        default: _withCtx(() => [
                          _createVNode(_component_v_list_item_title, null, {
                            default: _withCtx(() => [
                              _createTextVNode(_toDisplayString(f.label), 1)
                            ]),
                            _: 2
                          }, 1024)
                        ]),
                        _: 2
                      }, 1032, ["active", "onClick"])
                    }), 64))
                  ]),
                  _: 1
                })
              ]),
              _: 1
            })
          ]),
          _: 1
        }),
        _createVNode(_component_v_menu, {
          location: "bottom end",
          "close-on-content-click": false
        }, {
          activator: _withCtx(({ props }) => [
            _createVNode(_component_v_btn, _mergeProps(props, {
              icon: "",
              variant: "text",
              class: "ra-tool-button",
              color: sortBy.value ? 'primary' : 'grey',
              "aria-label": "本页排序",
              title: "本页排序"
            }), {
              default: _withCtx(() => [
                _createVNode(_component_v_icon, { icon: "mdi-sort-variant" })
              ]),
              _: 1
            }, 16, ["color"])
          ]),
          default: _withCtx(() => [
            _createVNode(_component_v_card, {
              "min-width": "220",
              rounded: "lg"
            }, {
              default: _withCtx(() => [
                _createVNode(_component_v_list, { class: "px-2 py-1" }, {
                  default: _withCtx(() => [
                    _createVNode(_component_v_list_subheader, null, {
                      default: _withCtx(() => [...(_cache[31] || (_cache[31] = [
                        _createTextVNode("本页排序", -1)
                      ]))]),
                      _: 1
                    }),
                    _createVNode(_component_v_list_item, {
                      active: !sortBy.value,
                      onClick: _cache[3] || (_cache[3] = $event => (setSort('')))
                    }, {
                      append: _withCtx(() => [
                        (!sortBy.value)
                          ? (_openBlock$1(), _createBlock$1(_component_v_icon, {
                              key: 0,
                              icon: "mdi-check",
                              color: "primary"
                            }))
                          : _createCommentVNode("", true)
                      ]),
                      default: _withCtx(() => [
                        _createVNode(_component_v_list_item_title, null, {
                          default: _withCtx(() => [...(_cache[32] || (_cache[32] = [
                            _createTextVNode("默认顺序", -1)
                          ]))]),
                          _: 1
                        })
                      ]),
                      _: 1
                    }, 8, ["active"]),
                    (_openBlock$1(), _createElementBlock(_Fragment, null, _renderList(SORT_OPTIONS, (option) => {
                      return _createVNode(_component_v_list_item, {
                        key: option.value,
                        active: sortBy.value === option.value,
                        onClick: $event => (setSort(option.value))
                      }, {
                        append: _withCtx(() => [
                          (sortBy.value === option.value)
                            ? (_openBlock$1(), _createBlock$1(_component_v_icon, {
                                key: 0,
                                icon: "mdi-check",
                                color: "primary"
                              }))
                            : _createCommentVNode("", true)
                        ]),
                        default: _withCtx(() => [
                          _createVNode(_component_v_list_item_title, null, {
                            default: _withCtx(() => [
                              _createTextVNode(_toDisplayString(option.title), 1)
                            ]),
                            _: 2
                          }, 1024)
                        ]),
                        _: 2
                      }, 1032, ["active", "onClick"])
                    }), 64)),
                    _createVNode(_component_v_divider),
                    _createVNode(_component_v_list_item, {
                      disabled: !sortBy.value,
                      onClick: toggleSortOrder
                    }, {
                      prepend: _withCtx(() => [
                        _createVNode(_component_v_icon, {
                          icon: sortOrder.value === 'desc' ? 'mdi-sort-descending' : 'mdi-sort-ascending'
                        }, null, 8, ["icon"])
                      ]),
                      default: _withCtx(() => [
                        _createVNode(_component_v_list_item_title, null, {
                          default: _withCtx(() => [
                            _createTextVNode(_toDisplayString(sortOrder.value === 'desc' ? '升序' : '降序'), 1)
                          ]),
                          _: 1
                        })
                      ]),
                      _: 1
                    }, 8, ["disabled"])
                  ]),
                  _: 1
                })
              ]),
              _: 1
            })
          ]),
          _: 1
        }),
        _createVNode(_component_v_menu, { location: "bottom end" }, {
          activator: _withCtx(({ props }) => [
            _createVNode(_component_v_btn, _mergeProps(props, {
              icon: "",
              variant: "text",
              class: "ra-tool-button",
              color: viewMode.value !== 'list' ? 'primary' : 'grey',
              "aria-label": "显示方式",
              title: "显示方式"
            }), {
              default: _withCtx(() => [
                _createVNode(_component_v_icon, {
                  icon: viewMode.value === 'folder' ? 'mdi-folder-multiple-outline' : 'mdi-format-list-bulleted'
                }, null, 8, ["icon"])
              ]),
              _: 1
            }, 16, ["color"])
          ]),
          default: _withCtx(() => [
            _createVNode(_component_v_card, {
              "min-width": "200",
              rounded: "lg"
            }, {
              default: _withCtx(() => [
                _createVNode(_component_v_list, { class: "px-2 py-1" }, {
                  default: _withCtx(() => [
                    _createVNode(_component_v_list_item, {
                      active: viewMode.value === 'list',
                      "prepend-icon": "mdi-format-list-bulleted",
                      onClick: _cache[4] || (_cache[4] = $event => (setViewMode('list')))
                    }, {
                      default: _withCtx(() => [
                        _createVNode(_component_v_list_item_title, null, {
                          default: _withCtx(() => [...(_cache[33] || (_cache[33] = [
                            _createTextVNode("列表模式", -1)
                          ]))]),
                          _: 1
                        })
                      ]),
                      _: 1
                    }, 8, ["active"]),
                    _createVNode(_component_v_list_item, {
                      active: viewMode.value === 'folder',
                      "prepend-icon": "mdi-folder-multiple-outline",
                      onClick: _cache[5] || (_cache[5] = $event => (setViewMode('folder')))
                    }, {
                      default: _withCtx(() => [
                        _createVNode(_component_v_list_item_title, null, {
                          default: _withCtx(() => [...(_cache[34] || (_cache[34] = [
                            _createTextVNode("文件夹模式", -1)
                          ]))]),
                          _: 1
                        })
                      ]),
                      _: 1
                    }, 8, ["active"])
                  ]),
                  _: 1
                })
              ]),
              _: 1
            })
          ]),
          _: 1
        }),
        _createVNode(_component_v_btn, {
          icon: "",
          variant: "text",
          class: "ra-tool-button",
          loading: loading.value && Boolean(status.value),
          disabled: Boolean(action.value),
          title: "刷新刮削记录",
          "aria-label": "刷新刮削记录",
          onClick: refreshDashboard
        }, {
          default: _withCtx(() => [
            _createVNode(_component_v_icon, { icon: "mdi-refresh" })
          ]),
          _: 1
        }, 8, ["loading", "disabled"])
      ])
    ]),
    (running.value)
      ? (_openBlock$1(), _createBlock$1(_component_v_progress_linear, {
          key: 0,
          indeterminate: "",
          color: "primary",
          rounded: ""
        }))
      : _createCommentVNode("", true),
    (loadError.value)
      ? (_openBlock$1(), _createBlock$1(_component_v_alert, {
          key: 1,
          type: "error",
          variant: "tonal",
          density: "compact",
          closable: "",
          "onClick:close": _cache[6] || (_cache[6] = $event => (loadError.value = ''))
        }, {
          default: _withCtx(() => [
            _createTextVNode(_toDisplayString(loadError.value), 1)
          ]),
          _: 1
        }))
      : _createCommentVNode("", true),
    (status.value && !enabled.value)
      ? (_openBlock$1(), _createBlock$1(_component_v_alert, {
          key: 2,
          type: "warning",
          variant: "tonal",
          density: "compact"
        }, {
          default: _withCtx(() => [...(_cache[35] || (_cache[35] = [
            _createTextVNode(" 插件尚未启用。请到卡片右上角「更多 → 设置」中启用并保存，有新视频时才会开始刮削。 ", -1)
          ]))]),
          _: 1
        }))
      : (status.value && problems.value.length)
        ? (_openBlock$1(), _createBlock$1(_component_v_alert, {
            key: 3,
            type: "warning",
            variant: "tonal",
            density: "compact"
          }, {
            default: _withCtx(() => [
              _createElementVNode("div", _hoisted_7, "当前配置有 " + _toDisplayString(problems.value.length) + " 项需要处理", 1),
              (_openBlock$1(true), _createElementBlock(_Fragment, null, _renderList(problems.value, (p, i) => {
                return (_openBlock$1(), _createElementBlock("div", {
                  key: i,
                  class: "text-caption"
                }, _toDisplayString(p), 1))
              }), 128))
            ]),
            _: 1
          }))
        : _createCommentVNode("", true),
    (orphans.value.length)
      ? (_openBlock$1(), _createBlock$1(_component_v_card, {
          key: 4,
          variant: "outlined",
          rounded: "lg",
          class: "ra-orphans"
        }, {
          default: _withCtx(() => [
            _createElementVNode("div", _hoisted_8, [
              _createVNode(_component_v_icon, {
                icon: "mdi-folder-alert-outline",
                color: "warning"
              }),
              _createElementVNode("div", null, [
                _createElementVNode("div", _hoisted_9, "发现 " + _toDisplayString(orphans.value.length) + " 个未登记的媒体库残留目录", 1),
                _cache[36] || (_cache[36] = _createElementVNode("div", { class: "text-caption text-medium-emphasis" }, " 磁盘上有产物，但当前没有正常的刮削记录。磁盘产物不能恢复成正常刮削记录，它们不会计入成功，也不会自动入库；可确认后把整个目录移入恢复区，文件不会删除；也可二次确认后永久删除该目录。 ", -1))
              ]),
              (orphanLoading.value)
                ? (_openBlock$1(), _createBlock$1(_component_v_progress_circular, {
                    key: 0,
                    size: "18",
                    width: "2",
                    indeterminate: ""
                  }))
                : _createCommentVNode("", true)
            ]),
            (_openBlock$1(true), _createElementBlock(_Fragment, null, _renderList(orphans.value, (item) => {
              return (_openBlock$1(), _createElementBlock("div", {
                key: item.binding_id + ':' + item.lib_dir,
                class: "ra-orphan-row"
              }, [
                _createElementVNode("div", _hoisted_10, [
                  _createElementVNode("div", _hoisted_11, [
                    _createTextVNode(_toDisplayString(item.title || item.name) + " ", 1),
                    _createElementVNode("span", _hoisted_12, "· " + _toDisplayString(item.code), 1)
                  ]),
                  _createElementVNode("div", _hoisted_13, _toDisplayString(item.binding_name) + " · " + _toDisplayString(item.video_count) + " 个视频 / " + _toDisplayString(item.file_count) + " 个文件", 1),
                  _createElementVNode("div", {
                    class: "text-caption text-medium-emphasis ra-orphan-path",
                    title: item.lib_dir
                  }, _toDisplayString(item.lib_dir), 9, _hoisted_14)
                ]),
                _createElementVNode("div", _hoisted_15, [
                  _createVNode(_component_v_btn, {
                    size: "small",
                    variant: "tonal",
                    color: "warning",
                    "prepend-icon": "mdi-folder-move-outline",
                    loading: orphanBusy.value === 'quarantine:' + item.code,
                    disabled: Boolean(orphanBusy.value) || running.value,
                    title: "把整个目录移出媒体库到可恢复区，不删除文件",
                    onClick: $event => (askOrphan(item))
                  }, {
                    default: _withCtx(() => [...(_cache[37] || (_cache[37] = [
                      _createTextVNode("移入恢复区", -1)
                    ]))]),
                    _: 1
                  }, 8, ["loading", "disabled", "onClick"]),
                  _createVNode(_component_v_btn, {
                    size: "small",
                    variant: "tonal",
                    color: "error",
                    "prepend-icon": "mdi-delete-forever-outline",
                    loading: orphanBusy.value === 'delete:' + item.code,
                    disabled: Boolean(orphanBusy.value) || running.value,
                    title: "永久删除该媒体库残留目录及其中的文件，不可恢复",
                    onClick: $event => (askOrphanDelete(item))
                  }, {
                    default: _withCtx(() => [...(_cache[38] || (_cache[38] = [
                      _createTextVNode("永久删除", -1)
                    ]))]),
                    _: 1
                  }, 8, ["loading", "disabled", "onClick"])
                ])
              ]))
            }), 128))
          ]),
          _: 1
        }))
      : _createCommentVNode("", true),
    (!status.value && loading.value)
      ? (_openBlock$1(), _createBlock$1(_component_v_table, {
          key: 5,
          class: "ra-history-table ra-history-table--loading"
        }, {
          default: _withCtx(() => [
            _createElementVNode("div", _hoisted_16, [
              _createVNode(_component_v_progress_circular, {
                indeterminate: "",
                color: "primary",
                size: "34"
              }),
              _cache[39] || (_cache[39] = _createElementVNode("span", null, "正在读取刮削记录…", -1))
            ])
          ]),
          _: 1
        }))
      : (!filtered.value.length)
        ? (_openBlock$1(), _createElementBlock("div", _hoisted_17, [
            _createVNode(_component_v_icon, {
              size: "48",
              icon: "mdi-movie-open-outline"
            }),
            _createElementVNode("div", _hoisted_18, _toDisplayString(items.value.length ? '没有符合筛选条件的记录' : '还没有刮削记录'), 1),
            _createElementVNode("div", _hoisted_19, _toDisplayString(items.value.length ? '换一个状态或关键词试试。' : '开始刮削后，扫描过的种子、成功与失败结果都会显示在这里。'), 1),
            (items.value.length)
              ? (_openBlock$1(), _createBlock$1(_component_v_btn, {
                  key: 0,
                  variant: "tonal",
                  size: "small",
                  onClick: _cache[7] || (_cache[7] = $event => {keyword.value = ''; onFilter('all');})
                }, {
                  default: _withCtx(() => [...(_cache[40] || (_cache[40] = [
                    _createTextVNode("清除筛选", -1)
                  ]))]),
                  _: 1
                }))
              : _createCommentVNode("", true)
          ]))
        : (_openBlock$1(), _createBlock$1(_component_v_table, {
            key: 7,
            class: "ra-history-table"
          }, {
            default: _withCtx(() => [
              _createElementVNode("tbody", null, [
                (_openBlock$1(true), _createElementBlock(_Fragment, null, _renderList(tableRows.value, (row) => {
                  return (_openBlock$1(), _createElementBlock(_Fragment, {
                    key: row.key
                  }, [
                    (row.kind === 'group')
                      ? (_openBlock$1(), _createElementBlock("tr", _hoisted_20, [
                          _createElementVNode("td", null, [
                            _createElementVNode("button", {
                              type: "button",
                              class: _normalizeClass(["ra-folder-head", { 'ra-folder-head--history': !row.group.bound }]),
                              "aria-expanded": row.expanded,
                              "aria-label": `${row.expanded ? '收起' : '展开'}文件夹 ${row.group.name}，共 ${row.group.items.length} 条记录`,
                              title: `${row.expanded ? '收起' : '展开'}文件夹 ${row.group.name}`,
                              onClick: $event => (toggleFolder(row.group.key))
                            }, [
                              _createElementVNode("span", _hoisted_22, [
                                _createVNode(_component_v_icon, {
                                  icon: row.expanded ? 'mdi-chevron-down' : 'mdi-chevron-right',
                                  size: "20"
                                }, null, 8, ["icon"])
                              ]),
                              _createElementVNode("span", _hoisted_23, [
                                _createVNode(_component_v_icon, {
                                  icon: row.group.bound ? 'mdi-folder-outline' : 'mdi-folder-alert-outline',
                                  color: row.group.bound ? 'primary' : 'warning',
                                  size: "24"
                                }, null, 8, ["icon", "color"])
                              ]),
                              _createElementVNode("span", _hoisted_24, [
                                _createElementVNode("span", _hoisted_25, [
                                  _createElementVNode("strong", _hoisted_26, _toDisplayString(row.group.name), 1),
                                  _createVNode(_component_v_chip, {
                                    color: row.group.bound ? 'primary' : 'warning',
                                    size: "x-small",
                                    variant: "tonal"
                                  }, {
                                    default: _withCtx(() => [
                                      _createTextVNode(_toDisplayString(row.group.items.length) + " 条", 1)
                                    ]),
                                    _: 2
                                  }, 1032, ["color"]),
                                  (!row.group.bound)
                                    ? (_openBlock$1(), _createBlock$1(_component_v_chip, {
                                        key: 0,
                                        color: "warning",
                                        size: "x-small",
                                        variant: "outlined"
                                      }, {
                                        default: _withCtx(() => [...(_cache[41] || (_cache[41] = [
                                          _createTextVNode("历史记录 · 未绑定当前目录", -1)
                                        ]))]),
                                        _: 1
                                      }))
                                    : _createCommentVNode("", true)
                                ]),
                                (row.group.bound)
                                  ? (_openBlock$1(), _createElementBlock("span", {
                                      key: 0,
                                      class: "ra-folder-path",
                                      title: row.group.root
                                    }, _toDisplayString(row.group.root || '目录路径未提供'), 9, _hoisted_27))
                                  : (_openBlock$1(), _createElementBlock("span", _hoisted_28, "未绑定当前启用的下载目录，仅保留历史记录"))
                              ]),
                              _createElementVNode("span", _hoisted_29, [
                                (_openBlock$1(true), _createElementBlock(_Fragment, null, _renderList(folderStats(row.group), (stat) => {
                                  return (_openBlock$1(), _createElementBlock("span", {
                                    key: stat.status,
                                    class: "ra-folder-stat"
                                  }, [
                                    _createVNode(_component_v_icon, {
                                      icon: stat.info.icon,
                                      color: stat.info.color,
                                      size: "14"
                                    }, null, 8, ["icon", "color"]),
                                    _createElementVNode("span", null, _toDisplayString(stat.info.label) + " " + _toDisplayString(stat.count), 1)
                                  ]))
                                }), 128))
                              ])
                            ], 10, _hoisted_21)
                          ])
                        ]))
                      : (_openBlock$1(), _createElementBlock("tr", {
                          key: 1,
                          class: _normalizeClass(["ra-record-row", { 'ra-record-row--nested': Boolean(row.folderKey) }])
                        }, [
                          _createElementVNode("td", null, [
                            _createElementVNode("article", {
                              class: _normalizeClass(["ra-record", `ra-record--${row.item.status || 'pending'}`])
                            }, [
                              _createElementVNode("div", {
                                class: "ra-row-state",
                                title: statusInfo(row.item).label
                              }, [
                                _createVNode(_component_v_icon, {
                                  icon: statusInfo(row.item).icon,
                                  color: statusInfo(row.item).color,
                                  size: "20"
                                }, null, 8, ["icon", "color"])
                              ], 8, _hoisted_30),
                              _createElementVNode("div", _hoisted_31, [
                                _createElementVNode("div", _hoisted_32, [
                                  (posterState[row.item.key]?.url)
                                    ? (_openBlock$1(), _createElementBlock("img", {
                                        key: 0,
                                        class: "ra-poster-image",
                                        src: posterState[row.item.key].url,
                                        alt: "",
                                        draggable: "false"
                                      }, null, 8, _hoisted_33))
                                    : (_openBlock$1(), _createElementBlock("div", _hoisted_34, [
                                        (posterState[row.item.key]?.loading)
                                          ? (_openBlock$1(), _createBlock$1(_component_v_progress_circular, {
                                              key: 0,
                                              indeterminate: "",
                                              size: "16",
                                              width: "2"
                                            }))
                                          : _createCommentVNode("", true),
                                        _createVNode(_component_v_icon, {
                                          icon: "mdi-filmstrip-box-multiple",
                                          size: "22"
                                        })
                                      ]))
                                ]),
                                _createElementVNode("div", _hoisted_35, [
                                  _createElementVNode("strong", {
                                    title: displayTitle(row.item)
                                  }, _toDisplayString(displayTitle(row.item)), 9, _hoisted_36),
                                  _createElementVNode("small", {
                                    title: subtitle(row.item)
                                  }, _toDisplayString(subtitle(row.item)), 9, _hoisted_37)
                                ])
                              ]),
                              _createElementVNode("div", _hoisted_38, [
                                _createElementVNode("div", {
                                  class: _normalizeClass(["ra-path ra-path--source", { 'ra-path--linked': row.item.status === 'done' }]),
                                  title: sourcePath(row.item)
                                }, [
                                  _cache[42] || (_cache[42] = _createElementVNode("span", {
                                    class: "ra-path-node",
                                    "aria-hidden": "true"
                                  }, null, -1)),
                                  _createElementVNode("span", _hoisted_40, _toDisplayString(row.item.binding_name || '下载'), 1),
                                  _createElementVNode("span", _hoisted_41, _toDisplayString(sourcePath(row.item)), 1)
                                ], 10, _hoisted_39),
                                _createElementVNode("div", {
                                  class: _normalizeClass(["ra-path", hasError(row.item) ? 'ra-path--error' : 'ra-path--destination']),
                                  title: destinationText(row.item)
                                }, [
                                  _cache[43] || (_cache[43] = _createElementVNode("span", {
                                    class: "ra-path-node",
                                    "aria-hidden": "true"
                                  }, null, -1)),
                                  _createElementVNode("span", _hoisted_43, _toDisplayString(hasError(row.item) ? '原因' : '媒体库'), 1),
                                  _createElementVNode("span", _hoisted_44, _toDisplayString(destinationText(row.item)), 1)
                                ], 10, _hoisted_42)
                              ]),
                              (choiceOf(row.item))
                                ? (_openBlock$1(), _createElementBlock("div", _hoisted_45, [
                                    _createElementVNode("div", _hoisted_46, [
                                      _createVNode(_component_v_icon, {
                                        icon: "mdi-source-branch",
                                        size: "18",
                                        color: "warning"
                                      }),
                                      _cache[44] || (_cache[44] = _createTextVNode(" 需要你选择保留哪个版本 ", -1))
                                    ]),
                                    _createElementVNode("div", _hoisted_47, _toDisplayString(row.item.reason || choiceOf(row.item).reason), 1),
                                    _createElementVNode("div", _hoisted_48, [
                                      _createElementVNode("div", null, [
                                        _cache[45] || (_cache[45] = _createElementVNode("strong", null, "媒体库现有视频", -1)),
                                        (choiceOf(row.item).existing?.length)
                                          ? (_openBlock$1(true), _createElementBlock(_Fragment, { key: 0 }, _renderList(choiceOf(row.item).existing, (file) => {
                                              return (_openBlock$1(), _createElementBlock("div", {
                                                key: file.path,
                                                class: "ra-choice-file"
                                              }, [
                                                _createTextVNode(_toDisplayString(file.name) + " · " + _toDisplayString(file.size) + " 字节 ", 1),
                                                _createElementVNode("small", null, _toDisplayString(file.path), 1)
                                              ]))
                                            }), 128))
                                          : (_openBlock$1(), _createElementBlock("div", _hoisted_49, "媒体库暂无现有视频，选择使用下载源即可入库。"))
                                      ]),
                                      _createElementVNode("div", null, [
                                        _cache[46] || (_cache[46] = _createElementVNode("strong", null, "此下载源视频", -1)),
                                        (_openBlock$1(true), _createElementBlock(_Fragment, null, _renderList(choiceOf(row.item).incoming || [], (file) => {
                                          return (_openBlock$1(), _createElementBlock("div", {
                                            key: file.path,
                                            class: "ra-choice-file"
                                          }, [
                                            _createTextVNode(_toDisplayString(file.name) + " · " + _toDisplayString(file.size) + " 字节 ", 1),
                                            _createElementVNode("small", null, _toDisplayString(file.path), 1)
                                          ]))
                                        }), 128))
                                      ])
                                    ]),
                                    (choiceOf(row.item).peers?.length)
                                      ? (_openBlock$1(), _createElementBlock("div", _hoisted_50, [
                                          _cache[47] || (_cache[47] = _createElementVNode("strong", null, "同时发现的其他待选下载源", -1)),
                                          (_openBlock$1(true), _createElementBlock(_Fragment, null, _renderList(choiceOf(row.item).peers, (peer) => {
                                            return (_openBlock$1(), _createElementBlock("div", {
                                              key: peer.key,
                                              class: "ra-choice-file"
                                            }, _toDisplayString(peer.name) + "：" + _toDisplayString((peer.videos || []).map(v => `${v.name}（${v.size} 字节）`).join('、') || '无视频信息'), 1))
                                          }), 128))
                                        ]))
                                      : _createCommentVNode("", true),
                                    _createElementVNode("div", _hoisted_51, [
                                      (_openBlock$1(true), _createElementBlock(_Fragment, null, _renderList(choiceOf(row.item).options || [], (option) => {
                                        return (_openBlock$1(), _createBlock$1(_component_v_btn, {
                                          key: option.value,
                                          size: "small",
                                          variant: "tonal",
                                          color: option.value === 'use_source' ? 'warning' : 'primary',
                                          loading: choiceBusy.value === row.item.key + ':' + option.value,
                                          disabled: Boolean(choiceBusy.value) || Boolean(action.value) || Boolean(retrying.value) || deleteSubmitting.value,
                                          title: option.description,
                                          onClick: $event => (submitChoice(row.item, option))
                                        }, {
                                          default: _withCtx(() => [
                                            _createTextVNode(_toDisplayString(option.label), 1)
                                          ]),
                                          _: 2
                                        }, 1032, ["color", "loading", "disabled", "title", "onClick"]))
                                      }), 128))
                                    ]),
                                    _cache[48] || (_cache[48] = _createElementVNode("div", { class: "text-caption text-medium-emphasis" }, " 使用此下载源时，旧媒体库作品目录会完整移入恢复区，不会删除源文件；保留媒体库则跳过本次下载，不修改现有文件。 ", -1))
                                  ]))
                                : _createCommentVNode("", true),
                              (row.item.status === 'done' && fileIssues(row.item).length)
                                ? (_openBlock$1(), _createElementBlock("div", _hoisted_52, [
                                    _createElementVNode("div", _hoisted_53, [
                                      _createVNode(_component_v_icon, {
                                        icon: "mdi-link-variant-off",
                                        size: "18",
                                        color: "warning"
                                      }),
                                      _createTextVNode(" 发现 " + _toDisplayString(fileIssues(row.item).length) + " 个文件异常，需要检查源文件或硬链接 ", 1)
                                    ]),
                                    (_openBlock$1(true), _createElementBlock(_Fragment, null, _renderList(fileIssues(row.item), (issue, idx) => {
                                      return (_openBlock$1(), _createElementBlock("div", {
                                        key: idx,
                                        class: "ra-integrity-row"
                                      }, _toDisplayString(issue.message), 1))
                                    }), 128)),
                                    _cache[49] || (_cache[49] = _createElementVNode("div", { class: "text-caption text-medium-emphasis" }, " 如果源文件已删除或移走，请恢复原下载文件；如果媒体库硬链接丢失，可在源文件恢复后重新刮削或手动匹配此条以重新建立硬链接。 ", -1))
                                  ]))
                                : _createCommentVNode("", true),
                              _createElementVNode("div", _hoisted_54, [
                                _createElementVNode("div", _hoisted_55, [
                                  _createVNode(_component_v_chip, {
                                    color: statusInfo(row.item).color,
                                    size: "small",
                                    variant: "tonal"
                                  }, {
                                    default: _withCtx(() => [
                                      _createTextVNode(_toDisplayString(statusInfo(row.item).label), 1)
                                    ]),
                                    _: 2
                                  }, 1032, ["color"]),
                                  _createVNode(_component_v_btn, {
                                    icon: "",
                                    variant: "text",
                                    color: "default",
                                    disabled: deleteSubmitting.value,
                                    "aria-label": `${displayTitle(row.item)} 的更多操作`,
                                    title: `${displayTitle(row.item)} 的更多操作`
                                  }, {
                                    default: _withCtx(() => [
                                      _createVNode(_component_v_icon, { icon: "mdi-dots-vertical" }),
                                      _createVNode(_component_v_menu, {
                                        activator: "parent",
                                        "close-on-content-click": ""
                                      }, {
                                        default: _withCtx(() => [
                                          _createVNode(_component_v_list, null, {
                                            default: _withCtx(() => [
                                              (['failed', 'unsupported'].includes(row.item.status))
                                                ? (_openBlock$1(), _createBlock$1(_component_v_list_item, {
                                                    key: 0,
                                                    disabled: Boolean(action.value) || Boolean(retrying.value) || deleteSubmitting.value,
                                                    onClick: $event => (retryRows([row.item.key]))
                                                  }, {
                                                    prepend: _withCtx(() => [
                                                      _createVNode(_component_v_icon, { icon: "mdi-refresh" })
                                                    ]),
                                                    default: _withCtx(() => [
                                                      _createVNode(_component_v_list_item_title, null, {
                                                        default: _withCtx(() => [...(_cache[50] || (_cache[50] = [
                                                          _createTextVNode("重试此条", -1)
                                                        ]))]),
                                                        _: 1
                                                      })
                                                    ]),
                                                    _: 1
                                                  }, 8, ["disabled", "onClick"]))
                                                : _createCommentVNode("", true),
                                              _createVNode(_component_v_list_item, {
                                                disabled: Boolean(action.value) || Boolean(retrying.value) || deleteSubmitting.value,
                                                onClick: $event => (openMatch(row.item, 'code'))
                                              }, {
                                                prepend: _withCtx(() => [
                                                  _createVNode(_component_v_icon, { icon: "mdi-redo-variant" })
                                                ]),
                                                default: _withCtx(() => [
                                                  _createVNode(_component_v_list_item_title, null, {
                                                    default: _withCtx(() => [...(_cache[51] || (_cache[51] = [
                                                      _createTextVNode("重新匹配", -1)
                                                    ]))]),
                                                    _: 1
                                                  })
                                                ]),
                                                _: 1
                                              }, 8, ["disabled", "onClick"]),
                                              _createVNode(_component_v_list_item, {
                                                "base-color": "error",
                                                disabled: Boolean(action.value) || Boolean(retrying.value) || deleteSubmitting.value,
                                                onClick: $event => (askDelete(row.item))
                                              }, {
                                                prepend: _withCtx(() => [
                                                  _createVNode(_component_v_icon, { icon: "mdi-trash-can-outline" })
                                                ]),
                                                default: _withCtx(() => [
                                                  _createVNode(_component_v_list_item_title, null, {
                                                    default: _withCtx(() => [...(_cache[52] || (_cache[52] = [
                                                      _createTextVNode("删除", -1)
                                                    ]))]),
                                                    _: 1
                                                  })
                                                ]),
                                                _: 1
                                              }, 8, ["disabled", "onClick"])
                                            ]),
                                            _: 2
                                          }, 1024)
                                        ]),
                                        _: 2
                                      }, 1024)
                                    ]),
                                    _: 2
                                  }, 1032, ["disabled", "aria-label", "title"])
                                ]),
                                _createElementVNode("div", _hoisted_56, [
                                  (row.item.stage)
                                    ? (_openBlock$1(), _createBlock$1(_component_v_chip, {
                                        key: 0,
                                        size: "x-small",
                                        variant: "tonal"
                                      }, {
                                        default: _withCtx(() => [
                                          _createTextVNode(_toDisplayString(row.item.stage), 1)
                                        ]),
                                        _: 2
                                      }, 1024))
                                    : _createCommentVNode("", true),
                                  (row.item.code)
                                    ? (_openBlock$1(), _createElementBlock("span", _hoisted_57, _toDisplayString(row.item.code), 1))
                                    : _createCommentVNode("", true),
                                  _createElementVNode("time", {
                                    datetime: fullTime(row.item.updated_at),
                                    title: fullTime(row.item.updated_at)
                                  }, _toDisplayString(formatTime(row.item.updated_at)), 9, _hoisted_58)
                                ])
                              ])
                            ], 2)
                          ])
                        ], 2))
                  ], 64))
                }), 128))
              ])
            ]),
            _: 1
          })),
    (status.value && filtered.value.length)
      ? (_openBlock$1(), _createElementBlock("footer", _hoisted_59, [
          (viewMode.value === 'folder')
            ? (_openBlock$1(), _createElementBlock(_Fragment, { key: 0 }, [
                _createElementVNode("span", _hoisted_60, [
                  _createVNode(_component_v_icon, {
                    icon: "mdi-folder-multiple-outline",
                    size: "16"
                  }),
                  _cache[53] || (_cache[53] = _createTextVNode(" 按下载目录归组 · 点击文件夹展开或收起 ", -1))
                ]),
                _createVNode(_component_v_btn, {
                  class: "ra-folder-batch-btn",
                  size: "small",
                  variant: "tonal",
                  color: "primary",
                  rounded: "pill",
                  "prepend-icon": "mdi-chevron-up",
                  disabled: !expandedFolderCount.value,
                  onClick: collapseAllFolders
                }, {
                  default: _withCtx(() => [...(_cache[54] || (_cache[54] = [
                    _createTextVNode("收起全部", -1)
                  ]))]),
                  _: 1
                }, 8, ["disabled"]),
                _createVNode(_component_v_btn, {
                  class: "ra-folder-batch-btn",
                  size: "small",
                  variant: "tonal",
                  color: "primary",
                  rounded: "pill",
                  "prepend-icon": "mdi-chevron-down",
                  disabled: allFoldersExpanded.value,
                  onClick: expandAllFolders
                }, {
                  default: _withCtx(() => [...(_cache[55] || (_cache[55] = [
                    _createTextVNode("展开全部", -1)
                  ]))]),
                  _: 1
                }, 8, ["disabled"]),
                _createVNode(_component_v_spacer),
                _createElementVNode("span", _hoisted_61, _toDisplayString(rangeText.value), 1)
              ], 64))
            : (_openBlock$1(), _createElementBlock(_Fragment, { key: 1 }, [
                _createVNode(_component_v_select, {
                  modelValue: pageSize.value,
                  "onUpdate:modelValue": _cache[8] || (_cache[8] = $event => ((pageSize).value = $event)),
                  items: pageSizes,
                  class: "ra-page-size",
                  variant: "solo",
                  flat: "",
                  rounded: "pill",
                  density: "compact",
                  "hide-details": "",
                  "aria-label": "每页显示条数"
                }, null, 8, ["modelValue"]),
                _createElementVNode("span", _hoisted_62, _toDisplayString(rangeText.value), 1),
                _createVNode(_component_v_spacer),
                _createVNode(_component_v_pagination, {
                  modelValue: page.value,
                  "onUpdate:modelValue": _cache[9] || (_cache[9] = $event => ((page).value = $event)),
                  length: pageCount.value,
                  "total-visible": 5,
                  density: "compact",
                  color: "primary",
                  size: "small"
                }, null, 8, ["modelValue", "length"])
              ], 64))
        ]))
      : _createCommentVNode("", true),
    _createVNode(_component_v_dialog, {
      modelValue: matchOpen.value,
      "onUpdate:modelValue": _cache[17] || (_cache[17] = $event => ((matchOpen).value = $event)),
      "max-width": "720",
      scrollable: ""
    }, {
      default: _withCtx(() => [
        (matchTarget.value)
          ? (_openBlock$1(), _createBlock$1(_component_v_card, {
              key: 0,
              rounded: "lg"
            }, {
              default: _withCtx(() => [
                _createVNode(_component_v_card_item, null, {
                  prepend: _withCtx(() => [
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
                    })
                  ]),
                  default: _withCtx(() => [
                    _createVNode(_component_v_card_title, { class: "text-subtitle-1 font-weight-bold" }, {
                      default: _withCtx(() => [...(_cache[56] || (_cache[56] = [
                        _createTextVNode("重新匹配刮削结果", -1)
                      ]))]),
                      _: 1
                    }),
                    _createVNode(_component_v_card_subtitle, { class: "text-truncate" }, {
                      default: _withCtx(() => [
                        _createTextVNode(_toDisplayString(matchTarget.value.name) + " · " + _toDisplayString(matchTarget.value.code || '待识别'), 1)
                      ]),
                      _: 1
                    })
                  ]),
                  _: 1
                }),
                _createVNode(_component_v_tabs, {
                  modelValue: matchTab.value,
                  "onUpdate:modelValue": [
                    _cache[10] || (_cache[10] = $event => ((matchTab).value = $event)),
                    onMatchTabChange
                  ],
                  color: "primary",
                  density: "comfortable"
                }, {
                  default: _withCtx(() => [
                    _createVNode(_component_v_tab, {
                      value: "code",
                      "prepend-icon": "mdi-barcode"
                    }, {
                      default: _withCtx(() => [...(_cache[57] || (_cache[57] = [
                        _createTextVNode("按番号重新匹配", -1)
                      ]))]),
                      _: 1
                    }),
                    _createVNode(_component_v_tab, {
                      value: "search",
                      "prepend-icon": "mdi-movie-search"
                    }, {
                      default: _withCtx(() => [...(_cache[58] || (_cache[58] = [
                        _createTextVNode("搜索候选影片", -1)
                      ]))]),
                      _: 1
                    })
                  ]),
                  _: 1
                }, 8, ["modelValue"]),
                _createVNode(_component_v_divider),
                _createVNode(_component_v_card_text, null, {
                  default: _withCtx(() => [
                    (activeMatchError.value)
                      ? (_openBlock$1(), _createBlock$1(_component_v_alert, {
                          key: 0,
                          type: "error",
                          variant: "tonal",
                          density: "compact",
                          class: "mb-4"
                        }, {
                          default: _withCtx(() => [
                            _createTextVNode(_toDisplayString(activeMatchError.value), 1)
                          ]),
                          _: 1
                        }))
                      : _createCommentVNode("", true),
                    _createVNode(_component_v_window, {
                      modelValue: matchTab.value,
                      "onUpdate:modelValue": _cache[15] || (_cache[15] = $event => ((matchTab).value = $event))
                    }, {
                      default: _withCtx(() => [
                        _createVNode(_component_v_window_item, { value: "code" }, {
                          default: _withCtx(() => [
                            _createVNode(_component_v_text_field, {
                              modelValue: matchCode.value,
                              "onUpdate:modelValue": [
                                _cache[11] || (_cache[11] = $event => ((matchCode).value = $event)),
                                _cache[12] || (_cache[12] = $event => (codeError.value = ''))
                              ],
                              label: "标准番号",
                              variant: "outlined",
                              "prepend-inner-icon": "mdi-barcode",
                              placeholder: "例如 ABC-123 或 FC2-PPV-1234567",
                              hint: "按番号在已启用的刮削源中重新获取标题、演员、标签、NFO 和封面",
                              "persistent-hint": "",
                              autofocus: "",
                              onKeyup: _withKeys(submitCode, ["enter"])
                            }, null, 8, ["modelValue"])
                          ]),
                          _: 1
                        }),
                        _createVNode(_component_v_window_item, { value: "search" }, {
                          default: _withCtx(() => [
                            _createElementVNode("div", _hoisted_63, [
                              _createVNode(_component_v_text_field, {
                                modelValue: matchQuery.value,
                                "onUpdate:modelValue": [
                                  _cache[13] || (_cache[13] = $event => ((matchQuery).value = $event)),
                                  _cache[14] || (_cache[14] = $event => (searchError.value = ''))
                                ],
                                class: "flex-grow-1",
                                label: "搜索番号或标题",
                                variant: "outlined",
                                "prepend-inner-icon": "mdi-magnify",
                                "hide-details": "",
                                onKeyup: _withKeys(runSearch, ["enter"])
                              }, null, 8, ["modelValue"]),
                              _createVNode(_component_v_btn, {
                                color: "primary",
                                variant: "tonal",
                                height: "56",
                                loading: searching.value,
                                "prepend-icon": "mdi-magnify",
                                onClick: runSearch
                              }, {
                                default: _withCtx(() => [...(_cache[59] || (_cache[59] = [
                                  _createTextVNode("搜索", -1)
                                ]))]),
                                _: 1
                              }, 8, ["loading"])
                            ]),
                            _cache[65] || (_cache[65] = _createElementVNode("div", { class: "text-caption text-medium-emphasis mt-2 mb-3" }, "先搜索 MetaTube 候选，再选择一条作为这个种子的刮削结果。", -1)),
                            (searching.value)
                              ? (_openBlock$1(), _createElementBlock("div", _hoisted_64, [
                                  _createVNode(_component_v_progress_circular, {
                                    indeterminate: "",
                                    color: "primary",
                                    size: "32"
                                  }),
                                  _cache[60] || (_cache[60] = _createElementVNode("div", { class: "text-caption mt-2" }, "正在搜索 MetaTube…", -1))
                                ]))
                              : (candidates.value.length)
                                ? (_openBlock$1(), _createElementBlock("div", _hoisted_65, [
                                    (_openBlock$1(true), _createElementBlock(_Fragment, null, _renderList(candidates.value, (c) => {
                                      return (_openBlock$1(), _createElementBlock("article", {
                                        key: `${c.provider}:${c.movie_id}`,
                                        class: "ra-candidate-card"
                                      }, [
                                        _createElementVNode("div", _hoisted_66, [
                                          (candidateCover(c))
                                            ? (_openBlock$1(), _createElementBlock("img", {
                                                key: 0,
                                                src: candidateCover(c),
                                                alt: "",
                                                loading: "lazy",
                                                referrerpolicy: "no-referrer",
                                                onError: $event => (candidateCoverFailed[candidateCover(c)] = true)
                                              }, null, 40, _hoisted_67))
                                            : (_openBlock$1(), _createElementBlock("div", _hoisted_68, [
                                                _createVNode(_component_v_icon, {
                                                  icon: "mdi-filmstrip",
                                                  size: "36"
                                                })
                                              ]))
                                        ]),
                                        _createElementVNode("div", _hoisted_69, [
                                          _createElementVNode("div", _hoisted_70, [
                                            _createElementVNode("h3", _hoisted_71, _toDisplayString(c._detail?.title || c.title || c.movie_id), 1),
                                            _createVNode(_component_v_btn, {
                                              size: "small",
                                              color: "primary",
                                              variant: "tonal",
                                              loading: matchSubmitting.value,
                                              onClick: $event => (chooseCandidate(c))
                                            }, {
                                              default: _withCtx(() => [...(_cache[61] || (_cache[61] = [
                                                _createTextVNode("用此结果", -1)
                                              ]))]),
                                              _: 1
                                            }, 8, ["loading", "onClick"])
                                          ]),
                                          _createElementVNode("div", _hoisted_72, [
                                            _createElementVNode("span", null, "番号：" + _toDisplayString(c._detail?.movie_id || c.number || c.movie_id), 1),
                                            _createElementVNode("span", null, "来源：" + _toDisplayString(c.provider), 1),
                                            (c._detail?.date || c.date)
                                              ? (_openBlock$1(), _createElementBlock("span", _hoisted_73, "日期：" + _toDisplayString(c._detail?.date || c.date), 1))
                                              : _createCommentVNode("", true),
                                            (c._detail?.duration)
                                              ? (_openBlock$1(), _createElementBlock("span", _hoisted_74, "时长：" + _toDisplayString(c._detail.duration) + " 分钟", 1))
                                              : _createCommentVNode("", true),
                                            (c._detail?.maker)
                                              ? (_openBlock$1(), _createElementBlock("span", _hoisted_75, "片商：" + _toDisplayString(c._detail.maker), 1))
                                              : _createCommentVNode("", true),
                                            (c._detail?.label)
                                              ? (_openBlock$1(), _createElementBlock("span", _hoisted_76, "厂牌：" + _toDisplayString(c._detail.label), 1))
                                              : _createCommentVNode("", true),
                                            (c._detail?.series)
                                              ? (_openBlock$1(), _createElementBlock("span", _hoisted_77, "系列：" + _toDisplayString(c._detail.series), 1))
                                              : _createCommentVNode("", true),
                                            (c._detail?.director)
                                              ? (_openBlock$1(), _createElementBlock("span", _hoisted_78, "导演：" + _toDisplayString(c._detail.director), 1))
                                              : _createCommentVNode("", true)
                                          ]),
                                          (c._detailState === 'loading')
                                            ? (_openBlock$1(), _createElementBlock("div", _hoisted_79, [
                                                _createVNode(_component_v_progress_circular, {
                                                  indeterminate: "",
                                                  size: "16",
                                                  width: "2"
                                                }),
                                                _cache[62] || (_cache[62] = _createTextVNode(" 正在读取并翻译标题、简介、演员和标签… ", -1))
                                              ]))
                                            : (c._detailState === 'ready')
                                              ? (_openBlock$1(), _createElementBlock(_Fragment, { key: 1 }, [
                                                  (c._detail.plot)
                                                    ? (_openBlock$1(), _createElementBlock("p", _hoisted_80, _toDisplayString(c._detail.plot), 1))
                                                    : (_openBlock$1(), _createElementBlock("p", _hoisted_81, "该来源未提供简介")),
                                                  (candidateActors(c).length)
                                                    ? (_openBlock$1(), _createElementBlock("p", _hoisted_82, [
                                                        _cache[63] || (_cache[63] = _createElementVNode("b", null, "演员：", -1)),
                                                        _createTextVNode(_toDisplayString(candidateActors(c).join('、')), 1)
                                                      ]))
                                                    : (_openBlock$1(), _createElementBlock("p", _hoisted_83, "该来源未提供演员")),
                                                  (c._detail.tags?.length)
                                                    ? (_openBlock$1(), _createElementBlock("div", _hoisted_84, [
                                                        (_openBlock$1(true), _createElementBlock(_Fragment, null, _renderList(c._detail.tags, (tag) => {
                                                          return (_openBlock$1(), _createElementBlock("span", {
                                                            key: tag,
                                                            class: "ra-candidate-tag"
                                                          }, _toDisplayString(tag), 1))
                                                        }), 128))
                                                      ]))
                                                    : _createCommentVNode("", true),
                                                  (c._detail.localization === 'partial')
                                                    ? (_openBlock$1(), _createElementBlock("p", _hoisted_85, " 部分日文暂未翻译成功，重新打开此候选会重试。 "))
                                                    : _createCommentVNode("", true)
                                                ], 64))
                                              : (c._detailState === 'error')
                                                ? (_openBlock$1(), _createElementBlock("div", _hoisted_86, [
                                                    _createTextVNode(" 详情读取失败：" + _toDisplayString(c._detailError) + " ", 1),
                                                    _createVNode(_component_v_btn, {
                                                      size: "x-small",
                                                      variant: "text",
                                                      color: "primary",
                                                      onClick: $event => (loadCandidateDetail(c, _unref(searchSeq)))
                                                    }, {
                                                      default: _withCtx(() => [...(_cache[64] || (_cache[64] = [
                                                        _createTextVNode("重试", -1)
                                                      ]))]),
                                                      _: 1
                                                    }, 8, ["onClick"])
                                                  ]))
                                                : _createCommentVNode("", true)
                                        ])
                                      ]))
                                    }), 128))
                                  ]))
                                : (searchAttempted.value)
                                  ? (_openBlock$1(), _createElementBlock("div", _hoisted_87, [
                                      _createVNode(_component_v_icon, {
                                        size: "40",
                                        color: "grey-lighten-1",
                                        icon: "mdi-movie-off-outline"
                                      }),
                                      _createElementVNode("div", _hoisted_88, _toDisplayString(searchHint.value || '没有找到候选结果'), 1)
                                    ]))
                                  : _createCommentVNode("", true)
                          ]),
                          _: 1
                        })
                      ]),
                      _: 1
                    }, 8, ["modelValue"])
                  ]),
                  _: 1
                }),
                _createVNode(_component_v_card_actions, { class: "pa-4 pt-0" }, {
                  default: _withCtx(() => [
                    _cache[68] || (_cache[68] = _createElementVNode("span", { class: "text-caption text-medium-emphasis" }, "成功后只更新该条目的媒体库结果", -1)),
                    _createVNode(_component_v_spacer),
                    _createVNode(_component_v_btn, {
                      variant: "text",
                      disabled: matchSubmitting.value,
                      onClick: _cache[16] || (_cache[16] = $event => (matchOpen.value = false))
                    }, {
                      default: _withCtx(() => [...(_cache[66] || (_cache[66] = [
                        _createTextVNode("取消", -1)
                      ]))]),
                      _: 1
                    }, 8, ["disabled"]),
                    (matchTab.value === 'code')
                      ? (_openBlock$1(), _createBlock$1(_component_v_btn, {
                          key: 0,
                          color: "primary",
                          "prepend-icon": "mdi-sync",
                          loading: matchSubmitting.value,
                          onClick: submitCode
                        }, {
                          default: _withCtx(() => [...(_cache[67] || (_cache[67] = [
                            _createTextVNode("开始重新匹配", -1)
                          ]))]),
                          _: 1
                        }, 8, ["loading"]))
                      : _createCommentVNode("", true)
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }))
          : _createCommentVNode("", true)
      ]),
      _: 1
    }, 8, ["modelValue"]),
    _createVNode(_component_v_dialog, {
      modelValue: deleteOpen.value,
      "onUpdate:modelValue": _cache[21] || (_cache[21] = $event => ((deleteOpen).value = $event)),
      "max-width": "620",
      persistent: deleteSubmitting.value,
      scrollable: ""
    }, {
      default: _withCtx(() => [
        (deleteTarget.value)
          ? (_openBlock$1(), _createBlock$1(_component_v_card, {
              key: 0,
              rounded: "lg"
            }, {
              default: _withCtx(() => [
                _createVNode(_component_v_card_item, null, {
                  prepend: _withCtx(() => [
                    _createVNode(_component_v_avatar, {
                      color: "error",
                      variant: "tonal",
                      rounded: "lg",
                      size: "44"
                    }, {
                      default: _withCtx(() => [
                        _createVNode(_component_v_icon, {
                          icon: "mdi-delete-alert-outline",
                          size: "26"
                        })
                      ]),
                      _: 1
                    })
                  ]),
                  default: _withCtx(() => [
                    _createVNode(_component_v_card_title, { class: "text-subtitle-1 font-weight-bold" }, {
                      default: _withCtx(() => [...(_cache[69] || (_cache[69] = [
                        _createTextVNode("删除刮削记录", -1)
                      ]))]),
                      _: 1
                    }),
                    _createVNode(_component_v_card_subtitle, { class: "text-truncate" }, {
                      default: _withCtx(() => [
                        _createTextVNode(_toDisplayString(displayTitle(deleteTarget.value)) + " · " + _toDisplayString(deleteTarget.value.code || '待识别'), 1)
                      ]),
                      _: 1
                    })
                  ]),
                  _: 1
                }),
                _createVNode(_component_v_divider),
                _createVNode(_component_v_card_text, null, {
                  default: _withCtx(() => [
                    _createVNode(_component_v_alert, {
                      type: "warning",
                      variant: "tonal",
                      density: "compact",
                      class: "mb-4"
                    }, {
                      default: _withCtx(() => [...(_cache[70] || (_cache[70] = [
                        _createTextVNode(" 请选择是否同时删除下载源和媒体库文件。不勾选“删除媒体库文件”时，独占的作品目录会从媒体库移入恢复区，不会被销毁；仍被其他记录引用的目录会保留。 ", -1)
                      ]))]),
                      _: 1
                    }),
                    _createElementVNode("div", _hoisted_89, [
                      _createVNode(_component_v_checkbox, {
                        modelValue: deleteSource.value,
                        "onUpdate:modelValue": _cache[18] || (_cache[18] = $event => ((deleteSource).value = $event)),
                        density: "compact",
                        "hide-details": "",
                        disabled: deleteSubmitting.value,
                        color: "error"
                      }, {
                        label: _withCtx(() => [...(_cache[71] || (_cache[71] = [
                          _createElementVNode("span", { class: "font-weight-medium" }, "同时删除源文件", -1),
                          _createElementVNode("span", { class: "text-caption text-medium-emphasis ms-1" }, "（下载目录中的该条目）", -1)
                        ]))]),
                        _: 1
                      }, 8, ["modelValue", "disabled"]),
                      _createElementVNode("div", {
                        class: "ra-delete-path",
                        title: sourcePath(deleteTarget.value)
                      }, _toDisplayString(sourcePath(deleteTarget.value)), 9, _hoisted_90)
                    ]),
                    _createElementVNode("div", _hoisted_91, [
                      _createVNode(_component_v_checkbox, {
                        modelValue: deleteDestination.value,
                        "onUpdate:modelValue": _cache[19] || (_cache[19] = $event => ((deleteDestination).value = $event)),
                        density: "compact",
                        "hide-details": "",
                        disabled: deleteSubmitting.value || !deleteTarget.value.lib_dir,
                        color: "error"
                      }, {
                        label: _withCtx(() => [
                          _cache[72] || (_cache[72] = _createElementVNode("span", { class: "font-weight-medium" }, "同时删除媒体库文件", -1)),
                          _createElementVNode("span", _hoisted_92, _toDisplayString(deleteTarget.value.lib_dir ? '（整个作品目录，含视频、NFO、海报）' : '（该记录暂无媒体库目录）'), 1)
                        ]),
                        _: 1
                      }, 8, ["modelValue", "disabled"]),
                      (deleteTarget.value.lib_dir)
                        ? (_openBlock$1(), _createElementBlock("div", {
                            key: 0,
                            class: "ra-delete-path",
                            title: deleteTarget.value.lib_dir
                          }, _toDisplayString(deleteTarget.value.lib_dir), 9, _hoisted_93))
                        : _createCommentVNode("", true)
                    ]),
                    _cache[73] || (_cache[73] = _createElementVNode("div", { class: "text-caption text-medium-emphasis mt-3" }, [
                      _createTextVNode(" 不勾选任何文件时，下载源不动；独占的媒体库目录会移入同级的隐藏目录 "),
                      _createElementVNode("code", null, ".raccoonadult-recovery"),
                      _createTextVNode("，不再出现在 Emby/飞牛媒体库中。恢复区文件目前需要从磁盘手动取回。 ")
                    ], -1))
                  ]),
                  _: 1
                }),
                _createVNode(_component_v_card_actions, { class: "pa-4 pt-0" }, {
                  default: _withCtx(() => [
                    _cache[75] || (_cache[75] = _createElementVNode("span", { class: "text-caption text-medium-emphasis" }, "源文件与媒体库是硬链接，删除一侧不会影响另一侧。", -1)),
                    _createVNode(_component_v_spacer),
                    _createVNode(_component_v_btn, {
                      variant: "text",
                      disabled: deleteSubmitting.value,
                      onClick: _cache[20] || (_cache[20] = $event => (deleteOpen.value = false))
                    }, {
                      default: _withCtx(() => [...(_cache[74] || (_cache[74] = [
                        _createTextVNode("取消", -1)
                      ]))]),
                      _: 1
                    }, 8, ["disabled"]),
                    _createVNode(_component_v_btn, {
                      color: "error",
                      variant: "flat",
                      "prepend-icon": "mdi-delete-outline",
                      loading: deleteSubmitting.value,
                      onClick: confirmDelete
                    }, {
                      default: _withCtx(() => [
                        _createTextVNode(_toDisplayString(deleteSubmitLabel.value), 1)
                      ]),
                      _: 1
                    }, 8, ["loading"])
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }))
          : _createCommentVNode("", true)
      ]),
      _: 1
    }, 8, ["modelValue", "persistent"]),
    _createVNode(_component_v_dialog, {
      "model-value": Boolean(orphanConfirm.value),
      "max-width": "560",
      "onUpdate:modelValue": _cache[24] || (_cache[24] = v => { if (!v) orphanConfirm.value = null; })
    }, {
      default: _withCtx(() => [
        (orphanConfirm.value)
          ? (_openBlock$1(), _createBlock$1(_component_v_card, {
              key: 0,
              rounded: "lg"
            }, {
              default: _withCtx(() => [
                _createVNode(_component_v_card_title, { class: "text-subtitle-1 font-weight-bold" }, {
                  default: _withCtx(() => [...(_cache[76] || (_cache[76] = [
                    _createTextVNode("把未登记残留目录移入恢复区？", -1)
                  ]))]),
                  _: 1
                }),
                _createVNode(_component_v_card_text, null, {
                  default: _withCtx(() => [
                    _createElementVNode("p", _hoisted_94, _toDisplayString(orphanConfirm.value.binding_name) + " / " + _toDisplayString(orphanConfirm.value.name) + "（" + _toDisplayString(orphanConfirm.value.file_count) + " 个文件）会从媒体库移出，不再出现在 Emby/飞牛中。", 1),
                    _cache[77] || (_cache[77] = _createElementVNode("p", { class: "text-medium-emphasis mb-0" }, [
                      _createTextVNode("文件不会被删除，可在媒体库根目录同级的 "),
                      _createElementVNode("code", null, ".raccoonadult-recovery"),
                      _createTextVNode(" 中取回。本操作不会改动下载源或其他记录。")
                    ], -1))
                  ]),
                  _: 1
                }),
                _createVNode(_component_v_card_actions, { class: "pa-4 pt-0" }, {
                  default: _withCtx(() => [
                    _createVNode(_component_v_spacer),
                    _createVNode(_component_v_btn, {
                      variant: "text",
                      disabled: Boolean(orphanBusy.value),
                      onClick: _cache[22] || (_cache[22] = $event => (orphanConfirm.value = null))
                    }, {
                      default: _withCtx(() => [...(_cache[78] || (_cache[78] = [
                        _createTextVNode("取消", -1)
                      ]))]),
                      _: 1
                    }, 8, ["disabled"]),
                    _createVNode(_component_v_btn, {
                      color: "warning",
                      variant: "flat",
                      "prepend-icon": "mdi-folder-move-outline",
                      loading: orphanBusy.value === 'quarantine:' + orphanConfirm.value.code,
                      onClick: _cache[23] || (_cache[23] = $event => (repairOrphan(orphanConfirm.value)))
                    }, {
                      default: _withCtx(() => [...(_cache[79] || (_cache[79] = [
                        _createTextVNode("移入恢复区", -1)
                      ]))]),
                      _: 1
                    }, 8, ["loading"])
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }))
          : _createCommentVNode("", true)
      ]),
      _: 1
    }, 8, ["model-value"]),
    _createVNode(_component_v_dialog, {
      "model-value": Boolean(orphanDeleteConfirm.value),
      "max-width": "580",
      persistent: Boolean(orphanBusy.value),
      "onUpdate:modelValue": _cache[27] || (_cache[27] = v => { if (!v) orphanDeleteConfirm.value = null; })
    }, {
      default: _withCtx(() => [
        (orphanDeleteConfirm.value)
          ? (_openBlock$1(), _createBlock$1(_component_v_card, {
              key: 0,
              rounded: "lg"
            }, {
              default: _withCtx(() => [
                _createVNode(_component_v_card_title, { class: "text-subtitle-1 font-weight-bold" }, {
                  default: _withCtx(() => [...(_cache[80] || (_cache[80] = [
                    _createTextVNode("永久删除这个未登记残留目录？", -1)
                  ]))]),
                  _: 1
                }),
                _createVNode(_component_v_card_text, null, {
                  default: _withCtx(() => [
                    _createElementVNode("p", _hoisted_95, _toDisplayString(orphanDeleteConfirm.value.binding_name) + " / " + _toDisplayString(orphanDeleteConfirm.value.name) + "（" + _toDisplayString(orphanDeleteConfirm.value.video_count) + " 个视频 / " + _toDisplayString(orphanDeleteConfirm.value.file_count) + " 个文件）将从磁盘永久删除。", 1),
                    _createElementVNode("div", {
                      class: "text-caption text-medium-emphasis mb-2 ra-orphan-path",
                      title: orphanDeleteConfirm.value.lib_dir
                    }, _toDisplayString(orphanDeleteConfirm.value.lib_dir), 9, _hoisted_96),
                    _cache[81] || (_cache[81] = _createElementVNode("p", { class: "text-error mb-2" }, "此操作不可恢复，不会移入恢复区。只删除该媒体库残留目录，不改动下载源、Transmission 任务、其他媒体库目录或刮削记录。", -1))
                  ]),
                  _: 1
                }),
                _createVNode(_component_v_card_actions, { class: "pa-4 pt-0" }, {
                  default: _withCtx(() => [
                    _createVNode(_component_v_spacer),
                    _createVNode(_component_v_btn, {
                      variant: "text",
                      disabled: Boolean(orphanBusy.value),
                      onClick: _cache[25] || (_cache[25] = $event => (orphanDeleteConfirm.value = null))
                    }, {
                      default: _withCtx(() => [...(_cache[82] || (_cache[82] = [
                        _createTextVNode("取消", -1)
                      ]))]),
                      _: 1
                    }, 8, ["disabled"]),
                    _createVNode(_component_v_btn, {
                      color: "error",
                      variant: "flat",
                      "prepend-icon": "mdi-delete-forever-outline",
                      loading: orphanBusy.value === 'delete:' + orphanDeleteConfirm.value.code,
                      disabled: Boolean(orphanBusy.value),
                      onClick: _cache[26] || (_cache[26] = $event => (deleteOrphan(orphanDeleteConfirm.value)))
                    }, {
                      default: _withCtx(() => [...(_cache[83] || (_cache[83] = [
                        _createTextVNode("确认永久删除", -1)
                      ]))]),
                      _: 1
                    }, 8, ["loading", "disabled"])
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }))
          : _createCommentVNode("", true)
      ]),
      _: 1
    }, 8, ["model-value", "persistent"]),
    _createVNode(_component_v_snackbar, {
      modelValue: toast.show,
      "onUpdate:modelValue": _cache[28] || (_cache[28] = $event => ((toast.show) = $event)),
      color: toast.color,
      timeout: 3200,
      location: "bottom"
    }, {
      default: _withCtx(() => [
        _createTextVNode(_toDisplayString(toast.text), 1)
      ]),
      _: 1
    }, 8, ["modelValue", "color"])
  ], 2))
}
}

};
const ScrapeDashboard = /*#__PURE__*/_export_sfc(_sfc_main$1, [['__scopeId',"data-v-85939d09"]]);

const {openBlock:_openBlock,createBlock:_createBlock} = await importShared('vue');


const _sfc_main = {
  __name: 'AppPage',
  props: {
  api: { type: Object, default: () => ({}) },
  pluginId: { type: String, default: '' },
  sourcePluginId: { type: String, default: '' },
},
  setup(__props) {

// 左侧「浣熊刮削」入口：整页刮削记录、成功/失败状态与重新匹配。


return (_ctx, _cache) => {
  return (_openBlock(), _createBlock(ScrapeDashboard, {
    api: __props.api,
    "plugin-id": __props.pluginId || __props.sourcePluginId || 'RaccoonAdult'
  }, null, 8, ["api", "plugin-id"]))
}
}

};

export { _sfc_main as default };
