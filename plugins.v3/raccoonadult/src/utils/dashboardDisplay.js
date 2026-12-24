// Display helpers for completed scrape records.  Size units and precision
// mirror MoviePilot's transfer-history formatter so both lists read alike.
const LINK_MODE_LABELS = Object.freeze({
  link: '硬链接',
  hardlink: '硬链接',
  copy: '复制',
  move: '移动',
  softlink: '软链接',
  symlink: '软链接',
  reflink: '写时复制',
  rclone_copy: 'Rclone 复制',
  rclone_move: 'Rclone 移动',
})

// 来源侧是插件管理的本地下载目录，与“有码/无码”等目录分类名无关。
export const LOCAL_STORAGE_LABEL = '本地'

export function formatDeliverySize(bytes) {
  const n = Number(bytes)
  if (bytes == null || bytes === '' || !Number.isFinite(n) || n < 0) return ''
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let value = n
  let unit = 0
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit += 1
  }
  return `${value.toFixed(2)} ${units[unit]}`
}

export function linkModeLabel(mode) {
  return LINK_MODE_LABELS[String(mode || '')] || ''
}

const UNVERIFIED_HINTS = Object.freeze({
  binding_missing: '旧下载文件夹已失效，暂时查不了文件',
  source_unknown: '旧下载位置不清楚，暂时查不了文件',
  library_unknown: '旧媒体库位置不清楚，暂时查不了文件',
  unknown: '旧记录缺少文件信息，暂时查不了文件',
})

// 待核验不是文件异常：只保留一行简短说明，具体原因按需展开或悬停查看。
export function unverifiedHint(item) {
  const issues = Array.isArray(item?.file_issues) ? item.file_issues : []
  const issue = issues.find(row => UNVERIFIED_HINTS[String(row?.kind || '')])
  return issue ? UNVERIFIED_HINTS[issue.kind] : ''
}

// 混合问题（例如缺媒体库文件）最终可能是文件异常，不能仅因列表中
// 含有一个待核验原因就附加待核验说明。门禁与状态徽标、异常块一致。
export function unverifiedDisplayHint(item) {
  const status = item?.display_status || item?.status
  return status === 'unverified' ? unverifiedHint(item) : ''
}

export function unverifiedDetail(item) {
  const issues = Array.isArray(item?.file_issues) ? item.file_issues : []
  const lines = issues.map(row => String(row?.message || '').trim()).filter(Boolean)
  return lines.join('\n') || '暂时没法确认文件还在，先不算成功'
}

// 等待整理不等于失败；异常与未识别仍归失败，待核验保持简短的失败态。
export function displayStatusOf(item) {
  const status = String(item?.display_status || item?.status || '')
  if (status === 'done') return 'done'
  if (status === 'pending') return 'pending'
  return 'failed'
}

// 依据实际展示状态给第二行路径选择标签，避免待处理阶段把“等待重新整理”标成媒体库。
export function pathLabel(item) {
  const status = displayStatusOf(item)
  if (status === 'failed') return '原因'
  if (status === 'pending') return '状态'
  return '媒体库'
}

// 仅改大页面展示名称，不修改下载目录绑定及后端保存的原始分类名。
export function localCategoryName(value) {
  return String(value || '').replace(/成人(?:有码|无码)/g, '本地')
}
