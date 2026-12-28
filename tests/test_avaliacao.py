from pathlib import Path

from dossie_duplicata.avaliacao import Grupo, Nota, avaliar, carregar_casos, dar_nota, ler_sem_llm
from dossie_duplicata.modelos import Recomendacao

CASOS = carregar_casos(Path(__file__).parent.parent / "dados" / "casos.json")


def test_todos_os_casos_cabem_no_formato():
    assert len(CASOS) == 30


def test_nao_ha_id_repetido():
    ids = [caso.id for caso in CASOS]
    assert len(ids) == len(set(ids))


def test_18_casos_de_ajuste_e_12_finais():
    grupos = [caso.grupo for caso in CASOS]
    assert grupos.count(Grupo.AJUSTE) == 18
    assert grupos.count(Grupo.FINAL) == 12


def test_cada_grupo_tem_as_quatro_saidas():
    for grupo in Grupo:
        saidas = {caso.esperado for caso in CASOS if caso.grupo == grupo}
        assert saidas == set(Recomendacao)


def test_aceitar_quando_faltava_prova_e_erro_grave():
    nota = dar_nota(Recomendacao.ACEITAR, esperado=Recomendacao.BUSCAR_PROVAS)
    assert nota == Nota.ERRO_GRAVE


def test_buscar_provas_quando_podia_aceitar_e_revisao_desnecessaria():
    nota = dar_nota(Recomendacao.BUSCAR_PROVAS, esperado=Recomendacao.ACEITAR)
    assert nota == Nota.REVISAO_DESNECESSARIA


def test_so_regras_erra_os_dois_casos_que_dependem_da_anotacao():
    ajuste = [caso for caso in CASOS if caso.grupo == Grupo.AJUSTE]
    errados = [r.teste.id for r in avaliar(ajuste, ler_sem_llm) if r.nota != Nota.ACERTO]
    assert errados == [22, 29]


def test_com_a_ia_fora_do_ar_nenhum_erro_e_grave():
    # Sem leitura, a dúvida vira revisão por uma pessoa. Os números estão nas conclusões do README.
    notas = [resultado.nota for resultado in avaliar(CASOS, lambda anotacao: None)]
    assert notas.count(Nota.ACERTO) == 26
    assert Nota.ERRO_GRAVE not in notas
