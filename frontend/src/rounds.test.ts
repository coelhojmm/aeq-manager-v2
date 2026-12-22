import type { TreatmentDate } from './api'
import { row } from './fixtures'
import { changedUnits, proofScope, roundsOf } from './rounds'

const date = (round_label: string, treated_on: string | null): TreatmentDate =>
  ({ scheme_code: 'L2', round_label, treated_on, results: 1, reference_year: 2025, set_by: null, note: null, changes: 0 })

test('o comprovativo declara rondas sem data e rondas extra do mesmo período', () => {
  const all = roundsOf(['25/1', '25/2', '25/3', '25/4'].map((round_label, i) => row({ result_key_id: i, round_label })))
  // 25/1 foi tratada tarde, já dentro do período das duas últimas; 25/4 ainda não tem data.
  const dates = [date('25/1', '2025-08-01'), date('25/2', '2025-05-01'), date('25/3', '2025-07-01'), date('25/4', null)]
  expect(proofScope(all.slice(0, 3), all, dates)).toEqual({
    desde: '2025-05-01', ate: '2025-07-01', programas: ['L2'], semData: ['L2 25/4'], extra: [],
  })
  const late = [date('25/1', '2025-06-01'), ...dates.slice(1)]
  expect(proofScope(all.slice(0, 3), all, late)?.extra).toEqual(['L2 25/1'])
})

test('unidades diferentes por amostra, iguais em todas as rondas, não são uma mudança', () => {
  const rows = ['25/1', '25/2'].flatMap(round_label => [row({ round_label, unit: 'U/l' }), row({ round_label, unit: 'kU/L', sample_label: 'S002' })])
  expect(changedUnits(roundsOf(rows))).toEqual([])
})
