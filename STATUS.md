# STATUS — AEQ Manager 2.0

Actualizado: 2026-12-14

## Feito
- Fatia 0 (parcial): núcleo científico em Python puro, 62 testes aprovados (pytest + Hypothesis),
  ruff e mypy strict sem erros. CI GitHub Actions definida.

## Decisões aprovadas
- 2026-12-14 — Nova implementação limpa (ADR-001), aprovada por José Coelho.
- Não submissões ficam fora do denominador do relatório mensal (decisão de 24/11/2026).
- 2026-12-14 — Resultados educativos ficam fora do denominador mensal.
- 2026-12-14 — Frontend em React + TypeScript (escolha de José Coelho).

## Por decidir (bloqueiam partes específicas)
- Denominador mensal: incluir resultados não avaliados pelo organizador?
- Taxa de não submissão: fórmula proposta = não submetidas / (tratadas + não submetidas).
- Subcategorias de nível 2 da taxonomia de falhas (proposta em `taxonomy.py`).
- Confirmar UK NEQAS como 2.º organizador.

## Próximos passos
1. Esquema PostgreSQL inicial (Alembic) com RAW imutável, via única de escrita e testes de grão.
2. Docker Compose (db, api) e API FastAPI mínima.
3. Protótipos dos ecrãs com dados sintéticos identificados.
4. Parser Labquality (requer PDFs autorizados e referência manual).

## Limitações conhecidas
- Nenhum PDF real foi processado. Nenhum dado real usado.
- Referências de secção da ISO 13528:2022 por confirmar no texto da norma.
