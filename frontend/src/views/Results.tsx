// Tabela de resultados: mostra SEMPRE contra quem se compara (peer ou "todos") e porquê.
import type { GroupLiteral, ResultRow } from '../api'
import { dec, decisionTarget, OUTCOME, roundDec, shownValue } from '../format'
import { instrumentLabel, instrumentTitle } from '../format'

// Valores calculados pela aplicação mostram-se arredondados (exacto no título da célula).
function shown(value: string | null, origin: string | null, places: number): string {
  return dec(origin === 'calculado' ? roundDec(value, places) : value)
}

function GroupChip({ row }: { row: ResultRow }) {
  if (row.decision_group === 'peer') return <span className="chip">peer</span>
  if (row.decision_group === 'todos') return <span className="chip all">todos</span>
  // Analitos que o laboratório decidiu nunca comparar com «todos» (cTnI, RDW): assinalado.
  const soPeer = row.comparison_flags.find(f => f.startsWith('Só frente ao peer group'))
  if (soPeer) return <span className="chip peeronly" title={`${soPeer}. ${row.comparison_reason}`}>só peer</span>
  return <span className="chip none">sem grupo válido</span>
}

/**
 * Estatísticas de um grupo de comparação numa só célula: média em cima, SD (CV%) e n por baixo.
 * O grupo usado na decisão fica a negrito; o outro a cinzento. Valores tal como publicados.
 */
function GroupCell({ g, used, cv = false, flag = null }: {
  g: GroupLiteral | null | undefined; used: boolean; cv?: boolean; flag?: string | null
}) {
  if (!g || (!g.x && !g.n)) return <td className="r num dim">—</td>
  const parts = [g.sd ? `SD ${dec(g.sd)}` : null, cv && g.cv ? `CV ${dec(g.cv)}%` : null, g.n ? `n ${g.n}` : null]
    .filter(Boolean).join(' · ')
  return (
    <td className={`r num grp ${used ? 'used' : 'dim'}`}>
      <div>{dec(g.x ?? null)}{flag && <span title={flag}> ⚠</span>}</div>
      <div className="sub">{parts}</div>
    </td>
  )
}

const TREATABLE = new Set(['falha', 'avaliacao_tecnica'])

export function Results({ rows, onTreat }: { rows: ResultRow[]; onTreat?: (id: number) => void }) {
  // Vários resultados por amostra (um por equipamento): a coluna só aparece quando é útil.
  const withInstrument = rows.some(r => r.instrument || r.instrument_declared)
  return (
    <section className="card">
      <h2>Resultados</h2>
      <div className="muted">
        "Frente a" indica o grupo usado na decisão: peer se n ≥ 10; senão "todos" (All methods) se n ≥ 10, com BIAS e SDI calculados pela aplicação.
        Os valores do grupo não usado aparecem a cinzento.
      </div>
      <div className="scroll">
        <table className="t">
          <thead>
            <tr>
              <th>Analito</th><th>Ronda</th><th>Amostra</th>
              {withInstrument && <th>Equipamento</th>}
              <th className="r">Resultado</th><th className="r" title="Alvo do grupo usado na decisão: peer (alvo do organizador) ou «todos» (média de todos os métodos)">Alvo</th>
              <th className="r" title="Média do peer group; por baixo, desvio-padrão e n">Peer group<div className="sub">média · SD · n</div></th>
              <th className="r" title="Média de todos os métodos (All methods); por baixo, desvio-padrão, CV% e n">Todos os métodos<div className="sub">média · SD · CV% · n</div></th>
              <th>Frente a</th>
              <th className="r">BIAS%</th><th className="r">ETa%</th><th className="r">SDI</th>
              <th>Decisão</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(r => {
              const peer = r.metrics_literal.peer, all = r.metrics_literal.all
              const usePeer = r.decision_group === 'peer', useAll = r.decision_group === 'todos'
              return (
                <tr key={r.result_key_id} title={r.comparison_reason}>
                  <td>{r.analyte_name}</td>
                  <td>{r.round_label}</td>
                  <td>{r.sample_label}</td>
                  {withInstrument && (
                    <td title={instrumentTitle(r)}>{instrumentLabel(r)}</td>
                  )}
                  <td className="r num">{shownValue(r)} <span className="dim">{r.unit ?? ''}</span></td>
                  <td className="r num">{dec(decisionTarget(r))}</td>
                  <GroupCell g={peer} used={usePeer} />
                  <GroupCell g={all} used={useAll} cv
                    flag={r.comparison_flags.length > 0 ? r.comparison_flags.join('; ') : null} />
                  <td><GroupChip row={r} /></td>
                  <td className="r num" title={r.bias_origin ? `BIAS ${r.bias_origin}: ${r.bias_pct}` : undefined}>
                    {shown(r.bias_pct, r.bias_origin, 1)}{r.bias_origin === 'calculado' && <sup className="dim"> calc.</sup>}
                  </td>
                  <td className="r num">{dec(r.eta_pct)}</td>
                  <td className="r num" title={r.sdi_origin ? `SDI ${r.sdi_origin}: ${r.sdi}` : undefined}>
                    {shown(r.sdi, r.sdi_origin, 2)}{r.sdi_origin === 'calculado' && <sup className="dim"> calc.</sup>}
                  </td>
                  <td><span className={`b ${OUTCOME[r.outcome].cls}`} title={r.justification}>{OUTCOME[r.outcome].label}</span>{r.final_outcome && <span className="muted" title="Decisão final após avaliação técnica"> → {r.final_outcome === 'aceitavel' ? 'Aceitável' : r.final_outcome === 'falha' ? 'Falha' : 'Não avaliável'}</span>}{onTreat && TREATABLE.has(r.outcome) && <> <button className="btn sec" style={{ minHeight: 26, padding: '0 8px' }} onClick={() => onTreat(r.result_key_id)}>Tratar falha</button></>}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}
