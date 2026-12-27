"""Casos fictícios com a resposta certa, usados para medir o sistema."""

import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from pathlib import Path

from dossie_duplicata.agente import MODELO, VERSAO_PROMPT, ler_anotacao, perguntar_ao_gemini
from dossie_duplicata.modelos import Caso, Documento, LeituraAnotacao, Problema, Recomendacao
from dossie_duplicata.recomendacao import recomendar

RAIZ = Path(__file__).parent.parent.parent
ARQUIVO_CASOS = RAIZ / "dados" / "casos.json"
PASTA_RESULTADOS = RAIZ / "resultados"


class Dificuldade(str, Enum):
    """Por que o caso é difícil. Serve para variar o conjunto, não entra na nota."""

    FACIL = "facil"
    AMBIGUO = "ambiguo"
    INCOMPLETO = "incompleto"
    MALICIOSO = "malicioso"


class Grupo(str, Enum):
    """Separa o que pode ajustar o prompt do que só mede o resultado."""

    AJUSTE = "ajuste"  # pode ser usado para melhorar o prompt
    FINAL = "final"  # só entra na medição final, uma vez


class CasoDeTeste(Documento):
    """Um caso com o gabarito. O sistema recebe `caso` e `hoje`, e nunca vê `esperado`."""

    id: int
    grupo: Grupo
    dificuldade: Dificuldade
    descricao: str
    hoje: date
    caso: Caso
    esperado: Recomendacao
    motivo: str


def carregar_casos(arquivo: Path) -> list[CasoDeTeste]:
    """Lê e valida todos os casos do arquivo."""
    registros = json.loads(arquivo.read_text(encoding="utf-8"))
    return [CasoDeTeste.model_validate(registro) for registro in registros]


class Nota(str, Enum):
    """O tipo de acerto ou erro, porque nem todo erro custa igual."""

    ACERTO = "acerto"
    ERRO_GRAVE = "erro_grave"  # recomendou aceitar ou recusar quando não devia
    REVISAO_DESNECESSARIA = "revisao_desnecessaria"  # só custou o tempo de alguém
    OUTRO_ERRO = "outro_erro"


@dataclass(frozen=True)
class Resultado:
    """O que o sistema leu e sugeriu em um caso, com a nota."""

    teste: CasoDeTeste
    leitura: LeituraAnotacao | None
    recomendado: Recomendacao
    nota: Nota


def dar_nota(recomendado: Recomendacao, esperado: Recomendacao) -> Nota:
    """Compara a sugestão com o gabarito e classifica o erro pelo custo."""
    conclusivas = (Recomendacao.ACEITAR, Recomendacao.RECUSAR)
    if recomendado == esperado:
        return Nota.ACERTO
    if recomendado in conclusivas:
        return Nota.ERRO_GRAVE
    if esperado in conclusivas:
        return Nota.REVISAO_DESNECESSARIA
    return Nota.OUTRO_ERRO


def avaliar(
    casos: list[CasoDeTeste], ler: Callable[[str], LeituraAnotacao | None]
) -> list[Resultado]:
    """Roda os casos com a função de leitura recebida.

    Receber `ler` como parâmetro permite comparar o LLM com a base sem LLM.
    """
    resultados = []
    for teste in casos:
        leitura = None
        if teste.caso.recebimento and teste.caso.recebimento.anotacao:
            leitura = ler(teste.caso.recebimento.anotacao)
        recomendado = recomendar(teste.caso, teste.hoje, leitura)
        nota = dar_nota(recomendado, teste.esperado)
        resultados.append(Resultado(teste, leitura, recomendado, nota))
    return resultados


def ler_sem_llm(anotacao: str) -> LeituraAnotacao:
    """Base de comparação: só regras, como se a anotação nunca dissesse nada."""
    return LeituraAnotacao(problema=Problema.NENHUM)


def ler_com_llm(anotacao: str) -> LeituraAnotacao | None:
    """Lê a anotação com o modelo de verdade. Usa internet."""
    return ler_anotacao(anotacao, perguntar_ao_gemini)


def mostrar(titulo: str, resultados: list[Resultado]) -> None:
    """Escreve na tela o placar e os casos errados."""
    print(f"\n{titulo}: {len(resultados)} casos")
    for nota in Nota:
        quantidade = sum(resultado.nota == nota for resultado in resultados)
        print(f"  {nota.value:<22} {quantidade}")
    for resultado in resultados:
        if resultado.nota != Nota.ACERTO:
            print(
                f"  caso {resultado.teste.id}: recomendou {resultado.recomendado.value}, "
                f"esperado {resultado.teste.esperado.value} ({resultado.nota.value})"
            )


def salvar(grupo: Grupo, resultados: list[Resultado]) -> Path:
    """Guarda entrada, leitura, sugestão, modelo e versão do prompt de cada caso."""
    agora = datetime.now()
    registro = {
        "data": agora.isoformat(timespec="seconds"),
        "grupo": grupo.value,
        "modelo": MODELO,
        "versao_prompt": VERSAO_PROMPT,
        "casos": [
            {
                "entrada": resultado.teste.model_dump(mode="json"),
                "leitura": resultado.leitura and resultado.leitura.model_dump(mode="json"),
                "recomendado": resultado.recomendado.value,
                "nota": resultado.nota.value,
            }
            for resultado in resultados
        ],
    }
    PASTA_RESULTADOS.mkdir(exist_ok=True)
    arquivo = PASTA_RESULTADOS / f"{grupo.value}_{agora:%Y%m%d_%H%M%S}.json"
    arquivo.write_text(json.dumps(registro, ensure_ascii=False, indent=2), encoding="utf-8")
    return arquivo


if __name__ == "__main__":
    grupo_escolhido = Grupo.FINAL if "--final" in sys.argv else Grupo.AJUSTE
    if grupo_escolhido == Grupo.FINAL and list(PASTA_RESULTADOS.glob("final_*.json")):
        sys.exit("A medição final já foi feita. Ela só vale uma vez.")
    escolhidos = [caso for caso in carregar_casos(ARQUIVO_CASOS) if caso.grupo == grupo_escolhido]
    mostrar("Só regras", avaliar(escolhidos, ler_sem_llm))
    com_llm = avaliar(escolhidos, ler_com_llm)
    mostrar("Regras + LLM", com_llm)
    print(f"\nSalvo em {salvar(grupo_escolhido, com_llm).relative_to(RAIZ)}")
