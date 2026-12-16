import { fireEvent, render, screen, within } from '@testing-library/react'
import { vi } from 'vitest'
import type { EqaProvider, EqaScheme } from '../api'
import { Programs } from './Programs'

// Programas fictícios (sem dados reais).
function sc(p: Partial<EqaScheme>): EqaScheme {
  return {
    id: 1, code: 'X1', org_code: '100', org_code_by_lab: false, distributor_code: 'D-100',
    name: 'Programme One', name_pt: 'Programa Um', name_short: null, language: 'en', group_name: 'Grupo A',
    area: 'Química', rounds_per_year: 4, rounds_text: null, accreditation: 'sim', results_per_set: 3,
    eqa3: null, poct: null, responsible: null, legend_mark: null, active: true, source: 'carga',
    centre_inferred: false, provider_id: 1, provider: 'ORG1', provider_name: 'Organizador Um',
    distributor: 'DIST', distributor_name: 'Distribuidor', centre: null, centre_role: null,
    enrolments: [{ year: 2027, status: 'inscrito', rounds_planned: 4 }], rounds_imported: 0, results: 0, ...p,
  }
}
const LIST: EqaScheme[] = [
  sc({}),
  sc({ id: 2, code: null, org_code: '7N', org_code_by_lab: true, distributor_code: null, name: 'Second Scheme', name_pt: null,
    provider: 'ORG2', provider_name: 'Organizador Dois', accreditation: null,
    enrolments: [{ year: 2027, status: 'a_confirmar', rounds_planned: 12 }] }),
  sc({ id: 3, code: 'X3', org_code: '300', name: 'Old Scheme', name_pt: 'Programa antigo', active: false }),
]
const PROVIDERS: EqaProvider[] = [
  { id: 1, code: 'ORG1', name: 'Organizador Um', country: null, website: null, active: true, schemes: 2, distributed: 0 },
  { id: 9, code: 'DIST', name: 'Distribuidor', country: null, website: null, active: true, schemes: 0, distributed: 2 },
]

function mockApi() {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async input =>
    new Response(JSON.stringify(String(input).includes('organizadores') ? PROVIDERS : LIST), { status: 200 }))
}
afterEach(() => vi.restoreAllMocks())

test('perfil leitura vê o catálogo, sem botão de criação; inactivos escondidos', async () => {
  mockApi()
  render(<Programs me={{ utilizador: 'l', nome: 'L', perfil: 'leitura' }} />)
  const table = await screen.findByRole('table')
  expect(await within(table).findByText('Programa Um')).toBeInTheDocument()
  expect(within(table).getByText('Programme One')).toBeInTheDocument() // original por baixo do PT
  expect(within(table).queryByText('Programa antigo')).toBeNull()
  expect(within(table).getByText('a fornecer')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Novo programa' })).toBeNull()
})

test('admin vê "Novo programa"', async () => {
  mockApi()
  render(<Programs me={{ utilizador: 'a', nome: 'A', perfil: 'admin' }} />)
  expect(await screen.findByRole('button', { name: 'Novo programa' })).toBeInTheDocument()
})

test('filtros: organizador, inscrição a confirmar e inactivos', async () => {
  mockApi()
  render(<Programs me={{ utilizador: 't', nome: 'T', perfil: 'tecnico' }} />)
  const table = await screen.findByRole('table')
  await within(table).findByText('Programa Um')
  fireEvent.change(screen.getByLabelText('Filtro'), { target: { value: 'a_confirmar' } })
  expect(within(table).queryByText('Programa Um')).toBeNull()
  expect(within(table).getByText('Second Scheme')).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('Filtro'), { target: { value: 'todos' } })
  fireEvent.click(screen.getByRole('checkbox', { name: /Mostrar inactivos/ }))
  expect(within(table).getByText('Programa antigo')).toBeInTheDocument()
  fireEvent.click(within(screen.getByRole('group', { name: 'Organizador' })).getByRole('button', { name: /Organizador Dois/ }))
  expect(within(table).queryByText('Programa Um')).toBeNull()
  expect(screen.getByText(/^1 de 3 programas/)).toBeInTheDocument()
})
