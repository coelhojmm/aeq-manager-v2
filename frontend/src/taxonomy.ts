import type { Treatment } from './api'

// Espelha backend/src/aeq/domain/taxonomy.py (nível 1 + proposta de subcategorias).
export const CATEGORIES: Record<string, string[]> = {
  'analítica/metodológica': ['calibração', 'reagente', 'equipamento', 'execução técnica', 'CIQ'],
  'administrativa/processual': ['transcrição', 'unidade', 'conversão de unidades', 'método/grupo mal declarado',
    'não submissão (esquecimento no envio)', 'manuseamento do material', 'troca de amostras',
    'resultado fora do intervalo de medição reportado como valor (ex.: «0» em vez de «<1»)'],
  'externa ao laboratório': ['material do organizador', 'avaliação do organizador', 'transporte'],
  indeterminada: [],
}
export const EVENT_KIND: Record<string, string> = {
  amostras_danificadas: 'Amostras danificadas', transporte: 'Transporte', erro_organizador: 'Erro do organizador', outra: 'Outra / comentário do ensaio',
}
export const EVENT_EFFECT: Record<string, string> = {
  so_registo: 'Só registo', excluir_ronda: 'Excluir a ronda do relatório', excluir_analitos: 'Excluir analitos do relatório',
}
export const ACTION_KIND: Record<string, string> = { imediata: 'Imediata', correctiva: 'Correctiva', preventiva: 'Preventiva', verificacao: 'Verificação' }

/** Estado de tratamento (calculado pelo servidor). A decisão «Falha» não muda; isto diz o que falta. */
export const TREATMENT: Record<Treatment, { label: string; cls: string; action: string }> = {
  por_tratar: { label: 'Por tratar', cls: 'todo', action: 'Tratar' },
  em_tratamento: { label: 'Em tratamento', cls: 'warn', action: 'Continuar' },
  aguarda_ronda: { label: 'Aguarda próxima ronda', cls: 'info', action: 'Continuar' },
  tratada: { label: 'Tratada', cls: 'ok', action: 'Ver' },
}
export const ANALYTICAL = 'analítica/metodológica'

/** O que falta para concluir. Espelha closure_problems() do servidor, que volta a verificar. */
export function missingToClose(c: { category: string; root_cause: string; patient_impact: string }, accoes: { kind: string; done_at?: string | null }[]): string[] {
  const out: string[] = []
  if (!c.category) out.push('escolher a categoria')
  else if (c.category !== 'indeterminada' && !c.root_cause.trim()) out.push('escrever a causa provável')
  if (c.category === ANALYTICAL) {
    if (!c.patient_impact.trim()) out.push('avaliar o impacto nos doentes')
    if (!accoes.some(a => a.kind === 'correctiva' && a.done_at)) out.push('ter uma acção correctiva concluída')
  }
  return out
}
