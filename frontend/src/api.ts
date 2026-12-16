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
  status: string
  operator: '=' | '<' | '≤' | '>' | '≥' | null
  value_numeric: Decimal | null
  unit: string | null
  target_numeric: Decimal | null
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
}

export type Outcome = 'aceitavel' | 'falha' | 'pendente_eta' | 'nao_avaliavel' | 'avaliacao_tecnica'

export interface Scheme { id: number; code: string; name: string; provider: string; rounds: number; results: number }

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
  results: (programa?: string) =>
    call<ResultRow[]>('GET', '/api/resultados' + (programa ? `?programa=${encodeURIComponent(programa)}` : '')),
}

// ---- Detalhe, registos e casos -------------------------------------------------------------
export interface Comment { id: number; text: string; author: string; created_at: string; supersedes_id: number | null; is_current: boolean }
export interface CaseSummary {
  id: number; status: string; category: string | null; subcategory: string | null; opened_at: string
  opened_by?: string; description?: string | null; scheme_code?: string | null; round_label?: string | null
  root_cause?: string | null; patient_impact?: string | null; owner?: string | null
  closed_at?: string | null; closed_by?: string | null; result_key_ids?: number[] | null
}
export interface Action { id: number; kind: string; description: string; owner: string; due_date: string | null; done_at: string | null; effective: boolean | null }
export interface CaseDetail extends CaseSummary {
  resultados: ResultRow[]; accoes: Action[]
  historico: { at: string; operation: string; snapshot: Record<string, unknown> }[]
}
export interface TargetMeta {
  target_type: string | null; target_assignment: string | null; target_u: Decimal | null; target_u_basis: string | null
  target_traceability: string | null; commutability: string | null; target_u_negligible: boolean | null
  comparison_group: string | null; n_participants: number | null
}
export interface ResultDetail extends ResultRow {
  comentarios: Comment[]; casos: CaseSummary[]; alvo: TargetMeta
  decisoes: { id: number; version_no: number; outcome: Outcome; justification: string; eta_pct: Decimal | null; is_current: boolean; created_at: string; created_by: string; criteria_file: string; eta_file: string }[]
}
export interface Pending { result_key_id: number; scheme_code: string; round_label: string; sample_label: string; analyte_code: number; outcome: Outcome; justification: string }
export interface RoundEvent { id: number; scheme_code: string; round_label: string; kind: string; effect: string; analyte_codes: number[] | null; text: string; author: string; created_at: string }

export const records = {
  result: (id: number) => call<ResultDetail>('GET', `/api/resultados/${id}`),
  comment: (id: number, text: string, supersedes_id?: number) =>
    call<{ id: number }>('POST', `/api/resultados/${id}/comentarios`, { text, supersedes_id }),
  pending: () => call<Pending[]>('GET', '/api/pendentes'),
  cases: () => call<CaseSummary[]>('GET', '/api/casos'),
  case: (id: number) => call<CaseDetail>('GET', `/api/casos/${id}`),
  openCase: (body: { description: string; result_key_ids?: number[]; scheme_code?: string; round_label?: string; category?: string; subcategory?: string }) =>
    call<{ id: number }>('POST', '/api/casos', body),
  updateCase: (id: number, body: Record<string, string | null | undefined>) => call<{ id: number }>('PATCH', `/api/casos/${id}`, body),
  addAction: (id: number, body: { kind: string; description: string; owner: string; due_date?: string }) =>
    call<{ id: number }>('POST', `/api/casos/${id}/accoes`, body),
  doneAction: (id: number, effective: boolean | null) => call<{ id: number }>('POST', `/api/accoes/${id}/concluir`, { effective }),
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

export interface TreatmentDate { scheme_code: string; round_label: string; results: number; treated_on: string | null; reference_year: number | null; set_by: string | null; note: string | null; changes: number }
export const treatments = {
  list: () => call<TreatmentDate[]>('GET', '/api/datas-tratamento'),
  set: (body: { scheme_code: string; round_label: string; treated_on: string; reference_year?: number; note?: string }) =>
    call<{ estado: string }>('POST', '/api/datas-tratamento', body),
}
