// Página Equipamentos: tabela com pesquisa, filtros e ordenação; painel com detalhe, plano,
// linha do tempo do Nr. LAB e histórico; edição só para o perfil admin (com motivo).
// "Apagar" = desactivar ou registar fim de serviço; eliminar só registos criados por engano
// e sem resultados de AEQ ligados (eliminação lógica no servidor).
import { useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  ApiError, equipment, type Equipment as Eq, type EquipmentDetail, type EquipmentFields,
  type EquipmentState, type Me, type PlanItem,
} from '../api'

const FREQ: Record<string, string> = { D: 'diária', S: 'semanal', M: 'mensal', A: 'anual', quando_necessario: 'quando necessário', contrato_externo: 'contrato externo' }
const EXEC: Record<string, string> = { L: 'laboratório (registo no equipamento)', Lsr: 'laboratório (sem registo)', Lr: 'laboratório (registo próprio)', E: 'entidade externa' }
const SOURCE: Record<string, string> = { csv: 'Aplicação de equipamentos', plano: 'Plano de acompanhamento', manual: 'Criado nesta aplicação' }
const FIELD: Record<string, string> = {
  '*': 'Criação', internal_number: 'Nr. LAB', designation: 'Designação', area: 'Área', line_name: 'Linha',
  brand: 'Marca', model: 'Modelo', serial_number: 'N.º de série', asset_number: 'Imobilizado',
  lcin_code: 'LCIN', location_note: 'Localização', notes: 'OBS', robotics: 'Robótica',
  service_start: 'Início de serviço', service_end: 'Fim de serviço', obsolete: 'Obsoleto',
  aeq_relevant: 'Relevante para AEQ', active: 'Activo', plano: 'Plano', source: 'Origem', eliminado: 'Eliminação',
}
const day = (s: string | null) => s ? new Date(s + (s.length === 10 ? 'T00:00:00' : '')).toLocaleDateString('pt-PT') : '—'
const when = (s: string) => new Date(s).toLocaleString('pt-PT', { dateStyle: 'short', timeStyle: 'short' })
const inService = (e: Eq) => e.active && !e.service_end

function planShort(plan: PlanItem[] | undefined, activity: string): string {
  const items = (plan ?? []).filter(p => p.activity === activity)
  if (!items.length) return '—'
  return items.map(p => `${p.times > 1 ? p.times + '× ' : ''}${p.frequency.length === 1 ? p.frequency : FREQ[p.frequency]} (${p.executor})`).join(' · ')
}

type SortKey = 'internal_number' | 'model' | 'line_name' | 'area' | 'service_start'
function Status({ e }: { e: Pick<Eq, 'active' | 'service_end'> }) {
  if (!e.active) return <span className="b na">Inactivo</span>
  if (e.service_end) return <span className="b warn">Fora de serviço</span>
  return <span className="b ok">Em serviço</span>
}

export function Equipment({ me }: { me: Me }) {
  const admin = me.perfil === 'admin'
  const [state, setState] = useState<EquipmentState>('em_servico')
  const [list, setList] = useState<Eq[]>([])
  const [q, setQ] = useState('')
  const [area, setArea] = useState('')
  const [line, setLine] = useState('')
  const [sort, setSort] = useState<{ key: SortKey; asc: boolean }>({ key: 'internal_number', asc: true })
  const [sel, setSel] = useState<number | 'new' | null>(null)
  const [reload, setReload] = useState(0)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    equipment.list(state).then(r => { if (live) setList(r) }).catch(e => setError(String(e.message ?? e)))
    return () => { live = false }
  }, [state, reload])

  const areas = useMemo(() => [...new Set(list.map(e => e.area).filter(Boolean) as string[])].sort(), [list])
  const lines = useMemo(() => [...new Set(list.map(e => e.line_name).filter(Boolean) as string[])].sort(), [list])
  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase()
    const out = list.filter(e =>
      (!area || e.area === area) && (!line || e.line_name === line) &&
      (!needle || [e.internal_number, e.model, e.brand, e.serial_number, e.designation, e.line_name, e.asset_number]
        .some(v => v?.toLowerCase().includes(needle))))
    const k = sort.key
    out.sort((a, b) => {
      const va = a[k] ?? '', vb = b[k] ?? ''
      const c = String(va).localeCompare(String(vb), 'pt', { numeric: true })
      return sort.asc ? c : -c
    })
    return out
  }, [list, q, area, line, sort])

  const counts = useMemo(() => ({
    total: list.length,
    service: list.filter(inService).length,
    replaced: list.filter(e => (e.same_number ?? 1) > 1).length,
    aeq: list.filter(e => e.result_count > 0).length,
  }), [list])

  function head(key: SortKey, label: string) {
    const on = sort.key === key
    return (
      <th aria-sort={on ? (sort.asc ? 'ascending' : 'descending') : 'none'}>
        <button className="th-sort" onClick={() => setSort({ key, asc: on ? !sort.asc : true })}>
          {label}<span aria-hidden="true" className="dim">{on ? (sort.asc ? '▲' : '▼') : '↕'}</span>
        </button>
      </th>
    )
  }

  const changed = () => setReload(x => x + 1)
  return (
    <div className={sel === null ? '' : 'split'}>
      <section className="card" aria-label="Lista de equipamentos">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
          <h2>Equipamentos do Core</h2>
          {admin && <button className="btn" onClick={() => setSel('new')}>Novo equipamento</button>}
        </div>
        <div className="kpis">
          <div className="kpi"><div className="muted">Na lista</div><div className="v num">{counts.total}</div></div>
          <div className="kpi"><div className="muted">Em serviço</div><div className="v num">{counts.service}</div></div>
          <div className="kpi"><div className="muted">Nr. LAB com substituições</div><div className="v num">{counts.replaced}</div></div>
          <div className="kpi"><div className="muted">Com resultados de AEQ</div><div className="v num">{counts.aeq}</div></div>
        </div>
        <div className="toolbar">
          <input className="in" type="search" placeholder="Pesquisar Nr. LAB, modelo, n.º de série…" aria-label="Pesquisar" value={q} onChange={e => setQ(e.target.value)} style={{ flex: '1 1 260px' }} />
          <div role="group" aria-label="Estado" style={{ display: 'flex' }}>
            {([['em_servico', 'Em serviço'], ['fora_de_servico', 'Fora de serviço'], ['todos', 'Todos']] as const).map(([v, l]) => (
              <button key={v} className={`seg ${state === v ? 'on' : ''}`} onClick={() => setState(v)}>{l}</button>
            ))}
          </div>
          <select className="in" aria-label="Área" value={area} onChange={e => setArea(e.target.value)}>
            <option value="">Todas as áreas</option>{areas.map(a => <option key={a}>{a}</option>)}
          </select>
          <select className="in" aria-label="Linha" value={line} onChange={e => setLine(e.target.value)}>
            <option value="">Todas as linhas</option>{lines.map(a => <option key={a}>{a}</option>)}
          </select>
        </div>
        {error && <div className="err" role="alert">{error}</div>}
        <div className="muted">{shown.length} de {list.length} equipamentos{sel === null ? ' · clique numa linha para ver o detalhe, o plano e o histórico' : ''}</div>
        <div className="scroll">
          <table className="t">
            <thead><tr>
              {head('internal_number', 'Nr. LAB')}{head('model', 'Equipamento')}{head('line_name', 'Linha / designação')}
              {head('area', 'Área')}<th>N.º de série</th>{head('service_start', 'Serviço')}<th>Manutenção</th><th>Estado</th>
            </tr></thead>
            <tbody>
              {shown.map(e => (
                <tr key={e.id} className={`click ${sel === e.id ? 'sel' : ''}`} onClick={() => setSel(e.id)}
                  tabIndex={0} onKeyDown={k => { if (k.key === 'Enter') setSel(e.id) }}>
                  <td style={{ whiteSpace: 'nowrap' }}><span className="mono" style={{ fontWeight: 600 }}>{e.internal_number}</span>
                    {(e.same_number ?? 1) > 1 && <span className="chip" title="Este Nr. LAB teve mais de um equipamento" style={{ marginLeft: 6 }}>↻ {e.same_number}</span>}</td>
                  <td>{e.model}<div className="dim" style={{ fontSize: '.75rem' }}>{e.brand ?? ''}</div></td>
                  <td>{e.line_name ?? '—'}<div className="dim" style={{ fontSize: '.75rem' }}>{e.designation ?? ''}</div></td>
                  <td>{e.area ?? <span className="dim">—</span>}</td>
                  <td className="mono">{e.serial_number ?? <span className="dim">—</span>}</td>
                  <td className="num" style={{ whiteSpace: 'nowrap' }}>{e.service_start ? day(e.service_start) : <span className="dim" title="Início de serviço não registado">s/ início</span>} → {e.service_end ? day(e.service_end) : 'actual'}</td>
                  <td className="muted" style={{ maxWidth: 220 }}>{planShort(e.plan, 'manutencao')}</td>
                  <td style={{ whiteSpace: 'nowrap' }}><Status e={e} />{e.result_count > 0 && <span className="chip" style={{ marginLeft: 6 }} title="Resultados de AEQ ligados">AEQ {e.result_count}</span>}</td>
                </tr>
              ))}
              {shown.length === 0 && <tr><td colSpan={8} className="muted">Nenhum equipamento com estes filtros.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
      {sel === 'new' && admin && <EquipmentForm onDone={id => { changed(); setSel(id) }} onCancel={() => setSel(null)} />}
      {typeof sel === 'number' && <EquipmentPanel id={sel} admin={admin} reload={reload} onChanged={changed} onClose={() => setSel(null)} onPick={setSel} />}
    </div>
  )
}

function Timeline({ items, current }: { items: EquipmentDetail['mesmo_numero']; current: number }) {
  // "Hoje" é fixado na montagem do componente (render puro: sem Date.now() em cada render).
  const [today] = useState(() => Date.now())
  const t = (s: string | null, fallback: number) => s ? new Date(s).getTime() : fallback
  const start = Math.min(...items.map(i => t(i.service_start, today)))
  const span = Math.max(today - start, 1)
  return (
    <div className="tl" role="img" aria-label="Linha do tempo dos equipamentos com este Nr. LAB">
      {items.map(i => {
        const a = (t(i.service_start, start) - start) / span * 100
        const b = (t(i.service_end, today) - start) / span * 100
        return <span key={i.id} className={i.id === current ? 'cur' : 'old'} style={{ left: `${a}%`, width: `${Math.max(b - a, 2)}%` }}
          title={`${i.model} ${i.serial_number ?? ''}: ${day(i.service_start)} → ${i.service_end ? day(i.service_end) : 'actual'}`}>{i.model}</span>
      })}
    </div>
  )
}

function EquipmentPanel({ id, admin, reload, onChanged, onClose, onPick }: {
  id: number; admin: boolean; reload: number; onChanged: () => void; onClose: () => void; onPick: (id: number) => void
}) {
  const [d, setD] = useState<EquipmentDetail | null>(null)
  const [mode, setMode] = useState<'view' | 'edit' | 'end' | 'delete' | 'active'>('view')
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let live = true
    equipment.get(id).then(r => { if (live) { setD(r); setMode('view') } }).catch(e => setError(String(e.message ?? e)))
    return () => { live = false }
  }, [id, reload])
  if (!d) return <aside className="card muted">{error ?? 'A carregar…'}</aside>
  const done = () => { setMode('view'); onChanged() }
  return (
    <aside className="card" aria-label="Detalhe do equipamento">
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
        <div>
          <div className="eyebrow">{d.internal_number}</div>
          <h2 style={{ fontSize: '1.125rem' }}>{d.brand ? `${d.brand} ` : ''}{d.model}</h2>
          <div style={{ marginTop: 4 }}><Status e={d} /> <span className="chip none">{SOURCE[d.source]}</span></div>
        </div>
        <button className="btn sec" onClick={onClose} aria-label="Fechar detalhe">✕</button>
      </div>
      {mode === 'edit' ? <EquipmentForm current={d} onDone={done} onCancel={() => setMode('view')} /> : <>
        <dl className="kv">
          <dt>Linha</dt><dd>{d.line_name ?? '—'}</dd>
          <dt>Designação</dt><dd>{d.designation ?? '—'}</dd>
          <dt>Área</dt><dd>{d.area ?? '—'}</dd>
          <dt>N.º de série</dt><dd className="mono">{d.serial_number ?? '—'}</dd>
          <dt>Imobilizado</dt><dd className="mono">{d.asset_number ?? '—'}</dd>
          <dt>Instrução (LCIN)</dt><dd>{d.lcin_code ?? '—'}</dd>
          <dt>Serviço</dt><dd>{day(d.service_start)} → {d.service_end ? day(d.service_end) : 'actual'}</dd>
          <dt>Relevante p/ AEQ</dt><dd>{d.aeq_relevant ? 'Sim' : 'Não'} · {d.result_count} resultado(s) ligados</dd>
          {d.location_note && <><dt>Localização</dt><dd>{d.location_note}</dd></>}
          {d.notes && <><dt>OBS</dt><dd>{d.notes}</dd></>}
        </dl>
        {d.mesmo_numero.length > 1 && <>
          <h3 style={{ margin: '6px 0 0', fontSize: '.8125rem' }}>Equipamentos com o Nr. {d.internal_number}</h3>
          <Timeline items={d.mesmo_numero} current={d.id} />
          {d.mesmo_numero.map(m => (
            <div key={m.id} className="muted">
              {m.id === d.id ? <b>{m.model} {m.serial_number}</b> : <button className="th-sort" style={{ color: 'var(--link)' }} onClick={() => onPick(m.id)}>{m.model} {m.serial_number}</button>}
              {' '}· {day(m.service_start)} → {m.service_end ? day(m.service_end) : 'actual'}
            </div>
          ))}
        </>}
        <h3 style={{ margin: '6px 0 0', fontSize: '.8125rem' }}>Plano de acompanhamento</h3>
        {d.plano.length === 0 ? <div className="muted">Sem plano registado.</div> : (
          <table className="t"><thead><tr><th>Actividade</th><th>Periodicidade</th><th>Executada por</th></tr></thead>
            <tbody>{d.plano.map((p, i) => (
              <tr key={i}><td>{p.activity === 'manutencao' ? 'Manutenção' : 'Calibração / verificação'}</td>
                <td>{p.times > 1 ? `${p.times}× ` : ''}{FREQ[p.frequency] ?? p.frequency}</td>
                <td title={p.source_text}>{EXEC[p.executor] ?? p.executor}</td></tr>
            ))}</tbody></table>
        )}
        {admin && mode === 'view' && (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            <button className="btn" onClick={() => setMode('edit')}>Editar</button>
            {!d.service_end && <button className="btn sec" onClick={() => setMode('end')}>Registar fim de serviço</button>}
            <button className="btn sec" onClick={() => setMode('active')}>{d.active ? 'Desactivar' : 'Reactivar'}</button>
            {d.result_count === 0 && <button className="btn sec" onClick={() => setMode('delete')}>Eliminar…</button>}
          </div>
        )}
        {mode === 'end' && <ReasonForm title="Fim de serviço" date submit="Registar fim de serviço"
          onSubmit={(r, dt) => equipment.endService(d.id, dt!, r)} onDone={done} onCancel={() => setMode('view')} />}
        {mode === 'active' && <ReasonForm title={d.active ? 'Desactivar equipamento' : 'Reactivar equipamento'} submit={d.active ? 'Desactivar' : 'Reactivar'}
          onSubmit={r => equipment.setActive(d.id, !d.active, r)} onDone={done} onCancel={() => setMode('view')} />}
        {mode === 'delete' && <ReasonForm danger title="Eliminar registo criado por engano"
          hint="Só para registos criados por engano e sem resultados de AEQ. O registo fica guardado no histórico, mas deixa de aparecer. Para um equipamento que saiu de uso, registe antes o fim de serviço."
          submit="Eliminar" onSubmit={r => equipment.remove(d.id, r)} onDone={() => { onChanged(); onClose() }} onCancel={() => setMode('view')} />}
      </>}
      <h3 style={{ margin: '6px 0 0', fontSize: '.8125rem' }}>Histórico</h3>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        {d.historico.map((h, i) => (
          <div key={i} style={{ borderLeft: '3px solid #d5d8de', paddingLeft: 8 }}>
            <div style={{ fontSize: '.8125rem' }}>
              <b>{FIELD[h.field] ?? h.field}</b>{h.field !== '*' && h.field !== 'plano' && <>: {h.old_value ?? '—'} → {h.new_value ?? '—'}</>}
              {h.field === '*' && <> ({h.new_value})</>}
            </div>
            <div className="muted">{when(h.changed_at)} · {h.changed_by ?? '—'}{h.reason ? ` · ${h.reason}` : ''}{h.file_name ? ` · carga ${h.file_name}` : ''}</div>
          </div>
        ))}
      </div>
    </aside>
  )
}

export function ReasonForm({ title, hint, submit, date, danger, onSubmit, onDone, onCancel }: {
  title: string; hint?: string; submit: string; date?: boolean; danger?: boolean
  onSubmit: (reason: string, date?: string) => Promise<unknown>; onDone: () => void; onCancel: () => void
}) {
  const [reason, setReason] = useState('')
  const [dt, setDt] = useState('')
  const [error, setError] = useState<string | null>(null)
  async function go(e: FormEvent) {
    e.preventDefault(); setError(null)
    try { await onSubmit(reason, date ? dt : undefined); onDone() } catch (err) { setError(err instanceof ApiError ? err.message : String(err)) }
  }
  return (
    <form onSubmit={go} style={{ display: 'flex', flexDirection: 'column', gap: 8, background: '#fafbfc', border: '1px solid var(--line)', borderRadius: 8, padding: 12 }}>
      <b style={{ fontSize: '.8125rem' }}>{title}</b>
      {hint && <div className="muted">{hint}</div>}
      {date && <label className="fld">Data de fim de serviço<input className="in" type="date" required value={dt} onChange={e => setDt(e.target.value)} /></label>}
      <label className="fld">Motivo (fica no histórico)<input className="in" required minLength={5} value={reason} onChange={e => setReason(e.target.value)} /></label>
      {error && <div className="err" role="alert">{error}</div>}
      <div style={{ display: 'flex', gap: 8 }}>
        <button className={`btn ${danger ? 'danger' : ''}`} type="submit">{submit}</button>
        <button className="btn sec" type="button" onClick={onCancel}>Cancelar</button>
      </div>
    </form>
  )
}

const TEXT_FIELDS: [keyof EquipmentFields, string][] = [
  ['internal_number', 'Nr. LAB'], ['model', 'Modelo'], ['brand', 'Marca'], ['serial_number', 'N.º de série'],
  ['line_name', 'Linha'], ['designation', 'Designação'], ['area', 'Área'], ['asset_number', 'Imobilizado'],
  ['lcin_code', 'Instrução (LCIN)'], ['location_note', 'Localização'],
]

function EquipmentForm({ current, onDone, onCancel }: { current?: EquipmentDetail; onDone: (id: number) => void; onCancel: () => void }) {
  const init: EquipmentFields = current
    ? Object.fromEntries([...TEXT_FIELDS.map(([k]) => k), 'notes', 'service_start', 'service_end', 'aeq_relevant'].map(k => [k, current[k as keyof EquipmentDetail]]))
    : { aeq_relevant: false }
  const [f, setF] = useState<EquipmentFields>(init)
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)
  const set = (k: keyof EquipmentFields, v: string | boolean | null) => setF(x => ({ ...x, [k]: v }))
  async function save(e: FormEvent) {
    e.preventDefault(); setError(null)
    try {
      if (current) {
        const changed = Object.fromEntries(Object.entries(f).filter(([k, v]) => (v ?? null) !== (current[k as keyof EquipmentDetail] ?? null)))
        await equipment.update(current.id, changed, reason)
        onDone(current.id)
      } else {
        const r = await equipment.create(f, reason)
        onDone(r.id)
      }
    } catch (err) { setError(err instanceof ApiError ? err.message : String(err)) }
  }
  const str = (k: keyof EquipmentFields) => (f[k] as string | null | undefined) ?? ''
  return (
    <form onSubmit={save} className={current ? '' : 'card'} style={{ display: 'flex', flexDirection: 'column', gap: 10 }} aria-label={current ? 'Editar equipamento' : 'Novo equipamento'}>
      {!current && <h2>Novo equipamento</h2>}
      <div className="form2">
        {TEXT_FIELDS.map(([k, label]) => (
          <label key={k} className="fld">{label}{(k === 'internal_number' || k === 'model') && ' *'}
            <input className="in" value={str(k)} required={k === 'internal_number' || k === 'model'} onChange={e => set(k, e.target.value || null)} />
          </label>
        ))}
        <label className="fld">Início de serviço<input className="in" type="date" value={str('service_start')} onChange={e => set('service_start', e.target.value || null)} /></label>
        <label className="fld">Fim de serviço<input className="in" type="date" value={str('service_end')} onChange={e => set('service_end', e.target.value || null)} /></label>
      </div>
      <label className="fld">OBS<textarea className="in" rows={2} value={str('notes')} onChange={e => set('notes', e.target.value || null)} /></label>
      <label style={{ display: 'flex', gap: 8, alignItems: 'center', fontSize: '.8125rem' }}>
        <input type="checkbox" checked={!!f.aeq_relevant} onChange={e => set('aeq_relevant', e.target.checked)} /> Relevante para AEQ
      </label>
      <label className="fld">Motivo da {current ? 'alteração' : 'criação'} (fica no histórico) *<input className="in" required minLength={5} value={reason} onChange={e => setReason(e.target.value)} /></label>
      {error && <div className="err" role="alert">{error}</div>}
      <div style={{ display: 'flex', gap: 8 }}>
        <button className="btn" type="submit">Guardar</button>
        <button className="btn sec" type="button" onClick={onCancel}>Cancelar</button>
      </div>
    </form>
  )
}
