// Regras de leitura dos mapas de calor (funções puras).
// Uma só tonalidade por medida, do claro ao escuro; classes fixas para que a mesma cor signifique
// sempre o mesmo, em qualquer período. «Sem dados» e «fora do total» nunca recebem cor da escala.
import type { HeatCell } from '../api'

export type HeatMetric = 'falhas' | 'eta'
export const SCALES: Record<HeatMetric, { colors: string[]; labels: string[] }> = {
  falhas: { colors: ['#e6f0fc', '#9dc8f7', '#519ced', '#1b64be', '#0e3d7e'], labels: ['0 falhas', 'até 10 %', '> 10 a 25 %', '> 25 a 50 %', '> 50 %'] },
  eta: { colors: ['#fdeee4', '#fbc9a8', '#f59a63', '#b9480f', '#7a2b05'], labels: ['até 0,25', '> 0,25 a 0,50', '> 0,50 a 0,75', '> 0,75 a 1', '> 1'] },
}
const pt = (s: string) => s.replace('.', ',')

/** Classe (0–4) da célula, ou null quando não há valor para colorir. */
export function level(c: HeatCell, metric: HeatMetric): number | null {
  if (!c || c.n === 0) return null
  if (metric === 'falhas') {
    const r = c.falhas / c.n
    return c.falhas === 0 ? 0 : r <= 0.1 ? 1 : r <= 0.25 ? 2 : r <= 0.5 ? 3 : 4
  }
  if (c.bias_eta_mediana === null) return null
  const m = Number(c.bias_eta_mediana)
  return m <= 0.25 ? 0 : m <= 0.5 ? 1 : m <= 0.75 ? 2 : m <= 1 ? 3 : 4
}

/** Texto visível e descrição por extenso (a cor nunca é o único sinal). */
export function cellText(c: HeatCell, metric: HeatMetric): { text: string; label: string } {
  if (!c) return { text: '–', label: 'sem dados' }
  if (c.n === 0) {
    if (c.pendentes) return { text: `${c.pendentes} pend.`, label: `${c.pendentes} pendentes de avaliação técnica, nenhum resultado avaliado` }
    if (c.nao_avaliaveis) return { text: `${c.nao_avaliaveis} n. aval.`, label: `${c.nao_avaliaveis} não avaliáveis, nenhum resultado avaliado` }
    return { text: `${c.outros_fora} fora`, label: `${c.outros_fora} fora do total (não submetidos, excluídos, educativos ou por avaliar)` }
  }
  if (metric === 'eta') {
    return c.bias_eta_mediana === null
      ? { text: 's/ BIAS', label: 'sem BIAS ou sem ETa' }
      : { text: pt(c.bias_eta_mediana), label: `mediana de |BIAS|/ETa ${pt(c.bias_eta_mediana)}` }
  }
  return { text: `${c.falhas}/${c.n}`, label: `${c.falhas} ${c.falhas === 1 ? 'falha' : 'falhas'} em ${c.n} avaliados` }
}
