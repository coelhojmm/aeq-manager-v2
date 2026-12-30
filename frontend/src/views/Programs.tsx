// Página «Programas AEQ»: catálogo de organizadores, programas (= "ensaios") e inscrições
// anuais. Hierarquia (confirmada 16/12/2026): organizador > [centro gestor] > programa > ronda
// > amostra > analito > equipamento (módulo). Leitura para todos os perfis; edição só admin,
// sempre com motivo (fica no histórico). Nada se apaga: um programa desactiva-se e uma
// inscrição anual muda de estado.
import { useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  ApiError, catalog, type EnrolmentStatus, type EqaProvider, type EqaScheme, type EqaSchemeDetail,
  type Me, type SchemeFields,
} from '../api'
import { ReasonForm } from './Equipment'
import { Coverage } from './Coverage'

const ENROL: Record<EnrolmentStatus, { label: string; cls: string }> = {
  inscrito: { label: 'Inscrito', cls: 'ok' },
  a_confirmar: { label: 'A confirmar', cls: 'warn' },
  nao_inscrito: { label: 'Não inscrito', cls: 'na' },
}
const ACCR: Record<string, string> = { sim: 'Acreditado', parcial: 'Acreditado, com excepções', nao: 'Não acreditado' }
const FIELD: Record<string, string> = {
  '*': 'Criação', code: 'Código interno', org_code: 'Código do organizador', org_code_by_lab: 'Código atribuído pelo laboratório',
  distributor_code: 'Código no distribuidor', distributor: 'Distribuidor', name: 'Nome original', name_pt: 'Nome PT',
  name_short: 'Nome curto', language: 'Língua', group_name: 'Grupo do organizador', area: 'Área',
  rounds_per_year: 'Ensaios por ano', rounds_text: 'Ensaios por ano (texto)', samples_text: 'Amostras',
  parameters_text: 'Parâmetros', examinations_en: 'Parâmetros (organizador)', accreditation: 'Acreditação',
  accreditation_text: 'Acreditação (texto)', results_per_set: 'Resultados por conjunto', eqa3: 'EQA 3',
  poct: 'POCT', notes: 'Notas', responsible: 'Responsável', website: 'Website', legend_mark: 'Marca da lista',
  source_text: 'Fontes', centre: 'Centro', centre_inferred: 'Centro deduzido', centre_note: 'Nota do centro',
  active: 'Activo',
}
const when = (s: string) => new Date(s).toLocaleString('pt-PT', { dateStyle: 'short', timeStyle: 'short' })
const title = (s: Pick<EqaScheme, 'name' | 'name_pt'>) => s.name_pt ?? s.name
const orgCode = (s: Pick<EqaScheme, 'org_code' | 'distributor_code'>) => s.distributor_code ?? s.org_code ?? '—'

type Filter = 'todos' | 'inscritos' | 'a_confirmar' | 'sem_codigo'

/** Ano de inscrição mais recente presente no catálogo (ex.: 2027). */
function latestYear(list: EqaScheme[]): number | null {
  const ys = list.flatMap(s => (s.enrolments ?? []).map(e => e.year))
  return ys.length ? Math.max(...ys) : null
}

function EnrolBadge({ s, year }: { s: EqaScheme; year: number | null }) {
  const e = s.enrolments?.find(x => x.year === year)
  if (!e) return <span className="b na">Sem inscrição{year ? ` ${year}` : ''}</span>
  return <span className={`b ${ENROL[e.status].cls}`}>{ENROL[e.status].label}{year ? ` ${year}` : ''}</span>
}

export function Programs({ me }: { me: Me }) {
  const [tab, setTab] = useState<'catalogo' | 'cobertura'>('catalogo')
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div role="group" aria-label="Secção" style={{ display: 'flex' }}>
        <button className={`seg ${tab === 'catalogo' ? 'on' : ''}`} onClick={() => setTab('catalogo')}>Catálogo</button>
        <button className={`seg ${tab === 'cobertura' ? 'on' : ''}`} onClick={() => setTab('cobertura')}>Cobertura de critérios</button>
      </div>
      {tab === 'catalogo' ? <Catalog me={me} /> : <Coverage />}
    </div>
  )
}

function Catalog({ me }: { me: Me }) {
  const admin = me.perfil === 'admin'
  const [list, setList] = useState<EqaScheme[]>([])
  const [providers, setProviders] = useState<EqaProvider[]>([])
  const [org, setOrg] = useState<string>('')
  const [filter, setFilter] = useState<Filter>('todos')
  const [inactive, setInactive] = useState(false)
  const [q, setQ] = useState('')
  const [sel, setSel] = useState<number | 'new' | null>(null)
  const [reload, setReload] = useState(0)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    Promise.all([catalog.schemes(), catalog.providers()])
      .then(([s, p]) => { if (live) { setList(s); setProviders(p) } })
      .catch(e => setError(String(e.message ?? e)))
    return () => { live = false }
  }, [reload])

  const year = useMemo(() => latestYear(list), [list])
  const active = useMemo(() => list.filter(s => s.active), [list])
  const kpi = useMemo(() => {
    const st = (s: EqaScheme) => s.enrolments?.find(e => e.year === year)?.status
    const lq = active.filter(s => s.provider === 'LABQUALITY')
    return {
      providers: new Set(active.map(s => s.provider)).size,
      distributors: providers.filter(p => p.distributed > 0),
      total: active.length,
      enrolled: active.filter(s => st(s) === 'inscrito').length,
      pending: active.filter(s => st(s) === 'a_confirmar').length,
      noCode: active.filter(s => !s.code).length,
      withResults: active.filter(s => (s.results ?? 0) > 0).length,
      accredited: active.filter(s => s.accreditation === 'sim' || s.accreditation === 'parcial').length,
      accrKnown: active.filter(s => s.accreditation !== null).length,
      lq: lq.length,
    }
  }, [active, providers, year])

  const byProvider = useMemo(() => {
    const m = new Map<string, { name: string; n: number }>()
    for (const s of active) m.set(s.provider, { name: s.provider_name, n: (m.get(s.provider)?.n ?? 0) + 1 })
    return [...m.entries()].sort((a, b) => b[1].n - a[1].n)
  }, [active])

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase()
    const nat = (a: string | null, b: string | null) => (a ?? '\uffff').localeCompare(b ?? '\uffff', 'pt', { numeric: true })
    return list.filter(s => {
      if (!inactive && !s.active) return false
      if (org && s.provider !== org) return false
      const st = s.enrolments?.find(e => e.year === year)?.status
      if (filter === 'inscritos' && st !== 'inscrito') return false
      if (filter === 'a_confirmar' && st !== 'a_confirmar') return false
      if (filter === 'sem_codigo' && s.code) return false
      return !needle || [s.code, s.org_code, s.distributor_code, s.name, s.name_pt, s.name_short, s.group_name, s.area, s.centre]
        .some(v => v?.toLowerCase().includes(needle))
    }).sort((a, b) => a.provider_name.localeCompare(b.provider_name, 'pt') || nat(a.code, b.code) || nat(a.org_code, b.org_code))
  }, [list, org, filter, inactive, q, year])

  const changed = () => setReload(x => x + 1)
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div className="kpis">
        <div className="card kpi"><div className="muted">Organizadores</div><div className="v num">{kpi.providers}</div>
          <div className="muted">{kpi.distributors.map(p => `${p.name} distribui ${p.distributed}`).join(' · ') || '—'}</div></div>
        <div className="card kpi"><div className="muted">Programas no catálogo</div><div className="v num">{kpi.total}</div>
          <div className="muted">{kpi.withResults} com resultados importados</div></div>
        <div className="card kpi"><div className="muted">Inscritos {year ?? ''}</div><div className="v num">{kpi.enrolled}</div>
          <div className="muted">{kpi.pending} a confirmar</div></div>
        <div className="card kpi"><div className="muted">Sem código interno</div><div className="v num">{kpi.noCode}</div>
          <div className="muted">a fornecer pelo laboratório</div></div>
        <div className="card kpi"><div className="muted">Acreditados ISO/IEC 17043</div><div className="v num">{kpi.accredited}</div>
          <div className="muted">de {kpi.accrKnown} com informação; restantes por verificar</div></div>
      </div>
      <div className={sel === null ? '' : 'split'}>
        <section className="card" aria-label="Programas AEQ">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
            <h2>Programas AEQ</h2>
            {admin && <button className="btn" onClick={() => setSel('new')}>Novo programa</button>}
          </div>
          <div role="group" aria-label="Organizador" style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            <button className={`seg ${org === '' ? 'on' : ''}`} style={{ borderRadius: 999 }} onClick={() => setOrg('')}>Todos <span className="num">{active.length}</span></button>
            {byProvider.map(([code, { name, n }]) => (
              <button key={code} className={`seg ${org === code ? 'on' : ''}`} style={{ borderRadius: 999 }} onClick={() => setOrg(code)}>
                {name} <span className="num">{n}</span>
              </button>
            ))}
          </div>
          <div className="toolbar">
            <input className="in" type="search" placeholder="Pesquisar código, nome, grupo, área…" aria-label="Pesquisar" value={q} onChange={e => setQ(e.target.value)} style={{ flex: '1 1 260px' }} />
            <select className="in" aria-label="Filtro" value={filter} onChange={e => setFilter(e.target.value as Filter)}>
              <option value="todos">Todos os estados</option>
              <option value="inscritos">Inscritos {year ?? ''}</option>
              <option value="a_confirmar">Inscrição a confirmar</option>
              <option value="sem_codigo">Sem código interno</option>
            </select>
            <label style={{ display: 'flex', gap: 6, alignItems: 'center', fontSize: '.8125rem' }}>
              <input type="checkbox" checked={inactive} onChange={e => setInactive(e.target.checked)} /> Mostrar inactivos
            </label>
          </div>
          {error && <div className="err" role="alert">{error}</div>}
          <div className="muted">{shown.length} de {list.length} programas{sel === null ? ' · clique numa linha para ver a hierarquia, as inscrições e o histórico' : ''}</div>
          <div className="scroll">
            <table className="t">
              <thead><tr><th>Interno</th><th>Código</th><th>Programa</th><th>Organizador · grupo</th><th className="r">/ano</th><th className="r">Analitos</th><th>Estado</th></tr></thead>
              <tbody>
                {shown.map(s => (
                  <tr key={s.id} className={`click ${sel === s.id ? 'sel' : ''}`} onClick={() => setSel(s.id)}
                    tabIndex={0} onKeyDown={k => { if (k.key === 'Enter') setSel(s.id) }} style={s.active ? undefined : { opacity: .55 }}>
                    <td style={{ whiteSpace: 'nowrap' }}>{s.code ? <span className="mono" style={{ fontWeight: 600 }}>{s.code}</span> : <span className="chip none" title="Código interno a fornecer">a fornecer</span>}</td>
                    <td className="mono" style={{ whiteSpace: 'nowrap' }}>{orgCode(s)}{s.org_code_by_lab && <span className="dim" title="Código atribuído pelo laboratório (o organizador não usa código próprio)"> *</span>}</td>
                    <td>{title(s)}{s.name_pt && s.name_pt !== s.name && <div className="dim" style={{ fontSize: '.75rem' }}>{s.name}</div>}</td>
                    <td>{s.provider_name}<div className="dim" style={{ fontSize: '.75rem' }}>{s.centre ?? s.group_name ?? ''}</div></td>
                    <td className="r num">{s.rounds_per_year ?? '—'}</td>
                    <td className="r num">{s.analytes ? s.analytes : <span className="dim">—</span>}</td>
                    <td style={{ whiteSpace: 'nowrap' }}>
                      {s.active ? <EnrolBadge s={s} year={year} /> : <span className="b na">Inactivo</span>}
                      {(s.results ?? 0) > 0 && <span className="chip" style={{ marginLeft: 6 }} title="Resultados importados">{s.rounds_imported} rondas</span>}
                    </td>
                  </tr>
                ))}
                {shown.length === 0 && <tr><td colSpan={7} className="muted">Nenhum programa com estes filtros.</td></tr>}
              </tbody>
            </table>
          </div>
          <div className="muted">* Código atribuído pelo laboratório: a UK NEQAS não usa códigos próprios.</div>
        </section>
        {sel === 'new' && admin && <SchemeForm providers={providers} onDone={id => { changed(); setSel(id) }} onCancel={() => setSel(null)} />}
        {typeof sel === 'number' && <SchemePanel id={sel} admin={admin} year={year} reload={reload} onChanged={changed} onClose={() => setSel(null)} />}
      </div>
    </div>
  )
}

function SchemePanel({ id, admin, year, reload, onChanged, onClose }: {
  id: number; admin: boolean; year: number | null; reload: number; onChanged: () => void; onClose: () => void
}) {
  const [d, setD] = useState<EqaSchemeDetail | null>(null)
  const [mode, setMode] = useState<'view' | 'edit' | 'enrol' | 'active'>('view')
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let live = true
    catalog.scheme(id).then(r => { if (live) { setD(r); setMode('view') } }).catch(e => setError(String(e.message ?? e)))
    return () => { live = false }
  }, [id, reload])
  if (!d) return <aside className="card muted">{error ?? 'A carregar…'}</aside>
  const done = () => { setMode('view'); onChanged() }
  const hierarchy: [string, string, string?][] = [
    ['Organizador', `${d.provider_name}${d.provider_country ? ` (${d.provider_country})` : ''}`],
    ...(d.centre ? [[d.centre_role === 'gestor' ? 'Centro gestor' : 'Entidade colaboradora', d.centre + (d.centre_note ? ` — ${d.centre_note}` : ''), d.centre_inferred ? 'deduzido, a confirmar' : undefined] as [string, string, string?]] : []),
    ...(d.group_name && d.group_name !== d.name ? [['Grupo do organizador', d.group_name] as [string, string]] : []),
    ['Programa', `${d.org_code ?? '—'}${d.org_code_by_lab ? ' (código do laboratório)' : ''} · ${d.name}`],
    ...(d.distributor ? [['Distribuidor', `${d.distributor_name} · ${d.distributor_code ?? '—'}`] as [string, string]] : []),
    ['Rondas importadas', d.rondas.length ? d.rondas.map(r => r.round_label).join(', ') : 'nenhuma'],
    ['Analitos inscritos (Edeia)', d.analitos_inscritos.length ? String(d.analitos_inscritos.filter(a => a.active).length) : 'ainda não definidos'],
    ['Equipamento (módulo)', 'a definir — aguarda a tabela analito × módulo'],
  ]
  return (
    <aside className="card" aria-label="Detalhe do programa">
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
        <div>
          <div className="eyebrow">{orgCode(d)} · interno {d.code ?? 'a fornecer'}</div>
          <h2 style={{ fontSize: '1.125rem' }}>{title(d)}</h2>
          {d.name_pt && d.name_pt !== d.name && <div className="muted">{d.name}</div>}
          <div style={{ marginTop: 4, display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            {d.active ? <EnrolBadge s={{ ...d, enrolments: d.inscricoes }} year={year} /> : <span className="b na">Inactivo</span>}
            {d.accreditation && <span className={`b ${d.accreditation === 'nao' ? 'na' : 'ok'}`}>{ACCR[d.accreditation]}</span>}
          </div>
        </div>
        <button className="btn sec" onClick={onClose} aria-label="Fechar detalhe" style={{ alignSelf: 'flex-start' }}>✕</button>
      </div>
      {mode === 'edit' ? <SchemeForm current={d} onDone={done} onCancel={() => setMode('view')} /> : <>
        <h3 style={{ margin: '6px 0 0', fontSize: '.8125rem' }}>Hierarquia</h3>
        <ol style={{ listStyle: 'none', margin: 0, padding: 0, display: 'flex', flexDirection: 'column', gap: 4 }}>
          {hierarchy.map(([k, v, note], i) => (
            <li key={k} style={{ display: 'grid', gridTemplateColumns: '150px 1fr', gap: 8, fontSize: '.8125rem', borderLeft: `3px solid ${i < 4 ? '#9dc8f7' : '#e3e6ea'}`, paddingLeft: 8 }}>
              <span className="dim">{k}</span><span>{v}{note && <span className="chip all" style={{ marginLeft: 6 }}>{note}</span>}</span>
            </li>
          ))}
        </ol>
        <dl className="kv">
          <dt>Área</dt><dd>{d.area ?? '—'}</dd>
          <dt>Ensaios por ano</dt><dd>{d.rounds_per_year ?? '—'}</dd>
          <dt>Amostras</dt><dd>{d.samples_text ?? '—'}</dd>
          <dt>Resultados por conjunto</dt><dd>{d.results_per_set ?? '—'}</dd>
          <dt>Acreditação</dt><dd>{d.accreditation ? ACCR[d.accreditation] : 'por verificar'}{d.accreditation_text && <div className="muted">{d.accreditation_text}</div>}</dd>
          <dt>Responsável</dt><dd>{d.responsible ?? '—'}</dd>
          {d.legend_mark && <><dt>Marca da lista</dt><dd>{d.legend_mark} <span className="muted">(significado a confirmar)</span></dd></>}
          {(d.eqa3 || d.poct) && <><dt>Indicações</dt><dd>{[d.eqa3 && 'EQA 3', d.poct && 'POCT'].filter(Boolean).join(' · ')}</dd></>}
          {d.notes && <><dt>Notas</dt><dd>{d.notes}</dd></>}
          {d.website && <><dt>Website</dt><dd><a href={d.website} target="_blank" rel="noreferrer">{d.website.replace(/^https?:\/\//, '')}</a></dd></>}
        </dl>
        {d.parameters_text && <div className="muted"><b>Parâmetros:</b> {d.parameters_text}</div>}
        <h3 style={{ margin: '6px 0 0', fontSize: '.8125rem' }}>Inscrições anuais</h3>
        {d.inscricoes.length === 0 ? <div className="muted">Sem inscrições registadas.</div> : (
          <table className="t"><thead><tr><th>Ano</th><th>Estado</th><th className="r">Ensaios previstos</th></tr></thead>
            <tbody>{d.inscricoes.map(e => (
              <tr key={e.year}><td className="num">{e.year}</td><td><span className={`b ${ENROL[e.status].cls}`}>{ENROL[e.status].label}</span>{e.notes && <div className="muted">{e.notes}</div>}</td>
                <td className="r num">{e.rounds_planned ?? '—'}</td></tr>
            ))}</tbody></table>
        )}
        {d.mesmo_codigo.length > 0 && (
          <div className="muted">O código interno {d.code} agrupa também: {d.mesmo_codigo.map(o => `${o.org_code ?? '—'} ${o.name}`).join(' · ')}</div>
        )}
        <h3 style={{ margin: '6px 0 0', fontSize: '.8125rem' }}>Analitos inscritos (código Edeia)</h3>
        {d.analitos_inscritos.length === 0 ? <div className="muted">Ainda sem analitos inscritos.</div> : (
          <table className="t"><thead><tr><th>Edeia</th><th>Parâmetro</th><th>CORE</th></tr></thead>
            <tbody>{d.analitos_inscritos.map(a => (
              <tr key={a.edeia_code} style={a.active ? undefined : { opacity: .55 }}>
                <td className="mono">{a.edeia_code}</td>
                <td>{a.parameter}{a.core_name && a.core_name !== a.parameter && <div className="dim" style={{ fontSize: '.75rem' }}>{a.core_name}</div>}</td>
                <td>{!a.active ? <span className="b na" title="Código Edeia inactivo">Inactivo</span> : a.in_core ? <span className="b ok">Na listagem</span>
                  : a.profile_code ? <span className="chip" title={`Componente do perfil ${a.profile_code} — ${a.profile_name ?? ''}`}>componente do {a.profile_code}</span>
                    : <span className="b warn" title="Código não encontrado na listagem CORE activa">Fora da listagem</span>}</td>
              </tr>
            ))}</tbody></table>
        )}
        {d.analitos.length > 0 && <>
          <h3 style={{ margin: '6px 0 0', fontSize: '.8125rem' }}>Nomes no relatório do organizador → analito</h3>
          <table className="t"><thead><tr><th>Edeia</th><th>Analito</th><th>Nome no organizador</th><th className="r">Resultados</th></tr></thead>
            <tbody>{d.analitos.map(a => (
              <tr key={a.provider_name}><td className="mono">{a.analyte_code}</td><td>{a.analyte_name}</td><td className="muted">{a.provider_name}</td><td className="r num">{a.results}</td></tr>
            ))}</tbody></table>
        </>}
        {admin && mode === 'view' && (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            <button className="btn" onClick={() => setMode('edit')}>Editar</button>
            <button className="btn sec" onClick={() => setMode('enrol')}>Inscrição anual…</button>
            <button className="btn sec" onClick={() => setMode('active')}>{d.active ? 'Desactivar' : 'Reactivar'}</button>
          </div>
        )}
        {mode === 'enrol' && <EnrolForm d={d} year={year} onDone={done} onCancel={() => setMode('view')} />}
        {mode === 'active' && <ReasonForm title={d.active ? 'Desactivar programa' : 'Reactivar programa'}
          hint={d.active ? 'O programa deixa de aparecer na lista (fica no histórico, com as rondas e resultados). Para um ano sem participação, altere antes a inscrição anual.' : undefined}
          submit={d.active ? 'Desactivar' : 'Reactivar'} onSubmit={r => catalog.setActive(d.id, !d.active, r)} onDone={done} onCancel={() => setMode('view')} />}
      </>}
      <h3 style={{ margin: '6px 0 0', fontSize: '.8125rem' }}>Histórico</h3>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 280, overflow: 'auto' }}>
        {d.historico.map((h, i) => (
          <div key={i} style={{ borderLeft: '3px solid #d5d8de', paddingLeft: 8 }}>
            <div style={{ fontSize: '.8125rem' }}>
              <b>{h.field.startsWith('inscricao:') ? `Inscrição ${h.field.slice(10)}` : h.field.startsWith('analito:') ? `Analito ${h.field.slice(8).replace(':', ' · ')}` : FIELD[h.field] ?? h.field}</b>
              {h.field === '*' ? <> ({h.new_value})</> : <>: {h.old_value ?? '—'} → {h.new_value ?? '—'}</>}
            </div>
            <div className="muted">{when(h.changed_at)} · {h.changed_by ?? '—'}{h.reason ? ` · ${h.reason}` : ''}{h.file_name ? ` · carga ${h.file_name}` : ''}</div>
          </div>
        ))}
      </div>
    </aside>
  )
}

function EnrolForm({ d, year, onDone, onCancel }: { d: EqaSchemeDetail; year: number | null; onDone: () => void; onCancel: () => void }) {
  const [y, setY] = useState(() => String(year ?? new Date().getFullYear()))
  const cur = d.inscricoes.find(e => String(e.year) === y)
  const [status, setStatus] = useState<EnrolmentStatus>(cur?.status ?? 'inscrito')
  const [rounds, setRounds] = useState(String(cur?.rounds_planned ?? d.rounds_per_year ?? ''))
  const [notes, setNotes] = useState(cur?.notes ?? '')
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)
  async function go(e: FormEvent) {
    e.preventDefault(); setError(null)
    try { await catalog.enrol(d.id, Number(y), status, rounds ? Number(rounds) : null, notes || null, reason); onDone() }
    catch (err) { setError(err instanceof ApiError ? err.message : String(err)) }
  }
  return (
    <form onSubmit={go} aria-label="Inscrição anual" style={{ display: 'flex', flexDirection: 'column', gap: 8, background: '#fafbfc', border: '1px solid var(--line)', borderRadius: 8, padding: 12 }}>
      <b style={{ fontSize: '.8125rem' }}>Inscrição anual</b>
      <div className="form2">
        <label className="fld">Ano<input className="in" type="number" min={2000} max={2100} required value={y} onChange={e => setY(e.target.value)} /></label>
        <label className="fld">Estado
          <select className="in" value={status} onChange={e => setStatus(e.target.value as EnrolmentStatus)}>
            {(Object.keys(ENROL) as EnrolmentStatus[]).map(k => <option key={k} value={k}>{ENROL[k].label}</option>)}
          </select></label>
        <label className="fld">Ensaios previstos<input className="in" type="number" min={1} max={52} value={rounds} onChange={e => setRounds(e.target.value)} /></label>
        <label className="fld">Nota<input className="in" value={notes} onChange={e => setNotes(e.target.value)} /></label>
      </div>
      <label className="fld">Motivo (fica no histórico) *<input className="in" required minLength={5} value={reason} onChange={e => setReason(e.target.value)} /></label>
      {error && <div className="err" role="alert">{error}</div>}
      <div style={{ display: 'flex', gap: 8 }}>
        <button className="btn" type="submit">Guardar inscrição</button>
        <button className="btn sec" type="button" onClick={onCancel}>Cancelar</button>
      </div>
    </form>
  )
}

const TEXT_FIELDS: [keyof SchemeFields, string][] = [
  ['code', 'Código interno'], ['org_code', 'Código do organizador'], ['distributor_code', 'Código no distribuidor'],
  ['name', 'Nome original'], ['name_pt', 'Nome PT'], ['name_short', 'Nome curto'], ['group_name', 'Grupo do organizador'],
  ['area', 'Área'], ['responsible', 'Responsável'], ['legend_mark', 'Marca da lista'], ['website', 'Website'],
]

function SchemeForm({ current, providers, onDone, onCancel }: {
  current?: EqaSchemeDetail; providers?: EqaProvider[]; onDone: (id: number) => void; onCancel: () => void
}) {
  const keys: (keyof SchemeFields)[] = [...TEXT_FIELDS.map(([k]) => k), 'rounds_per_year', 'results_per_set', 'accreditation', 'notes', 'eqa3', 'poct', 'org_code_by_lab']
  const init: SchemeFields = current ? Object.fromEntries(keys.map(k => [k, current[k]])) : {}
  const [f, setF] = useState<SchemeFields>(init)
  const [provider, setProvider] = useState<number | ''>('')
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)
  const set = (k: keyof SchemeFields, v: string | number | boolean | null) => setF(x => ({ ...x, [k]: v }))
  async function save(e: FormEvent) {
    e.preventDefault(); setError(null)
    try {
      if (current) {
        const changed = Object.fromEntries(Object.entries(f).filter(([k, v]) => (v ?? null) !== (current[k as keyof EqaSchemeDetail] ?? null)))
        await catalog.update(current.id, changed, reason)
        onDone(current.id)
      } else {
        if (provider === '') { setError('Escolha o organizador'); return }
        const r = await catalog.create(provider, f, reason)
        onDone(r.id)
      }
    } catch (err) { setError(err instanceof ApiError ? err.message : String(err)) }
  }
  const str = (k: keyof SchemeFields) => (f[k] as string | number | null | undefined) ?? ''
  const num = (v: string) => v === '' ? null : Number(v)
  return (
    <form onSubmit={save} className={current ? '' : 'card'} style={{ display: 'flex', flexDirection: 'column', gap: 10 }} aria-label={current ? 'Editar programa' : 'Novo programa'}>
      {!current && <h2>Novo programa</h2>}
      {!current && (
        <label className="fld">Organizador *
          <select className="in" required value={provider} onChange={e => setProvider(e.target.value ? Number(e.target.value) : '')}>
            <option value="">—</option>{(providers ?? []).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select></label>
      )}
      <div className="form2">
        {TEXT_FIELDS.map(([k, label]) => (
          <label key={k} className="fld">{label}{k === 'name' && ' *'}
            <input className="in" value={str(k)} required={k === 'name'} onChange={e => set(k, e.target.value || null)} />
          </label>
        ))}
        <label className="fld">Ensaios por ano<input className="in" type="number" min={1} max={52} value={str('rounds_per_year')} onChange={e => set('rounds_per_year', num(e.target.value))} /></label>
        <label className="fld">Resultados por conjunto<input className="in" type="number" min={1} value={str('results_per_set')} onChange={e => set('results_per_set', num(e.target.value))} /></label>
        <label className="fld">Acreditação ISO/IEC 17043
          <select className="in" value={str('accreditation')} onChange={e => set('accreditation', e.target.value || null)}>
            <option value="">por verificar</option><option value="sim">Acreditado</option><option value="parcial">Com excepções</option><option value="nao">Não acreditado</option>
          </select></label>
      </div>
      <label className="fld">Notas<textarea className="in" rows={2} value={str('notes')} onChange={e => set('notes', e.target.value || null)} /></label>
      <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', fontSize: '.8125rem' }}>
        <label style={{ display: 'flex', gap: 6, alignItems: 'center' }}><input type="checkbox" checked={!!f.org_code_by_lab} onChange={e => set('org_code_by_lab', e.target.checked)} /> Código atribuído pelo laboratório</label>
        <label style={{ display: 'flex', gap: 6, alignItems: 'center' }}><input type="checkbox" checked={!!f.eqa3} onChange={e => set('eqa3', e.target.checked || null)} /> EQA 3</label>
        <label style={{ display: 'flex', gap: 6, alignItems: 'center' }}><input type="checkbox" checked={!!f.poct} onChange={e => set('poct', e.target.checked || null)} /> POCT</label>
      </div>
      <label className="fld">Motivo da {current ? 'alteração' : 'criação'} (fica no histórico) *<input className="in" required minLength={5} value={reason} onChange={e => setReason(e.target.value)} /></label>
      {error && <div className="err" role="alert">{error}</div>}
      <div style={{ display: 'flex', gap: 8 }}>
        <button className="btn" type="submit">Guardar</button>
        <button className="btn sec" type="button" onClick={onCancel}>Cancelar</button>
      </div>
    </form>
  )
}
