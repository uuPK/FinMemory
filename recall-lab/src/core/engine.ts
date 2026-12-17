import { budget, unique, type Context, type Fact, type Method, type Request } from './types.ts'
import { buildBm25 } from '../A/A2-bm25.ts'
import { buildArchive } from './archive.ts'
import type { SourceRecord, SourceHit } from './types.ts'
import { createStore } from './store.ts'
import { loadBge, tokenize } from './bge.ts'

export async function engine(rows: Fact[], records: SourceRecord[] = []) {
  const archive = buildArchive(rows, records)
  const lexical = buildBm25(rows)
  const store = createStore(rows)
  const bge = await loadBge()
  await bge.index(rows)
  const prepared = new Set<Method['prepare']>()
  async function retrieve(method: Method, request: Request) {
    if (method.prepare && !prepared.has(method.prepare)) {
      await method.prepare(bge.query)
      prepared.add(method.prepare)
    }
    const start = performance.now()
    const view = store.view(request)
    const counters = { vectors: 0, routes: 0, followups: 0 }
    const trace: string[] = [request.mode === 'independent' ? '独立检索' : '业务检索']
    // Cache only within this method and request. Document encoding is offline.
    const cache = new Map<string, Promise<number[]>>()
    const context: Context = {
      ...request,
      ...view,
      ...archive(view.pool, request.includeContext ?? /上下文|前后文/.test(request.text)),
      lexical,
      counters,
      trace,
      document: bge.document,
      embed(text) {
        if (!cache.has(text)) {
          counters.vectors++
          cache.set(text, bge.query(text))
        }
        return cache.get(text)!
      },
    }
    const raw = view.pool.length ? await method.run(context) : []
    if (!view.pool.length) trace.push('没有可读候选')
    if (raw.some((r) => !view.pool.includes(r))) throw Error(method.id + ' 返回了授权快照之外的证据')
    const facts = unique(raw).slice(0, budget)
    const sources: SourceHit[] =
      method.id === 'A5' || method.id === 'A7' ? facts.flatMap((f) => context.sourceFor(f) ?? []) : []
    const ms = performance.now() - start
    const tokens = facts.reduce((n, f) => {
      const hit = sources.find((h) => h.factId === f.id)
      const text = hit ? [hit.source, ...hit.context].map((x) => x.text).join(' ') : f.quote
      return n + tokenize(f.text + ' ' + text).length
    }, 0)
    return { facts, sources, trace, ms, tokens, ...counters }
  }
  return {
    retrieve,
    async close() {
      store.close()
      await bge.close()
    },
  }
}
type Retrieval = Awaited<ReturnType<Awaited<ReturnType<typeof engine>>['retrieve']>>
export type Result = Omit<Retrieval, 'sources'> & { sources?: SourceHit[] }
