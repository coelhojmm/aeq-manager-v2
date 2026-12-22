// Dados sintéticos para testes (nenhum dado real do laboratório).
import type { ResultRow } from './api'

export function row(over: Partial<ResultRow> = {}): ResultRow {
  return {
    result_key_id: 1, scheme_code: 'L2', scheme_name: 'Lipids', round_label: '25/1',
    sample_label: 'S001', analyte_code: 8, analyte_name: 'Colesterol total', status: 'submetida', operator: '=',
    value_numeric: '5.30', unit: 'mmol/L', target_numeric: '5.20', target_type: 'consenso_pares', outcome: 'aceitavel',
    justification: '|BIAS| ≤ ETa', decision_group: 'peer', comparison_reason: 'peer n=25 ≥ 10',
    comparison_flags: [], group_n: 25, bias_pct: '1.9', bias_origin: 'publicado', sdi: '0.50',
    sdi_origin: 'publicado', eta_pct: '9.0', sdi_limit: '3.0',
    metrics_literal: { peer: { n: '25', x: '5.20' }, all: { n: '90', x: '5.25', cv: '2.0' } },
    comment_count: 0, case_count: 0, ...over,
  }
}
