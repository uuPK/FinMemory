import { rrf } from '../core/rank.ts'
import type { Method } from '../core/types.ts'
import { receiptNumbers } from '../core/policy.ts'
import { sql } from './A1-sql.ts'
import { bm25 } from './A2-bm25.ts'
import { vector } from './A3-vector.ts'
import { event } from './A4-event.ts'
import { source } from './A5-source.ts'

export const all: Method = {
  id: 'A7',
  name: '全通道 RRF',
  async run(c) {
    const channels = [sql, bm25, vector, event, source]
    const lists = await Promise.all(channels.map((m) => m.run(c)))
    channels.forEach((m, i) => c.trace.push(m.id + ' ' + lists[i].map((f) => f.id).join(',')))
    // Exact identifiers are constraints, not soft relevance signals.
    if (receiptNumbers(c.text).length || /(?:来源|消息|原文)\s*(?:ID|编号)/i.test(c.text)) {
      const exact = new Set(lists[channels.indexOf(source)])
      return rrf(lists.map((list) => list.filter((f) => exact.has(f))))
    }
    return rrf(lists)
  },
}
