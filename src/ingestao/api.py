import logging
import os

import requests
from tenacity import (
    RetryCallState,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

TIMEOUT = (5, 30)

logger = logging.getLogger(__name__)

espera_exponencial = wait_exponential(multiplier=1, min=1, max=30)


class RetriableError(Exception):
    def __init__(self, motivo: str, espera: float | None = None) -> None:
        super().__init__(motivo)
        self.espera = espera


def esperar(retry_state: RetryCallState) -> float:
    erro = retry_state.outcome.exception()

    if isinstance(erro, RetriableError) and erro.espera is not None:
        return erro.espera

    return espera_exponencial(retry_state)


def avisar_nova_tentativa(retry_state: RetryCallState) -> None:
    logger.warning(
        "Tentativa %s falhou (%s). Nova tentativa em %.1f s",
        retry_state.attempt_number,
        retry_state.outcome.exception(),
        retry_state.next_action.sleep,
    )


def ler_config() -> dict:
    return {
        "url": os.getenv("LOJA_API_URL", "http://localhost:8000").rstrip("/"),
        "client_id": os.environ["LOJA_CLIENT_ID"],
        "client_secret": os.environ["LOJA_CLIENT_SECRET"],
    }


def criar_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"Accept": "application/json"})

    return s


def get_token(session: requests.Session, config: dict) -> str:

    resposta = session.post(
        url=f"{config['url']}/v1/auth/token",
        json={
            "client_id": config["client_id"],
            "client_secret": config["client_secret"],
        },
        timeout=TIMEOUT,
    )

    resposta.raise_for_status()

    return resposta.json()["access_token"]


@retry(
    retry=retry_if_exception_type(
        (RetriableError, requests.ConnectionError, requests.Timeout)
    ),
    wait=esperar,
    stop=stop_after_attempt(6),
    before_sleep=avisar_nova_tentativa,
    reraise=True,
)
def buscar_pagina(
    session: requests.Session, config: dict, recurso: str, params: dict | None = None
) -> dict:

    response = session.get(
        url=f"{config['url']}/v1/{recurso}", params=params, timeout=TIMEOUT
    )

    if response.status_code == 401:
        token = get_token(session=session, config=config)
        session.headers["Authorization"] = f"Bearer {token}"
        raise RetriableError("401: token expirado, novo token obtido", espera=0)

    if response.status_code == 429:
        raise RetriableError(
            "429: limite de requisições",
            espera=float(response.headers.get("Retry-After", 1)),
        )

    if response.status_code >= 500:
        raise RetriableError(f"{response.status_code}: erro no servidor")

    response.raise_for_status()

    return response.json()


def buscar_todos(recurso: str, params: dict | None = None) -> list[dict]:

    dados = []

    config = ler_config()

    with criar_session() as s:
        token = get_token(session=s, config=config)
        s.headers["Authorization"] = f"Bearer {token}"

        params = dict(params or {})
        params["pagina"] = 1

        corpo = buscar_pagina(session=s, config=config, recurso=recurso, params=params)

        total_paginas = corpo["paginacao"]["total_paginas"]

        logger.info(
            "Endpoint: %s, pagina: %i de %i", recurso, params["pagina"], total_paginas
        )

        dados.extend(corpo["dados"])

        while corpo["paginacao"]["pagina"] < total_paginas:
            params["pagina"] += 1

            corpo = buscar_pagina(
                session=s, config=config, recurso=recurso, params=params
            )

            logger.info(
                "Endpoint: %s, pagina: %i de %i",
                recurso,
                params["pagina"],
                total_paginas,
            )

            dados.extend(corpo["dados"])

    return dados


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    pedidos = buscar_todos(
        "pedidos",
        {
            "atualizado_desde": "2026-11-01T00:00:00-03:00",
            "atualizado_ate": "2026-11-21T00:00:00-03:00",
        },
    )

    logger.info("Total de pedidos: %s", len(pedidos))
