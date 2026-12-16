import { fireEvent, render, screen, within } from '@testing-library/react'
import { vi } from 'vitest'
import type { Equipment as Eq } from '../api'
import { Equipment } from './Equipment'

// Dois equipamentos fictícios (sem dados reais): um módulo em serviço e um substituído.
function eq(p: Partial<Eq>): Eq {
  return {
    id: 1, internal_number: 'CRL-901', designation: null, location_note: null, lcin_code: null,
    brand: 'Marca X', model: 'm100', asset_number: null, serial_number: 'AB-1', notes: null,
    aeq_relevant: true, active: true, updated_at: '2026-12-16T10:00:00Z', area: 'Bioquímica',
    line_name: 'LINHA 1', robotics: null, service_start: '2020-01-01', service_end: null,
    obsolete: false, source: 'csv', same_number: 1, result_count: 0, plan: [], ...p,
  }
}
const LIST = [
  eq({}),
  eq({ id: 2, internal_number: 'CRL-902', model: 'm200', serial_number: 'ZZ-9', area: 'Imunologia', line_name: 'LINHA 2', result_count: 3 }),
]

function mockApi() {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async () =>
    new Response(JSON.stringify(LIST), { status: 200 }))
}
afterEach(() => vi.restoreAllMocks())

test('perfil leitura vê a lista mas não tem botão de criação', async () => {
  mockApi()
  render(<Equipment me={{ utilizador: 'l', nome: 'L', perfil: 'leitura' }} />)
  expect(await screen.findByText('CRL-901')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Novo equipamento' })).toBeNull()
})

test('admin vê "Novo equipamento"', async () => {
  mockApi()
  render(<Equipment me={{ utilizador: 'a', nome: 'A', perfil: 'admin' }} />)
  expect(await screen.findByRole('button', { name: 'Novo equipamento' })).toBeInTheDocument()
})

test('pesquisa e filtro por área reduzem a tabela', async () => {
  mockApi()
  render(<Equipment me={{ utilizador: 't', nome: 'T', perfil: 'tecnico' }} />)
  await screen.findByText('CRL-901')
  const table = screen.getByRole('table')
  fireEvent.change(screen.getByLabelText('Pesquisar'), { target: { value: 'zz-9' } })
  expect(within(table).queryByText('CRL-901')).toBeNull()
  expect(within(table).getByText('CRL-902')).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('Pesquisar'), { target: { value: '' } })
  fireEvent.change(screen.getByLabelText('Área'), { target: { value: 'Bioquímica' } })
  expect(within(table).getByText('CRL-901')).toBeInTheDocument()
  expect(within(table).queryByText('CRL-902')).toBeNull()
  expect(screen.getByText(/^1 de 2 equipamentos/)).toBeInTheDocument()
})
