import { fireEvent, render, screen, within } from '@testing-library/react'
import { vi } from 'vitest'
import { row } from '../fixtures'
import { FailureWorkspace } from './FailureWorkspace'

const me = { utilizador: 't', nome: 'T', perfil: 'tecnico' as const }
const fail = row({ result_key_id: 2, round_label: '25/2', value_numeric: '6.50', bias_pct: '25.0', outcome: 'falha', justification: '|BIAS| > ETa', treatment: 'por_tratar' })
const other = row({ result_key_id: 4, round_label: '25/2', sample_label: 'S002', bias_pct: '22.0', outcome: 'falha', treatment: 'por_tratar' })
const rows = [row(), fail, other, row({ result_key_id: 3, round_label: '25/2', analyte_code: 9, analyte_name: 'HDL', outcome: 'falha' })]
const hyps = [{ regra: 4, tipo: 'sistematico', titulo: 'Erro sistemático persistente', hipotese: 'Rever calibração.', evidencia: ['4 resultados seguidos'] }]
const old = row({ result_key_id: 9, round_label: '24/4', outcome: 'falha', treatment: 'aguarda_ronda' })
const comment = { tipo: 'comentario', id: 1, texto: 'Lote trocado', autor: 'jc', em: '2025-01-10T10:00:00Z', data_facto: null }
const work = {
  resultados: [{ ...old, comentarios: [comment], decisao_final_justificacao: null }],
  casos: [{ id: 5, status: 'verificacao_eficacia', estado: 'aguarda_ronda', category: 'analítica/metodológica', root_cause: 'Calibrador antigo', result_key_ids: [9], accoes: [], pendentes_fecho: [],
    rondas_seguintes: [{ programa: 'L2', ronda: '25/1', resultados: 2, aceitaveis: 2, falhas: 0 }] }],
}
const theCase = {
  id: 7, status: 'accao_definida', category: 'analítica/metodológica', subcategory: null, root_cause: 'Deriva', patient_impact: 'Sem impacto', opened_at: '2026-12-18T10:00:00Z', opened_by: 't',
  description: 'Falha', resultados: [fail], accoes: [{ id: 3, kind: 'correctiva', description: 'Recalibrar', owner: 'T', due_date: null, done_at: null, effective: null }], rondas_seguintes: [],
}
const show = (id = 2, queue: number[] = []) => render(<FailureWorkspace id={id} me={me} queue={queue} onClose={() => {}} onChanged={() => {}} onOpen={() => {}} />)

/** Pedidos de escrita feitos, por ordem. */
let writes: [string, string, unknown][] = []
function mockApi(detail: object, caso: unknown = theCase) {
  writes = []
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    const url = String(input)
    if (init?.method && init.method !== 'GET') {
      writes.push([init.method, url, JSON.parse(String(init.body ?? 'null'))])
      return new Response(JSON.stringify({ id: 7 }), { status: 200 })
    }
    const body = /^\/api\/resultados\/\d+$/.test(url) ? { cronologia: [], casos: [], decisoes: [], alvo: {}, ...detail }
      : url.endsWith('/hipoteses') ? hyps
      : url.startsWith('/api/resultados?programa=L2') ? rows
      : url.startsWith('/api/tratamento?analito=8') ? work
      : url === '/api/casos/7' ? caso : []
    return new Response(JSON.stringify(body), { status: 200 })
  })
}
afterEach(() => vi.restoreAllMocks())

test('falha por tratar: guardar cria o caso com a causa, sem passo «abrir caso», e junta a outra amostra', async () => {
  mockApi(fail)
  show(2, [2, 4])
  const panel = within(await screen.findByRole('region', { name: 'Tratamento' }))
  expect(panel.getByRole('button', { name: 'Concluir tratamento' })).toBeDisabled()
  expect(panel.getByText(/Para concluir falta: escolher a categoria/)).toBeInTheDocument()
  fireEvent.change(panel.getByLabelText('Categoria'), { target: { value: 'administrativa/processual' } })
  fireEvent.click(await panel.findByRole('button', { name: 'Usar como ponto de partida' }))
  expect(panel.getByLabelText<HTMLTextAreaElement>('Causa provável e justificação').value).toMatch(/Hipótese sugerida pela app \(regra 4/)
  fireEvent.change(panel.getByLabelText('Causa provável e justificação'), { target: { value: 'Unidade errada' } })
  fireEvent.click(panel.getByLabelText(/S002/))
  fireEvent.click(panel.getByRole('button', { name: 'Concluir tratamento' }))
  await vi.waitFor(() => expect(writes).toHaveLength(2))
  expect(writes[0]).toMatchObject(['POST', '/api/casos', { result_key_ids: [2, 4], category: 'administrativa/processual', root_cause: 'Unidade errada' }])
  expect(writes[1].slice(0, 2)).toEqual(['POST', '/api/casos/7/fechar'])
  expect(screen.getByRole('button', { name: /Seguinte por tratar \(1\)/ })).toBeInTheDocument()
})

test('histórico do analito: falha anterior à espera da próxima ronda, com causa e comentário', async () => {
  mockApi(fail)
  show()
  const past = within(await screen.findByRole('region', { name: 'Outras falhas e comentários deste analito' }))
  expect(await past.findByText('Ainda em aberto (1)')).toBeInTheDocument()
  expect(past.getByText('Calibrador antigo')).toBeInTheDocument()
  expect(past.getByText('Lote trocado')).toBeInTheDocument()
  expect(past.getByText('25/1: 2 de 2 aceitáveis')).toBeInTheDocument()
  expect(screen.getByText(/HDL S001 \(Falha\)/)).toBeInTheDocument() // mesmo envio
})

test('caso em curso: acção por concluir impede concluir, mas permite aguardar a próxima ronda', async () => {
  mockApi({ ...fail, treatment: 'em_tratamento', casos: [{ id: 7, status: 'accao_definida', category: null, subcategory: null, opened_at: '' }] })
  show()
  const panel = within(await screen.findByRole('region', { name: 'Tratamento' }))
  expect(panel.getByText('Para concluir falta: ter uma acção correctiva concluída.')).toBeInTheDocument()
  expect(panel.getByRole('button', { name: 'Concluir tratamento' })).toBeDisabled()
  fireEvent.click(panel.getByRole('button', { name: 'Aguardar próxima ronda' }))
  await vi.waitFor(() => expect(writes.at(-1)).toEqual(['PATCH', '/api/casos/7', { status: 'verificacao_eficacia' }]))
})

test('resultado aceitável: comenta-se sem abrir tratamento; editar envia a versão substituída', async () => {
  mockApi({ ...row(), cronologia: [{ ...comment, editavel: true, editado_por: 'ma', editado_em: '2025-01-11T10:00:00Z', versoes: [{ texto: 'Lote troc', autor: 'jc', em: '2025-01-10T10:00:00Z', data_facto: null }] }] })
  show(1)
  const line = within(await screen.findByRole('region', { name: 'Comentários e cronologia' }))
  expect(screen.queryByRole('region', { name: 'Tratamento' })).toBeNull()
  expect(line.getByText(/Editado por ma em/)).toBeInTheDocument()
  expect(line.getByText('Lote troc')).toBeInTheDocument()
  fireEvent.change(line.getByLabelText('Novo comentário'), { target: { value: 'Reagente novo' } })
  fireEvent.click(line.getByRole('button', { name: 'Guardar comentário' }))
  await vi.waitFor(() => expect(writes.at(-1)).toEqual(['POST', '/api/resultados/1/comentarios', { text: 'Reagente novo' }]))
  fireEvent.click(line.getByRole('button', { name: 'Editar' }))
  fireEvent.change(line.getByLabelText(/^Editar/), { target: { value: 'Lote trocado a 10/01' } })
  fireEvent.click(line.getByRole('button', { name: 'Guardar alteração' }))
  await vi.waitFor(() => expect(writes.at(-1)).toEqual(['POST', '/api/resultados/1/comentarios', { text: 'Lote trocado a 10/01', supersedes_id: 1 }]))
})

test('perfil leitura vê tudo e não tem formulários', async () => {
  mockApi({ ...fail, cronologia: [{ ...comment, editavel: true }] })
  render(<FailureWorkspace id={2} me={{ ...me, perfil: 'leitura' }} onClose={() => {}} onChanged={() => {}} onOpen={() => {}} />)
  expect((await screen.findAllByText('Lote trocado')).length).toBeGreaterThan(0)
  for (const name of ['Guardar comentário', 'Editar', 'Concluir tratamento']) expect(screen.queryByRole('button', { name })).toBeNull()
})

test('avaliação técnica: cartão de decisão final mostra a vigente e permite substituir', async () => {
  mockApi({ ...fail, outcome: 'avaliacao_tecnica', final_outcome: 'aceitavel', treatment: 'tratada', justification: 'grupo < 10',
    decisoes_finais: [{ id: 1, decision_id: 5, final_outcome: 'aceitavel', justification: 'CIQ sem desvios no período', reviewer: 'jc', created_at: '2026-12-19T01:00:00Z', decisao_vigente: true }] })
  show()
  const card = await screen.findByRole('region', { name: 'Decisão final após avaliação técnica' })
  expect(card).toHaveTextContent('Decisão final vigente: Aceitável')
  expect(card).toHaveTextContent('CIQ sem desvios no período')
  expect(screen.getByRole('button', { name: 'Substituir decisão final' })).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Tratamento' })).toBeNull() // decidido como aceitável
})
