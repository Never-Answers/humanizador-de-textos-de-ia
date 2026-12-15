#!/usr/bin/env python3
"""
lint_slop.py - Deterministic PT-BR AI-slop linter and post-revision verifier.

Designed as a pre-pass and optional post-revision check for LLM writing workflows,
flagging objective interface leaks, banned formulas, structural habits, and
register-specific heuristics without third-party dependencies.

Usage:
  python3 scripts/lint_slop.py path/to/text.md --mode geral
  cat text.txt | python3 scripts/lint_slop.py - --mode cotidiano --format json
  python3 scripts/lint_slop.py revised.md --mode tecnico --compare original.md --strict
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# ---------------------------------------------------------------------------
# Verb inflection helpers (PT-BR)
# ---------------------------------------------------------------------------


def _ar_verb(stem: str, *, allow_a: bool = True) -> str:
    present_a = "a[ms]?" if allow_a else "am"
    return (
        rf"{stem}(?:ar(?:á|ão|ia[ms]?|mos)?|ando|ad[oa]s?|ou|ei|"
        rf"ava[ms]?|ávamos|{present_a}|amos|e[ms]?|emos|asse[ms]?|ássemos)"
    )


def _car_verb(stem: str) -> str:
    return (
        rf"{stem}c(?:ar(?:á|ão|ia[ms]?|mos)?|ando|ad[oa]s?|ou|"
        rf"ava[ms]?|ávamos|a[ms]?|amos|asse[ms]?|ássemos)|"
        rf"{stem}qu(?:e[ms]?|ei|emos)"
    )


def _cedil_verb(stem: str) -> str:
    return (
        rf"{stem}ç(?:ar(?:á|ão|ia[ms]?|mos)?|ando|ad[oa]s?|ou|"
        rf"ava[ms]?|ávamos|a[ms]?|amos|asse[ms]?|ássemos)|"
        rf"{stem}c(?:e[ms]?|ei|emos)"
    )


# ---------------------------------------------------------------------------
# Pre-compiled pattern definitions
# ---------------------------------------------------------------------------

Rule = tuple[re.Pattern[str], str, str, str]  # (regex, severity, category, description)


def _compile_rules(
    specs: list[tuple[str, str, str, str]],
    flags: int = re.IGNORECASE,
) -> list[Rule]:
    return [(re.compile(pat, flags), sev, cat, desc) for pat, sev, cat, desc in specs]


INTERFACE_LEAK_RULES: list[Rule] = _compile_rules(
    [
        (
            r"(?:utm_source=(?:chatgpt\.com|openai|copilot\.com)|referrer=grok\.com)",
            "error",
            "leak",
            "Chatbot UTM/referrer parameter",
        ),
        (
            r"\x5bcite:\s*\d+(?:\s*,\s*\d+)*\x5d",
            "error",
            "leak",
            "Internal citation marker (bracketed cite tag)",
        ),
        (
            r"\[span_\d+\]\((?:start_span|end_span)\)",
            "error",
            "leak",
            "Internal span marker ([span_N])",
        ),
        (
            (
                r"(?:contentReference|oaicite|oai_citation|attributableIndex|"
                r"grok_card|grok_render_citation_card_json|ppl-ai-file-upload)"
            ),
            "error",
            "leak",
            "Internal model metadata",
        ),
        (
            r"turn\d+(?:search|image|news|file)\d+",
            "error",
            "leak",
            "Internal turn0search/image marker",
        ),
        (r"【\d+†[^】]*】", "error", "leak", "DeepSeek lenticular citation marker"),
        (r"\[attached_file:\d+\]", "error", "leak", "Internal attached_file tag"),
        (
            r":::(?:writing|écriture)\b",
            "error",
            "leak",
            "Internal :::writing delimiter",
        ),
        (r"\b\d{4}-XX-XX\b", "error", "leak", "Unfilled placeholder date (YYYY-XX-XX)"),
        (
            r"(?:INSERT_SOURCE_URL|PASTE_[A-Z0-9_]+_HERE)",
            "error",
            "leak",
            "Unfilled URL placeholder",
        ),
        (
            r"\[(?:Seu Nome|Inserir [^\]]+|Nome do [^\]]+|Sua Empresa|Data)\]",
            "error",
            "leak",
            "Unfilled template bracket field",
        ),
    ]
)

# Register-exempted verb keys for formal/technical writing
TECH_FORMAL_EXEMPT_VERBS: set[str] = {"fomentar", "aprimorar", "viabilizar"}
TECH_ONLY_EXEMPT_VERBS: set[str] = {"encapsular"}

CRUTCH_VERB_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("endereçar", re.compile(rf"\b(?:{_cedil_verb('endere')})\b", re.IGNORECASE)),
    ("alavancar", re.compile(rf"\b(?:{_car_verb('alavan')})\b", re.IGNORECASE)),
    (
        "mergulhar",
        re.compile(rf"\b{_ar_verb('mergulh')}(?:\s+fundo)?\b", re.IGNORECASE),
    ),
    (
        "desbloquear",
        re.compile(
            r"\bdesbloque(?:ar(?:á|ão|ia[ms]?|mos)?|ando|ad[oa]s?|ou|ei|ava[ms]?|ia[ms]?|io|ie[ms]?)\b",
            re.IGNORECASE,
        ),
    ),
    ("empoderar", re.compile(rf"\b{_ar_verb('empoder')}\b", re.IGNORECASE)),
    ("potencializar", re.compile(rf"\b{_ar_verb('potencializ')}\b", re.IGNORECASE)),
    ("impulsionar", re.compile(rf"\b{_ar_verb('impulsion')}\b", re.IGNORECASE)),
    ("fomentar", re.compile(rf"\b{_ar_verb('foment')}\b", re.IGNORECASE)),
    ("catalisar", re.compile(rf"\b{_ar_verb('catalis')}\b", re.IGNORECASE)),
    (
        "orquestrar",
        re.compile(rf"\b{_ar_verb('orquestr', allow_a=False)}\b", re.IGNORECASE),
    ),
    ("aprimorar", re.compile(rf"\b{_ar_verb('aprimor')}\b", re.IGNORECASE)),
    ("viabilizar", re.compile(rf"\b{_ar_verb('viabiliz')}\b", re.IGNORECASE)),
    ("elucidar", re.compile(rf"\b{_ar_verb('elucid')}\b", re.IGNORECASE)),
    ("desmistificar", re.compile(rf"\b(?:{_car_verb('desmistifi')})\b", re.IGNORECASE)),
    (
        "transcender",
        re.compile(
            r"\btranscend(?:er(?:á|ão|ia[ms]?|mos)?|endo|id[oa]s?|eu|i|ia[ms]?|e[ms]?|emos|a[ms]?|o|esse[ms]?)\b",
            re.IGNORECASE,
        ),
    ),
    ("encapsular", re.compile(rf"\b{_ar_verb('encapsul')}\b", re.IGNORECASE)),
    ("professar", re.compile(rf"\b{_ar_verb('profess')}\b", re.IGNORECASE)),
    ("ostentar", re.compile(rf"\b{_ar_verb('ostent')}\b", re.IGNORECASE)),
    ("angariar", re.compile(rf"\b{_ar_verb('angari')}\b", re.IGNORECASE)),
    ("turbinar", re.compile(rf"\b{_ar_verb('turbin')}\b", re.IGNORECASE)),
    ("revolucionar", re.compile(rf"\b{_ar_verb('revolucion')}\b", re.IGNORECASE)),
    (
        "realocar-se",
        re.compile(rf"\b(?:{_car_verb('realo')})(?:-se)?\b", re.IGNORECASE),
    ),
    (
        "empreender uma tentativa",
        re.compile(
            r"\bempreend(?:er|endo|eu|e[ms]?|emos)\s+uma\s+tentativa\b", re.IGNORECASE
        ),
    ),
]

LEXICON_RULES: list[Rule] = _compile_rules(
    [
        # Worn metaphors
        (r"\btapeçarias?\b", "warning", "metaphor", "Worn metaphor"),
        (
            r"\btestemunhos?\s+de\b",
            "warning",
            "metaphor",
            "Worn metaphor ('testemunho de')",
        ),
        (r"\bsinergias?\b", "warning", "metaphor", "Worn corporate metaphor"),
        (r"\bdivisores?\s+de\s+águas\b", "warning", "metaphor", "Worn metaphor"),
        (r"\bpontos?\s+de\s+virada\b", "warning", "metaphor", "Worn metaphor"),
        (r"\bpontos?\s+foca(?:l|is)\b", "warning", "metaphor", "Worn metaphor"),
        (
            r"\bpontos?\s+de\s+dor\b",
            "warning",
            "metaphor",
            "English calque ('pain points')",
        ),
        (r"\bpropostas?\s+de\s+valor\b", "warning", "metaphor", "Corporate cliché"),
        (
            r"\bimpactos?\s+duradouros?\b",
            "warning",
            "metaphor",
            "Inflated legacy phrase",
        ),
        (
            r"\bmarcas?\s+indeléve(?:l|is)\b",
            "warning",
            "metaphor",
            "Inflated legacy phrase",
        ),
        (
            r"\blegados?\s+duradouros?\b",
            "warning",
            "metaphor",
            "Inflated legacy phrase",
        ),
        (r"\buniverso\s+da\s+inovação\b", "warning", "metaphor", "Corporate cliché"),
        # Inflated adjectives
        (r"\bcrucia(?:l|is)\b", "warning", "adjective", "Inflated adjective"),
        (r"\bprimordia(?:l|is)\b", "warning", "adjective", "Inflated adjective"),
        (r"\bindispensáve(?:l|is)\b", "warning", "adjective", "Inflated adjective"),
        (r"\bimperativ[oa]s?\b", "warning", "adjective", "Inflated adjective"),
        (r"\bmultifacetad[oa]s?\b", "warning", "adjective", "Inflated adjective"),
        (r"\bnuanciad[oa]s?\b", "warning", "adjective", "Inflated adjective"),
        (r"\bdisruptiv[oa]s?\b", "warning", "adjective", "Inflated adjective"),
        (r"\brevolucionári[oa]s?\b", "warning", "adjective", "Inflated adjective"),
        (r"\bsem\s+precedentes\b", "warning", "adjective", "Inflated modifier"),
        (r"\bincomparáve(?:l|is)\b", "warning", "adjective", "Inflated adjective"),
        (r"\binestimáve(?:l|is)\b", "warning", "adjective", "Inflated adjective"),
        (r"\bsinérgic[oa]s?\b", "warning", "adjective", "Inflated adjective"),
        (r"\bholístic[oa]s?\b", "warning", "adjective", "Inflated adjective"),
        (r"\bsem\s+atritos?\b", "warning", "adjective", "English calque ('seamless')"),
        (
            r"\bem\s+constante\s+evolução\b",
            "warning",
            "adjective",
            "Vague filler phrase",
        ),
        # Lusitanisms (PT-PT terms outside PT-BR)
        (r"\bfactos?\b", "error", "lusitanism", "PT-PT spelling ('facto')"),
        (
            r"\b(?:a|as|uma|umas|da|das|na|nas|pela|pelas|esta|essa|nossa|sua|minha)\s+equipas?\b",
            "error",
            "lusitanism",
            "PT-PT noun ('equipa')",
        ),
        (
            r"\butilizador(?:es|a|as)?\b",
            "error",
            "lusitanism",
            "PT-PT term ('utilizador')",
        ),
        (r"\bficheiros?\b", "error", "lusitanism", "PT-PT term ('ficheiro')"),
        (r"\becrãs?\b", "error", "lusitanism", "PT-PT term ('ecrã')"),
        (r"\btelemóve(?:l|is)\b", "error", "lusitanism", "PT-PT term ('telemóvel')"),
        (r"\bautocarros?\b", "error", "lusitanism", "PT-PT term ('autocarro')"),
        (r"\bcomboios?\b", "error", "lusitanism", "PT-PT term ('comboio')"),
        (r"\bconnosco\b", "error", "lusitanism", "PT-PT spelling ('connosco')"),
        (
            r"\bdescarreg(?:ar|ando|ad[oa]s?|ou|ue[ms]?)\s+(?:o\s+|um\s+|os\s+)?(?:arquivo|ficheiro|app|aplicativo|software|programa|pdf|imagem)\b",
            "error",
            "lusitanism",
            "PT-PT tech verb ('descarregar' for download)",
        ),
        (
            (
                r"\b(?:estou|estás|está|estamos|estão|estava|estavam|estávamos|esteja|estejam)\s+a\s+"
                r"(?:ver|ir|dar|pôr|fazer|dizer|escrever|falar|pensar|trabalhar|tentar|procurar|"
                r"acontecer|desenvolver|criar|usar|utilizar|buscar|analisar|avaliar|"
                r"[a-záéíóúâêôãõç]{4,}(?:ar|er|ir))\b"
            ),
            "warning",
            "lusitanism",
            "PT-PT periphrastic progressive ('estar a + infinitivo')",
        ),
    ]
)

FORMULA_RULES: list[Rule] = _compile_rules(
    [
        # Objective template/assistant formulas (errors)
        (
            r"\bnão\s+(?:é|são|se\s+trata)\s+(?:apenas|só|simplesmente)\s+(?:de\s+)?[^,.!?;\n]{2,65},\s*(?:mas\s+(?:também\s+|sim\s+)?|é\s+|são\s+)",
            "error",
            "formula",
            "Negative parallelism template ('não é apenas X, é Y')",
        ),
        (
            r"\b(?:mais|longe)\s+do\s+que\s+[^,.!?;\n]{2,55},\s*(?:é|são|trata-se\s+de)\b",
            "error",
            "formula",
            "Negative parallelism template ('mais/longe do que X, é Y')",
        ),
        (
            r"\blonge\s+de\s+ser\s+[^,.!?;\n]{2,55},\s*(?:é|são|trata-se\s+de)\b",
            "error",
            "formula",
            "Negative parallelism template ('longe de ser X, é Y')",
        ),
        (
            r"\bcomo\s+(?:uma\s+ia|modelo\s+de\s+linguagem)\b",
            "error",
            "assistant",
            "AI self-reference",
        ),
        (
            r"\b(?:excelente\s+pergunta|ótimo\s+ponto|você\s+tem\s+toda\s+a\s+razão|ficarei\s+feliz\s+em)\b",
            "error",
            "assistant",
            "Chatbot sycophancy",
        ),
        (
            r"\b(?:aqui\s+está\s+(?:o\s+texto|a\s+versão|uma\s+proposta)|a\s+seguir,\s+apresento|abaixo\s+você\s+encontra)\b",
            "error",
            "assistant",
            "Mechanical delivery announcement",
        ),
        # Heuristic formulas (warnings)
        (
            (
                r"\bnão\s+(?:é|são|se\s+trata\s+de)\s+(?!(?:apenas|só|simplesmente)\b)"
                r"[^,.!?;:—–\n]{3,55}(?:,\s*(?:mas\s+(?:sim\s+)?|e\s+sim\s+)?|[—–]\s*|\.\s+)"
                r"(?:é|são|trata-se\s+de)\b"
            ),
            "warning",
            "formula",
            "Direct negative parallelism ('não é X, é Y')",
        ),
        (
            r"\b(?:vale\s+(?:ressaltar|destacar)|é\s+(?:importante|válido)\s+(?:notar|lembrar|entender|destacar|levar\s+em\s+consideração)|cabe\s+salientar|convém\s+observar)\s+que\b",
            "warning",
            "formula",
            "Lecture cliché ('vale ressaltar/é importante notar que')",
        ),
        (
            r"\b(?:no\s+mundo\s+atual|num\s+mundo\s+cada\s+vez\s+mais|em\s+um\s+mundo\s+cada\s+vez\s+mais|na\s+era\s+(?:digital|da\s+informação)|no\s+cenário\s+atual)\b",
            "warning",
            "formula",
            "Generic epoch/scenario opener",
        ),
        (
            r"\bvamos\s+(?:mergulhar|explorar|destrinchar)\b",
            "warning",
            "formula",
            "Documentary opener ('vamos mergulhar/explorar')",
        ),
        (
            r"\b(?:em\s+conclusão|em\s+suma|em\s+resumo|em\s+poucas\s+palavras|sem\s+mais\s+delongas)\s*,",
            "warning",
            "formula",
            "Mechanical transition or closing",
        ),
        (
            r"\b(?:conclui-se\s+que|dessa\s+forma,\s+fica\s+evidente\s+que|portanto,\s+é\s+fundamental)\b",
            "warning",
            "formula",
            "Formulaic essay closing",
        ),
        (
            r"\b(?:espero\s+que\s+(?:esta\s+mensagem\s+o\s+encontre\s+bem|isso\s+ajude)|fico\s+à\s+disposição|não\s+hesite\s+em\s+entrar\s+em\s+contato)\b",
            "warning",
            "formula",
            "Generic email/support closing",
        ),
        (
            r"\benquanto\s+(?:gestor|líder|profissional|especialista|desenvolvedor|engenheir[oa]|escritor[a]?|autor[a]?|professor[a]?|educador[a]?|consultor[a]?|analista)\b",
            "warning",
            "syntax",
            "Improper use of 'enquanto' meaning 'como'",
        ),
        (
            r"\b(?:serve\s+como|atua\s+como|ergue-se\s+como)\s+(?:um|uma)\b",
            "warning",
            "syntax",
            "Artificial copula avoidance ('serve/atua como um')",
        ),
        (
            r"\b(?:especialistas|observadores|alguns\s+críticos|várias\s+fontes|relatórios\s+do\s+setor)\s+(?:argumentam|apontam|citam|citaram|sugerem|afirmam|destacam|indicam)\b",
            "warning",
            "weasel",
            "Vague attribution (weasel words)",
        ),
        (
            r"(?:^|\s)(?:segue\s+o\s+fio|fio:|thread:)\b",
            "warning",
            "social",
            "Social media thread crutch",
        ),
        # Corrective framing and emptied formulas
        (
            r"\bem\s+vez\s+de\s+[^\n,.;:!?]{2,60}",
            "warning",
            "formula",
            "Corrective framing ('Y em vez de X'; say what it is directly)",
        ),
        (
            r"\ba\s+verdade\s+é\s+que\b",
            "warning",
            "formula",
            "Mechanical insistence opener ('A verdade é que')",
        ),
        (
            r"\bo\s+segredo\s+está\s+em\b",
            "warning",
            "formula",
            "Gimmick opener ('O segredo está em')",
        ),
        (
            r"\ba\s+questão\s+é\s+simples\b",
            "warning",
            "formula",
            "Gimmick opener ('A questão é simples')",
        ),
        (
            r"\bpode[- ]se\s+dizer\s+que\b",
            "warning",
            "formula",
            "Hedge formula ('pode-se dizer que')",
        ),
        (
            r"\b(?:isso|e\s+isso)\s+muda\s+tudo\b",
            "warning",
            "formula",
            "Inflated payoff line ('isso muda tudo')",
        ),
        (
            r"\blevar\s+para\s+o\s+próximo\s+nível\b",
            "warning",
            "formula",
            "Marketing payoff line ('levar para o próximo nível')",
        ),
        (
            r"\bconstru(?:ir|ói|em)\s+(?:pontes?|ligações?)\b",
            "warning",
            "metaphor",
            "Worn bridge metaphor ('construir pontes')",
        ),
        (
            r"\babr(?:ir|e|em|a)\s+novas?\s+portas?\b",
            "warning",
            "metaphor",
            "Worn optimism metaphor ('abrir novas portas')",
        ),
        (
            r"\bfa(?:zer|ça|z)\s+a\s+diferença\b",
            "warning",
            "formula",
            "Generic purpose claim ('fazer a diferença')",
        ),
        (
            r"\bpreencher\s+a\s+lacuna\b",
            "warning",
            "metaphor",
            "Template metaphor ('preencher a lacuna')",
        ),
        (
            r"\bapesar\s+do\s+fato\s+de\s+que\b",
            "warning",
            "formula",
            "Circumlocution ('apesar do fato de que')",
        ),
        (
            r"\b(?:curiosamente|notavelmente|efetivamente)\s*,",
            "warning",
            "formula",
            "Mechanical discourse marker ('curiosamente,', 'notavelmente,')",
        ),
        (
            r"\b(?:isso\s+significa\s+que|isso\s+quer\s+dizer\s+que)\b",
            "warning",
            "formula",
            "Mechanical reformulation ('isso significa que')",
        ),
        (
            r"\buma\s+an[aá]lise\s+aprofundada\b",
            "warning",
            "formula",
            "Documentary opener ('uma análise aprofundada de')",
        ),
        (
            r"\bem\s+conexão\s+com\b|\bem\s+associa(?:ção|da)\s+com\b",
            "warning",
            "weasel",
            "Vague connection ('em conexão/associação com')",
        ),
        (
            r"\bconectad[oa]\s+a\b|\bassociad[oa]\s+a\b|\bligad[oa]\s+a\b",
            "warning",
            "weasel",
            "Vague connection ('conectado/associado/ligado a')",
        ),
    ]
)

CHATBOT_OPENER_RE = re.compile(
    r"^(?:com\s+certeza|certamente|absolutamente|claro|sem\s+dúvida)\s*[,!]",
    re.IGNORECASE,
)

CREDENTIAL_OPENER_RE = re.compile(
    r"^como\s+(?:um[a]?\s+)?(?:gestor|líder|profissional|especialista|"
    r"desenvolvedor|engenheir[oa]|escritor[a]?|autor[a]?|professor[a]?|educador[a]?|"
    r"pesquisador[a]?|consultor[a]?|analista|designer|arquiteto|jornalista|advogad[oa]|médic[oa])[a-z]*\s*,",
    re.IGNORECASE,
)

CREATIVE_CLICHE_RULES: list[Rule] = _compile_rules(
    [
        (
            r"\bsua\s+jornada\s+estava\s+apenas\s+começando\b",
            "warning",
            "creative_cliche",
            "Narrative cliché",
        ),
        (
            r"\bo\s+destino\s+tinha\s+outros\s+planos\b",
            "warning",
            "creative_cliche",
            "Narrative cliché",
        ),
        (
            r"\bmal\s+sabia\s+(?:ele|ela)\s+que\b",
            "warning",
            "creative_cliche",
            "Predictive structural spoiler",
        ),
        (
            r"\be\s+foi\s+assim\s+que\s+tudo\s+começou\b",
            "warning",
            "creative_cliche",
            "Predictive structural spoiler",
        ),
        (
            r"\b(?:seu\s+coração\s+disparou|frio\s+na\s+espinha|nó\s+(?:se\s+formou\s+)?(?:em\s+sua|na)\s+garganta)\b",
            "warning",
            "creative_cliche",
            "Cliché emotional reaction (show, don't tell)",
        ),
        (
            r"\b(?:sorriso\s+fascinante|aura\s+misteriosa|silêncio\s+sepulcral)\b",
            "warning",
            "creative_cliche",
            "Empty atmospheric adjective",
        ),
        (
            r"\bo\s+sorriso\s+não\s+alcançou\s+(?:os|seus)\s+olhos\b",
            "warning",
            "creative_cliche",
            "Creative writing cliché",
        ),
        (
            r"\bsoltou\s+um\s+suspiro\s+que\s+não\s+sabia\s+estar\s+prendendo\b",
            "warning",
            "creative_cliche",
            "Creative writing cliché",
        ),
        (
            r"\bsentimento\s+inexplicável\s+tomou\s+conta\b",
            "warning",
            "creative_cliche",
            "Generic emotion phrasing",
        ),
        (
            r"\ba\s+energia\s+no\s+ar\s+era\s+palpável\b",
            "warning",
            "creative_cliche",
            "Generic atmosphere phrasing",
        ),
    ]
)

TRAILING_GERUND_RE = re.compile(
    r",\s+(?:garantindo|promovendo|impulsionando|destacando|sublinhando|"
    r"enfatizando|refletindo|simbolizando|contribuindo|fomentando|"
    r"cultivando|aprimorando|assegurando|proporcionando|fortalecendo|"
    r"elevando|consolidando)\b[^.!?]{0,140}[.!?]",
    re.IGNORECASE,
)

BUREAUCRATIC_CONNECTIVE_RE = re.compile(
    r"^(?:além\s+disso|ademais|outrossim|nesse\s+sentido|nesse\s+contexto|"
    r"diante\s+dess[ea]\s+cenário|diante\s+disso|por\s+conseguinte|"
    r"contudo,\s+vale\s+lembrar|no\s+entanto,\s+é\s+importante|"
    r"de\s+forma\s+geral|em\s+outras\s+palavras|primeiramente|"
    r"em\s+segundo\s+lugar|por\s+último)\b",
    re.IGNORECASE,
)

SOLEMN_CONNECTIVE_RE = re.compile(
    r"\b(?:ademais|outrossim|por\s+conseguinte|nesse\s+sentido|diante\s+dess[ea]\s+cenário|no\s+tocante\s+a)\b",
    re.IGNORECASE,
)

INFORMAL_CONTRACTION_RE = re.compile(
    r"\b(?:pra|pro|pras|pros|tá|tô|né|vc|vcs)\b", re.IGNORECASE
)

EMOJI_RE = re.compile(
    "["
    "\U0001f300-\U0001f9ff"
    "\U0001fa00-\U0001faff"
    "\u2600-\u26ff"
    "\u2700-\u27bf"
    "\u2b50"  # star commonly used as emoji/bullet
    "\U0001f3fb-\U0001f3ff"  # skin tone modifiers
    "]+",
    flags=re.UNICODE,
)

COMMA_ETC_RE = re.compile(r",\s*etc\.", re.IGNORECASE)
HASHTAG_RE = re.compile(r"(?:^|\s)(#[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-z0-9_À-ÖØ-öø-ÿ]{1,})\b")
INLINE_BOLD_RE = re.compile(r"\*\*[^*\n]{2,80}\*\*")
BOLD_LABEL_ITEM_RE = re.compile(r"^\*\*[^*]{1,60}(?::\*\*|\*\*\s*(?::|—|–|-))")
ELLIPSIS_RE = re.compile(r"\.\.\.|…")
WORD_RE = re.compile(r"\b[\wÀ-ÖØ-öø-ÿ-]+\b")
MENTE_WORD_RE = re.compile(r"\b([a-záéíóúâêôãõç]{4,}mente)\b", re.IGNORECASE)

INLINE_CODE_RE = re.compile(r"(`+)([^`\n]+?)\1")
MARKDOWN_LINK_RE = re.compile(r"\[[^\]]*\]\((https?://[^)\s]+)\)")
BARE_URL_RE = re.compile(r"(?<!\()https?://[^\s<>)\"']+")
SALIENT_NUMBER_RE = re.compile(
    r"(?<!\w)(?:R\$\s*\d+(?:[.,]\d+)*|\d+(?:[.,]\d+)+\s*%?|\d{2,}\s*%?|\d+\s*%)(?!\w)"
)

# Common non-adverb PT-BR words ending in '-mente'
NON_ADVERB_MENTE: set[str] = {
    "mente",
    "semente",
    "demente",
    "clemente",
    "inclemente",
    "veemente",
    "dormente",
    "tormente",
    "aumente",
    "argumente",
    "implemente",
    "comente",
    "lamente",
    "fomente",
    "alimente",
    "experimente",
    "fundamente",
    "documente",
    "instrumente",
    "regulamente",
    "complemente",
    "suplemente",
    "movimente",
    "pavimente",
    "ornamente",
    "atormente",
    "fermente",
    "segmente",
    "fragmente",
    "cimente",
    "desmente",
    "remente",
    "presentemente",
}

# PT-BR function words excluded from Title Case checks
PT_TITLE_STOPWORDS: set[str] = {
    "para",
    "como",
    "sobre",
    "entre",
    "pelo",
    "pela",
    "pelos",
    "pelas",
    "contra",
    "desde",
    "após",
    "antes",
    "onde",
    "quando",
    "porque",
    "mais",
    "menos",
    "muito",
    "cada",
    "toda",
    "todo",
    "todas",
    "todos",
    "seus",
    "suas",
    "esse",
    "essa",
    "este",
    "esta",
    "isso",
    "isto",
    "numa",
    "numas",
    "neste",
    "nesta",
    "nesse",
    "nessa",
    "qual",
    "quais",
    "quem",
    "cujo",
    "cuja",
    "sempre",
    "nunca",
    "ainda",
    "apenas",
    "também",
    "mesmo",
    "mesma",
    "outro",
    "outra",
    "outros",
    "outras",
    "aqui",
    "enquanto",
    "durante",
    "através",
    "segundo",
    "mediante",
    "além",
    "disso",
    "deste",
    "desta",
}

ABBREV_DOT_RE = re.compile(
    r"\b(?:Dr|Dra|Sr|Sra|Srta|Prof|Profa|Ex|etc|ex|art|inc|par|cap|pág|vol|núm|"
    r"tel|obs|fig|tab|vs|cf|Av|Ltda|Cia|p\.\s*ex|et\s+al)\.",
    re.IGNORECASE,
)

TRACKING_QUERY_PARAMS: set[str] = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "referrer",
}

# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass
class Issue:
    line: int | None
    severity: str  # "error" | "warning"
    category: str
    detail: str
    snippet: str = ""

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "line": self.line,
            "severity": self.severity,
            "category": self.category,
            "detail": self.detail,
        }
        if self.snippet:
            data["snippet"] = self.snippet
        return data


@dataclass
class Paragraph:
    text: str
    masked_text: str
    line_spans: list[tuple[int, int, int]]  # (start_offset, end_offset, line_no)
    is_dialogue: bool = False

    @property
    def start_line(self) -> int:
        return self.line_spans[0][2]

    def offset_to_line(self, offset: int) -> int:
        for start, end, line_no in self.line_spans:
            if start <= offset <= end:
                return line_no
        return self.line_spans[-1][2]


@dataclass
class Heading:
    line: int
    level: int
    text: str


@dataclass
class ListItem:
    line: int
    text: str
    masked_text: str


@dataclass
class ParsedDoc:
    raw_lines: list[str]
    non_code_lines: list[tuple[int, str]] = field(default_factory=list)
    paragraphs: list[Paragraph] = field(default_factory=list)
    headings: list[Heading] = field(default_factory=list)
    list_blocks: list[list[ListItem]] = field(default_factory=list)
    hr_lines: list[int] = field(default_factory=list)
    code_blocks: list[str] = field(default_factory=list)
    urls: list[str] = field(default_factory=list)
    salient_numbers: list[str] = field(default_factory=list)
    has_raw_markdown: bool = False


# ---------------------------------------------------------------------------
# Markdown parsing and masking helpers
# ---------------------------------------------------------------------------


def make_snippet(text: str, start: int, end: int, radius: int = 36) -> str:
    clean = re.sub(r"\s+", " ", text)
    s = max(0, start - radius)
    e = min(len(clean), end + radius)
    chunk = clean[s:e].strip()
    prefix = "..." if s > 0 else ""
    suffix = "..." if e < len(clean) else ""
    return f"{prefix}{chunk}{suffix}"


def mask_inline_artifacts(text: str) -> str:
    """Replace inline code and URLs with equal-length spaces to preserve offsets."""
    chars = list(text)
    for pat in (INLINE_CODE_RE, BARE_URL_RE):
        for m in pat.finditer(text):
            for i in range(m.start(), m.end()):
                chars[i] = " "
    for m in MARKDOWN_LINK_RE.finditer(text):
        for i in range(m.start(1), m.end(1)):
            chars[i] = " "
    return "".join(chars)


def _extract_urls(text: str) -> list[str]:
    urls: list[str] = []
    for m in MARKDOWN_LINK_RE.finditer(text):
        urls.append(m.group(1))
    for m in BARE_URL_RE.finditer(text):
        urls.append(m.group(0).rstrip(".,;:!?"))
    return urls


def _url_parts(url: str) -> tuple[str, str, str, tuple[tuple[str, str], ...], str]:
    """Split a URL into comparable parts, dropping tracking query params."""
    parts = urlsplit(url)
    kept = [
        (k.lower(), v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if k.lower() not in TRACKING_QUERY_PARAMS
    ]
    return (
        parts.scheme.lower(),
        parts.netloc.lower(),
        parts.path,
        tuple(kept),
        parts.fragment,
    )


def _url_matches(orig_parts: tuple, rev_parts: tuple) -> bool:
    """A revised URL preserves its original when scheme/host/path/fragment match
    and the remaining query is a subset of the original (params may be dropped,
    never altered or invented)."""
    o_scheme, o_net, o_path, o_q, o_frag = orig_parts
    r_scheme, r_net, r_path, r_q, r_frag = rev_parts
    if (o_scheme, o_net, o_path, o_frag) != (r_scheme, r_net, r_path, r_frag):
        return False
    return Counter(r_q) <= Counter(o_q)


def _url_render(parts: tuple) -> str:
    scheme, net, path, kept, frag = parts
    return urlunsplit((scheme, net, path, urlencode(list(kept)), frag))


def _find_yaml_frontmatter_end(lines: list[str]) -> int | None:
    """Return closing delimiter index only when leading '---' encloses valid YAML."""
    if not lines or lines[0].strip() != "---":
        return None
    has_kv = False
    for idx in range(1, len(lines)):
        stripped = lines[idx].strip()
        if stripped in {"---", "..."}:
            return idx if has_kv else None
        if not stripped or stripped.startswith("#"):
            continue
        if re.match(r"^[A-Za-z0-9_.-]+\s*:", lines[idx]):
            has_kv = True
            continue
        if lines[idx].startswith((" ", "\t")) or stripped.startswith("- "):
            continue
        return None
    return None


def _build_paragraph(lines: list[tuple[int, str]]) -> Paragraph:
    parts: list[str] = []
    spans: list[tuple[int, int, int]] = []
    cursor = 0
    for line_no, raw in lines:
        piece = raw.strip()
        if parts:
            cursor += 1  # space separator
        start = cursor
        end = start + len(piece)
        parts.append(piece)
        spans.append((start, end, line_no))
        cursor = end
    joined = " ".join(parts)
    masked = mask_inline_artifacts(joined)
    first_stripped = lines[0][1].lstrip()
    is_dialogue = first_stripped.startswith(("—", "–"))
    return Paragraph(
        text=joined, masked_text=masked, line_spans=spans, is_dialogue=is_dialogue
    )


def parse_markdown(text: str) -> ParsedDoc:
    normalized = unicodedata.normalize("NFC", text)
    raw_lines = normalized.splitlines()
    doc = ParsedDoc(raw_lines=raw_lines)

    start_idx = 0
    fm_end = _find_yaml_frontmatter_end(raw_lines)
    if fm_end is not None:
        start_idx = fm_end + 1

    in_fence = False
    fence_char = ""
    fence_len = 0
    current_code: list[str] = []
    current_prose: list[tuple[int, str]] = []
    current_list: list[ListItem] = []

    def flush_prose() -> None:
        if current_prose:
            doc.paragraphs.append(_build_paragraph(current_prose))
            current_prose.clear()

    def flush_list() -> None:
        if current_list:
            doc.list_blocks.append(list(current_list))
            current_list.clear()

    for idx in range(start_idx, len(raw_lines)):
        line_no = idx + 1
        line = raw_lines[idx]
        stripped = line.strip()

        if in_fence:
            close_pat = rf"^\s{{0,3}}{re.escape(fence_char)}{{{fence_len},}}\s*$"
            if re.match(close_pat, line):
                doc.code_blocks.append("\n".join(current_code))
                current_code.clear()
                in_fence = False
            else:
                current_code.append(line)
            continue

        fence_match = re.match(r"^\s{0,3}(`{3,}|~{3,})(.*)$", line)
        if fence_match and not (
            fence_match.group(1).startswith("`") and "`" in fence_match.group(2)
        ):
            flush_prose()
            flush_list()
            in_fence = True
            fence_char = fence_match.group(1)[0]
            fence_len = len(fence_match.group(1))
            doc.has_raw_markdown = True
            continue

        doc.non_code_lines.append((line_no, line))
        doc.urls.extend(_extract_urls(line))

        if not stripped:
            flush_prose()
            flush_list()
            continue

        if re.match(r"^(?:---+|\*\*\*+|___+)$", stripped):
            flush_prose()
            flush_list()
            doc.hr_lines.append(line_no)
            doc.has_raw_markdown = True
            continue

        heading_match = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", stripped)
        if heading_match:
            flush_prose()
            flush_list()
            doc.headings.append(
                Heading(
                    line=line_no,
                    level=len(heading_match.group(1)),
                    text=heading_match.group(2),
                )
            )
            doc.has_raw_markdown = True
            continue

        if stripped.startswith(">"):
            flush_prose()
            flush_list()
            doc.has_raw_markdown = True
            continue

        list_match = re.match(r"^\s*(?:[-*+]|\d+[.)])\s+(.+)$", line)
        if list_match:
            flush_prose()
            item_text = list_match.group(1).strip()
            current_list.append(
                ListItem(
                    line=line_no,
                    text=item_text,
                    masked_text=mask_inline_artifacts(item_text),
                )
            )
            doc.has_raw_markdown = True
            continue

        if current_list and line.startswith(("  ", "\t")):
            prev = current_list[-1]
            combined = f"{prev.text} {stripped}"
            current_list[-1] = ListItem(
                line=prev.line,
                text=combined,
                masked_text=mask_inline_artifacts(combined),
            )
            continue

        flush_list()
        if INLINE_BOLD_RE.search(line) or INLINE_CODE_RE.search(line):
            doc.has_raw_markdown = True
        current_prose.append((line_no, line))

    flush_prose()
    flush_list()

    for para in doc.paragraphs:
        doc.salient_numbers.extend(
            re.sub(r"\s+", "", m.group(0))
            for m in SALIENT_NUMBER_RE.finditer(para.masked_text)
        )
    for block in doc.list_blocks:
        for item in block:
            doc.salient_numbers.extend(
                re.sub(r"\s+", "", m.group(0))
                for m in SALIENT_NUMBER_RE.finditer(item.masked_text)
            )

    return doc


# ---------------------------------------------------------------------------
# Linguistic heuristics
# ---------------------------------------------------------------------------


def split_sentences(text: str) -> list[str]:
    clean = re.sub(r"\s+", " ", text).strip()
    if not clean:
        return []
    # Protect common PT-BR abbreviations and single-letter initials from splitting
    sentinel = "\ue000"
    protected = ABBREV_DOT_RE.sub(lambda m: m.group(0).replace(".", sentinel), clean)
    protected = re.sub(r"\b([A-ZÁÉÍÓÚÂÊÔÃÕÇ])\.", rf"\1{sentinel}", protected)
    parts = re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ\"“—–])", protected)
    return [p.replace(sentinel, ".").strip() for p in parts if p.strip()]


def is_title_case(heading: str) -> bool:
    tokens = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ]+", heading)
    if len(tokens) < 4:
        return False
    # Skip word 0 (normal Sentence Case capitalizes the first word)
    content_after_first: list[tuple[int, str]] = []
    for idx, tok in enumerate(tokens[1:], start=1):
        if tok.isupper() and len(tok) >= 2:
            continue
        if len(tok) < 4 or tok.lower() in PT_TITLE_STOPWORDS:
            continue
        content_after_first.append((idx, tok))

    if len(content_after_first) < 2:
        return False
    cap_items = [(idx, tok) for idx, tok in content_after_first if tok[0].isupper()]
    ratio = len(cap_items) / len(content_after_first)
    if len(cap_items) >= 3 and ratio >= 0.8:
        return True
    # Avoid false positives on two adjacent proper nouns (e.g., "Porto Alegre")
    return bool(
        len(cap_items) == 2 and ratio == 1.0 and cap_items[1][0] - cap_items[0][0] > 1
    )


# ---------------------------------------------------------------------------
# Core analysis
# ---------------------------------------------------------------------------


def analyze_text(text: str, mode: str = "geral") -> dict[str, Any]:
    doc = parse_markdown(text)
    issues: list[Issue] = []

    def add(
        line: int | None, severity: str, category: str, detail: str, snippet: str = ""
    ) -> None:
        issues.append(
            Issue(
                line=line,
                severity=severity,
                category=category,
                detail=detail,
                snippet=snippet,
            )
        )

    # 1. Raw-line checks (interface leaks and emojis, including inside quotes/URLs)
    all_hashtags: list[tuple[int, str]] = []
    for line_no, raw_line in doc.non_code_lines:
        for regex, sev, cat, desc in INTERFACE_LEAK_RULES:
            for m in regex.finditer(raw_line):
                add(line_no, sev, cat, desc, make_snippet(raw_line, m.start(), m.end()))

        for m in EMOJI_RE.finditer(raw_line):
            add(
                line_no,
                "error",
                "formatting",
                "Emoji detected",
                make_snippet(raw_line, m.start(), m.end()),
            )

        for m in HASHTAG_RE.finditer(raw_line):
            all_hashtags.append((line_no, m.group(1)))

    if len(all_hashtags) > 2:
        add(
            all_hashtags[0][0],
            "warning",
            "social",
            f"Excessive hashtags ({len(all_hashtags)} found; max 2)",
            " ".join(tag for _, tag in all_hashtags[:5]),
        )

    # 2. Headings check
    for heading in doc.headings:
        if is_title_case(heading.text):
            add(
                heading.line,
                "warning",
                "formatting",
                "Heading uses English Title Case",
                heading.text[:90],
            )

    # 3. Structural list and horizontal-rule checks
    if len(doc.hr_lines) >= 2:
        add(
            doc.hr_lines[0],
            "warning",
            "formatting",
            f"Multiple horizontal rules between sections ({len(doc.hr_lines)} occurrences)",
        )

    list_word_count = 0
    for block in doc.list_blocks:
        if len(block) > 5:
            add(
                block[0].line,
                "warning",
                "structure",
                f"Long list with {len(block)} items (prefer <= 5 or prose)",
            )
        bold_items = [item for item in block if BOLD_LABEL_ITEM_RE.match(item.text)]
        if len(bold_items) >= 2:
            add(
                bold_items[0].line,
                "warning",
                "structure",
                f"Contiguous list with bold-label pattern ({len(bold_items)}/{len(block)} items)",
                bold_items[0].text[:80],
            )
        for item in block:
            list_word_count += len(WORD_RE.findall(item.masked_text))

    # 4. Paragraph-level lexical, formula, syntax, and rhythm checks
    prose_word_count = 0
    all_sentences: list[str] = []
    bureaucratic_openers: list[tuple[int, str]] = []
    inline_bold_count = 0
    rhythm_warnings = 0

    # Combine paragraphs and list items for lexical/formula scans
    scan_units: list[tuple[str, str, Any, bool, bool]] = []
    # Tuple: (raw_text, masked_text, line_resolver, is_prose, is_first_prose)
    for idx, para in enumerate(doc.paragraphs):
        scan_units.append(
            (para.text, para.masked_text, para.offset_to_line, True, idx == 0)
        )
    for block in doc.list_blocks:
        for item in block:
            scan_units.append(
                (
                    item.text,
                    item.masked_text,
                    lambda _off, ln=item.line: ln,
                    False,
                    False,
                )
            )

    for raw_unit, masked_unit, resolve_line, is_prose, is_first_prose in scan_units:
        if is_prose:
            prose_word_count += len(WORD_RE.findall(masked_unit))
            inline_bold_count += len(INLINE_BOLD_RE.findall(raw_unit))

        # Crutch verbs (calibrated by mode)
        for verb_key, regex in CRUTCH_VERB_PATTERNS:
            if mode in {"formal", "tecnico"} and verb_key in TECH_FORMAL_EXEMPT_VERBS:
                continue
            if mode == "tecnico" and verb_key in TECH_ONLY_EXEMPT_VERBS:
                continue
            for m in regex.finditer(masked_unit):
                add(
                    resolve_line(m.start()),
                    "warning",
                    "crutch_verb",
                    f"Crutch verb '{m.group(0)}' ({verb_key})",
                    make_snippet(raw_unit, m.start(), m.end()),
                )

        # Lexicon rules (metaphors, adjectives, lusitanisms)
        for regex, sev, cat, desc in LEXICON_RULES:
            for m in regex.finditer(masked_unit):
                add(
                    resolve_line(m.start()),
                    sev,
                    cat,
                    f"{desc}: '{m.group(0)}'",
                    make_snippet(raw_unit, m.start(), m.end()),
                )

        # Formula rules
        for regex, sev, cat, desc in FORMULA_RULES:
            for m in regex.finditer(masked_unit):
                add(
                    resolve_line(m.start()),
                    sev,
                    cat,
                    desc,
                    make_snippet(raw_unit, m.start(), m.end()),
                )

        # Chatbot sycophantic opener (error on opening paragraph, warning elsewhere)
        m_opener = CHATBOT_OPENER_RE.match(masked_unit)
        if m_opener:
            add(
                resolve_line(m_opener.start()),
                "error" if is_first_prose else "warning",
                "assistant",
                "Sycophantic chatbot opener",
                make_snippet(raw_unit, m_opener.start(), m_opener.end()),
            )

        # Credential opener
        m_cred = CREDENTIAL_OPENER_RE.match(masked_unit)
        if m_cred:
            add(
                resolve_line(m_cred.start()),
                "warning",
                "formula",
                "Credential-style opener ('Como [papel], ...')",
                make_snippet(raw_unit, m_cred.start(), m_cred.end()),
            )

        # Creative clichés
        if mode == "criativo":
            for regex, sev, cat, desc in CREATIVE_CLICHE_RULES:
                for m in regex.finditer(masked_unit):
                    add(
                        resolve_line(m.start()),
                        sev,
                        cat,
                        desc,
                        make_snippet(raw_unit, m.start(), m.end()),
                    )

        # Register-specific checks
        if mode == "cotidiano":
            for m in SOLEMN_CONNECTIVE_RE.finditer(masked_unit):
                add(
                    resolve_line(m.start()),
                    "warning",
                    "register",
                    f"Overly solemn connective for everyday tone: '{m.group(0)}'",
                    make_snippet(raw_unit, m.start(), m.end()),
                )
        elif mode == "formal":
            for m in INFORMAL_CONTRACTION_RE.finditer(masked_unit):
                add(
                    resolve_line(m.start()),
                    "warning",
                    "register",
                    f"Informal contraction in formal mode: '{m.group(0)}'",
                    make_snippet(raw_unit, m.start(), m.end()),
                )

        # Trailing gerund
        for m in TRAILING_GERUND_RE.finditer(masked_unit):
            add(
                resolve_line(m.start()),
                "warning",
                "syntax",
                "Possible trailing gerund clause",
                make_snippet(raw_unit, m.start(), m.end()),
            )

        # Comma before 'etc.'
        for m in COMMA_ETC_RE.finditer(masked_unit):
            add(
                resolve_line(m.start()),
                "warning",
                "punctuation",
                "Comma before 'etc.'",
                make_snippet(raw_unit, m.start(), m.end()),
            )

        # Bureaucratic connectives at start of sentences
        if is_prose:
            para_sentences = split_sentences(masked_unit)
            all_sentences.extend(para_sentences)
            for sent in para_sentences:
                if BUREAUCRATIC_CONNECTIVE_RE.match(sent):
                    bureaucratic_openers.append((resolve_line(0), sent[:65]))

    # 5. Paragraph rhythm checks (scoped per paragraph to avoid cross-section artifacts)
    for para in doc.paragraphs:
        if rhythm_warnings >= 3:
            break
        if mode == "criativo" and para.is_dialogue:
            continue
        sents = split_sentences(para.masked_text)
        if len(sents) < 3:
            continue
        lengths = [len(WORD_RE.findall(s)) for s in sents]
        flagged_para = False
        for i in range(len(lengths) - 2):
            w3 = lengths[i : i + 3]
            if all(1 <= w <= 6 for w in w3):
                add(
                    para.start_line,
                    "warning",
                    "rhythm",
                    f"Possible telegraphic parataxis (3 short sentences: {w3} words)",
                    " ".join(sents[i : i + 3])[:90],
                )
                rhythm_warnings += 1
                flagged_para = True
                break
            if max(w3) - min(w3) <= 1 and min(w3) >= 8:
                add(
                    para.start_line,
                    "warning",
                    "rhythm",
                    f"3 consecutive sentences with near-identical length ({w3} words)",
                    sents[i][:90],
                )
                rhythm_warnings += 1
                flagged_para = True
                break
        if not flagged_para and len(lengths) >= 4:
            for i in range(len(lengths) - 3):
                w4 = lengths[i : i + 4]
                if max(w4) - min(w4) <= 2 and min(w4) >= 7:
                    add(
                        para.start_line,
                        "warning",
                        "rhythm",
                        f"4 consecutive sentences with uniform length ({w4} words)",
                        sents[i][:90],
                    )
                    rhythm_warnings += 1
                    break

    # 6. Global document ratios and punctuation density
    total_words = prose_word_count + list_word_count
    all_masked_prose = "\n".join(p.masked_text for p in doc.paragraphs)
    all_masked_text = (
        all_masked_prose
        + "\n"
        + "\n".join(item.masked_text for block in doc.list_blocks for item in block)
    )

    # Bureaucratic connective accumulation
    connective_limit = (
        1
        if mode == "cotidiano"
        else (2 if total_words < 300 else max(3, total_words // 200))
    )
    if len(bureaucratic_openers) > connective_limit:
        add(
            bureaucratic_openers[0][0],
            "warning",
            "structure",
            f"Accumulated bureaucratic sentence openers ({len(bureaucratic_openers)} occurrences)",
            bureaucratic_openers[0][1],
        )

    # List-to-prose ratio
    if total_words >= 80:
        list_ratio = list_word_count / total_words
        max_list_ratio = 0.65 if mode == "tecnico" else 0.50
        if list_ratio > max_list_ratio:
            add(
                None,
                "warning",
                "structure",
                f"List-heavy layout ({list_ratio * 100:.0f}% of words in lists; prefer prose)",
            )

    # Inline bold density in prose
    if prose_word_count >= 80 and inline_bold_count > max(2, prose_word_count // 120):
        add(
            None,
            "warning",
            "formatting",
            f"Frequent inline bold highlights in prose ({inline_bold_count} spans in {prose_word_count} words)",
        )

    # Raw Markdown in everyday mode
    if mode == "cotidiano" and doc.has_raw_markdown:
        add(
            None,
            "warning",
            "formatting",
            "Raw Markdown syntax detected in everyday mode (plain text preferred)",
        )

    # Em-dash / en-dash rules
    non_dialogue_paras = [
        p for p in doc.paragraphs if not (mode == "criativo" and p.is_dialogue)
    ]
    em_dashes = sum(p.masked_text.count("—") for p in non_dialogue_paras)
    prose_dashes = sum(
        p.masked_text.count("—") + p.masked_text.count(" – ")
        for p in non_dialogue_paras
    )
    max_dashes = max(1, total_words // 500)
    if prose_dashes > max_dashes:
        add(
            None,
            "warning",
            "punctuation",
            f"Excessive prose dashes: {prose_dashes} in {total_words} words (max {max_dashes})",
        )
    elif em_dashes > 0 and mode != "criativo":
        add(
            None,
            "warning",
            "punctuation",
            f"Em-dash (—) used outside dialogue ({em_dashes}x); prefer en-dash (–), commas, or parentheses",
        )

    # Exclamation marks
    exclamations = all_masked_text.count("!")
    if mode in {"formal", "tecnico"}:
        max_excl = 0
    elif mode in {"cotidiano", "criativo"}:
        max_excl = max(1, total_words // 500)
    else:
        max_excl = max(1, total_words // 1000)
    if exclamations > max_excl:
        add(
            None,
            "warning",
            "punctuation",
            f"Excessive exclamation marks: {exclamations} in {total_words} words (max {max_excl})",
        )

    # Ellipses
    ellipses = len(ELLIPSIS_RE.findall(all_masked_text))
    if ellipses > 1:
        add(
            None,
            "warning",
            "punctuation",
            f"Excessive ellipses ({ellipses} occurrences; max 1)",
        )

    # Mixed straight and curly quotes
    if '"' in all_masked_text and ("“" in all_masked_text or "”" in all_masked_text):
        add(None, "warning", "formatting", 'Mixed straight (") and curly (“ ”) quotes')

    # Creative '-mente' adverb density (excluding known nouns/verbs)
    if mode == "criativo" and total_words >= 100:
        adverbs = [
            m.group(1)
            for m in MENTE_WORD_RE.finditer(all_masked_text)
            if m.group(1).lower() not in NON_ADVERB_MENTE
        ]
        if len(adverbs) > max(3, total_words // 150):
            add(
                None,
                "warning",
                "creative",
                f"High density of '-mente' adverbs ({len(adverbs)} in {total_words} words)",
                ", ".join(adverbs[:6]),
            )

    errors = [i.to_dict() for i in issues if i.severity == "error"]
    warnings = [i.to_dict() for i in issues if i.severity == "warning"]

    return {
        "mode": mode,
        "word_count": total_words,
        "sentence_count": len(all_sentences),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "issue_count": len(issues),
        "errors": errors,
        "warnings": warnings,
        "_doc": doc,
    }


def compare_documents(
    original_text: str,
    revised_report: dict[str, Any],
    mode: str,
) -> dict[str, Any]:
    orig_report = analyze_text(original_text, mode=mode)
    orig_doc: ParsedDoc = orig_report["_doc"]
    rev_doc: ParsedDoc = revised_report["_doc"]
    cmp_issues: list[Issue] = []

    # 1. URL preservation (tracking params are stripped; remaining query params
    #    may be dropped by revision, but never altered or invented)
    orig_urls = [_url_parts(u) for u in orig_doc.urls]
    rev_urls = [_url_parts(u) for u in rev_doc.urls]
    used = [False] * len(rev_urls)
    for orig_parts in orig_urls:
        hit = None
        for i, rev_parts in enumerate(rev_urls):
            if not used[i] and _url_matches(orig_parts, rev_parts):
                hit = i
                break
        if hit is not None:
            used[hit] = True
        else:
            cmp_issues.append(
                Issue(
                    None,
                    "error",
                    "integrity",
                    f"URL missing from revised text: {_url_render(orig_parts)}",
                )
            )

    # 2. Fenced code block preservation
    if len(rev_doc.code_blocks) < len(orig_doc.code_blocks):
        cmp_issues.append(
            Issue(
                None,
                "error",
                "integrity",
                f"Fenced code blocks dropped ({len(orig_doc.code_blocks)} -> {len(rev_doc.code_blocks)})",
            )
        )
    elif orig_doc.code_blocks != rev_doc.code_blocks:
        cmp_issues.append(
            Issue(
                None,
                "warning",
                "integrity",
                "Fenced code block content differs from original",
            )
        )

    # 3. Salient numeric data preservation
    orig_nums = Counter(orig_doc.salient_numbers)
    rev_nums = Counter(rev_doc.salient_numbers)
    missing_nums = [num for num, count in orig_nums.items() if rev_nums[num] < count]
    if missing_nums:
        preview = ", ".join(missing_nums[:8])
        extra = f" (+{len(missing_nums) - 8} more)" if len(missing_nums) > 8 else ""
        cmp_issues.append(
            Issue(
                None,
                "warning",
                "integrity",
                f"Salient numbers missing or altered: {preview}{extra}",
            )
        )

    # 4. Heading count check
    if orig_doc.headings and len(rev_doc.headings) != len(orig_doc.headings):
        cmp_issues.append(
            Issue(
                None,
                "warning",
                "integrity",
                f"Heading count changed ({len(orig_doc.headings)} -> {len(rev_doc.headings)})",
            )
        )

    # 5. Severe word-count drift
    orig_words = orig_report["word_count"]
    rev_words = revised_report["word_count"]
    delta_pct = (
        ((rev_words - orig_words) / orig_words * 100.0) if orig_words > 0 else 0.0
    )
    if orig_words >= 80:
        if delta_pct < -35.0:
            cmp_issues.append(
                Issue(
                    None,
                    "warning",
                    "integrity",
                    f"Severe length reduction ({delta_pct:+.1f}%: {orig_words} -> {rev_words} words)",
                )
            )
        elif delta_pct > 35.0:
            cmp_issues.append(
                Issue(
                    None,
                    "warning",
                    "integrity",
                    f"Severe length expansion ({delta_pct:+.1f}%: {orig_words} -> {rev_words} words)",
                )
            )

    return {
        "original_word_count": orig_words,
        "revised_word_count": rev_words,
        "word_delta_pct": round(delta_pct, 1),
        "original_errors": orig_report["error_count"],
        "original_warnings": orig_report["warning_count"],
        "error_count": sum(1 for i in cmp_issues if i.severity == "error"),
        "warning_count": sum(1 for i in cmp_issues if i.severity == "warning"),
        "issues": [i.to_dict() for i in cmp_issues],
    }


# ---------------------------------------------------------------------------
# Reporting and CLI
# ---------------------------------------------------------------------------


def format_report(report: dict[str, Any], compare_path: str | None = None) -> str:
    cmp_data = report.get("comparison")
    has_cmp_issues = bool(cmp_data and cmp_data["issues"])

    if report["issue_count"] == 0 and not has_cmp_issues:
        base = f"OK — No issues detected (words={report['word_count']}, mode={report['mode']})."
        if cmp_data:
            base += (
                f" Compare vs {compare_path}: "
                f"delta={cmp_data['word_delta_pct']:+.1f}%, "
                f"errors {cmp_data['original_errors']}->0, "
                f"warnings {cmp_data['original_warnings']}->0."
            )
        return base

    lines = [
        (
            f"LINT [mode={report['mode']} | words={report['word_count']} | "
            f"sentences={report['sentence_count']} | errors={report['error_count']} | "
            f"warnings={report['warning_count']}]"
        )
    ]

    if report["errors"]:
        lines.append("ERRORS (must fix):")
        for item in report["errors"]:
            loc = f"L{item['line']}" if item["line"] is not None else "GLOBAL"
            snip = f' -> "{item["snippet"]}"' if item.get("snippet") else ""
            lines.append(f"- [{loc}] ({item['category']}) {item['detail']}{snip}")

    if report["warnings"]:
        lines.append("WARNINGS (review in context):")
        for item in report["warnings"]:
            loc = f"L{item['line']}" if item["line"] is not None else "GLOBAL"
            snip = f' -> "{item["snippet"]}"' if item.get("snippet") else ""
            lines.append(f"- [{loc}] ({item['category']}) {item['detail']}{snip}")

    if cmp_data:
        lines.append(
            f"COMPARE vs {compare_path} [orig_words={cmp_data['original_word_count']} | "
            f"delta={cmp_data['word_delta_pct']:+.1f}% | "
            f"errors={cmp_data['original_errors']}->{report['error_count']} | "
            f"warnings={cmp_data['original_warnings']}->{report['warning_count']}]:"
        )
        if cmp_data["issues"]:
            for item in cmp_data["issues"]:
                lines.append(
                    f"- [COMPARE/{item['severity']}] ({item['category']}) {item['detail']}"
                )
        else:
            lines.append("- No integrity regressions detected.")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic PT-BR AI-slop linter and optional post-revision verifier."
    )
    parser.add_argument("target", help="Text/Markdown file path or '-' for stdin")
    parser.add_argument(
        "--mode",
        choices=["geral", "cotidiano", "tecnico", "formal", "criativo"],
        default="geral",
        help="Target register used to calibrate rules and thresholds",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format (text is more compact for LLMs)",
    )
    parser.add_argument(
        "--compare",
        metavar="ORIGINAL",
        help="Optional original file path to verify integrity against revised target",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 when error-severity issues are present",
    )
    args = parser.parse_args()

    if args.target == "-":
        content = sys.stdin.read()
    else:
        path = Path(args.target)
        if not path.is_file():
            print(f"Error: file not found: {args.target}", file=sys.stderr)
            return 2
        content = path.read_text(encoding="utf-8-sig")

    report = analyze_text(content, mode=args.mode)

    if args.compare:
        orig_path = Path(args.compare)
        if not orig_path.is_file():
            print(f"Error: comparison file not found: {args.compare}", file=sys.stderr)
            return 2
        orig_content = orig_path.read_text(encoding="utf-8-sig")
        report["comparison"] = compare_documents(orig_content, report, mode=args.mode)

    # Strip internal parsed structure before serialization
    report.pop("_doc", None)

    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_report(report, compare_path=args.compare))

    if args.strict:
        cmp_errors = report.get("comparison", {}).get("error_count", 0)
        if report["error_count"] > 0 or cmp_errors > 0:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
