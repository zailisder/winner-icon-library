import test from 'node:test'
import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
const cli = fileURLToPath(new URL('../tools/icons.cjs', import.meta.url))
const run = (...args) => JSON.parse(execFileSync(process.execPath, [cli, ...args], {encoding:'utf8'}))

test('a Git checkout exposes a compact menu and usable icon paths without building', () => {
  const [common] = run()
  assert.equal(common.label, '通用')
  assert.ok(common.count >= 9931)
  assert.equal(common.categories.length, 39)
  assert.equal(common.categories[0].icons, undefined)
  const hits = run('--project','通用','--category','沟通交流','--query','chat')
  assert.equal(hits[0].path,'icons/communication/chat.svg')
  assert.equal(hits[0].name,'chat')
  assert.equal(hits[0].project,'common')
  assert.deepEqual(run('--query','not-a-real-winner-icon-48592'),[])
})
