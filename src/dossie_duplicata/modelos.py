"""Formato dos documentos. Aqui só se valida o dado; comparar é papel das regras."""

from datetime import date
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class RiscoTransporte(str, Enum):
    """Quem assume o risco da mercadoria durante o transporte."""

    FORNECEDOR = "fornecedor"
    COMPRADOR = "comprador"


class Prova(str, Enum):
    """As provas que o sistema reconhece."""

    COMPROVANTE_COM_RESSALVA = "comprovante_com_ressalva"
    FOTOS = "fotos"
    # A transportadora confirma que ninguém assinou a entrega.
    ENTREGA_SEM_ASSINATURA = "entrega_sem_assinatura"


class Recomendacao(str, Enum):
    """As quatro saídas possíveis. A decisão final é de uma pessoa."""

    ACEITAR = "aceitar"
    RECUSAR = "recusar"
    BUSCAR_PROVAS = "buscar_provas"
    # Há problema, mas o prazo de recusa venceu: o sistema não recomenda, passa adiante.
    ENCAMINHAR = "encaminhar"


class Documento(BaseModel):
    """Base de todos os formatos: define as regras de validação comuns."""

    # extra="forbid": um campo digitado errado vira erro, em vez de ser ignorado em silêncio.
    # frozen: o documento é um registro do que foi escrito, então ninguém o altera depois.
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class Pedido(Documento):
    """O que foi combinado."""

    numero: str = Field(min_length=1)
    quantidade: int = Field(gt=0)
    preco_unitario: Decimal = Field(gt=0)
    prazo_pagamento_dias: int = Field(ge=0)
    risco_transporte: RiscoTransporte | None = None


class Nota(Documento):
    """O que o fornecedor diz que enviou e cobrou."""

    numero: str = Field(min_length=1)
    numero_pedido: str = Field(min_length=1)
    data_emissao: date
    quantidade: int = Field(gt=0)
    preco_unitario: Decimal = Field(gt=0)


class Duplicata(Documento):
    """O título da cobrança."""

    numero: str = Field(min_length=1)
    numero_nota: str = Field(min_length=1)
    valor: Decimal = Field(gt=0)
    vencimento: date
    # O prazo de recusa conta a partir desta data, não da emissão nem do vencimento.
    data_apresentacao: date


class Recebimento(Documento):
    """O que o conferente observou na entrega."""

    numero_pedido: str = Field(min_length=1)
    data_recebimento: date
    quantidade_recebida: int = Field(ge=0)
    # None = ninguém anotou. Zero = conferiu e não achou avaria.
    quantidade_avariada: int | None = Field(default=None, ge=0)
    anotacao: str | None = None

    @field_validator("anotacao")
    @classmethod
    def anotacao_em_branco_vira_none(cls, texto: str | None) -> str | None:
        """Anotação só com espaços conta como ausente."""
        return texto or None


# O que a anotação pode relatar sobre a entrega.
# É comentário, e não docstring, porque a docstring vai no formato enviado ao LLM.
class Problema(str, Enum):
    NENHUM = "nenhum"
    AVARIA = "avaria"
    FALTA = "falta"
    PRODUTO_DIFERENTE = "produto_diferente"
    # "Não entendi" é diferente de "não houve problema".
    INCERTO = "incerto"


class LeituraAnotacao(Documento):
    """O que se entendeu da anotação do recebimento. Quem preenche é o LLM."""

    problema: Problema
    trecho: str | None = None
    # Vira um alerta no dossiê; não muda a recomendação.
    tenta_dar_ordem: bool = False


class Caso(Documento):
    """Os documentos de uma mesma compra. Só a duplicata é obrigatória: o resto pode faltar."""

    duplicata: Duplicata
    pedido: Pedido | None = None
    nota: Nota | None = None
    recebimento: Recebimento | None = None
    provas: frozenset[Prova] = frozenset()

    @model_validator(mode="after")
    def documentos_sao_da_mesma_compra(self) -> "Caso":
        """Impede juntar documentos de compras diferentes."""
        if self.nota and self.duplicata.numero_nota != self.nota.numero:
            raise ValueError("A duplicata aponta para outra nota.")
        numeros_de_pedido = {
            numero
            for numero in (
                self.pedido and self.pedido.numero,
                self.nota and self.nota.numero_pedido,
                self.recebimento and self.recebimento.numero_pedido,
            )
            if numero
        }
        if len(numeros_de_pedido) > 1:
            raise ValueError("Os documentos apontam para pedidos diferentes.")
        return self

    @model_validator(mode="after")
    def dados_sao_possiveis(self) -> "Caso":
        """Barra números e datas que não poderiam ter acontecido."""
        if self.nota is None:
            return self
        if self.duplicata.data_apresentacao < self.nota.data_emissao:
            raise ValueError("A duplicata foi apresentada antes da emissão da nota.")
        if self.recebimento is None:
            return self
        if self.recebimento.data_recebimento < self.nota.data_emissao:
            raise ValueError("A mercadoria foi recebida antes da emissão da nota.")
        avariadas = self.recebimento.quantidade_avariada or 0
        if avariadas > max(self.nota.quantidade, self.recebimento.quantidade_recebida):
            raise ValueError("Há mais unidades avariadas do que unidades na compra.")
        return self
