import { fireEvent, render, screen, within } from '@testing-library/react'
import type { Me, ResultRow } from '../api'
import { row } from '../fixtures'
import { Analyte } from './Analyte'

const show = (rows: ResultRow[], onTreat?: (id: number) => void) =>
  render(<Analyte rows={rows} analyte={8} onAnalyte={() => {}} me={{} as Me} onChanged={() => {}} onTreat={onTreat} />)
const table = () => screen.getByRole('table')
const texts = () => within(table()).getAllByRole('row').slice(1).map(r => within(r).getAllByRole('cell').map(c => c.textContent))

test('N, SDI e BIAS% são os do grupo usado como alvo', () => {
  const metrics_literal = { peer: { n: '7', x: '5.20' }, all: { n: '90', x: '5.25' } }
  show([
    row({ instrument: 'CRL-511', bias_pct: '-1.90', sdi: '-0.50' }),
    row({ instrument: 'CRL-511', result_key_id: 2, sample_label: 'S002', decision_group: 'todos', decision_target: '5.25', group_n: 90, metrics_literal,
      bias_pct: '3.21', bias_origin: 'calculado', sdi: '0.504', sdi_origin: 'calculado' }),
  ])
  expect(within(table()).getAllByRole('columnheader').map(h => h.textContent))
    .toEqual(['Ronda', 'Amostra', 'Equip.', 'Lab.', 'Alvo', 'Grupo', 'N', 'SDI', 'BIAS%', 'Decisão'])
  expect(texts()).toEqual([
    ['25/1', 'S001', 'CRL-511', '5,30', '5,20', 'peer', '25', '−0,50', '−1,90', 'Aceitável'],
    ['25/1', 'S002', 'CRL-511', '5,30', '5,25', 'todos', '90', '+0,50c', '+3,2c', 'Aceitável'],
  ])
  expect(screen.getByText('Calculado pela aplicação')).toBeInTheDocument()
})

test('peer com n < 10 leva ◇; sem alvo, SDI e BIAS% ficam «—» e não zero', () => {
  show([
    row({ decision_group: null, group_n: 6, metrics_literal: { peer: { n: '6', x: '5.20' } } }),
    row({ result_key_id: 2, sample_label: 'S002', decision_group: null, target_numeric: null, group_n: 1, outcome: 'nao_avaliavel',
      bias_pct: null, bias_origin: null, sdi: null, sdi_origin: null, metrics_literal: { peer: { n: '1', x: '-' } } }),
  ])
  expect(texts()[0].slice(3, 6)).toEqual(['◇5,20', 'peer', '6'])
  expect(texts()[1].slice(3, 8)).toEqual(['—', '—', '1', '—', '—'])
})

test('linha mais grossa só na passagem de uma ronda para a seguinte', () => {
  show([row(), row({ result_key_id: 2, sample_label: 'S002' }), row({ result_key_id: 3, round_label: '25/2' }), row({ result_key_id: 4, round_label: '25/2', sample_label: 'S002' })])
  expect(within(table()).getAllByRole('row').slice(1).map(r => r.className)).toEqual(['', 'round-end', '', ''])
})

test('Equip. omite a marca «cobas» e guarda o texto do relatório na dica', () => {
  show([row({ instrument_declared: 'cobas e801', instrument_reported: 'cobas e801' })])
  expect(texts()[0][2]).toBe('e801')
  expect(screen.getByTitle('No relatório: cobas e801')).toBeInTheDocument()
})

test('Notas só aparece quando há notas; «Tratar falha» continua acessível', () => {
  const onTreat = vi.fn()
  show([row({ outcome: 'avaliacao_tecnica', comment_count: 1, case_count: 2 })], onTreat)
  expect(screen.getByRole('columnheader', { name: 'Notas' })).toBeInTheDocument()
  expect(screen.getByText('1 com. · 2 casos')).toBeInTheDocument()
  expect(screen.getByTitle('Requer avaliação técnica')).toHaveTextContent('Aval. técnica')
  fireEvent.click(screen.getByRole('button', { name: 'Tratar falha' }))
  expect(onTreat).toHaveBeenCalledWith(1)
})
