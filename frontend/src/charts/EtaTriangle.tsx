// Gráfico triângulo do ETa (pedido de 15/12): diferença ao alvo (resultado − alvo, nas unidades
// do analito) contra a concentração-alvo. As rectas ±ETa% × alvo partem da origem e formam o
// "triângulo" de aceitação: um ponto fora dele tem |BIAS| > ETa.
import { useState } from 'react'
import type { ResultRow } from '../api'
import { dec, decisionTarget, shownValue } from '../format'
import { niceMax, trianglePoints, type TrianglePoint } from './geometry'

const W = 600, H = 340, L = 60, R = 584, T = 14, B = 294

export function EtaTriangle({ rows, eta, rounds, unit, highlightId }: { rows: ResultRow[]; eta: number | null; rounds: string[]; unit: string; highlightId?: number }) {
  const [hover, setHover] = useState<TrianglePoint | null>(null)
  const pts = trianglePoints(rows)
  if (pts.length === 0) return <div className="muted">Sem resultados com alvo para desenhar.</div>
  const xMax = niceMax(Math.max(...pts.map(p => p.x)) * 1.1)
  const yNeed = Math.max(...pts.map(p => Math.abs(p.y)), eta ? (eta / 100) * xMax : 0)
  const yMax = niceMax(yNeed * 1.05)
  const sx = (v: number) => L + (v / xMax) * (R - L)
  const sy = (v: number) => T + ((yMax - v) / (2 * yMax)) * (B - T)
  const cls = (r: ResultRow) => (rounds.length <= 3 ? `r${rounds.indexOf(r.round_label) + 1}` : 'r2')
  const xt = [0, 0.25, 0.5, 0.75, 1].map(f => f * xMax)
  const yt = [-1, -0.5, 0, 0.5, 1].map(f => f * yMax)
  const fmt = (v: number) => v === 0 ? '0' : (Math.abs(v) >= 10 ? v.toFixed(0) : Math.abs(v) >= 1 ? v.toFixed(1) : v.toFixed(2)).replace('.', ',').replace(/^-/, '−')
  const k = eta ? eta / 100 : 0
  // Recta +ETa e −ETa até ao fim do eixo x (recortada pelo eixo y se necessário).
  const xEnd = k > 0 ? Math.min(xMax, yMax / k) : xMax

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto' }} role="img"
        aria-label="Gráfico triângulo: diferença ao alvo contra a concentração, com limites mais e menos ETa">
        {eta !== null && (
          <polygon points={`${sx(0)},${sy(0)} ${sx(xEnd)},${sy(k * xEnd)} ${sx(xMax)},${sy(Math.min(yMax, k * xMax))} ${sx(xMax)},${sy(-Math.min(yMax, k * xMax))} ${sx(xEnd)},${sy(-k * xEnd)}`}
            fill="#e3f5e6" />
        )}
        {xt.map(v => (
          <g key={`x${v}`}>
            <line x1={sx(v)} x2={sx(v)} y1={T} y2={B} stroke="#eceef1" />
            <text x={sx(v)} y={B + 16} textAnchor="middle" fontSize="11" fill="#666">{fmt(v)}</text>
          </g>
        ))}
        {yt.map(v => (
          <g key={`y${v}`}>
            <line x1={L} x2={R} y1={sy(v)} y2={sy(v)} stroke={v === 0 ? '#9a9fa7' : '#eceef1'} />
            <text x={L - 8} y={sy(v) + 4} textAnchor="end" fontSize="11" fill="#666">{fmt(v)}</text>
          </g>
        ))}
        {eta !== null && (
          <>
            <line x1={sx(0)} y1={sy(0)} x2={sx(xEnd)} y2={sy(k * xEnd)} stroke="#0b5d17" strokeWidth={1.5} strokeDasharray="4 3" />
            <line x1={sx(0)} y1={sy(0)} x2={sx(xEnd)} y2={sy(-k * xEnd)} stroke="#0b5d17" strokeWidth={1.5} strokeDasharray="4 3" />
            <text x={sx(xEnd) - 4} y={sy(k * xEnd) - 6} textAnchor="end" fontSize="11" fill="#0b5d17">+ETa {String(eta).replace('.', ',')}%</text>
          </>
        )}
        {pts.map(p => (
          <g key={p.row.result_key_id}>
            <circle cx={sx(p.x)} cy={sy(p.y)} r={10} fill="transparent" onMouseEnter={() => setHover(p)} onMouseLeave={() => setHover(null)} />
            <circle cx={sx(p.x)} cy={sy(p.y)} r={5} className={cls(p.row)} stroke="#fff" strokeWidth={1.5} pointerEvents="none" />
            {p.row.result_key_id === highlightId && <circle cx={sx(p.x)} cy={sy(p.y)} r={9} fill="none" stroke="#1f2329" strokeWidth={2} pointerEvents="none" />}
          </g>
        ))}
        <text x={(L + R) / 2} y={H - 8} textAnchor="middle" fontSize="12" fill="#4a4f57">Valor-alvo ({unit})</text>
        <text x={14} y={(T + B) / 2} textAnchor="middle" fontSize="12" fill="#4a4f57" transform={`rotate(-90 14 ${(T + B) / 2})`}>Resultado − alvo ({unit})</text>
      </svg>
      <div className="muted" aria-live="polite" style={{ minHeight: 18 }}>
        {hover
          ? `${hover.row.round_label} ${hover.row.sample_label}: resultado ${shownValue(hover.row)}, alvo ${dec(decisionTarget(hover.row))} (${hover.row.decision_group ?? '—'}), BIAS ${dec(hover.row.bias_pct, '%')}`
          : eta === null ? 'Sem ETa definido para este analito: o triângulo não é desenhado.' : 'Zona verde: |BIAS| ≤ ETa. Passe o rato sobre um ponto para ver o detalhe.'}
      </div>
    </div>
  )
}
