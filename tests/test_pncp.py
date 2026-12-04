"""Coletor do PNCP (ADR-0008 §4), com respostas no formato real da API."""
from datetime import date

import pytest

from concursos import pncp
from concursos.models import ConcursoPage, Orgao, Sinal

OBJ = ("Contratação de instituição especializada para o planejamento, a organização e a execução de "
       "concurso público para provimento de cargos de Analista e Técnico Judiciário")


def contrato(cnpj="02390435000115", razao="TRIBUNAL REGIONAL DO TRABALHO DA 8A REGIAO", esfera="F",
             objeto=OBJ, seq=7, assinatura="2026-10-12"):
    return {"orgaoEntidade": {"cnpj": cnpj, "razaoSocial": razao, "esferaId": esfera, "poderId": "J"},
            "unidadeOrgao": {"ufSigla": "PA"}, "objetoContrato": objeto, "anoContrato": 2026,
            "sequencialContrato": seq, "dataAssinatura": assinatura,
            "dataPublicacaoPncp": "2026-10-12T10:00:00", "nomeRazaoSocialFornecedor": "CEBRASPE",
            "numeroControlePNCP": f"{cnpj}-2-{seq:06d}/2026", "numeroControlePncpCompra": f"{cnpj}-1-000021/2026"}


def contratacao(cnpj="02390435000115", objeto=OBJ, esfera="F", seq=21):
    return {"orgaoEntidade": {"cnpj": cnpj, "razaoSocial": "TRIBUNAL REGIONAL DO TRABALHO DA 8A REGIAO",
                              "esferaId": esfera, "poderId": "J"},
            "unidadeOrgao": {"ufSigla": "PA"}, "objetoCompra": objeto, "anoCompra": 2026,
            "sequencialCompra": seq, "dataPublicacaoPncp": "2026-10-12T09:00:00",
            "numeroControlePNCP": f"{cnpj}-1-{seq:06d}/2026"}


class PncpFalso:
    def __init__(self, contratos=(), contratacoes=(), recusar_em=None):
        self.contratos, self.contratacoes, self.recusar_em = list(contratos), list(contratacoes), recusar_em
        self.chamadas = []

    def __call__(self, caminho, params):
        self.chamadas.append((caminho, dict(params)))
        if self.recusar_em and len(self.chamadas) >= self.recusar_em:
            raise pncp.ErroPncp("conexão fechada")
        if caminho == "/contratos":
            return {"data": self.contratos, "totalPaginas": 1}
        dados = self.contratacoes if params["codigoModalidadeContratacao"] == 8 else []
        return {"data": dados, "totalPaginas": 1}


@pytest.mark.parametrize("objeto,sim", [
    (OBJ, True),
    ("CONTRATAÇÃO DE EMPRESA PARA ORGANIZAÇÃO DE CONCURSO PÚBLICO DESTINADO AO PROVIMENTO DE CARGOS", True),
    ("Concurso público nacional de projetos de arquitetura para a nova sede", False),
    ("Aquisição de gêneros alimentícios", False),
    ("Premiação do concurso público de fotografia", False),
    # despesas em volta de um concurso, que viraram página (04/12/2026)
    ("Contratação de passagens aéreas para professores convidados para compor Comissão Julgadora de concurso público "
     "para provimento de cargo de professor", False),
    ("Pagamento de honorários ao colaborador eventual para participar da banca de concurso público", False),
    ("A prestação, pelo banco à contratante, de serviços bancários destinados à arrecadação das inscrições do "
     "concurso público", False),
    ("Contratação de clínica de psicologia para realizar exames do concurso público, banca", False),
    ("Organização de concurso público para provimento de cargos, com arrecadação da taxa de inscrição", True),
])
def test_objeto_de_concurso_publico(objeto, sim):
    assert pncp.e_concurso_publico(objeto) is sim


def test_universidade_que_realiza_concurso_de_prefeitura_nao_e_o_orgao():
    objeto = "CONTRATAÇÃO UFG/FUNAPE - Realização de concurso público para a Prefeitura Municipal de Ipameri"
    assert pncp.de_terceiro("UNIVERSIDADE FEDERAL DE GOIAS", objeto)
    assert not pncp.de_terceiro("MUNICIPIO DE IPAMERI", objeto)
    assert not pncp.de_terceiro("UNIVERSIDADE FEDERAL DE GOIAS", "Realização de concurso público para técnicos")


def test_contrato_e_contratacao_viram_sinais_e_publicam_a_chamada(db, exemplo):
    falso = PncpFalso(contratos=[contrato()], contratacoes=[contratacao()])
    rel = pncp.coletar(dias=1, hoje=date(2026, 10, 13), get=falso, pausa=0)
    orgao = Orgao.objects.get(cnpj="02390435000115")
    assert orgao.nome == "Tribunal Regional do Trabalho da 8ª Região" and orgao.esfera == "federal"
    tipos = set(orgao.sinais.values_list("tipo", flat=True))
    assert tipos == {"banca_contratada", "licitacao_banca"}
    s7 = orgao.sinais.get(tipo="banca_contratada")
    assert s7.documento_url == "https://pncp.gov.br/app/contratos/02390435000115/2026/7"
    assert "Contratada: CEBRASPE." in s7.resumo and s7.origem == "pncp" and not s7.revisado
    s7.full_clean()                                        # o PNCP é domínio oficial
    chamada = ConcursoPage.objects.get(orgao=orgao)
    assert chamada.live and rel.chamadas == [chamada.title]
    # consultou o dia de ontem nas três consultas
    assert {c[0] for c in falso.chamadas} == {"/contratos", "/contratacoes/publicacao"}
    assert all(c[1]["dataInicial"] == "20261012" for c in falso.chamadas)


def test_rodar_de_novo_nao_duplica(db, exemplo):
    falso = PncpFalso(contratos=[contrato()])
    pncp.coletar(hoje=date(2026, 10, 13), get=falso, pausa=0)
    rel = pncp.coletar(hoje=date(2026, 10, 13), get=falso, pausa=0)
    assert rel.ja_vistos == 1 and not rel.sinais and Sinal.objects.count() == 1


def test_municipal_e_objeto_estranho_ficam_fora(db, exemplo):
    falso = PncpFalso(contratos=[contrato(esfera="M", cnpj="1"),
                                 contrato(objeto="Aquisição de gêneros alimentícios", seq=8)])
    rel = pncp.coletar(hoje=date(2026, 10, 13), get=falso, pausa=0)
    assert rel.municipais == 1 and rel.lidos == 2 and not Sinal.objects.exists()


def test_orgao_ja_cadastrado_e_reusado_pelo_cnpj(db, exemplo):
    trt8 = Orgao.objects.create(nome="TRT da 8ª Região", sigla="TRT-8", esfera="federal",
                                cnpj="02390435000115")
    pncp.coletar(hoje=date(2026, 10, 13), get=PncpFalso(contratos=[contrato()]), pausa=0)
    assert Orgao.objects.filter(cnpj="02390435000115").count() == 1
    assert trt8.sinais.count() == 1


def test_recusa_do_pncp_para_a_rodada_e_guarda_o_que_ja_leu(db, exemplo):
    falso = PncpFalso(contratos=[contrato()], recusar_em=2)
    rel = pncp.coletar(hoje=date(2026, 10, 13), get=falso, pausa=0)
    assert "conexão fechada" in rel.erro and len(rel.sinais) == 1
    assert rel.chamadas                                    # o que já leu é publicado


def test_paginacao_segue_ate_a_ultima_pagina():
    paginas = []

    def get(caminho, params):
        paginas.append((caminho, params["pagina"]))
        return {"data": [], "totalPaginas": 3 if caminho == "/contratos" else 1}

    list(pncp.publicacoes(date(2026, 10, 12), get=get, pausa=0))
    assert [p for c, p in paginas if c == "/contratos"] == [1, 2, 3]


# --- conexão derrubada: repetir antes de desistir -----------------------------
# Em 12 e 13/11 o cron parou no primeiro pedido com "Connection reset by peer",
# e a mesma consulta passou minutos depois, à mão. Uma queda isolada não pode
# custar a noite inteira de coleta.

class _Resposta:
    status = 200

    def __init__(self, corpo):
        self.corpo = corpo

    def read(self):
        return self.corpo

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _abrir_que_falha(vezes, erro=None):
    chamadas = []

    def abrir(req, timeout):
        chamadas.append(req.full_url)
        if len(chamadas) <= vezes:
            raise erro or ConnectionResetError(104, "Connection reset by peer")
        return _Resposta(b'{"data": [1], "totalPaginas": 1}')
    return abrir, chamadas


def test_conexao_derrubada_e_repetida_com_espera():
    from concursos.pncp import http_get

    abrir, chamadas = _abrir_que_falha(2)
    esperas = []
    assert http_get("/contratos", {"pagina": 1}, abrir=abrir, dormir=esperas.append) == {
        "data": [1], "totalPaginas": 1}
    assert len(chamadas) == 3 and esperas == [15, 60]


def test_falha_que_persiste_vira_erro_com_o_numero_da_tentativa():
    from concursos.pncp import ErroPncp, http_get

    abrir, chamadas = _abrir_que_falha(99)
    with pytest.raises(ErroPncp, match="tentativa 3"):
        http_get("/contratos", {"pagina": 1}, abrir=abrir, dormir=lambda s: None)
    assert len(chamadas) == 3


def test_recusa_4xx_nao_e_repetida_mas_429_e():
    import urllib.error

    from concursos.pncp import ErroPncp, http_get

    def http(code):
        return urllib.error.HTTPError("u", code, "x", {}, None)

    abrir, chamadas = _abrir_que_falha(99, http(400))
    with pytest.raises(ErroPncp, match="tentativa 1"):
        http_get("/contratos", {}, abrir=abrir, dormir=lambda s: None)
    assert len(chamadas) == 1

    abrir, chamadas = _abrir_que_falha(1, http(429))
    assert http_get("/contratos", {}, abrir=abrir, dormir=lambda s: None)["data"] == [1]
    assert len(chamadas) == 2


def test_contrato_e_compra_do_mesmo_processo_guardam_o_mesmo_numero(db, exemplo):
    """ADR-0013 D1: o contrato aponta para a compra de origem; os dois sinais
    ficam com o número de controle da compra."""
    falso = PncpFalso(contratos=[contrato()], contratacoes=[contratacao(seq=21)])
    pncp.coletar(dias=1, hoje=date(2026, 10, 13), get=falso, pausa=0)
    processos = set(Sinal.objects.values_list("processo_pncp", flat=True))
    assert processos == {"02390435000115-1-000021/2026"}


def test_caderno_antigo_sem_processo_ainda_carrega(db, exemplo, settings):
    """Os cadernos de antes da ADR-0013 não têm o campo: o sinal fica sem
    processo, e identifica só o órgão (D1)."""
    pasta = pncp.caderno_dir()
    pasta.mkdir(parents=True)
    a = pncp._contrato(contrato())
    linha = {k: v for k, v in pncp.asdict(a).items() if k != "processo"} | {"data": a.data.isoformat()}
    (pasta / "2026-10-12.jsonl").write_text(pncp.json.dumps(linha) + "\n", encoding="utf-8")
    pncp.coletar(dias=1, hoje=date(2026, 10, 13), get=PncpFalso(), pausa=0)
    assert Sinal.objects.get().processo_pncp == ""


def test_sinal_antigo_ganha_o_processo_quando_relido(db, exemplo):
    falso = PncpFalso(contratos=[contrato()])
    pncp.coletar(hoje=date(2026, 10, 13), get=falso, pausa=0)
    Sinal.objects.update(processo_pncp="")
    pncp.por_orgao("02390435000115", hoje=date(2026, 10, 13), get=falso, pausa=0)
    assert Sinal.objects.get().processo_pncp == "02390435000115-1-000021/2026"


def test_receita_compra_pelo_cnpj_da_fazenda_e_o_concurso_e_da_rfb(db, exemplo):
    from concursos.orgaos import FAZENDA
    x = contratacao(cnpj=FAZENDA)
    x["orgaoEntidade"]["razaoSocial"] = "MINISTERIO DA FAZENDA"
    x["unidadeOrgao"] = {"ufSigla": "DF", "nomeUnidade": "SECRETARIA ESPECIAL DA RECEITA FEDERAL DO BRASIL"}
    x["objetoCompra"] = ("Contratação da Fundação Getulio Vargas para planejamento, organização e realização "
                         "de concurso público para provimento de cargos de Auditor-Fiscal e Analista-Tributário")
    rel = pncp.coletar(dias=1, hoje=date(2026, 11, 25), get=PncpFalso(contratacoes=[x]), pausa=0)
    rfb = Orgao.objects.get(sigla="RFB")
    assert rfb.sinais.count() == 1 and rel.orgaos_novos == ["Receita Federal do Brasil"]
    assert not rfb.cnpj and not Orgao.objects.filter(cnpj=FAZENDA).exists()   # CNPJ é do ministério


def test_unidade_so_decide_quando_a_razao_social_nao_resolve(db, exemplo):
    x = contrato()
    x["unidadeOrgao"] = {"ufSigla": "PA", "nomeUnidade": "SECRETARIA DE GESTAO DE PESSOAS - CONCURSO PF"}
    pncp.coletar(dias=1, hoje=date(2026, 10, 13), get=PncpFalso(contratos=[x]), pausa=0)
    assert Orgao.objects.get(cnpj="02390435000115").sinais.count() == 1
    assert not Orgao.objects.filter(sigla="PF").exists()


@pytest.mark.parametrize("razao,objeto,ibge,entra", [
    ("MUNICIPIO DE CASCAVEL", "Serviços de operacionalização de Concurso Público.", "4104808", True),
    ("MUNICIPIO DE CASCAVEL", "Organização de concurso público para o cargo de professor", "4104808", False),
    ("CAMARA MUNICIPAL DE CASCAVEL", "Organização de concurso público", "4104808", False),
    ("MUNICIPIO DE TOLEDO", "Organização de concurso público", "4127700", False),         # sem pista
])
def test_contrato_generico_da_prefeitura_entra_so_com_pista_de_iss(db, exemplo, razao, objeto, ibge, entra):
    from concursos.models import Pista
    from concursos.orgaos import orgao_da_chave

    Pista.objects.create(titulo="Concurso ISS Cascavel (PR)", chave_orgao="MUN4104808", chave_dedup="c",
                         orgao=orgao_da_chave("MUN4104808", criar=True), status="aguardando")
    c = contrato(esfera="M", cnpj="76208867000107", razao=razao, objeto=objeto)
    c["unidadeOrgao"] = {"ufSigla": "PR", "municipioNome": "Cascavel", "codigoIbge": ibge}
    rel = pncp.por_orgao("76208867000107", hoje=date(2026, 12, 4), get=PncpFalso(contratos=[c]), pausa=0)
    assert bool(rel.sinais) is entra and rel.municipais == int(not entra)
    if entra:
        assert Sinal.objects.get().orgao == Pista.objects.get().orgao
