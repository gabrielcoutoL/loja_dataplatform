"""LOJA-08 — Projeto dbt, profile, sources no lake e seed."""

from pathlib import Path

import pytest

from _dbt import Projeto


@pytest.fixture(scope="module")
def projeto(tmp_path_factory):
    p = Projeto(tmp_path_factory.mktemp("loja08"))
    p.dbt("seed")
    return p


def test_adapter_e_banco_por_variavel(projeto):
    m = projeto.manifest()
    assert m["metadata"]["adapter_type"] == "duckdb"
    assert Path(projeto.banco).exists(), "o banco deve ser criado no caminho da variável DUCKDB_PATH"


def test_sources(projeto):
    m = projeto.manifest()
    tabelas = {s["name"] for s in m["sources"].values() if s["source_name"] == "loja"}
    assert tabelas == {"clientes", "pedidos", "itens_pedido", "pagamentos", "produtos"}, f"tabelas da source loja: {sorted(tabelas)}"


@pytest.mark.parametrize(
    ("tabela", "linhas"),
    [("clientes", 222), ("pedidos", 2607), ("itens_pedido", 6513), ("pagamentos", 1050), ("produtos", 625)],
)
def test_source_le_todas_as_particoes(projeto, tabela, linhas):
    r = projeto.show(f"select count(*) as n, count(distinct dt) as dias from {{{{ source('loja', '{tabela}') }}}}")[0]
    assert r["n"] == linhas, f"{tabela}: {r['n']} linhas; o lake de referência tem {linhas}"
    assert r["dias"] == 25, "a coluna dt (da pasta dt=AAAA-MM-DD) precisa estar disponível"


def test_freshness_em_pedidos(projeto):
    m = projeto.manifest()
    pedidos = m["sources"]["source.loja.loja.pedidos"]
    loaded_at = pedidos["config"].get("loaded_at_field") or pedidos.get("loaded_at_field")
    fr = pedidos["config"].get("freshness") or pedidos.get("freshness") or {}
    assert loaded_at == "_extraido_em"
    assert (fr.get("warn_after") or {}).get("count") is not None and (fr.get("error_after") or {}).get("count") is not None


def test_seed_estados(projeto):
    m = projeto.manifest()
    seed = m["nodes"].get("seed.loja.estados")
    assert seed, "falta a seed estados"
    r = projeto.consulta(f"select count(*), count(distinct regiao) from {seed['relation_name']}")[0]
    assert r == (27, 5)
    colunas = [c for c, *_ in projeto.consulta(f"describe select * from {seed['relation_name']}")]
    assert colunas == ["uf", "nome", "regiao"]
