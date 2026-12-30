// Cobertura de critérios: para cada analito inscrito (programas activos), há critério que o
// motor aplica e ETa? Mostra o que está pronto a avaliar e as lacunas a preencher.
import { useEffect, useMemo, useState } from 'react'
import { coverageApi, type Coverage as Cov, type CoverageRow, type CoverageState } from '../api'

const STATE: Record<CoverageState, { label: string; cls: string; hint: string }> = {
  pronto: { label: 'Pronto a avaliar', cls: 'ok', hint: 'Critério BIAS/SDI e ETa disponíveis' },
  falta_eta: { label: 'Falta ETa', cls: 'warn', hint: 'O código Edeia não tem ETa% na tabela' },
  motor_por_implementar: { label: 'Critério não suportado', cls: 'na', hint: 'Há critério (ex.: qualitativo), mas a avaliação automática ainda só aplica BIAS/SDI' },
  sem_criterio: { label: 'Sem critério', cls: 'fail', hint: 'O código interno não tem linha activa na tabela de critérios' },
  sem_codigo: { label: 'Sem código interno', cls: 'fail', hint: 'O programa ainda não tem código interno' },
}
const ORDER: CoverageState[] = ['pronto', 'falta_eta', 'motor_por_implementar', 'sem_criterio', 'sem_codigo']
// Cores da barra: estado = cor + rótulo (nunca só cor).
const FILL: Record<CoverageState, string> = {
  pronto: '#2e8540', falta_eta: '#c98a00', motor_por_implementar: '#8a9099', sem_criterio: '#b42318', sem_codigo: '#7a1c1c',
}

interface SchemeSummary { id: number; provider: string; code: string | null; org: string | null; name: string; n: Record<CoverageState, number>; total: number }

export function Coverage() {
  const [cov, setCov] = useState<Cov | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [state, setState] = useState<CoverageState | ''>('')
  const [q, setQ] = useState('')
  useEffect(() => {
    let live = true
    coverageApi.get().then(r => { if (live) setCov(r) }).catch(e => setError(String(e.message ?? e)))
    return () => { live = false }
  }, [])

  const schemes = useMemo(() => {
    const m = new Map<number, SchemeSummary>()
    for (const r of cov?.analitos ?? []) {
      const s = m.get(r.scheme_id) ?? { id: r.scheme_id, provider: r.provider, code: r.internal_code, org: r.org_code, name: r.scheme_name, n: { pronto: 0, falta_eta: 0, motor_por_implementar: 0, sem_criterio: 0, sem_codigo: 0 }, total: 0 }
      s.n[r.state] += 1; s.total += 1; m.set(r.scheme_id, s)
    }
    return [...m.values()].sort((a, b) => a.n.pronto / a.total - b.n.pronto / b.total || a.provider.localeCompare(b.provider))
  }, [cov])

  const rows = useMemo(() => {
    const needle = q.trim().toLowerCase()
    return (cov?.analitos ?? []).filter((r: CoverageRow) => (!state || r.state === state) &&
      (!needle || [r.parameter, r.edeia_code, r.internal_code, r.org_code, r.scheme_name].some(v => v?.toLowerCase().includes(needle))))
  }, [cov, state, q])

  if (!cov) return <div className="card muted">{error ?? 'A calcular a cobertura…'}</div>
  const total = cov.analitos.length
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <section className="card" aria-label="Resumo da cobertura">
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap', alignItems: 'center' }}>
          <h2>Cobertura de critérios — {total} analitos inscritos</h2>
          <a className="btn sec" style={{ display: 'inline-flex', alignItems: 'center', textDecoration: 'none' }} href={coverageApi.xlsxUrl}>Exportar Excel das lacunas</a>
        </div>
        <div className="bar" role="img" aria-label={ORDER.map(s => `${STATE[s].label}: ${cov.contagens[s]}`).join('; ')}
          style={{ display: 'flex', gap: 2, height: 14 }}>
          {ORDER.filter(s => cov.contagens[s] > 0).map(s => (
            <span key={s} title={`${STATE[s].label}: ${cov.contagens[s]}`} style={{ flex: cov.contagens[s], background: FILL[s], borderRadius: 3 }} />
          ))}
        </div>
        <div className="kpis">
          {ORDER.map(s => (
            <button key={s} className={`card kpi ${state === s ? 'sel' : ''}`} style={{ textAlign: 'left', cursor: 'pointer', font: 'inherit', borderColor: state === s ? 'var(--ink)' : undefined }}
              onClick={() => setState(state === s ? '' : s)} aria-pressed={state === s} title={STATE[s].hint}>
              <div className="muted" style={{ display: 'flex', gap: 6, alignItems: 'center' }}><span aria-hidden="true" style={{ width: 10, height: 10, borderRadius: 2, background: FILL[s], display: 'inline-block' }} />{STATE[s].label}</div>
              <div className="v num">{cov.contagens[s]}</div>
              <div className="muted num">{total ? Math.round(cov.contagens[s] / total * 100) : 0}%</div>
            </button>
          ))}
        </div>
        <div className="muted">Tabelas usadas: critérios <span className="mono">{cov.tabela_criterios}</span> · ETa <span className="mono">{cov.tabela_eta}</span> (as mais recentes; ETa mais exigente quando os níveis divergem).</div>
      </section>
      <div className="row">
        <section className="card" aria-label="Por programa">
          <h2>Por programa <span className="muted">(menos preparados primeiro)</span></h2>
          <div className="scroll" style={{ maxHeight: 560 }}>
            <table className="t">
              <thead><tr><th>Interno</th><th>Programa</th><th className="r">Prontos</th><th style={{ width: 140 }}>Estado</th></tr></thead>
              <tbody>{schemes.map(s => (
                <tr key={s.id}>
                  <td className="mono" style={{ whiteSpace: 'nowrap', fontWeight: 600 }}>{s.code ?? <span className="chip none">a fornecer</span>}</td>
                  <td>{s.name}<div className="dim" style={{ fontSize: '.75rem' }}>{s.provider} {s.org ?? ''}</div></td>
                  <td className="r num" style={{ whiteSpace: 'nowrap' }}>{s.n.pronto}/{s.total}</td>
                  <td><div style={{ display: 'flex', gap: 1, height: 10 }} title={ORDER.filter(k => s.n[k]).map(k => `${STATE[k].label}: ${s.n[k]}`).join(' · ')}>
                    {ORDER.filter(k => s.n[k]).map(k => <span key={k} style={{ flex: s.n[k], background: FILL[k], borderRadius: 2 }} />)}
                  </div></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </section>
        <section className="card" aria-label="Analitos">
          <div className="toolbar">
            <h2 style={{ flex: '1 1 auto' }}>Analitos {state ? `· ${STATE[state].label}` : ''}</h2>
            <input className="in" type="search" placeholder="Pesquisar analito, código…" aria-label="Pesquisar analito" value={q} onChange={e => setQ(e.target.value)} />
          </div>
          <div className="muted">{rows.length} de {total} · clique num indicador acima para filtrar por estado</div>
          <div className="scroll" style={{ maxHeight: 560 }}>
            <table className="t">
              <thead><tr><th>Edeia</th><th>Parâmetro</th><th>Programa</th><th className="r">ETa%</th><th>Estado</th></tr></thead>
              <tbody>{rows.map(r => (
                <tr key={`${r.scheme_id}-${r.edeia_code}`}>
                  <td className="mono">{r.edeia_code}</td>
                  <td>{r.parameter}</td>
                  <td style={{ whiteSpace: 'nowrap' }}><span className="mono">{r.internal_code ?? '—'}</span> <span className="dim">{r.org_code}</span></td>
                  <td className="r num" title={r.eta_note ?? undefined}>{r.eta_pct ?? '—'}{r.eta_note && <span className="dim"> *</span>}</td>
                  <td title={[STATE[r.state].hint, r.criterion_note].filter(Boolean).join(' · ')}><span className={`b ${STATE[r.state].cls}`}>{STATE[r.state].label}</span></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  )
}
