// Tratamento de uma falha num só cartão: causa, acções e conclusão. Não há «abrir caso»: o caso é
// criado quando se guarda pela primeira vez. Usado na página do resultado e, para falhas
// administrativas sem resultado, no menu «Tratamento».
import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { ApiError, records, type CaseDetail, type Hypothesis, type Me, type NextRound } from '../api'
import { ACTION_KIND, ANALYTICAL, CATEGORIES, missingToClose, TREATMENT } from '../taxonomy'
import { Timeline } from './Timeline'

const WAITING = 'verificacao_eficacia'
const when = (s: string) => new Date(s).toLocaleString('pt-PT', { dateStyle: 'short', timeStyle: 'short' })
const msg = (e: unknown) => (e instanceof ApiError ? e.message : String(e))

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="fld">{label}{children}</label>
}

/** Resultados do mesmo analito nas rondas seguintes à falha, numa linha por ronda. */
export function NextRounds({ rounds }: { rounds: NextRound[] }) {
  if (rounds.length === 0) return <span className="muted">Ainda sem ronda seguinte importada.</span>
  return (
    <span style={{ display: 'inline-flex', flexWrap: 'wrap', gap: 6 }}>
      {rounds.map(r => (
        <span key={`${r.programa} ${r.ronda}`} className={`b ${r.falhas ? 'fail' : r.aceitaveis === r.resultados ? 'ok' : 'na'}`}
          title={`${r.programa} ${r.ronda}: ${r.aceitaveis} aceitáveis e ${r.falhas} falhas em ${r.resultados} resultados`}>{r.ronda}: {r.aceitaveis} de {r.resultados} aceitáveis</span>
      ))}
    </span>
  )
}

interface Props {
  /** null = ainda por tratar (o caso cria-se ao guardar). */
  c: CaseDetail | null
  /** Resultado em tratamento e o texto que identifica o caso. */
  resultKeyId?: number
  description?: string
  /** Outras falhas por tratar do mesmo analito e ronda, que podem ter a mesma causa. */
  siblings?: { id: number; label: string }[]
  hyps?: Hypothesis[]
  me: Me
  onChanged: () => void
  onDirty?: (dirty: boolean) => void
}

const formOf = (c: CaseDetail | null) => ({
  category: c?.category ?? '', subcategory: c?.subcategory ?? '', root_cause: c?.root_cause ?? '', patient_impact: c?.patient_impact ?? '',
})

export function CasePanel({ c, resultKeyId, description = '', siblings = [], hyps = [], me, onChanged, onDirty }: Props) {
  const [form, setForm] = useState(formOf(c))
  const emptyAction = { kind: 'correctiva', description: '', owner: me.nome, done: false }
  const [action, setAction] = useState<typeof emptyAction | null>(null)
  const [together, setTogether] = useState<number[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const closed = c?.status === 'fechado'
  const editable = me.perfil !== 'leitura' && !closed
  const accoes = c?.accoes ?? []
  const missing = missingToClose(form, accoes)
  const waiting = c?.status === WAITING
  const causeMissing = !form.category || (form.category !== 'indeterminada' && !form.root_cause.trim())
  const subs = CATEGORIES[form.category] ?? []
  const next = c?.rondas_seguintes ?? []

  function change(over: Partial<typeof form>) {
    const f = { ...form, ...over }
    setForm(f)
    onDirty?.(JSON.stringify(f) !== JSON.stringify(formOf(c)))
  }

  /** Guarda o formulário e devolve o caso (criado agora, se ainda não existia). */
  async function save(): Promise<number> {
    const fields = { category: form.category || undefined, subcategory: form.subcategory, root_cause: form.root_cause, patient_impact: form.patient_impact }
    let id = c?.id
    if (id === undefined) id = (await records.openCase({ description, result_key_ids: [resultKeyId!, ...together], ...fields })).id
    else await records.updateCase(id, fields)
    onDirty?.(false)
    return id
  }

  async function run(f: () => Promise<unknown>) {
    setError(null); setBusy(true)
    try { await f() } catch (e) { setError(msg(e)) } finally { setBusy(false); onChanged() }
  }

  async function addAction(e: FormEvent) {
    e.preventDefault()
    await run(async () => {
      const id = await save()
      await records.addAction(id, action!)
      setAction(null)
    })
  }

  return (
    <section className="card" aria-label="Tratamento">
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, justifyContent: 'space-between', alignItems: 'center' }}>
        <h2>Tratamento</h2>
        <span className={`b ${TREATMENT[!c ? 'por_tratar' : closed ? 'tratada' : waiting ? 'aguarda_ronda' : 'em_tratamento'].cls}`}>
          {TREATMENT[!c ? 'por_tratar' : closed ? 'tratada' : waiting ? 'aguarda_ronda' : 'em_tratamento'].label}
        </span>
      </div>
      {c && <div className="muted">Caso #{c.id} · iniciado por {c.opened_by} em {when(c.opened_at)}{closed && ` · concluído por ${c.closed_by} em ${when(c.closed_at!)}`}{c.resultados.length > 1 && ` · ${c.resultados.length} resultados tratados em conjunto`}</div>}
      {c?.description && <div className="muted">{c.description}</div>}

      <h3 className="step">1. Causa</h3>
      {hyps.length > 0 && editable && <Hypotheses hyps={hyps} onUse={h => change({ root_cause: [form.root_cause, `[Hipótese sugerida pela app (regra ${h.regra}: ${h.titulo}), revista por ${me.nome}] ${h.hipotese} Evidência: ${h.evidencia.join('; ')}.`].filter(Boolean).join('\n') })} />}
      <div className="form2">
        <Field label="Categoria">
          <select className="in" disabled={!editable} value={form.category} onChange={e => change({ category: e.target.value, subcategory: '' })}>
            <option value="" disabled>Escolher…</option>
            {Object.keys(CATEGORIES).map(k => <option key={k}>{k}</option>)}
          </select>
        </Field>
        <Field label="Subcategoria (opcional)">
          <select className="in" disabled={!editable || subs.length === 0} value={form.subcategory} onChange={e => change({ subcategory: e.target.value })}>
            <option value="">—</option>{subs.map(s => <option key={s}>{s}</option>)}
          </select>
        </Field>
      </div>
      <Field label="Causa provável e justificação"><textarea className="in" rows={3} disabled={!editable} value={form.root_cause} onChange={e => change({ root_cause: e.target.value })} /></Field>
      {(form.category === ANALYTICAL || form.patient_impact) && (
        <Field label="Impacto nos doentes"><textarea className="in" rows={2} disabled={!editable} value={form.patient_impact} onChange={e => change({ patient_impact: e.target.value })} /></Field>
      )}
      {!c && editable && siblings.length > 0 && (
        <fieldset className="together">
          <legend>Mesma causa? Tratar também em conjunto:</legend>
          {siblings.map(s => (
            <label key={s.id}><input type="checkbox" checked={together.includes(s.id)} onChange={e => setTogether(t => (e.target.checked ? [...t, s.id] : t.filter(x => x !== s.id)))} /> {s.label}</label>
          ))}
        </fieldset>
      )}

      <h3 className="step">2. Acções</h3>
      {accoes.length === 0 && <div className="muted">Sem acções registadas.{form.category && form.category !== ANALYTICAL && ' Nesta categoria não são obrigatórias.'}</div>}
      {accoes.map(a => (
        <div key={a.id} className="act">
          <div><b>{ACTION_KIND[a.kind]}:</b> {a.description} <span className="muted">· {a.owner}</span></div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
            {a.done_at ? <span className="b ok">Concluída {when(a.done_at)}</span> : <span className="b warn">Por concluir</span>}
            {!a.done_at && editable && <button type="button" className="btn sec sm" disabled={busy} onClick={() => run(() => records.doneAction(a.id, null))}>Marcar como concluída</button>}
            {a.effective === true && <span className="b ok">Eficaz</span>}
            {a.effective === false && <span className="b fail">Não eficaz</span>}
            {a.done_at && a.effective === null && editable && <>
              <span className="muted">Foi eficaz?</span>
              <button type="button" className="btn sec sm" disabled={busy} onClick={() => run(() => records.verifyAction(a.id, true))}>Sim</button>
              <button type="button" className="btn sec sm" disabled={busy} onClick={() => run(() => records.verifyAction(a.id, false))}>Não</button>
            </>}
          </div>
        </div>
      ))}
      {editable && !action && <div><button type="button" className="btn sec sm" onClick={() => setAction(emptyAction)}>+ Acção</button></div>}
      {editable && action && (
        <form onSubmit={addAction} className="act" aria-label="Nova acção">
          <Field label="O que foi ou vai ser feito"><input className="in" required minLength={3} value={action.description} onChange={e => setAction({ ...action, description: e.target.value })} /></Field>
          <div className="form2">
            <Field label="Tipo"><select className="in" value={action.kind} onChange={e => setAction({ ...action, kind: e.target.value })}>{Object.entries(ACTION_KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
            <Field label="Responsável"><input className="in" required value={action.owner} onChange={e => setAction({ ...action, owner: e.target.value })} /></Field>
          </div>
          <label style={{ fontSize: '.8125rem' }}><input type="checkbox" checked={action.done} onChange={e => setAction({ ...action, done: e.target.checked })} /> Já está concluída</label>
          <div style={{ display: 'flex', gap: 8 }}>
            <button className="btn sm" type="submit" disabled={busy}>Guardar acção</button>
            <button className="btn sec sm" type="button" onClick={() => setAction(null)}>Cancelar</button>
          </div>
        </form>
      )}

      <h3 className="step">3. Conclusão</h3>
      {c && c.resultados.length > 0 && <div style={{ fontSize: '.8125rem' }}>Rondas seguintes: <NextRounds rounds={next} /></div>}
      {!closed && next.some(r => r.falhas === 0 && r.aceitaveis === r.resultados) && accoes.length > 0 && (
        <div className="muted">Antes de concluir, confirme que essas amostras foram processadas depois da acção: a app não tem essa informação.</div>
      )}
      {editable && <>
        {missing.length > 0 && <div className="muted">Para concluir falta: {missing.join('; ')}.</div>}
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
          <button type="button" className="btn" disabled={busy || missing.length > 0} onClick={() => run(async () => records.closeCase(await save()))}>Concluir tratamento</button>
          {waiting
            ? <button type="button" className="btn sec" disabled={busy} onClick={() => run(async () => records.updateCase(await save(), { status: accoes.length ? 'accao_definida' : 'em_investigacao' }))}>Deixar de aguardar</button>
            : <button type="button" className="btn sec" disabled={busy || causeMissing} title={causeMissing ? 'Registe primeiro a categoria e a causa' : undefined}
                onClick={() => run(async () => records.updateCase(await save(), { status: WAITING }))}>Aguardar próxima ronda</button>}
          <button type="button" className="btn sec" disabled={busy || (!form.category && !form.root_cause.trim())} onClick={() => run(save)}>Guardar e continuar depois</button>
        </div>
      </>}
      {closed && me.perfil !== 'leitura' && resultKeyId !== undefined && (
        <div className="muted">O tratamento concluído fica congelado; os comentários continuam a poder ser acrescentados e editados.{' '}
          <button type="button" className="lnkbtn" disabled={busy} onClick={() => run(() => records.openCase({
            description: `Reabertura do caso #${c.id}`, result_key_ids: c.resultados.map(r => r.result_key_id), category: c.category ?? undefined,
            subcategory: c.subcategory ?? undefined, root_cause: c.root_cause ?? undefined, patient_impact: c.patient_impact ?? undefined }))}>Reabrir num novo caso</button>
        </div>
      )}
      {error && <div className="err" role="alert">{error}</div>}
    </section>
  )
}

/** Caso sem resultado (ex.: não submissão): tratamento e cronologia, com notas no próprio caso. */
export function CaseView({ id, me, onChanged, onDirty }: { id: number; me: Me; onChanged: () => void; onDirty?: (d: boolean) => void }) {
  const [c, setC] = useState<CaseDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [tick, setTick] = useState(0)
  useEffect(() => {
    let live = true
    records.case(id).then(x => { if (live) setC(x) }).catch(e => setError(msg(e)))
    return () => { live = false }
  }, [id, tick])
  const changed = () => { setTick(t => t + 1); onChanged() }
  if (!c) return <div className="card muted">{error ?? 'A carregar…'}</div>
  return (
    <div className="ws">
      <CasePanel c={c} me={me} onChanged={changed} onDirty={onDirty} />
      <Timeline events={c.cronologia ?? []} canWrite={me.perfil !== 'leitura'} canAdd={c.status !== 'fechado'}
        onSave={async t => { await records.addNote(id, t); changed() }} />
    </div>
  )
}

/** Hipóteses sugeridas por regras fixas; «usar» copia uma para a causa provável. */
function Hypotheses({ hyps, onUse }: { hyps: Hypothesis[]; onUse: (h: Hypothesis) => void }) {
  return (
    <details className="hyps">
      <summary>{hyps.length} hipótese(s) sugerida(s) pela app</summary>
      <div className="muted">Regras fixas sobre os dados do analito: apontam onde procurar, não confirmam a causa. Nada é gravado sem a sua revisão.</div>
      {hyps.map(h => (
        <div key={`${h.regra}-${h.titulo}`} style={{ borderLeft: '3px solid #9dc8f7', paddingLeft: 8, marginTop: 6 }}>
          <div><b>{h.titulo}</b> <span className="dim">· regra {h.regra}</span></div>
          <div style={{ fontSize: '.8125rem' }}>{h.hipotese}</div>
          <ul className="muted" style={{ margin: '2px 0 4px 18px', padding: 0 }}>{h.evidencia.map(e => <li key={e}>{e}</li>)}</ul>
          <button className="btn sec sm" type="button" onClick={() => onUse(h)}>Usar como ponto de partida</button>
        </div>
      ))}
    </details>
  )
}
