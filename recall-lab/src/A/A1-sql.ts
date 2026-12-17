import { fields } from '../core/fields.ts'
import { windowsFor } from '../core/store.ts'
import { orderNumbers } from '../core/policy.ts'
import { unique, type Fact, type Method, type Range } from '../core/types.ts'

function yuan(value: string, unit: string) {
  return Number(value) * (unit.startsWith('万') ? 10000 : 1)
}
export function amountRange(text: string): Range | undefined {
  const pair = text.match(
    /(\d+(?:\.\d+)?)\s*(万元?|元)?\s*(?:到|至|~|—|-)\s*(\d+(?:\.\d+)?)\s*(万元?|元)/,
  )
  if (pair) return { min: yuan(pair[1], pair[2] || pair[4]), max: yuan(pair[3], pair[4]) }
  const bounds: Range = {}
  for (const [, op, n, unit] of text.matchAll(
    /(不低于|不超过|不少于|不高于|大于等于|小于等于|大于|小于|低于|高于|至少|至多|超过|>=|<=|>|<|等于)\s*(\d+(?:\.\d+)?)\s*(万元?|元)/g,
  )) {
    const value = yuan(n, unit)
    if (op === '等于') return { min: value, max: value }
    if (/^(不低于|不少于|大于等于|大于|高于|至少|超过|>=|>)$/.test(op)) {
      bounds.min = value
      bounds.minOpen = /^(大于|高于|超过|>)$/.test(op)
    } else {
      bounds.max = value
      bounds.maxOpen = /^(小于|低于|<)$/.test(op)
    }
  }
  return Object.keys(bounds).length ? bounds : undefined
}

function tags(field: string, text: string) {
  if (field === 'language') return text.match(/内部|客户|合作方/g) ?? []
  if (field === 'risk') return text.match(/养老|闲钱|教育/g) ?? []
  if (field === 'received' || field === 'paid') return orderNumbers(text)
  return []
}

export const sql: Method = {
  id: 'A1',
  name: '时态 SQL',
  run(c) {
    const results: Fact[] = []
    // Keep "1日的存款和13日的项目版本" paired. Shared selectors such as
    // "1日和13日的版本" and "客户和内部周报" form a single clause.
    const parts = c.text.split(/和|以及|[，,；;？?]/).filter(Boolean)
    const separate =
      parts.length > 1 &&
      parts.every((p) => fields(p).length && (/\d+\s*[日号]|现在|目前|当前/.test(p) || amountRange(p)))
    for (const clause of separate ? parts : [c.text]) {
      const range = amountRange(clause)
      const keys = fields(clause)
      // A historical cause is not the current state. A4 follows the event edge.
      if (
        keys.includes('home') &&
        /暂停/.test(clause) &&
        /为什么|原因|为啥/.test(clause) &&
        !/现在|当前|目前/.test(clause)
      )
        keys.splice(keys.indexOf('home'), 1)
      if (range && !keys.length) keys.push('deposit', 'reserve', 'emergency')
      const windows = separate ? windowsFor({ ...c, text: clause }) : c.windows
      for (const key of keys) {
        const labels = tags(key, clause)
        for (const tag of labels.length ? labels : [undefined])
          for (const w of windows) {
            const rows = c.lookup(key, tag, w, range)
            c.trace.push(
              [key, tag, w.at + '/' + w.known, '→', rows.map((x) => x.id).join(',') || '空']
                .filter(Boolean)
                .join(' '),
            )
            results.push(...rows)
          }
      }
    }
    return unique(results)
  },
}
