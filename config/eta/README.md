# Tabelas de ETa% (erro total admissível) por análise

Cada ficheiro é uma **versão completa e imutável** da tabela do departamento.
Nunca se edita uma versão já usada numa avaliação: cria-se um ficheiro novo.

| Ficheiro | Origem | Notas |
|---|---|---|
| `eta_limites_2026-12-15.csv` | Exportação fornecida por José Coelho em 2026-12-15 (cópia literal) | Maioria dos valores com data 2023-01-01; fontes Ricós/Westgard, In House, CLIA |
| `eta_limites_2026-12-17.csv` | 2026-12-15 + RDW-SD (103503) = 3,8% | Valor indicado por José Coelho (EFLM BVD, especificação mínima); não verificado automaticamente na EFLM (termos de uso) |
| `eta_limites_2026-12-17_v2.csv` | 2026-12-17 + RDW-CV (102503) = 3,8% (era 4,6%) | Decisão de José Coelho em 17/12/2026; a versão anterior já tinha sido usada numa avaliação, por isso não foi editada |

## Como criar uma versão actualizada

1. Copiar a versão mais recente para `eta_limites_AAAA-MM-DD.csv` (data da revisão).
2. Alterar só as linhas revistas: `Erro Total`, `Fonte` (referência completa, p.ex.
   "EFLM BVD, consultado em AAAA-MM-DD, APS desejável …") e `Data Update`.
3. Manter as colunas e o formato `N Testes` = "<código Edeia> - <nome>".
4. Reavaliar indicando a versão:
   `uv run python scripts/evaluate_department_criteria.py --eta=config/eta/eta_limites_AAAA-MM-DD.csv SAIDA.xlsx PDFs…`

O relatório regista o nome do ficheiro e o SHA-256 da tabela usada, para que qualquer
avaliação possa ser reproduzida mais tarde com exactamente os mesmos limites.

## Regras de leitura (em `aeq/eta_table.py`)
- Só se usam valores em `%`; `cut-off` e vazios são ignorados (não há ETa% numérico).
- Coluna `Nivel`: significado A CONFIRMAR. Quando os níveis de uma análise têm ETa diferentes,
  usa-se o **mais exigente** (menor) e a avaliação assinala-o.
