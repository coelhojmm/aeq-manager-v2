import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { api, type SearchAnalyte } from '../api'
import { searchAnalytes } from '../search'
import { AnalyteSearch } from './AnalyteSearch'

const a = (code: number, name: string, sigla = '', nomes_organizador: string[] = []): SearchAnalyte =>
  ({ code, name, sigla, nomes_organizador, programas: ['L2'], ultima: { programa: 'L2', ronda: '25/1', decisao: 'aceitavel' } })
const index = {
  com_resultados: [a(2333, 'Outro'), a(368, 'Leucócitos', '', ['B -Leuk']), a(233, 'Lipoproteína a - Lp(a)'), a(20, 'Proteína C Reactiva', 'PCR')],
  sem_resultados: [{ code: '647', name: 'Ácido Valpróico', programas: ['L44'] }, { code: '1', name: 'Glicose', programas: ['I1'] }],
}
const names = (q: string) => searchAnalytes(index, q).hits.map(x => x.code)

test('procura sem acentos, por sigla, nome do organizador e código (exacto primeiro)', () => {
  expect(names('leucocitos')).toEqual([368])
  expect(names('leuk')).toEqual([368])
  expect(names('pcr')).toEqual([20])
  expect(names('233')).toEqual([233, 2333])
  expect(names('lp(a)')).toEqual([233])
  expect(searchAnalytes(index, 'lp').enrolled).toEqual([]) // «Valpróico» não começa por «lp»
})

test('teclado: «/» foca, setas e Enter escolhem, inscritos sem resultados são indicados', async () => {
  vi.spyOn(api, 'searchIndex').mockResolvedValue(index)
  const onPick = vi.fn()
  render(<AnalyteSearch onPick={onPick} />)
  const box = screen.getByRole('combobox')
  fireEvent.keyDown(document.body, { key: '/' })
  expect(box).toHaveFocus()
  await waitFor(() => expect(screen.getAllByRole('option')).toHaveLength(4))
  fireEvent.change(box, { target: { value: '233' } })
  fireEvent.keyDown(box, { key: 'ArrowDown' })
  expect(screen.getAllByRole('option')[1]).toHaveAttribute('aria-selected', 'true')
  fireEvent.keyDown(box, { key: 'Enter' })
  expect(onPick).toHaveBeenCalledWith(2333)
  fireEvent.change(box, { target: { value: 'glicose' } })
  expect(screen.queryAllByRole('option')).toHaveLength(0)
  expect(screen.getByText('Inscritos num programa, sem resultados importados')).toBeInTheDocument()
})
