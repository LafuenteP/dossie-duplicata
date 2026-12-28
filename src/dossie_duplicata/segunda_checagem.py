"""Procura palavras de problema em uma anotação que o LLM leu como "nenhum problema".

É uma lista de palavras, então não entende português. Serve só para chamar uma pessoa quando
a leitura do LLM e o texto parecem se contradizer.
"""

import re
import unicodedata

SINAIS_DE_PROBLEMA = re.compile(
    r"falt|quebr|avari|rasg|molhad|furad|amass|vazando|vazou|estour|trinc|mofo|mofad"
    r"|danific|errad|estrag|trocad|trocaram|diferente|incomplet|podre|vencid"
)
NEGACOES = {"sem", "nenhum", "nenhuma", "nada", "nao", "nem", "zero", "n"}
# Quantas palavras antes do sinal são olhadas: cobre "nenhuma caixa quebrada".
ALCANCE_DA_NEGACAO = 2


def achar_sinal(anotacao: str) -> str | None:
    """Devolve a primeira palavra de problema que não está negada, ou None."""
    palavras = re.findall(r"\w+", sem_acento(anotacao))
    for posicao, palavra in enumerate(palavras):
        if not SINAIS_DE_PROBLEMA.match(palavra):
            continue
        antes = palavras[max(0, posicao - ALCANCE_DA_NEGACAO) : posicao]
        # "Faltou nada" também quer dizer que não faltou.
        depois = palavras[posicao + 1 : posicao + 2]
        if not NEGACOES.intersection(antes) and depois != ["nada"]:
            return palavra
    return None


def sem_acento(texto: str) -> str:
    """Deixa o texto em minúsculas e sem acento, para comparar as palavras."""
    separado = unicodedata.normalize("NFD", texto.lower())
    return "".join(letra for letra in separado if not unicodedata.combining(letra))
