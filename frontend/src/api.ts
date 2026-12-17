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
