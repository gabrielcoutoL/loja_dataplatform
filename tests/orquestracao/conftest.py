"""Fixtures dos testes do Airflow. Estes testes rodam DENTRO do container:

    docker compose exec airflow pytest tests/orquestracao
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
DAGS_DIR = RAIZ / "dags"


@pytest.fixture(scope="session")
def dagbag():
    from airflow.dag_processing.dagbag import DagBag

    return DagBag(dag_folder=str(DAGS_DIR))


@pytest.fixture
def lake_temporario(tmp_path, monkeypatch) -> Path:
    lake = tmp_path / "lake"
    monkeypatch.setenv("LAKE_DIR", str(lake))
    return lake


@pytest.fixture
def caos_api():
    import requests

    url = os.environ.get("LOJA_API_URL", "http://localhost:8000").rstrip("/")
    usado = []

    def ligar(**kwargs) -> None:
        requests.put(f"{url}/admin/caos", json=kwargs, timeout=5).raise_for_status()
        usado.append(True)

    yield ligar
    if usado:
        requests.delete(f"{url}/admin/caos", timeout=5)
