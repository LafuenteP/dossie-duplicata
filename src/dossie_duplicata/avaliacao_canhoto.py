"""Mede a leitura de canhotos fotografados: copiar, desconfiar e entender.

As fotos ficam fora do repositório, em uma pasta `fotos` ao lado dele.
"""

import argparse
import json
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from enum import Enum
from pathlib import Path

from dossie_duplicata.agente import MODELO, VERSAO_PROMPT
from dossie_duplicata.avaliacao import PASTA_RESULTADOS, RAIZ, Grupo, ler_com_llm
from dossie_duplicata.canhoto import (
    VERSAO_PROMPT_CANHOTO,
    LeituraCanhoto,
    copiar_canhoto,
    mostrar_foto_ao_gemini,
)
from dossie_duplicata.inspetor import (
    MODELO_INSPETOR,
    VERSAO_PROMPT_INSPETOR,
    inspecionar,
    merece_duvida,
    mostrar_foto_ao_inspetor,
)
from dossie_duplicata.modelos import Problema

PASTA_FOTOS = RAIZ.parent / "fotos"
MARCA_SEM_PREENCHER = "ESCREVA AQUI"
QUALIDADES = ("boa", "ruim")


@dataclass(frozen=True)
class Gabarito:
    """O que uma pessoa leu no papel."""

    canhoto: str
    pedido: str
    quantidade: int
    observacao: str
    problema: Problema


class NotaCampo(str, Enum):
    """Ler errado é pior do que não ler: o vazio avisa, o número errado não."""

    CERTO = "certo"
    VAZIO = "vazio"
    ERRADO = "errado"


def carregar_gabarito(grupo: Grupo) -> list[Gabarito]:
    """Lê as linhas já preenchidas. As que faltam preencher são puladas."""
    linhas = (PASTA_FOTOS / grupo.value / "gabarito.txt").read_text(encoding="utf-8").splitlines()
    gabaritos = []
    for linha in linhas:
        if not linha.strip() or linha.startswith("#") or MARCA_SEM_PREENCHER in linha:
            continue
        canhoto, pedido, quantidade, observacao, problema = [p.strip() for p in linha.split("|")]
        gabaritos.append(Gabarito(canhoto, pedido, int(quantidade), observacao, Problema(problema)))
    return gabaritos


def achar_foto(canhoto: str, qualidade: str) -> Path | None:
    """Procura, por exemplo, fotos/B/B1_Boa.jpg, sem ligar para maiúsculas."""
    pasta = PASTA_FOTOS / canhoto[0]
    if not pasta.exists():
        return None
    for arquivo in sorted(pasta.iterdir()):
        if arquivo.stem.lower() == f"{canhoto}_{qualidade}".lower():
            return arquivo
    return None


def dar_nota(lido: str | int | None, esperado: str | int) -> NotaCampo:
    """Compara um campo com o papel, sem ligar para espaços e maiúsculas."""
    if lido is None:
        return NotaCampo.VAZIO
    if str(lido).replace(" ", "").upper() == str(esperado).replace(" ", "").upper():
        return NotaCampo.CERTO
    return NotaCampo.ERRADO


def semelhanca(lido: str | None, esperado: str) -> float:
    """De 0 a 1, quanto o texto copiado se parece com o do papel."""
    return SequenceMatcher(None, (lido or "").lower(), esperado.lower(), autojunk=False).ratio()


def medir(gabarito: Gabarito, qualidade: str, foto: Path) -> dict:
    """Passa a foto pelo leitor e pelo inspetor e compara tudo com o gabarito."""
    copia = copiar_canhoto(foto, mostrar_foto_ao_gemini) or LeituraCanhoto()
    leitura = ler_com_llm(copia.observacao) if copia.observacao else None
    inspecao = inspecionar(foto, mostrar_foto_ao_inspetor)
    return {
        "canhoto": gabarito.canhoto,
        "qualidade": qualidade,
        "esperado": {
            "pedido": gabarito.pedido,
            "quantidade": gabarito.quantidade,
            "observacao": gabarito.observacao,
            "problema": gabarito.problema.value,
        },
        "copia": copia.model_dump(mode="json"),
        "leitura": leitura and leitura.model_dump(mode="json"),
        "inspecao": inspecao and inspecao.model_dump(mode="json"),
        # Sem resposta do inspetor, a dúvida fica e uma pessoa confere.
        "duvida_pedido": inspecao is None or merece_duvida(inspecao.pedido, copia.pedido),
        "duvida_quantidade": (
            inspecao is None or merece_duvida(inspecao.quantidade, copia.quantidade_recebida)
        ),
        "nota_pedido": dar_nota(copia.pedido, gabarito.pedido).value,
        "nota_quantidade": dar_nota(copia.quantidade_recebida, gabarito.quantidade).value,
        "semelhanca": round(semelhanca(copia.observacao, gabarito.observacao), 2),
        "problema_certo": leitura is not None and leitura.problema == gabarito.problema,
    }


def mostrar(resultados: list[dict]) -> None:
    """Escreve na tela uma linha por foto e o resumo de cada qualidade."""
    for resultado in resultados:
        copia = resultado["copia"]
        problema = resultado["leitura"]["problema"] if resultado["leitura"] else "nada"
        print(f"\n{resultado['canhoto']} {resultado['qualidade']}")
        for campo, lido in (
            ("pedido", copia["pedido"]),
            ("quantidade", copia["quantidade_recebida"]),
        ):
            duvida = "  <- inspetor desconfiou" if resultado[f"duvida_{campo}"] else ""
            print(f"  {campo:<11} {resultado[f'nota_{campo}']:<7} {lido}{duvida}")
        print(f"  observação  {resultado['semelhanca']:<7.0%} {copia['observacao']}")
        certo = "certo" if resultado["problema_certo"] else "errado"
        print(f"  problema    {certo:<7} {problema}")

    for qualidade in QUALIDADES:
        grupo = [resultado for resultado in resultados if resultado["qualidade"] == qualidade]
        if not grupo:
            continue
        print(f"\nFotos {qualidade}: {len(grupo)}")
        for campo in ("nota_pedido", "nota_quantidade"):
            notas = [resultado[campo] for resultado in grupo]
            contagem = ", ".join(f"{notas.count(nota.value)} {nota.value}" for nota in NotaCampo)
            print(f"  {campo.removeprefix('nota_'):<11} {contagem}")
        media = sum(resultado["semelhanca"] for resultado in grupo) / len(grupo)
        print(f"  observação  {media:.0%} de semelhança em média")
        print(f"  problema    {sum(r['problema_certo'] for r in grupo)} certos de {len(grupo)}")
    mostrar_cascata(resultados)


def mostrar_cascata(resultados: list[dict]) -> None:
    """Conta o que importa: erros que ninguém veria e pessoas chamadas à toa."""
    campos = [
        (resultado[f"nota_{campo}"], resultado[f"duvida_{campo}"])
        for resultado in resultados
        for campo in ("pedido", "quantidade")
    ]
    errados = [duvida for nota, duvida in campos if nota == NotaCampo.ERRADO.value]
    certos = [duvida for nota, duvida in campos if nota == NotaCampo.CERTO.value]
    vazios = len(campos) - len(errados) - len(certos)
    print(f"\nCascata, {len(campos)} números")
    print(f"  lidos errado: {len(errados)}, e o inspetor pegou {sum(errados)}")
    print(f"  passariam sem ninguém ver: {len(errados) - sum(errados)}")
    print(f"  lidos certo: {len(certos)}, e o inspetor desconfiou à toa de {sum(certos)}")
    print(f"  vazios, que sempre vão para uma pessoa: {vazios}")


if __name__ == "__main__":
    opcoes = argparse.ArgumentParser(description="Mede a leitura de canhotos fotografados.")
    opcoes.add_argument("--final", action="store_true", help="usa as fotos finais, uma vez só")
    grupo_escolhido = Grupo.FINAL if opcoes.parse_args().final else Grupo.AJUSTE
    if grupo_escolhido == Grupo.FINAL and list(PASTA_RESULTADOS.glob("canhoto_final_*.json")):
        opcoes.exit(message="A medição final das fotos já foi feita. Ela só vale uma vez.\n")

    medidos = []
    for gabarito in carregar_gabarito(grupo_escolhido):
        for qualidade in QUALIDADES:
            foto = achar_foto(gabarito.canhoto, qualidade)
            if foto is None:
                print(f"Sem foto {qualidade} do canhoto {gabarito.canhoto}.")
                continue
            medidos.append(medir(gabarito, qualidade, foto))
    if not medidos:
        opcoes.exit(message="Nenhuma foto com gabarito preenchido.\n")
    mostrar(medidos)

    agora = datetime.now()
    registro = {
        "data": agora.isoformat(timespec="seconds"),
        "grupo": grupo_escolhido.value,
        "modelo": MODELO,
        "versao_prompt_canhoto": VERSAO_PROMPT_CANHOTO,
        "versao_prompt_anotacao": VERSAO_PROMPT,
        "modelo_inspetor": MODELO_INSPETOR,
        "versao_prompt_inspetor": VERSAO_PROMPT_INSPETOR,
        "fotos": medidos,
    }
    PASTA_RESULTADOS.mkdir(exist_ok=True)
    arquivo = PASTA_RESULTADOS / f"canhoto_{grupo_escolhido.value}_{agora:%Y%m%d_%H%M%S}.json"
    arquivo.write_text(json.dumps(registro, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSalvo em {arquivo.relative_to(RAIZ)}")
