// Desempenho global e Pareto de falhas por analito e/ou equipamento (ponto 4 de 18/12/2026).
// O cálculo é do servidor (mesma contagem do relatório por período). Aqui mostra-se:
//   * Pareto das falhas do método, sempre com F/N, taxa e IC de Wilson 95 % (nunca só contagens);
//   * consumo do erro admissível: |BIAS|/ETa (mediana e máximo) por grupo;
//   * anos lado a lado (nunca empilhados), para se ver a tendência.
import { useEffect, useState } from 'react'
import { AnnualHeatmap, GlobalHeatmap } from './Heatmap'
import { api, ApiError, performanceApi, type PerfDimension, type PerfGroup, type Performance as Perf, type PerfQuery, type Scheme } from '../api'

const DIMS: { id: PerfDimension; label: string }[] = [
  { id: 'analito', label: 'Analito' },
  { id: 'equipamento', label: 'Equipamento' },
  { id: 'analito_equipamento', label: 'Analito × equipamento' },
]
const BAR = '#3a6fb0' // uma só cor: identidade única (falhas do método)

function groupLabel(g: PerfGroup): string {
  if (g.analito && g.equipamento) return `${g.analito} · ${g.equipamento}`
  return g.analito ?? g.equipamento ?? g.chave
}
/** Rótulos longos (ex.: «RDW-SD (componente do hemograma…)») cortados no gráfico; inteiros na tabela. */
const short = (s: string, n = 34) => (s.length > n ? `${s.slice(0, n - 1)}…` : s)
/** Rótulo no gráfico: corta o analito mas mantém sempre o equipamento visível (* = modelo declarado). */
function chartLabel(g: PerfGroup): string {
  const eq = g.equipamento?.replace(' (modelo declarado)', '*') ?? null
  if (g.analito && eq) return `${short(g.analito, 17)} · ${short(eq, 9)}`
  return short(g.analito ?? eq ?? g.chave, 26)
}
const rate = (g: { falhas: number; n: number; taxa_pct: string | null }) => `${g.falhas}/${g.n}${g.taxa_pct !== null ? ` (${g.taxa_pct.replace('.', ',')} %)` : ''}`
const ci = (c: [string, string] | null) => (c ? `${c[0].replace('.', ',')}–${c[1].replace('.', ',')} %` : '—')
const num = (s: string | null) => (s === null ? '—' : s.replace('.', ','))

type Mode = 'pareto' | 'global' | 'anual'
const MODES: { id: Mode; label: string }[] = [
  { id: 'pareto', label: 'Pareto' },
  { id: 'global', label: 'Mapa de calor: visão global' },
  { id: 'anual', label: 'Mapa de calor: evolução anual' },
]

export function Performance({ onAnalyte, onTreat, version = 0 }: { onAnalyte?: (code: number) => void; onTreat?: (id: number) => void; version?: number }) {
  const [mode, setMode] = useState<Mode>('pareto')
  const [y] = useState(() => new Date().getFullYear())
  const [q, setQ] = useState<PerfQuery>(() => ({ desde: `${y - 1}-01-01`, ate: `${y - 1}-12-31`, dimensao: 'analito', programas: [] }))
  const [schemes, setSchemes] = useState<Scheme[]>([])
  const [perf, setPerf] = useState<Perf | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => { api.schemes().then(setSchemes).catch(() => setSchemes([])) }, [])
  useEffect(() => {
    if (mode !== 'pareto' || !q.desde || !q.ate) return
    let live = true
    const t = setTimeout(() => {
      performanceApi.get(q)
        .then(r => { if (live) { setPerf(r); setError(null) } })
        .catch(e => { if (live) { setPerf(null); setError(e instanceof ApiError ? e.message : String(e)) } })
    }, 250)
    return () => { live = false; clearTimeout(t) }
  }, [q, mode, version])

  const toggleScheme = (c: string) => setQ(v => ({ ...v, programas: v.programas.includes(c) ? v.programas.filter(x => x !== c) : [...v.programas, c] }))
  const years = [y - 2, y - 1, y]
  const t = perf?.total

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div role="group" aria-label="Vista de desempenho" style={{ display: 'flex', flexWrap: 'wrap' }}>
        {MODES.map(m => <button key={m.id} className={`seg ${mode === m.id ? 'on' : ''}`} aria-pressed={mode === m.id} onClick={() => setMode(m.id)}>{m.label}</button>)}
      </div>
      {mode === 'anual' && <AnnualHeatmap onTreat={onTreat} version={version} />}
      {mode !== 'anual' && <section className="card">
        <h2>{mode === 'global' ? 'Mapa de calor: visão global' : 'Desempenho e Pareto de falhas'}</h2>
        <div className="muted">
          Falhas do método por analito e/ou equipamento, com o denominador (resultados avaliados), a taxa e o intervalo de
          confiança de Wilson a 95 %. Conta igual ao relatório por período: não avaliáveis e pendentes de avaliação técnica ficam
          fora; falhas administrativas e externas ficam à parte.
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'end' }}>
          <label className="fld">Desde<input className="in" type="date" value={q.desde} onChange={e => setQ(v => ({ ...v, desde: e.target.value }))} /></label>
          <label className="fld">Até<input className="in" type="date" value={q.ate} onChange={e => setQ(v => ({ ...v, ate: e.target.value }))} /></label>
          <div role="group" aria-label="Período rápido" style={{ display: 'flex' }}>
            {years.map(a => (
              <button key={a} className={`seg ${q.desde === `${a}-01-01` && q.ate === `${a}-12-31` ? 'on' : ''}`}
                onClick={() => setQ(v => ({ ...v, desde: `${a}-01-01`, ate: `${a}-12-31` }))}>{a}</button>
            ))}
            <button className={`seg ${q.desde === `${y - 2}-01-01` && q.ate === `${y}-12-31` ? 'on' : ''}`}
              onClick={() => setQ(v => ({ ...v, desde: `${y - 2}-01-01`, ate: `${y}-12-31` }))}>{y - 2}–{y}</button>
          </div>
          {mode === 'pareto' && <div role="group" aria-label="Agrupar por" style={{ display: 'flex' }}>
            {DIMS.map(d => (
              <button key={d.id} className={`seg ${q.dimensao === d.id ? 'on' : ''}`} onClick={() => setQ(v => ({ ...v, dimensao: d.id }))}>{d.label}</button>
            ))}
          </div>}
          {mode === 'pareto' && perf && <a className="btn sec" href={performanceApi.xlsxUrl(q)} style={{ textDecoration: 'none' }}>Excel</a>}
        </div>
        <div role="group" aria-label="Programas" style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
          <span className="muted" style={{ alignSelf: 'center', marginRight: 4 }}>Programas:</span>
          {schemes.map(s => (
            <button key={s.code} className={`seg ${q.programas.includes(s.code) ? 'on' : ''}`} onClick={() => toggleScheme(s.code)}>{s.code}</button>
          ))}
          {q.programas.length === 0 && <span className="muted" style={{ alignSelf: 'center' }}>todos</span>}
        </div>
      </section>}
      {mode === 'global' && <GlobalHeatmap q={q} onTreat={onTreat} version={version} />}

      {mode === 'pareto' && error && <div className="err" role="alert">{error}</div>}

      {mode === 'pareto' && perf && t && (
        <>
          <section className="card">
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 28 }}>
              <div><div className="muted">Falhas do método / avaliados</div><div className="num" style={{ fontSize: '1.375rem' }}>{rate(t)}</div><div className="muted">IC 95 % {ci(t.ic95_pct)}</div></div>
              <div><div className="muted">{DIMS.find(d => d.id === perf.dimensao)?.label} com falha</div><div className="num" style={{ fontSize: '1.375rem' }}>{t.grupos_com_falha} de {t.grupos}</div></div>
              {t.por_ano.length > 1 && (
                <div><div className="muted">Por ano (lado a lado)</div>
                  <div className="num" style={{ display: 'flex', gap: 14 }}>{t.por_ano.map(a => <span key={a.ano}><b>{a.ano}</b> {rate(a)}</span>)}</div>
                </div>
              )}
            </div>
            {perf.ensaios_sem_data_tratamento.length > 0 && (
              <div className="muted">Sem data de tratamento (não entram): {perf.ensaios_sem_data_tratamento.join(', ')}</div>
            )}
          </section>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(420px, 1fr))', gap: 20 }}>
            <section className="card">
              <h2>Pareto das falhas do método</h2>
              <ParetoChart groups={perf.grupos.filter(g => g.falhas > 0)} />
            </section>
            <section className="card">
              <h2>Consumo do erro admissível (|BIAS|/ETa)</h2>
              <EtaUseChart groups={perf.grupos} />
            </section>
          </div>

          <section className="card" style={{ overflowX: 'auto' }}>
            <h2>Tabela</h2>
            <table className="t" aria-label="Desempenho por grupo">
              <thead>
                <tr>
                  {perf.dimensao !== 'equipamento' && <th>Analito</th>}
                  {perf.dimensao !== 'analito' && <th>Equipamento</th>}
                  <th>Programas</th><th className="r num">Falhas/N (taxa)</th><th>IC 95 %</th><th className="r num">% acum.</th>
                  <th className="r num" title="Falhas administrativas ou externas (não imputáveis ao método)">Não imput.</th>
                  <th className="r num">Pendentes</th><th className="r num">Não aval.</th>
                  <th className="r num">|BIAS|/ETa med.</th><th className="r num">máx.</th><th className="r num" title="Resultados com |BIAS| > ETa (podem não ser falha, ex.: consenso com |SDI| ≤ 3)">N &gt; ETa</th>
                  {perf.anos.length > 1 && perf.anos.map(a => <th key={a} className="num">{a}</th>)}
                </tr>
              </thead>
              <tbody>
                {perf.grupos.map(g => (
                  <tr key={g.chave}>
                    {perf.dimensao !== 'equipamento' && (
                      <td>{onAnalyte && g.codigo_edeia !== null
                        ? <button className="lnkbtn" onClick={() => onAnalyte(g.codigo_edeia as number)}>{g.analito}</button>
                        : g.analito}</td>
                    )}
                    {perf.dimensao !== 'analito' && <td>{g.equipamento}</td>}
                    <td>{g.programas.join(', ')}</td>
                    <td className="r num" style={{ whiteSpace: 'nowrap' }}>{g.falhas > 0 ? <b>{rate(g)}</b> : rate(g)}</td>
                    <td className="num muted" style={{ whiteSpace: 'nowrap' }}>{ci(g.ic95_pct)}</td>
                    <td className="r num">{num(g.acumulado_pct)}</td>
                    <td className="r num">{g.nao_imputaveis || ''}</td>
                    <td className="r num">{g.pendentes || ''}</td>
                    <td className="r num">{g.nao_avaliaveis || ''}</td>
                    <td className="r num">{num(g.bias_eta_mediana)}</td>
                    <td className="r num">{num(g.bias_eta_max)}</td>
                    <td className="r num">{g.acima_eta || ''}</td>
                    {perf.anos.length > 1 && g.por_ano.map(a => <td key={a.ano} className="num">{a.n ? rate(a) : '—'}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="muted">
              Pareto ordenado por falhas, depois taxa, depois mediana de |BIAS|/ETa. Com N pequeno o IC é largo: uma taxa alta
              com poucos resultados não prova pior desempenho. «Equipamento (modelo declarado)» = o relatório só indica o modelo
              e pode juntar vários módulos iguais (falta a tabela analito × módulo).
            </div>
          </section>
        </>
      )}
    </div>
  )
}

/** Barras horizontais: comprimento = n.º de falhas; à direita F/N, taxa, IC e % acumulada. Um só eixo. */
export function ParetoChart({ groups }: { groups: PerfGroup[] }) {
  if (groups.length === 0) return <div className="muted">Sem falhas do método no período.</div>
  const shown = groups.slice(0, 15)
  const max = Math.max(...shown.map(g => g.falhas))
  const W = 640, LBL = 215, BARW = 220, ROW = 40, T = 8
  const H = T + shown.length * ROW + 24
  const sx = (v: number) => (v / max) * BARW
  const tstep = Math.max(1, Math.ceil(max / 5))
  const ticks = Array.from({ length: Math.floor(max / tstep) + 1 }, (_, i) => i * tstep)
  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto' }} role="img"
        aria-label={`Pareto das falhas do método: ${shown.map(g => `${groupLabel(g)} ${g.falhas} de ${g.n}`).join('; ')}`}>
        {ticks.map(v => (
          <g key={v}>
            <line x1={LBL + sx(v)} x2={LBL + sx(v)} y1={T} y2={H - 20} stroke="#eceef1" />
            <text x={LBL + sx(v)} y={H - 6} textAnchor="middle" fontSize="11" fill="#666">{v}</text>
          </g>
        ))}
        {shown.map((g, i) => {
          const yy = T + i * ROW
          return (
            <g key={g.chave}>
              <title>{`${groupLabel(g)}: ${g.falhas} falhas em ${g.n} avaliados (${num(g.taxa_pct)} %; IC 95 % ${ci(g.ic95_pct)}); acumulado ${num(g.acumulado_pct)} %`}</title>
              <rect x={0} y={yy} width={W} height={ROW} fill="transparent" />
              <text x={LBL - 8} y={yy + 18} textAnchor="end" fontSize="12" fill="#191919">{chartLabel(g)}</text>
              <rect x={LBL} y={yy + 6} width={Math.max(2, sx(g.falhas))} height={18} rx={4} fill={BAR} />
              <text x={LBL + sx(g.falhas) + 8} y={yy + 19} fontSize="12" fill="#191919" className="num">{rate(g)}</text>
              <text x={LBL} y={yy + 36} fontSize="11" fill="#5b616b" className="num">IC 95 % {ci(g.ic95_pct)} · acumulado {num(g.acumulado_pct)} %</text>
            </g>
          )
        })}
      </svg>
      <div className="muted">Eixo: n.º de falhas do método. {groups.length > 15 ? `Mostram-se os 15 primeiros de ${groups.length}; todos na tabela.` : ''}</div>
    </>
  )
}

/** Mediana (ponto) e máximo (fim do traço) de |BIAS|/ETa; linha de referência em 1 (= ETa). */
export function EtaUseChart({ groups }: { groups: PerfGroup[] }) {
  const withRatio = groups.filter(g => g.bias_eta_mediana !== null)
    .sort((a, b) => Number(b.bias_eta_mediana) - Number(a.bias_eta_mediana)).slice(0, 15)
  if (withRatio.length === 0) return <div className="muted">Sem resultados com BIAS e ETa.</div>
  // Eixo limitado a 3 × ETa para não esmagar os restantes; máximos acima são escritos à direita.
  const max = Math.min(3, Math.max(1.2, ...withRatio.map(g => Number(g.bias_eta_max))))
  const W = 640, LBL = 215, PW = 370, ROW = 26, T = 8
  const H = T + withRatio.length * ROW + 24
  const sx = (v: number) => LBL + (Math.min(v, max) / max) * PW
  const step = 0.5
  const ticks: number[] = []
  for (let v = 0; v <= max + 1e-9; v += step) ticks.push(Number(v.toFixed(1)))
  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto' }} role="img"
        aria-label={`|BIAS|/ETa por grupo (mediana e máximo): ${withRatio.map(g => `${groupLabel(g)} ${g.bias_eta_mediana} / ${g.bias_eta_max}`).join('; ')}`}>
        {ticks.map(v => (
          <g key={v}>
            <line x1={sx(v)} x2={sx(v)} y1={T} y2={H - 20} stroke={v === 1 ? '#9b1c1c' : '#eceef1'} strokeWidth={v === 1 ? 1.5 : 1} strokeDasharray={v === 1 ? '4 3' : undefined} />
            <text x={sx(v)} y={H - 6} textAnchor="middle" fontSize="11" fill={v === 1 ? '#9b1c1c' : '#666'}>{v.toString().replace('.', ',')}</text>
          </g>
        ))}
        {withRatio.map((g, i) => {
          const yy = T + i * ROW + ROW / 2
          const med = Number(g.bias_eta_mediana), mx = Number(g.bias_eta_max)
          return (
            <g key={g.chave}>
              <title>{`${groupLabel(g)}: mediana ${num(g.bias_eta_mediana)}, máximo ${num(g.bias_eta_max)} (n = ${g.n_bias_eta}; ${g.acima_eta} acima do ETa; ${g.falhas} falhas)`}</title>
              <rect x={0} y={yy - ROW / 2} width={W} height={ROW} fill="transparent" />
              <text x={LBL - 8} y={yy + 4} textAnchor="end" fontSize="12" fill="#191919">{chartLabel(g)}</text>
              <line x1={sx(med)} x2={sx(mx)} y1={yy} y2={yy} stroke={BAR} strokeOpacity={0.45} strokeWidth={2} />
              <circle cx={sx(mx)} cy={yy} r={3} fill="#fff" stroke={BAR} strokeWidth={1.5} />
              <circle cx={sx(med)} cy={yy} r={5} fill={BAR} stroke="#fff" strokeWidth={2} />
              {mx > max && <text x={sx(max) + 8} y={yy + 4} fontSize="11" fill="#5b616b">→ {num(g.bias_eta_max)}</text>}
            </g>
          )
        })}
      </svg>
      <div className="muted">● mediana · ○ máximo · linha tracejada = ETa (|BIAS|/ETa = 1). Acima de 1 não é, por si, falha (critério de consenso também exige |SDI|). Os 15 grupos com maior mediana. * = modelo declarado no relatório.</div>
    </>
  )
}
