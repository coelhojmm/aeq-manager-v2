// "Data tratamento" de cada ensaio (decisão de 16/12/2026): uma data por ensaio, comum a todos
// os analitos; define o mês do relatório mensal e o período do estudo de desempenho.
// Alterar uma data já registada exige motivo; o histórico fica guardado.
import { useEffect, useState } from 'react'
import { ApiError, treatments, type TreatmentDate } from '../api'
import { defaultRef, sortRounds } from '../format'

function Row({ t, canWrite, onSaved }: { t: TreatmentDate; canWrite: boolean; onSaved: () => void }) {
  const [value, setValue] = useState(t.treated_on ?? '')
  const [note, setNote] = useState('')
  const [ref, setRef] = useState(String(t.reference_year ?? defaultRef(t.round_label) ?? ''))
  const [error, setError] = useState<string | null>(null)
  const changing = t.treated_on !== null && (value !== t.treated_on || ref !== String(t.reference_year ?? ''))
  async function save() {
    setError(null)
    try { await treatments.set({ scheme_code: t.scheme_code, round_label: t.round_label, treated_on: value, reference_year: ref ? Number(ref) : undefined, note: note || undefined }); setNote(''); onSaved() }
    catch (e) { setError(e instanceof ApiError ? e.message : String(e)) }
  }
  const dirty = value !== '' && (value !== (t.treated_on ?? '') || ref !== String(t.reference_year ?? ''))
  return (
    <tr>
      <td>{t.scheme_code}</td><td>{t.round_label}</td>
      <td className="r num">{t.results || <span className="dim">por importar</span>}</td>
      <td>
        {canWrite
          ? <input className="in" type="date" aria-label={`Data tratamento ${t.scheme_code} ${t.round_label}`} value={value} onChange={e => setValue(e.target.value)} style={{ maxWidth: 170 }} />
          : (t.treated_on ? new Date(t.treated_on).toLocaleDateString('pt-PT') : null)}
        {!t.treated_on && <span className="b warn" style={{ marginLeft: 8 }}>por tratar</span>}
      </td>
      <td>
        {canWrite
          ? <input className="in num" type="number" min={2000} max={2100} aria-label={`Ano de referência ${t.scheme_code} ${t.round_label}`} value={ref} onChange={e => setRef(e.target.value)} style={{ maxWidth: 90 }} />
          : t.reference_year}
      </td>
      <td>
        {canWrite && changing && <input className="in" placeholder="Motivo da alteração" value={note} onChange={e => setNote(e.target.value)} />}
        {!changing && t.note && <span className="muted">{t.note}</span>}
      </td>
      <td className="muted">{t.set_by ?? ''}{t.changes > 1 ? ` · ${t.changes - 1} alteração(ões)` : ''}</td>
      <td>{canWrite && dirty && <button className="btn sec" style={{ minHeight: 30 }} onClick={save}>Guardar</button>}
        {error && <div className="err" role="alert">{error}</div>}</td>
    </tr>
  )
}

export function TreatmentDates({ canWrite, onChanged }: { canWrite: boolean; onChanged: () => void }) {
  const [rows, setRows] = useState<TreatmentDate[]>([])
  const [tick, setTick] = useState(0)
  useEffect(() => { treatments.list().then(setRows).catch(() => setRows([])) }, [tick])
  const order = sortRounds(rows.map(r => r.round_label))
  const sorted = [...rows].sort((a, b) => a.scheme_code.localeCompare(b.scheme_code) || order.indexOf(a.round_label) - order.indexOf(b.round_label))
  const missing = rows.filter(r => !r.treated_on).length
  return (
    <section className="card">
      <h2>Datas de tratamento dos ensaios</h2>
      <div className="muted">Uma data por ensaio, comum a todos os analitos. A data de tratamento define o mês do relatório; o ano de referência (ano a que o ensaio se refere) agrupa o estudo de desempenho anual.
        {missing > 0 && ` ${missing} ensaio(s) por tratar não entram em nenhum mês.`}</div>
      <table className="t">
        <thead><tr><th>Programa</th><th>Ronda</th><th className="r">Resultados</th><th>Data tratamento</th><th>Ano de referência</th><th>Motivo / nota</th><th>Registado por</th><th></th></tr></thead>
        <tbody>{sorted.map(t => <Row key={`${t.scheme_code}-${t.round_label}-${t.treated_on}-${t.changes}`} t={t} canWrite={canWrite} onSaved={() => { setTick(x => x + 1); onChanged() }} />)}</tbody>
      </table>
    </section>
  )
}
