// Estrutura da aplicação: sessão → cabeçalho (programa, ronda) → vistas.
import { useEffect, useMemo, useState } from 'react'
import { api, ApiError, type Me, type ResultRow, type Scheme } from './api'
import { sortRounds } from './format'
import { Login } from './views/Login'
import { Overview } from './views/Overview'
import { Results } from './views/Results'

type View = 'overview' | 'results'
const VIEWS: { id: View; label: string }[] = [
  { id: 'overview', label: 'Visão geral' },
  { id: 'results', label: 'Resultados' },
]
const ROLE_LABEL = { leitura: 'leitura', tecnico: 'técnico', admin: 'administrador' }

export default function App() {
  const [me, setMe] = useState<Me | null | undefined>(undefined) // undefined = a verificar
  const [schemes, setSchemes] = useState<Scheme[]>([])
  const [scheme, setScheme] = useState<string | null>(null)
  const [round, setRound] = useState<string | null>(null)
  const [analyte, setAnalyte] = useState<number | null>(null)
  const [rows, setRows] = useState<ResultRow[]>([])
  const [view, setView] = useState<View>('overview')
  const [error, setError] = useState<string | null>(null)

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
  }, [me, scheme])

  function handle(err: unknown) {
    if (err instanceof ApiError && err.status === 401) setMe(null)
    else setError(err instanceof Error ? err.message : String(err))
  }

  const rounds = useMemo(() => sortRounds(rows.map(r => r.round_label)), [rows])
  const visible = useMemo(
    () => rows.filter(r => (!round || r.round_label === round) && (analyte === null || r.analyte_code === analyte)),
    [rows, round, analyte],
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
          <div className="muted">{current ? `${current.provider} · ${current.code} ${current.name}` : 'Sem programas importados'}</div>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center' }}>
          <div role="group" aria-label="Programa" style={{ display: 'flex' }}>
            {schemes.map(s => (
              <button key={s.code} className={`seg ${s.code === scheme ? 'on' : ''}`} onClick={() => { setScheme(s.code); setRound(null); setAnalyte(null) }}>{s.code}</button>
            ))}
          </div>
          <div role="group" aria-label="Ronda" style={{ display: 'flex' }}>
            <button className={`seg ${round === null ? 'on' : ''}`} onClick={() => setRound(null)}>Todas</button>
            {rounds.map(r => (
              <button key={r} className={`seg ${round === r ? 'on' : ''}`} onClick={() => setRound(r)}>{r}</button>
            ))}
          </div>
          <span className="muted">{me.nome} ({ROLE_LABEL[me.perfil]})</span>
          <button className="btn sec" onClick={() => api.logout().finally(() => setMe(null))}>Sair</button>
        </div>
      </header>

      <nav aria-label="Vistas" style={{ display: 'flex', gap: 4, borderBottom: '1px solid #d5d8de' }}>
        {VIEWS.map(v => (
          <button key={v.id} className={`nav ${view === v.id ? 'on' : ''}`} onClick={() => setView(v.id)}>{v.label}</button>
        ))}
      </nav>

      {error && <div className="err" role="alert">{error}</div>}
      {analyte !== null && (
        <div className="muted">
          Filtrado por analito: <b>{rows.find(r => r.analyte_code === analyte)?.analyte_name}</b>{' '}
          <button className="btn sec" style={{ minHeight: 28 }} onClick={() => setAnalyte(null)}>Limpar filtro</button>
        </div>
      )}

      {view === 'overview' && (
        <Overview rows={visible} rounds={round ? [round] : rounds}
          onPick={r => { setAnalyte(r.analyte_code); setView('results') }} />
      )}
      {view === 'results' && <Results rows={visible} />}
    </div>
  )
}
