// Pesquisa de analito no cabeçalho, em todos os menus (pedido de auditorias, 22/12/2026).
// Padrão combobox com lista (WAI-ARIA APG): setas, Enter, Esc; «/» leva à caixa.
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { api, type SearchIndex } from '../api'
import { OUTCOME, shortName } from '../format'
import { searchAnalytes } from '../search'

export function AnalyteSearch({ onPick, version = 0 }: { onPick: (code: number) => void; version?: number }) {
  const [index, setIndex] = useState<SearchIndex | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [text, setText] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const input = useRef<HTMLInputElement>(null)
  const list = useRef<HTMLDivElement>(null)

  useEffect(() => {
    let live = true
    api.searchIndex().then(i => { if (live) { setIndex(i); setError(null) } })
      .catch(e => { if (live) setError(e instanceof Error ? e.message : String(e)) })
    return () => { live = false }
  }, [version])

  // «/» foca a pesquisa, excepto quando já se está a escrever noutro campo.
  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      const t = e.target as HTMLElement | null
      if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey || t?.closest?.('input, textarea, select, [contenteditable="true"]')) return
      e.preventDefault()
      input.current?.focus()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const { hits, enrolled } = useMemo(
    () => (index ? searchAnalytes(index, text) : { hits: [], enrolled: [] }), [index, text])
  const current = Math.min(active, Math.max(0, hits.length - 1))

  useEffect(() => {
    if (open) list.current?.querySelector('[aria-selected="true"]')?.scrollIntoView?.({ block: 'nearest' })
  }, [open, current])

  function pick(code: number) {
    setText(''); setActive(0); setOpen(false)
    input.current?.blur()
    onPick(code)
  }
  function onKeyDown(e: KeyboardEvent) {
    if (e.key === 'Escape') { setOpen(false); return }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      if (!open) setOpen(true)
      else if (hits.length) setActive((current + (e.key === 'ArrowDown' ? 1 : -1) + hits.length) % hits.length)
    } else if (e.key === 'Enter' && open && hits[current]) {
      e.preventDefault()
      pick(hits[current].code)
    }
  }

  return (
    <div className="find">
      <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="#5b616b" strokeWidth="2" aria-hidden="true">
        <circle cx="7.5" cy="7.5" r="5.5" /><path d="M12 12l4.5 4.5" />
      </svg>
      <input ref={input} type="text" role="combobox" aria-expanded={open} aria-controls="analyte-list" aria-autocomplete="list"
        aria-activedescendant={open && hits.length ? `analyte-op-${current}` : undefined}
        aria-label="Procurar analito por nome, sigla ou código Edeia" placeholder="Procurar analito: nome, sigla ou código"
        autoComplete="off" spellCheck={false} value={text}
        onChange={e => { setText(e.target.value); setActive(0); setOpen(true) }}
        onFocus={() => setOpen(true)} onClick={() => setOpen(true)} onBlur={() => setOpen(false)} onKeyDown={onKeyDown} />
      <kbd aria-hidden="true">/</kbd>
      {open && (
        // preventDefault: o clique na lista não tira o foco da caixa antes de escolher.
        <div className="find-list" ref={list} onMouseDown={e => e.preventDefault()}>
          <div role="listbox" id="analyte-list" aria-label="Analitos encontrados">
            {hits.map((a, i) => (
              <div key={a.code} id={`analyte-op-${i}`} role="option" aria-selected={i === current} className={`find-op ${i === current ? 'on' : ''}`} onClick={() => pick(a.code)}>
                <b>{shortName(a.name)}</b><span className="muted num">Edeia {a.code}</span>
                <span className="muted">{a.sigla}</span>
                <span className="muted">{a.programas.join(' · ')}{a.ultima && <> · <i className={`dot ${OUTCOME[a.ultima.decisao].cls}`} />{a.ultima.ronda} {OUTCOME[a.ultima.decisao].label.toLowerCase()}</>}</span>
              </div>
            ))}
          </div>
          {enrolled.length > 0 && <div className="find-h">Inscritos num programa, sem resultados importados</div>}
          {enrolled.map(a => (
            <div key={a.code} className="find-op off">
              <span>{a.name}</span><span className="muted num">Edeia {a.code}</span><span className="muted">{a.programas.join(' · ')}</span>
            </div>
          ))}
          {error ? <div className="find-op off err" role="alert">{error}</div>
            : index === null ? <div className="find-op off">A carregar…</div>
              : hits.length + enrolled.length === 0 && <div className="find-op off" role="status">Nenhum analito encontrado no catálogo de AEQ.</div>}
        </div>
      )}
    </div>
  )
}
