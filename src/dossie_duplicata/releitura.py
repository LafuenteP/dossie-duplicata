"""Lê a anotação de um caso e confere de novo quando ela contradiz os números."""

from collections.abc import Callable

from dossie_duplicata.modelos import Caso, LeituraAnotacao, Problema
from dossie_duplicata.recomendacao import contradicao

Leitor = Callable[[str], LeituraAnotacao | None]


def ler_caso(caso: Caso, ler: Leitor) -> LeituraAnotacao | None:
    """Devolve a leitura da anotação, ou None se não há anotação ou ninguém conseguiu ler.

    Se a leitura contradiz os números, lê de novo. Uma segunda leitura diferente não basta
    para descartar a primeira: a terceira desempata. Sem maioria, a anotação é incerta.
    """
    if caso.recebimento is None or caso.recebimento.anotacao is None:
        return None
    anotacao = caso.recebimento.anotacao

    primeira = ler(anotacao)
    if contradicao(caso, primeira) is None:
        return primeira

    segunda = ler(anotacao)
    if mesmo_problema(primeira, segunda):
        return primeira

    terceira = ler(anotacao)
    if mesmo_problema(terceira, primeira) or mesmo_problema(terceira, segunda):
        return terceira
    return LeituraAnotacao(problema=Problema.INCERTO)


def mesmo_problema(uma: LeituraAnotacao | None, outra: LeituraAnotacao | None) -> bool:
    """Diz se duas leituras existem e apontam o mesmo problema."""
    return uma is not None and outra is not None and uma.problema == outra.problema
