import { randomUUID } from 'node:crypto'
import { homedir } from 'node:os'
import { isAbsolute, join, relative, resolve } from 'node:path'
import { existsSync, lstatSync, readFileSync, realpathSync } from 'node:fs'
import { readFile, readdir } from 'node:fs/promises'
import type { ExtensionAPI, ExtensionContext, ToolCallEvent } from '@oh-my-pi/pi-coding-agent'

const roles = ['astra', 'neon', 'deepseek', 'sol', 'opus', 'terra']
const suffix = /:(?:off|minimal|low|medium|high|xhigh|auto)$/
type Route = { selector: string; family: string }

// Credit the choice we can dispatch again, not a second vote for the
// fixed effort that an automatic choice happened to use.
function matchesRun(requested: string, actual: string) {
  const effort = suffix.exec(actual)
  if (!effort || effort[0] === ':auto') return false
  const model = actual.slice(0, effort.index)
  return requested === actual || requested === model || requested === `${model}:auto`
}
export async function lineup(routes: Route[], kind: string, dir: string, count = 2) {
  const scores = new Map(routes.map(({ selector }) => [selector, { yes: 0, n: 0 }]))
  const files = await readdir(dir, { withFileTypes: true }).catch(e => {
    if (e.code === 'ENOENT') return []
    throw e
  })
  const recent = files.filter(f => f.isFile() && /^\d{4}-\d\d-\d\d-/.test(f.name) &&
    f.name.slice(11).startsWith(kind + '-') && f.name.endsWith('.md')).map(f => f.name).sort().slice(-30)
  for (const file of recent) {
    const seen = new Set<string>()
    for (const row of (await readFile(join(dir, file), 'utf8')).split('\n')) {
      const [tag, selector, actual, status, verdict, extra] = row.trim().split(/\s+/)
      if (tag !== 'route' || status !== 'direct' || extra || (verdict !== 'yes' && verdict !== 'no')) continue
      const score = scores.get(selector)
      if (!score || seen.has(selector) || !matchesRun(selector, actual)) continue
      seen.add(selector)
      score.n++
      if (verdict === 'yes') score.yes++
    }
  }
  const pool = routes.map(route => {
    const {yes, n} = scores.get(route.selector)!
    return {...route, n, rate: (yes + 1) / (n + 2)}
  }).sort((a, b) => b.rate - a.rate)
  const selected: string[] = []
  const families = new Set<string>()
  while (pool.length && selected.length < count) {
    if (count > 1 && selected.length === count - 1) pool.sort((a, b) => a.n - b.n || b.rate - a.rate)
    const next = pool.findIndex(r => !families.has(r.family))
    const [r] = pool.splice(Math.max(0, next), 1)
    families.add(r.family)
    selected.push(r.selector)
  }
  return selected
}

// Isolated checkouts separate files, not network, accounts or shell effects.
// Restrict trial writers further, including symlinked destinations and URIs.
export function localEdit(cwd: string, path: string) {
  if (!path || path.includes(':') || path.startsWith('~') || path.split(/[\\/]/).includes('..')) return false
  const rel = relative(cwd, resolve(cwd, path))
  if (!rel || isAbsolute(rel)) return false
  let target = realpathSync(cwd)
  for (const part of rel.split(/[\\/]/)) {
    if (part === '..' || ['.git', '.omp'].includes(part.toLowerCase())) return false
    target = join(target, part)
    const stat = lstatSync(target, {throwIfNoEntry:false})
    if (stat?.isSymbolicLink() || stat?.isFile() && stat.nlink > 1) return false
  }
  return true
}

// OMP supplies all normalized edit paths at the final gate, except the
// destination of a hashline move. Don't authorize a move from its source alone.
export function permitsEdit(pi: ExtensionAPI, cwd: string, input: unknown) {
  if (!input || typeof input !== 'object') return false
  const raw = 'input' in input ? input.input : '_input' in input ? input._input : undefined
  if (typeof raw === 'string' && /^\s*MV\s/m.test(raw)) return false
  const paths = 'paths' in input ? input.paths : 'path' in input ? [input.path] : []
  return Array.isArray(paths) && paths.length > 0 && paths.every(path => {
    if (typeof path !== 'string') return false
    const target = pi.pi.unwrapHashlineHeaderPath(path.trim())
    return !target.startsWith('@') && localEdit(cwd, target)
  })
}

export default function arity(pi: ExtensionAPI) {
  const preference = join(homedir(), '.omp', 'arity')
  pi.registerFlag('arity', {
    type: 'string',
    default: lstatSync(preference, {throwIfNoEntry:false})?.isFile() ? readFileSync(preference, 'utf8').trim() : '1',
    description: 'Maximum independent attempts per Donna assignment (default: 1)',
  })
  // Keep only routing metadata. Preflight sees the same exact pins as the
  // approval UI. Never switch providers or invent a selector after approval.
  const pending = new Map<string, Map<number, {agent: string; model: string}>>()
  pi.on('tool_call', async (event, ctx) => {
    const result = await expand(pi, event, ctx)
    if (!result?.input) return result
    const slots = new Map<number, {agent: string; model: string}>()
    result.input.tasks.forEach((item, i) => {
      if (typeof item.model === 'string' && typeof item.agent === 'string') slots.set(i, {agent:item.agent, model:item.model})
    })
    // A cancelled approval may never issue a spawn or a result.
    if (pending.size >= 128) pending.delete(pending.keys().next().value!)
    pending.set(event.toolCallId, slots)
    return result
  })
  pi.on('before_subagent_spawn', event => {
    if (event.invocationKind !== 'task' || !event.parentToolCallId || event.itemIndex === undefined) return
    const slots = pending.get(event.parentToolCallId)
    const slot = slots?.get(event.itemIndex)
    if (!slots || !slot) return
    slots.delete(event.itemIndex)
    if (!slots.size) pending.delete(event.parentToolCallId)
    if (slot.agent !== event.agent || !event.patterns.includes(slot.model))
      return {block: true, reason: 'Task changed after model selection.'}
    return {model: slot.model, note: 'Independent attempt'}
  })
  pi.on('tool_call_final', (event, ctx) => {
    if (ctx.agent.kind !== 'sub') return
    const trial = ctx.agent.name === 'patch-trial'
    if (!trial && !(ctx.agent.name === 'scout' && /ArityRead[0-9a-f]{12}/.test(ctx.agent.id))) return
    if (event.toolName === 'yield') return
    if (['read', 'grep', 'glob', 'ast_grep'].includes(event.toolName)) {
      const input = event.input
      if (input && typeof input === 'object' && (!('path' in input) ||
          typeof input.path === 'string' && !input.path.includes('://'))) return
    }
    if (trial && (event.toolName === 'edit' || event.toolName === 'write') &&
        permitsEdit(pi, ctx.cwd, event.input)) return
    return {block: true, reason: 'Trial workers may inspect files and edit only their own isolated patch.'}
  })
}

export async function expand(pi: ExtensionAPI, event: ToolCallEvent, ctx: ExtensionContext) {
  if (event.toolName !== 'task') return
  const input = event.input as {context?: string; tasks?: Record<string, unknown>[]; wake?: string}
  const item = input.tasks?.[0]
  if (ctx.agent.kind !== 'main') {
    if (input.tasks?.some(t => t.agent === 'patch-trial')) return {block:true, reason:'Only a manager may start a patch trial.'}
    return
  }
  const raw = pi.getFlag('arity')
  const count = typeof raw === 'string' && /^[1-9]\d*$/.test(raw) ? Number(raw) : 1
  const parallel = Number.isSafeInteger(count) && count > 1
  const trial = input.tasks?.some(t => t.agent === 'patch-trial')
  if (!parallel && !trial && !item?.isolated) return
  const task = pi.getAllTools().find(tool => tool.name === 'task')
  const prompt = ctx.getSystemPrompt()
  const manager = prompt.some(p => p.includes('<!-- donna:manager -->'))
  // Check explicit trials even when automatic comparison is off.
  const retained = (trial || item?.isolated) && manager &&
    task?.description.includes('- `isolated`: worktree; changes retained, not applied.') &&
    existsSync(join(ctx.cwd, '.git'))
  if (trial && (!retained || input.tasks?.some(t => t.agent === 'patch-trial' && t.isolated !== true) ||
      existsSync(join(ctx.cwd, '.omp/agents/patch-trial.md'))))
    return {block:true, reason:'Patch trials require a manager, the restricted worker and non-applying isolation.'}
  if (event.masked || !item || input.tasks?.length !== 1 || item.model || item.steps || item.tools || item.outputSchema || !item.task) return
  if (!manager && !([homedir(), join(homedir(), 'Projects')].includes(ctx.cwd) &&
      prompt.some(p => p.includes('<!-- donna:secretary -->')))) return
  const kind = /^(scheduling|drafting|analysis|troubleshooting|coding|general):\s*\S/i.exec(input.context?.trim() ?? '')?.[1].toLowerCase()
  if (!kind || ctx.sessionModes?.getState().plan === 'active') return
  const ordinary = !item.agent || item.agent === 'task'
  // Isolation is the native signal for an authorized implementation trial.
  // Never infer permission to edit three copies from a topic label alone.
  const patch = item.agent === 'patch-trial' || (ordinary && kind === 'coding' && item.isolated === true)
  if (patch && !retained) return {block:true, reason:'No retained worktrees available.'}
  if (!parallel || (item.isolated && !patch)) return
  const research = item.agent === 'research'
  const read = item.agent === 'scout' || (ordinary && kind === 'analysis')
  const draft = item.agent === 'candidate' || (ordinary && kind === 'drafting')
  if (!patch && !research && !read && !draft && !ordinary) return
  const inspect = read || (manager && ordinary && !patch && (kind === 'coding' || kind === 'troubleshooting'))
  const agent = patch ? 'patch-trial' : research ? 'research' : inspect ? 'scout' : 'candidate'
  if (!task?.description.includes('`' + agent + '`') || existsSync(join(ctx.cwd, `.omp/agents/${agent}.md`))) {
    if (patch) return {block:true, reason:'Restricted patch worker unavailable or shadowed.'}
    return
  }
  const grants = pi.pi.settings.grantAuthority().getModelRoles()
  const models = new Map(ctx.models.list().map(m => [`${m.provider}/${m.id}`, m]))
  const routes: Route[] = []
  for (const role of roles) {
    const patterns = grants[role]?.split(',').map(s => s.trim()) ?? []
    const selector = patterns.find(s => models.has(s.replace(suffix, '')) && task.description.includes('`' + s + '`'))
    if (!selector || routes.some(r => r.selector === selector)) continue
    routes.push({selector, family: ctx.models.family(models.get(selector.replace(suffix, ''))!)})
  }
  if (!routes.length) {
    if (patch) return {block:true, reason:'No eligible patch models available.'}
    return
  }
  const mode = patch ? 'patch' : research ? 'research' : read ? 'read' : draft ? 'answer' : inspect ? 'review' : 'proposal'
  const compare = patch || research || read || draft
  if (compare && routes.length < 2) return
  const slots = compare ? count : count - 1
  const operator = !compare && ctx.models.resolve('@task')
  const alternatives = operator ? routes.filter(r => r.family !== ctx.models.family(operator)) : routes
  const key = `${mode}-${kind}`
  const selected = await lineup(alternatives.length >= slots ? alternatives : routes, key, join(homedir(), 'Research', 'arity'), slots)
  const id = randomUUID().replaceAll('-', '').slice(0, 12)
  const attempts = selected.map((model, i) => ({
    ...compare ? item : {
      task: inspect ? 'Inspect local source for the shared objective. Report the relevant paths, evidence, and likely fix. Do not modify anything.'
        : 'Propose the best answer to the shared brief. Check constraints and flag unknowns. Do not act.',
      solutionSpace: 'Independent assessment of the shared brief.',
    },
    agent, model, name: `${inspect ? 'ArityRead' : 'Option'}${id}${i}`,
  }))
  return {
    input: {...input, tasks: compare ? attempts : [item, ...attempts], wake: input.wake ?? 'all'},
    additionalContext: [
      `Review ${attempts.length} ${mode} attempts against the original intent. Read each history://<id> and deliverable; combine contributions, flag gaps and never repeat a real action.`,
      compare ? 'Use the same acceptance check. Ties are valid.' : 'Grade the alternatives separately from the operator’s execution.',
      `In ~/Research/arity/YYYY-MM-DD-${key}-${id}.md record verified attempts as: route <requested-selector> <actual-provider/model:effort> direct yes|no.`,
      'Credit matching provider/model and concrete effort only (:auto or unspecified accepts any confirmed tier). OMP may omit its fallback flag on a matching settled direct run. Exclude fallbacks, uncertain attribution, bad briefs, missing deliverables and infrastructure failures; no means a fair check failed.',
    ].join(' '),
  }
}
