"""LOJA-12 — DAG de transformação com dbt, disparada pelos Assets do bronze."""

import pytest

pytest.importorskip("airflow.sdk", reason="Testes do Airflow rodam dentro do container: docker compose exec airflow pytest tests/orquestracao")

import duckdb  # noqa: E402
import pendulum  # noqa: E402

from _af import ENTIDADES, FUSO, lake_real, nomes_de_assets, obter_dag, pools, tarefa  # noqa: E402

ASSETS = {f"loja_bronze_{e}" for e in ENTIDADES}


def test_ingestao_publica_os_assets(dagbag):
    dag = obter_dag(dagbag, "loja_ingestao", "LOJA-05")
    for entidade in ENTIDADES:
        nomes = {getattr(a, "name", None) for a in tarefa(dag, f"extrair_{entidade}").outlets}
        if f"loja_bronze_{entidade}" not in nomes:
            pytest.skip("PENDENTE: LOJA-12 (as extrações ainda não publicam os Assets)")


def test_agendada_pelos_assets(dagbag):
    dag = obter_dag(dagbag, "loja_transformacao", "LOJA-12")
    assert type(dag.timetable).__name__ == "AssetTriggeredTimetable", "a DAG deve ser agendada por Assets"
    assert nomes_de_assets(dag.timetable.asset_condition) == ASSETS
    assert type(dag.timetable.asset_condition).__name__ == "AssetAll", "só roda quando as 4 entidades forem atualizadas"
    assert dag.max_active_runs == 1


def test_tasks_dbt(dagbag):
    dag = obter_dag(dagbag, "loja_transformacao", "LOJA-12")
    freshness, build = tarefa(dag, "dbt_source_freshness"), tarefa(dag, "dbt_build")
    assert "dbt_source_freshness" in build.upstream_task_ids
    assert freshness.pool == "duckdb" and build.pool == "duckdb"
    assert pools().get("duckdb") == 1, "crie o pool duckdb com 1 vaga"


def test_executa_o_dbt(dagbag, tmp_path, monkeypatch):
    dag = obter_dag(dagbag, "loja_transformacao", "LOJA-12")
    if not (lake_real() / "bronze").exists():
        pytest.skip("PENDENTE: LOJA-06 (o lake real precisa ter dados)")
    # como em produção: primeiro a ingestão de ontem (dados frescos), depois a transformação
    ingestao = obter_dag(dagbag, "loja_ingestao", "LOJA-05")
    hoje = pendulum.now(FUSO).replace(hour=1, minute=0, second=0, microsecond=0)
    assert ingestao.test(logical_date=hoje).state == "success", "a ingestão de ontem falhou"
    banco = tmp_path / "warehouse_teste.duckdb"
    monkeypatch.setenv("DUCKDB_PATH", str(banco))
    execucao = dag.test()
    assert execucao.state == "success", f"a execução terminou como {execucao.state} (veja o log do dbt acima)"
    con = duckdb.connect(str(banco), read_only=True)
    try:
        assert con.execute("select count(*) from main.fct_pedidos").fetchone()[0] > 0
    finally:
        con.close()
