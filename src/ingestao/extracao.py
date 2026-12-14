import logging
import os
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pandera.pandas as pa

from ingestao.api import buscar_todos
from ingestao.contratos import CONTRATOS

logger = logging.getLogger(__name__)

FUSO = ZoneInfo("America/Sao_Paulo")

ENTIDADES_VALIDAS = ["clientes", "pedidos", "pagamentos", "produtos"]

LIMITE_INVALIDAS = 0.05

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


class ContratoViolado(Exception):
    pass


def completar_colunas(registros: list[dict], entidade: str) -> pd.DataFrame:

    df = pd.DataFrame(registros)

    for coluna in COLUNAS[entidade]:
        if coluna not in df.columns:
            df[coluna] = pd.NA

    df = df.astype(COLUNAS[entidade])
    extras = [c for c in df.columns if c not in COLUNAS[entidade]]

    return df[list(COLUNAS[entidade]) + extras]


def caminho(camada: str, entidade: str, dia: date) -> Path:
    lake = Path(os.getenv("LAKE_DIR", "data/lake"))
    return lake / camada / entidade / f"dt={dia.isoformat()}" / f"{entidade}.parquet"


def gravar(df: pd.DataFrame, camada: str, entidade: str, dia: date) -> Path:
    arquivo = caminho(camada, entidade, dia)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(arquivo, index=False)

    return arquivo


def separar_invalidas(
    df: pd.DataFrame, entidade: str
) -> tuple[pd.DataFrame, pd.DataFrame]:

    try:
        CONTRATOS[entidade].validate(df, lazy=True)
        return df, df.iloc[0:0]
    except pa.errors.SchemaErrors as erros:
        falhas = erros.failure_cases

    estruturais = falhas[falhas["index"].isna()]
    if not estruturais.empty:
        detalhes = estruturais[["column", "check"]].to_dict("records")
        raise ContratoViolado(f"{entidade}: erro de estrutura {detalhes}")

    falhas = falhas.assign(
        index=falhas["index"].astype(int),
        motivo=falhas["column"].astype(str) + ": " + falhas["check"].astype(str),
    )
    motivos = (
        falhas.drop_duplicates(["index", "motivo"])
        .groupby("index")["motivo"]
        .agg("; ".join)
    )

    invalidas = df.loc[motivos.index].assign(_motivo=motivos)
    validas = df.drop(index=motivos.index)

    return validas, invalidas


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
        "linhas_quarentena": 0,
        "arquivo": None,
    }
    if entidade == "pedidos":
        resumo["linhas_itens"] = 0
        resumo["linhas_itens_quarentena"] = 0

    if not dados:
        logger.info("%s: nenhum registro em %s", entidade, dia)
        return resumo

    extraido_em = datetime.now(UTC)

    lotes = {entidade: dados}

    if entidade == "pedidos":
        itens_pedido = []

        for registro in dados:
            for item in registro.get("itens") or []:
                itens_pedido.append({"pedido_id": registro["id"], **item})

        lotes["pedidos"] = [
            {k: v for k, v in registro.items() if k != "itens"} for registro in dados
        ]
        lotes["itens_pedido"] = itens_pedido

    separados = {}
    for nome, registros in lotes.items():
        if not registros:
            continue
        df = completar_colunas(registros, nome)
        df["_extraido_em"] = extraido_em
        separados[nome] = separar_invalidas(df, nome)

    for nome, (validas, invalidas) in separados.items():
        if invalidas.empty:
            caminho("quarentena", nome, dia).unlink(missing_ok=True)
        else:
            arquivo_quarentena = gravar(invalidas, "quarentena", nome, dia)
            logger.warning(
                "%s %s: %s linhas na quarentena (%s)",
                nome,
                dia,
                len(invalidas),
                arquivo_quarentena,
            )

    for nome, (validas, invalidas) in separados.items():
        proporcao = len(invalidas) / (len(validas) + len(invalidas))
        if proporcao > LIMITE_INVALIDAS:
            raise ContratoViolado(
                f"{nome} {dia}: {len(invalidas)} linhas inválidas ({proporcao:.1%}), "
                f"acima do limite de {LIMITE_INVALIDAS:.0%}. Nada foi gravado no bronze."
            )

    for nome, (validas, invalidas) in separados.items():
        arquivo = gravar(validas, "bronze", nome, dia)
        logger.info("%s %s: %s linhas gravadas em %s", nome, dia, len(validas), arquivo)

        if nome == "itens_pedido":
            resumo["linhas_itens"] = len(validas)
            resumo["linhas_itens_quarentena"] = len(invalidas)
        else:
            resumo["linhas"] = len(validas)
            resumo["linhas_quarentena"] = len(invalidas)
            resumo["arquivo"] = str(arquivo)

    return resumo
