"""LOJA-10 — Marts: fato incremental, itens, produtos, receita diária e unit test."""

from datetime import date
from decimal import Decimal

import pytest

from _dbt import Projeto, colunas, exige_sucesso, modelo, rel


@pytest.fixture(scope="module")
def build(tmp_path_factory):
    p = Projeto(tmp_path_factory.mktemp("loja10"))
    p.dbt("seed")
    p.dbt("build", "--exclude", "path:snapshots", "dim_clientes+", ok=False)
    return p, p.manifest()


def _d(v) -> Decimal:
    return Decimal(str(v)).quantize(Decimal("0.01"))


def test_fct_pedidos(build):
    p, m = build
    node = modelo(m, "fct_pedidos", "LOJA-10")
    exige_sucesso(p, m, "fct_pedidos")
    assert colunas(p, m, "fct_pedidos") == [
        "pedido_id", "cliente_id", "status", "canal_venda", "pedido_em", "atualizado_em",
        "qtd_itens", "valor_pedido", "valor_pago", "status_pagamento",
    ]
    n, pago = p.consulta(f"select count(*), sum(valor_pago) from {rel(m, 'fct_pedidos')}")[0]
    assert n == 958, f"{n} linhas: a fato tem 1 linha por pedido"
    assert _d(pago) == Decimal("577574.10"), f"soma de valor_pago = {pago}"
    status = dict(p.consulta(f"select status_pagamento, count(*) from {rel(m, 'fct_pedidos')} group by 1"))
    assert status == {"quitado": 824, "em_aberto": 93, "estornado": 40, "parcial": 1}, status
    itens = p.consulta(f"select sum(qtd_itens) from {rel(m, 'fct_pedidos')}")[0][0]
    assert itens == 4758


def test_fct_pedidos_incremental(build):
    p, m = build
    node = modelo(m, "fct_pedidos", "LOJA-10")
    cfg = node["config"]
    assert cfg["materialized"] == "incremental"
    assert cfg.get("unique_key") in ("pedido_id", ["pedido_id"])
    assert "is_incremental()" in node["raw_code"]
    antes = p.consulta(f"select count(*), sum(valor_pago) from {rel(m, 'fct_pedidos')}")[0]
    p.dbt("run", "--select", "fct_pedidos")  # segunda execução: incremental
    assert p.consulta(f"select count(*), sum(valor_pago) from {rel(m, 'fct_pedidos')}")[0] == antes


def test_fct_itens_e_dim_produtos(build):
    p, m = build
    modelo(m, "fct_itens_pedido", "LOJA-10")
    exige_sucesso(p, m, "fct_itens_pedido", "dim_produtos")
    assert colunas(p, m, "fct_itens_pedido") == [
        "pedido_id", "produto_id", "categoria", "quantidade", "preco_unitario", "valor_item", "pedido_em", "status_pedido",
    ]
    n, total = p.consulta(f"select count(*), sum(valor_item) from {rel(m, 'fct_itens_pedido')}")[0]
    assert (n, _d(total)) == (2406, Decimal("672064.20"))
    assert p.consulta(f"select count(*) from {rel(m, 'dim_produtos')}")[0][0] == 25


def test_receita_diaria(build):
    p, m = build
    node = modelo(m, "mart_receita_diaria", "LOJA-10")
    exige_sucesso(p, m, "mart_receita_diaria")
    assert "{%" in node["raw_code"] and "for " in node["raw_code"], "gere as colunas de método com um loop Jinja"
    assert colunas(p, m, "mart_receita_diaria") == [
        "dia", "receita_cartao", "receita_pix", "receita_boleto", "receita_voucher", "receita_total",
    ]
    linhas = {r[0]: tuple(_d(v) for v in r[1:]) for r in p.consulta(f"select * from {rel(m, 'mart_receita_diaria')}")}
    assert len(linhas) == 25
    assert linhas[date(2026, 11, 1)] == tuple(map(Decimal, ("17448.50", "7485.00", "0.00", "130.00", "25063.50")))
    assert sum(v[-1] for v in linhas.values()) == Decimal("577574.10")


def test_unit_test_status_pagamento(build):
    p, m = build
    modelo(m, "fct_pedidos", "LOJA-10")
    uts = [u for u in m["unit_tests"].values() if u["model"] == "fct_pedidos"]
    assert uts, "falta um unit test para fct_pedidos"
    esperados = set()
    for u in uts:
        esperados |= {str(linha.get("status_pagamento")) for linha in (u["expect"].get("rows") or [])}
    assert {"quitado", "parcial", "em_aberto", "estornado"} <= esperados, f"status cobertos: {esperados}"
    proc = p.dbt("test", "--select", "fct_pedidos,test_type:unit", ok=False)
    assert proc.returncode == 0, proc.stdout[-2000:]
