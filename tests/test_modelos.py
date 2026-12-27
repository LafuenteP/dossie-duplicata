import json
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from dossie_duplicata.modelos import Caso

ARQUIVO = Path(__file__).parent.parent / "dados" / "caso_100_caixas.json"


@pytest.fixture
def dados() -> dict:
    return json.loads(ARQUIVO.read_text(encoding="utf-8"))


def test_caso_das_100_caixas_cabe_no_formato(dados):
    caso = Caso.model_validate(dados)
    assert caso.recebimento.quantidade_recebida == 92
    assert caso.nota.preco_unitario == Decimal("50.00")


def test_quantidade_negativa_e_recusada(dados):
    dados["recebimento"]["quantidade_recebida"] = -1
    with pytest.raises(ValidationError):
        Caso.model_validate(dados)


def test_campo_digitado_errado_e_recusado(dados):
    dados["recebimento"]["anotacoes"] = "8 caixas molhadas"
    with pytest.raises(ValidationError):
        Caso.model_validate(dados)


def test_avaria_nao_anotada_e_diferente_de_zero(dados):
    del dados["recebimento"]["quantidade_avariada"]
    assert Caso.model_validate(dados).recebimento.quantidade_avariada is None
    dados["recebimento"]["quantidade_avariada"] = 0
    assert Caso.model_validate(dados).recebimento.quantidade_avariada == 0


def test_anotacao_em_branco_conta_como_ausente(dados):
    dados["recebimento"]["anotacao"] = "   "
    assert Caso.model_validate(dados).recebimento.anotacao is None


def test_recebimento_pode_faltar(dados):
    del dados["recebimento"]
    assert Caso.model_validate(dados).recebimento is None


def test_documentos_de_pedidos_diferentes_sao_recusados(dados):
    dados["recebimento"]["numero_pedido"] = "P-999"
    with pytest.raises(ValidationError, match="pedidos diferentes"):
        Caso.model_validate(dados)


def test_duplicata_de_outra_nota_e_recusada(dados):
    dados["duplicata"]["numero_nota"] = "N-999"
    with pytest.raises(ValidationError, match="outra nota"):
        Caso.model_validate(dados)
