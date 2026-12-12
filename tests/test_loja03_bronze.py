"""LOJA-03 — Extração diária para o bronze."""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from _apoio import importar, janela_local, verdade

DIA = date(2026, 11, 5)
DIA_COM_CANAL = date(2026, 11, 21)


def _extrair():
    return importar("ingestao", "extrair", "LOJA-03")


def _arquivo(lake: Path, entidade: str, dia: date) -> Path:
    return lake / "bronze" / entidade / f"dt={dia.isoformat()}" / f"{entidade}.parquet"


def test_pedidos_do_dia(ambiente):
    resumo = _extrair()("pedidos", DIA)
    arquivo = _arquivo(ambiente, "pedidos", DIA)
    assert arquivo.exists(), f"esperava o arquivo {arquivo}"
    df = pd.read_parquet(arquivo)
    assert set(df["id"]) == {r["id"] for r in verdade("pedidos", DIA)}
    assert "itens" not in df.columns, "os itens vão para a entidade itens_pedido"
    assert {"id", "cliente_id", "status", "valor_total_centavos", "criado_em", "atualizado_em", "_extraido_em"} <= set(df.columns)
    assert {"entidade", "dia", "linhas", "arquivo"} <= set(resumo)
    assert resumo["entidade"] == "pedidos" and resumo["dia"] == DIA.isoformat()
    assert resumo["linhas"] == len(df) and Path(resumo["arquivo"]).resolve() == arquivo.resolve()


def test_extraido_em_em_utc(ambiente):
    _extrair()("clientes", DIA)
    df = pd.read_parquet(_arquivo(ambiente, "clientes", DIA))
    coluna = df["_extraido_em"]
    assert str(coluna.dt.tz) == "UTC", f"_extraido_em deve ser timestamp com fuso UTC (veio {coluna.dtype})"
    assert (datetime.now(UTC) - coluna.max().to_pydatetime()) < timedelta(minutes=10)


def test_so_registros_do_dia(ambiente):
    _extrair()("pedidos", DIA)
    df = pd.read_parquet(_arquivo(ambiente, "pedidos", DIA))
    inicio, fim = janela_local(DIA)
    momentos = df["atualizado_em"].map(lambda v: datetime.fromisoformat(str(v)))
    fora = df[(momentos < inicio) | (momentos >= fim)]
    assert fora.empty, f"{len(fora)} pedidos fora do dia {DIA} (horário de Brasília)"


def test_itens_pedido(ambiente):
    resumo = _extrair()("pedidos", DIA)
    arquivo = _arquivo(ambiente, "itens_pedido", DIA)
    assert arquivo.exists(), f"esperava o arquivo {arquivo}"
    df = pd.read_parquet(arquivo)
    assert {"pedido_id", "produto_id", "quantidade", "preco_unitario_centavos", "_extraido_em"} <= set(df.columns)
    esperado = {(p["id"], i["produto_id"]) for p in verdade("pedidos", DIA) for i in p["itens"]}
    assert set(zip(df["pedido_id"], df["produto_id"])) == esperado
    assert resumo.get("linhas_itens") == len(df)


COLUNAS_DOCUMENTADAS = {
    "clientes": {"id", "nome", "email", "telefone", "cidade", "estado", "criado_em", "atualizado_em"},
    "pedidos": {"id", "cliente_id", "status", "valor_total_centavos", "canal_venda", "criado_em", "atualizado_em"},
    "pagamentos": {"id", "pedido_id", "metodo", "status", "valor_centavos", "criado_em", "atualizado_em"},
    "produtos": {"id", "nome", "categoria", "preco_centavos", "ativo", "criado_em", "atualizado_em"},
}


@pytest.mark.parametrize("entidade", ["clientes", "pagamentos", "produtos"])
def test_demais_entidades(ambiente, entidade):
    _extrair()(entidade, DIA)
    df = pd.read_parquet(_arquivo(ambiente, entidade, DIA))
    assert set(df["id"]) == {r["id"] for r in verdade(entidade, DIA)}


@pytest.mark.parametrize("entidade", ["clientes", "pedidos", "pagamentos", "produtos"])
def test_todas_as_colunas_documentadas(ambiente, entidade):
    _extrair()(entidade, DIA)
    faltando = COLUNAS_DOCUMENTADAS[entidade] - set(pd.read_parquet(_arquivo(ambiente, entidade, DIA)).columns)
    assert not faltando, f"colunas documentadas que faltam no arquivo: {sorted(faltando)}"


def test_campo_novo_canal_venda(ambiente):
    extrair = _extrair()
    extrair("pedidos", DIA)
    antes = pd.read_parquet(_arquivo(ambiente, "pedidos", DIA))
    assert antes["canal_venda"].isna().all(), "antes de 20/11 a API não manda canal_venda: a coluna existe, mas vazia"
    extrair("pedidos", DIA_COM_CANAL)
    depois = pd.read_parquet(_arquivo(ambiente, "pedidos", DIA_COM_CANAL))
    assert depois["canal_venda"].notna().any(), "pedidos criados a partir de 20/11 trazem canal_venda"


def test_rodar_de_novo_nao_duplica(ambiente):
    extrair = _extrair()
    extrair("clientes", DIA)
    pasta = _arquivo(ambiente, "clientes", DIA).parent
    linhas = len(pd.read_parquet(pasta))
    extrair("clientes", DIA)
    assert [p.name for p in pasta.iterdir()] == ["clientes.parquet"], f"arquivos na partição: {[p.name for p in pasta.iterdir()]}"
    assert len(pd.read_parquet(pasta)) == linhas


def test_dia_sem_dados(ambiente):
    antes_da_abertura = date(2026, 10, 10)
    resumo = _extrair()("pedidos", antes_da_abertura)
    assert resumo["linhas"] == 0
    assert not _arquivo(ambiente, "pedidos", antes_da_abertura).exists()


def test_entidade_invalida(ambiente):
    with pytest.raises(ValueError):
        _extrair()("vendedores", DIA)
