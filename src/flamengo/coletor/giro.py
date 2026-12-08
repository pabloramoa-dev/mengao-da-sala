"""Coleta ampliada do Giro e sinais públicos de repercussão."""
import argparse
import asyncio
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import feedparser
import httpx
from crawl4ai import AsyncWebCrawler, BrowserConfig

from src.flamengo.coletor import noticias
from src.flamengo.coletor.crawl_politica import source, timestamp

CONFIG = Path("config/fontes_giro.json")


async def sites(crawler, client, config, agora):
    semaforo = asyncio.Semaphore(5)

    async def ler(nome, endereco, oficial):
        async with semaforo:
            try:
                itens = await asyncio.wait_for(source(crawler, client, nome, endereco, agora), 35)
            except Exception as exc:
                print(f"{nome}: coleta indisponível ({type(exc).__name__})")
                return []
            return [
                dict(fonte=nome, veiculo=nome, link=item["link"],
                     titulo=item["titulo"], quando=timestamp(item["data"]),
                     resumo=item["resumo"], contexto=item["contexto_artigo"], peso=5 if oficial else 3)
                for item in itens
                if item["titulo"] and item["link"].startswith("https://")
            ]

    resultados = await asyncio.gather(*(
        ler(nome, endereco, grupo == "oficiais")
        for grupo in ("oficiais", "imprensa")
        for nome, endereco in config[grupo].items()
    ))
    return [item for itens in resultados for item in itens]


async def youtube(client, canais, agora):
    async def ler(nome, canal):
        try:
            resposta = await client.get("https://www.youtube.com/feeds/videos.xml", params={"channel_id": canal})
            resposta.raise_for_status()
        except httpx.HTTPError:
            print(f"YouTube / {nome}: feed indisponível")
            return []
        posts = []
        for video in feedparser.parse(resposta.content).entries:
            data = timestamp(video.get("published"))
            if data and agora - timedelta(hours=24) <= data <= agora and video.get("link"):
                posts.append(dict(titulo=video.get("title", ""), link=video["link"], rede="YouTube", autor=nome))
        return posts

    return [item for posts in await asyncio.gather(*(ler(n, c) for n, c in canais.items())) for item in posts]


async def bluesky(client, agora):
    try:
        resposta = await client.get("https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts",
                                    params={"q": "Flamengo", "lang": "pt", "limit": 30, "sort": "latest"})
        resposta.raise_for_status()
        posts = resposta.json().get("posts", [])
    except (httpx.HTTPError, ValueError):
        print("Bluesky: busca indisponível")
        return []
    sinais = []
    for post in posts:
        registro = post.get("record", {})
        data = timestamp(registro.get("createdAt"))
        if data and agora - timedelta(hours=24) <= data <= agora:
            autor = post["author"]["handle"]
            sinais.append(dict(titulo=registro.get("text", ""), autor=autor, rede="Bluesky",
                               link=f"https://bsky.app/profile/{autor}/post/{post['uri'].rsplit('/', 1)[-1]}"))
    return sinais


async def x(client, contas, agora):
    token = os.getenv("X_BEARER_TOKEN")
    if not token or os.getenv("X_COLETA_AUTORIZADA", "").lower() != "true":
        print("X: perfis cadastrados, coleta via API aguardando habilitação")
        return []
    perfis = [nome for nome in contas if re.fullmatch(r"[A-Za-z0-9_]{1,15}", nome)]
    if not perfis:
        return []
    autores = " OR ".join(f"from:{nome}" for nome in perfis)
    try:
        resposta = await client.get(
            "https://api.x.com/2/tweets/search/recent",
            headers={"Authorization": f"Bearer {token}"},
            params={"query": f"({autores}) (Flamengo OR Mengão OR from:Flamengo) -is:retweet",
                    "max_results": 25, "start_time": (agora - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "expansions": "author_id", "tweet.fields": "created_at",
                    "user.fields": "username"},
        )
        resposta.raise_for_status()
        dados = resposta.json()
    except (httpx.HTTPError, ValueError) as exc:
        print(f"X: busca indisponível ({type(exc).__name__})")
        return []
    nomes = {p["id"]: p["username"] for p in dados.get("includes", {}).get("users", [])}
    return [
        dict(titulo=post["text"], rede="X", autor=nomes.get(post["author_id"], ""),
             link=f"https://x.com/i/web/status/{post['id']}")
        for post in dados.get("data", [])
    ]


def sinais_para_pautas(boletim, sinais):
    for pauta in boletim["pautas"]:
        termos = noticias._tokens(pauta["titulo"])
        encontrados = {}
        for sinal in sinais:
            chave = (sinal["rede"], sinal["autor"].casefold())
            palavras = noticias._tokens(sinal["titulo"])
            if len(termos & palavras) >= 2 and len(termos & palavras) / max(1, len(termos | palavras)) >= .22:
                encontrados.setdefault(chave, {k: sinal[k] for k in ("rede", "autor", "link")})
        pauta["repercussao"] = list(encontrados.values())[:8]
        pauta["nota"] += min(4, len(encontrados))


async def coletar():
    config = json.loads(CONFIG.read_text())
    agora = datetime.now(timezone.utc)
    async with httpx.AsyncClient(timeout=10) as client:
        social = asyncio.gather(youtube(client, config["youtube"], agora), bluesky(client, agora),
                                x(client, config["x"], agora), return_exceptions=True)
        extras = []
        try:
            browser = BrowserConfig(browser_type="chromium", headless=True, verbose=False)
            async with AsyncWebCrawler(config=browser) as crawler:
                extras = await sites(crawler, client, config, agora)
        except Exception as exc:
            print(f"Crawl4AI indisponível ({type(exc).__name__}); seguindo com feeds")
        resultados = await social
    boletim = await asyncio.to_thread(noticias.coletar, extras=extras)
    sinais_para_pautas(boletim, [s for grupo in resultados if isinstance(grupo, list) for s in grupo])
    return boletim


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    boletim = asyncio.run(coletar())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(boletim, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
