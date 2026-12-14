# STATUS — AEQ Manager 2.0

Actualizado: 2026-12-14

## Feito
- Fatia 0 (parcial): núcleo científico em Python puro (62 testes, pytest + Hypothesis).
- Esquema PostgreSQL 0001 (Alembic): 19 tabelas, 2 vistas com grão declarado. RAW, auditoria e
  eventos de correcção imutáveis por trigger; uma versão vigente por resultado; uma avaliação
  vigente por (versão, critério, métrica); modelo de valor verificado por CHECK; 185/3784 protegidos.
  18 testes de integração contra PostgreSQL 16 real.
- Total: 80 testes aprovados; ruff e mypy strict sem erros. CI com serviço PostgreSQL.

## Decisões aprovadas
- 2026-12-14 — Nova implementação limpa (ADR-001), aprovada por José Coelho.
- Não submissões ficam fora do denominador do relatório mensal (decisão de 24/11/2026).
- 2026-12-14 — Resultados educativos ficam fora do denominador mensal.
- 2026-12-14 — UK NEQAS é o 2.º organizador (fatia 3).
- 2026-12-14 — Frontend em React + TypeScript (escolha de José Coelho).

## Por decidir (bloqueiam partes específicas)
- Denominador mensal: incluir resultados não avaliados pelo organizador?
- Taxa de não submissão: fórmula proposta = não submetidas / (tratadas + não submetidas).
- Subcategorias de nível 2 da taxonomia de falhas (proposta em `taxonomy.py`).

## Próximos passos
1. Serviço de importação (via única de escrita): idempotência por hash, reimportação, correcção
   oficial, testes de concorrência e rollback.
2. API FastAPI mínima e Docker Compose completo (db, api, web).
3. Protótipos dos ecrãs com dados sintéticos identificados.
4. Parser Labquality (requer PDFs autorizados e referência manual).

## Limitações conhecidas
- Nenhum PDF real foi processado. Nenhum dado real usado.
- Referências de secção da ISO 13528:2022 por confirmar no texto da norma.
