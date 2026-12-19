// Funções puras do Sigma AEQ usadas nos gráficos e no ecrã (o cálculo oficial é do servidor).
import type { SigmaValue } from '../api'

export const fmt = (v: number | null | undefined, nd = 2) => (v === null || v === undefined ? '—' : v.toFixed(nd).replace('.', ','))

/** Inversa da normal padrão (Acklam, erro relativo < 1,2e-9) — só para desenhar a curva. */
export function normInv(p: number): number {
  const a = [-39.69683028665376, 220.9460984245205, -275.9285104469687, 138.357751867269, -30.66479806614716, 2.506628277459239]
  const b = [-54.47609879822406, 161.5858368580409, -155.6989798598866, 66.80131188771972, -13.28068155288572]
  const c = [-0.007784894002430293, -0.3223964580411365, -2.400758277161838, -2.549732539343734, 4.374664141464968, 2.938163982698783]
  const d = [0.007784695709041462, 0.3224671290700398, 2.445134137142996, 3.754408661907416]
  const lo = 0.02425
  if (p < lo) { const q = Math.sqrt(-2 * Math.log(p)); return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1) }
  if (p > 1 - lo) return -normInv(1 - p)
  const q = p - 0.5, r = q * q
  return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)
}
export const sigmaOf = (p: number) => 1.5 - normInv(p)

export function sigmaText(s: SigmaValue, n: number): string {
  if (s.status === 'estimated') return `${fmt(s.sigma)} σ`
  if (s.status === 'zero_failures') return `sem falhas em ${n}`
  if (s.status === 'all_failures') return 'todas com falha'
  return 'sem dados'
}
export function ciSigmaText(s: SigmaValue): string {
  if (!s.ci_sigma) return s.ci_omitted_reason && s.opportunities ? 'IC omitido' : '—'
  const [lo, hi] = s.ci_sigma
  return `${lo === null ? '—' : fmt(lo)} a ${hi === null ? '+∞' : fmt(hi)}`
}

