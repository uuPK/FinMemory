import { unique, type Context, type Fact, type Method, type Relation } from '../core/types.ts'
import { fields, findFields } from '../core/fields.ts'
import { rank } from '../core/rank.ts'

// B4 retains its explicit one-hop contract.
export function neighbors(c: Context, seeds: Fact[]) {
  const ids = new Set(seeds.flatMap((f) => f.links))
  return c.pool.filter((f) => ids.has(f.id))
}

const weights = { cause: 1, receipt: 1, dependency: 0.9, previous: 0.85, related: 0.6 }
const dependencies: Record<string, string[]> = {
  basis: ['deposit', 'reserve', 'emergency'],
  todo: ['requirement', 'tests'],
}

export function buildGraph(pool: Fact[]) {
  const byId = new Map(pool.map((f) => [f.id, f]))
  const graph = new Map<Fact, Map<Fact, Relation>>()
  for (const f of pool) {
    const edges = new Map<Fact, Relation>()
    graph.set(f, edges)
    function add(target: Fact | undefined, kind: Relation['kind'], weight: number = weights[kind]) {
      if (!target || target === f || !Number.isFinite(weight) || weight <= 0 || weight > 1) return
      if (
        (['received', 'paid'].includes(f.field) || ['received', 'paid'].includes(target.field)) &&
        f.tag !== target.tag
      )
        return
      if (kind === 'cause' && target.eventId && f.eventId && target.eventId !== f.eventId) return
      if ((edges.get(target)?.weight ?? 0) < weight) edges.set(target, { to: target.id, kind, weight })
    }
    for (const id of f.links) {
      const target = byId.get(id)
      if (!target) continue
      const kind = target.field === f.field ? 'previous' : target.field === 'cause' ? 'cause' : 'related'
      add(target, kind)
    }
    for (const edge of f.relations ?? []) add(byId.get(edge.to), edge.kind, edge.weight)
    const previous = pool
      .filter((g) => g.field === f.field && g.tag === f.tag && g.start < f.start)
      .sort((a, b) => b.start - a.start || b.known - a.known)[0]
    add(previous, 'previous')
    for (const other of pool) {
      if (f.eventId && f.eventId === other.eventId && other.field === 'cause') add(other, 'cause')
      if (f.field === 'received' && f.tag && other.field === 'paid' && other.tag === f.tag)
        add(other, 'receipt')
      if (dependencies[f.field]?.includes(other.field)) add(other, 'dependency')
    }
  }
  return graph
}

export const event: Method = {
  id: 'A4',
  name: '事件关系检索',
  run(c) {
    const graph = buildGraph(c.pool)
    const keys = fields(c.text)
    let seeds = findFields(c, keys)
    const asksWhy = /原因|为什么|为啥/.test(c.text)
    if (keys.includes('home') && /暂停/.test(c.text)) {
      const pause = c.pool
        .filter((f) => f.field === 'home' && f.text.includes('暂停'))
        .sort((a, b) => b.start - a.start)[0]
      if (!/现在|当前|目前/.test(c.text)) seeds = seeds.filter((f) => f.field !== 'home')
      if (pause) seeds.push(pause)
    }
    const change = /调整.*前|变更|变化|减少|增加|之前与|对比/.test(c.text)
    const scores = new Map<Fact, number>()
    let frontier = new Map<Fact, number>()
    for (const f of unique(seeds)) {
      scores.set(f, 1)
      frontier.set(f, 1)
    }
    for (let hop = 1; hop <= (c.hops ?? 2) && frontier.size; hop++) {
      const next = new Map<Fact, number>()
      for (const [from, score] of frontier) {
        for (const [to, edge] of graph.get(from) ?? []) {
          if (edge.kind === 'previous' && !change) continue
          if (edge.kind === 'cause' && !asksWhy) continue
          const value = score * edge.weight! * 0.8
          if (value <= (scores.get(to) ?? 0)) continue
          scores.set(to, value)
          next.set(to, value)
          c.trace.push(
            '第' +
              hop +
              '跳 ' +
              from.id +
              ' → ' +
              edge.kind +
              ' → ' +
              to.id +
              ' (' +
              value.toFixed(2) +
              ')',
          )
        }
      }
      frontier = next
    }
    return rank([...scores.keys()], (f) => scores.get(f)!)
  },
}
