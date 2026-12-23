// 删除弹窗明确区分“只移除记录”和一切会移动/删除文件的动作。
export const DELETE_OPTIONS = Object.freeze([
  Object.freeze({
    key: 'record_only',
    label: '仅移除记录',
    color: 'primary',
    record_only: true,
    delete_source: false,
    delete_destination: false,
  }),
  Object.freeze({
    key: 'source',
    label: '删除下载的视频和这条记录',
    color: 'warning',
    record_only: false,
    delete_source: true,
    delete_destination: false,
  }),
  Object.freeze({
    key: 'destination',
    label: '删除媒体库文件和记录',
    color: 'info',
    record_only: false,
    delete_source: false,
    delete_destination: true,
  }),
  Object.freeze({
    key: 'all',
    label: '删除这条记录和两处文件',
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
