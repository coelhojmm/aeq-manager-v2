import { Fragment } from 'react'
import type { ResultRow } from '../api'
import { DecisionScatter } from '../charts/DecisionScatter'
import { instrumentLabel, shortName } from '../format'
import { compareRounds, effective } from '../rounds'
import { TREATMENT } from '../taxonomy'
import { DecisionBadge, OpenResult } from './DecisionBadge'

interface Props {
  /** Resultados da selecção, e os de todos os programas (para avisar do que a selecção esconde). */
  rows: ResultRow[]; all: ResultRow[]
  scheme: string | null; round: string | null; onShowAll: () => void
  onPick: (r: ResultRow) => void; onTreat?: (id: number) => void
}

/** Só o que ainda pede trabalho: uma falha já tratada sai da lista (continua contada em cima). */
const needsWork = (r: ResultRow) => !!r.treatment && r.treatment !== 'tratada' && effective(r) !== 'aceitavel'
/** «5 por tratar · 9 em tratamento», pela ordem do menu Tratamento; sem os estados a zero. */
const summary = (rows: ResultRow[]) => (['por_tratar', 'em_tratamento', 'aguarda_ronda'] as const)
  .map(t => ({ t, n: rows.filter(r => r.treatment === t).length })).filter(x => x.n > 0)
  .map(x => `${x.n} ${x.t === 'aguarda_ronda' ? 'a aguardar a próxima ronda' : TREATMENT[x.t].label.toLowerCase()}`).join(' · ')

/** Um grupo por programa, ronda e analito; ronda mais recente primeiro, como no menu Tratamento.
 *  Dentro do grupo mantém-se a ordem do servidor (amostra, equipamento). */
function groups(rows: ResultRow[]): { key: string; rows: ResultRow[] }[] {
  const out = new Map<string, ResultRow[]>()
  for (const r of rows) {
    const key = `${r.scheme_code}|${r.round_label}|${r.analyte_code}`
    out.set(key, [...(out.get(key) ?? []), r])
  }
  return [...out].map(([key, g]) => ({ key, rows: g })).sort(({ rows: [a] }, { rows: [b] }) =>
    compareRounds(b.round_label, a.round_label) || a.scheme_code.localeCompare(b.scheme_code, 'pt', { numeric: true })
    || a.analyte_name.localeCompare(b.analyte_name, 'pt'))
}

export function Overview({ rows, all, scheme, round, onShowAll, onPick, onTreat }: Props) {
  const count = (o: string) => rows.filter(r => r.outcome === o).length
  const evaluable = rows.length - count('nao_avaliavel') - count('pendente_eta')
  const vsAll = rows.filter(r => r.decision_group === 'todos').length
  const treated = (o: string) => rows.filter(r => r.outcome === o && r.treatment === 'tratada').length
  const rounds = new Set(rows.map(r => `${r.scheme_code}|${r.round_label}`)).size
  const kpis = [
    { label: 'Resultados', value: rows.length, sub: `${rounds} ronda(s) · ${vsAll} frente a "todos"` },
    { label: 'Aceitáveis', value: count('aceitavel'), sub: `de ${evaluable} avaliáveis` },
    { label: 'Falhas (critério do departamento)', value: count('falha'), sub: count('falha') ? `${treated('falha')} já tratada(s)` : 'nenhuma' },
    { label: 'Requer avaliação técnica', value: count('avaliacao_tecnica'), sub: count('avaliacao_tecnica') ? `${treated('avaliacao_tecnica')} já decidida(s)` : 'grupo < 10 e |BIAS| > ETa' },
    { label: 'Não avaliáveis / sem ETa', value: count('nao_avaliavel') + count('pendente_eta'), sub: 'faltam dados publicados ou ETa' },
  ]
  const attention = rows.filter(needsWork)
  const shown = new Set(rows.map(r => r.result_key_id))
  const hidden = all.filter(r => needsWork(r) && !shown.has(r.result_key_id))
  const where = round ? `${scheme} ${round}` : scheme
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
          <DecisionScatter rows={rows} onPick={onPick} />
        </section>
        <section className="card">
          <h2>A precisar de atenção</h2>
          {attention.length > 0 && <div className="muted">{summary(attention)}</div>}
          {hidden.length > 0 && (
            <div className="rep-warn" role="status">
              {attention.length === 0 && <>Nada por concluir em {where}. </>}Fora desta selecção: {summary(hidden)}.{' '}
              <button type="button" className="lnkbtn" onClick={onShowAll}>Ver todos os programas</button>
            </div>
          )}
          {attention.length === 0
            ? hidden.length === 0 && <div className="muted">Nada por concluir em nenhum programa.</div>
            : (
              <table className="t nosticky att">
                <thead><tr><th>{scheme ? 'Ronda' : 'Ensaio'}</th><th>Analito</th><th>Amostra</th><th>Decisão e tratamento</th><th></th></tr></thead>
                <tbody>
                  {groups(attention).map(g => (
                    <Fragment key={g.key}>
                      {g.rows.map((r, i) => (
                        <tr key={r.result_key_id} className={i === g.rows.length - 1 ? 'end' : undefined}>
                          {i === 0 && <>
                            <td className="grp" rowSpan={g.rows.length}>{!scheme && <><b>{r.scheme_code}</b> </>}{r.round_label}</td>
                            <td className="grp" rowSpan={g.rows.length}>{shortName(r.analyte_name)}{g.rows.length > 1 && <div className="muted">{g.rows.length} resultados</div>}</td>
                          </>}
                          <td>{r.sample_label}{(r.instrument || r.instrument_declared) && <div className="muted">{instrumentLabel(r)}</div>}</td>
                          <td><DecisionBadge r={r} /><div className="muted">{r.justification}</div></td>
                          <td>{onTreat && <OpenResult r={r} onOpen={onTreat} name={`${r.scheme_code} ${shortName(r.analyte_name)} ${r.round_label} ${r.sample_label}${r.instrument || r.instrument_declared ? ` ${instrumentLabel(r)}` : ''}`} />}</td>
                        </tr>
                      ))}
                    </Fragment>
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
