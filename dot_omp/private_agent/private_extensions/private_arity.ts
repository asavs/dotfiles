import { randomUUID } from 'node:crypto'
import { homedir } from 'node:os'
import { join } from 'node:path'
import { existsSync } from 'node:fs'
import { readFile, readdir } from 'node:fs/promises'
import type { ExtensionAPI, ExtensionContext, ToolCallEvent } from '@oh-my-pi/pi-coding-agent'

// Only the original task may operate the computer. Its item, tools, model and
// prewalk are untouched. Context is the common brief; item details stay private.
const roles = ['astra', 'neon', 'deepseek', 'sol', 'opus', 'terra']
const suffix = /:(?:off|minimal|low|medium|high|xhigh|auto)$/
type Route = { selector: string; family: string }

// Read only the routing rows of recent, local verdicts. No history is a normal
// cold start. Old free-form notes and unranked results carry no weight.
export async function lineup(routes: Route[], kind: string, dir: string) {
  const scores = new Map(routes.map(({ selector }) => [selector, { yes: 0, n: 0 }]))
  const files = await readdir(dir, { withFileTypes: true }).catch((e) => {
    if (e.code === 'ENOENT') return []
    throw e
  })
  const recent = files.filter(f => f.isFile() && /^\d{4}-\d\d-\d\d-/.test(f.name) &&
    f.name.slice(11).startsWith(kind + '-') && f.name.endsWith('.md')).map(f => f.name).sort().slice(-30)
  for (const file of recent) {
    const seen = new Set<string>()
    for (const row of (await readFile(join(dir, file), 'utf8')).split('\n')) {
      const [tag, selector, verdict] = row.trim().split(/\s+/)
      const score = scores.get(selector)
      if (tag !== 'route' || !score || seen.has(selector) || !['yes', 'no'].includes(verdict)) continue
      seen.add(selector)
      score.n++
      if (verdict === 'yes') score.yes++
    }
  }
  const ranked = routes.map(route => {
    const {yes, n} = scores.get(route.selector)!
    return {...route, n, rate: (yes + 1) / (n + 2)}
  }).sort((a, b) => b.rate - a.rate)
  const [best, ...rest] = ranked
  if (!best) return []
  rest.sort((a, b) => a.n - b.n || b.rate - a.rate)
  const other = rest.find(r => r.family !== best.family) ?? rest[0]
  return other ? [best.selector, other.selector] : [best.selector]
}

export default function arity(pi: ExtensionAPI) {
  pi.on('tool_call', (event, ctx) => expand(pi, event, ctx))
}

export async function expand(pi: ExtensionAPI, event: ToolCallEvent, ctx: ExtensionContext) {
    if (event.toolName !== 'task' || event.masked || ctx.agent.kind !== 'main') return
    const input = event.input as { context?: string; tasks?: Record<string, unknown>[]; wake?: string }
    const item = input.tasks?.[0]
    if (!item || input.tasks?.length !== 1 || item.agent && item.agent !== 'task' ||
        item.model || item.isolated || item.steps || item.tools || item.outputSchema || !item.task) return
    const prompt = ctx.getSystemPrompt()
    if (!prompt.some(p => p.includes('<!-- donna:manager -->')) &&
        !([homedir(), join(homedir(), 'Projects')].includes(ctx.cwd) &&
          prompt.some(p => p.includes('<!-- donna:secretary -->')))) return
    const kind = /^(scheduling|drafting|analysis|troubleshooting|coding|general):\s*\S/i.exec(input.context?.trim() ?? '')?.[1].toLowerCase()
    if (!kind || ctx.sessionModes?.getState().plan === 'active') return
    // A project definition would shadow the user's tool-less candidate.
    if (existsSync(join(ctx.cwd, '.omp/agents/candidate.md'))) return
    // Use the host's roles, not a project's own provider choices. Only request
    // exact selectors advertised by the active tool; native preflight is final.
    const task = pi.getAllTools().find(tool => tool.name === 'task')
    if (!task?.description.includes('`candidate`')) return
    const grants = pi.pi.settings.grantAuthority().getModelRoles()
    const models = new Map(ctx.models.list().map(m => [`${m.provider}/${m.id}`, m]))
    const routes: Route[] = []
    for (const role of roles) {
      const patterns = grants[role]?.split(',').map(s => s.trim()) ?? []
      const selector = patterns.find(s => models.has(s.replace(suffix, '')) && task.description.includes('`' + s + '`'))
      if (!selector || routes.some(r => r.selector === selector)) continue
      const model = models.get(selector.replace(suffix, ''))!
      routes.push({ selector, family: ctx.models.family(model) })
    }
    if (!routes.length) return
    // Keep the operator's normal route; prefer other families for proposals.
    const operator = ctx.models.resolve('@task')
    const alternatives = operator ? routes.filter(r => r.family !== ctx.models.family(operator)) : routes
    const selected = await lineup(alternatives.length >= 2 ? alternatives : routes, kind, join(homedir(), 'Research', 'arity'))
    const id = randomUUID().replaceAll('-', '').slice(0, 12)
    const proposals = selected.map((model, i) => ({
      agent: 'candidate', model, name: `Option${id}${i}`,
      task: 'Propose the best answer to the shared brief. Check the constraints and flag what is unknown. Do not act.',
      solutionSpace: 'Independent proposal using only the supplied facts.',
    }))
    return {
      input: { ...input, tasks: [item, ...proposals], wake: input.wake ?? 'all' },
      additionalContext: `One operator, ${proposals.length} independent proposals. Verify the result against the brief. Never repeat the action. Verdict key: ${kind}-${id}.`,
    }
}
