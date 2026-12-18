import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { createRequestGate, stopFeedback } from '../../src/utils/dashboardRuntime.js'

test('request gate: only the latest load may publish status or clear loading', () => {
  const gate = createRequestGate()
  const first = gate.begin()
  const second = gate.begin()
  assert.equal(gate.isCurrent(first), false)
  assert.equal(gate.isCurrent(second), true)
  gate.invalidate()
  assert.equal(gate.isCurrent(second), false, 'submitting a manual job invalidates pre-submit status reads')
  const third = gate.begin()
  assert.equal(gate.isCurrent(third), true)
  assert.equal(gate.isCurrent(first), false)
})

test('dashboard calls only methods exposed by the request gate', async () => {
  const source = await readFile(
    new URL('../../src/components/ScrapeDashboard.vue', import.meta.url), 'utf8')
  const gate = createRequestGate()
  const called = [...source.matchAll(/loadGate\.([A-Za-z_$][\w$]*)\s*\(/g)]
    .map(match => match[1])
  assert.ok(called.includes('begin'))
  assert.ok(called.includes('invalidate'))
  assert.ok(called.includes('isCurrent'))
  for (const method of new Set(called)) {
    assert.equal(typeof gate[method], 'function', `loadGate.${method} must exist`)
  }
})

test('stop feedback: a real scan stop stays a success message', () => {
  assert.deepEqual(
    stopFeedback({ stopped: true, message: '已请求停止；进行中的网络请求结束后生效' }),
    { text: '已请求停止；进行中的网络请求结束后生效', color: 'success', stopped: true },
  )
  assert.deepEqual(stopFeedback({ stopped: false, message: '当前没有正在运行的任务' }), {
    text: '当前没有正在运行的任务', color: 'info', stopped: false,
  })
  assert.equal(stopFeedback({ stopped: false, message: '引擎尚未初始化' }).color, 'error')
})

test('stop feedback: a current backend accepting manual cancellation reports the stop request', () => {
  assert.deepEqual(
    stopFeedback({ stopped: true, message: '已请求停止手动匹配；当前网络请求结束后生效' }),
    { text: '已请求停止手动匹配；当前网络请求结束后生效', color: 'success', stopped: true },
  )
})

test('stop feedback: a legacy backend manual worker is never presented as stopped, even when /stop returns stopped=true', () => {
  const feedback = stopFeedback(
    { stopped: true, message: '已请求停止；进行中的网络请求结束后生效' },
    true,
  )
  assert.equal(feedback.stopped, false)
  assert.equal(feedback.color, 'info')
  assert.match(feedback.text, /手动匹配/)
  assert.doesNotMatch(feedback.text, /已请求停止|成功/)
  assert.equal(stopFeedback(null, true).color, 'info')
})

test('stop feedback: refusal during non-cancellable publication is informational, never success', () => {
  const feedback = stopFeedback({
    stopped: false,
    message: '当前任务正在写入或执行同步操作，暂不能中止，请等待本轮结束',
  })
  assert.deepEqual(feedback, {
    text: '当前任务正在写入或执行同步操作，暂不能中止，请等待本轮结束',
    color: 'info',
    stopped: false,
  })
  assert.equal(feedback.color.includes('success'), false)
})
