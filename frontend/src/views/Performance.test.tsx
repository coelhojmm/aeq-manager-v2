import { render, screen } from '@testing-library/react'
import { vi } from 'vitest'
import { Performance } from './Performance'

const group = (over: Record<string, unknown>) => ({
  chave: 'x', analito: 'Leucócitos', codigo_edeia: 4, equipamento: null, programas: ['L77'], n: 24, falhas: 6, taxa_pct: '25.0',
  ic95_pct: ['12.0', '44.9'], acumulado_pct: '85.7', nao_imputaveis: 0, pendentes: 0, nao_avaliaveis: 0,
  bias_eta_mediana: '0.26', bias_eta_max: '5.36', n_bias_eta: 24, acima_eta: 8, por_ano: [{ ano: 2025, n: 24, falhas: 6, taxa_pct: '25.0' }], resultados_falha: [1],
  ...over,
})
const perf = {
  versao: 'desempenho/1', dimensao: 'analito', desde: '2025-01-01', ate: '2025-12-31', programas: [], anos: [2025],
  total: { n: 34, falhas: 7, taxa_pct: '20.6', ic95_pct: ['10.4', '36.8'], grupos: 2, grupos_com_falha: 2, por_ano: [] },
  grupos: [group({}), group({ chave: 'y', analito: 'Troponina T', codigo_edeia: 2662, n: 10, falhas: 1, taxa_pct: '10.0', ic95_pct: ['1.8', '40.4'], acumulado_pct: '100.0' })],
  ensaios_sem_data_tratamento: ['L2 25/4'],
}

afterEach(() => vi.restoreAllMocks())

test('Pareto mostra taxa com N e IC, consumo do ETa e ensaios sem data', async () => {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
    const url = String(input)
    const body = url.startsWith('/api/desempenho') ? perf : []
    return new Response(JSON.stringify(body), { status: 200 })
  })
  render(<Performance />)
  expect(await screen.findByText('7/34 (20,6 %)')).toBeInTheDocument()
  expect(screen.getByRole('img', { name: /Pareto das falhas do método: Leucócitos 6 de 24/ })).toBeInTheDocument()
  expect(screen.getByRole('img', { name: /\|BIAS\|\/ETa por grupo/ })).toBeInTheDocument()
  const table = screen.getByRole('table', { name: 'Desempenho por grupo' })
  expect(table).toHaveTextContent('12,0–44,9 %')
  expect(table).toHaveTextContent('85,7')
  expect(screen.getByText(/Sem data de tratamento \(não entram\): L2 25\/4/)).toBeInTheDocument()
})
