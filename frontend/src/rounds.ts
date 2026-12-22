// Últimas rondas de um analito, em qualquer programa (menu Analito, 22/12/2026).
// Só agrupa e ordena resultados já avaliados pelo servidor; não calcula nem altera decisões.
import type { Outcome, ResultRow, TreatmentDate } from './api'
import { roundKey } from './format'

export interface Round { key: string; scheme: string; label: string; rows: ResultRow[] }

export const keyOf = (scheme: string, label: string) => `${label} ${scheme}`

/** Decisão a mostrar: a decisão final, se a avaliação técnica já foi concluída. */
export const effective = (r: ResultRow): Outcome => r.final_outcome ?? r.outcome

const SEVERITY: Outcome[] = ['falha', 'avaliacao_tecnica', 'pendente_eta', 'nao_avaliavel', 'aceitavel']
/** Decisão mais grave da ronda. */
export const worst = (rows: ResultRow[]): Outcome => SEVERITY.find(o => rows.some(r => effective(r) === o)) ?? 'nao_avaliavel'

export function compareRounds(a: string, b: string): number {
  const [ya, na] = roundKey(a), [yb, nb] = roundKey(b)
  return ya - yb || na - nb
}

/** Rondas da mais recente para a mais antiga (ano/número da ronda; empate por programa). */
export function roundsOf(rows: ResultRow[]): Round[] {
  const m = new Map<string, Round>()
  for (const r of rows) {
    const key = keyOf(r.scheme_code, r.round_label)
    const g = m.get(key) ?? { key, scheme: r.scheme_code, label: r.round_label, rows: [] }
    g.rows.push(r)
    m.set(key, g)
  }
  return [...m.values()].sort((a, b) => compareRounds(b.label, a.label) || a.scheme.localeCompare(b.scheme, 'pt', { numeric: true }))
}

/** Resultado a partir do qual se abriu o menu Analito (tabela Resultados ou Visão geral). */
export interface Origin { id: number; scheme: string; round: string }

/** Quantas rondas mostrar ao abrir: 3, ou as necessárias para incluir a ronda de origem (0 = todas). */
export function initialLast(rounds: Round[], origin: Origin | null | undefined): number {
  const at = origin ? rounds.findIndex(g => g.key === keyOf(origin.scheme, origin.round)) : -1
  return [3, 5].find(n => at < n) ?? 0
}

/** Unidades distintas quando a unidade MUDA de ronda para ronda; [] se não muda. */
export function changedUnits(rounds: Round[]): string[] {
  const sets = rounds.map(g => [...new Set(g.rows.map(r => r.unit).filter((u): u is string => !!u))].sort((a, b) => a.localeCompare(b)))
    .filter(s => s.length > 0)
  if (new Set(sets.map(s => s.join('|').toLowerCase())).size < 2) return []
  return [...new Map(sets.flat().map(u => [u.toLowerCase(), u])).values()]
}

/** Rondas do programa mais recente do analito, posteriores à última ronda em que ele aparece. */
export function newerWithout(rounds: Round[], dates: TreatmentDate[]): string[] {
  if (rounds.length === 0) return []
  const last = rounds[0]
  return dates.filter(d => d.scheme_code === last.scheme && d.results > 0 && compareRounds(d.round_label, last.label) > 0)
    .map(d => d.round_label).sort(compareRounds)
}

/** Período do comprovativo (data de tratamento) que cobre as rondas mostradas. */
export interface ProofScope {
  desde: string; ate: string; programas: string[]
  /** Rondas mostradas sem data de tratamento: não entram no comprovativo. */
  semData: string[]
  /** Rondas não mostradas que caem no mesmo período e por isso também entram. */
  extra: string[]
}
export function proofScope(shown: Round[], all: Round[], dates: TreatmentDate[]): ProofScope | null {
  const at = new Map(dates.map(d => [keyOf(d.scheme_code, d.round_label), d.treated_on]))
  const days = shown.map(g => at.get(g.key)).filter((d): d is string => !!d).sort()
  if (days.length === 0) return null
  const desde = days[0], ate = days[days.length - 1]
  const programas = [...new Set(shown.map(g => g.scheme))].sort()
  const keys = new Set(shown.map(g => g.key))
  return {
    desde, ate, programas,
    semData: shown.filter(g => !at.get(g.key)).map(g => `${g.scheme} ${g.label}`),
    extra: all.filter(g => {
      const d = at.get(g.key)
      return !keys.has(g.key) && programas.includes(g.scheme) && !!d && d >= desde && d <= ate
    }).map(g => `${g.scheme} ${g.label}`),
  }
}
