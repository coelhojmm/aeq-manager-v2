import type { ResultRow } from '../api'
import { DecisionScatter } from '../charts/DecisionScatter'
import { instrumentLabel } from '../format'
import { effective } from '../rounds'
import { DecisionBadge, OpenResult } from './DecisionBadge'


export function Overview({ rows, rounds, onPick, onTreat }: { rows: ResultRow[]; rounds: string[]; onPick: (r: ResultRow) => void; onTreat?: (id: number) => void }) {
  const count = (o: string) => rows.filter(r => r.outcome === o).length
  const evaluable = rows.length - count('nao_avaliavel') - count('pendente_eta')
  const vsAll = rows.filter(r => r.decision_group === 'todos').length
  const treated = (o: string) => rows.filter(r => r.outcome === o && r.treatment === 'tratada').length
  const kpis = [
    { label: 'Resultados', value: rows.length, sub: `${rounds.length} ronda(s) · ${vsAll} frente a "todos"` },
    { label: 'Aceitáveis', value: count('aceitavel'), sub: `de ${evaluable} avaliáveis` },
    { label: 'Falhas (critério do departamento)', value: count('falha'), sub: count('falha') ? `${treated('falha')} já tratada(s)` : 'nenhuma' },
    { label: 'Requer avaliação técnica', value: count('avaliacao_tecnica'), sub: count('avaliacao_tecnica') ? `${treated('avaliacao_tecnica')} já decidida(s)` : 'grupo < 10 e |BIAS| > ETa' },
    { label: 'Não avaliáveis / sem ETa', value: count('nao_avaliavel') + count('pendente_eta'), sub: 'faltam dados publicados ou ETa' },
  ]
  // Só o que ainda pede trabalho: uma falha já tratada sai desta lista (continua contada em cima).
  const attention = rows.filter(r => r.treatment && r.treatment !== 'tratada' && effective(r) !== 'aceitavel')
  const done = rows.filter(r => r.treatment === 'tratada' && r.outcome !== 'aceitavel').length
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div className="kpis">
        {kpis.map(k => (
          <div key={k.label} className="card kpi">
            <div className="muted" style={{ fontWeight: 500 }}>{k.label}</div>
            <div className="v num">{k.value}</div>
            <div className="muted">{k.sub}</div>
          </div>
        ))}
      </div>
      <div className="row">
        <section className="card">
          <h2>Critério duplo do departamento</h2>
          <div className="muted">Cada ponto é um resultado. Com alvo de consenso e grupo ≥ 10 laboratórios, só há falha no quadrante vermelho: |BIAS| acima do ETa e |SDI| acima de 3,0.</div>
          <DecisionScatter rows={rows} rounds={rounds} onPick={onPick} />
        </section>
        <section className="card">
          <h2>A precisar de atenção</h2>
          {attention.length === 0
            ? <div className="muted">Nada por tratar na selecção actual.</div>
            : (
              <table className="t">
                <thead><tr><th>Analito</th><th>Ronda</th><th>Amostra</th><th>Decisão e tratamento</th><th></th></tr></thead>
                <tbody>
                  {attention.map(r => (
                    <tr key={r.result_key_id}>
                      <td>{r.analyte_name}</td><td>{r.round_label}</td><td>{r.sample_label}{(r.instrument || r.instrument_declared) && <div className="muted">{instrumentLabel(r)}</div>}</td>
                      <td><DecisionBadge r={r} /><div className="muted">{r.justification}</div></td>
                      <td>{onTreat && <OpenResult r={r} onOpen={onTreat} name={`${r.analyte_name} ${r.round_label} ${r.sample_label}`} />}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          {done > 0 && <div className="muted">{done} resultado(s) já tratado(s): ver em «Tratamento», separador «Concluídas».</div>}
        </section>
      </div>
    </div>
  )
}
