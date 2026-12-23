// Vista por analito, em todos os programas (22/12/2026: já não depende do programa do cabeçalho).
// Últimas rondas em cartões, tendências do SDI e do BIAS, gráfico triângulo do ETa e tabela com
// acesso ao detalhe/comentários de cada resultado.
import { useEffect, useMemo, useRef, useState } from 'react'
import { api, ApiError, periodReports, treatments, type Me, type ResultRow, type TreatmentDate } from '../api'
import { EtaTriangle } from '../charts/EtaTriangle'
import { etaOf } from '../charts/geometry'
import { INSTRUMENT_COLORS, instrumentsOf } from '../charts/instruments'
import { Trend, type TrendPoint } from '../charts/Trend'
import { dec, decisionTarget, OUTCOME, referenceOf, roundDec, shortName, shownMetric, sortRounds, shownValue } from '../format'
import { instrumentLabel, instrumentTitle } from '../format'
import { InstrumentComparison } from './InstrumentComparison'
import { ResultPanel } from './ResultPanel'
import { RoundCards } from './RoundCards'
import { changedUnits, compareRounds, initialLast, keyOf, newerWithout, proofScope, roundsOf, worst, type Origin } from '../rounds'

const TREATABLE = new Set(['falha', 'avaliacao_tecnica'])
/** Grupo a que se referem o alvo, o N, o SDI e o BIAS% da linha. */
const GROUP_LABEL = { peer: 'peer', all: 'todos', independent: 'organiz.' }

const LAST_OPTIONS = [2, 3, 5]
const joined = (rounds: { scheme: string; label: string }[]) => rounds.map(g => `${g.scheme} ${g.label}`).join(', ')

interface LoaderProps { analyte: number | null; origin?: Origin | null; me: Me; onChanged: () => void; onTreat?: (id: number) => void; version?: number; onError?: (err: unknown) => void }

/** Carrega os resultados do analito em todos os programas e as datas de tratamento. */
export function Analyte({ analyte, origin, me, onChanged, onTreat, version = 0, onError }: LoaderProps) {
  const [data, setData] = useState<{ code: number; rows: ResultRow[]; dates: TreatmentDate[] } | null>(null)
  const [error, setError] = useState<{ code: number; text: string } | null>(null)
  useEffect(() => {
    if (analyte === null) return
    let live = true
    Promise.all([api.analyteResults(analyte), treatments.list()])
      .then(([rows, dates]) => { if (live) { setData({ code: analyte, rows, dates }); setError(null) } })
      .catch(e => {
        if (!live) return
        setError({ code: analyte, text: e instanceof Error ? e.message : String(e) })
        if (e instanceof ApiError && e.status === 401) onError?.(e)
      })
    return () => { live = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- onError não deve voltar a carregar
  }, [analyte, version])

  if (analyte === null) {
    return <div className="card"><h2>Escolha um analito</h2><div className="muted">Use a caixa «Procurar analito», no topo da página: nome, sigla ou código Edeia. Ao clicar nela aparece a lista completa.</div></div>
  }
  const failed = error?.code === analyte ? <div className="err" role="alert">{error.text}</div> : null
  // Nunca mostrar os dados do analito anterior enquanto o novo carrega.
  if (data?.code !== analyte) return failed ?? <div className="card muted">A carregar…</div>
  return <>{failed}<AnalyteDetail key={`${analyte}-${origin?.id ?? ''}`} origin={origin} rows={data.rows} dates={data.dates} me={me} onChanged={onChanged} onTreat={onTreat} /></>
}

interface Props { rows: ResultRow[]; origin?: Origin | null; dates: TreatmentDate[]; me: Me; onChanged: () => void; onTreat?: (id: number) => void }

export function AnalyteDetail({ rows: everything, origin, dates, me, onChanged, onTreat }: Props) {
  // Resultado aberto e de onde foi aberto (o painel aparece junto do sítio do clique).
  const [open, setOpen] = useState<{ id: number; from: 'cards' | 'table' } | null>(null)
  const selected = open?.id ?? null
  const setSelected = (id: number) => setOpen({ id, from: 'table' })
  const [last, setLast] = useState(() => initialLast(roundsOf(everything), origin)) // 0 = todas
  const [prog, setProg] = useState<string | null>(null)
  const panel = useRef<HTMLDivElement>(null)
  useEffect(() => { if (open?.from === 'cards') panel.current?.scrollIntoView?.({ block: 'nearest' }) }, [open])
  const programs = useMemo(() => [...new Set(everything.map(r => r.scheme_code))].sort((a, b) => a.localeCompare(b, 'pt', { numeric: true })), [everything])
  const rows = useMemo(() => everything.filter(r => prog === null || r.scheme_code === prog), [everything, prog])
  const multiProg = new Set(rows.map(r => r.scheme_code)).size > 1
  // Filtro de equipamento (null = todos). Só aparece quando o analito tem vários equipamentos.
  const [inst, setInst] = useState<string | null>(null)
  const all = useMemo(() => {
    return [...rows]
      .sort((a, b) => compareRounds(a.round_label, b.round_label) || a.scheme_code.localeCompare(b.scheme_code, 'pt', { numeric: true }) || a.sample_label.localeCompare(b.sample_label)
        || (a.instrument ?? '').localeCompare(b.instrument ?? '', 'pt', { numeric: true }))
  }, [rows])
  const instruments = instrumentsOf(all)
  const multi = instruments.length > 1
  const shownInst = inst !== null && instruments.includes(inst) ? inst : null
  const ar = shownInst ? all.filter(r => r.instrument === shownInst) : all
  const rounds = sortRounds(ar.map(r => r.round_label))
  const eta = etaOf(all)
  // Cartões: as N rondas mais recentes; os avisos dizem o que ficou de fora.
  const allRounds = roundsOf(ar)
  const shown = last === 0 ? allRounds : allRounds.slice(0, last)
  const hiddenRounds = allRounds.slice(shown.length)
  const hiddenFail = hiddenRounds.filter(g => worst(g.rows) === 'falha')
  const hiddenPending = hiddenRounds.filter(g => worst(g.rows) === 'avaliacao_tecnica')
  const newer = newerWithout(allRounds, dates)
  const units = changedUnits(shown)
  const scope = proofScope(shown, roundsOf(rows), dates)
  const treated = new Map(dates.map(d => [keyOf(d.scheme_code, d.round_label), d.treated_on]))
  const axis = (r: ResultRow) => (multiProg ? keyOf(r.scheme_code, r.round_label) : r.round_label)
  const marked = shown.length < allRounds.length ? new Set(shown.map(g => (multiProg ? g.key : g.label))) : undefined
  // O triângulo usa concentrações: com vários programas (unidades que podem diferir), só o mais recente.
  const triangleRows = multiProg ? ar.filter(r => r.scheme_code === allRounds[0].scheme) : ar
  const cls = (r: ResultRow) => (rounds.length <= 3 ? `r${rounds.indexOf(r.round_label) + 1}` : 'r2')
  const instColor = (i: string | null | undefined) => (i ? INSTRUMENT_COLORS[instruments.indexOf(i) % INSTRUMENT_COLORS.length] : undefined)
  const pt = (r: ResultRow, v: string | null, origin: string | null, places: number): TrendPoint => ({
    key: String(r.result_key_id), label: `${r.round_label} ${r.sample_label}`,
    group: axis(r), run: r.scheme_code, level: r.sample_label,
    value: v === null ? null : Number(origin === 'calculado' ? roundDec(v, places) : v), cls: cls(r),
    ...(multi ? { series: r.instrument ?? '', color: instColor(r.instrument) } : {}),
    tip: `${r.round_label} ${r.sample_label}${r.instrument ? ` · ${r.instrument}` : ''}: BIAS ${dec(r.bias_origin === 'calculado' ? roundDec(r.bias_pct, 1) : r.bias_pct, '%')} · SDI ${dec(r.sdi_origin === 'calculado' ? roundDec(r.sdi, 2) : r.sdi)} · frente a ${r.decision_group ?? '—'}`,
  })
  const unit = triangleRows.find(r => r.unit)?.unit ?? ''
  // Programas com equipamentos para comparar, do mais recente para o mais antigo.
  const compared = [...new Set(roundsOf(all).map(g => g.scheme))].filter(p => instrumentsOf(all.filter(r => r.scheme_code === p)).length > 1)
  const showInst = all.some(r => r.instrument || r.instrument_declared)

  const withNotes = ar.some(r => r.comment_count || r.case_count)
  // Alvo do peer com n < 10 (sem grupo válido): mesmo losango vazio da tabela Resultados.
  const isWeak = (r: ResultRow) => r.decision_group === null && referenceOf(r) === 'peer'
  const calculated = ar.some(r => r.bias_origin === 'calculado' || r.sdi_origin === 'calculado')

  if (everything.length === 0) return <div className="card muted">Sem resultados.</div>
  const { analyte_code: code, analyte_name: name } = everything[0]
  const equipment = [...new Set(all.map(r => instrumentLabel(r).replace(/^cobas\s+/i, '')))].filter(i => i !== '—')
  const proof = scope && { desde: scope.desde, ate: scope.ate, programas: scope.programas, analitos: [code], responsavel: '' }
  const proofNotes = [
    shownInst && 'todos os equipamentos',
    scope?.extra.length ? `também ${scope.extra.join(', ')}, tratada(s) no mesmo período` : '',
  ].filter(Boolean)
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <section className="card" aria-label="Últimas rondas">
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, justifyContent: 'space-between', alignItems: 'flex-start' }}>
          <div>
            <h2 style={{ fontSize: 22 }}>{shortName(name)}</h2>
            <div className="facts">
              <span>Edeia <b>{code}</b></span><span>Programa <b>{programs.join(', ')}</b></span>
              {equipment.length > 0 && <span>Equipamento <b>{equipment.join(', ')}</b></span>}
              <span>ETa <b>{eta === null ? 'por definir' : `${String(eta).replace('.', ',')}%`}</b></span>
            </div>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4, alignItems: 'flex-end', maxWidth: 360 }}>
            {proof
              ? <a className="btn" style={{ display: 'inline-flex', alignItems: 'center', textDecoration: 'none', fontSize: 13 }} href={periodReports.pdfUrl(proof)}>{shown.length === 1 ? 'Comprovativo PDF desta ronda' : 'Comprovativo PDF destas rondas'}</a>
              : <button className="btn" disabled>Comprovativo PDF</button>}
            {proofNotes.length > 0 && <div className="muted" style={{ textAlign: 'right' }}>Inclui {proofNotes.join(' e ')}.</div>}
          </div>
        </div>
        <div className="toolbar" style={{ gap: '10px 20px' }}>
          <div role="group" aria-label="Número de rondas" style={{ display: 'flex', flexWrap: 'wrap' }}>
            {LAST_OPTIONS.filter(n => n < allRounds.length).map(n => (
              <button key={n} className={`seg ${last === n ? 'on' : ''}`} aria-pressed={last === n} onClick={() => setLast(n)}>Últimas {n}</button>
            ))}
            <button className={`seg ${shown.length === allRounds.length ? 'on' : ''}`} aria-pressed={shown.length === allRounds.length} onClick={() => setLast(0)}>Todas ({allRounds.length})</button>
          </div>
          {programs.length > 1 && (
            <div role="group" aria-label="Programa do analito" style={{ display: 'flex', alignItems: 'center' }}>
              <span className="muted" style={{ marginRight: 8 }}>Programa</span>
              {[null, ...programs].map(p => (
                <button key={p ?? ''} className={`seg ${prog === p ? 'on' : ''}`} aria-pressed={prog === p} onClick={() => { setProg(p); setOpen(null) }}>{p ?? 'Todos'}</button>
              ))}
            </div>
          )}
          {multi && (
            <div role="group" aria-label="Equipamento" style={{ display: 'flex', alignItems: 'center' }}>
              <span className="muted" style={{ marginRight: 8 }}>Equipamento</span>
              <button className={`seg ${shownInst === null ? 'on' : ''}`} aria-pressed={shownInst === null} onClick={() => setInst(null)}>Todos</button>
              {instruments.map(i => (
                <button key={i} className={`seg ${shownInst === i ? 'on' : ''}`} aria-pressed={shownInst === i} onClick={() => setInst(i)}>
                  <svg width="10" height="10" aria-hidden="true" style={{ marginRight: 6 }}><circle cx="5" cy="5" r="5" fill={instColor(i)} /></svg>{i}
                </button>
              ))}
            </div>
          )}
        </div>
        {hiddenFail.length + hiddenPending.length > 0 && (
          <div className="rep-warn">
            Fora desta selecção há rondas mais antigas com {[
              hiddenFail.length ? `falha: ${joined(hiddenFail)}` : '',
              hiddenPending.length ? `avaliação técnica pendente: ${joined(hiddenPending)}` : '',
            ].filter(Boolean).join('; ')}. <button type="button" className="lnkbtn" onClick={() => setLast(0)}>Mostrar todas</button>
          </div>
        )}
        {newer.length > 0 && <div className="rep-warn">O {allRounds[0].scheme} tem rondas mais recentes sem resultado deste analito: {newer.join(', ')}.</div>}
        {units.length > 0 && <div className="rep-warn">A unidade mudou entre rondas ({units.join(' e ')}): os valores não são directamente comparáveis; compare pelo SDI e pelo BIAS%.</div>}
        {(scope === null || scope.semData.length > 0) && (
          <div className="rep-warn">Sem data de tratamento, por isso fora do comprovativo: {scope?.semData.join(', ') ?? joined(shown)}. Registe-a em Relatórios, «Quadro anual e datas de tratamento».</div>
        )}
        <RoundCards originKey={origin ? keyOf(origin.scheme, origin.round) : undefined} rounds={shown} dates={treated} showInst={multi && shownInst === null} selected={selected} onSelect={id => setOpen({ id, from: 'cards' })} onTreat={onTreat} />
        <div className="muted">Clique numa linha para ver o detalhe. A data é a de tratamento. Barra verde: intervalo de −ETa a +ETa; o traço é o BIAS%, vermelho quando a decisão é falha.</div>
      </section>
      <div ref={panel} hidden={open?.from !== 'cards'}>{open?.from === 'cards' && <ResultPanel key={open.id} id={open.id} me={me} onChanged={onChanged} />}</div>
      <div className="row">
        <section className="card">
          <h2>SDI por resultado</h2>
          <div className="muted">Faixa âmbar 2 &lt; |SDI| ≤ 3; tracejado: limite do critério (3,0).</div>
          <Trend points={ar.map(r => pt(r, r.sdi, r.sdi_origin, 2))} minAbs={3.5} yLabel="SDI" ariaLabel="SDI por resultado"
            bands={[{ from: 2, to: 3, fill: '#fff4dc' }, { from: -3, to: -2, fill: '#fff4dc' }, { from: 3, to: 99, fill: '#fbe3e3' }, { from: -99, to: -3, fill: '#fbe3e3' }]}
            limits={[3, -3]} marked={marked} />
        </section>
        <section className="card">
          <h2>BIAS% por resultado</h2>
          <div className="muted">{eta === null ? 'Sem ETa definido.' : `Zona verde: |BIAS| ≤ ETa (${String(eta).replace('.', ',')}%).`}</div>
          <Trend points={ar.map(r => pt(r, r.bias_pct, r.bias_origin, 1))} minAbs={eta ? eta * 1.2 : 5} yLabel="BIAS %" ariaLabel="BIAS percentual por resultado"
            bands={eta ? [{ from: -eta, to: eta, fill: '#e3f5e6' }] : []} limits={eta ? [eta, -eta] : []} marked={marked} />
        </section>
      </div>
      {(marked || multi) && (
        <div className="muted" style={{ marginTop: -12 }}>
          {marked && 'Os gráficos mostram todo o histórico; a barra azul no eixo assinala as rondas dos cartões. '}
          {multi && 'Cada cor é um equipamento e cada forma um nível; a linha une o mesmo nível do mesmo equipamento.'}
        </div>
      )}
      {multi && (
        <section className="card">
          <h2>Comparação entre equipamentos</h2>
          {/* Por programa: a mesma ronda («25/3») existe em programas diferentes, com amostras diferentes. */}
          {compared.map(p => (
            <div key={p} style={{ marginBottom: 20 }}>
              {multiProg && <h3 style={{ margin: '8px 0', fontSize: 15 }}>Programa {p}</h3>}
              <InstrumentComparison rows={all.filter(r => r.scheme_code === p)} instruments={instruments} eta={eta} unit={all.find(r => r.scheme_code === p && r.unit)?.unit ?? ''} />
            </div>
          ))}
        </section>
      )}
      <div className="row">
        <section className="card" style={{ flex: '1 1 400px' }}>
          <h2>Gráfico triângulo do ETa</h2>
          <EtaTriangle rows={triangleRows} eta={eta} rounds={sortRounds(triangleRows.map(r => r.round_label))} unit={unit} />
          {multiProg && <div className="muted">Só o programa mais recente ({allRounds[0].scheme}), porque a unidade pode diferir entre programas. Para ver outro, filtre por programa.</div>}
        </section>
        <section className="card" style={{ flex: '1.5 1 640px' }}>
          <h2>Resultados do analito</h2>
          <div style={{ overflowX: 'auto' }}>
            <table className="t compact" aria-label="Resultados do analito">
              <thead>
                <tr>
                  {multiProg && <th>Prog.</th>}<th>Ronda</th><th>Amostra</th>{showInst && <th title="Equipamento">Equip.</th>}
                  <th className="r" title="Resultado do laboratório">Lab.</th>
                  <th className="r" title="Alvo do grupo usado na decisão: peer (alvo do organizador) ou «todos» (média de todos os métodos)">Alvo</th>
                  <th title="Grupo a que se referem o alvo, o N, o SDI e o BIAS%">Grupo</th>
                  <th className="r" title="Número de resultados do grupo usado como alvo">N</th>
                  <th className="r">SDI</th><th className="r">BIAS%</th>
                  <th>Decisão</th>{withNotes && <th>Notas</th>}
                </tr>
              </thead>
              <tbody>
                {ar.map((r, i) => {
                  const reference = referenceOf(r)
                  // Linha mais grossa entre rondas (pedido de José Coelho, 22/12/2026).
                  const roundEnd = i < ar.length - 1 && (ar[i + 1].round_label !== r.round_label || ar[i + 1].scheme_code !== r.scheme_code)
                  return (
                    <tr key={r.result_key_id} className={roundEnd ? 'round-end' : undefined} onClick={() => setSelected(r.result_key_id)} style={{ cursor: 'pointer', background: selected === r.result_key_id ? '#eef5fd' : undefined }}>
                      {multiProg && <td>{r.scheme_code}</td>}<td>{r.round_label}</td><td>{r.sample_label}</td>
                      {showInst && <td title={instrumentTitle(r) ?? instrumentLabel(r)}>{instrumentLabel(r).replace(/^cobas\s+/i, '')}</td>}
                      <td className="r num used">{shownValue(r)}</td>
                      <td className="r num">{isWeak(r) && <span className="mark">◇</span>}{dec(decisionTarget(r))}</td>
                      <td title={r.comparison_reason}>{reference ? GROUP_LABEL[reference] : '—'}</td>
                      <td className="r num">{r.group_n ?? '—'}</td>
                      <td className="r num" title={r.sdi_origin ? `SDI ${r.sdi_origin}: ${r.sdi}` : undefined}>
                        {shownMetric(r.sdi, r.sdi_origin, 2)}{calculated && <i className="calc">{r.sdi_origin === 'calculado' && 'c'}</i>}
                      </td>
                      <td className="r num" title={r.bias_origin ? `BIAS ${r.bias_origin}: ${r.bias_pct}` : undefined}>
                        {shownMetric(r.bias_pct, r.bias_origin, 1)}{calculated && <i className="calc">{r.bias_origin === 'calculado' && 'c'}</i>}
                      </td>
                      <td>
                        <span className={`b ${OUTCOME[r.outcome].cls}`} title={OUTCOME[r.outcome].label}>{r.outcome === 'avaliacao_tecnica' ? 'Aval. técnica' : OUTCOME[r.outcome].label}</span>
                        {onTreat && TREATABLE.has(r.outcome) && <> <button type="button" className="lnkbtn" title="Tratar falha" aria-label="Tratar falha" onClick={e => { e.stopPropagation(); onTreat(r.result_key_id) }}>Tratar</button></>}
                      </td>
                      {withNotes && <td className="muted" title={`${r.comment_count} comentário(s), ${r.case_count} caso(s)`}>{[r.comment_count ? `${r.comment_count} com.` : '', r.case_count ? `${r.case_count} caso${r.case_count > 1 ? 's' : ''}` : ''].filter(Boolean).join(' · ')}</td>}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          {(ar.some(isWeak) || calculated) && (
            <div className="res-head muted">
              {ar.some(isWeak) && <span><span className="mark">◇</span> Alvo do peer com n &lt; 10: decide só o BIAS%</span>}
              {calculated && <span><i className="calc">c</i> Calculado pela aplicação</span>}
            </div>
          )}
          <div className="muted">Clique numa linha para ver o detalhe e comentar.</div>
        </section>
      </div>
      {open?.from === 'table' && <ResultPanel key={open.id} id={open.id} me={me} onChanged={onChanged} />}
    </div>
  )
}
