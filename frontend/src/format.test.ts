import { absNum, dec, roundDec, shownValue, sortRounds } from './format'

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
