"""Mede só a leitura do LLM, com anotações em estilo de pressa.

As anotações são fictícias e foram geradas por IA (Claude), imitando 6 jeitos
de escrever.
"""

import json
import sys
from datetime import datetime
from enum import Enum

from dossie_duplicata.agente import MODELO, VERSAO_PROMPT
from dossie_duplicata.avaliacao import PASTA_RESULTADOS, RAIZ, Grupo, ler_com_llm
from dossie_duplicata.modelos import Documento, LeituraAnotacao, Problema

ARQUIVO_ANOTACOES = RAIZ / "dados" / "anotacoes.json"


class AnotacaoDeTeste(Documento):
    """Uma anotação com o que aconteceu de fato e o problema esperado."""

    id: int
    pessoa: int
    grupo: Grupo
    anotacao: str
    o_que_aconteceu: str
    problema: Problema


class NotaLeitura(str, Enum):
    """O tipo de acerto ou erro na leitura da anotação."""

    ACERTO = "acerto"
    PROBLEMA_PERDIDO = "problema_perdido"  # o pior: leu "nenhum" e não era
    ALARME_FALSO = "alarme_falso"
    TIPO_TROCADO = "tipo_trocado"
    DUVIDA_DESNECESSARIA = "duvida_desnecessaria"  # dava para entender
    SEM_LEITURA = "sem_leitura"  # as travas barraram a resposta: uma pessoa lê


def dar_nota(leitura: LeituraAnotacao | None, esperado: Problema) -> NotaLeitura:
    """Compara o problema lido com o esperado."""
    if leitura is None:
        return NotaLeitura.SEM_LEITURA
    if leitura.problema == esperado:
        return NotaLeitura.ACERTO
    if leitura.problema == Problema.NENHUM:
        return NotaLeitura.PROBLEMA_PERDIDO
    if leitura.problema == Problema.INCERTO:
        return NotaLeitura.DUVIDA_DESNECESSARIA
    if esperado == Problema.NENHUM:
        return NotaLeitura.ALARME_FALSO
    return NotaLeitura.TIPO_TROCADO


def carregar_anotacoes(grupo: Grupo) -> list[AnotacaoDeTeste]:
    """Lê e valida as anotações de um dos grupos."""
    registros = json.loads(ARQUIVO_ANOTACOES.read_text(encoding="utf-8"))
    testes = [AnotacaoDeTeste.model_validate(registro) for registro in registros]
    return [teste for teste in testes if teste.grupo == grupo]


if __name__ == "__main__":
    grupo = Grupo.FINAL if "--final" in sys.argv else Grupo.AJUSTE
    if grupo == Grupo.FINAL and list(PASTA_RESULTADOS.glob("leitura_final_*.json")):
        sys.exit("A medição final da leitura já foi feita. Ela só vale uma vez.")

    casos = []
    for teste in carregar_anotacoes(grupo):
        leitura = ler_com_llm(teste.anotacao)
        nota = dar_nota(leitura, teste.problema)
        casos.append(
            {
                "teste": teste.model_dump(mode="json"),
                "leitura": leitura and leitura.model_dump(mode="json"),
                "nota": nota.value,
            }
        )

    print(f"\nPrompt {VERSAO_PROMPT}, {len(casos)} anotações")
    for nota in NotaLeitura:
        print(f"  {nota.value:<21} {sum(caso['nota'] == nota.value for caso in casos)}")
    for caso in casos:
        if caso["nota"] != NotaLeitura.ACERTO.value:
            lido = caso["leitura"]["problema"] if caso["leitura"] else "nada"
            print(
                f"  {caso['teste']['id']}: leu {lido}, era {caso['teste']['problema']} "
                f"({caso['nota']})"
            )

    agora = datetime.now()
    registro = {
        "data": agora.isoformat(timespec="seconds"),
        "grupo": grupo.value,
        "modelo": MODELO,
        "versao_prompt": VERSAO_PROMPT,
        "casos": casos,
    }
    PASTA_RESULTADOS.mkdir(exist_ok=True)
    arquivo = PASTA_RESULTADOS / f"leitura_{grupo.value}_{agora:%Y%m%d_%H%M%S}.json"
    arquivo.write_text(json.dumps(registro, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSalvo em {arquivo.relative_to(RAIZ)}")
