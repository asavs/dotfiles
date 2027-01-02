import { test, expect } from 'bun:test'
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const extension = new URL('../dot_omp/private_agent/private_extensions/private_compute.ts', import.meta.url).href
const builder = { capabilities: ['linux', 'gpu'], probe: 'check device', operations: { build: 'make game' } }

// An isolated process keeps both the test inventory and the SSH executable off the user's paths.
function run(machines: Record<string, unknown>, requires: string[], operation?: string) {
  const home = mkdtempSync(join(tmpdir(), 'compute-'))
  try {
    mkdirSync(join(home, '.omp'))
    writeFileSync(join(home, '.omp/inventory.yml'), JSON.stringify({ machines }))
    writeFileSync(join(home, 'calls'), '')
    writeFileSync(join(home, 'ssh'), `#!/bin/sh
while [ "$1" != -- ]; do shift || exit 2; done
printf '%s:%s\\n' "$2" "$3" >> "$HOME/calls"
case "$2:$3" in
  offline:*) exit 255;;
  *:'check device') exit 0;;
  lost:*) exit 255;;
  failed:*) echo 'compile error' >&2; exit 1;;
  *:'make game') echo 'build 42';;
  *) exit 2;;
esac
`, { mode: 0o700 })
    const script = `import { compute } from ${JSON.stringify(extension)};
      try { console.log(JSON.stringify(await compute(${JSON.stringify({ requires, operation })}))) }
      catch (e) { console.log(JSON.stringify({error:e.message})) }`
    const child = Bun.spawnSync([process.execPath, '-e', script], {
      cwd: home, env: { HOME: home, PATH: home }, timeout: 4000,
    })
    if (child.exitCode !== 0) throw Error(child.stderr.toString())
    return { result: JSON.parse(child.stdout.toString()), calls: readFileSync(join(home, 'calls'), 'utf8').trim() }
  } finally { rmSync(home, { recursive: true, force: true }) }
}

test('discover only ready matches, without executing jobs or treating inventory notes as authority', () => {
  const { result, calls } = run({ admin: 'linux gpu', offline: builder, renamed: builder,
    cpu: { ...builder, capabilities: ['linux'] } }, ['linux', 'gpu'])
  expect(result).toEqual({ available: [{host:'renamed', capabilities:['linux', 'gpu'], operations:['build']}], unavailable:['offline'] })
  expect(calls).toBe('offline:check device\nrenamed:check device')
})

test('fail over only before dispatch and return evidence from exactly one eligible host', () => {
  const { result, calls } = run({ offline: builder, first: builder, spare: builder }, ['gpu'], 'build')
  expect(result).toEqual({ host:'first', operation:'build', exit:0, stdout:'build 42\n', stderr:'' })
  expect(calls).toBe('offline:check device\nfirst:check device\nfirst:make game')
})

test('deny unmatched capabilities, unlisted commands and option-like destinations before SSH', () => {
  for (const attempt of [run({ first: builder }, ['metal'], 'build'), run({ first: builder }, [], 'build; id'),
    run({ first: builder }, [], 'constructor'), run({ '-oProxyCommand=bad': builder }, [], 'build')]) {
    expect(attempt.result.error).toBeTruthy()
    expect(attempt.calls).toBe('')
  }
  expect(run({offline:builder}, [], 'build').result.error).toContain('Nothing dispatched')
})

for (const [host, error] of [['lost', 'outcome unknown'], ['failed', 'compile error']]) {
  test(`no duplicate operation when the first host is ${host} after dispatch`, () => {
    const { result, calls } = run({ [host]: builder, spare: builder }, ['gpu'], 'build')
    expect(result.error).toContain(error)
    expect(calls).toBe(`${host}:check device\n${host}:make game`)
  })
}
