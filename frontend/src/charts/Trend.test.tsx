import { render, screen } from '@testing-library/react'
import { Trend, type TrendPoint } from './Trend'

const p = (key: string, group: string, level: string, value: number, series?: string): TrendPoint =>
  ({ key, label: `${group} ${level}`, group, level, value, cls: 'r2', tip: `${group} ${level}`, ...(series ? { series, color: '#257de0' } : {}) })

function xOf(container: HTMLElement, idx: number): number {
  // Alvos de hover (círculos transparentes), pela ordem dos pontos.
  const hits = [...container.querySelectorAll('circle[fill="transparent"]')]
  return Number(hits[idx].getAttribute('cx'))
}

test('níveis da mesma ronda ficam alinhados (desvio pequeno) e a legenda mostra os níveis', () => {
  const pts = [p('a', '25/1', 'S001', 1), p('b', '25/1', 'S002', -1), p('c', '25/2', 'S001', 0.5), p('d', '25/2', 'S002', 2)]
  const { container } = render(<Trend points={pts} bands={[]} yLabel="SDI" ariaLabel="SDI" minAbs={3} />)
  const [a, b, c] = [0, 1, 2].map(i => xOf(container, i))
  expect(Math.abs(a - b)).toBeLessThan(20) // mesma ronda: lado a lado
  expect(c - a).toBeGreaterThan(100) // ronda seguinte: outra posição
  expect(screen.getByLabelText('Legenda dos níveis')).toHaveTextContent('S001S002')
  // Uma linha por nível (2 níveis → 2 polylines).
  expect(container.querySelectorAll('polyline').length).toBe(2)
  // Rótulos do eixo x: uma vez por ronda.
  expect(screen.getAllByText('25/1').length).toBe(1)
})

test('com vários equipamentos a legenda explica forma = nível e cor = equipamento', () => {
  const pts = [p('a', '25/1', 'S001', 1, 'CRL-511'), p('b', '25/1', 'S001', 2, 'CRL-512')]
  const { container } = render(<Trend points={pts} bands={[]} yLabel="BIAS" ariaLabel="BIAS" minAbs={3} />)
  expect(xOf(container, 0)).not.toBe(xOf(container, 1)) // não se sobrepõem
  expect(screen.getByText(/forma = nível · cor = equipamento/)).toBeInTheDocument()
})
