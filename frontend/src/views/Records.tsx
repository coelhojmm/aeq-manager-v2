// Registos e acções: pendentes de classificação, casos (classificação, acções, fecho, histórico),
// ocorrências/comentários por ensaio e falhas administrativas sem resultado.
import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { ApiError, records, type CaseSummary, type Me, type Pending, type ResultRow, type RoundEvent } from '../api'
import { OUTCOME, sortRounds } from '../format'
import { CATEGORIES, EVENT_EFFECT, EVENT_KIND, STATUS_LABEL } from '../taxonomy'
import { CasePanel } from './CasePanel'

const when = (s: string) => new Date(s).toLocaleString('pt-PT', { dateStyle: 'short', timeStyle: 'short' })
const msg = (e: unknown) => (e instanceof ApiError ? e.message : String(e))

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="fld">{label}{children}</label>
}

/** Resultado a abrir no ecrã da falha para um caso: o primeiro ligado que esteja em falha ou
 *  avaliação técnica (se conhecido na vista actual), senão o primeiro ligado. */
function caseResult(ids: number[] | null | undefined, rows: ResultRow[]): number | undefined {
  if (!ids || ids.length === 0) return undefined
  const bad = new Set(rows.filter(r => r.outcome === 'falha' || r.outcome === 'avaliacao_tecnica').map(r => r.result_key_id))
  return ids.find(id => bad.has(id)) ?? ids[0]
}

interface Props { me: Me; scheme: string | null; rows: ResultRow[]; onChanged: () => void; onTreat?: (id: number) => void }

export function Records({ me, scheme, rows, onChanged, onTreat }: Props) {
  const canWrite = me.perfil !== 'leitura'
  const [pending, setPending] = useState<Pending[]>([])
  const [cases, setCases] = useState<CaseSummary[]>([])
  const [events, setEvents] = useState<RoundEvent[]>([])
  const [open, setOpen] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [tick, setTick] = useState(0)
  const refresh = useCallback(() => { setTick(t => t + 1); onChanged() }, [onChanged])

  useEffect(() => {
    Promise.all([records.pending(), records.cases(), records.roundEvents(scheme ?? undefined)])
      .then(([p, c, e]) => { setPending(p); setCases(c); setEvents(e) })
      .catch(e => setError(msg(e)))
  }, [scheme, tick])

  const rounds = sortRounds(rows.map(r => r.round_label))
  const names = new Map(rows.map(r => [r.analyte_code, r.analyte_name]))
  const admin = cases.filter(c => c.category === 'administrativa/processual')
  const analytical = cases.filter(c => c.category === 'analítica/metodológica')

  async function openFor(p: Pending) {
    try {
      const { id } = await records.openCase({ description: `${names.get(p.analyte_code) ?? p.analyte_code} ${p.round_label} ${p.sample_label}: ${OUTCOME[p.outcome].label}`, result_key_ids: [p.result_key_id] })
      setOpen(id); refresh()
    } catch (e) { setError(msg(e)) }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      {error && <div className="err" role="alert">{error}</div>}
      <div className="kpis">
        <div className="card kpi"><div className="muted">Por classificar</div><div className="v num">{pending.length}</div><div className="muted">falhas / avaliação técnica sem caso</div></div>
        <div className="card kpi"><div className="muted">Casos abertos</div><div className="v num">{cases.filter(c => c.status !== 'fechado').length}</div><div className="muted">de {cases.length}</div></div>
        <div className="card kpi"><div className="muted">Falhas do método (analíticas)</div><div className="v num">{analytical.length}</div><div className="muted">só estas contam como falha do método</div></div>
        <div className="card kpi"><div className="muted">Falhas administrativas</div><div className="v num">{admin.length}</div><div className="muted">registadas e contadas à parte</div></div>
      </div>
      <div className="row">
        <section className="card">
          <h2>Por classificar</h2>
          {pending.length === 0 ? <div className="muted">Nenhum resultado em falha ou em avaliação técnica sem caso aberto.</div> : (
            <table className="t"><thead><tr><th>Programa</th><th>Ronda</th><th>Analito</th><th>Amostra</th><th>Decisão</th><th></th></tr></thead>
              <tbody>{pending.map(p => (
                <tr key={p.result_key_id}><td>{p.scheme_code}</td><td>{p.round_label}</td><td>{names.get(p.analyte_code) ?? p.analyte_code}</td><td>{p.sample_label}</td>
                  <td><span className={`b ${OUTCOME[p.outcome].cls}`} title={p.justification}>{OUTCOME[p.outcome].label}</span></td>
                  <td>{onTreat
                    ? <button className="btn sec" style={{ minHeight: 28 }} onClick={() => onTreat(p.result_key_id)}>Tratar falha</button>
                    : canWrite && <button className="btn sec" style={{ minHeight: 28 }} onClick={() => openFor(p)}>Abrir caso</button>}</td></tr>
              ))}</tbody></table>
          )}
        </section>
        <section className="card">
          <h2>Casos</h2>
          {cases.length === 0 ? <div className="muted">Sem casos.</div> : (
            <table className="t"><thead><tr><th>#</th><th>Descrição</th><th>Categoria</th><th>Estado</th></tr></thead>
              <tbody>{cases.map(c => (
                <tr key={c.id} onClick={() => { const rk = caseResult(c.result_key_ids, rows); if (onTreat && rk) onTreat(rk); else setOpen(c.id) }} style={{ cursor: 'pointer', background: open === c.id ? '#eef5fd' : undefined }}>
                  <td>{c.id}</td><td>{c.description}</td><td>{c.category ?? <span className="dim">por classificar</span>}</td><td>{STATUS_LABEL[c.status] ?? c.status}{c.status === 'accao_definida' && c.n_accoes === 0 && <span className="b fail" style={{ marginLeft: 6 }} title="Estado incoerente: nenhuma acção registada">sem acções</span>}</td></tr>
              ))}</tbody></table>
          )}
        </section>
      </div>
      {open !== null && <CasePanel key={`${open}-${tick}`} id={open} canWrite={canWrite} onChanged={refresh} />}
      <div className="row">
        <RoundEvents scheme={scheme} rounds={rounds} analytes={[...names]} events={events} canWrite={canWrite} onChanged={refresh} />
        {canWrite && scheme && <AdminFailure scheme={scheme} rounds={rounds} onCreated={id => { setOpen(id); refresh() }} />}
      </div>
    </div>
  )
}

function RoundEvents({ scheme, rounds, analytes, events, canWrite, onChanged }: {
  scheme: string | null; rounds: string[]; analytes: [number, string][]; events: RoundEvent[]; canWrite: boolean; onChanged: () => void
}) {
  const [f, setF] = useState({ round_label: rounds.at(-1) ?? '', kind: 'outra', effect: 'so_registo', text: '' })
  const [codes, setCodes] = useState<number[]>([])
  const [error, setError] = useState<string | null>(null)
  async function submit(e: FormEvent) {
    e.preventDefault(); setError(null)
    if (!scheme) return
    try {
      await records.addRoundEvent({ scheme_code: scheme, ...f, analyte_codes: f.effect === 'excluir_analitos' ? codes : undefined })
      setF({ ...f, text: '' }); setCodes([]); onChanged()
    } catch (err) { setError(msg(err)) }
  }
  const name = new Map(analytes)
  return (
    <section className="card">
      <h2>Ocorrências e comentários do ensaio</h2>
      <div className="muted">Registo por ronda (imutável). O efeito declarado é o que o relatório mensal vai aplicar.</div>
      {events.length === 0 ? <div className="muted">Sem registos para este programa.</div> : events.map(ev => (
        <div key={ev.id} style={{ borderLeft: '3px solid #d5d8de', paddingLeft: 8 }}>
          <div style={{ fontSize: 13 }}>{ev.text}</div>
          <div className="muted">{ev.round_label} · {EVENT_KIND[ev.kind]} · {EVENT_EFFECT[ev.effect]}{ev.analyte_codes ? ` (${ev.analyte_codes.map(c => name.get(c) ?? c).join(', ')})` : ''} · {ev.author} · {when(ev.created_at)}</div>
        </div>
      ))}
      {canWrite && scheme && (
        <form onSubmit={submit} style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(160px,1fr))', gap: 8, alignItems: 'end' }}>
          <Field label="Ronda"><select className="in" value={f.round_label} onChange={e => setF({ ...f, round_label: e.target.value })}>{rounds.map(r => <option key={r}>{r}</option>)}</select></Field>
          <Field label="Tipo"><select className="in" value={f.kind} onChange={e => setF({ ...f, kind: e.target.value })}>{Object.entries(EVENT_KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
          <Field label="Efeito"><select className="in" value={f.effect} onChange={e => setF({ ...f, effect: e.target.value })}>{Object.entries(EVENT_EFFECT).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
          {f.effect === 'excluir_analitos' && (
            <Field label="Analitos a excluir">
              <select className="in" multiple size={5} value={codes.map(String)} onChange={e => setCodes([...e.target.selectedOptions].map(o => Number(o.value)))}>
                {analytes.map(([c, n]) => <option key={c} value={c}>{n}</option>)}
              </select>
            </Field>
          )}
          <div style={{ gridColumn: '1 / -1' }}><Field label="Texto"><textarea className="in" rows={2} required minLength={5} value={f.text} onChange={e => setF({ ...f, text: e.target.value })} /></Field></div>
          <button className="btn" type="submit">Registar</button>
        </form>
      )}
      {error && <div className="err" role="alert">{error}</div>}
    </section>
  )
}

function AdminFailure({ scheme, rounds, onCreated }: { scheme: string; rounds: string[]; onCreated: (id: number) => void }) {
  const subs = CATEGORIES['administrativa/processual']
  const [f, setF] = useState({ round_label: rounds.at(-1) ?? '', subcategory: subs[4], description: '' })
  const [error, setError] = useState<string | null>(null)
  async function submit(e: FormEvent) {
    e.preventDefault(); setError(null)
    try {
      const { id } = await records.openCase({ scheme_code: scheme, round_label: f.round_label, category: 'administrativa/processual', subcategory: f.subcategory, description: f.description })
      setF({ ...f, description: '' }); onCreated(id)
    } catch (err) { setError(msg(err)) }
  }
  return (
    <section className="card">
      <h2>Falha administrativa sem resultado</h2>
      <div className="muted">Ex.: esquecimento no envio. Fica registada e contada à parte; não é falha do método.</div>
      <form onSubmit={submit} style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(180px,1fr))', gap: 8, alignItems: 'end' }}>
        <Field label="Ronda"><input className="in" required value={f.round_label} onChange={e => setF({ ...f, round_label: e.target.value })} placeholder="ex.: 25/4" /></Field>
        <Field label="Subcategoria"><select className="in" value={f.subcategory} onChange={e => setF({ ...f, subcategory: e.target.value })}>{subs.map(s => <option key={s}>{s}</option>)}</select></Field>
        <div style={{ gridColumn: '1 / -1' }}><Field label="Descrição"><textarea className="in" rows={2} required minLength={3} value={f.description} onChange={e => setF({ ...f, description: e.target.value })} /></Field></div>
        <button className="btn" type="submit">Abrir caso administrativo</button>
      </form>
      {error && <div className="err" role="alert">{error}</div>}
    </section>
  )
}
