import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { vi } from 'vitest'
import { periodQuery } from '../api'
import { PeriodReport } from './PeriodReport'

const rep = {
  titulo: 'Comprovativo de Avaliação Externa da Qualidade', nota: 'Fora do denominador: ...',
  primeira_pagina: [['Área', 'CORE'], ['   analíticas (causa confirmada)', '0']],
  resumo: {
    area: 'CORE', responsavel: 'José Coelho', elaborado_em: '2026-12-18', desde: '2025-01-01', ate: '2025-12-31',
    programas: [], analitos_filtro: ['beta-hCG total (185)'], resultados_avaliados: 6, analitos_avaliados: 1, aceitaveis: 5,
    falhas: 1, falhas_nao_imputaveis: 0, avaliacao_tecnica: 0, analitos_com_falha: 1, pct_falhas: '16.7',
    falhas_por_causa: { analiticas: 0, administrativas: 0, externas: 0, indeterminadas: 0, por_classificar: 1 },
    falhas_administrativas_sem_resultado: 0, nao_avaliaveis: 0, por_avaliar: 0, educativos: 0, nao_submetidos: 0,
    excluidos_ocorrencia: 0, ensaios_sem_data_tratamento: ['L77 25/3'], versao: 'relatorio-periodo/1',
  },
  resultados: [], documentos: [],
}

test('monta a query com vários programas e analitos', () => {
  const s = periodQuery({ desde: '2025-01-01', ate: '2025-12-31', programas: ['L2', 'L15'], analitos: [185, 4], responsavel: ' ' })
  expect(s).toBe('desde=2025-01-01&ate=2025-12-31&programa=L2&programa=L15&analito=185&analito=4')
})

test('pré-visualiza a primeira página, avisa ensaios sem data e liga a PDF/Excel', async () => {
  const fetchMock = vi.fn((url: string) => {
    const body = url.startsWith('/api/programas') ? [{ id: 1, code: 'L15', name: 'x', provider: 'LQ', rounds: 3, results: 1 }]
      : url.startsWith('/api/analitos-com-resultados') ? [{ code: 185, name: 'beta-hCG total', programas: ['L15'] }]
        : rep
    return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } }))
  })
  vi.stubGlobal('fetch', fetchMock)
  render(<PeriodReport me={{ utilizador: 'jc', nome: 'JC', perfil: 'tecnico' }} />)
  expect(await screen.findByText(/Comprovativo de Avaliação Externa da Qualidade/)).toBeInTheDocument()
  expect(screen.getByText('Responsável').parentElement).toHaveTextContent('José Coelho')
  expect(screen.getByText('16,7%')).toBeInTheDocument()
  expect(screen.getByRole('note')).toHaveTextContent('L77 25/3')
  fireEvent.change(screen.getByPlaceholderText(/parte do nome/), { target: { value: 'hcg' } })
  fireEvent.click(await screen.findByRole('button', { name: /beta-hCG total/ }))
  await waitFor(() => expect(screen.getByRole('link', { name: 'Exportar PDF' })).toHaveAttribute('href', expect.stringContaining('analito=185')))
  vi.unstubAllGlobals()
})
