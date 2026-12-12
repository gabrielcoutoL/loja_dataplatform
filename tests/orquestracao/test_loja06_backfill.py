"""LOJA-06 — Backfill de novembro e reprocessamento sem duplicar."""

import pytest

pytest.importorskip("airflow.sdk", reason="Testes do Airflow rodam dentro do container: docker compose exec airflow pytest tests/orquestracao")

import pendulum  # noqa: E402

from _af import ENTIDADES, lake_real, obter_dag  # noqa: E402


def test_max_active_runs(dagbag):
    dag = obter_dag(dagbag, "loja_ingestao", "LOJA-05")
    assert dag.max_active_runs == 3


def test_novembro_inteiro_no_lake(dagbag):
    obter_dag(dagbag, "loja_ingestao", "LOJA-05")
    bronze = lake_real() / "bronze"
    if not bronze.exists():
        pytest.skip("PENDENTE: LOJA-06 (faça o backfill de novembro)")
    faltando, repetidos = [], []
    for dia in pendulum.interval(pendulum.date(2026, 11, 1), pendulum.date(2026, 11, 30)).range("days"):
        for entidade in [*ENTIDADES, "itens_pedido"]:
            pasta = bronze / entidade / f"dt={dia.isoformat()}"
            arquivos = list(pasta.glob("*.parquet")) if pasta.exists() else []
            if not arquivos:
                faltando.append(f"{entidade}/dt={dia.isoformat()}")
            elif len(arquivos) > 1:
                repetidos.append(f"{entidade}/dt={dia.isoformat()} ({len(arquivos)} arquivos)")
    assert not faltando, f"{len(faltando)} partições faltando, ex.: {faltando[:5]}"
    assert not repetidos, f"partições com mais de um arquivo: {repetidos[:5]}"
