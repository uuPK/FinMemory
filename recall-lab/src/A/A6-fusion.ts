import type { Method } from '../core/types.ts'
import { rrf } from '../core/rank.ts'
import { bm25 } from './A2-bm25.ts'
import { vector } from './A3-vector.ts'
export const fusion: Method = {
  id: 'A6',
  name: 'BM25＋BGE',
  async run(c) {
    const lists = await Promise.all([bm25.run(c), vector.run(c)])
    lists.forEach((rows, i) => c.trace.push('A' + (i + 2) + ' ' + rows.map((f) => f.id).join(',')))
    return rrf(lists)
  },
}
