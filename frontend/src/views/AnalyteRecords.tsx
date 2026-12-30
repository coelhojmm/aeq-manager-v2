// Falhas e comentários do analito em todos os programas, para consultar enquanto se trata uma falha:
// primeiro o que ainda está em aberto, depois o que já foi tratado ou apenas comentado.
import { useEffect, useState } from 'react'
import { records, type WorkList, type WorkResult } from '../api'
import { dec, instrumentLabel, roundDec } from '../format'
import { compareRounds } from '../rounds'
import { ACTION_KIND } from '../taxonomy'
import { groupWork, lead, type Group } from '../work'
import { NextRounds } from './CasePanel'
import { DecisionBadge } from './DecisionBadge'

const date = (s: string) => new Date(s).toLocaleDateString('pt-PT')
const place = (r: WorkResult) => [r.sample_label, r.instrument || r.instrument_declared ? instrumentLabel(r) : ''].filter(Boolean).join(' · ')

export function AnalyteRecords({ analyte, current, version, onOpen }: { analyte: number; current: number; version: number; onOpen: (id: number) => void }) {
  const [w, setW] = useState<WorkList | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let live = true
    records.work(analyte).then(x => { if (live) setW(x) }).catch(e => { if (live) setError(String(e.message ?? e)) })
    return () => { live = false }
  }, [analyte, version])
  const groups = w ? groupWork(w).filter(g => !g.results.some(r => r.result_key_id === current))
    .sort((a, b) => compareRounds(lead(b).round_label, lead(a).round_label)) : []
  const isOpen = (g: Group) => { const t = lead(g).treatment; return !!t && t !== 'tratada' }
  const open = groups.filter(isOpen), rest = groups.filter(g => !isOpen(g))
  return (
    <section className="card" aria-label="Outras falhas e comentários deste analito">
      <h2>Outras falhas e comentários deste analito</h2>
      {error && <div className="err" role="alert">{error}</div>}
      {w && groups.length === 0 && <div className="muted">Nenhum outro resultado deste analito tem falha ou comentário.</div>}
      {open.length > 0 && <><h3 className="step">Ainda em aberto ({open.length})</h3>{open.map(g => <Entry key={g.key} g={g} onOpen={onOpen} />)}</>}
      {rest.length > 0 && <><h3 className="step">Já tratadas ou comentadas ({rest.length})</h3>{rest.map(g => <Entry key={g.key} g={g} onOpen={onOpen} />)}</>}
    </section>
  )
}

function Entry({ g, onOpen }: { g: Group; onOpen: (id: number) => void }) {
  const r = lead(g), c = r.treatment === 'por_tratar' ? undefined : g.c
  const bias = r.bias_origin === 'calculado' ? roundDec(r.bias_pct, 1) : r.bias_pct
  const comments = g.results.flatMap(x => x.comentarios.map(e => ({ ...e, where: g.results.length > 1 ? place(x) : '' })))
  return (
    <article className="rec">
      <div>
        <button type="button" className="lnkbtn" onClick={() => onOpen(r.result_key_id)}><b>{r.scheme_code} {r.round_label}</b> {place(r)}</button>
        {g.results.length > 1 && <span className="muted"> e mais {g.results.length - 1} no mesmo tratamento</span>}
        <span className="muted"> · BIAS {dec(bias, '%')}</span> <DecisionBadge r={r} short />
      </div>
      {c?.root_cause && <div className="body"><b>Causa ({c.category}):</b> {c.root_cause}</div>}
      {c?.accoes.map(a => <div key={a.id} className="muted">{ACTION_KIND[a.kind]}: {a.description} · {a.done_at ? `concluída ${date(a.done_at)}` : 'por concluir'}{a.effective !== null && ` · ${a.effective ? 'eficaz' : 'não eficaz'}`}</div>)}
      {r.decisao_final_justificacao && <div className="muted">Decisão final: {r.decisao_final_justificacao}</div>}
      {comments.map(e => <div key={e.id} className="quote"><div className="body">{e.texto}</div><div className="muted">{e.where && `${e.where} · `}{e.data_facto ? e.data_facto.split('-').reverse().join('/') : date(e.em)} · {e.autor}{e.editado_por && ` · editado por ${e.editado_por}`}</div></div>)}
      {c && c.estado === 'aguarda_ronda' && <div style={{ fontSize: '.8125rem' }}>Rondas seguintes: <NextRounds rounds={c.rondas_seguintes} /></div>}
    </article>
  )
}
