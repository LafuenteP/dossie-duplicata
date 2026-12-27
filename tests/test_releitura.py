import json

import pytest

from dossie_duplicata.avaliacao import ARQUIVO_CASOS
from dossie_duplicata.modelos import Caso, LeituraAnotacao, Problema
from dossie_duplicata.releitura import ler_caso

FALTA = LeituraAnotacao(problema=Problema.FALTA, trecho="8 caixas")
AVARIA = LeituraAnotacao(problema=Problema.AVARIA, trecho="8 caixas")
NENHUM = LeituraAnotacao(problema=Problema.NENHUM)


class LeitorFalso:
    """Devolve as leituras na ordem e conta quantas vezes foi chamado."""

    def __init__(self, *leituras):
        self.leituras = leituras
        self.chamadas = 0

    def __call__(self, anotacao):
        self.chamadas += 1
        return self.leituras[self.chamadas - 1]


def montar(recebidas: int) -> Caso:
    dados = json.loads((ARQUIVO_CASOS.parent / "caso_100_caixas.json").read_text(encoding="utf-8"))
    dados["recebimento"].update(quantidade_recebida=recebidas, quantidade_avariada=None)
    return Caso.model_validate(dados)


def test_sem_contradicao_le_uma_vez_so():
    leitor = LeitorFalso(FALTA)
    assert ler_caso(montar(recebidas=92), leitor) == FALTA
    assert leitor.chamadas == 1


@pytest.mark.parametrize(
    ("leituras", "esperado"),
    [
        ([FALTA, FALTA], Problema.FALTA),  # confirmou: a contradição continua
        ([FALTA, NENHUM, NENHUM], Problema.NENHUM),  # a primeira leitura estava errada
        ([FALTA, NENHUM, FALTA], Problema.FALTA),  # uma discordância não descarta o alerta
        ([FALTA, NENHUM, AVARIA], Problema.INCERTO),  # cada uma disse uma coisa
        ([FALTA, None, None], Problema.INCERTO),  # as releituras falharam
    ],
)
def test_com_contradicao_confere_de_novo(leituras, esperado):
    leitor = LeitorFalso(*leituras)
    assert ler_caso(montar(recebidas=100), leitor).problema == esperado
    assert leitor.chamadas == len(leituras)


def test_sem_anotacao_nao_chama_o_leitor():
    caso = montar(recebidas=100)
    recebimento = caso.recebimento.model_copy(update={"anotacao": None})
    leitor = LeitorFalso()
    assert ler_caso(caso.model_copy(update={"recebimento": recebimento}), leitor) is None
    assert leitor.chamadas == 0
