// Comparação entre equipamentos na mesma amostra AEQ (vários resultados por amostra, ex.: L77
// com 3 analisadores XR). Cálculo puramente descritivo, feito no browser a partir dos
// resultados já avaliados; NÃO altera decisões nem é gravado.
//
// Métricas por amostra (ronda × amostra), só com valores numéricos sem operador (<, >):
//   média      = média aritmética dos equipamentos
//   desvio_i % = (x_i − média) / média × 100
//   amplitude% = (máx − mín) / média × 100
// Critério de aceitação entre equipamentos: AINDA NÃO DEFINIDO pelo laboratório (Plano 4.1c).
// Mostramos, de forma assinalada como provisória, «amplitude ≤ ETa» — o mesmo usado na
// folha de verificação do L77.
import type { ResultRow } from '../api'
import { sortRounds } from '../format'

/** Cores categóricas fixas por equipamento (paleta de referência validada, slots 1–3). */
export const INSTRUMENT_COLORS = ['#257de0', '#f47230', '#00b894', '#6a4ce2']

/** Equipamentos distintos presentes nos resultados, por ordem do número interno. */
export function instrumentsOf(rows: ResultRow[]): string[] {
  return [...new Set(rows.map(r => r.instrument).filter((v): v is string => !!v))]
    .sort((a, b) => a.localeCompare(b, 'pt', { numeric: true }))
}

export interface InstrumentValue { instrument: string; value: number; dev_pct: number; row: ResultRow }

export interface SampleComparison {
  key: string
  round_label: string
  sample_label: string
  values: InstrumentValue[]
  mean: number
  range_pct: number
  max_dev_pct: number
  /** null = sem ETa ou menos de 2 equipamentos; true = amplitude acima do ETa (provisório). */
  above_eta: boolean | null
}

/** Agrupa por ronda × amostra e calcula média, desvios e amplitude entre equipamentos. */
export function compareInstruments(rows: ResultRow[], eta: number | null): SampleComparison[] {
  const rounds = sortRounds(rows.map(r => r.round_label))
  const groups = new Map<string, ResultRow[]>()
  for (const r of rows) {
    if (!r.instrument || r.value_numeric === null || (r.operator && r.operator !== '=')) continue
    const k = `${r.round_label}|${r.sample_label}`
    groups.set(k, [...(groups.get(k) ?? []), r])
  }
  const out: SampleComparison[] = []
  for (const [key, g] of groups) {
    const xs = g.map(r => Number(r.value_numeric))
    if (xs.length < 2) continue
    const mean = xs.reduce((a, b) => a + b, 0) / xs.length
    if (!(mean > 0)) continue
    const values = g
      .map(r => ({ instrument: r.instrument as string, value: Number(r.value_numeric), dev_pct: 0, row: r }))
      .map(v => ({ ...v, dev_pct: ((v.value - mean) / mean) * 100 }))
      .sort((a, b) => a.instrument.localeCompare(b.instrument, 'pt', { numeric: true }))
    const range_pct = ((Math.max(...xs) - Math.min(...xs)) / mean) * 100
    const max_dev_pct = Math.max(...values.map(v => Math.abs(v.dev_pct)))
    out.push({
      key, round_label: g[0].round_label, sample_label: g[0].sample_label, values, mean,
      range_pct, max_dev_pct, above_eta: eta === null ? null : range_pct > eta,
    })
  }
  return out.sort((a, b) => rounds.indexOf(a.round_label) - rounds.indexOf(b.round_label)
    || a.sample_label.localeCompare(b.sample_label))
}
