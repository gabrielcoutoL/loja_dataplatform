"""Infraestrutura dos testes de aceite. Não precisa mexer aqui.

- Sobe a API fake numa thread (porta livre), só para os testes.
- Aponta LOJA_API_URL, credenciais e LAKE_DIR para essa API e para uma pasta temporária.
- Se o código de um ticket ainda não existe, o teste aparece como SKIPPED com "PENDENTE"
  (veja _apoio.py).
"""

from __future__ import annotations

import os
import socket
import threading
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]


def pytest_configure(config):
    config.addinivalue_line("markers", "ambiente: precisa do docker compose rodando (LOJA-00)")
    config.addinivalue_line("markers", "airflow: roda dentro do container do Airflow")


# -----------------------------------------------------------------------------
# API fake numa thread
# -----------------------------------------------------------------------------
def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def api_url():
    import uvicorn

    from api_loja.app import app

    porta = _porta_livre()
    servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="warning"))
    thread = threading.Thread(target=servidor.run, daemon=True)
    thread.start()
    for _ in range(100):
        if servidor.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{porta}"
    servidor.should_exit = True
    thread.join(timeout=5)


@pytest.fixture(scope="session")
def lake_sessao(tmp_path_factory) -> Path:
    return tmp_path_factory.mktemp("lake")


@pytest.fixture
def ambiente(api_url, lake_sessao, monkeypatch) -> Path:
    """Variáveis de ambiente apontando para a API de teste e um lake temporário."""
    monkeypatch.setenv("LOJA_API_URL", api_url)
    monkeypatch.setenv("LOJA_CLIENT_ID", "estudos")
    monkeypatch.setenv("LOJA_CLIENT_SECRET", "segredo-local")
    monkeypatch.setenv("LAKE_DIR", str(lake_sessao))
    return lake_sessao


@pytest.fixture
def caos():
    """Liga falhas na API de teste. Sempre desliga no fim do teste."""
    from api_loja.app import Caos, estado

    def ligar(**kwargs) -> None:
        with estado.lock:
            estado.caos = Caos(**kwargs)
            estado.contador = 0

    yield ligar
    estado.resetar()


@pytest.fixture
def requisicoes():
    """Quantas requisições de dados a API de teste recebeu desde o início do teste."""
    from api_loja.app import estado

    with estado.lock:
        estado.contador = 0
    return lambda: estado.contador


@pytest.fixture
def tokens_emitidos():
    from api_loja.app import estado

    return lambda: list(estado.tokens)
