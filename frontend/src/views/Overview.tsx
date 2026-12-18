import type { ResultRow } from '../api'
import { DecisionScatter } from '../charts/DecisionScatter'
import { OUTCOME } from '../format'

const TREATABLE = new Set(['falha', 'avaliacao_tecnica'])

export function Overview({ rows, rounds, onPick, onTreat }: { rows: ResultRow[]; rounds: string[]; onPick: (r: ResultRow) => void; onTreat?: (id: number) => void }) {
  const count = (o: string) => rows.filter(r => r.outcome === o).length
  const evaluable = rows.length - count('nao_avaliavel') - count('pendente_eta')
  const vsAll = rows.filter(r => r.decision_group === 'todos').length
  const kpis = [
    { label: 'Resultados', value: rows.length, sub: `${rounds.length} ronda(s) · ${vsAll} frente a "todos"` },
    { label: 'Aceitáveis', value: count('aceitavel'), sub: `de ${evaluable} avaliáveis` },
    { label: 'Falhas (critério do departamento)', value: count('falha'), sub: 'antes da classificação da causa' },
    { label: 'Requer avaliação técnica', value: count('avaliacao_tecnica'), sub: 'grupo < 10 e |BIAS| > ETa' },
    { label: 'Não avaliáveis / sem ETa', value: count('nao_avaliavel') + count('pendente_eta'), sub: 'faltam dados publicados ou ETa' },
  ]
  const attention = rows.filter(r => r.outcome !== 'aceitavel')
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
            ? <div className="muted">Nenhum resultado fora de "aceitável" na selecção actual.</div>
            : (
              <table className="t">
                <thead><tr><th>Analito</th><th>Ronda</th><th>Amostra</th><th>Decisão</th><th>Motivo</th></tr></thead>
                <tbody>
                  {attention.map(r => (
                    <tr key={r.result_key_id}>
                      <td>{r.analyte_name}</td><td>{r.round_label}</td><td>{r.sample_label}</td>
                      <td><span className={`b ${OUTCOME[r.outcome].cls}`}>{OUTCOME[r.outcome].label}</span>{onTreat && TREATABLE.has(r.outcome) && <> <button className="btn sec" style={{ minHeight: 26, padding: '0 8px' }} onClick={() => onTreat(r.result_key_id)}>Tratar falha</button></>}</td>
                      <td className="muted">{r.justification}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
        </section>
      </div>
    </div>
  )
}
