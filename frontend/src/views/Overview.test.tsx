import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { row } from '../fixtures'
import { Overview } from './Overview'

const fail = (id: number, over = {}) => row({ result_key_id: id, outcome: 'falha', treatment: 'por_tratar', analyte_name: 'Leucócitos', scheme_code: 'L32', ...over })
const props = { round: null, onPick: () => {}, onTreat: () => {} }

test('programa sem pendentes: avisa dos que ficam escondidos e abre todos', () => {
  const l4 = row({ scheme_code: 'L4' })
  const onShowAll = vi.fn()
  render(<Overview {...props} rows={[l4]} all={[l4, fail(2), fail(3, { treatment: 'em_tratamento' })]} scheme="L4" onShowAll={onShowAll} />)
  expect(screen.getByRole('status')).toHaveTextContent('Nada por concluir em L4. Fora desta selecção: 1 por tratar · 1 em tratamento.')
  fireEvent.click(screen.getByRole('button', { name: 'Ver todos os programas' }))
  expect(onShowAll).toHaveBeenCalledOnce()
})

test('todos os programas: lista tudo com o programa, sem aviso; rondas iguais de programas diferentes contam à parte', () => {
  const rows = [fail(2), fail(3, { scheme_code: 'L77' }), fail(4, { treatment: 'tratada' })]
  render(<Overview {...props} rows={rows} all={rows} scheme={null} onShowAll={() => {}} />)
  const body = screen.getAllByRole('row').slice(1)
  expect(body.map(r => within(r).getAllByRole('cell')[0].textContent)).toEqual(['L32 25/1', 'L77 25/1'])
  expect(screen.queryByRole('status')).toBeNull()
  expect(screen.getByText(/^2 ronda\(s\)/)).toBeInTheDocument()
})

test('gráfico: sem SDI válido fica na faixa, com a cor da decisão, e os rótulos do eixo não passam de 9', () => {
  const { container } = render(<Overview {...props} scheme="L13" onShowAll={() => {}} all={[]} rows={[
    row(),
    row({ result_key_id: 2, sdi: null, decision_group: null, outcome: 'avaliacao_tecnica', bias_pct: '62.6', eta_pct: '10.0' }),
    row({ result_key_id: 3, sdi: '4.10', decision_group: null, outcome: 'avaliacao_tecnica' }), // publicado, mas n < 10
    row({ result_key_id: 4, bias_pct: null, outcome: 'nao_avaliavel' }),
  ]} />)
  expect(container.querySelectorAll('[data-band] .pt.warn')).toHaveLength(2)
  expect(container.querySelectorAll('.ptg:not([data-band]) > .pt')).toHaveLength(1)
  expect(screen.getByText(/^Sem SDI válido \(2\)/)).toBeInTheDocument()
  expect(screen.getByText(/^Fora do gráfico \(1\)/)).toBeInTheDocument()
  expect(container.querySelectorAll('.tick-x').length).toBeLessThanOrEqual(9)
})

test('lista: ronda mais recente primeiro (25/11 antes de 25/9) e um grupo por analito e ronda, sem perder resultados', () => {
  const rows = [
    fail(1, { round_label: '25/11' }), fail(2, { round_label: '25/9' }),
    fail(3, { scheme_code: 'L77', round_label: '26/1', instrument: 'CRL-511' }), fail(4, { scheme_code: 'L77', round_label: '26/1', instrument: 'CRL-512' }),
    fail(5, { scheme_code: 'L4', round_label: '26/1' }),
  ]
  render(<Overview {...props} rows={rows} all={rows} scheme={null} onShowAll={() => {}} />)
  const body = screen.getAllByRole('row').slice(1)
  expect(body.filter(r => r.querySelector('.grp')).map(r => r.querySelector('.grp')!.textContent)).toEqual(['L4 26/1', 'L77 26/1', 'L32 25/11', 'L32 25/9'])
  expect(body[1].querySelector('.grp')).toHaveAttribute('rowspan', '2')
  expect(screen.getAllByRole('button', { name: /^Tratar: L77 Leucócitos 26\/1 S001 CRL-51[12]/ })).toHaveLength(2)
})

test('gráfico por teclado: uma só paragem do Tab, setas do mais grave para o menos grave e Enter abre', () => {
  const onPick = vi.fn()
  const rows = [row({ analyte_name: 'Glucose' }), row({ result_key_id: 2, analyte_name: 'Lp(a)', outcome: 'avaliacao_tecnica', sdi: null }), fail(3, { bias_pct: '18.0', sdi: '4.0' })]
  const { container } = render(<Overview {...props} onPick={onPick} rows={rows} all={rows} scheme={null} onShowAll={() => {}} />)
  const stops = container.querySelectorAll<SVGGElement>('.ptg[tabindex="0"]')
  expect(stops).toHaveLength(1)
  act(() => stops[0].focus())
  expect(document.activeElement).toHaveAccessibleName(/^Leucócitos · L32 25\/1 S001 · BIAS 18,0% .* · Falha$/)
  fireEvent.keyDown(document.activeElement!, { key: 'ArrowRight' })
  expect(document.activeElement).toHaveAccessibleName(/^Lp\(a\)/)
  fireEvent.keyDown(document.activeElement!, { key: 'End' })
  expect(document.activeElement).toHaveAccessibleName(/^Glucose/)
  fireEvent.keyDown(document.activeElement!, { key: 'ArrowRight' }) // no fim, fica onde está
  fireEvent.keyDown(document.activeElement!, { key: 'Enter' })
  expect(onPick).toHaveBeenCalledExactlyOnceWith(rows[0])
})
