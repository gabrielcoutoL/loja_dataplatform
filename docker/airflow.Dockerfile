# Airflow 3 + dependências da extração + dbt num ambiente separado.
ARG AIRFLOW_VERSION=3.4.0
FROM apache/airflow:${AIRFLOW_VERSION}-python3.12
ARG AIRFLOW_VERSION=3.4.0

# dbt fica num venv próprio: as dependências dele brigam com as do Airflow.
USER root
RUN python -m venv /opt/dbt-venv \
 && /opt/dbt-venv/bin/pip install --no-cache-dir "dbt-core>=1.12,<1.13" "dbt-duckdb>=1.11"

# Bibliotecas que o código de src/ingestao usa (rodam dentro das tasks).
USER airflow
RUN pip install --no-cache-dir \
    "apache-airflow==${AIRFLOW_VERSION}" \
    "astronomer-cosmos>=1.10" \
    requests tenacity pandas pandera pyarrow duckdb tzdata pytest

ENV PYTHONPATH=/opt/airflow/src \
    DBT_BIN=/opt/dbt-venv/bin/dbt \
    DBT_PROJECT_DIR=/opt/airflow/dbt_loja \
    DBT_PROFILES_DIR=/opt/airflow/dbt_loja
