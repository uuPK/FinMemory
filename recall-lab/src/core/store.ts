import { DatabaseSync } from 'node:sqlite'
import { blocked, policy } from './policy.ts'
import { unique, type Fact, type Request, type Window, type Range } from './types.ts'

export function windowsFor({ text, day }: Request): Window[] {
  if (!Number.isInteger(day) || day < 1 || day > 31) return []
  const dates = [...text.matchAll(/(?<![a-zA-Z\d-])(\d+)\s*[日号]/g)].map((m) => Number(m[1]))
  if (dates.some((d) => d < 1 || d > day)) return []
  if (!dates.length || /(?:现在|当前|今天|目前)(?!回看|回顾)/.test(text)) dates.push(day)
  return [...new Set(dates)].flatMap((at) => {
    const then = { at, known: at },
      now = { at, known: day }
    if (/当时.*知|那天.*知/.test(text)) return /回看|回顾/.test(text) ? [then, now] : [then]
    return [now]
  })
}

export function createStore(rows: Fact[]) {
  const db = new DatabaseSync(':memory:')
  const byId = new Map(rows.map((f) => [f.id, f]))
  db.exec('CREATE TABLE facts(id TEXT PRIMARY KEY, tenant,user,project,field,tag,start,known,amount)')
  const insert = db.prepare('INSERT INTO facts VALUES(?,?,?,?,?,?,?,?,?)')
  for (const f of rows) {
    if (f.deleted) continue
    insert.run(f.id, f.tenant, f.user, f.project, f.field, f.tag, f.start, f.known, f.amountYuan ?? null)
  }
  if (byId.size !== rows.length) throw Error('证据编号必须唯一')
  db.exec(
    'CREATE INDEX scope_time ON facts(tenant,user,project,field,tag,start,known); PRAGMA query_only=ON',
  )
  // Apply value bounds AFTER version selection. An old balance must never replace
  // a current balance just because only the old one falls inside the interval.
  const read = db.prepare(`
    WITH ranked AS (
      SELECT id,amount,ROW_NUMBER() OVER (
        PARTITION BY field,tag ORDER BY start DESC,known DESC,rowid DESC
      ) AS n FROM facts
      WHERE tenant=? AND user=? AND project=? AND start<=? AND known<=?
        AND (? IS NULL OR field=?) AND (? IS NULL OR tag=?)
    ) SELECT id FROM ranked WHERE n<=?
      AND (? IS NULL OR amount>? OR (amount=? AND ?=0))
      AND (? IS NULL OR amount<? OR (amount=? AND ?=0))
    ORDER BY n,id
  `)
  function view(request: Request) {
    const { scope: s, text, mode = 'business', day } = request
    const windows = blocked(request) ? [] : windowsFor(request)
    const allowed = policy(request)
    function select(w: Window, field?: string, tag?: string, n = 1, range: Range = {}) {
      const { min = null, max = null, minOpen = false, maxOpen = false } = range
      return read
        .all(
          s.tenant,
          s.user,
          s.project,
          w.at,
          w.known,
          field ?? null,
          field ?? null,
          tag ?? null,
          tag ?? null,
          n,
          min,
          min,
          min,
          +minOpen,
          max,
          max,
          max,
          +maxOpen,
        )
        .map((r) => byId.get(String(r.id))!)
        .filter(allowed)
    }
    function snapshot(w: Window) {
      const result = select(w)
      if (/暂停|原因|为什么/.test(text) && /买房|购房|置业/.test(text)) {
        const pause = select(w, 'home', undefined, rows.length).find((f) => f.text.includes('暂停'))
        if (pause) result.push(pause)
      }
      if (/调整.*前|减少|增加|变更前/.test(text)) result.push(...select(w, 'reserve', undefined, 2))
      return result
    }
    // Independent retrieval sees all authorized versions up to the knowledge
    // cutoff. A1 can still perform its own explicit snapshot queries.
    const pool = !windows.length
      ? []
      : mode === 'independent'
        ? select(
            { at: day, known: Math.max(...windows.map((w) => w.known)) },
            undefined,
            undefined,
            rows.length,
          )
        : unique(windows.flatMap(snapshot))
    function lookup(field: string, tag?: string, window?: Window, range?: Range) {
      const active = windows.filter((w) => !window || (w.at === window.at && w.known === window.known))
      return unique(active.flatMap((w) => select(w, field, tag, 1, range)))
    }
    return { pool, windows, lookup }
  }
  return { view, close: () => db.close() }
}
