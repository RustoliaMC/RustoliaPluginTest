'use strict'

// The 26.3 PR uses a minecraft-data submodule newer than the npm package.
// Install only the pinned data tree, then rebuild the npm package's index.
const { execFileSync } = require('node:child_process')
const { createHash } = require('node:crypto')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')

const revision = '312f3cada17a7d9e2e1a1834fe26f17296163096'
const sha256 = 'ebc54c6a833c98f3f00dc5c1ac92d35a83844c69879a73b7fdac3495fa5385d2'
const cwd = join(__dirname, 'node_modules', 'minecraft-data')

async function prepare () {
  const url = 'https://codeload.github.com/suisarbre/minecraft-data/tar.gz/' + revision
  let data
  if (process.argv[2]) {
    data = readFileSync(process.argv[2])
  } else {
    const response = await fetch(url, { signal: AbortSignal.timeout(120000) })
    if (!response.ok) throw new Error('Could not download data: HTTP ' + response.status)
    data = Buffer.from(await response.arrayBuffer())
  }
  if (createHash('sha256').update(data).digest('hex') !== sha256) {
    throw new Error('Archive checksum mismatch. Review the pinned data before updating.')
  }
  execFileSync('tar', [
    '-xzf', '-', '--strip-components', '1', '-C', 'minecraft-data',
    'minecraft-data-' + revision + '/data'
  ], { cwd, input: data })
  execFileSync(process.execPath, ['bin/generate_data.js'], { cwd, stdio: 'inherit' })
  const registry = require('minecraft-data')('26.3')
  if (registry?.version.version !== 777 || !registry.supportFeature('playerActionHasChangeDestroyDirection')) {
    throw new Error('The 26.3 protocol or its player action data is incomplete.')
  }
  console.log('Installed Minecraft 26.3 data (protocol 777).')
}

prepare().catch(error => {
  console.error(error.message)
  process.exitCode = 1
})
