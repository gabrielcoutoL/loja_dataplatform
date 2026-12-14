from airflow.sdk import dag, task
import pendulum
from datetime import timedelta

FUSO = "America/Sao_Paulo"

@dag(
    dag_id= "extracao_bronze",
    schedule= "0 1 * * *",
    start_date= pendulum.datetime(2026, 11, 2, tz=FUSO),
    catchup= False,
    tags=["bronze","extract"],
    default_args={
        "retries": 2,
        "retry_delay": timedelta(seconds=30),
        "retry_exponential_backoff": True,
        "execution_timeout": timedelta(minutes=5),
    }
)
def extract_bronze():

    @task(pool="api_loja")

    def extrair_endpoints(entidade:str, dia: )