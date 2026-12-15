from datetime import timedelta

import pendulum
from airflow.sdk import dag, task

FUSO = "America/Sao_Paulo"
ENTIDADES = ["clientes", "pedidos", "pagamentos", "produtos"]


@dag(
    dag_id="loja_ingestao",
    schedule="0 1 * * *",
    start_date=pendulum.datetime(2026, 11, 2, tz=FUSO),
    catchup=False,
    max_active_runs=3,
    tags=["loja", "ingestao"],
    default_args={
        "retries": 3,
        "retry_delay": timedelta(seconds=60),
        "retry_exponential_backoff": True,
        "execution_timeout": timedelta(minutes=10),
    },
)
def loja_ingestao():

    @task(pool="api_loja")
    def extrair_entidade(entidade: str, **context) -> dict:

        from ingestao.extracao import extrair

        execucao = pendulum.instance(context["logical_date"]).in_timezone(FUSO)
        dia = execucao.subtract(days=1).date()

        return extrair(entidade, dia)

    for entidade in ENTIDADES:
        extrair_entidade.override(task_id=f"extrair_{entidade}")(entidade)


loja_ingestao()
