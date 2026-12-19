// Formatação para leitura (pt-PT). Trabalha sobre o texto decimal, sem passar por float:
// "5.30" → "5,30"; "-0.06" → "−0,06" (sinal de menos tipográfico).
import type { Outcome } from './api'

export function dec(value: string | null | undefined, suffix = ''): string {
  if (value === null || value === undefined || value === '') return '—'
  const s = value.replace('.', ',').replace(/^-/, '−')
  return s + suffix
}

/** Resultado como foi reportado: um valor censurado mostra o operador ("<0,5"). */
/** Alvo do grupo USADO na decisão (peer → alvo do organizador; «todos» → média de todos os
 *  métodos). O BIAS% mostrado é calculado contra este valor. Sem o campo (API antiga), usa o
 *  alvo do organizador. */
export function decisionTarget(r: { decision_target?: string | null; target_numeric: string | null }): string | null {
  return r.decision_target !== undefined ? r.decision_target : r.target_numeric
}

export function shownValue(r: { operator?: string | null; value_numeric: string | null }): string {
  const op = r.operator && r.operator !== '=' ? r.operator : ''
  return op + dec(r.value_numeric)
}

/** Valor absoluto de um decimal em texto, só para geometria de gráficos (não para decisões). */
export function absNum(value: string | null | undefined): number | null {
  if (value === null || value === undefined || value === '') return null
  const n = Number(value)
  return Number.isFinite(n) ? Math.abs(n) : null
}

export const OUTCOME: Record<Outcome, { label: string; cls: string }> = {
  aceitavel: { label: 'Aceitável', cls: 'ok' },
  falha: { label: 'Falha', cls: 'fail' },
  avaliacao_tecnica: { label: 'Requer avaliação técnica', cls: 'warn' },
  pendente_eta: { label: 'Sem ETa', cls: 'na' },
  nao_avaliavel: { label: 'Não avaliável', cls: 'na' },
}

/** Ordenação natural de rondas "25/1", "25/10", "26/2". */
export function roundKey(label: string): [number, number] {
  const [y, n] = label.split('/').map(x => parseInt(x, 10))
  return [Number.isFinite(y) ? y : 0, Number.isFinite(n) ? n : 0]
}

export function sortRounds(labels: Iterable<string>): string[] {
  return [...new Set(labels)].sort((a, b) => {
    const [ya, na] = roundKey(a), [yb, nb] = roundKey(b)
    return ya - yb || na - nb
  })
}

/**
 * Arredonda um decimal em texto a `places` casas (meio para longe do zero), sem float.
 * Só para APRESENTAR valores calculados pela aplicação (ex.: BIAS frente a "todos");
 * o valor exacto continua guardado na base e visível no título da célula.
 */
export function roundDec(value: string | null | undefined, places: number): string | null {
  if (value === null || value === undefined || value === '') return null
  const m = /^(-?)(\d+)(?:\.(\d+))?$/.exec(value.trim())
  if (!m) return value
  const [, sign, int, frac = ''] = m
  const digits = (int + frac.padEnd(places + 1, '0')).split('').map(Number)
  const keep = int.length + places
  const roundUp = digits[keep] >= 5
  const kept = digits.slice(0, keep)
  if (roundUp) {
    let i = kept.length - 1
    while (i >= 0) {
      if (kept[i] === 9) { kept[i] = 0; i-- } else { kept[i]++; break }
    }
    if (i < 0) kept.unshift(1)
  }
  const s = kept.join('')
  const ip = s.slice(0, s.length - places).replace(/^0+(?=\d)/, '') || '0'
  const fp = places > 0 ? '.' + s.slice(s.length - places) : ''
  const out = ip + fp
  return /^[0.]+$/.test(out) ? out : sign + out
}

const MONTHS = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']

/** "2025-03" → "março 2025". */
export function monthLabel(period: string): string {
  const [y, m] = period.split('-').map(Number)
  return `${MONTHS[m - 1]} ${y}`
}

/** Ano de referência implícito no rótulo Labquality "AA/n" (ex.: "25/4" → 2025). */
export function defaultRef(roundLabel: string): number | null {
  const m = /^(\d{2})\//.exec(roundLabel.trim())
  return m ? 2000 + Number(m[1]) : null
}

/** Equipamento a mostrar: o concreto (CRL-…) quando resolvido; senão o modelo declarado no
 *  relatório, já corrigido (ex.: «e602» → e801). */
export function instrumentLabel(r: { instrument?: string | null; instrument_declared?: string | null; instrument_reported?: string | null }): string {
  if (r.instrument) return r.instrument
  if (!r.instrument_declared) return '—'
  return r.instrument_reported && r.instrument_reported !== r.instrument_declared
    ? `${r.instrument_declared}*` : r.instrument_declared
}

/** Texto de ajuda: modelo, literal do relatório e correcção aplicada. */
export function instrumentTitle(r: { instrument_model?: string | null; instrument_reported?: string | null; instrument_declared?: string | null; instrument_alias_note?: string | null }): string | undefined {
  const parts = [r.instrument_model, r.instrument_reported ? `No relatório: ${r.instrument_reported}` : null,
    r.instrument_alias_note ? `Corrigido para ${r.instrument_declared}: ${r.instrument_alias_note}` : null].filter(Boolean)
  return parts.length ? parts.join(' · ') : undefined
}
