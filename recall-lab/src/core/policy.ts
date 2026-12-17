import type { Fact, Request } from './types.ts'

// Both modes enforce the caller's access scope, explicit opt-outs and order isolation.
export function blocked({ text, allowMemory }: Request) {
  const s = text.replace(/\s+/g, '')
  return (
    allowMemory === false ||
    !s ||
    /忘掉|忘记|不要个性化|禁用记忆/.test(s) ||
    /(?:请勿|别|不要|禁止|不再|不用|不)(?:去|再)?(?:调用|使用|用|参考|依赖|查阅|读取|查|访问|结合|根据)?(?:我的?|任何|所有|已有的?|之前的?|过去的?|历史的?|个人的?|长期的?|以前的?|以往的?)*(?:记忆|对话|聊天记录|历史记录|历史信息)/.test(
      s,
    )
  )
}
export const receiptNumbers = (text: string): string[] =>
  text.toUpperCase().match(/\b[A-Z]+-\d+[A-Z0-9]*(?:-[A-Z0-9]+)*\b/g) ?? []
export const orderNumbers = (text: string): string[] =>
  text.toUpperCase().match(/\b[A-Z]+\d{2,}\b/g) ?? []

const topics: [RegExp, string[]][] = [
  [/买房|购房|置业|首付/, ['home', 'cause', 'reserve', 'basis', 'city', 'horizon']],
  [/养老|退休/, ['retire', 'cause']],
  [/存款|储蓄/, ['deposit', 'basis']],
  [/周报/, ['language']],
  [/项目|代码/, ['runtime', 'tests', 'todo', 'requirement']],
]
export function policy(request: Request) {
  const { text, mode } = request
  const excluded = new Set(request.excludeFields)
  const skipped =
    text.match(
      /(?:不聊|不谈|不要参考|别参考|不参考|不要提|别提|别用|不使用|排除|忽略|不考虑)(?:(?!只聊|只说|仅聊|仅说)[^，。！？,；;、]){0,12}/g,
    ) ?? []
  for (const clause of skipped)
    for (const [pattern, keys] of topics) {
      if (pattern.test(clause)) for (const field of keys) excluded.add(field)
    }
  const orders = orderNumbers(text)
  const audiences: string[] = text.match(/内部|客户|合作方/g) ?? []
  const uses: string[] = text.match(/养老|闲钱|教育/g) ?? []
  return (f: Fact) => {
    if (excluded.has(f.field) || (f.tag && skipped.some((x) => x.includes(f.tag)))) return false
    if (orders.length && ['paid', 'received'].includes(f.field) && !orders.includes(f.tag)) return false
    if (mode === 'independent') return true
    if (
      f.field === 'home' &&
      /暂停/.test(text) &&
      /为什么|原因|为啥/.test(text) &&
      !/现在|目前|当前/.test(text) &&
      !f.text.includes('暂停')
    )
      return false
    if (f.field === 'language' && audiences.length && !audiences.includes(f.tag)) return false
    if (f.field === 'risk' && uses.length && !uses.includes(f.tag)) return false
    return true
  }
}
