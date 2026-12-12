"""LOJA-01 — Cliente da API: autenticação e paginação."""

from datetime import date

import pytest

from _apoio import importar, janela_local, verdade


def _buscar_todos():
    return importar("ingestao.api", "buscar_todos", "LOJA-01")


def _params(dia: date, dias: int) -> dict:
    desde, ate = janela_local(dia, dias)
    return {"atualizado_desde": desde.isoformat(), "atualizado_ate": ate.isoformat()}


def test_catalogo_de_produtos(ambiente):
    registros = _buscar_todos()("produtos")
    assert isinstance(registros, list) and all(isinstance(r, dict) for r in registros)
    assert {r["id"] for r in registros} == set(range(1, 26))


def test_le_todas_as_paginas(ambiente):
    registros = _buscar_todos()("pedidos", _params(date(2026, 11, 1), 20))
    esperado = {r["id"] for r in verdade("pedidos", date(2026, 11, 1), 20)}
    obtido = {r["id"] for r in registros}
    faltando = esperado - obtido
    assert not faltando, f"faltaram {len(faltando)} de {len(esperado)} pedidos: alguma página não foi lida"
    assert obtido <= esperado, "vieram pedidos fora da janela pedida"


def test_registros_chegam_como_a_api_devolve(ambiente):
    registros = _buscar_todos()("pedidos", _params(date(2026, 11, 5), 1))
    assert {"id", "cliente_id", "status", "itens", "criado_em", "atualizado_em"} <= set(registros[0])


def test_credencial_errada_gera_excecao(ambiente, monkeypatch):
    monkeypatch.setenv("LOJA_CLIENT_SECRET", "senha-errada")
    with pytest.raises(Exception):
        _buscar_todos()("produtos")


def test_erro_da_api_nao_e_silenciado(ambiente):
    sem_fuso = {"atualizado_desde": "2026-11-05T00:00:00", "atualizado_ate": "2026-11-06T00:00:00"}
    with pytest.raises(Exception):
        _buscar_todos()("pedidos", sem_fuso)
