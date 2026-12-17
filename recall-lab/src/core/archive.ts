import type { Fact, SourceRecord, SourceHit } from './types.ts'
import { receiptNumbers } from './policy.ts'
import { rank } from './rank.ts'

function grams(text: string) {
  const tokens = new Set<string>()
  for (const word of text.toLowerCase().match(/\p{Script=Han}+|[a-z0-9]+/gu) ?? []) {
    if (/^[a-z0-9]/.test(word)) tokens.add(word)
    else for (let i = 1; i < word.length; i++) tokens.add(word.slice(i - 1, i + 1))
  }
  return tokens
}
// One message can back multiple facts. Suppress its full text if some
// references are not readable. Do not join messages across sessions.
export function buildArchive(rows: Fact[], records: SourceRecord[]) {
  const byId = new Map(records.map((r) => [r.id, r]))
  if (byId.size !== records.length) throw Error('原始消息 ID 重复')
  const sources = new Map<Fact, SourceRecord>()
  const refs = new Map<SourceRecord, Fact[]>()
  const index = new Map<string, Set<Fact>>()
  for (const f of rows) {
    const raw = f.sourceId
      ? byId.get(f.sourceId)
      : (byId.get('msg-' + f.id) ?? {
          id: 'quote-' + f.id,
          tenant: f.tenant,
          user: f.user,
          project: f.project,
          session: 'single-' + f.id,
          turn: 0,
          text: f.quote,
        })
    if (!raw) continue
    if (raw.tenant !== f.tenant || raw.user !== f.user || raw.project !== f.project)
      throw Error('来源作用域不一致 ' + f.id)
    refs.set(raw, [...(refs.get(raw) ?? []), f])
    if (f.deleted) continue
    sources.set(f, raw)
    for (const token of [...grams(raw.text), ...receiptNumbers(raw.text), raw.id.toUpperCase()]) {
      if (!index.has(token)) index.set(token, new Set())
      index.get(token)!.add(f)
    }
  }
  return (pool: Fact[], withContext = false) => {
    const allowed = new Set(pool)
    const readable = (r: SourceRecord) => refs.get(r)!.every((f) => allowed.has(f))
    function sourceFor(f: Fact): SourceHit | undefined {
      const source = sources.get(f)
      if (!allowed.has(f) || !source || !readable(source)) return
      const context = withContext
        ? [...refs.keys()]
            .filter(
              (r) =>
                r !== source &&
                r.session === source.session &&
                r.tenant === source.tenant &&
                r.user === source.user &&
                r.project === source.project &&
                Math.abs(r.turn - source.turn) === 1 &&
                readable(r),
            )
            .sort((a, b) => a.turn - b.turn)
        : []
      return { factId: f.id, source, context }
    }
    function searchSource(text: string) {
      const ids = receiptNumbers(text)
      const quoted = text.match(/[「“"]([^」”"]+)[」”"]/)?.[1]
      const direct = text
        .match(/(?:来源|消息|原文)\s*(?:ID|编号)\s*[:：]?\s*([a-z0-9_.-]+)/i)?.[1]
        ?.toUpperCase()
      const exact = direct ? [direct] : ids
      const tokens = exact.length ? exact : grams(quoted ?? text)
      const scores = new Map<Fact, number>()
      for (const t of tokens)
        for (const f of index.get(t) ?? []) {
          const raw = sources.get(f)!
          if (!allowed.has(f) || !readable(raw)) continue
          if (direct && raw.id.toUpperCase() !== direct) continue
          if (!direct && ids.length && !receiptNumbers(raw.text).includes(t)) continue
          if (quoted && !raw.text.includes(quoted)) continue
          scores.set(f, (scores.get(f) ?? 0) + 1)
        }
      return rank([...scores.keys()], (f) => scores.get(f)!)
    }
    return { sourceFor, searchSource }
  }
}
