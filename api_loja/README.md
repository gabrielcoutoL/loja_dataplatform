# API da Loja Exemplo — documentação

> Já vem pronta. Ela faz o papel do **sistema da loja** (o ERP/e-commerce de onde
> os dados saem). Você não mexe aqui: você **consome** esta API.

- Base URL local: `http://localhost:8000` (no docker compose, de dentro do Airflow: `http://api_loja:8000`)
- Documentação interativa (Swagger): `http://localhost:8000/docs`
- A loja abriu em **01/11/2026**. Antes disso não há dados.

## Autenticação

`POST /v1/auth/token` com JSON:

```json
{"client_id": "estudos", "client_secret": "segredo-local"}
```

Resposta:

```json
{"access_token": "abc...", "token_type": "bearer", "expires_in": 900}
```

Envie o token em todas as rotas `/v1/*`:

```
Authorization: Bearer abc...
```

Token inválido ou expirado → `401`.

## Rotas de dados

| Rota | Filtro de data | Descrição |
|---|---|---|
| `GET /v1/clientes` | obrigatório | Clientes criados ou alterados na janela |
| `GET /v1/pedidos` | obrigatório | Pedidos criados ou alterados na janela, com os itens |
| `GET /v1/pagamentos` | obrigatório | Pagamentos criados ou alterados na janela |
| `GET /v1/produtos` | não tem | Catálogo completo |

### Filtro de janela

| Parâmetro | Obrigatório | Descrição |
|---|---|---|
| `atualizado_desde` | sim | Início da janela, **inclusivo**. ISO 8601 **com fuso** |
| `atualizado_ate` | sim | Fim da janela, **exclusivo**. ISO 8601 **com fuso** |

Exemplos válidos: `2026-11-05T00:00:00-03:00`, `2026-11-05T03:00:00Z`.
Data sem fuso (`2026-11-05T00:00:00`) → `400`. Janela máxima: 31 dias.

Para cada registro que teve **alguma alteração dentro da janela**, a API devolve
a **versão mais recente dentro da janela**. Um pedido criado no dia 05 e
entregue no dia 08 aparece na janela do dia 05 (como estava no fim do dia 05) e
de novo na janela do dia 08 (já entregue).

### Paginação

| Parâmetro | Padrão | Descrição |
|---|---|---|
| `pagina` | 1 | Começa em 1 |
| `tamanho` | 100 | Máximo 500 |

Resposta:

```json
{
  "dados": [ ... ],
  "paginacao": {"pagina": 1, "tamanho": 100, "total_paginas": 4, "total_registros": 357}
}
```

### Campos

**clientes**: `id`, `nome`, `email`, `telefone`, `cidade`, `estado`, `criado_em`, `atualizado_em`

**pedidos**: `id`, `cliente_id`, `status`, `valor_total_centavos`, `itens` (lista de
`{produto_id, quantidade, preco_unitario_centavos}`), `canal_venda`, `criado_em`, `atualizado_em`

**pagamentos**: `id`, `pedido_id`, `metodo`, `status`, `valor_centavos`, `criado_em`, `atualizado_em`

**produtos**: `id`, `nome`, `categoria`, `preco_centavos`, `ativo`, `criado_em`, `atualizado_em`

Valores monetários são inteiros em **centavos**. Datas vêm em ISO 8601.

## Limites e erros

| Código | Quando | O que fazer |
|---|---|---|
| `400` | Parâmetro inválido | Corrigir a requisição (não adianta repetir) |
| `401` | Token ausente, inválido ou expirado | Pedir um token novo |
| `429` | Limite de requisições por segundo | Esperar o tempo do header `Retry-After` (segundos) |
| `503` | Instabilidade temporária | Tentar de novo depois |

Erros vêm como `{"erro": "mensagem"}`.

## Simulador de falhas (só no ambiente de estudos)

Sem autenticação. Muda o comportamento da API sem reiniciar:

```
GET    /admin/caos    → configuração atual
PUT    /admin/caos    → altera (JSON abaixo)
DELETE /admin/caos    → volta ao padrão das variáveis de ambiente
```

```json
{
  "erro_a_cada": 0,
  "limite_por_segundo": 0,
  "latencia_ms": 0,
  "token_max_usos": 0,
  "corromper_percentual": 0
}
```

| Campo | Efeito (0 desliga) |
|---|---|
| `erro_a_cada` | A cada N requisições de dados, responde `503` |
| `limite_por_segundo` | Acima de N requisições no mesmo segundo, responde `429` |
| `latencia_ms` | Atraso em toda requisição de dados |
| `token_max_usos` | O token expira depois de N usos |
| `corromper_percentual` | Essa porcentagem dos registros vem com `id` nulo |

Exemplo:

```bash
curl -X PUT localhost:8000/admin/caos -H "Content-Type: application/json" \
     -d '{"erro_a_cada": 4, "limite_por_segundo": 3}'
```

Os mesmos valores podem vir de variáveis de ambiente (`LOJA_CAOS_ERRO_A_CADA`,
`LOJA_CAOS_LIMITE_POR_SEGUNDO`, `LOJA_CAOS_LATENCIA_MS`, `LOJA_CAOS_TOKEN_MAX_USOS`,
`LOJA_CAOS_CORROMPER_PERCENTUAL`).
