// Geometria do gráfico de decisão (só desenho; a decisão vem do backend).
import type { ResultRow } from '../api'
import { absNum } from '../format'

export interface ScatterPoint { row: ResultRow; x: number; y: number }

export function scatterPoints(rows: ResultRow[]): ScatterPoint[] {
  const out: ScatterPoint[] = []
  for (const row of rows) {
    const bias = absNum(row.bias_pct), eta = absNum(row.eta_pct), sdi = absNum(row.sdi)
    if (bias === null || eta === null || eta === 0 || sdi === null) continue
    out.push({ row, x: (bias / eta) * 100, y: sdi })
  }
  return out
}
