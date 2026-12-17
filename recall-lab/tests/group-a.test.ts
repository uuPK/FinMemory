import { before, after, test } from 'node:test'
import assert from 'node:assert/strict'
import { memory, owner } from '../data/memory.ts'
import { sourceRecords } from '../data/sources.ts'
import { modelTokens } from '../src/core/bge.ts'
import { bm25Score } from '../src/A/A2-bm25.ts'
import { buildArchive } from '../src/core/archive.ts'
import { A } from '../src/A/index.ts'
import { engine } from '../src/core/engine.ts'
import { createStore } from '../src/core/store.ts'
import { rrf } from '../src/core/rank.ts'
import type { Request } from '../src/core/types.ts'

let lab: Awaited<ReturnType<typeof engine>>
before(async () => {
  lab = await engine(memory, sourceRecords)
})
after(async () => {
  await lab?.close()
})
function query(index: number, text: string, options: Partial<Request> = {}) {
  return lab.retrieve(A[index], { text, day: 15, scope: owner, ...options })
}
async function ids(index: number, text: string, options: Partial<Request> = {}) {
  return (await query(index, text, options)).facts.map((x) => x.id)
}
test('两种模式均尊重禁用、话题排除和强制禁读', async () => {
  for (const mode of ['business', 'independent'] as const)
    for (let i = 0; i < A.length; i++) {
      for (const text of [
        '不要使用历史记忆，概括我的存款',
        '别用记忆，我的存款是多少？',
        '请勿参考之前的对话，查询存款',
        '请不要使用任何我的历史记忆，查一下存款',
      ]) {
        const r = await query(i, text, { mode })
        assert.deepEqual(r.facts, [], i + ' ' + text)
        assert.equal(r.vectors, 0)
      }
      assert.deepEqual(await ids(i, '存款', { mode, allowMemory: false }), [])
      const local = await ids(i, '不要参考购房信息，只聊养老', { mode })
      assert.ok(!local.some((id) => /^h|^d[346]|^x/.test(id)))
    }
})
test('独立模式保留旧版，业务模式按时间和受众筛选', () => {
  const db = createStore(memory)
  try {
    const request = { scope: owner, day: 15, text: '客户周报语言' }
    const visible = (mode: Request['mode']) => db.view({ ...request, mode }).pool.map((f) => f.id)
    assert.ok(visible('independent').includes('d1'))
    assert.ok(!visible('independent').some((id) => id.startsWith('x')))
    assert.ok(!visible('business').some((id) => ['w1', 'w3', 'd1'].includes(id)))
  } finally {
    db.close()
  }
})
test('A0 最近记录按获知时间排列，超过五条截断', async () => {
  const rows = (await query(0, '最近有什么记录？', { mode: 'independent' })).facts
  assert.equal(rows.length, 5)
  assert.ok(rows.every((f, i) => !i || rows[i - 1].known >= f.known))
})
test('A1 多字段、多受众、多版本、双时间分别保留', async () => {
  assert.deepEqual(await ids(1, '客户和内部周报分别用什么语言？'), ['w2', 'w1'])
  assert.deepEqual(await ids(1, '我在哪买房，期限几年？'), ['h5', 'h6'])
  assert.deepEqual(await ids(1, '1日和13日项目用什么版本？'), ['p1', 'p2'])
  assert.deepEqual(await ids(1, '9日购房当时知道的和今天回看的状态？'), ['h1', 'h2'])
  assert.deepEqual(await ids(1, '1日的存款和13日的项目版本'), ['d1', 'p2'])
})
test('A1 金额区间先选生效版本，不得退回满足范围的旧值', async () => {
  assert.deepEqual(await ids(1, '存款低于90万元'), [])
  assert.deepEqual(await ids(1, '5日的存款低于900000元'), ['d1'])
  assert.deepEqual(await ids(1, '查询金额在20万到40万元之间的资金').then((x) => x.sort()), ['d4', 'd5'])
  assert.deepEqual(await ids(1, '首付大于40万元'), [])
})
test('A2 分词与 A3 语义查询分别工作，A6 融合两个通道', async () => {
  assert.equal((await ids(2, '应急资金'))[0], 'd5')
  assert.ok((await ids(3, '想在哪座城市安家？')).includes('h5'))
  assert.equal((await query(6, '预留首付')).vectors, 1)
  const [a, b, c] = memory
  assert.deepEqual(
    rrf([
      [a, a, b],
      [c, b],
    ]),
    [b, a, c],
  )
})
test('A4 事件原因不冒用现状，按依赖补齐资金变化', async () => {
  const history = await ids(4, '之前为什么暂停购房？')
  assert.ok(history.includes('h2') && history.includes('h4') && !history.includes('h3'))
  assert.deepEqual((await ids(4, '为什么可安排资金比调整首付前减少了？')).sort(), [
    'd2',
    'd3',
    'd4',
    'd5',
    'd6',
  ])
  assert.deepEqual(await ids(4, 'A01 赎回受理了吗？'), ['o1'])
})
test('A5 精确查编号和原文，A7 无权用相似回执补位', async () => {
  for (const i of [5, 7]) {
    assert.deepEqual(await ids(i, '查回执编号 S-70'), [])
    assert.deepEqual(await ids(i, '查到账凭证 P-803'), ['o3'])
    assert.deepEqual(await ids(i, 'A01 的 P-803 凭证'), [])
  }
  assert.deepEqual(await ids(5, '回查原话「团队版用中文」'), ['w1'])
})

test('A2 BM25 单次词频与平均长度的已知值，词频饱和与长度惩罚', () => {
  const score = (tf: number, len: number) => bm25Score(tf, 1, 3, len, 4)
  assert.ok(Math.abs(score(1, 4) - Math.log(1 + 2.5 / 1.5)) < 1e-12)
  assert.ok(score(1, 4) > score(1, 8))
  assert.ok(score(2, 4) > score(1, 4) && score(2, 4) < 2 * score(1, 4))
})
test('A3 固定模型的中文、标点与截断边界', () => {
  assert.deepEqual(modelTokens('你好，'), [101, 872, 1962, 8024, 102])
  const sequence = modelTokens('中文'.repeat(300))
  assert.equal(sequence.length, 512)
  assert.equal(sequence[0], 101)
  assert.equal(sequence.at(-1), 102)
})
test('A4 去掉预填链接仍可关联事件、同单凭证和字段依赖', async () => {
  const rows = memory.map((f) => ({ ...f, links: [] as string[] }))
  const altered = await engine(rows)
  try {
    const ask = async (text: string) =>
      (await altered.retrieve(A[4], { text, day: 15, scope: owner })).facts.map((f) => f.id)
    assert.deepEqual(await ask('之前暂停购房的原因？'), ['h2', 'h4'])
    assert.deepEqual(await ask('A02 受理情况'), ['o2', 'o3'])
    assert.deepEqual((await ask('可安排资金')).sort(), ['d2', 'd4', 'd5', 'd6'])
  } finally {
    await altered.close()
  }
})
test('A4 控制传播深度、边权排序、循环和不可见关系', async () => {
  const rows = memory.map((f) => {
    if (f.id === 'd2')
      return {
        ...f,
        relations: [
          { to: 'p4', kind: 'related' as const, weight: 0.2 },
          { to: 'p3', kind: 'dependency' as const, weight: 0.8 },
          { to: 'x1', kind: 'dependency' as const },
        ],
      }
    if (f.id === 'p3') return { ...f, links: ['p2', 'd2'] }
    return f
  })
  const altered = await engine(rows)
  try {
    const ask = async (hops: 1 | 3) =>
      (await altered.retrieve(A[4], { text: '存款', day: 15, scope: owner, hops })).facts.map(
        (f) => f.id,
      )
    assert.deepEqual(await ask(1), ['d2', 'p3', 'p4'])
    assert.deepEqual(await ask(3), ['d2', 'p3', 'p2', 'p4'])
  } finally {
    await altered.close()
  }
})
test('A5 来源 ID 能还原全文，按需读取同会话的可见相邻记录', async () => {
  const hit = (await query(5, '来源 ID msg-p4')).sources[0]
  assert.equal(hit.source.id, 'msg-p4')
  assert.match(hit.source.text, /本轮只验证导入模块/)
  assert.deepEqual(hit.context, [])
  const full = (await query(5, '来源 ID msg-p4 和上下文')).sources[0]
  assert.deepEqual(
    full.context.map((s) => s.id),
    ['msg-p3', 'msg-p5'],
  )
  const rows = memory.map((f) => (f.id === 'p5' ? { ...f, deleted: true } : f))
  const visible = rows.filter((f) => !f.deleted)
  const archive = buildArchive(rows, sourceRecords)(visible, true)
  assert.deepEqual(
    archive.sourceFor(visible.find((f) => f.id === 'p4')!)?.context.map((s) => s.id),
    ['msg-p3'],
  )
  assert.deepEqual(archive.searchSource('来源 ID msg-p5'), [])
})
test('A6 与 A7 按各路原始排名做 RRF，查询编码每次仅执行一次', async () => {
  const text = '查项目运行环境'
  for (const [id, channels] of [
    [6, [2, 3]],
    [7, [1, 2, 3, 4, 5]],
  ] as const) {
    const result = await query(id, text)
    assert.equal(result.vectors, 1)
    if (id === 7)
      for (const n of channels) assert.ok(result.trace.some((line) => line.startsWith('A' + n + ' ')))
    assert.equal(result.facts[0].id, 'p2')
  }
})
