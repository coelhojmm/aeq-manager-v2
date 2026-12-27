// Cabeçalho comum dos relatórios no ecrã. Igual ao do PDF (backend: services/report_style.py):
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
