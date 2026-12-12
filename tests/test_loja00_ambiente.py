"""LOJA-00 — Ambiente no ar. Rode com:  uv run pytest -m ambiente"""

import os

import pytest
import requests

pytestmark = pytest.mark.ambiente


def test_api_da_loja_no_ar():
    url = os.environ.get("LOJA_API_URL", "http://localhost:8000").rstrip("/")
    try:
        resposta = requests.get(f"{url}/health", timeout=5)
    except requests.ConnectionError:
        pytest.fail(f"API fora do ar em {url}. O docker compose está rodando?")
    assert resposta.json() == {"status": "ok"}


def test_airflow_no_ar():
    try:
        resposta = requests.get("http://localhost:8080/api/v2/monitor/health", timeout=5)
    except requests.ConnectionError:
        pytest.fail("Airflow fora do ar em http://localhost:8080. Veja `docker compose logs airflow`.")
    saude = resposta.json()
    assert saude["metadatabase"]["status"] == "healthy"
    assert saude["scheduler"]["status"] == "healthy", "o scheduler ainda não subiu (espere 1 minuto e rode de novo)"
