// Pure folder view model for ScrapeDashboard.  A folder is the configured
// download binding that owns a record, never a status or a guessed title.
// Historical records whose binding no longer exists stay visible in their own
// group; they are never merged into a current directory with the same name.

const EMPTY_COUNTS = () => ({
  failed: 0, unsupported: 0, pending: 0, done: 0, unknown: 0,
})

function text(value) {
  return value == null ? '' : String(value).trim()
}

function cleanRoot(value) {
  const raw = text(value)
  return raw.length > 1 ? raw.replace(/[\\/]+$/, '') : raw
}

function basename(path) {
  const parts = cleanRoot(path).replace(/\\/g, '/').split('/').filter(Boolean)
  return parts.pop() || ''
}

/**
 * Group records by their active binding ID, preserving the directory order
 * configured in MoviePilot and the sort order of records inside each group.
 * Records without a matching active binding are grouped separately by their
 * historical binding ID so unrelated old directories are never mixed.
 */
export function buildFolderGroups(items, bindings) {
  const records = Array.isArray(items) ? items : []
  const active = new Map()
  for (const binding of Array.isArray(bindings) ? bindings : []) {
    const id = text(binding?.id)
    if (id && !active.has(id)) active.set(id, { binding, order: active.size })
  }

  const groups = new Map()
  for (const item of records) {
    const bindingId = text(item?.binding_id)
    const configured = bindingId ? active.get(bindingId) : null
    const key = configured
      ? `binding:${bindingId}`
      : `history:${bindingId || 'unbound'}`
    let group = groups.get(key)
    if (!group) {
      const root = configured ? cleanRoot(configured.binding.download_root) : ''
      const name = configured
        ? text(configured.binding.name) || basename(root) || bindingId
        : text(item?.binding_name) || (bindingId ? '历史目录' : '未绑定目录')
      group = {
        key,
        binding_id: bindingId,
        name,
        root,
        bound: Boolean(configured),
        order: configured ? configured.order : Number.MAX_SAFE_INTEGER,
        counts: EMPTY_COUNTS(),
        items: [],
      }
      groups.set(key, group)
    }
    group.items.push(item)
    const status = text(item?.status)
    const bucket = ['failed', 'unsupported', 'pending', 'done'].includes(status)
      ? status : 'unknown'
    group.counts[bucket] += 1
  }

  return [...groups.values()].sort((a, b) => {
    if (a.bound !== b.bound) return a.bound ? -1 : 1
    return a.order - b.order || a.key.localeCompare(b.key)
  })
}

/**
 * Turn folder groups into table rows.  Every folder gets a disclosure row;
 * its records are emitted only while that folder is expanded.  The table can
 * therefore stay lightweight when collapsed and poster loading can follow the
 * rows that are actually visible.  `expandedKeys` is never mutated here.
 */
export function buildFolderRows(groups, expandedKeys) {
  const expanded = expandedKeys instanceof Set
    ? expandedKeys
    : new Set(Array.isArray(expandedKeys) ? expandedKeys : [])
  const rows = []
  for (const group of Array.isArray(groups) ? groups : []) {
    const key = text(group?.key)
    if (!key) continue
    const open = expanded.has(key)
    rows.push({
      kind: 'group',
      key: `folder:${key}`,
      folder: true,
      expanded: open,
      group,
    })
    if (!open) continue
    for (const item of Array.isArray(group.items) ? group.items : []) {
      rows.push({
        kind: 'item',
        key: `folder:${key}:${text(item?.key)}`,
        folderKey: key,
        item,
      })
    }
  }
  return rows
}
