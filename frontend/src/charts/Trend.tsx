// Gráfico de tendência por resultado (ordem: ronda, amostra) com faixas de referência.
// Usado para o SDI (faixas ±2 e ±3) e para o BIAS% (faixa ±ETa).
import { useState } from 'react'

export interface TrendPoint {
  key: string; label: string; value: number | null; cls: string; tip: string
  /** Série (ex.: equipamento): com séries, a linha só une pontos da mesma série. */
  series?: string; color?: string
  /** Ponto em análise (ecrã da falha): desenhado com um anel. */
  highlight?: boolean
}
export interface Band { from: number; to: number; fill: string }

interface Props {
  points: TrendPoint[]; bands: Band[]; limits?: number[]; yLabel: string; ariaLabel: string; minAbs: number
}

const W = 600, H = 260, L = 52, R = 584, T = 14, B = 214

export function Trend({ points, bands, limits = [], yLabel, ariaLabel, minAbs }: Props) {
  const [hover, setHover] = useState<TrendPoint | null>(null)
  const vals = points.map(p => p.value).filter((v): v is number => v !== null)
  const m = Math.max(minAbs, ...vals.map(Math.abs), ...limits.map(Math.abs)) * 1.1
  const sy = (v: number) => T + ((m - v) / (2 * m)) * (B - T)
  const step = points.length > 1 ? (R - L) / (points.length - 1) : 0
  const sx = (i: number) => (points.length > 1 ? L + i * step : (L + R) / 2)
  const tickStep = m > 20 ? 10 : m > 8 ? 5 : m > 4 ? 2 : 1
  const ticks: number[] = []
  for (let v = -Math.floor(m / tickStep) * tickStep; v <= m; v += tickStep) ticks.push(v)
  const seriesNames = [...new Set(points.map(p => p.series ?? ''))]
  const lines = seriesNames.map(name => ({
    name,
    color: points.find(p => (p.series ?? '') === name)?.color ?? '#9dc8f7',
    pts: points
      .map((p, i) => (p.value === null || (p.series ?? '') !== name ? null : `${sx(i)},${sy(p.value)}`))
      .filter(Boolean).join(' '),
  }))
  // Rótulos do eixo x só na primeira amostra de cada ronda (evita sobreposição).
  const roundStart = points.map((p, i) => i === 0 || points[i - 1].label.split(' ')[0] !== p.label.split(' ')[0])

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto' }} role="img" aria-label={ariaLabel}>
        {bands.map((b, i) => (
          <rect key={i} x={L} width={R - L} y={sy(Math.min(m, b.to))} height={Math.max(0, sy(Math.max(-m, b.from)) - sy(Math.min(m, b.to)))} fill={b.fill} />
        ))}
        {ticks.map(v => (
          <g key={v}>
            <line x1={L} x2={R} y1={sy(v)} y2={sy(v)} stroke={v === 0 ? '#9a9fa7' : '#eceef1'} />
            <text x={L - 8} y={sy(v) + 4} textAnchor="end" fontSize="11" fill="#666">{v}</text>
          </g>
        ))}
        {limits.map(v => (
          <line key={`l${v}`} x1={L} x2={R} y1={sy(v)} y2={sy(v)} stroke="#9b1c1c" strokeWidth={1.5} strokeDasharray="4 3" />
        ))}
        {lines.map(l => (
          <polyline key={l.name} points={l.pts} fill="none" stroke={l.color} strokeOpacity={l.name ? 0.45 : 1} strokeWidth={2} />
        ))}
        {points.map((p, i) => (
          <g key={p.key}>
            {roundStart[i] && (
              <text x={sx(i)} y={B + 18} textAnchor="middle" fontSize="11" fill="#666">{p.label.split(' ')[0]}</text>
            )}
            {p.value !== null && (
              <>
                <circle cx={sx(i)} cy={sy(p.value)} r={10} fill="transparent"
                  onMouseEnter={() => setHover(p)} onMouseLeave={() => setHover(null)} />
                <circle cx={sx(i)} cy={sy(p.value)} r={5} className={p.color ? undefined : p.cls} fill={p.color} stroke="#fff" strokeWidth={1.5} pointerEvents="none" />
                {p.highlight && <circle cx={sx(i)} cy={sy(p.value)} r={9} fill="none" stroke="#1f2329" strokeWidth={2} pointerEvents="none" aria-label="resultado em análise" />}
              </>
            )}
          </g>
        ))}
        <text x={14} y={(T + B) / 2} textAnchor="middle" fontSize="12" fill="#4a4f57" transform={`rotate(-90 14 ${(T + B) / 2})`}>{yLabel}</text>
      </svg>
      <div className="muted" aria-live="polite" style={{ minHeight: 18 }}>{hover ? hover.tip : 'Passe o rato sobre um ponto para ver o detalhe.'}</div>
    </div>
  )
}
