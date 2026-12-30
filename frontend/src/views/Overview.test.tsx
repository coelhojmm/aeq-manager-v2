import { fireEvent, render, screen, within } from '@testing-library/react'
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
  expect(body.map(r => within(r).getAllByRole('cell')[0].textContent)).toEqual(['L32', 'L77'])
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
  expect(container.querySelectorAll('g:not([data-band]) > .pt')).toHaveLength(1)
  expect(screen.getByText(/^Sem SDI válido \(2\)/)).toBeInTheDocument()
  expect(screen.getByText(/^Fora do gráfico \(1\)/)).toBeInTheDocument()
  expect(container.querySelectorAll('.tick-x').length).toBeLessThanOrEqual(9)
})
