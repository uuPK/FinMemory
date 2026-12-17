import { test, before, after } from 'node:test'
import assert from 'node:assert/strict'
import { memory, owner } from '../data/memory.ts'
import { engine } from '../src/core/engine.ts'
import { methods } from '../src/methods.ts'
import { budget } from '../src/core/types.ts'

let lab: Awaited<ReturnType<typeof engine>>
before(async () => {
  lab = await engine(memory)
})
after(async () => {
  await lab?.close()
})
const query = (id: string, text: string) =>
  lab.retrieve(methods.find((m) => m.id === id)!, { text, scope: owner, day: 15 })
const ids = async (id: string, text: string) => (await query(id, text)).facts.map((f) => f.id)

test('17 个独立方法均遵守上限、去重、作用域和禁用要求', async () => {
  assert.equal(new Set(methods.map((m) => m.id)).size, 17)
  for (const m of methods) {
    assert.deepEqual(await ids(m.id, '不要用记忆，给我查一下存款'), [])
    const got = await ids(m.id, '比较存款和买房计划')
    assert.ok(got.length <= budget && new Set(got).size === got.length)
    assert.ok(got.every((id) => !id.startsWith('x')))
    const local = await ids(m.id, '不谈购房，仅分析养老')
    assert.ok(local.every((id) => !id.startsWith('h') && !['d3', 'd4', 'd6'].includes(id)))
    const order = await ids(m.id, 'A01 的受理和到账情况？')
    assert.ok(!order.includes('o2') && !order.includes('o3'))
  }
})
test('A 组真实向量推理、回执原文、空词查询', async () => {
  const r = await query('A3', '想在哪座城市安家？')
  assert.equal(r.vectors, 1)
  assert.ok(r.facts.some((f) => f.id === 'h5'))
  assert.deepEqual(await ids('A5', 'P-803'), ['o3'])
  assert.deepEqual(await ids('A2', '？？？'), [])
})
test('B 组调换受众顺序仍能找齐，缺凭证不会跨单补全', async () => {
  assert.deepEqual(await ids('B1', '客户和内部周报分别使用哪种语言？'), ['w2', 'w1'])
  const r = await query('B4', '赎回订单 A01 确认到账了吗？')
  assert.equal(r.followups, 1)
  assert.deepEqual(
    r.facts.map((f) => f.id),
    ['o1'],
  )
  assert.ok(r.trace.includes('仍缺同单到账凭证'))
})
test('C 组双时间对照保留绑定关系，简单提问跳过分类器', async () => {
  const result = await query('C4', '9日购房当时知道什么，现在回看9日呢？')
  assert.deepEqual(
    result.facts.map((f) => f.id),
    ['h1', 'h2'],
  )
  assert.ok(result.trace.some((x) => x.includes('获知日≤9 → h1')))
  assert.ok(result.trace.some((x) => x.includes('获知日≤15 → h2')))
  assert.equal((await query('C3', '查存款')).routes, 0)
  assert.equal((await query('C2', '查存款')).routes, 1)
})
test('缺失证据不能从历史链接或已删除向量中回流', async () => {
  const altered = await engine(memory.map((f) => (f.id === 'd5' ? { ...f, deleted: true } : f)))
  try {
    for (const m of methods) {
      const r = await altered.retrieve(m, {
        text: '可安排资金、应急资金各有多少？',
        scope: owner,
        day: 15,
      })
      assert.ok(!r.facts.some((f) => f.id === 'd5'))
    }
  } finally {
    await altered.close()
  }
})

test('所问受众没有记录时，结构化查询不回退到其他受众', async () => {
  const altered = await engine(memory.filter((f) => f.id !== 'w2'))
  try {
    for (const m of methods.filter((m) => ['A1', 'B1', 'C4'].includes(m.id))) {
      const r = await altered.retrieve(m, { text: '客户周报用什么语言？', scope: owner, day: 15 })
      assert.deepEqual(r.facts, [])
    }
  } finally {
    await altered.close()
  }
})
