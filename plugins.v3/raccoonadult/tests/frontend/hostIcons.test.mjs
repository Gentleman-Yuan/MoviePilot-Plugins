import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile, readdir } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const testDir = path.dirname(fileURLToPath(import.meta.url))
const srcDir = path.resolve(testDir, '../../src')
const hostIconNames = new Set(JSON.parse(await readFile(path.join(testDir, 'moviepilot-mdi-icons.json'), 'utf8')))
const sourceExtensions = new Set(['.vue', '.js', '.ts', '.css', '.html'])

async function collectSourceFiles(dir) {
  const entries = await readdir(dir, { withFileTypes: true })
  const files = []
  for (const entry of entries) {
    const target = path.join(dir, entry.name)
    if (entry.isDirectory()) files.push(...await collectSourceFiles(target))
    else if (sourceExtensions.has(path.extname(entry.name))) files.push(target)
  }
  return files
}

test('every MDI icon used by the frontend exists in the MoviePilot host icon registry', async () => {
  const missing = []
  const used = new Set()
  for (const file of await collectSourceFiles(srcDir)) {
    const source = await readFile(file, 'utf8')
    for (const match of source.matchAll(/\bmdi-([a-z0-9-]+)/g)) {
      const name = match[1]
      used.add(name)
      if (!hostIconNames.has(name)) {
        const line = source.slice(0, match.index).split('\n').length
        missing.push(`${path.relative(srcDir, file)}:${line} mdi-${name}`)
      }
    }
  }
  assert.ok(used.size > 0, 'frontend source should contain MDI icons')
  assert.deepEqual(missing, [], 'icons missing from the host render as blank; replace them with names from moviepilot-mdi-icons.json')
})
