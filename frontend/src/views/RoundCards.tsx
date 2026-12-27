// Cartões das últimas rondas de um analito (menu Analito, 22/12/2026): um cartão por ronda, da
// mais recente para a mais antiga, com a decisão mais grave no topo e uma linha por resultado.
import type { ResultRow } from '../api'
import { absNum, dec, decisionTarget, instrumentLabel, OUTCOME, shownMetric, shownValue } from '../format'
import { TREATMENT } from '../taxonomy'
import { effective, worst, type Round } from '../rounds'

/** Posição do BIAS% no intervalo −ETa a +ETa (só desenho; a decisão vem do servidor). */
function EtaBar({ r }: { r: ResultRow }) {
  const eta = absNum(r.eta_pct)
  if (r.bias_pct === null || !eta) return <span className="muted">—</span>
  const x = Math.max(-1, Math.min(1, Number(r.bias_pct) / eta))
  return (
    <span className="etabar" role="img" aria-label={`BIAS ${shownMetric(r.bias_pct, r.bias_origin, 1)}% para um ETa de ${dec(r.eta_pct)}%`}>
      <i className={OUTCOME[effective(r)].cls} style={{ left: `${50 + x * 48}%` }} />
    </span>
  )
}

interface Props { rounds: Round[]; dates: Map<string, string | null>; showInst: boolean; selected: number | null; onSelect: (id: number) => void; originKey?: string; onTreat?: (id: number) => void }

export function RoundCards({ rounds, dates, showInst, selected, onSelect, originKey, onTreat }: Props) {
  return (
    <div className="rounds">
      {rounds.map(g => {
        const w = worst(g.rows)
        const n = g.rows.filter(r => effective(r) === w).length
        const treated = dates.get(g.key)
        const units = [...new Set(g.rows.map(r => r.unit).filter(Boolean))].join(' / ')
        const toTreat = g.rows.filter(r => r.treatment && r.outcome !== 'aceitavel')
        return (
          <article key={g.key} className={`round ${g.key === originKey ? 'origin' : ''}`} aria-label={`${g.scheme} ${g.label}`}>
            <div className="round-h">
              <span><strong>{g.label}</strong> <span className="muted">{g.scheme} · {treated ? treated.split('-').reverse().join('/') : 'sem data de tratamento'}{units && ` · ${units}`}</span>{g.key === originKey && <> <span className="chip" title="Ronda de onde abriu este analito">origem</span></>}</span>
              <span className={`b ${OUTCOME[w].cls}`}>{w === 'avaliacao_tecnica' ? 'Aval. técnica' : OUTCOME[w].label}{w !== 'aceitavel' && g.rows.length > 1 && ` (${n} de ${g.rows.length})`}</span>
            </div>
            <div style={{ overflowX: 'auto' }}>
              <table className="t nosticky">
                <thead><tr><th>Amostra</th>{showInst && <th>Equip.</th>}<th className="r">Lab.</th><th className="r">Alvo</th><th className="r">SDI</th><th className="r">BIAS%</th><th>BIAS/ETa</th></tr></thead>
                <tbody>
                  {g.rows.map(r => (
                    <tr key={r.result_key_id} className={`click ${effective(r) === 'falha' ? 'bad' : ''} ${selected === r.result_key_id ? 'sel' : ''}`} onClick={() => onSelect(r.result_key_id)}>
                      <td><button type="button" className="lnkbtn" aria-label={`Ver detalhe de ${g.label} ${r.sample_label}${showInst ? ` ${instrumentLabel(r)}` : ''}`}
                        onClick={e => { e.stopPropagation(); onSelect(r.result_key_id) }}>{r.sample_label}</button></td>
                      {showInst && <td>{instrumentLabel(r).replace(/^cobas\s+/i, '')}</td>}
                      <td className="r num used">{shownValue(r)}</td>
                      <td className="r num">{dec(decisionTarget(r))}</td>
                      <td className="r num">{shownMetric(r.sdi, r.sdi_origin, 2)}</td>
                      <td className="r num bias">{shownMetric(r.bias_pct, r.bias_origin, 1)}</td>
                      <td><EtaBar r={r} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {onTreat && toTreat.length > 0 && (
              <div className="round-f">
                {toTreat.map(r => <button key={r.result_key_id} type="button" className="lnkbtn" onClick={() => onTreat(r.result_key_id)}>{TREATMENT[r.treatment!].action} {r.sample_label}{showInst && ` ${instrumentLabel(r)}`} <span className="muted">({TREATMENT[r.treatment!].label.toLowerCase()})</span></button>)}
              </div>
            )}
          </article>
        )
      })}
    </div>
  )
}
