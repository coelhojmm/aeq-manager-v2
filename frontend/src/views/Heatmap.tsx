// Mapas de calor do separador «Desempenho (Pareto)» (esboço aprovado a 22/12/2026).
//   * GlobalHeatmap: subárea > analito × equipamento, com o período e os programas do Pareto;
//   * AnnualHeatmap: analito × ano de referência, um ensaio de cada vez.
// Os números vêm do servidor (mesma contagem do Pareto). Só há dados reais: ano sem resultados
// aparece como «sem dados», nunca como 0 falhas.
import { useEffect, useState } from 'react'
import { ApiError, heatApi, type AnnualHeat, type GlobalHeat, type HeatCell } from '../api'
import { cellText, level, SCALES, type HeatMetric } from '../charts/heat'

const pt = (s: string | null) => (s === null ? '—' : s.replace('.', ','))
const dec = (s: string | null, d: number) => (s === null ? '—' : Number(s).toLocaleString('pt-PT', { minimumFractionDigits: d, maximumFractionDigits: d }))
const eqShort = (s: string) => s.replace(' (modelo declarado)', '*')
const message = (e: unknown) => (e instanceof ApiError ? e.message : String(e))
const NOTE = 'Só contam falhas do método; pendentes e não avaliáveis ficam fora do total, como no Pareto.'

interface Picked { key: string; path: string[]; cell: HeatCell }

function Cell({ cell, metric, path, id, sel, onPick }: { cell: HeatCell; metric: HeatMetric; path: string[]; id: string; sel: string | null; onPick: (p: Picked) => void }) {
  const l = level(cell, metric)
  const { text, label } = cellText(cell, metric)
  const cls = !cell ? ' nd' : l === null ? ' out' : ''
  const full = `${path.join(' › ')}: ${label}`
  return (
    <td>
      <button className={`hc${cls}${sel === id ? ' sel' : ''}`} title={full} aria-label={full} aria-pressed={sel === id}
        style={l === null ? undefined : { background: SCALES[metric].colors[l], color: l > 2 ? '#fff' : '#191919' }}
        onClick={() => onPick({ key: id, path, cell })}>{text}</button>
    </td>
  )
}

function MetricSwitch({ metric, onChange }: { metric: HeatMetric; onChange: (m: HeatMetric) => void }) {
  return (
    <div role="group" aria-label="Cor do mapa" style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center' }}>
      <span className="muted" style={{ marginRight: 8 }}>Cor:</span>
      <button className={`seg ${metric === 'falhas' ? 'on' : ''}`} aria-pressed={metric === 'falhas'} onClick={() => onChange('falhas')}>Taxa de falhas</button>
      <button className={`seg ${metric === 'eta' ? 'on' : ''}`} aria-pressed={metric === 'eta'} onClick={() => onChange('eta')}>Consumo do ETa</button>
    </div>
  )
}

function Legend({ metric }: { metric: HeatMetric }) {
  const s = SCALES[metric]
  return (
    <>
      <div className="muted">
        {metric === 'falhas'
          ? 'Cada célula mostra falhas/resultados avaliados. A cor segue a taxa, porque 2/8 não equivale a 2/40.'
          : 'Cada célula mostra a mediana de |BIAS|/ETa, a parte do erro admissível que se consome. Acima de 1 não é, por si, falha.'}
      </div>
      <div className="heat-lg" aria-label="Legenda">
        {s.labels.map((t, i) => <span key={t}><i style={{ background: s.colors[i] }} />{t}</span>)}
        <span><i className="hc nd" />sem dados</span>
        <span><i className="hc out" />sem resultados no total</span>
      </div>
    </>
  )
}

function Detail({ picked, onTreat }: { picked: Picked | null; onTreat?: (id: number) => void }) {
  const c = picked?.cell
  return (
    <aside className="card heat-det" aria-label="Detalhe da célula" aria-live="polite">
      {!picked && <div className="muted">Clique numa célula para ver o detalhe.</div>}
      {picked && <div className="muted">{picked.path.join(' › ')}</div>}
      {picked && !c && <><h2>Sem dados</h2><div className="muted">Nenhum resultado carregado. Não significa zero falhas.</div></>}
      {c && (
        <>
          <div className="num" style={{ fontSize: '1.75rem', fontWeight: 700 }}>{c.n ? `${c.falhas}/${c.n}` : 'Sem resultados avaliados'}</div>
          <dl className="kv">
            {c.n > 0 && <><dt>Taxa de falhas</dt><dd className="num">{pt(c.taxa_pct)} %</dd></>}
            {c.ic95_pct && <><dt>IC 95 % (Wilson)</dt><dd className="num">{pt(c.ic95_pct[0])} a {pt(c.ic95_pct[1])} %</dd></>}
            {c.bias_eta_mediana !== null && <><dt>|BIAS|/ETa</dt><dd className="num">mediana {pt(c.bias_eta_mediana)}, máximo {pt(c.bias_eta_max)}</dd></>}
            <dt>Pendentes</dt><dd className="num">{c.pendentes}</dd>
            <dt>Não avaliáveis</dt><dd className="num">{c.nao_avaliaveis}</dd>
            {c.outros_fora > 0 && <><dt>Outros fora do total</dt><dd className="num">{c.outros_fora}</dd></>}
            {c.nao_imputaveis > 0 && <><dt>Não imputáveis ao método</dt><dd className="num">{c.nao_imputaveis}</dd></>}
          </dl>
          {c.resultados_falha.length > 0 && (
            <div style={{ overflowX: 'auto' }}>
              <table className="t compact" aria-label="Falhas da célula">
                <thead><tr><th>Falha</th><th>Equip.</th><th className="r">BIAS %</th><th className="r">ETa %</th><th className="r">SDI</th></tr></thead>
                <tbody>
                  {c.resultados_falha.map(f => (
                    <tr key={f.result_key_id}>
                      <td>
                        {new Set(c.resultados_falha.map(x => x.analito)).size > 1 && <div className="muted" style={{ whiteSpace: 'normal' }}>{f.analito}</div>}
                        {onTreat
                          ? <button className="lnkbtn" onClick={() => onTreat(f.result_key_id)}>{f.programa} {f.ronda} {f.amostra}</button>
                          : `${f.programa} ${f.ronda} ${f.amostra}`}
                      </td>
                      <td>{eqShort(f.equipamento)}</td>
                      <td className="r num">{dec(f.bias_pct, 1)}</td><td className="r num">{dec(f.eta_pct, 1)}</td><td className="r num">{dec(f.sdi, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {c.amostras_repetidas && <div className="muted">A mesma amostra foi medida em vários equipamentos: os resultados não são independentes e a incerteza real é maior do que o IC indica.</div>}
          {c.n > 0 && c.n < 30 && <div className="muted">Com N = {c.n}, o intervalo é largo: a cor indica onde olhar, não prova que o desempenho é pior ou que mudou.</div>}
        </>
      )}
    </aside>
  )
}

export function GlobalHeatmap({ q, onTreat, version = 0 }: { q: { desde: string; ate: string; programas: string[] }; onTreat?: (id: number) => void; version?: number }) {
  const [data, setData] = useState<GlobalHeat | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [metric, setMetric] = useState<HeatMetric>('falhas')
  const [closed, setClosed] = useState<string[]>([])
  const [sel, setSel] = useState<string | null>(null)
  const { desde, ate, programas } = q
  useEffect(() => {
    if (!desde || !ate) return
    let live = true
    const t = setTimeout(() => {
      heatApi.global({ desde, ate, programas })
        .then(r => { if (live) { setData(r); setError(null) } })
        .catch(e => { if (live) { setData(null); setError(message(e)) } })
    }, 250)
    return () => { live = false; clearTimeout(t) }
  }, [desde, ate, programas, version])

  if (error) return <div className="err" role="alert">{error}</div>
  if (!data) return <div className="muted">A carregar…</div>
  const t = data.total
  if (!t) return <section className="card"><div className="muted">Sem resultados no período.{data.ensaios_sem_data_tratamento.length > 0 && ` Sem data de tratamento: ${data.ensaios_sem_data_tratamento.join(', ')}.`}</div></section>

  // Linhas já com caminho e chave; o detalhe procura-se pela chave, para acompanhar dados novos.
  const lines = data.subareas.flatMap(a => [
    { id: a.subarea, area: a.subarea, analito: null as string | null, path: [a.subarea], total: a.total, celulas: a.celulas },
    ...a.analitos.map(x => ({ id: `${a.subarea}|${x.codigo_edeia}`, area: a.subarea, analito: x.analito as string | null, path: [a.subarea, x.programas.join(' + '), x.analito], total: x.total, celulas: x.celulas })),
  ])
  const cols = data.colunas
  const all = lines.flatMap(l => [{ key: `${l.id}|T`, path: [...l.path, 'Total'], cell: l.total }, ...l.celulas.map((c, i) => ({ key: `${l.id}|${cols[i]}`, path: [...l.path, cols[i]], cell: c }))])
  const picked = all.find(p => p.key === sel) ?? null
  const toggle = (a: string) => setClosed(v => (v.includes(a) ? v.filter(x => x !== a) : [...v, a]))
  return (
    <div className="heat-cols">
      <section className="card">
        <h2>{t.falhas} {t.falhas === 1 ? 'falha' : 'falhas'} em {t.n} resultados avaliados{t.taxa_pct !== null && ` (${pt(t.taxa_pct)} %)`}, em {data.analitos_com_falha} de {data.analitos_avaliados} analitos</h2>
        <MetricSwitch metric={metric} onChange={setMetric} />
        <Legend metric={metric} />
        <div style={{ overflowX: 'auto' }}>
          <table className="heat" aria-label="Mapa de calor por subárea, analito e equipamento">
            <thead><tr><th style={{ textAlign: 'left' }}>Subárea e analito</th><th>Total</th>{cols.map(c => <th key={c} title={c}>{eqShort(c)}</th>)}</tr></thead>
            <tbody>
              {lines.filter(l => l.analito === null || !closed.includes(l.area)).map(l => (
                <tr key={l.id} className={l.analito === null ? 'area' : undefined}>
                  <th scope="row">{l.analito ?? (
                    <button className="lnkbtn" style={{ color: 'inherit', fontWeight: 700, minHeight: 28 }} aria-expanded={!closed.includes(l.area)} onClick={() => toggle(l.area)}>
                      {closed.includes(l.area) ? '▸' : '▾'} {l.area}
                    </button>
                  )}</th>
                  <Cell cell={l.total} metric={metric} path={[...l.path, 'Total']} id={`${l.id}|T`} sel={sel} onPick={p => setSel(p.key)} />
                  {l.celulas.map((c, i) => <Cell key={cols[i]} cell={c} metric={metric} path={[...l.path, cols[i]]} id={`${l.id}|${cols[i]}`} sel={sel} onPick={p => setSel(p.key)} />)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="muted">
          {NOTE} O período segue a data de tratamento. * Modelo declarado no relatório: pode juntar vários módulos iguais.
          {data.ensaios_sem_data_tratamento.length > 0 && ` Sem data de tratamento (não entram): ${data.ensaios_sem_data_tratamento.join(', ')}.`}
        </div>
      </section>
      <Detail picked={picked} onTreat={onTreat} />
    </div>
  )
}

export function AnnualHeatmap({ onTreat, version = 0 }: { onTreat?: (id: number) => void; version?: number }) {
  const [trial, setTrial] = useState<string | null>(null)
  const [data, setData] = useState<AnnualHeat | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [metric, setMetric] = useState<HeatMetric>('falhas')
  const [sel, setSel] = useState<string | null>(null)
  useEffect(() => {
    let live = true
    heatApi.annual(trial)
      .then(r => { if (live) { setData(r); setError(null) } })
      .catch(e => { if (live) { setData(null); setError(message(e)) } })
    return () => { live = false }
  }, [trial, version])

  if (error) return <div className="err" role="alert">{error}</div>
  if (!data) return <div className="muted">A carregar…</div>
  const lines = data.linhas.map(l => {
    const name = l.distinguir ? `${l.analito} · ${l.programa}${l.unidades.length ? ` (${l.unidades.join(', ')})` : ''}` : l.analito
    return { ...l, name, id: `${l.programa}|${l.codigo_edeia}` }
  })
  const picked = lines.flatMap(l => l.celulas.map((c, i) => ({ key: `${l.id}|${data.anos[i].ano}`, path: [l.programa, l.analito, String(data.anos[i].ano)], cell: c }))).find(p => p.key === sel) ?? null
  const withData = data.anos.filter(a => a.rondas.length > 0).length
  return (
    <>
      <section className="card">
        <h2>Mapa de calor: evolução anual</h2>
        <div role="group" aria-label="Ensaio" style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center' }}>
          <span className="muted" style={{ marginRight: 8 }}>Ensaio:</span>
          {data.ensaios.map(e => (
            <button key={e.codigo} className={`seg ${data.ensaio === e.codigo ? 'on' : ''}`} aria-pressed={data.ensaio === e.codigo} title={e.programas.join(' + ')}
              onClick={() => { setSel(null); setTrial(e.codigo) }}>{e.codigo}</button>
          ))}
        </div>
      </section>
      {data.anos.length === 0
        ? <section className="card"><div className="muted">Sem resultados com data de tratamento.{data.ensaios_sem_data_tratamento.length > 0 && ` Por datar: ${data.ensaios_sem_data_tratamento.join(', ')}.`}</div></section>
        : (
          <div className="heat-cols">
            <section className="card">
              <h2>{data.ensaios.find(e => e.codigo === data.ensaio)?.programas.join(' e ')}: analitos, ano a ano</h2>
              {withData < 2 && <div className="rep-warn">Só há resultados de um ano neste ensaio: ainda não é possível avaliar a evolução.</div>}
              <MetricSwitch metric={metric} onChange={setMetric} />
              <Legend metric={metric} />
              <div style={{ overflowX: 'auto' }}>
                <table className="heat" aria-label={`Mapa de calor anual ${data.ensaio}`}>
                  <thead><tr><th style={{ textAlign: 'left' }}>Analito</th>{data.anos.map(a => (
                    <th key={a.ano} title={a.rondas.join(', ')}>{a.ano}<div className="sub">{a.rondas.length ? `${a.rondas.length} ${a.rondas.length === 1 ? 'ronda' : 'rondas'}` : 'sem dados'}</div></th>
                  ))}</tr></thead>
                  <tbody>
                    {lines.map(l => (
                      <tr key={l.id}>
                        <th scope="row">{l.name}</th>
                        {l.celulas.map((c, i) => <Cell key={data.anos[i].ano} cell={c} metric={metric} path={[l.name, String(data.anos[i].ano)]} id={`${l.id}|${data.anos[i].ano}`} sel={sel} onPick={p => setSel(p.key)} />)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="muted">
                {NOTE} O ano é o de referência do ensaio. Os anos podem ter números de rondas diferentes.
                {lines.some(l => l.distinguir) && ' Um analito com programas diferentes fica em linhas separadas, porque a série não é contínua.'}
                {data.ensaios_sem_data_tratamento.length > 0 && ` Sem data de tratamento (não entram): ${data.ensaios_sem_data_tratamento.join(', ')}.`}
              </div>
            </section>
            <Detail picked={picked} onTreat={onTreat} />
          </div>
        )}
    </>
  )
}
