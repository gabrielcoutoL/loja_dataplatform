"""Utilitários dos testes do Airflow. Não precisa mexer aqui."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
DAGS_DIR = RAIZ / "dags"
ENTIDADES = ["produtos", "clientes", "pedidos", "pagamentos"]
FUSO = "America/Sao_Paulo"


def obter_dag(dagbag, dag_id: str, ticket: str):
    dag = dagbag.dags.get(dag_id)
    if dag is None:
        if dagbag.import_errors:
            erros = "\n\n".join(f"{arq}:\n{msg[-1500:]}" for arq, msg in dagbag.import_errors.items())
            pytest.fail(f"erro ao importar DAGs:\n{erros}")
        pytest.skip(f"PENDENTE: {ticket} (falta a DAG {dag_id})")
    return dag


def tarefa(dag, task_id: str):
    try:
        return dag.get_task(task_id)
    except Exception:
        pytest.fail(f"a DAG {dag.dag_id} não tem a task {task_id} (tem: {sorted(dag.task_ids)})")


def pools() -> dict[str, int]:
    saida = subprocess.run([sys.executable, "-m", "airflow", "pools", "list", "--output", "json"], capture_output=True, text=True, check=True)
    inicio = saida.stdout.find("[")
    return {p["pool"]: int(p["slots"]) for p in json.loads(saida.stdout[inicio:])}


def nomes_de_assets(condicao) -> set[str]:
    nome = getattr(condicao, "name", None)
    if nome and not hasattr(condicao, "objects"):
        return {nome}
    nomes: set[str] = set()
    for item in getattr(condicao, "objects", []) or []:
        nomes |= nomes_de_assets(item)
    return nomes


def importar_arquivo_de_dag(nome_arquivo: str):
    caminho = DAGS_DIR / nome_arquivo
    if not caminho.exists():
        pytest.skip(f"PENDENTE (falta dags/{nome_arquivo})")
    spec = importlib.util.spec_from_file_location(f"_dag_{caminho.stem}", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def lake_real() -> Path:
    return Path(os.environ.get("LAKE_DIR", "/opt/airflow/data/lake"))
