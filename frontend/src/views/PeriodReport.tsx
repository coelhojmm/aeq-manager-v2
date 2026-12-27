// Relatório por período e comprovativo de AEQ por analito (pedido de 18/12/2026).
// O cálculo é todo do servidor (o mesmo para ecrã, PDF e Excel); aqui só se escolhe o âmbito,
// se pré-visualiza a primeira página e se descarregam os ficheiros.
import { useEffect, useState } from 'react'
import { api, ApiError, periodReports, type AnalyteOption, type EquipmentOption, type Me, type PeriodQuery, type PeriodReport as Rep, type Scheme } from '../api'
import { KpiPanels, ReportHeader } from './ReportHeader'

const dateLabel = (v: string) => v.slice(0, 10).split('-').reverse().join('/')
const PURPOSES: [string, string][] = [
  ['', 'Não indicar'], ['auditoria', 'Auditoria ou acreditação'], ['cliente', 'Informação a cliente'],
  ['esclarecimento', 'Reclamação ou pedido de esclarecimento'], ['interno', 'Uso interno'],
]
const iso = (d: Date) => d.toISOString().slice(0, 10)

/** Predefinições de período: anos recentes e o mês anterior. */
function presets(today: Date): { label: string; desde: string; ate: string }[] {
  const y = today.getFullYear()
  const firstThis = new Date(Date.UTC(y, today.getMonth(), 1))
  const lastPrev = new Date(firstThis.getTime() - 86400000)
  const firstPrev = new Date(Date.UTC(lastPrev.getUTCFullYear(), lastPrev.getUTCMonth(), 1))
  return [
    { label: String(y - 1), desde: `${y - 1}-01-01`, ate: `${y - 1}-12-31` },
    { label: String(y), desde: `${y}-01-01`, ate: `${y}-12-31` },
    { label: 'Mês anterior', desde: iso(firstPrev), ate: iso(lastPrev) },
  ]
}

export function PeriodReport({ me }: { me: Me }) {
  const [pre] = useState(() => presets(new Date()))
  const [q, setQ] = useState<PeriodQuery>({ desde: pre[0].desde, ate: pre[0].ate, programas: [], analitos: [], responsavel: '', equipamentos: [], comentarios: [], finalidade: '', destinatario: '' })
  const [schemes, setSchemes] = useState<Scheme[]>([])
  const [analytes, setAnalytes] = useState<AnalyteOption[]>([])
  const [equipment, setEquipment] = useState<EquipmentOption[]>([])
  const [search, setSearch] = useState('')
  const [rep, setRep] = useState<Rep | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.schemes().then(setSchemes).catch(() => setSchemes([]))
    periodReports.equipment().then(setEquipment).catch(() => setEquipment([]))
    periodReports.analytes().then(setAnalytes).catch(() => setAnalytes([]))
  }, [])

  useEffect(() => {
    if (!q.desde || !q.ate) return
    let live = true
    const t = setTimeout(() => {
      periodReports.get(q)
        .then(r => { if (live) { setRep(r); setError(null) } })
        .catch(e => { if (live) { setRep(null); setError(e instanceof ApiError ? e.message : String(e)) } })
    }, 250)
    return () => { live = false; clearTimeout(t) }
  }, [q])

  const toggleScheme = (c: string) => setQ(v => ({ ...v, programas: v.programas.includes(c) ? v.programas.filter(x => x !== c) : [...v.programas, c] }))
  const toggleEquipment = (n: string) => setQ(v => ({ ...v, equipamentos: v.equipamentos.includes(n) ? v.equipamentos.filter(x => x !== n) : [...v.equipamentos, n] }))
  const toggleComment = (id: number) => setQ(v => ({ ...v, comentarios: v.comentarios.includes(id) ? v.comentarios.filter(x => x !== id) : [...v.comentarios, id] }))
  const addAnalyte = (c: number) => { setQ(v => (v.analitos.includes(c) ? v : { ...v, analitos: [...v.analitos, c] })); setSearch('') }
  const removeAnalyte = (c: number) => setQ(v => ({ ...v, analitos: v.analitos.filter(x => x !== c) }))
  const name = (c: number) => analytes.find(a => a.code === c)?.name ?? String(c)
  const matches = search.trim().length < 2 ? [] : analytes
    .filter(a => !q.analitos.includes(a.code))
    .filter(a => `${a.name} ${a.code}`.toLowerCase().includes(search.trim().toLowerCase()))
    .slice(0, 8)
  const s = rep?.resumo
  const linkStyle = { display: 'inline-flex', alignItems: 'center', textDecoration: 'none' } as const

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <section className="card">
        <h2>Relatórios e comprovativos</h2>
        <div className="muted">
          Relatório por período (mensal, semestral, anual) ou comprovativo de AEQ de analitos ou equipamentos concretos, por exemplo
          para auditorias e clientes. O período conta pela data de tratamento de cada ensaio. Sem escolhas, entram todos.
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'end' }}>
          <label className="fld">Desde
            <input className="in" type="date" value={q.desde} onChange={e => setQ(v => ({ ...v, desde: e.target.value }))} />
          </label>
          <label className="fld">Até
            <input className="in" type="date" value={q.ate} onChange={e => setQ(v => ({ ...v, ate: e.target.value }))} />
          </label>
          <div role="group" aria-label="Período rápido" style={{ display: 'flex' }}>
            {pre.map(p => (
              <button key={p.label} className={`seg ${q.desde === p.desde && q.ate === p.ate ? 'on' : ''}`}
                onClick={() => setQ(v => ({ ...v, desde: p.desde, ate: p.ate }))}>{p.label}</button>
            ))}
          </div>
          <label className="fld" style={{ minWidth: 220 }}>Responsável
            <input className="in" placeholder={s?.responsavel ?? 'José Coelho'} value={q.responsavel}
              onChange={e => setQ(v => ({ ...v, responsavel: e.target.value }))} />
          </label>
        </div>
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
          <span className="muted">Programas</span>
          <div role="group" aria-label="Programas" style={{ display: 'flex', flexWrap: 'wrap' }}>
            {schemes.map(sc => (
              <button key={sc.code} className={`seg ${q.programas.includes(sc.code) ? 'on' : ''}`} onClick={() => toggleScheme(sc.code)}>{sc.code}</button>
            ))}
          </div>
          {q.programas.length === 0 && <span className="muted">(todos)</span>}
        </div>
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
          <span className="muted">Equipamentos</span>
          <div role="group" aria-label="Equipamentos" style={{ display: 'flex', flexWrap: 'wrap' }}>
            {equipment.map(e => (
              <button key={e.nome} className={`seg ${q.equipamentos.includes(e.nome) ? 'on' : ''}`} aria-pressed={q.equipamentos.includes(e.nome)}
                title={`${e.modelo ? `${e.modelo} · ` : ''}${e.programas.join(', ')}`} onClick={() => toggleEquipment(e.nome)}>{e.nome}</button>
            ))}
          </div>
          {q.equipamentos.length === 0 && <span className="muted">(todos)</span>}
        </div>
        <div style={{ display: 'flex', gap: 12, alignItems: 'start', flexWrap: 'wrap' }}>
          <label className="fld" style={{ minWidth: 320, position: 'relative' }}>Analitos (comprovativo)
            <input className="in" placeholder="Escreva parte do nome ou o código Edeia" value={search} onChange={e => setSearch(e.target.value)} />
            {matches.length > 0 && (
              <ul role="listbox" aria-label="Analitos encontrados" className="card" style={{ position: 'absolute', top: '100%', left: 0, right: 0, zIndex: 5, margin: 0, padding: 4, listStyle: 'none' }}>
                {matches.map(a => (
                  <li key={a.code}>
                    <button className="btn sec" style={{ width: '100%', justifyContent: 'space-between', display: 'flex', border: 0 }} onClick={() => addAnalyte(a.code)}>
                      <span>{a.name}</span><span className="dim">{a.code} · {a.programas.join(', ')}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </label>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', paddingTop: 22 }} aria-label="Analitos escolhidos">
            {q.analitos.length === 0 && <span className="muted">(todos os analitos)</span>}
            {q.analitos.map(c => (
              <span key={c} className="chip" style={{ alignItems: 'center', gap: 6 }}>
                {name(c)} ({c})
                <button aria-label={`Retirar ${name(c)}`} onClick={() => removeAnalyte(c)} style={{ border: 0, background: 'none', cursor: 'pointer', padding: 0 }}>×</button>
              </span>
            ))}
          </div>
        </div>
        <div style={{ display: 'flex', gap: 12, alignItems: 'end', flexWrap: 'wrap' }}>
          <label className="fld" style={{ minWidth: 280 }}>Finalidade (opcional)
            <select className="in" value={q.finalidade} onChange={e => setQ(v => ({ ...v, finalidade: e.target.value }))}>
              {PURPOSES.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
            </select>
          </label>
          <label className="fld" style={{ minWidth: 320 }}>Destinatário ou referência (opcional)
            <input className="in" maxLength={120} value={q.destinatario} onChange={e => setQ(v => ({ ...v, destinatario: e.target.value }))} />
          </label>
          <span className="muted" style={{ paddingBottom: 9 }}>
            {q.finalidade === 'esclarecimento'
              ? <strong>Se for um doente, use o n.º do processo ou da reclamação, nunca o nome.</strong>
              : 'Só identificam o documento: não mudam os resultados nem as falhas mostradas.'}
          </span>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <a className="btn" style={linkStyle} href={periodReports.pdfUrl(q)}>Exportar PDF</a>
          <a className="btn sec" style={linkStyle} href={periodReports.xlsxUrl(q)}>Exportar Excel</a>
        </div>
        {error && <div className="err" role="alert">{error}</div>}
      </section>

      {rep && s && (
        <section className="card">
          <ReportHeader title={rep.titulo} subtitle={`Área ${s.area}`}
            right={`${dateLabel(s.desde)} a ${dateLabel(s.ate)}`} rightSub="pela data de tratamento"
            meta={[['Gerado em', `${dateLabel(s.elaborado_em)} por ${me.utilizador}`], ['Responsável', s.responsavel]]} />
          <dl className="rep-focus">
            {rep.destaque.map(([k, v], i) => <div key={k} className={i < 2 ? 'main' : ''}><dt>{k}</dt><dd>{v}</dd></div>)}
          </dl>
          <KpiPanels groups={rep.indicadores} />
          <div className="muted">{rep.nota}</div>
          {s.ensaios_sem_data_tratamento.length > 0 && (
            <div className="b warn" role="note" style={{ whiteSpace: 'normal', padding: '8px 12px' }}>
              Não incluídos por não terem data de tratamento: {s.ensaios_sem_data_tratamento.join(', ')}. Registe a data em «Relatório mensal».
            </div>
          )}
          <h3 className="rep-h">Falhas e respectivo tratamento</h3>
          {rep.falhas.length === 0 ? <div className="muted">Sem falhas no período e âmbito indicados.</div> : <>
            <div className="muted">
              A causa, a justificação e as acções do caso entram sempre no documento. Os comentários foram escritos para uso interno:
              reveja-os e assinale só os que podem ser lidos pelo destinatário.
            </div>
            <div className="scroll">
              <table className="t">
                <thead><tr><th>Analito</th><th>Ensaio</th><th>Amostra</th><th>Equip.</th><th>Causa</th><th style={{ minWidth: 360 }}>Tratamento e comentários</th><th>Estado</th></tr></thead>
                <tbody>
                  {rep.falhas.map(f => (
                    <tr key={f.result_key_id}>
                      <td>{f.analito}</td><td>{f.programa} · {f.ronda}</td><td>{f.amostra}</td><td>{f.equipamento ?? '—'}</td>
                      <td>{f.causa}{f.subcategoria ? ` (${f.subcategoria})` : ''}{f.imputavel_metodo ? '' : ' — não imputável ao método'}</td>
                      <td style={{ whiteSpace: 'normal' }}>
                        {f.tratamento.map(([k, v], i) => <div key={i}><strong>{k}:</strong> {v}</div>)}
                        {f.tratamento.length === 0 && <span className="dim">Causa e justificação por registar.</span>}
                        {f.comentarios_disponiveis.map(c => (
                          <label key={c.id} style={{ display: 'flex', gap: 8, alignItems: 'start', marginTop: 6 }}>
                            <input type="checkbox" checked={q.comentarios.includes(c.id)} onChange={() => toggleComment(c.id)} aria-label={`Incluir o comentário: ${c.texto}`} />
                            <span className={q.comentarios.includes(c.id) ? '' : 'dim'}>{c.texto}</span>
                          </label>
                        ))}
                      </td>
                      <td>{f.caso_id === null ? <span className="b warn">por tratar</span> : <span className="b na">{f.estado_caso}</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>}
          <div className="muted">{rep.resultados.length} resultado(s) seguem no PDF, agrupados por analito, e no Excel.</div>
          <details>
            <summary>Documentos de origem ({rep.documentos.length}) e SHA-256</summary>
            <p className="muted">
              Relatórios do organizador de onde vieram estes resultados. O SHA-256 é a impressão digital de cada PDF: se o ficheiro mudar,
              o código deixa de coincidir. Serve para mostrar, numa auditoria, que o relatório consultado é o que foi importado. Não vai no PDF.
            </p>
            <table className="t nosticky">
              <thead><tr><th>Programa</th><th>Documento</th><th>SHA-256</th></tr></thead>
              <tbody>
                {rep.documentos.map(d => (
                  <tr key={d.sha256}><td>{d.programa}</td>
                    <td><a href={`/api/documentos/${d.id}/pdf`} target="_blank" rel="noopener">{d.nome}</a></td>
                    <td className="mono" style={{ wordBreak: 'break-all' }}>{d.sha256}</td></tr>
                ))}
              </tbody>
            </table>
          </details>
        </section>
      )}
    </div>
  )
}
