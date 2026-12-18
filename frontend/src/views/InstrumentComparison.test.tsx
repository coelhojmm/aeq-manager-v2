import { render, screen } from '@testing-library/react'
import { compareInstruments, instrumentsOf } from '../charts/instruments'
import { row } from '../fixtures'
import { InstrumentComparison } from './InstrumentComparison'

const three = (sample: string, vals: string[], base = 10) => vals.map((v, i) => row({
  result_key_id: base + i, sample_label: sample, instrument: `CRL-51${i + 1}`, value_numeric: v, operator: '=',
}))

test('média, desvio e amplitude entre equipamentos', () => {
  const rows = [...three('S001', ['9', '10', '11']), ...three('S002', ['5', '5', '5'], 20)]
  expect(instrumentsOf(rows)).toEqual(['CRL-511', 'CRL-512', 'CRL-513'])
  const [a, b] = compareInstruments(rows, 7.7)
  expect(a.mean).toBe(10)
  expect(a.range_pct).toBeCloseTo(20)
  expect(a.max_dev_pct).toBeCloseTo(10)
  expect(a.values[0].dev_pct).toBeCloseTo(-10)
  expect(a.above_limit).toBe(true)
  expect(b.range_pct).toBe(0)
  expect(b.above_limit).toBe(false)
})

test('ignora amostras com um só equipamento e valores com operador', () => {
  const rows = [
    row({ result_key_id: 1, sample_label: 'S001', instrument: 'CRL-511', value_numeric: '4' }),
    row({ result_key_id: 2, sample_label: 'S001', instrument: 'CRL-512', value_numeric: '4', operator: '<' }),
  ]
  expect(compareInstruments(rows, 5)).toEqual([])
  expect(compareInstruments(rows, null)).toEqual([])
})

test('sem ETa não classifica', () => {
  render(<InstrumentComparison rows={three('S001', ['9', '10', '11'])} instruments={['CRL-511', 'CRL-512', 'CRL-513']} eta={null} unit="10^9/l" />)
  expect(screen.getByText('sem ETa')).toBeInTheDocument()
  expect(screen.getByText('Critério')).toBeInTheDocument()
  expect(screen.getByText('20,0')).toBeInTheDocument()
})

test('critério 2/3 do ETa: limite estrito', () => {
  // ETa 9 % → limite 6 %; amplitude 6 % (média 100) não cumpre, 5,9 % cumpre.
  const at = compareInstruments(three('S001', ['97', '100', '103']), 9)[0]
  expect(at.range_pct).toBeCloseTo(6)
  expect(at.above_limit).toBe(true)
  const below = compareInstruments(three('S001', ['97.05', '100', '102.95']), 9)[0]
  expect(below.above_limit).toBe(false)
})
