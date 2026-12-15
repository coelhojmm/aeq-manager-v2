import { render, screen } from '@testing-library/react'
import { vi } from 'vitest'
import { reportQuery } from '../api'
import { monthLabel } from '../format'
import { Monthly } from './Monthly'

afterEach(() => vi.restoreAllMocks())

test('rótulo do mês e parâmetros', () => {
  expect(monthLabel('2025-03')).toBe('março 2025')
  expect(reportQuery(2025, 'fora')).toBe('nao_avaliaveis=fora&ano=2025')
  expect(reportQuery(null, 'conforme')).toBe('nao_avaliaveis=conforme')
})

test('mostra denominador, percentagens e falhas por causa', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify([{
    period: '2025-03', scheme_code: 'L2', rounds: ['25/1'], total: 4, educativos: 0, nao_submetidas: 1,
    excluidas_ocorrencia: 0, por_avaliar: 0, nao_avaliaveis: 0, denominador: 3, conformes: 2, falha_metodo: 1,
    fora_criterio_administrativa: 0, fora_criterio_externa: 0, fora_criterio_indeterminada: 0,
    fora_criterio_por_classificar: 0, falhas_administrativas_sem_resultado: 1,
    pct_conformes: '66.7', pct_sem_falha_metodo: '66.7',
  }]), { status: 200 }))
  render(<Monthly />)
  expect(await screen.findByText('março 2025')).toBeInTheDocument()
  expect(screen.getAllByText('66,7%')).toHaveLength(2)
  expect(screen.getByRole('link', { name: 'Exportar Excel' })).toHaveAttribute('href', expect.stringContaining('/api/relatorio.xlsx?'))
})
