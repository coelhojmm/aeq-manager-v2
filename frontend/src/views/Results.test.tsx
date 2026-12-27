import { fireEvent, render, screen, within } from '@testing-library/react'
import { row } from '../fixtures'
import { referenceOf } from '../format'
import { Results } from './Results'

const REF = /Alvo usado na decisão: ver/
const ONLY_PEER = 'Só frente ao peer group: analito sem comparação com todos os métodos (decisão do laboratório)'
/** Linhas de resultados (sem as duas do cabeçalho). */
const body = () => screen.getAllByRole('row').slice(2)
const texts = (r: HTMLElement) => within(r).getAllByRole('cell').map(c => c.textContent)

test('estatísticas de peer e todos lado a lado, com o alvo assinalado só na média usada', () => {
  render(<Results rows={[row({ value_numeric: '3.43', target_numeric: '3.52', sdi: '-1.19', bias_pct: '-2.60',
    metrics_literal: { peer: { n: '20', x: '3.52', sd: '0.08', cv: '2.3' }, all: { n: '47', x: '3.54', sd: '0.14', cv: '4.0' } } })]} />)
  expect(texts(body()[0])).toEqual(['S001', '3,43', '◆3,52', '3,54', '0,08', '0,14', '2,3', '4,0', '20', '47', '−1,19', '−2,60', '9,0', 'Aceitável'])
  const headers = screen.getAllByRole('columnheader').map(h => h.textContent)
  expect(headers.slice(0, 11)).toEqual(['Analito', 'Amostra', 'Lab.', 'Média', 'SD', 'CV%', 'n', 'SDI', 'BIAS%', 'ETa%', 'Decisão'])
  expect(screen.getByText('mmol/L')).toBeInTheDocument()
})

test('médias iguais: só a do grupo da decisão é assinalada', () => {
  const metrics_literal = { peer: { n: '12', x: '0.49' }, all: { n: '30', x: '0.49' } }
  render(<Results rows={[
    row({ target_numeric: '0.49', metrics_literal }),
    row({ result_key_id: 2, sample_label: 'S002', target_numeric: '0.49', decision_target: '0.49', decision_group: 'todos', metrics_literal }),
  ]} />)
  expect(texts(body()[0]).slice(2, 4)).toEqual(['◆0,49', '0,49'])
  expect(texts(body()[1]).slice(2, 4)).toEqual(['0,49', '◆0,49'])
})

test('frente a todos: BIAS/SDI marcados como calculados, com sinal, e aviso junto ao CV%', () => {
  render(<Results rows={[row({ decision_group: 'todos', bias_origin: 'calculado', sdi_origin: 'calculado', bias_pct: '3.21',
    decision_target: '5.25', metrics_literal: { peer: { n: '7', x: '5.20' }, all: { n: '90', x: '5.25', cv: '12.5' } },
    comparison_flags: ['CV% todos > 10'] })]} />)
  const r = body()[0]
  expect(within(r).getByText('+3,2')).toBeInTheDocument()
  expect(within(r).getByText('+0,50')).toBeInTheDocument()
  expect(within(r).getAllByText('c')).toHaveLength(2)
  expect(within(r).getByTitle('CV% todos > 10').closest('td')).toHaveTextContent('⚠ 12,5')
  expect(screen.getByText('Calculado pela aplicação')).toBeInTheDocument()
})

test('peer com n < 10 e sem alternativa: losango vazio e motivo registado no detalhe', () => {
  render(<Results rows={[row({ decision_group: null, comparison_flags: [ONLY_PEER], comparison_reason: 'peer group com n=6 < 10: RDW',
    metrics_literal: { peer: { n: '6', x: '5.20', label: 'Sysmex XR' }, all: { n: '90', x: '5.25' } } })]} />)
  const ref = screen.getByTitle(REF)
  expect(ref).toHaveTextContent('◇5,20')
  expect(screen.queryByText(/⚠ /, { selector: 'td span' })).not.toBeInTheDocument()
  fireEvent.click(ref)
  expect(ref).toHaveAttribute('aria-expanded', 'true')
  // O detalhe ocupa a largura toda da tabela (cabeçalho da linha + células).
  expect(body()[1].querySelector('td')).toHaveAttribute('colspan', String(body()[0].children.length))
  expect(screen.getByText('5,20 — peer group (Sysmex XR), n = 6')).toBeInTheDocument()
  expect(screen.getByText('peer group com n=6 < 10: RDW')).toBeInTheDocument()
  expect(screen.getByText(ONLY_PEER)).toBeInTheDocument()
  fireEvent.click(ref)
  expect(screen.queryByText('peer group com n=6 < 10: RDW')).not.toBeInTheDocument()
})

test('sem alvo: nenhuma média assinalada, mas o motivo continua acessível', () => {
  render(<Results rows={[row({ decision_group: null, decision_target: null, target_numeric: null, outcome: 'nao_avaliavel',
    bias_pct: null, sdi: null, bias_origin: null, sdi_origin: null, comparison_reason: 'n=1',
    metrics_literal: { peer: { n: '1', x: '-', sd: '-', cv: '-' }, all: { n: '90', x: '5.25', sd: '<0.1', cv: '0.0' } } })]} />)
  expect(screen.queryByTitle(REF)).not.toBeInTheDocument()
  // Ausente («-»), censurado e zero continuam distintos.
  expect(texts(body()[0]).slice(2, 10)).toEqual(['—', '5,25', '—', '<0,1', '—', '0,0', '1', '90'])
  fireEvent.click(screen.getByText('Motivo'))
  expect(screen.getByText('n=1')).toBeInTheDocument()
})

test('alvo independente das médias aparece em coluna própria', () => {
  render(<Results rows={[row(), row({ result_key_id: 2, sample_label: 'S002', target_type: 'metodo_referencia', target_numeric: '5.11' })]} />)
  expect(screen.getByRole('columnheader', { name: 'Alvo' })).toBeInTheDocument()
  expect(texts(body()[0]).slice(2, 4)).toEqual(['—', '◆5,20'])
  expect(texts(body()[1]).slice(2, 4)).toEqual(['◆5,11', '5,20'])
  // Um alvo que não coincide com a média publicada nunca é atribuído ao peer.
  expect(referenceOf(row({ target_numeric: '5.30' }))).toBe('independent')
})

test('ronda única sobe para o título; equipamento fica sempre junto do resultado', () => {
  const xr = { instrument: 'CRL-511', instrument_model: 'XR-10' }
  const { rerender } = render(<Results rows={[row(xr), row({ ...xr, result_key_id: 2, sample_label: 'S002' })]} />)
  expect(screen.queryByRole('columnheader', { name: 'Ronda' })).not.toBeInTheDocument()
  expect(texts(body()[0]).slice(0, 3)).toEqual(['S001', 'CRL-511', '5,30'])
  expect(texts(body()[1]).slice(0, 3)).toEqual(['S002', 'CRL-511', '5,30'])
  expect(screen.getAllByText('25/1')).toHaveLength(1)
  rerender(<Results rows={[row(xr), row({ result_key_id: 2, round_label: '25/2' })]} />)
  expect(screen.getByRole('columnheader', { name: 'Ronda' })).toBeInTheDocument()
  expect(screen.getByRole('columnheader', { name: 'Equipamento' })).toBeInTheDocument()
  rerender(<Results rows={[]} />)
  expect(screen.getByRole('columnheader', { name: 'Ronda' })).toBeInTheDocument()
})

test('«Tratar falha» e decisão final mantêm-se', () => {
  const onTreat = vi.fn()
  render(<Results onTreat={onTreat} rows={[row({ outcome: 'avaliacao_tecnica', treatment: 'tratada', final_outcome: 'aceitavel' })]} />)
  expect(screen.getByText('→ Aceitável')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: /^Ver: Colesterol/ }))
  expect(onTreat).toHaveBeenCalledWith(1)
})

test('o nome do analito abre o menu Analito com a ronda da linha; ao voltar, foca essa linha', () => {
  const onAnalyte = vi.fn()
  const rows = [row({ round_label: '25/1' }), row({ result_key_id: 2, round_label: '25/2' })]
  render(<Results rows={rows} onAnalyte={onAnalyte} returnTo={2} />)
  const links = screen.getAllByRole('button', { name: 'Colesterol total' })
  expect(links[1]).toHaveFocus()
  fireEvent.click(links[0])
  expect(onAnalyte).toHaveBeenCalledWith(rows[0])
})
