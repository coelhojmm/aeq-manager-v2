// Espelha backend/src/aeq/domain/taxonomy.py (nível 1 + proposta de subcategorias).
export const CATEGORIES: Record<string, string[]> = {
  'analítica/metodológica': ['calibração', 'reagente', 'equipamento', 'execução técnica', 'CIQ'],
  'administrativa/processual': ['transcrição', 'unidade', 'conversão de unidades', 'método/grupo mal declarado',
    'não submissão (esquecimento no envio)', 'manuseamento do material', 'troca de amostras',
    'resultado fora do intervalo de medição reportado como valor (ex.: «0» em vez de «<1»)'],
  'externa ao laboratório': ['material do organizador', 'avaliação do organizador', 'transporte'],
  indeterminada: [],
}
export const STATUS_LABEL: Record<string, string> = {
  aberto: 'Aberto', em_investigacao: 'Em investigação', accao_definida: 'Acção definida',
  verificacao_eficacia: 'Verificação de eficácia', fechado: 'Fechado',
}
export const EVENT_KIND: Record<string, string> = {
  amostras_danificadas: 'Amostras danificadas', transporte: 'Transporte', erro_organizador: 'Erro do organizador', outra: 'Outra / comentário do ensaio',
}
export const EVENT_EFFECT: Record<string, string> = {
  so_registo: 'Só registo', excluir_ronda: 'Excluir a ronda do relatório', excluir_analitos: 'Excluir analitos do relatório',
}
export const ACTION_KIND: Record<string, string> = { imediata: 'Imediata', correctiva: 'Correctiva', preventiva: 'Preventiva', verificacao: 'Verificação' }

/** «Acção definida» exige ≥ 1 acção registada; «Verificação de eficácia» exige ≥ 1 concluída
 *  (regra da API, 18/12/2026). */
export function statusAllowed(status: string, accoes: { done_at?: string | null }[]): boolean {
  if (status === 'accao_definida') return accoes.length > 0
  if (status === 'verificacao_eficacia') return accoes.some(a => !!a.done_at)
  return true
}
