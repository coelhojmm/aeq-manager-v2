import { fireEvent, render, screen, within } from '@testing-library/react'
import { vi } from 'vitest'
import type { HeatCell } from '../api'
import { cellText, level } from '../charts/heat'
import { AnnualHeatmap, GlobalHeatmap } from './Heatmap'

const cell = (over: Partial<NonNullable<HeatCell>> = {}): NonNullable<HeatCell> => ({
  n: 8, falhas: 0, taxa_pct: '0.0', ic95_pct: ['0.0', '32.4'], pendentes: 0, nao_avaliaveis: 0, outros_fora: 0, nao_imputaveis: 0,
  bias_eta_mediana: '0.20', bias_eta_max: '0.40', amostras_repetidas: false, resultados_falha: [], ...over,
})
const failed = cell({
  falhas: 3, taxa_pct: '37.5', ic95_pct: ['13.7', '69.4'], bias_eta_mediana: '0.60', bias_eta_max: '5.36',
  resultados_falha: [{ result_key_id: 77, analito: 'Leucócitos', programa: 'L77', ronda: '25/3', amostra: 'S001', equipamento: 'CRL-511', bias_pct: '-35.80', eta_pct: '7.7', sdi: '-8.29', causa: null }],
})
const pending = cell({ n: 0, taxa_pct: null, ic95_pct: null, pendentes: 4, bias_eta_mediana: null, bias_eta_max: null })
const q = { desde: '2025-01-01', ate: '2025-12-31', programas: [] }
const glob = {
  versao: 'mapa-calor/1', ...q, colunas: ['e801 (modelo declarado)', 'CRL-511'], total: failed, analitos_avaliados: 1, analitos_com_falha: 1, ensaios_sem_data_tratamento: [],
  subareas: [
    { subarea: 'Hematologia', total: failed, celulas: [null, failed], analitos: [{ codigo_edeia: 368, analito: 'Leucócitos', programas: ['L77'], total: failed, celulas: [null, failed] }] },
    { subarea: 'Imunologia', total: pending, celulas: [pending, null], analitos: [{ codigo_edeia: 2643, analito: 'Troponina I', programas: ['L13'], total: pending, celulas: [pending, null] }] },
  ],
}
const annual = {
  versao: 'mapa-calor/1', ensaio: 'L2', ensaios: [{ codigo: 'L2', programas: ['L2', 'L2.1'] }, { codigo: 'L77', programas: ['L77'] }],
  anos: [{ ano: 2025, rondas: ['25/1', '25/2'] }, { ano: 2026, rondas: ['26/1'] }], ensaios_sem_data_tratamento: [],
  linhas: [
    { codigo_edeia: 233, analito: 'Lp(a)', programa: 'L2.1', distinguir: true, unidades: ['nmol/l'], total: failed, celulas: [null, failed] },
    { codigo_edeia: 233, analito: 'Lp(a)', programa: 'L2', distinguir: true, unidades: ['mg/l'], total: cell(), celulas: [cell(), null] },
  ],
}
const serve = (body: unknown) => vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response(JSON.stringify(body), { status: 200 }))
afterEach(() => vi.restoreAllMocks())

test('classes de cor: limites, sem dados e fora do total', () => {
  expect(level(null, 'falhas')).toBeNull()
  expect(level(pending, 'falhas')).toBeNull()
  expect([[0, 8], [1, 10], [2, 8], [4, 8], [5, 8]].map(([falhas, n]) => level(cell({ falhas, n }), 'falhas'))).toEqual([0, 1, 2, 3, 4])
  expect(['0.25', '0.50', '0.75', '1.00', '1.01'].map(m => level(cell({ bias_eta_mediana: m }), 'eta'))).toEqual([0, 1, 2, 3, 4])
  expect(cellText(null, 'falhas').label).toBe('sem dados')
  expect(cellText(cell(), 'falhas').text).toBe('0/8')
})

test('visão global: detalhe da célula, abrir a falha, recolher subárea e consumo do ETa', async () => {
  serve(glob)
  const onTreat = vi.fn()
  render(<GlobalHeatmap q={q} onTreat={onTreat} />)
  expect(await screen.findByText(/3 falhas em 8 resultados avaliados \(37,5 %\), em 1 de 1 analitos/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Hematologia › L77 › Leucócitos › e801 (modelo declarado): sem dados' })).toHaveTextContent('–')
  expect(screen.getByRole('button', { name: /Troponina I › Total: 4 pendentes/ })).toHaveTextContent('4 pend.')
  fireEvent.click(screen.getByRole('button', { name: /Leucócitos › CRL-511: 3 falhas em 8/ }))
  const det = within(screen.getByRole('complementary', { name: 'Detalhe da célula' }))
  expect(det.getByText('13,7 a 69,4 %')).toBeInTheDocument()
  fireEvent.click(det.getByRole('button', { name: 'L77 25/3 S001' }))
  expect(onTreat).toHaveBeenCalledWith(77)
  fireEvent.click(screen.getByRole('button', { name: 'Consumo do ETa' }))
  expect(screen.getByRole('button', { name: /Leucócitos › CRL-511: mediana/ })).toHaveTextContent('0,60')
  fireEvent.click(screen.getByRole('button', { name: /Hematologia$/ }))
  expect(screen.queryByRole('rowheader', { name: 'Leucócitos' })).toBeNull()
})

test('evolução anual: séries separadas por programa e ano sem dados', async () => {
  const f = serve(annual)
  render(<AnnualHeatmap />)
  expect(await screen.findByRole('rowheader', { name: 'Lp(a) · L2.1 (nmol/l)' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Lp(a) · L2 (mg/l) › 2026: sem dados' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Lp(a) · L2 (mg/l) › 2025: 0 falhas em 8 avaliados' })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'L77' }))
  await vi.waitFor(() => expect(f).toHaveBeenLastCalledWith('/api/mapa-calor/anual?ensaio=L77', expect.anything()))
})
