// Estrutura da aplicação: sessão → cabeçalho (pesquisa de analito, programa, ronda) → vistas.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, ApiError, records, type Me, type ResultRow, type Scheme, type WorkList } from './api'
import { sortRounds } from './format'
import type { Origin } from './rounds'
import { Login } from './views/Login'
import { Analyte } from './views/Analyte'
import { AnalyteSearch } from './views/AnalyteSearch'
import { Equipment } from './views/Equipment'
import { FailureWorkspace } from './views/FailureWorkspace'
import { Overview } from './views/Overview'
import { Reports } from './views/Reports'
import { Performance } from './views/Performance'
import { Sigma } from './views/Sigma'
import { Programs } from './views/Programs'
import { Records } from './views/Records'
import { Results } from './views/Results'

type View = 'overview' | 'results' | 'analyte' | 'records' | 'reports' | 'performance' | 'sigma' | 'equipment' | 'programs'
const VIEWS: { id: View; label: string }[] = [
  { id: 'overview', label: 'Visão geral' },
  { id: 'results', label: 'Resultados' },
  { id: 'analyte', label: 'Analito' },
  { id: 'records', label: 'Tratamento' },
  { id: 'reports', label: 'Relatórios' },
  { id: 'performance', label: 'Desempenho (Pareto)' },
  { id: 'sigma', label: 'Sigma AEQ' },
  { id: 'equipment', label: 'Equipamentos' },
  { id: 'programs', label: 'Programas AEQ' },
]
const ROLE_LABEL = { leitura: 'leitura', tecnico: 'técnico', admin: 'administrador' }

export default function App() {
  const [me, setMe] = useState<Me | null | undefined>(undefined) // undefined = a verificar
  const [schemes, setSchemes] = useState<Scheme[]>([])
  const [scheme, setScheme] = useState<string | null>(null)
  const [round, setRound] = useState<string | null>(null)
  const [analyte, setAnalyte] = useState<number | null>(null)
  // Resultado de onde se abriu o menu Analito (null = pesquisa ou Pareto, sem ronda de origem).
  const [origin, setOrigin] = useState<Origin | null>(null)
  const [rows, setRows] = useState<ResultRow[]>([])
  const [view, setView] = useState<View>('overview')
  const [error, setError] = useState<string | null>(null)
  // Página do resultado (tratar ou comentar); null = vistas normais.
  const [failure, setFailure] = useState<number | null>(null)
  const [version, setVersion] = useState(0) // incrementa após uma escrita → recarrega
  const changed = useCallback(() => setVersion(v => v + 1), [])
  const [work, setWork] = useState<WorkList | null>(null) // lista de tratamento, todos os programas
  // Texto por guardar na página do resultado, e posição da vista a que se volta.
  const dirty = useRef(false)
  const scroll = useRef(0)
  const mayLeave = () => {
    if (dirty.current && !window.confirm('Tem texto por guardar. Sair sem guardar?')) return false
    dirty.current = false
    return true
  }
  function openResult(id: number) {
    if (!mayLeave()) return
    if (failure === null) scroll.current = window.scrollY
    setFailure(id)
    window.scrollTo(0, 0)
  }
  function closeResult() {
    if (!mayLeave()) return
    setFailure(null)
    requestAnimationFrame(() => window.scrollTo(0, scroll.current))
  }

  useEffect(() => {
    api.me().then(setMe).catch(() => setMe(null))
  }, [])

  useEffect(() => {
    if (!me) return
    api.schemes().then(s => {
      setSchemes(s)
      setScheme(cur => cur ?? s[0]?.code ?? null)
    }).catch(handle)
  }, [me])

  useEffect(() => {
    if (!me || !scheme) return
    api.results(scheme).then(setRows).catch(handle)
  }, [me, scheme, version])

  useEffect(() => {
    if (!me) return
    records.work().then(setWork).catch(handle)
  }, [me, version])

  function handle(err: unknown) {
    if (err instanceof ApiError && err.status === 401) setMe(null)
    else setError(err instanceof Error ? err.message : String(err))
  }

  /** Abre o menu Analito a partir de qualquer sítio (pesquisa, Resultados, Visão geral, Pareto). */
  function openAnalyte(code: number, from: Origin | null = null) {
    if (!mayLeave()) return
    setFailure(null)
    setAnalyte(code)
    setOrigin(from)
    setView('analyte')
    window.scrollTo(0, 0)
  }
  const openFromRow = (r: ResultRow) => openAnalyte(r.analyte_code, { id: r.result_key_id, scheme: r.scheme_code, round: r.round_label })

  const rounds = useMemo(() => sortRounds(rows.map(r => r.round_label)), [rows])
  const visible = useMemo(
    () => rows.filter(r => !round || r.round_label === round),
    [rows, round],
  )

  if (me === undefined) return <div className="page muted">A carregar…</div>
  if (me === null) return <Login onLogin={setMe} />

  const queue = (work?.resultados ?? []).filter(r => r.treatment === 'por_tratar').map(r => r.result_key_id)
  // Vistas que não dependem do programa e da ronda escolhidos no cabeçalho.
  const allPrograms = view === 'analyte' || view === 'records' || failure !== null
  const current = schemes.find(s => s.code === scheme)
  return (
    <div className="page">
      <header style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'flex-end', justifyContent: 'space-between', gap: 16 }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          <div className="eyebrow">AEQ Manager 2.0</div>
          <h1 style={{ margin: 0, fontSize: 26 }}>Avaliação Externa da Qualidade — Core</h1>
          <div className="muted">{failure !== null ? 'Página do resultado' : view === 'analyte' ? 'Todos os programas com resultados do analito' : view === 'records' ? 'Falhas e comentários de todos os programas' : current ? `${current.provider} · ${current.code} ${current.name}` : 'Sem programas importados'}</div>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center', flex: '1 1 440px', justifyContent: 'flex-end' }}>
          <AnalyteSearch onPick={c => openAnalyte(c)} version={version} />
          <span className="muted">{me.nome} ({ROLE_LABEL[me.perfil]})</span>
          <button className="btn sec" onClick={() => api.logout().finally(() => setMe(null))}>Sair</button>
        </div>
      </header>

      {/* Analito, Tratamento e a página do resultado mostram todos os programas: aí os selectores não se aplicam. */}
      {!allPrograms && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center' }}>
          <div role="group" aria-label="Programa" style={{ display: 'flex' }}>
            {schemes.map(s => (
              <button key={s.code} className={`seg ${s.code === scheme ? 'on' : ''}`} onClick={() => { setScheme(s.code); setRound(null) }}>{s.code}</button>
            ))}
          </div>
          <div role="group" aria-label="Ronda" style={{ display: 'flex' }}>
            <button className={`seg ${round === null ? 'on' : ''}`} onClick={() => setRound(null)}>Todas</button>
            {rounds.map(r => (
              <button key={r} className={`seg ${round === r ? 'on' : ''}`} onClick={() => setRound(r)}>{r}</button>
            ))}
          </div>
        </div>
      )}

      <nav aria-label="Vistas" style={{ display: 'flex', gap: 4, borderBottom: '1px solid #d5d8de' }}>
        {VIEWS.map(v => (
          <button key={v.id} className={`nav ${view === v.id ? 'on' : ''}`} onClick={() => { if (mayLeave()) { setFailure(null); setView(v.id) } }}>{v.label}{v.id === 'records' && queue.length > 0 && <span className="count" title="Por tratar">{queue.length}</span>}</button>
        ))}
      </nav>

      {error && <div className="err" role="alert">{error}</div>}

      {failure !== null && <FailureWorkspace key={failure} id={failure} me={me} queue={queue} onOpen={openResult} onClose={closeResult} onChanged={changed} onDirty={d => { dirty.current = d }} />}
      {/* Estas vistas ficam montadas (escondidas) enquanto se trata um resultado, para voltar ao mesmo sítio e filtros. */}
      <div hidden={failure !== null}>
        {view === 'overview' && <Overview rows={visible} rounds={round ? [round] : rounds} onPick={openFromRow} onTreat={openResult} />}
        {view === 'results' && <Results rows={visible} onTreat={openResult} onAnalyte={openFromRow} returnTo={origin?.id} />}
        {view === 'analyte' && <Analyte analyte={analyte} origin={origin} me={me} onChanged={changed} onTreat={openResult} version={version} onError={handle} />}
        {view === 'performance' && <Performance onAnalyte={c => openAnalyte(c)} onTreat={openResult} version={version} />}
        {view === 'records' && <Records me={me} work={work} schemes={schemes} scheme={scheme} rows={rows} onScheme={c => { setScheme(c); setRound(null) }} onChanged={changed} onTreat={openResult} onDirty={d => { dirty.current = d }} />}
      </div>
      {failure === null && view === 'reports' && <Reports me={me} onTreat={openResult} />}
      {failure === null && view === 'sigma' && <Sigma />}
      {failure === null && view === 'equipment' && <Equipment me={me} />}
      {failure === null && view === 'programs' && <Programs me={me} />}
    </div>
  )
}
