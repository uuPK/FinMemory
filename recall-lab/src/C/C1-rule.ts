import type { Context, Method } from '../core/types.ts'
import { fields } from '../core/fields.ts'
import { needs } from '../B/B2-prospection.ts'
import { dispatch, type Route } from './routes.ts'

export function choose(c: Context): Route {
  if (/^什么是|^如何学习/.test(c.text)) return 'skip'
  if (/原话|回执编号/.test(c.text)) return 'source'
  if (needs(c.text).length) return 'prospection'
  if (/可安排资金|赎回|到账/.test(c.text)) return 'gap'
  if (fields(c.text).length > 1 || /分别|各自|为什么|原因/.test(c.text)) return 'plan'
  if (fields(c.text).length) return 'sql'
  return 'fusion'
}
export const rule: Method = { id: 'C1', name: '规则路由', run: (c) => dispatch(c, choose(c)) }
