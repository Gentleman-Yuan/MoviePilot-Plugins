import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'
import { unwrapDashboardResponse, stopFeedback } from '../../../plugins.v3/raccoonadult/src/utils/dashboardRuntime.js'

test('宿主以 resolved value 返回失败信封时必须抛错，不能当成 null 成功', () => {
  assert.throws(
    () => unwrapDashboardResponse({ success: false, message: '宿主拒绝保存：配置写入失败', data: null }),
    /宿主拒绝保存：配置写入失败/,
  )
  assert.throws(() => unwrapDashboardResponse({ success: false, data: null }), /操作未完成/)
})

test('成功信封解出 data；原始对象和空值保持兼容', () => {
  const result = { success: true, changed: 1, message: '已移入恢复区' }
  assert.deepEqual(unwrapDashboardResponse({ success: true, data: result }), result)
  assert.equal(unwrapDashboardResponse({ success: true, data: null }), null)
  assert.deepEqual(unwrapDashboardResponse(result), result)
  assert.deepEqual(unwrapDashboardResponse({ data: { items: [] } }), { items: [] })
  assert.equal(unwrapDashboardResponse(null), undefined)
})

test('未登记残留目录提供移入恢复区与显式永久删除，不提供磁盘恢复或入库入口', async () => {
  const source = await readFile(new URL('../../../plugins.v3/raccoonadult/src/components/ScrapeDashboard.vue', import.meta.url), 'utf8')
  assert.match(source, /codes:\s*\[item\.code\],\s*action:\s*'quarantine'/)
  assert.match(source, /\/orphans\/delete/)
  assert.match(source, /永久删除/)
  assert.match(source, /确认永久删除/)
  assert.match(source, /删除后无法恢复/)
  assert.match(source, /媒体库里有文件、但插件没有记录的文件夹/)
  assert.match(source, /插件里找不到对应的记录/)
  assert.doesNotMatch(source, /item\.recoverable|restoreLabel/)
})

test('旧手动停止反馈逻辑不回退', () => {
  assert.equal(stopFeedback({ stopped: true, message: '已请求停止' }).stopped, true)
  assert.equal(stopFeedback({ stopped: false, message: '当前没有正在运行的任务' }).color, 'info')
})

test('本页排序只保留番号、路径、状态、时间，标题和处理次数不占入口', async () => {
  const source = await readFile(new URL('../../../plugins.v3/raccoonadult/src/components/ScrapeDashboard.vue', import.meta.url), 'utf8')
  const options = source.match(/const SORT_OPTIONS = \[([\s\S]*?)\n\]/)?.[1] || ''
  assert.deepEqual(
    [...options.matchAll(/value:\s*'([^']+)'/g)].map(match => match[1]),
    ['code', 'path', 'status', 'updated_at'],
  )
  assert.doesNotMatch(options, /标题|处理次数|value:\s*'(title|attempts)'/)
  assert.match(source, /按下载目录归组/)
  assert.match(source, /文件夹模式/)
})

const DASHBOARD_URL = new URL('../../../plugins.v3/raccoonadult/src/components/ScrapeDashboard.vue', import.meta.url)

function between(text, startMarker, endMarker) {
  const from = text.indexOf(startMarker)
  assert.notEqual(from, -1, `missing start marker: ${startMarker}`)
  const to = text.indexOf(endMarker, from + startMarker.length)
  assert.notEqual(to, -1, `missing end marker: ${endMarker}`)
  return text.slice(from, to)
}

test('记录始终可直接勾选，全选只作用于当前页实际可见条目，清掉消失行且无独立批量管理开关', async () => {
  const source = await readFile(DASHBOARD_URL, 'utf8')
  assert.doesNotMatch(source, /\bbatchMode\b/)
  assert.doesNotMatch(source, /批量管理|智能助手|批量整理/)
  assert.match(source, /<v-checkbox-btn\s+class="ra-select-checkbox"\s+:model-value="selectedKeys\.has\(row\.item\.key\)"\s+:disabled="selectionBusy"[\s\S]*?@update:model-value="toggleSelectItem\(row\.item\.key\)"/)
  assert.match(source, /const allPageSelected = computed\(\(\) => visibleItems\.value\.length > 0\s*&& visibleItems\.value\.every\(item => selectedKeys\.has\(item\.key\)\)\)/)
  const selectionFns = between(source, 'function toggleSelectItem(key)', 'function bindingFor(item)')
  assert.match(selectionFns, /if \(!key \|\| selectionBusy\.value\) return/)
  assert.match(selectionFns, /if \(allPageSelected\.value\) \{\s*for \(const item of visibleItems\.value\) selectedKeys\.delete\(item\.key\)\s*\} else \{\s*for \(const item of visibleItems\.value\) selectedKeys\.add\(item\.key\)/)
  assert.doesNotMatch(selectionFns, /filtered\.value|allFilteredSelected|selectAllResults/)
  assert.match(source, /watch\(items, \(list\) => \{[\s\S]*?const active = new Set\(list\.map\(item => item\.key\)\)[\s\S]*?if \(!active\.has\(key\)\) selectedKeys\.delete\(key\)/)
  assert.match(source, /const selectionBusy = computed\(\(\) => Boolean\(action\.value\) \|\| Boolean\(retrying\.value\) \|\| Boolean\(choiceBusy\.value\) \|\| deleteSubmitting\.value\)/)
})

test('页头下方的批量工具栏只在校中记录后显示，操作按钮紧随已选数量左对齐', async () => {
  const source = await readFile(DASHBOARD_URL, 'utf8')
  const headerEnd = source.indexOf('</header>')
  const toolbarStart = source.indexOf('<div v-if="selectedCount" class="ra-batch-bar"')
  const tableStart = source.indexOf('class="ra-history-table"')
  assert.ok(headerEnd > 0 && toolbarStart > headerEnd && tableStart > toolbarStart)
  const toolbar = between(source, '<div v-if="selectedCount" class="ra-batch-bar"', '<v-progress-linear')
  assert.doesNotMatch(source, /<div v-if="filtered\.length" class="ra-batch-bar"/)
  assert.match(toolbar, /role="toolbar" aria-label="批量操作"/)
  assert.match(toolbar, /class="ra-select-page-btn"/)
  assert.match(toolbar, /allPageSelected \? '取消全选本页' : '全选本页'/)
  assert.match(toolbar, /:disabled="!visibleItems\.length \|\| selectionBusy"/)
  assert.match(toolbar, /@click="toggleSelectPage"/)
  assert.match(toolbar, /已选 <strong>\{\{ selectedCount \}\}<\/strong> 条/)
  assert.match(toolbar, /class="ra-batch-clear"[\s\S]*?@click="clearSelection"/)
  assert.match(toolbar, /class="ra-batch-reprocess"/)
  assert.match(toolbar, /:loading="action === 'reprocess'"/)
  assert.match(toolbar, /prepend-icon="mdi-refresh"[\s\S]*?@click="reprocessSelected"/)
  assert.match(toolbar, /class="ra-batch-delete"/)
  assert.match(toolbar, /@click="askBatchDelete"/)
  const actions = toolbar.slice(toolbar.indexOf('<div class="ra-batch-actions">'))
  assert.ok(actions.indexOf('ra-batch-reprocess') > 0)
  assert.ok(actions.indexOf('ra-batch-delete') > actions.indexOf('ra-batch-reprocess'))
  assert.ok(actions.indexOf('ra-batch-clear') > actions.indexOf('ra-batch-delete'))
  assert.equal((toolbar.match(/:disabled="!selectedCount \|\| selectionBusy"/g) || []).length, 3,
    '清空选择/批量重新整理/批量删除在空选择或忙碌时均不可点')
})

test('批量重新整理只向 /reprocess 提交去重且有效的已选 key，受理后才清理选择', async () => {
  const source = await readFile(DASHBOARD_URL, 'utf8')
  const fn = between(source, 'async function reprocessSelected()', 'async function submitChoice(')
  assert.match(fn, /if \(selectionBusy\.value\) return/)
  assert.match(fn, /const active = new Set\(items\.value\.map\(item => item\.key\)\)/)
  assert.match(fn, /const keys = \[\.\.\.new Set\(\[\.\.\.selectedKeys\]\s*\.filter\(key => typeof key === 'string' && key && active\.has\(key\)\)\)\]/)
  assert.match(fn, /if \(!keys\.length\) return/)
  assert.match(fn, /action\.value = 'reprocess'/)
  assert.match(fn, /await post\('\/reprocess', \{ keys \}\)/)
  assert.doesNotMatch(fn, /\/manual_match|\/retry|\/items\/batch-delete/)
  assert.match(fn, /const changed = Number\(res\?\.changed \|\| 0\)/)
  assert.match(fn, /const queued = Boolean\(res\?\.queued\)/)
  assert.match(fn, /const accepted = res\?\.success !== false\s*&& \(queued \|\| \(Boolean\(res\?\.started\) && changed > 0\)\)/)
  assert.match(fn, /else if \(queued\) \{\s*notify\(res\?\.message \|\|/)
  assert.match(fn, /else if \(!changed\) \{\s*notify\(res\?\.message \|\| '没有可重新整理的记录', 'info'\)/)
  assert.ok(fn.indexOf('else if (queued)') > 0 && fn.indexOf('else if (queued)') < fn.indexOf('else if (!changed)'),
    '排队响应先于 changed 判定处理，changed=0 的已入队响应也视为受理')
  assert.match(fn, /if \(accepted\) selectedKeys\.clear\(\)/)
  assert.match(fn, /await load\(true\)/)
  assert.match(fn, /action\.value = ''/)
  assert.equal((fn.match(/selectedKeys\.clear\(\)/g) || []).length, 1,
    '仅在受理后清理选择；失败、无可处理或未启动时保留')
})

test('单条与批量删除复用同一个底部居中弹窗，四个选项直接提交且无二次确认', async () => {
  const source = await readFile(DASHBOARD_URL, 'utf8')
  assert.equal((source.match(/class="ra-delete-overlay"/g) || []).length, 1)
  const marker = source.indexOf('content-class="ra-delete-dialog"')
  assert.notEqual(marker, -1)
  const dialogStart = source.lastIndexOf('<v-dialog', marker)
  const dialogEnd = source.indexOf('</v-dialog>', marker) + '</v-dialog>'.length
  const dialog = source.slice(dialogStart, dialogEnd)
  assert.match(dialog, /v-model="deleteOpen"/)
  assert.match(dialog, /class="ra-delete-overlay"/)
  assert.match(dialog, /:persistent="deleteSubmitting"/)
  assert.match(dialog, /scrollable/)
  assert.match(dialog, /@after-leave="resetDeleteDialog"/)
  assert.match(dialog, /<v-card v-if="deleteBatchMode \|\| deleteTarget" rounded="lg" class="ra-delete-card">/)
  assert.doesNotMatch(dialog, /<v-card v-if="deleteTarget"/)
  assert.ok(dialog.includes("{{ deleteBatchMode ? `批量删除 ${selectedCount} 条转移记录` : '删除转移记录' }}"))
  assert.match(dialog, /<v-btn\s+icon="mdi-close"\s+size="small"\s+variant="text"\s+class="ra-delete-close"/)
  assert.match(dialog, /@click="closeDeleteDialog"/)
  assert.match(dialog, /v-for="option in DELETE_OPTIONS"/)
  assert.match(dialog, /@click="confirmDelete\(option\)"/)
  assert.match(dialog, /deleteSharedInfo\.sharedDirs/)
  assert.match(dialog, /v-model="deleteSharedDestination"/)
  assert.doesNotMatch(dialog, /确认删除|再次确认|是否继续|cancelBatchDelete|ra-batch-delete-bar|<v-card-actions|@click="deleteOpen = false"/)
  assert.equal((source.match(/v-for="option in DELETE_OPTIONS"/g) || []).length, 1,
    '单条和批量共用同一组四个删除方式按钮')
  assert.match(source, /v-if="!deleteBatchMode && deleteTarget" class="ra-delete-target"/)
  const askFns = between(source, 'function askDelete(item)', 'async function confirmDelete(option)')
  assert.match(askFns, /deleteTarget\.value = item[\s\S]*?deleteOpen\.value = true/)
  assert.match(askFns, /function askBatchDelete\(\)[\s\S]*?deleteOpen\.value = true/)
  assert.match(askFns, /if \(deleteOpen\.value \|\| deleteSubmitting\.value\) return/)
  const deleteFns = between(source, 'async function confirmDelete(option)', 'function openMatch(item, tab)')
  assert.match(deleteFns, /const flags = deletePayloadForOption\(option, \{ shared: deleteSharedDestination\.value \}\)/)
  assert.match(deleteFns, /await post\('\/items\/batch-delete', \{ keys: selected, \.\.\.flags \}\)/)
  assert.match(deleteFns, /props\.api\.delete\(/)
  assert.match(deleteFns, /if \(result\.queued \|\| !failures\.length\) \{\s*selectedKeys\.clear\(\)\s*deleteOpen\.value = false/)
  assert.match(deleteFns, /for \(const key of succeeded\) selectedKeys\.delete\(key\)/)
  assert.match(deleteFns, /if \(failedKeys\.length\) \{\s*for \(const key of \[\.\.\.selectedKeys\]\) \{\s*if \(!failedKeys\.includes\(key\)\) selectedKeys\.delete\(key\)/)
  assert.equal((deleteFns.match(/selectedKeys\.clear\(\)/g) || []).length, 1,
    '仅批量删除成功或排队时清空选择，失败保留')
})

test('工具栏与底部弹窗使用宿主主题变量，旧批量开关与底部浮条样式已清理', async () => {
  const source = await readFile(DASHBOARD_URL, 'utf8')
  assert.match(source, /\.ra-delete-overlay\.v-dialog\{align-items:flex-end!important;justify-content:center!important\}/)
  assert.match(source, /\.ra-delete-overlay\.v-dialog > \.ra-delete-dialog\.v-overlay__content\{[^}]*width:min\(780px,calc\(100vw - 24px\)\)[^}]*margin:0 auto max\(12px,env\(safe-area-inset-bottom,0px\)\)\}/)
  assert.match(source, /@media\(max-width:600px\)\{\s*\.ra-delete-overlay\.v-dialog > \.ra-delete-dialog\.v-overlay__content\{[^}]*max-height:min\(90dvh,760px\)/)
  assert.match(source, /\.ra-delete-card\{[^}]*background:rgb\(var\(--v-theme-surface\)\)/)
  assert.match(source, /\.ra-delete-body\{[^}]*overflow-y:auto/)
  assert.match(source, /\.ra-delete-choice\{[^}]*white-space:normal!important/)
  assert.match(source, /\.ra-batch-bar\{[^}]*inline-size:100%/)
  assert.match(source, /\.ra-batch-bar\{[^}]*justify-content:flex-start/)
  assert.match(source, /\.ra-batch-actions\{[^}]*justify-content:flex-start/)
  assert.doesNotMatch(source, /\.ra-batch-bar\{[^}]*justify-content:space-between/)
  assert.doesNotMatch(source, /\.ra-batch-actions\{[^}]*justify-content:flex-end/)
  assert.match(source, /\[data-theme="glass"\] \.ra-batch-bar\{[^}]*var\(--glass-v3-card-background\)/)
  assert.match(source, /\.ra-batch-actions \.ra-batch-reprocess\.v-btn--variant-flat:not\(\.v-btn--disabled\)\{background:rgb\(var\(--v-theme-primary\)\)!important;color:rgb\(var\(--v-theme-on-primary\)\)!important\}/)
  assert.match(source, /\.ra-batch-actions \.ra-batch-delete\.v-btn--variant-flat:not\(\.v-btn--disabled\)\{background:rgb\(var\(--v-theme-error\)\)!important;color:rgb\(var\(--v-theme-on-error\)\)!important\}/)
  assert.doesNotMatch(source, /ra-record--batch|ra-batch-delete-bar|ra-batch-delete-choice|ra-batch-toggle/)
  assert.doesNotMatch(source, /\.ra-batch-bar\{[^}]*#[0-9a-f]{3,6}/i)
})
