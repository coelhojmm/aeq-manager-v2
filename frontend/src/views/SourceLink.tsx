// «Ver original»: abre, num separador novo, o PDF de onde foi extraído o valor, na página certa.
// A página vai também em texto: nem todos os leitores respeitam «#page=» (ex.: iPhone e iPad).
import type { SourceDoc } from '../api'

export function SourceLink({ doc }: { doc?: SourceDoc }) {
  if (!doc) return null
  const page = doc.pagina === null ? '' : `, página ${doc.pagina}`
  if (doc.estado !== 'disponivel') {
    return (
      <div className="rep-warn">
        {doc.estado === 'em_falta'
          ? 'O PDF original não está no arquivo'
          : 'O PDF arquivado foi alterado desde a importação e por isso não é mostrado'}: {doc.nome}{page}.
      </div>
    )
  }
  return (
    <div className="muted">
      <a href={`/api/documentos/${doc.document_id}/pdf${doc.pagina === null ? '' : `#page=${doc.pagina}`}`} target="_blank" rel="noopener"
        title={`${doc.nome}\nSHA-256 ${doc.sha256}`}>Ver original (PDF{page})</a> · {doc.nome}
    </div>
  )
}
