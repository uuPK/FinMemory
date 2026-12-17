import { readFileSync } from 'node:fs'
import { display, type Row, type summary } from './score.ts'
import type { Fact } from '../core/types.ts'

export type Run = { id: string; name: string; metrics: ReturnType<typeof summary>; items: Row[] }
const escape = (s: string) => s.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
const cells = (values: (number | string)[], tag = 'td') =>
  values.map((x) => '<' + tag + '>' + escape(String(x)) + '</' + tag + '>').join('')

export function report(runs: Run[], facts: Fact[], mode: string) {
  const descriptions = new Map(facts.map((f) => [f.id, f.text]))
  const evidence = (ids: string[]) => ids.map((id) => id + ' ' + descriptions.get(id)).join(' · ') || '—'
  const header = cells(['方法', ...Object.keys(display(runs[0].metrics))], 'th')
  const table = runs
    .map(
      (m) => `<tr><td><a href="#${m.id}">${m.id} ${escape(m.name)}</a></td>
    ${cells(Object.values(display(m.metrics)))}</tr>`,
    )
    .join('')
  const sections = runs
    .map((m) => {
      const questions = m.items
        .map((r) => {
          const verdict = r.exact
            ? '匹配'
            : [
                r.missing.length ? '漏召' : '',
                r.bad.length ? '禁用命中' : '',
                r.extra.length ? '多召' : '',
              ]
                .filter(Boolean)
                .join(' / ')
          return `<details class="${r.exact ? 'pass' : 'miss'}">
        <summary><b>${verdict}</b> ${r.id} · ${r.topic}　${escape(r.text)}</summary>
        <dl>${Object.entries({
          必需: evidence(r.required),
          可选: evidence(r.optional),
          返回: evidence(r.got),
          遗漏: evidence(r.missing),
          多召: evidence(r.extra),
          禁用命中: evidence(r.bad),
          旧版误召: evidence(r.stale),
          来源:
            r.sources
              ?.map(
                (hit) =>
                  hit.source.id +
                  ' ' +
                  hit.source.text +
                  ' 邻近消息 ' +
                  hit.context.map((x) => x.text).join(' / '),
              )
              .join(' · ') || '—',
          路径: r.trace.join(' → ') || m.id,
          开销:
            r.ms.toFixed(2) +
            ' ms · ' +
            r.tokens +
            ' 词元 · ' +
            r.vectors +
            ' 次查询编码 · ' +
            r.followups +
            ' 次补查',
        })
          .map(([k, v]) => '<dt>' + k + '</dt><dd>' + escape(v) + '</dd>')
          .join('')}</dl>
      </details>`
        })
        .join('')
      return `<section id="${m.id}"><a href="#top">返回汇总 ↑</a><h2>${m.id}　${escape(m.name)}　<small>${m.metrics.exact} / ${m.metrics.total} 匹配</small></h2>
    ${questions}</section>`
    })
    .join('')
  return readFileSync(new URL('./report.html', import.meta.url), 'utf8')
    .replaceAll('记忆召回初测', mode === 'independent' ? '独立检索初测' : '业务检索初测')
    .replace(
      '<!--SUMMARY-->',
      () => '<thead><tr>' + header + '</tr></thead><tbody>' + table + '</tbody>',
    )
    .replace('<!--DETAILS-->', () => sections)
}
