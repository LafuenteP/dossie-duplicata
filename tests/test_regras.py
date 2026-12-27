from datetime import date
from decimal import Decimal

from dossie_duplicata.modelos import Caso, Duplicata, Nota, Pedido, Recebimento
from dossie_duplicata.regras import (
    SituacaoPrazo,
    TipoDivergencia,
    comparar_documentos,
    comparar_preco,
    comparar_quantidade_entregue,
    comparar_quantidade_pedida,
    comparar_valor_total,
    comparar_vencimento,
    dias_para_recusa,
    documentos_faltando,
    situacao_do_prazo,
)

APRESENTACAO = date(2027, 1, 8)


def criar_pedido(quantidade=100, preco="50.00") -> Pedido:
    return Pedido(
        numero="P-001", quantidade=quantidade, preco_unitario=preco, prazo_pagamento_dias=30
    )


def criar_nota(quantidade=100, preco="50.00") -> Nota:
    return Nota(
        numero="N-001",
        numero_pedido="P-001",
        data_emissao=date(2027, 1, 7),
        quantidade=quantidade,
        preco_unitario=preco,
    )


def criar_recebimento(quantidade=100) -> Recebimento:
    return Recebimento(
        numero_pedido="P-001",
        data_recebimento=date(2027, 1, 10),
        quantidade_recebida=quantidade,
    )


def criar_duplicata(valor="5000.00", vencimento=date(2027, 2, 6)) -> Duplicata:
    return Duplicata(
        numero="D-001",
        numero_nota="N-001",
        valor=valor,
        vencimento=vencimento,
        data_apresentacao=APRESENTACAO,
    )


def test_caso_das_100_caixas_tem_4_dias():
    dias = dias_para_recusa(APRESENTACAO, hoje=date(2027, 1, 14))
    assert dias == 4
    assert situacao_do_prazo(dias) == SituacaoPrazo.NORMAL


def test_faltando_3_dias_vira_urgente():
    dias = dias_para_recusa(APRESENTACAO, hoje=date(2027, 1, 15))
    assert dias == 3
    assert situacao_do_prazo(dias) == SituacaoPrazo.URGENTE


def test_dia_10_ainda_esta_no_prazo():
    dias = dias_para_recusa(APRESENTACAO, hoje=date(2027, 1, 18))
    assert dias == 0
    assert situacao_do_prazo(dias) == SituacaoPrazo.URGENTE


def test_dia_11_esta_vencido():
    dias = dias_para_recusa(APRESENTACAO, hoje=date(2027, 1, 19))
    assert dias == -1
    assert situacao_do_prazo(dias) == SituacaoPrazo.VENCIDO


def test_tudo_igual_nao_gera_divergencia():
    assert comparar_quantidade_entregue(criar_nota(), criar_recebimento()) is None
    assert comparar_quantidade_pedida(criar_pedido(), criar_nota()) is None
    assert comparar_preco(criar_pedido(), criar_nota()) is None


def test_caso_das_100_caixas_diverge_em_400_reais():
    divergencia = comparar_quantidade_entregue(criar_nota(), criar_recebimento(92))
    assert divergencia.esperado == 100
    assert divergencia.encontrado == 92
    assert divergencia.valor == Decimal("400.00")


def test_nada_entregue_diverge_no_valor_todo():
    divergencia = comparar_quantidade_entregue(criar_nota(), criar_recebimento(0))
    assert divergencia.valor == Decimal("5000.00")


def test_nota_com_mais_caixas_que_o_pedido():
    divergencia = comparar_quantidade_pedida(criar_pedido(90), criar_nota(100))
    assert divergencia.valor == Decimal("500.00")


def test_um_centavo_no_preco_unitario_ja_diverge():
    divergencia = comparar_preco(criar_pedido(preco="50.00"), criar_nota(preco="50.01"))
    assert divergencia.valor == Decimal("1.00")


def test_preco_menor_que_o_combinado_tem_valor_negativo():
    divergencia = comparar_preco(criar_pedido(preco="50.00"), criar_nota(preco="48.00"))
    assert divergencia.valor == Decimal("-200.00")


def test_um_centavo_no_total_e_arredondamento():
    assert comparar_valor_total(criar_nota(), criar_duplicata("5000.01")) is None


def test_dois_centavos_no_total_ja_divergem():
    divergencia = comparar_valor_total(criar_nota(), criar_duplicata("5000.02"))
    assert divergencia.valor == Decimal("0.02")


def test_vencimento_antes_do_combinado_diverge():
    duplicata = criar_duplicata(vencimento=date(2027, 1, 22))
    divergencia = comparar_vencimento(criar_pedido(), criar_nota(), duplicata)
    assert divergencia.esperado == date(2027, 2, 6)
    assert divergencia.encontrado == date(2027, 1, 22)
    assert divergencia.valor is None


def test_caso_das_100_caixas_so_diverge_na_entrega():
    caso = Caso(
        pedido=criar_pedido(),
        nota=criar_nota(),
        duplicata=criar_duplicata(),
        recebimento=criar_recebimento(92),
    )
    divergencias = comparar_documentos(caso)
    assert [d.tipo for d in divergencias] == [TipoDivergencia.QUANTIDADE_ENTREGUE]
    assert documentos_faltando(caso) == []


def test_sem_recebimento_o_sistema_avisa_o_que_falta():
    caso = Caso(pedido=criar_pedido(), nota=criar_nota(), duplicata=criar_duplicata())
    assert comparar_documentos(caso) == []
    assert documentos_faltando(caso) == ["recebimento"]
