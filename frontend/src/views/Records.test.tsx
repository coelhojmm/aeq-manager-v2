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

test('caso: acção por concluir, lista do que falta para fechar e estados indisponíveis', async () => {
  const detail = {
    id: 3, status: 'accao_definida', category: 'analítica/metodológica', subcategory: null, root_cause: 'Deriva',
    patient_impact: 'Sem impacto', opened_at: '2026-12-15T10:00:00Z', opened_by: 'jc', description: 'TnT',
    resultados: [], historico: [],
    accoes: [{ id: 9, kind: 'correctiva', description: 'Recalibrar', owner: 'JC', due_date: null, done_at: null, effective: null }],
    pendentes_fecho: ['nenhuma acção correctiva concluída'],
  }
  vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
    const url = String(input)
    const body = url === '/api/casos/3' ? detail
      : url.startsWith('/api/casos') ? [{ ...detail, n_accoes: 1 }] : []
    return new Response(JSON.stringify(body), { status: 200 })
  })
  render(<Records me={{ utilizador: 't', nome: 'T', perfil: 'tecnico' }} scheme="L13" rows={[]} onChanged={() => {}} />)
  ;(await screen.findByText('TnT')).click()
  expect(await screen.findByRole('button', { name: 'Marcar como concluída' })).toBeInTheDocument()
  expect(screen.getByText('Por concluir')).toBeInTheDocument()
  expect(screen.getByText('nenhuma acção correctiva concluída')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Fechar caso' })).toBeDisabled()
  expect(screen.getByRole('option', { name: /Verificação de eficácia \(conclua uma acção\)/ })).toBeDisabled()
})

test('statusAllowed', async () => {
  const { statusAllowed } = await import('../taxonomy')
  expect(statusAllowed('accao_definida', [])).toBe(false)
  expect(statusAllowed('accao_definida', [{ done_at: null }])).toBe(true)
  expect(statusAllowed('verificacao_eficacia', [{ done_at: null }])).toBe(false)
  expect(statusAllowed('verificacao_eficacia', [{ done_at: '2026-12-18' }])).toBe(true)
})
