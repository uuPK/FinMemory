import type { SourceRecord } from '../src/core/types.ts'
import { owner } from './memory.ts'

// Synthetic full messages. Order-specific sessions deliberately separate
// A01 from A02. Facts without full messages retain only their quoted span.
function message(factId: string, session: string, turn: number, text: string): SourceRecord {
  return { ...owner, id: 'msg-' + factId, session, turn, text }
}
export const sourceRecords = [
  message('o1', 'order-A01', 1, '订单 A01 的赎回申请已受理。受理回执编号 S-702。'),
  message('o2', 'order-A02', 1, '订单 A02 的赎回申请已受理。受理回执编号 S-705。'),
  message('o3', 'order-A02', 2, '订单 A02 的赎回资金已到账。到账凭证编号 P-803。'),
  message('p3', 'import', 1, '导入功能需要兼容旧格式。旧版文件也要能读，交付附命令。'),
  message('p4', 'import', 2, '本轮只验证导入模块。执行 pytest tests/import，六项通过。'),
  message('p5', 'import', 3, '导入模块已经验证。全量还没跑，下一步补上。'),
]
