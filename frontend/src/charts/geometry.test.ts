import { row } from '../fixtures'
import { etaOf, niceMax, scatterPoints, trianglePoints } from './geometry'

test('x = |BIAS| / ETa × 100 e y = |SDI|; sem ETa ou SDI fica de fora', () => {
  const pts = scatterPoints([
    row({ bias_pct: '-18.0', eta_pct: '9.0', sdi: '-4.00' }),
    row({ result_key_id: 2, eta_pct: null }),
    row({ result_key_id: 3, sdi: null }),
  ])
  expect(pts).toHaveLength(1)
  expect(pts[0].x).toBeCloseTo(200)
  expect(pts[0].y).toBe(4)
})

test('triângulo: x = alvo, y = resultado − alvo; ETa mais exigente', () => {
  const pts = trianglePoints([
    row({ value_numeric: '5.30', target_numeric: '5.00' }),
    row({ result_key_id: 2, target_numeric: null }),
  ])
  expect(pts).toHaveLength(1)
  expect(pts[0].x).toBe(5)
  expect(pts[0].y).toBeCloseTo(0.3)
  expect(etaOf([row({ eta_pct: '9.0' }), row({ eta_pct: '8.5' }), row({ eta_pct: null })])).toBe(8.5)
  expect(etaOf([row({ eta_pct: null })])).toBeNull()
})

test('niceMax', () => {
  expect(niceMax(7.3)).toBe(10)
  expect(niceMax(0.42)).toBe(0.5)
  expect(niceMax(130)).toBe(200)
  expect(niceMax(0)).toBe(1)
})

test('resultado censurado não é desenhado como ponto', () => {
  const rows = [row({ operator: '<', value_numeric: '0.50', bias_pct: '-90', sdi: '-47' })]
  expect(scatterPoints(rows)).toEqual([])
  expect(trianglePoints(rows)).toEqual([])
})

test('triângulo usa o alvo do grupo da decisão («todos» → média de todos os métodos)', () => {
  // L77 25/3 S001 CRL-511: peer n<10, decisão frente a «todos» (média 16,2), alvo peer 13,8.
  const pts = trianglePoints([
    row({ value_numeric: '10.4', target_numeric: '13.8', decision_target: '16.2', decision_group: 'todos' }),
  ])
  expect(pts[0].x).toBeCloseTo(16.2)
  expect(pts[0].y).toBeCloseTo(-5.8)
})
