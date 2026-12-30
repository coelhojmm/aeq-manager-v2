// Tratamento (27/12/2026): uma só lista de trabalho para todos os programas, separada pelo que falta
// fazer. Cada linha abre a página do resultado, onde se comenta, classifica e conclui. As ocorrências
// do ensaio e as falhas administrativas sem resultado ficam num separador próprio.
import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react'
import { ApiError, records, type Me, type ResultRow, type RoundEvent, type Scheme, type Treatment, type WorkCase, type WorkList } from '../api'
import { dec, instrumentLabel, roundDec, shortName, sortRounds } from '../format'
import { compareRounds } from '../rounds'
import { CATEGORIES, EVENT_EFFECT, EVENT_KIND, TREATMENT } from '../taxonomy'
import { groupWork, lead } from '../work'
import { CaseView, NextRounds } from './CasePanel'
import { DecisionBadge, OpenResult } from './DecisionBadge'

const when = (s: string) => new Date(s).toLocaleString('pt-PT', { dateStyle: 'short', timeStyle: 'short' })
const msg = (e: unknown) => (e instanceof ApiError ? e.message : String(e))
const normal = (s: string) => s.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="fld">{label}{children}</label>
}

type Tab = Treatment | 'comentados' | 'ensaio'
const TABS: { id: Tab; label: string; hint: string }[] = [
  { id: 'por_tratar', label: 'Por tratar', hint: 'Falhas sem causa registada e avaliações técnicas sem decisão final. Um comentário, só por si, não retira a falha desta lista: falta indicar a causa.' },
  { id: 'em_tratamento', label: 'Em tratamento', hint: 'Já têm registo, mas ainda falta concluir.' },
  { id: 'aguarda_ronda', label: 'Aguardam próxima ronda', hint: 'A coluna «Rondas seguintes» mostra os resultados do mesmo analito, no mesmo programa, assim que forem importados.' },
  { id: 'tratada', label: 'Concluídas', hint: 'Falhas tratadas e avaliações técnicas já decididas.' },
  { id: 'comentados', label: 'Só comentados', hint: 'Resultados com comentários e sem nada a tratar, incluindo os aceitáveis.' },
  { id: 'ensaio', label: 'Ocorrências do ensaio', hint: '' },
]

interface Row { key: string; tab: Tab; r?: ResultRow; more: number; c?: WorkCase; note: string; scheme: string; round: string; search: string }

function rowsOf(w: WorkList): Row[] {
  const out: Row[] = groupWork(w).map(g => {
    const r = lead(g)
    const c = g.key.startsWith('c') ? g.c : undefined
    const comment = g.results.flatMap(x => x.comentarios).at(-1)?.texto
    const note = c?.root_cause || r.decisao_final_justificacao || comment || ''
    return {
      key: g.key, tab: c?.estado ?? r.treatment ?? 'comentados', r, more: g.results.length - 1, c, note, scheme: r.scheme_code, round: r.round_label,
      search: normal([r.analyte_name, r.scheme_code, r.round_label, ...g.results.flatMap(x => [x.sample_label, x.instrument ?? '', ...x.comentarios.map(e => e.texto)]), c?.category ?? '', note].join(' ')),
    }
  })
  for (const c of w.casos.filter(x => x.result_key_ids.length === 0)) {
    out.push({ key: `c${c.id}`, tab: c.estado, more: 0, c, note: c.root_cause || c.description || '', scheme: c.scheme_code ?? '', round: c.round_label ?? '',
      search: normal([c.scheme_code, c.round_label, c.category, c.description, c.root_cause].join(' ')) })
  }
  return out.sort((a, b) => compareRounds(b.round, a.round) || a.scheme.localeCompare(b.scheme, 'pt', { numeric: true }))
}

interface Props {
  me: Me; work: WorkList | null; schemes: Scheme[]
  /** Programa e resultados do separador «Ocorrências do ensaio». */
  scheme: string | null; rows: ResultRow[]; onScheme: (code: string) => void
  onChanged: () => void; onTreat: (id: number) => void; onDirty?: (dirty: boolean) => void
}

export function Records({ me, work, schemes, scheme, rows, onScheme, onChanged, onTreat, onDirty }: Props) {
  const canWrite = me.perfil !== 'leitura'
  const [tab, setTab] = useState<Tab>('por_tratar')
  const [prog, setProg] = useState('')
  const [text, setText] = useState('')
  const [openCase, setOpenCase] = useState<number | null>(null)
  const [events, setEvents] = useState<RoundEvent[]>([])
  const [error, setError] = useState<string | null>(null)
  const [tick, setTick] = useState(0)
  const refresh = useCallback(() => { setTick(t => t + 1); onChanged() }, [onChanged])

  useEffect(() => {
    if (tab !== 'ensaio') return
    records.roundEvents(scheme ?? undefined).then(setEvents).catch(e => setError(msg(e)))
  }, [scheme, tick, tab])

  const everything = useMemo(() => (work ? rowsOf(work) : []), [work])
  const programs = [...new Set(everything.map(x => x.scheme))].sort((a, b) => a.localeCompare(b, 'pt', { numeric: true }))
  const words = normal(text).split(/\s+/).filter(Boolean)
  const filtered = everything.filter(x => (!prog || x.scheme === prog) && words.every(q => x.search.includes(q)))
  const list = filtered.filter(x => x.tab === tab)
  const withCase = tab !== 'por_tratar' && tab !== 'comentados'
  const go = (t: Tab) => { setTab(t); setOpenCase(null) }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {error && <div className="err" role="alert">{error}</div>}
      <div role="group" aria-label="Estado do tratamento" style={{ display: 'flex', flexWrap: 'wrap' }}>
        {TABS.map(t => (
          <button key={t.id} className={`seg ${tab === t.id ? 'on' : ''}`} aria-pressed={tab === t.id} onClick={() => go(t.id)}>
            {t.label}{t.id !== 'ensaio' && ` (${filtered.filter(x => x.tab === t.id).length})`}
          </button>
        ))}
      </div>

      {tab !== 'ensaio' && (
        <section className="card" aria-label="Lista de tratamento">
          <div className="toolbar">
            <label className="fld">Programa<select className="in" value={prog} onChange={e => setProg(e.target.value)}><option value="">Todos</option>{programs.map(p => <option key={p}>{p}</option>)}</select></label>
            <label className="fld">Procurar<input className="in" type="search" placeholder="analito, ronda, equipamento ou texto" style={{ minWidth: 280 }} value={text} onChange={e => setText(e.target.value)} /></label>
          </div>
          <div className="muted">{TABS.find(t => t.id === tab)!.hint}</div>
          {work === null ? <div className="muted">A carregar…</div> : list.length === 0
            ? <div className="muted">{text || prog ? 'Nada corresponde aos filtros.' : tab === 'por_tratar' ? 'Nada por tratar.' : 'Sem registos.'}</div>
            : (
              <div style={{ overflowX: 'auto' }}>
                <table className="t nosticky work">
                  <thead><tr><th>Ensaio</th><th>Analito</th><th>Decisão</th><th className="r">BIAS%</th><th>{withCase ? 'Causa e justificação' : 'Comentário'}</th>{withCase && tab !== 'tratada' && <th>Falta</th>}{withCase && <th>Rondas seguintes</th>}<th></th></tr></thead>
                  <tbody>{list.map(x => (
                    <tr key={x.key}>
                      <td><b>{x.scheme}</b> {x.round}</td>
                      <td>{x.r ? <>{shortName(x.r.analyte_name)}<div className="muted">{x.r.sample_label}{(x.r.instrument || x.r.instrument_declared) && ` · ${instrumentLabel(x.r)}`}{x.more > 0 && ` e mais ${x.more} resultado(s)`}</div></> : <span className="muted">sem resultado</span>}</td>
                      <td>{x.r ? <DecisionBadge r={x.r} short state={false} /> : '—'}</td>
                      <td className="r num">{x.r ? dec(x.r.bias_origin === 'calculado' ? roundDec(x.r.bias_pct, 1) : x.r.bias_pct) : '—'}</td>
                      <td className="note">{x.c && <div className="muted">{x.c.category ?? 'categoria por escolher'}</div>}<div className="clip" title={x.note}>{x.note || '—'}</div></td>
                      {withCase && tab !== 'tratada' && <td className="muted">{x.c?.pendentes_fecho.length ? x.c.pendentes_fecho.join('; ') : 'nada: pode concluir'}</td>}
                      {withCase && <td>{x.r ? <NextRounds rounds={x.c?.rondas_seguintes ?? []} /> : '—'}</td>}
                      <td>{x.r ? <OpenResult r={x.r} onOpen={onTreat} name={`${shortName(x.r.analyte_name)} ${x.round} ${x.r.sample_label}`} />
                        : <button type="button" className="btn sec sm" onClick={() => setOpenCase(x.c!.id)}>{TREATMENT[x.c!.estado].action}</button>}</td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            )}
        </section>
      )}

      {tab === 'ensaio' && <>
        <div className="toolbar"><label className="fld">Programa<select className="in" value={scheme ?? ''} onChange={e => onScheme(e.target.value)}>{schemes.map(s => <option key={s.code} value={s.code}>{s.code} {s.name}</option>)}</select></label></div>
        <div className="row" key={scheme}>
          <RoundEvents scheme={scheme} rounds={sortRounds(rows.map(r => r.round_label))} analytes={[...new Map(rows.map(r => [r.analyte_code, r.analyte_name]))]} events={events} canWrite={canWrite} onChanged={refresh} />
          {canWrite && scheme && <AdminFailure scheme={scheme} rounds={sortRounds(rows.map(r => r.round_label))} onCreated={id => { refresh(); setTab('em_tratamento'); setOpenCase(id) }} />}
        </div>
      </>}
      {openCase !== null && <CaseView key={openCase} id={openCase} me={me} onChanged={refresh} onDirty={onDirty} />}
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
          <div style={{ fontSize: '.8125rem' }}>{ev.text}</div>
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
