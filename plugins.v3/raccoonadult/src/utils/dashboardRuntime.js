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

// 插件接口可能直接返回 {success:false,...}，也可能被宿主包装成 resolved value。
// 失败信封必须先抛错，不能解包成 null 后被当作一次成功的空操作。
export function unwrapDashboardResponse(response) {
  if (response == null) return undefined
  if (response && response.success !== undefined) {
    if (response.success === false) {
      const message = typeof response.message === 'string' && response.message
        ? response.message : '操作未完成'
      throw new Error(message)
    }
    if (response.data !== undefined) return response.data
  }
  return response.data ?? response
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
