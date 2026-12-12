"""API da Loja Exemplo (fake, para estudos).

Rode com:  uv run python -m api_loja      (ou pelo docker compose)
Docs:      http://localhost:8000/docs
"""

from __future__ import annotations

import os
import secrets
import threading
import time
from datetime import datetime, timedelta

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from api_loja import gerador

CLIENT_ID = os.getenv("LOJA_CLIENT_ID", "estudos")
CLIENT_SECRET = os.getenv("LOJA_CLIENT_SECRET", "segredo-local")
TOKEN_TTL = int(os.getenv("LOJA_TOKEN_TTL_SEGUNDOS", "900"))
TAMANHO_MAXIMO = 500
JANELA_MAXIMA = timedelta(days=31)


class Caos(BaseModel):
    """Falhas simuladas. 0 desliga cada uma."""

    erro_a_cada: int = 0           # a cada N requisições de dados, responde 503
    limite_por_segundo: int = 0    # acima disso, 429 com Retry-After
    latencia_ms: int = 0           # atraso em toda requisição de dados
    token_max_usos: int = 0        # token expira depois de N usos (401)
    corromper_percentual: int = 0  # % dos registros com id nulo


def _caos_inicial() -> Caos:
    return Caos(
        erro_a_cada=int(os.getenv("LOJA_CAOS_ERRO_A_CADA", "0")),
        limite_por_segundo=int(os.getenv("LOJA_CAOS_LIMITE_POR_SEGUNDO", "0")),
        latencia_ms=int(os.getenv("LOJA_CAOS_LATENCIA_MS", "0")),
        token_max_usos=int(os.getenv("LOJA_CAOS_TOKEN_MAX_USOS", "0")),
        corromper_percentual=int(os.getenv("LOJA_CAOS_CORROMPER_PERCENTUAL", "0")),
    )


class _Estado:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.caos = _caos_inicial()
        self.contador = 0
        self.janela_segundo = 0
        self.no_segundo = 0
        self.tokens: dict[str, dict] = {}

    def resetar(self) -> None:
        with self.lock:
            self.caos = _caos_inicial()
            self.contador = 0
            self.no_segundo = 0


estado = _Estado()

app = FastAPI(
    title="API da Loja Exemplo",
    version="1.0.0",
    description=(
        "API de estudos que simula o sistema transacional de uma loja online.\n\n"
        "1. Peça um token em `POST /v1/auth/token`.\n"
        "2. Envie `Authorization: Bearer <token>` nas rotas de dados.\n\n"
        "Veja o README da pasta api_loja para regras de paginação, filtros e limites."
    ),
)


def _erro(status: int, mensagem: str, headers: dict | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"erro": mensagem}, headers=headers)


@app.middleware("http")
async def middleware_caos_e_auth(request: Request, call_next):
    caminho = request.url.path
    if not caminho.startswith("/v1/") or caminho == "/v1/auth/token":
        return await call_next(request)

    caos = estado.caos
    if caos.latencia_ms:
        time.sleep(caos.latencia_ms / 1000)

    with estado.lock:
        estado.contador += 1
        contador = estado.contador
        agora_s = int(time.time())
        if agora_s != estado.janela_segundo:
            estado.janela_segundo, estado.no_segundo = agora_s, 0
        estado.no_segundo += 1
        no_segundo = estado.no_segundo

    if caos.limite_por_segundo and no_segundo > caos.limite_por_segundo:
        return _erro(429, "Limite de requisições excedido. Tente novamente mais tarde.", {"Retry-After": "1"})
    if caos.erro_a_cada and contador % caos.erro_a_cada == 0:
        return _erro(503, "Serviço temporariamente indisponível.")

    autorizacao = request.headers.get("authorization", "")
    if not autorizacao.lower().startswith("bearer "):
        return _erro(401, "Token ausente. Envie o header Authorization: Bearer <token>.")
    token = autorizacao.split(" ", 1)[1].strip()
    with estado.lock:
        info = estado.tokens.get(token)
        if info is None or info["expira_em"] < time.time():
            return _erro(401, "Token inválido ou expirado.")
        if caos.token_max_usos and info["usos"] >= caos.token_max_usos:
            return _erro(401, "Token inválido ou expirado.")
        info["usos"] += 1
    return await call_next(request)


# -----------------------------------------------------------------------------
# Autenticação
# -----------------------------------------------------------------------------
class PedidoToken(BaseModel):
    client_id: str
    client_secret: str


@app.post("/v1/auth/token", tags=["autenticação"])
def gerar_token(body: PedidoToken):
    """Troca client_id/client_secret por um token Bearer."""
    if body.client_id != CLIENT_ID or body.client_secret != CLIENT_SECRET:
        return _erro(401, "Credenciais inválidas.")
    token = secrets.token_urlsafe(24)
    with estado.lock:
        estado.tokens[token] = {"expira_em": time.time() + TOKEN_TTL, "usos": 0}
    return {"access_token": token, "token_type": "bearer", "expires_in": TOKEN_TTL}


# -----------------------------------------------------------------------------
# Dados
# -----------------------------------------------------------------------------
def _parse_data(nome: str, valor: str) -> datetime:
    try:
        momento = datetime.fromisoformat(valor.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{nome} não é uma data ISO 8601 válida: {valor!r}") from exc
    if momento.tzinfo is None:
        raise ValueError(f"{nome} precisa ter fuso horário (ex.: 2026-11-05T00:00:00-03:00 ou ...Z): {valor!r}")
    return momento


def _paginar(registros: list[dict], pagina: int, tamanho: int, semente: str) -> dict:
    total = len(registros)
    total_paginas = max(1, -(-total // tamanho))
    inicio = (pagina - 1) * tamanho
    dados = registros[inicio:inicio + tamanho]
    # Defeito conhecido do sistema de origem: às vezes a página repete o último registro da anterior.
    if pagina > 1 and dados and inicio > 0 and gerador._rng("dup", semente, pagina).random() < 0.3:
        dados = [registros[inicio - 1], *dados]
    return {
        "dados": dados,
        "paginacao": {"pagina": pagina, "tamanho": tamanho, "total_paginas": total_paginas, "total_registros": total},
    }


def _corromper(registros: list[dict], recurso: str) -> list[dict]:
    percentual = estado.caos.corromper_percentual
    if not percentual:
        return registros
    return [
        {**r, "id": None} if gerador._rng("corromper", recurso, r["id"]).random() < percentual / 100 else r
        for r in registros
    ]


def _consulta_por_janela(recurso: str, atualizado_desde: str, atualizado_ate: str, pagina: int, tamanho: int):
    try:
        desde = _parse_data("atualizado_desde", atualizado_desde)
        ate = _parse_data("atualizado_ate", atualizado_ate)
    except ValueError as exc:
        return _erro(400, str(exc))
    if ate <= desde:
        return _erro(400, "atualizado_ate precisa ser maior que atualizado_desde.")
    if ate - desde > JANELA_MAXIMA:
        return _erro(400, "A janela máxima é de 31 dias.")
    registros = _corromper(gerador.consultar(recurso, desde, ate), recurso)
    return _paginar(registros, pagina, tamanho, f"{recurso}|{atualizado_desde}|{atualizado_ate}|{tamanho}")


Pagina = Query(1, ge=1, description="Página (começa em 1).")
Tamanho = Query(100, ge=1, le=TAMANHO_MAXIMO, description="Registros por página (máx. 500).")
Desde = Query(..., description="Início da janela de atualização, inclusivo. ISO 8601 COM fuso.")
Ate = Query(..., description="Fim da janela de atualização, exclusivo. ISO 8601 COM fuso.")


@app.get("/v1/clientes", tags=["dados"])
def listar_clientes(atualizado_desde: str = Desde, atualizado_ate: str = Ate, pagina: int = Pagina, tamanho: int = Tamanho):
    """Clientes criados ou alterados na janela (versão mais recente de cada um)."""
    return _consulta_por_janela("clientes", atualizado_desde, atualizado_ate, pagina, tamanho)


@app.get("/v1/pedidos", tags=["dados"])
def listar_pedidos(atualizado_desde: str = Desde, atualizado_ate: str = Ate, pagina: int = Pagina, tamanho: int = Tamanho):
    """Pedidos criados ou alterados na janela (versão mais recente de cada um), com os itens."""
    return _consulta_por_janela("pedidos", atualizado_desde, atualizado_ate, pagina, tamanho)


@app.get("/v1/pagamentos", tags=["dados"])
def listar_pagamentos(atualizado_desde: str = Desde, atualizado_ate: str = Ate, pagina: int = Pagina, tamanho: int = Tamanho):
    """Pagamentos criados ou alterados na janela (versão mais recente de cada um)."""
    return _consulta_por_janela("pagamentos", atualizado_desde, atualizado_ate, pagina, tamanho)


@app.get("/v1/produtos", tags=["dados"])
def listar_produtos(pagina: int = Pagina, tamanho: int = Tamanho):
    """Catálogo completo de produtos (sem filtro de data)."""
    return _paginar(_corromper(gerador.produtos(), "produtos"), pagina, tamanho, f"produtos|{tamanho}")


# -----------------------------------------------------------------------------
# Utilidades (sem autenticação)
# -----------------------------------------------------------------------------
@app.get("/health", tags=["utilidades"])
def health():
    return {"status": "ok"}


@app.get("/admin/caos", tags=["utilidades"])
def ver_caos() -> Caos:
    """Falhas simuladas ativas."""
    return estado.caos


@app.put("/admin/caos", tags=["utilidades"])
def configurar_caos(caos: Caos) -> Caos:
    """Liga/desliga falhas simuladas sem reiniciar a API."""
    with estado.lock:
        estado.caos = caos
        estado.contador = 0
    return estado.caos


@app.delete("/admin/caos", tags=["utilidades"])
def resetar_caos() -> Caos:
    """Volta às falhas configuradas nas variáveis de ambiente."""
    estado.resetar()
    return estado.caos
