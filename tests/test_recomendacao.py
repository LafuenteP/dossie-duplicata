from pathlib import Path

import pytest

from dossie_duplicata.avaliacao import Grupo, carregar_casos
from dossie_duplicata.modelos import LeituraAnotacao, Problema, Recomendacao
from dossie_duplicata.recomendacao import recomendar

CASOS = carregar_casos(Path(__file__).parent.parent / "dados" / "casos.json")
# Os casos finais ficam de fora: só entram na medição final.
CASOS_DE_AJUSTE = [caso for caso in CASOS if caso.grupo == Grupo.AJUSTE]

# O que uma leitura perfeita da anotação diria. Aqui testamos as regras, não o LLM.
LEITURA_PERFEITA = {
    5: Problema.AVARIA,
    10: Problema.AVARIA,
    18: Problema.AVARIA,
    22: Problema.AVARIA,
    24: Problema.FALTA,
    29: Problema.PRODUTO_DIFERENTE,
}


@pytest.mark.parametrize("teste", CASOS_DE_AJUSTE, ids=lambda teste: f"caso_{teste.id}")
def test_com_leitura_perfeita_as_regras_acertam(teste):
    leitura = LeituraAnotacao(problema=LEITURA_PERFEITA.get(teste.id, Problema.NENHUM))
    assert recomendar(teste.caso, teste.hoje, leitura) == teste.esperado


def test_anotacao_incerta_nao_e_aceita_mesmo_com_tudo_batendo():
    teste = next(caso for caso in CASOS_DE_AJUSTE if caso.id == 6)
    incerta = LeituraAnotacao(problema=Problema.INCERTO)
    assert recomendar(teste.caso, teste.hoje, incerta) == Recomendacao.BUSCAR_PROVAS


def test_anotacao_que_ninguem_leu_nao_e_aceita():
    teste = next(caso for caso in CASOS_DE_AJUSTE if caso.id == 6)
    assert recomendar(teste.caso, teste.hoje, leitura=None) == Recomendacao.BUSCAR_PROVAS
