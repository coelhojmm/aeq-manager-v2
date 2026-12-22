// Vista por analito: tendências do SDI e do BIAS, gráfico triângulo do ETa e tabela com
// acesso ao detalhe/comentários de cada resultado.
import { useMemo, useState } from 'react'
import type { Me, ResultRow } from '../api'
import { EtaTriangle } from '../charts/EtaTriangle'
import { etaOf } from '../charts/geometry'
import { INSTRUMENT_COLORS, instrumentsOf } from '../charts/instruments'
import { Trend, type TrendPoint } from '../charts/Trend'
import { dec, decisionTarget, OUTCOME, referenceOf, roundDec, shownMetric, sortRounds, shownValue } from '../format'
import { instrumentLabel, instrumentTitle } from '../format'
import { InstrumentComparison } from './InstrumentComparison'
import { ResultPanel } from './ResultPanel'

const TREATABLE = new Set(['falha', 'avaliacao_tecnica'])
/** Grupo a que se referem o alvo, o N, o SDI e o BIAS% da linha. */
const GROUP_LABEL = { peer: 'peer', all: 'todos', independent: 'organiz.' }

interface Props { rows: ResultRow[]; analyte: number | null; onAnalyte: (code: number) => void; me: Me; onChanged: () => void; onTreat?: (id: number) => void }

export function Analyte({ rows, analyte, onAnalyte, me, onChanged, onTreat }: Props) {
  const analytes = useMemo(() => {
    const m = new Map<number, string>()
    rows.forEach(r => m.set(r.analyte_code, r.analyte_name))
    return [...m].sort((a, b) => a[1].localeCompare(b[1], 'pt'))
  }, [rows])
  const code = analyte ?? analytes[0]?.[0] ?? null
  const [selected, setSelected] = useState<number | null>(null)
  // Filtro de equipamento (null = todos). Só aparece quando o analito tem vários equipamentos.
  const [inst, setInst] = useState<string | null>(null)
  const all = useMemo(() => {
    const rounds = sortRounds(rows.map(r => r.round_label))
    return rows.filter(r => r.analyte_code === code)
      .sort((a, b) => rounds.indexOf(a.round_label) - rounds.indexOf(b.round_label) || a.sample_label.localeCompare(b.sample_label)
        || (a.instrument ?? '').localeCompare(b.instrument ?? '', 'pt', { numeric: true }))
  }, [rows, code])
  const instruments = instrumentsOf(all)
  const multi = instruments.length > 1
  const shownInst = inst !== null && instruments.includes(inst) ? inst : null
  const ar = shownInst ? all.filter(r => r.instrument === shownInst) : all
  const rounds = sortRounds(ar.map(r => r.round_label))
  const eta = etaOf(all)
  const cls = (r: ResultRow) => (rounds.length <= 3 ? `r${rounds.indexOf(r.round_label) + 1}` : 'r2')
  const instColor = (i: string | null | undefined) => (i ? INSTRUMENT_COLORS[instruments.indexOf(i) % INSTRUMENT_COLORS.length] : undefined)
  const pt = (r: ResultRow, v: string | null, origin: string | null, places: number): TrendPoint => ({
    key: String(r.result_key_id), label: `${r.round_label} ${r.sample_label}`,
    group: r.round_label, level: r.sample_label,
    value: v === null ? null : Number(origin === 'calculado' ? roundDec(v, places) : v), cls: cls(r),
    ...(multi ? { series: r.instrument ?? '', color: instColor(r.instrument) } : {}),
    tip: `${r.round_label} ${r.sample_label}${r.instrument ? ` · ${r.instrument}` : ''}: BIAS ${dec(r.bias_origin === 'calculado' ? roundDec(r.bias_pct, 1) : r.bias_pct, '%')} · SDI ${dec(r.sdi_origin === 'calculado' ? roundDec(r.sdi, 2) : r.sdi)} · frente a ${r.decision_group ?? '—'}`,
  })
  const unit = all.find(r => r.unit)?.unit ?? ''
  const showInst = all.some(r => r.instrument || r.instrument_declared)

  const withNotes = ar.some(r => r.comment_count || r.case_count)
  // Alvo do peer com n < 10 (sem grupo válido): mesmo losango vazio da tabela Resultados.
  const isWeak = (r: ResultRow) => r.decision_group === null && referenceOf(r) === 'peer'
  const calculated = ar.some(r => r.bias_origin === 'calculado' || r.sdi_origin === 'calculado')

  if (code === null) return <div className="card muted">Sem resultados.</div>
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <label className="fld" style={{ maxWidth: 360 }}>Analito
        <select className="in" value={code} onChange={e => { onAnalyte(Number(e.target.value)); setSelected(null) }}>
          {analytes.map(([c, n]) => <option key={c} value={c}>{n}</option>)}
        </select>
      </label>
      {multi && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
          <span className="muted">Equipamento</span>
          <div role="group" aria-label="Equipamento" style={{ display: 'flex' }}>
            <button className={`seg ${shownInst === null ? 'on' : ''}`} onClick={() => setInst(null)}>Todos</button>
            {instruments.map(i => (
              <button key={i} className={`seg ${shownInst === i ? 'on' : ''}`} onClick={() => setInst(i)}>
                <svg width="10" height="10" aria-hidden="true" style={{ marginRight: 6 }}><circle cx="5" cy="5" r="5" fill={instColor(i)} /></svg>{i}
              </button>
            ))}
          </div>
          <span className="muted">Nos gráficos de SDI e BIAS, cada cor é um equipamento e cada forma um nível; a linha une o mesmo nível do mesmo equipamento.</span>
        </div>
      )}
      <div className="row">
        <section className="card">
          <h2>SDI por resultado</h2>
          <div className="muted">Faixa âmbar 2 &lt; |SDI| ≤ 3; tracejado: limite do critério (3,0).</div>
          <Trend points={ar.map(r => pt(r, r.sdi, r.sdi_origin, 2))} minAbs={3.5} yLabel="SDI" ariaLabel="SDI por resultado"
            bands={[{ from: 2, to: 3, fill: '#fff4dc' }, { from: -3, to: -2, fill: '#fff4dc' }, { from: 3, to: 99, fill: '#fbe3e3' }, { from: -99, to: -3, fill: '#fbe3e3' }]}
            limits={[3, -3]} />
        </section>
        <section className="card">
          <h2>BIAS% por resultado</h2>
          <div className="muted">{eta === null ? 'Sem ETa definido.' : `Zona verde: |BIAS| ≤ ETa (${String(eta).replace('.', ',')}%).`}</div>
          <Trend points={ar.map(r => pt(r, r.bias_pct, r.bias_origin, 1))} minAbs={eta ? eta * 1.2 : 5} yLabel="BIAS %" ariaLabel="BIAS percentual por resultado"
            bands={eta ? [{ from: -eta, to: eta, fill: '#e3f5e6' }] : []} limits={eta ? [eta, -eta] : []} />
        </section>
      </div>
      {multi && (
        <section className="card">
          <h2>Comparação entre equipamentos</h2>
          <InstrumentComparison rows={all} instruments={instruments} eta={eta} unit={unit} />
        </section>
      )}
      <div className="row">
        <section className="card" style={{ flex: '1 1 400px' }}>
          <h2>Gráfico triângulo do ETa</h2>
          <EtaTriangle rows={ar} eta={eta} rounds={rounds} unit={unit} />
        </section>
        <section className="card" style={{ flex: '1.5 1 640px' }}>
          <h2>Resultados do analito</h2>
          <div style={{ overflowX: 'auto' }}>
            <table className="t compact">
              <thead>
                <tr>
                  <th>Ronda</th><th>Amostra</th>{showInst && <th title="Equipamento">Equip.</th>}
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
                  const roundEnd = i < ar.length - 1 && ar[i + 1].round_label !== r.round_label
                  return (
                    <tr key={r.result_key_id} className={roundEnd ? 'round-end' : undefined} onClick={() => setSelected(r.result_key_id)} style={{ cursor: 'pointer', background: selected === r.result_key_id ? '#eef5fd' : undefined }}>
                      <td>{r.round_label}</td><td>{r.sample_label}</td>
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
      {selected !== null && <ResultPanel key={selected} id={selected} me={me} onChanged={onChanged} />}
    </div>
  )
}
