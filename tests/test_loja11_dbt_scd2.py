"""LOJA-11 — Snapshot, dimensão SCD tipo 2 e receita por região na data do pedido.

O teste simula o dia a dia: roda o `dbt build` com o lake até 08/11, depois
até 16/11 e depois até 25/11, como o Airflow faria ao longo das semanas.
"""

from decimal import Decimal

import pytest

from _dbt import Projeto, colunas, copiar_lake_ate, exige_sucesso, modelo, rel


@pytest.fixture(scope="module")
def build(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("loja11")
    lake = pasta / "lake"
    p = Projeto(pasta, lake)
    for corte in ("2026-11-08", "2026-11-16", "2026-11-25"):
        copiar_lake_ate(lake, corte)
        p.dbt("build", ok=False)
    return p, p.manifest()


def test_snapshot(build):
    p, m = build
    node = m["nodes"].get("snapshot.loja.snap_clientes")
    if node is None:
        pytest.skip("PENDENTE: LOJA-11 (falta o snapshot snap_clientes)")
    cfg = node["config"]
    assert cfg["strategy"] == "timestamp" and cfg["updated_at"] == "atualizado_em"
    assert cfg["unique_key"] in ("cliente_id", ["cliente_id"])
    assert "model.loja.stg_loja__clientes" in node["depends_on"]["nodes"]
    fechadas = p.consulta(f"select count(*) from {node['relation_name']} where dbt_valid_to is not null")[0][0]
    assert fechadas == 12, f"{fechadas} versões fechadas; esperado 12 (clientes que mudaram entre as execuções)"


def test_dim_clientes(build):
    p, m = build
    modelo(m, "dim_clientes", "LOJA-11")
    exige_sucesso(p, m, "dim_clientes")
    assert colunas(p, m, "dim_clientes") == [
        "cliente_sk", "cliente_id", "nome", "email", "cidade", "estado", "regiao", "valido_de", "valido_ate", "atual",
    ]
    r = rel(m, "dim_clientes")
    linhas, clientes, atuais, sks = p.consulta(
        f"select count(*), count(distinct cliente_id), count(*) filter (where atual), count(distinct cliente_sk) from {r}")[0]
    assert (linhas, clientes, atuais, sks) == (210, 198, 198, 210)
    sem_regiao = p.consulta(f"select count(*) from {r} where regiao is null or regiao = 'desconhecida'")[0][0]
    assert sem_regiao == 0
    primeira_versao = p.consulta(f"""
        select count(*) from {r} d
        join {rel(m, 'stg_loja__clientes')} s using (cliente_id)
        where d.valido_de = (select min(valido_de) from {r} x where x.cliente_id = d.cliente_id)
          and d.valido_de <> s.criado_em""")[0][0]
    assert primeira_versao == 0, "a primeira versão de cada cliente deve valer desde o cadastro (criado_em)"


def test_receita_por_regiao_na_data_do_pedido(build):
    p, m = build
    modelo(m, "mart_receita_regiao", "LOJA-11")
    exige_sucesso(p, m, "mart_receita_regiao")
    assert colunas(p, m, "mart_receita_regiao") == ["dia", "regiao", "qtd_pedidos", "receita"]
    por_regiao = {
        reg: (Decimal(str(rec)).quantize(Decimal("0.01")), int(q))
        for reg, rec, q in p.consulta(f"select regiao, sum(receita), sum(qtd_pedidos) from {rel(m, 'mart_receita_regiao')} group by 1")
    }
    assert por_regiao == {
        "Centro-Oeste": (Decimal("24106.90"), 45),
        "Nordeste": (Decimal("82855.40"), 128),
        "Sudeste": (Decimal("380357.40"), 539),
        "Sul": (Decimal("83249.90"), 117),
        "desconhecida": (Decimal("7004.50"), 9),
    }, por_regiao
