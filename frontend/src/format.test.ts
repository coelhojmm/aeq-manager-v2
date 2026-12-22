import { absNum, dec, roundDec, shownValue, sortRounds, lit, shortName, signed } from './format'

test('dec preserva casas decimais e usa vírgula e menos tipográfico', () => {
  expect(dec('5.30')).toBe('5,30')
  expect(dec('-0.06')).toBe('−0,06')
  expect(dec('20.0', '%')).toBe('20,0%')
  expect(dec(null)).toBe('—')
  expect(dec('<0.1')).toBe('<0,1')
})

test('absNum só para geometria', () => {
  expect(absNum('-4.00')).toBe(4)
  expect(absNum('n/d')).toBeNull()
  expect(absNum(null)).toBeNull()
})

test('rondas por ordem natural', () => {
  expect(sortRounds(['25/10', '25/2', '24/3', '25/2'])).toEqual(['24/3', '25/2', '25/10'])
})

test('roundDec arredonda texto decimal sem erros de vírgula flutuante', () => {
  expect(roundDec('5.88235294117647', 1)).toBe('5.9')
  expect(roundDec('1', 2)).toBe('1.00')
  expect(roundDec('1.005', 2)).toBe('1.01')
  expect(roundDec('-11.7647', 1)).toBe('-11.8')
  expect(roundDec('9.96', 1)).toBe('10.0')
  expect(roundDec('-0.04', 1)).toBe('0.0')
  expect(roundDec(null, 1)).toBeNull()
})

test('shownValue mostra o operador de um valor censurado', () => {
  expect(shownValue({ operator: '<', value_numeric: '0.50' })).toBe('<0,50')
  expect(shownValue({ operator: '=', value_numeric: '5.30' })).toBe('5,30')
})

test('literal ausente, sinal explícito e nome sem notas internas', () => {
  expect([lit('-'), lit('<0.1'), lit('0.0'), lit('-0.5')]).toEqual(['—', '<0,1', '0,0', '−0,5'])
  expect([signed('1.9'), signed('-1.9'), signed('0.0'), signed(null)]).toEqual(['+1,9', '−1,9', '0,0', '—'])
  expect(shortName('RDW-CV (componente do hemograma 503; confirmado pela tabela de ETa)')).toBe('RDW-CV')
  expect(shortName('Proteína C Reactiva; no L13 o reagente é hs (CRPHS)')).toBe('Proteína C Reactiva')
  expect(shortName('Lipoproteína a - Lp(a)')).toBe('Lipoproteína a - Lp(a)')
  expect(shortName('Troponina T - cTnT (hs)')).toBe('Troponina T - cTnT (hs)')
})
