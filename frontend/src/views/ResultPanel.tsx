// Painel de um resultado: decisão e proveniência, histórico de decisões, comentários (com
// autor e data; editar = novo comentário que substitui) e casos ligados.
import { useEffect, useState, type FormEvent } from 'react'
import { ApiError, records, type Me, type ResultDetail } from '../api'
import { dec, decisionTarget, OUTCOME, shownValue } from '../format'
import { SourceLink } from './SourceLink'

const ASSIGN: Record<string, string> = {
  algoritmo_a_iso13528: 'consenso robusto (Algoritmo A, ISO 13528)',
  media_apos_exclusao_3sd: 'consenso: média após exclusão ±3SD',
}
const LABEL: Record<string, string> = {
  rastreavel: 'rastreável', nao_rastreavel: 'não rastreável (consenso)',
  comutavel: 'comutável', nao_comutavel: 'não comutável', desconhecida: 'desconhecida (não declarada pelo organizador)',
}
const when = (s: string) => new Date(s).toLocaleString('pt-PT', { dateStyle: 'short', timeStyle: 'short' })

export function ResultPanel({ id, me, onChanged }: { id: number; me: Me; onChanged?: () => void }) {
  const [d, setD] = useState<ResultDetail | null>(null)
  const [text, setText] = useState('')
  const [editing, setEditing] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [reload, setReload] = useState(0)
  const canWrite = me.perfil !== 'leitura'

  useEffect(() => {
    let live = true
    records.result(id).then(r => { if (live) setD(r) }).catch(e => setError(String(e.message ?? e)))
    return () => { live = false }
  }, [id, reload])

  async function save(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      await records.comment(id, text, editing ?? undefined)
      setText(''); setEditing(null); setReload(x => x + 1); onChanged?.()
    } catch (err) { setError(err instanceof ApiError ? err.message : String(err)) }
  }

  async function openCase() {
    if (!d) return
    try {
      await records.openCase({ description: `${d.analyte_name} ${d.round_label} ${d.sample_label}: ${OUTCOME[d.outcome].label}`, result_key_ids: [id] })
      setReload(x => x + 1); onChanged?.()
    } catch (err) { setError(err instanceof ApiError ? err.message : String(err)) }
  }

  if (!d) return <div className="card muted">{error ?? 'A carregar…'}</div>
  const current = d.comentarios.filter(c => c.is_current)
  return (
    <aside className="card" aria-label="Detalhe do resultado">
      <h2>{d.analyte_name} · {d.round_label} {d.sample_label}</h2>
      <div><span className={`b ${OUTCOME[d.outcome].cls}`}>{OUTCOME[d.outcome].label}</span></div>
      <div className="muted">{d.justification}</div>
      <div className="muted">
        Resultado {shownValue(d)} {d.unit} · alvo do grupo usado {dec(decisionTarget(d))} · frente a {d.decision_group ?? 'nenhum grupo válido'} ({d.comparison_reason})
      </div>
      <SourceLink doc={d.origem} />
      {d.instrument_reported && (
        <div className="muted">
          Equipamento declarado no relatório: {d.instrument_reported}
          {d.instrument_alias_note && <> → <b>{d.instrument_declared}</b> ({d.instrument_alias_note}). O relatório original não é alterado.</>}
        </div>
      )}
      <h3 style={{ margin: '8px 0 0', fontSize: 13 }}>Valor-alvo</h3>
      <dl className="muted" style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '2px 10px', margin: 0 }}>
        <dt>Atribuição</dt><dd style={{ margin: 0 }}>{ASSIGN[d.alvo.target_assignment ?? ''] ?? d.alvo.target_assignment ?? '—'} · {d.alvo.comparison_group ?? '—'} (n={d.alvo.n_participants ?? '?'})</dd>
        <dt>Incerteza u</dt><dd style={{ margin: 0 }} title={d.alvo.target_u_basis ?? undefined}>{dec(d.alvo.target_u)} {d.unit}{d.alvo.target_u_negligible === false ? ' · não desprezável (u ≥ 0,3·σ): interpretar o z com cautela' : d.alvo.target_u_negligible ? ' · desprezável' : ''}</dd>
        <dt>Rastreabilidade</dt><dd style={{ margin: 0 }}>{LABEL[d.alvo.target_traceability ?? ''] ?? '—'}</dd>
        <dt>Comutabilidade</dt><dd style={{ margin: 0 }}>{LABEL[d.alvo.commutability ?? ''] ?? '—'}</dd>
      </dl>
      <h3 style={{ margin: '8px 0 0', fontSize: 13 }}>Comentários</h3>
      {current.length === 0 && <div className="muted">{d.outcome === 'aceitavel' ? 'Aceitável (sem comentários).' : 'Sem comentários.'}</div>}
      {current.map(c => (
        <div key={c.id} style={{ borderLeft: '3px solid #d5d8de', paddingLeft: 8 }}>
          <div style={{ fontSize: 13 }}>{c.text}</div>
          <div className="muted">{c.author} · {when(c.created_at)}{c.supersedes_id ? ' · editado' : ''}
            {canWrite && <> · <button className="btn sec" style={{ minHeight: 24, padding: '0 8px' }} onClick={() => { setEditing(c.id); setText(c.text) }}>Editar</button></>}
          </div>
        </div>
      ))}
      {canWrite && (
        <form onSubmit={save} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <label className="fld">{editing ? 'Editar comentário (o original fica no histórico)' : 'Novo comentário'}
            <textarea className="in" rows={3} value={text} onChange={e => setText(e.target.value)} minLength={3} required />
          </label>
          <div style={{ display: 'flex', gap: 8 }}>
            <button className="btn" type="submit">Guardar</button>
            {editing && <button className="btn sec" type="button" onClick={() => { setEditing(null); setText('') }}>Cancelar</button>}
          </div>
        </form>
      )}
      <h3 style={{ margin: '8px 0 0', fontSize: 13 }}>Casos</h3>
      {d.casos.length === 0 ? (
        <div className="muted">Nenhum caso aberto.{canWrite && <> <button className="btn sec" style={{ minHeight: 28 }} onClick={openCase}>{d.outcome === 'aceitavel' ? 'Registar ocorrência (caso)' : 'Abrir caso'}</button></>}</div>
      ) : d.casos.map(c => <div key={c.id} className="muted">Caso #{c.id} · {c.status} · {c.category ?? 'por classificar'}</div>)}
      <h3 style={{ margin: '8px 0 0', fontSize: 13 }}>Histórico de decisões</h3>
      {d.decisoes.map(x => (
        <div key={x.id} className="muted" style={{ opacity: x.is_current ? 1 : 0.6 }}>
          {when(x.created_at)} · v{x.version_no} · {OUTCOME[x.outcome].label} · ETa {dec(x.eta_pct, '%')} · {x.eta_file}{x.is_current ? ' (vigente)' : ''}
        </div>
      ))}
      {error && <div className="err" role="alert">{error}</div>}
    </aside>
  )
}
