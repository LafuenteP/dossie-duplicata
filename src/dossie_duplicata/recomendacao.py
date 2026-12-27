"""O roteiro de perguntas que leva à recomendação. Quem decide é uma pessoa."""

from datetime import date
from decimal import Decimal

from dossie_duplicata.modelos import (
    Caso,
    LeituraAnotacao,
    Problema,
    Prova,
    Recomendacao,
    RiscoTransporte,
)
from dossie_duplicata.regras import (
    SituacaoPrazo,
    TipoDivergencia,
    comparar_documentos,
    dias_para_recusa,
    documentos_faltando,
    situacao_do_prazo,
)

# Escolha do projeto, não regra legal: abaixo disso, buscar prova pode custar mais que a perda.
LIMITE_PROBLEMA_PEQUENO = Decimal("0.01")


def recomendar(caso: Caso, hoje: date, leitura: LeituraAnotacao | None) -> Recomendacao:
    """Faz as perguntas em ordem. A primeira que resolver define a sugestão.

    `leitura` é None quando ninguém conseguiu ler a anotação.
    """
    if not ha_algo_errado(caso, leitura):
        return Recomendacao.ACEITAR

    if perda_e_do_comprador(caso, leitura):
        return Recomendacao.ACEITAR

    if problema_e_pequeno(caso, leitura):
        return Recomendacao.ACEITAR

    dias = dias_para_recusa(caso.duplicata.data_apresentacao, hoje)
    if situacao_do_prazo(dias) == SituacaoPrazo.VENCIDO:
        return Recomendacao.ENCAMINHAR

    if cobranca_difere_do_combinado(caso) or problema_na_entrega_provado(caso, leitura):
        return Recomendacao.RECUSAR

    return Recomendacao.BUSCAR_PROVAS


def ha_algo_errado(caso: Caso, leitura: LeituraAnotacao | None) -> bool:
    """Pergunta 1: algo não bate, falta ou preocupa?"""
    if comparar_documentos(caso) or documentos_faltando(caso):
        return True
    # Anotação que ninguém leu (o LLM falhou, por exemplo) preocupa: não pode passar em silêncio.
    if caso.recebimento.anotacao and leitura is None:
        return True
    return problema_na_entrega(caso, leitura) != Problema.NENHUM


def perda_e_do_comprador(caso: Caso, leitura: LeituraAnotacao | None) -> bool:
    """Pergunta 2: é só avaria, provada, e o risco era nosso?"""
    if documentos_faltando(caso) or cobranca_difere_do_combinado(caso):
        return False
    if contradicao(caso, leitura):
        return False
    if problema_na_entrega(caso, leitura) != Problema.AVARIA:
        return False
    if caso.pedido.risco_transporte != RiscoTransporte.COMPRADOR:
        return False
    # Se faltam mais caixas do que as avariadas, há outro problema além da avaria.
    avariadas = caso.recebimento.quantidade_avariada or 0
    if caso.recebimento.quantidade_recebida + avariadas < caso.nota.quantidade:
        return False
    return provas_suficientes(caso, Problema.AVARIA)


def problema_e_pequeno(caso: Caso, leitura: LeituraAnotacao | None) -> bool:
    """Pergunta 3: é só avaria ou falta, em até 1% do que foi cobrado?"""
    if documentos_faltando(caso) or cobranca_difere_do_combinado(caso):
        return False
    if caso.recebimento.anotacao and leitura is None:
        return False
    proporcao = proporcao_afetada(caso, leitura)
    return proporcao is not None and proporcao <= LIMITE_PROBLEMA_PEQUENO


def proporcao_afetada(caso: Caso, leitura: LeituraAnotacao | None) -> Decimal | None:
    """Parte do que foi cobrado que teve problema. None quando não dá para saber."""
    if caso.nota is None or caso.recebimento is None or contradicao(caso, leitura):
        return None
    problema = problema_na_entrega(caso, leitura)
    if problema not in (Problema.AVARIA, Problema.FALTA):
        return None
    avariadas = caso.recebimento.quantidade_avariada
    if problema == Problema.AVARIA and avariadas is None:
        return None
    cobradas = caso.nota.quantidade
    recebidas = caso.recebimento.quantidade_recebida
    afetadas = max(cobradas - recebidas, 0)
    # Se recebidas + avariadas passa do cobrado, as avariadas foram contadas entre as recebidas.
    if avariadas and recebidas + avariadas > cobradas:
        afetadas += avariadas
    return Decimal(afetadas) / cobradas


def contradicao(caso: Caso, leitura: LeituraAnotacao | None) -> str | None:
    """Descreve o conflito entre a anotação e os números, se houver."""
    if leitura is None or caso.recebimento is None:
        return None
    if leitura.problema == Problema.AVARIA and caso.recebimento.quantidade_avariada == 0:
        return "A anotação indica avaria, mas foi registrada avaria zero."
    contagem_bate = caso.nota and caso.recebimento.quantidade_recebida >= caso.nota.quantidade
    if leitura.problema == Problema.FALTA and contagem_bate:
        return (
            "A anotação indica falta, mas a quantidade recebida bate com a nota. "
            "Confira também se falta conteúdo dentro das caixas."
        )
    return None


def cobranca_difere_do_combinado(caso: Caso) -> bool:
    """Pergunta 5, parte 1: preço, quantidade pedida, valor ou vencimento. Os documentos provam."""
    for divergencia in comparar_documentos(caso):
        if divergencia.tipo != TipoDivergencia.QUANTIDADE_ENTREGUE:
            return True
    return False


def problema_na_entrega_provado(caso: Caso, leitura: LeituraAnotacao | None) -> bool:
    """Pergunta 5, parte 2: a entrega teve problema, há provas e o risco era do fornecedor?"""
    # Se o texto e os números se contradizem, não há base para recusar pela entrega.
    if contradicao(caso, leitura):
        return False
    problema = problema_na_entrega(caso, leitura)
    if problema == Problema.NENHUM or not provas_suficientes(caso, problema):
        return False
    # No produto trocado, o motivo é outro na lei e não depende do transporte.
    if problema == Problema.PRODUTO_DIFERENTE:
        return True
    return caso.pedido is not None and caso.pedido.risco_transporte == RiscoTransporte.FORNECEDOR


def problema_na_entrega(caso: Caso, leitura: LeituraAnotacao | None) -> Problema:
    """Junta o que o conferente registrou, o que se leu na anotação e o que os números mostram."""
    if caso.recebimento is None:
        return Problema.NENHUM
    if caso.recebimento.quantidade_avariada:
        return Problema.AVARIA
    if leitura and leitura.problema != Problema.NENHUM:
        return leitura.problema
    if caso.nota and caso.recebimento.quantidade_recebida < caso.nota.quantidade:
        return Problema.FALTA
    return Problema.NENHUM


def provas_suficientes(caso: Caso, problema: Problema) -> bool:
    """Diz se as provas bastam. Cada problema exige provas diferentes."""
    # Não dá para provar um problema que ninguém entendeu.
    if problema == Problema.INCERTO:
        return False
    tem_ressalva = Prova.COMPROVANTE_COM_RESSALVA in caso.provas
    tem_fotos = Prova.FOTOS in caso.provas
    ninguem_assinou = Prova.ENTREGA_SEM_ASSINATURA in caso.provas
    if problema == Problema.FALTA:
        return tem_ressalva or ninguem_assinou
    return tem_ressalva and tem_fotos
