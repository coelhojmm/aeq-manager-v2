# Instalação local (Mac M1/M2 ou PC) — passo a passo

Decisão de 18/12/2026: nesta fase a aplicação corre **no computador do responsável**, com Docker.
Alojamento web (cloud UE) fica para depois de revistas a segurança e a protecção de dados.

Tudo fica acessível só no próprio computador (`127.0.0.1`); ninguém na rede consegue abrir a app.

## O que é preciso (uma vez)

1. **Docker Desktop** — https://www.docker.com/products/docker-desktop/
   Num Mac M1/M2 escolher «Mac with Apple silicon». Abrir a aplicação e esperar que diga
   «Engine running». (Num computador da instituição pode ser preciso pedir à informática.)
2. **O projecto** — no GitHub, botão verde «Code» → «Download ZIP». Descompactar, por exemplo,
   em `Documentos/aeq-manager-v2`.
3. **(Opcional) cópia inicial dos dados** — o ficheiro `aeq_dados.dump` (resultados L2, L15,
   L13 e L77 de 2025, catálogo e equipamentos). Copiá-lo para a pasta `dados/` do projecto.
   Sem ele, a aplicação arranca vazia.

## Arrancar

1. Abrir o **Terminal** (Aplicações → Utilitários → Terminal).
2. Escrever `cd ` (com espaço), arrastar a pasta do projecto para a janela do Terminal e
   carregar em Enter.
3. Escrever `./arrancar.sh` e Enter.
   - A 1.ª vez demora alguns minutos (descarrega e constrói as imagens).
   - Se a base estiver vazia e existir `dados/aeq_dados.dump`, é carregada automaticamente.
   - Pede para criar a **conta de administrador** (palavra-passe com ≥ 15 caracteres; pode ser
     uma frase). Não é pedido de novo nas vezes seguintes.
4. O browser abre em **http://localhost:5173**.

Nas vezes seguintes basta abrir o Docker Desktop e correr `./arrancar.sh` outra vez.

## Parar

`./parar.sh` — os dados ficam guardados.

> **Atenção:** não usar `docker compose down -v`. O `-v` **apaga a base de dados**.

## Importar novos relatórios

Pôr os PDFs na pasta `dados/` e, no Terminal, na pasta do projecto:

```sh
docker compose exec api python -m aeq.cli importar --actor "José Coelho" /dados/RELATORIO.pdf
docker compose exec api python -m aeq.cli avaliar --actor "José Coelho"
```

## Actualizar para uma versão nova

**Use sempre a mesma pasta.** O Docker associa a base de dados ao nome da pasta; uma pasta com
outro nome arrancaria com uma base nova (vazia ou com a cópia inicial), e as alterações feitas
entretanto (ex.: a sua conta) não apareceriam — ficam guardadas, mas noutra base.

1. Pare a aplicação: `./parar.sh`.
2. Descarregue o ZIP novo do GitHub e descompacte-o (fica, por exemplo, em `Transferências`).
3. No Terminal, copie o conteúdo da pasta nova **para dentro** da pasta actual (o `.env` e a
   pasta `dados/` mantêm-se, porque não vêm no ZIP). Escreva `cp -R `, arraste a pasta nova para
   o Terminal, **acrescente `/.` no fim**, escreva um espaço, arraste a pasta actual e carregue
   em Enter. Fica assim:

       cp -R ~/Downloads/aeq-manager-v2-main/. ~/Documents/aeq-manager-v2

4. Na pasta actual, corra `./arrancar.sh`. As imagens são reconstruídas e as migrações da base
   aplicadas automaticamente; os dados mantêm-se.

## Cópia de segurança

```sh
docker compose exec -T db pg_dump -U aeq -d aeq -Fc > dados/copia_$(date +%Y-%m-%d).dump
```

## O que fica onde

| O quê | Onde |
|---|---|
| Base de dados | volume Docker `aeq_db` (não é uma pasta visível) |
| Palavra-passe da base | ficheiro `.env` (gerado no 1.º arranque; nunca vai para o Git) |
| PDFs e cópias de dados | pasta `dados/` (ignorada pelo Git) |

## Notas técnicas

- Imagens base multi-arquitectura (`python:3.13-slim`, `node:22-alpine`, `nginx`, `postgres:16-alpine`):
  funcionam em arm64 (Apple silicon) e amd64.
- `AEQ_COOKIE_SECURE=0` porque o acesso é por `http://localhost` (o Safari recusa cookies
  «Secure» sem HTTPS). Num servidor tem de passar a HTTPS e `1`.
- Portas: interface 5173, base 5432 (só local). Se já estiverem ocupadas:
  `AEQ_WEB_PORT=8080 AEQ_DB_PORT=5433 ./arrancar.sh`.
