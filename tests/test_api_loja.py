"""Sanidade da API fake (já vem pronta). Se isto falhar, o problema não é seu código."""

import requests


def _token(api_url):
    r = requests.post(f"{api_url}/v1/auth/token", json={"client_id": "estudos", "client_secret": "segredo-local"}, timeout=5)
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_health(api_url):
    assert requests.get(f"{api_url}/health", timeout=5).json() == {"status": "ok"}


def test_exige_token(api_url):
    assert requests.get(f"{api_url}/v1/produtos", timeout=5).status_code == 401


def test_produtos(api_url):
    corpo = requests.get(f"{api_url}/v1/produtos", headers=_token(api_url), timeout=5).json()
    assert corpo["paginacao"]["total_registros"] == 25


def test_data_sem_fuso_da_400(api_url):
    r = requests.get(f"{api_url}/v1/pedidos", headers=_token(api_url), timeout=5,
                     params={"atualizado_desde": "2026-11-05T00:00:00", "atualizado_ate": "2026-11-06T00:00:00"})
    assert r.status_code == 400


def test_pedidos_do_dia(api_url):
    r = requests.get(f"{api_url}/v1/pedidos", headers=_token(api_url), timeout=5,
                     params={"atualizado_desde": "2026-11-05T00:00:00-03:00", "atualizado_ate": "2026-11-06T00:00:00-03:00"})
    corpo = r.json()
    assert r.status_code == 200 and corpo["paginacao"]["total_registros"] == 100
