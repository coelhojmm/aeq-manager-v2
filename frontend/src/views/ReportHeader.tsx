// Cabeçalho e indicadores comuns dos relatórios no ecrã. Igual ao do PDF (backend: services/report_style.py):
// título e período em destaque e, por baixo, quem elaborou e validou.
interface Props { title: string; subtitle: string; right: string; rightSub: string; meta: [string, string][] }

export function ReportHeader({ title, subtitle, right, rightSub, meta }: Props) {
  return (
    <div className="rep-header">
      <div className="top">
        <div><h2>{title}</h2><div className="s">{subtitle}</div></div>
        <div className="r"><div className="t2">{right}</div><div className="s">{rightSub}</div></div>
      </div>
      <dl>
        {meta.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
      </dl>
    </div>
  )
}

export interface PanelGroup { titulo: string; itens: [string, string][]; alerta: boolean }

export function KpiPanels({ groups }: { groups: PanelGroup[] }) {
  return (
    <div className="rep-panels">
      {groups.map(g => (
        <section key={g.titulo} className={`rep-panel ${g.alerta ? 'alert' : ''}`} aria-label={g.titulo}>
          <h3>{g.titulo}</h3>
          <div className="rep-nums">
            {g.itens.map(([label, value]) => (
              <div key={label}><div className="v num">{value}</div><div className="l">{label}</div></div>
            ))}
          </div>
        </section>
      ))}
    </div>
  )
}
