import { mkdirSync, writeFileSync } from 'node:fs'
import { sourceRecords } from '../data/sources.ts'
import { memory } from '../data/memory.ts'
import { cases } from '../data/cases.ts'
import { engine } from './core/engine.ts'
import { display, score, summary, type Row } from './eval/score.ts'
import { report, type Run } from './eval/report.ts'
import { methods } from './methods.ts'
const args = process.argv.slice(2)
const mode = args.includes('--independent') ? 'independent' : 'business'
const [filter = '', caseId] = args.filter((arg) => arg !== '--independent')
if (mode === 'independent' && !/^A[0-7]?$/.test(filter))
  throw Error('独立模式仅用于 A 组，示例 npm run A -- --independent')
const selected = methods.filter((m) => m.id === filter || m.id[0] === filter || !filter)
const tests = cases.filter((t) => !caseId || t.id === caseId.padStart(2, '0'))
if (!selected.length || !tests.length) throw Error('用法 npm run bench -- [组名或方法编号] [题号]')
const lab = await engine(memory, sourceRecords)
try {
  const results: Run[] = []
  for (const m of selected) {
    const items: Row[] = []
    for (const t of tests) items.push(score(t, await lab.retrieve(m, { ...t.request, mode })))
    results.push({ id: m.id, name: m.name, metrics: summary(items), items })
  }
  console.table(results.map((m) => ({ 方法: m.id + ' ' + m.name, ...display(m.metrics) })))
  if (caseId || selected.length === 1) {
    for (const m of results)
      for (const r of m.items)
        console.log(
          m.id,
          r.id,
          r.text,
          '需要',
          r.required,
          '返回',
          r.got,
          '遗漏',
          r.missing,
          '禁用',
          r.bad,
          '路径',
          r.trace,
          ...(r.sources?.length ? ['来源', JSON.stringify(r.sources)] : []),
        )
  }
  if (!caseId) {
    mkdirSync('results', { recursive: true })
    function save(key: string, subset: typeof results) {
      const path = 'results/' + key + (mode === 'independent' ? '-independent' : '')
      writeFileSync(path + '.json', JSON.stringify(subset, null, 2) + '\n')
      writeFileSync(path + '.html', report(subset, memory, mode))
      console.log('结果已写入 ' + path + '.html 和 ' + path + '.json')
    }
    save(filter || 'all', results)
    if (!filter)
      for (const group of ['A', 'B', 'C'])
        save(
          group,
          results.filter((m) => m.id.startsWith(group)),
        )
  }
} finally {
  await lab.close()
}
