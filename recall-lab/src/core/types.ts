export type Scope = { tenant: string; user: string; project: string }
export type Fact = Scope & {
  id: string
  field: string
  tag: string
  text: string
  quote: string
  start: number
  known: number
  links: string[]
  deleted: boolean
  amountYuan?: number
  sourceId?: string
  eventId?: string
  relations?: Relation[]
}
export type Relation = {
  to: string
  kind: 'cause' | 'previous' | 'dependency' | 'receipt' | 'related'
  weight?: number
}
export type SourceRecord = Scope & { id: string; session: string; turn: number; text: string }
export type SourceHit = { factId: string; source: SourceRecord; context: SourceRecord[] }
export type Range = { min?: number; max?: number; minOpen?: boolean; maxOpen?: boolean }
export type Window = { at: number; known: number }
export type Vector = number[]
export type Request = {
  text: string
  scope: Scope
  day: number
  mode?: 'independent' | 'business'
  allowMemory?: boolean
  excludeFields?: string[]
  includeContext?: boolean
  hops?: 0 | 1 | 2 | 3
}
export type Context = Request & {
  pool: Fact[]
  windows: Window[]
  // Each call stays within the original request's authorized pool.
  lookup: (field: string, tag?: string, window?: Window, range?: Range) => Fact[]
  searchSource: (text: string) => Fact[]
  sourceFor: (fact: Fact) => SourceHit | undefined
  lexical: (text: string, visible: Fact[]) => Fact[]
  embed: (text: string) => Promise<Vector>
  document: (fact: Fact) => Vector
  trace: string[]
  counters: { vectors: number; routes: number; followups: number }
}
export type Method = {
  id: string
  name: string
  prepare?: (embed: Context['embed']) => Promise<void>
  run: (ctx: Context) => Fact[] | Promise<Fact[]>
}
export const budget = 5
export const channelLimit = 12
export const unique = (rows: Fact[]) => [...new Map(rows.map((f) => [f.id, f])).values()]
export const describe = (f: Fact) => [f.tag, f.text, f.quote].filter(Boolean).join(' ')
export const dot = (a: Vector, b: Vector) => a.reduce((sum, v, i) => sum + v * b[i], 0)
