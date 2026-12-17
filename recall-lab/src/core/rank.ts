import { unique, channelLimit, type Fact } from './types.ts'
export function rank(rows: Fact[], score: (row: Fact) => number, lowerBound = 0) {
  return rows
    .map((f) => ({ f, score: score(f) }))
    .filter((r) => Number.isFinite(r.score) && r.score > lowerBound)
    .sort((a, b) => b.score - a.score || a.f.id.localeCompare(b.f.id))
    .slice(0, channelLimit)
    .map((r) => r.f)
}
export function rrf(lists: Fact[][], k = 60) {
  const scores = new Map<string, number>()
  const rows = new Map<string, Fact>()
  for (const list of lists) {
    unique(list)
      .slice(0, channelLimit)
      .forEach((f, i) => {
        rows.set(f.id, f)
        scores.set(f.id, (scores.get(f.id) ?? 0) + 1 / (k + i + 1))
      })
  }
  return rank([...rows.values()], (f) => scores.get(f.id)!)
}
