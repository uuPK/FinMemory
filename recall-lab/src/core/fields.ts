import { unique, type Context, type Fact } from './types.ts'

// A small query vocabulary shared by the structured methods, never by BM25 or BGE.
export const rules: [string, RegExp][] = [
  ['basis', /可安排资金|可用余额/],
  ['reserve', /首付|购房预留/],
  ['emergency', /应急|救急/],
  ['deposit', /存款|储蓄/],
  ['city', /城市|在哪|哪里/],
  ['horizon', /期限|几年|多久/],
  ['risk', /风险|波动/],
  ['language', /周报|语言/],
  ['runtime', /项目|环境|版本/],
  ['paid', /到账/],
  ['received', /受理|赎回/],
  ['format', /格式|习惯.*形式/],
  ['tests', /验证|导入|测试/],
  ['todo', /待办|还差|收尾/],
  ['requirement', /交付/],
  ['home', /买房|购房|置业/],
  ['retire', /养老|退休/],
]
export function fields(text: string) {
  return rules
    .filter(([, regex]) => regex.test(text))
    .map(([field]) => field)
    .filter(
      (f) =>
        !(f === 'home' && /预留|期限|在哪|城市/.test(text)) && !(f === 'retire' && /风险/.test(text)),
    )
}
export function findFields(c: Context, keys: string[], multi = true): Fact[] {
  const tagPatterns: Record<string, RegExp> = {
    risk: /养老|闲钱|教育/g,
    language: /内部|客户|合作方/g,
    received: /\b[A-Z]\d{2}\b/gi,
    paid: /\b[A-Z]\d{2}\b/gi,
  }
  return unique(
    keys.flatMap((f) => {
      // A missing tag must stay empty, never broaden to another audience or account.
      const allowed = tagPatterns[f] ? (c.text.match(tagPatterns[f]) ?? []) : []
      if (!allowed.length) return c.lookup(f, undefined, multi ? undefined : c.windows[0])
      return (multi ? allowed : allowed.slice(0, 1)).flatMap((t) =>
        c.lookup(f, t.toUpperCase(), multi ? undefined : c.windows[0]),
      )
    }),
  )
}
