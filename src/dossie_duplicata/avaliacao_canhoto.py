"""Mede a leitura de canhotos fotografados: copiar, desconfiar e entender.

As fotos ficam fora do repositório, em uma pasta `fotos` ao lado dele.
"""

import argparse
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from difflib import SequenceMatcher
from enum import Enum
from pathlib import Path

from google.genai.errors import APIError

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
    so_algarismos,
)
from dossie_duplicata.modelos import LeituraAnotacao, Problema

PASTA_FOTOS = RAIZ.parent / "fotos"
MARCA_SEM_PREENCHER = "ESCREVA AQUI"
QUALIDADES = ("boa", "ruim")
COTA_ESGOTADA = 429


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


def canhotos_sem_gabarito(grupo: Grupo) -> list[str]:
    """Os canhotos que ainda esperam uma pessoa copiar o que está no papel."""
    linhas = (PASTA_FOTOS / grupo.value / "gabarito.txt").read_text(encoding="utf-8").splitlines()
    return [
        linha.split("|")[0].strip()
        for linha in linhas
        if MARCA_SEM_PREENCHER in linha and not linha.startswith("#")
    ]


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


def entendeu_o_problema(
    copia: LeituraCanhoto | None, leitura: LeituraAnotacao | None, gabarito: Gabarito
) -> bool:
    """Diz se o problema saiu certo. Papel sem observação só exige que nada seja inventado."""
    if copia is None:
        return False
    if not gabarito.observacao:
        return not copia.observacao and gabarito.problema == Problema.NENHUM
    return leitura is not None and leitura.problema == gabarito.problema


def medir(gabarito: Gabarito, qualidade: str, foto: Path) -> dict:
    """Passa a foto pelo leitor e pelo inspetor e compara tudo com o gabarito."""
    resposta = copiar_canhoto(foto, mostrar_foto_ao_gemini)
    copia = resposta or LeituraCanhoto()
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
        "problema_certo": entendeu_o_problema(resposta, leitura, gabarito),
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


def recontar(fotos: list[dict], gabaritos: list[Gabarito]) -> list[dict]:
    """Dá as notas de novo, com as respostas já guardadas e o gabarito conferido no papel.

    Não chama a IA. Compara só os algarismos, como o resto do sistema: "P. 357." e "P-357"
    são a mesma leitura.
    """
    por_canhoto = {gabarito.canhoto: gabarito for gabarito in gabaritos}
    recontadas = []
    for foto in fotos:
        gabarito = por_canhoto[foto["canhoto"]]
        copia = LeituraCanhoto.model_validate(foto["copia"])
        leitura = foto["leitura"] and LeituraAnotacao.model_validate(foto["leitura"])
        esperado = asdict(gabarito) | {"problema": gabarito.problema.value}
        esperado.pop("canhoto")
        recontadas.append(
            foto
            | {
                "esperado": esperado,
                "nota_pedido": nota_dos_algarismos(copia.pedido, gabarito.pedido).value,
                "nota_quantidade": nota_dos_algarismos(
                    copia.quantidade_recebida, gabarito.quantidade
                ).value,
                "semelhanca": round(semelhanca(copia.observacao, gabarito.observacao), 2),
                "problema_certo": entendeu_o_problema(copia, leitura, gabarito),
            }
        )
    return recontadas


def nota_dos_algarismos(lido: str | int | None, esperado: str | int) -> NotaCampo:
    """Dá a nota sem ligar para letras, pontos e traços em volta do número."""
    return dar_nota(None if lido is None else so_algarismos(lido), so_algarismos(esperado))


def versoes(grupo: Grupo) -> dict:
    """O que identifica uma medição. Mudou algo aqui, as fotos já medidas não valem mais."""
    return {
        "grupo": grupo.value,
        "modelo": MODELO,
        "versao_prompt_canhoto": VERSAO_PROMPT_CANHOTO,
        "versao_prompt_anotacao": VERSAO_PROMPT,
        "modelo_inspetor": MODELO_INSPETOR,
        "versao_prompt_inspetor": VERSAO_PROMPT_INSPETOR,
    }


def retomar(parcial: Path, identidade: dict) -> list[dict]:
    """Devolve as fotos que já tinham sido medidas com os mesmos modelos e prompts."""
    if not parcial.exists():
        return []
    registro = json.loads(parcial.read_text(encoding="utf-8"))
    fotos = registro.pop("fotos")
    return fotos if registro == identidade else []


def guardar(arquivo: Path, conteudo: dict) -> None:
    """Grava o registro da medição."""
    arquivo.parent.mkdir(exist_ok=True)
    arquivo.write_text(json.dumps(conteudo, ensure_ascii=False, indent=2), encoding="utf-8")


def medir_grupo(grupo: Grupo, medir_foto: Callable = medir) -> list[dict] | None:
    """Mede as fotos que faltam e guarda cada uma na hora.

    Devolve None se a cota da API acabar no meio. Rodar de novo continua de onde parou, então
    cada foto da medição final é medida uma vez só.
    """
    parcial = PASTA_RESULTADOS / f"parcial_canhoto_{grupo.value}.json"
    identidade = versoes(grupo)
    medidas = retomar(parcial, identidade)
    feitas = {(foto["canhoto"], foto["qualidade"]) for foto in medidas}
    fotos = [
        (gabarito, qualidade, foto)
        for gabarito in carregar_gabarito(grupo)
        for qualidade in QUALIDADES
        if (foto := achar_foto(gabarito.canhoto, qualidade))
    ]
    for gabarito, qualidade, foto in fotos:
        if (gabarito.canhoto, qualidade) in feitas:
            continue
        try:
            medidas.append(medir_foto(gabarito, qualidade, foto))
        except APIError as erro:
            if erro.code != COTA_ESGOTADA:
                raise
            # O placar parcial não aparece: ver o resultado no meio seria espiar a final.
            print(f"A cota da API acabou: {len(medidas)} de {len(fotos)} fotos medidas.")
            print("O que já foi medido está guardado. Rode de novo quando a cota voltar.")
            return None
        guardar(parcial, identidade | {"fotos": medidas})
        print(f"{len(medidas)} de {len(fotos)} fotos medidas.")
    return medidas


if __name__ == "__main__":
    opcoes = argparse.ArgumentParser(description="Mede a leitura de canhotos fotografados.")
    opcoes.add_argument("--final", action="store_true", help="usa as fotos finais, uma vez só")
    opcoes.add_argument("--recontar", type=Path, help="refaz as notas de uma medição já salva")
    escolhas = opcoes.parse_args()
    if escolhas.recontar:
        medicao = json.loads(escolhas.recontar.read_text(encoding="utf-8"))
        medicao["fotos"] = recontar(medicao["fotos"], carregar_gabarito(Grupo(medicao["grupo"])))
        mostrar(medicao["fotos"])
        corrigido = PASTA_RESULTADOS / f"conferido_{escolhas.recontar.name}"
        guardar(corrigido, medicao | {"recontado_de": escolhas.recontar.name})
        opcoes.exit(0, f"\nSalvo em {corrigido.relative_to(RAIZ)}\n")

    grupo_escolhido = Grupo.FINAL if escolhas.final else Grupo.AJUSTE
    if grupo_escolhido == Grupo.FINAL:
        if list(PASTA_RESULTADOS.glob("canhoto_final_*.json")):
            opcoes.exit(1, "A medição final das fotos já foi feita. Ela só vale uma vez.\n")
        faltam = canhotos_sem_gabarito(grupo_escolhido)
        if faltam:
            opcoes.exit(
                1,
                f"Falta preencher o gabarito de: {', '.join(faltam)}.\n"
                "Se uma folha não vai ser usada, apague as linhas dela.\n",
            )

    resultados_medidos = medir_grupo(grupo_escolhido)
    if resultados_medidos is None:
        opcoes.exit(1)
    if not resultados_medidos:
        opcoes.exit(1, "Nenhuma foto com gabarito preenchido.\n")
    mostrar(resultados_medidos)

    agora = datetime.now()
    destino = PASTA_RESULTADOS / f"canhoto_{grupo_escolhido.value}_{agora:%Y%m%d_%H%M%S}.json"
    guardar(
        destino,
        {"data": agora.isoformat(timespec="seconds")}
        | versoes(grupo_escolhido)
        | {"fotos": resultados_medidos},
    )
    (PASTA_RESULTADOS / f"parcial_canhoto_{grupo_escolhido.value}.json").unlink()
    print(f"\nSalvo em {destino.relative_to(RAIZ)}")
