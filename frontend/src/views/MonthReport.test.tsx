import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { vi } from 'vitest'
import type { Me } from '../api'
import { MonthReport } from './MonthReport'
import { MONTH_REPORT } from './monthReport.fixture'

const ME: Me = { utilizador: 'jc', nome: 'JC', perfil: 'tecnico' }
afterEach(() => vi.restoreAllMocks())

function mockApi() {
  const posts: unknown[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    const url = String(input)
    if (init?.method === 'POST') { posts.push(JSON.parse(String(init.body))); return new Response(JSON.stringify({ id: 1, alterado: true }), { status: 201 }) }
    if (url.startsWith('/api/relatorio-mensal/meses')) return new Response(JSON.stringify([{ ano: 2025, mes: 7, ensaios: 1, nome: 'julho de 2025' }]), { status: 200 })
    if (url.startsWith('/api/relatorio-mensal')) return new Response(JSON.stringify(MONTH_REPORT), { status: 200 })
    return new Response('[]', { status: 200 })
  })
  return posts
}

test('rosto: indicadores, aviso de falhas sem caso, falhas com decisão e validação', async () => {
  mockApi()
  const onTreat = vi.fn()
  render(<MonthReport me={ME} onTreat={onTreat} />)
  const rosto = await screen.findByRole('region', { name: 'Página de rosto' })
  expect(within(rosto).getAllByText('6,7 %').length).toBeGreaterThan(0)
  expect(within(rosto).getByText(/sem caso registado/)).toBeInTheDocument()
  expect(within(rosto).getByText('Validado por').parentElement).toHaveTextContent('José Coelho')
  expect(within(rosto).getByText('Gerado em').parentElement).toHaveTextContent('20/12/2026 por jc')
  // Os nove indicadores continuam lá, agora em três blocos; o das falhas vem realçado.
  const falhas = within(rosto).getByRole('region', { name: 'Falhas' })
  expect(falhas).toHaveClass('alert')
  expect(within(falhas).getByText('Falhas do método').previousSibling).toHaveTextContent('4')
  expect(within(rosto).getByRole('region', { name: 'Contados à parte' })).toHaveTextContent('Não avaliáveis')
  expect(screen.getByRole('link', { name: 'Descarregar PDF' })).toHaveAttribute('href', '/api/relatorio-mensal.pdf?ano=2025&mes=7')
  const tratar = within(rosto).getAllByRole('button', { name: 'Tratar' })[0]
  fireEvent.click(tratar)
  expect(onTreat).toHaveBeenCalledWith(MONTH_REPORT.falhas[0].result_key_id)
})

test('detalhe: todos e peer lado a lado, entre equipamentos e registo das características', async () => {
  const posts = mockApi()
  render(<MonthReport me={ME} onTreat={() => {}} />)
  const det = await screen.findByRole('region', { name: 'Ensaio L77 25/6' })
  expect(within(det).getByText('Todos os métodos')).toBeInTheDocument()
  expect(within(det).getByText('Peer group (método)')).toBeInTheDocument()
  expect(within(det).getAllByText('Sysmex XR').length).toBeGreaterThan(0)
  expect(within(det).getByText(/amplitude < 2\/3 do ETa/)).toBeInTheDocument()
  expect(within(det).getAllByText('não').length).toBeGreaterThan(0)
  fireEvent.click(within(det).getAllByRole('button', { name: 'Registar' })[0])
  fireEvent.change(within(det).getByLabelText('Características da amostra S001'), { target: { value: 'Sangue total estabilizado' } })
  fireEvent.click(within(det).getByRole('button', { name: 'Guardar' }))
  await waitFor(() => expect(posts.length).toBe(1))
  expect(posts).toEqual([{ programa: 'L77', ronda: '25/6', amostra: 'S001', caracteristicas: 'Sangue total estabilizado' }])
})

test('perfil leitura não vê o botão de registar características', async () => {
  mockApi()
  render(<MonthReport me={{ ...ME, perfil: 'leitura' }} onTreat={() => {}} />)
  const det = await screen.findByRole('region', { name: 'Ensaio L77 25/6' })
  expect(within(det).queryByRole('button', { name: 'Registar' })).toBeNull()
})
