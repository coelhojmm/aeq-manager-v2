// Lista de tratamento: junta numa só linha os resultados tratados no mesmo caso.
import type { WorkCase, WorkList, WorkResult } from './api'

export interface Group { key: string; results: WorkResult[]; c?: WorkCase }

/** Um grupo por caso (o mais recente de cada resultado); os resultados sem caso ficam sozinhos. */
export function groupWork(w: WorkList): Group[] {
  const caseOf = new Map<number, WorkCase>()
  for (const c of w.casos) for (const id of c.result_key_ids) caseOf.set(id, c)
  const groups = new Map<string, Group>()
  for (const r of w.resultados) {
    const c = caseOf.get(r.result_key_id)
    // Um resultado que ficou por tratar (falta a decisão final) não se esconde no caso fechado.
    const key = c && r.treatment !== 'por_tratar' ? `c${c.id}` : `r${r.result_key_id}`
    const g = groups.get(key) ?? { key, results: [], c }
    g.results.push(r)
    groups.set(key, g)
  }
  return [...groups.values()]
}

/** Resultado que representa o grupo: o primeiro que não seja aceitável. */
export const lead = (g: Group): WorkResult => g.results.find(r => r.outcome === 'falha') ?? g.results.find(r => r.outcome !== 'aceitavel') ?? g.results[0]
