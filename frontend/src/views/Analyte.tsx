// Vista por analito: tendências do SDI e do BIAS, gráfico triângulo do ETa e tabela com
// acesso ao detalhe/comentários de cada resultado.
import { useMemo, useState } from 'react'
import type { Me, ResultRow } from '../api'
import { EtaTriangle } from '../charts/EtaTriangle'
import { etaOf } from '../charts/geometry'
import { Trend, type TrendPoint } from '../charts/Trend'
import { dec, OUTCOME, roundDec, sortRounds, shownValue } from '../format'
import { ResultPanel } from './ResultPanel'

interface Props { rows: ResultRow[]; analyte: number | null; onAnalyte: (code: number) => void; me: Me; onChanged: () => void }

export function Analyte({ rows, analyte, onAnalyte, me, onChanged }: Props) {
  const analytes = useMemo(() => {
    const m = new Map<number, string>()
    rows.forEach(r => m.set(r.analyte_code, r.analyte_name))
    return [...m].sort((a, b) => a[1].localeCompare(b[1], 'pt'))
  }, [rows])
  const code = analyte ?? analytes[0]?.[0] ?? null
  const [selected, setSelected] = useState<number | null>(null)
  const ar = useMemo(() => {
    const rounds = sortRounds(rows.map(r => r.round_label))
    return rows.filter(r => r.analyte_code === code)
      .sort((a, b) => rounds.indexOf(a.round_label) - rounds.indexOf(b.round_label) || a.sample_label.localeCompare(b.sample_label))
  }, [rows, code])
  const rounds = sortRounds(ar.map(r => r.round_label))
  const eta = etaOf(ar)
  const cls = (r: ResultRow) => (rounds.length <= 3 ? `r${rounds.indexOf(r.round_label) + 1}` : 'r2')
  const pt = (r: ResultRow, v: string | null, origin: string | null, places: number): TrendPoint => ({
    key: String(r.result_key_id), label: `${r.round_label} ${r.sample_label}`,
    value: v === null ? null : Number(origin === 'calculado' ? roundDec(v, places) : v), cls: cls(r),
    tip: `${r.round_label} ${r.sample_label}: BIAS ${dec(r.bias_origin === 'calculado' ? roundDec(r.bias_pct, 1) : r.bias_pct, '%')} · SDI ${dec(r.sdi_origin === 'calculado' ? roundDec(r.sdi, 2) : r.sdi)} · frente a ${r.decision_group ?? '—'}`,
  })
  const unit = ar.find(r => r.unit)?.unit ?? ''

  if (code === null) return <div className="card muted">Sem resultados.</div>
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <label className="fld" style={{ maxWidth: 360 }}>Analito
        <select className="in" value={code} onChange={e => { onAnalyte(Number(e.target.value)); setSelected(null) }}>
          {analytes.map(([c, n]) => <option key={c} value={c}>{n}</option>)}
        </select>
      </label>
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
      <div className="row">
        <section className="card">
          <h2>Gráfico triângulo do ETa</h2>
          <EtaTriangle rows={ar} eta={eta} rounds={rounds} unit={unit} />
        </section>
        <section className="card">
          <h2>Resultados do analito</h2>
          <table className="t">
            <thead><tr><th>Ronda</th><th>Amostra</th><th className="r">Resultado</th><th className="r">Alvo</th><th>Frente a</th><th>Decisão</th><th>Notas</th></tr></thead>
            <tbody>
              {ar.map(r => (
                <tr key={r.result_key_id} onClick={() => setSelected(r.result_key_id)} style={{ cursor: 'pointer', background: selected === r.result_key_id ? '#eef5fd' : undefined }}>
                  <td>{r.round_label}</td><td>{r.sample_label}</td>
                  <td className="r num">{shownValue(r)}</td><td className="r num">{dec(r.target_numeric)}</td>
                  <td>{r.decision_group ?? '—'}</td>
                  <td><span className={`b ${OUTCOME[r.outcome].cls}`}>{OUTCOME[r.outcome].label}</span></td>
                  <td className="muted">{r.comment_count ? `${r.comment_count} coment.` : ''}{r.case_count ? ` · ${r.case_count} caso(s)` : ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="muted">Clique numa linha para ver o detalhe e comentar.</div>
        </section>
      </div>
      {selected !== null && <ResultPanel key={selected} id={selected} me={me} onChanged={onChanged} />}
    </div>
  )
}
