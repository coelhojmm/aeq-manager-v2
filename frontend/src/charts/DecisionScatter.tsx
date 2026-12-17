// Critério duplo do departamento: |BIAS| em % do ETa (x) contra |SDI| (y).
// Zona de falha (alvo de consenso, grupo ≥ 10): x > 100 % e y > limite do SDI.
// A geometria usa números (só desenho); a decisão vem SEMPRE do backend (campo outcome).
import { useState } from 'react'
import type { ResultRow } from '../api'
import { dec, OUTCOME, roundDec } from '../format'
import { scatterPoints, type ScatterPoint } from './geometry'

const W = 600, H = 380, L = 56, R = 584, T = 16, B = 332

function ticks(max: number, step: number): number[] {
  const t: number[] = []
  for (let v = 0; v <= max + 1e-9; v += step) t.push(Math.round(v * 100) / 100)
  return t
}

interface Props { rows: ResultRow[]; rounds: string[]; sdiLimit?: number; onPick?: (r: ResultRow) => void }

export function DecisionScatter({ rows, rounds, sdiLimit = 3, onPick }: Props) {
  const [hover, setHover] = useState<ScatterPoint | null>(null)
  const pts = scatterPoints(rows)
  const xMax = Math.max(150, Math.ceil(Math.max(0, ...pts.map(p => p.x)) / 25) * 25)
  const yMax = Math.max(4, Math.ceil(Math.max(0, ...pts.map(p => p.y))))
  const sx = (v: number) => L + (v / xMax) * (R - L)
  const sy = (v: number) => B - (v / yMax) * (B - T)
  // Cor por ronda só com ≤ 3 rondas (rampa sequencial validada); acima disso, uma só cor.
  const byRound = rounds.length <= 3
  const cls = (r: ResultRow) => (byRound ? `r${rounds.indexOf(r.round_label) + 1}` : 'r2')
  const excluded = rows.length - pts.length

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto' }} role="img"
        aria-label="Dispersão do BIAS em percentagem do ETa contra o SDI absoluto">
        <rect x={sx(100)} y={T} width={R - sx(100)} height={sy(sdiLimit) - T} fill="#fbe3e3" />
        <text x={(sx(100) + R) / 2} y={T + 18} textAnchor="middle" fontSize="11" fill="#9b1c1c" fontWeight={600}>Falha</text>
        {ticks(xMax, 25).map(v => (
          <g key={`x${v}`}>
            <line x1={sx(v)} y1={T} x2={sx(v)} y2={B} stroke="#eceef1" />
            <text x={sx(v)} y={B + 16} textAnchor="middle" fontSize="11" fill="#666">{v}%</text>
          </g>
        ))}
        {ticks(yMax, 1).map(v => (
          <g key={`y${v}`}>
            <line x1={L} y1={sy(v)} x2={R} y2={sy(v)} stroke="#eceef1" />
            <text x={L - 8} y={sy(v) + 4} textAnchor="end" fontSize="11" fill="#666">{v}</text>
          </g>
        ))}
        <line x1={sx(100)} y1={T} x2={sx(100)} y2={B} stroke="#9b1c1c" strokeWidth={1.5} strokeDasharray="4 3" />
        <line x1={L} y1={sy(sdiLimit)} x2={R} y2={sy(sdiLimit)} stroke="#9b1c1c" strokeWidth={1.5} strokeDasharray="4 3" />
        <text x={(L + R) / 2} y={H - 10} textAnchor="middle" fontSize="12" fill="#4a4f57">|BIAS| em % do ETa (100% = limite)</text>
        <text x={14} y={(T + B) / 2} textAnchor="middle" fontSize="12" fill="#4a4f57" transform={`rotate(-90 14 ${(T + B) / 2})`}>|SDI|</text>
        {pts.map(p => (
          <g key={p.row.result_key_id}>
            {/* alvo de toque maior do que a marca */}
            <circle cx={sx(p.x)} cy={sy(p.y)} r={10} fill="transparent" style={{ cursor: 'pointer' }}
              onMouseEnter={() => setHover(p)} onMouseLeave={() => setHover(null)}
              onClick={() => onPick?.(p.row)} />
            <circle cx={sx(p.x)} cy={sy(p.y)} r={5} className={cls(p.row)} stroke="#fff" strokeWidth={1.5} pointerEvents="none" />
          </g>
        ))}
      </svg>
      <div className="muted" style={{ display: 'flex', flexWrap: 'wrap', gap: 16, alignItems: 'center' }}>
        {byRound && rounds.map((r, i) => (
          <span key={r} style={{ display: 'inline-flex', gap: 6, alignItems: 'center' }}>
            <svg width="10" height="10" aria-hidden="true"><circle cx="5" cy="5" r="5" className={`r${i + 1}`} /></svg>Ronda {r}
          </span>
        ))}
        {excluded > 0 && <span>{excluded} resultado(s) sem BIAS, SDI ou ETa não aparecem no gráfico.</span>}
      </div>
      <div className="muted" aria-live="polite" style={{ minHeight: 20 }}>
        {hover ? (
          <span>
            <b>{hover.row.analyte_name}</b> · {hover.row.round_label} {hover.row.sample_label} · BIAS {dec(hover.row.bias_origin === 'calculado' ? roundDec(hover.row.bias_pct, 1) : hover.row.bias_pct, '%')} (ETa {dec(hover.row.eta_pct, '%')}) · SDI {dec(hover.row.sdi_origin === 'calculado' ? roundDec(hover.row.sdi, 2) : hover.row.sdi)} · frente a {hover.row.decision_group ?? '—'} · {OUTCOME[hover.row.outcome].label}
          </span>
        ) : 'Passe o rato sobre um ponto para ver o resultado; clique para abrir o analito.'}
      </div>
    </div>
  )
}
