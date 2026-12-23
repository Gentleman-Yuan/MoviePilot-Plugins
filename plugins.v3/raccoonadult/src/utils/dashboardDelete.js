// 四个删除选项与 MoviePilot 媒体整理保持一致：按钮上写什么，就只做那件事。
export const DELETE_OPTIONS = Object.freeze([
  Object.freeze({
    key: 'record_only',
    label: '仅删除转移记录',
    color: 'primary',
    record_only: true,
    delete_source: false,
    delete_destination: false,
  }),
  Object.freeze({
    key: 'source',
    label: '删除转移记录和源文件',
    color: 'warning',
    record_only: false,
    delete_source: true,
    delete_destination: false,
  }),
  Object.freeze({
    key: 'destination',
    label: '删除转移记录和媒体库文件',
    color: 'info',
    record_only: false,
    delete_source: false,
    delete_destination: true,
  }),
  Object.freeze({
    key: 'all',
    label: '删除转移记录、源文件和媒体库文件',
    color: 'error',
    record_only: false,
    delete_source: true,
    delete_destination: true,
  }),
])

export function deletePayloadForOption(option, { shared = false } = {}) {
  const deleteDestination = Boolean(option?.delete_destination)
  return {
    record_only: Boolean(option?.record_only),
    delete_source: Boolean(option?.delete_source),
    delete_destination: deleteDestination,
    delete_shared_destination: deleteDestination && Boolean(shared),
  }
}
