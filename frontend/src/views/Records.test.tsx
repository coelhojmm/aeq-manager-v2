import { render, screen } from '@testing-library/react'
import { vi } from 'vitest'
import { row } from '../fixtures'
import { Records } from './Records'

function mockApi(cases: unknown[] = []) {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
    const url = String(input)
    const body = url.startsWith('/api/pendentes')
      ? [{ result_key_id: 1, scheme_code: 'L2', round_label: '25/1', sample_label: 'S001', analyte_code: 8, outcome: 'falha', justification: 'x' }]
      : url.startsWith('/api/casos') ? cases : []
    return new Response(JSON.stringify(body), { status: 200 })
  })
}
afterEach(() => vi.restoreAllMocks())

test('perfil leitura vê pendentes mas não tem formulários de escrita', async () => {
  mockApi()
  render(<Records me={{ utilizador: 'l', nome: 'L', perfil: 'leitura' }} scheme="L2" rows={[row()]} onChanged={() => {}} />)
  expect(await screen.findByText('Colesterol total')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Abrir caso' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Registar' })).toBeNull()
  expect(screen.queryByText('Falha administrativa sem resultado')).toBeNull()
})

test('técnico pode abrir caso e registar; falhas administrativas contadas à parte', async () => {
  mockApi([
    { id: 1, status: 'fechado', category: 'administrativa/processual', subcategory: null, opened_at: '2026-12-15T10:00:00Z', description: 'Não enviado' },
    { id: 2, status: 'aberto', category: null, subcategory: null, opened_at: '2026-12-15T10:00:00Z', description: 'Por ver' },
  ])
  render(<Records me={{ utilizador: 't', nome: 'T', perfil: 'tecnico' }} scheme="L2" rows={[row()]} onChanged={() => {}} />)
  expect(await screen.findByRole('button', { name: 'Abrir caso' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Registar' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Abrir caso administrativo' })).toBeInTheDocument()
  const adminKpi = screen.getByText('Falhas administrativas').parentElement!
  expect(adminKpi).toHaveTextContent('1')
  const methodKpi = screen.getByText('Falhas do método (analíticas)').parentElement!
  expect(methodKpi).toHaveTextContent('0')
})
