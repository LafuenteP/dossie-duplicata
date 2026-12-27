"""Experimento: o inspetor desconfia das leituras erradas e deixa em paz as certas?

Usa a última medição de ajuste, para não ler as fotos de novo, e testa mais de um modelo.
"""

import json
from datetime import datetime

from google.genai.errors import APIError

from dossie_duplicata.agente import MODELO
from dossie_duplicata.avaliacao import PASTA_RESULTADOS, RAIZ
from dossie_duplicata.avaliacao_canhoto import NotaCampo, achar_foto
from dossie_duplicata.inspetor import (
    MODELO_INSPETOR,
    VERSAO_PROMPT_INSPETOR,
    inspecionar,
    merece_duvida,
    mostrar_foto_ao_inspetor,
)

MODELOS = (MODELO, MODELO_INSPETOR)


def examinar(fotos: list[dict], modelo: str) -> list[dict]:
    """Passa cada foto pelo inspetor e compara a dúvida dele com o erro real."""
    linhas = []
    for foto in fotos:
        caminho = achar_foto(foto["canhoto"], foto["qualidade"])
        inspecao = inspecionar(caminho, lambda f: mostrar_foto_ao_inspetor(f, modelo))
        lidos = {
            "pedido": foto["copia"]["pedido"],
            "quantidade": foto["copia"]["quantidade_recebida"],
        }
        for campo, lido in lidos.items():
            exame = getattr(inspecao, campo) if inspecao else None
            linhas.append(
                {
                    "foto": f"{foto['canhoto']} {foto['qualidade']}",
                    "campo": campo,
                    "lido": lido,
                    "leitura_errada": foto[f"nota_{campo}"] != NotaCampo.CERTO.value,
                    # Sem resposta do inspetor, a dúvida fica.
                    "duvida": exame is None or merece_duvida(exame, lido),
                    "exame": exame and exame.model_dump(mode="json"),
                }
            )
    return linhas


def mostrar(modelo: str, linhas: list[dict]) -> None:
    """Escreve só o que interessa: onde houve dúvida e onde houve erro."""
    print(f"\n{modelo}")
    for linha in linhas:
        if linha["duvida"] or linha["leitura_errada"]:
            situacao = "lido errado" if linha["leitura_errada"] else "lido certo"
            reacao = "desconfiou" if linha["duvida"] else "NÃO DESCONFIOU"
            exame = linha["exame"] or {"rasura": None, "possiveis": None}
            print(
                f"  {linha['foto']:<8}{linha['campo']:<11}{linha['lido']!s:<8}{situacao:<12}"
                f"{reacao:<15}rasura={exame['rasura']} possíveis={exame['possiveis']}"
            )
    erradas = [linha for linha in linhas if linha["leitura_errada"]]
    certas = [linha for linha in linhas if not linha["leitura_errada"]]
    print(f"  Pegou {sum(linha['duvida'] for linha in erradas)} de {len(erradas)} erros.")
    print(f"  Desconfiou à toa de {sum(linha['duvida'] for linha in certas)} de {len(certas)}.")


if __name__ == "__main__":
    origem = max(PASTA_RESULTADOS.glob("canhoto_ajuste_*.json"))
    fotos_medidas = json.loads(origem.read_text(encoding="utf-8"))["fotos"]
    por_modelo = {}
    for nome in MODELOS:
        try:
            por_modelo[nome] = examinar(fotos_medidas, nome)
        except APIError as erro:
            print(f"\n{nome}: não deu para usar ({erro.code} {erro.status}).")
            continue
        mostrar(nome, por_modelo[nome])

    agora = datetime.now()
    registro = {
        "data": agora.isoformat(timespec="seconds"),
        "leituras_de": origem.name,
        "versao_prompt_inspetor": VERSAO_PROMPT_INSPETOR,
        "exames": por_modelo,
    }
    arquivo = PASTA_RESULTADOS / f"experimento_inspetor_{agora:%Y%m%d_%H%M%S}.json"
    arquivo.write_text(json.dumps(registro, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSalvo em {arquivo.relative_to(RAIZ)}")
