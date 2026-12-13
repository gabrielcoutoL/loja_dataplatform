import argparse
import logging
from datetime import date, timedelta

from ingestao.extracao import ENTIDADES_VALIDAS, extrair


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m ingestao",
        description="Extrai dados da API da loja para o bronze.",
    )
    parser.add_argument("entidade", choices=[*ENTIDADES_VALIDAS, "todas"])
    parser.add_argument(
        "dia", type=date.fromisoformat, help="primeiro dia (AAAA-MM-DD)"
    )
    parser.add_argument(
        "ate",
        type=date.fromisoformat,
        nargs="?",
        help="último dia, inclusivo (opcional)",
    )
    args = parser.parse_args()

    ultimo = args.ate or args.dia
    if ultimo < args.dia:
        parser.error("o último dia não pode ser antes do primeiro")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    entidades = ENTIDADES_VALIDAS if args.entidade == "todas" else [args.entidade]

    dia = args.dia
    while dia <= ultimo:
        for entidade in entidades:
            extrair(entidade, dia)
        dia += timedelta(days=1)


if __name__ == "__main__":
    main()
