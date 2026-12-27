// Relatório mensal de AEQ (desenho aprovado por José Coelho a 20/12/2026).
// Página de rosto (indicadores, ensaios do mês, falhas e decisões, pendentes de meses anteriores,
// com a validação no cabeçalho) + detalhe por ensaio (amostras, resultados com «Todos» e «Peer» lado a lado,
// comparação entre equipamentos, falhas e comentários, critério e rastreabilidade).
// O cálculo é todo do servidor: ecrã, PDF e Excel mostram os mesmos números.
import { Fragment, useEffect, useState } from 'react'
import { ApiError, monthReports, type Me, type MonthEnsaio, type MonthFailure, type MonthOption, type MonthReport as Rep, type MonthRow } from '../api'
import { dec, roundDec } from '../format'
import { ReportHeader } from './ReportHeader'

const d1 = (v: string | null | undefined) => dec(roundDec(v, 1))
const d2 = (v: string | null | undefined) => dec(roundDec(v, 2))
const lit = (v: string | null | undefined) => dec(v ?? null)
const dateLabel = (iso: string | null | undefined) => (iso ? iso.slice(0, 10).split('-').reverse().join('/') : '—')
const shown = (r: { operador: string | null; resultado: string | null; qualitativo: string | null }) =>
  r.resultado === null ? (r.qualitativo ?? '—') : `${r.operador && r.operador !== '=' ? r.operador + ' ' : ''}${dec(r.resultado)}`
const linkStyle = { display: 'inline-flex', alignItems: 'center', textDecoration: 'none' } as const

function failureText(f: MonthFailure): string {
  return [f.justificacao_accao, ...f.comentarios].filter(Boolean).join(' · ') || '—'
}
function causeText(f: MonthFailure): string {
  return f.causa + (f.subcategoria ? ` (${f.subcategoria})` : '') + (f.imputavel_metodo ? '' : ' — não imputável ao método')
}
function decisionBadge(r: MonthRow) {
  const cls = r.falha_criterio ? 'fail' : r.contagem.startsWith('pendente') ? 'warn' : r.no_denominador ? 'ok' : 'na'
  return <span className={`b ${cls}`}>{r.decisao}</span>
}

interface Props { me: Me; onTreat: (resultKeyId: number) => void }

export function MonthReport({ me, onTreat }: Props) {
  const [months, setMonths] = useState<MonthOption[] | null>(null)
  const [sel, setSel] = useState<string>('')
  const [rep, setRep] = useState<Rep | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    monthReports.months()
      .then(m => { setMonths(m); setSel(cur => cur || (m[0] ? `${m[0].ano}-${m[0].mes}` : '')) })
      .catch(e => setError(e instanceof ApiError ? e.message : String(e)))
  }, [])

  const [ano, mes] = sel ? sel.split('-').map(Number) : [0, 0]
  useEffect(() => {
    if (!ano) return
    let live = true
    monthReports.get(ano, mes)
      .then(r => { if (live) { setRep(r); setError(null) } })
      .catch(e => { if (live) { setRep(null); setError(e instanceof ApiError ? e.message : String(e)) } })
    return () => { live = false }
  }, [ano, mes, version])

  const canWrite = me.perfil !== 'leitura'
  const s = rep?.resumo
  const pa = rep?.pendentes_anteriores

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <section className="card">
        <h2>Relatório mensal</h2>
        <div className="muted">
          Cada ensaio entra no mês da sua data de tratamento. Página de rosto com os números do mês e as decisões
          sobre cada falha, seguida do detalhe por ensaio — os mesmos dados do PDF e do Excel.
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'end' }}>
          <label className="fld" style={{ minWidth: 220 }}>Mês (data de tratamento)
            <select className="in" value={sel} onChange={e => setSel(e.target.value)} aria-label="Mês do relatório">
              {(months ?? []).map(m => (
                <option key={`${m.ano}-${m.mes}`} value={`${m.ano}-${m.mes}`}>{m.nome} ({m.ensaios} {m.ensaios === 1 ? 'ensaio' : 'ensaios'})</option>
              ))}
            </select>
          </label>
          {ano > 0 && <>
            <a className="btn" style={linkStyle} href={monthReports.pdfUrl(ano, mes)}>Descarregar PDF</a>
            <a className="btn sec" style={linkStyle} href={monthReports.xlsxUrl(ano, mes)}>Descarregar Excel</a>
          </>}
        </div>
        {months && months.length === 0 && <div className="muted">Ainda não há ensaios com data de tratamento.</div>}
        {error && <div className="err" role="alert">{error}</div>}
      </section>

      {rep && s && pa && <>
        {/* ---------------- Página de rosto ---------------- */}
        <section className="card" aria-label="Página de rosto">
          <ReportHeader title="Avaliação Externa da Qualidade" subtitle={`Relatório mensal · ${rep.area}`}
            right={rep.mes_nome} rightSub={`${dateLabel(rep.desde)} a ${dateLabel(rep.ate)}`}
            meta={[['Elaborado em', dateLabel(rep.elaborado_em)], ['Gerado por', me.utilizador], ['Validado por', rep.validado_por]]} />
          {/* Os mesmos três blocos do PDF (kpi_groups em month_report_export.py). */}
          <div className="rep-panels">
            {[
              { title: 'Avaliação do mês', items: rep.indicadores.slice(0, 3), alert: false },
              { title: 'Falhas', items: rep.indicadores.slice(3, 6), alert: s.falhas > 0 },
              { title: 'Contados à parte', items: rep.indicadores.slice(6), alert: false },
            ].map(g => (
              <section key={g.title} className={`rep-panel ${g.alert ? 'alert' : ''}`} aria-label={g.title}>
                <h3>{g.title}</h3>
                <div className="rep-nums">
                  {g.items.map(([label, value]) => (
                    <div key={label}><div className="v num">{value}</div><div className="l">{label}</div></div>
                  ))}
                </div>
              </section>
            ))}
          </div>
          <div className="muted">{rep.nota}</div>
          {rep.avisos.length > 0 && (
            <div className="rep-warn" role="status">
              <strong>Atenção:</strong>
              <ul>{rep.avisos.map(w => <li key={w}>{w}</li>)}</ul>
            </div>
          )}

          <h3 className="rep-h">Ensaios tratados no mês</h3>
          {rep.ensaios.length === 0 ? <div className="muted">Sem ensaios tratados neste mês.</div> : (
            <div className="scroll">
              <table className="t">
                <thead><tr>
                  <th>Subárea</th><th>Organizador</th><th>Programa</th><th>Ronda</th><th>Tratado em</th>
                  <th className="r">Resultados</th><th className="r">Avaliados</th><th className="r">Falhas</th><th className="r">% falhas</th>
                  <th className="r">Não imputáveis</th><th className="r">Pendentes</th><th className="r">Não avaliáveis</th>
                </tr></thead>
                <tbody>
                  {rep.ensaios.map(e => (
                    <tr key={`${e.programa}-${e.ronda}`}>
                      <td>{e.subarea}</td><td>{e.organizador}</td>
                      <td><a href={`#ensaio-${e.programa}-${e.ronda}`}>{e.programa}</a> <span className="dim">{e.programa_nome}</span></td>
                      <td>{e.ronda}</td><td className="num">{dateLabel(e.data_tratamento)}</td>
                      <td className="r num">{e.resultados_total}</td><td className="r num">{e.avaliados}</td>
                      <td className={`r num ${e.falhas ? 'used' : ''}`}>{e.falhas}</td><td className="r num">{dec(e.pct_falhas, ' %')}</td>
                      <td className="r num">{e.falhas_nao_imputaveis}</td><td className="r num">{e.pendentes}</td><td className="r num">{e.nao_avaliaveis}</td>
                    </tr>
                  ))}
                  <tr className="tot">
                    <td colSpan={5}>Total</td>
                    <td className="r num">{rep.ensaios.reduce((a, e) => a + e.resultados_total, 0)}</td>
                    <td className="r num">{s.resultados_avaliados}</td><td className="r num">{s.falhas}</td>
                    <td className="r num">{dec(s.pct_falhas, ' %')}</td><td className="r num">{s.falhas_nao_imputaveis}</td>
                    <td className="r num">{s.avaliacao_tecnica}</td><td className="r num">{s.nao_avaliaveis}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          )}

          <h3 className="rep-h">Falhas do mês e decisões</h3>
          {rep.falhas.length === 0 ? <div className="muted">Sem falhas neste mês.</div> : (
            <FailureTable failures={rep.falhas} onTreat={onTreat} withScheme />
          )}

          <h3 className="rep-h">Pendentes e casos em aberto de meses anteriores</h3>
          {pa.casos_abertos.length + pa.avaliacao_tecnica.length + pa.falhas_sem_caso.length === 0
            ? <div className="muted">Nenhum.</div>
            : (
              <div className="scroll">
                <table className="t">
                  <thead><tr><th>Tipo</th><th>Ensaio</th><th>Analito</th><th>Detalhe</th><th></th></tr></thead>
                  <tbody>
                    {pa.casos_abertos.map(c => (
                      <tr key={`c${c.caso_id}`}>
                        <td><span className="b warn">Caso {c.caso_id} em aberto</span></td>
                        <td>{c.programas.join(', ')}</td><td>{c.analitos.join(', ')}</td>
                        <td className="muted">{c.estado} · causa: {c.causa} · aberto a {dateLabel(c.aberto_em)} · {c.resultados} resultado(s)</td><td></td>
                      </tr>
                    ))}
                    {pa.avaliacao_tecnica.map(r => (
                      <tr key={`t${r.result_key_id}`}>
                        <td><span className="b warn">Aguarda decisão final</span></td>
                        <td>{r.programa} {r.ronda} <span className="dim">({dateLabel(r.data_tratamento)})</span></td>
                        <td>{r.analito}</td><td className="muted">{r.amostra} · {r.equipamento ?? '—'}</td>
                        <td><button className="lnkbtn" onClick={() => onTreat(r.result_key_id)}>Abrir</button></td>
                      </tr>
                    ))}
                    {pa.falhas_sem_caso.map(r => (
                      <tr key={`f${r.result_key_id}`}>
                        <td><span className="b fail">Falha sem caso</span></td>
                        <td>{r.programa} {r.ronda} <span className="dim">({dateLabel(r.data_tratamento)})</span></td>
                        <td>{r.analito}</td><td className="muted">{r.amostra} · {r.equipamento ?? '—'}</td>
                        <td><button className="lnkbtn" onClick={() => onTreat(r.result_key_id)}>Tratar</button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
        </section>

        {/* ---------------- Detalhe por ensaio ---------------- */}
        {rep.ensaios.map(e => (
          <EnsaioDetail key={`${e.programa}-${e.ronda}`} e={e} canWrite={canWrite} onTreat={onTreat} onChanged={() => setVersion(v => v + 1)} />
        ))}
      </>}
    </div>
  )
}

function FailureTable({ failures, onTreat, withScheme }: { failures: MonthFailure[]; onTreat: (id: number) => void; withScheme?: boolean }) {
  return (
    <div className="scroll">
      <table className="t">
        <thead><tr>
          {withScheme && <th>Ensaio</th>}<th>Analito</th><th>Amostra</th><th>Equip.</th><th className="r">Resultado</th>
          <th className="r">BIAS % / ETa %</th><th className="r">SDI</th><th>Frente a</th><th>Causa</th>
          <th style={{ minWidth: 280 }}>Justificação, acção decidida e comentários</th><th>Estado do caso</th><th></th>
        </tr></thead>
        <tbody>
          {failures.map(f => (
            <tr key={f.result_key_id}>
              {withScheme && <td>{f.programa} · {f.ronda}</td>}
              <td>{f.analito}</td><td>{f.amostra}</td><td>{f.equipamento ?? '—'}</td>
              <td className="r num">{shown(f)} <span className="dim">{f.unidade ?? ''}</span></td>
              <td className="r num">{d1(f.bias_pct)} / {d1(f.eta_pct)}</td><td className="r num">{d2(f.sdi)}</td>
              <td>{f.frente_a ?? '—'}</td><td>{causeText(f)}</td>
              <td style={{ whiteSpace: 'normal' }}>{failureText(f)}</td>
              <td>{f.caso_id === null ? <span className="b warn">sem caso</span> : <span className="b na">{f.estado_caso} (caso {f.caso_id})</span>}</td>
              <td><button className="lnkbtn" onClick={() => onTreat(f.result_key_id)}>{f.caso_id === null ? 'Tratar' : 'Abrir'}</button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function SampleRow({ e, amostra, value, canWrite, onChanged }: { e: MonthEnsaio; amostra: string; value: string | null; canWrite: boolean; onChanged: () => void }) {
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState(value ?? '')
  const [err, setErr] = useState<string | null>(null)
  const save = () => {
    monthReports.setSample(e.programa, e.ronda, amostra, text)
      .then(() => { setEditing(false); setErr(null); onChanged() })
      .catch(x => setErr(x instanceof ApiError ? x.message : String(x)))
  }
  return (
    <tr>
      <td>{amostra}</td>
      <td style={{ whiteSpace: 'normal' }}>
        {editing ? (
          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <input className="in" value={text} onChange={x => setText(x.target.value)} aria-label={`Características da amostra ${amostra}`} placeholder="ex.: Pooled normal human serum" />
            <button className="btn" disabled={text.trim().length < 3} onClick={save}>Guardar</button>
            <button className="btn sec" onClick={() => { setEditing(false); setText(value ?? '') }}>Cancelar</button>
          </div>
        ) : value ?? <span className="dim">não indicadas pelo organizador / por registar</span>}
        {err && <div className="err" role="alert">{err}</div>}
      </td>
      <td>{canWrite && !editing && <button className="lnkbtn" onClick={() => setEditing(true)}>{value ? 'Corrigir' : 'Registar'}</button>}</td>
    </tr>
  )
}

function EnsaioDetail({ e, canWrite, onTreat, onChanged }: { e: MonthEnsaio; canWrite: boolean; onTreat: (id: number) => void; onChanged: () => void }) {
  const commented = e.resultados.filter(r => r.comentarios.length > 0 && !r.falha_criterio)
  return (
    <section className="card" id={`ensaio-${e.programa}-${e.ronda}`} aria-label={`Ensaio ${e.programa} ${e.ronda}`}>
      <div className="rep-band small"><span>{e.programa} — {e.programa_nome} · ronda {e.ronda}</span><span className="side">{e.organizador}</span></div>
      <dl className="kv rep-head">
        <dt>Subárea</dt><dd>{e.subarea}</dd><dt>Tratado em</dt><dd>{dateLabel(e.data_tratamento)}</dd>
        <dt>Avaliados</dt><dd>{e.avaliados} ({e.analitos} analitos)</dd>
        <dt>Falhas do método</dt><dd>{e.falhas}{e.pct_falhas !== null ? ` (${dec(e.pct_falhas, ' %')})` : ''}</dd>
        <dt>Pendentes / não avaliáveis</dt><dd>{e.pendentes} / {e.nao_avaliaveis}</dd>
      </dl>

      <h3 className="rep-h">Amostras</h3>
      <table className="t nosticky">
        <thead><tr><th style={{ width: 90 }}>Amostra</th><th>Características da amostra</th><th style={{ width: 90 }}></th></tr></thead>
        <tbody>{e.amostras.map(a => <SampleRow key={a.amostra} e={e} amostra={a.amostra} value={a.caracteristicas} canWrite={canWrite} onChanged={onChanged} />)}</tbody>
      </table>

      <h3 className="rep-h">Resultados</h3>
      <div className="scroll">
        <table className="t rep-res">
          <thead>
            <tr>
              <th colSpan={5}></th>
              <th colSpan={5} className="grp-h">Todos os métodos</th>
              <th colSpan={6} className="grp-h">Peer group (método)</th>
              <th colSpan={3}></th>
            </tr>
            <tr>
              <th>Analito</th><th>Amostra</th><th>Equip.</th><th>Unid.</th><th className="r">Resultado</th>
              <th className="r">n</th><th className="r">Média</th><th className="r">SD</th><th className="r">SDI</th><th className="r">BIAS %</th>
              <th>Grupo</th><th className="r">n</th><th className="r" title="Valor-alvo atribuído pelo organizador">Alvo</th><th className="r">SD</th><th className="r">SDI</th><th className="r">BIAS %</th>
              <th>Frente a</th><th className="r">ETa %</th><th>Decisão</th>
            </tr>
          </thead>
          <tbody>
            {e.resultados.map(r => {
              const t = r.todos, p = r.peer
              const all = r.frente_a === 'todos', peer = r.frente_a === 'peer' || r.frente_a === 'só peer'
              return (
                <tr key={r.result_key_id}>
                  <td>{r.analito}</td><td>{r.amostra}</td><td>{r.equipamento ?? '—'}</td><td className="dim">{r.unidade ?? ''}</td>
                  <td className="r num">{shown(r)}</td>
                  <td className={`r num ${all ? 'ug' : ''}`}>{t?.n ?? '—'}</td><td className={`r num ${all ? 'ug' : ''}`}>{lit(t?.media)}</td>
                  <td className={`r num ${all ? 'ug' : ''}`}>{lit(t?.sd_literal)}</td><td className={`r num ${all ? 'ug' : ''}`}>{d2(t?.sdi)}</td>
                  <td className={`r num ${all ? 'ug' : ''}`}>{d1(t?.bias_pct)}</td>
                  <td className={`dim ${peer ? 'ug' : ''}`} style={{ fontSize: 12 }}>{p?.grupo ?? '—'}</td>
                  <td className={`r num ${peer ? 'ug' : ''}`}>{p?.n ?? '—'}</td><td className={`r num ${peer ? 'ug' : ''}`}>{lit(r.alvo_organizador)}</td>
                  <td className={`r num ${peer ? 'ug' : ''}`}>{lit(p?.sd_literal)}</td><td className={`r num ${peer ? 'ug' : ''}`}>{d2(p?.sdi)}</td>
                  <td className={`r num ${peer ? 'ug' : ''}`}>{d1(p?.bias_pct)}</td>
                  <td>{r.frente_a ?? '—'}</td><td className="r num">{d1(r.eta_pct)}</td><td>{decisionBadge(r)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <div className="muted">
        Sombreado: grupo usado na decisão. Alvo do peer = valor atribuído pelo organizador; BIAS e SDI do peer publicados pelo
        organizador, os de todos os métodos calculados pela aplicação.
      </div>

      {e.comparacao_equipamentos.length > 0 && <>
        <h3 className="rep-h">Comparação entre equipamentos <span className="dim">(critério: amplitude &lt; 2/3 do ETa)</span></h3>
        <div className="scroll">
          <table className="t">
            <thead><tr><th>Analito</th><th>Amostra</th><th>Valores por equipamento</th><th className="r">Média</th><th className="r">Amplitude %</th><th className="r">Limite % (2/3 ETa)</th><th>Cumpre</th></tr></thead>
            <tbody>
              {e.comparacao_equipamentos.map(c => (
                <tr key={`${c.codigo_edeia}-${c.amostra}`}>
                  <td>{c.analito}</td><td>{c.amostra}</td>
                  <td className="num">{Object.entries(c.valores).map(([k, v]) => `${k}: ${dec(v)}`).join(' · ')}</td>
                  <td className="r num">{d2(c.media)}</td><td className="r num">{d1(c.amplitude_pct)}</td><td className="r num">{d1(c.limite_pct)}</td>
                  <td>{c.cumpre === null ? '—' : <span className={`b ${c.cumpre ? 'ok' : 'fail'}`}>{c.cumpre ? 'sim' : 'não'}</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </>}

      <h3 className="rep-h">Falhas e comentários</h3>
      {e.falhas_lista.length === 0 && commented.length === 0 && <div className="muted">Sem falhas nem comentários.</div>}
      {e.falhas_lista.length > 0 && <FailureTable failures={e.falhas_lista} onTreat={onTreat} />}
      {commented.length > 0 && (
        <table className="t">
          <thead><tr><th>Analito</th><th>Amostra</th><th>Equip.</th><th>Decisão</th><th>Comentário</th></tr></thead>
          <tbody>
            {commented.map(r => (
              <tr key={r.result_key_id}>
                <td>{r.analito}</td><td>{r.amostra}</td><td>{r.equipamento ?? '—'}</td><td>{decisionBadge(r)}</td>
                <td style={{ whiteSpace: 'normal' }}>
                  {[r.decisao_final ? `Decisão final: ${r.decisao_final.justificacao}` : null, ...r.comentarios.map(c => c.texto)].filter(Boolean).join(' · ')}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {e.ocorrencias.length > 0 && <>
        <h3 className="rep-h">Ocorrências do ensaio</h3>
        <ul className="muted">{e.ocorrencias.map((o, i) => <li key={i}>{o.tipo} ({o.efeito}): {o.texto} — {o.autor}, {dateLabel(o.em)}</li>)}</ul>
      </>}

      <h3 className="rep-h">Critério aplicado e rastreabilidade</h3>
      <dl className="kv">
        <dt>Critério de falha</dt><dd>{e.criterios.join('; ') || '—'}</dd>
        <dt>Tabela de critérios</dt><dd>{e.tabelas_criterios.join(', ') || '—'}</dd>
        <dt>Tabela de ETa</dt><dd>{e.tabelas_eta.join(', ') || '—'}</dd>
        {e.documentos.map(([n, sha]) => <Fragment key={sha}><dt>Documento</dt><dd>{n} <span className="mono dim">SHA-256 {sha.slice(0, 16)}…</span></dd></Fragment>)}
      </dl>
    </section>
  )
}
