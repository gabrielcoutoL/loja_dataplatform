"""LOJA-09 — Staging: deduplicar versões, tipar, limpar e testar."""

from datetime import datetime
from decimal import Decimal

import pytest

from _dbt import Projeto, achar_teste, colunas, exige_sucesso, modelo, rel, tipos

COLUNAS = {
    "stg_loja__clientes": ["cliente_id", "nome", "email", "telefone", "cidade", "estado", "criado_em", "atualizado_em"],
    "stg_loja__pedidos": ["pedido_id", "cliente_id", "status", "canal_venda", "valor_total", "criado_em", "atualizado_em"],
    "stg_loja__itens_pedido": ["pedido_id", "produto_id", "quantidade", "preco_unitario"],
    "stg_loja__pagamentos": ["pagamento_id", "pedido_id", "metodo", "status", "valor", "criado_em", "atualizado_em"],
    "stg_loja__produtos": ["produto_id", "nome", "categoria", "preco", "ativo"],
}
LINHAS = {
    "stg_loja__clientes": 198, "stg_loja__pedidos": 958, "stg_loja__itens_pedido": 2406,
    "stg_loja__pagamentos": 1031, "stg_loja__produtos": 25,
}


@pytest.fixture(scope="module")
def build(tmp_path_factory):
    p = Projeto(tmp_path_factory.mktemp("loja09"))
    p.dbt("build", "--select", "path:models/staging", "--exclude-resource-type", "unit_test", ok=False)
    return p, p.manifest()


@pytest.mark.parametrize("nome", list(COLUNAS))
def test_colunas_e_grao(build, nome):
    p, m = build
    modelo(m, nome, "LOJA-09")
    exige_sucesso(p, m, nome)
    assert colunas(p, m, nome) == COLUNAS[nome]
    n = p.consulta(f"select count(*) from {rel(m, nome)}")[0][0]
    assert n == LINHAS[nome], f"{nome}: {n} linhas, esperado {LINHAS[nome]} (uma por registro, só a versão mais recente)"


def test_datas_em_horario_de_brasilia(build):
    p, m = build
    modelo(m, "stg_loja__pagamentos", "LOJA-09")
    for nome in ("stg_loja__clientes", "stg_loja__pedidos", "stg_loja__pagamentos"):
        t = tipos(p, m, nome)
        assert t["criado_em"] == "TIMESTAMP" and t["atualizado_em"] == "TIMESTAMP", f"{nome}: {t}"
    # a API manda pagamentos em UTC (Z): 2026-11-21T03:17:39Z = 21/11 00:17:39 em Brasília
    r = p.consulta(f"select criado_em from {rel(m, 'stg_loja__pagamentos')} where pagamento_id = 190051")[0][0]
    assert r == datetime(2026, 11, 21, 0, 17, 39)


def test_limpeza(build):
    p, m = build
    modelo(m, "stg_loja__clientes", "LOJA-09")
    cli = {r[0]: r for r in p.consulta(f"select cliente_id, nome, email, estado from {rel(m, 'stg_loja__clientes')}")}
    assert cli[4][1:] == ("Pedro Martins", "pedro.martins4@email.com", "SP")
    assert cli[3][2] == "yasmin.souza3@email.com" and cli[5][3] == "SP"
    status = {r[0] for r in p.consulta(f"select distinct status from {rel(m, 'stg_loja__pedidos')}")}
    assert status == {"pendente", "pago", "enviado", "entregue", "cancelado"}
    metodos = {r[0] for r in p.consulta(f"select distinct metodo from {rel(m, 'stg_loja__pagamentos')}")}
    assert metodos == {"cartao", "pix", "boleto", "voucher"}


def test_versao_mais_recente_e_valores_em_reais(build):
    p, m = build
    modelo(m, "stg_loja__pedidos", "LOJA-09")
    ped = {r[0]: r[1:] for r in p.consulta(f"select pedido_id, status, valor_total from {rel(m, 'stg_loja__pedidos')}")}
    assert ped[1][0] == "entregue" and ped[19005][0] == "enviado"
    assert Decimal(str(ped[19005][1])) == Decimal("279.50")


def test_macro_centavos(build):
    p, m = build
    modelo(m, "stg_loja__pedidos", "LOJA-09")
    for nome in ("stg_loja__pedidos", "stg_loja__pagamentos", "stg_loja__itens_pedido", "stg_loja__produtos"):
        macros = m["nodes"][f"model.loja.{nome}"]["depends_on"]["macros"]
        assert "macro.loja.centavos_para_reais" in macros, f"{nome} não usa o macro centavos_para_reais"


def test_testes_de_dados(build):
    p, m = build
    modelo(m, "stg_loja__pagamentos", "LOJA-09")
    exigidos = [
        ("stg_loja__clientes", "cliente_id", "unique"), ("stg_loja__clientes", "cliente_id", "not_null"),
        ("stg_loja__pedidos", "pedido_id", "unique"), ("stg_loja__pedidos", "pedido_id", "not_null"),
        ("stg_loja__pagamentos", "pagamento_id", "unique"), ("stg_loja__pagamentos", "pagamento_id", "not_null"),
        ("stg_loja__produtos", "produto_id", "unique"), ("stg_loja__produtos", "produto_id", "not_null"),
        ("stg_loja__pedidos", "status", "accepted_values"), ("stg_loja__pagamentos", "metodo", "accepted_values"),
        ("stg_loja__pagamentos", "status", "accepted_values"), ("stg_loja__pedidos", "cliente_id", "relationships"),
    ]
    faltando = [e for e in exigidos if not achar_teste(m, *e)]
    assert not faltando, "testes faltando (modelo, coluna, teste):\n" + "\n".join(map(str, faltando))
    rel_cliente = achar_teste(m, "stg_loja__pedidos", "cliente_id", "relationships")[0]
    assert rel_cliente["config"]["severity"].lower() == "warn"
    itens = [t for t in m["nodes"].values() if t["resource_type"] == "test"
             and "model.loja.stg_loja__itens_pedido" in t["depends_on"]["nodes"]]
    assert itens, "o grão de stg_loja__itens_pedido (pedido_id + produto_id) precisa de teste"
    resultados = p.resultados_build
    ruins = {uid: r["status"] for uid, r in resultados.items() if uid.startswith("test.") and r["status"] in ("fail", "error")}
    assert not ruins, f"testes falhando: {ruins}"
    assert resultados[rel_cliente["unique_id"]]["status"] == "warn", "o pedido do cliente 999999 deveria gerar WARN"
