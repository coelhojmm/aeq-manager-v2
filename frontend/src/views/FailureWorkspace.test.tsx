import { render, screen } from '@testing-library/react'
import { vi } from 'vitest'
import { row } from '../fixtures'
import { FailureWorkspace } from './FailureWorkspace'

const me = { utilizador: 't', nome: 'T', perfil: 'tecnico' as const }
const fail = row({ result_key_id: 2, round_label: '25/2', value_numeric: '6.50', bias_pct: '25.0', outcome: 'falha', justification: '|BIAS| > ETa' })
const rows = [row(), fail, row({ result_key_id: 3, round_label: '25/2', analyte_code: 9, analyte_name: 'HDL', outcome: 'falha' })]
const detail = { ...fail, comentarios: [], casos: [], decisoes: [], alvo: {} }
const hyps = [{ regra: 4, tipo: 'sistematico', titulo: 'Erro sistemático persistente', hipotese: 'Rever calibração.', evidencia: ['4 resultados seguidos'] }]

function mockApi(cases: unknown[] = []) {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
    const url = String(input)
    const body = url === '/api/resultados/2' ? { ...detail, casos: cases }
      : url === '/api/resultados/2/hipoteses' ? hyps
      : url.startsWith('/api/resultados?programa=L2') ? rows
      : url === '/api/casos/7' ? { id: 7, status: 'aberto', category: null, subcategory: null, opened_at: '2026-12-18T10:00:00Z', opened_by: 't', description: 'Falha', resultados: [], accoes: [], historico: [], notas: [{ id: 1, text: 'Contacto com o fabricante', event_date: '2025-06-02', author: 't', created_at: '2026-12-18T10:00:00Z' }], pendentes_fecho: ['categoria por definir'] }
      : []
    return new Response(JSON.stringify(body), { status: 200 })
  })
}
afterEach(() => vi.restoreAllMocks())

test('sem caso: contexto, hipóteses e botão para abrir caso', async () => {
  mockApi()
  render(<FailureWorkspace id={2} me={me} onClose={() => {}} onChanged={() => {}} />)
  expect(await screen.findByText('Histórico do analito')).toBeInTheDocument()
  expect(screen.getByRole('img', { name: /BIAS percentual do analito/ })).toBeInTheDocument()
  expect(await screen.findByText('Erro sistemático persistente')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Abrir caso para esta falha' })).toBeInTheDocument()
  expect(screen.getByText(/HDL S001 \(Falha\)/)).toBeInTheDocument() // mesmo envio
})

test('com caso: painel do caso ao lado, com notas e hipótese utilizável', async () => {
  mockApi([{ id: 7, status: 'aberto', category: null, subcategory: null, opened_at: '2026-12-18T10:00:00Z' }])
  render(<FailureWorkspace id={2} me={me} onClose={() => {}} onChanged={() => {}} />)
  expect(await screen.findByText('Contacto com o fabricante')).toBeInTheDocument()
  ;(await screen.findByRole('button', { name: 'Usar como ponto de partida' })).click()
  expect(await screen.findByDisplayValue(/Hipótese sugerida pela app \(regra 4/)).toBeInTheDocument()
})

test('avaliação técnica: cartão de decisão final mostra a vigente e permite substituir', async () => {
  const tech = { ...fail, outcome: 'avaliacao_tecnica', final_outcome: 'aceitavel', justification: 'grupo < 10' }
  vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
    const url = String(input)
    const body = url === '/api/resultados/2'
      ? { ...detail, ...tech, decisoes_finais: [{ id: 1, decision_id: 5, final_outcome: 'aceitavel', justification: 'CIQ sem desvios no período', reviewer: 'jc', created_at: '2026-12-19T01:00:00Z', decisao_vigente: true }] }
      : url.startsWith('/api/resultados?programa=L2') ? [row(), tech]
      : []
    return new Response(JSON.stringify(body), { status: 200 })
  })
  render(<FailureWorkspace id={2} me={me} onClose={() => {}} onChanged={() => {}} />)
  const card = await screen.findByRole('region', { name: 'Decisão final após avaliação técnica' })
  expect(card).toHaveTextContent('Decisão final vigente: Aceitável')
  expect(card).toHaveTextContent('CIQ sem desvios no período')
  expect(screen.getByRole('button', { name: 'Substituir decisão final' })).toBeInTheDocument()
})
