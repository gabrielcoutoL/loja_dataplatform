"""LOJA-02 — Robustez: retry, limite de requisições, token expirado e logging."""

import logging
import time
from datetime import date

import pytest

from _apoio import importar, janela_local, verdade


def _buscar_todos():
    return importar("ingestao.api", "buscar_todos", "LOJA-01")


def _vinte_dias() -> dict:
    desde, ate = janela_local(date(2026, 11, 1), 20)
    return {"atualizado_desde": desde.isoformat(), "atualizado_ate": ate.isoformat()}


def _ids_esperados() -> set:
    return {r["id"] for r in verdade("pedidos", date(2026, 11, 1), 20)}


@pytest.mark.parametrize(
    "falha",
    [
        pytest.param({"erro_a_cada": 2}, id="503-intermitente"),
        pytest.param({"limite_por_segundo": 1}, id="429-limite"),
        pytest.param({"token_max_usos": 1}, id="401-token-expira"),
        pytest.param({"erro_a_cada": 2, "limite_por_segundo": 1, "token_max_usos": 2}, id="tudo-junto"),
    ],
)
def test_completa_mesmo_com_falhas(ambiente, caos, falha):
    buscar_todos = _buscar_todos()
    caos(**falha)
    registros = buscar_todos("pedidos", _vinte_dias())
    assert {r["id"] for r in registros} == _ids_esperados()


def test_nao_repete_erro_que_nao_e_temporario(ambiente, requisicoes):
    buscar_todos = _buscar_todos()
    sem_fuso = {"atualizado_desde": "2026-11-05T00:00:00", "atualizado_ate": "2026-11-06T00:00:00"}
    with pytest.raises(Exception):
        buscar_todos("pedidos", sem_fuso)
    assert requisicoes() == 1, f"um 400 não deve ser repetido (foram {requisicoes()} requisições)"


def test_desiste_quando_a_falha_nao_passa(ambiente, caos, requisicoes):
    buscar_todos = _buscar_todos()
    caos(erro_a_cada=1)
    inicio = time.monotonic()
    with pytest.raises(Exception):
        buscar_todos("produtos")
    assert requisicoes() <= 6, f"tentou {requisicoes()} vezes; o limite é 6"
    assert time.monotonic() - inicio < 90, "demorou demais para desistir"


def test_logs(ambiente, caos, caplog, tokens_emitidos):
    buscar_todos = _buscar_todos()
    caplog.set_level(logging.DEBUG)
    caos(erro_a_cada=2)
    buscar_todos("pedidos", _vinte_dias())
    nossos = [r for r in caplog.records if r.name == "ingestao" or r.name.startswith("ingestao.")]
    assert any(r.levelno == logging.INFO for r in nossos), "nenhum log INFO no logger 'ingestao'"
    assert any(r.levelno == logging.WARNING for r in nossos), "as novas tentativas deveriam gerar WARNING"
    textos = " ".join(r.getMessage() for r in caplog.records)
    vazados = [t for t in tokens_emitidos() if t in textos]
    assert not vazados, "o token apareceu no log"
