// Tabela de resultados: mostra SEMPRE contra quem se compara (peer ou "todos") e porquê.
import type { ResultRow } from '../api'
import { dec, OUTCOME, roundDec, shownValue } from '../format'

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

export function Results({ rows }: { rows: ResultRow[] }) {
  // Vários resultados por amostra (um por equipamento): a coluna só aparece quando é útil.
  const withInstrument = rows.some(r => r.instrument)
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
              <th className="r">Resultado</th><th className="r">Alvo</th>
              <th className="r">n peer</th><th className="r">n todos</th><th className="r">CV% todos</th>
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
                    <td title={r.instrument_model ?? undefined}>{r.instrument ?? '—'}</td>
                  )}
                  <td className="r num">{shownValue(r)} <span className="dim">{r.unit ?? ''}</span></td>
                  <td className="r num">{dec(r.target_numeric)}</td>
                  <td className={`r num ${usePeer ? 'used' : 'dim'}`}>{peer?.n ?? '—'}</td>
                  <td className={`r num ${useAll ? 'used' : 'dim'}`}>{all?.n ?? '—'}</td>
                  <td className="r num">
                    {dec(all?.cv ?? null)}{r.comparison_flags.length > 0 && <span title={r.comparison_flags.join('; ')}> ⚠</span>}
                  </td>
                  <td><GroupChip row={r} /></td>
                  <td className="r num" title={r.bias_origin ? `BIAS ${r.bias_origin}: ${r.bias_pct}` : undefined}>
                    {shown(r.bias_pct, r.bias_origin, 1)}{r.bias_origin === 'calculado' && <sup className="dim"> calc.</sup>}
                  </td>
                  <td className="r num">{dec(r.eta_pct)}</td>
                  <td className="r num" title={r.sdi_origin ? `SDI ${r.sdi_origin}: ${r.sdi}` : undefined}>
                    {shown(r.sdi, r.sdi_origin, 2)}{r.sdi_origin === 'calculado' && <sup className="dim"> calc.</sup>}
                  </td>
                  <td><span className={`b ${OUTCOME[r.outcome].cls}`} title={r.justification}>{OUTCOME[r.outcome].label}</span></td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}
