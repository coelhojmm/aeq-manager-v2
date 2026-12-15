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
