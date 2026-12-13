import logging
import os
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from ingestao.api import buscar_todos

logger = logging.getLogger(__name__)

FUSO = ZoneInfo("America/Sao_Paulo")

ENTIDADES_VALIDAS = ["clientes", "pedidos", "pagamentos", "produtos"]

COLUNAS = {
    "clientes": {
        "id": "Int64",
        "nome": "string",
        "email": "string",
        "telefone": "string",
        "cidade": "string",
        "estado": "string",
        "criado_em": "string",
        "atualizado_em": "string",
    },
    "pedidos": {
        "id": "Int64",
        "cliente_id": "Int64",
        "status": "string",
        "valor_total_centavos": "Int64",
        "canal_venda": "string",
        "criado_em": "string",
        "atualizado_em": "string",
    },
    "itens_pedido": {
        "pedido_id": "Int64",
        "produto_id": "Int64",
        "quantidade": "Int64",
        "preco_unitario_centavos": "Int64",
    },
    "pagamentos": {
        "id": "Int64",
        "pedido_id": "Int64",
        "metodo": "string",
        "status": "string",
        "valor_centavos": "Int64",
        "criado_em": "string",
        "atualizado_em": "string",
    },
    "produtos": {
        "id": "Int64",
        "nome": "string",
        "categoria": "string",
        "preco_centavos": "Int64",
        "ativo": "boolean",
        "criado_em": "string",
        "atualizado_em": "string",
    },
}


def completar_colunas(registros: list[dict], entidade: str) -> pd.DataFrame:

    df = pd.DataFrame(registros)

    for coluna in COLUNAS[entidade]:
        if coluna not in df.columns:
            df[coluna] = pd.NA

    df = df.astype(COLUNAS[entidade])
    extras = [c for c in df.columns if c not in COLUNAS[entidade]]

    return df[list(COLUNAS[entidade]) + extras]


def caminho_bronze(entidade: str, dia: date) -> Path:
    lake = Path(os.getenv("LAKE_DIR", "data/lake"))
    return lake / "bronze" / entidade / f"dt={dia.isoformat()}" / f"{entidade}.parquet"


def gravar_bronze(
    registros: list[dict], entidade: str, dia: date, extraido_em: datetime
) -> Path:
    df = completar_colunas(registros, entidade)
    df["_extraido_em"] = extraido_em

    arquivo = caminho_bronze(entidade, dia)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(arquivo, index=False)

    return arquivo


def extrair(entidade: str, dia: date) -> dict:

    if entidade not in ENTIDADES_VALIDAS:
        raise ValueError(
            f"Entidade inválida: {entidade!r}. Use uma destas: {ENTIDADES_VALIDAS}"
        )

    params = {"tamanho": 500}

    if entidade != "produtos":
        inicio = datetime.combine(dia, time(0, 0), tzinfo=FUSO)
        fim = inicio + timedelta(days=1)
        params["atualizado_desde"] = inicio.isoformat()
        params["atualizado_ate"] = fim.isoformat()

    dados = buscar_todos(entidade, params)

    resumo = {
        "entidade": entidade,
        "dia": dia.isoformat(),
        "linhas": 0,
        "arquivo": None,
    }
    if entidade == "pedidos":
        resumo["linhas_itens"] = 0

    if not dados:
        logger.info("%s: nenhum registro em %s", entidade, dia)
        return resumo

    extraido_em = datetime.now(UTC)

    if entidade == "pedidos":
        itens_pedido = []

        for registro in dados:
            for item in registro.get("itens") or []:
                itens_pedido.append({"pedido_id": registro["id"], **item})

        dados = [
            {k: v for k, v in registro.items() if k != "itens"} for registro in dados
        ]

        gravar_bronze(itens_pedido, "itens_pedido", dia, extraido_em)
        resumo["linhas_itens"] = len(itens_pedido)

    arquivo = gravar_bronze(dados, entidade, dia, extraido_em)
    resumo["linhas"] = len(dados)
    resumo["arquivo"] = str(arquivo)

    logger.info("%s %s: %s linhas gravadas em %s", entidade, dia, len(dados), arquivo)

    return resumo
