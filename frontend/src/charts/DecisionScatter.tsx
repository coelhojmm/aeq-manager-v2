// Critério duplo do departamento: |BIAS| em % do ETa (x) contra |SDI| (y).
// Zona de falha (alvo de consenso, grupo ≥ 10): x > 100 % e y > limite do SDI.
// Os resultados sem SDI válido (não publicado, ou grupo < 10) ficam numa faixa própria por baixo, só
// com o BIAS. A geometria usa números (só desenho); a decisão vem SEMPRE do backend (campo outcome).
import { useState } from 'react'
import type { Outcome, ResultRow } from '../api'
import { dec, OUTCOME, roundDec } from '../format'
import { axisStep, scatterPoints, type ScatterPoint } from './geometry'

const W = 600, L = 56, R = 584, T = 16, B = 332
/** Faixa «sem SDI válido»: três filas, para separar pontos com BIAS parecido. */
const BAND = { top: B + 10, lane: 13, height: 46 }
/** Do menos para o mais grave: os últimos desenham-se por cima. */
const ORDER: Outcome[] = ['aceitavel', 'nao_avaliavel', 'pendente_eta', 'avaliacao_tecnica', 'falha']

function ticks(max: number, step: number): number[] {
  const t: number[] = []
  for (let v = 0; v <= max + 1e-9; v += step) t.push(Math.round(v * 100) / 100)
  return t
}

interface Props { rows: ResultRow[]; sdiLimit?: number; onPick?: (r: ResultRow) => void }

export function DecisionScatter({ rows, sdiLimit = 3, onPick }: Props) {
  const [hover, setHover] = useState<ScatterPoint | null>(null)
  const pts = scatterPoints(rows).sort((a, b) => ORDER.indexOf(a.row.outcome) - ORDER.indexOf(b.row.outcome))
  const band = pts.filter(p => p.y === null).sort((a, b) => a.x - b.x)
  const xTop = Math.max(150, ...pts.map(p => p.x)), yTop = Math.max(4, ...pts.map(p => p.y ?? 0))
  const xStep = axisStep(xTop, [25, 50, 100, 200, 500, 1000], 8), yStep = axisStep(yTop, [1, 2, 5, 10], 10)
  const xMax = Math.ceil(xTop / xStep) * xStep, yMax = Math.ceil(yTop / yStep) * yStep
  const sx = (v: number) => L + (v / xMax) * (R - L)
  const sy = (v: number) => B - (v / yMax) * (B - T)
  const cy = (p: ScatterPoint) => (p.y === null ? BAND.top + 10 + (band.indexOf(p) % 3) * BAND.lane : sy(p.y))
  const bottom = band.length > 0 ? BAND.top + BAND.height : B
  const height = bottom + 48
  const present = ORDER.filter(o => pts.some(p => p.row.outcome === o))
  const excluded = rows.length - pts.length

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      <svg viewBox={`0 0 ${W} ${height}`} style={{ width: '100%', height: 'auto' }} role="img"
        aria-label="Dispersão do BIAS em percentagem do ETa contra o SDI absoluto">
        <rect x={sx(100)} y={T} width={R - sx(100)} height={sy(sdiLimit) - T} fill="#fbe3e3" />
        {band.length > 0 && <rect x={L} y={BAND.top} width={R - L} height={BAND.height} fill="#f1f3f6" />}
        {ticks(xMax, xStep).map(v => (
          <g key={`x${v}`}>
            <line x1={sx(v)} y1={T} x2={sx(v)} y2={bottom} stroke="#eceef1" />
            <text className="tick-x" x={sx(v)} y={bottom + 16} textAnchor="middle" fontSize="11" fill="#666">{v}%</text>
          </g>
        ))}
        {ticks(yMax, yStep).map(v => (
          <g key={`y${v}`}>
            <line x1={L} y1={sy(v)} x2={R} y2={sy(v)} stroke="#eceef1" />
            <text x={L - 8} y={sy(v) + 4} textAnchor="end" fontSize="11" fill="#666">{v}</text>
          </g>
        ))}
        <text x={(sx(100) + R) / 2} y={T + 18} textAnchor="middle" fontSize="11" fill="#9b1c1c" fontWeight={600}>Falha</text>
        <line x1={sx(100)} y1={T} x2={sx(100)} y2={bottom} stroke="#9b1c1c" strokeWidth={1.5} strokeDasharray="4 3" />
        <line x1={L} y1={sy(sdiLimit)} x2={R} y2={sy(sdiLimit)} stroke="#9b1c1c" strokeWidth={1.5} strokeDasharray="4 3" />
        <text x={(L + R) / 2} y={height - 10} textAnchor="middle" fontSize="12" fill="#4a4f57">|BIAS| em % do ETa (100% = limite)</text>
        <text x={14} y={(T + B) / 2} textAnchor="middle" fontSize="12" fill="#4a4f57" transform={`rotate(-90 14 ${(T + B) / 2})`}>|SDI|</text>
        {band.length > 0 && (
          <text textAnchor="end" fontSize="11" fill="#666">
            <tspan x={L - 8} y={BAND.top + 14}>sem SDI</tspan><tspan x={L - 8} dy="13">válido</tspan>
          </text>
        )}
        {pts.map(p => (
          <g key={p.row.result_key_id} data-band={p.y === null || undefined}>
            {/* alvo de toque maior do que a marca */}
            <circle cx={sx(p.x)} cy={cy(p)} r={10} fill="transparent" style={{ cursor: 'pointer' }}
              onMouseEnter={() => setHover(p)} onMouseLeave={() => setHover(null)}
              onClick={() => onPick?.(p.row)} />
            <circle cx={sx(p.x)} cy={cy(p)} r={5} className={`pt ${OUTCOME[p.row.outcome].cls}`} stroke="#fff" strokeWidth={1.5} pointerEvents="none" />
          </g>
        ))}
      </svg>
      <div className="muted" style={{ display: 'flex', flexWrap: 'wrap', gap: '4px 16px', alignItems: 'center' }}>
        {present.map(o => (
          <span key={o} style={{ display: 'inline-flex', gap: 6, alignItems: 'center' }}>
            <svg width="10" height="10" aria-hidden="true"><circle cx="5" cy="5" r="5" className={`pt ${OUTCOME[o].cls}`} /></svg>{OUTCOME[o].label}
          </span>
        ))}
      </div>
      {band.length > 0 && <div className="muted">Sem SDI válido ({band.length}): SDI não publicado, ou grupo com menos de 10 laboratórios. Decide só o BIAS.</div>}
      {excluded > 0 && <div className="muted">Fora do gráfico ({excluded}): sem BIAS ou sem ETa, ou resultado censurado (&lt; ou &gt;).</div>}
      <div className="muted" aria-live="polite" style={{ minHeight: 20 }}>
        {hover ? (
          <span>
            <b>{hover.row.analyte_name}</b> · {hover.row.scheme_code} {hover.row.round_label} {hover.row.sample_label} · BIAS {dec(hover.row.bias_origin === 'calculado' ? roundDec(hover.row.bias_pct, 1) : hover.row.bias_pct, '%')} (ETa {dec(hover.row.eta_pct, '%')}) · SDI {dec(hover.row.sdi_origin === 'calculado' ? roundDec(hover.row.sdi, 2) : hover.row.sdi)}{hover.y === null && hover.row.sdi !== null && ' (não conta: grupo < 10)'} · frente a {hover.row.decision_group ?? '—'} · {OUTCOME[hover.row.outcome].label}
          </span>
        ) : 'Passe o rato sobre um ponto para ver o resultado; clique para abrir o analito.'}
      </div>
    </div>
  )
}
