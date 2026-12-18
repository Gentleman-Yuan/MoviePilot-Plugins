// Small pure helpers behind ScrapeDashboard's request lifecycle.  Keeping the
// ordering and stop-message rules here makes the race behaviour testable with
// plain Node, without mounting the Vuetify component.

export function createRequestGate() {
  let generation = 0
  return {
    begin() {
      generation += 1
      return generation
    },
    invalidate() {
      generation += 1
    },
    isCurrent(token) {
      return token === generation
    },
  }
}

// Current backends expose status.task_kind and let /stop cancel a manual
// worker cooperatively.  An older backend has no task_kind and its manual
// worker ignores the stop flag even though /stop still answers
// {stopped:true}; in that legacy case never present it as a successful stop.
export function stopFeedback(response, manualStopUnsupported = false) {
  const stopped = response?.stopped === true
  const message = typeof response?.message === 'string' ? response.message : ''
  if (manualStopUnsupported) {
    return {
      text: '当前后端不支持停止手动匹配，请等待任务完成。',
      color: 'info',
      stopped: false,
    }
  }
  const text = message || (stopped ? '已请求停止' : '当前没有正在运行的任务')
  return {
    text,
    color: stopped ? 'success' : (text.includes('尚未初始化') ? 'error' : 'info'),
    stopped,
  }
}
