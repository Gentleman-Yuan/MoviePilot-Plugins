import test from 'node:test'
import assert from 'node:assert/strict'
import { DELETE_OPTIONS, deletePayloadForOption } from '../../src/utils/dashboardDelete.js'

test('delete dialog exposes record-only and source/destination combinations', () => {
  assert.deepEqual(DELETE_OPTIONS.map(option => option.label), [
    '仅移除记录',
    '删除下载的视频和这条记录',
    '删除媒体库文件和记录',
    '删除这条记录和两处文件',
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
