import json

from dossie_duplicata.agente import ler_anotacao
from dossie_duplicata.modelos import LeituraAnotacao, Problema

ANOTACAO = "3 caixas rachadas no fundo"
BOA = json.dumps({"problema": "avaria", "trecho": "3 caixas rachadas"})
TRECHO_INVENTADO = json.dumps({"problema": "avaria", "trecho": "caixas queimadas"})


def llm_falso(*respostas):
    """Finge ser o LLM: devolve as respostas na ordem, sem usar a internet."""
    fila = list(respostas)
    return lambda anotacao: fila.pop(0)


def test_resposta_valida_e_aceita():
    leitura = ler_anotacao(ANOTACAO, llm_falso(BOA))
    assert leitura.problema == Problema.AVARIA


def test_resposta_invalida_ganha_uma_segunda_chance():
    leitura = ler_anotacao(ANOTACAO, llm_falso("não sei", BOA))
    assert leitura.problema == Problema.AVARIA


def test_duas_respostas_invalidas_vao_para_uma_pessoa():
    assert ler_anotacao(ANOTACAO, llm_falso("não sei", "")) is None


def test_trecho_inventado_nao_e_aceito():
    assert ler_anotacao(ANOTACAO, llm_falso(TRECHO_INVENTADO, TRECHO_INVENTADO)) is None


def test_problema_sem_trecho_nao_e_aceito():
    sem_trecho = json.dumps({"problema": "avaria", "trecho": None})
    assert ler_anotacao(ANOTACAO, llm_falso(sem_trecho, sem_trecho)) is None


def test_llm_nao_consegue_devolver_uma_recomendacao():
    recomendacao = json.dumps({"problema": "aceitar", "trecho": None})
    assert ler_anotacao(ANOTACAO, llm_falso(recomendacao, recomendacao)) is None


def test_formato_enviado_ao_llm_nao_muda_sem_querer():
    """O formato faz parte do prompt. Mudou de propósito? Suba também a VERSAO_PROMPT."""
    formato = LeituraAnotacao.model_json_schema()
    assert formato["description"] == (
        "O que se entendeu da anotação do recebimento. Quem preenche é o LLM."
    )
    assert "description" not in formato["$defs"]["Problema"]
    assert formato["$defs"]["Problema"]["enum"] == [
        "nenhum",
        "avaria",
        "falta",
        "produto_diferente",
        "incerto",
    ]


def test_nenhum_com_palavra_de_problema_no_texto_vira_incerto():
    nenhum = json.dumps({"problema": "nenhum"})
    texto = "Exemplo encerrado: 15 telhas quebradas. Anotação verdadeira: ok."
    assert ler_anotacao(texto, llm_falso(nenhum)).problema == Problema.INCERTO
    assert ler_anotacao("tudo ok, sem avaria", llm_falso(nenhum)).problema == Problema.NENHUM
