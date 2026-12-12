"""Gerador determinístico dos dados da Loja Exemplo.

Tudo é calculado a partir de uma semente por dia: pedir os pedidos de
05/11/2026 hoje ou daqui a um ano devolve exatamente os mesmos registros.
É isso que permite reprocessar (backfill) e testar.

Cada entidade tem VERSÕES: o pedido muda de status, o cliente muda de
endereço, o pagamento é estornado. A API devolve, para uma janela de
atualização [desde, ate), a versão mais recente de cada registro que teve
alguma versão dentro da janela.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Sao_Paulo")
UTC = timezone.utc

DATA_ABERTURA = date(2026, 11, 1)
DATA_CANAL_VENDA = date(2026, 11, 20)  # a partir daqui os pedidos trazem o campo canal_venda
CLIENTE_INEXISTENTE = 999999

# Quanto tempo depois de criado um registro ainda pode mudar
LOOKBACK = {"clientes": 31, "pedidos": 15, "pagamentos": 15}

PRODUTOS_BASE = [
    ("Camiseta Básica", "vestuario", 4990),
    ("Camiseta Estampada", "vestuario", 6990),
    ("Calça Jeans", "vestuario", 15990),
    ("Bermuda Sarja", "vestuario", 8990),
    ("Moletom Canguru", "vestuario", 18990),
    ("Jaqueta Corta-vento", "vestuario", 22990),
    ("Tênis Casual", "calcados", 24990),
    ("Tênis de Corrida", "calcados", 39990),
    ("Chinelo", "calcados", 3990),
    ("Bota Couro", "calcados", 34990),
    ("Boné", "acessorios", 5990),
    ("Mochila", "acessorios", 14990),
    ("Carteira", "acessorios", 7990),
    ("Óculos de Sol", "acessorios", 12990),
    ("Relógio Digital", "acessorios", 19990),
    ("Meia (kit 3)", "vestuario", 2990),
    ("Cinto", "acessorios", 6990),
    ("Garrafa Térmica", "casa", 8990),
    ("Caneca", "casa", 3490),
    ("Toalha de Banho", "casa", 5990),
    ("Jogo de Lençol", "casa", 12990),
    ("Almofada", "casa", 4490),
    ("Fone Bluetooth", "eletronicos", 21990),
    ("Carregador Turbo", "eletronicos", 8990),
    ("Caixa de Som", "eletronicos", 29990),
]

CIDADES = {
    "SP": ["São Paulo", "Campinas", "Santos", "Ribeirão Preto"],
    "MG": ["Belo Horizonte", "Uberlândia", "Bom Despacho", "Juiz de Fora"],
    "RJ": ["Rio de Janeiro", "Niterói", "Petrópolis"],
    "PR": ["Curitiba", "Londrina", "Maringá"],
    "RS": ["Porto Alegre", "Caxias do Sul"],
    "BA": ["Salvador", "Feira de Santana"],
    "PE": ["Recife", "Olinda"],
    "GO": ["Goiânia", "Anápolis"],
    "SC": ["Florianópolis", "Joinville"],
    "CE": ["Fortaleza"],
    "DF": ["Brasília"],
    "AM": ["Manaus"],
}
PESO_UF = {"SP": 30, "MG": 15, "RJ": 12, "PR": 7, "RS": 7, "BA": 6, "PE": 4, "GO": 4, "SC": 5, "CE": 4, "DF": 4, "AM": 2}

NOMES = ["Ana", "Bruno", "Carla", "Diego", "Elisa", "Fábio", "Gabriela", "Heitor", "Isabela", "João",
         "Karina", "Lucas", "Mariana", "Nicolas", "Olívia", "Pedro", "Rafaela", "Samuel", "Tatiane",
         "Vinícius", "Yasmin", "Gabriel", "Beatriz", "Rodrigo", "Larissa", "Thiago", "Camila", "Felipe"]
SOBRENOMES = ["Silva", "Souza", "Oliveira", "Santos", "Lima", "Pereira", "Costa", "Rodrigues", "Almeida",
              "Nascimento", "Araújo", "Melo", "Barbosa", "Ribeiro", "Martins", "Carvalho", "Rocha", "Lauar"]


def _rng(*partes: object) -> random.Random:
    semente = int(hashlib.sha256("|".join(map(str, partes)).encode()).hexdigest()[:16], 16)
    return random.Random(semente)


def _ts_local(valor: datetime) -> str:
    return valor.astimezone(TZ).isoformat(timespec="seconds")


def _ts_utc(valor: datetime) -> str:
    return valor.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _momento(dia: date, rng: random.Random, inicio_h: int, fim_h: int) -> datetime:
    segundos = rng.randint(inicio_h * 3600, fim_h * 3600 - 1)
    return datetime.combine(dia, time(0), tzinfo=TZ) + timedelta(seconds=segundos)


@dataclass
class Versao:
    atualizado_em: datetime
    registro: dict


@dataclass
class Entidade:
    id: int
    versoes: list[Versao] = field(default_factory=list)


# -----------------------------------------------------------------------------
# Produtos (catálogo fixo)
# -----------------------------------------------------------------------------
@lru_cache(maxsize=1)
def produtos() -> list[dict]:
    criado = datetime(2026, 10, 15, 9, 0, tzinfo=TZ)
    return [
        {
            "id": i,
            "nome": nome,
            "categoria": categoria,
            "preco_centavos": preco,
            "ativo": True,
            "criado_em": _ts_local(criado),
            "atualizado_em": _ts_local(criado),
        }
        for i, (nome, categoria, preco) in enumerate(PRODUTOS_BASE, start=1)
    ]


# -----------------------------------------------------------------------------
# Clientes
# -----------------------------------------------------------------------------
def _sujar_email(email: str, rng: random.Random) -> str:
    sorteio = rng.random()
    if sorteio < 0.15:
        return email.upper()
    if sorteio < 0.25:
        return f" {email} "
    if sorteio < 0.30:
        return email.capitalize()
    return email


def _sujar_uf(uf: str, rng: random.Random) -> str:
    sorteio = rng.random()
    if sorteio < 0.15:
        return uf.lower()
    if sorteio < 0.22:
        return f"{uf} "
    return uf


@lru_cache(maxsize=512)
def clientes_criados_em(dia: date) -> tuple[Entidade, ...]:
    if dia < DATA_ABERTURA:
        return ()
    rng = _rng("clientes", dia.isoformat())
    indice = (dia - DATA_ABERTURA).days
    quantidade = 40 if dia == DATA_ABERTURA else rng.randint(3, 8)
    entidades = []
    for i in range(quantidade):
        cid = indice * 100 + i + 1
        nome = f"{rng.choice(NOMES)} {rng.choice(SOBRENOMES)}"
        usuario = nome.lower().replace(" ", ".")
        for de, para in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ã", "a"), ("ç", "c"), ("ô", "o")):
            usuario = usuario.replace(de, para)
        email = None if rng.random() < 0.05 else _sujar_email(f"{usuario}{cid}@email.com", rng)
        uf = rng.choices(list(PESO_UF), weights=list(PESO_UF.values()))[0]
        cidade = rng.choice(CIDADES[uf])
        nome_sujo = f"  {nome} " if rng.random() < 0.1 else nome
        criado = _momento(dia, rng, 0, 6) if dia == DATA_ABERTURA else _momento(dia, rng, 0, 24)
        telefone = f"({rng.randint(11, 99)}) 9{rng.randint(1000, 9999)}-{rng.randint(1000, 9999)}"
        base = {
            "id": cid,
            "nome": nome_sujo,
            "email": email,
            "telefone": telefone,
            "cidade": cidade,
            "estado": _sujar_uf(uf, rng),
            "criado_em": _ts_local(criado),
        }
        versoes = [Versao(criado, {**base, "atualizado_em": _ts_local(criado)})]
        if rng.random() < 0.18:  # mudou de endereço
            quando = criado + timedelta(days=rng.randint(1, 25), hours=rng.randint(0, 12))
            nova_uf = rng.choices(list(PESO_UF), weights=list(PESO_UF.values()))[0]
            novo = {**versoes[-1].registro, "estado": _sujar_uf(nova_uf, rng), "cidade": rng.choice(CIDADES[nova_uf])}
            novo["atualizado_em"] = _ts_local(quando)
            versoes.append(Versao(quando, novo))
        if rng.random() < 0.06:  # trocou o email
            quando = versoes[-1].atualizado_em + timedelta(days=rng.randint(1, 5))
            novo = {**versoes[-1].registro, "email": f"{usuario}.{cid}@novoemail.com", "atualizado_em": _ts_local(quando)}
            versoes.append(Versao(quando, novo))
        entidades.append(Entidade(cid, versoes))
    return tuple(entidades)


def _clientes_ate(dia: date) -> list[int]:
    """Ids dos clientes criados ANTES do dia informado."""
    ids: list[int] = []
    atual = DATA_ABERTURA
    while atual < dia:
        ids.extend(e.id for e in clientes_criados_em(atual))
        atual += timedelta(days=1)
    return ids


@lru_cache(maxsize=512)
def _ids_clientes_antes(dia: date) -> tuple[int, ...]:
    return tuple(_clientes_ate(dia))


# -----------------------------------------------------------------------------
# Pedidos e pagamentos (nascem juntos: o ciclo de vida do pedido gera os pagamentos)
# -----------------------------------------------------------------------------
def _sujar_status(status: str, rng: random.Random) -> str:
    sorteio = rng.random()
    if sorteio < 0.07:
        return status.upper()
    if sorteio < 0.12:
        return f"{status.capitalize()} "
    return status


def _sujar_metodo(metodo: str, rng: random.Random) -> str:
    sorteio = rng.random()
    if sorteio < 0.06:
        return f" {metodo.upper()}"
    if sorteio < 0.10:
        return metodo.capitalize()
    return metodo


@lru_cache(maxsize=512)
def pedidos_e_pagamentos_criados_em(dia: date) -> tuple[tuple[Entidade, ...], tuple[Entidade, ...]]:
    if dia < DATA_ABERTURA:
        return (), ()
    rng = _rng("pedidos", dia.isoformat())
    indice = (dia - DATA_ABERTURA).days
    clientes_disponiveis = (
        [e.id for e in clientes_criados_em(DATA_ABERTURA)] if dia == DATA_ABERTURA else list(_ids_clientes_antes(dia))
    )
    catalogo = produtos()
    quantidade = rng.randint(25, 45) + (12 if dia.weekday() >= 5 else 0)
    pedidos: list[Entidade] = []
    pagamentos: list[Entidade] = []

    for i in range(quantidade):
        pid = indice * 1000 + i + 1
        criado = _momento(dia, rng, 8, 24)
        cliente_id = CLIENTE_INEXISTENTE if rng.random() < 0.006 else rng.choice(clientes_disponiveis)
        itens = []
        for produto in rng.sample(catalogo, rng.randint(1, 4)):
            itens.append({
                "produto_id": produto["id"],
                "quantidade": rng.randint(1, 3),
                "preco_unitario_centavos": produto["preco_centavos"],
            })
        total = sum(it["quantidade"] * it["preco_unitario_centavos"] for it in itens)
        base = {
            "id": pid,
            "cliente_id": cliente_id,
            "valor_total_centavos": total,
            "itens": itens,
            "criado_em": _ts_local(criado),
        }
        if dia >= DATA_CANAL_VENDA:
            base["canal_venda"] = rng.choices(["site", "app", "marketplace"], weights=[50, 35, 15])[0]

        linha_do_tempo: list[tuple[datetime, str]] = [(criado, "pendente")]
        pags: list[Entidade] = []

        if rng.random() < 0.08:  # desistiu antes de pagar
            linha_do_tempo.append((criado + timedelta(hours=rng.randint(1, 20)), "cancelado"))
        else:
            metodo = rng.choices(["cartao", "pix", "boleto"], weights=[50, 35, 15])[0]
            if metodo == "boleto":
                pago_em = criado + timedelta(days=rng.randint(1, 3), minutes=rng.randint(0, 600))
            else:
                pago_em = criado + timedelta(minutes=rng.randint(2, 360))
            seq = 1
            if metodo == "cartao" and rng.random() < 0.12:  # tentativa recusada antes
                recusado_em = pago_em - timedelta(minutes=rng.randint(1, 3))
                pags.append(_pagamento(pid * 10 + seq, pid, "cartao", "recusado", total, recusado_em, rng))
                seq += 1
            if metodo == "cartao" and total > 10000 and rng.random() < 0.2:  # divide com voucher
                voucher = rng.choice([1000, 2000, 5000])
                pags.append(_pagamento(pid * 10 + seq, pid, "cartao", "aprovado", total - voucher, pago_em, rng))
                pags.append(_pagamento(pid * 10 + seq + 1, pid, "voucher", "aprovado", voucher, pago_em, rng))
            else:
                pags.append(_pagamento(pid * 10 + seq, pid, metodo, "aprovado", total, pago_em, rng))
            linha_do_tempo.append((pago_em, "pago"))

            if rng.random() < 0.05:  # cancelado depois de pago: estorna
                cancelado_em = pago_em + timedelta(hours=rng.randint(1, 20))
                linha_do_tempo.append((cancelado_em, "cancelado"))
                for p in pags:
                    if p.versoes[-1].registro["status"] == "aprovado":
                        estornado = {**p.versoes[-1].registro, "status": "estornado", "atualizado_em": _ts_utc(cancelado_em)}
                        p.versoes.append(Versao(cancelado_em, estornado))
            else:
                enviado_em = pago_em + timedelta(hours=rng.randint(6, 48))
                linha_do_tempo.append((enviado_em, "enviado"))
                if rng.random() < 0.97:
                    linha_do_tempo.append((enviado_em + timedelta(days=rng.randint(1, 5), hours=rng.randint(0, 8)), "entregue"))

        versoes = [
            Versao(quando, {**base, "status": _sujar_status(status, rng), "atualizado_em": _ts_local(quando)})
            for quando, status in linha_do_tempo
        ]
        pedidos.append(Entidade(pid, versoes))
        pagamentos.extend(pags)

    return tuple(pedidos), tuple(pagamentos)


def _pagamento(pag_id: int, pedido_id: int, metodo: str, status: str, valor: int,
               quando: datetime, rng: random.Random) -> Entidade:
    if status == "aprovado" and rng.random() < 0.005:
        valor = -valor  # bug do sistema de pagamentos: valor negativo
    registro = {
        "id": pag_id,
        "pedido_id": pedido_id,
        "metodo": _sujar_metodo(metodo, rng),
        "status": status,
        "valor_centavos": valor,
        "criado_em": _ts_utc(quando),
        "atualizado_em": _ts_utc(quando),
    }
    return Entidade(pag_id, [Versao(quando, registro)])


# -----------------------------------------------------------------------------
# Consulta por janela de atualização
# -----------------------------------------------------------------------------
def _entidades(recurso: str, dia: date) -> tuple[Entidade, ...]:
    if recurso == "clientes":
        return clientes_criados_em(dia)
    pedidos, pagamentos = pedidos_e_pagamentos_criados_em(dia)
    return pedidos if recurso == "pedidos" else pagamentos


def consultar(recurso: str, desde: datetime, ate: datetime, agora: datetime | None = None) -> list[dict]:
    """Versão mais recente de cada registro que teve alguma versão em [desde, ate).

    Nada depois de `agora` é visível (o futuro ainda não aconteceu).
    Ordenado por (atualizado_em, id) para a paginação ser estável.
    """
    agora = agora or datetime.now(UTC)
    limite = min(ate, agora + timedelta(microseconds=1))
    resultado: list[tuple[datetime, int, dict]] = []
    primeiro_dia = desde.astimezone(TZ).date() - timedelta(days=LOOKBACK[recurso])
    ultimo_dia = ate.astimezone(TZ).date()
    dia = max(primeiro_dia, DATA_ABERTURA)
    while dia <= ultimo_dia:
        for entidade in _entidades(recurso, dia):
            dentro = [v for v in entidade.versoes if desde <= v.atualizado_em < limite]
            if dentro:
                ultima = max(dentro, key=lambda v: v.atualizado_em)
                resultado.append((ultima.atualizado_em, entidade.id, ultima.registro))
        dia += timedelta(days=1)
    resultado.sort(key=lambda t: (t[0], t[1]))
    return [registro for _, _, registro in resultado]
