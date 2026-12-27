// Menu único «Relatórios» (desenho aprovado a 20/12/2026): três tipos com o mesmo cálculo.
//   * Mensal — relatório habitual do laboratório (rosto + detalhe por ensaio);
//   * Período e comprovativo — semestral/anual (revisão pela direcção) ou por analito
//     (auditoria externa);
//   * Quadro anual — indicadores por mês e datas de tratamento (antigo «Relatório mensal»).
import { useState } from 'react'
import type { Me } from '../api'
import { Monthly } from './Monthly'
import { MonthReport } from './MonthReport'
import { PeriodReport } from './PeriodReport'

type Kind = 'mensal' | 'periodo' | 'quadro'
const KINDS: { id: Kind; label: string }[] = [
  { id: 'mensal', label: 'Mensal' },
  { id: 'periodo', label: 'Período e comprovativo por analito' },
  { id: 'quadro', label: 'Quadro anual e datas de tratamento' },
]

export function Reports({ me, onTreat }: { me: Me; onTreat: (resultKeyId: number) => void }) {
  const [kind, setKind] = useState<Kind>('mensal')
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div role="tablist" aria-label="Tipo de relatório" style={{ display: 'flex' }}>
        {KINDS.map((k, i) => (
          <button key={k.id} role="tab" aria-selected={kind === k.id} className={`seg ${kind === k.id ? 'on' : ''}`}
            style={{ borderRadius: i === 0 ? '6px 0 0 6px' : i === KINDS.length - 1 ? '0 6px 6px 0' : 0, marginLeft: i ? -1 : 0 }}
            onClick={() => setKind(k.id)}>{k.label}</button>
        ))}
      </div>
      {kind === 'mensal' && <MonthReport me={me} onTreat={onTreat} />}
      {kind === 'periodo' && <PeriodReport me={me} />}
      {kind === 'quadro' && <Monthly me={me} />}
    </div>
  )
}
