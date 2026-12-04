"""SPEC-0003 — visual do portal e radar vivo. Um teste por critério de aceite.

O critério 7 (nada transborda em 360px) precisa de navegador e não roda
aqui: confere-se com o Chrome em 360px de largura, scrollWidth == 360.
"""
import datetime as dt
import re
from pathlib import Path

import pytest
from django.utils import timezone

CSS = (Path(__file__).resolve().parent.parent / "concursos/static/concursos/site.css").read_text()


def _publicar(indice, slug, titulo, dias_atras, sigla=""):
    from decimal import Decimal

    from concursos.models import Cargo, ConcursoPage, Orgao

    orgao, _ = Orgao.objects.get_or_create(slug=slug.replace("-", "_"),
                                           defaults={"nome": titulo, "sigla": sigla, "esfera": "estadual"})
    c = ConcursoPage(title=titulo, slug=slug, orgao=orgao, ano=2027, status="previsto",
                     fonte_url="https://www.ac.gov.br/concurso")
    c.cargos.add(Cargo(nome="Analista", vagas=10, salario=Decimal("9000")))
    indice.add_child(instance=c)
    c.save_revision().publish()
    ConcursoPage.objects.filter(pk=c.pk).update(
        first_published_at=timezone.now() - dt.timedelta(days=dias_atras))
    return c


def _pontos(html):
    radar = re.search(r'<figure class="radar-vivo">(.*?)</figure>', html, re.S).group(1)
    return re.findall(r'<a class="ponto[^"]*" href="([^"]+)"', radar)


# 1 ------------------------------------------------------------------------
def test_nenhuma_requisicao_a_terceiros(client, exemplo, settings):
    settings.LEXPUBLI_LEXLEARN_URL = "https://app.lexlearn.exemplo"
    for url in ("/", "/sefaz-al-2026/"):
        r = client.get(url)
        html = r.content.decode()
        # o que o navegador busca sozinho: link, script, img, source, iframe
        recursos = re.findall(r'<(?:link|script|img|source|iframe)\b[^>]*\b(?:href|src)="([^"]+)"', html)
        # o canonical aponta para o próprio portal e não é baixado
        externos = [u for u in recursos if re.match(r"(https?:)?//", u) and "//testserver/" not in u]
        assert recursos and not externos, (url, externos)
        assert "http" not in r["Content-Security-Policy"]
    assert not re.search(r"@import|url\(\s*[\"']?(https?:)?//", CSS)


def test_fontes_estao_no_repositorio():
    base = Path(__file__).resolve().parent.parent / "concursos/static/concursos"
    for arquivo in re.findall(r'url\("(fontes/[^"]+)"\)', CSS):
        assert (base / arquivo).stat().st_size > 10_000, arquivo
    assert (base / "fontes/OFL-Fraunces.txt").exists() and (base / "fontes/OFL-Inter.txt").exists()


# 2 ------------------------------------------------------------------------
def test_radar_mostra_um_ponto_por_concurso_publicado(client, exemplo):
    from concursos.models import ConcursosIndexPage

    indice = ConcursosIndexPage.objects.get()
    _publicar(indice, "acre-2027", "Estado do Acre 2027", 3, sigla="AC")
    _publicar(indice, "seap-2027", "Seap 2027", 40)
    pontos = _pontos(client.get("/").content.decode())
    assert len(pontos) == 3
    assert {"/sefaz-al-2026/", "/acre-2027/", "/seap-2027/"} == set(pontos)


def test_ponto_fica_no_estado_do_orgao_e_o_mais_recente_ganha_rotulo(exemplo):
    from concursos.models import ConcursoPage, ConcursosIndexPage, Orgao
    from concursos.radar_vivo import NACIONAL, _mapa, pontos

    indice = ConcursosIndexPage.objects.get()
    ConcursoPage.objects.update(first_published_at=timezone.now() - dt.timedelta(days=30))
    acre = _publicar(indice, "acre-2027", "Estado do Acre 2027", 2, sigla="AC")
    Orgao.objects.filter(pk=acre.orgao_id).update(uf="AC")
    bacen = _publicar(indice, "bacen-2027", "Banco Central 2027", 60)
    Orgao.objects.filter(pk=bacen.orgao_id).update(esfera="federal", uf="DF")
    todos = pontos(ConcursoPage.objects.live().select_related("orgao"))
    ps = {p.concurso.slug: p for p in todos}
    assert (ps["acre-2027"].x, ps["acre-2027"].y) == (_mapa()["AC"]["x"], _mapa()["AC"]["y"])
    assert (ps["bacen-2027"].x, ps["bacen-2027"].y) == NACIONAL      # federal no DF é nacional
    assert ps["acre-2027"].recente and not ps["bacen-2027"].recente
    assert todos[0].concurso.slug == "acre-2027" and todos[0].texto_rotulo == "AC 2027"


def test_varios_no_mesmo_estado_nao_ficam_um_em_cima_do_outro(exemplo):
    from concursos.models import ConcursoPage, ConcursosIndexPage, Orgao
    from concursos.radar_vivo import pontos

    indice = ConcursosIndexPage.objects.get()
    for i in range(6):
        c = _publicar(indice, f"pr-{i}", f"Órgão {i} do Paraná", i)
        Orgao.objects.filter(pk=c.orgao_id).update(uf="PR")
    ps = [p for p in pontos(ConcursoPage.objects.live().select_related("orgao"))
          if p.concurso.slug.startswith("pr-")]
    distancias = [((a.x - b.x) ** 2 + (a.y - b.y) ** 2) ** .5 for i, a in enumerate(ps) for b in ps[i + 1:]]
    assert len(ps) == 6 and min(distancias) >= 3.4     # o núcleo tem raio 2,4: não se sobrepõem


def test_lugar_do_orgao():
    from concursos.models import Orgao

    def lugar(esfera, uf, nome="Órgão"):
        return Orgao(nome=nome, esfera=esfera, uf=uf).lugar
    assert lugar("estadual", "PE") == "PE"
    assert lugar("federal", "MS", "Conselho Regional de Medicina Veterinária do MS") == "MS"
    assert lugar("federal", "DF", "Banco Central do Brasil") == "BR"
    assert lugar("federal", "DF", "Conselho Regional de Medicina do Distrito Federal") == "DF"
    assert lugar("federal", "") == "BR"


def test_clicar_no_estado_filtra_a_lista_e_agrupa_por_estado(client, exemplo):
    from concursos.models import ConcursosIndexPage, Orgao

    indice = ConcursosIndexPage.objects.get()
    c = _publicar(indice, "seap-2027", "Seap 2027", 4)
    Orgao.objects.filter(pk=c.orgao_id).update(uf="PR")
    html = client.get("/").content.decode()
    assert 'href="?uf=PR#concursos"' in html and 'href="?uf=AL#concursos"' in html
    assert '<h3 class="lugar">Alagoas</h3>' in html and '<h3 class="lugar">Paraná</h3>' in html
    filtrado = client.get("/?uf=pr").content.decode()
    lista = filtrado[filtrado.index('id="concursos"'):]
    assert "Seap 2027" in lista and "Sefaz-AL" not in lista
    assert "Mostrando os concursos de <strong>Paraná</strong>" in filtrado
    assert "Sefaz-AL" in client.get("/?uf=XX").content.decode()        # UF sem concurso: lista inteira


def test_filtro_por_carreira_combina_com_o_estado(client, exemplo):
    from concursos.models import ConcursoPage, ConcursosIndexPage, Orgao

    indice = ConcursosIndexPage.objects.get()
    c = _publicar(indice, "seap-2027", "Seap 2027", 4)               # o exemplo (Sefaz-AL) é fiscal
    Orgao.objects.filter(pk=c.orgao_id).update(uf="PR")
    ConcursoPage.objects.filter(pk=c.pk).update(carreira="policial")
    lista = lambda url: (h := client.get(url).content.decode())[h.index('id="concursos"'):]
    tudo = lista("/")
    assert 'href="?carreira=fiscal#concursos">Fiscal · 1</a>' in tudo and "Policial · 1" in tudo
    fiscal = client.get("/?carreira=fiscal").content.decode()
    assert "Mostrando os concursos na área <strong>Fiscal</strong>" in fiscal
    assert "Sefaz-AL" in lista("/?carreira=fiscal") and "Seap 2027" not in lista("/?carreira=fiscal")
    assert "?carreira=fiscal&amp;uf=AL#concursos" in fiscal and "uf=PR" not in fiscal     # o mapa acompanha
    junto = lista("/?carreira=policial&uf=PR")
    assert "Seap 2027" in junto and "de <strong>Paraná</strong>, na área <strong>Policial</strong>" in junto
    assert "Sefaz-AL" in lista("/?carreira=xx") and "Seap 2027" in lista("/?carreira=xx")


@pytest.mark.parametrize("nome,esfera,carreira,objeto,esperado", [
    ("Prefeitura de Cascavel", "municipal", "", "concurso público para provimento de cargos", {"prefeituras"}),
    ("Prefeitura de Cascavel", "municipal", "", "Concurso ISS Cascavel (PR)", {"fiscal", "iss", "prefeituras"}),
    ("Prefeitura de Natal", "municipal", "", "concurso para procurador do município", {"juridica", "prefeituras"}),
    ("Prefeitura de Serra", "municipal", "", "concurso para auditor de controle interno", {"controle", "prefeituras"}),
    ("Receita Federal do Brasil", "federal", "", "", {"fiscal"}),
    ("Procuradoria-Geral da Fazenda Nacional", "federal", "", "", {"juridica"}),
    ("Tribunal de Contas da União", "federal", "", "", {"controle"}),
    ("Tribunal Regional do Trabalho da 8ª Região", "federal", "", "", {"tribunais"}),
    ("Secretaria de Administração", "estadual", "", "concurso para auditor fiscal", {"fiscal"}),
    ("Instituto Federal de Sergipe", "federal", "", "", {"educacao", "institutos-federais"}),
    ("Universidade Tecnológica Federal do Paraná", "federal", "", "", {"educacao", "institutos-federais"}),
    ("Fundação Universidade de Brasília", "federal", "", "", {"educacao", "universidades-federais"}),
    ("Universidade Estadual de Londrina", "estadual", "", "", {"educacao"}),
    ("Universidade Federal da Bahia", "federal", "administrativa", "", {"administrativa", "universidades-federais"}),
    ("Prefeitura de Caruaru", "municipal", "saude", "auditor fiscal", {"saude", "prefeituras"}),          # o curador manda
    ("Conselho Regional de Educação Física", "federal", "", "provimento de cargos", {"conselhos"}),
    ("São Paulo Secretaria da Segurança Pública", "estadual", "", "", {"policial"}),
    ("Departamento Estadual de Trânsito", "estadual", "", "", {"administrativa"}),
])
def test_area_deduzida_do_orgao_e_dos_documentos(nome, esfera, carreira, objeto, esperado):
    from concursos.trilhas import areas

    assert areas(nome, esfera, carreira, objeto) == esperado


def test_chamada_do_radar_sem_carreira_entra_no_filtro(client, exemplo):
    from datetime import date

    from concursos import radar
    from concursos.models import ConcursoPage, Orgao, Sinal

    from concursos.models import Pista
    for nome, esfera in (("Prefeitura de Cascavel", "municipal"), ("Instituto Federal de Sergipe", "federal")):
        o = Orgao.objects.create(nome=nome, esfera=esfera, uf="PR")
        Sinal.objects.create(orgao=o, tipo="banca_contratada", data_documento=date(2026, 11, 20), resumo="Concurso público",
                             documento_url=f"https://pncp.gov.br/app/contratos/{o.pk}")
        assert ConcursoPage.objects.get(pk=radar.aplicar(o).pk).carreira == ""       # só exibição (ADR-0004)
        if esfera == "municipal":
            Pista.objects.create(titulo="Concurso ISS Cascavel (PR)", chave_orgao="MUN4104808", orgao=o, chave_dedup="c")
    fiscal = client.get("/?carreira=fiscal").content.decode()
    lista = fiscal[fiscal.index('id="concursos"'):]
    assert "Cascavel" in lista and "Sefaz-AL" in lista and "Instituto Federal de Sergipe" not in lista
    assert "Institutos Federais · 1" in lista
    ifs = client.get("/?carreira=institutos-federais").content.decode()
    assert "Instituto Federal de Sergipe" in ifs[ifs.index('id="concursos"'):]


def test_botao_iss_mostra_publicados_e_prefeituras_em_observacao(client, exemplo):
    from concursos.models import ConcursosIndexPage, ConcursoPage, Orgao, Pista
    from concursos.orgaos import orgao_da_chave

    assert "Municipais (ISS)" not in client.get("/").content.decode()
    for chave, titulo, status in [("MUN4104808", "Concurso ISS Cascavel (PR)", "aguardando"),
                                  ("MUN2408102", "Concurso procurador do município de Natal", "aguardando"),
                                  ("MUN4314407", "Concurso ISS Pelotas (RS)", "expirada"),
                                  ("MUN2604106", "Concurso ISS Caruaru", "aguardando")]:
        Pista.objects.create(titulo=titulo, chave_orgao=chave, orgao=orgao_da_chave(chave, criar=True),
                             status=status, chave_dedup=chave)
    c = _publicar(ConcursosIndexPage.objects.get(), "caruaru", "Concurso de Caruaru", 4)
    ConcursoPage.objects.filter(pk=c.pk).update(orgao=Orgao.objects.get(municipio="Caruaru"))
    home = client.get("/").content.decode()
    assert "Municipais (ISS) · 2" in home and "ISS em observação" not in home
    iss = client.get("/?carreira=iss").content.decode()
    assert '<a href="/caruaru/">ISS Caruaru (PE)</a>' in iss and "<li>ISS Cascavel (PR)</li>" in iss
    assert "ISS Natal" not in iss and "ISS Pelotas" not in iss and "<li>ISS Caruaru" not in iss


def test_painel_lista_concurso_sem_carreira(client, exemplo, django_user_model):
    from django.conf import settings

    from concursos.models import ConcursoPage

    client.force_login(django_user_model.objects.create_superuser("adm", "a@x.br", "s"))
    admin = f"/{settings.LEXPUBLI_ADMIN_PATH}"
    assert "Concursos sem carreira" not in client.get(admin).content.decode()
    ConcursoPage.objects.update(carreira="")
    assert "Concursos sem carreira (1)" in client.get(admin).content.decode()


def test_estados_por_regiao_nacional_primeiro():
    from types import SimpleNamespace as N

    from concursos.models import _por_lugar

    def c(uf):
        return N(orgao=N(lugar=uf))
    assert [lugar for lugar, _ in _por_lugar([c("RS"), c("PE"), c("BR"), c("AM"), c("SP")])] == \
        ["Nacional", "Amazonas", "Pernambuco", "São Paulo", "Rio Grande do Sul"]


def test_concurso_antigo_sai_do_radar_mas_fica_na_lista(client, exemplo):
    from concursos.models import ConcursoPage

    ConcursoPage.objects.update(first_published_at=timezone.now() - dt.timedelta(days=200))
    html = client.get("/").content.decode()
    assert _pontos(html) == []
    assert "sefaz-al-2026" in html


# 3 ------------------------------------------------------------------------
@pytest.mark.django_db
def test_sem_concursos_a_home_renderiza_e_o_radar_gira_vazio(client):
    from django.core.management import call_command

    from concursos.models import ConcursoPage

    call_command("carregar_exemplo", stdout=open("/dev/null", "w"))
    for c in ConcursoPage.objects.all():
        c.unpublish()
    r = client.get("/")
    html = r.content.decode()
    assert r.status_code == 200
    assert _pontos(html) == []
    assert "Nenhum concurso novo" in html and "Nenhum concurso publicado ainda." in html


# 4 ------------------------------------------------------------------------
def test_movimento_reduzido_desliga_toda_animacao():
    bloco = CSS[CSS.rindex("@media (prefers-reduced-motion: reduce)"):]
    assert re.search(r"\*,\s*\*::before,\s*\*::after\s*\{\s*animation:\s*none !important", bloco)
    assert re.search(r"\.varredor\s*\{\s*display:\s*none", bloco)
    # parado, o ponto fica no estado de base, que é visível
    assert not re.search(r"\.(nucleo|halo)[^{]*\{[^}]*opacity:\s*0[;\s}]", CSS)


# 5 ------------------------------------------------------------------------
def _tokens(bloco):
    return dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})", bloco))


def _contraste(a, b):
    def lum(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [x / 12.92 if x <= 0.03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
        return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
    claro, escuro = sorted([lum(a), lum(b)], reverse=True)
    return (claro + .05) / (escuro + .05)


@pytest.mark.parametrize("tema", ["claro", "escuro"])
def test_texto_corrido_atinge_aa(tema):
    inicio_escuro = CSS.index("@media (prefers-color-scheme: dark)")
    t = _tokens(CSS[CSS.index(":root {"):inicio_escuro])
    if tema == "escuro":
        t |= _tokens(CSS[inicio_escuro:CSS.index("* { box-sizing")])
    for texto in ("tinta", "suave", "sereno", "ambar-txt", "verde"):
        for fundo in ("superficie", "cartao"):
            assert _contraste(t[texto], t[fundo]) >= 4.5, (tema, texto, fundo)


# 6 ------------------------------------------------------------------------
def test_navegacao_por_teclado(client, exemplo, settings):
    settings.LEXPUBLI_LEXLEARN_URL = "https://app.lexlearn.exemplo"
    html = client.get("/").content.decode()
    assert '<a class="pular" href="#conteudo">' in html and 'id="conteudo"' in html
    nav = re.search(r'<nav class="navegacao"[^>]*>(.*?)</nav>', html, re.S).group(1)
    assert 'href="/"' in nav and 'href="https://app.lexlearn.exemplo"' in nav
    assert _pontos(html)                                   # pontos do radar são links: recebem foco
    assert ":focus-visible" in CSS and ".ponto:focus-visible" in CSS
    assert "tabindex=\"-1\"" not in html


def test_cabecalho_em_todas_as_paginas(client, exemplo, settings):
    settings.LEXPUBLI_LEXLEARN_URL = "https://app.lexlearn.exemplo"
    html = client.get("/sefaz-al-2026/").content.decode()
    assert '<nav class="navegacao"' in html and "Conhecer o LexLearn" in html
    assert 'rel="noopener"' in html


def test_sem_url_do_lexlearn_o_cabecalho_nao_tem_link_morto(client, exemplo, settings):
    settings.LEXPUBLI_LEXLEARN_URL = ""
    nav = re.search(r'<nav class="navegacao"[^>]*>(.*?)</nav>', client.get("/").content.decode(), re.S)
    assert "LexLearn" not in nav.group(1)


# D6 -----------------------------------------------------------------------
def test_legenda_do_radar_conta_o_que_esta_no_banco(client, exemplo):
    html = client.get("/").content.decode()
    assert re.search(r"<strong>1</strong> concurso publicado\s+nos últimos 90 dias", html)


def test_lugar_com_varios_concursos_vira_faixa_e_os_pequenos_ficam_juntos():
    from types import SimpleNamespace as N

    from concursos.models import CARDS_POR_FAIXA, _em_faixas, _por_lugar

    def c(uf):
        return N(orgao=N(lugar=uf))
    lista = [c("BR")] * 8 + [c("SP")] * 3 + [c("AC"), c("AP")]
    largos, pequenos = _em_faixas(_por_lugar(lista))
    assert [(b["nome"], b["total"], len(b["visiveis"]), b["mais"]) for b in largos] == \
        [("Nacional", 8, CARDS_POR_FAIXA, True), ("São Paulo", 3, 3, False)]
    assert [b["nome"] for b in pequenos] == ["Acre", "Amapá"]
    # com o estado escolhido, a lista vem inteira
    largos, _ = _em_faixas(_por_lugar(lista), None)
    assert len(largos[0]["visiveis"]) == 8 and not largos[0]["mais"]


def test_faixa_cheia_leva_a_lista_completa_do_lugar(client, exemplo):
    from concursos.models import ConcursoPage, ConcursosIndexPage, Orgao

    indice = ConcursosIndexPage.objects.first()
    al = exemplo["concurso"].orgao
    for i in range(7):
        indice.add_child(instance=ConcursoPage(title=f"Alagoas extra {i}", orgao=al, ano=2030 + i,
                                               status="previsto", fonte_url=exemplo["concurso"].fonte_url))
    html = client.get("/").content.decode()
    assert 'class="bloco-lugar bloco-largo"' in html
    assert 'href="?uf=AL#concursos">Ver os 7 concursos de Alagoas →' in html
    filtrado = client.get("/?uf=AL").content.decode()
    assert "Alagoas extra 6" in filtrado and "Ver os 7" not in filtrado
