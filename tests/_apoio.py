"""Funções de apoio dos testes. Não precisa mexer aqui."""

from __future__ import annotations

import importlib
from datetime import date, datetime, time as dtime, timedelta

import pytest


def pendente(ticket: str, detalhe: str = "") -> None:
    pytest.skip(f"PENDENTE: {ticket}" + (f" ({detalhe})" if detalhe else ""))


def importar(modulo: str, atributo: str, ticket: str):
    """Importa algo do seu código; se não existir ainda, marca o teste como PENDENTE."""
    try:
        mod = importlib.import_module(modulo)
    except ModuleNotFoundError as exc:
        if exc.name and (exc.name == modulo or modulo.startswith(exc.name + ".")):
            pendente(ticket, f"falta o módulo {modulo}")
        raise
    if not hasattr(mod, atributo):
        pendente(ticket, f"falta {modulo}.{atributo}")
    return getattr(mod, atributo)


# -----------------------------------------------------------------------------
# Gabarito dos dados (direto do gerador, sem passar pela API)
# -----------------------------------------------------------------------------
def janela_local(dia: date, dias: int = 1) -> tuple[datetime, datetime]:
    from api_loja.gerador import TZ

    inicio = datetime.combine(dia, dtime(0), tzinfo=TZ)
    return inicio, inicio + timedelta(days=dias)


def verdade(recurso: str, dia: date, dias: int = 1) -> list[dict]:
    from api_loja import gerador

    if recurso == "produtos":
        return gerador.produtos()
    return gerador.consultar(recurso, *janela_local(dia, dias))
