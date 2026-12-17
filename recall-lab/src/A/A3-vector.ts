import { dot, type Method } from '../core/types.ts'
import { rank } from '../core/rank.ts'
export const vector: Method = {
  id: 'A3',
  name: 'BGE 语义',
  async run(c) {
    const query = await c.embed(c.text)
    return rank(c.pool, (f) => dot(query, c.document(f)), -Infinity)
  },
}
