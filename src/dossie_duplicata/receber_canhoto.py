"""Recebe a foto do canhoto de um caso e atualiza a sugestão.

Cada degrau só passa adiante o que não resolveu: leitor, inspetor, cruzamento com os
documentos e, por último, uma pessoa.
"""

import argparse
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from google.genai.errors import APIError

from dossie_duplicata.agente import ler_anotacao, perguntar_ao_gemini
from dossie_duplicata.canhoto import (
    LeituraCanhoto,
    RegistroCanhoto,
    copiar_canhoto,
    mostrar_foto_ao_gemini,
)
from dossie_duplicata.dossie import NOME_RECOMENDACAO, salvar
from dossie_duplicata.inspetor import (
    Exame,
    Inspecao,
    inspecionar,
    merece_duvida,
    mostrar_foto_ao_inspetor,
    so_algarismos,
)
from dossie_duplicata.modelos import Caso, LeituraAnotacao, Problema, Prova, Recebimento
from dossie_duplicata.recomendacao import problema_na_entrega, recomendar
from dossie_duplicata.releitura import ler_caso

SERVICO_INDISPONIVEL = (429, 503)  # sem cota ou ocupado
SEM_PROBLEMA_CLARO = (Problema.NENHUM, Problema.INCERTO)


@dataclass(frozen=True)
class Duvida:
    """Um campo que uma pessoa precisa conferir no papel."""

    campo: str
    lido: str | int | None
    motivo: str


def achar_duvidas(caso: Caso, copia: LeituraCanhoto, inspecao: Inspecao | None) -> list[Duvida]:
    """Reúne os campos que o inspetor estranhou ou que não batem com os documentos."""
    lidos = {
        "pedido": (copia.pedido, numero_do_pedido(caso), inspecao and inspecao.pedido),
        "quantidade_recebida": (
            copia.quantidade_recebida,
            quantidade_esperada(caso),
            inspecao and inspecao.quantidade,
        ),
    }
    duvidas = []
    for campo, (lido, esperado, exame) in lidos.items():
        motivo = motivo_da_duvida(lido, esperado, exame)
        if motivo:
            duvidas.append(Duvida(campo, lido, motivo))
    return duvidas


def motivo_da_duvida(
    lido: str | int | None, esperado: str | int | None, exame: Exame | None
) -> str | None:
    """Explica por que o campo precisa de uma pessoa, ou devolve None se está tudo bem."""
    if lido is None:
        return "não deu para ler"
    if exame is None:
        return "o inspetor não respondeu"
    if exame.rasura:
        return "há rasura"
    if merece_duvida(exame, lido):
        outros = [p for p in exame.possiveis if so_algarismos(p) != so_algarismos(lido)]
        return f"também poderia ser {' ou '.join(outros) or 'outra coisa'}"
    if so_algarismos(lido) != so_algarismos(esperado):
        # O número esperado fica de fora: ele empurraria a pessoa para a resposta conveniente.
        return "não bate com os documentos"
    return None


def numero_do_pedido(caso: Caso) -> str | None:
    """O número do pedido, tirado do primeiro documento que o tiver."""
    if caso.pedido:
        return caso.pedido.numero
    if caso.nota:
        return caso.nota.numero_pedido
    return caso.recebimento.numero_pedido if caso.recebimento else None


def quantidade_esperada(caso: Caso) -> int | None:
    """A quantidade já registrada no recebimento ou, sem registro, a cobrada na nota."""
    if caso.recebimento:
        return caso.recebimento.quantidade_recebida
    return caso.nota.quantidade if caso.nota else None


def confirmar(
    copia: LeituraCanhoto, duvidas: list[Duvida], perguntar: Callable[[Duvida], str]
) -> LeituraCanhoto:
    """Troca os campos em dúvida pelo que a pessoa leu no papel."""
    respostas = {duvida.campo: perguntar(duvida) for duvida in duvidas}
    return LeituraCanhoto.model_validate(copia.model_dump() | respostas)


def juntar_ao_caso(
    caso: Caso, canhoto: LeituraCanhoto, leitura: LeituraAnotacao | None, hoje: date
) -> tuple[Caso, bool, str]:
    """Devolve o caso atualizado, se a foto vale como ressalva e por quê.

    Espera um canhoto já confirmado. O registro que o recebimento já tinha é mantido:
    a foto só preenche o que faltava.
    """
    pedido = numero_do_pedido(caso)
    if so_algarismos(canhoto.pedido) != so_algarismos(pedido):
        raise ValueError(f"O canhoto é do pedido {canhoto.pedido}, e o caso é do {pedido}.")

    problema_do_caso = problema_na_entrega(caso, None)
    recebimento = caso.recebimento
    if recebimento is None:
        recebimento = Recebimento(
            numero_pedido=pedido,
            # O canhoto não traz a data da entrega, então fica a do dia em que a foto chegou.
            data_recebimento=hoje,
            quantidade_recebida=canhoto.quantidade_recebida,
            anotacao=canhoto.observacao,
        )
    elif recebimento.anotacao is None:
        recebimento = recebimento.model_copy(update={"anotacao": canhoto.observacao})
    dados = caso.model_dump() | {"recebimento": recebimento.model_dump()}

    vale, motivo = vale_como_ressalva(recebimento, canhoto, leitura, problema_do_caso)
    if vale:
        dados["provas"] = caso.provas | {Prova.COMPROVANTE_COM_RESSALVA}
    # Validar de novo garante que a junção não criou um caso impossível.
    return Caso.model_validate(dados), vale, motivo


def vale_como_ressalva(
    recebimento: Recebimento,
    canhoto: LeituraCanhoto,
    leitura: LeituraAnotacao | None,
    problema_do_caso: Problema,
) -> tuple[bool, str]:
    """A ressalva precisa relatar um problema claro, e o mesmo problema do caso."""
    if canhoto.quantidade_recebida != recebimento.quantidade_recebida:
        return False, (
            f"O canhoto diz {canhoto.quantidade_recebida}, "
            f"e o registro do recebimento diz {recebimento.quantidade_recebida}."
        )
    if leitura is None or leitura.problema in SEM_PROBLEMA_CLARO:
        return False, "A observação do canhoto não relata um problema claro."
    if problema_do_caso not in (Problema.NENHUM, leitura.problema):
        return False, "O problema escrito no canhoto não é o mesmo do caso."
    return True, "A observação relata o problema, e os números foram conferidos."


def inspecionar_se_der(foto: Path) -> Inspecao | None:
    """Chama o inspetor. Se ele estiver ocupado ou sem cota, uma pessoa confere tudo."""
    try:
        return inspecionar(foto, mostrar_foto_ao_inspetor)
    except APIError as erro:
        if erro.code not in SERVICO_INDISPONIVEL:
            raise
        print("O inspetor não está disponível agora, então você vai conferir os dois números.")
        return None


def perguntar_na_tela(duvida: Duvida) -> str:
    """Pede para a pessoa olhar a foto e digitar o que está no papel."""
    nome = "o pedido" if duvida.campo == "pedido" else "a quantidade recebida"
    print(f"\nConfira {nome} no papel. Li {duvida.lido}, mas {duvida.motivo}.")
    while True:
        resposta = input("O que está escrito? ").strip()
        if so_algarismos(resposta) and (duvida.campo == "pedido" or resposta.isdigit()):
            return resposta
        print("Digite o número que está no papel.")


if __name__ == "__main__":
    opcoes = argparse.ArgumentParser(description="Junta a foto do canhoto a um caso.")
    opcoes.add_argument("caso", type=Path, help="JSON com os documentos do caso")
    opcoes.add_argument("foto", type=Path, help="foto do canhoto")
    opcoes.add_argument("--hoje", type=date.fromisoformat, default=date.today())
    opcoes.add_argument("--quem", default="não informado", help="quem confere os números")
    escolhas = opcoes.parse_args()

    def ler(anotacao: str) -> LeituraAnotacao | None:
        """Interpreta uma anotação com o LLM."""
        return ler_anotacao(anotacao, perguntar_ao_gemini)

    antes = Caso.model_validate_json(escolhas.caso.read_text(encoding="utf-8"))
    leitura_antes = ler_caso(antes, ler)
    print(f"Antes da foto: {NOME_RECOMENDACAO[recomendar(antes, escolhas.hoje, leitura_antes)]}")

    lido = copiar_canhoto(escolhas.foto, mostrar_foto_ao_gemini) or LeituraCanhoto()
    exame_da_foto = inspecionar_se_der(escolhas.foto)
    pendentes = achar_duvidas(antes, lido, exame_da_foto)
    if not pendentes:
        print("Números lidos sem dúvida.")
    conferido = confirmar(lido, pendentes, perguntar_na_tela)

    leitura_da_foto = ler(conferido.observacao) if conferido.observacao else None
    try:
        depois, vale, motivo = juntar_ao_caso(antes, conferido, leitura_da_foto, escolhas.hoje)
    except ValueError as erro:
        opcoes.exit(1, f"\nA foto não foi juntada ao caso. {erro}\n")
    # Se o caso já tinha anotação, ela continua valendo; senão, vale a do canhoto.
    tinha_anotacao = antes.recebimento is not None and antes.recebimento.anotacao is not None
    leitura_final = leitura_antes if tinha_anotacao else leitura_da_foto

    registro = RegistroCanhoto(
        foto=escolhas.foto,
        lido=lido,
        confirmado=conferido,
        duvidas=tuple(f"{duvida.campo}: {duvida.motivo}" for duvida in pendentes),
        quem=escolhas.quem if pendentes else "ninguém, não houve dúvida",
        vale_como_ressalva=vale,
        motivo=motivo,
    )
    nova = recomendar(depois, escolhas.hoje, leitura_final)
    print(f"\nVale como ressalva: {'sim' if vale else 'não'}. {motivo}")
    print(f"Depois da foto: {NOME_RECOMENDACAO[nova]}")
    pagina = salvar(depois, escolhas.hoje, leitura_final, Path("dossies"), registro)
    print(f"Dossiê salvo em {pagina}")
