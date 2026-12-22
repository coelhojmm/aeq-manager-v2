// Pesquisa de analitos por nome, sigla, nome do organizador ou código Edeia.
import type { SearchAnalyte, SearchIndex } from './api'

/** Minúsculas, sem acentos nem pontuação: «Lp(a)» → «lp a». */
export const norm = (s: string) =>
  s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()

/** Todas as palavras têm de existir; com 1–2 letras, só no início de uma palavra. */
function matches(haystack: string, code: string, q: string): boolean {
  const h = ` ${haystack}`
  return code.toLowerCase().startsWith(q) || q.split(' ').every(w => h.includes(w.length < 3 ? ` ${w}` : w))
}
/** Código exacto, início do nome, início de palavra, resto. */
function rank(name: string, haystack: string, code: string, q: string): number {
  if (code.toLowerCase() === q) return 0
  if (norm(name).startsWith(q)) return 1
  return ` ${haystack}`.includes(` ${q}`) ? 2 : 3
}

function find<T extends { name: string; code: string | number }>(list: T[], text: (x: T) => string, q: string): T[] {
  return list.map(x => ({ x, h: norm(text(x)), c: String(x.code) }))
    .filter(e => matches(e.h, e.c, q))
    .sort((a, b) => rank(a.x.name, a.h, a.c, q) - rank(b.x.name, b.h, b.c, q) || a.x.name.localeCompare(b.x.name, 'pt'))
    .map(e => e.x)
}

export function searchAnalytes(index: SearchIndex, text: string): { hits: SearchAnalyte[]; enrolled: SearchIndex['sem_resultados'] } {
  const q = norm(text)
  if (!q) return { hits: index.com_resultados, enrolled: [] }
  return {
    hits: find(index.com_resultados, a => [a.name, a.sigla ?? '', ...a.nomes_organizador].join(' '), q),
    enrolled: find(index.sem_resultados, a => a.name, q).slice(0, 5),
  }
}
