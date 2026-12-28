// Client-side mirror of the pure normalization in engine.py / bindings.py /
// metatube_features.py.  The settings dialog uses it to compare what it sent
// with what the backend read back, without treating harmless server-side
// canonicalization as a failed save.

export const MIN_SCAN_INTERVAL = 1
export const DEFAULT_SCAN_INTERVAL = 2
export const MAX_SCAN_INTERVAL = 3600
export const MIN_RUN_LIMIT = 1
export const DEFAULT_RUN_LIMIT = 20
export const MAX_RUN_LIMIT = 200

export const DEFAULT_FEATURES = Object.freeze({
  enable_collections: false,
  enable_directors: true,
  enable_ratings: true,
  enable_trailers: false,
  enable_real_actor_names: false,
  enable_badges: false,
  badge_url: 'zimu.png',
  primary_image_ratio: -1,
  default_image_quality: 90,
  enable_movie_provider_filter: false,
  movie_provider_filter: '',
  enable_template: false,
  name_template: '{number} {title}',
  tagline_template: '配信開始日 {date}',
  translation_mode: 'disabled',
  translation_engine: 'baidu',
  translation_baidu_app_id: '',
  translation_baidu_app_key: '',
  translation_google_api_key: '',
  translation_google_api_url: '',
  translation_deepl_api_key: '',
  translation_deepl_api_url: '',
  translation_openai_api_key: '',
  translation_openai_api_url: '',
  translation_openai_model: '',
  enable_title_substitution: false,
  title_substitution_table: '',
  enable_actor_substitution: false,
  actor_substitution_table: '',
  enable_genre_substitution: false,
  genre_substitution_table: '',
})

export const FEATURE_SWITCH_KEYS = Object.freeze([
  'enable_collections', 'enable_directors', 'enable_ratings', 'enable_trailers',
  'enable_real_actor_names', 'enable_badges', 'enable_movie_provider_filter',
  'enable_template', 'enable_title_substitution', 'enable_actor_substitution',
  'enable_genre_substitution',
])

export const FEATURE_TEXT_KEYS = Object.freeze([
  'movie_provider_filter', 'translation_baidu_app_id', 'translation_baidu_app_key',
  'translation_google_api_key', 'translation_google_api_url',
  'translation_deepl_api_key', 'translation_deepl_api_url',
  'translation_openai_api_key', 'translation_openai_api_url',
  'translation_openai_model', 'title_substitution_table',
  'actor_substitution_table', 'genre_substitution_table',
])

const FEATURE_TEXT_LIMITS = Object.freeze({
  translation_openai_model: 200,
  title_substitution_table: 20000,
  actor_substitution_table: 20000,
  genre_substitution_table: 20000,
})

const TRANSLATION_MODES = new Set(['disabled', 'title', 'summary', 'both'])
const TRANSLATION_ENGINES = new Set(['googlefree', 'google', 'baidu', 'deepl', 'openai'])

function hasOwn(object, key) {
  return Object.prototype.hasOwnProperty.call(object, key)
}

function trimmedText(value) {
  return value === null || value === undefined ? '' : String(value).trim()
}

// metatube_features._text(): drop NULs, trim, then truncate by Unicode code
// points (not UTF-16 code units).
export function cleanFeatureText(value, limit = 4096) {
  if (value === null || value === undefined) return ''
  let text = typeof value === 'string' ? value : String(value)
  text = text.replace(/\u0000/g, '').trim()
  const chars = Array.from(text)
  return chars.length > limit ? chars.slice(0, limit).join('') : text
}

function backendFlag(value, fallback = false) {
  if (value === undefined) return fallback
  if (typeof value === 'string') {
    return ['1', 'true', 'yes', 'on', 'enabled'].includes(value.trim().toLowerCase())
  }
  return Boolean(value)
}

function bindingFlag(value, fallback = true) {
  if (typeof value === 'boolean') return value
  if (typeof value === 'number') return Boolean(value)
  if (typeof value === 'string') {
    const text = value.trim().toLowerCase()
    if (['1', 'true', 'yes', 'on', 'enabled'].includes(text)) return true
    if (['0', 'false', 'no', 'off', 'disabled', ''].includes(text)) return false
  }
  return fallback
}

function normalizeProfile(value) {
  const text = String(value || '').trim().toLowerCase()
  return text === 'emby' ? 'emby' : 'feiniu'
}

function integerOrDefault(value, fallback) {
  if (value === null || value === undefined || value === '') return fallback
  const number = Number(value)
  return Number.isFinite(number) ? Math.trunc(number) : fallback
}

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value))
}

// Python's str.casefold() expands a handful of characters that toLowerCase()
// leaves alone.  Provider de-duplication uses casefold() on the backend.
const CASEFOLD_EXTRA = Object.freeze({
  'ß': 'ss', 'ſ': 's', 'ς': 'σ', 'µ': 'μ',
  'ϐ': 'β', 'ϑ': 'θ', 'ϕ': 'φ', 'ϖ': 'π', 'ϰ': 'κ', 'ϱ': 'ρ', 'ϵ': 'ε',
  'և': 'եւ', 'ŉ': 'ʼn', 'ǰ': 'ǰ', 'ͅ': 'ι', 'ΐ': 'ΐ', 'ΰ': 'ΰ',
  'ﬀ': 'ff', 'ﬁ': 'fi', 'ﬂ': 'fl', 'ﬃ': 'ffi', 'ﬄ': 'ffl', 'ﬅ': 'st', 'ﬆ': 'st',
})

function casefoldKey(text) {
  return Array.from(text.toLowerCase()).map(ch => CASEFOLD_EXTRA[ch] || ch).join('')
}

export function normalizeProviderList(value) {
  const seen = new Set()
  const result = []
  for (const part of cleanFeatureText(value, 4096).split(',')) {
    const name = part.trim()
    if (!name) continue
    if (Array.from(name).length > 128) continue
    const key = casefoldKey(name)
    if (seen.has(key)) continue
    seen.add(key)
    result.push(name)
  }
  return result
}

export function canonicalMetaTubeUrl(raw) {
  if (typeof raw !== 'string') return ''
  const text = raw.trim()
  if (!text || Array.from(text).length > 2048 || /[\\?#]/.test(text)
    || Array.from(text).some(ch => ch.codePointAt(0) <= 32 || ch.codePointAt(0) === 127)) return ''
  const parts = /^([A-Za-z][A-Za-z0-9+.-]*):\/\/([^/]*)(\/.*)?$/.exec(text)
  if (!parts) return ''
  const scheme = parts[1].toLowerCase()
  if (scheme !== 'http' && scheme !== 'https') return ''
  const authority = parts[2]
  const path = parts[3] || ''
  if (!authority || authority.includes('@') || authority.includes('%')) return ''
  let host = ''
  let port = ''
  let hostText = ''
  if (authority.startsWith('[')) {
    const ipv6 = /^\[([^\]]+)\](?::([0-9]+))?$/.exec(authority)
    if (!ipv6) return ''
    host = ipv6[1].toLowerCase()
    port = ipv6[2] || ''
    if (!host.includes(':') || host.includes('%')) return ''
    try {
      // URL is used only as an IPv6 syntax validator; the backend keeps the
      // address spelling from the request instead of compressing it.
      new URL(`http://[${host}]/`)
    } catch (_) {
      return ''
    }
    hostText = `[${host}]`
  } else {
    if (authority.includes('[') || authority.includes(']')) return ''
    const hostPort = /^([^:]+)(?::([0-9]+))?$/.exec(authority)
    if (!hostPort) return ''
    host = hostPort[1].toLowerCase()
    port = hostPort[2] || ''
    if (host.length > 253 || host.split('.').some(label => !/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label))) return ''
    hostText = host
  }
  if (port) {
    const portNumber = Number(port)
    if (!Number.isInteger(portNumber) || portNumber < 0 || portNumber > 65535 || String(portNumber) !== port) return ''
  }
  const netloc = hostText + (port ? `:${port}` : '')
  if (authority.toLowerCase() !== netloc) return ''
  if (path.replace(/\/+$/, '') !== '' && path.replace(/\/+$/, '') !== '/v1') return ''
  return `${scheme}://${netloc}`
}

export function metaTubeUrlProblem(raw) {
  if (typeof raw !== 'string' || !raw.trim()) {
    return '请填写 MetaTube 服务地址，例如 http://192.168.5.120:18080。'
  }
  if (canonicalMetaTubeUrl(raw)) return ''
  return 'MetaTube 地址无效：只填写服务根地址（http/https，可带 /v1），不要包含账号、查询参数或其他路径。'
}

function canonicalBindings(rows) {
  if (!Array.isArray(rows)) return []
  return rows
    .filter(row => row && typeof row === 'object' && !Array.isArray(row))
    .map(row => {
      const id = typeof row.id === 'string' ? row.id.trim() : ''
      const name = typeof row.name === 'string' ? row.name.trim() : ''
      const download = typeof (row.download_root || row.download_path) === 'string'
        ? (row.download_root || row.download_path).trim() : ''
      const library = typeof (row.library_root || row.library_path) === 'string'
        ? (row.library_root || row.library_path).trim() : ''
      const stripped = download.replace(/[\/\\]+$/, '')
      const base = stripped.slice(stripped.lastIndexOf('/') + 1)
      return {
        id,
        name: name || base || id || '',
        download_root: download,
        library_root: library,
        media_profile: normalizeProfile(row.media_profile),
        enabled: bindingFlag(row.enabled, true),
      }
    })
}

function canonicalRatio(value) {
  if (value === null || value === undefined || value === '') return -1
  const number = Number(value)
  return Number.isFinite(number) && number !== 0 ? number : -1
}

function canonicalQuality(value) {
  let quality = 90
  if (value !== null && value !== undefined && value !== '') {
    const number = Number(value)
    if (Number.isFinite(number)) quality = Math.trunc(number)
  }
  return clamp(quality, 0, 100)
}

function canonicalFeatures(cfg) {
  const out = {}
  for (const key of FEATURE_SWITCH_KEYS) out[key] = backendFlag(cfg[key], DEFAULT_FEATURES[key])
  out.badge_url = cleanFeatureText(cfg.badge_url, 2048) || DEFAULT_FEATURES.badge_url
  out.primary_image_ratio = canonicalRatio(cfg.primary_image_ratio)
  out.default_image_quality = canonicalQuality(cfg.default_image_quality)
  out.movie_provider_filter = normalizeProviderList(cfg.movie_provider_filter).join(',')
  out.name_template = cleanFeatureText(cfg.name_template, 300) || DEFAULT_FEATURES.name_template
  out.tagline_template = cleanFeatureText(cfg.tagline_template, 300) || DEFAULT_FEATURES.tagline_template
  const mode = cleanFeatureText(cfg.translation_mode, 32).toLowerCase()
  out.translation_mode = TRANSLATION_MODES.has(mode) ? mode : 'disabled'
  const engine = cleanFeatureText(cfg.translation_engine, 64).toLowerCase()
    .replaceAll('-', '').replaceAll('_', '').replaceAll(' ', '')
  out.translation_engine = TRANSLATION_ENGINES.has(engine) ? engine : 'baidu'
  for (const key of FEATURE_TEXT_KEYS) {
    if (key === 'movie_provider_filter') continue
    out[key] = cleanFeatureText(cfg[key], FEATURE_TEXT_LIMITS[key] || 4096)
  }
  return out
}

export function canonicalizeSettings(input) {
  const cfg = input && typeof input === 'object' ? input : {}
  const rawUrl = trimmedText(cfg.metatube_url)
  const canonicalUrl = canonicalMetaTubeUrl(rawUrl)
  const javdbUsername = trimmedText(cfg.javdb_username)
  const javdbPassword = cfg.javdb_password ? String(cfg.javdb_password) : ''
  const javdbToken = trimmedText(cfg.javdb_token)
  const tpdbToken = trimmedText(cfg.tpdb_token)
  const javdbReady = Boolean(javdbToken || (javdbUsername && javdbPassword))
  const tpdbReady = Boolean(tpdbToken)
  const javdbRequested = hasOwn(cfg, 'javdb_enabled') ? backendFlag(cfg.javdb_enabled) : javdbReady
  const tpdbRequested = hasOwn(cfg, 'tpdb_enabled') ? backendFlag(cfg.tpdb_enabled) : tpdbReady
  const interval = clamp(integerOrDefault(cfg.scan_interval, DEFAULT_SCAN_INTERVAL),
    MIN_SCAN_INTERVAL, MAX_SCAN_INTERVAL)
  const limit = clamp(integerOrDefault(cfg.run_limit, DEFAULT_RUN_LIMIT),
    MIN_RUN_LIMIT, MAX_RUN_LIMIT)
  return {
    enabled: Boolean(cfg.enabled),
    delete_torrent_enabled: backendFlag(cfg.delete_torrent_enabled, false),
    metatube_enabled: backendFlag(cfg.metatube_enabled, true),
    // init_plugin keeps an invalid URL visible for correction; a valid URL is
    // read back in normalize_base_url() form (lower-case host, explicit port
    // preserved, /v1 suffix removed).
    metatube_url: canonicalUrl || rawUrl,
    metatube_token: trimmedText(cfg.metatube_token),
    javdb_enabled: javdbRequested && javdbReady,
    javdb_username: javdbUsername,
    javdb_password: javdbPassword,
    javdb_token: javdbToken,
    tpdb_enabled: tpdbRequested && tpdbReady,
    tpdb_token: tpdbToken,
    bindings: canonicalBindings(cfg.bindings),
    scan_interval: interval,
    run_limit: limit,
    media_profile: normalizeProfile(cfg.media_profile),
    ...canonicalFeatures(cfg),
  }
}

export function canonicalSignature(input) {
  return JSON.stringify(canonicalizeSettings(input))
}
