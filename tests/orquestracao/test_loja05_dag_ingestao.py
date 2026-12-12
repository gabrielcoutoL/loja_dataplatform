"""LOJA-05 — Primeira DAG: ingestão diária."""

from datetime import timedelta

import pytest

pytest.importorskip("airflow.sdk", reason="Testes do Airflow rodam dentro do container: docker compose exec airflow pytest tests/orquestracao")

import pendulum  # noqa: E402

from _af import ENTIDADES, FUSO, obter_dag, pools, tarefa  # noqa: E402


def test_agendamento(dagbag):
    dag = obter_dag(dagbag, "loja_ingestao", "LOJA-05")
    assert type(dag.timetable).__name__ == "CronTriggerTimetable", f"timetable: {type(dag.timetable).__name__}"
    assert dag.timetable.expression == "0 1 * * *", f"cron: {dag.timetable.expression}"
    assert str(dag.timezone) == FUSO, f"fuso da DAG: {dag.timezone}"
    inicio = pendulum.instance(dag.start_date).in_timezone(FUSO)
    primeira = inicio.replace(hour=1, minute=0, second=0, microsecond=0)
    if primeira < inicio:
        primeira = primeira.add(days=1)
    assert primeira.subtract(days=1).date() == pendulum.date(2026, 11, 1), (
        f"com start_date {inicio}, a primeira execução agendada processaria {primeira.subtract(days=1).date()}"
    )
    assert dag.catchup is False
    assert "loja" in dag.tags


def test_tasks_de_extracao(dagbag):
    dag = obter_dag(dagbag, "loja_ingestao", "LOJA-05")
    ids = {f"extrair_{e}" for e in ENTIDADES}
    for task_id in sorted(ids):
        t = tarefa(dag, task_id)
        assert t.pool == "api_loja", f"{task_id}: pool {t.pool}"
        assert t.retries == 3, f"{task_id}: retries {t.retries}"
        assert t.execution_timeout == timedelta(minutes=10), f"{task_id}: execution_timeout {t.execution_timeout}"
        assert not (t.upstream_task_ids & ids), f"{task_id} deveria rodar em paralelo com as outras extrações"


def test_pool_api_loja(dagbag):
    obter_dag(dagbag, "loja_ingestao", "LOJA-05")
    assert pools().get("api_loja") == 2, "crie o pool api_loja com 2 vagas"


def test_executa_um_dia(dagbag, lake_temporario):
    dag = obter_dag(dagbag, "loja_ingestao", "LOJA-05")
    execucao = dag.test(logical_date=pendulum.datetime(2026, 11, 6, 1, tz=FUSO))
    assert execucao.state == "success", f"a execução terminou como {execucao.state}"
    for entidade in [*ENTIDADES, "itens_pedido"]:
        arquivo = lake_temporario / "bronze" / entidade / "dt=2026-11-05" / f"{entidade}.parquet"
        assert arquivo.exists(), f"a execução de 06/11 01:00 deveria gravar o dia 05/11: falta {arquivo}"
