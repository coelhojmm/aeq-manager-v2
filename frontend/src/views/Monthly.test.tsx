import { render, screen } from '@testing-library/react'
import { vi } from 'vitest'
import { reportQuery } from '../api'
import { defaultRef, monthLabel } from '../format'
import { Monthly } from './Monthly'

afterEach(() => vi.restoreAllMocks())

test('rótulo do mês e parâmetros', () => {
  expect(monthLabel('2025-03')).toBe('março 2025')
  expect(reportQuery(2025, 'fora')).toBe('nao_avaliaveis=fora&ano=2025')
  expect(reportQuery(null, 'conforme')).toBe('nao_avaliaveis=conforme')
  expect(reportQuery(2026, 'fora', 2025)).toBe('nao_avaliaveis=fora&ano=2026&ano_referencia=2025')
  expect(defaultRef('25/4')).toBe(2025)
  expect(defaultRef('Ronda A')).toBeNull()
})

test('mostra denominador, percentagens e falhas por causa', async () => {
  const report = [{
    period: '2025-03', scheme_code: 'L2', reference_year: 2025, rounds: ['25/1'], total: 4, educativos: 0, nao_submetidas: 1,
    excluidas_ocorrencia: 0, por_avaliar: 0, nao_avaliaveis: 0, denominador: 3, conformes: 2, falha_metodo: 1,
    fora_criterio_administrativa: 0, fora_criterio_externa: 0, fora_criterio_indeterminada: 0,
    fora_criterio_por_classificar: 0, falhas_administrativas_sem_resultado: 1,
    pct_conformes: '66.7', pct_sem_falha_metodo: '66.7',
  }]
  const dates = [{ scheme_code: 'L2', round_label: '25/1', results: 4, treated_on: '2025-03-10', reference_year: 2025, set_by: 'JC', note: null, changes: 1 },
    { scheme_code: 'L2', round_label: '25/2', results: 0, treated_on: null, reference_year: null, set_by: null, note: null, changes: 0 }]
  vi.spyOn(globalThis, 'fetch').mockImplementation(async input =>
    new Response(JSON.stringify(String(input).startsWith('/api/datas-tratamento') ? dates : report), { status: 200 }))
  render(<Monthly me={{ utilizador: 'l', nome: 'L', perfil: 'leitura' }} />)
  expect(await screen.findByText('março 2025')).toBeInTheDocument()
  expect(screen.getAllByText('66,7%')).toHaveLength(2)
  expect(await screen.findByText('por tratar')).toBeInTheDocument()
  expect(screen.getByText(/1 ensaio\(s\) por tratar/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Guardar' })).toBeNull()
  expect(screen.getByText('por importar')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Exportar Excel' })).toHaveAttribute('href', expect.stringContaining('/api/relatorio.xlsx?'))
})
