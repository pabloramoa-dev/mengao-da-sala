"""Criação e revisão independentes do comentário de Bira."""
import re

from src.flamengo import ia_politica as ia
from src.flamengo.dialogos import PROIBIDO

AUTOR = """Você escreve a reação de Bira, apresentador flamenguista do Giro do Mengão.
Explique uma consequência possível ou um dilema concreto da notícia para o Flamengo.
Inclua uma sacada engraçada de arquibancada, original, em português do Brasil.
Zoe com a situação, com o próprio torcedor ou com uma metáfora de futebol.
Evite bordões genéricos, insultos, apelidos depreciativos, acusações e ataques pessoais.
Fale em tom de opinião. Não copie a reportagem nem invente fatos, números, falas,
intenções ou nomes. Se a informação é rumor, formule tudo no condicional.
Termine com uma pergunta específica que admita discordância da torcida.
Devolva {"opiniao":"uma ou duas frases, até 200 caracteres","pergunta":"uma frase, até 115 caracteres"}."""

REVISOR = """Você revisa a reação de Bira e a pergunta enviada à torcida.
Aprove só se ambas forem específicas sobre a pauta, a reação tiver uma consequência
ou dilema inteligente e humor leve, e a pergunta abrir espaço real para discordar.
Rejeite fatos, acusações, números e nomes sem fonte, rumor tratado como certeza,
ofensas, ironia contra pessoas e texto copiado. Opinião clara e hipótese são permitidas.
Devolva apenas {"aprovado":true} ou {"aprovado":false}."""


def limpar(valor, limite):
    if not isinstance(valor, str):
        return ""
    texto = " ".join(valor.split())
    if 10 <= len(texto) <= limite and not re.search(r"https?://|<[^>]+>|@", texto) and not PROIBIDO.search(texto):
        return texto
    return ""


def gerar(pauta):
    disponiveis = ia.providers()
    if len(disponiveis) < 2:
        print("IA editorial: dois modelos autorizados são necessários; usando comentário de reserva.")
        return None
    base = {chave: pauta.get(chave) for chave in ("titulo", "tema", "rumor", "veiculo_principal", "link_principal")}
    base["resumo"] = (pauta.get("resumo") or "")[:420]
    base["contexto"] = (pauta.get("contexto") or "")[:1600]
    for autor, revisores in (("gemini", ("groq", "qwen")), ("groq", ("gemini", "qwen"))):
        if autor not in disponiveis or not any(r in disponiveis for r in revisores):
            continue
        proposta = ia.ask(autor, AUTOR, base) or {}
        opiniao = limpar(proposta.get("opiniao"), 200)
        pergunta = limpar(proposta.get("pergunta"), 115)
        if not opiniao or not pergunta.endswith("?") or pergunta.count("?") != 1:
            continue
        for revisor in revisores:
            if revisor not in ia.providers():
                continue
            resposta = ia.ask(revisor, REVISOR, dict(base, opiniao=opiniao, pergunta=pergunta))
            if resposta is None:
                continue
            if resposta.get("aprovado") is True:
                print(f"Comentário aprovado: autor {ia.MODELS[autor]}, revisor {ia.MODELS[revisor]}.")
                return dict(opiniao=opiniao, pergunta=pergunta, autor=ia.MODELS[autor], revisor=ia.MODELS[revisor])
            break
    return None
