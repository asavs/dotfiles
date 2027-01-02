import { execFile } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'
import { promisify } from 'node:util'
import type { ExtensionAPI, ExtensionContext } from '@oh-my-pi/pi-coding-agent'

type Machine = { capabilities: string[]; probe: string; operations: Record<string, string> }
type Request = { requires: string[]; operation?: string }
const exec = promisify(execFile)

function inventory() {
  const path = join(homedir(), '.omp', 'inventory.yml')
  let text: string
  try { text = readFileSync(path, 'utf8') } catch (e) {
    if ((e as NodeJS.ErrnoException).code === 'ENOENT') return []
    throw e
  }
  const entries: [string, Machine][] = []
  const machines = (Bun.YAML.parse(text) as { machines?: Record<string, Machine | string> } | null)?.machines
  for (const [host, m] of Object.entries(machines ?? {})) {
    // Free-form inventory notes and unconfigured SSH hosts never opt in.
    if (!m || typeof m !== 'object' || !Object.hasOwn(m, 'operations')) continue
    if (!/^(?:[\w.][\w.-]*@)?[\w][\w.-]*$/.test(host) ||
        !Array.isArray(m.capabilities) || !m.capabilities.every(c => typeof c === 'string' && c.length) ||
        typeof m.probe !== 'string' || !m.probe.trim() || !m.operations ||
        typeof m.operations !== 'object' || Array.isArray(m.operations) ||
        !Object.values(m.operations).every(c => typeof c === 'string' && c.trim())) {
      throw new Error('Invalid compute entry in ~/.omp/inventory.yml')
    }
    entries.push([host, m])
  }
  return entries
}

async function ssh(host: string, command: string, timeout: number, signal?: AbortSignal) {
  // No local shell, prompts, implicit trust, or forwarding. Only the private
  // inventory supplies command text; never interpolate a worker argument.
  return exec('ssh', ['-nT', '-oBatchMode=yes', '-oStrictHostKeyChecking=yes', '-oConnectTimeout=4',
    '-oClearAllForwardings=yes', '-oForwardAgent=no', '-oForwardX11=no', '--', host, command],
    { signal, timeout, maxBuffer: 64 * 1024, encoding: 'utf8' })
}

export async function compute({ requires, operation }: Request, signal?: AbortSignal) {
  const available = []
  const unavailable: string[] = []
  for (const [host, m] of inventory()) {
    if (!requires.every(c => m.capabilities.includes(c))) continue
    if (operation !== undefined && !Object.hasOwn(m.operations, operation)) continue
    signal?.throwIfAborted()
    try { await ssh(host, m.probe, 6000, signal) } catch (e) {
      signal?.throwIfAborted()
      if ((e as NodeJS.ErrnoException).code === 'ENOENT') throw new Error('OpenSSH client not found')
      unavailable.push(host)
      continue
    }
    if (operation === undefined) {
      available.push({ host, capabilities: m.capabilities, operations: Object.keys(m.operations) })
      continue
    }
    // Failover stops at dispatch. A disconnect can hide a successful remote run.
    try {
      const { stdout, stderr } = await ssh(host, m.operations[operation], 60000, signal)
      return { host, operation, exit: 0, stdout, stderr }
    } catch (e) {
      const { code, stderr } = e as { code?: number; stderr?: string }
      const status = typeof code === 'number' && code !== 255 ? `exit ${code}` : 'outcome unknown'
      throw new Error(`${host}: ${operation}: ${status}. Verify before retrying. ${stderr?.trim() ?? ''}`)
    }
  }
  if (operation !== undefined) throw new Error(unavailable.length
    ? 'No matching resource passed its readiness check. Nothing dispatched.'
    : 'No configured resource matches that operation and those capabilities. Nothing dispatched.')
  return { available, unavailable }
}

export default function register(pi: ExtensionAPI) {
  const { Type } = pi.typebox
  const eligible = (ctx: ExtensionContext) => ctx.agent.kind === 'sub' && ctx.agent.name === 'task' &&
    pi.getActiveTools().includes('bash')
  pi.registerTool({
    name: 'compute', label: 'Compute', defaultInactive: true, loadMode: 'essential', approval: 'exec',
    description: 'When local evidence is insufficient, find ready resources by required capabilities ([] for any). Omit operation to discover. Run one listed operation only within the assignment; verify uncertain results before retrying.',
    parameters: Type.Object({
      requires: Type.Array(Type.String({ minLength: 1 })),
      operation: Type.Optional(Type.String({ minLength: 1 })),
    }, { additionalProperties: false }),
    async execute(_id, params, signal, _update, ctx) {
      if (!eligible(ctx)) throw new Error('Compute requires an ordinary shell-enabled task worker')
      const result = await compute(params, signal)
      return { content: [{ type: 'text', text: JSON.stringify(result) }], details: result }
    },
  })
  pi.on('session_start', async (_event, ctx) => {
    if (eligible(ctx) && pi.getAllTools().some(t => t.name === 'compute') && inventory().length) {
      await pi.setActiveTools([...pi.getActiveTools(), 'compute'])
    }
  })
}
