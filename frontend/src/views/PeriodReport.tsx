// Relatório por período e comprovativo de AEQ por analito (pedido de 18/12/2026).
// O cálculo é todo do servidor (o mesmo para ecrã, PDF e Excel); aqui só se escolhe o âmbito,
// se pré-visualiza a primeira página e se descarregam os ficheiros.
import { useEffect, useState } from 'react'
import { api, ApiError, periodReports, type AnalyteOption, type Me, type PeriodQuery, type PeriodReport as Rep, type Scheme } from '../api'
import { dec } from '../format'
import { ReportHeader } from './ReportHeader'

const dateLabel = (v: string) => v.slice(0, 10).split('-').reverse().join('/')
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
  const [q, setQ] = useState<PeriodQuery>({ desde: pre[0].desde, ate: pre[0].ate, programas: [], analitos: [], responsavel: '' })
  const [schemes, setSchemes] = useState<Scheme[]>([])
  const [analytes, setAnalytes] = useState<AnalyteOption[]>([])
  const [search, setSearch] = useState('')
  const [rep, setRep] = useState<Rep | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.schemes().then(setSchemes).catch(() => setSchemes([]))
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
          Relatório por período (mensal, semestral, anual) ou comprovativo de AEQ de analitos concretos, por exemplo para auditorias
          externas. O período conta pela data de tratamento de cada ensaio. Sem programas ou analitos escolhidos, entram todos.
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
          <label className="fld" style={{ minWidth: 220 }}>Responsável pela elaboração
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
        <div style={{ display: 'flex', gap: 8 }}>
          <a className="btn" style={linkStyle} href={periodReports.pdfUrl(q)}>Exportar PDF</a>
          <a className="btn sec" style={linkStyle} href={periodReports.xlsxUrl(q)}>Exportar Excel</a>
        </div>
        {error && <div className="err" role="alert">{error}</div>}
      </section>

      {rep && s && (
        <section className="card">
          <ReportHeader title={rep.titulo} subtitle={`Área ${s.area} · primeira página`}
            right={`${dateLabel(s.desde)} a ${dateLabel(s.ate)}`} rightSub="pela data de tratamento"
            meta={[['Elaborado em', dateLabel(s.elaborado_em)], ['Gerado por', me.utilizador], ['Responsável', s.responsavel]]} />
          <div className="rep-panels four">
            <Tile label="Resultados avaliados" value={String(s.resultados_avaliados)} sub={`${s.analitos_avaliados} analito(s)`} />
            <Tile label="Falhas do método" value={String(s.falhas)} sub={`+ ${s.falhas_nao_imputaveis} não imputável(eis) ao método`} alert={s.falhas > 0} />
            <Tile label="Analitos com falha" value={String(s.analitos_com_falha)} sub={`de ${s.analitos_avaliados}`} alert={s.falhas > 0} />
            <Tile label="Percentagem de falhas" value={s.pct_falhas === null ? '—' : dec(s.pct_falhas, '%')} sub="falhas do método ÷ resultados avaliados" alert={s.falhas > 0} />
          </div>
          {s.ensaios_sem_data_tratamento.length > 0 && (
            <div className="b warn" role="note" style={{ whiteSpace: 'normal', padding: '8px 12px' }}>
              Não incluídos por não terem data de tratamento: {s.ensaios_sem_data_tratamento.join(', ')}. Registe a data em «Relatório mensal».
            </div>
          )}
          <table className="t" style={{ maxWidth: 720 }}>
            <tbody>
              {rep.primeira_pagina.map(([k, v]) => (
                <tr key={k}><td style={{ paddingLeft: k.startsWith(' ') ? 28 : undefined }} className={k.startsWith(' ') ? 'muted' : ''}>{k.trim()}</td><td className="r num">{v}</td></tr>
              ))}
            </tbody>
          </table>
          <div className="muted">{rep.nota}</div>
          <div className="muted">{rep.resultados.length} resultado(s) e {rep.documentos.length} documento(s) de origem (com SHA-256) seguem nas páginas seguintes do PDF e no Excel.</div>
        </section>
      )}
    </div>
  )
}

function Tile({ label, value, sub, alert }: { label: string; value: string; sub: string; alert?: boolean }) {
  return (
    <div className={`rep-panel ${alert ? 'alert' : ''}`}>
      <h3>{label}</h3>
      <div className="v num">{value}</div>
      <div className="l">{sub}</div>
    </div>
  )
}
