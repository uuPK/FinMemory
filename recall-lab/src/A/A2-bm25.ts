import { describe, type Fact, type Method } from '../core/types.ts'
import { rank } from '../core/rank.ts'
const segmenter = new Intl.Segmenter('zh', { granularity: 'word' })
const tokenize = (s: string) =>
  [...segmenter.segment(s.toLowerCase())]
    .filter((x) => x.isWordLike && !/^(我|的|是|了|吗|和|什么|多少|现在|请)$/.test(x.segment))
    .map((x) => x.segment)

export function bm25Score(
  tf: number,
  df: number,
  n: number,
  length: number,
  avg: number,
  k1 = 1.5,
  b = 0.75,
) {
  const idf = Math.log(1 + (n - df + 0.5) / (df + 0.5))
  return (idf * tf * (k1 + 1)) / (tf + k1 * (1 - b + (b * length) / avg))
}

// Build term postings once. Recalculate statistics over the visible snapshot
// so that hidden users, deleted rows and future facts cannot influence ranks.
export function buildBm25(rows: Fact[]) {
  const postings = new Map<string, Map<Fact, number>>()
  const lengths = new Map<Fact, number>()
  for (const f of rows) {
    if (f.deleted) continue
    const tokens = tokenize(describe(f))
    lengths.set(f, tokens.length)
    for (const t of tokens) {
      const list = postings.get(t) ?? new Map<Fact, number>()
      list.set(f, (list.get(f) ?? 0) + 1)
      postings.set(t, list)
    }
  }
  return (text: string, pool: Fact[]) => {
    if (!pool.length) return []
    const allowed = new Set(pool)
    const avg = pool.reduce((sum, f) => sum + lengths.get(f)!, 0) / pool.length || 1
    const scores = new Map<Fact, number>()
    for (const t of new Set(tokenize(text))) {
      const hits = [...(postings.get(t) ?? [])].filter(([f]) => allowed.has(f))
      for (const [f, tf] of hits) {
        scores.set(
          f,
          (scores.get(f) ?? 0) + bm25Score(tf, hits.length, pool.length, lengths.get(f)!, avg),
        )
      }
    }
    return rank([...scores.keys()], (f) => scores.get(f)!)
  }
}
export const bm25: Method = { id: 'A2', name: '中文 BM25', run: (c) => c.lexical(c.text, c.pool) }
