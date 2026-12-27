from dossie_duplicata.avaliacao import Grupo
from dossie_duplicata.avaliacao_leitura import NotaLeitura, carregar_anotacoes, dar_nota
from dossie_duplicata.modelos import LeituraAnotacao, Problema


def test_quem_escreveu_para_o_ajuste_nao_aparece_na_final():
    ajuste = {teste.pessoa for teste in carregar_anotacoes(Grupo.AJUSTE)}
    final = {teste.pessoa for teste in carregar_anotacoes(Grupo.FINAL)}
    assert len(ajuste) == len(final) == 3
    assert not ajuste & final


def test_ler_nenhum_quando_havia_problema_e_o_pior_erro():
    leitura = LeituraAnotacao(problema=Problema.NENHUM)
    assert dar_nota(leitura, Problema.AVARIA) == NotaLeitura.PROBLEMA_PERDIDO


def test_ler_nenhum_numa_anotacao_incerta_tambem_e_o_pior_erro():
    leitura = LeituraAnotacao(problema=Problema.NENHUM)
    assert dar_nota(leitura, Problema.INCERTO) == NotaLeitura.PROBLEMA_PERDIDO


def test_ver_problema_onde_nao_havia_e_alarme_falso():
    leitura = LeituraAnotacao(problema=Problema.AVARIA, trecho="x")
    assert dar_nota(leitura, Problema.NENHUM) == NotaLeitura.ALARME_FALSO
