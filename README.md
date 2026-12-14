# AEQ Manager 2.0

Aplicação de gestão da Avaliação Externa da Qualidade (AEQ) de um laboratório clínico:
receção de relatórios dos organizadores, extração, validação, avaliação, casos/CAPA e relatório mensal.

Estado actual: **fatia 0 — núcleo científico e esquema da base** (ver `STATUS.md`). Ainda não há API nem interface.

## Base de dados local (opcional)

1. Copiar `.env.example` para `.env` e escolher uma password local.
2. `docker compose up -d db`
3. `set -a; source .env; set +a; uv run alembic upgrade head`
4. Para os testes de integração: `AEQ_TEST_ADMIN_URL=postgresql://aeq:<password>@localhost:5432/postgres uv run pytest`

## Correr os testes (passo a passo)

1. Instalar o `uv` (gestor de Python): https://docs.astral.sh/uv/getting-started/installation/
2. Abrir o Terminal na pasta do projecto.
3. Instalar dependências: `uv sync`
4. Correr os testes: `uv run pytest`
5. Verificar estilo e tipos: `uv run ruff check .` e `uv run mypy`

## Organização

```
backend/src/aeq/domain/   Núcleo científico (Python puro, sem BD, rede ou interface)
  values.py               Modelo de valor: literal, operador, Decimal, censurados, ausentes
  metrics.py              D%, z, z', zeta, En, SDI + reconciliação reportado vs recalculado
  criteria.py             Critérios com vigência e score normalizado S = (x − X)/L_adm
  analytes.py             Regras de identidade (beta-hCG 185 ≠ 3784)
  taxonomy.py             Taxonomia de falhas em dois níveis
  monthly_report.py       Indicadores do relatório mensal do Core
backend/tests/            Testes (pytest + Hypothesis)
docs/                     Invariantes científicos e decisões de arquitectura (ADR)
```
