// Geometria do gráfico de decisão (só desenho; a decisão vem do backend).
import type { ResultRow } from '../api'
import { absNum, decisionTarget } from '../format'

/** y = null: o SDI não conta para a decisão (faixa própria do gráfico, sem lhe atribuir um valor). */
export interface ScatterPoint { row: ResultRow; x: number; y: number | null }

/** Com alvo de consenso e sem grupo de decisão (n < 10), o SDI publicado não é critério válido. */
export function validSdi(row: ResultRow): number | null {
  return row.decision_group === null && row.target_type === 'consenso_pares' ? null : absNum(row.sdi)
}

/** Passo do eixo que dá no máximo `count` intervalos, para os números não se sobreporem. */
export function axisStep(max: number, steps: number[], count: number): number {
  return steps.find(s => max / s <= count) ?? niceMax(max / count)
}

export function scatterPoints(rows: ResultRow[]): ScatterPoint[] {
  const out: ScatterPoint[] = []
  for (const row of rows) {
    if (row.operator && row.operator !== '=') continue // censurado: não é um ponto
    const bias = absNum(row.bias_pct), eta = absNum(row.eta_pct)
    if (bias === null || eta === null || eta === 0) continue
    out.push({ row, x: (bias / eta) * 100, y: validSdi(row) })
  }
  return out
}

/** Ponto do gráfico triângulo: x = alvo, y = resultado − alvo (unidades do analito). */
export interface TrianglePoint { row: ResultRow; x: number; y: number }

export function trianglePoints(rows: ResultRow[]): TrianglePoint[] {
  const out: TrianglePoint[] = []
  for (const row of rows) {
    const target = decisionTarget(row)
    if (row.value_numeric === null || target === null) continue
    if (row.operator && row.operator !== '=') continue // censurado: não é um ponto
    const v = Number(row.value_numeric), t = Number(target)
    if (!Number.isFinite(v) || !Number.isFinite(t)) continue
    out.push({ row, x: t, y: v - t })
  }
  return out
}

/** ETa% usado nas decisões vigentes do analito (o mais exigente, se houver mais de um). */
export function etaOf(rows: ResultRow[]): number | null {
  const vals = rows.map(r => absNum(r.eta_pct)).filter((v): v is number => v !== null)
  return vals.length ? Math.min(...vals) : null
}

/** Escala "bonita": limite superior arredondado a 1, 2 ou 5 × 10^k. */
export function niceMax(v: number): number {
  if (!(v > 0)) return 1
  const p = 10 ** Math.floor(Math.log10(v))
  for (const m of [1, 2, 2.5, 5, 10]) if (v <= m * p) return m * p
  return 10 * p
}
