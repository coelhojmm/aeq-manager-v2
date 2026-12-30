// Sigma AEQ por falhas do método (especificação de José Coelho, 18/12/2026).
// Todo o cálculo e a classificação vêm do servidor; aqui escolhe-se o universo e mostra-se:
// resumo (secção 8), taxa mensal com denominador, Sigma por grupo com IC, escala de conversão,
// tabela e lista de respostas (o filtro «Só falhas» restringe só a lista, nunca o denominador).
import { useEffect, useMemo, useState } from 'react'
import { api, ApiError, sigmaApi, type Scheme, type SigmaGroup, type SigmaQuery, type SigmaReport, type SigmaResponse } from '../api'
import { ConversionCurve, MonthlyRateChart, SigmaForest } from '../charts/SigmaCharts'
import { ciSigmaText, sigmaText } from '../charts/sigmaMath'

const CLASS: Record<SigmaResponse['classe'], { label: string; cls: string }> = {
  n_sem_falha: { label: 'Em N, sem falha', cls: 'ok' },
  n_falha: { label: 'Em N, falha do método', cls: 'fail' },
  pendente: { label: 'Pendente', cls: 'warn' },
  excluida: { label: 'Excluída', cls: 'na' },
  fora_t: { label: 'Fora de T', cls: 'na' },
}
const fmt = (v: number | null | undefined, nd = 2) => (v === null || v === undefined ? '—' : v.toFixed(nd).replace('.', ','))

const areaLabel = (g: SigmaGroup) => `${g.subarea} (${g.n_analitos} analitos)`

export function Sigma() {
  const [y] = useState(() => new Date().getFullYear())
  const [q, setQ] = useState<SigmaQuery>(() => ({ desde: `${y - 1}-01-01`, ate: `${y - 1}-12-31`, programas: [] }))
  const [schemes, setSchemes] = useState<Scheme[]>([])
  const [rep, setRep] = useState<SigmaReport | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [only, setOnly] = useState<'todas' | 'falhas' | 'pendentes' | 'fora'>('falhas')

  useEffect(() => {
    api.schemes().then(setSchemes).catch(() => setSchemes([]))
  }, [])
  useEffect(() => {
    if (!q.desde || !q.ate) return
    let live = true
    const t = setTimeout(() => {
      sigmaApi.get(q)
        .then(r => { if (live) { setRep(r); setError(null) } })
        .catch(e => { if (live) { setRep(null); setError(e instanceof ApiError ? e.message : String(e)) } })
    }, 250)
    return () => { live = false; clearTimeout(t) }
  }, [q])

  const toggleScheme = (c: string) => setQ(v => ({ ...v, programas: v.programas.includes(c) ? v.programas.filter(x => x !== c) : [...v.programas, c] }))
  const list = useMemo(() => (rep?.respostas ?? []).filter(r =>
    only === 'todas' ? r.classe !== 'fora_t'
      : only === 'falhas' ? r.classe === 'n_falha' || (r.classe === 'pendente' && r.decisao.startsWith('Falha'))
        : only === 'pendentes' ? r.classe === 'pendente'
          : r.classe === 'excluida' || r.classe === 'pendente'), [rep, only])
  const s = rep?.resumo
  const sg = s?.sigma
  const rc = rep?.reconciliacao
  const lim = rep?.limite_plano ?? null

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <section className="card">
        <h2>Sigma AEQ por falhas do método</h2>
        <div className="muted">
          Frequência de falhas confirmadas do método nas respostas avaliáveis, convertida em Sigma (σ = 1,5 − Φ⁻¹(F/N), escala de curto prazo de
          Westgard). Não é a capacidade analítica do método ((ETa − |bias|)/CV) nem diz que uma percentagem de resultados de doentes está errada.
          Uma falha só entra quando há decisão sobre a causa; falhas por classificar ficam pendentes. Calcula-se só no global e por subárea
          (conjuntos com N elevado), nunca por analito ou equipamento: para esses use «Desempenho (Pareto)», com a taxa e o respetivo IC.
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'end' }}>
          <label className="fld">Desde<input className="in" type="date" value={q.desde} onChange={e => setQ(v => ({ ...v, desde: e.target.value }))} /></label>
          <label className="fld">Até<input className="in" type="date" value={q.ate} onChange={e => setQ(v => ({ ...v, ate: e.target.value }))} /></label>
          <div role="group" aria-label="Período rápido" style={{ display: 'flex' }}>
            {[y - 2, y - 1, y].map(a => (
              <button key={a} className={`seg ${q.desde === `${a}-01-01` && q.ate === `${a}-12-31` ? 'on' : ''}`} onClick={() => setQ(v => ({ ...v, desde: `${a}-01-01`, ate: `${a}-12-31` }))}>{a}</button>
            ))}
          </div>
          {rep && <a className="btn sec" href={sigmaApi.csvUrl(q)} style={{ textDecoration: 'none' }}>CSV</a>}
          {rep && <a className="btn sec" href={sigmaApi.xlsxUrl(q)} style={{ textDecoration: 'none' }}>Excel</a>}
        </div>
        <div role="group" aria-label="Programas" style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
          <span className="muted" style={{ alignSelf: 'center', marginRight: 4 }}>Programas:</span>
          {schemes.map(sc => <button key={sc.code} className={`seg ${q.programas.includes(sc.code) ? 'on' : ''}`} onClick={() => toggleScheme(sc.code)}>{sc.code}</button>)}
          {q.programas.length === 0 && <span className="muted" style={{ alignSelf: 'center' }}>todos</span>}
        </div>
      </section>

      {error && <div className="err" role="alert">{error}</div>}

      {rep && s && sg && rc && (
        <>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(380px, 1fr))', gap: 20 }}>
            <section className="card" aria-label="Resumo Sigma">
              <div className="muted">Sigma AEQ por falhas do método {s.estado === 'provisório' && <span className="b warn">Provisório</span>}</div>
              <div className="num" style={{ fontSize: '2.125rem', fontWeight: 600 }}>{sigmaText(sg, s.N)}</div>
              {s.N > 0 && <div className="num">{s.F} falhas em {s.N} respostas avaliáveis · {fmt(sg.percent)} % · {Math.round(sg.dpmo ?? 0).toLocaleString('pt-PT')} DPMO</div>}
              {sg.ci_sigma && <div className="muted">IC 95 % de Sigma {ciSigmaText(sg)} · IC da taxa {fmt((sg.ci_p?.[0] ?? 0) * 100)}–{fmt((sg.ci_p?.[1] ?? 0) * 100)} % · Wilson · escala +1,5</div>}
              <div className="muted">Cobertura {s.N}/{s.T}{s.cobertura_pct !== null ? ` (${fmt(s.cobertura_pct, 1)} %)` : ''} · {s.pendentes} pendentes · {s.excluidas} excluídas{s.falhas_nao_imputaveis ? ` · ${s.falhas_nao_imputaveis} falhas não imputáveis ao método (em N, sem falha)` : ''}</div>
            </section>
            <section className="card" aria-label="Fora de N e reconciliação">
              <h2>Fora de N e reconciliação</h2>
              {Object.keys(s.fora_de_n_por_motivo).length === 0
                ? <div className="muted">Todas as respostas tratadas estão em N.</div>
                : <ul style={{ margin: 0, paddingLeft: 18 }}>{Object.entries(s.fora_de_n_por_motivo).map(([k, v]) => <li key={k}><span className="num">{v}</span> · {k}</li>)}</ul>}
              <div className="muted">
                Indicador do relatório por período (não alterado): {rc.relatorio_falhas}/{rc.relatorio_avaliados}{rc.relatorio_pct !== null ? ` (${rc.relatorio_pct.replace('.', ',')} %)` : ''}.
                {rc.falhas_por_classificar > 0 && ` No Sigma, ${rc.falhas_por_classificar} falha(s) com causa por classificar ficam pendentes, fora de N: classifique-as nos casos para o Sigma deixar de ser provisório.`}
                {rc.falhas_indeterminadas > 0 && ` ${rc.falhas_indeterminadas} com causa indeterminada ficam excluídas.`}
                {!rc.identidade_ok && ' Atenção: T ≠ N + pendentes + excluídas.'}
              </div>
              {rep.ensaios_sem_data_tratamento.length > 0 && <div className="muted">Sem data de tratamento (não entram): {rep.ensaios_sem_data_tratamento.join(', ')}</div>}
            </section>
          </div>

          <section className="card">
            <h2>Taxa de falhas do método por mês</h2>
            <MonthlyRateChart months={rep.serie_mensal} limit={lim && { value: lim.pct_falhas_max, label: lim.rotulo }} />
            <div className="muted">● taxa de falhas global (F/N) · traço = IC 95 % de Wilson · «sem dados» = mês sem respostas avaliáveis, diferente de zero falhas (● em 0 %). Mês pela data de tratamento. Sigma e IC por mês no Excel.
              {lim && ` Linha tracejada = ${lim.rotulo} (${fmt(lim.pct_falhas_max, 1)} % de falhas). Num mês com N pequeno, uma só falha pode passar a linha: veja o IC e o F/N antes de concluir.`}</div>
          </section>

          <section className="card">
            <h2>Sigma por subárea com IC 95 %</h2>
            <SigmaForest groups={[{ subarea: 'Global', programas: [], T: s.T, N: s.N, F: s.F, pendentes: s.pendentes, excluidas: s.excluidas, n_analitos: s.n_analitos, sigma: sg }, ...rep.grupos]} label={g => g.subarea === 'Global' ? `Global (${g.n_analitos} analitos)` : areaLabel(g)} limit={lim && { value: lim.sigma_min, label: lim.rotulo }} />
            <div className="muted">
              ● Sigma pontual · traço = IC 95 % de Wilson transformado · → limite superior infinito. Zero falhas: sem Sigma pontual, só o intervalo.
              {lim
                ? ` Linha tracejada = ${lim.rotulo}: ${fmt(lim.sigma_min)} σ, equivalente a ${fmt(lim.pct_falhas_max, 1)} % de falhas (σ = 1,5 − Φ⁻¹(p)); à direita da linha cumpre. A grelha de 1 a 6 σ é só escala. `
                : ' A grelha não define níveis de aceitação. '}
              {rep.pressupostos}
            </div>
          </section>

          <section className="card">
            <h2>Escala de conversão % de falhas → Sigma</h2>
            <ConversionCurve points={[
              ...(sg.percent !== null ? [{ label: 'Global', percent: sg.percent, strong: true }] : []),
              ...rep.grupos.filter(g => g.sigma.status === 'estimated').map(g => ({ label: g.subarea, percent: g.sigma.percent as number })),
            ]} />
            <div className="muted">○ valores de conferência da especificação (10 % → 2,78 σ; 1 % → 3,83 σ; 0,1 % → 4,59 σ; 3,4 DPMO → 6 σ) · ● estimativas atuais com 0 &lt; F &lt; N (grande = global; pequenos = subáreas, ver tabela). 3 σ nesta escala ≈ 6,7 % de falhas.</div>
          </section>

          <section className="card" style={{ overflowX: 'auto' }}>
            <h2>Tabela</h2>
            <table className="t" aria-label="Sigma por subárea">
              <thead><tr>
                <th>Subárea</th><th>Programas</th><th className="r">Analitos</th>
                <th className="r">T</th><th className="r">N</th><th className="r">F</th><th className="r">Pend.</th><th className="r">Excl.</th>
                <th className="r">% falhas</th><th className="r">DPMO</th><th className="r">Sigma</th><th>IC 95 % Sigma</th><th>IC 95 % taxa</th>
              </tr></thead>
              <tbody>
                {rep.grupos.map(g => (
                  <tr key={g.subarea}>
                    <td>{g.subarea}</td>
                    <td>{g.programas.join(', ')}</td><td className="r num">{g.n_analitos}</td>
                    <td className="r num">{g.T}</td><td className="r num">{g.N}</td><td className="r num">{g.F || ''}</td>
                    <td className="r num">{g.pendentes || ''}</td><td className="r num">{g.excluidas || ''}</td>
                    <td className="r num">{fmt(g.sigma.percent)}</td><td className="r num">{g.sigma.dpmo === null ? '—' : Math.round(g.sigma.dpmo).toLocaleString('pt-PT')}</td>
                    <td className="r num">{g.sigma.sigma !== null ? fmt(g.sigma.sigma) : '—'}</td>
                    <td className="num" style={{ whiteSpace: 'nowrap' }}>{ciSigmaText(g.sigma)}</td>
                    <td className="num muted" style={{ whiteSpace: 'nowrap' }}>{g.sigma.ci_p ? `${fmt(g.sigma.ci_p[0] * 100)}–${fmt(g.sigma.ci_p[1] * 100)} %` : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section className="card" style={{ overflowX: 'auto' }}>
            <h2>Respostas</h2>
            <div role="group" aria-label="Filtro da lista" style={{ display: 'flex' }}>
              {([['todas', 'Todas'], ['falhas', 'Só falhas'], ['pendentes', 'Pendentes'], ['fora', 'Fora de N']] as const).map(([k, l]) => (
                <button key={k} className={`seg ${only === k ? 'on' : ''}`} onClick={() => setOnly(k)}>{l}</button>
              ))}
            </div>
            <div className="muted">O filtro só restringe esta lista: o denominador e o Sigma acima não mudam. {list.length} respostas.</div>
            <table className="t" aria-label="Respostas do universo">
              <thead><tr><th>Programa</th><th>Ronda</th><th>Amostra</th><th>Analito</th><th>Subárea</th><th>Equipamento</th><th>Decisão</th><th>Classe</th><th>Motivo</th><th>Documento</th></tr></thead>
              <tbody>
                {list.slice(0, 100).map(r => (
                  <tr key={r.result_key_id}>
                    <td>{r.programa}</td><td>{r.ronda}</td><td>{r.amostra}</td><td>{r.analito}</td><td>{r.subarea}</td><td>{r.equipamento}</td><td>{r.decisao}</td>
                    <td><span className={`b ${CLASS[r.classe].cls}`}>{CLASS[r.classe].label}</span></td>
                    <td className="muted">{r.motivo}</td><td className="muted">{r.documento}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {list.length > 100 && <div className="muted">Mostram-se 100 de {list.length}; todas no CSV/Excel.</div>}
          </section>
          <div className="muted">{rep.versao} · escala {rep.escala} · calculado em {new Date(rep.calculado_em).toLocaleString('pt-PT')}</div>
        </>
      )}
    </div>
  )
}
