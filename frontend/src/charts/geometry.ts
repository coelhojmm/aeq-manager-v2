// Geometria do gráfico de decisão (só desenho; a decisão vem do backend).
import type { ResultRow } from '../api'
import { absNum, decisionTarget } from '../format'

export interface ScatterPoint { row: ResultRow; x: number; y: number }

export function scatterPoints(rows: ResultRow[]): ScatterPoint[] {
  const out: ScatterPoint[] = []
  for (const row of rows) {
    if (row.operator && row.operator !== '=') continue // censurado: não é um ponto
    const bias = absNum(row.bias_pct), eta = absNum(row.eta_pct), sdi = absNum(row.sdi)
    if (bias === null || eta === null || eta === 0 || sdi === null) continue
    out.push({ row, x: (bias / eta) * 100, y: sdi })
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
