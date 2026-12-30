import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import App from './App'
import { row } from './fixtures'

const scheme = (code: string) => ({ id: 1, code, name: `Programa ${code}`, provider: 'LABQUALITY', rounds: 1, results: 1 })
const rows = [row({ scheme_code: 'L13', analyte_name: 'CK-MB' }), row({ result_key_id: 2, scheme_code: 'L77', analyte_name: 'Plaquetas', round_label: '25/3' })]
const answers: Record<string, unknown> = {
  '/api/utilizador': { utilizador: 'x', nome: 'X', perfil: 'leitura' }, '/api/programas': [scheme('L13'), scheme('L77')],
  '/api/resultados': rows, '/api/tratamento': { resultados: [], casos: [] }, '/api/pesquisa-analitos': { com_resultados: [], sem_resultados: [] },
}

beforeEach(() => {
  vi.stubGlobal('scrollTo', () => {})
  vi.stubGlobal('fetch', async (url: string) => new Response(JSON.stringify(answers[url] ?? []), { headers: { 'Content-Type': 'application/json' } }))
})
afterEach(() => vi.unstubAllGlobals())

const programa = () => screen.queryByRole('group', { name: 'Programa' })
const open = (name: string) => fireEvent.click(screen.getByRole('button', { name }))

test('abre em todos os programas; a ronda só se escolhe dentro de um programa', async () => {
  render(<App />)
  expect(await screen.findByRole('button', { name: 'Todos os programas' })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.queryByRole('group', { name: 'Ronda' })).toBeNull()
  await waitFor(() => expect(screen.getByText(/^2 ronda\(s\)/)).toBeInTheDocument())
  await screen.findByRole('button', { name: 'L77' })
  open('L77')
  expect(screen.getByRole('group', { name: 'Ronda' })).toHaveTextContent('Todas25/3')
  expect(screen.getByText('LABQUALITY · L77 Programa L77')).toBeInTheDocument()
})

test('os filtros só aparecem na Visão geral e em Resultados, e a escolha mantém-se', async () => {
  render(<App />)
  await screen.findByRole('button', { name: 'L77' })
  open('L77')
  open('Resultados')
  expect(screen.getByRole('button', { name: 'L77' })).toHaveAttribute('aria-pressed', 'true')
  open('Tratamento')
  expect(programa()).toBeNull()
  expect(screen.queryByText(/L77 Programa L77/)).toBeNull()
  open('Visão geral')
  expect(screen.getByRole('button', { name: 'L77' })).toHaveAttribute('aria-pressed', 'true')
})
