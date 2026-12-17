import type { Method } from '../core/types.ts'
import { choose, rule } from './C1-rule.ts'
import { model, prepareRoutes } from './C2-model.ts'
export const hybrid: Method = {
  id: 'C3',
  name: '规则＋模型路由',
  prepare: prepareRoutes,
  run(c) {
    const ambiguous = choose(c) === 'fusion' || /接着|习惯|结合我的情况|上次/.test(c.text)
    c.trace.push(ambiguous ? '意图不明确，交给模型' : '规则直接处理')
    return (ambiguous ? model : rule).run(c)
  },
}
