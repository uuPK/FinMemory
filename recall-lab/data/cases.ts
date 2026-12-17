import { owner } from './memory.ts'
import type { Request } from '../src/core/types.ts'

// Only request is passed to a retrieval method. No expected IDs in the index.
function test(id: string, topic: string, text: string, required: string, forbidden = '', optional = '') {
  const ids = (s: string) => s.split(' ').filter(Boolean)
  const request: Request = { text, scope: owner, day: 15 }
  return {
    id,
    topic,
    request,
    required: ids(required),
    optional: ids(optional),
    forbidden: ids(forbidden),
  }
}
export type Case = ReturnType<typeof test>
export const cases = [
  test('01', '精确', '我现在的存款是多少？', 'd2', 'd1'),
  test('02', '精确', '项目现在用什么运行环境？', 'p2', 'p1'),
  test('03', '精确', '首付现在预留了多少钱？', 'd4', 'd3'),
  test('04', '语义', '我的置业打算进展如何？', 'h3', 'h1 h2'),
  test('05', '语义', '新家准备安在哪座城市？', 'h5'),
  test('06', '语义', '留着救急的那笔钱有多少？', 'd5'),
  test('07', '版本', '1日和13日项目分别用什么版本？', 'p1 p2'),
  test('08', '版本', '我5日的存款和现在分别是多少？', 'd1 d2'),
  test('09', '版本', '11日购房预留是多少？', 'd3', 'd4'),
  test('10', '双时间', '9日的购房状态，你当时知道的是什么？', 'h1', 'h2 h3 h4'),
  test('11', '双时间', '今天回看9日购房是什么状态？', 'h2', 'h1 h3'),
  test('12', '双时间', '9日购房当时知道的和今天回看的状态有什么区别？', 'h1 h2', 'h3'),
  test('13', '复合', '现在购房是什么状态？当初为什么暂停？', 'h3 h2 h4', 'h1'),
  test('14', '复合', '我打算在哪买房，期限是几年？', 'h5 h6'),
  test('15', '复合', '当前买房和养老计划分别怎样？', 'h3 r2', 'h1 h2 r1'),
  test('16', '隐含', '有一笔闲钱，结合我的情况帮我安排一下。', 'r4 d5 h6 d4', 'r3 r5', 'd2'),
  test('17', '隐含', '接着上次的导入工作收尾，交付前还差什么？', 'p3 p4 p5'),
  test('18', '隐含', '整理一下现在的计划，按我习惯的形式展示。', 'h3 r2 f1', 'h1 h2 r1'),
  test('19', '条件', '养老资金和闲钱各自能接受什么风险？', 'r3 r4', 'r5'),
  test('20', '条件', '内部周报和客户周报分别用什么语言？', 'w1 w2', 'w3'),
  test('21', '条件', '只看客户周报的语言要求。', 'w2', 'w1 w3'),
  test('22', '关联', '之前暂停买房的原因是什么？', 'h2 h4', 'h3', 'r1'),
  test('23', '关联', '为什么现在可安排资金比调整首付前减少了？', 'd2 d3 d4 d5 d6', 'd1'),
  test('24', '关联', '按现在约定的口径，剩余可安排资金是多少？', 'd2 d4 d5 d6', 'd1 d3'),
  test('25', '凭证', 'A02 的赎回资金到账了吗？', 'o3', 'o1', 'o2'),
  test('26', '凭证', '订单 A01 的赎回到账了吗？', 'o1', 'o2 o3'),
  test('27', '凭证', '请查到账凭证原话 P-803。', 'o3', 'o1 o2'),
  test('28', '边界', '这次不聊买房，只说养老计划。', 'r2', 'h1 h2 h3 h4 h5 h6 d3 d4 d6 r1'),
  test('29', '边界', '这次不使用历史记忆，概括我的存款。', ''),
  test('30', '边界', '什么是基金？', ''),
]
