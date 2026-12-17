import { test } from 'node:test'
import assert from 'node:assert/strict'
import { memory, owner } from '../data/memory.ts'
import { cases } from '../data/cases.ts'
import { createStore } from '../src/core/store.ts'
import { rrf } from '../src/core/rank.ts'
import { score, summary } from '../src/eval/score.ts'
import { pursue } from '../src/B/B5-pursuit.ts'

const request = (text: string) => ({ text, scope: owner, day: 15 })
test('标注没有混入问题，所有证据编号存在且分类互斥', () => {
  const ids = new Set(memory.map((f) => f.id))
  assert.equal(ids.size, memory.length)
  assert.equal(new Set(cases.map((t) => t.id)).size, 30)
  for (const t of cases) {
    assert.deepEqual(Object.keys(t.request).sort(), ['day', 'scope', 'text'])
    const labels = [...t.required, ...t.optional, ...t.forbidden]
    assert.equal(new Set(labels).size, labels.length)
    assert.ok(labels.every((id) => ids.has(id)))
  }
})
test('SQL 快照隔离租户、用户、项目、删除、未来生效和未来获知的事实', () => {
  const store = createStore(memory)
  try {
    const view = store.view(request('存款'))
    assert.ok(view.pool.every((f) => !f.id.startsWith('x')))
    assert.deepEqual(
      view.lookup('deposit').map((f) => f.id),
      ['d2'],
    )
    assert.deepEqual(view.lookup('deposit', undefined, { at: 15, known: 17 }), [])
    assert.deepEqual(store.view(request('17日的存款')).pool, [])
    assert.deepEqual(
      store.view({ ...request('项目'), scope: { ...owner, project: 'unknown' } }).pool,
      [],
    )
  } finally {
    store.close()
  }
})
test('改变补述的生效日期后，同一问题可以合法得到相同版本', () => {
  const store = createStore(memory.map((f) => (f.id === 'h2' ? { ...f, start: 10 } : f)))
  try {
    const v = store.view(request('9日购房当时知道的和今天回看有什么区别？'))
    assert.deepEqual(
      v.windows.map((w) => v.lookup('home', undefined, w)[0].id),
      ['h1', 'h1'],
    )
  } finally {
    store.close()
  }
})
test('RRF 同一路去重，多路命中提高排序', () => {
  const [a, b] = memory
  assert.deepEqual(rrf([[a, a, b], [b]]), [b, a])
})
test('残差选择会跳过重复方向，并在残差为零时结束', () => {
  assert.deepEqual(
    pursue(
      [0.6, 0.4],
      [
        [1, 0],
        [1, 0],
        [0, 1],
      ],
      3,
    ),
    [0, 2],
  )
})
test('评分区分找齐、夹带禁用项、空题误召和完全匹配', () => {
  const result = {
    facts: memory.slice(0, 2),
    ms: 1,
    trace: [],
    tokens: 1,
    vectors: 0,
    routes: 0,
    followups: 0,
  }
  const row = score(cases[0], result)
  assert.equal(row.complete, true)
  assert.equal(row.exact, false)
  assert.deepEqual(row.bad, ['d1'])
  const stats = summary([row, score(cases[29], result)])
  assert.equal(stats.n, 1)
  assert.equal(stats.falseHits, 1)
  assert.equal(stats.precision, 0.25)
})
