import { unique, type Method } from '../core/types.ts'
import { findFields } from '../core/fields.ts'
import { plan } from './B1-plan.ts'

// PGR-inspired task requirements. Predicted needs are queries only.
export function needs(text: string) {
  if (/闲钱|资产规划|资金规划/.test(text) && /安排|规划|配置/.test(text))
    return ['risk', 'emergency', 'horizon', 'reserve']
  if (/收尾|继续开发|接着上次/.test(text)) return ['requirement', 'tests', 'todo']
  if (/整理.*计划|当前安排|现在的安排/.test(text)) return ['home', 'retire', 'format']
  return []
}
export const prospection: Method = {
  id: 'B2',
  name: '潜在需求扩展',
  async run(c) {
    const initial = await plan.run(c)
    const keys = needs(c.text)
    if (keys.length) c.trace.push('扩展 ' + keys.join(','))
    return unique([...initial, ...findFields(c, keys)])
  },
}
