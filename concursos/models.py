"""Domínio do LexPubli: concursos, órgãos, bancas, cargos e a fila de curadoria.

Fluxo do spike (ADR-0001):
    fonte (changedetection.io) ──webhook──▶ Descoberta(pendente)
    curadoria no admin ──aprova + liga a um ConcursoPage──▶ OutboxEvent
    worker `publicar_eventos` ──▶ RabbitMQ (lexpubli.events)
"""
from __future__ import annotations

import re
import uuid
from collections import Counter

from django.db import models, transaction
from django.utils import timezone
from django.utils.functional import cached_property
from modelcluster.fields import ParentalKey
from wagtail.admin.panels import FieldPanel, FieldRowPanel, InlinePanel, MultiFieldPanel
from wagtail.fields import RichTextField
from wagtail.models import Orderable, Page
from wagtail.search import index

from .trilhas import CONSELHOS, INSTITUTOS, ISS, PREFEITURAS, UNIVERSIDADES, areas
from .util import dominio_oficial, slug_lex, uuid7


def _sites_de_banca() -> list[str]:
    return [s for s in Banca.objects.exclude(site="").values_list("site", flat=True)]


def _url_comparavel(url: str) -> str:
    """https://www.stj.jus.br/x/ e http://stj.jus.br/x -> stj.jus.br/x"""
    from urllib.parse import urlsplit

    p = urlsplit((url or "").strip())
    host = (p.hostname or "").lower()
    host = host[4:] if host.startswith("www.") else host
    if not host:
        return ""
    return host + p.path.rstrip("/") + (f"?{p.query}" if p.query else "")


def _exigir_oficial(campo: str, url: str) -> None:
    """ADR-0002: o que sai do LexPubli como fonte é página oficial. Agregador
    (PCI etc.) só serve de índice, como origem de uma Descoberta."""
    from django.core.exceptions import ValidationError

    if url and not dominio_oficial(url, _sites_de_banca()):
        raise ValidationError({campo: "Use a página oficial: domínio .gov.br, .leg.br, .jus.br, "
                                      ".mp.br, .def.br ou o site de uma banca cadastrada. "
                                      "Agregador é só índice (ADR-0002)."})


# --- Cadastros ---------------------------------------------------------------
class Orgao(index.Indexed, models.Model):
    class Esfera(models.TextChoices):
        FEDERAL = "federal", "Federal"
        ESTADUAL = "estadual", "Estadual"
        DISTRITAL = "distrital", "Distrital"
        MUNICIPAL = "municipal", "Municipal"

    nome = models.CharField(max_length=200)
    sigla = models.CharField(max_length=30, blank=True)
    slug = models.SlugField(max_length=80, unique=True, blank=True,
                            help_text="Gerado da sigla (ou do nome) se vazio. Ex.: sefaz_al")
    esfera = models.CharField(max_length=10, choices=Esfera.choices)
    uf = models.CharField("UF", max_length=2, blank=True)
    municipio = models.CharField("município", max_length=100, blank=True,
                                 help_text="Só para órgão municipal (ADR-0012 D3).")
    codigo_ibge = models.CharField("código IBGE", max_length=7, blank=True)
    cnpj = models.CharField("CNPJ", max_length=14, blank=True, db_index=True,
                            help_text="Só dígitos. Liga o órgão às contratações do PNCP (ADR-0008).")

    panels = [
        FieldPanel("nome"),
        FieldRowPanel([FieldPanel("sigla"), FieldPanel("slug")]),
        FieldRowPanel([FieldPanel("esfera"), FieldPanel("uf"), FieldPanel("cnpj")]),
        FieldRowPanel([FieldPanel("municipio"), FieldPanel("codigo_ibge")]),
    ]
    search_fields = [index.SearchField("nome"), index.AutocompleteField("sigla")]

    class Meta:
        verbose_name = "órgão"
        verbose_name_plural = "órgãos"
        ordering = ["nome"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slug_lex(self.sigla or self.nome)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.sigla or self.nome

    @property
    def estado(self) -> str:
        """Nome do estado, para órgão estadual ou distrital com UF; senão ""."""
        from .orgaos import ESTADO

        if self.esfera in (self.Esfera.ESTADUAL, self.Esfera.DISTRITAL):
            return ESTADO.get(self.uf.upper(), "")
        return ""

    @property
    def nome_com_estado(self) -> str:
        """O nome com o estado quando o nome sozinho não diz qual é.

        "Secretaria da Fazenda" existe em 27 unidades da federação; o nome do
        PNCP não traz o estado. Se o nome já o menciona ("... do Estado de
        Mato Grosso do Sul", "Tribunal de Justiça — Alagoas"), fica como está.
        """
        from .orgaos import _plano

        if self.esfera == self.Esfera.MUNICIPAL and self.uf:
            return f"{self.nome} — {self.uf.upper()}"        # "Prefeitura de Caruaru — PE" (ADR-0012 D3)
        if not self.estado or _plano(self.estado) in _plano(self.nome):
            return self.nome
        return f"{self.nome} — {self.estado}"

    @property
    def lugar(self) -> str:
        """A UF onde o concurso fica no mapa da home, ou "BR" para o nacional.

        O PNCP registra quase todo órgão federal no DF, mas as vagas de Banco
        Central ou Receita são do país inteiro: federal no DF (ou sem UF) é
        nacional, salvo quando o nome diz que é do DF (CRM-DF, IFB). Federal
        com outra UF (conselho regional, instituto federal) fica no estado.
        """
        from .orgaos import ESTADO, _plano

        uf = self.uf.upper()
        if uf not in ESTADO:
            return "BR"
        if self.esfera == self.Esfera.FEDERAL and uf == "DF" and not re.search(
                r"distrito federal|brasilia|regional", _plano(self.nome)):
            return "BR"
        return uf


class Banca(models.Model):
    nome = models.CharField(max_length=200)
    slug = models.SlugField(max_length=80, unique=True, blank=True,
                            help_text="O MESMO slug do LexCorpus (chave do storage). Ex.: cebraspe")
    site = models.URLField(blank=True)

    panels = [FieldPanel("nome"), FieldPanel("slug"), FieldPanel("site")]

    class Meta:
        ordering = ["nome"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slug_lex(self.nome)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nome


# --- Páginas -----------------------------------------------------------------
class StatusConcurso(models.TextChoices):
    PREVISTO = "previsto", "Previsto"
    AUTORIZADO = "autorizado", "Autorizado"
    EDITAL_ABERTO = "edital_aberto", "Edital aberto"
    INSCRICOES_ENCERRADAS = "inscricoes_encerradas", "Inscrições encerradas"
    PROVA_REALIZADA = "prova_realizada", "Prova realizada"
    RESULTADO = "resultado", "Resultado"
    ENCERRADO = "encerrado", "Encerrado"


class Carreira(models.TextChoices):
    """Lista fixa da curadoria (ADR-0004 §2). É a mesma do contrato
    (common.schema.json, $defs/career): um teste confere. Valor novo = MINOR
    no contrato, com o consumidor (LexCorpus) atualizado primeiro."""
    FISCAL = "fiscal", "Fiscal (Sefaz, Receita)"
    CONTROLE = "controle", "Controle (TCU, TCEs, CGU)"
    TRIBUNAIS = "tribunais", "Tribunais (TJ, TRF, TRT, TRE)"
    JURIDICA = "juridica", "Jurídica (procuradorias, defensorias, MP, magistratura)"
    POLICIAL = "policial", "Policial (PF, PRF, PC, PM)"
    LEGISLATIVA = "legislativa", "Legislativa (câmaras, assembleias, Senado)"
    BANCARIA = "bancaria", "Bancária (BB, Caixa, BNB, BNDES, Bacen)"
    ADMINISTRATIVA = "administrativa", "Administrativa (executivo em geral)"
    ESTATAIS = "estatais", "Estatais (Petrobras, Transpetro e similares)"
    SAUDE = "saude", "Saúde"
    EDUCACAO = "educacao", "Educação"


# os botões da home: "Fiscal (Sefaz, Receita)" é a ajuda do curador; no portal, só "Fiscal"
NOME_DA_AREA = {ISS: "Municipais (ISS)"} | {valor: rotulo.split(" (")[0] for valor, rotulo in Carreira.choices} | {
    INSTITUTOS: "Institutos Federais", UNIVERSIDADES: "Universidades Federais",
    PREFEITURAS: "Prefeituras", CONSELHOS: "Conselhos profissionais"}

REGIOES = ["AC AP AM PA RO RR TO", "AL BA CE MA PB PE PI RN SE", "DF GO MT MS", "ES MG RJ SP", "PR RS SC"]
_ORDEM_UF = {uf: i for i, uf in enumerate(" ".join(REGIOES).split())}


def _por_lugar(concursos: list) -> list[tuple[str, list]]:
    """Os concursos de um grupo, juntos por estado: Nacional primeiro, depois
    as UFs por região (N, NE, CO, SE, S). A ordem dentro do estado é a da lista."""
    from .orgaos import ESTADO

    blocos: dict[str, list] = {}
    for c in concursos:
        blocos.setdefault(c.orgao.lugar, []).append(c)
    ordem = sorted(blocos, key=lambda uf: _ORDEM_UF.get(uf, -1))
    return [("Nacional" if uf == "BR" else ESTADO[uf], blocos[uf]) for uf in ordem]


# Na home, lugar com vários concursos no grupo (Nacional, SP) ganha uma faixa
# inteira com os cards lado a lado, até CARDS_POR_FAIXA, e o link para a lista
# completa do lugar (?uf=); os lugares com um só concurso ficam compactos, juntos
# numa grade abaixo. Assim o Nacional não vira uma coluna enorme ao lado de dois
# cards minúsculos.
FAIXA_A_PARTIR_DE = 2
CARDS_POR_FAIXA = 6


def _em_faixas(blocos: list[tuple[str, list]], limite: int | None = CARDS_POR_FAIXA) -> tuple[list, list]:
    """(largos, pequenos), cada um com nome, uf, os cards visíveis e o total."""
    largos, pequenos = [], []
    for nome, lista in blocos:
        b = {"nome": nome, "uf": lista[0].orgao.lugar, "total": len(lista),
             "visiveis": lista[:limite] if limite else lista}
        b["mais"] = b["total"] > len(b["visiveis"])
        (largos if len(lista) >= FAIXA_A_PARTIR_DE else pequenos).append(b)
    return largos, pequenos


def _iss_em_observacao(concursos: list) -> list:
    """Prefeituras com pista fiscal viva e sem concurso no portal (ADR-0008 §3,
    nota de 04/12/2026): só o nome, nada do texto do site de concursos."""
    from .orgaos import _plano
    from .trilhas import RE_FISCAL_OBJETO

    vivas = (Pista.objects.filter(chave_orgao__startswith="MUN", orgao__isnull=False)
             .exclude(status=Pista.Status.EXPIRADA).exclude(orgao__in={c.orgao_id for c in concursos})
             .select_related("orgao"))
    orgaos = {p.orgao_id: p.orgao for p in vivas if RE_FISCAL_OBJETO.search(_plano(p.titulo))}
    return sorted(orgaos.values(), key=lambda o: _plano(o.municipio))


class ConcursosIndexPage(Page):
    """Página inicial do portal: lista os concursos publicados."""

    introducao = RichTextField(blank=True)

    content_panels = Page.content_panels + [FieldPanel("introducao")]
    subpage_types = ["concursos.ConcursoPage"]
    max_count = 1

    class Meta:
        verbose_name = "índice de concursos"

    # a página inicial agrupa os concursos pela fase: o que está no radar
    # (antes do edital) é o diferencial do portal
    # O grupo segue a situação derivada das datas (ConcursoPage.situacao_classe),
    # não o status gravado: concurso com inscrições encerradas não pode aparecer
    # em "Inscrições abertas" só porque ninguém atualizou o status.
    # A reta final vem primeiro: quem já se inscreveu e tem data de prova é
    # quem estuda agora, o público principal do LexLearn (decisão de 12/11).
    GRUPOS = [
        ("reta-final", "Reta final: prova marcada", ["prova-marcada"]),
        ("abertos", "Inscrições abertas", ["aberto", StatusConcurso.EDITAL_ABERTO]),
        ("em-breve", "Inscrições em breve", ["em-breve"]),
        ("radar", "No radar: antes do edital", [StatusConcurso.PREVISTO, StatusConcurso.AUTORIZADO]),
        ("andamento", "Em andamento", ["encerrado", "prova-realizada",
                                       StatusConcurso.INSCRICOES_ENCERRADAS,
                                       StatusConcurso.PROVA_REALIZADA, StatusConcurso.RESULTADO]),
    ]

    def get_context(self, request, *args, **kwargs):
        from django.db.models import Count

        ctx = super().get_context(request, *args, **kwargs)
        concursos = list(
            ConcursoPage.objects.child_of(self).live().public()
            .select_related("orgao", "banca").prefetch_related("cargos", "sinais",   # o card resume os dois
                              models.Prefetch("orgao__pistas", Pista.objects.filter(chave_orgao__startswith="MUN")))
            .order_by("-first_published_at")
        )
        ctx["concursos"] = concursos
        from .orgaos import ESTADO
        from .radar_vivo import JANELA_DIAS, estados, pontos
        ctx["radar_pontos"] = pontos(concursos)
        ctx["radar_janela"] = JANELA_DIAS
        # ?carreira=fiscal filtra a lista e o mapa, e combina com o estado
        carreira = request.GET.get("carreira", "").lower()
        observadas = _iss_em_observacao(concursos)
        carreira = carreira if any(carreira in c.areas for c in concursos) or (carreira == ISS and observadas) else ""
        da_carreira = [c for c in concursos if not carreira or carreira in c.areas]
        # clicar num estado do mapa filtra a lista (?uf=PE; ?uf=BR é o nacional)
        contagem = Counter(c.orgao.lugar for c in da_carreira)
        uf = request.GET.get("uf", "").upper()
        uf = uf if uf in contagem else ""
        ctx["mapa_estados"] = estados(contagem, uf)
        ctx["nacionais"], ctx["uf_ativa"] = contagem.get("BR", 0), uf
        ctx["uf_ativa_nome"] = "Nacional" if uf == "BR" else ESTADO.get(uf, "")
        lista = [c for c in da_carreira if not uf or c.orgao.lugar == uf]
        por_area = Counter(a for c in concursos if not uf or c.orgao.lugar == uf for a in c.areas)
        observadas = [o for o in observadas if not uf or o.uf == uf]
        por_area[ISS] += len(observadas)          # a lista do ISS mostra as duas coisas
        ctx["iss_publicados"] = [c for c in lista if ISS in c.areas] if carreira == ISS else []
        ctx["iss_observadas"] = observadas if carreira == ISS else []
        ctx["carreiras"] = [(valor, nome, por_area[valor]) for valor, nome in NOME_DA_AREA.items() if por_area[valor]]
        ctx["carreira_ativa"], ctx["carreira_ativa_nome"] = carreira, NOME_DA_AREA.get(carreira, "")
        ctx["grupos"] = []
        for chave, titulo, situacoes in self.GRUPOS:
            do_grupo = [c for c in lista if c.situacao_classe in situacoes]
            if chave == "reta-final":
                do_grupo.sort(key=lambda c: c.data_prova)      # a prova mais próxima primeiro
            # com um estado escolhido, a lista dele vem inteira: é o índice do lugar
            ctx["grupos"].append((chave, titulo, *_em_faixas(_por_lugar(do_grupo), None if uf else CARDS_POR_FAIXA)))
        # "acompanhada" = ativa e com watch no changedetection: o número da
        # página é o que está sendo vigiado de fato, não o que está cadastrado
        ativas = (Fonte.objects.filter(ativa=True).exclude(changedetection_uuid="")
                  .exclude(tipo=Fonte.Tipo.PISTA))     # site de concursos não é fonte oficial
        ctx["fontes_total"] = ativas.count()
        ctx["fontes_noticias"] = ativas.filter(conteudo=Fonte.Conteudo.NOTICIAS).count()
        rotulos = dict(Fonte.Poder.choices)
        ctx["fontes_por_poder"] = [(rotulos[p["poder"]], p["n"]) for p in
                                   ativas.values("poder").annotate(n=Count("id")).order_by("-n")]
        return ctx


class ConcursoPage(Page):
    contest_id = models.UUIDField(default=uuid7, unique=True, editable=False)
    contest_slug = models.SlugField(max_length=80, unique=True, blank=True,
                                    help_text="Gerado como {órgão}_{ano} se vazio. Ex.: sefaz_al_2026")
    orgao = models.ForeignKey(Orgao, on_delete=models.PROTECT, related_name="concursos")
    banca = models.ForeignKey(Banca, on_delete=models.PROTECT, null=True, blank=True,
                              related_name="concursos", help_text="Vazio = banca ainda não definida.")
    ano = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=24, choices=StatusConcurso.choices,
                              default=StatusConcurso.PREVISTO)
    carreira = models.CharField(max_length=20, choices=Carreira.choices, blank=True,
                                help_text="Orienta a busca de provas relacionadas no LexCorpus.")
    data_prova = models.DateField("data da prova", null=True, blank=True)
    edital_previsto = models.DateField(
        "edital previsto pelo órgão", null=True, blank=True,
        help_text="Antes do edital: o mês que o próprio órgão anunciou (use o dia 1). Com ele, a "
                  "previsão do radar passa a ser a da prova.")
    inscricoes_inicio = models.DateField(null=True, blank=True)
    inscricoes_fim = models.DateField(null=True, blank=True)
    edital_url = models.URLField("URL do edital", blank=True)
    fonte_url = models.URLField("URL da fonte", help_text="Página oficial de onde vieram os dados.")
    resumo = RichTextField(blank=True)

    content_panels = Page.content_panels + [
        FieldRowPanel([FieldPanel("orgao"), FieldPanel("banca")]),
        FieldRowPanel([FieldPanel("ano"), FieldPanel("status"), FieldPanel("contest_slug")]),
        FieldRowPanel([FieldPanel("carreira"), FieldPanel("edital_previsto"), FieldPanel("data_prova")]),
        MultiFieldPanel(
            [FieldRowPanel([FieldPanel("inscricoes_inicio"), FieldPanel("inscricoes_fim")])],
            heading="Inscrições",
        ),
        FieldRowPanel([FieldPanel("edital_url"), FieldPanel("fonte_url")]),
        FieldPanel("resumo"),
        InlinePanel("cargos", label="Cargos", min_num=1),
    ]
    search_fields = Page.search_fields + [index.SearchField("resumo")]
    parent_page_types = ["concursos.ConcursosIndexPage"]
    subpage_types: list[str] = []

    class Meta:
        verbose_name = "concurso"

    def save(self, *args, **kwargs):
        if not self.contest_slug and self.orgao_id and self.ano:
            self.contest_slug = f"{self.orgao.slug}_{self.ano}"
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        _exigir_oficial("fonte_url", self.fonte_url)

    def radar(self):
        """Nota, previsão e linha do tempo dos sinais (ADR-0008), ou None.
        Com o edital anunciado pelo órgão (e ainda não publicado), a previsão
        é a da prova: "prova" = (início, fim)."""
        from .radar import ROTULO_PRAZO, avaliar, em_ordem, janela_da_prova

        sinais = em_ordem(self.sinais.all())
        av = avaliar(sinais)
        if av is None:
            return None
        anunciado = self.edital_previsto if self.edital_previsto and not self.edital_url else None
        return {"av": av, "sinais": sinais, "prazo": ROTULO_PRAZO[av.prazo], "edital_previsto": anunciado,
                "prova": janela_da_prova(anunciado) if anunciado else None}

    @cached_property
    def areas(self) -> set[str]:
        """Onde o concurso aparece no filtro da home (trilhas.areas)."""
        textos = [self.title, *(s.resumo for s in self.sinais.all()), *(c.nome for c in self.cargos.all())]
        if self.orgao.esfera == Orgao.Esfera.MUNICIPAL:       # "Concurso ISS Juazeiro": o PNCP não diz o cargo
            textos += [p.titulo for p in self.orgao.pistas.all()]
        return areas(self.orgao.nome, self.orgao.esfera, self.carreira, " ".join(textos))

    @property
    def areas_nomes(self) -> str:
        return ", ".join(nome for valor, nome in NOME_DA_AREA.items() if valor in self.areas)

    @property
    def total_vagas(self) -> int | None:
        vagas = [c.vagas for c in self.cargos.all() if c.vagas is not None]
        return sum(vagas) if vagas else None

    @property
    def maior_salario(self):
        salarios = [c.salario_ate if c.salario_estimado else c.salario
                    for c in self.cargos.all() if c.salario is not None]
        return max(salarios) if salarios else None

    @property
    def escolaridades(self) -> str:
        """"superior", "médio e superior": o nível dos cargos, para o card."""
        niveis = dict.fromkeys(c.escolaridade.strip().lower() for c in self.cargos.all() if c.escolaridade.strip())
        return " e ".join(niveis)

    @property
    def cargos_curto(self) -> str:
        """Os cargos em uma linha: dois nomes e "mais N"."""
        nomes = [c.nome for c in self.cargos.all()]
        if len(nomes) <= 2:
            return " e ".join(nomes)
        return f"{nomes[0]}, {nomes[1]} e mais {len(nomes) - 2}"

    @property
    def tem_salario_estimado(self) -> bool:
        return any(c.salario_estimado for c in self.cargos.all())

    # A situação exibida segue as datas, não o status gravado: o status é
    # preenchido na curadoria e não envelhece; as datas envelhecem sozinhas.
    # Quando as duas coisas se contradizem, a data manda.
    @property
    def situacao_classe(self) -> str:
        """Classe CSS do selo, derivada junto com o rótulo."""
        hoje = timezone.localdate()
        if self.data_prova and self.data_prova < hoje:
            return "prova-realizada"
        encerradas = ((self.inscricoes_fim and self.inscricoes_fim < hoje)
                      or (not self.inscricoes_fim and self.status == StatusConcurso.INSCRICOES_ENCERRADAS))
        if encerradas and self.data_prova:
            # inscrito estudando para uma prova com data: o público principal do LexLearn
            return "prova-marcada"
        if self.inscricoes_fim and self.inscricoes_fim < hoje:
            return "encerrado"
        if self.inscricoes_inicio and self.inscricoes_inicio <= hoje:
            return "aberto"
        if self.inscricoes_inicio:
            return "em-breve"
        return self.status

    @property
    def estado_para_aviso(self) -> str:
        """Muda quando há o que avisar (SPEC-0002 D2): a fase, o edital, a data
        da prova ou o documento oficial mais forte do radar."""
        radar = self.radar()
        return "|".join([self.situacao_classe, "edital" if self.edital_url else "",
                         self.data_prova.isoformat() if self.data_prova else "",
                         radar["av"].sinal.tipo if radar else ""])

    @property
    def linhas_do_estado(self) -> list[str]:
        """O que se diz do concurso num aviso (e-mail, RSS e canais)."""
        linhas = [f"Situação: {self.situacao}"]
        if self.prazo_inscricoes:
            linhas.append(self.prazo_inscricoes.capitalize())
        if self.data_prova and self.situacao_classe != "prova-marcada":      # aí a situação já é a data
            linhas.append(f"Prova em {self.data_prova:%d/%m/%Y}")
        radar = self.radar()
        if radar:
            s = radar["av"].sinal
            linhas.append(f"Documento oficial: {s.get_tipo_display()[4:]}, {s.rotulo_data} {s.data_documento:%d/%m/%Y}")
        return linhas

    @property
    def dias_para_prova(self) -> int | None:
        if not self.data_prova:
            return None
        dias = (self.data_prova - timezone.localdate()).days
        return dias if dias >= 0 else None

    @property
    def contagem_prova(self) -> str:
        """"faltam 32 dias para a prova", "a prova é amanhã"; "" sem data futura."""
        dias = self.dias_para_prova
        if dias is None:
            return ""
        if dias == 0:
            return "a prova é hoje"
        if dias == 1:
            return "a prova é amanhã"
        return f"faltam {dias} dias para a prova"

    @property
    def situacao(self) -> str:
        """Rótulo do selo. Sem data preenchida, cai no status gravado."""
        if self.situacao_classe == "prova-marcada":
            return f"Prova em {self.data_prova:%d/%m/%Y}"
        rotulos = {"prova-realizada": "Prova realizada", "encerrado": "Inscrições encerradas",
                   "aberto": "Inscrições abertas", "em-breve": "Inscrições em breve"}
        return rotulos.get(self.situacao_classe) or self.get_status_display()

    @property
    def prazo_inscricoes(self) -> str:
        """Linha do prazo no tempo verbal certo, ou "" se não há data."""
        hoje = timezone.localdate()
        if self.inscricoes_fim and self.inscricoes_fim < hoje:
            return f"inscrições encerradas em {self.inscricoes_fim:%d/%m/%Y}"
        if self.inscricoes_inicio and self.inscricoes_inicio > hoje:
            return f"inscrições a partir de {self.inscricoes_inicio:%d/%m/%Y}"
        if self.inscricoes_fim:
            return f"inscrições até {self.inscricoes_fim:%d/%m/%Y}"
        return ""


class PedidoInteresse(models.Model):
    """Pedido de aviso ainda não confirmado (SPEC-0002 D7). Fica fora da lista e
    é apagado em 7 dias; as caixas só valem quando a pessoa confirma."""

    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    email = models.EmailField()
    concurso = models.ForeignKey(ConcursoPage, on_delete=models.CASCADE, related_name="+")
    estudo = models.BooleanField(default=False)
    publicidade = models.BooleanField(default=False)
    criado_em = models.DateTimeField(auto_now_add=True)

    @transaction.atomic
    def confirmar(self) -> "Interesse":
        agora = timezone.now()
        i, novo = Interesse.objects.get_or_create(email=self.email, concurso=self.concurso,
                                                  defaults={"confirmado_em": agora})
        if novo or i.descadastrado_em:             # quem volta não recebe o que já estava na página
            i.estado_avisado = self.concurso.estado_para_aviso
            i.confirmado_em, i.descadastrado_em = agora, None
        if self.estudo:
            i.intencao = Interesse.Intencao.AVISO_E_ESTUDO
        if self.publicidade:
            i.consente_publicidade_em, i.publicidade_descadastrada_em = agora, None
        i.save()
        self.delete()
        return i


class Interesse(models.Model):
    """Quem confirmou que quer aviso de um concurso (SPEC-0002 §4)."""

    class Intencao(models.TextChoices):
        AVISO = "aviso", "Aviso do concurso"
        AVISO_E_ESTUDO = "aviso_e_estudo", "Aviso e lista de espera do LexLearn"

    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    email = models.EmailField()
    concurso = models.ForeignKey(ConcursoPage, on_delete=models.CASCADE, related_name="interesses")
    intencao = models.CharField(max_length=16, choices=Intencao.choices, default=Intencao.AVISO)
    criado_em = models.DateTimeField(auto_now_add=True)
    confirmado_em = models.DateTimeField()
    descadastrado_em = models.DateTimeField(null=True, blank=True)
    consente_publicidade_em = models.DateTimeField(null=True, blank=True)
    publicidade_descadastrada_em = models.DateTimeField(null=True, blank=True)
    estado_avisado = models.CharField(max_length=100, blank=True, editable=False,
                                      help_text="ConcursoPage.estado_para_aviso do último aviso enviado.")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["email", "concurso"], name="interesse_unico_por_concurso")]


class Novidade(models.Model):
    """Uma mudança de um concurso, para o RSS e os canais (concursos/novidades.py).
    O texto é o do momento da mudança."""

    concurso = models.ForeignKey(ConcursoPage, on_delete=models.CASCADE, related_name="novidades")
    estado = models.CharField(max_length=100, help_text="ConcursoPage.estado_para_aviso")
    titulo = models.CharField(max_length=255)
    texto = models.TextField()
    criada_em = models.DateTimeField(default=timezone.now, db_index=True)
    telegram_em = models.DateTimeField(null=True, blank=True)

    @property
    def url(self) -> str:
        from .eventos import _url_absoluta

        return _url_absoluta(self.concurso)

    @property
    def mensagem(self) -> str:
        return f"{self.titulo}\n\n{self.texto}\n\nDetalhes e fonte oficial:\n{self.url}"


class Cargo(Orderable):
    concurso = ParentalKey(ConcursoPage, on_delete=models.CASCADE, related_name="cargos")
    nome = models.CharField(max_length=200)
    slug = models.SlugField(max_length=120, blank=True)
    vagas = models.PositiveIntegerField(null=True, blank=True)
    salario = models.DecimalField("remuneração inicial (R$)", max_digits=10, decimal_places=2,
                                  null=True, blank=True,
                                  help_text="Valor do edital. Antes dele, se as fontes divergem, "
                                            "o menor valor e o maior em \"até\".")
    salario_ate = models.DecimalField(
        "até (R$)", max_digits=10, decimal_places=2, null=True, blank=True,
        help_text="Só antes do edital, quando as fontes divergem: o portal mostra \"entre\" "
                  "e avisa que o valor oficial sai no edital. Apague quando o edital sair.")
    escolaridade = models.CharField(max_length=60, blank=True)

    panels = [
        FieldPanel("nome"),
        FieldRowPanel([FieldPanel("vagas"), FieldPanel("salario"), FieldPanel("salario_ate"),
                       FieldPanel("escolaridade")]),
    ]

    @property
    def salario_estimado(self) -> bool:
        """Faixa de pré-edital: as fontes divergem e o valor oficial sai no edital."""
        return self.salario is not None and self.salario_ate is not None and self.salario_ate > self.salario

    def clean(self):
        from django.core.exceptions import ValidationError

        super().clean()
        if self.salario_ate is not None and (self.salario is None or self.salario_ate <= self.salario):
            raise ValidationError({"salario_ate": "Use \"até\" só com a remuneração inicial preenchida "
                                                  "e maior do que ela."})

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slug_lex(self.nome)[:120]
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nome


# --- Fontes de descoberta (ADR-0007) -----------------------------------------
class Fonte(models.Model):
    """Página oficial (ou o DOU) que o LexPubli vigia. O cadastro é a fonte
    da verdade; o changedetection.io só executa (ADR-0007 §1). Tudo o que
    uma fonte aponta vira Descoberta pendente: a curadoria continua sendo a
    porta."""

    class Poder(models.TextChoices):
        EXECUTIVO = "executivo", "Executivo"
        LEGISLATIVO = "legislativo", "Legislativo"
        JUDICIARIO = "judiciario", "Judiciário"
        MINISTERIO_PUBLICO = "ministerio_publico", "Ministério Público"

    class Tipo(models.TextChoices):
        DOU = "dou", "DOU (coletor próprio)"
        PAGINA = "pagina", "Página (changedetection)"
        PISTA = "pista", "Pista: site de concursos (só dispara a busca oficial)"

    class Conteudo(models.TextChoices):
        CONCURSOS = "concursos", "Página de concursos"
        NOTICIAS = "noticias", "Notícias (iminência de concurso)"

    class Onda(models.TextChoices):
        A = "A", "A — federal"
        B = "B", "B — regional"
        C = "C", "C — estadual"
        P = "P", "Pistas — sites de concursos"

    nome = models.CharField(max_length=200)
    poder = models.CharField(max_length=20, choices=Poder.choices, blank=True,
                             help_text="Obrigatório nas fontes oficiais; vazio nas pistas.")
    esfera = models.CharField(max_length=10, choices=Orgao.Esfera.choices)
    orgao = models.ForeignKey(Orgao, on_delete=models.PROTECT, null=True, blank=True,
                              related_name="fontes",
                              help_text="Quando a fonte é de um órgão só.")
    tipo = models.CharField(max_length=10, choices=Tipo.choices, default=Tipo.PAGINA)
    conteudo = models.CharField(
        max_length=10, choices=Conteudo.choices, default=Conteudo.CONCURSOS,
        help_text="Notícias: só vira descoberta o aviso que cita concurso (ADR-0007 §3a).")
    url = models.URLField(max_length=500, unique=True, help_text="A página oficial.")
    carreira_sugerida = models.CharField(
        max_length=20, choices=Carreira.choices, blank=True,
        help_text="Só SUGESTÃO para o curador; quem grava a carreira do concurso é ele (ADR-0004).")
    onda = models.CharField(max_length=1, choices=Onda.choices, default=Onda.A)
    prioridade = models.PositiveSmallIntegerField(default=3, help_text="1 = vigiar primeiro.")
    intervalo_horas = models.PositiveSmallIntegerField(
        default=6, help_text="Mínimo de 1 h por página (ADR-0007 §4); o DOU é diário.")
    ativa = models.BooleanField(
        default=False, help_text="Só depois de conferida: texto sem JS (ou API/feed) e robots.txt.")
    motivo_inativa = models.CharField(max_length=300, blank=True,
                                      help_text="Ex.: página só com JS; robots.txt proíbe.")
    conferida_em = models.DateField(null=True, blank=True)
    changedetection_uuid = models.CharField(max_length=40, blank=True, editable=False,
                                            help_text="Preenchido pela sincronização.")
    avisos_recebidos = models.PositiveIntegerField(default=0, editable=False)
    avisos_ignorados = models.PositiveIntegerField(
        default=0, editable=False, help_text="Fontes de notícias: avisos sem menção a concurso.")

    panels = [
        FieldPanel("nome"),
        FieldRowPanel([FieldPanel("poder"), FieldPanel("esfera"), FieldPanel("onda")]),
        FieldRowPanel([FieldPanel("orgao"), FieldPanel("carreira_sugerida")]),
        FieldRowPanel([FieldPanel("tipo"), FieldPanel("conteudo"), FieldPanel("url")]),
        FieldRowPanel([FieldPanel("prioridade"), FieldPanel("intervalo_horas")]),
        FieldRowPanel([FieldPanel("ativa"), FieldPanel("conferida_em"),
                       FieldPanel("motivo_inativa")]),
    ]

    class Meta:
        ordering = ["onda", "prioridade", "nome"]

    def __str__(self):
        return self.nome

    @classmethod
    def do_aviso(cls, url: str, watch_uuid: str = "") -> "Fonte | None":
        """A Fonte de um aviso do changedetection: pelo uuid do watch (o corpo
        da notificação o traz) ou pela URL vigiada, sem www e sem barra final."""
        if watch_uuid:
            fonte = cls.objects.filter(changedetection_uuid=watch_uuid).first()
            if fonte:
                return fonte
        alvo = _url_comparavel(url)
        if not alvo:
            return None
        return next((f for f in cls.objects.filter(url__icontains=alvo.split("/", 1)[0])
                     if _url_comparavel(f.url) == alvo), None)

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.tipo != self.Tipo.PISTA:      # pista é site de concursos: não é fonte (ADR-0008 §3)
            _exigir_oficial("url", self.url)
            if not self.poder:
                raise ValidationError({"poder": "Informe o Poder da fonte oficial."})
        if self.intervalo_horas < 1:
            raise ValidationError({"intervalo_horas": "No mínimo 1 hora (ADR-0007 §4)."})
        if self.tipo == self.Tipo.DOU and self.intervalo_horas < 24:
            raise ValidationError({"intervalo_horas": "O DOU é coletado 1 vez por dia."})
        if self.ativa and not self.conferida_em:
            raise ValidationError({"ativa": "Confira a fonte (texto sem JS, robots.txt) e "
                                            "registre a data antes de ativá-la."})
        if not self.ativa and self.conferida_em and not self.motivo_inativa:
            raise ValidationError({"motivo_inativa": "Fonte conferida e inativa: diga por quê."})


# --- Radar de sinais (ADR-0008) ----------------------------------------------
class Sinal(models.Model):
    """Documento OFICIAL que antecipa um concurso. A força e a janela até o
    edital vêm do tipo (concursos/dados/janelas_sinais.json). Site de concursos
    não é Sinal: só dispara a busca pelo documento oficial (ADR-0008 §3)."""

    class Tipo(models.TextChoices):
        PEDIDO_AUTORIZACAO = "pedido_autorizacao", "1 · Pedido de autorização"
        PREVISAO_ORCAMENTARIA = "previsao_orcamentaria", "2 · Previsão orçamentária (PLOA/LDO)"
        ORCAMENTO_APROVADO = "orcamento_aprovado", "3 · Orçamento aprovado (LOA)"
        AUTORIZACAO = "autorizacao", "4 · Autorização do concurso"
        COMISSAO = "comissao", "5 · Comissão do concurso designada"
        LICITACAO_BANCA = "licitacao_banca", "6 · Licitação ou aviso de contratação da banca"
        BANCA_CONTRATADA = "banca_contratada", "7 · Banca contratada"

    class Origem(models.TextChoices):
        MANUAL = "manual", "Curador"
        PNCP = "pncp", "PNCP"
        DOU = "dou", "DOU"
        NOTICIA = "noticia", "Notícia oficial do órgão"

    orgao = models.ForeignKey(Orgao, on_delete=models.PROTECT, related_name="sinais")
    tipo = models.CharField(max_length=24, choices=Tipo.choices)
    data_documento = models.DateField("data do documento")
    resumo = models.CharField(max_length=300, help_text="O que o documento diz, em uma frase.")
    documento_url = models.URLField("documento oficial", max_length=500)
    origem = models.CharField(max_length=10, choices=Origem.choices, default=Origem.MANUAL)
    processo_pncp = models.CharField(
        "processo no PNCP", max_length=40, blank=True, db_index=True,
        help_text="Número de controle PNCP da compra (ex.: 10870883000144-1-000061/2026). "
                  "Identifica o concurso antes do edital (ADR-0013 D1). Vazio: o sinal identifica só o órgão.")
    banca = models.ForeignKey(Banca, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="sinais", help_text="Quando o sinal já diz a banca.")
    concurso = models.ForeignKey(ConcursoPage, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="sinais", help_text="A chamada no portal.")
    revisado = models.BooleanField(default=False,
                                   help_text="O curador conferiu (o radar publica sozinho a partir "
                                             "da força 4; a revisão vem depois).")
    registrado_em = models.DateTimeField(auto_now_add=True)

    @property
    def rotulo_data(self) -> str:
        """O que a data quer dizer (ADR-0013 D3): no PNCP, o contrato traz a
        assinatura e a licitação a publicação."""
        if self.origem == self.Origem.PNCP:
            return "assinado em" if self.tipo == self.Tipo.BANCA_CONTRATADA else "publicado no PNCP em"
        if self.origem == self.Origem.DOU:
            return "publicado no DOU em"
        return "de"

    panels = [
        FieldRowPanel([FieldPanel("orgao"), FieldPanel("tipo"), FieldPanel("data_documento")]),
        FieldPanel("resumo"),
        FieldRowPanel([FieldPanel("documento_url"), FieldPanel("origem"), FieldPanel("processo_pncp")]),
        FieldRowPanel([FieldPanel("banca"), FieldPanel("concurso"), FieldPanel("revisado")]),
    ]

    class Meta:
        ordering = ["-data_documento"]
        constraints = [models.UniqueConstraint(fields=["orgao", "tipo", "documento_url"],
                                               name="sinal_unico_por_documento")]

    def __str__(self):
        return f"{self.orgao} · {self.get_tipo_display()} ({self.data_documento:%d/%m/%Y})"

    @property
    def forca(self) -> int:
        from .radar import forca

        return forca(self.tipo)

    def clean(self):
        _exigir_oficial("documento_url", self.documento_url)


class Pista(models.Model):
    """Menção a um concurso num site de concursos (ADR-0008 §3). NÃO é sinal,
    não pontua e não é publicada: só dispara a busca pela documentação
    oficial do órgão citado. Guarda só título, link e data (auditoria); o
    texto do site não é copiado. Sem documento oficial em 30 dias, morre
    sozinha, sem ir para a fila de ninguém."""

    class Status(models.TextChoices):
        A_BUSCAR = "a_buscar", "A buscar"
        AGUARDANDO = "aguardando", "Buscada, sem documento oficial ainda"
        CONFIRMADA = "confirmada", "Confirmada por documento oficial"
        SEM_ORGAO = "sem_orgao", "Órgão não identificado"
        EXPIRADA = "expirada", "Expirada (30 dias sem documento oficial)"

    fonte = models.ForeignKey(Fonte, on_delete=models.SET_NULL, null=True, related_name="pistas")
    titulo = models.CharField(max_length=300)
    link = models.URLField(max_length=500, blank=True)
    chave_orgao = models.CharField(max_length=12, blank=True, help_text="Ex.: TRT8, TJSP, STJ.")
    orgao = models.ForeignKey(Orgao, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="pistas")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.A_BUSCAR)
    sinal = models.ForeignKey("Sinal", on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="pistas", help_text="O documento oficial que confirmou.")
    detectada_em = models.DateTimeField(default=timezone.now)
    buscada_em = models.DateTimeField(null=True, blank=True)
    chave_dedup = models.CharField(max_length=64, unique=True, editable=False)

    class Meta:
        ordering = ["-detectada_em"]

    def __str__(self):
        return self.titulo


# --- Curadoria ---------------------------------------------------------------
class Descoberta(models.Model):
    """Algo que uma fonte apontou e um humano precisa avaliar.

    Só a aprovação (status=aprovada + concurso ligado) gera evento: o
    ecossistema recebe informação curada, nunca o ruído bruto das fontes.
    """

    class Status(models.TextChoices):
        PENDENTE = "pendente", "Pendente"
        APROVADA = "aprovada", "Aprovada"
        REJEITADA = "rejeitada", "Rejeitada"
        DUPLICADA = "duplicada", "Duplicada"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    titulo = models.CharField(max_length=300)
    fonte = models.CharField(max_length=40, default="manual",
                             help_text="Quem apontou: changedetection, manual, ...")
    fonte_url = models.URLField(max_length=500)
    fonte_vigiada = models.ForeignKey(
        "Fonte", on_delete=models.SET_NULL, null=True, blank=True, related_name="descobertas",
        help_text="A Fonte do cadastro que apontou a mudança (ADR-0007): dá o poder e a "
                  "carreira sugerida. Preenchida pelo webhook.")
    resumo = models.TextField(blank=True, help_text="Trecho/diff recebido da fonte.")
    payload = models.JSONField(default=dict, blank=True, help_text="Corpo bruto recebido (auditoria).")
    chave_dedup = models.CharField(max_length=64, unique=True, editable=False,
                                   help_text="sha256(fonte_url + resumo): reentrega do webhook não duplica.")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDENTE)
    concurso = models.ForeignKey(ConcursoPage, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="descobertas",
                                 help_text="Obrigatório para aprovar.")
    duplicada_de = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="duplicatas")
    detectada_em = models.DateTimeField(default=timezone.now)
    decidida_em = models.DateTimeField(null=True, blank=True, editable=False)

    panels = [
        FieldPanel("titulo"),
        FieldRowPanel([FieldPanel("fonte"), FieldPanel("fonte_url")]),
        FieldRowPanel([FieldPanel("fonte_vigiada", read_only=True)]),
        FieldPanel("resumo"),
        FieldRowPanel([FieldPanel("status"), FieldPanel("concurso"), FieldPanel("duplicada_de")]),
    ]

    class Meta:
        ordering = ["-detectada_em"]

    def __str__(self):
        return self.titulo

    @property
    def poder(self) -> str:
        return self.fonte_vigiada.get_poder_display() if self.fonte_vigiada else ""

    @property
    def carreira_sugerida(self) -> str:
        """Só sugestão: quem grava a carreira do concurso é o curador (ADR-0004)."""
        f = self.fonte_vigiada
        return f.get_carreira_sugerida_display() if f and f.carreira_sugerida else ""

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.status == self.Status.APROVADA and not self.concurso_id:
            raise ValidationError({"concurso": "Ligue a descoberta a um concurso para aprová-la."})
        if self.status == self.Status.APROVADA and not dominio_oficial(
                self.concurso.fonte_url, _sites_de_banca()):
            # o anúncio leva a fonte do CONCURSO (o LexCorpus resolve o alvo
            # por ela); a fonte_url da descoberta pode ser um agregador
            raise ValidationError({"concurso": "A URL da fonte do concurso não é oficial: "
                                               "corrija-a na página do concurso antes de aprovar."})
        if self.status == self.Status.DUPLICADA and not self.duplicada_de_id:
            raise ValidationError({"duplicada_de": "Indique de qual descoberta esta é duplicata."})
        if self.duplicada_de_id and self.duplicada_de_id == self.id:
            raise ValidationError({"duplicada_de": "Uma descoberta não duplica a si mesma."})

    def save(self, *args, **kwargs):
        from .eventos import registrar_descoberta_aprovada

        anterior = (
            Descoberta.objects.filter(pk=self.pk).values_list("status", flat=True).first()
            if not self._state.adding else None
        )
        if self.status != anterior and self.status != self.Status.PENDENTE:
            self.decidida_em = timezone.now()
        acabou_de_aprovar = self.status == self.Status.APROVADA and anterior != self.Status.APROVADA
        with transaction.atomic():
            super().save(*args, **kwargs)
            if acabou_de_aprovar:
                registrar_descoberta_aprovada(self)


class OutboxEvent(models.Model):
    """Transactional outbox: o evento nasce na MESMA transação da mudança.

    O worker `publicar_eventos` lê os pendentes e publica no RabbitMQ. Se o
    broker estiver fora, nada se perde: o evento espera aqui.
    """

    class Status(models.TextChoices):
        PENDENTE = "pendente", "Pendente"
        PUBLICADO = "publicado", "Publicado"
        INVALIDO = "invalido", "Inválido (não publicado)"

    event_id = models.UUIDField(primary_key=True, editable=False)
    event_type = models.CharField(max_length=80)
    envelope = models.JSONField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDENTE)
    tentativas = models.PositiveIntegerField(default=0)
    ultimo_erro = models.TextField(blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    publicado_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["criado_em"]
        indexes = [models.Index(fields=["status", "criado_em"])]
        verbose_name = "evento (outbox)"
        verbose_name_plural = "eventos (outbox)"

    def __str__(self):
        return f"{self.event_type} {self.event_id}"
