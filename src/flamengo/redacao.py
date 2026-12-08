"""Seleciona e roteiriza uma notícia inédita por edição do Mengão da Sala."""
import argparse
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from src.flamengo import estado, plantao
from src.flamengo.coletor import noticias
from src.flamengo.roteiro import batida

BRT = ZoneInfo("America/Sao_Paulo")
DEBATES = {
    "dm": "Você pouparia o jogador ou esperaria a avaliação médica?",
    "mercado": "Você investiria nessa negociação ou priorizaria outra posição?",
    "jogo": "O que você mudaria no Flamengo depois dessa notícia?",
    "tecnico": "Você daria mais tempo ao treinador ou cobraria uma mudança agora?",
    "bastidor": "Qual deveria ser a prioridade da diretoria nessa situação?",
    "torcida": "O que você cobraria do clube sobre isso?",
    "geral": "Isso muda sua expectativa para o Mengão? Por quê?",
}
OPINIOES = {
    "dm": "Eu não arriscaria a saúde de ninguém por um jogo.",
    "mercado": "Eu só fecharia negócio se resolvesse uma carência do elenco.",
    "jogo": "Pra mim, o Mengão tem que tomar a iniciativa.",
    "tecnico": "Eu cobraria uma resposta dentro de campo antes de pedir troca.",
    "bastidor": "Eu quero ver a diretoria explicar o que pesa nessa decisão.",
    "torcida": "Pra mim, o clube precisa ouvir quem vai ao estádio.",
    "geral": "Como torcedor, eu quero saber o que isso muda dentro de campo.",
}
ENVIO = "Comenta o que você faria e manda este vídeo praquele flamenguista que discorda de você!"


def pautas_ineditas(pautas, recibos, agora):
    corte = agora - timedelta(hours=72)
    recentes = [
        r["noticia"] for r in recibos
        if r.get("status") in {"publicado", "publicacao_pendente"}
        and r.get("noticia") and datetime.fromisoformat(r["atualizado_em"]) >= corte
    ]
    for pauta in sorted(pautas, key=lambda p: (p["nota"], p["quando"]), reverse=True):
        if not (agora - timedelta(hours=24) <= datetime.fromisoformat(pauta["quando"]) <= agora):
            continue
        link = pauta.get("link_principal", "")
        if not pauta.get("veiculo_principal") or urlsplit(link).scheme != "https" or not urlsplit(link).hostname:
            continue
        if any(set(filter(None, [link, *pauta["links"]])) & set(r["links"])
               or len(noticias.agrupar([
                   {"titulo": titulo, "quando": agora}
                   for titulo in (pauta["titulo"], r["titulo"])
               ])) == 1 for r in recentes):
            continue
        yield pauta


def montar(pauta, dia, slot, texto=None):
    titulo = pauta["titulo"].rstrip(".!?")
    fonte = pauta["veiculo_principal"]
    rumor = bool(pauta["rumor"])
    fato = texto["fala"] if texto else titulo + "."
    pergunta = DEBATES.get(pauta["tema"], DEBATES["geral"])
    opiniao = OPINIOES.get(pauta["tema"], OPINIOES["geral"])
    abertura = "Atenção, Nação. Por enquanto, isso é rumor." if rumor else "Olha o que saiu sobre o Mengão."
    batidas = [
        batida(f"{abertura} Segundo {fonte}, {fato}", tipo="noticia",
               cartao=titulo.upper(), rumor=rumor),
        batida(f"{opiniao} {pergunta}",
               tipo="pergunta", cartao="O QUE VOCÊ FARIA, NAÇÃO?"),
        batida(ENVIO, tipo="cta", cartao="COMENTE E MANDE PRA TORCIDA"),
    ]
    for fala, personagem, gesto in zip(batidas, ("primo", "rubro", "primo"),
                                       ("explicar", "perguntar", "apontar")):
        fala.update(personagem=personagem, gesto=gesto, humor="neutra", plano="dupla")
    capa = titulo.upper()
    return {
        "formato": "noticia_mengao", "humor": "neutra", "versao_editorial": 5,
        "dia": dia.isoformat(), "slot": slot, "capa": capa, "batidas": batidas,
        "noticia": {"titulo": pauta["titulo"], "links": sorted(set(filter(None, [pauta["link_principal"], *pauta["links"]])))},
        "legenda_post": (
            f"{pergunta} 🔴⚫\n\n{fato}\n"
            + ("Informação ainda sem confirmação.\n" if rumor else "")
            + f"Fonte: {fonte} · {pauta['link_principal']}\n\n"
            + "Defenda sua opinião nos comentários e compartilhe com a torcida. "
              "Segue o @mengaodasala para acompanhar as notícias do Flamengo.\n\n"
              "#Flamengo #Mengao #MengaoDaSala"
        ),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--slot", type=int, choices=(8, 18), required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--coleta", type=Path)
    parser.add_argument("--dia", type=date.fromisoformat)
    args = parser.parse_args()
    agora = datetime.now(timezone.utc)
    local = agora.astimezone(BRT)
    if args.dia and args.dia != local.date():
        print("Edição atrasada para outro dia. Publicação encerrada.")
        return 3
    recibos = estado.ler()["itens"]
    chave = estado.chave("", {"formato": "noticia_mengao", "dia": local.date().isoformat(), "slot": args.slot})
    if any(r["chave"] == chave and r.get("status") in {"publicado", "publicacao_pendente"} for r in recibos):
        print("Edição já publicada ou aguardando confirmação.")
        return 3
    boletim = json.loads(args.coleta.read_text()) if args.coleta else noticias.coletar()
    pauta = next(pautas_ineditas(boletim["pautas"], recibos, agora), None)
    if pauta is None:
        print("Nenhuma notícia inédita com data e fonte elegíveis para a edição.")
        return 3
    textos = plantao.reescrever([pauta])
    roteiro = montar(pauta, local.date(), args.slot, textos[0][1] if textos else None)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(roteiro, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
