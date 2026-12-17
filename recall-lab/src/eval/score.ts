import { memory } from '../../data/memory.ts'
import type { Case } from '../../data/cases.ts'
import type { Result } from '../core/engine.ts'
export function score(test: Case, result: Result) {
  const { id, topic, request, required, optional, forbidden } = test
  const { facts, ...cost } = result
  const got = facts.map((f) => f.id)
  const missing = required.filter((x) => !got.includes(x))
  const extra = got.filter((x) => !required.includes(x) && !optional.includes(x))
  const bad = got.filter((x) => forbidden.includes(x))
  const stale = facts
    .filter(
      (f) =>
        bad.includes(f.id) &&
        memory.some(
          (newer) =>
            required.includes(newer.id) &&
            f.field === newer.field &&
            f.tag === newer.tag &&
            f.start < newer.start,
        ),
    )
    .map((f) => f.id)
  const empty = required.length === 0
  return {
    id,
    topic,
    text: request.text,
    required,
    optional,
    forbidden,
    got,
    missing,
    extra,
    bad,
    stale,
    recall: empty ? null : 1 - missing.length / required.length,
    precision: got.length ? 1 - extra.length / got.length : null,
    complete: empty ? null : missing.length === 0,
    exact: !missing.length && !extra.length,
    ...cost,
  }
}
export type Row = ReturnType<typeof score>
export function summary(rows: Row[]) {
  const answerable = rows.filter((r) => r.complete !== null)
  const negative = rows.filter((r) => r.complete === null)
  const times = rows.map((r) => r.ms).sort((a, b) => a - b)
  const sum = (key: 'tokens' | 'vectors' | 'routes' | 'followups') =>
    rows.reduce((a, r) => a + r[key], 0)
  const nGot = rows.reduce((a, r) => a + r.got.length, 0)
  const extra = rows.reduce((a, r) => a + r.extra.length, 0)
  return {
    complete: answerable.filter((r) => r.complete).length,
    n: answerable.length,
    exact: rows.filter((r) => r.exact).length,
    total: rows.length,
    recall: answerable.length ? answerable.reduce((a, r) => a + r.recall!, 0) / answerable.length : null,
    precision: nGot ? 1 - extra / nGot : null,
    stale: rows.filter((r) => r.stale.length).length,
    bad: rows.filter((r) => r.bad.length).length,
    falseHits: negative.filter((r) => r.got.length).length,
    negative: negative.length,
    p95: times[Math.ceil(times.length * 0.95) - 1],
    tokens: sum('tokens') / rows.length,
    vectors: sum('vectors'),
    routes: sum('routes'),
    followups: sum('followups'),
  }
}
export const percent = (x: number | null) => (x === null ? '—' : (x * 100).toFixed(1) + '%')
export function display(s: ReturnType<typeof summary>) {
  return {
    找齐: s.n ? s.complete + '/' + s.n : '—',
    完全匹配: s.exact + '/' + s.total,
    召回率: percent(s.recall),
    精确率: percent(s.precision),
    禁用命中题: s.bad,
    旧版误召题: s.stale,
    空题误召: s.negative ? s.falseHits + '/' + s.negative : '—',
    P95ms: s.p95.toFixed(2),
    平均词元: s.tokens.toFixed(1),
    向量调用: s.vectors,
    路由模型: s.routes,
    补查: s.followups,
  }
}
