// Painel de um caso: hipóteses sugeridas (opcional), classificação, registo de evolução,
// acções, requisitos de fecho e histórico. Usado em «Registos e acções» e no ecrã da falha.
import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { ApiError, records, type CaseDetail, type Hypothesis } from '../api'
import { ACTION_KIND, CATEGORIES, STATUS_LABEL, statusAllowed } from '../taxonomy'

const when = (s: string) => new Date(s).toLocaleString('pt-PT', { dateStyle: 'short', timeStyle: 'short' })
const day = (s: string) => new Date(`${s}T00:00:00`).toLocaleDateString('pt-PT')
const msg = (e: unknown) => (e instanceof ApiError ? e.message : String(e))

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="fld">{label}{children}</label>
}

export function CasePanel({ id, canWrite, onChanged, resultKeyId, author }: {
  id: number; canWrite: boolean; onChanged: () => void
  /** Resultado em análise: mostra as hipóteses de causa sugeridas para ele. */
  resultKeyId?: number
  /** Nome de quem revê (marca a hipótese usada como ponto de partida). */
  author?: string
}) {
  const [c, setC] = useState<CaseDetail | null>(null)
  const [form, setForm] = useState<Record<string, string>>({})
  const [action, setAction] = useState({ kind: 'correctiva', description: '', owner: '' })
  const [error, setError] = useState<string | null>(null)
  const [note, setNote] = useState({ text: '', event_date: '' })
  const [hyps, setHyps] = useState<Hypothesis[] | null>(null)

  useEffect(() => {
    if (resultKeyId === undefined) return
    records.hypotheses(resultKeyId).then(setHyps).catch(() => setHyps([]))
  }, [resultKeyId])

  function useHypothesis(h: Hypothesis) {
    const mark = `[Hipótese sugerida pela app (regra ${h.regra}: ${h.titulo}), revista por ${author ?? 'utilizador'}] `
    const text = `${mark}${h.hipotese} Evidência: ${h.evidencia.join('; ')}.`
    setForm(f => ({ ...f, root_cause: f.root_cause ? `${f.root_cause}\n${text}` : text }))
  }

  useEffect(() => {
    records.case(id).then(x => {
      setC(x)
      setForm({ category: x.category ?? '', subcategory: x.subcategory ?? '', root_cause: x.root_cause ?? '', patient_impact: x.patient_impact ?? '', status: x.status })
    }).catch(e => setError(msg(e)))
  }, [id])

  async function run(f: () => Promise<unknown>): Promise<boolean> {
    setError(null)
    try { await f(); onChanged(); return true } catch (e) { setError(msg(e)); return false }
  }
  if (!c) return <div className="card muted">{error ?? 'A carregar…'}</div>
  const closed = c.status === 'fechado'
  const editable = canWrite && !closed
  const subs = CATEGORIES[form.category] ?? []

  return (
    <section className="card" aria-label={`Caso ${c.id}`}>
      <h2>Caso #{c.id} · {STATUS_LABEL[c.status]}</h2>
      <div className="muted">{c.description} · aberto por {c.opened_by} em {when(c.opened_at)}{c.scheme_code ? ` · ensaio ${c.scheme_code} ${c.round_label}` : ''}{closed ? ` · fechado por ${c.closed_by} em ${when(c.closed_at!)}` : ''}</div>
      {hyps !== null && <HypothesesCard hyps={hyps} onUse={editable ? useHypothesis : undefined} />}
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

      <h3 style={{ margin: '8px 0 0', fontSize: 13 }}>Registo de evolução</h3>
      {(c.notas ?? []).length === 0 && <div className="muted">Sem notas.</div>}
      {(c.notas ?? []).map(n => (
        <div key={n.id} style={{ borderLeft: '3px solid #d5d8de', paddingLeft: 8 }}>
          <div style={{ fontSize: 13 }}>{n.text}</div>
          <div className="muted">{n.event_date ? `${day(n.event_date)} · ` : ''}{n.author} · registado {when(n.created_at)}</div>
        </div>
      ))}
      {editable && (
        <form onSubmit={(e: FormEvent) => { e.preventDefault(); run(() => records.addNote(id, { text: note.text, event_date: note.event_date || undefined })).then(ok => { if (ok) setNote({ text: '', event_date: '' }) }) }}
          style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))', gap: 8, alignItems: 'end' }}>
          <Field label="Nova nota (ex.: contacto com o fabricante, troca de lote, resultado do CIQ)"><input className="in" required minLength={3} value={note.text} onChange={e => setNote({ ...note, text: e.target.value })} /></Field>
          <Field label="Data do facto"><input className="in" type="date" value={note.event_date} onChange={e => setNote({ ...note, event_date: e.target.value })} /></Field>
          <button className="btn sec" type="submit">Acrescentar nota</button>
        </form>
      )}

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
        <form onSubmit={(e: FormEvent) => { e.preventDefault(); run(() => records.addAction(id, action)) }} style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))', gap: 8, alignItems: 'end' }}>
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

/** Lista de hipóteses sugeridas por regras; ``onUse`` copia uma para a causa provável. */
export function HypothesesCard({ hyps, onUse }: { hyps: Hypothesis[]; onUse?: (h: Hypothesis) => void }) {
  return (
    <div className="card" style={{ background: '#f4f8fd' }} aria-label="Hipóteses sugeridas pela app">
      <h3 style={{ margin: 0, fontSize: 13 }}>Hipóteses sugeridas pela app</h3>
      <div className="muted">Regras fixas sobre os dados do analito: apontam onde procurar, não confirmam a causa. Nada é gravado sem a sua revisão.</div>
      {hyps.length === 0 && <div className="muted">Nenhuma regra disparou para este resultado.</div>}
      {hyps.map(h => (
        <div key={`${h.regra}-${h.titulo}`} style={{ borderLeft: '3px solid #9dc8f7', paddingLeft: 8, marginTop: 6 }}>
          <div><b>{h.titulo}</b> <span className="dim">· regra {h.regra}</span></div>
          <div style={{ fontSize: 13 }}>{h.hipotese}</div>
          <ul className="muted" style={{ margin: '2px 0 4px 18px', padding: 0 }}>{h.evidencia.map(e => <li key={e}>{e}</li>)}</ul>
          {onUse && <button className="btn sec" style={{ minHeight: 28 }} type="button" onClick={() => onUse(h)}>Usar como ponto de partida</button>}
        </div>
      ))}
    </div>
  )
}
