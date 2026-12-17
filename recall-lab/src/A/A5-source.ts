import type { Method } from '../core/types.ts'
export const source: Method = {
  id: 'A5',
  name: '原文与回执索引',
  run(c) {
    const hits = c.searchSource(c.text)
    for (const f of hits) c.trace.push('来源 ' + f.id + ' → ' + c.sourceFor(f)!.source.id)
    return hits
  },
}
