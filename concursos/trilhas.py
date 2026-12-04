"""Trilhas de carreira (ADR-0012): o radar recorta por carreira, não por esfera.

Uma publicação do PNCP pertence a uma trilha pelo órgão (razão social e
unidade compradora) ou pelo objeto do contrato. O objeto quase nunca cita o
cargo ("concurso público para provimento de cargos"), então o órgão pesa
mais. Tudo em texto sem acento e minúsculo (orgaos._plano).
"""
from __future__ import annotations

import re

from .orgaos import _plano

# Rede Federal de EPCT: os IFs, os dois CEFETs, a UTFPR e o Colégio Pedro II
RE_REDE_FEDERAL = re.compile(
    r"instituto federal|centro federal de educacao tecnologica|\bcefet\b|colegio pedro ii|"
    r"universidade tecnologica federal")
# só para medir, por enquanto (ADR-0012 D1: universidades depois)
RE_UNIVERSIDADE_FEDERAL = re.compile(r"universidade federal|fundacao universidade")

# Fiscal e controle: fazenda, receita, tributação; tribunais de contas e controladorias
RE_FISCAL_ORGAO = re.compile(
    r"fazenda|financas|receita|tributa|arrecadacao|tribunal de contas|controladoria|"
    r"auditoria geral|controle interno")
RE_FISCAL_OBJETO = re.compile(
    r"auditor|fiscal de (tributos|rendas|receita)|fiscal (municipal|tributario|de tributos)|"
    r"tributari|fazendari|controle externo|controle interno|\biss\b|\bissqn\b|\bitbi\b|\biptu\b")

# Jurídica: procuradorias (procurador do município, do estado, advocacia pública)
RE_JURIDICA_ORGAO = re.compile(r"procuradoria|advocacia geral|advocacia-geral")
RE_JURIDICA_OBJETO = re.compile(r"procurador|advogado publico|advogado municipal")

TRILHAS = {
    "rede_federal": "Rede Federal de EPCT",
    "fiscal_controle": "Fiscal e controle",
    "juridica": "Jurídica (procuradorias)",
    "universidade_federal": "Universidade federal (só medição)",
}


def trilhas(razao: str, unidade: str = "", objeto: str = "") -> list[str]:
    """As trilhas da publicação, em ordem fixa; [] se nenhuma."""
    orgao, obj = _plano(f"{razao} {unidade}"), _plano(objeto)
    saida = []
    if RE_REDE_FEDERAL.search(orgao):
        saida.append("rede_federal")
    elif RE_UNIVERSIDADE_FEDERAL.search(orgao):
        saida.append("universidade_federal")
    if RE_FISCAL_ORGAO.search(orgao) or RE_FISCAL_OBJETO.search(obj):
        saida.append("fiscal_controle")
    if RE_JURIDICA_ORGAO.search(orgao) or RE_JURIDICA_OBJETO.search(obj):
        saida.append("juridica")
    return saida


# --- Áreas do filtro da home --------------------------------------------------
# Só exibição: a carreira do concurso (a que vai ao LexCorpus) continua sendo
# gravada pelo curador (ADR-0004). A chamada do radar nasce sem ela, e sem esta
# dedução ficaria fora do filtro. Pelo nome do órgão, a primeira que casar.
AREA_DO_ORGAO = [(area, re.compile(padrao)) for area, padrao in [
    ("controle", r"tribunal de contas|controladoria"),
    ("juridica", r"procuradoria|advocacia|defensoria|ministerio publico"),
    ("tribunais", r"tribunal|conselho nacional de justica|justica (federal|eleitoral|do trabalho)"),
    ("fiscal", r"fazenda|financas|receita (federal|estadual)|tributa|tesouro nacional"),
    ("policial", r"policia|penitenciari|bombeiro"),
    ("legislativa", r"\bcamara\b|assembleia legislativa|senado"),
    ("bancaria", r"\bbanco\b|caixa economica"),
    ("educacao", r"educacao|universidade|instituto federal|colegio pedro ii"),
    ("saude", r"saude|hospita"),
]]
RE_CONTROLE_OBJETO = re.compile(r"(?:auditor\w* )?(?:de |do )?controle (?:externo|interno)")
INSTITUTOS, UNIVERSIDADES = "institutos-federais", "universidades-federais"


def areas(nome: str, esfera: str, carreira: str = "", objeto: str = "") -> set[str]:
    """As áreas do filtro em que o concurso aparece: a carreira do curador ou,
    sem ela, a deduzida; e os grupos da Rede Federal e das universidades."""
    orgao, obj = _plano(nome), _plano(objeto)
    saida = {carreira} if carreira else set()
    if esfera == "federal":
        if RE_REDE_FEDERAL.search(orgao):
            saida.add(INSTITUTOS)
        elif "universidade" in orgao:            # UnB e Unilab não têm "federal" no nome
            saida.add(UNIVERSIDADES)
    if carreira:
        return saida
    do_orgao = next((area for area, padrao in AREA_DO_ORGAO if padrao.search(orgao)), None)
    if do_orgao:
        return saida | {do_orgao}
    if RE_CONTROLE_OBJETO.search(obj):
        saida.add("controle")
    if RE_FISCAL_OBJETO.search(RE_CONTROLE_OBJETO.sub("", obj)):
        saida.add("fiscal")
    if RE_JURIDICA_OBJETO.search(obj):
        saida.add("juridica")
    if not saida and esfera == "municipal":
        # prefeitura só entra no radar pelas trilhas fiscal e jurídica (ADR-0012), muitas vezes
        # pela unidade compradora (Finanças), que o sinal não guarda
        saida.add("fiscal")
    return saida
