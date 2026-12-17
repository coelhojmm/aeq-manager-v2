import { row } from '../fixtures'
import { scatterPoints } from './geometry'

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
