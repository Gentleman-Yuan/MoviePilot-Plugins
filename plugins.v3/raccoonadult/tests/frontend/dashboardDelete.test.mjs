import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { DELETE_OPTIONS, deletePayloadForOption } from '../../src/utils/dashboardDelete.js'

test('delete actions use the same four labels as MoviePilot media organization', () => {
  assert.deepEqual(DELETE_OPTIONS.map(option => option.label), [
    '仅删除转移记录',
    '删除转移记录和源文件',
    '删除转移记录和媒体库文件',
    '删除转移记录、源文件和媒体库文件',
  ])
  assert.deepEqual(DELETE_OPTIONS.map(option => [
    option.record_only,
    option.delete_source,
    option.delete_destination,
  ]), [
    [true, false, false],
    [false, true, false],
    [false, false, true],
    [false, true, true],
  ])
})

test('shared-directory cleanup is only sent when media-library deletion is chosen', () => {
  for (const option of DELETE_OPTIONS) {
    assert.deepEqual(deletePayloadForOption(option, { shared: true }), {
      record_only: option.record_only,
      delete_source: option.delete_source,
      delete_destination: option.delete_destination,
      delete_shared_destination: option.delete_destination,
    })
  }
})

test('record-only never carries any file deletion flag', () => {
  const recordOnly = DELETE_OPTIONS.find(option => option.key === 'record_only')
  assert.deepEqual(deletePayloadForOption(recordOnly, { shared: true }), {
    record_only: true,
    delete_source: false,
    delete_destination: false,
    delete_shared_destination: false,
  })
})

test('top selection toolbar exposes select-page, reprocess and batch delete without a mode toggle', () => {
  const source = readFileSync(new URL('../../src/components/ScrapeDashboard.vue', import.meta.url), 'utf8')
  assert.match(source, /<div v-if="selectedCount" class="ra-batch-bar" role="toolbar"/)
  assert.doesNotMatch(source, /<div v-if="filtered\.length" class="ra-batch-bar"/)
  assert.match(source, /@click="toggleSelectPage"/)
  assert.match(source, /@click="reprocessSelected"/)
  assert.match(source, />批量重新整理<\/v-btn>/)
  assert.match(source, /@click="askBatchDelete"/)
  assert.doesNotMatch(source, /batchMode|toggleBatchMode|ra-batch-delete-bar/)
  const checkbox = source.slice(source.indexOf('<v-checkbox-btn'))
  assert.doesNotMatch(checkbox.slice(0, checkbox.indexOf('/>') + 2), /v-if=/)
})

test('single and batch delete share one bottom-anchored dialog with all four options', () => {
  const source = readFileSync(new URL('../../src/components/ScrapeDashboard.vue', import.meta.url), 'utf8')
  assert.match(source, /v-if="deleteBatchMode \|\| deleteTarget"/)
  assert.match(source, /class="ra-delete-overlay"/)
  assert.match(source, /content-class="ra-delete-dialog"/)
  assert.match(source, /@after-leave="resetDeleteDialog"/)
  assert.match(source, /v-for="option in DELETE_OPTIONS"/)
  assert.match(source, /@click="confirmDelete\(option\)"/)
  assert.match(source, /\.ra-delete-overlay\.v-dialog\{align-items:flex-end!important;justify-content:center!important\}/)
  assert.doesNotMatch(source, /ra-batch-delete-bar|cancelBatchDelete/)
})

test('batch reprocess sends only currently selected history keys and clears only after acceptance', () => {
  const source = readFileSync(new URL('../../src/components/ScrapeDashboard.vue', import.meta.url), 'utf8')
  const method = source.slice(source.indexOf('async function reprocessSelected'),
    source.indexOf('async function submitChoice'))
  assert.match(method, /post\('\/reprocess', \{ keys \}\)/)
  assert.match(method, /active\.has\(key\)/)
  assert.match(method, /const queued = Boolean\(res\?\.queued\)/)
  assert.match(method, /const accepted = res\?\.success !== false\s*&& \(queued \|\| \(Boolean\(res\?\.started\) && changed > 0\)\)/)
  // 排队响应可能 changed=0，queued 分支必须先于 !changed 处理并视为已受理。
  assert.ok(method.indexOf('else if (queued)') > 0
    && method.indexOf('else if (queued)') < method.indexOf('else if (!changed)'))
  assert.match(method, /if \(accepted\) selectedKeys\.clear\(\)/)
})
