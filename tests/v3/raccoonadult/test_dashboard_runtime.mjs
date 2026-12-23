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
