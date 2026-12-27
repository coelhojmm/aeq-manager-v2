import { fireEvent, render, screen, within } from '@testing-library/react'
import { vi } from 'vitest'
import type { WorkList } from '../api'
import { row } from '../fixtures'
import { missingToClose } from '../taxonomy'
import { Records } from './Records'

const item = (over: Parameters<typeof row>[0], comments: string[] = []) => ({
  ...row(over), decisao_final_justificacao: null,
  comentarios: comments.map((texto, i) => ({ tipo: 'comentario' as const, id: i + 1, texto, autor: 'jc', em: '2025-01-10T10:00:00Z' })),
})
const base = { opened_at: '2026-12-15T10:00:00Z', opened_by: 'jc', subcategory: null, accoes: [], rondas_seguintes: [] }
const work: WorkList = {
  resultados: [
    item({ result_key_id: 1, outcome: 'falha', treatment: 'por_tratar' }, ['Visto, falta a causa']),
    item({ result_key_id: 2, scheme_code: 'L77', analyte_name: 'Leucócitos', round_label: '25/6', outcome: 'falha', treatment: 'aguarda_ronda' }),
    item({ result_key_id: 3, scheme_code: 'L77', analyte_name: 'Leucócitos', round_label: '25/6', sample_label: 'S002', outcome: 'falha', treatment: 'aguarda_ronda' }),
    item({ result_key_id: 4, analyte_name: 'HDL' }, ['Lote novo']),
  ],
  casos: [
    { ...base, id: 1, status: 'verificacao_eficacia', estado: 'aguarda_ronda', category: 'analítica/metodológica', root_cause: 'Deriva', result_key_ids: [2, 3], pendentes_fecho: ['nenhuma acção correctiva concluída'],
      rondas_seguintes: [{ programa: 'L77', ronda: '25/9', resultados: 2, aceitaveis: 2, falhas: 0 }] },
    { ...base, id: 2, status: 'fechado', estado: 'tratada', category: 'administrativa/processual', description: 'Não enviado', scheme_code: 'L2', round_label: '25/4', result_key_ids: [], pendentes_fecho: [] },
  ],
}
const onTreat = vi.fn()
const show = (perfil: 'leitura' | 'tecnico' = 'tecnico') => {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response('[]', { status: 200 }))
  render(<Records me={{ utilizador: 't', nome: 'T', perfil }} work={work} schemes={[{ id: 1, code: 'L2', name: 'Lipids', provider: 'LQ', rounds: 1, results: 1 }]} scheme="L2" rows={[row()]}
    onScheme={() => {}} onChanged={() => {}} onTreat={onTreat} />)
}
const list = () => within(screen.getByRole('region', { name: 'Lista de tratamento' }))
afterEach(() => vi.restoreAllMocks())

test('uma lista por estado; comentar não tira a falha de «Por tratar»', () => {
  show()
  expect(screen.getByRole('button', { name: 'Por tratar (1)' })).toHaveAttribute('aria-pressed', 'true')
  expect(list().getByText('Visto, falta a causa')).toBeInTheDocument()
  fireEvent.click(list().getByRole('button', { name: /^Tratar: Colesterol total/ }))
  expect(onTreat).toHaveBeenCalledWith(1)
})

test('resultados do mesmo caso ficam numa linha, com a ronda seguinte e o que falta', () => {
  show()
  fireEvent.click(screen.getByRole('button', { name: 'Aguardam próxima ronda (1)' }))
  expect(list().getAllByRole('row')).toHaveLength(2) // cabeçalho + 1
  expect(list().getByText(/e mais 1 resultado/)).toBeInTheDocument()
  expect(list().getByText('25/9: 2 de 2 aceitáveis')).toBeInTheDocument()
  expect(list().getByText('nenhuma acção correctiva concluída')).toBeInTheDocument()
})

test('concluídas incluem casos sem resultado; comentados incluem aceitáveis; a pesquisa filtra', () => {
  show()
  fireEvent.click(screen.getByRole('button', { name: 'Concluídas (1)' }))
  expect(list().getAllByText('Não enviado').length).toBeGreaterThan(0)
  fireEvent.click(screen.getByRole('button', { name: 'Só comentados (1)' }))
  expect(list().getByText('Lote novo')).toBeInTheDocument()
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'leucocitos' } })
  expect(screen.getByRole('button', { name: 'Só comentados (0)' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Aguardam próxima ronda (1)' })).toBeInTheDocument()
})

test('ocorrências do ensaio: só quem escreve tem formulários', async () => {
  show('leitura')
  fireEvent.click(screen.getByRole('button', { name: 'Ocorrências do ensaio' }))
  expect(await screen.findByText('Ocorrências e comentários do ensaio')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Registar' })).toBeNull()
  expect(screen.queryByText('Falha administrativa sem resultado')).toBeNull()
})

test('missingToClose segue as regras de fecho', () => {
  const f = { category: '', root_cause: '', patient_impact: '' }
  expect(missingToClose(f, [])).toEqual(['escolher a categoria'])
  expect(missingToClose({ ...f, category: 'indeterminada' }, [])).toEqual([])
  expect(missingToClose({ ...f, category: 'externa ao laboratório' }, [])).toEqual(['escrever a causa provável'])
  const a = { category: 'analítica/metodológica', root_cause: 'x', patient_impact: 'y' }
  expect(missingToClose(a, [{ kind: 'correctiva', done_at: null }])).toEqual(['ter uma acção correctiva concluída'])
  expect(missingToClose(a, [{ kind: 'correctiva', done_at: '2026-12-18' }])).toEqual([])
})
