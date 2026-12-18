import { render, screen, within } from '@testing-library/react'
import { row } from '../fixtures'
import { Results } from './Results'

test('mostra contra quem se compara e marca BIAS/SDI calculados', () => {
  render(<Results rows={[
    row(),
    row({ result_key_id: 2, sample_label: 'S002', decision_group: 'todos', bias_origin: 'calculado',
      sdi_origin: 'calculado', bias_pct: '-3.2', metrics_literal: { peer: { n: '7' }, all: { n: '90', cv: '12.5' } },
      comparison_flags: ['CV% todos > 10'] }),
    row({ result_key_id: 3, sample_label: 'S003', decision_group: null, outcome: 'nao_avaliavel',
      bias_pct: null, sdi: null, bias_origin: null, sdi_origin: null }),
  ]} />)
  const rows = screen.getAllByRole('row').slice(1)
  expect(within(rows[0]).getByText('peer')).toBeInTheDocument()
  expect(within(rows[1]).getByText('todos')).toBeInTheDocument()
  expect(within(rows[1]).getByText('−3,2')).toBeInTheDocument()
  expect(within(rows[1]).getByText('0,50')).toBeInTheDocument()
  expect(within(rows[1]).getAllByText('calc.')).toHaveLength(2)
  expect(within(rows[1]).getByTitle('CV% todos > 10')).toBeInTheDocument()
  expect(within(rows[2]).getByText('sem grupo válido')).toBeInTheDocument()
  expect(within(rows[2]).getByText('Não avaliável')).toBeInTheDocument()
  expect(within(rows[0]).getByText('5,30')).toBeInTheDocument()
})

test('coluna Equipamento só quando há vários resultados por amostra', () => {
  const { unmount } = render(<Results rows={[row()]} />)
  expect(screen.queryByText('Equipamento')).not.toBeInTheDocument()
  unmount()
  render(<Results rows={[
    row({ instrument: 'CRL-511', instrument_model: 'XR-10' }),
    row({ result_key_id: 2, instrument: 'CRL-512', instrument_model: 'XR-10' }),
  ]} />)
  expect(screen.getByText('Equipamento')).toBeInTheDocument()
  expect(screen.getByText('CRL-511')).toBeInTheDocument()
  expect(screen.getAllByTitle('XR-10')).toHaveLength(2)
})

test('assinala «só peer» quando o analito nunca se compara com todos', () => {
  render(<Results rows={[row({ decision_group: null,
    comparison_flags: ['Só frente ao peer group: analito sem comparação com todos os métodos (decisão do laboratório)'],
    comparison_reason: 'peer group com n=6 < 10 e analito sem comparação com todos os métodos: RDW' })]} />)
  expect(screen.getByText('só peer')).toBeInTheDocument()
  expect(screen.queryByText('sem grupo válido')).not.toBeInTheDocument()
})

test('média em cima e SD · n por baixo, para peer e todos', () => {
  render(<Results rows={[row({ decision_group: 'todos', metrics_literal: {
    peer: { n: '7', x: '4.12', sd: '0.21' }, all: { n: '310', x: '4.05', sd: '0.18', cv: '4.4' } } })]} />)
  const r = screen.getAllByRole('row')[1]
  expect(within(r).getByText('4,12')).toBeInTheDocument()
  expect(within(r).getByText('SD 0,21 · n 7')).toBeInTheDocument()
  expect(within(r).getByText('4,05')).toBeInTheDocument()
  expect(within(r).getByText('SD 0,18 · CV 4,4% · n 310')).toBeInTheDocument()
  expect(within(r).getByText('4,05').closest('td')).toHaveClass('used')
  expect(within(r).getByText('4,12').closest('td')).toHaveClass('dim')
})
