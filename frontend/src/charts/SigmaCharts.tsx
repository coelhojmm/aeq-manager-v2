// Gráficos do Sigma AEQ (secção 8 da especificação de 18/12/2026).
// Regras: um só eixo por gráfico; o Sigma nunca é convertido em estados de desempenho (sem cores
// de estado nas grelhas); períodos sem dados distinguem-se de períodos com zero falhas; pontos de
// Sigma indisponível não se unem; o IC aparece quando existe e diz-se porquê quando não existe.
import type { SigmaGroup, SigmaMonth } from '../api'
import { ciSigmaText, fmt, sigmaOf, sigmaText } from './sigmaMath'

const INK = '#191919', MUTED = '#5b616b', GRID = '#eceef1', MARK = '#3a6fb0'
// Linha de referência do Plano de AEQ (pedido de 20/12/2026): tracejada, com rótulo escrito.
// Não colore os pontos: o leitor compara o ponto (e o IC) com a linha.
const LIMIT = '#a23b3b'

/** Limite do Plano de AEQ já convertido para o eixo do gráfico (% de falhas ou σ). */
export interface ChartLimit { value: number; label: string }

const monthLabel = (m: string) => ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'][Number(m.slice(5)) - 1]

/**
 * Taxa de falhas do método por mês (eixo único, %), com o denominador escrito por baixo de cada mês.
 * ● = taxa (zero falhas fica em 0 %); «sem dados» = mês sem respostas avaliáveis (nada desenhado);
 * traço vertical = IC de Wilson 95 % (só quando o conjunto o permite). A linha não atravessa meses sem dados.
 */
export function MonthlyRateChart({ months, limit }: { months: SigmaMonth[]; limit?: ChartLimit | null }) {
  const W = 1100, L = 52, R = 1084, T = 12, B = 190, H = 262
  const vals = months.flatMap(m => [m.sigma.percent ?? 0, m.sigma.ci_p ? m.sigma.ci_p[1] * 100 : 0])
  if (limit) vals.push(limit.value * 1.25) // a linha do limite fica sempre visível, com folga para o rótulo
  const vmax = Math.max(5, ...vals)
  const tstep = [1, 2, 5, 10, 20, 25].find(st => vmax / st <= 5) ?? 25
  const top = Math.ceil(vmax / tstep) * tstep
  const sy = (v: number) => B - (v / top) * (B - T)
  const step = (R - L) / Math.max(1, months.length)
  const cx = (i: number) => L + step * (i + 0.5)
  const ticks = Array.from({ length: top / tstep + 1 }, (_, i) => i * tstep)
  const segments: string[][] = []
  let cur: string[] = []
  months.forEach((m, i) => {
    if (m.N > 0 && m.sigma.percent !== null) cur.push(`${cx(i)},${sy(m.sigma.percent)}`)
    else { if (cur.length) segments.push(cur); cur = [] }
  })
  if (cur.length) segments.push(cur)
  const multiYear = new Set(months.map(m => m.mes.slice(0, 4))).size > 1
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto' }} role="img"
      aria-label={`Taxa de falhas do método por mês: ${months.map(m => `${m.mes} ${m.N ? `${m.F}/${m.N}` : 'sem dados'}`).join('; ')}${limit ? `; ${limit.label} ${fmt(limit.value, 1)} %` : ''}`}>
      {ticks.map(v => (
        <g key={v}>
          <line x1={L} x2={R} y1={sy(v)} y2={sy(v)} stroke={v === 0 ? '#9a9fa7' : GRID} />
          <text x={L - 8} y={sy(v) + 4} textAnchor="end" fontSize="11" fill="#666">{fmt(v, v % 1 ? 1 : 0)} %</text>
        </g>
      ))}
      {limit && (
        <g>
          <title>{`${limit.label}: taxa máxima de falhas do método ${fmt(limit.value, 1)} %`}</title>
          <line x1={L} x2={R} y1={sy(limit.value)} y2={sy(limit.value)} stroke={LIMIT} strokeWidth={1.5} strokeDasharray="6 4" />
          <text x={R} y={sy(limit.value) - 5} textAnchor="end" fontSize="11" fill={LIMIT}>{limit.label} · {fmt(limit.value, 1)} %</text>
        </g>
      )}
      {segments.map((pts, i) => <polyline key={i} points={pts.join(' ')} fill="none" stroke={MARK} strokeOpacity={0.5} strokeWidth={2} />)}
      {months.map((m, i) => {
        const x = cx(i), has = m.N > 0 && m.sigma.percent !== null
        return (
          <g key={m.mes}>
            <title>{has
              ? `${m.mes}: ${m.F} falhas em ${m.N} respostas avaliáveis (${fmt(m.sigma.percent)} %)${m.sigma.ci_p ? `; IC 95 % ${fmt(m.sigma.ci_p[0] * 100)}–${fmt(m.sigma.ci_p[1] * 100)} %` : ''}; Sigma ${sigmaText(m.sigma, m.N)}${m.pendentes ? `; ${m.pendentes} pendentes` : ''}`
              : `${m.mes}: sem respostas avaliáveis${m.pendentes ? ` (${m.pendentes} pendentes)` : ''}`}</title>
            <rect x={x - step / 2} y={T} width={step} height={H - T} fill="transparent" />
            {has && m.sigma.ci_p && (
              <line x1={x} x2={x} y1={sy(m.sigma.ci_p[0] * 100)} y2={sy(m.sigma.ci_p[1] * 100)} stroke={MARK} strokeOpacity={0.45} strokeWidth={2} />
            )}
            {has
              ? <circle cx={x} cy={sy(m.sigma.percent as number)} r={5} fill={MARK} stroke="#fff" strokeWidth={2} />
              : <text x={x} y={B - 6} textAnchor="middle" fontSize="10" fill={MUTED}>sem dados</text>}
            <text x={x} y={B + 16} textAnchor="middle" fontSize="11" fill={INK}>{monthLabel(m.mes)}{multiYear && m.mes.endsWith('-01') ? ` ${m.mes.slice(2, 4)}` : ''}</text>
            <text x={x} y={B + 34} textAnchor="middle" fontSize="11" fill={has ? INK : MUTED} className="num">{m.N ? `${m.F}/${m.N}` : '—'}</text>
            {m.pendentes > 0 && <text x={x} y={B + 50} textAnchor="middle" fontSize="10" fill="#7a4b00">{m.pendentes} pend.</text>}
          </g>
        )
      })}
      <text x={L - 8} y={B + 34} textAnchor="end" fontSize="10" fill={MUTED}>F/N</text>
    </svg>
  )
}

/**
 * Sigma global e por subárea com IC 95 % (escala +1,5). ● = Sigma pontual; traço = IC; → = limite
 * superior infinito (zero falhas). Zero falhas: sem ponto (Sigma pontual indisponível), só o IC.
 * Nunca por analito ou equipamento (decisão de 19/12/2026: N baixo, IC largo).
 * Grelha neutra em 1–6: não são níveis de aceitação.
 */
export function SigmaForest({ groups, label, limit }: { groups: SigmaGroup[]; label: (g: SigmaGroup) => string; limit?: ChartLimit | null }) {
  const shown = groups.filter(g => g.N > 0).slice(0, 25)
  if (shown.length === 0) return <div className="muted">Sem respostas avaliáveis.</div>
  const X0 = 0.5, X1 = 6.5
  const W = 1100, LBL = 240, PR = 820, ROW = 24, T = limit ? 22 : 6
  const H = T + shown.length * ROW + 26
  const sx = (v: number) => LBL + ((Math.max(X0, Math.min(X1, v)) - X0) / (X1 - X0)) * (PR - LBL)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto' }} role="img"
      aria-label={`Sigma AEQ por subárea com IC 95 %: ${shown.map(g => `${label(g)} ${g.F}/${g.N} ${sigmaText(g.sigma, g.N)}`).join('; ')}${limit ? `; ${limit.label} ${fmt(limit.value)} σ` : ''}`}>
      {[1, 2, 3, 4, 5, 6].map(v => (
        <g key={v}>
          <line x1={sx(v)} x2={sx(v)} y1={T} y2={H - 22} stroke={GRID} />
          <text x={sx(v)} y={H - 8} textAnchor="middle" fontSize="11" fill="#666">{v} σ</text>
        </g>
      ))}
      {limit && (
        <g>
          <title>{`${limit.label}: Sigma mínimo ${fmt(limit.value)} σ`}</title>
          <line x1={sx(limit.value)} x2={sx(limit.value)} y1={T - 4} y2={H - 22} stroke={LIMIT} strokeWidth={1.5} strokeDasharray="6 4" />
          <text x={sx(limit.value)} y={T - 8} textAnchor="middle" fontSize="11" fill={LIMIT}>{limit.label} · {fmt(limit.value)} σ</text>
        </g>
      )}
      {shown.map((g, i) => {
        const y = T + i * ROW + ROW / 2, s = g.sigma
        const lo = s.ci_sigma?.[0] ?? null, hi = s.ci_sigma?.[1] ?? null
        const right = s.status === 'estimated'
          ? `${g.F}/${g.N} · ${fmt(s.sigma)} σ${s.ci_sigma ? ` [${ciSigmaText(s).replace(' a ', '–')}]` : ' (IC omitido)'}`
          : s.status === 'zero_failures'
            ? `0/${g.N} · sem Sigma pontual${lo !== null ? ` · IC ≥ ${fmt(lo)}` : ''}`
            : `${g.F}/${g.N} · ${sigmaText(s, g.N)}`
        return (
          <g key={g.subarea}>
            <title>{`${label(g)}: ${g.F} falhas em ${g.N} (${fmt(s.percent)} %; ${fmt(s.dpmo, 0)} DPMO). Sigma ${sigmaText(s, g.N)}; IC 95 % de Sigma ${ciSigmaText(s)}${s.ci_omitted_reason ? ` (${s.ci_omitted_reason})` : ''}. Pendentes ${g.pendentes}, excluídas ${g.excluidas}.`}</title>
            <rect x={0} y={y - ROW / 2} width={W} height={ROW} fill="transparent" />
            <text x={LBL - 8} y={y + 4} textAnchor="end" fontSize="12" fill={INK}>{label(g)}</text>
            {s.ci_sigma && (
              <>
                <line x1={sx(lo ?? X0)} x2={sx(hi ?? X1)} y1={y} y2={y} stroke={MARK} strokeOpacity={0.5} strokeWidth={2} />
                {lo !== null && <line x1={sx(lo)} x2={sx(lo)} y1={y - 5} y2={y + 5} stroke={MARK} strokeOpacity={0.7} strokeWidth={2} />}
                {hi === null
                  ? <path d={`M${sx(X1) - 6},${y - 4} L${sx(X1)},${y} L${sx(X1) - 6},${y + 4}`} fill="none" stroke={MARK} strokeWidth={1.5} />
                  : <line x1={sx(hi)} x2={sx(hi)} y1={y - 5} y2={y + 5} stroke={MARK} strokeOpacity={0.7} strokeWidth={2} />}
              </>
            )}
            {s.sigma !== null && <circle cx={sx(s.sigma)} cy={y} r={5} fill={MARK} stroke="#fff" strokeWidth={2} />}
            <text x={PR + 10} y={y + 4} fontSize="11" fill={MUTED} className="num">{right}</text>
          </g>
        )
      })}
    </svg>
  )
}

/**
 * Escala de conversão: Sigma (+1,5) em função da % de falhas, eixo x logarítmico.
 * Marca os valores de conferência da especificação e as estimativas atuais (total e grupos).
 */
export function ConversionCurve({ points }: { points: { label: string; percent: number; strong?: boolean }[] }) {
  const W = 1100, L = 52, R = 1080, T = 12, B = 220, H = 252
  const P0 = 1e-4, P1 = 50 // % de falhas
  const lx = (pct: number) => L + ((Math.log10(pct) - Math.log10(P0)) / (Math.log10(P1) - Math.log10(P0))) * (R - L)
  const S0 = 1, S1 = 6.5
  const sy = (s: number) => B - ((s - S0) / (S1 - S0)) * (B - T)
  const curve: string[] = []
  for (let e = Math.log10(P0); e <= Math.log10(P1) + 1e-9; e += 0.05) { const pct = 10 ** e; curve.push(`${lx(pct)},${sy(sigmaOf(pct / 100))}`) }
  const refs = [10, 6.68072, 1, 0.62097, 0.1, 0.02326, 0.00034]
  const vis = points.filter(p => p.percent > 0 && p.percent < 100).map(p => ({ ...p, pct: Math.max(P0, Math.min(P1, p.percent)) }))
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto' }} role="img"
      aria-label={`Escala de conversão entre percentagem de falhas e Sigma${vis.length ? `; estimativas: ${vis.map(p => `${p.label} ${fmt(p.percent)} %`).join('; ')}` : ''}`}>
      {[1, 2, 3, 4, 5, 6].map(s => (
        <g key={s}>
          <line x1={L} x2={R} y1={sy(s)} y2={sy(s)} stroke={GRID} />
          <text x={L - 8} y={sy(s) + 4} textAnchor="end" fontSize="11" fill="#666">{s} σ</text>
        </g>
      ))}
      {[0.0001, 0.001, 0.01, 0.1, 1, 10].map(p => (
        <g key={p}>
          <line x1={lx(p)} x2={lx(p)} y1={T} y2={B} stroke={GRID} />
          <text x={lx(p)} y={B + 16} textAnchor="middle" fontSize="11" fill="#666">{String(p).replace('.', ',')} %</text>
        </g>
      ))}
      <polyline points={curve.join(' ')} fill="none" stroke="#9a9fa7" strokeWidth={2} />
      {refs.map(p => (
        <g key={p}>
          <title>{`${String(p).replace('.', ',')} % de falhas → ${fmt(sigmaOf(p / 100))} σ (tabela de conferência)`}</title>
          <circle cx={lx(p)} cy={sy(sigmaOf(p / 100))} r={3} fill="#fff" stroke="#9a9fa7" strokeWidth={1.5} />
        </g>
      ))}
      {vis.map(p => (
        <g key={p.label}>
          <title>{`${p.label}: ${fmt(p.percent)} % → ${fmt(sigmaOf(p.percent / 100))} σ`}</title>
          <circle cx={lx(p.pct)} cy={sy(sigmaOf(p.pct / 100))} r={p.strong ? 6 : 4} fill={MARK} stroke="#fff" strokeWidth={2} />
          {p.strong && <text x={lx(p.pct) + (lx(p.pct) > R - 160 ? -9 : 9)} textAnchor={lx(p.pct) > R - 160 ? 'end' : 'start'} y={sy(sigmaOf(p.pct / 100)) - 8} fontSize="11" fill={INK}>{p.label} · {fmt(sigmaOf(p.pct / 100))} σ</text>}
        </g>
      ))}
      <text x={R} y={H - 2} textAnchor="end" fontSize="10" fill={MUTED}>% de falhas do método (escala logarítmica)</text>
    </svg>
  )
}
