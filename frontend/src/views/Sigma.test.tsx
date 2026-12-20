import { render, screen } from '@testing-library/react'
import { vi } from 'vitest'
import { sigmaOf } from '../charts/sigmaMath'
import { Sigma } from './Sigma'

const sv = (o: Record<string, unknown>) => ({ failures: 0, opportunities: 0, shift: 1.5, status: 'no_data', p: null, percent: null, dpmo: null, z: null, sigma: null, ci_method: null, ci_p: null, ci_sigma: null, ci_omitted_reason: null, ...o })
const rep = {
  versao: 'sigma-aeq/1', escala: 'curto prazo (+1.5)', calculado_em: '2026-12-19T02:00:00+00:00', desde: '2025-01-01', ate: '2025-12-31', ambito: 'global e por subárea', pressupostos: 'IC de Wilson 95 %: pressupõe respostas independentes.', programas: [],
  resumo: { T: 104, N: 100, F: 2, pendentes: 2, excluidas: 2, falhas_nao_imputaveis: 0, cobertura_pct: 96.15, fora_de_n_por_motivo: { 'falha com causa por classificar': 2, 'não avaliável': 2 }, estado: 'provisório', n_analitos: 1,
    sigma: sv({ failures: 2, opportunities: 100, status: 'estimated', p: 0.02, percent: 2, dpmo: 20000, z: 2.0537, sigma: 3.5537, ci_method: 'wilson_95_two_sided', ci_p: [0.0055, 0.07], ci_sigma: [2.98, 4.04] }) },
  limite_plano: { pct_falhas_max: 4, sigma_min: 3.2507, rotulo: 'Limite do Plano AEQ', fonte: 'Plano de AEQ do laboratório' },
  reconciliacao: { relatorio_avaliados: 102, relatorio_falhas: 4, relatorio_pct: '3.9', falhas_por_classificar: 2, falhas_indeterminadas: 0, identidade_ok: true },
  grupos: [
    { subarea: 'Hematologia', programas: ['L77'], T: 24, N: 22, F: 2, pendentes: 2, excluidas: 0, n_analitos: 10, sigma: sv({ failures: 2, opportunities: 22, status: 'estimated', percent: 9.09, dpmo: 90909, sigma: 2.84, ci_p: [0.025, 0.28], ci_sigma: [2.08, 3.46] }) },
    { subarea: 'Química', programas: ['L2'], T: 12, N: 12, F: 0, pendentes: 0, excluidas: 0, n_analitos: 9, sigma: sv({ opportunities: 12, status: 'zero_failures', percent: 0, dpmo: 0, ci_p: [0, 0.2425], ci_sigma: [2.2, null] }) },
  ],
  serie_mensal: [{ mes: '2025-01', T: 0, N: 0, F: 0, pendentes: 0, sigma: sv({}) }, { mes: '2025-02', T: 34, N: 34, F: 0, pendentes: 0, sigma: sv({ opportunities: 34, status: 'zero_failures', percent: 0 }) }],
  respostas: [
    { result_key_id: 1, programa: 'L77', ronda: '25/3', data_tratamento: '2025-04-15', amostra: 'S001', codigo_edeia: 368, analito: 'Leucócitos', equipamento: 'CRL-511', subarea: 'Hematologia', decisao: 'Falha', causa: 'analítica/metodológica', classe: 'n_falha', motivo: 'falha do método', documento: 'a.pdf' },
    { result_key_id: 2, programa: 'L77', ronda: '25/3', data_tratamento: '2025-04-15', amostra: 'S002', codigo_edeia: 368, analito: 'Leucócitos', equipamento: 'CRL-511', subarea: 'Hematologia', decisao: 'Aceitável', causa: null, classe: 'n_sem_falha', motivo: 'avaliada sem falha', documento: 'a.pdf' },
  ],
  ensaios_sem_data_tratamento: [], resumo_texto: [],
}
afterEach(() => vi.restoreAllMocks())

test('sigmaOf reproduz a tabela de conferência', () => {
  expect(sigmaOf(0.01)).toBeCloseTo(3.83, 2)
  expect(sigmaOf(0.025)).toBeCloseTo(3.45996, 4)
  expect(sigmaOf(3.4e-6)).toBeCloseTo(6.0, 2)
})

test('resumo da secção 8, Sigma global e por subárea com IC, e «Só falhas» só filtra a lista', async () => {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
    const url = String(input)
    return new Response(JSON.stringify(url.startsWith('/api/sigma') ? rep : []), { status: 200 })
  })
  render(<Sigma />)
  expect(await screen.findByText('3,55 σ')).toBeInTheDocument()
  expect(screen.getByText('Provisório')).toBeInTheDocument()
  expect(screen.getByText(/2 falhas em 100 respostas avaliáveis · 2,00 %/)).toBeInTheDocument()
  expect(screen.getAllByText(/IC 95 % de Sigma 2,98 a 4,04/).length).toBeGreaterThan(0)
  expect(screen.getByRole('img', { name: /Taxa de falhas do método por mês: 2025-01 sem dados; 2025-02 0\/34/ })).toBeInTheDocument()
  expect(screen.getByRole('img', { name: /Sigma AEQ por subárea com IC 95 %: Global \(1 analitos\) 2\/100 3,55 σ; Hematologia \(10 analitos\) 2\/22 2,84 σ; Química \(9 analitos\) 0\/12 sem falhas em 12/ })).toBeInTheDocument()
  expect(screen.getAllByText(/pressupõe respostas independentes/).length).toBeGreaterThan(0)
  // limite do Plano de AEQ (20/12/2026): 4 % no gráfico da taxa, 3,25 σ no gráfico do Sigma
  expect(screen.getByRole('img', { name: /Taxa de falhas.*; Limite do Plano AEQ 4,0 %$/ })).toBeInTheDocument()
  expect(screen.getByRole('img', { name: /Sigma AEQ por subárea.*; Limite do Plano AEQ 3,25 σ$/ })).toBeInTheDocument()
  expect(screen.getByText('Limite do Plano AEQ · 4,0 %')).toBeInTheDocument()
  expect(screen.getByText('Limite do Plano AEQ · 3,25 σ')).toBeInTheDocument()
  expect(screen.queryByLabelText('Analito')).toBeNull() // sem Sigma por analito
  expect(screen.getByText(/2 falha\(s\) com causa por classificar ficam pendentes/)).toBeInTheDocument()
  // filtro por omissão «Só falhas»: a lista tem 1 resposta, o resumo continua 2/100
  expect(screen.getByText(/O filtro só restringe esta lista.*1 respostas/)).toBeInTheDocument()
})
