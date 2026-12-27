// Decisão do critério e estado do tratamento, sempre da mesma forma em todos os ecrãs. Uma falha
// continua a ler-se «Falha» depois de tratada (é um facto), mas deixa de estar a vermelho.
import type { ResultRow } from '../api'
import { OUTCOME } from '../format'
import { TREATMENT } from '../taxonomy'

const FINAL_LABEL = { aceitavel: 'Aceitável', falha: 'Falha', nao_avaliavel: 'Não avaliável' }

export function DecisionBadge({ r, short = false, state = true }: { r: ResultRow; short?: boolean; /** Mostrar o estado do tratamento. */ state?: boolean }) {
  const t = r.treatment
  const label = short && r.outcome === 'avaliacao_tecnica' ? 'Aval. técnica' : OUTCOME[r.outcome].label
  return (
    <>
      <span className={`b ${OUTCOME[r.outcome].cls}${t === 'tratada' && r.outcome !== 'aceitavel' ? ' done' : ''}`} title={r.justification}>{label}</span>
      {r.final_outcome && <span className="muted" title="Decisão final após avaliação técnica"> → {FINAL_LABEL[r.final_outcome]}</span>}
      {state && t && <> <span className={`b ${TREATMENT[t].cls}`}>{TREATMENT[t].label}</span></>}
    </>
  )
}

/** Abre a página do resultado: «Tratar», «Continuar» ou «Ver»; nos outros, «Comentar». */
export function OpenResult({ r, onOpen, name = '' }: { r: ResultRow; onOpen: (id: number) => void; name?: string }) {
  const label = r.treatment ? TREATMENT[r.treatment].action : r.comment_count ? `${r.comment_count} coment.` : 'Comentar'
  return (
    <button type="button" className={r.treatment && r.treatment !== 'tratada' ? 'btn sec sm' : 'lnkbtn'}
      aria-label={`${label}${name ? `: ${name}` : ''}`} onClick={e => { e.stopPropagation(); onOpen(r.result_key_id) }}>{label}</button>
  )
}
