import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { api, treatments, type Me, type ResultRow, type TreatmentDate } from '../api'
import { row } from '../fixtures'
import { Analyte, AnalyteDetail } from './Analyte'

const date = (scheme_code: string, round_label: string, treated_on: string | null): TreatmentDate =>
  ({ scheme_code, round_label, treated_on, results: 2, reference_year: 2025, set_by: null, note: null, changes: 0 })

const show = (rows: ResultRow[], onTreat?: (id: number) => void, dates: TreatmentDate[] = []) =>
  render(<AnalyteDetail rows={rows} dates={dates} me={{} as Me} onChanged={() => {}} onTreat={onTreat} />)
const table = () => screen.getByRole('table', { name: 'Resultados do analito' })
const cards = () => screen.getAllByRole('article').map(a => a.getAttribute('aria-label'))
const texts = () => within(table()).getAllByRole('row').slice(1).map(r => within(r).getAllByRole('cell').map(c => c.textContent))

test('N, SDI e BIAS% são os do grupo usado como alvo', () => {
  const metrics_literal = { peer: { n: '7', x: '5.20' }, all: { n: '90', x: '5.25' } }
  show([
    row({ instrument: 'CRL-511', bias_pct: '-1.90', sdi: '-0.50' }),
    row({ instrument: 'CRL-511', result_key_id: 2, sample_label: 'S002', decision_group: 'todos', decision_target: '5.25', group_n: 90, metrics_literal,
      bias_pct: '3.21', bias_origin: 'calculado', sdi: '0.504', sdi_origin: 'calculado' }),
  ])
  expect(within(table()).getAllByRole('columnheader').map(h => h.textContent))
    .toEqual(['Ronda', 'Amostra', 'Equip.', 'Lab.', 'Alvo', 'Grupo', 'N', 'SDI', 'BIAS%', 'Decisão'])
  expect(texts()).toEqual([
    ['25/1', 'S001', 'CRL-511', '5,30', '5,20', 'peer', '25', '−0,50', '−1,90', 'Aceitável'],
    ['25/1', 'S002', 'CRL-511', '5,30', '5,25', 'todos', '90', '+0,50c', '+3,2c', 'Aceitável'],
  ])
  expect(screen.getByText('Calculado pela aplicação')).toBeInTheDocument()
})

test('peer com n < 10 leva ◇; sem alvo, SDI e BIAS% ficam «—» e não zero', () => {
  show([
    row({ decision_group: null, group_n: 6, metrics_literal: { peer: { n: '6', x: '5.20' } } }),
    row({ result_key_id: 2, sample_label: 'S002', decision_group: null, target_numeric: null, group_n: 1, outcome: 'nao_avaliavel',
      bias_pct: null, bias_origin: null, sdi: null, sdi_origin: null, metrics_literal: { peer: { n: '1', x: '-' } } }),
  ])
  expect(texts()[0].slice(3, 6)).toEqual(['◇5,20', 'peer', '6'])
  expect(texts()[1].slice(3, 8)).toEqual(['—', '—', '1', '—', '—'])
})

test('linha mais grossa só na passagem de uma ronda para a seguinte', () => {
  show([row(), row({ result_key_id: 2, sample_label: 'S002' }), row({ result_key_id: 3, round_label: '25/2' }), row({ result_key_id: 4, round_label: '25/2', sample_label: 'S002' })])
  expect(within(table()).getAllByRole('row').slice(1).map(r => r.className)).toEqual(['', 'round-end', '', ''])
})

test('Equip. omite a marca «cobas» e guarda o texto do relatório na dica', () => {
  show([row({ instrument_declared: 'cobas e801', instrument_reported: 'cobas e801' })])
  expect(texts()[0][2]).toBe('e801')
  expect(within(table()).getByTitle('No relatório: cobas e801')).toBeInTheDocument()
})

test('a tabela mostra o estado do tratamento e abre a página do resultado; os aceitáveis comentam-se', () => {
  const onTreat = vi.fn()
  show([row({ outcome: 'avaliacao_tecnica', treatment: 'por_tratar' }), row({ result_key_id: 2, sample_label: 'S002', comment_count: 2 }), row({ result_key_id: 3, sample_label: 'S003' })], onTreat)
  const table = within(screen.getByRole('table', { name: 'Resultados do analito' }))
  expect(table.getByText('Aval. técnica')).toBeInTheDocument()
  expect(table.getByText('Por tratar')).toBeInTheDocument()
  expect(table.getByRole('button', { name: /^Comentar: 25\/1 S003/ })).toBeInTheDocument()
  fireEvent.click(table.getByRole('button', { name: /^2 coment\.: 25\/1 S002/ }))
  expect(onTreat).toHaveBeenCalledWith(2)
})

const five = ['25/1', '25/2', '25/3', '25/10', '25/11'].map((round_label, i) =>
  row({ result_key_id: i + 1, round_label, outcome: i === 1 ? 'falha' : 'aceitavel' }))
const fiveDates = five.map((r, i) => date('L2', r.round_label, `2025-0${i + 1}-10`))

test('mostra as 3 últimas rondas e avisa que ficou uma falha de fora', () => {
  show(five, undefined, fiveDates)
  expect(cards()).toEqual(['L2 25/11', 'L2 25/10', 'L2 25/3'])
  expect(screen.getByText(/falha: L2 25\/2/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Comprovativo PDF destas rondas' }))
    .toHaveAttribute('href', '/api/relatorio-periodo.pdf?desde=2025-03-10&ate=2025-05-10&programa=L2&analito=8')
  fireEvent.click(screen.getByRole('button', { name: 'Mostrar todas' }))
  expect(cards()).toHaveLength(5)
  expect(screen.queryByText(/Fora desta selecção/)).not.toBeInTheDocument()
})

test('avaliação técnica concluída mostra a decisão final e deixa de contar como pendente', () => {
  show([row({ outcome: 'avaliacao_tecnica', final_outcome: 'aceitavel' })])
  expect(within(screen.getByRole('article')).getByText('Aceitável')).toBeInTheDocument()
})

test('vários programas: junta as rondas, assinala a mudança de unidade e filtra', () => {
  show([
    row({ unit: 'mg/l', round_label: '25/4' }),
    row({ result_key_id: 2, scheme_code: 'L2.1', unit: 'nmol/l', round_label: '26/1' }),
  ], undefined, [date('L2', '25/4', '2025-12-20'), date('L2.1', '26/1', '2026-03-26'), date('L2.1', '26/2', null)])
  expect(cards()).toEqual(['L2.1 26/1', 'L2 25/4'])
  expect(screen.getByText(/A unidade mudou entre rondas \(nmol\/l e mg\/l\)/)).toBeInTheDocument()
  expect(screen.getByText(/rondas mais recentes sem resultado deste analito: 26\/2/)).toBeInTheDocument()
  expect(within(table()).getByRole('columnheader', { name: 'Prog.' })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'L2' }))
  expect(cards()).toEqual(['L2 25/4'])
  expect(screen.queryByText(/A unidade mudou/)).not.toBeInTheDocument()
})

test('sem data de tratamento não há comprovativo e o motivo é dito', () => {
  show([row()])
  expect(screen.getByRole('button', { name: 'Comprovativo PDF' })).toBeDisabled()
  expect(screen.getByText(/Sem data de tratamento, por isso fora do comprovativo: L2 25\/1/)).toBeInTheDocument()
})

test('ao trocar de analito nunca mostra os dados do anterior', async () => {
  vi.spyOn(treatments, 'list').mockResolvedValue([])
  const get = vi.spyOn(api, 'analyteResults').mockImplementation(c =>
    c === 8 ? Promise.resolve([row()]) : new Promise<ResultRow[]>(() => {}))
  const props = { me: {} as Me, onChanged: () => {} }
  const { rerender } = render(<Analyte analyte={8} {...props} />)
  await waitFor(() => expect(screen.getByRole('heading', { name: 'Colesterol total' })).toBeInTheDocument())
  rerender(<Analyte analyte={9} {...props} />)
  expect(screen.queryByRole('heading', { name: 'Colesterol total' })).not.toBeInTheDocument()
  expect(screen.getByText('A carregar…')).toBeInTheDocument()
  expect(get).toHaveBeenLastCalledWith(9)
  vi.restoreAllMocks()
})

test('vindo de uma ronda antiga, mostra as rondas necessárias para a incluir e assinala-a', () => {
  render(<AnalyteDetail rows={five} dates={fiveDates} origin={{ id: 2, scheme: 'L2', round: '25/2' }} me={{} as Me} onChanged={() => {}} />)
  expect(cards()).toHaveLength(5)
  expect(within(screen.getByRole('article', { name: 'L2 25/2' })).getByText('origem')).toBeInTheDocument()
  expect(screen.getAllByText('origem')).toHaveLength(1)
})

test('comparação entre equipamentos: uma por programa, sem misturar rondas com o mesmo nome', () => {
  const xr = (scheme_code: string, sample_label: string, insts: number[], base: number) => insts.map((n, i) =>
    row({ result_key_id: base + i, scheme_code, sample_label, round_label: '25/3', instrument: `CRL-51${n}`, value_numeric: String(8 + i) }))
  show([...xr('L77', 'S001', [1, 2, 3], 1), ...xr('L32', 'S004', [3, 4, 5], 10)])
  expect(screen.getByRole('heading', { name: 'Programa L77' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Programa L32' })).toBeInTheDocument()
  // Cada tabela só tem as colunas dos equipamentos com valores nesse programa.
  const heads = screen.getAllByRole('table').filter(t => within(t).queryByText('Amplitude %'))
    .map(t => within(t).getAllByRole('columnheader').map(h => h.textContent).filter(h => h?.startsWith('CRL')))
  expect(heads).toEqual(expect.arrayContaining([['CRL-511', 'CRL-512', 'CRL-513'], ['CRL-513', 'CRL-514', 'CRL-515']]))
  expect(heads).toHaveLength(2)
})
