import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { buildFolderGroups, buildFolderRows } from '../../src/utils/dashboardFolders.js'

const bindings = [
  { id: 'b-wuma', name: '成人无码', download_root: '/Alpha/无码/' },
  { id: 'b-yuma', name: '', download_root: '/Alpha/有码' },
  { id: 'b-empty', name: '空目录', download_root: '/Alpha/空目录' },
]

const items = [
  { key: 'u1', binding_id: 'b-wuma', binding_name: '成人无码', name: 'U1', status: 'done' },
  { key: 'y1', binding_id: 'b-yuma', binding_name: '', name: 'Y1', status: 'done' },
  { key: 'u2', binding_id: 'b-wuma', binding_name: '成人无码', name: 'U2', status: 'failed' },
  { key: 'u3', binding_id: 'b-wuma', binding_name: '成人无码', name: 'U3', status: 'pending' },
  { key: 'u4', binding_id: 'b-wuma', binding_name: '成人无码', name: 'U4', status: 'unsupported' },
  { key: 'legacy', binding_id: 'legacy-adult-wuma', binding_name: '成人无码', name: 'L1', status: 'done' },
  { key: 'orphan', binding_id: '', binding_name: '', name: 'O1', status: 'mystery' },
  { key: 'old', binding_id: 'legacy-old-yuma', binding_name: '旧有码', name: 'O2', status: 'done' },
]

test('folder mode uses active bindings, keeps history separate, and preserves configured order', () => {
  const before = JSON.stringify(items)
  const groups = buildFolderGroups(items, bindings)

  assert.equal(JSON.stringify(items), before, 'grouping must not rearrange or annotate status records')
  assert.deepEqual(groups.map(group => group.key), [
    'binding:b-wuma', 'binding:b-yuma',
    'history:legacy-adult-wuma', 'history:legacy-old-yuma', 'history:unbound',
  ])

  const [wuma, yuma, legacy, old, unbound] = groups
  assert.equal(wuma.name, '成人无码')
  assert.equal(wuma.root, '/Alpha/无码')
  assert.equal(wuma.bound, true)
  assert.deepEqual(wuma.items.map(item => item.key), ['u1', 'u2', 'u3', 'u4'])
  assert.deepEqual(wuma.counts, { failed: 2, pending: 1, done: 1, unknown: 0 })

  assert.equal(yuma.name, '有码', 'a blank binding name falls back to its root basename')
  assert.equal(yuma.root, '/Alpha/有码')
  assert.deepEqual(yuma.items.map(item => item.key), ['y1'])

  assert.equal(legacy.name, '成人无码')
  assert.equal(legacy.bound, false, 'a historical record is not assigned to a same-named current directory')
  assert.equal(legacy.root, '')
  assert.equal(legacy.binding_id, 'legacy-adult-wuma')
  assert.deepEqual(legacy.items.map(item => item.key), ['legacy'])
  assert.equal(old.name, '旧有码')
  assert.equal(old.bound, false)
  assert.equal(unbound.name, '未绑定目录')
  assert.equal(unbound.binding_id, '')
  assert.deepEqual(unbound.counts, { failed: 1, pending: 0, done: 0, unknown: 0 })
  assert.equal(groups.some(group => group.key === 'binding:b-empty'), false,
    'an empty directory must not invent records')
})

test('folder mode folds unverified and abnormal history into failed', () => {
  const [group] = buildFolderGroups([
    { key: 'legacy-unverified', binding_id: 'b-wuma', status: 'done', display_status: 'unverified' },
    { key: 'broken', binding_id: 'b-wuma', status: 'done', display_status: 'abnormal' },
  ], bindings)
  assert.equal(group.counts.failed, 2)
  assert.equal(group.counts.done, 0)
})

test('folder mode tolerates incomplete status payloads without mutating inputs', () => {
  assert.deepEqual(buildFolderGroups(undefined, undefined), [])
  assert.deepEqual(buildFolderGroups([{ key: 'x', status: 'done' }], null).map(group => ({
    name: group.name, root: group.root, bound: group.bound, total: group.items.length,
  })), [{ name: '未绑定目录', root: '', bound: false, total: 1 }])
})

test('folder rows collapse every directory by default and reveal only the expanded one', () => {
  const groups = buildFolderGroups(items, bindings)
  const before = JSON.stringify(groups)

  const collapsed = buildFolderRows(groups, new Set())
  assert.deepEqual(collapsed.map(row => [row.kind, row.group.key, row.expanded]), [
    ['group', 'binding:b-wuma', false],
    ['group', 'binding:b-yuma', false],
    ['group', 'history:legacy-adult-wuma', false],
    ['group', 'history:legacy-old-yuma', false],
    ['group', 'history:unbound', false],
  ])
  assert.equal(collapsed.some(row => row.kind === 'item' || row.group.folder), false)

  const expanded = buildFolderRows(groups, new Set(['binding:b-wuma']))
  assert.deepEqual(expanded.map(row => row.kind === 'group'
    ? ['group', row.group.key, row.expanded]
    : ['item', row.item.key, row.folderKey]), [
    ['group', 'binding:b-wuma', true],
    ['item', 'u1', 'binding:b-wuma'],
    ['item', 'u2', 'binding:b-wuma'],
    ['item', 'u3', 'binding:b-wuma'],
    ['item', 'u4', 'binding:b-wuma'],
    ['group', 'binding:b-yuma', false],
    ['group', 'history:legacy-adult-wuma', false],
    ['group', 'history:legacy-old-yuma', false],
    ['group', 'history:unbound', false],
  ])
  assert.equal(JSON.stringify(groups), before, 'building rows must not mutate folder groups or records')
})

test('folder rows follow expand, collapse, and expand-all state changes', () => {
  const groups = buildFolderGroups(items, bindings)
  const open = new Set()
  open.add('binding:b-yuma')
  let rows = buildFolderRows(groups, open)
  assert.deepEqual(rows.filter(row => row.kind === 'item').map(row => row.item.key), ['y1'])

  open.add('history:legacy-old-yuma')
  rows = buildFolderRows(groups, open)
  assert.deepEqual(rows.filter(row => row.kind === 'item').map(row => row.item.key), ['y1', 'old'])

  open.delete('binding:b-yuma')
  rows = buildFolderRows(groups, open)
  assert.deepEqual(rows.filter(row => row.kind === 'item').map(row => row.item.key), ['old'])

  for (const group of groups) open.add(group.key)
  rows = buildFolderRows(groups, open)
  assert.equal(rows.filter(row => row.kind === 'group' && row.expanded).length, groups.length)
  assert.equal(rows.filter(row => row.kind === 'item').length, items.length)

  open.clear()
  rows = buildFolderRows(groups, open)
  assert.equal(rows.length, groups.length)
  assert.equal(rows.some(row => row.kind === 'item'), false)
})

test('folder rows tolerate missing inputs and ignored legacy row shapes', () => {
  assert.deepEqual(buildFolderRows(undefined, undefined), [])
  assert.deepEqual(buildFolderRows([null, {}, { key: 'history:unbound', items: [{ key: 'z' }] }], ['history:unbound']), [
    { kind: 'group', key: 'folder:history:unbound', folder: true, expanded: true,
      group: { key: 'history:unbound', items: [{ key: 'z' }] } },
    { kind: 'item', key: 'folder:history:unbound:z', folderKey: 'history:unbound', item: { key: 'z' } },
  ])
})

test('dashboard uses accessible disclosures for folders and removed the status-group view', async () => {
  const source = await readFile(
    new URL('../../src/components/ScrapeDashboard.vue', import.meta.url), 'utf8')

  assert.equal(source.includes("viewMode === 'group'"), false)
  assert.equal(source.includes('分组模式'), false)
  assert.equal(source.includes('mdi-format-list-group'), false)
  assert.match(source, /buildFolderRows\(folderGroups\.value,\s*expandedFolders\)/)
  assert.match(source, /const visibleItems = computed\(\(\) => tableRows\.value/)
  assert.match(source, /watch\(visibleItems,\s*loadVisiblePosters,\s*\{\s*immediate:\s*true\s*\}\)/)
  assert.equal(source.includes('IntersectionObserver'), false)
  assert.match(source, /loading="lazy"[\s\S]{0,30}decoding="async"/)
  assert.match(source, /class="ra-folder-head"[\s\S]{0,350}:aria-expanded="row\.expanded"/)
  assert.match(source, /done: \{ label: '成功', color: 'success'/)
  assert.match(source, /failed: \{ label: '失败', color: 'error'/)
  assert.equal(source.includes('待核验'), false)
  assert.equal(source.includes('文件异常：'), false)
  assert.match(source, /成功 \{\{ successCount \}\} · 等待 \{\{ pendingCount \}\} · 失败 \{\{ failedCount \}\}/)
  assert.match(source, /localCategoryName\(row\.group\.name\)/)
  assert.match(source, /@click="toggleFolder\(row\.group\.key\)"/)
  assert.match(source, /mdi-chevron-down'\s*:\s*'mdi-chevron-right'/)
  assert.match(source, /prepend-icon="mdi-chevron-up"[\s\S]{0,160}@click="collapseAllFolders"/)
  assert.match(source, /prepend-icon="mdi-chevron-down"[\s\S]{0,160}@click="expandAllFolders"/)
  assert.match(source, /variant="tonal"[\s\S]{0,160}prepend-icon="mdi-chevron-up"/)
  assert.match(source, /variant="tonal"[\s\S]{0,160}prepend-icon="mdi-chevron-down"/)
})
