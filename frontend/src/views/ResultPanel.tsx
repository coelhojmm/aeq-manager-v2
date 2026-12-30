// Detalhe técnico de um resultado (decisão, proveniência, valor-alvo, histórico de decisões) e os
// seus comentários. O tratamento de falhas faz-se só na página do resultado, para não duplicar.
import { useEffect, useState } from 'react'
import { records, type Me, type ResultDetail } from '../api'
import { dec, decisionTarget, OUTCOME, shownValue } from '../format'
import { DecisionBadge } from './DecisionBadge'
import { SourceLink } from './SourceLink'
import { Timeline } from './Timeline'
import { TREATMENT } from '../taxonomy'

const ASSIGN: Record<string, string> = {
  algoritmo_a_iso13528: 'consenso robusto (Algoritmo A, ISO 13528)',
  media_apos_exclusao_3sd: 'consenso: média após exclusão ±3SD',
}
const LABEL: Record<string, string> = {
  rastreavel: 'rastreável', nao_rastreavel: 'não rastreável (consenso)',
  comutavel: 'comutável', nao_comutavel: 'não comutável', desconhecida: 'desconhecida (não declarada pelo organizador)',
}
const when = (s: string) => new Date(s).toLocaleString('pt-PT', { dateStyle: 'short', timeStyle: 'short' })

export function ResultPanel({ id, me, onChanged, onTreat, version = 0 }: { id: number; version?: number; me: Me; onChanged?: () => void; onTreat?: (id: number) => void }) {
  const [d, setD] = useState<ResultDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [reload, setReload] = useState(0)
  const canWrite = me.perfil !== 'leitura'

  useEffect(() => {
    let live = true
    records.result(id).then(r => { if (live) setD(r) }).catch(e => setError(String(e.message ?? e)))
    return () => { live = false }
  }, [id, reload, version])

  if (!d) return <div className="card muted">{error ?? 'A carregar…'}</div>
  return (
    <aside className="card" aria-label="Detalhe do resultado">
      <h2>{d.analyte_name} · {d.round_label} {d.sample_label}</h2>
      <div><DecisionBadge r={d} />{onTreat && <> <button type="button" className="btn sec sm" onClick={() => onTreat(id)}>{d.treatment ? `${TREATMENT[d.treatment].action === 'Ver' ? 'Ver tratamento' : `${TREATMENT[d.treatment].action} falha`}` : 'Abrir página do resultado'}</button></>}</div>
      <div className="muted">{d.justification}</div>
      <div className="muted">
        Resultado {shownValue(d)} {d.unit} · alvo do grupo usado {dec(decisionTarget(d))} · frente a {d.decision_group ?? 'nenhum grupo válido'} ({d.comparison_reason})
      </div>
      <SourceLink doc={d.origem} />
      {d.instrument_reported && (
        <div className="muted">
          Equipamento declarado no relatório: {d.instrument_reported}
          {d.instrument_alias_note && <> → <b>{d.instrument_declared}</b> ({d.instrument_alias_note}). O relatório original não é alterado.</>}
        </div>
      )}
      <h3 style={{ margin: '8px 0 0', fontSize: '.8125rem' }}>Valor-alvo</h3>
      <dl className="muted" style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '2px 10px', margin: 0 }}>
        <dt>Atribuição</dt><dd style={{ margin: 0 }}>{ASSIGN[d.alvo.target_assignment ?? ''] ?? d.alvo.target_assignment ?? '—'} · {d.alvo.comparison_group ?? '—'} (n={d.alvo.n_participants ?? '?'})</dd>
        <dt>Incerteza u</dt><dd style={{ margin: 0 }} title={d.alvo.target_u_basis ?? undefined}>{dec(d.alvo.target_u)} {d.unit}{d.alvo.target_u_negligible === false ? ' · não desprezável (u ≥ 0,3·σ): interpretar o z com cautela' : d.alvo.target_u_negligible ? ' · desprezável' : ''}</dd>
        <dt>Rastreabilidade</dt><dd style={{ margin: 0 }}>{LABEL[d.alvo.target_traceability ?? ''] ?? '—'}</dd>
        <dt>Comutabilidade</dt><dd style={{ margin: 0 }}>{LABEL[d.alvo.commutability ?? ''] ?? '—'}</dd>
      </dl>
      <h3 style={{ margin: '8px 0 0', fontSize: '.8125rem' }}>Histórico de decisões</h3>
      {d.decisoes.map(x => (
        <div key={x.id} className="muted" style={{ opacity: x.is_current ? 1 : 0.6 }}>
          {when(x.created_at)} · v{x.version_no} · {OUTCOME[x.outcome].label} · ETa {dec(x.eta_pct, '%')} · {x.eta_file}{x.is_current ? ' (vigente)' : ''}
        </div>
      ))}
      <Timeline events={d.cronologia ?? []} canWrite={canWrite} onSave={async (t, target) => {
        if (target?.tipo === 'nota') await records.addNote(target.caso_id!, t)
        else await records.comment(target?.result_key_id ?? id, t)
        setReload(x => x + 1); onChanged?.()
      }} />
      {error && <div className="err" role="alert">{error}</div>}
    </aside>
  )
}
