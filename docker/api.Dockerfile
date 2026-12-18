# Imagem da API (FastAPI) e da linha de comandos (aeq.cli).
# Imagens base multi-arquitectura: funciona em Mac M1/M2 (arm64) e em PCs/servidores (amd64).
FROM python:3.13-slim

# uv: gestor de pacotes Python usado no projecto (versão fixa para builds reprodutíveis).
RUN pip install --no-cache-dir "uv==0.11.32"

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

WORKDIR /app

# 1.º só as dependências (camada em cache enquanto uv.lock não mudar).
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# 2.º o código e as tabelas de configuração versionadas (critérios, ETa, mapeamentos).
# O código procura config/ relativamente à raiz do repositório, por isso mantém-se a estrutura.
COPY alembic.ini ./
COPY backend ./backend
COPY config ./config
RUN uv sync --frozen --no-dev

# Utilizador sem privilégios dentro do contentor.
RUN useradd --system --uid 10001 aeq && mkdir -p /app/data/documentos && chown -R aeq /app/data
USER aeq

COPY --chmod=755 docker/api-entrypoint.sh /usr/local/bin/api-entrypoint.sh
EXPOSE 8000
ENTRYPOINT ["api-entrypoint.sh"]
CMD ["uvicorn", "aeq.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
