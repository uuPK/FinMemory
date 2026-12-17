import { unique, type Method, type Fact } from '../core/types.ts'
import { fields } from '../core/fields.ts'
import { rule } from './C1-rule.ts'

// Preserve which fact belongs to each condition even when both map to the same ID.
export const contrast: Method = {
  id: 'C4',
  name: '条件变化对照',
  async run(c) {
    const initial = await rule.run(c)
    const checks: Fact[] = []
    for (const field of fields(c.text)) {
      const tags = [
        ...new Set(
          c.pool.filter((f) => f.field === field && f.tag && c.text.includes(f.tag)).map((f) => f.tag),
        ),
      ]
      if (c.windows.length < 2 && tags.length < 2) continue
      for (const w of c.windows)
        for (const tag of tags.length ? tags : [undefined]) {
          const matches = c.lookup(field, tag, w)
          checks.push(...matches)
          c.trace.push(
            [
              field,
              tag ?? '通用',
              '生效日≤' + w.at,
              '获知日≤' + w.known,
              '→',
              matches.map((x) => x.id).join(',') || '缺失',
            ].join(' '),
          )
        }
    }
    const missed = unique(checks).filter((f) => !initial.includes(f))
    if (missed.length) {
      c.trace.push('对照补回 ' + missed.map((x) => x.id).join(','))
      c.counters.followups++
    }
    return unique([...checks, ...initial])
  },
}
