import type { Method } from '../core/types.ts'
export const recent: Method = {
  id: 'A0',
  name: '最近记录',
  run: (c) =>
    [...c.pool].sort((a, b) => b.known - a.known || b.start - a.start || a.id.localeCompare(b.id)),
}
