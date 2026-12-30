// Cartão «Comparação entre equipamentos»: para cada amostra AEQ medida em vários equipamentos,
// mostra o desvio de cada equipamento face à média dos equipamentos (gráfico) e a tabela de
// valores, média e amplitude, e verifica o critério do laboratório: amplitude < 2/3 do ETa%.
import { useState } from 'react'
import type { ResultRow } from '../api'
import { dec } from '../format'
import { compareInstruments, INSTRUMENT_COLORS, interInstrumentLimit, type SampleComparison } from '../charts/instruments'

const fmt = (v: number, places = 1) =>
  v.toLocaleString('pt-PT', { minimumFractionDigits: places, maximumFractionDigits: places }).replace('-', '−')

interface Props {
  rows: ResultRow[]
  /** Todos os equipamentos do analito: fixa a cor de cada um; só se mostram os que têm valores. */
  instruments: string[]
  eta: number | null; unit: string
}

const W = 1200, H = 280, L = 56, R = 1184, T = 16, B = 224

export function InstrumentComparison({ rows, instruments, eta, unit }: Props) {
  const data = compareInstruments(rows, eta)
  const limit = interInstrumentLimit(eta)
  const [hover, setHover] = useState<string | null>(null)
  const color = (i: string) => INSTRUMENT_COLORS[instruments.indexOf(i) % INSTRUMENT_COLORS.length]
  if (data.length === 0) return <div className="muted">Não há amostras com resultado numérico em mais de um equipamento.</div>

  const present = instruments.filter(i => data.some(d => d.values.some(v => v.instrument === i)))
  const m = Math.max(2, ...data.flatMap(d => d.values.map(v => Math.abs(v.dev_pct)))) * 1.15
  const sy = (v: number) => T + ((m - v) / (2 * m)) * (B - T)
  const step = (R - L) / data.length
  const sx = (i: number) => L + step * (i + 0.5)
  const tickStep = m > 20 ? 10 : m > 8 ? 5 : m > 4 ? 2 : 1
  const ticks: number[] = []
  for (let v = -Math.floor(m / tickStep) * tickStep; v <= m; v += tickStep) ticks.push(v)
  const tip = (d: SampleComparison) =>
    `${d.round_label} ${d.sample_label}: ` + d.values.map(v => `${v.instrument} ${dec(v.row.value_numeric)} (${v.dev_pct >= 0 ? '+' : ''}${fmt(v.dev_pct)}%)`).join(' · ')
    + ` · amplitude ${fmt(d.range_pct)}%`
  // Casas decimais como o organizador/equipamento reporta; a média leva mais uma.
  const places = Math.max(0, ...data.flatMap(d => d.values.map(v => (v.row.value_numeric?.split('.')[1] ?? '').length)))
  const hovered = data.find(d => d.key === hover)
  const above = data.filter(d => d.above_limit).length

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      <div className="muted">
        Cada ponto é o desvio de um equipamento face à média dos equipamentos nessa amostra; a barra cinzenta
        é a amplitude (máx − mín). Não depende do valor-alvo do organizador.
      </div>
      <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap' }} aria-label="Legenda dos equipamentos">
        {present.map(i => (
          <span key={i} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: '.8125rem' }}>
            <svg width="12" height="12" aria-hidden="true"><circle cx="6" cy="6" r="5" fill={color(i)} /></svg>{i}
          </span>
        ))}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto' }} role="img"
        aria-label="Desvio de cada equipamento face à média dos equipamentos, por amostra">
        {ticks.map(v => (
          <g key={v}>
            <line x1={L} x2={R} y1={sy(v)} y2={sy(v)} stroke={v === 0 ? '#9a9fa7' : '#eceef1'} />
            <text x={L - 8} y={sy(v) + 4} textAnchor="end" fontSize="11" fill="#666">{v}</text>
          </g>
        ))}
        {data.map((d, i) => {
          const devs = d.values.map(v => v.dev_pct)
          const first = i === 0 || data[i - 1].round_label !== d.round_label
          return (
            <g key={d.key} onMouseEnter={() => setHover(d.key)} onMouseLeave={() => setHover(null)}>
              <rect x={sx(i) - step / 2} width={step} y={T} height={B - T} fill={hover === d.key ? '#f3f6fa' : 'transparent'} />
              {first && i > 0 && <line x1={sx(i) - step / 2} x2={sx(i) - step / 2} y1={T} y2={B} stroke="#d5d8de" strokeDasharray="2 3" />}
              <line x1={sx(i)} x2={sx(i)} y1={sy(Math.max(...devs))} y2={sy(Math.min(...devs))}
                stroke={d.above_limit ? '#9a9fa7' : '#d5d8de'} strokeWidth={d.above_limit ? 4 : 3} strokeLinecap="round" />
              {d.values.map(v => (
                <circle key={v.instrument} cx={sx(i)} cy={sy(v.dev_pct)} r={5} fill={color(v.instrument)} stroke="#fff" strokeWidth={2} pointerEvents="none" />
              ))}
              <text x={sx(i)} y={B + 16} textAnchor="middle" fontSize="11" fill="#666">{d.sample_label}</text>
              {first && <text x={sx(i)} y={B + 32} textAnchor="middle" fontSize="11" fontWeight={600} fill="#3d4148">{d.round_label}</text>}
            </g>
          )
        })}
        <text x={14} y={(T + B) / 2} textAnchor="middle" fontSize="12" fill="#4a4f57" transform={`rotate(-90 14 ${(T + B) / 2})`}>Desvio da média dos equipamentos (%)</text>
      </svg>
      <div className="muted" aria-live="polite" style={{ minHeight: 18 }}>{hovered ? tip(hovered) : 'Passe o rato sobre uma amostra para ver os valores.'}</div>

      <table className="t">
        <thead>
          <tr>
            <th>Ronda</th><th>Amostra</th>
            {present.map(i => <th key={i} className="r">{i}</th>)}
            <th className="r">Média{unit ? ` (${unit})` : ''}</th>
            <th className="r">Maior desvio %</th><th className="r">Amplitude %</th>
            <th>{limit === null ? 'Critério' : `Critério: < ${fmt(limit, 2)}%`}</th>
          </tr>
        </thead>
        <tbody>
          {data.map(d => (
            <tr key={d.key}>
              <td>{d.round_label}</td><td>{d.sample_label}</td>
              {present.map(i => {
                const v = d.values.find(x => x.instrument === i)
                return <td key={i} className="r num">{v ? dec(v.row.value_numeric) : '—'}</td>
              })}
              <td className="r num">{fmt(d.mean, places + 1)}</td>
              <td className="r num">{fmt(d.max_dev_pct)}</td>
              <td className="r num" style={{ fontWeight: d.above_limit ? 600 : undefined }}>{fmt(d.range_pct)}</td>
              <td>{d.above_limit === null ? <span className="muted">sem ETa</span>
                : d.above_limit ? <span className="b fail">Não cumpre</span>
                  : <span className="b ok">Cumpre</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="muted">
        {eta === null ? 'Sem ETa definido para este analito.'
          : `Critério do laboratório: amplitude entre equipamentos < 2/3 do ETa (${fmt(eta)}% × 2/3 = ${fmt(limit ?? 0, 2)}%). ${above} de ${data.length} amostra(s) não cumprem.`}
      </div>
    </div>
  )
}
