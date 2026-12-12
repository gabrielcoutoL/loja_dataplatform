"""LOJA-13 — Uma task por modelo do dbt com Cosmos."""

import pytest

pytest.importorskip("airflow.sdk", reason="Testes do Airflow rodam dentro do container: docker compose exec airflow pytest tests/orquestracao")

from _af import obter_dag  # noqa: E402


def test_uma_task_por_modelo(dagbag):
    dag = obter_dag(dagbag, "loja_transformacao_cosmos", "LOJA-13")
    ids = dag.task_ids
    for modelo in ("stg_loja__pedidos", "fct_pedidos", "dim_clientes", "mart_receita_diaria"):
        assert any(modelo in t for t in ids), f"não achei task para o modelo {modelo}: {sorted(ids)[:10]}..."
    dbt = [t for t in dag.tasks if type(t).__module__.startswith("cosmos")]
    assert len(dbt) >= 10
    assert all(t.pool == "duckdb" for t in dbt), "as tasks do dbt também usam o pool duckdb"
