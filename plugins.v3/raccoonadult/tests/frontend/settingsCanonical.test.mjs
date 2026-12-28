import test from 'node:test'
import assert from 'node:assert/strict'
import {
  DEFAULT_FEATURES,
  DEFAULT_RUN_LIMIT,
  DEFAULT_SCAN_INTERVAL,
  MAX_RUN_LIMIT,
  MAX_SCAN_INTERVAL,
  canonicalMetaTubeUrl,
  canonicalSignature,
  canonicalizeSettings,
  metaTubeUrlProblem,
  normalizeProviderList,
} from '../../src/utils/settingsCanonical.js'

test('MetaTube URL: valid origins canonicalize like the backend, invalid input stays editable', () => {
  assert.equal(canonicalMetaTubeUrl('http://Meta.Example:18080/v1/'), 'http://meta.example:18080')
  assert.equal(canonicalMetaTubeUrl('HTTPS://meta.example/v1'), 'https://meta.example')
  assert.equal(canonicalMetaTubeUrl('http://192.168.5.120:18080'), 'http://192.168.5.120:18080')
  assert.equal(canonicalMetaTubeUrl('http://[::1]:18080/v1'), 'http://[::1]:18080')
  for (const bad of [
    '', 'meta.example', 'ftp://meta.example', 'http://user:pass@meta.example',
    'http://meta.example/api', 'http://meta.example/?x=1', 'http://meta.example/#x',
    'http://meta.example:99999', 'http://meta.example:080', 'http://meta.example:',
  ]) {
    assert.equal(canonicalMetaTubeUrl(bad), '', bad)
    assert.notEqual(metaTubeUrlProblem(bad), '', bad)
  }
  assert.equal(metaTubeUrlProblem(' http://Meta.Example:18080/v1 '), '')
  // An invalid URL is not rewritten or discarded in the save model: the
  // backend also keeps it visible so the user can correct it.
  const settings = canonicalizeSettings({ ...DEFAULT_FEATURES, metatube_url: ' http://bad.example/api ' })
  assert.equal(settings.metatube_url, 'http://bad.example/api')
})

test('provider filter: backend casefold de-duplication, order and canonical join', () => {
  assert.deepEqual(
    normalizeProviderList(' JavBus, javbus ,, JavDB,Straße,STRASSE,JavDB '),
    ['JavBus', 'JavDB', 'Straße'],
  )
  assert.deepEqual(normalizeProviderList('   '), [])
  assert.deepEqual(normalizeProviderList('A'.repeat(129) + ',ok'), ['ok'])
})

test('readback comparison accepts server defaults, trim, clamp, profile and binding-name derivation', () => {
  const draft = {
    enabled: true,
    delete_torrent_enabled: true,
    metatube_enabled: true,
    metatube_url: 'http://Meta.Example:18080/v1/',
    metatube_token: '  meta-token  ',
    javdb_enabled: true,
    javdb_username: ' user ',
    javdb_password: ' secret ',
    javdb_token: '',
    tpdb_enabled: true,
    tpdb_token: '',
    bindings: [
      {
        id: 'b1', name: '', download_root: '/media/Adult/Movies/', library_root: '/media/Adult/Movies',
        media_profile: 'JELLYFIN', enabled: true,
      },
      {
        id: 'b2', name: ' 动画 ', download_root: '/media/Adult/Anime/', library_root: '/media/Adult/Anime',
        media_profile: 'Emby', enabled: false,
      },
    ],
    scan_interval: 5000,
    run_limit: 0,
    media_profile: 'BOTH',
    ...DEFAULT_FEATURES,
    enable_badges: false,
    badge_url: '  zimu.png  ',
    movie_provider_filter: ' JavBus, javbus ,JavDB,Straße,STRASSE ',
    enable_template: false,
    name_template: '   ',
    tagline_template: '',
    enable_title_substitution: false,
    title_substitution_table: '  a=b  ',
    translation_mode: 'TITLE',
    translation_engine: 'Open_AI',
    translation_openai_model: '  gpt-test  ',
  }
  const wanted = canonicalizeSettings(draft)
  assert.equal(wanted.metatube_url, 'http://meta.example:18080')
  assert.equal(wanted.delete_torrent_enabled, true)
  assert.equal(wanted.metatube_token, 'meta-token')
  assert.equal(wanted.javdb_password, ' secret ')
  assert.equal(wanted.javdb_enabled, true)
  assert.equal(wanted.tpdb_enabled, false)
  assert.equal(wanted.scan_interval, 3600)
  assert.equal(wanted.run_limit, 1)
  assert.equal(wanted.media_profile, 'feiniu')
  assert.equal(wanted.badge_url, 'zimu.png')
  assert.equal(wanted.name_template, DEFAULT_FEATURES.name_template)
  assert.equal(wanted.tagline_template, DEFAULT_FEATURES.tagline_template)
  assert.equal(wanted.title_substitution_table, 'a=b')
  assert.equal(wanted.translation_mode, 'title')
  assert.equal(wanted.translation_engine, 'openai')
  assert.equal(wanted.translation_openai_model, 'gpt-test')
  assert.equal(wanted.movie_provider_filter, 'JavBus,JavDB,Straße')
  assert.deepEqual(wanted.bindings, [
    {
      id: 'b1', name: 'Movies', download_root: '/media/Adult/Movies/', library_root: '/media/Adult/Movies',
      media_profile: 'feiniu', enabled: true,
    },
    {
      id: 'b2', name: '动画', download_root: '/media/Adult/Anime/', library_root: '/media/Adult/Anime',
      media_profile: 'emby', enabled: false,
    },
  ])

  // This is the shape _settings_view returns after a successful save.
  const readback = {
    ...wanted,
    metatube_url: 'http://meta.example:18080',
    movie_provider_filter: 'JavBus,JavDB,Straße',
    bindings: wanted.bindings.map(row => ({ ...row, name: row.name })),
  }
  assert.equal(canonicalSignature(readback), canonicalSignature(draft))
  assert.equal(canonicalSignature(wanted), canonicalSignature(draft), 'canonicalization must be idempotent')

  // A real user edit after reload must still make the dialog dirty.
  const edited = { ...readback, run_limit: 9 }
  assert.notEqual(canonicalSignature(edited), canonicalSignature(draft))
})

test('features omitted from an older stored config fall back to backend defaults', () => {
  const legacy = { enabled: false, bindings: [], scan_interval: '7', run_limit: '3' }
  const wanted = canonicalizeSettings(legacy)
  assert.equal(wanted.delete_torrent_enabled, false)
  assert.equal(canonicalizeSettings({ delete_torrent_enabled: 'on' }).delete_torrent_enabled, true)
  assert.equal(canonicalizeSettings({ delete_torrent_enabled: 'off' }).delete_torrent_enabled, false)
  assert.equal(wanted.enable_collections, false)
  assert.equal(wanted.enable_directors, true)
  assert.equal(wanted.enable_ratings, true)
  assert.equal(wanted.primary_image_ratio, -1)
  assert.equal(wanted.default_image_quality, 90)
  assert.equal(wanted.translation_mode, 'disabled')
  assert.equal(wanted.translation_engine, 'baidu')
  assert.equal(wanted.scan_interval, 7)
  assert.equal(wanted.run_limit, 3)
})

test('new installs poll the in-memory signal every 2 seconds and handle up to 20 items per batch', () => {
  const wanted = canonicalizeSettings({ bindings: [] })
  assert.equal(wanted.scan_interval, DEFAULT_SCAN_INTERVAL)
  assert.equal(wanted.scan_interval, 2)
  assert.equal(wanted.run_limit, DEFAULT_RUN_LIMIT)
  assert.equal(wanted.run_limit, 20)
  assert.equal(MAX_SCAN_INTERVAL, 3600)
  assert.equal(MAX_RUN_LIMIT, 200)
  assert.equal(canonicalizeSettings({ scan_interval: 5000, run_limit: 5000 }).run_limit, 200)
  assert.equal(canonicalizeSettings({ scan_interval: 0, run_limit: 0 }).scan_interval, 1)
})
