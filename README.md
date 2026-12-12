# Loja Dataplatform

Projeto de estudo que simula o dia a dia de um time de dados: extrair dados de
uma API em Python, guardar num lake, transformar com **dbt** e orquestrar tudo
com **Airflow**. Roda 100% na sua máquina, sem nuvem.

O trabalho vem em **tickets** (`tickets/`), como no trabalho: cada um diz o
que precisa ser feito, e o como fica com você e com a documentação oficial.
Cada ticket tem um teste de aceite que diz se está pronto.

## Arquitetura

```
 API da loja  ──▶  Extração (Python)  ──▶  Lake local (bronze)  ──▶  dbt + DuckDB  ──▶  staging / marts
 (container,       src/ingestao/           data/lake/bronze/        dbt_loja/           data/warehouse.duckdb
  já pronta)       requests, retry,        <entidade>/dt=AAAA-MM-DD/
                   logging, pandera        *.parquet

                   └──────────────────── orquestrado pelo Airflow (dags/) ────────────────────┘
```

| Papel | Aqui | Equivalente na AWS |
|---|---|---|
| Fonte | API fake da loja (`api_loja/`) | API de um sistema real |
| Extração | `src/ingestao/` rodando numa task do Airflow | Lambda ou task |
| Lake (bronze) | `data/lake/` (Parquet por dia) | S3 |
| Catálogo | sources do dbt apontando para os arquivos | Glue |
| Motor | DuckDB | Athena |
| Transformação | dbt-duckdb | dbt-athena |
| Orquestração | Airflow no Docker | Airflow na EC2 / MWAA |

## Estrutura

```
loja_dataplatform/
├── api_loja/              API fake da loja (pronta — leia o README dela)
├── src/ingestao/          extração em Python              ← você escreve (LOJA-01 a 04)
├── dags/                  DAGs do Airflow                 ← você escreve (LOJA-05 a 07, 12, 13)
├── dbt_loja/              projeto dbt                     ← você cria (LOJA-08 a 11)
├── tickets/               os tickets, na ordem
├── tests/                 testes de aceite (não precisa mexer)
│   ├── fixtures/lake/     lake de referência usado pelos testes do dbt
│   └── orquestracao/      testes do Airflow (rodam dentro do container)
├── docker/                Dockerfiles do Airflow e da API
├── docker-compose.yml     Postgres + API + Airflow
└── data/                  lake e bancos DuckDB (fora do Git)
```

## Começando

Pré-requisitos: Docker Desktop rodando, uv e Git.

```bash
uv sync                          # dependências Python (extração, dbt, testes)
cp .env.example .env             # variáveis para rodar fora do Docker
docker compose up -d --build     # Postgres + API + Airflow (o 1º build demora alguns minutos)
```

- Airflow: http://localhost:8080 (sem login no modo local)
- API da loja: http://localhost:8000/docs

O Airflow leva 1 a 2 minutos para ficar pronto depois do `up`. Acompanhe com
`docker compose logs -f airflow`.

Depois siga o [quadro de tickets](tickets/README.md), começando pelo LOJA-00.

## Onde cada coisa roda

| O quê | Onde | Exemplo |
|---|---|---|
| Código de extração | sua máquina | `uv run --env-file .env python -m ingestao pedidos 2026-11-05` (extra do LOJA-03) |
| dbt (desenvolvimento) | sua máquina | `uv run --env-file .env dbt build` |
| dbt (o do Airflow) | container | `docker compose exec airflow /opt/dbt-venv/bin/dbt debug` |
| CLI do Airflow | container | `docker compose exec airflow airflow dags list` |
| Testes de Python e dbt | sua máquina | `uv run pytest` |
| Testes do Airflow | container | `docker compose exec airflow pytest tests/orquestracao` |

Rode sempre da **raiz do repositório**. O `.env` define os caminhos relativos a ela
(`data/lake`, `dbt_loja`...). Dentro do Docker, as variáveis vêm do
`docker-compose.yml`.

## Dados

- `data/lake/bronze/` — o que a extração grava
- `data/lake/quarentena/` — linhas que violaram o contrato
- `data/lake/_controle/` — alertas e resumos das execuções
- `data/warehouse.duckdb` — banco do dbt rodado pelo Airflow
- `data/warehouse_dev.duckdb` — banco do dbt rodado na sua máquina

São dois bancos porque o DuckDB aceita **um processo escrevendo por vez**. Se
você abrir um deles no DBeaver ou no DuckDB CLI enquanto o dbt roda, vai ver
erro de lock. Feche e rode de novo.

Os testes de Python e de dbt usam pastas temporárias e o lake de referência
(`tests/fixtures/lake`): eles não mexem no seu `data/`.

## Problemas comuns

- **Porta 8080 ou 8000 ocupada**: troque o lado esquerdo do `ports` no
  `docker-compose.yml` (ex.: `"8081:8080"`).
- **Mudei o Dockerfile ou preciso de uma biblioteca nova no Airflow**:
  `docker compose up -d --build`.
- **Quero zerar o Airflow** (histórico de execuções, pools): `docker compose down -v`.
  Os dados em `data/` continuam.
- **Quero zerar os dados**: apague o conteúdo de `data/` (menos o `.gitkeep`).

## Versões

Python 3.12 · Airflow 3.4 · dbt-core 1.12 + dbt-duckdb · DuckDB · pandas ·
pandera · FastAPI (só na API fake).
