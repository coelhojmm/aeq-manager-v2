// Registos e acções: pendentes de classificação, casos (classificação, acções, fecho, histórico),
// ocorrências/comentários por ensaio e falhas administrativas sem resultado.
import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { ApiError, records, type CaseDetail, type CaseSummary, type Me, type Pending, type ResultRow, type RoundEvent } from '../api'
import { OUTCOME, sortRounds } from '../format'
import { ACTION_KIND, CATEGORIES, EVENT_EFFECT, EVENT_KIND, STATUS_LABEL, statusAllowed } from '../taxonomy'

const when = (s: string) => new Date(s).toLocaleString('pt-PT', { dateStyle: 'short', timeStyle: 'short' })
const msg = (e: unknown) => (e instanceof ApiError ? e.message : String(e))

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="fld">{label}{children}</label>
}

interface Props { me: Me; scheme: string | null; rows: ResultRow[]; onChanged: () => void }

export function Records({ me, scheme, rows, onChanged }: Props) {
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
                  <td>{canWrite && <button className="btn sec" style={{ minHeight: 28 }} onClick={() => openFor(p)}>Abrir caso</button>}</td></tr>
              ))}</tbody></table>
          )}
        </section>
        <section className="card">
          <h2>Casos</h2>
          {cases.length === 0 ? <div className="muted">Sem casos.</div> : (
            <table className="t"><thead><tr><th>#</th><th>Descrição</th><th>Categoria</th><th>Estado</th></tr></thead>
              <tbody>{cases.map(c => (
                <tr key={c.id} onClick={() => setOpen(c.id)} style={{ cursor: 'pointer', background: open === c.id ? '#eef5fd' : undefined }}>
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

function CasePanel({ id, canWrite, onChanged }: { id: number; canWrite: boolean; onChanged: () => void }) {
  const [c, setC] = useState<CaseDetail | null>(null)
  const [form, setForm] = useState<Record<string, string>>({})
  const [action, setAction] = useState({ kind: 'correctiva', description: '', owner: '' })
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    records.case(id).then(x => {
      setC(x)
      setForm({ category: x.category ?? '', subcategory: x.subcategory ?? '', root_cause: x.root_cause ?? '', patient_impact: x.patient_impact ?? '', status: x.status })
    }).catch(e => setError(msg(e)))
  }, [id])

  async function run(f: () => Promise<unknown>) {
    setError(null)
    try { await f(); onChanged() } catch (e) { setError(msg(e)) }
  }
  if (!c) return <div className="card muted">{error ?? 'A carregar…'}</div>
  const closed = c.status === 'fechado'
  const editable = canWrite && !closed
  const subs = CATEGORIES[form.category] ?? []

  return (
    <section className="card" aria-label={`Caso ${c.id}`}>
      <h2>Caso #{c.id} · {STATUS_LABEL[c.status]}</h2>
      <div className="muted">{c.description} · aberto por {c.opened_by} em {when(c.opened_at)}{c.scheme_code ? ` · ensaio ${c.scheme_code} ${c.round_label}` : ''}{closed ? ` · fechado por ${c.closed_by} em ${when(c.closed_at!)}` : ''}</div>
      <form onSubmit={(e: FormEvent) => { e.preventDefault(); run(() => records.updateCase(id, {
        status: form.status === 'fechado' ? undefined : form.status, category: form.category || undefined,
        subcategory: form.subcategory || undefined, root_cause: form.root_cause || undefined, patient_impact: form.patient_impact || undefined })) }}
        style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(220px,1fr))', gap: 10 }}>
        <Field label="Categoria (nível 1)">
          <select className="in" disabled={!editable} value={form.category} onChange={e => setForm({ ...form, category: e.target.value, subcategory: '' })}>
            <option value="">— por classificar —</option>
            {Object.keys(CATEGORIES).map(k => <option key={k}>{k}</option>)}
          </select>
        </Field>
        <Field label="Subcategoria (proposta)">
          <select className="in" disabled={!editable || subs.length === 0} value={form.subcategory} onChange={e => setForm({ ...form, subcategory: e.target.value })}>
            <option value="">—</option>{subs.map(s => <option key={s}>{s}</option>)}
          </select>
        </Field>
        <Field label="Estado">
          <select className="in" disabled={!editable} value={form.status} onChange={e => setForm({ ...form, status: e.target.value })}>
            {Object.entries(STATUS_LABEL).filter(([k]) => k !== 'fechado' || closed).map(([k, v]) => <option key={k} value={k} disabled={k !== c.status && !statusAllowed(k, c.accoes)}>{v}{k !== c.status && !statusAllowed(k, c.accoes) ? (k === 'accao_definida' ? ' (registe uma acção)' : ' (conclua uma acção)') : ''}</option>)}
          </select>
        </Field>
        <Field label="Causa provável"><textarea className="in" rows={2} disabled={!editable} value={form.root_cause} onChange={e => setForm({ ...form, root_cause: e.target.value })} /></Field>
        <Field label="Impacto nos doentes (obrigatório se analítica)"><textarea className="in" rows={2} disabled={!editable} value={form.patient_impact} onChange={e => setForm({ ...form, patient_impact: e.target.value })} /></Field>
        {editable && <div style={{ alignSelf: 'end' }}><button className="btn" type="submit">Guardar classificação</button></div>}
      </form>

      <h3 style={{ margin: '8px 0 0', fontSize: 13 }}>Acções</h3>
      {c.accoes.length === 0 && <div className="muted">Sem acções.</div>}
      {c.status === 'accao_definida' && c.accoes.length === 0 && <div role="alert" className="err">Estado «Acção definida» sem nenhuma acção registada: registe a acção ou corrija o estado.</div>}
      {c.accoes.length > 0 && (
        <table className="t" aria-label="Acções do caso">
          <thead><tr><th>Tipo</th><th>Descrição</th><th>Responsável</th><th>Estado</th><th>Eficácia</th></tr></thead>
          <tbody>{c.accoes.map(a => (
            <tr key={a.id}>
              <td>{ACTION_KIND[a.kind]}</td><td>{a.description}</td><td>{a.owner}</td>
              <td>{a.done_at
                ? <span className="b ok">Concluída {when(a.done_at)}</span>
                : <>
                    <span className="b warn">Por concluir</span>
                    {editable && <> <button className="btn sec" style={{ minHeight: 28 }} onClick={() => run(() => records.doneAction(a.id, null))}>Marcar como concluída</button></>}
                  </>}</td>
              <td>{a.effective === true ? <span className="b ok">Eficaz</span>
                : a.effective === false ? <span className="b fail">Não eficaz</span>
                : !a.done_at ? <span className="dim">—</span>
                : <>
                    <span className="dim">por verificar</span>
                    {editable && <> <button className="btn sec" style={{ minHeight: 28 }} onClick={() => run(() => records.verifyAction(a.id, true))}>Eficaz</button>
                      {' '}<button className="btn sec" style={{ minHeight: 28 }} onClick={() => run(() => records.verifyAction(a.id, false))}>Não eficaz</button></>}
                  </>}</td>
            </tr>
          ))}</tbody>
        </table>
      )}
      {editable && (
        <form onSubmit={(e: FormEvent) => { e.preventDefault(); run(() => records.addAction(id, action)) }} style={{ display: 'grid', gridTemplateColumns: '160px 1fr 180px auto', gap: 8, alignItems: 'end' }}>
          <Field label="Tipo"><select className="in" value={action.kind} onChange={e => setAction({ ...action, kind: e.target.value })}>{Object.entries(ACTION_KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
          <Field label="Descrição"><input className="in" required minLength={3} value={action.description} onChange={e => setAction({ ...action, description: e.target.value })} /></Field>
          <Field label="Responsável"><input className="in" required value={action.owner} onChange={e => setAction({ ...action, owner: e.target.value })} /></Field>
          <button className="btn sec" type="submit">Adicionar acção</button>
        </form>
      )}
      {editable && (
        <div className="card" style={{ background: '#f7f8fa' }} aria-label="Requisitos para fechar o caso">
          {(c.pendentes_fecho ?? []).length === 0
            ? <div>Todos os requisitos de fecho estão cumpridos.</div>
            : <><div><b>Para fechar o caso falta:</b></div>
                <ul style={{ margin: '4px 0 8px 18px', padding: 0 }}>{(c.pendentes_fecho ?? []).map(x => <li key={x}>{x}</li>)}</ul>
                <div className="muted">Uma acção correctiva só conta depois de «Marcar como concluída». A eficácia verifica-se depois e não é necessária para fechar.</div></>}
          <div style={{ marginTop: 8 }}><button className="btn" disabled={(c.pendentes_fecho ?? []).length > 0} onClick={() => run(() => records.closeCase(id))}>Fechar caso</button></div>
        </div>
      )}
      {error && <div className="err" role="alert">{error}</div>}
      <details>
        <summary className="muted" style={{ cursor: 'pointer' }}>Histórico do caso ({c.historico.length} registos)</summary>
        {c.historico.map((h, i) => (
          <div key={i} className="muted">{when(h.at)} · {h.operation === 'INSERT' ? 'criação' : 'alteração'} · estado {String(h.snapshot.status)} · categoria {String(h.snapshot.category ?? '—')}</div>
        ))}
      </details>
    </section>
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
