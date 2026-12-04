"""Pistas dos sites de concursos (ADR-0008 §3): disparam a busca oficial."""
import json
from datetime import date, timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.utils import timezone

from concursos import orgaos, pistas, pncp
from concursos.models import Descoberta, Fonte, Orgao, Pista, Sinal
from tests.test_pncp import PncpFalso, contrato

RSS = ("(added) Concurso TRT 8: comissão formada; edital previsto para 2027 https://blog.x.com.br/trt8\n"
       "(added) Concurso TJ-SP e MP-RS: o que se sabe https://blog.x.com.br/tjsp\n"
       "(added) Dicas de redação para provas discursivas\n"
       "(added) Concurso Prefeitura de Itu: edital publicado\n")


@pytest.fixture
def gran(db):
    return Fonte.objects.create(nome="Gran — blog", tipo=Fonte.Tipo.PISTA, esfera="federal",
                                url="https://blog.grancursosonline.com.br/feed/",
                                changedetection_uuid="aaaaaaaa-1111-4222-8333-444444444444")


def test_registrar_uma_pista_por_orgao_citado(gran):
    assert pistas.registrar(gran, RSS) == 4
    por_chave = {p.chave_orgao: p for p in Pista.objects.all()}
    assert set(por_chave) == {"TRT8", "TJSP", "MPRS", ""}
    assert por_chave["TRT8"].link == "https://blog.x.com.br/trt8"
    assert por_chave["TRT8"].orgao.sigla == "TRT8" and por_chave["TRT8"].status == "a_buscar"
    assert por_chave[""].status == "sem_orgao"                  # Prefeitura de Itu: fica só registrada
    assert "redação" not in " ".join(p.titulo for p in Pista.objects.all())
    assert pistas.registrar(gran, RSS) == 0                     # reentrega não duplica


def test_webhook_de_pista_nao_vira_descoberta(client, gran, settings):
    settings.LEXPUBLI_WEBHOOK_TOKEN = "segredo"
    corpo = {"title": "[LexPubli] Gran — blog",
             "message": "https://blog.grancursosonline.com.br/feed/\n"
                        "watch_uuid: aaaaaaaa-1111-4222-8333-444444444444\n---\n" + RSS}
    r = client.post("/webhooks/changedetection/", data=json.dumps(corpo),
                    content_type="application/json", HTTP_X_LEXPUBLI_TOKEN="segredo")
    assert r.status_code == 200 and r.json()["pistas"] == 4
    assert not Descoberta.objects.exists()


class CdFalso:
    def __init__(self):
        self.checados = []

    def checar_agora(self, uuid):
        self.checados.append(uuid)


def test_busca_oficial_checa_as_fontes_e_consulta_o_pncp(gran, exemplo):
    trt8_oficial = Fonte.objects.create(nome="TRT8 — Concursos", poder="judiciario", esfera="federal",
                                        url="https://www.trt8.jus.br/concursos", ativa=True,
                                        conferida_em="2026-10-13", changedetection_uuid="u-trt8")
    pistas.registrar(gran, RSS)
    trt8 = Orgao.objects.get(sigla="TRT8")
    trt8.cnpj = "02390435000115"
    trt8.save()
    consultas = []

    def pncp_falso(cnpj, hoje):
        consultas.append(cnpj)
        return pncp.por_orgao(cnpj, hoje=hoje, get=PncpFalso(contratos=[contrato()]), pausa=0)

    cd = CdFalso()
    r = pistas.processar(hoje=date(2026, 10, 13), cliente_cd=cd, pncp_por_orgao=pncp_falso)
    assert cd.checados == ["u-trt8"] and consultas == ["02390435000115"]
    p = Pista.objects.get(chave_orgao="TRT8")
    assert p.status == "confirmada" and p.sinal.tipo == "banca_contratada"
    assert Pista.objects.get(chave_orgao="TJSP").status == "aguardando"    # sem CNPJ, sem documento
    assert r["confirmadas"] == 1 and trt8_oficial.ativa


def test_pncp_acha_o_orgao_da_pista_pela_sigla_e_grava_o_cnpj(gran, exemplo):
    pistas.registrar(gran, RSS)
    pncp.coletar(hoje=date(2026, 10, 13), get=PncpFalso(contratos=[contrato()]), pausa=0)
    trt8 = Orgao.objects.get(sigla="TRT8")
    assert trt8.cnpj == "02390435000115" and Orgao.objects.filter(cnpj="02390435000115").count() == 1
    assert trt8.sinais.count() == 1
    # a pista aguardando é confirmada na reavaliação, sem nova consulta
    Pista.objects.filter(chave_orgao="TRT8").update(status="aguardando")
    pistas.processar(hoje=date(2026, 10, 13), cliente_cd=CdFalso(), pncp_por_orgao=lambda *a, **k: None)
    assert Pista.objects.get(chave_orgao="TRT8").status == "confirmada"


def test_pista_sem_documento_expira_em_30_dias(gran):
    pistas.registrar(gran, RSS)
    Pista.objects.exclude(chave_orgao="").update(status="aguardando",
                                                 detectada_em=timezone.now() - timedelta(days=31))
    r = pistas.processar(hoje=date(2026, 10, 13), cliente_cd=CdFalso(), pncp_por_orgao=lambda *a, **k: None)
    assert r["expiradas"] == 3 and Pista.objects.filter(status="expirada").count() == 3


def test_pncp_do_mesmo_orgao_no_maximo_uma_vez_por_semana(gran):
    pistas.registrar(gran, RSS)
    Orgao.objects.filter(sigla="TRT8").update(cnpj="02390435000115")
    outra = Pista.objects.get(chave_orgao="TRT8")
    outra.pk, outra.chave_dedup, outra.status, outra.buscada_em = None, "x", "aguardando", timezone.now()
    outra.save()
    consultas = []
    pistas.processar(hoje=date(2026, 10, 13), cliente_cd=None,
                     pncp_por_orgao=lambda cnpj, hoje: consultas.append(cnpj))
    assert consultas == []


def test_site_de_concursos_nao_conta_como_fonte_oficial(client, exemplo, gran):
    gran.ativa, gran.conferida_em = True, "2026-10-13"
    gran.save()
    assert "fontes oficiais acompanhadas" in client.get("/").content.decode()
    assert "<strong>0</strong><span>fontes oficiais" in client.get("/").content.decode()


def test_carregar_pistas(db):
    call_command("carregar_fontes", "P", stdout=StringIO())
    p = Fonte.objects.filter(tipo="pista")
    assert p.count() == 6 and p.filter(ativa=True).count() == 5


def test_pagina_de_iss_editada_no_lugar(gran):
    # linhas reais das páginas de ISS do Estratégia e do Gran (04/12/2026)
    diff = ("(changed) Concurso ISS Cascavel (PR)\n"
            "(into) Concurso ISS Cascavel (PR)\n"
            "(into) Concurso ISS BH (MG)\n"
            "(added) Aprovada em 3º lugar no concurso ISS São Leopoldo para o cargo de Fiscal Tributário\n"
            "(added) Aprovada no concurso ISS Divinópolis/MG: Fulana\n"
            "(added) Concurso ISS Niterói: projeto aprovado em 1ª votação\n")
    assert pistas.registrar(gran, diff) == 3
    assert set(Pista.objects.values_list("titulo", "orgao__municipio")) == {
        ("Concurso ISS Cascavel (PR)", "Cascavel"), ("Concurso ISS BH (MG)", "Belo Horizonte"),
        ("Concurso ISS Niterói: projeto aprovado em 1ª votação", "Niterói")}


def test_do_rss_so_o_titulo_vira_pista(gran):
    # linhas reais do gpu01 (11/2026): o corpo virava Prefeitura de São Paulo, de Reserva e de Rio Grande
    corpo_osasco = ("Camila Leite Tue, 24 Nov 2026 12:45:00 +0000 Fiscal - Municipal (ISS)  O edital do Concurso "
                    "Prefeitura de Osasco, município localizado no estado de São Paulo, foi publicado")
    diff = ("(into) Concurso ISS Osasco: saiu edital com iniciais de R$ 8,8 mil!\n"
            f"(into)   {corpo_osasco}\n"
            "(added) Camila Leite Fri, 20 Nov 2026 02:59:00 +0000 Fiscal - Municipal (ISS)  O edital do Concurso ISS "
            "Nova Pádua oferta oportunidades em cadastro de reserva para o cargo de Auditor Tributário\n"
            "(added) Cadernos de Reta Final do Concurso ISS Nova Pádua\n"
            "(added) Concurso ISS Guarulhos entra em sua reta final; confira!\n"
            "(added) CNU 3 pode ser organizado antes da autorização! Entenda\n")
    assert pistas.registrar(gran, diff) == 3
    assert set(Pista.objects.values_list("orgao__nome", flat=True)) == {
        "Prefeitura de Osasco", "Prefeitura de Guarulhos", orgaos.nome_e_esfera("MGI")[0]}
    # o corpo guardado antes do filtro não ganha segunda chance
    Pista.objects.create(fonte=gran, titulo=corpo_osasco, chave_dedup="c", status="sem_orgao")
    assert pistas.reavaliar_sem_orgao() == 0


# manchetes reais (Estratégia e Gran, 23/11/2026) que ficaram SEM órgão no gpu01
RECEITA = ("(added) Concurso Receita Federal: FGV é a banca; 146 vagas!\n"
           "(added) Fiscal - Federal (RFB e AFT) Concurso Analista RFB: edital iminente\n"
           "(added) Controladorias/Gestão (CGU, STN) Concurso Tesouro: o que se sabe\n")


@pytest.mark.parametrize("texto,esperado", [
    ("Concurso Receita Federal: FGV é a banca; 146 vagas!", ["RFB"]),
    ("Fiscal - Federal (RFB e AFT) Concurso Analista RFB", ["RFB", "MTE"]),
    ("Concurso PF e PRF: autorização publicada", ["PF", "PRF"]),
    ("Concurso Polícia Rodoviária Federal", ["PRF"]),
    ("Concurso Bacen: banca definida", ["BACEN"]),
    ("CNU 2026: o que se sabe", ["MGI"]),
    ("Concurso CPNU 2", ["MGI"]),
    ("Concurso SEFAZ AL: Receita Estadual", []),
    ("Concurso Prefeitura de Itu", []),
])
def test_resolvedor_conhece_o_executivo_federal(texto, esperado):
    from concursos.orgaos import chaves
    assert chaves(texto) == esperado


def test_pista_da_receita_tem_orgao_e_consulta_o_pncp_pelo_ministerio(gran):
    from concursos.orgaos import FAZENDA
    pistas.registrar(gran, RECEITA)
    rfb = Orgao.objects.get(sigla="RFB")
    assert rfb.nome == "Receita Federal do Brasil" and rfb.esfera == "federal" and not rfb.cnpj
    assert Pista.objects.filter(chave_orgao="STN").exists() and not Pista.objects.filter(chave_orgao="")
    consultas = []
    pistas.processar(hoje=date(2026, 11, 25), cliente_cd=None,
                     pncp_por_orgao=lambda cnpj, hoje: consultas.append(cnpj) or pncp.Relatorio())
    assert consultas.count(FAZENDA) == 1           # RFB e STN compram pela Fazenda: um pedido só


def test_pista_sem_orgao_recente_ganha_segunda_chance(gran):
    titulo = "Concurso Receita Federal: FGV é a banca; 146 vagas!"
    velha = Pista.objects.create(fonte=gran, titulo="Concurso RFB: o último edital", chave_dedup="v",
                                 status="sem_orgao", detectada_em=timezone.now() - timedelta(days=40))
    recente = Pista.objects.create(fonte=gran, titulo=titulo, chave_dedup="r", status="sem_orgao",
                                   detectada_em=timezone.now() - timedelta(days=2))
    dupla = Pista.objects.create(fonte=gran, titulo="Concurso PF e PRF: autorização", chave_dedup="d",
                                 status="sem_orgao")
    r = pistas.processar(hoje=date(2026, 11, 25), cliente_cd=None,
                         pncp_por_orgao=lambda *a, **k: pncp.Relatorio())
    assert r["reavaliadas"] == 3
    recente.refresh_from_db()
    assert recente.chave_orgao == "RFB" and recente.orgao.sigla == "RFB" and recente.status == "aguardando"
    velha.refresh_from_db()
    assert velha.status == "sem_orgao"                       # fora do prazo de busca
    assert set(Pista.objects.filter(titulo__startswith="Concurso PF").values_list("chave_orgao", flat=True)) \
        == {"PF", "PRF"}
    dupla.refresh_from_db()
    assert dupla.chave_orgao == "PF"
    # a mensagem repetida do RSS não duplica a pista reavaliada
    assert pistas.registrar(gran, f"(added) {titulo}\n") == 0


def test_queda_do_pncp_nao_perde_a_busca(gran):
    pistas.registrar(gran, RSS)
    Orgao.objects.filter(sigla="TRT8").update(cnpj="02390435000115")
    trt8 = Pista.objects.filter(chave_orgao="TRT8")
    caiu = lambda *a, **k: pncp.Relatorio(erro="tempo esgotado")
    assert pistas.processar(cliente_cd=CdFalso(), pncp_por_orgao=caiu)["adiadas"] == 1
    assert trt8.get().status == "a_buscar" and trt8.get().buscada_em is None
    consultas = []
    pistas.processar(cliente_cd=CdFalso(),
                     pncp_por_orgao=lambda cnpj, hoje: consultas.append(cnpj) or pncp.Relatorio())
    assert consultas == ["02390435000115"] and trt8.get().status == "aguardando"
    # com mais de 30 dias, desiste em vez de tentar para sempre
    trt8.update(status="a_buscar", buscada_em=None, detectada_em=timezone.now() - timedelta(days=31))
    pistas.processar(cliente_cd=CdFalso(), pncp_por_orgao=caiu)
    assert trt8.get().status == "expirada"
