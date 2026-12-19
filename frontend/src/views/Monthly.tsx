// Relatório mensal do Core: 1 linha por (mês de receção, programa).
// Fora do denominador: educativos, não submetidas, excluídas por ocorrência, por avaliar e
// (política por omissão) não avaliáveis. Só a causa analítica conta como falha do método.
import { Fragment, useEffect, useState } from 'react'
import { ApiError, reports, type Me, type MonthlyRow, type UnassessedPolicy } from '../api'
import { TreatmentDates } from './TreatmentDates'
import { dec, monthLabel } from '../format'


const POLICY: Record<UnassessedPolicy, string> = {
  fora: 'fora do denominador (contados à parte)',
  nao_conforme: 'no denominador, como não conformes',
  conforme: 'no denominador, como conformes',
}

export function Monthly({ me }: { me: Me }) {
  const [version, setVersion] = useState(0)
  const [thisYear] = useState(() => new Date().getFullYear())
  const [year, setYear] = useState<number | null>(thisYear)
  const [policy, setPolicy] = useState<UnassessedPolicy>('fora')
  const [refYear, setRefYear] = useState<number | null>(null)
  const [rows, setRows] = useState<MonthlyRow[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    reports.monthly(year, policy, refYear)
      .then(r => { if (live) { setRows(r); setError(null) } })
      .catch(e => { if (live) setError(e instanceof ApiError ? e.message : String(e)) })
    return () => { live = false }
  }, [year, policy, refYear, version])

  const years = [thisYear, thisYear - 1, thisYear - 2]
  const outCols: [keyof MonthlyRow, string][] = [
    ['nao_submetidas', 'Não submetidas'], ['educativos', 'Educativos'], ['excluidas_ocorrencia', 'Excluídas (ocorrência)'],
    ['por_avaliar', 'Por avaliar'], ['nao_avaliaveis', 'Não avaliáveis'], ['pendentes_avaliacao_tecnica', 'Pendentes (avaliação técnica)'],
  ]
  const causeCols: [keyof MonthlyRow, string][] = [
    ['falha_metodo', 'Analítica (falha do método)'], ['fora_criterio_administrativa', 'Administrativa'],
    ['fora_criterio_externa', 'Externa'], ['fora_criterio_indeterminada', 'Indeterminada'], ['fora_criterio_por_classificar', 'Por classificar'],
  ]

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
    <section className="card">
      <h2>Relatório mensal</h2>
      <div className="muted">
        Cada ensaio conta no mês da sua data de tratamento. Respostas tratadas = denominador.
        Não avaliáveis: {POLICY[policy]}.
      </div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'end' }}>
        <label className="fld">Ano do tratamento
          <select className="in" value={year ?? ''} onChange={e => setYear(e.target.value ? Number(e.target.value) : null)}>
            {years.map(y => <option key={y} value={y}>{y}</option>)}
            <option value="">Todos</option>
          </select>
        </label>
        <label className="fld">Ano de referência
          <select className="in" value={refYear ?? ''} onChange={e => setRefYear(e.target.value ? Number(e.target.value) : null)}>
            <option value="">Todos</option>
            {years.map(y => <option key={y} value={y}>{y}</option>)}
          </select>
        </label>
        <label className="fld">Não avaliáveis
          <select className="in" value={policy} onChange={e => setPolicy(e.target.value as UnassessedPolicy)}>
            {Object.entries(POLICY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <a className="btn sec" style={{ display: 'inline-flex', alignItems: 'center', textDecoration: 'none' }} href={reports.xlsxUrl(year, policy, refYear)}>Exportar Excel</a>
      </div>
      {error && <div className="err" role="alert">{error}</div>}
      {rows && rows.length === 0 && <div className="muted">Sem ensaios tratados no período.</div>}
      {rows && rows.length > 0 && (
        <div className="scroll">
          <table className="t">
            <thead>
              <tr>
                <th rowSpan={2}>Mês (tratamento)</th><th rowSpan={2}>Programa</th><th rowSpan={2}>Ano ref.</th><th rowSpan={2}>Rondas</th>
                <th colSpan={outCols.length} style={{ textAlign: 'center' }}>Fora do denominador</th>
                <th rowSpan={2} className="r">Respostas tratadas</th><th rowSpan={2} className="r">Conformes</th><th rowSpan={2} className="r">% conformes</th>
                <th colSpan={causeCols.length} style={{ textAlign: 'center' }}>Fora do critério, por causa</th>
                <th rowSpan={2} className="r">% sem falha do método</th>
                <th rowSpan={2} className="r">Falhas admin. sem resultado</th>
              </tr>
              <tr>
                {outCols.map(([k, l]) => <th key={k} className="r">{l}</th>)}
                {causeCols.map(([k, l]) => <th key={k} className="r">{l}</th>)}
              </tr>
            </thead>
            <tbody>
              {rows.map(r => (
                <Fragment key={`${r.period}-${r.scheme_code}-${r.reference_year}`}>
                  <tr>
                    <td>{monthLabel(r.period)}</td><td>{r.scheme_code}</td><td className="num">{r.reference_year}</td><td>{r.rounds.join(', ')}</td>
                    {outCols.map(([k]) => <td key={k} className="r num dim">{String(r[k])}</td>)}
                    <td className="r num used">{r.denominador}</td><td className="r num">{r.conformes}</td>
                    <td className="r num">{dec(r.pct_conformes, '%')}</td>
                    {causeCols.map(([k]) => <td key={k} className={`r num ${k === 'falha_metodo' && r.falha_metodo > 0 ? 'used' : ''}`}>{String(r[k])}</td>)}
                    <td className="r num">{dec(r.pct_sem_falha_metodo, '%')}</td>
                    <td className="r num">{r.falhas_administrativas_sem_resultado}</td>
                  </tr>
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
    <TreatmentDates canWrite={me.perfil !== 'leitura'} onChanged={() => setVersion(v => v + 1)} />
    </div>
  )
}
