import { fusion } from '../A/A6-fusion.ts'
import { rank } from '../core/rank.ts'
import type { Method } from '../core/types.ts'

// Two rounds of decaying activation on explicit directed evidence links.
export const ripple: Method = {
  id: 'B3',
  name: '两跳联想',
  async run(c) {
    const seeds = (await fusion.run(c)).slice(0, 5)
    let wave = new Map(seeds.map((f, i) => [f.id, 1 / (i + 1)]))
    const scores = new Map(wave)
    for (let hop = 1; hop <= 2; hop++) {
      const next = new Map<string, number>()
      for (const f of c.pool) {
        const energy = wave.get(f.id) ?? 0
        if (!energy) continue
        const links = c.pool.filter((x) => f.links.includes(x.id))
        for (const other of links)
          next.set(other.id, (next.get(other.id) ?? 0) + (0.7 * energy) / links.length)
      }
      if (!next.size) break
      for (const [id, weight] of next) scores.set(id, (scores.get(id) ?? 0) + weight)
      c.trace.push('第' + hop + '跳 ' + [...next.keys()].join(','))
      wave = next
    }
    return rank(c.pool, (f) => scores.get(f.id) ?? 0)
  },
}
