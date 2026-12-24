import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { displayStatusOf, formatDeliverySize, LOCAL_STORAGE_LABEL, linkModeLabel, localCategoryName, pathLabel, unverifiedDisplayHint, unverifiedHint, unverifiedDetail } from '../../src/utils/dashboardDisplay.js'

test('delivery size matches MoviePilot transfer history units and precision', () => {
  assert.equal(formatDeliverySize(0), '0.00 B')
  assert.equal(formatDeliverySize(1023), '1023.00 B')
  assert.equal(formatDeliverySize(1024), '1.00 KB')
  assert.equal(formatDeliverySize(1536), '1.50 KB')
  assert.equal(formatDeliverySize(1024 ** 2), '1.00 MB')
  assert.equal(formatDeliverySize(5.5 * 1024 ** 3), '5.50 GB')
  assert.equal(formatDeliverySize(2.25 * 1024 ** 4), '2.25 TB')
  assert.equal(formatDeliverySize('2048'), '2.00 KB')
  for (const missing of [null, undefined, '', -1, Number.NaN, Number.POSITIVE_INFINITY]) {
    assert.equal(formatDeliverySize(missing), '')
  }
})

test('delivery modes use plain Chinese labels and unknown values stay hidden', () => {
  assert.equal(linkModeLabel('link'), '硬链接')
  assert.equal(linkModeLabel('hardlink'), '硬链接')
  assert.equal(linkModeLabel('copy'), '复制')
  assert.equal(linkModeLabel('rclone_move'), 'Rclone 移动')
  assert.equal(linkModeLabel('unexpected'), '')
  assert.equal(linkModeLabel(undefined), '')
})

test('path label matches displayed state instead of calling waiting or failed rows a library path', () => {
  assert.equal(pathLabel({ status: 'pending', stage: '等待重新整理' }), '状态')
  assert.equal(pathLabel({ status: 'pending', display_status: 'unverified' }), '原因')
  assert.equal(pathLabel({ status: 'done', display_status: 'done' }), '媒体库')
  assert.equal(pathLabel({ status: 'done', display_status: 'abnormal' }), '原因')
})

test('unverified records provide one short plain reason and a full plain explanation', () => {
  const missing = { file_issues: [{ kind: 'binding_missing', message: '原来使用的下载文件夹设置已被删除或停用，无法检查下载的原视频是否还在' }] }
  assert.equal(unverifiedHint(missing), '旧下载文件夹已失效，暂时查不了文件')
  assert.equal(unverifiedDetail(missing), '原来使用的下载文件夹设置已被删除或停用，无法检查下载的原视频是否还在')
  for (const [kind, hint] of [
    ['source_unknown', '旧下载位置不清楚，暂时查不了文件'],
    ['library_unknown', '旧媒体库位置不清楚，暂时查不了文件'],
    ['unknown', '旧记录缺少文件信息，暂时查不了文件'],
  ]) {
    assert.equal(unverifiedHint({ file_issues: [{ kind, message: '详细原因' }] }), hint)
  }
  assert.equal(unverifiedHint({ file_issues: [{ kind: 'source_missing', message: '真正缺文件' }] }), '')
  assert.equal(unverifiedHint({ file_issues: [] }), '')
  assert.equal(unverifiedHint(null), '')
  assert.equal(unverifiedDetail({}), '暂时没法确认文件还在，先不算成功')
})


test('mixed abnormal records never render the compact unverified note', () => {
  const mixed = {
    status: 'done',
    display_status: 'abnormal',
    file_issues: [
      { kind: 'binding_missing', message: '旧下载文件夹已失效' },
      { kind: 'library_missing', message: '媒体库文件缺失' },
    ],
  }
  // The raw helper still describes the issue; the render guard must suppress it.
  assert.equal(unverifiedHint(mixed), '旧下载文件夹已失效，暂时查不了文件')
  assert.equal(unverifiedDisplayHint(mixed), '')
  assert.equal(unverifiedDisplayHint({ ...mixed, display_status: undefined }), '')
  assert.equal(unverifiedDisplayHint({
    ...mixed,
    display_status: 'unverified',
  }), '旧下载文件夹已失效，暂时查不了文件')
  assert.equal(unverifiedDisplayHint({
    status: 'unverified',
    file_issues: mixed.file_issues,
  }), '旧下载文件夹已失效，暂时查不了文件')
  assert.equal(unverifiedDisplayHint({ ...mixed, display_status: 'unverified', file_issues: [] }), '')
})

test('dashboard keeps waiting separate from failures, fixes source storage to local, and keeps category labels elsewhere', async () => {
  assert.equal(displayStatusOf({ status: 'done' }), 'done')
  assert.equal(displayStatusOf({ status: 'done', display_status: 'abnormal' }), 'failed')
  assert.equal(displayStatusOf({ status: 'done', display_status: 'unverified' }), 'failed')
  assert.equal(displayStatusOf({ status: 'failed' }), 'failed')
  assert.equal(displayStatusOf({ status: 'pending' }), 'pending')
  assert.equal(localCategoryName('成人有码'), '本地')
  assert.equal(localCategoryName('成人无码'), '本地')
  assert.equal(localCategoryName('成人无码 / JAV'), '本地 / JAV')
  assert.equal(localCategoryName('其他目录'), '其他目录')
  assert.equal(localCategoryName(null), '')
  const source = await readFile(
    new URL('../../src/components/ScrapeDashboard.vue', import.meta.url), 'utf8')
  assert.doesNotMatch(source, /unverifiedDisplayHint|unverifiedDetail/)
  assert.match(source, /成功 \{\{ successCount \}\} · 等待 \{\{ pendingCount \}\} · 失败 \{\{ failedCount \}\}/)
  assert.equal(LOCAL_STORAGE_LABEL, '本地')
  const subtitleFn = source.match(/function subtitle\(item\) \{([\s\S]*?)\n\}/)?.[1] || ''
  assert.match(subtitleFn, /if \(item\?\.binding_name\) bits\.push\(LOCAL_STORAGE_LABEL\)/)
  assert.doesNotMatch(subtitleFn, /localCategoryName/)
  assert.match(source, /class="ra-storage">\{\{ LOCAL_STORAGE_LABEL \}\}<\/span>/)
  assert.doesNotMatch(source, /localCategoryName\(row\.item\.binding_name\)/)
  assert.match(source, /localCategoryName\(row\.group\.name\)/)
  assert.match(source, /localCategoryName\(orphanConfirm\.binding_name\)/)
  assert.match(source, /localCategoryName\(orphanDeleteConfirm\.binding_name\)/)
})
