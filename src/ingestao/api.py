import os

import requests

TIMEOUT = (5, 30)


def ler_config() -> dict:
    return {
        "url": os.getenv("LOJA_API_URL", "http://localhost:8000").rstrip("/"),
        "client_id": os.getenv("LOJA_CLIENT_ID"),
        "client_secret": os.getenv("LOJA_CLIENT_SECRET"),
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


def buscar_pagina(
    session: requests.Session, config: dict, recurso: str, params: dict | None = None
) -> dict:

    response = session.get(
        url=f"{config['url']}/v1/{recurso}", params=params, timeout=TIMEOUT
    )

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

        dados.extend(corpo["dados"])

        while corpo["paginacao"]["pagina"] < total_paginas:
            params["pagina"] += 1

            corpo = buscar_pagina(
                session=s, config=config, recurso=recurso, params=params
            )

            dados.extend(corpo["dados"])

    return dados
