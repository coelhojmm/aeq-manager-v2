# Invariantes científicos (não negociáveis)

Origem: dossier mestre AEQ, secção 3. Cada invariante indica onde está garantido e testado.

| # | Invariante | Garantido em | Testes |
|---|---|---|---|
| I1 | Preservar o sinal de D%, BIAS%, ID, z, SDI; valor absoluto só para comparar com limites | `metrics.py`, `criteria.py` | `test_*_preserva_sinal`, `test_propriedade_sinal_de_z...`, `test_score_com_sinal` |
| I2 | Separar falhas analíticas de administrativas; causa desconhecida = indeterminada | `taxonomy.py`, `monthly_report.py` | `test_indeterminada_nao_e_analitica`, `test_nao_submissoes_fora_do_denominador` |
| I3 | Preservar critérios do organizador; z ≠ SDI ≠ z' | `metrics.py` (registo), `criteria.py` (origem) | `test_sdi_distinto_de_z`, `test_criterio_interno_exige_aprovacao` |
| I4 | beta-hCG total 185 ≠ livre 3784 | `analytes.py` | `test_beta_hcg_nunca_fundidos` |
| I5 | Literal, operador, unidade e proveniência preservados; ausência ≠ zero | `values.py` | `test_ausencia_nunca_e_zero`, `test_censurados` |
| I6 | RAW nunca reescrito; correcções por eventos | Base de dados (fatia 0, próximo passo) | — |
| I7 | Aritmética decimal; tolerância derivada do arredondamento | `values.py`, `metrics.reconcile` | `test_propriedade_d_percent_arredondado...`, `test_reconciliacao_*` |
| I8 | Grupo de comparação justificado e rastreável | Esquema (próximo passo) | — |
| I9 | Grão declarado; sem multiplicação de contagens | `monthly_report.py` (+ vistas na BD) | `test_grao_duplicado_e_recusado` |
| I10 | IA nunca fonte única de números | Pipeline de extração (fatia 3) | — |
