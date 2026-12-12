"""Utilitários para os testes do dbt (LOJA-08 a 11). Não precisa mexer aqui.

Os testes rodam o SEU projeto em dbt_loja/ contra um lake de referência
(tests/fixtures/lake, 25 dias de dados) e um banco DuckDB temporário. Assim o
resultado não depende do que já está no seu data/.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

RAIZ = Path(__file__).resolve().parents[1]
DBT_DIR = RAIZ / "dbt_loja"
LAKE_REFERENCIA = Path(__file__).resolve().parent / "fixtures" / "lake"


def _dbt_exe() -> str:
    nome = "dbt.exe" if os.name == "nt" else "dbt"
    local = Path(sys.executable).parent / nome
    return str(local) if local.exists() else (shutil.which("dbt") or "dbt")


def _fim(texto: str, n: int = 50) -> str:
    return "\n".join(texto.strip().splitlines()[-n:])


class Projeto:
    """Uma execução isolada do projeto dbt_loja (banco e target próprios)."""

    def __init__(self, pasta: Path, lake: Path = LAKE_REFERENCIA) -> None:
        if not (DBT_DIR / "dbt_project.yml").exists():
            pytest.skip("PENDENTE: LOJA-08 (falta dbt_loja/dbt_project.yml)")
        self.pasta = pasta
        self.banco = pasta / "warehouse.duckdb"
        self.target = pasta / "target"
        self.resultados_build: dict[str, dict] | None = None
        self.env = {
            **os.environ,
            "LAKE_DIR": lake.as_posix(),
            "DUCKDB_PATH": self.banco.as_posix(),
            "DBT_SEND_ANONYMOUS_USAGE_STATS": "false",
            "DBT_USE_COLORS": "false",
            "PYTHONUTF8": "1",
        }

    def dbt(self, *args: str, ok: bool = True) -> subprocess.CompletedProcess:
        cmd = [_dbt_exe(), *args, "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR),
               "--target-path", str(self.target), "--log-path", str(self.pasta / "logs")]
        proc = subprocess.run(cmd, cwd=DBT_DIR, env=self.env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        if ok and proc.returncode != 0:
            pytest.fail(f"`dbt {' '.join(args)}` falhou. Fim da saída:\n{_fim(proc.stdout + proc.stderr)}")
        if args and args[0] == "build" and (self.target / "run_results.json").exists():
            self.resultados_build = self.resultados()
        return proc

    def manifest(self) -> dict:
        return json.loads((self.target / "manifest.json").read_text(encoding="utf-8"))

    def resultados(self) -> dict[str, dict]:
        rr = json.loads((self.target / "run_results.json").read_text(encoding="utf-8"))
        return {r["unique_id"]: r for r in rr["results"]}

    def consulta(self, sql: str) -> list[tuple]:
        con = duckdb.connect(str(self.banco), read_only=True)
        try:
            return con.execute(sql).fetchall()
        finally:
            con.close()

    def show(self, sql: str) -> list[dict]:
        proc = self.dbt("show", "--inline", sql, "--output", "json", "--log-format", "json", "--limit", "1000")
        for linha in proc.stdout.splitlines():
            try:
                evento = json.loads(linha)
            except json.JSONDecodeError:
                continue
            if evento.get("info", {}).get("name") == "ShowNode":
                return json.loads(evento["data"]["preview"])
        pytest.fail("não encontrei o resultado do `dbt show`")


def modelo(m: dict, nome: str, ticket: str) -> dict:
    node = m["nodes"].get(f"model.loja.{nome}")
    if node is None:
        pytest.skip(f"PENDENTE: {ticket} (falta o modelo {nome})")
    return node


def exige_sucesso(projeto: Projeto, m: dict, *nomes: str) -> None:
    resultados = projeto.resultados_build or projeto.resultados()
    for nome in nomes:
        uid = f"model.loja.{nome}"
        r = resultados.get(uid)
        assert r is not None, f"{nome} não rodou no dbt build"
        assert r["status"] == "success", f"{nome} terminou com {r['status']}: {r.get('message')}"


def colunas(projeto: Projeto, m: dict, nome: str) -> list[str]:
    rel = m["nodes"][f"model.loja.{nome}"]["relation_name"]
    con = duckdb.connect(str(projeto.banco), read_only=True)
    try:
        return [d[0] for d in con.execute(f"select * from {rel} limit 0").description]
    finally:
        con.close()


def tipos(projeto: Projeto, m: dict, nome: str) -> dict[str, str]:
    rel = m["nodes"][f"model.loja.{nome}"]["relation_name"]
    return {c: t for c, t, *_ in projeto.consulta(f"describe select * from {rel}")}


def rel(m: dict, nome: str) -> str:
    return m["nodes"][f"model.loja.{nome}"]["relation_name"]


def testes_de_dados(m: dict) -> list[dict]:
    return [n for n in m["nodes"].values() if n["resource_type"] == "test" and n.get("test_metadata")]


def achar_teste(m: dict, modelo_nome: str, coluna: str, tipo: str) -> list[dict]:
    return [
        t for t in testes_de_dados(m)
        if t.get("attached_node") == f"model.loja.{modelo_nome}"
        and t.get("column_name") == coluna
        and t["test_metadata"]["name"] == tipo
    ]


def copiar_lake_ate(destino: Path, ultimo_dia: str) -> None:
    """Copia as partições do lake de referência até `ultimo_dia` (AAAA-MM-DD), inclusive."""
    for arquivo in (LAKE_REFERENCIA / "bronze").rglob("*.parquet"):
        dia = arquivo.parent.name.removeprefix("dt=")
        if dia <= ultimo_dia:
            alvo = destino / arquivo.relative_to(LAKE_REFERENCIA)
            if not alvo.exists():
                alvo.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(arquivo, alvo)
