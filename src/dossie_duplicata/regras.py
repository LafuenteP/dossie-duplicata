"""Decisões exatas, sem LLM."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import Enum

from dossie_duplicata.modelos import Caso, Duplicata, Nota, Pedido, Recebimento

PRAZO_RECUSA_DIAS = 10
DIAS_PARA_URGENCIA = 3
TOLERANCIA_ARREDONDAMENTO = Decimal("0.01")


class SituacaoPrazo(str, Enum):
    """Quanto falta para o fim do prazo de recusa."""

    NORMAL = "normal"
    URGENTE = "urgente"
    VENCIDO = "vencido"


def dias_para_recusa(data_apresentacao: date, hoje: date) -> int:
    """Dias que restam para recusar. Zero é o último dia; negativo é prazo vencido."""
    if hoje < data_apresentacao:
        raise ValueError("A data da consulta é anterior à apresentação da duplicata.")
    data_limite = data_apresentacao + timedelta(days=PRAZO_RECUSA_DIAS)
    return (data_limite - hoje).days


def situacao_do_prazo(dias_restantes: int) -> SituacaoPrazo:
    """Classifica os dias restantes. O vencido vem primeiro, senão cairia em urgente."""
    if dias_restantes < 0:
        return SituacaoPrazo.VENCIDO
    if dias_restantes <= DIAS_PARA_URGENCIA:
        return SituacaoPrazo.URGENTE
    return SituacaoPrazo.NORMAL


class TipoDivergencia(str, Enum):
    """O que pode não bater entre os documentos."""

    QUANTIDADE_ENTREGUE = "quantidade_entregue"
    QUANTIDADE_PEDIDA = "quantidade_pedida"
    PRECO = "preco"
    VALOR_TOTAL = "valor_total"
    VENCIMENTO = "vencimento"


@dataclass(frozen=True)
class Divergencia:
    """Uma diferença encontrada: o que se esperava, o que veio e quanto vale."""

    tipo: TipoDivergencia
    esperado: int | Decimal | date
    encontrado: int | Decimal | date
    # Positivo: cobraram a mais. Negativo: cobraram a menos. None: não se mede em dinheiro.
    valor: Decimal | None


def comparar_quantidade_entregue(nota: Nota, recebimento: Recebimento) -> Divergencia | None:
    """A nota cobra o que chegou?"""
    diferenca = nota.quantidade - recebimento.quantidade_recebida
    if diferenca == 0:
        return None
    return Divergencia(
        tipo=TipoDivergencia.QUANTIDADE_ENTREGUE,
        esperado=nota.quantidade,
        encontrado=recebimento.quantidade_recebida,
        valor=diferenca * nota.preco_unitario,
    )


def comparar_quantidade_pedida(pedido: Pedido, nota: Nota) -> Divergencia | None:
    """A nota cobra a quantidade que foi pedida?"""
    diferenca = nota.quantidade - pedido.quantidade
    if diferenca == 0:
        return None
    return Divergencia(
        tipo=TipoDivergencia.QUANTIDADE_PEDIDA,
        esperado=pedido.quantidade,
        encontrado=nota.quantidade,
        valor=diferenca * nota.preco_unitario,
    )


def comparar_preco(pedido: Pedido, nota: Nota) -> Divergencia | None:
    """A nota cobra o preço combinado?"""
    diferenca = nota.preco_unitario - pedido.preco_unitario
    if diferenca == 0:
        return None
    return Divergencia(
        tipo=TipoDivergencia.PRECO,
        esperado=pedido.preco_unitario,
        encontrado=nota.preco_unitario,
        valor=diferenca * nota.quantidade,
    )


def comparar_valor_total(nota: Nota, duplicata: Duplicata) -> Divergencia | None:
    """A duplicata cobra o total da nota?"""
    total_da_nota = nota.quantidade * nota.preco_unitario
    diferenca = duplicata.valor - total_da_nota
    if abs(diferenca) <= TOLERANCIA_ARREDONDAMENTO:
        return None
    return Divergencia(
        tipo=TipoDivergencia.VALOR_TOTAL,
        esperado=total_da_nota,
        encontrado=duplicata.valor,
        valor=diferenca,
    )


def comparar_vencimento(pedido: Pedido, nota: Nota, duplicata: Duplicata) -> Divergencia | None:
    """O vencimento respeita o prazo combinado, contado da emissão da nota?"""
    vencimento_combinado = nota.data_emissao + timedelta(days=pedido.prazo_pagamento_dias)
    if duplicata.vencimento == vencimento_combinado:
        return None
    return Divergencia(
        tipo=TipoDivergencia.VENCIMENTO,
        esperado=vencimento_combinado,
        encontrado=duplicata.vencimento,
        valor=None,
    )


def documentos_faltando(caso: Caso) -> list[str]:
    """Devolve o nome dos documentos ausentes."""
    faltando = []
    if caso.pedido is None:
        faltando.append("pedido")
    if caso.nota is None:
        faltando.append("nota")
    if caso.recebimento is None:
        faltando.append("recebimento")
    return faltando


def comparar_documentos(caso: Caso) -> list[Divergencia]:
    """Faz as comparações possíveis com os documentos presentes.

    Lista vazia não quer dizer "tudo certo": confira também documentos_faltando.
    """
    resultados = []
    if caso.nota and caso.recebimento:
        resultados.append(comparar_quantidade_entregue(caso.nota, caso.recebimento))
    if caso.pedido and caso.nota:
        resultados.append(comparar_quantidade_pedida(caso.pedido, caso.nota))
        resultados.append(comparar_preco(caso.pedido, caso.nota))
        resultados.append(comparar_vencimento(caso.pedido, caso.nota, caso.duplicata))
    if caso.nota:
        resultados.append(comparar_valor_total(caso.nota, caso.duplicata))
    return [resultado for resultado in resultados if resultado is not None]
