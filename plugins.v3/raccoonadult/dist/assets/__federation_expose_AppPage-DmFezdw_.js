import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { _ as _export_sfc } from './_plugin-vue_export-helper-pcqpp-6-.js';

const {createElementVNode:_createElementVNode,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,Fragment:_Fragment,openBlock:_openBlock$1,createElementBlock:_createElementBlock,createCommentVNode:_createCommentVNode,resolveComponent:_resolveComponent,withCtx:_withCtx,createVNode:_createVNode,createBlock:_createBlock$1,renderList:_renderList,normalizeClass:_normalizeClass,withKeys:_withKeys} = await importShared('vue');


const _hoisted_1 = { class: "transfer-history-desktop-toolbar ra-toolbar" };
const _hoisted_2 = { class: "min-w-0 flex-1" };
const _hoisted_3 = { class: "ra-count-line" };
const _hoisted_4 = {
  key: 0,
  class: "ra-run-note"
};
const _hoisted_5 = { class: "transfer-history-desktop-tools ra-tools" };
const _hoisted_6 = {
  class: "ra-filter-row",
  role: "group",
  "aria-label": "按刮削状态筛选"
};
const _hoisted_7 = { class: "ra-filter-hint" };
const _hoisted_8 = { class: "font-weight-medium" };
const _hoisted_9 = { class: "ra-loading" };
const _hoisted_10 = {
  key: 5,
  class: "ra-empty transfer-history-desktop-empty"
};
const _hoisted_11 = { class: "ra-empty-title" };
const _hoisted_12 = { class: "ra-empty-text" };
const _hoisted_13 = ["title"];
const _hoisted_14 = { class: "transfer-history-desktop-media-cell" };
const _hoisted_15 = {
  class: "transfer-history-desktop-poster-frame rounded-md",
  "aria-hidden": "true"
};
const _hoisted_16 = { class: "transfer-history-desktop-poster-placeholder ra-poster-placeholder" };
const _hoisted_17 = { class: "transfer-history-desktop-record__identity" };
const _hoisted_18 = ["title"];
const _hoisted_19 = ["title"];
const _hoisted_20 = { class: "transfer-history-desktop-record__paths" };
const _hoisted_21 = ["title"];
const _hoisted_22 = { class: "transfer-history-path-storage" };
const _hoisted_23 = { class: "transfer-history-desktop-record__path-text ra-path-text" };
const _hoisted_24 = ["title"];
const _hoisted_25 = { class: "transfer-history-path-storage" };
const _hoisted_26 = { class: "transfer-history-desktop-record__path-text ra-path-text" };
const _hoisted_27 = { class: "transfer-history-desktop-record__facts" };
const _hoisted_28 = { class: "transfer-history-desktop-record__status" };
const _hoisted_29 = { class: "transfer-history-desktop-record__metadata num" };
const _hoisted_30 = { key: 1 };
const _hoisted_31 = ["datetime", "title"];
const _hoisted_32 = {
  key: 7,
  class: "ra-pagination transfer-history-desktop-pagination"
};
const _hoisted_33 = { class: "ra-pagination-summary" };
const _hoisted_34 = { class: "d-flex flex-wrap ga-2 align-start" };
const _hoisted_35 = {
  key: 0,
  class: "text-center py-6"
};
const _hoisted_36 = { key: 0 };
const _hoisted_37 = { key: 1 };
const _hoisted_38 = {
  key: 2,
  class: "text-center text-medium-emphasis py-8"
};
const _hoisted_39 = { class: "text-body-2 mt-2" };
const _hoisted_40 = { class: "ra-delete-option" };
const _hoisted_41 = ["title"];
const _hoisted_42 = { class: "ra-delete-option" };
const _hoisted_43 = { class: "text-caption text-medium-emphasis ms-1" };
const _hoisted_44 = ["title"];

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
const filter = ref('all');
const keyword = ref('');
const page = ref(1);
const pageSize = ref(20);
const pageSizes = [20, 50, 100, 150, 200];
const toast = reactive({ show: false, text: '', color: 'success' });

const deleteOpen = ref(false);
const deleteTarget = ref(null);
const deleteSource = ref(false);
const deleteDestination = ref(false);
const deleteSubmitting = ref(false);
const deleteSubmitLabel = computed(() => {
  if (deleteSource.value && deleteDestination.value) return '删除记录和文件'
  if (deleteSource.value) return '删除记录和源文件'
  if (deleteDestination.value) return '删除记录和媒体库文件'
  return '仅删除记录'
});

const matchOpen = ref(false);
const matchTarget = ref(null);
const matchTab = ref('code');
const matchCode = ref('');
const matchQuery = ref('');
const candidates = ref([]);
const searching = ref(false);
const searchAttempted = ref(false);
const searchHint = ref('');
// 按番号与候选搜索是两个独立表单，错误只能显示在产生它的页签里。
const codeError = ref('');
const searchError = ref('');
const activeMatchError = computed(() => matchTab.value === 'search' ? searchError.value : codeError.value);
const matchSubmitting = ref(false);
let searchSeq = 0;
let submitSeq = 0;

const STATUS = {
  done: { label: '成功', color: 'success', icon: 'mdi-check-circle-outline' },
  failed: { label: '失败', color: 'error', icon: 'mdi-alert-circle-outline' },
  pending: { label: '待处理', color: 'info', icon: 'mdi-clock-outline' },
  unsupported: { label: '无法识别', color: 'warning', icon: 'mdi-help-circle-outline' },
};
const FILTERS = [
  { value: 'all', label: '全部', icon: 'mdi-view-list-outline' },
  { value: 'done', label: '成功', icon: 'mdi-check-circle-outline' },
  { value: 'failed', label: '失败', icon: 'mdi-alert-circle-outline' },
  { value: 'pending', label: '待处理', icon: 'mdi-clock-outline' },
  { value: 'unsupported', label: '无法识别', icon: 'mdi-help-circle-outline' },
];

function unwrap(response) {
  if (response && response.success !== undefined && response.data !== undefined) return response.data
  return response?.data ?? response
}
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
const problems = computed(() => Array.isArray(status.value?.problems) ? status.value.problems : []);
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
const pageCount = computed(() => Math.max(1, Math.ceil(filtered.value.length / pageSize.value)));
const paged = computed(() => {
  const start = (page.value - 1) * pageSize.value;
  return filtered.value.slice(start, start + pageSize.value)
});
const rangeText = computed(() => {
  if (!filtered.value.length) return '共 0 条记录'
  const start = (page.value - 1) * pageSize.value + 1;
  const end = Math.min(page.value * pageSize.value, filtered.value.length);
  return `显示 ${start}–${end} / 共 ${filtered.value.length} 条`
});
const lastRunText = computed(() => {
  const run = status.value?.last_run || {};
  if (!run.finished_at) return '尚无巡检记录'
  return `上次巡检 ${formatTime(run.finished_at)}：扫描 ${run.scanned || 0} 条，处理 ${run.processed || 0} 条，`
    + `成功 ${run.done || 0}，失败 ${run.failed || 0}`
});

watch([filtered, pageSize], () => {
  if (page.value > pageCount.value) page.value = pageCount.value;
  if (page.value < 1) page.value = 1;
});

function filterCount(value) {
  return value === 'all' ? items.value.length : Number(counts.value[value] || 0)
}
function onFilter(value) {
  filter.value = value;
  page.value = 1;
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
  if (!silent) loading.value = true;
  try {
    const data = unwrap(await props.api.get(`${base.value}/status`));
    if (!data || typeof data !== 'object') throw new Error('后端未返回状态')
    status.value = data;
    loadError.value = '';
  } catch (e) {
    loadError.value = '读取刮削状态失败：' + errorText(e);
  } finally {
    if (!silent) loading.value = false;
  }
}
async function post(path, payload = {}) {
  return unwrap(await props.api.post(`${base.value}${path}`, payload))
}
async function runNow() {
  if (action.value) return
  action.value = 'run';
  try {
    const res = await post('/run', { limit: status.value?.run_limit });
    if (res?.started) notify(res.message || '已开始巡检');
    else notify(res?.message || '无法开始巡检', 'error');
    await load(true);
  } catch (e) {
    notify('开始巡检失败：' + errorText(e), 'error');
  } finally {
    action.value = '';
  }
}
async function stopNow() {
  if (action.value) return
  action.value = 'stop';
  try {
    const res = await post('/stop');
    notify(res?.message || '已请求停止');
    setTimeout(() => load(true), 600);
  } catch (e) {
    notify('停止失败：' + errorText(e), 'error');
  } finally {
    action.value = '';
  }
}
function askDelete(item) {
  if (!item || action.value || deleteSubmitting.value) return
  deleteTarget.value = item;
  deleteSource.value = false;
  deleteDestination.value = false;
  deleteOpen.value = true;
}
async function confirmDelete() {
  if (!deleteTarget.value || deleteSubmitting.value) return
  deleteSubmitting.value = true;
  try {
    const result = unwrap(await props.api.delete(`${base.value}/items`, {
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
    notify(result.message || '已删除刮削记录');
    await load(true);
  } catch (e) {
    notify('删除失败：' + errorText(e), 'error');
  } finally {
    deleteSubmitting.value = false;
  }
}

function openMatch(item, tab) {
  if (!item) return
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
    const res = unwrap(await props.api.post(`${base.value}/search`, { query: q }));
    if (seq !== searchSeq || !matchOpen.value) return
    candidates.value = Array.isArray(res?.items) ? res.items : [];
    searchAttempted.value = true;
    if (!res?.success) {
      searchError.value = res?.message || '搜索失败';
      candidates.value = [];
    } else if (!candidates.value.length) {
      searchHint.value = res.message || '没有找到候选结果，可更换关键词或改用番号重试';
    }
  } catch (e) {
    if (seq !== searchSeq || !matchOpen.value) return
    searchError.value = '搜索失败：' + errorText(e);
    candidates.value = [];
  } finally {
    if (seq === searchSeq) searching.value = false;
  }
}
async function submitMatch(extra) {
  if (matchSubmitting.value || !matchTarget.value) return
  const tab = matchTab.value === 'search' ? 'search' : 'code';
  const seq = ++submitSeq;
  const fail = message => {
    if (tab === 'search') searchError.value = message;
    else codeError.value = message;
  };
  matchSubmitting.value = true;
  if (tab === 'search') searchError.value = '';
  else codeError.value = '';
  try {
    const payload = { key: matchTarget.value.key, ...extra };
    const res = unwrap(await post('/manual_match', payload));
    if (seq !== submitSeq || !matchOpen.value) return
    if (!res?.started) {
      fail(res?.message || '无法开始这次匹配');
      return
    }
    matchOpen.value = false;
    notify(res.message || '已提交手动匹配');
    setTimeout(() => load(true), 500);
    setTimeout(() => load(true), 1800);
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
  load();
  pollTimer = setInterval(() => {
    if (!document.hidden && !matchOpen.value) load(true);
  }, 3000);
});
onBeforeUnmount(() => {
  if (pollTimer) clearInterval(pollTimer);
});

return (_ctx, _cache) => {
  const _component_v_chip = _resolveComponent("v-chip");
  const _component_v_text_field = _resolveComponent("v-text-field");
  const _component_v_btn = _resolveComponent("v-btn");
  const _component_v_progress_linear = _resolveComponent("v-progress-linear");
  const _component_v_alert = _resolveComponent("v-alert");
  const _component_v_progress_circular = _resolveComponent("v-progress-circular");
  const _component_v_table = _resolveComponent("v-table");
  const _component_v_icon = _resolveComponent("v-icon");
  const _component_v_list_item_title = _resolveComponent("v-list-item-title");
  const _component_v_list_item = _resolveComponent("v-list-item");
  const _component_v_list = _resolveComponent("v-list");
  const _component_v_menu = _resolveComponent("v-menu");
  const _component_v_select = _resolveComponent("v-select");
  const _component_v_spacer = _resolveComponent("v-spacer");
  const _component_v_pagination = _resolveComponent("v-pagination");
  const _component_v_avatar = _resolveComponent("v-avatar");
  const _component_v_card_title = _resolveComponent("v-card-title");
  const _component_v_card_subtitle = _resolveComponent("v-card-subtitle");
  const _component_v_card_item = _resolveComponent("v-card-item");
  const _component_v_tab = _resolveComponent("v-tab");
  const _component_v_tabs = _resolveComponent("v-tabs");
  const _component_v_divider = _resolveComponent("v-divider");
  const _component_v_window_item = _resolveComponent("v-window-item");
  const _component_v_list_item_subtitle = _resolveComponent("v-list-item-subtitle");
  const _component_v_window = _resolveComponent("v-window");
  const _component_v_card_text = _resolveComponent("v-card-text");
  const _component_v_card_actions = _resolveComponent("v-card-actions");
  const _component_v_card = _resolveComponent("v-card");
  const _component_v_dialog = _resolveComponent("v-dialog");
  const _component_v_checkbox = _resolveComponent("v-checkbox");
  const _component_v_snackbar = _resolveComponent("v-snackbar");

  return (_openBlock$1(), _createElementBlock("section", {
    class: _normalizeClass(["ra-page transfer-history-desktop-page", { 'ra-page--compact': __props.compact }])
  }, [
    _createElementVNode("header", _hoisted_1, [
      _createElementVNode("div", _hoisted_2, [
        _cache[19] || (_cache[19] = _createElementVNode("h2", { class: "ms-1 truncate text-2xl font-bold leading-7 text-high-emphasis sm:overflow-visible sm:text-3xl sm:leading-9 md:mb-0" }, [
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
          (status.value)
            ? (_openBlock$1(), _createElementBlock("span", _hoisted_4, "MetaTube 自动巡检 · 每 " + _toDisplayString(intervalText.value) + "一次 · 每轮最多 " + _toDisplayString(status.value.run_limit || 5) + " 条", 1))
            : _createCommentVNode("", true)
        ])
      ]),
      _createElementVNode("div", _hoisted_5, [
        _createVNode(_component_v_text_field, {
          modelValue: keyword.value,
          "onUpdate:modelValue": _cache[0] || (_cache[0] = $event => ((keyword).value = $event)),
          class: "transfer-history-desktop-search ra-search",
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
        (running.value)
          ? (_openBlock$1(), _createBlock$1(_component_v_btn, {
              key: 0,
              icon: "mdi-stop",
              variant: "tonal",
              color: "error",
              loading: action.value === 'stop',
              disabled: Boolean(action.value) && action.value !== 'stop',
              title: "停止当前巡检",
              "aria-label": "停止当前巡检",
              onClick: stopNow
            }, null, 8, ["loading", "disabled"]))
          : _createCommentVNode("", true),
        _createVNode(_component_v_btn, {
          icon: "mdi-play",
          variant: "tonal",
          color: "primary",
          loading: action.value === 'run',
          disabled: running.value || !enabled.value || Boolean(action.value),
          title: "立即巡检一次",
          "aria-label": "立即巡检一次",
          onClick: runNow
        }, null, 8, ["loading", "disabled"]),
        _createVNode(_component_v_btn, {
          icon: "mdi-refresh",
          variant: "tonal",
          loading: loading.value && Boolean(status.value),
          disabled: Boolean(action.value),
          title: "刷新刮削记录",
          "aria-label": "刷新刮削记录",
          onClick: _cache[1] || (_cache[1] = $event => (load()))
        }, null, 8, ["loading", "disabled"])
      ])
    ]),
    _createElementVNode("div", _hoisted_6, [
      (_openBlock$1(), _createElementBlock(_Fragment, null, _renderList(FILTERS, (f) => {
        return _createVNode(_component_v_chip, {
          key: f.value,
          color: filter.value === f.value ? (f.value === 'all' ? 'primary' : STATUS[f.value]?.color) : undefined,
          variant: filter.value === f.value ? 'flat' : 'tonal',
          "prepend-icon": f.icon,
          size: "small",
          onClick: $event => (onFilter(f.value))
        }, {
          default: _withCtx(() => [
            _createTextVNode(_toDisplayString(f.label) + " " + _toDisplayString(filterCount(f.value)), 1)
          ]),
          _: 2
        }, 1032, ["color", "variant", "prepend-icon", "onClick"])
      }), 64)),
      _createElementVNode("span", _hoisted_7, _toDisplayString(running.value ? '正在巡检，记录会自动刷新…' : lastRunText.value), 1)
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
          "onClick:close": _cache[2] || (_cache[2] = $event => (loadError.value = ''))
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
          default: _withCtx(() => [...(_cache[20] || (_cache[20] = [
            _createTextVNode(" 插件尚未启用。请到卡片右上角「更多 → 设置」中启用并保存，自动巡检才会开始。 ", -1)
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
              _createElementVNode("div", _hoisted_8, "当前配置有 " + _toDisplayString(problems.value.length) + " 项需要处理", 1),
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
    (!status.value && loading.value)
      ? (_openBlock$1(), _createBlock$1(_component_v_table, {
          key: 4,
          class: "ra-history-table ra-history-table--loading"
        }, {
          default: _withCtx(() => [
            _createElementVNode("div", _hoisted_9, [
              _createVNode(_component_v_progress_circular, {
                indeterminate: "",
                color: "primary",
                size: "34"
              }),
              _cache[21] || (_cache[21] = _createElementVNode("span", null, "正在读取刮削记录…", -1))
            ])
          ]),
          _: 1
        }))
      : (!filtered.value.length)
        ? (_openBlock$1(), _createElementBlock("div", _hoisted_10, [
            _createVNode(_component_v_icon, {
              size: "48",
              icon: "mdi-movie-open-outline"
            }),
            _createElementVNode("div", _hoisted_11, _toDisplayString(items.value.length ? '没有符合筛选条件的记录' : '还没有刮削记录'), 1),
            _createElementVNode("div", _hoisted_12, _toDisplayString(items.value.length ? '换一个状态或关键词试试。' : '自动巡检开始后，扫描过的种子、成功与失败结果都会显示在这里。'), 1),
            (items.value.length)
              ? (_openBlock$1(), _createBlock$1(_component_v_btn, {
                  key: 0,
                  variant: "tonal",
                  size: "small",
                  onClick: _cache[3] || (_cache[3] = $event => {keyword.value = ''; onFilter('all');})
                }, {
                  default: _withCtx(() => [...(_cache[22] || (_cache[22] = [
                    _createTextVNode("清除筛选", -1)
                  ]))]),
                  _: 1
                }))
              : _createCommentVNode("", true)
          ]))
        : (_openBlock$1(), _createBlock$1(_component_v_table, {
            key: 6,
            class: "ra-history-table transfer-history-desktop-virtual"
          }, {
            default: _withCtx(() => [
              _createElementVNode("tbody", null, [
                (_openBlock$1(true), _createElementBlock(_Fragment, null, _renderList(paged.value, (item) => {
                  return (_openBlock$1(), _createElementBlock("tr", {
                    key: item.key,
                    class: "transfer-history-desktop-record-row"
                  }, [
                    _createElementVNode("td", null, [
                      _createElementVNode("article", {
                        class: _normalizeClass(["transfer-history-desktop-record ra-record", `ra-record--${item.status || 'pending'}`])
                      }, [
                        _createElementVNode("div", {
                          class: "ra-row-state",
                          title: statusInfo(item).label
                        }, [
                          _createVNode(_component_v_icon, {
                            icon: statusInfo(item).icon,
                            color: statusInfo(item).color,
                            size: "20"
                          }, null, 8, ["icon", "color"])
                        ], 8, _hoisted_13),
                        _createElementVNode("div", _hoisted_14, [
                          _createElementVNode("div", _hoisted_15, [
                            _createElementVNode("div", _hoisted_16, [
                              _createVNode(_component_v_icon, {
                                icon: "mdi-filmstrip-box-multiple",
                                size: "22"
                              })
                            ])
                          ]),
                          _createElementVNode("div", _hoisted_17, [
                            _createElementVNode("strong", {
                              title: displayTitle(item)
                            }, _toDisplayString(displayTitle(item)), 9, _hoisted_18),
                            _createElementVNode("small", {
                              title: subtitle(item)
                            }, _toDisplayString(subtitle(item)), 9, _hoisted_19)
                          ])
                        ]),
                        _createElementVNode("div", _hoisted_20, [
                          _createElementVNode("div", {
                            class: _normalizeClass(["transfer-history-desktop-record__path transfer-history-path--source", { 'transfer-history-path--linked': item.status === 'done' }]),
                            title: sourcePath(item)
                          }, [
                            _cache[23] || (_cache[23] = _createElementVNode("span", {
                              class: "transfer-history-path-node",
                              "aria-hidden": "true"
                            }, null, -1)),
                            _createElementVNode("span", _hoisted_22, _toDisplayString(item.binding_name || '下载'), 1),
                            _createElementVNode("span", _hoisted_23, _toDisplayString(sourcePath(item)), 1)
                          ], 10, _hoisted_21),
                          _createElementVNode("div", {
                            class: _normalizeClass(["transfer-history-desktop-record__path", hasError(item) ? 'ra-path-error' : 'transfer-history-path--destination']),
                            title: destinationText(item)
                          }, [
                            _cache[24] || (_cache[24] = _createElementVNode("span", {
                              class: "transfer-history-path-node",
                              "aria-hidden": "true"
                            }, null, -1)),
                            _createElementVNode("span", _hoisted_25, _toDisplayString(hasError(item) ? '原因' : '媒体库'), 1),
                            _createElementVNode("span", _hoisted_26, _toDisplayString(destinationText(item)), 1)
                          ], 10, _hoisted_24)
                        ]),
                        _createElementVNode("div", _hoisted_27, [
                          _createElementVNode("div", _hoisted_28, [
                            _createVNode(_component_v_chip, {
                              color: statusInfo(item).color,
                              size: "small",
                              variant: "tonal"
                            }, {
                              default: _withCtx(() => [
                                _createTextVNode(_toDisplayString(statusInfo(item).label), 1)
                              ]),
                              _: 2
                            }, 1032, ["color"]),
                            _createVNode(_component_v_btn, {
                              icon: "",
                              variant: "text",
                              color: "default",
                              disabled: deleteSubmitting.value,
                              "aria-label": `${displayTitle(item)} 的更多操作`,
                              title: `${displayTitle(item)} 的更多操作`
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
                                        _createVNode(_component_v_list_item, {
                                          disabled: Boolean(action.value) || deleteSubmitting.value,
                                          onClick: $event => (openMatch(item, 'code'))
                                        }, {
                                          prepend: _withCtx(() => [
                                            _createVNode(_component_v_icon, { icon: "mdi-redo-variant" })
                                          ]),
                                          default: _withCtx(() => [
                                            _createVNode(_component_v_list_item_title, null, {
                                              default: _withCtx(() => [...(_cache[25] || (_cache[25] = [
                                                _createTextVNode("重新匹配", -1)
                                              ]))]),
                                              _: 1
                                            })
                                          ]),
                                          _: 1
                                        }, 8, ["disabled", "onClick"]),
                                        _createVNode(_component_v_list_item, {
                                          "base-color": "error",
                                          disabled: Boolean(action.value) || deleteSubmitting.value || running.value,
                                          onClick: $event => (askDelete(item))
                                        }, {
                                          prepend: _withCtx(() => [
                                            _createVNode(_component_v_icon, { icon: "mdi-trash-can-outline" })
                                          ]),
                                          default: _withCtx(() => [
                                            _createVNode(_component_v_list_item_title, null, {
                                              default: _withCtx(() => [
                                                _createTextVNode(_toDisplayString(running.value ? '正在巡检，完成后再删除' : '删除'), 1)
                                              ]),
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
                          _createElementVNode("div", _hoisted_29, [
                            (item.stage)
                              ? (_openBlock$1(), _createBlock$1(_component_v_chip, {
                                  key: 0,
                                  size: "x-small",
                                  variant: "tonal"
                                }, {
                                  default: _withCtx(() => [
                                    _createTextVNode(_toDisplayString(item.stage), 1)
                                  ]),
                                  _: 2
                                }, 1024))
                              : _createCommentVNode("", true),
                            (item.code)
                              ? (_openBlock$1(), _createElementBlock("span", _hoisted_30, _toDisplayString(item.code), 1))
                              : _createCommentVNode("", true),
                            _createElementVNode("time", {
                              datetime: fullTime(item.updated_at),
                              title: fullTime(item.updated_at)
                            }, _toDisplayString(formatTime(item.updated_at)), 9, _hoisted_31)
                          ])
                        ])
                      ], 2)
                    ])
                  ]))
                }), 128))
              ])
            ]),
            _: 1
          })),
    (status.value && filtered.value.length)
      ? (_openBlock$1(), _createElementBlock("footer", _hoisted_32, [
          _createVNode(_component_v_select, {
            modelValue: pageSize.value,
            "onUpdate:modelValue": _cache[4] || (_cache[4] = $event => ((pageSize).value = $event)),
            items: pageSizes,
            class: "ra-page-size transfer-history-pagination__size",
            variant: "solo",
            flat: "",
            rounded: "pill",
            density: "compact",
            "hide-details": "",
            "aria-label": "每页显示条数"
          }, null, 8, ["modelValue"]),
          _createElementVNode("span", _hoisted_33, _toDisplayString(rangeText.value), 1),
          _createVNode(_component_v_spacer),
          _createVNode(_component_v_pagination, {
            modelValue: page.value,
            "onUpdate:modelValue": _cache[5] || (_cache[5] = $event => ((page).value = $event)),
            length: pageCount.value,
            "total-visible": 5,
            density: "compact",
            color: "primary",
            size: "small"
          }, null, 8, ["modelValue", "length"])
        ]))
      : _createCommentVNode("", true),
    _createVNode(_component_v_dialog, {
      modelValue: matchOpen.value,
      "onUpdate:modelValue": _cache[13] || (_cache[13] = $event => ((matchOpen).value = $event)),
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
                      default: _withCtx(() => [...(_cache[26] || (_cache[26] = [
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
                    _cache[6] || (_cache[6] = $event => ((matchTab).value = $event)),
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
                      default: _withCtx(() => [...(_cache[27] || (_cache[27] = [
                        _createTextVNode("按番号重新匹配", -1)
                      ]))]),
                      _: 1
                    }),
                    _createVNode(_component_v_tab, {
                      value: "search",
                      "prepend-icon": "mdi-movie-search"
                    }, {
                      default: _withCtx(() => [...(_cache[28] || (_cache[28] = [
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
                      "onUpdate:modelValue": _cache[11] || (_cache[11] = $event => ((matchTab).value = $event))
                    }, {
                      default: _withCtx(() => [
                        _createVNode(_component_v_window_item, { value: "code" }, {
                          default: _withCtx(() => [
                            _createVNode(_component_v_text_field, {
                              modelValue: matchCode.value,
                              "onUpdate:modelValue": [
                                _cache[7] || (_cache[7] = $event => ((matchCode).value = $event)),
                                _cache[8] || (_cache[8] = $event => (codeError.value = ''))
                              ],
                              label: "标准番号",
                              variant: "outlined",
                              "prepend-inner-icon": "mdi-barcode",
                              placeholder: "例如 ABC-123 或 FC2-PPV-1234567",
                              hint: "按番号在 MetaTube 中重新获取标题、演员、标签、NFO 和封面",
                              "persistent-hint": "",
                              autofocus: "",
                              onKeyup: _withKeys(submitCode, ["enter"])
                            }, null, 8, ["modelValue"])
                          ]),
                          _: 1
                        }),
                        _createVNode(_component_v_window_item, { value: "search" }, {
                          default: _withCtx(() => [
                            _createElementVNode("div", _hoisted_34, [
                              _createVNode(_component_v_text_field, {
                                modelValue: matchQuery.value,
                                "onUpdate:modelValue": [
                                  _cache[9] || (_cache[9] = $event => ((matchQuery).value = $event)),
                                  _cache[10] || (_cache[10] = $event => (searchError.value = ''))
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
                                default: _withCtx(() => [...(_cache[29] || (_cache[29] = [
                                  _createTextVNode("搜索", -1)
                                ]))]),
                                _: 1
                              }, 8, ["loading"])
                            ]),
                            _cache[32] || (_cache[32] = _createElementVNode("div", { class: "text-caption text-medium-emphasis mt-2 mb-3" }, "先搜索 MetaTube 候选，再选择一条作为这个种子的刮削结果。", -1)),
                            (searching.value)
                              ? (_openBlock$1(), _createElementBlock("div", _hoisted_35, [
                                  _createVNode(_component_v_progress_circular, {
                                    indeterminate: "",
                                    color: "primary",
                                    size: "32"
                                  }),
                                  _cache[30] || (_cache[30] = _createElementVNode("div", { class: "text-caption mt-2" }, "正在搜索 MetaTube…", -1))
                                ]))
                              : (candidates.value.length)
                                ? (_openBlock$1(), _createBlock$1(_component_v_list, {
                                    key: 1,
                                    variant: "tonal",
                                    density: "compact",
                                    rounded: "lg",
                                    borders: "",
                                    class: "ra-candidates"
                                  }, {
                                    default: _withCtx(() => [
                                      (_openBlock$1(true), _createElementBlock(_Fragment, null, _renderList(candidates.value, (c) => {
                                        return (_openBlock$1(), _createBlock$1(_component_v_list_item, {
                                          key: `${c.provider}:${c.movie_id}`
                                        }, {
                                          prepend: _withCtx(() => [
                                            _createVNode(_component_v_avatar, {
                                              color: "primary",
                                              variant: "tonal",
                                              rounded: "lg",
                                              size: "38"
                                            }, {
                                              default: _withCtx(() => [
                                                _createVNode(_component_v_icon, { icon: "mdi-filmstrip" })
                                              ]),
                                              _: 1
                                            })
                                          ]),
                                          append: _withCtx(() => [
                                            _createVNode(_component_v_btn, {
                                              size: "small",
                                              color: "primary",
                                              variant: "tonal",
                                              loading: matchSubmitting.value,
                                              onClick: $event => (chooseCandidate(c))
                                            }, {
                                              default: _withCtx(() => [...(_cache[31] || (_cache[31] = [
                                                _createTextVNode("用此结果", -1)
                                              ]))]),
                                              _: 1
                                            }, 8, ["loading", "onClick"])
                                          ]),
                                          default: _withCtx(() => [
                                            _createVNode(_component_v_list_item_title, { class: "font-weight-medium" }, {
                                              default: _withCtx(() => [
                                                _createTextVNode(_toDisplayString(c.number || c.movie_id) + " · " + _toDisplayString(c.title), 1)
                                              ]),
                                              _: 2
                                            }, 1024),
                                            _createVNode(_component_v_list_item_subtitle, null, {
                                              default: _withCtx(() => [
                                                _createTextVNode(_toDisplayString(c.provider), 1),
                                                (c.date)
                                                  ? (_openBlock$1(), _createElementBlock("span", _hoisted_36, " · " + _toDisplayString(c.date), 1))
                                                  : _createCommentVNode("", true),
                                                (c.actors?.length)
                                                  ? (_openBlock$1(), _createElementBlock("span", _hoisted_37, " · " + _toDisplayString(c.actors.slice(0, 4).join('、')), 1))
                                                  : _createCommentVNode("", true)
                                              ]),
                                              _: 2
                                            }, 1024)
                                          ]),
                                          _: 2
                                        }, 1024))
                                      }), 128))
                                    ]),
                                    _: 1
                                  }))
                                : (searchAttempted.value)
                                  ? (_openBlock$1(), _createElementBlock("div", _hoisted_38, [
                                      _createVNode(_component_v_icon, {
                                        size: "40",
                                        color: "grey-lighten-1",
                                        icon: "mdi-movie-off-outline"
                                      }),
                                      _createElementVNode("div", _hoisted_39, _toDisplayString(searchHint.value || '没有找到候选结果'), 1)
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
                    _cache[35] || (_cache[35] = _createElementVNode("span", { class: "text-caption text-medium-emphasis" }, "成功后只更新该条目的媒体库结果", -1)),
                    _createVNode(_component_v_spacer),
                    _createVNode(_component_v_btn, {
                      variant: "text",
                      disabled: matchSubmitting.value,
                      onClick: _cache[12] || (_cache[12] = $event => (matchOpen.value = false))
                    }, {
                      default: _withCtx(() => [...(_cache[33] || (_cache[33] = [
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
                          default: _withCtx(() => [...(_cache[34] || (_cache[34] = [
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
      "onUpdate:modelValue": _cache[17] || (_cache[17] = $event => ((deleteOpen).value = $event)),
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
                      default: _withCtx(() => [...(_cache[36] || (_cache[36] = [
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
                      default: _withCtx(() => [...(_cache[37] || (_cache[37] = [
                        _createTextVNode(" 删除后无法恢复。请选择是否同时删除下载源和媒体库文件；未勾选的文件会保留。 ", -1)
                      ]))]),
                      _: 1
                    }),
                    _createElementVNode("div", _hoisted_40, [
                      _createVNode(_component_v_checkbox, {
                        modelValue: deleteSource.value,
                        "onUpdate:modelValue": _cache[14] || (_cache[14] = $event => ((deleteSource).value = $event)),
                        density: "compact",
                        "hide-details": "",
                        disabled: deleteSubmitting.value,
                        color: "error"
                      }, {
                        label: _withCtx(() => [...(_cache[38] || (_cache[38] = [
                          _createElementVNode("span", { class: "font-weight-medium" }, "同时删除源文件", -1),
                          _createElementVNode("span", { class: "text-caption text-medium-emphasis ms-1" }, "（下载目录中的该条目）", -1)
                        ]))]),
                        _: 1
                      }, 8, ["modelValue", "disabled"]),
                      _createElementVNode("div", {
                        class: "ra-delete-path",
                        title: sourcePath(deleteTarget.value)
                      }, _toDisplayString(sourcePath(deleteTarget.value)), 9, _hoisted_41)
                    ]),
                    _createElementVNode("div", _hoisted_42, [
                      _createVNode(_component_v_checkbox, {
                        modelValue: deleteDestination.value,
                        "onUpdate:modelValue": _cache[15] || (_cache[15] = $event => ((deleteDestination).value = $event)),
                        density: "compact",
                        "hide-details": "",
                        disabled: deleteSubmitting.value || !deleteTarget.value.lib_dir,
                        color: "error"
                      }, {
                        label: _withCtx(() => [
                          _cache[39] || (_cache[39] = _createElementVNode("span", { class: "font-weight-medium" }, "同时删除媒体库文件", -1)),
                          _createElementVNode("span", _hoisted_43, _toDisplayString(deleteTarget.value.lib_dir ? '（整个作品目录，含视频、NFO、海报）' : '（该记录暂无媒体库目录）'), 1)
                        ]),
                        _: 1
                      }, 8, ["modelValue", "disabled"]),
                      (deleteTarget.value.lib_dir)
                        ? (_openBlock$1(), _createElementBlock("div", {
                            key: 0,
                            class: "ra-delete-path",
                            title: deleteTarget.value.lib_dir
                          }, _toDisplayString(deleteTarget.value.lib_dir), 9, _hoisted_44))
                        : _createCommentVNode("", true)
                    ]),
                    _cache[40] || (_cache[40] = _createElementVNode("div", { class: "text-caption text-medium-emphasis mt-3" }, " 不勾选任何文件时只删除这条记录，下载文件与媒体库文件都会保留。 ", -1))
                  ]),
                  _: 1
                }),
                _createVNode(_component_v_card_actions, { class: "pa-4 pt-0" }, {
                  default: _withCtx(() => [
                    _cache[42] || (_cache[42] = _createElementVNode("span", { class: "text-caption text-medium-emphasis" }, "源文件与媒体库是硬链接，删除一侧不会影响另一侧。", -1)),
                    _createVNode(_component_v_spacer),
                    _createVNode(_component_v_btn, {
                      variant: "text",
                      disabled: deleteSubmitting.value,
                      onClick: _cache[16] || (_cache[16] = $event => (deleteOpen.value = false))
                    }, {
                      default: _withCtx(() => [...(_cache[41] || (_cache[41] = [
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
    _createVNode(_component_v_snackbar, {
      modelValue: toast.show,
      "onUpdate:modelValue": _cache[18] || (_cache[18] = $event => ((toast.show) = $event)),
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
const ScrapeDashboard = /*#__PURE__*/_export_sfc(_sfc_main$1, [['__scopeId',"data-v-97966502"]]);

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
