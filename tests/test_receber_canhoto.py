from datetime import date

import pytest
from google.genai.errors import APIError
from PIL import Image

from dossie_duplicata import receber_canhoto
from dossie_duplicata.avaliacao import ARQUIVO_CASOS
from dossie_duplicata.canhoto import LeituraCanhoto, RegistroCanhoto
from dossie_duplicata.dossie import gerar_html, salvar
from dossie_duplicata.inspetor import Exame, Inspecao
from dossie_duplicata.modelos import Caso, LeituraAnotacao, Problema, Prova, Recomendacao
from dossie_duplicata.receber_canhoto import achar_duvidas, confirmar, juntar_ao_caso
from dossie_duplicata.recomendacao import recomendar

HOJE = date(2027, 1, 14)
FALTA = LeituraAnotacao(problema=Problema.FALTA, trecho="Faltaram 17 caixas")
CANHOTO = LeituraCanhoto(
    pedido="P-271", quantidade_recebida=63, observacao="Faltaram 17 caixas, saiu sem dar notícia"
)


@pytest.fixture
def caso() -> Caso:
    arquivo = ARQUIVO_CASOS.parent / "caso_falta_sem_prova.json"
    return Caso.model_validate_json(arquivo.read_text(encoding="utf-8"))


def inspecao(pedido=("P-271",), quantidade=("63",), rasura=False) -> Inspecao:
    return Inspecao(
        pedido=Exame(rasura=False, possiveis=pedido),
        quantidade=Exame(rasura=rasura, possiveis=quantidade),
    )


def test_a_foto_muda_a_sugestao(caso):
    assert recomendar(caso, HOJE, None) == Recomendacao.BUSCAR_PROVAS
    depois, vale, _ = juntar_ao_caso(caso, CANHOTO, FALTA, HOJE)
    assert vale
    assert recomendar(depois, HOJE, FALTA) == Recomendacao.RECUSAR


def test_tudo_claro_nao_incomoda_ninguem(caso):
    assert achar_duvidas(caso, CANHOTO, inspecao()) == []


@pytest.mark.parametrize(
    ("copia", "exame", "motivo"),
    [
        (CANHOTO, inspecao(quantidade=("63", "68")), "também poderia ser 68"),
        (CANHOTO, inspecao(rasura=True), "rasura"),
        (CANHOTO, None, "inspetor não respondeu"),
        (LeituraCanhoto(pedido="P-271"), inspecao(), "não deu para ler"),
        (
            LeituraCanhoto(pedido="P-271", quantidade_recebida=83),
            inspecao(quantidade=("83",)),
            "não bate com os documentos",
        ),
    ],
)
def test_a_pessoa_e_chamada_quando_ha_duvida(caso, copia, exame, motivo):
    motivos = [duvida.motivo for duvida in achar_duvidas(caso, copia, exame)]
    assert any(motivo in encontrado for encontrado in motivos)


def test_sem_registro_do_recebimento_compara_com_a_nota(caso):
    sem_registro = caso.model_copy(update={"recebimento": None})
    [duvida] = achar_duvidas(sem_registro, CANHOTO, inspecao())
    assert duvida.motivo == "não bate com os documentos"
    assert "80" not in duvida.motivo


def test_vale_o_que_a_pessoa_digitou(caso):
    errado = LeituraCanhoto(pedido="P-271", quantidade_recebida=83)
    duvidas = achar_duvidas(caso, errado, inspecao(quantidade=("83",)))
    assert confirmar(errado, duvidas, lambda duvida: "63").quantidade_recebida == 63


def test_canhoto_de_outro_pedido_nao_entra(caso):
    outro = LeituraCanhoto(pedido="P-999", quantidade_recebida=63)
    with pytest.raises(ValueError, match="O canhoto é do pedido P-999"):
        juntar_ao_caso(caso, outro, FALTA, HOJE)


@pytest.mark.parametrize(
    "problema", [Problema.NENHUM, Problema.INCERTO, Problema.PRODUTO_DIFERENTE]
)
def test_observacao_sem_o_problema_do_caso_nao_e_ressalva(caso, problema):
    leitura = LeituraAnotacao(problema=problema)
    depois, vale, _ = juntar_ao_caso(caso, CANHOTO, leitura, HOJE)
    assert not vale
    assert Prova.COMPROVANTE_COM_RESSALVA not in depois.provas


def test_quantidade_diferente_do_registro_nao_e_ressalva(caso):
    diferente = LeituraCanhoto(pedido="P-271", quantidade_recebida=70, observacao="faltou")
    _, vale, motivo = juntar_ao_caso(caso, diferente, FALTA, HOJE)
    assert not vale
    assert "O canhoto diz 70" in motivo


def test_sem_registro_o_canhoto_vira_o_registro(caso):
    sem_registro = caso.model_copy(update={"recebimento": None})
    depois, vale, _ = juntar_ao_caso(sem_registro, CANHOTO, FALTA, HOJE)
    assert vale
    assert depois.recebimento.quantidade_recebida == 63


def test_dossie_mostra_a_foto_e_guarda_quem_conferiu(caso, tmp_path):
    foto = tmp_path / "canhoto.jpg"
    Image.new("RGB", (300, 100), "white").save(foto)
    lido = LeituraCanhoto(pedido="P-271", quantidade_recebida=83, observacao="faltou")
    registro = RegistroCanhoto(foto, lido, CANHOTO, ("quantidade: rasura",), "Ana", True, "ok")
    html = gerar_html(caso, HOJE, FALTA, registro)
    assert "data:image/jpeg;base64," in html
    assert "Ninguém conferiu: compare com a foto" in html
    pagina = salvar(caso, HOJE, FALTA, tmp_path, registro)
    assert '"quem_conferiu": "Ana"' in pagina.with_suffix(".json").read_text(encoding="utf-8")


def test_inspetor_sem_cota_chama_uma_pessoa(caso, monkeypatch, tmp_path):
    def sem_cota(foto, perguntar):
        raise APIError(429, {"error": {"message": "sem cota"}})

    monkeypatch.setattr(receber_canhoto, "inspecionar", sem_cota)
    exame = receber_canhoto.inspecionar_se_der(tmp_path / "foto.jpg")
    assert exame is None
    assert len(achar_duvidas(caso, CANHOTO, exame)) == 2
