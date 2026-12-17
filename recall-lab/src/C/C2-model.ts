import { dot, type Method, type Vector } from '../core/types.ts'
import { dispatch, type Route } from './routes.ts'

// Local nearest-prototype classifier. These are route examples, never evidence labels.
const examples: Record<Route, string[]> = {
  skip: ['什么是债券？', '如何学习股票知识？'],
  sql: [
    '查一下账户存款余额',
    '之前说的开发环境是什么？',
    '我选定了哪个购房城市？',
    '养老的最新状态如何？',
  ],
  source: ['请找出原文凭证编号', '原话怎么说的？'],
  fusion: ['之前提过的新居选址呢？', '我为突发情况备了多少钱？'],
  plan: [
    '去年和今年两次的数字分别是多少？',
    '请比较不同受众的报告要求',
    '我当时为何中止置业，后来怎样？',
    '当时与事后了解的状态有何差异？',
    '分别对比不同用途的风险承受能力',
  ],
  prospection: ['帮忙规划手头闲置的钱', '继续上回的工作，准备交付', '按偏好梳理近期安排'],
  gap: ['扣去预留款后可动用的金额还有多少？', '可安排资金为什么变化？', '核实赎回款项是否到账'],
}
let prototypes: { key: Route; vector: Vector }[] = []
export async function prepareRoutes(embed: (s: string) => Promise<Vector>) {
  const model: typeof prototypes = []
  for (const key of Object.keys(examples) as Route[])
    for (const text of examples[key]) model.push({ key, vector: await embed(text) })
  prototypes = model
}
export const model: Method = {
  id: 'C2',
  name: 'BGE 分类路由',
  prepare: prepareRoutes,
  async run(c) {
    if (!prototypes.length) throw Error('请先初始化路由分类器')
    c.counters.routes++
    const q = await c.embed(c.text)
    const best = prototypes
      .map((p) => ({ key: p.key, score: dot(p.vector, q) }))
      .sort((a, b) => b.score - a.score)[0]
    c.trace.push('原型相似度 ' + best.score.toFixed(3))
    return dispatch(c, best.key)
  },
}
