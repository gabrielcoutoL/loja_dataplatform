"""LOJA-07 — Falhas, alertas e resumo da execução."""

import json
from types import SimpleNamespace

import pytest

pytest.importorskip("airflow.sdk", reason="Testes do Airflow rodam dentro do container: docker compose exec airflow pytest tests/orquestracao")

import pendulum  # noqa: E402

from _af import ENTIDADES, FUSO, importar_arquivo_de_dag, obter_dag, tarefa  # noqa: E402


def _callbacks(task) -> list:
    cb = task.on_failure_callback
    return cb if isinstance(cb, list) else [cb] if cb else []


def test_callback_em_todas_as_extracoes(dagbag):
    dag = obter_dag(dagbag, "loja_ingestao", "LOJA-05")
    for entidade in ENTIDADES:
        nomes = [getattr(cb, "__name__", "") for cb in _callbacks(tarefa(dag, f"extrair_{entidade}"))]
        if "alertar_falha" not in nomes:
            pytest.skip("PENDENTE: LOJA-07 (falta o on_failure_callback alertar_falha)")


def test_alerta_gravado(lake_temporario):
    modulo = importar_arquivo_de_dag("loja_ingestao.py")
    if not hasattr(modulo, "alertar_falha"):
        pytest.skip("PENDENTE: LOJA-07 (falta a função alertar_falha)")
    ti = SimpleNamespace(dag_id="loja_ingestao", task_id="extrair_pedidos", run_id="manual__teste", try_number=2, map_index=-1)
    contexto = {
        "ti": ti, "task_instance": ti, "run_id": "manual__teste",
        "dag": SimpleNamespace(dag_id="loja_ingestao"), "task": SimpleNamespace(task_id="extrair_pedidos"),
        "dag_run": SimpleNamespace(run_id="manual__teste", dag_id="loja_ingestao"),
        "logical_date": pendulum.datetime(2026, 11, 7, 4, tz="UTC"), "ds": "2026-11-07",
        "exception": RuntimeError("API fora do ar"),
    }
    modulo.alertar_falha(contexto)
    arquivo = lake_temporario / "_controle" / "alertas.jsonl"
    assert arquivo.exists(), f"esperava o alerta em {arquivo}"
    alerta = json.loads(arquivo.read_text(encoding="utf-8").strip().splitlines()[-1])
    assert alerta.get("dag_id") == "loja_ingestao" and alerta.get("task_id") == "extrair_pedidos"
    assert alerta.get("run_id") == "manual__teste" and alerta.get("tentativa") == 2
    assert "2026-11-07" in str(alerta.get("logical_date")) and "API fora do ar" in str(alerta.get("erro"))


def test_resumo_roda_sempre(dagbag):
    dag = obter_dag(dagbag, "loja_ingestao", "LOJA-05")
    if "registrar_resumo" not in dag.task_ids:
        pytest.skip("PENDENTE: LOJA-07 (falta a task registrar_resumo)")
    t = dag.get_task("registrar_resumo")
    assert t.trigger_rule == "all_done", f"trigger_rule: {t.trigger_rule}"
    assert {f"extrair_{e}" for e in ENTIDADES} <= t.upstream_task_ids


def test_aguenta_a_api_instavel(dagbag, lake_temporario, caos_api):
    dag = obter_dag(dagbag, "loja_ingestao", "LOJA-05")
    if "registrar_resumo" not in dag.task_ids:
        pytest.skip("PENDENTE: LOJA-07 (falta a task registrar_resumo)")
    caos_api(erro_a_cada=3, limite_por_segundo=2)
    execucao = dag.test(logical_date=pendulum.datetime(2026, 11, 7, 1, tz=FUSO))
    assert execucao.state == "success", f"com a API instável a execução terminou como {execucao.state}"
    resumo = lake_temporario / "_controle" / "ingestao" / "dt=2026-11-06.json"
    assert resumo.exists(), f"esperava o resumo em {resumo}"
    conteudo = json.loads(resumo.read_text(encoding="utf-8"))
    assert set(ENTIDADES) <= set(conteudo), f"o resumo deve ter uma chave por entidade: {list(conteudo)}"
    assert conteudo["pedidos"]["linhas"] > 0
