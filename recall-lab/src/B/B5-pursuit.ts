import { budget, dot, type Method, type Vector } from '../core/types.ts'
import { fusion } from '../A/A6-fusion.ts'

// Greedy convex reconstruction with exact line search along the chosen segment.
export function pursue(query: Vector, docs: Vector[], k: number) {
  const order: number[] = []
  let point = query.map(() => 0)
  while (order.length < Math.min(k, docs.length)) {
    const residual = query.map((v, i) => v - point[i])
    let next = -1,
      best = -Infinity
    docs.forEach((d, i) => {
      if (order.includes(i)) return
      const gain = dot(residual, d)
      if (gain > best) {
        best = gain
        next = i
      }
    })
    if (next < 0) break
    const direction = docs[next].map((v, j) => v - point[j])
    const step =
      order.length === 0
        ? 1
        : Math.max(0, Math.min(1, dot(residual, direction) / (dot(direction, direction) || 1)))
    if (step <= 1e-9) break
    point = point.map((v, j) => v + step * direction[j])
    order.push(next)
  }
  return order
}
export const pursuit: Method = {
  id: 'B5',
  name: '残差互补选择',
  async run(c) {
    const pool = await fusion.run(c)
    const order = pursue(await c.embed(c.text), pool.map(c.document), budget)
    c.trace.push('A6 候选 ' + pool.length + '，残差选择 ' + order.length)
    return order.map((i) => pool[i])
  },
}
