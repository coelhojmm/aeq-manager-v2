// Tabela de resultados: uma linha por resultado, peer e «todos» lado a lado em cada estatística.
// O losango assinala a média usada como alvo na decisão (a escolha vem do servidor; aqui só se mostra).
import { Fragment, useEffect, useRef, useState } from 'react'
import type { GroupLiteral, ResultRow } from '../api'
import { dec, decisionTarget, instrumentLabel, instrumentTitle, lit, OUTCOME, referenceOf, shortName, shownMetric, shownValue, type Reference } from '../format'

/** Aviso «só peer»: explica a escolha do grupo, não a dispersão; mostra-se no detalhe. */
const ONLY_PEER = 'Só frente ao peer group'

const TREATABLE = new Set(['falha', 'avaliacao_tecnica'])
const FINAL_LABEL = { aceitavel: 'Aceitável', falha: 'Falha', nao_avaliavel: 'Não avaliável' }

/** Valor comum a todas as linhas, ou null se variar ou faltar nalguma (então a coluna mantém-se). */
function common(values: string[]): string | null {
  const first = values[0]
  return first && first !== '—' && values.every(v => v === first) ? first : null
}

function Mean({ group, marked, weak, open, detailId, onToggle }: {
  group: GroupLiteral | null | undefined; marked: boolean; weak: boolean
  open: boolean; detailId: string; onToggle: () => void
}) {
  const value = lit(group?.x)
  if (!marked) return <>{value}</>
  return (
    <button type="button" className="ref" aria-expanded={open} aria-controls={open ? detailId : undefined}
      title="Alvo usado na decisão: ver grupo, n e motivo" onClick={onToggle}>
      <span className="mark" aria-hidden="true">{weak ? '◇' : '◆'}</span>{value}
    </button>
  )
}

/** Detalhe da referência: grupo, n e motivo tal como registados na decisão. */
function ReferenceDetail({ r, reference }: { r: ResultRow; reference: Reference }) {
  const { peer, all } = r.metrics_literal
  const label = reference === 'all' ? 'todos os métodos'
    : reference === 'peer' ? `peer group${peer?.label ? ` (${peer.label})` : ''}`
      : reference === 'independent' ? 'valor atribuído pelo organizador' : 'sem alvo válido'
  const n = reference === 'all' ? all?.n : peer?.n
  const calculated = [
    r.bias_origin === 'calculado' ? `BIAS% ${dec(r.bias_pct)}` : null,
    r.sdi_origin === 'calculado' ? `SDI ${dec(r.sdi)}` : null,
  ].filter(Boolean).join(' · ')
  return (
    <dl className="kv">
      <dt>Alvo</dt><dd>{dec(decisionTarget(r))} — {label}{reference !== 'independent' && `, n = ${lit(n)}`}</dd>
      <dt>Escolha do grupo</dt><dd>{r.comparison_reason}</dd>
      <dt>Decisão</dt><dd>{r.justification}</dd>
      {r.comparison_flags.length > 0 && <><dt>Avisos</dt><dd>{r.comparison_flags.join('; ')}</dd></>}
      {calculated && <><dt>Calculado pela aplicação</dt><dd>{calculated}</dd></>}
    </dl>
  )
}

interface Props {
  rows: ResultRow[]; onTreat?: (id: number) => void
  /** Abre o menu Analito a partir do nome (22/12/2026). */
  onAnalyte?: (r: ResultRow) => void
  /** Resultado de onde se saiu para o menu Analito: ao voltar, a tabela abre nessa linha. */
  returnTo?: number | null
}

export function Results({ rows, onTreat, onAnalyte, returnTo }: Props) {
  const back = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    back.current?.scrollIntoView?.({ block: 'center' })
    back.current?.focus({ preventScroll: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps -- só ao entrar no menu
  }, [])
  const [openId, setOpenId] = useState<number | null>(null)
  const references = rows.map(referenceOf)
  // Uma ronda única mostra-se uma só vez, por cima da tabela. O equipamento fica sempre ao lado do
  // resultado, mesmo quando é único: um ensaio pode ter mais do que um (José Coelho, 22/12/2026).
  const round = common(rows.map(r => r.round_label))
  const withInstrument = rows.some(r => r.instrument || r.instrument_declared)
  const withTarget = references.includes('independent')
  const weakMark = rows.some((r, i) => references[i] === 'peer' && r.decision_group === null)
  const calculated = rows.some(r => r.bias_origin === 'calculado' || r.sdi_origin === 'calculado')
  const columns = 15 + (round ? 0 : 1) + (withInstrument ? 1 : 0) + (withTarget ? 1 : 0)
  return (
    <section className="card">
      <div className="res-head">
        <h2>Resultados</h2>
        {round && <span>Ronda <b>{round}</b></span>}
      </div>
      <div className="res-head muted">
        <span><span className="mark">◆</span> Alvo usado na decisão</span>
        {weakMark && <span><span className="mark">◇</span> Alvo do peer com n &lt; 10: decide só o BIAS%</span>}
        {calculated && <span><i className="calc">c</i> Calculado pela aplicação</span>}
        <details>
          <summary>ⓘ Critérios de avaliação</summary>
          O alvo é a média do peer group se n ≥ 10; senão a de todos os métodos (All methods) se n ≥ 10, com BIAS% e SDI
          calculados pela aplicação. Alguns analitos (ex.: cTnI, RDW) comparam-se só com o peer group. Sem nenhum grupo
          válido com n ≥ 10, decide só o BIAS%. ⚠ assinala avisos sobre a dispersão entre métodos (CV% &gt; 10%).
          Carregue na média assinalada para ver o motivo registado em cada resultado.
        </details>
      </div>
      <div className="scroll">
        <table className="t res">
          <thead>
            <tr>
              <th rowSpan={2} className="an">Analito</th>
              {!round && <th rowSpan={2}>Ronda</th>}
              <th rowSpan={2}>Amostra</th>
              {withInstrument && <th rowSpan={2}>Equipamento</th>}
              <th rowSpan={2} className="r" title="Resultado do laboratório">Lab.</th>
              {withTarget && <th rowSpan={2} className="r" title="Valor atribuído independente das médias; «—» quando o alvo é a média assinalada">Alvo</th>}
              <th colSpan={2} scope="colgroup" className="g">Média</th>
              <th colSpan={2} scope="colgroup" className="g" title="Desvio-padrão">SD</th>
              <th colSpan={2} scope="colgroup" className="g">CV%</th>
              <th colSpan={2} scope="colgroup" className="g" title="Número de resultados do grupo, tal como publicado">n</th>
              <th rowSpan={2} className="r b0">SDI</th><th rowSpan={2} className="r">BIAS%</th><th rowSpan={2} className="r">ETa%</th>
              <th rowSpan={2}>Decisão</th>
            </tr>
            <tr>
              {['Média', 'SD', 'CV%', 'n'].map(k => (
                <Fragment key={k}>
                  <th className="r b0" title="Peer group (mesmo método)">Peer</th>
                  <th className="r" title="Todos os métodos (All methods)">Todos</th>
                </Fragment>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => {
              const { peer, all } = r.metrics_literal
              const reference = references[i], open = openId === r.result_key_id
              const prev = rows[i - 1]
              // O nome repete-se sempre (não se perde ao deslocar), mas esbatido dentro do grupo.
              const repeated = prev?.analyte_code === r.analyte_code && prev.round_label === r.round_label
              const cls = (group: 'peer' | 'all') => `r num${group === 'peer' ? ' b0' : ''}${reference === group ? '' : ' sec'}`
              const cvFlags = r.comparison_flags.filter(f => !f.startsWith(ONLY_PEER)).join('; ')
              const toggle = () => setOpenId(open ? null : r.result_key_id)
              const detailId = `ref-${r.result_key_id}`
              const mean = { weak: r.decision_group === null, open, detailId, onToggle: toggle }
              return (
                <Fragment key={r.result_key_id}>
                  <tr className={repeated ? undefined : 'first'}>
                    <th scope="row" className={`an${repeated ? ' rep' : ''}`} title={r.analyte_name}>
                      {onAnalyte
                        ? <button type="button" className="an-link" ref={returnTo === r.result_key_id ? back : undefined} tabIndex={repeated ? -1 : undefined}
                            title={`${r.analyte_name}: ver todas as rondas no menu Analito`} onClick={() => onAnalyte(r)}>{shortName(r.analyte_name)}</button>
                        : shortName(r.analyte_name)}<div className="sub">{r.unit ?? '—'}</div>
                    </th>
                    {!round && <td>{r.round_label}</td>}
                    <td>{r.sample_label}</td>
                    {withInstrument && <td title={instrumentTitle(r)}>{instrumentLabel(r)}</td>}
                    <td className="r num used">{shownValue(r)}</td>
                    {withTarget && <td className={`r num${reference === 'independent' ? ' hit' : ' sec'}`}>
                      {reference === 'independent'
                        ? <Mean group={{ x: decisionTarget(r) ?? undefined }} marked {...mean} />
                        : '—'}
                    </td>}
                    <td className={`${cls('peer')}${reference === 'peer' ? ' hit' : ''}`}><Mean group={peer} marked={reference === 'peer'} {...mean} /></td>
                    <td className={`${cls('all')}${reference === 'all' ? ' hit' : ''}`}><Mean group={all} marked={reference === 'all'} {...mean} /></td>
                    <td className={cls('peer')}>{lit(peer?.sd)}</td><td className={cls('all')}>{lit(all?.sd)}</td>
                    <td className={cls('peer')}>{lit(peer?.cv)}</td>
                    <td className={cls('all')}>{cvFlags && <span title={cvFlags}>⚠ </span>}{lit(all?.cv)}</td>
                    <td className={cls('peer')}>{lit(peer?.n)}</td><td className={cls('all')}>{lit(all?.n)}</td>
                    <td className="r num b0" title={r.sdi_origin ? `SDI ${r.sdi_origin}: ${r.sdi}` : undefined}>
                      {shownMetric(r.sdi, r.sdi_origin, 2)}<i className="calc">{r.sdi_origin === 'calculado' && 'c'}</i>
                    </td>
                    <td className="r num" title={r.bias_origin ? `BIAS ${r.bias_origin}: ${r.bias_pct}` : undefined}>
                      {shownMetric(r.bias_pct, r.bias_origin, 1)}<i className="calc">{r.bias_origin === 'calculado' && 'c'}</i>
                    </td>
                    <td className="r num">{dec(r.eta_pct)}</td>
                    <td>
                      <span className={`b ${OUTCOME[r.outcome].cls}`} title={r.justification}>{OUTCOME[r.outcome].label}</span>
                      {r.final_outcome && <span className="muted" title="Decisão final após avaliação técnica"> → {FINAL_LABEL[r.final_outcome]}</span>}
                      {reference === null && <> <button type="button" className="lnkbtn" aria-expanded={open} aria-controls={open ? detailId : undefined} onClick={toggle}>Motivo</button></>}
                      {onTreat && TREATABLE.has(r.outcome) && <> <button className="btn sec" style={{ minHeight: 26, padding: '0 8px' }} onClick={() => onTreat(r.result_key_id)}>Tratar falha</button></>}
                    </td>
                  </tr>
                  {open && <tr className="detail" id={detailId}><td colSpan={columns}><ReferenceDetail r={r} reference={reference} /></td></tr>}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}
