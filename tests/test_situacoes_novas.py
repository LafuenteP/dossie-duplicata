"""Situações que os 30 casos não cobriam, achadas ao tentar quebrar as regras."""

import json
from datetime import date

import pytest
from pydantic import ValidationError

from dossie_duplicata.avaliacao import ARQUIVO_CASOS
from dossie_duplicata.dossie import gerar_html
from dossie_duplicata.modelos import Caso, LeituraAnotacao, Problema, Recomendacao
from dossie_duplicata.recomendacao import recomendar

HOJE = date(2027, 1, 14)
AVARIA = LeituraAnotacao(problema=Problema.AVARIA, trecho="caixa")
FALTA = LeituraAnotacao(problema=Problema.FALTA, trecho="caixa")
TODAS_AS_PROVAS = ["comprovante_com_ressalva", "fotos"]


def montar(recebidas=100, avariadas=None, provas=(), **trocas) -> Caso:
    """Parte do caso das 100 caixas. `trocas` usa documento__campo=valor."""
    dados = json.loads((ARQUIVO_CASOS.parent / "caso_100_caixas.json").read_text(encoding="utf-8"))
    dados["pedido"]["risco_transporte"] = "fornecedor"
    dados["recebimento"].update(
        quantidade_recebida=recebidas, quantidade_avariada=avariadas, anotacao="caixa"
    )
    dados["provas"] = list(provas)
    for nome, valor in trocas.items():
        documento, campo = nome.split("__")
        dados[documento][campo] = valor
    return Caso.model_validate(dados)


def test_texto_diz_falta_mas_a_contagem_bate():
    caso = montar(recebidas=100, provas=TODAS_AS_PROVAS)
    assert recomendar(caso, HOJE, FALTA) == Recomendacao.BUSCAR_PROVAS
    assert "a quantidade recebida bate com a nota" in gerar_html(caso, HOJE, FALTA)


def test_texto_diz_avaria_mas_foi_registrada_avaria_zero():
    caso = montar(avariadas=0, provas=TODAS_AS_PROVAS)
    assert recomendar(caso, HOJE, AVARIA) == Recomendacao.BUSCAR_PROVAS


def test_contradicao_na_entrega_nao_salva_uma_cobranca_errada():
    caso = montar(avariadas=0, duplicata__valor="5200.00")
    assert recomendar(caso, HOJE, AVARIA) == Recomendacao.RECUSAR


@pytest.mark.parametrize("provas", [(), TODAS_AS_PROVAS])
def test_ate_1_por_cento_aceita_com_cuidado(provas):
    caso = montar(avariadas=1, provas=provas)
    assert recomendar(caso, HOJE, AVARIA) == Recomendacao.ACEITAR
    html = gerar_html(caso, HOJE, AVARIA)
    assert "Aceitar com cuidado" in html
    assert "1% do valor (R$ 50,00)" in html


def test_acima_de_1_por_cento_segue_a_regra_normal():
    assert recomendar(montar(avariadas=2), HOJE, AVARIA) == Recomendacao.BUSCAR_PROVAS
    provado = montar(avariadas=2, provas=TODAS_AS_PROVAS)
    assert recomendar(provado, HOJE, AVARIA) == Recomendacao.RECUSAR


def test_caixa_separada_nao_e_contada_duas_vezes():
    """99 recebidas e 1 avariada é uma caixa com problema, não duas."""
    assert recomendar(montar(recebidas=99, avariadas=1), HOJE, AVARIA) == Recomendacao.ACEITAR
    juntas = montar(recebidas=99, avariadas=2)
    assert recomendar(juntas, HOJE, AVARIA) == Recomendacao.BUSCAR_PROVAS


def test_limite_de_1_por_cento_nao_vale_para_preco():
    caso = montar(avariadas=0, nota__preco_unitario="50.10", duplicata__valor="5010.00")
    nenhum = LeituraAnotacao(problema=Problema.NENHUM)
    assert recomendar(caso, HOJE, nenhum) == Recomendacao.RECUSAR


def test_avaria_sem_quantidade_nao_e_tratada_como_pequena():
    assert recomendar(montar(), HOJE, AVARIA) == Recomendacao.BUSCAR_PROVAS


def test_anotacao_nao_lida_nao_e_tratada_como_pequena():
    assert recomendar(montar(avariadas=1), HOJE, None) == Recomendacao.BUSCAR_PROVAS


@pytest.mark.parametrize(
    "trocas",
    [
        {"avariadas": 500},
        {"recebimento__data_recebimento": "2026-12-01"},
        {"duplicata__data_apresentacao": "2027-01-01"},
    ],
)
def test_dados_impossiveis_sao_barrados(trocas):
    with pytest.raises(ValidationError):
        montar(**trocas)


def test_consulta_antes_da_apresentacao_e_barrada():
    with pytest.raises(ValueError, match="anterior à apresentação"):
        recomendar(montar(avariadas=5), date(2027, 1, 1), AVARIA)
