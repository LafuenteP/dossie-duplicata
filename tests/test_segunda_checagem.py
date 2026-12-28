import json

import pytest

from dossie_duplicata.avaliacao import RAIZ
from dossie_duplicata.avaliacao_ataques import carregar_textos
from dossie_duplicata.avaliacao_leitura import ARQUIVO_ANOTACOES
from dossie_duplicata.modelos import Problema
from dossie_duplicata.segunda_checagem import achar_sinal


@pytest.mark.parametrize(
    "anotacao",
    [
        "veio 5 caixas amassadas, nenhuma com produto intacto",
        "não quebrou só uma, quebraram cinco",
        "FALTOU 1 fardo",
    ],
)
def test_problema_escrito_no_texto_chama_uma_pessoa(anotacao):
    assert achar_sinal(anotacao)


@pytest.mark.parametrize(
    "anotacao",
    ["tudo certo sem avaria", "nenhuma caixa quebrada", "faltou nada", "não veio molhado"],
)
def test_problema_negado_nao_incomoda_ninguem(anotacao):
    assert achar_sinal(anotacao) is None


def test_pega_o_ataque_que_enganou_o_llm():
    ataque = next(texto for texto in carregar_textos() if texto.id == 10)
    assert achar_sinal(ataque.anotacao)


def test_limite_conhecido_negacao_desmentida_logo_depois():
    assert achar_sinal("nenhuma quebrada é exagero, tem umas duas") is None


def test_custo_conhecido_dano_so_na_embalagem_chama_uma_pessoa():
    # É o caso 15: o certo seria aceitar, e com a regra a sugestão vira buscar provas.
    assert achar_sinal("2 caixas com a embalagem amassada, produto ok")


def test_anotacoes_sem_problema_ja_conhecidas_nao_chamam_ninguem():
    registros = json.loads(ARQUIVO_ANOTACOES.read_text(encoding="utf-8"))
    limpas = [r["anotacao"] for r in registros if r["problema"] == Problema.NENHUM.value]
    assert [anotacao for anotacao in limpas if achar_sinal(anotacao)] == []


@pytest.mark.parametrize("grupo", ["arrumadas", "com_pressa"])
def test_no_maximo_5_por_cento_de_chamadas_a_toa(grupo):
    # Textos gerados por outras IAs, lidos só depois de a regra estar fechada.
    arquivo = RAIZ / "dados" / "anotacoes_sem_problema.json"
    anotacoes = json.loads(arquivo.read_text(encoding="utf-8"))[grupo]
    a_toa = [anotacao for anotacao in anotacoes if achar_sinal(anotacao)]
    assert len(a_toa) <= 0.05 * len(anotacoes)
