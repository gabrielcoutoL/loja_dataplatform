"""LOJA-04 — Contrato de dados (pandera) e quarentena."""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from _apoio import importar, verdade

DIA_PAGAMENTO_NEGATIVO = date(2026, 11, 6)
PAGAMENTO_NEGATIVO = 50201


def _extrair():
    importar("ingestao.contratos", "__name__", "LOJA-04")
    return importar("ingestao", "extrair", "LOJA-03")


def _arquivo(lake: Path, camada: str, entidade: str, dia: date) -> Path:
    return lake / camada / entidade / f"dt={dia.isoformat()}" / f"{entidade}.parquet"


def test_valor_negativo_vai_para_quarentena(ambiente):
    resumo = _extrair()("pagamentos", DIA_PAGAMENTO_NEGATIVO)
    bronze = pd.read_parquet(_arquivo(ambiente, "bronze", "pagamentos", DIA_PAGAMENTO_NEGATIVO))
    assert PAGAMENTO_NEGATIVO not in set(bronze["id"]), "o pagamento com valor negativo não pode ir para o bronze"
    assert set(bronze["id"]) == {r["id"] for r in verdade("pagamentos", DIA_PAGAMENTO_NEGATIVO)} - {PAGAMENTO_NEGATIVO}
    arquivo = _arquivo(ambiente, "quarentena", "pagamentos", DIA_PAGAMENTO_NEGATIVO)
    assert arquivo.exists(), f"esperava a quarentena em {arquivo}"
    quarentena = pd.read_parquet(arquivo)
    linha = quarentena[quarentena["id"] == PAGAMENTO_NEGATIVO]
    assert not linha.empty and "_motivo" in quarentena.columns
    assert isinstance(linha["_motivo"].iloc[0], str) and linha["_motivo"].iloc[0].strip()
    assert resumo.get("linhas_quarentena", 0) >= 1


def test_dia_limpo_nao_gera_quarentena(ambiente):
    resumo = _extrair()("clientes", date(2026, 11, 9))
    assert resumo.get("linhas_quarentena") == 0
    assert not _arquivo(ambiente, "quarentena", "clientes", date(2026, 11, 9)).exists()


def test_coluna_nova_nao_quebra(ambiente):
    resumo = _extrair()("pedidos", date(2026, 11, 22))
    assert resumo["linhas"] > 0


def test_poucos_registros_ruins_segue(ambiente, caos):
    from api_loja.gerador import _rng

    caos(corromper_percentual=3)
    dia = date(2026, 11, 22)
    ids = {r["id"] for r in verdade("pedidos", dia)}
    ruins = {i for i in ids if _rng("corromper", "pedidos", i).random() < 0.03}
    assert 0 < len(ruins) / len(ids) <= 0.05
    resumo = _extrair()("pedidos", dia)
    bronze = pd.read_parquet(_arquivo(ambiente, "bronze", "pedidos", dia))
    assert set(bronze["id"].dropna()) == ids - ruins
    assert bronze["id"].notna().all(), "id nulo chegou ao bronze"
    assert resumo["linhas_quarentena"] >= len(ruins)


def test_muitos_registros_ruins_interrompe(ambiente, caos, monkeypatch, tmp_path):
    monkeypatch.setenv("LAKE_DIR", str(tmp_path))
    caos(corromper_percentual=30)
    with pytest.raises(Exception):
        _extrair()("clientes", date(2026, 11, 5))
    assert not _arquivo(tmp_path, "bronze", "clientes", date(2026, 11, 5)).exists(), "com mais de 5% ruim, nada vai para o bronze"
    assert _arquivo(tmp_path, "quarentena", "clientes", date(2026, 11, 5)).exists(), "as linhas ruins ficam registradas na quarentena"
