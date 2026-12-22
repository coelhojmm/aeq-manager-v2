// Estrutura da aplicação: sessão → cabeçalho (pesquisa de analito, programa, ronda) → vistas.
import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, ApiError, type Me, type ResultRow, type Scheme } from './api'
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
  { id: 'records', label: 'Registos e acções' },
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
  // Resultado aberto no ecrã da falha (null = vistas normais).
  const [failure, setFailure] = useState<number | null>(null)
  const [version, setVersion] = useState(0) // incrementa após uma escrita → recarrega
  const changed = useCallback(() => setVersion(v => v + 1), [])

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

  function handle(err: unknown) {
    if (err instanceof ApiError && err.status === 401) setMe(null)
    else setError(err instanceof Error ? err.message : String(err))
  }

  /** Abre o menu Analito a partir de qualquer sítio (pesquisa, Resultados, Visão geral, Pareto). */
  function openAnalyte(code: number, from: Origin | null = null) {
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

  const current = schemes.find(s => s.code === scheme)
  return (
    <div className="page">
      <header style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'flex-end', justifyContent: 'space-between', gap: 16 }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          <div className="eyebrow">AEQ Manager 2.0</div>
          <h1 style={{ margin: 0, fontSize: 26 }}>Avaliação Externa da Qualidade — Core</h1>
          <div className="muted">{view === 'analyte' ? 'Todos os programas com resultados do analito' : current ? `${current.provider} · ${current.code} ${current.name}` : 'Sem programas importados'}</div>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center', flex: '1 1 440px', justifyContent: 'flex-end' }}>
          <AnalyteSearch onPick={c => openAnalyte(c)} version={version} />
          <span className="muted">{me.nome} ({ROLE_LABEL[me.perfil]})</span>
          <button className="btn sec" onClick={() => api.logout().finally(() => setMe(null))}>Sair</button>
        </div>
      </header>

      {/* O menu Analito mostra todos os programas: aí estes selectores não se aplicam. */}
      {view !== 'analyte' && (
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
          <button key={v.id} className={`nav ${view === v.id ? 'on' : ''}`} onClick={() => { setFailure(null); setView(v.id) }}>{v.label}</button>
        ))}
      </nav>

      {error && <div className="err" role="alert">{error}</div>}

      {failure !== null && <FailureWorkspace key={failure} id={failure} me={me} onClose={() => setFailure(null)} onChanged={changed} />}
      {failure === null && view === 'overview' && (
        <Overview rows={visible} rounds={round ? [round] : rounds}
          onPick={openFromRow} onTreat={setFailure} />
      )}
      {failure === null && view === 'results' && <Results rows={visible} onTreat={setFailure} onAnalyte={openFromRow} returnTo={origin?.id} />}
      {/* Fica montada (escondida) enquanto se trata uma falha, para manter as rondas e filtros escolhidos. */}
      {view === 'analyte' && (
        <div hidden={failure !== null}>
          <Analyte analyte={analyte} origin={origin} me={me} onChanged={changed} onTreat={setFailure} version={version} onError={handle} />
        </div>
      )}
      {failure === null && view === 'reports' && <Reports me={me} onTreat={setFailure} />}
      {failure === null && view === 'sigma' && <Sigma />}
      {/* Fica montada (escondida) enquanto se trata uma falha, para voltar ao mesmo mapa e célula. */}
      {view === 'performance' && (
        <div hidden={failure !== null}>
          <Performance onAnalyte={c => openAnalyte(c)} onTreat={setFailure} version={version} />
        </div>
      )}
      {failure === null && view === 'equipment' && <Equipment me={me} />}
      {failure === null && view === 'programs' && <Programs me={me} />}
      {failure === null && view === 'records' && <Records me={me} scheme={scheme} rows={rows} onChanged={changed} onTreat={setFailure} />}
    </div>
  )
}
