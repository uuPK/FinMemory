import { plan } from './B1-plan.ts'
import { unique, type Method } from '../core/types.ts'
import { neighbors } from '../A/A4-event.ts'

// One follow-up, limited to links of the relevant task or evidence.
export const gap: Method = {
  id: 'B4',
  name: '缺项补查一次',
  async run(c) {
    const initial = await plan.run(c)
    const required = initial.filter(
      (f) =>
        ['basis', 'todo', 'received'].includes(f.field) ||
        (f.field === 'reserve' && /调整|减少/.test(c.text)),
    )
    const missing = required.flatMap((f) => f.links).filter((id) => !initial.some((x) => x.id === id))
    const missingReceipt = /到账/.test(c.text) && !initial.some((f) => f.field === 'paid')
    if (!missing.length && !missingReceipt) return initial
    c.counters.followups++
    const extra = neighbors(c, required)
    if (missingReceipt) {
      for (const row of initial.filter((f) => f.field === 'received'))
        extra.push(...c.lookup('paid', row.tag))
      if (!extra.some((f) => f.field === 'paid')) c.trace.push('仍缺同单到账凭证')
    }
    c.trace.push('补查 ' + extra.map((x) => x.id).join(','))
    return unique([...initial, ...extra])
  },
}
