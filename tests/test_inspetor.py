import json
from pathlib import Path

import pytest

from dossie_duplicata.inspetor import Exame, inspecionar, merece_duvida

FOTO = Path("qualquer.jpg")


@pytest.mark.parametrize(
    ("rasura", "possiveis", "lido", "duvida"),
    [
        (False, ["150"], 150, False),
        (False, ["p - 271"], "P-271", False),
        (False, ["p - 271", "271"], "P-271", False),
        (False, ["63 caixas", "63"], 63, False),
        (False, ["250", "150"], 250, True),  # mais de uma leitura possível
        (False, ["150"], 250, True),  # discorda do leitor
        (True, ["P-219"], "P-219", True),  # rasura
        (False, [], 150, True),  # não conseguiu ler nada
        (False, ["150"], None, True),  # o leitor deixou vazio
    ],
)
def test_quando_ha_duvida(rasura, possiveis, lido, duvida):
    assert merece_duvida(Exame(rasura=rasura, possiveis=possiveis), lido) == duvida


def test_resposta_invalida_duas_vezes_devolve_nada():
    respostas = ["não sei", "{}"]
    assert inspecionar(FOTO, lambda foto: respostas.pop(0)) is None


def test_le_o_exame_dos_dois_campos():
    exame = {"rasura": False, "possiveis": ["1"]}
    resposta = json.dumps({"pedido": exame, "quantidade": exame})
    assert inspecionar(FOTO, lambda foto: resposta).quantidade.possiveis == ["1"]
