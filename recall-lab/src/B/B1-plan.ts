import { fields, findFields } from '../core/fields.ts'
import { unique, type Method } from '../core/types.ts'

// KITE-inspired plan compiled from a closed vocabulary. No generated SQL.
export const plan: Method = {
  id: 'B1',
  name: '结构化拆问',
  run(c) {
    const keys = fields(c.text)
    const reason = /为什么|原因/.test(c.text) && /暂停/.test(c.text)
    const current = /现在|当前|目前/.test(c.text)
    const tasks = keys.filter((k) => k !== 'home' || !reason || current)
    c.trace.push(
      '按条件查 ' + tasks.join(',') + ' 时间 ' + c.windows.map((w) => w.at + '/' + w.known).join(','),
    )
    const answers = findFields(c, tasks)
    if (reason) {
      const event = c.pool.find((f) => f.field === 'home' && f.text.includes('暂停'))
      if (event) {
        answers.push(event, ...c.pool.filter((f) => f.field === 'cause' && event.links.includes(f.id)))
        c.trace.push('暂停事件及对应原因')
      }
    }
    return unique(answers)
  },
}
