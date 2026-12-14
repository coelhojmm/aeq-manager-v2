# ADR-001 — Nova implementação limpa do AEQ Manager

- Data: 2026-12-14
- Estado: aceite (aprovado por José Coelho)

## Contexto
A versão anterior (Python 3.10, FastAPI, Streamlit, PostgreSQL/Supabase) acumulou 39 tabelas e
46 vistas por pacotes incrementais e tem cinco incompatibilidades bloqueantes, três críticas:
duas vias de escrita (A/B), multiplicação de linhas no reporting e divergência RAW/tipado.
O volume de dados reais é pequeno (cerca de 139 linhas de reporting em maio de 2026).

## Decisão
Reimplementar com núcleo científico puro, uma única via de escrita, RAW imutável na base e
entrega por fatias verticais. Reutilizar conhecimento, invariantes, parsers validados e dados,
com migração reconciliada e relatório de paridade antes de abandonar a versão anterior.

## Consequências
- A versão anterior, as tags e a base operacional mantêm-se intactas até à paridade demonstrada.
- Risco de perder funcionalidades não documentadas: mitigado pela leitura do repositório antigo
  antes da fatia 2.
