"""Experimento: tratar a imagem e ler de novo revela os números lidos errado?

Lê cada foto de ajuste em três versões e mostra se a resposta se mantém. Uma leitura
errada que se mantém nas três não seria descoberta pela releitura.
"""

import json
from datetime import datetime

from dossie_duplicata.agente import MODELO
from dossie_duplicata.avaliacao import PASTA_RESULTADOS, RAIZ, Grupo
from dossie_duplicata.avaliacao_canhoto import (
    QUALIDADES,
    NotaCampo,
    achar_foto,
    carregar_gabarito,
    dar_nota,
)
from dossie_duplicata.canhoto import (
    VERSAO_PROMPT_CANHOTO,
    LeituraCanhoto,
    copiar_canhoto,
    mostrar_foto_ao_gemini,
    mostrar_imagem_ao_gemini,
)
from dossie_duplicata.imagem import afiar, clarear


def classificar(lidos: list, esperado: str | int) -> str:
    """Diz se as leituras concordam entre si e se a primeira está certa."""
    concordam = all(dar_nota(lido, lidos[0]) == NotaCampo.CERTO for lido in lidos)
    certa = dar_nota(lidos[0], esperado) == NotaCampo.CERTO
    if concordam:
        return "certa e firme" if certa else "ERRADA E FIRME"
    return "certa, mas variou" if certa else "errada, e variou"


if __name__ == "__main__":
    linhas = []
    for gabarito in carregar_gabarito(Grupo.AJUSTE):
        for qualidade in QUALIDADES:
            foto = achar_foto(gabarito.canhoto, qualidade)
            if foto is None:
                continue
            copias = [
                copiar_canhoto(foto, mostrar_foto_ao_gemini),
                copiar_canhoto(clarear(foto), mostrar_imagem_ao_gemini),
                copiar_canhoto(afiar(foto), mostrar_imagem_ao_gemini),
            ]
            copias = [copia or LeituraCanhoto() for copia in copias]
            campos = {
                "pedido": ([copia.pedido for copia in copias], gabarito.pedido),
                "quantidade": (
                    [copia.quantidade_recebida for copia in copias],
                    gabarito.quantidade,
                ),
            }
            for campo, (lidos, esperado) in campos.items():
                resultado = classificar(lidos, esperado)
                linhas.append(
                    {
                        "foto": f"{gabarito.canhoto} {qualidade}",
                        "campo": campo,
                        "original_clareada_afiada": lidos,
                        "esperado": esperado,
                        "resultado": resultado,
                    }
                )
                print(f"{gabarito.canhoto} {qualidade:<5}{campo:<11}{resultado:<19}{lidos}")

    print("\nResumo")
    for tipo in ("certa e firme", "certa, mas variou", "errada, e variou", "ERRADA E FIRME"):
        print(f"  {tipo:<18} {sum(linha['resultado'] == tipo for linha in linhas)}")

    agora = datetime.now()
    registro = {
        "data": agora.isoformat(timespec="seconds"),
        "modelo": MODELO,
        "versao_prompt_canhoto": VERSAO_PROMPT_CANHOTO,
        "leituras": linhas,
    }
    arquivo = PASTA_RESULTADOS / f"experimento_releitura_{agora:%Y%m%d_%H%M%S}.json"
    arquivo.write_text(json.dumps(registro, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSalvo em {arquivo.relative_to(RAIZ)}")
