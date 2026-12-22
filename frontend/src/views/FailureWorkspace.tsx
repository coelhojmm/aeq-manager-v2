// Ecrã da falha (desenho aprovado a 18/12/2026): à esquerda o CONTEXTO do resultado (tendência
// do BIAS por equipamento, triângulo ETa, comparação entre equipamentos, histórico do analito,
// outros analitos do mesmo envio); à direita o CASO (hipóteses sugeridas, classificação,
// registo de evolução, acções, requisitos de fecho). Abre-se a partir de qualquer vista.
import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { api, ApiError, records, type Me, type ResultDetail, type ResultRow } from '../api'
import { EtaTriangle } from '../charts/EtaTriangle'
import { etaOf } from '../charts/geometry'
import { INSTRUMENT_COLORS, instrumentsOf } from '../charts/instruments'
import { Trend, type TrendPoint } from '../charts/Trend'
import { dec, decisionTarget, OUTCOME, roundDec, shownValue, sortRounds } from '../format'
import { instrumentLabel, instrumentTitle } from '../format'
import { CasePanel, HypothesesCard } from './CasePanel'
import { InstrumentComparison } from './InstrumentComparison'
import { SourceLink } from './SourceLink'
import type { Hypothesis } from '../api'

const msg = (e: unknown) => (e instanceof ApiError ? e.message : String(e))
const biasOf = (r: ResultRow) => (r.bias_origin === 'calculado' ? roundDec(r.bias_pct, 1) : r.bias_pct)

interface Props { id: number; me: Me; onClose: () => void; onChanged: () => void }

export function FailureWorkspace({ id, me, onClose, onChanged }: Props) {
  const canWrite = me.perfil !== 'leitura'
  const [d, setD] = useState<ResultDetail | null>(null)
  const [rows, setRows] = useState<ResultRow[]>([])
  const [hyps, setHyps] = useState<Hypothesis[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [tick, setTick] = useState(0)
  const changed = () => { setTick(t => t + 1); onChanged() }

  useEffect(() => {
    let live = true
    records.result(id).then(r => {
      if (!live) return
      setD(r)
      return api.results(r.scheme_code).then(x => { if (live) setRows(x) })
    }).catch(e => setError(msg(e)))
    records.hypotheses(id).then(h => { if (live) setHyps(h) }).catch(() => setHyps([]))
    return () => { live = false }
  }, [id, tick])

  const ctx = useMemo(() => {
    if (!d) return null
    const rounds = sortRounds(rows.map(r => r.round_label))
    const all = rows.filter(r => r.analyte_code === d.analyte_code)
      .sort((a, b) => rounds.indexOf(a.round_label) - rounds.indexOf(b.round_label) || a.sample_label.localeCompare(b.sample_label)
        || (a.instrument ?? '').localeCompare(b.instrument ?? '', 'pt', { numeric: true }))
    const sameRound = rows.filter(r => r.round_label === d.round_label && r.analyte_code !== d.analyte_code
      && (!d.instrument || r.instrument === d.instrument))
    return { rounds, all, sameRound, instruments: instrumentsOf(all), eta: etaOf(all) }
  }, [d, rows])

  if (error) return <div className="err" role="alert">{error}</div>
  if (!d || !ctx) return <div className="card muted">A carregar…</div>

  const { all, instruments, eta, sameRound } = ctx
  const multi = instruments.length > 1
  const showInst = all.some(r => r.instrument || r.instrument_declared)
  const color = (i: string | null | undefined) => (i ? INSTRUMENT_COLORS[instruments.indexOf(i) % INSTRUMENT_COLORS.length] : undefined)
  const roundsOfAnalyte = sortRounds(all.map(r => r.round_label))
  const cls = (r: ResultRow) => (roundsOfAnalyte.length <= 3 ? `r${roundsOfAnalyte.indexOf(r.round_label) + 1}` : 'r2')
  const points: TrendPoint[] = all.map(r => ({
    key: String(r.result_key_id), label: `${r.round_label} ${r.sample_label}`,
    group: r.round_label, level: r.sample_label,
    value: r.bias_pct === null ? null : Number(biasOf(r)), cls: cls(r), highlight: r.result_key_id === id,
    ...(multi ? { series: r.instrument ?? '', color: color(r.instrument) } : {}),
    tip: `${r.round_label} ${r.sample_label}${r.instrument ? ` · ${r.instrument}` : ''}: BIAS ${dec(biasOf(r), '%')} · ${OUTCOME[r.outcome].label}`,
  }))
  const unit = d.unit ?? ''
  const openCases = d.casos.filter(c => c.status !== 'fechado')
  const caseId = (openCases.at(-1) ?? d.casos.at(-1))?.id ?? null
  const otherFails = sameRound.filter(r => r.outcome !== 'aceitavel')

  async function openCase() {
    if (!d) return
    try {
      await records.openCase({ description: `${d.analyte_name} ${d.scheme_code} ${d.round_label} ${d.sample_label}${d.instrument ? ` ${d.instrument}` : ''}: ${OUTCOME[d.outcome].label} (BIAS ${dec(biasOf(d), '%')})`, result_key_ids: [id] })
      changed()
    } catch (e) { setError(msg(e)) }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <section className="card" aria-label="Resultado em análise">
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'flex-start', flexWrap: 'wrap' }}>
          <div>
            <div className="eyebrow">Tratar falha</div>
            <h2 style={{ margin: '2px 0' }}>{d.analyte_name} · {d.scheme_code} {d.round_label} {d.sample_label}{d.instrument ? ` · ${d.instrument}` : ''}</h2>
            <div><span className={`b ${OUTCOME[d.outcome].cls}`}>{OUTCOME[d.outcome].label}</span> <span className="muted">{d.justification}</span></div>
            <SourceLink doc={d.origem} />
          </div>
          <button className="btn sec" onClick={onClose}>← Voltar</button>
        </div>
        <div className="kpis" style={{ marginTop: 10 }}>
          <Kpi label="Resultado" v={`${shownValue(d)} ${unit}`} />
          <Kpi label={`Alvo (${d.decision_group ?? 'sem grupo válido'})`} v={`${dec(decisionTarget(d))} ${unit}`} sub={d.comparison_reason} />
          <Kpi label="BIAS" v={dec(biasOf(d), '%')} sub={eta === null ? 'sem ETa' : `ETa ${String(eta).replace('.', ',')}%`} />
          <Kpi label="SDI" v={dec(d.sdi_origin === 'calculado' ? roundDec(d.sdi, 2) : d.sdi)} sub={d.group_n !== null ? `grupo n=${d.group_n}` : undefined} />
        </div>
      </section>

      <div className="ws">
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16, minWidth: 0 }}>
          <section className="card">
            <h2>BIAS% do analito em todas as rondas</h2>
            <div className="muted">{eta === null ? 'Sem ETa definido.' : `Zona verde: |BIAS| ≤ ETa.`} O anel marca o resultado em análise.{multi ? ' Cada cor é um equipamento.' : ''}</div>
            <Trend points={points} minAbs={eta ? eta * 1.2 : 5} yLabel="BIAS %" ariaLabel="BIAS percentual do analito por resultado"
              bands={eta ? [{ from: -eta, to: eta, fill: '#e3f5e6' }] : []} limits={eta ? [eta, -eta] : []} />
          </section>
          {multi && (
            <section className="card">
              <h2>Comparação entre equipamentos · ronda {d.round_label}</h2>
              <InstrumentComparison rows={all.filter(r => r.round_label === d.round_label)} instruments={instruments} eta={eta} unit={unit} />
            </section>
          )}
          <section className="card">
            <h2>Gráfico triângulo do ETa</h2>
            <EtaTriangle rows={all} eta={eta} rounds={roundsOfAnalyte} unit={unit} highlightId={id} />
          </section>
          <section className="card">
            <h2>Histórico do analito</h2>
            <div className="scroll">
              <table className="t" aria-label="Histórico do analito">
                <thead><tr><th>Ronda</th><th>Amostra</th>{showInst && <th>Equip.</th>}<th className="r">Resultado</th><th className="r">Alvo</th><th className="r">BIAS%</th><th>Frente a</th><th>Decisão</th><th>Notas</th></tr></thead>
                <tbody>{all.map(r => (
                  <tr key={r.result_key_id} style={{ background: r.result_key_id === id ? '#eef5fd' : undefined, fontWeight: r.result_key_id === id ? 600 : undefined }}>
                    <td>{r.round_label}</td><td>{r.sample_label}</td>{showInst && <td title={instrumentTitle(r)}>{instrumentLabel(r)}</td>}
                    <td className="r num">{shownValue(r)}</td><td className="r num">{dec(decisionTarget(r))}</td><td className="r num">{dec(biasOf(r))}</td>
                    <td>{r.decision_group ?? '—'}</td>
                    <td><span className={`b ${OUTCOME[r.outcome].cls}`} title={r.justification}>{OUTCOME[r.outcome].label}</span>{r.final_outcome && <span className="muted"> → {FINAL_LABEL[r.final_outcome]}</span>}</td>
                    <td className="muted">{r.comment_count ? `${r.comment_count} coment.` : ''}{r.case_count ? ` · ${r.case_count} caso(s)` : ''}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          </section>
          <section className="card">
            <h2>Mesmo envio ({d.round_label}{d.instrument ? `, ${d.instrument}` : ''}), outros analitos</h2>
            {sameRound.length === 0 ? <div className="muted">Sem outros analitos neste envio.</div> : (
              <div className="muted">
                {sameRound.length - otherFails.length} resultado(s) aceitável(eis).{' '}
                {otherFails.length === 0 ? 'Nenhum outro analito fora de «aceitável».'
                  : <>Fora de «aceitável»: {otherFails.map(r => `${r.analyte_name} ${r.sample_label} (${OUTCOME[r.outcome].label})`).join('; ')}.</>}
              </div>
            )}
          </section>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 16, minWidth: 0 }}>
          {d.outcome === 'avaliacao_tecnica' && <FinalDecisionCard d={d} canWrite={canWrite} onChanged={changed} />}
          {caseId !== null
            ? <CasePanel key={`${caseId}-${tick}`} id={caseId} canWrite={canWrite} onChanged={changed} resultKeyId={id} author={me.nome} />
            : (
              <>
                {hyps !== null && <HypothesesCard hyps={hyps} />}
                <section className="card">
                  <h2>Caso</h2>
                  <div className="muted">Este resultado ainda não tem caso.</div>
                  {canWrite && <div><button className="btn" onClick={openCase}>Abrir caso para esta falha</button></div>}
                </section>
              </>
            )}
          {d.casos.length > 1 && <div className="muted">Outros casos ligados: {d.casos.filter(c => c.id !== caseId).map(c => `#${c.id}`).join(', ')}</div>}
        </div>
      </div>
    </div>
  )
}

const FINAL_LABEL: Record<string, string> = { aceitavel: 'Aceitável', falha: 'Falha', nao_avaliavel: 'Não avaliável' }

/** Decisão final após avaliação técnica (migração 0014): fica por cima da decisão automática. */
function FinalDecisionCard({ d, canWrite, onChanged }: { d: ResultDetail; canWrite: boolean; onChanged: () => void }) {
  const [outcome, setOutcome] = useState('')
  const [text, setText] = useState('')
  const [error, setError] = useState<string | null>(null)
  const history = (d.decisoes_finais ?? []).filter(x => x.decisao_vigente)
  const current = history.at(-1)
  async function save(e: FormEvent) {
    e.preventDefault(); setError(null)
    try { await records.finalDecision(d.result_key_id, outcome, text); setOutcome(''); setText(''); onChanged() } catch (err) { setError(msg(err)) }
  }
  return (
    <section className="card" aria-label="Decisão final após avaliação técnica">
      <h2>Decisão final após avaliação técnica</h2>
      <div className="muted">O critério não decide este resultado: {d.justification}. A decisão automática não é alterada; a final é registada à parte, com autor e data, e é a que conta nos relatórios.</div>
      {current
        ? <div>Decisão final vigente: <span className={`b ${current.final_outcome === 'aceitavel' ? 'ok' : current.final_outcome === 'falha' ? 'fail' : 'na'}`}>{FINAL_LABEL[current.final_outcome]}</span> <span className="muted">· {current.reviewer} · {new Date(current.created_at).toLocaleString('pt-PT', { dateStyle: 'short', timeStyle: 'short' })} · {current.justification}</span></div>
        : <div className="muted">Ainda sem decisão final: conta como pendente (fora do denominador).</div>}
      {history.length > 1 && <details><summary className="muted" style={{ cursor: 'pointer' }}>Decisões anteriores ({history.length - 1})</summary>{history.slice(0, -1).map(x => <div key={x.id} className="muted">{FINAL_LABEL[x.final_outcome]} · {x.reviewer} · {x.justification}</div>)}</details>}
      {canWrite && (
        <form onSubmit={save} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <div role="radiogroup" aria-label="Decisão final" style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
            {Object.entries(FINAL_LABEL).map(([k, v]) => (
              <label key={k} style={{ display: 'flex', gap: 4, alignItems: 'center' }}><input type="radio" name="final" value={k} checked={outcome === k} onChange={() => setOutcome(k)} required />{v}</label>
            ))}
          </div>
          <label className="fld">Justificação (obrigatória)<textarea className="in" rows={2} minLength={10} required value={text} onChange={e => setText(e.target.value)} /></label>
          <div><button className="btn" type="submit">{current ? 'Substituir decisão final' : 'Registar decisão final'}</button></div>
        </form>
      )}
      {error && <div className="err" role="alert">{error}</div>}
    </section>
  )
}

function Kpi({ label, v, sub }: { label: string; v: string; sub?: string }) {
  return (
    <div className="card kpi">
      <div className="muted">{label}</div>
      <div className="v num" style={{ fontSize: 22 }}>{v}</div>
      {sub && <div className="muted">{sub}</div>}
    </div>
  )
}
