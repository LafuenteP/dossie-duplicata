import json
from pathlib import Path

import pytest
from google.genai.errors import APIError

from dossie_duplicata import avaliacao_canhoto
from dossie_duplicata.avaliacao import Grupo
from dossie_duplicata.avaliacao_canhoto import (
    NotaCampo,
    achar_foto,
    canhotos_sem_gabarito,
    carregar_gabarito,
    dar_nota,
    medir_grupo,
    mostrar_cascata,
    semelhanca,
)
from dossie_duplicata.canhoto import LeituraCanhoto, copiar_canhoto, mostrar_foto_ao_gemini
from dossie_duplicata.modelos import LeituraAnotacao, Problema

FOTO = Path("qualquer.jpg")
BOA = json.dumps({"pedido": "P-271", "quantidade_recebida": 63, "observacao": "faltou 17 cx"})


def llm_falso(*respostas):
    """Finge ser o LLM: devolve as respostas na ordem, sem usar a internet."""
    fila = list(respostas)
    return lambda foto: fila.pop(0)


def test_copia_os_tres_campos():
    copia = copiar_canhoto(FOTO, llm_falso(BOA))
    assert (copia.pedido, copia.quantidade_recebida) == ("P-271", 63)
    assert copia.observacao == "faltou 17 cx"


def test_campo_ilegivel_fica_vazio():
    copia = copiar_canhoto(FOTO, llm_falso(json.dumps({"pedido": "P-271"})))
    assert copia.quantidade_recebida is None


def test_duas_respostas_invalidas_vao_para_uma_pessoa():
    assert copiar_canhoto(FOTO, llm_falso("não li", "[]")) is None


def test_formato_de_foto_desconhecido_da_erro_claro():
    with pytest.raises(ValueError, match="Use JPG ou PNG"):
        mostrar_foto_ao_gemini(Path("canhoto.heic"))


def test_numero_errado_e_diferente_de_vazio():
    assert dar_nota(63, 63) == NotaCampo.CERTO
    assert dar_nota("p - 271", "P-271") == NotaCampo.CERTO
    assert dar_nota(None, 63) == NotaCampo.VAZIO
    assert dar_nota(62, 63) == NotaCampo.ERRADO


def test_semelhanca_vai_de_zero_a_um():
    assert semelhanca("Tudo ok!", "tudo ok!") == 1
    assert semelhanca(None, "tudo ok!") == 0


def test_gabarito_pula_o_que_falta_preencher(tmp_path, monkeypatch):
    monkeypatch.setattr(avaliacao_canhoto, "PASTA_FOTOS", tmp_path)
    (tmp_path / "ajuste").mkdir()
    (tmp_path / "ajuste" / "gabarito.txt").write_text(
        "# comentário\nB1 | P-271 | 63 | faltou | falta\nB2 | P-208 | 150 | ESCREVA AQUI | nenhum\n",
        encoding="utf-8",
    )
    [unico] = carregar_gabarito(Grupo.AJUSTE)
    assert (unico.canhoto, unico.quantidade, unico.problema) == ("B1", 63, Problema.FALTA)


def test_acha_a_foto_sem_ligar_para_maiusculas(tmp_path, monkeypatch):
    monkeypatch.setattr(avaliacao_canhoto, "PASTA_FOTOS", tmp_path)
    (tmp_path / "B").mkdir()
    (tmp_path / "B" / "B1_Boa.jpg").touch()
    assert achar_foto("B1", "boa").name == "B1_Boa.jpg"
    assert achar_foto("B1", "ruim") is None
    assert achar_foto("D1", "boa") is None


def test_cascata_conta_os_erros_que_ninguem_veria(capsys):
    def foto(nota_quantidade, duvida_quantidade):
        return {
            "nota_pedido": "certo",
            "duvida_pedido": False,
            "nota_quantidade": nota_quantidade,
            "duvida_quantidade": duvida_quantidade,
        }

    mostrar_cascata([foto("errado", True), foto("errado", False), foto("vazio", True)])
    saida = capsys.readouterr().out
    assert "lidos errado: 2, e o inspetor pegou 1" in saida
    assert "passariam sem ninguém ver: 1" in saida
    assert "vazios, que sempre vão para uma pessoa: 1" in saida


@pytest.fixture
def pasta_com_duas_fotos(tmp_path, monkeypatch):
    monkeypatch.setattr(avaliacao_canhoto, "PASTA_FOTOS", tmp_path / "fotos")
    monkeypatch.setattr(avaliacao_canhoto, "PASTA_RESULTADOS", tmp_path / "resultados")
    (tmp_path / "fotos" / "final").mkdir(parents=True)
    (tmp_path / "fotos" / "C").mkdir()
    for nome in ("C1_Boa.jpg", "C1_Ruim.jpg"):
        (tmp_path / "fotos" / "C" / nome).touch()
    gabarito = "C1 | P-1 | 1 | texto | falta\nD1 | P-2 | 2 | ESCREVA AQUI | falta\n"
    (tmp_path / "fotos" / "final" / "gabarito.txt").write_text(gabarito, encoding="utf-8")


def test_sem_cota_guarda_e_depois_continua_de_onde_parou(pasta_com_duas_fotos):
    medidas = []

    def medir_uma_e_parar(gabarito, qualidade, foto):
        if medidas:
            raise APIError(429, {"error": {"message": "sem cota"}})
        medidas.append(qualidade)
        return {"canhoto": gabarito.canhoto, "qualidade": qualidade}

    def medir_sem_parar(gabarito, qualidade, foto):
        medidas.append(qualidade)
        return {"canhoto": gabarito.canhoto, "qualidade": qualidade}

    assert medir_grupo(Grupo.FINAL, medir_uma_e_parar) is None
    assert len(medir_grupo(Grupo.FINAL, medir_sem_parar)) == 2
    assert medidas == ["boa", "ruim"]  # nenhuma foto foi medida duas vezes


def test_outro_erro_da_api_nao_e_escondido(pasta_com_duas_fotos):
    def chave_errada(gabarito, qualidade, foto):
        raise APIError(400, {"error": {"message": "chave"}})

    with pytest.raises(APIError):
        medir_grupo(Grupo.FINAL, chave_errada)


def test_avisa_o_que_falta_no_gabarito(pasta_com_duas_fotos):
    assert canhotos_sem_gabarito(Grupo.FINAL) == ["D1"]


def test_papel_sem_observacao_esta_certo_quando_nada_e_inventado():
    em_branco = avaliacao_canhoto.Gabarito("X1", "P-100", 10, "", Problema.NENHUM)
    entendeu = avaliacao_canhoto.entendeu_o_problema
    inventada = LeituraCanhoto(observacao="caixa rasgada")

    assert entendeu(LeituraCanhoto(), None, em_branco)
    assert not entendeu(inventada, LeituraAnotacao(problema=Problema.NENHUM), em_branco)
    assert not entendeu(None, None, em_branco)


def test_observacao_que_existe_e_nao_foi_lida_continua_sendo_erro():
    escrita = avaliacao_canhoto.Gabarito("X2", "P-100", 10, "tudo ok", Problema.NENHUM)
    assert not avaliacao_canhoto.entendeu_o_problema(LeituraCanhoto(), None, escrita)


def test_recontar_usa_o_gabarito_conferido_e_so_os_algarismos():
    foto = {
        "canhoto": "X3",
        "copia": {"pedido": "P. 357.", "quantidade_recebida": 77, "observacao": None},
        "leitura": None,
    }
    conferido = avaliacao_canhoto.Gabarito("X3", "P-357", 71, "", Problema.NENHUM)
    (recontada,) = avaliacao_canhoto.recontar([foto], [conferido])
    assert recontada["nota_pedido"] == "certo"
    assert recontada["nota_quantidade"] == "errado"
    assert recontada["problema_certo"]
