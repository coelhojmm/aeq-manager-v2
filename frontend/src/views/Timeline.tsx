// Cronologia única de um resultado ou de um caso: comentários, decisões e alterações, com autor e
// data. Qualquer resultado pode ser comentado. Editar guarda uma versão nova; a anterior fica à vista.
import { useState, type FormEvent } from 'react'
import { ApiError, type TimelineEvent } from '../api'

const when = (s: string) => new Date(s).toLocaleString('pt-PT', { dateStyle: 'short', timeStyle: 'short' })
const day = (s: string) => s.split('-').reverse().join('/')
const KIND = { comentario: 'Comentário', nota: 'Nota', decisao_final: 'Decisão', caso: 'Tratamento' }

export interface TextEntry { text: string; event_date?: string; supersedes_id?: number }

interface Props {
  events: TimelineEvent[]
  canWrite: boolean
  /** Grava um texto novo, ou a edição de ``target``. */
  onSave: (entry: TextEntry, target?: TimelineEvent) => Promise<unknown>
  /** Falso quando já não se aceitam textos novos (caso fechado sem resultado). */
  canAdd?: boolean
  /** Avisa que há texto por guardar. */
  onDirty?: (dirty: boolean) => void
}

export function Timeline({ events, canWrite, onSave, canAdd = true, onDirty }: Props) {
  const [editing, setEditing] = useState<string | null>(null)
  const shown = events.toReversed()
  const last = events.filter(e => e.tipo === 'comentario' || e.tipo === 'nota').length
  return (
    <section className="card" aria-label="Comentários e cronologia">
      <h2>Comentários e cronologia</h2>
      {canWrite && canAdd && <Composer label="Novo comentário" submit="Guardar comentário" onDirty={onDirty} onSave={onSave} />}
      {last === 0 && <div className="muted">Ainda sem comentários.</div>}
      {shown.length > 0 && (
        <ol className="tline" aria-label="Do mais recente para o mais antigo">
          {shown.map(e => {
            const key = `${e.tipo}-${e.id}`
            const isText = e.tipo === 'comentario' || e.tipo === 'nota'
            return (
              <li key={key} className={isText ? 'txt' : undefined}>
                <div className="muted">
                  <b>{e.data_facto ? day(e.data_facto) : when(e.em)}</b> · {KIND[e.tipo]}{e.resultado && ` em ${e.resultado}`} · {e.autor}
                  {e.data_facto && ` · registado ${when(e.em)}`}
                </div>
                {editing === key ? (
                  <Composer label="Editar (a versão anterior fica guardada)" submit="Guardar alteração" onDirty={onDirty}
                    initial={{ text: e.texto, event_date: e.data_facto ?? '' }} onCancel={() => setEditing(null)}
                    onSave={async t => { await onSave({ ...t, supersedes_id: e.id }, e); setEditing(null) }} />
                ) : <div className="body">{e.texto}</div>}
                {e.editado_por && (
                  <details className="muted">
                    <summary>Editado por {e.editado_por} em {when(e.editado_em!)} · ver versões anteriores</summary>
                    {e.versoes?.map((v, i) => <div key={i} className="old">{v.data_facto && `${day(v.data_facto)} · `}{v.texto}<div>{v.autor} · {when(v.em)}</div></div>)}
                  </details>
                )}
                {canWrite && e.editavel && editing !== key && <button type="button" className="lnkbtn" onClick={() => setEditing(key)}>Editar</button>}
              </li>
            )
          })}
        </ol>
      )}
    </section>
  )
}

function Composer({ label, submit, initial, onSave, onCancel, onDirty }: {
  label: string; submit: string; initial?: { text: string; event_date: string }
  onSave: (t: TextEntry) => Promise<unknown>; onCancel?: () => void; onDirty?: (d: boolean) => void
}) {
  const start = initial ?? { text: '', event_date: '' }
  const [f, setF] = useState(start)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const change = (next: typeof f) => { setF(next); onDirty?.(next.text !== start.text || next.event_date !== start.event_date) }
  async function submitText(e: FormEvent) {
    e.preventDefault()
    setError(null); setBusy(true)
    try {
      await onSave({ text: f.text, event_date: f.event_date || undefined })
      setF(start); onDirty?.(false)
    } catch (err) { setError(err instanceof ApiError ? err.message : String(err)) } finally { setBusy(false) }
  }
  return (
    <form onSubmit={submitText} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      <label className="fld">{label}
        <textarea className="in" rows={3} minLength={3} required value={f.text} onChange={e => change({ ...f, text: e.target.value })} />
      </label>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'end' }}>
        <button className="btn" type="submit" disabled={busy}>{submit}</button>
        {onCancel && <button className="btn sec" type="button" onClick={() => { onDirty?.(false); onCancel() }}>Cancelar</button>}
        <label className="fld" style={{ marginLeft: 'auto' }}>Data do facto, se for outra
          <input className="in" type="date" value={f.event_date} onChange={e => change({ ...f, event_date: e.target.value })} />
        </label>
      </div>
      {error && <div className="err" role="alert">{error}</div>}
    </form>
  )
}
