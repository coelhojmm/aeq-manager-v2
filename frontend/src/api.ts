// Cliente da API. Os números decimais chegam como TEXTO (ex.: "5.30") e assim ficam:
// a interface só os formata para leitura, nunca os converte para cálculo (invariante I7).

export type Decimal = string

export interface Me { utilizador: string; nome: string; perfil: 'leitura' | 'tecnico' | 'admin' }

export interface GroupLiteral { n?: string; x?: string; sd?: string; cv?: string; label?: string; unit?: string }

export interface ResultRow {
  result_key_id: number
  scheme_code: string
  scheme_name: string
  round_label: string
  sample_label: string
  analyte_code: number
  analyte_name: string
  instrument?: string | null
  instrument_model?: string | null
  /** Equipamento declarado no relatório (literal, RAW). */
  instrument_reported?: string | null
  /** Modelo a mostrar, já com a correcção registada (ex.: «e602» → e801). */
  instrument_declared?: string | null
  instrument_alias_note?: string | null
  /** Decisão final após avaliação técnica (vigente), se registada. */
  final_outcome?: 'aceitavel' | 'falha' | 'nao_avaliavel' | null
  status: string
  operator: '=' | '<' | '≤' | '>' | '≥' | null
  value_numeric: Decimal | null
  unit: string | null
  target_numeric: Decimal | null
  /** Origem do valor-alvo do organizador (ex.: consenso_pares = média do peer group). */
  target_type?: string | null
  /** Alvo do grupo usado na decisão (peer ou média de todos os métodos). */
  decision_target?: Decimal | null
  outcome: Outcome
  justification: string
  decision_group: 'peer' | 'todos' | null
  comparison_reason: string
  comparison_flags: string[]
  group_n: number | null
  bias_pct: Decimal | null
  bias_origin: 'publicado' | 'calculado' | null
  sdi: Decimal | null
  sdi_origin: 'publicado' | 'calculado' | null
  eta_pct: Decimal | null
  sdi_limit: Decimal | null
  metrics_literal: { 'D%'?: string; z?: string; peer?: GroupLiteral | null; all?: GroupLiteral | null; instrument?: string }
  comment_count: number
  case_count: number
  /** O que falta fazer (servidor: domain/treatment.py); null = nada a tratar. */
  treatment?: Treatment | null
}

export type Treatment = 'por_tratar' | 'em_tratamento' | 'aguarda_ronda' | 'tratada'

export type Outcome = 'aceitavel' | 'falha' | 'pendente_eta' | 'nao_avaliavel' | 'avaliacao_tecnica'

export interface Scheme { id: number; code: string; name: string; provider: string; rounds: number; results: number }

/** Índice da pesquisa de analitos do cabeçalho (22/12/2026). */
export interface SearchAnalyte {
  code: number; name: string; sigla: string | null
  /** Nomes usados pelos organizadores («Leucocytes», «S-Chol»). */
  nomes_organizador: string[]; programas: string[]
  ultima: { programa: string; ronda: string; decisao: Outcome } | null
}
export interface SearchIndex {
  com_resultados: SearchAnalyte[]
  /** Inscritos num programa do catálogo, sem resultados importados. */
  sem_resultados: { code: string; name: string; programas: string[] }[]
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    credentials: 'same-origin',
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (res.status === 204) return undefined as T
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const detail = typeof data?.detail === 'string' ? data.detail : `Erro ${res.status}`
    throw new ApiError(res.status, detail)
  }
  return data as T
}

export const api = {
  me: () => call<Me>('GET', '/api/utilizador'),
  login: (username: string, password: string) => call<Me>('POST', '/api/sessao', { username, password }),
  logout: () => call<void>('DELETE', '/api/sessao'),
  schemes: () => call<Scheme[]>('GET', '/api/programas'),
  /** Resultados de um analito em todos os programas (menu Analito). */
  analyteResults: (analito: number) => call<ResultRow[]>('GET', `/api/resultados?analito=${analito}`),
  searchIndex: () => call<SearchIndex>('GET', '/api/pesquisa-analitos'),
  results: (programa?: string) =>
    call<ResultRow[]>('GET', '/api/resultados' + (programa ? `?programa=${encodeURIComponent(programa)}` : '')),
}

// ---- Detalhe, registos e casos -------------------------------------------------------------
/** Uma entrada da cronologia: comentário, nota de caso, decisão final ou alteração do caso. */
export interface TimelineEvent {
  tipo: 'comentario' | 'nota' | 'decisao_final' | 'caso'
  id: number; texto: string; autor: string; em: string
  data_facto?: string | null
  editado_por?: string | null; editado_em?: string | null
  /** Versões anteriores, da original para a mais recente. */
  versoes?: { texto: string; autor: string; em: string; data_facto: string | null }[]
  editavel?: boolean
  result_key_id?: number; caso_id?: number
  /** Só nos comentários de outro resultado tratado no mesmo caso (ex.: «25/6 S002 CRL-511»). */
  resultado?: string
}
/** Desempenho do mesmo analito numa ronda posterior à falha. */
export interface NextRound { programa: string; ronda: string; resultados: number; aceitaveis: number; falhas: number }
/** Resultado da lista de tratamento, com os comentários vigentes. */
export interface WorkResult extends ResultRow { comentarios: TimelineEvent[]; decisao_final_justificacao: string | null }
export interface WorkCase extends CaseSummary {
  opened_by: string; result_key_ids: number[]; accoes: Action[]; pendentes_fecho: string[]
  rondas_seguintes: NextRound[]; estado: Treatment
}
export interface WorkList { resultados: WorkResult[]; casos: WorkCase[] }
export interface CaseSummary {
  id: number; status: string; category: string | null; subcategory: string | null; opened_at: string
  opened_by?: string; description?: string | null; scheme_code?: string | null; round_label?: string | null
  root_cause?: string | null; patient_impact?: string | null; owner?: string | null
  closed_at?: string | null; closed_by?: string | null; result_key_ids?: number[] | null; n_accoes?: number
}
export interface Action { id: number; kind: string; description: string; owner: string; due_date: string | null; done_at: string | null; effective: boolean | null }
export interface CaseDetail extends CaseSummary {
  resultados: ResultRow[]; accoes: Action[]
  /** O que falta para poder fechar (vazio = pode fechar). */
  pendentes_fecho?: string[]
  cronologia?: TimelineEvent[]
  rondas_seguintes?: NextRound[]
}
/** Hipótese de causa sugerida por regra (servidor: services/hypotheses.py). */
export interface Hypothesis { regra: number; tipo: string; titulo: string; hipotese: string; evidencia: string[] }
export interface TargetMeta {
  target_type: string | null; target_assignment: string | null; target_u: Decimal | null; target_u_basis: string | null
  target_traceability: string | null; commutability: string | null; target_u_negligible: boolean | null
  comparison_group: string | null; n_participants: number | null
}
export interface SourceDoc { document_id: number; nome: string; sha256: string; pagina: number | null; estado: 'disponivel' | 'em_falta' | 'alterado' }
export interface ResultDetail extends ResultRow {
  cronologia?: TimelineEvent[]; casos: CaseSummary[]; alvo: TargetMeta
  /** PDF de onde foi extraído o valor vigente. */
  origem?: SourceDoc
  decisoes_finais?: FinalDecision[]
  decisoes: { id: number; version_no: number; outcome: Outcome; justification: string; eta_pct: Decimal | null; is_current: boolean; created_at: string; created_by: string; criteria_file: string; eta_file: string }[]
}
export interface FinalDecision { id: number; decision_id: number; final_outcome: 'aceitavel' | 'falha' | 'nao_avaliavel'; justification: string; reviewer: string; created_at: string; decisao_vigente: boolean }
export interface RoundEvent { id: number; scheme_code: string; round_label: string; kind: string; effect: string; analyte_codes: number[] | null; text: string; author: string; created_at: string }

export const records = {
  result: (id: number) => call<ResultDetail>('GET', `/api/resultados/${id}`),
  comment: (id: number, body: { text: string; event_date?: string; supersedes_id?: number }) =>
    call<{ id: number }>('POST', `/api/resultados/${id}/comentarios`, body),
  /** Lista única de tratamento (todos os programas) ou, com analito, o histórico desse analito. */
  work: (analito?: number) => call<WorkList>('GET', '/api/tratamento' + (analito === undefined ? '' : `?analito=${analito}`)),
  case: (id: number) => call<CaseDetail>('GET', `/api/casos/${id}`),
  openCase: (body: { description: string; result_key_ids?: number[]; scheme_code?: string; round_label?: string; category?: string; subcategory?: string; root_cause?: string; patient_impact?: string }) =>
    call<{ id: number }>('POST', '/api/casos', body),
  updateCase: (id: number, body: Record<string, string | null | undefined>) => call<{ id: number }>('PATCH', `/api/casos/${id}`, body),
  addAction: (id: number, body: { kind: string; description: string; owner: string; due_date?: string; done?: boolean }) =>
    call<{ id: number }>('POST', `/api/casos/${id}/accoes`, body),
  doneAction: (id: number, effective: boolean | null) => call<{ id: number }>('POST', `/api/accoes/${id}/concluir`, { effective }),
  verifyAction: (id: number, effective: boolean) => call<{ id: number }>('POST', `/api/accoes/${id}/eficacia`, { effective }),
  addNote: (id: number, body: { text: string; event_date?: string; supersedes_id?: number }) => call<{ id: number }>('POST', `/api/casos/${id}/notas`, body),
  hypotheses: (resultKeyId: number) => call<Hypothesis[]>('GET', `/api/resultados/${resultKeyId}/hipoteses`),
  finalDecision: (resultKeyId: number, outcome: string, justification: string) =>
    call<{ id: number }>('POST', `/api/resultados/${resultKeyId}/decisao-final`, { outcome, justification }),
  closeCase: (id: number) => call<{ id: number }>('POST', `/api/casos/${id}/fechar`),
  roundEvents: (programa?: string) =>
    call<RoundEvent[]>('GET', '/api/ocorrencias' + (programa ? `?programa=${encodeURIComponent(programa)}` : '')),
  addRoundEvent: (body: { scheme_code: string; round_label: string; kind: string; effect: string; text: string; analyte_codes?: number[] }) =>
    call<{ id: number }>('POST', '/api/ocorrencias', body),
}

// ---- Relatório mensal ------------------------------------------------------------------------
export interface MonthlyRow {
  period: string; scheme_code: string; reference_year: number; rounds: string[]; total: number
  educativos: number; nao_submetidas: number; excluidas_ocorrencia: number; por_avaliar: number; nao_avaliaveis: number
  pendentes_avaliacao_tecnica?: number
  denominador: number; conformes: number; falha_metodo: number
  fora_criterio_administrativa: number; fora_criterio_externa: number; fora_criterio_indeterminada: number
  fora_criterio_por_classificar: number; falhas_administrativas_sem_resultado: number
  pct_conformes: Decimal | null; pct_sem_falha_metodo: Decimal | null
}
export type UnassessedPolicy = 'fora' | 'nao_conforme' | 'conforme'

/** ``ano`` = ano do tratamento; ``anoRef`` = ano de referência dos ensaios. */
export function reportQuery(ano: number | null, politica: UnassessedPolicy, anoRef: number | null = null): string {
  const q = new URLSearchParams({ nao_avaliaveis: politica })
  if (ano !== null) q.set('ano', String(ano))
  if (anoRef !== null) q.set('ano_referencia', String(anoRef))
  return q.toString()
}

export const reports = {
  monthly: (ano: number | null, politica: UnassessedPolicy, anoRef: number | null = null) =>
    call<MonthlyRow[]>('GET', `/api/relatorio?${reportQuery(ano, politica, anoRef)}`),
  xlsxUrl: (ano: number | null, politica: UnassessedPolicy, anoRef: number | null = null) =>
    `/api/relatorio.xlsx?${reportQuery(ano, politica, anoRef)}`,
}

// Relatório por período / comprovativo por analito (primeira página normalizada).
export interface PeriodQuery { desde: string; ate: string; programas: string[]; analitos: number[]; responsavel: string
  equipamentos: string[]; comentarios: number[]; finalidade: string; destinatario: string }
export interface PeriodSummary {
  area: string; responsavel: string; elaborado_em: string; desde: string; ate: string
  programas: string[]; analitos_filtro: string[]
  resultados_avaliados: number; analitos_avaliados: number; aceitaveis: number; falhas: number; falhas_nao_imputaveis: number
  avaliacao_tecnica: number; analitos_com_falha: number; pct_falhas: Decimal | null
  falhas_por_causa: { analiticas: number; administrativas: number; externas: number; indeterminadas: number; por_classificar: number }
  falhas_administrativas_sem_resultado: number
  nao_avaliaveis: number; por_avaliar: number; educativos: number; nao_submetidos: number; excluidos_ocorrencia: number
  ensaios_sem_data_tratamento: string[]; versao: string
}
export interface PeriodFailure {
  result_key_id: number; analito: string; programa: string; ronda: string; amostra: string; equipamento: string | null
  causa: string; subcategoria: string | null; imputavel_metodo: boolean; caso_id: number | null; estado_caso: string
  tratamento: [string, string][]; comentarios_disponiveis: { id: number; texto: string; incluido: boolean }[]
}
export interface EquipmentOption { nome: string; modelo: string | null; programas: string[] }
export interface PeriodReport {
  titulo: string; nota: string; primeira_pagina: [string, string][]; resumo: PeriodSummary
  destaque: [string, string][]; indicadores: { titulo: string; itens: [string, string][]; alerta: boolean }[]
  falhas: PeriodFailure[]
  resultados: { result_key_id: number; analito: string; programa: string; ronda: string; amostra: string; equipamento: string | null; decisao: string }[]
  documentos: { id: number; programa: string; nome: string; sha256: string }[]
}
export interface AnalyteOption { code: number; name: string; programas: string[] }

export function periodQuery(q: PeriodQuery): string {
  const p = new URLSearchParams({ desde: q.desde, ate: q.ate })
  q.programas.forEach(c => p.append('programa', c))
  q.analitos.forEach(c => p.append('analito', String(c)))
  q.equipamentos.forEach(e => p.append('equipamento', e))
  q.comentarios.forEach(c => p.append('comentario', String(c)))
  if (q.finalidade) p.set('finalidade', q.finalidade)
  if (q.destinatario.trim()) p.set('destinatario', q.destinatario.trim())
  if (q.responsavel.trim()) p.set('responsavel', q.responsavel.trim())
  return p.toString()
}

export const periodReports = {
  get: (q: PeriodQuery) => call<PeriodReport>('GET', `/api/relatorio-periodo?${periodQuery(q)}`),
  pdfUrl: (q: PeriodQuery) => `/api/relatorio-periodo.pdf?${periodQuery(q)}`,
  xlsxUrl: (q: PeriodQuery) => `/api/relatorio-periodo.xlsx?${periodQuery(q)}`,
  analytes: () => call<AnalyteOption[]>('GET', '/api/analitos-com-resultados'),
  equipment: () => call<EquipmentOption[]>('GET', '/api/equipamentos-com-resultados'),
}

// ---- Relatório mensal (desenho aprovado a 20/12/2026) -----------------------------------------
export interface MonthOption { ano: number; mes: number; ensaios: number; nome: string }
export interface GroupStats {
  grupo: string | null; n: string | null; media: string | null; sd: string | null; sd_literal: string | null
  cv_pct: string | null; bias_pct: string | null; sdi: string | null
}
export interface MonthCase {
  id: number; estado: string; estado_codigo: string; causa: string | null; subcategoria: string | null
  causa_raiz: string | null; impacto_doentes: string | null
}
export interface MonthRow {
  result_key_id: number; subarea: string; programa: string; ronda: string; amostra: string
  codigo_edeia: number; analito: string; equipamento: string | null; operador: string | null
  resultado: string | null; qualitativo: string | null; unidade: string | null
  alvo_organizador: string | null; bias_pct: string | null; eta_pct: string | null; sdi: string | null
  frente_a: string | null; decisao: string; contagem: string; justificacao: string | null
  falha_criterio: boolean; falha_metodo: boolean; no_denominador: boolean
  peer?: GroupStats; todos?: GroupStats; caracteristicas: string | null
  comentarios: { texto: string; autor: string; em: string }[]; caso: MonthCase | null
  decisao_final?: { justificacao: string; por: string; em: string } | null
}
export interface MonthFailure {
  result_key_id: number; subarea: string; programa: string; ronda: string; data_tratamento: string
  analito: string; codigo_edeia: number; amostra: string; equipamento: string | null
  resultado: string | null; operador: string | null; qualitativo: string | null; unidade: string | null
  bias_pct: string | null; eta_pct: string | null; sdi: string | null; frente_a: string | null
  imputavel_metodo: boolean; causa: string; subcategoria: string | null; justificacao_accao: string
  comentarios: string[]; caso_id: number | null; estado_caso: string
}
export interface InterInstrument {
  analito: string; codigo_edeia: number; amostra: string; unidade: string | null
  valores: Record<string, string>; media: string; amplitude_pct: string
  eta_pct: string | null; limite_pct: string | null; cumpre: boolean | null
}
export interface MonthEnsaio {
  subarea: string; organizador: string; programa: string; programa_nome: string; ronda: string
  data_tratamento: string; resultados_total: number; avaliados: number; analitos: number
  falhas: number; pct_falhas: string | null; falhas_nao_imputaveis: number; pendentes: number
  nao_avaliaveis: number; fora_outros: number; criterios: string[]; tabelas_eta: string[]
  tabelas_criterios: string[]; documentos: [string, string][]
  ocorrencias: { tipo: string; efeito: string; texto: string; autor: string; em: string }[]
  amostras: { amostra: string; caracteristicas: string | null }[]
  resultados: MonthRow[]; comparacao_equipamentos: InterInstrument[]; falhas_lista: MonthFailure[]
}
export interface PendingBrief {
  result_key_id: number; subarea: string; programa: string; ronda: string; data_tratamento: string
  analito: string; amostra: string; equipamento: string | null; decisao: string
}
export interface MonthReport {
  versao: string; titulo: string; ano: number; mes: number; mes_nome: string; desde: string; ate: string
  area: string; validado_por: string; elaborado_em: string
  resumo: PeriodSummary & { ensaios_tratados: number }
  indicadores: [string, string][]; nota: string
  ensaios: MonthEnsaio[]; falhas: MonthFailure[]; falhas_sem_caso: number
  pendentes_anteriores: {
    avaliacao_tecnica: PendingBrief[]; falhas_sem_caso: PendingBrief[]
    casos_abertos: { caso_id: number; estado: string; causa: string; aberto_em: string; responsavel: string | null; programas: string[]; analitos: string[]; resultados: number }[]
  }
  amostras_sem_caracteristicas: string[]; avisos: string[]
}
export interface SampleInfo { amostra: string; caracteristicas: string; origem: string; origem_ref: string | null; autor: string; registado_em: string }

const monthQ = (ano: number, mes: number) => `ano=${ano}&mes=${mes}`
export const monthReports = {
  months: () => call<MonthOption[]>('GET', '/api/relatorio-mensal/meses'),
  get: (ano: number, mes: number) => call<MonthReport>('GET', `/api/relatorio-mensal?${monthQ(ano, mes)}`),
  pdfUrl: (ano: number, mes: number) => `/api/relatorio-mensal.pdf?${monthQ(ano, mes)}`,
  xlsxUrl: (ano: number, mes: number) => `/api/relatorio-mensal.xlsx?${monthQ(ano, mes)}`,
  setSample: (programa: string, ronda: string, amostra: string, caracteristicas: string) =>
    call<{ id: number | null; alterado: boolean }>('POST', '/api/amostras/caracteristicas', { programa, ronda, amostra, caracteristicas }),
}

// ---- Desempenho / Pareto (ponto 4, 19/12/2026) ------------------------------------------------
export type PerfDimension = 'analito' | 'equipamento' | 'analito_equipamento'
export interface PerfYear { ano: number; n: number; falhas: number; taxa_pct: string | null }
export interface PerfGroup {
  chave: string; analito: string | null; codigo_edeia: number | null; equipamento: string | null; programas: string[]
  n: number; falhas: number; taxa_pct: string | null; ic95_pct: [string, string] | null; acumulado_pct: string | null
  nao_imputaveis: number; pendentes: number; nao_avaliaveis: number
  bias_eta_mediana: string | null; bias_eta_max: string | null; n_bias_eta: number; acima_eta: number
  por_ano: PerfYear[]; resultados_falha: number[]
}
export interface Performance {
  versao: string; dimensao: PerfDimension; desde: string; ate: string; programas: string[]; anos: number[]
  total: { n: number; falhas: number; taxa_pct: string | null; ic95_pct: [string, string] | null; grupos: number; grupos_com_falha: number; por_ano: PerfYear[] }
  grupos: PerfGroup[]; ensaios_sem_data_tratamento: string[]
}
export interface PerfQuery { desde: string; ate: string; dimensao: PerfDimension; programas: string[] }
function perfQuery(q: PerfQuery): string {
  const p = new URLSearchParams({ desde: q.desde, ate: q.ate, dimensao: q.dimensao })
  q.programas.forEach(c => p.append('programa', c))
  return p.toString()
}
export const performanceApi = {
  get: (q: PerfQuery) => call<Performance>('GET', `/api/desempenho?${perfQuery(q)}`),
  xlsxUrl: (q: PerfQuery) => `/api/desempenho.xlsx?${perfQuery(q)}`,
}

// ---- Mapas de calor do Pareto (22/12/2026) ------------------------------------------------------
export interface HeatFailure {
  result_key_id: number; analito: string; programa: string; ronda: string; amostra: string; equipamento: string
  bias_pct: string | null; eta_pct: string | null; sdi: string | null; causa: string | null
}
/** null = SEM DADOS (diferente de 0 falhas); n = 0 → só pendentes, não avaliáveis ou excluídos. */
export type HeatCell = null | {
  n: number; falhas: number; taxa_pct: string | null; ic95_pct: [string, string] | null
  pendentes: number; nao_avaliaveis: number; outros_fora: number; nao_imputaveis: number
  bias_eta_mediana: string | null; bias_eta_max: string | null; amostras_repetidas: boolean; resultados_falha: HeatFailure[]
}
export interface HeatAnalyte { codigo_edeia: number; analito: string; programas: string[]; total: HeatCell; celulas: HeatCell[] }
export interface HeatArea { subarea: string; total: HeatCell; celulas: HeatCell[]; analitos: HeatAnalyte[] }
export interface GlobalHeat {
  versao: string; desde: string; ate: string; programas: string[]; colunas: string[]; total: HeatCell
  analitos_avaliados: number; analitos_com_falha: number; subareas: HeatArea[]; ensaios_sem_data_tratamento: string[]
}
export interface AnnualLine { codigo_edeia: number; analito: string; programa: string; distinguir: boolean; unidades: string[]; total: HeatCell; celulas: HeatCell[] }
export interface AnnualHeat {
  versao: string; ensaios: { codigo: string; programas: string[] }[]; ensaio: string | null
  anos: { ano: number; rondas: string[] }[]; linhas: AnnualLine[]; ensaios_sem_data_tratamento: string[]
}
export const heatApi = {
  global: (q: { desde: string; ate: string; programas: string[] }) => {
    const p = new URLSearchParams({ desde: q.desde, ate: q.ate })
    q.programas.forEach(c => p.append('programa', c))
    return call<GlobalHeat>('GET', `/api/mapa-calor/global?${p}`)
  },
  annual: (ensaio: string | null) => call<AnnualHeat>('GET', `/api/mapa-calor/anual${ensaio ? `?ensaio=${encodeURIComponent(ensaio)}` : ''}`),
}

// ---- Sigma AEQ por falhas do método (especificação de 18/12/2026) -------------------------------
export interface SigmaValue {
  failures: number; opportunities: number; shift: number
  status: 'no_data' | 'zero_failures' | 'all_failures' | 'estimated'
  p: number | null; percent: number | null; dpmo: number | null; z: number | null; sigma: number | null
  ci_method: string | null; ci_p: [number, number] | null; ci_sigma: [number | null, number | null] | null; ci_omitted_reason: string | null
}
export interface SigmaGroup { subarea: string; programas: string[]; T: number; N: number; F: number; pendentes: number; excluidas: number; n_analitos: number; sigma: SigmaValue }
export interface SigmaMonth { mes: string; T: number; N: number; F: number; pendentes: number; sigma: SigmaValue }
export interface SigmaResponse { result_key_id: number; programa: string; ronda: string; data_tratamento: string; amostra: string; codigo_edeia: number; analito: string; equipamento: string; subarea: string; decisao: string; causa: string | null; classe: 'n_sem_falha' | 'n_falha' | 'pendente' | 'excluida' | 'fora_t'; motivo: string; documento: string }
/** Limite máximo de falhas do Plano de AEQ (config/sigma/limite_plano.json; Sigma calculado no servidor). */
export interface SigmaPlanLimit { pct_falhas_max: number; sigma_min: number; rotulo: string; fonte: string }
export interface SigmaReport {
  versao: string; escala: string; calculado_em: string; desde: string; ate: string; ambito: string; pressupostos: string; programas: string[]
  resumo: { T: number; N: number; F: number; pendentes: number; excluidas: number; falhas_nao_imputaveis: number; cobertura_pct: number | null; fora_de_n_por_motivo: Record<string, number>; estado: string; n_analitos: number; sigma: SigmaValue }
  reconciliacao: { relatorio_avaliados: number; relatorio_falhas: number; relatorio_pct: string | null; falhas_por_classificar: number; falhas_indeterminadas: number; identidade_ok: boolean }
  limite_plano: SigmaPlanLimit | null
  grupos: SigmaGroup[]; serie_mensal: SigmaMonth[]; respostas: SigmaResponse[]; ensaios_sem_data_tratamento: string[]; resumo_texto: string[]
}
export interface SigmaQuery { desde: string; ate: string; programas: string[] }
function sigmaQuery(q: SigmaQuery): string {
  const p = new URLSearchParams({ desde: q.desde, ate: q.ate })
  q.programas.forEach(c => p.append('programa', c))
  return p.toString()
}
export const sigmaApi = {
  get: (q: SigmaQuery) => call<SigmaReport>('GET', `/api/sigma?${sigmaQuery(q)}`),
  csvUrl: (q: SigmaQuery) => `/api/sigma.csv?${sigmaQuery(q)}`,
  xlsxUrl: (q: SigmaQuery) => `/api/sigma.xlsx?${sigmaQuery(q)}`,
}

export interface TreatmentDate { scheme_code: string; round_label: string; results: number; treated_on: string | null; reference_year: number | null; set_by: string | null; note: string | null; changes: number }
export const treatments = {
  list: () => call<TreatmentDate[]>('GET', '/api/datas-tratamento'),
  set: (body: { scheme_code: string; round_label: string; treated_on: string; reference_year?: number; note?: string }) =>
    call<{ estado: string }>('POST', '/api/datas-tratamento', body),
}

// ---- Equipamentos ------------------------------------------------------------------------------
export interface PlanItem { activity: 'manutencao' | 'calibracao'; frequency: string; times: number; executor: string; text?: string; source_text?: string }
export interface Equipment {
  id: number; internal_number: string; designation: string | null; location_note: string | null
  lcin_code: string | null; brand: string | null; model: string; asset_number: string | null
  serial_number: string | null; notes: string | null; aeq_relevant: boolean; active: boolean
  updated_at: string; area: string | null; line_name: string | null; robotics: boolean | null
  service_start: string | null; service_end: string | null; obsolete: boolean
  source: 'csv' | 'plano' | 'manual'; same_number?: number; result_count: number; plan?: PlanItem[]
}
export interface EquipmentDetail extends Equipment {
  created_at: string; plano: PlanItem[]
  historico: { field: string; old_value: string | null; new_value: string | null; changed_at: string; changed_by: string | null; reason: string | null; file_name: string | null }[]
  mesmo_numero: { id: number; model: string; serial_number: string | null; service_start: string | null; service_end: string | null; active: boolean }[]
}
export type EquipmentState = 'em_servico' | 'fora_de_servico' | 'todos'
export type EquipmentFields = Partial<Pick<Equipment,
  'internal_number' | 'designation' | 'area' | 'line_name' | 'brand' | 'model' | 'serial_number' |
  'asset_number' | 'lcin_code' | 'location_note' | 'notes' | 'robotics' | 'service_start' |
  'service_end' | 'obsolete' | 'aeq_relevant'>>

export const equipment = {
  list: (estado: EquipmentState) => call<Equipment[]>('GET', `/api/equipamentos?estado=${estado}`),
  get: (id: number) => call<EquipmentDetail>('GET', `/api/equipamentos/${id}`),
  create: (fields: EquipmentFields, reason: string) => call<{ id: number }>('POST', '/api/equipamentos', { ...fields, reason }),
  update: (id: number, fields: EquipmentFields, reason: string) => call<{ id: number }>('PATCH', `/api/equipamentos/${id}`, { ...fields, reason }),
  endService: (id: number, service_end: string, reason: string) => call<{ id: number }>('POST', `/api/equipamentos/${id}/fim-servico`, { service_end, reason }),
  setActive: (id: number, active: boolean, reason: string) => call<{ id: number }>('POST', `/api/equipamentos/${id}/estado`, { active, reason }),
  remove: (id: number, reason: string) => call<{ id: number }>('POST', `/api/equipamentos/${id}/eliminar`, { reason }),
}

// ---- Catálogo AEQ (página «Programas AEQ») ---------------------------------------------------
export type EnrolmentStatus = 'inscrito' | 'a_confirmar' | 'nao_inscrito'
export interface Enrolment { year: number; status: EnrolmentStatus; rounds_planned: number | null; notes?: string | null; updated_at?: string }
export interface EqaProvider { id: number; code: string; name: string; country: string | null; website: string | null; active: boolean; schemes: number; distributed: number }
export interface EqaScheme {
  id: number; code: string | null; org_code: string | null; org_code_by_lab: boolean; distributor_code: string | null
  name: string; name_pt: string | null; name_short: string | null; language: string | null; group_name: string | null
  area: string | null; rounds_per_year: number | null; rounds_text: string | null
  accreditation: 'sim' | 'parcial' | 'nao' | null; results_per_set: number | null; eqa3: boolean | null; poct: boolean | null
  responsible: string | null; legend_mark: string | null; active: boolean; source: 'importacao' | 'carga' | 'manual'
  centre_inferred: boolean; provider_id: number; provider: string; provider_name: string
  distributor: string | null; distributor_name: string | null; centre: string | null; centre_role: 'gestor' | 'colaborador' | null
  enrolments?: Enrolment[]; rounds_imported?: number; results?: number; analytes?: number
}
export interface EqaSchemeDetail extends EqaScheme {
  samples_text: string | null; parameters_text: string | null; examinations_en: string | null; accreditation_text: string | null
  notes: string | null; website: string | null; source_text: string | null; centre_note: string | null
  created_at: string; updated_at: string; provider_country: string | null
  inscricoes: Enrolment[]
  analitos: { provider_name: string; analyte_code: number; analyte_name: string; results: number }[]
  rondas: { round_label: string; results: number }[]
  analitos_inscritos: {
    edeia_code: string; parameter: string; area: string | null; active: boolean; core_name: string | null
    core_sigla: string | null; in_core: boolean; profile_code: string | null; profile_name: string | null
  }[]
  mesmo_codigo: { id: number; org_code: string | null; name: string }[]
  historico: { field: string; old_value: string | null; new_value: string | null; changed_at: string; changed_by: string | null; reason: string | null; file_name: string | null }[]
}
export type SchemeFields = Partial<Pick<EqaSchemeDetail,
  'code' | 'org_code' | 'org_code_by_lab' | 'distributor_code' | 'name' | 'name_pt' | 'name_short' | 'group_name' | 'area'
  | 'rounds_per_year' | 'accreditation' | 'results_per_set' | 'eqa3' | 'poct' | 'responsible' | 'legend_mark' | 'notes' | 'website'>>

export const catalog = {
  providers: () => call<EqaProvider[]>('GET', '/api/catalogo/organizadores'),
  schemes: () => call<EqaScheme[]>('GET', '/api/catalogo/programas'),
  scheme: (id: number) => call<EqaSchemeDetail>('GET', `/api/catalogo/programas/${id}`),
  create: (provider_id: number, fields: SchemeFields, reason: string) =>
    call<{ id: number }>('POST', '/api/catalogo/programas', { provider_id, ...fields, reason }),
  update: (id: number, fields: SchemeFields, reason: string) =>
    call<{ id: number }>('PATCH', `/api/catalogo/programas/${id}`, { ...fields, reason }),
  setActive: (id: number, active: boolean, reason: string) =>
    call<{ id: number }>('POST', `/api/catalogo/programas/${id}/estado`, { active, reason }),
  enrol: (id: number, year: number, status: EnrolmentStatus, rounds_planned: number | null, notes: string | null, reason: string) =>
    call<{ id: number }>('PUT', `/api/catalogo/programas/${id}/inscricoes/${year}`, { status, rounds_planned, notes, reason }),
}

// ---- Cobertura de critérios ------------------------------------------------------------------
export type CoverageState = 'pronto' | 'falta_eta' | 'motor_por_implementar' | 'sem_criterio' | 'sem_codigo'
export interface CoverageRow {
  scheme_id: number; provider: string; org_code: string | null; internal_code: string | null; scheme_name: string
  edeia_code: string; parameter: string; criterion_kind: string; criterion_text: string | null; criterion_note: string | null
  eta_pct: Decimal | null; eta_note: string | null; state: CoverageState
}
export interface Coverage {
  tabela_criterios: string; tabela_criterios_sha256: string; tabela_eta: string; tabela_eta_sha256: string
  contagens: Record<CoverageState, number>; analitos: CoverageRow[]
}
export const coverageApi = {
  get: () => call<Coverage>('GET', '/api/catalogo/cobertura'),
  xlsxUrl: '/api/catalogo/cobertura.xlsx',
}
