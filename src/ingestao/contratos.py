import pandas as pd
import pandera.pandas as pa

ISO_COM_FUSO = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})"
EMAIL = r"[^@\s]+@[^@\s]+\.[^@\s]+"
TELEFONE = r"\(\d{2}\) 9\d{4}-\d{4}"
UFS = [
    "AC",
    "AL",
    "AP",
    "AM",
    "BA",
    "CE",
    "DF",
    "ES",
    "GO",
    "MA",
    "MT",
    "MS",
    "MG",
    "PA",
    "PB",
    "PR",
    "PE",
    "PI",
    "RJ",
    "RN",
    "RS",
    "RO",
    "RR",
    "SC",
    "SP",
    "SE",
    "TO",
]
STATUS_PEDIDO = ["pendente", "pago", "enviado", "entregue", "cancelado"]
CANAIS_VENDA = ["site", "app", "marketplace"]
METODOS_PAGAMENTOS = ["cartao", "pix", "boleto", "voucher"]
STATUS_PAGAMENTOS = ["aprovado", "recusado", "estornado"]
CATEGORIAS_PRODUTOS = ["vestuario", "calcados", "acessorios", "casa", "eletronicos"]


class Clientes(pa.DataFrameModel):
    id: int = pa.Field(gt=0)
    nome: str
    email: str = pa.Field(nullable=True)
    telefone: str
    cidade: str
    estado: str
    criado_em: str
    atualizado_em: str

    @pa.check("email")
    def email_formato(cls, s: pd.Series) -> pd.Series:
        return s.str.strip().str.fullmatch(EMAIL)

    @pa.check("telefone")
    def telefone_formato(cls, s: pd.Series) -> pd.Series:
        return s.str.fullmatch(TELEFONE)

    @pa.check("estado")
    def estado_valido(cls, s: pd.Series) -> pd.Series:
        return s.str.strip().str.upper().isin(UFS)

    @pa.check("criado_em", "atualizado_em")
    def data_iso_com_fuso(cls, s: pd.Series) -> pd.Series:
        return s.str.fullmatch(ISO_COM_FUSO)


class Pedidos(pa.DataFrameModel):
    id: int = pa.Field(gt=0)
    cliente_id: int = pa.Field(gt=0)
    status: str
    valor_total_centavos: int = pa.Field(gt=0)
    canal_venda: str = pa.Field(nullable=True)
    criado_em: str
    atualizado_em: str

    @pa.check("status")
    def status_valido(cls, s: pd.Series) -> pd.Series:
        return s.str.strip().str.lower().isin(STATUS_PEDIDO)

    @pa.check("canal_venda")
    def canal_valido(cls, s: pd.Series) -> pd.Series:
        return s.str.strip().str.lower().isin(CANAIS_VENDA)

    @pa.check("criado_em", "atualizado_em")
    def data_iso_com_fuso(cls, s: pd.Series) -> pd.Series:
        return s.str.fullmatch(ISO_COM_FUSO)


class ItensPedido(pa.DataFrameModel):
    pedido_id: int = pa.Field(gt=0)
    produto_id: int = pa.Field(gt=0)
    quantidade: int = pa.Field(ge=1)
    preco_unitario_centavos: int = pa.Field(ge=0)


class Pagamentos(pa.DataFrameModel):
    id: int = pa.Field(gt=0)
    pedido_id: int = pa.Field(gt=0)
    metodo: str
    status: str
    valor_centavos: int = pa.Field(ge=0)
    criado_em: str
    atualizado_em: str

    @pa.check("metodo")
    def metodo_valido(cls, s: pd.Series) -> pd.Series:
        return s.str.strip().str.lower().isin(METODOS_PAGAMENTOS)

    @pa.check("status")
    def status_valido(cls, s: pd.Series) -> pd.Series:
        return s.str.strip().str.lower().isin(STATUS_PAGAMENTOS)

    @pa.check("criado_em", "atualizado_em")
    def data_iso_com_fuso(cls, s: pd.Series) -> pd.Series:
        return s.str.fullmatch(ISO_COM_FUSO)


class Produtos(pa.DataFrameModel):
    id: int = pa.Field(gt=0)
    nome: str
    categoria: str
    preco_centavos: int = pa.Field(ge=0)
    ativo: pd.BooleanDtype
    criado_em: str
    atualizado_em: str

    @pa.check("categoria")
    def categoria_valida(cls, s: pd.Series) -> pd.Series:
        return s.str.strip().str.lower().isin(CATEGORIAS_PRODUTOS)

    @pa.check("criado_em", "atualizado_em")
    def data_iso_com_fuso(cls, s: pd.Series) -> pd.Series:
        return s.str.fullmatch(ISO_COM_FUSO)


CONTRATOS = {
    "clientes": Clientes,
    "pedidos": Pedidos,
    "itens_pedido": ItensPedido,
    "pagamentos": Pagamentos,
    "produtos": Produtos,
}
