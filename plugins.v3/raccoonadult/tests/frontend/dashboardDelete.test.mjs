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

test('batch delete opens the bottom action bar instead of the large dialog', () => {
  const source = readFileSync(new URL('../../src/components/ScrapeDashboard.vue', import.meta.url), 'utf8')
  assert.match(source, /class="ra-batch-delete-bar"/)
  assert.match(source, /v-if="deleteBatchMode && selectedCount"/)
  assert.match(source, /确认删除选中的 \{\{ selectedCount \}\} 条转移记录？/)
  assert.match(source, /@click="cancelBatchDelete"/)
  assert.match(source, /<v-card v-if="deleteTarget" rounded="lg">/)
  assert.doesNotMatch(source, /deleteBatchMode \|\| deleteTarget/)
})
