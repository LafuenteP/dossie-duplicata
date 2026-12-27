from io import BytesIO

import pytest
from PIL import Image

from dossie_duplicata.experimento_releitura import classificar
from dossie_duplicata.imagem import LARGURA_MAXIMA, afiar, clarear


@pytest.fixture
def foto_apagada(tmp_path):
    """Papel cinza com um traço só um pouco mais escuro."""
    imagem = Image.new("RGB", (200, 100), (120, 120, 120))
    imagem.paste((90, 90, 90), (50, 40, 150, 60))
    caminho = tmp_path / "foto.png"
    imagem.save(caminho)
    return caminho


def test_clarear_aumenta_o_contraste(foto_apagada):
    escuro, claro = Image.open(BytesIO(clarear(foto_apagada))).getextrema()
    assert claro - escuro > 200


def test_afiar_dobra_o_tamanho(foto_apagada):
    assert Image.open(BytesIO(afiar(foto_apagada))).size == (400, 200)


def test_afiar_nao_passa_da_largura_maxima(tmp_path):
    caminho = tmp_path / "grande.png"
    Image.new("RGB", (3000, 300)).save(caminho)
    assert Image.open(BytesIO(afiar(caminho))).width == LARGURA_MAXIMA


@pytest.mark.parametrize(
    ("lidos", "esperado"),
    [
        ([150, 150, 150], "certa e firme"),
        ([150, 250, 150], "certa, mas variou"),
        ([250, 150, 250], "errada, e variou"),
        ([250, 250, 250], "ERRADA E FIRME"),
        ([None, None, None], "errada, e variou"),
    ],
)
def test_classifica_firmeza_e_acerto(lidos, esperado):
    assert classificar(lidos, 150) == esperado
