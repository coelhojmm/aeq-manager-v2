import { fireEvent, render, screen, within } from '@testing-library/react'
import { vi } from 'vitest'
import type { Coverage as Cov, CoverageRow } from '../api'
import { Coverage } from './Coverage'

// Dados fictícios.
function row(p: Partial<CoverageRow>): CoverageRow {
  return {
    scheme_id: 1, provider: 'Org', org_code: '100', internal_code: 'X1', scheme_name: 'Programa X',
    edeia_code: '1', parameter: 'Analito A', criterion_kind: 'bias_sdi', criterion_text: null, criterion_note: null,
    eta_pct: '8.5', eta_note: null, state: 'pronto', ...p,
  }
}
const COV: Cov = {
  tabela_criterios: 'c.csv', tabela_criterios_sha256: 'x', tabela_eta: 'e.csv', tabela_eta_sha256: 'y',
  contagens: { pronto: 1, falta_eta: 1, motor_por_implementar: 0, sem_criterio: 1, sem_codigo: 0 },
  analitos: [
    row({}),
    row({ edeia_code: '2', parameter: 'Analito B', eta_pct: null, state: 'falta_eta' }),
    row({ scheme_id: 2, internal_code: 'Y2', scheme_name: 'Programa Y', edeia_code: '3', parameter: 'Analito C', state: 'sem_criterio' }),
  ],
}
afterEach(() => vi.restoreAllMocks())

test('mostra contagens e filtra os analitos por estado', async () => {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response(JSON.stringify(COV), { status: 200 }))
  render(<Coverage />)
  await screen.findByText(/3 analitos inscritos/)
  const list = screen.getByRole('region', { name: 'Analitos' })
  expect(within(list).getByText('Analito A')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: /Falta ETa/ }))
  expect(within(list).queryByText('Analito A')).toBeNull()
  expect(within(list).getByText('Analito B')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: /Exportar Excel/ })).toHaveAttribute('href', '/api/catalogo/cobertura.xlsx')
})
