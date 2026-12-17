import type { Method, Context } from '../core/types.ts'
import { sql } from '../A/A1-sql.ts'
import { source } from '../A/A5-source.ts'
import { fusion } from '../A/A6-fusion.ts'
import { plan } from '../B/B1-plan.ts'
import { prospection } from '../B/B2-prospection.ts'
import { gap } from '../B/B4-gap.ts'

const skip: Method = { id: 'skip', name: '跳过', run: () => [] }
export const routes = { skip, sql, source, fusion, plan, prospection, gap }
export type Route = keyof typeof routes
export function dispatch(c: Context, key: Route) {
  const m = routes[key]
  c.trace.push(m.id + ' ' + m.name)
  return m.run(c)
}
