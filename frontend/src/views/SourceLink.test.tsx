import { render, screen } from '@testing-library/react'
import type { SourceDoc } from '../api'
import { SourceLink } from './SourceLink'

const doc: SourceDoc = { document_id: 4, nome: 'L2_01.pdf', sha256: 'a'.repeat(64), pagina: 7, estado: 'disponivel' }

test('abre o PDF na página do resultado, num separador novo', () => {
  render(<SourceLink doc={doc} />)
  const a = screen.getByRole('link', { name: 'Ver original (PDF, página 7)' })
  expect(a).toHaveAttribute('href', '/api/documentos/4/pdf#page=7')
  expect(a).toHaveAttribute('target', '_blank')
})

test.each([['em_falta', /não está no arquivo/], ['alterado', /foi alterado desde a importação/]] as const)('%s: diz o motivo e não oferece ligação', (estado, text) => {
  render(<SourceLink doc={{ ...doc, estado }} />)
  expect(screen.getByText(text)).toHaveTextContent('L2_01.pdf, página 7')
  expect(screen.queryByRole('link')).not.toBeInTheDocument()
})
