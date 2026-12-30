// Gráfico de tendência do SDI (faixas ±2 e ±3) e do BIAS% (faixa ±ETa).
//
// Eixo x = ronda (pedido de José Coelho, 20/12/2026): os níveis/amostras da mesma ronda ficam
// alinhados na vertical, na mesma posição x (sem desvio lateral, a pedido). Cada nível
// tem forma própria (e cor própria quando há um só equipamento); com vários equipamentos a cor
// identifica o equipamento e a forma o nível. A linha une o mesmo nível (e equipamento) de ronda
// para ronda — atenção: «S001» de rondas diferentes é o rótulo, não necessariamente o mesmo
// material.
//
// Pontos sem ``group`` mantêm o comportamento antigo (um ponto por posição no eixo x).
import { useState } from 'react'

export interface TrendPoint {
  key: string; label: string; value: number | null; cls: string; tip: string
  /** Série (ex.: equipamento): com séries, a linha só une pontos da mesma série. */
  series?: string; color?: string
  /** Ponto em análise (ecrã da falha): desenhado com um anel. */
  highlight?: boolean
  /** Posição no eixo x (ronda) e nível/amostra dentro dela. */
  group?: string; level?: string
  /** Troço da linha: pontos de troços diferentes (ex.: programas) não são unidos. */
  run?: string
}
export interface Band { from: number; to: number; fill: string }

interface Props {
  points: TrendPoint[]; bands: Band[]; limits?: number[]; yLabel: string; ariaLabel: string; minAbs: number
  /** Rondas (``group``) a assinalar com uma barra azul no eixo x (as dos cartões do menu Analito);
   *  não se sombreia a área, para não alterar a cor das faixas do critério. */
  marked?: Set<string>
}

const W = 600, H = 260, L = 52, R = 584, T = 14, B = 214

/** Cores dos níveis (paleta categórica de referência, ordem fixa) e formas. */
const LEVEL_COLORS = ['#257de0', '#f47230', '#00b894', '#6a4ce2']
const SHAPES = ['circle', 'square', 'triangle', 'diamond'] as const
type Shape = (typeof SHAPES)[number]

function Marker({ shape, x, y, r, fill, cls }: { shape: Shape; x: number; y: number; r: number; fill?: string; cls?: string }) {
  const common = { className: fill ? undefined : cls, fill, stroke: '#fff', strokeWidth: 1.5, pointerEvents: 'none' as const }
  if (shape === 'square') return <rect x={x - r * 0.9} y={y - r * 0.9} width={r * 1.8} height={r * 1.8} rx={1.5} {...common} />
  if (shape === 'triangle') return <polygon points={`${x},${y - r * 1.15} ${x + r * 1.1},${y + r * 0.8} ${x - r * 1.1},${y + r * 0.8}`} {...common} />
  if (shape === 'diamond') return <polygon points={`${x},${y - r * 1.2} ${x + r * 1.1},${y} ${x},${y + r * 1.2} ${x - r * 1.1},${y}`} {...common} />
  return <circle cx={x} cy={y} r={r} {...common} />
}

export function Trend({ points, bands, limits = [], yLabel, ariaLabel, minAbs, marked }: Props) {
  const [hover, setHover] = useState<TrendPoint | null>(null)
  const vals = points.map(p => p.value).filter((v): v is number => v !== null)
  const m = Math.max(minAbs, ...vals.map(Math.abs), ...limits.map(Math.abs)) * 1.1
  const sy = (v: number) => T + ((m - v) / (2 * m)) * (B - T)
  const tickStep = m > 20 ? 10 : m > 8 ? 5 : m > 4 ? 2 : 1
  const ticks: number[] = []
  for (let v = -Math.floor(m / tickStep) * tickStep; v <= m; v += tickStep) ticks.push(v)

  const grouped = points.length > 0 && points.every(p => p.group !== undefined)
  const levels = grouped ? [...new Set(points.map(p => p.level ?? ''))].sort((a, b) => a.localeCompare(b, 'pt', { numeric: true })) : []
  const multiSeries = points.some(p => p.series)
  const levelIdx = (p: TrendPoint) => Math.max(0, levels.indexOf(p.level ?? ''))
  const shapeOf = (p: TrendPoint): Shape => (grouped ? SHAPES[levelIdx(p) % SHAPES.length] : 'circle')
  const colorOf = (p: TrendPoint) => p.color ?? (grouped ? LEVEL_COLORS[levelIdx(p) % LEVEL_COLORS.length] : undefined)

  // Posição x de cada ponto.
  const xs = new Map<string, number>()
  const groupCenters: { label: string; x: number }[] = []
  if (grouped) {
    const groups = [...new Set(points.map(p => p.group as string))]
    const gw = (R - L) / Math.max(1, groups.length)
    groups.forEach((g, gi) => {
      const cx = L + gw * (gi + 0.5)
      groupCenters.push({ label: g, x: cx })
      // Todos os níveis da ronda na MESMA posição x (José Coelho, 20/12/2026: sem desvio lateral);
      // distinguem-se pela forma e pela cor.
      points.filter(p => p.group === g).forEach(p => xs.set(p.key, cx))
    })
  } else {
    const step = points.length > 1 ? (R - L) / (points.length - 1) : 0
    points.forEach((p, i) => xs.set(p.key, points.length > 1 ? L + i * step : (L + R) / 2))
  }
  const sx = (p: TrendPoint) => xs.get(p.key) ?? L

  // Linhas: no modo agrupado unem o mesmo nível (e série); senão, a mesma série.
  const lineKey = (p: TrendPoint) => (grouped ? `${p.level ?? ''}|${p.series ?? ''}|${p.run ?? ''}` : (p.series ?? ''))
  const lines = [...new Set(points.map(lineKey))].map(k => {
    const pts = points.filter(p => lineKey(p) === k && p.value !== null)
    return { key: k, color: pts[0] ? colorOf(pts[0]) ?? '#9dc8f7' : '#9dc8f7', pts: pts.map(p => `${sx(p)},${sy(p.value as number)}`).join(' ') }
  })
  // Modo antigo: rótulo do eixo x só na primeira amostra de cada ronda.
  const roundStart = points.map((p, i) => i === 0 || points[i - 1].label.split(' ')[0] !== p.label.split(' ')[0])

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto' }} role="img" aria-label={ariaLabel}>
        {bands.map((b, i) => (
          <rect key={i} x={L} width={R - L} y={sy(Math.min(m, b.to))} height={Math.max(0, sy(Math.max(-m, b.from)) - sy(Math.min(m, b.to)))} fill={b.fill} />
        ))}
        {marked && groupCenters.filter(g => marked.has(g.label)).map(g => {
          const gw = (R - L) / groupCenters.length
          return <rect key={`sh${g.label}`} data-marked={g.label} x={g.x - gw / 2} y={B} width={gw} height={4} fill="#1b64be" />
        })}
        {ticks.map(v => (
          <g key={v}>
            <line x1={L} x2={R} y1={sy(v)} y2={sy(v)} stroke={v === 0 ? '#9a9fa7' : '#eceef1'} />
            <text x={L - 8} y={sy(v) + 4} textAnchor="end" fontSize="11" fill="#666">{v}</text>
          </g>
        ))}
        {grouped && groupCenters.slice(1).map((g, i) => (
          <line key={`sep${g.label}`} x1={(groupCenters[i].x + g.x) / 2} x2={(groupCenters[i].x + g.x) / 2} y1={T} y2={B} stroke="#f1f3f6" />
        ))}
        {limits.map(v => (
          <line key={`l${v}`} x1={L} x2={R} y1={sy(v)} y2={sy(v)} stroke="#9b1c1c" strokeWidth={1.5} strokeDasharray="4 3" />
        ))}
        {lines.map(l => (
          <polyline key={l.key} points={l.pts} fill="none" stroke={l.color} strokeOpacity={grouped || l.key ? 0.4 : 1} strokeWidth={grouped ? 1.5 : 2} />
        ))}
        {grouped && groupCenters.map(g => (
          <text key={`x${g.label}`} x={g.x} y={B + 18} textAnchor="middle" fontSize="11" fill="#666">
            {g.label.split(' ').map((part, i) => <tspan key={i} x={g.x} dy={i ? 13 : 0}>{part}</tspan>)}
          </text>
        ))}
        {points.map((p, i) => (
          <g key={p.key}>
            {!grouped && roundStart[i] && (
              <text x={sx(p)} y={B + 18} textAnchor="middle" fontSize="11" fill="#666">{p.label.split(' ')[0]}</text>
            )}
            {p.value !== null && (
              <>
                <circle cx={sx(p)} cy={sy(p.value)} r={grouped ? 7 : 10} fill="transparent"
                  onMouseEnter={() => setHover(p)} onMouseLeave={() => setHover(null)} />
                <Marker shape={shapeOf(p)} x={sx(p)} y={sy(p.value)} r={grouped ? 4.5 : 5} fill={colorOf(p)} cls={p.cls} />
                {p.highlight && <circle cx={sx(p)} cy={sy(p.value)} r={9} fill="none" stroke="#1f2329" strokeWidth={2} pointerEvents="none" aria-label="resultado em análise" />}
              </>
            )}
          </g>
        ))}
        <text x={14} y={(T + B) / 2} textAnchor="middle" fontSize="12" fill="#4a4f57" transform={`rotate(-90 14 ${(T + B) / 2})`}>{yLabel}</text>
      </svg>
      {grouped && levels.length > 0 && (
        <div style={{ display: 'flex', gap: 14, flexWrap: 'wrap', fontSize: '.75rem', color: '#4a4f57' }} aria-label="Legenda dos níveis">
          {levels.map((lv, i) => (
            <span key={lv} style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
              <svg width="12" height="12" aria-hidden="true">
                <Marker shape={SHAPES[i % SHAPES.length]} x={6} y={6} r={4.5} fill={multiSeries ? '#5b616b' : LEVEL_COLORS[i % LEVEL_COLORS.length]} />
              </svg>
              {lv}
            </span>
          ))}
          {multiSeries && <span className="muted">forma = nível · cor = equipamento</span>}
        </div>
      )}
      <div className="muted" aria-live="polite" style={{ minHeight: 18 }}>{hover ? hover.tip : 'Passe o rato sobre um ponto para ver o detalhe.'}</div>
    </div>
  )
}
