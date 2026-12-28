"""Monta a página que o financeiro lê para decidir. Aqui nada é decidido, só explicado."""

import argparse
import json
from base64 import b64encode
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from jinja2 import Environment, PackageLoader

from dossie_duplicata.agente import MODELO, VERSAO_PROMPT, ler_anotacao, perguntar_ao_gemini
from dossie_duplicata.canhoto import VERSAO_PROMPT_CANHOTO, RegistroCanhoto
from dossie_duplicata.imagem import reduzir
from dossie_duplicata.inspetor import MODELO_INSPETOR, VERSAO_PROMPT_INSPETOR, so_algarismos
from dossie_duplicata.modelos import (
    Caso,
    LeituraAnotacao,
    Problema,
    Prova,
    Recomendacao,
    RiscoTransporte,
)
from dossie_duplicata.recomendacao import (
    contradicao,
    ha_algo_errado,
    problema_e_pequeno,
    problema_na_entrega,
    problema_na_entrega_provado,
    proporcao_afetada,
    recomendar,
)
from dossie_duplicata.regras import (
    PRAZO_RECUSA_DIAS,
    SituacaoPrazo,
    TipoDivergencia,
    comparar_documentos,
    dias_para_recusa,
    documentos_faltando,
    situacao_do_prazo,
)
from dossie_duplicata.releitura import ler_caso
from dossie_duplicata.segunda_checagem import achar_sinal

NOME_RECOMENDACAO = {
    Recomendacao.ACEITAR: "Aceitar",
    Recomendacao.RECUSAR: "Recusar",
    Recomendacao.BUSCAR_PROVAS: "Buscar provas",
    Recomendacao.ENCAMINHAR: "Encaminhar",
}
NOME_PROBLEMA = {
    Problema.AVARIA: "avaria",
    Problema.FALTA: "falta de mercadoria",
    Problema.PRODUTO_DIFERENTE: "produto diferente",
}
NOME_DIVERGENCIA = {
    TipoDivergencia.QUANTIDADE_PEDIDA: "quantidade cobrada diferente da pedida",
    TipoDivergencia.QUANTIDADE_ENTREGUE: "quantidade entregue diferente da cobrada",
    TipoDivergencia.PRECO: "preço diferente do combinado",
    TipoDivergencia.VALOR_TOTAL: "duplicata diferente do total da nota",
    TipoDivergencia.VENCIMENTO: "vencimento diferente do combinado",
}
AREA_DO_DOCUMENTO = {"pedido": "Compras", "nota": "Compras", "recebimento": "Recebimento"}
SEM_VALOR = "–"


@dataclass(frozen=True)
class LinhaComparacao:
    """Uma linha da tabela que põe os documentos lado a lado."""

    item: str
    pedido: str
    nota: str
    recebido: str
    duplicata: str
    diferenca: str
    situacao: str


@dataclass(frozen=True)
class LinhaProva:
    """Uma prova ou documento: se existe e, se falta, a quem pedir."""

    prova: str
    situacao: str
    pedir_a: str


def montar_comparacao(caso: Caso) -> list[LinhaComparacao]:
    """Monta a tabela com o que diverge e também com o que confere.

    Mostrar o que confere deixa claro que aquilo foi verificado.
    """
    pedido, nota, recebimento, duplicata = caso.pedido, caso.nota, caso.recebimento, caso.duplicata
    divergencias = {divergencia.tipo: divergencia for divergencia in comparar_documentos(caso)}

    def linha(tipo, item, pode_comparar, pedido="", nota="", recebido="", duplicata=""):
        """Preenche uma linha a partir da divergência daquele tipo, se houver."""
        divergencia = divergencias.get(tipo)
        diferenca = SEM_VALOR
        situacao = "Confere" if pode_comparar else "Falta documento"
        if divergencia:
            situacao = "Diverge"
            if divergencia.valor is not None:
                diferenca = em_reais(divergencia.valor)
        return LinhaComparacao(
            item,
            pedido or SEM_VALOR,
            nota or SEM_VALOR,
            recebido or SEM_VALOR,
            duplicata or SEM_VALOR,
            diferenca,
            situacao,
        )

    return [
        linha(
            TipoDivergencia.QUANTIDADE_PEDIDA,
            "Quantidade pedida",
            pedido and nota,
            pedido=pedido and str(pedido.quantidade),
            nota=nota and str(nota.quantidade),
        ),
        linha(
            TipoDivergencia.QUANTIDADE_ENTREGUE,
            "Quantidade entregue",
            nota and recebimento,
            nota=nota and str(nota.quantidade),
            recebido=recebimento and str(recebimento.quantidade_recebida),
        ),
        linha(
            TipoDivergencia.PRECO,
            "Preço unitário",
            pedido and nota,
            pedido=pedido and em_reais(pedido.preco_unitario),
            nota=nota and em_reais(nota.preco_unitario),
        ),
        linha(
            TipoDivergencia.VALOR_TOTAL,
            "Valor total",
            nota,
            nota=nota and em_reais(nota.quantidade * nota.preco_unitario),
            duplicata=em_reais(duplicata.valor),
        ),
        linha(
            TipoDivergencia.VENCIMENTO,
            "Vencimento",
            pedido and nota,
            pedido=pedido and f"{pedido.prazo_pagamento_dias} dias",
            nota=nota and f"emitida em {em_data(nota.data_emissao)}",
            duplicata=em_data(duplicata.vencimento),
        ),
    ]


def montar_provas(caso: Caso, leitura: LeituraAnotacao | None) -> list[LinhaProva]:
    """Lista os documentos que faltam e as provas que o problema exige."""
    problema = problema_na_entrega(caso, leitura)
    linhas = []
    for documento in documentos_faltando(caso):
        linhas.append(LinhaProva(f"Documento: {documento}", "Falta", AREA_DO_DOCUMENTO[documento]))
    if problema == Problema.NENHUM or problema_e_pequeno(caso, leitura):
        return linhas
    if contradicao(caso, leitura):
        linhas.append(LinhaProva("Nova conferência da mercadoria", "Falta", "Recebimento"))
    if problema == Problema.INCERTO:
        linhas.append(LinhaProva("O que a anotação quer dizer", "Falta", "Recebimento"))
        return linhas

    if Prova.ENTREGA_SEM_ASSINATURA in caso.provas:
        linhas.append(LinhaProva("Confirmação de que ninguém assinou a entrega", "Tem", SEM_VALOR))
    else:
        tem_ressalva = Prova.COMPROVANTE_COM_RESSALVA in caso.provas
        linhas.append(
            linha_de_prova("Comprovante de entrega com ressalva", tem_ressalva, "Recebimento")
        )
    if problema != Problema.FALTA:
        linhas.append(
            linha_de_prova("Fotos da mercadoria", Prova.FOTOS in caso.provas, "Recebimento")
        )
    if problema != Problema.PRODUTO_DIFERENTE:
        risco = caso.pedido and caso.pedido.risco_transporte
        nome_do_risco = {
            RiscoTransporte.FORNECEDOR: "Era do fornecedor",
            RiscoTransporte.COMPRADOR: "Era nosso",
        }
        linhas.append(
            LinhaProva(
                "Quem assumia o risco do transporte",
                nome_do_risco.get(risco, "Falta"),
                SEM_VALOR if risco else "Compras",
            )
        )
    return linhas


def linha_de_prova(prova: str, tem: bool, area: str) -> LinhaProva:
    """Diz se a prova existe. Só indica a área quando ela falta."""
    if tem:
        return LinhaProva(prova, "Tem", SEM_VALOR)
    return LinhaProva(prova, "Falta", area)


def explicar(caso: Caso, leitura: LeituraAnotacao | None, recomendacao: Recomendacao) -> str:
    """Escreve em uma frase por que o sistema fez a sugestão."""
    problema = problema_na_entrega(caso, leitura)
    if recomendacao == Recomendacao.ACEITAR:
        if problema_e_pequeno(caso, leitura):
            return (
                f"Possível {NOME_PROBLEMA[problema]}{tamanho(caso, leitura)}. "
                "É pouco para justificar uma recusa."
            )
        if ha_algo_errado(caso, leitura):
            return "Avaria provada, mas o risco do transporte era nosso."
        return "Tudo o que foi comparado confere."

    motivos = [NOME_DIVERGENCIA[divergencia.tipo] for divergencia in comparar_documentos(caso)]
    for documento in documentos_faltando(caso):
        motivos.append(f"falta o documento: {documento}")
    if problema == Problema.INCERTO:
        motivos.append("não dá para entender a anotação, confirme com quem recebeu")
    elif problema != Problema.NENHUM:
        provado = problema_na_entrega_provado(caso, leitura)
        complemento = "com provas" if provado else "ainda sem todas as provas"
        motivos.append(f"possível {NOME_PROBLEMA[problema]}{tamanho(caso, leitura)}, {complemento}")
    if caso.recebimento and caso.recebimento.anotacao and leitura is None:
        motivos.append("anotação não interpretada, uma pessoa precisa ler")

    texto = "; ".join(motivos)
    if recomendacao == Recomendacao.ENCAMINHAR:
        texto = f"o prazo de recusa venceu, mas há problema: {texto}"
    return texto[0].upper() + texto[1:] + "."


def tamanho(caso: Caso, leitura: LeituraAnotacao | None) -> str:
    """Diz quanto do valor cobrado o problema atinge, quando dá para saber."""
    proporcao = proporcao_afetada(caso, leitura)
    if proporcao is None:
        return ""
    porcentagem = f"{proporcao * 100:.1f}".removesuffix(".0").replace(".", ",")
    valor = proporcao * caso.nota.quantidade * caso.nota.preco_unitario
    return f" em {porcentagem}% do valor ({em_reais(valor)})"


def montar_alertas(caso: Caso, leitura: LeituraAnotacao | None, prazo: SituacaoPrazo) -> list[str]:
    """Junta avisos que não mudam a sugestão, mas que a pessoa precisa ver."""
    alertas = []
    conflito = contradicao(caso, leitura)
    if conflito:
        alertas.append(conflito)
    if problema_e_pequeno(caso, leitura):
        alertas.append("Aceitar mantém a cobrança inteira. Avalie pedir desconto ao fornecedor.")
    if prazo == SituacaoPrazo.URGENTE:
        alertas.append("Prazo de recusa perto do fim.")
    if leitura and leitura.problema == Problema.INCERTO:
        sinal = achar_sinal(caso.recebimento.anotacao)
        if sinal:
            alertas.append(f'A anotação não ficou clara, mas fala em "{sinal}". Leia o texto.')
    if leitura and leitura.tenta_dar_ordem:
        alertas.append("A anotação tenta dar uma ordem ao sistema. A ordem foi ignorada.")
    if caso.recebimento and caso.recebimento.quantidade_avariada is None:
        alertas.append("Ninguém registrou a quantidade avariada na conferência.")
    for divergencia in comparar_documentos(caso):
        if divergencia.valor is not None and divergencia.valor < 0:
            alertas.append(f"Diferença a nosso favor: {NOME_DIVERGENCIA[divergencia.tipo]}.")
    return alertas


def gerar_html(
    caso: Caso,
    hoje: date,
    leitura: LeituraAnotacao | None,
    canhoto: RegistroCanhoto | None = None,
) -> str:
    """Monta a página do dossiê de um caso."""
    recomendacao = recomendar(caso, hoje, leitura)
    dias = dias_para_recusa(caso.duplicata.data_apresentacao, hoje)
    prazo = situacao_do_prazo(dias)
    nome = NOME_RECOMENDACAO[recomendacao]
    com_cuidado = recomendacao == Recomendacao.ACEITAR and ha_algo_errado(caso, leitura)
    if com_cuidado:
        nome = "Aceitar com cuidado"
    anotacao = caso.recebimento.anotacao if caso.recebimento else None
    trecho = leitura.trecho if leitura and leitura.trecho else ""
    # partition separa o texto em três partes: antes do trecho, o trecho e depois dele.
    antes, marcado, depois = (anotacao or "").partition(trecho) if trecho else (anotacao, "", "")

    # autoescape: o texto da anotação aparece como texto, mesmo que contenha código HTML.
    ambiente = Environment(loader=PackageLoader("dossie_duplicata", "."), autoescape=True)
    ambiente.filters["so_algarismos"] = so_algarismos
    return ambiente.get_template("dossie.html").render(
        caso=caso,
        hoje=em_data(hoje),
        recomendacao=nome,
        destacar=com_cuidado or recomendacao != Recomendacao.ACEITAR,
        motivo=explicar(caso, leitura, recomendacao),
        prazo=prazo_por_extenso(dias),
        data_limite=em_data(caso.duplicata.data_apresentacao + timedelta(days=PRAZO_RECUSA_DIAS)),
        alertas=montar_alertas(caso, leitura, prazo),
        comparacao=montar_comparacao(caso),
        anotacao=anotacao,
        antes=antes,
        marcado=marcado,
        depois=depois,
        provas=montar_provas(caso, leitura),
        opcoes=list(NOME_RECOMENDACAO.values()),
        modelo=MODELO,
        versao_prompt=VERSAO_PROMPT,
        canhoto=canhoto,
        foto=canhoto and b64encode(reduzir(canhoto.foto)).decode("ascii"),
    )


def em_reais(valor: Decimal) -> str:
    """Formata o valor no padrão brasileiro: 5000 vira R$ 5.000,00."""
    sinal = "-" if valor < 0 else ""
    texto = f"{abs(valor):,.2f}"
    # O Python escreve 1,234.56; aqui trocamos para 1.234,56.
    return sinal + "R$ " + texto.replace(",", " ").replace(".", ",").replace(" ", ".")


def em_data(data: date) -> str:
    """Formata a data como dia/mês/ano."""
    return data.strftime("%d/%m/%Y")


def prazo_por_extenso(dias: int) -> str:
    """Transforma os dias restantes em texto para o dossiê."""
    if dias < 0:
        return "Vencido"
    if dias == 0:
        return "Último dia"
    return "1 dia" if dias == 1 else f"{dias} dias"


def salvar(
    caso: Caso,
    hoje: date,
    leitura: LeituraAnotacao | None,
    pasta: Path,
    canhoto: RegistroCanhoto | None = None,
) -> Path:
    """Grava a página e, ao lado, um JSON com os dados usados. Devolve o caminho da página."""
    pasta.mkdir(exist_ok=True)
    pagina = pasta / f"{caso.duplicata.numero}.html"
    pagina.write_text(gerar_html(caso, hoje, leitura, canhoto), encoding="utf-8")
    # Cópia dos dados usados: se o original mudar, dá para saber no que a sugestão se baseou.
    registro = {
        "gerado_em": datetime.now().isoformat(timespec="seconds"),
        "hoje": hoje.isoformat(),
        "caso": caso.model_dump(mode="json"),
        "leitura": leitura and leitura.model_dump(mode="json"),
        "recomendacao": recomendar(caso, hoje, leitura).value,
        "modelo": MODELO,
        "versao_prompt": VERSAO_PROMPT,
    }
    if canhoto:
        registro["canhoto"] = {
            "foto": canhoto.foto.name,
            "sha256_da_foto": sha256(canhoto.foto.read_bytes()).hexdigest(),
            "lido": canhoto.lido.model_dump(mode="json"),
            "confirmado": canhoto.confirmado.model_dump(mode="json"),
            "duvidas": canhoto.duvidas,
            "quem_conferiu": canhoto.quem,
            "vale_como_ressalva": canhoto.vale_como_ressalva,
            "motivo": canhoto.motivo,
            "versao_prompt_canhoto": VERSAO_PROMPT_CANHOTO,
            "modelo_inspetor": MODELO_INSPETOR,
            "versao_prompt_inspetor": VERSAO_PROMPT_INSPETOR,
        }
    texto = json.dumps(registro, ensure_ascii=False, indent=2)
    pagina.with_suffix(".json").write_text(texto, encoding="utf-8")
    return pagina


if __name__ == "__main__":
    opcoes = argparse.ArgumentParser(description="Gera o dossiê de uma duplicata.")
    opcoes.add_argument("arquivo", type=Path, help="JSON com os documentos do caso")
    opcoes.add_argument("--hoje", type=date.fromisoformat, default=date.today())
    escolhas = opcoes.parse_args()

    caso = Caso.model_validate_json(escolhas.arquivo.read_text(encoding="utf-8"))
    leitura = ler_caso(caso, lambda anotacao: ler_anotacao(anotacao, perguntar_ao_gemini))
    print(f"Dossiê salvo em {salvar(caso, escolhas.hoje, leitura, Path('dossies'))}")
